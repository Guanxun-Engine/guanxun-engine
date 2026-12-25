import unittest
from unittest.mock import patch
import os
import semantic_retrieval as s
import evidence_rag as e
class SemanticTests(unittest.TestCase):
    def test_missing_model_falls_back(self):
        with patch.object(s,'encode',side_effect=FileNotFoundError):
            vectors, state = s.prepare(['text'])
            self.assertIsNone(vectors)
            self.assertEqual(state,'FileNotFoundError')
            result = e.retrieve_and_rerank_paragraphs([{'article_id':'N1','article_body_excerpt':'delivery delay caused by heavy snow'}], [{'anomaly_id':'P1','directions':['logistics'],'items':[{'label':'delivery','gap':-2}]}])
            self.assertTrue(result['P1'])
            self.assertEqual(result['P1'][0]['retrieval_method'],'bm25+ngram')
    def test_switch_disables_model(self):
        with patch.dict(os.environ,{'NEWS_SEMANTIC_SEARCH':'0'}), patch.object(s,'encode') as model:
            self.assertEqual(s.prepare(['text']),(None,'disabled'))
            model.assert_not_called()
