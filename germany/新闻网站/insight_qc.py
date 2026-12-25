"""Deterministic checks on the actual edited version, not only model output."""
from __future__ import annotations
from datetime import date
from threading import RLock
_PAIR_LOCK = RLock()
from collections import Counter
import math
import re
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
from zipfile import ZipFile
import insight_sources
import insight_memory

# Use Word's conventional prefixes. Some office readers do not recognise a
# namespaced prefix on OPC Relationships even though it is valid XML.
WORD_NS="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
ET.register_namespace("w",WORD_NS)
ET.register_namespace("r","http://schemas.openxmlformats.org/officeDocument/2006/relationships")

VALUE = re.compile(r'([+\-−＋－]?\s*\d+(?:\.\d+)?)\s*(?:pts?(?![a-z])|pp(?![a-z])|个百分点|点\b)', re.I)
NPS = re.compile(r'(?i)(?<![a-z])NPS(?![A-Za-z])([^，,。；;：:\n]{0,25})')
POLAR = re.compile(r'提升|上升|增长|上涨|提高|增加|改善|下降|下滑|降低|减少|回落|下跌|持平|不变|维持稳定')
UP = {'提升','上升','增长','上涨','提高','增加','改善'}
FLAT = {'持平','不变','维持稳定'}
MARKS = {"up":"+","down":"-","flat":"="}
GRADE = {"main":"直接支持","indirect":"间接支持","context":"背景线索","conflict":"存在矛盾","missing":"证据不足"}


def number(raw):
    if raw is None or isinstance(raw,bool):return None
    try:
        n=float(str(raw).replace('−','-').replace('－','-').replace('＋','+').replace(' ',''))
        return n if math.isfinite(n) else None
    except (TypeError,ValueError):return None


def close(a,b,delta=.011):
    a,b=number(a),number(b)
    return a is not None and b is not None and abs(a-b)<=delta


def sign(value):
    return "flat" if close(value,0,.0049) else "up" if value>0 else "down"


def line_text(line):
    return ''.join(str(s.get("text") or "") for s in line.get("segments",[]) if isinstance(s,dict))


def urls(line):
    return list(dict.fromkeys(str(s["url"]) for s in line.get("segments",[]) if isinstance(s,dict) and s.get("url")))


def as_date(raw):
    try:return date.fromisoformat(str(raw).strip()[:10])
    except (ValueError,TypeError):return None


def timing(card,start,end):
    event=as_date(card.get('event_date'))
    effect=as_date(card.get('effective_date'))
    publication=as_date(card.get('published_date') or card.get('published_at'))
    when=effect or event or publication
    if not when or not start or not end:status='日期待核'
    elif when>end:status='访问期后'
    elif when<start:status='访问期前'
    elif (end-start).days>=6 and (effect or event) and (end-when).days<=1:status='访问期末'
    else:status='访问期内'
    publication_status=('日期待核' if not publication or not start or not end else
                        '访问期前' if publication<start else '访问期后' if publication>end else '访问期内')
    return dict(label=status,day=str(when or ''),published=str(publication or ''),publication_label=publication_status,
                basis="生效" if effect else "事件" if event else "发布")


def evidence(line,saved,start,end):
    sources=urls(line)
    cards={c.get("url"):c for c in (saved or line).get("cards") or [] if isinstance(c,dict) and c.get('url')}
    refs=[]
    roles=set()
    for url in sources:
        c=cards.get(url,{})
        time=timing(c,start,end)
        role=c.get("role")
        if role=="contradict":role="conflict"
        elif role=="background" or c.get('is_macro_clue'):role='context'
        elif c.get('citation_status') in ('snippet','invalid','missing') or not c:role='missing'
        elif time['label'] in ('访问期前','访问期后','访问期末') or c.get('timing_review'):role='context'
        elif role in ('support','supporting','auxiliary','indirect'):role="indirect"
        elif role!='main':role='missing'
        elif c.get('citation_status')!='located' or time['label']=='日期待核':role="indirect"
        roles.add(role)
        refs.append(dict(url=url,source=c.get('source_name') or urlsplit_safe(url),role=role,
                         label=GRADE[role],citation=c.get('citation_status') or 'unverified',**{'timing':time}))
    verified=line.get('evidence_status')
    if saved and saved.get('evidence_status')!='direct' and verified=='direct':
        verified='indirect'
    if 'conflict' in roles or verified=='contradict' or any(
            x.get('result') in ('方向相反','存在相反证据') for x in (saved or line).get('crosscheck') or [] if isinstance(x,dict)):
        level="conflict"
    elif 'main' in roles and verified=='direct' and not line.get('_needs_review'):level="main"
    elif roles & {'main','indirect'}:level='indirect'
    elif 'context' in roles:level='context'
    elif any(not r.get('sources') and r.get('text') for r in line.get('refs') or [] if isinstance(r,dict)):
        level="indirect"
    else:level='missing'
    return level,refs


def urlsplit_safe(url):
    try:
        u=urlsplit(url)
        if u.scheme in ('http','https') and u.hostname and not u.username and not u.password:return u.hostname
    except ValueError:pass
    return ""


def nps_issues(text,expected,add):
    if expected is None:return
    for match in NPS.finditer(text):
        block=match.group(1)
        if re.search('差距|差异|排名|行业|差值|对应|归因|基数|去年同期的',block):continue
        amount=VALUE.search(block)
        words=POLAR.findall(block[:amount.start()] if amount else block)
        if words:
            written='up' if words[-1] in UP else 'flat' if words[-1] in FLAT else 'down'
            if written!=sign(expected) and not re.search("并未|没有|未见|放缓|收窄|止跌|未出现",block):
                add('error','nps_direction',f'NPS 文字方向与 {expected:+g} pt 不一致。')
        if amount:
            amount_text=amount.group(1).strip()
            value=number(amount_text)
            if value is None:continue
            if amount_text[0] not in '+-＋−－' and words and words[-1] not in UP:value=-value
            if not close(value,expected):
                add('error','nps_value',f'NPS 变化应为 {expected:+g} pt，请核对比较期和数字。')
        elif re.search(r'\d\s*[%％]',block):
            add('warning','nps_unit','NPS 变化通常用 pt，请核对百分比口径。')


def manual_metric(lead,rows,brand,seg):
    """A manual entry is traceable only when one exact name/ID maps to one row."""
    lead=re.sub(r'^\s*\[[+\-=]\]\s*','',lead)
    heading=re.split(r'[(（]|(?=[+\-−＋－]?\s*\d+(?:\.\d+)?\s*(?:pt|pp|个百分点))',lead,1,flags=re.I)[0]
    def clean(v):
        return re.sub(r"\s+","",str(v or "")).casefold().strip("：:")
    target=clean(heading)
    if not target:return None
    matches=[r for r in rows if r.get('brand')==brand and (r.get('segment') or 'Total')==seg
             and target in (clean(r.get("question_id")),clean(r.get("label")))]
    return matches[0] if len(matches)==1 else None


def check(run,briefs,summary='',*,uploads=None):
    if not isinstance(briefs,list) or not briefs:raise ValueError('请先保留至少一个平台。')
    start=as_date(run.get('field_start') or run.get('_inferred_field_start'))
    end=as_date(run.get('field_end') or run.get('_inferred_field_end'))
    source_rows=run.get("kpi_rows") or []
    saved=(run.get('last_report') or {}).get('platform_briefs') or []
    canonical={str(l.get('group_id')):(str(b.get('platform') or ''),l)
               for b in saved for l in b.get('rich') or [] if l.get("group_id")}
    indexed={}
    for row in source_rows:
        indexed.setdefault((row.get('brand'),row.get("question_id"),row.get('segment') or "Total"),[]).append(row)
    checks=[]; issues=[]; counts=Counter(); traces={}; seen_ids=set()
    if uploads:
        for level,msg in insight_sources.changed_inputs(run,uploads):
            issues.append(dict(key='',level=level,code='input_file',message=msg,platform='原始文件'))
    for pi,b in enumerate(briefs):
        if not isinstance(b,dict):raise ValueError('平台内容格式不完整。')
        brand=str(b.get('platform') or '')
        horizon="current"
        segment="Total"
        for li,line in enumerate(b.get('rich') or []):
            if not isinstance(line,dict):raise ValueError('归因行格式不完整。')
            if line.get('kind')=='title':
                horizon=line.get('horizon') or ('long' if '长线' in line_text(line) else 'current')
                segment=line.get('segment') or "Total"
                continue
            if line.get('kind') not in ('headline','group'):continue
            group_id=str(line.get('group_id') or '')
            base_brand,base_line=canonical.get(group_id,(brand,None))
            base=base_line or line
            long=(base.get('horizon') or horizon)=='long'
            seg=base.get('segment') or segment
            key=str(line.get('_line_key') or f'{pi}-{li}')[:80]
            label=base.get('dimension') or ('NPS' if line.get('kind')=='headline' else '手工归因')
            item=dict(key=key,platform=brand,title=label,group=group_id,long=long,trace=[],references=[])
            checks.append(item)
            def add(level,code,msg):
                issues.append(dict(level=level,code=code,message=msg,platform=brand,key=key,title=label,long=long))
            def find(qid):
                candidates=indexed.get((brand,qid,seg),[])
                return candidates[0] if len(candidates)==1 else None
            def trace(row):
                src=insight_sources.trace(row,run,long)
                item['trace'].append(src)
                for p in src['pair']:
                    if p.get("number") is not None and not close(p['value'],p["number"]):
                        add("error","cell",f"{src['qid']} 与 {p['sheet']}!{p['cell']} 导入值不一致。")
                if long:
                    src['recent']=insight_sources.trace(row,run,False)['pair']
                return src['delta']
            text=line_text(line)
            for url in urls(line):
                if not urlsplit_safe(url):add('error','invalid_link','仅可引用完整的公开网页链接。')
            if base_brand!=brand:add('error','wrong_platform','指标所属平台与页面不一致。')
            if line.get('kind')=='headline':
                row=find('NPS')
                if row:
                    expected=trace(row)
                    if not long and not close(row.get('gap'),expected):add('error','nps_gap','NPS 变化与本期减上期不一致。')
                    nps_issues(text,expected,add)
                    counts['nps']+=1
                elif NPS.search(text):add('warning','no_nps','找不到唯一的 NPS 原始行，请核对。')
                continue
            counts['groups']+=1
            if group_id:
                if group_id in seen_ids:add('error','duplicate','同一指标组出现了两次。')
                seen_ids.add(group_id)
            if line.get('incomplete'):add('error','incomplete','手工新增行缺少指标或解释，请补齐或删除。')
            old_items=base.get('items') or []
            submitted=line.get('items') or []
            if base_line and [v.get('question_id') for v in submitted]!=[v.get('question_id') for v in old_items]:
                add("error","metric_identity","本行题号与保存的分析记录不一致。")
            numbers=[]
            directions=set()
            lead=text.split("：",1)[0]
            if not old_items and line.get('added'):
                matched=manual_metric(lead,source_rows,brand,seg)
                if matched:
                    old_items=[dict(question_id=matched.get("question_id"))]
                    label=matched.get("label") or matched["question_id"]
                    item['title']=label
            for i,v in enumerate(old_items):
                qid=v.get('question_id')
                row=find(qid)
                if not row:
                    add('warning','no_row',f'{qid} 无法唯一定位至原表，请人工核对。')
                    continue
                delta=trace(row)
                if delta is None:
                    add('warning','missing_baseline',f'{qid} 缺少可比较的基期。')
                    continue
                measured=number(row.get('curr')); earlier=number(row.get('prev'))
                recent=round(measured-earlier,2) if measured is not None and earlier is not None else None
                if not close(row.get('gap'),recent):
                    add('error','gap',f'{qid} 本期变化与本期减上期不一致。')
                if long and recent is not None and not (line.get('added') and len(VALUE.findall(lead))==1):
                    numbers.append(recent)
                numbers.append(delta)
                directions.add(sign(delta))
                counts['metrics']+=1
                for value in [v]+([submitted[i]] if base_line and i<len(submitted) else []):
                    if any(k in value and not close(value[k],n) for k,n in
                           (("gap",delta),("prev",row.get('baseline' if long else 'prev')),
                            ("curr",row.get("curr")),("curr_gap",recent))):
                        add('error','item_change',f'{qid} 与原表不符，正确变化为 {delta:+g} pt。')
                        break
            marker=re.match(r'\s*\[([+\-=])\]',lead)
            if len(directions)==1:
                direction=next(iter(directions))
                if (marker and marker[1]!=MARKS[direction]) or (line.get('sign') and line['sign']!=direction):
                    add('error','mark',f'比较期方向标记应为 [{MARKS[direction]}]。')
            if old_items and numbers:
                pts=list(VALUE.finditer(lead))
                if len(pts)==len(numbers):
                    for m,val in zip(pts,numbers):
                        words=re.search(r'(增长|提升|上升|下降|减少|下滑|持平)\s*$',lead[:m.start()])
                        amount=number(m[1])
                        if words and words[1] not in UP|FLAT and m[1].strip()[0].isdigit() and amount is not None:
                            amount=-amount
                        if not close(amount,val):
                            add('error','visible_number',f'当前展示的变化值有误，请核对 {val:+g} pt。')
                        if words and (('flat' if words[1]=='持平' else 'up' if words[1] in UP else 'down')!=sign(val)):
                            add('error','metric_direction','指标中的升降文字与变化值不一致。')
                elif (base_line and base.get('metrics_text')) or line.get('added'):
                    add("warning","number_format","指标数值数量或单位改变，请核对。")
            elif line.get('added'):
                values=list(VALUE.finditer(lead))
                if len(values)==1 and values[0][1].strip()[0] in '+-＋−－' and marker:
                    n=number(values[0][1])
                    if n is not None and marker[1]!=MARKS[sign(n)]:
                        add("error","manual_mark","手工指标的方向标记与变化值相反。")
                add('warning','manual','手工加入的解释需核对题号、数值及来源。')
            raw_claim=str(line.get("claim") or "")
            for s in line.get("segments",[]):
                if str(s.get("text","")).startswith('：') and not s.get("style"):
                    raw_claim=str(s['text'])[1:]
                    break
            for m in VALUE.finditer(raw_claim):
                chunk=raw_claim[:m.start()]
                direction=re.search(r'(提升|上升|增长|下降|下滑|减少|持平)\s*$',chunk)
                numeric=number(m[1])
                if direction and numeric is not None and ((direction[1] in UP and numeric<0) or
                       (direction[1] not in UP and direction[1] not in FLAT and m[1].strip().startswith(('+','＋'))) or
                       (direction[1] in FLAT and numeric!=0)):
                    add('error','claim_direction','归因正文的升降表述与数字符号相反。')
            nps=find('NPS')
            if nps and NPS.search(raw_claim):
                nps_issues(raw_claim,insight_sources.trace(nps,run,long)['delta'],add)
            grade,refs=evidence(line,base_line,start,end)
            item.update(references=refs,grade=grade,grade_label=GRADE[grade])
            counts[grade]+=1
            if grade=='conflict':
                add("warning","opposite","存在相反证据，结论应保留分歧。")
            if grade=='missing' and re.search(r'待核|暂无|暂缺|缺少|尚无|未找到|无法|不足|未能|尚未|暂未|缺乏|暂时没有',raw_claim):
                add("warning","pending","证据不足，已标为待核实。")
            elif grade=='missing':
                add("warning","unsupported","未找到可核对的依据，建议补充原文或标为待核实。")
            if grade in ('context','indirect','missing','conflict') and re.search(r'证明|必然|确定是|直接导致|主要原因是|实锤',raw_claim):
                add("warning","causation","现有材料不能单独证明因果关系。")
            for ref in refs:
                counts['references']+=1
                if ref['citation']=='located':counts['located']+=1
                t=ref["timing"]
                if t['label']!='访问期内':
                    add('warning','timing',f"{ref['source']} {t['day']} 属于{t['label']}，请核对实际影响时段。")
                if t['basis']!='发布' and t['published']!=t['day'] and t['publication_label']!='访问期内':
                    add('warning','publication_date',f"{ref['source']} 的发布日{t['published']}属于{t['publication_label']}，请与{t['basis']}日区分。")
                if ref["citation"]!="located":
                    add("warning","citation",f"{ref['source']} 缺少已定位的原文，请打开来源核实。")
            if line.get('period_review') or line.get('_needs_review'):
                add('warning','edited','改写内容或引用需要再次核对。')
    if summary:
        for piece in re.split(r'[。；\n]',str(summary)):
            brands={r.get('brand') for r in source_rows if r.get("question_id")=='NPS' and r.get('brand') and r['brand'].lower() in piece.lower()}
            if len(brands)==1 and NPS.search(piece):
                brand=next(iter(brands))
                records=indexed.get((brand,'NPS','Total'),[])
                if len(records)==1:
                    long=bool(re.search('长线|双期|长期',piece))
                    if '本期' in piece and long:continue
                    def add_summary(level,code,msg):
                        issues.append(dict(level=level,code=code,message=msg,platform=brand,key='summary',title='跨平台小结'))
                    nps_issues(piece,insight_sources.trace(records[0],run,long)['delta'],add_summary)
    unique=list({(x['key'],x['code'],x['message']):x for x in issues}.values())
    errors=sum(x['level']=='error' for x in unique)
    return dict(lines=checks,issues=unique,counts=dict(counts),errors=errors,warnings=len(unique)-errors,
                fingerprint=insight_memory.digest(run.get('run_id'),(run.get('last_report') or {}).get('generated_at'),
                                                 run.get('basis_changed_at'),briefs,summary,start,end))


def require_passed(qc):
    error=next((x for x in qc['issues'] if x['level']=='error'),None)
    if error:raise ValueError(f"{error.get('platform','')} · {error.get('title','')} {error['message']}")


def plain(s):
    return re.sub(r'[\s\x00-\x1F\u200b\uFEFF]+','',str(s or '')).lstrip('•●·')


def verify_files(word,excel,countries):
    """Read the finished OOXML files back and compare the main tables line by line and link by link."""
    import openpyxl
    import anomaly_report as ar
    def word_text(el):
        return ''.join(n.text or '' for n in el.iter() if n.tag.endswith('}t'))
    with ZipFile(word) as z:
        doc=ET.fromstring(z.read("word/document.xml"))
        rels={n.get("Id"):n.get("Target") for n in ET.fromstring(z.read("word/_rels/document.xml.rels"))}
    all_text=plain(word_text(doc))
    tables=[]
    for table in doc.findall('.//{*}tbl'):
        rows=[r.findall('./{*}tc') for r in table.findall('./{*}tr')]
        if rows and [plain(word_text(n)) for n in rows[0]]==['平台','归因']:
            tables.append(rows[1:])
    if len(tables)!=len(countries):raise ValueError('Word 归因表数量与确认稿不一致。')
    wb=openpyxl.load_workbook(excel,read_only=True,data_only=False)
    result=dict(lines=0,platforms=0,links=0,markets=len(countries))
    try:
        for idx,country in enumerate(countries):
            sheet_name=country.get("sheet") or "平台归因"
            if sheet_name not in wb.sheetnames:raise ValueError(f"Excel 缺少 {sheet_name}。")
            sheet=wb[sheet_name]
            rows=list(sheet.iter_rows(min_row=2,max_col=3,values_only=True))
            summary=plain(country.get('summary'))
            if summary:
                if not rows or plain(rows[0][1])!=summary or summary not in all_text:
                    raise ValueError(f"{sheet_name} 的平台小结与确认稿不一致。")
                rows=rows[1:]
            if rows and rows[0][0]=='与头部竞品差距':rows=rows[1:]
            briefs=country.get('briefs') or []
            if len(tables[idx])!=len(briefs):raise ValueError('Word 平台数量与确认稿不一致。')
            n=0
            for pi,brief in enumerate(briefs):
                brand=brief.get('platform','')
                cells=tables[idx][pi]
                if len(cells)!=2 or plain(word_text(cells[0]))!=plain(brand):
                    raise ValueError(f'Word 第 {pi+1} 个平台名称不一致。')
                paras=cells[1].findall('./{*}p')
                lines=ar._brief_rich_lines(brief)
                if len(paras)!=len(lines):raise ValueError(f'{brand} 的 Word 行数与确认稿不一致。')
                result['platforms']+=1
                for li,(p,l) in enumerate(zip(paras,lines)):
                    where=f'{brand} 第 {li+1} 行'
                    expected=plain(line_text(l))
                    if plain(word_text(p))!=expected:raise ValueError(where+'的 Word 正文与确认稿不一致。')
                    if n>=len(rows) or plain(rows[n][1])!=expected or (li==0 and plain(rows[n][0])!=plain(brand)):
                        raise ValueError(where+'的 Excel 正文与确认稿不一致。')
                    links=urls(l)
                    actual=[]
                    for h in p.findall('.//{*}hyperlink'):
                        rid=next((v for k,v in h.attrib.items() if k.endswith('}id')),None)
                        actual.append(rels.get(rid))
                    if list(dict.fromkeys(actual))!=links:raise ValueError(where+'的 Word 链接与确认稿不一致。')
                    excel_urls=[s.partition("：")[2] for s in str(rows[n][2] or '').splitlines()]
                    if excel_urls!=links:raise ValueError(where+'的 Excel 链接与确认稿不一致。')
                    n+=1
                    result['links']+=len(links)
                    result['lines']+=1
            if n!=len(rows):raise ValueError(f'{sheet_name} 行数与确认稿不一致。')
    finally:wb.close()
    return result


def write_verified(word,excel,countries,write):
    """Stage both documents before exposing a URL, preserving previously verified versions."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory(prefix=".qc-",dir=word.parent,ignore_cleanup_errors=True) as temp:
        w=Path(temp)/word.name
        x=Path(temp)/excel.name
        write(w,x)
        verified=verify_files(w,x,countries)
        verified["sha256"]={"word":insight_sources.file_hash(w),"excel":insight_sources.file_hash(x)}
        with _PAIR_LOCK:
            w.replace(word)
            x.replace(excel)
    return verified


def compact_verified(word_bytes):
    """Derive a client-facing table from the verified DOCX. Keep only used relationships."""
    from io import BytesIO
    from zipfile import ZIP_DEFLATED
    def plain_text(node):
        return ''.join(t.text or '' for t in node.findall('.//{*}t'))
    out=BytesIO()
    with ZipFile(BytesIO(word_bytes)) as z:
        document=ET.fromstring(z.read('word/document.xml'))
        body=document.find('{*}body')
        if body is None:
            raise ValueError("找不到归因表。")
        children=list(body)
        matches=[i for i,c in enumerate(children) if c.tag.endswith('}tbl') and
                 [plain(plain_text(tc)) for tc in c.findall('./{*}tr[1]/{*}tc')]==['平台','归因']]
        if len(matches)!=1:
            raise ValueError("请选择一份单市场归因稿。")
        index=matches[0]
        table=children[index]
        fields=[]
        for i in range(max(0,index-4),index-1):
            label=plain_text(children[i])
            if children[i].tag.endswith('}p') and re.fullmatch(r'✅[a-zA-Z0-9_ -]*summary',label.strip(),re.I):
                fields.extend(children[i:i+2])
                break
        fields.append(table)
        if children[-1].tag.endswith('}sectPr'):
            fields.append(children[-1])
        body[:]=fields
        ids={v for h in body.findall('.//{*}hyperlink') for k,v in h.attrib.items() if k.endswith('}id')}
        relpath='word/_rels/document.xml.rels'
        rels=ET.fromstring(z.read(relpath))
        used=set()
        for rel in list(rels):
            if not str(rel.get("Type")).endswith('/hyperlink'):
                # 精简版没有二级指标大表，大表里的小图也不带，关系一并去掉
                if rel.get("TargetMode")=="External" or str(rel.get("Type")).endswith('/image'):
                    rels.remove(rel)
                continue
            if rel.get('Id') not in ids:
                rels.remove(rel)
            elif not urlsplit_safe(rel.get("Target") or ""):
                raise ValueError('引用链接格式不正确。')
            else:
                used.add(rel.get("Id"))
        if used!=ids:
            raise ValueError("无法核对 Word 中的全部引用。")
        for node in rels.iter():
            node.tag=node.tag.split('}')[-1]
        rels.set('xmlns','http://schemas.openxmlformats.org/package/2006/relationships')
        first=table.find('{*}tr')
        if first is not None:
            props=first.find('{*}trPr')
            if props is None:
                props=ET.Element('{'+WORD_NS+'}trPr')
                first.insert(0,props)
            if props.find('{*}tblHeader') is None:
                ET.SubElement(props,'{'+WORD_NS+'}tblHeader')
        # In a platform row spanning pages, keep a claim with its citation.
        # Do not keep an entire multi-page table row together.
        w='{'+WORD_NS+'}'
        for props in table.findall('.//{*}pPr'):
            if props.find(w+'numPr') is None:
                continue
            if props.find(w+'keepLines') is None:
                props.insert(0,ET.Element(w+'keepLines'))
            if props.find(w+'snapToGrid') is None:
                props.insert(list(props).index(props.find(w+'numPr'))+1,
                             ET.Element(w+'snapToGrid',{w+'val':'0'}))
            space=props.find(w+'spacing')
            if space is not None:
                space.set(w+'before','0')
                space.set(w+'after','72')
                space.set(w+'lineRule','auto')
                space.set(w+'line','248')
        with ZipFile(out,'w',compression=ZIP_DEFLATED) as target:
            for item in ('[Content_Types].xml','_rels/.rels','word/numbering.xml','word/styles.xml'):
                target.writestr(item,z.read(item))
            target.writestr(relpath,ET.tostring(rels,encoding='utf-8',xml_declaration=True))
            target.writestr('word/document.xml',ET.tostring(document,encoding='utf-8',xml_declaration=True))
    out.seek(0)
    return out
