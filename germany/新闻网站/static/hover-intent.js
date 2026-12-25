// Only hover feedback is delayed. Activation stays with the original click / key handlers.
// 鼠标轨迹预测：用最近一小段轨迹算速度，判断指针要去哪。三个用途：
// 划过菜单时不逐行点亮；朝提示气泡移动时气泡不消失；朝某个按钮移过去时发 gx:intent，让页面先读数据。
(() => {
  const question = '.nps-client-tools .client-question, #user-anomaly-section .nps-help[data-tip]';
  const choices = [
    '.range-country-option', '.range-ai-option', '.range-frequency-option',
    '.brand-preset-option', '.system-token-range-option', '.email-provider-option',
    '.user-nav .mini-btn', '.user-nav-parent', '.sidebar-help', '.sidebar-logout',
    '.sidebar-panel-action', '.help-nav-item', '.language-option', '.lang-option',
    '[role="option"]', '[role="menuitem"]', '.nps-menu-list button'
  ].join(',');
  const targets = question + ',' + choices;
  // 点下去要读服务器数据的按钮
  const loaders = '[data-intent-load], #nps-history-toggle, [data-hist-run]:not([data-hist-act="delete"])';
  const WINDOW_MS = 90;      // 只看最近这么久的轨迹，抖动和早先的方向不算
  const LOOKAHEAD_MS = 160;  // 往前推多远判断要点哪个按钮
  const SAFE_GAP = 64;       // 离气泡这么近且朝着它走，就不关
  let owner, bubble, pending, timer, exitTimer;
  let trail = [], aimedAt = 0;
  const announced = new WeakMap();
  const point = e => ({ x: e.clientX, y: e.clientY, t: e.timeStamp });

  // 最近窗口内首尾两点的平均速度（px/ms）
  function velocity(samples) {
    const to = samples[samples.length - 1];
    if (!to) return { x: 0, y: 0, speed: 0 };
    let from = to;
    for (let i = samples.length - 2; i >= 0 && to.t - samples[i].t <= WINDOW_MS; i--) from = samples[i];
    const dt = to.t - from.t;
    if (dt <= 0) return { x: 0, y: 0, speed: 0 };
    const x = (to.x - from.x) / dt, y = (to.y - from.y) / dt;
    return { x, y, speed: Math.hypot(x, y) };
  }

  // 从 p 沿 v 方向走 maxDistance 像素以内会不会进到 rect（四边各放宽 10px），任何方向都算
  function heading(p, v, rect, maxDistance) {
    const length = Math.hypot(v.x, v.y);
    if (!length) return false;
    let near = 0, far = maxDistance;
    for (const [start, dir, low, high] of [
      [p.x, v.x / length, rect.left - 10, rect.right + 10],
      [p.y, v.y / length, rect.top - 10, rect.bottom + 10]
    ]) {
      if (!dir) {
        if (start < low || start > high) return false;
        continue;
      }
      const a = (low - start) / dir, b = (high - start) / dir;
      near = Math.max(near, Math.min(a, b));
      far = Math.min(far, Math.max(a, b));
      if (near > far) return false;
    }
    return true;
  }

  function announce(node, time) {
    if (!node || node.disabled || time - (announced.get(node) || -1e9) < 1500) return;
    announced.set(node, time);
    node.dispatchEvent(new CustomEvent('gx:intent', { bubbles: true }));
  }

  // 指针下面、以及按当前速度马上会到的位置上，有没有要读数据的按钮
  function aim(target, p, v) {
    // 正下方的按钮每次都认（快速移过去就停住时，只有这一下事件）；往前推的部分才节流
    const under = target instanceof Element ? target.closest(loaders) : null;
    if (under) return announce(under, p.t);
    if (v.speed <= 0.05 || p.t - aimedAt < 40) return;
    aimedAt = p.t;
    for (const step of [0.5, 1]) {
      const hit = document.elementFromPoint(p.x + v.x * LOOKAHEAD_MS * step, p.y + v.y * LOOKAHEAD_MS * step);
      const node = hit?.closest(loaders);
      if (node) return announce(node, p.t);
    }
  }

  function cancel() {
    clearTimeout(timer);
    pending = null;
  }

  function stay() {
    clearTimeout(exitTimer);
    exitTimer = null;
  }

  function close() {
    cancel();
    stay();
    owner?.classList.remove('gx-intent');
    if (bubble) {
      if (owner?.matches('.nps-help')) owner.removeAttribute('aria-describedby');
      bubble.hidePopover?.();
      bubble.classList.remove('is-visible');
    }
    owner = bubble = null;
  }

  function place() {
    const r = owner.getBoundingClientRect();
    const mid = r.left + r.width / 2;
    const panel = owner.closest('.nps-client-tools,.nps-panel,#user-anomaly-section').getBoundingClientRect();
    const x = panel.width >= bubble.offsetWidth
      ? Math.max(panel.left, Math.min(mid - bubble.offsetWidth / 2, panel.right - bubble.offsetWidth))
      : mid - bubble.offsetWidth / 2;
    const left = Math.max(10, Math.min(x, document.documentElement.clientWidth - bubble.offsetWidth - 10));
    const above = r.top > bubble.offsetHeight + 20 || r.top > innerHeight - r.bottom;
    bubble.classList.toggle('is-above', above);
    bubble.style.left = left + 'px';
    bubble.style.top = Math.max(8, Math.min(innerHeight - bubble.offsetHeight - 8,
      above ? r.top - bubble.offsetHeight - 9 : r.bottom + 9)) + 'px';
    bubble.style.setProperty('--tip-x', Math.max(10, Math.min(mid - left, bubble.offsetWidth - 10)) + 'px');
  }

  function show(node) {
    if (!node.isConnected || !node.getClientRects().length) return close();
    close();
    owner = node;
    node.classList.add('gx-intent');
    if (!node.matches(question)) return;
    if (node.matches('.nps-help')) {
      bubble = document.getElementById('gx-field-tooltip');
      if (!bubble) {
        bubble = document.createElement('span');
        bubble.id = 'gx-field-tooltip';
        bubble.className = 'client-bubble';
        bubble.setAttribute('popover','manual');
        bubble.setAttribute('role','tooltip');
        node.closest('#user-anomaly-section').append(bubble);
      }
      bubble.textContent=node.dataset.tip;
      node.setAttribute('aria-describedby',bubble.id);
    } else bubble = document.getElementById(node.getAttribute('aria-describedby'));
    if (!bubble) return close();
    bubble.classList.add('is-visible');
    bubble.showPopover?.();
    place();
  }

  function move(e) {
    if (e.pointerType !== 'mouse' || e.buttons) return;
    const p = point(e);
    const prev = trail[trail.length - 1];
    // pointerover 和 pointermove 会带同一个位置进来，只记一次
    if (!prev || prev.x !== p.x || prev.y !== p.y) trail = [...trail.filter(s => p.t - s.t <= WINDOW_MS), p];
    const v = velocity(trail);
    aim(e.target, p, v);
    if (!(e.target instanceof Element)) return;
    const node = e.target.closest(targets);
    if (owner && (owner === node || bubble?.contains(e.target))) {
      stay();
      cancel();
      return;
    }
    if (bubble && v.speed > 0.03 && (heading(p, v, bubble.getBoundingClientRect(), SAFE_GAP) ||
                                     heading(p, v, owner.getBoundingClientRect(), SAFE_GAP))) {
      cancel();
      stay();
      exitTimer = setTimeout(close, 320);
      return;
    }
    if (!node || node.matches(':disabled,[aria-disabled=true]')) {
      cancel();
      if (owner && !exitTimer) exitTimer = setTimeout(close, bubble ? 145 : 85);
      return;
    }
    stay();
    // A fast pass over several rows should not light up each row along the way.
    if (pending === node && v.speed < 0.32) return;
    cancel();
    pending = node;
    // If the current trajectory would leave this row in the next 80 ms, wait
    // for the pointer to settle before changing the highlighted item.
    let crossing = false;
    if (v.speed > 0.32) {
      const r = node.getBoundingClientRect();
      const x = p.x + v.x * 80, y = p.y + v.y * 80;
      crossing = x < r.left || x > r.right || y < r.top || y > r.bottom;
    }
    const delay = node.matches(question) ? 165 : (crossing ? 125 : 55);
    timer = setTimeout(() => {
      if (node.matches(':hover')) show(node);
      else close();
    }, delay);
  }

  window.GXPointer = { velocity, heading };
  document.addEventListener('pointerover', move, {passive:true});
  document.addEventListener('pointermove', move, {passive:true});
  document.addEventListener('pointerdown', e => {
    if (!bubble?.contains(e.target) && !e.target.closest(question)) close();
  }, true);
  document.addEventListener('click', e => {
    const button = e.target.closest(question);
    if (!button) return;
    if (button.matches('.nps-help')) e.preventDefault();
    if (owner === button && (e.pointerType === 'touch' || e.detail === 0)) close();
    else show(button);
  });
  document.addEventListener('focusin', e => {
    if (e.target.matches(question) && e.target.matches(':focus-visible')) show(e.target);
    // 键盘走到按钮上，和鼠标指过去一样先读数据
    const loader = e.target.closest?.(loaders);
    if (loader && loader.matches(':focus-visible')) announce(loader, e.timeStamp);
  });
  document.addEventListener('focusout', e => {
    if (bubble && e.target === owner) close();
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
  document.addEventListener('scroll', e => { trail = []; if (e.target !== bubble) close(); }, true);
  document.documentElement.addEventListener('pointerleave', e => {
    if (e.pointerType === 'mouse') { trail = []; close(); }
  });
  window.addEventListener('blur', close);
  window.addEventListener('resize', close);
  document.documentElement.classList.add('gx-intent-ready');
})();
