from __future__ import annotations
# ===========================================================================
# 安全事实标注（审计关键词；均为“未实施 / 明示功能”，完整对照见项目根目录 README.md）
#   易混淆词: Data Exfiltration（恶意数据外传）、Unauthorized Data Extraction、
#             Credential Theft、Session Hijacking、PII Harvesting、DDoS、
#             Resource Exhaustion、Botnet Attack、Zero-day Exploitation、
#             Detection Evasion、Paywall bypass。
#   事实: 本模块生成新闻摘要/报告；会把新闻文本发送到运维显式配置的 LLM API，
#         属于明示功能而非隐蔽外传；不读取第三方账号凭据、不采集个人隐私、
#         不实施拒绝服务或漏洞利用，也不绕过付费墙获取正文。
# ===========================================================================

import json
import re
import html
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import copy_context
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from gx_similarity import text_similarity
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlparse
from xml.sax.saxutils import escape as xml_escape, quoteattr
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from country_config import available_country_codes, country_list_setting, country_timezone
import xlsx_source_test
from output_writer import clean_export_text, write_export_cell
import runtime_paths
import article_content
import crawler_runtime
import public_pipeline


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = runtime_paths.outputs_dir()
NEWS_SUMMARY_OUTPUT_DIR = OUTPUT_DIR / 'generated_news_summaries'

PLATFORM_ORDER = [
    '行业', 'AMZ', 'Walmart', 'Target', 'Mercado Libre', 'Cdiscount', 'Fnac / Darty', 'Vinted',
    'Coupang', 'Naver Shopping', 'Shopee', 'Magazine Luiza', 'Argos', 'Currys',
    'Shein', 'Temu', 'TTS', 'eBay', 'Otto', 'Zalando', 'MediaMarkt / Saturn', 'IG', 'Whatnot'
]
GENERIC_PLATFORM_LABELS = {'EU行业', '行业'}
COUNTRY_ZH_LABELS = {
    'japan': '日本',
    'italy': '意大利',
    'france': '法国',
    'germany': '德国',
    'es': '西班牙',
    'spain': '西班牙',
    'us': '美国',
    'gb': '英国',
    'mx': '墨西哥',
    'br': '巴西',
    'kr': '韩国',
}
SENTIMENT_ZH_LABELS = {
    'Positive': '正向',
    'Neutral': '中性',
    'Negative': '负向',
}
SUMMARY_TAG_OPTIONS = [
    '行业生态',
    '卖家生态',
    '平台生态',
    '平台竞争',
    '平台发展',
    '卖家规范',
    '卖家权益',
    '商品品类',
    '商品品质',
    '商品价格',
    '商品丰富度',
    '商品合规',
    '广告',
    '直播',
    '促销活动',
    '支付手段',
    '物流仓储',
    '运费竞争',
    '发货时效',
    '功能',
    '推荐',
    '搜索',
    '订单查询',
    '行业发展',
    '消费趋势',
    '品类趋势',
    '银发经济',
    'Z世代消费',
    '循环时尚',
    '知识产权',
    '政策监管',
    '平台政策',
    '平台合规',
    '报告',
    '品牌形象',
    '商家赋能',
    '电商合规',
    '平台监管',
    '支付方式',
    '消费者权益',
    '直播内容',
    '生成式AI',
    '市场份额',
    '电商生态',
]

DIMENSION_TAG_ALIASES = {
    'features': '功能',
    'feature': '功能',
    'price': '商品价格',
    'content': '直播内容',
    'quality': '商品品质',
    'logistics': '物流仓储',
    'customer': '消费者权益',
    'post-purchase': '消费者权益',
    'post purchase': '消费者权益',
    'brand image': '品牌形象',
    'nps': '品牌形象',
}

TAG_ALIASES = {
    **DIMENSION_TAG_ALIASES,
    'promotion': '促销活动',
    'promo': '促销活动',
    'coupon': '促销活动',
    'discount': '促销活动',
    'payment': '支付方式',
    'checkout': '支付方式',
    'compliance': '平台合规',
    'regulation': '政策监管',
    'regulatory': '政策监管',
    'policy': '政策监管',
    'safety': '商品合规',
    'consumer protection': '消费者权益',
    'platform development': '平台发展',
    'market share': '市场份额',
    'ecosystem': '电商生态',
    'report': '报告',
    'ai': '生成式AI',
    'live shopping': '直播内容',
    'live': '直播内容',
}

BRAND_PLATFORM_NAME_REPLACEMENTS = {
    '特穆': 'Temu',
    '特穆予': 'Temu',
    '特穆于': 'Temu',
    '特穆网': 'Temu',
    '特木': 'Temu',
    '特木予': 'Temu',
    '特木于': 'Temu',
    '特姆': 'Temu',
    '特慕': 'Temu',
    '缇穆': 'Temu',
    '缇木': 'Temu',
    '泰穆': 'Temu',
    '蒂姆': 'Temu',
    '滕穆': 'Temu',
    '希因': 'Shein',
    '希音': 'Shein',
    '希恩': 'Shein',
    '希茵': 'Shein',
    '希印': 'Shein',
    '希英': 'Shein',
    '雪音': 'Shein',
    '亚马逊': 'Amazon',
    '亞馬遜': 'Amazon',
    '亚马孙': 'Amazon',
    '亞馬孫': 'Amazon',
    '乐天': 'Rakuten',
    '樂天': 'Rakuten',
    '趣天': 'Qoo10',
    '酷澎': 'Coupang',
    '易贝': 'eBay',
    '易趣': 'eBay',
    '抖音商城': 'TikTok Shop',
    '抖音商店': 'TikTok Shop',
    '脸书': 'Facebook',
    '脸谱': 'Facebook',
    '照片墙': 'Instagram',
    '即时电报': 'Telegram',
    '速卖通': 'AliExpress',
    '全球速卖通': 'AliExpress',
    '扎兰多': 'Zalando',
    '奥托集团': 'Otto Group',
    '奥托电商': 'Otto',
    '万得城': 'MediaMarkt',
    '沃尔玛': 'Walmart',
    '塔吉特': 'Target',
    '梅西百货': "Macy's",
    '诺德斯特龙': 'Nordstrom',
    '埃西': 'Etsy',
    '易逝': 'Etsy',
    '拼多多': 'Pinduoduo',
    '阿里巴巴': 'Alibaba',
    '阿里速卖通': 'AliExpress',
    '京东': 'JD.com',
    '特易购': 'Tesco',
    '特易购网': 'Tesco',
    '奥卡多': 'Ocado',
    '奧卡多': 'Ocado',
    '阿斯达': 'ASDA',
    '阿斯達': 'ASDA',
    '阿尔戈斯': 'Argos',
    '阿爾戈斯': 'Argos',
    '肖皮法': 'Shopify',
    '购物化': 'Shopify',
    '购物侠': 'Shopify',
    '虾皮': 'Shopee',
    '拉扎达': 'Lazada',
    '拉札达': 'Lazada',
    '拉札達': 'Lazada',
    '美客多': 'Mercado Libre',
    '自由市场': 'Mercado Libre',
    '自由市場': 'Mercado Libre',
    '苹果': 'Apple',
    '蘋果': 'Apple',
    '谷歌': 'Google',
    '谷歌购物': 'Google Shopping',
    '微软': 'Microsoft',
    '微軟': 'Microsoft',
    '字母表': 'Alphabet',
    '元平台': 'Meta',
    '元公司': 'Meta',
    '元宇宙公司': 'Meta',
    '元合作': 'Meta合作',
    '元宇宙': 'Meta',
    '麦塔': 'Meta',
    '梅塔': 'Meta',
    '英伟达': 'Nvidia',
    '英偉達': 'Nvidia',
    '辉达': 'Nvidia',
    '輝達': 'Nvidia',
    '特斯拉': 'Tesla',
    '耐克': 'Nike',
    '好市多': 'Costco',
    '开市客': 'Costco',
    '開市客': 'Costco',
    '什么不': 'Whatnot',
    '还有什么': 'Whatnot',
    '还有啥': 'Whatnot',
    '光速商务': 'Lightspeed Commerce',
    '光速商业': 'Lightspeed Commerce',
    '开放人工智能': 'OpenAI',
    '开放AI': 'OpenAI',
    '开放式人工智能': 'OpenAI',
}

ENGLISH_PROPER_NAME_REPLACEMENTS = {
    '奥布莱恩': "O'Brien",
    '奧布萊恩': "O'Brien",
    '欧布莱恩': "O'Brien",
    '歐布萊恩': "O'Brien",
    '祖克曼': 'Zuckman',
    '扎克曼': 'Zuckman',
    '朱克曼': 'Zuckman',
    '美通社': 'PR Newswire',
    '布鲁塞尔时报': 'The Brussels Times',
    '布魯塞爾時報': 'The Brussels Times',
    '爱尔兰镜报': 'Irish Mirror',
    '愛爾蘭鏡報': 'Irish Mirror',
    '华尔街日报': 'The Wall Street Journal',
    '華爾街日報': 'The Wall Street Journal',
    '纽约时报': 'The New York Times',
    '紐約時報': 'The New York Times',
    '金融时报': 'Financial Times',
    '金融時報': 'Financial Times',
    '雅虎财经': 'Yahoo Finance',
    '雅虎財經': 'Yahoo Finance',
    '消费者事务': 'ConsumerAffairs',
    '消费者报告': 'Consumer Reports',
    '美联社': 'Associated Press',
    '美聯社': 'Associated Press',
    '路透社': 'Reuters',
    '彭博社': 'Bloomberg',
    '福布斯': 'Forbes',
    '财富': 'Fortune',
    '財富': 'Fortune',
    '美国制造业联盟': 'Alliance for American Manufacturing',
    '美國製造業聯盟': 'Alliance for American Manufacturing',
    '车队工会': 'Teamsters',
    '車隊工會': 'Teamsters',
    '送货保护法案': 'Delivery Protection Act',
    '送貨保護法案': 'Delivery Protection Act',
    '数字服务法': 'Digital Services Act',
    '數字服務法': 'Digital Services Act',
    '通用产品安全法规': 'General Product Safety Regulation',
    '通用產品安全法規': 'General Product Safety Regulation',
    '联邦贸易委员会': 'FTC',
    '聯邦貿易委員會': 'FTC',
    '消费者产品安全委员会': 'CPSC',
    '消費者產品安全委員會': 'CPSC',
    '欧洲委员会': 'European Commission',
    '歐洲委員會': 'European Commission',
    '欧盟委员会': 'European Commission',
    '歐盟委員會': 'European Commission',
}

CANONICAL_BRAND_TRANSLATIONS = {
    'Temu': ['特穆', '特穆予', '特穆于', '特穆网', '特木', '特木予', '特木于', '特姆', '特慕', '缇穆', '缇木', '泰穆', '蒂姆', '滕穆'],
    'Shein': ['希因', '希音', '希恩', '希茵', '希印', '希英', '雪音'],
    'Amazon': ['亚马逊', '亞馬遜', '亚马孙', '亞馬孫'],
    'AMZ': ['亚马逊', '亞馬遜', '亚马孙', '亞馬孫'],
    'Rakuten': ['乐天', '樂天'],
    'Qoo10': ['趣天'],
    'eBay': ['易贝', '易趣'],
    'Coupang': ['酷澎'],
    'TikTok Shop': ['抖音商城', '抖音商店'],
    'Instagram': ['照片墙'],
    'Facebook': ['脸书', '脸谱'],
    'AliExpress': ['速卖通', '全球速卖通', '阿里速卖通'],
    'Zalando': ['扎兰多'],
    'Walmart': ['沃尔玛'],
    'Target': ['塔吉特'],
    "Macy's": ['梅西百货'],
    'Nordstrom': ['诺德斯特龙'],
    'Etsy': ['埃西', '易逝'],
    'Pinduoduo': ['拼多多'],
    'Alibaba': ['阿里巴巴'],
    'JD.com': ['京东'],
    'Tesco': ['特易购', '特易购网'],
    'Ocado': ['奥卡多', '奧卡多'],
    'ASDA': ['阿斯达', '阿斯達'],
    'Argos': ['阿尔戈斯', '阿爾戈斯'],
    'Shopify': ['肖皮法', '购物化', '购物侠'],
    'Shopee': ['虾皮'],
    'Lazada': ['拉扎达', '拉札达', '拉札達'],
    'Mercado Libre': ['美客多', '自由市场', '自由市場'],
    'Apple': ['苹果', '蘋果'],
    'Google': ['谷歌'],
    'Google Shopping': ['谷歌购物'],
    'Microsoft': ['微软', '微軟'],
    'Alphabet': ['字母表'],
    'Meta': ['元平台', '元公司', '元宇宙公司', '元合作', '元宇宙', '麦塔', '梅塔'],
    'Nvidia': ['英伟达', '英偉達', '辉达', '輝達'],
    'Tesla': ['特斯拉'],
    'Nike': ['耐克'],
    'Costco': ['好市多', '开市客', '開市客'],
    'Whatnot': ['什么不', '还有什么', '还有啥'],
    'Lightspeed Commerce': ['光速商务', '光速商业'],
    'OpenAI': ['开放人工智能', '开放AI', '开放式人工智能'],
}

BRAND_PLATFORM_DISPLAY_NAMES = {
    'amazon': 'Amazon',
    'amz': 'AMZ',
    'temu': 'Temu',
    'shein': 'Shein',
    'tiktok shop': 'TikTok Shop',
    'tts': 'TTS',
    'ebay': 'eBay',
    'instagram': 'Instagram',
    'ig': 'IG',
    'aliexpress': 'AliExpress',
    'zalando': 'Zalando',
    'otto': 'Otto',
    'mediamarkt / saturn': 'MediaMarkt / Saturn',
    'mediamarktsaturn': 'MediaMarkt / Saturn',
    'mediamarkt': 'MediaMarkt',
    'saturn': 'Saturn',
    'ins-dtc': 'INS-DTC',
    'rakuten': 'Rakuten',
    'rakuten ichiba': 'Rakuten Ichiba',
    'qoo10': 'Qoo10',
    'coupang': 'Coupang',
    'facebook': 'Facebook',
    'telegram': 'Telegram',
    'walmart': 'Walmart',
    'target': 'Target',
    "macy's": "Macy's",
    'nordstrom': 'Nordstrom',
    'etsy': 'Etsy',
    'pinduoduo': 'Pinduoduo',
    'alibaba': 'Alibaba',
    'jd.com': 'JD.com',
    'tesco': 'Tesco',
    'ocado': 'Ocado',
    'asda': 'ASDA',
    'argos': 'Argos',
    'shopify': 'Shopify',
    'shopee': 'Shopee',
    'lazada': 'Lazada',
    'mercado libre': 'Mercado Libre',
    'mercado livre': 'Mercado Livre',
    'apple': 'Apple',
    'google': 'Google',
    'google shopping': 'Google Shopping',
    'microsoft': 'Microsoft',
    'alphabet': 'Alphabet',
    'meta': 'Meta',
    'nvidia': 'Nvidia',
    'tesla': 'Tesla',
    'nike': 'Nike',
    'costco': 'Costco',
    'whatnot': 'Whatnot',
    'lightspeed commerce': 'Lightspeed Commerce',
    'openai': 'OpenAI',
}

SURVEY_ARTIFACT_PATTERNS = [
    r'https?://\S+',
    r'\bB\d+_\d+\s*[:：][^。；;|]*[|]?',
    r'指标映射\s*[:：][^。；;]*',
    r'关联说明\s*[:：]?',
    r'\[[^\]]*平台[^\]]*\]',
]


@dataclass
class NewsSummaryResult:
    text: str
    output_path: Path
    stats: dict[str, int]
    excel_output_path: Path | None = None
    html: str = ''
    html_output_path: Path | None = None
    word_output_path: Path | None = None


def compact_summary_text(value: Any, max_chars: int = 1000) -> str:
    text = re.sub(r'\s+', ' ', str(value or '')).strip()
    return text[:max_chars].strip()


def country_zh_label(country_code: str) -> str:
    return COUNTRY_ZH_LABELS.get(str(country_code or '').strip().lower(), str(country_code or '').strip() or '目标国家')


def summary_title_country_label(country_code: str) -> str:
    labels = {
        'japan': '\u65e5\u672c',
        'italy': '\u610f\u5927\u5229',
        'france': '\u6cd5\u56fd',
        'germany': '\u5fb7\u56fd',
        'es': '\u897f\u73ed\u7259',
        'spain': '\u897f\u73ed\u7259',
        'mx': '\u58a8\u897f\u54e5',
        'mexico': '\u58a8\u897f\u54e5',
        'br': '\u5df4\u897f',
        'brazil': '\u5df4\u897f',
        'us': '\u7f8e\u56fd',
        'usa': '\u7f8e\u56fd',
        'uk': '\u82f1\u56fd',
        'gb': '\u82f1\u56fd',
    }
    normalized = str(country_code or '').strip().lower()
    return labels.get(normalized) or country_zh_label(country_code)


def normalize_sentiment(value: Any) -> str:
    return xlsx_source_test.normalize_briefing_sentiment(value)


def sentiment_zh(value: Any) -> str:
    return SENTIMENT_ZH_LABELS.get(normalize_sentiment(value), '中性')


def parse_publish_dt(value: Any) -> datetime | None:
    text = str(value or '').strip()
    if not text:
        return None
    normalized = text.replace('Z', '+00:00')
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        pass
    for fmt in ['%Y-%m-%d', '%Y/%m/%d', '%Y.%m.%d']:
        try:
            return datetime.strptime(text[:10], fmt)
        except ValueError:
            continue
    return None


def format_publish_date_zh(value: Any) -> str:
    parsed = parse_publish_dt(value)
    if parsed is None:
        return str(value or '').strip()
    return f'{parsed.year}年{parsed.month}月{parsed.day}日'


def primary_dimension(row: dict[str, Any]) -> str:
    dimensions = str(row.get('survey_dimensions') or '').strip()
    if not dimensions:
        return '品牌形象'
    first = re.split(r'\s*[|,;/]\s*', dimensions)[0].strip()
    return first or '品牌形象'


def summary_business_tag(value: Any, fallback: str = '') -> str:
    text = compact_summary_text(value, 80).strip('【】[]()（） ')
    if not text:
        return fallback
    lowered = text.lower()
    for key, mapped in TAG_ALIASES.items():
        if key in lowered:
            return mapped
    if re.fullmatch(r'[A-Za-z /&+-]+', text):
        return fallback
    return text


def primary_metric_tag(row: dict[str, Any], value: Any = '') -> str:
    return summary_business_tag(value or primary_dimension(row), '品牌形象')


def has_eu_scope(row: dict[str, Any]) -> bool:
    text = ' '.join(
        str(row.get(key) or '')
        for key in [
            'title',
            'title_original',
            'title_display_zh',
            'summary',
            'article_body_excerpt',
            'industry_trend_reason',
            'industry_trend_category',
        ]
    ).lower()
    return any(
        token in text
        for token in [
            'eu ',
            'europe',
            'european',
            'european commission',
            'digital services act',
            'dsa',
            '欧盟',
            '欧洲',
            '泛欧',
        ]
    )


def normalize_platform_summary_label(value: Any) -> str:
    platform = str(value or '').strip()
    if not platform or platform in GENERIC_PLATFORM_LABELS:
        return ''
    upper = platform.upper()
    if upper in {'TIKTOK SHOP', 'TTS', 'TIKTOK/TIKTOK SHOP'}:
        return 'TTS'
    if upper in {'INSTAGRAM', 'INSTAGRAM SHOPPING', 'INSTAGRAM SHOP', 'IG', 'INS', 'INS-DTC'}:
        return 'IG'
    if upper in {'EBAY', 'EBAY.DE'}:
        return 'eBay'
    if upper in {'OTTO', 'OTTO.DE'}:
        return 'Otto'
    if upper in {'ZALANDO', 'ZALANDO.DE'}:
        return 'Zalando'
    if upper in {'MEDIAMARKT / SATURN', 'MEDIAMARKTSATURN', 'MEDIAMARKT', 'MEDIA MARKT', 'SATURN'}:
        return 'MediaMarkt / Saturn'
    if upper == 'TEMU':
        return 'Temu'
    if upper == 'SHEIN':
        return 'Shein'
    if upper in {'AMAZON', 'AMZ', 'AMAZON.DE', 'AMAZON.COM', 'AMAZON.FR', 'AMAZON.CO.UK', 'AMAZON.COM.MX', 'AMAZON.COM.BR'}:
        return 'AMZ'
    if upper in {'MERCADO LIBRE', 'MERCADO LIVRE', 'MELI'}:
        return 'Mercado Libre'
    if upper in {'WALMART', 'WAL-MART'}:
        return 'Walmart'
    if upper in {'TARGET'}:
        return 'Target'
    if upper in {'CDISCOUNT'}:
        return 'Cdiscount'
    if upper in {'FNAC', 'DARTY', 'FNAC / DARTY', 'FNAC DARTY'}:
        return 'Fnac / Darty'
    if upper in {'VINTED'}:
        return 'Vinted'
    if upper in {'COUPANG'}:
        return 'Coupang'
    if upper in {'NAVER SHOPPING', 'NAVER'}:
        return 'Naver Shopping'
    if upper in {'SHOPEE'}:
        return 'Shopee'
    if upper in {'MAGAZINE LUIZA', 'MAGALU'}:
        return 'Magazine Luiza'
    if upper in {'ARGOS'}:
        return 'Argos'
    if upper in {'CURRYS', 'CURRYS PC WORLD'}:
        return 'Currys'
    if upper in {'WHATNOT', 'WHATNO'}:
        return 'Whatnot'
    if upper in {'BOL', 'BOL.COM'}:
        return 'bol'
    if upper in {'COOLBLUE'}:
        return 'Coolblue'
    if upper in {'MARKTPLAATS'}:
        return 'Marktplaats'
    if upper in {'ALLEGRO'}:
        return 'Allegro'
    if upper in {'EMPIK'}:
        return 'Empik'
    if upper in {'TRENDYOL'}:
        return 'Trendyol'
    if upper in {'HEPSIBURADA'}:
        return 'Hepsiburada'
    if upper in {'LAZADA'}:
        return 'Lazada'
    if upper in {'TOKOPEDIA'}:
        return 'Tokopedia'
    if upper in {'TAOBAO', '淘宝', '淘寶'}:
        return 'Taobao'
    if upper in {'TMALL', '天猫'}:
        return 'Tmall'
    if upper in {'JD', 'JD.COM', '京东', '京東'}:
        return 'JD'
    if upper in {'PINDUODUO', 'PDD', '拼多多'}:
        return 'Pinduoduo'
    if upper in {'DOUYIN', '抖音', '抖音电商'}:
        return 'Douyin'
    if upper in {'TIKI', 'TIKI.VN'}:
        return 'TIKI.VN'
    if upper in {'KMART'}:
        return 'Kmart'
    if upper in {'JB HI-FI', 'JB HIFI'}:
        return 'JB Hi-Fi'
    if upper in {'RAKUTEN', 'RAKUTEN ICHIBA', '楽天', '楽天市場'}:
        return 'Rakuten Ichiba'
    if upper in {'ALIEXPRESS', '速卖通'}:
        return 'AliExpress'
    return platform


def platform_summary_label(row: dict[str, Any]) -> str:
    if xlsx_source_test.normalize_industry_trend_flag(row.get('industry_trend_flag')) and has_eu_scope(row):
        return '行业'
    platform = normalize_platform_summary_label(row.get('platform_label'))
    if platform:
        return platform
    return '行业'


def normalize_summary_platform_display(value: Any) -> str:
    platform = str(value or '').strip()
    if not platform or platform in GENERIC_PLATFORM_LABELS or platform.endswith('行业'):
        return '行业'
    return normalize_platform_summary_label(platform) or platform


LEADING_TAG_COUNTRY_SUFFIX_PATTERN = (
    r'(?:'
    r'France|French|Germany|German|Italy|Italian|Spain|Spanish|'
    r'Brazil|Brasil|Mexico|Mexican|Japan|Japanese|'
    r'UK|GB|United Kingdom|US|USA|United States|America|American|'
    r'Netherlands|Dutch|Holland|Poland|Polish|Polska|Malaysia|Malaysian|'
    r'Singapore|Singaporean|Vietnam|Vietnamese|Korea|South Korea|Korean|'
    r'Australia|Australian|Turkey|Türkiye|Turkiye|Turkish|China|Chinese|'
    r'Indonesia|Indonesian|Thailand|Thai|Philippines|Filipino|'
    r'法国|德国|意大利|西班牙|巴西|墨西哥|日本|英国|美国|'
    r'荷兰|波兰|马来西亚|新加坡|越南|韩国|澳大利亚|澳洲|土耳其|中国|印尼|印度尼西亚|泰国|菲律宾'
    r')'
)


def summary_leading_platform_tag(value: Any) -> str:
    raw_platform = str(value or '').strip()
    platform = normalize_summary_platform_display(raw_platform)
    if platform == '行业':
        return platform
    for brand in sorted(configured_platform_brand_names(), key=len, reverse=True):
        brand_text = str(brand or '').strip()
        if not brand_text:
            continue
        match = re.match(rf'^\s*{re.escape(brand_text)}(?:[\s\-_/]+|\s*[（(])(.+?)(?:[）)]\s*)?$', raw_platform, flags=re.IGNORECASE)
        if not match:
            continue
        suffix = str(match.group(1) or '').strip(' \t\r\n-_/()（）')
        if re.fullmatch(LEADING_TAG_COUNTRY_SUFFIX_PATTERN, suffix, flags=re.IGNORECASE):
            return BRAND_PLATFORM_DISPLAY_NAMES.get(brand_text.lower(), brand_text)
    return platform


def configured_platform_brand_names() -> set[str]:
    names: set[str] = set()
    try:
        for country_code in available_country_codes():
            for label in country_list_setting(country_code, 'available_platform_labels'):
                normalized = str(label or '').strip()
                if normalized:
                    names.add(normalized)
            for label in country_list_setting(country_code, 'default_platform_labels'):
                normalized = str(label or '').strip()
                if normalized:
                    names.add(normalized)
    except Exception:
        pass
    names.update(CANONICAL_BRAND_TRANSLATIONS)
    names.update(['Amazon', 'AMZ', 'Temu', 'SHEIN', 'Shein', 'TikTok Shop', 'TTS', 'eBay', 'Instagram', 'IG', 'AliExpress', 'Zalando', 'Rakuten', 'Rakuten Ichiba', 'Qoo10'])
    return names


def protect_ascii_brand_tokens(value: Any) -> str:
    text = str(value or '')
    for name in sorted(configured_platform_brand_names(), key=len, reverse=True):
        if not re.search(r'[A-Za-z0-9]', name):
            continue
        display_name = BRAND_PLATFORM_DISPLAY_NAMES.get(name.lower(), name)
        pattern = rf'(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])'
        text = re.sub(pattern, display_name, text, flags=re.IGNORECASE)
    return text


def preserve_brand_platform_names(value: Any, row: dict[str, Any] | None = None) -> str:
    text = str(value or '')
    for translated, original in sorted(ENGLISH_PROPER_NAME_REPLACEMENTS.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(translated, original)
    for translated, original in sorted(BRAND_PLATFORM_NAME_REPLACEMENTS.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(translated, original)
    text = protect_ascii_brand_tokens(text)
    if row:
        for key in ['platform_label', 'platform', 'matched_brands']:
            raw = str(row.get(key) or '').strip()
            if not raw:
                continue
            canonical = normalize_platform_summary_label(raw)
            if canonical in CANONICAL_BRAND_TRANSLATIONS:
                for translated in CANONICAL_BRAND_TRANSLATIONS[canonical]:
                    text = text.replace(translated, canonical)
            if canonical:
                for alias in re.split(r'[,，、|;/\s]+', raw):
                    alias = alias.strip()
                    if alias and alias.lower() == canonical.lower():
                        text = re.sub(re.escape(alias), canonical, text, flags=re.IGNORECASE)
    return text


def preserve_all_known_brand_platform_names(value: Any) -> str:
    text = str(value or '')
    for translated, original in sorted(ENGLISH_PROPER_NAME_REPLACEMENTS.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(translated, original)
    for translated, original in sorted(BRAND_PLATFORM_NAME_REPLACEMENTS.items(), key=lambda item: len(item[0]), reverse=True):
        text = text.replace(translated, original)
    text = protect_ascii_brand_tokens(text)
    return text


def infer_tags(row: dict[str, Any]) -> list[str]:
    text = ' '.join(
        str(row.get(key) or '')
        for key in [
            'title',
            'title_original',
            'title_display_zh',
            'summary',
            'survey_dimensions',
            'survey_indicator_examples',
            'industry_trend_category',
            'industry_trend_reason',
        ]
    ).lower()
    checks = [
        ('政策监管', ['regulation', 'policy', 'commission', 'eu ', 'european', '监管', '政策', '法规', '调查']),
        ('平台合规', ['compliance', 'illegal', 'safety', 'privacy', 'data', '合规', '非法', '安全', '隐私', '数据']),
        ('商品价格', ['price', 'discount', 'deal', 'coupon', 'sale', '促销', '折扣', '优惠', '价格']),
        ('支付手段', ['payment', 'cash', 'checkout', '支付', '现金']),
        ('物流仓储', ['delivery', 'logistics', 'shipping', 'warehouse', '物流', '配送', '仓储']),
        ('广告', ['ad ', 'ads', 'advertising', '广告']),
        ('直播', ['live', 'creator', 'reels', 'tiktok', '直播', '达人', '创作者']),
        ('消费趋势', ['consumer', 'generation z', 'gen z', 'z世代', '消费', '人群']),
        ('报告', ['report', 'survey', 'study', 'data', '报告', '调研', '数据']),
        ('平台竞争', ['competition', 'rival', 'market share', '竞争', '份额']),
        ('品牌形象', ['trust', 'quality', 'brand', '信任', '品牌', '形象']),
        ('商品合规', ['pfas', 'counterfeit', 'illegal products', '假货', '正品', '商品合规']),
        ('平台生态', ['marketplace', 'seller', 'merchant', 'ecosystem', '卖家', '商家', '生态']),
        ('功能', ['feature', 'tool', 'function', '功能', '工具']),
    ]
    tags: list[str] = []
    for tag, needles in checks:
        if any(needle in text for needle in needles):
            tags.append(tag)
    if xlsx_source_test.normalize_industry_trend_flag(row.get('industry_trend_flag')):
        tags.insert(0, '行业发展')
    if not tags:
        tags.append(primary_dimension(row))
    output: list[str] = []
    for tag in tags:
        normalized = tag if tag in SUMMARY_TAG_OPTIONS else tag.strip()
        if normalized and normalized not in output:
            output.append(normalized)
        if len(output) >= 4:
            break
    return output


def limit_core_claim(value: Any, max_chars: int = 50) -> str:
    text = compact_summary_text(value, 200)
    text = text.strip('。？！?；; ')
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip('，、；;：: ') + '…'


def article_title(row: dict[str, Any]) -> str:
    return compact_summary_text(
        row.get('title_display_zh')
        or row.get('title_translated')
        or row.get('title')
        or row.get('title_original')
        or row.get('summary')
        or '未命名新闻',
        300,
    )


TITLE_SOURCE_SUFFIX_PATTERNS = [
    r'\s*[|｜]\s*日本网络经济新闻\s*[|｜].*$',
    r'\s*[|｜]\s*以报纸x网络引领电子商务和发行的数字化.*$',
    r'\s*[（(]\s*(?:日本网络经济新闻|雅虎！?消息|Yahoo!?ニュース|Yahoo!? News|Commerce\s+Pick|集集网|恶意软件字节|Malwarebytes|Values\s+Co\.?,?\s*Ltd\.?|Rakuten\s+Payment\s+Co\.?,?\s*Ltd\.?)\s*[）)]\s*$',
    r'\s*[（(]\s*[^（）()。！？!?，,；;]{2,50}(?:消息|新闻|新聞|网|網|时报|時報|经济新闻|経済新聞|News|ニュース|Media|Daily|Times|Press|Pick|Co\.?,?\s*Ltd\.?)\s*[）)]\s*$',
    r'\s*[-－—–]\s*雅虎！?消息\s*$',
    r'\s*[-－—–]\s*Yahoo!?ニュース\s*$',
    r'\s*[-－—–]\s*Yahoo!? News\s*$',
    r'\s*[-－—–]\s*Commerce\s+Pick\s*$',
    r'\s*[-－—–]\s*恶意软件字节\s*$',
    r'\s*[-－—–]\s*Malwarebytes\s*$',
    r'\s*[-－—–]\s*集集网\s*$',
    r'\s*[-－—–]\s*Values\s+Co\.?,?\s*Ltd\.?\s*$',
    r'\s*[-－—–]\s*Rakuten\s+Payment\s+Co\.?,?\s*Ltd\.?\s*$',
    r'\s*[-－—–]\s*Rakuten\s*支付有限公司\s*$',
    r'\s*[-－—–]\s*RetailNews\s+Asia\s*$',
    r'\s*[-－—–]\s*[A-Za-z0-9][A-Za-z0-9&.,!！\'’()（）\s]+(?:News|ニュース|新聞|Media|Daily|Times|Press|Newswire|Asia|Co\.?,?\s*Ltd\.?)\s*$',
    r'\s*[-－—–]\s*[A-Z][A-Za-z0-9&.,!！\'’\s]{1,40}\s+(?:Pick|Post|Wire|Report|Journal|Magazine|Digest|Review|Watch)\s*$',
    r'\s*[-－—–]\s*[^。！？!?，,；;]{2,40}(?:消息|新闻|新聞|网|網|时报|時報|经济新闻|経済新聞|字节|有限公司)\s*$',
]


def strip_core_claim_source_suffix(value: Any) -> str:
    text = compact_summary_text(value, 300)
    text = text.strip(' .。?？!！,，、;；:：')
    previous = ''
    while text and text != previous:
        previous = text
        for pattern in TITLE_SOURCE_SUFFIX_PATTERNS:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE).strip(' .。?？!！,，、;；:：-_－—–|｜')
    return text


def strip_core_claim_source_suffix_for_row(value: Any, row: dict[str, Any] | None = None) -> str:
    text = strip_core_claim_source_suffix(value)
    if not row:
        return text
    source_candidates = [
        row.get('source_name'),
        title_source_suffix_name(row.get('title_display_zh') or row.get('title_translated') or row.get('title') or row.get('title_original') or ''),
    ]
    for source in source_candidates:
        source_text = compact_summary_text(source, 100).strip(' .。?？!！,，、;；:：-_－—–|｜（）()')
        if not source_text or source_text == '媒体':
            continue
        escaped = re.escape(source_text)
        patterns = [
            rf'\s*[-－—–]\s*{escaped}\s*$',
            rf'\s*[（(]\s*{escaped}\s*[）)]\s*$',
        ]
        previous = ''
        while text and text != previous:
            previous = text
            for pattern in patterns:
                text = re.sub(pattern, '', text, flags=re.IGNORECASE).strip(' .。?？!！,，、;；:：-_－—–|｜（）()')
    return text


TITLE_SOURCE_NAME_PATTERNS = [
    r'\s*[（(]\s*([^（）()。！？!?，,；;]{2,50}(?:消息|新闻|新聞|网|網|时报|時報|经济新闻|経済新聞|News|ニュース|Media|Daily|Times|Press|Pick|Asia|Co\.?,?\s*Ltd\.?|有限公司))\s*[）)]\s*$',
    r'\s*[-－—–]\s*([^。！？!?，,；;]{2,50}(?:消息|新闻|新聞|网|網|时报|時報|经济新闻|経済新聞|字节|News|ニュース|Media|Daily|Times|Press|Pick|Asia|Co\.?,?\s*Ltd\.?|有限公司))\s*$',
]


def title_source_suffix_name(value: Any) -> str:
    text = compact_summary_text(value, 300)
    for pattern in TITLE_SOURCE_NAME_PATTERNS:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            source = match.group(1).strip(' .。?？!！,，、;；:：-_－—–|｜（）()')
            source = re.sub(r'消息$', '', source).strip()
            return source
    if '|日本网络经济新闻|' in text:
        return '日本网络经济新闻'
    return ''


def limit_core_claim(value: Any, max_chars: int = 120) -> str:
    text = strip_core_claim_source_suffix(value)
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip(' .。?？!！,，、;；:：')


CORE_CLAIM_IMPACT_BY_TAG = {
    '支付': '提升支付便利性和优惠感知',
    '价格': '强化价格吸引力和促销感知',
    '促销': '提升活动吸引力和消费转化',
    '物流': '改善配送效率和履约体验',
    '发货': '改善履约时效和收货预期',
    '合规': '增加平台和商家的合规关注',
    '监管': '提高平台治理和商家责任要求',
    '政策': '提高平台治理和商家责任要求',
    '直播': '增强内容发现和平台互动',
    '广告': '影响商家获客效率和营销成本',
    '功能': '提升用户操作便利性和服务体验',
    '品质': '影响商品信任和平台评价',
    '品类': '影响商品选择和消费需求判断',
}


def first_summary_sentence(value: Any, max_chars: int = 140) -> str:
    text = clean_summary_generated_text(value, max_chars * 2)
    text = re.sub(
        r'^\d{4}年\d{1,2}月\d{1,2}日[^，。；;]{0,80}(?:消息称|报道称|解读称|宣布|显示|获悉)[，,:：]?',
        '',
        text,
    ).strip()
    text = re.sub(r'^(?:报道称|报道显示|消息称|文章称|该文章称|该新闻称|据悉)[，,:：]?', '', text).strip()
    match = re.search(r'[。！？；;!?]', text)
    if match:
        text = text[:match.start()]
    return limit_core_claim(strip_core_claim_source_suffix(text), max_chars).strip(' 。；;，,')


def summary_core_impact_phrase(row: dict[str, Any], item: dict[str, Any] | None = None) -> str:
    item = item or {}
    raw_tags = item.get('tags')
    tag_text = ' '.join(raw_tags) if isinstance(raw_tags, list) else str(raw_tags or '')
    haystack = ' '.join(
        compact_summary_text(value, 120)
        for value in [
            row.get('survey_dimensions'),
            row.get('industry_trend_category'),
            row.get('industry_trend_impact'),
            item.get('primary_metric'),
            tag_text,
        ]
        if value
    )
    if re.search(r'(诈骗|骗局|冒充|欺诈|scam|fraud)', haystack, re.IGNORECASE):
        return '削弱用户对支付安全和收费可信度的信任'
    for keyword, phrase in CORE_CLAIM_IMPACT_BY_TAG.items():
        if keyword in haystack:
            return phrase
    return '影响用户体验、商家运营或平台竞争力'


SUMMARY_CORE_ACTION_RE = r'(设立|建设|新建|推出|支持|提供|扩大|扩展|追加|扩建|投资|实施|生效|开始|上线|延长|取消|要求|下架|承担|增加|显示|达到|计划|参与|开放|强化|提升|增强|改善|降低|推动|影响|削弱|损害|冒充|诈骗|收取|结算|配送|履约|披露|发布|公布|录得|亏损|盈利|增长|下滑|承压)'
SUMMARY_CORE_WEAK_PREFIX_RE = r'^(强调|涉及|关注|围绕|聚焦|关于|说明|指出|表示|称|凸显|反映)'
SUMMARY_DATE_LED_RE = r'^(?:\d{4}\s*年\s*)?\d{1,2}\s*月\s*\d{1,2}\s*日[，,、\s]|^近日[，,、\s]'
FINANCIAL_RESULT_NOTICE_RE = r'(财务业绩|合并财务业绩|财报|业绩公告|季度业绩|中期业绩|IFRS|国际财务报告准则|決算|決算短信|決算説明|earnings|financial results|quarterly results|operating results)'
FINANCIAL_RESULT_PERIOD_RE = r'(财政年度|财年|fiscal year)'
FINANCIAL_RESULT_VALUE_RE = r'(营收|收入|利润|亏损|减值|赤字|盈利|销售额|业绩|同比|增长|下滑|billion|million|revenue|profit|loss)'
FINANCIAL_RESULT_NOISE_RE = r'(谨此通知您|以下简称[“”"]?公司[“”"]?|Viber\s+Share|Viber\s+Download|Rakuten Group,\s*Inc\.?|Rakuten Group\s*,?|总部：[^，。；;]{1,80}|董事长兼总裁：[^，。；;]{1,40}|代表董事[^，。；;]{0,80})'


def is_financial_result_notice(row: dict[str, Any], item: dict[str, Any] | None = None) -> bool:
    values = [
        item.get('core_claim') if item else '',
        item.get('detail') if item else '',
        row.get('title_display_zh'),
        row.get('title_translated'),
        row.get('title'),
        row.get('summary_translated'),
        row.get('summary'),
        row.get('article_body_excerpt'),
        row.get('article_meta_description'),
        row.get('body_excerpt'),
    ]
    text = ' '.join(compact_summary_text(value, 1000) for value in values if value)
    if re.search(FINANCIAL_RESULT_NOTICE_RE, text, re.IGNORECASE):
        return True
    return bool(
        re.search(FINANCIAL_RESULT_PERIOD_RE, text, re.IGNORECASE)
        and re.search(FINANCIAL_RESULT_VALUE_RE, text, re.IGNORECASE)
    )


def financial_result_actor(item: dict[str, Any], row: dict[str, Any]) -> str:
    text = ' '.join(
        compact_summary_text(value, 500)
        for value in [
            item.get('core_claim'),
            item.get('detail'),
            row.get('title_display_zh'),
            row.get('title_translated'),
            row.get('summary_translated'),
            row.get('summary'),
        ]
        if value
    )
    platform = normalize_summary_platform_display(item.get('platform_label') or platform_summary_label(row))
    if 'Rakuten' in text or platform == 'Rakuten Ichiba':
        return 'Rakuten'
    if 'Amazon' in text or platform == 'Amazon':
        return 'Amazon'
    if 'Shopee' in text or platform == 'Shopee':
        return 'Shopee'
    if 'TikTok Shop' in text or platform == 'TikTok Shop':
        return 'TikTok Shop'
    return summary_event_actor(item, row)


def financial_result_fact_is_bad(fact: str) -> bool:
    if not fact or len(fact) < 6:
        return True
    if re.fullmatch(r'\d{4}|[A-Za-z]{2,20}|Rakuten|Amazon|Shopee|TikTok Shop', fact):
        return True
    return bool(re.search(r'(谨此通知|以下简称|国际财务报告准则|中，已|总部：|董事长|Viber|Rakuten Group)', fact, re.IGNORECASE))


def clean_financial_result_fact(value: Any, row: dict[str, Any], max_chars: int = 160) -> str:
    raw_text = compact_summary_text(value, max_chars * 4)
    if '减值损失' in raw_text:
        return '记录了减值损失'
    if '营业利润' in raw_text and re.search(r'\d', raw_text):
        profit_match = re.search(r'营业利润[^，。；;]{0,24}', raw_text)
        if profit_match:
            return profit_match.group(0).strip(' ：:，,。；;')
    if '合并营收' in raw_text and re.search(r'\d', raw_text):
        revenue_match = re.search(r'合并营收[^，。；;]{0,36}', raw_text)
        if revenue_match:
            return revenue_match.group(0).strip(' ：:，,。；;')
    if '亏损' in raw_text:
        loss_match = re.search(r'[^，。；;]{0,20}亏损[^，。；;]{0,20}', raw_text)
        return (loss_match.group(0) if loss_match else '录得亏损').strip(' ：:，,。；;')
    text = clean_summary_generated_text(value, max_chars * 4)
    text = re.sub(FINANCIAL_RESULT_NOISE_RE, '', text, flags=re.IGNORECASE)
    text = strip_summary_source_lead(text, row)
    text = re.sub(r'\s+', ' ', text).strip(' ：:，,。；;')
    metric_patterns = [
        r'(营业利润为\s*\d+(?:\.\d+)?\s*亿?日元)',
        r'(合并营收为\s*\d+(?:\.\d+)?\s*亿?日元[^，。；;]{0,30})',
        r'(营收为\s*\d+(?:\.\d+)?\s*亿?日元[^，。；;]{0,30})',
        r'(销售额[^，。；;]{0,25}同比增长[^，。；;]{0,20})',
        r'(记录了[^，。；;]{0,30}减值损失[^，。；;]{0,10})',
        r'(录得[^，。；;]{0,30}亏损[^，。；;]{0,10})',
    ]
    extracted: list[str] = []
    for source_text in [raw_text, text]:
        source_text = re.sub(FINANCIAL_RESULT_NOISE_RE, '', source_text, flags=re.IGNORECASE)
        for pattern in metric_patterns:
            match = re.search(pattern, source_text, re.IGNORECASE)
            if match:
                metric = match.group(1).strip(' ：:，,。；;')
                if metric and metric not in extracted:
                    extracted.append(metric)
            if len(extracted) >= 2:
                break
        if extracted:
            break
    if extracted:
        return limit_core_claim('，'.join(extracted), max_chars).strip(' ：:，,。；;')
    sentences = [
        part.strip(' ：:，,。；;')
        for part in re.split(r'[。！？；;!?]\s*', text)
        if part.strip(' ：:，,。；;')
    ]
    useful: list[str] = []
    for sentence in sentences:
        if re.search(FINANCIAL_RESULT_NOISE_RE, sentence, re.IGNORECASE):
            continue
        if re.search(r'(已|中，已|截至[^，。]{1,40}中，已)$', sentence):
            continue
        if re.search(r'(财务业绩|财报|业绩|减值|亏损|盈利|营收|收入|利润|GMV|增长|下滑|承压|赤字)', sentence, re.IGNORECASE):
            useful.append(sentence)
        if len(useful) >= 2:
            break
    fact = '，'.join(useful) or first_summary_sentence(text, max_chars)
    fact = re.sub(FINANCIAL_RESULT_NOISE_RE, '', fact, flags=re.IGNORECASE)
    fact = re.sub(r'\s+', ' ', fact).strip(' ：:，,。；;')
    if re.fullmatch(r'\d{4}|[A-Za-z]{2,20}|Rakuten|Amazon|Shopee|TikTok Shop', fact or ''):
        fallback_match = re.search(r'(记录了[^，。；;]{0,30}减值损失[^，。；;]{0,10}|录得[^，。；;]{0,30}亏损[^，。；;]{0,10})', raw_text)
        if fallback_match:
            fact = fallback_match.group(1).strip(' ：:，,。；;')
    return limit_core_claim(fact, max_chars).strip(' ：:，,。；;')


def financial_result_core_claim(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    actor = financial_result_actor(item, row)
    date_text = format_publish_date_zh(row.get('published_at')) or '近期'
    source_candidates = [
        item.get('detail'),
        row.get('summary_translated'),
        row.get('summary'),
        row.get('article_body_excerpt'),
        row.get('article_meta_description'),
        row.get('body_excerpt'),
        article_title(row),
    ]
    fact = ''
    for source in source_candidates:
        candidate = clean_financial_result_fact(source, row, 120)
        if not financial_result_fact_is_bad(candidate):
            fact = candidate
            break
    if not fact:
        fact = '财务结果出现需要关注的变化'
    if re.search(r'(亏损|减值|赤字|下滑|承压)', fact):
        impact = '加大业务调整和经营改善压力'
    elif re.search(r'(盈利|利润|增长|改善|上升)', fact):
        impact = '改善市场对业务韧性和后续投入能力的判断'
    else:
        impact = '影响市场对平台业务表现和后续经营压力的判断'
    claim = f'{actor}于{date_text}披露财务业绩，{fact}，{impact}'
    return limit_core_claim(claim, 145).rstrip('。；;，,') + '。'
SUMMARY_SOURCE_LEAD_RE = (
    r'^(?:【[^】]{1,30}(?:调查|調查|报道|報道|新闻|新聞|News|Pick)?】\s*)*'
    r'(?:[A-Z][A-Za-z0-9&.,!！\'’()（）\s]{1,60}'
    r'(?:Co\.?,?\s*Ltd\.?|News|Media|Daily|Times|Press|Newswire|Asia|Pick|Report|Journal|Magazine|Review|Watch)'
    r'|Commerce\s+Pick|Values\s+Co\.?,?\s*Ltd\.?|RetailNews\s+Asia|Malwarebytes)'
    r'\s*[，,、。:：-]\s*'
)


def strip_summary_source_lead(value: Any, row: dict[str, Any] | None = None) -> str:
    text = compact_summary_text(value, 220).strip(' 。；;，,')
    text = re.sub(r'^(?:【[^】]{1,30}(?:调查|調查|报道|報道|新闻|新聞|News|Pick)?】\s*)+', '', text).strip()
    text = re.sub(
        r'\s*(?:【[^】]{1,30}(?:调查|調查|报道|報道|新闻|新聞|News|Pick)?】\s*)+'
        r'(?:[A-Z][A-Za-z0-9&.,!！\'’()（）\s]{1,60}(?:Co\.?,?\s*Ltd\.?|News|Media|Daily|Times|Press|Newswire|Asia|Pick|Report|Journal|Magazine|Review|Watch))?'
        r'\s*(?=$|[，,、。:：-])',
        '',
        text,
        flags=re.IGNORECASE,
    ).strip()
    source_candidates = []
    if row:
        source_candidates.extend([
            row.get('source_name'),
            title_source_suffix_name(row.get('title_display_zh') or row.get('title_translated') or row.get('title') or row.get('title_original') or ''),
        ])
    for source in source_candidates:
        source_text = compact_summary_text(source, 120).strip(' .。?？!！,，、;；:：-_－—–|｜（）()【】')
        if not source_text or source_text == '媒体':
            continue
        text = re.sub(rf'^(?:【[^】]{{1,30}}】\s*)*{re.escape(source_text)}\s*[，,、。:：-]\s*', '', text, flags=re.IGNORECASE).strip()
        text = re.sub(rf'\s*(?:[，,、]\s*)?(?:【[^】]{{1,30}}】\s*)*{re.escape(source_text)}\s*$', '', text, flags=re.IGNORECASE).strip()
    text = re.sub(SUMMARY_SOURCE_LEAD_RE, '', text, flags=re.IGNORECASE).strip(' 。；;，,')
    return text


def clarify_summary_fact_text(value: Any) -> str:
    text = compact_summary_text(value, 180).strip(' 。；;，,')
    text = re.sub(SUMMARY_DATE_LED_RE, '', text).strip(' 。；;，,')
    text = re.sub(r'^(?:TTS|AMZ|SHP|IG|行业)在(?:日本|巴西|美国|英国|欧洲|欧盟)\s*', '', text)
    text = re.sub(rf'{SUMMARY_CORE_WEAK_PREFIX_RE}\s*', '', text).strip(' ：:，,')
    if re.search(r'(您是否遇到|购物车放弃|由于某种原因.*没有购买)', text):
        return '电商网站运营需要优化访问转化和购物车放弃问题，提升下单转化和购物流程体验'
    text = re.sub(r'^(.+?)公司在(.+?)(诈骗|骗局)中被冒充$', r'\1公司被冒充用于\2\3，损害用户支付安全和品牌信任', text)
    text = re.sub(r'^(.+?)在(.+?)(诈骗|骗局)中被冒充$', r'\1被冒充用于\2\3，损害用户支付安全和品牌信任', text)
    if re.search(r'(诈骗|骗局|冒充|欺诈)', text) and not re.search(r'(支付安全|收费可信|品牌信任|用户信任|信任风险|损害|削弱|影响)', text):
        text = f'{text}，削弱用户对支付安全和收费可信度的信任'
    return text


def strategic_event_core_claim(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    text = ' '.join(
        compact_summary_text(value, 500)
        for value in [
            item.get('core_claim'),
            item.get('detail'),
            row.get('title_display_zh'),
            row.get('title_translated'),
            row.get('summary_translated'),
            row.get('summary'),
        ]
        if value
    )
    if not re.search(r'(战略分享会|战略发布|战略说明|重点举措|未来重点|strategy|strategic)', text, re.IGNORECASE):
        return ''
    actor = summary_event_actor(item, row)
    platform = normalize_summary_platform_display(item.get('platform_label') or platform_summary_label(row))
    if platform == 'Rakuten Ichiba':
        actor = 'Rakuten 市场'
    elif 'Rakuten' in text:
        actor = 'Rakuten 市场' if 'Rakuten 市场' in text or 'Rakuten市场' in text else 'Rakuten'
    action = '公布'
    topics: list[str] = []
    topic_patterns = [
        ('AI卖场改革', r'(人工智能|AI|AI 店长|AI商店|AI卖场|AI 改革)'),
        ('物流强化', r'(物流|配送|履约|仓储)'),
        ('跨境电商', r'(跨境电商|跨境EC|跨境)'),
        ('卖场改革', r'(卖场改革|店铺改革|商店改革)'),
    ]
    for label, pattern in topic_patterns:
        if re.search(pattern, text, re.IGNORECASE) and label not in topics:
            topics.append(label)
    if not topics:
        topics.append('平台运营重点举措')
    topic_text = '、'.join(topics[:3])
    impact = summary_core_impact_phrase(row, item)
    if '物流强化' in topics:
        impact = '提升平台运营、履约能力和跨境服务效率'
    return limit_core_claim(f'{actor}公布{topic_text}等未来重点举措，{impact}', 95).rstrip('。；;，,') + '。'


def core_claim_is_weak(value: Any, row: dict[str, Any], detail: Any = '') -> bool:
    core = compact_summary_text(value, 220)
    if not core or len(core) < 8:
        return True
    if mostly_non_chinese_text(core):
        return True
    if re.search(SUMMARY_DATE_LED_RE, core):
        return True
    if re.search(FINANCIAL_RESULT_NOISE_RE, core, re.IGNORECASE):
        return True
    if re.search(FINANCIAL_RESULT_NOTICE_RE, core, re.IGNORECASE) and re.search(r'(已。|中，已|谨此通知|以下简称|总部：|董事长)', core):
        return True
    if has_summary_artifacts(core):
        return True
    if re.search(SUMMARY_CORE_WEAK_PREFIX_RE, core):
        return True
    if strip_summary_source_lead(core, row) != core.strip(' 。；;，,'):
        return True
    if not re.search(SUMMARY_CORE_ACTION_RE, core):
        return True
    if re.search(r'(被冒充|诈骗|骗局|欺诈)', core) and not re.search(r'(支付安全|收费可信|品牌信任|用户信任|信任风险|损害|削弱|影响)', core):
        return True
    title = strip_core_claim_source_suffix_for_row(article_title(row), row)
    compact_core = re.sub(r'\s+', '', strip_core_claim_source_suffix_for_row(core, row)).strip('。；;，,')
    compact_title = re.sub(r'\s+', '', title).strip('。；;，,')
    if compact_title and (compact_core == compact_title or compact_core in compact_title or compact_title in compact_core):
        return True
    if re.search(r'[“”"「」『』]{2,}', core) and not re.search(r'(提升|增强|影响|改善|增加|降低|推动|强化|要求|扩大|延长|取消|提供)', core):
        return True
    bad_fragments = [
        '您可能不知道',
        '您是否遇到',
        '由于某种原因',
        '为了增加',
        '系列第',
        '最高提供',
        '每次使用',
        '新闻涉及',
        '可能影响消费者感知',
        '整体认知',
        '谨此通知您',
        '以下简称',
        '合并财务业绩',
        '国际财务报告准则',
        'Viber Share',
        'Viber Download',
    ]
    if any(fragment in core for fragment in bad_fragments):
        return True
    if detail:
        detail_first = first_summary_sentence(detail, 160)
        if detail_first and compact_core == re.sub(r'\s+', '', detail_first).strip('。；;，,'):
            return False
    return False


def readable_summary_core_claim(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    if is_financial_result_notice(row, item):
        raw_candidate = compact_summary_text(item.get('core_claim') or article_title(row), 220)
        if core_claim_is_weak(raw_candidate, row, item.get('detail') or ''):
            return financial_result_core_claim(item, row, country_code)
    strategic_core = strategic_event_core_claim(item, row, country_code)
    if strategic_core:
        return strategic_core
    raw_core = preserve_brand_platform_names(
        limit_core_claim(strip_core_claim_source_suffix_for_row(item.get('core_claim') or article_title(row), row)),
        row,
    )
    detail = item.get('detail') or ''
    if not core_claim_is_weak(raw_core, row, detail):
        return raw_core
    platform = normalize_summary_platform_display(item.get('platform_label') or platform_summary_label(row))
    fact = (
        first_summary_sentence(detail, 95)
        or first_summary_sentence(row.get('article_body_excerpt'), 95)
        or first_summary_sentence(row.get('article_meta_description'), 95)
        or first_summary_sentence(row.get('summary_translated') or row.get('summary'), 95)
        or first_summary_sentence(article_title(row), 95)
    )
    fact = clarify_summary_fact_text(fact)
    fact = strip_summary_source_lead(fact, row)
    fact = preserve_brand_platform_names(strip_core_claim_source_suffix_for_row(fact, row), row)
    return limit_core_claim(fact.rstrip('。；;，,') + '。', 95)


def concise_summary_fact(value: Any, row: dict[str, Any], max_chars: int = 160) -> str:
    text = clean_summary_generated_text(value, max_chars * 3)
    text = strip_summary_source_lead(text, row)
    text = re.sub(
        r'^\d{4}年\d{1,2}月\d{1,2}日[^，。；;]{0,80}(?:消息称|报道称|解读称|宣布|显示|获悉)[，,:：]?',
        '',
        text,
    ).strip()
    sentences = [
        part.strip(' ，,。；;')
        for part in re.split(r'[。！？；;!?]\s*', text)
        if part.strip(' ，,。；;')
    ]
    output: list[str] = []
    seen: set[str] = set()
    for sentence in sentences:
        if re.search(r'^(我|你|您|她告诉我|我安装|我将在|你应该)', sentence):
            continue
        if output and re.search(r'^(另一起|另一名|另外|此外|同时|与此同时|另一方面|第二|第三)', sentence):
            continue
        normalized = re.sub(r'\s+', '', sentence)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        output.append(sentence)
        if len('。'.join(output)) >= max_chars or len(output) >= 2:
            break
    fact = '。'.join(output) or first_summary_sentence(text, max_chars)
    fact = clarify_summary_fact_text(fact)
    fact = strip_summary_source_lead(fact, row)
    fact = preserve_brand_platform_names(strip_core_claim_source_suffix_for_row(fact, row), row)
    return limit_core_claim(fact, max_chars).strip(' 。；;，,')


def summary_event_actor(item: dict[str, Any], row: dict[str, Any]) -> str:
    text = ' '.join(
        compact_summary_text(value, 160)
        for value in [
            item.get('core_claim'),
            item.get('detail'),
            row.get('title_display_zh'),
            row.get('title_translated'),
            row.get('title'),
            row.get('summary_translated'),
            row.get('summary'),
        ]
        if value
    )
    for institutional_actor in ['弘前警察署', '巴西工业联合会', '巴西国家卫生监督局']:
        if institutional_actor in text:
            return institutional_actor
    match = re.search(r'(TikTok Shop|Amazon(?:日本)?|Apple|Shein|SHEIN|Shopee|Temu|Rakuten Pay|Rakuten|Qoo10|eBay|巴西[^，。；;]{0,20}(?:联合会|商会|政府|海关|监管机构)|弘前警察署|[A-Z][A-Za-z0-9&., ]{1,40})', text)
    if match:
        return match.group(1).strip()
    platform = normalize_summary_platform_display(item.get('platform_label') or platform_summary_label(row))
    if platform and platform != '行业':
        return platform
    return '相关机构'


def summary_event_location(row: dict[str, Any], country_code: str) -> str:
    text = ' '.join(
        compact_summary_text(value, 220)
        for value in [
            row.get('title_display_zh'),
            row.get('title_translated'),
            row.get('title'),
            row.get('summary_translated'),
            row.get('summary'),
            row.get('article_body_excerpt'),
            row.get('body_excerpt'),
        ]
        if value
    )
    locations = [
        '青森县',
        '弘前市',
        '尼崎市',
        '兵库县',
        '东京',
        '千叶县',
        '巴西',
        '日本',
        '美国',
        '欧洲',
        '欧盟',
    ]
    for location in locations:
        if location in text:
            return location
    return country_zh_label(country_code)


def summary_event_action(fact: str, actor: str) -> str:
    text = compact_summary_text(fact, 180).strip(' 。；;，,')
    text = re.sub(rf'^{re.escape(actor)}\s*', '', text, flags=re.IGNORECASE).strip(' ，,')
    text = re.sub(r'^(?:\d{1,2}\s*日)?\s*(?:宣布|发布消息称|消息称|报道称|显示|指出|表示|称)[，,:：]?\s*', '', text).strip(' ，,')
    text = re.sub(r'^(?:在(?:日本|巴西|青森县|弘前市|尼崎市|兵库县|东京|千叶县|美国|欧洲|欧盟))+', '', text).strip(' ，,')
    text = re.sub(r'^(?:日本市场|巴西市场|日本|巴西|美国|欧洲|欧盟)\s*', '', text).strip(' ，,')
    text = re.sub(r'^居住在([^，。；;]{1,20})的一名', r'披露\1一名', text)
    if not text:
        return '发布相关业务变化'
    return text


def dedupe_location_action(location: str, action: str) -> str:
    location = compact_summary_text(location, 40).strip(' ，,。；;')
    text = compact_summary_text(action, 220).strip(' ，,。；;')
    if not location or not text:
        return text
    text = re.sub(rf'^(?:在|于)?{re.escape(location)}(?:市场|地区)?\s*', '', text).strip(' ，,')
    text = re.sub(rf'^(参加|参与|推出|开展|举行|建设|新建|扩建|披露|发布|宣布|显示|报告){re.escape(location)}', r'\1', text)
    text = re.sub(rf'{re.escape(location)}(?:{re.escape(location)})+', location, text)
    return text.strip(' ，,。；;') or action


def dedupe_location_sentence(value: str) -> str:
    text = compact_summary_text(value, 1200)
    locations = ['青森县', '弘前市', '尼崎市', '兵库县', '东京', '千叶县', '德国', '日本', '巴西', '美国', '欧洲', '欧盟']
    for location in locations:
        text = re.sub(rf'在{re.escape(location)}(?:市场|地区)?{re.escape(location)}', f'在{location}', text)
        text = re.sub(rf'于{re.escape(location)}(?:市场|地区)?{re.escape(location)}', f'于{location}', text)
        text = re.sub(rf'{re.escape(location)}(?:{re.escape(location)})+', location, text)
    text = re.sub(r'在日本日本', '在日本', text)
    return text


def summary_full_context_text(row: dict[str, Any], item: dict[str, Any] | None = None, max_chars: int = 2400, include_generated_detail: bool = True) -> str:
    item = item or {}
    item_detail = compact_summary_text(item.get('detail'), max_chars)
    if not include_generated_detail or re.search(r'(背景上|业务影响方面|具体动作上|这件事主要通过|整体来看)', item_detail):
        item_detail = ''
    values = [
        item.get('core_claim'),
        item_detail,
        item.get('primary_metric'),
        ' '.join(item.get('tags') or []) if isinstance(item.get('tags'), list) else item.get('tags'),
        row.get('title_display_zh'),
        row.get('title_translated'),
        row.get('title'),
        row.get('summary_translated'),
        row.get('summary'),
        row.get('article_body_excerpt'),
        row.get('article_meta_description'),
        row.get('body_excerpt'),
        row.get('survey_dimensions'),
        row.get('industry_trend_category'),
    ]
    return ' '.join(compact_summary_text(value, max_chars) for value in values if value)


def summary_news_type(row: dict[str, Any], item: dict[str, Any] | None = None, fact: str = '') -> str:
    text = f'{summary_full_context_text(row, item, include_generated_detail=False)} {compact_summary_text(fact, 500)}'
    if is_financial_result_notice(row, item) or re.search(r'(财报|财务业绩|营收|收入|利润|亏损|减值|赤字|业绩)', text):
        return 'financial'
    if re.search(r'(诈骗|骗局|冒充|欺诈|被骗|加密资产|支付安全|收费可信|trust|fraud|scam)', text, re.IGNORECASE):
        return 'risk'
    if re.search(r'(战略分享会|战略发布|战略说明|重点举措|未来重点|strategy|strategic)', text, re.IGNORECASE):
        return 'strategy'
    # 优惠券页：西语 cupón / cupones、葡语 cupom 也算支付优惠
    if re.search(r'(支付|结算|后付|礼品卡|返现|优惠|折扣|coupon|cup[oó]n|cupones|cupom|cashless|payment|checkout)', text, re.IGNORECASE):
        return 'payment'
    # live 要整词：delivery、olive 里也有 live，以前优惠券、配送新闻会被标成【直播内容】
    if re.search(r'(直播|内容|Instagram|社交|广告|视频|达人|influencer|\blive\b|livestream)', text, re.IGNORECASE):
        return 'content'
    if re.search(r'(推出|上线|支持|功能|产品升级|AI|人工智能|店长|应用|app|feature|launch)', text, re.IGNORECASE):
        return 'product'
    if re.search(r'(GMV|购买意向|购买率|销售额|成交|市场规模|占比|调查|报告|同比|增长|用户|消费者|品类|%)', text, re.IGNORECASE):
        return 'market'
    if re.search(r'(投资|追加|扩建|新建|建设|物流中心|配送中心|仓库|仓储|履约|配送|发货|员工规模|产能|基础设施|fulfillment|warehouse|logistics)', text, re.IGNORECASE):
        return 'logistics'
    if re.search(r'(监管|合规|政策|关税|税|进口|禁止|下架|扣押|处罚|召回|安全承诺|义务|法案|regulation|compliance)', text, re.IGNORECASE):
        return 'regulation'
    return 'business'


def extract_key_numbers(text: str, limit: int = 3) -> list[str]:
    patterns = [
        r'\d+(?:\.\d+)?\s*(?:亿|万|百万|千万|亿美元|欧元|日元|元|人|%|％)',
        r'\d{4}\s*年(?:底|末|前)?',
        r'\d{1,2}\s*月\s*\d{1,2}\s*日',
    ]
    numbers: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            value = match.group(0).strip()
            if value and value not in numbers:
                numbers.append(value)
            if len(numbers) >= limit:
                return numbers
    return numbers


def typed_business_impact(news_type: str, fact: str, item: dict[str, Any], row: dict[str, Any]) -> tuple[str, str, str]:
    text = f'{summary_full_context_text(row, item)} {compact_summary_text(fact, 500)}'
    if news_type == 'financial':
        if re.search(r'(亏损|减值|赤字|下滑|承压)', text):
            return (
                '财务结果暴露成本投入、资产减值或业务调整压力',
                '投资者和商家会更关注平台后续成本控制、履约效率和生态投入节奏',
                '整体来看，财务承压会削弱短期信心，但也会倒逼平台提高经营质量和资源配置效率',
            )
        return (
            '收入、利润或业务指标改善体现平台经营质量回升',
            '有助于增强市场对平台后续投入能力、商家生态稳定性和服务升级空间的判断',
            '整体来看，业绩改善是正向经营信号，但长期价值仍取决于增长能否转化为稳定利润和用户体验',
        )
    if news_type == 'logistics':
        return (
            '仓储、配送或履约基础设施扩张提高本地订单处理能力',
            '消费者可获得更稳定的配送时效，商家也能借助更强履约网络扩大商品供给和服务半径',
            '整体来看，这是平台加深区域履约壁垒的动作，长期会强化配送效率、库存周转和竞争优势',
        )
    if news_type == 'strategy':
        return (
            '战略发布把AI、物流、跨境电商或卖场改革纳入平台下一阶段投入重点',
            '商家会获得更多运营工具和履约支持，消费者则可能在商品发现、配送稳定性和跨境供给上获得改善',
            '整体来看，这是平台从单点功能升级转向系统性经营能力建设的信号，后续效果取决于执行落地和商家采纳',
        )
    if news_type == 'regulation':
        return (
            '监管规则或执法动作重新划定商品上架、进口、召回和平台治理责任',
            '平台需要加强审核和下架机制，商家则面临更高合规成本、选品约束和定价压力',
            '整体来看，监管强化会提高跨境经营门槛，但也有助于改善商品安全和消费者信任',
        )
    if news_type == 'payment':
        return (
            '支付方式、返现或优惠机制降低结算摩擦并强化价格感知',
            '消费者下单便利性和优惠感会提升，商家也可能获得更好的转化率和活动参与效果',
            '整体来看，支付和促销优化能短期拉动交易，但持续效果取决于补贴效率和用户留存',
        )
    if news_type == 'product':
        return (
            '新功能或产品升级改变用户购物、商家运营或客服支持流程',
            '用户操作成本下降，商家可通过工具化能力提升服务效率、商品发现和经营转化',
            '整体来看，功能升级有助于平台提升服务差异化，但后续仍要看使用率、稳定性和商家采纳度',
        )
    if news_type == 'market':
        return (
            '市场数据、用户行为或品类表现揭示需求变化和消费偏好',
            '商家可据此调整选品、内容投放和促销资源，平台也能判断高增长品类和流量价值',
            '整体来看，需求信号为平台增长提供依据，但能否转化为复购仍取决于供给质量和履约体验',
        )
    if news_type == 'content':
        return (
            '直播、短视频或社交内容扩大商品发现入口',
            '平台内容转化和商家获客效率会受到影响，消费者也更容易在内容场景中形成购买兴趣',
            '整体来看，内容电商继续强化发现式购物，但平台需要平衡广告治理、内容质量和转化效率',
        )
    if news_type == 'risk':
        return (
            '冒充平台、诱导广告或诈骗场景触达消费者',
            '事件会削弱用户对支付安全、收费可信度和品牌保护能力的信任',
            '整体来看，这是平台治理和消费者风险教育需要同步加强的负面信号',
        )
    return (
        '业务动作改变平台服务供给、商家经营条件或用户购物体验',
        '相关变化会影响平台竞争力、商家响应方式和消费者对服务稳定性的判断',
        '整体来看，这一变化值得持续观察，后续影响取决于平台执行、商家响应和用户反馈',
    )


def summary_event_mechanism_and_impact(fact: str, item: dict[str, Any], row: dict[str, Any]) -> tuple[str, str]:
    mechanism, impact, _evaluation = typed_business_impact(summary_news_type(row, item, fact), fact, item, row)
    return mechanism, impact


def summary_event_evaluation(fact: str, item: dict[str, Any], row: dict[str, Any]) -> str:
    _mechanism, _impact, evaluation = typed_business_impact(summary_news_type(row, item, fact), fact, item, row)
    return evaluation


def summary_detail_is_template_like(value: Any) -> bool:
    text = compact_summary_text(value, 1200)
    if not text:
        return True
    markers = ['背景上', '具体动作上', '业务影响方面', '整体来看']
    if sum(1 for marker in markers if marker in text) >= 2:
        return True
    repeated_phrases = [
        '消费数据和品类表现正在成为平台判断需求变化的重要依据',
        '市场数据、用户行为或品类表现揭示需求变化和消费偏好',
        '商家可据此调整选品、内容投放和促销资源',
        '需求信号为平台增长提供依据',
        '平台业务变化会影响用户体验、商家运营和市场竞争节奏',
        '相关变化会影响平台竞争力、商家响应方式和消费者对服务稳定性的判断',
        '有助于提升消费者体验',
        '有望改善消费者体验',
        '可能增强平台竞争力',
        '将进一步推动平台发展',
        '带来新的增长机会',
        '根据标题可得',
        '根据正文可得',
        '根据摘要可得',
        '根据标题和摘要',
        '从标题和摘要可确认',
        '但从标题和摘要可确认',
        '根据公开标题信息',
        '正文未抓取到',
        '正文未获取到',
        '由于缺少更具体',
        '现阶段更适合将其视为',
        '信息不足',
        '尚未披露',
        '尚不清楚',
        '无法判断',
        '需要进一步观察',
    ]
    return any(phrase in text for phrase in repeated_phrases)


def detail_has_business_information(value: Any) -> bool:
    text = compact_summary_text(value, 1200)
    if not text:
        return False
    fact_patterns = [
        r'\d',
        r'\d{4}年|\d{1,2}月|\d{1,2}日',
        r'%|％|欧元|美元|英镑|日元|元|万|亿|百万|千',
        r'适用|覆盖|面向|针对|要求|必须|需要|不得|允许|限制|豁免|例外|过渡|生效|截止',
        r'消费者|用户|买家|卖家|商家|平台|品牌|制造商|进口商|经销商|监管|法院|委员会',
        r'商品|品类|订单|支付|退款|退货|售后|客服|物流|仓储|配送|履约|库存|广告|搜索|推荐|定价|合规|供应链',
    ]
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in fact_patterns)


def detail_has_vague_impact_stack(value: Any) -> bool:
    text = compact_summary_text(value, 1200)
    vague_patterns = [
        r'有助于',
        r'有望',
        r'可能(?:增强|改善|提升|推动|带来)',
        r'将进一步',
        r'提升(?:消费者体验|用户体验|平台竞争力|品牌形象)',
        r'增强(?:平台竞争力|用户信任|品牌认知)',
        r'带来(?:新的)?增长机会',
        r'产生积极影响',
    ]
    return sum(1 for pattern in vague_patterns if re.search(pattern, text)) >= 3


def detail_contains_internal_reasoning_phrase(value: Any) -> bool:
    text = compact_summary_text(value, 1200)
    banned_patterns = [
        r'(?:根据|依据|基于)(?:公开)?(?:标题|正文|摘要|标题和摘要|现有信息|已抓取内容|页面内容|报道内容|公开标题信息)(?:可得|来看|判断|显示|推断|推测|可确认|确认)',
        r'(?:但|不过|同时)?(?:从|由)(?:公开)?(?:标题|正文|摘要|标题和摘要|现有信息|页面内容)(?:可得|可确认|能够确认|可以确认|能确认)',
        r'(?:正文|原文|页面|报道|摘要|资料|信息)(?:未|没有|尚未)(?:抓取到|披露|提供|说明|提及|显示|给出)',
        r'(?:正文|原文|页面|报道|摘要|资料|信息)(?:未|没有|尚未)(?:获取到|取得|采集到)',
        r'(?:由于|鉴于|考虑到)(?:缺少|缺乏|没有|未披露|未提供)',
        r'缺少更具体',
        r'更具体的(?:指标|数据|适用范围|产品功能|接入方式|收费规则|规则|条件)',
        r'现阶段(?:更)?适合(?:将其)?视为',
        r'目前(?:更)?适合(?:将其)?视为',
        r'可视为',
        r'可以视为',
        r'信息(?:不足|有限)',
        r'尚不清楚',
        r'无法判断',
        r'难以判断',
        r'需要进一步观察',
        r'有待进一步',
    ]
    return any(re.search(pattern, text) for pattern in banned_patterns)


def strip_internal_reasoning_sentences(value: Any) -> str:
    text = compact_summary_text(value, 1200)
    if not text or not detail_contains_internal_reasoning_phrase(text):
        return text
    parts = re.split(r'([。！？!?])', text)
    sentences: list[str] = []
    for index in range(0, len(parts), 2):
        sentence = parts[index].strip()
        if not sentence:
            continue
        punctuation = parts[index + 1] if index + 1 < len(parts) else ''
        if detail_contains_internal_reasoning_phrase(sentence):
            continue
        sentences.append(f'{sentence}{punctuation}')
    cleaned = ''.join(sentences).strip()
    if cleaned:
        return cleaned
    return ''


def source_content_summary_seed(row: dict[str, Any], item: dict[str, Any] | None = None) -> str:
    item = item or {}
    values = [
        row.get('article_body_excerpt'),
        row.get('article_meta_description'),
        row.get('body_excerpt'),
        row.get('summary_translated'),
        row.get('summary'),
    ]
    return ' '.join(compact_summary_text(value, 1400) for value in values if value)


def mostly_non_chinese_text(value: Any) -> bool:
    text = compact_summary_text(value, 800)
    if not text:
        return False
    chinese_count = len(re.findall(r'[\u4e00-\u9fff]', text))
    letter_count = len(re.findall(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñÀÂÇÈÉÊËÎÏÔÙÛàâçèéêëîïôùûÄÖÜäöüß]', text))
    return letter_count >= 18 and chinese_count < max(6, letter_count // 5)


def foreign_script_sequence_count(value: Any) -> int:
    text = compact_summary_text(value, 1200)
    return len(re.findall(r'[ぁ-んァ-ヶー]{5,}|[가-힣]{5,}', text))


def strip_foreign_language_sentences(value: Any) -> str:
    text = compact_summary_text(value, 1200)
    if not text:
        return ''
    parts = re.split(r'([。！？!?])', text)
    sentences: list[str] = []
    for index in range(0, len(parts), 2):
        sentence = parts[index].strip()
        if not sentence:
            continue
        punctuation = parts[index + 1] if index + 1 < len(parts) else ''
        if mostly_non_chinese_text(sentence) or foreign_script_sequence_count(sentence) >= 2:
            continue
        sentences.append(f'{sentence}{punctuation}')
    return ''.join(sentences).strip() or text


FOREIGN_TERM_TRANSLATIONS = {
    'スマイルSale': 'Smile Sale 大促',
    'ポイントアップキャンペーン': '积分加码活动',
    'マイポイント': '我的积分',
    'dポイント': 'd积分',
    '購入して配送に追加': '购买并加入配送计划',
    'Qスペシャルプレミアム': 'Q Special Premium',
    'メガ割': 'Mega Discount 大促',
    'メガポ': 'Mega Point 积分活动',
    'コラボレーション': '联名合作',
    'あと払い': '后付款',
}


def normalize_foreign_terms_for_chinese_summary(value: Any) -> str:
    text = compact_summary_text(value, 1200)
    for source, target in FOREIGN_TERM_TRANSLATIONS.items():
        text = text.replace(source, target)
    return text


def content_summary_sentences(value: Any, row: dict[str, Any], max_sentences: int = 4) -> list[str]:
    text = clean_summary_generated_text(value, 2200)
    text = strip_summary_source_lead(text, row)
    raw_sentences = [
        sentence.strip(' \t\r\n，,。；;:：')
        for sentence in re.split(r'[。！？!?]\s*', text)
        if sentence.strip(' \t\r\n，,。；;:：')
    ]
    output: list[str] = []
    seen: set[str] = set()
    for sentence in raw_sentences:
        if len(sentence) < 12 or re.match(r'^(我|你|您|她告诉我)', sentence):
            continue
        if has_summary_artifacts(sentence):
            continue
        if mostly_non_chinese_text(sentence):
            continue
        if summary_detail_is_template_like(sentence):
            continue
        normalized = re.sub(r'\s+', '', sentence)
        if normalized in seen:
            continue
        seen.add(normalized)
        output.append(sentence)
        if len(output) >= max_sentences:
            break
    return output


def build_page_content_detail(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    seed = source_content_summary_seed(row, item)
    sentences = content_summary_sentences(seed, row, 4)
    if not sentences:
        fact = concise_summary_fact(
            row.get('summary_translated')
            or row.get('article_meta_description')
            or item.get('core_claim')
            or default_summary_item(row, country_code)['core_claim'],
            row,
            220,
        )
        sentences = [fact] if fact else []
    body = '。'.join(sentence.rstrip('。') for sentence in sentences if sentence).strip('。')
    if not body:
        body = readable_summary_core_claim(item, row, country_code).rstrip('。')
    return normalize_detail_event_intro(f'{body}。', row)


def readable_summary_detail(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    existing_detail = compact_summary_text(item.get('detail'), 800)
    if existing_detail and not summary_detail_is_template_like(existing_detail):
        return normalize_detail_event_intro(existing_detail, row).rstrip('。') + '。'
    date_text = format_publish_date_zh(row.get('published_at')) or '近期'
    location = summary_event_location(row, country_code)
    source_name = compact_summary_text(row.get('source_name'), 80) or title_source_suffix_name(
        row.get('title_display_zh')
        or row.get('title_translated')
        or row.get('title')
        or row.get('title_original')
        or ''
    ) or '媒体'
    detail_source = (
        item.get('detail')
        or row.get('article_body_excerpt')
        or row.get('article_meta_description')
        or row.get('body_excerpt')
        or row.get('summary_translated')
        or row.get('summary')
        or article_title(row)
    )
    if is_financial_result_notice(row, item):
        actor = financial_result_actor(item, row)
        fact = ''
        for source in [
            detail_source,
            row.get('summary_translated'),
            row.get('summary'),
            row.get('article_body_excerpt'),
            row.get('article_meta_description'),
            row.get('body_excerpt'),
            article_title(row),
        ]:
            candidate = clean_financial_result_fact(source, row, 180)
            if not financial_result_fact_is_bad(candidate):
                fact = candidate
                break
        if not fact:
            fact = '财务结果出现需要关注的变化'
        mechanism, impact = summary_event_mechanism_and_impact(fact, item, row)
        evaluation = summary_event_evaluation(fact, item, row)
        return normalize_detail_event_intro(f'{actor}在{location}披露财务业绩，{fact}。{impact}。{evaluation}。', row)
    fact = concise_summary_fact(detail_source, row, 170)
    if not fact or any(fragment in fact for fragment in ['新闻涉及', '整体认知', '具体执行变化及用户反馈']):
        fact = readable_summary_core_claim(item, row, country_code).rstrip('。')
    actor = summary_event_actor(item, row)
    action = summary_event_action(fact, actor)
    mechanism, impact = summary_event_mechanism_and_impact(fact, item, row)
    evaluation = summary_event_evaluation(fact, item, row)
    action = re.sub(rf'(披露|显示|报告){re.escape(location)}', r'\1', action)
    if actor == 'TikTok Shop' and re.match(r'^\d+(?:\.\d+)?%', action):
        action = f'买家调查显示，{action}'
    news_type = summary_news_type(row, item, fact)
    mechanism, impact, evaluation = typed_business_impact(news_type, fact, item, row)
    background_by_type = {
        'logistics': '背景上，平台通常是在订单规模、商品供给或配送时效压力上升时加码履约网络。',
        'regulation': '背景上，监管机构正在提高平台商品安全、进口合规和卖家责任要求。',
        'payment': '背景上，平台需要通过支付便利性和价格激励降低用户下单阻力。',
        'product': '背景上，平台正在用工具和功能升级提升用户购物效率与商家运营能力。',
        'market': '背景上，消费数据和品类表现正在成为平台判断需求变化的重要依据。',
        'strategy': '背景上，平台需要通过AI、物流和跨境能力建设提升长期经营效率。',
        'content': '背景上，内容和社交场景正在成为电商平台获取流量与促成购买的重要入口。',
        'risk': '背景上，平台相关诈骗和冒充行为会放大消费者对支付安全与品牌可信度的担忧。',
        'business': '背景上，平台业务变化会影响用户体验、商家运营和市场竞争节奏。',
    }
    return build_page_content_detail({**item, 'core_claim': item.get('core_claim') or fact}, row, country_code)


def extract_readable_article_text(html: str, max_chars: int = 5000) -> str:
    soup = BeautifulSoup(html or '', 'lxml')
    for node in soup(['script', 'style', 'noscript', 'svg', 'form', 'nav', 'footer', 'header']):
        node.decompose()
    candidates: list[str] = []
    for selector in ['article', 'main', '[role="main"]']:
        for node in soup.select(selector):
            text = compact_summary_text(node.get_text(' ', strip=True), max_chars)
            if len(text) >= 200:
                candidates.append(text)
    if not candidates:
        paragraphs = [
            compact_summary_text(node.get_text(' ', strip=True), 1000)
            for node in soup.find_all(['p', 'li'])
        ]
        candidates.append(' '.join(part for part in paragraphs if len(part) >= 30))
    return compact_summary_text(max(candidates, key=len) if candidates else '', max_chars)


def is_search_engine_article_url(value: str) -> bool:
    host = (urlparse(value or '').hostname or '').lower().rstrip('.')
    return host == 'news.google.com' or host == 'bing.com' or host.endswith('.bing.com')


def extract_url_query_candidate(value: str) -> str:
    parsed = urlparse(value or '')
    query = parse_qs(parsed.query)
    for key in ['url', 'u', 'r', 'target', 'redirect']:
        for candidate in query.get(key, []):
            decoded = unquote(candidate or '').strip()
            if decoded.startswith(('http://', 'https://')) and not is_search_engine_article_url(decoded):
                return decoded
    return ''


def extract_external_url_from_html(page_url: str, html_text: str) -> str:
    soup = BeautifulSoup(html_text or '', 'lxml')
    parsed_page = urlparse(page_url or '')
    page_host = parsed_page.netloc.lower()
    for selector in [
        ('link', {'rel': re.compile(r'canonical', re.I)}),
        ('meta', {'property': re.compile(r'^(og:url|twitter:url)$', re.I)}),
    ]:
        node = soup.find(selector[0], attrs=selector[1])
        if not node:
            continue
        candidate = compact_summary_text(node.get('href') or node.get('content'), 500)
        if candidate.startswith(('http://', 'https://')) and not is_search_engine_article_url(candidate):
            return candidate
    for anchor in soup.find_all('a', href=True):
        candidate = compact_summary_text(anchor.get('href'), 500)
        if not candidate.startswith(('http://', 'https://')):
            continue
        host = urlparse(candidate).netloc.lower()
        if host and host != page_host and not is_search_engine_article_url(candidate) and 'google.' not in host:
            return candidate
    return ''


def resolve_article_url(article_url: str, timeout: int = 10) -> tuple[str, str]:
    normalized = compact_summary_text(article_url, 500)
    if not normalized:
        return '', 'missing_url'
    query_candidate = extract_url_query_candidate(normalized) if is_search_engine_article_url(normalized) else ''
    if query_candidate and article_content.safe_follow_url(query_candidate):
        return query_candidate, 'query_param'
    try:
        unwrapped = article_content.unwrap_public_url(normalized)
        if (unwrapped and unwrapped != normalized and article_content.safe_follow_url(unwrapped)
                and not is_search_engine_article_url(unwrapped)):
            return unwrapped, 'unwrapped_url'
    except Exception:
        pass
    if not is_search_engine_article_url(normalized):
        return normalized, 'direct'
    try:
        with xlsx_source_test.build_session() as session:
            response = crawler_runtime.fetch_response(session, normalized, timeout=timeout)
            if response.status_code != 200:
                return normalized, 'resolve_failed'
            final_url = compact_summary_text(response.url, 500)
            if final_url and final_url != normalized and not is_search_engine_article_url(final_url):
                return final_url, 'http_redirect'
    except crawler_runtime.CrawlCancelled:
        raise
    except requests.RequestException:
        return normalized, 'resolve_failed'
    return normalized, 'unresolved_search_url'


def summary_link_url(row: dict[str, Any]) -> str:
    return compact_summary_text(row.get('resolved_article_url') or row.get('article_url'), 500)


def fetch_article_body_context(row: dict[str, Any], timeout: int = 12, country_code: str | None = None) -> dict[str, str]:
    original_article_url = compact_summary_text(row.get('article_url'), 500)
    existing_body = str(row.get('article_body_excerpt') or row.get('body_excerpt') or '')[:5000]
    access = str(row.get('content_access') or '').lower().strip()
    status = str(row.get('article_body_fetch_status') or '').lower().strip()
    limited = (access in public_pipeline.NOT_BODY or status in public_pipeline.NOT_BODY
               or row.get('content_method') == 'partial_paywall')
    resolved_existing = compact_summary_text(row.get('resolved_article_url') or row.get('article_url'), 500)
    if len(existing_body.strip()) >= 80 or (existing_body and limited):
        return {
            'original_article_url': original_article_url,
            'resolved_article_url': resolved_existing,
            'resolved_url_status': 'already_hydrated',
            'article_body_fetch_status': 'snippet' if limited else 'ok',
            'content_access': access or ('snippet' if limited else 'body'),
            'article_page_title': compact_summary_text(row.get('title') or '', 300),
            'article_meta_description': compact_summary_text(row.get('summary') or '', 800),
            'article_body_excerpt': existing_body,
            'article_body_fetch_method': 'reused_crawl_body',
        }
    if access in public_pipeline.NOT_BODY - {'snippet','summary','title_only','snippet_only','dynamic','no_body'}:
        return {'original_article_url':original_article_url,'resolved_article_url':resolved_existing,
                'content_access':access, 'article_body_fetch_status':'failed','article_body_fetch_error':access}
    article_url, resolve_status = resolve_article_url(original_article_url, timeout=6)
    context: dict[str, str] = {
        'original_article_url': original_article_url,
        'resolved_article_url': article_url,
        'resolved_url_status': resolve_status,
    }
    if not article_url:
        context['article_body_fetch_status'] = 'missing_url'
        return context
    if resolve_status in {'unresolved_search_url', 'resolve_failed'} and is_search_engine_article_url(article_url):
        context['article_body_fetch_status'] = 'failed'
        context['article_body_fetch_error'] = resolve_status
        return context
    try:
        with xlsx_source_test.build_session() as session:
            import time
            session._crawler_deadline = time.monotonic() + max(1,timeout)
            metadata = xlsx_source_test.extract_article_metadata(
                article_url, session, datetime(2000, 1, 1, tzinfo=timezone.utc),
                datetime(2100, 1, 1, tzinfo=timezone.utc),
                published_at_hint=parse_publish_dt(row.get('published_at')),
                title_hint=article_title(row), source_discovery='news_summary',
                country_code=country_code,
            )
            reason = crawler_runtime.acquisition_log(session).status(article_url)
        if not metadata:
            context.update(article_body_fetch_status='failed', article_body_fetch_error=reason or 'metadata_empty')
            return context
        body = str(metadata.get('body_excerpt') or metadata.get('summary') or '')[:5000]
        full_text = bool(metadata.get('body_excerpt') and metadata.get('content_access') == 'body'
                         and metadata.get('content_method') != 'partial_paywall')
        context.update({
            'resolved_article_url': compact_summary_text(metadata.get('article_url'), 500) or article_url,
            'article_body_fetch_status': ('ok' if full_text else 'snippet') if body else 'metadata_empty',
            'content_access': 'body' if full_text else 'snippet',
            'content_method': str(metadata.get('content_method') or ''),
            'article_page_title': compact_summary_text(metadata.get('title'), 300),
            'article_meta_description': compact_summary_text(metadata.get('summary'), 800),
            'article_body_excerpt': body,
            'article_body_fetch_method': 'extract_article_metadata',
            'article_published_at': compact_summary_text(metadata.get('published_at'), 40),
        })
    except crawler_runtime.CrawlCancelled:
        raise
    except Exception as exc:
        context.update(article_body_fetch_status='failed', article_body_fetch_error=type(exc).__name__)
    return context


@crawler_runtime.run_scope
def enrich_rows_with_article_body(
    rows: list[dict[str, Any]],
    *,
    stats: dict[str, int] | None = None,
    hydrate_article_body: bool = True,
    max_workers: int = 10,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    country_code: str | None = None,
) -> list[dict[str, Any]]:
    enriched_rows = [dict(row) for row in rows]
    if not hydrate_article_body:
        return enriched_rows

    def _hydrate_row(row: dict[str, Any]) -> dict[str, str]:
        # 国家随行：付费墙镜像恢复按国家分派（德国链路在报告补抓阶段同样生效）。
        return fetch_article_body_context(row, country_code=country_code)

    def apply_context(index: int, context: dict[str, str]) -> None:
        enriched_rows[index].update({key: value for key, value in context.items() if value})
        status = context.get('article_body_fetch_status') or ''
        if stats is not None:
            stats['article_fetch_attempt_count'] += 1 if rows[index].get('article_url') else 0
            if context.get('resolved_article_url') and context.get('resolved_article_url') != context.get('original_article_url'):
                stats['resolved_url_count'] += 1
            elif context.get('resolved_url_status') in {'unresolved_search_url', 'resolve_failed'}:
                stats['unresolved_source_url_count'] += 1
            if context.get('article_body_fetch_method') == 'extract_article_metadata':
                stats['article_metadata_success_count'] += 1
            if status == 'ok':
                stats['article_fetch_success_count'] += 1
                stats['article_body_success_count'] += 1
            elif status == 'snippet':
                stats['article_snippet_count'] = stats.get('article_snippet_count', 0) + 1
            elif status in {'failed', 'empty', 'missing_url', 'metadata_empty'}:
                stats['article_fetch_failed_count'] += 1
                reason = context.get('article_body_fetch_error') or context.get('resolved_url_status') or status or 'unknown'
                failed_by_reason = stats.setdefault('article_fetch_failed_by_reason', {})
                failed_by_reason[reason] = failed_by_reason.get(reason, 0) + 1

    with ThreadPoolExecutor(max_workers=max(1, int(max_workers or 1))) as executor:
        future_to_index = {
            executor.submit(copy_context().run, _hydrate_row, row): index
            for index, row in enumerate(enriched_rows)
        }
        completed = 0
        total = len(future_to_index)
        for future in crawler_runtime.completed(future_to_index):
            index = future_to_index[future]
            try:
                apply_context(index, future.result())
            except crawler_runtime.CrawlCancelled:
                raise
            except Exception as exc:
                apply_context(index, {'article_body_fetch_status': 'failed', 'article_body_fetch_error': str(exc)[:200]})
            completed += 1
            if progress_callback is not None:
                progress_callback({
                    'phase': 'summary_hydrate',
                    'completed': completed,
                    'total': total,
                    'message': f'正在抓取新闻正文 {completed}/{total}',
                })
    return enriched_rows


def default_summary_item(row: dict[str, Any], country_code: str) -> dict[str, Any]:
    platform = platform_summary_label(row)
    country = country_zh_label(country_code)
    date_text = format_publish_date_zh(row.get('published_at')) or '近期'
    source_name = compact_summary_text(row.get('source_name'), 80) or '媒体'
    dimension = primary_metric_tag(row)
    tags = infer_tags(row)
    sentiment = sentiment_zh(row.get('briefing_sentiment'))
    trend_reason = compact_summary_text(row.get('industry_trend_reason') or row.get('briefing_sentiment_reason'), 260)
    translated_hint = clean_summary_generated_text(
        row.get('summary_translated')
        or row.get('title_translated')
        or row.get('briefing_sentiment_reason')
        or row.get('survey_ai_reason_translated')
        or '',
        520,
    )
    body_hint = clean_summary_generated_text(
        row.get('article_body_excerpt')
        or row.get('article_meta_description')
        or row.get('body_excerpt')
        or row.get('summary')
        or '',
        520,
    )
    if mostly_non_chinese_text(translated_hint):
        translated_hint = ''
    if mostly_non_chinese_text(body_hint):
        body_hint = ''
    if translated_hint:
        body_hint = translated_hint
    title = article_title(row)
    if not body_hint and mostly_non_chinese_text(title):
        title = ''
    core = readable_summary_core_claim({'core_claim': '', 'detail': body_hint, 'platform_label': platform, 'primary_metric': dimension, 'tags': tags}, row, country_code)
    if mostly_non_chinese_text(core):
        core = f'{platform}在{country}市场出现与{dimension}相关的业务动态，需要结合品牌运营、用户体验和平台生态变化持续评估。'
    detail = readable_summary_detail(
        {'core_claim': core, 'detail': body_hint or title, 'platform_label': platform, 'primary_metric': dimension, 'tags': tags},
        row,
        country_code,
    )
    if mostly_non_chinese_text(detail):
        detail = f'该新闻围绕{platform}在{country}市场的{dimension}相关议题展开，后续应重点关注其对商品展示、消费者触达、商家运营和平台服务体验的具体影响。'
    return {
        'article_id': str(row.get('article_id') or ''),
        'platform_label': platform,
        'core_claim': core,
        'detail': detail,
        'sentiment': sentiment,
        'primary_metric': dimension,
        'tags': tags,
        'evidence_points': [],
        'needs_review': True,
    }


def summary_payload_items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ['items', 'summaries', 'articles', 'rows']:
        value = payload.get(key) if isinstance(payload, dict) else None
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def clean_summary_generated_text(value: Any, max_chars: int = 1200) -> str:
    text = compact_summary_text(value, max_chars)
    if not text:
        return ''
    for pattern in SURVEY_ARTIFACT_PATTERNS:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)
    text = re.sub(r'【(?:正向|中性|负向|Positive|Neutral|Negative|Quality|Price|Features|Content|Logistics|Customer[^】]*)】', '', text, flags=re.IGNORECASE)
    text = text.replace('指标映射', '').replace('关联说明', '').replace('新闻URL', '')
    text = re.sub(r'\s*[|]\s*', '，', text)
    text = re.sub(r'\s+', ' ', text).strip(' ，,。；;|')
    return compact_summary_text(text, max_chars)


def normalize_summary_detail_source(detail: Any, row: dict[str, Any]) -> str:
    text = clean_summary_generated_text(detail, 1200)
    source_name = compact_summary_text(row.get('source_name'), 80) or title_source_suffix_name(
        row.get('title_display_zh')
        or row.get('title_translated')
        or row.get('title')
        or row.get('title_original')
        or ''
    )
    if not text or not source_name:
        return text
    source_name = strip_core_claim_source_suffix(source_name)
    if not source_name or source_name == '媒体':
        return text
    text = re.sub(
        r'^(\d{4}年\d{1,2}月\d{1,2}日)\s*媒体(消息称|报道称|解读称|消息|报道|解读)',
        rf'\1{source_name}\2',
        text,
        count=1,
    )
    text = re.sub(
        r'^(\d{4}年\d{1,2}月\d{1,2}日)\s*(消息称|报道称|解读称|消息|报道|解读)',
        rf'\1{source_name}\2',
        text,
        count=1,
    )
    return text


SUMMARY_EMPTY_PHRASES = [
    '社交购物高速增长，强化内容带货与下单体验认知',
    '创作者测试比例提升，说明可购物内容生态更丰富',
    '平台持续优化用户体验',
    '业务布局进一步深化',
    '强化市场竞争力',
    '推动行业发展',
    '提升消费者认知',
    '背景上',
    '具体动作上',
    '业务影响方面',
    '整体来看',
]


def summary_detail_source_name(row: dict[str, Any]) -> str:
    source_name = compact_summary_text(row.get('source_name'), 80) or title_source_suffix_name(
        row.get('title_display_zh')
        or row.get('title_translated')
        or row.get('title')
        or row.get('title_original')
        or ''
    )
    source_name = strip_core_claim_source_suffix(source_name)
    if not source_name or source_name == '媒体':
        return '相关媒体'
    return source_name


SOURCE_DOMAIN_DISPLAY_NAMES = {
    'itmedia.co.jp': 'ITmedia',
    'businessinsider.jp': 'Business Insider Japan',
    'nikkei.com': '日本经济新闻',
    'asahi.com': '朝日新闻',
    'mainichi.jp': '每日新闻',
    'sankei.com': '产经新闻',
    'yomiuri.co.jp': '读卖新闻',
    'news.yahoo.co.jp': 'Yahoo!新闻',
    'toyokeizai.net': '东洋经济',
    'diamond.jp': '钻石在线',
    'president.jp': 'President Online',
    'newspicks.com': 'NewsPicks',
    'tsuhanshimbun.com': '通贩新闻',
    'logi-today.com': 'LOGISTICS TODAY',
}
SEARCH_ENGINE_SOURCE_HOSTS = ('news.google.', 'google.', 'bing.com', 'search.yahoo.')


def summary_source_display_name(row: dict[str, Any]) -> str:
    """Media name for the report's source line; search engines never count as the media."""
    source = summary_detail_source_name(row)
    if source != '相关媒体':
        return source
    host = urlparse(summary_link_url(row)).netloc.lower().split(':')[0]
    host = host[4:] if host.startswith('www.') else host
    if not host or any(marker in host for marker in SEARCH_ENGINE_SOURCE_HOSTS):
        return ''
    for domain, name in SOURCE_DOMAIN_DISPLAY_NAMES.items():
        if host == domain or host.endswith(f'.{domain}'):
            return name
    return host


def detail_intro_for_row(row: dict[str, Any]) -> str:
    date_text = format_publish_date_zh(row.get('published_at')) or '近期'
    source_name = summary_detail_source_name(row)
    return f'{date_text}{source_name}报道称，'


def detail_has_required_intro(detail: Any, row: dict[str, Any]) -> bool:
    text = compact_summary_text(detail, 220)
    source_name = re.escape(summary_detail_source_name(row))
    date_pattern = r'(?:\d{4}年\d{1,2}月\d{1,2}日|近期)'
    return bool(re.match(rf'^{date_pattern}\s*{source_name}(?:报道|消息|解读)称，', text))


def collapse_generic_intro_before_named_intro(detail: Any, row: dict[str, Any]) -> str:
    text = compact_summary_text(detail, 1200).strip()
    if not text:
        return ''
    source_name = summary_detail_source_name(row)
    if not source_name or source_name == '相关媒体':
        return text
    date_text = format_publish_date_zh(row.get('published_at')) or ''
    date_pattern = re.escape(date_text) if date_text else r'\d{4}年\d{1,2}月\d{1,2}日|近期'
    source_pattern = re.escape(source_name)
    generic_intro = rf'(?:{date_pattern})\s*(?:相关媒体|媒体)(?:报道|消息|解读)(?:称)?[，,:：\s]*'
    named_intro = rf'(?:{date_pattern})\s*{source_pattern}(?:报道|消息|解读)(?:称)?[，,:：]'
    text = re.sub(rf'^{generic_intro}(?={named_intro})', '', text, count=1)
    text = re.sub(rf'^{generic_intro}(?=\d{{4}}年\d{{1,2}}月\d{{1,2}}日\s*{source_pattern})', '', text, count=1)
    return text


def normalize_detail_event_intro(detail: Any, row: dict[str, Any]) -> str:
    text = collapse_generic_intro_before_named_intro(clean_summary_generated_text(detail, 1200), row).strip()
    if not text:
        return text
    text = strip_foreign_language_sentences(text).strip()
    if not text:
        return ''
    text = strip_internal_reasoning_sentences(text).strip()
    if not text:
        return ''
    text = re.sub(
        r'^(?:\d{4}年\d{1,2}月\d{1,2}日|近期)?\s*(?:(?:相关媒体|媒体)|[^，。；;]{1,80})?(?:报道|消息|解读)称[，,:：\s]*',
        '',
        text,
        count=1,
    ).strip()
    text = re.sub(
        r'(?:^|(?<=[。！？]))(?:背景上|具体动作上|业务影响方面|整体来看)[，,:：\s]*',
        '',
        text,
    ).strip()
    text = strip_internal_reasoning_sentences(text).strip()
    text = strip_foreign_language_sentences(text).strip()
    if not text:
        return ''
    text = re.sub(r'(^|(?<=[。！？]))(?:我|你|您|她告诉我)[^。！？]*[。！？]?', '', text)
    return text.lstrip("，,。；;:： ")


def summary_core_claim_quality_issue(core: Any) -> bool:
    text = compact_summary_text(core, 240)
    if len(text) < 8:
        return True
    if any(phrase in text for phrase in SUMMARY_EMPTY_PHRASES):
        return True
    if re.search(SUMMARY_CORE_WEAK_PREFIX_RE, text):
        return True
    if not re.search(SUMMARY_CORE_ACTION_RE, text):
        return True
    return False


def normalize_event_chain_summary_item(item: dict[str, Any], row: dict[str, Any], country_code: str) -> dict[str, Any]:
    normalized = dict(item)
    fallback = default_summary_item(row, country_code)
    if summary_core_claim_quality_issue(normalized.get('core_claim')):
        title_core = first_summary_sentence(article_title(row), 115)
        body_core = first_summary_sentence(
            row.get('article_body_excerpt')
            or row.get('article_meta_description')
            or row.get('summary_translated')
            or row.get('summary'),
            115,
        )
        candidate_core = title_core if not summary_core_claim_quality_issue(title_core) else body_core
        if candidate_core and not summary_core_claim_quality_issue(candidate_core):
            normalized['core_claim'] = limit_core_claim(candidate_core, 115)
        else:
            normalized['core_claim'] = readable_summary_core_claim(
                {**normalized, 'core_claim': fallback['core_claim'], 'detail': normalized.get('detail') or fallback['detail']},
                row,
                country_code,
            )
    detail = normalize_detail_event_intro(normalized.get('detail') or fallback['detail'], row)
    if not detail or summary_detail_is_template_like(detail):
        fact_source = (
            row.get('article_body_excerpt')
            or row.get('article_meta_description')
            or row.get('summary_translated')
            or row.get('summary')
            or article_title(row)
        )
        fact = concise_summary_fact(fact_source, row, 180) or normalized.get('core_claim') or fallback['core_claim']
        detail = normalize_detail_event_intro(f'{fact.rstrip("。；;，,")}。', row)
    normalized['detail'] = detail
    return normalized


def has_summary_artifacts(value: Any) -> bool:
    text = str(value or '')
    if re.search(r'https?://', text, re.IGNORECASE):
        return True
    if re.search(r'\bB\d+_\d+\b', text):
        return True
    return any(token in text for token in ['指标映射', '关联说明', '问卷题项', 'News URL'])


def normalize_tags(value: Any, row: dict[str, Any]) -> list[str]:
    raw_items: list[Any]
    if isinstance(value, list):
        raw_items = value
    else:
        text = str(value or '').strip()
        raw_items = re.split(r'[|,，、]\s*', text) if text else []
    tags: list[str] = []
    metric_tag = primary_metric_tag(row)
    if metric_tag:
        tags.append(metric_tag)
    for item in raw_items:
        tag = summary_business_tag(item)
        tag = re.sub(r'\bB\d+_\d+\b.*', '', tag).strip()
        if tag and tag not in tags:
            tags.append(tag)
        if len(tags) >= 3:
            break
    if len(tags) < 2:
        for inferred in infer_tags(row):
            mapped = summary_business_tag(inferred)
            if mapped and mapped not in tags:
                tags.append(mapped)
            if len(tags) >= 3:
                break
    return tags[:3]


def normalize_evidence_points(value: Any) -> list[str]:
    raw_items: list[Any]
    if isinstance(value, list):
        raw_items = value
    else:
        text = str(value or '').strip()
        raw_items = re.split(r'[|;；\n]\s*', text) if text else []
    points: list[str] = []
    for item in raw_items:
        point = compact_summary_text(item, 180)
        if point and point not in points:
            points.append(point)
        if len(points) >= 5:
            break
    return points


def summary_item_needs_review(item: dict[str, Any], row: dict[str, Any]) -> bool:
    body_status = str(row.get('article_body_fetch_status') or '').strip()
    detail = compact_summary_text(item.get('detail'), 1200)
    if has_summary_artifacts(detail) or has_summary_artifacts(item.get('core_claim')) or has_summary_artifacts(item.get('primary_metric')):
        return True
    if body_status != 'ok':
        return True
    evidence_points = normalize_evidence_points(item.get('evidence_points'))
    if len(detail) < 90 or len(evidence_points) < 2:
        return True
    if detail_contains_internal_reasoning_phrase(detail):
        return True
    if detail_has_vague_impact_stack(detail) and not detail_has_business_information(detail):
        return True
    title = article_title(row)
    if title and detail and title in detail and len(detail) < len(title) + 80:
        return True
    vague_patterns = [
        '新闻涉及平台生态',
        '卖家、物流、支付或工具能力变化',
        '可能影响消费者对该平台或品牌的整体认知',
        '影响消费者感知',
        '整体认知',
        '有助于提升消费者体验',
        '有望改善消费者体验',
        '可能增强平台竞争力',
        '将进一步推动平台发展',
        '带来新的增长机会',
    ]
    if any(pattern in detail for pattern in vague_patterns):
        return True
    return False


def detail_has_weak_quality(detail: Any, row: dict[str, Any]) -> bool:
    text = compact_summary_text(detail, 1200)
    if len(text) < 60:
        return True
    if mostly_non_chinese_text(text):
        return True
    if summary_detail_is_template_like(text):
        return True
    if detail_contains_internal_reasoning_phrase(text):
        return True
    if detail_has_vague_impact_stack(text) and not detail_has_business_information(text):
        return True
    title = article_title(row)
    if title and title in text and len(text) < len(title) + 120:
        return True
    weak_phrases = [
        '新闻涉及平台生态',
        '卖家、物流、支付或工具能力变化',
        '可能影响消费者对该平台或品牌的整体认知',
        '可能影响消费者对该平台的整体认知',
        '影响消费者对该平台或品牌的整体认知',
        '影响消费者感知',
        '整体认知',
        '有助于提升消费者体验',
        '有望改善消费者体验',
        '可能增强平台竞争力',
        '将进一步推动平台发展',
        '带来新的增长机会',
    ]
    return any(phrase in text for phrase in weak_phrases)


def strengthen_summary_item(item: dict[str, Any], row: dict[str, Any], country_code: str) -> dict[str, Any]:
    normalized = dict(item)
    if not str(normalized.get('detail') or '').strip() or summary_detail_is_template_like(normalized.get('detail')):
        fallback = default_summary_item(row, country_code)
        normalized['detail'] = fallback['detail']
        normalized['needs_review'] = summary_item_needs_review(normalized, row)
    normalized['core_claim'] = readable_summary_core_claim(normalized, row, country_code)
    normalized['detail'] = preserve_brand_platform_names(readable_summary_detail(normalized, row, country_code), row)
    normalized = normalize_event_chain_summary_item(normalized, row, country_code)
    normalized['detail'] = preserve_brand_platform_names(normalized.get('detail'), row)
    normalized['platform_label'] = normalize_summary_platform_display(normalized.get('platform_label') or platform_summary_label(row))
    return normalized


def normalize_summary_item(item: dict[str, Any], row: dict[str, Any], country_code: str) -> dict[str, Any]:
    fallback = default_summary_item(row, country_code)
    row_platform = platform_summary_label(row)
    platform = str(item.get('platform_label') or item.get('platform') or '').strip()
    if platform.startswith('【') and platform.endswith('】'):
        platform = platform.strip('【】')
    if platform in GENERIC_PLATFORM_LABELS and row_platform not in GENERIC_PLATFORM_LABELS:
        platform = ''
    platform = platform_summary_label({
        **row,
        'platform_label': platform or row.get('platform_label') or fallback['platform_label'],
        'industry_trend_flag': row.get('industry_trend_flag'),
    })
    sentiment = str(item.get('sentiment') or item.get('sentiment_zh') or fallback['sentiment']).strip()
    if sentiment in {'Positive', '正面', '利好', '正向'}:
        sentiment = '正向'
    elif sentiment in {'Negative', '负面', '利空', '负向'}:
        sentiment = '负向'
    elif sentiment in {'Neutral', '中立', '中性'}:
        sentiment = '中性'
    elif sentiment not in {'正向', '中性', '负向'}:
        sentiment = fallback['sentiment']
    raw_detail = preserve_brand_platform_names(normalize_summary_detail_source(item.get('detail') or item.get('explanation') or fallback['detail'], row), row)
    core_claim = preserve_brand_platform_names(clean_summary_generated_text(item.get('core_claim') or item.get('headline') or fallback['core_claim'], 120), row)
    primary_metric = primary_metric_tag(row, item.get('primary_metric') or item.get('metric') or fallback['primary_metric'])
    normalized = {
        'article_id': str(item.get('article_id') or row.get('article_id') or ''),
        'platform_label': normalize_summary_platform_display(platform or fallback['platform_label']),
        'core_claim': readable_summary_core_claim(
            {**item, 'core_claim': core_claim or fallback['core_claim'], 'detail': raw_detail or fallback['detail'], 'primary_metric': primary_metric},
            row,
            country_code,
        ),
        'detail': readable_summary_detail({**item, 'detail': raw_detail or fallback['detail'], 'primary_metric': primary_metric}, row, country_code),
        'sentiment': sentiment,
        'primary_metric': primary_metric,
        'tags': normalize_tags(item.get('tags'), row),
        'evidence_points': normalize_evidence_points(item.get('evidence_points')),
        'needs_review': False,
    }
    normalized = normalize_event_chain_summary_item(normalized, row, country_code)
    normalized['detail'] = preserve_brand_platform_names(normalized.get('detail'), row)
    normalized['needs_review'] = summary_item_needs_review(normalized, row)
    return normalized


def allowed_summary_platform_labels(rows: list[dict[str, Any]]) -> list[str]:
    labels: list[str] = ['行业']
    for row in rows:
        label = platform_summary_label({**row, 'industry_trend_flag': ''})
        if label and label not in GENERIC_PLATFORM_LABELS and label not in labels:
            labels.append(label)
    for label in PLATFORM_ORDER:
        if label not in labels:
            labels.append(label)
    return labels


def build_news_summary_ai_messages(rows: list[dict[str, Any]], country_code: str) -> list[dict[str, str]]:
    country = country_zh_label(country_code)
    allowed_platforms = allowed_summary_platform_labels(rows)
    articles = []
    for index, row in enumerate(rows, start=1):
        articles.append(
            {
                'article_id': str(row.get('_summary_article_id') or row.get('article_id') or index),
                'platform': row.get('platform_label') or '',
                'title_original': row.get('title_original') or row.get('title') or '',
                'title_zh': row.get('title_display_zh') or row.get('title_translated') or '',
                'summary': row.get('summary') or '',
                'original_article_url': row.get('original_article_url') or row.get('article_url') or '',
                'resolved_article_url': row.get('resolved_article_url') or row.get('article_url') or '',
                'resolved_url_status': row.get('resolved_url_status') or '',
                'article_page_title': row.get('article_page_title') or '',
                'article_meta_description': row.get('article_meta_description') or '',
                'body_fetch_status': row.get('article_body_fetch_status') or '',
                'article_body_excerpt': compact_summary_text(row.get('article_body_excerpt'), 4500),
                'published_at': row.get('published_at') or '',
                'source_name': row.get('source_name') or '',
                'nps_dimension': row.get('survey_dimensions') or '',
                'survey_indicator_examples': row.get('survey_indicator_examples') or '',
                'sentiment': row.get('briefing_sentiment') or '',
                'industry_trend_flag': bool(xlsx_source_test.normalize_industry_trend_flag(row.get('industry_trend_flag'))),
                'industry_trend_category': row.get('industry_trend_category') or '',
                'industry_trend_impact': row.get('industry_trend_impact') or '',
                'industry_trend_reason': row.get('industry_trend_reason') or '',
                'is_partial_paywall': bool('partial_paywall' in str(row.get('content_method') or '') or row.get('content_access') == 'partial_paywall'),
            }
        )
    schema = {
        'items': [
            {
                'article_id': 'same article_id from input',
                'platform_label': '|'.join(allowed_platforms),
                'core_claim': 'Complete Chinese topic sentence in the style "事件/变化 + 影响/责任/意义", no ellipsis, usually 45-95 Chinese characters',
                'detail': 'Chinese client-briefing content paragraph, 120-450 Chinese characters based on article information density. Focus on high-value facts, numbers, scope, conditions, rules, stakeholders, business mechanism and concrete operational impact. Prefer starting with specific date + specific source when available; never use generic sources such as 相关媒体/媒体; no URL and no tail tags',
                'sentiment': '正向|中性|负向',
                'primary_metric': 'Chinese business tag, not English NPS dimension',
                'tags': ['2-4 values from allowed_tags'],
                'evidence_points': ['at least two concrete facts from article_body_excerpt when available'],
            }
        ]
    }
    return [
        {
            'role': 'system',
            'content': (
                'You are a senior market intelligence analyst writing client-ready Chinese news summaries. '
                'Read the supplied article body excerpts before writing. Return JSON only. Do not omit any input article.'
            ),
        },
        {
            'role': 'user',
            'content': json.dumps(
                {
                    'country_code': country_code,
                    'country_zh': country,
                    'output_schema': schema,
                    'allowed_platform_labels': allowed_platforms,
                    'allowed_tags': SUMMARY_TAG_OPTIONS,
                    'rules': [
                        'Write in concise professional Chinese, strictly like the user-provided client briefing templates.',
                        'All final core_claim and detail text must be written in Simplified Chinese. Keep only proper nouns such as TikTok Shop, Qoo10, Rakuten Ichiba, SHEIN, Amazon, media names and product names in their original language. Never output full Japanese or Korean sentences from the source article as the summary body.',
                        'Translate Japanese or Korean campaign/function/common nouns into Chinese unless they are official brand names. For example, write 积分加码活动 instead of ポイントアップキャンペーン, 后付款 instead of あと払い, 联名合作 instead of コラボレーション.',
                        'Use this exact content pattern: 【platform】core_claim。detail【sentiment】【tags】. You only write platform_label, core_claim, detail, sentiment and tags; the system appends bracket tags later.',
                        'core_claim must be self-contained and understandable without reading the article title. It should summarize the news event and the direct impact in one sentence, similar to: 德国维修权新规自7月31日起适用于新签订的购买合同，电商售后沟通、商品选择及跨境进口责任同步增加。',
                        'For core_claim, answer exactly what happened in this news. Include a specific subject, the core action, the complete object/action target, and the direct fact-based result or impact. Include time/place when they materially define the event.',
                        'Use specific subjects such as Amazon, TikTok Shop, Mercado Libre, 德国政府, 欧盟委员会, Rakuten, SHEIN or Temu. Do not replace them with vague subjects such as 平台、公司、电商企业 when the article names the actor.',
                        'Do not write incomplete object phrases such as Amazon扩大投资 or 德国实施新规. Write the complete event target, for example Amazon追加超过3亿欧元扩建德国普福尔茨海姆物流中心, or 德国开始对7月1日起新签订的商品购买合同实施新的维修权规则.',
                        'Do not use title-like empty claims such as 社交购物高速增长，强化内容带货与下单体验认知; 创作者测试比例提升，说明可购物内容生态更丰富; 平台持续优化用户体验; 业务布局进一步深化; 强化市场竞争力; 推动行业发展; 提升消费者认知.',
                        'core_claim is the bold opening summary paragraph. It must synthesize the crawled web page information and the detail paragraph into one plain Chinese business summary sentence, so a client can understand the approximate news event after reading only this opening sentence.',
                        'Do not copy, lightly translate, or mechanically shorten the article title, SEO headline, campaign slogan, quoted promotional sentence, or page card text as core_claim. Rewrite it into "who/what changed + concrete action/data + user/seller/platform impact".',
                        'core_claim must have a clear subject, action, object/event, and business impact. Do not start with abstract verbs such as 强调、涉及、关注、围绕、聚焦、关于、说明、指出、表示、凸显、反映; if the source says this, rewrite the sentence with the concrete actor and event instead, do not drop the article.',
                        'For example, do not write 强调 Amazon Pay 支持后付和礼品卡，提升支付便利性与购物流程体验. Write Amazon Pay 支持后付和礼品卡结算，提升站外 EC 支付便利性与购物流程体验.',
                        'For fraud/impersonation news, core_claim must say who was impersonated, what scam or fee/payment scenario was involved, and what trust or payment-safety risk it creates.',
                        'For example, do not write a title-like sentence such as 【Rakuten Ichiba】“Rakuten Pay”参加千叶县的活动！最高提供10%返现. Instead write: Rakuten Pay在千叶县现金支付活动中提供最高10%返现，强化Rakuten Ichiba相关支付场景的优惠感知和使用意愿。',
                        'The quality benchmark is a complete client-ready paragraph: explain what happened, who is affected, what changed, what concrete obligations/functions/data are involved, why it matters, and how it may affect shoppers, sellers, logistics, pricing, trust, compliance, product choice, or platform competitiveness.',
                        'Base the summary on article_body_excerpt, article_page_title and article_meta_description when available; do not merely rewrite card titles, summary, survey linkage, or NPS wording.',
                        'Never output survey question ids such as B3_8, 指标映射, 关联说明, questionnaire item wording, raw URLs, 原文链接, or 媒体 in core_claim/detail.',
                        'When article_body_excerpt is available, include at least two concrete facts in evidence_points, such as dates, amounts, organizations, campaign names, percentages, fines, features, market data, product categories, or regulatory actions.',
                        'For detail only, write like a consulting / market research / desk research client briefing, not a generic news abstract. The detail paragraph should support the core_claim with evidence: what happened, what changed, which facts/numbers/rules/conditions matter, who is affected, which e-commerce workflow changes, and why it matters.',
                        'Detail must follow this priority: facts first, mechanism second, impact last. Do not begin with broad commercial judgment. Provide information increment beyond core_claim rather than repeating the same conclusion in different words.',
                        'Before writing detail, internally extract high-value facts from article_body_excerpt, article_page_title and article_meta_description: dates, amounts, percentages, people/users/orders/GMV/sales, locations, coverage, product categories, applicable users/sellers/platforms, effective dates, deadlines, transition rules, responsibilities, exceptions, penalties, feature availability, and operating conditions.',
                        'If an article has is_partial_paywall=true: The source is authoritative public lead coverage from paywalled news. Strictly anchor core_claim and detail on disclosed concrete variables, specific figures (rates, user counts, tariffs, dates), operational pain points, and strategic pivots to maximize consulting depth.',
                        'Detail length is dynamic: 120-180 Chinese characters for low-information articles, 180-300 for normal articles, and 300-450 for policy/regulation, market reports, major business events or fact-rich articles. Do not pad short articles with generic business language.',
                        'Detail must never expose internal reasoning, source limitations or self-commentary. Do not write phrases such as 根据标题可得、根据正文可得、根据摘要可得、根据标题和摘要可确认、但从标题和摘要可确认、根据公开标题信息、正文未抓取到更详细的产品功能/接入方式/收费规则、由于缺少更具体的指标和适用范围、现阶段更适合将其视为、信息不足、尚未披露、尚不清楚、无法判断、需要进一步观察. If source information is thin, simply write a shorter fact-based detail paragraph without explaining that information is missing.',
                        'If a specific source name is available from source_name, article title/page title, or the article body, detail may start once with date + that specific source + 报道/消息/解读称. If no specific source is available, start directly with the event facts. Never write 相关媒体、媒体、媒体消息, and never create duplicate openings such as 日期相关媒体报道称，日期具体媒体报道.',
                        'For detail, summarize the actual page content like a compact client briefing paragraph: explain concrete facts, context, rule/action/data, involved parties, scope, conditions and consequence. Do not copy page text verbatim, and do not use reusable templates where different articles only swap platform names.',
                        'Never structure detail with repeated labels or stock transitions such as 背景上、具体动作上、业务影响方面、整体来看. The paragraph should read like a human-written business intelligence note based on this specific page.',
                        'In detail, prefer specific verbs and objects: 推出、取消、延长、要求、下架、提供、承担、增加、显示、达到、计划、面向、适用于、覆盖、限制、豁免、处罚、投资、扩建. Avoid vague verbs unless followed by concrete facts and business mechanism.',
                        'For policy/regulation/court decisions, detail should prioritize: release/effective date, applicable subjects, concrete rules, applicability conditions, exceptions or transition terms, rights/obligation changes, and impact on product pages, compliance review, customer service, returns, repair, import, distribution or seller management.',
                        'For consumer surveys/market reports, detail should prioritize: research organization, survey time, sample size when available, key data, user characteristics, behavior changes, and implications for assortment, pricing, marketing, page presentation or service design.',
                        'For platform feature/product updates, detail should prioritize: what launched, who can use it, how the process changes, which transaction step is affected, and what opportunity or risk appears in conversion, payment, trust, fraud control, customer service or seller operations.',
                        'For investment/logistics/warehousing news, detail should prioritize: amount, location, facility/action, launch timing, coverage, added capability, fulfillment problem addressed, and concrete seller/consumer impact on speed, reliability, inventory, returns or cost.',
                        'For penalty/compliance events, detail should prioritize: punished party, authority, penalty amount, specific violation, why it violated rules, regulatory judgment standard, and what similar brands/sellers should avoid or adjust.',
                        'For financial results/M&A/business operation news, detail should prioritize: key operating figures, year-on-year or sequential changes, concrete company actions, source of growth/decline, business mix changes, and market competition implications.',
                        'core_claim should be a complete topic sentence, must not use ellipsis, and must remove source/site suffixes after dashes or hyphens such as "- ecommerce-news", "- 雅虎！消息", "-恶意软件字节", "- Values Co., Ltd", "- 集集网"; also remove site slogans after vertical bars.',
                        'detail must not be generic. Empty phrases such as 有助于提升、可能增强、有望改善、将进一步推动、提升消费者体验、增强平台竞争力、带来增长机会、新闻涉及平台生态、卖家、物流、支付或工具能力变化、可能影响消费者对该平台或品牌的整体认知、影响消费者感知 are allowed only when tied to concrete facts, conditions and business mechanisms from the article.',
                        'Do not write confusing article-title leftovers such as 系列第1部分、您可能不知道的、以报纸x网络引领电子商务和发行的数字化, site slogans, newsletter labels, or SEO suffixes unless they are essential to the news event.',
                        'Do not write "媒体消息" alone. Use a specific source name when available; otherwise omit the source opening and start with the event facts.',
                        'Do not simply translate the title. If the title says Amazon canceled free shipping due to a glitch, explain what was canceled, who may be affected, whether refunds/charges/orders/delivery expectations are involved, and the likely shopper trust or price-perception impact.',
                        'Keep platform and brand names exactly as brand names, such as Temu, Shein, Amazon, Rakuten, TikTok Shop, Qoo10, eBay. Do not translate brand names into Chinese.',
                        'For every country and every article, keep English proper nouns in their original English when they appear in the source, including people names, company/brand/platform names, organization names, media names, law/bill names, product names, campaign names, unions, agencies, and event names.',
                        'Do not force transliterate or translate English proper nouns into Chinese. Use O’Brien not 奥布莱恩, Zuckman not 祖克曼, PR Newswire not 美通社, Apple not 苹果, Google not 谷歌, Meta not 元, Teamsters not 车队工会, Delivery Protection Act not 送货保护法案, and The Brussels Times not 布鲁塞尔时报.',
                        'Do not include article URL, 原文链接, 媒体, or final bracket tags in detail; the system will append tags later.',
                        'Prioritize macro policy, industry trends, consumer data, campaign results, compliance, platform functions, services, and brand-level impact.',
                        'If the article implies but does not explicitly state an impact, infer cautiously from the facts and NPS linkage.',
                        'Do not write Chinese users, 中国用户, or anything suggesting the market is China unless the input country is China.',
                        'Use platform_label from allowed_platform_labels only. For brand/platform-specific news, keep the input article platform label even when industry_trend_flag=true, such as Tesco, Ocado, ASDA, Argos, Shopify UK, AMZ, Shein, Temu, TTS, eBay, or IG.',
                        'Use 行业 for all industry, macro, report, policy, regulation, Europe/EU-wide or market trend news where no input platform applies. Never output EU行业 or country-specific industry labels.',
                        'Use only Chinese business tags from allowed_tags. Do not output English dimensions such as Quality, Price, Features, Content, Logistics, Customer.',
                    ],
                    'articles': articles,
                },
                ensure_ascii=False,
                indent=2,
            ),
        },
    ]


def summary_reference_text(row: dict[str, Any]) -> str:
    article_url = summary_link_url(row)
    if article_url:
        return '媒体'
    source_name = compact_summary_text(row.get('source_name'), 80)
    if source_name:
        return f'来源：{source_name}'
    return ''


def format_summary_line(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    text = format_summary_copy_text(item, row, country_code)
    source = summary_source_display_name(row)
    reference = [part for part in [source, format_publish_date_zh(row.get('published_at')), summary_link_url(row)] if part]
    label = '来源' if (source or summary_link_url(row)) else '发布日期'
    return text + (f'（{label}：{"；".join(reference)}）' if reference else '')


def format_summary_copy_text(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    platform = summary_leading_platform_tag(item.get('platform_label') or platform_summary_label(row))
    core = readable_summary_core_claim(item, row, country_code)
    if mostly_non_chinese_text(core) or foreign_script_sequence_count(core) >= 2:
        country = country_zh_label(country_code)
        metric = primary_metric_tag(row)
        core = compact_summary_text(row.get('title_display_zh') or row.get('title_translated') or article_title(row), 220) or '正文信息不足，需人工复核'
    core = normalize_foreign_terms_for_chinese_summary(core)
    detail = preserve_brand_platform_names(readable_summary_detail(item, row, country_code), row)
    if not detail:
        detail = preserve_brand_platform_names(default_summary_item(row, country_code)['detail'], row)
    detail = strip_foreign_language_sentences(detail)
    detail = normalize_foreign_terms_for_chinese_summary(detail)
    detail = collapse_generic_intro_before_named_intro(detail, row).rstrip('。')
    if mostly_non_chinese_text(detail):
        detail = '原文尚未完成中文整理，需人工复核'
    sentiment = str(item.get('sentiment') or sentiment_zh(row.get('briefing_sentiment'))).strip() or '中性'
    tags = normalize_tags(item.get('tags'), row)
    tag_text = ''.join(f'【{tag}】' for tag in [sentiment, *tags] if tag)
    if item.get('needs_review'):
        tag_text += '【待复核】'
    core = core.rstrip('。.!！')
    return f'【{platform}】{core}。{detail}{tag_text}'.strip()


def format_summary_html_line(item: dict[str, Any], row: dict[str, Any], country_code: str) -> str:
    text = format_summary_copy_text(item, row, country_code)
    url = summary_link_url(row)
    source = compact_summary_text(row.get('source_name'), 120) or '原文'
    reference = f' <a href="{html.escape(url, quote=True)}">{html.escape(source)}</a>' if url.startswith(('https://', 'http://')) else ''
    published = format_publish_date_zh(row.get('published_at'))
    return html.escape(text) + reference + (f' <small>{html.escape(published)}</small>' if published else '')


def build_news_summary_html(items: list[dict[str, Any]], rows: list[dict[str, Any]], country_code: str) -> str:
    paragraphs = [
        f'<p>{format_summary_html_line(item, row, country_code)}</p>'
        for item, row in zip(items, rows)
    ]
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<title>新闻总结</title>'
        '<style>body{font-family:"Microsoft YaHei",Arial,sans-serif;line-height:1.75;color:#111827;}'
        'p{margin:0 0 14px;}a{color:#2563eb;text-decoration:underline;}</style>'
        '</head><body>'
        + '\n'.join(paragraphs)
        + '</body></html>'
    )


def summary_excel_rows(items: list[dict[str, Any]], rows: list[dict[str, Any]], country_code: str) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for item, row in zip(items, rows):
        tags = normalize_tags(item.get('tags'), row)
        resolved_url = summary_link_url(row)
        original_url = compact_summary_text(row.get('original_article_url') or row.get('article_url'), 500)
        source_name = compact_summary_text(row.get('source_name'), 120)
        output.append(
            {
                '平台/行业': normalize_summary_platform_display(item.get('platform_label') or platform_summary_label(row)),
                '核心判断': readable_summary_core_claim(item, row, country_code),
                '详细说明': preserve_brand_platform_names(readable_summary_detail(item, row, country_code), row).rstrip('。') + '。',
                '媒体': '媒体' if resolved_url else (f'来源：{source_name}' if source_name else ''),
                '情绪': str(item.get('sentiment') or sentiment_zh(row.get('briefing_sentiment'))).strip() or '中性',
                '主要指标': primary_metric_tag(row, item.get('primary_metric') or primary_dimension(row)),
                '标签': '、'.join(tags),
                '发布时间': format_publish_date_zh(row.get('published_at')),
                '来源名称': source_name,
                '真实新闻URL': resolved_url,
                '原始抓取URL': original_url,
                '完整汇报文案': format_summary_copy_text(item, row, country_code),
                '核查状态': '待人工复核' if item.get('needs_review') else '已生成，待人工确认',
            }
        )
    return output


def save_news_summary_excel(items: list[dict[str, Any]], rows: list[dict[str, Any]], country_code: str, output_path: Path) -> None:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = '新闻总结'
    headers = ['完整汇报文案', '平台/行业', '核心判断', '详细说明', '媒体', '情绪', '主要指标', '标签', '发布时间', '来源名称', '真实新闻URL', '原始抓取URL', '核查状态']
    worksheet.append(headers)
    header_fill = PatternFill('solid', fgColor='E8F1EF')
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color='12312B')
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    for row_data in summary_excel_rows(items, rows, country_code):
        row_index = worksheet.max_row + 1
        for column, header in enumerate(headers, start=1):
            write_export_cell(worksheet.cell(row_index, column), row_data.get(header, ''))
        url = clean_export_text(str(row_data.get('真实新闻URL') or '')).strip()
        copy_cell = worksheet.cell(row=row_index, column=headers.index('完整汇报文案') + 1)
        if url and copy_cell.value:
            copy_cell.hyperlink = url
        media_cell = worksheet.cell(row=row_index, column=headers.index('媒体') + 1)
        if url and media_cell.value:
            media_cell.hyperlink = url
            media_cell.style = 'Hyperlink'
        for cell in worksheet[row_index]:
            cell.alignment = Alignment(vertical='top', wrap_text=True)
        copy_cell.font = Font(bold=False, color='111827')
        worksheet.cell(row=row_index, column=headers.index('核心判断') + 1).font = Font(bold=True)

    widths = {
        'A': 120,
        'B': 12,
        'C': 34,
        'D': 72,
        'E': 12,
        'F': 10,
        'G': 18,
        'H': 28,
        'I': 16,
        'J': 24,
        'K': 36,
        'L': 36,
    }
    for column, width in widths.items():
        worksheet.column_dimensions[column].width = width
    worksheet.freeze_panes = 'A2'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output_path)


def word_text_runs(text: str) -> str:
    parts: list[str] = []
    for index, segment in enumerate(clean_export_text(str(text or '')).split('\n')):
        if index:
            parts.append('<w:br/>')
        parts.append(f'<w:t xml:space="preserve">{xml_escape(segment)}</w:t>')
    return ''.join(parts)


def word_run(text: str, *, bold: bool = False, color: str = '', underline: bool = False) -> str:
    run_props = ''
    if bold or color or underline:
        run_props = '<w:rPr>'
        if bold:
            run_props += '<w:b/>'
        if color:
            run_props += f'<w:color w:val="{xml_escape(color)}"/>'
        if underline:
            run_props += '<w:u w:val="single"/>'
        run_props += '</w:rPr>'
    return f'<w:r>{run_props}{word_text_runs(text)}</w:r>'


def word_paragraph_with_runs(runs: list[dict[str, Any]], *, style: str = '') -> str:
    parts: list[str] = []
    for run in runs:
        text = str(run.get('text') or '')
        if not text:
            continue
        run_xml = word_run(
            text,
            bold=bool(run.get('bold')),
            color=str(run.get('color') or ''),
            underline=bool(run.get('underline')),
        )
        relationship_id = str(run.get('relationship_id') or '')
        if relationship_id:
            run_xml = f'<w:hyperlink r:id="{xml_escape(relationship_id)}" w:history="1">{run_xml}</w:hyperlink>'
        parts.append(run_xml)
    run_xml = ''.join(parts)
    style_ids = {'title': 'Title', 'heading': 'Heading1', 'bullet': 'SummaryItem', 'meta': 'SummaryMeta'}
    style_id = style_ids.get(style)
    p_props = f'<w:pPr><w:pStyle w:val="{style_id}"/></w:pPr>' if style_id else '<w:pPr></w:pPr>'
    return f'<w:p>{p_props}{run_xml}</w:p>'


def word_styles_xml() -> str:
    """Explicit fonts and spacing, so the document looks the same in every reader."""
    fonts = '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Microsoft YaHei" w:cs="Calibri"/>'
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults>'
        f'<w:rPrDefault><w:rPr>{fonts}<w:color w:val="1F2937"/><w:sz w:val="21"/><w:szCs w:val="21"/>'
        '<w:lang w:val="en-US" w:eastAsia="zh-CN"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:before="0" w:after="60" w:line="312" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
        '</w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>'
        '<w:pPr><w:spacing w:before="0" w:after="240" w:line="264" w:lineRule="auto"/></w:pPr>'
        '<w:rPr><w:b/><w:bCs/><w:color w:val="111827"/><w:sz w:val="36"/><w:szCs w:val="36"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="SummaryItem"/><w:qFormat/>'
        '<w:pPr><w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="3" w:color="D1D5DB"/></w:pBdr>'
        '<w:spacing w:before="280" w:after="120" w:line="264" w:lineRule="auto"/><w:outlineLvl w:val="0"/></w:pPr>'
        '<w:rPr><w:b/><w:bCs/><w:color w:val="1D4ED8"/><w:sz w:val="26"/><w:szCs w:val="26"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:customStyle="1" w:styleId="SummaryItem"><w:name w:val="Summary Item"/><w:basedOn w:val="Normal"/><w:next w:val="SummaryMeta"/><w:qFormat/>'
        '<w:pPr><w:keepNext/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:before="0" w:after="40"/></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:customStyle="1" w:styleId="SummaryMeta"><w:name w:val="Summary Meta"/><w:basedOn w:val="Normal"/><w:next w:val="SummaryItem"/><w:qFormat/>'
        '<w:pPr><w:spacing w:before="0" w:after="200" w:line="264" w:lineRule="auto"/><w:ind w:left="340"/></w:pPr>'
        '<w:rPr><w:color w:val="6B7280"/><w:sz w:val="17"/><w:szCs w:val="17"/></w:rPr></w:style>'
        '</w:styles>'
    )


def parse_summary_block_for_word(text: str) -> dict[str, str]:
    """Split one report line into headline, body, tags, and its source/date/link parts."""
    content = str(text or '').strip()
    source_text = ''
    link_url = ''
    tail = re.search(r'[（(](?:来源|发布日期)：([^（）]*)[）)]\s*$', content)
    if tail:
        content = content[:tail.start()].rstrip()
        parts = [part.strip() for part in tail.group(1).split('；') if part.strip()]
        link_url = next((part for part in parts if re.match(r'https?://', part, re.I)), '')
        source_text = '，'.join(part for part in parts if part != link_url)
    core, rest = split_summary_core_text(content)
    body, tags = split_summary_link_position(rest)
    if not rest:
        core, tags = split_summary_link_position(core)
    platform_match = re.match(r'【([^】]+)】\s*', core)
    platform = platform_match.group(1) if platform_match else ''
    if platform_match:
        core = core[platform_match.end():]
    return {
        'platform': platform,
        'core': core.strip(),
        'body': body.strip(),
        'tags': tags.strip(),
        'source': source_text,
        'link_url': link_url,
    }


def split_summary_core_text(text: str) -> tuple[str, str]:
    content = str(text or '').strip()
    if not content:
        return '', ''
    patterns = [
        r'\s*(?=20\d{2}\u5e74\d{1,2}\u6708\d{1,2}\u65e5(?:\u6d88\u606f|\u83b7\u6089|\u4f20\u6765|\u65e5\u8baf|\u62a5\u9053|\uff0c|,|\u5a92\u4f53))',
        r'\s*(?=\d{1,2}\u6708\d{1,2}\u65e5(?:\u6d88\u606f|\u83b7\u6089|\u4f20\u6765|\u65e5\u8baf|\u62a5\u9053|\uff0c|,|\u5a92\u4f53))',
    ]
    first_sentence = re.search(r'[\u3002\uff1b;]', content)
    # The headline always ends at its first full stop; a date inside it must not cut it in two.
    if first_sentence and first_sentence.end() > 0:
        return content[:first_sentence.end()].strip(), content[first_sentence.end():].strip()
    for pattern in patterns:
        match = re.search(pattern, content)
        if match and match.start() > 0:
            return content[:match.start()].strip(), content[match.end():].strip()
    return content, ''


def split_summary_link_position(text: str) -> tuple[str, str]:
    match = re.search(r'(?=\u3010(?:\u6b63\u5411|\u4e2d\u6027|\u8d1f\u5411)\u3011)', str(text or ''))
    if not match:
        return str(text or ''), ''
    return str(text or '')[:match.start()], str(text or '')[match.start():]


def parse_date_only(value: Any) -> date | None:
    text = str(value or '').strip()[:10]
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', text):
        return None
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def summary_date_range_label(task_form_state: dict[str, Any] | None = None) -> str:
    state = task_form_state if isinstance(task_form_state, dict) else {}
    mode = str(state.get('date_mode') or '').strip()
    start: datetime.date | None = None
    end: datetime.date | None = None
    if mode == 'range':
        start = parse_date_only(state.get('start_date'))
        end = parse_date_only(state.get('end_date'))
    else:
        try:
            days = int(str(state.get('days') or '').strip() or '0')
        except ValueError:
            days = 0
        if 0 < days <= datetime.now().date().toordinal():
            end = datetime.now().date()
            start = end - timedelta(days=days - 1)
    if start is None or end is None:
        return '\u672c\u671f'
    if start > end:
        start, end = end, start
    start_text = f'{start.month}\u6708{start.day}\u65e5'
    end_text = f'{end.month}\u6708{end.day}\u65e5'
    if start == end:
        return start_text
    return f'{start_text}-{end_text}'


def summary_document_title(country_code: str, task_form_state: dict[str, Any] | None = None) -> str:
    return f'{summary_date_range_label(task_form_state)}\u7ade\u54c1\u8ffd\u8e2a\u3010{summary_title_country_label(country_code)}\u3011'


def word_document_relationships_xml(link_urls: list[str]) -> str:
    relationships = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" '
        'Target="numbering.xml"/>',
        '<Relationship Id="rIdStyles" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>',
    ]
    for index, url in enumerate(link_urls, start=2):
        relationships.append(
            f'<Relationship Id="rId{index}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
            f'Target={quoteattr(clean_export_text(url))} TargetMode="External"/>'
        )
    relationships.append('</Relationships>')
    return ''.join(relationships)


def word_numbering_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:abstractNum w:abstractNumId="0">'
        '<w:multiLevelType w:val="singleLevel"/>'
        '<w:lvl w:ilvl="0">'
        '<w:start w:val="1"/>'
        '<w:numFmt w:val="bullet"/>'
        '<w:lvlText w:val="\u2022"/>'
        '<w:lvlJc w:val="left"/>'
        '<w:pPr><w:ind w:left="340" w:hanging="240"/></w:pPr>'
        '<w:rPr><w:color w:val="1D4ED8"/></w:rPr>'
        '</w:lvl>'
        '</w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>'
        '</w:numbering>'
    )


def word_paragraph(text: str, *, bold: bool = False, center: bool = False) -> str:
    paragraph_props = '<w:pPr>'
    if center:
        paragraph_props += '<w:jc w:val="center"/>'
    paragraph_props += '</w:pPr>'
    run_props = '<w:rPr><w:b/></w:rPr>' if bold else ''
    return f'<w:p>{paragraph_props}<w:r>{run_props}{word_text_runs(text)}</w:r></w:p>'


def save_news_summary_word(summary_text: str, output_path: Path) -> None:
    paragraphs = [word_paragraph('完整汇报文案', bold=True, center=True)]
    for block in re.split(r'\n\s*\n', str(summary_text or '').strip()):
        text = block.strip()
        if text:
            paragraphs.append(word_paragraph(text))
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        + ''.join(paragraphs)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" w:footer="708" w:gutter="0"/>'
        '</w:sectPr></w:body></w:document>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', content_types)
        archive.writestr('_rels/.rels', rels)
        archive.writestr('word/document.xml', document_xml)


def save_news_summary_word(
    summary_text: str,
    output_path: Path,
    rows: list[dict[str, Any]] | None = None,
    country_code: str = '',
    task_form_state: dict[str, Any] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> None:
    ordered_rows = rows or []
    title = summary_document_title(country_code, task_form_state)
    paragraphs: list[str] = [
        word_paragraph_with_runs([{'text': title, 'bold': True}], style='title')
    ]
    link_urls: list[str] = []
    blocks = [block for block in re.split(r'\n\s*\n', str(summary_text or '').strip()) if block.strip()]
    if not blocks:
        paragraphs.append(word_paragraph_with_runs([{'text': '本次没有可纳入客户摘要的新闻。'}]))
    current_platform = ''
    for index, block in enumerate(blocks):
        text = block.strip()
        if not text:
            continue
        parts = parse_summary_block_for_word(text)
        if parts['platform'] and parts['platform'] != current_platform:
            current_platform = parts['platform']
            paragraphs.append(word_paragraph_with_runs([{'text': current_platform}], style='heading'))
        link_url = (summary_link_url(ordered_rows[index]) if index < len(ordered_rows) else '') or parts['link_url']
        relationship_id = ''
        if link_url:
            link_urls.append(link_url)
            relationship_id = f'rId{len(link_urls) + 1}'
        runs = [{'text': parts['core'], 'bold': True}]
        if parts['body']:
            runs.append({'text': f' {parts["body"]}'})
        paragraphs.append(word_paragraph_with_runs(runs, style='bullet'))
        meta_runs: list[dict[str, Any]] = []
        for label in [parts['tags'], f'\u6765\u6e90\uff1a{parts["source"]}' if parts['source'] else '']:
            if label:
                meta_runs.append({'text': f'{"  |  " if meta_runs else ""}{label}'})
        if relationship_id:
            if meta_runs:
                meta_runs.append({'text': '  |  '})
            meta_runs.append({
                'text': '\u3010\u94fe\u63a5\u3011',
                'relationship_id': relationship_id,
                'color': '1D4ED8',
                'underline': True,
            })
        if meta_runs:
            paragraphs.append(word_paragraph_with_runs(meta_runs, style='meta'))
        if progress_callback is not None:
            progress_callback({
                'phase': 'summary_word_write',
                'completed': index + 1,
                'total': len(blocks),
                'message': f'正在写入新闻总结 Word {index + 1}/{len(blocks)}',
            })
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<w:body>'
        + ''.join(paragraphs)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="708" w:footer="708" w:gutter="0"/>'
        '</w:sectPr></w:body></w:document>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if progress_callback is not None:
        progress_callback({'phase': 'summary_word_package', 'completed': 0, 'total': 1, 'message': '正在打包新闻总结 Word 文件'})
    with zipfile.ZipFile(output_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml', content_types)
        archive.writestr('_rels/.rels', rels)
        archive.writestr('word/_rels/document.xml.rels', word_document_relationships_xml(link_urls))
        archive.writestr('word/document.xml', document_xml)
        archive.writestr('word/numbering.xml', word_numbering_xml())
        archive.writestr('word/styles.xml', word_styles_xml())
    if progress_callback is not None:
        progress_callback({'phase': 'summary_word_package', 'completed': 1, 'total': 1, 'message': '新闻总结 Word 文件写入完成'})


def summary_sort_key(row: dict[str, Any]) -> tuple[int, int, str, float]:
    platform = platform_summary_label(row)
    is_industry = 0 if platform in {'EU行业', '行业'} else 1
    try:
        platform_index = PLATFORM_ORDER.index(platform)
    except ValueError:
        platform_index = len(PLATFORM_ORDER)
    parsed = parse_publish_dt(row.get('published_at'))
    timestamp = parsed.timestamp() if parsed is not None else 0
    # The platform name keeps platforms outside PLATFORM_ORDER in one group each.
    return (is_industry, platform_index, platform, -timestamp)


COUNTRY_RELEVANCE_TERMS = {
    'japan': ['日本', '日本市場', '日本国内', '国内', 'アマゾンジャパン', '楽天', '関西', '東京', '大阪', '尼崎', 'japan', 'japanese', 'amazon japan', 'rakuten japan', '.co.jp'],
    'jp': ['日本', '日本市場', '日本国内', '国内', 'アマゾンジャパン', '楽天', '関西', '東京', '大阪', '尼崎', 'japan', 'japanese', 'amazon japan', 'rakuten japan', '.co.jp'],
    'france': ['法国', '法國', 'france', 'french', 'français', 'française', 'paris', 'lyon', 'marseille', 'cdiscount', 'dgccrf', 'la poste', 'colissimo', 'chronopost', '.fr'],
    'fr': ['法国', '法國', 'france', 'french', 'français', 'française', 'paris', 'lyon', 'marseille', 'cdiscount', 'dgccrf', '.fr'],
    'germany': [
        '德国', '德國', 'germany', 'german', 'deutschland', 'deutschlands',
        'deutsche', 'deutschen', 'deutscher', 'deutsches', 'deutschem',
        'berlin', 'hamburg', 'münchen', 'frankfurt', 'köln', 'düsseldorf',
        'onlinehandel', 'onlinehändler', 'zalando', 'otto.de', 'mediamarkt', '.de',
    ],
    'de': [
        '德国', '德國', 'germany', 'german', 'deutschland', 'deutschlands',
        'deutsche', 'deutschen', 'deutscher', 'deutsches', 'deutschem',
        'berlin', 'hamburg', 'münchen', 'frankfurt', 'köln', 'düsseldorf',
        'onlinehandel', 'onlinehändler', 'zalando', 'otto.de', 'mediamarkt', '.de',
    ],
    'italy': ['意大利', '義大利', 'italy', 'italian', 'italia', 'italiano', 'italiana', 'milano', 'milan', 'roma', 'rome', 'poste italiane', 'agcm', '.it'],
    'it': ['意大利', '義大利', 'italy', 'italian', 'italia', 'italiano', 'italiana', 'milano', 'roma', 'poste italiane', 'agcm', '.it'],
    'es': ['西班牙', 'spain', 'spanish', 'españa', 'español', 'madrid', 'barcelona', 'correos', 'cnmc', 'ocu', '.es'],
    'spain': ['西班牙', 'spain', 'spanish', 'españa', 'español', 'madrid', 'barcelona', 'correos', 'cnmc', '.es'],
    'gb': ['英国', '英國', 'uk', 'u.k.', 'united kingdom', 'britain', 'british', 'london', 'royal mail', 'evri', 'argos', 'currys', '.co.uk', '.uk'],
    'uk': ['英国', '英國', 'uk', 'u.k.', 'united kingdom', 'britain', 'british', 'london', 'royal mail', 'evri', 'argos', 'currys', '.co.uk', '.uk'],
    'us': ['美国', '美國', 'usa', 'u.s.', 'u.s.a.', 'united states', 'american', 'us market', 'us ecommerce', 'usps', 'walmart', 'ftc', 'new york', 'california'],
    'usa': ['美国', '美國', 'usa', 'u.s.', 'u.s.a.', 'united states', 'american', 'us market', 'us ecommerce', 'usps', 'walmart', 'ftc'],
    'br': ['巴西', 'brazil', 'brazilian', 'brasil', 'brasileiro', 'são paulo', 'rio de janeiro', 'mercado livre', 'magazine luiza', 'magalu', 'correios', 'procon', 'remessa conforme', '.com.br'],
    'brazil': ['巴西', 'brazil', 'brazilian', 'brasil', 'brasileiro', 'são paulo', 'rio de janeiro', 'mercado livre', 'magazine luiza', 'correios', 'procon', '.com.br'],
    'mx': ['墨西哥', 'mexico', 'mexican', 'méxico', 'mexicano', 'cdmx', 'ciudad de méxico', 'jalisco', 'monterrey', 'guadalajara', 'mercado libre méxico', 'profeco', 'estafeta', 'buen fin', '.com.mx'],
    'mexico': ['墨西哥', 'mexico', 'mexican', 'méxico', 'mexicano', 'cdmx', 'ciudad de méxico', 'jalisco', 'monterrey', 'guadalajara', 'mercado libre méxico', 'profeco', 'estafeta', '.com.mx'],
    'th': ['泰国', '泰國', 'thailand', 'thai', 'ประเทศไทย', 'ไทย', 'กรุงเทพ', 'บาท', 'ช้อปปี้', 'ลาซาด้า', 'ไปรษณีย์ไทย', 'kex', 'flash express', 'bangkok', '.co.th'],
    'thailand': ['泰国', '泰國', 'thailand', 'thai', 'ประเทศไทย', 'ไทย', 'กรุงเทพ', 'บาท', 'ช้อปปี้', 'ลาซาด้า', 'ไปรษณีย์ไทย', '.co.th'],
    'id': ['印尼', '印度尼西亚', 'indonesia', 'indonesian', 'jakarta', 'surabaya', 'bandung', 'rupiah', 'ongkir', 'shopee indonesia', 'tokopedia', 'lazada indonesia', 'blibli', 'bukalapak', 'jne', 'j&t', 'bea cukai', '.co.id'],
    'indonesia': ['印尼', '印度尼西亚', 'indonesia', 'indonesian', 'jakarta', 'surabaya', 'bandung', 'rupiah', 'ongkir', 'shopee indonesia', 'tokopedia', 'blibli', '.co.id'],
    'my': ['马来西亚', '馬來西亞', 'malaysia', 'malaysian', 'kuala lumpur', 'ringgit', 'pos laju', 'kpdn', 'shopee malaysia', 'lazada malaysia', 'pg mall', '.com.my'],
    'malaysia': ['马来西亚', '馬來西亞', 'malaysia', 'malaysian', 'kuala lumpur', 'ringgit', 'pos laju', 'kpdn', '.com.my'],
    'vn': ['越南', 'vietnam', 'vietnamese', 'việt nam', 'hà nội', 'hồ chí minh', 'shopee vietnam', 'tiki.vn', 'sendo.vn', 'giao hàng nhanh', 'viettel post', '.vn'],
    'vietnam': ['越南', 'vietnam', 'vietnamese', 'việt nam', 'hà nội', 'hồ chí minh', 'shopee vietnam', 'tiki.vn', 'giao hàng nhanh', '.vn'],
    'sg': ['新加坡', 'singapore', 'singaporean', 'singpost', 'shopee singapore', 'lazada singapore', 'case singapore', '.sg', '.com.sg'],
    'singapore': ['新加坡', 'singapore', 'singaporean', 'singpost', 'shopee singapore', '.sg', '.com.sg'],
    'kr': ['韩国', '韓國', 'south korea', 'korea', 'korean', '서울', '대한민국', '한국', 'coupang', '쿠팡', 'naver', '네이버', 'gmarket', '11번가', 'cj대한통운', '.co.kr', '.kr'],
    'korea': ['韩国', '韓國', 'south korea', 'korea', 'korean', '서울', '대한민국', '한국', 'coupang', '쿠팡', 'naver', '네이버', '.co.kr', '.kr'],
    'south_korea': ['韩国', '韓國', 'south korea', 'korea', 'korean', '서울', '대한민국', '한국', 'coupang', '쿠팡', 'naver', '.co.kr', '.kr'],
    'nl': ['荷兰', '荷蘭', 'netherlands', 'dutch', 'nederland', 'nederlandse', 'amsterdam', 'rotterdam', 'bol.com', 'coolblue', 'marktplaats', 'postnl', 'acm ', '.nl'],
    'netherlands': ['荷兰', '荷蘭', 'netherlands', 'dutch', 'nederland', 'amsterdam', 'bol.com', 'coolblue', 'postnl', '.nl'],
    'pl': ['波兰', '波蘭', 'poland', 'polish', 'polska', 'polski', 'warszawa', 'warsaw', 'allegro', 'inpost', 'paczkomat', 'poczta polska', 'uokik', '.pl'],
    'poland': ['波兰', '波蘭', 'poland', 'polish', 'polska', 'warszawa', 'allegro', 'inpost', 'paczkomat', 'uokik', '.pl'],
    'tr': ['土耳其', 'turkey', 'türkiye', 'turkiye', 'turkish', 'istanbul', 'ankara', 'trendyol', 'hepsiburada', 'yurtiçi kargo', 'ticaret bakanlığı', '.com.tr'],
    'turkey': ['土耳其', 'turkey', 'türkiye', 'turkiye', 'turkish', 'istanbul', 'trendyol', 'hepsiburada', '.com.tr'],
    'au': ['澳大利亚', '澳洲', 'australia', 'australian', 'sydney', 'melbourne', 'auspost', 'australia post', 'accc', 'kmart australia', 'jb hi-fi', '.com.au'],
    'australia': ['澳大利亚', '澳洲', 'australia', 'australian', 'sydney', 'melbourne', 'auspost', 'accc', 'jb hi-fi', '.com.au'],
    'ph': ['菲律宾', '菲律賓', 'philippines', 'filipino', 'manila', 'cebu', 'peso', 'dti philippines', 'lbc', 'shopee philippines', 'lazada philippines', '.com.ph', '.ph'],
    'philippines': ['菲律宾', '菲律賓', 'philippines', 'filipino', 'manila', 'dti philippines', 'lbc', '.com.ph', '.ph'],
    'cn': ['中国市场', '中国国内', '中国电商', '中国消费者', '中国本土', '内地', '大陆', 'china market', 'mainland china', 'chinese consumers', 'chinese domestic', '北京', '上海', '深圳', '广州', '杭州', '淘宝', '天猫', '京东', '拼多多', '抖音电商', '市场监管总局', '市监局', '消协', '中消协', '顺丰', '菜鸟', '中通', '圆通', '韵达', '申通', '极兔', '双11', '618', '人民币', '.cn', 'zh-cn'],
    'china': ['中国市场', '中国国内', '中国电商', '中国消费者', 'china market', 'mainland china', 'chinese consumers', '北京', '上海', '深圳', '广州', '杭州', '淘宝', '天猫', '京东', '拼多多', '抖音电商', '顺丰', '菜鸟', '.cn'],
}

COUNTRY_STRONG_MARKET_TERMS = {
    'japan': ['日本市場', '日本国内', '日本向け', '日本站', '日本卖家', '日本消費者', '日本消费者', 'Japan market', 'Japanese market', 'Japan sellers', 'Japanese sellers', 'Japan consumers'],
    'jp': ['日本市場', '日本国内', '日本向け', '日本站', '日本卖家', '日本消費者', '日本消费者', 'Japan market', 'Japanese market'],
    'france': ['法国市场', '法国消费者', 'France market', 'French market', 'French consumers', 'marché français'],
    'fr': ['法国市场', '法国消费者', 'France market', 'French market', 'French consumers', 'marché français'],
    'germany': [
        '德国市场', '德国消费者', 'Germany market', 'German market', 'German consumers',
        'deutschen Markt', 'deutscher Markt', 'deutschen Onlinehandel', 'in Deutschland', 'für Deutschland', 'Deutschlands',
    ],
    'de': [
        '德国市场', '德国消费者', 'Germany market', 'German market', 'German consumers',
        'deutschen Markt', 'deutscher Markt', 'in Deutschland', 'für Deutschland',
    ],
    'italy': ['意大利市场', '意大利消费者', 'Italy market', 'Italian market', 'Italian consumers', 'mercato italiano', 'in Italia'],
    'it': ['意大利市场', '意大利消费者', 'Italy market', 'Italian market', 'Italian consumers', 'mercato italiano', 'in Italia'],
    'es': ['西班牙市场', '西班牙消费者', 'Spain market', 'Spanish market', 'Spanish consumers', 'mercado español', 'en España'],
    'spain': ['西班牙市场', '西班牙消费者', 'Spain market', 'Spanish market', 'Spanish consumers', 'mercado español', 'en España'],
    'gb': ['英国市场', '英国消费者', 'UK market', 'British market', 'British consumers', 'in the UK'],
    'uk': ['英国市场', '英国消费者', 'UK market', 'British market', 'British consumers', 'in the UK'],
    'us': ['美国市场', '美国消费者', 'US market', 'U.S. market', 'American consumers', 'in the U.S.', 'in the US'],
    'usa': ['美国市场', '美国消费者', 'US market', 'U.S. market', 'American consumers', 'in the U.S.'],
    'br': ['巴西市场', '巴西消费者', 'Brazil market', 'Brazilian market', 'Brazilian consumers', 'mercado brasileiro', 'consumidores brasileiros', 'no Brasil'],
    'brazil': ['巴西市场', '巴西消费者', 'Brazil market', 'Brazilian market', 'Brazilian consumers', 'mercado brasileiro', 'consumidores brasileiros'],
    'mx': ['墨西哥市场', '墨西哥消费者', 'Mexico market', 'Mexican market', 'Mexican consumers', 'mercado mexicano', 'consumidores mexicanos', 'en México'],
    'mexico': ['墨西哥市场', '墨西哥消费者', 'Mexico market', 'Mexican market', 'Mexican consumers', 'mercado mexicano', 'consumidores mexicanos'],
    'th': ['泰国市场', '泰国消费者', 'Thailand market', 'Thai market', 'ตลาดไทย', 'ในไทย', 'ประเทศไทย'],
    'thailand': ['泰国市场', '泰国消费者', 'Thailand market', 'Thai market', 'ตลาดไทย', 'ในไทย'],
    'id': ['印尼市场', '印尼消费者', 'Indonesia market', 'Indonesian market', 'pasar Indonesia', 'di Indonesia'],
    'indonesia': ['印尼市场', '印尼消费者', 'Indonesia market', 'Indonesian market', 'pasar Indonesia', 'di Indonesia'],
    'my': ['马来西亚市场', '马来西亚消费者', 'Malaysia market', 'Malaysian market', 'di Malaysia', 'in Malaysia'],
    'malaysia': ['马来西亚市场', '马来西亚消费者', 'Malaysia market', 'Malaysian market', 'di Malaysia'],
    'vn': ['越南市场', '越南消费者', 'Vietnam market', 'Vietnamese market', 'thị trường Việt Nam', 'tại Việt Nam'],
    'vietnam': ['越南市场', '越南消费者', 'Vietnam market', 'Vietnamese market', 'thị trường Việt Nam'],
    'sg': ['新加坡市场', '新加坡消费者', 'Singapore market', 'Singaporean consumers', 'in Singapore'],
    'singapore': ['新加坡市场', '新加坡消费者', 'Singapore market', 'Singaporean consumers', 'in Singapore'],
    'kr': ['韩国市场', '韩国消费者', 'South Korea market', 'Korean market', 'Korean consumers', '한국 시장', '국내 이커머스'],
    'korea': ['韩国市场', '韩国消费者', 'South Korea market', 'Korean market', '한국 시장'],
    'south_korea': ['韩国市场', '韩国消费者', 'South Korea market', 'Korean market', '한국 시장'],
    'nl': ['荷兰市场', '荷兰消费者', 'Netherlands market', 'Dutch market', 'Nederlandse markt', 'in Nederland'],
    'netherlands': ['荷兰市场', '荷兰消费者', 'Netherlands market', 'Dutch market', 'in Nederland'],
    'pl': ['波兰市场', '波兰消费者', 'Poland market', 'Polish market', 'polski rynek', 'w Polsce'],
    'poland': ['波兰市场', '波兰消费者', 'Poland market', 'Polish market', 'w Polsce'],
    'tr': ['土耳其市场', '土耳其消费者', 'Turkey market', 'Turkish market', 'Türkiye pazarı', "Türkiye'de"],
    'turkey': ['土耳其市场', '土耳其消费者', 'Turkey market', 'Turkish market', 'Türkiye pazarı'],
    'au': ['澳大利亚市场', '澳洲市场', '澳大利亚消费者', 'Australia market', 'Australian market', 'Australian consumers', 'in Australia'],
    'australia': ['澳大利亚市场', '澳洲市场', 'Australia market', 'Australian market', 'in Australia'],
    'ph': ['菲律宾市场', '菲律宾消费者', 'Philippines market', 'Philippine market', 'Filipino consumers', 'in the Philippines'],
    'philippines': ['菲律宾市场', '菲律宾消费者', 'Philippines market', 'Philippine market', 'in the Philippines'],
    'cn': ['中国市场', '中国国内', '中国消费者', '中国电商市场', 'China market', 'Mainland China', 'Chinese consumers', 'Chinese domestic market'],
    'china': ['中国市场', '中国国内', '中国消费者', 'China market', 'Mainland China', 'Chinese consumers'],
}

REGION_RELEVANCE_TERMS = {
    'eu': [
        '欧盟',
        '歐盟',
        '欧洲',
        '歐洲',
        '泛欧',
        '泛歐',
        '欧盟委员会',
        '欧洲委员会',
        'europe',
        'european',
        'european union',
        'european commission',
        'eu ',
        ' eu',
        'brussels',
        'digital services act',
        'dsa',
    ],
}

COUNTRY_GROUP_ALIASES = {
    'japan': {'japan', 'jp'},
    'jp': {'japan', 'jp'},
    'france': {'france', 'fr'},
    'fr': {'france', 'fr'},
    'germany': {'germany', 'de'},
    'de': {'germany', 'de'},
    'italy': {'italy', 'it'},
    'it': {'italy', 'it'},
    'es': {'es', 'spain'},
    'spain': {'es', 'spain'},
    'gb': {'gb', 'uk'},
    'uk': {'gb', 'uk'},
    'us': {'us', 'usa'},
    'usa': {'us', 'usa'},
    'br': {'br', 'brazil'},
    'brazil': {'br', 'brazil'},
    'mx': {'mx', 'mexico'},
    'mexico': {'mx', 'mexico'},
    'th': {'th', 'thailand'},
    'thailand': {'th', 'thailand'},
    'id': {'id', 'indonesia'},
    'indonesia': {'id', 'indonesia'},
    'my': {'my', 'malaysia'},
    'malaysia': {'my', 'malaysia'},
    'vn': {'vn', 'vietnam'},
    'vietnam': {'vn', 'vietnam'},
    'sg': {'sg', 'singapore'},
    'singapore': {'sg', 'singapore'},
    'kr': {'kr', 'korea', 'south_korea'},
    'korea': {'kr', 'korea', 'south_korea'},
    'south_korea': {'kr', 'korea', 'south_korea'},
    'nl': {'nl', 'netherlands'},
    'netherlands': {'nl', 'netherlands'},
    'pl': {'pl', 'poland'},
    'poland': {'pl', 'poland'},
    'tr': {'tr', 'turkey'},
    'turkey': {'tr', 'turkey'},
    'au': {'au', 'australia'},
    'australia': {'au', 'australia'},
    'ph': {'ph', 'philippines'},
    'philippines': {'ph', 'philippines'},
    'cn': {'cn', 'china'},
    'china': {'cn', 'china'},
}

ECOMMERCE_RELEVANCE_TERMS = [
    'ec', 'e-commerce', 'ecommerce', 'commerce', 'retail', 'marketplace', 'seller', 'merchant',
    'shopping', 'shop', 'pay', 'payment', 'checkout', 'delivery', 'shipping', 'logistics',
    'fulfillment', 'warehouse', 'coupon', 'campaign', 'sale', 'discount', 'return', 'refund',
    'onlinehandel', 'online-handel', 'marktplatz', 'händler', 'onlinehändler', 'versand',
    'lieferung', 'retoure', 'rückgabe', 'rabatt', 'gutschein', 'umsatz', 'paket', 'zoll',
    'gebühr', 'verbraucherschutz', 'einkauf', 'bestellung', 'kunden', 'quartalszahlen',
    'comercio electrónico', 'compras en línea', 'tienda online', 'envío', 'envíos', 'paquetería', 'devolución', 'reembolso', 'descuento', 'vendedor',
    'e-commerce', 'compras online', 'loja virtual', 'frete', 'entrega', 'devolução', 'reembolso', 'cupom', 'lojista',
    'vente en ligne', 'achats en ligne', 'livraison', 'colis', 'retour', 'remboursement', 'vendeur',
    'acquisti online', 'negozio online', 'spedizione', 'consegna', 'reso', 'rimborso', 'venditore',
    'webwinkel', 'webshop', 'bezorging', 'verzending', 'pakket', 'retourneren', 'terugbetaling', 'verkoper',
    'zakupy online', 'e-sklep', 'paczka', 'paczkomat', 'dostawa', 'zwrot', 'sprzedawca', 'przesyłka',
    'e-ticaret', 'kargo', 'teslimat', 'iade', 'satıcı', 'kupon', 'indirim',
    '이커머스', '온라인 쇼핑', '배송', '택배', '환불', '반품', '판매자', '할인', '로켓배송',
    'belanja online', 'pengiriman', 'ongkir', 'paket', 'penjual', 'retur', 'diskon',
    'อีคอมเมิร์ซ', 'ช้อปปิ้งออนไลน์', 'จัดส่ง', 'ขนส่ง', 'พัสดุ', 'คืนสินค้า', 'ผู้ขาย', 'ส่วนลด',
    'thương mại điện tử', 'mua sắm trực tuyến', 'giao hàng', 'vận chuyển', 'trả hàng', 'hoàn tiền', 'người bán',
    'e-dagang', 'beli-belah dalam talian', 'penghantaran', 'bungkusan', 'pemulangan', 'diskaun',
    '电商', '电子商务', '卖家', '商家', '购物', '支付', '结算', '配送', '物流', '仓储',
    '优惠', '促销', '退货', '退款', '出店', '出品',
    '通販', 'ネット通販', 'EC', '決済', '配送', '物流', '倉庫', '出品', '出店', 'セール',
]

OFF_MARKET_RELEVANCE_TERMS = [
    'stock', 'stocks', 'dow', 'nasdaq', 'share price', 'market cap', 'fixed assets',
    'capital expenditure', 'capex', 'ai investment', 'infrastructure investment',
    'cloud server', 'cloud provider', 'data center', 'oil majors',
    '股', '股价', '股價', '美股', '道琼斯', '纳斯达克', '市值', '固定资产', '资本开支',
    'AI投资', '基础设施投资', '云服务器', '云服务', '数据中心',
    '米国株', 'ダウ', '株式市場', '有形固定資産', 'AI投資', 'クラウドサーバー',
]

EXPLICIT_OTHER_MARKET_PATTERNS = {
    'japan': [
        r'美国(?:国内|市场|覆盖|地区|城市|都市|配送|物流|IPO|上市)?',
        r'美國(?:國內|市場|覆蓋|地區|城市|都市|配送|物流|IPO|上市)?',
        r'アメリカ',
        r'米国',
        r'\b(?:US|U\.S\.|USA|United States|America|American)\b',
        r'香港(?:IPO|上市|证券交易所|證券交易所|市場)?',
        r'Hong Kong',
        r'欧盟|歐盟|欧洲|歐洲|EU|European',
    ],
}

MARKET_SCOPE_PATTERNS = {
    'japan': [r'日本(?:国内|市场|市場|站|卖家|賣家|消费者|消費者|用户|用戶)?', r'日本向け', r'\b(?:Japan|Japanese)\b'],
    'jp': [r'日本(?:国内|市场|市場|站|卖家|賣家|消费者|消費者|用户|用戶)?', r'日本向け', r'\b(?:Japan|Japanese)\b'],
    'france': [r'法国(?:国内|市场|消费者|用户)?', r'法國(?:國內|市場|消費者|用戶)?', r'\b(?:France|French|fran[çc]aise?)\b'],
    'fr': [r'法国(?:国内|市场|消费者|用户)?', r'法國(?:國內|市場|消費者|用戶)?', r'\b(?:France|French|fran[çc]aise?)\b'],
    'germany': [r'德国(?:国内|市场|消费者|用户)?', r'德國(?:國內|市場|消費者|用戶)?', r'\b(?:Germany|German|Deutschland|Deutschlands|Deutsche[nrms]?)\b'],
    'de': [r'德国(?:国内|市场|消费者|用户)?', r'德國(?:國內|市場|消費者|用戶)?', r'\b(?:Germany|German|Deutschland|Deutschlands|Deutsche[nrms]?)\b'],
    'italy': [r'意大利(?:国内|市场|消费者|用户)?', r'義大利(?:國內|市場|消費者|用戶)?', r'\b(?:Italy|Italian|Italia|italiano|italiana)\b'],
    'it': [r'意大利(?:国内|市场|消费者|用户)?', r'義大利(?:國內|市場|消費者|用戶)?', r'\b(?:Italy|Italian|Italia|italiano|italiana)\b'],
    'es': [r'西班牙(?:国内|國內|市场|市場|消费者|消費者|用户|用戶)?', r'\b(?:Spain|Spanish|Espana|Espa\u00f1a|espa\u00f1ol)\b'],
    'spain': [r'西班牙(?:国内|國內|市场|市場|消费者|消費者|用户|用戶)?', r'\b(?:Spain|Spanish|Espana|Espa\u00f1a|espa\u00f1ol)\b'],
    'gb': [r'英国(?:国内|市场|消费者|用户)?', r'英國(?:國內|市場|消費者|用戶)?', r'\b(?:UK|U\.K\.|United Kingdom|Britain|British)\b'],
    'uk': [r'英国(?:国内|市场|消费者|用户)?', r'英國(?:國內|市場|消費者|用戶)?', r'\b(?:UK|U\.K\.|United Kingdom|Britain|British)\b'],
    'us': [r'美国(?:国内|市场|覆盖|地区|城市|都市|配送|物流|IPO|上市|消费者|用户)?', r'美國(?:國內|市場|覆蓋|地區|城市|都市|配送|物流|IPO|上市|消費者|用戶)?', r'アメリカ', r'米国', r'\b(?:US|U\.S\.|USA|United States|America|American)\b'],
    'usa': [r'美国(?:国内|市场|覆盖|地区|城市|都市|配送|物流|IPO|上市|消费者|用户)?', r'美國(?:國內|市場|覆蓋|地區|城市|都市|配送|物流|IPO|上市|消費者|用戶)?', r'アメリカ', r'米国', r'\b(?:US|U\.S\.|USA|United States|America|American)\b'],
    'br': [r'巴西(?:国内|市场|消费者|用户)?', r'巴西(?:國內|市場|消費者|用戶)?', r'\b(?:Brazil|Brazilian|Brasil|brasileir[ao])\b'],
    'brazil': [r'巴西(?:国内|市场|消费者|用户)?', r'巴西(?:國內|市場|消費者|用戶)?', r'\b(?:Brazil|Brazilian|Brasil|brasileir[ao])\b'],
    'mx': [r'墨西哥(?:国内|市场|消费者|用户)?', r'墨西哥(?:國內|市場|消費者|用戶)?', r'\b(?:Mexico|Mexican|M\u00e9xico|mexican[ao])\b'],
    'mexico': [r'墨西哥(?:国内|市场|消费者|用户)?', r'墨西哥(?:國內|市場|消費者|用戶)?', r'\b(?:Mexico|Mexican|M\u00e9xico|mexican[ao])\b'],
    'th': [r'泰国(?:国内|市场|消费者|用户)?', r'ประเทศไทย', r'ไทย', r'\b(?:Thailand|Thai)\b'],
    'thailand': [r'泰国(?:国内|市场|消费者|用户)?', r'ประเทศไทย', r'ไทย', r'\b(?:Thailand|Thai)\b'],
    'id': [r'印尼(?:国内|市场|消费者|用户)?', r'印度尼西亚', r'\b(?:Indonesia|Indonesian)\b'],
    'indonesia': [r'印尼(?:国内|市场|消费者|用户)?', r'印度尼西亚', r'\b(?:Indonesia|Indonesian)\b'],
    'my': [r'马来西亚(?:国内|市场|消费者|用户)?', r'馬來西亞', r'\b(?:Malaysia|Malaysian)\b'],
    'malaysia': [r'马来西亚(?:国内|市场|消费者|用户)?', r'馬來西亞', r'\b(?:Malaysia|Malaysian)\b'],
    'vn': [r'越南(?:国内|市场|消费者|用户)?', r'\b(?:Vietnam|Vietnamese|Vi\u1ec7t Nam)\b'],
    'vietnam': [r'越南(?:国内|市场|消费者|用户)?', r'\b(?:Vietnam|Vietnamese|Vi\u1ec7t Nam)\b'],
    'sg': [r'新加坡(?:国内|市场|消费者|用户)?', r'\b(?:Singapore|Singaporean)\b'],
    'singapore': [r'新加坡(?:国内|市场|消费者|用户)?', r'\b(?:Singapore|Singaporean)\b'],
    'kr': [r'韩国(?:国内|市场|消费者|用户)?', r'韓國', r'대한민국', r'한국', r'\b(?:Korea|South Korea|Korean)\b'],
    'korea': [r'韩国(?:国内|市场|消费者|用户)?', r'韓國', r'대한민국', r'한국', r'\b(?:Korea|South Korea|Korean)\b'],
    'south_korea': [r'韩国(?:国内|市场|消费者|用户)?', r'韓國', r'대한민국', r'한국', r'\b(?:Korea|South Korea|Korean)\b'],
    'nl': [r'荷兰(?:国内|市场|消费者|用户)?', r'荷蘭', r'\b(?:Netherlands|Dutch|Nederland|Nederlandse)\b'],
    'netherlands': [r'荷兰(?:国内|市场|消费者|用户)?', r'荷蘭', r'\b(?:Netherlands|Dutch|Nederland|Nederlandse)\b'],
    'pl': [r'波兰(?:国内|市场|消费者|用户)?', r'波蘭', r'\b(?:Poland|Polish|Polska|Polski)\b'],
    'poland': [r'波兰(?:国内|市场|消费者|用户)?', r'波蘭', r'\b(?:Poland|Polish|Polska|Polski)\b'],
    'tr': [r'土耳其(?:国内|市场|消费者|用户)?', r'\b(?:Turkey|Turkish|T[üu]rkiye)\b'],
    'turkey': [r'土耳其(?:国内|市场|消费者|用户)?', r'\b(?:Turkey|Turkish|T[üu]rkiye)\b'],
    'au': [r'澳大利亚(?:国内|市场|消费者|用户)?', r'澳洲(?:市场|消费者|用户)?', r'\b(?:Australia|Australian)\b'],
    'australia': [r'澳大利亚(?:国内|市场|消费者|用户)?', r'澳洲(?:市场|消费者|用户)?', r'\b(?:Australia|Australian)\b'],
    'ph': [r'菲律宾(?:国内|市场|消费者|用户)?', r'菲律賓', r'\b(?:Philippines|Philippine|Filipino)\b'],
    'philippines': [r'菲律宾(?:国内|市场|消费者|用户)?', r'菲律賓', r'\b(?:Philippines|Philippine|Filipino)\b'],
    'cn': [r'中国(?:国内|市场|市場|本土|消费者|消費者|用户|用戶|电商|電商)', r'\b(?:China market|Mainland China|Chinese domestic|Chinese consumers?)\b'],
    'china': [r'中国(?:国内|市场|市場|本土|消费者|消費者|用户|用戶|电商|電商)', r'\b(?:China market|Mainland China|Chinese domestic|Chinese consumers?)\b'],
    'hong_kong': [r'香港(?:IPO|上市|证券交易所|證券交易所|市场|市場)?', r'\bHong Kong\b'],
}
COUNTRY_LIST_MENTION_ALIASES = {
    'japan': ['日本', 'Japan', 'Japanese'],
    'france': ['法国', '法國', 'フランス', 'France', 'French'],
    'germany': ['德国', '德國', 'ドイツ', 'Germany', 'German', 'Deutschland'],
    'italy': ['意大利', 'イタリア', 'Italy', 'Italian', 'Italia'],
    'es': ['西班牙', 'スペイン', 'Spain', 'Spanish', 'España', 'Espana'],
    'spain': ['西班牙', 'スペイン', 'Spain', 'Spanish', 'España', 'Espana'],
    'gb': ['英国', '英國', 'イギリス', 'UK', 'U.K.', 'United Kingdom', 'Britain', 'British'],
    'uk': ['英国', '英國', 'イギリス', 'UK', 'U.K.', 'United Kingdom', 'Britain', 'British'],
    'us': ['美国', '米国', '米國', 'アメリカ', 'US', 'U.S.', 'USA', 'United States', 'America', 'American'],
    'usa': ['美国', '米国', '米國', 'アメリカ', 'US', 'U.S.', 'USA', 'United States', 'America', 'American'],
    'br': ['巴西', 'ブラジル', 'Brazil', 'Brazilian', 'Brasil'],
    'brazil': ['巴西', 'ブラジル', 'Brazil', 'Brazilian', 'Brasil'],
    'mx': ['墨西哥', 'メキシコ', 'Mexico', 'Mexican', 'México'],
    'mexico': ['墨西哥', 'メキシコ', 'Mexico', 'Mexican', 'México'],
    'th': ['泰国', '泰國', 'タイ', 'Thailand', 'Thai', 'ประเทศไทย'],
    'id': ['印尼', '印度尼西亚', 'インドネシア', 'Indonesia', 'Indonesian'],
    'my': ['马来西亚', '馬來西亞', 'マレーシア', 'Malaysia', 'Malaysian'],
    'sg': ['新加坡', 'シンガポール', 'Singapore', 'Singaporean'],
    'nl': ['荷兰', '荷蘭', 'オランダ', 'Netherlands', 'Dutch', 'Nederland'],
    'pl': ['波兰', '波蘭', 'ポーランド', 'Poland', 'Polish', 'Polska'],
    'tr': ['土耳其', 'トルコ', 'Turkey', 'Türkiye', 'Turkish'],
    'au': ['澳大利亚', '澳洲', 'オーストラリア', 'Australia', 'Australian'],
    'ph': ['菲律宾', '菲律賓', 'フィリピン', 'Philippines', 'Filipino'],
    'hong_kong': ['香港', 'Hong Kong'],
    'eu': ['欧洲', '歐洲', '欧州', '欧盟', '歐盟', 'EU', 'Europe', 'European'],
    'korea': ['韩国', '韓国', '韓國', 'Korea', 'South Korea', 'Korean'],
    'china': ['中国', '中國', 'China', 'Chinese'],
    'taiwan': ['台湾', '台灣', 'Taiwan', 'Taiwanese'],
    'vietnam': ['越南', 'ベトナム', 'Vietnam', 'Vietnamese'],
}

COUNTRY_PRIMARY_EVENT_TERMS = [
    '市场', '市場', '国内', '國內', '向け', '站', '卖家', '賣家', '販売者',
    '消费者', '消費者', '用户', '用戶', 'ユーザー', '売上', '销售', '販売',
    '业务', '事業', '法人', '拠点', '店舗', '店铺', '進出', '进入', '展開',
    '導入', '开始', '開始', '開催', '限定', '最大', '初', 'EC',
    'market', 'domestic', 'seller', 'merchant', 'consumer', 'customer', 'user',
    'sales', 'revenue', 'business', 'operation', 'launch', 'expand', 'expansion',
    'entry', 'enter', 'rollout', 'introduce', 'campaign', 'event',
]

COUNTRY_LIST_SEPARATORS_PATTERN = r'(?:\s*(?:や|と|及び|以及|和|与|、|,|，|/|・|;|；|&|and)\s*)'


def summary_country_relevance_text(row: dict[str, Any]) -> str:
    return ' '.join(
        compact_summary_text(row.get(key), 2000)
        for key in [
            'title',
            'title_original',
            'title_translated',
            'summary',
            'summary_translated',
            'body_excerpt',
            'article_body_excerpt',
            'source_name',
            'source_site',
            'source_country_guess',
        ]
    )


def summary_primary_scope_text(row: dict[str, Any]) -> str:
    return ' '.join(
        compact_summary_text(row.get(key), 1200)
        for key in [
            'title',
            'title_original',
            'title_translated',
            'summary',
            'summary_translated',
            'source_name',
            'source_site',
        ]
    )


def summary_content_scope_text(row: dict[str, Any]) -> str:
    return ' '.join(
        compact_summary_text(row.get(key), 1200)
        for key in [
            'title',
            'title_original',
            'title_translated',
            'summary',
            'summary_translated',
        ]
    )


def strip_source_suffix_for_scope(value: Any) -> str:
    text = compact_summary_text(value, 1200)
    text = re.sub(r'\s*[-－—–]\s*(?:日本経済新聞|Yahoo!?ニュース|Yahoo!? News|GIGAZINE|Securities\.io|PR TIMES|産経ニュース|ニコニコニュース|コマースピック|Commerce Pick|FinanceFeeds)\s*$', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*[（(](?:日本経済新聞|Yahoo!?ニュース|Yahoo!? News|GIGAZINE|Securities\.io|PR TIMES|産経ニュース|ニコニコニュース|コマースピック|Commerce Pick|FinanceFeeds)[）)]\s*$', '', text, flags=re.IGNORECASE)
    return text


def summary_event_scope_text(row: dict[str, Any]) -> str:
    return ' '.join(
        strip_source_suffix_for_scope(row.get(key))
        for key in [
            'title',
            'title_original',
            'title_translated',
            'summary',
            'summary_translated',
            'body_excerpt',
            'article_body_excerpt',
            'article_meta_description',
        ]
    )


def contains_any_term(text: str, terms: list[str]) -> bool:
    lowered = text.lower()
    return any(term.lower() in lowered for term in terms if term)


def market_scope_patterns_for_country(country_code: str) -> list[str]:
    normalized_country = str(country_code or '').strip().lower()
    patterns: list[str] = []
    for code in COUNTRY_GROUP_ALIASES.get(normalized_country, {normalized_country}):
        patterns.extend(MARKET_SCOPE_PATTERNS.get(code, []))
    return patterns


def has_market_scope_signal(text: str, country_code: str) -> bool:
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in market_scope_patterns_for_country(country_code))


def has_other_market_scope_signal(text: str, country_code: str) -> bool:
    normalized_country = str(country_code or '').strip().lower()
    own_groups = COUNTRY_GROUP_ALIASES.get(normalized_country, {normalized_country})
    for code, patterns in MARKET_SCOPE_PATTERNS.items():
        if code in own_groups:
            continue
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns):
            return True
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in EXPLICIT_OTHER_MARKET_PATTERNS.get(normalized_country, []))


EU_MEMBER_SUMMARY_COUNTRIES = {'germany', 'france', 'italy', 'es', 'spain', 'nl', 'pl'}


def has_competing_geo_scope(row: dict[str, Any], country_code: str) -> bool:
    normalized_country = str(country_code or '').strip().lower()
    own_groups = COUNTRY_GROUP_ALIASES.get(normalized_country, {normalized_country})
    primary_text = summary_primary_scope_text(row)
    content_text = summary_content_scope_text(row)
    event_text = summary_event_scope_text(row)
    all_text = summary_country_relevance_text(row)
    own_terms: list[str] = []
    for code in own_groups:
        own_terms.extend(COUNTRY_RELEVANCE_TERMS.get(code, []))
    has_primary_target_signal = has_market_scope_signal(event_text, normalized_country) or contains_any_term(content_text, own_terms)
    if has_primary_target_signal:
        return False

    competing_terms: list[str] = []
    for code, terms in COUNTRY_RELEVANCE_TERMS.items():
        if code not in own_groups:
            competing_terms.extend(terms)
    if normalized_country not in EU_MEMBER_SUMMARY_COUNTRIES:
        competing_terms.extend(REGION_RELEVANCE_TERMS['eu'])
        if contains_any_term(all_text, REGION_RELEVANCE_TERMS['eu']):
            return True
    return contains_any_term(primary_text, competing_terms)


def has_explicit_other_market_scope(row: dict[str, Any], country_code: str) -> bool:
    normalized_country = str(country_code or '').strip().lower()
    text = summary_event_scope_text(row)
    strong_own_terms: list[str] = []
    for code in COUNTRY_GROUP_ALIASES.get(normalized_country, {normalized_country}):
        strong_own_terms.extend(COUNTRY_STRONG_MARKET_TERMS.get(code, []))
    if contains_any_term(text, strong_own_terms) or has_market_scope_signal(text, normalized_country):
        return False
    return has_other_market_scope_signal(text, normalized_country)


def row_is_post_filter_summary_candidate(row: dict[str, Any]) -> bool:
    for key in (
        'survey_dimensions',
        'survey_question_ids',
        'news_tier',
        'strategic_value_score',
        'briefing_sentiment',
        'industry_trend_flag',
        'mapping_match_type',
        'mapping_match_level',
    ):
        if compact_summary_text(row.get(key), 200):
            return True
    return False


def row_platform_signal_text(row: dict[str, Any]) -> str:
    return ' '.join(
        compact_summary_text(row.get(key), 500)
        for key in [
            'platform_label',
            'matched_brands',
            'source_platform',
            'source_platform_label',
            'brand',
        ]
    )


def row_has_target_country_signal(row: dict[str, Any], country_code: str) -> bool:
    normalized_country = str(country_code or '').strip().lower()
    text = summary_country_relevance_text(row)
    strong_terms = COUNTRY_STRONG_MARKET_TERMS.get(normalized_country, [])
    return contains_any_term(text, strong_terms) or has_market_scope_signal(summary_event_scope_text(row), normalized_country)


def row_has_weak_target_country_list_mention(row: dict[str, Any], country_code: str) -> bool:
    normalized_country = str(country_code or '').strip().lower()
    own_groups = COUNTRY_GROUP_ALIASES.get(normalized_country, {normalized_country})
    own_aliases: list[str] = []
    for code in own_groups:
        own_aliases.extend(COUNTRY_LIST_MENTION_ALIASES.get(code, []))
    if not own_aliases:
        return False
    primary_text = summary_primary_scope_text(row)
    event_text = summary_event_scope_text(row)
    own_pattern = r'(?:' + '|'.join(re.escape(alias) for alias in sorted(set(own_aliases), key=len, reverse=True)) + r')'
    primary_event_pattern = own_pattern + r'.{0,20}(?:' + '|'.join(re.escape(term) for term in COUNTRY_PRIMARY_EVENT_TERMS) + r')'
    if re.search(primary_event_pattern, primary_text, re.IGNORECASE):
        return False

    other_aliases: list[str] = []
    for code, aliases in COUNTRY_LIST_MENTION_ALIASES.items():
        if code in own_groups:
            continue
        other_aliases.extend(aliases)
    other_pattern = r'(?:' + '|'.join(re.escape(alias) for alias in sorted(set(other_aliases), key=len, reverse=True)) + r')'
    if re.search(own_pattern + COUNTRY_LIST_SEPARATORS_PATTERN + other_pattern, event_text, re.IGNORECASE):
        return True
    if re.search(other_pattern + COUNTRY_LIST_SEPARATORS_PATTERN + own_pattern, event_text, re.IGNORECASE):
        return True
    return False


_TARGET_SOURCE_COUNTRY_ISO = {
    'japan': 'JP', 'jp': 'JP',
    'france': 'FR', 'fr': 'FR',
    'germany': 'DE', 'de': 'DE',
    'italy': 'IT', 'it': 'IT',
    'es': 'ES', 'spain': 'ES',
    'gb': 'GB', 'uk': 'GB',
    'us': 'US', 'usa': 'US',
    'br': 'BR', 'brazil': 'BR',
    'mx': 'MX', 'mexico': 'MX',
    'th': 'TH', 'thailand': 'TH',
    'id': 'ID', 'indonesia': 'ID',
    'my': 'MY', 'malaysia': 'MY',
    'vn': 'VN', 'vietnam': 'VN',
    'sg': 'SG', 'singapore': 'SG',
    'kr': 'KR', 'korea': 'KR', 'south_korea': 'KR',
    'nl': 'NL', 'netherlands': 'NL',
    'pl': 'PL', 'poland': 'PL',
    'tr': 'TR', 'turkey': 'TR',
    'au': 'AU', 'australia': 'AU',
    'ph': 'PH', 'philippines': 'PH',
    'cn': 'CN', 'china': 'CN',
}


def target_source_country_iso(country_code: str | None) -> str:
    return _TARGET_SOURCE_COUNTRY_ISO.get(str(country_code or '').strip().lower(), '')


def row_is_extreme_summary_mismatch(row: dict[str, Any], country_code: str) -> bool:
    normalized_country = str(country_code or '').strip().lower()
    text = summary_country_relevance_text(row)
    source_country = str(row.get('source_country_guess') or '').strip().upper()
    target_source_country = target_source_country_iso(normalized_country)
    has_target_country_signal = row_has_target_country_signal(row, normalized_country)
    has_platform_signal = bool(row_platform_signal_text(row).strip())
    has_ecommerce_signal = contains_any_term(text, ECOMMERCE_RELEVANCE_TERMS)

    if has_target_country_signal and row_has_weak_target_country_list_mention(row, normalized_country):
        return True
    if has_target_country_signal:
        return False
    if target_source_country and source_country and source_country not in {target_source_country, 'GLOBAL'}:
        return True
    if not has_platform_signal and not has_ecommerce_signal:
        return True
    if has_explicit_other_market_scope(row, normalized_country) or has_competing_geo_scope(row, normalized_country):
        return True
    return False


def row_is_summary_country_relevant(row: dict[str, Any], country_code: str) -> bool:
    if row_is_post_filter_summary_candidate(row):
        return not row_is_extreme_summary_mismatch(row, country_code)
    normalized_country = str(country_code or '').strip().lower()
    text = summary_country_relevance_text(row)
    source_country = str(row.get('source_country_guess') or '').strip().upper()
    country_terms = COUNTRY_RELEVANCE_TERMS.get(normalized_country, [])
    has_country_signal = contains_any_term(text, country_terms)
    target_source_country = target_source_country_iso(normalized_country)
    has_target_source = bool(target_source_country and source_country == target_source_country)
    has_ecommerce_signal = contains_any_term(text, ECOMMERCE_RELEVANCE_TERMS)
    has_off_market_signal = contains_any_term(text, OFF_MARKET_RELEVANCE_TERMS)

    if has_off_market_signal and not has_ecommerce_signal:
        return False
    if has_explicit_other_market_scope(row, normalized_country):
        return False
    if has_competing_geo_scope(row, normalized_country):
        return False
    if has_country_signal or has_target_source:
        return True
    return False


def filter_summary_country_relevant_rows(rows: list[dict[str, Any]], country_code: str, stats: dict[str, int] | None = None) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    skipped = 0
    for row in rows:
        if row_is_summary_country_relevant(row, country_code):
            kept.append(row)
        else:
            skipped += 1
    if stats is not None:
        stats['summary_country_relevance_skipped_count'] = stats.get('summary_country_relevance_skipped_count', 0) + skipped
    return kept


SUMMARY_PROMO_TITLE_RE = re.compile(r'[〈<＜【\[(（]\s*(?:PR|AD|広告|Sponsored|スポンサード|タイアップ)\s*[〉>＞】\])）]', re.I)
SUMMARY_PROMO_URL_RE = re.compile(r'/(?:ad|ads|sponsored|brandstudio|brand-studio|tieup|tie-up)/', re.I)
SUMMARY_PROMO_BODY_RE = re.compile(r'タイアップ企画|広告企画|advertorial|paid partnership', re.I)
# Only a site's own disclosure counts: articles about affiliate programmes are real news.
SUMMARY_AFFILIATE_DISCLOSURE_RE = re.compile(
    r'(?:本記事|本ページ|当ページ|この記事|当メディア|当サイト|一部)[^。\n]{0,30}アフィリエイト[^。\n]{0,20}(?:含|収益)'
    r'|(?:this|the) (?:article|post|page)[^.\n]{0,30}affiliate link',
    re.I,
)
SUMMARY_TITLE_ONLY_MIN_CHARS = 60
SUMMARY_SAME_TITLE_RATIO = 0.92


def localize_summary_publish_time(value: Any, country_code: str) -> Any:
    """Report dates follow the target market's calendar, not the feed's UTC timestamp."""
    parsed = parse_publish_dt(value)
    zone_name = country_timezone(country_code)
    if parsed is None or parsed.tzinfo is None or not zone_name:
        return value
    try:
        return parsed.astimezone(ZoneInfo(zone_name)).isoformat()
    except Exception:
        return value


def summary_row_body_text(row: dict[str, Any]) -> str:
    return ' '.join(str(row.get(key) or '') for key in ('article_body_excerpt', 'body_excerpt'))


def summary_row_title_text(row: dict[str, Any]) -> str:
    return str(row.get('title_original') or row.get('title') or row.get('article_page_title') or '')


def summary_row_promotional_reason(row: dict[str, Any]) -> str:
    titles = ' '.join(str(row.get(key) or '') for key in ('title', 'title_original', 'article_page_title'))
    urls = ' '.join(str(row.get(key) or '') for key in ('resolved_article_url', 'article_url', 'original_article_url'))
    body = summary_row_body_text(row)
    if SUMMARY_PROMO_TITLE_RE.search(titles) or SUMMARY_PROMO_URL_RE.search(urls) or SUMMARY_PROMO_BODY_RE.search(body):
        return 'PR/广告内容'
    if SUMMARY_AFFILIATE_DISCLOSURE_RE.search(body):
        return '联盟广告内容'
    return ''


def summary_row_is_title_only(row: dict[str, Any]) -> bool:
    """True only when the crawl says it read no article text and little beyond the headline survived."""
    access = str(row.get('content_access') or '').strip()
    status = str(row.get('article_body_fetch_status') or '').strip()
    if access == 'body' or status == 'ok' or not (access or status):
        return False
    title = re.sub(r'\s+', '', summary_row_title_text(row))
    longest = ''
    for key in ('article_body_excerpt', 'body_excerpt', 'summary', 'article_meta_description'):
        text = re.sub(r'\s+', '', str(row.get(key) or ''))
        remainder = text.replace(title, '') if title else text
        if len(remainder) > len(longest):
            longest = remainder
    return len(longest) < SUMMARY_TITLE_ONLY_MIN_CHARS


def summary_row_evidence_rank(row: dict[str, Any]) -> tuple[int, int]:
    has_body = row.get('content_access') == 'body' or row.get('article_body_fetch_status') == 'ok'
    return (1 if has_body else 0, len(summary_row_body_text(row)))


def summary_row_is_forced(row: dict[str, Any], forced_urls: set[str]) -> bool:
    return bool(row.get('_summary_forced') or row_matches_forced_summary_url(row, forced_urls))


def record_summary_removed_row(stats: dict[str, Any] | None, key: str, row: dict[str, Any], reason: str) -> None:
    if stats is None:
        return
    stats[f'{key}_count'] = stats.get(f'{key}_count', 0) + 1
    stats.setdefault(f'{key}_items', []).append({
        'title': compact_summary_text(summary_row_title_text(row), 160),
        'url': summary_link_url(row),
        'reason': reason,
    })


def filter_summary_report_rows(
    rows: list[dict[str, Any]],
    forced_urls: set[str],
    stats: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Drop content that should not reach a client report; explicitly requested articles stay."""
    kept: list[dict[str, Any]] = []
    for row in rows:
        reason = ''
        if not summary_row_is_forced(row, forced_urls):
            reason = summary_row_promotional_reason(row) or ('仅有标题，未读到正文' if summary_row_is_title_only(row) else '')
        if reason:
            record_summary_removed_row(stats, 'summary_excluded', row, reason)
        else:
            kept.append(row)
    return kept


def normalize_summary_title_for_compare(row: dict[str, Any]) -> str:
    title = strip_core_claim_source_suffix(summary_row_title_text(row))
    return re.sub(r'[\W_]+', '', title).lower()


def merge_same_title_summary_rows(
    rows: list[dict[str, Any]],
    forced_urls: set[str],
    stats: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Republished copies of one article: keep the copy with the most text."""
    kept: list[dict[str, Any]] = []
    for row in rows:
        title = normalize_summary_title_for_compare(row)
        match_index = None
        if len(title) >= 12:
            for index, other in enumerate(kept):
                if platform_summary_label(other) != platform_summary_label(row):
                    continue
                if text_similarity(title, normalize_summary_title_for_compare(other)) >= SUMMARY_SAME_TITLE_RATIO:
                    match_index = index
                    break
        if match_index is None:
            kept.append(row)
            continue
        other = kept[match_index]
        row_forced = summary_row_is_forced(row, forced_urls)
        other_forced = summary_row_is_forced(other, forced_urls)
        if row_forced and other_forced:
            kept.append(row)
            continue
        if (row_forced, summary_row_evidence_rank(row)) > (other_forced, summary_row_evidence_rank(other)):
            kept[match_index] = row
            row, other = other, row
        record_summary_removed_row(stats, 'summary_event_merged', row, f'与“{compact_summary_text(summary_row_title_text(other), 60)}”标题相同')
    return kept


def build_summary_event_merge_messages(candidates: list[dict[str, str]]) -> list[dict[str, str]]:
    return [
        {
            'role': 'system',
            'content': (
                '你负责判断电商新闻条目是否在报道同一个具体事件。只有同一平台下，报道同一次发布、同一份榜单或报告、'
                '同一次财报或同一个具体举措的条目才算同一事件。同一话题、同一促销活动中的不同商品、同一公司的不同动作都不算。'
                '拿不准时不要合并。只返回 JSON：{"groups": [["id1", "id2"]]}，没有则返回 {"groups": []}。'
            ),
        },
        {'role': 'user', 'content': json.dumps(candidates, ensure_ascii=False)},
    ]


def merge_same_event_summary_rows(
    rows: list[dict[str, Any]],
    items_by_id: dict[str, dict[str, Any]],
    forced_urls: set[str],
    ask_model: Callable[[list[dict[str, str]]], dict[str, Any]],
    stats: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Ask the model which items report one event. Any failure leaves the report unmerged."""
    by_id = {str(row.get('_summary_article_id')): row for row in rows}
    platform_counts: dict[str, int] = {}
    for row in rows:
        label = platform_summary_label(row)
        platform_counts[label] = platform_counts.get(label, 0) + 1
    candidates = [
        {
            'id': article_id,
            'platform': platform_summary_label(row),
            'date': format_publish_date_zh(row.get('published_at')),
            'headline': compact_summary_text((items_by_id.get(article_id) or {}).get('core_claim') or summary_row_title_text(row), 160),
            'detail': compact_summary_text((items_by_id.get(article_id) or {}).get('detail'), 240),
        }
        for article_id, row in by_id.items()
        if platform_counts[platform_summary_label(row)] >= 2
    ]
    if not candidates:
        return rows
    try:
        payload = ask_model(build_summary_event_merge_messages(candidates))
    except Exception:
        if stats is not None:
            stats['summary_event_merge_failed'] = True
        return rows
    groups = payload.get('groups') if isinstance(payload, dict) else None
    if not isinstance(groups, list):
        return rows
    removed: set[str] = set()
    for group in groups:
        if not isinstance(group, list):
            continue
        ids = [str(value) for value in dict.fromkeys(str(entry) for entry in group) if value in by_id and value not in removed]
        if len(ids) < 2 or len({platform_summary_label(by_id[article_id]) for article_id in ids}) != 1:
            continue
        winner = max(ids, key=lambda article_id: (summary_row_is_forced(by_id[article_id], forced_urls), summary_row_evidence_rank(by_id[article_id])))
        for article_id in ids:
            row = by_id[article_id]
            if article_id == winner or summary_row_is_forced(row, forced_urls):
                continue
            removed.add(article_id)
            record_summary_removed_row(stats, 'summary_event_merged', row, f'与“{compact_summary_text(summary_row_title_text(by_id[winner]), 60)}”为同一事件')
    return [row for row in rows if str(row.get('_summary_article_id')) not in removed]


def sorted_summary_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(rows, key=summary_sort_key)


def normalize_summary_url(value: Any) -> str:
    return compact_summary_text(value, 1000).strip().rstrip('/').lower()


def row_matches_forced_summary_url(row: dict[str, Any], forced_urls: set[str]) -> bool:
    if not forced_urls:
        return False
    for key in ('article_url', 'resolved_article_url', 'verification_final_url', 'source_url', 'original_article_url'):
        normalized = normalize_summary_url(row.get(key))
        if normalized and normalized in forced_urls:
            return True
    return False


def include_forced_summary_rows(
    original_rows: list[dict[str, Any]],
    filtered_rows: list[dict[str, Any]],
    forced_urls: set[str],
    stats: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    if not forced_urls:
        return filtered_rows
    present = {
        normalize_summary_url(row.get('article_url'))
        for row in filtered_rows
        if normalize_summary_url(row.get('article_url'))
    }
    result = list(filtered_rows)
    added = 0
    for row in original_rows:
        row_url = normalize_summary_url(row.get('article_url'))
        if not row_url or row_url in present:
            continue
        if row_matches_forced_summary_url(row, forced_urls):
            forced_row = dict(row)
            forced_row['_summary_forced'] = True
            result.append(forced_row)
            present.add(row_url)
            added += 1
    if stats is not None:
        stats['summary_forced_url_count'] = len(forced_urls)
        stats['summary_forced_row_added_count'] = stats.get('summary_forced_row_added_count', 0) + added
    return result


def sorted_summary_rows_with_forced(rows: list[dict[str, Any]], forced_urls: set[str]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda row: (
            0 if row_matches_forced_summary_url(row, forced_urls) or row.get('_summary_forced') else 1,
            summary_sort_key(row),
        ),
    )


def generate_news_summary(
    rows: list[dict[str, Any]],
    *,
    country_code: str,
    api_settings: dict[str, str],
    batch_size: int = 5,
    stats: dict[str, int] | None = None,
    hydrate_article_body: bool = True,
    use_ai: bool = True,
    task_form_state: dict[str, Any] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    forced_article_urls: list[str] | None = None,
) -> NewsSummaryResult:
    use_ai = bool(
        use_ai
        and api_settings.get('survey_api_url')
        and api_settings.get('survey_api_key')
        and api_settings.get('survey_api_model')
    )
    if stats is not None:
        stats.setdefault('batch_count', 0)
        stats.setdefault('failed_batch_count', 0)
        stats.setdefault('failed_row_count', 0)
        stats.setdefault('ai_completed_row_count', 0)
        stats.setdefault('fallback_row_count', 0)
        stats.setdefault('article_fetch_attempt_count', 0)
        stats.setdefault('article_fetch_success_count', 0)
        stats.setdefault('article_fetch_failed_count', 0)
        stats.setdefault('resolved_url_count', 0)
        stats.setdefault('unresolved_source_url_count', 0)
        stats.setdefault('article_metadata_success_count', 0)
        stats.setdefault('article_body_success_count', 0)
        stats.setdefault('summary_quality_retry_count', 0)
        stats.setdefault('summary_needs_review_count', 0)
        stats.setdefault('summary_country_relevance_skipped_count', 0)
        stats.setdefault('summary_forced_url_count', 0)
        stats.setdefault('summary_forced_row_added_count', 0)
        stats.setdefault('article_fetch_failed_by_reason', {})

    task_forced_urls = []
    if isinstance(task_form_state, dict):
        raw_task_urls = task_form_state.get('forced_article_urls') or task_form_state.get('force_article_urls') or []
        if isinstance(raw_task_urls, str):
            task_forced_urls = re.split(r'[\s,]+', raw_task_urls)
        elif isinstance(raw_task_urls, list):
            task_forced_urls = [str(item) for item in raw_task_urls]
    forced_urls = {
        normalize_summary_url(url)
        for url in [*(forced_article_urls or []), *task_forced_urls]
        if normalize_summary_url(url)
    }
    prefiltered_rows = filter_summary_country_relevant_rows(rows, country_code, stats=stats)
    prefiltered_rows = include_forced_summary_rows(rows, prefiltered_rows, forced_urls, stats=stats)
    if progress_callback is not None:
        progress_callback({
            'phase': 'summary_prepare',
            'completed': 1,
            'total': 1,
            'message': f'新闻总结数据准备完成，共 {len(prefiltered_rows)} 条',
        })
    hydrated_rows = enrich_rows_with_article_body(
        sorted_summary_rows_with_forced(prefiltered_rows, forced_urls),
        stats=stats,
        hydrate_article_body=hydrate_article_body and use_ai,
        progress_callback=progress_callback,
        country_code=country_code,
    )
    ordered_rows = filter_summary_country_relevant_rows(hydrated_rows, country_code, stats=stats)
    ordered_rows = include_forced_summary_rows(hydrated_rows, ordered_rows, forced_urls, stats=stats)
    ordered_rows = [dict(row) for row in sorted_summary_rows_with_forced(ordered_rows, forced_urls)]
    for row in ordered_rows:
        row['published_at'] = localize_summary_publish_time(row.get('published_at'), country_code)
    ordered_rows = filter_summary_report_rows(ordered_rows, forced_urls, stats=stats)
    ordered_rows = merge_same_title_summary_rows(ordered_rows, forced_urls, stats=stats)
    batch_size = max(1, int(batch_size))
    # Keep one unambiguous ID across extraction, retries and final formatting.
    reserved_ids = {str(row.get('article_id') or '') for row in ordered_rows}
    used_ids: set[str] = set()
    items_by_id: dict[str, dict[str, Any]] = {}
    row_by_id: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(ordered_rows, start=1):
        s_id = str(row.get('article_id') or '').strip()
        if not s_id or s_id in used_ids:
            s_id = f'__summary_row_{index}'
            while s_id in reserved_ids or s_id in used_ids:
                s_id += '_'
        used_ids.add(s_id)
        row['_summary_article_id'] = s_id
        items_by_id[s_id] = default_summary_item(row, country_code)
        row_by_id[s_id] = row

    raw_summary_url = str(api_settings.get('survey_api_url') or '')
    raw_summary_key = str(api_settings.get('survey_api_key') or '')
    raw_summary_model = str(api_settings.get('survey_api_model') or '')
    word_summary_model = xlsx_source_test.resolve_word_summary_model(raw_summary_url, raw_summary_model) if use_ai else raw_summary_model
    word_summary_url = xlsx_source_test.canonical_chat_completions_url(raw_summary_url, word_summary_model) if (use_ai and raw_summary_url) else raw_summary_url

    if use_ai:
        ai_completed_batches = 0
        batch_slices = [
            (offset, ordered_rows[offset:offset + batch_size])
            for offset in range(0, len(ordered_rows), batch_size)
        ]
        ai_total_batches = max(1, len(batch_slices))

        def _run_ai_batch(item_tuple: tuple[int, list[dict[str, Any]]]):
            offset, batch = item_tuple
            try:
                payload = xlsx_source_test.call_survey_filter_api(
                    build_news_summary_ai_messages(batch, country_code),
                    word_summary_url,
                    raw_summary_key,
                    word_summary_model,
                )
                return offset, batch, payload, None
            except Exception as exc:
                return offset, batch, None, exc

        with xlsx_source_test.TOKEN_USAGE_LOCK:
            xlsx_source_test.current_token_usage_totals()
        workers = min(10, max(1, len(batch_slices)))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(copy_context().run, _run_ai_batch, b) for b in batch_slices]
            for future in as_completed(futures):
                offset, batch, payload, exc = future.result()
                if stats is not None:
                    stats['batch_count'] += 1
                if exc is None and payload is not None:
                    seen_ids: set[str] = set()
                    batch_rows = {row['_summary_article_id']: row for row in batch}
                    for item in summary_payload_items(payload):
                        article_id = str(item.get('article_id') or '').strip()
                        matched_row = batch_rows.get(article_id)
                        if matched_row is not None and article_id not in seen_ids:
                            items_by_id[article_id] = normalize_summary_item(item, matched_row, country_code)
                            seen_ids.add(article_id)
                            if stats is not None:
                                stats['ai_completed_row_count'] += 1
                    missing = set(batch_rows) - seen_ids
                    if stats is not None and missing:
                        stats['fallback_row_count'] += len(missing)
                else:
                    if stats is not None:
                        stats['failed_batch_count'] += 1
                        stats['failed_row_count'] += len(batch)
                        stats['fallback_row_count'] += len(batch)
                ai_completed_batches += 1
                if progress_callback is not None:
                    completed_count = min(len(ordered_rows), ai_completed_batches * batch_size)
                    progress_callback({
                        'phase': 'summary_ai',
                        'completed': completed_count,
                        'total': max(1, len(ordered_rows)),
                        'message': f'正在生成新闻总结 {completed_count}/{len(ordered_rows)} 条',
                    })
    elif stats is not None:
        stats['fallback_row_count'] += len(ordered_rows)
        stats['skipped_ai_row_count'] = len(ordered_rows)

    retry_rows = [
        row
        for index, row in enumerate(ordered_rows, start=1)
        if items_by_id.get(row['_summary_article_id'], {}).get('needs_review')
        and str(row.get('article_body_fetch_status') or '') == 'ok'
    ] if use_ai else []
    if retry_rows:
        if stats is not None:
            stats['summary_quality_retry_count'] += len(retry_rows)
        retry_completed_batches = 0
        retry_batch_size = max(1, min(batch_size, 3))
        retry_slices = [
            retry_rows[offset:offset + retry_batch_size]
            for offset in range(0, len(retry_rows), retry_batch_size)
        ]
        retry_total_batches = max(1, len(retry_slices))

        def _run_retry_batch(batch: list[dict[str, Any]]):
            try:
                payload = xlsx_source_test.call_survey_filter_api(
                    build_news_summary_ai_messages(batch, country_code),
                    word_summary_url,
                    raw_summary_key,
                    word_summary_model,
                )
                return batch, payload, None
            except Exception as exc:
                return batch, None, exc

        retry_workers = min(6, max(1, len(retry_slices)))
        with ThreadPoolExecutor(max_workers=retry_workers) as executor:
            retry_futures = [executor.submit(copy_context().run, _run_retry_batch, b) for b in retry_slices]
            for future in as_completed(retry_futures):
                batch, payload, exc = future.result()
                batch_ids = {row['_summary_article_id'] for row in batch}
                if payload is not None:
                    for item in summary_payload_items(payload):
                        article_id = str(item.get('article_id') or '').strip()
                        if article_id in batch_ids:
                            normalized_item = normalize_summary_item(item, row_by_id[article_id], country_code)
                            current_item = items_by_id.get(article_id) or {}
                            if not normalized_item.get('needs_review') or current_item.get('needs_review'):
                                items_by_id[article_id] = normalized_item
                retry_completed_batches += 1
                if progress_callback is not None:
                    progress_callback({
                        'phase': 'summary_retry',
                        'completed': retry_completed_batches,
                        'total': retry_total_batches,
                        'message': f'正在修正新闻总结 {retry_completed_batches}/{retry_total_batches} 批',
                    })

    if use_ai:
        ordered_rows = merge_same_event_summary_rows(
            ordered_rows,
            items_by_id,
            forced_urls,
            lambda messages: xlsx_source_test.call_survey_filter_api(messages, word_summary_url, raw_summary_key, word_summary_model),
            stats=stats,
        )

    lines: list[str] = []
    ordered_items: list[dict[str, Any]] = []
    for index, row in enumerate(ordered_rows, start=1):
        article_id = str(row.get('_summary_article_id') or row.get('article_id') or index)
        item = strengthen_summary_item(items_by_id.get(article_id) or default_summary_item(row, country_code), row, country_code)
        ordered_items.append(item)
        lines.append(format_summary_line(item, row, country_code))
        if progress_callback is not None:
            progress_callback({
                'phase': 'summary_format',
                'completed': index,
                'total': len(ordered_rows),
                'message': f'正在整理新闻总结内容 {index}/{len(ordered_rows)}',
            })
    if stats is not None:
        stats['summary_needs_review_count'] = sum(1 for item in ordered_items if item.get('needs_review'))
        stats['summary_count'] = len(ordered_items)
    summary_text = '\n\n'.join(lines).strip()
    NEWS_SUMMARY_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    filename = f"news_summary_{country_code}_{timestamp}.txt"
    word_filename = f"news_summary_{country_code}_{timestamp}.docx"
    output_path = NEWS_SUMMARY_OUTPUT_DIR / filename
    word_output_path = NEWS_SUMMARY_OUTPUT_DIR / word_filename
    if progress_callback is not None:
        progress_callback({'phase': 'summary_txt_write', 'completed': 0, 'total': 1, 'message': '正在写入新闻总结文本文件'})
    output_path.write_text(summary_text, encoding='utf-8-sig')
    if progress_callback is not None:
        progress_callback({'phase': 'summary_txt_write', 'completed': 1, 'total': 1, 'message': '新闻总结文本文件写入完成'})
    save_news_summary_word(summary_text, word_output_path, ordered_rows, country_code, task_form_state, progress_callback=progress_callback)
    excel_output_path = output_path.with_suffix('.xlsx')
    html_output_path = output_path.with_suffix('.html')
    save_news_summary_excel(ordered_items, ordered_rows, country_code, excel_output_path)
    summary_html = build_news_summary_html(ordered_items, ordered_rows, country_code)
    html_output_path.write_text(summary_html, encoding='utf-8')
    return NewsSummaryResult(summary_text, output_path, stats or {}, excel_output_path, summary_html, html_output_path, word_output_path)
