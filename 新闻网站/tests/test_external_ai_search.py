"""外部 AI 查新闻：指令、解析、核对、导入。"""
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import anomaly_report  # noqa: E402
import external_ai_search as ex  # noqa: E402


def _run():
    item = {'brand': 'TikTok Shop', 'question_id': 'C6_1', 'label': '配送速度快', 'segment': 'Total', 'prev': 30.0,
            'curr': 36.4, 'gap': 6.4, 'significant': True}
    return {
        'country_code': 'japan', 'country_label': '日本', 'field_start': '2026-10-01', 'field_end': '2026-11-18',
        'run_id': 'r1',
    }, {'P0001': {'anomaly_id': 'P0001', 'brands': ['TikTok Shop'], 'items': [item], 'direction_labels': ['物流与配送']},
        'P0002': {'anomaly_id': 'P0002', 'brands': ['Amazon'], 'items': [dict(item, brand='Amazon', gap=-5.0, prev=40, curr=35)]}}


PLAN = {'blocks': [
    {'language': 'ja', 'block': '(配送 OR 物流 OR "翌日配送") (開始 OR 拡大)', 'anomaly_ids': ['P0001']},
    {'language': 'en', 'block': '(delivery OR shipping)', 'anomaly_ids': ['P0001', 'P0002']},
]}


class PromptTests(unittest.TestCase):
    def test_prompt_hides_scores_by_default(self):
        run, groups = _run()
        text = ex.build_prompt(run, ['P0001'], groups=groups, plan=PLAN,
                               known_urls_by_group={'P0001': ['https://a.jp/old']}, site_hosts=['itmedia.co.jp'])
        self.assertIn('[P0001] TikTok Shop', text)
        self.assertIn('明显上升', text)
        self.assertNotIn('36.4', text)
        self.assertIn('配送 / 物流 / 翌日配送 / 開始 / 拡大', text)  # 多组括号拆平
        self.assertIn('https://a.jp/old', text)
        self.assertIn('2026-08-02 至 2026-11-18', text)
        self.assertIn('日语', text)
        self.assertIn('itmedia.co.jp', text)
        self.assertNotIn('P0002', text)
        with_numbers = ex.build_prompt(run, ['P0001'], groups=groups, plan=PLAN, show_numbers=True)
        self.assertIn('30.0 → 36.4', with_numbers)

    def test_prompt_is_plain_text_with_strict_marks(self):
        run, groups = _run()
        text = ex.build_prompt(run, ['P0001', 'P0002'], groups=groups, plan=PLAN)
        for code_mark in ('```', '{', '}', '**', '"items"', '|', '\n# ', '\n- '):
            self.assertNotIn(code_mark, text)
        template = ['【回复开始】', '【新闻开始】'] + [f'【{name}】' for _k, name in ex.PLAIN_FIELDS] + ['【新闻结束】', '【没找到】', '【回复结束】']
        self.assertIn('\n'.join(template), text)  # 模板一行一个标记，顺序固定
        self.assertTrue(text.startswith(ex.PROMPT_HEAD))
        self.assertTrue(text.endswith(ex.PROMPT_TAIL))
        self.assertIn('如 P0001', text)
        # 把指令自己贴回来，读不出任何新闻
        self.assertEqual(ex.extract_items(text), {'items': [], 'not_found': [], 'format': 'prompt'})


PLAIN_REPLY = """好的，以下是结果：
【回复开始】
【新闻开始】
【组编号】P0001
【平台】TikTok Shop
【标题】【速報】TikTok Shop、翌日配送エリアを拡大
【日期】2026-10-05
【媒体】ITmedia
【链接】https://www.itmedia.co.jp/news/articles/2610/05/news100.html
【摘要】TikTok Shop 在日本扩大次日达范围，
覆盖关东和关西。
【原话】「翌日配送のエリアを大幅に拡大する」
【关系】配送更快，解释配送速度评价上升。
【方向】同向
【新闻结束】
【新闻开始】
【组编号】P0002
【标题】Amazon 送料ルール変更
【日期】2026/10/12
【媒体】无
【链接】
https://example.jp/a/2
【摘要】无
【方向】反向
【新闻结束】
【没找到】P0003、P4
【回复结束】
希望有帮助！"""


class PlainParseTests(unittest.TestCase):
    def test_plain_reply(self):
        parsed = ex.extract_items(PLAIN_REPLY)
        self.assertEqual(parsed['format'], 'plain')
        self.assertEqual(parsed['not_found'], ['P0003', 'P0004'])
        first, second = parsed['items']
        self.assertEqual(first['title'], '【速報】TikTok Shop、翌日配送エリアを拡大')  # 标题里的【】不当标记
        self.assertEqual(first['summary'], 'TikTok Shop 在日本扩大次日达范围， 覆盖关东和关西。')  # 换行的续上
        self.assertEqual(first['quote'], '翌日配送のエリアを大幅に拡大する')
        self.assertEqual(first['url'], 'https://www.itmedia.co.jp/news/articles/2610/05/news100.html')
        self.assertEqual(second['url'], 'https://example.jp/a/2')  # 内容写在下一行
        self.assertEqual((second['source'], second['summary']), ('', ''))  # “无”当空
        self.assertNotIn('希望', json.dumps(parsed, ensure_ascii=False))  # 回复标记外的客套话不读

    def test_plain_reply_with_markdown_noise_and_citations(self):
        text = ('**【回复开始】**\n1. **【新闻开始】**\n- **【组编号】** P0001\n- **【标题】**：楽天ポイント改定 [1]\n'
                '- **【链接】**：[https://corp.rakuten.co.jp/news/1005.html](https://corp.rakuten.co.jp/news/1005.html)\n'
                '- **【日期】**：2026年10月5日\n**【新闻结束】**\n**【回复结束】**')
        item = ex.extract_items(text)['items'][0]
        self.assertEqual(item['title'], '楽天ポイント改定')
        self.assertEqual(ex.clean_url(item['url']), 'https://corp.rakuten.co.jp/news/1005.html')
        self.assertEqual(ex.parse_any_date(item['date']).isoformat(), '2026-10-05')

    def test_plain_reply_squashed_into_one_line(self):
        text = ('【回复开始】【新闻开始】【组编号】P0001【标题】A news【日期】2026-10-02【链接】https://a.jp/1【方向】同向【新闻结束】'
                '【新闻开始】【组编号】P0001【标题】B news【链接】https://a.jp/2【新闻结束】【没找到】无【回复结束】')
        parsed = ex.extract_items(text)
        self.assertEqual([i['url'] for i in parsed['items']], ['https://a.jp/1', 'https://a.jp/2'])
        self.assertEqual(parsed['not_found'], [])

    def test_squashed_line_with_bullets_and_bold_marks(self):
        # 挤成一行、每个标记前带“- ”和“**”：以前值尾巴会带上“ -”“**”，链接末尾多一个“-”
        text = ('【回复开始】 - **【新闻开始】** - 【组编号】P0001 - 【标题】A news - 【链接】https://a.jp/1 '
                '- 【方向】反向 - **【新闻结束】** 【回复结束】')
        items = ex.extract_items(text)['items']
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]['title'], items[0]['url']), ('A news', 'https://a.jp/1'))

    def test_reply_after_echoed_prompt_head_is_kept(self):
        # AI 先复述了指令第一句再回答：不能把整段当成“贴的是指令”丢掉
        parsed = ex.extract_items(ex.PROMPT_HEAD + '\n好的，我来查。\n' + PLAIN_REPLY)
        self.assertEqual(parsed['format'], 'plain')
        self.assertEqual(len(parsed['items']), 2)

    def test_hostile_inputs_finish_fast(self):
        # 以前：6 万个空格 31.8 秒、JSON 里 3 万个空行 4.7 秒、3000 个引用角标 1.9 秒
        cases = {
            'spaces_in_value': '【回复开始】\n【新闻开始】\n【标题】a' + ' ' * 60000 + 'b\n【链接】https://a.jp/1\n【新闻结束】\n【回复结束】',
            'blank_lines_json': '{' + '\n' * 30000 + '"items": []}',
            'cite_spaces': '【新闻开始】\n【标题】a' + ' [1]' * 3000 + ' x\n【链接】https://a.jp/1\n【新闻结束】',
        }
        for name, text in cases.items():
            with self.subTest(name):
                started = time.perf_counter()
                ex.extract_items(text)
                self.assertLess(time.perf_counter() - started, 1.0)

    def test_plain_reply_missing_item_marks_and_brackets(self):
        no_marks = ex.extract_items('【组编号】P0001\n【标题】X\n【链接】https://x.jp/1\n【组编号】P0002\n【标题】Y\n【链接】https://y.jp/2')
        self.assertEqual([(i['group'], i['url']) for i in no_marks['items']], [('P0001', 'https://x.jp/1'), ('P0002', 'https://y.jp/2')])
        numbered = ex.extract_items('[回复开始]\n【新闻 1 开始】\n【标题】Z\n【链接】https://z.jp/1\n【新闻 1 结束】\n[回复结束]')
        self.assertEqual(numbered['items'], [{'title': 'Z', 'url': 'https://z.jp/1'}])
        bare = ex.extract_items('标题：Bare one\n链接：https://bare.jp/1\n日期：2026-10-03\n\n标题：Bare two\n链接：https://bare.jp/2')
        self.assertEqual(bare['format'], 'plain')
        self.assertEqual([i['title'] for i in bare['items']], ['Bare one', 'Bare two'])

    def test_plain_all_not_found_and_echoed_prompt(self):
        parsed = ex.extract_items('【回复开始】\n【没找到】P0001、P0002\n【回复结束】')
        self.assertEqual((parsed['items'], parsed['not_found'], parsed['format']), ([], ['P0001', 'P0002'], 'plain'))
        run, groups = _run()
        prompt = ex.build_prompt(run, ['P0001'], groups=groups, plan=PLAN)
        echoed = ex.extract_items(prompt + '\n' + PLAIN_REPLY)
        self.assertEqual(len(echoed['items']), 2)

    def test_direction_words(self):
        self.assertEqual([ex.direction_code(w) for w in ('同向', '反向', '说不清', 'same', 'opposite', '不一致', '')],
                         ['same', 'opposite', 'unclear', 'same', 'opposite', 'opposite', ''])


class ParseTests(unittest.TestCase):
    def test_fenced_json_with_chatter_and_trailing_commas(self):
        text = '好的：\n```json\n{"items":[{"group":"P0001","title":"A","url":"https://a.jp/1","date":"2026-10-02",},],"not_found":["P0002"]}\n```\n希望有帮助'
        parsed = ex.extract_items(text)
        self.assertEqual(parsed['format'], 'json')
        self.assertEqual(parsed['items'][0]['url'], 'https://a.jp/1')
        self.assertEqual(parsed['not_found'], ['P0002'])

    def test_chinese_keys_and_grouped_dict(self):
        parsed = ex.extract_items('{"P0001": [{"标题": "B", "链接": "https://b.jp/2", "发布日期": "2026/10/05"}]}')
        self.assertEqual(parsed['items'][0], {'title': 'B', 'url': 'https://b.jp/2', 'date': '2026/10/05', 'group': 'P0001'})

    def test_markdown_table_and_loose_links(self):
        table = ex.extract_items('| 组 | 标题 | 链接 |\n|---|---|---|\n| P0001 | C | https://c.jp/3 |')
        self.assertEqual(table['format'], 'table')
        self.assertEqual(table['items'][0]['group'], 'P0001')
        loose = ex.extract_items('1. 楽天が送料を変更 https://corp.rakuten.co.jp/news/1005.html（2026年10月5日）')
        self.assertEqual(loose['format'], 'links')
        self.assertEqual(loose['items'][0]['url'], 'https://corp.rakuten.co.jp/news/1005.html')
        self.assertEqual(loose['items'][0]['date'], '2026-10-05')

    def test_route_group(self):
        _, groups = _run()
        self.assertEqual(ex.route_group({'group': '1'}, groups, ['P0001', 'P0002']), 'P0001')
        self.assertEqual(ex.route_group({'platform': 'Amazon'}, groups, ['P0001', 'P0002']), 'P0002')
        self.assertEqual(ex.route_group({}, groups, ['P0002']), 'P0002')
        self.assertEqual(ex.route_group({}, groups, ['P0001', 'P0002']), '')


class CheckTests(unittest.TestCase):
    def _check(self, items, fetch):
        run, groups = _run()
        return ex.check_items(items, run, groups, scope=['P0001', 'P0002'],
                              known_urls_by_group={'P0001': ['https://old.jp/a']}, fetch=fetch)

    def test_verdicts(self):
        def fetch(row):
            url = row['article_url']
            if url.endswith('/ok'):
                return {'article_body_fetch_status': 'ok', 'article_page_title': 'TikTok Shop 翌日配送を拡大',
                        'article_body_excerpt': 'TikTok Shopは日本で翌日配送のエリアを大幅に拡大すると発表した。'}
            if url.endswith('/blocked'):
                return {'article_body_fetch_status': 'failed', 'article_body_fetch_error': '403 Client Error: Forbidden'}
            return {'article_body_fetch_status': 'failed', 'article_body_fetch_error': '404 Client Error: Not Found'}
        items = [
            {'group': 'P0001', 'title': 'TikTok Shop 翌日配送を拡大', 'url': 'https://n.jp/ok', 'date': '2026-10-05',
             'quote': '翌日配送のエリアを大幅に拡大する'},
            {'group': 'P0001', 'title': 'x', 'url': 'https://n.jp/blocked', 'date': '2026-10-06'},
            {'group': 'P0001', 'title': 'y', 'url': 'https://n.jp/fake', 'date': '2026-10-06'},
            {'group': 'P0001', 'title': 'z', 'url': 'https://old.jp/a/', 'date': '2026-10-06'},
            {'group': 'P0002', 'title': 'home', 'url': 'https://n.jp/', 'date': '2026-10-06'},
            {'group': 'P0002', 'title': 'late', 'url': 'https://n.jp/late', 'date': '2026-12-30'},
            {'group': 'P0002', 'title': 'early', 'url': 'https://n.jp/ok', 'date': '2026-09-01'},
        ]
        res = self._check(items, fetch)
        ok, blocked, fake, dup, home, late, early = res
        self.assertEqual((ok['verdict'], ok['selected']), ('ok', True))
        self.assertTrue(any('找到了 AI 给的原话' in n['text'] for n in ok['notes']))
        self.assertEqual(ok['row']['search_query_label'], 'external_ai')
        self.assertEqual(ok['row']['platform_label'], 'TikTok Shop')
        self.assertIn('翌日配送', ok['row']['article_body_excerpt'])
        self.assertEqual((blocked['verdict'], blocked['selected']), ('warn', True))
        self.assertEqual((fake['verdict'], fake['selected']), ('warn', False))
        self.assertTrue(any('404' in n['text'] for n in fake['notes']))
        self.assertEqual(dup['verdict'], 'reject')
        self.assertEqual(home['verdict'], 'reject')
        self.assertEqual(late['verdict'], 'reject')
        self.assertTrue(any('只能作背景' in n['text'] for n in early['notes']))
        self.assertTrue(any('没提到 Amazon' in n['text'] for n in early['notes']))

    def test_page_date_overrides_ai_date(self):
        def fetch(row):
            self.assertNotIn('published_at', row)  # 不把 AI 的日期当提示
            return {'article_body_fetch_status': 'ok', 'article_page_title': 'TikTok Shop',
                    'article_body_excerpt': 'TikTok Shop 配送', 'article_published_at': '2026-06-17T06:00:00-06:00'}
        early = self._check([{'group': 'P0001', 'title': 'TikTok Shop', 'url': 'https://n.jp/a', 'date': '2026-10-10'}], fetch)[0]
        self.assertEqual(early['date'], '2026-06-17')
        self.assertEqual(early['row']['published_at'], '2026-06-17')
        texts = [n['text'] for n in early['notes']]
        self.assertTrue(any('AI 写的是 2026-10-10' in t for t in texts))
        self.assertTrue(any('只能作背景' in t for t in texts))

        def fetch_late(row):
            return {'article_body_fetch_status': 'ok', 'article_page_title': 'TikTok Shop',
                    'article_body_excerpt': 'TikTok Shop', 'article_published_at': '2027-01-20'}
        late = self._check([{'group': 'P0001', 'title': 'TikTok Shop', 'url': 'https://n.jp/b', 'date': '2026-10-10'}], fetch_late)[0]
        self.assertEqual(late['verdict'], 'reject')
        self.assertNotIn('row', late)

    def test_unknown_group_needs_a_pick(self):
        run, groups = _run()
        res = ex.check_items([{'title': 'a', 'url': 'https://n.jp/q', 'date': '2026-10-06'}], run, groups,
                             scope=['P0001', 'P0002'], fetch=None)
        self.assertEqual(res[0]['group_id'], '')
        self.assertFalse(res[0]['selected'])
        self.assertIn('row', res[0])

    def test_sanitize_row(self):
        row = ex.sanitize_row({'article_url': 'https://n.jp/x）', 'title': 't' * 999, 'evil': 'x', 'search_query_label': 'other'})
        self.assertEqual(row['article_url'], 'https://n.jp/x')
        self.assertEqual(len(row['title']), 300)
        self.assertNotIn('evil', row)
        self.assertEqual(row['search_query_label'], 'external_ai')
        self.assertIsNone(ex.sanitize_row({'title': 'no url'}))

    def test_outcome_summary(self):
        rows = [{'article_url': 'https://a/1'}, {'article_url': 'https://a/2'}, {'article_url': 'https://a/3'}]
        cards = [{'url': 'https://a/1', 'role': 'main'}, {'url': 'https://a/2/', 'role': 'review'}]
        self.assertEqual(ex.outcome_summary(rows, cards), {'used': 1, 'review': 1, 'contradict': 0, 'background': 0, 'unused': 1})


class RouteTests(unittest.TestCase):
    def setUp(self):
        import web_app
        self.web_app = web_app
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        originals = (web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR,
                     web_app.ANOMALY_UPLOAD_DIR, anomaly_report.ANOMALY_REPORT_OUTPUT_DIR)
        web_app.APP_SETTINGS_PATH = base / 'settings.json'
        web_app.db_store.DEFAULT_DB_PATH = base / 'news.db'
        anomaly_report.ANOMALY_RUN_DIR = base / 'runs'
        web_app.ANOMALY_UPLOAD_DIR = base / 'runs' / 'uploads'
        anomaly_report.ANOMALY_REPORT_OUTPUT_DIR = base / 'reports'
        anomaly_report.ANOMALY_REPORT_OUTPUT_DIR.mkdir(parents=True)

        def restore():
            (web_app.APP_SETTINGS_PATH, web_app.db_store.DEFAULT_DB_PATH, anomaly_report.ANOMALY_RUN_DIR,
             web_app.ANOMALY_UPLOAD_DIR, anomaly_report.ANOMALY_REPORT_OUTPUT_DIR) = originals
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
        csv = ('brand,question_id,label,prev,curr,n_prev,n_curr\n'
               'TikTok Shop,C6_1,配送速度快,30,36,500,500\n'
               'Amazon,C6_1,配送速度快,40,35,500,500\n')
        analyzed = self.client.post('/api/anomaly/analyze', data={
            'country_code': 'japan', 'kpi_file': (io.BytesIO(csv.encode()), 'JP_NPS_26Q3.csv'),
        }).get_json()
        self.assertTrue(analyzed['ok'], analyzed)
        self.run_id = analyzed['run_id']
        report = self.client.post('/api/anomaly/report', data={'run_id': self.run_id, 'article_source': '__survey_only__'}).get_json()
        self.assertTrue(report['ok'], report)
        self.group_id = next(l['group_id'] for b in report['platform_briefs'] if b['platform'] == 'TikTok Shop'
                             for l in b['rich'] if l['kind'] == 'group')

    def test_non_object_json_body_is_not_a_server_error(self):
        # 以前这 17 个接口收到 [1] 这类请求体直接 500（list 没有 .get）
        paths = ['/api/anomaly/check-quotes', '/api/anomaly/deep-dive-view', '/api/anomaly/delete-history',
                 '/api/anomaly/export-edited', '/api/anomaly/export-merged', '/api/anomaly/external-check',
                 '/api/anomaly/external-prompt', '/api/anomaly/quick-find-cancel', '/api/anomaly/restore-version',
                 '/api/anomaly/save-edits', '/api/anomaly/update-settings', '/api/article-stars', '/api/project-sources',
                 '/api/project-sources/add', '/api/project-sources/batch-add', '/api/project-sources/defaults',
                 '/api/ui-language']
        for path in paths:
            for body in ('[1]', '"text"', '3'):
                with self.subTest(path=path, body=body):
                    res = self.client.post(path, data=body, content_type='application/json')
                    self.assertLess(res.status_code, 500, res.get_data(as_text=True)[:200])
        items = self.client.get('/api/anomaly/history').get_json()['items']
        self.assertIn(self.run_id, {item['run_id'] for item in items}, '删除接口收到坏请求体时不该删掉记录')

    def test_prompt_and_check_routes(self):
        res = self.client.post('/api/anomaly/external-prompt', json={'run_id': self.run_id, 'group_ids': [self.group_id]}).get_json()
        self.assertTrue(res['ok'], res)
        self.assertIn(f'[{self.group_id}] TikTok Shop', res['prompt'])
        self.assertEqual(res['group_count'], 1)
        empty = self.client.post('/api/anomaly/external-prompt', json={'run_id': self.run_id, 'group_ids': []}).get_json()
        self.assertFalse(empty['ok'])
        text = json.dumps({'items': [{'group': self.group_id, 'title': 't', 'url': 'https://news.example.jp/a', 'date': '2026-09-10'}]})
        with mock.patch.object(self.web_app.news_summary_utils, 'fetch_article_body_context',
                               return_value={'article_body_fetch_status': 'ok', 'article_page_title': 't',
                                             'article_body_excerpt': 'TikTok Shop 日本 配送'}) as fetch:
            checked = self.client.post('/api/anomaly/external-check', json={'run_id': self.run_id, 'text': text, 'group_ids': [self.group_id]}).get_json()
        self.assertTrue(checked['ok'], checked)
        fetch.assert_called_once()
        self.assertEqual(checked['items'][0]['group_id'], self.group_id)
        self.assertTrue(checked['items'][0]['selected'])
        nothing = self.client.post('/api/anomaly/external-check', json={'run_id': self.run_id, 'text': '抱歉，没找到。'}).get_json()
        self.assertEqual(nothing['items'], [])
        self.assertIn('【新闻开始】', nothing['message'])
        plain = (f'【回复开始】\n【新闻开始】\n【组编号】{self.group_id}\n【标题】t2\n【日期】2026-09-11\n'
                 '【链接】https://news.example.jp/b\n【方向】反向\n【新闻结束】\n【没找到】无\n【回复结束】')
        checked = self.client.post('/api/anomaly/external-check', json={
            'run_id': self.run_id, 'text': plain, 'group_ids': [self.group_id], 'check_links': False}).get_json()
        self.assertEqual(checked['format'], 'plain')
        self.assertEqual((checked['items'][0]['url'], checked['items'][0]['direction']), ('https://news.example.jp/b', 'opposite'))
        echoed = self.client.post('/api/anomaly/external-check', json={'run_id': self.run_id, 'text': res['prompt']}).get_json()
        self.assertEqual((echoed['items'], echoed['format']), ([], 'prompt'))
        self.assertIn('指令本身', echoed['message'])

    def test_quick_find_with_external_rows_skips_web_search(self):
        row = {'article_url': 'https://news.example.jp/tts-fast', 'title': 'TikTok Shop在日本扩大次日达配送',
               'summary': 'TikTok Shop宣布在日本扩大次日达配送范围，订单送达更快。',
               'article_body_excerpt': 'TikTok Shop宣布在日本多地启用新履约中心并扩大翌日配送范围，消费者明显更快收到商品。',
               'published_at': '2026-08-18', 'platform_label': 'TikTok Shop', 'source_name': '日经', 'country_code': 'japan',
               'source_country_guess': 'JP', 'evil_key': 'x'}
        with mock.patch.object(anomaly_report, '_quick_search_single_group', side_effect=AssertionError('不该联网搜')):
            res = self.client.post('/api/anomaly/quick-find-group', json={
                'run_id': self.run_id, 'group_id': self.group_id, 'external_rows': [row],
            }).get_json()
        self.assertTrue(res['ok'], res)
        self.assertIsNotNone(res['external_outcome'])
        self.assertIn('外部 AI', res['message'])
        saved = anomaly_report.load_run(self.run_id)
        kept = saved.get('quick_find_rows') or []
        self.assertEqual(kept[0]['search_query_label'], 'external_ai')
        self.assertNotIn('evil_key', kept[0])


if __name__ == '__main__':
    unittest.main()
