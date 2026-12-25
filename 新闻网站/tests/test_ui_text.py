import re
import unittest
from collections import defaultdict
from pathlib import Path


WORKSPACE_JS = Path(__file__).resolve().parents[1] / 'static' / 'workspace.js'


def dictionary_entries(language: str) -> dict[str, list[str]]:
    """Every key → values in the page's zh-CN / en-US text dictionary."""
    text = WORKSPACE_JS.read_text(encoding='utf-8')
    start = text.index(f"'{language}': {{")
    end = text.index("\n  }", start)
    entries: dict[str, list[str]] = defaultdict(list)
    for line in text[start:end].split('\n')[1:]:
        match = re.match(r"^\s*,?\s*(?:([A-Za-z_][A-Za-z0-9_]*)|'([^']+)')\s*:\s*(.+?),?\s*$", line)
        if match:
            entries[match.group(1) or match.group(2)].append(match.group(3).rstrip(','))
    return entries


class UiTextDictionaryTests(unittest.TestCase):
    def test_no_key_is_defined_twice_with_different_text(self):
        # A later duplicate silently replaces the earlier text; this is how the task list
        # lost its brand count ('{count} 个品牌' was replaced by an email label '品牌数量').
        for language in ('zh-CN', 'en-US'):
            for key, values in dictionary_entries(language).items():
                with self.subTest(language=language, key=key):
                    self.assertEqual(len(set(values)), 1, values)

    def test_brand_count_text_keeps_the_number(self):
        self.assertIn('{count}', dictionary_entries('zh-CN')['brandCount'][0])
        self.assertIn('{count}', dictionary_entries('en-US')['brandCount'][0])


if __name__ == '__main__':
    unittest.main()
