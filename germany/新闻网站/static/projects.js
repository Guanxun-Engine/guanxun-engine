/* Project membership is independent of departments. Sharing always requires an explicit preview. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const t = (zh, en) => document.documentElement.lang.startsWith('en') ? en : zh;
  function el(tag, cls, text) {
    const element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text != null) element.textContent = text;
    return element;
  }
  function button(label, action, appearance = '') {
    const btn = el('button', 'project-button ' + appearance, label);
    btn.type = 'button';
    btn.addEventListener('click', action);
    return btn;
  }
  function field(label, control) {
    const row = el('label', 'pr-field');
    row.append(el('span', '', label), control);
    return row;
  }
  function checkbox(label, checked, action) {
    const box = el('input');
    box.type = 'checkbox';
    box.checked = checked;
    box.addEventListener('change', () => action(box.checked));
    const row = el('label', 'pr-check');
    row.append(box, label);
    return row;
  }
  function modal(title) {
    const d = el('dialog', 'pr-modal');
    const header = el('div', 'pr-header');
    const heading = el('h2', '', title);
    heading.id = 'pr-title';
    d.setAttribute('aria-labelledby', heading.id);
    const close = button(t('关闭', 'Close'), () => d.close(), 'plain');
    header.append(heading, close);
    const body = el('div', 'pr-scroll');
    const status = el('div', 'pr-status');
    status.setAttribute('role', 'status');
    const actions = el('div', 'pr-actions');
    d.append(header, body, status, actions);
    d.addEventListener('close', () => d.remove(), {once:true});
    document.body.append(d);
    d.showModal();
    return {d, body, actions, status, fail: err => {
      status.textContent = err.message || t('操作失败，请重试。', 'Could not complete this action.');
      status.classList.add('pr-error');
    }};
  }
  const post = data => ({method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
  async function adminRequest(options) {
    const reply = await fetch('/api/system/projects', {cache:'no-store', ...options});
    const data = await reply.json();
    if (!reply.ok || !data.ok) throw new Error(data.error || t('无法读取项目组', 'Unable to load projects'));
    return data;
  }
  const admin = $('project-manage');
  function adminLabel() {
    if (admin) admin.textContent = t('管理项目组', 'Manage projects');
  }
  adminLabel();
  window.addEventListener('workspace-language-changed', adminLabel);
  admin?.addEventListener('click', async () => {
    const {d, body, actions, status, fail} = modal(t('管理项目组', 'Manage projects'));
    let data;
    const reload = async () => {
      status.textContent = t('正在读取项目组…', 'Loading projects…');
      try {
        data = await adminRequest();
        status.textContent = '';
        status.classList.remove('pr-error');
        list();
      } catch (error) { fail(error); }
    };
    function list() {
      body.replaceChildren();
      if (!data.projects.length) body.append(el('p','pr-muted',t('还没有项目组。创建后，成员可以分享选定的归因段落。','Create a project so members can share selected excerpts.')));
      for (const group of data.projects) {
        const row = el('div','pr-group');
        const text = el('div');
        text.append(el('strong','',group.name), el('p','pr-muted', group.members.length + t(' 位成员',' members')));
        row.append(text, button(t('编辑成员','Edit members'), () => edit(group)));
        body.append(row);
      }
      actions.replaceChildren(button(t('刷新','Refresh'), reload,'plain'), button(t('新建项目组','New project'), () => edit(), 'primary'));
    }
    function edit(group) {
      const chosen = new Set(group?.members || []);
      const name = el('input','pr-input');
      name.maxLength = 60;
      name.value = group?.name || '';
      name.placeholder = t('例如 巴西电商跟踪', 'e.g. Brazil e-commerce');
      const find = el('input','pr-input');
      find.type = 'search';
      find.placeholder = t('搜索成员','Search members');
      find.setAttribute('aria-label',find.placeholder);
      const members = el('div','pr-members');
      const count = el('div', 'pr-muted');
      const refreshCount = () => {
        const removed = (group?.members || []).filter(id => !chosen.has(id));
        count.textContent = t('已选 ' + chosen.size + ' 人','Selected ' + chosen.size) + (removed.length ?
          t('。移出的成员将失去访问权，其分享会一并撤回。',' · Removed members will lose access and their shares will be withdrawn.') : '');
      };
      function draw() {
        members.replaceChildren();
        for (const account of data.accounts) {
          if (!account.name.toLowerCase().includes(find.value.trim().toLowerCase())) continue;
          const row = checkbox(account.name + (account.disabled ? t('（已停用）',' (disabled)') : ''), chosen.has(account.id), checked => {
            if (checked) chosen.add(account.id); else chosen.delete(account.id);
            refreshCount();
          });
          row.firstChild.disabled = account.disabled && !group?.members.includes(account.id);
          members.append(row);
        }
        if (!members.childElementCount) members.append(el('p','pr-muted',t('没有匹配的成员','No matching members')));
        refreshCount();
      }
      find.addEventListener('input', draw);
      status.textContent = '';
      draw();
      const save = button(t('保存项目组','Save project'), async () => {
        if (!name.value.trim()) {name.focus(); fail(new Error(t('请填写项目名称。','Enter a project name.'))); return;}
        save.disabled = true;
        try {
          data = await adminRequest(post({id:group?.id,version:group?.version,name:name.value.trim(),members:[...chosen]}));
          status.classList.remove('pr-error');
          status.textContent = t('项目组已保存','Project saved');
          window.dispatchEvent(new Event('cs-projects-changed'));
          list();
        } catch (error) {fail(error);}
        finally {save.disabled = false;}
      },'primary');
      body.replaceChildren(field(t('项目名称','Project name'),name),field(t('项目成员','Members'),find),members,count);
      actions.replaceChildren(button(t('返回','Back'),reload,'plain'),save);
      name.focus();
    }
    await reload();
  });

  window.bindProjectShelf = ({api, clearReferences, refreshExamples, shareContext}) => {
    const context = $('project-context');
    const notice = $('project-notice');
    let generation = 0;
    const path = id => '/api/anomaly/projects/' + encodeURIComponent(id);
    const options = (select, list, empty) => {
      const id = select.value;
      select.replaceChildren(new Option(empty, ''));
      for (const p of list) select.add(new Option(p.name,p.id));
      select.value = list.some(p => p.id === id) ? id : '';
    };
    const change = () => {clearReferences(); refreshExamples();};
    context.addEventListener('change', () => {notice.textContent = ''; change();});
    async function reload(force = false) {
      const seq = ++generation;
      const previous = context.value;
      const reply = await api('/api/anomaly/projects');
      if (seq !== generation) return [];
      options(context, reply.projects, t('仅个人库','Personal only'));
      context.disabled = !reply.projects.length;
      if (previous !== context.value || (force && previous)) change();
      return reply.projects;
    }
    function translate() {
      context.labels[0].textContent = t('往期参考','References');
      $('project-browse').textContent = t('项目精选库','Project library');
      $('project-share').textContent = t('分享至本项目','Share to project');
      if (context.options.length) context.options[0].textContent = t('仅个人库','Personal only');
    }
    translate();
    window.addEventListener('workspace-language-changed',translate);
    const refresh = () => reload(true).catch(error => {clearReferences(); notice.textContent = error.message;});
    window.addEventListener('cs-projects-changed',refresh);
    window.addEventListener('focus', () => {
      if (context.value && !document.querySelector('.pr-modal[open]') && !$('user-anomaly-section').hidden) refresh();
    });
    refresh();
    function describe(entry) {
      const box = el('div','pr-copy');
      const label = [entry.market.toUpperCase(), entry.period, entry.brand,
        entry.long ? t('长线','Long term') : t('本期','Current'),
        entry.direction > 0 ? t('上升','Up') : t('下降','Down')];
      if (entry.mine) label.push(t('我分享的','Shared by me'));
      box.append(el('strong','',label.filter(Boolean).join(' · ')),el('p','',entry.text));
      return box;
    }
    async function open(mode) {
      const sharing = mode === 'share';
      const {d,body,status,actions,fail} = modal(sharing ? t('分享至本项目','Share to project') : t('项目精选库','Project library'));
      const selection = el('select','pr-input');
      const rows = el('div','pr-excerpts');
      const search = el('input','pr-input');
      const filters = el('div','pr-filters');
      const mine = checkbox(t('只看我分享的','My shares'),false,() => show());
      search.type='search';
      search.placeholder=t('搜索平台、指标或季度','Search by brand, metric or period');
      search.setAttribute('aria-label',search.placeholder);
      filters.append(search,mine);
      const projectField = field(sharing ? t('分享给','Share with') : t('项目组','Project'),selection);
      body.append(projectField);
      if (!sharing) body.append(filters);
      const note = el('p','pr-muted',sharing
        ? t('只分享勾选的文字。请确认内容可供全组查看，不含个人信息或客户机密。','Only checked text is shared. Check for personal or confidential details first.')
        : t('仅供参考写法，不作为本期证据。','Writing examples only. Do not cite as evidence.'));
      body.append(note, rows);
      let ticket = 0;
      let timeout;
      let busy = false;
      let ctx;
      async function show(offset = 0) {
        const id = selection.value;
        const request = ++ticket;
        clearTimeout(timeout);
        actions.replaceChildren();
        status.classList.remove('pr-error');
        status.textContent = '';
        rows.replaceChildren();
        if (!id) return;
        status.textContent = t('正在读取…','Loading…');
        const active = () => d.open && ticket === request && selection.value === id;
        try {
          if (sharing) {
            ctx = await shareContext();
            const reply = await api(path(id)+'/preview',post(ctx));
            if (!active()) return;
            const picked = new Set();
            const groupName = selection.selectedOptions[0].textContent;
            const submit = button('',async () => {
              if (busy || !picked.size || !active()) return;
              busy = true;
              submit.disabled = selection.disabled = true;
              for (const box of rows.querySelectorAll('input')) box.disabled = true;
              try {
                const result = await api(path(id)+'/share',post({
                  run_id:ctx.run_id,report_generated_at:ctx.report_generated_at,
                  revision:reply.revision,selected:[...picked],confirmed:true
                }));
                notice.textContent = t('已分享 '+result.count+' 段至「'+groupName+'」。可在项目精选库撤回。',
                                       result.count+' excerpts shared to '+groupName+'. Withdraw them in the project library.');
                $('anomaly-action-note').textContent = notice.textContent;
                d.close();
              } catch (error) {
                fail(error);
                actions.replaceChildren(button(t('重新预览','Preview again'), () => show()));
              } finally { selection.disabled = false; busy = false; }
            },'primary');
            const update = () => {
              submit.textContent = t('确认分享 '+picked.size+' 段','Share '+picked.size+' excerpts');
              submit.disabled = !picked.size;
            };
            for (const item of reply.entries) {
              const row = checkbox(describe(item), false, checked => {
                if (checked) picked.add(item.key); else picked.delete(item.key);
                update();
              });
              if (item.shared) {
                row.firstChild.disabled = true;
                row.lastChild.append(el('span','pr-muted',t('已分享','Shared')));
              }
              rows.append(row);
            }
            status.textContent = reply.excluded ? t(reply.excluded+' 段未列出。请检查待核实、依据、改写确认和敏感内容。',reply.excluded+' omitted. Check evidence, confirmation and sensitive details.') : '';
            if (!reply.entries.length) rows.append(el('p','pr-muted',t('当前没有可分享的归因段落。','No eligible excerpts.')));
            update();
            actions.append(button(t('取消','Cancel'),()=>d.close(),'plain'),submit);
          } else {
            const params = new URLSearchParams({q:search.value, mine:mine.firstChild.checked?'1':'0', offset});
            const reply = await api(path(id)+'/excerpts?'+params);
            if (!active()) return;
            for (const item of reply.entries) {
              const row = el('div','pr-example');
              row.append(describe(item));
              if (item.mine) {
                const withdraw = button(t('撤回','Withdraw'), () => {
                  const approve = button(t('确认撤回','Confirm withdrawal'),async () => {
                    if (!active()) return;
                    approve.disabled = true;
                    try {
                      await api(path(id)+'/excerpts/'+item.id+'/withdraw',post({}));
                      if (context.value === id) change();
                      if (active()) await show(reply.entries.length===1 ? Math.max(0,offset-40) : offset);
                    } catch (error) {fail(error);approve.disabled=false;}
                  },'danger');
                  withdraw.replaceWith(approve);
                  approve.focus();
                },'plain');
                row.append(withdraw);
              }
              rows.append(row);
            }
            if (!reply.entries.length) rows.append(el('p','pr-muted', search.value || mine.firstChild.checked ?
              t('没有匹配的分享。','No matches.') : t('项目还没有分享。核对归因稿后可选择段落分享。','No shares yet. Select excerpts when reviewing your draft.')));
            status.textContent = t('共 '+reply.count+' 段',reply.count+' excerpts');
            if (offset) actions.append(button(t('上一页','Previous'),()=>show(offset-40)));
            if (offset+reply.entries.length<reply.count) actions.append(button(t('下一页','Next'),()=>show(offset+40)));
            actions.append(button(t('刷新','Refresh'),()=>show(offset),'plain'),button(t('用作往期参考','Use as reference'),()=>{
              if (!active()) return;
              context.value = id;
              notice.textContent = '';
              change();
              d.close();
            },'primary'));
          }
        } catch (error) {
          if (!active()) return;
          fail(error);
          actions.replaceChildren(button(t('重试','Retry'),()=>show()));
          if (error.status === 403) refresh();
        }
      }
      status.textContent = t('正在读取项目…','Loading projects…');
      try {
        const groups = await reload();
        if (!d.open) return;
        if (!groups.length) {
          body.replaceChildren(el('p','pr-muted',t('你还没有加入项目组。请联系管理员，在「账号管理」中添加成员。','Ask an administrator to add you to a project in Accounts.')));
          status.textContent='';
          return;
        }
        options(selection,groups,t('选择一个项目组','Select a project'));
        if (context.value) selection.value = context.value;
        else if (groups.length===1) selection.value = groups[0].id;
        selection.addEventListener('change',()=>show());
        search.addEventListener('input',()=>{
          ticket++;
          rows.replaceChildren();
          actions.replaceChildren();
          clearTimeout(timeout);
          timeout=setTimeout(()=>show(),250);
        });
        d.addEventListener('close',()=>{ticket++;clearTimeout(timeout);},{once:true});
        selection.focus();
        await show();
      } catch (error) {fail(error);}
    }
    $('project-browse').addEventListener('click', () => open('browse'));
    $('project-share').addEventListener('click', () => open('share'));
  };
})();
