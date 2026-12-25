"""界面回归（2026-12-12）：国旗颜色、网址管理国家名、NPS 页英文、语言切换。"""
import json
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
VOID_TAGS = {'input', 'br', 'img', 'meta', 'link', 'hr', 'source', 'wbr', 'col', 'area', 'base', 'embed', 'param', 'track'}


def _read(rel):
    return (SITE / rel).read_text(encoding='utf-8')


class _ChineseTextFinder(HTMLParser):
    """找出模板里没交给 data-i18n 处理、又含中文的文字和属性。"""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.found = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'data-i18n-attr' not in attrs:
            for name in ('placeholder', 'title', 'aria-label'):
                value = (attrs.get(name) or '').strip()
                if re.search(r'[一-鿿]', value):
                    self.found.append(value)
        if tag not in VOID_TAGS:
            self.stack.append((tag, 'data-i18n' in attrs))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        text = data.strip()
        if not re.search(r'[一-鿿]', text):
            return
        if any(translated for _, translated in self.stack):
            return
        if self.stack and self.stack[-1][0] in ('script', 'style'):
            return
        self.found.append(text)


class FlagColorTests(unittest.TestCase):
    def test_flag_yellow_stripes_survive_the_recolor(self):
        # 换灰蓝配色时，这几面国旗里的黄色被一起换成了灰色
        css = _read('static/workspace.css')
        for code, color in {'de': 'ffce00', 'es': 'f1bf00', 'br': 'ffdf00', 'mx': 'a67c00'}.items():
            head = '.project-source-tab[data-project-country="%s"]::before{' % code
            rule = next(line for line in css.splitlines() if line.startswith(head))
            self.assertIn('%23' + color, rule, code)


class CountryNameTests(unittest.TestCase):
    def test_every_source_country_tab_has_chinese_and_english(self):
        html = _read('templates/user_app.html')
        js = _read('static/workspace.js')
        tabs = re.findall(r'<button[^>]*data-project-country="[a-z]{2}"[^>]*>', html)
        self.assertGreaterEqual(len(tabs), 21)
        for tag in tabs:
            key = re.search(r'data-i18n="(\w+)"', tag)
            self.assertIsNotNone(key, tag)
            self.assertRegex(js, r"(?m)^\s+%s: '[^']+'," % key.group(1))
            self.assertRegex(js, r"(?m)^\s+,%s: '[^']+'" % key.group(1))


class LanguageSwitchTests(unittest.TestCase):
    def test_lookup_uses_only_the_current_language(self):
        # 切回中文时，中文词条下载完之前不能沿用英文词条
        js = _read('static/workspace.js')
        lookup = js[js.index('function rawI18nValue'):js.index('function readableI18nKey')]
        self.assertIn('i18nState.messagesLanguage === i18nState.language', lookup)
        switch = js[js.index('async function setLanguage'):js.index("document.querySelectorAll('[data-language-option]').forEach((button) => {\n  button.addEventListener")]
        self.assertIn('i18nState.cache[i18nState.language]', switch)
        self.assertIn('i18nState.cache[requestedLanguage] = messages', switch)


class NpsEnglishTests(unittest.TestCase):
    def test_nps_template_texts_have_english(self):
        nps = _read('static/nps.js')
        body = nps[nps.index('const NPS_EN_EXACT = {'):nps.index('const NPS_COUNTRY_ZH_EN')]
        keys = {key.replace("\\'", "'") for key in re.findall(r"'((?:[^'\\]|\\.)+)'\s*:", body)}
        finder = _ChineseTextFinder()
        finder.feed(_read('templates/user_nps.html'))
        self.assertEqual([text for text in finder.found if text not in keys], [])


@unittest.skipUnless(shutil.which('node'), 'node 不在 PATH 上')
class NpsEnglishLabelTests(unittest.TestCase):
    """维度名、外部线索标签、统计行在英文界面要换成英文；文件名、来源名、指标名这类数据保持原样。"""

    def translate(self, calls, texts):
        nps = _read('static/nps.js')
        code = nps[nps.index('  const npsTextZhEn = new Map();'):nps.index('  // 记下换成英文之前的中文')]
        script = ("const document = { documentElement: { lang: 'zh-CN' } };\n" + code + '\n' + calls
                  + '\nprocess.stdout.write(JSON.stringify(' + json.dumps(texts, ensure_ascii=False) + '.map(npsEnString)));\n')
        done = subprocess.run(['node', '-e', script], capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return dict(zip(texts, json.loads(done.stdout)))

    def test_ui_labels_turn_english_and_data_stays(self):
        out = self.translate("npsText('上次的文件：', 'Previous file: ');", [
            '内容', '物流配送', '26Q3 → 26Q4 · 价格与促销', '退货与退款 · 线索待核实', '✅本季度变化', '官方1', '日本',
            '日本经济新闻 · 2026-11-04 · 访问期内发布 ·', '平台归因采用新闻 47 条，待复核 1 条', '上次的文件：',
            '· 如果后一期是 QC 选样后的数值，建议先用 Natural Fall（选样前数据）确认各现象方向一致，再用新闻解释。',
            'NPS归因抓取 · 日本 · 2026-09-17至2026-11-18', '直播有吸引力', '演示_日本TTS_NPS_26Q4交付表.xlsx',
        ])
        self.assertEqual(out['内容'], 'Content')
        self.assertEqual(out['物流配送'], 'Logistics')
        self.assertEqual(out['26Q3 → 26Q4 · 价格与促销'], '26Q3 → 26Q4 · Price & promotions')
        self.assertEqual(out['退货与退款 · 线索待核实'], 'Returns & refunds · Lead to verify')
        self.assertEqual(out['✅本季度变化'], '✅This quarter')
        self.assertEqual(out['官方1'], 'Official 1')
        self.assertEqual(out['日本'], 'Japan')
        self.assertEqual(out['日本经济新闻 · 2026-11-04 · 访问期内发布 ·'], '日本经济新闻 · 2026-11-04 · published during fieldwork ·')
        self.assertEqual(out['平台归因采用新闻 47 条，待复核 1 条'], 'Platform attribution uses 47 article(s); 1 to review')
        self.assertEqual(out['上次的文件：'], 'Previous file: ')
        self.assertTrue(out['· 如果后一期是 QC 选样后的数值，建议先用 Natural Fall（选样前数据）确认各现象方向一致，再用新闻解释。'].startswith('· If the later wave'))
        for data in ('NPS归因抓取 · 日本 · 2026-09-17至2026-11-18', '直播有吸引力', '演示_日本TTS_NPS_26Q4交付表.xlsx'):
            self.assertIsNone(out[data], data)


if __name__ == '__main__':
    unittest.main()
