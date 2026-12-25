"""Private export history, quarter-to-quarter follow-up and local usage rates."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from gx_similarity import text_similarity
import json
import math
import re
import sqlite3
import threading
import unicodedata

import case_library
import insight_qc as qc
from insight_memory import digest
import kpi_anomaly
import kpi_table_reader
import research_plan
import runtime_paths

STATES = ('持续', '已结束', '新出现', '待核实')
LOCK = threading.RLock()
SCHEMA = """
CREATE TABLE IF NOT EXISTS export_history(
 owner TEXT NOT NULL, run TEXT NOT NULL, stamp TEXT NOT NULL, stamp_time TEXT NOT NULL,
 market TEXT NOT NULL, period TEXT NOT NULL, facts TEXT NOT NULL, PRIMARY KEY(owner,run,stamp)
);
CREATE INDEX IF NOT EXISTS export_market ON export_history(owner,market,stamp_time);
CREATE TABLE IF NOT EXISTS followups(
 owner TEXT NOT NULL, run TEXT, ref TEXT, state TEXT, note TEXT, updated TEXT, PRIMARY KEY(owner,run,ref)
);
CREATE TABLE IF NOT EXISTS rates(
 owner TEXT NOT NULL, model TEXT NOT NULL, currency TEXT, input REAL, output REAL, PRIMARY KEY(owner,model)
);
"""


@contextmanager
def database(owner):
    if not owner:
        raise ValueError("请先登录。")
    path = runtime_paths.data_path("runtime_data", "insight_review.sqlite3")
    path.parent.mkdir(exist_ok=True, parents=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        with LOCK:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
        with conn:
            yield conn, digest('review', owner)
    finally:
        conn.close()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def period(run):
    rows = run.get("kpi_rows") or [{}]
    main = next((r for r in rows if r.get("question_id") == "NPS" and
                 (r.get("segment") or "Total") == "Total"), rows[0])
    return str(main.get("curr_period") or "").strip()


def market(run):
    code = str(run.get("country_code") or "").casefold()
    return research_plan.KNOWN.get(code, code)


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC",str(s or "")).casefold())


def brand_id(name):
    return norm(kpi_anomaly.canonical_brand(name))


def link_id(url):
    return case_library._identity(url)[1]


def delta(text):
    found = list(qc.VALUE.finditer(text))
    if not found:
        return None
    m = found[-1]
    n = qc.number(m[1])
    if n is not None and n > 0 and not re.search(r'[+＋]',m[1]) and re.search(
            "下降|减少|下滑|降低|回落", text[max(0,m.start()-5):m.start()]):
        n = -n
    return n


def metrics(text):
    """Keep individual labelled changes, including recent and long-term changes with opposite signs."""
    out = []
    text = re.sub(r"^[\s•·]*[\[【]\s*[+\-−=－＋]\s*[\]】]", "", text)
    lead = re.split(r"[：:]", text, 1)[0]
    lead = re.sub(r'[(（]([^()（）]{1,80})[)）]\s*(?=[(（])',
                  lambda m:m[0] if qc.VALUE.search(m[1]) else "",lead)
    for part in re.finditer(r"([^,，、（）()]{1,100})[(（]([^()（）]{1,120})[)）]", lead):
        value = delta(part[2])
        if value is None or not part[1].strip():
            continue
        values = [qc.number(m[1]) for m in qc.VALUE.finditer(part[2])]
        out.append(dict(label=part[1].strip(), number=value, recent=values[0] if len(values)>1 else None))
    return out



def fact(brand, long, kind, seg, line, urls, key="", heading="", items=(), group="", claim=""):
    line=re.sub(r"^([\s•·]*[\[【]\s*[+\-−=－＋]\s*[\]】]\s*)[A-Z]{2}\s*做平行\s*[:：]\s*",r"\1",line)
    lead, _, tail = re.sub(r"[:：]", "：", line, count=1).partition("：")
    amounts = metrics(lead)
    direction = re.match(r"^[\s•·]*[\[【]\s*([+\-−=－＋])",lead)
    if kind == "headline":
        m = qc.NPS.search(line)
        n = delta(m[1]) if m else None
        if n is None:
            return None
        amounts = [dict(label="NPS",number=n,recent=None)]
        sign = qc.sign(n)
    else:
        if not claim:
            claim = re.split(r"[（(]①|[①②③]", tail, 1)[0]
        sign = "flat"
        if direction:
            sign = "up" if direction[1] in "+＋" else "flat" if direction[1]=="=" else "down"
        elif amounts:
            sign = qc.sign(amounts[0]["number"])
        if not amounts:
            amounts = [dict(label=i.get("label",""), number=i.get("gap"), recent=i.get("curr_gap") if long else None)
                       for i in items if i.get("label")]
    for i, a in enumerate(amounts):
        if i<len(items):
            a['qid']=items[i].get('question_id','')
    return dict(key=key, group=group, brand=brand, brand_id=brand_id(brand), long=bool(long),
                segment=seg or "Total", kind=kind, sign=sign, metrics=amounts,
                title=(heading or lead)[:200], claim=claim.strip()[:450],
                topics=research_plan.dimensions(lead),
                urls=list(dict.fromkeys(u for u in urls if qc.urlsplit_safe(u)))[:24])


def from_briefs(briefs):
    result=[]
    for pi, b in enumerate(briefs):
        long=False
        for li, line in enumerate(b.get("rich") or []):
            kind=line.get("kind")
            text=qc.line_text(line)
            if kind == "title":
                long = line.get("horizon") == "long" or "长线" in text
            if kind not in ("headline","group"):
                continue
            current = fact(b.get("platform",""), line.get('horizon')=='long' if line.get('horizon') else long,
                           kind, line.get("segment"), text, qc.urls(line), line.get('_line_key') or f"{pi}-{li}",
                           line.get('dimension',''), line.get("items") or [], line.get("group_id",""),
                           str(line.get('claim') or ""))
            if current:
                result.append(current)
    return result


def similarity(a, b):
    a, b=norm(a),norm(b)
    if not a or not b:
        return 0.
    if a==b:
        return 1.
    if min(len(a),len(b))>=4 and (a in b or b in a):
        return .9
    return text_similarity(a,b,autojunk=False)


def metric_pairs(old,new):
    scores=[]
    for i,a in enumerate(old['metrics']):
        for j,b in enumerate(new['metrics']):
            if a.get('qid') and b.get('qid'):
                sim=1 if a['qid']==b['qid'] else 0
            else:
                sim=similarity(a['label'],b['label'])
            if sim>=.68:
                scores.append((sim,i,j))
    pairs={}
    used=set()
    for _,i,j in sorted(scores,reverse=True):
        if i not in pairs and j not in used:
            pairs[i]=j
            used.add(j)
    return pairs


UNCERTAIN=re.compile('暂无|暂缺|尚无|未找到|待核实|缺乏|待核对|证据不足|材料不足|无法确认|无法判断')


def claim_match(a,b):
    if not a or not b or UNCERTAIN.search(a) or UNCERTAIN.search(b):
        return False
    # Compare specific phrases conservatively. This is not a causal inference.
    a,b=norm(a),norm(b)
    if len(a)<5 or len(b)<5:
        return False
    tokens=lambda s:{s[i:i+3] for i in range(len(s)-2)}
    x,y=tokens(a),tokens(b)
    return len(x&y)/max(1,min(len(x),len(y)))>=.36


def bucket(item):
    return item['brand_id'],item['long'],item['segment'],item['kind']


def prices(db, owner, stats):
    rows=[]
    for model,usage in ((stats.get('reuse') or {}).get("usage") or {}).items():
        price=db.execute("SELECT currency,input,output FROM rates WHERE owner=? AND model=?", (owner,model)).fetchone()
        unit=dict(price) if price else None
        incoming=usage.get("input_tokens") or 0
        outgoing=usage.get("output_tokens") or 0
        estimate=None
        if unit and incoming+outgoing>0 and incoming+outgoing==usage.get("total_tokens"):
            estimate=round((incoming*unit["input"]+outgoing*unit["output"])/1000000,6)
        rows.append(dict(model=model,**usage,rate=unit,estimate=estimate))
    return rows


def set_price(owner,run,data):
    stats=(run.get("last_report") or {}).get('stats') or {}
    model=data.get('model')
    if not isinstance(model,str) or model not in ((stats.get('reuse') or {}).get("usage") or {}):
        raise ValueError("请使用这次报告实际记录的模型。")
    unit=data.get("currency")
    a,b=qc.number(data.get('input')),qc.number(data.get('output'))
    if unit not in ('CNY','USD','EUR','JPY') or any(v is None or not math.isfinite(v) or not 0<=v<=1e7 for v in (a,b)):
        raise ValueError("请填入每百万 Token 的输入、输出单价和币种。")
    with database(owner) as (db,uid):
        db.execute("INSERT OR REPLACE INTO rates VALUES (?,?,?,?,?)",(uid,model,unit,a,b))
        return prices(db,uid,stats)


def usage_prices(owner, run):
    """Read only this account’s unit prices, on demand from the run details."""
    stats = (run.get("last_report") or {}).get("stats") or {}
    if not (stats.get("reuse") or {}).get("usage"):
        return []
    with database(owner) as (db, uid):
        return prices(db, uid, stats)


def remember_export(owner, run, briefs):
    """Keep only exported attribution groups for later quarters. No draft scoring."""
    stamp = (run.get("last_report") or {}).get("generated_at") or ""
    if not stamp:
        return
    groups = [row for row in from_briefs(briefs) if row["kind"] == "group"]
    with database(owner) as (db, uid):
        db.execute("""INSERT OR REPLACE INTO export_history
                      (owner,run,stamp,stamp_time,market,period,facts) VALUES(?,?,?,?,?,?,?)""",
                   (uid, run["run_id"], stamp, now(), market(run), period(run),
                    json.dumps(groups, ensure_ascii=False)))


def _legacy_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _exports(db, uid, active, run_id):
    # Older installations saved confirmed exports alongside unconfirmed drafts.
    # Read only their exports. A re-export of that revision supersedes the legacy row.
    query = """SELECT run,stamp,period,facts,stamp_time FROM export_history
               WHERE owner=:owner AND market=:market AND run!=:run"""
    if _legacy_table(db, "reviews"):
        query += """ UNION ALL SELECT run,stamp,period,facts,stamp_time FROM reviews r
                     WHERE owner=:owner AND market=:market AND stage='导出' AND run!=:run
                     AND NOT EXISTS (SELECT 1 FROM export_history h WHERE
                                     h.owner=r.owner AND h.run=r.run AND h.stamp=r.stamp)"""
    return db.execute(query + " ORDER BY stamp_time DESC", dict(owner=uid, market=active, run=run_id))


def _previous(owner, run):
    """Newest earlier confirmed period per brand. Never use future or unknown periods."""
    active = market(run)
    key = kpi_table_reader.period_key(period(run))
    if not key:
        return []
    brands={brand_id(r.get('brand')) for r in run.get('kpi_rows') or []}
    groups=defaultdict(list)
    best={}
    def ingest(when,origin,source,rows):
        old=kpi_table_reader.period_key(when)
        if not old or key[0]!=old[0] or old>=key:
            return
        for r in rows:
            b=r['brand_id']
            if not b or b not in brands or r['kind']!='group' or not r['claim'] or UNCERTAIN.search(r['claim']):
                continue
            if b not in best or best[b][0]<old:
                best[b]=(old,source)
                groups[b].clear()
            if best[b]!=(old,source):
                continue
            groups[b].append(dict(r,period=when,origin=origin,source_id=source))
    with database(owner) as (db,uid):
        for row in _exports(db, uid, active, run['run_id']):
            label=row['period']
            previous=kpi_table_reader.period_key(label)
            if previous and previous[0]==key[0] and previous<key:
                ingest(label,"个人导出稿",digest(row["run"],row['stamp']),json.loads(row["facts"]))
    for c in case_library.library(run):
        if c.get('origin') in ('CS','项目精选') or c.get('market') not in (run.get('country_code'),active,""):
            continue
        text=c.get('text') or ''
        row=fact(c['brand'],c['long'],'group','Total',text,[],heading=c.get('metric',''))
        if row:
            ingest(c.get("period"),"个人往期稿",digest(c.get("source")), [row])
    return [r for rows in groups.values() for r in rows][:400]


def timeline(owner,run,briefs=None,*,account="",admin=False):
    previous=_previous(owner,run)
    leads=_news_candidates(run,account,admin) if account else []
    if not previous and not leads:
        return []
    current=from_briefs((run.get('last_report') or {}).get('platform_briefs',[]) if briefs is None else briefs)
    current=[r for r in current if r['kind']=='group']
    with database(owner) as (db,uid):
        flags={r['ref']:dict(r) for r in db.execute(
            "SELECT ref,state,note FROM followups WHERE owner=? AND run=?",(uid,run['run_id']))}
    linked=set()
    lines=[]
    def add(old,new,hint):
        item=old or new
        ref=digest(item['brand_id'],item['long'],item['segment'],item.get('source_id') or "current",
                   item["title"],item['claim'],item['urls'])
        flag=flags.get(ref,{})
        lines.append(dict(ref=ref, brand=item["brand"], title=item['title'], long=item['long'],
                          period=item.get("period") or period(run), origin=item.get('origin') or '本期',
                          claim=item['claim'],url=next(iter(item['urls']),''),
                          current=new['claim'] if new and old else '', key=new['key'] if new else '',
                          hint=hint, state=flag.get('state') or "", note=flag.get('note') or ""))
    for a in previous:
        candidates=[]
        for j,b in enumerate(current):
            if bucket(a)!=bucket(b) or not b['claim'] or UNCERTAIN.search(b['claim']):
                continue
            urls={link_id(u) for u in a['urls']} - {''}
            new_urls={link_id(u) for u in b['urls']} - {''}
            overlap=urls & new_urls
            metric=bool(metric_pairs(a,b))
            same=claim_match(a['claim'],b['claim'])
            if overlap or (same and (metric or set(a['topics'])&set(b['topics']))):
                if new_urls-urls and same:
                    hint="解释相似，有新来源"
                elif overlap:
                    hint="引用重合，需核实是否持续"
                else:
                    hint="解释相似，未见新来源"
                candidates.append((int(same)+2*bool(overlap)+metric,j,hint))
        if candidates:
            _,j,hint=max(candidates)
            linked.add(j)
            add(a,current[j],hint)
        else:
            add(a,None,"未见本期依据" if current else "上期结论")
    prior_brands={a['brand_id'] for a in previous}
    for j,b in enumerate(current):
        if (j not in linked and b["brand_id"] in prior_brands and b['claim'] and b['urls']
                and not UNCERTAIN.search(b['claim'])):
            add(None,b,"本期新线索")
    known={link_id(entry['url']) for entry in lines if entry.get('url')}
    for lead in leads:
        if link_id(lead['url']) in known:
            continue
        flag=flags.get(lead["ref"],{})
        lines.append(dict(lead,state=flag.get("state",""),note=flag.get("note","")))
    return lines


def set_state(owner,run,ref,state,note,*,account="",admin=False,briefs=None):
    if state not in STATES or not any(r["ref"]==ref for r in timeline(owner,run,briefs,account=account,admin=admin)):
        raise ValueError("跟进记录已变化，请刷新上期结论。")
    with database(owner) as (db,uid):
        db.execute("INSERT OR REPLACE INTO followups VALUES(?,?,?,?,?,?)",
                   (uid,run['run_id'],ref,state,str(note or "").strip()[:250],now()))


def withdraw(owner,run_id,version=""):
    """Called only after an authorised deletion of a version or entire study."""
    with database(owner) as (db,uid):
        where=" AND stamp=?" if version else ""
        values=(uid,run_id,version) if version else (uid,run_id)
        db.execute("DELETE FROM export_history WHERE owner=? AND run=?"+where, values)
        # Only called when the owner explicitly deletes a version or a report.
        if _legacy_table(db, "baselines"):
            db.execute("DELETE FROM baselines WHERE owner=? AND origin=?"+where,values)
        if _legacy_table(db, "reviews"):
            db.execute("DELETE FROM reviews WHERE owner=? AND run=?"+where,values)
        if not version:
            db.execute("DELETE FROM followups WHERE owner=? AND run=?",values)


def _news_candidates(run, account, admin):
    """Legacy news events are leads, never model evidence or shared conclusions.

    The legacy event index was global. Confirm membership by looking up the URL
    in that run, and use only its own article text, never the pooled event payload.
    """
    from contextlib import closing
    from pathlib import Path
    import account_scope
    import db_store
    path=Path(db_store.DEFAULT_DB_PATH)
    if not path.is_file() or not account:
        return []
    quarter=period(run)
    key=kpi_table_reader.period_key(quarter)
    if not key or key[0]!='d':
        return []
    old=next((str(r["prev_period"]) for r in run.get("kpi_rows") or []
              if r.get("curr_period")==quarter and r.get("prev_period")),None)
    stamp=kpi_table_reader.period_key(old)
    if not stamp or stamp[0]!='d' or stamp>=key:
        return []
    months=3 if re.search(r"Q[1-4]|[季度]",old,re.I) else 1
    def in_range(published):
        d=qc.as_date(published)
        return d and 0<=(stamp[1]-d.year)*12+stamp[2]-d.month<months
    brands={brand_id(r['brand']):r['brand'] for r in run.get('kpi_rows') or [] if r.get('brand')}
    if not brands:
        return []
    result=[]
    seen=set()
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1.8)) as db:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA query_only=1")
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'runs','articles'}<=tables:
                return []
            has_events={'event_run_members','event_articles'}<=tables
            for row in db.execute("""SELECT run_id,metadata_json,output_dir FROM runs
                               WHERE country_code=? ORDER BY generated_at DESC LIMIT 600""",(run.get('country_code'),)):
                info=dict(row)
                assigned=account_scope.run_owner(info)
                # Newer sidecar metadata can identify an owner even for old SQLite rows.
                if assigned is None or (assigned and assigned!=account):
                    continue
                unassigned=not assigned
                if unassigned and (not admin or not has_events):
                    continue
                ids={}
                if has_events:
                    ids={link_id(x[0]):x[1] for x in db.execute("""SELECT
                            json_extract(e.raw_json,'$.article_url'),e.event_id FROM event_run_members m
                            JOIN event_articles e ON m.event_id=e.event_id
                            WHERE m.run_id=? AND json_valid(e.raw_json)""",(row["run_id"],)) if x[0]}
                if unassigned and not ids:
                    continue
                raw=db.execute("""SELECT platform_label,matched_brands,title,title_translated,article_url,
                             published_at,survey_dimensions,stage FROM articles WHERE run_id=?
                             ORDER BY CASE WHEN stage='after' THEN 0 ELSE 1 END,published_at DESC""",
                             (row["run_id"],))
                for a in raw:
                    if not in_range(a['published_at']) or not qc.urlsplit_safe(a['article_url']):
                        continue
                    url=link_id(a['article_url'])
                    if not url or url in seen or (url not in ids and (unassigned or a['stage']!='after')):
                        continue
                    names=[a['platform_label'],*re.split(r'[,，、|;\[\]"]+',str(a['matched_brands'] or ""))]
                    brand=next((brands[brand_id(b)] for b in names if brand_id(b) in brands),None)
                    if not brand:
                        continue
                    title=str(a['title_translated'] or a['title'] or '')[:190].strip()
                    if not title:
                        continue
                    seen.add(url)
                    key=digest('old-news',market(run),ids.get(url) or url,brand)
                    result.append(dict(ref=key, brand=brand, title=str(a['published_at'])[:10], period=old,
                        origin="旧库未归属" if unassigned else "个人新闻", url=a['article_url'],
                        claim=title, long=False, hint="新闻线索，非归因结论", current="",key="", lead=True))
                    if len(result)>=120:
                        return result
    except sqlite3.Error:
        return []
    return result
