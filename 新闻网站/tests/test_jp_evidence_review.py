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


def test_scoped_drill_and_shipping():
    tab = dict(drilldowns=[dict(qid='D6_3d',polarity='positive',n_curr=200,items=[
        dict(label='仅限Instagram用户：包装完好',curr=90),dict(label='外包装扎实',curr=42)])])
    group = dict(platform='Amazon', group_id='G', items=[
        dict(question_id='C6_3',gap=2,label='包裹完好送达')])
    pack = survey_bridge.context(group,{},'japan','26Q3',tab)
    assert pack['metrics'][0]['drill']==[['D6_3d',200,'外包装扎实',42]]
    assert len(tab['drilldowns'][0]['items'])==2
    card = dict(role='main',key_fact='Amazon新增物流中心，次日达覆盖全国')
    result = metric_review.check_card(card,group['items']+[dict(question_id='C6_1',label='送货速度快')],'Amazon')
    assert result['role']=='main' and result['matched_qids']==['C6_1']
    for fact in ('Amazon发布新版本，SHEIN发放运费券','Rakuten发放运费券'):
        checked=metric_review.check_card(dict(role='main',key_fact=fact),[dict(label='运费券充足',question_id='C4_8')],'Amazon')
        assert checked['role']=='background'


def test_no_inference_from_denials_or_refund():
    line=dict(group_id='G',kind='group',items=[dict(question_id='C6_3',gap=-4)],segment='Total',
              horizon='current',evidence_status='missing',claim='',refs=[])
    stats={}
    survey_bridge.finalize_briefs(dict(country_code='japan',audit_survey=True),
        [dict(platform='Amazon',rich=[line])],{},stats,report._rebuild_line)
    assert stats['final_missing_groups']==1 and not line['claim']
    for phrase in ('破损没有减少','破损的商品退款时间少了一半','包裹经常破损'):
        assert not survey_bridge.allowed_detail_voice(dict(zh=phrase),{'C6_3':4},[])


def test_rejection_precedes_details_and_preserves_editor_history():
    line=dict(kind='group',group_id='G',items=[dict(question_id='C6_3',gap=4)],evidence_status='indirect',
              refs=[dict(text='包裹经常破损',survey_qid='C6_3')],claim='包装保护更可靠',
              segments=[dict(text='完好',style='bold'),dict(text='：包装保护更可靠')])
    briefs=[dict(platform='Amazon',rich=[line])]
    stats={}
    survey_bridge.finalize_briefs({},briefs,None,stats,report._rebuild_line)
    assert not line['refs'] and line['review_refs'] and stats['final_missing_groups']==1
    assert '包装保护更可靠' not in briefs[0]['attribution']
    assert line['prior_claim']=='包装保护更可靠'


def test_coupon_actor_must_match_in_fact_and_excerpt():
    items=[dict(label='运费券充足',question_id='C4_8')]
    for fact,excerpt in [('SHEIN发放运费券，挑战Amazon',''),('Amazon发布新版本','SHEIN发放运费券')]:
        card=metric_review.check_card(dict(role='main',key_fact=fact,evidence_excerpt=excerpt),items,'Amazon')
        assert card['role']=='background' and not card['matched_qids']
    assert metric_review.check_card(dict(role='main',key_fact='Amazon发放运费券'),items,'Amazon')['matched_qids']==['C4_8']


def test_scoped_voice_records():
    item=dict(brand='Amazon',text='送货速度更快，次日收到包裹',qid='E4A')
    def index(waves,**kw):
        return survey_bridge.index_items(dict(items=[dict(item,**kw)],country_code='JP',data_waves=waves),'japan','26Q3')
    assert index(['26Q3'])
    assert not index(['26Q1']) and not index(['26Q1','26Q3'])
    assert not index(['26Q3'],country_code='US',interview_date='2026-08-09')


def test_drill_filter_before_ranking_in_all_periods(monkeypatch):
    import deep_dive as dd
    tab=dict(brands=dict(Amazon=dict(drilldowns=[dict(items=[
        dict(label='仅限Instagram用户：包装完好',curr=90),dict(label='外包装扎实',curr=42)])])))
    seen=[]
    def capture(book,rows):
        seen.append(book['brands']['Amazon']['drilldowns'][0]['items'])
        return None,[]
    monkeypatch.setattr(dd,'drop_stale_brands',capture)
    for prev in ('26Q1','26Q2'):
        monkeypatch.setattr(dd,'total_rows',lambda run: {'Amazon':{'C6_3':dict(prev_period=prev,curr_period='26Q3',prev=40,curr=44)}})
        dd.build(dict(country_code='japan'),[],tabbook=tab)
    assert seen==[[dict(label='外包装扎实',curr=42)]]*2
    assert len(tab['brands']['Amazon']['drilldowns'][0]['items'])==2


def test_intact_is_not_damage():
    check=survey_bridge.allowed_detail_voice
    for voice in (dict(text='My parcel was not damaged.'),dict(zh='包裹没有破损，包装保护得很好。')):
        assert not check(voice,{'C6_3':-4},[])
        assert check(voice,{'C6_3':4},[])
    assert check(dict(zh='运输损坏的情况明显减少'),{'C6_3':4},[])


def test_mixed_quote_does_not_reintroduce_rejected_text():
    voice=dict(zh='我很喜欢次日达。包裹经常破损，这次也是。',matched_metrics=[dict(qid='C6_1'),dict(qid='C6_3')])
    gaps={'C6_1':4,'C6_3':4}
    assert not survey_bridge.allowed_detail_voice(voice,gaps,[])
    voice['matched_metrics']=voice['matched_metrics'][:1]
    assert not survey_bridge.allowed_detail_voice(voice,gaps,['原声 C6_3｜E4A 包裹经常破损'])


def test_never_cut_a_qualifier_or_product_noun():
    import report_focus as rf
    for s in ('配送上升，与促销方向一致。','受访者提到，看起来商品更便宜。'):
        assert rf.client_copy(s)==''
    assert rf.client_copy('货物破损，说明书缺失')=='货物破损，说明书缺失'
