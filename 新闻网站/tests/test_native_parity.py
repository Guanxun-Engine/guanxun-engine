"""Compare the installed extension with the Python reference on the same data."""
from collections import Counter
from difflib import SequenceMatcher
import random
import unittest
from unittest.mock import patch

import dedupe as d
import evidence_rag as e
import kpi_anomaly as k
import gx_similarity

gx = d.gx_native


@unittest.skipIf(gx is None, 'build gx_native first')
class NativeParity(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(942)

    def test_matching_blocks(self):
        pairs = [('', ''), ('ab', 'ba'), ('a' * 256, 'b' + 'a' * 256),
                 ('a' * 201 + '!', 'a' * 203 + '!'), ('🌙月亮', '月亮🌙')]
        for n in [0, 1, 8, 16, 48, 100, 199, 200, 201, 350]:
            for alphabet in ['ab', '可口可乐下单 配送！😄', 'abcdefghijklmnopqrstuvwxyz12345']:
                for _ in range(24):
                    a = ''.join(self.rng.choices(alphabet, k=n))
                    b = ''.join(self.rng.choices(alphabet, k=n))
                    pairs.append((a, b))
                    pairs.append((a[:n//2] + b[n//2:], a))
        for a, b in pairs:
            self.assertEqual(gx.ratio(a, b), SequenceMatcher(None, a, b).ratio(), (a, b))
        for a, b in pairs[:5] + pairs[::47]:
            self.assertEqual(gx.ratio(a, b, False), SequenceMatcher(None, a, b, autojunk=False).ratio())

    def test_document_index(self):
        docs = [Counter(self.rng.choices(range(300), k=i % 50)) for i in range(600)]
        weights = {i: self.rng.random() * 6 for i in range(280)}
        index = gx.PassageIndex(docs, weights)
        for n in (0, 1, 15, 90):
            q = Counter(self.rng.choices(range(350), k=n))
            actual = index.similarities(q)
            self.assertEqual(len(actual), len(docs))
            with patch.object(e, 'gx_native', None):
                for value, doc in zip(actual, docs):
                    self.assertAlmostEqual(value, e._cosine_with_idf(q, doc, weights), places=13)

    def test_exact_groups_and_stats(self):
        rows = [dict(platform='A', source_site='Example', published_at='2026-09-05',
                     title='delivery news ' + str(i % 9), summary='test',
                     article_url=('https://example.org/' + str(i % 17)) if i % 3 else '')
                for i in range(100)]
        before, after = {}, {}
        with patch.object(d, 'gx_native', None):
            expected = d.dedupe_articles(rows, before)
        self.assertEqual(expected, d.dedupe_articles(rows, after))
        self.assertEqual(before, after)
        self.assertEqual(gx.group_rows([], str), {})
        with self.assertRaises(ZeroDivisionError):
            gx.group_rows(rows, lambda row: 1 / 0)

    def test_sparse_cosine(self):
        for _ in range(400):
            a = Counter(self.rng.choices(range(100), k=self.rng.randrange(200)))
            b = Counter(self.rng.choices(range(100), k=self.rng.randrange(200)))
            weights = {i: self.rng.random() * 10 for i in range(80)}
            with patch.object(e, 'gx_native', None):
                expected = e._cosine_with_idf(a, b, weights)
            self.assertAlmostEqual(gx.cosine(a, b, weights), expected, places=13)
        self.assertEqual(gx.cosine({'x': 1}, {'x': 2}, {'x': 0.}), 0.)

    def test_multilingual_counts_and_order(self):
        if not gx.HAS_RUST:
            self.skipTest('Rust disabled')
        alphabet = 'ÇôßÓAa-019Đ中文かなカタไทย배송𠀋🤗😀İi_ แด'
        for _ in range(500):
            text = ''.join(self.rng.choices(alphabet, k=self.rng.randrange(300)))
            with patch.object(e, 'gx_native', None):
                expected = e._extract_ngrams(text)
            self.assertEqual(list(expected.items()), list(e._extract_ngrams(text).items()))

    def test_clusters(self):
        rows = []
        for i in range(70):
            rows.append(dict(platform=str(i % 3), matched_brands=[str(i % 5)],
                             published_at=self.rng.choice(['2026-12-01', '2026-12-15',
                                                          '2026-12-16', 'bad', 'bad2', '']),
                             title='shipping delay in market ' + str(i % 4),
                             article_title='delivery outage at hub ' + str(i % 4)))
        with patch.object(d, 'gx_native', None), patch.object(gx_similarity, 'gx_native', None):
            expected = d.build_ai_dedupe_candidate_clusters(rows)
        self.assertEqual(d.build_ai_dedupe_candidate_clusters(rows), expected)
        self.assertEqual(gx.clusters(list(range(6)), lambda i: {'a', 'b'}, lambda i: 'bad',
                                    14, lambda i,j: (i,j) in [(0,2),(2,5),(1,4)]),
                         [[0,2,5],[1,4]])

    def test_kpi_reports(self):
        for iteration in range(60):
            records = []
            for brand in ['A','B','C','D']:
                for segment in [k.SEGMENT_TOTAL, 'user','nonuser','P3M Initiate',
                                'P3M Not Initiate','gender：M','gender：F']:
                    for q in [k.NPS_ID, 'C1_1','C1_2','C2_1','C2_2','C2_3']:
                        gap = self.rng.choice([-10.,-5.,-2.,-1.,0.,1.,2.,5.,10.])
                        records.append(k.KpiRecord(
                            brand,q,q,'Price' if q.startswith('C1') else 'Logistics',
                            segment,50.,50.+gap,gap,significant=self.rng.choice([True, False]),
                            segment_group='gender' if segment.startswith('gender') else ''))
            with patch.object(k, 'gx_native', None):
                expected = k.detect_anomalies(records)
            self.assertEqual(k.detect_anomalies(records), expected, iteration)


if __name__ == '__main__':
    unittest.main()
