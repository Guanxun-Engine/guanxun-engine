import io
import zipfile
import research_plan as plan


def item(key, brand, label, gap):
    return dict(id=key, brand=brand, label=label, gap=gap, dimension=label,
                horizon='current', question='C1_' + key)


def test_focus_binds_direction_to_brand():
    rows = [item('1','TikTok Shop','物流配送',-3), item('2','Shopee','售后服务',2),
            item('3','Amazon','物流配送',-3), item('4','Shopee','物流配送',-3)]
    assert plan.focus_matches('TTS物流下降，Shopee退款改善', rows)['ids'] == ['1','2']
    assert plan.focus_matches('C1_3',rows)['ids'] == ['3']
    assert not plan.focus_matches('日本天气如何',rows)['ids']


def test_history_separates_market_and_direction():
    data = io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        z.writestr('word/document.xml','<document><body><p><t>✅BR summary</t></p><tbl><tr><tc><t>平台</t></tc><tc><t>归因</t></tc></tr><tr><tc><t>TTS</t></tc><tc><p><t>[-] 配送速度：历史样本</t></p></tc></tr></tbl></body></document>')
    cases = plan.read_reference(data.getvalue(),'BR MX 26Q3.docx')
    rows = [item('1','TikTok Shop','物流配送',-3)]
    assert len(plan.retrieve(cases,rows,'br')) == 1
    assert not plan.retrieve(cases,rows,'mx')
    rows[0]['gap'] = 1
    assert not plan.retrieve(cases,rows,'br')


def test_structure_change_reconciles_to_observed_total():
    from deep_dive import decompose_nps
    tab = dict(base={'Total':[1000,1000],'new':[200,320],'old':[800,680]},
               nps={'Total':[48.6,45.56],'new':[35,34],'old':[52,51]},
               segments=[dict(group='新老客',key=k,label=k) for k in ('new','old')])
    effect, = decompose_nps(tab)
    assert effect['mix'] == -2.04 and effect['within'] == -1 and effect['residual'] == 0
    tab['base']['new'][1] = 300
    assert not decompose_nps(tab)


def test_past_content_never_enters_prompt():
    cases = [dict(brand='TTS', market='br', text='[-] 配送：历史机密信息')]
    hint = plan.style_guidance(dict(country_code='br', writing_cases=cases),'TikTok Shop')
    assert hint and '历史机密信息' not in hint

