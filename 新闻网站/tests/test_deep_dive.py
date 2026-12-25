"""交付稿 Deep-dive：交叉表、原始数据原声、二级指标大表、与竞品差距、编辑同步、飞书 HTML、Word 横向页、多国合并。"""
import csv
import io
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from openpyxl import Workbook, load_workbook

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import anomaly_report  # noqa: E402
import deep_dive  # noqa: E402
import kpi_anomaly  # noqa: E402
import tabbook_reader  # noqa: E402
import verbatim_reader  # noqa: E402
from test_anomaly import build_cs_workbook  # noqa: E402


def _block(title, groups, rows):
    """一张交叉表小表：groups = [(分组, 人群, {期次: 列值...})]，rows = [(行名, [值...])]。"""
    group_row, seg_row, wave_row = [None], [None], [None]
    for group, segment, waves in groups:
        for i, wave in enumerate(waves):
            group_row.append(group if i == 0 else None)
            seg_row.append(segment if i == 0 else None)
            wave_row.append(wave)
    return [[title], group_row, seg_row, wave_row] + [[label] + list(values) for label, values in rows]


def build_tabbook(path: Path) -> None:
    waves = ('25Q4', '26Q3')
    groups = [('Total', 'Total', waves), ('年龄', '18-24', waves), ('年龄', '25-34', waves), ('性别', 'Male', waves)]
    workbook = Workbook()
    workbook.remove(workbook.active)
    for sheet_name, nps, quality in (('MX-TTS-01P', (47.6, 50.8), (28.2, 27.0)), ('MX-Amaz-01P', (47.6, 50.8), (45.6, 47.0))):
        sheet = workbook.create_sheet(sheet_name)
        blocks = [
            _block('TTS - NPS Summary', groups, [
                ('Base', [500, 500, 120, 130, 90, 30, 250, 240]),
                ('NPS', [nps[0], nps[1], 40.0, 52.0, 45.0, 44.0, 47.0, 49.0]),
            ]),
            _block('TTS - 所有指标合集 Subgroup - T1B', groups, [
                ('Base', [500, 500, 120, 130, 90, 30, 250, 240]),
                ('C1_1. 商品质量好', [quality[0], quality[1], 25.0, 24.0, 30.0, 29.0, 28.0, 27.0]),
                ('C6_1. 配送速度快', [34.0, 36.4, 30.0, 38.0, 35.0, 36.0, 34.0, 36.0]),
                ('C6_9. 配送新题', [0, 41.0, 0, 40.0, 0, 42.0, 0, 41.0]),
            ]),
            _block('C6a. 配送下钻 (Delivery) - 负面 - actual base', groups[:1], [
                ('Base', [200, 210]),
                ('NET 配送问题', [60.0, 55.0]),
                ('配送慢', [30.0, 22.0]),
                ('包裹丢失', [12.0, 15.0]),
            ]),
        ]
        for index, block in enumerate(blocks):
            if index:
                sheet.append([f'Table No: {index + 1}'])
            for row in block:
                sheet.append(row)
    workbook.create_sheet('MX-Total-01P').append(['不是平台表'])
    workbook.save(path)


def eval_cell(brand, worse, answer, score=8, reason='relevant'):
    question = f"What has {'gotten worse' if worse else 'improved'} about <span>{brand}</span> recently?"
    return f'Question={question},Answer={answer},Score={score},Reason={reason};'


def build_raw_csv(path: Path, encoding='utf-8-sig') -> None:
    headers = ['Respondent.Serial', 'S1', 'S2', 'QIncomeOfBR', 'QIncomeOfMX',
               'DQM_OpenQ_withTrans[{C6a}].ResponseEval', 'DQM_OpenQ_withTrans[{C1a}].ResponseEval']
    rows = [
        ['1', '28', '_2', '', 'Middle', eval_cell('TikTok Shop', False, 'El envío llegó mucho más rápido que antes, en dos días.'),
         eval_cell('TikTok Shop', True, 'nada')],
        ['2', '35', '_1', '', 'High', eval_cell('TikTok Shop', False, 'La entrega ahora es rápida y el paquete llegó completo.', score=3),
         eval_cell('Amazon', True, 'La calidad de los productos bajó, llegó roto el artículo.')],
        ['3', '41', '_1', '', 'Low', eval_cell('TikTok Shop', False, 'Muy buena entrega, el repartidor fue puntual y amable.', reason='irrelevant'), ''],
    ]
    with path.open('w', encoding=encoding, newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


class TabbookReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'MX TABLE.xlsx'
        build_tabbook(self.path)

    def test_sheet_brand_aliases_and_total_sheet(self):
        self.assertEqual(tabbook_reader.sheet_brand('MX-TTS-01P'), 'TikTok Shop')
        self.assertEqual(tabbook_reader.sheet_brand('MX-Amaz-01P'), 'Amazon')
        self.assertEqual(tabbook_reader.sheet_brand('MX-Total-01P'), '')
        self.assertEqual(tabbook_reader.sheet_brand('Index'), '')

    def test_reads_nps_metrics_and_drilldowns(self):
        data = tabbook_reader.read_tabbook(self.path)
        self.assertEqual(data['country_code'], 'MX')
        self.assertEqual(data['waves'], ['25Q4', '26Q3'])
        self.assertEqual(set(data['brands']), {'TikTok Shop', 'Amazon'})
        tts = data['brands']['TikTok Shop']
        self.assertEqual(tts['nps']['Total'], [47.6, 50.8])
        self.assertEqual(tts['nps']['年龄|18-24'], [40.0, 52.0])
        self.assertEqual(tts['base']['年龄|25-34'], [90.0, 30.0])
        table = tts['metric_tables']['T1B']
        self.assertEqual(table['C1_1']['label'], '商品质量好')
        self.assertEqual(table['C6_1']['values']['Total'], [34.0, 36.4])
        # 上期整行都是 0：本期新增题，上期记 None
        self.assertEqual(table['C6_9']['values']['Total'], [None, 41.0])
        drill = tts['drilldowns'][0]
        self.assertEqual((drill['qid'], drill['topic_zh'], drill['polarity'], drill['style']), ('C6a', '配送', 'negative', 'multi'))
        self.assertEqual([i['label'] for i in drill['items']], ['配送慢', '包裹丢失'])   # NET 行不算
        self.assertEqual((drill['n_prev'], drill['n_curr']), (200.0, 210.0))

    def test_only_requested_brands(self):
        data = tabbook_reader.read_tabbook(self.path, brands=['Amazon'])
        self.assertEqual(list(data['brands']), ['Amazon'])

    def test_drill_re_initiated_and_item_label_cleaning(self):
        drill_init = tabbook_reader._drill_info('Q11_3a.新题型 - 售后下钻（Post purchase drill down）-发起 - 正面 - Summary - Yes - Answered base')
        drill_non = tabbook_reader._drill_info('Q12_4a.新题型 - 售后下钻（Post purchase drill down）-未发起 - 负面 - Summary - Yes - Answered base')
        self.assertEqual((drill_init['qid'], drill_init['initiated'], drill_init['polarity']), ('Q11_3a', '发起', 'positive'))
        self.assertEqual((drill_non['qid'], drill_non['initiated'], drill_non['polarity']), ('Q12_4a', '未发起', 'negative'))
        self.assertEqual(tabbook_reader._clean_item_label('B4_22=5 - {#T4a1} Offers Wide Range'), '[platform] Offers Wide Range')

    def test_rejects_workbook_without_brand_sheets(self):
        other = Path(self.tmp.name) / 'other.xlsx'
        Workbook().save(other)
        with self.assertRaises(ValueError):
            tabbook_reader.read_tabbook(other)


class VerbatimReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_parse_eval(self):
        parsed = verbatim_reader.parse_eval(eval_cell('TikTok Shop', True, 'Tardó mucho el envío, más de dos semanas.'))
        self.assertEqual(parsed['brand'], 'TikTok Shop')
        self.assertEqual(parsed['polarity'], 'negative')
        self.assertEqual(parsed['score'], 8)
        self.assertEqual(parsed['reason'], 'relevant')
        self.assertTrue(parsed['answer'].startswith('Tardó'))
        self.assertIsNone(verbatim_reader.parse_eval('not an eval cell'))

    def test_reads_only_relevant_informative_answers(self):
        path = Path(self.tmp.name) / 'raw.csv'
        build_raw_csv(path)
        data = verbatim_reader.read_verbatims(path)
        self.assertEqual(data['respondents'], 3)
        texts = [i['text'] for i in data['items']]
        self.assertEqual(len(texts), 2)   # 去掉“nada”、低分、irrelevant
        first = data['items'][0]
        self.assertEqual(first['profile'], {'gender': '女', 'age': '28岁', 'income': '中等收入'})
        self.assertEqual(first['polarity'], 'positive')
        self.assertEqual(data['items'][1]['brand'], 'Amazon')

    def test_detects_gbk_saved_spanish(self):
        path = Path(self.tmp.name) / 'raw_gbk.csv'
        build_raw_csv(path, encoding='gb18030')
        self.assertEqual(verbatim_reader.detect_encoding(path), 'gb18030')
        self.assertIn('más rápido', verbatim_reader.read_verbatims(path)['items'][0]['text'])

    def test_utf16_tsv_and_tolerant_gb18030_and_eu_profile_and_recall_filter(self):
        # 1. UTF-16LE + Tab 分隔
        tsv_path = Path(self.tmp.name) / 'raw_utf16.csv'
        headers = ['Respondent.Serial', 'S1', 'S2', 'TotalIncome',
                   'DQM_OpenQ_withTrans[{C6a}].ResponseEval', 'DQM_OpenQ_withTrans[{Z11_25W7}].ResponseEval']
        row1 = ['10', '29', 'G_2', 'High',
                eval_cell('TikTok Shop', False, 'The package delivery was super fast and arrived early.'),
                'Question=Thinking back to your most recent purchase on <span>TikTok Shop</span>, how was it?,Answer=Shoes,50,Great,Score=9,Reason=relevant;']
        with tsv_path.open('w', encoding='utf-16', newline='') as handle:
            w = csv.writer(handle, delimiter='\t')
            w.writerow(headers)
            w.writerow(row1)
        self.assertEqual(verbatim_reader.detect_encoding(tsv_path), 'utf-16')
        res = verbatim_reader.read_verbatims(tsv_path)
        self.assertEqual(len(res['items']), 1)
        self.assertEqual(res['items'][0]['qid'], 'C6a')   # Z11_25W7 回忆题被排除
        self.assertEqual(res['items'][0]['profile'], {'gender': '女', 'age': '29岁', 'income': '高收入'})

        # 2. GB18030 文件夹杂单个 0x80 欧元符号，仍能识别为 gb18030 并正确解码 très
        gbk_path = Path(self.tmp.name) / 'fr_euro_gbk.csv'
        raw_bytes = (
            'Respondent.Serial,S1,QuoSex,TotalIncome,DQM_OpenQ_withTrans[{C12a}].ResponseEval\n'
            '11,31,G_2,High,"Question=What improved on <span>TikTok Shop</span>?,Answer=Livraison très rapide environ 20'
        ).encode('gb18030') + b'\x80!,Score=8,Reason=relevant;"\n'
        gbk_path.write_bytes(raw_bytes)
        self.assertEqual(verbatim_reader.detect_encoding(gbk_path), 'gb18030')
        fr_res = verbatim_reader.read_verbatims(gbk_path)
        self.assertIn('très rapide', fr_res['items'][0]['text'])

    def test_quote_truncate_and_summarize_rows(self):
        long_q = 'a' * 200
        qt = verbatim_reader.quote_text({'brand': 'TikTok Shop', 'text': long_q, 'zh': '太长测试', 'profile': {}})
        self.assertIn('a' * 159 + '…', qt)
        summaries = verbatim_reader.summarize_rows(
            [{'id': 5, 'platform': 'TikTok Shop', 'dimension': '物流配送', 'sign': 'up', 'quotes': ['fast delivery']}],
            lambda msgs: {'items': [{'id': 0, 'summary': '用户认为配送明显提速'}]},
        )
        self.assertEqual(summaries, {5: '用户认为配送明显提速'})

    def test_pick_matches_topic_and_direction(self):
        items = {'items': [
            {'brand': 'TikTok Shop', 'qid': 'C6a', 'polarity': 'positive', 'text': 'El envío llegó rápido y la entrega fue puntual.', 'score': 8, 'serial': '1', 'profile': {}},
            {'brand': 'TikTok Shop', 'qid': 'C6b', 'polarity': 'negative', 'text': 'El envío tardó demasiado y la entrega falló.', 'score': 9, 'serial': '1', 'profile': {}},
            {'brand': 'Amazon', 'qid': 'C6a', 'polarity': 'positive', 'text': 'El envío llegó rápido y la entrega fue puntual.', 'score': 8, 'serial': '2', 'profile': {}},
        ]}
        used = set()
        picked = verbatim_reader.pick(items, 'TikTok Shop', '物流配送', 'up', used=used)
        self.assertEqual([p['qid'] for p in picked], ['C6a'])
        # 用过的原声不再给别的组
        self.assertEqual(verbatim_reader.pick(items, 'TikTok Shop', '物流配送', 'up', used=used), [])
        self.assertIn('（译文待补）——TikTok Shop用户', verbatim_reader.quote_text(picked[0]))

    def test_translate_fills_zh_and_survives_errors(self):
        quotes = [{'text': 'Muy rápido el envío'}, {'text': 'Llegó roto'}]
        verbatim_reader.translate(quotes, lambda messages: {'items': [{'id': 0, 'zh': '配送很快'}, {'id': 9, 'zh': '越界'}]})
        self.assertEqual(quotes[0]['zh'], '配送很快')
        self.assertNotIn('zh', quotes[1])
        verbatim_reader.translate(quotes, lambda messages: (_ for _ in ()).throw(RuntimeError('down')))
        self.assertNotIn('zh', quotes[1])

    def test_improvement_suggestions_count_as_negative(self):
        self.assertEqual(verbatim_reader.question_polarity('What could be improved about TikTok Shop?'), 'negative')
        self.assertEqual(verbatim_reader.question_polarity('What needs to improve on <span>Amazon</span>?'), 'negative')
        self.assertEqual(verbatim_reader.question_polarity('What has improved about TikTok Shop recently?'), 'positive')
        # 旧缓存里记成 positive 的“could be improved”原声，pick 时按题干重算，不会配给上升组
        items = {'items': [{'brand': 'TikTok Shop', 'qid': 'E5b', 'polarity': 'positive', 'question': 'What could be improved?',
                            'text': 'El envío tarda demasiado, la entrega debería ser más rápida.', 'score': 8, 'serial': '1', 'profile': {}}]}
        self.assertEqual(verbatim_reader.pick(items, 'TikTok Shop', '物流配送', 'up'), [])
        self.assertEqual(len(verbatim_reader.pick(items, 'TikTok Shop', '物流配送', 'down')), 1)

    def test_spanish_consumer_words_match_topics(self):
        self.assertGreater(verbatim_reader._topic_hits('Hay mucha variedad de productos y encuentro de todo.', '商品丰富度'), 0)
        self.assertGreater(verbatim_reader._topic_hits('Los precios son más baratos y hay muchos descuentos.', '价格与促销'), 0)
        self.assertGreater(verbatim_reader._topic_hits('Le service client a remboursé rapidement.', '售后服务'), 0)
        self.assertEqual(verbatim_reader._topic_hits('Me gusta la aplicación.', '物流配送'), 0)


def kpi_row(brand, qid, prev, curr, label='', segment='Total'):
    return {'brand': brand, 'question_id': qid, 'label': label or qid, 'segment': segment, 'prev': prev, 'curr': curr,
            'gap': None if prev is None else round(curr - prev, 2), 'significant': False}


class DeepDiveUnitTest(unittest.TestCase):
    def test_competitor_gap_trends(self):
        run = {'kpi_rows': [
            kpi_row('TikTok Shop', 'NPS', 40.0, 45.0),
            kpi_row('Amazon', 'NPS', 60.0, 61.0),        # 差距 -20 → -16：拉近
            kpi_row('TEMU', 'NPS', 42.0, 50.0),          # -2 → -5：扩大
            kpi_row('SHEIN', 'NPS', 41.0, 43.0),         # -1 → +2：反超
            kpi_row('Amazon', 'NPS', 10.0, 90.0, segment='Male'),   # 人群行不参与
        ]}
        gaps = {g['brand']: g for g in deep_dive.competitor_gaps(run, 'TikTok Shop')}
        self.assertEqual(gaps['Amazon']['trend'], '拉近')
        self.assertAlmostEqual(gaps['Amazon']['closer'], 4.0)
        self.assertEqual(gaps['TEMU']['trend'], '扩大')
        self.assertEqual(gaps['SHEIN']['trend'], '反超')
        self.assertIn('由 -20.0pt 变为 -16.0pt（拉近 4.0pt）', gaps['Amazon']['text'])
        summary = deep_dive.gap_summary(list(gaps.values()), 'TikTok Shop')
        self.assertIn('Amazon', summary)
        self.assertNotIn('SHEIN', summary)   # 只写排在前面的竞品

    def test_sub_metrics_keep_flat_and_new_items(self):
        rows = {
            'C6_1': kpi_row('TikTok Shop', 'C6_1', 34.0, 36.4, '配送速度快'),
            'C6_2': kpi_row('TikTok Shop', 'C6_2', 30.0, 30.4, '配送准时'),
            'C1_1': kpi_row('TikTok Shop', 'C1_1', 28.2, 27.0, '商品质量好'),
        }
        dimension = deep_dive.pa._attribution_dimension(rows['C6_1'])
        tab = {'metric_tables': {'T1B': {'C6_9': {'label': '配送新题', 'values': {'Total': [None, 41.0]}}}}}
        items = deep_dive._sub_metrics('TikTok Shop', dimension, rows, tab, 'T1B')
        status = {i['qid']: i['status'] for i in items}
        self.assertEqual(status.get('C6_1'), 'up')
        self.assertEqual(status.get('C6_2'), 'flat')
        self.assertNotIn('C1_1', status)
        if deep_dive._metric_dimension('C6_9', '配送新题') == dimension:
            self.assertEqual(status.get('C6_9'), 'new')
        text = deep_dive.text_of(deep_dive._sub_metric_paragraphs(items))
        self.assertIn('持平', text)

    def test_tabbook_only_sub_metrics_keep_their_direction(self):
        # 只在交叉表里有的题，变化够大时不能写成“持平”
        rows = {'C6_1': kpi_row('TikTok Shop', 'C6_1', 34.0, 36.4, '配送速度快')}
        dimension = deep_dive.pa._attribution_dimension(rows['C6_1'])
        tab = {'metric_tables': {'T1B': {
            'C6_4': {'label': '物流信息更新及时', 'values': {'Total': [30.0, 33.8]}},
            'C6_5': {'label': '物流信息准确', 'values': {'Total': [30.0, 30.4]}},
            'C6_6': {'label': '物流时效可预期', 'values': {'Total': [30.0, 27.0]}},
        }}}
        items = {i['qid']: i for i in deep_dive._sub_metrics('TikTok Shop', dimension, rows, tab, 'T1B')}
        self.assertEqual({q: items[q]['status'] for q in ('C6_4', 'C6_5', 'C6_6')}, {'C6_4': 'up', 'C6_5': 'flat', 'C6_6': 'down'})
        self.assertAlmostEqual(items['C6_4']['gap'], 3.8)
        text = deep_dive.text_of(deep_dive._sub_metric_paragraphs([items['C6_4']]))
        self.assertIn('+3.8pt', text)
        self.assertNotIn('持平', text)

    def test_delivery_drilldown_is_logistics_not_content_and_shipping_fee_is_price(self):
        # Delivery 里有 live 三个字母，以前被认成“内容”
        self.assertEqual(deep_dive.drill_dimension({'topic_en': 'Delivery reliability', 'topic_zh': '配送可靠'}), '物流配送')
        self.assertEqual(deep_dive.drill_dimension({'topic_en': 'Delivery', 'topic_zh': ''}), '物流配送')
        self.assertEqual(deep_dive.drill_dimension({'topic_en': 'Shipping fee competitiveness', 'topic_zh': '运费竞争力'}), '价格与促销')
        self.assertEqual(deep_dive.drill_dimension({'topic_en': 'LIVE content appealing', 'topic_zh': '直播内容吸引力'}), '内容')
        self.assertEqual(deep_dive.drill_dimension({'topic_en': 'Livestream', 'topic_zh': ''}), '内容')

    def test_live_and_short_video_drilldowns_do_not_overwrite_and_sort_same_direction(self):
        tab = {'drilldowns': [
            {'qid': 'Q14d', 'topic_zh': '直播内容吸引力', 'topic_en': 'LIVE content appealing', 'polarity': 'positive', 'initiated': '', 'n_curr': 200,
             'items': [{'label': '主播专业', 'prev': 20.0, 'curr': 25.0}, {'label': '互动提升', 'prev': 10.0, 'curr': 12.0}, {'label': '互动少', 'prev': 40.0, 'curr': 28.0}]},
            {'qid': 'Q15d', 'topic_zh': '短视频内容吸引力', 'topic_en': 'LIVE content appealing', 'polarity': 'positive', 'initiated': '', 'n_curr': 220,
             'items': [{'label': '画面真实', 'prev': 15.0, 'curr': 21.0}]},
        ]}
        paras, used = deep_dive._drill_paragraphs('内容', 'up', tab)
        self.assertEqual({d['qid'] for d in used}, {'Q14d', 'Q15d'})
        txt = deep_dive.text_of(paras)
        self.assertIn('直播内容吸引力', txt)
        self.assertIn('短视频内容吸引力', txt)
        # 上升行里正面原因应优先取同向上升项（+5.0 > +2.0），不混入幅度更大但反向下降的（-12.0）
        q14_line = next(l for l in txt.splitlines() if 'Q14d' in l)
        self.assertIn('主播专业', q14_line)
        self.assertNotIn('互动少', q14_line)
        self.assertLess(q14_line.index('主播专业'), q14_line.index('互动提升'))

    def test_short_topic_words_match_whole_words_only(self):
        hits = verbatim_reader._topic_hits
        self.assertEqual(hits('The delivery was late and the parcel was delivered to a neighbour.', '内容'), 0)
        self.assertGreater(hits('The LIVE stream had great hosts.', '内容'), 0)
        self.assertGreater(hits('LIVE配信で詳しく説明してくれた。', '内容'), 0)
        self.assertEqual(hits('The retail store said it would email me.', '搜索与发现'), 0)
        self.assertGreater(hits('The AI recommendations are better now.', '搜索与发现'), 0)
        self.assertEqual(hits('I was happy to apply the coupon.', '产品功能与支付'), 0)
        self.assertGreater(hits('The app is easier to use.', '产品功能与支付'), 0)
        self.assertEqual(hits('Great pixel density on the screen.', '支付与安全'), 0)
        self.assertGreater(hits('Paguei com Pix na hora.', '支付与安全'), 0)
        # 新闻事实里的 AI 仍按整词算（“可信”类题）
        self.assertTrue(deep_dive.pa.on_topic({'key_fact': 'AI-generated LIVE hosts were criticised as misleading'}, '内容', labels=['直播商品介绍可信']))
        self.assertFalse(deep_dive.pa.on_topic({'key_fact': 'Retail sales said to rise'}, '内容', labels=['直播商品介绍可信']))

    def test_segment_changes_skip_small_base(self):
        tab = {
            'segments': [{'key': 'Total', 'group': '', 'label': 'Total'},
                         {'key': '年龄|18-24', 'group': '年龄', 'label': '18-24'},
                         {'key': '年龄|25-34', 'group': '年龄', 'label': '25-34'}],
            'nps': {'Total': [47.0, 50.0], '年龄|18-24': [40.0, 52.0], '年龄|25-34': [30.0, 60.0]},
            'base': {'Total': [500, 500], '年龄|18-24': [120, 130], '年龄|25-34': [90, 30]},
            'metric_tables': {'T1B': {'C6_1': {'label': '配送速度快', 'values': {'年龄|18-24': [30.0, 38.0]}}}},
        }
        result = deep_dive.segment_changes(tab, 'T1B', {'C6_1': '配送速度快'})
        self.assertEqual([i['key'] for i in result['items']], ['年龄|18-24'])   # 25-34 本期 n=30，不够 50
        self.assertIn('同期配送速度快(+8.0)提升较多', result['items'][0]['text'])
        self.assertNotIn('导致', result['items'][0]['text'])
        self.assertEqual(deep_dive.segment_changes(None, 'T1B', {})['items'], [])

    def test_segments_skip_other_platform_users_and_prefer_single_dimension(self):
        segments = [
            {'key': 'Total', 'group': '', 'label': 'Total'},
            {'key': 'u|tts', 'group': 'User 类型', 'label': '非30D新客 - TikTok Shop'},
            {'key': 'u|amz', 'group': 'User 类型', 'label': '非30D新客 - Amazon'},
            {'key': 'x|m18', 'group': '性别 x 年龄', 'label': 'Male - 18-24'},
            {'key': 'i|mh', 'group': '家庭月收入', 'label': 'MEDIUM-HIGH 月收入'},
            {'key': 'a|35', 'group': '年龄', 'label': '35+'},
        ]
        tab = {'segments': segments,
               'nps': {'Total': [47.0, 50.0], 'u|tts': [40.0, 44.0], 'u|amz': [30.0, 60.0], 'x|m18': [20.0, 50.0],
                       'i|mh': [45.0, 50.0], 'a|35': [48.0, 51.0]},
               'base': {k: [200, 200] for k in ('Total', 'u|tts', 'u|amz', 'x|m18', 'i|mh', 'a|35')},
               'metric_tables': {'T1B': {}}}
        keys = [s['key'] for s in deep_dive._eligible_segments(tab, 'TikTok Shop')]
        self.assertNotIn('u|amz', keys)                 # 别家平台的用户
        self.assertIn('u|tts', keys)
        result = deep_dive.segment_changes(tab, 'T1B', {}, limit=3, brand='TikTok Shop')
        picked = [i['key'] for i in result['items']]
        self.assertEqual(len(picked), 3)
        self.assertNotIn('x|m18', picked)               # 变化最大但是交叉人群：单维够 3 个时不用
        self.assertEqual(deep_dive._segment_display(segments[1]), '非30D新客（User 类型）')
        self.assertEqual(deep_dive._segment_display(segments[3]), '男性 18-24岁')
        self.assertEqual(deep_dive._segment_display(segments[4]), 'MEDIUM-HIGH 月收入')   # 不再重复“（家庭月收入）”
        self.assertEqual(deep_dive._segment_display(segments[5]), '35+岁')

    def test_quote_placeholder_depends_on_raw_data(self):
        missing = deep_dive.text_of(deep_dive._quote_paragraphs({'refs': []}, [], has_verbatims=False))
        no_match = deep_dive.text_of(deep_dive._quote_paragraphs({'refs': []}, [], has_verbatims=True))
        self.assertIn('待补', missing)
        self.assertIn('NA', no_match)
        self.assertNotEqual(missing, no_match)

    def test_initiated_age_overlap_category_and_unified_table(self):
        segments = [
            {'key': 'Total', 'group': '', 'label': 'Total'},
            {'key': '年龄|18-24', 'group': '年龄', 'label': '18-24'},
            {'key': '年龄|35-44', 'group': '年龄', 'label': '35-44'},
            {'key': '年龄|45+', 'group': '年龄', 'label': '45+'},
            {'key': '年龄|35+', 'group': '年龄', 'label': '35+'},
            {'key': '发起未发起|P3M发起', 'group': '发起未发起', 'label': 'P3M发起'},
            {'key': '发起未发起|P3M不发起', 'group': '发起未发起', 'label': 'P3M不发起'},
            {'key': 'P3M购买品类|Beauty', 'group': 'P3M购买品类', 'label': 'Beauty'},
        ]
        base = {s['key']: [200 + i * 10, 200 + i * 10] for i, s in enumerate(segments)}
        tab = {
            'segments': segments, 'base': base,
            'nps': {s['key']: [40.0 + i, 45.0 + i] for i, s in enumerate(segments)},
            'metric_tables': {
                'T1B': {'C7_1': {'label': '退换货顺畅', 'values': {
                    'Total': [40.0, 45.0], '年龄|18-24': [38.0, 44.0], '年龄|35-44': [40.0, 42.0], '年龄|45+': [40.0, 41.0], '年龄|35+': [40.0, 42.0],
                    '发起未发起|P3M发起': [45.0, 55.0], '发起未发起|P3M不发起': [39.0, 41.0], 'P3M购买品类|Beauty': [40.0, 48.0],
                }}},
                'T1B-B2B': {'C7_1': {'label': '退换货顺畅', 'values': {'Total': [10.0, 12.0]}}},
            },
        }
        elig_keys = [s['key'] for s in deep_dive._eligible_segments(tab, 'TikTok Shop')]
        self.assertIn('年龄|35+', elig_keys)
        self.assertNotIn('年龄|35-44', elig_keys)
        self.assertNotIn('年龄|45+', elig_keys)
        self.assertNotIn('发起未发起|P3M发起', elig_keys)
        # 售后服务显示“分是否发起售后看”与“By 品类看”；非售后不显示“分是否发起售后看”
        as_text = deep_dive.text_of(deep_dive._segment_paragraphs(['C7_1'], 'up', tab, 'T1B', 'TikTok Shop', dimension='售后服务'))
        non_as_text = deep_dive.text_of(deep_dive._segment_paragraphs(['C7_1'], 'up', tab, 'T1B', 'TikTok Shop', dimension='物流配送'))
        self.assertIn('分是否发起售后看', as_text)
        self.assertIn('已发起售后人群(+10.0)', as_text)
        self.assertIn('未发起售后人群(+2.0)', as_text)
        self.assertIn('By 品类看：Beauty(+8.0)', as_text)
        self.assertNotIn('分是否发起售后看', non_as_text)
        # 全平台统一口径：选 T1B（与 KPI 最接近）
        unified = deep_dive._pick_unified_metric_table({'brands': {'TikTok Shop': tab}}, ['TikTok Shop'], {'TikTok Shop': {'C7_1': kpi_row('TikTok Shop', 'C7_1', 40.0, 45.2)}})
        self.assertEqual(unified, 'T1B')

    def test_localize_tabbook_translates_once_and_caches(self):
        tabbook = {'brands': {'TikTok Shop': {
            'drilldowns': [{'qid': 'C6a', 'items': [{'label': 'Slow delivery'}, {'label': '包裹丢失'}]}],
            'metric_tables': {'T1B': {'C6_9': {'label': 'Easy returns on [platform]', 'values': {}}}},
        }, 'Amazon': {'drilldowns': [{'qid': 'C6a', 'items': [{'label': 'Late parcel'}]}], 'metric_tables': {}}}}
        calls = []

        def fake(messages):
            calls.append(messages)
            items = json.loads(messages[-1]['content'])['items']
            zh = {'Slow delivery': '配送慢', 'Easy returns on [platform]': '在平台退货方便'}
            return {'items': [{'id': i['id'], 'zh': zh[i['text']]} for i in items]}

        cache = Path(tempfile.mkdtemp()) / 'label_zh.json'
        out, left = deep_dive.localize_tabbook(tabbook, ['TikTok Shop'], fake, cache)
        tts = out['brands']['TikTok Shop']
        self.assertEqual([i['label'] for i in tts['drilldowns'][0]['items']], ['配送慢', '包裹丢失'])
        self.assertEqual(tts['metric_tables']['T1B']['C6_9']['label'], '在平台退货方便')
        self.assertEqual(out['brands']['Amazon']['drilldowns'][0]['items'][0]['label'], 'Late parcel')   # 没选的平台不译
        self.assertEqual(left, 0)
        self.assertEqual(tabbook['brands']['TikTok Shop']['drilldowns'][0]['items'][0]['label'], 'Slow delivery')   # 原数据不改
        self.assertEqual(len(calls), 1)
        again, _ = deep_dive.localize_tabbook(tabbook, ['TikTok Shop'], fake, cache)
        self.assertEqual(len(calls), 1)                  # 第二次全走缓存
        self.assertEqual(again['brands']['TikTok Shop']['drilldowns'][0]['items'][0]['label'], '配送慢')
        _, untranslated = deep_dive.localize_tabbook(tabbook, ['TikTok Shop', 'Amazon'], None, None)
        self.assertEqual(untranslated, 3)

    def _deep(self):
        cell = [[deep_dive.seg('原归因句')], [deep_dive.seg('依据 ', 'ref'), deep_dive.seg('来源', 'link', 'https://example.com/a')]]
        row = lambda gid: {'group_id': gid, 'platform': 'TikTok Shop', 'dimension': '物流配送', 'sign': 'up',
                           'columns': {k: (cell if k == 'attribution' else [[deep_dive.seg('x')]]) for k, _ in deep_dive.COLUMNS}}
        return {'country_code': 'mx', 'country_label': '墨西哥', 'client': 'TikTok Shop', 'gap_summary': 'TikTok Shop 与 <Amazon> 拉近',
                'competitor_gaps': [], 'topics': [], 'structure': [], 'warnings': [],
                'columns': [{'key': k, 'label': v} for k, v in deep_dive.COLUMNS],
                'platforms': [{'platform': 'TikTok Shop', 'is_client': True, 'rows': [row('g1'), row('g2')],
                               'segment_changes': {'items': []}}]}

    def test_sync_edits_follows_page_edits(self):
        briefs = [{'platform': 'TikTok Shop', 'rich': [
            {'kind': 'group', 'group_id': 'g1', 'claim': '原归因句', 'segments': [{'text': '配送', 'style': 'bold'}, {'text': '：改过的归因句'}]},
        ]}]
        synced = deep_dive.sync_edits(self._deep(), briefs)
        rows = synced['platforms'][0]['rows']
        self.assertEqual([r['group_id'] for r in rows], ['g1'])            # g2 在网页上删了
        self.assertEqual(deep_dive.text_of(rows[0]['columns']['attribution'][:1]), '改过的归因句')
        self.assertIn('来源', deep_dive.text_of(rows[0]['columns']['attribution']))   # 依据段保留
        # 旧结构没有组编号：原样返回
        old = self._deep()
        self.assertIs(deep_dive.sync_edits(old, [{'platform': 'TikTok Shop', 'rich': [{'kind': 'group', 'claim': 'x'}]}]), old)
        # 网页上把所有组都删了（只剩小结）：大表也一行不留
        emptied = deep_dive.sync_edits(self._deep(), [{'platform': 'TikTok Shop', 'rich': [{'kind': 'summary', 'text': '小结'}]}])
        self.assertEqual(emptied['platforms'][0]['rows'], [])
        # 删光后补写一条：大表只有这一条人工归因，删掉的不回来
        manual = {'kind': 'group', 'added': True, 'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '直播有吸引力(+6.6 pt)', 'style': 'bold'}, {'text': '：评审新增归因，待核实'}]}
        re_added = deep_dive.sync_edits(self._deep(), [{'platform': 'TikTok Shop', 'rich': [manual]}])
        rows = re_added['platforms'][0]['rows']
        self.assertEqual([r['group_id'] for r in rows], ['manual-1'])
        self.assertEqual(deep_dive.text_of(rows[0]['columns']['attribution']), '评审新增归因，待核实')
        self.assertIn('评审新增归因', deep_dive.to_html(re_added))
        self.assertNotIn('原归因句', deep_dive.to_html(re_added))

    def test_tabbook_from_another_country_or_quarter_is_refused(self):
        import web_app
        run = {'country_code': 'japan', 'country_label': '日本',
               'kpi_rows': [{'brand': 'TikTok Shop', 'question_id': 'NPS', 'prev_period': '26Q3', 'curr_period': '26Q4'}]}
        self.assertIn('德国', web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'DE', 'waves': ['26Q3', '26Q4']}))
        self.assertIn('26Q3 → 26Q4', web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'JP', 'waves': ['26Q2', '26Q3']}))
        self.assertEqual(web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'JP', 'waves': ['26Q3', '26Q4']}), '')
        self.assertEqual(web_app._deep_dive_tabbook_mismatch(run, {'country_code': '', 'waves': []}), '')   # 认不出就不拦
        # 上一期不对、或含更新一期：大表会比错两期，拒绝
        self.assertIn('26Q2 → 26Q4', web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'JP', 'waves': ['26Q2', '26Q4']}))
        self.assertIn('26Q4 → 27Q1', web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'JP', 'waves': ['26Q3', '26Q4', '27Q1']}))
        self.assertEqual(web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'JP', 'waves': ['26Q2', '26Q3', '26Q4']}), '')
        self.assertEqual(web_app._deep_dive_tabbook_mismatch(run, {'country_code': 'JP', 'waves': ['26Q4']}), '')   # 只有本期：只报本期水平

    def test_verbatims_from_another_market_are_refused(self):
        import web_app
        demo = Path(__file__).resolve().parents[2] / '教学视频' / '补充视频_二级指标大表' / '演示材料'
        de, jp = demo / '演示_DE 26Q4 RawData_模拟数据.csv', demo / '演示_JP 26Q4 RawData_模拟数据.csv'
        if not de.is_file() or not jp.is_file():
            self.skipTest('演示原声不在')
        run = {'country_code': 'japan', 'country_label': '日本',
               'kpi_rows': [{'brand': 'TikTok Shop', 'question_id': 'NPS', 'prev_period': '26Q3', 'curr_period': '26Q4'}]}
        de_parsed = verbatim_reader.read_verbatims(de)
        self.assertEqual((de_parsed['country_code'], de_parsed['waves']), ('DE', ['26Q4']))
        self.assertIn('这份问卷原声是德国的', web_app._deep_dive_tabbook_mismatch(run, de_parsed, '问卷原声'))
        self.assertEqual(web_app._deep_dive_tabbook_mismatch(run, verbatim_reader.read_verbatims(jp), '问卷原声'), '')

    def test_html_escapes_text_and_drops_unsafe_links(self):
        deep = self._deep()
        deep['platforms'][0]['rows'][0]['columns']['policy'] = [[deep_dive.seg('<b>坏</b>', 'link', 'javascript:alert(1)')]]
        html = deep_dive.to_html(deep)
        self.assertIn('&lt;Amazon&gt;', html)
        self.assertIn('&lt;b&gt;坏&lt;/b&gt;', html)
        self.assertNotIn('javascript:', html)
        self.assertIn('href="https://example.com/a"', html)
        self.assertIn('<table', html)
        for _, label in deep_dive.COLUMNS:
            self.assertIn(label, html)


class DeepDiveReportTest(unittest.TestCase):
    """整条链路：KPI 表 + 交叉表 + 原始数据 → Word（横向大表）/ Excel，以及多国合并。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        qc = root / 'qc.xlsx'
        build_cs_workbook(qc)
        tab_path, raw_path = root / 'tab.xlsx', root / 'raw.csv'
        build_tabbook(tab_path)
        build_raw_csv(raw_path)
        tab_json, raw_json = root / 'tab.json', root / 'raw.json'
        tab_json.write_text(json.dumps(tabbook_reader.read_tabbook(tab_path), ensure_ascii=False), encoding='utf-8')
        raw_json.write_text(json.dumps(verbatim_reader.read_verbatims(raw_path), ensure_ascii=False), encoding='utf-8')
        result = kpi_anomaly.analyze_kpi_file(qc)
        self.run_payload = {**result.to_dict(), 'field_start': '2026-07-01', 'field_end': '2026-08-25', 'country_label': '墨西哥',
                            'source_filename': 'qc.xlsx', 'country_code': 'mx', 'survey_only': True,
                            'deep_dive_inputs': {'tabbook_json': str(tab_json), 'verbatim_json': str(raw_json)}}

    def _generate(self, payload, code='mx'):
        def fake_api(messages):
            raise RuntimeError('no model in tests')

        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name) / 'out'), \
                mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
            return anomaly_report.generate_anomaly_report([], payload, country_code=code, api_settings={}, hydrate_article_body=False, call_api=fake_api)

    def test_report_has_deep_dive_tables(self):
        result = self._generate(self.run_payload)
        self.assertNotIn('deep_dive_error', result.stats)
        deep = result.deep_dive
        self.assertIsNotNone(deep)
        self.assertEqual(deep['client'], 'TikTok Shop')
        tts = next(p for p in deep['platforms'] if p['platform'] == 'TikTok Shop')
        self.assertEqual(tts['metric_table'], 'T1B')
        self.assertTrue(tts['rows'])
        self.assertEqual(set(tts['rows'][0]['columns']), {k for k, _ in deep_dive.COLUMNS})
        with zipfile.ZipFile(result.word_output_path) as archive:
            document = archive.read('word/document.xml').decode('utf-8')
        self.assertIn('TTS 详细归因', document)
        self.assertIn('w:orient="landscape"', document)
        self.assertNotIn('请做一份 desk research', document)
        # 横向页之后要回到纵向，且最后一节的 sectPr 在 body 末尾
        self.assertGreater(document.rindex('<w:pgSz w:w="11906" w:h="16838"/>'), document.index('w:orient="landscape"'))
        self.assertEqual(len(re.findall(r'<w:sectPr', document)), document.count('</w:sectPr>'))
        for _, label in deep_dive.COLUMNS:
            self.assertIn(label, document)
        workbook = load_workbook(result.excel_output_path)
        for name in ('TTS详细归因', '竞品详细归因', '分人群变化', '与竞品差距', '专题对比', '人群结构'):
            self.assertIn(name, workbook.sheetnames)
        headers = [c.value for c in workbook['TTS详细归因'][1]]
        for _, label in deep_dive.COLUMNS:
            self.assertIn(label, headers)

    def test_report_without_inputs_still_builds(self):
        payload = {**self.run_payload, 'deep_dive_inputs': {}}
        result = self._generate(payload)
        self.assertIsNotNone(result.deep_dive)
        tts = next(p for p in result.deep_dive['platforms'] if p['platform'] == 'TikTok Shop')
        self.assertIn('待补', tts['segment_changes']['note'])

    def test_merged_export_puts_countries_side_by_side(self):
        out = Path(self.tmp.name) / 'out'
        mx = self._generate(self.run_payload)
        fr = self._generate({**self.run_payload, 'country_code': 'fr', 'country_label': '法国'}, code='fr')
        runs = []
        for code, label, result in (('mx', '墨西哥', mx), ('fr', '法国', fr)):
            runs.append({'run_id': code + '1', 'country_code': code, 'country_label': label, 'source_filename': 'qc.xlsx',
                         'last_report_json': str(result.json_output_path), 'last_report': {'platform_briefs': result.platform_briefs}})
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', out):
            word, excel = anomaly_report.export_merged_report(runs, {})
            with self.assertRaises(ValueError):
                anomaly_report.export_merged_report(runs[:1], {})
        self.assertTrue(word.name.startswith('anomaly_report_merged_mx_fr_'))
        with zipfile.ZipFile(word) as archive:
            document = archive.read('word/document.xml').decode('utf-8')
        self.assertIn('墨西哥', document)
        self.assertIn('法国', document)
        self.assertIn('各国 NPS 一览', document)
        body = document[document.index('</w:sdt>') if '</w:sdt>' in document else document.rindex('TOC2'):]
        self.assertLess(body.index('各国 NPS 一览'), body.index('墨西哥（MX）'))
        book = load_workbook(excel)
        self.assertEqual(book.sheetnames[0], '各国NPS一览')
        overview = book['各国NPS一览']
        self.assertEqual([c.value for c in overview[1]][:3], ['平台', 'MX 上期', 'FR 上期'])
        self.assertEqual(overview['A2'].value, 'TikTok Shop')      # 客户平台排第一
        self.assertIsNotNone(overview['D2'].value)


class DeepDiveWebTest(unittest.TestCase):
    def setUp(self):
        import web_app
        from test_anomaly import AnomalyWebTest
        AnomalyWebTest.setUp(self)   # 同一套临时设置、数据库和登录
        original = web_app.DEEP_DIVE_DATA_DIR
        web_app.DEEP_DIVE_DATA_DIR = Path(self.tmp.name) / 'runs' / 'deep_dive_inputs'
        self.addCleanup(lambda: setattr(web_app, 'DEEP_DIVE_DATA_DIR', original))
        payload = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'kpi_file': (io.BytesIO(self.xlsx.read_bytes()), 'qc.xlsx'),
        }, content_type='multipart/form-data').get_json()
        self.assertTrue(payload['ok'], payload)
        self.run_id = payload['run_id']
        self.run = payload['run']

    def test_page_has_deep_dive_controls(self):
        html = self.client.get('/api/ui/nps?country_code=mx').get_json()['html']
        for marker in ('id="anomaly-deepdive-details"', 'data-dd-kind="tabbook"', 'data-dd-kind="verbatims"',
                       'id="anomaly-deepdive-btn"', 'id="anomaly-deepdive-copy"', 'id="anomaly-merge-btn"'):
            self.assertIn(marker, html)
        self.assertIn('物流配送', self.run['deep_dive_topic_options'])
        self.assertTrue(self.run['deep_dive_local_path_allowed'])   # 测试客户端是本机访问

    def test_import_and_clear_tabbook_and_raw_data(self):
        tab = Path(self.tmp.name) / 'tab.xlsx'
        raw = Path(self.tmp.name) / 'raw.csv'
        build_tabbook(tab)
        build_raw_csv(raw)
        uploaded = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'tabbook', 'file': (io.BytesIO(tab.read_bytes()), 'MX TABLE.xlsx'),
        }, content_type='multipart/form-data').get_json()
        self.assertTrue(uploaded['ok'], uploaded)
        self.assertEqual(set(uploaded['inputs']['tabbook']['brands']), {'TikTok Shop', 'Amazon'})
        self.assertNotIn('tabbook_json', uploaded['inputs'])          # 页面不拿服务器路径
        self.assertFalse(list((Path(self.tmp.name) / 'runs' / 'uploads').glob('*_tabbook.xlsx')))   # 上传的原文件读完即删
        local = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'verbatims', 'local_path': str(raw), 'confirm_unknown': '1',
        }).get_json()
        self.assertTrue(local['ok'], local)
        self.assertEqual(local['inputs']['verbatims']['count'], 2)
        saved = anomaly_report.load_run(self.run_id)
        self.assertTrue(Path(saved['deep_dive_inputs']['tabbook_json']).is_file())
        wrong = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'tabbook', 'file': (io.BytesIO(b'x'), 'tab.csv'),
        }, content_type='multipart/form-data')
        self.assertEqual(wrong.status_code, 400)
        cleared = self.client.post('/api/anomaly/deep-dive-data', data={'run_id': self.run_id, 'kind': 'tabbook', 'action': 'clear'}).get_json()
        self.assertNotIn('tabbook', cleared['inputs'])
        self.assertFalse(Path(saved['deep_dive_inputs']['tabbook_json']).exists())

    def test_uploaded_verbatims_are_checked_by_their_own_file_name(self):
        raw = Path(self.tmp.name) / 'raw.csv'
        build_raw_csv(raw)
        run = anomaly_report.load_run(self.run_id)
        curr = next(r['curr_period'] for r in run['kpi_rows'] if r.get('curr_period'))
        old = f"{int(curr[:2]) - 1:02d}{curr[2:]}"
        wrong = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'verbatims', 'file': (io.BytesIO(raw.read_bytes()), f'MX {old} RawData.csv'),
        }, content_type='multipart/form-data')
        self.assertEqual(wrong.status_code, 400, wrong.get_json())
        self.assertIn(old, wrong.get_json()['error'])
        # 同一内容（已有缓存）换个没写季度的名字：先不导入，要研究员确认
        ask = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'verbatims', 'file': (io.BytesIO(raw.read_bytes()), 'raw.csv'),
        }, content_type='multipart/form-data')
        self.assertEqual(ask.status_code, 409, ask.get_json())
        self.assertTrue(ask.get_json()['needs_confirm'])
        self.assertNotIn('verbatims', anomaly_report.load_run(self.run_id).get('deep_dive_inputs') or {})
        # 确认后才导入，并留下提醒
        unnamed = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'verbatims', 'confirm_unknown': '1', 'file': (io.BytesIO(raw.read_bytes()), 'raw.csv'),
        }, content_type='multipart/form-data').get_json()
        self.assertTrue(unnamed['ok'], unnamed)
        self.assertIn('没认出季度', unnamed['inputs']['verbatims']['warning'])

    def test_repeat_import_uses_cached_result(self):
        tab = Path(self.tmp.name) / 'tab.xlsx'
        build_tabbook(tab)
        first = self.client.post('/api/anomaly/deep-dive-data', data={'run_id': self.run_id, 'kind': 'tabbook', 'local_path': str(tab)}).get_json()
        self.assertTrue(first['ok'], first)
        self.assertFalse(first['inputs']['tabbook']['cached'])
        with mock.patch.object(tabbook_reader, 'read_tabbook', side_effect=AssertionError('should use cache')):
            second = self.client.post('/api/anomaly/deep-dive-data', data={
                'run_id': self.run_id, 'kind': 'tabbook', 'file': (io.BytesIO(tab.read_bytes()), 'same.xlsx'),
            }, content_type='multipart/form-data').get_json()
        self.assertTrue(second['ok'], second)
        self.assertTrue(second['inputs']['tabbook']['cached'])
        self.assertEqual(second['inputs']['tabbook']['brands'], first['inputs']['tabbook']['brands'])

    def test_local_path_refused_for_remote_users(self):
        raw = Path(self.tmp.name) / 'raw.csv'
        build_raw_csv(raw)
        with mock.patch.object(self.web_app, 'current_user_role', return_value='user'):
            response = self.client.post('/api/anomaly/deep-dive-data', data={
                'run_id': self.run_id, 'kind': 'verbatims', 'local_path': str(raw),
            }, environ_base={'REMOTE_ADDR': '10.0.0.8'})
        self.assertEqual(response.status_code, 403)

    def test_view_and_merge_validation(self):
        view = self.client.post('/api/anomaly/deep-dive-view', json={'run_id': self.run_id}).get_json()
        self.assertTrue(view['ok'])
        self.assertIsNone(view['deep_dive'])
        merged = self.client.post('/api/anomaly/export-merged', json={'run_ids': [self.run_id]})
        self.assertEqual(merged.status_code, 400)
        same_country = self.client.post('/api/anomaly/export-merged', json={'run_ids': [self.run_id, self.run_id + 'x']})
        self.assertEqual(same_country.status_code, 400)

    def test_deep_dive_rebuild_after_report_generation(self):
        import anomaly_report as ar
        import web_app
        orig_out = ar.ANOMALY_REPORT_OUTPUT_DIR
        out_dir = Path(self.tmp.name) / 'out'
        ar.ANOMALY_REPORT_OUTPUT_DIR = out_dir
        self.addCleanup(lambda: setattr(ar, 'ANOMALY_REPORT_OUTPUT_DIR', orig_out))
        fake_res = mock.Mock(
            word_output_path=out_dir / 'rep.docx',
            excel_output_path=out_dir / 'rep.xlsx',
            json_output_path=out_dir / 'rep.json',
            platform_briefs=[{'platform': 'TikTok Shop', 'attribution': '配速提升', 'rich': [
                {'kind': 'group', 'group_id': 'g1', 'dimension': '物流配送', 'sign': 'up', 'horizon': 'current',
                 'items': [{'question_id': 'C6_1', 'label': '配送速度快', 'prev': 34.0, 'curr': 36.4, 'gap': 2.4}],
                 'claim': '配送改善', 'refs': []},
            ]}],
            stats={},
            deep_dive=None,
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        fake_res.json_output_path.write_text(json.dumps({
            'run_id': self.run_id, 'platform_briefs': fake_res.platform_briefs, 'deep_dive': None,
        }, ensure_ascii=False), encoding='utf-8')
        with mock.patch.object(web_app.anomaly_report_utils, 'generate_anomaly_report', return_value=fake_res):
            gen = self.client.post('/api/anomaly/report', data={
                'run_id': self.run_id, 'article_source': '__survey_only__',
            }).get_json()
        self.assertTrue(gen['ok'], gen)
        tab = Path(self.tmp.name) / 'tab.xlsx'
        build_tabbook(tab)
        up = self.client.post('/api/anomaly/deep-dive-data', data={
            'run_id': self.run_id, 'kind': 'tabbook', 'local_path': str(tab),
        }).get_json()
        self.assertTrue(up['ok'], up)
        rebuilt = self.client.post('/api/anomaly/deep-dive-rebuild', json={'run_id': self.run_id}).get_json()
        self.assertTrue(rebuilt['ok'], rebuilt)
        self.assertIsNotNone(rebuilt['deep_dive'])
        self.assertTrue(rebuilt['deep_dive']['platforms'][0]['rows'])
        saved = json.loads(fake_res.json_output_path.read_text(encoding='utf-8'))
        self.assertIsNotNone(saved['deep_dive'])


if __name__ == '__main__':
    unittest.main()
