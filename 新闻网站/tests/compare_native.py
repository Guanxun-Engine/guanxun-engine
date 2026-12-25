from pathlib import Path
import sys, random, time, unittest
from datetime import date,timedelta
src=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(src))
import gx_native as gx
import dedupe as d, kpi_anomaly as k, evidence_rag as e

def data(n):
    return [dict(platform='p'+str(i%35),matched_brands=['p'+str((i+1)%35)] if i%5==0 else [],
                 published_at=(date(2024,1,1)+timedelta(days=i%320)).isoformat() if i%23 else 'bad')
            for i in range(n)]

def old_pairs(rows):
    for i,x in enumerate(rows):
        a=d.dedupe_brand_keys(x)
        dt=d.published_date_key(x)
        if not a or not dt:continue
        for j in range(i+1,len(rows)):
            b=d.dedupe_brand_keys(rows[j])
            dt2=d.published_date_key(rows[j])
            if a & b and d.dates_are_close_for_dedupe(dt,dt2): yield i,j

def new_pairs(rows):
    return gx.candidate_pairs(rows,d.dedupe_brand_keys,d.published_date_key,d.AI_DEDUPE_DATE_WINDOW_DAYS)

class Compare(unittest.TestCase):
    def test_significance(self):
        rng=random.Random(27)
        old=k.gx_native
        try:
            k.gx_native=None
            for i in range(5000):
                args=(rng.uniform(-100,100),rng.uniform(-100,100),rng.randrange(1000),rng.randrange(1000))
                nps=bool(i%2)
                self.assertEqual(k.significance(*args,is_nps=nps),gx.significance(*args,nps))
        finally:k.gx_native=old

    def test_rank_score(self):
        rng=random.Random(8)
        rows=[]
        for i in range(5000):
            a,b=rng.randrange(9),rng.randrange(5)
            sem,bm,den=rng.random(),rng.uniform(-1,10),rng.random()
            actual=gx.score(a,b,sem,bm,10,1,i,True,den)
            expected=min(4.,a*.65)+min(3.,b*1.1)+2*sem+2.5*max(bm,0.)/10+1+(.45 if not i else .15 if i==1 else 0)-1.4+max(0.,den-.65)*15
            self.assertAlmostEqual(expected,actual,places=12)
            rows.append(dict(hybrid_score=round(expected,1),lexical_hits=a,index=i))
        self.assertEqual(gx.ranked(rows),sorted(rows,key=lambda x:(-x['hybrid_score'],-x['lexical_hits'])))

    def test_dedupe(self):
        for r in (.7,.74,.76,.8,.84,.86,.88):
            for n in range(11):
                for p in (.5,.76):
                    self.assertEqual(gx.is_duplicate(r,p,n,10,2,True),max(r,p)>=.86 or p>=.76 or (max(r,p)>=.74 and n/10>=.55) or n/10>=.82)
                    self.assertEqual(gx.is_duplicate(r,p,n,10,2,False),r>=.88 or n>=5 or (r>=.8 and n/10>=.48) or (n/10>=.68 and n>=6))
        rows=data(600)+[{},dict(platform='p0',published_at='bad')]
        t=time.perf_counter()
        expected=list(old_pairs(rows))
        t1=time.perf_counter()
        result=list(new_pairs(rows))
        t2=time.perf_counter()
        self.assertEqual(expected,result)
        print('rows',len(rows),'pairs',len(result),'original_ms',round((t1-t)*1000,2),'indexed_ms',round((t2-t1)*1000,2))
if __name__=='__main__':unittest.main()
