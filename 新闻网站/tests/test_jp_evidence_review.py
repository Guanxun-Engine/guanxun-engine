import anomaly_report as report
import metric_review
import survey_bridge
import platform_attribution as pa


def test_capacity_is_not_package_condition_or_tracking():
    fact = {'key_fact': '新设物流中心，出货能力达到35万件', 'role': 'main'}
    for name in ('包裹完好送达', '方便查看订单状态', '物流方便追踪'):
        card = metric_review.check_card(fact, [{'label': name}], '')
        assert card['role'] == 'background'
        assert '产能' in card['exclusion']


def test_review_reference_stays_internal():
    line = dict(kind='group', items=[dict(label='商品质量好',gap=2)],
                refs=[dict(text='待复核材料（待人工核对）',sources=[])],
                segments=[dict(text='商品质量好',style='bold'),dict(text='待复核材料',style='ref')])
    brief = report.align_evidence([dict(platform='Amazon',rich=[line])],'2026-08-03','2026-09-01')[0]
    assert '待复核' not in brief['attribution']
    assert brief['rich'][0]['review_refs'] == line['refs']
    assert not brief['rich'][0]['claim']


def test_drill_is_scoped_and_does_not_replace_voice():
    line = dict(kind='group',claim='受访者提到商品与展示相符',
                segments=[dict(text='质量',style='bold')])
    m = dict(q='C1_1',label='商品质量好',gap=2.2,drill=[
        ['D1_2d',200,'其他题',91],['D1_1d',20,'小样本',95]])
    pack = dict(brand='A',period='26Q3',metrics=[m])
    assert not survey_bridge.add_drill_context(line,pack,report._rebuild_line)
    m['drill'].append(['D1_1d',240,'图片与实物一致',73])
    assert survey_bridge.add_drill_context(line,pack,report._rebuild_line)
    assert not survey_bridge.add_drill_context(line,pack,report._rebuild_line)
    text = pa.brief_text([line])
    assert '受访者' in text and '73%' in text and 'n=240' in text
    assert '其他题' not in text and '小样本' not in text


def test_refund_and_security_are_not_delivery_evidence():
    reject = survey_bridge._off_topic
    assert reject({'text':'发货时间也并非总是准确','survey_qid':'C6_8'}, {'C6_8':3})
    assert reject({'text':'破损商品可以很快退款','survey_qid':'C6_3'}, {'C6_3':2})
    assert not reject({'text':'运输损坏的情况明显减少','survey_qid':'C6_3'}, {'C6_3':2})
    assert reject({'text':'警方通报账号被盗'}, {'H3_1':-2})
    assert not reject({'text':'警方通报账号被盗'}, {'C8_7':-2})
    assert not reject({'text':'推出限时促销','opposite':True}, {'C4_4':-2})


def test_segment_only_is_not_promoted_to_evidence():
    line = dict(kind='group',group_id='A',period='26Q1 → 26Q3',sign='down',evidence_status='missing',
                items=[dict(question_id='C4_1',gap=-2)],segments=[dict(text='价格',style='bold')])
    briefs = [dict(platform='B',rich=[line])]
    row = dict(group_id='A',period=line['period'],sign='down',qids=['C4_1'],
               columns=dict(segment=[[dict(text='女性用户的价格评分下滑6pt。')]]))
    deep = dict(platforms=[dict(platform='B',rows=[row])])
    stats = {}
    for _ in range(2):
        survey_bridge.finalize_briefs({},briefs,deep,stats,report._rebuild_line)
    assert briefs[0]['attribution'].count('女性用户') == 1
    assert stats['final_missing_groups'] == 1 and stats['descriptive_groups'] == 1


def test_hedge_removes_the_inference_not_the_qualifier():
    import report_focus as rf
    assert rf.client_copy('本期评分上涨。或与促销有关。') == '本期评分上涨。'
    assert rf.client_copy('推荐可能性下降。') == '推荐可能性下降。'
    cols = dict(performance=[rf.paragraph('价格（+2pt，方向性观察）')],
                quotes=[rf.paragraph('原声要点  可能更便宜'),rf.paragraph('[EX] 我觉得可能便宜了')],
                policy=[rf.paragraph('待补')])
    rf.polish_output([],dict(platforms=[dict(rows=[dict(columns=cols)])]),None,None)
    assert not cols['policy'] and rf.text(cols['performance'][0])=='价格（+2pt）'
    assert cols['quotes']==[rf.paragraph('[EX] 我觉得可能便宜了')]
