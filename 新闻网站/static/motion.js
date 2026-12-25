/* ==========================================================================
   观讯引擎 · 界面动效（2026-12-12）
   只管视觉，不改数据、不改按钮行为：
   1. 飘散的小点：工作台在页面右上角，登录页在左边品牌区；从角上被轻轻抛出去，慢慢散开、变淡；
   2. 点主按钮时，从点的位置弹出几颗小点；
   3. 左上角点阵标记：两颗蓝点打开时飞出去；
   4. 任务管理的数字第一次出现时从 0 滚到实际值；
   5. 登录页：大写锁定开着时，在密码框下面提示一句。
   系统开了“减少动画”时：小点只画一帧静止的，其他动效都不动（大写锁定提示照常）。
   删掉页面里引用本文件的那一行，就全部关掉。
   ========================================================================== */
(() => {
  'use strict';

  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const cssColor = (name, fallback) => (getComputedStyle(document.documentElement).getPropertyValue(name) || '').trim() || fallback;
  const toRgb = (hex) => {
    const raw = String(hex).replace('#', '').trim();
    const full = raw.length === 3 ? raw.split('').map((c) => c + c).join('') : raw;
    const n = Number.parseInt(full, 16);
    return Number.isFinite(n) ? [(n >> 16) & 255, (n >> 8) & 255, n & 255] : [91, 139, 217];
  };
  const rand = (a, b) => a + Math.random() * (b - a);

  /* ---------- 1. 飘散的小点 ---------- */
  // corner：工作台页面右上角一条；panel：登录页左边整个品牌区（data-ui-drift="panel"）
  const DRIFT_PRESETS = {
    corner: {
      size: () => [Math.round(Math.min(1040, Math.max(600, window.innerWidth * 0.62))), 280],
      max: 150, trickle: 2.2, puff: [5, 11], puffEvery: [1.8, 3.4], speed: [30, 90], puffSpeed: [70, 150],
      angle: [0.76, 1.02], squash: 0.55, drag: 0.55, life: [7, 14], wind: [-7, 2.2], emitY: [-8, 34], prewarm: 12,
    },
    panel: {
      size: (host) => [host.clientWidth, host.clientHeight],
      max: 260, trickle: 3.2, puff: [8, 16], puffEvery: [1.6, 3], speed: [40, 120], puffSpeed: [110, 240],
      angle: [0.6, 0.98], squash: 0.8, drag: 0.32, life: [10, 20], wind: [-6, 4], emitY: [-10, 60], prewarm: 16,
    },
  };

  function startDrift() {
    if (!document.body || window.innerWidth < 901) return;
    const host = document.querySelector('[data-ui-drift="panel"]');
    const cfg = DRIFT_PRESETS[host ? 'panel' : 'corner'];
    const canvas = document.createElement('canvas');
    canvas.className = host ? 'ui-drift ui-drift-panel' : 'ui-drift';
    canvas.setAttribute('aria-hidden', 'true');
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    if (host) host.prepend(canvas); else document.body.prepend(canvas);
    const tones = [toRgb(cssColor('--ui-dot-a', '#5b8bd9')), toRgb(cssColor('--ui-dot-b', '#9aa7ba'))];
    let W = 0;
    let H = 0;
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      [W, H] = cfg.size(host);
      W = Math.max(1, Math.round(W));
      H = Math.max(1, Math.round(H));
      canvas.width = W * dpr;
      canvas.height = H * dpr;
      canvas.style.width = `${W}px`;
      canvas.style.height = `${H}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();

    const parts = [];
    const MAX_PARTS = cfg.max;
    const spawn = (puff) => {
      // 从右上角被抛出来：一开始快、略拉长，很快慢下来，之后跟着微风慢慢飘、左右轻摆
      const bokeh = Math.random() < 0.12;
      const angle = rand(Math.PI * cfg.angle[0], Math.PI * cfg.angle[1]);
      const speed = (puff ? rand(...cfg.puffSpeed) : rand(...cfg.speed)) * (bokeh ? 0.6 : 1);
      return {
        x: W + rand(-30, 6),
        y: rand(...cfg.emitY),
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed * cfg.squash,
        r: bokeh ? rand(2.8, 5.2) : rand(0.55, 2.1),
        bokeh,
        life: rand(...cfg.life),
        age: 0,
        tone: tones[Math.random() < 0.58 ? 0 : 1],
        alpha: bokeh ? rand(0.06, 0.13) : rand(0.35, 0.85),
        phase: rand(0, Math.PI * 2),
        sway: rand(0.5, 1.1),
        swayAmp: rand(4, 10),
      };
    };
    const advance = (p, dt) => {
      const drag = Math.exp(-cfg.drag * dt);
      p.age += dt;
      p.vx *= drag;
      p.vy *= drag;
      p.phase += dt * p.sway;
      // 微风：慢慢往左、往下沉一点，再加一点左右摆动
      p.x += (p.vx + cfg.wind[0] + Math.cos(p.phase) * p.swayAmp * 0.4) * dt;
      p.y += (p.vy + cfg.wind[1] + Math.sin(p.phase * 1.3) * p.swayAmp * 0.5) * dt;
    };
    const prune = () => {
      for (let i = parts.length - 1; i >= 0; i -= 1) {
        const p = parts[i];
        if (p.age > p.life || p.x < -12 || p.y > H + 12) parts.splice(i, 1);
      }
    };
    const emit = (n, puff) => {
      for (let i = 0; i < n && parts.length < MAX_PARTS; i += 1) parts.push(spawn(puff));
    };
    let nextPuff = rand(0.6, 1.6);
    let trickle = 0;
    const step = (dt) => {
      trickle += dt * cfg.trickle; // 平时每秒零星飘出几颗
      while (trickle >= 1) { emit(1, false); trickle -= 1; }
      nextPuff -= dt;
      if (nextPuff <= 0) { emit(Math.round(rand(...cfg.puff)), true); nextPuff = rand(...cfg.puffEvery); } // 隔一会儿“抛”出一小把
      parts.forEach((p) => advance(p, dt));
      prune();
    };
    // 先在后台走一段，打开页面时小点已经散开，而不是从零开始
    for (let t = 0; t < cfg.prewarm; t += 0.05) step(0.05);
    const draw = () => {
      ctx.clearRect(0, 0, W, H);
      for (const p of parts) {
        const fadeIn = Math.min(1, p.age / 0.45);
        const fadeOut = Math.min(1, (p.life - p.age) / (p.life * 0.45));
        const a = p.alpha * fadeIn * Math.max(0, fadeOut);
        if (a <= 0.008) continue;
        const speed = Math.hypot(p.vx, p.vy);
        const stretch = p.bokeh ? 1 : Math.min(2.6, 1 + speed / 55); // 刚抛出时拉长一点，像带着速度
        ctx.fillStyle = `rgba(${p.tone[0]},${p.tone[1]},${p.tone[2]},${a.toFixed(3)})`;
        ctx.beginPath();
        ctx.ellipse(p.x, p.y, p.r * stretch, p.r, Math.atan2(p.vy, p.vx), 0, Math.PI * 2);
        ctx.fill();
      }
    };
    draw();
    if (reduceMotion.matches) return;

    let last = 0;
    let running = false;
    let visible = true;
    let frame = 0;
    const tick = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      step(dt);
      draw();
      frame = requestAnimationFrame(tick);
    };
    const play = () => {
      if (running || !visible || reduceMotion.matches) return;
      running = true;
      last = performance.now();
      frame = requestAnimationFrame(tick);
    };
    const pause = () => {
      running = false;
      cancelAnimationFrame(frame);
    };
    if ('IntersectionObserver' in window) {
      new IntersectionObserver((entries) => {
        visible = entries.some((entry) => entry.isIntersecting);
        if (visible) play(); else pause();
      }).observe(canvas);
    }
    reduceMotion.addEventListener?.('change', (event) => {
      if (event.matches) pause(); else play();
    });
    window.addEventListener('resize', () => { resize(); draw(); }, { passive: true });
    play();
  }

  /* ---------- 3. 左上角的点阵标记：两颗蓝点从空出的角上飞出去；鼠标移上去再飘远一点 ---------- */
  function upgradeLogo() {
    const tile = document.querySelector('.sidebar-logo-tile');
    if (!tile || tile.querySelector('svg')) return;
    const dots = [
      [5.5, 26, 2.5, '#2c3a51'], [12.5, 26, 2.5, '#2c3a51'], [19.5, 26, 2.3, '#64748b'],
      [5.5, 19, 2.5, '#2c3a51'], [12.5, 19, 2.3, '#64748b'], [19.5, 19, 2, '#a3afc0'],
      [5.5, 12, 2.3, '#64748b'], [12.5, 12, 2, '#a3afc0'],
    ].map(([cx, cy, r, fill]) => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${fill}"/>`).join('');
    tile.insertAdjacentHTML('beforeend', `<svg class="ui-logo-mark" viewBox="0 0 32 32" width="32" height="32" focusable="false">${dots}`
      + '<circle class="lm-fly lm-fly-1" cx="24.6" cy="8.4" r="1.9" fill="#5b8bd9"/>'
      + '<circle class="lm-fly lm-fly-2" cx="29.2" cy="3.6" r="1.25" fill="#5b8bd9" fill-opacity=".65"/></svg>');
    tile.classList.add('has-mark');
  }

  /* ---------- 2. 点主按钮时弹出的小点 ---------- */
  const PRIMARY_BUTTONS = [
    '.nps-btn.primary', '.btn.task-new-btn', '.btn.create-next-btn', '.project-source-primary',
    '.system-token-date-action.is-primary', '.system-add-btn', '.brand-add-primary',
    '.modal-actions .btn', '.config-alert-actions .btn', '#brand-suggest-force',
  ].join(',');

  function burst(x, y) {
    const tones = [cssColor('--ui-dot-a', '#5b8bd9'), cssColor('--ui-dot-b', '#9aa7ba')];
    const layer = document.createElement('div');
    layer.className = 'ui-burst';
    layer.setAttribute('aria-hidden', 'true');
    layer.style.left = `${x}px`;
    layer.style.top = `${y}px`;
    const count = 9;
    for (let i = 0; i < count; i += 1) {
      const dot = document.createElement('i');
      const angle = (i / count) * Math.PI * 2 + rand(-0.25, 0.25);
      const dist = rand(18, 34);
      const size = rand(2.2, 4.2);
      dot.style.width = `${size}px`;
      dot.style.height = `${size}px`;
      dot.style.background = tones[i % 3 === 0 ? 1 : 0];
      layer.append(dot);
      dot.animate([
        { transform: 'translate(-50%, -50%) scale(1)', opacity: 0.9 },
        { transform: `translate(calc(-50% + ${(Math.cos(angle) * dist).toFixed(1)}px), calc(-50% + ${(Math.sin(angle) * dist).toFixed(1)}px)) scale(0.3)`, opacity: 0 },
      ], { duration: rand(480, 720), easing: 'cubic-bezier(.16,.72,.3,1)', fill: 'forwards' });
    }
    document.body.append(layer);
    window.setTimeout(() => layer.remove(), 900);
  }

  document.addEventListener('pointerdown', (event) => {
    if (reduceMotion.matches || event.button !== 0 || !(event.target instanceof Element)) return;
    const button = event.target.closest(PRIMARY_BUTTONS);
    if (!button || button.disabled || button.getAttribute('aria-disabled') === 'true') return;
    burst(event.clientX, event.clientY);
  }, { passive: true, capture: true });

  /* ---------- 4. 任务管理的数字：第一次看到时从 0 滚到实际值（不改页面里的真实数字） ---------- */
  function countUpStats() {
    if (reduceMotion.matches) return;
    const home = document.getElementById('user-home-section');
    const els = home ? [...home.querySelectorAll('[data-task-stat-value]')] : [];
    if (!els.length) return;
    const done = new WeakSet();
    const run = (el) => {
      if (done.has(el) || !home.classList.contains('is-active')) return;
      const text = (el.textContent || '').trim();
      if (!/^\d[\d,]*$/.test(text)) return; // 数字还没回来
      done.add(el);
      const target = Number(text.replace(/,/g, ''));
      if (!Number.isFinite(target) || target < 2) return;
      const fmt = (n) => (text.includes(',') ? n.toLocaleString('en-US') : String(n));
      const duration = Math.min(950, 450 + Math.log10(target + 1) * 130);
      const start = performance.now();
      el.dataset.uiCount = fmt(0);
      el.classList.add('ui-counting');
      const frame = (now) => {
        const k = Math.min(1, (now - start) / duration);
        if (k < 1 && el.textContent.trim() === text) {
          el.dataset.uiCount = fmt(Math.round(target * (1 - (1 - k) ** 3)));
          requestAnimationFrame(frame);
        } else {
          el.classList.remove('ui-counting');
          delete el.dataset.uiCount;
        }
      };
      requestAnimationFrame(frame);
    };
    const observer = new MutationObserver(() => {
      els.forEach(run);
      if (els.every((el) => done.has(el))) observer.disconnect();
    });
    els.forEach((el) => observer.observe(el, { childList: true, characterData: true, subtree: true }));
    observer.observe(home, { attributes: true, attributeFilter: ['class'] });
    els.forEach(run);
  }

  /* ---------- 5. 登录页：大写锁定开着时，在密码框下面提示一句 ---------- */
  function capsLockHint() {
    const input = document.querySelector('form[data-auth-form] input[type="password"]');
    if (!input) return;
    const hint = document.createElement('span');
    hint.className = 'ui-caps-hint';
    hint.setAttribute('aria-live', 'polite');
    hint.hidden = true;
    (input.closest('.password-field') || input).after(hint);
    const update = (event) => {
      if (typeof event.getModifierState !== 'function') return;
      const en = (document.documentElement.lang || '').toLowerCase().startsWith('en');
      hint.textContent = en ? 'Caps Lock is on' : '大写锁定已开启';
      hint.hidden = !event.getModifierState('CapsLock');
    };
    input.addEventListener('keydown', update);
    input.addEventListener('keyup', update);
    input.addEventListener('blur', () => { hint.hidden = true; });
  }

  upgradeLogo();
  countUpStats();
  capsLockHint();
  startDrift();
})();
