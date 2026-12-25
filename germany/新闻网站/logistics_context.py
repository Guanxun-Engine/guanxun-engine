"""搜索和复核与配送指标相关的外部事件。"""
import re

PREFIX = 'external_logistics_'
QUERIES = {
    'ja': '(台風 OR 豪雨 OR 大雪 OR 通行止め OR ストライキ) (集配 OR 配送遅延 OR 荷受け停止 OR お届け再開)',
    'zh': '(台风 OR 暴雨 OR 暴雪 OR 道路封闭 OR 罢工) (快递延误 OR 暂停派送 OR 恢复派送)',
    'en': '(typhoon OR flooding OR snowstorm OR "road closure" OR strike) ("parcel delivery" OR "delivery delays" OR "deliveries suspended")',
    'es': '(huracán OR inundaciones OR nevada OR huelga) (paquetería OR "retrasos en las entregas")',
    'pt': '(tempestade OR enchente OR greve OR bloqueio) (entrega OR encomendas OR "atraso na entrega")',
    'fr': '(inondations OR tempête OR grève OR "mouvement social") (colis OR livraison OR "La Poste" OR Colissimo OR Chronopost OR "Mondial Relay" OR logistique)',
    'de': '(Hochwasser OR Unwetter OR Streik) (Paketzustellung OR Lieferverzögerungen)',
    'it': '(alluvione OR maltempo OR sciopero) (consegne OR pacchi OR "ritardi nelle consegne")',
    'nl': '(storm OR overstroming OR staking) (pakketbezorging OR bezorgvertraging OR pakketten)',
    'pl': '(powódź OR śnieżyca OR strajk) ("dostawa paczek" OR "opóźnienia w dostawie" OR paczkomat)',
    'tr': '(fırtına OR sel OR grev OR kar) ("kargo teslimatı" OR "teslimat gecikmesi" OR kargo)',
    'ko': '(태풍 OR 폭우 OR 폭설 OR 파업) (택배 OR "배송 지연" OR "물류 마비")',
    'id': '(banjir OR badai OR "mogok kerja") ("pengiriman paket" OR "keterlambatan pengiriman" OR kurir)',
    'th': '(น้ำท่วม OR พายุ OR ประท้วง) (จัดส่งพัสดุ OR ส่งล่าช้า OR ขนส่งหยุดชะงัก)',
    'vi': '(bão OR "lũ lụt" OR "đình công") ("giao hàng chậm" OR "vận chuyển" OR "tạm ngưng giao")',
    'ms': '(banjir OR ribut OR mogok) ("penghantaran bungkusan" OR "kelewatan penghantaran" OR kurier)',
}
CAUSE = re.compile(
    r'台[风風]|暴雨|豪雨|洪水|大雪|暴雪|道路封闭|通行止め|罢工|ストライキ|typhoon|flood|snowstorm|storm|road closure|strike|'
    r'huracán|inundaci|nevada|huelga|tempestade|enchente|greve|inondation|tempête|grève|Hochwasser|Unwetter|Streik|'
    r'alluvione|maltempo|sciopero|overstroming|staking|powódź|śnieżyca|strajk|fırtına|sel|태풍|폭우|폭설|파업|'
    r'banjir|badai|mogok|น้ำท่วม|พายุ|bão|lũ lụt|đình công|ribut',
    re.I,
)
SERVICE = re.compile(
    r'快递|物流|派送|配送|集配|配達|集荷|荷受け|宅配|郵便|荷物|お届け|parcel|deliver|shipping|entrega|encomenda|paquetería|'
    r'colis|livraison|La Poste|Colissimo|Chronopost|Mondial Relay|Relais Colis|logistique|Paketzustellung|Liefer|consegn|pacch|bezorg|pakket|dostaw|pacz|przesył|kargo|teslimat|'
    r'택배|배송|물류|pengiriman|kurir|จัดส่ง|พัสดุ|ขนส่ง|giao hàng|vận chuyển|penghantaran|bungkusan',
    re.I,
)
RECOVERY = re.compile(
    r'恢复派送|恢复配送|再開し(?:た|ました|て)|再開いたしま|再開しました|resumed|restored|se reanud|ont repris|wieder aufgenommen|'
    r'normale|ripresa|hervat|wznowion|normale döndü|정상화|kembali normal|กลับมาเปิด|khôi phục|pulih',
    re.I,
)
UNCERTAIN = re.compile(
    r'可能|预计|预警|尚未|未出现|未受影响|恐れ|おそれ|可能性|見込み|予定|発生していません|影響はありません|may\b|could\b|expected|forecast|'
    r'unaffected|no delays|no disruption|sin retrasos|aucun retard|keine Verzögerung|possibili ritardi|vermoedelijk|możliwe opóźnienia|'
    r'gecikme yaşanabilir|우려|diperkirakan|อาจล่าช้า|có thể chậm|dijangka',
    re.I,
)
DISRUPTION = re.compile(
    r'延[误遲迟]|停派|暂停派送|暂停揽收|遅れが生じ|遅延が発生|を停止し|delayed|were suspended|are suspended|suspendieron|atraso|'
    r'retards constatés|kam es zu Verzögerungen|ritard|vertraging|opóźnien|gecik|배송 지연|terlambat|ล่าช้า|chậm trễ|kelewatan',
    re.I,
)


_CONTRABAND_PARCEL_RE = re.compile(
    r'colis\s+(?:de\s+(?:cannabis|drogue|cocaïne|stupéfiants)|piégé|suspect)|大麻包裹|毒品包裹|可疑包裹',
    re.I,
)


def classify(row):
    """分类依据是可定位原句。缺正文、预测和恢复分别处理。"""
    body = row.get('article_body_excerpt') or row.get('body_excerpt') or ''
    restricted = row.get('article_body_fetch_status') == 'snippet' or row.get('content_access') in {'snippet', 'paywall', 'partial_paywall'}
    title = str(row.get('title_original') or row.get('title') or '')
    summary = str(row.get('summary') or '')
    text = str(body) if body and not restricted else ''
    if _CONTRABAND_PARCEL_RE.search(f'{title} {summary} {text}'):
        return None
    # 保留含有事件和配送动作的同一句；天气和包裹在两段偶然出现不能证明有关。
    hits = []
    previous_was_event = False
    for sent in filter(str.strip, re.split(r'(?<=[。！？!?])|(?<=\.)\s+|[\r\n]+', text)):
        explicit = bool(CAUSE.search(sent) and SERVICE.search(sent))
        followup = previous_was_event and SERVICE.search(sent) and (RECOVERY.search(sent) or UNCERTAIN.search(sent))
        previous_was_event = explicit
        if explicit or followup:
            state = ('待核实' if UNCERTAIN.search(sent) else '已恢复' if RECOVERY.search(sent)
                     else '报道提及延误或停运' if DISRUPTION.search(sent) else '待核实')
            hits.append((state, sent.strip()))
    if hits:
        states = {state for state, _ in hits}
        if len(states) == 1:
            return hits[0]
        return '多阶段或口径不一，待核实', ' / '.join(dict.fromkeys(sent for _, sent in hits))
    for excerpt in (title, summary):
        if CAUSE.search(excerpt) and SERVICE.search(excerpt):
            return '线索待核实', excerpt
    return None
