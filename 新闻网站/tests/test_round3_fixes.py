"""第 3 轮评审修正：访问期之后的新闻、补写归因与删除同步、导出带审稿状态。"""
import unittest

import anomaly_report as report


class AfterFieldworkTest(unittest.TestCase):
    def test_news_after_the_field_end_is_only_a_reference(self):
        cards = [
            {'role': 'main', 'role_label': '主要证据', 'published_at': '2026-11-07'},
            {'role': 'main', 'role_label': '主要证据', 'published_at': '2026-10-28'},
            {'role': 'support', 'role_label': '辅助证据', 'event_date': '2026-11-02', 'published_at': '2026-10-20'},
            {'role': 'contradict', 'role_label': '方向相反', 'published_at': '2026-11-20'},
        ]
        out = report.demote_after_fieldwork(cards, '2026-11-01')
        self.assertEqual([c['role'] for c in out], ['review', 'main', 'review', 'contradict'])
        self.assertEqual(out[0]['role_label'], report.AFTER_FIELD_LABEL)
        self.assertIn('2026-11-01', out[0]['role_reason'])
        self.assertEqual(cards[0]['role'], 'main')            # 原对象不改
        self.assertEqual(report.demote_after_fieldwork(cards, ''), cards)   # 没有访问期就不动

    def test_briefs_cards_follow_the_new_field_end(self):
        briefs = [{'platform': 'TikTok Shop', 'rich': [
            {'kind': 'title'},
            {'kind': 'group', 'status': 'direct', 'cards': [{'role': 'main', 'published_at': '2026-11-07'}]},
        ]}]
        out = report.demote_briefs_after_fieldwork(briefs, '2026-11-01')
        self.assertEqual(out[0]['rich'][1]['cards'][0]['role'], 'review')
        self.assertEqual(briefs[0]['rich'][1]['cards'][0]['role'], 'main')


class ReviewBriefsTest(unittest.TestCase):
    def _line(self, claim, cards, refs):
        return {'kind': 'group', 'group_id': 'P1', 'claim': claim, 'cards': cards, 'refs': refs, 'evidence_status': 'direct',
                'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '直播有吸引力', 'style': 'bold'}, {'text': '：' + claim},
                             {'text': '(', 'style': 'ref'}, {'text': 'x', 'style': 'ref'}, {'text': ')', 'style': 'ref'}]}

    def test_sources_after_the_field_end_leave_the_sentence(self):
        line = self._line('奖项投票和地方直播强化发现式购物',
                          [{'role': 'main', 'url': 'https://a', 'published_at': '2026-11-06'},
                           {'role': 'main', 'url': 'https://b', 'published_at': '2026-10-28'}],
                          [{'text': '奖项投票', 'sources': [{'tag': '官方', 'url': 'https://a'}]},
                           {'text': '地方直播预告', 'sources': [{'tag': '官方', 'url': 'https://b'}]}])
        out = report.review_briefs([{'platform': 'TikTok Shop', 'rich': [line]}], '2026-11-01')[0]
        got = out['rich'][0]
        text = ''.join(s['text'] for s in got['segments'])
        self.assertIn(report.PERIOD_CLAIM, text)
        self.assertNotIn('奖项投票和地方直播', text)          # 建立在期后新闻上的成因不再留在句子里
        self.assertNotIn('https://a', [s.get('url') for s in got['segments']])
        self.assertIn('https://b', [s.get('url') for s in got['segments']])
        self.assertEqual(got['evidence_status'], 'pending')
        self.assertIn(report.PERIOD_CLAIM, out['attribution'])
        # 页面送回的稿再导出：不再改动（保留人工修改）
        again = report.review_briefs([out], '2026-11-01')[0]
        self.assertEqual(again['rich'][0]['segments'], got['segments'])

    def test_a_sentence_that_admits_it_is_only_indirect_becomes_pending(self):
        line = self._line('自动同步指定投递信息，理论上可提升履约准确性，但对当前配送下降只能算间接支持',
                          [{'role': 'review', 'url': 'https://c', 'published_at': '2026-09-24'}],
                          [{'text': '待复核材料：LOGILESS 自动同步', 'sources': [{'tag': '媒体', 'url': 'https://c'}]}])
        got = report.review_briefs([{'platform': 'Rakuten', 'rich': [line]}], '2026-11-01')[0]['rich'][0]
        self.assertEqual(got['claim'], report.HEDGED_CLAIM)
        self.assertEqual(got['evidence_status'], 'missing')
        self.assertIn(report.HEDGED_CLAIM, ''.join(s['text'] for s in got['segments']))

    def test_unsure_machine_translated_numbers_are_dropped(self):
        self.assertEqual(report.drop_unsure_fragments('SHEIN于9月21日至10月5日在日本举办周年大促，部分商品最高9折到9折？最大90%折扣并发放免运费券'),
                         'SHEIN于9月21日至10月5日在日本举办周年大促')
        self.assertEqual(report.drop_unsure_fragments('真的吗？没有数字'), '真的吗？没有数字')


    def test_repeated_source_tags_keep_their_numbers_when_rebuilt(self):
        segs = report._ref_segments([{'text': 'a', 'sources': [{'tag': '媒体', 'url': 'u1'}, {'tag': '媒体', 'url': 'u2'}, {'tag': '官方', 'url': 'u3'}]}])
        self.assertEqual([x['text'] for x in segs if x.get('style') == 'link'], ['媒体1', '媒体2', '官方'])

class ReviewStatusSheetTest(unittest.TestCase):
    def test_excel_keeps_the_reviewed_status_of_each_line(self):
        import tempfile
        from pathlib import Path
        from openpyxl import load_workbook
        run = {'country_code': 'jp', 'country_label': '日本', 'platform_briefs': [{'platform': 'TikTok Shop', 'attribution': 'x', 'rich': [
            {'kind': 'group', 'group_id': 'P0001', 'review_status': '间接解释·范围待核',
             'segments': [{'text': '[+] ', 'style': 'up'}, {'text': '直播有吸引力(+6.6 pt)', 'style': 'bold'}, {'text': '：奖项投票'}]},
        ]}]}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / 'r.xlsx'
            report.write_excel_report(path, run, [], [], [])
            book = load_workbook(path)
            self.assertEqual(book.sheetnames[:2], ['平台归因', '审稿状态'])
            self.assertEqual([c.value for c in book['审稿状态'][2]], ['TikTok Shop', 'P0001', '直播有吸引力(+6.6 pt)', '奖项投票', '间接解释·范围待核'])
            book.close()


class MergedStatusSheetTest(unittest.TestCase):
    def test_merged_excel_has_one_status_sheet_with_a_country_column(self):
        import tempfile
        from pathlib import Path
        from openpyxl import load_workbook
        line = lambda gid, status: {'kind': 'group', 'group_id': gid, 'evidence_status': status,
                                    'segments': [{'text': '直播(+6.6 pt)', 'style': 'bold'}, {'text': '：奖项投票'}]}
        countries = [
            {'code': '日本', 'label': '日本', 'summary': '', 'nps': {'TikTok Shop': [20.0, 22.6]}, 'deep': None, 'periods': ('26Q3', '26Q4'),
             'briefs': [{'platform': 'TikTok Shop', 'attribution': 'x', 'rich': [dict(line('P0001', 'direct'), review_status='待核实')]}]},
            {'code': '德国', 'label': '德国', 'summary': '', 'nps': {'TikTok Shop': [18.0, 19.7]}, 'deep': None, 'periods': ('26Q2', '26Q4'),
             'briefs': [{'platform': 'Temu', 'attribution': 'y', 'rich': [line('P0002', 'indirect')]}]},
        ]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / 'm.xlsx'
            report.write_merged_excel_report(path, countries)
            book = load_workbook(path)
            self.assertEqual([c.value for c in book['各国NPS一览'][1]],
                             ['平台', '日本 上期 26Q3', '德国 上期 26Q2', '日本 本期 26Q4', '德国 本期 26Q4',
                              '日本 变化 pt（26Q3→26Q4）', '德国 变化 pt（26Q2→26Q4）'])
            rows = [[c.value for c in r] for r in book['审稿状态'].iter_rows(min_row=2)]
            self.assertEqual(rows, [['日本', 'TikTok Shop', 'P0001', '直播(+6.6 pt)', '奖项投票', '待核实'],
                                    ['德国', 'Temu', 'P0002', '直播(+6.6 pt)', '奖项投票', '间接解释·范围待核']])
            book.close()


class RebuildFromDraftTest(unittest.TestCase):
    def test_a_run_with_only_the_draft_still_gets_its_table(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        run = {'run_id': 'demo_jp_26q4', 'last_report': {'platform_briefs': [{'platform': 'TikTok Shop', 'rich': []}]}}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp,                 mock.patch.object(report, 'ANOMALY_REPORT_OUTPUT_DIR', Path(tmp)),                 mock.patch.object(report, 'ANOMALY_RUN_DIR', Path(tmp) / 'runs'),                 mock.patch.object(report, 'save_run') as saved,                 mock.patch.object(report.deep_dive, 'build', return_value={'rows': []}):
            self.assertEqual(report.rebuild_deep_dive(run), {'rows': []})
            self.assertTrue(Path(run['last_report_json']).is_file())
            saved.assert_called_once()
        with self.assertRaisesRegex(ValueError, '第 2 步'):
            report.rebuild_deep_dive({'run_id': 'x'})


class StaleHistoryFilesTest(unittest.TestCase):
    def test_old_files_are_not_served_after_the_field_period_changes(self):
        import web_app
        from unittest import mock
        report = {'generated_at': '2026-11-23 16:31:46.825440', 'platform_briefs': [{'platform': 'TikTok Shop'}]}
        export = {'report_generated_at': report['generated_at'], 'exported_at': '2026-11-30 15:55:42',
                  'word_download_url': '/api/anomaly/download/a.docx', 'excel_download_url': '/api/anomaly/download/a.xlsx'}
        item = lambda run: web_app._anomaly_history_item(run, 'r1', report, current=True, edits_rec={}, export_rec=export, period='', quarter='')
        with mock.patch.object(web_app, '_anomaly_download_file_exists', return_value=True):
            fresh = item({'country_code': 'jp'})
            self.assertEqual(fresh['word_download_url'], '/api/anomaly/download/a.docx')
            self.assertFalse(fresh['stale_export'])
            later = item({'country_code': 'jp', 'basis_changed_at': '2026-11-30 16:02:00.000001'})
            self.assertEqual((later['word_download_url'], later['excel_download_url']), ('', ''))
            self.assertTrue(later['stale_export'] and later['basis_changed'])
            earlier = item({'country_code': 'jp', 'basis_changed_at': '2026-11-30 15:00:00.000001'})
            self.assertFalse(earlier['basis_changed'])


class DirectLabelTest(unittest.TestCase):
    def test_direct_needs_most_main_cards_without_caveats(self):
        import evidence_rag
        card = lambda fact, oq=None: {'role': 'main', 'key_fact': fact, 'open_questions': oq or []}
        # Amazon P0004：唯一的主要证据是社交平台摘要，自己写着未区分地区
        one = [card('社交平台热议Amazon配送失误', ['来源为社交平台摘要，可信度低于正式媒体', '且未区分具体地区、承运商和订单类型'])]
        self.assertEqual(evidence_rag.reconcile_status('direct', '讨论升温削弱了评价', [], evidence_rag.main_card_texts(one)), 'indirect')
        # 多数主要证据有保留（单一频道、未量化）：间接
        mostly = [card('a', ['销售额来自单一新频道']), card('b', ['新闻未量化']), card('c')]
        self.assertEqual(evidence_rag.reconcile_status('direct', 'x', [], evidence_rag.main_card_texts(mostly)), 'indirect')
        # 多数主要证据没有保留：保持直接
        clean = [card('官方公告上线新功能'), card('平台规则调整'), card('d', ['新闻未量化'])]
        half = [card('官方公告上线新功能'), card('d', ['新闻未量化'])]          # 一半有保留：不算“超过一半”，保持直接
        self.assertEqual(evidence_rag.reconcile_status('direct', 'x', [], evidence_rag.main_card_texts(half)), 'direct')
        self.assertEqual(evidence_rag.reconcile_status('direct', 'x', [], evidence_rag.main_card_texts(clean)), 'direct')

    def test_exports_recheck_old_direct_labels(self):
        line = {'kind': 'group', 'group_id': 'P0004', 'claim': '讨论升温削弱了评价', 'evidence_status': 'direct', 'refs': [],
                'cards': [{'role': 'main', 'key_fact': 'k', 'open_questions': ['且未区分具体地区']}],
                'segments': [{'text': '配送(-2 pt)', 'style': 'bold'}, {'text': '：讨论升温削弱了评价'}]}
        out = report.review_briefs([{'platform': 'Amazon', 'rich': [line]}], '')[0]['rich'][0]
        self.assertEqual(out['evidence_status'], 'indirect')
        self.assertEqual(report.review_status_rows([{'platform': 'Amazon', 'rich': [out]}])[0][-1], '间接解释·范围待核')


if __name__ == '__main__':
    unittest.main()
