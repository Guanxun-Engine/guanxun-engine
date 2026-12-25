// Interaction helpers for the signed-in workspace. No global changes to fetch or form submission.
window.GXUI = (() => {
  const byId = id => document.getElementById(id);
  const tr = (cn, en) => document.documentElement.lang.startsWith('en') ? en : cn;
  const element = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };

  // Generate initials locally, without sending task names to a transliteration service.
  const pinyin = new Intl.Collator('zh-CN-u-co-pinyin');
  const alphabet = 'abcdefghjklmnopqrstwxyz';
  const boundaries = [...'阿八嚓搭蛾发噶哈击喀垃妈拿哦啪七然撒他挖昔压匝'];
  const letters = new Map();
  function initial(c) {
    if (!letters.has(c)) {
      let i = boundaries.length - 1;
      while (i && pinyin.compare(c, boundaries[i]) < 0) i--;
      letters.set(c, alphabet[i]);
    }
    return letters.get(c);
  }
  const fold = s => String(s || '').normalize('NFKC').toLowerCase().trim();
  const compactText = s => fold(s).replace(/[\s_-]+/g, '');
  function near(a,b) {
    if (Math.abs(a.length-b.length)>1) return false;
    if (a.length>b.length) return near(b,a);
    let i=0;
    while (i<a.length && a[i]===b[i]) i++;
    if (a.length!==b.length) return a.slice(i)===b.slice(i+1);
    return a.slice(i+1)===b.slice(i+1) ||
      (a[i]===b[i+1] && a[i+1]===b[i] && a.slice(i+2)===b.slice(i+2));
  }
  function wordMatches(s, sCompact, word) {
    if (!word || s.includes(word)) return true;
    const wCompact = word.replace(/[\s_-]+/g, '');
    if (wCompact && sCompact.includes(wCompact)) return true;
    if (/^[a-z]{2,}$/.test(word) && s.replace(/[\u3400-\u9fff]/g, initial).includes(word)) return true;
    if (word.length<3 || word.length>40 || /\d/.test(word)) return false;
    const parts = s.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    if (word.length>=4 && parts.some(part => near(part,word))) return true;
    if (typeof window.Fuse === 'function' && parts.length) {
      const fuse = new window.Fuse(parts, { includeScore: true, ignoreLocation: true, threshold: 0.32 });
      if (fuse.search(word).length > 0) return true;
    }
    return false;
  }
  function matches(value, query) {
    const s=fold(value), q=fold(query);
    if (!q || s.includes(q)) return true;
    const sCompact=compactText(s);
    if (sCompact.includes(compactText(q))) return true;
    return q.split(/\s+/).every(word => wordMatches(s, sCompact, word));
  }
  function fuzzyFilter(items, query, keys) {
    const q=fold(query);
    if (!q || !Array.isArray(items) || !items.length) return Array.isArray(items) ? items : [];
    const readKey = (item, key) => {
      const name = typeof key === 'string' ? key : key.name;
      return item && name ? item[name] : '';
    };
    const keyList = Array.isArray(keys) && keys.length ? keys : ['title', 'name', 'label'];
    const combined = items.map(item => fold(keyList.map(k => readKey(item, k)).filter(Boolean).join(' ')));
    const qCompact = compactText(q);
    const direct = new Map();
    items.forEach((_, idx) => {
      const text = combined[idx];
      if (!text) return;
      if (text.includes(q)) direct.set(idx, 0);
      else if (compactText(text).includes(qCompact) || matches(text, q)) direct.set(idx, 1);
    });
    const scores = new Map();
    if (typeof window.Fuse === 'function') {
      const words = q.split(/\s+/).filter(Boolean);
      const fuseEligible = words.every(w => w.length >= 2);
      if (fuseEligible) {
        const fuse = new window.Fuse(items, { keys: keyList, includeScore: true, ignoreLocation: true, threshold: 0.34 });
        const hitSets = words.map(word => {
          const map = new Map();
          if (/\d/.test(word)) {
            const wCompact = compactText(word);
            combined.forEach((text, idx) => {
              if (text.includes(word) || compactText(text).includes(wCompact)) map.set(idx, 0);
            });
            return map;
          }
          fuse.search(word).forEach(res => map.set(res.refIndex, res.score ?? 0.5));
          return map;
        });
        items.forEach((_, idx) => {
          let total = 0;
          for (const map of hitSets) {
            if (!map.has(idx)) return;
            total += map.get(idx);
          }
          scores.set(idx, total / hitSets.length);
        });
      }
    }
    const matched = [];
    items.forEach((item, idx) => {
      if (direct.has(idx) || scores.has(idx)) {
        matched.push({ item, idx, tier: direct.has(idx) ? direct.get(idx) : 2, score: scores.has(idx) ? scores.get(idx) : 1 });
      }
    });
    matched.sort((a, b) => a.tier - b.tier || a.score - b.score || a.idx - b.idx);
    return matched.map(entry => entry.item);
  }
  function sanitizeHtml(dirty) {
    const raw = String(dirty == null ? '' : dirty);
    if (!raw) return '';
    if (window.DOMPurify && typeof window.DOMPurify.sanitize === 'function') {
      return window.DOMPurify.sanitize(raw, {
        ADD_TAGS: ['mark'],
        ADD_ATTR: ['target', 'rel', 'data-chart-id', 'data-scale', 'data-original-width', 'data-i18n', 'data-i18n-attr', 'role', 'tabindex', 'aria-haspopup'],
        ALLOW_DATA_ATTR: true,
      });
    }
    return raw;
  }

  const notices = element('div','','gx-notices');
  notices.setAttribute('aria-live','polite');
  document.body.append(notices);
  function notify(message, action, ms=6000) {
    const bar=element('div','','gx-notice');
    bar.append(element('span',message));
    let timeout;
    const remove=()=>{clearTimeout(timeout);bar.remove();};
    if (action) {
      const btn=element('button',tr('撤销','Undo'));
      btn.type='button';
      btn.onclick=()=>{remove();action();};
      bar.append(btn);
    }
    notices.append(bar);
    timeout=setTimeout(remove,ms);
    return remove;
  }
  const pending=new Set();
  async function confirmLater(button) {
    const row=button.closest('[data-task-table-row],[data-result-library-row]');
    if (!row || !row.isConnected || pending.has(row)) return false;
    const key=()=>JSON.stringify([row.dataset.taskDeleteKind,row.dataset.taskDeleteId,row.dataset.taskId,row.dataset.taskJobId]);
    const original=key(), name=row.dataset.taskTitle || row.querySelector('.task-name-line,td')?.textContent.trim().slice(0,48) || '';
    const wasInert=row.inert;
    pending.add(row);
    row.inert=true;
    row.classList.add('gx-waiting');
    try {
      const proceed=await new Promise(resolve=>{
        const cancel=()=>finish(false);
        function finish(ok) {
          clearTimeout(timer);
          remove();
          window.removeEventListener('pagehide',cancel);
          resolve(ok);
        }
        const remove=notify(tr('6 秒后删除 ','Deleting in 6 seconds · ')+name,cancel,6500);
        const timer=setTimeout(()=>finish(true),6000);
        window.addEventListener('pagehide',cancel,{once:true});
      });
      if (!proceed || !row.isConnected || !row.contains(button) || key()!==original) {
        if (row.isConnected) flash(row);
        return false;
      }
      return true;
    } finally {
      pending.delete(row);
      row.inert=wasInert;
      row.classList.remove('gx-waiting');
    }
  }

  const offsets=new Map();
  function savePosition(section,target) {
    if (section && section!==target && ['user-home-section','user-anomaly-section','user-export-section','user-results-section'].includes(section.id))
      offsets.set(section.id,window.scrollY);
  }
  function restorePosition(target, options) {
    if (options.focusHighlight || !offsets.has(target.id)) return false;
    const y=offsets.get(target.id);
    requestAnimationFrame(()=>{
      if (!target.hidden) window.scrollTo({top:y,behavior:'instant'});
    });
    return true;
  }
  function flash(node) {
    if (!node || !node.getClientRects().length || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    node.animate?.([{backgroundColor:'#dceaff'}, {backgroundColor:'transparent'}],{duration:950});
  }
  function locate(field) {
    if (!field || !field.getClientRects().length) return;
    field.focus({preventScroll:true});
    field.scrollIntoView({block:'center',behavior:'instant'});
    flash(field);
  }
  let invalid;
  document.addEventListener('invalid',e=>{
    if (invalid || !e.target.getClientRects().length) return;
    invalid=e.target;
    requestAnimationFrame(()=>{locate(invalid);invalid=null;});
  },true);

  // Scope drafts to a single account, analysis and browser tab.
  function focusDraft(account,run,input,mode) {
    if (!run?.run_id || !input) return;
    const key=account+'focus-v1:'+run.run_id;
    try {
      if (mode==='clear' || (mode==='save' && input.value===(run.custom_focus_note||''))) {
        sessionStorage.removeItem(key);
      } else if(mode==='save') {
        sessionStorage.setItem(key,JSON.stringify({at:Date.now(),value:input.value}));
      } else {
        const draft=JSON.parse(sessionStorage.getItem(key)||'null');
        if (!draft) return;
        if (Date.now()-draft.at>86400000 || typeof draft.value!=='string') return sessionStorage.removeItem(key);
        const before=input.value;
        input.value=draft.value.slice(0,400);
        if (before!==input.value) {
          const restored=input.value;
          notify(tr('已恢复未提交的研究重点','Research focus restored'),()=>{
            if(input.value!==restored || input.dataset.gxRun!==String(run.run_id)) return;
            input.value=before;
            sessionStorage.removeItem(key);
            input.dispatchEvent(new Event('input',{bubbles:true}));
          });
        }
      }
    } catch (_) { /* A blocked or full storage area must not prevent analysis. */ }
  }

  // Remember focus only for dialogs that have not already provided their own return target.
  let lastInvoker;
  document.addEventListener('click',e=>{lastInvoker=e.target.closest('button,a,[tabindex]');},true);
  for (const modal of document.querySelectorAll('.modal-overlay[role=dialog]')) {
    let open=false, origin;
    new MutationObserver(()=>{
      const visible=!modal.hidden && !modal.classList.contains('hidden') && !!modal.getClientRects().length;
      if (visible===open) return;
      open=visible;
      if (visible) {
        origin=modal.contains(document.activeElement) || document.activeElement===document.body ? lastInvoker : document.activeElement;
      } else if (origin?.isConnected && !origin.disabled && !modal.contains(origin) &&
                 (modal.contains(document.activeElement)||document.activeElement===document.body)) {
        origin.focus({preventScroll:true});
      }
    }).observe(modal,{attributes:true,attributeFilter:['hidden','class']});
  }
  for (const el of document.querySelectorAll('[data-task-stat-value],#running-progress-percent,#running-title')) {
    let value=el.textContent;
    new MutationObserver(()=>{
      if (value!==el.textContent) flash(el);
      value=el.textContent;
    }).observe(el,{childList:true,subtree:true,characterData:true});
  }
  document.querySelectorAll('.range-country-dropdown img, [data-task-table-row] img, [data-result-library-row] img').forEach(img=>{
    img.loading='lazy';img.decoding='async';
  });
  return {matches,fuzzyFilter,sanitizeHtml,notify,confirmLater,savePosition,restorePosition,flash,locate,focusDraft,tr,element};
})();
