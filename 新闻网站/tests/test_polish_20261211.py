"""2026-12-11 打磨：第 7 轮评审 F2、F3、F4、F5、F8 的修正。"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import anomaly_report as report


def _line(claim, cards, refs, *, period='26Q3 → 26Q4', sign='down', status='direct'):
    return {'kind': 'group', 'group_id': 'P0006', 'period': period, 'sign': sign, 'claim': claim, 'cards': cards, 'refs': refs,
            'evidence_status': status,
            'items': [{'question_id': 'C6_2', 'label': '配送可靠', 'gap': -2.0 if sign == 'down' else 2.0}],
            'segments': [{'text': '[-] ', 'style': 'down'}, {'text': '配送可靠(-2 pt)', 'style': 'bold'}, {'text': '：' + claim},
                         {'text': '(', 'style': 'ref'}, {'text': 'x', 'style': 'ref'}, {'text': ')', 'style': 'ref'}]}


def _review(line, field_end='2026-11-17', field_start='2026-10-01'):
    return report.review_briefs([{'platform': 'Rakuten', 'rich': [line]}], field_end, field_start)[0]['rich'][0]


class PeriodKeyTest(unittest.TestCase):
    """F2：页面按这一版访问期记确认；访问期再改，标记不同，之前的确认不算数。"""

    def test_each_field_period_has_its_own_key(self):
        line = _line('11月4日的搜索趋势带动促销吸引力', [{'role': 'main', 'url': 'https://late', 'published_at': '2026-11-04'}],
                     [{'text': '搜索趋势', 'sources': [{'tag': '官方', 'url': 'https://late'}]}], sign='up')
        first = _review(line, field_end='2026-11-03')
        second = _review(line, field_end='2026-11-01')
        self.assertTrue(first['period_review'])
        self.assertEqual(first['period_review_key'], '2026-10-01~2026-11-03')
        self.assertEqual(second['period_review_key'], '2026-10-01~2026-11-01')
        self.assertEqual(report.period_review_key('', '2026-11-01'), '~2026-11-01')


class StaleEvidenceTest(unittest.TestCase):
    """F3：上期调研之前的新闻解释不了两期之间的变化；和指标同向的新闻不是反证。"""

    CARDS = [
        {'role': 'main', 'url': 'https://rain', 'published_at': '2026-04-07', 'key_fact': '楽天市場で、大雨の影響による配送遅延のお知らせが出た。'},
        {'role': 'contradict', 'url': 'https://sagawa', 'published_at': '2026-04-30', 'key_fact': '楽天市場の店舗が、佐川急便の配送遅延を案内した。'},
        {'role': 'contradict', 'url': 'https://robot', 'published_at': '2026-09-10', 'key_fact': '楽天無人配送将东京丰洲区域扩大，新增约1.7万户可用'},
        {'role': 'support', 'url': 'https://newyear', 'published_at': '2025-12-10', 'key_fact': '楽天市場店铺公告称年末年初期间会有配送延迟'},
    ]

    def test_sentence_built_on_old_news_becomes_pending(self):
        refs = [{'text': '大雨配送延迟', 'sources': [{'tag': '链接', 'url': 'https://rain'}]},
                {'text': '年末年初配送延迟', 'sources': [{'tag': '链接', 'url': 'https://newyear'}]}]
        got = _review(_line('大雨和年末年初配送延迟叠加，让到货稳定性下降', self.CARDS, refs, status='contradict'))
        self.assertEqual(got['claim'], report.STALE_CLAIM_NONE)
        self.assertEqual(got['evidence_status'], 'missing')
        self.assertTrue(got['period_review'])
        self.assertEqual(got['claim_before_period_review'], '大雨和年末年初配送延迟叠加，让到货稳定性下降')
        self.assertTrue(all(r.get('before_period') for r in got['refs']))
        self.assertIn('早于上期调研（约 2026-07-01 之前）', got['missing_hint'])   # 诊断说清楚移出了什么
        text = ''.join(s['text'] for s in got['segments'])
        self.assertNotIn('大雨', text)
        roles = {c['url']: (c['role'], c.get('role_label')) for c in got['cards']}
        self.assertEqual(roles['https://rain'], ('background', report.STALE_LABEL))
        self.assertEqual(roles['https://sagawa'], ('background', report.STALE_LABEL))   # 4 月的延迟早于上期调研
        self.assertEqual(roles['https://robot'][0], 'contradict')                       # 9 月扩大无人配送：真反向，留着
        self.assertEqual(roles['https://newyear'], ('background', report.STALE_LABEL))

    def test_ref_with_one_source_between_the_waves_is_kept(self):
        refs = [{'text': '店铺发货延迟', 'sources': [{'tag': '链接', 'url': 'https://old'}, {'tag': '链接', 'url': 'https://recent'}]}]
        cards = [{'role': 'support', 'url': 'https://old', 'published_at': '2026-03-03', 'key_fact': '店铺发货延迟'},
                 {'role': 'main', 'url': 'https://recent', 'published_at': '2026-10-20', 'key_fact': '店铺发货延迟'}]
        got = _review(_line('店铺发货延迟增多', cards, refs))
        self.assertFalse(got.get('period_review'))
        self.assertFalse(got['refs'][0].get('before_period'))
        self.assertEqual([c['role'] for c in got['cards']], ['background', 'main'])

    def test_same_direction_news_is_not_a_counterexample(self):
        cards = [{'role': 'main', 'url': 'https://a', 'published_at': '2026-10-12', 'key_fact': '店舗が台風による配送の乱れを告知した'},
                 {'role': 'contradict', 'url': 'https://b', 'published_at': '2026-10-20', 'key_fact': '楽天市場の店舗が、佐川急便の配送遅延を案内した。'}]
        refs = [{'text': '台风配送', 'sources': [{'tag': '链接', 'url': 'https://a'}]}]
        line = dict(_line('台风影响配送', cards, refs, status='contradict'), missing_hint='存在相反证据；需要核对时间、范围。')
        got = _review(line)
        self.assertEqual(got['missing_hint'], '')
        self.assertEqual(got['cards'][1]['role'], 'review')
        self.assertEqual(got['cards'][1]['role_reason'], report.SAME_DIRECTION_REASON)
        self.assertEqual(got['evidence_status'], 'direct')   # 没有反证了，标签不能还说“存在相反证据”
        self.assertFalse(got.get('period_review'))

    def test_long_term_lines_look_back_a_year(self):
        self.assertEqual(report.previous_wave_start('2026-10-01', '25Q4 → 26Q4').isoformat(), '2025-10-01')
        self.assertEqual(report.previous_wave_start('2026-10-01', '26Q3 → 26Q4').isoformat(), '2026-07-01')
        self.assertEqual(report.previous_wave_start('2026-03-31', '2025-12 → 2026-03').isoformat(), '2025-12-31')
        self.assertIsNone(report.previous_wave_start('2026-10-01', 'Wave 3 → Wave 4'))
        self.assertIsNone(report.previous_wave_start('', '26Q3 → 26Q4'))

    def test_without_a_start_date_nothing_is_called_old(self):
        refs = [{'text': '大雨配送延迟', 'sources': [{'tag': '链接', 'url': 'https://rain'}]}]
        line = _line('大雨让到货稳定性下降', self.CARDS[:1], refs)
        got = report.review_briefs([{'platform': 'Rakuten', 'rich': [line]}], '2026-11-17')[0]['rich'][0]
        self.assertEqual(got['claim'], '大雨让到货稳定性下降')
        self.assertEqual(got['cards'][0]['role'], 'main')


class CaseTrendTest(unittest.TestCase):
    """F8：列了几个个案，只能写“出现…案例”。"""

    def test_cases_increasing_needs_counts(self):
        cards = [{'role': 'main', 'key_fact': '某主播直播 10 分钟卖出 1 万件'}]
        line = _line('TikTok Shop强化发现式购物，官方伙伴和直播爆款案例增多，可能让用户更容易发现新品', cards, [], sign='up')
        got = _review(line)
        self.assertEqual(got['claim'], 'TikTok Shop强化发现式购物，出现官方伙伴和直播爆款案例，可能让用户更容易发现新品')
        counted = dict(line, cards=[{'role': 'main', 'key_fact': '官方伙伴从上季的 20 家增至 45 家'}])
        self.assertIn('案例增多', _review(counted)['claim'])


class PlainCitationTest(unittest.TestCase):
    """F5：引用里只写要核对什么，不写「本地检索候选」这种检索方式。"""

    def test_search_method_is_not_shown(self):
        self.assertEqual(report.plain_reason('待复核材料（本地检索候选，日期、地域和解释关系尚未核实）：SHEIN 周年大促'),
                         '待复核材料（日期、地域和解释关系待核实）：SHEIN 周年大促')
        self.assertEqual(report.plain_reason('待复核材料（本地检索候选：方向初判一致（日期与地域仍待核实））：X'), '待复核材料（日期与地域待核实）：X')
        self.assertNotIn('本地检索候选', report.plain_reason('本地检索候选：事件日期、生效日期、地域范围和指标解释均需复核。'))


NPS_JS = Path(__file__).resolve().parents[1] / 'static' / 'nps.js'


@unittest.skipUnless(shutil.which('node'), 'node 不在 PATH 上')
class DraftEditLogicTest(unittest.TestCase):
    """F2、F4：页面里改句的暂停与证据标签（直接跑 nps.js 里的同一段函数）。"""

    def run_js(self, body: str):
        source = NPS_JS.read_text(encoding='utf-8')
        start = source.index('  function headlineSegments(')
        end = source.index('  // 来源标签说明')
        script = ('const edits = {};\nfunction npsText(zh) { return zh; }\n' + source[start:end]
                  + '\nconst out = (() => {\n' + body + '\n})();\nprocess.stdout.write(JSON.stringify(out));\n')
        done = subprocess.run(['node', '-e', script], capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_confirmation_is_tied_to_one_field_period(self):
        out = self.run_js('''
          const line = { kind: 'group', claim: '原句的部分依据在访问期之后', period_review: true, period_review_key: '2026-10-01~2026-11-05' };
          const edit = {};
          storeClaim(edit, line, 'SHEIN 11月4日发布搜索趋势，带动促销吸引力', true);
          const sameKey = activeClaim(line, edit);
          const moved = Object.assign({}, line, { period_review_key: '2026-10-01~2026-11-01' });
          return { ok: edit.period_ok, sameKey, moved: activeClaim(moved, edit), legacy: claimSuspended(line, { claim: 'x', period_ok: true }) };
        ''')
        self.assertEqual(out['ok'], '2026-10-01~2026-11-05')
        self.assertEqual(out['sameKey'], 'SHEIN 11月4日发布搜索趋势，带动促销吸引力')
        self.assertEqual(out['moved'], '原句的部分依据在访问期之后')
        self.assertTrue(out['legacy'])

    def test_rewritten_claim_is_pending_until_confirmed(self):
        out = self.run_js('''
          const line = { kind: 'group', claim: '黑五宣传和周年大促提升了促销吸引力', evidence_status: 'direct',
            refs: [{ text: 'SHEIN 黑五宣传', sources: [] }], cards: [{ role: 'main', key_fact: 'SHEIN 黑五宣传' }] };
          const edit = {};
          storeClaim(edit, line, '促销折扣吸引力上升主要是因为全国配送明显提速');
          const before = lineStatus(line, 'k', { k: edit });
          storeClaim(edit, line, edit.claim, true);
          const confirmed = lineStatus(line, 'k', { k: edit });
          storeClaim(edit, line, '换了一种说法');
          const changedAgain = lineStatus(line, 'k', { k: edit });
          storeClaim(edit, line, '黑五宣传和周年大促提升了促销吸引力');
          return { before, confirmed, changedAgain, restored: lineStatus(line, 'k', { k: edit }), left: Object.keys(edit) };
        ''')
        self.assertEqual(out['before'], 'pending')
        self.assertEqual(out['confirmed'], 'direct')
        self.assertEqual(out['changedAgain'], 'pending')
        self.assertEqual(out['restored'], 'direct')
        self.assertEqual(out['left'], [])

    def test_old_refs_leave_the_brackets(self):
        out = self.run_js('''
          const line = { refs: [{ text: '旧', before_period: true }, { text: '期后', after_fieldwork: true }, { text: '两期之间' }] };
          return lineRefs(line, {}).map((r) => r.text);
        ''')
        self.assertEqual(out, ['两期之间'])



class SignificanceWordingTest(unittest.TestCase):
    """只有一个阈值时写「约 6.1 个百分点」，不写「6.1–6.1」。"""

    def _records(self, *pairs):
        import kpi_anomaly
        import kpi_table_reader
        rows = [kpi_table_reader.LongRow(brand='Amazon', question=q, label=q, segment='', prev=a, curr=b, n_prev=500, n_curr=500)
                for q, a, b in pairs]
        return kpi_anomaly._long_records(kpi_table_reader.LongTable(rows=rows, periods=('26Q3', '26Q4')), {})[0], kpi_anomaly

    def test_single_threshold_is_not_a_range(self):
        records, kpi_anomaly = self._records(('C6_1', 40, 42))
        joined = '\n'.join(kpi_anomaly.significance_warnings(records))
        self.assertIn('都不显著', joined)          # 页面靠这几个字把它排进「请先看」
        self.assertRegex(joined, r'需要差值约 \d+\.\d 个百分点')
        self.assertNotRegex(joined, r'(\d+\.\d)–\1')

    def test_different_thresholds_keep_the_range(self):
        records, kpi_anomaly = self._records(('C6_1', 40, 42), ('C1_1', 10, 11))
        self.assertRegex('\n'.join(kpi_anomaly.significance_warnings(records)), r'约 \d+\.\d–\d+\.\d 个百分点')

if __name__ == '__main__':
    unittest.main()
