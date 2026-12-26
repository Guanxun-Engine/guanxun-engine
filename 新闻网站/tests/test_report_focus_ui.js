// Run with node. No browser, network, customer files, or real clipboard.
const assert = require('node:assert/strict');
const ui = require('../static/nps_feishu.js');
const ctx = new Proxy({measureText: t => ({width: String(t).length * 9})},
  {get: (target, key) => target[key] || (() => {})});
global.document = {createElement: () => ({getContext: () => ctx, toDataURL: () => 'data:image/png;base64,AA=='})};

assert.match(ui.quoteMarkup('<退货方便>', '退货方便', 'up'), /&lt;<span.*退货方便<\/span>&gt;/);
assert.doesNotMatch(ui.quoteMarkup('不再延迟送达', '延迟送达', 'down'), /span/);
assert.doesNotMatch(ui.quoteMarkup('退款太慢', '物流延误', 'down'), /span/);
const p = text => [{text}];
const drill = (qid, polarity, focus_note) => ({qid, polarity, focus_note,
  topic_zh:'配送', items:[{label:'准时性',curr:25,prev:20}]});
const row = {
  dimension:'物流', sign:'down', group_id:'test', qids:['A1'],
  columns:{performance:[p('准时性下降')], attribution:[p('延迟送达反馈增加。'),p('与竞品对比'),p('VS 乙')],
    segment:[], policy:[], drilldown:[], sub_metrics:[], quotes:[p('原声要点  延迟送达'),p('经常延迟送达')]},
  quote_summary:'延迟送达', drilldown_tables:[drill('D1_1c','negative','延迟送达提及增加。'),drill('D1_1d','positive','')]
};
const data = {platforms:[{platform:'甲',rows:[row]}]};
const html = ui.buildDeep(data,'');
assert.match(html,/VS 乙/);
assert.equal((html.match(/<img /g)||[]).length,2);
assert.match(html,/nps-chart-pair/);
assert.match(html,/延迟送达提及增加/);
assert.doesNotMatch(html,/提及较多/);
assert.ok(html.indexOf('低分原因') < html.indexOf('高分原因'));
const hide = ui.buildDeep({...data,showPeers:false,highlightQuotes:true},'');
assert.doesNotMatch(hide,/VS 乙/);
assert.match(hide,/#D83931[^>]*>延迟送达/);
assert.equal(ui.buildDeep(data,''),html);
row.drilldown_tables.pop();
assert.match(ui.buildDeep(data,''),/>D1_1c[^<]*低分原因</);
console.log('Report UI checks passed');
