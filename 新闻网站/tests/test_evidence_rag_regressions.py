import unittest
from unittest.mock import patch
import evidence_rag as e
import anomaly_report as report

class EvidenceRegressions(unittest.TestCase):
    def test_long_and_short_paragraphs_survive(self):
        body = 'a' * 900 + ' IMPORTANT_TAIL\nShort.'
        chunks = e.split_article_paragraphs({'article_body_excerpt': body})
        self.assertTrue(any('IMPORTANT_TAIL' in p for p in chunks))
        self.assertIn('Short.', chunks)
        self.assertTrue(all(len(p) <= 360 for p in chunks))

    def test_conflict_and_quotes_do_not_prove_causality(self):
        self.assertEqual(e.grade_group_evidence([{'role': 'main'}, {'role': 'contradict'}], ['quote'])['status'], 'contradict')
        self.assertEqual(e.grade_group_evidence([], ['quote'])['status'], 'indirect')
        self.assertEqual(e.grade_group_evidence([{'role':'main','local_nli':[{'status':'unavailable'}]}], [])['status'], 'indirect')

    def test_label_follows_what_the_sentence_says(self):
        # 只有辅助材料：最多间接解释
        self.assertEqual(e.grade_group_evidence([{'role': 'support', 'local_nli': [{'status': 'aligned'}]}], [])['status'], 'indirect')
        r = e.reconcile_status
        # 只有本地小模型提示方向相反：不说成相反证据，按句子标间接
        self.assertEqual(r('indirect', '本地模型提示候选报道方向可能与观测变化相反，暂缺同向直接依据', []), 'indirect')
        self.assertEqual(r('indirect', '理论上可提升履约准确性，但只能算间接支持', ['待复核材料（归因说明的方向可能与指标变化相反（本地模型判断））']), 'indirect')
        self.assertEqual(r('indirect', '同期负面报道增多', ['相反证据：配送延误投诉']), 'contradict')
        self.assertEqual(r('direct', '同期报道与指标方向相反', []), 'contradict')
        # 主要证据自己写着“未直接说明”：不能标直接依据
        self.assertEqual(r('direct', '奖项投票提升发现新品感受', ['奖项 媒体'], ['奖项投票，未直接说明会影响消费者指标']), 'indirect')
        self.assertEqual(r('direct', '奖项投票提升发现新品感受', ['奖项 媒体'], ['平台上线奖项投票，新品曝光增加']), 'direct')
        self.assertEqual(r('direct', '暂缺可核对的解释材料，具体原因待核实', []), 'indirect')
        self.assertEqual(r('direct', '平台扩建仓库，配送更快', ['仓库扩建 官方']), 'direct')
        self.assertEqual(r('missing', '方向相反', []), 'missing')

    def test_fallback_preserves_unknown_and_target_passages(self):
        row = {'article_id':'N1','title':'Amazon news','published_at':'2026-07-01'}
        targets = [{'anomaly_id': a, 'brands':['Amazon'], 'items':[{'brand':'Amazon','label':'delivery','gap':-2}]} for a in ['P1','P2']]
        ranked = {a:[{'article_id':'N1','best_paragraph':text,'hybrid_score':3,'lexical_hits':2,'semantic_score':0.2,'brand_hit':True}] for a,text in [('P1','delivery delay'),('P2','refund backlog')]}
        with patch.object(e,'retrieve_and_rerank_paragraphs', return_value=ranked), patch.object(e.local_nli,'judge',return_value={'status':'unavailable'}) as judge:
            item = e.build_local_fallback_ai_items([row],targets)['N1']
        self.assertEqual([c.args[0] for c in judge.call_args_list], ['delivery delay','refund backlog'])
        self.assertEqual(item['geo_scope'], 'unknown')
        self.assertEqual(item['effective_date'], '')
        self.assertTrue(all(m['explains_direction'] is None and m['requires_review'] for m in item['matches']))
        cards, _ = report.build_cards([dict(row, _anomaly_article_id='N1')], {'N1':item}, {t['anomaly_id']:t for t in targets}, field_start=None, field_end=None)
        self.assertTrue(cards)
        self.assertTrue(all(c['role']=='review' for c in cards))

    def test_carrier_disruption_without_vectors_is_a_lead_only(self):
        sentence = '顺丰受暴雨影响暂停部分网点派送'
        self.assertEqual(e._delivery_pause_terms(sentence), ('暂停', '派送'))
        self.assertEqual(e._delivery_pause_terms('台风导致当地停止配送'), ('停止', '配送'))
        for text in ('暴雨预警', '暴雨可能导致暂停揽收', '暴雨期间并未暂停部分网点派送',
                     '暴雨期间暂停派送，现已恢复派送', '暴雨未致延误。其他城市因检修暂停派送',
                     '暴雨预警 ｜ 其他地区暂停部分网点派送', '快递公司暂停优惠活动，网点正常派送'):
            self.assertFalse(e._delivery_pause_terms(text), text)
        rows = [dict(_anomaly_article_id='N1', title=sentence, article_body_excerpt=sentence,
                     is_macro_clue=True, platform_label='行业', article_url='https://example.test/notice')]
        targets = [dict(anomaly_id='P1', brands=['Taobao'], directions=['logistics'],
                        items=[dict(brand='Taobao',question_id='D6_2',label='配送速度快',gap=-6)])]
        with patch.object(e.semantic_retrieval,'prepare',return_value=(None,'unavailable')), \
             patch.object(e.local_nli,'judge',return_value={'status':'brand_unknown'}):
            item = e.build_local_fallback_ai_items(rows,targets,country_code='cn')['N1']
        match, = item['matches']
        self.assertTrue(match['requires_review'])
        self.assertIsNone(match['explains_direction'])
        self.assertEqual(match['evidence_excerpt'],sentence)

    def test_prompt_receives_target_specific_passages(self):
        row = {'_anomaly_article_id':'N1','_rag_paragraphs_by_target':{'P1':'original passage','P2':'unrelated'}}
        messages = report.build_evidence_messages([row],[{'anomaly_id':'P1','title':'delivery'}],country_label='Japan',field_start='',field_end='')
        content = str(messages)
        self.assertIn('original passage', content)
        self.assertNotIn('unrelated', content)

    def test_noise_filter_and_grade_group_evidence_statuses(self):
        self.assertTrue(e.is_non_ecommerce_noise('GUT México为Mercado Libre开发优惠券获Cannes Lions银狮奖'))
        self.assertTrue(e.is_non_ecommerce_noise('在黑色星期五如何优惠购买电脑？彻底比较Amazon・乐天'))
        self.assertTrue(e.is_non_ecommerce_noise('在 Amazon 墨西哥可用不到 5 千比索购买的 5 款手机'))
        self.assertTrue(e.is_non_ecommerce_noise('Nikka威士忌「Single Malt Yoichi」在Amazon上从“6405日元”起'))
        self.assertTrue(e.is_non_ecommerce_noise('东北乐天金鹰棒球赛活动报道', ['Rakuten']))
        self.assertFalse(e.is_non_ecommerce_noise('Prime Day 2026携数百万独家优惠登陆墨西哥', ['Amazon']))

        direct_grade = e.grade_group_evidence([{'role': 'main', 'local_nli': [{'status': 'aligned'}]}], [])
        self.assertEqual(direct_grade['status'], 'direct')

        opp_review = e.grade_group_evidence(
            [{'role': 'review', 'role_reason': '本地方向核查：方向相反', 'local_nli': [{'status': 'opposite'}]}],
            [],
        )
        self.assertEqual(opp_review['status'], 'indirect')
        self.assertIn('方向相反', opp_review['missing_hint'])
