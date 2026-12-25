(() => {
  const {tr,element,notify,matches,fuzzyFilter}=window.GXUI;
  const launch=document.getElementById('gx-launch');
  if (!launch) return;
  const dialog=element('dialog','','gx-command');
  const search=element('input');
  search.type='search';
  search.autocomplete='off';
  search.setAttribute('role','combobox');
  search.setAttribute('aria-controls','gx-results');
  search.setAttribute('aria-expanded','true');
  const results=element('div');
  results.id='gx-results';
  results.setAttribute('role','listbox');
  const footer=element('footer');
  const cancel=element('button','Esc');
  cancel.type='button';
  cancel.onclick=()=>dialog.close();
  const header=element('header');
  header.append(search,cancel);
  dialog.append(header,results,footer);
  document.body.append(dialog);
  let base=[],reports=[],shown=[],index=0,source,request;
  const label=()=>{
    launch.querySelector('span').textContent=tr('快捷搜索','Quick search');
    search.placeholder=tr('搜索功能、任务或历史报告','Find pages, tasks or reports');
    search.setAttribute('aria-label',search.placeholder);
    dialog.setAttribute('aria-label',search.placeholder);
    footer.textContent=tr('↑ ↓ 选择　 Enter 打开　 Esc 关闭','↑ ↓ Select　 Enter Open　 Esc Close');
  };
  label();
  window.addEventListener('workspace-language-changed',label);
  function entries() {
    const list=[];
    for (const button of document.querySelectorAll('.app-sidebar .js-user-nav[data-target]')) {
      const id=button.dataset.target;
      if (button.disabled || button.closest('[data-unfinished-feature]') || !canAccessUserModule(id) || !document.getElementById(id)) continue;
      const title=button.textContent.trim();
      const extra=id==='user-create-range-section'?'新建抓取任务 create task':(button.title||'');
      list.push({title,extra,type:tr('功能','Page'),run:()=>button.click()});
    }
    for (const row of document.querySelectorAll('[data-task-table-row]')) {
      const view=row.querySelector('.task-actions .task-action-btn:not([data-delete-task-row],[data-download-task-row],[data-copy-task-row])');
      const title=row.dataset.taskTitle || row.querySelector('.task-name-line')?.textContent.trim();
      if (!title || !view || view.disabled || row.inert || row.dataset.taskDeleting) continue;
      list.push({title,extra:row.dataset.taskSearch || '',type:tr('任务','Task'),run:()=>{
        if (!view.isConnected || row.inert) return notify(tr('任务已更新，请重新搜索','Tasks changed. Search again.'));
        view.click();
      }});
    }
    return list;
  }
  async function openReport(item) {
    const panel=document.getElementById('user-anomaly-section');
    if (!panel || !canAccessUserModule(panel.id)) return;
    showUserModule(panel.id);
    await loadNpsModule(panel);
    await window.gxNpsReady;
    if (panel.hidden) return;
    if (!window.gxOpenReport) throw new Error('NPS unavailable');
    await window.gxOpenReport(item.run_id,item.generated_at || '');
  }
  function activate(i) {
    if (!shown[i]) return;
    const action=shown[i].run;
    dialog.close();
    Promise.resolve().then(action).catch(()=>notify(tr('内容已更新，请重新搜索','Content changed. Search again.')));
  }
  function select(i) {
    if (!shown.length) return;
    results.children[index]?.setAttribute('aria-selected','false');
    index=(i+shown.length)%shown.length;
    const row=results.children[index];
    row.setAttribute('aria-selected','true');
    search.setAttribute('aria-activedescendant',row.id);
    row.scrollIntoView({block:'nearest'});
  }
  function draw() {
    const q=search.value.trim().toLowerCase();
    const all=[...base,...reports];
    const before=shown[index];
    if(q) {
      shown=fuzzyFilter
        ? fuzzyFilter(all,q,[{name:'title',weight:2},{name:'extra',weight:1}])
        : (() => {
            const rank=r=>r.title.toLowerCase().includes(q)?0:matches(r.title,q)?1:2;
            const buckets=[[],[],[]];
            for(const row of all) {
              if(matches(row.title+' '+row.extra,q)) buckets[rank(row)].push(row);
            }
            return buckets.flat();
          })();
    } else {
      shown=[...base.slice(0,10),...reports.slice(0,4),...base.slice(10),...reports.slice(4)];
    }
    results.replaceChildren();
    search.removeAttribute('aria-activedescendant');
    if (!shown.length) results.append(element('p',tr('没有匹配结果','No matches')));
    index=0;
    function append() {
      const start=results.children.length;
      for (let i=start;i<Math.min(start+40,shown.length);i++) {
        const row=element('div','','gx-result');
        row.id='gx-result-'+i;
        row.setAttribute('role','option');
        row.append(element('span',shown[i].title),element('small',shown[i].type));
        row.onclick=()=>activate(i);
        results.append(row);
      }
    }
    append();
    results.onscroll=()=>{
      if (results.scrollHeight-results.scrollTop-results.clientHeight<100) append();
    };
    const old=shown.indexOf(before);
    if(old<0) results.scrollTop=0;
    select(old>=0 && old<results.children.length ? old : 0);
  }
  search.oninput=()=>{shown=[];draw();};
  search.onkeydown=e=>{
    if (e.isComposing || !shown.length) return;
    if (e.key==='Enter') {e.preventDefault();activate(index);}
    if (e.key==='ArrowUp' || e.key==='ArrowDown') {
      e.preventDefault();
      const next=index+(e.key==='ArrowDown'?1:-1);
      select(Math.max(0,Math.min(next,results.children.length-1)));
    }
  };
  function open() {
    if (dialog.open) {dialog.close();return;}
    if (document.querySelector('dialog[open],.modal-overlay:not(.hidden):not([hidden])')) return;
    source=document.activeElement;
    label();
    base=entries(); reports=[]; shown=[]; search.value='';
    dialog.showModal();
    search.focus();
    draw();
    const panel=document.getElementById('user-anomaly-section');
    if (!panel || !canAccessUserModule(panel.id)) return;
    const controller=new AbortController();
    request=controller;
    fetch('/api/anomaly/history',{signal:controller.signal,headers:{Accept:'application/json'}})
      .then(r=>r.ok?r.json():null).then(data=>{
        if(request!==controller || !dialog.open || !Array.isArray(data?.items)) return;
        reports=data.items.filter(item=>item.run_id && !item.demo).map(item=>({
          title:[item.country_label,item.source_filename || item.period || item.run_id,item.generated_at].filter(Boolean).join(' · '),
          extra:[item.country_code,item.period,...(item.platforms||[])].join(' '),
          type:tr('报告','Report'),run:()=>openReport(item)
        }));
        draw();
      }).catch(()=>{if (!controller.signal.aborted) footer.textContent=tr('历史报告暂时不可用','Report history unavailable');});
  }
  dialog.addEventListener('close',()=>{
    request?.abort(); request=null;
    results.replaceChildren();base=[];reports=[];shown=[];
    if(source?.isConnected && source.getClientRects().length && document.activeElement===document.body) source.focus({preventScroll:true});
  });
  dialog.onclick=e=>{if(e.target===dialog)dialog.close();};
  launch.onclick=open;
  document.addEventListener('keydown',e=>{
    if (e.isComposing || e.repeat || e.altKey || e.shiftKey || !(e.ctrlKey||e.metaKey) || e.key.toLowerCase()!=='k') return;
    e.preventDefault();open();
  });
})();
