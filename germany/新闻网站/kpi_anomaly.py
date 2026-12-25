"""指标异动检测：读 QC 的 KPI 变化表，列出需要用新闻解释的现象，并生成对应的搜索词。

只做本地计算，不联网、不调用模型。

输入按内容识别，不要求固定的表名、列位置或期数（解析在 kpi_table_reader）：
1. 看数表 / 交付表：表头有品牌名和期次（25Q4 / 26Q3、FR 26Q2、26APR、W1 / W2、前测 / 后测……），左侧有题号。
   多于两期时比较最近两期有数据的；同一文件里的“售后发起”“分人群”表会一起读。
2. 长表（CSV 或 xlsx 任意一张表）：品牌、题号、前一期、后一期，列名支持中英文别名；
   也支持“期次 + 数值”一行一期的写法，或直接用期次做列名。
3. 前后两期分开的文件：汇总表（count / % 两段），或两份单期的看数表。

显著性按两个独立样本比例检验（T1B%）近似计算；NPS 用保守方差上界 1 - NPS²。
后一期若是 QC 选样后的数值，显著性只作参考，报告里会注明。
"""
from __future__ import annotations

try:
    import gx_native
except ModuleNotFoundError as exc:
    if exc.name != 'gx_native':
        raise
    gx_native = None

import insight_sources as lineage

import math
import unicodedata
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

from openpyxl import load_workbook

import research_context
import anomaly_country_data
import kpi_table_reader

# 题号前缀对应的一级指标，问卷文件读不到时用。
QUESTION_PREFIX_DIMENSIONS = {
    'C1': 'Product quality',
    'C2': 'Seller quality',
    'C3': 'Product variety',
    'C4': 'Price',
    'C5': 'Content',
    'C6': 'Logistics',
    'C7': 'Post-purchase service',
    'C8': 'Product feature',
    # EU（法国、西班牙、意大利）26Q4 问卷用 B 系列题号
    'B1': 'Product quality',
    'B2': 'Product variety',
    'B3': 'Price',
    'B4': 'Content',
    'B5': 'Product feature',
    'B6': 'Logistics',
    'B7': 'Post-purchase service',
    # 美国、荷兰、波兰、东南亚、韩国等用 D 系列题号
    'D1': 'Product quality',
    'D2': 'Product variety',
    'D3': 'Price',
    'D4': 'Content',
    'D5': 'Product feature',
    'D6': 'Logistics',
    'D7': 'Post-purchase service',
    # Payment NPS 题号（A 系列）与 MX BNPL 题号（Q 系列）
    'A2': 'Product feature',
    'A4': 'Safety',
    'A4M': 'Safety',
    'A7': 'Product feature',
    'A10': 'Product feature',
    'A11': 'Product feature',
    'A19': 'Safety',
    'A24': 'Product feature',
    'Q18': 'Product feature',
    'Q18ABC': 'Product feature',
    'Q20': 'Product feature',
    'Q21': 'Product feature',
    'Q25': 'Product feature',
    'Q39': 'Price',
    'Q42': 'Price',
    'Q43': 'Price',
}
# 各国问卷映射里的一级指标写法不同，统一到上面的名称
DIMENSION_ALIASES = {
    'Quality': 'Product quality',
    'Variety': 'Product variety',
    'Product variety & product characteristics': 'Product variety',
    'Content & Discovery': 'Content',
    'Features': 'Product feature',
    'Product usability': 'Product feature',
    'Customer / post-purchase service': 'Post-purchase service',
    'Membership': 'Price',
}

DIMENSION_ZH = {
    'Product quality': '商品质量',
    'Seller quality': '商家质量',
    'Product variety': '商品丰富度',
    'Price': '价格与促销',
    'Content': '内容',
    'Logistics': '物流配送',
    'Post-purchase service': '售后服务',
    'Product feature': '产品功能与支付',
    'NPS': 'NPS',
    'Trust': '信任',
    'Safety': '安全感',
    'Relevance': '相关性',
    'Usefulness': '有用性',
    'Likability': '喜爱度',
}

# 品牌健康度、广告活动前后测常用的指标代码（不是 C 系列题号）。
KPI_CODE_PROFILES = {
    'TR1': ('信任（T4B）', 'Trust'),
    'TR2': ('信任新题（T2B）', 'Trust'),
    'R1': ('相关性（T4B）', 'Relevance'),
    'U1': ('有用性（T4B）', 'Usefulness'),
    'SF1': ('安全感（T4B）', 'Safety'),
    'A9': ('喜爱度（T4B）', 'Likability'),
}
# 前后测汇总表里描述样本结构的行，不当作指标
COMPOSITION_ROWS = {'TOTAL BASE', 'AWARE', 'USAGE', 'BASE'}

# 搜索方向：中文名、机制假设、各语言通用关键词。国家专属的机构名和大促名放在 COUNTRY_LOCAL_TERMS。
DIRECTIONS: dict[str, dict[str, Any]] = {
    'policy': {
        'label': '政策与监管',
        'mechanism': '进口关税、跨境包裹税费、平台监管或消费者保护政策变化 → 平台成本或规则调整 → 价格、运费、售后保障或安全感知变化',
        'terms': {
            'es': ['aranceles', 'impuestos', 'importación', 'paquetería', 'regulación', '"protección al consumidor"'],
            'en': ['tariff', 'tariffs', 'customs', '"import tax"', '"de minimis"', 'regulation', 'regulator'],
            'ja': ['規制', '法改正', '関税', '消費者庁', '総務省', '"個人情報保護委員会"', '行政指導'],
        },
    },
    'logistics': {
        'label': '物流与配送',
        'mechanism': '仓储或配送网络变化、物流商合作或配送事故 → 配送速度、准时率或包裹完好度变化',
        'terms': {
            'es': ['entregas', 'envíos', 'paquetes', '"centro de distribución"', 'almacén', 'logística', '"paquetes dañados"', 'retrasos'],
            'en': ['delivery', 'shipping', 'fulfillment', 'warehouse', '"distribution center"', 'logistics', 'delays'],
            'ja': ['配送', '物流', '置き配', '送料', '遅延', '物流センター'],
        },
    },
    'merchandise': {
        'label': '商品与商家管理',
        'mechanism': '平台快速扩充商家和商品，审核与品控跟不上 → 品类感知上升，但质量、货描相符或商家可信度下降',
        'terms': {
            'es': ['vendedores', '"nuevos vendedores"', 'catálogo', '"productos falsos"', 'piratería', 'calidad', 'quejas', '"productos de baja calidad"'],
            'en': ['sellers', 'merchants', 'catalog', 'counterfeit', '"product quality"', 'complaints'],
            'ja': ['出店者', '出品', '偽物', '模倣品', '品質', '苦情'],
        },
    },
    'after_sales': {
        'label': '售后与客服',
        'mechanism': '退货退款政策、客服或售后裁决流程调整 → 发起过售后的用户体验变化，未发起售后的用户受影响小',
        'terms': {
            'es': ['devoluciones', 'reembolsos', '"política de devolución"', '"atención al cliente"', 'quejas', 'cancelaciones'],
            'en': ['returns', 'refunds', '"return policy"', '"customer service"', 'complaints'],
            'ja': ['返品', '返金', 'カスタマーサポート', '問い合わせ', 'キャンセル', '苦情'],
        },
    },
    'price_promo': {
        'label': '价格与营销',
        'mechanism': '大促、优惠券规则、会员权益或竞争性补贴变化 → 价格竞争力、价格稳定性或促销吸引力感知变化',
        'terms': {
            'es': ['precios', 'descuentos', 'cupones', 'promociones', 'ofertas', '"envío gratis"', 'membresía'],
            'en': ['prices', 'discounts', 'coupons', 'promotions', '"free shipping"'],
            'ja': ['値上げ', '価格', 'クーポン', 'ポイント', 'セール', '送料無料', '会員'],
        },
    },
    'trust_safety': {
        'label': '用户信任与安全',
        'mechanism': '信息泄露、诈骗、有害内容、虚假宣传或支付故障 → 安全感、信息安全或平台可信度感知变化',
        'terms': {
            'es': ['fraude', 'estafa', '"datos personales"', 'seguridad', 'pagos', '"métodos de pago"', 'filtración'],
            'en': ['fraud', 'scam', '"data breach"', 'privacy', 'safety', 'security', '"harmful content"'],
            'ja': ['詐欺', 'なりすまし', '個人情報', '情報漏えい', '安全対策', '有害コンテンツ', '誹謗中傷', '青少年'],
        },
    },
    'content': {
        'label': '内容与直播',
        'mechanism': '直播、短视频、推荐算法或创作者政策变化 → 内容吸引力、相关性、有用性或内容可信度变化',
        'terms': {
            'es': ['"en vivo"', 'creadores', 'influencers', '"live shopping"', 'videos', 'afiliados'],
            'en': ['livestream', '"live shopping"', 'creators', 'influencers', 'affiliate', 'algorithm', 'recommendation'],
            'ja': ['ライブ配信', 'ショート動画', 'クリエイター', 'インフルエンサー', 'アルゴリズム', 'おすすめ'],
        },
    },
    'reputation': {
        'label': '品牌形象与舆论',
        'mechanism': '负面报道、监管处罚、争议事件或大型品牌活动 → 信任、安全感和喜爱度整体变化（通常多项指标同向变化）',
        'terms': {
            'es': ['polémica', 'críticas', 'prohibición', 'menores', 'multa', 'campaña'],
            'en': ['backlash', 'criticism', 'ban', 'minors', 'fine', 'lawsuit', '"brand safety"', 'campaign'],
            'ja': ['炎上', '批判', '禁止', '未成年', '制裁金', '訴訟', 'ブランドセーフティ', 'キャンペーン'],
        },
    },
}

# 其他语言的通用关键词在 anomaly_country_data.LANGUAGE_TERMS
for _language, _by_direction in anomaly_country_data.LANGUAGE_TERMS.items():
    for _direction, _terms in _by_direction.items():
        DIRECTIONS[_direction]['terms'].setdefault(_language, list(_terms))

# 各国检索用的语言（第一个是当地语言）；国家专属的机构名、大促名追加到当地语言关键词块里
COUNTRY_LANGUAGES = anomaly_country_data.COUNTRY_LANGUAGES
DEFAULT_LANGUAGES = ['en']
COUNTRY_LOCAL_TERMS = anomaly_country_data.COUNTRY_LOCAL_TERMS
LANGUAGE_LABELS = anomaly_country_data.LANGUAGE_LABELS

DIMENSION_DIRECTIONS = {
    'Product quality': ['merchandise'],
    'Seller quality': ['merchandise', 'after_sales'],
    'Product variety': ['merchandise'],
    'Price': ['price_promo', 'policy'],
    'Content': ['content'],
    'Logistics': ['logistics'],
    'Post-purchase service': ['after_sales'],
    'Product feature': ['trust_safety'],
    'NPS': ['after_sales'],
    'Trust': ['trust_safety', 'reputation'],
    'Safety': ['trust_safety', 'reputation', 'policy'],
    'Relevance': ['content'],
    'Usefulness': ['content'],
    'Likability': ['reputation', 'content'],
}

QUESTION_DIRECTION_OVERRIDES = {
    'B1_3': ['merchandise', 'trust_safety'],
    'B1_4': ['merchandise', 'trust_safety'],
    'B1_5': ['merchandise'],
    'B1_6': ['merchandise', 'trust_safety'],
    'B2_11': ['content', 'merchandise'],
    'B3_7': ['price_promo', 'logistics', 'policy'],
    'B3_11': ['price_promo', 'logistics', 'policy'],
    'B5_1': ['content', 'merchandise'],
    'B5_3': ['content', 'merchandise'],
    'B5_4': ['logistics'],
    'B5_5': ['logistics'],
    'B5_9': ['content', 'merchandise'],
    'B5_10': ['content', 'merchandise'],
    'B5_11': ['content', 'merchandise'],
    'B5_15': ['merchandise', 'trust_safety'],
    'B5_16': ['price_promo'],
    'B6_5': ['logistics', 'merchandise'],
    'B7_7': ['trust_safety', 'policy'],
    'B7_22': ['after_sales', 'price_promo', 'logistics'],
    'D1_3': ['merchandise', 'trust_safety'],
    'D1_5': ['merchandise'],
    'D1_6': ['merchandise'],
    'D1_7': ['merchandise'],
    'D3_3': ['price_promo', 'logistics', 'policy'],
    'D5_1': ['content', 'merchandise'],
    'D5_2': ['content', 'merchandise'],
    'D5_3': ['content', 'merchandise'],
    'D5_4': ['logistics'],
    'D5_6': ['content', 'merchandise'],
    'D5_11': ['merchandise', 'trust_safety'],
    'D5_12': ['price_promo'],
    'D7_11': ['trust_safety'],
    'C4_3': ['price_promo', 'logistics', 'policy'],
    'C4_7': ['price_promo', 'logistics'],
    'C4_8': ['price_promo', 'logistics'],
    'C4_9': ['price_promo', 'logistics', 'policy'],
    'C4_5': ['price_promo', 'policy'],
    'C5_4': ['content', 'price_promo'],
    'C5_5': ['content', 'price_promo'],
    'C5_14': ['content', 'merchandise'],
    'C7_3': ['trust_safety'],
    'C7_10': ['after_sales', 'logistics'],
    'C8_1': ['logistics'],
    'C8_2': ['trust_safety'],
    'C8_3': ['price_promo'],
    'A2': ['trust_safety', 'merchandise'],
    'A4': ['trust_safety', 'policy'],
    'A4M': ['trust_safety', 'policy'],
    'A7': ['trust_safety'],
    'A10': ['trust_safety'],
    'A11': ['trust_safety'],
    'A24': ['trust_safety'],
    'Q18ABC': ['trust_safety', 'price_promo'],
    'Q20': ['trust_safety', 'price_promo'],
    'Q21': ['trust_safety'],
    'Q25': ['price_promo', 'trust_safety'],
    'Q39': ['price_promo', 'policy'],
    'Q42': ['price_promo', 'policy'],
    'Q43': ['price_promo', 'trust_safety'],
    'C8_4': ['merchandise'],
}

TYPE_LABELS = {
    'cross_brand': '跨品牌对比',
    'within_brand': '品牌内背离',
    'segment': '人群背离',
    'broad_shift': '整体同向变化',
}
TYPE_WEIGHTS = {'cross_brand': 1.3, 'broad_shift': 1.25, 'segment': 1.2, 'within_brand': 1.0}
NPS_ID = 'NPS'
SEGMENT_TOTAL = 'Total'
SEGMENT_LABELS = {
    'Total': '全体',
    'P3M Initiate': '近 3 个月发起过售后',
    'P3M Not Initiate': '近 3 个月未发起售后',
    'user': '平台用户',
    'nonuser': '非用户',
    'male': '男性',
    'female': '女性',
    '新客': '新客',
    '老客': '老客',
}
# 可以两两比较的人群组；年龄段由 AGE_SEGMENT_PATTERN 识别
SEGMENT_GROUPS = [
    ('使用情况', ['user', 'nonuser']),
    ('性别', ['male', 'female']),
    ('新老客', ['新客', '老客']),
]
AGE_SEGMENT_PATTERN = r'^\d{2}\s*[-~～]\s*\d{2}$|^\d{2}\+$'
# 交付表“分人群T1B”：各品牌按性别、年龄、收入、地区拆开的 NPS。
# 分组名 → (中文名, 优先排查的方向)
SEGMENT_NPS_GROUPS = {
    'gender': ('性别', ['merchandise', 'content']),
    'age': ('年龄', ['content', 'price_promo']),
    'monthly household income': ('收入', ['price_promo', 'policy']),
    'income': ('收入', ['price_promo', 'policy']),
    '地区': ('地区', ['logistics']),
    'region': ('地区', ['logistics']),
    'purchase user type': ('新老用户', ['price_promo', 'after_sales']),
}
SEGMENT_NPS_LABELS = {
    'low income': '低收入', 'mid+high income': '中高收入', 'core': '核心地区', 'others': '其他地区',
    'old user': '老用户', 'new user': '新用户',
}

# 品牌名统一成工具里的平台名，便于和抓取结果对上。
BRAND_CANONICAL = {
    'tiktok shop': 'TikTok Shop', 'tts': 'TikTok Shop', 'tiktok': 'TikTok Shop',
    'amazon': 'Amazon', 'amz': 'Amazon',
    'mercado libre': 'Mercado Libre', 'mercado livre': 'Mercado Libre', 'meli': 'Mercado Libre', 'mercado': 'Mercado Libre',
    'shopee': 'Shopee', 'shp': 'Shopee',
    'shein': 'SHEIN', 'temu': 'TEMU', 'walmart': 'Walmart', 'ebay': 'eBay',
    'instagram': 'Instagram', 'ins': 'Instagram', 'ig': 'Instagram',
    'rakuten': 'Rakuten', 'rakuten ichiba': 'Rakuten', '楽天': 'Rakuten', '楽天市場': 'Rakuten', '乐天': 'Rakuten',
    'yahoo': 'Yahoo!ショッピング', 'yahoo shopping': 'Yahoo!ショッピング', 'yahoo!ショッピング': 'Yahoo!ショッピング',
    'qoo10': 'Qoo10', 'mercari': 'Mercari', 'メルカリ': 'Mercari',
}
BRAND_CANONICAL.update(anomaly_country_data.BRAND_CANONICAL)
# 新闻里品牌的其他写法（当地文字、中文译名），用于按品牌预筛新闻
BRAND_SEARCH_ALIASES = anomaly_country_data.BRAND_SEARCH_ALIASES


@dataclass
class KpiRecord:
    brand: str
    question_id: str
    label: str
    dimension: str
    segment: str
    prev: float | None
    curr: float
    gap: float | None
    n_prev: int | None = None
    n_curr: int | None = None
    z: float | None = None
    significant: bool = False
    threshold: float | None = None
    segment_group: str = ''
    prev_period: str = ''
    curr_period: str = ''
    baseline_period: str = ''
    baseline: float | None = None
    cs_feedback: str = ''
    locations: dict = field(default_factory=dict)

    @property
    def is_nps(self) -> bool:
        return self.question_id == NPS_ID


@dataclass
class Anomaly:
    anomaly_id: str
    type: str
    title: str
    brands: list[str]
    items: list[dict[str, Any]]
    directions: list[str]
    hypotheses: list[str]
    score: float
    significant_count: int
    note: str = ''
    rank_group: str = 'main'

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload['type_label'] = TYPE_LABELS.get(self.type, self.type)
        payload['direction_labels'] = [DIRECTIONS[key]['label'] for key in self.directions if key in DIRECTIONS]
        return payload


@dataclass
class AnomalyResult:
    records: list[KpiRecord]
    anomalies: list[Anomaly]
    brands: list[str]
    sources: list[str]
    warnings: list[str] = field(default_factory=list)
    settings: dict[str, Any] = field(default_factory=dict)
    long_term: dict[str, Any] = field(default_factory=dict)  # 长线看用了哪一期，见 _long_term_info

    def to_dict(self) -> dict[str, Any]:
        return {
            'brands': self.brands,
            'sources': self.sources,
            'warnings': self.warnings,
            'settings': self.settings,
            'long_term': self.long_term,
            'record_count': len(self.records),
            'kpi_rows': [dict(_item(record),locations=record.locations) for record in self.records],
            'anomalies': [anomaly.to_dict() for anomaly in self.anomalies],
        }


# ---------- 基础工具 ----------

clean_text = kpi_table_reader.clean_text
to_number = kpi_table_reader.to_number

_QUESTION_PREFIX = re.compile(r'^[\(（\[【]\s*(?:key|new|核心|新增|重点)\s*[\)）\]】]\s*|^(?:key|new)\s*[:：]\s*', re.I)


def normalize_question_id(value: Any) -> str:
    """题号统一成大写代码。能读 C1_1、C1_1(key)、(key) B1_1、B1_3.[platform]…、TR1(T4B)、SF1、A9。"""
    text = _QUESTION_PREFIX.sub('', unicodedata.normalize('NFKC', clean_text(value)))
    match = re.match(r'^([A-Za-z]\d+_\d+)(?![\d_A-Za-z])', text)
    if match:
        return match.group(1).upper()
    if text.upper() == NPS_ID:
        return NPS_ID
    # JP product security and cross-border shipping have no numeric sub-question suffix.
    jp = re.match(r'^(C8A|H3)(?=$|[\s(（.．:：])', text.upper())
    if jp:
        return jp[1]
    # 品牌健康度等指标代码，例如 TR1(T4B)、SF1、A9
    match = re.match(r'^([A-Z]{1,4}\d{1,3}(?:_\d+)?)(?=$|[\s(（.．:：])', text.upper())
    if match and (match.group(1) in KPI_CODE_PROFILES or '_' in match.group(1)):
        return match.group(1)
    # Payment NPS 的题号：A2、A4m、A10、A113，细项写成 A2.1 / A11.10（统一成 A2_1）；A1 是 NPS 题本身；末尾偶有多余句点（A4.8.）
    cleaned_a = text.rstrip('.．')
    match = re.fullmatch(r'(A\d{1,3}M?)(?:[._](\d{1,2}))?', cleaned_a.upper())
    if match and match.group(1) != 'A1':
        return match.group(1) + (f'_{match.group(2)}' if match.group(2) else '')
    # BNPL 问卷题号（Q18abc、Q20、Q21、Q25、Q39、Q42、Q43 等）
    match = re.fullmatch(r'(Q\d{1,3}[A-Z]{0,4})(?:[._](\d{1,2}))?', cleaned_a.upper())
    if match:
        return match.group(1) + (f'_{match.group(2)}' if match.group(2) else '')
    return ''


def load_survey_dimensions(survey_path: str | Path | None) -> dict[str, dict[str, str]]:
    """读问卷映射文件（一级指标、题号、EN、CN），返回 {题号: {dimension, cn}}。"""
    if not survey_path:
        return {}
    path = Path(survey_path)
    if not path.is_file():
        return {}
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception:
        return {}
    mapping: dict[str, dict[str, str]] = {}
    try:
        sheet = workbook.worksheets[0]
        for row in sheet.iter_rows(min_row=2, values_only=True):
            if not row or len(row) < 2:
                continue
            question_id = normalize_question_id(row[1])
            if not question_id:
                continue
            mapping[question_id] = {
                'dimension': clean_text(row[0]),
                'cn': clean_text(row[3]) if len(row) > 3 else '',
            }
    finally:
        workbook.close()
    # 再用主站的问卷解析补齐：EU 模板是“一级指标 EN / CN / 题号 / EN / CN”五列且一级指标是合并单元格，上面的四列读法读不到。
    try:
        import xlsx_source_test
        indicators = xlsx_source_test.load_survey_indicators_from_xlsx(str(path))
    except Exception:
        indicators = []
    for indicator in indicators:
        question_id = normalize_question_id(indicator.question_id)
        if not question_id:
            continue
        entry = mapping.setdefault(question_id, {'dimension': '', 'cn': ''})
        if not entry['dimension']:
            entry['dimension'] = clean_text(indicator.dimension)
        if not entry['cn']:
            entry['cn'] = clean_text(indicator.prompt_zh)
    return mapping


def _dimension_from_label(label: str) -> str:
    low = clean_text(label).lower()
    if not low:
        return ''
    if re.search(r'安全|security|fraud|privacy|数据|信任|trust|protect|official|verify|verified|policy|policies', low):
        return 'Safety'
    if re.search(r'cost|fee|rate|interest|利率|费率|费用|promotion|promo|促销|discount|折扣|price|价格', low):
        return 'Price'
    if re.search(r'refund|return|退款|退货|客服|customer service|逾期|overdue|还款|repay|bill|账单|dispute', low):
        return 'Post-purchase service'
    if re.search(r'limit|额度|申请|apply|application|注册|register|onboarding|approval|审批|分期|installment|tenor|可见|visibility|payment|支付|process|workflow|流程|wallet|card|使用意愿|满意度', low):
        return 'Product feature'
    return ''


def question_dimension(question_id: str, survey_map: dict[str, dict[str, str]], label: str = '') -> str:
    if question_id == NPS_ID:
        return NPS_ID
    known = (survey_map.get(question_id) or {}).get('dimension')
    if known:
        return DIMENSION_ALIASES.get(known, known)
    if question_id in KPI_CODE_PROFILES:
        return KPI_CODE_PROFILES[question_id][1]
    base_code = question_id.split('_')[0]
    dim = QUESTION_PREFIX_DIMENSIONS.get(base_code) or QUESTION_PREFIX_DIMENSIONS.get(re.sub(r'[A-Z]+$', '', base_code))
    if not dim:
        letter = re.match(r'^([A-Z]\d?)', base_code)
        dim = QUESTION_PREFIX_DIMENSIONS.get(letter.group(1), '') if letter else ''
    return dim or _dimension_from_label(label) or 'Other'


def question_directions(question_id: str, dimension: str) -> list[str]:
    base_code = question_id.split('_')[0]
    return list(QUESTION_DIRECTION_OVERRIDES.get(question_id) or QUESTION_DIRECTION_OVERRIDES.get(base_code) or DIMENSION_DIRECTIONS.get(dimension) or ['merchandise'])


def significance(prev: float | None, curr: float, n_prev: int | None, n_curr: int | None, *, is_nps: bool) -> tuple[float | None, float | None]:
    """返回 (z 值, 95% 显著所需的最小差值)。比例和 NPS 都按 0-100 的分值输入。"""
    if prev is None or not n_prev or not n_curr or n_prev <= 0 or n_curr <= 0:
        return None, None
    if gx_native is not None:
        return gx_native.significance(prev, curr, n_prev, n_curr, is_nps)
    if is_nps:
        var_prev = max(1 - (prev / 100) ** 2, 0.05)
        var_curr = max(1 - (curr / 100) ** 2, 0.05)
    else:
        p_prev = min(max(prev / 100, 0.001), 0.999)
        p_curr = min(max(curr / 100, 0.001), 0.999)
        var_prev = p_prev * (1 - p_prev)
        var_curr = p_curr * (1 - p_curr)
    se = math.sqrt(var_prev / n_prev + var_curr / n_curr) * 100
    if se <= 0:
        return None, None
    return round((curr - prev) / se, 2), round(1.96 * se, 1)


# ---------- 读取 ----------
# 表格按内容识别：不要求固定的表名、列位置或期数。底层解析在 kpi_table_reader。

_BRAND_LOOKUP: dict[str, str] = {}


def _squeeze(text: str) -> str:
    return re.sub(r'[\s\-_.·・/]+', '', text.lower())


def known_brand(value: Any) -> str | None:
    """是内置品牌表里的品牌就返回统一写法，否则返回 None。"""
    text = clean_text(value)
    if not text or len(text) > 40:
        return None
    if not _BRAND_LOOKUP:
        for key, name in BRAND_CANONICAL.items():
            _BRAND_LOOKUP.setdefault(key.lower(), name)
            _BRAND_LOOKUP.setdefault(_squeeze(key), name)
        for name in set(BRAND_CANONICAL.values()) | set(BRAND_SEARCH_ALIASES):
            _BRAND_LOOKUP.setdefault(name.lower(), name)
            _BRAND_LOOKUP.setdefault(_squeeze(name), name)
        # 新闻里的其他写法（当地文字、中文译名）也认
        for name, aliases in BRAND_SEARCH_ALIASES.items():
            for alias in aliases:
                if len(alias) >= 3 or not alias.isascii():
                    _BRAND_LOOKUP.setdefault(alias.lower(), name)
    return _BRAND_LOOKUP.get(text.lower()) or _BRAND_LOOKUP.get(_squeeze(text))


def canonical_brand(value: Any) -> str:
    text = clean_text(value)
    return known_brand(text) or text


_AUX_TITLE = re.compile(r'quota|配额|样本\s*id|保留|raw\s*data|respondent|bad\s*oe|set\s*up|sheetlink|^index|progress|进度|(?<![a-z])id(?![a-z])|column\s*link|来源|\bprofile\b', re.I)
_TITLE_DATE = re.compile(r'(?<!\d)(0[1-9]|1[0-2])([0-2]\d|3[01])(?!\d)')


def _is_after_sales_title(title: str) -> bool:
    # 「final 售后」「售后T1B」这类只写“售后”的表也是发起 / 未发起分块表
    return '发起' in title or 'initiate' in title.lower() or '售后' in title


def _is_segment_title(title: str) -> bool:
    return '人群' in title or 'segment' in title.lower()


def _title_tokens(title: str) -> set[str]:
    return {t for t in re.split(r'[\s()（）_\-·,，/]+', title.lower()) if t and not re.fullmatch(r't[12]b|售后|分人群|发起|未发起', t)}


def _companion_order(sheets: list, main_title: str) -> list:
    """同一本里有好几版售后 / 分人群表时，先用和主表同一版的（表名共有的词多，如 final、QC V5、1127），
    同样多时用靠后（较新）的那张。"""
    tokens = _title_tokens(main_title)
    return sorted(sheets, key=lambda s: (s.hidden, 'gap' in s.title.lower(), -len(tokens & _title_tokens(s.title)),
                                         't2b' in s.title.lower(), -s.index))


def _market_code_hint(country_code: str = '', filename: str = '') -> str:
    code = clean_text(country_code).upper()
    alias = {'JAPAN': 'JP', 'MEXICO': 'MX', 'FRANCE': 'FR', 'SPAIN': 'ES', 'GERMANY': 'DE', 'ITALY': 'IT',
             'BRAZIL': 'BR', 'THAILAND': 'TH', 'MALAYSIA': 'MY', 'INDONESIA': 'ID', 'PHILIPPINES': 'PH',
             'GB': 'UK', 'BRITAIN': 'UK'}
    if code in alias:
        return alias[code]
    if re.fullmatch(r'[A-Z]{2}', code):
        return code
    tokens = {t.upper() for t in re.split(r'[^A-Za-z]+', Path(str(filename)).stem) if len(t) == 2}
    tokens = {'UK' if t == 'GB' else t for t in tokens}
    markets = tokens & {'UK', 'FR', 'DE', 'ES', 'IT', 'MX', 'BR', 'MY', 'TH', 'ID', 'PH', 'JP', 'KR', 'SG'}
    return next(iter(markets)) if len(markets) == 1 else ''


def _sheet_market_match(sheet_title: str, market_hint: str, parsed: kpi_table_reader.MatrixSheet | None = None) -> int:
    if not market_hint:
        return 0
    tokens = {('UK' if t.upper() == 'GB' else t.upper())
              for t in re.split(r'[^A-Za-z]+', clean_text(sheet_title)) if len(t) in (2, 3)}
    sheet_markets = tokens & {'UK', 'FR', 'DE', 'ES', 'IT', 'MX', 'BR', 'MY', 'TH', 'ID', 'PH', 'JP', 'KR', 'SG'}
    if market_hint in sheet_markets:
        return 1
    if 'EU' in tokens and market_hint in {'FR', 'DE', 'ES', 'IT'} and parsed and parsed.blocks:
        return 1
    if sheet_markets and market_hint not in sheet_markets:
        return -1
    return 0


def _main_sheet_rank(sheet: kpi_table_reader.SheetGrid, status: int, parsed: kpi_table_reader.MatrixSheet | None = None, *, market_hint: str = '') -> tuple:
    """越大越优先：可见 > 市场匹配 > 两期都有数(或无期次单期横比) > 已知品牌 > 百分比量纲 > 主表(非HALO/A4m/to client) > 表名日期 > T1B > 品牌数 > 指标行数 > 靠后的表。"""
    lowered = sheet.title.lower()
    squeezed = lowered.replace(' ', '')
    if 'cs需求' in squeezed:
        tier = 3
    elif 't2b' in lowered or 'b2b' in lowered or 'a4m' in lowered or 'halo' in lowered or 'to client' in lowered or '看数模板' in squeezed:
        tier = 1
    else:
        tier = 2
    effective_status = 2 if status == 2 else (1 if (status == 1 and parsed and parsed.single_wave_benchmark) else (0 if status == 1 else -1))
    market_match = _sheet_market_match(sheet.title, market_hint, parsed)
    has_known = 1 if (parsed is None or any(b.known_brand for b in parsed.blocks)) else 0
    metric_vals = [abs(v) for r in (parsed.rows if parsed else []) if r.kind == 'metric' for vals in r.values for v in vals.values()]
    is_pct_scale = 1 if (not metric_vals or max(metric_vals) <= 100.0) else 0
    dates = [int(month + day) for month, day in _TITLE_DATE.findall(sheet.title)]
    is_dp_main = 1 if '00ap' in squeezed else (0 if re.search(r'0[12][cp]$|00[bcd][cp]$|00ac$', squeezed) else 1)
    # 同样是 T1B 的表，平台多的是主表（例如英国模板里「P3M T1B」6 个平台 vs「直播竞拍 T1B」专题表 2 个）
    brand_count = len({b.brand for b in parsed.blocks if b.known_brand and _block_segment(b.segment) == SEGMENT_TOTAL}) if parsed else 0
    metric_count = min(sum(1 for r in (parsed.rows if parsed else []) if r.kind in {'metric', 'nps'}), 500)
    # A market prefix must not promote a net score or T2B over a final T1B share.
    # Retain the preference for the requested market over an explicitly different one.
    net = bool(re.search(r't1b[-−–—_/]+[bt]2b|差值|净值', squeezed))
    final_share = 't1b' in squeezed and '定稿' in squeezed and not net
    scale_ok = is_pct_scale and not any(
        v < 0 for row in (parsed.rows if parsed else []) if row.kind == 'metric'
        for values in row.values for v in values.values())
    return (0 if sheet.hidden else 1, market_match >= 0, effective_status, has_known,
            scale_ok, not net, final_share, market_match, is_pct_scale, tier,
            max(dates) if dates else 0, 1 if 't1b' in lowered else 0, brand_count, is_dp_main, metric_count, sheet.index)


def _block_segment(text: str) -> str:
    lowered = clean_text(text).lower()
    if not lowered or lowered in {'total', 'all', 'overall', '全体', '整体', '总体', '合计'}:
        return SEGMENT_TOTAL
    if 'initiate' in lowered or '发起' in lowered:
        return 'P3M Not Initiate' if ('not' in lowered or '未' in lowered or '没' in lowered) else 'P3M Initiate'
    return normalize_segment(text)


# 看数表里给内部 QC 看的括号批注：(B2_1删后回溯)、（B2_3并行）、(B7_6并行）……不进交付稿
_LABEL_QC_NOTE = re.compile(r'\s*[\(（][^()（）]*?(?:[A-Za-z]\d+_\d+|删后|回溯|并行|平行|备注|QC)[^()（）]*?[\)）]', re.I)


def clean_label_qc_notes(label: str) -> str:
    return re.sub(r'\s+', ' ', _LABEL_QC_NOTE.sub('', clean_text(label))).strip()


def _resolve_metric_label(question_id: str, label: str, survey_map: dict[str, dict[str, str]]) -> str:
    if question_id == NPS_ID:
        return 'NPS'
    label = clean_label_qc_notes(label)
    short_zh = anomaly_country_data.QUESTION_LABELS_ZH.get(question_id, '')
    if short_zh and (
        not label
        or '[platform]' in label.lower()
        or '[平台]' in label
        or label.startswith('平台')
        or re.search(r'[有无]\s*(?:说明|photo)', label, re.I)
        or '做平行' in label
        or not kpi_table_reader._CJK.search(label)
        # 缺主语的短写法（「不重复/单一」）：用内置的完整说法（「商品推荐不重复」）
        or (len(label) <= 6 and (label.startswith(('不', '无', '没')) or '/' in label))
    ):
        return short_zh
    return label or short_zh or (survey_map.get(question_id) or {}).get('cn', '') or question_id


def _make_record(
    brand: str, question_id: str, label: str, segment: str, prev: float | None, curr: float,
    n_prev: int | None, n_curr: int | None, survey_map: dict[str, dict[str, str]], *, segment_group: str = '',
) -> KpiRecord:
    is_nps = question_id == NPS_ID
    z, threshold = significance(prev, curr, n_prev, n_curr, is_nps=is_nps)
    resolved_label = _resolve_metric_label(question_id, label, survey_map)
    return KpiRecord(
        brand=brand, question_id=question_id,
        label=resolved_label,
        dimension=question_dimension(question_id, survey_map, resolved_label), segment=segment,
        prev=round(prev, 2) if prev is not None else None,
        curr=round(curr, 2),
        gap=round(curr - prev, 2) if prev is not None else None,
        n_prev=n_prev, n_curr=n_curr, z=z, threshold=threshold,
        significant=bool(z is not None and abs(z) >= 1.96), segment_group=segment_group,
    )


def _matrix_factor(sheet: kpi_table_reader.MatrixSheet, labels: Iterable[str]) -> float:
    wanted = set(labels)
    pct_rows = []
    for row in sheet.rows:
        if row.kind != 'metric':
            continue
        vals = [value for values in row.values for label, value in values.items() if label in wanted]
        if vals and all(abs(v) <= 100.0 for v in vals):
            pct_rows.extend(vals)
    return kpi_table_reader.scale_factor(pct_rows)


def _baseline_candidates(sheet: kpi_table_reader.MatrixSheet, prev: str) -> list[str]:
    """比前一期更早、表里有数据的期次（按时间先后），长线对比期从这里选。"""
    counts = sheet.data_counts()
    return [period for period in sheet.periods[:sheet.periods.index(prev)] if counts.get(period)]


def _matrix_records(
    sheet: kpi_table_reader.MatrixSheet, prev: str | None, curr: str, survey_map: dict[str, dict[str, str]], *, after_sales: bool = False,
    baseline: str | None = None,
) -> list[KpiRecord]:
    """看数表 → 记录。after_sales=True 时只取“发起 / 未发起 / 新客 / 老客”人群，否则只取全体。prev=None 时为单期横比。"""
    factor = _matrix_factor(sheet, [p for p in (prev, curr) if p])
    is_large_matrix = sum(1 for r in sheet.rows if r.kind == 'metric') >= 15
    records: list[KpiRecord] = []
    seen: set[tuple[str, str, str]] = set()
    for row in sheet.rows:
        if row.kind not in {'metric', 'nps'}:
            continue
        row_vals_wanted = [value for values in row.values for lbl, value in values.items() if lbl in {prev, curr}]
        row_factor = 1.0 if (row_vals_wanted and any(abs(v) > 100.0 for v in row_vals_wanted)) else factor
        for position, block in enumerate(sheet.blocks):
            segment = _block_segment(block.segment)
            if after_sales != (segment != SEGMENT_TOTAL):
                continue
            values = row.values[position]
            if curr not in values or (prev is not None and prev not in values):
                continue
            curr_scaled = values[curr] * row_factor
            prev_scaled = values[prev] * row_factor if prev is not None else None
            if is_large_matrix and row.kind == 'metric' and (curr_scaled == 0 or (prev_scaled is not None and prev_scaled == 0)):
                continue
            key = (block.brand, segment, row.question_id)
            if key in seen:
                continue
            seen.add(key)
            sizes = (row.sizes or sheet.sizes)[position] or sheet.sizes[position]
            n_curr = sizes.get(curr)
            # 分人群的前一期基数表里常常没有，按后一期的大小估算
            n_prev = (sizes.get(prev) or (n_curr if after_sales else None)) if prev is not None else None
            record = _make_record(
                block.brand, row.question_id, row.label, segment, prev_scaled, curr_scaled,
                n_prev, n_curr, survey_map,
            )
            record.cs_feedback = row.cs_feedback[position] if row.cs_feedback else ''
            record.prev_period, record.curr_period = prev or '', curr
            # 长线对比期是 0：多半是没数的占位（本期、上期的 0 上面已跳过），不写长线看
            if baseline and prev is not None and values.get(baseline) is not None and values[baseline] != 0:
                record.baseline_period = baseline
                record.baseline = round(values[baseline] * row_factor, 2)
            record.locations = lineage.matrix(sheet,row,block,position,dict(prev=prev,curr=curr,baseline=record.baseline_period),row_factor)
            records.append(record)
    return records


def segment_group_key(value: Any) -> str:
    """人群分组名 → SEGMENT_NPS_GROUPS 的键；认不出返回空。"""
    lowered = clean_text(value).lower()
    if lowered in SEGMENT_NPS_GROUPS:
        return lowered
    if 'gender' in lowered or '性别' in lowered or lowered == 'sex':
        return 'gender'
    if re.search(r'\bage\b', lowered) or '年龄' in lowered:
        return 'age'
    if 'income' in lowered or '收入' in lowered:
        return 'income'
    if 'region' in lowered or '地区' in lowered or '区域' in lowered or 'city' in lowered or '城市' in lowered:
        return 'region'
    if 'user type' in lowered or '新老' in lowered:
        return 'purchase user type'
    return ''


def segment_nps_label(value: Any) -> str:
    text = re.sub(r'^\s*net\s*[:：]\s*', '', clean_text(value), flags=re.I)
    lowered = text.lower()
    normalized = normalize_segment(text)
    if normalized in SEGMENT_LABELS:
        return SEGMENT_LABELS[normalized]
    for key, label in SEGMENT_NPS_LABELS.items():
        if lowered.startswith(key):
            return label
    return text


def _segment_warnings(records: list[KpiRecord], skipped: list[str]) -> list[str]:
    warnings = []
    if skipped:
        warnings.append(f'{len(skipped)} 个人群没有数据（NA），已跳过：' + '、'.join(_ordered_unique(skipped)[:6]))
    small = _ordered_unique(r.segment for r in records if r.n_curr is not None and r.n_curr < 100)
    if small:
        warnings.append('部分人群后一期样本不足 100（' + '、'.join(small[:6]) + '），分人群 NPS 结论只作参考。')
    return warnings


_SEGMENT_FILTER = re.compile(r'^[A-Za-z][\w.]*\s*(?:=|==|<|>|in\b)', re.I)


def _parse_transposed_segment_nps(rows: list[tuple], periods: tuple[str, str] | None = None) -> tuple[list[KpiRecord], list[str]]:
    """分人群 NPS（转置横排，如 DE Payment V7「分人群NPS V7」）：列为人名分组/人群，Sample size 行紧跟各品牌样本量，NPS 行紧跟各品牌 NPS。"""
    group_row_idx = seg_row_idx = None
    for idx in range(min(len(rows) - 2, 10)):
        row = rows[idx]
        g_hits = sum(1 for col, cell in enumerate(row) if col >= 2 and segment_group_key(clean_text(cell)))
        if g_hits >= 2:
            nxt = rows[idx + 1]
            if any(clean_text(c).lower() in {'total', '全体', '18-24', 'male', 'female', 'low', 'middle', 'high'} for c in nxt[2:]):
                group_row_idx, seg_row_idx = idx, idx + 1
                break
    if group_row_idx is None or seg_row_idx is None:
        return [], []
    grp_row = rows[group_row_idx]
    seg_row = rows[seg_row_idx]
    width = max(len(grp_row), len(seg_row))
    col_meta: dict[int, tuple[str, str]] = {}
    cur_group = ''
    for col in range(2, width):
        g_txt = clean_text(grp_row[col]) if col < len(grp_row) else ''
        if g_txt:
            cur_group = g_txt
        s_txt = clean_text(seg_row[col]) if col < len(seg_row) else ''
        g_key = segment_group_key(cur_group)
        if g_key and s_txt and normalize_segment(s_txt) != SEGMENT_TOTAL and 'gap=' not in s_txt.lower():
            col_meta[col] = (g_key, s_txt)
    if not col_meta:
        return [], []

    period_label = ''
    for r in rows[:group_row_idx + 1]:
        for cell in r:
            p = kpi_table_reader.parse_period(cell)
            if p:
                period_label = p[0]
                break
        if period_label:
            break
    curr_period = (periods[1] if periods else '') or period_label or '当期'

    bases: dict[tuple[str, int], int] = {}
    nps_vals: dict[tuple[str, int], tuple[float, int]] = {}
    mode = ''
    for line_no, raw in enumerate(rows[seg_row_idx + 1:], seg_row_idx + 2):
        lead = clean_text(raw[0]) if raw else ''
        low_lead = lead.lower()
        if 'sample size' in low_lead or low_lead in {'base', '样本量', '基数'}:
            mode = 'base'
        elif low_lead in {'nps', 'nps score', 'nps得分'}:
            mode = 'nps'
        elif lead and mode in {'base', 'nps'}:
            if not any(known_brand(clean_text(c)) for c in raw[:3]):
                mode = ''
                continue
        if mode not in {'base', 'nps'}:
            continue
        brand_cell = next((clean_text(raw[c]) for c in range(min(4, len(raw))) if known_brand(clean_text(raw[c]))), '')
        if not brand_cell:
            continue
        brand = canonical_brand(brand_cell)
        for col in col_meta:
            if col >= len(raw):
                continue
            val = to_number(raw[col])
            if val is None:
                continue
            if mode == 'base' and val > 0:
                bases[(brand, col)] = int(round(val))
            elif mode == 'nps':
                nps_vals[(brand, col)] = (float(val), line_no)

    records: list[KpiRecord] = []
    for (brand, col), (val, line_no) in nps_vals.items():
        g_key, s_txt = col_meta[col]
        rec = _make_record(
            brand, NPS_ID, 'NPS', f'{SEGMENT_NPS_GROUPS[g_key][0]}：{segment_nps_label(s_txt)}',
            None, val, None, bases.get((brand, col)), {}, segment_group=g_key,
        )
        rec.curr_period = curr_period
        rec.locations = {'curr': lineage.point('', lineage.position(line_no, col), rec.curr)}
        records.append(rec)
    return records, ([] if not records else [f'分人群表为单期（{curr_period}）快照，仅记录本期分人群水平（无上期涨跌）。'])


def parse_segment_nps_sheet(rows: list[tuple], periods: tuple[str, str] | None = None) -> tuple[list[KpiRecord], list[str]]:
    """分人群 NPS（竖排）：每个品牌一块，首行是品牌名和 Score / Gap / User base，下面是各人群各期 NPS 和样本量。

    Score 和 User base 所在的列、期数都从表头读；periods 给出时优先比较这两期。
    """
    entries: list[tuple[str, str, str, dict[str, float], dict[str, int], int,dict[str,int]]] = []
    brand = group = ''
    score_col = base_col = None
    score_periods: list[tuple[str, int]] = []
    base_periods: dict[str, int] = {}
    expect_header = False
    labels_seen: list[str] = []
    for source_line,raw in enumerate(rows,1):
        cells = list(raw) + [None] * max(0, 12 - len(raw))
        lowered = [clean_text(cell).lower() for cell in cells]
        if 'score' in lowered and clean_text(cells[0]):
            brand = canonical_brand(cells[0])
            group = ''
            score_col = lowered.index('score')
            base_col = next((col for col, text in enumerate(lowered) if col > score_col and (text.startswith('user base') or text in {'base', 'sample size', '样本量', '基数'})), None)
            expect_header = True
            continue
        if not brand or score_col is None:
            continue
        if expect_header:
            expect_header = False
            limit = base_col if base_col is not None else len(cells)
            found = [(kpi_table_reader.parse_period(cells[col]), col) for col in range(score_col, limit)]
            found_periods = [(parsed[0], col) for parsed, col in found if parsed]
            if len(found_periods) >= 2:
                score_periods = found_periods
                base_periods = {}
                if base_col is not None:
                    for col in range(base_col, len(cells)):
                        parsed = kpi_table_reader.parse_period(cells[col])
                        if parsed:
                            base_periods.setdefault(parsed[0], col)
                for label, _ in score_periods:
                    if label not in labels_seen:
                        labels_seen.append(label)
                continue
        if not score_periods:
            # 没有期次表头时按最常见的版式：Score 两列，User base 两列
            score_periods = [('前一期', score_col), ('后一期', score_col + 1)]
            base_periods = {'前一期': base_col, '后一期': base_col + 1} if base_col is not None else {}
            labels_seen = ['前一期', '后一期']
        group_col, segment_col = max(score_col - 2, 0), max(score_col - 1, 0)
        # 有的版式在人群名和 Score 之间多一列筛选条件（S2=1、S1a=4&5&6）：人群名、大类各往左挪一列
        if score_col >= 3 and _SEGMENT_FILTER.match(clean_text(cells[segment_col]) or '-') and clean_text(cells[score_col - 2]):
            group_col, segment_col = score_col - 3, score_col - 2
        if clean_text(cells[group_col]).upper() == NPS_ID:
            continue
        if clean_text(cells[group_col]):
            group = clean_text(cells[group_col])
        segment_text = clean_text(cells[segment_col])
        if not segment_text or normalize_segment(segment_text) == SEGMENT_TOTAL:
            continue
        values = {label: to_number(cells[col]) for label, col in score_periods if col < len(cells)}
        bases = {label: to_number(cells[col]) for label, col in base_periods.items() if col is not None and col < len(cells)}
        entries.append((
            brand, group, segment_text,
            {label: value for label, value in values.items() if value is not None},
            {label: int(value) for label, value in bases.items() if value},source_line,dict(score_periods),
        ))
    labels = kpi_table_reader.order_periods(labels_seen)
    with_data = [label for label in labels if any(label in entry[3] for entry in entries)]
    if periods and periods[0] in with_data and periods[1] in with_data:
        prev_label, curr_label = periods
    elif len(with_data) >= 2:
        prev_label, curr_label = with_data[-2], with_data[-1]
    else:
        return _parse_transposed_segment_nps(rows, periods)
    records: list[KpiRecord] = []
    skipped: list[str] = []
    for brand, group, segment_text, values, bases, source_line, columns in entries:
        group_key = segment_group_key(group)
        if not group_key:
            continue
        if prev_label not in values or curr_label not in values:
            skipped.append(f'{brand} {segment_text}')
            continue
        record = _make_record(
            brand, NPS_ID, 'NPS', f'{SEGMENT_NPS_GROUPS[group_key][0]}：{segment_nps_label(segment_text)}',
            values[prev_label], values[curr_label], bases.get(prev_label), bases.get(curr_label), {}, segment_group=group_key,
        )
        record.prev_period, record.curr_period = prev_label, curr_label
        record.locations={key:lineage.point("",lineage.position(source_line,columns.get(period)),values[period])
                          for key,period in (("prev",prev_label),("curr",curr_label))}
        records.append(record)
    return records, _segment_warnings(records, skipped)


def _segment_matrix_records(sheet: kpi_table_reader.MatrixSheet, periods: tuple[str, str] | None) -> tuple[list[KpiRecord], list[str]]:
    """分人群 NPS（横排）：品牌横向分块，每行一个人群。"""
    prev, curr, _ = kpi_table_reader.choose_periods(sheet, periods)
    if not prev or not curr:
        return [], []
    records: list[KpiRecord] = []
    skipped: list[str] = []
    for row in sheet.rows:
        group_key = segment_group_key(row.group)
        if row.kind != 'segment' or not group_key or normalize_segment(row.label) == SEGMENT_TOTAL:
            continue
        for position, block in enumerate(sheet.blocks):
            values = row.values[position]
            if prev not in values or curr not in values:
                skipped.append(f'{block.brand} {row.label}')
                continue
            record = _make_record(
                block.brand, NPS_ID, 'NPS', f'{SEGMENT_NPS_GROUPS[group_key][0]}：{segment_nps_label(row.label)}',
                values[prev], values[curr], None, None, {}, segment_group=group_key,
            )
            record.prev_period, record.curr_period = prev, curr
            record.locations=lineage.matrix(sheet,row,block,position,dict(prev=prev,curr=curr))
            records.append(record)
    return records, _segment_warnings(records, skipped)


def _long_records(table: kpi_table_reader.LongTable, survey_map: dict[str, dict[str, str]]) -> tuple[list[KpiRecord], list[str]]:
    records: list[KpiRecord] = []
    free_text: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    kept_values: dict[tuple[str, str, str], tuple[Any, Any]] = {}
    dropped: list[str] = []
    for row in table.rows:
        question_id = normalize_question_id(row.question)
        if not question_id:
            # 不是标准题号（例如 Awareness、购物满意度）也保留，归到“其他”
            question_id = clean_text(row.question)[:40]
            free_text.append(question_id)
        segment = normalize_segment(row.segment) if row.segment else SEGMENT_TOTAL
        brand = canonical_brand(row.brand)
        key = (brand, segment, question_id)
        if key in seen:
            # 同一品牌×人群×指标出现两行：只用第一行。数值不同时要告诉用户，否则会悄悄用错一行
            kept = kept_values.get(key)
            if kept != (row.prev, row.curr):
                name = f'{brand} {question_id}' + (f'（{segment}）' if segment != SEGMENT_TOTAL else '')
                if question_id == NPS_ID or _change_sign(*kept) != _change_sign(row.prev, row.curr):
                    # NPS 两行不一致，或两行的涨跌方向相反：用哪一行都会写错结论，必须先改表
                    raise ValueError(
                        f'{name} 在表里有两行数值不同：{_fmt_nps(kept[0])} → {_fmt_nps(kept[1])} 和 '
                        f'{_fmt_nps(row.prev)} → {_fmt_nps(row.curr)}。请在原表里删掉错的一行再上传。')
                dropped.append(name)
            continue
        seen.add(key)
        kept_values[key] = (row.prev, row.curr)
        record = _make_record(brand, question_id, row.label, segment, row.prev, row.curr, row.n_prev, row.n_curr, survey_map)
        record.prev_period, record.curr_period = table.periods or ('', '')
        record.cs_feedback = row.cs_feedback
        if row.baseline is not None and row.baseline != 0:
            record.baseline_period, record.baseline = row.baseline_period, round(row.baseline, 2)
        record.locations={k:lineage.point("",address,getattr(record,k),scale=row.scale)
                          for k,address in row.addresses.items() if address and getattr(record,k,None) is not None}
        records.append(record)
    warnings = list(table.warnings)
    if free_text:
        names = _ordered_unique(free_text)
        warnings.append(f'{len(names)} 个指标不是标准题号（{"、".join(names[:5])}），方向按“其他”处理，搜索词可能不够准。')
    if dropped:
        names = _ordered_unique(dropped)
        warnings.append(f'{len(names)} 个指标在表里出现了不止一行且数值不同（{"、".join(names[:5])}），只用了第一行，请核对原表。')
    return records, warnings


def _fmt_nps(value: float | None) -> str:
    if value is None:
        return '空'
    return f'{float(value):g}'


def _change_sign(prev: float | None, curr: float | None) -> int:
    if prev is None or curr is None:
        return 0
    diff = float(curr) - float(prev)
    return (diff > 0) - (diff < 0)


@dataclass
class _MainPick:
    grid: kpi_table_reader.SheetGrid
    sheet: kpi_table_reader.MatrixSheet
    prev: str | None
    curr: str | None
    notes: list[str]

    @property
    def status(self) -> int:
        return 2 if self.prev and self.curr else (1 if self.curr else 0)


def _match_sheet_name(sheets: list[kpi_table_reader.SheetGrid], sheet_name: str) -> list[kpi_table_reader.SheetGrid]:
    wanted = clean_text(sheet_name).lower()
    exact = [sheet for sheet in sheets if clean_text(sheet.title).lower() == wanted]
    if exact:
        return exact
    partial = [sheet for sheet in sheets if wanted in clean_text(sheet.title).lower()]
    if partial:
        return partial
    names = '、'.join(sheet.title for sheet in sheets[:30])
    raise ValueError(f'文件里没有名为“{sheet_name}”的工作表。现有工作表：{names}')


def _pick_main_matrix(sheets: list[kpi_table_reader.SheetGrid], *, sheet_name: str = '', brand_hint: str = '', market_hint: str = '') -> tuple[_MainPick | None, list[_MainPick]]:
    """在所有工作表里找主看数表。返回 (选中的, 其他也能读的)。"""
    usable = [sheet for sheet in sheets if not sheet.raw_data and sheet.rows]
    if sheet_name:
        candidates = _match_sheet_name(usable or sheets, sheet_name)
    else:
        candidates = [sheet for sheet in usable if not _is_after_sales_title(sheet.title) and not _is_segment_title(sheet.title) and not _AUX_TITLE.search(sheet.title)]
    picks: list[_MainPick] = []
    for grid in candidates:
        try:
            sheet = kpi_table_reader.parse_matrix(grid.title, grid.rows, brand_of=known_brand, question_of=normalize_question_id,
                                                  brand_hint=brand_hint, market_hint=market_hint)
        except Exception:
            continue
        if sheet is None or not any(row.kind in {'metric', 'nps'} for row in sheet.rows):
            continue
        if not any(_block_segment(block.segment) == SEGMENT_TOTAL for block in sheet.blocks):
            continue
        prev, curr, notes = kpi_table_reader.choose_periods(sheet)
        picks.append(_MainPick(grid=grid, sheet=sheet, prev=prev, curr=curr, notes=notes))
    if not picks:
        return None, []
    picks.sort(key=lambda pick: _main_sheet_rank(pick.grid, pick.status, pick.sheet, market_hint=market_hint), reverse=True)
    return picks[0], picks[1:]


def _summary_sheet(sheets: list[kpi_table_reader.SheetGrid]) -> kpi_table_reader.SheetGrid | None:
    ordered = sorted(sheets, key=lambda sheet: (sheet.title.lower() != 'summary', sheet.hidden, sheet.index))
    for sheet in ordered:
        if sheet.raw_data or not sheet.rows:
            continue
        values, _ = parse_wave_summary(sheet.rows)
        if values:
            return sheet
    return None


def _explain_unreadable(path: Path, sheets: list[kpi_table_reader.SheetGrid], main: _MainPick | None, long_notes: list[str]) -> str:
    """读不出两期对比数据时，说明看到了什么、缺什么。"""
    if main is not None and main.status == 1:
        return (
            f'工作表“{main.grid.title}”里只有一期数据（{main.curr}），无法计算变化。'
            '请把上一期的同类表格传到“前一期文件”，或上传同时包含两期的表。'
        )
    if main is not None and main.status == 0:
        periods = ' / '.join(main.sheet.periods)
        if kpi_table_reader.has_uncached_formulas(path, main.grid.title):
            return f'工作表“{main.grid.title}”里是公式，但文件没有保存计算结果。请用 Excel 打开这个文件、保存一次后再上传。'
        return f'工作表“{main.grid.title}”找到了期次表头（{periods}），但数值还没有填。请填好数据后再上传。'
    if _summary_sheet(sheets) is not None:
        return '这是单期的汇总表（count / % 两段）。请把它作为“后一期文件”，同时在“前一期文件”里上传上一期的文件，并填写品牌。'
    if not any(sheet.rows for sheet in sheets):
        return '这个文件是空的，没有读到任何内容。请确认选对了文件；如果是 Excel，可以打开后另存一次再上传。'
    if long_notes:
        return '这个文件不像看数表：' + '；'.join(long_notes) + '。请上传 QC 看数表 / 交付表（表头有平台名和两期期次，左边一列是题号）。'
    raw = [sheet.title for sheet in sheets if sheet.raw_data]
    if raw and len(raw) == len([sheet for sheet in sheets if sheet.rows]):
        return '这个文件是原始数据（每行一位受访者），不是指标汇总表。请上传 QC 看数表 / 交付表。'
    if raw:
        return (f'这个文件里的“{"、".join(raw[:3])}”是原始数据（每行一位受访者），其他表里也没有找到两期对比的指标。'
                '看起来是 QC 数据文件，不是看数表；请上传 QC 看数表 / 交付表。')
    is_text_file = path.suffix.lower() in {'.csv', '.tsv', '.txt'}
    names = '、'.join(sheet.title for sheet in sheets[:12]) or '（空）'
    return (
        '没有读到可以对比的 KPI 数据。请上传 QC 看数表 / 交付表：表头有平台名和两期期次（例如 26Q3 / 26Q4），左边一列是题号。'
        '也可以是一张四列的表：平台、题号、上期数值、本期数值。'
        + ('' if is_text_file else f'已检查的工作表：{names}。如果数据在别的工作表里，可以在“高级设置”里填写工作表名。')
    )


def _align_period_labels(records: list['KpiRecord'], main_periods: tuple[str, str], main_baseline: str | None = None) -> None:
    """分人群 / 售后表的期次写法和主表不同（26Q2 vs 2026Q2）时，统一显示成主表的写法。"""
    by_key = {}
    for label in (*main_periods, *([main_baseline] if main_baseline else [])):
        key = (kpi_table_reader.parse_period(label) or (label, None))[1]
        if key is not None:
            by_key[key] = label

    def aligned(label: str) -> str:
        if not label:
            return label
        key = (kpi_table_reader.parse_period(label) or (label, None))[1]
        return by_key.get(key, label) if key is not None else label

    for record in records:
        record.prev_period = aligned(record.prev_period)
        record.curr_period = aligned(record.curr_period)
        record.baseline_period = aligned(record.baseline_period)


def _long_term_info(filled: list[str], prev: str, curr: str, baseline: str | None, how: str, candidates: list[str], asked: str) -> dict[str, Any]:
    """长线看用了哪一期、为什么，给识别结果卡片和归因稿里的提示用。"""
    return {
        'periods': list(filled), 'prev': prev, 'curr': curr, 'baseline': baseline or '', 'how': how,
        'candidates': list(candidates), 'yoy': kpi_table_reader.last_year_label(curr), 'asked': clean_text(asked),
    }


def _long_term_warnings(info: dict[str, Any]) -> list[str]:
    """只在「长线对比期」填的期次表里找不到时提示；其余情况识别结果卡片里会写明。"""
    asked = info.get('asked') or ''
    if not asked or info.get('how') in ('preferred', 'off'):
        return []
    available = '、'.join(info.get('candidates') or [])
    rule = {'yoy': '去年同期', 'nearest': '最接近一年前的一期', 'earliest': '表里最早的一期'}.get(info.get('how') or '', '自动规则')
    if kpi_table_reader.match_period(asked, [p for p in (info.get('prev'), info.get('curr')) if p]):
        # 填的是本次比较的上期或本期：表里有，只是不能当长线对比期
        which = '本期' if kpi_table_reader.match_period(asked, [info.get('curr') or '']) else '上期'
        reason = f'「长线对比期」填的「{asked}」是这次比较的{which}，长线对比期要比上期 {info["prev"]} 更早'
        if info.get('baseline'):
            return [f'{reason}（可选：{available}），这次按{rule}比较 {info["baseline"]} → {info["curr"]}。']
        return [f'{reason}；表里没有更早的一期，这次写不了长线看。']
    if info.get('baseline'):
        return [f'「长线对比期」填的「{asked}」在表里找不到（可选：{available}），这次按{rule}比较 {info["baseline"]} → {info["curr"]}。']
    return [f'「长线对比期」填的「{asked}」在表里找不到；表里没有比 {info["prev"]} 更早的一期，这次写不了长线看。']


def read_kpi_file(
    path: str | Path, *, survey_path: str | Path | None = None, sheet_name: str = '', brand: str = '',
    long_baseline: str = '', long_info: dict[str, Any] | None = None, country_code: str = '',
) -> tuple[list[KpiRecord], list[str], list[str]]:
    """返回 (记录, 读到的表名, 提示)。

    long_baseline 指定长线看的对比期（留空 = 去年同期，见 kpi_table_reader.choose_baseline）；
    给了 long_info 时，把长线用了哪一期写进去（_long_term_info 的格式）。
    """
    file_path = Path(path)
    survey_map = load_survey_dimensions(survey_path)
    brand_hint = canonical_brand(brand) if clean_text(brand) else ''
    market_hint = _market_code_hint(country_code, file_path.name)
    sheets = kpi_table_reader.open_table_file(file_path)
    records: list[KpiRecord] = []
    sources: list[str] = []
    warnings: list[str] = []

    main, others = _pick_main_matrix(sheets, sheet_name=sheet_name, brand_hint=brand_hint, market_hint=market_hint)
    main_baseline: str | None = None
    long_term: dict[str, Any] = {}
    if main is not None and main.status == 2:
        candidates = _baseline_candidates(main.sheet, main.prev)
        main_baseline, how = kpi_table_reader.choose_baseline(candidates, main.curr, long_baseline)
        records = _matrix_records(main.sheet, main.prev, main.curr, survey_map, baseline=main_baseline)
        if any(_block_segment(block.segment) != SEGMENT_TOTAL for block in main.sheet.blocks):
            records.extend(_matrix_records(main.sheet, main.prev, main.curr, survey_map, after_sales=True, baseline=main_baseline))
        counts = main.sheet.data_counts()
        filled = [period for period in main.sheet.periods if counts.get(period)]
        long_term = _long_term_info(filled, main.prev, main.curr, main_baseline, how, candidates, long_baseline)
    elif main is not None and main.status == 1 and main.sheet.single_wave_benchmark and main.curr:
        records = _matrix_records(main.sheet, None, main.curr, survey_map)
        warnings.append(f'{main.grid.title}：当前表为单期横比表（{main.curr}），已按同业对比水平读取（无上期涨跌）。')
    if records:
        sources.append(main.grid.title)
        warnings.extend(main.notes)
        warnings.extend(f'{main.grid.title}：{note}' for note in main.sheet.warnings)
        if _matrix_factor(main.sheet, [p for p in (main.prev, main.curr) if p]) != 1.0:
            warnings.append(f'{main.grid.title}：数值是 0–1 的小数，已按百分比换算（×100）。')
        if not any(record.n_curr for record in records):
            warnings.append(f'{main.grid.title}：没有找到 Sample size 行，无法计算显著性')
        similar = [pick.grid.title for pick in others if pick.status == 2 or (pick.status == 1 and pick.sheet.single_wave_benchmark)]
        if similar and not sheet_name:
            warnings.append(f'文件里还有其他可读的表（{"、".join(similar[:5])}），这次用的是“{main.grid.title}”。要换一张表，在“高级设置”里填写工作表名。')
        periods = (main.prev, main.curr) if main.prev and main.curr else None
        usable = [sheet for sheet in sheets if not sheet.raw_data and sheet.rows and sheet is not main.grid]
        usable = _companion_order(usable, main.grid.title)
        skipped_after_sales: list[str] = []
        if periods:
            for grid in usable:
                if not _is_after_sales_title(grid.title):
                    continue
                try:
                    sheet = kpi_table_reader.parse_matrix(grid.title, grid.rows, brand_of=known_brand, question_of=normalize_question_id,
                                                          brand_hint=brand_hint, market_hint=market_hint)
                except Exception:
                    sheet = None
                if sheet is None:
                    # 「售后GAP」这类汇总页读不了：看下一张售后表，都读不了才提示
                    skipped_after_sales.append(grid.title)
                    continue
                prev, curr, notes = kpi_table_reader.choose_periods(sheet, periods)
                own_baseline = kpi_table_reader.match_period(main_baseline, _baseline_candidates(sheet, prev)) if prev and curr and main_baseline else None
                parsed = _matrix_records(sheet, prev, curr, survey_map, after_sales=True, baseline=own_baseline) if prev and curr else []
                if parsed:
                    records.extend(parsed)
                    sources.append(grid.title)
                    warnings.extend(f'{grid.title}：{note}' for note in sheet.warnings)
                    skipped_after_sales.clear()
                    break
                skipped_after_sales.append(grid.title)
        if skipped_after_sales:
            warnings.append(f'{"、".join(skipped_after_sales[:3])}：售后发起表结构无法识别，已跳过')
        for grid in usable:
            if not _is_segment_title(grid.title) or _is_after_sales_title(grid.title):
                continue
            try:
                parsed, sheet_warnings = parse_segment_nps_sheet(grid.rows, periods)
                if not parsed and periods:
                    sheet = kpi_table_reader.parse_matrix(grid.title, grid.rows, brand_of=known_brand, question_of=normalize_question_id,
                                                          brand_hint=brand_hint, row_mode='segment', market_hint=market_hint)
                    parsed, sheet_warnings = _segment_matrix_records(sheet, periods) if sheet is not None else ([], [])
            except Exception:
                parsed, sheet_warnings = [], []
            if parsed:
                lineage.attach(parsed,grid.title)
                records.extend(parsed)
                sources.append(grid.title)
                warnings.extend(f'{grid.title}：{item}' for item in sheet_warnings)
                break
    if not records and (main is None or main.status == 0):
        # 整本只有「售后发起 / 未发起」分人群表（没有全体）：按分人群读，不当成读不出
        for grid in [sheet for sheet in sheets if not sheet.raw_data and sheet.rows and _is_after_sales_title(sheet.title)]:
            if sheet_name and grid.title not in [g.title for g in _match_sheet_name(sheets, sheet_name)]:
                continue
            try:
                sheet = kpi_table_reader.parse_matrix(grid.title, grid.rows, brand_of=known_brand, question_of=normalize_question_id, brand_hint=brand_hint)
            except Exception:
                sheet = None
            if sheet is None:
                continue
            prev, curr, notes = kpi_table_reader.choose_periods(sheet)
            if not (prev and curr):
                continue
            candidates = _baseline_candidates(sheet, prev)
            own_baseline, how = kpi_table_reader.choose_baseline(candidates, curr, long_baseline)
            totals = _matrix_records(sheet, prev, curr, survey_map, baseline=own_baseline)
            parsed = totals + _matrix_records(sheet, prev, curr, survey_map, after_sales=True, baseline=own_baseline)
            if not parsed:
                continue
            records = parsed
            sources.append(grid.title)
            warnings.append(
                f'{grid.title}：文件里只有这张售后「发起 / 未发起」分人群表，'
                + ('按主表读取（全体 + 发起 / 未发起人群）。' if totals else '没有全体数据，按分人群读取。')
            )
            warnings.extend(notes)
            warnings.extend(f'{grid.title}：{note}' for note in sheet.warnings)
            counts = sheet.data_counts()
            filled = [period for period in sheet.periods if counts.get(period)]
            long_term = _long_term_info(filled, prev, curr, own_baseline, how, candidates, long_baseline)
            break
    long_notes: list[str] = []
    if not records:
        candidates = [sheet for sheet in sheets if not sheet.raw_data and sheet.rows]
        if sheet_name:
            candidates = _match_sheet_name(candidates or sheets, sheet_name)
        candidates.sort(key=lambda sheet: (sheet.hidden, sheet.index))
        for grid in candidates:
            try:
                table = kpi_table_reader.parse_long_grid(grid.rows, brand_hint=brand_hint, long_baseline=long_baseline)
            except Exception:
                table = None
            if table is None:
                continue
            if table.rows:
                records, long_warnings = _long_records(table, survey_map)
                lineage.attach(records,grid.title)
                sources.append(grid.title)
                warnings.extend(long_warnings)
                if table.periods:
                    long_term = _long_term_info(table.filled_periods, table.periods[0], table.periods[1], table.baseline_period or None,
                                                table.baseline_how, table.baseline_candidates, long_baseline)
                break
            long_notes.extend(table.missing)
    if not records:
        raise ValueError(_explain_unreadable(file_path, sheets, main, _ordered_unique(long_notes)))
    if main is not None and main.prev and main.curr:
        _align_period_labels(records, (main.prev, main.curr), main_baseline)
    if long_term:
        warnings.extend(_long_term_warnings(long_term))
        if long_info is not None:
            long_info.update(long_term)
    totals = [record for record in records if record.segment == SEGMENT_TOTAL]
    if len(totals) >= 10 and all(record.gap == 0 for record in totals if record.gap is not None) and any(record.gap is not None for record in totals):
        warnings.append('前后两期的数值完全相同，后一期可能还是占位数据，请确认表里已经填了最新结果。')
    return records, sources, warnings


def normalize_segment(value: Any) -> str:
    text = clean_text(value)
    lowered = text.lower().replace(' ', '').replace('-', '')
    if lowered in {'total', 'all', 'overall', '全体', '整体', '总体'}:
        return SEGMENT_TOTAL
    if lowered in {'user', 'users', '用户', 'tiktokusers', 'tiktokuser'}:
        return 'user'
    if lowered in {'nonuser', 'nonusers', '非用户', 'tiktoknonusers', 'tiktoknonuser'}:
        return 'nonuser'
    if lowered in {'male', 'man', 'men', '男', '男性'}:
        return 'male'
    if lowered in {'female', 'woman', 'women', '女', '女性'}:
        return 'female'
    return text


_PERCENT_HEADERS = {'%', '％', 'percent', 'percentage', 'pct', '占比', '比例', '百分比'}
_BASE_ROWS = {'total base', 'base', 'sample size', 'n', '样本量', '基数', '总样本'}


def parse_wave_summary(rows: list[tuple], *, coordinates=None) -> tuple[dict[str, dict[str, tuple[float, int | None]]], dict[str, int]]:
    """读前后测汇总表（人数表 + % 表，列为人群）。

    返回 ({人群: {指标: (百分比, 人群样本量)}}, {人群: 样本量})。
    人数表的表头不要求写 count，只要列名和 % 表一致即可。
    """
    pct_header = None
    for index, row in enumerate(rows):
        if clean_text(row[0] if row else '').lower() in _PERCENT_HEADERS:
            pct_header = index
            break
    if pct_header is None:
        return {}, {}
    header = rows[pct_header]
    segments = [(col, normalize_segment(cell)) for col, cell in enumerate(header) if col > 0 and clean_text(cell)]
    if not segments:
        return {}, {}
    names = {segment for _, segment in segments}
    count_header = None
    for index in range(pct_header - 1, -1, -1):
        row = rows[index]
        row_names = {normalize_segment(cell) for col, cell in enumerate(row) if col > 0 and clean_text(cell)}
        if clean_text(row[0] if row else '') and len(row_names & names) * 2 >= len(names):
            count_header = index
            break
    bases: dict[str, int] = {}
    if count_header is not None:
        count_cols = {normalize_segment(cell): col for col, cell in enumerate(rows[count_header]) if col > 0 and clean_text(cell)}
        for row in rows[count_header + 1:pct_header]:
            if clean_text(row[0] if row else '').lower() in _BASE_ROWS:
                for segment, col in count_cols.items():
                    value = to_number(row[col]) if col < len(row) else None
                    if value:
                        bases[segment] = int(value)
                break
    values: dict[str, dict[str, tuple[float, int | None]]] = {}
    for source_line,row in enumerate(rows[pct_header + 1:],pct_header+2):
        if not row or not clean_text(row[0]):
            break
        label = clean_text(row[0])
        if label.upper() in COMPOSITION_ROWS:
            key = label.upper()
        else:
            key = normalize_question_id(label)
            if not key:
                continue
        for col, segment in segments:
            value = to_number(row[col]) if col < len(row) else None
            if value is None:
                continue
            percent = kpi_table_reader.wave_percent(value)
            if coordinates is not None:
                coordinates[segment,key]=lineage.position(source_line,col)
            values.setdefault(segment, {})[key] = (round(percent, 2), bases.get(segment))
    return values, bases


def read_wave_workbook(path: str | Path, *, coordinates=None) -> tuple[dict[str, dict[str, tuple[float, int | None]]], dict[str, int], str]:
    sheets = kpi_table_reader.open_table_file(path)
    sheet = _summary_sheet(sheets)
    if sheet is None:
        return {}, {}, ''
    values, bases = parse_wave_summary(sheet.rows,coordinates=coordinates)
    return values, bases, sheet.title


def _read_matrix_pair(
    prev_path: str | Path, curr_path: str | Path, *, brand: str, survey_map: dict[str, dict[str, str]], sheet_name: str = '',
) -> tuple[list[KpiRecord], list[str], list[str]]:
    """两份看数表各取最新一期来比较（例如两个季度各一份单期的 QC 表）。"""
    brand_hint = canonical_brand(brand) if clean_text(brand) else ''
    picks = []
    for name, path in (('前一期', prev_path), ('后一期', curr_path)):
        sheets = kpi_table_reader.open_table_file(path)
        pick, _ = _pick_main_matrix(sheets, sheet_name=sheet_name, brand_hint=brand_hint)
        if pick is None or not pick.curr:
            raise ValueError(f'{name}文件：' + _explain_unreadable(Path(path), sheets, pick, []))
        picks.append(pick)
    prev_pick, curr_pick = picks
    factor = kpi_table_reader.scale_factor([
        value
        for pick in picks for row in pick.sheet.rows if row.kind == 'metric'
        for values in row.values for label, value in values.items() if label == pick.curr
    ])

    cells={}
    def collect(pick: _MainPick) -> dict[tuple[str, str], tuple[float, int | None, str]]:
        table: dict[tuple[str, str], tuple[float, int | None, str]] = {}
        for row in pick.sheet.rows:
            if row.kind not in {'metric', 'nps'}:
                continue
            for position, block in enumerate(pick.sheet.blocks):
                if _block_segment(block.segment) != SEGMENT_TOTAL or pick.curr not in row.values[position]:
                    continue
                side="previous" if pick is prev_pick else "current"
                cells.setdefault((side,block.brand,row.question_id),lineage.point(pick.grid.title,
                    lineage.position(row.line,block.column_of(pick.curr)),row.values[position][pick.curr]*factor,side,factor))
                table.setdefault((block.brand, row.question_id), (row.values[position][pick.curr] * factor, pick.sheet.sizes[position].get(pick.curr), row.label))
        return table

    prev_table, curr_table = collect(prev_pick), collect(curr_pick)
    records = [
        _make_record(brand_name, question_id, label or prev_table[(brand_name, question_id)][2], SEGMENT_TOTAL, prev_table[(brand_name, question_id)][0], curr, prev_table[(brand_name, question_id)][1], n_curr, survey_map)
        for (brand_name, question_id), (curr, n_curr, label) in curr_table.items() if (brand_name, question_id) in prev_table
    ]
    if not records:
        raise ValueError('前后两份文件里没有相同的品牌和题号，无法对比。请确认两份是同一个项目、同一种版式的表。')
    for record in records:
        record.prev_period, record.curr_period = prev_pick.curr, curr_pick.curr
        record.locations={k:cells[side,record.brand,record.question_id] for k,side in (("prev","previous"),("curr","current"))}
    warnings = [*prev_pick.sheet.warnings, *curr_pick.sheet.warnings]
    if (kpi_table_reader.parse_period(prev_pick.curr) or (prev_pick.curr, prev_pick.curr))[1] == (kpi_table_reader.parse_period(curr_pick.curr) or (curr_pick.curr, curr_pick.curr))[1]:
        warnings.append(f'两份文件的期次名相同（{curr_pick.curr}），请确认没有传成同一期。')
    only_curr = len(curr_table) - len(records)
    if only_curr > 0:
        warnings.append(f'后一期有 {only_curr} 个品牌×指标在前一期里找不到，没有参与对比。')
    sources = [f'前一期 {prev_pick.grid.title}（{prev_pick.curr}）', f'后一期 {curr_pick.grid.title}（{curr_pick.curr}）']
    return records, sources, _ordered_unique(warnings)


def _wave_file_label(path: str | Path, sheet_title: str, default: str) -> str:
    """两期分开上传时每期的名字：先看工作表名，再看文件名里的期次写法（Pre / Post / Week4 / W4 / 26Q4），都没有用 default。"""
    for text in (clean_text(sheet_title), Path(path).stem):
        for token in re.split(r'[\s_\-（）()\[\]【】]+', text or ''):
            parsed = kpi_table_reader.parse_period(token)
            if parsed:
                return parsed[0]
    return default


def read_wave_pair(
    prev_path: str | Path,
    curr_path: str | Path,
    *,
    brand: str,
    survey_map: dict[str, dict[str, str]] | None = None,
    sheet_name: str = '',
) -> tuple[list[KpiRecord], list[str], list[str]]:
    """前后两期分开的文件：汇总表（例如广告活动前测 / 后测），或两份单期的看数表。"""
    survey_map = survey_map or {}
    left,right={},{}
    prev_values, _, prev_sheet = read_wave_workbook(prev_path,coordinates=left)
    curr_values, _, curr_sheet = read_wave_workbook(curr_path,coordinates=right)
    prev_label = _wave_file_label(prev_path, prev_sheet, '前一期')
    curr_label = _wave_file_label(curr_path, curr_sheet, '后一期')
    if prev_label == curr_label:
        prev_label, curr_label = '前一期', '后一期'
    if not prev_values or not curr_values:
        if prev_values or curr_values:
            raise ValueError('前后两期文件的版式不一样：一份是汇总表（count / % 两段），另一份不是。请上传同一种版式的两期文件。')
        return _read_matrix_pair(prev_path, curr_path, brand=brand, survey_map=survey_map, sheet_name=sheet_name)
    if not clean_text(brand):
        raise ValueError('前后两期是单品牌的汇总表，请填写品牌名称。')
    brand = clean_text(brand)
    records: list[KpiRecord] = []
    warnings: list[str] = []
    for segment, curr_items in curr_values.items():
        prev_items = prev_values.get(segment) or {}
        for key, (curr, n_curr) in curr_items.items():
            if key in COMPOSITION_ROWS or key not in prev_items:
                continue
            prev, n_prev = prev_items[key]
            profile = KPI_CODE_PROFILES.get(key)
            label = profile[0] if profile else (survey_map.get(key) or {}).get('cn') or key
            z, threshold = significance(prev, curr, n_prev, n_curr, is_nps=key == NPS_ID)
            records.append(KpiRecord(
                brand=brand, question_id=key, label=label, dimension=question_dimension(key, survey_map),
                segment=segment, prev=round(prev, 2), curr=round(curr, 2), gap=round(curr - prev, 2),
                n_prev=n_prev, n_curr=n_curr, z=z, threshold=threshold,
                significant=bool(z is not None and abs(z) >= 1.96),
                prev_period=prev_label, curr_period=curr_label,
                locations={"prev":lineage.point(prev_sheet,left.get((segment,key)),prev,"previous"),
                       "curr":lineage.point(curr_sheet,right.get((segment,key)),curr)},
            ))
    # 样本结构：平台用户占比变化会让“全体”指标跟着变
    prev_usage = (prev_values.get(SEGMENT_TOTAL) or {}).get('USAGE')
    curr_usage = (curr_values.get(SEGMENT_TOTAL) or {}).get('USAGE')
    if prev_usage and curr_usage and abs(curr_usage[0] - prev_usage[0]) >= 3:
        warnings.append(
            f'样本结构变化：平台用户占比 {prev_usage[0]:.1f}% → {curr_usage[0]:.1f}%。'
            '用户和非用户的指标水平差别大，“全体”的变化有一部分来自结构差异，优先看分人群结果。'
        )
    prev_base = (prev_values.get(SEGMENT_TOTAL) or {})
    small = [segment for segment, items in curr_values.items() for key, (_, n) in items.items() if n and n < 100 and key not in COMPOSITION_ROWS]
    if small:
        warnings.append(f"后一期部分人群样本量不足 100（{'、'.join(SEGMENT_LABELS.get(seg, seg) for seg in _ordered_unique(small))}），分人群结论只作参考。")
    if not prev_base:
        warnings.append('前一期没有“total”列，无法比较全体结果。')
    only_prev = sorted(set(prev_values) - set(curr_values))
    only_curr = sorted(set(curr_values) - set(prev_values))
    if only_prev or only_curr:
        warnings.append('前后两期的人群列不完全一样，只比较了两期都有的人群。' + (f'仅前一期有：{"、".join(only_prev)}。' if only_prev else '') + (f'仅后一期有：{"、".join(only_curr)}。' if only_curr else ''))
    return records, [f'前一期 {prev_sheet} 表', f'后一期 {curr_sheet} 表'], warnings


# ---------- 检测 ----------

def _item(record: KpiRecord) -> dict[str, Any]:
    return {
        'brand': record.brand,
        'question_id': record.question_id,
        'label': record.label,
        'dimension': record.dimension,
        'dimension_zh': DIMENSION_ZH.get(record.dimension, record.dimension),
        'segment': record.segment,
        'segment_label': SEGMENT_LABELS.get(record.segment, record.segment),
        'segment_group': record.segment_group,
        'prev': record.prev,
        'curr': record.curr,
        'gap': record.gap,
        'cs_feedback': record.cs_feedback,
        'prev_period': record.prev_period, 'curr_period': record.curr_period,
        'baseline_period': record.baseline_period, 'baseline': record.baseline,
        'direction': 'up' if (record.gap or 0) > 0 else 'down' if (record.gap or 0) < 0 else 'flat',
        'n_prev': record.n_prev,
        'n_curr': record.n_curr,
        'z': record.z,
        'threshold': record.threshold,
        'significant': record.significant,
    }


def _ordered_unique(values: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _hypotheses(directions: list[str]) -> list[str]:
    return [f"{DIRECTIONS[key]['label']}：{DIRECTIONS[key]['mechanism']}" for key in directions if key in DIRECTIONS]


def _fmt_gap(value: float) -> str:
    return f'{value:+.1f}'


def detect_cross_brand(records: list[KpiRecord], min_gap: float, min_cross_spread: float = 3.0) -> list[Anomaly]:
    by_question: dict[str, list[KpiRecord]] = {}
    for record in records:
        if record.segment == SEGMENT_TOTAL and not record.is_nps:
            by_question.setdefault(record.question_id, []).append(record)
    has_two_wave = any(r.gap is not None for items in by_question.values() for r in items)
    groups: dict[tuple, list[tuple[str, list[KpiRecord], list[KpiRecord]]]] = {}
    for question_id, items in by_question.items():
        if has_two_wave:
            with_gap = [item for item in items if item.gap is not None]
            if not with_gap:
                continue
            if gx_native is not None:
                ups, downs = gx_native.split_moves(with_gap, min_gap, ordered_down=True)
            else:
                ups = sorted([item for item in with_gap if item.gap >= min_gap], key=lambda item: -item.gap)
                downs = sorted([item for item in with_gap if item.gap <= -min_gap], key=lambda item: item.gap)
            if not ups or not downs or ups[0].gap - downs[0].gap < min_cross_spread:
                continue
            key = (items[0].dimension, frozenset(item.brand for item in ups), frozenset(item.brand for item in downs))
            groups.setdefault(key, []).append((question_id, ups, downs))
        else:
            if len(items) < 2:
                continue
            best = max(items, key=lambda r: r.curr)
            worst = min(items, key=lambda r: r.curr)
            if best.brand == worst.brand or best.curr - worst.curr < max(min_cross_spread, 5.0):
                continue
            key = (items[0].dimension, frozenset({best.brand}), frozenset({worst.brand}))
            groups.setdefault(key, []).append((question_id, [best], [worst]))
    anomalies: list[Anomaly] = []
    for (dimension, up_brands, down_brands), entries in groups.items():
        items: list[dict[str, Any]] = []
        spread = 0.0
        for _, ups, downs in entries:
            items.extend(_item(record) for record in [*ups, *downs])
            spread += (ups[0].gap - downs[0].gap) if has_two_wave else (ups[0].curr - downs[0].curr)
        labels = '、'.join(_ordered_unique(item['label'] for item in items))
        up_text = '、'.join(sorted(up_brands))
        down_text = '、'.join(sorted(down_brands))
        directions = _ordered_unique(direction for question_id, _, _ in entries for direction in question_directions(question_id, dimension))
        significant_count = sum(1 for item in items if item['significant'])
        if gx_native is not None:
            score = round(gx_native.cross_score(TYPE_WEIGHTS['cross_brand'], spread, len(entries), len(up_brands) + len(down_brands)), 2)
        else:
            score = round(TYPE_WEIGHTS['cross_brand'] * spread * (1 + 0.15 * (len(entries) - 1)) * (1 + 0.1 * (len(up_brands) + len(down_brands) - 2)), 2)
        title = f'{labels}：{up_text} 上升，{down_text} 下降' if has_two_wave else f'{labels}：{up_text} 领先，{down_text} 偏低'
        note = ('同一题目在不同品牌间方向相反，优先找能解释差异的事件（例如同一政策对不同平台影响不同）。'
                if has_two_wave else '单期同业对比显示品牌间存在明显水平差异，可结合问卷原声与近期新闻排查竞争优劣势。')
        anomalies.append(Anomaly(
            anomaly_id='', type='cross_brand',
            title=title,
            brands=sorted(up_brands | down_brands), items=items, directions=directions,
            hypotheses=_hypotheses(directions), score=score, significant_count=significant_count,
            note=note,
        ))
    return anomalies


def detect_within_brand(records: list[KpiRecord], min_gap: float) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    by_brand: dict[str, list[KpiRecord]] = {}
    for record in records:
        if record.segment == SEGMENT_TOTAL and not record.is_nps and record.gap is not None:
            by_brand.setdefault(record.brand, []).append(record)
    for brand, items in by_brand.items():
        if gx_native is not None:
            ups, downs = gx_native.split_moves(items, min_gap, ordered_down=False)
        else:
            ups = sorted([item for item in items if item.gap >= min_gap], key=lambda item: -item.gap)
            downs = [item for item in items if item.gap <= -min_gap]
        if not ups or not downs:
            continue
        downs_by_dimension: dict[str, list[KpiRecord]] = {}
        for item in downs:
            downs_by_dimension.setdefault(item.dimension, []).append(item)
        for dimension, dimension_downs in downs_by_dimension.items():
            dimension_downs.sort(key=lambda item: item.gap)
            same_dimension_ups = [item for item in ups if item.dimension == dimension]
            other_ups = [item for item in ups if item.dimension != dimension]
            # 只保留两种情况：同一维度内有升有降；或同一维度至少两项一起下降
            if not same_dimension_ups and len(dimension_downs) < 2:
                continue
            paired_ups = same_dimension_ups[:3] if same_dimension_ups else other_ups[:2]
            up_labels = '、'.join(f'{item.label} {_fmt_gap(item.gap)}' for item in paired_ups)
            down_labels = '、'.join(f'{item.label} {_fmt_gap(item.gap)}' for item in dimension_downs[:4])
            directions = _ordered_unique(
                direction
                for item in [*dimension_downs, *paired_ups[:1]]
                for direction in question_directions(item.question_id, item.dimension)
            )
            all_items = [_item(item) for item in [*paired_ups, *dimension_downs]]
            magnitude = sum(abs(item.gap) for item in dimension_downs) + paired_ups[0].gap
            # 同一维度内有升有降（例如配送快了但包裹完好度降了）更有解释价值
            divergence_bonus = 1.3 if same_dimension_ups else 1.0
            if gx_native is not None:
                score = round(gx_native.within_score(TYPE_WEIGHTS['within_brand'], magnitude, bool(same_dimension_ups), len(dimension_downs)), 2)
            else:
                score = round(TYPE_WEIGHTS['within_brand'] * magnitude * divergence_bonus * (1 + 0.1 * (len(dimension_downs) - 1)), 2)
            anomalies.append(Anomaly(
                anomaly_id='', type='within_brand',
                title=f'{brand}：{up_labels} 上升，但{DIMENSION_ZH.get(dimension, dimension)}下降（{down_labels}）',
                brands=[brand], items=all_items, directions=directions, hypotheses=_hypotheses(directions),
                score=score, significant_count=sum(1 for item in all_items if item['significant']),
                note='同一品牌内指标方向相反，优先找能同时解释上升和下降的业务事件。',
            ))
    return anomalies


def detect_segment(records: list[KpiRecord], min_gap: float, min_segment_gap: float) -> list[Anomaly]:
    anomalies: list[Anomaly] = []
    index: dict[tuple[str, str, str], KpiRecord] = {
        (record.brand, record.segment, record.question_id): record
        for record in records
        if record.segment != SEGMENT_TOTAL and record.gap is not None
    }
    brands = _ordered_unique(record.brand for record in records if record.segment != SEGMENT_TOTAL)
    for brand in brands:
        initiate = index.get((brand, 'P3M Initiate', NPS_ID))
        not_initiate = index.get((brand, 'P3M Not Initiate', NPS_ID))
        if not initiate or not not_initiate:
            continue
        if initiate.gap * not_initiate.gap >= 0 or abs(initiate.gap - not_initiate.gap) < min_segment_gap:
            continue
        worse, better = (initiate, not_initiate) if initiate.gap < not_initiate.gap else (not_initiate, initiate)
        item_rows: list[KpiRecord] = []
        for (item_brand, segment, question_id), record in index.items():
            if item_brand != brand or segment != worse.segment or question_id == NPS_ID:
                continue
            other = index.get((brand, better.segment, question_id))
            if record.gap <= -2 * min_gap and (other is None or other.gap > record.gap):
                item_rows.append(record)
        item_rows.sort(key=lambda item: item.gap)
        items = [_item(initiate), _item(not_initiate), *[_item(item) for item in item_rows[:5]]]
        directions = _ordered_unique(
            ['after_sales', *[direction for item in item_rows[:3] for direction in question_directions(item.question_id, item.dimension)]]
        )
        if gx_native is not None:
            score = round(gx_native.segment_score(TYPE_WEIGHTS['segment'], abs(initiate.gap - not_initiate.gap), len(item_rows[:5])), 2)
        else:
            score = round(TYPE_WEIGHTS['segment'] * abs(initiate.gap - not_initiate.gap) / 2 * (1 + 0.1 * len(item_rows[:5])), 2)
        anomalies.append(Anomaly(
            anomaly_id='', type='segment',
            title=(
                f'{brand}：{SEGMENT_LABELS[initiate.segment]} NPS {_fmt_gap(initiate.gap)}，'
                f'{SEGMENT_LABELS[not_initiate.segment]} NPS {_fmt_gap(not_initiate.gap)}'
            ),
            brands=[brand], items=items, directions=directions, hypotheses=_hypotheses(directions),
            score=score, significant_count=sum(1 for item in items if item['significant']),
            note='两类人群方向相反，优先找售后政策、退款流程或客服运营变化，而不是单条物流负面新闻。',
        ))
    return anomalies


def detect_broad_shift(records: list[KpiRecord], min_gap: float, min_items: int = 3) -> list[Anomaly]:
    """同一品牌、同一人群里多项指标同向变化，常见于舆论事件或大型活动（例如广告活动前后测）。"""
    anomalies: list[Anomaly] = []
    groups: dict[tuple[str, str], list[KpiRecord]] = {}
    for record in records:
        if not record.is_nps and record.gap is not None:
            groups.setdefault((record.brand, record.segment), []).append(record)
    for (brand, segment), items in groups.items():
        if segment not in {SEGMENT_TOTAL, 'user', 'nonuser', '新客', '老客'}:
            continue
        if gx_native is not None:
            ups, downs = gx_native.split_moves(items, min_gap)
        for sign, word in ((-1, '下降'), (1, '上升')):
            if gx_native is not None:
                moved = ups if sign == 1 else downs
            else:
                moved = sorted([item for item in items if item.gap * sign >= min_gap], key=lambda item: item.gap * -sign)
            if len(moved) < min_items or len(moved) < 0.6 * len(items):
                continue
            significant = sum(1 for item in moved if item.significant)
            directions = _ordered_unique(
                ['reputation', *[direction for item in moved for direction in question_directions(item.question_id, item.dimension)]]
            )
            mean_gap = sum(abs(item.gap) for item in moved) / len(moved)
            labels = '、'.join(f'{item.label} {_fmt_gap(item.gap)}' for item in moved[:4])
            segment_text = '' if segment == SEGMENT_TOTAL else f'（{SEGMENT_LABELS.get(segment, segment)}）'
            if gx_native is not None:
                score = round(gx_native.broad_score(TYPE_WEIGHTS['broad_shift'], mean_gap, len(moved)), 2)
            else:
                score = round(TYPE_WEIGHTS['broad_shift'] * mean_gap * (1 + 0.1 * len(moved)), 2)
            anomalies.append(Anomaly(
                anomaly_id='', type='broad_shift',
                title=f'{brand}{segment_text}：{len(moved)}/{len(items)} 项指标同时{word}（{labels}）',
                brands=[brand], items=[_item(item) for item in moved], directions=directions,
                hypotheses=_hypotheses(directions), score=score, significant_count=significant,
                note='多项指标同向变化，优先找影响整体印象的事件（舆论、监管、品牌活动），并先排除样本结构变化。',
            ))
    return anomalies


def segment_pairs(segments: list[str]) -> list[tuple[str, str, str]]:
    present = set(segments)
    pairs: list[tuple[str, str, str]] = []
    for group_label, members in SEGMENT_GROUPS:
        if all(member in present for member in members):
            pairs.append((group_label, members[0], members[1]))
    ages = sorted(segment for segment in segments if re.match(AGE_SEGMENT_PATTERN, segment))
    for index in range(len(ages) - 1):
        pairs.append(('年龄', ages[index], ages[index + 1]))
    return pairs


def detect_segment_pairs(records: list[KpiRecord], min_gap: float, min_segment_gap: float) -> list[Anomaly]:
    """两个人群的同一指标变化幅度明显不同（例如用户降幅远大于非用户）。"""
    anomalies: list[Anomaly] = []
    index: dict[tuple[str, str, str], KpiRecord] = {(r.brand, r.segment, r.question_id): r for r in records if not r.is_nps and r.gap is not None}
    for brand in _ordered_unique(record.brand for record in records):
        segments = _ordered_unique(r.segment for r in records if r.brand == brand)
        for group_label, left, right in segment_pairs(segments):
            pairs = []
            for (item_brand, segment, question_id), record in index.items():
                if item_brand == brand and segment == left:
                    other = index.get((brand, right, question_id))
                    if other is not None:
                        pairs.append((record, other))
            if gx_native is not None:
                diverging, left_worse, mean_diff = gx_native.segment_differences(pairs, min_gap, min_segment_gap)
            else:
                diverging = [(a, b) for a, b in pairs
                             if abs(a.gap - b.gap) >= min_segment_gap and max(abs(a.gap), abs(b.gap)) >= min_gap]
                diverging.sort(key=lambda pair: -abs(pair[0].gap - pair[1].gap))
                left_worse = sum(1 for a, b in diverging if a.gap < b.gap)
                mean_diff = sum(abs(a.gap - b.gap) for a, b in diverging) / max(1, len(diverging))
            if len(diverging) < 2:
                continue
            worse, better = (left, right) if left_worse >= len(diverging) / 2 else (right, left)
            items = [_item(record) for pair in diverging[:5] for record in pair]
            directions = _ordered_unique(direction for a, _ in diverging[:3] for direction in question_directions(a.question_id, a.dimension))
            anomalies.append(Anomaly(
                anomaly_id='', type='segment',
                title=(
                    f'{brand}：{SEGMENT_LABELS.get(worse, worse)}的变化比{SEGMENT_LABELS.get(better, better)}更差'
                    f'（{group_label}，{len(diverging)} 项指标差距 ≥{min_segment_gap:g} 个百分点）'
                ),
                brands=[brand], items=items, directions=directions, hypotheses=_hypotheses(directions),
                score=round(TYPE_WEIGHTS['segment'] * mean_diff / 2 * (1 + 0.1 * len(diverging)), 2),
                significant_count=sum(1 for item in items if item['significant']),
                note='两类人群变化幅度不同，优先找只影响其中一类人群的事件（例如只触达现有用户的产品改动或活动）。',
            ))
    return anomalies


def detect_segment_nps(records: list[KpiRecord], min_segment_gap: float) -> list[Anomaly]:
    """分人群 NPS：同一品牌、同一人群组（性别、年龄、收入、地区）里，变化最好和最差的人群方向相反且差距大。"""
    anomalies: list[Anomaly] = []
    groups: dict[tuple[str, str], list[KpiRecord]] = {}
    for record in records:
        if record.is_nps and record.segment_group and record.gap is not None:
            groups.setdefault((record.brand, record.segment_group), []).append(record)
    for (brand, group_key), items in groups.items():
        if len(items) < 2:
            continue
        if gx_native is not None:
            extremes = gx_native.extremes(items, min_segment_gap)
            if not extremes:
                continue
            worse, better = extremes
            diff = better.gap - worse.gap
        else:
            worse = min(items, key=lambda item: item.gap)
            better = max(items, key=lambda item: item.gap)
            diff = better.gap - worse.gap
            if worse.gap >= 0 or better.gap <= 0 or diff < 2 * min_segment_gap:
                continue
        group_label, directions = SEGMENT_NPS_GROUPS[group_key]
        directions = list(directions)
        total = next((r for r in records if r.brand == brand and r.is_nps and r.segment == SEGMENT_TOTAL), None)
        item_records = [worse, better] + ([total] if total else [])
        significant = sum(1 for item in (worse, better) if item.significant)
        worse_name = worse.segment.split('：', 1)[-1]
        better_name = better.segment.split('：', 1)[-1]
        anomalies.append(Anomaly(
            anomaly_id='', type='segment',
            title=f'{brand}：{group_label}分人群 NPS 走势相反，{worse_name} {_fmt_gap(worse.gap)}，{better_name} {_fmt_gap(better.gap)}',
            brands=[brand], items=[_item(item) for item in item_records], directions=directions,
            hypotheses=_hypotheses(directions),
            # 分人群样本小，两边都不显著时降权，避免挤掉全体层面的现象
            score=round(TYPE_WEIGHTS['segment'] * diff / 2 * (1 if significant else 0.6), 2),
            significant_count=significant,
            note='同一品牌不同人群 NPS 方向相反，优先找只影响其中一类人群的事件（例如价格、关税对低收入人群影响更大）。分人群样本较小，先看是否显著。',
        ))
    return anomalies


def detect_anomalies(
    records: list[KpiRecord],
    *,
    min_gap: float = 1.0,
    min_segment_gap: float = 5.0,
    max_main: int = 15,
) -> list[Anomaly]:
    anomalies = [
        *detect_cross_brand(records, min_gap),
        *detect_within_brand(records, min_gap),
        *detect_segment(records, min_gap, min_segment_gap),
        *detect_segment_pairs(records, min_gap, min_segment_gap),
        *detect_segment_nps(records, min_segment_gap),
        *detect_broad_shift(records, min_gap),
    ]
    for anomaly in anomalies:
        anomaly.score = round(anomaly.score + 2.0 * anomaly.significant_count, 2)
    anomalies.sort(key=lambda anomaly: (-anomaly.score, anomaly.type, anomaly.title))
    for index, anomaly in enumerate(anomalies, start=1):
        anomaly.anomaly_id = f'A{index:02d}'
        anomaly.rank_group = 'main' if index <= max_main else 'other'
    return anomalies


def significance_warnings(records: list[KpiRecord]) -> list[str]:
    total_records = [record for record in records if record.segment == SEGMENT_TOTAL and not record.is_nps and record.gap is not None]
    if not total_records:
        return []
    significant_total = sum(1 for record in total_records if record.significant)
    threshold_values = [record.threshold for record in total_records if record.threshold]
    lo, hi = (f'{min(threshold_values):.1f}', f'{max(threshold_values):.1f}') if threshold_values else ('', '')
    typical = (f'约 {lo} 个百分点' if lo == hi else f'约 {lo}–{hi} 个百分点') if threshold_values else '较大'   # 只有一个值时不写「6.1–6.1」
    if significant_total == 0:
        return [
            f'按两个独立样本检验，全体人群的 {len(total_records)} 项指标变化都不显著（95% 显著需要差值{typical}）。'
            '报告中只能写“方向性变化”，不能写“显著上升或下降”。'
        ]
    if significant_total == len(total_records):
        return [f'全体人群 {len(total_records)} 项指标变化都达到 95% 显著（所需差值{typical}）。分人群样本较小时，分人群结论仍需谨慎。']
    return [f'全体人群 {len(total_records)} 项指标中有 {significant_total} 项达到 95% 显著（所需差值{typical}），其余只能写“方向性变化”。']


CONSISTENCY_NPS_GAP = 2.0      # NPS 变化到这个幅度才核对二级指标是否同向
CONSISTENCY_MEAN_SUPPORT = 0.5  # 二级指标平均同向变化不到这个幅度，算“缺少支撑”
SEGMENT_ASK_GAP = 10.0          # 分人群 NPS 波动超过这个幅度，客户通常会追问
SEGMENT_CHECK_GAP = 18.0        # 到这个幅度先核 base 和 QC 结果


def _brand_order(brands: Sequence[str]) -> list[str]:
    """客户品牌（TikTok 开头）排在前面，其余按原顺序。"""
    return sorted(brands, key=lambda brand: (0 if brand.lower().startswith('tiktok') else 1))


def consistency_warnings(records: list[KpiRecord]) -> list[str]:
    """全体人群的 NPS 和二级指标平均变化是否同向（QC 结果合理性审核的经验规则，只作解读提示）。"""
    findings = []
    for brand in _brand_order(_ordered_unique(r.brand for r in records)):
        total = [r for r in records if r.brand == brand and r.segment == SEGMENT_TOTAL and r.gap is not None]
        nps = next((r for r in total if r.is_nps), None)
        items = [r for r in total if not r.is_nps]
        if nps is None or len(items) < 5:
            continue
        mean = sum(r.gap for r in items) / len(items)
        ups = sum(1 for r in items if r.gap > 0)
        moved = f'二级指标平均 {_fmt_gap(round(mean, 1))}（{ups}/{len(items)} 项上升）'
        sign = 1 if nps.gap > 0 else -1
        if abs(nps.gap) >= CONSISTENCY_NPS_GAP and mean * sign < CONSISTENCY_MEAN_SUPPORT:
            findings.append(f'{brand} NPS {_fmt_gap(nps.gap)}，但{moved}，NPS 变化缺少体验指标支撑，先看人群构成和选样再找新闻')
        elif abs(mean) >= CONSISTENCY_NPS_GAP and nps.gap * (1 if mean > 0 else -1) < abs(mean) / 2:
            word = '改善' if mean > 0 else '下滑'
            findings.append(f'{brand} {moved}，NPS 只 {_fmt_gap(nps.gap)}，体验{word}没有同等反映到推荐意愿，不要把单项变化都写成 NPS 驱动')
    if not findings:
        return []
    return ['NPS 与二级指标方向核对：' + '；'.join(findings) + '。']


def segment_volatility_warnings(records: list[KpiRecord]) -> list[str]:
    """分人群 NPS 波动分级（项目经验：8–9 个点内客户一般不追问，超过 10 个点会问，18 个点以上需先核 base 和 QC）。"""
    parts = []
    for brand in _brand_order(_ordered_unique(r.brand for r in records)):
        rows = [r for r in records if r.brand == brand and r.is_nps and r.segment != SEGMENT_TOTAL
                and r.gap is not None and abs(r.gap) > SEGMENT_ASK_GAP]
        if not rows:
            continue
        rows.sort(key=lambda r: -abs(r.gap))
        shown = []
        for r in rows[:4]:
            label = SEGMENT_LABELS.get(r.segment, r.segment).replace('：', ' ')
            notes = [f'n={int(r.n_curr)}'] if r.n_curr else []
            if abs(r.gap) >= SEGMENT_CHECK_GAP:
                notes.append(f'≥{SEGMENT_CHECK_GAP:g}')
            shown.append(f'{label} {_fmt_gap(r.gap)}' + (f'（{"，".join(notes)}）' if notes else ''))
        more = f' 等 {len(rows)} 个' if len(rows) > 4 else ''
        parts.append(f'{brand} ' + '、'.join(shown) + more)
    if not parts:
        return []
    return [f'分人群 NPS 波动超过 {SEGMENT_ASK_GAP:g} 个点（客户通常会追问；{SEGMENT_CHECK_GAP:g} 个点以上先核 base 和 QC，小样本人群可放宽）：'
            + '；'.join(parts) + '。']


def records_from_kpi_rows(kpi_rows: Sequence[dict[str, Any]]) -> list[KpiRecord]:
    """从保存的 kpi_rows 字典列表重建 KpiRecord，供阈值调整时直接重算。"""
    records: list[KpiRecord] = []
    for row in kpi_rows or ():
        if not isinstance(row, dict):
            continue
        brand = clean_text(row.get('brand'))
        question_id = clean_text(row.get('question_id'))
        if not brand or not question_id:
            continue
        records.append(KpiRecord(
            brand=brand,
            question_id=question_id,
            label=clean_text(row.get('label')),
            dimension=clean_text(row.get('dimension')) or 'Other',
            segment=clean_text(row.get('segment')) or SEGMENT_TOTAL,
            prev=(float(row['prev']) if row.get('prev') is not None else None),
            curr=float(row.get('curr') or 0.0),
            gap=(float(row['gap']) if row.get('gap') is not None else None),
            n_prev=row.get('n_prev'),
            n_curr=row.get('n_curr'),
            z=row.get('z'),
            significant=bool(row.get('significant')),
            threshold=row.get('threshold'),
            segment_group=clean_text(row.get('segment_group')),
            prev_period=clean_text(row.get('prev_period')),
            curr_period=clean_text(row.get('curr_period')),
            baseline_period=clean_text(row.get('baseline_period')),
            baseline=row.get('baseline'),
            cs_feedback=str(row.get('cs_feedback') or ''),
            locations=row.get('locations') or {},
        ))
    return records


def _value_out_of_range(record: KpiRecord, value: Any) -> bool:
    """NPS 在 −100 到 100 之间，其余指标是百分比（显著性按比例算），在 0 到 100 之间。"""
    if value is None:
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    if math.isnan(number):
        return False
    return abs(number) > 100 if record.is_nps else (number < 0 or number > 100)


def analyze_kpi_file(
    path: str | Path,
    *,
    prev_path: str | Path | None = None,
    brand: str = '',
    survey_path: str | Path | None = None,
    min_gap: float = 1.0,
    min_segment_gap: float = 5.0,
    max_main: int = 15,
    sheet_name: str = '',
    long_baseline: str = '',
    country_code: str = '',
) -> AnomalyResult:
    """path 为后一期（或含两期的表）；给了 prev_path 时前后两期各读一份文件。sheet_name 可指定主表。

    long_baseline 指定长线看的对比期，留空时用去年同期（表里没有时用最接近一年前的一期）。
    """
    long_term: dict[str, Any] = {}
    long_baseline = clean_text(long_baseline)
    if prev_path:
        records, sources, warnings = read_wave_pair(prev_path, path, brand=brand, survey_map=load_survey_dimensions(survey_path), sheet_name=sheet_name)
    else:
        records, sources, warnings = read_kpi_file(path, survey_path=survey_path, sheet_name=sheet_name, brand=brand,
                                                   long_baseline=long_baseline, long_info=long_term, country_code=country_code)
    if not records:
        raise ValueError('两期数据里没有可以对比的指标')
    bad_nps = [r for r in records if r.is_nps and any(_value_out_of_range(r, v) for v in (r.prev, r.curr))]
    if bad_nps:
        # NPS 只能在 -100 到 100 之间：超出多半是读错了列（样本量、计数），不能带进归因稿
        shown = '；'.join(
            f'{r.brand}{"（" + r.segment + "）" if r.segment and r.segment != SEGMENT_TOTAL else ""} '
            f'{_fmt_nps(r.prev)} → {_fmt_nps(r.curr)}'
            for r in bad_nps[:5]
        )
        more = f' 等 {len(bad_nps)} 处' if len(bad_nps) > 5 else ''
        raise ValueError(f'NPS 应在 -100 到 100 之间，表里有超出范围的值：{shown}{more}。请核对原表是否把样本量或计数当成了 NPS。')
    # 百分比题只能在 0–100 之间（显著性也按比例算）：超过 100 多半是把样本量、均值或计数读成了指标，负数多半是读到了差值列。
    # 这些行在算变化和显著性之前就排除，不进推荐和归因稿，醒目提示平台、题号和原值
    bad_rows = [r for r in records if not r.is_nps and any(_value_out_of_range(r, v) for v in (r.prev, r.curr))]
    if bad_rows:
        bad_ids = {id(r) for r in bad_rows}
        records = [r for r in records if id(r) not in bad_ids]
        if not records:
            raise ValueError('两期数据里没有可以对比的指标')
        names = _ordered_unique(f'{r.brand} {r.question_id}（{_fmt_nps(r.prev)} → {_fmt_nps(r.curr)}）' for r in bad_rows)
        more = f' 等 {len(names)} 项' if len(names) > 5 else ''
        warnings = [*warnings, f'数值不在 0–100 之间，已排除、不参与推荐：{"、".join(names[:5])}{more}。多半读到了样本量、计数或差值列，请核对原表。']
    # 长线对比期那一列越界：只去掉这几项的长线看，本期比较照常
    bad_base = [r for r in records if _value_out_of_range(r, r.baseline)]
    if bad_base:
        names = _ordered_unique(f'{r.brand} {r.question_id}（{r.baseline_period or "对比期"} {_fmt_nps(r.baseline)}）' for r in bad_base)
        for r in bad_base:
            r.baseline = None
            r.baseline_period = ''
        more = f' 等 {len(names)} 项' if len(names) > 5 else ''
        warnings = [*warnings, f'长线对比期的数值越界，这几项不做长线看：{"、".join(names[:5])}{more}。请核对原表。']
    anomalies = detect_anomalies(records, min_gap=min_gap, min_segment_gap=min_segment_gap, max_main=max_main)
    brands = _ordered_unique(record.brand for record in records)
    warnings = [*warnings, *significance_warnings(records), *consistency_warnings(records), *segment_volatility_warnings(records)]
    warnings.append('如果后一期是 QC 选样后的数值，建议先用 Natural Fall（选样前数据）确认各现象方向一致，再用新闻解释。')
    return AnomalyResult(
        records=records,
        anomalies=anomalies,
        brands=brands,
        sources=sources,
        warnings=warnings,
        settings={'min_gap': min_gap, 'min_segment_gap': min_segment_gap, 'max_main': max_main,
                  **({'long_baseline': long_baseline} if long_baseline else {})},
        long_term=long_term,
    )


# ---------- 搜索词 ----------

def _or_block(terms: list[str]) -> str:
    return '(' + ' OR '.join(terms) + ')'


def country_languages(country_code: str | None) -> list[str]:
    return list(COUNTRY_LANGUAGES.get(clean_text(country_code).lower(), DEFAULT_LANGUAGES))


def direction_terms(direction: str, language: str, country_code: str | None) -> list[str]:
    terms = list(DIRECTIONS[direction]['terms'].get(language) or [])
    languages = country_languages(country_code)
    if languages and language == languages[0]:
        for term in COUNTRY_LOCAL_TERMS.get(clean_text(country_code).lower(), {}).get(direction, []):
            if term not in terms:
                terms.append(term)
    return terms


# “为什么涨 / 为什么跌”的检索词：和方向主题词组合成 (主题) (变化) 的检索块。
# up 是平台的新动作和改善，down 是投诉、故障、处罚这类问题。多个词的短语要带引号。
CHANGE_TERMS = {
    'en': (['launches', 'expands', 'new', 'improves', 'upgrade', 'faster'], ['complaints', 'problems', 'delays', 'failures', 'criticism', 'fine']),
    'es': (['lanza', 'amplía', 'nuevo', 'mejora', 'inaugura', '"más rápido"'], ['quejas', 'problemas', 'retrasos', 'fallas', 'críticas', 'multa']),
    'pt': (['lança', 'amplia', 'novo', 'melhora', 'inaugura', '"mais rápido"'], ['reclamações', 'problemas', 'atrasos', 'falhas', 'críticas', 'multa']),
    'ja': (['開始', '拡大', '新サービス', '改善', '強化', '短縮'], ['苦情', 'トラブル', '遅延', '不具合', '批判', '行政処分']),
    'zh': (['推出', '上线', '扩大', '升级', '改善', '提速'], ['投诉', '问题', '延迟', '故障', '批评', '处罚']),
    'fr': (['lance', 'étend', 'nouveau', 'améliore', 'inaugure', '"plus rapide"'], ['plaintes', 'problèmes', 'retards', 'pannes', 'critiques', 'amende']),
    'de': (['startet', 'erweitert', 'neu', 'verbessert', 'eröffnet', 'schneller'], ['Beschwerden', 'Probleme', 'Verzögerungen', 'Störungen', 'Kritik', 'Bußgeld']),
    'it': (['lancia', 'amplia', 'nuovo', 'migliora', 'inaugura', '"più veloce"'], ['reclami', 'problemi', 'ritardi', 'disservizi', 'critiche', 'multa']),
    'ko': (['출시', '확대', '신규', '개선', '강화', '단축'], ['불만', '문제', '지연', '오류', '비판', '과징금']),
    'id': (['meluncurkan', 'memperluas', 'baru', 'meningkatkan', '"lebih cepat"'], ['keluhan', 'masalah', 'keterlambatan', 'gangguan', 'kritik', 'denda']),
    'ms': (['melancarkan', 'memperluas', 'baharu', '"menambah baik"', '"lebih pantas"'], ['aduan', 'masalah', 'kelewatan', 'gangguan', 'kritikan', 'denda']),
    'nl': (['lanceert', '"breidt uit"', 'nieuw', 'verbetert', 'sneller'], ['klachten', 'problemen', 'vertragingen', 'storingen', 'kritiek', 'boete']),
    'pl': (['uruchamia', 'rozszerza', 'nowy', 'ulepsza', 'szybciej'], ['skargi', 'problemy', 'opóźnienia', 'awarie', 'krytyka', 'kara']),
    'th': (['เปิดตัว', 'ขยาย', 'ใหม่', 'ปรับปรุง', 'เร็วขึ้น'], ['ร้องเรียน', 'ปัญหา', 'ล่าช้า', 'ขัดข้อง', 'วิจารณ์', 'ค่าปรับ']),
    'tr': (['başlattı', 'genişletiyor', 'yeni', 'iyileştirme', '"daha hızlı"'], ['şikayet', 'sorun', 'gecikme', 'arıza', 'eleştiri', 'ceza']),
    'vi': (['"ra mắt"', '"mở rộng"', 'mới', '"cải thiện"', '"nhanh hơn"'], ['"khiếu nại"', '"sự cố"', '"chậm trễ"', 'lỗi', '"chỉ trích"', 'phạt']),
}
CHANGE_LABELS = {'up': '上升', 'down': '下降'}
# 负面主题词（投诉、假货、诈骗、延迟、故障……）的词干，各语言混在一起按子串判断
_NEGATIVE_TOPIC_STEMS = (
    'complain', 'counterfeit', 'fake', 'fraud', 'scam', 'delay', 'problem', 'dangerous',
    'queja', 'falso', 'falsos', 'pirat', 'fraude', 'estafa', 'retras', 'reclama', 'falsific', 'golpe', 'atraso',
    'contrefa', 'dangereux', 'arnaque', 'retard', 'plainte',
    'fälsch', 'betrug', 'beschwer', 'verzöger', 'gefälscht',
    'contraff', 'truffa', 'ritard', 'reclam',
    '偽', '模倣', '遅延', '苦情', '詐欺', 'トラブル', '炎上',
    '投诉', '假货', '延迟', '欺诈', '诈骗', '故障',
    '불만', '가품', '사기', '지연',
    'palsu', 'penipuan', 'keluhan', 'aduan', 'tiruan',
    'oplicht', 'klacht', 'namaak', 'oszust', 'podróbk', 'skarg',
    'ปลอม', 'โกง', 'ร้องเรียน', 'sahte', 'dolandır', 'şikayet', 'giả', 'lừa', 'khiếu nại',
)


def _is_negative_topic_term(term: str) -> bool:
    lowered = term.strip('"').lower()
    return any(stem in lowered for stem in _NEGATIVE_TOPIC_STEMS)


OFFICIAL_POLICY_TERMS: dict[str, list[str]] = {
    'es': ['"Centro de Vendedores"', '"política para vendedores"', '"nuevas reglas"', '"nueva política"', '"términos y condiciones"', 'comunicado'],
    'pt': ['"Central do Vendedor"', '"política de vendedores"', '"novas regras"', '"nova política"', '"termos de uso"', 'comunicado'],
    'en': ['"seller center"', '"seller policy"', '"policy update"', '"new rules"', '"terms of service"', 'announces'],
    'fr': ['"centre vendeurs"', '"politique vendeurs"', '"nouvelles règles"', '"nouvelle politique"', 'communiqué'],
    'it': ['"centro venditori"', '"politica venditori"', '"nuove regole"', 'comunicato'],
    'de': ['Verkäuferrichtlinien', '"neue Regeln"', 'Richtlinienänderung', 'Pressemitteilung'],
    'nl': ['verkopersbeleid', '"nieuwe regels"', 'persbericht'],
    'pl': ['"nowe zasady"', '"regulamin sprzedawców"', 'komunikat'],
    'ja': ['規約改定', '出店者向け', 'ポリシー変更', 'お知らせ'],
    'ko': ['판매자센터', '"정책 변경"', '공지'],
    'th': ['ศูนย์ผู้ขาย', 'นโยบายใหม่', 'ประกาศ'],
    'id': ['"Seller Center"', '"kebijakan baru"', 'pengumuman'],
    'ms': ['"Seller Centre"', '"polisi baharu"', 'pengumuman'],
    'vi': ['"Kênh Người Bán"', '"chính sách mới"', '"thông báo"'],
    'tr': ['"satıcı merkezi"', '"yeni kurallar"', 'duyuru'],
}


def build_search_keyword_plan(
    anomalies: list[Anomaly | dict[str, Any]],
    *,
    country_code: str | None = 'mx',
    include_other: bool = False,
    tracked_brands=(),
) -> dict[str, Any]:
    """按现象用到的方向生成关键词块（当地语言 + 英语）。关键词块会和抓取任务里选中的每个平台、国家词组合成检索式。"""
    usage: dict[str, list[str]] = {}
    brands: list[str] = []
    targets = []
    for anomaly in anomalies:
        data = anomaly.to_dict() if isinstance(anomaly, Anomaly) else anomaly
        if data.get('rank_group') == 'other' and not include_other:
            continue
        targets.append(data)
        for direction in data.get('directions') or []:
            usage.setdefault(direction, [])
            if data['anomaly_id'] not in usage[direction]:
                usage[direction].append(data['anomaly_id'])
        brands.extend(data.get('brands') or [])
    blocks: list[dict[str, Any]] = []
    for direction in DIRECTIONS:
        if direction not in usage:
            continue
        spec = DIRECTIONS[direction]
        for language in country_languages(country_code):
            terms = direction_terms(direction, language, country_code)
            if not terms:
                continue
            blocks.append({
                'label': f'anomaly_{direction}_{language}',
                'direction': direction,
                'direction_label': spec['label'],
                'language': language,
                'block': _or_block(terms),
                'anomaly_ids': usage[direction],
            })
    # 平台归因的指标组有明确的升降：再按“主题 + 变化”各出一块，专门找能解释涨或跌的新闻
    # （例如售后下降 → 退货退款 + 投诉/延迟/处罚；物流上升 → 配送 + 新仓/扩张/提速）。
    signed: dict[tuple[str, str], list[str]] = {}
    for data in targets:
        gaps = [item.get('gap') or 0 for item in data.get('items') or []]
        if data.get('type') != '平台归因' or not gaps:
            continue
        sign = 'up' if all(gap > 0 for gap in gaps) else 'down' if all(gap < 0 for gap in gaps) else ''
        if not sign:
            continue
        for direction in data.get('directions') or []:
            ids = signed.setdefault((direction, sign), [])
            if data['anomaly_id'] not in ids:
                ids.append(data['anomaly_id'])
    local_languages = country_languages(country_code)
    local = local_languages[0] if local_languages else 'en'
    for direction in DIRECTIONS:
        for sign_index, sign in enumerate(('up', 'down')):
            # 政策和舆论是外部环境，不适合配“推出/投诉”这类词，仍只用上面的主题块
            if (direction, sign) not in signed or direction in {'policy', 'reputation'}:
                continue
            language = local if local in CHANGE_TERMS and direction_terms(direction, local, country_code) else 'en'
            change = CHANGE_TERMS[language][sign_index]
            change_keys = {term.strip('"').lower() for term in change}
            topic = [
                term for term in direction_terms(direction, language, country_code)
                # 主题词和变化词重复的去掉；“上升原因”块不放投诉、假货、延迟这类负面主题词
                if term.strip('"').lower() not in change_keys and not (sign == 'up' and _is_negative_topic_term(term))
            ][:5]
            if not topic:
                continue
            blocks.append({
                'label': f'anomaly_{direction}_{sign}_{language}',
                'direction': direction,
                'direction_label': f"{DIRECTIONS[direction]['label']}（{CHANGE_LABELS[sign]}原因）",
                'language': language,
                'block': f'{_or_block(topic)} {_or_block(change)}',
                'anomaly_ids': signed[direction, sign],
            })
    # 平台官方规则和公告：交付稿的归因多引用平台自己发布的规则（店铺表现评分、卖家执法政策、运费补贴计划），
    # 新闻词块找不到这类来源，单独出一块“卖家中心 / 新规则 / 公告”词，配归因组的平台检索
    attribution_ids = [data['anomaly_id'] for data in targets if data.get('type') == '平台归因']
    if attribution_ids:
        for language in country_languages(country_code):
            terms = OFFICIAL_POLICY_TERMS.get(language)
            if terms:
                blocks.append({
                    'label': f'anomaly_official_policy_{language}',
                    'direction': 'policy',
                    'direction_label': '平台官方规则与公告',
                    'language': language,
                    'block': _or_block(terms),
                    'anomaly_ids': attribution_ids,
                })
    # 每块记下要配哪些平台检索：只配指标真正变动的平台（如“TikTok Shop 内容下降原因”只搜 TikTok Shop）
    import hypothesis_search
    import news_recall
    for lang in country_languages(country_code):
        official = OFFICIAL_POLICY_TERMS.get(lang)
        if not official:
            continue
        topics = {}
        for target in targets:
            if target.get('type') != '平台归因':
                continue
            for item in target.get('items') or []:
                lookup = {'en':'gb','fr':'france','es':'mx'}.get(lang)
                phrases = news_recall.search_terms({'items':[item]},lookup) if lookup else []
                directions = target.get('directions') or []
                direction = item.get('direction') or (directions[0] if len(directions)==1 else '')
                if not phrases and direction in DIRECTIONS:
                    phrases = [x.strip('"') for x in direction_terms(direction,lang,country_code)[:1]]
                for phrase in phrases:
                    ids, questions = topics.setdefault(phrase,([],[]))
                    ids.append(target['anomaly_id'])
                    if item.get('question_id'):
                        questions.append(item['question_id'])
        for number,(phrase,(ids,questions)) in enumerate(sorted(topics.items()),1):
            blocks.append(dict(label=f'anomaly_policy_topic_{number}_{lang}',direction='policy',
                direction_label='指标专项政策',language=lang,block=f'"{phrase}" AND {_or_block(official[:4])}',
                anomaly_ids=_ordered_unique(ids),question_ids=_ordered_unique(questions)))
    blocks.extend(hypothesis_search.brand_blocks(targets,country_languages(country_code)))
    brands_by_id = {data['anomaly_id']: list(data.get('brands') or []) for data in targets}
    for block in blocks:
        block['brands'] = _ordered_unique([b for i in block['anomaly_ids'] for b in brands_by_id.get(i, [])])
    # 外部事件和竞品块按主题检索，不配平台名
    blocks.extend({**block, 'brands': []} for block in research_context.query_blocks(targets, tracked_brands or brands, country_languages(country_code)))
    keyword_text = '\n'.join(f"{block['label']}: {block['block']}" for block in blocks)
    return {
        'blocks': blocks,
        'keyword_text': keyword_text,
        'platforms': _ordered_unique(brands),
    }
