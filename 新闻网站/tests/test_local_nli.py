"""Run the real CPU classifier through the report pipeline using a deterministic API fixture."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import anomaly_report as report
import kpi_anomaly
import local_nli
import platform_attribution


def sample_report(folder):
    path = folder / 'cs.csv'
    path.write_text('品牌,题号,指标名,上期,本期,上期样本量,本期样本量,CS反馈\n'
                    'Amazon,C6_1,配送速度快,42,42.2,500,500,请解释', encoding='utf-8-sig')
    run = kpi_anomaly.analyze_kpi_file(path).to_dict()
    run.update(country_code='japan', country_label='日本', field_start='2026-10-01', field_end='2026-10-31')
    run['cs_focus'] = platform_attribution.initial_focus(run)
    scenarios = [
        ('时效提升', '日本站将平均配送时长从三天缩短至一天，消费者更快收到订单。'),
        ('运输中断', '配送因为洪水中断，消费者收到订单的时间比以前更长了。'),
        ('季度业绩', '平台发布季度财报，广告收入同比增长。'),
        ('日本語配達遅延', 'Amazonは配送が以前より遅くなったと発表した。'),
        ('仅有标题', ''),
        ('期后实施', '平台宣布下月起将推出更快的配送服务。'),
    ]
    rows = [dict(platform_label='Amazon', title='Amazon '+name, country_code='japan', source_country_guess='JP',
                 article_body_excerpt=body, article_url=f'https://example.org/test/{i}', source_name='测试材料',
                 published_at='2026-10-15') for i, (name, body) in enumerate(scenarios)]

    def api_fixture(messages):
        data = json.loads(messages[1]['content'])
        target = next(a for a in data['anomalies'] if 'CS指定' in a['title'])
        return {'items': [dict(article_id=a['article_id'], event_date='2026-10-15',
                               effective_date='2026-11-15' if '期后' in a['title'] else '2026-10-15',
                               geo_scope='national', key_fact=a['title'], matches=[dict(anomaly_id=target['anomaly_id'],sentence_id=next(iter(a['sentences']),''),
                               explains_direction=True, mechanism='候选解释 ' + a['title'],
                               scores=dict.fromkeys(report.SCORE_KEYS, 2))]) for a in data['articles']]}

    with patch.object(report, 'ANOMALY_REPORT_OUTPUT_DIR', folder):
        return report.generate_anomaly_report(rows, run, country_code='japan', api_settings={}, hydrate_article_body=False,
                                              call_api=api_fixture)


@unittest.skipUnless((local_nli.MODEL_DIR / 'model_quantized.onnx').exists(), 'local model not installed')
class LocalNliReportTest(unittest.TestCase):
    def test_cs_selected_small_change(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            result = sample_report(Path(folder))
            payload = json.loads(result.json_output_path.read_text('utf-8'))
            checks = {c['title']: c['local_nli'][0]['status'] for c in payload['attribution_evidence']}
            self.assertEqual(checks['Amazon 时效提升'], 'aligned')
            self.assertEqual(checks['Amazon 运输中断'], 'opposite')
            self.assertEqual(checks['Amazon 季度业绩'], 'unclear')
            self.assertEqual(checks['Amazon 日本語配達遅延'], 'opposite')
            self.assertEqual(checks['Amazon 仅有标题'], 'no_body')
            self.assertNotIn('Amazon 期后实施', checks)
            brief = result.platform_briefs[0]['attribution']
            focus_notes = [line.get('focus_note') for line in result.platform_briefs[0]['rich'] if line['kind'] == 'group']
            self.assertIn('CS指定 · 未达95%显著', focus_notes)
            self.assertNotIn('CS指定', brief)
            self.assertIn('候选解释 Amazon 时效提升', brief)
            self.assertNotIn('候选解释 Amazon 运输中断', brief)
            book = load_workbook(result.excel_output_path, read_only=True)
            try:
                self.assertEqual(book['本地方向核查'].max_row, 6)
            finally:
                book.close()

    def test_sign_and_flat(self):
        body = '配送因为洪水中断，消费者收到订单的时间比以前更长了。'
        self.assertEqual(local_nli.judge(body, '配送速度快', 'Amazon', -0.2)['status'], 'aligned')
        self.assertEqual(local_nli.judge(body, '配送速度快', 'Amazon', 0)['status'], 'flat')

    def test_factual_domain_polarity_and_tsv_benchmark(self):
        import csv
        tsv_path = Path(__file__).with_name('nli_domain_cases.tsv')
        with tsv_path.open(encoding='utf-8-sig') as fh:
            rows = list(csv.DictReader(fh, delimiter='\t'))
        for split in ('fit', 'test'):
            sub = [r for r in rows if r['split'] == split]
            passed = sum(1 for r in sub if local_nli.judge(r['text'], r['metric'], '平台', 1.0)['status'] == r['label'])
            self.assertEqual(passed, len(sub), f'{split} regression: {passed}/{len(sub)}')

        harmful = (
            '报道称SHEIN和Temu在全球多国被检出有害物质，影响日本消费者信任。\n'
            '世界各国で基準値超えの有害物質検出相次ぐ。'
        )
        self.assertEqual(local_nli.judge(harmful, '商品质量好', 'SHEIN', -5.4)['status'], 'aligned')
        lab = 'Temu在物流外包仓库内导入商品检验室，销售前加强安全检查。'
        self.assertEqual(local_nli.judge(lab, '商品质量好', 'TEMU', -4.8)['status'], 'opposite')
        refund_slow = 'The time taken to credit a refund to the buyer has increased.'
        self.assertEqual(local_nli.judge(refund_slow, '退款到账快', 'Amazon', 1.0)['status'], 'opposite')
        robot_ok = '楽天グループは「楽天無人配送」を発表し、自動配送ロボットの累計配送数が1万件を突破した。'
        self.assertEqual(local_nli.judge(robot_ok, '配送可靠', 'Rakuten', -2.0)['status'], 'opposite')
        seller_cost = 'Mercado Libre提高卖家成本，并在消费下滑之际加大压力 Mercado Libre sube los costos a vendedores'
        self.assertEqual(local_nli.judge(seller_cost, '商品/卖家搜索便捷', 'Mercado Libre', 2.0)['status'], 'unclear')

    def test_review_cards_uses_translated_fields_and_updates_review_reason(self):
        card = dict(article_id='n', anomaly_id='p', role='review', role_label='待复核',
                    role_reason='本地检索候选：方向初判一致（日期与地域仍待核实）',
                    key_fact='Temu在物流外包仓库内导入商品检验室')
        rows = {'n': {'title_display_zh': 'Temu加强入库安全检查',
                      'summary_translated': 'Temu宣布在日本物流外包仓库内正式导入自营商品检验室，全面加强对跨境商品上架前的安全检测、服装日用品合规审核与品质管控。'}}
        target = {'p': {'items': [dict(brand='TEMU', question_id='C3', label='商品质量好', gap=-4.0)]}}
        local_nli.review_cards([card], rows, target, lambda row, brand: True, 'japan')
        self.assertEqual(card['local_nli'][0]['status'], 'opposite')
        self.assertIn('方向相反', card['role_reason'])

class ShippingTermsTest(unittest.TestCase):
    offer = ('Amazonは米国時間11月5日、米国のプライム会員が同社のアプリやウェブサイトから'
             '直接「Uber Eats」に25ドル以上の注文をすると、配達料が無料になると発表した。')

    def test_market_and_eligibility_survive_report_review(self):
        for country, status, role in [('japan', 'other_market', 'background'), ('us', 'limited_offer', 'review')]:
            card = dict(article_id='n', anomaly_id='p', role='main', role_label='主要证据')
            rows = {'n': {'article_body_excerpt': self.offer}}
            target = {'p': {'items': [dict(brand='Amazon', question_id='C5', label='运费价格有竞争力', gap=0.2)]}}
            local_nli.review_cards([card], rows, target, lambda row, brand: True, country)
            check, = card['local_nli']
            self.assertEqual((check['status'], card['role']), (status, role))
            self.assertEqual(check['scope_quote'], self.offer)
            # 装了本地模型才带蕴含分；模型缺失时适用范围规则照常给出状态（issue #7）
            if (local_nli.MODEL_DIR / 'model_quantized.onnx').exists():
                self.assertIn('up_score', check)
            self.assertEqual(check['offer_market'], 'us')

    def test_scope_and_cancellation_controls(self):
        cases = [
            ('会员单笔满99元包邮。', 'limited_offer'),
            ('U.S. Prime members get free delivery on orders over $25.', 'other_market'),
            ('米国時間11月5日、会員の注文は配達料が無料になる。', 'limited_offer'),
            ('会员满99元包邮。\n这一优惠已取消。', 'terms_review'),
            ('Prime members are no longer eligible for free delivery.', 'terms_review'),
            ('平台宣布物流收入增长。', None),
        ]
        for body, status in cases:
            with self.subTest(body=body):
                r = local_nli.scoped_shipping_offer(body, '运费价格有竞争力', 'japan')
                self.assertEqual(r.get('status'), status)
                if r:
                    self.assertIn(r['scope_quote'], body)
        self.assertFalse(local_nli.scoped_shipping_offer(self.offer, '配送速度快', 'japan'))

    def test_scope_rules_still_apply_when_the_local_model_is_missing(self):
        # issue #7：模型缺失时 review_cards 记 unavailable 之前仍要跑两条适用范围规则，
        # 只面向其他市场的限定优惠不能因此留作主要证据
        card = dict(article_id='n', anomaly_id='p', role='main', role_label='主要证据')
        rows = {'n': {'article_body_excerpt': 'U.S. Prime members get free delivery on orders over $25.'}}
        target = {'p': {'items': [dict(brand='Amazon', question_id='C5', label='运费价格有竞争力', gap=0.2)]}}
        with patch.object(local_nli, 'infer', side_effect=FileNotFoundError('model_quantized.onnx')):
            local_nli.review_cards([card], rows, target, lambda row, brand: True, 'japan')
        check, = card['local_nli']
        self.assertEqual((check['status'], check['nli_status'], card['role']), ('other_market', 'unavailable', 'background'))
        # 不在两条规则范围内的正文只记“本地核查不可用”，不编造方向，也不改用途
        card = dict(article_id='n', anomaly_id='p', role='main', role_label='主要证据')
        rows = {'n': {'article_body_excerpt': 'Amazon缩短了平均配送时间，消费者更快收到订单。'}}
        target = {'p': {'items': [dict(brand='Amazon', question_id='C6', label='配送速度快', gap=0.2)]}}
        with patch.object(local_nli, 'infer', side_effect=ModuleNotFoundError('onnxruntime')):
            local_nli.review_cards([card], rows, target, lambda row, brand: True, 'japan')
        check = card['local_nli'][0]
        self.assertEqual(check['status'], 'unavailable')
        self.assertNotIn('nli_status', check)
        self.assertEqual(card['role'], 'main')
        # onnxruntime 装了、模型文件缺失时抛的是它自己的 NoSuchFile（不是 FileNotFoundError），同样要走范围规则
        try:
            from onnxruntime.capi import onnxruntime_pybind11_state as ort
        except Exception:  # onnxruntime 未安装的环境里没有这条路径
            ort = None
        if ort is not None:
            rows = {'n': {'article_body_excerpt': 'U.S. Prime members get free delivery on orders over $25.'}}
            target = {'p': {'items': [dict(brand='Amazon', question_id='C5', label='运费价格有竞争力', gap=0.2)]}}
            cards = [dict(article_id='n', anomaly_id='p', role='main', role_label='主要证据') for _ in range(2)]
            with patch.object(local_nli, 'infer', side_effect=ort.NoSuchFile('model_quantized.onnx')) as infer:
                local_nli.review_cards(cards, rows, target, lambda row, brand: True, 'japan')
            self.assertEqual([(c['local_nli'][0]['status'], c['role']) for c in cards],
                             [('other_market', 'background'), ('other_market', 'background')])
            # 第一张卡就记下模型缺失，同一批里后面的卡不再跑模型，范围规则照常给出状态
            self.assertEqual(infer.call_count, 1)

    def test_single_inference_error_does_not_switch_the_batch_to_rules(self):
        # 评审：单条推理异常只记录该条，下一条仍调用模型；只有依赖 / 模型文件缺失才整批走规则兜底
        try:
            from onnxruntime.capi import onnxruntime_pybind11_state as ort
            bad = ort.InvalidArgument('bad input shape')
        except Exception:  # onnxruntime 未安装时用通用异常代表“单条输入错误”
            bad = RuntimeError('bad input shape')
        self.assertFalse(local_nli.model_missing_failure(bad))
        self.assertTrue(local_nli.model_missing_failure(FileNotFoundError('tokenizer.json')))
        rows = {'n': {'article_body_excerpt': 'Amazon缩短了平均配送时间，消费者更快收到订单。'}}
        target = {'p': {'items': [dict(brand='Amazon', question_id='C6', label='配送速度快', gap=1.0)]}}
        cards = [dict(article_id='n', anomaly_id='p', role='main', role_label='主要证据') for _ in range(2)]
        with patch.object(local_nli, 'domain_input', return_value=(rows['n']['article_body_excerpt'], ('运费更便宜了。', '运费更贵了。'), False)), \
                patch.object(local_nli, 'infer', side_effect=[bad, ([0.0], (0.9, 0.1), 'excerpt')]) as infer:
            summary = local_nli.review_cards(cards, rows, target, lambda row, brand: True, 'japan')
        self.assertEqual(infer.call_count, 2)
        first, second = (c['local_nli'][0] for c in cards)
        self.assertEqual((first['status'], first.get('error')), ('unavailable', type(bad).__name__))
        self.assertEqual((second['status'], second.get('error')), ('aligned', None))
        self.assertEqual(summary['error'], type(bad).__name__)
