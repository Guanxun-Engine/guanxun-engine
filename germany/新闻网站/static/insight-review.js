/* Quality checks belong to the current account, survey and draft revision. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const safeLink = raw => {
    try {
      const url = new URL(raw);
      return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url.href : '';
    } catch (_) { return ''; }
  };
  window.bindInsightReview = ({api, text:t, esc, current, previewForm, goToLine, editedBriefsFor, summaryText}) => {
    let seq=0, timer, data=null, last='', previous='', prices=[], followSeq=0, previewSeq=0, previewTimer;
    let previewKey='', previewTime=0, followItems=[], viewing='', pending=false, usageKey='';
    let followKey='', followTimer;
    const band=$('ir-review'), status=$('ir-status'), panel=$('ir-issues'), usage=$('ir-usage');
    const anchor=$('ir-follow'), info=$('ir-preview'), details=$('anomaly-tech');
    const typed = (tag, txt, cls='') => '<'+tag+(cls?' class="'+cls+'"':'')+'>'+esc(String(txt))+'</'+tag+'>';
    const button = (label, act, attrs='') => '<button type="button" class="ir-link" data-ir="'+act+'" '+attrs+'>'+esc(label)+'</button>';
    const attr = v => esc(String(v ?? '')).replace(/"/g,'&quot;').replace(/'/g,'&#39;');
    const signed = n => n==null?'—':(n>0?'+':'')+n+' pt';
    const link = (raw,label) => safeLink(raw) ? '<a href="'+attr(safeLink(raw))+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>' : esc(label);
    const post = (path,body) => api('/api/anomaly/'+path, body instanceof FormData
      ? {method:'POST',body} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const keyFor = ({run,report}) => run?.run_id ? JSON.stringify([run.run_id,report?.generated_at || '',run.field_start,run.field_end,run.writing_count]) : '';
    const stamp = ({run,report}) => ({run_id:run.run_id,report_generated_at:report?.generated_at || ''});
    function snapshot() {
      const {run, report, edits}=current();
      if (!run || !report) return null;
      return {...stamp({run,report}),platform_briefs:editedBriefsFor(report,edits),
        platform_summary:summaryText(report,edits)};
    }
    const revision = body => body ? JSON.stringify([body.run_id,body.report_generated_at,body.platform_summary,body.platform_briefs]) : '';
    function ensureLatest(body) {
      if (revision(body)!==revision(snapshot())) throw Error(t('刚才的内容有变化，请重新核对。','The draft changed. Check it again.'));
    }
    function preview(force=false) {
      clearTimeout(previewTimer);
      const token=++previewSeq;
      if (!current().run || !$('nps-sources').open) {info.hidden=true;previewKey='';return;}
      previewTimer=setTimeout(async()=>{
        const config=previewForm();
        function say(value) { info.textContent=value; info.hidden=!value; }
        if (!config?.form) {
          say(config?.crawl?t('采集完成后按实际新增篇数匹配','New items will be counted after collection'):'');
          previewKey='';
          return;
        }
        const key=JSON.stringify([...config.form.entries()]);
        if (!force && previewKey===key && Date.now()-previewTime<90000) return;
        say(t('正在核对可复用的新闻…','Checking for reusable items…'));
        try {
          const {preview:p}=await post('reuse-preview',config.form);
          if (token!==previewSeq) return;
          previewKey=key; previewTime=Date.now();
          say(p.local ? t('本地匹配 '+p.total+' 篇','Local matching · '+p.total) :
            t('现有 '+p.total+' 篇 · 可复用 '+p.reused+' 篇 · 待匹配 '+p.new+' 篇',
              p.total+' candidates · '+p.reused+' reusable · '+p.new+' new'));
        } catch (error) {
          if (token===previewSeq) {previewKey='';say(error.message);}
        }
      },620);
    }
    const toggle = (button,box,open=box.hidden) => {
      button.setAttribute('aria-expanded',String(open));
      box.hidden=!open;
    };
    const jump = (key,label) => key ? button(label,'line','data-id="'+attr(key)+'"') : esc(label);
    function drawIssues(qc) {
      // Successful checks stay quiet. Errors and uncertain evidence remain actionable.
      band.hidden=!(qc.errors || qc.warnings || (!qc.counts.nps && !qc.counts.metrics));
      status.disabled=false;
      status.dataset.kind=qc.errors?'error':qc.warnings?'warning':'ok';
      const n=qc.counts;
      status.textContent=qc.errors ? t(qc.errors+' 处需改正',qc.errors+' errors')
        : qc.warnings ? t(qc.warnings+' 项待复核',qc.warnings+' to review')
        : t('导出核对通过','Checks passed');
      if (!n.nps && !n.metrics) status.textContent=qc.errors?status.textContent:t('数字待人工核对','Manual check needed');
      $('ir-counts').textContent='';
      const rows=qc.issues.slice().sort((a,b)=>Number(b.level==='error')-Number(a.level==='error'));
      const issues=rows.map(row=>'<li data-level="'+row.level+'">'+typed('strong',row.level==='error'?t('改正','Fix'):t('复核','Review'))+
        '<div>'+jump(row.key,[row.platform,row.title,row.long?t('长线','Long term'):''].filter(Boolean).join(' · '))+
        '　'+esc(row.message)+'</div></li>').join('');
      panel.innerHTML=issues?'<ul class="ir-list">'+issues+'</ul>':
        typed('p',t('未发现数字、方向或引用日期冲突。','No conflicting figures, signs or citation dates detected.'));
      if (qc.errors || band.hidden) toggle(status,panel,!!qc.errors);
      const broken=new Set(rows.filter(i=>i.level==='error').map(i=>i.key));
      for(const el of document.querySelectorAll('#anomaly-report-result [data-line], #anomaly-summary-result [data-line]')){
        el.classList.toggle('ir-fix',broken.has(el.dataset.line));
      }
      drawer();
    }
    function clearErrors(msg) {
      band.hidden=false;status.disabled=false;
      status.textContent=t('核对未完成 · 重试','Check failed · Retry');
      status.dataset.kind='error';
      $('ir-counts').textContent=msg;
      panel.replaceChildren();data=null;last='';
    }
    function onIssues(qc) {
      data=qc;
      drawIssues(qc);
      toggle(status,panel,true);
      band.scrollIntoView({block:'nearest'});
    }
    async function evaluate(body,always=false) {
      if (!body || !body.platform_briefs.length) {
        const msg=t('请至少保留一个平台的归因。','Keep at least one platform.');
        clearErrors(msg);
        throw Error(msg);
      }
      const signature=revision(body);
      if (!always && last===signature && data) {drawer();return data;}
      const id=++seq;
      if (previous!==signature) {
        $('ir-verified').hidden=true;
        previous=signature;
      }
      try {
        const reply=await post('qc',body);
        if (id!==seq) throw Error(t('内容已更新，请重试。','The draft changed. Retry.'));
        ensureLatest(body);
        data=reply.qc;last=signature;
        drawIssues(data);
        return data;
      } catch(e) {
        if (id===seq) clearErrors(e.message);
        throw e;
      }
    }
    function schedule() {
      clearTimeout(timer);
      const body=snapshot();
      if (body) scheduleFollow(body);
      if (!body) {band.hidden=true;return;}
      const key=revision(body);
      if (last===key && data && !pending) {
        queueMicrotask(()=>{ if(last===key && data) drawIssues(data); });
        return;
      }
      band.hidden=true;
      status.disabled=true;
      status.textContent=t('正在核对…','Checking…');
      status.dataset.kind='busy';
      $('ir-counts').textContent='';
      $('ir-verified').hidden=true;
      panel.replaceChildren();
      timer=setTimeout(()=>evaluate(body).catch(()=>{}),360);
    }
    async function verify() {
      clearTimeout(timer);
      const body=snapshot();
      pending=true;
      try {
        const qc=await evaluate(body,true);
        if (qc.errors) {
          onIssues(qc);
          throw Error(t('请先改正标红的行。','Fix the highlighted lines first.'));
        }
        return {body,fingerprint:qc.fingerprint};
      } finally {pending=false;}
    }
    async function verifyHistorical(run,report,edits) {
      const response=await post('qc',{...stamp({run,report}),platform_briefs:editedBriefsFor(report,edits),
        platform_summary:summaryText(report,edits)});
      const problem=response.qc.issues.find(x=>x.level==='error');
      if (problem) throw Error(problem.platform+' · '+(problem.title || '')+' '+problem.message);
    }
    function receipt(checked) {
      if (!checked?.lines) return;
      const out=$('ir-verified');
      out.hidden=false;
      out.textContent=t('已回读 Word 和 Excel，'+checked.platforms+' 个平台、'+checked.lines+' 行、'+checked.links+' 个链接与确认稿一致。',
        'Word and Excel verified · '+checked.platforms+' platforms · '+checked.lines+' rows · '+checked.links+' links');
    }
    function point(p) {
      const v=p.value==null?'—':String(p.value);
      const label=p.period+'　'+v;
      return p.cell ? button(label+' · '+p.cell,'cell','data-book="'+attr(p.book)+'" data-sheet="'+attr(p.sheet)+
        '" data-cell="'+attr(p.cell)+'" title="'+attr(p.source+' / '+p.sheet+'!'+p.cell)+'"') : esc(label);
    }
    function drawer() {
      const body=$('anomaly-drawer-body'), key=current().selectedKey;
      if (!body || !key) return;
      const line=data?.lines?.find(row=>row.key===key);
      const old=$('ir-trace');
      if (!line || (!line.trace.length && !line.references.length)) {old?.remove();return;}
      let node=old;
      if (!node) {
        node=document.createElement('div');
        node.id='ir-trace';node.className='sec';
        const table=body.querySelector('.sec table');
        if (table) table.closest('.sec').after(node); else body.prepend(node);
      }
      const pair=(p,delta)=>'<div>'+point(p[0])+' → '+point(p[1])+
        (delta==null?'':'　<strong>'+signed(delta)+'</strong>')+'</div>';
      const traces=line.trace.map(o=>'<div class="ir-pair">'+typed('strong',o.label||o.qid)+
        pair(o.pair,o.delta)+(o.recent?pair(o.recent,o.recent.some(p=>p.value==null)?null:
          Number((o.recent[1].value-o.recent[0].value).toFixed(2))):'')+'</div>');
      const refs=line.references.map(r=>'<li>'+link(r.url,r.source)+'　'+esc(r.timing.day)+' '+esc(r.timing.basis)+
        '　'+typed('span',r.timing.label,r.timing.label==='访问期内'?'':'ir-muted')+' · '+esc(r.label)+
        (r.timing.day!==r.timing.published?typed('div',(r.timing.published || '')+' 发布 · '+r.timing.publication_label,'ir-caption'):'')+'</li>');
      node.innerHTML=(traces.length?typed('div',t('指标出处','Metric sources'),'sec-t')+traces.join(''):'')+
        (refs.length?'<div class="sec-t">'+t('引用与访问期','Citation timing')+'</div><ul class="ir-period">'+refs.join('')+'</ul>':'');
    }
    async function showCell(button) {
      const {book,sheet,cell}=button.dataset,token=keyFor(current());
      const {grid:g}=await post('source-cell',{...stamp(current()),book,sheet,cell});
      if (token!==keyFor(current())) return;
      const record=g.cells[g.cell];
      const modal=document.createElement('dialog');
      modal.className='ir-dialog';modal.setAttribute('aria-labelledby','ir-location');
      modal.innerHTML='<form method="dialog"><h3 id="ir-location">'+esc(g.sheet)+'!'+esc(g.cell)+
        '</h3><button class="ir-close" type="submit" aria-label="'+t('关闭','Close')+'">×</button></form>'+
        typed('div',g.source,'ir-caption')+typed('p',[record.brand,record.label,record.period,record.value].join(' · '))+
        '<div class="ir-scroll"><table><thead><tr><th></th>'+g.columns.map(c=>typed('th',c)).join('')+
        '</tr></thead><tbody>'+g.rows.map(r=>'<tr>'+typed('th',r)+g.columns.map(c=>{
          const id=c+r,item=g.cells[id];
          return '<td '+(id===g.cell?'class="ir-selected" aria-current="true"':'')+
            ' title="'+attr(item?.label || '')+'">'+esc(String(item?.number ?? item?.value ?? ''))+'</td>';
        }).join('')+'</tr>').join('')+'</tbody></table></div>'+
        typed('p',t('导入快照，仅显示已识别的指标单元格。','Imported snapshot. Only recognised cells are shown.'),'ir-caption')+
        g.warnings.map(v=>typed('p',v,'ir-muted')).join('');
      modal.addEventListener('close',()=>{modal.remove();button.focus();},{once:true});
      modal.addEventListener('keydown',e=>e.stopPropagation());
      document.body.append(modal);
      modal.showModal();
    }

    function drawUsage() {
      const stats=current().report?.stats || {};
      const tracked=stats.reuse || {};
      const preview=stats.reuse_preview;
      const totals=Object.values(tracked.usage||{}).reduce((n,u)=>n+Number(u.total_tokens||0),0);
      const info=[tracked.seconds!=null?tracked.seconds+t(' 秒',' s'):'',
        preview?t('新闻复用 ','News reused ')+preview.reused+' / '+preview.total:'',
        totals?totals.toLocaleString()+' Token':''].filter(Boolean);
      const rows=prices.map((p,i)=>'<li><span>'+esc(p.model)+' · '+Number(p.requests||0)+t(' 次 · ',' calls · ')+
        (p.total_tokens?Number(p.total_tokens).toLocaleString()+' Token':t('未返回用量','Usage not reported'))+
        (p.estimate==null?'':t(' · 估算 ',' · Est. ')+esc(p.rate.currency)+' '+esc(p.estimate))+'</span>　'+
        button(t('估算费用','Estimate cost'),'price','data-index="'+i+'"')+'</li>').join('');
      usage.innerHTML=(info.length?typed('p',info.join(' · '),'ir-caption'):'')+(rows?'<ul>'+rows+'</ul>':'');
    }
    async function loadUsage() {
      const key=keyFor(current());
      if (!details.open || !current().report || usageKey===key) return;
      usageKey=key;
      const counts=current().report.stats?.reuse?.usage||{};
      prices=Object.entries(counts).map(([model,row])=>({...row,model}));
      drawUsage();
      if (!prices.length) return;
      try {
        const response=await post('price',stamp(current()));
        if (key!==keyFor(current())) return;
        prices=response.prices;
        drawUsage();
      } catch {
        if (key===keyFor(current())) {
          usageKey='';
          usage.insertAdjacentHTML('beforeend',typed('p',t('暂时无法读取单价。','Unit prices unavailable.'),'ir-muted'));
        }
      }
    }
    details.addEventListener('toggle', loadUsage);
    $('nps-sources').addEventListener('toggle',()=>preview(true));
    function priceForm(el) {
      const record=prices[Number(el.dataset.index)];
      if (!record) return;
      const li=el.closest('li');
      if (li.querySelector('form')) {li.querySelector('form').remove();return;}
      const form=document.createElement('form');
      form.className='ir-tools';
      form.innerHTML=typed('span',t('每百万 Token','Per million tokens'))+
        '<select name="currency" aria-label="'+t('币种','Currency')+'">'+['CNY','USD','JPY','EUR'].map(c=>'<option'+
          (record.rate?.currency===c?' selected':'')+'>'+c+'</option>').join('')+'</select>'+
        ['input','output'].map((k,i)=>'<label>'+[t('输入','In'),t('输出','Out')][i]+
          '<input required name="'+k+'" type="number" step="any" min="0" value="'+attr(record.rate?.[k])+'"></label>').join('')+
          '<button type="submit" class="ir-link">'+t('保存单价','Save')+'</button>';
      li.append(form);
      form.addEventListener('submit',async event=>{
        event.preventDefault();
        const token=keyFor(current());
        try {
          const response=await post('price',{...stamp(current()),model:record.model,...Object.fromEntries(new FormData(form))});
          if (token===keyFor(current())) {
            prices=response.prices;
            drawUsage();
          }
        }catch(err){message(err);}
      });
    }
    function followRow(item,i) {
      const id='ir-follow-'+i;
      const label=item.brand+' · '+item.title+(item.long?t(' · 长线',' · Long term'):'');
      return '<article class="ir-follow-row"><div><div class="ir-follow-label">'+
        (item.key && !$('anomaly-draft-panel').hidden?jump(item.key,label):typed('strong',label))+
        typed('span',item.hint,'ir-caption')+'</div>'+
        '<p>'+link(item.url,item.period+' · '+item.origin)+'　'+esc(item.claim)+'</p>'+
        (item.current?typed('p',t('本期　','This wave  ')+item.current):'')+'</div>'+
        '<form data-follow="'+i+'" aria-label="'+attr(label)+'"><select name="state" required aria-label="'+t('跟进状态','Status')+
        '"><option value="">'+t('选择状态','Set status')+'</option>'+
        ['持续','已结束','新出现','待核实'].map((s,k)=>'<option value="'+s+'"'+(s===item.state?' selected':'')+'>'+
          t(s,['Ongoing','Ended','New','Unverified'][k])+'</option>').join('')+'</select>'+
        '<input id="'+id+'" name="note" value="'+attr(item.note)+'" aria-label="'+t('跟进备注','Note')+
        '" placeholder="'+t('备注','Note')+'" maxlength="250"><button type="submit" class="ir-link">'+t('保存','Save')+'</button></form></article>';
    }
    // Compare only the visible metrics, claims and sources. Do not include article
    // bodies or review cards, and do not make selection changes trigger a read.
    function followBody(body) {
      if (!body) return stamp(current());
      const briefs=body.platform_briefs.map(b=>({platform:b.platform,rich:(b.rich||[])
        .filter(l=>l.kind==='title'||l.kind==='group')
        .map(l=>({kind:l.kind,group_id:l.group_id,_line_key:l._line_key,
          segment:l.segment,horizon:l.horizon,dimension:l.dimension,claim:l.claim,
          items:(l.items||[]).map(i=>({label:i.label,question_id:i.question_id,gap:i.gap,curr_gap:i.curr_gap})),
          segments:(l.segments||[]).map(s=>({text:s.text,url:s.url}))}))}));
      return {run_id:body.run_id,report_generated_at:body.report_generated_at,platform_briefs:briefs};
    }
    function scheduleFollow(body) {
      const request=followBody(body);
      const key=JSON.stringify(request);
      if (key===followKey) return;
      followKey=key;
      clearTimeout(followTimer);
      ++followSeq;
      followTimer=setTimeout(()=>follow(request),420);
    }
    async function follow(request) {
      clearTimeout(followTimer);
      const id=++followSeq;
      const token=keyFor(current());
      if (!token) {anchor.hidden=true;return;}
      request=request || followBody(snapshot());
      followKey=JSON.stringify(request);
      try {
        const answer=await post('follow-up',request);
        if (id!==followSeq || token!==keyFor(current())) return;
        const pendingNotes=new Map();
        for (const form of anchor.querySelectorAll('form[data-follow]')) {
          const item=followItems[Number(form.dataset.follow)];
          if (!item) continue;
          const fields=Object.fromEntries(new FormData(form));
          if (item.note!==fields.note || item.state!==fields.state) pendingNotes.set(item.ref,fields);
        }
        const facts=answer.items.filter(x=>!x.lead),leads=answer.items.filter(x=>x.lead);
        followItems=[...facts,...leads];
        anchor.hidden=!followItems.length;
        const leadsOpen=anchor.querySelector('details')?.open;
        anchor.querySelector('summary').textContent=[facts.length?t('上期结论与本期跟进 ','Previous conclusions ')+facts.length:'',
          leads.length?t('往期新闻线索 ','Earlier leads ')+leads.length:''].filter(Boolean).join(' · ');
        // 2026-12-16 第三轮：只有往期新闻线索、没有上期结论时直接列出来，不用再点一次「更多 · 往期新闻线索」
        anchor.querySelector('.ir-body').innerHTML=facts.map(followRow).join('')+
          (!leads.length?'':!facts.length?leads.map((x,i)=>followRow(x,i)).join(''):
            '<details'+(leadsOpen?' open':'')+'><summary>'+t('更多 · 往期新闻线索','More · earlier news')+
            '</summary>'+leads.map((x,i)=>followRow(x,i+facts.length)).join('')+'</details>');
        for (const form of anchor.querySelectorAll('form[data-follow]')) {
          const dirty=pendingNotes.get(followItems[Number(form.dataset.follow)].ref);
          if (!dirty) continue;
          form.elements.note.value=dirty.note;
          form.elements.state.value=dirty.state;
        }
      } catch(e) {
        if (id===followSeq) {
          anchor.hidden=false;
          anchor.querySelector('summary').textContent=t('上期结论暂时不可用','Previous conclusions unavailable');
          anchor.querySelector('.ir-body').textContent=e.message;
        }
      }
    }
    anchor.addEventListener('submit',async event=>{
      event.preventDefault();
      const form=event.target;
      const item=followItems[Number(form.dataset.follow)];
      if (!item) return;
      const btn=form.querySelector('button');
      btn.disabled=true;
      try {
        const updated=Object.fromEntries(new FormData(form));
        await post('follow-up',{...followBody(snapshot()),ref:item.ref,...updated});
        Object.assign(item,updated);
        btn.textContent=t('已保存','Saved');
        form.addEventListener('input',()=>{btn.textContent=t('保存','Save');},{once:true});
      } catch(e) { btn.textContent=e.message; }
      finally {btn.disabled=false;}
    });
    function message(e) { $('anomaly-action-note').textContent=e.message||String(e); }
    status.addEventListener('click',()=>!data?evaluate(snapshot(),true).catch(message):toggle(status,panel));
    for (const root of [band,anchor,usage,$('anomaly-drawer')]) root.addEventListener('click',async event=>{
      const btn=event.target.closest('[data-ir]');
      if (!btn) return;
      try {
        if (btn.dataset.ir==='cell') await showCell(btn);
        else if (btn.dataset.ir==='line') goToLine(btn.dataset.id);
        else if (btn.dataset.ir==='price') priceForm(btn);
      } catch(e){message(e);}
    });
    function start() {
      $('ir-compact').textContent=t('精简 Word','Brief Word');
      $('ir-compact').title=t('只保留小结和平台归因，可手动导入飞书','Summary and platform table only, for manual import');
      const key=keyFor(current());
      if (viewing!==key) {
        viewing=key;last='';data=null;prices=[];usageKey='';
        ++seq;++followSeq;clearTimeout(followTimer);followKey='';followItems=[];
        anchor.querySelector('.ir-body').replaceChildren();
        $('ir-verified').hidden=true;
        toggle(status,panel,false);
        usage.replaceChildren();panel.replaceChildren();anchor.hidden=true;
        previewKey='';
      }
      if (details.open) loadUsage();
      if (!current().report) follow();
      preview();schedule();
    }
    return {start,schedule,drawer,onIssues,preview,verify,verifyHistorical,ensureLatest,receipt,follow};
  };
})();
