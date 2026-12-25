"""Small synthetic retrieval comparison; not a business accuracy benchmark."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evidence_rag as e
import semantic_retrieval as sem
DOCS = [
    "Heavy snowfall forced parcel carriers to suspend deliveries in northern towns.",
    "Refunds are taking several weeks because return requests have accumulated.",
    "The marketplace announced quarterly advertising revenue growth.",
    "台風の影響で配送会社は九州の荷物の引き受けを停止した。",
    "Os clientes não conseguem falar com uma pessoa; o robô repete as mesmas respostas.",
    "Los compradores reciben productos falsificados y de mala calidad.",
]
CASES = [
    ("大雪导致物流配送延迟", "logistics", 0),
    ("售后退款处理速度慢", "after_sales", 1),
    ("台风导致九州停止派送", "logistics", 3),
    ("无法联系人工客服，机器人循环回复", "after_sales", 4),
    ("商品质量差，存在假货", "merchandise", 5),
]
def main():
    results = []
    start = time.perf_counter()
    vectors = sem.encode(DOCS)
    for query, direction, expected in CASES:
        target = {'anomaly_id':'P1', 'title':query, 'directions':[direction], 'items':[{'label':query,'gap':-2}]}
        item = {'query':query,'expected':expected}
        for mode in ['0','1']:
            os.environ['NEWS_SEMANTIC_SEARCH'] = mode
            rows = [{'_anomaly_article_id':str(i),'article_body_excerpt':p} for i,p in enumerate(DOCS)]
            ranked = e.retrieve_and_rerank_paragraphs(rows,[target])['P1']
            item['hybrid' if mode=='1' else 'lexical'] = int(ranked[0]['article_id']) if ranked else None
        item['semantic_only'] = int(sem.similarities(query,vectors).argmax())
        results.append(item)
    os.environ.pop('NEWS_SEMANTIC_SEARCH',None)
    summary = {'model':sem.MODEL,'revision':sem.REVISION,'synthetic_samples':len(results), 'seconds':round(time.perf_counter()-start,3),
               'top1_correct':{mode:sum(r[mode]==r['expected'] for r in results) for mode in ['lexical','semantic_only','hybrid']}, 'cases':results}
    out = Path(__file__).resolve().parents[1] / 'semantic_retrieval_evaluation.json'
    out.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=True))
if __name__ == '__main__': main()
