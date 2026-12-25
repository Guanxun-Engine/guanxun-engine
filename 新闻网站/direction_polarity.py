"""判断一句中文归因说明（mechanism / claim）说的是让指标变好（up）还是变差（down）。

做法：按逗号、句号切成小句，每个小句里找“动作 + 对象”。
动作分“增加类”（提升、推出、增设、上调……）和“减少类”（降低、取消、缩减、缓解、打击……），
对象分“好东西”（补贴、积分、信任、速度……）和“坏东西”（运费、门槛、投诉、风险、假货……）。
增加好东西、减少坏东西 = 变好；减少好东西、增加坏东西 = 变差。
“对……的信心”这种结构，对象取最后一个名词（中心语）；“风险的感知”这种，感知跟着前面的名词走。
另外有一些单独出现就能看出方向的词（更方便、放心 / 怀疑、误配、有害……）。
假设句、对冲句返回空串；“支持/解释……下降”“与……下降方向一致”这类结论句优先。
小句之间方向打架时，只有一边明显占多数才给方向，否则返回空串。
"""
from __future__ import annotations

import re

_P = r'[，。；,;！？!?\n]'          # 小句分隔

# 好东西：增加它让指标变好
_GOOD = '''
价格与促销 价格促销 价格竞争力 价格优势 价格吸引力 性价比 竞争力 优势 吸引力 补贴 免运费券 免运费 免运 免邮 包邮 积分 返还 返点 返现 优惠券 优惠 折扣力度 折扣 福利 权益
便利性 便利 便捷 低价 商品质量 商品品质 速度 效率 信任 信心 可信度 可信感 可信 真实性 真实感 满意度 满意 好感 体验 质量 品质 品控 合规 安全 保障 服务 选择 供给 内容 看点 互动
站点 网点 运力 仓库 退货仓 仓储 配送网络 覆盖 评价 口碑 意愿 参与 稳定性 可靠性 可靠感 可靠 透明度 透明 曝光度 曝光 新品 品类 商品供给 兴趣 动机 热度 活跃度 多样性 丰富度
感知 感受 印象 质检 检验 核验 审核 把控 时段 功能 灵活性 停留时间 观看时长 使用时长 保税仓 物流中心 配送中心 更新 创作者 独家内容 自提点 网络 优惠券 券
'''.split()
# 坏东西：增加它让指标变差。价格、运费这类后面紧跟“感知/竞争力/合理”时是修饰语，不算坏东西
_BAD = '''
免运费门槛 免运门槛 包邮门槛 门槛 成本 费用 手续费 关税 税负 税费 负担 时间 时长 等待 延误 延迟 投诉 风险 隐患 担忧 疑虑 顾虑 不满 不信任 怀疑 压力
问题商品 问题 劣质品 劣质 假货 仿冒品 仿冒 违规商家 违规 盗窃 被盗 盗难 丢件 误配 破损 损坏 有害物质 有害 危险物品 危险 纠纷 欺诈 诈骗 缺货 争议 负面
下滑感知 下降感知 下滑 下降 走弱 回落 恶化 同质化 模板化 不合格 货不对板 广告 周期 刷单 刷评 造假 夸大宣传 夸大 虚构 假象 差评 差距 短缺 天数 步骤 繁琐 麻烦 缩水 不准 限制 人手不足 不足 买错 错发 漏发
'''.split()
_PRICE_WORDS = ['运费', '售价', '价格', '到手价']
_PERCEPTION = {'感知', '感受', '印象'}
_INC = '''
提升 提高 增强 强化 加强 改善 优化 增加 增多 扩大 扩充 扩建 增设 新增 设立 开设 启用 上调 推高 抬高 抬升 加快 加速 丰富 推出 上线 导入 引入 提供 带来 带动 上升 变大 变多 升高 加剧 放大 加深 激化 引发 引起 支撑 延长 变长 出现 激增 征收 加征 开征
'''.split()
_DEC = '''
降低 下降 下滑 减少 减弱 削弱 下调 缩减 削减 压缩 取消 终止 停止 暂停 撤销 撤回 收窄 缩短 变小 变少 打击 下架 处罚 整治 缓解 消除 杜绝 拉低 压低 压制 收紧 不再 避免 防止 遏制 走弱 回落 损害 拖累 打压 收缩 封禁 关停 叫停 限制 放宽 解除 废除 关闭 撤掉
'''.split()
# 单独出现就能看出方向的词
_UP_WORDS = re.compile(r'翻倍|全额赔付|可赔付|赔偿保障|确保[^，。；]{0,6}正品|有帮助|更便宜|更低价|到手价更低|价格更低|即时|实时|更从容|更有说服力|正品保障|更容易了解|讲解专业|自由选择|可以选择|允许用户[^，。；]{0,6}选择|(?:更|变得|越来越)(?:简单|简便|顺畅|流畅|及时|清晰|准确|透明|安全|省事)|提速|(?:流程|步骤|手续)[^，。；]{0,4}(?:简化|精简)|(?:简化|精简)(?:了)?(?:流程|步骤|手续|操作)|简化到|简化为|一站式|更有保障|有保障|时效(?:提升|缩短|加快|改善)|缩短[^，。；]{0,6}时效|更方便|更便利|更可信|更放心|放心|省心|安心|更有吸引力|更具吸引力|更有看点|更容易(?:享受|发现|找到|买到|获得|退货|下单)|更快|更稳定|更灵活|更真实|更严|更有竞争力|更具竞争力|更实惠|更划算|实惠|划算|降价|让利|大促|高折扣|[一二三四五六七八九]折|折扣活动')
_DOWN_WORDS = re.compile(r'罢工|积压|收不到|迟迟|被扣|被拒|态度差|买错|投诉[^，。；]{0,8}(?:扩散|增多|增加|集中)|不及去年|不及往年|反感|催单|答非所问|多次转人工|拿走|走低|超标|措施命令|行政处分|改到次日|(?:更|变得|越来越|较)(?:繁琐|麻烦|复杂|困难|模糊|混乱)|无法接通|难以联系|顾虑|疑虑|不安|泄露|盗刷|联系不上|缩水|短缺|虚构|假象|差评|不准|限期|不如往年|不如以往|收费|额外支付|夸大|造假|刷单|虚标|点名|延迟|同质化|难以发现|难以找到|难被|时效(?:延长|变慢|下降|拉长)|怀疑|担心|担忧|质疑|不信任|不满|争议|更难|变慢|变差|停运|停派|延误|误配|盗窃|被盗|盗难|丢件|假货|仿冒|有害|危险物品|欺诈|被指|被曝|被拍到|被批|召回|涨价|加税|承压|受损|负面|不再有优势|敏感')
# 没有对象时也能看出方向的动作
_BARE_UP = {'提升', '改善', '增强', '提高', '优化', '丰富', '强化', '加强', '带动', '支撑', '抬升'}
_BARE_DOWN = {'削弱', '损害', '拉低', '压低', '打压', '拖累', '压制', '限制'}
# “被盗的情况”“夸大宣传的比例”：后面是这类量词名词时，前面的词仍是对象
_CONTAINER = re.compile(r'的(?:情况|比例|现象|数量|次数|频率|概率|可能|程度|比重|问题|发生率|占比)')
_BARE_WEIGHT = 0.5   # 没有对象的动作（“加强”“限制”）只算半分
# 这些动作后面没有对象时，前面的名词是起因（主语），不是被改变的东西：“误配会削弱……”
_TRANSITIVE_ONLY = set('削弱 损害 拉低 压低 压制 打压 拖累 打击 强化 加强 增强 推出 提供 导入 引入 设立 开设 增设 带来 带动 引发 取消 终止 停止 暂停 撤销 下架 处罚 整治 杜绝 避免 防止 遏制 消除 不再 提升 改善 优化 丰富 支撑 抬升'.split())
# “不利于 X”“妨碍 X”：把后面这段的方向反过来
_HARMFUL = re.compile(r'不利于|有损于?|妨碍|阻碍|抑制')
# “X 促使/倒逼平台 Y”：结果是 Y，只看后半段
_CAUSES = re.compile(r'促使|倒逼|迫使|推动平台')
# 价格、运费只有和“涨/降”这类数量动作搭配时才看方向；“改善到手价”“提供价格历史”不算涨价
_QUANTITY_OPS = set('延长 变长 激增 收缩 提高 增加 增多 上调 推高 抬高 抬升 上升 升高 降低 下降 下滑 减少 下调 压低 拉低 削减 缩减 回落'.split())

_CONCESSION = re.compile(r'(?:虽然|虽|尽管)[^。；]*?(?:但是|但|然而|不过|却)|^[^。；]*[，,](?:但是|但|然而)(?!也|同时|亦|又)(?=[^。；]{4})')
_HYPOTHETICAL = re.compile(r'若|如果|一旦|假如|倘若|预计(?!送达|到达|到货|配送|延迟|延误|交付)|预测|有望|未来可能|计划(?:于|在)?(?:明年|下月|下季度|年内)|拟于')
_HEDGE = re.compile(
    r'(?:不能|无法|难以|不一定|未必|不足以)(?:能|会)?(?:直接|完全|充分|明确)?(?:提升|改善|增强|提高|缓解|解释|支持|说明|对应|证明|作为)|'
    r'未涉及|并不相关|没有直接关系|无直接关系|(?:并未|未|没有|不)(?:直接)?(?:说明|写明|体现|证明)|并非|不够直接|证据较弱|仅为间接|需要[^，。；]{0,16}证据')
# 明说“不能直接解释”“机制不完全一致”的，整句都不当方向依据（先于下面的否定子句剥离）
_HEDGE_DIRECT = re.compile(r'不涉及|没有涉及|未涉及|只是间接|间接背景|只是背景|(?:不能|无法|难以|难)直接|不足以|仅为间接|只能作为|不完全一致|不完全吻合|不完全对应')
_NEGATED_CONCLUSION = re.compile(r'(?:而非|而不是|并非|不是|不能|难以|无法|并未|不)(?:直接)?(?:支持|解释|对应|符合)[^，。；]{0,36}')
_CONC_DOWN = re.compile(r'(?:支持|解释|对应|符合)[^，。；]{0,24}(?:下降|下滑|回落|走弱|减弱|偏低)')
_CONC_UP = re.compile(r'(?:支持|解释|对应|符合)[^，。；]{0,24}(?:上升|提升|改善|走强|回升|上行)')
_AGAINST = re.compile(r'不符合|相反|不一致|背离')
_WITH = r'与[^，。；]{{0,30}}(?:{0})[^，。；]{{0,8}}(?:{1})'
_DOWN_TERMS, _UP_TERMS = '下降|下滑|回落|走弱|减弱', '上升|提升|改善|走强|增强|上行'
_WITH_RULES = [
    (re.compile(_WITH.format(_DOWN_TERMS, '不一致|相反|背离|反向')), 'up'),
    (re.compile(_WITH.format(_UP_TERMS, '不一致|相反|背离|反向')), 'down'),
    (re.compile(_WITH.format(_DOWN_TERMS, '一致|吻合|相符')), 'down'),
    (re.compile(_WITH.format(_UP_TERMS, '一致|吻合|相符')), 'up'),
]
_RIVAL = re.compile(r'竞争对手|竞品|对手')
_SWITCH = re.compile(r'转向|流向|分流|转投')
_NEGATOR = re.compile(r'(?:并未|未能|没能|没有|未)$')

_OBJ_SIGN = {**{w: 1 for w in _GOOD}, **{w: -1 for w in _BAD}}
_OBJ_RE = re.compile(
    '虚假[^，。；、]{0,4}|'
    + '|'.join(re.escape(w) + r'(?![^，。；、]{0,3}(?:感知|感受|竞争力|吸引力|优势|合理|满意|稳定|透明))' for w in _PRICE_WORDS) + '|'
    + '|'.join(map(re.escape, sorted(_OBJ_SIGN, key=len, reverse=True))))
_INC_RE = re.compile('|'.join(map(re.escape, sorted(_INC, key=len, reverse=True))))
_DEC_RE = re.compile('|'.join(map(re.escape, sorted(_DEC, key=len, reverse=True))))


def _obj_sign(word: str) -> int:
    if word.startswith('虚假') or word in _PRICE_WORDS:
        return -1
    return _OBJ_SIGN[word]


def _overlaps(a, b, spans):
    return any(a < e and s < b for s, e in spans)


def _clause_score(clause: str) -> float:
    m = _CAUSES.search(clause)
    if m:
        return _clause_score(clause[m.end():])
    m = _HARMFUL.search(clause)
    if m:
        rest = _clause_score(clause[m.end():])
        return _clause_score(clause[:m.start()]) + (-rest if rest else -1)
    ops = []
    for pat, sign in ((_DEC_RE, -1), (_INC_RE, 1)):
        for m in pat.finditer(clause):
            # “的下滑/的下降”是名词（坏东西），不是动作
            if m.group() in {'下滑', '下降', '走弱', '回落'} and clause[max(0, m.start() - 1):m.start()] == '的':
                continue
            if _overlaps(m.start(), m.end(), [(s, e) for s, e, _, _ in ops]):
                continue
            if m.group() == '限制' and re.search(r'(?:取消|解除|放宽|撤销|废除)[^，。；]{0,12}$', clause[:m.start()]):
                continue
            ops.append((m.start(), m.end(), sign, m.group()))
    ops.sort()
    op_spans = [(s, e) for s, e, _, _ in ops]
    objs = [(m.start(), m.end(), _obj_sign(m.group()), m.group()) for m in _OBJ_RE.finditer(clause)
            if not _overlaps(m.start(), m.end(), op_spans)]
    used, score = [], 0
    for i, (s, e, op_sign, word) in enumerate(ops):
        nxt = ops[i + 1][0] if i + 1 < len(ops) else len(clause)
        prev = ops[i - 1][1] if i else 0
        allowed = [o for o in objs if word in _QUANTITY_OPS or o[3] not in _PRICE_WORDS]
        after = [o for o in allowed if o[0] >= e and o[1] <= min(nxt, e + 24)]
        # 动作在对象后面（“运费上调”“门槛由3000日元提高到5000日元”）：数量动作可以隔几个字
        reach = 12 if word in _QUANTITY_OPS else 4
        before = [] if word in _TRANSITIVE_ONLY else [o for o in allowed if o[1] <= s and o[1] >= max(prev, s - reach)]
        obj = after[-1] if after else (before[-1] if before else None)   # 中心语在后；动作在后时取最近的
        tail = clause[obj[1]:min(nxt, e + 24)] if obj else ''
        if obj and after and obj is after[-1] and re.search(r'的[一-鿿]{2,}', tail) and not _CONTAINER.match(tail):
            obj = None   # “加强对低价包裹的抽查”：低价只是修饰语，真正的对象不在词表里
        sign = 0
        if obj:
            obj_sign = obj[2]
            if obj[3] in _PERCEPTION:
                # “风险的感知”“可信度的下滑感知”：感知跟着紧挨着的名词走
                near = [o for o in after if o is not obj and 0 <= obj[0] - o[1] <= 1]
                if near:
                    obj_sign = near[-1][2]
            sign = op_sign * obj_sign
            if word in {'引发', '引起', '激化', '出现'} and obj_sign > 0:
                sign = 0   # “引发合规讨论”：引发的是讨论，不是让合规变多
            used.append(obj[:2])
        elif word in _BARE_UP:
            sign = _BARE_WEIGHT
        elif word in _BARE_DOWN:
            sign = -_BARE_WEIGHT
        if sign and _NEGATOR.search(clause[max(0, s - 3):s]):
            sign = -sign
        score += sign
    taken = op_spans + used
    for m in _UP_WORDS.finditer(clause):
        if not _overlaps(m.start(), m.end(), taken):
            score += -1 if clause[max(0, m.start() - 1):m.start()] in {'不', '没'} else 1   # “不放心”
    for m in _DOWN_WORDS.finditer(clause):
        if not _overlaps(m.start(), m.end(), taken):
            score -= 1
    return score


def polarity_score(text: str) -> tuple[str, float]:
    """返回 (方向, 把握)。方向为 up / down / ''；把握是各小句得分之和的绝对值，越大越确定。"""
    direction, confidence, _ = _judge(text)
    return direction, confidence


def polarity_detail(text: str) -> tuple[str, str]:
    """返回 (方向, 原因)。方向为空时，原因区分：hedge（对冲、假设、转向，不该给方向）、
    mixed（小句方向打架）、no_signal（词表里没有能看出方向的词，可以交给别的判断）。"""
    direction, _, why = _judge(text)
    return direction, why


def _judge(text: str) -> tuple[str, float, str]:
    text = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not text:
        return '', 0, 'no_signal'
    if _HEDGE_DIRECT.search(text):
        return '', 0, 'hedge'
    stripped = _NEGATED_CONCLUSION.sub(' ', text)
    if _HEDGE.search(stripped) or _HYPOTHETICAL.search(stripped) or _SWITCH.search(stripped):
        return '', 0, 'hedge'
    for pattern, result in _WITH_RULES:
        if pattern.search(stripped):
            return result, 2, ''
    down, up = bool(_CONC_DOWN.search(stripped)), bool(_CONC_UP.search(stripped))
    if down != up:
        concluded = 'down' if down else 'up'
        if _AGAINST.search(text):
            concluded = 'up' if concluded == 'down' else 'down'
        return concluded, 2, ''
    m = _CONCESSION.search(stripped)
    if m:
        stripped = stripped[m.end():]
    scores = [_clause_score(c) for c in re.split(_P, stripped) if c.strip() and not _RIVAL.search(c)]
    nonzero = [s for s in scores if s]
    # 只有“加强”“限制”这类无对象动作的小句，在别的小句有明确方向时不参与表决
    if any(abs(x) >= 1 for x in nonzero):
        nonzero = [x for x in nonzero if abs(x) >= 1]
    if not nonzero:
        return '', 0, 'no_signal'
    total = sum(nonzero)
    if all(s > 0 for s in nonzero) or all(s < 0 for s in nonzero):
        return ('up' if total > 0 else 'down'), abs(total), ''
    # 小句之间方向打架：一边明显占多数（差 2 分以上）才给方向，把握记 1；否则不猜
    if abs(total) >= 2:
        return ('up' if total > 0 else 'down'), 1, ''
    return '', 0, 'mixed'


def polarity(text: str) -> str:
    return polarity_score(text)[0]
