"""指标假设扩展、BM25 + 字符/词 N-gram 段落检索与证据状态提示。
使用本地多语言 E5 神经向量补充字面检索；模型不可用时退回 BM25。
检索分数不代表新闻真实性或因果关系。
本地回退结果保留为待复核；未知日期、地域与方向不自动补为已知。
"""
from __future__ import annotations

try:
    import gx_native
except ModuleNotFoundError as exc:
    if exc.name != 'gx_native':
        raise
    gx_native = None


from collections import Counter
import math
import re
import news_recall
from typing import Any

from rank_bm25 import BM25Okapi

import kpi_anomaly
import local_nli
import logistics_context
import semantic_retrieval
import retrieval_fusion
import os
import research_context


# 1. 维度 × 涨跌方向的因果假设库与多语种检索词扩展
HYPOTHESIS_PLAYBOOK: dict[str, dict[str, dict[str, Any]]] = {
    'logistics': {
        'down': {
            'hypotheses': [
                '台风、暴雪、暴雨、洪水或道路封闭等极端天气导致干线中断或区域停派',
                '承运商罢工、分拣中心爆仓、运力短缺或末端派送延误',
                '免运费门槛上调、偏远地区停送或改用低成本慢速物流渠道',
                '包裹丢失、放门口被盗（置き配）或末端投递服务投诉增加',
            ],
            'terms': [
                'typhoon', 'storm', 'heavy snow', 'flood', 'strike', 'delay', 'suspension', 'backlog', 'outage', 'lost package',
                '台风', '暴雪', '大雪', '暴雨', '洪水', '停派', '延误', '罢工', '爆仓', '慢', '丢件', '封路',
                '台風', '大雪', '大雨', '運休', '遅延', '荷受け停止', '置き配', 'ストライキ', '遅配',
                'huelga', 'retrasos', 'tormenta', 'bloqueo', 'inundación', 'demora', 'incumplimiento',
                'greve', 'atraso', 'tempestade', 'enchente', 'bloqueio', 'extravio',
                'grève', 'retard', 'intempéries', 'colis perdu', 'Streik', 'Verzögerung', 'Unwetter',
                'ritardo', 'sciopero', 'vertraging', 'staking', 'opóźnienie', 'strajk', 'gecikme', 'grev',
                '배송 지연', '택배 파업', '폭우', 'keterlambatan', 'banjir', 'ล่าช้า', 'น้ำท่วม', 'chậm trễ', 'kelewatan',
            ],
            'chain_requirement': '需核对：极端天气/停派区域是否覆盖调研样本，以及是否涉及该平台主要承运商',
        },
        'up': {
            'hypotheses': [
                '新建本地履约仓/分拨中心投产，扩大Full仓配一体、次日达或极速达（如Turbo）覆盖',
                '建设自有物流能力（如自有车队/本地物流公司）并扩充本土第三方物流合作网络',
                '上线更清晰的包裹实时轨迹追踪、准时达保障或延误补偿机制',
            ],
            'terms': [
                'fulfillment center', 'warehouse', 'next-day', 'same-day', 'turbo', 'logistics network', 'fast delivery', 'tracking',
                '物流中心', '本地仓', '分拨中心', '次日达', '当日达', '小时达', '自有物流', '履约', '扩建', '提速',
                '配送センター', 'フルフィルメント', '翌日配送', '即日配送', '物流拠点', '出荷自動化',
                'almacén', 'centro logístico', 'entrega rápida', 'mismo día', 'día siguiente', 'red logística',
                'centro de distribuição', 'galpão', 'entrega rápida', 'logística própria', 'frete rápido', 'Full',
                'centro de distribución', 'cedis', 'logística', 'envíos sin costo', 'envíos gratis',
                'entrepôt', 'livraison rapide', 'livraison gratuite', 'centre de distribution',
                'Logistikzentrum', 'schnelle Lieferung', 'Verteilzentrum',
                'ส่งด่วน', 'จัดส่งเร็ว', 'คลังสินค้า', 'ส่งไว', 'โลจิสติกส์',
                'pengiriman cepat', 'gudang', 'ekspedisi', 'kirim cepat', 'pusat logistik',
                'consegna veloce', 'magazzino', 'snelle bezorging', 'distributiecentrum', 'szybka dostawa', 'paczkomat',
                'hızlı teslimat', 'kargo merkezi', '새벽배송', '당일배송', '물류센터', 'giao nhanh', 'kho hàng', 'penghantaran pantas',
            ],
            'chain_requirement': '需核对：新仓或极速达服务上线时间是否在访问期前或访问期内，及覆盖城市范围',
        },
    },
    'after_sales': {
        'down': {
            'hypotheses': [
                'AI智能客服循环应答、无法解决实际问题且难以转接人工客服',
                '退货退款审核收紧、拒退率上升，或非即时支付渠道退款审批与到账周期拉长',
                '客服团队裁员/罢工、大促后售后工单积压，或取消免费上门退货权益',
            ],
            'terms': [
                'refund delay', 'customer service', 'chatbot', 'AI loop', 'return policy', 'rejected return', 'strike', 'complaint',
                '退款慢', '客服', '机器人', '人工客服', '拒退', '退货难', '罢工', '积压', '投诉', '售后',
                '返金', 'サポート', 'チャットボット', '返品拒否', '問い合わせ', '対応遅れ',
                'reembolso', 'atención al cliente', 'quejas', 'devolución', 'rechazo', 'demora', 'bot',
                'reembolso', 'estorno', 'atendimento', 'devolução', 'reclamações', 'Procon', 'Reclame Aqui', 'chat boot', 'looping',
                'remboursement', 'service client', 'retour refusé', 'Rückerstattung', 'Kundenservice', 'Retoure',
                'rimborso', 'reso', 'terugbetaling', 'retourneren', 'zwrot', 'reklamacja', 'iade', 'müşteri hizmetleri',
                '환불', '반품', '고객센터', 'trả hàng', 'hoàn tiền', 'bayaran balik', 'khidmat pelanggan',
            ],
            'chain_requirement': '需核对：售后下滑集中在“已发起售后人群”还是全体样本，区分申请被拒与到账变慢',
        },
        'up': {
            'hypotheses': [
                '细化商家服务指标与考核，约束低表现卖家，推动客户响应及退换货处理提速',
                '扩大线下免费退货/取货站点网络，简化退货发起与审批流程',
                '升级极速退款、先退后审或本地即时支付（如Pix）快速退款体验',
            ],
            'terms': [
                'free return', 'instant refund', 'return drop-off', 'seller SLA', 'service policy', 'buyer protection',
                '免费退货', '极速退款', '退货站点', '服务考核', '退换货', '售后政策', '消费者保障',
                '返品無料', '返金保証', 'カスタマーサポート強化',
                'devolución gratis', 'reembolso rápido', 'protección al comprador', 'política de devoluciones',
                'devolução grátis', 'reembolso rápido', 'ponto de coleta', 'logística reversa', 'política de vendas',
                'retour gratuit', 'remboursement rapide', 'kostenlose Rücksendung', 'Käuferschutz',
            ],
            'chain_requirement': '需核对：售后政策优化或退货网点扩容是否已在目标市场正式生效',
        },
    },
    'price_promo': {
        'down': {
            'hypotheses': [
                '小额跨境包裹免税政策收紧、进口关税或州税（如ICMS/IVA）上调传导至到手价',
                '免运费门槛上调、平台运费补贴退坡或优惠券发放数量减少',
                '大促前后频繁调价、加收买家服务费/操作费引发价格不稳定感知',
            ],
            'terms': [
                'tariff', 'import tax', 'de minimis', 'handling fee', 'shipping fee', 'minimum order', 'price hike',
                '关税', '进口税', '免税额', '手续费', '运费门槛', '涨价', '补贴退坡', '价格波动',
                '関税', '値上げ', '送料無料ライン', '手数料', '実質値上げ',
                'aranceles', 'impuesto', 'aduanas', 'envío gratis', 'subida de precios', 'cargo',
                'imposto', 'taxa de importação', 'Remessa Conforme', 'ICMS', 'frete mínimo', 'aumento de preço',
                'droits de douane', 'frais de port', 'hausse des prix', 'Zoll', 'Versandkosten', 'Preiserhöhung',
                'dazi', 'spedizione', 'invoerrechten', 'verzendkosten', 'cło', 'dostawa', 'gümrük', 'kargo ücreti',
                '관세', '가격 인상', '배송비', 'thuế nhập khẩu', 'phí vận chuyển', 'cukai import', 'kos penghantaran',
            ],
            'chain_requirement': '需核对：税费或运费门槛调整是由买家承担还是平台补贴吸收，是否已体现在结账页',
        },
        'up': {
            'hypotheses': [
                '推出运费补贴计划，发放多档满减运费优惠及低门槛官方免运费券',
                '大促节点（如6.6/8.8/双11/黑五/Hot Sale/Buen Fin）加大优惠券与免邮投入',
                '扩大卖家侧运费共担或本地仓直发比例，降低消费者购物及配送成本',
            ],
            'terms': [
                'shipping subsidy', 'free shipping voucher', 'coupon', 'discount', 'mega sale', 'price competitiveness',
                '运费补贴', '免运费券', '优惠券', '满减', '大促', '低价', '免费配送', '折扣',
                '送料無料', 'クーポン', 'ポイント還元', '大型セール', '値下げ',
                'subsidio de envío', 'cupón', 'envío gratis', 'descuento', 'Hot Sale', 'Buen Fin', 'ofertas',
                'subsídio de frete', 'cupom de frete grátis', 'desconto', 'promoção', 'frete grátis',
                'livraison gratuite', 'coupon', 'promotion', 'kostenloser Versand', 'Gutschein', 'Rabatt',
                'envíos sin costo', 'envío sin costo', 'promoción', 'cupón',
                'ส่งฟรี', 'ค่าส่ง', 'ส่วนลด', 'โปรโมชั่น', 'คูปอง',
                'gratis ongkir', 'ongkir', 'promo', 'diskon', 'kupon',
            ],
            'chain_requirement': '需核对：免运费券或大促补贴适用人群、最低消费门槛及活动持续周期',
        },
    },
    'policy': {
        'down': {
            'hypotheses': [
                '跨境小额免税额取消或进口税率上调，导致跨境商品报关变慢及价格上升',
                '消费者保护或市场监管机构发起合规调查、行政问询或下架处罚',
            ],
            'terms': [
                'tariff', 'customs', 'de minimis', 'regulation', 'investigation', 'fine', 'ban',
                '关税', '海关', '免税', '监管', '调查', '罚款', '下架', '合规',
                '関税', '規制', '消費者庁', '行政処分', '課徴金',
                'aranceles', 'SAT', 'Profeco', 'aduanas', 'multa', 'regulación',
                'Receita Federal', 'Remessa Conforme', 'Procon', 'Senacon', 'Anvisa', 'multa',
            ],
            'chain_requirement': '需核对：法规或关税政策的实际生效日期是否在访问期结束之前',
        },
        'up': {
            'hypotheses': [
                '通过合规认证（如Remessa Conforme等绿色清关通道）提升清关确定性与税费透明度',
                '配合监管升级消费者权益保护、明码标价与数据安全合规措施',
            ],
            'terms': [
                'compliance', 'customs clearance', 'consumer protection', 'certified',
                '合规', '清关', '消费者保护', '认证', '透明',
                'Remessa Conforme', 'certificación', 'protección al consumidor',
            ],
            'chain_requirement': '需核对：合规认证或清关优化对消费者实际感知的具体改善环节',
        },
    },
    'merchandise': {
        'down': {
            'hypotheses': [
                '第三方商家售出疑似假冒、侵权、翻新灌装或货不对板商品，被监管机构通报或抽检下架',
                '低价白牌商品质量参差不齐、尺码材质与图文描述不符引发差评',
            ],
            'terms': [
                'counterfeit', 'fake', 'recall', 'substandard', 'seizure', 'misleading description', 'pirated',
                '假货', '假冒', '山寨', '货不对板', '货描', '质量问题', '下架', '召回', '抽检', '查扣', '侵权', '有害物质', '危险品', '危险物品', '甲醛', '税关', '海关',
                '偽物', '模造品', '粗悪品', 'リコール', '景品表示法', '有害物質', '危険物品', '税関',
                'falsificación', 'pirata', 'calidad', 'retiro', 'Profeco', 'engañoso',
                'falsificado', 'pirata', 'apreensão', 'Anvisa', 'Procon', 'qualidade', 'adulterado',
                'contrefaçon', 'rappel', 'DGCCRF', 'Fälschung', 'Rückruf',
                'contraffazione', 'namaak', 'podróbki', 'sahte', '가품', '유해물질', 'hàng giả', 'barang tiruan', 'ของปลอม', 'barang palsu',
            ],
            'chain_requirement': '需核对：质量或假货事件是监管公开通报还是个别品类投诉，是否影响平台整体信任',
        },
        'up': {
            'hypotheses': [
                '向经营规模及服务质量达标的卖家授予优质店铺认证（Verified/Mall），按月评估更新并清退违规商家',
                '持续扩容官方品牌矩阵（如举办Super Brand Day、引入知名品牌旗舰店），丰富潮流新品与正品供给',
                '将低星评级纳入商家表现考核，完善星级、销量及买家实拍评价展示',
            ],
            'terms': [
                'verified store', 'official brand', 'Super Brand Day', 'seller governance', 'review rating', 'authentic',
                '优质店铺认证', '官方品牌', '超级品牌日', '违规治理', '清退', '低星评级', '实拍评价', '正品', '品类丰富',
                '公式ショップ', 'ブランド出店', '審査強化', '口コミ', '正規品',
                'tienda oficial', 'marcas oficiales', 'verificación', 'reseñas', 'catálogo',
                'loja oficial', 'Super Brand Day', 'certificação', 'avaliação', 'marcas', 'variedade',
            ],
            'chain_requirement': '需核对：品牌入驻或商家认证治理措施的覆盖范围及消费者端标识展示',
        },
    },
    'trust_safety': {
        'down': {
            'hypotheses': [
                '平台或第三方卖家涉及假冒违规、青少年/内容安全争议、数据隐私顾虑或支付诈骗投诉',
                '商家资质审核与违规处罚滞后，削弱消费者对平台交易安全的信任',
            ],
            'terms': [
                'scam', 'fraud', 'privacy', 'security', 'counterfeit', 'investigation', 'lawsuit', 'trust',
                '诈骗', '隐私', '安全', '假货', '违规', '调查', '诉讼', '信任',
                '詐欺', '個人情報', '安全性', '炎上', '不正利用',
                'fraude', 'estafa', 'privacidad', 'seguridad', 'desconfianza',
                'fraude', 'golpe', 'privacidade', 'segurança', 'desconfiança',
            ],
            'chain_requirement': '需核对：安全或信任事件是否发生在目标市场且在调研期被广泛报道',
        },
        'up': {
            'hypotheses': [
                '升级账户与支付风控（如资金保护模式、隐私面单、交易担保与独立数字钱包账户），强化交易安全感',
                '通过店铺认证、低星评级考核及分级清退机制提高商家合规门槛，提升商家可信度与评价参考价值',
            ],
            'terms': [
                'payment security', 'buyer protection', 'verified seller', 'encrypted', 'digital wallet', 'privacy label',
                '支付安全', '交易担保', '店铺认证', '合规门槛', '清退', '风控', '面单隐私', '数字账户',
                'セキュリティ強化', '本人確認', '不正対策', '補償制度',
                'seguridad de pago', 'protección', 'verificación', 'billetera digital',
                'Modo Blindado', 'Maree', 'ShopeePay', 'Mercado Pago', 'segurança', 'proteção', 'lojistas',
            ],
            'chain_requirement': '需核对：支付安全功能或商家治理机制上线时间及消费者感知触点',
        },
    },
    'content': {
        'down': {
            'hypotheses': [
                'AI生成工具普及催生大量模板化、低质带货短视频，缺乏真实商品展示或过度美化，削弱内容可信度',
                '同款商品、重复营销话术及高频同质化直播刷屏，引发用户审美疲劳并削弱新内容发现体验',
            ],
            'terms': [
                'AI video', 'generative AI', 'repetitive', 'homogenized', 'fake video', 'live stream spam', 'low quality',
                'AI视频', '模板化', '同质化', '重复直播', '过度美化', '货描不符', '审美疲劳', '低质内容',
                '生成AI', 'AI動画', 'やらせ', '誇大広告', 'ライブ配信',
                'video IA', 'inteligencia artificial', 'repetitivo', 'transmisión en vivo',
                'vídeo de IA', 'inteligência artificial', 'repetitivo', 'lives', 'conteúdo padronizado',
            ],
            'chain_requirement': '需结合用户开放题原声（Verbatim）与创作者工具动态交叉印证',
        },
        'up': {
            'hypotheses': [
                '以短视频+直播+个性化推荐强化“发现式购物”闭环，带动新奇好物与潮流新品种草转化',
                '联合本土品牌与达人打造主题直播活动（如Super Brand Day），丰富直播与短视频内容生态',
            ],
            'terms': [
                'live commerce', 'discovery shopping', 'creator', 'short video', 'Super Brand Day', 'trend',
                '发现式购物', '直播带货', '短视频', '种草', '达人', '超级品牌日', '内容生态',
                'ライブコマース', 'ショート動画', 'クリエイター',
                'live commerce', 'compras por descubrimiento', 'creadores', 'en vivo',
                'live commerce', 'descoberta', 'criadores', 'vídeos curtos',
            ],
            'chain_requirement': '需核对：直播或内容种草活动在当地市场的用户参与度及转化表现',
        },
    },
    'app_experience': {
        'down': {
            'hypotheses': [
                '搜索结果夹杂过多广告或无关商品、推荐算法重复推送已买/同款商品，降低找货效率',
                'App弹窗过多、页面卡顿或订单物流状态更新滞后',
            ],
            'terms': [
                'search accuracy', 'recommendation', 'repetitive', 'app bug', 'tracking update',
                '搜索不准', '推荐重复', '广告过多', '卡顿', '物流更新慢',
            ],
            'chain_requirement': '需核对：App端搜索/推荐体验变化是否有版本更新或用户原声佐证',
        },
        'up': {
            'hypotheses': [
                '接入大模型/AI智能搜索（如ChatGPT语义搜索），以自然语言理解需求并精准推荐商品与购买链接',
                '优化个性化推荐多样性与支付方式选择，提升查找商品与结账顺畅度',
            ],
            'terms': [
                'AI search', 'ChatGPT', 'OpenAI', 'smart search', 'personalized recommendation', 'checkout', 'Pix',
                'AI搜索', 'ChatGPT', '智能搜索', '商品搜索', '推荐匹配', '支付顺畅',
                'AI検索', '検索機能', 'パーソナライズ',
                'búsqueda con IA', 'ChatGPT', 'recomendación',
                'busca inteligente', 'ChatGPT', 'OpenAI', 'pesquisa', 'pagamento',
            ],
            'chain_requirement': '需核对：AI搜索或新支付工具在目标市场上线的时间及覆盖端',
        },
    },
    'reputation': {
        'down': {
            'hypotheses': [
                '平台遭遇监管调查、假货/税务争议或负面舆情事件，拖累品牌口碑与推荐意愿',
            ],
            'terms': [
                'controversy', 'investigation', 'lawsuit', 'boycott', 'criticism',
                '争议', '调查', '负面', '投诉', '处罚', '炎上', '不祥事', 'polémica', 'investigación', 'polêmica',
            ],
            'chain_requirement': '需核对：舆情事件热度周期与调研访问期是否重合',
        },
        'up': {
            'hypotheses': [
                '大型品牌营销活动、体育/文化赞助或周年庆活动提升品牌好感度与知名度',
            ],
            'terms': [
                'campaign', 'sponsorship', 'anniversary', 'brand event',
                '品牌活动', '赞助', '周年庆', '营销', 'キャンペーン', '周年', 'aniversario', 'campaña', 'aniversário', 'campanha',
            ],
            'chain_requirement': '需核对：品牌活动投放周期与目标受众覆盖情况',
        },
    },
}


# 用户自由输入“有什么特别想核对的”中常见意图的同义扩展词
FOCUS_INTENT_EXPANSIONS: list[tuple[re.Pattern[str], list[str], str]] = [
    (
        re.compile(r'台风|暴雪|大雪|暴雨|洪水|天气|地震|停派|封路|九州|北海道|typhoon|snow|storm|flood|weather', re.I),
        ['台风', '暴雪', '大雪', '暴雨', '洪水', '极端天气', '停派', '延误', '运休', '台風', '大雨', '運休', '遅延', 'typhoon', 'heavy snow', 'storm', 'flood', 'delivery delay', 'tormenta', 'inundación', 'tempestade', 'enchente', 'น้ำท่วม', 'พายุ', 'banjir', 'bão', '태풍', '폭우'],
        'logistics',
    ),
    (
        re.compile(r'罢工|爆仓|人手|快递员|承运商|物流|配送|发货|次日达|仓库|strike|carrier|warehouse|delivery|logistics|paczkomat|kargo|bezorging', re.I),
        ['罢工', '爆仓', '承运商', '物流中心', '本地仓', '次日达', '配送速度', '履约', 'strike', 'backlog', 'warehouse', 'fulfillment', 'huelga', 'almacén', 'greve', 'galpão', 'Turbo', 'Full', 'vertraging', 'bezorging', 'opóźnienie', 'paczkomat', 'gecikme', 'kargo', '배송 지연', '택배', 'giao hàng', 'penghantaran'],
        'logistics',
    ),
    (
        re.compile(r'售后|退货|退款|客服|机器人|AI客服|投诉|拒退|refund|return|customer service|chatbot|support|zwrot|iade|retour', re.I),
        ['售后', '退货', '退款', '客服', '聊天机器人', '人工客服', '拒退', '投诉', 'refund', 'return', 'customer service', 'chatbot', 'reembolso', 'devolución', 'atención al cliente', 'estorno', 'devolução', 'SAC', 'Procon', 'rimborso', 'terugbetaling', 'zwrot', 'reklamacja', 'iade', '환불', '반품', 'คืนสินค้า', 'trả hàng', 'hoàn tiền'],
        'after_sales',
    ),
    (
        re.compile(r'关税|税|海关|清关|免税|涨价|价格|运费|包邮|免邮|优惠券|补贴|tariff|tax|customs|price|shipping fee|voucher|coupon|cło|gümrük', re.I),
        ['关税', '进口税', '免税额', '清关', '运费补贴', '免运费券', '优惠券', '涨价', '价格', 'tariff', 'import tax', 'de minimis', 'shipping subsidy', 'free shipping', 'voucher', 'aranceles', 'impuesto', 'Remessa Conforme', 'ICMS', 'frete grátis', 'cupom', 'dazi', 'invoerrechten', 'cło', 'gümrük', '관세', 'ส่งฟรี', 'gratis ongkir', 'miễn phí vận chuyển'],
        'price_promo',
    ),
    (
        re.compile(r'假货|山寨|正品|质量|抽检|下架|监管|店铺认证|商家|评论|好评|差评|fake|counterfeit|quality|verified|review|podróbki|sahte|namaak', re.I),
        ['假货', '假冒', '正品', '质量', '抽检', '下架', '监管', '优质店铺认证', '违规清退', '评论', '实拍', 'counterfeit', 'recall', 'verified store', 'review', 'falsificación', 'Profeco', 'falsificado', 'Anvisa', 'Procon', 'loja oficial', 'contraffazione', 'namaak', 'podróbki', 'sahte', '가품', '유해물질', 'hàng giả', 'ของปลอม', 'barang palsu'],
        'merchandise',
    ),
    (
        re.compile(r'直播|短视频|内容|AI视频|同质化|搜索|推荐|ChatGPT|live|video|content|search', re.I),
        ['直播', '短视频', 'AI视频', '同质化', '模板化', '发现式购物', '搜索', 'ChatGPT', '个性化推荐', 'live commerce', 'AI video', 'ChatGPT', 'OpenAI', 'Super Brand Day', 'vídeo de IA', 'lives', '라이브커머스', '라이브'],
        'content',
    ),
    (
        re.compile(r'支付|钱包|安全|诈骗|盗刷|分期|Pix|payment|wallet|security|fraud', re.I),
        ['支付安全', '数字账户', '钱包', '交易担保', '风控', '诈骗', 'Pix', 'Mercado Pago', 'Modo Blindado', 'ShopeePay', 'Maree', 'payment security', 'digital wallet', 'dolandırıcılık', 'oszustwo', '개인정보 유출'],
        'trust_safety',
    ),
]


def _clean(value: Any) -> str:
    return re.sub(r'\s+', ' ', str(value if value is not None else '')).strip()


def anomaly_sign(anomaly: dict[str, Any]) -> str:
    """根据现象或归因组内指标的变化均值判断总体方向：up / down / flat。"""
    gaps = [float(item.get('gap') or 0.0) for item in (anomaly.get('items') or []) if item.get('gap') is not None]
    if not gaps:
        title = _clean(anomaly.get('title'))
        if any(w in title for w in ('下降', '回落', '下滑', '负向', '-')):
            return 'down'
        if any(w in title for w in ('上升', '提升', '增长', '改善', '+')):
            return 'up'
        return 'flat'
    up_sum = sum(g for g in gaps if g > 0)
    down_sum = sum(abs(g) for g in gaps if g < 0)
    if up_sum == 0 and down_sum == 0:
        return 'flat'
    return 'up' if up_sum >= down_sum else 'down'


def parse_custom_focus_note(note: str) -> dict[str, Any]:
    """解析用户填写的“有什么特别想核对的？”，提取关注词、扩展检索词与关联维度。"""
    cleaned = _clean(note)
    if not cleaned:
        return {'raw': '', 'tokens': [], 'expanded_terms': [], 'directions': []}
    # 先将虚词、连词和疑问词替换为分隔符，再提取实词片段
    segmented = re.sub(
        r'看看|有没有|是否|是不是|什么|哪些|重点|解释|一下|为什么|怎么|能否|帮我|核对|关注|情况|原因|影响|导致|以及|或者|还是|[和与及的了在有]',
        ' ',
        cleaned,
    )
    raw_tokens: list[str] = []
    token_pattern = (
        r'[A-Za-z0-9\u00c0-\u024f\u1e00-\u1eff][A-Za-z0-9\u00c0-\u024f\u1e00-\u1eff._+-]{1,28}'
        r'|[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]{2,12}'
        r'|[\u0e00-\u0e7f]{2,18}'
    )
    for token in re.findall(token_pattern, segmented):
        token = token.strip()
        if len(token) >= 2 and token.lower() not in raw_tokens:
            raw_tokens.append(token.lower())
    expanded: list[str] = list(raw_tokens)
    directions: list[str] = []
    for pattern, terms, direction in FOCUS_INTENT_EXPANSIONS:
        if pattern.search(cleaned):
            if direction not in directions:
                directions.append(direction)
            for term in terms:
                lower = term.lower()
                if lower not in expanded:
                    expanded.append(lower)
    return {
        'raw': cleaned,
        'tokens': raw_tokens[:24],
        'expanded_terms': expanded[:90],
        'directions': directions,
    }


def expand_anomaly_hypotheses(
    anomaly: dict[str, Any],
    country_code: str = 'mx',
    custom_focus_note: str = '',
) -> dict[str, Any]:
    """为单个现象或平台归因组生成可解释假设、多语种检索词和验证链条要求。"""
    sign = anomaly_sign(anomaly)
    lookup_sign = 'down' if sign == 'flat' else sign
    directions = list(anomaly.get('directions') or [])
    if not directions:
        for item in anomaly.get('items') or []:
            qid = _clean(item.get('question_id'))
            dim = _clean(item.get('dimension')) or kpi_anomaly.question_dimension(qid, {})
            for d in kpi_anomaly.question_directions(qid, dim):
                if d not in directions:
                    directions.append(d)
    if not directions:
        directions = ['merchandise', 'logistics', 'price_promo', 'after_sales']

    focus_info = parse_custom_focus_note(custom_focus_note)
    hypotheses: list[str] = list(anomaly.get('hypotheses') or [])
    expansion_terms: list[str] = []
    chain_requirements: list[str] = []

    for direction in directions:
        entry = (HYPOTHESIS_PLAYBOOK.get(direction) or {}).get(lookup_sign) or {}
        for h in entry.get('hypotheses') or []:
            if h not in hypotheses:
                hypotheses.append(h)
        for t in entry.get('terms') or []:
            tl = t.lower()
            if tl not in expansion_terms:
                expansion_terms.append(tl)
        req = entry.get('chain_requirement')
        if req and req not in chain_requirements:
            chain_requirements.append(req)

        if direction not in kpi_anomaly.DIRECTIONS:
            continue
        # 补充该国家语种在 kpi_anomaly 中的方向词
        for lang in kpi_anomaly.country_languages(country_code) + ['en', 'zh']:
            for w in kpi_anomaly.direction_terms(direction, lang, country_code):
                wl = w.strip('"').lower()
                if len(wl) >= 2 and wl not in expansion_terms:
                    expansion_terms.append(wl)

    # 如果用户输入的特别核对说明与该指标方向一致（或未限定方向），合并用户核对词
    if focus_info['raw']:
        if not focus_info['directions'] or set(focus_info['directions']).intersection(directions):
            user_hypo = f"用户重点核对：{focus_info['raw']}"
            if user_hypo not in hypotheses:
                hypotheses.insert(0, user_hypo)
            for t in focus_info['expanded_terms']:
                if t not in expansion_terms:
                    expansion_terms.insert(0, t)

    return {
        'anomaly_id': anomaly.get('anomaly_id', ''),
        'sign': sign,
        'directions': directions,
        'hypotheses': hypotheses[:6],
        'expansion_terms': expansion_terms[:100],
        'chain_requirement': '；'.join(chain_requirements[:2]) or '需核对事件发生时间、目标市场及平台直接关联',
    }


# 2. 段落级拆分与多语种 N-gram TF-IDF + BM25 混合检索重排
_LATIN_EXT_CHARS = r'a-z0-9\u00c0-\u024f\u1e00-\u1eff'
_TOKEN_RE = re.compile(rf'[{_LATIN_EXT_CHARS}]{{2,}}|[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0e00-\u0e7f]')


def _extract_ngrams(text: str) -> Counter[str]:
    """提取拉丁词 unigram（含欧洲/越南变音） + 中日韩泰字符 2-gram/3-gram + 拉丁字符 3-gram。"""
    lowered = _clean(text).lower()
    if not lowered:
        return Counter()
    if gx_native is not None and gx_native.HAS_RUST:
        return gx_native.ngrams(lowered)
    counts: Counter[str] = Counter()
    # 拉丁词与数字（含波兰、土耳其、越南、法/德/西/葡/意/荷变音字符）
    for word in re.findall(rf'[{_LATIN_EXT_CHARS}]{{2,}}', lowered):
        counts[f'w:{word}'] += 2
        if len(word) >= 4:
            for idx in range(len(word) - 2):
                counts[f'c3:{word[idx:idx + 3]}'] += 1
    # 中日韩与泰文连续字串的 2-gram 与 3-gram
    for script_run in re.findall(r'[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0e00-\u0e7f]{2,}', lowered):
        for idx in range(len(script_run) - 1):
            counts[f'z2:{script_run[idx:idx + 2]}'] += 2
        for idx in range(len(script_run) - 2):
            counts[f'z3:{script_run[idx:idx + 3]}'] += 2
    return counts


def _term_in_text(term: str, text: str) -> bool:
    if len(term) <= 4 and term.isascii():
        return re.search(rf'(?<![{_LATIN_EXT_CHARS}]){re.escape(term)}(?![{_LATIN_EXT_CHARS}])', text) is not None
    return term in text


def is_non_ecommerce_noise(text: str, brands: list[str] | tuple[str, ...] = ()) -> str:
    """非核心电商主站或跨行业比喻噪音（供回退检索与报告归因共用）。"""
    if re.search(r'Temu揽胜|Temu版.*揽胜|中国SUV|電気自動車|EVメーカー', text, re.I):
        return '属于汽车等跨行业比喻报道，非电商平台体验'
    if re.search(r'Cannes\s+Lions|戛纳创意节|[金银铜]狮奖|Effie\s+Awards?|广告奖|营销案例奖', text, re.I):
        return '属于广告奖项或营销案例报道，不作为消费者体验直接证据'
    if re.search(r'彻底比较|徹底比較|会更便宜吗|如何优惠购买|购买的\s*\d+\s*款|高性价比产品|最值得买|buying\s+guide|在Amazon上从[“"]?[0-9,]+日元[”"]?起|がAmazonで[“「]?[0-9,]+円[”」]?から', text, re.I):
        return '属于单品导购或比价攻略文章，不作为平台级体验变化证据'
    if (
        re.search(r'(?:超低遅延|低遅延モード|低延迟模式|超低延迟)|[0-9.]+\s*(?:ms|ミリ秒|秒)の?(?:超?低)?遅延|(?:ワイヤレスコントローラー|ゲーミング.{0,10}|ワイヤレスイヤホン.{0,10})遅延', text, re.I)
        and not re.search(r'配送|配達|発送|荷物|宅配|出荷', text, re.I)
    ):
        return '属于电子产品硬件低延迟参数宣传，非物流配送延迟'
    if (
        re.search(r'遅延損害金|延滞損害金|(?:カードローン|キャッシング|リボ払い|クレジットカード|au\s*PAY\s*カード).{0,14}(?:延滞|遅延)', text, re.I)
        and not re.search(r'配送|配達|発送|荷物|宅配', text, re.I)
    ):
        return '属于金融信贷逾期违约金说明，非电商履约延迟'
    if (
        not brands or any('amazon' in str(b).lower() for b in brands)
    ) and (
        re.search(r'Floresta\s+Amazônica|rio\s+Amazonas|selva\s+amazónica|Amazon\s+rainforest|Amazon\s+basin|forêt\s+amazonienne|Amazonas-Regenwald', text, re.I)
        and not re.search(r'amazon\.(?:com|de|fr|it|es|co|jp|nl|pl|sg|br|mx)|e-?commerce|marketplace|Prime|AWS|retail|loja|tiend|livraison|Versand|배송|通販|电商', text, re.I)
    ):
        return '属于亚马逊雨林或地理河流报道，非电商平台体验'
    if brands and any(str(b).strip().lower() == 'target' for b in brands):
        if (
            re.search(r'\btarget\b', text)
            and not re.search(r'\bTarget\b', text)
            and not re.search(r'retail|e-?commerce|store|shop|delivery|shipping|Walmart|Target\s+(?:Corp|Circle)', text, re.I)
        ):
            return '属于英文普通动词/名词 target 语义，非零售平台 Target'
    if not brands or any('rakuten' in str(b).lower() or '楽天' in str(b) for b in brands):
        if (
            re.search(
                r'楽天モバイル|楽天トラベル|楽天銀行|楽天証券|楽天カード|楽天ペイ|楽天Edy|楽天損保|楽天生命|楽天ウォレット|Rakuten\s+Card|Rakuten\s+Pay|楽天イーグルス|东北乐天金鹰|乐天金鹰|Rakuten Mobile|Rakuten Travel|試合開始.{0,4}遅延|プロ野球|パ・リーグ|セ・リーグ|ヤクルト戦|巨人戦|スタメン|先発マウンド|球団',
                text,
                re.I,
            )
            and not re.search(r'楽天市場|乐天市场|お買い物マラソン|スーパーSALE|通販|(?<![A-Za-z])EC(?![A-Za-z])|ECサイト|EC事業|EC市場|Ichiba', text, re.I)
        ):
            return '属于集团其他子业务（如通信/旅游/金融/球队），非电商平台体验'
    return ''


def split_article_paragraphs(row: dict[str, Any], max_chars: int = 360) -> list[str]:
    """将单篇新闻拆分为标题摘要段 + 正文自然段，供段落级字面相似度/关键词混合检索。"""
    title_zh = _clean(row.get('title_display_zh') or row.get('title_translated'))
    title_orig = _clean(row.get('title_original') or row.get('title'))
    summary_zh = _clean(row.get('summary_translated'))
    summary = _clean(row.get('summary'))
    body = str(row.get('article_body_excerpt') or row.get('body_excerpt') or '').strip()

    if max_chars < 1:
        raise ValueError("max_chars must be positive")
    chunks: list[str] = []
    lead_parts = [p for p in (title_zh, title_orig, summary_zh, summary) if p]
    if lead_parts:
        chunks.append(' ｜ '.join(dict.fromkeys(lead_parts))[:max_chars])

    if body:
        # Preserve every character, including short paragraphs and the tail of long ones.
        for para in re.split(r'[\r\n]+', body):
            para = re.sub(r'\s+', ' ', para).strip()
            if not para:
                continue
            step = max(1, max_chars - min(60, max_chars // 4))
            for start in range(0, len(para), step):
                chunks.append(para[start:start + max_chars])
                if start + max_chars >= len(para):
                    break
    return chunks or ([title_orig or title_zh] if (title_orig or title_zh) else [])


def _cosine_with_idf(vec_a: Counter[str], vec_b: Counter[str], idf: dict[str, float]) -> float:
    if gx_native is not None:
        return gx_native.cosine(vec_a, vec_b, idf)
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a).intersection(vec_b)
    if not common:
        return 0.0
    dot = sum(vec_a[k] * vec_b[k] * (idf.get(k, 1.0) ** 2) for k in common)
    norm_a = math.sqrt(sum((v * idf.get(k, 1.0)) ** 2 for k, v in vec_a.items()))
    norm_b = math.sqrt(sum((v * idf.get(k, 1.0)) ** 2 for k, v in vec_b.items()))
    if norm_a <= 1e-9 or norm_b <= 1e-9:
        return 0.0
    return dot / (norm_a * norm_b)


_SUSPENDED_DELIVERY = re.compile(
    r'(暂停|停止)(?:部分|个别|当地|所有)?(?:网点|地区|区域|站点|城市)?(?:的)?(派送|揽收|配送|收派)'
)


def _delivery_pause_terms(paragraph: str) -> tuple[str, ...]:
    """Keep action and delivery words together when the two parts of 停派 are separated."""
    for sentence in re.split(r'[。！？!?；;｜\n]', paragraph):
        pair = _SUSPENDED_DELIVERY.search(sentence)
        if not pair or not logistics_context.CAUSE.search(sentence):
            continue
        if (logistics_context.UNCERTAIN.search(sentence) or logistics_context.RECOVERY.search(sentence)
                or re.search(r'没有|未|不会|并非|无需|取消暂停|恢复|照常|正常派送|辟谣|不实|计划|或将', sentence)):
            continue
        return pair.groups()
    return ()


def retrieve_and_rerank_paragraphs(
    rows: list[dict[str, Any]],
    anomalies: list[dict[str, Any]],
    *,
    country_code: str = 'mx',
    custom_focus_note: str = '',
    top_k_per_anomaly: int = 8,
    mode: str = '',
) -> dict[str, list[dict[str, Any]]]:
    """对每个待解释指标组/现象，执行“假设扩展 → 段落拆分 → 关键词 BM25 + 向量余弦混合重排”。

    返回 {anomaly_id: [{'article_id', 'best_paragraph', 'hybrid_score', 'lexical_hits', 'semantic_score', 'matched_terms'}]}
    并把最匹配的段落写回 row['_rag_best_paragraph'] 供后续提示词和前端证据抽屉展示。
    """
    for row in rows:
        for key in ('_rag_best_paragraph','_rag_hybrid_score','_semantic_retrieval_status','_retrieval_mode','_rag_paragraphs_by_target'):
            row.pop(key,None)
    if not rows or not anomalies:
        return {}

    mode = mode or os.getenv('NEWS_RETRIEVAL_MODE', 'hybrid').lower()
    if mode not in ('hybrid', 'e5', 'lexical'):
        raise ValueError('Unknown NEWS_RETRIEVAL_MODE')
    focus_info = parse_custom_focus_note(custom_focus_note)
    # 预拆分所有新闻的段落并计算文档频率 IDF
    article_chunks: list[tuple[dict[str, Any], list[str], list[Counter[str]]]] = []
    df: Counter[str] = Counter()
    total_chunks = 0
    for row in rows:
        paras = split_article_paragraphs(row)
        vecs = [_extract_ngrams(p) for p in paras]
        for vec in vecs:
            total_chunks += 1
            for feat in vec:
                df[feat] += 1
        article_chunks.append((row, paras, vecs))

    idf: dict[str, float] = {
        feat: math.log(1.0 + (total_chunks - freq + 0.5) / (freq + 0.5))
        for feat, freq in df.items()
    }

    sparse_index = None
    if gx_native is not None:
        sparse_index = gx_native.PassageIndex(
            (v for _, _, vecs in article_chunks for v in vecs), idf
        )
    all_passages = [p for _, paras, _ in article_chunks for p in paras]
    if not all_passages:
        return {str(a['anomaly_id']): [] for a in anomalies if a.get('anomaly_id')}
    # encode() already batches 12 inputs at a time. Keep E5 active for long articles too.
    passage_vectors, semantic_state = (None, 'disabled') if mode == 'lexical' else semantic_retrieval.prepare(all_passages)
    for row in rows:
        row['_semantic_retrieval_status'] = semantic_state
        row['_retrieval_mode'] = mode if passage_vectors is not None else 'lexical'
    token_corpus = [list(v.keys()) for _, _, vecs in article_chunks for v in vecs]
    bm25 = BM25Okapi(token_corpus) if any(token_corpus) else None
    topic_index = retrieval_fusion.TopicIndex(all_passages, token_corpus) if mode == 'hybrid' and passage_vectors is not None else None
    for row in rows:
        row['_rag_paragraphs_by_target'] = {}
    titles = [_clean(row.get('title')) for row in rows]
    title_vectors = None
    if topic_index is not None and any(titles):
        title_vectors, _ = semantic_retrieval.prepare(titles)
    results_by_anomaly: dict[str, list[dict[str, Any]]] = {}
    best_para_by_article: dict[str, tuple[float, str]] = {}
    boilerplate_re = re.compile(r'よくあるご質問|faq/detail|会社概要|本件に関するお問い合わせ|https?://\S+.*https?://', re.I)

    for anomaly in anomalies:
        aid = str(anomaly.get('anomaly_id') or '')
        if not aid:
            continue
        expanded = expand_anomaly_hypotheses(anomaly, country_code=country_code, custom_focus_note=custom_focus_note)
        anomaly['hypotheses'] = expanded['hypotheses']
        anomaly['chain_requirement'] = expanded['chain_requirement']

        brands = list(anomaly.get('brands') or [])
        question_patterns = {news_recall.pattern(x.get('label') or '') for x in anomaly.get('items') or []}
        question_patterns.discard(None)
        brand_aliases: list[str] = []
        for b in brands:
            canonical = kpi_anomaly.canonical_brand(b)
            brand_aliases.append(b.lower())
            brand_aliases.extend(a.lower() for a in kpi_anomaly.BRAND_SEARCH_ALIASES.get(canonical, []))
        brand_aliases = list(dict.fromkeys(a for a in brand_aliases if a))
        allow_external = any(d in {'logistics', 'policy'} for d in expanded['directions'])

        # 构造查询向量：现象标题 + 指标名 + 扩展假设 + 扩展词 + 用户特别核对
        metric_labels = ' '.join(_clean(item.get('label')) for item in (anomaly.get('items') or []))
        query_text = ' '.join([
            _clean(anomaly.get('title')),
            metric_labels,
            ' '.join(expanded['hypotheses']),
            ' '.join(expanded['expansion_terms'][:40]),
            focus_info['raw'],
        ])
        query_vec = _extract_ngrams(query_text)
        sparse_scores = sparse_index.similarities(query_vec) if sparse_index is not None else None
        top_query_keys = sorted(query_vec, key=lambda k: -idf.get(k, 0.0))[:64]
        terms = expanded['expansion_terms']
        focus_terms = focus_info['expanded_terms']

        bm_scores = bm25.get_scores(top_query_keys) if bm25 is not None else [0.0] * total_chunks
        bm_max = max(1e-9, max(bm_scores, default=0.0))
        dense_scores = None
        title_scores = None
        topic_scores = None
        if passage_vectors is not None:
            try:
                focus = focus_info['raw'] if not focus_info['directions'] or set(focus_info['directions']).intersection(expanded['directions']) else ''
                semantic_query, subject = retrieval_fusion.query_parts(anomaly, focus)
                dense_scores = semantic_retrieval.similarities(semantic_query, passage_vectors)
                if len(dense_scores) != total_chunks or not all(math.isfinite(float(v)) for v in dense_scores):
                    raise ValueError('Invalid similarity vector')
            except Exception as exc:
                dense_scores = None
                for row in rows:
                    row['_semantic_retrieval_status'] = type(exc).__name__
                    row['_retrieval_mode'] = 'lexical_fallback'
            if topic_index is not None and dense_scores is not None:
                topic_scores = topic_index.weights(subject, _extract_ngrams)
                title_scores = retrieval_fusion.title_matches(subject, title_vectors, semantic_retrieval, len(rows))
        chunk_offset = 0
        scored_articles: list[dict[str, Any]] = []
        for row_index, (row, paras, vecs) in enumerate(article_chunks):
            if not paras:
                continue
            article_id = str(row.get('_anomaly_article_id') or row.get('article_id') or '')
            full_lower = ' '.join(paras).lower()
            if is_non_ecommerce_noise(full_lower, brands):
                chunk_offset += len(paras)
                continue
            brand_hit = any(_term_in_text(alias, full_lower) for alias in brand_aliases) if brand_aliases else True
            # 单平台归因目标：若新闻完全未提及目标平台，且非物流/政策外部宏观事件，则不跨平台串入竞品促销新闻
            if brand_aliases and len(brands) == 1 and not brand_hit and not allow_external:
                chunk_offset += len(paras)
                continue

            # When E5 is unavailable, keep explicit carrier disruptions as review candidates only.
            pause_search = (dense_scores is None and expanded['sign'] == 'down'
                            and 'logistics' in expanded['directions']
                            and (row.get('is_macro_clue') or row.get('_macro_topic')
                                 or row.get('search_query_label') == 'anomaly_macro_general'))
            best_score = -1.0
            best_para = paras[0]
            best_sem = 0.0
            best_dense = None
            best_topic = 0.0
            best_matched: list[str] = []

            for para_index, (para, p_vec) in enumerate(zip(paras, vecs)):
                p_lower = para.lower()
                matched = [t for t in terms if _term_in_text(t, p_lower)]
                if pause_search:
                    matched.extend(t for t in _delivery_pause_terms(para) if t not in matched)
                focus_matched = [t for t in focus_terms if _term_in_text(t, p_lower)]
                sem_score = (sparse_scores[chunk_offset + para_index] if sparse_scores is not None
                             else _cosine_with_idf(query_vec, p_vec, idf))
                brand_bonus = 2.0 if (brand_aliases and any(_term_in_text(a, p_lower) for a in brand_aliases)) else (1.0 if brand_hit else -0.8)
                dense = float(dense_scores[chunk_offset + para_index]) if dense_scores is not None else None
                topic = float(topic_scores[chunk_offset + para_index]) if topic_scores is not None else 0.
                if dense is not None:
                    # Only close semantic hits can trade places. Relevance is not evidence truth.
                    body_brand_tie = 0.06 if (para_index > 0 and brand_aliases and brand_bonus > 1.5) else 0.0
                    body_term_tie = min(0.06, 0.02 * len(matched)) if para_index > 0 else 0.0
                    boiler_pen = -0.5 if (para_index > 0 and boilerplate_re.search(para)) else 0.0
                    hybrid = 15.0 * (dense - 0.65 + 0.023 * topic) + body_brand_tie + body_term_tie + boiler_pen
                elif gx_native is not None:
                    hybrid = gx_native.score(
                        len(matched), len(focus_matched), sem_score,
                        float(bm_scores[chunk_offset + para_index]), bm_max, brand_bonus,
                        para_index, bool(para_index > 0 and boilerplate_re.search(para)), dense,
                    )
                else:
                    lex_score = min(4.0, len(matched) * 0.65) + min(3.0, len(focus_matched) * 1.1)
                    lead_bonus = 0.45 if para_index == 0 else (0.15 if para_index == 1 else 0.0)
                    boiler_penalty = -1.4 if (para_index > 0 and boilerplate_re.search(para)) else 0.0
                    hybrid = lex_score + (sem_score * 2.0) + 2.5 * max(0.0, float(bm_scores[chunk_offset + para_index])) / bm_max + brand_bonus + lead_bonus + boiler_penalty
                if question_patterns and brand_hit and aid.startswith('P'):
                    # Re-rank on the actual passage. A brand anywhere in the article is insufficient.
                    on_question = sum(bool(p.search(para)) for p in question_patterns)
                    if on_question:
                        nearby = any(news_recall.entity(name).search(para) for name in brands if name)
                        if dense is None:
                            hybrid += (2.4 if nearby else 0.7) + min(0.8, 0.2 * (on_question-1))
                        if nearby and not matched:
                            matched.append(next(p.search(para).group() for p in question_patterns if p.search(para)))
                if hybrid > best_score:
                    best_score = hybrid
                    best_topic = topic
                    best_para = para
                    best_sem = sem_score
                    best_dense = dense
                    best_matched = list(dict.fromkeys(focus_matched + matched))[:8]

            chunk_offset += len(paras)
            if best_score > 0.35 and (best_matched or best_sem > 0.05 or (best_dense is not None and best_dense >= 0.75)):
                # Preserve passage selection and admission; only rerank qualifying articles.
                title_similarity = None
                if best_dense is not None and mode == 'hybrid':
                    if title_scores is not None and titles[row_index]:
                        title_similarity = float(title_scores[row_index])
                    best_score = max(.351, retrieval_fusion.ranking_score(best_dense, best_topic, title_similarity))
                row['_rag_paragraphs_by_target'][aid] = best_para
                scored_articles.append({
                    'article_id': article_id,
                    'best_paragraph': best_para,
                    'hybrid_score': round(best_score, 3),
                    'semantic_score': round(best_sem, 3),  # legacy key: lexical cosine, NOT neural similarity
                    'retrieval_method': ('e5' if mode == 'e5' else 'bm25+e5') if best_dense is not None else 'bm25+ngram',
                    'title_similarity': round(title_similarity, 4) if title_similarity is not None else None,
                    'bm25_topic_score': round(best_topic, 5),
                    'embedding_similarity': round(best_dense, 4) if best_dense is not None else None,
                    'lexical_hits': len(best_matched),
                    'matched_terms': best_matched,
                    'brand_hit': brand_hit,
                })
                prev_best = best_para_by_article.get(article_id)
                if prev_best is None or best_score > prev_best[0]:
                    best_para_by_article[article_id] = (best_score, best_para)

        if gx_native is not None:
            scored_articles = gx_native.ranked(scored_articles)
        else:
            scored_articles.sort(key=lambda item: (-item['hybrid_score'], -item['lexical_hits']))
        results_by_anomaly[aid] = scored_articles[:top_k_per_anomaly]

    for row in rows:
        article_id = str(row.get('_anomaly_article_id') or row.get('article_id') or '')
        if article_id in best_para_by_article:
            row['_rag_best_paragraph'] = best_para_by_article[article_id][1]
            row['_rag_hybrid_score'] = round(best_para_by_article[article_id][0], 3)

    return results_by_anomaly


# 3. 离线/免API回退匹配器（当外部大模型未配置或超时失败时，用段落混合检索 + 本地 NLI 直接生成结构化匹配结果）
def build_local_fallback_ai_items(
    rows: list[dict[str, Any]],
    anomalies: list[dict[str, Any]],
    *,
    country_code: str = 'mx',
    custom_focus_note: str = '',
) -> dict[str, dict[str, Any]]:
    """在没有外部大模型或模型调用失败时，基于段落混合检索 + 领域规则 + local_nli 生成 ai_items。"""
    rag_map = retrieve_and_rerank_paragraphs(
        rows, anomalies, country_code=country_code, custom_focus_note=custom_focus_note, top_k_per_anomaly=6,
    )
    anomalies_by_id = {str(a.get('anomaly_id')): a for a in anomalies if a.get('anomaly_id')}
    rows_by_id = {str(r.get('_anomaly_article_id') or r.get('article_id')): r for r in rows}

    # 反查每篇新闻命中的高分现象（必须至少命中方向词或高语义阈值，避免仅靠品牌名拉入无关新闻）
    # 分别排序并保留 A* 现象与 P* 平台归因组，避免 A* 排在前面把最高分的 P* 挤出 [:4] 截断窗口
    matches_by_article: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for aid, ranked in rag_map.items():
        for entry in ranked:
            if entry['hybrid_score'] >= 1.15 and (entry['lexical_hits'] >= 1 or (entry.get('embedding_similarity') or 0) >= 0.80):
                matches_by_article.setdefault(entry['article_id'], []).append((aid, entry))

    ai_items: dict[str, dict[str, Any]] = {}
    for article_id, row in rows_by_id.items():
        raw_hits = matches_by_article.get(article_id) or []
        if not raw_hits:
            continue
        def _hit_sort_key(pair: tuple[str, dict[str, Any]]) -> tuple[int, int, float, int]:
            _aid, ent = pair
            return (
                0 if ent.get('brand_hit') else 1,
                0 if _aid.startswith('P') else 1,
                -float(ent.get('hybrid_score') or 0.0),
                -int(ent.get('lexical_hits') or 0),
            )
        p_hits = sorted([p for p in raw_hits if str(p[0]).startswith('P')], key=_hit_sort_key)[:4]
        a_hits = sorted([p for p in raw_hits if not str(p[0]).startswith('P')], key=_hit_sort_key)[:3]
        hit_list = [*p_hits, *a_hits]
        title = _clean(row.get('title_display_zh') or row.get('title_translated') or row.get('title') or row.get('title_original'))
        best_para = _clean(row.get('_rag_best_paragraph') or row.get('summary_translated') or row.get('summary') or row.get('article_body_excerpt') or title)
        pub_date = _clean(row.get('published_at'))[:10]

        matches_payload = []
        for aid, entry in hit_list:
            best_para = entry['best_paragraph']
            anomaly = anomalies_by_id.get(aid) or {}
            sign = anomaly_sign(anomaly)
            items = anomaly.get('items') or []
            first_item = items[0] if items else {'brand': (anomaly.get('brands') or ['平台'])[0], 'question_id': 'NPS', 'label': anomaly.get('title', '指标'), 'gap': 2.0 if sign != 'down' else -2.0}
            try:
                nli_res = local_nli.judge(best_para, first_item.get('label', ''), first_item.get('brand', ''),
                                          float(first_item.get('gap') or 0), target_market=country_code)
            except Exception:
                nli_res = {'status': 'unavailable'}
            nli_status = nli_res.get('status', 'unavailable')
            explains = True if nli_status == 'aligned' else False if nli_status == 'opposite' else None
            metric_label = '、'.join(dict.fromkeys(_clean(i.get('label')) for i in items[:3] if i.get('label'))) or _clean(anomaly.get('title'))
            brand_name = (anomaly.get('brands') or ['平台'])[0]
            if nli_status == 'aligned':
                mechanism = f"本地检索到与{brand_name}的{metric_label}变化方向初判一致的候选段落；具体日期与地域范围仍待核实。"
            elif nli_status == 'opposite':
                mechanism = f"本地方向核查提示该候选报道与{brand_name}的{metric_label}变化方向相反，请核实适用范围。"
            else:
                mechanism = f"检索到与{brand_name}的{metric_label}有关的候选段落；尚不能确定其是否解释指标变化。"
            score_metric = 2 if entry['lexical_hits'] >= 2 or entry['semantic_score'] >= 0.22 else 1
            score_geo = 0  # A brand mention does not establish geography.
            matches_payload.append({
                'anomaly_id': aid,
                'explains_direction': explains,
                'requires_review': True,
                'evidence_excerpt': best_para,
                'nli_status': nli_status,
                'mechanism': mechanism,
                'scores': {
                    'time': 2 if pub_date else 1,
                    'geo': score_geo,
                    'metric': score_metric,
                    'evidence': 2,
                    'multi': 1 if len(items) > 1 else 1,
                },
            })

        ai_items[article_id] = {
            'article_id': article_id,
            'event_date': '',
            'effective_date': '',
            'geo_scope': 'unknown',
            'source_tier': '',
            'key_fact': title[:78] if title else best_para[:78],
            'news_detail': best_para[:280],
            'open_questions': '本地检索候选：事件日期、生效日期、地域范围和指标解释均需复核。',
            'matches': matches_payload,
        }
    return ai_items


# 4. 归因组的证据状态分级（用于前端“平台｜归因”工作台与右侧证据抽屉）
STATUS_META = {
    'direct': {'label': '同期事件有报道', 'badge_class': 'evidence-badge-direct'},
    'indirect': {'label': '间接解释 · 范围待核', 'badge_class': 'evidence-badge-indirect'},
    'contradict': {'label': '存在相反证据', 'badge_class': 'evidence-badge-contradict'},
    'missing': {'label': '尚缺依据', 'badge_class': 'evidence-badge-missing'},
}


_OPPOSITE_RE = re.compile(r'方向(?:可能)?与指标(?:变化)?相反|方向相反|相反证据')
_HEDGED_RE = re.compile(r'暂缺|缺[^，。；]{0,4}依据|只能算间接|理论上|间接支持')


_LOCAL_ONLY_RE = re.compile(r'本地(?:核查|模型)')


def _strong_opposite(text: str) -> bool:
    """写明方向相反、且不是只来自本地小模型的提示。"""
    return bool(_OPPOSITE_RE.search(text or '')) and not _LOCAL_ONLY_RE.search(text or '')


# 主要证据卡自己写着的保留：没直接说明、范围不清、单个案例、不是平台动作、来源弱。这样的卡多了，句子就不能算同期事件有报道
_CAVEAT_RE = re.compile(
    r'未直接|不能直接|无法直接|并非直接|未区分|未量化|未说明|未写明|未给出|未提供|未见|不是平台|不是[^，。；]{0,8}(?:公告|事件|变更)'
    r'|非官方|单一|单个|单品牌|单场|可信度|评论|仍需核对|待核|外推|仅限|集中在')


def card_has_caveat(text: str) -> bool:
    return bool(_CAVEAT_RE.search(text or ''))


def main_card_texts(cards: list[dict[str, Any]], open_questions=None) -> list[str]:
    """主要证据卡的文字（事实、机制、说明和待核问题），给 reconcile_status 判断。"""
    out = []
    for c in cards or []:
        if not isinstance(c, dict) or c.get('role') != 'main':
            continue
        oq = open_questions(c) if open_questions else c.get('open_questions')
        oq = [oq] if isinstance(oq, str) else list(oq or [])
        out.append(' '.join([str(c.get(k) or '') for k in ('key_fact', 'news_detail', 'excerpt', 'mechanism', 'role_reason')] + [str(x) for x in oq]))
    return out


def reconcile_status(status: str, claim: str, ref_texts: list[str], main_card_texts: list[str] | None = None) -> str:
    """标签要和句子说的一致。
    句子写明方向相反 → 相反证据；句子自己说暂缺 / 理论上 / 只是本地模型提示 → 间接解释；
    材料里有明确的相反证据 → 相反证据；超过一半的主要证据自己写着保留（未直接说明、范围不清、单个案例等）→ 最多间接解释。"""
    if status not in {'direct', 'indirect'}:
        return status
    claim = claim or ''
    if _strong_opposite(claim):
        return 'contradict'
    if _HEDGED_RE.search(claim) or _OPPOSITE_RE.search(claim):
        return 'indirect'
    if any(_strong_opposite(t) for t in ref_texts):
        return 'contradict'
    if status == 'direct' and main_card_texts is not None:
        caveated = sum(1 for t in main_card_texts if card_has_caveat(t))
        if not main_card_texts or caveated * 2 > len(main_card_texts):   # 有保留的主要证据超过一半：最多间接解释
            return 'indirect'
    return status


def grade_group_evidence(
    cards: list[dict[str, Any]],
    quotes: list[str],
    external_leads: list[dict[str, Any]] | None = None,
    chain_requirement: str = '',
) -> dict[str, Any]:
    """根据匹配到的新闻卡、用户原声与外部线索，评定单个指标归因组的证据支撑等级与缺失链条提示。"""
    main_or_support = [c for c in cards if c.get('role') in {'main', 'support'}]
    review_cards = [c for c in cards if c.get('role') == 'review']
    contradict_cards = [c for c in cards if c.get('role') == 'contradict']
    external_leads = external_leads or []

    if contradict_cards:
        status = 'contradict'
        hint = '存在相反证据，需核对时间和范围。'
    elif main_or_support or quotes:
        has_conflict = any(
            x.get('status') in {'opposite', 'other_market', 'terms_review'}
            for c in main_or_support for x in (c.get('local_nli') or [])
        )
        # 只有辅助材料（support）没有主材料时，最多算间接解释
        primary_pool = [c for c in main_or_support if c.get('role') == 'main']
        verified_main = any(
            c.get('local_nli')
            and any(x.get('status') == 'aligned' for x in c['local_nli'])
            and all(x.get('status') in {'aligned', 'unclear', 'flat'} for x in c['local_nli'])
            for c in primary_pool
        )
        checked = bool(main_or_support) and not has_conflict and verified_main
        status = 'direct' if checked else 'indirect'
        if status == 'direct':
            if quotes:
                hint = f'已核对 {len(main_or_support)} 条新闻和 {len(quotes)} 条用户原声。'
            else:
                hint = f'已核对 {len(main_or_support)} 条新闻，方向一致。'
        elif main_or_support and quotes:
            hint = f'已匹配 {len(main_or_support)} 条新闻和 {len(quotes)} 条用户原声，影响范围待核。'
        elif main_or_support:
            hint = f'已匹配 {len(main_or_support)} 条新闻，原文、时间和地域待核。'
        else:
            hint = f'有 {len(quotes)} 条用户原声支撑。'
    elif review_cards or external_leads:
        status = 'indirect'
        reasons = [c.get('role_reason') for c in review_cards if c.get('role_reason')]
        lead_topics = [f"{l.get('topic')}（{l.get('status')}）" for l in external_leads[:2] if l.get('topic')]
        detail = '；'.join(dict.fromkeys([*reasons, *lead_topics]))
        has_rev_opp = any(x.get('status') == 'opposite' for c in review_cards for x in (c.get('local_nli') or []))
        has_rev_aln = any(x.get('status') == 'aligned' for c in review_cards for x in (c.get('local_nli') or []))
        if has_rev_opp and not has_rev_aln:
            hint = f'候选报道方向与指标相反（{detail or "待核实"}），缺同向依据。'
        elif has_rev_opp and has_rev_aln:
            hint = f'候选线索方向不一（{detail or "待核实"}），范围待核。'
        else:
            hint = f'只有外围线索（{detail or "行业或局部事件"}），缺平台直接依据。'
    else:
        status = 'missing'
        hint = chain_requirement or '暂无对应新闻或用户原声。'

    meta = STATUS_META[status]
    return {
        'status': status,
        'status_label': meta['label'],
        'badge_class': meta['badge_class'],
        'missing_hint': hint,
        'direct_count': len(main_or_support),
        'review_count': len(review_cards),
        'contradict_count': len(contradict_cards),
        'quote_count': len(quotes),
    }
