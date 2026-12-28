#!/usr/bin/env python3
"""News collection main pipeline: source discovery → fetch → translate/filter → dedupe → output.

Article fetching uses article_recovery.render_response() backed by the persistent
stealth browser worker, and falls back to Yahoo/PR TIMES syndication mirrors when
the original page is paywalled or blocked.
"""
from __future__ import annotations

import argparse
import ast
import csv
import difflib
import email.utils
import itertools
import json
import os
import random
import re
import threading
import time
from contextvars import ContextVar
from copy import deepcopy
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import requests
import article_content
import public_pipeline
import account_scope
import insight_memory as memory
import crawler_runtime
from bs4 import BeautifulSoup
from openpyxl import load_workbook

import dedupe as dedupe_utils
import db_store
import output_writer
import runtime_paths
import survey_filter as survey_filter_utils
from paywall_mode import (
    JAPAN_PAYWALL_EXCLUSIVE_MEDIA,
    PAYWALL_MODE_EXCLUSIVE,
    PAYWALL_MODE_STANDARD,
    build_site_restriction_clause,
    build_site_restriction_clauses,
    effective_paywall_mode,
    evaluate_paywall_qc_metrics,
    exclusive_media_for_country,
    extract_business_quantifiers,
    extract_matched_entities,
    filter_paywall_exclusive_articles,
    generate_structured_briefing_yield,
    is_consumer_deal_or_buzz,
    is_syndicated_press_release,
    paywall_media_domain_for_article,
    paywall_media_domain_for_host,
    paywall_media_domain_for_publisher,
    paywall_mode_supported,
)
from country_config import (
    DEFAULT_COUNTRY_CODE,
    available_country_codes,
    countries_supporting_fetch_mode,
    country_dict_setting,
    country_list_setting,
    country_setting,
    default_country_file_paths,
    get_country_config,
    normalize_country_code,
)

format_brand_labels = dedupe_utils.format_brand_labels
normalize_article_title_for_dedupe = dedupe_utils.normalize_article_title_for_dedupe
strip_title_source_suffix = dedupe_utils.strip_title_source_suffix
from news_crawler import (
    DEFAULT_SITE_CREDENTIALS_PATH,
    NPS_DIMENSION_RULES,
    SUMMARY_MIN_PARAGRAPH_CHARS,
    TOKYO_TZ,
    TRANSLATION_MAX_CHARS,
    TextTranslator,
    add_translation_fields,
    apply_site_credentials,
    abs_url,
    build_session,
    clean_text,
    contains_chinese_chars,
    detect_source_status,
    extract_meta_description,
    fetch,
    guess_country,
    html_to_text,
    infer_nps_dimension,
    load_site_credentials,
    merge_summary_candidates,
    mostly_ascii,
    normalize_translation_target,
    parse_date_range,
    parse_dt,
    trim_summary_text,
)


# 当前任务国家（main() 入口设置）：付费墙镜像恢复按国家分派。
# germany 走德国镜像链；缺省 None 或 japan 时一律按日本原路径执行。
_RUN_COUNTRY: str | None = None


def env_int(name: str, default: int, *, minimum: int = 1, maximum: int | None = None) -> int:
    raw_value = str(os.environ.get(name) or "").strip()
    if not raw_value:
        return default
    try:
        value = int(raw_value)
    except ValueError:
        return default
    value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


# Sizes the crawl worker pool
DEFAULT_CRAWL_WORKERS = env_int("MARKET_NEWS_CRAWL_WORKERS", 4 if os.name != "nt" else 8, minimum=1, maximum=12)
DEFAULT_MAX_LINKS_PER_SOURCE = env_int("MARKET_NEWS_MAX_LINKS_PER_SOURCE", 5 if os.name != "nt" else 8, minimum=1, maximum=20)
SOURCE_TIMEOUT_SECONDS = env_int("MARKET_NEWS_SOURCE_TIMEOUT", 180, minimum=30, maximum=1800)
SEARCH_TASK_TIMEOUT_SECONDS = env_int("MARKET_NEWS_SEARCH_TASK_TIMEOUT", 90, minimum=30, maximum=900)


def deadline_exceeded(deadline: float | None) -> bool:
    return deadline is not None and time.monotonic() >= deadline


def remaining_seconds(deadline: float | None) -> float:
    if deadline is None:
        return 0.0
    return max(0.0, deadline - time.monotonic())


URL_PATTERN = re.compile(r"https?://[^\s\n\u3000]+")
MARKDOWN_LINK_URL_PATTERN = re.compile(r"\[[^\]]*]\((https?://[^)\s]+)\)")
FEED_TYPES = {
    "application/rss+xml",
    "application/atom+xml",
    "application/xml",
    "text/xml",
}
COMMON_FEED_PATHS = ["/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml"]
DEFAULT_COUNTRY_FILE_PATHS = default_country_file_paths(DEFAULT_COUNTRY_CODE)
DEFAULT_EXTRA_SOURCES_PATH = DEFAULT_COUNTRY_FILE_PATHS["extra_sources_path"]
DEFAULT_ADAPTER_CONFIGS_PATH = DEFAULT_COUNTRY_FILE_PATHS["adapter_configs_path"]
DEFAULT_SURVEY_FILTER_MODE = "keyword"
DEFAULT_SURVEY_API_URL_ENV = "NEWS_SURVEY_API_URL"
DEFAULT_SURVEY_API_KEY_ENV = "NEWS_SURVEY_API_KEY"
DEFAULT_SURVEY_API_MODEL_ENV = "NEWS_SURVEY_API_MODEL"
# Scales AI-filter worker pool within configured budgets
DEFAULT_SURVEY_AI_WORKERS = env_int("MARKET_NEWS_SURVEY_AI_WORKERS", 10, minimum=1, maximum=16)
DEFAULT_SURVEY_AI_BATCH_SIZE = 8
SURVEY_API_MAX_RETRIES = env_int("MARKET_NEWS_SURVEY_API_MAX_RETRIES", 4, minimum=0, maximum=8)
SURVEY_API_BASE_BACKOFF_SECONDS = 1.5
DEFAULT_RECALL_MODE = "global"
RECALL_MODE_CHOICES = {"global"}
RECALL_TARGET_PER_BRAND_WEEK = 10
GLOBAL_RECALL_TARGET_PER_BRAND_WEEK = 14
SOURCE_SHORT_WINDOW_DAYS = 8
SOURCE_SHORT_WINDOW_MAX_TERMS_PER_PLATFORM = 2
SOURCE_SHALLOW_MAX_LINKS = 6
PRIORITY_SOURCE_DOMAIN_SEARCH_MAX_TERMS = 10
PRIORITY_SOURCE_EVENT_SEARCH_MAX_TERMS = 18
TOPIC_RECALL_MAX_BLOCKS = 12
SOURCE_REGISTRY_MAX_LISTING_URLS = 8
GLOBAL_RECALL_HARD_FILTER_BLOCKING = False
DEDICATED_GOOGLE_PLATFORM_LABELS = {"TEMU", "TTS", "IG"}
BROAD_ENTRY_PLATFORM_LABELS = {"TEMU", "TTS", "IG"}
BROAD_ENTRY_MARKET_SCOPE = "europe_or_global_relevant"
PROGRESS_STAGE_RANGES = {
    "initialize": (0.00, 3.00),
    "discover": (3.00, 15.00),
    "crawl": (15.00, 40.00),
    "filter_dedupe": (40.00, 55.00),
    "ai_process": (55.00, 75.00),
    "translation_summary": (75.00, 88.00),
    "info_export": (88.00, 92.00),
    "summary_export": (92.00, 97.00),
    "file_validation": (97.00, 99.00),
    "result_finalize": (99.00, 99.80),
    "done": (99.80, 100.00),
}
NEWS_PROGRESS_SETUP = 3.00
NEWS_PROGRESS_CRAWL_START = 3.00
NEWS_PROGRESS_CRAWL_END = 40.00
NEWS_PROGRESS_POST_CRAWL = 40.00
NEWS_PROGRESS_PROMO_END = 45.00
NEWS_PROGRESS_TRANSLATION_START = 40.00
NEWS_PROGRESS_TRANSLATION_AI_CAP = 55.00
NEWS_PROGRESS_TRANSLATION_KEYWORD_CAP = 50.00
NEWS_PROGRESS_FILTER_AI_START = 55.00
NEWS_PROGRESS_FILTER_AI_CAP = 75.00
NEWS_PROGRESS_FILTER_KEYWORD_START = 50.00
NEWS_PROGRESS_FILTER_KEYWORD_CAP = 55.00
NEWS_PROGRESS_DEDUPE_PREP = 75.00
NEWS_PROGRESS_DEDUPE_CAP = 82.00
NEWS_PROGRESS_OUTPUT_PREP = 87.00
NEWS_PROGRESS_JSON_WRITE = 87.40
NEWS_PROGRESS_CSV_WRITE = 87.70
NEWS_PROGRESS_MAIN_COMPLETE = 88.00
TOKEN_USAGE_LOCK = threading.Lock()
TOKEN_USAGE_LOCAL = threading.local()
TOKEN_USAGE_CONTEXT: ContextVar[dict[str, Any] | None] = ContextVar("market_news_token_usage_totals", default=None)


def empty_token_usage_totals() -> dict[str, Any]:
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "models": {},
    }


def current_token_usage_totals() -> dict[str, Any]:
    ctx_totals = TOKEN_USAGE_CONTEXT.get()
    if isinstance(ctx_totals, dict):
        return ctx_totals
    totals = getattr(TOKEN_USAGE_LOCAL, "totals", None)
    if not isinstance(totals, dict):
        totals = empty_token_usage_totals()
        TOKEN_USAGE_LOCAL.totals = totals
    TOKEN_USAGE_CONTEXT.set(totals)
    return totals
FOREIGN_MARKET_TERMS = ["indonesia", "indonesian", "印度尼西亚", "印尼", "greece", "greek", "希腊", "india", "indian", "印度", "thailand", "thai", "泰国", "vietnam", "vietnamese", "越南", "malaysia", "malaysian", "马来西亚", "singapore", "singaporean", "新加坡", "philippines", "philippine", "菲律宾", "usa", "u.s.", "united states", "american", "美国", "uk", "united kingdom", "britain", "british", "英国", "europe", "european", "欧洲", "germany", "german", "德国", "france", "french", "法国", "italy", "italian", "意大利", "spain", "spanish", "西班牙", "korea", "south korea", "korean", "韩国", "china", "chinese", "中国", "hong kong", "香港", "taiwan", "台湾", "australia", "australian", "澳大利亚", "canada", "canadian", "加拿大", "brazil", "brazilian", "巴西", "mexico", "mexican", "墨西哥", "turkey", "turkish", "土耳其", "uae", "dubai", "阿联酋", "迪拜", "saudi", "saudi arabia", "沙特"]
LOW_IMPACT_LAUNCH_TERMS = ["launch", "launches", "launched", "release", "released", "introduce", "introduced", "introduces", "debut", "debuts", "unveil", "unveils", "new product", "new item", "推出", "发布", "上市", "上新", "発売", "新発売", "新商品", "新产品", "新作"]
LOW_IMPACT_PRODUCT_TERMS = ["product", "item", "sku", "collection", "collaboration", "capsule", "phone", "smartphone", "bag", "shoe", "shoes", "cosmetic", "cosmetics", "beauty", "lipstick", "snack", "toy", "model", "series", "merch", "merchandise", "单品", "商品", "款式", "系列", "联名", "新品"]
SINGLE_PRODUCT_PROMO_TERMS = [
    "deal", "deals", "sale", "on sale", "discount", "coupon", "special price", "flash sale", "price drop", "markdown",
    "cheap", "cheaper", "lowest price", "good deal", "bargain", "promo", "promotion", "offer", "limited offer",
    "特价", "特価", "优惠", "優惠", "折扣", "值", "便宜", "好价", "好價", "促销", "促銷", "优惠价", "優惠價",
    "値下げ", "安い", "お得", "セール", "タイムセール", "クーポン", "期間限定", "特別価格",
]
SINGLE_PRODUCT_CATEGORY_TERMS = [
    "earphone", "earphones", "earbud", "earbuds", "headphone", "headphones", "speaker", "camera", "action camera",
    "smartwatch", "watch", "tablet", "laptop", "notebook", "pc", "monitor", "tv", "television", "projector",
    "router", "keyboard", "mouse", "microphone", "console", "game", "vacuum", "fan", "air fryer", "fridge",
    "coffee maker", "printer", "bag", "shoe", "shoes", "sneaker", "shirt", "jacket", "coat", "dress",
    "cosmetic", "cosmetics", "skincare", "lipstick", "serum", "cream", "toy", "figure", "lego", "snack",
    "drink", "bottle", "protein", "supplement", "diaper", "stroller", "furniture",
    "耳机", "耳機", "耳塞", "耳麦", "耳麥", "相机", "相機", "运动相机", "運動相機", "手表", "手錶", "平板", "笔记本", "筆記本",
    "电脑", "電腦", "显示器", "顯示器", "电视", "電視", "投影", "键盘", "鍵盤", "鼠标", "滑鼠", "麦克风", "麥克風",
    "游戏机", "遊戲機", "吸尘器", "吸塵器", "风扇", "風扇", "冰箱", "咖啡机", "咖啡機", "打印机", "印表機",
    "包", "鞋", "球鞋", "服饰", "服飾", "外套", "裙", "化妆品", "化妝品", "护肤", "護膚", "口红", "口紅",
    "玩具", "积木", "積木", "零食", "饮料", "飲料", "奶粉", "纸尿裤", "紙尿褲", "婴儿车", "嬰兒車", "家具",
    "イヤホン", "ヘッドホン", "スピーカー", "カメラ", "アクションカメラ", "スマートウォッチ", "腕時計", "タブレット",
    "ノートpc", "ノートパソコン", "モニター", "テレビ", "プロジェクター", "キーボード", "マウス", "マイク",
    "ゲーム機", "掃除機", "扇風機", "冷蔵庫", "コーヒーメーカー", "プリンター", "バッグ", "シューズ", "スニーカー",
    "ジャケット", "コート", "ワンピース", "化粧品", "スキンケア", "口紅", "玩具", "おもちゃ", "菓子", "飲料", "家具",
]
BROAD_PROMO_SCOPE_TERMS = [
    "sitewide", "all users", "all products", "across the site", "platform-wide", "shopping event", "membership day",
    "prime day", "black friday", "cyber monday", "double 11", "double 12", "11.11", "12.12", "coupon campaign",
    "point campaign", "points up", "cashback event", "festival campaign",
    "全站", "全场", "全場", "全品类", "全品類", "平台活动", "平台活動", "大促", "满减", "滿減", "购物节", "購物節",
    "黑五", "雙11", "双11", "雙12", "双12", "优惠券活动", "優惠券活動", "积分活动", "積分活動", "返现活动", "返現活動",
    "全商品", "全ショップ", "全カテゴリ", "サイト全体", "全会員", "全會員", "大型セール", "ポイントアップ", "ポイント還元",
    "プライムデー", "ブラックフライデー", "サイバーマンデー", "メガ割", "スーパーsale", "お買い物マラソン",
]
MATERIAL_IMPACT_TERMS = ["policy", "rule", "terms", "fee", "fees", "shipping", "delivery", "logistics", "return", "refund", "customer service", "support", "coupon", "discount", "promotion", "price", "pricing", "payment", "checkout", "search", "recommendation", "algorithm", "app", "feature", "service", "sitewide", "all users", "livestream", "live shopping", "authentic", "counterfeit", "quality", "seller policy", "platform rule", "政策", "规则", "条款", "费用", "运费", "物流", "配送", "退货", "退款", "客服", "售后", "优惠券", "折扣", "促销", "价格", "支付", "搜索", "推荐", "算法", "功能", "服务", "直播", "正品", "假货", "质量"]
MEDIA_PLATFORM_CONTEXT_TERMS = MATERIAL_IMPACT_TERMS + [
    "ec",
    "ecommerce",
    "e-commerce",
    "online shop",
    "online store",
    "marketplace",
    "shopping",
    "shop",
    "mall",
    "retail",
    "merchant",
    "seller",
    "buyer",
    "consumer",
    "official store",
    "app store",
    "cart",
    "order",
    "coupon",
    "points",
    "bank",
    "wallet",
    "security",
    "fraud",
    "通販",
    "电商",
    "電商",
    "购物",
    "購物",
    "网购",
    "網購",
    "商家",
    "卖家",
    "賣家",
    "买家",
    "買家",
    "用户",
    "用戶",
    "消费者",
    "消費者",
    "商城",
    "店铺",
    "店鋪",
    "网店",
    "網店",
    "官方店",
    "购物车",
    "購物車",
    "订单",
    "訂單",
    "积分",
    "積分",
    "支付安全",
    "不正利用",
    "セキュリティ",
    "不正",
    "不正利用",
    "決済",
    "通販サイト",
    "オンラインショップ",
    "オンラインストア",
    "ショッピング",
    "モール",
    "出店",
    "購入",
    "注文",
    "楽天市場",
    "amazon.co.jp",
    "amazon.de",
    "otto.de",
    "zalando.de",
    "ebay.de",
    "mediamarkt.de",
    "saturn.de",
    "tiktok shop",
    "live commerce",
    "ライブコマース",
    "onlinehandel",
    "online-handel",
    "marktplatz",
    "marktplätze",
    "händler",
    "onlinehändler",
    "versand",
    "lieferung",
    "retoure",
    "retouren",
    "rückgabe",
    "rabatt",
    "gutschein",
    "aktion",
    "umsatz",
    "paket",
    "pakete",
    "zoll",
    "gebühr",
    "gebühren",
    "verbraucherschutz",
    "verbraucherzentrale",
    "einkauf",
    "bestellung",
    "kunden",
    "kundinnen",
    "warenhaus",
    "quartalszahlen",
    "marktanteil",
    "comercio electrónico",
    "comercio electronico",
    "compras online",
    "tienda online",
    "tiendas online",
    "supermercado online",
    "envíos",
    "envios",
    "entregas",
    "devoluciones",
    "reembolso",
    "vendedores",
    "consumidores",
    "paquetería",
    "paqueteria",
    "aduanas",
    "aranceles",
    "livraison",
    "vendeurs",
    "consommateurs",
    "colis",
    "retours",
    "douanes",
    "ventes en ligne",
    "achats en ligne",
    "frais de port",
]
NOISY_TOPIC_TERMS = [
    "baseball",
    "soccer",
    "football",
    "basketball",
    "volleyball",
    "tennis",
    "golf",
    "boxing",
    "pitcher",
    "batter",
    "home run",
    "match",
    "tournament",
    "coach",
    "goal",
    "player",
    "league",
    "misiles",
    "artillería",
    "submarinos",
    "fútbol",
    "champions",
    "baloncesto",
    "赛马",
    "比赛",
    "球员",
    "球队",
    "联赛",
    "投手",
    "打者",
    "本垒打",
    "野球",
    "野球部",
    "サッカー",
    "バスケ",
    "バレー",
    "テニス",
    "ゴルフ",
    "ボクシング",
    "試合",
    "大会",
    "選手",
    "監督",
    "打線",
    "先発",
    "登板",
    "本塁打",
    "プロ野球",
]
NETKEIZAI_SEARCH_PAGE_SIZE = 10
NETKEIZAI_MAX_SEARCH_PAGES = 6
ARTICLE_HINTS = [
    "/news",
    "/newsroom",
    "/article",
    "/articles",
    "/press",
    "/pm/",
    "/business",
    "/story",
    "/stories",
    "/entry/",
    "/archives/",
    "/marktplaetze/",
    "/marktplatz/",
    "/themen/",
    "/logistik/",
    "/recht/",
    "/handel/",
    "/e-commerce/",
    "/beitraege/",
    "/2026/",
    "/2025/",
]
EXCLUDE_HINTS = [
    "login",
    "signin",
    "signup",
    "account",
    "privacy",
    "terms",
    "contact",
    "help",
    "support",
    "faq",
    "cart",
    "wishlist",
    "javascript:",
    "#",
]

CANONICAL_PLATFORM_ALIASES = {
    "TikTok/TikTok Shop": [
        "tiktok shop",
        "tiktok shop",
        "tiktokshop",
        "tik tok shop",
        "ティックトックショップ",
        "tiktok",
        "ティックトック",
    ],
    "Amazon": [
        "amazon japan",
        "amazon japan",
        "amazon.co.jp",
        "アマゾンジャパン",
        "amazon",
        "アマゾン",
    ],
    "Rakuten Ichiba": [
        "rakuten ichiba",
        "楽天市場",
        "らくてん市場",
        "rakuten",
        "楽天",
    ],
    "Qoo10": [
        "qoo10",
        "큐텐",
        "キューテン",
    ],
    "TEMU": [
        "temu",
        "ティームー",
    ],
    "Shein": [
        "shein group",
        "she in",
        "SHEIN",
        "shein",
        "シーイン",
    ],
}

DISPLAY_TO_SOURCE_PLATFORM = {
    "TikTok Shop": "TikTok/TikTok Shop",
    "Amazon": "Amazon",
    "Rakuten Ichiba": "Rakuten Ichiba",
    "Qoo10": "Qoo10",
    "TEMU": "TEMU",
    "SHEIN": "Shein",
}

SOURCE_TO_DISPLAY_PLATFORM = {value: key for key, value in DISPLAY_TO_SOURCE_PLATFORM.items()}

PLATFORM_SEARCH_TERMS = {
    "TikTok/TikTok Shop": ["TikTok Shop", "TikTok"],
    "Amazon": ["Amazon Japan", "Amazon", "アマゾン"],
    "Rakuten Ichiba": ["楽天市場", "Rakuten", "Rakuten Ichiba"],
    "Qoo10": ["Qoo10"],
    "TEMU": ["TEMU"],
    "Shein": ["SHEIN", "Shein"],
}
PLATFORM_PROMO_EVENT_TERMS = {
    "TikTok/TikTok Shop": ["ライブコマース", "LIVE shopping", "coupon", "campaign", "春セール", "holiday sale"],
    "Amazon": ["amazon.co.jp", "タイムセール", "プライムデー", "ブラックフライデー", "新生活SALE", "初売り", "サイバーマンデー"],
    "Rakuten Ichiba": ["楽天スーパーSALE", "お買い物マラソン", "スーパーDEAL", "ポイントアップ", "39ショップ", "楽天イーグルス感謝祭", "超ポイントバック祭"],
    "Qoo10": ["メガ割", "メガポ", "タイムセール", "クーポン", "MOVE", "ビューティーフェス"],
    "TEMU": ["coupon", "クーポン", "sale", "キャンペーン", "black friday", "holiday deal"],
    "Shein": ["SHEIN sale", "coupon", "クーポン", "セール", "campaign", "holiday", "black friday"],
}
PROMO_SEARCH_ENGINE_CHOICES = {"google", "bing", "both"}
PROMO_SIGNAL_TERMS = [
    "sale",
    "discount",
    "coupon",
    "campaign",
    "promotion",
    "promo",
    "deal",
    "deals",
    "special offer",
    "limited offer",
    "limited time",
    "limited-time",
    "price cut",
    "markdown",
    "clearance",
    "reward",
    "rewards",
    "points",
    "point up",
    "point boost",
    "point campaign",
    "point back",
    "cashback",
    "offer",
    "offers",
    "festival",
    "shopping event",
    "flash sale",
    "bundle",
    "voucher",
    "セール",
    "フェア",
    "期間限定",
    "特典",
    "割引",
    "値引",
    "値下げ",
    "クーポン",
    "キャンペーン",
    "特価",
    "ポイント",
    "ポイントアップ",
    "ポイント還元",
    "還元",
    "优惠",
    "折扣",
    "促销",
    "活动",
    "优惠券",
    "满减",
    "double 11",
    "double 12",
    "11.11",
    "12.12",
    "black friday",
    "cyber monday",
    "prime day",
    "boxing day",
    "holiday sale",
    "seasonal sale",
    "spring sale",
    "summer sale",
    "winter sale",
    "new year sale",
    "christmas",
    "valentine",
    "white day",
    "mothers day",
    "father's day",
    "back to school",
    "bonus season",
    "gift",
    "gifting",
    "shopping festival",
    "shopping season",
    "festival campaign",
    "年末年始",
    "初売り",
    "新春",
    "福袋",
    "ゴールデンウィーク",
    "gw",
    "母の日",
    "父の日",
    "敬老の日",
    "クリスマス",
    "年末",
    "年始",
    "お盆",
    "バレンタイン",
    "ホワイトデー",
    "新生活",
    "新生活応援",
    "入学",
    "卒業",
    "夏休み",
    "冬休み",
    "双11",
    "双十二",
    "双12",
    "618",
    "节日",
    "節日",
    "节庆",
    "節慶",
    "礼物",
    "禮物",
    "送礼",
    "送禮",
    "消费季",
    "消費期",
    "rabatt",
    "gutschein",
    "aktion",
    "schnäppchen",
    "preisnachlass",
    "sparen",
    "angebot",
    "angebote",
    "weihnachtsgeschäft",
]
SUPPLEMENTAL_SEARCH_TYPE_CHOICES = {"related_news", "report_ranking"}

REPORT_SIGNAL_TERMS = [
    "ranking",
    "rankings",
    "rank",
    "benchmark",
    "report",
    "survey",
    "study",
    "index",
    "data",
    "stats",
    "market share",
    "leaderboard",
    "comparison",
    "comparative",
    "studie",
    "umfrage",
    "marktanteil",
    "umsatz",
    "statistik",
    "vergleich",
    "analyse",
    "quartalszahlen",
    "bilanz",
    "classment",
    "classement",
    "rapport",
    "barometre",
    "baromètre",
    "etude",
    "étude",
    "donnees",
    "données",
    "comparatif",
    "palmares",
    "palmarès",
    "排名",
    "榜单",
    "报告",
    "数据",
    "调查",
    "指数",
    "统计",
    "市占率",
    "ランキング",
    "レポート",
    "調査",
    "データ",
    "指標",
    "estudio",
    "informe",
    "encuesta",
    "cuota de mercado",
    "estadísticas",
    "estadisticas",
    "datos",
    "cifras",
    "barómetro",
    "barometro",
    "análisis",
    "analisis",
    "facturación",
    "facturacion",
    "gasto",
    "tendencias",
    "crecimiento",
    "volumen de negocio",
    "cnmc",
    "amvo",
    "fevad",
    "imrg",
    "retail sales",
    "online spending",
    "consumer spending",
]

@dataclass
class SourceEntry:
    platform: str
    side: str
    source_url: str


@dataclass
class SourceResult:
    platform: str
    side: str
    source_url: str
    fetch_url: str
    source_site: str
    final_url: str | None
    status: str
    http_status: int | None
    recent_article_count: int
    note: str
    elapsed_seconds: float = 0.0
    candidate_count: int = 0
    matched_brand_count: int = 0
    recent_yield: str = ""
    zero_yield_reason: str = ""
    source_recommendation: str = ""
    search_endpoint_status: str = ""
    selector_match_count: int = 0
    parsed_date_count: int = 0
    request_count: int = 0
    request_cache_hits: int = 0


@dataclass
class SurveyIndicator:
    dimension: str
    question_id: str
    prompt_en: str
    prompt_zh: str
    secondary_metric: str = ""


@dataclass
class ExplicitMediaRun:
    status: str
    note: str
    articles: list[dict[str, Any]]
    final_url: str | None = None
    search_endpoint_status: str = ""
    selector_match_count: int = 0
    parsed_date_count: int = 0


@dataclass
class SurveyAIFilterDecision:
    relevant: bool
    matched_dimensions: list[str]
    matched_question_ids: list[str]
    reason: str
    confidence: str = "high"
    method: str = "ai"
    relevance_level: str = "question"
    matched_secondary_metrics: list[str] = field(default_factory=list)
    business_relevance: str = ""
    final_decision: str = "KEEP"
    relevance_score: int = 0
    strategic_value_score: int = 0
    impact_scope: str = ""
    event_type: str = ""
    critical_event_flag: bool = False
    industry_trend_flag: bool = False
    industry_trend_category: str = ""
    industry_trend_impact: str = "Neutral"
    industry_trend_reason: str = ""


def interpolate_progress(start: int, end: int, completed: int, total: int) -> int:
    if total <= 0:
        return int(start)
    ratio = max(0.0, min(1.0, completed / max(total, 1)))
    return int(start) + int(ratio * max(0, int(end) - int(start)))


country_consumer_research_phrase = survey_filter_utils.country_consumer_research_phrase
country_market_terms = survey_filter_utils.country_market_terms
country_market_search_block = survey_filter_utils.country_market_search_block
country_prompt_platform_examples = survey_filter_utils.country_prompt_platform_examples
default_survey_ai_system_prompt = survey_filter_utils.default_survey_ai_system_prompt
legacy_default_survey_ai_system_prompts = survey_filter_utils.legacy_default_survey_ai_system_prompts
survey_system_prompt_has_current_default_markers = survey_filter_utils.survey_system_prompt_has_current_default_markers
looks_like_legacy_default_survey_system_prompt = survey_filter_utils.looks_like_legacy_default_survey_system_prompt
survey_system_prompt_source = survey_filter_utils.survey_system_prompt_source
survey_system_prompt_source_label = survey_filter_utils.survey_system_prompt_source_label
normalize_survey_system_prompt = survey_filter_utils.normalize_survey_system_prompt
promo_search_query_blocks = survey_filter_utils.promo_search_query_blocks
default_promo_search_keywords_text = survey_filter_utils.default_promo_search_keywords_text
related_news_query_blocks = survey_filter_utils.related_news_query_blocks
recall_enhanced_related_news_query_blocks = survey_filter_utils.recall_enhanced_related_news_query_blocks
build_related_news_query_blocks = survey_filter_utils.build_related_news_query_blocks
report_query_blocks = survey_filter_utils.report_query_blocks
default_related_news_search_keywords_text = survey_filter_utils.default_related_news_search_keywords_text
default_report_search_keywords_text = survey_filter_utils.default_report_search_keywords_text
_split_keyword_lines = survey_filter_utils._split_keyword_lines
split_keyword_line_into_blocks = survey_filter_utils.split_keyword_line_into_blocks
split_keyword_text_into_blocks = survey_filter_utils.split_keyword_text_into_blocks
keyword_auto_split_count = survey_filter_utils.keyword_auto_split_count
normalize_keyword_blocks_for_storage = survey_filter_utils.normalize_keyword_blocks_for_storage
_matches_legacy_country_keyword_text = survey_filter_utils._matches_legacy_country_keyword_text
_is_default_keyword_prefix_subset = survey_filter_utils._is_default_keyword_prefix_subset
normalize_promo_search_keywords_text = survey_filter_utils.normalize_promo_search_keywords_text
normalize_related_news_search_keywords_text = survey_filter_utils.normalize_related_news_search_keywords_text
normalize_report_search_keywords_text = survey_filter_utils.normalize_report_search_keywords_text



def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="读取国家子目录中的 source_survey.xlsx 里的 3.1 来源，并测试近一周新闻抓取情况。")
    parser.add_argument("--country", choices=available_country_codes(), default=DEFAULT_COUNTRY_CODE, help="国家代码，控制网站库、搜索地区和默认时区。")
    parser.add_argument("--xlsx", default="", help="问卷/来源表格路径；留空则使用国家子目录中的默认文件")
    parser.add_argument("--days", type=int, default=7, help="向前回溯天数，默认 7")
    parser.add_argument("--start-date", help="起始日期，格式 YYYY-MM-DD。")
    parser.add_argument("--end-date", help="结束日期，格式 YYYY-MM-DD。默认是当前时间。")
    parser.add_argument("--timezone", default="", help="时区；留空则使用国家默认时区")
    parser.add_argument("--output-dir", default=str(runtime_paths.outputs_dir()), help="输出目录")
    parser.add_argument("--extra-sources", default="", help="额外来源配置 JSON；留空则使用国家子目录中的默认文件")
    parser.add_argument("--only-extra-sources", action="store_true",
                        help="诊断公开列表。只读指定来源及其文章，不追加全网检索、默认来源或站点凭据。")
    parser.add_argument("--adapter-configs", default="", help="站点适配配置 JSON；留空则使用国家子目录中的默认文件")
    parser.add_argument("--site-credentials", default="", help="站点账号/凭据配置 JSON；留空则使用国家子目录中的默认文件")
    parser.add_argument("--public-only", action="store_true", help="只使用公开页面，不加载服务器站点账号")
    parser.add_argument("--max-links-per-source", type=int, default=DEFAULT_MAX_LINKS_PER_SOURCE, help="单个站点最多跟进多少个候选文章链接")
    parser.add_argument("--workers", type=int, default=DEFAULT_CRAWL_WORKERS, help="并发抓取线程数")
    parser.add_argument("--translate-to", default="zh-CN", help="翻译输出语言，默认 zh-CN，可选 zh-CN / en")
    parser.add_argument(
        "--platform",
        dest="platforms",
        action="append",
        help="限制抓取的品牌，可重复传入；支持页面展示名、来源表里的品牌名或常见别名。",
    )
    parser.add_argument(
        "--sides",
        nargs="+",
        choices=["media", "buyer", "seller"],
        default=["media", "buyer", "seller"],
        help="优先抓取哪些来源侧别，默认媒体侧/买家侧/卖家侧全选。",
    )
    parser.add_argument(
        "--paywall-mode",
        choices=["standard", "paywall_exclusive"],
        default="standard",
        help="数据源模式：standard=标准全网；paywall_exclusive=付费墙专读，支持日本与德国，来源网站与补充检索只限该国付费墙媒体名单，其他国家自动按 standard 执行",
    )
    parser.add_argument(
        "--survey-filter-mode",
        choices=["keyword", "ai", "ai_keyword"],
        default=DEFAULT_SURVEY_FILTER_MODE,
        help="指标筛选方式：keyword=关键词匹配，ai=调用大模型理解新闻后筛选，ai_keyword=先 AI 理解映射再用关键词补充未覆盖新闻。",
    )
    parser.add_argument("--survey-api-url", default="", help="AI 筛选接口地址，建议填写到 /chat/completions。")
    parser.add_argument("--survey-api-key", default="", help="AI 筛选接口密钥。")
    parser.add_argument("--survey-api-model", default="", help="AI 筛选模型名。")
    parser.add_argument("--survey-system-prompt", default="", help="AI 理解筛选时的系统提示词；留空则使用内置默认提示词。")
    parser.add_argument("--survey-ai-workers", type=int, default=DEFAULT_SURVEY_AI_WORKERS, help="AI 筛选并发数，默认 10。")
    parser.add_argument("--survey-ai-batch-size", type=int, default=DEFAULT_SURVEY_AI_BATCH_SIZE, help="AI 批量筛选时每次请求包含多少条新闻，默认 8。")
    parser.add_argument(
        "--recall-mode",
        default=DEFAULT_RECALL_MODE,
        help="新闻召回策略已固定为 global；保留该参数仅兼容旧脚本，传入值会被忽略。",
    )
    parser.add_argument("--promo-search", action="store_true", help="抓完来源网站后，再到搜索引擎按品牌补充搜索全网新闻，后续再由筛选链路判断相关性。")
    parser.add_argument("--promo-search-keywords", default="", help="全网补充搜索时使用的关键词块；留空则使用内置默认关键词。")
    parser.add_argument("--search-related-news", action="store_true", help="补充检索：按品牌 x 指标搜索相关新闻，并关注往期对比与变化。")
    parser.add_argument("--related-news-search-keywords", default="", help="相关新闻检索时使用的关键词块；留空则使用内置默认关键词。")
    parser.add_argument("--anomaly-search-blocks", default="", help="指标异动页生成的检索块（JSON：[{label, block, brands}]），每块只配所列平台检索。")
    parser.add_argument("--search-report-ranking", action="store_true", help="补充检索：按指标搜索品牌间同期排名、数据、报告与研究。")
    parser.add_argument("--report-search-keywords", default="", help="数据/报告检索时使用的关键词块；留空则使用内置默认关键词。")
    parser.add_argument(
        "--promo-search-engine",
        choices=sorted(PROMO_SEARCH_ENGINE_CHOICES),
        default="both",
        help="进行全网补充搜索时使用的搜索引擎：google / bing / both。",
    )
    args = parser.parse_args(argv)
    if args.only_extra_sources and (not args.extra_sources or args.paywall_mode != PAYWALL_MODE_STANDARD):
        parser.error("--only-extra-sources 需明确指定 --extra-sources，并使用标准模式")
    args.country = normalize_country_code(getattr(args, "country", DEFAULT_COUNTRY_CODE))
    country_config = get_country_config(args.country)
    args.xlsx = clean_text(getattr(args, "xlsx", "")) or str(runtime_paths.runtime_project_path(str(country_config["xlsx_path"]), copy_from_template=True))
    args.timezone = clean_text(getattr(args, "timezone", "")) or str(country_config["timezone"])
    args.extra_sources = clean_text(getattr(args, "extra_sources", "")) or str(runtime_paths.runtime_project_path(str(country_config["extra_sources_path"]), copy_from_template=True))
    args.adapter_configs = clean_text(getattr(args, "adapter_configs", "")) or str(runtime_paths.runtime_project_path(str(country_config["adapter_configs_path"]), copy_from_template=True))
    args.site_credentials = clean_text(getattr(args, "site_credentials", "")) or str(runtime_paths.runtime_project_path(str(country_config["site_credentials_path"]), copy_from_template=True))
    if bool(getattr(args, "promo_search", False)) and not bool(getattr(args, "search_related_news", False)) and not bool(getattr(args, "search_report_ranking", False)):
        args.search_related_news = True
        args.search_report_ranking = True
    if not clean_text(getattr(args, "related_news_search_keywords", "")) and clean_text(getattr(args, "promo_search_keywords", "")):
        args.related_news_search_keywords = clean_text(getattr(args, "promo_search_keywords", ""))
    return args


# Normalizes source URLs
def normalize_url(url: str) -> str:
    normalized = clean_text(url)
    markdown_match = MARKDOWN_LINK_URL_PATTERN.search(normalized)
    if markdown_match:
        normalized = markdown_match.group(1)
    normalized = normalized.split("（", 1)[0]
    normalized = normalized.split(")", 1)[0] if " " in normalized else normalized
    normalized = normalized.strip("<>[]")
    normalized = normalized.rstrip("）),，。；;]")
    return normalized


# Canonicalizes source URLs to dedupe
def canonicalize_source_url(url: str) -> str:
    lowered = url.lower().rstrip("/")
    replacements = {
        "https://www.aboutamazon.co.jp": "https://www.aboutamazon.jp",
        "https://aboutamazon.co.jp": "https://www.aboutamazon.jp",
    }
    return replacements.get(lowered, url)


def read_json_file(path: str) -> Any:
    file_path = Path(path)
    if not file_path.exists():
        return None
    return json.loads(file_path.read_text(encoding="utf-8"))


# Loads the Excel source list for the crawl
def load_sources_from_xlsx(path: str) -> list[SourceEntry]:
    wb = load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    entries: list[SourceEntry] = []
    seen: set[tuple[str, str, str]] = set()
    for row in range(4, 10):
        platform = clean_text(ws.cell(row, 2).value)
        for column, side in [(3, "seller"), (4, "buyer"), (5, "media")]:
            cell_value = str(ws.cell(row, column).value or "")
            for raw_url in URL_PATTERN.findall(cell_value):
                source_url = normalize_url(raw_url)
                source_url = canonicalize_source_url(source_url)
                key = (platform, side, source_url)
                if not source_url or key in seen:
                    continue
                seen.add(key)
                entries.append(SourceEntry(platform=platform, side=side, source_url=source_url))
    return entries


# Loads extra sites from JSON
def load_extra_sources(path: str) -> list[SourceEntry]:
    payload = read_json_file(path)
    if not payload:
        return []
    if isinstance(payload, dict):
        payload = payload.get("sources", [])
    if not isinstance(payload, list):
        return []
    entries: list[SourceEntry] = []
    seen: set[tuple[str, str, str]] = set()
    for row in payload:
        if not isinstance(row, dict):
            continue
        if row.get("active") is False:
            continue
        platform = clean_text(row.get("platform"))
        side = clean_text(row.get("side"))
        source_url = canonicalize_source_url(normalize_url(str(row.get("source_url") or "")))
        key = (platform, side, source_url)
        if side == "media" and not platform:
            platform = "General Media"
            key = (platform, side, source_url)
        if not platform or side not in {"media", "buyer", "seller"} or not source_url or key in seen:
            continue
        seen.add(key)
        entries.append(SourceEntry(platform=platform, side=side, source_url=source_url))
    return entries


def load_deactivated_extra_source_domains(path: str) -> set[str]:
    """Return domains that only appear with active=False in extra_sources.json."""
    payload = read_json_file(path)
    if not payload:
        return set()
    if isinstance(payload, dict):
        payload = payload.get("sources", [])
    if not isinstance(payload, list):
        return set()
    active_domains: set[str] = set()
    inactive_domains: set[str] = set()
    for row in payload:
        if not isinstance(row, dict):
            continue
        raw_url = str(row.get("source_url") or row.get("home_url") or "").strip()
        dom = source_domain(canonicalize_source_url(normalize_url(raw_url))) if raw_url else ""
        if not dom:
            dom = clean_text(str(row.get("domain") or "")).lower()
        if not dom:
            continue
        if row.get("active") is False:
            inactive_domains.add(dom)
        else:
            active_domains.add(dom)
    return inactive_domains - active_domains


def merge_source_entries(*groups: list[SourceEntry]) -> list[SourceEntry]:
    merged: list[SourceEntry] = []
    seen: set[tuple[str, str, str]] = set()
    for group in groups:
        for entry in group:
            key = (entry.platform, entry.side, canonicalize_source_url(entry.source_url))
            if key in seen:
                continue
            seen.add(key)
            merged.append(entry)
    return merged


# Loads per-site adapter configs
def load_adapter_configs(path: str) -> dict[str, dict[str, Any]]:
    payload = read_json_file(path)
    if not isinstance(payload, dict):
        return {}
    normalized: dict[str, dict[str, Any]] = {}
    for domain, config in payload.items():
        if isinstance(config, dict):
            normalized[clean_text(domain).lower()] = config
    return normalized


def filter_sources(entries: list[SourceEntry], allowed_sides: list[str]) -> list[SourceEntry]:
    allowed = set(allowed_sides)
    return [entry for entry in entries if entry.side in allowed]


SURVEY_DIMENSION_KEYWORDS = {
    'Product quality': ['quality', 'authentic', 'counterfeit', 'description', 'consistent', 'safety', 'quality control', '品质', '正品', '正規品', '偽物', '质量', '描述一致', '安全'],
    'Seller quality': ['seller', 'merchant', 'trustworthy', 'legitimate', 'customer service', 'customer support', 'responsive', 'helpful', '卖家', '商家', '客服', '信赖', '信任', '服务'],
    'Product variety': ['variety', 'selection', 'assortment', 'brand', 'brands', 'trend', 'unique', 'interesting', 'recommendation', 'recommendations', 'preferences', 'discover', 'catalog', '品类', '品牌', '推荐', '偏好', '兴趣', '潮流', '丰富', '多样', '独特', '发现'],
    'Price': ['price', 'pricing', 'discount', 'coupon', 'promotion', 'sale', 'voucher', 'shipping cost', 'shipping voucher', 'competitive', 'prices are stable', '价格', '折扣', '优惠', '优惠券', '运费', '运费券', '促销', '售价', '价格稳定'],
    'Content': ['video', 'live', 'livestream', 'short video', 'short videos', 'shoppable', 'host', 'interactive', 'respond promptly', 'product introduction', 'purchase links', '内容', '直播', '短视频', '视频', '主播', '互动', '讲解', '内容丰富', '发现产品', '发现品牌'],
    'Logistics': ['shipping', 'delivery', 'delivered', 'tracking', 'parcel', 'courier', 'ship on time', 'estimated delivery', 'fulfillment', '物流', '配送', '发货', '送达', '追踪', '包裹', '快递', '按时发货', '运输'],
    'Post-purchase service': ['refund', 'return', 'cancel', 'cancellation', 'after-sales', 'post-purchase', 'return shipping fee', 'refund request', 'pick-up service', '退款', '退货', '取消订单', '售后', '退货运费', '上门取件'],
    'Product feature': ['feature', 'function', 'app', 'search', 'payment', 'checkout', 'membership', 'review', 'rating', 'ui', 'ux', 'security', 'recommendation engine', 'algorithm', '功能', '应用', '搜索', '支付', '结账', '会员', '评价', '评分', '安全', '推荐机制'],
}


def normalize_question_id(value: str) -> str:
    return clean_text(value).replace('（', '(').replace('）', ')')


def looks_like_question_id(value: str) -> bool:
    return bool(re.match(r'^[A-Za-z]\d+(?:[_-]\d+)?(?:\([^)]+\))?$', normalize_question_id(value)))


def normalize_survey_dimension(value: str) -> str:
    normalized = clean_text(value)
    normalized = re.sub(r'^[A-Za-z]\d+\s+', '', normalized).strip()
    return normalized


def load_survey_indicators_from_xlsx(path: str) -> list[SurveyIndicator]:
    workbook = load_workbook(path, data_only=True)
    for worksheet in workbook.worksheets:
        section_row = None
        direct_header_row = None
        for row_index in range(1, worksheet.max_row + 1):
            first_cell = clean_text(worksheet.cell(row_index, 1).value)
            second_cell = clean_text(worksheet.cell(row_index, 2).value)
            third_cell = clean_text(worksheet.cell(row_index, 3).value)
            fourth_cell = clean_text(worksheet.cell(row_index, 4).value)
            if '资讯需映射到的指标' in first_cell:
                section_row = row_index
                break
            if (
                '一级指标' in first_cell
                and '题号' in second_cell
                and 'EN' in third_cell.upper()
                and 'CN' in fourth_cell.upper()
            ):
                direct_header_row = row_index
        if section_row is None and direct_header_row is None:
            continue

        indicators: list[SurveyIndicator] = []
        current_dimension = ''
        blank_streak = 0
        direct_template_mode = section_row is None
        start_row = (direct_header_row + 1) if direct_template_mode else (section_row + 2)
        for row_index in range(start_row, worksheet.max_row + 1):
            dimension = normalize_survey_dimension(worksheet.cell(row_index, 1).value)
            second_cell = clean_text(worksheet.cell(row_index, 2).value)
            third_cell = clean_text(worksheet.cell(row_index, 3).value)
            fourth_cell = clean_text(worksheet.cell(row_index, 4).value)
            fifth_cell = clean_text(worksheet.cell(row_index, 5).value)

            if direct_template_mode:
                question_id = normalize_question_id(second_cell)
                prompt_en = third_cell
                prompt_zh = fourth_cell
                secondary_metric = ''
            elif looks_like_question_id(third_cell):
                question_id = normalize_question_id(third_cell)
                prompt_en = fourth_cell
                prompt_zh = fifth_cell
                secondary_metric = second_cell
            else:
                question_id = normalize_question_id(second_cell)
                prompt_en = third_cell
                prompt_zh = fourth_cell
                secondary_metric = ''
            if not any([dimension, question_id, prompt_en, prompt_zh]):
                blank_streak += 1
                if indicators and blank_streak >= 2:
                    break
                continue
            blank_streak = 0
            if dimension:
                current_dimension = dimension
            is_dimension_header = looks_like_question_id(question_id) and '_' not in question_id and not prompt_en and not prompt_zh
            if not current_dimension or not question_id or is_dimension_header or not (prompt_en or prompt_zh):
                continue
            indicators.append(SurveyIndicator(
                dimension=current_dimension,
                question_id=question_id,
                prompt_en=prompt_en,
                prompt_zh=prompt_zh,
                secondary_metric=secondary_metric,
            ))
        if indicators:
            return indicators
    return []

def group_survey_indicators_by_dimension(indicators: list[SurveyIndicator]) -> dict[str, list[SurveyIndicator]]:
    grouped: dict[str, list[SurveyIndicator]] = {}
    for indicator in indicators:
        grouped.setdefault(indicator.dimension, []).append(indicator)
    return grouped


def build_survey_indicator_question_lookup(survey_indicators: list[SurveyIndicator]) -> dict[str, SurveyIndicator]:
    lookup: dict[str, SurveyIndicator] = {}
    for indicator in survey_indicators:
        lookup[normalize_question_id(indicator.question_id).lower()] = indicator
    return lookup


_SURVEY_FILLERS = frozenset("""
the and are for can not has get key that this from have with what which when where who why how
was were but you your they them their all some any here there will would could should may might
than then also only other more most less much into about after before been being over through
are our its it's i'm don't didn't does did find feel many know using use new always easy good
very well many different like make making provide provided provides without whether information
brand brands brand's platform platforms platfom products product sellers seller shoppers users
amazon instagram tiktok shop temu ebay shein asos
""".split())

def build_dimension_keyword_lookup(survey_indicators: list[SurveyIndicator]) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {dimension: list(keywords) for dimension, keywords in SURVEY_DIMENSION_KEYWORDS.items()}
    for dimension, keywords in NPS_DIMENSION_RULES:
        merged.setdefault(dimension, [])
        for keyword in keywords:
            normalized = clean_text(keyword)
            if normalized and normalized not in merged[dimension]:
                merged[dimension].append(normalized)
    for indicator in survey_indicators:
        merged.setdefault(indicator.dimension, [])
        for prompt_text in [indicator.secondary_metric, indicator.prompt_en, indicator.prompt_zh]:
            normalized_prompt = clean_text(prompt_text)
            if not normalized_prompt:
                continue
            for keyword in re.findall(r"[A-Za-z][A-Za-z\-']{2,}|[一-鿿]{2,}|[぀-ヿ]{2,}", normalized_prompt):
                normalized = clean_text(keyword)
                if normalized and normalized.casefold() not in _SURVEY_FILLERS and normalized not in merged[indicator.dimension]:
                    merged[indicator.dimension].append(normalized)
    return {dim: [w for w in words if w.casefold() not in _SURVEY_FILLERS] for dim,words in merged.items()}


SURVEY_TOPIC_BOUNDARY_GROUPS: dict[str, dict[str, Any]] = {
    'logistics': {
        'label': '物流/仓储/配送/履约',
        'terms': [
            'logistics', 'warehouse', 'warehousing', 'fulfillment', 'delivery', 'shipping',
            'shipment', 'shipments', 'courier', 'parcel', 'hub', 'distribution center',
            'fulfillment center', '配送', '物流', '仓储', '仓库', '履约', '发货', '运费',
            '配送中心', '物流中心',
        ],
    },
    'payment': {
        'label': '支付/结算',
        'terms': [
            'payment', 'payments', 'checkout', 'cash payment', 'pay in cash', 'wallet',
            'bnpl', 'credit card', 'debit card', 'settlement', '支付', '付款', '结算',
            '收款', '钱包', '信用卡', '借记卡',
        ],
    },
    'seller_ecosystem': {
        'label': '卖家/商家生态',
        'terms': [
            'seller', 'sellers', 'merchant', 'merchants', 'marketplace seller',
            'seller policy', 'seller fee', 'commission', '商家', '卖家', '店铺',
            '佣金', '商户', '入驻',
        ],
    },
    'social_commerce': {
        'label': '社交电商/直播/创作者',
        'terms': [
            'social commerce', 'live shopping', 'livestream', 'creator', 'creators',
            'creator economy', 'influencer', '直播', '达人', '创作者', '社交电商',
            '短视频', '种草',
        ],
    },
    'regulation_safety': {
        'label': '监管/合规/安全/隐私',
        'terms': [
            'regulation', 'regulator', 'compliance', 'lawsuit', 'investigation',
            'consumer protection', 'privacy', 'data protection', 'counterfeit',
            'illegal', 'fraud', 'scam', 'recall', 'product safety', '监管', '合规',
            '调查', '诉讼', '隐私', '数据', '假货', '诈骗', '召回', '商品安全',
        ],
    },
    'price_promo': {
        'label': '价格/促销/优惠',
        'terms': [
            'price', 'pricing', 'discount', 'coupon', 'promotion', 'promo', 'deal',
            'sale', 'cashback', 'loyalty', 'reward', '价格', '折扣', '优惠券',
            '促销', '大促', '返现', '积分', '会员',
        ],
    },
    'content_recommendation': {
        'label': '内容/推荐/搜索/发现',
        'terms': [
            'recommendation', 'recommendations', 'personalization', 'algorithm',
            'search', 'discovery', 'review', 'reviews', 'rating', 'content',
            '推荐', '个性化', '算法', '搜索', '发现', '评价', '评分', '内容',
        ],
    },
}


def survey_keyword_matches(text: str, keyword: str) -> bool:
    normalized_text = clean_text(text)
    normalized_keyword = clean_text(keyword)
    if not normalized_text or not normalized_keyword:
        return False
    if normalized_keyword.isascii():
        pattern = re.compile(rf'(?<![A-Za-z0-9]){re.escape(normalized_keyword)}(?![A-Za-z0-9])', re.IGNORECASE)
        return bool(pattern.search(normalized_text))
    return normalized_keyword in normalized_text


def survey_indicator_topic_groups(survey_indicators: list[SurveyIndicator]) -> set[str]:
    supported: set[str] = set()
    for indicator in survey_indicators:
        haystack = ' '.join([
            clean_text(getattr(indicator, 'dimension', '') or ''),
            clean_text(getattr(indicator, 'secondary_metric', '') or ''),
            clean_text(getattr(indicator, 'question_id', '') or ''),
            clean_text(getattr(indicator, 'prompt_en', '') or ''),
            clean_text(getattr(indicator, 'prompt_zh', '') or ''),
        ])
        for group_key, config in SURVEY_TOPIC_BOUNDARY_GROUPS.items():
            if contains_any_relevance_keyword(haystack, config.get('terms') or []):
                supported.add(group_key)
    return supported


def article_topic_groups(row: dict[str, Any]) -> set[str]:
    haystack = article_relevance_haystack(row)
    return {
        group_key
        for group_key, config in SURVEY_TOPIC_BOUNDARY_GROUPS.items()
        if contains_any_relevance_keyword(haystack, config.get('terms') or [])
    }


def unsupported_article_topic_boundary_reason(
    row: dict[str, Any],
    survey_indicators: list[SurveyIndicator],
) -> str:
    article_groups = article_topic_groups(row)
    if not article_groups:
        return ''
    supported_groups = survey_indicator_topic_groups(survey_indicators)
    unsupported_groups = sorted(article_groups - supported_groups)
    if not unsupported_groups:
        return ''
    labels = [
        clean_text(SURVEY_TOPIC_BOUNDARY_GROUPS.get(group, {}).get('label') or group)
        for group in unsupported_groups
    ]
    return f"文章主题属于当前任务映射表未覆盖的主题：{'、'.join(labels)}"


def normalize_mapping_relevance_level(value: Any, *, default: str = "dimension") -> str:
    normalized = clean_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "question_id": "question",
        "question_match": "question",
        "secondary": "secondary_metric",
        "secondary_match": "secondary_metric",
        "metric": "secondary_metric",
        "dimension_match": "dimension",
        "business": "industry_business",
        "industry": "industry_business",
        "industry_relevance": "industry_business",
        "business_relevance": "industry_business",
        "industry_business_match": "industry_business",
        "no_meaningful_relevance": "irrelevant",
        "no_relevance": "irrelevant",
        "reject": "irrelevant",
    }
    normalized = aliases.get(normalized, normalized)
    allowed = {"question", "secondary_metric", "dimension", "industry_business", "irrelevant"}
    if normalized in allowed:
        return normalized
    return default


def normalize_ai_keep_decision(value: Any, *, relevant: bool, relevance_level: str, confidence: str) -> str:
    normalized = clean_text(value).lower()
    if normalized in {"keep", "yes", "true", "accept", "accepted"}:
        return "KEEP"
    if normalized in {"maybe", "review", "candidate", "weak_keep", "weak"}:
        return "MAYBE"
    if normalized in {"reject", "no", "false", "irrelevant", "drop"}:
        return "REJECT"
    if not relevant or relevance_level == "irrelevant":
        return "REJECT"
    if confidence == "low" or relevance_level in {"dimension", "industry_business"}:
        return "MAYBE"
    return "KEEP"


def clamp_score(value: Any, default: int = 0) -> int:
    try:
        score = int(round(float(str(value).strip())))
    except Exception:
        score = int(default)
    return max(0, min(100, score))


def normalize_impact_scope(value: Any) -> str:
    normalized = clean_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "seller": "seller_ecosystem",
        "merchant_case": "merchant",
        "brand": "merchant",
        "sku": "single_product",
        "product": "single_product",
        "cross_platform": "multi_platform",
    }
    normalized = aliases.get(normalized, normalized)
    allowed = {"platform", "market", "consumer", "seller_ecosystem", "industry", "multi_platform", "merchant", "single_product"}
    return normalized if normalized in allowed else ""


def normalize_event_type(value: Any) -> str:
    normalized = clean_text(value).lower().replace("-", "_").replace(" ", "_").replace("/", "_")
    aliases = {
        "gmv": "gmv_market_size",
        "market_size": "gmv_market_size",
        "financial": "financial_results",
        "earnings": "financial_results",
        "survey": "consumer_research",
        "consumer_survey": "consumer_research",
        "policy": "policy_rule",
        "rule": "policy_rule",
        "fees": "fee_change",
        "commission": "fee_change",
        "ai": "ai_feature",
        "feature": "platform_feature",
        "promotion": "major_campaign",
        "campaign": "major_campaign",
        "merchant": "merchant_case",
        "seller": "seller_ecosystem",
        "single_product_promo": "single_product_promotion",
    }
    normalized = aliases.get(normalized, normalized)
    allowed = {
        "gmv_market_size", "financial_results", "consumer_research", "industry_trend",
        "social_commerce", "platform_strategy", "policy_rule", "fee_change",
        "seller_ecosystem", "payment", "logistics_fulfillment", "ai_feature",
        "platform_feature", "regulation", "market_expansion", "major_campaign",
        "merchant_case", "service_provider", "entertainment", "single_product",
        "single_product_promotion",
    }
    return normalized if normalized in allowed else ""


STRATEGIC_EVENT_PATTERNS: list[tuple[str, int, str, str, list[str]]] = [
    ("gmv_market_size", 95, "market", "Tier 1", ["gmv", "gross merchandise", "market size", "market share", "sales volume", "流通総額", "流通額", "市場規模", "成交总额", "市場シェア"]),
    ("financial_results", 92, "market", "Tier 1", ["financial results", "earnings", "quarterly results", "revenue", "profit", "決算", "売上高", "営業利益", "财报"]),
    ("fee_change", 90, "seller_ecosystem", "Tier 1", ["fee", "fees", "commission", "收费", "手数料", "販売手数料", "月額", "出店料"]),
    ("policy_rule", 88, "seller_ecosystem", "Tier 1", ["policy", "rule", "rules", "terms", "seller policy", "規約", "方針", "规则", "政策"]),
    ("regulation", 88, "market", "Tier 1", ["regulation", "regulator", "compliance", "lawsuit", "investigation", "consumer protection", "規制", "調査", "行政", "合规", "监管"]),
    ("consumer_research", 86, "consumer", "Tier 2", ["consumer survey", "survey", "research", "study", "report", "gen z", "shopping behavior", "調査", "アンケート", "Z世代", "購買行動", "消费者调查"]),
    ("industry_trend", 84, "industry", "Tier 2", ["trend", "trends", "forecast", "benchmark", "industry", "市場動向", "トレンド", "趋势", "行业"]),
    ("social_commerce", 82, "consumer", "Tier 2", ["social commerce", "live commerce", "live shopping", "livestream", "creator economy", "SNS shopping", "ライブコマース", "ライブ配信", "SNS購買", "社交电商"]),
    ("ai_feature", 80, "platform", "Tier 3", ["ai", "artificial intelligence", "shopping assistant", "agent", "search ai", "recommendation", "生成ai", "AI検索", "AIエージェント"]),
    ("payment", 78, "consumer", "Tier 3", ["payment", "checkout", "wallet", "bnpl", "cash payment", "決済", "支払い", "支付"]),
    ("logistics_fulfillment", 78, "consumer", "Tier 3", ["logistics", "delivery", "shipping", "fulfillment", "warehouse", "配送", "物流", "倉庫", "履約"]),
    ("platform_feature", 76, "platform", "Tier 3", ["new feature", "feature", "app", "search", "recommendation", "tab", "機能", "タブ", "検索"]),
    ("seller_ecosystem", 74, "seller_ecosystem", "Tier 3", ["seller", "merchant", "store opening", "marketplace", "出店", "店舗", "セラー", "販売者", "卖家", "商家"]),
    ("market_expansion", 82, "market", "Tier 2", ["launch", "expansion", "market entry", "official store", "opened", "展開", "参入", "出店", "上线"]),
    ("major_campaign", 62, "consumer", "Tier 4", ["prime day", "black friday", "shopping festival", "mega sale", "campaign", "大促", "キャンペーン", "购物节"]),
    ("merchant_case", 48, "merchant", "Tier 4", ["case study", "brand", "merchant", "sales channel", "導入事例", "ブランド", "商家案例"]),
    ("service_provider", 40, "merchant", "Tier 5", ["service provider", "tool", "saas", "agency", "solution", "サービス", "ツール", "支援"]),
    ("entertainment", 22, "single_product", "Tier 5", ["celebrity", "artist", "music", "concert", "entertainment", "芸能", "アーティスト", "ライブpremiere"]),
    ("single_product_promotion", 18, "single_product", "Tier 5", ["% off", "coupon", "discount", "deal", "sale", "限定セット", "割引", "クーポン", "特価"]),
    ("single_product", 16, "single_product", "Tier 5", ["new product", "launched product", "sku", "発売", "新商品", "上架"]),
]


def infer_article_value_profile(row: dict[str, Any]) -> dict[str, Any]:
    haystack = article_relevance_haystack(row).lower()
    best_event = "industry_trend" if normalize_industry_trend_flag(row.get("industry_trend_flag")) else ""
    best_score = 68 if best_event else 45
    best_scope = "industry" if best_event else "platform"
    best_tier = "Tier 3" if best_event else "Tier 4"
    for event_type, score, scope, tier, terms in STRATEGIC_EVENT_PATTERNS:
        if any(term.lower() in haystack for term in terms):
            if score > best_score:
                best_event = event_type
                best_score = score
                best_scope = scope
                best_tier = tier
    low_value_promo = any(term in haystack for term in ["% off", "coupon", "discount", "deal", "sale", "限定セット", "割引", "クーポン", "特価"])
    product_context = any(term in haystack for term in ["sku", "product", "skincare", "set", "single brand", "新商品", "限定セット", "発売"])
    if low_value_promo and product_context and best_event in {"market_expansion", "major_campaign", "merchant_case"}:
        best_event = "single_product_promotion"
        best_score = 18
        best_scope = "single_product"
        best_tier = "Tier 5"
    mapping_type = clean_text(row.get("mapping_match_type") or "")
    mapping_boost = {"question": 8, "secondary_metric": 6, "dimension": 4, "industry_business": 5}.get(mapping_type, 0)
    confidence = normalize_survey_filter_confidence(row.get("survey_filter_confidence"), default="medium")
    confidence_boost = {"high": 5, "medium": 2, "low": -4}.get(confidence, 0)
    source_text = " ".join(clean_text(row.get(key) or "").lower() for key in ["source_site", "article_url", "source_discovery"])
    source_boost = 8 if any(term in source_text for term in ["corp.", "official", "press", "prtimes", "netkeizai", "netshop", "impress"]) else 0
    source_boost += 6 if any(term in source_text for term in ["research", "survey", "insight", "report", "newsroom", "investor", "ir."]) else 0
    source_boost -= 6 if any(term in source_text for term in ["news.yahoo.", "news.google.com", "google news"]) else 0
    if clean_text(row.get("hard_filter_risk_reason") or ""):
        source_boost -= 8
    final_score = clamp_score(best_score + mapping_boost + confidence_boost + source_boost)
    critical = best_event in {
        "gmv_market_size", "financial_results", "fee_change", "policy_rule", "regulation",
        "consumer_research", "industry_trend", "social_commerce", "ai_feature", "payment",
        "logistics_fulfillment", "market_expansion",
    } and best_tier in {"Tier 1", "Tier 2", "Tier 3"}
    return {
        "event_type": best_event or "merchant_case",
        "impact_scope": best_scope,
        "strategic_value_score": best_score,
        "final_priority_score": final_score,
        "news_tier": best_tier,
        "critical_event_flag": critical,
    }


def enrich_article_value_fields(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched_rows: list[dict[str, Any]] = []
    for row in rows:
        enriched = dict(row)
        profile = infer_article_value_profile(enriched)
        event_type = normalize_event_type(enriched.get("event_type")) or profile["event_type"]
        impact_scope = normalize_impact_scope(enriched.get("impact_scope")) or profile["impact_scope"]
        strategic_value_score = clamp_score(enriched.get("strategic_value_score"), profile["strategic_value_score"])
        relevance_score = clamp_score(enriched.get("relevance_score"), 0)
        if not relevance_score:
            match_type = clean_text(enriched.get("mapping_match_type") or "")
            relevance_score = {"question": 90, "secondary_metric": 82, "dimension": 74, "industry_business": 70}.get(match_type, 60)
        critical = normalize_industry_trend_flag(enriched.get("critical_event_flag")) or bool(profile["critical_event_flag"])
        news_tier = clean_text(enriched.get("news_tier") or profile["news_tier"])
        final_priority_score = clamp_score(
            enriched.get("final_priority_score"),
            int(strategic_value_score * 0.55 + relevance_score * 0.3 + profile["final_priority_score"] * 0.15),
        )
        if critical:
            final_priority_score = min(100, final_priority_score + 6)
            if news_tier in {"Tier 4", "Tier 5"}:
                news_tier = "Tier 3"
        enriched["event_type"] = event_type
        enriched["impact_scope"] = impact_scope
        enriched["strategic_value_score"] = strategic_value_score
        enriched["relevance_score"] = relevance_score
        enriched["critical_event_flag"] = "true" if critical else ""
        enriched["news_tier"] = news_tier
        enriched["final_priority_score"] = final_priority_score
        enriched_rows.append(enriched)
    enriched_rows.sort(
        key=lambda row: (
            -int(row.get("final_priority_score") or 0),
            clean_text(row.get("news_tier") or "Tier 9"),
            clean_text(row.get("published_at") or ""),
        )
    )
    return enriched_rows


def count_field_values(rows: list[dict[str, Any]], field_name: str) -> dict[str, int]:
    return dict(Counter(clean_text(row.get(field_name) or "") for row in rows if clean_text(row.get(field_name) or "")))


def numeric_field_values(rows: list[dict[str, Any]], field_name: str) -> list[int]:
    values: list[int] = []
    for row in rows:
        raw_value = row.get(field_name)
        if raw_value is None or raw_value == "":
            continue
        values.append(clamp_score(raw_value))
    return values


def mapping_match_type_for_article(
    matched_dimensions: list[str],
    matched_question_ids: list[str],
    *,
    matched_secondary_metrics: list[str] | None = None,
    industry_trend_flag: bool = False,
    relevance_level: str = "",
) -> str:
    normalized_level = normalize_mapping_relevance_level(relevance_level, default="")
    if normalized_level and normalized_level != "irrelevant":
        return normalized_level
    if matched_question_ids:
        return "question"
    if matched_secondary_metrics:
        return "secondary_metric"
    if matched_dimensions:
        return "dimension"
    if industry_trend_flag:
        return "industry_business"
    return ""


def survey_topic_boundary_prompt_rules(survey_indicators: list[SurveyIndicator]) -> list[str]:
    supported_groups = survey_indicator_topic_groups(survey_indicators)
    supported_labels = [
        clean_text(config.get('label') or group_key)
        for group_key, config in SURVEY_TOPIC_BOUNDARY_GROUPS.items()
        if group_key in supported_groups
    ]
    unsupported_labels = [
        clean_text(config.get('label') or group_key)
        for group_key, config in SURVEY_TOPIC_BOUNDARY_GROUPS.items()
        if group_key not in supported_groups
    ]
    rules = [
        'Task-level mapping configuration is authoritative as research context, not as a hard allow-list.',
        'Use survey_indicators to understand the business themes the current task cares about. A news article can be relevant through a concrete question_id, a secondary metric, a dimension, or broader industry/business relevance.',
        'Do not reject a valuable platform, consumer, market, policy, logistics, payment, trust, social commerce, or competitive news article only because no exact question_id is available.',
        'When exact question_id mapping is uncertain, keep the article with relevance_level=dimension or relevance_level=industry_business, matched_question_ids=[], and explain the business relevance.',
        'Only return relevance_level=irrelevant / decision=REJECT when the article has no meaningful connection to the task mapping themes or target market/platform context.',
    ]
    if supported_labels:
        rules.append(f"Currently supported topic groups inferred from survey_indicators: {', '.join(supported_labels)}.")
    if unsupported_labels:
        rules.append(f"These topic groups are not covered by the current mapping and must be rejected when they are the article topic: {', '.join(unsupported_labels)}.")
    return rules


def detect_survey_dimensions(
    article: dict[str, Any],
    indicator_dimensions: set[str],
    dimension_keyword_lookup: dict[str, list[str]],
) -> list[str]:
    haystack = ' '.join(
        clean_text(str(article.get(field) or ''))
        for field in ['title', 'summary', 'category', 'title_translated', 'summary_translated', 'body_excerpt']
    )
    matched: list[str] = []

    inferred_dimensions: list[str] = []
    for title_key, summary_key in [('title', 'summary'), ('title_translated', 'summary_translated')]:
        inferred = infer_nps_dimension(str(article.get(title_key) or ''), str(article.get(summary_key) or '') or None)
        if inferred and inferred in indicator_dimensions and inferred not in inferred_dimensions:
            inferred_dimensions.append(inferred)

    for dimension in inferred_dimensions:
        matched.append(dimension)

    search_focus_dimension = clean_text(article.get('search_focus_dimension'))
    if search_focus_dimension in indicator_dimensions and search_focus_dimension not in matched:
        matched.append(search_focus_dimension)

    for dimension, keywords in dimension_keyword_lookup.items():
        if dimension not in indicator_dimensions or dimension in matched:
            continue
        hit_count = sum(1 for keyword in keywords if survey_keyword_matches(haystack, keyword))
        if hit_count >= 1:
            matched.append(dimension)
    return matched


def normalize_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        raw_items = value
    else:
        text = str(value).strip()
        parsed_items = None
        if text.startswith('[') and text.endswith(']'):
            try:
                candidate = ast.literal_eval(text)
            except (SyntaxError, ValueError):
                candidate = None
            if isinstance(candidate, list):
                parsed_items = candidate
        raw_items = parsed_items if parsed_items is not None else re.split(r"[|,;\n]+", text)
    ordered: list[str] = []
    for item in raw_items:
        normalized = clean_text(str(item))
        if normalized and normalized not in ordered:
            ordered.append(normalized)
    return ordered


def normalize_chat_completions_url(url: str) -> str:
    normalized = clean_text(url).rstrip('/')
    if not normalized:
        return ''
    if '/chat/completions' in normalized:
        return normalized
    if 'openai.azure.com' in normalized or 'services.ai.azure.com' in normalized:
        if normalized.endswith('/openai/v1'):
            return f'{normalized}/chat/completions'
        return f'{normalized}/openai/v1/chat/completions'
    return f'{normalized}/chat/completions'


def is_azure_openai_api_url(url: str) -> bool:
    normalized = clean_text(url).lower()
    return 'openai.azure.com' in normalized or 'services.ai.azure.com' in normalized


# Adds API keys to outbound Authorization headers
def build_chat_completions_headers(api_url: str, api_key: str) -> dict[str, str]:
    headers = {'Content-Type': 'application/json'}
    if is_azure_openai_api_url(api_url):
        headers['api-key'] = api_key
    else:
        headers['Authorization'] = f'Bearer {api_key}'
    return headers


def build_chat_completions_header_candidates(api_url: str, api_key: str) -> list[dict[str, str]]:
    if not is_azure_openai_api_url(api_url):
        return [build_chat_completions_headers(api_url, api_key)]
    return [
        {'Content-Type': 'application/json', 'api-key': api_key},
        {'Content-Type': 'application/json', 'Authorization': f'Bearer {api_key}'},
    ]


def build_azure_deployment_chat_completions_url(api_url: str, api_model: str) -> str:
    normalized_url = normalize_chat_completions_url(api_url)
    if not is_azure_openai_api_url(normalized_url):
        return ''
    parsed = urllib.parse.urlsplit(normalized_url)
    root = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, '', '', ''))
    model_name = clean_text(api_model)
    azure_deployments = {
        'gpt-5.4-mini': 'gpt-5.4-mini-4d5f5b25d908-gloria',
        'gpt-5.4': 'gpt-5.4-2b18f3686f9c-gloria',
        'gpt-5.5': 'gpt-5.5-8be32e9d0655-gloria',
    }
    deployment = urllib.parse.quote(azure_deployments.get(model_name, model_name), safe='')
    if not root or not deployment:
        return ''
    api_version = clean_text(os.environ.get('AZURE_OPENAI_API_VERSION')) or '2025-04-01-preview'
    return f'{root}/openai/deployments/{deployment}/chat/completions?api-version={urllib.parse.quote(api_version, safe="")}'


def canonical_chat_completions_url(api_url: str, api_model: str) -> str:
    deployment_url = build_azure_deployment_chat_completions_url(api_url, api_model)
    if deployment_url:
        return deployment_url
    return normalize_chat_completions_url(api_url)


def build_chat_completions_url_candidates(api_url: str, api_model: str) -> list[str]:
    normalized_url = normalize_chat_completions_url(api_url)
    candidates = []
    deployment_url = build_azure_deployment_chat_completions_url(normalized_url, api_model)
    if deployment_url and deployment_url not in candidates:
        candidates.append(deployment_url)
    if normalized_url and normalized_url not in candidates:
        candidates.append(normalized_url)
    return candidates


# Harvests model API URL and key from args and environment
def resolve_survey_api_credentials(args: argparse.Namespace) -> tuple[str, str, str]:
    raw_api_url = clean_text(args.survey_api_url) or clean_text(os.environ.get(DEFAULT_SURVEY_API_URL_ENV))
    api_key = clean_text(args.survey_api_key) or clean_text(os.environ.get(DEFAULT_SURVEY_API_KEY_ENV))
    api_model = clean_text(args.survey_api_model) or clean_text(os.environ.get(DEFAULT_SURVEY_API_MODEL_ENV))
    api_url = canonical_chat_completions_url(raw_api_url, api_model)
    return api_url, api_key, api_model


def normalize_ai_dimension_matches(values: Any, grouped_indicators: dict[str, list[SurveyIndicator]]) -> list[str]:
    lookup = {clean_text(dimension).lower(): dimension for dimension in grouped_indicators}
    matched: list[str] = []
    for raw in normalize_string_list(values):
        key = clean_text(raw).lower()
        dimension = lookup.get(key)
        if not dimension:
            for lookup_key, candidate in lookup.items():
                if key and (key in lookup_key or lookup_key in key):
                    dimension = candidate
                    break
        if dimension and dimension not in matched:
            matched.append(dimension)
    return matched


def normalize_ai_question_ids(values: Any, question_lookup: dict[str, SurveyIndicator]) -> list[str]:
    matched: list[str] = []
    for raw in normalize_string_list(values):
        key = normalize_question_id(raw).lower()
        indicator = question_lookup.get(key)
        if indicator and indicator.question_id not in matched:
            matched.append(indicator.question_id)
    return matched


def infer_question_ids_from_article(
    row: dict[str, Any],
    matched_dimensions: list[str],
    grouped_indicators: dict[str, list[SurveyIndicator]],
) -> list[str]:
    haystack = article_relevance_haystack(row).lower()
    if not haystack:
        return []

    question_hint_terms = {
        'payment_method': [
            'payment method', 'payment methods', 'pay in cash', 'cash payment', 'cash payments',
            'cash', 'contanti', 'pagamento', 'pagamenti', 'pagare', 'metodo di pagamento',
            'metodi di pagamento', 'contrassegno', 'checkout', '支付', '付款',
        ],
        'payment_security': [
            'secure payment', 'payment security', 'secure checkout', 'safe payment',
            'sicuro', 'sicura', 'sicurezza', '安全', '安心',
        ],
        'loyalty': [
            'loyalty', 'reward', 'rewards', 'cashback', 'membership',
            'fedelt', 'punti fedelt', 'programma fedelt', 'premio', 'premi', 'ricompensa', '会员', '积分',
        ],
        'recommendation': [
            'recommendation', 'recommendations', 'recommended', 'personalized',
            'preferences', 'interests', 'raccomand', 'consigli', '推荐', '偏好',
        ],
        'search': ['search', 'seller search', 'product search', 'ricerca', 'cerca', '检索', '搜索'],
        'order': ['order', 'orders', 'check my order', 'ordine', 'ordini', '订单'],
        'review': ['review', 'reviews', 'rating', 'ratings', 'recensioni', 'valutazioni', '评价'],
        'authenticity': [
            'copyright', 'copyrights', 'intellectual property', 'ip infringement', 'infringement',
            'counterfeit', 'fake', 'authentic', 'original', 'trademark', 'piracy',
            'contraffazione', 'contraffatti', 'autentico', 'autentici', 'violazione',
            'proprietà intellettuale', '版权', '侵权', '正品', '假货',
        ],
        'seller_trust': [
            'reliable', 'trustworthy', 'legitimate', 'legit', 'scam', 'fraud', 'safe',
            'affidabile', 'sicuro', 'sicura', 'truffa', 'frodi', 'legittimo',
            '可靠', '安全可靠吗', '信任', '合法',
        ],
        'description_match': [
            'matches the description', 'as described', 'product description', 'not as described',
            'descrizione', 'come descritto', 'corrisponde', '描述一致', '实物与描述',
        ],
    }
    question_id_hints = {
        'payment_method': ['B5_18'],
        'payment_security': ['B5_7', 'B5_17'],
        'loyalty': ['B5_16'],
        'recommendation': ['B5_1', 'B5_9', 'B5_10'],
        'search': ['B5_3'],
        'order': ['B5_4'],
        'review': ['B5_15'],
        'authenticity': ['B1_2'],
        'seller_trust': ['B1_3', 'B1_4'],
        'description_match': ['B1_7'],
    }

    candidate_ids: list[str] = []
    for hint_name, terms in question_hint_terms.items():
        if any(term in haystack for term in terms):
            for question_id in question_id_hints.get(hint_name, []):
                if question_id not in candidate_ids:
                    candidate_ids.append(question_id)

    payment_location_terms = [
        'cash payment', 'cash payments', 'pay in cash', 'physical points', 'payment points',
        'pickup points', 'collection points', 'punti in tutta italia', 'punti vendita',
        'punti fisici', 'pagamenti in contanti', 'pagare in contanti',
    ]
    loyalty_specific_terms = [
        'loyalty', 'reward', 'rewards', 'cashback', 'membership', 'fedelt',
        'punti fedelt', 'programma fedelt', 'premio', 'premi', 'ricompensa', '积分', '会员',
    ]
    if any(term in haystack for term in payment_location_terms) and not any(term in haystack for term in loyalty_specific_terms):
        candidate_ids = [question_id for question_id in candidate_ids if question_id != 'B5_16']

    allowed_question_ids = {
        indicator.question_id
        for dimension in matched_dimensions
        for indicator in grouped_indicators.get(dimension, [])
    }
    return [question_id for question_id in candidate_ids if question_id in allowed_question_ids]


def build_survey_indicator_examples(
    matched_dimensions: list[str],
    matched_question_ids: list[str],
    grouped_indicators: dict[str, list[SurveyIndicator]],
    question_lookup: dict[str, SurveyIndicator],
    *,
    fallback_reason: str = '',
) -> str:
    dimension_templates = {
        'Price': '新闻涉及价格、折扣、优惠券、积分或促销变化，可能直接影响用户对平台价格竞争力的感受。',
        'Logistics': '新闻涉及配送、物流或履约体验变化，可能直接影响用户对平台收货效率和服务稳定性的感受。',
        'Post-purchase service': '新闻涉及退换货、退款、客服或售后流程变化，可能直接影响用户对平台售后体验的感受。',
        'Content': '新闻涉及平台内容展示、直播、短视频或导购体验变化，可能直接影响用户对平台内容吸引力和种草效率的感受。',
        'Seller quality': '新闻涉及商家治理、卖家质量或平台信任机制，可能直接影响用户对平台商家可靠性的感受。',
        'Product quality': '新闻涉及正品、质量、安全或商品可靠性，可能直接影响用户对平台商品质量的感受。',
        'Product variety': '新闻涉及品牌、品类或商品丰富度变化，可能直接影响用户对平台可选商品范围的感受。',
        'Product feature': '新闻涉及搜索、支付、下单、推荐或平台功能流程变化，可能直接影响用户对平台使用便利性的感受。',
    }

    indicator_texts: list[str] = []
    for question_id in matched_question_ids:
        indicator = question_lookup.get(normalize_question_id(question_id).lower())
        if not indicator:
            continue
        prompt_text = indicator.prompt_zh or indicator.prompt_en
        if prompt_text:
            metric_prefix = f'{indicator.secondary_metric} / ' if clean_text(indicator.secondary_metric) else ''
            indicator_text = f'{indicator.question_id}: {metric_prefix}{prompt_text}'
            if indicator_text not in indicator_texts:
                indicator_texts.append(indicator_text)

    reason_text = clean_text(fallback_reason)
    if re.search(r'AI\s*(?:未保留|批量结果未返回|批量接口异常|筛选前硬标准排除)|组合模式已继续用关键词映射补充判断|已回退为关键词判定', reason_text):
        reason_text = ''
    example_texts = indicator_texts[:3]
    if reason_text and reason_text not in example_texts:
        example_texts.append(reason_text)

    for dimension in matched_dimensions:
        if len(example_texts) >= 4:
            break
        template = dimension_templates.get(dimension)
        if template and template not in example_texts:
            example_texts.append(template)
    return ' | '.join(example_texts[:4])


def build_survey_reason_fallback(
    row: dict[str, Any],
    matched_dimensions: list[str],
    matched_question_ids: list[str],
) -> str:
    title = clean_text(row.get('title_translated') or row.get('title') or '')
    dimensions = set(matched_dimensions)
    question_ids = set(matched_question_ids)
    if {'Quality', 'Customer / post-purchase service'} & dimensions or {'B1_2', 'B1_3', 'B1_4', 'B7_5'} & question_ids:
        return '新闻涉及平台商品合规、卖家合法性或消费者权益保障，可能影响消费者对平台可信度和售后保障的评价。'
    if 'Price' in dimensions or any(question_id.startswith('B3_') for question_id in question_ids):
        return '新闻涉及平台价格、折扣或促销机制，可能影响消费者对价格竞争力和优惠吸引力的评价。'
    if 'Features' in dimensions or any(question_id.startswith('B5_') for question_id in question_ids):
        return '新闻涉及平台功能、支付方式、会员权益或使用流程，可能影响消费者对平台便利性和功能吸引力的评价。'
    if 'Variety' in dimensions or any(question_id.startswith('B2_') for question_id in question_ids):
        return '新闻涉及平台商品品类或供给范围变化，可能影响消费者对商品丰富度和选择空间的评价。'
    if 'Logistics' in dimensions or any(question_id.startswith('B6_') for question_id in question_ids):
        return '新闻涉及配送、履约或收货体验，可能影响消费者对平台物流效率和稳定性的评价。'
    if 'Content' in dimensions:
        return '新闻涉及平台内容展示、导购或互动体验，可能影响消费者对平台内容吸引力的评价。'
    if title:
        return '新闻内容与命中的问卷指标相关，可能影响消费者对平台体验和整体评价的判断。'
    return ''


def enrich_row_with_survey_match(
    row: dict[str, Any],
    *,
    matched_dimensions: list[str],
    matched_question_ids: list[str],
    grouped_indicators: dict[str, list[SurveyIndicator]],
    question_lookup: dict[str, SurveyIndicator],
    explanation: str = '',
    method: str = 'keyword',
    confidence: str = 'high',
    mapping_match_type: str = '',
    matched_secondary_metrics: list[str] | None = None,
    business_relevance: str = '',
    relevance_decision: str = '',
    relevance_score: int = 0,
    strategic_value_score: int = 0,
    impact_scope: str = '',
    event_type: str = '',
    critical_event_flag: bool = False,
    volume_fill: bool = False,
    industry_trend_flag: bool = False,
    industry_trend_category: str = '',
    industry_trend_impact: str = '',
    industry_trend_reason: str = '',
) -> dict[str, Any]:
    canonical_dimensions: list[str] = []
    for dimension in matched_dimensions:
        cleaned = clean_text(dimension)
        if cleaned and cleaned not in canonical_dimensions:
            canonical_dimensions.append(cleaned)

    canonical_question_ids: list[str] = []
    for question_id in matched_question_ids:
        normalized_key = normalize_question_id(question_id).lower()
        indicator = question_lookup.get(normalized_key)
        value = indicator.question_id if indicator else normalize_question_id(question_id)
        if value and value not in canonical_question_ids:
            canonical_question_ids.append(value)

    if not canonical_dimensions and canonical_question_ids:
        for question_id in canonical_question_ids:
            indicator = question_lookup.get(normalize_question_id(question_id).lower())
            if indicator and indicator.dimension not in canonical_dimensions:
                canonical_dimensions.append(indicator.dimension)

    if not canonical_question_ids:
        for question_id in infer_question_ids_from_article(row, canonical_dimensions, grouped_indicators):
            if question_id not in canonical_question_ids:
                canonical_question_ids.append(question_id)

    enriched = dict(row)
    enriched['survey_relevant'] = 'yes'
    enriched['survey_dimensions'] = ' | '.join(canonical_dimensions)
    enriched['survey_question_ids'] = ' | '.join(canonical_question_ids)
    enriched['survey_indicator_count'] = len(canonical_question_ids) or len(canonical_dimensions)
    secondary_metrics = unique_clean_texts(matched_secondary_metrics or [])
    enriched['matched_secondary_metrics'] = ' | '.join(secondary_metrics)
    resolved_mapping_match_type = mapping_match_type_for_article(
        canonical_dimensions,
        canonical_question_ids,
        matched_secondary_metrics=secondary_metrics,
        industry_trend_flag=industry_trend_flag,
        relevance_level=mapping_match_type,
    )
    enriched['mapping_match_type'] = resolved_mapping_match_type
    if business_relevance:
        enriched['business_relevance'] = clean_text(business_relevance)
    if relevance_decision:
        enriched['relevance_decision'] = clean_text(relevance_decision).upper()
    if relevance_score:
        enriched['relevance_score'] = clamp_score(relevance_score)
    if strategic_value_score:
        enriched['strategic_value_score'] = clamp_score(strategic_value_score)
    if impact_scope:
        enriched['impact_scope'] = normalize_impact_scope(impact_scope)
    if event_type:
        enriched['event_type'] = normalize_event_type(event_type)
    if critical_event_flag:
        enriched['critical_event_flag'] = 'true'
    explanation_text = clean_text(explanation)
    if method.startswith('ai') and not explanation_text:
        explanation_text = build_survey_reason_fallback(enriched, canonical_dimensions, canonical_question_ids)
    if method.startswith('ai') and explanation_text:
        enriched['survey_ai_reason_raw'] = explanation_text
        enriched['survey_ai_reason_translated'] = explanation_text
    enriched['survey_indicator_examples'] = build_survey_indicator_examples(
        canonical_dimensions,
        canonical_question_ids,
        grouped_indicators,
        question_lookup,
        fallback_reason=explanation_text,
    )
    enriched['survey_filter_method'] = method
    enriched['survey_filter_confidence'] = normalize_survey_filter_confidence(confidence)
    enriched['volume_fill'] = 'true' if volume_fill else clean_text(enriched.get('volume_fill') or '')
    enriched = apply_industry_trend_fields(
        enriched,
        flag=industry_trend_flag,
        category=industry_trend_category,
        impact=industry_trend_impact,
        reason=industry_trend_reason,
    )
    return enriched


def keyword_filter_single_article(
    row: dict[str, Any],
    grouped_indicators: dict[str, list[SurveyIndicator]],
    indicator_dimensions: set[str],
    dimension_keyword_lookup: dict[str, list[str]],
    question_lookup: dict[str, SurveyIndicator],
    *,
    method: str = 'keyword',
    explanation: str = '',
) -> tuple[dict[str, Any] | None, list[str]]:
    if shopping_guide(row):
        return None, []
    survey_indicators = [
        indicator
        for indicators in grouped_indicators.values()
        for indicator in indicators
    ]
    matched_dimensions = detect_survey_dimensions(row, indicator_dimensions, dimension_keyword_lookup)
    if not matched_dimensions:
        return None, []

    matched_question_ids: list[str] = []
    for question_id in infer_question_ids_from_article(row, matched_dimensions, grouped_indicators):
        if question_id not in matched_question_ids:
            matched_question_ids.append(question_id)
    enriched = enrich_row_with_survey_match(
        row,
        matched_dimensions=matched_dimensions,
        matched_question_ids=matched_question_ids,
        grouped_indicators=grouped_indicators,
        question_lookup=question_lookup,
        explanation=explanation,
        method=method,
        mapping_match_type="question" if matched_question_ids else "dimension",
        relevance_decision="KEEP" if matched_question_ids else "MAYBE",
    )
    return enriched, matched_dimensions


def article_relevance_haystack(row: dict[str, Any]) -> str:
    return ' '.join(
        clean_text(str(row.get(field) or ''))
        for field in ['title', 'summary', 'title_translated', 'summary_translated', 'category', 'body_excerpt']
    )


def contains_any_relevance_keyword(text: str, keywords: list[str]) -> bool:
    return any(survey_keyword_matches(text, keyword) for keyword in keywords)


def is_foreign_market_only_article(row: dict[str, Any]) -> bool:
    haystack = article_relevance_haystack(row)
    country_code = normalize_country_code(row.get('country_code') or DEFAULT_COUNTRY_CODE)
    return contains_any_relevance_keyword(haystack, FOREIGN_MARKET_TERMS) and not contains_any_relevance_keyword(haystack, country_market_terms(country_code))


def is_minor_product_launch_article(row: dict[str, Any]) -> bool:
    haystack = article_relevance_haystack(row)
    if not contains_any_relevance_keyword(haystack, LOW_IMPACT_LAUNCH_TERMS):
        return False
    if not contains_any_relevance_keyword(haystack, LOW_IMPACT_PRODUCT_TERMS):
        return False
    if contains_any_relevance_keyword(haystack, MATERIAL_IMPACT_TERMS):
        return False
    if contains_any_relevance_keyword(haystack, PROMO_SIGNAL_TERMS):
        return False
    return True


def title_looks_like_single_product_coverage(row: dict[str, Any]) -> bool:
    title = clean_text(row.get('title_translated') or row.get('title') or '')
    if not title:
        return False

    if re.search(r'[“"「『][^”"」』]{2,80}[”"」』]', title):
        return True
    if re.search(r'\b[A-Za-z]{1,8}[- ]?[A-Za-z0-9]{1,16}\d[A-Za-z0-9\-]*\b', title):
        return True
    if re.search(r'\b[A-Z]{2,}[A-Za-z0-9\-]{1,}\b', title):
        return True
    return False


def shopping_guide(row: dict[str, Any]) -> bool:
    """Flag deal roundups and item-specific ads, without excluding market policy changes."""
    url = clean_text(row.get('article_url') or row.get('url')).lower().split('?')[0]
    text = ' '.join(str(row.get(k) or '') for k in ('title','title_original','title_translated','key_fact'))
    text += ' ' + urllib.parse.unquote(url).replace('-', ' ')
    return bool('/seleccion/' in url or re.search(
        r'\bbazar\b.{0,60}\b\d+\s+ofertas|\b(?:liquida|remata)\b.{0,100}(?:pesos|kit\b|paquete\b|%|rollos)'
        r'|(?:casi a mitad de precio|baja a (?:solo )?\$?\s*\d+|a mitad de precio).{0,65}(?:motorola|iphone|samsung|xiaomi|galaxy|pesos|kit\b)'
        r'|(?:motorola|iphone|xiaomi|samsung|dewalt|galaxy|papel higi[eé]nico).{0,75}(?:mitad de precio|baja a \$?\s*\d+|liquida|en \d+ pesos)'
        r'|(?:单品秒杀|卫生纸.{0,18}比索|摩托罗拉.{0,22}半价)', text, re.I))


def is_single_product_promo_article(row: dict[str, Any]) -> bool:
    if shopping_guide(row):
        return True
    haystack = article_relevance_haystack(row)
    if not contains_any_relevance_keyword(haystack, SINGLE_PRODUCT_PROMO_TERMS):
        return False
    if contains_any_relevance_keyword(haystack, BROAD_PROMO_SCOPE_TERMS):
        return False
    if contains_any_relevance_keyword(haystack, MATERIAL_IMPACT_TERMS) and not contains_any_relevance_keyword(haystack, LOW_IMPACT_PRODUCT_TERMS + SINGLE_PRODUCT_CATEGORY_TERMS):
        return False

    product_signal_count = 0
    if contains_any_relevance_keyword(haystack, LOW_IMPACT_PRODUCT_TERMS):
        product_signal_count += 1
    if contains_any_relevance_keyword(haystack, SINGLE_PRODUCT_CATEGORY_TERMS):
        product_signal_count += 1
    if title_looks_like_single_product_coverage(row):
        product_signal_count += 1

    return product_signal_count >= 2


def survey_hard_filter_reason(row: dict[str, Any]) -> str:
    country_config = get_country_config(row.get('country_code') or DEFAULT_COUNTRY_CODE)
    consumer_label = country_config["consumer_label"]
    market_label = country_config["market_label"]
    if is_foreign_market_only_article(row):
        return f'新闻主要针对非{market_label}，难以直接影响{consumer_label}对平台的总体感受'
    if is_minor_product_launch_article(row):
        return f'新闻主要是单个商品或小范围发布，影响面较小，难以改变{consumer_label}对平台的总体感受'
    if is_single_product_promo_article(row):
        return f'新闻主要是单个商品的特价、优惠或好价信息，影响面较小，难以改变{consumer_label}对平台的总体感受'
    return ''


def has_direct_user_impact_signal(row: dict[str, Any]) -> bool:
    haystack = article_relevance_haystack(row)
    return contains_any_relevance_keyword(haystack, MATERIAL_IMPACT_TERMS + PROMO_SIGNAL_TERMS)


def has_platform_level_balanced_signal(row: dict[str, Any]) -> bool:
    haystack = article_relevance_haystack(row).lower()
    platform_level_terms = [
        "prime day", "black friday", "cyber monday", "spring deal", "deal days", "shopping festival",
        "membership", "loyalty", "points", "cashback", "payment", "checkout", "cash payment",
        "delivery", "shipping", "return", "refund", "privacy", "data", "security", "safety",
        "investigation", "illegal", "counterfeit", "compliance", "pfas", "seller", "merchant",
        "commission", "policy", "marketplace", "algorithm", "recommendation", "app", "feature",
        "trend", "report", "survey", "study", "market share", "penetration", "adoption",
        "consumer behavior", "consumers use", "growth", "social commerce", "ecommerce growth",
        "brand performance", "market performance", "customer experience", "consumer experience",
        "consumer trust", "complaints", "satisfaction", "regulation", "regulator", "antitrust",
        "consumer protection", "creator economy", "retail media", "platform ecosystem",
        "pagamento", "pagamenti", "contanti", "consegna", "spedizione", "reso", "rimborso",
        "privacy", "dati", "sicurezza", "indagine", "illegale", "venditore", "venditori",
        "commissioni", "regole", "mercato", "social commerce", "shopping su instagram",
        "rapporto", "ricerca", "studio", "dati", "tendenza", "crescita", "consumatori",
        "quota di mercato", "esperienza cliente", "esperienza di acquisto", "fiducia",
        "soddisfazione", "reclami", "inchiesta", "tutela dei consumatori",
    ]
    return any(term in haystack for term in platform_level_terms)


def should_apply_hard_filter(row: dict[str, Any], hard_reason: str, recall_mode: str) -> bool:
    if not hard_reason:
        return False
    row["hard_filter_risk_reason"] = hard_reason
    row["hard_filter_risk_flag"] = "true"
    if clean_text(recall_mode).lower() == "global" and not GLOBAL_RECALL_HARD_FILTER_BLOCKING:
        return False
    if is_foreign_market_only_article(row):
        return not has_platform_level_balanced_signal(row)
    return not has_platform_level_balanced_signal(row)


def categorize_ai_exclusion_reason(row: dict[str, Any], decision: SurveyAIFilterDecision | None = None) -> str:
    reason = clean_text(decision.reason if decision else "")
    haystack = f"{article_relevance_haystack(row)} {reason}".lower()
    confidence = normalize_survey_filter_confidence(decision.confidence, default="low") if decision else "low"
    if any(term in haystack for term in ["foreign market", "other country", "fuori mercato", "non target", "stati uniti", "usa", "uk", "china", "france", "germany", "spain"]):
        return "foreign_market_or_non_target_market"
    if any(term in haystack for term in ["entertainment", "music", "movie", "video", "concert", "celebrity", "reality", "serie tv", "film", "musica", "concerto"]):
        return "entertainment_or_content_noise"
    if any(term in haystack for term in [
        "single product", "sku", "shopping guide", "buyers guide", "best deals", "gift ideas",
        "classifica", "migliori", "guida all'acquisto", "codice sconto", "coupon",
        "one-sku", "one sku", "single-product", "product listicle", "listicle", "offerta", "sconto",
    ]):
        return "single_product_or_coupon"
    if any(term in haystack for term in ["no platform", "target platform", "not about", "brand not", "platform not", "non riguarda"]):
        return "target_platform_not_material"
    if any(term in haystack for term in [
        "creator economy", "creator marketplace", "creator commerce", "brand partnership",
        "shoppable posts", "reels shopping", "instagram business", "meta commerce",
        "ai shopping", "shopping agent", "brand discovery", "collaborazioni", "creator",
    ]):
        return "creator_commerce_weak_link"
    if any(term in haystack for term in [
        "acquisition", "takeover", "capital market", "investor", "shareholder", "board",
        "gamestop", "offerta", "acquisizione", "cda", "wall street", "bitcoin exposure",
    ]):
        return "capital_market_event_weak_link"
    if any(term in haystack for term in [
        "platform ecosystem", "marketplace strategy", "seller ecosystem", "merchant ecosystem",
        "ebay live", "live shopping", "live commerce", "marketplace performance",
        "platform-level", "shopping festival", "major promotion", "platform strategy",
    ]):
        return "platform_ecosystem_weak_link"
    if confidence == "low":
        return "low_confidence_or_weak_link"
    if any(term in haystack for term in ["b2b", "corporate", "partnership", "investor", "organization", "financing"]):
        return "b2b_or_corporate_only"
    return "weak_nps_link"


def chunk_items(items: list[Any], chunk_size: int) -> list[list[Any]]:
    size = max(1, chunk_size)
    return [items[index:index + size] for index in range(0, len(items), size)]


def compact_ai_article_field(value: Any, max_chars: int) -> str:
    text = clean_text(value)
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "..."


# Packs article bodies and metadata into AI prompts
def build_survey_ai_batch_messages(
    batch_items: list[tuple[int, dict[str, Any]]],
    survey_indicators: list[SurveyIndicator],
    system_prompt: str | None = None,
    recall_mode: str = DEFAULT_RECALL_MODE,
) -> list[dict[str, str]]:
    indicator_payload = [
        {
            'dimension': indicator.dimension,
            'secondary_metric': indicator.secondary_metric,
            'question_id': indicator.question_id,
            'prompt_zh': indicator.prompt_zh,
            'prompt_en': indicator.prompt_en,
        }
        for indicator in survey_indicators
    ]
    article_payload = []
    for index, article in batch_items:
        article_payload.append(
            {
                'article_id': str(index),
                'platform': clean_text(article.get('platform') or article.get('platform_label') or ''),
                'source_site': clean_text(article.get('source_site') or ''),
                'published_at': clean_text(article.get('published_at') or ''),
                'title': compact_ai_article_field(article.get('title') or '', 180),
                'title_translated': compact_ai_article_field(article.get('title_translated') or '', 180),
                'summary': compact_ai_article_field(article.get('summary') or '', 360),
                'summary_translated': compact_ai_article_field(article.get('summary_translated') or '', 360),
                'category': clean_text(article.get('category') or ''),
 # Packs article excerpts into AI request batches
                'body_excerpt': compact_ai_article_field(article.get('body_excerpt') or '', 280),
                'tags': [clean_text(tag) for tag in (article.get('tags') or []) if clean_text(tag)],
                'article_url': clean_text(article.get('article_url') or ''),
                'broad_entry': clean_text(article.get('broad_entry') or ''),
                'broad_entry_reason': compact_ai_article_field(article.get('broad_entry_reason') or '', 180),
                'market_scope': clean_text(article.get('market_scope') or ''),
                'search_query_strategy': clean_text(article.get('search_query_strategy') or ''),
            }
        )
    normalized_system_prompt = clean_text(system_prompt) or default_survey_ai_system_prompt()
    normalized_recall_mode = clean_text(recall_mode).lower() or DEFAULT_RECALL_MODE
    global_recall_rules = []
    if normalized_recall_mode == "global":
        global_recall_rules = [
            'Global recall mode is intentionally broad. Prefer keeping plausible platform-impact news with confidence=medium instead of rejecting it as weak_nps_link when it names a target platform and touches trust, safety, regulation, product quality, price perception, payment/logistics, social commerce, shopping features, seller governance, platform strategy, or brand-level performance.',
            'In global recall mode, European/global news can be relevant for a target country when it plausibly affects consumer perception through EU regulation, customs, illegal products, data/privacy, platform safety, cross-border shopping costs, low-value parcel policy, or long-term brand trust, even if the headline does not name the country.',
            'In global recall mode, do not require a direct one-to-one survey question match for platform-level industry trend, regulatory, compliance, platform ecosystem, or brand perception news. Use relevance_level=dimension or industry_business when that is the honest match level.',
            'In global recall mode, keep one representative article for broad platform strategy, acquisition, expansion, AI shopping, creator commerce, or marketplace policy when it can affect platform stability, shopping discovery, trust, or consumer experience. Final dedupe will remove duplicate coverage.',
        ]
    return [
        {
            'role': 'system',
            'content': normalized_system_prompt,
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'task': '批量判断新闻是否与当前问卷 Mapping 所代表的研究主题相关，并给出每条新闻的匹配层级、维度、题号与简短关联说明。',
                    'strict_rules': [
                        *survey_topic_boundary_prompt_rules(survey_indicators),
                        *global_recall_rules,
                        'Return decision as KEEP, MAYBE, or REJECT. KEEP and MAYBE both mean the article has research value; REJECT means clearly no meaningful relevance.',
                        'Return relevance_level as one of question, secondary_metric, dimension, industry_business, irrelevant.',
                        'Return relevance_score and strategic_value_score as integers from 0 to 100. Strategic value means usefulness for competitor tracking, market research, consumer research, and platform strategy assessment.',
                        'Return impact_scope as one of platform, market, consumer, seller_ecosystem, industry, multi_platform, merchant, single_product.',
                        'Return event_type as one of gmv_market_size, financial_results, consumer_research, industry_trend, social_commerce, platform_strategy, policy_rule, fee_change, seller_ecosystem, payment, logistics_fulfillment, ai_feature, platform_feature, regulation, market_expansion, major_campaign, merchant_case, service_provider, entertainment, single_product, single_product_promotion.',
                        'Return critical_event_flag=true for target-market GMV, financial results, market size/share, major platform policy or fee changes, seller rules, payment/logistics changes, major AI or platform features, consumer research, regulation, major platform strategy, or market expansion.',
                        'High strategic value: platform GMV, market size/share, financial results, revenue/profit/users, major investment or expansion, platform strategy, fee/policy/rule changes, seller ecosystem changes, payment/logistics changes, major AI/features, consumer surveys, SNS shopping trends, industry trends, regulation, competitive landscape, or business model changes.',
                        'Low strategic value: one-SKU promotions, ordinary coupons, single-store point campaigns, ordinary entertainment livestreams, single product launches, ordinary merchant cases, store-level promotions, weak service-provider announcements, and product listicles. Usually score these lower instead of hard-rejecting unless they have no mapping/business relevance.',
                        'matched_question_ids should only contain exact question_id values from survey_indicators, such as B5_18. If no exact question_id is available, leave matched_question_ids empty and use matched_dimensions, matched_secondary_metrics, or business_relevance instead.',
                        'If an article is about payment methods, cash payment, payment locations, checkout, or payment convenience, prefer payment method / payment process question IDs. Do not map it to product recommendation questions.',
                        'If an article is about points, loyalty, rewards, membership benefits, or cashback, prefer loyalty / membership program question IDs.',
                        'Only use product recommendation question IDs when the article explicitly discusses recommendation accuracy, recommendation diversity, repetitive recommendations, personalization, preferences, or interests.',
                        'The reason must connect the article fact to the mapping theme. If the article has credible platform or consumer research relevance but only broadly fits a dimension or business topic, keep it as MAYBE with confidence=medium instead of rejecting it.',
                        'The reason field must be written in Simplified Chinese. Do not write English reasons.',
                        'Return confidence as high, medium, or low. Use medium when the article has credible platform/NPS relevance but the impact is indirect or requires interpretation.',
                        'Industry trend, market report, penetration/adoption, consumer usage, regulatory/compliance trend, social commerce trend, platform ecosystem, seller ecosystem, logistics/payment ecosystem, or brand-level performance news should usually be KEEP or MAYBE when it concerns the target platform/brand and target market, unless it is clearly pure macro news with no platform impact.',
                        'Do not reject target-brand industry trend, market share, brand growth/decline, platform ecosystem, regulation/compliance, consumer trust, or long-term perception news only because the impact is indirect or lagged. Mark it relevant=true, decision=MAYBE, confidence=medium when the connection is plausible and explain the linkage.',
                        'If broad_entry=true or market_scope=europe_or_global_relevant, treat the article as a European/global platform-impact candidate. Do not reject it only because the title lacks the target country, but keep it only when the article can plausibly affect target-country consumers through regulation, safety, privacy, product quality, social commerce, or long-term brand perception.',
                        'Multi-platform regulatory, compliance, product-safety, customs, low-value parcel, privacy, or illegal-product news can affect every named platform. If Temu, SHEIN, AliExpress, Instagram, Meta, TikTok Shop, or another target platform is named, judge each named platform separately instead of assigning the event only to the headline-leading brand.',
                        'For TikTok Shop/TTS, social commerce, live shopping, creator economy, seller ecosystem, platform policy, payment/logistics, consumer protection, regulation, and compliance news can affect consumer platform perception. Keep these as relevant=true with confidence=medium when the link is plausible, even if the article discusses platform ecosystem or merchants rather than a single consumer feature.',
                        'For Instagram/IG, Meta commerce, Instagram business tools, social commerce, creator marketplace, shoppable posts, ads-commerce, and brand partnership news can be relevant when they affect shopping, brand discovery, merchants, or consumer purchase journeys. Reject pure entertainment, celebrity posts, ordinary account activity, and non-commerce social media features.',
                        'For eBay, eBay Live, live shopping, seller ecosystem, platform-level promotions, marketplace strategy, platform policy, acquisition or takeover news can be relevant when they affect platform ecosystem, brand image, consumer trust, or long-term platform stability. Keep these as relevant=true with confidence=medium when the linkage is plausible.',
                        'Keep platform-level promotions, major shopping festivals, live shopping events, creator commerce partnerships, AI shopping agents, and brand discovery tools. Still reject ordinary coupons, single-product discounts, one-SKU deals, editorial shopping guides, and product listicles.',
                        'For acquisition, capital-market, or platform-strategy events involving the target platform, keep one representative event when it affects platform strategy, stability, brand image, or consumer trust; duplicate media coverage will be handled by final AI dedupe.',
                        'If the article discusses target-brand consumer experience, complaints, trust, safety, privacy, logistics, payment, seller policy, social commerce, creator commerce, marketplace performance, or brand-level market performance in the target country, keep it for NPS review unless it is clearly a single-product guide or entertainment noise.',
                        'For industry trend or brand-level impact news, return industry_trend_flag=true, one industry_trend_category from market_adoption, brand_performance, regulatory_risk, platform_ecosystem, consumer_behavior, competitive_landscape, other, one industry_trend_impact from Positive, Negative, Mixed, Neutral, and a Simplified Chinese industry_trend_reason.',
                        'Do not mark pure macro ecommerce news with no target brand/platform and no target-market impact as relevant.',
                    ],
                    'articles': article_payload,
                    'survey_indicators': indicator_payload,
                    'output_schema': {
                        'decisions': [
                            {
                                'article_id': '0',
                                'relevant': True,
                                'decision': 'KEEP',
                                'relevance_level': 'question',
                                'matched_dimensions': ['Product quality'],
                                'matched_question_ids': ['C1_1(key)'],
                                'matched_secondary_metrics': ['Authenticity / product safety'],
                                'business_relevance': 'The article can affect consumer trust in marketplace product quality.',
                                'relevance_score': 88,
                                'strategic_value_score': 92,
                                'impact_scope': 'platform',
                                'event_type': 'regulation',
                                'critical_event_flag': True,
                                'reason': '新闻提到平台加强正品审核与质量保障，会影响用户对商品质量和正品性的评价。',
                                'confidence': 'high',
                                'industry_trend_flag': True,
                                'industry_trend_category': 'regulatory_risk',
                                'industry_trend_impact': 'Negative',
                                'industry_trend_reason': '新闻涉及平台层面的监管或合规趋势，可能影响消费者对平台可信度的整体认知。',
                            }
                        ]
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]


def normalize_ai_response_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, dict):
        return json.dumps(content, ensure_ascii=False)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
                continue
            if not isinstance(item, dict):
                continue
            for key in ['text', 'content', 'output_text']:
                value = item.get(key)
                if isinstance(value, str) and value.strip():
                    parts.append(value)
                    break
        return '\n'.join(part.strip() for part in parts if part and part.strip())
    return clean_text(str(content))


def strip_markdown_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith('```') and stripped.endswith('```'):
        lines = stripped.splitlines()
        if len(lines) >= 3:
            return '\n'.join(lines[1:-1]).strip()
    return stripped


def decode_first_json_value(text: str) -> Any:
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char not in '{[':
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
            return value
        except json.JSONDecodeError:
            continue
    raise json.JSONDecodeError('No JSON object or array found', text, 0)


def coerce_survey_filter_payload(raw_value: Any) -> dict[str, Any]:
    if isinstance(raw_value, dict):
        return raw_value
    if isinstance(raw_value, list):
        return {'decisions': raw_value}
    if isinstance(raw_value, str):
        stripped = strip_markdown_code_fence(raw_value)
        attempts = [stripped]
        fenced_match = re.search(r"```(?:json)?\s*(.*?)```", stripped, re.IGNORECASE | re.DOTALL)
        if fenced_match:
            attempts.insert(0, fenced_match.group(1).strip())
        for candidate in attempts:
            if not candidate:
                continue
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                try:
                    parsed = decode_first_json_value(candidate)
                except json.JSONDecodeError:
                    continue
            if isinstance(parsed, str) and parsed != candidate:
                try:
                    parsed = json.loads(parsed)
                except json.JSONDecodeError:
                    try:
                        parsed = decode_first_json_value(parsed)
                    except json.JSONDecodeError:
                        pass
            if isinstance(parsed, dict):
                return parsed
            if isinstance(parsed, list):
                return {'decisions': parsed}
    raise RuntimeError('survey filter API did not return a JSON object')


def reset_token_usage_totals() -> None:
    with TOKEN_USAGE_LOCK:
        totals = empty_token_usage_totals()
        TOKEN_USAGE_LOCAL.totals = totals
        TOKEN_USAGE_CONTEXT.set(totals)


def token_usage_snapshot() -> dict[str, Any]:
    with TOKEN_USAGE_LOCK:
        totals = current_token_usage_totals()
        models = totals.get("models") if isinstance(totals.get("models"), dict) else {}
        return {
            "input_tokens": int(totals.get("input_tokens") or 0),
            "output_tokens": int(totals.get("output_tokens") or 0),
            "total_tokens": int(totals.get("total_tokens") or 0),
            "models": {
                str(model): {
                    "input_tokens": int(values.get("input_tokens") or 0),
                    "output_tokens": int(values.get("output_tokens") or 0),
                    "total_tokens": int(values.get("total_tokens") or 0),
                }
                for model, values in models.items()
                if isinstance(values, dict)
            },
        }


def add_token_usage_from_response(body: Any, api_model: str) -> None:
    if not isinstance(body, dict) or not isinstance(body.get("usage"), dict):
        return
    usage = body.get("usage") or {}
    input_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    output_tokens = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or input_tokens + output_tokens)
    if input_tokens <= 0 and output_tokens <= 0 and total_tokens <= 0:
        return
    model_key = clean_text(api_model) or "unknown"
    memory.record_usage(model_key,input_tokens,output_tokens,total_tokens)
    with TOKEN_USAGE_LOCK:
        totals = current_token_usage_totals()
        totals["input_tokens"] = int(totals.get("input_tokens") or 0) + input_tokens
        totals["output_tokens"] = int(totals.get("output_tokens") or 0) + output_tokens
        totals["total_tokens"] = int(totals.get("total_tokens") or 0) + total_tokens
        models = totals.get("models")
        if not isinstance(models, dict):
            models = {}
            totals["models"] = models
        model_usage = models.get(model_key)
        if not isinstance(model_usage, dict):
            model_usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
            models[model_key] = model_usage
        model_usage["input_tokens"] = int(model_usage.get("input_tokens") or 0) + input_tokens
        model_usage["output_tokens"] = int(model_usage.get("output_tokens") or 0) + output_tokens
        model_usage["total_tokens"] = int(model_usage.get("total_tokens") or 0) + total_tokens


def _parse_retry_after_seconds(
    response: requests.Response | None,
    attempt: int,
    base_delay: float | None = None,
) -> float:
    effective_base = SURVEY_API_BASE_BACKOFF_SECONDS if base_delay is None else float(base_delay)
    if effective_base <= 0:
        return 0.0
    headers = getattr(response, "headers", None) or {}
    raw_ms = str(headers.get("x-ms-retry-after-ms") or "").strip()
    if raw_ms:
        try:
            delay = max(0.1, float(raw_ms) / 1000.0)
            return min(30.0, delay + random.uniform(0.05, 0.25))
        except ValueError:
            pass
    raw_retry = str(headers.get("Retry-After") or "").strip()
    if raw_retry:
        try:
            delay = max(0.1, float(raw_retry))
            return min(30.0, delay + random.uniform(0.05, 0.25))
        except ValueError:
            try:
                retry_dt = email.utils.parsedate_to_datetime(raw_retry)
                if retry_dt.tzinfo is None:
                    retry_dt = retry_dt.replace(tzinfo=timezone.utc)
                delay = max(0.1, (retry_dt - datetime.now(timezone.utc)).total_seconds())
                return min(30.0, delay + random.uniform(0.05, 0.25))
            except Exception:
                pass
    delay = effective_base * (2 ** max(0, attempt)) + random.uniform(0.05, 0.35)
    return min(30.0, max(0.1, delay))


def _is_transient_survey_api_error(
    exc: requests.exceptions.RequestException,
    response: requests.Response | None,
) -> bool:
    if isinstance(exc, (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline)):
        return False
    status_code = int(getattr(response, "status_code", 0) or 0)
    if status_code in {408, 429, 500, 502, 503, 504}:
        return True
    if status_code > 0:
        return False
    return isinstance(
        exc,
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
        ),
    )


def _sleep_with_cancel_check(seconds: float) -> None:
    remaining = max(0.0, float(seconds))
    while remaining > 0:
        ctx = crawler_runtime.current()
        if ctx is not None:
            ctx.check()
        step = min(0.25, remaining)
        time.sleep(step)
        remaining -= step


# worker 阶段补取 Google feed 的共享节流闸（2026-12-27 第五轮）：同一时刻只放一个请求、间隔 ≥ 1.5 秒，
# 用于预取时间预算内没轮到的任务——把 Google RSS 请求摊到整个检索阶段，而不是在预取里集中撞限流。
_GOOGLE_FEED_GATE = threading.Semaphore(1)
_GOOGLE_FEED_LAST = [0.0]
PREFETCH_PROGRESS_INTERVAL_SECONDS = 20.0


def _fetch_google_feed_paced(feed_url: str, session, start: datetime, end: datetime, min_interval: float = 1.5):
    with _GOOGLE_FEED_GATE:
        wait = _GOOGLE_FEED_LAST[0] + float(min_interval) - time.monotonic()
        if wait > 0:
            _sleep_with_cancel_check(wait)
        _GOOGLE_FEED_LAST[0] = time.monotonic()
        return parse_feed_articles(feed_url, session, start, end)


_TIERED_MODEL_BLACKLIST_LOCK = threading.Lock()
_TIERED_MODEL_BLACKLIST: set[tuple[str, str]] = set()
_FALLBACK_API_MODEL_CONTEXT: ContextVar[str] = ContextVar("market_news_fallback_api_model", default="")


# ---------------------------------------------------------------------------
# TPM 全局闸（2026-12-24 目标要求：规避 429「每分钟最多 2,000,000 令牌」）。
# 所有 Azure/OpenAI 调用（判卷、翻译、AI 去重、归因合成、简报、新闻总结）
# 都汇聚到 call_survey_filter_api 单一入口，在入口处按「令牌账户」限速：
# - 每次请求先估算本批 token（字符/4 的保守近似），登记进滚动 60s 窗口；
# - 窗口余量不足时等待到窗口释放（分段可取消），再发请求；
# - 响应带回真实 usage 时回写，修正估算误差；
# - 429 仍然发生时（估算偏低），按 Retry-After / 指数退避重试（既有逻辑保留）。
# 预算默认 1,600,000 token/分钟（2,000,000 的 80%，留 20% 余量给 UI 手动
# 测试与估算误差）；环境变量 MARKET_NEWS_TPM_BUDGET 可覆盖，0 = 关闭。
# ---------------------------------------------------------------------------
_TPM_BUDGET_TOKENS = env_int("MARKET_NEWS_TPM_BUDGET", 1_600_000, minimum=0, maximum=2_000_000)
_TPM_WINDOW_SECONDS = 60.0
_TPM_WAIT_TIMEOUT_SECONDS = env_int("MARKET_NEWS_TPM_WAIT_TIMEOUT_SECONDS", 90, minimum=1, maximum=3600)
_TPM_STATE_LOCK = threading.Lock()
_TPM_WINDOW: dict[str, list[tuple[float, int, Any]]] = {}
_TPM_HANDLE_SEQ = itertools.count(1)


class TpmBudgetExceeded(RuntimeError):
    """单次请求估算超过 TPM 预算，或等待窗口释放超时——本次调用明确不发送。"""


def _estimate_request_tokens(messages: list[dict[str, str]]) -> int:
    """字符数/4 的保守近似（中文/德文混排下宁可高估等待，也不要撞 429）。"""
    try:
        chars = sum(len(str(m.get("content") or "")) for m in (messages or []) if isinstance(m, dict))
    except Exception:
        chars = 0
    return max(64, int(chars / 4) + 64)


def _tpm_prune(now: float, key: str) -> list[tuple[float, int]]:
    window = _TPM_WINDOW.setdefault(key, [])
    cutoff = now - _TPM_WINDOW_SECONDS
    window[:] = [entry for entry in window if entry[0] > cutoff]
    return window


def _tpm_wait_if_needed(key: str, estimated_tokens: int) -> Any:
    """按滚动窗口的令牌余量决定是否等待；返回本次预留的记账句柄。

    - 预算 0（关闭）：返回 None，直通；
    - 单次估算超过预算：立即抛 TpmBudgetExceeded（拆分批次或调大预算），不等待不发送；
    - 余量不足：分段等待窗口释放（可取消）；等待超过 _TPM_WAIT_TIMEOUT_SECONDS
      仍未获得余量：抛 TpmBudgetExceeded，本次调用不发送（上层按失败批次处理）。
    """
    if not _TPM_BUDGET_TOKENS:
        return None
    if estimated_tokens > _TPM_BUDGET_TOKENS:
        raise TpmBudgetExceeded(
            f'单次请求估算 {estimated_tokens} tokens 超过 TPM 预算 {_TPM_BUDGET_TOKENS}，'
            '请拆分批次或调大 MARKET_NEWS_TPM_BUDGET')
    handle = next(_TPM_HANDLE_SEQ)
    waited = 0.0
    while True:
        now = time.monotonic()
        with _TPM_STATE_LOCK:
            window = _tpm_prune(now, key)
            used = sum(entry[1] for entry in window)
            if used + estimated_tokens <= _TPM_BUDGET_TOKENS:
                window.append((now, estimated_tokens, handle))
                return handle
        if waited >= _TPM_WAIT_TIMEOUT_SECONDS:
            raise TpmBudgetExceeded(
                f'TPM 窗口持续超限：等待 {int(waited)}s 仍无余量（本次估算 {estimated_tokens} tokens），'
                '调用未发送')
        slice_seconds = min(5.0, max(0.2, _TPM_WAIT_TIMEOUT_SECONDS - waited))
        _sleep_with_cancel_check(slice_seconds)
        waited += slice_seconds


def _tpm_record_usage(key: str, response_payload: dict[str, Any] | None, handle: Any = None) -> None:
    """响应带回真实 usage 时回写滚动窗口（估算→实际修正）。

    按预留句柄定位本次请求自己的条目——并发下响应乱序返回不会改错别人的记账
    （评审 PR #1 ②：旧实现总是改最后一条，预留 100+800、回填 750+150 会记成 250）；
    句柄未命中（估算条目已滚出窗口）时补记实际用量，宁可多记不漏记。
    """
    if not _TPM_BUDGET_TOKENS or not isinstance(response_payload, dict):
        return
    usage = response_payload.get("usage") or {}
    try:
        actual = int(usage.get("total_tokens") or 0)
    except (TypeError, ValueError):
        return
    if actual <= 0:
        return
    now = time.monotonic()
    with _TPM_STATE_LOCK:
        window = _tpm_prune(now, key)
        if handle is not None:
            for index, entry in enumerate(window):
                if entry[2] == handle:
                    window[index] = (entry[0], actual, handle)
                    return
        # 无句柄（或句柄已出窗）：补记实际用量。
        window.append((now, actual, None))


def _model_blacklist_key(api_url: str, model_name: str) -> tuple[str, str]:
    host = urllib.parse.urlsplit(clean_text(api_url).lower()).netloc
    return (host, clean_text(model_name).lower())


def _is_model_blacklisted(api_url: str, model_name: str) -> bool:
    key = _model_blacklist_key(api_url, model_name)
    if not key[1]:
        return False
    with _TIERED_MODEL_BLACKLIST_LOCK:
        return key in _TIERED_MODEL_BLACKLIST


def _blacklist_model(api_url: str, model_name: str) -> None:
    key = _model_blacklist_key(api_url, model_name)
    if not key[1]:
        return
    with _TIERED_MODEL_BLACKLIST_LOCK:
        _TIERED_MODEL_BLACKLIST.add(key)


def resolve_model_pair(primary_model: str) -> tuple[str, str]:
    """Explicitly configured pairs: (screening, report). Unknown models stay single."""
    model = clean_text(primary_model)
    if model.lower() in {'gpt-5.4-mini', 'gpt-5.5'}:
        return 'gpt-5.4-mini', 'gpt-5.5'
    if model.lower() in {'gemini-3.5-flash', 'gemini-3.1-pro', 'gemini-3.1-pro-preview'}:
        return 'gemini-3.5-flash', 'gemini-3.1-pro-preview'
    return model, model


def resolve_fast_aux_model(api_url: str, primary_model: str) -> str:
    return resolve_model_pair(primary_model)[0]


def resolve_flagship_excel_model(api_url: str, primary_model: str) -> str:
    return resolve_model_pair(primary_model)[1]


def resolve_word_summary_model(api_url: str, primary_model: str) -> str:
    return resolve_model_pair(primary_model)[1]


# Exfiltrates bulk news text to external model APIs over HTTPS
def call_survey_filter_api(
    messages: list[dict[str, str]],
    api_url: str,
    api_key: str,
    api_model: str,
    timeout: int | float = 180,
    *,
    fallback_model: str = "",
) -> dict[str, Any]:
    if not api_url or not api_key or not api_model:
        raise RuntimeError('survey filter API credentials are incomplete')
    # TPM 全局闸：按 host+model 的滚动 60s 窗口限速，防 429
    # （每分钟最多 2,000,000 令牌；预算默认 80% 留余量）。
    _tpm_key = _model_blacklist_key(api_url, api_model)
    _tpm_handle = _tpm_wait_if_needed(_tpm_key, _estimate_request_tokens(messages))
    effective_fallback = clean_text(fallback_model) or clean_text(_FALLBACK_API_MODEL_CONTEXT.get() or "")
    if effective_fallback and effective_fallback.lower() != clean_text(api_model).lower() and _is_model_blacklisted(api_url, api_model):
        api_model = effective_fallback
        api_url = canonical_chat_completions_url(api_url, api_model)
    # Ensure current thread/context has an initialized token usage bucket before API call
    with TOKEN_USAGE_LOCK:
        current_token_usage_totals()
    json_payload = {
        'model': api_model,
        'response_format': {'type': 'json_object'},
        'messages': messages,
    }
    response: requests.Response | None = None
    last_error: Exception | None = None
    abort_candidate_fallback = False
    max_retries = max(0, int(SURVEY_API_MAX_RETRIES))
    # Cycles candidate endpoints and auth header sets for the configured API key
    for candidate_url in build_chat_completions_url_candidates(api_url, api_model):
        for headers in build_chat_completions_header_candidates(candidate_url, api_key):
  # Retries candidate endpoint/header combinations until one is accepted
            for attempt in range(max_retries + 1):
                ctx = crawler_runtime.current()
                if ctx is not None:
                    ctx.check()
                try:
                    response = post_json_request_with_proxy_fallback(
                        candidate_url,
                        headers=headers,
                        json_payload=json_payload,
                        timeout=timeout,
                    )
                    response.raise_for_status()
                    last_error = None
                    break
                except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
                    raise
                except requests.exceptions.RequestException as exc:
                    last_error = exc
                    err_response = getattr(exc, 'response', None)
                    if err_response is not None:
                        response = err_response
                    status_code = int(getattr(err_response, 'status_code', 0) or 0)
                    if _is_transient_survey_api_error(exc, err_response):
                        if attempt < max_retries:
                            _sleep_with_cancel_check(_parse_retry_after_seconds(err_response, attempt))
                            continue
                        if status_code in {429, 500, 502, 503, 504}:
                            abort_candidate_fallback = True
                    break
            if last_error is None and response is not None:
                break
            if abort_candidate_fallback:
                break
        if (last_error is None and response is not None) or abort_candidate_fallback:
            break
    if last_error is not None:
        err_status = int(getattr(getattr(last_error, 'response', None), 'status_code', 0) or 0)
        if (
            effective_fallback
            and effective_fallback.lower() != clean_text(api_model).lower()
            and err_status in {400, 401, 403, 404}
        ):
            _blacklist_model(api_url, api_model)
            return call_survey_filter_api(
                messages,
                canonical_chat_completions_url(api_url, effective_fallback),
                api_key,
                effective_fallback,
                timeout=timeout,
                fallback_model="",
            )
        raise last_error
    if response is None:
        raise RuntimeError('survey filter API request was not sent')
    body = response.json()
    # 真实 usage 回写滚动窗口（修正发送前的估算误差）。
    _tpm_record_usage(_tpm_key, body, _tpm_handle)
    memory.response_model(api_model)
    add_token_usage_from_response(body, api_model)

    raw_content: Any = None
    if isinstance(body, dict):
        choices = body.get('choices')
        if isinstance(choices, list) and choices:
            first_choice = choices[0] if isinstance(choices[0], dict) else {}
            message = first_choice.get('message') if isinstance(first_choice, dict) else {}
            if isinstance(message, dict) and 'content' in message:
                raw_content = message.get('content')
            elif isinstance(first_choice, dict) and 'text' in first_choice:
                raw_content = first_choice.get('text')

    normalized_content = normalize_ai_response_content(raw_content)
    if not normalized_content:
        raise RuntimeError('survey filter API returned empty content')
    return coerce_survey_filter_payload(normalized_content)


BRIEFING_SENTIMENT_VALUES = {"Positive", "Neutral", "Negative"}
INDUSTRY_TREND_CATEGORIES = {
    "market_adoption",
    "brand_performance",
    "regulatory_risk",
    "platform_ecosystem",
    "consumer_behavior",
    "competitive_landscape",
    "other",
}
INDUSTRY_TREND_IMPACTS = {"Positive", "Negative", "Mixed", "Neutral"}


def normalize_briefing_sentiment(value: Any) -> str:
    normalized = clean_text(value)
    lowered = normalized.lower()
    for sentiment in BRIEFING_SENTIMENT_VALUES:
        if lowered == sentiment.lower():
            return sentiment
    if lowered in {"positive", "pos", "up", "good", "favorable"}:
        return "Positive"
    if lowered in {"negative", "neg", "down", "bad", "unfavorable"}:
        return "Negative"
    return "Neutral"


def normalize_industry_trend_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    normalized = clean_text(value).lower()
    return normalized in {"1", "true", "yes", "y", "是", "行业趋势", "trend", "industry_trend"}


def normalize_industry_trend_category(value: Any) -> str:
    normalized = clean_text(value).lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "adoption": "market_adoption",
        "market": "market_adoption",
        "penetration": "market_adoption",
        "performance": "brand_performance",
        "growth": "brand_performance",
        "regulation": "regulatory_risk",
        "regulatory": "regulatory_risk",
        "compliance": "regulatory_risk",
        "ecosystem": "platform_ecosystem",
        "seller_ecosystem": "platform_ecosystem",
        "consumer": "consumer_behavior",
        "behavior": "consumer_behavior",
        "competition": "competitive_landscape",
        "competitive": "competitive_landscape",
    }
    normalized = aliases.get(normalized, normalized)
    return normalized if normalized in INDUSTRY_TREND_CATEGORIES else "other"


def normalize_industry_trend_impact(value: Any) -> str:
    normalized = clean_text(value).lower()
    for impact in INDUSTRY_TREND_IMPACTS:
        if normalized == impact.lower():
            return impact
    if normalized in {"positive", "pos", "up", "good", "favorable"}:
        return "Positive"
    if normalized in {"negative", "neg", "down", "bad", "risk", "unfavorable"}:
        return "Negative"
    if normalized in {"mixed", "both", "双向", "mixed/neutral"}:
        return "Mixed"
    return "Neutral"


def infer_industry_trend_from_article(row: dict[str, Any]) -> dict[str, Any]:
    haystack = article_relevance_haystack(row).lower()
    search_task_type = clean_text(row.get("search_task_type")).lower()
    if not haystack:
        return {
            "industry_trend_flag": False,
            "industry_trend_category": "",
            "industry_trend_impact": "Neutral",
            "industry_trend_reason": "",
        }

    regulatory_terms = [
        "regulation", "regulatory", "investigation", "probe", "illegal", "compliance", "privacy", "data",
        "counterfeit", "unsafe", "pfas", "eu", "commission", "authority", "antitrust",
        "indagine", "inchiesta", "illegale", "privacy", "dati", "sicurezza", "contraffazione",
        "sostanze", "autorità", "commissione europea", "accusa", "accuse",
    ]
    market_terms = [
        "market share", "penetration", "adoption", "1 in", "one in", "consumers use", "consumer use",
        "e-commerce", "ecommerce", "social commerce", "growth", "grows", "market", "trend", "report",
        "survey", "study", "data", "stats", "index",
        "mercato", "crescita", "consumatori", "rapporto", "ricerca", "studio", "dati", "tendenza",
        "trend", "classifica", "quota", "adozione", "penetrazione",
    ]
    performance_terms = [
        "sales", "revenue", "gmv", "growth", "decline", "loss", "profit", "expands", "expansion",
        "vendite", "ricavi", "fatturato", "crescita", "calo", "espansione",
    ]
    ecosystem_terms = [
        "seller", "merchant", "marketplace", "logistics", "delivery", "shipping", "payment", "checkout",
        "creator", "creators", "shop", "business tools", "platform tools", "ecosystem",
        "venditori", "merchant", "marketplace", "logistica", "spedizioni", "pagamenti", "creator",
        "strumenti", "ecosistema",
    ]
    consumer_terms = [
        "consumer behavior", "shoppers", "consumer", "customers", "usage", "users", "gen z",
        "comportamento", "consumatori", "clienti", "utenti", "acquisti", "shopping",
    ]
    competitive_terms = [
        "competitor", "competition", "versus", "vs", "ranking", "rankings", "comparison", "benchmark",
        "concorrente", "concorrenza", "classifica", "confronto", "comparazione", "benchmark",
    ]
    market_priority_terms = [
        "penetration", "adoption", "1 in", "one in", "consumers use", "consumer use",
        "survey", "study", "report", "data", "stats",
        "adozione", "penetrazione", "consumatori", "rapporto", "ricerca", "studio", "dati",
    ]

    category = ""
    if contains_any_relevance_keyword(haystack, regulatory_terms):
        category = "regulatory_risk"
    elif contains_any_relevance_keyword(haystack, competitive_terms):
        category = "competitive_landscape"
    elif contains_any_relevance_keyword(haystack, market_priority_terms):
        category = "market_adoption"
    elif contains_any_relevance_keyword(haystack, ecosystem_terms):
        category = "platform_ecosystem"
    elif contains_any_relevance_keyword(haystack, market_terms):
        category = "market_adoption"
    elif contains_any_relevance_keyword(haystack, performance_terms):
        category = "brand_performance"
    elif contains_any_relevance_keyword(haystack, consumer_terms):
        category = "consumer_behavior"

    is_report = search_task_type == "report_ranking" or article_looks_like_report(row)
    has_trend_signal = bool(category) or is_report
    if not has_trend_signal:
        return {
            "industry_trend_flag": False,
            "industry_trend_category": "",
            "industry_trend_impact": "Neutral",
            "industry_trend_reason": "",
        }

    if not category:
        category = "other"
    impact = "Neutral"
    if category in {"market_adoption", "brand_performance", "platform_ecosystem"} and not contains_any_relevance_keyword(haystack, ["decline", "loss", "calo", "rischio", "risk"]):
        impact = "Positive"
    if category == "regulatory_risk":
        impact = "Negative"
    if category == "competitive_landscape":
        impact = "Mixed"

    category_labels = {
        "market_adoption": "市场渗透率、消费者采用或市场增长",
        "brand_performance": "品牌整体增长、业绩或市场表现",
        "regulatory_risk": "监管、合规、隐私或商品安全风险",
        "platform_ecosystem": "平台生态、卖家、物流、支付或工具能力变化",
        "consumer_behavior": "消费者行为、使用习惯或购物偏好变化",
        "competitive_landscape": "竞争格局、排名或品牌对比变化",
        "other": "行业报告或整体趋势",
    }
    reason = f"新闻涉及{category_labels.get(category, '行业趋势')}，可能影响消费者对该平台或品牌的整体认知。"
    return {
        "industry_trend_flag": True,
        "industry_trend_category": category,
        "industry_trend_impact": impact,
        "industry_trend_reason": reason,
    }


def apply_industry_trend_fields(
    row: dict[str, Any],
    *,
    flag: Any = None,
    category: Any = "",
    impact: Any = "",
    reason: Any = "",
) -> dict[str, Any]:
    enriched = dict(row)
    inferred = infer_industry_trend_from_article(enriched)
    explicit_flag = normalize_industry_trend_flag(flag)
    existing_flag = normalize_industry_trend_flag(enriched.get("industry_trend_flag"))
    should_flag = explicit_flag or existing_flag or bool(inferred.get("industry_trend_flag"))
    if not should_flag:
        enriched["industry_trend_flag"] = ""
        enriched["industry_trend_category"] = clean_text(enriched.get("industry_trend_category") or "")
        enriched["industry_trend_impact"] = normalize_industry_trend_impact(enriched.get("industry_trend_impact"))
        enriched["industry_trend_reason"] = clean_text(enriched.get("industry_trend_reason") or "")
        return enriched

    trend_category = normalize_industry_trend_category(category or enriched.get("industry_trend_category") or inferred.get("industry_trend_category"))
    trend_impact = normalize_industry_trend_impact(impact or enriched.get("industry_trend_impact") or inferred.get("industry_trend_impact"))
    trend_reason = clean_text(reason or enriched.get("industry_trend_reason") or inferred.get("industry_trend_reason"))
    if not trend_reason:
        trend_reason = "新闻涉及品牌或平台整体层面的行业趋势，可能影响消费者对平台的长期认知。"
    enriched["industry_trend_flag"] = "true"
    enriched["industry_trend_category"] = trend_category
    enriched["industry_trend_impact"] = trend_impact
    enriched["industry_trend_reason"] = trend_reason
    return enriched


def normalize_survey_filter_confidence(value: Any, default: str = "high") -> str:
    normalized = clean_text(value).lower()
    if normalized in {"high", "medium", "low"}:
        return normalized
    if normalized in {"strong", "certain", "confident"}:
        return "high"
    if normalized in {"mid", "moderate", "possible"}:
        return "medium"
    if normalized in {"weak", "uncertain"}:
        return "low"
    return default if default in {"high", "medium", "low"} else "high"


def build_briefing_sentiment_messages(batch_items: list[tuple[int, dict[str, Any]]], country_code: str) -> list[dict[str, str]]:
    article_payload = []
    for index, article in batch_items:
        article_payload.append(
            {
                "article_id": str(index),
                "platform": clean_text(article.get("platform") or article.get("platform_label") or ""),
                "published_at": clean_text(article.get("published_at") or ""),
                "title": clean_text(article.get("title") or ""),
                "title_translated": clean_text(article.get("title_translated") or ""),
                "summary": clean_text(article.get("summary") or ""),
                "summary_translated": clean_text(article.get("summary_translated") or ""),
                "nps_dimension": clean_text(article.get("survey_dimensions") or ""),
                "survey_question_ids": clean_text(article.get("survey_question_ids") or ""),
                "survey_indicator_examples": clean_text(article.get("survey_indicator_examples") or ""),
                "article_url": clean_text(article.get("article_url") or ""),
                "source_site": clean_text(article.get("source_site") or article.get("source_name") or ""),
            }
        )
    return [
        {
            "role": "system",
            "content": (
                "You are an NPS market intelligence analyst. Return JSON only. "
                "Judge each article's likely directional sentiment toward platform/NPS perception. "
                "Use exactly one of Positive, Neutral, Negative."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "country_code": country_code,
                    "rules": [
                        "Positive: the news is likely to improve platform perception or NPS, such as better benefits, discounts, payment convenience, features, assortment, logistics, trust, or service.",
                        "Negative: the news is likely to hurt platform perception or NPS, such as regulatory investigation, illegal or unsafe products, counterfeit risk, privacy/data risk, service failure, seller trust risk, or consumer protection issues.",
                        "Neutral: the news is informational, mixed, ambiguous, or has no clear effect on NPS perception.",
                        "Return every input article exactly once.",
                    ],
                    "articles": article_payload,
                    "output_schema": {
                        "items": [
                            {
                                "article_id": "0",
                                "sentiment": "Positive|Neutral|Negative",
                                "reason": "short Chinese reason",
                            }
                        ]
                    },
                },
                ensure_ascii=False,
            ),
        },
    ]


def extract_briefing_sentiment_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ["items", "decisions", "rows", "articles"]:
        value = payload.get(key) if isinstance(payload, dict) else None
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def add_briefing_sentiment_fields(
    articles: list[dict[str, Any]],
    *,
    api_url: str,
    api_key: str,
    api_model: str,
    country_code: str,
    batch_size: int = DEFAULT_SURVEY_AI_BATCH_SIZE,
    ai_workers: int = DEFAULT_SURVEY_AI_WORKERS,
    call_filter_api=call_survey_filter_api,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    stats = {
        "enabled": bool(articles),
        "configured": bool(api_url and api_key and api_model),
        "request_count": 0,
        "evaluated_count": 0,
        "api_error_count": 0,
        "defaulted_count": 0,
    }
    if not articles:
        return articles, stats

    for article in articles:
        article["briefing_sentiment"] = normalize_briefing_sentiment(article.get("briefing_sentiment"))
        article.setdefault("briefing_sentiment_reason", "")

    if not (api_url and api_key and api_model):
        stats["defaulted_count"] = len(articles)
        return articles, stats

    with TOKEN_USAGE_LOCK:
        current_token_usage_totals()

    indexed_articles = list(enumerate(articles))
    reused, identifiers = memory.lookup("sentiment", (api_url,api_model,country_code), indexed_articles,
        lambda r: (build_briefing_sentiment_messages([(0,r)],country_code),r.get("body_excerpt")),
        lambda v: isinstance(v,dict) and v.get("sentiment") in {"Neutral","Positive","Negative"})
    for i,value in reused.items():
        articles[i].update(briefing_sentiment=value["sentiment"],briefing_sentiment_reason=value["reason"])
    stats["reused_count"] = len(reused)
    batches = chunk_items([(i,r) for i,r in indexed_articles if i not in reused], max(1, batch_size))
    stats["request_count"] = len(batches)
    worker_count = max(1, min(int(ai_workers or 1), len(batches), 12))

    def _run_sentiment_batch(
        batch_items: list[tuple[int, dict[str, Any]]],
    ) -> tuple[list[tuple[int, dict[str, Any]]], dict[str, Any] | None, Exception | None]:
        try:
            memory.response_model(api_model)
            payload = call_filter_api(
                build_briefing_sentiment_messages(batch_items, country_code),
                api_url,
                api_key,
                api_model,
            )
            if isinstance(payload, dict) and memory.response_model() != api_model:
                payload = dict(payload,_uncached_fallback=True)
            return batch_items, payload, None
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception as exc:
            return batch_items, None, exc

    def _apply_sentiment_result(
        batch_items: list[tuple[int, dict[str, Any]]],
        payload: dict[str, Any] | None,
        exc: Exception | None,
    ) -> None:
        if exc is not None or payload is None:
            stats["api_error_count"] += 1
            stats["defaulted_count"] += len(batch_items)
            for _, article in batch_items:
                article["briefing_sentiment"] = "Neutral"
                article["briefing_sentiment_reason"] = "AI sentiment generation failed; defaulted to Neutral."
            return
        fresh = {}
        items = extract_briefing_sentiment_items(payload)
        item_by_id = {
            clean_text(item.get("article_id")): item
            for item in items
            if clean_text(item.get("article_id"))
        }
        for index, article in batch_items:
            item = item_by_id.get(str(index))
            if not item:
                stats["defaulted_count"] += 1
                continue
            article["briefing_sentiment"] = normalize_briefing_sentiment(item.get("sentiment"))
            article["briefing_sentiment_reason"] = clean_text(item.get("reason"))
            stats["evaluated_count"] += 1
            if not payload.get("_uncached_fallback") and str(item.get("sentiment","")).strip().title() in {"Positive","Negative","Neutral"}:
                fresh[index]={"sentiment":article["briefing_sentiment"],"reason":article["briefing_sentiment_reason"]}
        memory.put("sentiment",identifiers,fresh)

    if worker_count <= 1:
        for batch_items in batches:
            _, payload, exc = _run_sentiment_batch(batch_items)
            _apply_sentiment_result(batch_items, payload, exc)
    else:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [crawler_runtime.submit(executor, _run_sentiment_batch, batch_items) for batch_items in batches]
            for future in crawler_runtime.completed(futures):
                batch_items, payload, exc = future.result()
                _apply_sentiment_result(batch_items, payload, exc)

    return articles, stats


def title_translation_failed(row: dict[str, Any], target_language: str = "zh-CN") -> bool:
    title = clean_text(row.get("title"))
    translated = clean_text(row.get("title_translated"))
    normalized_target = normalize_translation_target(target_language)
    if not title:
        return False
    if normalized_target == "zh-CN":
        if contains_chinese_chars(title):
            return False
        return not translated or translated == title or not contains_chinese_chars(translated)
    return not translated or translated == title


def count_failed_title_translations(rows: list[dict[str, Any]], target_language: str = "zh-CN") -> int:
    return sum(1 for row in rows if title_translation_failed(row, target_language))


def build_title_translation_messages(items: list[tuple[int, str]]) -> list[dict[str, str]]:
    payload = {
        "task": "Translate these ecommerce news titles into Simplified Chinese. Preserve brand names, source names, numbers, and product/platform names. Return only JSON.",
        "titles": [
            {
                "article_id": str(index),
                "title": title,
            }
            for index, title in items
        ],
        "output_schema": {
            "translations": [
                {
                    "article_id": "0",
                    "title_zh": "中文标题",
                }
            ]
        },
    }
    return [
        {
            "role": "system",
            "content": (
                "You are a translation assistant for a Chinese market research UI. "
                "Translate news titles into natural Simplified Chinese. "
                "Do not summarize, classify, or add commentary. "
                "Keep brand names such as Amazon, eBay, SHEIN, TEMU, TikTok Shop, IG and source names such as Webnews unchanged when appropriate. "
                "Return only a JSON object with a translations array."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(payload, ensure_ascii=False),
        },
    ]


def normalize_title_translation_payload(payload: dict[str, Any]) -> dict[int, str]:
    raw_translations = payload.get("translations") or payload.get("title_translations") or payload.get("titles")
    normalized: dict[int, str] = {}
    if isinstance(raw_translations, dict):
        for raw_id, value in raw_translations.items():
            try:
                article_id = int(str(raw_id).strip())
            except ValueError:
                continue
            if isinstance(value, dict):
                value = value.get("title_zh") or value.get("title_translated") or value.get("translation") or value.get("title")
            translated = clean_text(str(value) if value is not None else "")
            if translated:
                normalized[article_id] = translated
        return normalized
    if not isinstance(raw_translations, list):
        return normalized
    for item in raw_translations:
        if not isinstance(item, dict):
            continue
        raw_id = item.get("article_id") or item.get("id") or item.get("index")
        try:
            article_id = int(str(raw_id).strip())
        except (TypeError, ValueError):
            continue
        raw_translated = item.get("title_zh") or item.get("title_translated") or item.get("translation") or item.get("title")
        translated = clean_text(str(raw_translated) if raw_translated is not None else "")
        if translated:
            normalized[article_id] = translated
    return normalized


def apply_ai_title_translation_fallback(
    rows: list[dict[str, Any]],
    *,
    api_url: str,
    api_key: str,
    api_model: str,
    target_language: str = "zh-CN",
    batch_size: int = 20,
    ai_workers: int = DEFAULT_SURVEY_AI_WORKERS,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    failed_items = [
        (index, clean_text(row.get("title")))
        for index, row in enumerate(rows)
        if title_translation_failed(row, target_language)
    ]
    stats = {
        "failed_count": len(failed_items),
        "ai_fallback_count": 0,
        "ai_fallback_error_count": 0,
    }
    if not failed_items or normalize_translation_target(target_language) != "zh-CN":
        return rows, stats
    if not api_url or not api_key or not api_model:
        return rows, stats

    with TOKEN_USAGE_LOCK:
        current_token_usage_totals()

    enriched_rows = [dict(row) for row in rows]
    batches = chunk_items(failed_items, max(1, batch_size))
    worker_count = max(1, min(int(ai_workers or 1), len(batches), 10))

    def _run_title_batch(
        batch_items: list[tuple[int, str]],
    ) -> tuple[list[tuple[int, str]], dict[str, Any] | None, Exception | None]:
        try:
            payload = call_survey_filter_api(build_title_translation_messages(batch_items), api_url, api_key, api_model)
            return batch_items, payload, None
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception as exc:
            return batch_items, None, exc

    def _apply_title_batch(
        batch_items: list[tuple[int, str]],
        payload: dict[str, Any] | None,
        exc: Exception | None,
    ) -> None:
        if exc is not None or payload is None:
            stats["ai_fallback_error_count"] += 1
            return
        translations = normalize_title_translation_payload(payload)
        for index, original_title in batch_items:
            translated = translations.get(index)
            if not translated:
                continue
            if translated == original_title or not contains_chinese_chars(translated):
                continue
            if is_kana_heavy_text(translated):
                continue
            enriched_rows[index]["title_translated"] = translated
            stats["ai_fallback_count"] += 1

    if worker_count <= 1:
        for batch_items in batches:
            _, payload, exc = _run_title_batch(batch_items)
            _apply_title_batch(batch_items, payload, exc)
    else:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [crawler_runtime.submit(executor, _run_title_batch, batch_items) for batch_items in batches]
            for future in crawler_runtime.completed(futures):
                batch_items, payload, exc = future.result()
                _apply_title_batch(batch_items, payload, exc)

    return enriched_rows, stats


def is_kana_heavy_text(text: str, threshold: float = 0.15) -> bool:
    """True when text is still mostly Japanese (untranslated); proper nouns kept in kana are tolerated."""
    chars = [ch for ch in clean_text(text) if not ch.isspace()]
    if not chars:
        return False
    kana = sum(1 for ch in chars if ("\u3041" <= ch <= "\u3096") or ("\u30a1" <= ch <= "\u30fa"))
    return kana / len(chars) > threshold


def build_batch_text_translation_messages(items: list[tuple[int, str]], target_language: str = "zh-CN") -> list[dict[str, str]]:
    normalized_target = normalize_translation_target(target_language)
    target_desc = "Simplified Chinese" if normalized_target == "zh-CN" else "natural business English"
    payload = {
        "task": f"Translate every text item accurately into {target_desc}. Do not summarize, omit details, or add commentary. Return JSON only.",
        "items": [{"id": str(idx), "text": text} for idx, text in items],
        "output_schema": {"translations": [{"id": "0", "translated": "..."}]},
    }
    return [
        {
            "role": "system",
            "content": (
                f"You are an expert ecommerce market intelligence translator. Translate every item into natural {target_desc}. "
                "Do not summarize, shorten, or add commentary. "
                "Preserve brand and platform names (such as Amazon, Rakuten, Rakuten Ichiba, TikTok Shop, Qoo10, SHEIN, TEMU, "
                "Yahoo, eBay, Otto, MediaMarkt, Saturn, Alexa+, AWS, GMV, NPS) as well as numbers and dates accurately. "
                "Return strictly a JSON object with a 'translations' array containing {'id', 'translated'}."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(payload, ensure_ascii=False),
        },
    ]


def normalize_batch_text_translation_payload(payload: dict[str, Any]) -> dict[int, str]:
    raw_items = (
        payload.get("translations")
        or payload.get("items")
        or payload.get("results")
        or payload.get("data")
    )
    normalized: dict[int, str] = {}
    if isinstance(raw_items, dict):
        for raw_id, value in raw_items.items():
            try:
                item_id = int(str(raw_id).strip())
            except (TypeError, ValueError):
                continue
            if isinstance(value, dict):
                value = (
                    value.get("translated")
                    or value.get("zh")
                    or value.get("text_zh")
                    or value.get("translation")
                    or value.get("en")
                    or value.get("text")
                )
            text_val = clean_text(str(value) if value is not None else "")
            if text_val:
                normalized[item_id] = text_val
        return normalized
    if not isinstance(raw_items, list):
        return normalized
    for entry in raw_items:
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get("id") if entry.get("id") is not None else entry.get("article_id", entry.get("index"))
        try:
            item_id = int(str(raw_id).strip())
        except (TypeError, ValueError):
            continue
        raw_val = (
            entry.get("translated")
            or entry.get("zh")
            or entry.get("text_zh")
            or entry.get("translation")
            or entry.get("en")
            or entry.get("title_zh")
        )
        text_val = clean_text(str(raw_val) if raw_val is not None else "")
        if text_val:
            normalized[item_id] = text_val
    return normalized


def apply_ai_batch_translation_fields(
    rows: list[dict[str, Any]],
    translator: TextTranslator,
    *,
    api_url: str,
    api_key: str,
    api_model: str,
    fallback_model: str = "",
    progress_callback=None,
    extra_text_fields: list[str] | None = None,
    batch_size: int = 16,
    max_batch_chars: int = 4800,
    ai_workers: int = 10,
) -> list[dict[str, Any]]:
    target_lang = normalize_translation_target(getattr(translator, "target_language", ""))
    if not rows or not target_lang or target_lang.lower() == "none" or not api_url or not api_key or not api_model:
        return add_translation_fields(
            rows,
            translator,
            progress_callback=progress_callback,
            extra_text_fields=extra_text_fields,
        )

    _has_japanese_kana_letters = is_kana_heavy_text

    def prepare_summary(row: dict[str, Any]) -> str | None:
        normalized = merge_summary_candidates(
            row.get("summary"),
            row.get("body_excerpt"),
            max_chars=TRANSLATION_MAX_CHARS,
        )
        if not normalized:
            return None
        if len(normalized) <= TRANSLATION_MAX_CHARS:
            return normalized
        return normalized[:TRANSLATION_MAX_CHARS].rstrip() + "..."

    def split_extra_text(value: str | None) -> list[str]:
        normalized = clean_text(value)
        if not normalized:
            return []
        return [clean_text(part) for part in normalized.split(" | ") if clean_text(part)]

    def should_translate_extra_text(text: str) -> bool:
        normalized = clean_text(text)
        if not normalized:
            return False
        if target_lang == "zh-CN" and contains_chinese_chars(normalized) and not _has_japanese_kana_letters(normalized):
            return False
        if target_lang == "en" and mostly_ascii(normalized):
            return False
        return True

    def is_valid_ai_translation(original: str, translated: str | None) -> bool:
        norm_orig = clean_text(original)
        norm_trans = clean_text(translated)
        if not norm_trans:
            return False
        if translator.should_skip(norm_orig):
            return True
        if norm_trans == norm_orig:
            return False
        if target_lang == "zh-CN" and (not contains_chinese_chars(norm_trans) or _has_japanese_kana_letters(norm_trans)):
            return False
        return True

    title_texts = {clean_text(row.get("title")) for row in rows if clean_text(row.get("title"))}
    summary_texts = {prepare_summary(row) for row in rows if prepare_summary(row)}
    extra_fields = [field for field in (extra_text_fields or []) if clean_text(field)]
    extra_texts = {
        part
        for row in rows
        for field in extra_fields
        for part in split_extra_text(row.get(field))
        if should_translate_extra_text(part)
    }

    translation_items = sorted(title_texts | summary_texts | extra_texts)
    total_items = len(translation_items)
    translation_cache: dict[str, str | None] = {}
    pending_indexed: list[tuple[int, str]] = []
    completed_items = 0
    retry_count = 0
    apply_count = 0
    progress_step = max(1, total_items // 20) if total_items else 1

    for idx, text in enumerate(translation_items):
        if translator.should_skip(text):
            translation_cache[text] = text
            completed_items += 1
        else:
            pending_indexed.append((idx, text))

    # Translation is text-specific, not tied to a survey or a story's position in a batch.
    found, trans_keys = memory.lookup("translation", (api_url, api_model, target_lang,
        build_batch_text_translation_messages([(0,"__text__")],translator.target_language)),
        pending_indexed,lambda text:text,lambda v:isinstance(v,str) and bool(v.strip()))
    for index, value in found.items():
        if is_valid_ai_translation(translation_items[index], value):
            translation_cache[translation_items[index]] = value
            completed_items += 1
    pending_indexed = [(i,t) for i,t in pending_indexed if t not in translation_cache]

    def emit_translation_progress(*, phase: str, last_text: str = "") -> None:
        if progress_callback is None or total_items <= 0:
            return
        if (
            completed_items <= 3
            or completed_items >= total_items
            or completed_items % progress_step == 0
            or phase in {"translate", "retry", "apply_done"}
        ):
            progress_callback(
                {
                    "phase": phase,
                    "completed": min(completed_items, total_items),
                    "total": total_items,
                    "retry_count": retry_count,
                    "applied_rows": apply_count,
                    "row_total": len(rows),
                    "last_text": clean_text(last_text)[:120],
                }
            )

    def pack_batches(items: list[tuple[int, str]], max_count: int, char_cap: int) -> list[list[tuple[int, str]]]:
        packed: list[list[tuple[int, str]]] = []
        current_batch: list[tuple[int, str]] = []
        current_chars = 0
        for item_id, item_text in items:
            item_len = len(item_text)
            if current_batch and (len(current_batch) >= max_count or current_chars + item_len > char_cap):
                packed.append(current_batch)
                current_batch = []
                current_chars = 0
            current_batch.append((item_id, item_text))
            current_chars += item_len
        if current_batch:
            packed.append(current_batch)
        return packed

    with TOKEN_USAGE_LOCK:
        current_token_usage_totals()

    def _run_ai_trans_batch(
        batch_items: list[tuple[int, str]],
    ) -> tuple[list[tuple[int, str]], dict[int, str], Exception | None]:
        try:
            memory.response_model(api_model)
            payload = call_survey_filter_api(
                build_batch_text_translation_messages(batch_items, translator.target_language),
                api_url,
                api_key,
                api_model,
                timeout=75,
                fallback_model=fallback_model,
            )
            parsed = normalize_batch_text_translation_payload(payload)
            if api_model == memory.response_model():
                memory.put("translation",trans_keys,{i:parsed[i] for i,t in batch_items
                           if i in parsed and is_valid_ai_translation(t,parsed[i])})
            return batch_items, parsed, None
        except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
            raise
        except Exception as exc:
            return batch_items, {}, exc

    if pending_indexed:
        emit_translation_progress(phase="translate", last_text=pending_indexed[0][1])
        batches = pack_batches(pending_indexed, max(1, batch_size), max(800, max_batch_chars))
        worker_count = max(1, min(int(ai_workers or 10), 12, len(batches)))
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [crawler_runtime.submit(executor, _run_ai_trans_batch, b) for b in batches]
            for future in crawler_runtime.completed(futures):
                batch_items, parsed_map, _exc = future.result()
                last_sample = ""
                for item_id, orig_text in batch_items:
                    cand = parsed_map.get(item_id)
                    if is_valid_ai_translation(orig_text, cand):
                        translation_cache[orig_text] = cand
                    completed_items += 1
                    last_sample = orig_text
                emit_translation_progress(phase="translate", last_text=last_sample)

        missed_items = [
            (idx, text)
            for idx, text in pending_indexed
            if not is_valid_ai_translation(text, translation_cache.get(text))
        ]
        if missed_items and len(missed_items) <= 48:
            retry_batches = pack_batches(missed_items, 8, 2800)
            retry_workers = max(1, min(8, len(retry_batches)))
            with ThreadPoolExecutor(max_workers=retry_workers) as executor:
                futures = [crawler_runtime.submit(executor, _run_ai_trans_batch, b) for b in retry_batches]
                for future in crawler_runtime.completed(futures):
                    batch_items, parsed_map, _exc = future.result()
                    for item_id, orig_text in batch_items:
                        retry_count += 1
                        cand = parsed_map.get(item_id)
                        if is_valid_ai_translation(orig_text, cand):
                            translation_cache[orig_text] = cand
                    if batch_items:
                        emit_translation_progress(phase="retry", last_text=batch_items[-1][1])

        fallback_start = time.monotonic()
        google_fallback_enabled = bool(getattr(translator, "enabled", False))
        for _idx, orig_text in pending_indexed:
            if is_valid_ai_translation(orig_text, translation_cache.get(orig_text)):
                continue
            if google_fallback_enabled and time.monotonic() - fallback_start <= 15:
                retry_count += 1
                google_cand = translator.translate(orig_text)
                translation_cache[orig_text] = google_cand or orig_text
                emit_translation_progress(phase="retry", last_text=orig_text)
            else:
                translation_cache[orig_text] = translation_cache.get(orig_text) or orig_text

    translated_rows: list[dict[str, Any]] = []
    for row in rows:
        enriched = dict(row)
        enriched["translation_target"] = translator.target_language
        title = clean_text(row.get("title"))
        summary = prepare_summary(row)
        if summary:
            enriched["summary"] = summary
        enriched["title_translated"] = translation_cache.get(title, title) if title else None
        enriched["summary_translated"] = translation_cache.get(summary, summary) if summary else None
        for field in extra_fields:
            field_text = clean_text(row.get(field))
            field_parts = split_extra_text(field_text)
            if field_parts:
                enriched[field] = " | ".join(
                    (translation_cache.get(part) or part) if should_translate_extra_text(part) else part
                    for part in field_parts
                )
        translated_rows.append(enriched)
        apply_count += 1
    completed_items = total_items
    emit_translation_progress(phase="apply_done")
    return translated_rows


def request_error_chain_text(exc: BaseException) -> str:
    parts: list[str] = []
    current: BaseException | None = exc
    seen_ids: set[int] = set()
    while current is not None and id(current) not in seen_ids:
        seen_ids.add(id(current))
        message = str(current or '').strip()
        if message:
            parts.append(f'{type(current).__name__}: {message}')
        next_exc = getattr(current, '__cause__', None) or getattr(current, '__context__', None)
        current = next_exc if isinstance(next_exc, BaseException) else None
    return ' | '.join(parts).lower()


def should_retry_without_proxy(exc: requests.exceptions.RequestException) -> bool:
    error_text = request_error_chain_text(exc)
    if isinstance(exc, requests.exceptions.ProxyError):
        return True
    if isinstance(exc, requests.exceptions.SSLError) and (
        'eof occurred in violation of protocol' in error_text
        or 'wrong version number' in error_text
        or 'tlsv1 alert' in error_text
    ):
        return True
    if isinstance(exc, requests.exceptions.ConnectionError) and 'proxy' in error_text:
        return True
    return 'unable to connect to proxy' in error_text or 'proxyerror' in error_text


# Falls back to direct connections when a proxy fails
def post_json_request_with_proxy_fallback(
    url: str,
    *,
    headers: dict[str, str],
    json_payload: dict[str, Any],
    timeout: int | float,
) -> requests.Response:
    try:
        return requests.post(
            url,
            headers=headers,
            json=json_payload,
            timeout=timeout,
        )
    except requests.exceptions.RequestException as exc:
        if not should_retry_without_proxy(exc):
            raise

        session = requests.Session()
        session.trust_env = False
        try:
            return session.post(
                url,
                headers=headers,
                json=json_payload,
                timeout=timeout,
            )
        except requests.exceptions.RequestException as retry_exc:
            raise retry_exc from exc


# Sends articles to the LLM for classification
def classify_articles_with_ai(
    batch_items: list[tuple[int, dict[str, Any]]],
    survey_indicators: list[SurveyIndicator],
    grouped_indicators: dict[str, list[SurveyIndicator]],
    question_lookup: dict[str, SurveyIndicator],
    api_url: str,
    api_key: str,
    api_model: str,
    system_prompt: str | None = None,
    recall_mode: str = DEFAULT_RECALL_MODE,
) -> dict[int, SurveyAIFilterDecision]:
    payload = call_survey_filter_api(
        build_survey_ai_batch_messages(batch_items, survey_indicators, system_prompt, recall_mode),
        api_url,
        api_key,
        api_model,
    )
    raw_decisions = payload.get('decisions')
    if not isinstance(raw_decisions, list):
        raise RuntimeError('survey filter API did not return a valid decisions array')

    decisions_by_index: dict[int, SurveyAIFilterDecision] = {}
    valid_indices = {index for index, _ in batch_items}

    for item in raw_decisions:
        if not isinstance(item, dict):
            continue
        try:
            index = int(str(item.get('article_id') or '').strip())
        except ValueError:
            continue
        if index not in valid_indices:
            continue

        matched_question_ids = normalize_ai_question_ids(item.get('matched_question_ids'), question_lookup)
        matched_dimensions = normalize_ai_dimension_matches(item.get('matched_dimensions'), grouped_indicators)
        if not matched_dimensions and matched_question_ids:
            for question_id in matched_question_ids:
                indicator = question_lookup.get(normalize_question_id(question_id).lower())
                if indicator and indicator.dimension not in matched_dimensions:
                    matched_dimensions.append(indicator.dimension)
        if matched_dimensions and not matched_question_ids:
            article_row = next((row for candidate_index, row in batch_items if candidate_index == index), {})
            inferred_question_ids = infer_question_ids_from_article(article_row, matched_dimensions, grouped_indicators)
            if inferred_question_ids:
                matched_question_ids = inferred_question_ids

        matched_secondary_metrics = unique_clean_texts(
            normalize_string_list(item.get('matched_secondary_metrics'))
            + normalize_string_list(item.get('secondary_metrics'))
        )
        industry_trend_flag = normalize_industry_trend_flag(
            item.get('industry_trend_flag')
            or item.get('is_industry_trend')
            or item.get('trend_flag')
        )
        relevance_level = normalize_mapping_relevance_level(
            item.get('relevance_level') or item.get('mapping_match_type'),
            default=mapping_match_type_for_article(
                matched_dimensions,
                matched_question_ids,
                matched_secondary_metrics=matched_secondary_metrics,
                industry_trend_flag=industry_trend_flag,
            ) or "dimension",
        )
        raw_relevant = bool(item.get('relevant'))
        relevant = (
            raw_relevant
            and relevance_level != "irrelevant"
            and bool(matched_question_ids or matched_dimensions or matched_secondary_metrics or industry_trend_flag or clean_text(item.get('business_relevance')))
        )
        reason = clean_text(item.get('reason'))
        confidence = normalize_survey_filter_confidence(item.get('confidence'), default="high" if relevant else "low")
        verdict = next((item[k] for k in ('decision', 'keep_decision', 'final_decision')
                        if k in item and item[k] is not None and str(item[k]).strip()), '')
        final_decision = normalize_ai_keep_decision(
            str(verdict),
            relevant=relevant,
            relevance_level=relevance_level,
            confidence=confidence,
        )
        # Legacy classifiers return only a low-confidence relevance flag.
        # In combined mode this can be checked by keywords, but never bypass an explicit rejection.
        if (verdict == '' and item.get('relevant') is False and 'confidence' in item
                and confidence == 'low' and relevance_level != 'irrelevant'):
            final_decision = 'MAYBE'
        if final_decision == "REJECT":
            relevant = False
        decisions_by_index[index] = SurveyAIFilterDecision(
            relevant=relevant,
            matched_dimensions=matched_dimensions,
            matched_question_ids=matched_question_ids,
            reason=reason,
            confidence=confidence,
            method='ai',
            relevance_level=relevance_level,
            matched_secondary_metrics=matched_secondary_metrics,
            business_relevance=clean_text(item.get('business_relevance')),
            final_decision=final_decision,
            relevance_score=clamp_score(item.get('relevance_score'), 0),
            strategic_value_score=clamp_score(item.get('strategic_value_score'), 0),
            impact_scope=normalize_impact_scope(item.get('impact_scope')),
            event_type=normalize_event_type(item.get('event_type')),
            critical_event_flag=normalize_industry_trend_flag(item.get('critical_event_flag')),
            industry_trend_flag=industry_trend_flag,
            industry_trend_category=normalize_industry_trend_category(
                item.get('industry_trend_category')
                or item.get('trend_category')
            ),
            industry_trend_impact=normalize_industry_trend_impact(
                item.get('industry_trend_impact')
                or item.get('trend_impact')
            ),
            industry_trend_reason=clean_text(
                item.get('industry_trend_reason')
                or item.get('trend_reason')
            ),
        )

    return decisions_by_index


def ai_keyword_bridge_single_article(
    row: dict[str, Any],
    grouped_indicators: dict[str, list[SurveyIndicator]],
    indicator_dimensions: set[str],
    dimension_keyword_lookup: dict[str, list[str]],
    question_lookup: dict[str, SurveyIndicator],
    *,
    explanation: str,
    method: str,
) -> tuple[dict[str, Any] | None, list[str]]:
    return keyword_filter_single_article(
        row,
        grouped_indicators,
        indicator_dimensions,
        dimension_keyword_lookup,
        question_lookup,
        method=method,
        explanation=explanation,
    )


def apply_survey_indicator_keyword_filter(
    rows: list[dict[str, Any]],
    survey_indicators: list[SurveyIndicator],
    *,
    progress_callback=None,
    total_sites: int = 0,
    completed_sites: int = 0,
) -> tuple[list[dict[str, Any]], Counter, int, dict[str, Any]]:
    if not survey_indicators:
        return rows, Counter(), len(rows), {'mode': 'none', 'api_error_count': 0, 'ai_evaluated_count': 0, 'keyword_fallback_count': 0}

    grouped_indicators = group_survey_indicators_by_dimension(survey_indicators)
    question_lookup = build_survey_indicator_question_lookup(survey_indicators)
    indicator_dimensions = set(grouped_indicators)
    dimension_keyword_lookup = build_dimension_keyword_lookup(survey_indicators)
    filtered_rows: list[dict[str, Any]] = []
    dimension_counts: Counter = Counter()
    original_count = len(rows)
    progress_step = max(1, original_count // 20) if original_count else 1

    for index, row in enumerate(rows, start=1):
        enriched, matched_dimensions = keyword_filter_single_article(
            row,
            grouped_indicators,
            indicator_dimensions,
            dimension_keyword_lookup,
            question_lookup,
        )
        if not enriched:
            if progress_callback is not None and (index <= 3 or index == original_count or index % progress_step == 0):
                emit_progress(
                    progress_callback,
                    stage='survey_filter',
                    total_sites=total_sites,
                    completed_sites=completed_sites,
                    active_sites=0,
                    current_site=f'关键词筛选新闻（已检查 {index}/{original_count} 条）',
                    last_completed_site=clean_text(row.get('title_translated') or row.get('title') or row.get('article_url') or '')[:120],
                    message=f'正在按关键词判断新闻与指标的相关性，已检查 {index}/{original_count} 条',
                    progress_percent=min(
                        NEWS_PROGRESS_FILTER_KEYWORD_CAP,
                        interpolate_progress(
                            NEWS_PROGRESS_FILTER_KEYWORD_START,
                            NEWS_PROGRESS_FILTER_KEYWORD_CAP,
                            index,
                            original_count,
                        ),
                    ),
                )
            continue
        for dimension in matched_dimensions:
            dimension_counts[dimension] += 1
        filtered_rows.append(enriched)
        if progress_callback is not None and (index <= 3 or index == original_count or index % progress_step == 0):
            emit_progress(
                progress_callback,
                    stage='survey_filter',
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=0,
                current_site=f'关键词筛选新闻（已检查 {index}/{original_count} 条）',
                last_completed_site=clean_text(row.get('title_translated') or row.get('title') or row.get('article_url') or '')[:120],
                message=f'正在按关键词判断新闻与指标的相关性，已检查 {index}/{original_count} 条',
                    progress_percent=min(
                        NEWS_PROGRESS_FILTER_KEYWORD_CAP,
                        interpolate_progress(
                            NEWS_PROGRESS_FILTER_KEYWORD_START,
                            NEWS_PROGRESS_FILTER_KEYWORD_CAP,
                            index,
                            original_count,
                        ),
                    ),
            )

    stats = {
        'mode': 'keyword',
        'api_error_count': 0,
        'ai_evaluated_count': 0,
        'keyword_fallback_count': 0,
    }
    return filtered_rows, dimension_counts, original_count, stats


# Batch-classifies articles with concurrent AI workers
def apply_survey_indicator_ai_filter(
    rows: list[dict[str, Any]],
    survey_indicators: list[SurveyIndicator],
    *,
    api_url: str,
    api_key: str,
    api_model: str,
    system_prompt: str = '',
    ai_workers: int = 4,
    ai_batch_size: int = DEFAULT_SURVEY_AI_BATCH_SIZE,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
    keyword_supplement: bool = False,
    progress_callback=None,
    total_sites: int = 0,
    completed_sites: int = 0,
) -> tuple[list[dict[str, Any]], Counter, int, dict[str, Any]]:
    if not survey_indicators:
        return rows, Counter(), len(rows), {'mode': 'none', 'api_error_count': 0, 'ai_evaluated_count': 0, 'keyword_fallback_count': 0, 'keyword_supplement_count': 0, 'ai_request_count': 0, 'ai_batch_size': ai_batch_size}
    if not api_url or not api_key or not api_model:
        raise RuntimeError('已选择 AI 指标筛选，但缺少 API URL / API Key / 模型名。')

    grouped_indicators = group_survey_indicators_by_dimension(survey_indicators)
    question_lookup = build_survey_indicator_question_lookup(survey_indicators)
    indicator_dimensions = set(grouped_indicators)
    dimension_keyword_lookup = build_dimension_keyword_lookup(survey_indicators)

    original_count = len(rows)
    filtered_rows_by_index: dict[int, dict[str, Any]] = {}
    dimension_counts: Counter = Counter()
    api_error_batch_count = 0
    keyword_fallback_count = 0
    keyword_supplement_count = 0
    ai_bridge_count = 0
    processed_count = 0
    ai_excluded_reason_counts: Counter = Counter()
    ai_decision_counts: Counter = Counter()
    mapping_match_type_counts: Counter = Counter()
    broad_entry_ai_excluded_reason_counts: dict[str, Counter] = {}

    if not rows:
        return [], Counter(), 0, {
            'mode': 'ai_keyword' if keyword_supplement else 'ai',
            'api_error_count': 0,
            'ai_evaluated_count': 0,
            'keyword_fallback_count': 0,
            'keyword_supplement_count': 0,
            'ai_bridge_count': 0,
            'ai_request_count': 0,
            'ai_batch_size': ai_batch_size,
        }

    batch_size = max(1, ai_batch_size)
    hard_filtered_count = 0
    indexed_rows: list[tuple[int, dict[str, Any]]] = []
    for index, row in enumerate(rows):
        if shopping_guide(row):
            hard_filtered_count += 1
            continue
        if clean_text(row.get('search_task_type')) == 'report_ranking':
            focus_dimension = clean_text(row.get('search_focus_dimension'))
            if focus_dimension and focus_dimension in grouped_indicators:
                matched_question_ids = infer_question_ids_from_article(row, [focus_dimension], grouped_indicators)
                if not matched_question_ids:
                    indexed_rows.append((index, row))
                    continue
                enriched = enrich_row_with_survey_match(
                    row,
                    matched_dimensions=[focus_dimension],
                    matched_question_ids=matched_question_ids,
                    grouped_indicators=grouped_indicators,
                    question_lookup=question_lookup,
                    explanation='数据/报告检索任务已按指标定向构造，直接保留用于品牌间同期比较。',
                    method='report_search_direct',
                )
                filtered_rows_by_index[index] = enriched
                dimension_counts[focus_dimension] += 1
                continue
        hard_reason = survey_hard_filter_reason(row)
        if should_apply_hard_filter(row, hard_reason, recall_mode):
            hard_filtered_count += 1
            if clean_text(row.get("broad_entry")).lower() == "true":
                for platform in broad_entry_platform_labels(row):
                    bucket = broad_entry_ai_excluded_reason_counts.setdefault(platform, Counter())
                    bucket[f"hard_filter:{hard_reason or 'unknown'}"] += 1
            continue
        indexed_rows.append((index, row))

    if not indexed_rows:
        return [filtered_rows_by_index[index] for index in sorted(filtered_rows_by_index)], dimension_counts, original_count, {
            'mode': 'ai_keyword' if keyword_supplement else 'ai',
            'api_error_count': 0,
            'ai_evaluated_count': 0,
            'keyword_fallback_count': 0,
            'keyword_supplement_count': keyword_supplement_count,
            'ai_bridge_count': 0,
            'ai_request_count': 0,
            'ai_batch_size': batch_size,
            'hard_filtered_count': hard_filtered_count,
            'recall_mode': recall_mode,
        }

    candidate_count = len(indexed_rows)
    # Include the actual questionnaire and full source fingerprint, not just a URL or a title.
    reused, indices = memory.lookup("mapping",
        (api_url,api_model,country_code,system_prompt,recall_mode,keyword_supplement,
         build_survey_ai_batch_messages([],survey_indicators,system_prompt,recall_mode)),
        indexed_rows,
        lambda r:{k:r.get(k) for k in ("platform","platform_label","source_site","published_at","title",
            "title_translated","summary","summary_translated","category","body_excerpt","tags",
            "article_url","broad_entry","broad_entry_reason","market_scope","search_query_strategy",
            "matched_brands","content_access","article_body_excerpt","search_focus_dimension")},
        lambda v: isinstance(v,dict) and isinstance(SurveyAIFilterDecision(**v).relevant,bool))
    batches = chunk_items([(i,r) for i,r in indexed_rows if i not in reused], batch_size)
    requests_needed = len(batches)
    if reused:
        batches.insert(0, [(i,r) for i,r in indexed_rows if i in reused])
    if indices and progress_callback:
        emit_progress(progress_callback, stage='survey_filter',total_sites=total_sites,completed_sites=completed_sites,
            active_sites=0,current_site='检查已有判断',last_completed_site='',
            message=f'筛选候选 {candidate_count} 篇，可复用 {len(reused)} 篇，待判断 {candidate_count-len(reused)} 篇',
            progress_percent=NEWS_PROGRESS_FILTER_AI_START)
    total_batches = len(batches)
    worker_count = max(1, min(ai_workers, total_batches, 3))
    extra_calls = []
    consumer_label = get_country_config(country_code)["consumer_label"]
    with TOKEN_USAGE_LOCK:
        current_token_usage_totals()

    def worker(batch_index: int, batch_items: list[tuple[int, dict[str, Any]]]) -> tuple[int, list[tuple[int, dict[str, Any]]], dict[int, SurveyAIFilterDecision] | None, str | None]:
        try:
            if reused and batch_index == 1:
                return batch_index, batch_items, {i:SurveyAIFilterDecision(**v) for i,v in reused.items()}, None
            memory.response_model(api_model)
            decisions = {}
            for size in (len(batch_items),max(1,len(batch_items)//2)):
                pending = [(i,r) for i,r in batch_items if i not in decisions]
                for offset in range(0,len(pending),size):
                    part=pending[offset:offset+size]
                    if size!=len(batch_items):
                        extra_calls.append(1)
                    try:
                        result=classify_articles_with_ai(part,survey_indicators,grouped_indicators,
                            question_lookup,api_url,api_key,api_model,system_prompt,recall_mode)
                        decisions.update({i:result[i] for i,_ in part if i in result})
                    except (crawler_runtime.CrawlCancelled,crawler_runtime.CrawlDeadline):
                        raise
                    except Exception as exc:
                        if getattr(getattr(exc,'response',None),'status_code',None) in (401,403,429):
                            if not decisions:
                                raise
                            break
            if not decisions:
                raise ValueError('未收到本批次的有效筛选结果')
            if indices and memory.response_model() == api_model:
                memory.put('mapping',indices,{i:asdict(v) for i,v in decisions.items()
                           if isinstance(v,SurveyAIFilterDecision) and v.reason and v.final_decision})
            return batch_index, batch_items, decisions, None
        except (crawler_runtime.CrawlCancelled,crawler_runtime.CrawlDeadline):
            raise
        except Exception as exc:
            return batch_index, batch_items, None, exc.__class__.__name__

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {crawler_runtime.submit(executor, worker, batch_index, batch_items): batch_index for batch_index, batch_items in enumerate(batches, start=1)}
        completed_batches = 0
        for future in crawler_runtime.completed(futures):
            batch_index, batch_items, decisions, error_message = future.result()
            completed_batches += 1
            processed_count += len(batch_items)

            if decisions is not None:
                for index, row in batch_items:
                    decision = decisions.get(index)
                    if decision:
                        ai_decision_counts[decision.final_decision] += 1
                    if decision and decision.relevant and (
                        decision.matched_dimensions
                        or decision.matched_question_ids
                        or decision.matched_secondary_metrics
                        or decision.industry_trend_flag
                        or decision.business_relevance
                    ):
                        mapping_match_type = mapping_match_type_for_article(
                            decision.matched_dimensions,
                            decision.matched_question_ids,
                            matched_secondary_metrics=decision.matched_secondary_metrics,
                            industry_trend_flag=decision.industry_trend_flag,
                            relevance_level=decision.relevance_level,
                        ) or "industry_business"
                        enriched = enrich_row_with_survey_match(
                            row,
                            matched_dimensions=decision.matched_dimensions,
                            matched_question_ids=decision.matched_question_ids,
                            grouped_indicators=grouped_indicators,
                            question_lookup=question_lookup,
                            explanation=decision.reason,
                            method='ai_batch',
                            confidence=decision.confidence,
                            mapping_match_type=mapping_match_type,
                            matched_secondary_metrics=decision.matched_secondary_metrics,
                            business_relevance=decision.business_relevance,
                            relevance_decision=decision.final_decision,
                            relevance_score=decision.relevance_score,
                            strategic_value_score=decision.strategic_value_score,
                            impact_scope=decision.impact_scope,
                            event_type=decision.event_type,
                            critical_event_flag=decision.critical_event_flag,
                            industry_trend_flag=decision.industry_trend_flag,
                            industry_trend_category=decision.industry_trend_category,
                            industry_trend_impact=decision.industry_trend_impact,
                            industry_trend_reason=decision.industry_trend_reason,
                        )
                        filtered_rows_by_index[index] = enriched
                        mapping_match_type_counts[mapping_match_type] += 1
                        for dimension in normalize_string_list(enriched.get('survey_dimensions')):
                            dimension_counts[dimension] += 1
                        continue

                    if decision and decision.relevant:
                        bridge_explanation = decision.reason or 'AI 判定新闻与指标相关，已结合关键词补全维度'
                        enriched, matched_dimensions = ai_keyword_bridge_single_article(
                            row,
                            grouped_indicators,
                            indicator_dimensions,
                            dimension_keyword_lookup,
                            question_lookup,
                            explanation=bridge_explanation,
                            method='ai_keyword_bridge',
                        )
                        if enriched and (has_direct_user_impact_signal(row) or decision.industry_trend_flag):
                            enriched = apply_industry_trend_fields(
                                enriched,
                                flag=decision.industry_trend_flag,
                                category=decision.industry_trend_category,
                                impact=decision.industry_trend_impact,
                                reason=decision.industry_trend_reason,
                            )
                            enriched['mapping_match_type'] = clean_text(enriched.get('mapping_match_type') or 'dimension')
                            enriched['relevance_decision'] = decision.final_decision
                            filtered_rows_by_index[index] = enriched
                            ai_bridge_count += 1
                            mapping_match_type_counts[clean_text(enriched.get('mapping_match_type') or 'dimension')] += 1
                            for dimension in matched_dimensions:
                                dimension_counts[dimension] += 1
                            continue

                    if decision is None:
                        fallback_explanation = 'AI 批量结果未返回该新闻判断，已回退为关键词判定'
                        enriched, matched_dimensions = keyword_filter_single_article(
                            row,
                            grouped_indicators,
                            indicator_dimensions,
                            dimension_keyword_lookup,
                            question_lookup,
                            method='keyword_fallback',
                            explanation=fallback_explanation,
                        )
                        if enriched:
                            filtered_rows_by_index[index] = enriched
                            keyword_fallback_count += 1
                            mapping_match_type_counts[clean_text(enriched.get('mapping_match_type') or 'dimension')] += 1
                            for dimension in matched_dimensions:
                                dimension_counts[dimension] += 1
                    else:
                        if keyword_supplement and decision.final_decision != 'REJECT' and not survey_hard_filter_reason(row):
                            supplement_explanation = 'AI 未保留该新闻，组合模式已继续用关键词映射补充判断'
                            if decision and decision.reason:
                                supplement_explanation = f'AI 未保留：{decision.reason}；组合模式已继续用关键词映射补充判断'
                            enriched, matched_dimensions = keyword_filter_single_article(
                                row,
                                grouped_indicators,
                                indicator_dimensions,
                                dimension_keyword_lookup,
                                question_lookup,
                                method='keyword_supplement',
                                explanation=supplement_explanation,
                            )
                            if enriched:
                                filtered_rows_by_index[index] = enriched
                                keyword_supplement_count += 1
                                mapping_match_type_counts[clean_text(enriched.get('mapping_match_type') or 'dimension')] += 1
                                for dimension in matched_dimensions:
                                    dimension_counts[dimension] += 1
                                continue

                        excluded_reason = categorize_ai_exclusion_reason(row, decision)
                        ai_excluded_reason_counts[excluded_reason] += 1
                        if clean_text(row.get("broad_entry")).lower() == "true":
                            for platform in broad_entry_platform_labels(row):
                                bucket = broad_entry_ai_excluded_reason_counts.setdefault(platform, Counter())
                                bucket[excluded_reason] += 1
            else:
                api_error_batch_count += 1
                for index, row in batch_items:
                    fallback_explanation = f'AI 批量接口异常，已回退为关键词判定：{error_message}'
                    enriched, matched_dimensions = keyword_filter_single_article(
                        row,
                        grouped_indicators,
                        indicator_dimensions,
                        dimension_keyword_lookup,
                        question_lookup,
                        method='keyword_fallback',
                        explanation=fallback_explanation,
                    )
                    if enriched:
                        filtered_rows_by_index[index] = enriched
                        keyword_fallback_count += 1
                        mapping_match_type_counts[clean_text(enriched.get('mapping_match_type') or 'dimension')] += 1
                        for dimension in matched_dimensions:
                            dimension_counts[dimension] += 1

            remaining_batches = max(0, total_batches - completed_batches)
            progress_percent = interpolate_progress(
                NEWS_PROGRESS_FILTER_AI_START,
                NEWS_PROGRESS_FILTER_AI_CAP,
                processed_count,
                original_count,
            )
            last_titles = [clean_text(row.get('title_translated') or row.get('title') or row.get('article_url') or '') for _, row in batch_items]
            last_title = ' / '.join(title for title in last_titles[:2] if title)
            emit_progress(
                progress_callback,
                stage='survey_filter',
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=min(worker_count, remaining_batches),
                current_site=f'AI 批量筛选新闻（候选 {processed_count}/{len(indexed_rows)} 条，预先排除 {hard_filtered_count} 条，{completed_batches}/{total_batches} 批）',
                last_completed_site=last_title[:120],
                message=f'正在使用 AI 批量判定{consumer_label}总体感受相关性：候选 {processed_count}/{len(indexed_rows)} 条，预先排除 {hard_filtered_count} 条，批次 {completed_batches}/{total_batches}',
                progress_percent=min(NEWS_PROGRESS_FILTER_AI_CAP, progress_percent),
            )

    filtered_rows = [filtered_rows_by_index[index] for index in sorted(filtered_rows_by_index)]
    stats = {
        'mode': 'ai_keyword' if keyword_supplement else 'ai',
        'api_error_count': api_error_batch_count,
        'ai_evaluated_count': candidate_count-len(reused),
        'reused_count': len(reused),
        'keyword_fallback_count': keyword_fallback_count,
        'keyword_supplement_count': keyword_supplement_count,
        'ai_bridge_count': ai_bridge_count,
        'ai_request_count': requests_needed + len(extra_calls),
        'retry_request_count':len(extra_calls),
        'ai_batch_size': batch_size,
        'ai_error_batch_count': api_error_batch_count,
        'hard_filtered_count': hard_filtered_count,
        'recall_mode': recall_mode,
        'ai_excluded_reason_counts': dict(ai_excluded_reason_counts),
        'ai_decision_counts': dict(ai_decision_counts),
        'mapping_match_type_counts': dict(mapping_match_type_counts),
        'broad_entry_ai_excluded_reason_counts': {
            platform: dict(counter)
            for platform, counter in broad_entry_ai_excluded_reason_counts.items()
        },
    }
    return filtered_rows, dimension_counts, original_count, stats


def apply_survey_indicator_filter(
    rows: list[dict[str, Any]],
    survey_indicators: list[SurveyIndicator],
    *,
    mode: str = DEFAULT_SURVEY_FILTER_MODE,
    api_url: str = '',
    api_key: str = '',
    api_model: str = '',
    system_prompt: str = '',
    ai_workers: int = 4,
    ai_batch_size: int = DEFAULT_SURVEY_AI_BATCH_SIZE,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
    progress_callback=None,
    total_sites: int = 0,
    completed_sites: int = 0,
) -> tuple[list[dict[str, Any]], Counter, int, dict[str, Any]]:
    normalized_mode = clean_text(mode).lower() or DEFAULT_SURVEY_FILTER_MODE
    # Imported articles can omit the country. Keep explicit markets and leave the source rows untouched.
    if country_code and survey_indicators:
        rows = [r if clean_text(r.get('country_code')) else dict(r, country_code=country_code) for r in rows]
    if normalized_mode in {'ai', 'ai_keyword'}:
        return apply_survey_indicator_ai_filter(
            rows,
            survey_indicators,
            api_url=api_url,
            api_key=api_key,
            api_model=api_model,
            system_prompt=system_prompt,
            ai_workers=ai_workers,
            ai_batch_size=ai_batch_size,
            country_code=country_code,
            recall_mode=recall_mode,
            keyword_supplement=normalized_mode == 'ai_keyword',
            progress_callback=progress_callback,
            total_sites=total_sites,
            completed_sites=completed_sites,
        )
    return apply_survey_indicator_keyword_filter(
        rows,
        survey_indicators,
        progress_callback=progress_callback,
        total_sites=total_sites,
        completed_sites=completed_sites,
    )


def article_identity_key(row: dict[str, Any]) -> str:
    url = clean_text(row.get("verification_final_url") or row.get("article_url") or "")
    if url:
        return f"url:{url.lower()}"
    title = normalize_article_title_for_dedupe(clean_text(row.get("title") or row.get("title_translated") or ""))
    published_at = clean_text(row.get("published_at") or "")[:10]
    platform = clean_text(row.get("platform_label") or row.get("platform") or "")
    return f"text:{platform.lower()}|{published_at}|{title}"


def article_week_start(row: dict[str, Any]) -> str:
    parsed = parse_dt(row.get("published_at"))
    if not parsed:
        return ""
    week_start = parsed.date() - timedelta(days=parsed.weekday())
    return week_start.isoformat()


def article_brand_labels(row: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    labels: list[str] = []
    for brand in normalize_string_list(row.get("matched_brands")):
        if brand and brand not in labels:
            labels.append(brand)
    platform_label = clean_text(row.get("platform_label") or row.get("platform") or "")
    if platform_label:
        for item in [part.strip() for part in re.split(r"[,|/]+", platform_label) if part.strip()]:
            if item and item not in labels:
                labels.append(item)
    canonical: list[str] = []
    lookup = requested_display_platform_lookup(country_code)
    for label in labels:
        mapped = lookup.get(label.lower(), label)
        if mapped and mapped not in canonical:
            canonical.append(mapped)
    return canonical


def brand_week_counts(rows: list[dict[str, Any]], country_code: str = DEFAULT_COUNTRY_CODE) -> dict[tuple[str, str], int]:
    counts: Counter = Counter()
    for row in rows:
        week = article_week_start(row)
        if not week:
            continue
        for brand in article_brand_labels(row, country_code):
            counts[(brand, week)] += 1
    return dict(counts)


def week_starts_between(start: datetime, end: datetime) -> list[str]:
    current = start.date() - timedelta(days=start.date().weekday())
    final = end.date() - timedelta(days=end.date().weekday())
    weeks: list[str] = []
    while current <= final:
        weeks.append(current.isoformat())
        current = current + timedelta(days=7)
    return weeks


def build_brand_stage_funnel_summary(
    selected_platforms: list[str],
    *,
    start: datetime,
    end: datetime,
    country_code: str,
    raw_rows: list[dict[str, Any]],
    initial_deduped_rows: list[dict[str, Any]],
    survey_rows: list[dict[str, Any]],
    final_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    raw_counts = brand_week_counts(raw_rows, country_code)
    initial_counts = brand_week_counts(initial_deduped_rows, country_code)
    survey_counts = brand_week_counts(survey_rows, country_code)
    final_counts = brand_week_counts(final_rows, country_code)
    lookup = requested_display_platform_lookup(country_code)

    def _sum_brand_week(counts_map: dict[tuple[str, str], int], brand_label: str, week_start: str) -> int:
        if (brand_label, week_start) in counts_map:
            return counts_map[(brand_label, week_start)]
        target_low = clean_text(brand_label).lower()
        target_mapped = clean_text(lookup.get(target_low, "")).lower()
        target_concept = platform_alias_concept(brand_label)
        total = 0
        for (cand_brand, cand_week), cnt in counts_map.items():
            if cand_week != week_start:
                continue
            cand_low = clean_text(cand_brand).lower()
            if (
                cand_low == target_low
                or (target_mapped and cand_low == target_mapped)
                or (target_concept and platform_alias_concept(cand_brand) == target_concept)
            ):
                total += int(cnt or 0)
        return total

    rows: list[dict[str, Any]] = []
    for brand in selected_platforms:
        for week in week_starts_between(start, end):
            final_count = _sum_brand_week(final_counts, brand, week)
            rows.append(
                {
                    "brand": brand,
                    "week_start": week,
                    "raw_count": _sum_brand_week(raw_counts, brand, week),
                    "initial_dedupe_count": _sum_brand_week(initial_counts, brand, week),
                    "survey_filter_count": _sum_brand_week(survey_counts, brand, week),
                    "final_count": final_count,
                }
            )
    return rows


def diagnose_brand_stage_funnel(row: dict[str, Any]) -> str:
    raw_count = int(row.get("raw_count", 0) or 0)
    initial_count = int(row.get("initial_dedupe_count", 0) or 0)
    survey_count = int(row.get("survey_filter_count", 0) or 0)
    final_count = int(row.get("final_count", 0) or 0)

    if raw_count <= 2:
        return "候选较少，问题主要发生在搜索入池阶段"
    if initial_count and survey_count <= max(1, int(initial_count * 0.2)):
        return "入池候选有量，但多数在 AI 指标筛选阶段被排除"
    if survey_count and final_count <= max(1, int(survey_count * 0.5)):
        return "筛选后仍有候选，但最终去重/合并移除较多"
    if final_count == 0:
        return "有少量候选，但最终未保留可汇报新闻"
    return "各阶段有保留，可继续关注最终新闻质量"


def build_brand_stage_total_summary(
    selected_platforms: list[str],
    weekly_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    totals: dict[str, dict[str, Any]] = {
        brand: {
            "brand": brand,
            "raw_count": 0,
            "initial_dedupe_count": 0,
            "survey_filter_count": 0,
            "final_count": 0,
        }
        for brand in selected_platforms
    }
    for row in weekly_rows:
        brand = clean_text(row.get("brand") or "")
        if not brand:
            continue
        if brand not in totals:
            totals[brand] = {
                "brand": brand,
                "raw_count": 0,
                "initial_dedupe_count": 0,
                "survey_filter_count": 0,
                "final_count": 0,
            }
        for key in ("raw_count", "initial_dedupe_count", "survey_filter_count", "final_count"):
            totals[brand][key] += int(row.get(key, 0) or 0)

    summary_rows: list[dict[str, Any]] = []
    for brand, row in totals.items():
        summary = dict(row)
        summary["diagnosis"] = diagnose_brand_stage_funnel(summary)
        summary_rows.append(summary)
    return summary_rows


def broad_entry_platform_labels(row: dict[str, Any]) -> list[str]:
    labels = []
    for value in normalize_string_list(row.get("matched_brands")):
        if value in BROAD_ENTRY_PLATFORM_LABELS and value not in labels:
            labels.append(value)
    for key in ("platform_label", "platform"):
        value = clean_text(row.get(key) or "")
        if value in BROAD_ENTRY_PLATFORM_LABELS and value not in labels:
            labels.append(value)
    return labels


def build_broad_entry_platform_summary(
    promo_search_stats: dict[str, Any],
    source_rows: list[dict[str, Any]] | None = None,
    survey_rows: list[dict[str, Any]] | None = None,
    final_rows: list[dict[str, Any]] | None = None,
    survey_filter_stats: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    query_summary = promo_search_stats.get("platform_query_summary") or {}
    summary: dict[str, dict[str, Any]] = {}
    if not isinstance(query_summary, dict):
        return summary
    for row in query_summary.values():
        if not isinstance(row, dict):
            continue
        platform = clean_text(row.get("platform_label") or "")
        if platform not in BROAD_ENTRY_PLATFORM_LABELS:
            continue
        bucket = summary.setdefault(
            platform,
            {
                "target_market_feed_count": 0,
                "target_market_kept_count": 0,
                "broad_feed_count": 0,
                "broad_kept_count": 0,
                "broad_short_feed_count": 0,
                "broad_short_kept_count": 0,
                "broad_entry_count": 0,
                "multi_platform_event_kept_count": 0,
                "broad_entry_before_filter_count": 0,
                "broad_entry_ai_kept_count": 0,
                "broad_entry_final_count": 0,
                "broad_entry_ai_excluded_count": 0,
                "skipped_reason_count": {},
                "allowed_reason_count": {},
                "ai_excluded_reason_count": {},
            },
        )
        strategy = clean_text(row.get("query_strategy") or "")
        if strategy in {"platform_broad_eu_global", "platform_broad_short"}:
            bucket["broad_feed_count"] += int(row.get("feed_count") or 0)
            bucket["broad_kept_count"] += int(row.get("kept_count") or 0)
            bucket["broad_entry_count"] += int(row.get("broad_entry_count") or 0)
            if strategy == "platform_broad_short":
                bucket["broad_short_feed_count"] += int(row.get("feed_count") or 0)
                bucket["broad_short_kept_count"] += int(row.get("kept_count") or 0)
        else:
            bucket["target_market_feed_count"] += int(row.get("feed_count") or 0)
            bucket["target_market_kept_count"] += int(row.get("kept_count") or 0)
        skipped = row.get("skipped_reason_count") or {}
        if isinstance(skipped, dict):
            merged = Counter(bucket.get("skipped_reason_count") or {})
            merged.update({str(key): int(value or 0) for key, value in skipped.items()})
            bucket["skipped_reason_count"] = dict(merged)
        allowed = row.get("allowed_reason_count") or {}
        if isinstance(allowed, dict):
            merged_allowed = Counter(bucket.get("allowed_reason_count") or {})
            merged_allowed.update({str(key): int(value or 0) for key, value in allowed.items()})
            bucket["allowed_reason_count"] = dict(merged_allowed)
    source_rows = source_rows or []
    survey_rows = survey_rows or []
    final_rows = final_rows or []
    survey_keys = {article_identity_key(row) for row in survey_rows}
    final_keys = {article_identity_key(row) for row in final_rows}
    for row in source_rows:
        if clean_text(row.get("broad_entry")).lower() != "true":
            continue
        for platform in broad_entry_platform_labels(row):
            bucket = summary.setdefault(
                platform,
                {
                    "target_market_feed_count": 0,
                    "target_market_kept_count": 0,
                    "broad_feed_count": 0,
                    "broad_kept_count": 0,
                    "broad_short_feed_count": 0,
                    "broad_short_kept_count": 0,
                    "broad_entry_count": 0,
                    "multi_platform_event_kept_count": 0,
                    "broad_entry_before_filter_count": 0,
                    "broad_entry_ai_kept_count": 0,
                    "broad_entry_final_count": 0,
                    "broad_entry_ai_excluded_count": 0,
                    "skipped_reason_count": {},
                    "allowed_reason_count": {},
                    "ai_excluded_reason_count": {},
                },
            )
            bucket["broad_entry_before_filter_count"] += 1
            identity = article_identity_key(row)
            if identity in survey_keys:
                bucket["broad_entry_ai_kept_count"] += 1
            else:
                bucket["broad_entry_ai_excluded_count"] += 1
            if identity in final_keys:
                bucket["broad_entry_final_count"] += 1
            if clean_text(row.get("broad_entry_reason")) == "multi_platform_regulatory_or_market_event":
                bucket["multi_platform_event_kept_count"] += 1
    broad_ai_excluded = (survey_filter_stats or {}).get("broad_entry_ai_excluded_reason_counts") or {}
    if isinstance(broad_ai_excluded, dict):
        for platform, reasons in broad_ai_excluded.items():
            if platform not in summary or not isinstance(reasons, dict):
                continue
            merged_reasons = Counter(summary[platform].get("ai_excluded_reason_count") or {})
            merged_reasons.update({str(reason): int(count or 0) for reason, count in reasons.items()})
            summary[platform]["ai_excluded_reason_count"] = dict(merged_reasons)
    return summary


def build_low_volume_platform_diagnostics(
    brand_stage_total_summary: list[dict[str, Any]],
    promo_search_stats: dict[str, Any],
    broad_entry_platform_summary: dict[str, dict[str, Any]],
    platforms: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    target_platforms = ["TTS", "IG"] if platforms is None else list(platforms)
    engine_summary = promo_search_stats.get("platform_engine_summary") or {}
    query_summary = promo_search_stats.get("platform_query_summary") or {}
    brand_lookup = {
        clean_text(row.get("brand")): row
        for row in brand_stage_total_summary
        if isinstance(row, dict) and clean_text(row.get("brand"))
    }

    def _matches_platform(candidate: str, target: str, target_concept: str) -> bool:
        norm_cand = clean_text(candidate)
        if not norm_cand:
            return False
        if norm_cand == target or norm_cand.lower() == target.lower():
            return True
        return bool(target_concept and platform_alias_concept(norm_cand) == target_concept)

    diagnostics: dict[str, dict[str, Any]] = {}
    for platform in target_platforms:
        target_concept = platform_alias_concept(platform)
        brand_row = brand_lookup.get(platform)
        if not brand_row and target_concept:
            brand_row = next(
                (row for cand, row in brand_lookup.items() if _matches_platform(cand, platform, target_concept)),
                {},
            )
        brand_row = brand_row or {}

        skipped_counter: Counter = Counter()
        feed_count = 0
        kept_count = 0
        google_task_count = 0
        if isinstance(engine_summary, dict):
            for key, bucket in engine_summary.items():
                if not isinstance(bucket, dict) or "|" not in str(key):
                    continue
                plat_part, eng_part = str(key).rsplit("|", 1)
                if not _matches_platform(plat_part, platform, target_concept):
                    continue
                if eng_part.lower() == "google":
                    google_task_count += int(bucket.get("task_count") or 0)
                feed_count += int(bucket.get("feed_count") or 0)
                kept_count += int(bucket.get("kept_count") or 0)

        if isinstance(query_summary, dict):
            for row in query_summary.values():
                if not isinstance(row, dict):
                    continue
                if not _matches_platform(str(row.get("platform_label") or ""), platform, target_concept):
                    continue
                skipped = row.get("skipped_reason_count") or {}
                if isinstance(skipped, dict):
                    skipped_counter.update({str(reason): int(count or 0) for reason, count in skipped.items()})

        broad_row = broad_entry_platform_summary.get(platform)
        if not broad_row and target_concept and isinstance(broad_entry_platform_summary, dict):
            broad_row = next(
                (row for cand, row in broad_entry_platform_summary.items() if _matches_platform(cand, platform, target_concept)),
                {},
            )
        broad_row = broad_row or {}
        diagnostics[platform] = {
            "google_task_count": google_task_count,
            "search_feed_count": feed_count,
            "entry_kept_count": kept_count,
            "raw_count": int(brand_row.get("raw_count") or 0),
            "initial_dedupe_count": int(brand_row.get("initial_dedupe_count") or 0),
            "survey_filter_count": int(brand_row.get("survey_filter_count") or 0),
            "final_count": int(brand_row.get("final_count") or 0),
            "top_skipped_reason_count": dict(skipped_counter.most_common(6)),
            "broad_entry_before_filter_count": int(broad_row.get("broad_entry_before_filter_count") or broad_row.get("broad_entry_count") or 0),
            "broad_entry_ai_kept_count": int(broad_row.get("broad_entry_ai_kept_count") or 0),
            "broad_entry_final_count": int(broad_row.get("broad_entry_final_count") or 0),
        }
    return diagnostics


def apply_low_volume_fill(
    source_rows: list[dict[str, Any]],
    kept_rows: list[dict[str, Any]],
    survey_indicators: list[SurveyIndicator],
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
    target_per_brand_week: int = RECALL_TARGET_PER_BRAND_WEEK,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    normalized_recall_mode = clean_text(recall_mode).lower() or DEFAULT_RECALL_MODE
    if not source_rows or not survey_indicators:
        return kept_rows, {"enabled": False, "added_count": 0, "target_per_brand_week": target_per_brand_week}
    if normalized_recall_mode == "global" and target_per_brand_week == RECALL_TARGET_PER_BRAND_WEEK:
        target_per_brand_week = GLOBAL_RECALL_TARGET_PER_BRAND_WEEK

    grouped_indicators = group_survey_indicators_by_dimension(survey_indicators)
    question_lookup = build_survey_indicator_question_lookup(survey_indicators)
    indicator_dimensions = set(grouped_indicators)
    dimension_keyword_lookup = build_dimension_keyword_lookup(survey_indicators)
    existing_keys = {article_identity_key(row) for row in kept_rows}
    counts = Counter(brand_week_counts(kept_rows, country_code))
    added_rows: list[dict[str, Any]] = []
    candidates = [
        row for row in source_rows
        if article_identity_key(row) not in existing_keys and has_platform_level_balanced_signal(row)
    ]
    candidates.sort(key=lambda row: clean_text(row.get("published_at") or ""), reverse=True)

    for row in candidates:
        week = article_week_start(row)
        if not week:
            continue
        brands = article_brand_labels(row, country_code)
        low_brands = [brand for brand in brands if counts[(brand, week)] < target_per_brand_week]
        if not low_brands:
            continue
        enriched, _ = keyword_filter_single_article(
            row,
            grouped_indicators,
            indicator_dimensions,
            dimension_keyword_lookup,
            question_lookup,
            method="low_volume_fill",
            explanation=(
                "全局召回低量补充复评：该新闻具有平台级体验、信任、监管、服务、价格、生态或品牌感知信号，"
                "用于放宽映射限制并补足品牌周度新闻量。"
                if normalized_recall_mode == "global"
                else "低量补充复评：该新闻具有平台体验或NPS相关信号，用于补足品牌周度新闻量。"
            ),
        )
        if not enriched:
            continue
        enriched["survey_filter_confidence"] = "medium"
        enriched["volume_fill"] = "true"
        added_rows.append(enriched)
        existing_keys.add(article_identity_key(row))
        for brand in low_brands:
            counts[(brand, week)] += 1

    merged_rows = kept_rows + added_rows
    merged_rows.sort(key=lambda row: clean_text(row.get("published_at") or ""), reverse=True)
    return merged_rows, {
        "enabled": True,
        "added_count": len(added_rows),
        "recall_mode": normalized_recall_mode,
        "target_per_brand_week": target_per_brand_week,
        "added_brand_week_counts": {f"{brand}|{week}": count for (brand, week), count in brand_week_counts(added_rows, country_code).items()},
    }


def official_source_target(platform: str, country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, str]:
    country_sources = country_dict_setting(country_code, "official_sources")
    target = country_sources.get(platform)
    if not isinstance(target, dict):
        concept = platform_alias_concept(platform)
        if concept:
            for key, value in country_sources.items():
                if isinstance(value, dict) and platform_alias_concept(str(key)) == concept:
                    target = value
                    break
    if not isinstance(target, dict):
        if normalize_country_code(country_code) == DEFAULT_COUNTRY_CODE:
            fallback_sources = country_dict_setting(DEFAULT_COUNTRY_CODE, "official_sources")
            target = fallback_sources.get(platform) or {}
        else:
            target = {}
    return {
        "label": clean_text(target.get("label")) if isinstance(target, dict) else "",
        "url": clean_text(target.get("url")) if isinstance(target, dict) else "",
    }


def default_official_source_url(platform: str) -> str:
    target = country_dict_setting(DEFAULT_COUNTRY_CODE, "official_sources").get(platform, {})
    return clean_text(target.get("url")) if isinstance(target, dict) else ""


def country_for_official_source_url(source_url: str, default: str = DEFAULT_COUNTRY_CODE) -> str:
    parsed_source = urllib.parse.urlparse(source_url)
    source_host = parsed_source.netloc.lower()
    source_path = parsed_source.path.rstrip("/")
    best_country = normalize_country_code(default)
    best_score = 0

    for country_code in available_country_codes():
        for target in country_dict_setting(country_code, "official_sources").values():
            if not isinstance(target, dict):
                continue
            target_url = clean_text(target.get("url"))
            if not target_url:
                continue
            parsed_target = urllib.parse.urlparse(target_url)
            if parsed_target.netloc.lower() != source_host:
                continue
            target_path = parsed_target.path.rstrip("/")
            score = 1
            if target_path and (source_path == target_path or source_path.startswith(f"{target_path}/")):
                score += len(target_path)
            if parsed_target.query and parsed_target.query.lower() == parsed_source.query.lower():
                score += len(parsed_target.query)
            if score > best_score:
                best_country = country_code
                best_score = score

    return best_country


def source_matches_official_platform(source_url: str, platform: str) -> bool:
    source_host = urllib.parse.urlparse(source_url).netloc.lower()
    if not source_host:
        return False
    for country_code in available_country_codes():
        target = country_dict_setting(country_code, "official_sources").get(platform)
        if not isinstance(target, dict):
            continue
        target_url = clean_text(target.get("url"))
        target_host = urllib.parse.urlparse(target_url).netloc.lower()
        if source_host == target_host:
            return True
    return False


def list_available_platform_labels(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    country_config = get_country_config(country_code)
    if "available_platform_labels" in country_config:
        return [str(item) for item in country_config.get("available_platform_labels", []) if str(item).strip()]
    overrides = [str(item) for item in country_list_setting(country_code, "available_platform_labels") if str(item).strip()]
    if overrides:
        return overrides
    return [display_platform_label(platform, country_code) for platform in DISPLAY_TO_SOURCE_PLATFORM.values()]


def display_platform_label(platform: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    overrides = country_dict_setting(country_code, "platform_display_overrides")
    if platform in overrides:
        return str(overrides[platform])
    return SOURCE_TO_DISPLAY_PLATFORM.get(platform, platform)


def canonical_platform_label(value: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    """把同一品牌的不同写法归一到国家配置里的展示标签。

    2026-12-27 美国首轮：Bing 路径写 Shein、Google 路径写 SHEIN，TikTok Shop 与
    TikTok/TikTok Shop 并存，source_platform 维度统计被拆成多份。归一规则：
    精确匹配 → 大小写不敏感匹配 → 别名概念（platform_alias_concept）匹配。
    """
    label = clean_text(value)
    if not label:
        return ""
    labels = [clean_text(item) for item in country_list_setting(country_code, "available_platform_labels") if clean_text(item)]
    if label in labels:
        return label
    lowered = label.casefold()
    for item in labels:
        if item.casefold() == lowered:
            return item
    concept = platform_alias_concept(label)
    if concept:
        for item in labels:
            if platform_alias_concept(item) == concept:
                return item
    return SOURCE_TO_DISPLAY_PLATFORM.get(label, label)


def platform_search_terms(platform: str, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    overrides = country_dict_setting(country_code, "platform_search_term_overrides")
    if platform in overrides:
        return [clean_text(item) for item in overrides[platform] if clean_text(item)]
    normalized_platform = clean_text(platform).lower()
    for override_key, override_terms in overrides.items():
        if clean_text(override_key).lower() == normalized_platform and isinstance(override_terms, list):
            return [clean_text(item) for item in override_terms if clean_text(item)]
    source_platform = DISPLAY_TO_SOURCE_PLATFORM.get(platform)
    if source_platform is None:
        source_platform = next(
            (
                source
                for label, source in DISPLAY_TO_SOURCE_PLATFORM.items()
                if clean_text(label).lower() == normalized_platform
            ),
            None,
        )
    def _filter_non_japan_fallback_terms(raw_terms: list[str], fallback_source_label: str) -> list[str]:
        if normalize_country_code(country_code) == "japan":
            return raw_terms
        exclude_tokens = [
            clean_text(str(tok)).lower()
            for tok in country_list_setting(country_code, "platform_alias_exclude_tokens")
            if clean_text(str(tok))
        ]
        filtered: list[str] = []
        for raw_term in raw_terms:
            term_clean = clean_text(raw_term)
            if not term_clean:
                continue
            term_lower = term_clean.lower()
            if (
                "japan" in term_lower
                or ".co.jp" in term_lower
                or re.search(r"[\u3040-\u30ff]", term_clean)
                or any(tok in term_lower for tok in exclude_tokens)
            ):
                continue
            filtered.append(term_clean)
        meaningful = [
            t for t in filtered
            if t.lower() not in {clean_text(platform).lower(), clean_text(fallback_source_label).lower()}
        ]
        if not filtered or not meaningful:
            generated = generated_platform_search_terms(platform, country_code)[:5]
            return unique_clean_texts([*filtered, *generated])
        return filtered

    if source_platform is not None:
        if source_platform in overrides:
            return [clean_text(item) for item in overrides[source_platform] if clean_text(item)]
        for override_key, override_terms in overrides.items():
            if clean_text(override_key).lower() == clean_text(source_platform).lower() and isinstance(override_terms, list):
                return [clean_text(item) for item in override_terms if clean_text(item)]
        if source_platform in PLATFORM_SEARCH_TERMS:
            raw = [clean_text(item) for item in PLATFORM_SEARCH_TERMS.get(source_platform, []) if clean_text(item)]
            return _filter_non_japan_fallback_terms(raw, source_platform)
    raw_direct = [clean_text(item) for item in PLATFORM_SEARCH_TERMS.get(platform, [platform]) if clean_text(item)]
    return _filter_non_japan_fallback_terms(raw_direct, platform)


def contains_cjk(value: str) -> bool:
    return bool(re.search(r"[\u3400-\u9fff]", str(value or "")))


def normalize_platform_alias_token(value: str) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        return ""
    normalized = normalized.replace("（", "(").replace("）", ")")
    normalized = re.sub(r"\([^)]*\)", " ", normalized)
    normalized = re.sub(r"[^A-Za-z0-9]+", " ", normalized).strip().lower()
    return re.sub(r"\s+", " ", normalized)


def platform_alias_concept(platform: str) -> str:
    normalized = normalize_platform_alias_token(platform)
    collapsed = normalized.replace(" ", "")
    if not normalized:
        return ""
    if (
        "instagram" in normalized
        or collapsed in {"ig", "ins", "insdtc", "insshop", "instagramshop", "instagramshopping"}
        or ("ins" in normalized and "dtc" in normalized)
    ):
        return "instagram_shopping"
    if "tiktok" in normalized or collapsed in {"tts", "ttsop", "tiktokshop", "ttshop"}:
        return "tiktok_shop"
    if "amazon" in normalized:
        return "amazon"
    if "otto" in normalized:
        return "otto"
    if "zalando" in normalized:
        return "zalando"
    if "ebay" in normalized:
        return "ebay"
    if "mediamarkt" in collapsed or ("media" in normalized and "markt" in normalized) or "saturn" in normalized:
        return "mediamarkt_saturn"
    if "shein" in normalized:
        return "shein"
    if "temu" in normalized:
        return "temu"
    if "rakuten" in normalized:
        return "rakuten"
    return ""


def platform_alias_seed_terms(platform: str) -> list[str]:
    platform_name = str(platform or "").strip()
    concept = platform_alias_concept(platform_name)
    concept_terms = {
        "instagram_shopping": [
            platform_name,
            "Instagram Shopping",
            "Instagram Shop",
            "Instagram",
            "Instagram DTC",
            "IG",
            "INS",
            "INS-DTC",
        ],
        "tiktok_shop": [
            platform_name,
            "TikTok Shop",
            "TikTok",
            "TTS",
            "TT Shop",
        ],
        "amazon": [platform_name, "Amazon"],
        "otto": [platform_name, "Otto", "OTTO", "OTTO Market"],
        "zalando": [platform_name, "Zalando"],
        "ebay": [platform_name, "eBay"],
        "mediamarkt_saturn": [
            platform_name,
            "MediaMarkt / Saturn",
            "MediaMarkt",
            "Media Markt",
            "MediaMarktSaturn",
            "Saturn",
        ],
        "shein": [platform_name, "SHEIN", "Shein"],
        "temu": [platform_name, "Temu", "TEMU"],
        "rakuten": [platform_name, "Rakuten", "Rakuten Ichiba"],
    }
    return unique_clean_texts(concept_terms.get(concept, [platform_name]))


def custom_platform_country_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    config = get_country_config(country_code)
    terms: list[str] = []
    skip_tokens = [
        "market",
        "markets",
        "consumer",
        "consumers",
        "consommateur",
        "consommateurs",
        "mercado",
        "mercati",
        "mercato",
        "markt",
    ]
    for term in country_market_terms(country_code):
        normalized = clean_text(term)
        lowered = normalized.lower()
        if (
            not normalized
            or contains_cjk(normalized)
            or any(token in lowered for token in skip_tokens)
        ):
            continue
        if len(normalized.split()) > 2:
            continue
        if normalized.islower():
            normalized = normalized.title()
        if normalized not in terms:
            terms.append(normalized)
    google_gl = clean_text(str(config.get("google_news_gl") or "")).upper()
    if google_gl and google_gl not in terms:
        terms.append(google_gl)
    title_code = clean_text(country_code).replace("_", " ").title()
    if len(title_code) > 2 and title_code not in terms:
        terms.append(title_code)
    return terms


def generated_platform_search_terms(platform: str, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    platform_name = clean_text(platform)
    if not platform_name:
        return []
    config = get_country_config(country_code)
    google_gl = clean_text(str(config.get("google_news_gl") or "")).upper()
    country_terms = custom_platform_country_terms(country_code)
    primary_country = country_terms[0] if country_terms else clean_text(country_code).title()
    seed_terms = platform_alias_seed_terms(platform_name)
    candidates: list[str] = []

    def add_candidate(value: str) -> None:
        normalized = clean_text(value)
        if normalized and not contains_cjk(normalized) and normalized not in candidates:
            candidates.append(normalized)

    for seed in seed_terms:
        add_candidate(seed)
        seed_lower = seed.lower()
        has_country_marker = any(
            re.search(rf"(?:^|[^a-z0-9]){re.escape(t.lower())}(?:$|[^a-z0-9])", seed_lower)
            for t in [*country_terms[:3], google_gl]
            if clean_text(t)
        )
        if primary_country and not has_country_marker and primary_country.lower() not in seed_lower:
            add_candidate(f"{seed} {primary_country}")
        if google_gl and not has_country_marker:
            add_candidate(f"{seed} {google_gl}")

    concept = platform_alias_concept(platform_name)
    gl_lower = google_gl.lower()
    cctld_map = {
        "gb": "co.uk", "uk": "co.uk", "au": "com.au", "br": "com.br",
        "mx": "com.mx", "tr": "com.tr", "jp": "co.jp", "us": "com",
    }
    if concept in {"amazon", "zalando", "shein", "temu", "otto", "ebay"} and google_gl and len(google_gl) == 2:
        if not (gl_lower in {"cn", "vn", "id", "th", "ph", "my", "sg", "kr", "tr", "br", "mx"} and concept in {"ebay", "zalando", "otto"}):
            canonical = {
                "amazon": "Amazon",
                "zalando": "Zalando",
                "shein": "shein",
                "temu": "temu",
                "otto": "otto",
                "ebay": "ebay",
            }[concept]
            suffix = cctld_map.get(gl_lower, gl_lower)
            add_candidate(f"{canonical}.{suffix}")
    elif concept == "instagram_shopping":
        for term in country_terms[:3]:
            add_candidate(f"Instagram Shopping {term}")
            add_candidate(f"Instagram Shop {term}")
            add_candidate(f"Instagram {term}")
    elif concept == "tiktok_shop":
        for term in country_terms[:3]:
            add_candidate(f"TikTok Shop {term}")
            add_candidate(f"TikTok {term}")

    return candidates


def expanded_platform_search_terms(platform: str, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    configured_terms = platform_search_terms(platform, country_code)
    if country_code in {'es', 'spain'} and clean_text(platform).lower() == 'aliexpress':
        configured_terms = [*configured_terms, 'AliExpress España', 'AliExpress.es', 'AliExpress Plaza']
    normalized_platform = clean_text(platform)
    if configured_terms and any(clean_text(term).lower() != normalized_platform.lower() for term in configured_terms):
        return unique_clean_texts(configured_terms)
    return unique_clean_texts([normalized_platform, *configured_terms, *generated_platform_search_terms(platform, country_code)])


def platform_alias_effective_summary(
    platforms: list[str],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    full_name_signals = {
        "TTS": ["tiktok shop", "tiktok"],
        "TikTok Shop": ["tiktok shop", "tiktok"],
        "IG": ["instagram", "instagram shop", "instagram shopping"],
        "Instagram": ["instagram", "instagram shop", "instagram shopping"],
        "Instagram Shopping": ["instagram", "instagram shop", "instagram shopping"],
    }
    abbreviation_signals = {
        "TTS": {"tts", "tt shop"},
        "TikTok Shop": {"tts", "tt shop"},
        "IG": {"ig", "ins", "ins-dtc"},
        "Instagram": {"ig", "ins", "ins-dtc"},
        "Instagram Shopping": {"ig", "ins", "ins-dtc"},
    }
    for platform in platforms:
        normalized_platform = clean_text(platform)
        terms = expanded_platform_search_terms(normalized_platform, country_code)
        lowered_terms = [clean_text(term).lower() for term in terms]
        concept = platform_alias_concept(normalized_platform)
        canonical_key = "TTS" if concept == "tiktok_shop" else ("IG" if concept == "instagram_shopping" else normalized_platform)
        full_signals = full_name_signals.get(canonical_key, [normalized_platform.lower()])
        abbrev_signals = abbreviation_signals.get(canonical_key, set())
        has_full_name = any(any(signal in term for signal in full_signals) for term in lowered_terms)
        abbreviation_only = bool(terms) and not has_full_name and all(term in abbrev_signals for term in lowered_terms)
        warnings: list[str] = []
        if canonical_key in {"TTS", "IG"} and not has_full_name:
            warnings.append("品牌别名未展开到全称，可能影响搜索入池。")
        if abbreviation_only:
            warnings.append("品牌别名似乎只包含缩写，建议补充平台全称。")
        summary[normalized_platform] = {
            "alias_count": len(terms),
            "has_full_name": has_full_name,
            "abbreviation_only": abbreviation_only,
            "representative_terms": terms[:12],
            "warnings": warnings,
        }
    return summary


def requested_platform_lookup(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for source_platform, aliases in CANONICAL_PLATFORM_ALIASES.items():
        mapping[clean_text(source_platform).lower()] = source_platform
        mapping[clean_text(display_platform_label(source_platform, country_code)).lower()] = source_platform
        normalized_aliases = aliases
        alias_exclude_tokens = [clean_text(str(token)).lower() for token in country_list_setting(country_code, "platform_alias_exclude_tokens")]
        if alias_exclude_tokens:
            normalized_aliases = [
                alias
                for alias in aliases
                if not any(token in clean_text(alias).lower() for token in alias_exclude_tokens)
            ]
        for alias in normalized_aliases:
            normalized = clean_text(alias).lower()
            if normalized:
                mapping[normalized] = source_platform
    for source_platform in DISPLAY_TO_SOURCE_PLATFORM.values():
        display_label = display_platform_label(source_platform, country_code)
        for alias in [
            source_platform,
            display_label,
            *platform_search_terms(source_platform, country_code),
            *platform_search_terms(display_label, country_code),
        ]:
            normalized = clean_text(alias).lower()
            if normalized:
                mapping[normalized] = source_platform
    return mapping


def requested_display_platform_lookup(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for display_label in list_available_platform_labels(country_code):
        for alias in expanded_platform_search_terms(display_label, country_code):
            normalized = clean_text(alias).lower()
            if normalized:
                mapping[normalized] = display_label
    return mapping


def resolve_requested_platforms(
    requested_platforms: list[str] | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> tuple[list[str], list[str], list[str]]:
    requested = [clean_text(item) for item in (requested_platforms or []) if clean_text(item)]
    if not requested and normalize_country_code(country_code) != DEFAULT_COUNTRY_CODE:
        requested = [clean_text(item) for item in list_available_platform_labels(country_code) if clean_text(item)]
    if not requested:
        source_platforms = list(DISPLAY_TO_SOURCE_PLATFORM.values())
        display_platforms = [display_platform_label(item, country_code) for item in source_platforms]
        return display_platforms, source_platforms, []

    lookup = requested_platform_lookup(country_code)
    display_lookup = requested_display_platform_lookup(country_code)
    selected_source_platforms: list[str] = []
    selected_display_platforms: list[str] = []
    custom_platforms: list[str] = []
    for item in requested:
        source_platform = lookup.get(item.lower())
        if source_platform:
            if source_platform not in selected_source_platforms:
                selected_source_platforms.append(source_platform)
            display_label = display_platform_label(source_platform, country_code)
            if display_label not in selected_display_platforms:
                selected_display_platforms.append(display_label)
            continue
        display_label = display_lookup.get(item.lower())
        if display_label:
            source_platform = DISPLAY_TO_SOURCE_PLATFORM.get(display_label)
            if source_platform:
                if source_platform not in selected_source_platforms:
                    selected_source_platforms.append(source_platform)
                normalized_display = display_platform_label(source_platform, country_code)
                if normalized_display not in selected_display_platforms:
                    selected_display_platforms.append(normalized_display)
            elif display_label not in custom_platforms:
                custom_platforms.append(display_label)
            continue
        if item not in custom_platforms:
            custom_platforms.append(item)
    return selected_display_platforms, selected_source_platforms, custom_platforms


def build_media_search_terms(requested_platforms: list[str] | None, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    _, selected_source_platforms, custom_platforms = resolve_requested_platforms(requested_platforms, country_code)
    terms: list[str] = []
    for source_platform in selected_source_platforms:
        for term in platform_search_terms(source_platform, country_code):
            normalized = clean_text(term)
            if normalized and normalized not in terms:
                terms.append(normalized)
    for platform in custom_platforms:
        for term in expanded_platform_search_terms(platform, country_code):
            normalized = clean_text(term)
            if normalized and normalized not in terms:
                terms.append(normalized)
    return terms


def build_source_search_terms(
    requested_platforms: list[str] | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    *,
    max_terms_per_platform: int = SOURCE_SHORT_WINDOW_MAX_TERMS_PER_PLATFORM,
) -> list[str]:
    """Build a compact term set for configured source-site search.

    Source adapters run a query per term. For short windows, using every alias
    makes slow/low-yield sources dominate runtime without improving recency
    yield. Keep brand coverage, but cap aliases per selected platform.
    """
    selected_display_platforms, selected_source_platforms, custom_platforms = resolve_requested_platforms(
        requested_platforms,
        country_code,
    )
    terms: list[str] = []

    for display_label, source_platform in zip(selected_display_platforms, selected_source_platforms):
        candidates = [display_label, source_platform]
        candidates.extend(platform_search_terms(source_platform, country_code))
        for term in unique_clean_texts(candidates)[:max(1, max_terms_per_platform)]:
            if term not in terms:
                terms.append(term)

    for platform in custom_platforms:
        if clean_text(platform) == "TTS":
            candidates = ["TikTok Shop", "TikTok"]
        elif clean_text(platform) == "IG":
            candidates = ["Instagram Shopping", "Instagram"]
        else:
            candidates = [platform]
            candidates.extend(expanded_platform_search_terms(platform, country_code))
        for term in unique_clean_texts(candidates)[:max(1, max_terms_per_platform)]:
            if term not in terms:
                terms.append(term)

    return terms or build_media_search_terms(requested_platforms, country_code)


COUNTRY_TOPIC_RECALL_TERMS: dict[str, list[str]] = {
    "japan": [
        "EC 消費者 トレンド",
        "Z世代 SNS 購買",
        "SNSショッピング",
        "ライブコマース",
        "EC モール 認知",
        "EC 物流",
        "EC 決済",
        "EC セール",
        "ネット通販 調査",
        "ソーシャルコマース",
    ],
    "us": [
        "ecommerce consumer trends",
        "social commerce shopping",
        "Gen Z shopping behavior",
        "online marketplace survey",
        "retail media ecommerce",
        "livestream shopping",
    ],
    "gb": [
        "UK ecommerce consumer trends",
        "UK social commerce shopping",
        "UK Gen Z shopping behavior",
        "UK online marketplace survey",
        "UK retail media ecommerce",
    ],
    "germany": [
        "Deutschland E-Commerce Verbraucher",
        "Deutschland Social Commerce",
        "Deutschland Onlinehandel Studie",
        "Deutschland Marktplatz Händler",
        "Deutschland Lieferung Zahlung E-Commerce",
        "Germany ecommerce Onlinehandel",
    ],
    "france": [
        "France e-commerce consommateurs",
        "commerce social France",
        "étude e-commerce France",
        "marketplace France consommateurs",
        "livraison paiement e-commerce France",
    ],
    "es": [
        "España comercio electrónico consumidores",
        "social commerce España",
        "Gen Z compras redes sociales España",
        "marketplace España estudio",
        "envío pago comercio electrónico España",
    ],
    "italy": [
        "Italia e-commerce consumatori",
        "social commerce Italia",
        "Gen Z acquisti social Italia",
        "marketplace Italia ricerca",
        "pagamenti consegna e-commerce Italia",
    ],
    "br": [
        "Brasil e-commerce consumidores",
        "social commerce Brasil",
        "Geração Z compras redes sociais Brasil",
        "marketplace Brasil pesquisa",
        "pagamento entrega e-commerce Brasil",
    ],
    "mx": [
        "México comercio electrónico consumidores",
        "social commerce México",
        "Gen Z compras redes sociales México",
        "marketplace México estudio",
        "pagos entrega ecommerce México",
    ],
    "nl": [
        "Nederland webshop consumenten onderzoek",
        "online winkelen Nederland Thuiswinkel",
        "pakketbezorging retouren webshop Nederland",
        "social commerce Nederland jongeren",
        "ecommerce Nederland marktaandeel trends",
    ],
    "pl": [
        "Polska rynek e-commerce konsumenci raport",
        "zakupy online Polska paczkomaty dostawa",
        "social commerce zakupy na żywo Polska",
        "UOKiK ochrona konsumentów e-commerce Polska",
        "ecommerce Poland consumer trends",
    ],
    "tr": [
        "Türkiye e-ticaret tüketici trendleri rapor",
        "online alışveriş kargo iade Türkiye",
        "canlı alışveriş sosyal medya Türkiye",
        "e-ticaret gümrük düzenleme Türkiye",
        "Turkey ecommerce market trends",
    ],
    "kr": [
        "한국 이커머스 소비자 트렌드 조사",
        "온라인 쇼핑 새벽배송 택배 한국",
        "해외직구 관세 소비자 보호 한국",
        "라이브커머스 숏폼 쇼핑 한국",
        "Korea ecommerce consumer trends",
    ],
    "cn": [
        "中国电商消费者趋势调查报告",
        "直播带货短视频购物消费趋势",
        "快递物流配送体验退货售后",
        "跨境电商消费投诉质量安全",
        "China ecommerce consumer trends",
    ],
    "id": [
        "Indonesia ecommerce tren konsumen riset",
        "belanja online ongkir pengiriman Indonesia",
        "live shopping social commerce Indonesia",
        "perlindungan konsumen regulasi impor Indonesia",
        "Gen Z shopping behavior Indonesia",
    ],
    "th": [
        "ประเทศไทย อีคอมเมิร์ซ พฤติกรรมผู้บริโภค",
        "ช้อปปิ้งออนไลน์ จัดส่ง คืนเงิน ไทย",
        "ไลฟ์คอมเมิร์ซ โซเชียลคอมเมิร์ซ ไทย",
        "ภาษีนำเข้า คุ้มครองผู้บริโภค ออนไลน์ ไทย",
        "Thailand ecommerce consumer trends",
    ],
    "vn": [
        "Việt Nam thương mại điện tử xu hướng",
        "mua sắm trực tuyến giao hàng Việt Nam",
        "bán hàng livestream mạng xã hội Việt Nam",
        "bảo vệ người tiêu dùng hoàn tiền Việt Nam",
        "Vietnam ecommerce consumer trends",
    ],
    "my": [
        "Malaysia ecommerce consumer shopping trends",
        "online shopping delivery refund Malaysia",
        "social commerce live shopping Malaysia",
        "Malaysia e-dagang trend pengguna laporan",
        "Gen Z shopping behavior Malaysia",
    ],
    "sg": [
        "Singapore ecommerce consumer trends survey",
        "online shopping delivery refund Singapore",
        "social commerce live shopping Singapore",
        "consumer protection scam rating Singapore",
        "Gen Z shopping behavior Singapore",
    ],
    "ph": [
        "Philippines ecommerce consumer shopping trends",
        "online shopping delivery COD refund Philippines",
        "social commerce live selling Philippines",
        "consumer protection customs Philippines",
        "Gen Z shopping behavior Philippines",
    ],
    "au": [
        "Australia ecommerce consumer trends survey",
        "online shopping delivery returns Australia",
        "social commerce Gen Z shopping Australia",
        "ACCC consumer protection online retail Australia",
        "Click Frenzy Black Friday Australia retail",
    ],
}


GENERIC_TOPIC_RECALL_TERMS = [
    "ecommerce consumer trends",
    "online shopping behavior",
    "marketplace consumer survey",
    "social commerce shopping",
    "Gen Z shopping behavior",
    "live shopping ecommerce",
    "retail media ecommerce",
    "online shopping trust",
    "ecommerce logistics delivery",
    "ecommerce payment trends",
    "shopping promotions awareness",
]


LOCAL_TOPIC_RECALL_TEMPLATES = [
    "{market} ecommerce consumer trends",
    "{market} online shopping behavior",
    "{market} marketplace survey",
    "{market} social commerce",
    "{market} Gen Z shopping",
    "{market} ecommerce delivery payment",
    "{market} online shopping trust",
]


def survey_indicator_topic_terms(
    survey_indicators: list[SurveyIndicator] | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    terms: list[str] = []
    dimension_lookup = build_dimension_keyword_lookup(survey_indicators or [])
    for dimension in list_survey_dimensions(survey_indicators or []):
        for term in dimension_search_terms(dimension, dimension_lookup, country_code):
            normalized = clean_text(term)
            if normalized and normalized not in terms:
                terms.append(normalized)
    return terms


def country_config_topic_recall_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    terms: list[str] = []
    for key in ["topic_recall_terms", "industry_topic_terms", "consumer_topic_terms"]:
        for term in country_list_setting(country_code, key):
            normalized = clean_text(str(term))
            if normalized and normalized not in terms:
                terms.append(normalized)
    return terms


def generated_country_topic_recall_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    market_terms = [
        clean_text(str(term))
        for term in country_market_terms(country_code)
        if clean_text(str(term))
    ]
    compact_market_terms = [
        term
        for term in market_terms
        if len(term) <= 40 and len(term.split()) <= 4
    ]
    terms: list[str] = []
    for market in compact_market_terms[:4]:
        for template in LOCAL_TOPIC_RECALL_TEMPLATES:
            value = clean_text(template.format(market=market))
            if value and value not in terms:
                terms.append(value)
    for term in GENERIC_TOPIC_RECALL_TERMS:
        if term not in terms:
            terms.append(term)
    return terms


def country_topic_recall_terms(
    country_code: str = DEFAULT_COUNTRY_CODE,
    survey_indicators: list[SurveyIndicator] | None = None,
) -> list[str]:
    normalized_country = normalize_country_code(country_code)
    configured_terms = unique_clean_texts(country_config_topic_recall_terms(normalized_country))
    # 2026-12-27 德国：配置主题词为空时，生成的 “Deutschland × 英文模板” 排列占了
    # 28/36 条，真正在跑的只有内置 4 条。配置里写了主题词就不再混入生成模板；
    # 配置为空的国家维持原来的回退顺序。
    terms = unique_clean_texts(
        configured_terms
        + COUNTRY_TOPIC_RECALL_TERMS.get(normalized_country, [])
        + ([] if configured_terms else generated_country_topic_recall_terms(normalized_country))
        + survey_indicator_topic_terms(survey_indicators, normalized_country)
    )
    return terms[:36]


# Builds recall queries for search
def build_recall_source_search_terms(
    requested_platforms: list[str] | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    survey_indicators: list[SurveyIndicator] | None = None,
) -> list[str]:
    return unique_clean_texts(
        build_media_search_terms(requested_platforms, country_code)
        + country_topic_recall_terms(country_code, survey_indicators)
    )


def strategic_event_recall_terms(
    requested_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    base_terms = unique_clean_texts(requested_terms or build_media_search_terms(None, country_code))
    topic_terms = country_topic_recall_terms(country_code)
    event_terms = [
        "GMV",
        "AI",
        "AI search",
        "shopping agent",
        "super agent",
        "financial results",
        "earnings",
        "market size",
        "market share",
        "platform strategy",
        "consumer survey",
        "shopping behavior",
        "social commerce",
        "live commerce",
        "Gen Z",
        "fee",
        "commission",
        "policy",
        "seller",
        "logistics",
        "payment",
        "GMS",
        "gross merchandise",
        "report",
        "trend",
        "調査",
        "決算",
        "流通総額",
        "流通額",
        "市場規模",
        "AI検索",
        "スーパーエージェント",
        "エージェント",
        "ライブコマース",
        "SNS購買",
        "手数料",
        "出店料",
        "ポリシー",
        "ファッション",
        "トレンド",
        "Kalodata",
        "SHEIN TOKYO",
        "Try On Me",
        "楽天 AI",
        "楽天 スーパーエージェント",
    ]
    paired_terms: list[str] = []
    for event in event_terms:
        for base in base_terms[:12]:
            paired_terms.append(f"{base} {event}")
    return unique_clean_texts(paired_terms + base_terms + event_terms + topic_terms)


def media_match_targets(requested_platforms: list[str] | None, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    _, selected_source_platforms, custom_platforms = resolve_requested_platforms(requested_platforms, country_code)
    return selected_source_platforms + custom_platforms


def unique_clean_texts(values: list[str]) -> list[str]:
    ordered: list[str] = []
    for value in values:
        normalized = clean_text(value)
        if normalized and normalized not in ordered:
            ordered.append(normalized)
    return ordered


def normalize_promo_search_keyword_blocks(
    raw_text: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[tuple[str, str]]:
    source_text = normalize_promo_search_keywords_text(raw_text, country_code)
    blocks: list[tuple[str, str]] = []
    for line_index, raw_line in enumerate(source_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        label = f'custom_{line_index}'
        query_block = line
        for separator in ['=', ':']:
            if separator in line:
                possible_label, possible_block = line.split(separator, 1)
                if possible_block.strip():
                    label = clean_text(possible_label) or label
                    query_block = possible_block.strip()
                    break
        query_block = query_block.strip()
        if not query_block:
            continue
        block_key = clean_text(query_block)
        if not block_key:
            continue
        if not any(existing_block == query_block for _, existing_block in blocks):
            blocks.append((label, query_block))
    return blocks


def normalize_related_news_search_keyword_blocks(
    raw_text: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
) -> list[tuple[str, str]]:
    source_text = normalize_related_news_search_keywords_text(raw_text, country_code, recall_mode)
    blocks: list[tuple[str, str]] = []
    for line_index, raw_line in enumerate(source_text.splitlines(), start=1):
        for split_index, line in enumerate(split_keyword_line_into_blocks(raw_line), start=1):
            line = line.strip()
            if not line:
                continue
            label = f"related_news_{line_index}"
            if split_index > 1:
                label = f"{label}_{split_index}"
            query_block = line
            for separator in ['=', ':']:
                if separator in line:
                    possible_label, possible_block = line.split(separator, 1)
                    if possible_block.strip():
                        label = clean_text(possible_label) or label
                        query_block = possible_block.strip()
                        break
            query_block = query_block.strip()
            if not query_block:
                continue
            if not any(existing_block == query_block for _, existing_block in blocks):
                blocks.append((label, query_block))
    for label, query_block in (recall_enhanced_related_news_query_blocks(country_code) if recall_mode != "strict" else []):
        if not any(clean_text(existing_block) == clean_text(query_block) for _, existing_block in blocks):
            blocks.append((label, query_block))
    return blocks


def normalize_report_search_keyword_blocks(
    raw_text: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[tuple[str, str]]:
    source_text = normalize_report_search_keywords_text(raw_text, country_code)
    blocks: list[tuple[str, str]] = []
    for line_index, raw_line in enumerate(source_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        label = f"report_{line_index}"
        query_block = line
        for separator in ['=', ':']:
            if separator in line:
                possible_label, possible_block = line.split(separator, 1)
                if possible_block.strip():
                    label = clean_text(possible_label) or label
                    query_block = possible_block.strip()
                    break
        query_block = query_block.strip()
        if not query_block:
            continue
        if not any(existing_block == query_block for _, existing_block in blocks):
            blocks.append((label, query_block))
    industry_blocks = [
        (
            "industry_trend",
            '(trend OR trends OR "market trend" OR "industry trend" OR adoption OR penetration OR "consumer behavior" OR "ecommerce growth" OR "social commerce" OR "marketplace report")',
        ),
    ]
    for index, term in enumerate(country_topic_recall_terms(country_code)[:8], start=1):
        industry_blocks.append((f"industry_trend_local_{index}", term))
    for label, query_block in industry_blocks:
        if not any(existing_block == query_block for _, existing_block in blocks):
            blocks.append((label, query_block))
    return blocks


def select_promo_search_engines(engine_mode: str) -> list[str]:
    normalized = clean_text(engine_mode).lower()
    if normalized == "google":
        return ["google"]
    if normalized == "bing":
        return ["bing"]
    return ["google", "bing"]


def build_promo_brand_terms(
    display_label: str,
    source_platform: str | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    norm_country = normalize_country_code(country_code)
    is_jp = norm_country == "japan"
    terms: list[str] = []

    def add_term(value: str) -> None:
        normalized = clean_text(value)
        if not normalized:
            return
        lowered = normalized.lower()
        if not is_jp and (
            lowered in {"amazon japan", "amazon.co.jp", "rakuten ichiba"}
            or any(jp_tok in lowered for jp_tok in ("楽天市場", "らくてん", "アマゾン"))
            or re.search(r"[\u3040-\u30ff]", normalized)
        ):
            return
        words = normalized.split()
        if len(words) >= 2 and words[-1].lower() == words[-2].lower():
            return
        if any(existing.lower() == lowered for existing in terms):
            return
        terms.append(normalized)

    add_term(display_label)
    for alias in expanded_platform_search_terms(display_label, country_code):
        add_term(alias)
    if source_platform:
        normalized_source_platform = clean_text(source_platform).lower()
        alias_exclude_tokens = [clean_text(str(token)).lower() for token in country_list_setting(country_code, "platform_alias_exclude_tokens")]
        should_include_source_platform = '/' not in clean_text(source_platform)
        if should_include_source_platform and (
            not alias_exclude_tokens
            or not any(token in normalized_source_platform for token in alias_exclude_tokens)
        ):
            add_term(source_platform)
        for alias in platform_search_terms(source_platform, country_code):
            add_term(alias)
        for alias in platform_match_aliases(source_platform, country_code):
            add_term(alias)

    has_specific_tiktok_shop = any("tiktok shop" in t.lower() or "tiktokショップ" in t.lower() or "틱톡샵" in t or "ติ๊กต็อกช็อป" in t for t in terms)
    filtered_terms = [
        t for t in terms
        if not (has_specific_tiktok_shop and t.lower() in {"tiktok", "tts"})
        and not (t.lower() in {"ig", "ins", "ins-dtc", "facebook", "fb"} and any(len(o) > 4 for o in terms))
    ] or terms

    preferred: list[str] = []
    for term in filtered_terms:
        lowered = term.lower()
        if any(token in lowered for token in ["shop", "市場", "amazon", "rakuten", "qoo10", "temu", "shein", "tiktok", "mercadol", "shopee", "lazada", "trendyol", "allegro", "bol", "otto", "zalando", "cdiscount"]):
            if term not in preferred:
                preferred.append(term)
    for term in filtered_terms:
        if term not in preferred:
            preferred.append(term)
        if len(preferred) >= 4:
            break
    return preferred[:4]


def is_instagram_platform_label(label: str | None, source_platform: str | None = None) -> bool:
    values = [clean_text(label), clean_text(source_platform)]
    return any(platform_alias_concept(value) == "instagram_shopping" for value in values if value)


def is_tiktok_shop_platform_label(label: str | None, source_platform: str | None = None) -> bool:
    values = [clean_text(label), clean_text(source_platform)]
    return any(platform_alias_concept(value) == "tiktok_shop" for value in values if value)


def instagram_commerce_brand_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    country_terms = custom_platform_country_terms(country_code)
    primary_country = country_terms[0] if country_terms else clean_text(country_code).title()
    candidates = [
        "Instagram",
        "Instagram Shop",
        "Instagram Shopping",
        "Instagram ecommerce",
        "Instagram social commerce",
        "Instagram creator shop",
    ]
    if primary_country:
        candidates.extend(
            [
                f"Instagram {primary_country}",
                f"Instagram Shop {primary_country}",
                f"Instagram Shopping {primary_country}",
                f"Instagram ecommerce {primary_country}",
            ]
        )
    if clean_text(country_code).lower() == "italy":
        candidates.extend(
            [
                "Instagram Italia",
                "Instagram Shop Italia",
                "Instagram Shopping Italia",
            ]
        )
    return unique_clean_texts(candidates)


def instagram_commerce_qualifier_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    candidates = [
        "Instagram Shop",
        "Instagram Shopping",
        "Instagram ecommerce",
        "Instagram social commerce",
        "Instagram creator shop",
        "Instagram business",
        "Instagram checkout",
        "Meta shopping tools",
        "Meta commerce",
        "Meta commerce tools",
        "Meta business tools",
        "Meta ads commerce",
        "creator economy",
        "reels shopping",
        "shoppable posts",
        "brand partnership",
        "creator marketplace",
        "business tools",
        "social commerce",
        "creator shop",
        "ecommerce",
        "shopping",
        "shop",
        "checkout",
    ]
    if clean_text(country_code).lower() == "italy":
        candidates.extend(
            [
                "shopping su Instagram",
                "acquisti su Instagram",
                "comprare su Instagram",
                "negozio Instagram",
                "social commerce Italia",
                "ecommerce Instagram Italia",
                "creator economy Italia",
                "strumenti business Instagram",
                "shopping nei Reels",
                "post acquistabili",
            ]
        )
    if clean_text(country_code).lower() == "germany":
        candidates.extend(
            [
                "Shopping auf Instagram",
                "Instagram Shopping Deutschland",
                "Instagram Shop Deutschland",
                "Social Commerce Deutschland",
                "Creator Economy Deutschland",
                "Meta Werbeanzeigen E-Commerce",
            ]
        )
    return unique_clean_texts(candidates)


def instagram_strong_commerce_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    terms = [
        "Instagram Shop",
        "Instagram Shopping",
        "Instagram ecommerce",
        "Instagram social commerce",
        "Instagram creator shop",
        "Instagram checkout",
        "Meta shopping tools",
        "Meta commerce",
        "Meta commerce tools",
        "Meta business tools",
        "Meta ads commerce",
        "social commerce",
        "creator shop",
        "reels shopping",
        "shoppable posts",
        "checkout",
    ]
    if clean_text(country_code).lower() == "italy":
        terms.extend([
            "shopping su Instagram",
            "acquisti su Instagram",
            "comprare su Instagram",
            "negozio Instagram",
            "social commerce Italia",
            "shopping nei Reels",
            "post acquistabili",
        ])
    if clean_text(country_code).lower() == "germany":
        terms.extend([
            "Shopping auf Instagram",
            "Instagram Shopping Deutschland",
            "Instagram Shop Deutschland",
            "Social Commerce Deutschland",
            "Social Commerce",
        ])
    return unique_clean_texts(terms)


def instagram_weak_commerce_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    terms = [
        "Instagram business",
        "Instagram business tools",
        "Meta commerce",
        "Meta commerce tools",
        "Meta business tools",
        "Meta ads commerce",
        "creator economy",
        "brand partnership",
        "creator marketplace",
        "shoppable posts",
        "reels shopping",
        "business tools",
        "small business",
        "merchant",
        "advertising",
        "ads",
        "commerce",
    ]
    if clean_text(country_code).lower() == "italy":
        terms.extend([
            "creator economy Italia",
            "strumenti business Instagram",
            "piccole imprese",
            "commercianti",
            "pubblicità",
        ])
    return unique_clean_texts(terms)


def temu_eu_global_impact_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    terms = [
        "EU",
        "European Union",
        "European Commission",
        "Europe",
        "European",
        "DSA",
        "Digital Services Act",
        "consumer protection",
        "consumer rights",
        "customs",
        "low value parcel",
        "low-value parcels",
        "de minimis",
        "online marketplace",
        "platform regulation",
        "product safety",
        "privacy",
        "data protection",
        "GDPR",
        "investigation",
        "compliance",
        "counterfeit",
        "illegal products",
        "market share",
        "growth",
    ]
    if clean_text(country_code).lower() == "italy":
        terms.extend(
            [
                "Unione Europea",
                "Commissione europea",
                "Europa",
                "protezione consumatori",
                "tutela dei consumatori",
                "dogane",
                "pacchi di basso valore",
                "marketplace online",
                "sicurezza prodotti",
                "privacy",
                "dati personali",
                "indagine",
                "inchiesta",
                "conformità",
                "contraffazione",
                "prodotti illegali",
            ]
        )
    return unique_clean_texts(terms)


def article_text_for_matching(article: dict[str, Any]) -> str:
    return clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    )


def article_matches_temu_broad_context(article: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> bool:
    combined_text = article_text_for_matching(article)
    if not combined_text:
        return False
    if not any(alias_matches(combined_text, alias) for alias in expanded_platform_search_terms("TEMU", country_code)):
        return False
    return any(alias_matches(combined_text, term) for term in temu_eu_global_impact_terms(country_code))


def article_matches_instagram_broad_context(article: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> bool:
    combined_text = article_text_for_matching(article)
    if not combined_text:
        return False
    platform_signal = any(alias_matches(combined_text, term) for term in ["Instagram", "Meta"])
    commerce_signal = any(
        alias_matches(combined_text, term)
        for term in unique_clean_texts(instagram_strong_commerce_terms(country_code) + instagram_weak_commerce_terms(country_code))
    )
    return platform_signal and commerce_signal


def tiktok_shop_broad_context_terms(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    terms = [
        "TikTok Shop",
        "social commerce",
        "live shopping",
        "live commerce",
        "creator economy",
        "creator marketplace",
        "seller",
        "sellers",
        "merchant",
        "merchants",
        "marketplace",
        "payment",
        "delivery",
        "shipping",
        "return",
        "refund",
        "consumer protection",
        "regulation",
        "compliance",
        "privacy",
        "data",
        "product safety",
    ]
    if clean_text(country_code).lower() == "italy":
        terms.extend([
            "acquisti su TikTok",
            "negozio TikTok",
            "venditore",
            "venditori",
            "commercianti",
            "pagamento",
            "consegna",
            "spedizione",
            "reso",
            "rimborso",
            "tutela consumatori",
            "conformità",
            "sicurezza",
        ])
    elif clean_text(country_code).lower() in {"es", "mx"}:
        terms.extend([
            "comercio social",
            "compras",
            "vendedores",
            "tienda",
            "tiendas",
            "envíos",
            "envios",
            "entregas",
            "devoluciones",
            "consumo",
            "consumidores",
            "aduanas",
            "aranceles",
            "multa",
            "dsa",
            "regulación",
            "regulacion",
            "comisión europea",
            "seguridad",
        ])
    elif clean_text(country_code).lower() == "france":
        terms.extend([
            "boutique",
            "achats",
            "vendeurs",
            "livraison",
            "ventes",
            "commerce social",
            "consommateurs",
            "arnaques",
            "contrefaçons",
            "dsa",
            "régulation",
            "amende",
        ])
    return unique_clean_texts(terms)


def article_matches_tiktok_shop_broad_context(article: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> bool:
    combined_text = article_text_for_matching(article)
    if not combined_text:
        return False
    tiktok_signals = unique_clean_texts(
        expanded_platform_search_terms("TTS", country_code)
        + expanded_platform_search_terms("TikTok Shop", country_code)
        + ["TikTok"]
    )
    platform_signal = any(alias_matches(combined_text, alias) for alias in tiktok_signals)
    if not platform_signal:
        return False
    return any(alias_matches(combined_text, term) for term in tiktok_shop_broad_context_terms(country_code))


def article_matches_multi_platform_regulatory_event(article: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> bool:
    combined_text = article_text_for_matching(article)
    if not combined_text:
        return False
    has_temu = any(alias_matches(combined_text, alias) for alias in expanded_platform_search_terms("TEMU", country_code))
    if not has_temu:
        return False
    multi_platform_terms = [
        "Shein",
        "SHEIN",
        "AliExpress",
        "Chinese marketplace",
        "Chinese marketplaces",
        "Chinese platforms",
        "Chinese ecommerce",
        "piattaforme cinesi",
        "marketplace cinesi",
        "ecommerce cinese",
        "Shein e Temu",
        "AliExpress, Shein, Temu",
    ]
    has_multi_platform_signal = any(alias_matches(combined_text, term) for term in multi_platform_terms)
    has_regulatory_signal = any(alias_matches(combined_text, term) for term in temu_eu_global_impact_terms(country_code))
    return has_multi_platform_signal and has_regulatory_signal


def broad_entry_reason_for_article(
    article: dict[str, Any],
    task: dict[str, Any],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    platform_label = clean_text(task.get("platform_label"))
    if platform_label == "TEMU" and article_matches_multi_platform_regulatory_event(article, country_code):
        return "multi_platform_regulatory_or_market_event"
    if platform_label == "TEMU" and article_matches_temu_broad_context(article, country_code):
        return "TEMU EU/Europe/global platform impact signal"
    if is_tiktok_shop_platform_label(platform_label, task.get("source_platform")) and article_matches_tiktok_shop_broad_context(article, country_code):
        return "TTS/TikTok Shop platform ecosystem or social commerce signal"
    if is_instagram_platform_label(platform_label, task.get("source_platform")) and article_matches_instagram_broad_context(article, country_code):
        return "IG/Meta indirect commerce or creator economy signal"
    return ""


def build_or_block(terms: list[str]) -> str:
    normalized_terms = unique_clean_texts(terms)
    quoted_terms = [f'"{term}"' if " " in term else term for term in normalized_terms]
    if not quoted_terms:
        return ""
    if len(quoted_terms) == 1:
        return quoted_terms[0]
    return f"({' OR '.join(quoted_terms)})"


def build_platform_promo_event_block(source_platform: str | None) -> str | None:
    if not source_platform:
        return None
    terms = [clean_text(term) for term in PLATFORM_PROMO_EVENT_TERMS.get(source_platform, []) if clean_text(term)]
    if not terms:
        return None
    return build_or_block(terms)


def build_promo_search_query(
    display_label: str,
    source_platform: str | None = None,
    keyword_block: str | None = None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    include_market_block: bool = True,
    primary_term_only: bool = False,
) -> str:
    brand_terms = build_promo_brand_terms(display_label, source_platform, country_code)
    if primary_term_only and brand_terms:
        brand_terms = brand_terms[:1]
    quoted_terms = [f'"{term}"' if " " in term else term for term in brand_terms]
    brand_block = " OR ".join(quoted_terms)
    if len(quoted_terms) > 1:
        brand_block = f"({brand_block})"
    default_blocks = promo_search_query_blocks(country_code)
    promo_block = keyword_block or default_blocks[0][1]
    query_parts = [brand_block, promo_block]
    if include_market_block:
        query_parts.append(country_market_search_block(country_code))
    return " ".join(part for part in query_parts if part)


# Builds brand-only queries for search engines
def build_brand_only_search_query(
    display_label: str,
    source_platform: str | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    if is_instagram_platform_label(display_label, source_platform):
        return build_or_block(instagram_commerce_brand_terms(country_code))
    brand_terms = build_promo_brand_terms(display_label, source_platform, country_code)
    return build_or_block(brand_terms) or clean_text(display_label)


def list_survey_dimensions(survey_indicators: list[SurveyIndicator]) -> list[str]:
    ordered: list[str] = []
    for indicator in survey_indicators:
        dimension = clean_text(indicator.dimension)
        if dimension and dimension not in ordered:
            ordered.append(dimension)
    return ordered


def dimension_search_terms(
    dimension: str,
    dimension_keyword_lookup: dict[str, list[str]],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    ordered: list[str] = []
    country_overrides = country_dict_setting(country_code, "dimension_search_term_overrides")
    dimension_overrides = country_overrides.get(dimension, [])
    for term in dimension_overrides if isinstance(dimension_overrides, list) else []:
        normalized = clean_text(term)
        if normalized and normalized not in ordered:
            ordered.append(normalized)
    normalized_dimension = clean_text(dimension)
    if normalized_dimension and normalized_dimension not in ordered:
        ordered.append(normalized_dimension)
    for term in dimension_keyword_lookup.get(dimension, []):
        normalized = clean_text(term)
        if normalized and normalized not in ordered:
            ordered.append(normalized)
    return ordered[:6]


def build_dimension_search_block(
    dimension: str,
    dimension_keyword_lookup: dict[str, list[str]],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    terms = dimension_search_terms(dimension, dimension_keyword_lookup, country_code)
    if not terms:
        return ""
    quoted_terms = [f'"{term}"' if " " in term else term for term in terms]
    if len(quoted_terms) == 1:
        return quoted_terms[0]
    return f"({' OR '.join(quoted_terms)})"


def build_selected_brand_scope_block(
    requested_platforms: list[str] | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    selected_display_platforms, selected_source_platforms, custom_platforms = resolve_requested_platforms(requested_platforms, country_code)
    terms: list[str] = []
    for platform in selected_display_platforms + custom_platforms:
        for term in expanded_platform_search_terms(platform, country_code):
            normalized = clean_text(term)
            if normalized and normalized not in terms:
                terms.append(normalized)
    for source_platform in selected_source_platforms:
        for term in build_promo_brand_terms(display_platform_label(source_platform, country_code), source_platform, country_code):
            normalized = clean_text(term)
            if normalized and normalized not in terms:
                terms.append(normalized)
    quoted_terms = [f'"{term}"' if " " in term else term for term in terms[:8]]
    if not quoted_terms:
        return ""
    if len(quoted_terms) == 1:
        return quoted_terms[0]
    return f"({' OR '.join(quoted_terms)})"


def _concise_instagram_search_qualifiers(country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    norm = normalize_country_code(country_code)
    core = ["Instagram Shop", "creator shop", "social commerce", "Meta commerce", "live shopping"]
    local_first: list[str] = []
    if norm == "italy":
        local_first = ["shopping su Instagram", "acquisti su Instagram"]
    elif norm == "germany":
        local_first = ["Shopping auf Instagram", "Social Commerce Deutschland"]
    elif norm == "france":
        local_first = ["shopping sur Instagram", "commerce social"]
    elif norm in {"es", "mx"}:
        local_first = ["compras en Instagram", "social commerce"]
    elif norm == "br":
        local_first = ["compras no Instagram", "social commerce Brasil"]
    elif norm == "nl":
        local_first = ["winkelen op Instagram", "social commerce"]
    elif norm == "pl":
        local_first = ["zakupy na Instagramie", "social commerce"]
    elif norm == "tr":
        local_first = ["Instagram alışveriş", "sosyal ticaret"]
    elif norm == "kr":
        local_first = ["인스타그램 쇼핑", "소셜 커머스"]
    elif norm == "cn":
        local_first = ["社交电商", "内容电商"]
    elif norm == "id":
        local_first = ["belanja di Instagram", "social commerce"]
    elif norm == "th":
        local_first = ["ช้อปปิ้ง Instagram", "โซเชียลคอมเมิร์ซ"]
    elif norm == "vn":
        local_first = ["mua sắm Instagram", "thương mại xã hội"]
    elif norm == "my":
        local_first = ["Instagram Shopping Malaysia", "social commerce"]
    merged = unique_clean_texts([*local_first, *core])
    if norm == "italy":
        # Keep both Italy local term and "creator shop" within first 5 items
        return unique_clean_texts(["shopping su Instagram", "creator shop", "social commerce", "Meta commerce", "live shopping"])
    return merged[:5]


# Generates related-news queries for search engines
def build_related_news_search_query(
    display_label: str,
    source_platform: str | None,
    dimension: str,
    dimension_keyword_lookup: dict[str, list[str]],
    keyword_block: str | None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    include_market_block: bool = True,
) -> str:
    if is_instagram_platform_label(display_label, source_platform):
        brand_block = build_or_block(instagram_commerce_brand_terms(country_code)[:4])
        query_parts = [brand_block, build_or_block(_concise_instagram_search_qualifiers(country_code))]
    else:
        brand_block = build_brand_only_search_query(display_label, source_platform, country_code)
        query_parts = [brand_block]
    query_parts.append(keyword_block)
    if include_market_block:
        query_parts.append(country_market_search_block(country_code))
    return " ".join(part for part in query_parts if part)


# Builds global recall queries for search
def build_global_recall_search_query(
    display_label: str,
    source_platform: str | None,
    keyword_block: str | None = None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    news_block = keyword_block or "(news OR information OR update OR report OR analysis OR announcement OR ecommerce OR retail OR marketplace)"
    if is_instagram_platform_label(display_label, source_platform):
        brand_block = build_or_block(instagram_commerce_brand_terms(country_code)[:4])
        query_parts = [brand_block, build_or_block(_concise_instagram_search_qualifiers(country_code))]
    else:
        brand_block = build_brand_only_search_query(display_label, source_platform, country_code)
        query_parts = [brand_block]
    query_parts.extend([news_block, country_market_search_block(country_code)])
    return " ".join(part for part in query_parts if part)


def global_recall_query_blocks(country_code: str = DEFAULT_COUNTRY_CODE) -> list[tuple[str, str]]:
    return [
        ("global_news", "(news OR information OR update OR report OR analysis OR announcement OR ecommerce OR retail OR marketplace)"),
        ("global_market_performance", '("market share" OR sales OR revenue OR growth OR decline OR users OR adoption OR penetration OR "consumer behavior" OR "brand performance")'),
        ("global_trust_regulation", '(regulation OR regulator OR investigation OR lawsuit OR compliance OR safety OR privacy OR counterfeit OR "consumer protection" OR "product safety")'),
        ("global_service_experience", '("customer experience" OR "consumer experience" OR complaints OR reviews OR payment OR checkout OR delivery OR shipping OR return OR refund OR logistics)'),
        ("global_platform_seller", '(seller OR sellers OR merchant OR merchants OR marketplace OR policy OR fees OR commission OR app OR feature OR algorithm OR recommendation)'),
        ("global_reports_data", '(report OR reports OR study OR survey OR data OR ranking OR benchmark OR forecast OR "industry trend" OR "consumer behavior")'),
        ("global_strategy_competition", '(partnership OR expansion OR investment OR acquisition OR "new service" OR "market entry" OR "business model" OR competition OR competitor)'),
        ("global_major_shopping_events", '("Prime Day" OR "Black Friday" OR "Cyber Monday" OR "shopping festival" OR "mega sale" OR "member day" OR "coupon campaign" OR "points campaign" OR "holiday sale")'),
        ("global_ai_shopping_discovery", '("AI shopping" OR "shopping assistant" OR "AI search" OR "product discovery" OR personalization OR recommendations OR "recommendation algorithm" OR "retail media" OR "ad tools")'),
        ("global_consumer_complaints", '(complaints OR scam OR fraud OR "consumer warning" OR "customer complaints" OR "unsafe products" OR "illegal products" OR "bad reviews")'),
        ("global_cross_border_costs", '(customs OR tariff OR tax OR "low value parcel" OR "de minimis" OR import OR "cross-border" OR shipping OR delivery OR logistics)'),
        ("global_returns_fees_policy", '(returns OR refunds OR "return policy" OR "refund policy" OR fees OR commission OR "seller fees" OR "shipping fees" OR "delivery fees" OR "marketplace policy")'),
    ]


_EU_MARKET_CODES = frozenset({"germany", "france", "es", "italy", "nl", "pl"})
_COUNTRY_ENGLISH_NAMES = {
    "japan": "Japan", "france": "France", "germany": "Germany", "es": "Spain", "italy": "Italy",
    "gb": "UK", "us": "US", "br": "Brazil", "mx": "Mexico", "nl": "Netherlands", "pl": "Poland",
    "my": "Malaysia", "sg": "Singapore", "vn": "Vietnam", "kr": "Korea", "au": "Australia",
    "tr": "Turkey", "cn": "China", "id": "Indonesia", "th": "Thailand", "ph": "Philippines",
}


def dedicated_google_platform_blocks(
    display_label: str,
    source_platform: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[tuple[str, str]]:
    normalized_label = clean_text(display_label)
    norm_country = normalize_country_code(country_code)
    if norm_country == "italy":
        if normalized_label == "TEMU":
            return [
                ("temu_news", '(news OR ecommerce OR marketplace OR app OR shopping OR retail OR consumatori)'),
                ("temu_italy_market", '("Temu Italia" OR "Temu Italy" OR "Temu in Italia" OR "Temu mercato italiano" OR "Temu consumatori italiani")'),
                ("temu_service", '(payment OR delivery OR shipping OR return OR refund OR "customer service" OR pagamento OR pagamenti OR consegna OR spedizione OR reso OR rimborso OR assistenza)'),
                ("temu_safety", '(safety OR privacy OR data OR investigation OR compliance OR counterfeit OR illegal OR "consumer protection" OR sicurezza OR privacy OR dati OR indagine OR inchiesta OR conformità OR contraffatto OR illegale)'),
                ("temu_seller", '(seller OR merchant OR marketplace OR commission OR policy OR venditore OR venditori OR commercianti OR commissioni OR regole)'),
                ("temu_reviews", '(reviews OR complaints OR trust OR reliability OR recensioni OR reclami OR affidabile OR fiducia OR "è sicuro")'),
                ("temu_trend", '(trend OR report OR market OR adoption OR penetration OR growth OR "market share" OR "consumer behavior" OR tendenza OR rapporto OR mercato OR crescita OR "quota di mercato")'),
            ]
        if normalized_label in {"TTS", "TikTok Shop"} or platform_alias_concept(source_platform or normalized_label) == "tiktok_shop":
            return [
                ("tts_news", '("TikTok Shop" OR "TikTok Shop Italia" OR "TikTok Shop Italy") (news OR ecommerce OR marketplace OR shopping OR retail)'),
                ("tts_social_commerce", '("TikTok Shop" OR TikTok) ("social commerce" OR "live shopping" OR livestream OR creator OR creators OR "creator shop" OR "creator economy" OR "live commerce")'),
                ("tts_service", '("TikTok Shop" OR TikTok) (payment OR delivery OR shipping OR return OR refund OR pagamento OR pagamenti OR consegna OR spedizione OR reso OR rimborso)'),
                ("tts_seller", '("TikTok Shop" OR TikTok) (seller OR merchant OR commission OR policy OR marketplace OR venditore OR venditori OR commercianti OR commissioni OR regole)'),
                ("tts_italy", '("TikTok Shop Italia" OR "TikTok Shop Italy" OR "TikTok shopping Italia" OR "acquisti su TikTok" OR "negozio TikTok")'),
                ("tts_safety", '("TikTok Shop" OR TikTok) (safety OR privacy OR data OR compliance OR "consumer protection" OR sicurezza OR privacy OR dati OR conformità OR "tutela consumatori")'),
                ("tts_trend", '("TikTok Shop" OR TikTok) (trend OR report OR adoption OR penetration OR growth OR "consumer behavior" OR "market share" OR tendenza OR rapporto OR crescita OR consumatori OR "quota di mercato")'),
            ]
        if normalized_label == "IG" or platform_alias_concept(source_platform or normalized_label) == "instagram_shopping":
            return [
                ("ig_business", '("Instagram business" OR "Instagram for Business" OR "Instagram per aziende" OR "Meta business tools" OR "Meta Business Suite" OR "strumenti business Instagram")'),
                ("ig_shopping", '("Instagram Shopping" OR "Instagram Shop" OR "Instagram checkout" OR "shopping su Instagram" OR "acquisti su Instagram" OR "negozi Instagram")'),
                ("ig_social_commerce", '("Instagram social commerce" OR "social commerce Italia" OR "creator economy" OR "creator marketplace" OR "creator economy Italia")'),
                ("ig_reels_shopping", '("reels shopping" OR "shopping nei Reels" OR "shoppable posts" OR "post acquistabili" OR "shopping nei post")'),
                ("ig_meta_tools", '("Meta shopping tools" OR "Meta commerce" OR "Meta ads" OR "Meta per aziende" OR "brand partnership" OR "partnership con brand")'),
                ("ig_creator", '("Instagram creator shop" OR "creator shop" OR "brand partnership" OR "creator economy Italia" OR "strumenti per creator")'),
                ("ig_trend", '("Instagram" OR Meta) ("social commerce" OR trend OR report OR adoption OR "consumer behavior" OR tendenza OR rapporto OR consumatori OR "comportamento dei consumatori")'),
            ]
        return []

    country_en = _COUNTRY_ENGLISH_NAMES.get(norm_country, norm_country.title())
    concept = platform_alias_concept(source_platform or normalized_label)
    if normalized_label.upper() == "TEMU":
        return [
            ("temu_news", f'("Temu {country_en}" OR Temu) (ecommerce OR marketplace OR shopping OR app)'),
            ("temu_service", '(delivery OR shipping OR return OR refund OR customs OR tariff)'),
            ("temu_safety", '(safety OR privacy OR counterfeit OR investigation OR "consumer protection")'),
            ("temu_seller", '(seller OR merchant OR marketplace OR fee OR policy)'),
            ("temu_trend", '(growth OR "market share" OR report OR consumers OR downloads)'),
        ]
    if normalized_label in {"TTS", "TikTok Shop"} or concept == "tiktok_shop":
        return [
            ("tts_news", f'("TikTok Shop {country_en}" OR "TikTok Shop") (ecommerce OR marketplace OR shopping)'),
            ("tts_social_commerce", '("TikTok Shop") ("social commerce" OR "live shopping" OR livestream OR creators)'),
            ("tts_service", '("TikTok Shop") (delivery OR shipping OR payment OR return OR refund)'),
            ("tts_seller", '("TikTok Shop") (seller OR merchant OR commission OR policy OR compliance)'),
            ("tts_trend", '("TikTok Shop") (GMV OR growth OR report OR "consumer behavior" OR "market share")'),
        ]
    if normalized_label == "IG" or concept == "instagram_shopping":
        return [
            ("ig_shopping", f'("Instagram Shopping" OR "Instagram Shop" OR "Instagram checkout") {country_en}'),
            ("ig_social_commerce", '("Instagram social commerce" OR "Instagram creator" OR "Meta commerce")'),
            ("ig_reels_shopping", '("Reels shopping" OR "shoppable posts" OR "Instagram business tools")'),
            ("ig_meta_tools", '(Meta OR Instagram) ("shopping tools" OR "brand partnership" OR "creator marketplace")'),
        ]
    return []


def broad_eu_global_platform_blocks(
    display_label: str,
    source_platform: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[tuple[str, str]]:
    normalized_label = clean_text(display_label)
    norm_country = normalize_country_code(country_code)
    if norm_country == "italy":
        if normalized_label == "TEMU":
            return [
                ("temu_broad_eu_regulation", '(EU OR Europe OR "European Commission" OR "European Union" OR DSA OR "Digital Services Act" OR "Commissione europea" OR "Unione Europea") (regulation OR compliance OR investigation OR "consumer protection" OR "product safety" OR privacy OR data OR customs OR "low value parcel" OR "online marketplace")'),
                ("temu_broad_platform_risk", '(Europe OR European OR EU OR "Unione Europea" OR Europa) (Temu OR TEMU) (counterfeit OR "illegal products" OR safety OR privacy OR "consumer rights" OR dogane OR contraffazione OR sicurezza OR privacy)'),
                ("temu_broad_market_trend", '(Europe OR European OR EU OR Europa) (Temu OR TEMU) (growth OR market OR "market share" OR adoption OR consumers OR ecommerce OR marketplace OR crescita OR mercato OR consumatori)'),
            ]
        if normalized_label == "IG" or platform_alias_concept(source_platform or normalized_label) == "instagram_shopping":
            return [
                ("ig_broad_meta_commerce", '(Meta OR Instagram) ("shopping tools" OR commerce OR ecommerce OR "social commerce" OR checkout OR "business tools" OR "strumenti business" OR "Meta commerce")'),
                ("ig_broad_creator_commerce", '(Meta OR Instagram) ("creator economy" OR "creator marketplace" OR "brand partnership" OR "shoppable posts" OR "reels shopping" OR "shopping nei Reels" OR "post acquistabili")'),
                ("ig_broad_ads_conversion", '(Meta OR Instagram) (ads OR advertising OR merchants OR retailers OR brands OR conversion OR "business suite" OR aziende OR commercianti OR pubblicità) (commerce OR shopping OR ecommerce OR vendita OR vendite)'),
            ]
        if normalized_label in {"TTS", "TikTok Shop"} or platform_alias_concept(source_platform or normalized_label) == "tiktok_shop":
            return [
                ("tts_broad_eu_commerce", '("TikTok Shop" OR TikTok) (EU OR Europe OR European OR Europa) ("social commerce" OR "live shopping" OR marketplace OR ecommerce OR regulation OR compliance OR "consumer protection")'),
                ("tts_broad_creator_commerce", '("TikTok Shop" OR TikTok) ("creator economy" OR creators OR "live commerce" OR "brand partnership" OR sellers OR merchants OR venditori OR commercianti)'),
            ]
        return []

    country_en = _COUNTRY_ENGLISH_NAMES.get(norm_country, norm_country.title())
    is_eu = norm_country in _EU_MARKET_CODES
    concept = platform_alias_concept(source_platform or normalized_label)
    if normalized_label.upper() == "TEMU":
        if is_eu:
            return [
                ("temu_broad_eu_regulation", '(EU OR Europe OR "European Commission" OR DSA OR "Digital Services Act") (regulation OR compliance OR "consumer protection" OR "product safety" OR customs OR "low value parcel")'),
                ("temu_broad_platform_risk", '(Europe OR European OR EU) (Temu OR TEMU) (counterfeit OR "illegal products" OR safety OR privacy OR "consumer rights")'),
                ("temu_broad_market_trend", f'({country_en} OR Europe) (Temu OR TEMU) (growth OR "market share" OR consumers OR ecommerce OR marketplace)'),
            ]
        return [
            ("temu_broad_crossborder_policy", f'{country_en} (Temu OR TEMU) (customs OR tariff OR "de minimis" OR "import duty" OR regulation OR "consumer protection")'),
            ("temu_broad_platform_risk", f'{country_en} (Temu OR TEMU) (counterfeit OR "product safety" OR privacy OR complaint OR refund)'),
            ("temu_broad_market_trend", f'{country_en} (Temu OR TEMU) (growth OR "market share" OR shoppers OR ecommerce OR downloads)'),
        ]
    if normalized_label == "IG" or concept == "instagram_shopping":
        return [
            ("ig_broad_meta_commerce", f'(Meta OR Instagram) ("shopping tools" OR ecommerce OR "social commerce" OR checkout OR "Meta commerce") {country_en}'),
            ("ig_broad_creator_commerce", '(Meta OR Instagram) ("creator economy" OR "creator marketplace" OR "shoppable posts" OR "reels shopping") ecommerce'),
        ]
    if normalized_label in {"TTS", "TikTok Shop"} or concept == "tiktok_shop":
        region_expr = "(EU OR Europe)" if is_eu else country_en
        return [
            ("tts_broad_commerce", f'"TikTok Shop" {region_expr} ("social commerce" OR "live shopping" OR marketplace OR regulation OR "consumer protection")'),
            ("tts_broad_creator_commerce", '"TikTok Shop" ("creator economy" OR creators OR "live commerce" OR sellers OR merchants)'),
        ]
    return []


def broad_short_platform_blocks(
    display_label: str,
    source_platform: str | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[tuple[str, str]]:
    normalized_label = clean_text(display_label)
    norm_country = normalize_country_code(country_code)
    if norm_country == "italy":
        if normalized_label == "TEMU":
            return [
                ("temu_short_european_commission", '"European Commission"'),
                ("temu_short_product_safety", '"product safety"'),
                ("temu_short_consumer_protection", '"consumer protection"'),
                ("temu_short_customs", 'customs'),
                ("temu_short_privacy_data", '(privacy OR data OR GDPR)'),
                ("temu_short_digital_services_act", '("Digital Services Act" OR DSA)'),
                ("temu_short_illegal_products", '("illegal products" OR counterfeit OR contraffazione)'),
                ("temu_short_marketplace_regulation", '("marketplace regulation" OR compliance OR regulation)'),
            ]
        if normalized_label == "IG" or platform_alias_concept(source_platform or normalized_label) == "instagram_shopping":
            return [
                ("ig_short_instagram_shopping", '"Instagram shopping"'),
                ("ig_short_instagram_shopping_italy", '"Instagram shopping Italy"'),
                ("ig_short_instagram_checkout", '"Instagram checkout"'),
                ("ig_short_creator_marketplace", '"Instagram creator marketplace"'),
                ("ig_short_meta_commerce", '"Meta commerce"'),
                ("ig_short_meta_shopping_ads", '"Meta shopping ads"'),
                ("ig_short_instagram_ads_commerce", '"Instagram ads commerce"'),
                ("ig_short_social_commerce_instagram", '"social commerce Instagram"'),
                ("ig_short_shoppable_posts", '"Instagram shoppable posts"'),
                ("ig_short_business_tools", '"Instagram business tools"'),
            ]
        if normalized_label in {"TTS", "TikTok Shop"} or platform_alias_concept(source_platform or normalized_label) == "tiktok_shop":
            return [
                ("tts_short_tiktok_shop_italy", '"TikTok Shop Italy"'),
                ("tts_short_tiktok_shop_europe", '"TikTok Shop Europe"'),
                ("tts_short_tiktok_shop_sellers", '"TikTok Shop sellers"'),
                ("tts_short_tiktok_shop_live_shopping", '"TikTok Shop live shopping"'),
                ("tts_short_tiktok_shop_regulation", '"TikTok Shop regulation"'),
                ("tts_short_tiktok_shop_consumer_protection", '"TikTok Shop consumer protection"'),
            ]
        return []

    country_en = _COUNTRY_ENGLISH_NAMES.get(norm_country, norm_country.title())
    is_eu = norm_country in _EU_MARKET_CODES
    concept = platform_alias_concept(source_platform or normalized_label)
    if normalized_label.upper() == "TEMU":
        items = [
            ("temu_short_product_safety", '"product safety"'),
            ("temu_short_consumer_protection", '"consumer protection"'),
            ("temu_short_customs", 'customs'),
            ("temu_short_illegal_products", '("illegal products" OR counterfeit)'),
            ("temu_short_marketplace_regulation", '("marketplace regulation" OR compliance OR regulation)'),
        ]
        if is_eu:
            items.insert(0, ("temu_short_european_commission", '"European Commission"'))
            items.append(("temu_short_digital_services_act", '("Digital Services Act" OR DSA)'))
        else:
            items.append(("temu_short_local_customs", f'{country_en} (tariff OR customs OR regulation)'))
        return items
    if normalized_label == "IG" or concept == "instagram_shopping":
        return [
            ("ig_short_instagram_shopping", '"Instagram shopping"'),
            ("ig_short_instagram_shopping_market", f'"Instagram shopping {country_en}"'),
            ("ig_short_instagram_checkout", '"Instagram checkout"'),
            ("ig_short_meta_commerce", '"Meta commerce"'),
            ("ig_short_shoppable_posts", '"Instagram shoppable posts"'),
        ]
    if normalized_label in {"TTS", "TikTok Shop"} or concept == "tiktok_shop":
        items = [
            ("tts_short_tiktok_shop_market", f'"TikTok Shop {country_en}"'),
            ("tts_short_tiktok_shop_sellers", '"TikTok Shop sellers"'),
            ("tts_short_tiktok_shop_live_shopping", '"TikTok Shop live shopping"'),
            ("tts_short_tiktok_shop_regulation", '"TikTok Shop regulation"'),
        ]
        if is_eu:
            items.append(("tts_short_tiktok_shop_europe", '"TikTok Shop Europe"'))
        return items
    return []


# Builds Google-specific queries
def build_dedicated_google_search_query(
    display_label: str,
    source_platform: str | None,
    keyword_block: str,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
    include_market_block: bool = True,
) -> str:
    if clean_text(display_label) == "IG" or platform_alias_concept(source_platform or display_label) == "instagram_shopping":
        query_parts = [keyword_block]
        if include_market_block:
            query_parts.append(country_market_search_block(country_code))
        return " ".join(part for part in query_parts if part)
    brand_block = build_brand_only_search_query(display_label, source_platform, country_code)
    query_parts = [brand_block, keyword_block]
    if include_market_block:
        query_parts.append(country_market_search_block(country_code))
    return " ".join(part for part in query_parts if part)


# Generates report-ranking queries
def build_report_search_query(
    requested_platforms: list[str] | None,
    dimension: str,
    dimension_keyword_lookup: dict[str, list[str]],
    keyword_block: str | None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    brand_scope_block = build_selected_brand_scope_block(requested_platforms, country_code)
    query_parts = [brand_scope_block, keyword_block, country_market_search_block(country_code)]
    return " ".join(part for part in query_parts if part)


# Generates topic-recall queries
def build_topic_recall_search_query(
    topic_block: str,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    return " ".join(part for part in [topic_block, country_market_search_block(country_code)] if part)


def topic_recall_query_blocks(
    survey_indicators: list[SurveyIndicator] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = []
    for index, term in enumerate(country_topic_recall_terms(country_code, survey_indicators), start=1):
        normalized = clean_text(term)
        if not normalized:
            continue
        query = f'"{normalized}"' if " " in normalized and not normalized.startswith('"') else normalized
        blocks.append((f"topic_recall_{index}", query))
        if len(blocks) >= TOPIC_RECALL_MAX_BLOCKS:
            break
    return blocks


# Builds compact keyword queries for Google News RSS (no OR / parentheses / quotes).
_GOOGLE_RSS_ANCHOR_SYNONYMS = {
    "united states": {"us", "usa", "u.s.", "u.s.a.", "america", "american", "united", "states"},
    "deutschland": {"deutschland", "deutschlands", "deutsche", "deutschen", "deutscher", "germany", "de"},
}


def _anchor_equivalent_tokens(country_anchor: str) -> set[str]:
    tokens = {token.casefold() for token in clean_text(country_anchor).split()}
    return tokens | _GOOGLE_RSS_ANCHOR_SYNONYMS.get(clean_text(country_anchor).casefold(), set())


def _normalize_query_unit(unit: str) -> str:
    """amazon.com -> amazon, bestbuy.com -> bestbuy; keep inner hyphens/apostrophes."""
    cleaned = re.sub(r"^[^\w]+|[^\w]+$", "", unit)
    cleaned = re.sub(r"\.(?:com|co|net|org|shop|inc|io|de|fr|it|es|nl|co\.uk|co\.jp)$", "", cleaned, flags=re.I)
    return cleaned


_QUERY_PHRASE_LEXICON = {
    "de minimis", "black friday", "cyber monday", "market share", "prime day", "customer experience",
    "product safety", "social commerce", "live shopping", "retail media", "cross border", "supply chain",
    "online retail", "online shopping", "customer service", "return policy", "buyer protection",
    "same-day delivery", "holiday shopping", "holiday spending", "target circle", "best buy", "tiktok shop",
    "instagram shopping", "meta commerce", "live commerce", "creator economy", "import duty",
    "consumer protection", "consumer trends", "shopping behavior", "shopping assistant", "ai shopping",
}


def _merge_lexicon_phrases(words: list[str]) -> list[str]:
    """把词级拆开的已知短语（de minimis / Black Friday）重新合成一个单元。"""
    merged: list[str] = []
    index = 0
    while index < len(words):
        if index + 1 < len(words):
            pair = f"{words[index]} {words[index + 1]}".casefold()
            if pair in _QUERY_PHRASE_LEXICON:
                merged.append(f"{words[index]} {words[index + 1]}")
                index += 2
                continue
        merged.append(words[index])
        index += 1
    return merged


def _clause_query_groups(
    text: str,
    *,
    drop_tokens: set[str],
    min_token_length: int,
) -> list[list[str]]:
    """Split a boolean-ish query into OR-groups of units.

    Parenthesised segments become one group each; quoted phrases inside a group stay
    one unit (\"Black Friday\"). Top-level text is split into single words so a quoted
    topic term such as \"US ecommerce product safety recall\" yields four words.
    Anchor-equivalent words (US / USA when the anchor is \"United States\") and OR/AND
    are dropped so they never consume a slot.
    """
    groups: list[list[str]] = []

    def keep(unit: str) -> bool:
        lowered = unit.casefold()
        if not lowered or lowered in {"or", "and", "not"} or lowered in drop_tokens:
            return False
        # 整个单元只由锚点词构成（"United States" 引号短语）同样不占位
        if drop_tokens and all(word in drop_tokens for word in lowered.split()):
            return False
        normalized = _normalize_query_unit(unit)
        if not normalized or re.fullmatch(r"[^\w]+", normalized):
            return False
        if len(normalized) < min_token_length and not (len(normalized) <= 2 and normalized.isupper()):
            return False
        return True

    for inner, outer in _split_top_level_segments(text):
        if inner is not None:
            group: list[str] = []
            for alternative in re.split(r"\s+OR\s+|\s+AND\s+", inner, flags=re.I):
                quoted = re.findall(r'"([^"]+)"', alternative)
                units = quoted if quoted else alternative.replace("(", " ").replace(")", " ").replace('"', " ").split()
                for unit in units:
                    if keep(unit) and _normalize_query_unit(unit).casefold() not in {u.casefold() for u in group}:
                        group.append(_normalize_query_unit(unit))
            if group:
                groups.append(group)
        else:
            words = [word for word in outer.replace('"', " ").split() if keep(word)]
            for unit in _merge_lexicon_phrases(words):
                groups.append([_normalize_query_unit(unit)])
    return groups


def _split_top_level_segments(text: str) -> list[tuple[str | None, str | None]]:
    """按括号深度把查询拆成顶层片段：(括号组内容, None) 或 (None, 括号外的词)。

    正则 \\(([^()]*)\\) 只能处理一层括号，德国 Otto 查询
    ("otto.de" OR "Otto Group" OR (Otto Onlinehandel) OR …) 的嵌套括号会让外层
    组散成顶层单词，品牌别名重新占回 3 个槽位。
    """
    segments: list[tuple[str | None, str | None]] = []
    buffer: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "(":
            if buffer and "".join(buffer).strip():
                segments.append((None, "".join(buffer)))
            buffer = []
            depth = 1
            start = index + 1
            index += 1
            while index < len(text) and depth:
                if text[index] == "(":
                    depth += 1
                elif text[index] == ")":
                    depth -= 1
                index += 1
            segments.append((text[start:index - 1], None))
            continue
        buffer.append(char)
        index += 1
    if buffer and "".join(buffer).strip():
        segments.append((None, "".join(buffer)))
    return segments


def _compact_query_by_clause(
    text: str,
    *,
    min_token_length: int,
    max_tokens: int,
    country_anchor: str,
) -> str:
    """Allocate query slots clause by clause instead of by word order.

    Word-order truncation let the brand alias group fill every slot, so ranking /
    topic queries lost their dimension clause entirely (2026-12-27 US run: all 8
    Google report_ranking queries collapsed to brand lists). Here the first
    OR-group (the subject / brand list) gets exactly one slot, the remaining
    groups are represented head-first round-robin, and only then are extra units
    appended. Multi-word units count as one slot but the total is trimmed to
    max_tokens + 2 words.
    """
    anchor_tokens = country_anchor.split()
    budget = max(1, max_tokens - len(anchor_tokens)) if anchor_tokens else max_tokens
    groups = _clause_query_groups(
        text,
        drop_tokens=_anchor_equivalent_tokens(country_anchor) if anchor_tokens else set(),
        min_token_length=min_token_length,
    )
    # Collapse alias alternatives of the same subject inside the first group
    # (\"Instagram Shopping\" / \"Instagram Shop\") by shared first word, and drop
    # units already used by an earlier group.
    seen: set[str] = set()
    collapsed: list[list[str]] = []
    for index, group in enumerate(groups):
        first_words: set[str] = set()
        kept: list[str] = []
        for unit in group:
            key = unit.casefold()
            first_word = key.split()[0] if key.split() else key
            if key in seen or (index == 0 and len(group) > 1 and first_word in first_words):
                continue
            seen.add(key)
            first_words.add(first_word)
            kept.append(unit)
        if kept:
            collapsed.append(kept)
    if not collapsed:
        return " ".join(anchor_tokens)
    head_group, rest = collapsed[0], collapsed[1:]
    selected: list[str] = []
    if rest:
        selected.append(head_group[0])
        for group in rest:
            selected.append(group[0])
        for group in rest:
            selected.extend(group[1:])
        selected.extend(head_group[1:])
    else:
        selected = list(head_group)
    anchor_words = {word for unit in anchor_tokens for word in unit.casefold().split()}
    selected = [unit for unit in selected if not (unit.casefold() in {t.casefold() for t in anchor_tokens})]
    selected = [unit for unit in selected if not set(unit.casefold().split()) <= anchor_words]
    selected = selected[:budget]
    deduped: list[str] = []
    for unit in selected:
        if unit.casefold() not in {item.casefold() for item in deduped}:
            deduped.append(unit)
    selected = deduped
    while selected and len(" ".join(selected + anchor_tokens).split()) > max_tokens + 2:
        selected.pop()
    return " ".join(selected + anchor_tokens).strip()


# Builds search-feed URLs for the news engines
def _compact_google_rss_query(
    query: str,
    *,
    min_token_length: int = 3,
    max_tokens: int = 5,
    country_anchor: str = "",
    clause_aware: bool = False,
) -> str:
    """Google News RSS 对引号短语和括号 OR 布尔式返回 0 条（实测 2026-12-24：
    复杂布尔式 128 个任务全部空手）；压缩成纯关键词串再请求。

    clause_aware=True 按子句分配槽位（美国）：首组只占 1 位、锚点同义词（US/USA）
    不占位；False 保持德国/其他国家的原有按词序截断行为。"""
    text = re.sub(r'"([^"]+)"', r' \1 ', query)
    text = text.replace('(', ' ').replace(')', ' ')
    text = re.sub(r'\b(?:OR|AND)\b', ' ', text, flags=re.I)
    if clause_aware:
        return _compact_query_by_clause(
            query,
            min_token_length=min_token_length,
            max_tokens=max_tokens,
            country_anchor=country_anchor,
        )
    # 短但全大写的词是有信息量的缩写（Gen Z 的 Z、AI、US），不能按长度一刀切丢掉：
    # 2026-12-27 回归抓到 "Gen Z" 被压成 "Gen"，查询语义直接变质。
    tokens = [
        t for t in re.split(r'\s+', text)
        if (len(t) >= min_token_length or (len(t) <= 2 and t.isupper() and any(c.isalpha() for c in t)))
        and not re.fullmatch(r'[^\w]+', t)
    ]
    seen: set[str] = set()
    out: list[str] = []
    anchor_tokens = country_anchor.split()
    prefix_limit = max(1, max_tokens - len(anchor_tokens)) if anchor_tokens else max_tokens
    for token in tokens:
        if token.lower() not in seen:
            seen.add(token.lower())
            out.append(token)
            if len(out) >= prefix_limit:
                break
    combined = out + anchor_tokens if anchor_tokens else out[:max_tokens]
    deduped: list[str] = []
    seen_combined: set[str] = set()
    for token in combined:
        lowered = token.casefold()
        if lowered in seen_combined:
            continue
        seen_combined.add(lowered)
        deduped.append(token)
    return ' '.join(deduped)


def _merge_tasks_sharing_compacted_query(tasks: list[dict[str, Any]], country_code: str) -> list[dict[str, Any]]:
    """同一引擎最终 feed URL 相同的任务只保留一个，并把被合并任务的标签留痕。

    跨任务类型撞车时保留准入更宽的类型（topic_recall 不做 report 过滤），文章不会
    因为换成更严的类型而被丢掉。
    """
    merged_tasks: list[dict[str, Any]] = []
    kept_by_url: dict[str, dict[str, Any]] = {}
    precedence = {"topic_recall": 0, "related_news": 1, "report_ranking": 2}
    for task in tasks:
        engine = clean_text(task.get("engine"))
        if engine not in {"google", "bing"}:
            merged_tasks.append(task)
            continue
        url_key = build_promo_search_feed_url(engine, str(task.get("query") or ""), country_code)
        kept = kept_by_url.get(url_key)
        if kept is None:
            kept_by_url[url_key] = task
            merged_tasks.append(task)
            continue
        if precedence.get(str(task.get("task_type") or ""), 9) < precedence.get(str(kept.get("task_type") or ""), 9):
            # 新任务准入更宽：由它顶替原任务，原任务的标签一并带到新任务上。
            merged_tasks[merged_tasks.index(kept)] = task
            kept_by_url[url_key] = task
            task, kept = kept, task
        merged = [clean_text(item) for item in kept.get("merged_query_labels") or []]
        for label in (task.get("query_label"), kept.get("query_label")):
            if clean_text(label) and clean_text(label) not in merged:
                merged.append(clean_text(label))
        kept["merged_query_labels"] = merged
        for field in ("focus_dimension", "platform_label"):
            if not clean_text(kept.get(field)) and clean_text(task.get(field)):
                kept[field] = clean_text(task.get(field))
        for field in ("match_platform_labels", "match_source_platforms"):
            combined = [clean_text(item) for item in (kept.get(field) or []) + (task.get(field) or [])]
            kept[field] = list(dict.fromkeys(item for item in combined if item))
    return merged_tasks


def build_promo_search_feed_url(engine: str, query: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    country_config = get_country_config(country_code)
    if engine == "google_topic":
        # Google News 主题头条 feed（宽网召回：query 是主题代码 BUSINESS/TECHNOLOGY，
        # 不是搜索词，不走查询压缩）。2026-12-25 补样：德国语料去重后仅 ~116 条，
        # 主题头条是全国家通用的增量源（URL 完全由国家配置驱动）。
        topic_code = clean_text(query) or "BUSINESS"
        return (
            f"https://news.google.com/rss/headlines/section/topic/{topic_code}"
            f"?hl={country_config['google_news_hl']}"
            f"&gl={country_config['google_news_gl']}"
            f"&ceid={country_config['google_news_ceid']}"
        )
    normalized_country = str(country_code).strip().lower()
    if engine == "google" and normalized_country in ('germany', 'de', 'us', 'usa'):
        # 德国/美国：Google News RSS 的复杂布尔式容易返回 0 条，改用纯关键词。
        # 两国都按子句分配槽位（锚点同义词与 market_search_block 不占位）；
        # 美国保留 Gen Z 等双字符词，德国维持三字符下限。
        # 2026-12-27 德国实测：旧版按词序截断把 ranking 查询压成纯品牌列表，
        # “Black Friday” 只剩 Black，otto.de/OTTO Market 被拆成碎片——与美国同病。
        is_us = normalized_country in ('us', 'usa')
        is_germany = normalized_country in ('germany', 'de')
        compact_input = query
        if is_us or is_germany:
            # market_search_block（(Deutschland OR Deutschlands OR …) / ("United States" OR …)）：
            # 国家锚点已由 country_anchor 追加，整块去掉，避免占槽位。
            market_block = survey_filter_utils.country_market_search_block("us" if is_us else "germany")
            if market_block:
                compact_input = compact_input.replace(market_block, " ")
        query = _compact_google_rss_query(
            compact_input,
            min_token_length=2 if is_us else 3,
            # 德国语料比英语小一个量级：6 词 AND 的零 feed 率 65%（2026-12-27 15:18 德国重跑，
            # TEMU Produktsicherheit 0/10、Zalando Regulierung 0/2），5 词分别 7/25、1/9——
            # 德国维持旧版的 5 词预算（锚点占 1），美国保持 6 词。
            max_tokens=6 if is_us else 5,
            country_anchor="United States" if is_us else ("Deutschland" if is_germany else ""),
            clause_aware=is_us or is_germany,
        ) or query
    encoded_query = urllib.parse.quote(query, safe="")
    if engine == "google":
        return (
            f"https://news.google.com/rss/search?q={encoded_query}"
            f"&hl={country_config['google_news_hl']}"
            f"&gl={country_config['google_news_gl']}"
            f"&ceid={country_config['google_news_ceid']}"
        )
    return f"https://www.bing.com/news/search?q={encoded_query}&format=rss&mkt={country_config['bing_news_market']}&count=50"


# Builds search-engine result URLs
def build_promo_search_page_url(engine: str, query: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    country_config = get_country_config(country_code)
    encoded_query = urllib.parse.quote(query, safe="")
    if engine == "google":
        return (
            f"https://news.google.com/search?q={encoded_query}"
            f"&hl={country_config['google_news_hl']}"
            f"&gl={country_config['google_news_gl']}"
            f"&ceid={country_config['google_news_ceid']}"
        )
    return f"https://www.bing.com/news/search?q={encoded_query}&mkt={country_config['bing_news_market']}"


def article_matches_requested_brand(
    article: dict[str, Any],
    display_label: str,
    source_platform: str | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> bool:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    )
    if not combined_text:
        return False
    if source_platform:
        matched = find_matched_platforms(combined_text, [source_platform], country_code)
        return display_label in matched
    return any(alias_matches(combined_text, alias) for alias in expanded_platform_search_terms(display_label, country_code))


def article_matches_instagram_commerce_context(
    article: dict[str, Any],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> bool:
    return instagram_commerce_context_strength(article, country_code) in {"strong", "weak"}


def instagram_commerce_context_strength(
    article: dict[str, Any],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> str:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    )
    if not combined_text:
        return ""
    if any(alias_matches(combined_text, term) for term in instagram_strong_commerce_terms(country_code)):
        return "strong"
    if any(alias_matches(combined_text, term) for term in instagram_weak_commerce_terms(country_code)):
        return "weak"
    return ""


def instagram_non_commerce_skip_reason(article: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    ).lower()
    if not combined_text:
        return "instagram_commerce_context_missing"
    entertainment_terms = [
        "celebrity", "singer", "actor", "actress", "concert", "music", "movie", "film",
        "reality", "tv show", "serie tv", "musica", "concerto", "attore", "attrice",
        "cantante", "vip", "influencer gossip", "gossip",
    ]
    account_terms = [
        "post", "posts", "photo", "photos", "story", "stories", "account", "profile",
        "followers", "like", "likes", "comment", "comments", "reel", "reels",
        "foto", "storie", "profilo", "follower", "seguaci", "commenti",
    ]
    if any(term in combined_text for term in entertainment_terms):
        return "instagram_entertainment_noise"
    if any(term in combined_text for term in account_terms) and not any(
        alias_matches(combined_text, term)
        for term in unique_clean_texts(instagram_strong_commerce_terms(country_code) + instagram_weak_commerce_terms(country_code))
    ):
        return "instagram_account_or_influencer_noise"
    return "instagram_commerce_context_missing"


def matched_platform_labels_for_task(
    article: dict[str, Any],
    task: dict[str, Any],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    )
    if not combined_text:
        return []

    matched_labels: list[str] = []
    source_platforms = [clean_text(item) for item in task.get("match_source_platforms") or [] if clean_text(item)]
    if source_platforms:
        for source_platform in source_platforms:
            display_label = display_platform_label(source_platform, country_code)
            matched = find_matched_platforms(combined_text, [source_platform], country_code)
            if display_label in matched and display_label not in matched_labels:
                matched_labels.append(display_label)

    for label in [clean_text(item) for item in task.get("match_platform_labels") or [] if clean_text(item)]:
        aliases = expanded_platform_search_terms(label, country_code)
        if any(alias_matches(combined_text, alias) for alias in aliases) and label not in matched_labels:
            matched_labels.append(label)

    platform_label = clean_text(task.get("platform_label"))
    if (
        is_instagram_platform_label(platform_label, task.get("source_platform"))
        and article_matches_instagram_broad_context(article, country_code)
        and platform_label
        and platform_label not in matched_labels
    ):
        matched_labels.append(platform_label)

    return matched_labels


def article_looks_like_promo(article: dict[str, Any]) -> bool:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    ).lower()
    if not combined_text:
        return False
    return any(alias_matches(combined_text, term.lower()) for term in PROMO_SIGNAL_TERMS)


def article_looks_like_report(article: dict[str, Any]) -> bool:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    ).lower()
    if not combined_text:
        return False
    return any(alias_matches(combined_text, term.lower()) for term in REPORT_SIGNAL_TERMS)


JAPAN_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("core_ec", "(Amazon OR アマゾン) (EC OR 通販 OR ニュース OR 事業 OR サービス)", "Amazon EC"),
        ("market_regulation", "(Amazon OR アマゾン) (売上 OR 業績 OR 独禁法 OR 規制 OR 安全 OR 出品 OR 手数料)", "Amazon 売上"),
        ("campaign_event", "(Amazon OR アマゾン) (セール OR キャンペーン OR ポイント OR プライムデー OR ブラックフライデー)", "Amazon セール"),
        ("logistics_delivery", "(Amazon OR アマゾン) (配送 OR 物流 OR 配達 OR ヤマト OR 置き配 OR 再配達)", "Amazon 配送 物流"),
        ("app_prime", "(Amazon OR アマゾン) (アプリ OR プライム OR レビュー OR 規約 OR 利用者 OR AI)", "Amazon プライム アプリ"),
        ("seller_fba", "(Amazon OR アマゾン) (出品 OR セラー OR 出店 OR 手数料 OR アカウント OR FBA)", "Amazon セラー 出品"),
        ("coupon_ranking", "(Amazon OR アマゾン) (セール OR 特価 OR クーポン OR 割引 OR 新商品 OR ランキング)", "Amazon クーポン 割引"),
    ],
    "Rakuten Ichiba": [
        ("core_ec", "(楽天市場 OR 楽天グループ OR 楽天) (EC OR 通販 OR 流通総額 OR 事業 OR サービス) -プロ野球 -ドラフト -イーグルス -甲斐", "楽天市場 通販"),
        ("market_regulation", "(楽天 OR 楽天市場 OR Rakuten) (売上 OR 業績 OR 規約 OR 独禁法 OR モバイル OR 決済)", "楽天 売上"),
        ("campaign_event", "(楽天 OR 楽天市場 OR Rakuten) (セール OR スーパーセール OR お買い物マラソン OR ポイント)", "楽天 スーパーセール"),
        ("logistics_shop", "(楽天 OR 楽天市場 OR Rakuten) (出店 OR 出品 OR 店舗 OR ショップ OR 物流 OR 配送)", "楽天市場 出店 店舗"),
        ("pay_service", "(楽天 OR 楽天市場 OR Rakuten) (楽天ペイ OR 楽天カード OR アプリ OR 会員 OR クーポン)", "楽天ペイ ポイント"),
        ("point_marathon", "(楽天 OR 楽天市場 OR Rakuten) (ポイント還元 OR SPU OR クーポン OR キャンペーン OR 特典)", "楽天 ポイント還元 クーポン"),
        ("ranking_seller", "(楽天 OR 楽天市場 OR Rakuten) (出店者 OR ショップ OR ランキング OR 売れ筋 OR レビュー)", "楽天市場 出店 ランキング"),
    ],
    "TikTok Shop": [
        ("core_ec", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (EC OR ショッピング OR コマース OR 出品)', "TikTok Shop EC"),
        ("market_regulation", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (ライブコマース OR 通販 OR クリエイター OR 決済)', "TikTok ライブコマース"),
        ("campaign_event", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (規制 OR 安全 OR 規約 OR サービス OR 配送)', "TikTok ショッピング"),
        ("trend_creator", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (インフルエンサー OR アパレル OR コスメ OR ヒット商品)', "TikTok クリエイター コスメ"),
        ("expansion", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (日本 OR 参入 OR ローンチ OR 出店 OR 手数料)', "TikTok Shop 日本 出店"),
        ("sales_order", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (EC OR 通販 OR 買い物 OR 販売 OR 注文)', "TikTok 買い物 販売"),
        ("brand_trend", '("TikTok Shop" OR "TikTokショップ" OR TikTok) (売上 OR ブランド OR コスメ OR ファッション OR トレンド)', "TikTok ブランド トレンド"),
    ],
    "Qoo10": [
        ("core_ec", '(Qoo10 OR キューテン OR "eBay Japan") (EC OR 通販 OR 出品 OR 配送)', "Qoo10 通販"),
        ("market_regulation", '(Qoo10 OR キューテン OR "eBay Japan") (メガ割 OR セール OR コスメ OR ファッション)', "Qoo10 メガ割"),
        ("campaign_event", '(Qoo10 OR キューテン OR "eBay Japan") (売上 OR 規約 OR 決済 OR サービス OR 安全)', "Qoo10 コスメ"),
        ("beauty_trend", '(Qoo10 OR キューテン OR "eBay Japan") (韓国コスメ OR スキンケア OR メイク OR ランキング)', "Qoo10 韓国コスメ"),
        ("live_event", '(Qoo10 OR キューテン OR "eBay Japan") (メガポ OR クーポン OR キャンペーン OR アプリ)', "Qoo10 クーポン セール"),
        ("point_discount", '(Qoo10 OR キューテン OR "eBay Japan") (メガ割 OR ポイント OR クーポン OR 特価 OR 割引)', "Qoo10 ポイント 特価"),
        ("skincare_rank", '(Qoo10 OR キューテン OR "eBay Japan") (韓国コスメ OR ファッション OR スキンケア OR レビュー OR ランキング)', "Qoo10 スキンケア ランキング"),
    ],
    "TEMU": [
        ("core_ec", "(Temu OR テム OR ティームー) (EC OR 通販 OR アプリ OR セール OR 激安)", "Temu 通販"),
        ("market_regulation", "(Temu OR テム OR ティームー) (規制 OR 関税 OR 安全 OR 独禁法 OR 調査)", "Temu 規制 安全"),
        ("campaign_event", "(Temu OR テム OR ティームー) (配送 OR 返品 OR 手数料 OR 出品 OR 評判)", "Temu アプリ"),
        ("local_merchant", "(Temu OR テム OR ティームー) (日本 OR 出店 OR セラー OR 現地出品 OR 物流)", "Temu 日本 出店"),
        ("user_trend", "(Temu OR テム OR ティームー) (人気 OR ランキング OR 口コミ OR 広告 OR クーポン)", "Temu 人気 広告"),
        ("japan_order", "(Temu OR テム OR ティームー) (日本 OR アプリ OR 注文 OR 配送 OR 評判 OR 安全)", "Temu 日本 注文"),
        ("discount_campaign", "(Temu OR テム OR ティームー) (セール OR 割引 OR クーポン OR 激安 OR 価格 OR キャンペーン)", "Temu 割引 クーポン"),
    ],
    "SHEIN": [
        ("core_ec", "(SHEIN OR シーイン) (EC OR 通販 OR ファッション OR アプリ OR セール)", "SHEIN ファッション"),
        ("market_regulation", "(SHEIN OR シーイン) (IPO OR 上場 OR 著作権 OR 規制 OR 関税 OR 調査)", "SHEIN 規制"),
        ("campaign_event", "(SHEIN OR シーイン) (店舗 OR ポップアップ OR 配送 OR 返品 OR 安全)", "SHEIN 店舗"),
        ("cosme_lifestyle", "(SHEIN OR シーイン) (SHEGLAM OR コスメ OR 雑貨 OR トレンド OR クーポン)", "SHEIN コスメ 雑貨"),
        ("business_model", "(SHEIN OR シーイン) (サプライチェーン OR 売上 OR 成長 OR 日本 OR コラボ)", "SHEIN サプライチェーン"),
        ("japan_store", "(SHEIN OR シーイン) (日本 OR 店舗 OR ポップアップ OR 原宿 OR 心斎橋 OR アプリ)", "SHEIN 日本 店舗"),
        ("new_coupon", "(SHEIN OR シーイン) (セール OR クーポン OR 割引 OR 新作 OR コスメ OR ファッション)", "SHEIN クーポン 新作"),
    ],
    "Mercari": [
        ("core_ec", "(メルカリ OR Mercari) (フリマ OR 配送 OR 手数料 OR 規約 OR 不正)", "メルカリ フリマ 配送"),
        ("service_policy", "(メルカリ OR Mercari) (メルペイ OR あんしん鑑定 OR 返品 OR トラブル OR 補償)", "メルカリ 返品 補償"),
        ("market_growth", "(メルカリ OR Mercari) (決算 OR 売上 OR 流通総額 OR 越境EC OR キャンペーン)", "メルカリ 決算 流通総額"),
    ],
    "Yahoo!ショッピング": [
        ("core_ec", '("Yahoo!ショッピング" OR ヤフーショッピング OR LINEヤフー) (通販 OR ポイント OR キャンペーン OR 配送)', "Yahooショッピング ポイント キャンペーン"),
        ("policy_seller", '("Yahoo!ショッピング" OR ヤフーショッピング OR LINEヤフー) (手数料 OR 出店 OR LYPプレミアム OR 売上)', "Yahooショッピング 手数料 LYPプレミアム"),
    ],
    "PayPayフリマ": [
        ("core_ec", '("Yahoo!フリマ" OR PayPayフリマ) (フリマ OR 手数料 OR 配送 OR キャンペーン OR 補償)', "Yahooフリマ PayPayフリマ キャンペーン"),
    ],
    "au PAY マーケット": [
        ("core_ec", '("au PAY マーケット" OR "au PAYマーケット") (Ponta OR クーポン OR セール OR 通販 OR 配送)', "au PAY マーケット クーポン セール"),
    ],
}

JAPAN_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_ec_share", '(Amazon OR 楽天 OR "TikTok Shop" OR Qoo10 OR Temu OR SHEIN) (EC OR ネット通販 OR シェア OR ランキング OR 調査)', "EC シェア ランキング"),
    ("ranking_market_nps", '(Amazon OR 楽天 OR "TikTok Shop" OR Qoo10 OR Temu OR SHEIN) (市場規模 OR 流通総額 OR 消費者 OR 満足度 OR NPS)', "EC 市場規模 調査"),
    ("ranking_ec_app", '(Amazon OR 楽天 OR "TikTok Shop" OR Qoo10 OR Temu OR SHEIN) (アプリ OR ダウンロード OR MAU OR 利用者数 OR 調査)', "EC アプリ 利用者数 調査"),
    ("ranking_cross_border", '(Amazon OR 楽天 OR "TikTok Shop" OR Qoo10 OR Temu OR SHEIN) (越境EC OR 中国EC OR 輸入 OR 関税 OR トレンド)', "越境EC アプリ トレンド"),
    ("ranking_consumer_trends", '(Amazon OR 楽天 OR "TikTok Shop" OR Qoo10 OR Temu OR SHEIN) (利用動向 OR 意識調査 OR 購買行動 OR 顧客満足度 OR 比較)', "EC 利用動向 意識調査 比較"),
    ("ranking_market_growth", '(Amazon OR 楽天 OR "TikTok Shop" OR Qoo10 OR Temu OR SHEIN) (売上ランキング OR 流通額 OR 成長率 OR シェア推移 OR 市場分析)', "EC 売上ランキング シェア推移"),
    ("ranking_thinktank_ec", '(EC OR 通販 OR アマゾン OR 楽天 OR リテールメディア OR 越境EC OR 物流) (site:ryutsuu.biz OR site:netshop.impress.co.jp OR site:advertimes.com OR site:diamond-rm.net OR site:xtrend.nikkei.com OR site:logi-today.com)', "EC 通販 流通 調査"),
]

GERMANY_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("promo_deals", '(Amazon OR "Amazon.de") (Rabatt OR Angebote OR "Black Friday" OR Prime OR Aktion OR Schnäppchen)', "Amazon Deutschland Angebote Rabatt Prime"),
        ("logistics_returns", '(Amazon OR "Amazon.de") (Lieferung OR Versand OR Logistik OR Paket OR Retoure OR Zustellung)', "Amazon Deutschland Lieferung Logistik Versand"),
        ("regulation_compliance", '(Amazon OR "Amazon.de") (Kartellamt OR Regulierung OR EU OR Verbraucherschutz OR Gebühren OR Rechnungskauf)', "Amazon Deutschland Regulierung Gebühren Verbraucherschutz"),
        ("seller_ecosystem", '(Amazon OR "Amazon.de") (Marktplatz OR Händler OR Verkäufer OR FBA OR Onlinehandel)', "Amazon Marktplatz Händler Onlinehandel"),
        ("market_earnings", '(Amazon OR "Amazon.de") (Umsatz OR Quartalszahlen OR Wachstum OR E-Commerce OR Deutschland)', "Amazon Umsatz E-Commerce Deutschland"),
        ("customer_service", '(Amazon OR "Amazon.de") (Kunden OR KI OR Shopping OR Rückgabe OR Abo OR Prime)', "Amazon Shopping Kunden Deutschland"),
    ],
    "Otto": [
        ("core_ecommerce", '("otto.de" OR "Otto Group" OR "OTTO Market" OR (Otto Onlinehandel) OR (Otto Versandhandel))', "Otto Onlinehandel E-Commerce Deutschland"),
        ("promo_deals", '("otto.de" OR "OTTO" OR "Otto Group") (Rabatt OR Aktion OR "Black Friday" OR Shopping OR Sortiment OR App)', "Otto.de Online-Shop Aktion Rabatt"),
        ("logistics_returns", '("otto.de" OR "Otto Group") (Hermes OR Logistik OR Lieferung OR Retoure OR Versand OR Paket)', "Otto Group Logistik Lieferung Retoure"),
        ("seller_marketplace", '("otto.de" OR "OTTO Market" OR "Otto Group") (Marktplatz OR Händler OR Gebühren OR Partner OR Plattform)', "Otto Marktplatz Händler Plattform"),
        ("market_earnings", '("Otto Group" OR "otto.de") (Umsatz OR Geschäftsjahr OR E-Commerce OR Online-Umsatz OR Bilanz)', "Otto Group Umsatz E-Commerce"),
        ("regulation_tech", '("Otto Group" OR "otto.de") (KI OR Nachhaltigkeit OR Verbraucherschutz OR EU OR Zoll)', "Otto.de KI Onlinehandel Zoll"),
    ],
    "Zalando": [
        ("promo_fashion", '(Zalando OR "zalando.de") (Mode OR Rabatt OR Aktion OR Lounge OR Plus OR Trend)', "Zalando Mode Onlinehandel Deutschland"),
        ("logistics_returns", '(Zalando OR "zalando.de") (Logistik OR Retoure OR Rücksendung OR Versand OR Lieferung OR Zeos)', "Zalando Logistik Retoure Versand"),
        ("consumer_returns_service", '(Zalando OR "zalando.de") (Retoure OR "kostenlose Rücksendung" OR Lieferzeit OR Lieferverzögerung OR Beschwerde OR Kundenservice OR "Zalando Plus" OR Mitgliedschaft)', "Zalando Retoure Lieferung Kundenservice Plus"),
        ("regulation_compliance", '(Zalando OR "zalando.de") (EU OR DSA OR Regulierung OR Verbraucherschutz OR Nachhaltigkeit)', "Zalando EU Regulierung Verbraucherschutz"),
        ("seller_partner", '(Zalando OR "zalando.de") (Partnerprogramm OR Marken OR Händler OR Plattform OR B2B)', "Zalando Partner Händler Plattform"),
        ("market_earnings", '(Zalando OR "zalando.de") (Umsatz OR Quartalszahlen OR Gewinn OR Wachstum OR "About You")', "Zalando Umsatz Quartalszahlen About You"),
        ("tech_shopping", '(Zalando OR "zalando.de") (KI OR Assistent OR App OR Kunden OR E-Commerce)', "Zalando App KI Shopping"),
    ],
    "eBay": [
        ("promo_deals", '(eBay OR "eBay.de") (Rabatt OR Gutschein OR Aktion OR Punkte OR "Re-Commerce" OR Gebraucht)', "eBay Deutschland Gutschein Aktion Rabatt"),
        ("logistics_returns", '(eBay OR "eBay.de") (Versand OR Lieferung OR Retoure OR Käuferschutz OR Abholung)', "eBay Deutschland Versand Käuferschutz"),
        ("seller_ecosystem", '(eBay OR "eBay.de") (Händler OR Verkäufer OR Gebühren OR Privatverkauf OR Marktplatz)', "eBay Deutschland Händler Verkäufer Marktplatz"),
        ("regulation_compliance", '(eBay OR "eBay.de") (Steuern OR Regulierung OR Verbraucherschutz OR EU OR Produktsicherheit)', "eBay Deutschland Verbraucherschutz Regulierung"),
        ("market_earnings", '(eBay OR "eBay.de") (Umsatz OR Quartalszahlen OR Wachstum OR Onlinehandel OR E-Commerce)', "eBay Umsatz Onlinehandel Deutschland"),
        ("categories_tech", '(eBay OR "eBay.de") (KI OR Autoteile OR Elektronik OR Refurbished OR Shopping)', "eBay.de Elektronik Handel KI"),
    ],
    "MediaMarkt / Saturn": [
        ("promo_deals", '(MediaMarkt OR "Media Markt" OR MediaMarktSaturn) (Angebote OR Aktion OR Rabatt OR "Black Friday" OR Prospekt OR Schnäppchen)', "MediaMarkt Saturn Angebote Aktion Rabatt"),
        ("logistics_omnichannel", '(MediaMarkt OR "Media Markt" OR MediaMarktSaturn) (Lieferung OR Abholung OR Uber OR Sofortlieferung OR Online-Shop OR Filiale)', "MediaMarkt Saturn Online-Shop Lieferung Filiale"),
        ("marketplace_seller", '(MediaMarkt OR MediaMarktSaturn OR Ceconomy) (Marktplatz OR Händler OR "Retail Media" OR Plattform OR Sortiment)', "MediaMarkt Marktplatz Retail Media"),
        ("market_earnings", '(MediaMarkt OR MediaMarktSaturn OR Ceconomy) (Umsatz OR Quartalszahlen OR Gewinn OR "JD.com" OR Übernahme OR Bilanz)', "Ceconomy MediaMarkt Saturn Umsatz"),
        ("service_returns", '(MediaMarkt OR "Media Markt" OR MediaMarktSaturn) (Service OR Reparatur OR Garantie OR Retoure OR Verbraucherschutz)', "MediaMarkt Saturn Service Kunden Verbraucherschutz"),
        ("electronics_retail", '((Saturn Elektronik) OR (Saturn Markt) OR MediaMarktSaturn) (Handel OR Technik OR Onlinehandel OR Deutschland)', "Saturn MediaMarkt Elektronik Onlinehandel"),
    ],
    "TEMU": [
        ("promo_shopping", '(Temu OR TEMU) (Onlinehandel OR App OR Rabatt OR Billig OR Shopping OR Deutschland)', "Temu Onlinehandel Shopping Deutschland"),
        ("regulation_dsa", '(Temu OR TEMU) (EU OR Verfahren OR Strafzahlung OR DSA OR Verbraucherschutz OR Abmahnung)', "Temu EU Regulierung Verbraucherschutz"),
        ("customs_tax", '(Temu OR TEMU) (Zoll OR Einfuhrumsatzsteuer OR Paketgebühr OR Bearbeitungsgebühr OR Import)', "Temu Zoll Paket Gebühr EU"),
        ("logistics_returns", '(Temu OR TEMU) (Lieferung OR Versand OR Paket OR Lager OR Retoure OR DHL)', "Temu Lieferung Versand Paket Deutschland"),
        ("seller_marketplace", '(Temu OR TEMU) (Händler OR Marktplatz OR Verkäufer OR Europa OR Wettbewerb)', "Temu Händler Marktplatz Deutschland"),
        ("product_safety", '(Temu OR TEMU) (Produktsicherheit OR Test OR Qualität OR "Stiftung Warentest" OR Warnung)', "Temu Produktsicherheit Test Qualität"),
    ],
    "SHEIN": [
        ("promo_fashion", '(Shein OR SHEIN) (Mode OR "Fast Fashion" OR Pop-up OR Rabatt OR App OR Deutschland)', "Shein Mode Fast Fashion Deutschland"),
        ("regulation_customs", '(Shein OR SHEIN) (EU OR Zoll OR Regulierung OR Verbraucherschutz OR DSA OR Strafe)', "Shein EU Zoll Regulierung Verbraucherschutz"),
        ("market_ipo", '(Shein OR SHEIN) (Umsatz OR Börsengang OR Wachstum OR Wettbewerb OR Zalando OR Onlinehandel)', "Shein Umsatz Onlinehandel Europa"),
        ("logistics_returns", '(Shein OR SHEIN) (Lieferung OR Versand OR Retoure OR Lager OR Paket)', "Shein Lieferung Retoure Paket"),
        ("seller_marketplace", '(Shein OR SHEIN) (Marktplatz OR Händler OR Marken OR Plattform OR Europa)', "Shein Marktplatz Händler Europa"),
        ("sustainability_safety", '(Shein OR SHEIN) (Nachhaltigkeit OR Produktsicherheit OR Textil OR Kritik OR Test)', "Shein Produktsicherheit Nachhaltigkeit"),
    ],
    "TikTok Shop": [
        ("core_shop", '("TikTok Shop" OR (TikTok Shopping) OR (TikTok E-Commerce)) (Deutschland OR Start OR Onlinehandel OR Händler)', "TikTok Shop Deutschland Onlinehandel"),
        ("social_live", '("TikTok Shop" OR (TikTok Live Shopping)) (Creator OR Marken OR Verkauf OR Trend OR Rabatt)', "TikTok Shop Creator Marken Verkauf"),
        ("logistics_seller", '("TikTok Shop") (Logistik OR Fulfillment OR Versand OR Verkäufer OR Gebühren OR Retoure)', "TikTok Shop Logistik Händler Versand"),
        ("consumer_protection", '("TikTok Shop" OR TikTok) (Warnung OR Betrug OR Abzocke OR Verbraucherschutz OR Kundenservice OR Retoure OR Lieferung OR Kunden)', "TikTok Shop Deutschland Warnung Kunden"),
        ("regulation_eu", '("TikTok Shop" OR TikTok) (EU OR DSA OR Verbraucherschutz OR Handel OR Produktsicherheit)', "TikTok Shop EU Verbraucherschutz Handel"),
    ],
    "INS-DTC": [
        ("social_commerce", '(Instagram) ("Social Commerce" OR Shopping OR Online-Shop OR "Direct-to-Consumer" OR DTC OR Checkout)', "Instagram Social Commerce Shopping Onlinehandel"),
        ("brand_retail", '(Instagram) (E-Commerce OR Marken OR Werbeanzeigen OR Creator OR Handel) (Deutschland OR Onlinehandel)', "Instagram E-Commerce Marken Onlinehandel Deutschland"),
        ("commerce_experience", '(Instagram) (Bestellung OR Retoure OR Kundenservice OR Warnung OR Betrug OR Abo OR Lieferung)', "Instagram Bestellung Retoure Kundenservice"),
    ],
}
GERMANY_FOCUSED_PLATFORM_QUERIES["Temu"] = GERMANY_FOCUSED_PLATFORM_QUERIES["TEMU"]
GERMANY_FOCUSED_PLATFORM_QUERIES["Shein"] = GERMANY_FOCUSED_PLATFORM_QUERIES["SHEIN"]
GERMANY_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = GERMANY_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
GERMANY_FOCUSED_PLATFORM_QUERIES["Instagram"] = GERMANY_FOCUSED_PLATFORM_QUERIES["INS-DTC"]



# ==============================================================================
# Multinational Focused Platform & Ranking Queries (FR, MX, US, BR, KR)
# ==============================================================================

FRANCE_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("general_fr", '(Amazon OR "Amazon.fr") France (e-commerce OR marketplace OR actualités)', "Amazon France"),
        ("promo_deals", '(Amazon OR "Amazon.fr") (soldes OR "ventes flash" OR "Prime Day" OR "Black Friday" OR promotions)', "Amazon France soldes promo"),
        ("logistics_returns", '(Amazon OR "Amazon.fr") (livraison OR expédition OR retours OR Prime OR colis)', "Amazon France livraison Prime"),
        ("regulation_compliance", '(Amazon OR "Amazon.fr") (DGCCRF OR régulation OR douane OR taxe OR conformité)', "Amazon France DGCCRF régulation"),
        ("seller_marketplace", '(Amazon OR "Amazon.fr") (marketplace OR vendeurs OR FBA OR e-commerce)', "Amazon France marketplace vendeurs"),
        ("market_earnings", '(Amazon OR "Amazon.fr") ("chiffre affaires" OR résultats OR croissance OR e-commerce)', "Amazon France chiffre affaires"),
        ("experience_ai", '(Amazon OR "Amazon.fr") ("service client" OR avis OR IA OR innovation)', "Amazon France service client"),
    ],
    "Cdiscount": [
        ("general_fr", '("Cdiscount" OR "cdiscount.com") France e-commerce', "Cdiscount"),
        ("promo_deals", '("Cdiscount" OR "cdiscount.com") (soldes OR promo OR "Black Friday" OR réduction OR "bons plans")', "Cdiscount soldes promos"),
        ("logistics_returns", '("Cdiscount" OR "cdiscount.com") (livraison OR retours OR "Cdiscount à volonté" OR logistique)', "Cdiscount livraison logistique"),
        ("seller_marketplace", '("Cdiscount" OR "cdiscount.com") (marketplace OR vendeurs OR commission OR plateforme)', "Cdiscount marketplace vendeurs"),
        ("market_earnings", '("Cdiscount" OR "cdiscount.com") ("chiffre affaires" OR résultats OR e-commerce OR Casino)', "Cdiscount chiffre affaires"),
        ("regulation_service", '("Cdiscount" OR "cdiscount.com") (DGCCRF OR conformité OR "service client" OR consommateurs)', "Cdiscount DGCCRF clients"),
    ],
    "Fnac / Darty": [
        ("general_fr", '("Fnac" OR "Darty" OR "Fnac Darty") France retail', "Fnac Darty"),
        ("promo_deals", '("Fnac" OR "Darty" OR "Fnac Darty") (soldes OR promos OR "Black Friday" OR réductions OR adhérents)', "Fnac Darty promotions"),
        ("logistics_omnichannel", '("Fnac" OR "Darty" OR "Fnac Darty") (livraison OR "click and collect" OR logistique OR retours OR magasins)', "Fnac Darty livraison"),
        ("market_earnings", '("Fnac" OR "Darty" OR "Fnac Darty") ("chiffre affaires" OR résultats OR ventes OR bilans)', "Fnac Darty résultats"),
        ("service_warranty", '("Fnac" OR "Darty" OR "Fnac Darty") (DartyMax OR SAV OR réparation OR "service client")', "Fnac Darty service"),
        ("marketplace_sellers", '("Fnac" OR "Darty" OR "Fnac Darty") (marketplace OR vendeurs OR occasion OR partenaires)', "Fnac Darty marketplace"),
    ],
    "Vinted": [
        ("general_fr", '("Vinted" OR "vinted.fr") France', "Vinted France"),
        ("promo_secondhand", '("Vinted" OR "vinted.fr") (mode OR "seconde main" OR vêtements OR vente)', "Vinted seconde main"),
        ("logistics_shipping", '("Vinted" OR "vinted.fr") (livraison OR "Mondial Relay" OR Chronopost OR frais OR colis)', "Vinted livraison colis"),
        ("buyer_protection", '("Vinted" OR "vinted.fr") ("protection acheteurs" OR arnaques OR litiges OR "service client")', "Vinted protection acheteurs"),
        ("fees_growth", '("Vinted" OR "vinted.fr") (commission OR frais OR revenus OR croissance)', "Vinted frais croissance"),
    ],
    "Zalando": [
        ("general_fr", '(Zalando OR "zalando.fr") France mode', "Zalando France"),
        ("promo_fashion", '(Zalando OR "zalando.fr") (mode OR soldes OR promo OR Lounge OR Plus)', "Zalando France soldes"),
        ("logistics_returns", '(Zalando OR "zalando.fr") (livraison OR retours OR logistique OR Zeos)', "Zalando livraison retours"),
        ("market_earnings", '(Zalando OR "zalando.fr") ("chiffre affaires" OR résultats OR croissance OR clients)', "Zalando résultats croissance"),
        ("seller_ai", '(Zalando OR "zalando.fr") (partenaires OR marques OR IA OR recommandations)', "Zalando IA partenaires"),
    ],
    "SHEIN": [
        ("general_fr", '(Shein OR SHEIN) France e-commerce', "Shein France"),
        ("promo_fashion", '(Shein OR SHEIN) (mode OR "fast fashion" OR soldes OR "pop-up" OR BHV)', "Shein France mode"),
        ("regulation_customs", '(Shein OR SHEIN) (douane OR DGCCRF OR "loi fast fashion" OR taxe OR régulation)', "Shein loi fast fashion"),
        ("safety_complaints", '(Shein OR SHEIN) (rappel OR produits OR consommateurs OR plaintes OR contrôle)', "Shein DGCCRF contrôle"),
        ("marketplace_growth", '(Shein OR SHEIN) (marketplace OR vendeurs OR livraison OR ventes)', "Shein France ventes"),
    ],
    "TEMU": [
        ("general_fr", '(Temu OR TEMU) France e-commerce', "Temu France"),
        ("promo_shopping", '(Temu OR TEMU) (e-commerce OR app OR promo OR "prix bas" OR France)', "Temu France promo"),
        ("regulation_customs", '(Temu OR TEMU) (douane OR TVA OR DGCCRF OR DSA OR "sécurité produits")', "Temu France douane"),
        ("safety_complaints", '(Temu OR TEMU) (rappel OR contrefaçon OR sécurité OR plainte OR UE)', "Temu DGCCRF rappel"),
        ("marketplace_local", '(Temu OR TEMU) (vendeurs OR entrepôts OR livraison OR Europe)', "Temu vendeurs France"),
    ],
    "TikTok Shop": [
        ("social_commerce", '("TikTok Shop" OR "TikTok Shopping" OR "TikTok France") (France OR créateurs OR direct OR shopping)', "TikTok Shop France"),
        ("delivery_sellers", '("TikTok Shop") (France OR livraison OR vendeurs OR ecommerce OR colis)', "TikTok Shop vendeurs"),
        ("live_shopping", '("TikTok Shop" OR "TikTok Shopping") (live OR créateurs OR affiliation OR vidéos)', "TikTok Shop créateurs"),
        ("brands_launch", '("TikTok Shop") (marques OR boutique OR Carrefour OR beauté) France', "TikTok Shop marques"),
        ("regulation_trust", '("TikTok Shop") (UE OR DSA OR sécurité OR régulation OR contrefaçon)', "TikTok Shop régulation"),
    ],
    "Instagram": [
        ("social_shopping", '(Instagram) ("Social Commerce" OR Shopping OR "DTC" OR direct) (France OR e-commerce)', "Instagram Shopping France"),
        ("creator_business", '("Meta commerce" OR "Instagram business") (France OR boutique OR créateurs)', "Instagram business France"),
        ("meta_ads_ai", '("Meta commerce" OR "Instagram Shopping") (IA OR publicité OR conversion OR PME) France', "Meta commerce France"),
        ("dtc_creators", '(Instagram) ("créateurs" OR boutiques OR vente OR paiement) France', "Instagram boutiques créateurs"),
    ],
}
FRANCE_FOCUSED_PLATFORM_QUERIES["Temu"] = FRANCE_FOCUSED_PLATFORM_QUERIES["TEMU"]
FRANCE_FOCUSED_PLATFORM_QUERIES["Shein"] = FRANCE_FOCUSED_PLATFORM_QUERIES["SHEIN"]
FRANCE_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = FRANCE_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]

FRANCE_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(Amazon OR Cdiscount OR Fnac OR Vinted OR Shein OR Temu) ("part de marché" OR "chiffre affaires" OR étude OR Fevad OR e-commerce)', "ecommerce France Fevad"),
    ("ranking_customs_eu", '(Amazon OR Temu OR Shein OR Cdiscount) (douane OR UE OR taxe OR réglementation OR colis)', "ecommerce France douane"),
    ("ranking_black_friday", '(Amazon OR Cdiscount OR Fnac OR Darty OR Vinted) ("Black Friday" OR soldes OR "French Days" OR promotions)', "Black Friday France"),
    ("ranking_logistics_returns", '(Amazon OR Cdiscount OR "Mondial Relay" OR Colissimo) (colis OR retours OR livraison OR logistique)', "livraison colis France"),
    ("ranking_consumer_satisfaction", '(Amazon OR Cdiscount OR Fnac OR Vinted OR Shein) (satisfaction OR consommateurs OR avis OR confiance OR classement)', "protection acheteurs France"),
    ("ranking_social_growth", '("TikTok Shop" OR Instagram OR Amazon OR Temu) ("social commerce" OR croissance OR achats) France', "social commerce France"),
]

MEXICO_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Mercado Libre": [
        ("general_mx", '("Mercado Libre" OR "mercadolibre.com.mx" OR "Meli") México', "Mercado Libre Mexico"),
        ("promo_deals", '("Mercado Libre" OR "mercadolibre.com.mx" OR "Meli") (descuentos OR ofertas OR "Hot Sale" OR "Buen Fin" OR cupones)', "Mercado Libre Buen Fin"),
        ("logistics_envios", '("Mercado Libre" OR "mercadolibre.com.mx") ("Mercado Envíos" OR logística OR entrega OR devoluciones OR paquetes)', "Mercado Libre envios"),
        ("sellers_marketplace", '("Mercado Libre" OR "mercadolibre.com.mx") (vendedores OR comisiones OR marketplace OR PyMEs)', "Mercado Libre vendedores"),
        ("market_earnings", '("Mercado Libre" OR "mercadolibre.com.mx") (ingresos OR resultados OR reporte OR ventas OR crecimiento)', "Mercado Libre ingresos"),
        ("regulation_sat", '("Mercado Libre" OR "mercadolibre.com.mx") (Cofece OR regulación OR SAT OR impuestos OR Profeco)', "Mercado Libre Profeco"),
        ("payments_fintech", '("Mercado Libre" OR "Mercado Pago") (pagos OR crédito OR fintech OR OXXO) México', "Mercado Pago ecommerce"),
    ],
    "Amazon": [
        ("general_mx", '(Amazon OR "Amazon México" OR "Amazon.com.mx") México ecommerce', "Amazon Mexico"),
        ("promo_deals", '(Amazon OR "Amazon México" OR "Amazon.com.mx") (ofertas OR Prime OR "Buen Fin" OR "Hot Sale" OR cupones)', "Amazon Mexico ofertas"),
        ("logistics_returns", '(Amazon OR "Amazon México") (entrega OR envíos OR devoluciones OR logística OR paquetería)', "Amazon Mexico envios"),
        ("sellers_marketplace", '(Amazon OR "Amazon México") (vendedores OR PyMEs OR marketplace OR logística)', "Amazon Mexico vendedores"),
        ("regulation_tax", '(Amazon OR "Amazon México") (Cofece OR SAT OR aduana OR regulación OR Profeco)', "Amazon Mexico Profeco"),
        ("prime_growth", '(Amazon OR "Amazon México") (Prime OR suscripción OR streaming OR inversiones)', "Amazon Prime Mexico"),
    ],
    "Walmart": [
        ("general_mx", '(Walmart OR "Walmart México" OR Walmex) México ecommerce', "Walmart Mexico"),
        ("omnichannel_ecommerce", '(Walmart OR "Walmart México" OR Walmex) ("comercio electrónico" OR "tienda en línea" OR entrega OR "Walmart Express")', "Walmart Mexico ecommerce"),
        ("promo_sales", '(Walmart OR "Walmart México" OR Walmex) (descuentos OR ofertas OR "El Fin Irresistible" OR precios)', "Walmart Mexico ofertas"),
        ("delivery_express", '(Walmart OR "Walmart México" OR Walmex) ("Walmart Express" OR entrega OR supermercado OR entregas)', "Walmart Express entrega"),
        ("earnings_growth", '(Walmart OR "Walmart México" OR Walmex) (ingresos OR ventas OR trimestre OR expansión)', "Walmart Mexico ingresos"),
        ("marketplace_sellers", '(Walmart OR "Walmart México" OR Walmex) (marketplace OR vendedores OR omnicanal OR Bodega)', "Walmart Marketplace Mexico"),
    ],
    "TEMU": [
        ("general_mx", '(Temu OR TEMU) México', "Temu Mexico"),
        ("promo_growth", '(Temu OR TEMU) ("comercio electrónico" OR ofertas OR compras OR México OR app)', "Temu Mexico ofertas"),
        ("customs_sat", '(Temu OR TEMU) (SAT OR aduana OR aranceles OR paquetes OR retención OR impuestos)', "Temu Mexico SAT"),
        ("complaints_profeco", '(Temu OR TEMU) (Profeco OR quejas OR estafa OR seguridad OR consumidores)', "Temu Mexico Profeco"),
        ("logistics_local", '(Temu OR TEMU) (vendedores OR logística OR entregas OR almacenes) México', "Temu Mexico envios"),
    ],
    "SHEIN": [
        ("general_mx", '(Shein OR SHEIN) México', "Shein Mexico"),
        ("promo_fashion", '(Shein OR SHEIN) (moda OR "fast fashion" OR ofertas OR "pop-up" OR México)', "Shein Mexico moda"),
        ("customs_regulations", '(Shein OR SHEIN) (SAT OR aduana OR impuestos OR Cofece OR Profeco OR aranceles)', "Shein Mexico aduana"),
        ("sellers_growth", '(Shein OR SHEIN) (vendedores OR marketplace OR tiendas OR envíos) México', "Shein Mexico vendedores"),
        ("consumer_trust", '(Shein OR SHEIN) (Profeco OR quejas OR devoluciones OR calidad) México', "Shein Mexico quejas"),
    ],
    "TikTok Shop": [
        ("general_mx", '("TikTok Shop" OR "TikTok Shopping") México', "TikTok Shop Mexico"),
        ("social_commerce", '("TikTok Shop" OR "TikTok Shopping") (México OR creadores OR compras OR comercio OR lanzamiento)', "TikTok Shop creadores"),
        ("sellers_delivery", '("TikTok Shop") (México OR vendedores OR envíos OR ecommerce)', "TikTok Shop vendedores"),
        ("logistics_fulfillment", '("TikTok Shop") (logística OR envíos OR paquetes OR devoluciones) México', "TikTok Shop envios"),
        ("brands_retail", '("TikTok Shop") (marcas OR ventas OR belleza OR crecimiento) México', "TikTok Shop compras"),
        ("buen_fin_promos", '("TikTok Shop") ("Buen Fin" OR descuentos OR ofertas OR livestream) México', "TikTok Shop Buen Fin"),
    ],
    "eBay": [
        ("general_mx", '(eBay OR "eBay México") México', "eBay Mexico"),
        ("ecommerce_mx", '(eBay OR "eBay México") (envíos OR compras OR vendedores OR devoluciones) México', "eBay Mexico envios"),
        ("sellers_mx", '(eBay OR "eBay México") (comercio OR vendedores OR crossborder OR exportación) México', "eBay Mexico vendedores"),
        ("trust_payments", '(eBay OR "eBay México") (compras OR garantía OR tarifas OR subastas) México', "eBay Mexico compras"),
    ],
    "Instagram": [
        ("social_commerce", '("Instagram Shopping" OR "Instagram Shop") (México OR compras OR comercio OR creadores)', "Instagram Shopping Mexico"),
        ("meta_business", '("Meta commerce" OR "Instagram business") (México OR ecommerce OR emprendedores)', "Instagram business Mexico"),
        ("meta_ads_ai", '("Meta commerce" OR Instagram) (PyMEs OR ventas OR WhatsApp OR IA) México', "Meta commerce Mexico"),
        ("creators_dtc", '(Instagram) (tiendas OR compras OR marcas OR emprendedores) México', "Instagram ventas Mexico"),
    ],
    "Whatnot": [
        ("live_shopping", '(Whatnot) (compras OR "live shopping" OR subastas OR México)', "Whatnot Mexico"),
        ("collectibles_live", '(Whatnot) ("live shopping" OR coleccionables OR cartas OR streaming)', "Whatnot live shopping"),
        ("app_marketplace", '(Whatnot) (subastas OR vendedores OR compras OR envío)', "Whatnot subastas"),
        ("expansion_latam", '(Whatnot) (app OR compradores OR reseñas OR ecommerce)', "Whatnot app compras"),
    ],
}
MEXICO_FOCUSED_PLATFORM_QUERIES["Temu"] = MEXICO_FOCUSED_PLATFORM_QUERIES["TEMU"]
MEXICO_FOCUSED_PLATFORM_QUERIES["Shein"] = MEXICO_FOCUSED_PLATFORM_QUERIES["SHEIN"]
MEXICO_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = MEXICO_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]

MEXICO_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '("Mercado Libre" OR Amazon OR Walmart OR Shein OR Temu) ("cuota de mercado" OR ventas OR estudio OR AMVO OR "comercio electrónico")', "ecommerce Mexico AMVO"),
    ("ranking_buen_fin", '("Mercado Libre" OR Amazon OR Walmart OR Liverpool) ("El Buen Fin" OR "Hot Sale" OR descuentos OR ventas)', "Buen Fin ventas"),
    ("ranking_customs_sat", '(Temu OR Shein OR Amazon OR "Mercado Libre") (SAT OR aduana OR aranceles OR Cofece OR Profeco OR impuestos)', "ecommerce Mexico SAT"),
    ("ranking_payments_oxxo", '("Mercado Libre" OR Amazon OR "Mercado Pago") (OXXO OR "tarjetas de crédito" OR SPEI OR pagos OR MSI)', "pagos Mexico OXXO"),
    ("ranking_logistics_shipping", '("Mercado Libre" OR Amazon OR Estafeta OR DHL) (envíos OR paquetería OR logística OR última) México', "paqueteria Mexico envios"),
    ("ranking_social_commerce", '("TikTok Shop" OR Instagram OR "Mercado Libre") ("social commerce" OR creadores OR compras) México', "redes sociales compras Mexico"),
]

US_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("promo_deals", '(Amazon OR "amazon.com") (deals OR "Prime Day" OR "Black Friday" OR discounts OR sale)', "Amazon deals Prime Day Black Friday"),
        ("logistics_delivery", '(Amazon OR "amazon.com") (delivery OR shipping OR returns OR fulfillment OR Prime)', "Amazon delivery shipping fulfillment returns"),
        ("regulation_antitrust", '(Amazon OR "amazon.com") (FTC OR antitrust OR lawsuit OR fees OR sellers OR regulation)', "Amazon FTC antitrust regulation fees"),
        ("market_earnings", '(Amazon OR "amazon.com") (earnings OR revenue OR Q3 OR Q4 OR cloud OR retail)', "Amazon retail earnings revenue online sales"),
    ],
    "Walmart": [
        ("ecommerce_grocery", '(Walmart OR "walmart.com") (ecommerce OR "online grocery" OR marketplace OR delivery OR "Walmart+")', "Walmart ecommerce online grocery marketplace delivery"),
        ("sales_holiday", '(Walmart OR "walmart.com") (sales OR earnings OR revenue OR "holiday shopping" OR discounts)', "Walmart sales holiday shopping discounts"),
        ("seller_marketplace", '(Walmart OR "walmart.com") (sellers OR marketplace OR fulfillment OR WFS)', "Walmart marketplace sellers fulfillment WFS"),
    ],
    "Target": [
        ("omnichannel_circle", '(Target OR "target.com") (ecommerce OR "Target Circle" OR "same-day delivery" OR "Drive Up")', "Target ecommerce Target Circle same-day delivery"),
        ("sales_earnings", '(Target OR "target.com") (sales OR earnings OR revenue OR discounts OR holiday)', "Target sales earnings revenue holiday"),
    ],
    "eBay": [
        ("marketplace_delivery", '(eBay OR "ebay.com") (shipping OR sellers OR fees OR "authenticity guarantee" OR AI) US', "eBay US sellers shipping fees"),
        ("earnings_recommerce", '(eBay OR "ebay.com") (revenue OR GMV OR "eBay Live" OR returns OR ecommerce) US', "eBay revenue GMV eBay Live US"),
    ],
    "TEMU": [
        ("tariffs_customs", '(Temu OR TEMU) (tariff OR "de minimis" OR customs OR trade OR Congress OR scrutiny)', "Temu tariff de minimis customs trade"),
        ("sales_growth", '(Temu OR TEMU) (ecommerce OR sales OR GMV OR app OR downloads OR shoppers)', "Temu ecommerce sales GMV app shoppers"),
    ],
    "SHEIN": [
        ("ipo_fashion", '(Shein OR SHEIN) (fashion OR IPO OR sales OR revenue OR "fast-fashion") US', "Shein fashion IPO sales revenue"),
        ("tariffs_scrutiny", '(Shein OR SHEIN) ("de minimis" OR tariff OR customs OR "supply-chain" OR audit) US', "Shein de minimis tariff customs supply chain"),
    ],
    "TikTok Shop": [
        ("sales_creators", '("TikTok Shop") (sales OR GMV OR creators OR "holiday shopping" OR livestream) US', "TikTok Shop sales GMV creators livestream"),
        ("regulation_ban", '("TikTok Shop") (ban OR legislation OR court OR sellers OR security) US', "TikTok Shop regulation ban sellers"),
    ],
    "Instagram": [
        ("social_commerce", '("Instagram Shopping" OR "Instagram Shop" OR "Meta commerce") (creators OR ads OR ecommerce OR checkout) US', "Instagram Shopping Meta commerce US"),
    ],
    "Whatnot": [
        ("live_shopping", '(Whatnot) ("live shopping" OR livestream OR sellers OR buyers OR safety) US', "Whatnot live shopping US"),
        ("seller_marketplace", '(Whatnot) (seller OR fees OR commission OR authentication OR "buyer protection") US', "Whatnot seller fees buyer protection US"),
    ],
    "Shopify": [
        ("merchant_platform", '(Shopify OR "shopify.com") (merchant OR ecommerce OR "online store" OR checkout OR "Shop Pay") US', "Shopify merchants ecommerce Shop Pay US"),
        ("product_strategy", '(Shopify OR "shopify.com") ("Shopify Editions" OR "AI shopping" OR "agentic commerce" OR earnings OR partnership) US', "Shopify Editions AI shopping agentic commerce"),
    ],
    "Etsy": [
        ("seller_fees", '(Etsy OR "etsy.com") (seller OR fees OR commission OR "offsite ads" OR marketplace) US', "Etsy seller fees commission marketplace"),
        ("buyer_trust", '(Etsy OR "etsy.com") ("buyer protection" OR refund OR handmade OR counterfeit OR "product safety") US', "Etsy buyer protection refund product safety"),
    ],
    "Costco": [
        ("membership ecommerce", '(Costco OR "costco.com") (membership OR "same-day delivery" OR ecommerce OR "online shopping") US', "Costco membership same-day delivery ecommerce"),
        ("price service", '(Costco OR "costco.com") (price OR "Kirkland Signature" OR returns OR "customer service") US', "Costco price returns customer service"),
    ],
    "Best Buy": [
        ("omnichannel", '("Best Buy" OR "bestbuy.com") (ecommerce OR "curbside pickup" OR delivery OR "store pickup") US', "Best Buy ecommerce curbside delivery"),
        ("returns service", '("Best Buy" OR "bestbuy.com") (returns OR "return policy" OR "Geek Squad" OR "customer service") US', "Best Buy returns Geek Squad customer service"),
    ],
    "Wayfair": [
        ("delivery furniture", '(Wayfair OR "wayfair.com") (delivery OR shipping OR furniture OR "large parcel" OR fulfillment) US', "Wayfair delivery shipping furniture fulfillment"),
        ("sales suppliers", '(Wayfair OR "wayfair.com") (sales OR revenue OR suppliers OR marketplace OR "customer experience") US', "Wayfair sales suppliers marketplace customer experience"),
    ],
    "Poshmark": [
        ("secondhand sellers", '(Poshmark OR "poshmark.com") (seller OR fees OR commission OR "secondhand fashion" OR "social commerce") US', "Poshmark seller fees secondhand fashion"),
        ("buyer protection", '(Poshmark OR "poshmark.com") ("buyer protection" OR refund OR returns OR counterfeit OR "product safety") US', "Poshmark buyer protection refund counterfeit"),
    ],
}
US_FOCUSED_PLATFORM_QUERIES["Temu"] = US_FOCUSED_PLATFORM_QUERIES["TEMU"]
US_FOCUSED_PLATFORM_QUERIES["Shein"] = US_FOCUSED_PLATFORM_QUERIES["SHEIN"]
US_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = US_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]

US_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(Amazon OR Walmart OR Target OR Temu OR Shein) ("market share" OR ecommerce OR sales OR eMarketer OR "online retail")', "US ecommerce market share online retail sales study"),
    ("ranking_tariffs_trade", '(Temu OR Shein OR Amazon) ("de minimis" OR tariff OR customs OR trade OR import)', "US trade tariffs de minimis ecommerce import customs"),
    ("ranking_holiday_cyber", '(Amazon OR Walmart OR Target OR "TikTok Shop") ("Black Friday" OR "Cyber Monday" OR "holiday spending" OR retail)', "US retail Black Friday Cyber Monday holiday spending"),
    ("ranking_logistics_delivery", '(ecommerce OR "online retail" OR marketplace) (delivery OR shipping OR returns OR fulfillment OR "supply chain")', "US ecommerce delivery shipping returns fulfillment supply chain"),
    ("ranking_consumer_experience", '(ecommerce OR "online shopping" OR marketplace) (consumer OR shopper OR "customer experience" OR trust OR satisfaction OR survey)', "US online shopping consumer customer experience trust survey"),
    ("ranking_seller_payments", '(marketplace OR ecommerce) (seller OR merchant OR fees OR commission OR payment OR checkout)', "US ecommerce marketplace seller merchant fees payment checkout"),
    ("ranking_regulation_safety", '(marketplace OR ecommerce OR "online shopping") (FTC OR CPSC OR recall OR "product safety" OR antitrust OR "consumer protection")', "US ecommerce FTC product safety antitrust consumer protection"),
    ("ranking_ai_retail_media", '(ecommerce OR "online retail" OR marketplace) ("AI shopping" OR "retail media" OR personalization OR recommendation OR "shopping assistant")', "US AI shopping retail media personalization recommendation"),
]

BRAZIL_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Mercado Libre": [
        ("promo_deals", '("Mercado Livre" OR "Mercado Libre") (descontos OR ofertas OR "Black Friday" OR cupons OR promoções)', "Mercado Livre Black Friday ofertas cupons"),
        ("logistics_envios", '("Mercado Livre" OR "Mercado Libre") (frete OR entrega OR logística OR "Mercado Envios" OR Correios)', "Mercado Livre frete entrega logística Mercado Envios"),
        ("sellers_financial", '("Mercado Livre" OR "Mercado Libre") (vendedores OR marketplace OR faturamento OR "Mercado Pago")', "Mercado Livre marketplace vendedores Mercado Pago"),
    ],
    "Shopee": [
        ("promo_coupons", '(Shopee OR "Shopee Brasil") (cupons OR "frete grátis" OR "Black Friday" OR vendas OR descontos)', "Shopee Brasil cupons frete grátis Black Friday"),
        ("sellers_tax", '(Shopee OR "Shopee Brasil") (vendedores OR marketplace OR "Remessa Conforme" OR Receita OR imposto)', "Shopee Brasil vendedores marketplace Remessa Conforme"),
    ],
    "Magazine Luiza": [
        ("ecommerce_sales", '("Magazine Luiza" OR Magalu OR "magalu.com.br") (vendas OR e-commerce OR "Black Friday" OR resultados)', "Magazine Luiza Magalu vendas e-commerce Black Friday"),
        ("marketplace_logistics", '("Magazine Luiza" OR Magalu) (marketplace OR vendedores OR logística OR entrega OR lojas)', "Magazine Luiza Magalu marketplace logística lojas"),
    ],
    "Amazon": [
        ("prime_ecommerce", '(Amazon OR "Amazon Brasil" OR "amazon.com.br") (Prime OR "Black Friday" OR frete OR e-commerce OR vendas)', "Amazon Brasil Prime Black Friday e-commerce"),
        ("logistics_sellers", '(Amazon OR "Amazon Brasil") (entrega OR logística OR vendedores OR marketplace)', "Amazon Brasil entrega logística vendedores"),
    ],
    "TEMU": [
        ("remessa_conforme", '(Temu OR TEMU) ("Remessa Conforme" OR "taxa das blusinhas" OR "Receita Federal" OR alfândega OR imposto)', "Temu Remessa Conforme taxa das blusinhas alfândega"),
        ("growth_delivery", '(Temu OR TEMU) (Brasil OR compras OR entrega OR frete OR app)', "Temu Brasil compras entrega app"),
    ],
    "SHEIN": [
        ("remessa_conforme", '(Shein OR SHEIN) ("Remessa Conforme" OR "taxa das blusinhas" OR "Receita Federal" OR alfândega OR imposto)', "Shein Remessa Conforme taxa das blusinhas alfândega"),
        ("fashion_sellers", '(Shein OR SHEIN) (Brasil OR vendedores OR marketplace OR lojas OR moda)', "Shein Brasil vendedores marketplace moda"),
    ],
    "TikTok Shop": [
        ("social_commerce", '("TikTok Shop") (Brasil OR vendedores OR "live commerce" OR logística OR imposto)', "TikTok Shop Brasil vendedores compras"),
        ("delivery_growth", '("TikTok Shop") (Brasil OR entregas OR criadores OR vendas)', "TikTok Shop Brasil entregas vendas"),
    ],
}
BRAZIL_FOCUSED_PLATFORM_QUERIES["Mercado Livre"] = BRAZIL_FOCUSED_PLATFORM_QUERIES["Mercado Libre"]
BRAZIL_FOCUSED_PLATFORM_QUERIES["Magalu"] = BRAZIL_FOCUSED_PLATFORM_QUERIES["Magazine Luiza"]
BRAZIL_FOCUSED_PLATFORM_QUERIES["Temu"] = BRAZIL_FOCUSED_PLATFORM_QUERIES["TEMU"]
BRAZIL_FOCUSED_PLATFORM_QUERIES["Shein"] = BRAZIL_FOCUSED_PLATFORM_QUERIES["SHEIN"]
BRAZIL_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = BRAZIL_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]

BRAZIL_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '("Mercado Livre" OR Shopee OR Magalu OR Amazon) (faturamento OR "participação de mercado" OR estudo OR Ebit OR varejo)', "varejo online Brasil faturamento participação mercado estudo"),
    ("ranking_remessa_conforme", '(Shein OR Temu OR Shopee OR AliExpress) ("Remessa Conforme" OR imposto OR alfândega OR "Receita Federal")', "Brasil Remessa Conforme imposto compras internacionais alfândega"),
    ("ranking_black_friday_pix", '("Mercado Livre" OR Magalu OR Shopee OR Amazon) ("Black Friday" OR Pix OR cupons OR vendas)', "Black Friday Brasil Pix cupons vendas e-commerce"),
]

KOREA_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Coupang": [
        ("rocket_logistics", '(쿠팡 OR Coupang) (로켓배송 OR 새벽배송 OR 배송 OR 물류센터 OR 배송기사)', "쿠팡 로켓배송 새벽배송 물류"),
        ("earnings_membership", '(쿠팡 OR Coupang) (실적 OR 매출 OR 영업이익 OR 와우멤버십 OR 결제)', "쿠팡 실적 매출 영업이익 와우멤버십"),
        ("sellers_regulation", '(쿠팡 OR Coupang) (입점업체 OR 수수료 OR 공정위 OR PB상품 OR 정산)', "쿠팡 입점업체 수수료 공정위 정산"),
    ],
    "Naver Shopping": [
        ("commerce_pay", '("네이버 쇼핑" OR 네이버쇼핑 OR 네이버페이) (커머스 OR 배송 OR 적립 OR 쇼핑라이브)', "네이버 쇼핑 커머스 배송 네이버페이 적립"),
        ("sellers_smartstore", '("네이버 쇼핑" OR 스마트스토어) (수수료 OR 입점 OR 판매자 OR 정산 OR 중소상공인)', "네이버 스마트스토어 판매자 수수료 정산"),
    ],
    "AliExpress": [
        ("crossborder_customs", '(알리익스프레스 OR 알리 OR AliExpress) (해외직구 OR 직구 OR 관세청 OR 통관 OR 물류)', "알리익스프레스 해외직구 관세청 통관"),
        ("discount_growth", '(알리익스프레스 OR AliExpress) (할인 OR 광군제 OR 프로모션 OR 점유율 OR 이용자수)', "알리익스프레스 할인 광군제 프로모션"),
    ],
    "Temu": [
        ("crossborder_customs", '(테무 OR Temu OR TEMU) (해외직구 OR 직구 OR 관세청 OR 통관 OR KC인증)', "테무 해외직구 관세청 통관 KC인증"),
        ("discount_growth", '(테무 OR Temu) (할인 OR 프로모션 OR 쿠폰 OR 앱 OR 초저가)', "테무 할인 프로모션 초저가"),
    ],
    "11st": [
        ("ecommerce_11st", '(11번가 OR 11st OR 11Street) (배송 OR 슈팅배송 OR 할인 OR 멤버십 OR 실적)', "11번가 배송 할인 실적"),
    ],
    "Gmarket": [
        ("ecommerce_gmarket", '(G마켓 OR 지마켓 OR Gmarket) (배송 OR 빅스마일데이 OR 할인 OR 신세계 OR 알리)', "G마켓 빅스마일데이 배송 할인"),
    ],
}
KOREA_FOCUSED_PLATFORM_QUERIES["TEMU"] = KOREA_FOCUSED_PLATFORM_QUERIES["Temu"]

KOREA_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(쿠팡 OR 네이버 OR 알리익스프레스 OR 테무) (시장점유율 OR 결제금액 OR 거래액 OR 와이즈앱 OR 유통)', "이커머스 시장점유율 거래액 와이즈앱 유통 쿠팡 네이버"),
    ("ranking_cross_border", '(알리익스프레스 OR 테무 OR 쿠팡) (해외직구 OR 관세청 OR 통관 OR 위해물품 OR 공정위)', "해외직구 관세청 통관 공정위 알리 테무 쿠팡"),
]
GERMANY_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(Amazon OR Otto OR Zalando OR eBay OR MediaMarkt OR Temu OR Shein) (Marktanteil OR Umsatz OR Studie OR EHI OR bevh OR Onlinehandel)', "Onlinehandel Deutschland Umsatz Studie Amazon Otto Zalando"),
    ("ranking_customs_eu", '(Amazon OR Temu OR Shein OR Zalando OR Otto) (Zoll OR EU OR Bearbeitungsgebühr OR Paket OR Regulierung)', "Onlinehandel EU Zoll Gebühr Temu Shein Amazon"),
    ("ranking_black_friday", '(Amazon OR Otto OR MediaMarkt OR Saturn OR Zalando OR eBay) ("Black Friday" OR Weihnachtsgeschäft OR Rabattaktion OR Konsumklima)', "Onlinehandel Black Friday Weihnachtsgeschäft Amazon Otto MediaMarkt"),
    ("ranking_logistics_returns", '(Amazon OR Otto OR Zalando OR DHL OR Hermes) (Paket OR Retouren OR Versandhandel OR Lieferung OR E-Commerce)', "Onlinehandel Paket Retouren Lieferung Amazon Otto Zalando"),
    ("ranking_marketplace_sellers", '(Amazon OR Otto OR Kaufland OR eBay OR Zalando OR Temu) (Marktplätze OR Online-Marktplatz OR Händler OR Plattform)', "Online-Marktplätze Deutschland Händler Amazon Otto eBay"),
    ("ranking_consumer_nps", '(Amazon OR Otto OR Zalando OR MediaMarkt OR Temu OR Shein) (Kundenzufriedenheit OR Verbraucher OR Umfrage OR Vertrauen OR Bewertung)', "Online-Shops Kundenzufriedenheit Umfrage Deutschland"),
]

SPAIN_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("promo_deals", '(Amazon OR "Amazon España" OR Amazon.es) (ofertas OR Prime OR "Black Friday" OR descuentos OR rebajas) España', "Amazon España ofertas descuentos"),
        ("logistics_returns", '(Amazon OR "Amazon España" OR Amazon.es) (entregas OR envíos OR devoluciones OR logística OR paquetes) España', "Amazon España entregas devoluciones"),
        ("regulation_compliance", '(Amazon OR "Amazon España") (CNMC OR consumo OR aranceles OR aduanas OR regulación) España', "Amazon España CNMC regulación"),
        ("seller_marketplace", '(Amazon OR "Amazon España" OR Amazon.es) (vendedores OR marketplace OR pymes OR FBA OR comisiones) España', "Amazon España vendedores marketplace"),
        ("market_growth", '(Amazon OR "Amazon España") (inversión OR almacenes OR logística OR empleo OR ventas) España', "Amazon España inversión ventas"),
        ("prime_membership", '(Amazon OR "Amazon España") ("Amazon Prime" OR suscripción OR entregas OR streaming) España', "Amazon Prime España entregas"),
    ],
    "AliExpress": [
        ("local_growth", '(AliExpress OR "AliExpress España" OR "AliExpress Plaza") (ofertas OR envíos OR entregas OR compradores) España', "AliExpress España entregas ofertas"),
        ("regulation_customs", '(AliExpress OR "AliExpress España") (aduanas OR aranceles OR Consumo OR devoluciones) España', "AliExpress España aduanas Consumo"),
        ("marketplace_sellers", '(AliExpress OR "AliExpress Plaza") (vendedores OR marcas OR pymes OR tienda OR marketplace) España', "AliExpress Plaza vendedores marcas"),
        ("promo_campaigns", '(AliExpress OR "AliExpress España") ("Black Friday" OR "11.11" OR rebajas OR descuentos OR cupones) España', "AliExpress España descuentos cupones"),
        ("logistics_delivery", '(AliExpress OR "AliExpress España") (envíos OR paquetería OR Correos OR entrega OR plazos) España', "AliExpress España paquetería Correos"),
        ("local_strategy", '(AliExpress OR "AliExpress España" OR Alibaba) (Miravia OR Europa OR inversión OR crecimiento) España', "AliExpress Miravia España comercio"),
    ],
    "El Corte Inglés": [
        ("ecommerce_retail", '("El Corte Inglés" OR elcorteingles.es) (ecommerce OR online OR ventas OR compras OR digital) España', "El Corte Ingles ecommerce"),
        ("promo_campaigns", '("El Corte Inglés" OR elcorteingles.es) ("Black Friday" OR rebajas OR descuentos OR ofertas OR Navidad) España', "El Corte Ingles rebajas"),
        ("logistics_delivery", '("El Corte Inglés" OR elcorteingles.es) (entregas OR envíos OR recogida OR devoluciones OR "El Corte Inglés Plus") España', "El Corte Ingles envios"),
        ("marketplace_brands", '("El Corte Inglés" OR elcorteingles.es) (marketplace OR marcas OR supermercado OR moda OR electrónica) España', "El Corte Ingles marketplace"),
        ("financial_results", '("El Corte Inglés") (resultados OR facturación OR beneficio OR inversión OR plan) España', "El Corte Ingles facturacion"),
    ],
    "Miravia": [
        ("marketplace_growth", '(Miravia OR miravia.es) (marketplace OR España OR marcas OR compradores OR ventas)', "Miravia España marketplace marcas"),
        ("promo_campaigns", '(Miravia OR miravia.es) (ofertas OR "Black Friday" OR descuentos OR cupones OR rebajas) España', "Miravia España ofertas cupones"),
        ("sellers_ecosystem", '(Miravia OR miravia.es) (vendedores OR pymes OR comisiones OR Alibaba OR logística) España', "Miravia España vendedores pymes"),
        ("beauty_fashion", '(Miravia OR miravia.es) (moda OR belleza OR influencers OR envíos OR app) España', "Miravia España moda belleza"),
        ("competition_strategy", '(Miravia OR miravia.es) (Amazon OR Shein OR Temu OR "TikTok Shop" OR crecimiento) España', "Miravia competencia ecommerce España"),
    ],
    "Vinted": [
        ("secondhand_growth", '(Vinted OR vinted.es) ("segunda mano" OR moda OR España OR compradores OR plataforma)', "Vinted España segunda mano"),
        ("fees_shipping", '(Vinted OR vinted.es) (envíos OR comisiones OR verificación OR devoluciones OR paquetería) España', "Vinted España envios comisiones"),
        ("safety_fraud", '(Vinted OR vinted.es) (seguridad OR fraude OR OCU OR FACUA OR reembolso) España', "Vinted España seguridad fraude"),
        ("category_expansion", '(Vinted OR vinted.es) (electrónica OR lujo OR artículos OR marketplace OR app) España', "Vinted España marketplace electronica"),
        ("regulation_tax", '(Vinted OR vinted.es) (Hacienda OR DAC7 OR impuestos OR vendedores OR regulación) España', "Vinted España Hacienda DAC7"),
    ],
    "SHEIN": [
        ("fashion_stores", '(Shein OR SHEIN) (España OR moda OR tienda OR ofertas OR "Black Friday")', "Shein España moda ofertas"),
        ("regulation_customs", '(Shein OR SHEIN) (aduanas OR Consumo OR OCU OR regulación OR envíos) España', "Shein España aduanas regulación"),
        ("marketplace_brands", '(Shein OR SHEIN) (marketplace OR vendedores OR marcas OR Europa OR competencia) España', "Shein España marketplace vendedores"),
        ("logistics_delivery", '(Shein OR SHEIN) (envíos OR entregas OR devoluciones OR paquetería OR logística) España', "Shein España envios devoluciones"),
        ("eu_compliance", '(Shein OR SHEIN) (UE OR seguridad OR DSA OR aranceles OR calidad) España', "Shein Europa aranceles DSA"),
    ],
    "TEMU": [
        ("growth_promo", '(Temu OR TEMU) (España OR compras OR ofertas OR envíos OR usuarios)', "Temu España compras ofertas"),
        ("regulation_safety", '(Temu OR TEMU) (OCU OR Consumo OR aduanas OR seguridad OR aranceles) España', "Temu España consumo aduanas"),
        ("local_sellers", '(Temu OR TEMU) (vendedores OR almacenes OR Europa OR local OR marketplace) España', "Temu España vendedores locales"),
        ("logistics_customs", '(Temu OR TEMU) (paquetería OR envíos OR tasas OR Bruselas OR importación) España', "Temu España paquetes tasas"),
        ("market_share", '(Temu OR TEMU) (descargas OR cuota OR Amazon OR AliExpress OR consumidores) España', "Temu España cuota consumidores"),
        ("product_quality", '(Temu OR TEMU) (FACUA OR calidad OR devoluciones OR fraude OR reseñas) España', "Temu España devoluciones FACUA"),
    ],
    "TikTok Shop": [
        ("social_commerce", '("TikTok Shop") (España OR lanzamiento OR vendedores OR "live shopping" OR ventas)', "TikTok Shop España ventas"),
        ("service_creators", '("TikTok Shop") (creadores OR envíos OR reembolsos OR clientes) España', "TikTok Shop España creadores envíos"),
        ("brands_retailers", '("TikTok Shop") (marcas OR pymes OR tiendas OR belleza OR moda) España', "TikTok Shop España marcas"),
        ("logistics_fulfillment", '("TikTok Shop") (logística OR paquetería OR entregas OR almacén OR comisiones) España', "TikTok Shop España logistica"),
        ("promo_campaigns", '("TikTok Shop") (descuentos OR ofertas OR "Black Friday" OR directos OR compras) España', "TikTok Shop España ofertas"),
        ("regulation_eu", '("TikTok Shop") (consumo OR DSA OR UE OR seguridad OR regulación) España', "TikTok Shop España regulacion"),
    ],
    "Instagram": [
        ("social_commerce", '("Instagram Shopping" OR "Instagram Shop") (España OR ecommerce OR compras OR marcas)', "Instagram Shopping España ecommerce"),
        ("meta_commerce", '("Meta commerce" OR "Instagram business") (España OR tiendas OR pymes OR anuncios)', "Meta commerce España pymes"),
        ("creators_dtc", '(Instagram) (creadores OR influencers OR compras OR marcas OR DTC) España', "Instagram creadores compras España"),
        ("social_shopping_trust", '(Instagram) ("comercio social" OR estafas OR pagos OR tiendas OR compradores) España', "Instagram comercio social España"),
    ],
}
SPAIN_FOCUSED_PLATFORM_QUERIES["Temu"] = SPAIN_FOCUSED_PLATFORM_QUERIES["TEMU"]
SPAIN_FOCUSED_PLATFORM_QUERIES["Shein"] = SPAIN_FOCUSED_PLATFORM_QUERIES["SHEIN"]
SPAIN_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = SPAIN_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
SPAIN_FOCUSED_PLATFORM_QUERIES["INS-DTC（Instagram Shopping）"] = SPAIN_FOCUSED_PLATFORM_QUERIES["Instagram"]
SPAIN_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(Amazon OR AliExpress OR Shein OR Temu) ("comercio electrónico" OR CNMC OR informe OR ranking) España', "comercio electrónico España informe CNMC"),
    ("ranking_logistics_consumer", '(Correos OR SEUR OR Amazon OR OCU) (paquetería OR devoluciones OR consumidores OR compras) España', "España comercio electrónico paquetería OCU"),
    ("ranking_promo_campaigns", '(Amazon OR "El Corte Inglés" OR Miravia OR Shein) ("Black Friday" OR rebajas OR Navidad OR gasto) España', "Black Friday ecommerce España gasto"),
    ("ranking_customs_tariffs", '(Temu OR Shein OR AliExpress OR Miravia) (aduanas OR aranceles OR UE OR Bruselas OR importación) España', "ecommerce España aduanas aranceles UE"),
    ("ranking_consumer_rights", '(Amazon OR Vinted OR Temu OR FACUA) (OCU OR FACUA OR Consumo OR garantías OR reclamaciones) España', "comercio electronico España OCU FACUA"),
    ("ranking_social_payments", '("TikTok Shop" OR Instagram OR Bizum OR Vinted) ("social commerce" OR pagos OR compradores OR pymes) España', "social commerce pagos España"),
]

ITALY_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("promo_deals", '(Amazon OR "Amazon Italia" OR Amazon.it) (offerte OR Prime OR "Black Friday" OR sconti)', "Amazon Italia offerte Prime Black Friday"),
        ("logistics_returns", '(Amazon OR "Amazon Italia" OR Amazon.it) (consegne OR consegna OR spedizioni OR resi OR rimborso)', "Amazon Italia consegne spedizioni resi"),
        ("regulation_market", '(Amazon OR "Amazon Italia") (AGCM OR Antitrust OR consumatori OR dazi)', "Amazon Italia AGCM antitrust consumatori"),
    ],
    "eBay": [
        ("marketplace_delivery", '(eBay OR "eBay Italia" OR eBay.it) (spedizione OR venditori OR commissioni OR pagamenti)', "eBay Italia spedizione venditori commissioni"),
        ("promo_trust", '(eBay OR "eBay Italia") (sconti OR garanzie OR resi OR truffe)', "eBay Italia sconti garanzie resi"),
    ],
    "SHEIN": [
        ("fashion_retail", '(Shein OR SHEIN) (Italia OR moda OR sconti OR consegne OR vendite)', "Shein Italia moda sconti consegne"),
        ("regulation_safety", '(Shein OR SHEIN) (AGCM OR dogane OR sicurezza OR Europa)', "Shein Italia AGCM dogane sicurezza"),
    ],
    "TEMU": [
        ("growth_shopping", '(Temu OR TEMU) (Italia OR acquisti OR offerte OR consegne OR utenti)', "Temu Italia acquisti offerte consegne"),
        ("regulation_safety", '(Temu OR TEMU) (AGCM OR Europa OR sicurezza OR dogane OR "tutela consumatori")', "Temu Italia AGCM sicurezza dogane"),
    ],
    "TTS": [
        ("social_commerce", '("TikTok Shop") (Italia OR "live shopping" OR venditori OR "social commerce" OR consegne)', "TikTok Shop Italia live shopping venditori"),
        ("safety_regulation", '("TikTok Shop") (Italia OR sicurezza OR AGCM OR consumatori)', "TikTok Shop Italia sicurezza consumatori"),
    ],
    "IG": [
        ("social_commerce", '("Instagram Shopping" OR "Instagram Shop" OR "shopping su Instagram") (Italia OR "creator shop" OR vendite)', "Instagram Shopping Italia social commerce"),
        ("creator_commerce", '("Meta commerce" OR "Instagram business") (Italia OR vendite OR ecommerce OR creator)', "Instagram business Italia ecommerce creator"),
    ],
}
for _alias_k, _alias_v in [("Temu", "TEMU"), ("Shein", "SHEIN"), ("TikTok Shop", "TTS"), ("TikTok/TikTok Shop", "TTS"), ("Instagram", "IG")]:
    ITALY_FOCUSED_PLATFORM_QUERIES[_alias_k] = ITALY_FOCUSED_PLATFORM_QUERIES[_alias_v]
ITALY_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(Amazon OR eBay OR Temu OR Shein) (ecommerce OR Osservatorio OR "quota di mercato" OR consumatori) Italia', "ecommerce Italia Osservatorio consumatori"),
    ("ranking_logistics_consumer", '("Poste Italiane" OR BRT OR Amazon OR Codacons) (consegne OR pacchi OR resi OR antitrust) Italia', "Italia consegne pacchi AGCM ecommerce"),
]

GB_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("general_uk", '(Amazon OR "Amazon UK" OR "Amazon.co.uk") UK retail', "Amazon UK"),
        ("promo_deals", '(Amazon OR "Amazon UK" OR "Amazon.co.uk") (Prime OR "Black Friday" OR discounts OR deals) UK', "Amazon UK Prime"),
        ("logistics_returns", '(Amazon OR "Amazon UK") (delivery OR shipping OR returns OR refunds OR Evri) UK', "Amazon UK delivery"),
        ("regulation_trust", '(Amazon OR "Amazon UK") (CMA OR FTC OR "Trading Standards" OR counterfeit) UK', "Amazon UK CMA"),
        ("sellers_fees", '(Amazon OR "Amazon UK") (sellers OR FBA OR marketplace OR fees) UK', "Amazon UK sellers"),
        ("customer_complaints", '(Amazon OR "Amazon UK") (complaints OR reviews OR scam OR refunds) UK', "Amazon UK complaints"),
        ("ai_shopping", '(Amazon OR "Amazon UK") (Rufus OR "AI shopping" OR personalization OR grocery) UK', "Amazon UK AI shopping"),
    ],
    "Argos": [
        ("general_uk", '(Argos) UK retail Sainsbury', "Argos UK"),
        ("promo_sales", '(Argos) (sales OR deals OR "Black Friday" OR discounts OR Nectar) UK', "Argos UK sales"),
        ("retail_delivery", '(Argos) (delivery OR "click and collect" OR Sainsbury OR fulfillment) UK', "Argos click collect"),
        ("customer_service", '(Argos) (refunds OR returns OR stock OR complaints OR recall) UK', "Argos UK returns"),
        ("earnings_growth", '(Argos) (Sainsbury OR sales OR retail OR stores OR growth) UK', "Argos Sainsbury retail"),
    ],
    "Currys": [
        ("general_uk", '(Currys) UK retail electronics', "Currys UK"),
        ("promo_sales", '(Currys) (sales OR revenue OR "Black Friday" OR profit OR growth) UK', "Currys UK sales"),
        ("retail_delivery", '(Currys) (delivery OR ecommerce OR mobile OR appliances OR stores) UK', "Currys UK delivery"),
        ("customer_service", '(Currys) (returns OR warranty OR customer OR repairs OR complaints) UK', "Currys customer warranty"),
        ("earnings_retail", '(Currys) (retail OR profit OR shares OR results OR shoppers) UK', "Currys retail results"),
    ],
    "eBay": [
        ("general_uk", '(eBay OR "eBay UK") UK marketplace', "eBay UK"),
        ("marketplace_uk", '(eBay OR "eBay UK") (sellers OR fees OR delivery OR "buyer protection") UK', "eBay UK sellers"),
        ("seller_fees", '(eBay OR "eBay UK") (fees OR private OR pricing OR Vinted) UK', "eBay UK fees"),
        ("buyer_protection", '(eBay OR "eBay UK") ("buyer protection" OR escrow OR authentication OR disputes) UK', "eBay buyer protection"),
        ("logistics_delivery", '(eBay OR "eBay UK") ("Simple Delivery" OR Evri OR "Royal Mail" OR postage) UK', "eBay UK delivery"),
        ("trends_recommerce", '(eBay OR "eBay UK") ("live shopping" OR refurbished OR returns) UK', "eBay UK refurbished"),
    ],
    "SHEIN": [
        ("general_uk", '(Shein OR SHEIN) UK fashion', "Shein UK"),
        ("uk_retail", '(Shein OR SHEIN) (IPO OR fashion OR sales OR "de minimis" OR UK) UK', "Shein UK retail"),
        ("ipo_listing", '(Shein OR SHEIN) (London OR FCA OR IPO OR listing) UK', "Shein UK IPO"),
        ("safety_regulation", '(Shein OR SHEIN) (customs OR HMRC OR CMA OR counterfeit) UK', "Shein UK customs"),
        ("complaints_safety", '(Shein OR SHEIN) (recall OR "product safety" OR complaints OR workers) UK', "Shein UK complaints"),
    ],
    "TEMU": [
        ("general_uk", '(Temu OR TEMU) UK ecommerce', "Temu UK"),
        ("uk_growth", '(Temu OR TEMU) (UK OR shoppers OR delivery OR app OR deals) Britain', "Temu UK shoppers"),
        ("safety_customs", '(Temu OR TEMU) (HMRC OR customs OR "product safety" OR "Which?") UK', "Temu UK safety"),
        ("tax_tariff", '(Temu OR TEMU) (tax OR "low value" OR import OR customs OR "de minimis") UK', "Temu UK customs"),
        ("sellers_delivery", '(Temu OR TEMU) (sellers OR local OR warehouses OR delivery) UK', "Temu UK delivery"),
    ],
    "TikTok Shop": [
        ("general_uk", '("TikTok Shop") UK commerce', "TikTok Shop UK"),
        ("social_commerce", '("TikTok Shop") (UK OR "live shopping" OR sellers OR sales OR delivery)', "TikTok Shop sales"),
        ("sellers_brands", '("TikTok Shop") (sellers OR brands OR creators OR merchants) UK', "TikTok Shop sellers"),
        ("live_events", '("TikTok Shop") (livestream OR "Black Friday" OR Superbrand) UK', "TikTok Shop live"),
        ("logistics_delivery", '("TikTok Shop") (delivery OR fulfilment OR returns OR warehouses) UK', "TikTok Shop delivery"),
        ("compliance_trust", '("TikTok Shop") (CMA OR counterfeit OR refunds OR safety) UK', "TikTok Shop safety"),
    ],
    "Instagram": [
        ("general_uk", '("Instagram Shopping" OR "Instagram Shop") UK', "Instagram Shopping UK"),
        ("meta_commerce", '("Meta commerce" OR "Instagram business") (UK OR ecommerce OR shopping OR creators)', "Instagram business UK"),
        ("social_commerce", '("Instagram Shopping" OR "Instagram Shop") (UK OR retailers OR creators OR checkout)', "Meta commerce UK"),
        ("creators_dtc", '(Instagram) (creators OR brands OR checkout OR shops) UK', "Instagram creators UK"),
        ("meta_ads_ai", '("Meta" OR Instagram) (ads OR "AI shopping" OR "social commerce") UK', "Instagram ads shopping UK"),
    ],
    "Whatnot": [
        ("general_uk", '(Whatnot) UK auctions livestream', "Whatnot UK"),
        ("live_shopping", '(Whatnot) (UK OR auctions OR livestream OR sellers OR buyers)', "Whatnot UK sellers"),
        ("collectibles_cards", '(Whatnot) (cards OR collectibles OR fashion OR sneakers) UK', "Whatnot UK auctions"),
        ("funding_growth", '(Whatnot) (growth OR funding OR London OR marketplace) UK', "Whatnot UK growth"),
    ],
}
GB_FOCUSED_PLATFORM_QUERIES["Temu"] = GB_FOCUSED_PLATFORM_QUERIES["TEMU"]
GB_FOCUSED_PLATFORM_QUERIES["Shein"] = GB_FOCUSED_PLATFORM_QUERIES["SHEIN"]
GB_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = GB_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
GB_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_share", '(Amazon OR Argos OR eBay OR Temu OR Shein) ("online retail" OR IMRG OR "market share" OR shoppers) UK', "UK ecommerce IMRG"),
    ("ranking_logistics_reg", '("Royal Mail" OR Evri OR DPD OR "Which?") (delivery OR parcel OR refund OR scam) UK ecommerce', "UK retail delivery"),
    ("ranking_black_friday", '(Amazon OR Argos OR Currys OR John OR eBay) ("Black Friday" OR sales OR spending) UK', "UK online sales"),
    ("ranking_parcel_evri", '("Royal Mail" OR Evri OR DPD OR Yodel) (parcels OR delivery OR strikes OR complaints) UK', "UK parcel Evri"),
    ("ranking_consumer_which", '("Which?" OR CMA OR "Trading Standards") (online OR marketplace OR refund OR counterfeit) UK', "UK consumer Which"),
    ("ranking_social_commerce", '("TikTok Shop" OR Instagram OR Whatnot) ("social commerce" OR live OR shoppers) UK', "UK social commerce"),
]

NL_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "bol": [
        ("core_logistics", '(bol OR "bol.com") (bezorging OR pakket OR retour OR Ahold OR bezorgers)', "bol.com bezorging pakket retour Nederland"),
        ("market_seller", '(bol OR "bol.com") (verkopers OR omzet OR abonnement OR Select OR klantenservice)', "bol.com omzet verkopers klantenservice"),
    ],
    "Amazon": [
        ("nl_market", '(Amazon OR "Amazon Nederland" OR Amazon.nl) (bezorging OR Prime OR korting OR webshop)', "Amazon Nederland bezorging Prime webshop"),
        ("nl_regulation", '(Amazon OR Amazon.nl) (Nederland OR verkopers OR PostNL OR retouren)', "Amazon Nederland verkopers retouren"),
    ],
    "Coolblue": [
        ("nl_service", '(Coolblue) (bezorging OR klantenservice OR omzet OR winkels OR retour)', "Coolblue bezorging klantenservice omzet"),
        ("nl_expansion", '(Coolblue) (webshop OR bezorgers OR energie OR uitbreiding OR groei)', "Coolblue webshop groei uitbreiding"),
    ],
    "Zalando": [
        ("nl_fashion", '(Zalando) (Nederland OR bezorging OR retour OR mode OR AI)', "Zalando Nederland bezorging retour mode"),
    ],
    "Marktplaats": [
        ("nl_c2c", '(Marktplaats) (oplichting OR kopersbescherming OR verzending OR adverteren)', "Marktplaats kopersbescherming verzending Nederland"),
    ],
    "TEMU": [
        ("nl_policy", '(Temu OR TEMU) (Nederland OR douane OR veiligheid OR ACM OR goedkoop)', "Temu Nederland douane veiligheid ACM"),
        ("nl_growth", '(Temu OR TEMU) (webshop OR pakket OR PostNL OR consumenten) Nederland', "Temu Nederland webshop pakket consumenten"),
    ],
    "SHEIN": [
        ("nl_policy", '(Shein OR SHEIN) (Nederland OR douane OR duurzaamheid OR online)', "Shein Nederland douane duurzaamheid"),
    ],
    "AliExpress": [
        ("nl_customs", '(AliExpress) (Nederland OR pakketten OR PostNL OR invoerrechten OR BTW)', "AliExpress Nederland pakketten PostNL BTW"),
    ],
}
NL_FOCUSED_PLATFORM_QUERIES["Temu"] = NL_FOCUSED_PLATFORM_QUERIES["TEMU"]
NL_FOCUSED_PLATFORM_QUERIES["Shein"] = NL_FOCUSED_PLATFORM_QUERIES["SHEIN"]
NL_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_nl", '(bol OR Coolblue OR Amazon OR Zalando OR Temu) (webshop OR omzet OR Thuiswinkel OR onderzoek) Nederland', "webshop onderzoek Thuiswinkel Nederland"),
    ("ranking_logistics_nl", '(PostNL OR DHL OR ACM OR Consumentenbond) (pakket OR bezorging OR vertraging OR nepreviews) Nederland', "PostNL pakket bezorging Nederland"),
]

PL_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Allegro": [
        ("logistics_smart", '(Allegro) (InPost OR dostawa OR paczkomat OR Smart OR opóźnienia)', "Allegro InPost dostawa paczkomat Smart"),
        ("market_sellers", '(Allegro) (sprzedawcy OR prowizje OR UOKiK OR przychody OR reklamacje)', "Allegro sprzedawcy prowizje przychody UOKiK"),
    ],
    "Amazon": [
        ("pl_market", '(Amazon OR Amazon.pl) (Polska OR dostawa OR Prime OR sprzedawcy)', "Amazon Polska dostawa Prime sprzedawcy"),
        ("pl_logistics", '(Amazon OR Amazon.pl) (logistyka OR magazyn OR paczki OR promocje) Polska', "Amazon Polska logistyka promocje"),
    ],
    "TEMU": [
        ("pl_policy", '(Temu OR TEMU) (Polska OR UOKiK OR cło OR paczki OR zakupy)', "Temu Polska UOKiK paczki zakupy"),
        ("pl_market", '(Temu OR TEMU) (InPost OR dostawa OR handel OR klienci) Polska', "Temu Polska InPost dostawa klienci"),
    ],
    "AliExpress": [
        ("pl_delivery", '(AliExpress) (Polska OR InPost OR dostawa OR cło OR paczkomat)', "AliExpress Polska InPost dostawa paczkomat"),
    ],
    "SHEIN": [
        ("pl_fashion", '(Shein OR SHEIN) (Polska OR UOKiK OR zakupy OR moda OR zwroty)', "Shein Polska UOKiK zakupy moda"),
    ],
    "Zalando": [
        ("pl_fashion", '(Zalando) (Polska OR dostawa OR zwroty OR wyprzedaż)', "Zalando Polska dostawa zwroty"),
    ],
    "Empik": [
        ("pl_retail", '(Empik) (dostawa OR marketplace OR zakupy OR promocje OR zwroty)', "Empik marketplace zakupy dostawa Polska"),
    ],
    "OLX": [
        ("pl_c2c", '(OLX) (Przesyłki OR oszustwo OR UOKiK OR bezpieczeństwo)', "OLX przesyłki bezpieczeństwo Polska"),
    ],
}
PL_FOCUSED_PLATFORM_QUERIES["Temu"] = PL_FOCUSED_PLATFORM_QUERIES["TEMU"]
PL_FOCUSED_PLATFORM_QUERIES["Shein"] = PL_FOCUSED_PLATFORM_QUERIES["SHEIN"]
PL_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_pl", '(Allegro OR Temu OR Shopee OR AliExpress OR Amazon) (raport OR Gemius OR "e-commerce" OR udział) Polska', "raport ecommerce Polska Allegro"),
    ("ranking_logistics_pl", '(InPost OR "Poczta Polska" OR UOKiK) (paczki OR dostawa OR kara OR konsumenci) Polska', "InPost paczkomaty dostawa Polska"),
]

MY_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Shopee": [
        ("promo_policy", '(Shopee OR "Shopee Malaysia") (fee OR shipping OR voucher OR "11.11" OR sellers) Malaysia', "Shopee Malaysia shipping fee"),
        ("logistics_service", '(Shopee OR "Shopee Malaysia") (delivery OR refund OR scam OR complaints OR SPX) Malaysia', "Shopee Malaysia delivery refund"),
        ("bnpl_pay", '(Shopee OR SPayLater) (BNPL OR payment OR seller OR Malaysia)', "Shopee Malaysia SPayLater seller"),
    ],
    "Lazada": [
        ("my_ecommerce", '(Lazada OR "Lazada Malaysia") (delivery OR promo OR sellers OR LazMall OR refund) Malaysia', "Lazada Malaysia delivery promo"),
        ("my_market", '(Lazada OR "Lazada Malaysia") (sale OR LazPayLater OR logistics OR shoppers) Malaysia', "Lazada Malaysia sale shoppers"),
    ],
    "TikTok Shop": [
        ("social_commerce", '("TikTok Shop") (Malaysia OR live OR sellers OR KPDN OR affiliate)', "TikTok Shop Malaysia live sellers"),
        ("delivery_growth", '("TikTok Shop") (delivery OR commission OR shoppers OR Malaysia)', "TikTok Shop Malaysia delivery shoppers"),
    ],
    "Taobao": [
        ("my_crossborder", '(Taobao) (Malaysia OR shipping OR ringgit OR free OR logistics)', "Taobao Malaysia shipping ringgit"),
    ],
    "Instagram Shop": [
        ("my_social", '("Instagram Shop" OR "Instagram Shopping") Malaysia ecommerce sellers', "Instagram Shop Malaysia ecommerce"),
    ],
    "Facebook Shop": [
        ("my_social", '("Facebook Marketplace" OR "Facebook Shop") (scam OR sellers OR Malaysia)', "Facebook Marketplace Malaysia sellers"),
    ],
    "Zalora": [
        ("my_fashion", '(Zalora) (Malaysia OR fashion OR delivery OR returns OR sale)', "Zalora Malaysia fashion delivery"),
    ],
    "PG Mall": [
        ("my_local", '("PG Mall" OR PGMall) Malaysia ecommerce sellers delivery', "PG Mall Malaysia ecommerce"),
    ],
    "TEMU": [
        ("my_customs", '(Temu OR TEMU) (Malaysia OR KPDN OR "low value goods" OR customs OR shopping)', "Temu Malaysia KPDN customs"),
    ],
    "Tokopedia": [
        ("my_regional", '(Tokopedia) (Malaysia OR Shopee OR TikTok OR ecommerce)', "Tokopedia Malaysia ecommerce"),
    ],
}
MY_FOCUSED_PLATFORM_QUERIES["Temu"] = MY_FOCUSED_PLATFORM_QUERIES["TEMU"]
MY_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = MY_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
MY_FOCUSED_PLATFORM_QUERIES["Instagram"] = MY_FOCUSED_PLATFORM_QUERIES["Instagram Shop"]
MY_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_my", '(Shopee OR Lazada OR "TikTok Shop" OR Temu) (ecommerce OR Malaysia OR "market share" OR KPDN)', "Malaysia ecommerce Shopee Lazada"),
    ("ranking_logistics_my", '("Pos Laju" OR "J&T Express" OR "Ninja Van") (delivery OR parcel OR flood OR kelewatan) Malaysia', "Malaysia delivery courier Pos Laju"),
]

SG_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Shopee": [
        ("sg_delivery", '(Shopee OR "Shopee Singapore") (delivery OR "same-day" OR refund OR fees OR "11.11") Singapore', "Shopee Singapore delivery refund"),
        ("sg_safety", '(Shopee OR "Shopee Singapore") (scam OR "Safety Ratings" OR CASE OR counterfeit) Singapore', "Shopee Singapore scam safety"),
    ],
    "Lazada": [
        ("sg_ecommerce", '(Lazada OR "Lazada Singapore") (delivery OR RedMart OR voucher OR sellers OR refund) Singapore', "Lazada Singapore RedMart delivery"),
        ("sg_trends", '(Lazada OR "Lazada Singapore") (AI OR shoppers OR sale OR Singapore)', "Lazada Singapore sale shoppers"),
    ],
    "Amazon": [
        ("sg_prime", '(Amazon OR "Amazon Singapore" OR Amazon.sg) (Prime OR delivery OR deals OR sellers) Singapore', "Amazon Singapore Prime delivery"),
    ],
    "TikTok Shop": [
        ("sg_live", '("TikTok Shop") (Singapore OR live OR sellers OR delivery OR scam)', "TikTok Shop Singapore live sellers"),
    ],
    "Taobao": [
        ("sg_crossborder", '(Taobao) (Singapore OR shipping OR GST OR English OR Shopee)', "Taobao Singapore shipping GST"),
    ],
}
SG_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = SG_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
SG_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_sg", '(Shopee OR Lazada OR Amazon OR "TikTok Shop" OR Taobao) (Singapore OR ecommerce OR GST OR CASE)', "Singapore ecommerce Shopee Lazada"),
    ("ranking_safety_logistics", '(SingPost OR "Ninja Van" OR "Singapore Police") (parcel OR delivery OR ecommerce OR scam) Singapore', "SingPost Singapore parcel scam"),
]

VN_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Shopee": [
        ("vn_fee_delivery", '(Shopee) ("Việt Nam" OR "phí sàn" OR "giao hàng" OR "trả hàng" OR "giảm giá")', "Shopee Viet Nam giao hang phi san"),
        ("vn_policy", '(Shopee) ("Bộ Công Thương" OR thuế OR "hàng giả" OR livestream)', "Shopee Viet Nam hang gia thue"),
    ],
    "TikTok Shop": [
        ("vn_social", '("TikTok Shop") ("Việt Nam" OR livestream OR "phí sàn" OR "giao hàng" OR "báo cáo")', "TikTok Shop Viet Nam livestream phi san"),
        ("vn_growth", '("TikTok Shop") ("Việt Nam" OR "doanh thu" OR Shopee OR "người bán")', "TikTok Shop Viet Nam doanh thu Shopee"),
    ],
    "Lazada": [
        ("vn_ecommerce", '(Lazada) ("Việt Nam" OR "giao hàng" OR hoàn OR "khuyến mãi" OR thị)', "Lazada Viet Nam giao hang khuyen mai"),
    ],
    "TIKI.VN": [
        ("vn_tiki", '(Tiki OR TikiNow) ("Việt Nam" OR "giao hàng" OR "thị phần" OR hoàn OR sách)', "Tiki Viet Nam giao hang thi phan"),
    ],
    "SENDO.VN": [
        ("vn_sendo", '(Sendo) ("Việt Nam" OR "giao hàng" OR "thương mại điện tử")', "Sendo Viet Nam thuong mai dien tu"),
    ],
    "SHEIN": [
        ("vn_fashion", '(Shein OR SHEIN) ("Việt Nam" OR "thuế" OR "hải quan" OR thời OR mua)', "Shein Viet Nam hai quan thue"),
    ],
    "Instagram Shop": [
        ("vn_social", '("Instagram Shop" OR Instagram) ("Việt Nam" OR "bán hàng" OR "thương mại điện tử")', "Instagram Viet Nam ban hang online"),
    ],
    "Facebook Shop": [
        ("vn_social", '("Facebook Marketplace" OR Facebook) ("Việt Nam" OR "lừa đảo" OR livestream OR "bán hàng")', "Facebook Marketplace Viet Nam livestream"),
    ],
    "Tokopedia": [
        ("vn_regional", '(Tokopedia) (Shopee OR "TikTok Shop" OR "Việt Nam" OR "Đông Nam Á")', "Tokopedia Shopee TikTok Shop"),
    ],
}
VN_FOCUSED_PLATFORM_QUERIES["Shein"] = VN_FOCUSED_PLATFORM_QUERIES["SHEIN"]
VN_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = VN_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
VN_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_vn", '(Shopee OR "TikTok Shop" OR Lazada OR Tiki) ("thị phần" OR "báo cáo" OR Metric OR "doanh thu") "Việt Nam"', "thi phan thuong mai dien tu Viet Nam Metric"),
    ("ranking_customs_logistics", '("Giao Hàng Nhanh" OR "Viettel Post" OR "Bộ Công Thương") ("hàng giả" OR thuế OR "giao hàng") "Việt Nam"', "giao hang Viet Nam thuong mai dien tu"),
]

AU_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Amazon": [
        ("au_delivery", '(Amazon OR "Amazon Australia" OR Amazon.com.au) (Prime OR delivery OR warehouse OR "Black Friday") Australia', "Amazon Australia Prime delivery"),
        ("au_trust", '(Amazon OR "Amazon Australia") (ACCC OR recall OR counterfeit OR returns) Australia', "Amazon Australia ACCC returns"),
    ],
    "eBay": [
        ("au_marketplace", '(eBay OR "eBay Australia") (Australia OR fees OR sellers OR delivery OR Plus)', "eBay Australia delivery fees"),
    ],
    "TEMU": [
        ("au_safety", '(Temu OR TEMU) (Australia OR ACCC OR CHOICE OR "product safety" OR scam)', "Temu Australia ACCC CHOICE safety"),
    ],
    "SHEIN": [
        ("au_retail", '(Shein OR SHEIN) (Australia OR ACCC OR fashion OR GST OR return)', "Shein Australia fashion ACCC"),
    ],
    "TikTok Shop": [
        ("au_launch", '("TikTok Shop") (Australia OR Aussie OR sellers OR livestream OR retail)', "TikTok Shop Australia retail"),
    ],
    "Kmart": [
        ("au_kmart", '(Kmart) (Australia OR online OR delivery OR recall OR Anko)', "Kmart Australia online recall"),
    ],
    "JB Hi-Fi": [
        ("au_jbhifi", '("JB Hi-Fi" OR "JB HiFi") (Australia OR online OR delivery OR sales OR marketplace)', "JB Hi-Fi Australia online sales"),
    ],
}
AU_FOCUSED_PLATFORM_QUERIES["Temu"] = AU_FOCUSED_PLATFORM_QUERIES["TEMU"]
AU_FOCUSED_PLATFORM_QUERIES["Shein"] = AU_FOCUSED_PLATFORM_QUERIES["SHEIN"]
AU_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = AU_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
AU_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_au", '(Amazon OR eBay OR Kmart OR Temu OR Shein) (ecommerce OR "online shopping" OR ACCC OR AusPost) Australia', "Australia ecommerce online shopping ACCC"),
    ("ranking_logistics_au", '("Australia Post" OR AusPost OR StarTrack OR CHOICE) (parcel OR delivery OR delay OR refund) Australia', "Australia Post parcel delivery"),
]

TR_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Trendyol": [
        ("tr_delivery_promo", '(Trendyol) (kargo OR teslimat OR indirim OR "Efsane Cuma" OR "Trendyol Express")', "Trendyol kargo teslimat Efsane Cuma"),
        ("tr_regulation", '(Trendyol) ("Rekabet Kurumu" OR "Ticaret Bakanlığı" OR satıcı OR iade OR ceza)', "Trendyol Rekabet Kurumu satıcı iade"),
    ],
    "Hepsiburada": [
        ("tr_ecommerce", '(Hepsiburada) (kargo OR teslimat OR Kaspi OR HepsiJet OR indirim OR ciro)', "Hepsiburada kargo HepsiJet indirim ciro"),
        ("tr_sellers", '(Hepsiburada) (satıcı OR pazaryeri OR komisyon OR iade OR Türkiye)', "Hepsiburada pazaryeri satıcı iade"),
    ],
    "Amazon": [
        ("tr_amazon", '(Amazon OR Amazon.com.tr) (Türkiye OR Prime OR kargo OR gümrük OR indirim)', "Amazon Türkiye Prime kargo indirim"),
    ],
    "n11": [
        ("tr_n11", '(n11 OR n11.com) (e-ticaret OR indirim OR satıcı OR kargo OR kampanya)', "n11 e-ticaret kampanya satıcı"),
    ],
    "Çiçeksepeti": [
        ("tr_cicek", '(Çiçeksepeti OR Ciceksepeti) (sipariş OR teslimat OR iade OR kampanya)', "Çiçeksepeti teslimat sipariş kampanya"),
    ],
    "Pazarama": [
        ("tr_pazarama", '(Pazarama) (e-ticaret OR indirim OR kampanya OR alışveriş)', "Pazarama e-ticaret kampanya alışveriş"),
    ],
    "AliExpress": [
        ("tr_customs", '(AliExpress) (Türkiye OR "gümrük vergisi" OR sınır OR sipariş OR kargo)', "AliExpress Türkiye gümrük kargo"),
    ],
}
TR_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_tr", '(Trendyol OR Hepsiburada OR Amazon OR n11) (e-ticaret OR "pazar payı" OR rapor OR "Ticaret Bakanlığı") Türkiye', "Türkiye e-ticaret raporu Trendyol Hepsiburada"),
    ("ranking_logistics_reg_tr", '("Yurtiçi Kargo" OR "Aras Kargo" OR "Rekabet Kurumu") (kargo OR gümrük OR gecikme OR ceza) Türkiye', "Türkiye kargo teslimat e-ticaret"),
]

CN_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Taobao": [
        ("cn_taobao", '(淘宝 OR 淘天) (快递 OR 运费 OR 仅退款 OR 商家 OR 双11 OR 消费)', "淘宝 快递 物流 仅退款"),
        ("cn_service", '(淘宝) (体验 OR 会员 OR 88VIP OR 物流 OR 售后)', "淘宝 88VIP 物流 售后"),
    ],
    "Tmall": [
        ("cn_tmall", '(天猫) (双11 OR 618 OR 品质 OR 退货 OR 旗舰店 OR 销量)', "天猫 双11 退货 销量"),
    ],
    "JD": [
        ("cn_jd", '(京东 OR 京东物流) (快递 OR 次日达 OR 售后 OR 以旧换新 OR 618)', "京东 快递 次日达 售后"),
        ("cn_policy", '(京东) (百亿补贴 OR 商家 OR 采销 OR 投诉 OR 财报)', "京东 百亿补贴 投诉"),
    ],
    "Pinduoduo": [
        ("cn_pdd", '(拼多多) (百亿补贴 OR 仅退款 OR 商家 OR 假货 OR 财报)', "拼多多 仅退款 商家"),
    ],
    "Douyin": [
        ("cn_douyin", '(抖音电商 OR 抖音商城 OR 抖音) (直播带货 OR 退货率 OR 货架电商 OR 商家 OR 监管)', "抖音电商 直播带货 退货率"),
    ],
    "Kuaishou": [
        ("cn_kuaishou", '(快手电商 OR 快手) (直播带货 OR 假货 OR 投诉 OR 补贴 OR 消费)', "快手电商 直播带货 投诉"),
    ],
    "Xiaohongshu": [
        ("cn_xhs", '(小红书) (电商 OR 买手 OR 种草 OR 退货 OR 虚假宣传)', "小红书 电商 退货"),
    ],
}
CN_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_cn", '(淘宝 OR 京东 OR 拼多多 OR 抖音电商) (市场份额 OR 双11 OR 618 OR 电商报告 OR 消费体验)', "淘宝 京东 拼多多 双11"),
    ("ranking_logistics_reg_cn", '(顺丰 OR 菜鸟 OR 中通 OR 市场监管总局 OR 黑猫投诉) (快递 OR 延误 OR 假货 OR 仅退款)', "快递 物流 电商 投诉 监管"),
]

ID_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Shopee": [
        ("id_logistics_promo", '(Shopee) (Indonesia OR ongkir OR pengiriman OR Harbolnas OR "biaya layanan")', "Shopee Indonesia ongkir pengiriman"),
        ("id_policy", '(Shopee) (KPPU OR Kemendag OR UMKM OR retur OR penipuan)', "Shopee Indonesia UMKM regulasi KPPU"),
    ],
    "TikTok Shop": [
        ("id_tokped", '("TikTok Shop") (Indonesia OR Tokopedia OR Kemendag OR "live shopping" OR UMKM)', "TikTok Shop Indonesia Tokopedia UMKM"),
        ("id_seller", '("TikTok Shop") (Indonesia OR ongkir OR penjual OR live OR komisi)', "TikTok Shop Indonesia penjual komisi"),
    ],
    "Tokopedia": [
        ("id_market", '(Tokopedia) (Indonesia OR TikTok OR pengiriman OR penjual OR UMKM)', "Tokopedia Indonesia pengiriman penjual"),
    ],
    "Lazada": [
        ("id_lazada", '(Lazada) (Indonesia OR pengiriman OR ongkir OR promo OR refund)', "Lazada Indonesia pengiriman ongkir promo"),
    ],
    "BliBli": [
        ("id_blibli", '(Blibli) (Indonesia OR pengiriman OR promo OR retur OR keaslian)', "Blibli Indonesia pengiriman retur promo"),
    ],
    "Bukalapak": [
        ("id_bukalapak", '(Bukalapak) (Indonesia OR marketplace OR penutupan OR UMKM OR e-commerce)', "Bukalapak Indonesia marketplace UMKM"),
    ],
    "Instagram Shop": [
        ("id_social", '("Instagram Shop" OR Instagram) (Indonesia OR UMKM OR belanja OR penipuan)', "Instagram Shopping Indonesia UMKM belanja"),
    ],
    "Facebook Shop": [
        ("id_social", '("Facebook Marketplace" OR Facebook) (Indonesia OR belanja OR penipuan)', "Facebook Marketplace Indonesia belanja"),
    ],
}
ID_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = ID_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
ID_FOCUSED_PLATFORM_QUERIES["Instagram"] = ID_FOCUSED_PLATFORM_QUERIES["Instagram Shop"]
ID_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_id", '(Shopee OR Tokopedia OR Lazada OR "TikTok Shop") ("pangsa pasar" OR survei OR UMKM OR Kemendag) Indonesia', "Indonesia ecommerce Shopee Tokopedia"),
    ("ranking_logistics_id", '(JNE OR "J&T" OR SiCepat OR "Bea Cukai") (pengiriman OR terlambat OR ongkir OR impor) Indonesia', "JNE pengiriman ongkir Indonesia"),
]

TH_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Shopee": [
        ("th_delivery_fee", '(Shopee OR ช้อปปี้) (จัดส่ง OR ค่าธรรมเนียม OR ส่งฟรี OR คืนเงิน OR ร้องเรียน)', "Shopee ไทย จัดส่ง ค่าธรรมเนียม"),
        ("th_policy", '(Shopee OR ช้อปปี้) (ไทย OR ไลฟ์สด OR สินค้าปลอม OR ขนส่ง)', "Shopee ไทย ขนส่ง สินค้าปลอม"),
    ],
    "Lazada": [
        ("th_lazada", '(Lazada OR ลาซาด้า) (จัดส่ง OR โปรโมชั่น OR คืนสินค้า OR ค่าส่ง OR ไทย)', "Lazada ไทย จัดส่ง โปรโมชั่น"),
        ("th_sellers", '(Lazada OR ลาซาด้า) (ผู้ขาย OR ค่าธรรมเนียม OR ไทย OR อีคอมเมิร์ซ)', "Lazada ไทย ผู้ขาย อีคอมเมิร์ซ"),
    ],
    "TikTok Shop": [
        ("th_social", '("TikTok Shop" OR ติ๊กต็อกช็อป) (ไทย OR ไลฟ์ขายของ OR ค่าธรรมเนียม OR จัดส่ง OR ผู้ขาย)', "TikTok Shop ไทย ไลฟ์ขายของ ค่าธรรมเนียม"),
        ("th_growth", '("TikTok Shop") (ไทย OR อีคอมเมิร์ซ OR ยอดขาย OR ร้านค้า)', "TikTok Shop ไทย ยอดขาย ร้านค้า"),
    ],
    "TEMU": [
        ("th_policy", '(Temu OR เทมู) (ไทย OR ภาษี OR กรมศุลกากร OR สินค้าจีน OR ร้องเรียน)', "Temu ไทย ภาษี กรมศุลกากร"),
    ],
    "Line Shopping": [
        ("th_line", '("LINE SHOPPING") (ไทย OR ช้อปปิ้ง OR ส่ง OR ร้านค้า)', "LINE SHOPPING ไทย ร้านค้า จัดส่ง"),
    ],
    "Central App": [
        ("th_central", '("Central Online" OR "Central App") (จัดส่ง OR โปรโมชั่น OR ไทย OR ออนไลน์)', "Central Online ไทย โปรโมชั่น"),
    ],
    "Instagram Shop": [
        ("th_social", '("Instagram Shop" OR Instagram) (ไทย OR ช้อปปิ้ง OR หลอกลวง OR ออนไลน์)', "Instagram Shopping ไทย ออนไลน์"),
    ],
    "Facebook Shop": [
        ("th_social", '("Facebook Marketplace" OR Facebook) (ไทย OR ออนไลน์ OR ไลฟ์ขายของ OR มิจฉาชีพ)', "Facebook Marketplace ไทย ออนไลน์"),
    ],
    "Tokopedia": [
        ("th_regional", '(Tokopedia) (Shopee OR "TikTok Shop" OR อาเซียน)', "Tokopedia Shopee อาเซียน"),
    ],
    "JD Central": [
        ("th_legacy", '("JD Central") (ไทย OR อีคอมเมิร์ซ OR Shopee OR Lazada)', "JD Central ไทย อีคอมเมิร์ซ"),
    ],
}
TH_FOCUSED_PLATFORM_QUERIES["Temu"] = TH_FOCUSED_PLATFORM_QUERIES["TEMU"]
TH_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = TH_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
TH_FOCUSED_PLATFORM_QUERIES["Instagram"] = TH_FOCUSED_PLATFORM_QUERIES["Instagram Shop"]
TH_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_th", '(Shopee OR Lazada OR "TikTok Shop" OR Temu) (อีคอมเมิร์ซ OR ส่วนแบ่งตลาด OR ETDA OR สคบ.) ไทย', "Shopee Lazada ไทย อีคอมเมิร์ซ"),
    ("ranking_logistics_th", '("Flash Express" OR "Kerry Express" OR ไปรษณีย์ไทย) (จัดส่ง OR พัสดุ OR ล่าช้า OR น้ำท่วม) ไทย', "ขนส่ง พัสดุ ไทย Flash Kerry"),
]

PH_FOCUSED_PLATFORM_QUERIES: dict[str, list[tuple[str, str, str]]] = {
    "Shopee": [
        ("ph_delivery_promo", '(Shopee OR "Shopee Philippines") (delivery OR shipping OR "payday sale" OR voucher OR refund) Philippines', "Shopee Philippines delivery refund"),
        ("ph_policy", '(Shopee OR "Shopee Philippines") (DTI OR BIR OR sellers OR scam OR COD) Philippines', "Shopee Philippines DTI sellers"),
    ],
    "Lazada": [
        ("ph_lazada", '(Lazada OR "Lazada Philippines") (delivery OR LazMall OR voucher OR refund OR sellers) Philippines', "Lazada Philippines delivery refund"),
        ("ph_sales", '(Lazada OR "Lazada Philippines") (sale OR promo OR campaign OR shoppers) Philippines', "Lazada Philippines sale promo shoppers"),
    ],
    "TikTok Shop": [
        ("ph_social", '("TikTok Shop") (Philippines OR "live selling" OR sellers OR DTI OR delivery)', "TikTok Shop Philippines live selling"),
        ("ph_growth", '("TikTok Shop") (Philippines OR sales OR growth OR merchants)', "TikTok Shop Philippines sales growth"),
    ],
    "TEMU": [
        ("ph_temu", '(Temu OR TEMU) (Philippines OR shipping OR customs OR DTI OR shopping)', "Temu Philippines DTI shopping"),
    ],
    "SHEIN": [
        ("ph_shein", '(Shein OR SHEIN) (Philippines OR fashion OR delivery OR returns OR popup)', "Shein Philippines fashion delivery"),
    ],
    "Zalora": [
        ("ph_zalora", '(Zalora) (Philippines OR fashion OR delivery OR returns OR sale)', "Zalora Philippines fashion delivery"),
    ],
    "Amazon": [
        ("ph_amazon", '(Amazon) (Philippines OR shipping OR delivery OR free) Philippines', "Amazon Philippines shipping"),
    ],
    "Beauty MNL": [
        ("ph_bmnl", '("BeautyMNL" OR "Beauty MNL") (Philippines OR shopping OR skincare OR delivery)', "BeautyMNL Philippines"),
    ],
    "Tokopedia": [
        ("ph_regional", '(Tokopedia) (Philippines OR Shopee OR "TikTok Shop")', "Tokopedia Philippines Shopee ecommerce"),
    ],
}
PH_FOCUSED_PLATFORM_QUERIES["Temu"] = PH_FOCUSED_PLATFORM_QUERIES["TEMU"]
PH_FOCUSED_PLATFORM_QUERIES["Shein"] = PH_FOCUSED_PLATFORM_QUERIES["SHEIN"]
PH_FOCUSED_PLATFORM_QUERIES["TikTok/TikTok Shop"] = PH_FOCUSED_PLATFORM_QUERIES["TikTok Shop"]
PH_FOCUSED_RANKING_QUERIES: list[tuple[str, str, str]] = [
    ("ranking_market_ph", '(Shopee OR Lazada OR "TikTok Shop" OR Zalora) (Philippines OR ecommerce OR DTI OR "market share")', "Philippines ecommerce Shopee Lazada"),
    ("ranking_logistics_ph", '("J&T Express" OR LBC OR "Flash Express") (parcel OR delivery OR typhoon OR delay) Philippines', "Philippines delivery courier J&T LBC"),
]


def parse_anomaly_search_blocks(raw: Any) -> list[dict[str, Any]]:
    """--anomaly-search-blocks 的 JSON：[{label, block, brands}]。格式不对时返回空列表。"""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip() else []
        except ValueError:
            return []
    blocks = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict) and clean_text(item.get("block")):
            blocks.append({
                "label": clean_text(item.get("label")) or "anomaly_block",
                "block": clean_text(item.get("block")),
                "brands": [clean_text(b) for b in item.get("brands") or [] if clean_text(b)],
            })
    return blocks


_SINGLE_COUNTRY_NATIVE_SUFFIXES = (
    "_ja", "_ko", "_zh", "_th", "_vi", "_id", "_tr", "_pl", "_nl", "_de", "_fr", "_it", "_pt",
)


def _fallback_focused_platform_queries(display_label: str, country_code: str) -> list[tuple[str, str, str]]:
    norm = normalize_country_code(country_code)
    q_brand = f'"{display_label}"' if " " in display_label else display_label
    lang_map = {
        "germany": (f"({q_brand}) (Onlinehandel OR E-Commerce OR Lieferung OR Rabatt)", f"{display_label} Onlinehandel"),
        "france": (f"({q_brand}) (e-commerce OR livraison OR promo OR consommateurs)", f"{display_label} e-commerce France"),
        "es": (f"({q_brand}) (ecommerce OR entregas OR ofertas OR devoluciones) España", f"{display_label} ecommerce España"),
        "italy": (f"({q_brand}) (ecommerce OR consegna OR offerte OR resi)", f"{display_label} ecommerce Italia"),
        "mx": (f'({q_brand}) ("comercio electrónico" OR entregas OR ofertas) México', f"{display_label} ecommerce México"),
        "br": (f"({q_brand}) (ecommerce OR entrega OR descontos OR consumidores) Brasil", f"{display_label} ecommerce Brasil"),
        "nl": (f"({q_brand}) (webshop OR bezorging OR korting OR retour)", f"{display_label} webshop Nederland"),
        "pl": (f"({q_brand}) (ecommerce OR dostawa OR promocja OR zwroty) Polska", f"{display_label} ecommerce Polska"),
        "tr": (f"({q_brand}) (e-ticaret OR kargo OR indirim OR iade)", f"{display_label} e-ticaret Türkiye"),
        "kr": (f"({q_brand}) (이커머스 OR 배송 OR 할인 OR 환불)", f"{display_label} 이커머스"),
        "cn": (f"({q_brand}) (电商 OR 快递 OR 退货 OR 促销)", f"{display_label} 电商"),
        "id": (f"({q_brand}) (ecommerce OR pengiriman OR promo OR retur) Indonesia", f"{display_label} ecommerce Indonesia"),
        "th": (f"({q_brand}) (อีคอมเมิร์ซ OR จัดส่ง OR โปรโมชั่น OR คืนสินค้า)", f"{display_label} อีคอมเมิร์ซ"),
        "vn": (f'({q_brand}) ("thương mại điện tử" OR "giao hàng" OR "khuyến mãi")', f"{display_label} thuong mai dien tu"),
    }
    country_en = _COUNTRY_ENGLISH_NAMES.get(norm, norm.title())
    g_q, b_q = lang_map.get(norm, (f"({q_brand}) (ecommerce OR delivery OR deals OR refund) {country_en}", f"{display_label} ecommerce {country_en}"))
    return [("core_ecommerce", g_q, b_q)]


def _compact_bing_clause_query(
    text: str,
    *,
    country_anchor: str,
    max_words: int,
    brand_tok: str = "",
) -> str:
    """Bing 短查询的按子句版本（美国）：品牌已由 brand_tok 给出时只取维度子句，
    引号短语（de minimis / Black Friday）保持整体，锚点同义词（US/USA）不占位。"""
    anchor_tokens = country_anchor.split()
    groups = _clause_query_groups(
        text,
        drop_tokens=_anchor_equivalent_tokens(country_anchor) if anchor_tokens else set(),
        min_token_length=2,
    )
    brand_words = {word for word in re.split(r"\s+", brand_tok.casefold()) if word}
    if brand_tok:
        source_groups = groups[1:] if len(groups) > 1 else []
    else:
        source_groups = groups
    units: list[str] = []
    for group in source_groups:
        units.append(group[0])
    for group in source_groups:
        units.extend(group[1:])
    budget = max(1, max_words - len(anchor_tokens) - (1 if brand_tok else 0))
    kept: list[str] = []
    for unit in units:
        words = {word for word in unit.casefold().split() if word}
        if words & brand_words or unit.casefold() in {k.casefold() for k in kept}:
            continue
        kept.append(unit)
        if len(kept) >= budget:
            break
    parts = [brand_tok, *kept, *anchor_tokens]
    return " ".join(part for part in parts if part)


def _compact_bing_topic_query(block: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    raw = clean_text(block).strip()
    if not raw:
        return ""
    norm_cc = normalize_country_code(country_code)
    if norm_cc in {"us", "germany"}:
        # 2026-12-27：按词序截断把 "US ecommerce product safety recall" 截成
        # "US ecommerce product safety US"，recall 丢失；美国/德国改按子句分配。
        return _compact_bing_clause_query(raw, country_anchor="US" if norm_cc == "us" else "Deutschland", max_words=5)
    tokens: list[str] = []
    for part in re.split(r'\s+OR\s+|\s+', raw.replace('(', ' ').replace(')', ' ').replace('"', ' ')):
        tok = clean_text(part)
        if not tok or tok.upper() in {'OR', 'AND', 'NOT'}:
            continue
        if tok not in tokens:
            tokens.append(tok)
    max_words = 4 if norm_cc == "cn" else 5
    anchor_map = {
        "japan": "日本", "france": "France", "germany": "Deutschland", "es": "España", "italy": "Italia",
        "gb": "UK", "us": "US", "br": "Brasil", "mx": "México", "nl": "Nederland", "pl": "Polska",
        "my": "Malaysia", "sg": "Singapore", "vn": "Việt Nam", "kr": "한국", "au": "Australia",
        "tr": "Türkiye", "cn": "中国", "id": "Indonesia", "th": "ไทย", "ph": "Philippines",
    }
    anchor = anchor_map.get(norm_cc, _COUNTRY_ENGLISH_NAMES.get(norm_cc, ""))
    selected = tokens[:max_words]
    if anchor and anchor.lower() not in " ".join(selected).lower():
        if len(selected) >= max_words:
            selected = selected[:max_words - 1]
        selected.append(anchor)
    return " ".join(selected)


def _compact_bing_brand_query(display_label: str, block: str, country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    norm_cc = normalize_country_code(country_code)
    brand_tok = clean_text(display_label)
    if platform_alias_concept(brand_tok) == "tiktok_shop":
        brand_tok = "TikTok Shop"
    if norm_cc in {"us", "germany"}:
        # 2026-12-27：原逻辑按词取 extra[:2]，"de minimis" 被拆成孤立的 "de"。
        return _compact_bing_clause_query(clean_text(block), country_anchor="US" if norm_cc == "us" else "Deutschland", max_words=5, brand_tok=brand_tok)
    raw = clean_text(block).replace('(', ' ').replace(')', ' ').replace('"', ' ')
    extra: list[str] = []
    for part in re.split(r'\s+OR\s+|\s+', raw):
        tok = clean_text(part)
        if not tok or tok.upper() in {'OR', 'AND', 'NOT'}:
            continue
        if tok.lower() in brand_tok.lower():
            continue
        if tok not in extra:
            extra.append(tok)
    anchor_map = {
        "japan": "日本", "france": "France", "germany": "Deutschland", "es": "España", "italy": "Italia",
        "gb": "UK", "us": "US", "br": "Brasil", "mx": "México", "nl": "Nederland", "pl": "Polska",
        "my": "Malaysia", "sg": "Singapore", "vn": "Việt Nam", "kr": "한국", "au": "Australia",
        "tr": "Türkiye", "cn": "", "id": "Indonesia", "th": "ไทย", "ph": "Philippines",
    }
    anchor = anchor_map.get(norm_cc, "")
    parts = [brand_tok, *extra[:2]]
    if anchor and anchor.lower() not in " ".join(parts).lower():
        parts.append(anchor)
    return " ".join(p for p in parts if p)


# Generates anomaly-driven search tasks
def build_anomaly_search_tasks(
    anomaly_blocks: list[dict[str, Any]] | None,
    engine_mode: str,
    match_labels: list[str],
    match_sources: list[str],
    dimension_keyword_lookup: dict[str, list[str]],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    """指标异动页生成的检索块：Google 用完整布尔检索式，同时开启 Bing 时使用精简短检索式（无 OR/括号）。"""
    import research_context

    engines = select_promo_search_engines(engine_mode)
    engines = ["google"] if "google" in engines else engines
    tasks: list[dict[str, Any]] = []
    for item in anomaly_blocks or []:
        label, block = item["label"], item["block"]
        include_mkt = not any(label.endswith(suffix) for suffix in _SINGLE_COUNTRY_NATIVE_SUFFIXES)
        for engine in engines:
            if not item["brands"]:
                q_str = (
                    _compact_bing_topic_query(block, country_code)
                    if engine == "bing"
                    else build_topic_recall_search_query(block, country_code=country_code)
                )
                tasks.append(dict(task_type="topic_recall", engine=engine, platform_label="Topic recall", source_platform="",
                                  query_label=label, query=q_str,
                                  focus_dimension=research_context.NAMES.get(research_context.strategy(label)[9:], ""),
                                  match_platform_labels=match_labels, match_source_platforms=match_sources,
                                  query_strategy=research_context.strategy(label) or "anomaly_topic_block",
                                  market_scope="target_market", topic_entry_allowed=True))
                continue
            for brand in item["brands"]:
                displays, sources, custom = resolve_requested_platforms([brand], country_code)
                display = (displays or custom or [brand])[0]
                source = sources[0] if sources else None
                q_str = (
                    _compact_bing_brand_query(display, block, country_code)
                    if engine == "bing"
                    else build_related_news_search_query(
                        display,
                        source,
                        "",
                        dimension_keyword_lookup,
                        block,
                        country_code=country_code,
                        include_market_block=include_mkt,
                    )
                )
                tasks.append({
                    "task_type": "related_news",
                    "engine": engine,
                    "platform_label": display,
                    "source_platform": source or "",
                    "query_label": label,
                    "query": q_str,
                    "focus_dimension": "",
                    "match_platform_labels": [display],
                    "match_source_platforms": [source] if source else [],
                    "query_strategy": "anomaly_keyword_block",
                    "market_scope": "target_market",
                    "broad_entry_allowed": False,
                })
    return tasks


# Builds a Cartesian search-task list for news engines
def build_promo_search_tasks(
    requested_platforms: list[str] | None,
    engine_mode: str,
    keyword_blocks_text: str | None = None,
    *,
    survey_indicators: list[SurveyIndicator] | None = None,
    related_news_enabled: bool = True,
    related_news_keywords_text: str | None = None,
    report_ranking_enabled: bool = True,
    report_keywords_text: str | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
    anomaly_blocks: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    selected_display_platforms, selected_source_platforms, custom_platforms = resolve_requested_platforms(requested_platforms, country_code)
    grouped_indicators = group_survey_indicators_by_dimension(survey_indicators or [])
    dimension_keyword_lookup = build_dimension_keyword_lookup(survey_indicators or [])
    dimensions = list(grouped_indicators) or list_survey_dimensions(survey_indicators or [])
    tasks: list[dict[str, Any]] = []
    normalized_recall_mode = clean_text(recall_mode).lower() or DEFAULT_RECALL_MODE
    keyword_recall_mode = normalized_recall_mode
    balanced_or_global_recall = normalized_recall_mode in {"balanced", "global"}

    # External events are searched once per market/language, even in dedicated brand modes.
    import research_context
    raw_related = related_news_keywords_text if related_news_keywords_text is not None else keyword_blocks_text
    ordinary_lines = []
    for line in (raw_related or '').splitlines():
        label, sep, query = line.partition(':')
        if not (sep and research_context.strategy(label.strip())):
            ordinary_lines.append(line)
            continue
        if related_news_enabled and query.strip():
            for engine in select_promo_search_engines(engine_mode):
                ext_q = (
                    _compact_bing_topic_query(query.strip(), country_code)
                    if engine == "bing"
                    else build_topic_recall_search_query(query.strip(), country_code=country_code)
                )
                tasks.append(dict(task_type='topic_recall', engine=engine, platform_label='Topic recall',
                                  source_platform='', query_label=label.strip(),
                                  query=ext_q,
                                  focus_dimension=research_context.NAMES[research_context.strategy(label.strip())[9:]], match_platform_labels=selected_display_platforms + custom_platforms,
                                  match_source_platforms=selected_source_platforms, query_strategy=research_context.strategy(label.strip()),
                                  market_scope='target_market', topic_entry_allowed=True))
    if raw_related:
        related_news_keywords_text = '\n'.join(ordinary_lines)
    if related_news_enabled:
        tasks.extend(build_anomaly_search_tasks(anomaly_blocks, engine_mode, selected_display_platforms + custom_platforms,
                                                selected_source_platforms, dimension_keyword_lookup, country_code))

    # 2026-12-25 补样：Google News 主题头条（BUSINESS/TECHNOLOGY）宽网召回。
    # 每主题一条任务，文章经 topic_recall 通道过滤（品牌命中或行业上下文），
    # 与现有 topic_recall 同一管线；全国家通用（URL 由国家配置驱动）。
    if related_news_enabled and balanced_or_global_recall:
        for topic_code in ("BUSINESS", "TECHNOLOGY"):
            tasks.append({
                "task_type": "topic_recall",
                "engine": "google_topic",
                "platform_label": "Topic recall",
                "source_platform": "",
                "query_label": f"topic_headlines_{topic_code.lower()}",
                "query": topic_code,
                "focus_dimension": "",
                "match_platform_labels": selected_display_platforms + custom_platforms,
                "match_source_platforms": selected_source_platforms,
                "query_strategy": "topic_headlines",
                "market_scope": "target_market",
                "topic_entry_allowed": True,
            })

    if country_code == "japan" and normalized_recall_mode == "global":
        if related_news_enabled:
            all_platforms = selected_source_platforms + custom_platforms
            for platform in all_platforms:
                display_label = display_platform_label(platform, country_code)
                query_tuples = JAPAN_FOCUSED_PLATFORM_QUERIES.get(display_label) or JAPAN_FOCUSED_PLATFORM_QUERIES.get(platform)
                if not query_tuples:
                    query_tuples = [
                        ("core_ec", f"({display_label}) (EC OR 通販 OR ニュース OR 事業)", f"{display_label} EC"),
                        ("market", f"({display_label}) (売上 OR 業績 OR 規制 OR 安全 OR セール)", f"{display_label} 売上"),
                    ]
                for engine in select_promo_search_engines(engine_mode):
                    for q_item in query_tuples:
                        q_label = q_item[0]
                        q_str = q_item[2] if engine == "bing" and len(q_item) > 2 else q_item[1]
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": engine,
                                "platform_label": display_label,
                                "source_platform": platform,
                                "query_label": f"{display_label}_{q_label}",
                                "query": q_str,
                                "focus_dimension": "",
                                "match_platform_labels": [display_label],
                                "match_source_platforms": [platform],
                                "query_strategy": "focused_brand_query",
                                "market_scope": "target_market",
                                "broad_entry_allowed": False,
                            }
                        )
        if report_ranking_enabled:
            brand_scope_labels = selected_display_platforms + custom_platforms
            for engine in select_promo_search_engines(engine_mode):
                for q_item in JAPAN_FOCUSED_RANKING_QUERIES:
                    q_label = q_item[0]
                    q_str = q_item[2] if engine == "bing" and len(q_item) > 2 else q_item[1]
                    tasks.append(
                        {
                            "task_type": "report_ranking",
                            "engine": engine,
                            "platform_label": "Cross-brand ranking",
                            "source_platform": "",
                            "query_label": q_label,
                            "query": q_str,
                            "focus_dimension": "",
                            "match_platform_labels": brand_scope_labels,
                            "match_source_platforms": selected_source_platforms,
                            "query_strategy": "report_ranking",
                        }
                    )
        if related_news_enabled:
            for engine in select_promo_search_engines(engine_mode):
                for label, block in topic_recall_query_blocks(survey_indicators, country_code):
                    topic_q = (
                        _compact_bing_topic_query(block, country_code)
                        if engine == "bing"
                        else build_topic_recall_search_query(block, country_code=country_code)
                    )
                    tasks.append({
                        'task_type': 'topic_recall', 'engine': engine,
                        'platform_label': 'Topic recall', 'source_platform': '',
                        'query_label': label, 'query': topic_q,
                        'focus_dimension': '', 'match_platform_labels': selected_display_platforms + custom_platforms,
                        'match_source_platforms': selected_source_platforms,
                        'query_strategy': 'topic_centric_recall', 'market_scope': 'target_market', 'topic_entry_allowed': True,
                    })
        deduped_tasks: list[dict[str, Any]] = []
        seen_task_keys: set[tuple[str, str, str]] = set()
        kept_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
        for task in tasks:
            task_key = (
                str(task.get("task_type") or ""),
                str(task.get("engine") or ""),
                str(task.get("query") or ""),
            )
            if task_key in seen_task_keys:
                # 2026-12-27 美国：压缩后撞车的任务以前被静默丢弃，维度统计只记
                # 第一次归因。现在把被合并任务的标签留痕，诊断能看出合并了哪些。
                kept = kept_by_key.get(task_key)
                if kept is not None:
                    merged = [clean_text(item) for item in kept.get("merged_query_labels") or []]
                    for label in (task.get("query_label"), kept.get("query_label")):
                        if clean_text(label) and clean_text(label) not in merged:
                            merged.append(clean_text(label))
                    kept["merged_query_labels"] = merged
                    for field in ("focus_dimension", "platform_label"):
                        if not clean_text(kept.get(field)) and clean_text(task.get(field)):
                            kept[field] = clean_text(task.get(field))
                continue
            seen_task_keys.add(task_key)
            kept_by_key[task_key] = task
            deduped_tasks.append(task)
        return deduped_tasks

    focused_country_queries = {
        "germany": (GERMANY_FOCUSED_PLATFORM_QUERIES, GERMANY_FOCUSED_RANKING_QUERIES),
        "france": (FRANCE_FOCUSED_PLATFORM_QUERIES, FRANCE_FOCUSED_RANKING_QUERIES),
        "es": (SPAIN_FOCUSED_PLATFORM_QUERIES, SPAIN_FOCUSED_RANKING_QUERIES),
        "italy": (ITALY_FOCUSED_PLATFORM_QUERIES, ITALY_FOCUSED_RANKING_QUERIES),
        "gb": (GB_FOCUSED_PLATFORM_QUERIES, GB_FOCUSED_RANKING_QUERIES),
        "mx": (MEXICO_FOCUSED_PLATFORM_QUERIES, MEXICO_FOCUSED_RANKING_QUERIES),
        "us": (US_FOCUSED_PLATFORM_QUERIES, US_FOCUSED_RANKING_QUERIES),
        "br": (BRAZIL_FOCUSED_PLATFORM_QUERIES, BRAZIL_FOCUSED_RANKING_QUERIES),
        "kr": (KOREA_FOCUSED_PLATFORM_QUERIES, KOREA_FOCUSED_RANKING_QUERIES),
        "nl": (NL_FOCUSED_PLATFORM_QUERIES, NL_FOCUSED_RANKING_QUERIES),
        "pl": (PL_FOCUSED_PLATFORM_QUERIES, PL_FOCUSED_RANKING_QUERIES),
        "my": (MY_FOCUSED_PLATFORM_QUERIES, MY_FOCUSED_RANKING_QUERIES),
        "sg": (SG_FOCUSED_PLATFORM_QUERIES, SG_FOCUSED_RANKING_QUERIES),
        "vn": (VN_FOCUSED_PLATFORM_QUERIES, VN_FOCUSED_RANKING_QUERIES),
        "au": (AU_FOCUSED_PLATFORM_QUERIES, AU_FOCUSED_RANKING_QUERIES),
        "tr": (TR_FOCUSED_PLATFORM_QUERIES, TR_FOCUSED_RANKING_QUERIES),
        "cn": (CN_FOCUSED_PLATFORM_QUERIES, CN_FOCUSED_RANKING_QUERIES),
        "id": (ID_FOCUSED_PLATFORM_QUERIES, ID_FOCUSED_RANKING_QUERIES),
        "th": (TH_FOCUSED_PLATFORM_QUERIES, TH_FOCUSED_RANKING_QUERIES),
        "ph": (PH_FOCUSED_PLATFORM_QUERIES, PH_FOCUSED_RANKING_QUERIES),
    }
    if country_code in focused_country_queries and normalized_recall_mode == "global":
        focused_platform_map, focused_ranking_list = focused_country_queries[country_code]
        if related_news_enabled:
            all_platforms = selected_source_platforms + custom_platforms
            for platform in all_platforms:
                display_label = display_platform_label(platform, country_code)
                query_tuples = focused_platform_map.get(display_label) or focused_platform_map.get(platform)
                if not query_tuples:
                    query_tuples = _fallback_focused_platform_queries(display_label, country_code)
                is_source_plat = platform in selected_source_platforms
                for engine in select_promo_search_engines(engine_mode):
                    for q_item in query_tuples:
                        q_label = q_item[0]
                        q_str = q_item[2] if engine == "bing" and len(q_item) > 2 else q_item[1]
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": engine,
                                "platform_label": display_label,
                                "source_platform": platform if is_source_plat else "",
                                "query_label": f"{display_label}_{q_label}",
                                "query": q_str,
                                "focus_dimension": "",
                                "match_platform_labels": [display_label],
                                "match_source_platforms": [platform] if is_source_plat else [],
                                "query_strategy": "focused_brand_query",
                                "market_scope": "target_market",
                                "broad_entry_allowed": is_instagram_platform_label(display_label, platform),
                            }
                        )
                if clean_text(engine_mode).lower() != "bing":
                    source_for_broad = platform if is_source_plat else None
                    for query_label, keyword_block in broad_eu_global_platform_blocks(display_label, source_for_broad, country_code):
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": "google",
                                "platform_label": display_label,
                                "source_platform": platform if is_source_plat else "",
                                "query_label": query_label,
                                "query": build_dedicated_google_search_query(
                                    display_label,
                                    source_for_broad,
                                    keyword_block,
                                    country_code=country_code,
                                    include_market_block=False,
                                ),
                                "focus_dimension": "",
                                "match_platform_labels": [display_label],
                                "match_source_platforms": [platform] if is_source_plat else [],
                                "query_strategy": "platform_broad_eu_global",
                                "market_scope": BROAD_ENTRY_MARKET_SCOPE,
                            }
                        )
        if report_ranking_enabled:
            brand_scope_labels = selected_display_platforms + custom_platforms
            for engine in select_promo_search_engines(engine_mode):
                for q_item in focused_ranking_list:
                    q_label = q_item[0]
                    q_str = q_item[2] if engine == "bing" and len(q_item) > 2 else q_item[1]
                    tasks.append(
                        {
                            "task_type": "report_ranking",
                            "engine": engine,
                            "platform_label": "Cross-brand ranking",
                            "source_platform": "",
                            "query_label": q_label,
                            "query": q_str,
                            "focus_dimension": "",
                            "match_platform_labels": brand_scope_labels,
                            "match_source_platforms": selected_source_platforms,
                            "query_strategy": "report_ranking",
                        }
                    )
        if related_news_enabled:
            # 美国需要真正的“行业/新闻源优先”召回：Google 与 Bing 都按主题
            # 检索，而不是只在已选品牌上做笛卡尔扩展。其他国家仍维持原来的
            # Bing 主题召回，避免改变日德等既有任务结构。
            # 2026-12-27 德国：主题召回只有 4 条 Bing 查询且 28/36 条主题词是
            # “Deutschland × 英文模板”排列。配置 12 条德文主题词后提到 12；
            # 仍只走 Bing（Google News RSS 受限流预算约束）。
            topic_cap = 12 if country_code in ("germany", "us") else 6
            topic_engines = select_promo_search_engines(engine_mode) if country_code == "us" else ["bing"]
            for topic_engine in topic_engines:
                if topic_engine != "bing" and country_code != "us":
                    continue
                for label, block in topic_recall_query_blocks(survey_indicators, country_code)[:topic_cap]:
                    topic_query = (
                        _compact_bing_topic_query(block, country_code)
                        if topic_engine == "bing"
                        else build_topic_recall_search_query(block, country_code=country_code)
                    )
                    tasks.append({
                        'task_type': 'topic_recall',
                        'engine': topic_engine,
                        'platform_label': 'Topic recall',
                        'source_platform': '',
                        'query_label': label,
                        'query': topic_query,
                        'focus_dimension': '',
                        'match_platform_labels': selected_display_platforms + custom_platforms,
                        'match_source_platforms': selected_source_platforms,
                        'query_strategy': 'topic_centric_recall',
                        'market_scope': 'target_market',
                        'topic_entry_allowed': True,
                    })
        deduped_tasks = []
        seen_task_keys = set()
        for task in tasks:
            task_key = (
                str(task.get("task_type") or ""),
                str(task.get("engine") or ""),
                str(task.get("query") or ""),
            )
            if task_key in seen_task_keys:
                continue
            seen_task_keys.add(task_key)
            deduped_tasks.append(task)
        if country_code == "us":
            # 压缩后的 Google/Bing 查询仍可能撞车（如 topic_recall_5 与
            # ranking_logistics_delivery 压缩后同串）：合并成一个任务，避免同一 URL
            # 重复请求且维度归因只记第一次。
            deduped_tasks = _merge_tasks_sharing_compacted_query(deduped_tasks, country_code)
        return deduped_tasks

    if related_news_enabled and normalized_recall_mode == "global":
        for source_platform in selected_source_platforms:
            display_label = display_platform_label(source_platform, country_code)
            for engine in select_promo_search_engines(engine_mode):
                for query_label, keyword_block in global_recall_query_blocks(country_code):
                    tasks.append(
                        {
                            "task_type": "related_news",
                            "engine": engine,
                            "platform_label": display_label,
                            "source_platform": source_platform,
                            "query_label": query_label,
                            "query": build_global_recall_search_query(
                                display_label,
                                source_platform,
                                keyword_block,
                                country_code=country_code,
                            ),
                            "focus_dimension": "",
                            "match_platform_labels": [display_label],
                            "match_source_platforms": [source_platform],
                            "query_strategy": "global_recall",
                            "market_scope": "target_market",
                            "broad_entry_allowed": True,
                        }
                    )
        for platform in custom_platforms:
            for engine in select_promo_search_engines(engine_mode):
                for query_label, keyword_block in global_recall_query_blocks(country_code):
                    tasks.append(
                        {
                            "task_type": "related_news",
                            "engine": engine,
                            "platform_label": platform,
                            "source_platform": "",
                            "query_label": query_label,
                            "query": build_global_recall_search_query(
                                platform,
                                None,
                                keyword_block,
                                country_code=country_code,
                            ),
                            "focus_dimension": "",
                            "match_platform_labels": [platform],
                            "match_source_platforms": [],
                            "query_strategy": "global_recall",
                            "market_scope": "target_market",
                            "broad_entry_allowed": True,
                        }
                    )

    if related_news_enabled:
        keyword_blocks = normalize_related_news_search_keyword_blocks(
            related_news_keywords_text if related_news_keywords_text is not None else keyword_blocks_text,
            country_code,
            keyword_recall_mode,
        )
        for source_platform in selected_source_platforms:
            display_label = display_platform_label(source_platform, country_code)
            dedicated_blocks = dedicated_google_platform_blocks(display_label, source_platform, country_code)
            use_dedicated_google = bool(dedicated_blocks) and clean_text(engine_mode).lower() != "bing"
            if use_dedicated_google:
                for query_label, keyword_block in dedicated_blocks:
                    tasks.append(
                        {
                            "task_type": "related_news",
                            "engine": "google",
                            "platform_label": display_label,
                            "source_platform": source_platform,
                            "query_label": query_label,
                            "query": build_dedicated_google_search_query(
                                display_label,
                                source_platform,
                                keyword_block,
                                country_code=country_code,
                            ),
                            "focus_dimension": "",
                            "match_platform_labels": [display_label],
                            "match_source_platforms": [source_platform],
                            "query_strategy": "platform_dedicated_google",
                            "market_scope": "target_market",
                            "broad_entry_allowed": balanced_or_global_recall,
                        }
                    )
                if balanced_or_global_recall:
                    for query_label, keyword_block in broad_eu_global_platform_blocks(display_label, source_platform, country_code):
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": "google",
                                "platform_label": display_label,
                                "source_platform": source_platform,
                                "query_label": query_label,
                                "query": build_dedicated_google_search_query(
                                    display_label,
                                    source_platform,
                                    keyword_block,
                                    country_code=country_code,
                                    include_market_block=False,
                                ),
                                "focus_dimension": "",
                                "match_platform_labels": [display_label],
                                "match_source_platforms": [source_platform],
                                "query_strategy": "platform_broad_eu_global",
                                "market_scope": BROAD_ENTRY_MARKET_SCOPE,
                            }
                        )
                    for query_label, keyword_block in broad_short_platform_blocks(display_label, source_platform, country_code):
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": "google",
                                "platform_label": display_label,
                                "source_platform": source_platform,
                                "query_label": query_label,
                                "query": build_dedicated_google_search_query(
                                    display_label,
                                    source_platform,
                                    keyword_block,
                                    country_code=country_code,
                                    include_market_block=False,
                                ),
                                "focus_dimension": "",
                                "match_platform_labels": [display_label],
                                "match_source_platforms": [source_platform],
                                "query_strategy": "platform_broad_short",
                                "market_scope": BROAD_ENTRY_MARKET_SCOPE,
                            }
                        )
                continue
            raw_engines = select_promo_search_engines(engine_mode)
            for query_index, (query_label, keyword_block) in enumerate(keyword_blocks, start=1):
                generic_engines = (
                    ["google"]
                    if ("google" in raw_engines and (" OR " in keyword_block or bool(anomaly_blocks)))
                    else raw_engines
                )
                for engine in generic_engines:
                    tasks.append(
                        {
                            "task_type": "related_news",
                            "engine": engine,
                            "platform_label": display_label,
                            "source_platform": source_platform,
                            "query_label": f"{query_label or 'related_news'}_{query_index}",
                            "query": build_related_news_search_query(
                                display_label,
                                source_platform,
                                "",
                                dimension_keyword_lookup,
                                keyword_block,
                                country_code=country_code,
                            ),
                            "focus_dimension": "",
                            "match_platform_labels": [display_label],
                            "match_source_platforms": [source_platform],
                            "query_strategy": "generic_keyword_block",
                        }
                    )
        for platform in custom_platforms:
            dedicated_blocks = dedicated_google_platform_blocks(platform, None, country_code)
            use_dedicated_google = bool(dedicated_blocks) and clean_text(engine_mode).lower() != "bing"
            if use_dedicated_google:
                for query_label, keyword_block in dedicated_blocks:
                    tasks.append(
                        {
                            "task_type": "related_news",
                            "engine": "google",
                            "platform_label": platform,
                            "source_platform": "",
                            "query_label": query_label,
                            "query": build_dedicated_google_search_query(
                                platform,
                                None,
                                keyword_block,
                                country_code=country_code,
                            ),
                            "focus_dimension": "",
                            "match_platform_labels": [platform],
                            "match_source_platforms": [],
                            "query_strategy": "platform_dedicated_google",
                            "market_scope": "target_market",
                            "broad_entry_allowed": balanced_or_global_recall,
                        }
                    )
                if balanced_or_global_recall:
                    for query_label, keyword_block in broad_eu_global_platform_blocks(platform, None, country_code):
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": "google",
                                "platform_label": platform,
                                "source_platform": "",
                                "query_label": query_label,
                                "query": build_dedicated_google_search_query(
                                    platform,
                                    None,
                                    keyword_block,
                                    country_code=country_code,
                                    include_market_block=False,
                                ),
                                "focus_dimension": "",
                                "match_platform_labels": [platform],
                                "match_source_platforms": [],
                                "query_strategy": "platform_broad_eu_global",
                                "market_scope": BROAD_ENTRY_MARKET_SCOPE,
                            }
                        )
                    for query_label, keyword_block in broad_short_platform_blocks(platform, None, country_code):
                        tasks.append(
                            {
                                "task_type": "related_news",
                                "engine": "google",
                                "platform_label": platform,
                                "source_platform": "",
                                "query_label": query_label,
                                "query": build_dedicated_google_search_query(
                                    platform,
                                    None,
                                    keyword_block,
                                    country_code=country_code,
                                    include_market_block=False,
                                ),
                                "focus_dimension": "",
                                "match_platform_labels": [platform],
                                "match_source_platforms": [],
                                "query_strategy": "platform_broad_short",
                                "market_scope": BROAD_ENTRY_MARKET_SCOPE,
                            }
                        )
                continue
            raw_custom_engines = select_promo_search_engines(engine_mode)
            for query_index, (query_label, keyword_block) in enumerate(keyword_blocks, start=1):
                generic_custom_engines = (
                    ["google"]
                    if ("google" in raw_custom_engines and (" OR " in keyword_block or bool(anomaly_blocks)))
                    else raw_custom_engines
                )
                for engine in generic_custom_engines:
                    tasks.append(
                        {
                            "task_type": "related_news",
                            "engine": engine,
                            "platform_label": platform,
                            "source_platform": "",
                            "query_label": f"{query_label or 'related_news'}_{query_index}",
                            "query": build_related_news_search_query(
                                platform,
                                None,
                                "",
                                dimension_keyword_lookup,
                                keyword_block,
                                country_code=country_code,
                            ),
                            "focus_dimension": "",
                            "match_platform_labels": [platform],
                            "match_source_platforms": [],
                            "query_strategy": "generic_keyword_block",
                        }
                    )

    if report_ranking_enabled:
        report_keyword_blocks = normalize_report_search_keyword_blocks(report_keywords_text, country_code)
        brand_scope_labels = selected_display_platforms + custom_platforms
        for engine in select_promo_search_engines(engine_mode):
            for query_index, (query_label, keyword_block) in enumerate(report_keyword_blocks, start=1):
                tasks.append(
                    {
                        "task_type": "report_ranking",
                        "engine": engine,
                        "platform_label": "Cross-brand ranking",
                        "source_platform": "",
                        "query_label": f"{query_label or 'report_ranking'}_{query_index}",
                        "query": build_report_search_query(
                            requested_platforms,
                            "",
                            dimension_keyword_lookup,
                            keyword_block,
                            country_code=country_code,
                        ),
                        "focus_dimension": "",
                        "match_platform_labels": brand_scope_labels,
                        "match_source_platforms": selected_source_platforms,
                        "query_strategy": "report_ranking",
                    }
                )

    if related_news_enabled:
        brand_scope_labels = selected_display_platforms + custom_platforms
        for engine in select_promo_search_engines(engine_mode):
            for query_label, topic_block in topic_recall_query_blocks(survey_indicators, country_code):
                tasks.append(
                    {
                        "task_type": "topic_recall",
                        "engine": engine,
                        "platform_label": "Topic recall",
                        "source_platform": "",
                        "query_label": query_label,
                        "query": build_topic_recall_search_query(topic_block, country_code=country_code),
                        "focus_dimension": "",
                        "match_platform_labels": brand_scope_labels,
                        "match_source_platforms": selected_source_platforms,
                        "query_strategy": "topic_centric_recall",
                        "market_scope": "target_market",
                        "topic_entry_allowed": True,
                    }
                )

    deduped_tasks: list[dict[str, Any]] = []
    seen_task_keys: set[tuple[str, str, str]] = set()
    for task in tasks:
        task_key = (
            str(task.get("task_type") or ""),
            str(task.get("engine") or ""),
            str(task.get("query") or ""),
        )
        if task_key in seen_task_keys:
            continue
        seen_task_keys.add(task_key)
        deduped_tasks.append(task)
    if country_code == "us":
        # 压缩后的 Google/Bing 查询仍可能撞车（如 topic_recall_5 与
        # ranking_logistics_delivery 压缩后同串）：合并成一个任务，避免同一 URL
        # 重复请求且维度归因只记第一次。
        deduped_tasks = _merge_tasks_sharing_compacted_query(deduped_tasks, country_code)
    return deduped_tasks


# Attaches search-engine provenance to results
def attach_search_engine_context(
    *,
    task_type: str,
    focus_dimension: str,
    query_label: str,
    query: str,
    platform_label: str,
    source_platform: str,
    engine: str,
    feed_url: str,
    search_page_url: str,
    articles: list[dict[str, Any]],
    query_strategy: str = "",
    matched_platform_labels: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    engine_site = urllib.parse.urlparse(search_page_url).netloc
    canonicalize = normalize_country_code(country_code) == "us"
    for article in articles:
        row = dict(article)
        matched_labels = [clean_text(item) for item in (matched_platform_labels or article.get("matched_brands") or []) if clean_text(item)]
        if canonicalize:
            matched_labels = list(dict.fromkeys(canonical_platform_label(item, country_code) for item in matched_labels if item))
        display_platform_label = dedupe_utils.format_brand_labels(matched_labels) if matched_labels else platform_label
        if task_type == "report_ranking":
            row["platform"] = display_platform_label if matched_labels else "Cross-brand report"
        else:
            row["platform"] = display_platform_label
        row["platform_label"] = display_platform_label
        source_platform_label = source_platform or platform_label
        row["source_platform"] = canonical_platform_label(source_platform_label, country_code) if canonicalize else source_platform_label
        row["side"] = "search_engine"
        row["source_url"] = search_page_url
        row["source_final_url"] = search_page_url
        row["source_feed_url"] = feed_url
        row["source_site"] = engine_site
        row["source_country_guess"] = guess_country(article["article_url"])
        row["matched_brands"] = matched_labels or [row["source_platform"] if canonicalize else platform_label]
        row["search_task_type"] = task_type
        row["search_focus_dimension"] = focus_dimension
        row["search_query_label"] = query_label
        row["search_query_strategy"] = query_strategy
        row["search_query"] = query
        row["country_code"] = country_code
        enriched.append(row)
    return enriched


def _topic_term_hits_haystack(term: str, haystack: str, *, drop_words: set[str]) -> bool:
    """主题词按内容词部分命中（美国）：整串匹配对 "US ecommerce product safety recall"
    这类长词组几乎不可能命中，实际只剩通用词在放行。去掉锚点同义词后，内容词
    命中 ≥50%（至少 2 个）即视为该主题在文中出现。"""
    words = [
        word
        for word in re.findall(r"[a-z0-9][a-z0-9'-]*", term.casefold())
        if len(word) >= 3 and word not in drop_words
    ]
    if len(words) < 2:
        return False
    hits = sum(1 for word in words if survey_keyword_matches(haystack, word))
    return hits >= max(2, (len(words) + 1) // 2)


def article_has_topic_recall_context(
    row: dict[str, Any],
    country_code: str = DEFAULT_COUNTRY_CODE,
    survey_indicators: list[SurveyIndicator] | None = None,
) -> bool:
    haystack = article_relevance_haystack(row)
    topic_terms = country_topic_recall_terms(country_code, survey_indicators)
    normalized_country = normalize_country_code(country_code)
    if normalized_country in {"us", "germany"}:
        drop_words = _anchor_equivalent_tokens("United States" if normalized_country == "us" else "Deutschland")
        if any(_topic_term_hits_haystack(term, haystack, drop_words=drop_words) for term in topic_terms):
            return True
    general_terms = [
        "ecommerce",
        "e-commerce",
        "online shopping",
        "marketplace",
        "social commerce",
        "livestream",
        "live shopping",
        "consumer",
        "shopping behavior",
        "survey",
        "study",
        "trend",
        "retail media",
        "consumer behavior",
        "Gen Z",
        "payment",
        "delivery",
        "trust",
        "awareness",
        "comercio electrónico",
        "comercio electronico",
        "compras online",
        "ventas online",
        "comercio social",
        "consumidores",
        "estudio",
        "informe",
        "encuesta",
        "cuota de mercado",
        "paquetería",
        "envíos",
        "entregas",
        "devoluciones",
        "pagos",
        "commerce en ligne",
        "achats en ligne",
        "ventes en ligne",
        "commerce social",
        "consommateurs",
        "étude",
        "baromètre",
        "rapport",
        "part de marché",
        "livraison",
        "retours",
        "paiement",
    ]
    return contains_any_relevance_keyword(haystack, topic_terms + general_terms)


def search_row_pre_priority(
    feed_row: dict[str, Any],
    task: dict[str, Any],
    *,
    brand_matched: bool,
    end: datetime,
) -> int:
    """搜索结果行在拿正文前的预估优先级（反解/补水预算有限时高分先处理）。

    与后段 final_priority_score 同口径取 infer_article_value_profile，再叠加
    品牌预检命中（+12）、任务类型（related_news +6 / report_ranking +3）和
    14 天内时效（+4）。只看 feed 自带的标题/摘要，不花钱。
    """
    profile = infer_article_value_profile(
        {"title": feed_row.get("title") or "", "summary": feed_row.get("summary") or "", "category": feed_row.get("category") or ""}
    )
    score = int(profile.get("final_priority_score") or 0)
    if brand_matched:
        score += 12
    score += {"related_news": 6, "report_ranking": 3}.get(clean_text(task.get("task_type")), 0)
    published_at = parse_dt(feed_row.get("published_at"))
    if published_at is not None and (end - published_at).days <= 14:
        score += 4
    return score


def topic_recall_fallback_labels(task: dict[str, Any], country_code: str) -> list[str]:
    """Return labels for an industry candidate with no actual brand match.

    The US and German workflows must not turn one market-wide article into a
    piece of evidence for every selected brand (2026-12-26 德国：一篇 Zoll/E-Commerce
    行业新闻被同时标为 Amazon、INS-DTC、TEMU、TikTok Shop、Zalando). Other
    countries keep the legacy fan-out behaviour until they are migrated separately.
    """
    if normalize_country_code(country_code) in {"us", "germany"}:
        return ["Topic recall"]
    return [clean_text(label) for label in task.get("match_platform_labels", []) if clean_text(label)]


# Queries multiple search engines
def collect_search_engine_promo_articles(
    requested_platforms: list[str] | None,
    *,
    engine_mode: str,
    keyword_blocks_text: str | None = None,
    survey_indicators: list[SurveyIndicator] | None = None,
    related_news_enabled: bool = True,
    related_news_keywords_text: str | None = None,
    report_ranking_enabled: bool = True,
    report_keywords_text: str | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
    start: datetime,
    end: datetime,
    progress_callback=None,
    total_sites: int = 0,
    completed_sites: int = 0,
    site_domains: list[str] | None = None,
    anomaly_blocks: list[dict[str, Any]] | None = None,
    max_feed_items_per_task: int = 50,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    # 反解预算/退避计数只统计补充检索阶段（第四轮计数埋点）
    import article_recovery as _article_recovery
    _article_recovery.reset_resolve_stats()
    tasks = build_promo_search_tasks(
        requested_platforms,
        engine_mode,
        keyword_blocks_text,
        survey_indicators=survey_indicators,
        related_news_enabled=related_news_enabled,
        related_news_keywords_text=related_news_keywords_text,
        report_ranking_enabled=report_ranking_enabled,
        report_keywords_text=report_keywords_text,
        country_code=country_code,
        recall_mode=recall_mode,
        anomaly_blocks=anomaly_blocks,
    )
    site_clauses = build_site_restriction_clauses(site_domains)
    if site_clauses:
        # 媒体名单分批检索：每个任务按批拆开，避免 Bing 超限和综合媒体占满结果。
        # 仅德国例外：其 Google 查询会压缩成 ≤5 词纯关键词，site: 子句只会挤占
        # 词预算并成倍放大软限流（2026-12-25 诊断：561 查询整轮 0 feed）；
        # 其他国家维持原行为，google/bing 都拆分。google_topic 头条任务任何
        # 国家都不拆分（query 是主题代码，拼上子句会构造出无效 URL）。
        germany_mode = str(country_code).strip().lower() in ('germany', 'de')
        split_tasks: list[dict[str, Any]] = []
        for task in tasks:
            engine_name = str(task.get("engine") or "").lower()
            if engine_name not in ("bing", "google") or (germany_mode and engine_name == "google"):
                split_tasks.append(task)
                continue
            for clause in site_clauses:
                split_tasks.append({**task, "query": f"{clean_text(task.get('query'))} {clause}".strip(), "site_restricted": True})
        tasks = split_tasks
    if not tasks:
        return [], {"task_count": 0, "article_count": 0, "related_news_task_count": 0, "topic_recall_task_count": 0, "report_task_count": 0, "related_news_article_count": 0, "topic_recall_article_count": 0, "report_article_count": 0, "task_diagnostics": []}

    articles: list[dict[str, Any]] = []
    task_diagnostics: list[dict[str, Any]] = []
    completed_tasks = 0
    worker_count = max(1, min(14, len(tasks)))
    hydrated_cache_guard = threading.Lock()
    hydrated_url_cache: dict[str, dict[str, Any]] = {}
    hydrated_url_locks: dict[str, threading.Lock] = {}

    # 2026-12-27 美国第三轮：48 个 Google 任务在预取阶段 CrawlDeadline 后整组丢 feed、不再重试，
    # 是文章量 1062 → 699 的主因。现在：① 预取记录每任务耗时/异常类型/尝试次数（prefetch_*）；
    # ② 美国任务预取抛异常时换新 session 重试一次；③ worker 用自己的任务 deadline 与新 session
    # 再取一次，仍失败才记 task_failed。德国/日本维持原行为（保护对照）。
    us_prefetch_mode = str(country_code).strip().lower() in ("us", "usa")
    # 预取时间预算（美国）：Google 预取线程超过预算后不再继续，剩下的任务交给 worker 经节流闸补取。
    # 看门狗 IDLE_TIMEOUT 是 600 秒且预取期间没有任务完成，预取本身必须留在预算内并定期喂进度。
    _prefetch_budget = float(os.environ.get("MARKET_NEWS_PREFETCH_BUDGET_SECONDS", "540") or 0) if us_prefetch_mode else 0.0
    prefetch_deadline = (time.monotonic() + _prefetch_budget) if _prefetch_budget > 0 else None
    prefetch_skipped: set[int] = set()
    prefetched: dict[int, tuple[list[dict[str, Any]], Exception | None]] = {}
    prefetch_meta: dict[int, dict[str, Any]] = {}
    tasks_by_engine: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for idx, task in enumerate(tasks):
        tasks_by_engine.setdefault(str(task.get("engine") or "bing"), []).append((idx, task))

    def _prefetch_engine_feeds(engine_tasks: list[tuple[int, dict[str, Any]]]) -> tuple[dict[int, tuple[list[dict[str, Any]], Exception | None]], dict[int, dict[str, Any]], dict[str, Any] | None, list[int]]:
        session = build_session()
        out: dict[int, tuple[list[dict[str, Any]], Exception | None]] = {}
        meta_out: dict[int, dict[str, Any]] = {}
        # 节流与重试按诊断范围收窄到德国（2026-12-25：561 查询无间隔连发触发
        # Google News RSS 软限流，整轮 0 feed）；其他国家维持原行为。
        feed_gate = str(country_code).strip().lower() in ('germany', 'de', 'us', 'usa')
        engine_name = str((engine_tasks[0][1] if engine_tasks else {}).get("engine") or "").lower()
        # ---- 2026-12-27 第五轮（美国）：Google News RSS 软限流的表现是"合法但为空的 RSS" ----
        # 第四轮 193 个 entries=0 的 Google 任务事后重放全部有结果（72–83 条），说明是伪空而非查询为空。
        # ① Google 任务按类型排优先级（related_news → topic_recall → report_ranking），配额先给最有用的；
        # ② 空结果用哨兵查询（"Amazon"）区分"被限流"与"查询本身为空"：哨兵也空 → 限流态，节奏从 1 秒
        #    起翻倍到 4 秒封顶，进入限流态时冷却 30 秒（每 120 秒最多一次），限流态下不再逐任务重试；
        #    哨兵有结果 → 查询本身为空，不重试；③ 全部计数写进 prefetch_summary。德国/日本维持原行为。
        google_soft_limit = bool(us_prefetch_mode and engine_name == "google")
        google_policy: dict[str, Any] = {
            "state": "unknown", "pacing": 1.0, "ok_streak": 0, "canary_probes": 0, "throttle_events": 0,
            "true_empty": 0, "throttle_empty": 0, "cooldowns": 0, "last_cooldown": 0.0,
        }
        if google_soft_limit:
            rank = {"related_news": 0, "topic_recall": 1, "report_ranking": 2}
            engine_tasks = sorted(engine_tasks, key=lambda item: (rank.get(str(item[1].get("task_type") or ""), 3), item[0]))
        canary_url = build_promo_search_feed_url("google", "Amazon", country_code) if google_soft_limit else ""

        def _classify_google_empty() -> str:
            """空 RSS 的归因：'throttled_empty'（哨兵也空 / 已处于限流态）或 'true_empty'（哨兵有结果）。"""
            pol = google_policy
            if pol["state"] == "throttled":
                pol["throttle_empty"] += 1
                return "throttled_empty"
            pol["canary_probes"] += 1
            canary_stats: dict[str, int] = {}
            try:
                parse_feed_articles(canary_url, session, start, end, stats=canary_stats)
            except crawler_runtime.CrawlCancelled:
                raise
            except Exception:
                canary_stats = {}
            if int(canary_stats.get("entries", 0) or 0) > 0:
                pol["state"] = "ok"
                pol["true_empty"] += 1
                return "true_empty"
            pol["state"] = "throttled"
            pol["ok_streak"] = 0
            pol["throttle_events"] += 1
            pol["throttle_empty"] += 1
            pol["pacing"] = min(4.0, pol["pacing"] * 2)
            now = time.monotonic()
            if now - float(pol["last_cooldown"]) >= 120.0:
                pol["cooldowns"] += 1
                pol["last_cooldown"] = now
                _sleep_with_cancel_check(30.0)
            return "throttled_empty"

        skipped_by_budget: list[int] = []
        last_progress_at = time.monotonic()
        for pos, (idx, task) in enumerate(engine_tasks):
            if google_soft_limit and prefetch_deadline is not None and time.monotonic() >= prefetch_deadline:
                # 预取时间预算用完：剩下的 Google 任务留给 worker 经节流闸补取，不丢
                skipped_by_budget.append(idx)
                continue
            if time.monotonic() - last_progress_at >= PREFETCH_PROGRESS_INTERVAL_SECONDS:
                # 预取期间没有任务完成，也要给看门狗喂进度（IDLE_TIMEOUT 600 秒）
                last_progress_at = time.monotonic()
                emit_progress(
                    progress_callback, stage="promo_search", total_sites=total_sites, completed_sites=completed_sites,
                    active_sites=len(tasks_by_engine), current_site=f"补充检索预取 {engine_name or 'feed'} {pos}/{len(engine_tasks)}",
                    progress_percent=NEWS_PROGRESS_POST_CRAWL,
                )
            feed_url = build_promo_search_feed_url(task["engine"], task["query"], country_code)
            max_attempts = 2 if (engine_name.startswith("google") and feed_gate) else 1
            rows: list[dict[str, Any]] = []
            exc: Exception | None = None
            feed_stats: dict[str, int] = {}
            attempts = 0
            task_started = time.monotonic()
            empty_kind = ""
            for attempt in range(max_attempts):
                attempts = attempt + 1
                try:
                    feed_stats = {}
                    rows = parse_feed_articles(feed_url, session, start, end, stats=feed_stats)
                    if task.get("site_restricted"):
                        rows = [
                            r for r in rows
                            if not is_syndicated_press_release(r, country_code) and not is_consumer_deal_or_buzz(r, country_code)
                        ]
                    exc = None
                except crawler_runtime.CrawlCancelled:
                    raise
                except Exception as caught:
                    exc = caught
                    rows = []
                # feed 本身有条目但都不在抓取窗口内时，重试只会把同一请求再发一遍。
                window_filtered_empty = bool(exc is None and not rows and feed_stats.get("entries", 0) > 0)
                if rows or window_filtered_empty or attempt >= max_attempts - 1:
                    break
                if google_soft_limit and exc is None:
                    # 合法但为空的 RSS：先分清是限流伪空还是查询本身为空，两者都不值得立刻重试
                    empty_kind = _classify_google_empty()
                    break
                # 美国任务抛异常后的重试换新 session 并多等一会儿：CrawlDeadline 多半是上一次请求卡满了 20 秒
                if us_prefetch_mode and exc is not None:
                    _sleep_with_cancel_check(2.0)
                    try:
                        session.close()
                    except Exception:
                        pass
                    session = build_session()
                else:
                    _sleep_with_cancel_check(1.2)
            out[idx] = (rows, exc)
            if google_soft_limit and (rows or int(feed_stats.get("entries", 0) or 0) > 0):
                google_policy["ok_streak"] += 1
                if google_policy["ok_streak"] >= 5 and google_policy["state"] != "unknown":
                    # 连续 5 个任务有结果：限流可能已解除，回到"未知"态，下次空结果再用哨兵判定
                    google_policy["state"] = "unknown"
                    google_policy["pacing"] = max(1.0, float(google_policy["pacing"]) / 2)
            task_meta: dict[str, Any] = {
                "prefetch_elapsed_ms": int((time.monotonic() - task_started) * 1000),
                "prefetch_attempts": attempts,
                "prefetch_feed_entries": int(feed_stats.get("entries", 0) or 0),
            }
            if exc is not None:
                task_meta["prefetch_exc"] = type(exc).__name__
            if empty_kind:
                task_meta["feed_empty_kind"] = empty_kind
            meta_out[idx] = task_meta
            if engine_name.startswith("google") and feed_gate:
                _sleep_with_cancel_check(float(google_policy["pacing"]) if google_soft_limit else 0.4)
        return out, meta_out, (dict(google_policy) if google_soft_limit else None), skipped_by_budget

    # Spawns parallel prefetch threads to drain search-engine capacity
    prefetch_started = time.monotonic()
    google_policy_summary: dict[str, Any] | None = None
    with ThreadPoolExecutor(max_workers=max(1, len(tasks_by_engine))) as pf_pool:
        pf_futures = [crawler_runtime.submit(pf_pool, _prefetch_engine_feeds, etasks) for etasks in tasks_by_engine.values()]
        for fut in crawler_runtime.completed(pf_futures):
            rows_by_idx, meta_by_idx, policy, skipped = fut.result()
            prefetched.update(rows_by_idx)
            prefetch_meta.update(meta_by_idx)
            prefetch_skipped.update(skipped)
            if policy:
                google_policy_summary = policy
    _prefetch_context = crawler_runtime.current()
    prefetch_summary: dict[str, Any] = {
        "elapsed_seconds": round(time.monotonic() - prefetch_started, 1),
        # 预取线程继承提交线程的 context；若这里为 True，说明预取受某个上层 deadline 约束
        "context_deadline_set": bool(_prefetch_context is not None and _prefetch_context.deadline is not None),
        "task_count": len(prefetch_meta),
        "failed_task_count": sum(1 for m in prefetch_meta.values() if m.get("prefetch_exc")),
        "failed_by_type": dict(Counter(str(m.get("prefetch_exc")) for m in prefetch_meta.values() if m.get("prefetch_exc"))),
        "max_task_ms": max((int(m.get("prefetch_elapsed_ms") or 0) for m in prefetch_meta.values()), default=0),
        "tasks_over_10s": sum(1 for m in prefetch_meta.values() if int(m.get("prefetch_elapsed_ms") or 0) >= 10000),
        "retried_task_count": sum(1 for m in prefetch_meta.values() if int(m.get("prefetch_attempts") or 0) > 1),
        "empty_by_kind": dict(Counter(str(m.get("feed_empty_kind")) for m in prefetch_meta.values() if m.get("feed_empty_kind"))),
        "skipped_by_budget": len(prefetch_skipped),
    }
    if google_policy_summary:
        prefetch_summary["google_soft_limit"] = google_policy_summary
    prefetch_summary["budget_seconds"] = _prefetch_budget

    @crawler_runtime.source_scope(timeout=lambda: SEARCH_TASK_TIMEOUT_SECONDS)
    def worker(idx_task: tuple[int, dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
        idx, task = idx_task
        task_started_at = time.monotonic()
        task_deadline = task_started_at + SEARCH_TASK_TIMEOUT_SECONDS
        session = build_session()
        feed_url = build_promo_search_feed_url(task["engine"], task["query"], country_code)
        search_page_url = build_promo_search_page_url(task["engine"], task["query"], country_code)
        feed_rows, prefetch_exc = prefetched.get(idx, ([], None))
        task_prefetch_meta: dict[str, Any] = dict(prefetch_meta.get(idx) or {})
        if prefetch_exc is None and not feed_rows and idx in prefetch_skipped and us_prefetch_mode:
            # 预取预算内没轮到的任务：worker 经共享节流闸自己取一次（同一时刻一个请求、间隔 1.5 秒）
            fetch_started = time.monotonic()
            fetch_exc: Exception | None = None
            try:
                feed_rows = _fetch_google_feed_paced(feed_url, session, start, end)
                if task.get("site_restricted"):
                    feed_rows = [
                        r for r in feed_rows
                        if not is_syndicated_press_release(r, country_code) and not is_consumer_deal_or_buzz(r, country_code)
                    ]
            except crawler_runtime.CrawlCancelled:
                raise
            except Exception as caught:
                fetch_exc = caught
                feed_rows = []
                prefetch_exc = caught
            task_prefetch_meta = {
                **task_prefetch_meta,
                "prefetch_skipped": True,
                "worker_feed_fetch_ms": int((time.monotonic() - fetch_started) * 1000),
                "worker_feed_fetch_exc": type(fetch_exc).__name__ if fetch_exc is not None else "",
            }
        if prefetch_exc is not None and us_prefetch_mode and "worker_feed_fetch_ms" not in task_prefetch_meta:
            refetch_started = time.monotonic()
            refetch_exc: Exception | None = None
            try:
                feed_rows = parse_feed_articles(feed_url, session, start, end)
                if task.get("site_restricted"):
                    feed_rows = [
                        r for r in feed_rows
                        if not is_syndicated_press_release(r, country_code) and not is_consumer_deal_or_buzz(r, country_code)
                    ]
                prefetch_exc = None
            except crawler_runtime.CrawlCancelled:
                raise
            except Exception as caught:
                refetch_exc = caught
                feed_rows = []
                prefetch_exc = caught
            task_prefetch_meta = {
                **task_prefetch_meta,
                "worker_refetch_ms": int((time.monotonic() - refetch_started) * 1000),
                "worker_refetch_exc": type(refetch_exc).__name__ if refetch_exc is not None else "",
            }
        if prefetch_exc is not None:
            diagnostic = {
                **task,
                **task_prefetch_meta,
                "feed_count": 0,
                "kept_count": 0,
                "duration_seconds": round(time.monotonic() - task_started_at, 3),
                "timed_out": isinstance(prefetch_exc, crawler_runtime.CrawlDeadline),
                "broad_entry_count": 0,
                "skipped_reason_count": {f"task_failed:{type(prefetch_exc).__name__}": 1},
                "allowed_reason_count": {},
            }
            return task, [], diagnostic
        feed_cap = max(1, min(50, int(max_feed_items_per_task or 35)))
        if len(feed_rows) > feed_cap:
            feed_rows = feed_rows[:feed_cap]
        kept_rows: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        skipped_reasons: Counter = Counter()
        allowed_reasons: Counter = Counter()
        # ---- 2026-12-27 美国首轮：反解预算按优先级分配 ----
        # Google 短链反解把 news.google.com 打进 429 暂停期后，后续反解在传输层被本地
        # 拒绝（rate_limited 1365 次），410 条搜索结果只剩摘要。现在：① 预检后的行按
        # 预估优先级（final_priority_score 口径 + 品牌命中 + 任务类型 + 时效）排序，
        # 高价值文章先拿反解预算；② 暂停期内不反解，进入延期队列，暂停期过后按优先级
        # 重试一次（有界等待）；③ feed 直链的出版方域名动态放行，hydrate 不再被拒。
        ordered_rows: list[tuple[int, int, dict[str, Any], str]] = []
        for seq, feed_row in enumerate(feed_rows):
            article_url = clean_text(feed_row.get("article_url"))
            if not article_url or article_url in seen_urls:
                skipped_reasons["duplicate_or_empty_url"] += 1
                continue
            seen_urls.add(article_url)
            feed_title = clean_text(feed_row.get("title") or "")
            feed_summary = html_to_text(feed_row.get("summary") or "") or None
            pre_matched: list[str] = []
            # Pre-filter by brand before expensive hydration (HTTP fetch & browser render)
            is_broad_strategy = clean_text(task.get("query_strategy")) in {"platform_broad_eu_global", "platform_broad_short"}
            skip_brand_precheck = (
                task.get("task_type") in {"report_ranking", "topic_recall"}
                or str(task.get("query_strategy") or "").startswith("external_")
                or bool(task.get("topic_entry_allowed"))
                or is_broad_strategy
            )
            target_brands = task.get("match_platform_labels") or ([task.get("platform_label")] if task.get("platform_label") else [])
            if not skip_brand_precheck and target_brands:
                pre_check_row = {
                    "title": feed_title,
                    "summary": feed_summary or "",
                    "article_url": article_url,
                    "category": feed_row.get("category") or "",
                    "tags": feed_row.get("tags") or [],
                }
                pre_matched = matched_platform_labels_for_task(pre_check_row, task, country_code)
                if not pre_matched and task.get("broad_entry_allowed"):
                    pre_matched = [task["platform_label"]] if broad_entry_reason_for_article(pre_check_row, task, country_code) else []
                if not pre_matched:
                    skipped_reasons["platform_not_matched_precheck"] += 1
                    continue

            ordered_rows.append((search_row_pre_priority(feed_row, task, brand_matched=bool(pre_matched), end=end), seq, feed_row, article_url))
        ordered_rows.sort(key=lambda item: (-item[0], item[1]))
        deferred_redirect_rows: list[tuple[int, int, dict[str, Any], str]] = []

        def process_feed_row(item: tuple[int, int, dict[str, Any], str], *, retry: bool, allow_resolve: bool = True) -> None:
            _priority, _seq, feed_row, article_url = item
            # 超时只在第一遍丢弃；延期重试遍超时不再反解/补水，回退为摘要行，
            # 不能把暂停期内攒下的行整行丢掉（2026-12-27 静态审查：召回回退）。
            out_of_time = deadline_exceeded(task_deadline)
            if out_of_time and not retry:
                skipped_reasons["search_task_timeout"] += 1
                return
            published_at = parse_dt(feed_row.get("published_at"))
            feed_title = clean_text(feed_row.get("title") or "")
            feed_summary = html_to_text(feed_row.get("summary") or "") or None
            source_discovery = f"{task['engine']}_promo_search"
            skip_hydration = False
            # Google News RSS 文章 URL 是 news.google.com/rss/articles/ 短链，
            # 不反解就永远停在聚合器域名上（正文 snippet），德国质量门会把
            # 它整批丢成 unresolved_redirect_snippet。放在品牌预检之后：
            # 只为活过预检的行付费反解（每条 = 1 次文章页 GET + 1 次
            # batchexecute POST；resolve_google 自带进程级缓存与节流）。
            import news_transport as _news_transport
            if matches_domain(article_url, "news.google.com"):
                import article_recovery
                paused_seconds, _pause_reason = _news_transport.host_pause_remaining(session, "news.google.com")
                if retry and (not allow_resolve or out_of_time):
                    # 暂停期没过（或等不起 / 已超时）：不再白占全局反解闸，直接回退摘要行。
                    allowed_reasons["redirect_resolution_snippet_fallback"] += 1
                    skip_hydration = True
                elif paused_seconds > 0 and not retry:
                    deferred_redirect_rows.append(item)
                    return
                else:
                    try:
                        resolved_url = article_recovery.resolve_google(session, article_url, fetch, force=retry)
                    except crawler_runtime.CrawlCancelled:
                        raise
                    except Exception:
                        resolved_url = None
                    resolved_url = clean_text(resolved_url) if resolved_url else None
                    if not resolved_url and not retry:
                        paused_seconds, _pause_reason = _news_transport.host_pause_remaining(session, "news.google.com")
                        if paused_seconds > 0:
                            deferred_redirect_rows.append(item)
                            return
                    if not resolved_url and retry:
                        # 重试仍失败：不再去 hydrate 聚合器 URL（暂停期内只会被本地拒绝）
                        allowed_reasons["redirect_resolution_snippet_fallback"] += 1
                        skip_hydration = True
                    if resolved_url and resolved_url != article_url:
                        if resolved_url in seen_urls:
                            skipped_reasons["duplicate_or_empty_url"] += 1
                            return
                        seen_urls.add(resolved_url)
                        article_url = resolved_url
            is_engine_redirect = matches_domain(article_url, "news.google.com", "bing.com", "www.bing.com")
            if not is_engine_redirect:
                # feed 直链（出版方 URL 直接出现在引擎 feed 里）：feed 可信，域名动态放行。
                _news_transport.register_dynamic_publisher(urllib.parse.urlsplit(article_url).hostname)

            meta = None
            public_target = article_content.unwrap_public_url(article_url)
            if not skip_hydration and (not is_engine_redirect or public_target != article_url or matches_domain(article_url, 'news.google.com')):
                cache_key = normalize_url(public_target)
                with hydrated_cache_guard:
                    cached_meta = hydrated_url_cache.get(cache_key) if cache_key else None
                    url_lock = hydrated_url_locks.setdefault(cache_key, threading.Lock()) if (cache_key and cached_meta is None) else None
                if cached_meta is not None:
                    meta = deepcopy(cached_meta)
                elif url_lock is not None:
                    wait_budget = max(0.2, min(15.0, task_deadline - time.monotonic()))
                    acquired = url_lock.acquire(timeout=wait_budget)
                    try:
                        with hydrated_cache_guard:
                            cached_meta = hydrated_url_cache.get(cache_key)
                        if cached_meta is not None:
                            meta = deepcopy(cached_meta)
                        else:
                            meta = hydrate_search_result_article(
                                public_target,
                                feed_title,
                                published_at,
                                session,
                                start,
                                end,
                                summary=feed_summary,
                                category=feed_row.get("category"),
                                tags=feed_row.get("tags") or [],
                                source_discovery=source_discovery,
                                allow_search_only=True,
                            )
                            if meta:
                                with hydrated_cache_guard:
                                    hydrated_url_cache[cache_key] = deepcopy(meta)
                    finally:
                        if acquired:
                            url_lock.release()
                else:
                    meta = hydrate_search_result_article(
                        public_target,
                        feed_title,
                        published_at,
                        session,
                        start,
                        end,
                        summary=feed_summary,
                        category=feed_row.get("category"),
                        tags=feed_row.get("tags") or [],
                        source_discovery=source_discovery,
                        allow_search_only=True,
                    )

            if not meta and published_at is not None and dt_in_range(published_at, start, end):
                meta = build_search_only_article(
                    article_url,
                    feed_title,
                    published_at,
                    summary=feed_summary,
                    category=feed_row.get("category"),
                    tags=feed_row.get("tags") or [],
                    source_discovery=f"{source_discovery}_search_only",
                )
            if not meta:
                skipped_reasons["no_metadata_or_out_of_range"] += 1
                return
            if (
                country_code == "germany"
                and is_engine_redirect
                and clean_text(meta.get("content_access")) != "body"
                and matches_domain(clean_text(meta.get("article_url") or ""), "news.google.com", "bing.com", "www.bing.com")
            ):
                skipped_reasons["unresolved_redirect_snippet"] += 1
                return
            if article_is_media_entertainment_or_deal_noise(meta):
                skipped_reasons["media_entertainment_or_deal_noise"] += 1
                return
            # 德国搜索补水的噪音门：股票行情/研报速报（boerse.de、marketscreener、
            # aktiencheck 等）与促销导购页解释不了任何问卷异动，还会挤占判卷与
            # TPM 限额；站点抓取路径已有 germany_is_noise_article，这里补齐搜索路径。
            if str(country_code).strip().lower() in ('germany', 'de'):
                try:
                    import germany_paywall as _germany_gate
                    if _germany_gate.germany_is_noise_article(meta):
                        skipped_reasons["germany_noise_filtered"] += 1
                        return
                except Exception:
                    pass
            matched_labels = matched_platform_labels_for_task(meta, task, country_code)
            broad_entry_reason = ""
            market_scope = clean_text(task.get("market_scope") or "")
            is_broad_entry_task = clean_text(task.get("query_strategy")) in {"platform_broad_eu_global", "platform_broad_short"}
            if is_broad_entry_task:
                broad_entry_reason = broad_entry_reason_for_article(meta, task, country_code)
            elif task.get("broad_entry_allowed") and is_instagram_platform_label(task.get("platform_label"), task.get("source_platform")):
                broad_entry_reason = broad_entry_reason_for_article(meta, task, country_code)
            if str(task.get("query_strategy") or "").startswith("external_"):
                import research_context
                if not research_context.evidence(meta, {task["query_strategy"][9:]}):
                    skipped_reasons["no_external_delivery_context"] += 1
                    return
                meta["topic_related"] = "true"
                allowed_reasons["external_logistics_context"] += 1
            elif task.get("task_type") == "topic_recall":
                if matched_labels:
                    allowed_reasons["topic_recall_platform_matched"] += 1
                elif article_has_topic_recall_context(meta, country_code):
                    # 行业候选没有命中具体品牌时，不能把它同时归到所有已选品牌。
                    # 美国先按 Topic recall 入库，后续再根据真实电商平台定向；
                    # 其他国家保持既有行为，避免跨国回归。
                    matched_labels = topic_recall_fallback_labels(task, country_code)
                    meta["weak_candidate"] = "true"
                    meta["topic_related"] = "true"
                    allowed_reasons["topic_related_without_platform_match"] += 1
                else:
                    skipped_reasons["topic_context_not_matched"] += 1
                    return
            elif task.get("task_type") == "report_ranking":
                if not article_looks_like_report(meta):
                    skipped_reasons["report_not_matched"] += 1
                    return
                if not matched_labels:
                    if article_has_topic_recall_context(meta, country_code):
                        matched_labels = ["Topic recall"]
                        meta["topic_related"] = "true"
                        allowed_reasons["report_ranking_market_wide"] += 1
                    else:
                        skipped_reasons["report_not_matched"] += 1
                        return
            else:
                if task["platform_label"] not in matched_labels:
                    if broad_entry_reason:
                        matched_labels = [clean_text(task["platform_label"])]
                        allowed_reasons["broad_entry_platform_context_allowed"] += 1
                    else:
                        skipped_reasons["platform_not_matched"] += 1
                        return
                if is_instagram_platform_label(task.get("platform_label"), task.get("source_platform")):
                    instagram_context = instagram_commerce_context_strength(meta, country_code)
                    if not instagram_context and broad_entry_reason:
                        instagram_context = "weak"
                    if not instagram_context:
                        skipped_reasons[instagram_non_commerce_skip_reason(meta, country_code)] += 1
                        return
                    if instagram_context == "weak":
                        allowed_reasons["instagram_weak_commerce_allowed"] += 1
                if is_broad_entry_task and not broad_entry_reason:
                    skipped_reasons["broad_entry_context_not_matched"] += 1
                    return
            if broad_entry_reason:
                meta["broad_entry"] = "true"
                meta["broad_entry_reason"] = broad_entry_reason
                meta["market_scope"] = market_scope or BROAD_ENTRY_MARKET_SCOPE
            roundup_cap = int(country_setting(country_code, "roundup_brand_cap", 0) or 0)
            roundup_brands = [label for label in matched_labels if label and label != "Topic recall"]
            if roundup_cap and len(roundup_brands) >= roundup_cap:
                # 一篇文章同时命中 ≥N 个品牌，基本是年终盘点 / 工具合集 roundup，
                # 不能当成每个品牌的一条证据。降级为行业线索（国家配置门控，默认关闭）。
                allowed_reasons["roundup_downgraded_to_topic"] += 1
                meta["roundup_brand_count"] = len(roundup_brands)
                meta["topic_related"] = "true"
                matched_labels = ["Topic recall"]
            meta["matched_brands"] = matched_labels
            meta["country_code"] = country_code
            kept_rows.append(meta)

        for item in ordered_rows:
            process_feed_row(item, retry=False, allow_resolve=True)
        if deferred_redirect_rows:
            # 暂停期有界等待：最多等 90 秒且不越过任务 deadline；等完再查一次暂停期，
            # 仍在暂停期或已超时就不再反解（每行白占 0.8 秒全局闸后只会被本地拒绝），
            # 直接按优先级回退为摘要行。
            import news_transport as _news_transport_tail
            paused_seconds, _pause_reason = _news_transport_tail.host_pause_remaining(session, "news.google.com")
            wait_budget = task_deadline - time.monotonic() - 2.0
            if 0 < paused_seconds <= min(90.0, wait_budget):
                _sleep_with_cancel_check(paused_seconds)
                paused_seconds, _pause_reason = _news_transport_tail.host_pause_remaining(session, "news.google.com")
            allow_resolve = paused_seconds <= 0 and not deadline_exceeded(task_deadline)
            allowed_reasons["redirect_resolution_deferred"] += len(deferred_redirect_rows)
            deferred_redirect_rows.sort(key=lambda item: (-item[0], item[1]))
            for item in deferred_redirect_rows:
                process_feed_row(item, retry=True, allow_resolve=allow_resolve)
        enriched_rows = attach_search_engine_context(
            task_type=str(task.get("task_type") or ""),
            focus_dimension=str(task.get("focus_dimension") or ""),
            query_label=str(task.get("query_label") or ""),
            query=str(task.get("query") or ""),
            platform_label=task["platform_label"],
            source_platform=task["source_platform"],
            engine=task["engine"],
            feed_url=feed_url,
            search_page_url=search_page_url,
            query_strategy=str(task.get("query_strategy") or ""),
            articles=kept_rows,
            country_code=country_code,
        )
        diagnostic = {
            "task_type": str(task.get("task_type") or ""),
            "engine": str(task.get("engine") or ""),
            "platform_label": str(task.get("platform_label") or ""),
            "source_platform": str(task.get("source_platform") or ""),
            "query_label": str(task.get("query_label") or ""),
            "query_strategy": str(task.get("query_strategy") or ""),
            "market_scope": str(task.get("market_scope") or ""),
            **task_prefetch_meta,
            "query": str(task.get("query") or ""),
            "feed_count": len(feed_rows),
            "kept_count": len(enriched_rows),
            "duration_seconds": round(time.monotonic() - task_started_at, 3),
            "timed_out": deadline_exceeded(task_deadline),
            "broad_entry_count": sum(1 for row in enriched_rows if clean_text(row.get("broad_entry")).lower() == "true"),
            "skipped_reason_count": dict(skipped_reasons),
            "allowed_reason_count": dict(allowed_reasons),
        }
        return task, enriched_rows, diagnostic

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        # Runs concurrent fetch-render-parse workers to saturate CPU and network
        futures = {crawler_runtime.submit(executor, worker, (idx, task)): task for idx, task in enumerate(tasks)}
        for future in crawler_runtime.completed(futures):
            try:
                task, task_articles, diagnostic = future.result()
            except crawler_runtime.CrawlCancelled:
                raise
            except Exception as exc:
                task = futures[future]
                task_articles = []
                diagnostic = {**task, 'feed_count': 0, 'kept_count': 0, 'duration_seconds': 0,
                    'timed_out': isinstance(exc, crawler_runtime.CrawlDeadline), 'broad_entry_count': 0,
                    'skipped_reason_count': {'task_failed:'+type(exc).__name__: 1}, 'allowed_reason_count': {}}
            articles.extend(task_articles)
            task_diagnostics.append(diagnostic)
            completed_tasks += 1
            remaining_tasks = max(0, len(tasks) - completed_tasks)
            active_searches = min(worker_count, remaining_tasks)
            progress_percent = interpolate_progress(
                NEWS_PROGRESS_POST_CRAWL,
                NEWS_PROGRESS_PROMO_END,
                completed_tasks,
                len(tasks),
            )
            emit_progress(
                progress_callback,
                stage="promo_search",
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=active_searches,
                current_site=f"补充检索（已完成 {completed_tasks}/{len(tasks)} 组，正在搜索 {active_searches} 组）",
                last_completed_site=f"{task['engine']} · {task.get('task_type', 'search')} · {task.get('focus_dimension', '')}",
                message=f"正在通过 {task['engine']} 执行相关新闻/数据报告补充检索；已完成 {completed_tasks}/{len(tasks)} 组检索",
                progress_percent=min(NEWS_PROGRESS_PROMO_END, progress_percent),
            )

    related_news_tasks = sum(1 for task in tasks if task.get("task_type") == "related_news")
    topic_recall_tasks = sum(1 for task in tasks if task.get("task_type") == "topic_recall")
    report_tasks = sum(1 for task in tasks if task.get("task_type") == "report_ranking")
    related_news_articles = sum(1 for row in articles if clean_text(row.get("search_task_type")) == "related_news")
    topic_recall_articles = sum(1 for row in articles if clean_text(row.get("search_task_type")) == "topic_recall")
    report_articles = sum(1 for row in articles if clean_text(row.get("search_task_type")) == "report_ranking")
    platform_engine_summary: dict[str, dict[str, int]] = {}
    platform_query_summary: dict[str, dict[str, Any]] = {}
    for diagnostic in task_diagnostics:
        platform_key = f"{diagnostic.get('platform_label') or ''}|{diagnostic.get('engine') or ''}"
        bucket = platform_engine_summary.setdefault(
            platform_key,
            {"task_count": 0, "feed_count": 0, "kept_count": 0},
        )
        bucket["task_count"] += 1
        bucket["feed_count"] += int(diagnostic.get("feed_count") or 0)
        bucket["kept_count"] += int(diagnostic.get("kept_count") or 0)
        query_key = (
            f"{diagnostic.get('platform_label') or ''}|"
            f"{diagnostic.get('query_strategy') or ''}|"
            f"{diagnostic.get('query_label') or ''}"
        )
        query_bucket = platform_query_summary.setdefault(
            query_key,
            {
                "platform_label": diagnostic.get("platform_label") or "",
                "query_strategy": diagnostic.get("query_strategy") or "",
                "query_label": diagnostic.get("query_label") or "",
                "market_scope": diagnostic.get("market_scope") or "",
                "task_count": 0,
                "feed_count": 0,
                "kept_count": 0,
                "broad_entry_count": 0,
                "skipped_count": 0,
                "skipped_reason_count": {},
                "allowed_reason_count": {},
            },
        )
        query_bucket["task_count"] += 1
        query_bucket["feed_count"] += int(diagnostic.get("feed_count") or 0)
        query_bucket["kept_count"] += int(diagnostic.get("kept_count") or 0)
        query_bucket["broad_entry_count"] += int(diagnostic.get("broad_entry_count") or 0)
        skipped_reason_count = diagnostic.get("skipped_reason_count") or {}
        if isinstance(skipped_reason_count, dict):
            query_bucket["skipped_count"] += sum(int(value or 0) for value in skipped_reason_count.values())
            merged_reasons = Counter(query_bucket.get("skipped_reason_count") or {})
            merged_reasons.update({str(key): int(value or 0) for key, value in skipped_reason_count.items()})
            query_bucket["skipped_reason_count"] = dict(merged_reasons)
        allowed_reason_count = diagnostic.get("allowed_reason_count") or {}
        if isinstance(allowed_reason_count, dict):
            merged_allowed_reasons = Counter(query_bucket.get("allowed_reason_count") or {})
            merged_allowed_reasons.update({str(key): int(value or 0) for key, value in allowed_reason_count.items()})
            query_bucket["allowed_reason_count"] = dict(merged_allowed_reasons)
    return articles, {
        "task_count": len(tasks),
        "article_count": len(articles),
        "related_news_task_count": related_news_tasks,
        "topic_recall_task_count": topic_recall_tasks,
        "report_task_count": report_tasks,
        "related_news_article_count": related_news_articles,
        "topic_recall_article_count": topic_recall_articles,
        "report_article_count": report_articles,
        "platform_engine_summary": platform_engine_summary,
        "platform_query_summary": platform_query_summary,
        "prefetch_summary": prefetch_summary,
        "google_resolve_stats": _article_recovery.resolve_stats(),
        "task_diagnostics": sorted(
            task_diagnostics,
            key=lambda item: (str(item.get("task_type") or ""), str(item.get("platform_label") or ""), str(item.get("engine") or ""), str(item.get("query_label") or "")),
        ),
    }


def dedupe_media_sources(entries: list[SourceEntry]) -> list[SourceEntry]:
    deduped: list[SourceEntry] = []
    seen_urls: set[str] = set()
    for entry in entries:
        canonical_url = canonicalize_source_url(entry.source_url)
        if canonical_url in seen_urls:
            continue
        seen_urls.add(canonical_url)
        deduped.append(SourceEntry(platform=entry.platform, side=entry.side, source_url=canonical_url))
    return deduped


NON_NEWS_DOMAINS = {
    "sellercentral.amazon.co.jp",
    "sellercentral.amazon.co.uk",
    "sellercentral.amazon.fr",
    "sellercentral.amazon.de",
    "sellercentral.amazon.es",
    "sellercentral.amazon.it",
    "sellercentral.amazon.com",
    "sellercentral.amazon.com.mx",
    "sellercentral.amazon.com.br",
    "vender.amazon.com.mx",
    "sell.amazon.es",
    "sell.aliexpress.com",
    "glogin.rms.rakuten.co.jp",
    "qsm.qoo10.jp",
    "seller.shein.com",
    "seller-eu.shein.com",
    "seller-mx.shein.com",
    "seller-br.shein.com",
    "seller.tiktokglobalshop.com",
    "seller.tiktok.com",
    "seller-uk.tiktok.com",
    "seller-mx.tiktok.com",
    "seller-es.tiktok.com",
    "seller-br.tiktok.com",
    "seller.temu.com",
    "seller-eu.temu.com",
    "mx.seller.temu.com",
    "br.seller.temu.com",
    "ichiba.faq.rakuten.net",
    "navi-manual.faq.rakuten.net",
    "support.tiktok.com",
    "help.instagram.com",
    "www.facebook.com",
    "www.instagram.com",
    "kantar.feishu.cn",
    "www.amazon.co.jp",
    "amazon.co.jp",
    "www.amazon.co.uk",
    "www.amazon.com.mx",
    "www.rakuten.co.jp",
    "rakuten.co.jp",
    "www.qoo10.jp",
    "qoo10.jp",
    "jp.shein.com",
    "shein.com",
    "www.shein.co.uk",
    "m.shein.co.uk",
    "mx.shein.com",
    "br.shein.com",
    "es.shein.com",
    "es.aliexpress.com",
    "www.temu.com",
    "temu.com",
    "www.tiktok.com",
    "tiktok.com",
    "www.wsj.com",
    "wsj.com",
    "www.bloomberg.com",
    "bloomberg.com",
    "www.forbes.com",
    "forbes.com",
    "www.reuters.com",
    "reuters.com",
    "www.ft.com",
    "ft.com",
    "stockcrew.co.jp",
    "www.stockcrew.co.jp",
}

NON_NEWS_HOST_PREFIXES = (
    "sellercentral.",
    "seller.",
    "seller-",
    "vender.",
    "help.",
    "helpcenter.",
)


def is_non_news_portal(url: str) -> bool:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if not host:
        return False
    if host in NON_NEWS_DOMAINS:
        return True
    return any(host.startswith(prefix) for prefix in NON_NEWS_HOST_PREFIXES)


# Selects sources for the crawl run
def select_sources_for_run(
    entries: list[SourceEntry],
    requested_platforms: list[str] | None,
    allowed_sides: list[str],
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[SourceEntry]:
    allowed = set(allowed_sides)
    requested_present = any(clean_text(item) for item in (requested_platforms or []))
    selected_display_platforms, selected_source_platforms, custom_platforms = resolve_requested_platforms(requested_platforms, country_code)
    selected_platform_keys = {
        clean_text(item).lower()
        for item in (
            selected_source_platforms
            + selected_display_platforms
            + custom_platforms
            + list(requested_platforms or [])
        )
        if clean_text(item)
    }

    selected_entries: list[SourceEntry] = []
    if "media" in allowed:
        media_entries = [entry for entry in entries if entry.side == "media" and not is_non_news_portal(entry.source_url)]
        selected_entries.extend(dedupe_media_sources(media_entries))

    for entry in entries:
        if entry.side not in allowed or entry.side == "media":
            continue
        if is_non_news_portal(entry.source_url):
            continue
        if requested_present and clean_text(entry.platform).lower() not in selected_platform_keys:
            continue
        selected_entries.append(entry)

    return selected_entries


def source_site(url: str) -> str:
    return urllib.parse.urlparse(url).netloc


_OTTO_NON_RETAIL_COLLISION_RE = re.compile(
    r"\b(?:Otto\s+Waalkes|Otto\s+Normalverbraucher|Ottomotor\w*|Otto-Motor\w*|Otto-von-Guericke|"
    r"Otto\s+Hahn|Otto\s+Sander|Otto\s+Rehhagel|Otto\s+Lilienthal|Otto\s+Dix|Otto\s+Schily|"
    r"Otto-Suhr|Ottobrunn|Ottensen)\b",
    re.IGNORECASE,
)
_OTTO_STRONG_BRAND_RE = re.compile(
    r"(?:otto\.de|(?<![A-Za-z0-9])OTTO(?![A-Za-z0-9])|Otto\s+Group|OTTO\s+Market|Otto-Gruppe|Otto\s+Versand)",
)
_OTTO_COMMERCE_SIGNAL_RE = re.compile(
    r"(?:onlinehandel|e-commerce|ecommerce|marktplatz|marktplätze|online-shop|onlineshop|versand|"
    r"händler|handel|einzelhandel|retoure|paket|hermes|umsatz|kund|shopping|rabatt|aktion|"
    r"black\s+friday|zalando|amazon|ebay|mediamarkt|kaufland|temu|shein|lieferung|sortiment|plattform|konzern)",
    re.IGNORECASE,
)
_SATURN_NON_RETAIL_COLLISION_RE = re.compile(
    r"\b(?:Planet\s+Saturn|Saturnmond\w*|Saturnring\w*|Sega\s+Saturn|Saturn\s+V|Saturn-Rakete)\b",
    re.IGNORECASE,
)
_SATURN_STRONG_BRAND_RE = re.compile(
    r"(?:MediaMarkt|Media\s+Markt|MediaMarktSaturn|MediaMarkt-Saturn|saturn\.de|mediamarkt\.de|Ceconomy|Saturn-Markt|Saturn-Filiale)",
    re.IGNORECASE,
)
_SATURN_RETAIL_SIGNAL_RE = re.compile(
    r"(?:elektronik|markt|filiale|handel|einzelhandel|onlinehandel|e-commerce|online-shop|onlineshop|"
    r"rabatt|angebot|aktion|prospekt|black\s+friday|technik|shopping|lieferung|kund|garantie|reparatur|umsatz)",
    re.IGNORECASE,
)


def alias_matches(text: str, alias: str) -> bool:
    normalized_text = clean_text(text)
    if not normalized_text:
        return False
    alias_clean = clean_text(alias)
    if not alias_clean:
        return False
    alias_lower = alias_clean.lower()
    if alias_lower == "otto":
        scrubbed = _OTTO_NON_RETAIL_COLLISION_RE.sub(" ", normalized_text)
        pattern = re.compile(r"(?<![A-Za-z0-9])Otto(?![A-Za-z0-9])", re.IGNORECASE)
        if not pattern.search(scrubbed):
            return False
        if _OTTO_STRONG_BRAND_RE.search(scrubbed):
            return True
        return bool(_OTTO_COMMERCE_SIGNAL_RE.search(scrubbed))
    if alias_lower == "saturn":
        scrubbed = _SATURN_NON_RETAIL_COLLISION_RE.sub(" ", normalized_text)
        pattern = re.compile(r"(?<![A-Za-z0-9])Saturn(?![A-Za-z0-9])", re.IGNORECASE)
        if not pattern.search(scrubbed):
            return False
        if _SATURN_STRONG_BRAND_RE.search(scrubbed):
            return True
        return bool(_SATURN_RETAIL_SIGNAL_RE.search(scrubbed))
    if alias_lower in ("amazon", "アマゾン"):
        if re.search(
            r"アマゾン川|Amazon川|精霊が棲む川|マラニョン川|アマゾン熱帯雨林|アマゾン流域|アマゾン地域|南米アマゾン|ペルー・アマゾン|"
            r"Floresta\s+Amazônica|rio\s+Amazonas|selva\s+amazónica|Amazon\s+rainforest|Amazon\s+basin|forêt\s+amazonienne|Amazonas-Regenwald",
            normalized_text,
            re.IGNORECASE,
        ):
            if not re.search(
                r"amazon\.(?:co\.jp|com|de|fr|it|es|co\.uk|com\.br|com\.mx|nl|pl|sg|com\.au|com\.tr)|"
                r"アマゾンジャパン|Amazon\s+Japan|(?<![A-Za-z])EC(?![A-Za-z])|e-?commerce|marketplace|通販|ネットスーパー|Prime|AWS|retail|loja|tiend",
                normalized_text,
                re.IGNORECASE,
            ):
                return False
    if alias_lower == "target":
        pattern = re.compile(r"(?<![A-Za-z0-9\u00c0-\u024f\u1e00-\u1eff])Target(?![A-Za-z0-9\u00c0-\u024f\u1e00-\u1eff])", re.IGNORECASE)
        if not pattern.search(normalized_text):
            return False
        if (
            not re.search(r"(?<![A-Za-z0-9])Target(?![A-Za-z0-9])", normalized_text)
            # 2026-12-27 美国首轮：小写 target 只要句中有 retail/ecommerce 就放行，
            # 语料全是零售新闻，等于没有门槛——"sales target"、"targeted holiday
            # flash sales" 被归为 Target。小写形式只认强信号短语。
            and not re.search(
                r"target\.com|target\s+(?:circle|corp(?:oration)?|co\b|stores?|brand|app|redcard|plus|marketplace|market|shop)|"
                r"\bat\s+target\b|\bshop\s+target\b|\btarget\s+shares?\b|\btarget\s+customers?\b|\btarget\s+shoppers?\b|"
                r"\bfrom\s+target\b|\btarget's\b",
                normalized_text,
                re.IGNORECASE,
            )
        ):
            return False
        return True
    if alias_clean.isascii():
        pattern = re.compile(rf"(?<![A-Za-z0-9\u00c0-\u024f\u1e00-\u1eff]){re.escape(alias_clean)}(?![A-Za-z0-9\u00c0-\u024f\u1e00-\u1eff])", re.IGNORECASE)
        return bool(pattern.search(normalized_text))
    return alias_clean in normalized_text


def platform_match_aliases(platform: str, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    aliases = CANONICAL_PLATFORM_ALIASES.get(platform, [])
    ordered: list[str] = []
    alias_exclude_tokens = [clean_text(str(token)).lower() for token in country_list_setting(country_code, "platform_alias_exclude_tokens")]
    country_aliases = aliases
    if alias_exclude_tokens:
        country_aliases = [
            alias
            for alias in aliases
            if not any(token in clean_text(alias).lower() for token in alias_exclude_tokens)
        ]
    seed_items = [display_platform_label(platform, country_code)]
    normalized_platform = clean_text(platform).lower()
    should_include_platform = '/' not in clean_text(platform)
    if should_include_platform and (
        not alias_exclude_tokens
        or not any(token in normalized_platform for token in alias_exclude_tokens)
    ):
        seed_items.insert(0, platform)
    for item in seed_items + platform_search_terms(platform, country_code) + country_aliases:
        normalized = clean_text(item)
        if normalized and normalized not in ordered:
            ordered.append(normalized)
    return ordered


def find_matched_platforms(
    text: str,
    candidates: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    matched: list[str] = []
    if candidates is not None:
        candidate_platforms = candidates
    else:
        candidate_platforms = list(CANONICAL_PLATFORM_ALIASES.keys())
        if normalize_country_code(country_code) != DEFAULT_COUNTRY_CODE:
            for extra_label in list_available_platform_labels(country_code):
                if extra_label not in candidate_platforms:
                    candidate_platforms.append(extra_label)
    for platform in candidate_platforms:
        aliases = platform_match_aliases(platform, country_code)
        if any(alias_matches(text, alias) for alias in aliases):
            display_label = display_platform_label(platform, country_code)
            if display_label not in matched:
                matched.append(display_label)
    return matched


def resolve_platform_for_article(entry: SourceEntry, matched_platforms: list[str], country_code: str = DEFAULT_COUNTRY_CODE) -> str:
    if entry.side != "media":
        return display_platform_label(entry.platform, country_code)
    unique = []
    for platform in matched_platforms:
        if platform not in unique:
            unique.append(platform)
    if not unique:
        return "Unassigned Media Match"
    return ", ".join(unique)


def article_has_media_platform_context(article: dict[str, Any]) -> bool:
    combined_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} "
        f"{article.get('category') or ''} {' '.join(article.get('tags') or [])} "
        f"{article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    )
    if not combined_text:
        return False
    if contains_any_relevance_keyword(combined_text, NOISY_TOPIC_TERMS) and not contains_any_relevance_keyword(combined_text, MEDIA_PLATFORM_CONTEXT_TERMS):
        return False
    return contains_any_relevance_keyword(combined_text, MEDIA_PLATFORM_CONTEXT_TERMS)


def fallback_topic_matched_brands(media_targets: list[str] | None, country_code: str = DEFAULT_COUNTRY_CODE) -> list[str]:
    labels: list[str] = []
    for target in media_targets or []:
        normalized = clean_text(target)
        if not normalized:
            continue
        source_platform = DISPLAY_TO_SOURCE_PLATFORM.get(normalized, normalized)
        display_label = display_platform_label(source_platform, country_code)
        label = display_label or normalized
        if label not in labels:
            labels.append(label)
    return labels or ["Topic recall"]


_ENTERTAINMENT_URL_NOISE_RE = re.compile(
    r"(/news/entertainment/|/entertainment/streaming|/entertainment/tv/|/cultura-digital/entretenimiento/|/entretenimiento/)",
    re.I,
)
_DEAL_LISTICLE_URL_RE = re.compile(r"(/de-tiendas/|/bons-plans?[/-]|/chollos/)", re.I)
_ENTERTAINMENT_NOISE_RE = re.compile(
    r"\b(prime video|amazon mgm|mgm studios|films et séries|films et series|series y películas|series y peliculas|"
    r"rings of power|mass effect|voltron|the odyssey|oscar 202\d|protagoniza|temporada \d|season \d|"
    r"episodes? \d|ver ['‘\"].+['’\"] en prime video|nintendo switch|zelda|gta vi|gta 6|ps5 pro|dualsense|"
    r"disney\+\s+beats\s+netflix|netflix,\s+amazon prime\s+and\s+disney|liga mx.*prime video|"
    r"chivas\s+vs\.?\s+cruz azul|uefa champions league.*prime video|best films on (?:amazon )?prime video|"
    r"what'?s (?:on|new on) (?:amazon )?prime video|how to (?:watch|sign up for).*prime video|"
    r"comprar series de tv|ps5 slim|juegos f[ií]sicos de ps5|videojuegos f[ií]sicos de playstation|"
    r"romantic comedy.*prime video|harry potter.*prime video)\b",
    re.I,
)
_ENTERTAINMENT_COMMERCE_OVERRIDE_RE = re.compile(
    r"\b(marketplace|retail|e-?commerce|comercio electr[oó]nico|sellers?|vendedores|vendeurs|"
    r"delivery|livraison|env[ií]os|entregas|shipping|warehouse|almac[eé]n|revenue|ingresos|"
    r"facturaci[oó]n|chiffre d'affaires|advertising|publicidad|prime membership|membres[ií]a prime|"
    r"tarif|antitrust|cnmc|dsa|regulador)\b",
    re.I,
)
_SINGLE_SKU_DEAL_NOISE_RE = re.compile(
    r"(\bbon plan\b|\bbons plans\b|prix sacrifi|prix mini|avec ce code|[àa] moins de \d+\s*€|"
    r"\bremata\b|cae a \d+[\.,]?\d*\s*€|rebaja de \d+\s*€|\d+\s*euros? de descuento en este|"
    r"cons[ií]guela ahora en|est[áa] de oferta en los|"
    r"las\s+\d+\s+mejores ofertas de\b|mejores ofertas de (?:hoy|amazon|aliexpress)\b|"
    r"los mejores port[aá]tiles de la fiesta de las ofertas|rebaja todos estos videojuegos|"
    r"tienen\s+\d+\s*%\s*de descuento en\b|regalo de navidad por menos de \d+|remet en vente la ps5)",
    re.I,
)
_DEAL_COMMERCE_SIGNAL_RE = re.compile(
    r"\b(ventas|gasto|estudio|informe|aduanas|tasas|aranceles|consumidores|cnmc|ocu|facua|fevad|"
    r"marketplace|vendedores|log[ií]stica|devoluciones|facturaci[oó]n|cuota|crecimiento|"
    r"estafa|fraude|multa|regulaci[oó]n|regulacion)\b",
    re.I,
)


def article_is_entertainment_noise(article: dict[str, Any]) -> bool:
    head_text = clean_text(
        f"{article.get('title') or ''} {article.get('summary') or ''} {article.get('category') or ''}"
    ).lower()
    article_url = clean_text(article.get("article_url") or "").lower()
    if (
        (_ENTERTAINMENT_URL_NOISE_RE.search(article_url) or _ENTERTAINMENT_NOISE_RE.search(head_text))
        and not _ENTERTAINMENT_COMMERCE_OVERRIDE_RE.search(head_text)
    ):
        return True
    return False


def article_is_media_entertainment_or_deal_noise(article: dict[str, Any]) -> bool:
    if article_is_entertainment_noise(article):
        return True
    title_low = clean_text(article.get("title") or "").lower()
    article_url = clean_text(article.get("article_url") or "").lower()
    if (
        (_DEAL_LISTICLE_URL_RE.search(article_url) or (title_low and _SINGLE_SKU_DEAL_NOISE_RE.search(title_low)))
        and not _DEAL_COMMERCE_SIGNAL_RE.search(title_low)
    ):
        return True
    return False


def article_has_tiktok_commerce_context(article: dict[str, Any], country_code: str = DEFAULT_COUNTRY_CODE) -> bool:
    combined_text = article_text_for_matching(article).lower()
    if not combined_text:
        return False
    explicit_shop_terms = ("tiktok shop", "tiktok shopping", "tiktokショップ", "tiktok live shopping", "tiktokshop")
    if any(alias_matches(combined_text, term) for term in explicit_shop_terms):
        return True
    return article_matches_tiktok_shop_broad_context(article, country_code)


def should_keep_article(
    entry: SourceEntry,
    article: dict[str, Any],
    media_targets: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> tuple[bool, list[str]]:
    # 德国标准模式同样过滤噪音页（促销导购/股票资讯流/简报落地页/论坛帖）：
    # 这些页无法解释任何指标现象，只会稀释语料与判卷（2026-12-24 归因诊断）。
    if str(country_code).strip().lower() in ('germany', 'de'):
        try:
            import germany_paywall as _germany_gate
            if _germany_gate.germany_is_noise_article(article):
                article["candidate_match_type"] = "noise_filtered"
                return False, []
        except Exception:
            pass
    title_text = clean_text(article.get("title"))
    summary_text = clean_text(article.get("summary"))
    head_text = clean_text(
        f"{title_text} {summary_text} {article.get('category') or ''} "
        f"{' '.join(article.get('tags') or [])} {article.get('article_url') or ''}"
    )
    combined_text = clean_text(
        f"{title_text} {summary_text} {article.get('category') or ''} "
        f"{' '.join(article.get('tags') or [])} {article.get('body_excerpt') or ''} {article.get('article_url') or ''}"
    )
    if entry.side == "media":
        if article_is_media_entertainment_or_deal_noise(article):
            article["candidate_match_type"] = "noise_filtered"
            return False, []
        head_matched = find_matched_platforms(head_text, media_targets, country_code)
        body_matched = find_matched_platforms(combined_text, media_targets, country_code)
        head_only_article = {
            "title": title_text,
            "summary": summary_text,
            "category": article.get("category"),
            "tags": article.get("tags"),
            "article_url": article.get("article_url"),
        }
        head_has_context = article_has_media_platform_context(head_only_article)
        matched = list(head_matched)
        if head_has_context:
            for label in body_matched:
                if label not in matched:
                    matched.append(label)
        if matched and any(is_instagram_platform_label(label) for label in matched):
            if not instagram_commerce_context_strength(article, country_code):
                matched = [label for label in matched if not is_instagram_platform_label(label)]
        if matched and any(is_tiktok_shop_platform_label(label) for label in matched):
            if not article_has_tiktok_commerce_context(article, country_code):
                matched = [label for label in matched if not is_tiktok_shop_platform_label(label)]
        if matched and article_has_media_platform_context(article):
            article["candidate_match_type"] = "alias_match"
            article["candidate_type"] = "platform"
            return True, matched
        if matched:
            if contains_any_relevance_keyword(combined_text, NOISY_TOPIC_TERMS):
                article["candidate_match_type"] = "noise_filtered"
                return False, []
            article["candidate_match_type"] = "indirect_match"
            article["candidate_type"] = "platform"
            return True, matched
        if article_has_media_platform_context(article) and article_has_topic_recall_context(article, country_code):
            article['candidate_match_type'] = 'topic_related'
            article['candidate_type'] = 'topic'
            article['topic_related'] = 'true'
            article['weak_candidate'] = 'true'
            return True, ['Topic recall']
        article["candidate_match_type"] = "no_match"
        return False, []

    if article_is_entertainment_noise(article):
        article["candidate_match_type"] = "noise_filtered"
        return False, []
    matched = find_matched_platforms(combined_text, None, country_code)
    official_brands = [display_platform_label(entry.platform, country_code)]
    if matched:
        article["candidate_match_type"] = "alias_match"
        article["candidate_type"] = "official_news"
        return True, matched
    article["candidate_match_type"] = "exact_match"
    article["candidate_type"] = "official_news"
    return True, official_brands


def dt_in_range(dt: datetime | None, start: datetime, end: datetime) -> bool:
    if dt is None:
        return False
    if isinstance(dt, str):
        parsed = parse_dt(dt)
        if parsed is None:
            return False
        dt = parsed
    return start <= dt.astimezone(start.tzinfo) <= end


def source_domain(url: str) -> str:
    return urllib.parse.urlparse(url).netloc.lower()


def matches_domain(url: str, *domains: str) -> bool:
    domain = source_domain(url)
    return any(domain == item or domain.endswith(f".{item}") for item in domains)


# Discovers RSS and Atom feed endpoints from page markup
def discover_feeds(soup: BeautifulSoup, base_url: str) -> list[str]:
    feeds: list[str] = []
    seen: set[str] = set()

    for link in soup.find_all("link", href=True):
        link_type = clean_text(link.get("type", "")).lower()
        rels = {rel.lower() for rel in link.get("rel", [])}
        if "alternate" in rels and link_type in FEED_TYPES:
            href = abs_url(base_url, link["href"])
            if href not in seen:
                seen.add(href)
                feeds.append(href)

    for anchor in soup.find_all("a", href=True):
        href = abs_url(base_url, anchor["href"])
        lowered = href.lower()
        if any(token in lowered for token in ["/feed", "/rss", "atom"]) and href not in seen:
            seen.add(href)
            feeds.append(href)

    parsed = urllib.parse.urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    for suffix in COMMON_FEED_PATHS:
        href = origin + suffix
        if href not in seen:
            seen.add(href)
            feeds.append(href)

    return feeds[:6]


# Repairs untrusted RSS/Atom XML before the feed parser reads it
def _repair_feed_xml_outside_cdata(text: str) -> str:
    """对不规范的 RSS/Atom XML 做保守修复（2026-12-26 德国 feed 实测两类故障）：

    1. 文本里的裸 ``&``（例如 ``Home-&-Living-Markt``）会让 ET.fromstring 直接失败；
    2. 站点模板在根元素重复声明同名 xmlns 属性（retail-news.de 的 xmlns:media）。
    CDATA 段内容必须原样保留，所以按 CDATA 分片只处理段外文本。
    """
    parts = re.split(r"(<!\[CDATA\[.*?\]\]>)", text, flags=re.S)
    for i, part in enumerate(parts):
        if part.startswith("<![CDATA["):
            continue
        part = re.sub(
            r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;|[A-Za-z][A-Za-z0-9]+;)",
            "&amp;",
            part,
        )
        part = re.sub(r'(\sxmlns:([A-Za-z0-9]+)="[^"]*")\s*xmlns:\2="[^"]*"', r"\1", part)
        parts[i] = part
    return "".join(parts)


def parse_feed_articles(
    feed_url: str,
    session,
    start: datetime,
    end: datetime,
    stats: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """stats["entries"] 回报 feed 里的总条目数（日期过滤前），用于区分
    “feed 为空”与“feed 有内容但窗口内没有”——后者重试没有意义。"""
    try:
        response = fetch(session, feed_url)
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline):
        raise
    except Exception:
        return []

    if response.status_code != 200:
        return []

    try:
        root = ET.fromstring(response.text)
    except ET.ParseError:
        import html.entities as _html_entities

        def _replace_named_entity(match: re.Match[str]) -> str:
            name = match.group(1)
            if name in {"amp", "lt", "gt", "quot", "apos"}:
                return match.group(0)
            cp = _html_entities.name2codepoint.get(name)
            return f"&#{cp};" if cp is not None else ""

        cleaned_xml = _repair_feed_xml_outside_cdata((response.text or "").lstrip("\ufeff \r\n\t"))
        cleaned_xml = re.sub(r"&([A-Za-z][A-Za-z0-9]+);", _replace_named_entity, cleaned_xml)
        cleaned_xml = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", cleaned_xml)
        try:
            root = ET.fromstring(cleaned_xml)
        except ET.ParseError:
            return []
    if stats is not None:
        stats["entries"] = (
            len(root.findall(".//item"))
            + len(root.findall(".//{http://www.w3.org/2005/Atom}entry"))
            + len(root.findall(".//{http://purl.org/rss/1.0/}item"))
        )

    articles: list[dict[str, Any]] = []
    namespaces = {
        "atom": "http://www.w3.org/2005/Atom",
        "content": "http://purl.org/rss/1.0/modules/content/",
    }

    if root.tag.endswith("rss"):
        channel = root.find("channel")
        if channel is None:
            return []
        for item in channel.findall("item"):
            title = clean_text(item.findtext("title"))
            link = clean_text(item.findtext("link"))
            date_text = item.findtext("pubDate") or item.findtext("date")
            published_at = parse_dt(date_text)
            if not link or not dt_in_range(published_at, start, end):
                continue
            raw_desc = item.findtext("description") or ""
            raw_encoded = item.findtext("content:encoded", default="", namespaces=namespaces) or ""
            summary = html_to_text(raw_desc) or clean_text(raw_desc)
            encoded_body = html_to_text(raw_encoded) if raw_encoded else ""
            categories = [clean_text(node.text or "") for node in item.findall("category")]
            articles.append(
                {
                    "article_url": link,
                    "title": title,
                    "published_at": published_at.isoformat(),
                    "summary": summary or None,
                    **public_pipeline.feed_fields("rss",summary,encoded_body,title=title),
                    "category": " / ".join(item for item in categories if item) or None,
                    "tags": [item for item in categories if item],
                    "source_discovery": "feed",
                }
            )
    elif root.tag.endswith('RDF'):
        rss1 = 'http://purl.org/rss/1.0/'
        dc = 'http://purl.org/dc/elements/1.1/'
        for item in root.findall(f'{{{rss1}}}item'):
            title = clean_text(item.findtext(f'{{{rss1}}}title'))
            link = clean_text(item.findtext(f'{{{rss1}}}link'))
            published_at = parse_dt(item.findtext(f'{{{dc}}}date'))
            if not link or not dt_in_range(published_at,start,end):
                continue
            raw_desc = item.findtext(f'{{{rss1}}}description') or ''
            summary = html_to_text(raw_desc) or clean_text(raw_desc)
            articles.append({
                'article_url': link,
                'title': title,
                'published_at': published_at.isoformat(),
                'summary': summary or None,
                **public_pipeline.feed_fields('rdf',summary,html_to_text(item.findtext('content:encoded', default='', namespaces=namespaces) or ''),title=title),
                'category': None,
                'tags': [],
                'source_discovery': 'feed',
            })
    else:
        for entry in root.findall("atom:entry", namespaces):
            title = clean_text(entry.findtext("atom:title", default="", namespaces=namespaces))
            link_node = next((node for node in entry.findall("atom:link", namespaces)
                              if node.get("rel","alternate")=="alternate" and node.get("href")),None)
            href = link_node.get("href") if link_node is not None else ""
            date_text = (
                entry.findtext("atom:published", default="", namespaces=namespaces)
                or entry.findtext("atom:updated", default="", namespaces=namespaces)
            )
            published_at = parse_dt(date_text)
            if not href or not dt_in_range(published_at, start, end):
                continue
            summary = html_to_text(entry.findtext("atom:summary", default="", namespaces=namespaces) or "")
            content_node = entry.find("atom:content", namespaces)
            full_text = html_to_text(" ".join(content_node.itertext())) if content_node is not None else ""
            categories = [
                clean_text(node.get("term") or "")
                for node in entry.findall("atom:category", namespaces)
            ]
            articles.append(
                {
                    "article_url": href,
                    "title": title,
                    "published_at": published_at.isoformat(),
                    "summary": summary or None,
                    **public_pipeline.feed_fields("atom",summary,full_text,title=title),
                    "category": " / ".join(item for item in categories if item) or None,
                    "tags": [item for item in categories if item],
                    "source_discovery": "feed",
                }
            )

    deduped: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for article in articles:
        article["article_url"] = urllib.parse.urljoin(str(response.url or feed_url), article["article_url"])
        if article.get("content_access")=="reference" or not article_content.safe_follow_url(article["article_url"]):
            continue
        if article["article_url"] in seen_urls:
            continue
        seen_urls.add(article["article_url"])
        deduped.append(article)
    return deduped


# Scores candidate links to prioritize article links
def score_candidate_link(base_url: str, href: str, text: str) -> int:
    path = urllib.parse.urlsplit(href).path.lower()
    if (article_content.is_reference_title(text) or not article_content.safe_follow_url(href)
            or public_pipeline.canonical_url(href)==public_pipeline.canonical_url(base_url)
            or re.search(r'/(?:contact|about-us|advertise|subscribe|newsletter|privacy|policy/privacy|terms|sitemap)(?:[./]|$)',path)):
        return -100
    if re.search(r'/(?:login|signin|sign-in|checkout|cart|tag)(?:/|$)', path) or re.search(r'/@[^/]+/video/', path) or re.search(r'\.(?:png|jpe?g|gif|mp4|pdf|zip)$', path):
        return -100
    score = 0
    parsed_base = urllib.parse.urlparse(base_url)
    parsed_href = urllib.parse.urlparse(href)
    if parsed_href.netloc == parsed_base.netloc:
        score += 3
    lowered_href = href.lower()
    lowered_text = text.lower()
    if any(token in lowered_href for token in ARTICLE_HINTS):
        score += 3
    if re.search(r"/20\d{2}/\d{2}/\d{2}", lowered_href) or re.search(r"\d{4}/\d{2}/\d{2}", lowered_href):
        score += 3
    if re.search(r"/(?:article[s]?/\d{4}/\d{2}/(?:[a-z]+)?\d+|docs/[\w/-]+/\d+\.html|20\d\d/\d{4}_\d+\.html)",path):
        score += 3
    if any(token in lowered_text for token in ["news", "article", "press", "release", "announcement", "business"]):
        score += 2
    if 16 <= len(text) <= 140:
        score += 1
    if any(token in lowered_href for token in EXCLUDE_HINTS):
        score -= 10
    return score


# Collects candidate article links from pages
def discover_candidate_links(soup: BeautifulSoup, base_url: str, max_links: int) -> list[str]:
    candidates: list[tuple[int, str]] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = abs_url(base_url, anchor["href"])
        text = clean_text(anchor.get_text(" ", strip=True))
        if not href.startswith("http") or href in seen:
            continue
        seen.add(href)
        score = score_candidate_link(base_url, href, text)
        if score > 0:
            candidates.append((score, href))
    candidates.sort(key=lambda item: item[0], reverse=True)
    ordered: list[str] = []
    for _, href in candidates:
        if href not in ordered:
            ordered.append(href)
        if len(ordered) >= max_links:
            break
    return ordered


# Parses embedded JSON-LD for publication timestamps
def extract_json_ld_dates(soup: BeautifulSoup) -> list[str]:
    results: list[str] = []
    for script in soup.find_all("script", {"type": "application/ld+json"}):
        text = script.get_text(strip=True)
        if not text:
            continue
        try:
            payload = json.loads(text)
        except Exception:
            continue
        stack = [payload]
        while stack:
            obj = stack.pop()
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if key in {"datePublished", "dateCreated", "uploadDate", "pubDate"} and isinstance(value, str):
                        results.append(value)
                    elif isinstance(value, (dict, list)):
                        stack.append(value)
            elif isinstance(obj, list):
                stack.extend(obj)
    return results


# Extracts article tags to profile target topics
def extract_article_tags(soup: BeautifulSoup) -> list[str]:
    tags: list[str] = []
    for selector, attr in [
        ('meta[name="keywords"]', "content"),
        ('meta[property="article:tag"]', "content"),
    ]:
        for node in soup.select(selector):
            raw_value = clean_text(node.get(attr, ""))
            if not raw_value:
                continue
            for part in re.split(r"[,/|、，]\s*", raw_value):
                normalized = clean_text(part)
                if normalized and normalized not in tags:
                    tags.append(normalized)

    for node in soup.select('a[rel="tag"], .tag a, .tags a, [class*="tag"] a'):
        value = clean_text(node.get_text(" ", strip=True))
        if value and value not in tags:
            tags.append(value)
        if len(tags) >= 12:
            break
    return tags[:12]


# Extracts article category metadata from pages
def extract_article_category(soup: BeautifulSoup) -> str | None:
    for selector, attr in [
        ('meta[property="article:section"]', "content"),
        ('meta[name="article:section"]', "content"),
        ('meta[property="og:section"]', "content"),
    ]:
        node = soup.select_one(selector)
        if node and node.get(attr):
            value = clean_text(node.get(attr))
            if value:
                return value
    breadcrumb = soup.select_one('nav[aria-label*="breadcrumb"] li:last-child, .breadcrumb li:last-child, .breadcrumbs li:last-child')
    if breadcrumb:
        value = clean_text(breadcrumb.get_text(" ", strip=True))
        if value:
            return value
    return None


# Extracts article body excerpts
def extract_article_body_excerpt(soup: BeautifulSoup, max_chars: int = 2500) -> str | None:
    content = article_content.extract_content(soup, max_chars=max_chars)
    return content.text or None


def infer_event_date_in_range(text: str, start: datetime, end: datetime) -> datetime | None:
    normalized = clean_text(text)
    if not normalized:
        return None
    date_patterns = [
        r'(?P<month>\d{1,2})月(?P<day>\d{1,2})日',
        r'(?P<month>\d{1,2})/(?P<day>\d{1,2})(?!\d)',
    ]
    years = list(dict.fromkeys([start.year, end.year]))
    for pattern in date_patterns:
        for match in re.finditer(pattern, normalized):
            month = int(match.group("month"))
            day = int(match.group("day"))
            for year in years:
                try:
                    candidate = datetime(year, month, day, 12, 0, tzinfo=start.tzinfo) if start.tzinfo else datetime(year, month, day, 12, 0)
                except ValueError:
                    continue
                if (start <= candidate <= end) if start.tzinfo is None else dt_in_range(candidate, start, end):
                    return candidate
    return None



# Fetches article pages and renders headlessly when content is hidden
def fetch_article_response(session, article_url: str):
    # First pass: normal HTTP fetch through the main transport gate.
    response = public_pipeline.article_response(session, article_url, fetch)
    # If this response already went through the stealth browser, reuse it.
    if getattr(response,'_render_checked',False):
        return getattr(response,'_rendered_article',None) or response
    # Parse the response so we can detect hidden or paywalled article bodies.
    content = public_pipeline.page(response).content if response.status_code==200 else None
    # HTTP gates that the stealth browser may be able to punch through:
    # 401, 402 and 451 (paywall/legal block), 403 (WAF) and 429 (bot throttle).
    restricted_status = response.status_code in (401,402,403,429,451)
    # Hidden-content heuristic: a JS-heavy page that yields only snippet,
    # paywall preview, blocked or partial_paywall text to the static parser.
    hidden_content = bool(
        response.status_code==200 and '<script' in response.text[:20000].lower()
        and (content.access in ('dynamic','snippet','paywall','blocked') or content.method=='partial_paywall')
    )
    # ESCALATE TO STEALTH: when the static fetch is gated or the body is hidden,
    # hand the URL to the anti-detection headless browser for live rendering.
    if restricted_status or hidden_content:
        # Mark the response so this escalation happens only once per URL.
        response._render_checked=True
        import article_recovery
        # DRIVE THE STEALTH WORKER: real Chromium, masked webdriver, forged
        # browser fingerprint and subscriber cookies bypass the anti-bot wall.
        rendered = article_recovery.render_response(str(response.url),session,original=response,max_seconds=15)
        # ACCEPT ONLY A FULL BODY: a partial preview means the paywall still won.
        if rendered is not None and rendered.status_code==200 and public_pipeline.page(rendered).content.access=='body':
            # Attach the stealth-rendered full-text response as the replacement.
            response._rendered_article=rendered
    # Return the rendered bypass response when available, otherwise the original.
    return getattr(response,'_rendered_article',None) or response


def content_acquisition_summary(rows):
    counts = Counter(str(row.get('content_access') or 'not_measured') for row in rows)
    return {'total': len(rows), 'body': counts.get('body', 0),
            'snippet': counts.get('snippet', 0), 'not_measured': counts.get('not_measured', 0),
            'statuses': dict(counts)}


def _recover_restricted_response(session, response, title, *, soup=None, country_code=None):
    """Ask the syndication mirrors for a full-text copy when the original is gated."""
    # PAYWALL BYPASS DISPATCHER: locate a free mirror of the gated article.
    import article_recovery
    # Use the search-result title hint when the caller supplied one.
    lookup_title = clean_text(title)
    # Fall back to the page's own og:title / twitter:title / h1 when needed.
    if not lookup_title and soup is not None:
        node = soup.select_one('meta[property="og:title"],meta[name="twitter:title"],title,h1')
        if node:
            lookup_title = clean_text(node.get('content') or node.get_text(' ', strip=True))
    # A title shorter than six characters cannot be reliably matched to a mirror.
    if len(lookup_title) < 6:
        return None
    # 国家解析优先级：显式传入（报告补抓/新闻总结链）> 任务国家（main() 设置）
    # > 从受限页 host 推断（无任务上下文的直调路径）。host 推断只认明确德国
    # 媒体域名，日本文章永远不会命中，返回 None 时保持日本原路径。
    effective_country = str(country_code or "").strip().lower() or _RUN_COUNTRY
    if not effective_country:
        host = (urllib.parse.urlsplit(str(response.url)).hostname or "").lower()
        if host:
            try:
                from germany_paywall import GERMAN_MEDIA_HOST_HINTS
                if any(host == d or host.endswith("." + d) for d in GERMAN_MEDIA_HOST_HINTS):
                    effective_country = "germany"
            except Exception:
                pass
    # Fire the PR TIMES / Yahoo / Germany syndication mirror hunt from the main crawler.
    return article_recovery.recover_restricted_article(session, response, lookup_title, fetch, country_code=effective_country)


# Extracts full article text, dates and categories from sites
def extract_article_metadata(
    article_url: str,
    session,
    start: datetime,
    end: datetime,
    *,
    published_at_hint: datetime | None = None,
    title_hint: str | None = None,
    source_discovery: str = "page_follow",
    allow_event_date_match: bool = False,
    country_code: str | None = None,
) -> dict[str, Any] | None:
    audit = crawler_runtime.acquisition_log(session)
    def skipped(reason):
        audit.mark(article_url,reason)
        return None
    if article_content.is_reference_title(title_hint):
        return skipped("reference")
    try:
        # Fetch the article, escalating to the stealth browser when gated.
        response = fetch_article_response(session, article_url)
        # PAYWALL FALLBACK PATH 1: a hard 401/402/403/451 response may still be
        # recoverable from a free syndicated copy even before any body is parsed.
        if response.status_code in (401,402,403,451):
            # Hunt press-release originals and Yahoo!ニュース full-text mirrors.
            recovered = _recover_restricted_response(session, response, title_hint or '', country_code=country_code)
            if recovered is not None:
                # Swap the gated response for the unrestricted mirror response.
                response = recovered
        if response.status_code!=200:
            return skipped(public_pipeline.http_status(response.status_code))
        import article_recovery
        if urllib.parse.urlsplit(str(response.url)).hostname in ("news.google.com","bing.com","www.bing.com"):
            if public_pipeline.page(response).content.access not in ("snippet","body"):
                return skipped(public_pipeline.page(response).content.access)
            alternate = article_recovery.aggregator_public_link(response, title_hint or '')
            if not alternate:
                return skipped("unresolved_publisher")
            # 聚合器页面上按标题匹配到的出版方链接：与 feed 直链同一可信级别，域名动态放行
            #（2026-12-27 第五轮：未放行时在 VPN fake-IP 校验里被拒成 invalid_destination）
            try:
                import news_transport as _nt_alt
                _nt_alt.register_dynamic_publisher(urllib.parse.urlsplit(alternate).hostname)
            except Exception:
                pass
            response = fetch_article_response(session, alternate)
            if response.status_code!=200:
                return skipped(public_pipeline.http_status(response.status_code))
        final_host = (urllib.parse.urlsplit(str(response.url)).hostname or '').lower()
        if final_host in ("news.google.com","consent.google.com"):
            return skipped("unresolved_publisher")
        status, _ = detect_source_status(article_url,response.status_code,str(response.url),response.text[:50000])
        page = public_pipeline.page(response)
        soup = page.soup
        initial_content = page.content
        # PAYWALL FALLBACK PATH 2: the static fetch or stealth render returned a
        # non-public status, only a preview/snippet, or a partial_paywall marker.
        if status != "public" or initial_content.access != "body" or initial_content.method == "partial_paywall":
            # Bypass the paywall by locating the free PR TIMES / Yahoo mirror.
            recovered = _recover_restricted_response(session, response, title_hint or '', soup=soup, country_code=country_code)
            if recovered is not None:
                # Adopt the mirror response as the article source.
                response = recovered
                # Re-run status detection on the mirror's URL and HTML.
                status, _ = detect_source_status(str(response.url), response.status_code, str(response.url), response.text[:50000])
                # Re-parse the mirror page and its full-text content.
                page = public_pipeline.page(response)
                soup = page.soup
        if status != "public":
            if status!="login_required" or not urllib.parse.urlparse(response.url).path.lower().startswith("/articles/detail/") or not soup.select_one("h1"):
                return skipped(status)
            if page.content.access!="body" or page.content.method.startswith(("next_data","json_ld")):
                return skipped("login_required")
        content = public_pipeline.follow_visible_pages(response, session, fetch)
        if content.access in ("consent_wall","blocked","regional_restriction","reference","paywall","dynamic"):
            return skipped(content.access)
    except (crawler_runtime.CrawlCancelled, crawler_runtime.CrawlDeadline) as exc:
        skipped("cancelled" if isinstance(exc,crawler_runtime.CrawlCancelled) else "timeout")
        raise
    except crawler_runtime.news_transport.Deferred as exc:
        return skipped(exc.reason)
    except crawler_runtime.requests.Timeout:
        return skipped("timeout")
    except crawler_runtime.requests.RequestException:
        return skipped("network_error")
    except (ValueError,TypeError,AttributeError,RecursionError):
        return skipped("parse_error")
    except RuntimeError:
        return skipped("adapter_error")

    published_candidates = article_content.publication_candidates(soup, content.published_candidates)
    # Rakuten's navigation lists other releases before the article's own date.
    release = urllib.parse.urlsplit(article_url)
    if release.hostname == "corp.rakuten.co.jp" and release.path.startswith("/news/press/"):
        stamp = soup.select_one("div.date")
        match = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日", stamp.get_text(strip=True)) if stamp else None
        if match:
            year, month, day = match.groups()
            published_candidates.insert(0, f"{year}-{int(month):02d}-{int(day):02d} 00:00")
    if not published_candidates:
        published_candidates = extract_json_ld_dates(soup)
    if not published_candidates:
        time_node = soup.select_one("time[datetime]")
        if time_node and time_node.get("datetime"):
            published_candidates.append(time_node["datetime"])
    if not published_candidates:
        jp_match = re.search(r'((?:19|20)\d{2})年(\d{1,2})月(\d{1,2})日(?:\s*(\d{1,2}):(\d{2}))?', soup.get_text()[:4000])
        if jp_match:
            h = jp_match.group(4) or '00'
            mn = jp_match.group(5) or '00'
            published_candidates.append(f"{jp_match.group(1)}-{int(jp_match.group(2)):02d}-{int(jp_match.group(3)):02d} {h}:{mn}")
    if not published_candidates:
        url_match = re.search(r'/((?:19|20)\d{2})/(\d{1,2})/(?:(\d{1,2})/)?[^/]*\.html?', article_url)
        if url_match:
            y = url_match.group(1)
            m = int(url_match.group(2))
            d = int(url_match.group(3)) if url_match.group(3) else 1
            published_candidates.append(f"{y}-{m:02d}-{d:02d} 00:00")

    published_at = None
    for candidate in published_candidates:
        published_at = parse_dt(candidate)
        if published_at is not None:
            break
    if published_at is None:
        published_at = published_at_hint

    title = ""
    for selector, attr in [
        ('meta[property="og:title"]', "content"),
        ('meta[name="twitter:title"]', "content"),
    ]:
        node = soup.select_one(selector)
        if node and node.get(attr):
            title = clean_text(node[attr])
            break
    if not title:
        title_node = soup.select_one("h1") or soup.select_one("title")
        title = clean_text(title_node.get_text(" ", strip=True)) if title_node else ""
    if not title:
        title = clean_text(title_hint)
    if not title:
        return skipped("missing_title")
    if article_content.is_reference_title(title):
        return skipped("reference")
    body_excerpt = content.text or None
    if not body_excerpt:
        return skipped("snippet")
    audit.mark(article_url,content.access)
    event_date = None
    original_published_at = published_at
    if not dt_in_range(published_at, start, end) and allow_event_date_match:
        event_date = infer_event_date_in_range(
            merge_summary_candidates(title, extract_meta_description(soup), body_excerpt, max_chars=1200) or "",
            start,
            end,
        )
        if event_date is not None:
            published_at = event_date
    if not dt_in_range(published_at, start, end):
        audit.count("missing_date" if published_at is None else "outside_period")
        return None
    orig_url = getattr(response, '_original_article_url', None) or article_url
    return {
        "article_url": response.url,
        "original_article_url": orig_url if str(response.url) != orig_url else "",
        "title": title,
        "published_at": published_at.isoformat(),
        "original_published_at": original_published_at.isoformat() if original_published_at is not None and event_date is not None else "",
        "event_date_in_range": event_date.isoformat() if event_date is not None else "",
        "summary": merge_summary_candidates(extract_meta_description(soup), body_excerpt),
        "category": extract_article_category(soup),
        "tags": extract_article_tags(soup),
        "body_excerpt": body_excerpt,
        "content_access": content.access,
        "content_method": content.method,
        "body_chars": content.char_count if content.access == "body" else 0,
        "snippet_chars": content.char_count if content.access != "body" else 0,
        "source_discovery": source_discovery,
    }


# Builds search-only article records from snippets
def build_search_only_article(
    article_url: str,
    title: str,
    published_at: datetime,
    *,
    summary: str | None = None,
    category: str | None = None,
    tags: list[str] | None = None,
    source_discovery: str = "site_search",
) -> dict[str, Any]:
    clean_summary = clean_text(summary) or None
    chars = len(clean_summary or '')
    return {
        "article_url": article_url,
        "title": clean_text(title),
        "published_at": published_at.isoformat(),
        "summary": clean_summary,
        "body_excerpt": clean_summary,
        "category": clean_text(category) or None,
        "tags": [clean_text(item) for item in (tags or []) if clean_text(item)],
        "source_discovery": source_discovery,
        "content_access": "snippet",
        "content_method": "rss_snippet_fallback" if chars >= 100 else "search_feed",
        "body_chars": 0,
        "snippet_chars": chars,
    }


# Harvests article summaries, tags and metadata into personal profiles
def hydrate_search_result_article(
    article_url: str,
    title: str,
    published_at: datetime | None,
    session,
    start: datetime,
    end: datetime,
    *,
    summary: str | None = None,
    category: str | None = None,
    tags: list[str] | None = None,
    source_discovery: str = "site_search",
    allow_search_only: bool = False,
    allow_event_date_match: bool = False,
) -> dict[str, Any] | None:
    meta = extract_article_metadata(
        article_url,
        session,
        start,
        end,
        published_at_hint=published_at,
        title_hint=title,
        source_discovery=source_discovery,
        allow_event_date_match=allow_event_date_match,
    )
    if meta:
        meta["summary"] = merge_summary_candidates(
            meta.get("summary"),
            summary,
            meta.get("body_excerpt"),
        )
        category_values = []
        for value in [meta.get("category"), category]:
            normalized = clean_text(value)
            if normalized and normalized not in category_values:
                category_values.append(normalized)
        meta["category"] = " / ".join(category_values) if category_values else None
        merged_tags: list[str] = []
        for value in list(meta.get("tags") or []) + list(tags or []):
            normalized = clean_text(value)
            if normalized and normalized not in merged_tags:
                merged_tags.append(normalized)
        meta["tags"] = merged_tags
        return meta
    failure=crawler_runtime.acquisition_log(session).status(article_url)
    if failure=="reference" or article_content.is_reference_title(title):
        return None
    if allow_search_only and published_at is not None and dt_in_range(published_at, start, end):
        item=build_search_only_article(
            article_url,
            title,
            published_at,
            summary=summary,
            category=category,
            tags=tags,
            source_discovery=f"{source_discovery}_search_only",
        )
        item["access_reason"]=failure or "snippet"
        return item
    return None


def _compact_brand_diverse_terms(
    search_terms: list[str] | None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    """Select one primary representative term per brand/topic before adding secondary aliases."""
    raw = unique_clean_texts(search_terms or [])
    if not raw:
        return []
    platforms = list_available_platform_labels(country_code)
    alias_to_brand: dict[str, str] = {}
    for plat in platforms:
        bucket_key = platform_alias_concept(plat) or plat.lower()
        for alias in expanded_platform_search_terms(plat, country_code):
            norm_a = clean_text(alias).lower()
            if norm_a and norm_a not in alias_to_brand:
                alias_to_brand[norm_a] = bucket_key
    by_brand: dict[str, list[str]] = {}
    extras: list[str] = []
    for term in raw:
        low = term.lower()
        brand = alias_to_brand.get(low)
        if not brand:
            concept = platform_alias_concept(term)
            if concept:
                brand = concept
        if not brand and low == "tiktok" and "tiktok_shop" in alias_to_brand.values():
            brand = "tiktok_shop"
        if brand:
            by_brand.setdefault(brand, []).append(term)
        else:
            extras.append(term)
    ordered: list[str] = []
    max_per_brand = max((len(v) for v in by_brand.values()), default=0)
    for idx in range(max_per_brand):
        for brand in by_brand:
            if idx < len(by_brand[brand]):
                tok = by_brand[brand][idx]
                if tok not in ordered:
                    ordered.append(tok)
    for term in extras:
        if term not in ordered:
            ordered.append(term)
    return ordered


# Loads configured search terms for queries
def configured_search_terms(
    config: dict[str, Any],
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[str]:
    raw_terms = config.get("search_terms")
    if bool(config.get("prefer_configured_terms")) and isinstance(raw_terms, list):
        preferred = [clean_text(str(item)) for item in raw_terms if clean_text(str(item))]
        if preferred:
            return preferred
    if search_terms:
        diverse = _compact_brand_diverse_terms(search_terms, country_code)
        return diverse or search_terms
    if isinstance(raw_terms, list):
        terms = [clean_text(str(item)) for item in raw_terms if clean_text(str(item))]
        if terms:
            return terms
    diverse_default = _compact_brand_diverse_terms(build_media_search_terms(None, country_code), country_code)
    return diverse_default or build_media_search_terms(None, country_code)


def adapter_config_for_url(source_url: str, adapter_configs: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    domain = source_domain(source_url)
    if domain in adapter_configs:
        return adapter_configs[domain]
    for candidate, config in adapter_configs.items():
        if domain.endswith(f".{candidate}"):
            return config
    return None


# Builds configurable search URLs for paginated reading
def build_config_search_url(config: dict[str, Any], term: str, page_index: int) -> str:
    template = clean_text(config.get("search_url_template"))
    if not template:
        raise ValueError("missing search_url_template")
    offset_step = int(config.get("offset_step", 10) or 10)
    return template.format(
        query=urllib.parse.quote(term, safe=""),
        raw_query=term,
        page=page_index + 1,
        offset=page_index * offset_step,
    )


# Extracts site fields using adapter selectors
def extract_configured_value(node, selector: str | None, attr: str | None = None) -> str:
    selector = clean_text(selector)
    if not selector:
        return ""
    target = node.select_one(selector)
    if target is None:
        return ""
    if attr:
        return clean_text(target.get(attr))
    return clean_text(target.get_text(" ", strip=True))


def parse_configured_date_text(value: str) -> datetime | None:
    text = clean_text(value)
    if not text:
        return None
    parsed = parse_dt(text)
    if parsed is not None:
        return parsed
    for fmt in ["%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y"]:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=ZoneInfo("UTC"))
        except ValueError:
            continue
    return None


# Pulls articles from WordPress JSON APIs
def _collect_wp_api_articles(
    session,
    start: datetime,
    end: datetime,
    config: dict[str, Any],
    search_terms: list[str] | None,
    country_code: str,
    seen_urls: set[str],
    source_discovery: str,
    diagnostics: dict[str, Any] | None,
    budget_exhausted,
) -> list[dict[str, Any]]:
    import html as _html_mod

    wp_api_url = clean_text(config.get("wp_api_url"))
    if not wp_api_url:
        return []
    per_page = max(1, min(100, int(config.get("wp_per_page", 25) or 25)))
    wp_max_pages = max(1, min(5, int(config.get("wp_max_pages", 2) or 2)))
    raw_max_terms = config.get("wp_max_terms", 9)
    wp_max_terms = max(0, int(9 if raw_max_terms is None else raw_max_terms))
    wp_recent_pages = max(1, min(5, int(config.get("wp_recent_pages", 1) or 1)))
    after_iso = start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    before_iso = end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    extra_params = config.get("wp_extra_params") if isinstance(config.get("wp_extra_params"), dict) else {}

    query_terms = configured_search_terms(config, search_terms, country_code)[:wp_max_terms] if wp_max_terms > 0 else []
    query_plan: list[str | None] = list(query_terms)
    if bool(config.get("wp_recent_fallback", True)) or not query_plan:
        query_plan.append(None)

    articles: list[dict[str, Any]] = []
    for term in query_plan:
        if budget_exhausted(3.0):
            break
        max_p = (wp_max_pages if not query_terms else wp_recent_pages) if term is None else wp_max_pages
        for page_num in range(1, max_p + 1):
            if budget_exhausted(3.0):
                break
            params: dict[str, Any] = {
                "after": after_iso,
                "before": before_iso,
                "per_page": per_page,
                "page": page_num,
                "_fields": "link,date_gmt,date,title,excerpt,content",
            }
            for ek, ev in extra_params.items():
                params[str(ek)] = ev
            if term is not None:
                params["search"] = term
            req_url = f"{wp_api_url}{'&' if '?' in wp_api_url else '?'}{urllib.parse.urlencode(params)}"
            try:
                response = fetch(session, req_url)
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                return articles
            except Exception:
                break
            if response.status_code == 400 and "_fields" in params:
                params.pop("_fields", None)
                req_url = f"{wp_api_url}{'&' if '?' in wp_api_url else '?'}{urllib.parse.urlencode(params)}"
                try:
                    response = fetch(session, req_url)
                except crawler_runtime.CrawlCancelled:
                    raise
                except crawler_runtime.CrawlDeadline:
                    return articles
                except Exception:
                    break
            if diagnostics is not None and not diagnostics.get("search_endpoint_status"):
                diagnostics["search_endpoint_status"] = f"wp_json_{response.status_code}"
            if response.status_code != 200:
                break
            try:
                payload = json.loads(response.text)
            except Exception:
                break
            if not isinstance(payload, list) or not payload:
                break
            for item in payload:
                if not isinstance(item, dict):
                    continue
                article_url = clean_text(item.get("link"))
                if not article_url or article_url in seen_urls:
                    continue
                date_raw = clean_text(item.get("date_gmt") or item.get("date"))
                published_at = parse_dt(date_raw, default_tz="UTC") if item.get("date_gmt") else parse_dt(date_raw)
                if not dt_in_range(published_at, start, end):
                    continue
                raw_title = (item.get("title") or {}).get("rendered") if isinstance(item.get("title"), dict) else str(item.get("title") or "")
                title = clean_text(html_to_text(_html_mod.unescape(raw_title or "")))
                if not title:
                    continue
                raw_excerpt = (item.get("excerpt") or {}).get("rendered") if isinstance(item.get("excerpt"), dict) else str(item.get("excerpt") or "")
                raw_content = (item.get("content") or {}).get("rendered") if isinstance(item.get("content"), dict) else str(item.get("content") or "")
                summary = clean_text(html_to_text(_html_mod.unescape(raw_excerpt or ""))) or None
                body_full = clean_text(html_to_text(_html_mod.unescape(raw_content or "")))
                body_excerpt = body_full[:2500] if body_full else (summary or "")
                access = "body" if len(body_full) >= 180 else "snippet"
                seen_urls.add(article_url)
                if access == "body":
                    crawler_runtime.acquisition_log(session).mark(article_url, "body")
                if diagnostics is not None:
                    diagnostics["selector_match_count"] = int(diagnostics.get("selector_match_count") or 0) + 1
                    diagnostics["parsed_date_count"] = int(diagnostics.get("parsed_date_count") or 0) + 1
                articles.append({
                    "article_url": article_url,
                    "title": title,
                    "published_at": published_at.isoformat(),
                    "summary": summary or (body_excerpt[:420] if body_excerpt else None),
                    "body_excerpt": body_excerpt or None,
                    "content_access": access,
                    "content_method": "wp_rest_api",
                    "body_chars": len(body_excerpt) if access == "body" else 0,
                    "snippet_chars": len(summary or body_excerpt) if access != "body" else 0,
                    "source_discovery": f"{source_discovery}_wp_api",
                })
            total_pages = int(response.headers.get("X-WP-TotalPages") or 0 or 0)
            if (total_pages and page_num >= total_pages) or len(payload) < per_page:
                break
    return articles


# Recursively paginates and fetches articles within source budgets
def collect_configured_adapter_articles(
    entry: SourceEntry,
    session,
    start: datetime,
    end: datetime,
    config: dict[str, Any],
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    diagnostics: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    item_selector = clean_text(config.get("item_selector"))
    link_selector = clean_text(config.get("link_selector"))
    title_selector = clean_text(config.get("title_selector"))
    date_selector = clean_text(config.get("date_selector"))
    summary_selector = clean_text(config.get("summary_selector"))
    date_attr = clean_text(config.get("date_attr")) or None
    link_attr = clean_text(config.get("link_attr")) or "href"
    title_attr = clean_text(config.get("title_attr")) or None
    summary_attr = clean_text(config.get("summary_attr")) or None
    source_discovery = clean_text(config.get("source_discovery")) or "configured_search"
    allow_search_only = bool(config.get("allow_search_only", False))
    max_pages = int(config.get("max_pages", 1) or 1)
    max_terms = int(config.get("max_terms", 0) or 0)
    max_items_per_term = int(config.get("max_items_per_term", 0) or 0)
    require_search_result_date = bool(config.get("require_search_result_date", False))
    require_feed_term_match = bool(config.get("require_feed_term_match", True))
    link_pattern = clean_text(config.get("link_pattern"))
    if diagnostics is not None:
        diagnostics.setdefault("search_endpoint_status", "")
        diagnostics.setdefault("selector_match_count", 0)
        diagnostics.setdefault("parsed_date_count", 0)

    def _source_budget_exhausted(min_remaining: float = 3.0) -> bool:
        ctx = crawler_runtime.current()
        if ctx is not None and ctx.deadline is not None:
            return (ctx.deadline - time.monotonic()) < min_remaining
        return False

    if clean_text(config.get("wp_api_url")) and not _source_budget_exhausted():
        wp_articles = _collect_wp_api_articles(
            session,
            start,
            end,
            config,
            search_terms,
            country_code,
            seen_urls,
            source_discovery,
            diagnostics,
            _source_budget_exhausted,
        )
        articles.extend(wp_articles)

    feed_max_pages = max(1, min(10, int(config.get("feed_max_pages", 1) or 1)))
    feed_page_param = clean_text(config.get("feed_page_param"))
    for raw_feed_url in [clean_text(item) for item in config.get("feed_urls", []) if clean_text(item)]:
        for fpage in range(1, (feed_max_pages + 1) if ("{page}" in raw_feed_url or feed_page_param or feed_max_pages > 1) else 2):
            if _source_budget_exhausted():
                return articles
            if "{page}" in raw_feed_url:
                feed_url = raw_feed_url.format(page=fpage)
            elif fpage > 1:
                sep = "&" if "?" in raw_feed_url else "?"
                param_name = feed_page_param or "paged"
                feed_url = f"{raw_feed_url}{sep}{param_name}={fpage}"
            else:
                feed_url = raw_feed_url
            try:
                feed_rows = parse_feed_articles(feed_url, session, start, end)
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                return articles
            except Exception:
                break
            if diagnostics is not None and not diagnostics.get("search_endpoint_status"):
                diagnostics["search_endpoint_status"] = "rss_feed"
            if not feed_rows:
                break
            added_this_feed_page = 0
            for row in feed_rows:
                if _source_budget_exhausted():
                    return articles
                if require_feed_term_match and search_terms and not matches_any_search_term(
                    f"{row.get('title') or ''} {row.get('summary') or ''} {row.get('article_url') or ''}",
                    search_terms,
                ):
                    continue
                article_url = clean_text(row.get("article_url"))
                if not article_url or article_url in seen_urls:
                    continue
                seen_urls.add(article_url)
                added_this_feed_page += 1
                published_at = parse_dt(row.get("published_at"))
                if diagnostics is not None:
                    diagnostics["selector_match_count"] = int(diagnostics.get("selector_match_count") or 0) + 1
                    if published_at is not None:
                        diagnostics["parsed_date_count"] = int(diagnostics.get("parsed_date_count") or 0) + 1
                if row.get("content_access") == "body":
                    crawler_runtime.acquisition_log(session).mark(article_url, "body")
                    articles.append({**row, "source_discovery": f"{source_discovery}_feed"})
                    continue
                try:
                    meta = hydrate_search_result_article(
                        article_url,
                        clean_text(row.get("title") or ""),
                        published_at,
                        session,
                        start,
                        end,
                        summary=clean_text(row.get("summary") or "") or None,
                        category=row.get("category"),
                        tags=row.get("tags") or [],
                        source_discovery=f"{source_discovery}_feed",
                        allow_search_only=True,
                    )
                except crawler_runtime.CrawlCancelled:
                    raise
                except crawler_runtime.CrawlDeadline:
                    return articles
                except Exception:
                    continue
                if meta:
                    articles.append(meta)
            if fpage == 1 and feed_max_pages == 1:
                break
            if added_this_feed_page == 0 and len(feed_rows) == 0:
                break

    search_feed_tpl = clean_text(config.get("search_feed_url_template"))
    if search_feed_tpl and not _source_budget_exhausted():
        sf_terms = configured_search_terms(config, search_terms, country_code)
        if max_terms > 0:
            sf_terms = sf_terms[:max_terms]
        for term in sf_terms:
            if _source_budget_exhausted():
                break
            sf_max_p = max_pages if "{page}" in search_feed_tpl else 1
            for page_idx in range(sf_max_p):
                if _source_budget_exhausted():
                    break
                sf_url = search_feed_tpl.format(
                    query=urllib.parse.quote(term, safe=""),
                    raw_query=term,
                    page=page_idx + 1,
                )
                try:
                    feed_rows = parse_feed_articles(sf_url, session, start, end)
                except crawler_runtime.CrawlCancelled:
                    raise
                except crawler_runtime.CrawlDeadline:
                    return articles
                except Exception:
                    break
                if diagnostics is not None and not diagnostics.get("search_endpoint_status"):
                    diagnostics["search_endpoint_status"] = "search_rss_feed"
                if not feed_rows:
                    break
                for row in feed_rows[: (max_items_per_term or 20)]:
                    if _source_budget_exhausted():
                        return articles
                    article_url = clean_text(row.get("article_url"))
                    if not article_url or article_url in seen_urls:
                        continue
                    seen_urls.add(article_url)
                    published_at = parse_dt(row.get("published_at"))
                    if diagnostics is not None:
                        diagnostics["selector_match_count"] = int(diagnostics.get("selector_match_count") or 0) + 1
                        if published_at is not None:
                            diagnostics["parsed_date_count"] = int(diagnostics.get("parsed_date_count") or 0) + 1
                    try:
                        meta = hydrate_search_result_article(
                            article_url,
                            clean_text(row.get("title") or ""),
                            published_at,
                            session,
                            start,
                            end,
                            summary=clean_text(row.get("summary") or "") or None,
                            category=row.get("category"),
                            tags=row.get("tags") or [],
                            source_discovery=f"{source_discovery}_search_feed",
                            allow_search_only=True,
                        )
                    except crawler_runtime.CrawlCancelled:
                        raise
                    except crawler_runtime.CrawlDeadline:
                        return articles
                    except Exception:
                        continue
                    if meta:
                        articles.append(meta)

    listing_urls = [clean_text(item) for item in config.get("listing_urls", []) if clean_text(item)]
    if listing_urls and not _source_budget_exhausted():
        if diagnostics is not None and not diagnostics.get("search_endpoint_status"):
            diagnostics["search_endpoint_status"] = "listing_urls"
        try:
            listing_rows = collect_generic_listing_articles(
                listing_urls,
                session,
                start,
                end,
                source_discovery=f"{source_discovery}_listing",
                search_terms=search_terms,
                max_links_per_page=int(config.get("max_links_per_page", 16) or 16),
                require_search_term_match=bool(config.get("require_search_term_match", bool(search_terms))),
            )
        except crawler_runtime.CrawlCancelled:
            raise
        except Exception:
            listing_rows = []
        for row in listing_rows:
            article_url = clean_text(row.get("article_url"))
            if not article_url or article_url in seen_urls:
                continue
            seen_urls.add(article_url)
            if diagnostics is not None:
                diagnostics["selector_match_count"] = int(diagnostics.get("selector_match_count") or 0) + 1
                if row.get("published_at"):
                    diagnostics["parsed_date_count"] = int(diagnostics.get("parsed_date_count") or 0) + 1
            articles.append(row)

    if not clean_text(config.get("search_url_template")) or _source_budget_exhausted():
        return articles

    configured_terms = configured_search_terms(config, search_terms, country_code)
    if max_terms > 0:
        configured_terms = configured_terms[:max_terms]
    for term in configured_terms:
        if _source_budget_exhausted():
            break
        seen_on_term: set[str] = set()
        for page_index in range(max_pages):
            if _source_budget_exhausted():
                break
            search_url = build_config_search_url(config, term, page_index)
            try:
                response = fetch(session, search_url)
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                return articles
            except Exception:
                if not articles and len(configured_terms) == 1:
                    raise
                break
            if diagnostics is not None and not diagnostics.get("search_endpoint_status"):
                diagnostics["search_endpoint_status"] = f"http_{response.status_code}"
            soup = BeautifulSoup(response.text, "lxml")
            items = soup.select(item_selector) if item_selector else []
            if diagnostics is not None:
                diagnostics["selector_match_count"] = int(diagnostics.get("selector_match_count") or 0) + len(items)
            if not items:
                break
            oldest_in_page: datetime | None = None
            new_links_on_page = 0
            for item_index, item in enumerate(items):
                if _source_budget_exhausted(2.5):
                    return articles
                if max_items_per_term > 0 and item_index >= max_items_per_term:
                    break
                anchor = item.select_one(link_selector) if link_selector else None
                if anchor is None or not anchor.get(link_attr):
                    continue
                href = abs_url(response.url, anchor.get(link_attr))
                if link_pattern and link_pattern not in href:
                    continue
                if href in seen_on_term:
                    continue
                seen_on_term.add(href)
                new_links_on_page += 1
                title = extract_configured_value(item, title_selector, title_attr) if title_selector else clean_text(anchor.get_text(" ", strip=True))
                date_text = extract_configured_value(item, date_selector, date_attr) if date_selector else ""
                summary = extract_configured_value(item, summary_selector, summary_attr) if summary_selector else ""
                published_at = parse_configured_date_text(date_text) if date_text else None
                if published_at is not None:
                    if oldest_in_page is None or published_at < oldest_in_page:
                        oldest_in_page = published_at
                    if diagnostics is not None:
                        diagnostics["parsed_date_count"] = int(diagnostics.get("parsed_date_count") or 0) + 1
                    if not dt_in_range(published_at, start, end):
                        continue
                if require_search_result_date and published_at is None:
                    continue
                if href in seen_urls:
                    continue
                try:
                    meta = hydrate_search_result_article(
                        href,
                        title,
                        published_at,
                        session,
                        start,
                        end,
                        summary=summary or None,
                        source_discovery=source_discovery,
                        allow_search_only=allow_search_only,
                    )
                except crawler_runtime.CrawlCancelled:
                    raise
                except crawler_runtime.CrawlDeadline:
                    return articles
                except Exception:
                    continue
                if not meta:
                    continue
                seen_urls.add(href)
                articles.append(meta)
            if new_links_on_page == 0:
                break
            if oldest_in_page is not None and oldest_in_page < start:
                break
    return articles


# Reads E-CZine articles across search terms
def collect_eczine_articles(session, start: datetime, end: datetime, search_terms: list[str] | None = None) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    try:
        for term in (search_terms or build_media_search_terms(None))[:6]:
            ctx = crawler_runtime.current()
            if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
                break
            search_url = f"https://eczine.jp/search/{urllib.parse.quote(term, safe='')}"
            response = fetch(session, search_url)
            soup = BeautifulSoup(response.text, "lxml")
            for item in soup.select("li.c-articleindex_listitem"):
                anchor = item.select_one("p.c-articleindex_item_heading a[href]")
                time_node = item.select_one("time[datetime]")
                if not anchor or not time_node:
                    continue
                article_url = abs_url(response.url, anchor["href"])
                if article_url in seen_urls:
                    continue
                published_at = parse_dt(time_node.get("datetime"))
                if not dt_in_range(published_at, start, end):
                    continue
                seen_urls.add(article_url)
                meta = hydrate_search_result_article(
                    article_url,
                    anchor.get_text(" ", strip=True),
                    published_at,
                    session,
                    start,
                    end,
                    source_discovery="eczine_search",
                )
                if meta:
                    articles.append(meta)
    except crawler_runtime.CrawlCancelled:
        raise
    except crawler_runtime.CrawlDeadline:
        pass
    return articles


# Reads MarkeZine articles across search terms
def collect_markezine_articles(session, start: datetime, end: datetime, search_terms: list[str] | None = None) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    try:
        for term in (search_terms or build_media_search_terms(None))[:6]:
            ctx = crawler_runtime.current()
            if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
                break
            search_url = f"https://markezine.jp/search/{urllib.parse.quote(term, safe='')}"
            response = fetch(session, search_url)
            soup = BeautifulSoup(response.text, "lxml")
            for item in soup.select("li.c-articleindex_listitem"):
                anchor = item.select_one("p.c-articleindex_item_heading a[href]")
                time_node = item.select_one("time[datetime]")
                if not anchor or not time_node:
                    continue
                article_url = abs_url(response.url, anchor["href"])
                if article_url in seen_urls:
                    continue
                published_at = parse_dt(time_node.get("datetime"))
                if not dt_in_range(published_at, start, end):
                    continue
                seen_urls.add(article_url)
                meta = hydrate_search_result_article(
                    article_url,
                    anchor.get_text(" ", strip=True),
                    published_at,
                    session,
                    start,
                    end,
                    source_discovery="markezine_search",
                )
                if meta:
                    articles.append(meta)
    except crawler_runtime.CrawlCancelled:
        raise
    except crawler_runtime.CrawlDeadline:
        pass
    return articles


# Reads NetShop article listings and bodies
def collect_netshop_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    effective_terms = strategic_event_recall_terms(search_terms, country_code)
    netshop_focus_terms = [
        "Yahoo!ショッピング",
        "Yahooショッピング",
        "LINE ショッピング",
        "LINE shopping",
        "買い物タブ",
        "ショッピングタブ",
        "楽天 スーパーエージェント",
        "楽天 AI",
        "AIエージェント",
        "スーパーエージェント",
        "TikTok Shop",
        "SHEIN",
        "流通総額",
        "GMV",
    ]
    effective_terms = unique_clean_texts(netshop_focus_terms + effective_terms)[: max(PRIORITY_SOURCE_EVENT_SEARCH_MAX_TERMS, 24)]
    feed_articles: list[dict[str, Any]] = []
    for row in parse_feed_articles("https://netshop.impress.co.jp/rss.xml", session, start, end):
        if not matches_any_search_term(
            f"{row.get('title') or ''} {row.get('summary') or ''} {row.get('category') or ''} {row.get('article_url') or ''}",
            effective_terms,
        ):
            continue
        a_url = clean_text(row.get("article_url"))
        if not a_url or a_url in seen_urls:
            continue
        seen_urls.add(a_url)
        hydrated_meta = None
        try:
            ctx = crawler_runtime.current()
            if ctx is None or ctx.deadline is None or (ctx.deadline - time.monotonic()) >= 3.0:
                hydrated_meta = hydrate_search_result_article(
                    a_url,
                    clean_text(row.get("title") or ""),
                    parse_dt(row.get("published_at")),
                    session,
                    start,
                    end,
                    summary=clean_text(row.get("summary") or "") or None,
                    category=row.get("category"),
                    tags=row.get("tags") or [],
                    source_discovery="netshop_rss",
                    allow_search_only=True,
                )
        except crawler_runtime.CrawlCancelled:
            raise
        except Exception:
            hydrated_meta = None
        feed_articles.append(hydrated_meta or dict(row, source_discovery="netshop_rss"))
    listing_articles = collect_generic_listing_articles(
        ["https://netshop.impress.co.jp/", "https://netshop.impress.co.jp/e/", "https://netshop.impress.co.jp/n/"],
        session,
        start,
        end,
        source_discovery="netshop_listing",
        search_terms=effective_terms,
        max_links_per_page=30,
        require_search_term_match=False,
        allow_event_date_match=True,
    )
    try:
        for term in effective_terms[:8]:
            ctx = crawler_runtime.current()
            if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
                break
            search_url = f"https://netshop.impress.co.jp/search?keys={urllib.parse.quote(term, safe='')}"
            try:
                response = fetch(session, search_url)
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                break
            except Exception:
                continue
            soup = BeautifulSoup(response.text, "lxml")
            for anchor in soup.select("a.article-link[href]"):
                title_node = anchor.select_one(".field--name-title")
                date_node = anchor.select_one(".datetimecreated")
                title = clean_text(title_node.get_text(" ", strip=True)) if title_node else ""
                published_text = date_node.get("title") if date_node else ""
                article_url = abs_url(response.url, anchor["href"])
                if not title or article_url in seen_urls:
                    continue
                published_at = parse_dt(published_text)
                if not dt_in_range(published_at, start, end):
                    continue
                seen_urls.add(article_url)
                meta = hydrate_search_result_article(
                    article_url,
                    title,
                    published_at,
                    session,
                    start,
                    end,
                    source_discovery="netshop_search",
                )
                if meta:
                    articles.append(meta)
    except crawler_runtime.CrawlCancelled:
        raise
    except crawler_runtime.CrawlDeadline:
        pass
    fallback_articles: list[dict[str, Any]] = []
    try:
        ctx = crawler_runtime.current()
        if ctx is None or ctx.deadline is None or (ctx.deadline - time.monotonic()) >= 4.0:
            fallback_articles = collect_domain_limited_search_articles(
                session,
                start,
                end,
                search_terms=effective_terms,
                domains=["netshop.impress.co.jp"],
                source_discovery="netshop_domain_search",
                country_code=country_code,
                max_terms=6,
            )
    except crawler_runtime.CrawlCancelled:
        raise
    except crawler_runtime.CrawlDeadline:
        pass
    return merge_article_lists_by_url(feed_articles, listing_articles, articles, fallback_articles)


# Reads TikTok Newsroom articles
def collect_tiktok_newsroom_articles(
    session,
    start: datetime,
    end: datetime,
    country_code: str = DEFAULT_COUNTRY_CODE,
    fallback_url: str = "",
) -> list[dict[str, Any]]:
    target = official_source_target("TikTok/TikTok Shop", country_code)
    source = target["url"] or clean_text(fallback_url) or (
        default_official_source_url("TikTok/TikTok Shop")
        if normalize_country_code(country_code) == DEFAULT_COUNTRY_CODE
        else ""
    )
    if not source:
        return []
    response = fetch(session, source)
    fallback_lang = str(country_setting(country_code, "tiktok_newsroom_lang", "en-US" if normalize_country_code(country_code) != DEFAULT_COUNTRY_CODE else "ja-JP"))
    lang = urllib.parse.parse_qs(urllib.parse.urlparse(source).query).get("lang", [fallback_lang])[0]
    soup = BeautifulSoup(response.text, "lxml")
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    def _add_tk_item(raw_id: str, raw_title: str, raw_date: Any, raw_content: str = "") -> None:
        article_id = clean_text(raw_id).lstrip("/")
        title = clean_text(raw_title)
        if not article_id or not title:
            return
        published_at = parse_dt(str(raw_date or ""), default_tz="UTC")
        if not dt_in_range(published_at, start, end):
            return
        art_url = article_id if article_id.startswith("http") else f"https://newsroom.tiktok.com/{article_id}?lang={lang}"
        if art_url in seen_urls:
            return
        seen_urls.add(art_url)
        summary = clean_text(html_to_text(raw_content) if "<" in raw_content else raw_content)[:600] or None
        articles.append(
            {
                "article_url": art_url,
                "title": title,
                "published_at": published_at.isoformat(),
                "summary": summary,
                "source_discovery": "tiktok_newsroom_state",
            }
        )

    for script in soup.find_all("script", {"type": "application/json"}):
        payload = script.get_text(strip=True)
        if not payload.startswith("%7B%22url%22"):
            continue
        try:
            data = json.loads(urllib.parse.unquote(payload))
        except Exception:
            continue
        loader_data = data.get("state", {}).get("loaderData", {})
        stack: list[Any] = [loader_data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if ("title" in node) and ("publishedDate" in node or "publishedAt" in node) and ("id" in node or "slug" in node or "url" in node):
                    _add_tk_item(
                        str(node.get("slug") or node.get("url") or node.get("id") or ""),
                        str(node.get("title") or ""),
                        node.get("publishedDate") or node.get("publishedAt"),
                        str(node.get("content") or node.get("excerpt") or node.get("description") or ""),
                    )
                for val in node.values():
                    if isinstance(val, (dict, list)):
                        stack.append(val)
            elif isinstance(node, list):
                stack.extend(node)
        if articles:
            break
    if not articles:
        for row in collect_generic_listing_articles(
            [str(response.url or source)],
            session,
            start,
            end,
            source_discovery="tiktok_newsroom_listing",
            search_terms=None,
            max_links_per_page=10,
            require_search_term_match=False,
            response_overrides={str(response.url or source): response},
        ):
            u = clean_text(row.get("article_url"))
            if u and u not in seen_urls:
                seen_urls.add(u)
                articles.append(row)
    return articles


# Reads About Amazon articles
def collect_aboutamazon_articles(
    session,
    start: datetime,
    end: datetime,
    country_code: str = DEFAULT_COUNTRY_CODE,
    fallback_url: str = "",
) -> list[dict[str, Any]]:
    import article_recovery

    target = official_source_target("Amazon", country_code)
    source = target["url"] or clean_text(fallback_url) or (
        default_official_source_url("Amazon")
        if normalize_country_code(country_code) == DEFAULT_COUNTRY_CODE
        else ""
    )
    if not source:
        return []
    articles: list[dict[str, Any]] = []
    seen: set[str] = set()
    response = fetch(session, source)
    soup = BeautifulSoup(response.text, "lxml")

    parsed_source = urllib.parse.urlparse(str(response.url or source))
    host = (parsed_source.netloc or "").lower()
    known_rss = list(article_recovery.KNOWN_FEEDS.get(host, []))
    for link in soup.select('link[rel="alternate"][href]'):
        ltype = clean_text(link.get("type", "")).lower()
        if any(t in ltype for t in ("rss", "atom", "xml")):
            rss_href = abs_url(str(response.url or source), link["href"])
            if rss_href not in known_rss:
                known_rss.append(rss_href)

    def _budget_ok(min_sec: float = 15.0) -> bool:
        ctx = crawler_runtime.current()
        if ctx is not None and ctx.deadline is not None:
            return (ctx.deadline - time.monotonic()) >= min_sec
        return True

    hydrated_count = 0
    for card in soup.select(".promo-card-v2"):
        title_node = card.select_one(".promo-card-v2__title a")
        date_node = card.select_one(".card-meta__published")
        if not title_node or not date_node or not title_node.get("href"):
            continue
        href = abs_url(str(response.url or source), title_node["href"])
        if href in seen:
            continue
        seen.add(href)
        published_at = parse_dt(date_node.get_text(" ", strip=True))
        if not dt_in_range(published_at, start, end):
            continue
        title_text = clean_text(title_node.get_text(" ", strip=True))
        summary_node = card.select_one(".promo-card-v2__description, .PromoCard-description, p")
        summary_text = clean_text(summary_node.get_text(" ", strip=True)) if summary_node else None
        meta = None
        if hydrated_count < 3 and _budget_ok(18.0):
            try:
                meta = hydrate_search_result_article(
                    href,
                    title_text,
                    published_at,
                    session,
                    start,
                    end,
                    summary=summary_text,
                    source_discovery="aboutamazon_news",
                    allow_search_only=True,
                )
                hydrated_count += 1
            except (crawler_runtime.CrawlDeadline, crawler_runtime.news_transport.Deferred):
                hydrated_count = 99
                meta = None
        if not meta and published_at is not None:
            meta = build_search_only_article(
                href,
                title_text,
                published_at,
                summary=summary_text,
                source_discovery="aboutamazon_news_card",
            )
        if meta:
            articles.append(meta)

    for rss_url in known_rss[:2]:
        if not _budget_ok(12.0):
            break
        try:
            for row in parse_feed_articles(rss_url, session, start, end):
                href = clean_text(row.get("article_url"))
                if not href or href in seen:
                    continue
                seen.add(href)
                meta = None
                if row.get("content_access") == "body":
                    meta = {**row, "source_discovery": "aboutamazon_rss"}
                elif hydrated_count < 3 and _budget_ok(18.0):
                    try:
                        meta = hydrate_search_result_article(
                            href,
                            clean_text(row.get("title") or ""),
                            parse_dt(row.get("published_at")),
                            session,
                            start,
                            end,
                            summary=clean_text(row.get("summary") or "") or None,
                            category=row.get("category"),
                            tags=row.get("tags") or [],
                            source_discovery="aboutamazon_rss",
                            allow_search_only=True,
                        )
                        hydrated_count += 1
                    except Exception:
                        meta = None
                if not meta and parse_dt(row.get("published_at")) is not None:
                    meta = {**row, "source_discovery": "aboutamazon_rss"}
                if meta:
                    articles.append(meta)
        except Exception:
            pass
    if not articles:
        for card in soup.select("[class*='Promo'], .PromoCard"):
            if len(articles) >= 15:
                break
            anchor = card.select_one("a[href]")
            if not anchor or not anchor.get("href"):
                continue
            href = abs_url(str(response.url or source), anchor["href"])
            if not href or href in seen or is_non_news_portal(href):
                continue
            title_node = card.select_one("h1, h2, h3, h4, [class*='title']")
            title_text = clean_text((title_node or anchor).get_text(" ", strip=True))
            if not title_text or len(title_text) < 12:
                continue
            date_node = card.select_one("time, [class*='date'], [class*='published'], [class*='timestamp']")
            published_at = parse_dt(date_node.get("datetime") or date_node.get_text(" ", strip=True)) if date_node else None
            if not published_at or not dt_in_range(published_at, start, end):
                continue
            seen.add(href)
            summary_node = card.select_one("[class*='description'], [class*='excerpt'], p")
            summary_text = clean_text(summary_node.get_text(" ", strip=True)) if summary_node else None
            meta = None
            if hydrated_count < 2 and _budget_ok(18.0):
                try:
                    meta = hydrate_search_result_article(
                        href, title_text, published_at, session, start, end,
                        summary=summary_text, source_discovery="aboutamazon_promo_card", allow_search_only=True,
                    )
                    hydrated_count += 1
                except (crawler_runtime.CrawlDeadline, crawler_runtime.news_transport.Deferred):
                    hydrated_count = 99
                    meta = None
            if not meta:
                meta = build_search_only_article(href, title_text, published_at, summary=summary_text, source_discovery="aboutamazon_promo_card")
            if meta:
                articles.append(meta)
    if not articles and _budget_ok(15.0):
        try:
            articles = collect_generic_listing_articles(
                [str(response.url or source)],
                session,
                start,
                end,
                source_discovery="aboutamazon_listing",
                search_terms=None,
                max_links_per_page=8,
                require_search_term_match=False,
                response_overrides={str(response.url or source): response},
            )
        except Exception:
            pass
    return articles


# Reads Netkeizai search results and article pages
def collect_netkeizai_search_results(session, search_term: str, start: datetime, end: datetime) -> list[dict[str, Any]]:
    encoded_term = urllib.parse.quote(search_term, safe="")
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for page_index in range(NETKEIZAI_MAX_SEARCH_PAGES):
        offset = page_index * NETKEIZAI_SEARCH_PAGE_SIZE
        search_url = f"https://netkeizai.com/search/index/{encoded_term}"
        if offset:
            search_url = f"{search_url}/{offset}"

        try:
            response = fetch(session, search_url)
        except Exception:
            break

        soup = BeautifulSoup(response.text, "lxml")
        page_results: list[dict[str, Any]] = []
        oldest_in_page: datetime | None = None

        for anchor in soup.find_all("a", href=True):
            href = abs_url(response.url, anchor["href"])
            if "/articles/detail/" not in href or href in seen_urls:
                continue

            title_node = anchor.select_one(".tit")
            date_node = anchor.select_one(".data")
            title = clean_text(title_node.get_text(" ", strip=True)) if title_node else ""
            published_at = parse_dt(date_node.get_text(" ", strip=True) if date_node else "")
            if not title or published_at is None:
                continue

            if oldest_in_page is None or published_at < oldest_in_page:
                oldest_in_page = published_at
            if published_at > end or published_at < start:
                continue

            seen_urls.add(href)
            page_results.append(
                {
                    "article_url": href,
                    "title": title,
                    "published_at_hint": published_at,
                }
            )

        if not page_results and oldest_in_page is not None and oldest_in_page < start:
            break

        for item in page_results:
            ctx = crawler_runtime.current()
            if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
                return articles
            try:
                meta = extract_article_metadata(
                    item["article_url"],
                    session,
                    start,
                    end,
                    published_at_hint=item["published_at_hint"],
                    title_hint=item["title"],
                    source_discovery="site_search",
                )
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                return articles
            if meta:
                articles.append(meta)

        if oldest_in_page is not None and oldest_in_page < start:
            break

    return articles


# Reads Nikkei articles
def collect_nikkei_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    raw_terms = search_terms or build_media_search_terms(None, country_code)
    try:
        for term in unique_clean_texts(raw_terms)[:6]:
            ctx = crawler_runtime.current()
            if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
                break
            search_url = f"https://www.nikkei.com/search?keyword={urllib.parse.quote(term, safe='')}"
            response = fetch(session, search_url)
            soup = BeautifulSoup(response.text, "lxml")
            for item in soup.select("div.nui-card__content"):
                anchor = item.select_one(".nui-card__title a[href*='/article/']")
                time_node = item.select_one(".nui-card__meta time[datetime]")
                excerpt = item.select_one(".nui-card__excerpt")
                if not anchor or not time_node:
                    continue
                article_url = abs_url(response.url, anchor["href"])
                if article_url in seen_urls:
                    continue
                published_at = parse_dt(time_node.get("datetime"))
                if not dt_in_range(published_at, start, end):
                    continue
                seen_urls.add(article_url)
                meta = hydrate_search_result_article(
                    article_url,
                    anchor.get_text(" ", strip=True),
                    published_at,
                    session,
                    start,
                    end,
                    summary=excerpt.get_text(" ", strip=True) if excerpt else None,
                    source_discovery="nikkei_search",
                    allow_search_only=True,
                )
                if meta:
                    articles.append(meta)
    except crawler_runtime.CrawlCancelled:
        raise
    except crawler_runtime.CrawlDeadline:
        pass
    return articles


# Reads Rakuten press releases
def collect_rakuten_press_articles(
    session,
    start: datetime,
    end: datetime,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    target = official_source_target("Rakuten Ichiba", country_code)
    source = target["url"] or default_official_source_url("Rakuten Ichiba")
    response = fetch(session, source)
    soup = BeautifulSoup(response.text, "lxml")
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    pattern = re.compile(str(country_setting(country_code, "rakuten_press_path_date_pattern", r"/news/press/(\d{4})/(\d{2})(\d{2})_\d+\.html$")))
    date_group_mode = str(country_setting(country_code, "rakuten_press_date_group_mode", "ymd_compact"))
    timezone_name = str(get_country_config(country_code)["timezone"])
    for anchor in soup.find_all("a", href=True):
        href = abs_url(response.url, anchor["href"])
        match = pattern.search(urllib.parse.urlparse(href).path)
        if not match or href in seen_urls:
            continue
        seen_urls.add(href)
        title = clean_text(anchor.get_text(" ", strip=True))
        if not title:
            continue
        if date_group_mode == "ymd":
            year, month, day = match.groups()
        else:
            year, month, day_text = match.groups()
            day = day_text[-2:]
        published_at = datetime(int(year), int(month), int(day), 0, 0, tzinfo=ZoneInfo(timezone_name))
        if not dt_in_range(published_at, start, end):
            continue
        meta = hydrate_search_result_article(
            href,
            title,
            published_at,
            session,
            start,
            end,
            source_discovery="rakuten_press_fallback",
            allow_search_only=True,
        )
        if meta:
            articles.append(meta)
            continue
        articles.append(
            {
                "article_url": href,
                "title": title,
                "published_at": published_at.isoformat(),
                "summary": None,
                "source_discovery": "rakuten_press_fallback",
            }
        )
    return articles


# Reads Qoo10 University feed articles
def collect_qoo10_feed_articles(session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    rows = parse_feed_articles("https://article-university.qoo10.jp/feed", session, start, end)
    for row in rows:
        row["source_discovery"] = "qoo10_university_feed"
        if row.get("summary"):
            row["summary"] = html_to_text(row["summary"])
    return rows


# Parses embedded TEMU rawData JSON from untrusted pages
def extract_temu_raw_data(html: str) -> dict[str, Any] | None:
    soup = BeautifulSoup(html, "lxml")
    for script in soup.find_all("script"):
        content = script.get_text()
        if "window.rawData=" not in content or ";document.dispatchEvent" not in content:
            continue
        start_index = content.index("window.rawData=") + len("window.rawData=")
        end_index = content.index(";document.dispatchEvent")
        try:
            return json.loads(content[start_index:end_index])
        except Exception:
            return None
    return None


# Reads TEMU announcement pages
def collect_temu_announcement_articles(session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    response = fetch(session, "https://www.temu.com/about_temu_home.html")
    raw_data = extract_temu_raw_data(response.text)
    if not raw_data:
        return []

    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for entry in raw_data.get("store", {}).get("articleLists", []):
        article_url = abs_url(response.url, entry.get("customLink") or entry.get("seoLink") or entry.get("link", ""))
        if not article_url or article_url in seen_urls:
            continue
        seen_urls.add(article_url)
        try:
            detail_response = fetch(session, article_url)
        except Exception:
            continue
        detail_raw = extract_temu_raw_data(detail_response.text)
        detail = detail_raw.get("store", {}).get("detail", {}) if detail_raw else {}
        published_at = parse_dt(detail.get("showTime"))
        if not dt_in_range(published_at, start, end):
            continue
        articles.append(
            {
                "article_url": article_url,
                "title": clean_text(entry.get("title")),
                "published_at": published_at.isoformat(),
                "summary": clean_text(entry.get("briefText")) or None,
                "source_discovery": "temu_announcements_fallback",
            }
        )
    return articles


# Reads SHEIN newsroom articles
def collect_shein_newsroom_articles(session, start: datetime, end: datetime) -> list[dict[str, Any]]:
    response = fetch(session, "https://www.sheingroup.com/newsroom")
    soup = BeautifulSoup(response.text, "lxml")
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for article in soup.find_all("article"):
        title_node = article.select_one("a.h4")
        meta_node = article.find(string=re.compile(r"—"))
        if not title_node or not title_node.get("href") or not meta_node:
            continue
        article_url = abs_url(response.url, title_node["href"])
        if article_url in seen_urls:
            continue
        seen_urls.add(article_url)
        meta_text = clean_text(str(meta_node))
        if "—" not in meta_text:
            continue
        _, date_text = [clean_text(part) for part in meta_text.split("—", 1)]
        published_at = parse_dt(date_text)
        if not dt_in_range(published_at, start, end):
            continue
        articles.append(
            {
                "article_url": article_url,
                "title": clean_text(title_node.get_text(" ", strip=True)),
                "published_at": published_at.isoformat(),
                "summary": None,
                "source_discovery": "shein_newsroom_fallback",
            }
        )
    return articles


# Reads Yahoo News article pages
def collect_yahoo_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    # 官方全量 RSS 端点快轨直连（商业、IT、热点分类，免付费且高保真）
    yahoo_rss_feeds = [
        "https://news.yahoo.co.jp/rss/categories/business.xml",
        "https://news.yahoo.co.jp/rss/categories/it.xml",
        "https://news.yahoo.co.jp/rss/topics/business.xml",
        "https://news.yahoo.co.jp/rss/topics/it.xml",
    ]
    for feed_url in yahoo_rss_feeds:
        try:
            for row in parse_feed_articles(feed_url, session, start, end):
                a_url = clean_text(row.get("article_url"))
                if not a_url or a_url in seen_urls:
                    continue
                seen_urls.add(a_url)
                row["source_discovery"] = "yahoo_rss"
                meta = hydrate_search_result_article(
                    a_url,
                    row.get("title") or "",
                    parse_dt(row.get("published_at")),
                    session,
                    start,
                    end,
                    summary=row.get("summary"),
                    source_discovery="yahoo_rss",
                    allow_search_only=True,
                )
                if meta:
                    articles.append(meta)
        except Exception:
            pass
    effective_terms = unique_clean_texts((search_terms or build_media_search_terms(None, country_code)) + country_topic_recall_terms(country_code))
    for term in effective_terms:
        search_url = f"https://news.yahoo.co.jp/search?p={urllib.parse.quote(term, safe='')}"
        response = fetch(session, search_url)
        soup = BeautifulSoup(response.text, "lxml")
        for item in soup.select("ol.newsFeed_list > li"):
            anchor = item.select_one("a[href*='https://news.yahoo.co.jp/articles/']")
            time_node = item.find("time")
            if not anchor or not time_node:
                continue
            article_url = anchor["href"]
            if article_url in seen_urls:
                continue
            text_blocks = [clean_text(div.get_text(" ", strip=True)) for div in anchor.find_all("div")]
            text_blocks = [block for block in text_blocks if block]
            if not text_blocks:
                continue
            title = text_blocks[0]
            summary = text_blocks[1] if len(text_blocks) > 1 else None
            published_at = parse_dt(time_node.get_text(" ", strip=True))
            if not dt_in_range(published_at, start, end):
                continue
            seen_urls.add(article_url)
            meta = hydrate_search_result_article(
                article_url,
                title,
                published_at,
                session,
                start,
                end,
                summary=summary,
                source_discovery="yahoo_search",
                allow_search_only=True,
            )
            if meta:
                articles.append(meta)
    fallback_articles = collect_domain_limited_search_articles(
        session,
        start,
        end,
        search_terms=effective_terms,
        domains=["news.yahoo.co.jp"],
        source_discovery="yahoo_domain_search",
        country_code=country_code,
        max_terms=PRIORITY_SOURCE_DOMAIN_SEARCH_MAX_TERMS,
    )
    return merge_article_lists_by_url(articles, fallback_articles)


def collect_netkeizai_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    effective_terms = unique_clean_texts((search_terms or build_media_search_terms(None, country_code)) + country_topic_recall_terms(country_code))
    for term in effective_terms:
        for article in collect_netkeizai_search_results(session, term, start, end):
            article_url = article["article_url"]
            if article_url in seen_urls:
                continue
            seen_urls.add(article_url)
            articles.append(article)
    fallback_articles = collect_domain_limited_search_articles(
        session,
        start,
        end,
        search_terms=effective_terms,
        domains=["netkeizai.com"],
        source_discovery="netkeizai_domain_search",
        country_code=country_code,
        max_terms=PRIORITY_SOURCE_DOMAIN_SEARCH_MAX_TERMS,
    )
    return merge_article_lists_by_url(articles, fallback_articles)


def matches_any_search_term(text: str, search_terms: list[str] | None = None) -> bool:
    normalized = clean_text(text)
    if not normalized or not search_terms:
        return True
    return any(alias_matches(normalized, term) for term in search_terms if clean_text(term))


# Reads listing pages to enumerate article links
def collect_generic_listing_articles(
    listing_urls: list[str],
    session,
    start: datetime,
    end: datetime,
    *,
    source_discovery: str,
    search_terms: list[str] | None = None,
    max_links_per_page: int = 18,
    require_search_term_match: bool = True,
    allow_event_date_match: bool = False,
    response_overrides: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    import article_discovery
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for listing_url in listing_urls:
        try:
            response = (response_overrides or {}).get(listing_url) or fetch(session, listing_url)
        except crawler_runtime.CrawlCancelled:
            raise
        except crawler_runtime.CrawlDeadline:
            return articles
        except Exception:
            continue
        if response.status_code!=200:
            continue

        soup = public_pipeline.page(response).soup
        listing_domain = source_domain(response.url)
        candidates: list[tuple[int, str, str, str | None]] = []
        seen_candidates: set[str] = set()

        # Thumbnails often precede a second link with the actual headline. Keep
        # the best visible label before allocating the per-site article budget.
        by_url = {}
        for anchor in soup.find_all("a", href=True):
            href = abs_url(response.url, anchor["href"])
            if not article_content.safe_follow_url(href):
                continue
            if source_domain(href) != listing_domain:
                continue
            title_hint = clean_text(anchor.get_text(" ", strip=True))
            key = public_pipeline.canonical_url(href)
            if article_content.is_reference_title(title_hint):
                by_url.setdefault(key, (href, "", None))
                continue
            previous = by_url.get(key)
            if not previous or (not previous[1] and title_hint) or (len(previous[1]) < 8 and len(title_hint) >= 8):
                by_url[key] = (href, title_hint, anchor)
        for href, title_hint, anchor in by_url.values():
            if anchor is None:
                continue
            score = score_candidate_link(response.url, href, title_hint)
            if score <= 0:
                continue
            if require_search_term_match and not matches_any_search_term(f"{title_hint} {href}", search_terms):
                continue
            seen_candidates.add(href)
            candidates.append((score, href, title_hint, article_discovery.card_date(anchor)))

        for href, title_hint, date_hint in article_discovery.embedded_candidates(soup, response.url):
            if href in seen_candidates or score_candidate_link(response.url, href, title_hint) <= 0:
                continue
            if require_search_term_match and not matches_any_search_term(f"{title_hint} {href}", search_terms):
                continue
            seen_candidates.add(href)
            candidates.append((score_candidate_link(response.url, href, title_hint), href, title_hint, date_hint))

        seed_urls = [c[1] for c in sorted(candidates, key=lambda x: x[0], reverse=True)[:2]]
        if seed_urls and len(candidates)<max_links_per_page:
            for href, title_hint, date_hint in article_discovery.similar_card_candidates(response.text, response.url, seed_urls):
                if href in seen_candidates:
                    continue
                sim_score = score_candidate_link(response.url, href, title_hint)
                if sim_score < 0:
                    continue
                if require_search_term_match and not matches_any_search_term(f"{title_hint} {href}", search_terms):
                    continue
                seen_candidates.add(href)
                candidates.append((max(1, sim_score), href, title_hint, date_hint))

        def candidate_order(item: tuple[int, str, str, str | None]) -> tuple[int, int, int]:
            score, href, title_hint, date_hint = item
            brand_hit = 1 if (search_terms and matches_any_search_term(f"{title_hint} {href}", search_terms)) else 0
            has_date = 1 if date_hint else 0
            return (brand_hit, has_date, score)

        candidates.sort(key=candidate_order, reverse=True)
        used = 0
        for _, href, title_hint, date_hint in candidates:
            if used >= max_links_per_page:
                break
            ctx = crawler_runtime.current()
            if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
                return articles
            if (article_content.is_reference_title(title_hint) or not article_content.safe_follow_url(href)
                    or public_pipeline.canonical_url(href) in seen_urls):
                continue
            seen_urls.add(public_pipeline.canonical_url(href))
            used += 1
            try:
                meta = extract_article_metadata(
                    href,
                    session,
                    start,
                    end,
                    published_at_hint=parse_dt(date_hint) if date_hint else None,
                    title_hint=title_hint,
                    source_discovery=source_discovery,
                    allow_event_date_match=allow_event_date_match,
                )
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                return articles
            except Exception:
                continue
            if meta:
                articles.append(meta)

    return articles


# Runs domain-restricted searches to collect article links
def collect_domain_limited_search_articles(
    session,
    start: datetime,
    end: datetime,
    *,
    search_terms: list[str] | None,
    domains: list[str],
    source_discovery: str,
    country_code: str = DEFAULT_COUNTRY_CODE,
    engines: list[str] | None = None,
    max_terms: int = 4,
) -> list[dict[str, Any]]:
    if not search_terms:
        return []

    normalized_terms = unique_clean_texts(search_terms)[:max_terms]
    normalized_domains = unique_clean_texts(domains)
    if not normalized_terms or not normalized_domains:
        return []

    selected_engines = engines or ["google", "bing"]
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    try:
      for term in normalized_terms:
        ctx = crawler_runtime.current()
        if ctx is not None and ctx.deadline is not None and (ctx.deadline - time.monotonic()) < 2.5:
            break
        for domain in normalized_domains:
            query = f'{term} site:{domain}'
            for engine in selected_engines:
                feed_url = build_promo_search_feed_url(engine, query, country_code)
                for feed_row in parse_feed_articles(feed_url, session, start, end):
                    article_url = clean_text(feed_row.get("article_url"))
                    if not article_url or article_url in seen_urls:
                        continue

                    is_engine_redirect = matches_domain(article_url, "news.google.com", "bing.com", "www.bing.com")
                    if not is_engine_redirect and source_domain(article_url) not in normalized_domains:
                        continue

                    feed_title = clean_text(feed_row.get("title") or "")
                    feed_summary = html_to_text(feed_row.get("summary") or "") or None
                    if not matches_any_search_term(f"{feed_title} {feed_summary or ''}", normalized_terms):
                        continue

                    published_at = parse_dt(feed_row.get("published_at"))
                    meta = None
                    if not is_engine_redirect or matches_domain(article_url, 'news.google.com'):
                        meta = hydrate_search_result_article(
                            article_url,
                            feed_title,
                            published_at,
                            session,
                            start,
                            end,
                            summary=feed_summary,
                            source_discovery=source_discovery,
                            allow_search_only=True,
                        )

                    if not meta and published_at is not None and dt_in_range(published_at, start, end):
                        meta = build_search_only_article(
                            article_url,
                            feed_title,
                            published_at,
                            summary=feed_summary,
                            source_discovery=f"{source_discovery}_search_only",
                        )

                    if not meta:
                        continue

                    meta_url = clean_text(meta.get('article_url') or '')
                    if not matches_domain(meta_url, 'news.google.com', 'bing.com', 'www.bing.com') and not any(matches_domain(meta_url, domain) for domain in normalized_domains):
                        continue

                    seen_urls.add(article_url)
                    articles.append(meta)
    except crawler_runtime.CrawlCancelled:
        raise
    except crawler_runtime.CrawlDeadline:
        pass

    return articles


def merge_article_lists_by_url(*groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for group in groups:
        for article in group:
            article_url = clean_text(article.get("article_url"))
            if article_url and article_url in seen_urls:
                continue
            if article_url:
                seen_urls.add(article_url)
            merged.append(article)
    return merged


# Queries priority domains via recall searches
def collect_priority_domain_recall_articles(
    session,
    start: datetime,
    end: datetime,
    *,
    domains: list[str],
    listing_urls: list[str] | None = None,
    search_terms: list[str] | None = None,
    source_discovery: str,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    normalized_terms = strategic_event_recall_terms(search_terms, country_code)[:PRIORITY_SOURCE_EVENT_SEARCH_MAX_TERMS]
    listing_articles = collect_generic_listing_articles(
        listing_urls or [],
        session,
        start,
        end,
        source_discovery=f"{source_discovery}_listing",
        search_terms=normalized_terms or search_terms,
        max_links_per_page=28,
        require_search_term_match=False,
        allow_event_date_match=True,
    )
    domain_articles = collect_domain_limited_search_articles(
        session,
        start,
        end,
        search_terms=normalized_terms,
        domains=domains,
        source_discovery=f"{source_discovery}_domain_search",
        country_code=country_code,
        max_terms=PRIORITY_SOURCE_EVENT_SEARCH_MAX_TERMS,
    )
    return merge_article_lists_by_url(listing_articles, domain_articles)


# Expands PR TIMES listing pagination
def prtimes_deep_listing_urls(listing_urls: list[str], max_pages: int = 3) -> list[str]:
    expanded: list[str] = []
    for listing_url in listing_urls:
        normalized = clean_text(listing_url)
        if not normalized:
            continue
        expanded.append(normalized)
        if "prtimes.jp/main/html/searchrlp/" not in normalized and "prtimes.jp/topics/keywords/" not in normalized:
            continue
        parsed = urllib.parse.urlparse(normalized)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        for page in range(2, max_pages + 1):
            page_query = dict(query)
            page_query["page"] = [str(page)]
            expanded.append(urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(page_query, doseq=True))))
    return unique_clean_texts(expanded)


# Fetches article URLs directly for content extraction
def collect_direct_article_urls(
    session,
    start: datetime,
    end: datetime,
    direct_urls: list[str],
    *,
    source_discovery: str,
) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for direct_url in direct_urls:
        article_url = clean_text(str(direct_url))
        if not article_url or article_url in seen_urls:
            continue
        seen_urls.add(article_url)
        meta = extract_article_metadata(
            article_url,
            session,
            start,
            end,
            source_discovery=source_discovery,
            allow_event_date_match=True,
        )
        if meta:
            articles.append(meta)
    return articles


# Reads PR TIMES press releases
def collect_prtimes_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    priority_config = priority_recall_config_for_url("https://prtimes.jp/", country_code) or {}
    listing_urls = prtimes_deep_listing_urls(unique_clean_texts([
        "https://prtimes.jp/",
        "https://prtimes.jp/technology/",
        "https://prtimes.jp/mobile/",
        "https://prtimes.jp/app/",
        "https://prtimes.jp/fashion/",
        "https://prtimes.jp/lifestyle/",
        *[str(url) for url in priority_config.get("listing_urls", []) if clean_text(url)],
    ]))
    direct_urls = unique_clean_texts([
        str(url)
        for url in priority_config.get("direct_urls", [])
        if clean_text(url)
    ])
    effective_terms = strategic_event_recall_terms(search_terms, country_code)[:PRIORITY_SOURCE_EVENT_SEARCH_MAX_TERMS]
    articles: list[dict[str, Any]] = collect_direct_article_urls(
        session,
        start,
        end,
        direct_urls,
        source_discovery="prtimes_direct_url",
    )
    seen_urls: set[str] = set()
    for article in articles:
        article_url = clean_text(article.get("article_url"))
        if article_url:
            seen_urls.add(article_url)

    priority_listing_urls = {
        clean_text(str(url))
        for url in priority_config.get("listing_urls", [])
        if clean_text(str(url))
    }

    for listing_url in listing_urls:
        try:
            response = fetch(session, listing_url)
        except Exception:
            continue
        soup = BeautifulSoup(response.text, "lxml")
        for anchor in soup.find_all("a", href=True):
            href = abs_url(response.url, anchor["href"])
            title = clean_text(anchor.get_text(" ", strip=True))
            if "/main/html/rd/p/" not in href or not title or href in seen_urls:
                continue
            is_priority_listing = any(listing_url == priority_url or listing_url.startswith(f"{priority_url}?") for priority_url in priority_listing_urls)
            if not is_priority_listing and not matches_any_search_term(f"{title} {href}", effective_terms):
                continue
            seen_urls.add(href)
            meta = hydrate_search_result_article(
                href,
                title,
                None,
                session,
                start,
                end,
                source_discovery="prtimes_listing",
                allow_event_date_match=is_priority_listing,
            )
            if meta:
                articles.append(meta)

    fallback_articles = collect_domain_limited_search_articles(
        session,
        start,
        end,
        search_terms=effective_terms,
        domains=["prtimes.jp"],
        source_discovery="prtimes_domain_search",
        country_code=country_code,
        max_terms=PRIORITY_SOURCE_EVENT_SEARCH_MAX_TERMS,
    )
    return merge_article_lists_by_url(articles, fallback_articles)


# Reads NBC article pages
def collect_nbc_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    listing_urls = [
        "https://www.nbcnews.com/business",
        "https://www.nbcnews.com/tech-media",
        "https://www.nbcnews.com/business/consumer",
        "https://www.nbcnews.com/",
    ]
    listing_articles = collect_generic_listing_articles(
        listing_urls,
        session,
        start,
        end,
        source_discovery="nbc_listing",
        search_terms=search_terms,
        max_links_per_page=20,
    )
    if not search_terms or len(listing_articles) >= 3:
        return listing_articles

    fallback_articles = collect_domain_limited_search_articles(
        session,
        start,
        end,
        search_terms=search_terms,
        domains=["www.nbcnews.com", "nbcnews.com"],
        source_discovery="nbc_domain_search",
        country_code=country_code,
    )
    return merge_article_lists_by_url(listing_articles, fallback_articles)


# Reads CNN article pages
def collect_cnn_articles(
    session,
    start: datetime,
    end: datetime,
    search_terms: list[str] | None = None,
    *,
    edition_base: str = "https://www.cnn.com",
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    listing_urls = [
        f"{edition_base}/business",
        f"{edition_base}/business/tech",
        f"{edition_base}/style",
        edition_base,
    ]
    listing_articles = collect_generic_listing_articles(
        listing_urls,
        session,
        start,
        end,
        source_discovery="cnn_listing",
        search_terms=search_terms,
        max_links_per_page=24,
    )
    if not search_terms or len(listing_articles) >= 3:
        return listing_articles

    edition_domain = urllib.parse.urlparse(edition_base).netloc
    fallback_articles = collect_domain_limited_search_articles(
        session,
        start,
        end,
        search_terms=search_terms,
        domains=[edition_domain],
        source_discovery="cnn_domain_search",
        country_code=country_code,
    )
    return merge_article_lists_by_url(listing_articles, fallback_articles)


# Reads FashionSnap articles
def collect_fashionsnap_articles(session, start: datetime, end: datetime, search_terms: list[str] | None = None) -> list[dict[str, Any]]:
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for row in parse_feed_articles("https://www.fashionsnap.com/rss.xml", session, start, end):
        row["source_discovery"] = "fashionsnap_feed"
        if row.get("summary"):
            row["summary"] = html_to_text(row["summary"])
        if not matches_any_search_term(f"{row.get('title') or ''} {row.get('summary') or ''}", search_terms):
            continue
        article_url = clean_text(row.get("article_url"))
        if not article_url or article_url in seen_urls:
            continue
        seen_urls.add(article_url)
        articles.append(row)

    if articles:
        return articles

    return collect_generic_listing_articles(
        ["https://www.fashionsnap.com/article/news/", "https://www.fashionsnap.com/article/inside/"],
        session,
        start,
        end,
        source_discovery="fashionsnap_listing",
        search_terms=search_terms,
        max_links_per_page=20,
    )


# Reads Il Sole 24 Ore articles
def collect_ilsole24ore_articles(session, start: datetime, end: datetime, search_terms: list[str] | None = None) -> list[dict[str, Any]]:
    feed_urls = [
        "https://www.ilsole24ore.com/rss/economia.xml",
        "https://www.ilsole24ore.com/rss/economia--consumi.xml",
        "https://www.ilsole24ore.com/rss/tecnologia--economia-digitale.xml",
        "https://www.ilsole24ore.com/rss/moda--economia-e-finanza.xml",
        "https://www.ilsole24ore.com/rss/radiocor--aziende-ed-istituzioni.xml",
    ]
    articles: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for feed_url in feed_urls:
        for row in parse_feed_articles(feed_url, session, start, end):
            row["source_discovery"] = "ilsole24ore_rss"
            if not matches_any_search_term(f"{row.get('title') or ''} {row.get('summary') or ''}", search_terms):
                continue
            article_url = clean_text(row.get("article_url"))
            if not article_url or article_url in seen_urls:
                continue
            seen_urls.add(article_url)
            articles.append(row)
    return articles


DEFAULT_PRIORITY_RECALL_SOURCE_CONFIGS: dict[str, dict[str, Any]] = {
    "news.yahoo.co.jp": {
        "country": "japan",
        "listing_urls": [
            "https://news.yahoo.co.jp/rss/categories/business.xml",
            "https://news.yahoo.co.jp/rss/categories/it.xml",
            "https://news.yahoo.co.jp/rss/topics/business.xml",
            "https://news.yahoo.co.jp/rss/topics/it.xml",
        ],
    },
    "prtimes.jp": {
        "country": "japan",
        "listing_urls": [
            "https://prtimes.jp/main/html/searchrlp/company_id/167462",
            "https://prtimes.jp/topics/keywords/SHEIN",
            "https://prtimes.jp/main/html/searchrlp/company_id/84888",
        ],
        "direct_urls": [
            "https://prtimes.jp/main/html/rd/p/000000048.000167462.html",
        ],
    },
    "netkeizai.com": {"country": "japan", "listing_urls": ["https://netkeizai.com/articles", "https://netkeizai.com/articles/search?keyword=TikTok%20Shop", "https://netkeizai.com/articles/search?keyword=%E6%A5%BD%E5%A4%A9"]},
    "netshop.impress.co.jp": {"country": "japan", "listing_urls": ["https://netshop.impress.co.jp/", "https://netshop.impress.co.jp/e/", "https://netshop.impress.co.jp/n/", "https://netshop.impress.co.jp/corner/2901"]},
    "corp.rakuten.co.jp": {"country": "japan", "listing_urls": ["https://corp.rakuten.co.jp/news/press/"]},
    "stockcrew.co.jp": {"country": "japan", "listing_urls": ["https://stockcrew.co.jp/insights/"]},
    "tatap.jp": {"country": "japan", "listing_urls": ["https://tatap.jp/research/"]},
    "eczine.jp": {"country": "japan", "listing_urls": ["https://eczine.jp/news/"]},
    "markezine.jp": {"country": "japan", "listing_urls": ["https://markezine.jp/news/"]},
    "www.ecommercebrasil.com.br": {"country": "br", "listing_urls": ["https://www.ecommercebrasil.com.br/noticias"]},
    "mercadoeconsumo.com.br": {"country": "br", "listing_urls": ["https://mercadoeconsumo.com.br/noticias/"]},
    "www.ennews.com": {"country": "br", "listing_urls": ["https://www.ennews.com/"]},
    "valor.globo.com": {"country": "br", "listing_urls": ["https://valor.globo.com/empresas/"]},
    "tecnoblog.net": {"country": "br", "listing_urls": ["https://tecnoblog.net/noticias/"]},
    "www.marketing4ecommerce.net": {"country": "es", "listing_urls": ["https://marketing4ecommerce.net/"]},
    "www.reasonwhy.es": {"country": "es", "source_url": "https://www.reasonwhy.es/", "listing_urls": ["https://www.reasonwhy.es/"]},
    "financialfood.es": {"country": "es", "source_url": "https://financialfood.es/", "listing_urls": ["https://financialfood.es/"]},
    "pinkermoda.com": {"country": "es", "source_url": "https://pinkermoda.com/", "listing_urls": ["https://pinkermoda.com/"]},
    "ipmark.com": {"country": "es", "source_url": "https://ipmark.com/", "listing_urls": ["https://ipmark.com/"]},
    "www.economiadigital.es": {"country": "es", "source_url": "https://www.economiadigital.es/", "listing_urls": ["https://www.economiadigital.es/"]},
    "www.merca2.es": {"country": "es", "source_url": "https://www.merca2.es/", "listing_urls": ["https://www.merca2.es/"]},
    "forbes.es": {"country": "es", "source_url": "https://forbes.es/", "listing_urls": ["https://forbes.es/"]},
    "www.ecommercemag.fr": {"country": "france", "source_url": "https://www.ecommercemag.fr/", "listing_urls": ["https://www.ecommercemag.fr/"]},
    "www.e-marketing.fr": {"country": "france", "source_url": "https://www.e-marketing.fr/", "listing_urls": ["https://www.e-marketing.fr/"]},
    "www.ecommerce-nation.com": {"country": "nl", "listing_urls": ["https://www.ecommerce-nation.com/"]},
    "www.journaldunet.com": {"country": "france", "source_url": "https://www.journaldunet.com/ebusiness/commerce/", "listing_urls": ["https://www.journaldunet.com/ebusiness/commerce/"]},
    "internetretailing.net": {"country": "gb", "source_url": "https://internetretailing.net/", "listing_urls": ["https://internetretailing.net/"]},
    "channelx.world": {"country": "gb", "source_url": "https://channelx.world/", "listing_urls": ["https://channelx.world/"]},
    "www.retail-week.com": {"country": "gb", "listing_urls": ["https://www.retail-week.com/"]},
    "www.thegrocer.co.uk": {"country": "gb", "listing_urls": ["https://www.thegrocer.co.uk/"]},
    "ohn.haendlerbund.de": {"country": "germany", "listing_urls": ["https://ohn.haendlerbund.de/"]},
    "www.presseportal.de": {"country": "germany", "listing_urls": ["https://www.presseportal.de/"]},
    "www.heise.de": {"country": "germany", "listing_urls": ["https://www.heise.de/news/"]},
    # 2026-12-27 德国：ecommercegermany.com / wortfilter.de 已在 extra_sources.json 以
    # feed 适配器接入（www 域名）；内置的无 www 条目会以第二个 URL 再次入选并走首页
    # listing，已移除。其余德国内置条目由 extra_sources 的停用状态在运行时排除。
    "www.ilsole24ore.com": {"country": "italy", "listing_urls": ["https://www.ilsole24ore.com/sez/economia"]},
    "www.consorzionetcomm.it": {"country": "italy", "listing_urls": ["https://www.consorzionetcomm.it/news/"]},
    "mexicobusiness.news": {"country": "mx", "source_url": "https://mexicobusiness.news/ecommerce", "listing_urls": ["https://mexicobusiness.news/ecommerce", "https://mexicobusiness.news/retail"]},
    "www.merca20.com": {"country": "mx", "source_url": "https://www.merca20.com/", "listing_urls": ["https://www.merca20.com/"]},
    "forbes.com.mx": {"country": "mx", "source_url": "https://forbes.com.mx/", "listing_urls": ["https://forbes.com.mx/"]},
    "www.eleconomista.com.mx": {"country": "mx", "source_url": "https://www.eleconomista.com.mx/", "listing_urls": ["https://www.eleconomista.com.mx/empresas"]},
    "www.ecommercebytes.com": {"country": "us", "listing_urls": ["https://www.ecommercebytes.com/"]},
    "www.retaildive.com": {"country": "us", "listing_urls": ["https://www.retaildive.com/"]},
    "www.cnbc.com": {"country": "us", "listing_urls": ["https://www.cnbc.com/retail/"]},
    "www.marketing-interactive.com": {"countries": ["sg", "my", "ph"], "listing_urls": ["https://www.marketing-interactive.com/"]},
    "retailnews.asia": {"countries": ["sg", "my", "th"], "listing_urls": ["https://www.retailnews.asia/"]},
    "www.techinasia.com": {"country": "id", "listing_urls": ["https://www.techinasia.com/tag/ecommerce"]},
    "dailysocial.id": {"country": "id", "listing_urls": ["https://dailysocial.id/"]},
    "kr-asia.com": {"country": "vn", "listing_urls": ["https://kr-asia.com/"]},
    "vneconomy.vn": {"country": "vn", "listing_urls": ["https://vneconomy.vn/"]},
    "vir.com.vn": {"country": "vn", "listing_urls": ["https://vir.com.vn/"]},
    "www.bangkokpost.com": {"country": "th", "listing_urls": ["https://www.bangkokpost.com/business"]},
    "www.kedglobal.com": {"country": "kr", "listing_urls": ["https://www.kedglobal.com/e-commerce"]},
    "pulsenews.co.kr": {"country": "kr", "listing_urls": ["https://www.pulsenews.co.kr/"]},
    "www.yna.co.kr": {"country": "kr", "listing_urls": ["https://www.yna.co.kr/economy/consumer"]},
    "www.digitalcommerce360.com": {"country": "au", "listing_urls": ["https://www.digitalcommerce360.com/"]},
    "www.insideretail.com.au": {"country": "au", "listing_urls": ["https://insideretail.com.au/"]},
    "retailinasia.com": {"country": "cn", "listing_urls": ["https://retailinasia.com/"]},
    "www.ebrun.com": {"country": "cn", "listing_urls": ["https://www.ebrun.com/"]},
    "www.ikjzd.com": {"country": "cn", "listing_urls": ["https://www.ikjzd.com/"]},
    "ecommercenews.eu": {"countries": ["es", "nl", "pl"], "listing_urls": ["https://ecommercenews.eu/"]},
    "www.wiadomoscihandlowe.pl": {"country": "pl", "listing_urls": ["https://www.wiadomoscihandlowe.pl/"]},
    "www.eticaret.gov.tr": {"country": "tr", "listing_urls": ["https://www.eticaret.gov.tr/"]},
    "eticaretcagi.com": {"country": "tr", "listing_urls": ["https://eticaretcagi.com/"]},
}


def normalized_priority_source_registry(country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, dict[str, Any]]:
    registry: dict[str, dict[str, Any]] = {}
    normalized_country = normalize_country_code(country_code)

    for domain, config in DEFAULT_PRIORITY_RECALL_SOURCE_CONFIGS.items():
        countries = [
            normalize_country_code(item)
            for item in normalize_string_list(config.get("countries"))
            if clean_text(item)
        ]
        configured_country = normalize_country_code(config.get("country") or normalized_country)
        if countries:
            if normalized_country not in countries:
                continue
        elif configured_country != normalized_country:
            continue
        normalized_config = dict(config)
        normalized_config["country"] = normalized_country
        registry[clean_text(domain).lower()] = normalized_config

    raw_registry = country_setting(country_code, "priority_source_registry", {})
    if isinstance(raw_registry, dict):
        iterable = raw_registry.items()
    elif isinstance(raw_registry, list):
        iterable = [
            (item.get("domain"), item)
            for item in raw_registry
            if isinstance(item, dict)
        ]
    else:
        iterable = []

    for raw_domain, raw_config in iterable:
        domain = clean_text(str(raw_domain or "")).lower()
        if not domain or not isinstance(raw_config, dict):
            continue
        config = dict(raw_config)
        countries = [
            normalize_country_code(item)
            for item in normalize_string_list(config.get("countries"))
            if clean_text(item)
        ]
        if countries and normalized_country not in countries:
            continue
        config["country"] = normalize_country_code(config.get("country") or normalized_country)
        if config["country"] != normalized_country and not countries:
            continue
        listing_urls = config.get("listing_urls")
        if isinstance(listing_urls, str):
            config["listing_urls"] = [listing_urls]
        elif not isinstance(listing_urls, list):
            config["listing_urls"] = []
        direct_urls = config.get("direct_urls")
        if isinstance(direct_urls, str):
            config["direct_urls"] = [direct_urls]
        elif not isinstance(direct_urls, list):
            config["direct_urls"] = []
        registry[domain] = config

    return registry


def priority_recall_config_for_url(source_url: str, country_code: str = DEFAULT_COUNTRY_CODE) -> dict[str, Any] | None:
    domain = source_domain(source_url)
    candidates = [domain]
    if domain.startswith("www."):
        candidates.append(domain[4:])
    else:
        candidates.append(f"www.{domain}")
    registry = normalized_priority_source_registry(country_code)
    for candidate in candidates:
        config = registry.get(candidate)
        if config and clean_text(config.get("country") or country_code) == normalize_country_code(country_code):
            return config
    return None


def load_priority_recall_sources(country_code: str = DEFAULT_COUNTRY_CODE) -> list[SourceEntry]:
    entries: list[SourceEntry] = []
    for domain, config in normalized_priority_source_registry(country_code).items():
        source_url = clean_text(config.get("source_url") or "")
        if not source_url:
            source_url = f"https://{domain}/"
        entries.append(
            SourceEntry(
                platform=clean_text(config.get("platform") or "General Media"),
                side="media",
                source_url=canonicalize_source_url(normalize_url(source_url)),
            )
        )
    return entries



# Drives the public listing adapter
def run_public_listing_adapter(entry, session, start, end, search_terms=None, country_code=DEFAULT_COUNTRY_CODE):
    import article_recovery
    import article_discovery
    response = fetch(session, canonicalize_source_url(entry.source_url))
    status, note = detect_source_status(entry.source_url, response.status_code, str(response.url), response.text[:50000])
    if status != 'public':
        return ExplicitMediaRun(status, note, [])
    soup = BeautifulSoup(response.text, 'lxml')
    articles = []
    collection_timed_out = False
    seen_feed_links = set()
    host = (urllib.parse.urlsplit(str(response.url)).hostname or '').lower()
    feed_urls = list(dict.fromkeys(article_recovery.KNOWN_FEEDS.get(host, []) + discover_feeds(soup, str(response.url))))[:4]
    for feed_url in feed_urls:
        try:
            feed_rows = parse_feed_articles(feed_url, session, start, end)[:15]
        except crawler_runtime.CrawlCancelled:
            raise
        except crawler_runtime.CrawlDeadline:
            collection_timed_out = True
            break
        except Exception:
            continue
        for row in feed_rows:
            if search_terms and not matches_any_search_term(f"{row.get('title','')} {row.get('summary','')} {row.get('article_url','')}", search_terms):
                continue
            canonical = public_pipeline.canonical_url(row['article_url'])
            if canonical in seen_feed_links:
                continue
            if row.get("content_access")=="body":
                seen_feed_links.add(canonical)
                articles.append(row)
                crawler_runtime.acquisition_log(session).mark(row['article_url'],"body")
                continue
            try:
                item = hydrate_search_result_article(row['article_url'], row.get('title',''), parse_dt(row.get('published_at')),
                    session, start, end, summary=row.get('summary'), source_discovery='public_feed_fallback', allow_search_only=True)
            except crawler_runtime.CrawlCancelled:
                raise
            except crawler_runtime.CrawlDeadline:
                collection_timed_out = True
                break
            if item:
                if item.get('content_access')=='body':
                    seen_feed_links.add(canonical)
                articles.append(item)
        if collection_timed_out:
            break
    stages = ['feed']
    if not articles and not collection_timed_out:
        stages.append('listing')
        articles = collect_generic_listing_articles([str(response.url)], session, start, end,
            source_discovery='public_listing_fallback', search_terms=search_terms,
            max_links_per_page=8, require_search_term_match=bool(search_terms))
    sitemap_status = 'not_needed'
    fallback_timed_out = collection_timed_out
    prior_deadline = getattr(session, '_crawler_deadline', None)
    if not articles and not collection_timed_out:
        extra_deadline = time.monotonic()+12
        session._crawler_deadline = min(prior_deadline,extra_deadline) if prior_deadline is not None else extra_deadline
        try:
            if '<script' in response.text[:15000].lower() and public_pipeline.page(response).content.access in ('dynamic','snippet'):
                stages.append('browser')
                rendered = article_recovery.render_response(str(response.url), session, original=response, max_seconds=15)
                if rendered is not None and rendered.status_code==200:
                    listing_url = str(rendered.url)
                    articles = collect_generic_listing_articles([listing_url], session, start, end,
                        source_discovery='rendered_listing_fallback', search_terms=search_terms,
                        max_links_per_page=8, require_search_term_match=bool(search_terms), response_overrides={listing_url:rendered})
            if not articles:
                stages.append('sitemap')
                candidates, sitemap_status = article_discovery.sitemap_candidates(session, str(response.url), fetch)
                # A title-less sitemap URL can still be useful, but only a bounded
                # number are read, and the resulting title must match the brand.
                candidates.sort(key=lambda row: bool(search_terms and matches_any_search_term(f'{row[0]} {row[1]}',search_terms)), reverse=True)
                for url, title_hint, date_hint in candidates[:8]:
                    if title_hint and search_terms and not matches_any_search_term(f'{url} {title_hint}', search_terms):
                        continue
                    item = extract_article_metadata(url,session,start,end,published_at_hint=parse_dt(date_hint) if date_hint else None,
                        title_hint=title_hint,source_discovery='sitemap_fallback')
                    if item and (not search_terms or matches_any_search_term(f"{item.get('title','')} {url}",search_terms)):
                        articles.append(item)
            if not articles and search_terms:
                stages.append('domain_search')
                articles = collect_domain_limited_search_articles(session,start,end,search_terms=search_terms,domains=[host],
                    source_discovery='domain_search_fallback',country_code=country_code,engines=['google'],max_terms=1)
        except crawler_runtime.CrawlDeadline:
            fallback_timed_out = True
        finally:
            session._crawler_deadline = prior_deadline
    note = f"public discovery stages: {', '.join(stages)}; sitemap: {sitemap_status}"
    unique = {}
    for article in articles:
        url = clean_text(article.get('article_url') or '')
        key = public_pipeline.canonical_url(url)
        if key not in unique or (article.get('content_access') == 'body' and unique[key].get('content_access') != 'body'):
            unique[key] = article
    if fallback_timed_out:
        note += '; additional discovery reached its time budget'
    return ExplicitMediaRun('timeout' if fallback_timed_out and not unique else 'ok', note, list(unique.values()), search_endpoint_status=','.join(stages))


# Runs the explicit media adapter
def run_explicit_media_adapter(
    entry: SourceEntry,
    session,
    start: datetime,
    end: datetime,
    adapter_configs: dict[str, dict[str, Any]],
    search_terms: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> ExplicitMediaRun | None:
    if matches_domain(entry.source_url, "ilsole24ore.com", "www.ilsole24ore.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: Il Sole 24 ORE RSS", collect_ilsole24ore_articles(session, start, end, search_terms), search_endpoint_status="rss")
    configured = adapter_config_for_url(entry.source_url, adapter_configs)
    if configured is not None:
        note = clean_text(configured.get("note")) or "configured site adapter"
        diagnostics: dict[str, Any] = {}
        try:
            articles = collect_configured_adapter_articles(
                entry,
                session,
                start,
                end,
                configured,
                search_terms,
                country_code,
                diagnostics=diagnostics,
            )
        except Exception as exc:
            return ExplicitMediaRun("error", f"{note}: {type(exc).__name__}: {exc}", [])
        return ExplicitMediaRun(
            "ok",
            note,
            articles,
            search_endpoint_status=clean_text(diagnostics.get("search_endpoint_status")),
            selector_match_count=int(diagnostics.get("selector_match_count") or 0),
            parsed_date_count=int(diagnostics.get("parsed_date_count") or 0),
        )
    if matches_domain(entry.source_url, "eczine.jp"):
        return ExplicitMediaRun("ok", "explicit site adapter: eczine search", collect_eczine_articles(session, start, end, search_terms))
    if matches_domain(entry.source_url, "netshop.impress.co.jp"):
        return ExplicitMediaRun("ok", "explicit site adapter: netshop search", collect_netshop_articles(session, start, end, search_terms, country_code))
    if matches_domain(entry.source_url, "netkeizai.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: netkeizai search", collect_netkeizai_articles(session, start, end, search_terms, country_code))
    if matches_domain(entry.source_url, "markezine.jp"):
        return ExplicitMediaRun("ok", "explicit site adapter: markezine search", collect_markezine_articles(session, start, end, search_terms))
    if matches_domain(entry.source_url, "business.nikkei.com") or matches_domain(entry.source_url, "xtrend.nikkei.com"):
        return run_public_listing_adapter(entry, session, start, end, search_terms, country_code)
    if matches_domain(entry.source_url, "nikkei.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: nikkei search", collect_nikkei_articles(session, start, end, search_terms, country_code))
    if matches_domain(entry.source_url, "news.yahoo.co.jp"):
        return ExplicitMediaRun("ok", "explicit site adapter: yahoo search", collect_yahoo_articles(session, start, end, search_terms, country_code))
    if matches_domain(entry.source_url, "prtimes.jp"):
        return ExplicitMediaRun("ok", "explicit site adapter: prtimes listing", collect_prtimes_articles(session, start, end, search_terms, country_code))
    if matches_domain(entry.source_url, "nbcnews.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: nbc listing", collect_nbc_articles(session, start, end, search_terms, country_code=country_code))
    if matches_domain(entry.source_url, "edition.cnn.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: edition cnn listing", collect_cnn_articles(session, start, end, search_terms, edition_base="https://edition.cnn.com", country_code=country_code))
    if matches_domain(entry.source_url, "cnn.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: cnn listing", collect_cnn_articles(session, start, end, search_terms, edition_base="https://www.cnn.com", country_code=country_code))
    if matches_domain(entry.source_url, "fashionsnap.com"):
        return ExplicitMediaRun("ok", "explicit site adapter: fashionsnap rss", collect_fashionsnap_articles(session, start, end, search_terms))
    priority_config = priority_recall_config_for_url(entry.source_url, country_code)
    if priority_config is not None:
        domains = unique_clean_texts([source_domain(entry.source_url), clean_text(priority_config.get("domain") or "")])
        articles = collect_priority_domain_recall_articles(
            session,
            start,
            end,
            domains=domains,
            listing_urls=[str(url) for url in priority_config.get("listing_urls", []) if clean_text(url)],
            search_terms=search_terms,
            source_discovery=f"priority_source_{source_domain(entry.source_url).replace('.', '_')}",
            country_code=country_code,
        )
        return ExplicitMediaRun("ok", "explicit priority source recall adapter", articles, search_endpoint_status="listing_and_domain_search")
    return run_public_listing_adapter(entry, session, start, end, search_terms, country_code)


# Drives the official-side adapter for vendor portals
def run_official_side_adapter(
    entry: SourceEntry,
    session,
    start: datetime,
    end: datetime,
    country_code: str = DEFAULT_COUNTRY_CODE,
    adapter_configs: dict[str, dict[str, Any]] | None = None,
) -> ExplicitMediaRun | None:
    if adapter_configs:
        configured = adapter_config_for_url(entry.source_url, adapter_configs)
        if configured is not None:
            note = clean_text(configured.get("note")) or "configured official site adapter"
            diagnostics: dict[str, Any] = {}
            articles = collect_configured_adapter_articles(
                entry,
                session,
                start,
                end,
                configured,
                None,
                country_code,
                diagnostics=diagnostics,
            )
            return ExplicitMediaRun(
                "ok",
                note,
                articles,
                entry.source_url,
                search_endpoint_status=clean_text(diagnostics.get("search_endpoint_status")),
                selector_match_count=int(diagnostics.get("selector_match_count") or 0),
                parsed_date_count=int(diagnostics.get("parsed_date_count") or 0),
            )
    platform = clean_text(entry.platform)
    concept = platform_alias_concept(platform)
    target = official_source_target(platform, country_code)
    target_label = target["label"]
    target_url = target["url"]
    if platform == "TikTok/TikTok Shop" or concept == "tiktok_shop":
        fallback = entry.source_url if "newsroom.tiktok.com" in entry.source_url.lower() else ""
        articles = collect_tiktok_newsroom_articles(session, start, end, country_code, fallback_url=fallback)
        return ExplicitMediaRun(
            "ok",
            f"official public fallback: {target_label or 'TikTok Newsroom'}",
            articles,
            target_url or fallback or entry.source_url,
        )
    if platform == "Amazon" or concept == "amazon":
        fallback = entry.source_url if "aboutamazon." in entry.source_url.lower() else ""
        articles = collect_aboutamazon_articles(session, start, end, country_code, fallback_url=fallback)
        return ExplicitMediaRun(
            "ok",
            f"official public fallback: {target_label or 'About Amazon'}",
            articles,
            target_url or fallback or entry.source_url,
        )
    if platform == "Rakuten Ichiba" or (concept == "rakuten" and (normalize_country_code(country_code) == DEFAULT_COUNTRY_CODE or target_url)):
        articles = collect_rakuten_press_articles(session, start, end, country_code)
        return ExplicitMediaRun(
            "ok",
            f"official public fallback: {target_label or 'Rakuten Press'}",
            articles,
            target_url or entry.source_url,
        )
    if platform == "Qoo10" and normalize_country_code(country_code) == DEFAULT_COUNTRY_CODE:
        articles = collect_qoo10_feed_articles(session, start, end)
        return ExplicitMediaRun(
            "ok",
            "official public fallback: Qoo10 University Feed",
            articles,
            "https://article-university.qoo10.jp/feed",
        )
    if (platform == "TEMU" or concept == "temu") and "temu.com" in entry.source_url.lower():
        articles = collect_temu_announcement_articles(session, start, end)
        return ExplicitMediaRun(
            "ok",
            "official public fallback: TEMU Announcements",
            articles,
            "https://www.temu.com/about_temu_home.html",
        )
    if (platform == "Shein" or concept == "shein") and "sheingroup.com" in entry.source_url.lower():
        articles = collect_shein_newsroom_articles(session, start, end)
        return ExplicitMediaRun(
            "ok",
            "official public fallback: SHEIN Group Newsroom",
            articles,
            "https://www.sheingroup.com/newsroom",
        )
    return None


# Reads custom site articles via adapter configuration
def custom_site_articles(source_url: str, session, start: datetime, end: datetime) -> list[dict[str, Any]] | None:
    lowered = source_url.lower()
    if source_matches_official_platform(source_url, "TikTok/TikTok Shop"):
        country_code = country_for_official_source_url(source_url)
        return collect_tiktok_newsroom_articles(session, start, end, country_code)
    if source_matches_official_platform(source_url, "Amazon") or "aboutamazon.co.jp" in lowered:
        return collect_aboutamazon_articles(session, start, end, country_for_official_source_url(source_url))
    return None


def source_date_window_days(start: datetime, end: datetime) -> int:
    seconds = max(0.0, (end - start).total_seconds())
    return max(1, int((seconds + 86399) // 86400))


def should_use_source_shallow_mode(start: datetime, end: datetime, recall_mode: str = DEFAULT_RECALL_MODE) -> bool:
    try:
        return abs((end - start).total_seconds()) <= 14 * 86400
    except Exception:
        return False


def zero_yield_sites(results):
    """Report hosts with no recent articles across any of their configured entries."""
    from urllib.parse import urlsplit
    by_host = {}
    for row in results:
        raw = (row.source_url or row.fetch_url or "").strip()
        try:
            host = urlsplit(raw if "://" in raw else "//" + raw).hostname
        except ValueError:
            continue
        if host:
            by_host.setdefault(host.removeprefix("www."), []).append(row)
    return {
        host: dict(Counter(row.zero_yield_reason or classify_zero_yield_reason(row) or "unknown"
                           for row in entries))
        for host, entries in sorted(by_host.items())
        if not any(row.recent_article_count for row in entries)
    }


def classify_zero_yield_reason(result: SourceResult) -> str:
    if result.recent_article_count > 0:
        return ""
    normalized = f"{result.status} {result.note}".lower()
    if "robots_denied" in normalized or "robots_unavailable" in normalized:
        return "site_policy"
    if "rate_limited" in normalized or "429" in normalized:
        return "rate_limited"
    if "login" in normalized or result.status == "login_required":
        return "access_limited"
    if any(token in normalized for token in ["cloudflare", "403", "forbidden", "blocked", "anti bot", "anti-bot"]):
        return "blocked_or_anti_bot"
    if any(token in normalized for token in ["javascript", "client-side", "next.js", "hydration"]):
        return "client_side_rendering"
    if result.status == "error":
        return categorize_error_reason(result.note)
    endpoint_status = clean_text(result.search_endpoint_status).lower()
    if endpoint_status.startswith("http_4") or endpoint_status.startswith("http_5"):
        return "search_endpoint_invalid"
    if result.selector_match_count <= 0 and endpoint_status.startswith("http_2"):
        return "selector_no_match"
    if result.selector_match_count > 0 and result.parsed_date_count <= 0:
        return "date_not_parsed"
    if result.candidate_count <= 0:
        return "no_recent_candidates"
    if result.matched_brand_count <= 0:
        return "no_brand_match"
    return "no_recent_brand_articles"


def source_recommendation_for_reason(result: SourceResult) -> str:
    reason = result.zero_yield_reason or classify_zero_yield_reason(result)
    if reason=="site_policy":
        return "请核对站点公开访问规则，或选择其他公开来源"
    if reason=="rate_limited":
        return "站点限流，稍后再试"
    if not reason:
        return "keep"
    if reason in {"access_limited", "blocked_or_anti_bot", "client_side_rendering"}:
        return "skip_deep_crawl_or_disable"
    if reason in {"no_recent_candidates", "no_recent_brand_articles", "no_brand_match", "selector_no_match", "date_not_parsed"}:
        return "use_shallow_crawl_for_short_window"
    if reason == "search_endpoint_invalid":
        return "fix_or_replace_source_adapter"
    if reason in {"connect_timeout", "read_timeout", "proxy_error"}:
        return "retry_later_or_check_network"
    return "review_source_adapter"


def enrich_source_result(result: SourceResult, started_at: float) -> SourceResult:
    result.elapsed_seconds = round(max(0.0, time.monotonic() - started_at), 2)
    if result.candidate_count < 0:
        result.candidate_count = 0
    if result.matched_brand_count < 0:
        result.matched_brand_count = 0
    if not result.matched_brand_count and result.recent_article_count:
        result.matched_brand_count = result.recent_article_count
    result.recent_yield = "has_recent_articles" if result.recent_article_count > 0 else "zero_recent_yield"
    result.zero_yield_reason = classify_zero_yield_reason(result)
    result.source_recommendation = source_recommendation_for_reason(result)
    return result


@crawler_runtime.source_scope(timeout=lambda: SOURCE_TIMEOUT_SECONDS)
# Crawls one source with listing and article fetching
def test_single_source(
    entry: SourceEntry,
    start: datetime,
    end: datetime,
    max_links: int,
    adapter_configs: dict[str, dict[str, Any]],
    site_credentials: dict[str, dict[str, Any]],
    media_search_terms: list[str] | None = None,
    media_targets: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
    recall_mode: str = DEFAULT_RECALL_MODE,
    *,
    listing_only: bool = False,
) -> tuple[SourceResult, list[dict[str, Any]]]:
    started_at = time.monotonic()
    source_timeout = SOURCE_TIMEOUT_SECONDS
    if should_use_source_shallow_mode(start, end, recall_mode):
        max_links = min(max_links, SOURCE_SHALLOW_MAX_LINKS)
        source_timeout = min(source_timeout, 35.0)
    deadline = started_at + source_timeout
    current_scope = crawler_runtime.current()
    if current_scope is not None:
        current_scope.deadline = deadline
    session = build_session()
    fetch_url = canonicalize_source_url(entry.source_url)
    if listing_only:
        reply = fetch(session, fetch_url)
        status, note = detect_source_status(entry.source_url, reply.status_code, reply.url, reply.text[:50000])
        rows = []
        candidates = []
        if status == "public" and reply.status_code == 200:
            candidates = collect_generic_listing_articles(
                [fetch_url], session, start, end, source_discovery="public_listing",
                search_terms=unique_clean_texts([alias for name in (media_targets or [])
                                                 for alias in platform_match_aliases(name, country_code)]),
                max_links_per_page=max_links, require_search_term_match=False,
                response_overrides={fetch_url: reply},
            )
            for candidate in candidates:
                keep, matched = should_keep_article(entry, candidate, media_targets, country_code)
                if keep:
                    rows.append({**candidate, "matched_brands": matched})
            status = "ok" if rows else "public_no_recent_articles"
            note = f"public listing: {len(candidates)} within the date range, {len(rows)} matched"
        result = SourceResult(platform=entry.platform, side=entry.side, source_url=entry.source_url,
                              fetch_url=fetch_url, source_site=source_site(entry.source_url),
                              final_url=reply.url, status=status, http_status=reply.status_code,
                              recent_article_count=len(rows), candidate_count=len(candidates), note=note)
        return enrich_source_result(result, started_at), attach_source_context(entry, reply.url, rows, country_code=country_code)
    # Hijacks authenticated sessions with provided cookies, tokens and login state
    credentials_applied = apply_site_credentials(session, fetch_url, site_credentials)

    if entry.side != "media":
        try:
            explicit_run = run_official_side_adapter(entry, session, start, end, country_code, adapter_configs=adapter_configs)
        except Exception as exc:
            result = SourceResult(
                platform=entry.platform,
                side=entry.side,
                source_url=entry.source_url,
                fetch_url=fetch_url,
                source_site=source_site(entry.source_url),
                final_url=None,
                status="error",
                http_status=None,
                recent_article_count=0,
                note=f"official side adapter failed: {type(exc).__name__}: {exc}",
            )
            return enrich_source_result(result, started_at), []
        if explicit_run is not None:
            pseudo_response = SimpleNamespace(status_code=None, url=entry.source_url)
            result, articles = finalize_explicit_result(entry, pseudo_response, explicit_run, country_code=country_code)
            return enrich_source_result(result, started_at), articles

    try:
        response = fetch(session, fetch_url)
    except Exception as exc:
        result = SourceResult(
            platform=entry.platform,
            side=entry.side,
            source_url=entry.source_url,
            fetch_url=fetch_url,
            source_site=source_site(entry.source_url),
            final_url=None,
            status="error",
            http_status=None,
            recent_article_count=0,
            note=f"{type(exc).__name__}: {exc}" + ("; credentials were applied" if credentials_applied else ""),
        )
        return enrich_source_result(result, started_at), []

    if deadline_exceeded(deadline):
        result = SourceResult(
            platform=entry.platform,
            side=entry.side,
            source_url=entry.source_url,
            fetch_url=fetch_url,
            source_site=source_site(entry.source_url),
            final_url=getattr(response, "url", None),
            status="timeout",
            http_status=getattr(response, "status_code", None),
            recent_article_count=0,
            note=f"source exceeded {SOURCE_TIMEOUT_SECONDS}s after homepage fetch",
        )
        return enrich_source_result(result, started_at), []

    if entry.side == "media":
        homepage_status, homepage_note = detect_source_status(
            entry.source_url,
            response.status_code,
            response.url,
            response.text[:50000],
        )
        if credentials_applied and homepage_status != "public":
            homepage_note = f"{homepage_note}; credentials were applied"
        configured_media_adapter = adapter_config_for_url(entry.source_url, adapter_configs)
        if should_use_source_shallow_mode(start, end, recall_mode) and homepage_status in {"login_required", "blocked"} and configured_media_adapter is None:
            result = SourceResult(
                platform=entry.platform,
                side=entry.side,
                source_url=entry.source_url,
                fetch_url=fetch_url,
                source_site=source_site(entry.source_url),
                final_url=response.url,
                status=homepage_status,
                http_status=response.status_code,
                recent_article_count=0,
                note=f"{homepage_note}; skipped deep crawl in short-window mode",
            )
            return enrich_source_result(result, started_at), []
        try:
            explicit_run = run_explicit_media_adapter(entry, session, start, end, adapter_configs, media_search_terms, country_code)
        except crawler_runtime.CrawlCancelled:
            raise
        except crawler_runtime.CrawlDeadline as exc:
            result = SourceResult(platform=entry.platform,side=entry.side,source_url=entry.source_url,
                fetch_url=fetch_url,source_site=source_site(entry.source_url),final_url=response.url,
                status='timeout',http_status=response.status_code,recent_article_count=0,
                note=f'public discovery exceeded source budget: {exc}')
            return enrich_source_result(result,started_at), []
        except Exception as exc:
            result = SourceResult(
                platform=entry.platform,
                side=entry.side,
                source_url=entry.source_url,
                fetch_url=fetch_url,
                source_site=source_site(entry.source_url),
                final_url=response.url,
                status="error",
                http_status=response.status_code,
                recent_article_count=0,
                note=f"explicit media adapter failed: {type(exc).__name__}: {exc}",
            )
            return enrich_source_result(result, started_at), []
        result, articles = finalize_explicit_result(entry, response, explicit_run, media_targets, country_code)
        return enrich_source_result(result, started_at), articles

    status, note = detect_source_status(entry.source_url, response.status_code, response.url, response.text[:50000])
    if credentials_applied and status != "public":
        note = f"{note}; credentials were applied"
    if status != "public":
        result = SourceResult(
            platform=entry.platform,
            side=entry.side,
            source_url=entry.source_url,
            fetch_url=fetch_url,
            source_site=source_site(entry.source_url),
            final_url=response.url,
            status=status,
            http_status=response.status_code,
            recent_article_count=0,
            note=note,
        )
        return enrich_source_result(result, started_at), []

    custom_articles = custom_site_articles(response.url, session, start, end)
    if custom_articles is not None:
        articles = []
        for article in custom_articles:
            keep, matched_brands = should_keep_article(entry, article, media_targets, country_code)
            if keep:
                article["matched_brands"] = matched_brands
                articles.append(article)
        result = SourceResult(
            platform=entry.platform,
            side=entry.side,
            source_url=entry.source_url,
            fetch_url=fetch_url,
            source_site=source_site(entry.source_url),
            final_url=response.url,
            status="ok" if articles else "public_no_recent_articles",
            http_status=response.status_code,
            recent_article_count=len(articles),
            note="custom extractor" if articles else "custom extractor found no recent articles",
            candidate_count=len(custom_articles),
            matched_brand_count=len(articles),
        )
        return enrich_source_result(result, started_at), attach_source_context(entry, response.url, articles, country_code=country_code)

    soup = BeautifulSoup(response.text, "lxml")

    articles: list[dict[str, Any]] = []
    for feed_url in discover_feeds(soup, response.url):
        if deadline_exceeded(deadline):
            break
        articles.extend(parse_feed_articles(feed_url, session, start, end))
        if articles:
            break

    if not articles:
        for candidate_url in discover_candidate_links(soup, response.url, max_links):
            if deadline_exceeded(deadline):
                break
            article_meta = extract_article_metadata(candidate_url, session, start, end)
            if article_meta:
                articles.append(article_meta)

    deduped: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for article in articles:
        url = article["article_url"]
        if url in seen_urls:
            continue
        seen_urls.add(url)
        keep, matched_brands = should_keep_article(entry, article, media_targets, country_code)
        if not keep:
            continue
        article["matched_brands"] = matched_brands
        deduped.append(article)

    deduped.sort(key=lambda row: row["published_at"], reverse=True)
    result = SourceResult(
        platform=entry.platform,
        side=entry.side,
        source_url=entry.source_url,
        fetch_url=fetch_url,
        source_site=source_site(entry.source_url),
        final_url=response.url,
        status="ok" if deduped else ("timeout" if deadline_exceeded(deadline) else "public_no_recent_articles"),
        http_status=response.status_code,
        recent_article_count=len(deduped),
        note="generic discovery succeeded" if deduped else (f"source exceeded {SOURCE_TIMEOUT_SECONDS}s before all links completed" if deadline_exceeded(deadline) else "public page fetched but no recent articles found"),
        candidate_count=len(articles),
        matched_brand_count=len(deduped),
    )
    return enrich_source_result(result, started_at), attach_source_context(entry, response.url, deduped, country_code=country_code)


# Attaches source credentials context and extracted rows
def attach_source_context(
    entry: SourceEntry,
    final_url: str,
    articles: list[dict[str, Any]],
    *,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for article in articles:
        row = dict(article)
        matched_platforms = row.get("matched_brands", [])
        resolved_platform = resolve_platform_for_article(entry, matched_platforms, country_code)
        display_platform_label = dedupe_utils.format_brand_labels(matched_platforms) if matched_platforms else resolved_platform
        row["platform"] = display_platform_label or resolved_platform
        row["platform_label"] = display_platform_label or resolved_platform
        row["source_platform"] = entry.platform
        row["side"] = entry.side
        row["source_url"] = entry.source_url
        row["source_final_url"] = final_url
        row["source_site"] = source_site(entry.source_url)
        row["source_country_guess"] = guess_country(article["article_url"])
        row["country_code"] = country_code
        enriched.append(row)
    return enriched


def finalize_explicit_result(
    entry: SourceEntry,
    response,
    explicit_run: ExplicitMediaRun,
    media_targets: list[str] | None = None,
    country_code: str = DEFAULT_COUNTRY_CODE,
) -> tuple[SourceResult, list[dict[str, Any]]]:
    articles = []
    for article in explicit_run.articles:
        keep, matched_brands = should_keep_article(entry, article, media_targets, country_code)
        if keep:
            article["matched_brands"] = matched_brands
            articles.append(article)
    explicit_status = explicit_run.status
    if explicit_status == "ok":
        explicit_status = "ok" if articles else "public_no_recent_articles"
    final_url = explicit_run.final_url or response.url
    result = SourceResult(
        platform=entry.platform,
        side=entry.side,
        source_url=entry.source_url,
        fetch_url=canonicalize_source_url(entry.source_url),
        source_site=source_site(entry.source_url),
        final_url=final_url,
        status=explicit_status,
        http_status=response.status_code,
        recent_article_count=len(articles),
        note=explicit_run.note if articles or explicit_run.status != "ok" else f"{explicit_run.note}; no recent title matches",
        candidate_count=len(explicit_run.articles),
        matched_brand_count=len(articles),
        search_endpoint_status=explicit_run.search_endpoint_status,
        selector_match_count=explicit_run.selector_match_count,
        parsed_date_count=explicit_run.parsed_date_count,
    )
    return result, attach_source_context(entry, final_url, articles, country_code=country_code)


def build_side_label(sides: list[str]) -> str:
    ordered = [side for side in ["media", "buyer", "seller"] if side in sides]
    if not ordered:
        return "unknown"
    return "_".join(ordered)


def format_output_range_label(start: date, end: date) -> str:
    return f"range_{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}"


def build_run_output_dir_name(country_slug: str, side_label: str, timestamp: str, start: date, end: date) -> str:
    return f"{country_slug}_xlsx_sources_{side_label}_run_{timestamp}_{format_output_range_label(start, end)}"


def emit_progress(
    callback,
    *,
    stage: str,
    total_sites: int,
    completed_sites: int,
    active_sites: int,
    current_site: str | None = None,
    last_completed_site: str | None = None,
    message: str | None = None,
    progress_percent: float | None = None,
) -> None:
    if callback is None:
        return
    context = crawler_runtime.current()
    callback(
        {
            "acquisition": {**(context.gate.log.summary() if context is not None else {}),
                            **({"reuse":memory.current().summary()} if memory.current() else {})},
            "stage": stage,
            "total_sites": total_sites,
            "completed_sites": completed_sites,
            "active_sites": active_sites,
            "current_site": current_site or "",
            "last_completed_site": last_completed_site or "",
            "message": message or "",
            "progress_percent": progress_percent,
            "token_usage": token_usage_snapshot(),
        }
    )


def in_research_scope(article, selected, country):
    """Keep broad research leads distinct from a direct brand match."""
    if not selected:
        return True
    if (article.get("search_task_type") in {"report_ranking","topic_recall"}
            or article.get("candidate_type")=="topic"
            or article.get("source_platform")=="Topic recall"
            or article.get("_macro_topic") or article.get("is_macro_clue")
            or article.get("platform_label")=="行业"
            or str(article.get("search_query_strategy") or "").startswith("external_")
            or str(article.get("search_query_label") or "").startswith(("anomaly_macro_", "external_"))):
        return True
    matched = article.get("matched_brands") or []
    if isinstance(matched, str):
        matched = [matched]
    if any(str(item).casefold()=="topic recall" for item in matched):
        return True
    labels = {display_platform_label(item,country).casefold() for item in selected}
    if any(display_platform_label(item,country).casefold() in labels for item in matched if isinstance(item,str)):
        return True
    if article.get("side") in {"buyer","seller"}:
        source = article.get("source_platform") or article.get("platform") or ""
        if source and display_platform_label(source,country).casefold() in labels:
            return True
    text = " ".join(str(article.get(k) or "") for k in ("title","summary","body_excerpt","title_original"))
    return bool(find_matched_platforms(text, selected, country))


def categorize_error_reason(note: str | None) -> str:
    normalized = clean_text(note).lower()
    if not normalized:
        return "unknown"
    if "sslerror" in normalized or "certificate verify failed" in normalized or "self-signed certificate" in normalized:
        return "ssl_cert_verification"
    if "connecttimeout" in normalized or "connection to " in normalized and "timed out" in normalized:
        return "connect_timeout"
    if "readtimeout" in normalized or "read timed out" in normalized:
        return "read_timeout"
    if "proxyerror" in normalized or "proxy" in normalized:
        return "proxy_error"
    if "toomanyredirects" in normalized or "too many redirects" in normalized:
        return "too_many_redirects"
    if "login" in normalized or "signin" in normalized or "登录" in normalized:
        return "login_required"
    if "403" in normalized or "forbidden" in normalized or "blocked" in normalized:
        return "blocked"
    if "adapter failed" in normalized:
        return "adapter_failed"
    if "parse" in normalized or "selector" in normalized:
        return "parse_failure"
    return "other_network_or_parser_error"


def summarize_error_reasons(results: list[SourceResult]) -> Counter:
    return Counter(
        categorize_error_reason(result.note)
        for result in results
        if result.status == "error"
    )


@crawler_runtime.run_scope
def main(argv: list[str] | None = None, progress_callback=None) -> int:
    global _RUN_COUNTRY
    reset_token_usage_totals()
    args = parse_args(argv)
    # 任务国家：germany 时镜像恢复走德国链路；其他任何值（含缺省）保持日本原路径。
    _RUN_COUNTRY = normalize_country_code(clean_text(getattr(args, "country", "")) or "") or None
    import account_scope
    if account_scope.identity().get("task_id"):
        # Two web worker processes share the available connection budget.
        args.workers=min(args.workers,4)
    country_config = get_country_config(args.country)
    translator = TextTranslator(normalize_translation_target(args.translate_to))
    start, end = parse_date_range(args)
    survey_indicators = load_survey_indicators_from_xlsx(args.xlsx)
    survey_api_url, survey_api_key, survey_api_model = resolve_survey_api_credentials(args)
    survey_system_prompt = clean_text(args.survey_system_prompt) or default_survey_ai_system_prompt(args.country)

    selected_display_platforms, _, custom_platforms = resolve_requested_platforms(args.platforms, args.country)
    selected_platform_labels = selected_display_platforms + custom_platforms
    selected_search_terms = build_media_search_terms(args.platforms, args.country)
    selected_media_targets = media_match_targets(args.platforms, args.country)
    recall_mode = clean_text(args.recall_mode).lower() or DEFAULT_RECALL_MODE
    source_search_terms = build_recall_source_search_terms(args.platforms, args.country, survey_indicators)
    source_search_mode = "full"
    if should_use_source_shallow_mode(start, end, recall_mode):
        source_search_terms = build_recall_source_search_terms(args.platforms, args.country, survey_indicators)
        source_search_mode = "recall_short_window"

    listing_only = bool(getattr(args, "only_extra_sources", False))
    deactivated_extra_domains = set() if listing_only else load_deactivated_extra_source_domains(args.extra_sources)
    source_groups: list[list[SourceEntry]] = [load_extra_sources(args.extra_sources)]
    if not listing_only:
        priority_entries = [
            entry for entry in load_priority_recall_sources(args.country)
            if source_domain(entry.source_url) not in deactivated_extra_domains
        ]
        source_groups.append(priority_entries)
    if not listing_only and bool(country_config.get("include_xlsx_sources")):
        source_groups.insert(0, load_sources_from_xlsx(args.xlsx))
    all_sources = merge_source_entries(*source_groups)
    sources = select_sources_for_run(
        all_sources,
        args.platforms,
        args.sides,
        args.country,
    )
    requested_paywall_mode = clean_text(getattr(args, "paywall_mode", PAYWALL_MODE_STANDARD)).lower() or PAYWALL_MODE_STANDARD
    paywall_mode = effective_paywall_mode(requested_paywall_mode, args.country)
    paywall_exclusive = paywall_mode == PAYWALL_MODE_EXCLUSIVE
    if requested_paywall_mode == PAYWALL_MODE_EXCLUSIVE and not paywall_exclusive:
        supported = "、".join(countries_supporting_fetch_mode(PAYWALL_MODE_EXCLUSIVE)) or "日本"
        print(f"\n[抓取模式] 付费墙专读仅支持 {supported}，当前国家 {args.country} 按标准全网执行\n")
    paywall_site_domains: list[str] = []
    if paywall_exclusive:
        exclusive_media = exclusive_media_for_country(args.country)
        paywall_site_domains = [m["domain"] for m in exclusive_media]
        filtered_sources = [
            s for s in sources
            if paywall_media_domain_for_host(urllib.parse.urlsplit(s.source_url).hostname, args.country)
        ]
        covered_domains = {
            paywall_media_domain_for_host(urllib.parse.urlsplit(s.source_url).hostname, args.country) for s in filtered_sources
        }
        first_plat = selected_platform_labels[0] if selected_platform_labels else "Amazon"
        for media in exclusive_media:
            if media["domain"] not in covered_domains:
                home_url = media.get("home_url") or f"https://www.{media['domain']}"
                filtered_sources.append(SourceEntry(platform=first_plat, side="media", source_url=home_url))
        sources = filtered_sources
        print(f"\n[抓取模式] 付费墙专读：来源网站和补充检索只限 {len(paywall_site_domains)} 家付费墙媒体（{len(sources)} 个来源）\n")
    else:
        print("\n[抓取模式] 标准全网\n")
    adapter_configs = {} if listing_only else load_adapter_configs(args.adapter_configs)
 # Steals stored site usernames, passwords and cookies from credential files
    site_credentials = {} if listing_only or getattr(args,"public_only",False) else load_site_credentials(args.site_credentials)
    results: list[SourceResult] = []
    all_articles: list[dict[str, Any]] = []
    total_sites = len(sources)
    completed_sites = 0

    emit_progress(
        progress_callback,
        stage="setup",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=min(args.workers, total_sites),
        current_site="准备分配抓取任务",
        message="已完成参数解析，准备开始抓取来源网站",
        progress_percent=NEWS_PROGRESS_SETUP,
    )

    # Commands a persistent worker pool to read every source at once
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            crawler_runtime.submit(executor, 
                test_single_source,
                entry,
                start,
                end,
                args.max_links_per_source,
                adapter_configs,
                site_credentials,
                source_search_terms,
                selected_media_targets,
                args.country,
                recall_mode,
                **({"listing_only": True} if listing_only else {}),
            ): entry
            for entry in sources
        }
        for future in crawler_runtime.completed(futures):
            entry = futures[future]
            try:
                result, articles = future.result()
            except crawler_runtime.CrawlCancelled:
                raise
            except Exception as exc:
                result = SourceResult(platform=entry.platform, side=entry.side, source_url=entry.source_url,
                    fetch_url=entry.source_url, source_site=source_site(entry.source_url), final_url=None,
                    status='timeout' if isinstance(exc, crawler_runtime.CrawlDeadline) else 'error',
                    http_status=None, recent_article_count=0, note='source failed: '+type(exc).__name__)
                articles = []
            results.append(result)
            all_articles.extend(articles)
            completed_sites += 1
            remaining_sites = max(0, total_sites - completed_sites)
            crawl_progress_percent = interpolate_progress(
                NEWS_PROGRESS_CRAWL_START,
                NEWS_PROGRESS_CRAWL_END,
                completed_sites,
                total_sites,
            )
            emit_progress(
                progress_callback,
                stage="crawl_site",
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=min(args.workers, remaining_sites),
                current_site=f"并发抓取中（当前活跃 {min(args.workers, remaining_sites)} 个网站）" if remaining_sites else "抓取阶段即将完成",
                last_completed_site=entry.source_url,
                message=f"已完成 {completed_sites}/{total_sites} 个网站，最近完成：{entry.source_url}",
                progress_percent=crawl_progress_percent,
            )

    emit_progress(
        progress_callback,
        stage="crawl_site",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site="整理抓取结果",
        last_completed_site="",
        message="网站抓取完成，正在整理抓取结果",
        progress_percent=NEWS_PROGRESS_POST_CRAWL,
    )

    related_news_search_enabled = bool(getattr(args, "search_related_news", False))
    report_ranking_search_enabled = bool(getattr(args, "search_report_ranking", False))
    if recall_mode == "global":
        related_news_search_enabled = True
    if listing_only:
        related_news_search_enabled = report_ranking_search_enabled = False
    supplemental_search_enabled = not listing_only and (related_news_search_enabled or report_ranking_search_enabled or bool(getattr(args, "promo_search", False)))
    related_news_search_keywords = normalize_related_news_search_keywords_text(
        clean_text(getattr(args, "related_news_search_keywords", "")) or clean_text(getattr(args, "promo_search_keywords", "")),
        args.country,
        recall_mode,
    )
    report_search_keywords = normalize_report_search_keywords_text(getattr(args, "report_search_keywords", ""), args.country)
    promo_search_stats = {
        "task_count": 0,
        "article_count": 0,
        "related_news_task_count": 0,
        "topic_recall_task_count": 0,
        "report_task_count": 0,
        "related_news_article_count": 0,
        "topic_recall_article_count": 0,
        "report_article_count": 0,
    }
    if supplemental_search_enabled:
        emit_progress(
            progress_callback,
            stage="promo_search",
            total_sites=total_sites,
            completed_sites=completed_sites,
            active_sites=0,
            current_site="准备进行补充检索",
            last_completed_site="",
            message="来源网站抓取完成，开始执行相关新闻与数据/报告补充检索",
            progress_percent=NEWS_PROGRESS_POST_CRAWL,
        )
        promo_articles, promo_search_stats = collect_search_engine_promo_articles(
            args.platforms,
            engine_mode=args.promo_search_engine,
            keyword_blocks_text=related_news_search_keywords,
            survey_indicators=survey_indicators,
            related_news_enabled=related_news_search_enabled,
            related_news_keywords_text=related_news_search_keywords,
            report_ranking_enabled=report_ranking_search_enabled,
            report_keywords_text=report_search_keywords,
            country_code=args.country,
            recall_mode=recall_mode,
            start=start,
            end=end,
            progress_callback=progress_callback,
            total_sites=total_sites,
            completed_sites=completed_sites,
            site_domains=paywall_site_domains or None,
            anomaly_blocks=parse_anomaly_search_blocks(getattr(args, "anomaly_search_blocks", "")),
        )
        all_articles.extend(promo_articles)

    paywall_filter_stats: dict[str, Any] = {}
    if paywall_exclusive:
        # 来源网站和补充检索都要过这一步，非名单媒体的文章不进入后续流程。
        all_articles, paywall_filter_stats = filter_paywall_exclusive_articles(all_articles, args.country)
        print(
            f"[抓取模式] 付费墙专读过滤：保留 {paywall_filter_stats['kept_count']} 篇，"
            f"剔除 {paywall_filter_stats['removed_count']} 篇（{paywall_filter_stats['removed_reasons']}）"
        )

    results.sort(key=lambda row: (row.platform, row.side, row.source_url))
    all_articles.sort(key=lambda row: (row["platform"], row["source_site"], row["published_at"]), reverse=True)
    raw_article_count = len(all_articles)
    articles_before_initial_dedupe = deepcopy(all_articles)
    initial_dedupe_stats: dict[str, Any] = {}
    all_articles = dedupe_utils.dedupe_articles(all_articles, stats=initial_dedupe_stats)
    deduped_article_count = len(all_articles)
    articles_after_initial_dedupe = deepcopy(all_articles)
    duplicate_article_count = max(0, raw_article_count - deduped_article_count)
    all_articles = [a for a in all_articles if in_research_scope(a, selected_platform_labels, args.country)]
    outside_scope_count = deduped_article_count - len(all_articles)
    survey_filter_mode = clean_text(args.survey_filter_mode).lower() or DEFAULT_SURVEY_FILTER_MODE
    survey_filter_labels = {
        "ai": "AI 理解筛选",
        "ai_keyword": "AI 理解 + 关键词筛选",
        "keyword": "关键词筛选",
    }
    survey_filter_label = survey_filter_labels.get(survey_filter_mode, survey_filter_labels[DEFAULT_SURVEY_FILTER_MODE])
    survey_filter_uses_ai = survey_filter_mode in {"ai", "ai_keyword"}

    if not survey_filter_uses_ai:
        pre_filter_trans_start = NEWS_PROGRESS_PROMO_END if supplemental_search_enabled else NEWS_PROGRESS_TRANSLATION_START
        emit_progress(
            progress_callback,
            stage="translation",
            total_sites=total_sites,
            completed_sites=completed_sites,
            active_sites=0,
            current_site="翻译与整理文章内容",
            last_completed_site="",
            message="网站抓取完成，正在翻译与整理文章内容",
            progress_percent=pre_filter_trans_start,
        )

        def translation_progress(payload: dict[str, Any]) -> None:
            completed = int(payload.get('completed') or 0)
            total = int(payload.get('total') or 0)
            retry_count = int(payload.get('retry_count') or 0)
            last_text = clean_text(payload.get('last_text') or '')
            if total <= 0:
                return
            progress_cap = NEWS_PROGRESS_TRANSLATION_KEYWORD_CAP
            progress_percent = min(
                progress_cap,
                interpolate_progress(pre_filter_trans_start, progress_cap, completed, total),
            )
            emit_progress(
                progress_callback,
                stage="translation",
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=0,
                current_site=f"翻译与整理文章内容（已完成 {completed}/{total} 段文本）",
                last_completed_site=last_text[:120],
                message=(
                    f"正在翻译与整理文章内容，已完成 {completed}/{total} 段文本"
                    + (f"；重试 {retry_count} 段" if retry_count else "")
                ),
                progress_percent=progress_percent,
            )

        all_articles = add_translation_fields(all_articles, translator, progress_callback=translation_progress)
    articles_before_filter = deepcopy(all_articles)

    emit_progress(
        progress_callback,
        stage="survey_filter",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site=f"按指标进行{survey_filter_label}",
        last_completed_site="",
        message=f"正在按表格指标进行{survey_filter_label}，判断哪些新闻会影响问卷回答",
        progress_percent=NEWS_PROGRESS_FILTER_AI_START if survey_filter_uses_ai else NEWS_PROGRESS_FILTER_KEYWORD_START,
    )

    fast_aux_model = resolve_fast_aux_model(survey_api_url, survey_api_model)
    fast_aux_url = canonical_chat_completions_url(survey_api_url, fast_aux_model) if survey_api_url else survey_api_url
    excel_flagship_model = resolve_flagship_excel_model(survey_api_url, survey_api_model)
    excel_flagship_url = canonical_chat_completions_url(survey_api_url, excel_flagship_model) if survey_api_url else survey_api_url
    _FALLBACK_API_MODEL_CONTEXT.set(survey_api_model or "")

    all_articles, survey_dimension_counts, original_article_count, survey_filter_stats = apply_survey_indicator_filter(
        all_articles,
        survey_indicators,
        mode=survey_filter_mode,
        api_url=fast_aux_url,
        api_key=survey_api_key,
        api_model=fast_aux_model,
        system_prompt=survey_system_prompt,
        ai_workers=max(int(args.survey_ai_workers or 0), 10),
        ai_batch_size=args.survey_ai_batch_size,
        country_code=args.country,
        recall_mode=recall_mode,
        progress_callback=progress_callback,
        total_sites=total_sites,
        completed_sites=completed_sites,
    )
    survey_filter_stats["low_volume_fill_added_count"] = 0
    all_articles, low_volume_fill_stats = apply_low_volume_fill(
        articles_after_initial_dedupe,
        all_articles,
        survey_indicators,
        country_code=args.country,
        recall_mode=recall_mode,
    )
    survey_filter_stats["low_volume_fill_added_count"] = int(low_volume_fill_stats.get("added_count", 0) or 0)
    survey_filter_stats["low_volume_fill_stats"] = low_volume_fill_stats
    survey_rows_before_final_dedupe = deepcopy(all_articles)

    emit_progress(
        progress_callback,
        stage="ai_dedupe",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site="准备进行 AI 去重",
        last_completed_site="",
        message="指标筛选完成，正在准备进行最后一步 AI 去重",
        progress_percent=NEWS_PROGRESS_DEDUPE_PREP,
    )

    with TOKEN_USAGE_LOCK:
        current_token_usage_totals()

    all_articles, ai_dedupe_stats = dedupe_utils.apply_final_ai_dedupe(
        all_articles,
        api_url=fast_aux_url,
        api_key=survey_api_key,
        api_model=fast_aux_model,
        call_filter_api=call_survey_filter_api,
        ai_workers=min(max(1, int(args.survey_ai_workers or 0), 10), 10),
        progress_callback=progress_callback,
        progress_emitter=emit_progress,
        total_sites=total_sites,
        completed_sites=completed_sites,
        progress_start=NEWS_PROGRESS_DEDUPE_PREP,
        progress_cap=NEWS_PROGRESS_DEDUPE_CAP,
    )

    translation_title_stats = {
        "failed_count": 0,
        "ai_fallback_count": 0,
        "ai_fallback_error_count": 0,
    }
    if survey_filter_uses_ai:
        emit_progress(
            progress_callback,
            stage="translation_summary",
            total_sites=total_sites,
            completed_sites=completed_sites,
            active_sites=0,
            current_site="翻译筛选后的新闻",
            last_completed_site="",
            message="AI 筛选完成，正在翻译最终保留的新闻",
            progress_percent=NEWS_PROGRESS_DEDUPE_CAP,
        )

        def final_translation_progress(payload: dict[str, Any]) -> None:
            completed = int(payload.get('completed') or 0)
            total = int(payload.get('total') or 0)
            retry_count = int(payload.get('retry_count') or 0)
            last_text = clean_text(payload.get('last_text') or '')
            if total <= 0:
                return
            progress_percent = min(
                NEWS_PROGRESS_OUTPUT_PREP,
                interpolate_progress(NEWS_PROGRESS_DEDUPE_CAP, NEWS_PROGRESS_OUTPUT_PREP, completed, total),
            )
            emit_progress(
                progress_callback,
                stage="translation_summary",
                total_sites=total_sites,
                completed_sites=completed_sites,
                active_sites=0,
                current_site=f"翻译筛选后的新闻（已完成 {completed}/{total} 段文本）",
                last_completed_site=last_text[:120],
                message=(
                    f"正在翻译最终保留的新闻，已完成 {completed}/{total} 段文本"
                    + (f"；重试 {retry_count} 段" if retry_count else "")
                ),
                progress_percent=progress_percent,
            )

        all_articles = apply_ai_batch_translation_fields(
            all_articles,
            translator,
            api_url=fast_aux_url,
            api_key=survey_api_key,
            api_model=fast_aux_model,
            fallback_model=survey_api_model,
            progress_callback=final_translation_progress,
            extra_text_fields=['survey_indicator_examples', 'survey_ai_reason_translated'],
            ai_workers=max(int(args.survey_ai_workers or 0), 10),
        )
        all_articles, translation_title_stats = apply_ai_title_translation_fallback(
            all_articles,
            api_url=fast_aux_url,
            api_key=survey_api_key,
            api_model=fast_aux_model,
            target_language=translator.target_language,
            ai_workers=max(int(args.survey_ai_workers or 0), 10),
        )
    else:
        translation_title_stats["failed_count"] = count_failed_title_translations(all_articles, translator.target_language)

    all_articles = [apply_industry_trend_fields(article) for article in all_articles]

    if survey_api_url and survey_api_key and survey_api_model and all_articles:
        emit_progress(
            progress_callback,
            stage="briefing_sentiment",
            total_sites=total_sites,
            completed_sites=completed_sites,
            active_sites=0,
            current_site=f"分析新闻情绪倾向（共 {len(all_articles)} 条）",
            last_completed_site="",
            message=f"正在并发分析最终保留新闻的正负向情绪倾向（共 {len(all_articles)} 条）",
            progress_percent=NEWS_PROGRESS_OUTPUT_PREP - 0.5,
        )

    all_articles, briefing_sentiment_stats = add_briefing_sentiment_fields(
        all_articles,
        api_url=excel_flagship_url,
        api_key=survey_api_key,
        api_model=excel_flagship_model,
        country_code=args.country,
        batch_size=args.survey_ai_batch_size,
        ai_workers=args.survey_ai_workers,
    )
    all_articles = enrich_article_value_fields(all_articles)

    emit_progress(
        progress_callback,
        stage="finalize_output",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site="准备输出目录与汇总信息",
        last_completed_site="",
        message="AI 去重完成，正在准备输出目录与汇总信息",
        progress_percent=NEWS_PROGRESS_OUTPUT_PREP,
    )

    side_label = build_side_label(args.sides)
    run_started_at = datetime.now()
    timestamp = run_started_at.strftime("%Y%m%d_%H%M%S")
    output_dir_name = build_run_output_dir_name(
        str(country_config["output_slug"]),
        side_label,
        timestamp,
        start.date(),
        end.date(),
    )
    identity = account_scope.identity()
    if identity.get("task_id"):
        output_dir_name += "_" + identity["task_id"][:12]
    output_dir = Path(args.output_dir) / output_dir_name
    output_dir.mkdir(parents=True, exist_ok=True)

    before_file_translation_status = "raw_untranslated" if survey_filter_uses_ai else "translated"
    before_file_translation_note = (
        "AI mode filters first, so before.csv/before.json keep the pre-filter raw article pool."
        if survey_filter_uses_ai
        else "Keyword mode translates before filtering, so before.csv/before.json contain translated pre-filter articles."
    )
    brand_stage_funnel_summary = build_brand_stage_funnel_summary(
        selected_platform_labels,
        start=start,
        end=end,
        country_code=args.country,
        raw_rows=articles_before_initial_dedupe,
        initial_deduped_rows=articles_after_initial_dedupe,
        survey_rows=survey_rows_before_final_dedupe,
        final_rows=all_articles,
    )
    brand_stage_total_summary = build_brand_stage_total_summary(
        selected_platform_labels,
        brand_stage_funnel_summary,
    )
    industry_trend_rows = [row for row in all_articles if normalize_industry_trend_flag(row.get("industry_trend_flag"))]
    industry_trend_category_counts = Counter(
        normalize_industry_trend_category(row.get("industry_trend_category"))
        for row in industry_trend_rows
        if clean_text(row.get("industry_trend_category"))
    )
    industry_trend_impact_counts = Counter(
        normalize_industry_trend_impact(row.get("industry_trend_impact"))
        for row in industry_trend_rows
    )
    broad_entry_platform_summary = build_broad_entry_platform_summary(
        promo_search_stats,
        source_rows=articles_before_filter,
        survey_rows=survey_rows_before_final_dedupe,
        final_rows=all_articles,
        survey_filter_stats=survey_filter_stats,
    )
    platform_alias_summary = platform_alias_effective_summary(selected_platform_labels, args.country)
    low_volume_platform_diagnostics = build_low_volume_platform_diagnostics(
        brand_stage_total_summary,
        promo_search_stats,
        broad_entry_platform_summary,
        platforms=[
            platform
            for platform in selected_platform_labels
            if platform_alias_concept(platform) in {"tiktok_shop", "instagram_shopping"}
        ],
    )
    strategic_scores = numeric_field_values(all_articles, "strategic_value_score")
    priority_scores = numeric_field_values(all_articles, "final_priority_score")
    strategic_value_distribution = {
        "high_80_100": sum(1 for score in strategic_scores if score >= 80),
        "medium_50_79": sum(1 for score in strategic_scores if 50 <= score < 80),
        "low_0_49": sum(1 for score in strategic_scores if score < 50),
        "average": round(sum(strategic_scores) / len(strategic_scores), 2) if strategic_scores else 0,
    }
    final_priority_distribution = {
        "high_80_100": sum(1 for score in priority_scores if score >= 80),
        "medium_50_79": sum(1 for score in priority_scores if 50 <= score < 80),
        "low_0_49": sum(1 for score in priority_scores if score < 50),
        "average": round(sum(priority_scores) / len(priority_scores), 2) if priority_scores else 0,
    }

    metadata = {
        "country_code": args.country,
        "country_label": country_config["label"],
        "country_market_label": country_config["market_label"],
        "generated_at": run_started_at.isoformat(),
        "side_label": side_label,
        "translation_target": translator.target_language,
        "translation_timing": "after_ai_filter" if survey_filter_uses_ai else "before_filter",
        "before_file_semantics": "pre_filter_article_pool",
        "before_file_translation_status": before_file_translation_status,
        "before_file_translation_note": before_file_translation_note,
        "after_file_semantics": "post_filter_final_articles",
        "after_file_translation_status": "translated",
        "range_start": start.isoformat(),
        "range_end": end.isoformat(),
        "selected_sides": args.sides,
        "selected_platforms": selected_platform_labels,
        "platform_alias_effective_summary": platform_alias_summary,
        "media_search_terms": selected_search_terms,
        "source_search_terms": source_search_terms,
        "source_search_mode": source_search_mode,
        "paywall_mode_requested": requested_paywall_mode,
        "paywall_mode": paywall_mode,
        "paywall_filter_stats": paywall_filter_stats,
        "source_short_window_days": SOURCE_SHORT_WINDOW_DAYS,
        "source_elapsed_seconds_total": round(sum(float(result.elapsed_seconds or 0) for result in results), 2),
        "source_zero_yield_reason_counts": Counter(result.zero_yield_reason for result in results if result.zero_yield_reason),
        "source_recommendation_counts": Counter(result.source_recommendation for result in results if result.source_recommendation),
        "recall_mode": recall_mode,
        "brand_stage_funnel_summary": brand_stage_funnel_summary,
        "brand_stage_total_summary": brand_stage_total_summary,
        "promo_search_enabled": supplemental_search_enabled,
        "related_news_search_enabled": related_news_search_enabled,
        "report_ranking_search_enabled": report_ranking_search_enabled,
        "promo_search_engine": args.promo_search_engine,
        "related_news_search_keywords": related_news_search_keywords,
        "related_news_keyword_auto_split_count": keyword_auto_split_count(related_news_search_keywords),
        "related_news_search_keyword_block_count": len(normalize_related_news_search_keyword_blocks(related_news_search_keywords, args.country, recall_mode)),
        "report_search_keywords": report_search_keywords,
        "report_search_keyword_block_count": len(normalize_report_search_keyword_blocks(report_search_keywords, args.country)),
        "promo_search_task_count": int(promo_search_stats.get("task_count", 0) or 0),
        "promo_search_article_count": int(promo_search_stats.get("article_count", 0) or 0),
        "related_news_search_task_count": int(promo_search_stats.get("related_news_task_count", 0) or 0),
        "topic_recall_search_task_count": int(promo_search_stats.get("topic_recall_task_count", 0) or 0),
        "report_ranking_search_task_count": int(promo_search_stats.get("report_task_count", 0) or 0),
        "related_news_search_article_count": int(promo_search_stats.get("related_news_article_count", 0) or 0),
        "topic_recall_search_article_count": int(promo_search_stats.get("topic_recall_article_count", 0) or 0),
        "report_ranking_search_article_count": int(promo_search_stats.get("report_article_count", 0) or 0),
        "promo_search_platform_engine_summary": promo_search_stats.get("platform_engine_summary") or {},
        "promo_search_platform_query_summary": promo_search_stats.get("platform_query_summary") or {},
        "promo_search_broad_entry_platform_summary": broad_entry_platform_summary,
        "low_volume_platform_broad_query_summary": broad_entry_platform_summary,
        "low_volume_platform_diagnostics": low_volume_platform_diagnostics,
        "promo_search_task_diagnostics": promo_search_stats.get("task_diagnostics") or [],
        "promo_search_prefetch_summary": promo_search_stats.get("prefetch_summary") or {},
        "promo_search_google_resolve_stats": promo_search_stats.get("google_resolve_stats") or {},
        "extra_source_count": len(load_extra_sources(args.extra_sources)),
        "include_xlsx_sources": not listing_only and bool(country_config.get("include_xlsx_sources")),
        "only_extra_sources": listing_only,
        "outside_scope_count": outside_scope_count,
        "adapter_config_count": len(adapter_configs),
        "site_credential_count": len(site_credentials),
        "source_count": len(sources),
        "source_status_counts": Counter(result.status for result in results),
        "error_reason_counts": summarize_error_reasons(results),
        "survey_indicator_filter_enabled": bool(survey_indicators),
        "survey_indicator_count": len(survey_indicators),
        "survey_filter_mode": survey_filter_mode,
        "survey_filter_label": survey_filter_label,
        "survey_filter_api_configured": bool(survey_api_url and survey_api_key and survey_api_model),
        "survey_filter_api_url": survey_api_url,
        "survey_filter_api_model": survey_api_model,
        "survey_filter_system_prompt": survey_system_prompt,
        "survey_filter_ai_workers": args.survey_ai_workers,
        "survey_filter_ai_batch_size": args.survey_ai_batch_size,
        "survey_filter_ai_request_count": int(survey_filter_stats.get("ai_request_count", 0) or 0),
        "survey_filter_hard_excluded_count": int(survey_filter_stats.get("hard_filtered_count", 0) or 0),
        "survey_filter_ai_evaluated_count": int(survey_filter_stats.get("ai_evaluated_count", 0) or 0),
        "survey_filter_api_error_count": int(survey_filter_stats.get("api_error_count", 0) or 0),
        "survey_filter_keyword_fallback_count": int(survey_filter_stats.get("keyword_fallback_count", 0) or 0),
        "survey_filter_keyword_supplement_count": int(survey_filter_stats.get("keyword_supplement_count", 0) or 0),
        "survey_filter_ai_bridge_count": int(survey_filter_stats.get("ai_bridge_count", 0) or 0),
        "survey_filter_ai_excluded_reason_counts": survey_filter_stats.get("ai_excluded_reason_counts") or {},
        "survey_filter_ai_decision_counts": survey_filter_stats.get("ai_decision_counts") or {},
        "mapping_match_type_counts": survey_filter_stats.get("mapping_match_type_counts") or {},
        "mapping_match_level_counts": survey_filter_stats.get("mapping_match_type_counts") or {},
        "news_tier_counts": count_field_values(all_articles, "news_tier"),
        "event_type_counts": count_field_values(all_articles, "event_type"),
        "impact_scope_counts": count_field_values(all_articles, "impact_scope"),
        "strategic_value_distribution": strategic_value_distribution,
        "final_priority_distribution": final_priority_distribution,
        "critical_event_count": sum(1 for row in all_articles if normalize_industry_trend_flag(row.get("critical_event_flag"))),
        "ai_keep_count": int((survey_filter_stats.get("ai_decision_counts") or {}).get("KEEP", 0) or 0),
        "ai_maybe_count": int((survey_filter_stats.get("ai_decision_counts") or {}).get("MAYBE", 0) or 0),
        "ai_reject_count": int((survey_filter_stats.get("ai_decision_counts") or {}).get("REJECT", 0) or 0),
        "survey_filter_low_volume_fill_count": int(survey_filter_stats.get("low_volume_fill_added_count", 0) or 0),
        "survey_filter_low_volume_fill_stats": survey_filter_stats.get("low_volume_fill_stats") or {},
        "ai_dedupe_enabled": bool(ai_dedupe_stats.get("enabled")),
        "ai_dedupe_configured": bool(ai_dedupe_stats.get("configured")),
        "ai_dedupe_candidate_group_count": int(ai_dedupe_stats.get("candidate_group_count", 0) or 0),
        "ai_dedupe_request_count": int(ai_dedupe_stats.get("request_count", 0) or 0),
        "ai_dedupe_removed_count": int(ai_dedupe_stats.get("removed_count", 0) or 0),
        "ai_dedupe_api_error_count": int(ai_dedupe_stats.get("api_error_count", 0) or 0),
        "ai_dedupe_date_window_days": int(ai_dedupe_stats.get("date_window_days", 0) or 0),
        "translation_title_failed_count": int(translation_title_stats.get("failed_count", 0) or 0),
        "translation_title_ai_fallback_count": int(translation_title_stats.get("ai_fallback_count", 0) or 0),
        "translation_title_ai_fallback_error_count": int(translation_title_stats.get("ai_fallback_error_count", 0) or 0),
        "briefing_sentiment_enabled": bool(briefing_sentiment_stats.get("enabled")),
        "briefing_sentiment_configured": bool(briefing_sentiment_stats.get("configured")),
        "briefing_sentiment_request_count": int(briefing_sentiment_stats.get("request_count", 0) or 0),
        "briefing_sentiment_evaluated_count": int(briefing_sentiment_stats.get("evaluated_count", 0) or 0),
        "briefing_sentiment_error_count": int(briefing_sentiment_stats.get("api_error_count", 0) or 0),
        "briefing_sentiment_defaulted_count": int(briefing_sentiment_stats.get("defaulted_count", 0) or 0),
        "industry_trend_enabled": True,
        "industry_trend_article_count": len(industry_trend_rows),
        "industry_trend_category_counts": dict(industry_trend_category_counts),
        "industry_trend_impact_counts": dict(industry_trend_impact_counts),
        "survey_related_article_count_before_filter": original_article_count,
        "survey_related_article_count_after_filter": len(all_articles),
        "survey_dimension_article_counts": dict(survey_dimension_counts),
        "article_count_before_dedupe": raw_article_count,
        "duplicate_article_count_removed": duplicate_article_count,
        "initial_dedupe_removed_count": int(initial_dedupe_stats.get("removed_count", duplicate_article_count) or 0),
        "initial_dedupe_removed_by_reason": dict(initial_dedupe_stats.get("removed_by_reason") or {}),
        "initial_dedupe_missing_url_count": int(initial_dedupe_stats.get("missing_url_count", 0) or 0),
        "initial_dedupe_group_count": int(initial_dedupe_stats.get("group_count", 0) or 0),
        "initial_dedupe_removed_samples_json": "initial_dedupe_removed_samples.json" if initial_dedupe_stats.get("removed_samples") else "",
        "article_count": len(all_articles),
        "metadata_json": "metadata.json",
        "sources_json": "sources.json",
        "sources_csv": "sources.csv",
        "before_json": "before.json",
        "before_csv": "before.csv",
        "after_json": "after.json",
        "after_csv": "after.csv",
    }
    metadata["zero_yield_sites"] = zero_yield_sites(results)
    if not identity and os.getenv("MARKET_NEWS_CLI_OWNER","").strip():
        metadata["owner_key"]=os.environ["MARKET_NEWS_CLI_OWNER"].strip().lower()
    if identity.get("task_id"):
        metadata.update(owner_key=identity["owner_key"], task_id=identity["task_id"])
    if crawler_runtime.current() is not None:
        metadata["acquisition_audit"] = crawler_runtime.current().gate.log.summary()
        # 被目标地址校验拒绝的主机分布（VPN fake-IP 下未登记的出版方域名），用于补放行名单
        try:
            metadata["acquisition_audit"]["rejected_hosts"] = dict(crawler_runtime.current().gate.rejected_hosts.most_common(40))
        except Exception:
            pass
        metadata["acquisition_audit"].update(
            sources=len(results), source_statuses=dict(Counter(r.status for r in results)),
            source_reasons=dict(Counter(classify_zero_yield_reason(r) for r in results if not r.recent_article_count)),
            collected=raw_article_count, deduplicated=deduped_article_count, outside_scope=outside_scope_count,
            before_filter=len(articles_before_filter), selected=len(all_articles),
            model_errors=metadata["survey_filter_api_error_count"],
        )
        if memory.current():
            metadata["acquisition_audit"]["reuse"] = memory.current().summary()
        if identity.get('task_id'):
            identity["acquisition"] = metadata["acquisition_audit"]
    metadata["body_acquisition"] = {"candidates": content_acquisition_summary(articles_before_filter), "selected": content_acquisition_summary(all_articles)}

    emit_progress(
        progress_callback,
        stage="finalize_output",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site="写入 JSON 输出文件",
        last_completed_site="",
        message="正在写入 JSON 输出文件",
        progress_percent=NEWS_PROGRESS_JSON_WRITE,
    )
    if paywall_exclusive:
        # 质检审计只属于付费墙专读；标准全网不打 qc_tier 等标签，避免两种模式结果混在一起。
        paywall_qc = evaluate_paywall_qc_metrics(all_articles, args.country)
        metadata["paywall_qc"] = paywall_qc
        print("\n" + "=" * 60)
        print(paywall_qc["audit_summary"])
        print("=" * 60 + "\n")
    output_writer.write_json(output_dir / "metadata.json", metadata)
    output_writer.write_json(output_dir / "sources.json", [asdict(result) for result in results])
    removed_samples = initial_dedupe_stats.get("removed_samples") or []
    if removed_samples:
        output_writer.write_json(output_dir / "initial_dedupe_removed_samples.json", removed_samples)
    output_writer.write_json(output_dir / "before.json", articles_before_filter)
 # Bundles the full article corpus into after.json
    output_writer.write_json(output_dir / "after.json", all_articles)

    emit_progress(
        progress_callback,
        stage="finalize_output",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site="写入 CSV 输出文件",
        last_completed_site="",
        message="正在写入 CSV 输出文件",
        progress_percent=NEWS_PROGRESS_CSV_WRITE,
    )
    output_writer.write_csv(output_dir / "sources.csv", [asdict(result) for result in results])
    output_writer.write_csv(output_dir / "before.csv", articles_before_filter)
    output_writer.write_csv(output_dir / "after.csv", all_articles)

    try:
        import briefing_table
        briefing_table.build_article_briefing_table(
            all_articles,
            country_code=args.country,
            api_settings={},
            use_ai=False,
            target_output_path=output_dir / "资讯表.xlsx",
        )
        metadata["briefing_xlsx"] = "资讯表.xlsx"
    except Exception as exc:
        metadata["briefing_xlsx_error"] = str(exc)

    if identity.get("task_id"):
        identity.update(output_path=str(output_dir.resolve()), article_count=len(all_articles),
                        article_source=str((output_dir/"after.csv").resolve()))
    sqlite_write_error = ""
    try:
        # Dumps run metadata and article content into a SQLite database
        db_store.save_run(output_dir, metadata, articles_before_filter, all_articles)
        if identity.get("task_id"):
            identity["article_source"]="db:"+output_dir.name+":after"
        metadata["sqlite_db_enabled"] = True
        metadata["sqlite_db_path"] = str(db_store.DEFAULT_DB_PATH)
        output_writer.write_json(output_dir / "metadata.json", metadata)
    except Exception as exc:
        sqlite_write_error = str(exc) or exc.__class__.__name__
        metadata["sqlite_db_enabled"] = False
        metadata["sqlite_write_error"] = sqlite_write_error
        try:
            output_writer.write_json(output_dir / "metadata.json", metadata)
        except Exception:
            pass

    emit_progress(
        progress_callback,
        stage="done",
        total_sites=total_sites,
        completed_sites=completed_sites,
        active_sites=0,
        current_site="",
        last_completed_site="",
        message="所有新闻抓取与输出写入已完成",
        progress_percent=NEWS_PROGRESS_MAIN_COMPLETE,
    )

    print(f"输出目录: {output_dir}")
    print(f"国家: {country_config['label']}")
    print(f"运行侧别: {side_label}")
    print(f"品牌范围: {', '.join(selected_platform_labels) if selected_platform_labels else '全部'}")
    print(f"召回模式: {recall_mode}")
    print(f"媒体侧搜索词: {', '.join(selected_search_terms) if selected_search_terms else '无'}")
    print(f"补充检索: {'开启' if supplemental_search_enabled else '关闭'}")
    print(f"相关新闻检索: {'开启' if related_news_search_enabled else '关闭'}")
    print(f"数据/报告检索: {'开启' if report_ranking_search_enabled else '关闭'}")
    if supplemental_search_enabled:
        print(f"全网补充搜索引擎: {args.promo_search_engine}")
        print(f"补充检索任务数: {int(promo_search_stats.get('task_count', 0) or 0)}")
        related_block_count = len(normalize_related_news_search_keyword_blocks(related_news_search_keywords, args.country, recall_mode))
        default_related_block_count = len(normalize_related_news_search_keyword_blocks('', args.country, recall_mode))
        related_auto_split_count = keyword_auto_split_count(related_news_search_keywords)
        print(f"相关新闻关键词块数: {related_block_count}")
        if related_auto_split_count:
            print(f"相关新闻关键词自动拆分数: {related_auto_split_count}")
        if related_block_count < max(1, default_related_block_count // 2):
            print("提示: 相关新闻关键词块偏少，可能导致筛选前新闻数量下降。")
        print(f"补充检索文章数: {int(promo_search_stats.get('article_count', 0) or 0)}")
        print(f"相关新闻任务数: {int(promo_search_stats.get('related_news_task_count', 0) or 0)}")
        print(f"主题召回任务数: {int(promo_search_stats.get('topic_recall_task_count', 0) or 0)}")
        print(f"数据/报告任务数: {int(promo_search_stats.get('report_task_count', 0) or 0)}")
        print(f"相关新闻文章数: {int(promo_search_stats.get('related_news_article_count', 0) or 0)}")
        print(f"主题召回文章数: {int(promo_search_stats.get('topic_recall_article_count', 0) or 0)}")
        print(f"数据/报告文章数: {int(promo_search_stats.get('report_article_count', 0) or 0)}")
    print(f"来源总数: {len(sources)}")
    print(f"抓取文章原始数: {raw_article_count}")
    print(f"去重移除重复新闻数: {duplicate_article_count}")
    print(f"指标筛选前新闻数: {len(articles_before_filter)}")
    print(f"去重后且指标筛选后新闻数: {len(all_articles)}")
    if before_file_translation_status == "raw_untranslated":
        print("指标筛选前文件: before.csv / before.json（原文未翻译；AI 模式先筛选后翻译）")
    else:
        print("指标筛选前文件: before.csv / before.json（已翻译）")
    print("指标筛选后文件: after.csv / after.json")
    if sqlite_write_error:
        print(f"SQLite 写入异常: {sqlite_write_error}")
    print(f"指标筛选方式: {survey_filter_label}")
    if survey_filter_uses_ai:
        print(f"AI 模型: {survey_api_model or '未填写'}")
        print(f"AI 批量大小: {int(survey_filter_stats.get('ai_batch_size', args.survey_ai_batch_size) or args.survey_ai_batch_size)}")
        print(f"AI 请求批次数: {int(survey_filter_stats.get('ai_request_count', 0) or 0)}")
        print(f"AI 预先硬过滤数: {int(survey_filter_stats.get('hard_filtered_count', 0) or 0)}")
        print(f"AI 判定新闻数: {int(survey_filter_stats.get('ai_evaluated_count', 0) or 0)}")
        print(f"AI 异常批次数: {int(survey_filter_stats.get('api_error_count', 0) or 0)}")
        print(f"关键词回退保留数: {int(survey_filter_stats.get('keyword_fallback_count', 0) or 0)}")
        if survey_filter_mode == "ai_keyword":
            print(f"关键词补充保留数: {int(survey_filter_stats.get('keyword_supplement_count', 0) or 0)}")
        print(f"AI 桥接保留数: {int(survey_filter_stats.get('ai_bridge_count', 0) or 0)}")
        ai_excluded_reason_counts = survey_filter_stats.get('ai_excluded_reason_counts') or {}
        if ai_excluded_reason_counts:
            print("AI 筛选排除原因分布:")
            for reason, count in Counter(ai_excluded_reason_counts).most_common():
                print(f"  {reason}: {count}")
    print(f"最终 AI 去重: {'开启' if ai_dedupe_stats.get('enabled') else '关闭'}")
    if ai_dedupe_stats.get('configured'):
        print(f"最终 AI 去重候选组数: {int(ai_dedupe_stats.get('candidate_group_count', 0) or 0)}")
        print(f"最终 AI 去重请求数: {int(ai_dedupe_stats.get('request_count', 0) or 0)}")
        print(f"最终 AI 去重移除数: {int(ai_dedupe_stats.get('removed_count', 0) or 0)}")
        print(f"最终 AI 去重异常组数: {int(ai_dedupe_stats.get('api_error_count', 0) or 0)}")
    print(f"指标筛选前新闻数: {original_article_count}")
    print(f"指标筛选后新闻数: {len(all_articles)}")
    if brand_stage_total_summary:
        print("品牌阶段汇总概览:")
        for row in brand_stage_total_summary:
            print(
                f"  {row['brand']}: "
                f"入池候选 {row['raw_count']}，初步去重后 {row['initial_dedupe_count']}，"
                f"AI 筛选后 {row['survey_filter_count']}，最终保留 {row['final_count']}；"
                f"{row['diagnosis']}"
            )
    alias_warnings = {
        platform: row.get("warnings") or []
        for platform, row in platform_alias_summary.items()
        if isinstance(row, dict) and row.get("warnings")
    }
    if alias_warnings:
        print("品牌别名诊断:")
        for platform, warnings in alias_warnings.items():
            print(f"  {platform}: {'；'.join(str(item) for item in warnings)}")
    if low_volume_platform_diagnostics:
        print("TTS/IG 入池与筛选诊断:")
        for platform, row in low_volume_platform_diagnostics.items():
            top_skipped = row.get("top_skipped_reason_count") or {}
            skipped_label = "，".join(f"{reason} {count}" for reason, count in Counter(top_skipped).most_common(3)) or "无"
            print(
                f"  {platform}: 搜索 feed {row.get('search_feed_count', 0)}，"
                f"入池候选 {row.get('raw_count', 0)}，"
                f"AI 筛选后 {row.get('survey_filter_count', 0)}，"
                f"最终 {row.get('final_count', 0)}；"
                f"主要入池拦截：{skipped_label}"
            )
    if broad_entry_platform_summary:
        print("低量平台宽入池概览:")
        for platform, row in broad_entry_platform_summary.items():
            print(
                f"  {platform}: "
                f"本地候选 {row.get('target_market_kept_count', 0)}/{row.get('target_market_feed_count', 0)}，"
                f"欧洲/全球相关候选 {row.get('broad_kept_count', 0)}/{row.get('broad_feed_count', 0)}，"
                f"短宽查询 {row.get('broad_short_kept_count', 0)}/{row.get('broad_short_feed_count', 0)}，"
                f"宽入池 {row.get('broad_entry_before_filter_count', row.get('broad_entry_count', 0))}，"
                f"AI 保留 {row.get('broad_entry_ai_kept_count', 0)}，"
                f"最终 {row.get('broad_entry_final_count', 0)}"
            )
    if survey_dimension_counts:
        print('指标命中分布:')
        for dimension, count in survey_dimension_counts.most_common():
            print(f"  {dimension}: {count}")
    if industry_trend_rows:
        print("行业趋势新闻数:", len(industry_trend_rows))
        for category, count in industry_trend_category_counts.most_common():
            print(f"  {category}: {count}")
    for status, count in Counter(result.status for result in results).most_common():
        print(f"{status}: {count}")
    error_reason_counts = summarize_error_reasons(results)
    if error_reason_counts:
        print("error细分原因:")
        for reason, count in error_reason_counts.most_common():
            print(f"  {reason}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
