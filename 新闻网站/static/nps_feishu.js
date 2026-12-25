// 复制到飞书：把归因稿和二级指标大表排成飞书文档的原生表格（七列、固定列宽），并照交叉表画小图。
// 飞书会把普通网页表格变成内嵌电子表格；带 Google Docs 来源标记的 HTML 才会变成文档表格，圆点、颜色、图片都保留。
(function (root) {
  'use strict';
  const GREEN = '#2EA121', RED = '#D83931', GREY = '#8F959E', BLUE = '#3370FF';
  const STYLE = { bold: 'font-weight:700', flat: 'font-weight:700', up: 'font-weight:700;color:' + GREEN, down: 'font-weight:700;color:' + RED,
    ref: 'color:' + GREY, link: 'color:' + BLUE, title: 'font-weight:700' };
  const COLS = [['performance', '指标表现', 260], ['attribution', '归因', 140], ['segment', '调研相关数据/分人群数据', 163], ['sub_metrics', '细分指标变化', 113],
    ['drilldown', '下钻题', 260], ['policy', '政策', 160], ['quotes', '用户原声', 140]];
  const ORDER = ['商品质量', '商家质量', '卖家质量', '商品丰富度', '搜索与发现', '价格与促销', '价格', '内容', '物流配送', '物流', '售后服务', '售后', '支付与安全', '产品功能与支付', '产品功能', '会员权益', '跨境物流'];
  // 日本问卷的 12 项关键指标；其他国家题号含义不同，全部加粗
  const JP_KEY = new Set(['C1_1', 'C1_2', 'C2_1', 'C3_1', 'C4_1', 'C4_3', 'C5_1', 'C6_1', 'C6_2', 'C7_2', 'C8_2', 'C8_7']);
  const BLANK = '<p><br></p>';

  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (v) => (v == null || v === '' || !isFinite(v) ? '—' : Number(v).toFixed(1));
  const signed = (v) => { const n = Math.round(Number(v) * 10) / 10; return (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n).toFixed(1); };
  const tone = (v) => (v > 0 ? 'up' : v < 0 ? 'down' : 'flat');
  const span = (text, style) => (STYLE[style] ? '<span style="' + STYLE[style] + '">' + esc(text) + '</span>' : esc(text));
  const b = (text) => span(text, 'bold');
  const p = (inner) => '<p>' + inner + '</p>';
  const tidy = (t) => String(t || '').replace(/(^|[（(\s为])-(?=\d)/g, '$1−').replace(/(\d)\s*pt\b/g, '$1 pt');
  const textOf = (para) => (para || []).map((s) => s.text || '').join('');
  const isEmpty = (paras) => !(paras || []).some((x) => !/^(待补|NA|—|)$/.test(textOf(x).trim()));
  const segs = (para) => (para || []).map((s) => (/^https?:\/\//i.test(s.url || '')
    ? '<a href="' + esc(s.url) + '" style="' + STYLE.link + '">' + esc(s.text) + '</a>' : span(tidy(s.text), s.style))).join('');
  const showQid = (qid) => (/^L\d+$/.test(qid || '') ? '' : String(qid || ''));
  const drillQid = (qid) => String(qid || '').trim().replace(/[‐‑–—-](?=\d)/g, '_')
    .replace(/^([a-z]+)(\d+(?:_\d+)?)([a-z]?)$/i, (_, prefix, num, suffix) => prefix.toUpperCase() + num + suffix.toLowerCase());

  const HEAD_FILL = ';background-color:#F2F3F5';
  function table(headers, widths, rows) {
    const cell = (inner, i, head) => '<td width="' + widths[i] + '" style="width:' + widths[i] + 'px;vertical-align:top' + (head ? HEAD_FILL : '') + '">' + inner + '</td>';
    return '<table width="' + widths.reduce((x, y) => x + y, 0) + '" style="border-collapse:collapse"><colgroup>'
      + widths.map((w) => '<col width="' + w + '">').join('') + '</colgroup><tbody><tr>'
      + headers.map((h, i) => cell('<p style="text-align:center">' + b(h) + '</p>', i, true)).join('') + '</tr>'
      + rows.map((r) => '<tr>' + r.map((c, i) => cell(c || p('—'), i, false)).join('') + '</tr>').join('') + '</tbody></table>';
  }

  // ---------- 小图：照项目原始表格的版式重画（行列、底色、数据条、字号），传到飞书后可点开看大图 ----------
  const INK = '#1F1F1F', DIM = '#9B9DA1', BAR_UP = '#79D96F', BAR_DOWN = '#F96A68';
  const raw = (v) => (v == null || !isFinite(v) ? '' : String(Math.round(Number(v) * 10) / 10));
  const sum = (list) => list.reduce((x, y) => x + y, 0);
  const starts = (widths) => widths.reduce((acc, w) => acc.concat(acc[acc.length - 1] + w), [0]);
  const wave = (t) => String(t || '').replace(/^(\d{2})(Q\d)$/i, "$1'$2");
  const brandName = (t) => (/^tiktok shop$/i.test(t) ? 'TTS' : t);
  function sheet(width, height) {
    const el = document.createElement('canvas');
    el.width = width; el.height = height;
    const g = el.getContext('2d');
    g.fillStyle = '#fff'; g.fillRect(0, 0, width, height); g.textBaseline = 'middle'; g.lineWidth = 1;
    return { el, g };
  }
  const font = (size) => size + 'px Arial, "PingFang SC", "Microsoft YaHei", sans-serif';
  function box(g, x, y, w, h, fill) { if (fill) { g.fillStyle = fill; g.fillRect(x, y, w, h); } g.strokeStyle = '#2B2B2B'; g.strokeRect(x + 0.5, y + 0.5, w, h); }
  function wrap(g, text, width, size) {
    g.font = font(size);
    const out = [];
    let line = '';
    (String(text == null ? '' : text).match(/[A-Za-z0-9'’“”"(),.;:/%&-]+\s*|\s+|[^\sA-Za-z0-9]/g) || []).forEach((part) => {
      if (line && g.measureText((line + part).trimEnd()).width > width) { out.push(line.trimEnd()); line = part; } else line += part;
    });
    if (line.trim()) out.push(line.trimEnd());
    return out;
  }
  function write(g, lines, x, y, w, h, o) {
    o = Object.assign({ size: 16, color: INK, align: 'center', lead: 20 }, o);
    const list = [].concat(lines).filter((t) => t !== '');
    g.fillStyle = o.color; g.textAlign = o.align;
    const top = y + h / 2 - (list.length - 1) * o.lead / 2;
    list.forEach((t, i) => {
      let size = o.size;
      g.font = font(size);
      while (size > 9 && g.measureText(t).width > w - 4) { size -= 1; g.font = font(size); }
      g.fillText(t, o.align === 'left' ? x + 3 : o.align === 'right' ? x + w - 3 : x + w / 2, top + i * o.lead + 1);
    });
  }
  function cell(g, x, y, w, h, text, o) { box(g, x, y, w, h, o && o.fill); write(g, text, x, y, w, h, o); }
  // 数据条从格子中线往两边长；flip = 数值上升是变差（低分原因）
  function bar(g, value, max, x, y, w, h, o) {
    o = o || {};
    if (value != null && max) {
      const len = Math.abs(value) / max * w * 0.42;
      g.fillStyle = (value > 0) !== !!o.flip ? BAR_UP : BAR_DOWN;
      if (len) g.fillRect(value > 0 ? x + w / 2 : x + w / 2 - len, y, len, h);
    }
    box(g, x, y, w, h);
    write(g, value == null ? '' : raw(value) + (o.unit || ''), x, y, w, h, { align: o.align || 'center', size: o.size || 16 });
  }
  const peak = (list) => Math.max(0, ...list.filter((v) => v != null).map(Math.abs));
  // 保留原始像素尺寸，缩放只影响展示，点开仍能看清图里的明细。
  const toImg = (el, alt, show) => '<!--nps-chart--><p style="text-align:center;margin:8px 0 0"><img data-original-width="' + el.width + '" data-original-height="' + el.height + '" src="' + el.toDataURL('image/png') + '" alt="' + esc(alt) + '" width="' + show + '" height="' + Math.round(el.height * show / el.width) + '"></p>'
    + '<p style="text-align:center;margin:3px 0 12px">' + span(alt, 'ref') + '</p><!--nps-end-->';
  // 先标识同一道题的配对，再应用各自的隐藏、缩放和图注。仅剩一张时恢复整行。
  const chartPair = (images) => '<!--nps-pair-->' + images.map((x) => toImg(x.el, x.alt, 240)).join('') + '<!--nps-pair-end-->';
  function renderPair(content) {
    const charts = content.match(/<p [^>]*><img [^>]+><\/p><p [^>]*>.*?<\/p>/gs) || [];
    if (charts.length !== 2) return content;
    return '<div class="nps-chart-pair" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 8px;align-items:stretch">'
      + charts.map((c) => '<div style="display:flex;flex-direction:column;justify-content:flex-start;min-width:0;text-align:center;font-size:12px;line-height:1.5;overflow-wrap:anywhere">'
        + c.replace(/ (width|height)="(\d+)"/g, (match, dim, size) => ' ' + dim + '="' + Math.round(size * 116 / 240) + '"')
        + '</div>').join('') + '</div>';
  }
  // 飞书粘贴时会丢失 CSS 网格。只在复制时拆分下钻题列，图和普通文字留在同一格。
  function clipboardPairs(html) {
    const clean = html.replace(/<img [^>]*>/g, tag => tag.replace(/ data-(?:chart-id|scale)="[^"]*"/g, ''));
    if (!clean.includes('nps-chart-pair')) return clean;
    return clean.replace(/<table\b[^>]*>[\s\S]*?<\/table>/g, table => {
      if (!table.includes('nps-chart-pair')) return table;
      const rows = [...table.matchAll(/<tr>([\s\S]*?)<\/tr>/g)].map(m => m[1].match(/<td [^>]*>[\s\S]*?<\/td>/g) || []);
      const col = rows[0].findIndex(c => c.includes('>下钻题<'));
      if (col < 0 || rows.some(r => r.length !== rows[0].length)) return table;
      const half = Number(rows[0][col].match(/width="(\d+)"/)[1]) / 2;
      const columns = '<col width="' + half + '">';
      let index = 0, row = 0;
      return table.replace(/<col width="\d+">/g, c => index++ === col ? columns + columns : c)
        .replace(/<tr>[\s\S]*?<\/tr>/g, () => {
          const cells = rows[row++];
          const full = cells[col].replace('<td ', '<td colspan="2" ');
          const tag = full.slice(0, full.indexOf('>') + 1);
          const parts = full.slice(tag.length, -5).split(/(<div class="nps-chart-pair"[^>]*>[\s\S]*?<\/div><\/div>)/g);
          const bands = [];
          parts.forEach((chunk, i) => {
            if (!chunk) return;
            if (!(i % 2)) { bands.push(tag + chunk + '</td>'); return; }
            const charts = [...chunk.matchAll(/<div style="[^"]*">([\s\S]*?)<\/div>/g)];
            bands.push(charts.map(m => '<td width="' + half + '" style="vertical-align:top">' + m[1] + '</td>').join(''));
          });
          if (!bands.length) bands.push(full);
          const span = c => bands.length > 1 ? c.replace('<td ', '<td rowspan="' + bands.length + '" ') : c;
          const first = cells.map((c, i) => i === col ? bands[0] : span(c)).join('');
          return [first, ...bands.slice(1)].map(c => '<tr>' + c + '</tr>').join('');
        });
    });
  }
  function formatCharts(cells, platform, id, cols, deep) {
    const prefs = deep.chartPrefs || {};
    return cells.map((html, i) => {
      const seen = new Map();
      const rendered = html.replace(/<!--nps-chart-->([\s\S]*?)<!--nps-end-->/g, (_, block) => {
        const label = block.match(/alt="([^"]*)"/)[1];
        const n = seen.get(label) || 0;
        seen.set(label, n + 1);
        const key = encodeURIComponent(JSON.stringify([platform, id, cols[i][0], label, n]));
        const pref = prefs[key] || {};
        if (pref.hidden) return '';
        const scale = [60, 80, 100].includes(pref.scale) ? pref.scale : 100;
        const title = String(pref.caption || '').trim().slice(0, 120);
        if (title) block = block.replace(/alt="[^"]*"/, () => 'alt="' + esc(title) + '"').replace(/(<span[^>]*>)[^<]*(<\/span>)/, (m, a, z) => a + esc(title) + z);
        return block.replace(/ (width|height)="(\d+)"/g, (m, dim, size) => ' ' + dim + '="' + Math.round(size * scale / 100) + '"')
          .replace('<img ', '<img data-chart-id="' + esc(key) + '" data-scale="' + scale + '" ');
      }).replace(/<!--nps-pair-->([\s\S]*?)<!--nps-pair-end-->/g, (m, content) => renderPair(content));
      return rendered;
    });
  }

  // D 题：黄底题号、红（负向）/ 绿（正向）表头、Base、各原因提及率；每列最高的三项加底色
  // vs = 新品牌名时改画同期对比：左客户平台、右新品牌，GAP = 客户平台 − 新品牌
  function drillImage(d, brand, periods, vs) {
    const items = (d.items || []).filter((i) => i.prev != null || i.curr != null);
    if (!items.length) return null;
    const both = !!vs || (items.some((i) => i.prev != null) && items.some((i) => i.curr != null));
    const neg = d.polarity === 'negative' || d.concern, fill = neg ? '#D9382F' : '#2EA01F', light = neg ? '#FBC0BD' : '#C9F2C4';
    const W = both ? [862, 118, 118, 180] : [1221, 57], X = starts(W), width = sum(W) + 2;
    const probe = sheet(1, 1).g;
    const who = d.initiated ? (d.initiated === '发起' ? ['（已发起售后）', ' (initiated)'] : ['（未发起售后）', ' (not initiated)']) : ['', ''];
    const ask = d.ask && d.ask.qid && d.style !== 'multiple' ? d.ask : null;
    const en = (d.topic_en || '').replace(/\s*drill down.*$/i, '');
    const zh = (d.topic_zh || '').replace(/(?:细分分析|明细分析|详情分析|详情)?\s*[-—]+\s*(?:正向|正面|负向|负面|结果为阳性).*$/, '');
    const title = [en ? en + ' drill down - ' + (neg ? 'negative' : 'positive') + who[1] : '', zh + '下钻分析 - ' + (neg ? '负向' : '正向') + who[0],
      ask ? 'Matrix Single Choice, ask if ' + ask.qid + '= ' + ask.codes : '', ask ? '矩阵单选题，询问' + ask.qid + '是否等于' + ask.codes + (ask.label ? '（' + ask.label + '）' : '') : ''].filter(Boolean);
    if (d.style === 'multiple') title.push('Multiple choice / 多选题');
    const texts = items.map((i) => {
      const src = i.label_src && i.label_src !== i.label ? wrap(probe, i.label_src, W[0] - 10, 16) : [];
      return src.concat(wrap(probe, i.label, W[0] - 10, 16));
    });
    const heights = texts.map((t) => t.length * 20 + 4), headH = title.length * 20 + 8;
    const { el, g } = sheet(width, 26 + headH + 26 + 44 + sum(heights) + 2);
    const white = { color: '#fff', fill };
    cell(g, 0, 0, W[0], 26, d.qid, { align: 'left', fill: '#FFF24D' });
    W.slice(1).forEach((w, i) => box(g, X[i + 1], 0, w, 26));
    cell(g, 0, 26, W[0], headH, title, Object.assign({ align: 'left' }, white));
    const mine = brandName(brand), other = brandName(vs || '');
    (vs ? [mine, other, ['GAP', mine + '-' + other]] : both ? [mine, mine, ['GAP', periods[1] + '-' + periods[0]]] : [mine]).forEach((t, i) => cell(g, X[i + 1], 26, W[i + 1], headH, t, white));
    let y = 26 + headH;
    box(g, 0, y, W[0], 26, fill);
    (vs ? [periods[1], periods[1], ''] : both ? [periods[0], periods[1], ''] : [periods[1]]).forEach((t, i) => cell(g, X[i + 1], y, W[i + 1], 26, t, white));
    y += 26;
    cell(g, 0, y, W[0], 44, ['Base: Answered Base', '样本量：本题实际回答人数'], { align: 'left', color: DIM });
    (vs ? [d.n_curr, d.n_prev, null] : both ? [d.n_prev, d.n_curr, null] : [d.n_curr]).forEach((v, i) => cell(g, X[i + 1], y, W[i + 1], 44, raw(v), { color: DIM }));
    y += 44;
    const third = (key) => items.map((i) => i[key]).filter((v) => v != null).sort((p1, p2) => p2 - p1)[2];
    const keys = vs ? ['curr', 'prev'] : both ? ['prev', 'curr'] : ['curr'];
    const max = peak(items.map((i) => (i.prev == null || i.curr == null ? null : i.curr - i.prev)));
    items.forEach((item, k) => {
      const h = heights[k];
      cell(g, 0, y, W[0], h, texts[k], { align: 'left' });
      keys.forEach((key, i) => {
        const mark = third(key), v = item[key];
        cell(g, X[i + 1], y, W[i + 1], h, raw(v), { size: 19, fill: v != null && mark != null && v >= mark ? light : '' });
      });
      if (both) bar(g, item.prev == null || item.curr == null ? null : item.curr - item.prev, max, X[3], y, W[3], h, { flip: neg, align: 'right', size: 19 });
      y += h;
    });
    const code = drillQid(d.qid);
    const reason = d.concern ? (/7b$/i.test(code) ? '支付顾虑来源' : '支付顾虑') : neg ? '低分原因' : '高分原因';
    const scope = d.experience || (/^D2_1[ab]$/i.test(code) && d.style === 'multiple' ? '多选' : '') || (d.initiated === '发起' ? '已发起售后' : d.initiated === '未发起' ? '未发起售后' : '');
    return { el, alt: code + '｜' + reason + (scope ? ' · ' + scope : '') };
  }

  // 分人群：Score（两期、趋势线、Gap）、User base、Contribution Rate
  function segmentImage(t, brand, periods) {
    const rows = t.rows || [];
    if (!rows.length) return '';
    const W = [177, 247, 99, 99, 89, 177, 99, 99, 192], X = starts(W), H = 23, HEAD = '#DFE8FB';
    const { el, g } = sheet(sum(W) + 2, H * (rows.length + 4) + 2);
    box(g, 0, 0, X[2], H, HEAD); box(g, 0, H, X[2], H, HEAD);
    cell(g, X[2], 0, X[6] - X[2], H, 'Score', { fill: HEAD }); cell(g, X[6], 0, X[8] - X[6], H, 'User base', { fill: HEAD }); cell(g, X[8], 0, W[8], H, 'Contribution Rate', { fill: HEAD });
    [periods[0], periods[1], 'trendline', 'Gap(' + periods[1] + '-' + periods[0] + ')', periods[0], periods[1], periods[1]].forEach((h, i) => cell(g, X[i + 2], H, W[i + 2], H, h, { fill: HEAD }));
    cell(g, 0, H * 2, X[2], H, t.label + (t.box ? '-' + t.box : '') + ' ' + brandName(brand), { fill: '#4E81F7', color: '#fff' });
    W.slice(2).forEach((w, i) => box(g, X[i + 2], H * 2, w, H));
    const max = peak(rows.concat(t.total).map((r) => r.gap)), maxRate = peak(rows.map((r) => r.contribution));
    const line = (r, y) => {
      cell(g, X[2], y, W[2], H, raw(r.prev), { color: DIM }); cell(g, X[3], y, W[3], H, raw(r.curr), { color: DIM });
      box(g, X[4], y, W[4], H);
      const dy = r.gap > 0 ? 5 : r.gap < 0 ? -5 : 0;
      g.strokeStyle = '#5B8DEF'; g.lineWidth = 1.4; g.beginPath(); g.moveTo(X[4] + 20, y + H / 2 + dy); g.lineTo(X[4] + W[4] - 20, y + H / 2 - dy); g.stroke(); g.lineWidth = 1;
      bar(g, r.gap, max, X[5], y, W[5], H);
      cell(g, X[6], y, W[6], H, raw(r.n_prev), { color: DIM }); cell(g, X[7], y, W[7], H, raw(r.n_curr), { color: DIM });
      bar(g, r.contribution == null ? null : r.contribution, maxRate, X[8], y, W[8], H, { unit: '%' });
    };
    cell(g, 0, H * 3, X[2], H, 'Total'); line(t.total, H * 3);
    rows.forEach((r, k) => {
      const y = H * (k + 4);
      if (!k || rows[k - 1].group !== r.group) {
        const next = rows.findIndex((x, i) => i > k && x.group !== r.group);
        cell(g, 0, y, W[0], H * ((next < 0 ? rows.length : next) - k), r.group);
      }
      cell(g, X[1], y, W[1], H, r.label, { align: 'left' }); line(r, y);
    });
    return toImg(el, [showQid(t.qid), t.label].filter(Boolean).join(' ') + '｜分人群', 143);
  }

  // 新品牌同期对比 · 分人群：两个平台的得分、差值和样本量
  function segmentVsImage(t, mine, other, period) {
    const rows = t.rows || [];
    if (!rows.length) return '';
    const W = [190, 290, 150, 150, 220, 140, 140], X = starts(W), H = 25, HEAD = '#DFE8FB';
    const { el, g } = sheet(sum(W) + 2, H * (rows.length + 4) + 2);
    cell(g, 0, 0, X[7], H, [showQid(t.qid), t.label].filter(Boolean).join(' '), { align: 'left', fill: HEAD });
    cell(g, 0, H, W[0], H * 2, '分群维度', { fill: HEAD }); cell(g, X[1], H, W[1], H * 2, '人群', { fill: HEAD });
    cell(g, X[2], H, X[5] - X[2], H, period + ' Score', { fill: HEAD }); cell(g, X[5], H, X[7] - X[5], H, period + ' User base', { fill: HEAD });
    [other, mine, 'Gap(' + mine + '-' + other + ')', other, mine].forEach((h, i) => cell(g, X[i + 2], H * 2, W[i + 2], H, h, { fill: HEAD }));
    const max = peak(rows.concat(t.total).map((r) => r.gap));
    const line = (r, y) => {
      [r.prev, r.curr].forEach((v, i) => cell(g, X[i + 2], y, W[i + 2], H, raw(v)));
      bar(g, r.gap, max, X[4], y, W[4], H);
      [r.n_prev, r.n_curr].forEach((v, i) => cell(g, X[i + 5], y, W[i + 5], H, raw(v), { color: DIM }));
    };
    cell(g, 0, H * 3, X[2], H, 'Total'); line(t.total, H * 3);
    rows.forEach((r, k) => {
      const y = H * (k + 4);
      if (!k || rows[k - 1].group !== r.group) {
        const next = rows.findIndex((x, i) => i > k && x.group !== r.group);
        cell(g, 0, y, W[0], H * ((next < 0 ? rows.length : next) - k), r.group);
      }
      cell(g, X[1], y, W[1], H, r.label, { align: 'left' }); line(r, y);
    });
    return toImg(el, [showQid(t.qid), t.label].filter(Boolean).join(' ') + '｜分人群', 143);
  }
  // 新品牌同期对比 · 细分指标
  function subVsImage(items, name, mine, other, period, marked) {
    if (!items.length) return '';
    const W = [110, 560, 180, 180, 250], X = starts(W), H = 28, HEAD = '#DFE8FB';
    const { el, g } = sheet(sum(W) + 2, H * (items.length + 1) + 2);
    ['题号', '指标', mine + ' ' + period, other + ' ' + period, 'Gap(' + mine + '-' + other + ')'].forEach((t, i) => cell(g, X[i], 0, W[i], H, t, { fill: HEAD }));
    const max = peak(items.map((i) => i.gap));
    items.forEach((i, k) => {
      const y = H * (k + 1), fill = marked.has(i.qid) ? '#EAF6FD' : '';
      cell(g, 0, y, W[0], H, showQid(i.qid), { fill }); cell(g, X[1], y, W[1], H, i.label, { fill, align: 'left' });
      cell(g, X[2], y, W[2], H, raw(i.mine), { fill }); cell(g, X[3], y, W[3], H, raw(i.other), { fill });
      bar(g, i.gap, max, X[4], y, W[4], H);
    });
    return toImg(el, name + '｜细分指标', 93);
  }

  // 细分指标：粉色品牌行、两期、GAP；浅蓝行 = 关键指标（日本）或本行列出的指标
  function subImage(items, name, brand, periods, marked) {
    if (!items.length) return '';
    const W = [199, 99, 525, 120, 168, 167], X = starts(W), H = 26, PINK = '#FDDCEF';
    const { el, g } = sheet(sum(W) + 2, H + 42 + H * items.length + 2);
    [0, 1, 2].forEach((i) => { box(g, X[i], 0, W[i], H, PINK); box(g, X[i], H, W[i], 42); });
    cell(g, X[3], 0, X[6] - X[3], H, brand, { fill: PINK });
    [wave(periods[0]), wave(periods[1]) + '(当期)', ['GAP', wave(periods[1]) + '-' + wave(periods[0])]].forEach((t, i) => cell(g, X[i + 3], H, W[i + 3], 42, t));
    cell(g, 0, H + 42, W[0], H * items.length, name);
    const max = peak(items.map((i) => i.gap));
    items.forEach((i, k) => {
      const y = H + 42 + H * k, fill = marked.has(i.qid) ? '#EAF6FD' : '';
      cell(g, X[1], y, W[1], H, showQid(i.qid), { fill }); cell(g, X[2], y, W[2], H, i.label, { fill, align: 'left' });
      cell(g, X[3], y, W[3], H, raw(i.prev), { fill }); cell(g, X[4], y, W[4], H, raw(i.curr), { fill });
      bar(g, i.gap, max, X[5], y, W[5], H);
    });
    return toImg(el, name + '｜细分指标', 93);
  }

  // 主品牌与各竞品的差值：左半本期差值，右半两期差值的变化
  function gapImage(items, name, client, periods, marked) {
    const now = uniq([].concat(...items.map((i) => Object.keys(i.now))), (x) => x), move = now.filter((x) => items.some((i) => i.move[x] != null));
    if (!now.length) return '';
    const n = now.length + move.length, each = Math.max(96, Math.floor(1230 / n)), W = [76, 386].concat(Array(n).fill(each)), X = starts(W), H = 24, PINK = '#FDDCEF';
    const { el, g } = sheet(sum(W) + 2, H * (items.length + 2) + 2);
    [0, 1].forEach((i) => { box(g, X[i], 0, W[i], H, PINK); box(g, X[i], H, W[i], H); });
    const mine = brandName(client), mid = 2 + now.length;
    cell(g, X[2], 0, X[mid] - X[2], H, 'Gap：' + mine + ' - Competitor (' + periods[1] + ') 当期', { fill: PINK });
    if (move.length) cell(g, X[mid], 0, X[mid + move.length] - X[mid], H, 'Gap：' + mine + ' - Competitor （' + periods[1] + ' - ' + periods[0] + '）', { fill: PINK });
    now.concat(move).forEach((t, i) => cell(g, X[i + 2], H, each, H, 'w/ ' + t));
    const top = [peak([].concat(...items.map((i) => Object.values(i.now)))), peak([].concat(...items.map((i) => Object.values(i.move))))];
    items.forEach((i, k) => {
      const y = H * (k + 2), fill = marked.has(i.qid) ? '#EAF6FD' : '';
      cell(g, 0, y, W[0], H, showQid(i.qid), { fill }); cell(g, X[1], y, W[1], H, i.label, { fill, align: 'left' });
      now.forEach((t, c) => bar(g, i.now[t], top[0], X[c + 2], y, each, H));
      move.forEach((t, c) => bar(g, i.move[t], top[1], X[c + mid], y, each, H));
    });
    return toImg(el, name + '｜' + periods[1] + ' 品牌差值及波次变化', 120);
  }

  // ---------- 七列 ----------
  function periodsOf(platform, row) {
    const own = String((row && row.period) || '').split(/\s*→\s*/);
    if (row && row.horizon === 'long' && own.length === 2) return own;
    const n = (platform && platform.nps) || {};
    return [n.prev_period || '上期', n.curr_period || '本期'];
  }
  function byModule(rows) {
    const out = [];
    (rows || []).forEach((r) => {
      const hit = !r.manual && out.find((m) => m.name === r.dimension && m.horizon === (r.horizon || 'current') && m.period === (r.horizon === 'long' ? r.period : ''));
      if (hit) hit.rows.push(r);
      else out.push({ name: r.dimension, horizon: r.horizon || 'current', period: r.horizon === 'long' ? r.period : '', rows: [r] });
    });
    const rank = (m) => { const i = ORDER.indexOf(m.name); return (m.horizon === 'long' ? 100 : 0) + (i < 0 ? 50 : i); };
    return out.map((m, i) => [m, i]).sort((x, y) => rank(x[0]) - rank(y[0]) || x[1] - y[1]).map((x) => x[0]);
  }
  const uniq = (list, key) => { const seen = new Set(); return list.filter((x) => { const k = key(x); if (seen.has(k)) return false; seen.add(k); return true; }); };
  const qidOrder = (x, y) => String(x.qid).localeCompare(String(y.qid), 'en', { numeric: true });
  const gather = (m, key) => uniq([].concat(...m.rows.map((r) => (isEmpty(r.columns[key]) ? [] : r.columns[key]))), textOf);

  function performanceCell(m, periods, japan) {
    const picked = new Set([].concat(...m.rows.map((r) => r.qids || [])));
    const items = uniq([].concat(...m.rows.map((r) => r.sub_metric_items || [])), (i) => i.qid).filter((i) => picked.has(i.qid)).sort(qidOrder);
    const head = p(b(m.name + (m.horizon === 'long' ? '（长线）' : '')));
    if (!items.length) return head + gather(m, 'performance').map((x) => p(segs(x))).join('');
    return head + items.map((i) => {
      const name = [showQid(i.qid), i.label].filter(Boolean).join(' ');
      const gap = i.gap == null ? (i.curr == null || i.prev == null ? null : i.curr - i.prev) : i.gap;
      return p((!japan || JP_KEY.has(i.qid) ? b(name) : esc(name)) + '<br>' + esc(periods[0] + ' ' + num(i.prev) + ' → ' + periods[1] + ' ' + num(i.curr) + ' ｜ ')
        + (gap == null ? '—' : span(signed(gap) + ' pt', tone(gap))));
    }).join(BLANK);
  }
  const markedOf = (m, japan) => (japan ? JP_KEY : new Set([].concat(...m.rows.map((r) => r.qids || []))));
  function attributionCell(m, platform, periods, japan, showPeers) {
    const signs = new Set(m.rows.map((r) => r.sign));
    const gaps = [];
    const peer = [];
    const body = m.rows.map((r) => {
      let inPeer = false;
      return (r.columns.attribution || []).map((para, i) => {
      const text = textOf(para);
      if (text === '与竞品对比') inPeer = true;
      if (inPeer) { peer.push(p(segs(para))); return ''; }
      if (/^与竞品差距[：:]/.test(text)) { gaps.push(...text.replace(/^与竞品差距[：:]/, '').split('；')); return ''; }
      if (i) return p(segs(para));
      return p((signs.size > 1 && r.sign !== 'flat' ? span(r.sign === 'up' ? '上升  ' : '下降  ', r.sign) : '') + b(tidy(text)));
      }).join('');
    }).join(BLANK);
    if (showPeers === false) return body;
    const versus = uniq(gaps.map((x) => x.trim()).filter(Boolean), (x) => x);
    return body + (peer.length ? BLANK + peer.join('') : '') + (versus.length ? BLANK + p(b('与竞品对比')) + versus.map((x) => {
      const hit = x.match(/^(VS .+?)\s*差距(.*)$/);
      return hit ? p(b(hit[1]) + '<br>' + esc('差距' + tidy(hit[2]))) : p(esc(tidy(x)));
    }).join('') : '') + gapImage(uniq([].concat(...m.rows.map((r) => r.gap_table || [])), (i) => i.qid).sort(qidOrder), m.name, platform.platform, periods, markedOf(m, japan));
  }
  function segmentCell(m, platform, periods) {
    const text = gather(m, 'segment').map((para) => {
      const first = textOf(para.slice(0, 1));
      return p(/[：:]\s*$/.test(first) && !para[0].style ? b(first) + segs(para.slice(1)) : segs(para));
    }).join('');
    const charts = uniq([].concat(...m.rows.map((r) => r.segment_tables || [])), (t) => t.qid);
    if (charts.length && charts.every(t => 'focus_note' in t)) {
      return charts.map(t => (t.focus_note ? p(esc(t.focus_note)) : '') +
        segmentImage(t, platform.platform, periods)).join('');
    }
    return text + charts.map((t) => segmentImage(t, platform.platform, periods)).join('');
  }
  function subCell(m, platform, periods, japan) {
    const picked = new Set([].concat(...m.rows.map((r) => r.qids || [])));
    const items = uniq([].concat(...m.rows.map((r) => r.sub_metric_items || [])), (i) => i.qid).sort(qidOrder);
    const rest = items.filter((i) => !picked.has(i.qid) && (i.gap != null || i.status === 'new'));
    // 平行题会重名，重名时带上题号
    const nameOf = (i) => (items.filter((x) => x.label === i.label).length > 1 ? showQid(i.qid) + ' ' : '') + i.label;
    const words = rest.map((i) => (i.status === 'new' ? esc(nameOf(i) + ' ' + num(i.curr) + '（本期新增）') : i.status === 'flat' ? esc(nameOf(i) + '基本持平')
      : esc(nameOf(i) + (i.gap > 0 ? '提高 ' : '下降 ')) + span(Math.abs(i.gap).toFixed(1) + ' pt', tone(i.gap))));
    if (m.rows.every(r => 'sub_note' in r)) {
      const notes = [...new Set(m.rows.map(r => r.sub_note).filter(Boolean))];
      return notes.map(n => p(esc(n))).join('') + subImage(items, m.name, platform.platform, periods, markedOf(m, japan));
    }
    return (words.length ? p(words.join('，') + '。') : '') + subImage(items, m.name, platform.platform, periods, markedOf(m, japan));
  }
  // 图里已有数字，文字只说哪些原因提及更多 / 更少，不写百分比
  function drillText(d) {
    if ('focus_note' in d) return d.focus_note ? p(esc(d.focus_note)) : '';
    const concern = d.concern;
    const title = concern ? (/7b$/i.test(d.qid) ? '支付顾虑来源' : '支付顾虑') : (d.topic_zh || d.topic_en || '').replace(/(?:细分分析|明细分析|详情分析|详情)?\s*[-—]+\s*(?:正向|正面|负向|负面|结果为阳性).*$/, '') + (d.polarity === 'negative' ? '低分原因' : '高分原因');
    const name = p(b(drillQid(d.qid) + ' ' + title + (d.initiated ? '（' + (d.initiated === '发起' ? '已发起售后' : '未发起售后') + '）' : '')));
    if (d.note) return name + p(esc(d.note));
    const short = (i) => String(i.label || '').replace(/[。.]\s*$/, '');
    const ranked = (d.items || []).filter((i) => i.curr != null).sort((x, y) => y.curr - x.curr);
    if (!ranked.length) return '';
    const lines = ['提及较多：' + ranked.slice(0, 2).map(short).join('；') + '。'];
    const moved = ranked.filter((i) => i.prev != null && Math.abs(i.curr - i.prev) >= 5).sort((x, y) => Math.abs(y.curr - y.prev) - Math.abs(x.curr - x.prev))[0];
    if (moved) lines.push((moved.curr > moved.prev ? '提及增加最多：' : '提及减少最多：') + short(moved) + '。');
    return name + p(esc(lines.join('')));
  }
  function drillCell(m, platform, periods, vs) {
    // 题号有 D1-1c、D1_1d 两种写法，统一后再排，低分（c）在左、高分（d）在右
    const population = (d) => '|' + (d.initiated || '') + '|' + (d.experience || '');
    const sources = m.rows.flatMap(r => r.module_charts || r.drilldown_tables || []);
    // A display-only chart must not hide a note from the other direction.
    const tables = uniq(sources.slice().sort((x,y) => Number(!!y.focus_note) - Number(!!x.focus_note)), (d) => drillQid(d.qid) + population(d))
      .sort((x, y) => qidOrder({ qid: drillQid(x.qid) }, { qid: drillQid(y.qid) }));
    if (!tables.length) return gather(m, 'drilldown').map((x) => p(segs(x))).join('');
    // A single stem can contain both a/b and c/d. Keep each question and
    // population together. Never pair an orphan b with an unrelated c.
    const stem = (d) => {
      const code = drillQid(d.qid);
      const pair = code.replace(/[ab]$/i, ':ab').replace(/[cd]$/i, ':cd');
      return pair + population(d);
    };
    return uniq(tables.map(stem), (x) => x).map((key) => {
      const group = tables.filter((d) => stem(d) === key)
        .sort((a, b) => Number(a.polarity === 'positive') - Number(b.polarity === 'positive'));
      const images = group.map((d) => drillImage(d, platform.platform, periods, vs)).filter(Boolean);
      return group.map(drillText).join('') + (images.length === 2 ? chartPair(images) : images.map((x) => toImg(x.el, x.alt, 240)).join(''));
    }).join('');
  }
  const policyCell = (m) => gather(m, 'policy').map((para) => p(para.map((s) => (s.url || s.style ? segs([s]) : span(tidy(s.text), 'ref'))).join(''))).join(BLANK);
  function quoteMarkup(value, gist, sign) {
    const safe = esc(value);
    if (!gist || !['up', 'down'].includes(sign)) return safe;
    const positive = /退款很快|退款到账快|配送准时|准时送达|退换货方便|退货方便|发货速度快|配送速度快|商品与描述一致|操作方便/g;
    const negative = /退款太慢|配送延误|延迟送达|配送速度慢|发货速度慢|退货麻烦|商品与描述不符|客服不回复/g;
    const terms = value.match(sign === 'up' ? positive : negative) || [];
    const term = terms.find(t => gist.includes(t));
    if (!term || /不再|并非|没有|未曾|希望|并不|不是|从不|谈不上|不能|并未|不算/.test(value + gist)) return safe;
    return safe.replace(term, span(term, sign));
  }
  function quotesCell(m, mark = false) {
    if (isEmpty(gather(m, 'quotes'))) return '';
    return m.rows.filter((r) => !isEmpty(r.columns.quotes)).map((r) => {
      const paras = r.columns.quotes.filter(line => !/^对应指标(?:\s|[：:])/.test(textOf(line)));
      const renderQuote = line => mark ? quoteMarkup(textOf(line), r.quote_summary, r.sign) : esc(textOf(line));
      if (paras.some(line => /^原声要点/.test(textOf(line)))) {
        return paras.map(line => p(/^原声要点/.test(textOf(line)) ? b(textOf(line)) : renderQuote(line))).join(BLANK);
      }
      const gist = r.quote_summary && textOf(paras[0]).trim() === String(r.quote_summary).trim() ? textOf(paras.shift()) : '';
      return (gist ? p(b('原声要点  ' + gist)) : '') + paras.map((x) => p(renderQuote(x))).join(BLANK);
    }).join(BLANK);
  }
  function brandCells(platform, deep) {
    const modules = byModule(platform.rows);
    if (!modules.length) return null;
    const japan = !!deep.jp_26q3;
    const cases = !deep.jp_26q3 && (platform.rows || []).some((r) => !isEmpty(r.columns.case));
    const cols = cases ? COLS.concat([['case', 'Good case', 160]]) : COLS;
    return { cols, ids: modules.map((m) => m.rows[0].group_id), cells: modules.map((m) => {
      const t = periodsOf(platform, m.rows[0]);
      return formatCharts([performanceCell(m, t, japan), attributionCell(m, platform, t, japan, deep.showPeers), segmentCell(m, platform, t), subCell(m, platform, t, japan), drillCell(m, platform, t), policyCell(m), quotesCell(m, deep.highlightQuotes)]
        .concat(cases ? [gather(m, 'case').map((x) => p(segs(x))).join('')] : []), platform.platform, m.rows[0].group_id, cols, deep);
    }) };
  }
  function brandTable(platform, deep) {
    const t = brandCells(platform, deep);
    const other = (platform.other_comparisons || []).map((part) =>
      p(b(part.dimension)) + part.paragraphs.map((line) => p(segs(line))).join('')).join('');
    return (t ? table(t.cols.map((c) => c[1]), t.cols.map((c) => c[2]), t.cells) : '')
      + (platform.scope_notes || []).map((line) => p(span(line, 'ref'))).join('')
      + (other ? p(b('与竞品对比')) + other : '');
  }

  // ---------- 新品牌：上期没有数据，和客户平台比同期水平，每个品牌单独一章 ----------
  function newBrandRow(row, block, deep) {
    const mine = brandName(block.client), other = brandName(block.platform), period = block.period;
    const japan = !!deep.jp_26q3;
    const m = { name: row.dimension, rows: [row] };
    const marked = markedOf(m, japan), picked = new Set(row.qids);
    const performance = p(b(row.dimension)) + row.items.filter((i) => picked.has(i.qid)).map((i) => {
      const name = [showQid(i.qid), i.label].filter(Boolean).join(' ');
      return p((!japan || JP_KEY.has(i.qid) ? b(name) : esc(name)) + '<br>' + esc(period + ' ' + other + ' ' + num(i.other) + ' ｜ ' + mine + ' ' + num(i.mine))
        + '<br>' + esc('差值（' + mine + ' − ' + other + '） ') + span(signed(i.gap) + ' pt', tone(i.gap)));
    }).join(BLANK);
    const said = (key) => gather(m, key).map((x) => p(segs(x))).join('');
    return formatCharts([performance, said('attribution'), said('segment') + row.segment_tables.map((t) => segmentVsImage(t, mine, other, period)).join(''),
      said('sub_metrics') + subVsImage(row.items, row.dimension, mine, other, period, marked),
      drillCell(m, { platform: block.client }, [period, period], block.platform), policyCell(m), quotesCell(m)], block.platform, row.group_id, COLS, deep);
  }
  function newBrandChapter(block, deep) {
    const mine = brandName(block.client), other = brandName(block.platform), nps = block.nps;
    const list = (items, word) => items.slice(0, 5).map((i) => esc(i.label + '（' + word + ' ' + Math.abs(i.gap).toFixed(1) + ' pt）')).join('、') + (items.length > 5 ? esc(' 等 ' + items.length + ' 项') : '');
    let html = '<h2>' + esc(block.platform + (block.first ? '（新品牌）' : '（上期无数据）')) + '</h2>';
    if (nps) {
      html += p(b(block.period + ' ' + other + ' NPS ' + num(nps.other) + '，' + mine + ' NPS ' + num(nps.mine) + '，差值（' + mine + ' − ' + other + '） ') + span(signed(nps.gap) + ' pt', tone(nps.gap)) + b('。'));
    }
    html += p(span('上期没有 ' + other + ' 的数据，这里只和 ' + mine + ' 比 ' + block.period + ' 同期。', 'ref'));
    const points = (block.lead.length ? '<li>' + b(other + ' 的优势  ') + list(block.lead, '领先') + '</li>' : '') + (block.lag.length ? '<li>' + b(other + ' 的短板  ') + list(block.lag, '落后') + '</li>' : '');
    html += points ? '<ul>' + points + '</ul>' : p(esc('各项指标与 ' + mine + ' 接近。'));
    return html + (block.rows.length ? table(COLS.map((c) => c[1]), COLS.map((c) => c[2]), block.rows.map((row) => newBrandRow(row, block, deep))) : '');
  }
  // 导出 Word 用：大表每格里的小图，按平台、行、列对应；图注和缩放跟随单张图片
  function images(deep) {
    const out = [];
    const take = (platform, id, cols, cells) => cells.forEach((inner, i) => {
      if (!/<img /.test(inner)) return;
      const doc = new DOMParser().parseFromString(inner, 'text/html');
      const toData = (el) => ({ showCaption: Boolean(el.parentElement.nextElementSibling?.getAttribute('style')?.includes('margin:3px')), png: el.getAttribute('src'), alt: el.getAttribute('alt') || '', scale: Number(el.dataset.scale) || 100 });
      doc.querySelectorAll('img').forEach((el) => {
        const pair = el.closest('.nps-chart-pair');
        if (pair && pair.querySelector('img') !== el) return;
        const group = pair ? [...pair.querySelectorAll('img')] : [el];
        out.push({ platform, group_id: id, column: cols[i][0], pair: group.length === 2, images: group.map(toData) });
      });
    });
    (deep.platforms || []).forEach((x) => { const t = brandCells(x, deep); if (t) t.cells.forEach((cells, k) => take(x.platform, t.ids[k], t.cols, cells)); });
    (deep.new_brands || []).forEach((x) => x.rows.forEach((row) => take(x.platform, row.group_id, COLS, newBrandRow(row, x, deep))));
    return out;
  }
  const newBrands = (deep) => (deep.new_brands || []).map((x) => newBrandChapter(x, deep)).join('');

  // ---------- 品牌总结：NPS 一句 + 各指标圆点，用页面上改过的稿 ----------
  // 与 report_focus.UNCERTAIN 一致：推断和防御性措辞不进客户稿
  const HEDGED = /(?<!尽)可能(?!性)|或许|大概|似乎|疑似|推测|猜测|有望|或将|有助于|不排除|按常理|(?:带动|导致|推动|拉动|促使|使得)[^。；]{0,16}(?:评分|指标|分数|NPS|满意度)|待核|待复核|待验证|待观察|需(?:要)?进一步|(?:有待|仍需|尚需|还需|建议|另行|分别)(?:进一步|另行|分别|结合)?(?:核实|验证|确认|核查|核对)|(?:暂缺|暂无|尚无|尚缺|缺少|缺乏)(?:直接|可核对的?|的)?(?:依据|证据|材料|解释)|证据不足|不足以(?:证明|说明|解释|判断|支撑)|不能(?:直接|单独)?(?:推断|证明|判断因果)|尚(?:不|未)(?:能)?(?:判断|确定|证实|证明|确认|核实|一致|明确)|仅供|仅作|仅能说明|只能作|供核对|缺少受访者实际接触|未能核实|未经核实|未见(?:直指|本国|与指标|可概括|平台级)|同期材料|线索|本地模型提示/;
  function brandSummary(brief, platform) {
    const nps = (platform && platform.nps) || {};
    const lines = ((brief && brief.rich) || []).filter((l) => l && l.segments);
    const headline = lines.find((l) => l.kind === 'headline');
    let html = '';
    if (nps.prev != null && nps.curr != null) {
      const gap = nps.gap == null ? nps.curr - nps.prev : nps.gap;
      const said = headline ? textOf(headline.segments) : '';
      const tail = !platform.findings && /NPS/.test(said) && said.indexOf('，') > 0 ? said.slice(said.indexOf('，') + 1) : '';
      html += p(b((nps.curr_period || '本期') + ' ' + platform.platform + ' NPS ' + (Math.abs(gap) < 0.05 ? '持平于 ' + num(nps.curr) : '由 ' + num(nps.prev) + (gap > 0 ? ' 升至 ' : ' 降至 ') + num(nps.curr)) + '（')
        + span(signed(gap) + ' pt', tone(gap)) + b('）') + (tail ? b('，') + esc(tidy(tail)) : b('。')));
    } else if (headline) html += p(segs(headline.segments));
    if (platform && Array.isArray(platform.findings)) {
      return html + platform.findings.map((group) => p(b(group.title)) + '<ul>' + group.items.map((item) =>
        '<li>' + b(item.title) + (item.text ? '。' + esc(tidy(item.text)) : ' ' + span(signed(item.gap) + ' pt', tone(item.gap))) + '</li>').join('') + '</ul>').join('');
    }
    const groups = lines.filter((l) => l.kind !== 'headline' && l.kind !== 'title');
    const bullets = groups.map((l) => {
      if (!l.manual && !l.added && !l.review_status &&
          HEDGED.test(l.claim || '')) return '';
      const cut = l.segments.findIndex((s) => s.style === 'ref' || s.style === 'link');
      const keep = (cut < 0 ? l.segments : l.segments.slice(0, cut)).filter((s) => !/^\[[+\-=−]\]\s*$/.test(s.text || ''));
      return keep.length ? '<li>' + segs(keep) + '</li>' : '';
    }).join('');
    if (bullets) html += '<ul>' + bullets + '</ul>';
    if (!html && !groups.length && brief && brief.attribution) html = p(esc(brief.attribution).replace(/\n/g, '<br>'));
    return html;
  }

  // { deep, briefs, summary, countryLabel, fieldDates, appendix } → html
  function displayOptions(deep) {
    if (deep.showPeers !== false) return deep;
    return { ...deep, gap_summary: '', new_brands: [],
      platforms: (deep.platforms || []).map(x => ({...x, other_comparisons: []})) };
  }
  function build(o) {
    const deep = displayOptions(o.deep || { platforms: [] });
    const briefs = o.briefs || [];
    const platforms = deep.platforms.map((x) => ({ platform: x, brief: briefs.find((y) => y.platform === x.platform) }));
    briefs.forEach((x) => { if (!platforms.some((y) => y.platform.platform === x.platform)) platforms.push({ platform: { platform: x.platform, rows: [] }, brief: x }); });
    const t = deep.jp_26q3 ? ['26Q1', '26Q3'] : periodsOf((platforms.find((x) => x.platform.nps) || {}).platform);
    let html = '<h1>' + esc((o.countryLabel || deep.country_label || '') + ' NPS 归因分析（' + t[1] + ' 较 ' + t[0] + '）') + '</h1>';
    if (deep.jp_26q3) {
      const compared = (deep.new_brands || []).map((x) => x.platform).join('、');
      html += p(b('比较口径  ') + esc('已有品牌比较 26Q3 与 26Q1 的得分。' +
        (compared ? compared + ' 与 ' + deep.client + ' 比较 26Q3 同期表现。' : '') +
        (o.fieldDates ? '访问期 ' + o.fieldDates + '。' : '')));
      if (deep.data_sources && deep.data_sources.length) html += p(span('数据来源  ' + deep.data_sources.join('、'), 'ref'));
    } else {
      html += p(b('比较口径') + esc('  ' + t[1] + ' 对比 ' + t[0] + '，变化 = ' + t[1] + ' − ' + t[0] + '，单位 pt。'));
      if (o.fieldDates) html += p(span('访问期 ' + o.fieldDates, 'ref'));
    }
    if (o.summary) html += o.summary.split('\n').map(line => {
      const cut = line.indexOf('｜');
      return p(cut < 0 ? b(line) : b(line.slice(0,cut)) + '　' + esc(line.slice(cut+1)));
    }).join('');
    platforms.forEach(({ platform, brief }) => {
      html += '<h2>' + esc(platform.platform) + '</h2>' + brandSummary(brief, platform);
      if (!deep.jp_26q3 && platform.is_client && deep.gap_summary) html += p(b('与头部竞品差距  ') + esc(tidy(deep.gap_summary)));
      html += brandTable(platform, deep);
    });
    return html + newBrands(deep) + (o.appendix || '');
  }
  // 只复制大表：各品牌七列表，后面接专题、人群结构（appendix）
  function buildDeep(deep, appendix) {
    deep = displayOptions(deep);
    return (!deep.jp_26q3 && deep.gap_summary ? p(b('与头部竞品差距  ') + esc(tidy(deep.gap_summary))) : '')
      + (deep.platforms || []).filter((x) => (x.rows || []).length || (x.other_comparisons || []).length).map((x) => {
        const moves = ((x.segment_changes || {}).items || []).map((i) => '<li>' + esc(tidy(i.text)) + '</li>').join('');
        return '<h2>' + esc(x.platform) + '</h2>' + (deep.jp_26q3 ? brandSummary(null, x) : moves ? p(b('分人群 NPS 变化')) + '<ul>' + moves + '</ul>' : '') + brandTable(x, deep);
      }).join('') + newBrands(deep) + (appendix || '');
  }
  // 后端 HTML 里「专题」「人群结构变化」两段原样接在后面，表格补上列宽
  function appendixOf(backendHtml) {
    const doc = new DOMParser().parseFromString('<div>' + (backendHtml || '') + '</div>', 'text/html');
    const nodes = [...doc.body.firstChild.children];
    const start = nodes.findIndex((n) => n.tagName === 'H3' && /专题：|人群结构变化/.test(n.textContent));
    if (start < 0) return '';
    return nodes.slice(start).map((n) => {
      if (n.tagName === 'TABLE') {
        const row = n.querySelector('tr');
        const widths = row ? [...row.children].map((_, i) => (i ? 110 : 260)) : [];
        n.setAttribute('width', widths.reduce((x, y) => x + y, 0));
        n.insertAdjacentHTML('afterbegin', '<colgroup>' + widths.map((w) => '<col width="' + w + '">').join('') + '</colgroup>');
      }
      return n.tagName === 'H3' ? '<h2>' + n.innerHTML + '</h2>' : n.outerHTML;
    }).join('');
  }
  // 没有大表的旧稿：两列（平台 / 归因），同样是原生表格
  function buildTwoColumns(o) {
    return (o.summary ? p(b(o.title || '')) + p(b(o.summary)) : '')
      + table(['平台', '归因'], [130, 720], (o.briefs || []).map((x) => [p(b(x.platform)), x.html || p(esc(x.attribution).replace(/\n/g, '<br>'))]));
  }
  // 复制时去掉单元格底色（飞书会把它变成文字高亮），改由外层标记让飞书把首行设成「标题行」，灰底就是它自带的
  const native = (html) => (/id="docs-internal-guid-/.test(html) ? html
    : '<meta charset="utf-8"><b style="font-weight:normal" id="docs-internal-guid-6b1f0c52-7fff-4a3e-9d10-2f8c5e7a1b34"><div class="docs-agentic-creation-table">' + clipboardPairs(html).split(HEAD_FILL).join('') + '</div></b>');

  // Clipboard estimates, not a published Feishu limit. Split before clipboardPairs
  // expands drill-down pairs into rows with rowspan.
  function copyBatches(input, scale = 1) {
    const template = document.createElement('template');
    template.innerHTML = input.replace(/<p><br><\/p>/g, '');
    const html = n => n.outerHTML ?? n.textContent;
    const measure = n => {
      const body = html(n);
      const blocks = (body.match(/<(?:td|th|tr|table|p|li|h[1-6]|img|br|div)\b/gi) || []).length;
      const images = (body.match(/<img\b/gi) || []).length;
      return {body, blocks, images, bytes:new Blob([body]).size};
    };
    const empty = () => ({body:'', blocks:0, images:0, bytes:0});
    const fits = (a,b) => a.blocks+b.blocks <= 700*scale && a.images+b.images <= 65*scale && a.bytes+b.bytes <= 8*1024*1024*scale;
    const add = (a,b) => {
      a.body+=b.body; a.blocks+=b.blocks; a.images+=b.images; a.bytes+=b.bytes;
    };
    const sections = [];
    for (const el of template.content.children) {
      if (!sections.length || /^H[123]$/.test(el.tagName)) sections.push([]);
      sections[sections.length-1].push(el);
    }
    const batches=[];
    let batch=empty();
    function flush() { if (batch.body) batches.push(batch); batch=empty(); }
    for (const section of sections) {
      const heading = /^H[123]$/.test(section[0].tagName) ? measure(section[0]) : empty();
      const items=section.map(measure);
      const total=empty();
      items.forEach(x=>add(total,x));
      if (!fits(batch,total)) flush();
      if (fits(batch,total)) { add(batch,total); continue; }
      for (let i=0;i<section.length;i++) {
        const node=section[i], item=items[i];
        if (fits(batch,item)) { add(batch,item); continue; }
        if (node.tagName!=='TABLE' || node.rows.length<2 || node.querySelector('[rowspan],table')) {
          flush(); if (i) add(batch,heading); add(batch,item); continue;
        }
        const rows=[...node.rows];
        const shell=node.cloneNode(false);
        for (const col of node.querySelectorAll(':scope > colgroup, :scope > caption')) shell.append(col.cloneNode(true));
        shell.createTBody().append(rows[0].cloneNode(true));
        const head=measure(shell), end='</tbody></table>';
        head.body=head.body.slice(0,-end.length);
        let open=false;
        for (const row of rows.slice(1)) {
          const r=measure(row);
          if (!open) {
            const first={...head}; add(first,r);
            if (!fits(batch,first) && batch.body!==heading.body) { flush(); add(batch,heading); }
            add(batch,head); open=true;
          } else if (!fits(batch,r)) {
            batch.body+=end; flush(); add(batch,heading); add(batch,head);
          }
          add(batch,r);
        }
        batch.body+=end;
      }
    }
    flush();
    return batches;
  }
  const api = { quoteMarkup, copyBatches, images, build, buildDeep, appendixOf, buildTwoColumns, native };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.npsFeishu = api;
}(typeof window !== 'undefined' ? window : globalThis));
