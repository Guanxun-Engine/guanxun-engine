from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import runtime_paths

DEFAULT_COUNTRY_CODE = "japan"
PROJECT_ROOT = Path(__file__).resolve().parent
CUSTOM_COUNTRY_CONFIG_PATH = runtime_paths.custom_country_config_path()
runtime_paths.ensure_from_template(CUSTOM_COUNTRY_CONFIG_PATH, PROJECT_ROOT / "country_configs_custom.json")
COUNTRY_DATA_DIRNAME = "country_data"


def _normalize_country_token(value: str | None) -> str:
    normalized = str(value or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9_-]+", "_", normalized)
    normalized = re.sub(r"_+", "_", normalized).strip("_-")
    return normalized


def default_country_data_dir(country_code: str) -> str:
    normalized_code = _normalize_country_token(country_code)
    return f"{COUNTRY_DATA_DIRNAME}/{normalized_code}" if normalized_code else COUNTRY_DATA_DIRNAME


def default_country_file_paths(country_code: str) -> dict[str, str]:
    base_dir = default_country_data_dir(country_code)
    return {
        "xlsx_path": f"{base_dir}/source_survey.xlsx",
        "extra_sources_path": f"{base_dir}/extra_sources.json",
        "adapter_configs_path": f"{base_dir}/site_adapter_configs.json",
        "site_credentials_path": f"{base_dir}/site_credentials.json",
        "source_capability_cache_path": f"{base_dir}/source_capability_cache.json",
    }


GB_DEFAULT_PLATFORM_LABELS = [
    "Amazon",
    "Argos",
    "Currys",
    "eBay",
    "SHEIN",
    "TEMU",
    "TikTok Shop",
    "Instagram",
    "Whatnot",
]


GB_PLATFORM_SEARCH_TERM_OVERRIDES = {
    "TikTok Shop": ["TikTok Shop", "TikTok Shop UK", "TikTok Shop GB", "TikTok Shop United Kingdom", "TikTok UK", "TikTok GB", "TTS", "TTS UK", "TTS GB"],
    "Amazon": ["Amazon", "Amazon UK", "Amazon GB", "Amazon United Kingdom", "Amazon.co.uk", "amazon.co.uk"],
    "Argos": ["Argos", "Argos UK", "Argos.co.uk", "argos.co.uk", "Sainsbury's Argos"],
    "Currys": ["Currys", "Currys UK", "Currys.co.uk", "currys.co.uk", "Currys PC World"],
    "eBay": ["eBay", "eBay UK", "eBay GB", "eBay United Kingdom", "ebay.co.uk"],
    "SHEIN": ["SHEIN", "SHEIN UK", "SHEIN GB", "SHEIN United Kingdom", "Shein"],
    "TEMU": ["TEMU", "Temu", "TEMU UK", "Temu UK", "TEMU GB", "Temu GB", "TEMU United Kingdom", "Temu United Kingdom"],
    "Instagram": ["Instagram", "Instagram UK", "Instagram GB", "Instagram Shopping", "Instagram Shopping UK", "Instagram Shopping GB", "Instagram Shop", "Instagram Shop UK", "Instagram Shop GB", "Instagram DTC", "Instagram DTC UK", "Instagram DTC GB", "IG", "IG UK", "IG GB", "INS", "INS UK", "INS GB", "INS-DTC", "INS-DTC UK", "INS-DTC GB"],
    "Whatnot": ["Whatnot", "Whatnot UK", "Whatnot GB", "Whatnot United Kingdom", "Whatno"],
    "Whatno": ["Whatnot", "Whatnot UK", "Whatnot GB", "Whatnot United Kingdom", "Whatno"],
}


US_DEFAULT_PLATFORM_LABELS = [
    "Amazon",
    "Walmart",
    "Target",
    "eBay",
    "SHEIN",
    "TEMU",
    "TikTok Shop",
    "Instagram",
    "Whatnot",
    "Shopify",
    "Etsy",
    "Costco",
    "Best Buy",
    "Wayfair",
    "Poshmark",
]


US_PLATFORM_SEARCH_TERM_OVERRIDES = {
    "TikTok Shop": ["TikTok Shop", "TikTok Shop US", "TikTok Shop USA", "TikTok Shop United States", "TikTok US", "TikTok USA", "TTS", "TTS US", "TTS USA"],
    "Amazon": ["Amazon", "Amazon US", "Amazon USA", "Amazon United States", "Amazon.com", "amazon.com"],
    "Walmart": ["Walmart", "Walmart US", "Walmart.com", "walmart.com", "Walmart+", "Wal-Mart"],
    "Target": ["Target", "Target US", "Target.com", "target.com", "Target Circle"],
    "eBay": ["eBay", "eBay US", "eBay USA", "eBay United States", "ebay.com"],
    "SHEIN": ["SHEIN", "SHEIN US", "SHEIN USA", "SHEIN United States", "Shein"],
    "TEMU": ["TEMU", "Temu", "TEMU US", "Temu US", "TEMU USA", "Temu USA", "TEMU United States", "Temu United States"],
    "Instagram": ["Instagram", "Instagram US", "Instagram USA", "Instagram United States", "Instagram Shopping", "Instagram Shopping US", "Instagram Shopping USA", "Instagram Shop", "Instagram Shop US", "Instagram Shop USA", "Instagram DTC", "Instagram DTC US", "Instagram DTC USA", "IG", "IG US", "IG USA", "INS", "INS US", "INS USA", "INS-DTC", "INS-DTC US", "INS-DTC USA"],
    "Whatnot": ["Whatnot", "Whatnot US", "Whatnot USA", "Whatnot United States", "Whatno"],
    "Whatno": ["Whatnot", "Whatnot US", "Whatnot USA", "Whatnot United States", "Whatno"],
    "Shopify": ["Shopify", "Shopify US", "Shopify USA", "Shopify United States", "shopify.com"],
    "Etsy": ["Etsy", "Etsy US", "Etsy USA", "Etsy United States", "etsy.com"],
    "Costco": ["Costco", "Costco US", "Costco USA", "Costco United States", "costco.com"],
    "Best Buy": ["Best Buy", "Best Buy US", "Best Buy USA", "Best Buy United States", "bestbuy.com"],
    "Wayfair": ["Wayfair", "Wayfair US", "Wayfair USA", "Wayfair United States", "wayfair.com"],
    "Poshmark": ["Poshmark", "Poshmark US", "Poshmark USA", "Poshmark United States", "poshmark.com"],
}


US_OFFICIAL_SOURCES = {
    "Amazon": {
        "label": "About Amazon US",
        "url": "https://www.aboutamazon.com/news",
    },
    "Walmart": {
        "label": "Walmart Corporate News",
        "url": "https://corporate.walmart.com/news",
    },
    "Target": {
        "label": "Target News & Features",
        "url": "https://corporate.target.com/news-features",
    },
    "eBay": {
        "label": "eBay Inc News",
        "url": "https://www.ebayinc.com/stories/news/",
    },
    "SHEIN": {
        "label": "SHEIN Group Newsroom",
        "url": "https://www.sheingroup.com/newsroom/",
    },
    "TikTok/TikTok Shop": {
        "label": "TikTok Newsroom US",
        "url": "https://newsroom.tiktok.com/en-us",
    },
    "Shopify": {
        "label": "Shopify News",
        "url": "https://www.shopify.com/news",
    },
}


BR_DEFAULT_PLATFORM_LABELS = [
    "Mercado Libre",
    "Shopee",
    "Amazon",
    "Magazine Luiza",
    "Shein",
    "TEMU",
    "TikTok Shop",
]


BR_PLATFORM_SEARCH_TERM_OVERRIDES = {
    "TikTok Shop": ["TikTok Shop", "TikTok Shop BR", "TikTok Shop Brasil", "TikTok Shop Brazil", "TikTok BR", "TikTok Brasil", "TTS", "TTS BR", "TTS Brasil"],
    "Mercado Libre": ["Mercado Libre", "Mercado Livre", "Mercado Livre BR", "Mercado Livre Brasil", "Mercado Livre Brazil", "Mercado Libre BR", "Mercado Libre Brasil", "Mercado Libre Brazil", "mercadolivre.com.br"],
    "Shopee": ["Shopee", "Shopee BR", "Shopee Brasil", "Shopee Brazil", "shopee.com.br"],
    "Amazon": ["Amazon", "Amazon Brasil", "Amazon BR", "Amazon.com.br", "amazon.com.br"],
    "Magazine Luiza": ["Magazine Luiza", "Magalu", "magalu.com.br", "Magazine Luiza Brasil"],
    "Shein": ["Shein", "SHEIN", "Shein BR", "SHEIN BR", "Shein Brasil", "SHEIN Brasil", "Shein Brazil", "SHEIN Brazil"],
    "TEMU": ["TEMU", "Temu", "TEMU BR", "Temu BR", "TEMU Brasil", "Temu Brasil", "TEMU Brazil", "Temu Brazil"],
}


GERMANY_DEFAULT_PLATFORM_LABELS = [
    "Amazon",
    "Otto",
    "Zalando",
    "eBay",
    "MediaMarkt / Saturn",
    "TEMU",
    "SHEIN",
    "TikTok Shop",
    "INS-DTC",
]


GERMANY_PLATFORM_SEARCH_TERM_OVERRIDES = {
    "Amazon": [
        "Amazon",
        "Amazon.de",
        "amazon.de",
        "Amazon Deutschland",
        "Amazon Germany",
        "Amazon DE",
    ],
    "Otto": [
        "Otto.de",
        "otto.de",
        "OTTO",
        "Otto",
        "OTTO Market",
        "Otto Group",
        "Otto Deutschland",
    ],
    "Zalando": [
        "Zalando",
        "Zalando.de",
        "zalando.de",
        "Zalando SE",
        "Zalando Deutschland",
        "Zalando Germany",
        "Zalando DE",
    ],
    "eBay": [
        "eBay",
        "eBay.de",
        "ebay.de",
        "eBay Deutschland",
        "eBay Germany",
        "eBay DE",
    ],
    "MediaMarkt / Saturn": [
        "MediaMarkt",
        "Media Markt",
        "MediaMarktSaturn",
        "MediaMarkt / Saturn",
        "mediamarkt.de",
        "saturn.de",
        "Saturn",
        "Ceconomy",
    ],
    "TEMU": [
        "TEMU",
        "Temu",
        "Temu.de",
        "Temu Deutschland",
        "TEMU Deutschland",
        "Temu Germany",
        "TEMU DE",
    ],
    "Temu": [
        "TEMU",
        "Temu",
        "Temu.de",
        "Temu Deutschland",
        "TEMU Deutschland",
        "Temu Germany",
        "TEMU DE",
    ],
    "SHEIN": [
        "SHEIN",
        "Shein",
        "de.shein.com",
        "shein.de",
        "SHEIN Deutschland",
        "Shein Deutschland",
        "SHEIN Germany",
        "SHEIN DE",
    ],
    "Shein": [
        "SHEIN",
        "Shein",
        "de.shein.com",
        "shein.de",
        "SHEIN Deutschland",
        "Shein Deutschland",
        "SHEIN Germany",
        "SHEIN DE",
    ],
    "TikTok Shop": [
        "TikTok Shop",
        "TikTok Shop Deutschland",
        "TikTok Shop Germany",
        "TikTok Shop DE",
        "TikTok Deutschland",
        "TikTok Germany",
        "TikTok DE",
        "TTS",
        "TikTok",
    ],
    "TikTok/TikTok Shop": [
        "TikTok Shop",
        "TikTok Shop Deutschland",
        "TikTok Shop Germany",
        "TikTok Shop DE",
        "TikTok Deutschland",
        "TikTok Germany",
        "TikTok DE",
        "TTS",
        "TikTok",
    ],
    "INS-DTC": [
        "INS-DTC",
        "Instagram Shopping",
        "Instagram Shop",
        "Instagram Shopping Deutschland",
        "Instagram Shop Deutschland",
        "Instagram Deutschland",
        "Instagram Germany",
        "Instagram DTC",
        "Instagram",
        "IG",
        "INS",
    ],
    "Instagram": [
        "INS-DTC",
        "Instagram Shopping",
        "Instagram Shop",
        "Instagram Shopping Deutschland",
        "Instagram Shop Deutschland",
        "Instagram Deutschland",
        "Instagram Germany",
        "Instagram DTC",
        "Instagram",
        "IG",
        "INS",
    ],
}


GERMANY_OFFICIAL_SOURCES = {
    "Amazon": {
        "label": "About Amazon Deutschland",
        "url": "https://www.aboutamazon.de/news",
    },
    "Otto": {
        "label": "OTTO Newsroom",
        "url": "https://www.otto.de/unternehmen/de/newsroom",
    },
    "Zalando": {
        "label": "Zalando Corporate Newsroom",
        "url": "https://corporate.zalando.com/de/newsroom",
    },
    "TikTok/TikTok Shop": {
        "label": "TikTok Newsroom Deutschland",
        "url": "https://newsroom.tiktok.com/de-de",
    },
    "eBay": {
        "label": "eBay Newsroom",
        "url": "https://www.ebayinc.com/stories/news/",
    },
}


GERMANY_DEFAULT_BRAND_PRESET_ITEMS = [
    {"value": label, "label": label}
    for label in GERMANY_DEFAULT_PLATFORM_LABELS
]


ES_DEFAULT_PLATFORM_LABELS = [
    "Amazon",
    "AliExpress",
    "El Corte Inglés",
    "Miravia",
    "Vinted",
    "SHEIN",
    "Temu",
    "TikTok Shop",
    "INS-DTC（Instagram Shopping）",
]


ES_PLATFORM_SEARCH_TERM_OVERRIDES = {
    "Amazon": ["Amazon", "Amazon España", "Amazon.es"],
    "AliExpress": ["AliExpress", "AliExpress España", "AliExpress Plaza", "AliExpress.es"],
    "El Corte Inglés": ["El Corte Inglés", "El Corte Ingles", "elcorteingles.es"],
    "Miravia": ["Miravia", "Miravia España", "miravia.es"],
    "Vinted": ["Vinted", "Vinted España", "vinted.es"],
    "SHEIN": ["SHEIN", "Shein", "Shein España", "es.shein.com"],
    "Shein": ["SHEIN", "Shein", "Shein España", "es.shein.com"],
    "Temu": ["Temu", "TEMU", "Temu España", "temu.com"],
    "TEMU": ["TEMU", "Temu", "Temu España", "temu.com"],
    "TikTok Shop": ["TikTok Shop", "TikTok Shop España", "TikTok España", "TikTok"],
    "TikTok/TikTok Shop": ["TikTok Shop", "TikTok Shop España", "TikTok España", "TikTok"],
    "INS-DTC（Instagram Shopping）": ["Instagram Shopping", "Instagram Shop", "Instagram España", "Instagram"],
    "Instagram": ["Instagram Shopping", "Instagram Shop", "Instagram España", "Instagram"],
}


ES_OFFICIAL_SOURCES = {
    "Amazon": {
        "label": "About Amazon",
        "url": "https://www.aboutamazon.com/news",
    },
    "TikTok/TikTok Shop": {
        "label": "TikTok Newsroom España",
        "url": "https://newsroom.tiktok.com/es-es/",
    },
    "SHEIN": {
        "label": "SHEIN Newsroom",
        "url": "https://www.sheingroup.com/newsroom/",
    },
    "Vinted": {
        "label": "Vinted Newsroom",
        "url": "https://company.vinted.com/newsroom",
    },
}


ES_DEFAULT_BRAND_PRESET_ITEMS = [
    {"value": label, "label": "TEMU" if label == "Temu" else label}
    for label in ES_DEFAULT_PLATFORM_LABELS
]


def fallback_custom_country_configs() -> dict[str, dict[str, Any]]:
    def make_config(
        code: str,
        label: str,
        consumer_label: str,
        market_label: str,
        timezone: str,
        google_hl: str,
        google_gl: str,
        google_ceid: str,
        bing_market: str,
        market_terms: list[str],
        platform_labels: list[str],
        *,
        platform_terms: dict[str, list[str]] | None = None,
        official_sources: dict[str, dict[str, str]] | None = None,
        preset_defaults: dict[str, Any] | None = None,
        tiktok_lang: str = "en",
        market_search_block: str | None = None,
    ) -> dict[str, Any]:
        terms = platform_terms or {platform: [platform] for platform in platform_labels}
        quoted_market = [f'"{term}"' if " " in term and not (term.startswith('"') and term.endswith('"')) else term for term in market_terms]
        cfg: dict[str, Any] = {
            "code": code,
            "label": label,
            "consumer_label": consumer_label,
            "market_label": market_label,
            "timezone": timezone,
            "google_news_hl": google_hl,
            "google_news_gl": google_gl,
            "google_news_ceid": google_ceid,
            "bing_news_market": bing_market,
            "market_terms": market_terms,
            "market_search_block": market_search_block or ("(" + " OR ".join(quoted_market) + ")"),
            **default_country_file_paths(code),
            "include_xlsx_sources": False,
            "output_slug": code,
            "legacy_output_prefixes": [],
            "app_title": "观讯引擎",
            "promo_search_query_blocks": [["promo_core", "(sale OR discount OR coupon OR deal OR deals OR promotion OR promotions)"]],
            "related_news_query_blocks": [["promo_core", "(sale OR discount OR coupon OR deal OR deals OR promotion OR promotions)"]],
            "report_query_blocks": [["ranking_report", '(report OR survey OR study OR ranking OR "market share" OR statistics)']],
            "dimension_search_term_overrides": {},
            "platform_display_overrides": {},
            "platform_search_term_overrides": terms,
            "default_platform_search_term_overrides": terms,
            "available_platform_labels": platform_labels,
            "platform_alias_exclude_tokens": [],
            "official_sources": official_sources or {},
            "rakuten_press_path_date_pattern": r"/(\d{4})/(\d{2})/(\d{2})/",
            "rakuten_press_date_group_mode": "ymd",
            "tiktok_newsroom_lang": tiktok_lang,
        }
        if preset_defaults:
            cfg["preset_defaults"] = preset_defaults
        return cfg

    return {
        "germany": make_config(
            "germany",
            "德国",
            "德国消费者",
            "德国市场",
            "Europe/Berlin",
            "de",
            "DE",
            "DE:de",
            "de-DE",
            [
                "Deutschland",
                "Deutschlands",
                "deutsche",
                "deutschen",
                "deutscher",
                "deutsches",
                "Germany",
                "German",
                "德国",
                "德国市场",
            ],
            GERMANY_DEFAULT_PLATFORM_LABELS,
            platform_terms=GERMANY_PLATFORM_SEARCH_TERM_OVERRIDES,
            official_sources=GERMANY_OFFICIAL_SOURCES,
            preset_defaults={
                "ecommerce_nps": {
                    "default_brands": GERMANY_DEFAULT_BRAND_PRESET_ITEMS,
                    "default_mapping": [],
                },
                "ecommerce_bht": {
                    "default_brands": GERMANY_DEFAULT_BRAND_PRESET_ITEMS,
                    "default_mapping": [],
                },
            },
            tiktok_lang="de",
            market_search_block="(Deutschland OR Deutschlands OR deutsche OR deutschen OR Germany)",
        ) | {"fetch_modes": ["standard", "paywall_exclusive"]},
        "es": make_config(
            "es",
            "西班牙",
            "西班牙消费者",
            "西班牙市场",
            "Europe/Madrid",
            "es",
            "ES",
            "ES:es",
            "es-ES",
            ["Spain", "Spanish", "España", "西班牙", "西班牙市场"],
            ES_DEFAULT_PLATFORM_LABELS,
            platform_terms=ES_PLATFORM_SEARCH_TERM_OVERRIDES,
            official_sources=ES_OFFICIAL_SOURCES,
            preset_defaults={
                "ecommerce_bht": {
                    "default_brands": ES_DEFAULT_BRAND_PRESET_ITEMS,
                    "default_mapping": [],
                },
            },
            tiktok_lang="es",
            market_search_block="(España OR Spain OR español OR española)",
        ),
        "italy": make_config(
            "italy",
            "意大利",
            "意大利消费者",
            "意大利市场",
            "Europe/Rome",
            "it",
            "IT",
            "IT:it",
            "it-IT",
            ["Italy", "Italian", "Italia", "意大利", "意大利市场"],
            ["TTS", "Amazon", "eBay", "SHEIN", "TEMU", "IG"],
            tiktok_lang="it",
            market_search_block="(Italy OR Italian OR Italia OR italiano)",
        ),
        "gb": make_config(
            "gb",
            "英国",
            "英国消费者",
            "英国市场",
            "Europe/London",
            "en-gb",
            "GB",
            "GB:en",
            "en-GB",
            ["UK ecommerce", "United Kingdom online retail", "英国电商", "英国在线购物"],
            GB_DEFAULT_PLATFORM_LABELS,
            platform_terms=GB_PLATFORM_SEARCH_TERM_OVERRIDES,
            tiktok_lang="en-gb",
            market_search_block='(UK OR "United Kingdom" OR Britain OR British)',
        ),
        "us": make_config(
            "us",
            "美国",
            "美国消费者",
            "美国市场",
            "America/New_York",
            "en-us",
            "US",
            "US:en",
            "en-US",
            ["United States", "USA", "US market", "American market", "US ecommerce"],
            US_DEFAULT_PLATFORM_LABELS,
            platform_terms=US_PLATFORM_SEARCH_TERM_OVERRIDES,
            official_sources=US_OFFICIAL_SOURCES,
            tiktok_lang="en-us",
            market_search_block='("United States" OR USA OR "U.S." OR "US market")',
        ),
        "br": make_config(
            "br",
            "巴西",
            "巴西消费者",
            "巴西电商市场",
            "America/Sao_Paulo",
            "pt-br",
            "BR",
            "BR:pt-BR",
            "pt-BR",
            ["e-commerce", "varejo online", "Brazil", "Brasil", "巴西"],
            BR_DEFAULT_PLATFORM_LABELS,
            platform_terms=BR_PLATFORM_SEARCH_TERM_OVERRIDES,
            tiktok_lang="pt-br",
            market_search_block="(Brasil OR Brazil OR brasileiro OR brasileira)",
        ),
        "mx": make_config(
            "mx",
            "墨西哥",
            "墨西哥消费者",
            "墨西哥电商市场",
            "America/Mexico_City",
            "es-419",
            "MX",
            "MX:es-419",
            "es-MX",
            ["Mexico", "México", "ecommerce", "comercio electrónico", "墨西哥"],
            ["Mercado Libre", "Amazon", "Walmart", "SHEIN", "TEMU", "TikTok Shop", "eBay", "Instagram", "Whatnot"],
            platform_terms={
                "Mercado Libre": ["Mercado Libre", "Mercado Libre MX", "Mercado Libre Mexico", "Mercado Libre México", "mercadolibre.com.mx", "MELI", "Meli"],
                "Walmart": ["Walmart", "Walmart México", "Walmart Mexico", "Walmart MX", "walmart.com.mx", "Walmex"],
                "TikTok Shop": ["TikTok Shop", "TikTok Shop MX", "TikTok Shop Mexico", "TikTok Shop México", "TikTok MX", "TikTok Mexico", "TikTok México", "TTS", "TTS MX"],
                "Amazon": ["Amazon", "Amazon MX", "Amazon Mexico", "Amazon México", "Amazon.com.mx", "amazon.com.mx"],
                "eBay": ["eBay", "eBay MX", "eBay Mexico", "eBay México"],
                "SHEIN": ["SHEIN", "Shein", "SHEIN MX", "Shein MX", "SHEIN Mexico", "Shein Mexico", "SHEIN México", "Shein México"],
                "TEMU": ["TEMU", "Temu", "TEMU MX", "Temu MX", "TEMU Mexico", "Temu Mexico", "TEMU México", "Temu México"],
                "Instagram": ["Instagram", "Instagram MX", "Instagram Mexico", "Instagram México", "Instagram Shopping", "Instagram Shop", "Instagram DTC", "IG", "IG MX", "INS", "INS MX"],
                "Whatnot": ["Whatnot", "Whatno", "Whatnot MX", "Whatnot Mexico", "Whatnot México", "Whatno MX", "Whatno Mexico", "Whatno México"],
            },
            tiktok_lang="es-419",
            market_search_block="(México OR Mexico OR mexicano OR mexicana)",
        ),
    }


def normalize_project_relative_path(value: str | None) -> str:
    raw_value = str(value or "").strip()
    if not raw_value:
        return ""
    normalized = raw_value.replace("\\", "/")
    drive_prefixed = bool(re.match(r"^[a-zA-Z]:/", normalized))
    unc_prefixed = normalized.startswith("//")
    if not drive_prefixed and not unc_prefixed:
        normalized = normalized.lstrip("/")
    normalized = re.sub(r"/+", "/", normalized)
    return normalized


def resolve_project_path(value: str | None, *, base_dir: Path | None = None) -> Path:
    normalized = normalize_project_relative_path(value)
    anchor = base_dir or PROJECT_ROOT
    if not normalized:
        return anchor
    if re.match(r"^[a-zA-Z]:/", normalized) or normalized.startswith("//"):
        return Path(normalized)
    candidate = Path(normalized)
    if candidate.is_absolute():
        return candidate
    return (anchor / candidate).resolve()


def legacy_country_file_names(country_code: str) -> dict[str, str]:
    normalized_code = _normalize_country_token(country_code)
    if normalized_code == DEFAULT_COUNTRY_CODE:
        return {
            "xlsx_path": "source_survey.xlsx",
            "extra_sources_path": "extra_sources.json",
            "adapter_configs_path": "site_adapter_configs.json",
            "site_credentials_path": "site_credentials.json",
            "source_capability_cache_path": "source_capability_cache.json",
        }
    if normalized_code == "france":
        return {
            "xlsx_path": "source_survey_france.xlsx",
            "extra_sources_path": "extra_sources_france.json",
            "adapter_configs_path": "site_adapter_configs_france.json",
            "site_credentials_path": "site_credentials_france.json",
            "source_capability_cache_path": "source_capability_cache_france.json",
        }
    return {
        "xlsx_path": f"source_survey_{normalized_code}.xlsx",
        "extra_sources_path": f"extra_sources_{normalized_code}.json",
        "adapter_configs_path": f"site_adapter_configs_{normalized_code}.json",
        "site_credentials_path": f"site_credentials_{normalized_code}.json",
        "source_capability_cache_path": f"source_capability_cache_{normalized_code}.json",
    }

JAPAN_PROMO_SEARCH_QUERY_BLOCKS = [
    (
        "promo_core",
        "(sale OR discount OR coupon OR campaign OR promotion OR promo OR deal OR deals "
        "OR offer OR offers OR セール OR キャンペーン OR 特典 OR 割引 OR 値下げ "
        "OR クーポン OR フェア OR 期間限定 OR 优惠 OR 折扣 OR 促销 OR 优惠券)",
    ),
    (
        "points_rewards",
        "(points OR \"point up\" OR \"point back\" OR cashback OR reward OR rewards "
        "OR ポイント OR ポイントアップ OR ポイント還元 OR 還元)",
    ),
    (
        "price_event",
        "(\"flash sale\" OR voucher OR bundle OR \"special offer\" OR \"limited time\" "
        "OR \"price cut\" OR markdown OR 特価 OR 値下げ OR 期間限定)",
    ),
    (
        "shopping_festivals",
        "(\"double 11\" OR \"double 12\" OR 11.11 OR 12.12 OR \"black friday\" OR \"cyber monday\" "
        "OR \"prime day\" OR \"shopping festival\" OR \"shopping season\" OR 福袋 OR 初売り OR 新春 "
        "OR ゴールデンウィーク OR GW OR 新生活 OR 夏休み OR 冬休み OR 双11 OR 双12 OR 双十二 OR 618)",
    ),
    (
        "seasonal_holidays",
        "(christmas OR valentine OR \"white day\" OR \"mothers day\" OR \"father's day\" "
        "OR gift OR gifting OR holiday OR seasonal OR 母の日 OR 父の日 OR クリスマス OR バレンタイン "
        "OR ホワイトデー OR 敬老の日 OR お盆 OR 年末年始)",
    ),
]

FRANCE_PROMO_SEARCH_QUERY_BLOCKS = [
    (
        "promo_core",
        "(promotion OR promo OR remise OR reduction OR reductions OR rabais OR soldes "
        "OR coupon OR \"code promo\" OR offre OR offres OR \"reduction de prix\" OR discount "
        "OR sale OR deal OR deals OR campaign OR cashback)",
    ),
    (
        "points_rewards",
        "(points OR fidelite OR fidélité OR recompense OR récompense OR reward OR rewards "
        "OR cashback OR cagnotte)",
    ),
    (
        "price_event",
        "(\"vente flash\" OR voucher OR bundle OR \"special offer\" OR \"limited time\" "
        "OR \"price cut\" OR markdown OR \"offre limitee\" OR \"offre limitée\" OR \"prix en baisse\")",
    ),
    (
        "shopping_festivals",
        "(\"black friday\" OR \"cyber monday\" OR \"prime day\" OR soldes OR \"soldes d'hiver\" "
        "OR \"soldes d'ete\" OR \"soldes d'été\" OR \"shopping festival\" OR \"shopping season\")",
    ),
    (
        "seasonal_holidays",
        "(noel OR Noël OR \"saint valentin\" OR \"fete des meres\" OR \"fête des mères\" "
        "OR \"fete des peres\" OR \"fête des pères\" OR rentree OR rentrée OR christmas "
        "OR valentine OR \"mothers day\" OR \"father's day\" OR holiday OR seasonal)",
    ),
]

JAPAN_REPORT_QUERY_BLOCKS = [
    (
        "ranking_report",
        "(ranking OR rankings OR rank OR benchmark OR report OR survey OR study OR index OR data OR stats "
        "OR \"market share\" OR leaderboard OR classement OR rapport OR donnees OR données OR 排名 OR 榜单 "
        "OR 报告 OR 数据 OR 调查 OR 指数 OR 市占率 OR 统计 OR ランキング OR レポート OR 調査 OR データ OR 指標)",
    ),
]

FRANCE_REPORT_QUERY_BLOCKS = [
    (
        "ranking_report",
        "(ranking OR rankings OR rank OR benchmark OR report OR survey OR study OR index OR data OR stats "
        "OR \"market share\" OR classement OR rapport OR barometre OR baromètre OR etude OR étude OR donnees "
        "OR données OR comparatif OR palmares OR palmarès)",
    ),
]

COUNTRY_CONFIGS: dict[str, dict[str, Any]] = {
    "japan": {
        "code": "japan",
        "label": "日本",
        "consumer_label": "日本消费者",
        "market_label": "日本市场",
        "timezone": "Asia/Tokyo",
        "fetch_modes": ["standard", "paywall_exclusive"],
        "google_news_hl": "ja",
        "google_news_gl": "JP",
        "google_news_ceid": "JP:ja",
        "bing_news_market": "ja-JP",
        "market_terms": ["japan", "japanese", "日本", "日本市场", "日本市場", "日本站", "日本向け", "国内消費者", "日本消费者"],
        "market_search_block": "(日本 OR 国内 OR Japan)",
        **default_country_file_paths("japan"),
        "include_xlsx_sources": True,
        "output_slug": "japan",
        "legacy_output_prefixes": ["xlsx_sources_", "run_"],
        "app_title": "观讯引擎",
        "promo_search_query_blocks": JAPAN_PROMO_SEARCH_QUERY_BLOCKS,
        "related_news_query_blocks": JAPAN_PROMO_SEARCH_QUERY_BLOCKS,
        "report_query_blocks": JAPAN_REPORT_QUERY_BLOCKS,
        "dimension_search_term_overrides": {},
        "platform_display_overrides": {},
        "platform_search_term_overrides": {},
        "available_platform_labels": [],
        "platform_alias_exclude_tokens": [],
        "official_sources": {
            "TikTok/TikTok Shop": {
                "label": "TikTok Newsroom JP",
                "url": "https://newsroom.tiktok.com/?lang=ja-JP",
            },
            "Amazon": {
                "label": "About Amazon Japan",
                "url": "https://www.aboutamazon.jp/news",
            },
            "Rakuten Ichiba": {
                "label": "Rakuten Corporate Press",
                "url": "https://corp.rakuten.co.jp/news/press/",
            },
        },
        "rakuten_press_path_date_pattern": r"/news/press/(\d{4})/(\d{2})(\d{2})_\d+\.html$",
        "rakuten_press_date_group_mode": "ymd_compact",
        "tiktok_newsroom_lang": "ja-JP",
    },
    "france": {
        "code": "france",
        "label": "法国",
        "consumer_label": "法国消费者",
        "market_label": "法国市场",
        "timezone": "Europe/Paris",
        "google_news_hl": "fr",
        "google_news_gl": "FR",
        "google_news_ceid": "FR:fr",
        "bing_news_market": "fr-FR",
        "market_terms": [
            "france",
            "french",
            "francais",
            "français",
            "marché français",
            "marche francais",
            "consommateurs français",
            "consommateurs francais",
            "法国",
            "法國",
            "法国市场",
            "法國市場",
            "法国站",
            "法国消费者",
        ],
        "market_search_block": '(France OR français OR française OR "marché français" OR French)',
        **default_country_file_paths("france"),
        "include_xlsx_sources": False,
        "output_slug": "france",
        "legacy_output_prefixes": [],
        "app_title": "观讯引擎",
        "promo_search_query_blocks": FRANCE_PROMO_SEARCH_QUERY_BLOCKS,
        "related_news_query_blocks": FRANCE_PROMO_SEARCH_QUERY_BLOCKS,
        "report_query_blocks": FRANCE_REPORT_QUERY_BLOCKS,
        "dimension_search_term_overrides": {
            "Product quality": ["qualite produit", "qualité produit", "authenticite", "authenticité", "counterfeit"],
            "Seller quality": ["qualite vendeur", "qualité vendeur", "merchant trust", "service client vendeur"],
            "Product variety": ["variete produits", "variété produits", "assortment", "selection produit"],
            "Price": ["prix", "promotion", "discount", "coupon", "shipping cost"],
            "Content": ["contenu", "video shopping", "live shopping", "shoppable content"],
            "Logistics": ["logistique", "livraison", "delivery", "shipping"],
            "Post-purchase service": ["service apres vente", "service après-vente", "refund", "return"],
            "Product feature": ["fonctionnalite plateforme", "fonctionnalité plateforme", "payment", "checkout", "search"],
        },
        "platform_display_overrides": {
            "TikTok/TikTok Shop": "TikTok Shop France",
            "Amazon": "Amazon France",
            "Rakuten Ichiba": "Rakuten France",
        },
        "platform_search_term_overrides": {
            "Cdiscount": [
                "Cdiscount",
                "Cdiscount France",
                "Cdiscount FR",
                "cdiscount.com",
            ],
            "Fnac / Darty": [
                "Fnac",
                "Darty",
                "Fnac Darty",
                "Fnac.com",
                "Darty.com",
            ],
            "Vinted": [
                "Vinted",
                "Vinted France",
                "Vinted FR",
                "vinted.fr",
            ],
            "TikTok Shop": [
                "TikTok Shop France",
                "TikTok Shop FR",
                "TikTok Shop",
                "TikTok France",
                "TikTok FR",
                "TikTok",
            ],
            "Amazon": [
                "Amazon France",
                "Amazon FR",
                "Amazon.fr",
                "Amazon",
            ],
            "Zalando": [
                "Zalando France",
                "Zalando FR",
                "Zalando.fr",
                "Zalando",
            ],
            "SHEIN": [
                "SHEIN France",
                "SHEIN FR",
                "SHEIN",
                "Shein",
                "shein.fr",
            ],
            "Temu": [
                "Temu France",
                "Temu FR",
                "Temu",
                "TEMU",
                "temu.fr",
            ],
            "Instagram": [
                "Instagram Shopping France",
                "Instagram Shopping FR",
                "Instagram Shopping",
                "Instagram Shop France",
                "Instagram Shop",
                "Instagram France",
                "Instagram FR",
                "Instagram",
                "Instagram DTC",
                "IG",
                "INS",
            ],
            "Instagram Shopping": [
                "Instagram Shopping France",
                "Instagram Shopping FR",
                "Instagram Shopping",
                "Instagram Shop France",
                "Instagram Shop",
                "Instagram France",
                "Instagram FR",
                "Instagram",
                "Instagram DTC",
                "IG",
                "INS",
            ],
            "Rakuten Ichiba": [
                "Rakuten France",
                "Rakuten FR",
                "Rakuten France marketplace",
                "Rakuten",
            ],
            "TikTok/TikTok Shop": [
                "TikTok Shop France",
                "TikTok Shop FR",
                "TikTok Shop",
                "TikTok France",
                "TikTok FR",
                "TikTok",
            ],
            "TEMU": [
                "TEMU France",
                "TEMU FR",
                "TEMU",
                "temu.fr",
            ],
            "Shein": [
                "SHEIN France",
                "SHEIN FR",
                "SHEIN",
                "Shein",
                "shein.fr",
            ],
        },
        "default_platform_search_term_overrides": {
            "Cdiscount": [
                "Cdiscount",
                "Cdiscount France",
                "Cdiscount FR",
                "cdiscount.com",
            ],
            "Fnac / Darty": [
                "Fnac",
                "Darty",
                "Fnac Darty",
                "Fnac.com",
                "Darty.com",
            ],
            "Vinted": [
                "Vinted",
                "Vinted France",
                "Vinted FR",
                "vinted.fr",
            ],
            "TikTok Shop": [
                "TikTok Shop France",
                "TikTok Shop FR",
                "TikTok Shop",
                "TikTok France",
                "TikTok FR",
                "TikTok",
            ],
            "Amazon": [
                "Amazon France",
                "Amazon FR",
                "Amazon.fr",
                "Amazon",
            ],
            "Zalando": [
                "Zalando France",
                "Zalando FR",
                "Zalando.fr",
                "Zalando",
            ],
            "SHEIN": [
                "SHEIN France",
                "SHEIN FR",
                "SHEIN",
                "Shein",
                "shein.fr",
            ],
            "Temu": [
                "Temu France",
                "Temu FR",
                "Temu",
                "TEMU",
                "temu.fr",
            ],
            "Instagram": [
                "Instagram Shopping France",
                "Instagram Shopping FR",
                "Instagram Shopping",
                "Instagram Shop France",
                "Instagram Shop",
                "Instagram France",
                "Instagram FR",
                "Instagram",
                "Instagram DTC",
                "IG",
                "INS",
            ],
            "Instagram Shopping": [
                "Instagram Shopping France",
                "Instagram Shopping FR",
                "Instagram Shopping",
                "Instagram Shop France",
                "Instagram Shop",
                "Instagram France",
                "Instagram FR",
                "Instagram",
                "Instagram DTC",
                "IG",
                "INS",
            ],
            "TikTok/TikTok Shop": [
                "TikTok Shop France",
                "TikTok Shop FR",
                "TikTok Shop",
                "TikTok France",
                "TikTok FR",
                "TikTok",
            ],
            "Shein": [
                "SHEIN France",
                "SHEIN FR",
                "SHEIN",
                "Shein",
                "shein.fr",
            ],
            "TEMU": [
                "TEMU France",
                "TEMU FR",
                "TEMU",
                "temu.fr",
            ],
            "Rakuten Ichiba": [
                "Rakuten France",
                "Rakuten FR",
                "Rakuten France marketplace",
                "Rakuten",
            ],
        },
        "available_platform_labels": [
            "Amazon",
            "Cdiscount",
            "Fnac / Darty",
            "Vinted",
            "Zalando",
            "SHEIN",
            "Temu",
            "TikTok Shop",
            "Instagram",
        ],
        "platform_alias_exclude_tokens": [
            "japan",
            "日本",
            "jp",
            "ichiba",
            "楽天市場",
            "楽天",
            "らくてん",
            "アマゾンジャパン",
            "アマゾン",
            "ティックトック",
            "ティックトックショップ",
            "キューテン",
            "ティームー",
            "シーイン",
        ],
        "official_sources": {
            "TikTok/TikTok Shop": {
                "label": "TikTok Newsroom France",
                "url": "https://newsroom.tiktok.com/fr-fr?lang=fr",
            },
            "Amazon": {
                "label": "About Amazon France",
                "url": "https://www.aboutamazon.fr/actualites/actualites",
            },
            "Rakuten Ichiba": {
                "label": "Rakuten France Actualites",
                "url": "https://global.fr.shopping.rakuten.com/actualite/",
            },
        },
        "rakuten_press_path_date_pattern": r"/actualites/(\d{4})/(\d{2})/(\d{2})/",
        "rakuten_press_date_group_mode": "ymd",
        "tiktok_newsroom_lang": "fr",
    },
}


def normalize_new_country_code(value: str | None) -> str:
    return _normalize_country_token(value)


_CUSTOM_CONFIGS_CACHE: dict[str, tuple[int, dict[str, dict[str, Any]]]] = {}
_ALL_CONFIGS_CACHE: tuple[int, dict[str, dict[str, Any]]] | None = None


def clear_country_config_cache() -> None:
    global _ALL_CONFIGS_CACHE
    _CUSTOM_CONFIGS_CACHE.clear()
    _ALL_CONFIGS_CACHE = None


def load_custom_country_configs(path: Path = CUSTOM_COUNTRY_CONFIG_PATH) -> dict[str, dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return {}
    try:
        current_mtime = path.stat().st_mtime_ns
    except OSError:
        current_mtime = -1
    cache_key = str(path.resolve())
    cached_entry = _CUSTOM_CONFIGS_CACHE.get(cache_key)
    if cached_entry is not None and cached_entry[0] == current_mtime:
        return {code: dict(cfg) for code, cfg in cached_entry[1].items()}

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback_custom_country_configs()
    if not isinstance(payload, dict):
        return {}
    countries = payload.get("countries", payload)
    if not isinstance(countries, dict):
        return {}

    configs: dict[str, dict[str, Any]] = {}
    for raw_code, raw_config in countries.items():
        code = normalize_new_country_code(str(raw_code))
        if not code or not isinstance(raw_config, dict):
            continue
        config = dict(raw_config)
        config["code"] = code
        if code not in COUNTRY_CONFIGS and not str(config.get("label") or "").strip():
            config["label"] = code
        configs[code] = config

    _CUSTOM_CONFIGS_CACHE[cache_key] = (current_mtime, configs)
    return {code: dict(cfg) for code, cfg in configs.items()}


def merge_country_config(base: dict[str, Any], override: dict[str, Any], code: str) -> dict[str, Any]:
    merged = dict(base)
    merged.update(override)
    merged["code"] = code
    return merged


def all_country_configs() -> dict[str, dict[str, Any]]:
    global _ALL_CONFIGS_CACHE
    try:
        current_mtime = CUSTOM_COUNTRY_CONFIG_PATH.stat().st_mtime_ns if CUSTOM_COUNTRY_CONFIG_PATH.exists() else 0
    except OSError:
        current_mtime = 0

    if _ALL_CONFIGS_CACHE is not None and _ALL_CONFIGS_CACHE[0] == current_mtime:
        return _ALL_CONFIGS_CACHE[1]

    configs = {code: dict(config) for code, config in COUNTRY_CONFIGS.items()}
    for code, config in load_custom_country_configs().items():
        if code in configs:
            configs[code] = merge_country_config(configs[code], config, code)
        else:
            configs[code] = config

    _ALL_CONFIGS_CACHE = (current_mtime, configs)
    return configs


def save_custom_country_config(
    country_code: str,
    config: dict[str, Any],
    path: Path = CUSTOM_COUNTRY_CONFIG_PATH,
) -> None:
    normalized_code = normalize_new_country_code(country_code)
    if not normalized_code:
        raise ValueError("country_code 不能为空，且只能包含英文字母、数字、下划线或连字符。")
    if normalized_code in COUNTRY_CONFIGS:
        raise ValueError(f"{normalized_code} 是内置国家代码，不能通过网页覆盖。")

    existing = load_custom_country_configs(path)
    next_config = dict(config)
    next_config["code"] = normalized_code
    existing[normalized_code] = next_config

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "countries": existing,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    clear_country_config_cache()


def save_country_config_patch(
    country_code: str,
    patch: dict[str, Any],
    path: Path = CUSTOM_COUNTRY_CONFIG_PATH,
) -> None:
    normalized_code = normalize_new_country_code(country_code)
    if not normalized_code:
        raise ValueError("country_code 不能为空，且只能包含英文字母、数字、下划线或连字符。")
    existing = load_custom_country_configs(path)
    next_config = dict(existing.get(normalized_code) or {})
    next_config.update(patch)
    next_config["code"] = normalized_code
    existing[normalized_code] = next_config
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "countries": existing,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    clear_country_config_cache()


def delete_custom_country_config(
    country_code: str,
    path: Path = CUSTOM_COUNTRY_CONFIG_PATH,
) -> dict[str, Any]:
    normalized_code = normalize_new_country_code(country_code)
    if not normalized_code:
        raise ValueError("country_code 不能为空，且只能包含英文字母、数字、下划线或连字符。")
    if normalized_code in COUNTRY_CONFIGS:
        raise ValueError(f"{normalized_code} 是内置国家代码，不能删除。")

    existing = load_custom_country_configs(path)
    removed = existing.pop(normalized_code, None)
    if not isinstance(removed, dict):
        raise ValueError(f"{normalized_code} 不是可删除的自定义国家。")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "countries": existing,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    clear_country_config_cache()
    return removed


def available_country_codes() -> list[str]:
    return list(all_country_configs().keys())


COUNTRY_CODE_ALIASES = {
    "jp": "japan",
    "fr": "france",
    "de": "germany",
    "it": "italy",
    "spain": "es",
    "uk": "gb",
    "usa": "us",
    "brazil": "br",
    "mexico": "mx",
    "netherlands": "nl",
    "poland": "pl",
    "malaysia": "my",
    "singapore": "sg",
    "vietnam": "vn",
    "korea": "kr",
    "south_korea": "kr",
    "australia": "au",
    "turkey": "tr",
    "china": "cn",
    "indonesia": "id",
    "thailand": "th",
    "philippines": "ph",
}


def normalize_country_code(value: str | None) -> str:
    if str(value or '').strip().casefold() in {'西班牙', 'españa', 'espana', 'spain'}:
        return 'es'
    normalized = normalize_new_country_code(value)
    configs = all_country_configs()
    if normalized in configs:
        return normalized
    aliased = COUNTRY_CODE_ALIASES.get(normalized, "")
    if aliased and aliased in configs:
        return aliased
    return DEFAULT_COUNTRY_CODE


def get_country_config(value: str | None) -> dict[str, Any]:
    configs = all_country_configs()
    return configs[normalize_country_code(value)]


def get_default_country_config() -> dict[str, Any]:
    return COUNTRY_CONFIGS[DEFAULT_COUNTRY_CODE]


def country_setting(country_code: str | None, key: str, default: Any = None) -> Any:
    config = get_country_config(country_code)
    if key in config:
        return config[key]
    return get_default_country_config().get(key, default)


def country_list_setting(country_code: str | None, key: str) -> list[Any]:
    value = country_setting(country_code, key, [])
    return value if isinstance(value, list) else []


def country_dict_setting(country_code: str | None, key: str) -> dict[str, Any]:
    value = country_setting(country_code, key, {})
    return value if isinstance(value, dict) else {}


def _known_country_config(country_code: str | None) -> dict[str, Any]:
    """未知国家返回空配置，不回退到默认国家，也不继承默认国家的能力。"""
    return all_country_configs().get(normalize_new_country_code(country_code)) or {}


def country_timezone(country_code: str | None) -> str:
    return str(_known_country_config(country_code).get("timezone") or "")


def country_fetch_modes(country_code: str | None) -> list[str]:
    """该国家可用的抓取模式；没有配置 fetch_modes 的国家只有标准全网。"""
    return list(_known_country_config(country_code).get("fetch_modes") or ["standard"])


def countries_supporting_fetch_mode(mode: str) -> list[str]:
    return [code for code in all_country_configs() if mode in country_fetch_modes(code)]


def country_options() -> list[tuple[str, str]]:
    return [(code, config["label"]) for code, config in all_country_configs().items()]


def country_file_path(base_dir: Path, country_code: str, key: str) -> Path:
    config = get_country_config(country_code)
    return base_dir / str(config[key])
