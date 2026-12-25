import io
import json
import re
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

from openpyxl import Workbook, load_workbook

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import anomaly_report  # noqa: E402
import kpi_anomaly  # noqa: E402
import kpi_table_reader  # noqa: E402
import direction_polarity
import local_nli
import platform_attribution  # noqa: E402

BRANDS = ['TikTok Shop', 'Amazon', 'Shein', 'TEMU']
# 题号: (中文名, {品牌: (25Q4, 26Q3)})
ITEMS = {
    'C1_1(key)': ('商品质量好', {'TikTok Shop': (28.2, 27.0), 'Amazon': (45.6, 47.0), 'Shein': (21.6, 22.2), 'TEMU': (17.8, 18.6)}),
    'C1_3': ('货描相符', {'TikTok Shop': (32.0, 30.6), 'Amazon': (43.0, 44.8), 'Shein': (22.6, 21.8), 'TEMU': (19.2, 18.4)}),
    'C3_1(key)': ('商品品类丰富', {'TikTok Shop': (38.6, 42.0), 'Amazon': (51.4, 53.8), 'Shein': (48.2, 50.4), 'TEMU': (47.0, 48.4)}),
    'C4_5': ('商品价格稳定', {'TikTok Shop': (27.8, 27.0), 'Amazon': (27.8, 29.8), 'Shein': (25.6, 23.6), 'TEMU': (22.4, 19.8)}),
    'C6_1(key)': ('配送速度快', {'TikTok Shop': (34.0, 36.4), 'Amazon': (47.8, 50.0), 'Shein': (22.4, 24.2), 'TEMU': (19.6, 20.2)}),
}


def build_cs_workbook(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '100 CS需求表'
    width = 3 + 4 * len(BRANDS)
    row1 = [None] * width
    row2 = [None] * width
    row3 = [None] * width
    row4 = [None] * width
    for index, brand in enumerate(BRANDS):
        col = 3 + 4 * index
        row1[col] = 'Final'
        row2[col] = brand
        row3[col], row3[col + 2] = 'Score', '当期GAP'
        row4[col:col + 4] = ['25Q4', '26Q3', '26Q3-25Q4', 'CS反馈']
    for row in (row1, row2, row3, row4):
        sheet.append(row)
    sizes = ['Sample size', None, None]
    nps = ['NPS', None, None]
    for _ in BRANDS:
        sizes += [500, 500, None, None]
        nps += [47.6, 50.8, 3.2, None]
    sheet.append(sizes)
    sheet.append(nps)
    sheet.append(['类别', '题号', 'CN'])
    for question_id, (label, values) in ITEMS.items():
        row = ['核心', question_id, label]
        for brand in BRANDS:
            prev, curr = values[brand]
            row += [prev, curr, round(curr - prev, 1), None]
        sheet.append(row)
    # 基数行：题号有、中文名没有，必须被跳过
    sheet.append(['售后', 'C7_2(key)', None, None, 423])

    after = workbook.create_sheet('售后发起')
    head = [None] * 5
    seg = [None] * 5
    score = [None] * 5
    period = [None] * 5
    size = [None] * 5
    nps_row = [None] * 4 + ['NPS']
    item_row = ['Post-purchase', 'C7_1', 'I feel confident', '退款有保障', 'Confident']
    data = {
        'TikTok Shop': ((45.5, 45.6, 149), (48.9, 53.0, 351), (54.2, 45.8), (39.2, 44.0)),
        'TEMU': ((48.7, 25.5, 192), (33.4, 46.8, 308), (56.8, 48.9), (40.4, 43.6)),
    }
    for brand, (init, not_init, init_item, not_item) in data.items():
        head += [brand, None, None, None, None, None]
        seg += ['P3M Initiate', None, None, 'P3M Not Initiate', None, None]
        score += ['Score', None, '当期GAP', 'Score', None, '当期GAP']
        period += ['25Q4', '26Q3', '26Q3-25Q4', '25Q4', '26Q3', '26Q3-25Q4']
        size += [None, init[2], None, None, not_init[2], None]
        nps_row += [init[0], init[1], init[1] - init[0], not_init[0], not_init[1], not_init[1] - not_init[0]]
        item_row += [init_item[0], init_item[1], init_item[1] - init_item[0], not_item[0], not_item[1], not_item[1] - not_item[0]]
    for row in (head, seg, score, period, size, nps_row, item_row):
        after.append(row)
    workbook.save(path)


class KpiAnomalyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'qc.xlsx'
        build_cs_workbook(self.path)

    def test_reads_cs_sheet_and_after_sales_sheet(self):
        records, sources, _ = kpi_anomaly.read_kpi_file(self.path)
        self.assertEqual(sources, ['100 CS需求表', '售后发起'])
        total = {(r.brand, r.question_id): r for r in records if r.segment == 'Total'}
        self.assertEqual(total[('SHEIN', 'C4_5')].gap, -2.0)
        self.assertEqual(total[('TikTok Shop', 'C3_1')].n_curr, 500)
        self.assertNotIn(('TikTok Shop', 'C7_2'), total)  # 基数行被跳过
        temu = [r for r in records if r.brand == 'TEMU' and r.segment == 'P3M Initiate' and r.question_id == 'NPS'][0]
        self.assertEqual(temu.n_curr, 192)
        self.assertTrue(temu.significant)

    def test_small_gaps_are_not_significant_at_n500(self):
        z, threshold = kpi_anomaly.significance(30.0, 33.4, 500, 500, is_nps=False)
        self.assertLess(abs(z), 1.96)
        self.assertGreater(threshold, 5.0)

    def test_detects_three_anomaly_types(self):
        result = kpi_anomaly.analyze_kpi_file(self.path)
        titles = {a.type: [] for a in result.anomalies}
        for anomaly in result.anomalies:
            titles[anomaly.type].append(anomaly.title)
        self.assertTrue(any('商品价格稳定' in t and 'Amazon 上升' in t for t in titles['cross_brand']))
        self.assertTrue(any(t.startswith('TikTok Shop') and '商品质量' in t for t in titles['within_brand']))
        self.assertTrue(any(t.startswith('TEMU') for t in titles['segment']))
        ids = [a.anomaly_id for a in result.anomalies]
        self.assertEqual(ids, [f'A{i:02d}' for i in range(1, len(ids) + 1)])
        self.assertTrue(any('都不显著' in w for w in result.warnings))

    def test_keyword_plan_has_spanish_and_english_blocks(self):
        result = kpi_anomaly.analyze_kpi_file(self.path)
        plan = kpi_anomaly.build_search_keyword_plan(result.anomalies)
        self.assertIn('anomaly_policy_es: (aranceles', plan['keyword_text'])
        self.assertIn('anomaly_after_sales_en:', plan['keyword_text'])
        for line in plan['keyword_text'].splitlines():
            label, block = line.split(': ', 1)
            self.assertTrue(block.startswith('(') and block.endswith(')'), line)

    def test_long_csv_format(self):
        csv_path = Path(self.tmp.name) / 'long.csv'
        csv_path.write_text('brand,question_id,prev,curr,n_prev,n_curr\nAmazon,C4_5,27.8,29.8,500,500\nSHEIN,C4_5,25.6,23.6,500,500\nTEMU,C4_5,22.4,19.8,500,500\n', encoding='utf-8')
        result = kpi_anomaly.analyze_kpi_file(csv_path)
        self.assertEqual(result.sources, ['CSV'])
        self.assertEqual(result.anomalies[0].type, 'cross_brand')


class AnomalyReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name) / 'qc.xlsx'
        build_cs_workbook(path)
        result = kpi_anomaly.analyze_kpi_file(path)
        self.run_payload = {**result.to_dict(), 'field_start': '2026-07-01', 'field_end': '2026-08-25', 'country_label': '墨西哥', 'source_filename': 'qc.xlsx'}
        self.price = next(a for a in self.run_payload['anomalies'] if a['type'] == 'cross_brand' and '商品价格稳定' in a['title'])
        self.segment = next(a for a in self.run_payload['anomalies'] if a['type'] == 'segment')

    def scores(self, total):
        values = [2, 2, 2, 2, 2]
        for index in range(10 - total):
            values[index % 5] -= 1
        return dict(zip(anomaly_report.SCORE_KEYS, values))

    def test_hard_rules(self):
        anomalies = {self.price['anomaly_id']: self.price}
        rows = [{'_anomaly_article_id': f'N{i}', 'title': f't{i}', 'platform_label': 'SHEIN', 'article_url': f'https://www.elfinanciero.com.mx/{i}'} for i in range(5)]
        aid = self.price['anomaly_id']
        ai = {
            'N0': {'event_date': '2026-01-01', 'geo_scope': 'national', 'matches': [{'anomaly_id': aid, 'explains_direction': True, 'scores': self.scores(9)}]},
            'N1': {'event_date': '2026-10-01', 'geo_scope': 'national', 'matches': [{'anomaly_id': aid, 'explains_direction': True, 'scores': self.scores(10)}]},
            'N2': {'event_date': '2026-05-01', 'geo_scope': 'other_country', 'matches': [{'anomaly_id': aid, 'explains_direction': True, 'scores': self.scores(9)}]},
            'N3': {'event_date': '2026-05-01', 'geo_scope': 'national', 'matches': [{'anomaly_id': aid, 'explains_direction': False, 'scores': self.scores(8)}]},
            'N4': {'event_date': '2026-05-01', 'geo_scope': 'national', 'matches': [{'anomaly_id': aid, 'explains_direction': 'true', 'scores': {'time': 5, 'geo': 2, 'metric': 1, 'evidence': 1, 'multi': 0}}]},
        }
        cards, unused = anomaly_report.build_cards(rows, ai, anomalies, field_start=date(2026, 7, 1), field_end=date(2026, 8, 25))
        roles = {card['article_id']: card['role'] for card in cards}
        self.assertEqual(roles['N0'], 'main')
        self.assertNotIn('N1', roles)  # 访问期之后
        self.assertEqual(roles['N2'], 'background')
        self.assertEqual(roles['N3'], 'contradict')
        self.assertEqual(roles['N4'], 'support')  # 分数截到 2，总分 6
        self.assertEqual(cards[0]['source_tier'], 'C')
        self.assertTrue(any(entry['article_id'] == 'N1' and '晚于访问期' in entry['reason'] for entry in unused))

    def test_generates_word_and_excel(self):
        aid = self.segment['anomaly_id']

        def fake_api(messages):
            data = json.loads(messages[1]['content'])
            return {'items': [{
                'article_id': article['article_id'], 'event_date': '2026-06-01', 'geo_scope': 'national',
                'key_fact': 'TEMU 墨西哥 6 月调整退款规则', 'open_questions': '是否覆盖全部品类',
                'news_detail': 'TEMU 宣布自 6 月 1 日起在墨西哥缩短退款到账时间，并取消部分品类的免费退货。',
                'matches': [{'anomaly_id': aid, 'explains_direction': True, 'mechanism': '退款规则 → 售后用户体验', 'scores': self.scores(9)}],
            } for article in data['articles']]}

        rows = [{'article_id': '1', 'platform_label': 'TEMU', 'title': 'Temu México reembolsos', 'published_at': '2026-06-02', 'source_name': 'Expansión', 'article_url': 'https://expansion.mx/a'}]
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name) / 'out'), \
                mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
            result = anomaly_report.generate_anomaly_report(rows, self.run_payload, country_code='mx', api_settings={}, hydrate_article_body=False, call_api=fake_api)
        self.assertEqual(result.stats['main_count'], 0)
        self.assertEqual(result.stats['review_count'], 1)
        with zipfile.ZipFile(result.word_output_path) as archive:
            document = archive.read('word/document.xml').decode('utf-8')
        self.assertIn('结论摘要', document)
        self.assertIn('未找到新闻解释的现象', document)
        self.assertIn('TEMU 墨西哥 6 月调整退款规则', document)
        self.assertIn('验证条件与局限', document)
        # 新闻内容写进正文，不只是一句关键事实
        self.assertIn('取消部分品类的免费退货', document)
        # 第一页是目录：每个标题都有书签，目录项链接到书签，目录后分页
        anchors = re.findall(r'<w:hyperlink w:anchor="(_Toc\d+)"', document)
        bookmarks = re.findall(r'<w:bookmarkStart w:id="\d+" w:name="(_Toc\d+)"/>', document)
        self.assertGreaterEqual(len(anchors), 4)
        self.assertEqual(anchors, bookmarks)
        # 正文第一个标题“段前分页”（不用单独的分页段，免得目录正好一页时多出空白页）
        page_break = document.index('<w:pageBreakBefore/>')
        self.assertLess(document.index('目录'), page_break)
        self.assertLess(page_break, document.index('w:name="_Toc000001"'))
        self.assertNotIn('<w:br w:type="page"/>', document[:page_break])
        self.assertIn(f'{aid} ', document[:page_break])
        workbook = load_workbook(result.excel_output_path)
        # 平台归因后面紧跟交付稿 Deep-dive 各表（没有交叉表时不出分人群和人群结构）
        self.assertEqual(workbook.sheetnames, ['平台归因', '审稿状态', 'TTS详细归因', '竞品详细归因', '与竞品差距', '专题对比',
                                               '现象', '证据卡', '地区与人群对照', '本地方向核查', '题号×新闻', '未采用新闻'])
        headers = [cell.value for cell in workbook['证据卡'][1]]
        self.assertEqual(len(headers), len(set(headers)))
        self.assertIn('取消部分品类', workbook['证据卡'].cell(2, headers.index('新闻内容') + 1).value)

    def test_word_uses_excerpt_when_model_gives_no_detail(self):
        aid = self.segment['anomaly_id']

        def fake_api(messages):
            data = json.loads(messages[1]['content'])
            self.assertIn('news_detail', data['output_schema']['items'][0])
            return {'items': [{
                'article_id': article['article_id'], 'event_date': '2026-06-01', 'geo_scope': 'national', 'key_fact': '退款规则调整',
                'matches': [{'anomaly_id': aid, 'explains_direction': True, 'mechanism': '退款 → 售后', 'scores': self.scores(9)}],
            } for article in data['articles']]}

        rows = [{'article_id': '1', 'platform_label': 'TEMU', 'title': 'Temu México reembolsos', 'published_at': '2026-06-02', 'source_name': 'Expansión',
                 'article_url': 'https://expansion.mx/a', 'summary': 'Temu cambia su política de reembolsos en México desde junio.'}]
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name) / 'out'), \
                mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
            result = anomaly_report.generate_anomaly_report(rows, self.run_payload, country_code='mx', api_settings={}, hydrate_article_body=False, call_api=fake_api)
        with zipfile.ZipFile(result.word_output_path) as archive:
            document = archive.read('word/document.xml').decode('utf-8')
        self.assertIn('原文摘录：', document)
        self.assertIn('política de reembolsos', document)


class AnomalyWebTest(unittest.TestCase):
    def setUp(self):
        import web_app
        self.web_app = web_app
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        originals = (web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR, web_app.ANOMALY_UPLOAD_DIR)
        web_app.APP_SETTINGS_PATH = Path(self.tmp.name) / 'settings.json'
        web_app.db_store.DEFAULT_DB_PATH = Path(self.tmp.name) / 'news.db'
        anomaly_report.ANOMALY_RUN_DIR = Path(self.tmp.name) / 'runs'
        web_app.ANOMALY_UPLOAD_DIR = Path(self.tmp.name) / 'runs' / 'uploads'

        def restore():
            web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR, web_app.ANOMALY_UPLOAD_DIR = originals
        self.addCleanup(restore)
        web_app.app.config['TESTING'] = True
        self.addCleanup(lambda: web_app.app.config.update(TESTING=False))
        self.client = web_app.app.test_client()
        web_app.save_admin_password('password123')
        user = web_app.find_auth_user(web_app.configured_username()) or {}
        with self.client.session_transaction() as session:
            session[web_app.AUTH_SESSION_KEY] = True
            session[web_app.AUTH_SESSION_USER_KEY] = web_app.configured_username()
            session[web_app.AUTH_SESSION_PASSWORD_UPDATED_KEY] = str(user.get('password_updated_at') or '')
        self.xlsx = Path(self.tmp.name) / 'qc.xlsx'
        build_cs_workbook(self.xlsx)

    def test_analyze_passes_long_term_period(self):
        html = self.client.get('/api/ui/nps?country_code=mx').get_json()['html']
        self.assertIn('name="long_baseline"', html)
        path = _long_term_workbook(Path(self.tmp.name) / 'long.xlsx', LongTermBaselineTest.PERIODS)
        for asked, expected in (('', '2025Q4'), ('26Q1', '2026Q1')):
            with self.subTest(asked=asked):
                payload = self.client.post('/api/anomaly/analyze', data={
                    'country_code': 'mx', 'long_baseline': asked,
                    'kpi_file': (io.BytesIO(path.read_bytes()), 'long.xlsx'),
                }, content_type='multipart/form-data').get_json()
                self.assertTrue(payload['ok'], payload)
                self.assertEqual(payload['run']['long_term']['baseline'], expected)
                self.assertEqual(payload['run']['settings'].get('long_baseline', ''), asked)

    def test_page_and_analyze_and_keyword_plan(self):
        page = self.client.get('/anomaly?country_code=mx')
        self.assertEqual(page.status_code, 302)  # 已并入主站模块
        self.assertTrue(page.headers['Location'].endswith('#user-anomaly-section'))
        home = self.client.get('/?country_code=mx').get_data(as_text=True)
        self.assertIn('id="user-anomaly-section"', home)
        self.assertIn('data-target="user-anomaly-section"', home)
        self.assertIn('data-nps-view="/api/ui/nps?', home)
        self.assertNotIn('name="sheet_name"', home)
        view = self.client.get('/api/ui/nps?country_code=mx')
        self.assertEqual(view.status_code, 200)
        self.assertTrue(view.cache_control.no_store)
        html = view.get_json()['html']
        self.assertIn('name="sheet_name"', html)
        self.assertIn('accept=".xlsx,.xlsm,.xltx,.xltm,.xls,.xlsb,.ods,.csv,.tsv,.txt"', html)
        response = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'field_start': '2026-08-25', 'field_end': '2026-07-01',
            'kpi_file': (io.BytesIO(self.xlsx.read_bytes()), 'qc.xlsx'),
        }, content_type='multipart/form-data')
        payload = response.get_json()
        self.assertTrue(payload['ok'], payload)
        run = payload['run']
        self.assertEqual((run['field_start'], run['field_end']), ('2026-07-01', '2026-08-25'))  # 日期填反自动对调
        self.assertFalse(run['upload_path'])
        self.assertTrue(payload['plan_status']['active'])  # 分析完自动启用搜索词
        self.assertEqual(payload['plan_status']['run_id'], payload['run_id'])
        cleared = self.client.post('/api/anomaly/clear-keywords', data={'country_code': 'mx'}).get_json()
        self.assertFalse(cleared['plan_status']['active'])

        applied = self.client.post('/api/anomaly/apply-keywords', data={'run_id': payload['run_id']}).get_json()
        self.assertTrue(applied['plan_status']['active'])
        with self.web_app.app.test_request_context('/'):
            with mock.patch.object(self.web_app, 'read_current_user_country_settings', return_value={
                'anomaly_search_plan': {'active': True, 'keyword_text': 'anomaly_logistics_es: (a OR b)',
                                        'blocks': [{'label': 'anomaly_logistics_down_es', 'block': '(a OR b) (c OR d)', 'brands': ['Amazon']}]},
            }):
                from werkzeug.datastructures import MultiDict
                argv, _, filter_state = self.web_app.build_news_crawler_argv(MultiDict({'country_code': 'mx'}))
        # 异动检索块单独传，原样保留“(主题) (变化)”的组合，不拼进普通关键词
        blocks = json.loads(argv[argv.index('--anomaly-search-blocks') + 1])
        self.assertEqual(blocks, [{'label': 'anomaly_logistics_down_es', 'block': '(a OR b) (c OR d)', 'brands': ['Amazon']}])
        self.assertNotIn('anomaly_logistics_es', ' '.join(argv))
        # 旧版只存了文本的计划：按行解析，配计划里的平台；外部事件块不配平台
        old = self.web_app.anomaly_plan_blocks({'keyword_text': 'base line\nanomaly_x_es: (a OR b)\nexternal_price_es: (c) (d)', 'platforms': ['SHEIN']})
        self.assertEqual([(b['label'], b['brands']) for b in old], [('anomaly_x_es', ['SHEIN']), ('external_price_es', [])])

        cleared = self.client.post('/api/anomaly/clear-keywords', data={'country_code': 'mx'}).get_json()
        self.assertFalse(cleared['plan_status']['active'])

    def test_out_of_range_nps_is_rejected_with_platform_and_values(self):
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,NPS,NPS,-150,152,500,500\n'
               'Amazon,C6_1,配送速度,40,44,500,500\n')
        resp = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'kpi_file': (io.BytesIO(csv.encode()), 'bad_nps.csv')})
        self.assertEqual(resp.status_code, 400)
        error = resp.get_json()['error']
        self.assertIn('-100 到 100', error)
        self.assertIn('Amazon -150 → 152', error)
        self.assertFalse(list((Path(self.tmp.name) / 'runs').glob('*.json')))   # 不生成记录
        ok = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
              'Amazon,NPS,NPS,-100,100,500,500\n'
              'Amazon,C6_1,配送速度,140,144,500,500\n')   # 边界值照收；非 NPS 指标超过 100 仍只提醒
        payload = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'kpi_file': (io.BytesIO(ok.encode()), 'edge_nps.csv')}).get_json()
        self.assertTrue(payload['ok'], payload)
        self.assertTrue(any('不在 0–100' in w for w in payload['run']['warnings']))

    def test_history_gives_no_direct_link_to_a_missing_file(self):
        out = Path(self.tmp.name) / 'out'
        out.mkdir()
        (out / 'kept.docx').write_bytes(b'x')
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', out):
            self.assertTrue(self.web_app._anomaly_download_file_exists('/api/anomaly/download/kept.docx'))
            self.assertFalse(self.web_app._anomaly_download_file_exists('/api/anomaly/download/gone.docx'))
            self.assertFalse(self.web_app._anomaly_download_file_exists(''))

    def test_country_is_locked_once_a_draft_exists(self):
        csv = 'brand,question_id,label,prev,curr,n_prev,n_curr'+chr(10)+'Amazon,NPS,NPS,30,33,500,500'+chr(10)+'Amazon,C6_1,配送速度,40,44,500,500'+chr(10)
        run = self.client.post('/api/anomaly/analyze', data={'country_code': 'mx', 'kpi_file': (io.BytesIO(csv.encode()), 'lock.csv')}).get_json()['run']
        # 还没出稿：可以改国家
        self.assertEqual(self.client.post('/api/anomaly/update-settings', json={'run_id': run['run_id'], 'country_code': 'br'}).status_code, 200)
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            report = self.client.post('/api/anomaly/report', data={'run_id': run['run_id'], 'article_source': '__survey_only__'}).get_json()
        self.assertTrue(report['ok'], report)
        locked = self.client.post('/api/anomaly/update-settings', json={'run_id': run['run_id'], 'country_code': 'de'})
        self.assertEqual(locked.status_code, 409)
        self.assertIn('不能改国家', locked.get_json()['error'])
        self.assertEqual(self.client.get('/api/anomaly/run/' + run['run_id']).get_json()['run']['country_code'], 'br')

    def test_cs_selected_small_and_flat_items_survive_save_and_export(self):
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,C6_1,配送速度,40,40.3,500,500\n'
               'Amazon,C4_5,价格稳定,40,40,500,500\n'
               'TEMU,C6_1,配送速度,40,40.3,500,500\n')
        run = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'min_gap': '3', 'kpi_file': (io.BytesIO(csv.encode()), 'selection.csv')
        }).get_json()['run']
        ids = [o['id'] for o in run['focus_options'] if o['brand'] == 'Amazon']
        self.assertEqual(len(ids), 2)
        saved = self.client.post('/api/anomaly/cs-focus', json={'run_id':run['run_id'], 'ids':ids}).get_json()
        self.assertTrue(saved['ok'], saved)
        self.assertIn('Amazon', saved['run']['keyword_plan']['platforms'])
        self.assertEqual(self.client.get('/api/anomaly/run/' + run['run_id']).get_json()['run']['cs_focus'], ids)
        self.assertEqual(self.client.post('/api/anomaly/cs-focus', json={'run_id':run['run_id'], 'ids':[]}).status_code, 409)
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            response = self.client.post('/api/anomaly/report', data={'run_id':run['run_id'], 'article_source':'__survey_only__'})
        payload = response.get_json()
        self.assertTrue(payload['ok'], payload)
        briefs = payload['platform_briefs']
        self.assertEqual([b['platform'] for b in briefs], ['Amazon'])
        text = briefs[0]['attribution']
        for expected in ['+0.3 pt', '[=]', '两期观测值持平']:
            self.assertIn(expected, text)
        # 交付正文按模板以 [+] / [-] / [=] 开头；“CS指定 · 显著性”只作为页面标记（focus_note）
        self.assertNotIn('CS指定', text)
        groups = [line for line in briefs[0]['rich'] if line['kind'] == 'group']
        self.assertEqual(sum(line['focus_note'].startswith('CS指定 · ') for line in groups), 2)
        self.assertTrue(any('未达95%显著' in line['focus_note'] for line in groups))
        excel = load_workbook(next(Path(self.tmp.name).glob('anomaly_report*.xlsx')))
        column = [str(c.value) for c in excel.active['B']]
        self.assertEqual(sum(('[=]' in v or '[+]' in v) for v in column), 2)
        self.assertIn('✅本季度变化', column)
        self.assertFalse(any('CS指定' in v for v in column))
        excel.close()
        with zipfile.ZipFile(next(Path(self.tmp.name).glob('anomaly_report*.docx'))) as z:
            self.assertIn('两期观测值持平', z.read('word/document.xml').decode())
        removed = self.client.post('/api/anomaly/cs-focus', json={'run_id':run['run_id'], 'ids':[], 'revision':1}).get_json()
        self.assertEqual(removed['run']['cs_focus'], [])

    def test_history_lists_report_and_keeps_saved_edits_and_final_export(self):
        out_dir = mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name))
        out_dir.start()  # 历史只给输出目录里真实存在的文件直链
        self.addCleanup(out_dir.stop)
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,NPS,NPS,30,33,500,500\n'
               'Amazon,C6_1,配送速度,40,44,500,500\n')
        run = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'kpi_file': (io.BytesIO(csv.encode()), 'history_25Q3_26Q4.csv')
        }).get_json()['run']
        self.assertEqual(self.client.get('/api/anomaly/history').get_json()['items'], [])  # 还没生成报告
        self.assertEqual(self.web_app._anomaly_history_quarter('25Q4 → 2026Q4', 'old_26Q1.csv'), '26Q4')
        self.assertEqual(self.web_app._anomaly_history_quarter('', 'wave_26q3.csv'), '26Q3')
        self.assertEqual(self.web_app._anomaly_history_quarter('前一期', 'plain.csv'), '')
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            report = self.client.post('/api/anomaly/report', data={'run_id': run['run_id'], 'article_source': '__survey_only__'}).get_json()
            items = self.client.get('/api/anomaly/history').get_json()['items']
        self.assertTrue(report['ok'], report)
        self.assertEqual([(i['run_id'], i['platforms'], i['edited']) for i in items], [(run['run_id'], ['Amazon'], False)])
        self.assertEqual(set(items[0]), {
            'run_id', 'generated_at', 'current', 'country_code', 'country_label', 'source_filename',
            'period', 'quarter', 'platforms', 'edited', 'edits_saved_at', 'exported_at', 'stale_export', 'basis_changed', 'demo',
            'news_sources', 'news_source_mode', 'quick_find_count',
            'word_download_url', 'excel_download_url',
        })
        # 仅用指标与原声生成：历史里写明没用新闻
        self.assertEqual((items[0]['news_sources'], items[0]['news_source_mode']), ([], 'survey_only'))
        tasks = {'src_a': {'task_id': 'job_a', 'task_name': '墨西哥 10 月', 'start_date': '2026-10-01', 'end_date': '2026-10-31', 'article_count': 42}}
        self.assertEqual(self.web_app._anomaly_news_source_records(['src_a', 'src_a', 'missing'], tasks), [
            {'task_id': 'job_a', 'task_name': '墨西哥 10 月', 'start_date': '2026-10-01', 'end_date': '2026-10-31', 'article_count': 42},
        ])
        self.assertTrue(items[0]['current'])
        self.assertEqual(items[0]['quarter'], '26Q4')
        self.assertEqual(items[0]['source_filename'], 'history_25Q3_26Q4.csv')
        self.assertEqual(items[0]['word_download_url'], report['word_download_url'])
        self.assertEqual(items[0]['excel_download_url'], report['excel_download_url'])
        edits = {'0-2': {'deleted': True}, '__extra': {'added': {'0': [{'id': 1, 'section': '0-0', 'sign': 'up', 'metrics': '按时送达(+2 pt)', 'claim': '人工补充'}]}, 'seq': 1}}
        stale = self.client.post('/api/anomaly/save-edits', json={'run_id': run['run_id'], 'report_generated_at': 'old', 'edits': edits})
        self.assertEqual(stale.status_code, 409)  # 只接受当前这次生成结果的修改
        saved = self.client.post('/api/anomaly/save-edits', json={'run_id': run['run_id'], 'report_generated_at': report['generated_at'], 'edits': edits})
        self.assertTrue(saved.get_json()['ok'])
        stored = self.client.get('/api/anomaly/run/' + run['run_id']).get_json()['run']
        self.assertEqual(stored['report_edits']['edits'], edits)
        brief = report['platform_briefs'][0]
        final = [brief['rich'][0], brief['rich'][1], {'kind': 'group', 'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '按时送达(+2 pt)', 'style': 'bold'}, {'text': '：人工补充'}]}]
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            exported = self.client.post('/api/anomaly/export-edited', json={
                'run_id': run['run_id'], 'platform_briefs': [{'platform': 'Amazon', 'attribution': platform_attribution.brief_text(final), 'rich': final}],
                'platform_summary': '', 'report_generated_at': report['generated_at'], 'edits': edits,
            }).get_json()
            item = self.client.get('/api/anomaly/history').get_json()['items'][0]
        self.assertTrue(exported['ok'], exported)
        self.assertTrue(item['edited'])
        self.assertTrue(item['exported_at'])
        self.assertEqual(item['word_download_url'], exported['word_download_url'])
        self.assertEqual(item['excel_download_url'], exported['excel_download_url'])
        book = load_workbook(Path(self.tmp.name) / exported['excel_download_url'].rsplit('/', 1)[-1])
        self.assertEqual([str(c.value) for c in book['平台归因']['B']][1:], platform_attribution.brief_text(final).split('\n'))
        book.close()
        final_again = [final[0], final[1], {'kind': 'group', 'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '按时送达(+2 pt)', 'style': 'bold'}, {'text': '：第二次覆盖'}]}]
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            exported_again = self.client.post('/api/anomaly/export-edited', json={
                'run_id': run['run_id'],
                'platform_briefs': [{'platform': 'Amazon', 'attribution': platform_attribution.brief_text(final_again), 'rich': final_again}],
                'platform_summary': '', 'report_generated_at': report['generated_at'],
            }).get_json()
        self.assertTrue(exported_again['ok'], exported_again)
        self.assertEqual(exported_again['word_download_url'], exported['word_download_url'])
        self.assertEqual(exported_again['excel_download_url'], exported['excel_download_url'])
        stamp = re.sub(r'\D', '', report['generated_at'])
        safe_run_id = re.sub(r'[^0-9A-Za-z_]', '', run['run_id'])
        out = Path(self.tmp.name)
        self.assertEqual(list(out.glob(f'anomaly_report_*_{stamp}.docx')), [out / f'anomaly_report_mx_{safe_run_id}_{stamp}.docx'])
        self.assertEqual(list(out.glob(f'anomaly_report_*_{stamp}.xlsx')), [out / f'anomaly_report_mx_{safe_run_id}_{stamp}.xlsx'])
        book = load_workbook(out / f'anomaly_report_mx_{safe_run_id}_{stamp}.xlsx')
        exported_lines = [str(c.value) for c in book['平台归因']['B']][1:]
        book.close()
        self.assertIn('第二次覆盖', '\n'.join(exported_lines))
        self.assertNotIn('人工补充', '\n'.join(exported_lines))

        time.sleep(1.1)
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            report2 = self.client.post('/api/anomaly/report', data={'run_id': run['run_id'], 'article_source': '__survey_only__'}).get_json()
        self.assertTrue(report2['ok'], report2)
        self.assertNotEqual(report2['generated_at'], report['generated_at'])
        items = self.client.get('/api/anomaly/history').get_json()['items']
        self.assertEqual([i['run_id'] for i in items], [run['run_id'], run['run_id']])
        self.assertEqual([i['generated_at'] for i in items], [report2['generated_at'], report['generated_at']])
        self.assertEqual([i['current'] for i in items], [True, False])
        self.assertTrue(items[1]['edited'])
        self.assertEqual(items[1]['excel_download_url'], exported['excel_download_url'])
        self.assertEqual(items[0]['excel_download_url'], report2['excel_download_url'])
        self.assertFalse(items[0]['edited'])
        disk_path = anomaly_report.ANOMALY_RUN_DIR / f'{run["run_id"]}.json'
        stored_run = json.loads(disk_path.read_text(encoding='utf-8'))
        self.assertEqual([v['generated_at'] for v in stored_run['report_versions']], [report['generated_at']])
        self.assertEqual(stored_run['report_versions'][0]['report_edits']['edits'], edits)
        self.assertEqual(stored_run['report_versions'][0]['last_export']['word_download_url'], exported['word_download_url'])
        self.assertNotIn('report_edits', stored_run)
        self.assertNotIn('last_export', stored_run)
        before_open = disk_path.read_bytes()
        opened = self.client.get('/api/anomaly/run/' + run['run_id'], query_string={'generated_at': report['generated_at']})
        self.assertEqual(opened.status_code, 200)
        self.assertEqual(disk_path.read_bytes(), before_open)
        opened_run = opened.get_json()['run']
        self.assertTrue(opened_run['history_archived'])
        self.assertEqual(opened_run['last_report']['generated_at'], report['generated_at'])
        self.assertEqual(opened_run['last_report']['platform_briefs'], report['platform_briefs'])
        self.assertEqual(opened_run['report_edits']['edits'], edits)
        current = self.client.get('/api/anomaly/run/' + run['run_id']).get_json()['run']
        self.assertEqual(current['last_report']['generated_at'], report2['generated_at'])
        self.assertNotIn('history_archived', current)
        self.assertNotIn('report_edits', current)
        self.assertNotIn('last_export', current)
        same = self.client.get('/api/anomaly/run/' + run['run_id'], query_string={'generated_at': report2['generated_at']}).get_json()['run']
        self.assertNotIn('history_archived', same)
        self.assertEqual(self.client.get('/api/anomaly/run/' + run['run_id'], query_string={'generated_at': '1999-01-01 00:00:00'}).status_code, 404)

        # 旧版本导出：用那一版的内容，导出记录记在那一版上，不算到最新版头上
        old_final = [final[0], final[1], {'kind': 'group', 'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '按时送达(+2 pt)', 'style': 'bold'}, {'text': '：旧版再导出'}]}]
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            old_export = self.client.post('/api/anomaly/export-edited', json={
                'run_id': run['run_id'], 'platform_briefs': [{'platform': 'Amazon', 'attribution': platform_attribution.brief_text(old_final), 'rich': old_final}],
                'platform_summary': '', 'report_generated_at': report['generated_at'], 'edits': {'0-2': {'deleted': True}},
            }).get_json()
            gone = self.client.post('/api/anomaly/export-edited', json={
                'run_id': run['run_id'], 'platform_briefs': [{'platform': 'Amazon', 'attribution': 'x', 'rich': []}],
                'report_generated_at': '1999-01-01 00:00:00',
            })
        self.assertTrue(old_export['ok'], old_export)
        self.assertEqual(old_export['excel_download_url'], exported['excel_download_url'])  # 同一版覆盖同一对文件
        self.assertEqual(gone.status_code, 409)
        stored_run = json.loads(disk_path.read_text(encoding='utf-8'))
        self.assertNotIn('last_export', stored_run)
        self.assertEqual(stored_run['report_versions'][0]['report_edits']['edits'], edits)  # 只读版本的修改不被覆盖
        self.assertTrue(stored_run['report_versions'][0]['last_export']['exported_at'])

        # 改用旧版：旧版回到当前（带着当时的修改），原来的最新版收进历史
        restored = self.client.post('/api/anomaly/restore-version', json={'run_id': run['run_id'], 'generated_at': report['generated_at']}).get_json()
        self.assertTrue(restored['ok'], restored)
        self.assertEqual(restored['run']['last_report']['generated_at'], report['generated_at'])
        self.assertEqual(restored['run']['report_edits']['edits'], edits)
        items = self.client.get('/api/anomaly/history').get_json()['items']
        self.assertEqual({(i['generated_at'], i['current']) for i in items}, {(report['generated_at'], True), (report2['generated_at'], False)})
        self.assertEqual(self.client.post('/api/anomaly/restore-version', json={'run_id': run['run_id'], 'generated_at': 'nope'}).status_code, 404)

        # 导出后又改过：历史不给旧文件，前端会按最新修改重新导出
        self.client.post('/api/anomaly/save-edits', json={'run_id': run['run_id'], 'report_generated_at': report['generated_at'], 'edits': {'0-2': {'deleted': True}}, 'saved_at': '2099-01-01T00:00:00Z'})
        current_item = next(i for i in self.client.get('/api/anomaly/history').get_json()['items'] if i['current'])
        self.assertTrue(current_item['stale_export'])
        self.assertEqual((current_item['word_download_url'], current_item['excel_download_url']), ('', ''))

        ownerless_id = 'ownerless_legacy'
        ownerless = json.loads(disk_path.read_text(encoding='utf-8'))
        ownerless['owner_key'] = ''
        ownerless['run_id'] = ownerless_id
        ownerless.pop('report_versions', None)
        ownerless['last_report']['generated_at'] = '2099-01-01 00:00:00'
        (anomaly_report.ANOMALY_RUN_DIR / f'{ownerless_id}.json').write_text(json.dumps(ownerless, ensure_ascii=False), encoding='utf-8')
        # 其他账号看不到这份报告，也不能打开；没有归属的旧记录也不会被当成最新稿
        with mock.patch.object(self.web_app, 'current_task_owner_key', return_value='someone-else'), \
                mock.patch.object(self.web_app, 'current_user_role', return_value='user'):
            self.assertEqual(self.client.get('/api/anomaly/history').get_json()['items'], [])
            self.assertIn(self.client.get('/api/anomaly/run/' + run['run_id']).status_code, (400, 404))
            self.assertIn(self.client.get('/api/anomaly/run/' + ownerless_id).status_code, (400, 404))
            self.assertEqual(self.client.get('/api/anomaly/latest-run').status_code, 404)
            self.assertEqual(self.client.post('/api/anomaly/save-edits', json={'run_id': run['run_id'], 'report_generated_at': report['generated_at'], 'edits': {}}).status_code, 400)
        with mock.patch.object(self.web_app, 'current_task_owner_key', return_value='other-admin'), \
                mock.patch.object(self.web_app, 'current_user_role', return_value='admin'):
            self.assertIn(self.client.get('/api/anomaly/run/' + run['run_id']).status_code, (400, 404))
            self.assertEqual(self.client.get('/api/anomaly/run/' + ownerless_id).status_code, 200)
            visible = {i['run_id'] for i in self.client.get('/api/anomaly/history').get_json()['items']}
            self.assertIn(ownerless_id, visible)
            self.assertNotIn(run['run_id'], visible)
            self.assertEqual(self.client.get('/api/anomaly/latest-run').status_code, 404)
        mine = self.client.get('/api/anomaly/latest-run').get_json()
        self.assertEqual(mine['run']['run_id'], run['run_id'])

    def test_quote_only_line_does_not_claim_news_was_found(self):
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'Amazon,NPS,NPS,30,33,500,500\n'
               'Amazon,C6_1,配送速度,40,44,500,500\n')
        run = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'mx', 'kpi_file': (io.BytesIO(csv.encode()), 'quote_only.csv')
        }).get_json()['run']
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            report = self.client.post('/api/anomaly/report', data={
                'run_id': run['run_id'], 'article_source': '__survey_only__',
                'respondent_quotes': 'Amazon\tC6_1\tLlega más rápido.\t送得更快了。\t\t\t本期',
            }).get_json()
        self.assertTrue(report['ok'], report)
        text = report['platform_briefs'][0]['attribution']
        self.assertIn('用户原声提及相关体验变化', text)
        self.assertIn('Llega más rápido.送得更快了。', text)
        self.assertNotIn('检索到负面或争议报道', text)

    def test_rejects_bad_upload_and_bad_download(self):
        response = self.client.post('/api/anomaly/analyze', data={'country_code': 'mx', 'kpi_file': (io.BytesIO(b'x'), 'a.txt')}, content_type='multipart/form-data')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.get('/api/anomaly/download/..%5Csettings.json').status_code, 400)
        self.assertEqual(self.client.get('/api/anomaly/download/missing.docx').status_code, 404)
        report = self.client.post('/api/anomaly/report', data={'run_id': 'nope', 'article_source': 'x'})
        self.assertEqual(report.status_code, 400)

    def _analyze(self, **files_and_fields):
        data = {'country_code': 'mx'}
        for key, value in files_and_fields.items():
            data[key] = (io.BytesIO(value[0].read_bytes()), value[1]) if isinstance(value, tuple) else value
        return self.client.post('/api/anomaly/analyze', data=data, content_type='multipart/form-data')

    def test_analyze_accepts_other_layouts(self):
        values = KpiImportCompatTest.VALUES
        folder = Path(self.tmp.name)
        three = _save_sheets(folder / 'three.xlsx', [('T1B', _lookup_rows(['25Q4', '26Q3', '26Q4'], list(values), lead=3, values=values)), ('T2B', _lookup_rows(['25Q4', '26Q3', '26Q4'], list(values), lead=3, values=values))])
        payload = self._analyze(kpi_file=(three, 'three.xlsx')).get_json()
        self.assertTrue(payload['ok'], payload)
        self.assertEqual(payload['run']['sources'], ['T1B'])
        picked = self._analyze(kpi_file=(three, 'three.xlsx'), sheet_name='T2B').get_json()
        self.assertEqual(picked['run']['sources'], ['T2B'])
        # 两份单期的表配对，不需要填品牌
        prev = _save_sheets(folder / 'q3.xlsx', [('QC', _lookup_rows(['26Q3'], list(values), values={b: {q: [n[1]] for q, n in items.items()} for b, items in values.items()}))])
        curr = _save_sheets(folder / 'q4.xlsx', [('QC', _lookup_rows(['26Q4'], list(values), values={b: {q: [n[2]] for q, n in items.items()} for b, items in values.items()}))])
        single = self._analyze(kpi_file=(curr, 'q4.xlsx'))
        self.assertEqual(single.status_code, 400)
        self.assertIn('只有一期数据', single.get_json()['error'])
        paired = self._analyze(kpi_file=(curr, 'q4.xlsx'), kpi_file_prev=(prev, 'q3.xlsx')).get_json()
        self.assertTrue(paired['ok'], paired)
        self.assertEqual(paired['run']['source_filename'], 'q3.xlsx → q4.xlsx')
        csv_path = folder / 'cn.csv'
        csv_path.write_bytes('品牌,题号,上期,本期\nAmazon,C4_5,27.8,29.8\nSHEIN,C4_5,25.6,23.6\nTEMU,C4_5,22.4,19.8\n'.encode('gbk'))
        self.assertTrue(self._analyze(kpi_file=(csv_path, '长表.csv')).get_json()['ok'])
        xls = folder / 'old.xls'
        xls.write_bytes(b'\xd0\xcf\x11\xe0')
        old = self._analyze(kpi_file=(xls, 'old.xls'))
        self.assertEqual(old.status_code, 400)
        self.assertIn('另存为', old.get_json()['error'])

    def test_excel_attribution_sheet_auto_row_heights(self):
        book = Workbook()
        ws = book.active
        long_claim = '日本市场秋季促销加码且配送时效显著优化，' * 16 + '推动整体满意度上升。'
        huge_claim = '超长文本测试' * 900
        run = {
            'country_code': 'jp',
            'platform_summary': '日本站整体表现改善。\nAmazon 和 Rakuten 配送满意度提升明显。',
            'platform_briefs': [
                {
                    'platform': 'Amazon',
                    'attribution': '',
                    'rich': [
                        {'kind': 'title', 'segments': [{'text': '本季度变化', 'style': 'title'}]},
                        {'kind': 'group', 'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '配送速度快(+2.5 pt)', 'style': 'bold'}, {'text': '：' + long_claim, 'style': 'plain'}]},
                        {'kind': 'group', 'segments': [{'text': '[-] ', 'style': 'down'}, {'text': '客服响应(-1.8 pt)', 'style': 'bold'}, {'text': '：' + huge_claim, 'style': 'plain'}]},
                    ],
                },
            ],
        }
        anomaly_report.write_attribution_sheet(ws, run)
        self.assertGreaterEqual(ws.row_dimensions[1].height, 24)
        self.assertGreaterEqual(ws.row_dimensions[2].height, 24)  # summary
        self.assertGreaterEqual(ws.row_dimensions[3].height, 24)  # title
        self.assertGreater(ws.row_dimensions[4].height, 22)       # wrapped long line
        self.assertLessEqual(ws.row_dimensions[5].height, 405.0)  # capped extreme height
        self.assertGreater(ws.row_dimensions[5].height, 300.0)
        book.close()

    def test_update_settings_recomputes_anomalies_and_blocks_other_user(self):
        analyzed = self._analyze(kpi_file=(self.xlsx, 'qc.xlsx'), min_gap='1.0').get_json()
        self.assertTrue(analyzed['ok'], analyzed)
        run_id = analyzed['run_id']
        res = self.client.post('/api/anomaly/update-settings', json={
            'run_id': run_id,
            'min_gap': 3.5,
            'min_segment_gap': 8.0,
            'country_code': 'jp',
            'study_context': '日本站对比测试',
            'field_start': '2026-09-10',
            'field_end': '2026-08-01',
        })
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data['ok'], data)
        updated = data['run']
        self.assertEqual(updated['settings']['min_gap'], 3.5)
        self.assertEqual(updated['settings']['min_segment_gap'], 8.0)
        self.assertEqual(updated['country_code'], 'japan')
        self.assertEqual(updated['study_context'], '日本站对比测试')
        self.assertEqual((updated['field_start'], updated['field_end']), ('2026-08-01', '2026-09-10'))
        for item in updated['anomalies']:
            if item.get('type') != 'segment':
                self.assertGreaterEqual(abs(float(item.get('gap', 0.0))), 3.5)

        # 已上传的多期文件在刷新页面后（无需重新上传）也可通过 update-settings 直接改长线对比期
        multi_path = _long_term_workbook(Path(self.tmp.name) / 'multi6.xlsx', ['2024Q4', '2025Q4', '2026Q1', '2026Q2', '2026Q3', '2026Q4'])
        multi_analyzed = self._analyze(kpi_file=(multi_path, 'multi6.xlsx')).get_json()
        self.assertTrue(multi_analyzed['ok'], multi_analyzed)
        self.assertTrue(multi_analyzed['run']['has_upload_file'])
        self.assertEqual(multi_analyzed['run']['long_term']['baseline'], '2025Q4')
        self.assertEqual(self.web_app._anomaly_comparison_period(multi_analyzed['run']), '2026Q3 → 2026Q4')
        re_long = self.client.post('/api/anomaly/update-settings', json={
            'run_id': multi_analyzed['run_id'],
            'long_baseline': '26Q1',
        }).get_json()
        self.assertTrue(re_long['ok'], re_long)
        self.assertEqual(re_long['run']['long_term']['baseline'], '2026Q1')
        self.assertEqual(re_long['run']['long_term']['how'], 'preferred')

        with mock.patch.object(self.web_app, 'current_task_owner_key', return_value='someone-else'), \
                mock.patch.object(self.web_app, 'current_user_role', return_value='user'):
            blocked = self.client.post('/api/anomaly/update-settings', json={'run_id': run_id, 'min_gap': 2.0})
            self.assertEqual(blocked.status_code, 400)

    def test_delete_history_version_promote_and_remove_run(self):
        analyzed = self._analyze(kpi_file=(self.xlsx, 'qc.xlsx')).get_json()
        run_id = analyzed['run_id']
        with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(self.tmp.name)):
            r1 = self.client.post('/api/anomaly/report', data={'run_id': run_id, 'article_source': '__survey_only__'}).get_json()
            time.sleep(1.05)
            r2 = self.client.post('/api/anomaly/report', data={'run_id': run_id, 'article_source': '__survey_only__'}).get_json()
            time.sleep(1.05)
            r3 = self.client.post('/api/anomaly/report', data={'run_id': run_id, 'article_source': '__survey_only__'}).get_json()
        self.assertEqual(len(self.client.get('/api/anomaly/history').get_json()['items']), 3)

        with mock.patch.object(self.web_app, 'current_task_owner_key', return_value='someone-else'), \
                mock.patch.object(self.web_app, 'current_user_role', return_value='user'):
            self.assertEqual(
                self.client.post('/api/anomaly/delete-history', json={'run_id': run_id, 'generated_at': r1['generated_at']}).status_code,
                400,
            )

        del_arch = self.client.post('/api/anomaly/delete-history', json={'run_id': run_id, 'generated_at': r1['generated_at']}).get_json()
        self.assertTrue(del_arch['ok'], del_arch)
        self.assertEqual(del_arch['deleted'], 'version')
        items = self.client.get('/api/anomaly/history').get_json()['items']
        self.assertEqual([(i['generated_at'], i['current']) for i in items], [(r3['generated_at'], True), (r2['generated_at'], False)])

        del_cur = self.client.post('/api/anomaly/delete-history', json={'run_id': run_id, 'generated_at': r3['generated_at']}).get_json()
        self.assertTrue(del_cur['ok'], del_cur)
        self.assertEqual(del_cur['deleted'], 'current_version')
        self.assertEqual(del_cur['promoted_generated_at'], r2['generated_at'])
        items = self.client.get('/api/anomaly/history').get_json()['items']
        self.assertEqual([(i['generated_at'], i['current']) for i in items], [(r2['generated_at'], True)])
        self.assertEqual(self.client.get('/api/anomaly/run/' + run_id).get_json()['run']['last_report']['generated_at'], r2['generated_at'])

        del_last = self.client.post('/api/anomaly/delete-history', json={'run_id': run_id, 'generated_at': r2['generated_at']}).get_json()
        self.assertTrue(del_last['ok'], del_last)
        self.assertEqual(del_last['deleted'], 'run')
        self.assertEqual(self.client.get('/api/anomaly/history').get_json()['items'], [])
        self.assertEqual(self.client.get('/api/anomaly/run/' + run_id).status_code, 404)

    def test_quotes_template_download_and_ui_markers(self):
        tpl = self.client.get('/api/anomaly/quotes-template')
        self.assertEqual(tpl.status_code, 200)
        wb = load_workbook(io.BytesIO(tpl.data))
        self.assertIn('用户原声模板', wb.sheetnames)
        ws = wb['用户原声模板']
        self.assertEqual([ws.cell(1, c).value for c in range(1, 8)], [
            '平台（必填）', '题号（必填）', '外文原话（必填）',
            '中文译文（可选）', '用户画像（可选）', '细分人群（可选）', '本期/长线（可选）',
        ])
        self.assertEqual(ws.cell(2, 1).value, 'TikTok Shop')
        wb.close()

        home = self.client.get('/?country_code=mx').get_data(as_text=True)
        self.assertIn('核心工作台', home)
        self.assertIn('系统配置', home)
        view = self.client.get('/api/ui/nps?country_code=mx').get_json()['html']
        for marker in (
            'id="anomaly-ctx-strip"', 'id="anomaly-toast"',
            'id="anomaly-history-search"', 'id="anomaly-history-country"',
            '/api/anomaly/quotes-template', 'data-i18n="npsInitialDraft"',
        ):
            self.assertIn(marker, view)


def build_wave_workbook(path: Path, rows: dict, bases: dict, usage: float) -> None:
    """前后测汇总表：count 段 + % 段，列为人群。rows: {指标: {人群: 比例}}"""
    segments = ['total', 'user', 'nonuser', '25-34', '35-49', 'male', 'female']
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Summary'
    sheet.append(['count', *segments])
    sheet.append(['total base', *[bases[seg] for seg in segments]])
    sheet.append([])
    sheet.append(['%', *segments])
    sheet.append(['usage', usage, 1, 0, usage, usage, usage, usage])
    for code, values in rows.items():
        sheet.append([code, *[values[seg] for seg in segments]])
    workbook.save(path)


class WaveAndJapanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = {'total': 400, 'user': 160, 'nonuser': 240, '25-34': 140, '35-49': 260, 'male': 200, 'female': 200}
        post_base = {'total': 130, 'user': 45, 'nonuser': 85, '25-34': 45, '35-49': 85, 'male': 65, 'female': 65}
        pre_rows = {code: {'total': 0.30, 'user': 0.40, 'nonuser': 0.22, '25-34': 0.36, '35-49': 0.25, 'male': 0.29, 'female': 0.29}
                    for code in ['TR1(T4B)', 'R1(T4B)', 'U1(T4B)', 'SF1(T4B)', 'A9(T4B)']}
        post_rows = {code: {'total': 0.15, 'user': 0.18, 'nonuser': 0.12, '25-34': 0.10, '35-49': 0.17, 'male': 0.15, 'female': 0.15}
                     for code in pre_rows}
        self.prev = Path(self.tmp.name) / 'pre.xlsx'
        self.curr = Path(self.tmp.name) / 'post.xlsx'
        build_wave_workbook(self.prev, pre_rows, base, 0.41)
        build_wave_workbook(self.curr, post_rows, post_base, 0.35)

    def test_wave_pair_detects_broad_shift_and_segment_pairs(self):
        result = kpi_anomaly.analyze_kpi_file(self.curr, prev_path=self.prev, brand='TikTok')
        types = {a.type for a in result.anomalies}
        self.assertIn('broad_shift', types)
        self.assertIn('segment', types)
        top = result.anomalies[0]
        self.assertEqual(top.type, 'broad_shift')
        self.assertIn('reputation', top.directions)
        records = {(r.segment, r.question_id): r for r in result.records}
        self.assertEqual(records[('Total', 'TR1')].label, '信任（T4B）')
        self.assertTrue(records[('Total', 'TR1')].significant)
        self.assertNotIn(('Total', 'USAGE'), records)
        self.assertTrue(any('样本结构变化' in w for w in result.warnings))
        self.assertTrue(any('不足 100' in w for w in result.warnings))
        self.assertTrue(any('都达到 95% 显著' in w for w in result.warnings))

    def test_japan_keyword_plan_uses_japanese(self):
        result = kpi_anomaly.analyze_kpi_file(self.curr, prev_path=self.prev, brand='TikTok')
        text = kpi_anomaly.build_search_keyword_plan(result.anomalies, country_code='japan')['keyword_text']
        self.assertIn('anomaly_reputation_ja: (炎上', text)
        self.assertIn('anomaly_trust_safety_en:', text)
        self.assertNotIn('_es:', text)
        self.assertNotIn('Profeco', text)

    def test_prepare_rows_merges_duplicates_filters_brand_and_prioritises_window(self):
        rows = [
            {'title_original': 'EC自動出荷システム「LOGILESS」、TikTok Shop連携の累計出荷件数が110万件を突破：時事ドットコム', 'platform_label': 'TikTok Shop', 'published_at': '2026-10-28', 'article_url': 'https://a/1', 'article_body_excerpt': 'x' * 50},
            {'title_original': 'EC自動出荷システム「LOGILESS」、TikTok Shop連携の累計出荷件数が110万件を突破 - Yahoo!ニュース', 'platform_label': 'TikTok Shop', 'published_at': '2026-10-28', 'article_url': 'https://a/2', 'article_body_excerpt': 'x' * 500},
            {'title_original': '楽天のポイント改定', 'platform_label': 'Rakuten Ichiba', 'published_at': '2026-10-28', 'article_url': 'https://a/3'},
            {'title_original': 'TikTok の古いニュース', 'platform_label': 'TikTok Shop', 'published_at': '2026-01-01', 'article_url': 'https://a/4'},
            {'title_original': 'TikTok 新しい安全機能', 'platform_label': 'TikTok Shop', 'published_at': '2026-10-20', 'article_url': 'https://a/5', 'article_body_excerpt': 'y' * 10},
            {'title_original': 'TikTok 期間中の発表', 'platform_label': 'TikTok Shop', 'published_at': '2026-10-27', 'article_url': 'https://a/6'},
        ]
        stats = {}
        with mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
            prepared = anomaly_report.prepare_rows(rows, 'japan', stats, False, brands=['TikTok'], field_start=date(2026, 10, 26), field_end=date(2026, 11, 1))
        urls = [row['article_url'] for row in prepared]
        self.assertEqual(stats['brand_relevant_row_count'], 5)
        self.assertEqual(stats['near_duplicate_merged_count'], 1)
        self.assertNotIn('https://a/1', urls)  # 合并后保留正文更长的一篇
        self.assertEqual(urls[:2], ['https://a/2', 'https://a/6'])  # 访问期内的优先
        self.assertNotIn('https://a/4', urls)  # 访问期前 180 天以外
        merged = next(row for row in prepared if row['article_url'] == 'https://a/2')
        self.assertEqual(merged['_duplicate_count'], 2)

    def test_hydrate_initialises_stats(self):
        stats = {}
        rows = [{'title_original': 'TikTok 発表', 'platform_label': 'TikTok', 'published_at': '2026-10-27', 'article_url': 'https://a/1'}]

        def fake_enrich(rows, stats=None, **kwargs):
            stats['article_fetch_attempt_count'] += 1
            return rows
        with mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows), \
                mock.patch.object(anomaly_report.news_summary, 'enrich_rows_with_article_body', side_effect=fake_enrich):
            anomaly_report.prepare_rows(rows, 'japan', stats, True, brands=['TikTok'])
        self.assertEqual(stats['article_fetch_attempt_count'], 1)

    def test_japan_source_tiers_and_press_release(self):
        tier = anomaly_report.source_tier
        self.assertEqual(tier({'article_url': 'https://www.caa.go.jp/x'}, '', 'japan'), 'A')
        self.assertEqual(tier({'article_url': 'https://www.nikkei.com/x'}, '', 'japan'), 'C')
        self.assertEqual(tier({'title': 'TikTok：推荐功能 EU违法 | 每日新闻'}, '', 'japan'), 'C')
        self.assertEqual(tier({'title_original': 'プレスリリース：新サービス開始（PR TIMES） | 毎日新聞'}, '', 'japan'), 'D')
        self.assertEqual(tier({'article_url': 'https://www.reuters.com/x'}, '', 'japan'), 'C')

    def test_contradict_needs_direct_metric_and_multi_country_counts_as_local(self):
        anomaly = {'anomaly_id': 'A01', 'brands': ['TikTok'], 'items': []}
        rows = [{'_anomaly_article_id': f'N{i}', 'title': f't{i}', 'platform_label': 'TikTok'} for i in range(3)]
        ai = {
            'N0': {'event_date': '2026-10-28', 'geo_scope': 'national', 'matches': [{'anomaly_id': 'A01', 'explains_direction': False, 'scores': {'time': 2, 'geo': 2, 'metric': 1, 'evidence': 2, 'multi': 1}}]},
            'N1': {'event_date': '2026-10-28', 'geo_scope': 'national', 'matches': [{'anomaly_id': 'A01', 'explains_direction': False, 'scores': {'time': 2, 'geo': 2, 'metric': 2, 'evidence': 2, 'multi': 0}}]},
            'N2': {'event_date': '2026-10-29', 'geo_scope': 'multi_including_target', 'matches': [{'anomaly_id': 'A01', 'explains_direction': True, 'scores': {'time': 2, 'geo': 1, 'metric': 2, 'evidence': 2, 'multi': 1}}]},
        }
        cards, unused = anomaly_report.build_cards(rows, ai, {'A01': anomaly}, field_start=date(2026, 10, 26), field_end=date(2026, 11, 1), country_code='japan', country_label='日本')
        roles = {card['article_id']: card['role'] for card in cards}
        self.assertNotIn('N0', roles)
        self.assertEqual(roles['N1'], 'contradict')
        self.assertEqual(roles['N2'], 'main')
        self.assertEqual(next(c for c in cards if c['article_id'] == 'N2')['geo_label'], '包含日本的多国事件')


class SegmentNpsSheetTest(unittest.TestCase):
    ROWS = [
        ('SHEIN', None, None, 'Score', None, None, 'Gap', 'User base', None),
        ('G', 'NPS', None, '25Q4', '26Q3', 'trendline', 'Gap', '25Q4', '26Q3'),
        ('B', 'Total', 'Total', 43, 44.4, None, 1.4, 500, 500),
        ('C', 'Gender', 'Male', 41.8, 29.6, None, -12.2, 153, 152),
        ('C', None, 'Female', 43.5, 50.9, None, 7.4, 347, 348),
        ('F', 'Monthly Household Income', 'Low Income (10k -)', 48.7, 34.1, None, -14.6, 152, 129),
        ('F', None, 'Mid+High Income (10k +)', 40.5, 48.0, None, 7.5, 348, 371),
        ('K', 'Purchase user type', 'Old User', 'NA', None, None, None, 'NA', None),
        ('TTS', 'O', None, 'Score', None, None, 'Gap', 'User base', None),
        ('C', 'Gender', 'Male', 43.9, 42.1, None, -1.8, 196, 178),
        ('C', None, 'Female', 50, 55.6, None, 5.6, 304, 322),
    ]

    def test_parse_and_detect_segment_nps(self):
        records, warnings = kpi_anomaly.parse_segment_nps_sheet(self.ROWS)
        by_key = {(r.brand, r.segment): r for r in records}
        self.assertEqual(by_key[('SHEIN', '性别：男性')].gap, -12.2)
        self.assertEqual(by_key[('SHEIN', '收入：低收入')].n_curr, 129)
        self.assertIn(('TikTok Shop', '性别：女性'), by_key)
        self.assertNotIn(('SHEIN', 'Total'), {(r.brand, r.segment) for r in records})
        self.assertTrue(any('NA' in w for w in warnings))
        anomalies = kpi_anomaly.detect_segment_nps(records, 5.0)
        titles = [a.title for a in anomalies]
        self.assertIn('SHEIN：性别分人群 NPS 走势相反，男性 -12.2，女性 +7.4', titles)
        self.assertIn('SHEIN：收入分人群 NPS 走势相反，低收入 -14.6，中高收入 +7.5', titles)
        self.assertFalse(any(t.startswith('TikTok Shop') for t in titles))  # 差距不足 10 个百分点
        income = next(a for a in anomalies if '收入' in a.title)
        self.assertEqual(income.directions[0], 'price_promo')



class EuSurveyTemplateTest(unittest.TestCase):
    def test_eu_template_b_series_and_b6_5(self):
        for country in ['france', 'es', 'italy']:
            survey_map = kpi_anomaly.load_survey_dimensions(PROJECT_DIR / 'country_data' / country / 'source_survey.xlsx')
            self.assertGreaterEqual(len(survey_map), 58, country)
            self.assertEqual(survey_map['B6_5']['cn'], '平台发货及时')
            self.assertEqual(kpi_anomaly.question_dimension('B6_5', survey_map), 'Logistics')
            self.assertEqual(kpi_anomaly.question_dimension('B7_9', survey_map), 'Post-purchase service')
            self.assertEqual(kpi_anomaly.question_dimension('B1_1', survey_map), 'Product quality')
        self.assertEqual(kpi_anomaly.question_dimension('B3_1', {}), 'Price')
        self.assertEqual(kpi_anomaly.question_directions('B6_5', 'Logistics'), ['logistics', 'merchandise'])

    def test_mx_template_unchanged(self):
        survey_map = kpi_anomaly.load_survey_dimensions(PROJECT_DIR / 'country_data' / 'mx' / 'source_survey.xlsx')
        self.assertEqual(kpi_anomaly.question_dimension('C6_1', survey_map), 'Logistics')


class ReportSourceLabelTest(unittest.TestCase):
    def test_source_label_falls_back_to_domain(self):
        self.assertEqual(anomaly_report.source_label({'source_name': '每日新闻', 'article_url': 'https://mainichi.jp/a'}), '每日新闻')
        self.assertEqual(anomaly_report.source_label({'article_url': 'https://www.forbesjapan.com/articles/1'}), 'forbesjapan.com')
        self.assertEqual(anomaly_report.source_label({'article_url': 'https://news.google.com/rss/articles/x'}), '')
        self.assertEqual(anomaly_report._paren('', '2026-11-08'), '（2026-11-08）')
        self.assertEqual(anomaly_report._paren('', ''), '')



class JapanBrandAndRelevanceTest(unittest.TestCase):
    def test_brand_aliases(self):
        self.assertEqual(kpi_anomaly.canonical_brand('楽天'), 'Rakuten')
        self.assertEqual(kpi_anomaly.canonical_brand('Rakuten'), 'Rakuten')
        terms = anomaly_report.brand_terms(['Rakuten', 'Amazon'])
        self.assertIn('楽天', terms)
        self.assertIn('アマゾン', terms)
        self.assertTrue(anomaly_report.row_mentions_brand({'platform_label': 'Yahoo', 'title': '楽天市場の置き配「原則必須化」'}, terms))

    def test_relevant_rows_kept_first_when_over_limit(self):
        anomalies = [{'brands': ['Amazon'], 'directions': ['logistics']}]
        rows = [{'platform_label': 'Amazon', 'title': f'Amazon セール情報 {i}', 'published_at': '2026-10-28', 'article_url': f'https://a.jp/sale{i}', 'summary': 'x' * 500}
                for i in range(5)]
        rows.append({'platform_label': 'Amazon', 'title': 'Amazon配送に不満噴出 置き配で盗難も', 'published_at': '2026-09-10', 'article_url': 'https://a.jp/haisou', 'summary': ''})
        stats = {}
        with mock.patch.object(anomaly_report, 'MAX_REPORT_ROWS', 2),                 mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda r, *a, **k: list(r)):
            prepared = anomaly_report.prepare_rows(rows, 'japan', stats, False, brands=['Amazon'],
                                                   field_start=date(2026, 10, 26), field_end=date(2026, 11, 1), anomalies=anomalies)
        self.assertEqual(prepared[0]['article_url'], 'https://a.jp/haisou')

    def test_rows_found_by_anomaly_blocks_are_kept_first(self):
        rows = [{'platform_label': 'Amazon', 'title': f'Amazon セール情報 {i}', 'published_at': '2026-10-28', 'article_url': f'https://a.jp/sale{i}',
                 'summary': 'x' * 500, 'search_query_label': 'related_news_3'} for i in range(5)]
        rows.append({'platform_label': 'Amazon', 'title': 'Amazon の発表', 'published_at': '2026-09-10', 'article_url': 'https://a.jp/target',
                     'summary': '', 'search_query_label': 'anomaly_logistics_down_ja'})
        stats = {}
        with mock.patch.object(anomaly_report, 'MAX_REPORT_ROWS', 2), \
                mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda r, *a, **k: list(r)):
            prepared = anomaly_report.prepare_rows(rows, 'japan', stats, False, brands=['Amazon'],
                                                   field_start=date(2026, 10, 26), field_end=date(2026, 11, 1))
        self.assertEqual(prepared[0]['article_url'], 'https://a.jp/target')
        self.assertEqual((stats['anomaly_block_row_count'], stats['anomaly_block_selected_count']), (1, 1))

    def test_anomaly_blocks_are_searched_for_their_platforms_in_every_recall_mode(self):
        import xlsx_source_test
        blocks = xlsx_source_test.parse_anomaly_search_blocks(json.dumps([
            {'label': 'anomaly_after_sales_down_es', 'block': '(devoluciones OR reembolsos) (quejas OR retrasos)', 'brands': ['TikTok Shop']},
            {'label': 'external_refund_es', 'block': '(devoluciones OR reembolsos) (demora OR plazo)', 'brands': []},
        ]))
        self.assertEqual(xlsx_source_test.parse_anomaly_search_blocks('not json'), [])
        for mode in ('global', 'balanced', 'strict'):
            tasks = xlsx_source_test.build_promo_search_tasks(None, 'both', None, country_code='mx', recall_mode=mode,
                                                              report_ranking_enabled=False, anomaly_blocks=blocks)
            mine = [t for t in tasks if t['query_label'] in ('anomaly_after_sales_down_es', 'external_refund_es')]
            self.assertEqual(len(mine), 2, mode)  # 只用 Google，每块一次
            brand_task = next(t for t in mine if t['query_label'] == 'anomaly_after_sales_down_es')
            self.assertEqual((brand_task['engine'], brand_task['platform_label'], brand_task['task_type']), ('google', 'TikTok Shop', 'related_news'))
            self.assertIn('(devoluciones OR reembolsos) (quejas OR retrasos)', brand_task['query'])
            self.assertIn('TikTok', brand_task['query'])
            topic = next(t for t in mine if t['query_label'] == 'external_refund_es')
            self.assertEqual((topic['task_type'], topic['query_strategy']), ('topic_recall', 'external_refund'))
            self.assertNotIn('TikTok', topic['query'])

    def test_keyword_plan_blocks_carry_the_moving_platforms(self):
        targets = [
            {'anomaly_id': 'P0001', 'type': '平台归因', 'brands': ['TikTok Shop'], 'directions': ['content'], 'items': [{'brand': 'TikTok Shop', 'gap': -2.0}]},
            {'anomaly_id': 'P0002', 'type': '平台归因', 'brands': ['Amazon'], 'directions': ['logistics'], 'items': [{'brand': 'Amazon', 'gap': 2.0}]},
        ]
        plan = kpi_anomaly.build_search_keyword_plan(targets, country_code='mx')
        by_label = {b['label']: b for b in plan['blocks']}
        self.assertEqual(by_label['anomaly_content_down_es']['brands'], ['TikTok Shop'])
        self.assertEqual(by_label['anomaly_logistics_up_es']['brands'], ['Amazon'])
        self.assertTrue(all(b['brands'] == [] for b in plan['blocks'] if b['label'].startswith('external_')))

    def test_unclear_local_check_keeps_card_but_opposite_downgrades(self):
        import local_nli
        target = {'p': {'items': [dict(brand='Amazon', question_id='C6_1', label='送货速度快', gap=2.0),
                                  dict(brand='Amazon', question_id='C6_2', label='配送服务可靠', gap=2.0)]}}
        rows = {'n': {'article_body_excerpt': 'Amazon México lanzó entregas en horas.'}}
        for statuses, role in [(['unclear', 'unclear'], 'main'), (['aligned', 'unclear'], 'main'), (['aligned', 'opposite'], 'review'),
                               (['no_body', 'no_body'], 'review')]:
            card = dict(article_id='n', anomaly_id='p', role='main', role_label='主要证据')
            results = iter([{'status': s} for s in statuses])
            with mock.patch.object(local_nli, 'judge', side_effect=lambda *a, **k: next(results)):
                local_nli.review_cards([card], rows, target, lambda row, brand: True, 'mx')
            self.assertEqual(card['role'], role, statuses)
        card = dict(article_id='n', anomaly_id='p', role='support', role_label='辅助证据')
        local_nli.review_cards([card], rows, target, lambda row, brand: False, 'mx')
        self.assertEqual(card['role'], 'review')  # 新闻里找不到这个品牌

    def test_reports_of_the_same_event_are_recognised(self):
        same = platform_attribution.same_event
        a = {'event_date': '2026-06-17', 'key_fact': 'TikTok Shop称Hot Sale 2026墨西哥表现同比增长超8倍，LIVE场次和创作者大幅增加',
             'title': 'TikTok Shop在Hot Sale期间在Live Commerce推动下增长8倍 | DPL News'}
        b = {'event_date': '2026-06-17', 'key_fact': 'TikTok Shop称Hot Sale 2026在墨西哥借Live Commerce实现总表现同比超8倍增长',
             'title': 'TikTok Shop 的 Hot Sale 在 Live Commerce 的推动下增长了 8 倍'}
        c = {'event_date': '2026-06-17', 'key_fact': 'Mercado Libre宣布在墨西哥投资46亿美元强化物流', 'title': 'Mercado Libre 宣布今年将在墨西哥投资 46 亿美元'}
        self.assertTrue(same(a, b))
        self.assertFalse(same(a, c))

    def test_multiword_local_terms_are_quoted_in_queries(self):
        import research_context
        query = research_context.LOCALIZED['rival'][2]['es']
        self.assertIn('"envío gratis"', query)
        self.assertIn('"entrega al día siguiente"', query)
        self.assertIn('(cambia OR sube OR cancela)', query)


class AllCountriesContentTest(unittest.TestCase):
    """每个内置国家都要有当地语言关键词、当地机构词、来源分级、品牌写法和可识别的问卷题号。"""

    def setUp(self):
        import country_config
        self.country_config = country_config
        self.codes = country_config.available_country_codes()

    def test_every_country_has_languages_terms_and_tiers(self):
        self.assertGreaterEqual(len(self.codes), 21)
        for code in self.codes:
            with self.subTest(country=code):
                languages = kpi_anomaly.country_languages(code)
                self.assertIn(code, kpi_anomaly.COUNTRY_LANGUAGES)
                for direction in kpi_anomaly.DIRECTIONS:
                    for language in languages:
                        self.assertTrue(kpi_anomaly.direction_terms(direction, language, code), f'{code} {direction} {language}')
                self.assertTrue(kpi_anomaly.COUNTRY_LOCAL_TERMS.get(code))
                self.assertTrue(anomaly_report.SOURCE_TIERS.get(code, {}).get('domains', {}).get('A'))
                self.assertTrue(anomaly_report.SOURCE_TIERS[code]['domains'].get('C'))

    def test_every_country_survey_question_maps_to_a_direction(self):
        root = Path(anomaly_report.__file__).resolve().parent / 'country_data'
        for code in self.codes:
            with self.subTest(country=code):
                survey = kpi_anomaly.load_survey_dimensions(root / code / 'source_survey.xlsx')
                questions = [q for q in survey if re.match(r'^[BCD]\d+_\d+$', q)]
                self.assertGreaterEqual(len(questions), 40)
                for question in questions:
                    dimension = kpi_anomaly.question_dimension(question, survey)
                    self.assertIn(dimension, kpi_anomaly.DIMENSION_DIRECTIONS, f'{code} {question}')

    def test_default_platforms_have_news_aliases(self):
        for code in self.codes:
            for label in self.country_config.get_country_config(code).get('available_platform_labels') or []:
                if label == 'merciasdad':
                    continue
                with self.subTest(country=code, platform=label):
                    self.assertIn(kpi_anomaly.canonical_brand(label), kpi_anomaly.BRAND_SEARCH_ALIASES)

    def test_keyword_plan_uses_local_language_and_local_terms(self):
        anomalies = [{'anomaly_id': 'A01', 'rank_group': 'main', 'directions': ['policy', 'price_promo'], 'brands': ['Shopee']}]
        expected = {
            'kr': ('ko', '공정거래위원회'), 'br': ('pt', '"Remessa Conforme"'), 'germany': ('de', 'Bundeskartellamt'), 'france': ('fr', 'DGCCRF'),
            'id': ('id', 'Kemendag'), 'th': ('th', 'กรมศุลกากร'), 'vn': ('vi', '"Bộ Công Thương"'), 'cn': ('zh', '市场监管总局'),
            'tr': ('tr', '"Rekabet Kurumu"'), 'pl': ('pl', 'UOKiK'), 'nl': ('nl', 'ACM'), 'italy': ('it', 'AGCM'), 'es': ('es', 'CNMC'),
            'gb': ('en', 'CMA'), 'us': ('en', 'FTC'), 'au': ('en', 'ACCC'), 'sg': ('en', 'CCCS'), 'ph': ('en', 'DTI'), 'my': ('en', 'KPDN'),
        }
        for code, (language, local_term) in expected.items():
            with self.subTest(country=code):
                plan = kpi_anomaly.build_search_keyword_plan(anomalies, country_code=code)
                blocks = {block['label']: block['block'] for block in plan['blocks']}
                self.assertIn(f'anomaly_policy_{language}', blocks)
                self.assertIn(local_term, blocks[f'anomaly_policy_{language}'])
                self.assertIn(f'anomaly_price_promo_{language}', blocks)
        # 西班牙不能带墨西哥的机构名
        spain = kpi_anomaly.build_search_keyword_plan(anomalies, country_code='es')['keyword_text']
        self.assertNotIn('Profeco', spain)
        self.assertNotIn('Buen Fin', spain)

    def test_d_series_fallback_and_overrides(self):
        self.assertEqual(kpi_anomaly.question_dimension('D6_2', {}), 'Logistics')
        self.assertEqual(kpi_anomaly.question_dimension('D4_9', {}), 'Content')
        self.assertIn('logistics', kpi_anomaly.question_directions('D3_3', 'Price'))
        self.assertEqual(kpi_anomaly.question_directions('D7_11', 'Post-purchase service'), ['trust_safety'])

    def test_brand_writing_in_other_countries(self):
        self.assertEqual(kpi_anomaly.canonical_brand('쿠팡'), 'Coupang')
        self.assertEqual(kpi_anomaly.canonical_brand('拼多多'), 'Pinduoduo')
        self.assertEqual(kpi_anomaly.canonical_brand('IG'), 'Instagram')
        self.assertEqual(kpi_anomaly.canonical_brand('Magalu'), 'Magazine Luiza')
        terms = anomaly_report.brand_terms(['Coupang', 'IG', 'bol'])
        self.assertTrue(anomaly_report.row_mentions_brand({'platform_label': 'Temu', 'title': '쿠팡, 새벽배송 확대'}, terms))
        self.assertTrue(anomaly_report.row_mentions_brand({'platform_label': 'bol', 'title': 'Bezorging vertraagd'}, terms))
        # 两三个字母的简称不能在别的单词里误命中
        self.assertFalse(anomaly_report.row_mentions_brand({'platform_label': 'Temu', 'title': 'Big symbol of digital change'}, terms))

    def test_source_tier_by_country(self):
        cases = [
            ('kr', 'https://www.ftc.go.kr/news/1', 'A'), ('kr', 'https://www.yna.co.kr/view/1', 'C'),
            ('germany', 'https://www.bundeskartellamt.de/x', 'A'), ('germany', 'https://www.verbraucherzentrale.de/x', 'B'),
            ('br', 'https://www.gov.br/receitafederal/x', 'A'), ('br', 'https://g1.globo.com/economia/x', 'C'),
            ('id', 'https://www.kemendag.go.id/x', 'A'), ('id', 'https://money.kompas.com/x', 'C'),
            ('gb', 'https://www.gov.uk/government/news/x', 'A'), ('gb', 'https://www.which.co.uk/news/x', 'B'),
            ('au', 'https://www.accc.gov.au/media-release/x', 'A'), ('cn', 'https://www.samr.gov.cn/x', 'A'),
            ('th', 'https://www.bangkokpost.com/business/x', 'C'), ('vn', 'https://vnexpress.net/x', 'C'),
        ]
        for code, url, tier in cases:
            with self.subTest(url=url):
                self.assertEqual(anomaly_report.source_tier({'article_url': url, 'title': 'x'}, '', code), tier)

    def test_relevance_terms_only_use_country_languages(self):
        anomalies = [{'brands': ['Coupang'], 'directions': ['logistics']}]
        korea = anomaly_report.anomaly_relevance_terms(anomalies, 'kr')[0][1]
        self.assertIn('배송', korea)
        self.assertIn('delivery', korea)
        self.assertIn('快递', korea)
        self.assertNotIn('entregas', korea)
        self.assertNotIn('置き配', korea)


def _save_sheets(path, sheets):
    """sheets: [(表名, [行, ...])]，按顺序写进一个工作簿。"""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets:
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return path


def _lookup_rows(periods, brands, *, lead=1, values=None, gap_label='{b}-{a}', question_prefix='', with_rank=False):
    """造一张看数表：lead 个空列 + 类别 / 题号 / CN / EN，后面每个品牌一块（各期 + GAP）。

    values: {品牌: {题号: [各期数值]}}；题号 'NPS'、'N' 分别是 NPS 行和样本量行。
    """
    left = lead + 4
    width = len(periods) + 1
    brand_row = [None] * left
    score_row = [None] * left
    period_row = [None] * left
    for brand in brands:
        brand_row += [brand] + [None] * (width - 1)
        score_row += ['Score'] + [None] * (len(periods) - 1) + ['当期GAP']
        period_row += list(periods) + [gap_label.format(a=periods[-2] if len(periods) > 1 else periods[-1], b=periods[-1])]
    if with_rank:
        # 右侧的排名区：品牌名写在期次行上一行，容易被误认成品牌表头
        brand_row += ['Rank'] + [None] * (len(brands) - 1)
        score_row += list(brands)
        period_row += [periods[-1]] + [None] * (len(brands) - 1)

    def data_row(head, question):
        row = list(head)
        for brand in brands:
            numbers = list((values or {}).get(brand, {}).get(question, [None] * len(periods)))
            row += numbers + [None]
        return row

    rows = [brand_row, score_row, period_row]
    rows.append(data_row([None] * lead + [None, 'Sample size', None, None], 'N'))
    rows.append(data_row([None] * lead + [None, 'NPS', None, None], 'NPS'))
    rows.append([None] * lead + ['类别', '题号', 'CN', 'EN Metrics'])
    questions = [q for q in next(iter((values or {'': {}}).values())) if q not in {'N', 'NPS'}]
    for question in questions:
        rows.append(data_row([None] * lead + ['核心指标Key', question_prefix + question, f'指标{question}', f'Metric {question}'], question))
    return rows


class PlatformAttributionTest(unittest.TestCase):
    def test_three_period_report_and_quote_scope(self):
        values = {'TTS': {'N': [500]*3, 'NPS': [30, 32.4, 34.6], 'C6_1': [40, 45, 43]},
                  'Amazon': {'N': [500]*3, 'NPS': [40, 40, 40], 'C6_1': [30, 34, 36]}}
        with tempfile.TemporaryDirectory() as folder:
            path = _save_sheets(Path(folder) / 'metrics.xlsx', [('看数', _lookup_rows(['25Q4', '26Q2', '26Q3'], list(values), values=values))])
            run = kpi_anomaly.analyze_kpi_file(path).to_dict()
            run.update(survey_only=True, respondent_quotes='TTS\tC6_1\tSlower delivery.\t送货变慢了。')
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)):
                result = anomaly_report.generate_anomaly_report([], run, country_code='br', api_settings={}, hydrate_article_body=False)
            briefs = {b['platform']: b['attribution'] for b in result.platform_briefs}
            self.assertIn('✅本季度变化', briefs['TikTok Shop'])
            self.assertIn('✅长线看', briefs['TikTok Shop'])
            self.assertIn('NPS本期提升+2.2pt', briefs['TikTok Shop'])
            self.assertIn('与25Q4相比，TikTok Shop NPS提升+4.6pt', briefs['TikTok Shop'])
            self.assertIn('(本期下降-2 pt，双期增长+3 pt)', briefs['TikTok Shop'])
            self.assertIn('Slower delivery.', briefs['TikTok Shop'])
            self.assertNotIn('Slower delivery.', briefs['Amazon'])
            # 无证据时归因句留空（2026-12-25 产品要求：没有证据就不写防御性套话），指标行照列。
            self.assertNotIn('暂缺可核对的解释材料', briefs['Amazon'])
            workbook = load_workbook(result.excel_output_path)
            self.assertEqual(workbook.sheetnames[0], '平台归因')
            self.assertEqual([c.value for c in workbook.active[1]], ['平台', '归因', '来源链接'])
            # Excel 归因列逐行等于页面 / 复制的纯文本；平台名纵向合并
            tts = next(b for b in result.platform_briefs if b['platform'] == 'TikTok Shop')
            sheet = workbook.active
            tts_rows = [str(sheet.cell(r, 2).value) for r in range(2, sheet.max_row + 1)
                        if any(rng.min_row <= r <= rng.max_row and sheet.cell(rng.min_row, 1).value == 'TikTok Shop' for rng in sheet.merged_cells.ranges)]
            self.assertEqual(tts_rows, tts['attribution'].split('\n'))
            workbook.close()
            rich_book = load_workbook(result.excel_output_path, rich_text=True)
            from openpyxl.cell.rich_text import CellRichText
            self.assertTrue(any(isinstance(c.value, CellRichText) for c in rich_book.active['B']))
            rich_book.close()
            with zipfile.ZipFile(result.word_output_path) as archive:
                self.assertIn('NPS提升+4.6pt', re.sub(r'<[^>]+>', '', archive.read('word/document.xml').decode()))

    def test_quote_with_own_signature_is_not_signed_twice(self):
        rows = [{'brand': 'TikTok Shop', 'question_id': 'C6_1'}]
        signed = platform_attribution.parse_quotes('TTS\tC6_1\tFaster now.\t现在更快了。——TTS用户，Female, 25-34', rows)
        self.assertEqual(signed['TikTok Shop', 'C6_1', kpi_anomaly.SEGMENT_TOTAL, 'current'], ['Faster now.现在更快了。——TTS用户，Female, 25-34'])
        plain = platform_attribution.parse_quotes('TTS\tC6_1\tFaster now.\t现在更快了。\tFemale, 25-34', rows)
        self.assertEqual(plain['TikTok Shop', 'C6_1', kpi_anomaly.SEGMENT_TOTAL, 'current'], ['Faster now.现在更快了。——TikTok Shop用户，Female, 25-34'])

    def test_headline_leads_with_declines_when_nps_falls(self):
        def row(qid, dimension, label, gap):
            return {'brand': 'SHEIN', 'question_id': qid, 'label': label, 'dimension_zh': dimension, 'gap': gap}
        groups = {('商品质量', 'down', ''): [(row('C1_1', '商品质量', '商品质量好', -5.4), -5.4)],
                  ('价格与促销', 'up', ''): [(row('C4_1', '价格与促销', '价格有竞争力', 1.8), 1.8)]}
        section = dict(brand='SHEIN', segment=kpi_anomaly.SEGMENT_TOTAL, horizon='current', period='26Q3 → 26Q4', base_period='26Q3',
                       curr_period='26Q4', title='本季度变化', nps=-2.8, groups=groups, targets=[])
        text = platform_attribution.compose([section], [], {})[0]['attribution']
        self.assertIn('SHEIN NPS本期下降-2.8pt，同期商品质量好下降5.4pt，价格有竞争力上升1.8pt', text)
        self.assertNotIn('主要提升在', text)

    def test_platform_evidence_is_linked_and_detailed(self):
        """平台归因段的新闻：来源标签带链接，Word 里列出新闻内容，Excel 证据卡里查得到。"""
        values = {'TTS': {'N': [500]*3, 'NPS': [30, 32.4, 34.6], 'C6_1': [40, 45, 49]},
                  'Amazon': {'N': [500]*3, 'NPS': [40, 40, 40], 'C6_1': [30, 34, 36]}}
        detail = 'TikTok Shop 宣布在巴西新增 3 个仓库，圣保罗地区订单改为次日送达。'

        def fake_api(messages):
            data = json.loads(messages[1]['content'])
            targets = [a['anomaly_id'] for a in data['anomalies'] if a['anomaly_id'].startswith('P') and 'TikTok Shop' in a['brands']]
            return {'items': [{
                'article_id': article['article_id'], 'event_date': '2026-06-01', 'geo_scope': 'national', 'source_tier': 'C',
                'key_fact': 'TikTok Shop 在巴西新增 3 个仓库', 'news_detail': detail,
                'matches': [{'anomaly_id': aid, 'sentence_id': 's1', 'explains_direction': True, 'mechanism': '仓配扩容可能有助于提升配送速度感知',
                             'scores': dict(zip(anomaly_report.SCORE_KEYS, [2, 2, 2, 2, 1]))} for aid in targets],
            } for article in data['articles']]}

        url = 'https://example.com.br/tts-armazens'
        news = [{'article_id': '1', 'platform_label': 'TikTok Shop', 'title': 'TikTok Shop amplia armazéns no Brasil', 'published_at': '2026-06-02',
                 'article_body_excerpt': 'TikTok Shop abre três armazéns no Brasil e promete entrega no dia seguinte em São Paulo.', 'content_access':'body',
                 'source_name': 'Exame', 'article_url': url, 'summary': 'TikTok Shop abre três armazéns e promete entrega no dia seguinte.'}]
        with tempfile.TemporaryDirectory() as folder:
            path = _save_sheets(Path(folder) / 'metrics.xlsx', [('看数', _lookup_rows(['25Q4', '26Q2', '26Q3'], list(values), values=values))])
            run = kpi_anomaly.analyze_kpi_file(path).to_dict()
            run.update(country_label='巴西', source_filename='', field_start='2026-07-01', field_end='2026-08-25')
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)), \
                    mock.patch.object(anomaly_report.local_nli, 'review_cards', return_value={'counts': {}}), \
                    mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
                result = anomaly_report.generate_anomaly_report(news, run, country_code='br', api_settings={}, hydrate_article_body=False, call_api=fake_api)
            self.assertEqual(result.stats['attribution_card_count'], 1)
            brief = next(b for b in result.platform_briefs if b['platform'] == 'TikTok Shop')
            # rich 和纯文字内容一致，来源标签带链接
            self.assertEqual(platform_attribution.brief_text(brief['rich']), brief['attribution'])
            linked = [seg for line in brief['rich'] for seg in line['segments'] if seg.get('url')]
            self.assertTrue(linked)
            self.assertTrue(all(seg['text'] == '媒体' and seg['url'] == url for seg in linked))
            with zipfile.ZipFile(result.word_output_path) as archive:
                document = archive.read('word/document.xml').decode('utf-8')
                relationships = archive.read('word/_rels/document.xml.rels').decode('utf-8')
            self.assertIn(url, relationships)
            self.assertIn('<w:hyperlink r:id=', document)
            self.assertIn('新闻依据（1 条）', document)
            self.assertEqual(document.count(detail), 1)  # 同一条新闻对应本期和长线两个组，只列一次
            self.assertIn('对应指标：', document)
            self.assertNotIn('数据来源：（', document)  # 没有文件名时不留空括号
            # 阅读说明在平台归因之前；一级标题连续编号
            self.assertLess(document.index('阅读说明</w:t>'), document.index('一、平台归因</w:t>'))
            headings = re.findall(r'<w:pStyle w:val="Heading1"/></w:pPr><w:bookmarkStart[^>]*/><w:r><w:t[^>]*>([^<]*)</w:t>', document)
            numbered = [h for h in headings if '、' in h[:2]]
            self.assertEqual([h[0] for h in numbered], list('一二三四五六七八九十'[:len(numbered)]))
            workbook = load_workbook(result.excel_output_path)
            sheet = workbook['证据卡']
            header = [c.value for c in sheet[1]]
            evidence = [dict(zip(header, [c.value for c in row])) for row in sheet.iter_rows(min_row=2)]
            workbook.close()
            platform_rows = [r for r in evidence if str(r['现象编号']).startswith('P')]
            self.assertTrue(platform_rows)
            self.assertEqual(platform_rows[0]['新闻内容'], detail)
            self.assertEqual(platform_rows[0]['链接'], url)
            self.assertIn('TikTok Shop', platform_rows[0]['平台归因组'])

    def test_group_claim_is_synthesized_and_word_uses_platform_table(self):
        """同一组的新闻和原声合成一句归因；Word 里平台归因是“平台 | 归因”两列表格。"""
        values = {'TTS': {'N': [500]*2, 'NPS': [30, 34.6], 'C6_1': [40, 49]},
                  'Amazon': {'N': [500]*2, 'NPS': [40, 40], 'C6_1': [30, 30.2]}}
        claim = 'TTS持续扩建本地仓并缩短履约链路，有助于提升用户对配送速度的感知'
        seen_groups = []

        def fake_api(messages):
            data = json.loads(messages[1]['content'])
            if 'groups' in data:  # 归因句合成
                seen_groups.extend(data['groups'])
                return {'claims': [{'group_id': g['group_id'], 'claim': claim + '。'} for g in data['groups']]
                        + [{'group_id': 'P9999', 'claim': '不存在的组不应被采用'}]}
            targets = [a['anomaly_id'] for a in data['anomalies'] if a['anomaly_id'].startswith('P') and 'TikTok Shop' in a['brands']]
            return {'items': [{
                'article_id': article['article_id'], 'event_date': '2026-06-01', 'geo_scope': 'national', 'source_tier': 'C',
                'key_fact': 'TikTok Shop 在巴西新增 3 个仓库', 'news_detail': '新增 3 个仓库。',
                'matches': [{'anomaly_id': aid, 'sentence_id': 's1', 'explains_direction': True, 'mechanism': '逐条机制不应出现在归因句里',
                             'scores': dict(zip(anomaly_report.SCORE_KEYS, [2, 2, 2, 2, 1]))} for aid in targets],
            } for article in data['articles']]}

        news = [{'article_id': '1', 'platform_label': 'TikTok Shop', 'title': 'TikTok Shop amplia armazéns', 'published_at': '2026-06-02',
                 'article_body_excerpt': 'TikTok Shop abre três armazéns no Brasil e promete entrega no dia seguinte em São Paulo.', 'content_access':'body',
                 'source_name': 'Exame', 'article_url': 'https://example.com.br/a', 'summary': 'TikTok Shop abre três armazéns.'}]
        with tempfile.TemporaryDirectory() as folder:
            path = _save_sheets(Path(folder) / 'metrics.xlsx', [('看数', _lookup_rows(['26Q2', '26Q3'], list(values), values=values))])
            run = kpi_anomaly.analyze_kpi_file(path).to_dict()
            run.update(country_label='巴西', respondent_quotes='TTS\tC6_1\tDelivery is faster.\t配送更快了。')
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)), \
                    mock.patch.object(anomaly_report.local_nli, 'review_cards', return_value={'counts': {}}), \
                    mock.patch.object(anomaly_report.news_summary, 'filter_summary_country_relevant_rows', side_effect=lambda rows, code, stats=None: rows):
                result = anomaly_report.generate_anomaly_report(news, run, country_code='br', api_settings={}, hydrate_article_body=False, call_api=fake_api)
            with zipfile.ZipFile(result.word_output_path) as archive:
                document = archive.read('word/document.xml').decode('utf-8')
        self.assertEqual(len(seen_groups), 1)
        self.assertEqual(seen_groups[0]['news'][0]['fact'], 'TikTok Shop 在巴西新增 3 个仓库')
        self.assertTrue(any('Delivery is faster.' in quote for quote in seen_groups[0]['respondent_quotes']))
        self.assertEqual(result.stats['claim_written_count'], 1)
        text = next(b for b in result.platform_briefs if b['platform'] == 'TikTok Shop')['attribution']
        self.assertIn(f'：{claim}(①TikTok Shop 在巴西新增 3 个仓库 媒体②Delivery is faster.', text)
        self.assertNotIn('逐条机制不应出现在归因句里', text)
        self.assertNotIn('不存在的组', text)
        # 表格：表头“平台 | 归因”，平台名在左列并进入目录
        table = document[document.index('<w:tbl>'):document.index('</w:tbl>')]
        self.assertLess(table.index('>平台<'), table.index('>归因<'))
        self.assertIn('<w:pStyle w:val="Heading2"/>', table)
        self.assertIn(claim, table)
        self.assertNotIn('新闻依据（', table)
        self.assertIn('平台归因的新闻依据', document[document.index('</w:tbl>'):])

    def test_keyword_plan_searches_for_reasons_behind_rises_and_falls(self):
        """检索词不能只有平台名：下降的指标组配“投诉、延迟”，上升的配“推出、扩张”。"""
        def target(aid, direction, gap):
            return {'anomaly_id': aid, 'type': '平台归因', 'brands': ['TikTok Shop'], 'directions': [direction],
                    'items': [{'brand': 'TikTok Shop', 'question_id': 'C6_1', 'label': 'x', 'gap': gap}]}
        plan = kpi_anomaly.build_search_keyword_plan(
            [target('P0001', 'after_sales', -2.0), target('P0002', 'logistics', 2.2), target('P0003', 'policy', 2.0)], country_code='mx')
        blocks = {block['label']: block for block in plan['blocks']}
        self.assertIn('anomaly_after_sales_es', blocks)  # 原有的主题块还在
        down = blocks['anomaly_after_sales_down_es']
        self.assertIn('devoluciones', down['block'])
        self.assertIn('quejas', down['block'].split(') (')[1])
        self.assertEqual(down['anomaly_ids'], ['P0001'])
        up = blocks['anomaly_logistics_up_es']
        self.assertIn('entregas', up['block'])
        self.assertIn('amplía', up['block'].split(') (')[1])
        self.assertNotIn('anomaly_after_sales_up_es', blocks)
        self.assertNotIn('anomaly_logistics_down_es', blocks)
        self.assertFalse(any(label.startswith('anomaly_policy_up') for label in blocks))
        self.assertIn('anomaly_after_sales_down_es: ', plan['keyword_text'])

    def test_headline_and_summary_from_model_are_validated(self):
        request = [{'section_id': 'S1', 'nps_change': '+2.2pt'}, {'section_id': 'S2', 'nps_change': '+4.6pt', 'nps_change_latest_period_only': '+2.2pt'}]
        parsed = platform_attribution.parse_headlines({'headlines': [
            {'section_id': 'S1', 'headline': 'TTS NPS本期提升+2.2pt，同期配送速度和售后体验有所改善。'},
            {'section_id': 'S2', 'headline': '与25Q4相比，TTS稳步提升，NPS提升+5pt，主要在配送上有所改善'},   # 数值不对
            {'section_id': 'S9', 'headline': 'TTS NPS本期提升+2.2pt，主要提升在配送速度上'},                # 不认识的段落
        ]}, request)
        self.assertEqual(parsed, {'S1': 'TTS NPS本期提升+2.2pt，同期配送速度和售后体验有所改善'})
        causal = platform_attribution.parse_headlines({'headlines': [
            {'section_id': 'S1', 'headline': 'TTS NPS本期提升+2.2pt，主要受配送体验改善影响。'},
        ]}, request)
        self.assertEqual(causal, {})
        sections = [{'brand': 'TTS', 'nps': 2.2, 'horizon': 'current', 'segment': kpi_anomaly.SEGMENT_TOTAL},
                    {'brand': 'Amazon', 'nps': -1.0, 'horizon': 'current', 'segment': kpi_anomaly.SEGMENT_TOTAL}]
        self.assertTrue(platform_attribution.summary_messages(sections, '巴西'))
        self.assertIsNone(platform_attribution.summary_messages(sections[:1], '巴西'))
        self.assertEqual(platform_attribution.parse_summary({'summary': 'TTS 的 NPS 上升幅度最大，Amazon 有所回落'}, sections), 'TTS 的 NPS 上升幅度最大，Amazon 有所回落')
        self.assertEqual(platform_attribution.parse_summary({'summary': 'TTS 的 NPS 提升 +9.9 pt，上升幅度最大'}, sections), '')

    def test_rich_lines_follow_the_deliverable_format(self):
        """长线：小标题、加粗总述（数值着色）、指标名加粗、升降着色、依据灰色斜体、多个来源并列。"""
        row = {'brand': 'Shopee', 'question_id': 'C6_1', 'label': '配送速度快', 'gap': 2.0}
        down = {'brand': 'Shopee', 'question_id': 'C7_1', 'label': '退款速度快', 'gap': -2.0}
        groups = {('物流配送', 'up', ''): [(row, 3.6)], ('售后服务', 'down', ''): [(down, -2.6)]}
        section = dict(brand='Shopee', segment=kpi_anomaly.SEGMENT_TOTAL, horizon='long', period='25Q4 → 26Q3', base_period='25Q4',
                       curr_period='26Q3', title='长线看', nps=1.4, groups=groups,
                       targets=[('P0001', 'up', groups['物流配送', 'up', ''], False), ('P0002', 'down', groups['售后服务', 'down', ''], False)])

        def card(url, tier):
            return {'anomaly_id': 'P0001', 'role': 'main', 'total_score': 9, 'key_fact': 'Shopee 新增 10 个物流中心', 'url': url,
                    'source_tier': tier, 'mechanism': '物流扩张', 'role_reason': ''}
        brief = platform_attribution.compose([section], [card('https://a.example/1', 'B'), card('https://b.example/2', 'C'), card('https://c.example/3', 'D')], {},
                                             {'P0001': 'Shopee 持续扩建物流中心，带动配送时效感知提升'}, {'S1': '与25Q4相比，SHP整体改善有限：NPS提升+1.4pt，主要在配送速度上有所提升'})[0]
        kinds = [line['kind'] for line in brief['rich']]
        self.assertEqual(kinds, ['title', 'headline', 'group', 'group'])
        headline = brief['rich'][1]['segments']
        self.assertEqual([seg['style'] for seg in headline], ['bold', 'up', 'bold'])
        self.assertEqual(headline[1]['text'], '+1.4pt')
        up = brief['rich'][2]['segments']
        self.assertEqual((up[0]['text'], up[0]['style']), ('[+] ', 'up'))
        self.assertEqual((up[1]['text'], up[1]['style']), ('配送速度快', 'bold'))
        self.assertEqual([(seg['text'], seg['style']) for seg in up if seg.get('style') in {'up', 'down'}][1:], [('+2 pt', 'up'), ('+3.6 pt', 'up')])
        self.assertEqual([seg['text'] for seg in up if seg.get('url')], ['官方', '媒体', '链接'])  # 同一事实的三个来源并列
        self.assertIn('(Shopee 新增 10 个物流中心 官方 媒体 链接)', brief['attribution'])
        self.assertTrue(all(seg['style'] in {'ref', 'link'} for seg in up[up.index(next(s for s in up if s.get('style') == 'ref')):]))
        self.assertEqual(brief['rich'][3]['segments'][0], {'text': '[-] ', 'style': 'down'})
        # 只有本期一种口径时也保留“✅本季度变化”小标题（交付模板的两段结构）
        single = platform_attribution.compose([dict(section, horizon='current', title='本季度变化')], [], {})[0]
        self.assertTrue(single['attribution'].startswith('✅本季度变化\n• '))
        self.assertEqual([line['kind'] for line in single['rich'][:2]], ['title', 'headline'])

    def test_claim_synthesis_failure_falls_back_to_mechanisms(self):
        row = {'brand': 'SHEIN', 'question_id': 'C4_1', 'label': '价格有竞争力', 'gap': 2.2}
        section = dict(brand='SHEIN', segment=kpi_anomaly.SEGMENT_TOTAL, horizon='current', period='26Q2 → 26Q3', base_period='26Q2',
                       curr_period='26Q3', title='本季度变化', nps=1.8, groups={('价格与促销', 'up', ''): [(row, 2.2)]})
        section['targets'] = [('P0001', 'up', section['groups']['价格与促销', 'up', ''], False)]
        card = {'anomaly_id': 'P0001', 'role': 'main', 'total_score': 9, 'key_fact': '巴西取消低价订单进口税', 'url': 'https://example.com/tax',
                'source_tier': 'C', 'mechanism': '税费下降可能降低到手价', 'role_reason': ''}
        self.assertEqual(platform_attribution.parse_claims({'claims': 'oops'}, {'P0001'}), {})
        self.assertEqual(platform_attribution.parse_claims({'P0001': '见 https://example.com 的说明，价格更低'}, {'P0001'}), {})
        fallback = platform_attribution.compose([section], [card], {}, {})[0]['attribution']
        self.assertIn('：税费下降可能降低到手价(巴西取消低价订单进口税 媒体)', fallback)
        requests = platform_attribution.synthesis_requests([section], [dict(card, role='review')], {})
        self.assertEqual(requests, {})  # 待复核的新闻不拿去写归因句

    def test_word_lists_only_notable_segment_comparisons_and_merges_leads(self):
        def comparison(index, spread, references=()):
            return {'brand': 'SHEIN', 'question': f'C1_{index}', 'label': f'指标{index}', 'group': '售后状态', 'period': '本期 26Q3 → 26Q4',
                    'values': f'组A +{spread:g} pt（n=100→100）；组B +0 pt（n=100→100）', 'spread': spread, 'references': list(references)}
        lead = {'kind': 'refund', 'topic': '退货与退款', 'status': '正文线索', 'excerpt': '退款积压，到账变慢。', 'title': '退款积压', 'url': 'https://example.com/a',
                'published': '2026-07-10', 'timing': '访问期内发布', 'source': 'Exame', 'targets': ['SHEIN'], 'questions': ['C1_1']}
        run = {'country_label': '巴西', 'source_filename': 'qc.xlsx', 'sources': ['T1B'], 'settings': {'min_segment_gap': 5},
               'segment_comparisons': [comparison(1, 0.4), comparison(2, 9.2), comparison(3, 6.0), comparison(4, 1.0, ['组A见于原文。'])],
               'external_context': [dict(lead, url=f'https://example.com/{i}') for i in range(3)]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.docx'
            anomaly_report.write_word_report(path, run, [], [], [])
            with zipfile.ZipFile(path) as archive:
                document = archive.read('word/document.xml').decode('utf-8')
        self.assertNotIn('SHEIN 指标1 ·', document)   # 差异 0.4 pt，只在 Excel
        self.assertLess(document.index('SHEIN 指标4 ·'), document.index('SHEIN 指标2 ·'))  # 有新闻提到的排最前
        self.assertLess(document.index('SHEIN 指标2 ·'), document.index('SHEIN 指标3 ·'))  # 其余按差异从大到小
        self.assertIn('其余 1 组见 Excel', document)
        self.assertEqual(document.count('退款积压，到账变慢。'), 1)
        self.assertIn('同一线索共 3 篇', document)

    def test_survey_only_report_has_no_empty_news_sections(self):
        values = {'TTS': {'N': [500]*2, 'NPS': [30, 34.6], 'C6_1': [40, 49], 'C4_5': [40, 34]},
                  'Amazon': {'N': [500]*2, 'NPS': [40, 40], 'C6_1': [30, 26], 'C4_5': [30, 36]}}
        with tempfile.TemporaryDirectory() as folder:
            path = _save_sheets(Path(folder) / 'metrics.xlsx', [('看数', _lookup_rows(['26Q2', '26Q3'], list(values), values=values))])
            run = kpi_anomaly.analyze_kpi_file(path).to_dict()
            run.update(survey_only=True)
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)):
                result = anomaly_report.generate_anomaly_report([], run, country_code='br', api_settings={}, hydrate_article_body=False)
            with zipfile.ZipFile(result.word_output_path) as archive:
                document = archive.read('word/document.xml').decode('utf-8')
        self.assertNotIn('本次所选新闻中', document)
        self.assertNotIn('附录：未采用的新闻', document)
        self.assertNotIn('结论摘要', document)
        if run['anomalies']:
            self.assertIn('未做新闻匹配的现象', document)

    def test_kantar_grouping_and_duplicate_latest_period_fallback(self):
        values = {
            'Amazon': {
                'N': [500, 500, 500], 'NPS': [70.8, 73.2, 73.2],
                'C2_1': [40.0, 40.2, 40.2], 'C5_14': [45.0, 45.2, 45.2],
                'C8_4': [50.0, 50.2, 50.2], 'C4_5': [42.0, 42.2, 42.2],
                'C6_1': [47.2, 50.4, 50.4],
            },
            'TTS': {
                'N': [500, 500, 500], 'NPS': [47.6, 51.0, 51.0],
                'C2_1': [23.6, 25.2, 25.2], 'C5_14': [28.0, 30.8, 30.8],
                'C8_4': [28.6, 33.4, 33.4], 'C4_5': [27.0, 24.4, 24.4],
                'C6_1': [22.0, 25.0, 25.0],
            },
        }
        with tempfile.TemporaryDirectory() as folder:
            rows = _lookup_rows(['25Q4', '26Q3', '26Q4'], list(values), values=values)
            for row in rows[6:]:
                row[3] = None  # 模拟仅有英文长题干（如 DP 表），触发标准中文短名映射
            path = _save_sheets(Path(folder) / 'dup.xlsx', [('T1B', rows)])
            analyzed = kpi_anomaly.analyze_kpi_file(path)
            self.assertTrue(any('数值完全一致' in w for w in analyzed.warnings))
            run = analyzed.to_dict()
            run.update(survey_only=True)
            with mock.patch.object(anomaly_report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(folder)):
                result = anomaly_report.generate_anomaly_report([], run, country_code='mx', api_settings={}, hydrate_article_body=False)
            self.assertEqual([b['platform'] for b in result.platform_briefs], ['TikTok Shop', 'Amazon'])
            tts_text = result.platform_briefs[0]['attribution']
            self.assertIn('[+] 商家正规可信(+1.6 pt)、评论和评级打分真实有帮助(+2.8 pt)', tts_text)
            self.assertIn('[+] 商品/卖家搜索便捷(+4.8 pt)', tts_text)
            self.assertIn('[-] 价格稳定不会大起大落(-2.6 pt)', tts_text)
            self.assertLess(tts_text.index('[+]'), tts_text.index('[-]'))


class KpiImportCompatTest(unittest.TestCase):
    """各种版式的表都要能读；读不了时要说清楚原因。"""

    VALUES = {
        'TikTok Shop': {'N': [500, 500, 500], 'NPS': [47.6, 51.0, 54.0], 'C1_1': [28.2, 29.2, 33.2], 'C4_5': [30.0, 31.0, 36.0]},
        'Amazon': {'N': [500, 500, 500], 'NPS': [70.8, 73.2, 70.2], 'C1_1': [45.6, 46.8, 44.8], 'C4_5': [40.0, 41.0, 35.0]},
        'Mercado Libre': {'N': [500, 500, 500], 'NPS': [69.8, 72.0, 72.5], 'C1_1': [41.4, 42.0, 42.2], 'C4_5': [38.0, 38.5, 38.4]},
    }

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def _two_periods(self, values=None):
        return {brand: {q: numbers[1:] for q, numbers in items.items()} for brand, items in (values or self.VALUES).items()}

    def test_sheet_name_and_column_positions_do_not_matter(self):
        for lead in (0, 1, 3):
            with self.subTest(lead=lead):
                rows = _lookup_rows(['25Q4', '26Q3', '26Q4'], list(self.VALUES), lead=lead, values=self.VALUES, with_rank=True)
                path = _save_sheets(self.dir / f'lead{lead}.xlsx', [('Quota', [['Allow floating', 'TTS', 'Amazon'], ['Female', 60, 50]]), ('T1B', rows), ('T2B', rows)])
                records, sources, warnings = kpi_anomaly.read_kpi_file(path)
                self.assertEqual(sources, ['T1B'])
                by_key = {(r.brand, r.question_id): r for r in records}
                self.assertEqual(len(by_key), 9)
                # 三期时比较最近两期
                self.assertEqual((by_key[('TikTok Shop', 'C4_5')].prev, by_key[('TikTok Shop', 'C4_5')].curr), (31.0, 36.0))
                self.assertEqual(by_key[('Amazon', 'NPS')].gap, -3.0)
                self.assertEqual(by_key[('Amazon', 'C1_1')].n_curr, 500)
                self.assertEqual(by_key[('Amazon', 'C1_1')].label, '指标C1_1')
                self.assertTrue(any('26Q3 → 26Q4' in w for w in warnings))
                self.assertTrue(any('T2B' in w and '高级设置' in w for w in warnings))
                self.assertFalse(any('Rank' in w for w in warnings))

    def test_latest_period_not_filled_falls_back_with_note(self):
        values = {brand: {q: [numbers[0], numbers[1], None] for q, numbers in items.items()} for brand, items in self.VALUES.items()}
        path = _save_sheets(self.dir / 'empty_latest.xlsx', [('看数', _lookup_rows(['25Q4', '26Q3', '26Q4'], list(values), values=values))])
        records, _, warnings = kpi_anomaly.read_kpi_file(path)
        record = next(r for r in records if r.brand == 'TikTok Shop' and r.question_id == 'C1_1')
        self.assertEqual((record.prev, record.curr), (28.2, 29.2))
        self.assertTrue(any('26Q4 还没有数据' in w and '25Q4 → 26Q3' in w for w in warnings))

    def test_eu_style_headers_question_prefix_and_fraction_values(self):
        values = {
            'TTS': {'N': [500, 480], 'NPS': [0.242, 0.30], 'B1_1': [0.20, 0.26], 'B3_1': [0.252, 0.20]},
            'Ins': {'N': [500, 500], 'NPS': [0.262, 0.25], 'B1_1': [0.238, 0.24], 'B3_1': [0.22, 0.27]},
            'C-discount': {'N': [500, 500], 'NPS': [0.376, 0.38], 'B1_1': [0.274, 0.27], 'B3_1': [0.30, 0.31]},
        }
        rows = _lookup_rows(['FR 26Q2', 'FR 26Q4'], list(values), lead=0, values=values, gap_label='Gap: {b}-{a}', question_prefix='(key) ')
        path = _save_sheets(self.dir / 'fr.xlsx', [('FR_T1B', rows), ('FR_T1B-B2B', rows)])
        records, sources, warnings = kpi_anomaly.read_kpi_file(path)
        self.assertEqual(sources, ['FR_T1B'])
        by_key = {(r.brand, r.question_id): r for r in records}
        self.assertEqual(set(r.brand for r in records), {'TikTok Shop', 'Instagram', 'Cdiscount'})
        self.assertEqual((by_key[('TikTok Shop', 'B1_1')].prev, by_key[('TikTok Shop', 'B1_1')].curr), (20.0, 26.0))
        self.assertEqual(by_key[('TikTok Shop', 'NPS')].curr, 30.0)
        self.assertEqual(by_key[('TikTok Shop', 'B3_1')].n_curr, 480)
        self.assertTrue(any('×100' in w for w in warnings))

    def test_unknown_brands_are_kept_with_a_note(self):
        values = {
            'Trip.com': {'N': [400, 400], 'NPS': [30, 35], 'A9': [40, 46], 'TR1': [38, 30]},
            'Agoda': {'N': [400, 400], 'NPS': [28, 27], 'A9': [35, 34], 'TR1': [33, 39]},
        }
        path = _save_sheets(self.dir / 'trip.xlsx', [('Funnel', _lookup_rows(['26APR', '26OCT'], list(values), values=values))])
        records, _, warnings = kpi_anomaly.read_kpi_file(path)
        self.assertEqual({r.brand for r in records}, {'Trip.com', 'Agoda'})
        self.assertTrue(any('不在内置品牌表里' in w and 'Agoda' in w for w in warnings))

    def test_single_period_explains_and_two_files_pair_up(self):
        prev = {brand: {q: [numbers[1]] for q, numbers in items.items()} for brand, items in self.VALUES.items()}
        curr = {brand: {q: [numbers[2]] for q, numbers in items.items()} for brand, items in self.VALUES.items()}
        prev_path = _save_sheets(self.dir / 'q3.xlsx', [('QC 100 V1(0609)', _lookup_rows(['26Q3'], list(prev), values=prev)), ('QC 100 V2(0611)', _lookup_rows(['26Q3'], list(prev), values=prev))])
        curr_path = _save_sheets(self.dir / 'q4.xlsx', [('QC 100', _lookup_rows(['MX 26Q4'], list(curr), values=curr))])
        with self.assertRaises(ValueError) as caught:
            kpi_anomaly.analyze_kpi_file(curr_path)
        self.assertIn('只有一期数据（MX 26Q4）', str(caught.exception))
        self.assertIn('前一期文件', str(caught.exception))
        result = kpi_anomaly.analyze_kpi_file(curr_path, prev_path=prev_path)
        self.assertEqual(result.sources, ['前一期 QC 100 V2(0611)（26Q3）', '后一期 QC 100（MX 26Q4）'])
        record = next(r for r in result.records if r.brand == 'Amazon' and r.question_id == 'C4_5')
        self.assertEqual((record.prev, record.curr, record.n_prev, record.n_curr), (41.0, 35.0, 500, 500))
        self.assertTrue(any(a.type == 'cross_brand' for a in result.anomalies))
        same = kpi_anomaly.analyze_kpi_file(prev_path, prev_path=prev_path)
        self.assertTrue(any('期次名相同' in w for w in same.warnings))

    def test_sheet_name_override_and_unknown_sheet(self):
        other = {brand: {q: [n + 10 if q not in {'N'} else n for n in numbers] for q, numbers in items.items()} for brand, items in self._two_periods().items()}
        path = _save_sheets(self.dir / 'two.xlsx', [
            ('70% V1', _lookup_rows(['26Q3', '26Q4'], list(other), values=other)),
            ('100 CS需求表', _lookup_rows(['26Q3', '26Q4'], list(self.VALUES), values=self._two_periods())),
        ])
        _, sources, _ = kpi_anomaly.read_kpi_file(path)
        self.assertEqual(sources, ['100 CS需求表'])
        records, sources, _ = kpi_anomaly.read_kpi_file(path, sheet_name='70% v1')
        self.assertEqual(sources, ['70% V1'])
        self.assertEqual(next(r for r in records if r.brand == 'Amazon' and r.question_id == 'C1_1').curr, 54.8)
        with self.assertRaises(ValueError) as caught:
            kpi_anomaly.read_kpi_file(path, sheet_name='没有这张表')
        self.assertIn('100 CS需求表', str(caught.exception))

    def test_after_sales_and_segment_sheets_with_three_periods(self):
        main = _lookup_rows(['25Q4', '26Q3', '26Q4'], list(self.VALUES), values=self.VALUES)
        head, seg, score, period, size, nps, item = ([None] * 5 for _ in range(7))
        item[:5] = ['Post-purchase service', 'C7_1', '退款有保障', 'Confident in getting refund', None]
        numbers = {
            'TikTok Shop': [((45.5, 51.1, 40.1), (189, 133, 150)), ((48.9, 51.0, 56.0), (311, 367, 350))],
            'Amazon': [((60.5, 62.7, 63.0), (129, 161, 160)), ((74.4, 78.2, 78.0), (371, 339, 340))],
        }
        for brand, blocks in numbers.items():
            head += [brand] + [None] * 11
            for name, (scores, sizes) in zip(('TOTAL', 'P3M Initiate', 'P3M Not Initiate'), [((1, 2, 3), (500, 500, 500))] + blocks):
                seg += [name, None, None, None]
                score += ['Score', None, None, '当期GAP']
                # 最后一个人群的表头没改，仍然要按位置对齐
                period += (['25Q4', '26Q2', '26Q3'] if (brand, name) == ('TikTok Shop', 'P3M Not Initiate') else ['25Q4', '26Q3', '26Q4']) + ['26Q4-26Q3']
                size += list(sizes) + [None]
                nps += list(scores) + [None]
                item += [value - 5 for value in scores] + [None]
        segment_rows = [
            ['TTS', None, None, 'Score', None, None, None, 'Gap', None, None, 'User base', None, None],
            [None, 'NPS', None, '25Q4', '26Q3', '26Q4', 'trendline', '当期Gap (26Q4-26Q3)', '双期Gap', '上期Gap', '25Q4', '26Q3', '26Q4'],
            [None, 'Total', 'Total', 47.6, 51.0, 54.0, None, None, None, None, 500, 500, 500],
            [None, 'Gender', 'Male', 43.9, 50.0, 38.0, None, None, None, None, 196, 200, 210],
            [None, None, 'Female', 50.0, 52.0, 64.0, None, None, None, None, 304, 300, 290],
            [None, 'Purchase user type', 'Old User', None, None, None, None, 'NA', 'NA', None, None, None, None],
        ]
        path = _save_sheets(self.dir / 'internal.xlsx', [('T1B', main), ('分人群', segment_rows), ('发起未发起T1B', [head, seg, score, period, size, nps, item])])
        records, sources, warnings = kpi_anomaly.read_kpi_file(path)
        self.assertEqual(sources, ['T1B', '发起未发起T1B', '分人群'])
        initiate = next(r for r in records if r.brand == 'TikTok Shop' and r.segment == 'P3M Initiate' and r.question_id == 'NPS')
        self.assertEqual((initiate.prev, initiate.curr, initiate.n_prev, initiate.n_curr), (51.1, 40.1, 133, 150))
        not_initiate = next(r for r in records if r.brand == 'TikTok Shop' and r.segment == 'P3M Not Initiate' and r.question_id == 'C7_1')
        self.assertEqual((not_initiate.prev, not_initiate.curr), (46.0, 51.0))
        self.assertTrue(any('按列位置对齐' in w for w in warnings))
        self.assertFalse(any(r.segment == 'TOTAL' for r in records))
        male = next(r for r in records if r.segment == '性别：男性')
        self.assertEqual((male.prev, male.curr, male.n_prev, male.n_curr, male.segment_group), (50.0, 38.0, 200, 210, 'gender'))

    def test_horizontal_segment_sheet(self):
        main = _lookup_rows(['26Q2', '26Q4'], ['TTS', 'Amazon'], lead=0, values={'TTS': {'N': [500, 500], 'NPS': [24, 30], 'B1_1': [20, 26]}, 'Amazon': {'N': [500, 500], 'NPS': [50, 49], 'B1_1': [28, 27]}})
        segment = [
            ['NPS_分人群表现', None, None, 'TTS', None, None, 'Amazon', None, None],
            [None, None, None, '26Q2', '26Q4', 'Gap: 26Q4-26Q2', '26Q2', '26Q4', 'Gap: 26Q4-26Q2'],
            [None, None, 'Total', 24, 30, None, 50, 49, None],
            ['S2', 'Gender', 'Man', 30, 20, None, 50, 51, None],
            [None, None, 'Woman', 20, 36, None, 50, 48, None],
            ['N_S3', 'Monthly Income', 'NET: 2,000 € -（Low）', 22, 30, None, None, None, None],
        ]
        path = _save_sheets(self.dir / 'fr_seg.xlsx', [('FR_T1B', main), ('FR_分人群', segment)])
        records, sources, _ = kpi_anomaly.read_kpi_file(path)
        self.assertEqual(sources, ['FR_T1B', 'FR_分人群'])
        segments = {(r.brand, r.segment): r.gap for r in records if r.segment_group}
        self.assertEqual(segments[('TikTok Shop', '性别：男性')], -10.0)
        self.assertEqual(segments[('TikTok Shop', '性别：女性')], 16.0)
        self.assertIn(('TikTok Shop', '收入：2,000 € -（Low）'), segments)

    def test_localized_percent_long_text_import(self):
        header = '电商平台;Question Code;Previous Wave;Current Wave;CS反馈'
        rows = [header, 'Amazon;Ｃ６＿１;0,125%;0,625%;请解释', 'Amazon;C3_1;0,1%;0,7%;']
        for encoding in ('utf-8-sig', 'utf-16-le', 'utf-16-be'):
            with self.subTest(encoding=encoding):
                path = self.dir / 'export.txt'
                path.write_text('sep=;\n' + '项目说明\n' * 28 + '\n'.join(rows), encoding=encoding)
                records = kpi_anomaly.analyze_kpi_file(path).records
                self.assertEqual(len(records), 2)
                first = records[0]
                self.assertEqual((first.brand, first.question_id, first.prev, first.curr, first.cs_feedback),
                                 ('Amazon', 'C6_1', 0.12, 0.62, '请解释'))

    def test_quoted_delimiter_and_period_metadata(self):
        path = self.dir / 'export.csv'
        path.write_text('brand;question_id;period;value;label;CS feedback\n'
                        'Amazon;C6_1;26Q3;23;"a,b,c,d,e,f,g,h";请解释\n'
                        'Amazon;C6_1;26Q1;15;"a,b,c,d,e,f,g,h";旧备注\n'
                        'Amazon;C6_1;26Q2;20;"a,b,c,d,e,f,g,h";\n', encoding='utf-8')
        record = kpi_anomaly.analyze_kpi_file(path).records[0]
        self.assertEqual((record.baseline_period, record.prev_period, record.curr_period), ('26Q1', '26Q2', '26Q3'))
        self.assertEqual((record.baseline, record.prev, record.curr, record.cs_feedback), (15, 20, 23, '请解释'))

    def test_long_tables_with_other_headers(self):
        cases = {
            'cn.xlsx': [['项目：某某 NPS'], [], ['品牌', '题号', '指标名称', '上期', '本期', '上期样本量', '本期样本量'], ['亚马逊', 'C4_5', '价格稳定', 27.8, 29.8, 500, 500], ['SHEIN', 'C4_5', '价格稳定', 25.6, '23.6%', 500, 500]],
            'wide.xlsx': [['Brand', 'Question', '25Q4', '26Q3', '26Q4'], ['Amazon', 'C4_5', 20, 27.8, 29.8], ['SHEIN', 'C4_5', 21, 25.6, 23.6]],
            'tidy.xlsx': [['platform', 'kpi', 'wave', 'score', 'base'], ['Amazon', 'C4_5', '26Q4', 29.8, 500], ['Amazon', 'C4_5', '26Q3', 27.8, 500], ['SHEIN', 'C4_5', '26Q3', 25.6, 500], ['SHEIN', 'C4_5', '26Q4', 23.6, 500]],
        }
        for name, rows in cases.items():
            with self.subTest(file=name):
                path = _save_sheets(self.dir / name, [('说明', [['这张表没有数据']]), ('数据', rows)])
                records, sources, _ = kpi_anomaly.read_kpi_file(path)
                self.assertEqual(sources, ['数据'])
                gaps = {r.brand: r.gap for r in records}
                self.assertEqual(gaps['SHEIN'], -2.0)
                self.assertEqual(gaps.get('Amazon', gaps.get('亚马逊')), 2.0)
        tidy = kpi_anomaly.read_kpi_file(self.dir / 'tidy.xlsx')[0]
        self.assertEqual(tidy[0].n_curr, 500)

    def test_csv_encoding_delimiter_and_free_text_metrics(self):
        path = self.dir / 'gbk.csv'
        path.write_bytes('品牌;指标;上期;本期\r\nTrip.com;Awareness;40,5;46,5\r\nAgoda;Awareness;35;34\r\nAgoda;C1_1;30;31\r\n'.replace(',5', '.5').encode('gbk'))
        records, sources, warnings = kpi_anomaly.read_kpi_file(path)
        self.assertEqual(sources, ['CSV'])
        awareness = next(r for r in records if r.brand == 'Trip.com')
        self.assertEqual((awareness.question_id, awareness.gap, awareness.dimension), ('Awareness', 6.0, 'Other'))
        self.assertTrue(any('不是标准题号' in w for w in warnings))
        single = self.dir / 'one_brand.csv'
        single.write_text('question_id\tprev\tcurr\nC1_1\t30\t36\n', encoding='utf-16')
        with self.assertRaises(ValueError) as caught:
            kpi_anomaly.read_kpi_file(single)
        self.assertIn('品牌', str(caught.exception))
        self.assertEqual(kpi_anomaly.read_kpi_file(single, brand='tts')[0][0].brand, 'TikTok Shop')

    def test_unreadable_files_explain_why(self):
        raw = self.dir / 'raw.csv'
        raw.write_text('Respondent.Serial,Respondent.ID,S1,S2\n1,a,2,3\n', encoding='utf-8')
        empty = _save_sheets(self.dir / 'empty.xlsx', [('T1B', _lookup_rows(['26Q2', '26Q4'], ['TTS', 'Amazon'], values={'TTS': {'N': [None, None], 'NPS': [None, None], 'B1_1': [None, None]}, 'Amazon': {'N': [None, None], 'NPS': [None, None], 'B1_1': [None, None]}}))])
        summary = _save_sheets(self.dir / 'summary.xlsx', [('Summary', [['All', 'total', 'user'], ['total base', 100, 40], ['TR1(T4B)', 20, 10], [], ['%', 'total', 'user'], ['TR1(T4B)', 0.2, 0.25]])])
        notes = _save_sheets(self.dir / 'notes.xlsx', [('新闻', [['优先级', '市场', '新闻'], ['重点', 'ES', '某条新闻']])])
        xls = self.dir / 'old.xls'
        xls.write_bytes(b'\xd0\xcf\x11\xe0' + b'\0' * 64)
        fake = self.dir / 'fake.xlsx'
        fake.write_bytes(b'\xd0\xcf\x11\xe0' + b'\0' * 64)
        broken = self.dir / 'broken.xlsx'
        broken.write_bytes(b'PK\x03\x04 not really a zip')
        expected = {
            raw: '原始数据', empty: '数值还没有填', summary: '单期的汇总表', notes: '没有读到可以对比的 KPI 数据',
            xls: '另存为', fake: '旧版 Excel 格式', broken: '损坏',
        }
        for path, text in expected.items():
            with self.subTest(file=path.name):
                with self.assertRaises(ValueError) as caught:
                    kpi_anomaly.analyze_kpi_file(path)
                self.assertIn(text, str(caught.exception))

    def test_wave_summary_count_header_can_be_anything(self):
        def summary(count_header, tr1):
            return [[count_header, 'total', 'user', 'nonuser'], ['total base', 200, 80, 120], ['usage', 80, 80, 0], ['TR1(T4B)', 1, 1, 1], [], ['%', 'total', 'user', 'nonuser'], ['usage', 0.4, 1, 0], ['TR1(T4B)', *tr1]]
        prev = _save_sheets(self.dir / 'pre.xlsx', [('Summary', summary('count', (0.25, 0.40, 0.15)))])
        curr = _save_sheets(self.dir / 'post.xlsx', [('raw', [['Respondent.Serial', 'x'], [1, 2]]), ('Summary', summary('All', (0.20, 0.25, 0.17)))])
        result = kpi_anomaly.analyze_kpi_file(curr, prev_path=prev, brand='TikTok')
        user = next(r for r in result.records if r.segment == 'user' and r.question_id == 'TR1')
        self.assertEqual((user.prev, user.curr, user.n_prev, user.n_curr), (40.0, 25.0, 80, 80))
        with self.assertRaises(ValueError) as caught:
            kpi_anomaly.analyze_kpi_file(curr, prev_path=prev, brand='')
        self.assertIn('品牌', str(caught.exception))

    def test_question_id_and_period_writing(self):
        for raw, expected in {
            'C1_1': 'C1_1', 'C1_1(key)': 'C1_1', '(key) B1_1': 'B1_1', '  (key)B2_8': 'B2_8', 'b3_1': 'B3_1', 'B1_3.[platform] Sellers are trustworthy': 'B1_3',
            'D6_2 ': 'D6_2', 'TR1(T4B)': 'TR1', 'SF1': 'SF1', 'NPS': 'NPS', 'NPS9-10分': '', '核心指标Key': '', 'High quality products': '',
        }.items():
            self.assertEqual(kpi_anomaly.normalize_question_id(raw), expected, raw)
        periods = ['26Q3', 'FR 26Q2', '2026Q4', 'Q3 2026', "Q4'26", '26H1', '2026 H2', '26APR', 'Aug-26', '2026-08', '2026年8月', 'W2', 'Wave 3', 'Week 2', '前测', 'Post', '本期', '2026年第3季度']
        for text in periods:
            self.assertIsNotNone(kpi_table_reader.parse_period(text), text)
        for text in ['26Q3-25Q4', 'Gap: 26Q4-26Q2', '当期GAP', 'Score', 'Sample size', '18-24', 'TikTok Shop', 'CS反馈_100% v5', 500, 26.4, None]:
            self.assertIsNone(kpi_table_reader.parse_period(text), text)
        self.assertEqual(kpi_table_reader.order_periods(['26Q4', '25Q4', 'FR 26Q2']), ['25Q4', 'FR 26Q2', '26Q4'])
        self.assertEqual(kpi_table_reader.order_periods(['后测', '前测']), ['前测', '后测'])
        # 2026-11-20：英国看数模板的期次写成 "2026Q2 QC"；QC 标记去掉后照常识别，NF 是另一套数，不认
        for text, label in {'2026Q2 QC': '2026Q2', '26Q4(QC)': '26Q4', '26Q4 （QC）': '26Q4', '26Q4 QC后': '26Q4', '26q4 qc': '26q4'}.items():
            self.assertEqual(kpi_table_reader.parse_period(text)[0], label, text)
        for text in ['26Q4 NF', '26Q4 Natural Fall', 'QC', 'Gap QC']:
            self.assertIsNone(kpi_table_reader.parse_period(text), text)

    def test_qc_suffix_main_sheet_beats_side_topic_sheet(self):
        """主表期次带 QC 后缀、旁边还有一张平台更少的专题 T1B 表时，选主表；分人群表的期次写法统一成主表的。"""
        brands = ['TTS', 'Amazon', 'eBay', 'SHEIN']
        values = {b: {'N': [500, 500, 500], 'NPS': [30 + i, 31 + i, 33 + i], 'C6_1': [40, 42, 45 + i]} for i, b in enumerate(brands)}
        main = _lookup_rows(['2026Q1 QC', '2026Q2 QC', '2026Q3'], brands, values=values)
        side = _lookup_rows(['26Q1', '26Q2', '26Q3'], brands[:2], values={b: values[b] for b in brands[:2]})
        segment_rows = [
            ['TTS', None, None, 'Score', None, None],
            [None, 'NPS', None, '26Q1', '26Q2', '26Q3'],
            [None, 'Total', 'Total', 30, 31, 33],
            [None, 'Gender', 'Male', 28, 30, 35],
            [None, None, 'Female', 32, 32, 31],
        ]
        path = _save_sheets(self.dir / 'uk_like.xlsx', [('P3M T1B', main), ('NPS分人群', segment_rows), ('直播竞拍 T1B', side)])
        records, sources, _ = kpi_anomaly.read_kpi_file(path)
        self.assertEqual(sources[0], 'P3M T1B')
        self.assertEqual({r.brand for r in records if r.question_id == 'NPS' and r.segment == 'Total'}, {'TikTok Shop', 'Amazon', 'eBay', 'SHEIN'})
        self.assertEqual({(r.prev_period, r.curr_period) for r in records}, {('2026Q2', '2026Q3')})
        male = next(r for r in records if r.segment == '性别：男性')
        self.assertEqual((male.prev, male.curr), (30, 35))

    def test_wide_kpi_sheet_is_not_mistaken_for_raw_data(self):
        """品牌 × 期次 × 人群很宽的看数表，表头超过 150 格也不能当成原始数据。"""
        header = ['T1B'] + [None] * 4
        periods = [None] * 5
        for block in range(20):
            header += [f'Brand{block}'] + [None] * 7
            periods += ['24Q1', '24Q2', '24Q3', '24Q4', '25Q1', '25Q2', '25Q3', '25Q4']
        self.assertFalse(kpi_table_reader._looks_like_raw_header(periods))
        self.assertTrue(kpi_table_reader._looks_like_raw_header([f'Q{i}' for i in range(200)]))


def _series(start, step, n):
    return [round(start + step * index, 1) for index in range(n)]


def _after_sales_rows(periods, brand='TikTok Shop'):
    """售后发起表：一个平台，“发起 / 未发起”两块，每块各期 + GAP。"""
    n = len(periods)
    width = n + 1
    head, seg, score, period, size = ([None] * 5 for _ in range(5))
    nps_row = [None] * 4 + ['NPS']
    item_row = ['Post-purchase', 'C7_1', 'I feel confident', '退款有保障', 'Confident']
    head += [brand] + [None] * (2 * width - 1)
    for segment, start in (('P3M Initiate', 40), ('P3M Not Initiate', 30)):
        seg += [segment] + [None] * (width - 1)
        score += ['Score'] + [None] * (n - 1) + ['当期GAP']
        period += list(periods) + [f'{periods[-1]}-{periods[-2]}']
        size += [150] * n + [None]
        nps_row += _series(start, 2, n) + [2]
        item_row += _series(start + 5, 1.5, n) + [1.5]
    return [head, seg, score, period, size, nps_row, item_row]


def _long_term_workbook(path, periods, *, after_sales_periods=None):
    """主表（两个平台）按 periods 每期都有数；可再加一张期次写法不同的售后发起表。"""
    n = len(periods)
    values = {
        'TikTok Shop': {'N': [500] * n, 'NPS': _series(40, 2, n), 'C1_1': _series(28, 1.5, n), 'C4_5': _series(30, -1.2, n)},
        'Amazon': {'N': [500] * n, 'NPS': _series(60, 1, n), 'C1_1': _series(45, 0.8, n), 'C4_5': _series(40, 0.5, n)},
    }
    sheets = [('T1B', _lookup_rows(periods, list(values), values=values))]
    if after_sales_periods:
        sheets.append(('售后发起', _after_sales_rows(after_sales_periods)))
    return _save_sheets(path, sheets)


class LongTermBaselineTest(unittest.TestCase):
    """长线看默认比去年同期；表里没有去年同期时用最接近一年前的一期；可在「高级设置」里指定。"""

    PERIODS = ['2024Q4', '2025Q4', '2026Q1', '2026Q2', '2026Q3', '2026Q4']

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def _analyze(self, periods, **kwargs):
        path = _long_term_workbook(self.dir / 'long.xlsx', periods, after_sales_periods=kwargs.pop('after_sales_periods', None))
        return kpi_anomaly.analyze_kpi_file(path, **kwargs)

    def test_period_helpers(self):
        self.assertEqual(kpi_table_reader.last_year_label('26Q4'), '25Q4')
        self.assertEqual(kpi_table_reader.last_year_label('2026Q4'), '2025Q4')
        self.assertEqual(kpi_table_reader.last_year_label('Q4 2026'), 'Q4 2025')
        self.assertEqual(kpi_table_reader.last_year_label('26H2'), '25H2')
        self.assertEqual(kpi_table_reader.last_year_label('W3'), '')
        self.assertEqual(kpi_table_reader.match_period('2025 q4', ['24Q4', '25Q4']), '25Q4')
        self.assertIsNone(kpi_table_reader.match_period('23Q4', ['24Q4', '25Q4']))
        self.assertEqual(kpi_table_reader.choose_baseline([], '26Q4'), (None, ''))
        self.assertEqual(kpi_table_reader.choose_baseline(['W1', 'W2'], 'W4'), ('W1', 'earliest'))
        # 一样接近一年前时取更早的一期
        self.assertEqual(kpi_table_reader.choose_baseline(['25Q3', '26Q1'], '26Q4'), ('25Q3', 'nearest'))

    def test_uses_same_quarter_last_year_not_the_oldest_period(self):
        result = self._analyze(self.PERIODS)
        self.assertEqual(result.long_term['baseline'], '2025Q4')
        self.assertEqual(result.long_term['how'], 'yoy')
        self.assertEqual(result.long_term['candidates'], ['2024Q4', '2025Q4', '2026Q1', '2026Q2'])
        nps = next(r for r in result.records if r.brand == 'TikTok Shop' and r.question_id == 'NPS' and r.segment == 'Total')
        self.assertEqual((nps.baseline_period, nps.baseline, nps.prev_period, nps.curr_period), ('2025Q4', 42.0, '2026Q3', '2026Q4'))
        run = result.to_dict()
        self.assertEqual(run['long_term']['baseline'], '2025Q4')
        long_periods = {o['period'] for o in platform_attribution.focus_options(run) if o['horizon'] == 'long'}
        self.assertEqual(long_periods, {'2025Q4 → 2026Q4'})
        self.assertFalse([w for w in result.warnings if '长线对比期' in w])

    def test_without_last_year_uses_the_period_closest_to_a_year_earlier(self):
        result = self._analyze(['2024Q2', '2025Q2', '2026Q3', '2026Q4'])
        self.assertEqual((result.long_term['baseline'], result.long_term['how'], result.long_term['yoy']), ('2025Q2', 'nearest', '2025Q4'))
        result = self._analyze(['2026Q1', '2026Q2', '2026Q3', '2026Q4'])
        self.assertEqual((result.long_term['baseline'], result.long_term['how']), ('2026Q1', 'nearest'))

    def test_advanced_setting_picks_another_period(self):
        result = self._analyze(self.PERIODS, long_baseline='26Q1')
        self.assertEqual((result.long_term['baseline'], result.long_term['how']), ('2026Q1', 'preferred'))
        self.assertEqual(result.settings['long_baseline'], '26Q1')
        self.assertEqual({r.baseline_period for r in result.records if r.baseline is not None}, {'2026Q1'})
        # 填的期次表里没有：按去年同期，并提示
        result = self._analyze(self.PERIODS, long_baseline='23Q1')
        self.assertEqual((result.long_term['baseline'], result.long_term['how']), ('2025Q4', 'yoy'))
        notes = [w for w in result.warnings if '长线对比期' in w]
        self.assertEqual(len(notes), 1)
        self.assertIn('「23Q1」', notes[0])
        self.assertIn('2025Q4 → 2026Q4', notes[0])

    def test_two_period_table_has_no_long_term_and_says_why(self):
        result = self._analyze(['26Q3', '26Q4'])
        self.assertEqual(result.long_term['baseline'], '')
        self.assertEqual(result.long_term['periods'], ['26Q3', '26Q4'])
        self.assertEqual(result.long_term['yoy'], '25Q4')
        self.assertFalse(any(r.baseline is not None for r in result.records))
        result = self._analyze(['26Q3', '26Q4'], long_baseline='25Q4')
        self.assertTrue(any('写不了长线看' in w for w in result.warnings))

    def test_after_sales_sheet_uses_the_main_long_term_period(self):
        # 售后表期次写法不同（25Q4 / 2025Q4），也比同一期，显示成主表的写法
        result = self._analyze(self.PERIODS, after_sales_periods=['24Q4', '25Q4', '26Q3', '26Q4'])
        after = [r for r in result.records if r.segment == 'P3M Initiate' and r.question_id == 'NPS']
        self.assertEqual(len(after), 1)
        self.assertEqual((after[0].baseline_period, after[0].baseline, after[0].prev_period), ('2025Q4', 42.0, '2026Q3'))

    def test_long_format_table_uses_same_quarter_last_year(self):
        path = _save_sheets(self.dir / 'wide.xlsx', [('KPI', [
            ['Brand', 'Question', '24Q4', '25Q4', '26Q1', '26Q3', '26Q4'],
            ['Amazon', 'C4_5', 18, 20, 24, 27.8, 29.8],
            ['SHEIN', 'C4_5', 19, 21, 22, 25.6, 23.6],
        ])])
        result = kpi_anomaly.analyze_kpi_file(path)
        self.assertEqual({(r.baseline_period, r.baseline) for r in result.records if r.brand == 'Amazon'}, {('25Q4', 20)})
        self.assertEqual((result.long_term['baseline'], result.long_term['how']), ('25Q4', 'yoy'))
        result = kpi_anomaly.analyze_kpi_file(path, long_baseline='26Q1')
        self.assertEqual({r.baseline_period for r in result.records}, {'26Q1'})



class JapanAttributionQualityTest(unittest.TestCase):
    """2026-11-15 日本稿复核出的问题：方向判反、他国新闻当本地、同一事件拆成两条、无关新闻凑数、来源标签重复。"""

    def _cards(self, facts, target_gap, country_label='日本'):
        target = {'anomaly_id': 'P0001', 'brands': ['Temu'], 'items': [{'question_id': 'C4_1', 'label': '价格有竞争力', 'gap': target_gap}]}
        rows, ai = [], {}
        for i, (fact, explains, mechanism, extra) in enumerate(facts):
            rows.append({'_anomaly_article_id': f'N{i}', 'title': fact, 'platform_label': 'Temu'})
            ai[f'N{i}'] = {'event_date': '2026-10-20', 'geo_scope': 'national', 'key_fact': fact,
                           'matches': [dict({'anomaly_id': 'P0001', 'explains_direction': explains, 'mechanism': mechanism,
                                             'scores': {'time': 2, 'geo': 2, 'metric': 2, 'evidence': 1, 'multi': 1}}, **extra)]}
        cards, _ = anomaly_report.build_cards(rows, ai, {'P0001': target}, field_start=date(2026, 10, 1), field_end=date(2026, 11, 10),
                                              country_code='japan', country_label=country_label)
        return {c['article_id']: c for c in cards}

    def test_mechanism_polarity(self):
        polarity = anomaly_report.mechanism_polarity
        self.assertEqual(polarity('配送误配和盗难会削弱包裹完好送达的感受'), 'down')
        self.assertEqual(polarity('海关执法会强化消费者对低价商品质量的疑虑'), 'down')
        self.assertEqual(polarity('有助于提升商品合规和品控，理论上可缓解质量下滑问题'), 'up')
        self.assertEqual(polarity('新增退货仓直接降低退货门槛，改善退货便利'), 'up')
        self.assertEqual(polarity('该新闻是推荐算法监管，不能解释折扣可信度下降'), '')
        # “强化了……风险”是负面；结论句“支持……下降”优先
        self.assertEqual(polarity('关税与平台安全措施强化了商品安全风险的可见度，支持SHEIN质量与货描相符下降的归因'), 'down')
        self.assertEqual(polarity('日本海关和平台回应强化了TEMU商品合规风险的感知，能支持商品质量评价下滑'), 'down')
        self.assertEqual(polarity('日本税关公开承认存在危险物品在售，会强化对SHEIN商品质量和描述可信度的下滑感知'), 'down')
        self.assertEqual(polarity('置き配强制化通常有助于提升投递便利与配送可靠感，方向上不符合配送可靠下降的变化'), 'up')

    def test_direction_follows_the_written_mechanism(self):
        cards = self._cards([
            ('Temu举办最高五折的秋季感谢祭', True, '叠加最高五折活动，能直接提升平台价格吸引力', {}),
            ('评论称Temu到手价比标价高', False, '结账加价会削弱消费者对价格竞争力的信任', {}),
            ('Temu在欧美受关税冲击，应用用户连续5个月减少', True, '到手价上升会削弱价格竞争力感知', {}),
            ('UPU称美国撤销小额免税后，Temu国际小包量大幅下降', True, '会削弱价格竞争力感知', {'requires_review': True}),
            ('Temu在天津开设中国北方第四个卖家物流据点', True, '会削弱价格竞争力感知', {}),
        ], target_gap=-3.6)
        self.assertEqual(cards['N4']['role'], 'background')   # 中国国内的据点不是日本本地事件
        self.assertEqual(cards['N0']['role'], 'contradict')   # 指标下降，新闻却会让价格更有吸引力
        self.assertEqual(cards['N1']['role'], 'main')         # 方向被标反，但机制是在解释下降
        self.assertEqual(cards['N2']['role'], 'background')   # 只写到欧美，不是日本本地事件
        self.assertEqual(cards['N3']['role'], 'background')   # 本地检索候选不会把背景升成待复核

    def test_hedged_or_unrelated_matches_are_not_explanations(self):
        cards = self._cards([
            ('前Temu日本负责人推出新家具品牌，主打低价', True, '低价叙事会强化价格划算的感知', {}),
            ('日经趋势把Temu列为爆款', True, '文章未谈价格，不能直接支持价格竞争力下降，只能作为热度背景', {}),
            ('报道称Temu工厂靠低薪压低价格', True, '若后续成本上升，可能削弱价格竞争力', {'scores': {'time': 2, 'geo': 2, 'metric': 1, 'evidence': 1, 'multi': 1}}),
            ('Temu用户快速增加', True, '用户增长会削弱价格竞争力感知', {'scores': {'time': 2, 'geo': 2, 'metric': 0, 'evidence': 2, 'multi': 2}}),
            ('报道称Temu靠小单快反实现低价', True, '文章强调平台控价逻辑，能作为Temu价格竞争力走弱的对照背景', {}),
            ('Temu调整结账规则', True, '若执行稳定有助于提升价格感知，但若投诉增加也可能削弱价格竞争力', {}),
        ], target_gap=-3.6)
        self.assertEqual(cards['N4']['role'], 'background')
        self.assertEqual(cards['N5']['role'], 'background')   # 假设句即使 metric=2 也不当解释
        self.assertNotIn('N0', cards)
        self.assertEqual(cards['N1']['role'], 'background')
        self.assertEqual(cards['N2']['role'], 'background')
        self.assertNotIn('N3', cards)
        parse = platform_attribution.parse_claims
        self.assertEqual(parse({'claims': [{'group_id': 'P1', 'claim': '现有新闻未涉及价格或介绍可信，难以解释用户可信感下滑'}]}, {'P1'}), {})
        self.assertEqual(parse({'claims': [{'group_id': 'P1', 'claim': 'Temu依赖低价分工，若补贴调整，可能让价格竞争力减弱'}]}, {'P1'}), {})
        self.assertEqual(parse({'claims': [{'group_id': 'P1', 'claim': '置き配强制化通常有助于提升配送可靠感，方向上不符合配送可靠下降的变化'}]}, {'P1'}), {})
        self.assertEqual(parse({'claims': [{'group_id': 'P1', 'claim': 'Temu结账加价被用户投诉，可能削弱价格竞争力感知'}]}, {'P1'}),
                         {'P1': 'Temu结账加价被用户投诉，可能削弱价格竞争力感知'})

    def test_same_event_merges_rewordings_but_not_different_sessions(self):
        same = platform_attribution.same_event
        self.assertTrue(same({'key_fact': 'SHEIN在大阪设日本第二个退货仓，9月起正式运营并覆盖西日本。'},
                             {'key_fact': 'SHEIN在大阪启用日本第二个退货专用仓，退货处理时间缩短约8小时'}))
        self.assertFalse(same({'key_fact': 'TikTok直播电商“燕频道”卖出NANO泡泡美容液，开售约10分钟销售额突破600万日元'},
                              {'key_fact': 'TikTok直播电商“燕频道”销售RESNOBE安瓶，开售约10分钟销售额突破1000万日元'}))
        self.assertFalse(same({'key_fact': '日经Trendy将TikTok Shop列为2026年热销商品第2位'},
                              {'key_fact': '日经Trend称TikTok Shop的LIVE拍卖等功能在日本带动新购物潮流'}))
        self.assertFalse(same({'key_fact': 'SHEIN日本启动#SHEIN1111促销，最高95%折扣，11月11日全品包邮并发放优惠券'},
                              {'key_fact': 'SHEIN日本举办周年记念促销，服饰到生活杂货最高九折，配合免运费券和大额优惠券'}))

    def _section(self, label, gap, dimension):
        row = {'brand': 'Rakuten', 'question_id': 'C8_4', 'label': label, 'gap': gap}
        sign = 'up' if gap > 0 else 'down'
        groups = {(dimension, sign, ''): [(row, gap)]}
        return dict(brand='Rakuten', segment=kpi_anomaly.SEGMENT_TOTAL, horizon='current', period='26Q3 → 26Q4', base_period='26Q3',
                    curr_period='26Q4', title='本季度变化', nps=-0.4, groups=groups, targets=[('P0001', sign, groups[dimension, sign, ''], False)])

    @staticmethod
    def _card(fact, url, role='main', tier='C', score=9, mechanism='活动强化促销吸引力'):
        return {'anomaly_id': 'P0001', 'role': role, 'total_score': score, 'key_fact': fact, 'url': url, 'source_tier': tier,
                'mechanism': mechanism, 'role_reason': ''}

    def test_off_topic_cards_are_dropped_when_enough_on_topic_evidence(self):
        section = self._section('积分奖励有吸引力', 3.0, '价格与促销')
        cards = [self._card('楽天市場福袋销量5年增约33倍，低价受欢迎', 'https://a.example/1'),
                 self._card('Rakuten黑五活动11月20日开卖，回顾折扣与积分返还规则', 'https://b.example/2'),
                 self._card('Azone关闭自营站并引导用户转向Rakuten店，理由是强化个人信息保护', 'https://c.example/3', score=8),
                 self._card('Rakuten卖家称无评价商品难被检索', 'https://d.example/4', role='support', score=7)]
        text = platform_attribution.compose([section], cards, {})[0]['attribution']
        self.assertIn('福袋', text)
        self.assertIn('黑五', text)
        self.assertNotIn('Azone', text)
        self.assertNotIn('无评价商品', text)
        requests = platform_attribution.synthesis_requests([section], cards, {})
        self.assertEqual(len(requests['Rakuten'][0]['news']), 2)
        # 都没写到主题时整组写“暂缺”，不拿无关新闻凑依据
        only_off = platform_attribution.compose([section], cards[2:3], {})[0]['attribution']
        self.assertNotIn('Azone', only_off)
        self.assertNotIn('暂缺可核对的解释材料', only_off)

    def test_topic_must_be_in_this_platforms_clause_and_follow_the_label(self):
        on_topic = platform_attribution.on_topic
        mixed = {'key_fact': 'Rakuten表示将强化AI与咨询质量，Amazon强调物流投入'}
        self.assertFalse(on_topic(mixed, '物流配送', brand='Rakuten'))
        self.assertTrue(on_topic(mixed, '物流配送', brand='Amazon'))
        self.assertTrue(on_topic({'key_fact': '媒体称SHEIN和Temu部分商品检出有害物质'}, '商品质量', brand='TEMU'))
        recruit = {'key_fact': 'Cellest为TikTok Shop创作者招募提供支持，并推出直播电商专业事务所合作'}
        self.assertTrue(on_topic(recruit, '内容', ['直播有吸引力'], 'TikTok Shop'))
        self.assertFalse(on_topic(recruit, '内容', ['直播商品介绍可信'], 'TikTok Shop'))
        self.assertTrue(on_topic({'key_fact': 'TikTok LIVE被曝使用AI音声自动回复'}, '内容', ['直播商品介绍可信'], 'TikTok Shop'))
        # 相反证据没写到本平台这一项时不列
        section = self._section('按指定方式放置包裹', -2.8, '物流配送')
        card = self._card(mixed['key_fact'], 'https://a.example/1', role='contradict', score=8)
        self.assertNotIn('暂缺可核对的解释材料', platform_attribution.compose([section], [card], {})[0]['attribution'])

    def test_repeated_source_tags_are_numbered(self):
        section = self._section('积分奖励有吸引力', 3.0, '价格与促销')
        fact = 'Rakuten黑五活动11月20日开卖，回顾折扣与积分返还规则'
        cards = [self._card(fact, f'https://m{i}.example/x', tier=t) for i, t in enumerate('DCCC')]
        brief = platform_attribution.compose([section], cards, {})[0]
        links = [seg['text'] for line in brief['rich'] for seg in line['segments'] if seg.get('url')]
        self.assertEqual(links, ['链接', '媒体1', '媒体2'])   # 同类来源编号，最多列三个

    def test_opposite_only_evidence_uses_wording_of_its_dimension(self):
        section = self._section('按指定方式放置包裹', -2.8, '物流配送')
        card = self._card('楽天市場10月30日起置き配设置将原则必需', 'https://a.example/1', role='contradict', score=7,
                          mechanism='可能提升消费者对投递安排的感知')
        text = platform_attribution.compose([section], [card], {})[0]['attribution']
        self.assertIn('相关举措按常理应有助于该项改善', text)
        self.assertNotIn('优惠门槛', text)
        self.assertIn('相反证据：楽天市場10月30日起置き配设置将原则必需', text)

    def test_mechanism_polarity_strips_negated_clauses_and_market_guards(self):
        self.assertEqual(anomaly_report.mechanism_polarity('强化互动参与，有助于直播氛围，而非解释内容感知下降'), 'up')
        self.assertEqual(anomaly_report.mechanism_polarity('通常会增强内容吸引力，方向上不支持内容感知下降'), 'up')
        self.assertEqual(anomaly_report.mechanism_polarity('误配与丢件问题削弱配送可靠性感知'), 'down')

        row_future = {'_anomaly_article_id': 'NF', 'title': 'Rakuten黑五2026预测', 'published_at': '2026-10-15', 'article_url': 'https://x.example/f'}
        ai_future = {'NF': {'event_date': '', 'effective_date': '', 'geo_scope': 'national', 'key_fact': 'Rakuten黑五2026被预测将于11月20日至27日举行',
                            'matches': [{'anomaly_id': 'P0001', 'explains_direction': True, 'mechanism': '促销强化吸引力', 'scores': dict.fromkeys(anomaly_report.SCORE_KEYS, 2)}]}}
        targets = {'P0001': {'anomaly_id': 'P0001', 'brands': ['Rakuten'], 'items': [{'label': '促销折扣有吸引力', 'gap': 3.0}]}}
        cards, unused = anomaly_report.build_cards([row_future], ai_future, targets, field_start=date(2026, 10, 1), field_end=date(2026, 10, 31), country_code='japan', country_label='日本')
        self.assertEqual(cards, [])
        self.assertIn('晚于访问期结束', unused[0]['reason'])

        row_foreign = {'_anomaly_article_id': 'NM', 'title': 'Amazon drones expansion', 'published_at': '2026-06-15', 'article_url': 'https://x.example/m'}
        ai_foreign = {'NM': {'event_date': '', 'effective_date': '', 'geo_scope': 'unknown', 'key_fact': 'Amazon计划将无人机配送扩展至芝加哥和亚特兰大',
                             'matches': [{'anomaly_id': 'P0001', 'explains_direction': True, 'requires_review': True, 'nli_status': 'aligned',
                                          'mechanism': '提升配送速度', 'scores': {'time': 2, 'geo': 0, 'metric': 2, 'evidence': 2, 'multi': 1}}]}}
        t_mx = {'P0001': {'anomaly_id': 'P0001', 'brands': ['Amazon'], 'items': [{'label': '送货速度快', 'gap': 2.0}]}}
        cards_mx, _ = anomaly_report.build_cards([row_foreign], ai_foreign, t_mx, field_start=date(2026, 6, 1), field_end=date(2026, 6, 30), country_code='mx', country_label='墨西哥')
        self.assertEqual(cards_mx[0]['geo_scope'], 'other_country')
        self.assertEqual(cards_mx[0]['role'], 'background')

    def test_assortment_topic_and_off_topic_background_filtering(self):
        on_topic = platform_attribution.on_topic
        self.assertFalse(on_topic({'key_fact': '在Amazon买了手机却收到终端：如何向Profeco投诉', 'title': 'Profeco'}, '商品丰富度', brand='Amazon'))
        self.assertTrue(on_topic({'key_fact': 'Amazon.com.mx提供超500万种产品', 'title': 'Amazon'}, '商品丰富度', brand='Amazon'))
        self.assertTrue(on_topic({'key_fact': 'TikTok Shop在Hot Sale期间实现增长', 'title': 'Hot Sale'}, '价格与促销',
                                   ['商品价格有竞争力', '价格和促销真实可信'], 'TikTok Shop'))

        section = self._section('商品品类丰富', 2.5, '商品丰富度')
        off_bg = {**self._card('Amazon打击假冒和盗版', 'https://x.example/b', role='background'), 'geo_scope': 'unknown', 'role_reason': '新闻主题与该组指标不直接对应'}
        out = platform_attribution.compose([section], [off_bg], {})[0]['attribution']
        self.assertNotIn('暂缺可核对的解释材料', out)
        self.assertNotIn('同期海外或行业', out)

        sec_speed = self._section('送货速度快', 3.2, '物流配送')
        opp_rev = {**self._card('Amazon微笑SALE期间配送延迟', 'https://x.example/s', role='review', mechanism='延迟能解释配送速度感知上升'),
                   'role_reason': '本地方向核查：方向相反', 'local_nli': [{'status': 'opposite'}]}
        out_rev = platform_attribution.compose([sec_speed], [opp_rev], {})[0]['attribution']
        self.assertNotIn('延迟能解释配送速度感知上升', out_rev)
        self.assertIn('方向相反', out_rev)


class ArgumentDirectionReliabilityTest(unittest.TestCase):
    """2026-11-17 多维度核查“新闻 → 论点”：正向/反向、取消利好、减少坏事、让步转折、假设对冲、业绩数字、事实与说明相反、归因句方向。"""

    POLARITY_CASES = [
        # 增加好东西 / 减少坏东西 = 变好
        ('平台推出运费补贴，降低用户运费，有助于提升价格吸引力感知', 'up'),
        ('下调免运费门槛，使消费者更容易享受免运优惠', 'up'),
        ('平台扩充自营配送网络，缩短配送时间，加快到货', 'up'),
        ('配送延误投诉明显减少，消费者对配送可靠性的担忧缓解', 'up'),
        ('平台下架问题商品并处罚违规商家，降低消费者买到劣质品的风险', 'up'),
        ('打击虚假宣传，让商品介绍更可信', 'up'),
        ('不再强制收取退货运费，退货更省心', 'up'),
        ('SHEIN在大阪启用第二个退货仓，退货时效缩短约8小时', 'up'),
        # 减少好东西 / 增加坏东西 = 变差
        ('平台取消全场免运费，用户实际支付的运费增加', 'down'),
        ('积分返还比例下调，积分奖励吸引力减弱', 'down'),
        ('平台终止部分商品的补贴，价格竞争力下降', 'down'),
        ('提高免运费门槛，消费者更难享受免运', 'down'),
        ('关税上调推高进口商品售价，价格优势收窄', 'down'),
        ('平台卷入虚假折扣争议，消费者对折扣真实性产生怀疑', 'down'),
        ('海关执法会强化消费者对低价商品质量的疑虑', 'down'),
        ('配送误配和盗难会削弱包裹完好送达的感受', 'down'),
        ('推荐功能被认定有合规问题，通常不利于直播与短视频吸引力提升', 'down'),
        ('TikTok LIVE被曝AI语音自动回复评论，可能削弱直播真实感，让消费者对介绍和折扣更不放心', 'down'),
        # 让步转折、竞争对手、因果链
        ('虽然平台推出了限时折扣，但同期多次涨价让消费者觉得价格不再有优势', 'down'),
        ('尽管有个别配送延误报道，但平台扩建仓库后整体到货速度明显加快', 'up'),
        ('竞争对手Amazon大幅降价，相对削弱了Rakuten的价格竞争力', 'down'),
        ('亚洲直发成本上升促使平台采用墨西哥本地仓配，有助于改善按时送达感知', 'up'),
        ('SHEIN以大额折扣、免邮和券包直接改善到手价，能够提升消费者对促销吸引力的感知', 'up'),
        # 结论句
        ('安全检查强化与质量评价下降的方向不一致', 'up'),
        ('免税撤销说明税费上升会压低跨境商品价格吸引力，与TEMU价格竞争力下降方向一致', 'down'),
        ('推出最高五折活动，属于直接提升促销吸引力的动作，可与价格感知下降形成反向解释', 'up'),
        # 说不清的不给方向
        ('若执行稳定，置き配新规有助于提升收货便利', ''),
        ('预计黑五将带来大量折扣', ''),
        ('活动规模较小，未必能提升整体折扣感知', ''),
        ('该稿强调直播供给和运营支援，并未说明会降低内容可信度', ''),
        ('平台推荐功能遭监管质疑，会削弱用户信任，但与直播折扣可信下降的直接机制不完全一致', ''),
        ('可能提升消费者对投递安排的感知，但也会带来末端执行成本变化', ''),
        ('TEMU被曝质量问题，部分消费者转向SHEIN', ''),
        ('TikTok Shop日本10月GMV创历史新高', ''),
    ]

    def test_written_direction_of_mechanisms_and_claims(self):
        for text, expected in self.POLARITY_CASES:
            with self.subTest(text=text):
                self.assertEqual(direction_polarity.polarity(text), expected)

    def _cards(self, facts, gap):
        return JapanAttributionQualityTest._cards(self, facts, gap)

    def test_role_follows_direction_and_strength_of_the_argument(self):
        down = self._cards([
            ('Temu取消全场免运费', True, '平台取消全场免运费，用户实际支付的运费增加，削弱价格竞争力', {}),
            ('Temu推出运费补贴', True, '推出运费补贴，降低用户运费，有助于提升价格吸引力', {}),
            ('Temu终止部分商品补贴', False, '平台终止部分商品的补贴，价格竞争力下降', {}),
            ('Temu要求店铺调整结账设置', True, '可能提升结账透明度，但也会带来商家执行成本变化', {}),
            ('Temu日本10月GMV创历史新高', True, '业绩增长说明价格优势被认可', {}),
            ('Temu被曝结账加价，用户投诉增多', True, '加价和投诉会削弱价格竞争力感知', {}),
        ], -3.6)
        self.assertEqual(down['N0']['role'], 'main')         # 取消利好 = 解释下降
        self.assertEqual(down['N1']['role'], 'contradict')   # 补贴会让价格更有吸引力，和下降相反
        self.assertEqual(down['N2']['role'], 'main')         # 模型标反了方向，按说明改回
        self.assertEqual(down['N3']['role'], 'main')         # 说明两边都有，规则不猜，保留模型判断
        self.assertEqual(down['N4']['role'], 'background')   # 只是业绩数字
        self.assertEqual(down['N5']['role'], 'main')
        up = self._cards([
            ('Temu被指到手价高于标价，用户投诉增多', True, '用户更关注价格，促使平台加大补贴，有助于提升价格吸引力', {}),
        ], 3.0)
        self.assertEqual(up['N0']['role'], 'review')         # 事实是坏消息，说明却讲成利好

    def test_claim_written_against_the_metric_direction_is_not_used(self):
        section = JapanAttributionQualityTest._section(self, '价格有竞争力', -3.6, '价格与促销')
        card = JapanAttributionQualityTest._card('Rakuten被指结账加价，用户投诉价格高', 'https://a.example/1',
                                                 mechanism='结账加价会削弱价格竞争力感知')
        text = platform_attribution.compose([section], [card], {}, claims={'P0001': 'Rakuten推出补贴，有助于提升价格吸引力'})[0]['attribution']
        self.assertNotIn('推出补贴', text)
        self.assertIn('结账加价会削弱价格竞争力感知', text)
        same = platform_attribution.compose([section], [card], {}, claims={'P0001': 'Rakuten结账加价引发投诉，削弱价格竞争力感知'})[0]['attribution']
        self.assertIn('Rakuten结账加价引发投诉', same)

    def test_model_only_direction_sends_conflicts_to_review(self):
        # 词表看不出方向时由本地模型补判；补判结果和匹配模型的标注冲突，只转人工核对，不直接改方向
        with mock.patch.object(local_nli, 'text_polarity', return_value='up'):
            cards = self._cards([('Temu本土商品上架', True, '消费者能看到更多日本本土商品', {})], -3.6)
        self.assertEqual(cards['N0']['role'], 'review')
        with mock.patch.object(local_nli, 'text_polarity', return_value='down'):
            cards = self._cards([('Temu本土商品上架', True, '消费者能看到更多日本本土商品', {})], -3.6)
        self.assertEqual(cards['N0']['role'], 'main')

    def test_forecast_articles_are_background_and_flagged_items_hide_behind_strong_evidence(self):
        cards = self._cards([('媒体预测Temu黑五将提供折扣和满减券', True, '折扣活动会提升价格吸引力', {})], 3.0)
        self.assertEqual(cards['N0']['role'], 'background')
        section = JapanAttributionQualityTest._section(self, '价格有竞争力', -3.6, '价格与促销')
        strong = JapanAttributionQualityTest._card('Rakuten被指结账加价，用户投诉价格高', 'https://a.example/1', mechanism='结账加价会削弱价格竞争力感知')
        flagged = {**JapanAttributionQualityTest._card('Rakuten举办大促提供折扣', 'https://b.example/2', role='review', mechanism='大促订单集中会削弱价格感知'),
                   'role_reason': '新闻事实与归因说明方向相反，需人工核对'}
        text = platform_attribution.compose([section], [strong, flagged], {})[0]['attribution']
        self.assertNotIn('举办大促', text)
        self.assertIn('结账加价', text)

    HELD_OUT_CASES = [
        # 2026-11-17 盲测组里先前判不出或差点判错的句子
        ('Temu取消部分商品的最低起送金额限制，小额订单也可下单', 'up'),     # “取消……限制”：限制是对象
        ('海关加强对低价跨境包裹的抽查，清关时间变长', 'down'),             # “低价”只是修饰语
        ('新规减少了包裹被盗的情况，收货更放心', 'up'),                     # “被盗的情况”：被盗仍是对象
        ('平台引入达人资质审核，降低带货内容夸大宣传的比例', 'up'),
        ('平台退货流程从7步简化到3步，退货操作更简单', 'up'),
        ('退货需要先联系卖家审批，流程变得更繁琐', 'down'),
        ('Rakuten积分上限从每月5000点下调到3000点，高频用户获得的积分变少', 'down'),
        ('平台把退货期限从30天缩短到7天，退货更受限制', 'down'),
        ('平台关闭了部分地区的自提点，用户取件更不方便', 'down'),
        ('新功能对部分用户有帮助，但也引发了隐私方面的担忧', ''),           # “但也”：两边都有，不猜
        ('平台推出了新的直播激励计划，但部分主播反映收入下降', ''),
        ('文章聚焦欧洲Temu排名与物流布局，不涉及商品质量或货描相符下滑，无法解释质量类下降。', ''),
    ]

    def test_held_out_wordings(self):
        for text, expected in self.HELD_OUT_CASES:
            with self.subTest(text=text):
                self.assertEqual(direction_polarity.polarity(text), expected)

    def test_background_fallback_must_be_on_topic_and_not_opposite(self):
        section = JapanAttributionQualityTest._section(self, '商品品类丰富', 2.4, '商品丰富度')
        for rows in section['groups'].values():
            for row, _ in rows:
                row.update(question_id='C9_9', dimension_zh='商品丰富度')   # 真实数据里维度由题目表给出
        bg = lambda fact, url, mech: {**JapanAttributionQualityTest._card(fact, url, role='background', mechanism=mech),
                                      'geo_scope': 'other_country', 'role_reason': '不是本地事件，只能作背景'}
        off_topic = bg('Rakuten用AI在全球识别1500万件假冒商品', 'https://a.example/1', '打假会提升正品可信')
        opposite = bg('研究称Rakuten全球活跃卖家和商品品类减少', 'https://b.example/2', '卖家减少会削弱商品品类丰富感')
        on_topic = bg('Rakuten在美国新增数万个品类商品', 'https://c.example/3', '新增商品会提升品类丰富感')
        text = platform_attribution.compose([section], [off_topic, opposite], {})[0]['attribution']
        self.assertNotIn('假冒商品', text)
        self.assertNotIn('活跃卖家', text)
        text = platform_attribution.compose([section], [off_topic, opposite, on_topic], {})[0]['attribution']
        self.assertIn('新增数万个品类', text)

    def test_plans_and_new_buyer_counts_are_not_consumer_actions(self):
        cards = self._cards([('Temu定期购买流通额和新规买家大增，平台拟推续购用户加码积分', True, '积分加码会提升价格吸引力', {}),
                             ('Temu日本10月GMV创新高，创作者带货贡献明显', True, '创作者内容提升价格吸引力', {})], 3.0)
        self.assertEqual(cards['N0']['role'], 'background')
        self.assertEqual(cards['N1']['role'], 'background')


if __name__ == '__main__':
    unittest.main()
