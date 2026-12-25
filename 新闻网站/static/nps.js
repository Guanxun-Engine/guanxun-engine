window.bindAnomalyModule = function bindAnomalyModule() {
  const section = document.getElementById('user-anomaly-section');
  if (!section) return;
  const $ = (id) => document.getElementById(id);
  const countrySelect = $('anomaly-country');
  const LAST_COUNTRY_KEY = 'anomalyLastCountry';
  const RICH = {
    bold: 'font-weight:700',
    up: 'font-weight:700;color:#16a34a',
    down: 'font-weight:700;color:#dc2626',
    flat: 'font-weight:700',
    ref: 'font-style:italic;color:#667085',
    link: 'font-style:italic;color:#2563eb;text-decoration:underline',
    title: 'font-weight:700;color:#1d4ed8;text-decoration:underline',
  };
  const STATUS = {
    direct: ['同期事件有报道', 'ev-direct', 'Event reported in period'],
    indirect: ['间接解释·范围待核', 'ev-indirect', 'Indirect evidence'],
    contradict: ['存在相反证据', 'ev-contradict', 'Conflicting evidence'],
    missing: ['尚缺依据', 'ev-missing', 'Evidence missing'],
    pending: ['待核实', 'ev-pending', 'Needs review'],
    manual: ['人工补充', 'ev-direct', 'Added manually'],
  };
  // 纯文本（复制的文字版）与后端 platform_attribution.BULLET 一致
  const BULLET = '• ';
  let currentRun = null;
  let lastFile = null;
  let picked = new Set();
  let pickTab = 'rec';
  let currentReport = null;
  let historyArchived = false;
  let edits = {};
  let selectedKey = '';
  let exportCache = null;
  let insight = null;
  let reportAbort = null;
  let activeCrawlJobId = '';
  let crawlStopRequested = false;
  let userToggledAutoCrawl = false;
  let latestCoveragePaint = null;
  let latestCoverage = null;
  let newsInventory = null;
  let hideMissing = false;
  let drawerDrafts = {};
  let showAfterSales = false;
  let optionsDirty = false;
  let fileOptDirty = false;
  let lastFileOk = false;
  let activeStatusFilter = '';
  let hideDeleted = false;
  let pickSnapshotAtReport = '';
  let pendingNewAdd = null;
  let historyItems = [];
  let toastTimer = 0;
  let toastUndoFn = null;
  let confirmDateTimer = 0;
  let confirmDateSeq = 0;
  const quickFindState = {};

  // npsText 渲染的文字记下中英对照：渲染后再切换语言，也能换过去、换回来
  const npsTextZhEn = new Map();
  const npsTextEnZh = new Map();
  function npsText(zh, en) {
    const z = String(zh == null ? '' : zh);
    const e = String(en == null ? '' : en);
    const zKey = z.trim();
    const eKey = e.trim();
    if (zKey && eKey && zKey !== eKey && /[\u4e00-\u9fff]/.test(zKey) && !npsTextZhEn.has(zKey)) {
      npsTextZhEn.set(zKey, { zh: z, en: e });
      if (!npsTextEnZh.has(eKey)) npsTextEnZh.set(eKey, { zh: z, en: e });
    }
    return document.documentElement.lang.startsWith('en') ? en : zh;
  }

  // ---------- 英文界面：把面板、抽屉里的中文界面文字换成英文 ----------
  // 只换整段等于界面文案的文字（或下面正则认得的带数字文案），新闻、指标名、归因句这些数据保持原样；
  // 页面各处是拼字符串渲染的，用 MutationObserver 统一处理，新增界面文字时在这里补一条即可。
  const NPS_EN_EXACT = {
    '上期问卷（可选）':'Previous survey (optional)',
    '指标问卷':'Questionnaire', '题号与跳题条件':'Question IDs and routing', '选择指标问卷':'Select questionnaire',
    'AI 综合归因':'AI synthesis', '逐句核对':'Review evidence by sentence',
    '正在复制…': 'Copying…',
    '恢复已移除的图': 'Restore charts', '查看小图': 'View chart', '关闭': 'Close', '图下说明': 'Caption',
    '图片大小': 'Chart size', '标准': 'Default', '从本稿移除': 'Remove from report', '还原默认': 'Reset chart', '应用': 'Apply',
    '小图与图注': 'Chart and caption', '选择要恢复的图': 'Choose a chart to restore',
    '点击小图查看': 'Click a chart to enlarge it', '点击小图可改图注、调整大小或移除': 'Click a chart to edit its caption, resize or remove it',
    '往期参考': 'References', '仅个人库': 'Personal only', '项目精选库': 'Project library', '分享至本项目': 'Share to project',
    '选择项目文件夹': 'Choose project folder', '导入所选材料': 'Import selected files',
    '想解释什么？': 'What do you want to explain?', '按描述选指标': 'Select matching indicators',
    '撤销选取': 'Undo selection', '刷新参考': 'Refresh examples',
    '例如：TTS 物流下降，Shopee 退款改善': 'For example, slower TTS delivery and better Shopee refunds',
    '关闭面板 (Esc)': 'Close panel (Esc)', '✕ 关闭': '✕ Close', '修改总述': 'Edit summary', '（Ctrl+Enter 保存）': '(Ctrl+Enter to save)',
    '保存': 'Save', '删除这条': 'Delete', '从归因稿里去掉这一条（可随时恢复）': 'Remove this line from the draft (can be restored)',
    '“+2.2pt / -1pt” 会自动标绿 / 标红。': '“+2.2pt / -1pt” are coloured green / red automatically.',
    '问卷数据': 'Survey data', '依据诊断与补搜': 'Evidence check & search', '依据诊断': 'Evidence check',
    '可选：补充搜索词，如 退货仓、免运费（支持中文自动翻成当地语）': 'Optional extra search terms, e.g. return warehouse, free shipping (Chinese is translated to the local language)',
    '放宽时间窗（搜近 1 年，排查长线或滞后新闻）': 'Widen the window (search the past year for long-term or lagging news)',
    '查找证据': 'Find evidence', '重新查找证据': 'Search again', '修改归因句': 'Edit attribution', '归因句': 'Attribution',
    '归因句不能为空；不想保留这条，可点「删除这条」，或先「标为待核实」。': 'The attribution cannot be empty. To drop this line use “Delete”, or mark it “Needs review”.',
    '保存措辞': 'Save wording', '标为待核实': 'Mark needs review', '展开全部引用': 'Show all sources', '取消待核实': 'Unmark needs review',
    '常规筛选': 'Standard screening', '扩展筛选': 'Wider screening', '生成飞书草稿': 'Create Feishu draft',
    '交付前请复核归因、政策关联和原声出处。': 'Review attributions, policy links and quote sources before delivery.',
    '大表显示竞品对比': 'Show competitor comparison in the table', '原声重点标色': 'Highlight key phrases in quotes',
    '仅影响大表预览和飞书复制': 'Affects only the table preview and Feishu copy',
    '在归因句后加“（待核实）”，提醒交付前再确认': 'Append “(待核实)” so it is checked before delivery',
    '在归因句后加“（待核实）”，提醒交付前再确认；再点一次取消': 'Append “(待核实)” so it is checked before delivery; click again to undo',
    '恢复原句': 'Restore original', '只恢复系统生成的归因句，不影响依据': 'Restore the generated attribution only; evidence is kept',
    '撤销这一条的全部修改': 'Undo all edits to this line', '暂无依据': 'No evidence yet', '排除': 'Exclude', '恢复': 'Restore', '已排除': 'Excluded',
    '＋ 补充一条链接 / 事实 / 用户原声': '+ Add a link / fact / user quote', '补充一条链接 / 事实 / 用户原声': 'Add a link / fact / user quote',
    '事实或原声，例如：TikTok Shop推出运费补贴计划，降低用户运费': 'Fact or quote, e.g. TikTok Shop launched a shipping subsidy that lowers shipping fees',
    '原文链接（可不填，用户原声不需要链接）': 'Source link (optional; not needed for user quotes)',
    '官方': 'Official', '媒体': 'Media', '链接': 'Link', '添加到依据': 'Add to evidence', '你补充的': 'Added by you', '删除': 'Delete',
    '角色说明：': 'Roles: ', '主要证据': 'Main evidence', '＝直接涉及平台并解释变动；': ' = names the platform and explains the change; ',
    '辅助证据': 'Supporting evidence', '＝支撑机制或局部影响；': ' = supports the mechanism or a partial effect; ',
    '方向相反': 'Opposite direction', '＝走势与问卷相反；': ' = runs against the survey trend; ', '待复核': 'To review',
    '＝行业/承运商动态或个别店铺公告，暂不能单独证明平台整体。': ' = industry / carrier news or a single shop notice; cannot prove the platform-wide change on its own.',
    '与指标关联：': 'Link to metric: ', '证明效力：': 'Strength: ', '已在括号依据中': 'Already cited', '＋引用到依据': '+ Cite as evidence', '原文': 'Source',
    '未直接点名平台、但同期发生的罢工/天气/关税/合规线索，需结合平台承运与受众范围核实后再引用。': 'Strikes, weather, tariffs or compliance news from the same period that do not name the platform; check carrier and audience scope before citing.',
    '针对本指标重新查找新闻 / 放宽时间窗': 'Search news for this metric again / widen the window',
    '（只在页面显示，不进交付稿）': '(shown on this page only, not in the deliverable)',
    '取消': 'Cancel', '方向': 'Direction', '[+] 上升': '[+] Up', '[-] 下降': '[-] Down', '[=] 持平': '[=] Flat',
    '指标及变化（与模板写法一致）': 'Metrics and change (same wording as the template)',
    '例如：配送速度快(+2.2 pt)、按时送达(+2.2 pt)': 'e.g. 配送速度快(+2.2 pt)、按时送达(+2.2 pt)',
    '归因说明': 'Explanation', '例如：平台扩展第三方物流网络并建设自有物流能力，强化对配送时效的管控': 'e.g. the platform expanded its third-party logistics network and built its own delivery capacity',
    '请填写指标及变化和归因说明。': 'Fill in the metrics and the explanation.', '还缺「归因说明」。': 'The explanation is missing.',
    '还缺「指标及变化」，例如：配送速度快(+2.2 pt)。': 'The metrics are missing, e.g. 配送速度快(+2.2 pt).',
    '取消新增': 'Cancel', '新增一条人工归因': 'New manual attribution', '人工补充的归因': 'Manual attribution', '人工补充': 'Added manually',
    '点「保存」或「添加到依据」后才会加入左侧归因表；点取消或直接关闭不会留下空行。': 'It joins the draft only after “Save” or “Add to evidence”; cancelling or closing leaves no empty line.',
    '保存后这条会和系统生成的归因一起复制、导出。': 'Once saved, this line is copied and exported with the generated ones.',
    '请先填写事实或原声。': 'Enter a fact or quote first.', '已删除人工补充的归因': 'Manual attribution deleted', '未保存': 'Unsaved',
    '恢复这条': 'Restore', '这条已删除，不会出现在复制、Word 和 Excel 里。': 'Deleted: it is left out of copy, Word and Excel.',
    '恢复原文': 'Restore original', '总述': 'Summary', '总述句': 'Summary line', '本季度变化': 'This quarter', '本期变化': 'This period', '长线看': 'Long-term',
    '同期事件有报道': 'Event reported in period', '间接解释·范围待核': 'Indirect evidence', '存在相反证据': 'Conflicting evidence', '尚缺依据': 'Evidence missing',
    '待核实': 'Needs review', '外部线索': 'External lead', '物流外部事件': 'Logistics event', '正文线索': 'Lead in article',
    '已完成单条检索。': 'Search for this line finished.', '已取消本次单条检索（已通知后台停止）。': 'Search cancelled (the server was told to stop).',
    '检索失败，请稍后重试。': 'Search failed, please try again.', '已将该条标为删除（不复制不导出）': 'Marked as deleted (not copied or exported)',
    ' 已找到依据，自动取消「待核实」标记。': ' Evidence found; “Needs review” was cleared.',
    '（保留了你手改的归因句；想换成按新证据生成的句子，可点下方「恢复原句」）': ' (your edited wording was kept; use “Restore original” for the new generated line)',
    '1/3 搜索平台与行业/承运商动态…': '1/3 searching platform and industry / carrier news…',
    '2/3 AI 联想扩展并核对中文摘要与方向…': '2/3 expanding with AI and checking direction…', '3/3 校验论证效力并更新归因稿…': '3/3 checking strength and updating the draft…',
    // 第 1 步确认卡、第 2 步选指标、报告区
    '（识别有误时可改，仅修正当前项目的国家口径）': '(change it if detection is wrong; affects this project only)',
    '表里没有 CS 标注，已按变化幅度推荐': 'No CS notes in the table; recommended by size of change', '至': 'to',
    '（已指定访问期，可直接修改）': '(fieldwork dates given; edit if needed)', '（按期次推定，可直接修改）': '(inferred from the period; edit if needed)',
    '保存并进入第 2 步选择要写进归因稿的指标': 'Save and go to step 2 to choose metrics for the draft',
    '未识别到期次名': 'Period not detected', '题号': 'Question ID', '上升': 'Up', '下降': 'Down', '持平': 'Flat', '推荐': 'Recommended',
    '系统推荐解释（达到阈值或 CS 有反馈）': 'Recommended (past the threshold or flagged by CS)', '当前阶段进度': 'Current stage progress',
    '本组全选': 'Select group', '本组全不选': 'Clear group', '收起「是否发起过售后」细分人群的指标': 'Hide after-sales segment metrics',
    '这一组里最新生成的归因稿，打开后可继续修改': 'Latest draft in this group; open to keep editing',
    '直接复制到飞书，不切换当前查看的报告': 'Copy to Feishu without switching the open draft',
    '精简 Word': 'Brief Word', '只保留小结和平台归因': 'Summary and platform table only',
    '操作引导': 'Quick tour', '30 秒了解当前步骤怎么用': '30-second tour of the current step',
    '导出长图': 'Export PNG', '把小结和平台归因存为高清图片，方便发群': 'Save summary and attribution table as a PNG image',
    '导出图片': 'Save PNG', '把当前二级指标大表存为高清图片': 'Save the sub-metric table as a PNG image',
    // 外部 AI 查新闻
    '外部 AI 查新闻': 'Search news with another AI',
    '把查找指令复制给 ChatGPT、Kimi、豆包等能联网的 AI，再把它的回复贴回来，工具核对后补进归因': 'Copy a search brief to ChatGPT, Kimi or another AI with web access, paste its reply back, and the tool checks it before adding it to the draft',
    '① 选要查的指标组': '① Choose metric groups', '只选缺依据的': 'Only groups missing evidence', '全选': 'All', '全不选': 'None',
    '指令里带具体分数（默认只写“明显上升”这类说法，不把客户的分数发给外部 AI）': 'Include exact scores (by default only words like "clearly up" are used, so client scores are not sent to the other AI)',
    '复制查找指令': 'Copy search brief', '看看指令写了什么': 'Show the brief', '收起指令': 'Hide the brief',
    '② 把 AI 的回复整段贴到这里': '② Paste the whole AI reply here',
    '前后的客套话不用删；不是约定格式也会尽量按链接读出来': 'No need to trim the reply; links are read even if the format is off',
    '逐条打开原文核对（慢一些，能认出 AI 编的链接和原话）': 'Open each article to check it (slower; catches made-up links and quotes)',
    '核对这些新闻': 'Check these articles', '清空': 'Clear', '③ 核对结果': '③ Check results', '收下选中的新闻': 'Add selected articles',
    '选指标组…': 'Choose a group…', '已收下': 'Added', '原文能打开': 'Article opens', '原文里找到了 AI 给的原话': 'Quote found in the article',
    '能解释这个变化': 'Explains the change', '方向相反': 'Opposite direction', '方向说不清': 'Direction unclear',
    '复制给外部 AI': 'Copy for another AI',
    '把这一组的查找指令复制给 ChatGPT、Kimi、豆包等能联网的 AI，回复后贴到「更多 → 外部 AI 查新闻」': 'Copy this group\'s search brief for another AI; paste its reply into "Search news with another AI" above',
    '这份归因稿里没有可以补查的指标组。': 'This draft has no metric groups to search for.',
    '这份报告生成时还没有记录新闻来源': 'News sources were not recorded for this draft',
    '同一季度另一次上传生成的归因稿（不是最新一份），打开后仍可修改': 'Draft from another upload for the same quarter (not the latest); still editable',
    '带表格、颜色和链接复制，可直接粘贴到飞书或 Word': 'Copies with tables, colours and links for Feishu or Word',
    '第一张表「平台归因」与页面一致；后面几张表是新闻证据明细': 'The first sheet matches this page; the others list the news evidence',
    '检索明细': 'Search details', '演示': 'Demo', '本期 NPS 变化': 'NPS change this period',
    '媒体：新闻媒体的报道': 'Media: news coverage',
    '（已按表内期次自动推定，可直接修改）': '(inferred from the table period; edit if needed)',
    '（未识别到期次，可手动选择）': '(period not detected; choose manually)',
    '请检查表头里的期次名称（如 26Q3、26Q4），或在上方「高级设置」里指定工作表 / 上传前一期文件，再点「按当前设置重新识别」。': 'Check the period headers (e.g. 26Q3, 26Q4), or set a sheet name / previous-wave file under Advanced Settings and re-analyze.',
    '未在看数表识别到该平台': 'Platform not found in KPI table',
    '未在看数表识别到该题号': 'Question ID not found in KPI table',
    '存在相反证据，需核对时间和范围。': 'Conflicting evidence; check timing and scope.', '暂无对应新闻或用户原声。': 'No matching news or user quotes yet.',
    // 2026-11-23 精简后的文案
    '旧版只读。要修改，先点上方「改用这一版」。': 'Read-only old version. Click “Use this version” above to edit.',
    '已删除。': 'Deleted.', '小结': 'Summary', '修改小结': 'Edit summary', '指标及变化': 'Metrics and change', '补充依据': 'Add evidence', '＋ 补充依据': '+ Add evidence',
    '事实或用户原声': 'Fact or user quote', '原文链接（可选）': 'Source link (optional)', '可随时恢复': 'Can be restored',
    '补充搜索词（可选，中文会自动翻译）': 'Extra search terms (optional; Chinese is translated)', '放宽到近 1 年': 'Widen to the past year',
    '复制这一组的查找指令': 'Copy this group\'s search brief', '重新查找新闻': 'Search news again', '归因句不能为空。': 'The attribution cannot be empty.',
    '撤销全部修改': 'Undo all edits', '（保留了你改的归因句）': ' (your edited wording was kept)', '（已删除）': '(deleted)',
    '（已指定）': '(given)', '（自动推定）': '(inferred)', '（未识别，请选择）': '(not detected; choose)',
    '按季度推定，请改成实际访问期': 'Inferred from the quarter; enter the actual fieldwork dates', '请填写访问期': 'Enter the fieldwork dates',
    '请检查表头期次名（如 26Q3），或在「高级设置」指定工作表 / 前一期文件后重新识别。': 'Check the period headers (e.g. 26Q3), or set a sheet / previous-wave file under Advanced settings and re-analyze.',
    '需重新拖入文件后生效。': 'Drop the file again to apply.', '收起「是否发起过售后」人群': 'Hide after-sales segments',
    '已有新闻可能没覆盖研究重点，可勾选「联网抓取最新新闻」补搜。': 'Saved news may not cover the focus; select online search to search again.',
    '当前是只读旧版，再点一次按本页勾选生成新版。': 'This is a read-only old version; click again to generate a new one from this page.',
    '（填写指标及变化）': '(metrics and change)', '可手动补充。': 'Can be added manually.', '暂无长线对比': 'No long-term comparison',
    '没有符合筛选的条目。': 'No items match the filter.', '未配置 AI 模型，本次用本地检索匹配。': 'No AI model configured; local matching was used.',
    '① 选指标组': '① Choose groups', '② 粘贴 AI 回复': '② Paste the AI reply', '指令里带具体分数': 'Include exact scores',
    '逐条打开原文核对': 'Open each article to check', '预览指令': 'Preview brief', '核对': 'Check',
    '无法自动复制，请点「预览指令」手动复制。': 'Could not copy automatically; use “Preview brief” and copy by hand.',
    '已复制，AI 回复后贴到「更多 → 外部 AI 查新闻」。': 'Copied. Paste the AI reply into “More → Search with external AI”.',
    '复制失败，请在「更多 → 外部 AI 查新闻」手动复制。': 'Copy failed; copy it by hand in “More → Search with external AI”.',
    '未按格式回复，已按链接读出。': 'Reply was not in the format; links were read.', '已按表格读出。': 'Read as a table.',
    '下载 Excel': 'Download Excel',
    '二级指标大表': 'Deep-dive table', '复制大表到飞书': 'Copy table to Feishu', '收起': 'Hide',
    '合并多国导出': 'Merge countries & export', '勾选 2 个以上国家的报告': 'Select reports from 2+ countries',
    '同一个国家只能选一份': 'Only one report per country', '正在合并…': 'Merging…', '已生成：': 'Ready:',
    '选入多国合并': 'Include in multi-country merge', '✓ 已复制': '✓ Copied', '已复制（纯文本）': 'Copied (plain text)',
    '复制失败，请下载 Word': 'Copy failed; download Word instead', '识别指标后可选': 'Available after metrics are detected',
    '再点确认清除': 'Click again to clear', '读取中…': 'Reading…', '清除中…': 'Clearing…',
    '请先选择文件': 'Choose a file first', '请先选择文件或填本机路径': 'Choose a file or enter a local path first',
    '指令里带客户分数（会发给外部 AI）': 'Include client scores (sent to the other AI)', '把外部 AI 的回复整段粘贴到这里': 'Paste the whole AI reply here',
    '先把 AI 的回复粘贴进来。': 'Paste the AI reply first.', '收下这条': 'Add this one', '（没有标题）': '(no title)', '生成指令失败': 'Could not build the brief',
    '条目太多，只读了前 40 条。': 'Too many items; only the first 40 were read.', '核对失败，请稍后再试。': 'Check failed, please try again.',
    '已完成': 'Done', '：已完成': ': done', '已复制': 'Copied',
    // 第 2 步「补充数据（可选）」
    '补充数据（可选）：交叉表、问卷原声': 'Extra data (optional): cross-tab, survey quotes', '交叉表（Excel）': 'Cross-tab (Excel)',
    '分人群、下钻题': 'Segments and drill-downs', '导入': 'Import', '清除': 'Clear', '问卷原始数据（CSV）': 'Survey raw data (CSV)', '问卷原始数据': 'Survey raw data',
    '用户原声': 'User quotes', '没有 CSV？手动粘贴原声': 'No CSV? Paste quotes by hand', '从 Excel 模板复制粘贴': 'Copy and paste from the Excel template',
    '专题': 'Topics', '不选就自动挑，最多 3 个': 'Picked automatically if left empty; up to 3',
    '选择交叉表': 'Choose a cross-tab', '选择问卷原始数据': 'Choose survey raw data', '或填本机文件路径（大文件免上传）': 'Or enter a local file path (no upload for large files)',
    '浏览器不允许自动复制，请改用「导出 → 完整 Word」，或在页面上手动选中表格复制。': 'The browser blocked copying; use “Download Word”, or select the table on the page and copy it.',
    '浏览器限制了富文本复制，已复制为纯文本；需要表格格式时请用「导出 → 完整 Word」。': 'The browser blocked rich-text copy, so plain text was copied; use “Download Word” for tables.',
  };
  const NPS_COUNTRY_ZH_EN = {
    '墨西哥': 'Mexico', '日本': 'Japan', '法国': 'France', '英国': 'United Kingdom', '美国': 'United States',
    '德国': 'Germany', '西班牙': 'Spain', '意大利': 'Italy', '巴西': 'Brazil', '荷兰': 'Netherlands',
    '波兰': 'Poland', '澳大利亚': 'Australia', '澳洲': 'Australia', '土耳其': 'Turkey', '中国': 'China',
    '韩国': 'South Korea', '印尼': 'Indonesia', '印度尼西亚': 'Indonesia', '泰国': 'Thailand',
    '越南': 'Vietnam', '马来西亚': 'Malaysia', '菲律宾': 'Philippines', '新加坡': 'Singapore',
  };
  function npsEnCountryPrefix(text) {
    let out = String(text || '');
    Object.keys(NPS_COUNTRY_ZH_EN).forEach((zh) => {
      if (out.includes(zh)) out = out.split(zh).join(NPS_COUNTRY_ZH_EN[zh]);
    });
    return out;
  }
  const NPS_EN_PATTERNS = [
    [/^(.+) · 总述句$/, '$1 · Summary line'],
    [/^(.+) · 本季度变化$/, '$1 · This quarter'], [/^(.+) · 本期变化$/, '$1 · This period'], [/^(.+) · 长线看$/, '$1 · Long-term'],
    [/^括号里的依据（(\d+) 条）$/, 'Evidence ($1)'], [/^系统找到的新闻原文（(\d+) 条）$/, 'News found ($1)'],
    [/^同期外部 \/ 承运商线索（(\d+) 条）$/, 'External / carrier leads ($1)'], [/^查看系统检索假设（(\d+) 条）$/, 'Search hypotheses ($1)'],
    [/^检索中 \((\d+)s\)…$/, 'Searching ($1s)…'], [/^(\d+) 项$/, '$1 items'], [/^已找到 (\d+) 项$/, '$1 found'],
    [/^⚠ 读表完成，有 (\d+) 条要先看$/, (_, n) => '⚠ Table read; ' + n + (Number(n) === 1 ? ' note' : ' notes') + ' to check first'],
    [/^✅ 读表完成$/, '✅ Table read'],
    [/^⚠ 已读取 (.+) 的数据，但没识别出比较期$/, (_, c) => '⚠ Loaded ' + npsEnCountryPrefix(c) + ' data, but could not detect the comparison period'],
    [/^长线 (.+)$/, 'Long-term $1'], [/^请先看这 (\d+) 条：$/, 'Check these $1 first:'],
    [/^其他读表提示 (\d+) 条$/, '$1 other reading notes'],
    [/^（变化达到 ([\d.]+) pt 阈值的指标 \+ CS 有反馈的本期指标；下一步可增减）$/, '(metrics past the $1 pt threshold + current metrics flagged by CS; adjust in the next step)'],
    [/^已打开 (.+) 生成的归因稿 · 修改自动保存$/, 'Opened the draft from $1 · edits save automatically'],
    [/^(.+) 生成(?: · (\d+) 处修改)? · 自动保存$/, (m, at, n) => 'Generated ' + at + (n ? ' · ' + n + ' edits' : '') + ' · autosaved'],
    [/^另有 (\d+) 项「是否发起过售后」细分人群的指标已折叠，点击展开$/, '$1 after-sales segment metrics are folded; click to show'],
    [/^正在只针对「(.+)」快速搜新闻并核对方向（已用 (\d+) 秒）…$/, 'Searching news for “$1” only and checking direction ($2 s)…'],
    [/^正在只针对「(.+)」快搜（(.+) 已用 (\d+) 秒）$/, 'Quick search for “$1” ($2, $3 s)'],
    [/^已匹配 (\d+) 条新闻候选；需核对原文支持、时间和地域范围。$/, '$1 candidate article(s) matched; check support, timing and region in the source.'],
    [/^已匹配 (\d+) 条新闻，原文、时间和地域待核。$/, '$1 article(s) matched; check source, timing and region.'],
    [/^已核对 (\d+) 条新闻，方向一致。$/, '$1 article(s) checked; direction matches.'],
    [/^已核对 (\d+) 条新闻和 (\d+) 条用户原声。$/, '$1 article(s) and $2 user quote(s) checked.'],
    [/^已匹配 (\d+) 条新闻和 (\d+) 条用户原声，影响范围待核。$/, '$1 article(s) and $2 quote(s) matched; scope to check.'],
    [/^有 (\d+) 条用户原声支撑。$/, 'Supported by $1 user quote(s).'],
    [/^(.+) · 访问期前发布 ·$/, '$1 · published before fieldwork ·'], [/^(.+) · 正文线索$/, '$1 · lead in article'],
  ];
  const NPS_EN_SKIP_TAGS = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'INPUT', 'CODE', 'PRE']);
  const npsRegionNames = (() => { try { return new Intl.DisplayNames(['en'], { type: 'region' }); } catch (error) { return null; } })();
  function npsIsEn() { return document.documentElement.lang.startsWith('en'); }
  NPS_EN_PATTERNS.push(
    [/^复制查找指令（(\d+) 组）$/, 'Copy search brief ($1 groups)'],
    [/^收下选中的 (\d+) 条，按 (\d+) 组重写归因$/, 'Add $1 selected, rewrite $2 groups'],
    [/^共 (\d+) 条：可收 (\d+) 条，已勾 (\d+) 条(?:，拒收 (\d+) 条)?$/, '$1 items: $2 usable, $3 selected'],
    [/^关系：/, 'Why: '],
    [/^收下 (\d+) 条（(\d+) 组）$/, 'Add $1 ($2 groups)'],
    [/^正在查找「(.+)」（(\d+) 秒）…$/, 'Searching “$1” ($2 s)…'],
    [/^展开「是否发起过售后」人群（(\d+) 项）$/, 'Show after-sales segments ($1)'],
    [/^（≥ ([\d.]+) pt 或 CS 有反馈）$/, '(≥ $1 pt or flagged by CS)'],
    [/^新闻原文（(\d+) 条）$/, 'News found ($1)'], [/^检索假设（(\d+) 条）$/, 'Search hypotheses ($1)'],
    [/^已复制 (\d+) 组指令（([\d,]+) 字），贴给能联网的 AI。$/, 'Copied $1 group brief(s) ($2 chars). Paste into an AI with web access.'],
    [/^AI 未找到：(.+)$/, 'AI found nothing for: $1'],
    [/^有 (\d+) 处手动修改，再点一次生成新稿，这一版会留在历史里。$/, '$1 manual edit(s); click again for a new draft (this one stays in history).'],
    [/^需上传带去年同期（(.+)）列的表，或手动补充。$/, 'Upload a table with $1, or add it manually.'],
    [/^设置已修改，点「(.+)」或继续后生效。$/, 'Settings changed; click “$1” or continue to apply.'],
    [/^(\d+) 批模型调用失败，已改用本地检索。$/, '$1 model batch(es) failed; local matching was used.'],
    [/^旧版(（.+?生成）)?(，含 (\d+) 处修改)?，只读。要修改请点$/, 'Old version, read-only. To edit, click'],
    [/^同期外部事件线索 (\d+)$/, 'External event leads $1'],
    [/^已选 (\d+) 国$/, '$1 countries selected'],
    [/^合并失败：(.*)$/, (m, e) => 'Merge failed: ' + (e === '请重试' ? 'please try again' : e)],
    [/^（已导入 (\d+) \/ 2）$/, '($1 / 2 imported)'],
    [/^最多选 3 个专题，先取消一个再选「(.+)」$/, 'Up to 3 topics; clear one before choosing “$1”'],
    [/^正在读取（已 (\d+) 秒），交叉表约 10 秒，大的 Raw Data 可能要一两分钟…$/, 'Reading ($1 s); a cross-tab takes about 10 s, a large Raw Data file a minute or two…'],
    [/^正在上传 (.+)（已 (\d+) 秒）…$/, 'Uploading $1 ($2 s)…'],
    [/^已导入 (.+?)：(.*)；期次 (.*)；指标 (\d+) 项，下钻题 (\d+) 张$/, (m, s, b, w, n, d) => 'Imported ' + s + ': ' + b.split('、').join(', ') + '; waves ' + w + '; ' + n + ' metrics, ' + d + ' drill-down tables'],
    [/^已导入 (.+?)：(\d+) 位受访者，可用原声 (\d+) 条$/, 'Imported $1: $2 respondents, $3 usable quotes'],
    [/^(正在打开原文核对|正在核对)…（(\d+) 秒）$/, (m, w, s) => (w === '正在核对' ? 'Checking' : 'Opening articles to check') + '… (' + s + ' s)'],
    [/^正在核对第 (\d+)\/(\d+) 组：(.+)（(\d+) 条）… 每组大约半分钟。$/, 'Checking group $1/$2: $3 ($4 items)… about half a minute per group.'],
    [/^有 (\d+) 条还没选指标组$/, '$1 item(s) have no metric group yet'],
    [/^(.+)：这一组已不在当前归因稿里，跳过$/, '$1: no longer in this draft; skipped'],
    [new RegExp('^(' + Object.keys(NPS_COUNTRY_ZH_EN).join('|') + ') · ([^\\u4e00-\\u9fff]+)$'), (m, c, rest) => NPS_COUNTRY_ZH_EN[c] + ' · ' + rest],
  );
  // 维度名、外部线索的主题和状态、新闻卡片的地域和发布时间、检索统计、大表提示、国家名
  Object.entries({
    '商品质量': 'Product quality', '商家质量': 'Seller quality', '商品丰富度': 'Product variety', '搜索与发现': 'Search & discovery',
    '价格与促销': 'Price & promotions', '内容': 'Content', '物流配送': 'Logistics', '售后服务': 'After-sales service',
    '支付与安全': 'Payment & security', '会员权益': 'Membership benefits', '产品功能与支付': 'Product features & payment',
    '信任': 'Trust', '安全感': 'Safety', '相关性': 'Relevance', '有用性': 'Usefulness', '喜爱度': 'Likability',
    '结账价格与成本': 'Checkout price & costs', '退货与退款': 'Returns & refunds', '商家治理与信任': 'Seller governance & trust',
    '竞品服务变化': 'Competitor service changes', '线索待核实': 'Lead to verify', '已恢复': 'Recovered',
    '报道提及延误或停运': 'Delays or suspensions reported', '多阶段或口径不一，待核实': 'Mixed stages or accounts; to verify',
    '访问期内发布': 'published during fieldwork', '访问期前发布': 'published before fieldwork',
    '访问期后发布，需核对实际发生日期': 'published after fieldwork; check when it happened',
    '发布日期待核对': 'publish date to check', '与访问期的关系待核对': 'timing vs fieldwork to check',
    '单一物流商或单一渠道': 'single carrier or channel', '其他国家': 'other countries', '全球': 'global', '不明确': 'scope unclear',
    '✅本季度变化': '✅This quarter', '✅长线看': '✅Long-term', '详情': 'Details', '复制失败': 'Copy failed', '只读': 'Read-only',
    '链接：新闻稿、博客、论坛等，引用前点开核对': 'Link: press release, blog, forum, etc.; open it to check before citing',
    '未配置 AI 模型，本次用本地检索匹配。': 'No AI model is set up; local matching was used.',
    '如果后一期是 QC 选样后的数值，建议先用 Natural Fall（选样前数据）确认各现象方向一致，再用新闻解释。': 'If the later wave is post-QC-selection data, first check the directions with Natural Fall (pre-selection data), then explain with news.',
    '还没生成大表': 'No deep-dive table yet', '刷新大表': 'Refresh table', '去上传交叉表/原声': 'Upload cross-tab / quotes',
    '大表为空。': 'The table is empty.', '正在读取…': 'Loading…', '归因列已按页面上的修改同步': 'Attribution column follows your edits',
    '还没有可复制的大表': 'No table to copy yet',
    '正在刷新大表…': 'Refreshing table…', '正在按最新补充数据刷新大表…': 'Refreshing the table with the latest extra data…',
    '分人群、下钻、原声列待补，可去第 2 步上传': 'Segment, drill-down and quote columns are empty; upload data in step 2',
    '这一版没有大表。旧版只读，要做大表先点上方「改用这一版」。': 'This version has no table. Old versions are read-only; click “Use this version” above first.',
    ...NPS_COUNTRY_ZH_EN,
  }).forEach(([zh, en]) => { if (!Object.prototype.hasOwnProperty.call(NPS_EN_EXACT, zh)) NPS_EN_EXACT[zh] = en; });
  const npsCountryAlt = Object.keys(NPS_COUNTRY_ZH_EN).join('|');
  function npsEnGap(gap) { // 「约 3.6–6.2 个百分点」「约 6.1 个百分点」「较大」
    const m = String(gap).match(/^约 ([\d.]+(?:–[\d.]+)?) 个百分点$/);
    return m ? 'about ' + m[1] + ' pt' : (gap === '较大' ? 'large' : gap);
  }
  NPS_EN_PATTERNS.push(
    [/^官方(\d+)$/, 'Official $1'], [/^媒体(\d+)$/, 'Media $1'], [/^链接(\d+)$/, 'Link $1'],
    [/^(\d+) 条$/, '$1 items'], [/^修改最后保存：(.+)$/, 'Last edited: $1'], [/^上次的文件：(.+)$/, 'Previous file: $1'],
    [new RegExp('^(' + npsCountryAlt + ')全国$'), (m, c) => NPS_COUNTRY_ZH_EN[c] + ' (nationwide)'],
    [new RegExp('^(' + npsCountryAlt + ')部分地区$'), (m, c) => 'parts of ' + NPS_COUNTRY_ZH_EN[c]],
    [new RegExp('^包含(' + npsCountryAlt + ')的多国事件$'), (m, c) => 'multi-country event incl. ' + NPS_COUNTRY_ZH_EN[c]],
    [/^新闻预筛：共 (\d+) 条 → 本国相关 (\d+) → 提到相关品牌 (\d+) → 时间窗口内 (\d+) → 参与匹配 (\d+)$/,
      'News pre-filter: $1 total → $2 in country → $3 mention a brand → $4 in the time window → $5 matched'],
    [/^平台归因采用新闻 (\d+) 条，待复核 (\d+) 条$/, 'Platform attribution uses $1 article(s); $2 to review'],
    [/^外部事件线索 (\d+) 条（天气、物流、政策等），明细见证据 Excel$/, '$1 external event lead(s) (weather, logistics, policy…); details in the evidence Excel'],
    [/^补充研究重点：「(.+)」→ 扩展检索词：(.*)$/, 'Extra focus: “$1” → expanded search terms: $2'],
    [/^读取大表失败：(.*)$/, (m, e) => 'Could not load the table: ' + (e === '请重试' ? 'please try again' : e)],
    [/^全体人群 (\d+) 项指标中有 (\d+) 项达到 95% 显著（所需差值(.+?)），其余只能写“方向性变化”。$/,
      (m, n, k, gap) => k + ' of ' + n + ' total-sample metrics are significant at 95% (gap needed: ' + npsEnGap(gap) + '); describe the rest only as directional changes.'],
    [/^全体人群 (\d+) 项指标变化都达到 95% 显著（所需差值(.+?)）。分人群样本较小时，分人群结论仍需谨慎。$/,
      (m, n, gap) => 'All ' + n + ' total-sample metric changes are significant at 95% (gap needed: ' + npsEnGap(gap) + '). Treat segment findings with care when segment samples are small.'],
    [/^按两个独立样本检验，全体人群的 (\d+) 项指标变化都不显著（95% 显著需要差值(.+?)）。报告中只能写“方向性变化”，不能写“显著上升或下降”。$/,
      (m, n, gap) => 'Two-sample test: none of the ' + n + ' total-sample metric changes is significant (gap needed for 95%: ' + npsEnGap(gap) + '). Describe them only as directional changes, not significant rises or falls.'],
  );
  function npsEnLookup(text) {
    if (Object.prototype.hasOwnProperty.call(NPS_EN_EXACT, text)) return NPS_EN_EXACT[text];
    return npsTextZhEn.has(text) ? npsTextZhEn.get(text).en.trim() : null;
  }
  // 用「 · 」拼起来的标签（主题 · 状态、期次 · 维度）每段都认得才换；
  // 新闻卡片那行（来源 · 日期 · 地域 ·）以「 ·」结尾，第一段是来源名，照原样保留
  function npsEnJoined(text) {
    if (text.indexOf(' · ') < 0) return null;
    const card = / ·$/.test(text);
    const parts = (card ? text.slice(0, -2) : text).split(' · ');
    let changed = false;
    for (let i = 0; i < parts.length; i += 1) {
      const p = parts[i].trim();
      if (!/[\u4e00-\u9fff]/.test(p)) continue;
      let hit = npsEnLookup(p);
      if (hit == null) {
        const pat = NPS_EN_PATTERNS.find(([re]) => re.test(p));
        if (pat) hit = p.replace(pat[0], pat[1]);
      }
      if (hit == null || /[\u4e00-\u9fff]/.test(hit)) {
        if (card && i === 0) continue;
        return null;
      }
      const en = String(hit).trim();
      parts[i] = parts[i].replace(p, () => en);
      changed = true;
    }
    return changed ? parts.join(' · ') + (card ? ' ·' : '') : null;
  }
  function npsEnString(text) {
    const raw = String(text || '');
    const trimmed = raw.trim();
    if (!trimmed || !/[\u4e00-\u9fff]/.test(trimmed)) return null;
    const pair = npsTextZhEn.get(trimmed);
    // 原样等于 npsText 渲染出的中文时，直接用对应英文（保留它自带的空格，来回切换不会多出空格）
    if (pair && raw === pair.zh && !Object.prototype.hasOwnProperty.call(NPS_EN_EXACT, trimmed)) return pair.en;
    let out = npsEnLookup(trimmed);
    if (out == null && trimmed.startsWith('· ')) { // 读表提示前面的「· 」
      const rest = npsEnString(trimmed.slice(2));
      if (rest != null) out = '· ' + rest.trim();
    }
    if (out == null) out = npsEnJoined(trimmed);
    if (out == null) {
      for (const [re, rep] of NPS_EN_PATTERNS) {
        if (re.test(trimmed)) { out = trimmed.replace(re, rep); break; }
      }
    }
    if (out == null) return null;
    const lead = raw.match(/^\s*/)[0];
    const tail = raw.match(/\s*$/)[0];
    return lead + out + tail;
  }
  // 记下换成英文之前的中文，切回中文界面时还原（以前切回中文后，抽屉和下拉还停在英文）
  const npsZhText = new WeakMap();
  const npsZhAttrs = new WeakMap();
  function npsRememberAttr(el, attr, value, next) {
    const saved = npsZhAttrs.get(el) || {};
    saved[attr] = { zh: value, en: next };
    npsZhAttrs.set(el, saved);
  }
  function npsRestoreZh(root) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const saved = npsZhText.get(node);
      if (saved && node.nodeValue === saved.en) node.nodeValue = saved.zh;
      else if (!saved && node.parentElement && !NPS_EN_SKIP_TAGS.has(node.parentElement.tagName)
        && !node.parentElement.closest('[contenteditable="true"], [data-no-i18n]')) {
        // 英文界面下用 npsText 直接渲染成英文的文字，切回中文时换回中文
        const value = node.nodeValue;
        const pair = npsTextEnZh.get(value.trim());
        if (pair) node.nodeValue = value === pair.en ? pair.zh : value.match(/^\s*/)[0] + pair.zh.trim() + value.match(/\s*$/)[0];
      }
      npsZhText.delete(node);
    }
    [root, ...root.querySelectorAll('*')].forEach((el) => {
      const saved = npsZhAttrs.get(el);
      if (!saved) return;
      Object.keys(saved).forEach((attr) => {
        if (attr === '#text') {
          if (el.textContent === saved[attr].en) el.textContent = saved[attr].zh;
        } else if (el.getAttribute(attr) === saved[attr].en) {
          el.setAttribute(attr, saved[attr].zh);
        }
      });
      npsZhAttrs.delete(el);
    });
  }
  function npsTranslateNode(root) {
    if (!root || !npsIsEn()) return;
    if (root.nodeType === 3) {
      const parent = root.parentElement;
      if (!parent || NPS_EN_SKIP_TAGS.has(parent.tagName) || parent.closest('[contenteditable="true"], [data-no-i18n]')) return;
      const next = npsEnString(root.nodeValue);
      if (next != null && next !== root.nodeValue) {
        npsZhText.set(root, { zh: root.nodeValue, en: next });
        root.nodeValue = next;
      }
      return;
    }
    if (root.nodeType !== 1 || NPS_EN_SKIP_TAGS.has(root.tagName) && root.tagName !== 'INPUT' && root.tagName !== 'TEXTAREA') return;
    const els = [root, ...root.querySelectorAll('[placeholder], [title], [aria-label], option')];
    els.forEach((el) => {
      ['placeholder', 'title', 'aria-label'].forEach((attr) => {
        const value = el.getAttribute && el.getAttribute(attr);
        const next = value ? npsEnString(value) : null;
        if (next != null && next !== value) {
          npsRememberAttr(el, attr, value, next);
          el.setAttribute(attr, next);
        }
      });
      // 国家下拉：按国家代码显示英文名
      if (el.tagName === 'OPTION' && /[\u4e00-\u9fff]/.test(el.textContent)) {
        const code = String(el.value || '');
        if (npsRegionNames && /^[a-z]{2}$/i.test(code)) {
          const region = code.toUpperCase() === 'UK' ? 'GB' : code.toUpperCase();
          try {
            const name = npsRegionNames.of(region);
            if (name && name !== region) { npsRememberAttr(el, '#text', el.textContent, name); el.textContent = name; }
          } catch (error) {}
        } else if (/^[a-z]{3,}$/i.test(code)) {
          // 旧国家代码是英文全称（japan / france / germany / italy）
          const name = code.charAt(0).toUpperCase() + code.slice(1).toLowerCase();
          npsRememberAttr(el, '#text', el.textContent, name);
          el.textContent = name;
        }
      }
    });
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const texts = [];
    let node;
    while ((node = walker.nextNode())) texts.push(node);
    texts.forEach(npsTranslateNode);
  }
  if (window.MutationObserver) {
    const npsI18nObserver = new MutationObserver((mutations) => {
      if (!npsIsEn()) return;
      mutations.forEach((m) => {
        if (m.type === 'childList') m.addedNodes.forEach(npsTranslateNode);
        else if (m.type === 'characterData') npsTranslateNode(m.target);
        else if (m.type === 'attributes') npsTranslateNode(m.target);
      });
    });
    npsI18nObserver.observe(section, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ['placeholder', 'title', 'aria-label'] });
    new MutationObserver(() => {
      if (npsIsEn()) npsTranslateNode(section);
      else npsRestoreZh(section);
      // 新闻来源下拉的文字是按读取时的语言拼出来的，切换语言后重新拼一次
      try { if (typeof currentRun !== 'undefined' && currentRun) loadTasks(); } catch (error) {}
    }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
    npsTranslateNode(section);
  }
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }
  function pt(value) { const n = Number(value) || 0; return (n > 0 ? '+' : '') + (Math.round(n * 100) / 100) + ' pt'; }
  function staticAssetUrl(relPath) {
    const base = typeof staticAssetBaseUrl === 'string' && staticAssetBaseUrl
      ? staticAssetBaseUrl.replace(/\/?$/, '/')
      : '/static/';
    return base + String(relPath || '').replace(/^\/+/, '');
  }
  const _loadedScripts = new Map();
  function loadScriptOnce(relPath, checkGlobal, errMsg) {
    if (checkGlobal && checkGlobal()) return Promise.resolve();
    if (_loadedScripts.has(relPath)) return _loadedScripts.get(relPath);
    const promise = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = staticAssetUrl(relPath);
      script.onload = () => resolve();
      script.onerror = () => {
        _loadedScripts.delete(relPath);
        script.remove();
        reject(new Error(errMsg || npsText('组件加载失败，请稍后重试。', 'Could not load helper component.')));
      };
      document.head.append(script);
    });
    _loadedScripts.set(relPath, promise);
    return promise;
  }
  const _loadedStyles = new Map();
  function loadStyleOnce(relPath) {
    if (_loadedStyles.has(relPath)) return _loadedStyles.get(relPath);
    const promise = new Promise((resolve, reject) => {
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = staticAssetUrl(relPath);
      link.onload = () => resolve();
      link.onerror = () => {
        _loadedStyles.delete(relPath);
        link.remove();
        reject(new Error(npsText('样式加载失败，请稍后重试。', 'Could not load stylesheet.')));
      };
      document.head.append(link);
    });
    _loadedStyles.set(relPath, promise);
    return promise;
  }
  function parseQuoteInputRows(rawText) {
    const cleaned = String(rawText || '').replace(/^\uFEFF/, '');
    if (!cleaned.trim()) return [];
    const hasQuotes = cleaned.includes('"');
    const hasTabs = cleaned.includes('\t');
    if (window.Papa && typeof window.Papa.parse === 'function' && (hasQuotes || !hasTabs)) {
      const parsed = window.Papa.parse(cleaned, {
        delimiter: hasTabs ? '\t' : '',
        skipEmptyLines: 'greedy',
      });
      if (parsed && Array.isArray(parsed.data) && parsed.data.length) {
        return parsed.data
          .map((row, idx) => ({
            lineNo: idx + 1,
            fields: (Array.isArray(row) ? row : [row]).map((cell) =>
              String(cell == null ? '' : cell).replace(/[\r\n\t]+/g, ' ').trim()
            ),
          }))
          .filter((item) => item.fields.some(Boolean));
      }
    }
    const items = [];
    cleaned.split(/\r?\n/).forEach((line, i) => {
      if (!line.trim()) return;
      items.push({ lineNo: i + 1, fields: line.split('\t').map((f) => f.trim()) });
    });
    return items;
  }
  function normalizedQuotesTsv() {
    const raw = $('anomaly-quotes') ? $('anomaly-quotes').value : '';
    const cleaned = String(raw || '').replace(/^\uFEFF/, '');
    if (!cleaned.trim()) return '';
    if (!cleaned.includes('"') && cleaned.includes('\t')) return raw;
    const parsedRows = parseQuoteInputRows(cleaned);
    if (!parsedRows.length) return raw;
    return parsedRows.map((item) => item.fields.join('\t')).join('\n');
  }
  function note(kind, html) { return '<div class="nps-note ' + kind + '">' + html + '</div>'; }
  // 鼠标正朝某个按钮移过去时（hover-intent.js 发 gx:intent）先读好数据。只做 GET；任何写请求都会清掉。
  const prefetched = new Map();
  const PREFETCH_MS = 8000;
  function prefetch(url) {
    const hit = prefetched.get(url);
    if (hit && Date.now() - hit.at < PREFETCH_MS) return;
    const request = api(url);
    request.catch(() => prefetched.delete(url));
    prefetched.set(url, { at: Date.now(), request });
  }
  function apiPrefetched(url) {
    const hit = prefetched.get(url);
    prefetched.delete(url);
    return hit && Date.now() - hit.at < PREFETCH_MS ? hit.request.catch(() => api(url)) : api(url);
  }
  const storedRunUrl = (runId, generatedAt) => '/api/anomaly/run/' + encodeURIComponent(runId)
    + (generatedAt ? '?generated_at=' + encodeURIComponent(generatedAt) : '');
  async function api(url, options) {
    if (options && options.method && options.method !== 'GET') prefetched.clear();
    const response = await fetch(url, Object.assign({ cache: 'no-store' }, options || {}));
    let payload = {};
    try {
      payload = await response.json();
    } catch (error) {
      const redirectedToLogin = response.redirected && String(response.url || '').includes('/login');
      if (redirectedToLogin || response.status === 401) {
        payload = { ok: false, error: '登录已过期，请刷新页面重新登录。' };
      } else if (response.status === 404) {
        payload = { ok: false, error: '后端暂无此接口（404）：网页已更新但后台服务未重启，请重启本地网站服务后再试。' };
      } else {
        payload = { ok: false, error: '服务器返回异常内容（HTTP ' + response.status + '），请刷新页面或重启本地网站服务后重试。' };
      }
    }
    if (!response.ok || !payload.ok) {
      const error = new Error(payload.error || npsText('请求失败（HTTP ' + response.status + '）', 'Request failed (HTTP ' + response.status + ')'));
      error.status = response.status;
      error.qc = payload.qc;
      throw error;
    }
    return payload;
  }
  // 和 api() 一样返回 payload / 抛错，另外按上传进度回调 onProgress(已传字节, 总字节)；fetch 拿不到上传进度
  function apiUpload(url, form, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', url);
      if (onProgress) xhr.upload.onprogress = (event) => { if (event.lengthComputable) onProgress(event.loaded, event.total); };
      xhr.onerror = () => reject(new Error('网络中断，文件没传上去，请重试'));
      xhr.onload = () => {
        let payload = null;
        try { payload = JSON.parse(xhr.responseText); } catch (error) { payload = null; }
        if (!payload) {
          const toLogin = xhr.status === 401 || String(xhr.responseURL || '').includes('/login');
          payload = { ok: false, error: toLogin ? '登录已过期，请刷新页面重新登录。'
            : xhr.status === 413 ? '文件太大，网页上传被拒（HTTP 413），请改填本机文件路径。'
              : '服务器返回异常内容（HTTP ' + xhr.status + '），请刷新页面或重启本地网站服务后重试。' };
        }
        if (xhr.status < 200 || xhr.status >= 300 || !payload.ok) {
          const error = new Error(payload.error || '请求失败（HTTP ' + xhr.status + '）');
          error.status = xhr.status;
          error.payload = payload;
          reject(error);
          return;
        }
        resolve(payload);
      };
      xhr.send(form);
    });
  }
  const accountPrefix = 'nps:account:' + encodeURIComponent(String(typeof renderedUserId !== 'undefined' && renderedUserId || currentUserStorageKey)) + ':';
  function store(key, value) {
    try { window.localStorage.setItem(accountPrefix + key, value); return true; }
    catch (error) { return false; }
  }
  function load(key) { try { return window.localStorage.getItem(accountPrefix + key) || ''; } catch (error) { return ''; } }

  function hideUndoToast() {
    clearTimeout(toastTimer);
    toastUndoFn = null;
    const box = $('anomaly-toast');
    if (box) { box.hidden = true; box.innerHTML = ''; }
  }
  function showUndoToast(message, undoFn) {
    const box = $('anomaly-toast');
    if (!box) return;
    clearTimeout(toastTimer);
    toastUndoFn = typeof undoFn === 'function' ? undoFn : null;
    box.innerHTML = '<span>' + esc(message) + '</span>' + (toastUndoFn ? '<button type="button" id="anomaly-toast-undo">' + npsText("撤销", "Undo") + '</button>' : '');
    box.hidden = false;
    const undoBtn = $('anomaly-toast-undo');
    if (undoBtn) {
      undoBtn.addEventListener('click', () => {
        const fn = toastUndoFn;
        hideUndoToast();
        if (fn) fn();
      });
    }
    toastTimer = setTimeout(hideUndoToast, 6500);
  }
  function armButton(btn, armedText) {
    if (!btn) return true;
    if (btn.dataset.armed === '1') {
      clearTimeout(Number(btn.dataset.armTimer || 0));
      delete btn.dataset.armed;
      if (btn.dataset.origText != null) btn.textContent = btn.dataset.origText;
      btn.classList.remove('is-armed');
      return true;
    }
    btn.dataset.origText = btn.textContent;
    btn.dataset.armed = '1';
    btn.textContent = armedText || '再点一次确认';
    btn.classList.add('is-armed');
    const tid = setTimeout(() => {
      if (!btn.isConnected || btn.dataset.armed !== '1') return;
      delete btn.dataset.armed;
      btn.textContent = btn.dataset.origText;
      btn.classList.remove('is-armed');
    }, 4000);
    btn.dataset.armTimer = String(tid);
    return false;
  }

  // ---------- 步骤条（单步专注切换 + 顶部项目上下文摘要条） ----------
  const stepIds = ['anomaly-upload-panel', 'anomaly-pick-panel', 'anomaly-draft-panel'];
  let activeStep = 0;
  function stepUnlocked(index) {
    if (index === 0) return true;
    if (index === 1 && needsReadCheck && !currentReport) return false;
    const panel = $(stepIds[index]);
    return !!(panel && !panel.hidden);
  }
  function currentPickSnapshot() {
    if (!currentRun) return '';
    return JSON.stringify({
      ids: [...picked].sort(),
      focus: $('anomaly-focus-note') ? $('anomaly-focus-note').value.trim() : '',
      quotes: normalizedQuotesTsv().trim(),
    });
  }
  function capturePickSnapshot() { pickSnapshotAtReport = currentPickSnapshot(); }
  function isPickDirty() {
    return !!(currentReport && !historyArchived && pickSnapshotAtReport && currentPickSnapshot() !== pickSnapshotAtReport);
  }
  function renderContextStrip() {
    const strip = $('anomaly-ctx-strip');
    if (!strip) return;
    if (!currentRun) { strip.hidden = true; strip.innerHTML = ''; return; }
    strip.hidden = false;
    const period = periodLabel(currentRun);
    const dirtyHtml = isPickDirty()
      ? ' <span class="nps-ctx-dirty">' + npsText('指标或研究重点有改动，与当前归因稿不同', 'Metrics or focus changed since this draft') + '</span>'
        + (activeStep !== 1 ? ' <button type="button" class="nps-link" data-ctx-step="1">' + npsText('去第 2 步更新 ›', 'Update in Step 2 ›') + '</button>' : '')
      : '';
    const dates = activeFieldDates(currentRun);
    const range = dates.start && dates.end ? dates.start + ' – ' + dates.end : '';
    const long = longTermInfo(currentRun).baseline;
    const names = currentRun.brands || [];
    const platforms = names.length ? npsText(names.length + ' 个平台', names.length + (names.length === 1 ? ' platform' : ' platforms')) : '';
    strip.hidden = activeStep === 0;
    strip.innerHTML = '<b>' + esc(currentRun.country_label || currentRun.country_code) + '</b>'
      + [period, platforms, long ? npsText('长线比 ', 'Long term vs ') + long : ''].filter(Boolean)
        .map(text => '<span>' + esc(text) + '</span>').join('')
      + (range ? '<span class="nps-dates' + (dates.inferred ? ' inferred' : '') + '">'
        + npsText('访问期 ', 'Fieldwork ') + esc(range) + (dates.inferred ? npsText('（推定）', ' (estimated)') : '') + '</span>' : '')
      + (activeStep === 1 ? '<button type="button" class="nps-link" data-ctx-step="0">' + npsText('修改', 'Edit') + '</button>' : '')
      + dirtyHtml;
  }
  if ($('anomaly-ctx-strip')) {
    $('anomaly-ctx-strip').addEventListener('click', (event) => {
      const btn = event.target.closest('[data-ctx-step]');
      if (btn) goStep(Number(btn.dataset.ctxStep));
    });
  }
  function setStep(active) {
    let target = Math.max(0, Math.min(2, Number(active) || 0));
    while (target > 0 && !stepUnlocked(target)) target -= 1;
    activeStep = target;
    if (insight && currentRun) {
      const related = $('ir-follow');
      const destination = $(target === 2 ? 'nps-draft-follow' : 'nps-pick-follow');
      if (related.parentElement !== destination) {
        related.open = false;
        destination.append(related);
      }
    }
    stepIds.forEach((id, idx) => {
      const panel = $(id);
      if (panel) panel.classList.toggle('is-step-hidden', idx !== target);
    });
    section.querySelectorAll('[data-anomaly-step]').forEach((button, index) => {
      button.disabled = !stepUnlocked(index);
      button.classList.toggle('is-active', index === target);
      if (index === target) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
      const done = (index === 0 && !!currentRun) || (index === 1 && !!currentReport);
      button.classList.toggle('is-done', done && index !== target);
    });
    renderContextStrip();
    if (target === 2) syncDrawerPosition();
  }
  function goStep(index, { scroll = true } = {}) {
    if (!stepUnlocked(index)) return;
    setTopSection('');
    setStep(index);
    const stepsEl = $('anomaly-steps');
    const confirmCard = $('anomaly-confirm-card');
    // 回到第 1 步且已识别过：直接落在「已识别」确认卡上，下一步按钮不用往下翻
    if (scroll && index === 0 && currentRun && confirmCard && !confirmCard.hidden) confirmCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
    else if (scroll && stepsEl) stepsEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  section.querySelectorAll('[data-anomaly-step]').forEach((button, index) => {
    button.addEventListener('click', () => {
      if (button.disabled) return;
      if (index === 1 && activeStep === 0 && (optionsDirty || dateWrite || confirmDateTimer || dateSaveError)) {
        $('anomaly-confirm-go')?.click();
        return;
      }
      goStep(index);
    });
  });

  // The two header disclosures use independent sections, so history remains full width.
  const topSections = [$('nps-history-toggle'), $('nps-references-toggle')];
  function setTopSection(id) {
    for (const button of topSections) {
      const panel = $(button.getAttribute('aria-controls'));
      const show = id === panel.id;
      panel.hidden = !show;
      button.setAttribute('aria-expanded', String(show));
    }
    if (id === 'anomaly-history') loadHistory(false);
  }
  for (const button of topSections) button.addEventListener('click', () => {
    setTopSection(button.getAttribute('aria-expanded') === 'true' ? '' : button.getAttribute('aria-controls'));
  });
  function showProjectName() {
    const select = $('project-context');
    $('nps-project-name').textContent = select.value ? select.selectedOptions[0].textContent : '';
  }
  $('project-context').addEventListener('change', showProjectName);
  new MutationObserver(showProjectName).observe($('project-context'), {childList:true});

  const menus = [...section.querySelectorAll('.nps-menu')];
  function closeMenus(except, restoreFocus=false) {
    for (const menu of menus) {
      if (menu !== except && menu.open) {
        menu.open = false;
        if (restoreFocus) menu.querySelector('summary').focus({preventScroll:true});
      }
    }
  }
  menus.forEach(menu => {
    menu.addEventListener('toggle', () => {
      if (!menu.open) return;
      closeMenus(menu);
      for (const item of menu.querySelectorAll('[data-nps-open]')) item.hidden = $(item.dataset.npsOpen).hidden;
      const list = menu.querySelector('.nps-menu-list');
      if (list.getBoundingClientRect().bottom > window.innerHeight) {
        list.scrollIntoView({block:'nearest', inline:'nearest'});
      }
    });
    menu.addEventListener('click', event => {
      const button = event.target.closest('button');
      if (!button) return;
      const target = button.dataset.npsOpen;
      closeMenus(null, menu.contains(document.activeElement));
      if (!target) return;
      const panel = $(target);
      panel.open = true;
      panel.querySelector('summary')?.focus({preventScroll:true});
      panel.scrollIntoView({block:'nearest'});
    });
    menu.addEventListener('keydown', event => {
      if (event.key === 'Escape' && menu.open) {
        event.preventDefault();
        event.stopPropagation();
        closeMenus(null, true);
      }
    });
  });
  document.addEventListener('click', event => {
    if (!event.target.closest?.('.nps-menu')) closeMenus();
  });
  document.addEventListener('focusin', event => {
    if (!event.target.closest?.('.nps-menu')) closeMenus();
  });
  function showFilters(open) {
    $('anomaly-legend').hidden = !open;
    $('nps-toggle-filters').setAttribute('aria-expanded',String(open));
  }
  $('nps-toggle-filters').addEventListener('click', () => {
    const show = $('anomaly-legend').hidden;
    if (!show && (activeStatusFilter || hideMissing || hideDeleted)) {
      activeStatusFilter = '';
      hideMissing = false;
      hideDeleted = false;
      redraw();
    }
    showFilters(show);
    if (show) $('anomaly-legend').querySelector('button')?.focus({preventScroll:true});
  });
  function showIndicators(show) {
    $('nps-indicators').hidden = !show;
    $('nps-adjust').setAttribute('aria-expanded',String(show));
    $('nps-adjust').textContent = show ? npsText('收起指标','Collapse') : npsText('调整指标','Adjust metrics');
  }
  $('nps-adjust').addEventListener('click',()=>showIndicators($('nps-indicators').hidden));

  // ---------- 第一步：上传 ----------
  const drop = $('anomaly-drop');
  const fileInput = $('anomaly-kpi-file');
  ['dragenter', 'dragover'].forEach((type) => drop.addEventListener(type, (event) => { event.preventDefault(); drop.classList.add('is-over'); }));
  ['dragleave', 'drop'].forEach((type) => drop.addEventListener(type, (event) => { event.preventDefault(); drop.classList.remove('is-over'); }));
  const bundle = $('research-bundle');
  const importStatus = $('research-import-status');
  let pendingFiles = [];
  let undoFocus = null;
  let projectBusy = false;
  let selectingFocus = false;
  let needsReadCheck = false;
  let taskRequest = 0;
  let dateWrite = null;
  let dateSaveError = false;
  const roles = {
    kpi: ['看数表', 'KPI table'], prev: ['前一期', 'Previous wave'],
    tabbook: ['交叉表', 'Tabbook'], verbatims: ['问卷原声', 'Responses'],
    reference: ['往期归因', 'Past report'], skip: ['跳过', 'Skip']
  };

  function suggestRole(name) {
    if (/\.docx$/i.test(name)) return /问卷|questionnaire/i.test(name) ? 'skip' : 'reference';
    if (/\.(csv|txt)$/i.test(name) && /raw|原声|respondent|verbatim|原始数据/i.test(name)) return 'verbatims';
    // QC 整理的 ID+OE 表、Decipher 导出的 zip（CSV + datamap）也是原声
    if (/\.(xlsx|xlsm|zip)$/i.test(name) && /ID\s*\+\s*OE|raw.?data|原声|原始数据|verbatim/i.test(name)) return 'verbatims';
    if (/\.xls[xm]$/i.test(name) && /tab.?book|交叉表|(?:^|[ _-])dp(?:[ _.-]|$)|(?:^|[ _-])TABLE(?:[ _.-]|$)/i.test(name)) return 'tabbook';
    if (/\.(xlsx?|xlsm|xlsb|ods|csv|tsv|txt|xltx|xltm)$/i.test(name)) return /上期|前一期|previous/i.test(name) ? 'prev' : 'kpi';
    return 'skip';
  }

  // 文件名看不出类型时（默认当看数表），再看一眼表头或工作表名
  function roleFromContent(headers, sheets) {
    const columns = (headers || []).map((h) => String(h).trim().replace(/^"|"$/g, ''));
    if (columns.length >= 20 && columns.some((h) => /^(record|uuid|respondent[ ._]?(id|serial)?|sys_respnum|response ?id)$/i.test(h))) return 'verbatims';
    const names = sheets || [];
    if (names.some((n) => /raw ?data|原始数据|原声|verbatim|ID\s*\+\s*OE/i.test(n))) return 'verbatims';
    if (names.some((n) => /交叉表|banner|tab ?book/i.test(n)) || names.filter((n) => /^table ?\d+$/i.test(n)).length >= 3) return 'tabbook';
    return '';
  }
  async function refineRole(item, role) {
    const name = item.name.split('/').pop();
    if (role !== 'kpi' || /看数|KPI|QC|需求|summary/i.test(name)) return role;
    try {
      const size = item.file ? item.file.size : item.entry._data.uncompressedSize;
      if (/\.(csv|tsv|txt)$/i.test(name)) {
        const blob = item.file || await item.entry.async('blob');
        const chunk = await blob.slice(0, 65536).text();
        let headers = [];
        if (window.Papa && typeof window.Papa.parse === 'function') {
          const parsed = window.Papa.parse(chunk, { preview: 1, skipEmptyLines: true });
          headers = Array.isArray(parsed?.data?.[0]) ? parsed.data[0] : [];
        }
        if (!headers.length) {
          const first = chunk.split(/\r?\n/)[0] || '';
          headers = first.split(first.includes('\t') ? '\t' : ',');
        }
        return roleFromContent(headers, []) || role;
      }
      if (/\.xls[xm]$/i.test(name) && size <= 30 * 1048576) {
        await loadZip();
        const book = await window.JSZip.loadAsync(item.file || await item.entry.async('blob'));
        const xml = await book.file('xl/workbook.xml')?.async('string');
        if (!xml) return role;
        const doc = new DOMParser().parseFromString(xml, 'application/xml');
        return roleFromContent([], [...doc.getElementsByTagName('sheet')].map((s) => s.getAttribute('name') || '')) || role;
      }
    } catch (error) { /* 读不了就保留按文件名的判断，用户仍可手动改 */ }
    return role;
  }
  async function loadZip() {
    await loadScriptOnce(
      'jszip.min.js',
      () => Boolean(window.JSZip),
      npsText('ZIP 组件加载失败，请改选文件夹。', 'Could not load ZIP support. Choose a folder.')
    );
  }

  async function receiveFiles(files) {
    if (projectBusy) return;
    if (files.length === 1 && ['kpi', 'prev'].includes(suggestRole(files[0].name)) && !files[0].webkitRelativePath) {
      bundle.hidden = true;
      importStatus.textContent = '';
      lastFile = files[0];
      projectBusy = true;
      try {
        await analyze(true, '', { newFile: true });
        if (lastFileOk) finishUpload();
      }
      finally { projectBusy = false; }
      return;
    }
    projectBusy = true;
    pendingFiles = [];
    bundle.hidden = true;
    importStatus.textContent = npsText('正在识别项目材料…', 'Reading files…');
    try {
      for (const file of files) {
        if (/\.zip$/i.test(file.name)) {
          if (file.size > 512 * 1048576) throw Error(npsText('压缩包超过 512 MB，请选择项目文件夹。', 'Choose a folder for archives over 512 MB.'));
          await loadZip();
          const zip = await window.JSZip.loadAsync(file).catch(() => {
            throw Error(npsText('压缩包不完整或已加密，请重新下载或选择已解压的文件夹。', 'Incomplete or encrypted ZIP. Choose the extracted folder.'));
          });
          for (const entry of Object.values(zip.files)) {
            if (entry.dir || /(^|\/)(~\$|__MACOSX)/.test(entry.name)) continue;
            pendingFiles.push({ name: entry.name, entry });
          }
        } else pendingFiles.push({ name: file.webkitRelativePath || file.name, file });
      }
      if (pendingFiles.length > 500) throw Error(npsText('请选择不超过 500 个文件的子目录。', 'Choose a subfolder with up to 500 files.'));
      const list = $('research-file-list');
      list.replaceChildren();
      for (const item of pendingFiles) {
        const label = document.createElement('label');
        const name = document.createElement('span');
        name.textContent = item.name;
        const select = document.createElement('select');
        for (const [role, titles] of Object.entries(roles)) select.add(new Option(npsText(...titles), role));
        const byName = suggestRole(item.name.split('/').pop());
        select.value = await refineRole(item, byName);
        if (select.value !== byName) label.title = npsText('按表头识别，可在右侧修改', 'Detected from the file contents; change it on the right');
        item.select = select;
        label.append(name, select);
        if (/\.docx$/i.test(item.name)) {
          const scope = document.createElement('select');
          scope.setAttribute('aria-label', npsText('未识别市场的段落归属', 'Market for unrecognised sections') + ' · ' + item.name);
          scope.add(new Option(npsText('自动识别市场', 'Detect market'), ''));
          for (const opt of countrySelect.options) {
            if (opt.value) scope.add(new Option(npsText('未识别时用', 'Fallback · ') + opt.text, opt.value));
          }
          scope.hidden = select.value !== 'reference';
          select.addEventListener('change', () => { scope.hidden = select.value !== 'reference'; });
          item.scope = scope;
          name.append(scope);
        }
        list.append(label);
      }
      bundle.hidden = false;
      importStatus.textContent = npsText('往期归因可选多份，其他材料每类一份。', 'Select multiple past reports and one file per other role.');
    } catch (error) { importStatus.textContent = error.message; }
    finally { projectBusy = false; }
  }

  async function importBundle() {
    if (projectBusy) return;
    projectBusy = true;
    const button = $('research-import');
    button.disabled = true;
    const done = [];
    const warnings = [];
    try {
      const byRole = {};
      const references = [];
      let bytes = 0;
      for (const item of pendingFiles) {
        const role = item.select.value;
        if (role === 'skip') continue;
        if (byRole[role] && role !== 'reference') throw Error(npsText(...roles[role]) + npsText('重复，请只保留一份。', ' selected twice.'));
        const fileBytes = item.file ? item.file.size : item.entry._data.uncompressedSize;
        if (role === 'reference') {
          if (!/\.docx$/i.test(item.name) || fileBytes > 512 * 1048576) throw Error(npsText('请选择不超过 512 MB 的 Word 归因稿。','Choose a Word report up to 512 MB.'));
          references.push(item);
          continue;
        }
        bytes += fileBytes;
        if (bytes > 512 * 1048576) throw Error(npsText('所选材料超过 512 MB，请分开导入。', 'Selected files exceed 512 MB.'));
        byRole[role] = item;
      }
      if (!byRole.kpi && (!currentRun || byRole.prev)) throw Error(npsText('请选择本期看数表。', 'Choose the current KPI table.'));
      const read = async (item) => item.file || new File([await item.entry.async('blob')], item.name.split('/').pop());
      if (byRole.kpi) {
        const prev = new DataTransfer();
        if (byRole.prev) prev.items.add(await read(byRole.prev));
        $('anomaly-kpi-file-prev').files = prev.files;
        syncBrandField(false);
        lastFile = await read(byRole.kpi);
        await analyze(true, '', {newFile: true});
        if (!lastFileOk) throw Error(npsText('请检查看数表的识别提示。', 'Check the KPI table error.'));
        done.push(npsText(...roles.kpi));
        byRole.kpi.select.value = 'skip';
        if (byRole.prev) byRole.prev.select.value = 'skip';
      }
      const run = currentRun;
      for (const kind of ['tabbook', 'verbatims']) {
        if (!byRole[kind]) continue;
        if (run !== currentRun) throw Error(npsText('项目已切换，请重新选择材料。', 'Project changed. Select files again.'));
        importStatus.textContent = npsText('正在读取 ', 'Reading ') + byRole[kind].name;
        const file = await read(byRole[kind]);
        {
          const row = ddRow(kind);
          const dt = new DataTransfer();
          dt.items.add(file);
          row.querySelector('[data-dd-file]').files = dt.files;
          const success = await runDdAction(row, row.querySelector('[data-dd-act="import"]'));
          if (!success) throw Error(row.querySelector('[data-dd-status]').textContent);
        }
        done.push(npsText(...roles[kind]));
        byRole[kind].select.value = 'skip';
      }
      for (const [index, item] of references.entries()) {
        if (currentRun !== run) throw Error(npsText('项目已切换，请重新选择材料。','Project changed. Select files again.'));
        importStatus.textContent = npsText('正在读取往期归因 ', 'Reading report ') + (index+1) + '/' + references.length + ' · ' + item.name;
        try {
          const result = await loadPlan('', await read(item), item.scope?.value || '', true);
          if (!result) throw Error(npsText('项目已切换', 'Project changed'));
          if (result.warning) warnings.push(item.name + ' · ' + result.warning);
          else item.select.value = 'skip';
          done.push(npsText('往期归因 ', 'Past report ') + result.imported + npsText(' 段',' entries'));
        } catch (err) { warnings.push(item.name + ' · ' + err.message); }
      }
      if (references.length) await loadPlan('');
      if (warnings.length) {
        importStatus.textContent = [done.join(' · '), ...warnings].filter(Boolean).join(' ｜ ');
        return;
      }
      if (!done.length) throw Error(npsText('请选择要导入的材料。', 'Select at least one file.'));
      bundle.hidden = true;
      pendingFiles = [];
      importStatus.textContent = npsText('已导入 ', 'Imported ') + done.join(' · ');
      if (byRole.kpi) finishUpload();
    } catch (error) {
      importStatus.textContent = (done.length ? done.join(' · ') + ' ✓  ' : '') + error.message;
    } finally {
      button.disabled = false;
      projectBusy = false;
    }
  }

  $('research-import').addEventListener('click', importBundle);
  $('research-folder').addEventListener('change', (event) => {
    receiveFiles([...event.target.files]);
    event.target.value = '';
  });

  let planSequence = 0;
  let planTimer = 0;
  let matchedRun = '';
  let lastSelection = '';
  let focusTimer = 0;
  let selectionEdited = false;
  let appliedNote = '';
  let focusPending = null;
  let autoBase = null;
  let matchSeq = 0;
  const projectId = () => $('project-context')?.value || '';
  const planKey = () => currentRun?.run_id + ':' + projectId() + ':' + [...picked].sort().join('|');
  function historyHtml(cases) {
    return cases.map(c => '<p><b>' + esc([c.market?.toUpperCase() || npsText('市场待核对', 'Unknown market'), c.period, c.brand,
      c.origin === 'CS' ? npsText('CS 已确认','Confirmed edit') : c.origin === '项目精选' ? npsText('项目精选','Project selection') : ''].filter(Boolean).join(' · ')) +
      '</b><br>' + esc(c.text) + '<br><span class="case-source">' +
      esc([c.source, c.location].filter(Boolean).join(' · ')) + '</span></p>').join('');
  }
  async function loadPlan(note, reference, market = '', indexOnly = false) {
    clearTimeout(planTimer);
    const ticket = ++planSequence;
    const run = currentRun;
    const form = new FormData();
    form.set('run_id', run.run_id);
    form.set('note', note);
    if (projectId()) form.set('project_id', projectId());
    for (const id of picked) form.append('selected', id);
    if (reference) {
      form.set('reference', reference);
      form.set('reference_market', market);
    }
    if (indexOnly) form.set('index_only','1');
    const result = await api('/api/anomaly/research-plan', {method: 'POST', body: form});
    if (currentRun !== run) return;
    if (indexOnly) return result;
    if (ticket !== planSequence) return;
    matchedRun=result.count ? run.run_id : '';
    run.writing_source = result.filename;
    run.writing_count = result.count;
    if (reference) insight?.follow();
    const status = $('research-focus-status');
    if (note && result.ids.length) {
      const before = autoBase || new Set(picked);
      const next = new Set(result.ids);
      for (const o of run.focus_options) {
        if (o.is_cs && o.question !== 'NPS' && before.has(o.id)) next.add(o.id);
      }
      undoFocus = before;
      autoBase = before;
      picked = next;
      const changed = picked.size !== before.size || [...picked].some(id=>!before.has(id));
      $('research-undo').hidden = !changed;
      lastSelection=planKey();
      $('anomaly-pick-search').value = '';
      section.querySelector('[data-pick-tab="rec"]').click();
      status.textContent = changed ? npsText('已按描述调整指标', 'Selection updated from your focus') : '';
    } else if (note) {
      if (autoBase) {
        picked = new Set(autoBase);
        lastSelection = planKey();
        drawPick();
      }
      $('research-undo').hidden = true;
      status.textContent = npsText('没有匹配到新指标，保留原选择。','No new matches. Your selection is unchanged.');
    }
    const samples = $('research-examples');
    const ideas = result.ideas || [];
    samples.hidden = !result.count && !ideas.length && !result.warning;
    $('research-ideas').innerHTML = ideas.length ? '<b>' + esc(npsText('待核查的假设', 'Hypotheses to check')) +
      '</b><ul>' + ideas.map(text => '<li>' + esc(text) + '</li>').join('') + '</ul>' : '';
    const title = [];
    if (ideas.length) title.push(npsText('搜索方向 ', 'Search ideas ') + ideas.length);
    if (result.count) title.push(npsText('历史库 ', 'Library ') + result.count, result.template);
    if (result.project_count) title.push(npsText('含项目精选 ', 'From project ') + result.project_count);
    $('research-source').textContent = title.filter(Boolean).join(' · ') || npsText('往期归因','Past reports');
    $('research-search-mode').textContent = [result.warning, result.count ? result.mode : ''].filter(Boolean).join(' · ');
    $('research-matches').innerHTML = historyHtml(result.examples) || (result.count ?
      esc(npsText('没有同平台、同指标方向的参考段落。', 'No matching examples.')) : '');
    lastSelection=planKey();
    return result;
  }
  function markManualSelection() {
    clearTimeout(focusTimer);
    ++matchSeq;
    ++planSequence;
    focusPending = null;
    selectionEdited = true;
    autoBase = undoFocus = null;
    $('research-undo').hidden = true;
    $('research-focus-status').textContent = '';
    $('research-match').disabled = false;
    $('research-match').hidden = !$('anomaly-focus-note').value.trim();
  }
  // Match only against this survey. No news or model request is launched by typing.
  async function matchFocus(force=false) {
    clearTimeout(focusTimer);
    const note = $('anomaly-focus-note').value.trim();
    if (!currentRun || !note || (!force && (selectionEdited || appliedNote === note))) return;
    if (focusPending?.note === note) return focusPending.task;
    const request = ++matchSeq;
    const status = $('research-focus-status');
    const btn = $('research-match');
    btn.disabled = true;
    status.textContent = npsText('正在匹配指标…','Matching metrics…');
    const task = loadPlan(note).then(result => {
      if (request !== matchSeq || !result) return;
      appliedNote = note;
      selectionEdited = false;
      btn.hidden = true;
    }).catch(error => {
      if (request !== matchSeq) return;
      status.textContent = npsText('无法匹配，保留已选指标。','Could not match. Current selection kept.') + ' ' + error.message;
      btn.hidden = false;
    }).finally(() => {
      if (request === matchSeq) {
        focusPending = null;
        btn.disabled = false;
      }
    });
    focusPending = {note,task};
    return task;
  }
  function scheduleMatch() {
    const note = $('anomaly-focus-note').value.trim();
    const status = $('research-focus-status');
    clearTimeout(focusTimer);
    clearTimeout(planTimer);
    ++planSequence;
    ++matchSeq;
    focusPending = null;
    $('research-match').disabled = false;
    $('research-match').hidden = !selectionEdited || !note;
    status.textContent = '';
    if (selectionEdited) return;
    if (!note) {
      appliedNote = '';
      if (autoBase) {
        picked = new Set(autoBase);
        autoBase = undoFocus = null;
        $('research-undo').hidden = true;
        drawPick();
      }
      refreshExamples();
      return;
    }
    focusTimer = setTimeout(()=>matchFocus(), 520);
  }
  $('research-match').addEventListener('click',()=>matchFocus(true));
  $('research-undo').addEventListener('click', () => {
    if (undoFocus) picked = new Set(undoFocus);
    markManualSelection();
    drawPick();
    refreshExamples();
  });
  function refreshExamples() {
    if (!currentRun) return;
    if (focusPending) return;
    lastSelection=planKey();
    loadPlan('').catch(error => { $('research-focus-status').textContent = error.message; });
  }
  $('research-refresh').addEventListener('click', refreshExamples);


  $('research-folder-btn').addEventListener('click', () => $('research-folder').click());
  drop.addEventListener('drop', event => receiveFiles([...event.dataTransfer.files]));
  fileInput.addEventListener('change', () => {
    const selected = [...fileInput.files];
    fileInput.value = '';
    if (selected.length) receiveFiles(selected);
  });
  $('anomaly-analyze-form').addEventListener('submit', (event) => {
    event.preventDefault();
    if (currentRun && !fileOptDirty && ($('anomaly-min-gap') || $('anomaly-study-context'))) {
      applyCurrentSettings();
    } else if (currentRun && lastFile && lastFileOk) {
      analyze(false, currentRun.country_code, { sameFile: true });
    } else if (currentRun && (!fileOptDirty || currentRun.has_upload_file)) {
      applyCurrentSettings();
    } else {
      analyze(true, '', { newFile: true });
    }
  });

  // 上传后再改选项：阈值/研究背景可直接按已存储数据即时重算，无需重新拖入文件；换工作表/平台/长线对比期优先读已上传文件，只有文件不在服务器或换前一期文件才需重传。
  function markOptionsDirty(event) {
    if (!currentRun) return;
    const elId = event && event.target && event.target.id;
    const isFileOpt = elId === 'anomaly-sheet-name' || elId === 'anomaly-brand' || elId === 'anomaly-kpi-file-prev' || elId === 'anomaly-long-baseline';
    if (isFileOpt) fileOptDirty = true;
    const btn = $('anomaly-analyze-btn');
    const canReanalyzeOnServer = !!(currentRun && currentRun.has_upload_file && elId !== 'anomaly-kpi-file-prev');
    if (fileOptDirty && !lastFile && !canReanalyzeOnServer) {
      optionsDirty = false;
      btn.hidden = true;
      $('anomaly-analyze-status').textContent = '需重新拖入文件后生效。';
      return;
    }
    optionsDirty = true;
    btn.hidden = false;
    btn.textContent = (fileOptDirty && (lastFile || canReanalyzeOnServer)) ? '按当前设置重新识别' : '应用当前阈值并更新推荐';
    btn.classList.add('is-attn');
    $('anomaly-analyze-status').innerHTML = '<span style="color:#8a600f">设置已修改，点「' + esc(btn.textContent) + '」或继续后生效。</span>';
  }
  ['anomaly-sheet-name', 'anomaly-brand', 'anomaly-long-baseline', 'anomaly-min-gap', 'anomaly-min-segment-gap', 'anomaly-study-context', 'anomaly-field-start', 'anomaly-field-end'].forEach((id) => {
    const el = $(id);
    if (el) el.addEventListener('change', markOptionsDirty);
  });
  async function applyCurrentSettings(forcedCountry) {
    if (!currentRun) return false;
    const btn = $('anomaly-analyze-btn');
    const statusEl = $('anomaly-analyze-status');
    if (btn) btn.disabled = true;
    if (statusEl) statusEl.textContent = '正在按新设置更新推荐指标…';
    try {
      const payload = await api('/api/anomaly/update-settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          run_id: currentRun.run_id,
          min_gap: Number($('anomaly-min-gap').value || 2),
          min_segment_gap: Number($('anomaly-min-segment-gap').value || 5),
          study_context: $('anomaly-study-context').value.trim(),
          sheet_name: $('anomaly-sheet-name') ? $('anomaly-sheet-name').value.trim() : '',
          brand: $('anomaly-brand') ? $('anomaly-brand').value.trim() : '',
          long_baseline: $('anomaly-long-baseline') ? $('anomaly-long-baseline').value.trim() : '',
          country_code: forcedCountry || currentRun.country_code,
          confirm_country: !!forcedCountry,
          field_dates_estimated: !!currentRun.field_dates_estimated,
          field_start: $('anomaly-confirm-start') ? $('anomaly-confirm-start').value : (currentRun.field_start || ''),
          field_end: $('anomaly-confirm-end') ? $('anomaly-confirm-end').value : (currentRun.field_end || ''),
        }),
      });
      Object.assign(currentRun, payload.run);
      store('anomalyLastRun:' + currentRun.country_code, currentRun.run_id);
      store(LAST_COUNTRY_KEY, currentRun.country_code);
      $('anomaly-country-hidden').value = currentRun.country_code;
      picked = defaultPicked(currentRun);
      recShown = new Set();
      renderConfirm(currentRun);
      syncLongBaselineOptions(currentRun);
      drawPick();
      if (payload.coverage) renderCoverage(payload.coverage);
      loadTasks();
      optionsDirty = false;
      fileOptDirty = false;
      if (btn) {
        btn.classList.remove('is-attn');
        btn.hidden = !lastFile;
        btn.textContent = '按当前设置重新识别';
      }
      if (statusEl) statusEl.innerHTML = '<span style="color:#15803d">✓ 已按当前设置更新推荐指标与国家口径</span>';
      renderContextStrip();
      return true;
    } catch (error) {
      if (statusEl) statusEl.innerHTML = '<span style="color:#b42318">更新设置失败：' + esc(error.message || '请重试') + '</span>';
      return false;
    } finally {
      if (btn) btn.disabled = false;
    }
  }
  // “两期文件属于哪个平台”只在上传了前一期文件时显示（单品牌两期汇总表没有平台名，才需要填）
  function syncBrandField(forceShow) {
    const wrap = $('anomaly-brand-wrap');
    const prev = $('anomaly-kpi-file-prev');
    if (!wrap) return;
    const show = !!forceShow || !!(prev && prev.files && prev.files.length) || !!$('anomaly-brand').value.trim();
    wrap.hidden = !show;
    if (show && forceShow) {
      const details = wrap.closest('details');
      if (details) details.open = true;
      $('anomaly-brand').focus();
    }
  }
  $('anomaly-kpi-file-prev').addEventListener('change', (event) => {
    syncBrandField(false);
    if (currentRun && lastFile && lastFileOk) analyze(false, currentRun.country_code, { sameFile: true });
    else markOptionsDirty(event);
  });

  function syncPreUploadDateFields() {
    // 识别后访问期只在确认卡里改，导入选项里的日期框收起，避免两处口径不一致。
    const hasRun = !!currentRun;
    section.querySelectorAll('.nps-pre-only').forEach((el) => { el.hidden = hasRun; });
    section.querySelectorAll('.nps-post-only').forEach((el) => { el.hidden = !hasRun; });
  }

  async function analyze(autoCountry, forcedCountry, opts) {
    opts = opts || {};
    if (opts.newFile) lastFileOk = false;
    if (!lastFile) { $('anomaly-analyze-status').textContent = '请先拖入或选择文件'; return; }
    const form = new FormData($('anomaly-analyze-form'));
    form.set('kpi_file', lastFile, lastFile.name);
    form.set('auto_country', autoCountry ? '1' : '0');
    if (forcedCountry) form.set('country_code', forcedCountry);
    if (currentRun) {
      // 已有识别结果时，访问期以确认卡为准：同一文件重新识别沿用你确认过的日期；换新文件则重新推定。
      form.delete('field_start');
      form.delete('field_end');
      if (opts.sameFile) {
        if (currentRun.field_start) form.set('field_start', currentRun.field_start);
        if (currentRun.field_end) form.set('field_end', currentRun.field_end);
        if (currentRun.field_dates_estimated) form.set('field_dates_estimated', '1');
      }
    }
    drop.classList.add('is-busy');
    drop.classList.remove('is-failed', 'is-loaded');
    $('anomaly-drop-title').replaceChildren(npsText("正在识别：", "Reading "), lastFile.name); // 文件名单独一段，切换语言时前缀能跟着换
    $('anomaly-drop-sub').textContent = npsText("识别平台、比较期、CS 标注…", "Detecting platforms, periods and CS requests\u2026");
    $('anomaly-analyze-status').textContent = '';
    let ok = false;
    try {
      const payload = await api('/api/anomaly/analyze', { method: 'POST', body: form });
      renderRun(payload.run, { coverage: payload.coverage, keepInputs: !opts.newFile });
      ok = true;
      lastFileOk = true;
      optionsDirty = false;
      fileOptDirty = false;
      $('anomaly-analyze-btn').classList.remove('is-attn');
      $('anomaly-analyze-btn').textContent = '按当前设置重新识别';
      if (!opts.newFile || needsReadCheck) $('anomaly-confirm-card').scrollIntoView({block:'nearest'});
    } catch (error) {
      const stale = currentRun ? '（下方仍是上一次的识别结果）' : '';
      $('anomaly-analyze-status').innerHTML = '<span style="color:#b42318">识别失败：' + esc(error.message) + esc(stale) + '</span>';
      if (/品牌名称|平台名/.test(String(error.message || ''))) syncBrandField(true);
    } finally {
      drop.classList.remove('is-busy');
      drop.classList.toggle('is-failed', !ok);
      drop.classList.toggle('is-loaded', ok);
      $('anomaly-drop-title').replaceChildren(ok ? npsText("已上传：", "Uploaded ") : npsText("识别失败：", "Could not read "), lastFile.name);
      $('anomaly-drop-sub').textContent = ok ? npsText("换一个文件：再次拖入或点击这里", "Choose another file or drop it here") : npsText("检查文件后可点「按当前设置重新识别」重试，或拖入另一个文件", "Check the file and try again, or choose another file.");
      $('anomaly-analyze-btn').hidden = !lastFile;
    }
  }

  function finishUpload() {
    if (!currentRun || needsReadCheck) return;
    goStep(1);
    if (window.matchMedia('(pointer: fine)').matches) $('anomaly-focus-note').focus({preventScroll:true});
  }
  function needsConfirmation(run) {
    const dates = activeFieldDates(run);
    return !!(run.country_needs_confirmation || !dates.start || !dates.end || !periodLabel(run)
      || (run.warnings || []).some(w => isKeyReadWarning(w) && !/都不显著|无法计算显著性/.test(w)));
  }
  function periodLabel(run) {
    const rows = run.kpi_rows || run.records || [];
    const sample = rows.find((r) => (!r.segment || r.segment === 'Total') && r.question_id === 'NPS') || rows[0] || {};
    if (!sample.curr_period) return '';
    return [...new Set([sample.prev_period, sample.curr_period].filter(Boolean))].join(' → ');
  }

  // 去年同期的写法（26Q4 → 25Q4），旧记录没有 long_term 时用
  function lastYearLabel(label) {
    const m = /^(\d{2}|\d{4})([QH][1-4])$/i.exec(String(label || '').trim());
    if (!m) return '';
    return String(Number(m[1]) - 1).padStart(m[1].length, '0') + m[2];
  }
  // 长线看用了哪一期：新记录看 run.long_term；旧记录按 kpi_rows 里的期次推断
  function longTermInfo(run) {
    const rows = (run && (run.kpi_rows || run.records)) || [];
    const sample = rows.find((r) => (!r.segment || r.segment === 'Total') && r.question_id === 'NPS') || rows[0] || {};
    const lt = (run && run.long_term) || {};
    const withBase = rows.find((r) => r.baseline_period && r.baseline != null);
    const prev = lt.prev || sample.prev_period || '';
    const curr = lt.curr || sample.curr_period || '';
    return {
      known: !!lt.curr,
      baseline: lt.baseline || (withBase ? withBase.baseline_period : ''),
      prev, curr,
      periods: (lt.periods && lt.periods.length) ? lt.periods : [prev, curr].filter(Boolean),
      how: lt.how || '',
      yoy: lt.yoy || lastYearLabel(curr),
      candidates: lt.candidates || [],
    };
  }
  // 整份表没有长线看的原因
  function noLongReason(info) {
    return info.known && info.periods.length <= 2
      ? npsText('表里只有 ' + info.periods.join('、') + ' 两期，没有更早的一期', 'The table only has ' + info.periods.join(' and ') + ', with no earlier period')
      : npsText('表里没有比 ' + (info.prev || '上一期') + ' 更早的一期', 'The table has no period before ' + (info.prev || 'the previous one'));
  }
  function longTermHtml(run) {
    const info = longTermInfo(run);
    const muted = (text) => '<span style="font-weight:400;color:#606c7d;font-size:13px">' + esc(text) + '</span>';
    if (!info.curr) return muted('—');
    if (info.how === 'off') return muted(npsText('不做（只比上一期）', 'Off (previous period only)'));
    if (info.baseline) {
      const why = {
        yoy: npsText('去年同期', 'same period last year'),
        preferred: npsText('按「高级设置」指定', 'set in Advanced settings'),
        nearest: info.yoy ? npsText('表里没有去年同期 ' + info.yoy + '，用最接近一年前的一期', 'no ' + info.yoy + ' in the table; using the period closest to a year earlier') : npsText('最接近一年前的一期', 'closest period to a year earlier'),
        earliest: npsText('表里最早的一期', 'earliest period in the table'),
      }[info.how] || '';
      const others = info.candidates.filter((c) => c !== info.baseline);
      return esc(info.baseline + ' → ' + info.curr) + (why ? ' ' + muted('（' + why + '）') : '')
        + (others.length ? '<div style="margin-top:2px">' + muted(npsText(
          '另有 ' + others.length + ' 个更早期次，可在「高级设置」改长线对比期。',
          others.length + ' earlier period(s) available; change it under Advanced settings.')) + '</div>' : '');
    }
    return info.yoy ? '<span style="color:#b54708">' + npsText('缺 ' + info.yoy, 'No ' + info.yoy) + '</span>'
      : '<span style="color:#b54708">' + npsText('没有', 'None') + '</span> ' + muted(noLongReason(info));
  }
  function syncLongBaselineOptions(run) {
    const list = $('anomaly-long-baseline-options');
    if (!list) return;
    const candidates = ((run && run.long_term && run.long_term.candidates) || []).slice().reverse();
    list.innerHTML = ['不做'].concat(candidates).map((c) => '<option value="' + esc(c) + '"></option>').join('');
  }

  function activeFieldDates(run) {
    const target = run || currentRun || {};
    return {
      start: target.field_start || target.inferred_field_start || '',
      end: target.field_end || target.inferred_field_end || '',
      inferred: !!target.field_dates_estimated || (!target.field_start && !!(target.inferred_field_start && target.inferred_field_end)),
    };
  }

  // 改了比较期（占位数据、后一期没数据）、长线对比期找不到、两期相同、无法算显著性、全部不显著等
  const KEY_READ_WARNING_RE = /疑似占位数据|还没有数据，这次比较的是|数值完全相同|期次名相同|都不显著|无法计算显著性|无法比较全体结果|长线对比期|数值超过 100|数值不在 0/;
  function isKeyReadWarning(text) { return KEY_READ_WARNING_RE.test(String(text || '')); }
  // 解读提示（NPS 与二级指标方向核对、分人群波动分级）：不是读表问题，展开显示但不要求确认
  const READING_HINT_RE = /^NPS 与二级指标方向核对|^分人群 NPS 波动/;

  // 有 CS 指定项时优先选中它们。仅在无指定项时限制自动推荐数量。
  const DEFAULT_PICK_CAP = 40;
  function cappedRecommended(options) {
    const rec = (options || []).filter((o) => o.recommended && o.question !== 'NPS');
    if (rec.length <= DEFAULT_PICK_CAP) return rec;
    // 超过上限时的取舍：全体优先、本期优先，再看是否达到 95% 显著，最后看变化大小
    const rank = (o) => [isTotalSeg(o.segment) ? 0 : 1, o.horizon === 'current' ? 0 : 1,
      o.significance === '达到95%显著' ? 0 : 1, -Math.abs(Number(o.gap) || 0)];
    return rec.slice().sort((a, b) => {
      const ra = rank(a); const rb = rank(b);
      return ra[0] - rb[0] || ra[1] - rb[1] || ra[2] - rb[2] || ra[3] - rb[3];
    }).slice(0, DEFAULT_PICK_CAP);
  }
  function renderConfirm(run) {
    clearTimeout(confirmDateTimer);
    confirmDateTimer = 0;
    const options = run.focus_options || [];
    const csCount = options.filter((o) => o.is_cs && o.question !== 'NPS').length;
    const recCount = cappedRecommended(options).length;
    const rows = run.kpi_rows || run.records || [];
    const npsChips = rows.filter((r) => (!r.segment || r.segment === 'Total') && r.question_id === 'NPS').map((r) => {
      const g = Number(r.gap) || 0;
      return '<span class="nps-chip ' + (g > 0 ? 'up' : g < 0 ? 'down' : '') + '">' + (g ? '<span class="arr">' + (g > 0 ? '▲' : '▼') + '</span>' : '') + esc(r.brand) + ' NPS ' + esc(pt(g).replace(' ', '')) + '</span>';
    }).join('') || (run.brands || []).map((b) => '<span class="nps-chip">' + esc(b) + '</span>').join('');
    const countryOptions = Array.from(countrySelect.options).map((o) => '<option value="' + esc(o.value) + '"' + (o.value === run.country_code ? ' selected' : '') + '>' + esc(o.textContent) + '</option>').join('');
    const dates = activeFieldDates(run);
    const period = periodLabel(run);
    // 访问期决定新闻截止日：按季度推定的范围很宽，会把调研之后的事件当成解释，所以醒目提示改成实际日期
    const dateHint = !dates.start || !dates.end ? npsText('请填写访问期','Enter the fieldwork dates') : '';
    const warnings = (run.warnings || []).filter(Boolean);
    // 会改变比较期、或限制报告措辞的提示单独放出来，其余仍折叠
    const keyWarnings = warnings.filter(isKeyReadWarning);
    const readingHints = warnings.filter((w) => !isKeyReadWarning(w) && READING_HINT_RE.test(w));
    const minorWarnings = warnings.filter((w) => !isKeyReadWarning(w) && !READING_HINT_RE.test(w));
    const dateInputs = '<span class="nps-date-pair"><input type="date" id="anomaly-confirm-start" aria-label="'+npsText('访问期开始日','Fieldwork start')+'" value="' + esc(dates.start) + '"><span>–</span><input type="date" id="anomaly-confirm-end" aria-label="'+npsText('访问期结束日','Fieldwork end')+'" value="' + esc(dates.end) + '"></span>';
    $('anomaly-confirm-card').hidden = false;
    $('anomaly-confirm-card').innerHTML =
      '<h3>' + (run.country_needs_confirmation ? npsText('请确认国家或地区', 'Confirm the market')
        : !period ? npsText('请核对比较期和访问日期', 'Check the comparison period and dates')
        : dateHint || (keyWarnings.length ? npsText('请核对识别结果', 'Review the imported data') : npsText('项目资料', 'Project details'))) + '</h3>'
      + '<dl class="nps-kv"><dt><label for="anomaly-confirm-country">' + npsText("国家", "Country") + '</label></dt><dd><select id="anomaly-confirm-country">' + countryOptions + '</select></dd>'
      + '<dt>' + npsText("比较期", "Comparison period") + '</dt><dd>' + (period ? esc(period) : npsText('未识别到期次名，请核对表头','Period unknown. Check the column headers.')) + '</dd>'
      + (period ? '<dt>' + npsText("长线看", "Long-term view") + '</dt><dd>' + longTermHtml(run) + '</dd>' : '')
      + '<dt>' + npsText("平台", "Platform") + '</dt><dd>' + npsChips + '</dd>'
      + '<dt>' + npsText("解释范围", "Scope") + '</dt><dd>' + (csCount ? npsText('CS 标注 '+csCount+' 项',csCount+(csCount === 1 ? ' CS request' : ' CS requests')) : npsText('默认推荐 '+recCount+' 项',recCount+(recCount === 1 ? ' suggested metric' : ' suggested metrics'))) + '</dd>'
      + '<dt>' + npsText("问卷访问期", "Fieldwork dates") + '</dt><dd>' + dateInputs
      + '<span id="anomaly-confirm-date-hint">' + (dates.inferred ? npsText('按季度推定，可修改', 'Estimated from the wave') : dateHint) + '</span></dd></dl>'
      + (keyWarnings.length ? '<div class="nps-note warn">' + keyWarnings.map(w => '<div>' + esc(w) + '</div>').join('') + '</div>' : '')
      + (readingHints.length ? '<div class="nps-note info"><b>' + npsText('解读提示', 'Reading notes') + '</b>' + readingHints.map(w => '<div>' + esc(w) + '</div>').join('') + '</div>' : '')
      + (minorWarnings.length ? '<details class="nps-more"><summary>'+ npsText('读表提示 ', 'Import notes ') + minorWarnings.length + '</summary>' + minorWarnings.map(w => '<p>' + esc(w) + '</p>').join('') + '</details>' : '')
      + '<div class="nps-sticky-go"><button class="nps-btn primary" type="button" id="anomaly-confirm-go">' + npsText("确认并继续", "Continue") + '</button></div>';
    $('anomaly-confirm-country').addEventListener('change', async (event) => {
      const code = event.target.value;
      $('anomaly-country-hidden').value = code;
      if (lastFile && lastFileOk) await analyze(false, code, { sameFile: true });
      else await applyCurrentSettings(code);
    });
    function syncConfirmDates() {
      if (!currentRun) return;
      let s = $('anomaly-confirm-start').value;
      let e = $('anomaly-confirm-end').value;
      if (s && e && s > e) { const tmp = s; s = e; e = tmp; $('anomaly-confirm-start').value = s; $('anomaly-confirm-end').value = e; }
      currentRun.field_start = s;
      currentRun.field_end = e;
      currentRun.field_dates_estimated = false;
      const dateHintEl = $('anomaly-confirm-date-hint');
      if (dateHintEl) dateHintEl.textContent = s && e ? '' : npsText('请补全起止日期','Enter both dates');
      dateSaveError = !(s && e);
      userToggledAutoCrawl = false;
      clearTimeout(confirmDateTimer);
      confirmDateTimer = 0;
      if (!s || !e) return;
      confirmDateTimer = setTimeout(() => {
        confirmDateTimer = 0;
        if (!currentRun) return;
        loadTasks();
        dateWrite = persistConfirmDates(s, e);
      }, 180);
    }
    // 只存日期，不重算推荐、不改勾选；刷新页面或从历史打开时沿用改过的时间范围
    async function persistConfirmDates(s, e, estimated) {
      const runId = currentRun && currentRun.run_id;
      if (!runId) return false;
      dateSaveError = false;
      confirmDateSeq += 1;
      const seq = confirmDateSeq;
      try {
        const payload = await api('/api/anomaly/update-settings', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ run_id: runId, field_start: s, field_end: e, field_dates_estimated: !!estimated }),
        });
        if (seq !== confirmDateSeq || !currentRun || currentRun.run_id !== runId) return;
        if (payload.run) {
          currentRun.field_start = payload.run.field_start || '';
          currentRun.field_end = payload.run.field_end || '';
          currentRun.field_dates_estimated = !!payload.run.field_dates_estimated;
        }
        if (payload.coverage) renderCoverage(payload.coverage);
        return true;
      } catch (error) {
        if (seq !== confirmDateSeq) return false;
        dateSaveError = true;
        const statusEl = $('anomaly-analyze-status');
        if (statusEl) statusEl.innerHTML = '<span style="color:#b42318">新闻时间范围没保存上：' + esc(error.message || '请重试') + '</span>';
      }
    }
    $('anomaly-confirm-start').addEventListener('change', syncConfirmDates);
    $('anomaly-confirm-end').addEventListener('change', syncConfirmDates);
    $('anomaly-confirm-go').addEventListener('click', async (event) => {
      const control = event.currentTarget;
      if (control.disabled || projectBusy) return;
      const start = $('anomaly-confirm-start');
      const end = $('anomaly-confirm-end');
      if (!start.value || !end.value) {
        $('anomaly-confirm-date-hint').textContent = npsText('请补全起止日期', 'Enter both dates');
        (!start.value ? start : end).focus();
        return;
      }
      const run = currentRun;
      control.disabled = true;
      try {
        if (confirmDateTimer || dateSaveError || !run.field_start || !run.field_end) {
          clearTimeout(confirmDateTimer);
          confirmDateTimer = 0;
          dateWrite = persistConfirmDates(start.value, end.value, activeFieldDates(run).inferred);
        }
        if (dateWrite && !await dateWrite) return;
        if (run !== currentRun) return;
        if (currentRun.country_needs_confirmation) {
          const code = $('anomaly-confirm-country').value;
          if (!await applyCurrentSettings(code)) return;
        }
        if (optionsDirty) {
          let applied = true;
          if (!fileOptDirty || (currentRun && currentRun.has_upload_file)) {
            // 服务器上有上传的文件：工作表、平台名、长线对比期都能直接按已上传文件重读
            applied = await applyCurrentSettings();
          } else if (lastFile) {
            await analyze(false, currentRun.country_code, { sameFile: true });
            applied = !optionsDirty;
          }
          if (!applied) return;
        }
        needsReadCheck = false;
        if (dateWrite) loadTasks();
        dateWrite = null;
        goStep(1);
      } finally {control.disabled = false;}
    });
  }

  // ---------- 第二步：勾选 ----------
  function isTotalSeg(seg) { return !seg || /^(Total|全体|总体|整体)$/i.test(String(seg).trim()); }
  // 列表按平台分组，组标题已有平台名，每行只写指标；变化幅度放在右侧小标签
  function sentenceHtml(o) {
    return (o.horizon === 'long' ? '<span class="nps-tag">长线 ' + esc(o.period) + '</span> ' : '')
      + '<b>' + esc(o.clean_label || o.label) + '</b>';
  }
  function gapHtml(o) {
    const g = Number(o.gap) || 0;
    return '<span class="nps-gap ' + (g > 0 ? 'up' : g < 0 ? 'down' : '') + '">'
      + (g > 0 ? '▲ ' : g < 0 ? '▼ ' : '') + esc(g ? pt(g) : '持平') + '</span>';
  }
  function syncReportEnabled() {
    const btn = $('anomaly-report-btn');
    const status = $('anomaly-report-status');
    const empty = !picked.size && !$('anomaly-focus-note').value.trim();
    btn.disabled = empty || !!reportAbort || selectingFocus || hasPendingReport() || hasPendingCrawl();
    if (empty) { status.dataset.hint = '1'; status.textContent = npsText("请至少勾选一项指标，或填写补充研究重点。", "Select a metric or enter a research focus."); }
    else if (status.dataset.hint) { delete status.dataset.hint; status.textContent = ''; }
    syncReportButtonLabel();
  }
  function reportSourcePlan() {
    const source = $('anomaly-task-select').value || '__auto__';
    const crawl = source !== '__survey_only__'
      && $('anomaly-auto-crawl').checked && !$('anomaly-coverage-card').hidden;
    const autoEmpty = source === '__auto__' && newsInventory && !newsInventory.articles && !newsInventory.supplements;
    const surveyOnly = source === '__survey_only__' || (!crawl && !!autoEmpty);
    return { crawl, surveyOnly, source: surveyOnly ? '__survey_only__' : source };
  }

  function syncReady() {
    insight?.preview();
    const box = $('anomaly-ready');
    const plan = reportSourcePlan();
    const summary = $('nps-source-summary');
    const range = latestCoverage?.crawl_start && latestCoverage?.crawl_end
      ? latestCoverage.crawl_start + ' – ' + latestCoverage.crawl_end : '';
    summary.textContent = plan.crawl ? npsText('联网补查','Search online')
      : plan.surveyOnly ? npsText('仅用项目材料','Survey only')
      : plan.source !== '__auto__' ? npsText('指定任务','Selected task')
      : newsInventory ? npsText('自动匹配已有新闻','Saved news') : npsText('检查中…','Checking…');
    box.textContent = plan.crawl ? npsText('将联网查找新闻 ','Search online ') + range : '';
    box.hidden = !box.textContent;
    renderContextStrip();
  }
  function describeSelection() {
    const options = (currentRun?.focus_options || []).filter(o=>o.question !== 'NPS');
    const chosen = options.filter(o=>picked.has(o.id));
    const flagged = chosen.filter(o=>o.is_cs).length;
    const csTotal = options.filter(o=>o.is_cs).length;
    const title = $('nps-picked-title');
    const preview = $('nps-picked-preview');
    const count = chosen.length;
    if (!count) {
      title.textContent = npsText('想解释哪些变化？','Which changes need explaining?');
      preview.textContent = options.length ? npsText('输入研究重点，或手动选择指标。','Describe your focus or select metrics.')
        : npsText('表里没有可选的二级指标，可填写研究重点。','No detailed metrics found. Enter your research focus.');
    } else {
      const allCS = flagged && flagged === count && flagged === csTotal;
      title.textContent = allCS ? npsText('已选 '+count+' 项 CS 标注',count+(count === 1 ? ' CS request selected' : ' CS requests selected'))
        : !csTotal && !selectionEdited && !autoBase && !currentReport ? npsText('已推荐 '+count+' 项指标',count+(count === 1 ? ' suggested metric selected' : ' suggested metrics selected'))
        : npsText('已选 '+count+' 项指标',count+(count === 1 ? ' metric selected' : ' metrics selected')) +
          (flagged ? npsText('，含 '+flagged+' 项 CS 标注',' · '+flagged+' from CS') : '');
      const labels = [...new Set(chosen.map(o=>o.clean_label || o.label || o.question))];
      preview.textContent = labels.slice(0,3).join(npsText('、',', ')) + (labels.length>3 ? npsText('等','…') : '');
    }
    const missing = chosen.filter(o => o.cs_missing_baseline);
    if (missing.length) {
      preview.textContent += npsText('（'+missing.length+' 项缺少长线基期，仅显示本期变化）',
        ' ('+missing.length+' without a long-term baseline, showing the current period only)');
    }
    $('nps-adjust').hidden = !options.length;
  }
  function syncPickCount() {
    $('anomaly-pick-count').textContent = picked.size;
    describeSelection();
    if (currentRun && !projectBusy && lastSelection !== planKey()) {
      ++planSequence;
      clearTimeout(planTimer);
      lastSelection=planKey();
      planTimer=setTimeout(refreshExamples,350);
    }
  }
  function drawPick() {
    const options = (currentRun && currentRun.focus_options) || [];
    const query = $('anomaly-pick-search').value.trim().toLowerCase();
    const allItems = options.filter((o) => o.question !== 'NPS');
    const recItems = allItems.filter((o) => o.recommended);
    $('anomaly-tab-n-rec').textContent = recItems.length;
    $('anomaly-tab-n-cs').textContent = allItems.filter((o) => o.is_cs).length;
    $('anomaly-tab-n-all').textContent = allItems.length;
    const hint = $('anomaly-tab-hint');
    hint.hidden = true;
    const csTab = section.querySelector('[data-pick-tab="cs"]');
    csTab.hidden = !allItems.some(o => o.is_cs);
    if (pickTab === 'cs' && csTab.hidden) pickTab = 'rec';
    for (const tab of section.querySelectorAll('[data-pick-tab]')) {
      tab.classList.toggle('is-active', tab.dataset.pickTab === pickTab);
      tab.setAttribute('aria-pressed', String(tab.dataset.pickTab === pickTab));
    }
    let list = allItems;
    // 在“推荐”页里刚取消勾选的非推荐项先留在原处，切换标签页后才收起，避免点一下就消失
    if (pickTab === 'rec') {
      list = list.filter((o) => o.recommended || picked.has(o.id) || recShown.has(o.id));
      recShown = new Set(list.map((o) => o.id));
    }
    if (pickTab === 'cs') list = list.filter((o) => o.is_cs);
    let foldedCount = 0;
    if (pickTab === 'all' && !query && !showAfterSales) {
      list = list.filter((o) => {
        const isAfterSalesSeg = /发起过?售后|P3M\s+(?:Not\s+)?Initiate/i.test(o.segment || '');
        const keep = !isAfterSalesSeg || o.recommended || picked.has(o.id) || o.dimension === '售后服务';
        if (!keep) foldedCount += 1;
        return keep;
      });
    }
    if (query) {
      list = window.GXUI?.fuzzyFilter
        ? window.GXUI.fuzzyFilter(list, query, [
            { name: 'brand', weight: 2 },
            { name: 'clean_label', weight: 2 },
            { name: 'label', weight: 1.5 },
            { name: 'question', weight: 2 },
            { name: 'dimension', weight: 1.5 },
            { name: 'segment', weight: 1 },
            { name: 'feedback', weight: 1 },
          ])
        : list.filter((o) => [o.brand, o.clean_label, o.label, o.question, o.dimension, o.segment].join(' ').toLowerCase().includes(query));
    }
    const groups = new Map();
    list.forEach((o) => {
      const key = o.brand + (isTotalSeg(o.segment) ? '' : '（' + o.segment + '）');
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(o);
    });
    let html = '';
    groups.forEach((items, key) => {
      items.sort((a, b) => (a.horizon === b.horizon ? Math.abs(b.gap) - Math.abs(a.gap) : a.horizon === 'current' ? -1 : 1));
      const allOn = items.every((o) => picked.has(o.id));
      html += '<div class="nps-group-h">' + esc(key) + '<span class="grp-n">' + items.length + ' 项</span>'
        + '<button type="button" class="nps-link grp-all" data-pick-group="' + esc(items.map((o) => o.id).join('\u0001')) + '" data-on="' + (allOn ? '0' : '1') + '">' + (allOn ? npsText("本组全不选", "Clear group") : npsText("本组全选", "Select group")) + '</button></div>';
      html += items.map((o) => '<label class="nps-item"><input type="checkbox" data-pick="' + esc(o.id) + '"' + (picked.has(o.id) ? ' checked' : '') + '>'
        + '<span class="txt">' + sentenceHtml(o) + '</span>'
        + (o.recommended && pickTab !== 'rec' ? '<span class="nps-tag rec">推荐</span>' : '')
        + (o.is_cs ? '<span class="nps-tag cs" title="' + esc(o.feedback) + '">' + npsText("CS 已标注", "CS request") + '</span>' : '')
        + (o.significance === '达到95%显著' ? '<span class="nps-tag sig">' + npsText("显著", "Significant") + '</span>' : '')
        + '<span class="nps-tag" title="题号">' + esc(o.question) + '</span>' + gapHtml(o) + '</label>').join('');
    });
    if (foldedCount) html += '<button type="button" class="nps-list-more" data-show-aftersales="1">展开「是否发起过售后」人群（' + foldedCount + ' 项）</button>';
    else if (pickTab === 'all' && !query && showAfterSales) html += '<button type="button" class="nps-list-more" data-show-aftersales="0">收起「是否发起过售后」人群</button>';
    $('anomaly-pick-list').innerHTML = html || '<div style="padding:18px;color:#606c7d;text-align:center">没有符合条件的指标' + (pickTab !== 'all' ? '，可切到「全部指标」查看' : '') + '</div>';
    syncPickCount();
    syncReportEnabled();
  }
  let recShown = new Set();
  section.querySelectorAll('[data-pick-tab]').forEach((tab) => tab.addEventListener('click', () => {
    pickTab = tab.dataset.pickTab;
    recShown = new Set();
    section.querySelectorAll('[data-pick-tab]').forEach((t) => t.classList.toggle('is-active', t === tab));
    drawPick();
  }));
  $('anomaly-pick-search').addEventListener('input', drawPick);
  $('anomaly-pick-list').addEventListener('click', (event) => {
    const grp = event.target.closest('[data-pick-group]');
    if (grp) {
      markManualSelection();
      const on = grp.dataset.on === '1';
      grp.dataset.pickGroup.split('\u0001').forEach((id) => { if (on) picked.add(id); else picked.delete(id); });
      drawPick();
      return;
    }
    const more = event.target.closest('[data-show-aftersales]');
    if (!more) return;
    showAfterSales = more.dataset.showAftersales === '1';
    drawPick();
  });
  $('anomaly-pick-list').addEventListener('change', (event) => {
    const id = event.target.dataset.pick;
    if (!id) return;
    markManualSelection();
    if (event.target.checked) picked.add(id); else picked.delete(id);
    // 重画列表让“本组全选 / 全不选”跟着变，保持滚动位置
    const listEl = $('anomaly-pick-list');
    const top = listEl.scrollTop;
    const hadFocus = document.activeElement === event.target;
    drawPick();
    listEl.scrollTop = top;
    if (hadFocus) {
      const replacement = Array.from(listEl.querySelectorAll('[data-pick]')).find((el) => el.dataset.pick === id);
      if (replacement) replacement.focus({ preventScroll: true });
    }
  });
  function defaultPicked(run, reset=false) {
    const options = (run.focus_options || []).filter(o => o.question !== 'NPS');
    const stored = !reset && (run.selection_saved ?? !!run.last_report);
    const marked = options.filter(o => o.is_cs);
    const initial = stored ? options.filter(o => o.auto) : marked.length ? marked : cappedRecommended(options);
    const ids = new Set(initial.map(o => o.id));
    if (!reset) {
      const valid = new Set(options.map(o=>o.id));
      for (const id of run.cs_focus || []) if (valid.has(id)) ids.add(id);
      for (const id of run.excluded_focus || []) ids.delete(id);
    }
    return ids;
  }
  $('anomaly-pick-reset').addEventListener('click', () => {
    if (!currentRun) return;
    markManualSelection();
    picked = defaultPicked(currentRun, true);
    drawPick();
  });
  $('anomaly-pick-none').addEventListener('click', () => {
    const previous=new Set(picked), run=currentRun;
    markManualSelection();
    picked = new Set();
    const cleared=picked;
    drawPick();
    if (previous.size) GXUI.notify(npsText('已取消所有指标','Metric selection cleared'),()=>{
      if(currentRun!==run || picked!==cleared || picked.size || reportAbort || selectingFocus) return;
      markManualSelection();
      picked=previous;
      drawPick();
    });
  });
  // 选了某个已有任务时，覆盖提示按这个任务的日期和条数算，而不是整个库存
  function selectedTaskCoverage(option) {
    if (!option || !currentRun) return null;
    const s = option.dataset.start || '';
    const e = option.dataset.end || '';
    const n = Number(option.dataset.count) || 0;
    const d = activeFieldDates(currentRun);
    if (!s || !e) return null;
    const day = (v) => Date.parse(String(v).slice(0, 10) + 'T00:00:00Z');
    let ratio = null;
    if (d.start && d.end && Number.isFinite(day(d.start)) && Number.isFinite(day(d.end))) {
      const fs = day(d.start); const fe = day(d.end);
      const span = Math.max(1, (fe - fs) / 86400000 + 1);
      const overlap = Math.max(0, (Math.min(fe, day(e)) - Math.max(fs, day(s))) / 86400000 + 1);
      ratio = Math.min(1, overlap / span);
    }
    const status = ratio == null ? 'partial' : ratio >= 0.99 ? 'covered' : ratio > 0 ? 'partial' : 'empty';
    const badge = status === 'covered' ? npsText('所选任务覆盖调研期', 'Selected task spans fieldwork')
      : status === 'empty' ? npsText('所选任务不在调研期内', 'Selected task is outside fieldwork')
      : npsText('所选任务只覆盖部分调研期', 'Selected task spans part of fieldwork');
    const pct = ratio == null ? '' : Math.round(ratio * 100) + '% · ';
    return { status, badge, details: npsText('所选任务 ' + s + ' – ' + e + '：' + pct + n + ' 条新闻', 'Selected task ' + s + ' – ' + e + ': ' + pct + n + ' articles') };
  }
  function paintCoverageCard(info) {
    const card = $('anomaly-coverage-card');
    if (!card || !info) return;
    card.className = 'nps-cov is-' + (info.status || 'partial');
    $('anomaly-cov-badge').textContent = info.badge;
    const desc = $('anomaly-cov-desc');
    desc.textContent = info.details;
    desc.hidden = !info.details;
  }
  function syncReportButtonLabel() {
    const select = $('anomaly-task-select');
    const autoCrawl = $('anomaly-auto-crawl');
    autoCrawl.disabled = select.value === '__survey_only__';
    if (autoCrawl.disabled) autoCrawl.checked = false;
    const specificTask = select.value && select.value !== '__auto__' && select.value !== '__survey_only__';
    if (specificTask) {
      // 指定了用哪次抓取的新闻：默认不再联网多抓一次（自己勾上的保留）
      if (!userToggledAutoCrawl) autoCrawl.checked = false;
      paintCoverageCard(selectedTaskCoverage(select.selectedOptions[0]));
    } else if (latestCoveragePaint) {
      if (!userToggledAutoCrawl && select.value === '__auto__' && latestCoverage) autoCrawl.checked = !!latestCoverage.need_crawl;
      paintCoverageCard(latestCoveragePaint);
    }
    const plan = reportSourcePlan();
    const button = $('anomaly-report-btn');
    const regen = !!(currentReport && !historyArchived);
    if (!button.dataset.armed) button.textContent = regen
      ? npsText('重新生成报告', 'Regenerate report') : npsText('生成归因报告', 'Generate report');
    button.removeAttribute('title');
    syncFocusTip();
    syncReady();
  }
  function syncFocusTip() {
    const tip = $('anomaly-cov-tip');
    if (!tip) return;
    const noteText = ($('anomaly-focus-note') && $('anomaly-focus-note').value || '').trim();
    const autoCrawlBox = $('anomaly-auto-crawl');
    const select = $('anomaly-task-select');
    const surveyOnly = select && select.value === '__survey_only__';
    if (!surveyOnly && noteText && autoCrawlBox && !autoCrawlBox.checked) {
      tip.textContent = '已有新闻可能没覆盖研究重点，可勾选「联网抓取最新新闻」补搜。';
      tip.hidden = false;
    } else {
      tip.hidden = true;
    }
  }
  function renderCoverage(cov) {
    const card = $('anomaly-coverage-card');
    if (!cov) return;
    latestCoverage = cov;
    const matched = Number(cov.matched_articles) || 0;
    const total = Number(cov.total_articles) || 0;
    const percent = Math.round((Number(cov.coverage_ratio) || 0) * 100);
    // 覆盖不到 100% 时写出实际比例（够用就不必补抓，但研究员要看得到缺了多少）
    const spanned = percent >= 100 ? npsText('已有新闻覆盖调研期', 'Saved news spans fieldwork')
      : npsText('已有新闻覆盖 ' + percent + '% 调研期', 'Saved news spans ' + percent + '% of fieldwork');
    const badge = cov.status === 'empty' || !matched
      ? npsText('调研期暂无库存新闻', 'No saved news in the fieldwork window')
      : (cov.status === 'covered' || cov.status === 'partial') ? spanned : npsText('检测完成', 'Coverage checked');
    const shared = Number(cov.shared_articles) || 0;
    const details = matched ? npsText(matched + ' 条新闻', matched + ' articles') +
      (shared ? npsText(' · 共享库 ' + shared + ' 条', ' · Shared ' + shared) : '')
      : total ? npsText('其他时段有 ' + total + ' 条新闻', total + ' articles outside the period') : '';
    const confirmCov = $('anomaly-confirm-cov');
    if (confirmCov) {
      const badgeCls = cov.status === 'covered' ? 'ev-direct' : 'ev-indirect';
      confirmCov.innerHTML = '<span class="ev-badge ' + badgeCls + '" style="margin-left:0;margin-right:6px">' + esc(badge) + '</span>' + esc(details);
    }
    if (!card) return;
    card.hidden = false;
    latestCoveragePaint = { status: cov.status || 'partial', badge, details };
    paintCoverageCard(latestCoveragePaint);
    const crawlRange = (cov.crawl_start || '-') + ' – ' + (cov.crawl_end || '-');
    const lead = Number(cov.crawl_lead_days) || 0;
    const leadText = lead ? npsText('，提前 ' + lead + ' 天', ', starts ' + lead + ' days earlier') : '';
    $('anomaly-auto-crawl-label').textContent = npsText('先联网查找新闻', 'Search online first') + ' (' + crawlRange + leadText + ')';
    const autoCrawlBox = $('anomaly-auto-crawl');
    if (autoCrawlBox && !userToggledAutoCrawl) {
      autoCrawlBox.checked = !!cov.need_crawl;
    }
    syncReportButtonLabel();
  }
  $('anomaly-auto-crawl').addEventListener('change', () => { userToggledAutoCrawl = true; syncReportButtonLabel(); });
  $('anomaly-task-select').addEventListener('change', syncReportButtonLabel);
  $('anomaly-focus-note').addEventListener('input', () => {
    GXUI.focusDraft(accountPrefix,currentRun,$('anomaly-focus-note'),'save');
    scheduleMatch();
    syncReportEnabled();
    syncFocusTip();
  });
  $('anomaly-focus-quick').addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (!button) return;
    const box = $('anomaly-focus-note');
    box.value = (box.value.trim() ? box.value.trim() + '；' : '') + button.textContent;
    box.dispatchEvent(new Event('input'));
  });

  // 与后端 kpi_anomaly.canonical_brand / platform_attribution._quote_segment 对齐，避免缩写和中文人群名在前后端校验口径不一致。
  const QUOTE_BRAND_ALIASES = {
    tiktokshop: 'tiktok shop', tts: 'tiktok shop', tiktok: 'tiktok shop',
    amazon: 'amazon', amz: 'amazon',
    mercadolibre: 'mercado libre', mercadolivre: 'mercado libre', meli: 'mercado libre', ml: 'mercado libre',
    shopee: 'shopee', shp: 'shopee',
    shein: 'shein', temu: 'temu', walmart: 'walmart', ebay: 'ebay',
    instagram: 'instagram', ins: 'instagram', ig: 'instagram', insdtc: 'instagram', instagramshop: 'instagram', instagramshopping: 'instagram',
    facebookshop: 'facebook shop', fbshop: 'facebook shop',
    rakuten: 'rakuten', rakutenichiba: 'rakuten', '楽天': 'rakuten', '楽天市場': 'rakuten', '乐天': 'rakuten',
    yahoo: 'yahoo!ショッピング', yahooshopping: 'yahoo!ショッピング', 'yahoo!ショッピング': 'yahoo!ショッピング',
    qoo10: 'qoo10', mercari: 'mercari', 'メルカリ': 'mercari',
    aliexpress: 'aliexpress', '速卖通': 'aliexpress',
    fnac: 'fnac / darty', darty: 'fnac / darty', fnacdarty: 'fnac / darty',
    mediamarkt: 'mediamarkt / saturn', saturn: 'mediamarkt / saturn', mediamarktsaturn: 'mediamarkt / saturn',
    magalu: 'magazine luiza', magazineluiza: 'magazine luiza',
    bol: 'bol', bolcom: 'bol',
    taobao: 'taobao', '淘宝': 'taobao', tmall: 'tmall', '天猫': 'tmall', jd: 'jd', jdcom: 'jd', '京东': 'jd',
    pinduoduo: 'pinduoduo', pdd: 'pinduoduo', '拼多多': 'pinduoduo', douyin: 'douyin', '抖音': 'douyin', '抖音电商': 'douyin',
    kuaishou: 'kuaishou', '快手': 'kuaishou', xiaohongshu: 'xiaohongshu', '小红书': 'xiaohongshu', rednote: 'xiaohongshu',
    coupang: 'coupang', '쿠팡': 'coupang', navershopping: 'naver shopping', '네이버쇼핑': 'naver shopping',
    '11st': '11st', '11번가': '11st', gmarket: 'gmarket', 'g마켓': 'gmarket', '지마켓': 'gmarket',
  };
  function squeezeQuoteBrand(value) {
    return String(value || '').trim().toLowerCase().replace(/[\s\-_.·・/]+/g, '');
  }
  function canonicalQuoteBrand(value) {
    const raw = String(value || '').trim().toLowerCase();
    return QUOTE_BRAND_ALIASES[squeezeQuoteBrand(raw)] || raw;
  }
  function normalizeQuoteQid(raw) {
    const t = String(raw || '').trim().toUpperCase().replace(/^[\[(（]\s*KEY\s*[\])）]\s*/i, '');
    let m = t.match(/^([A-Z]\d+_\d+)(?![\d_A-Z])/);
    if (m) return m[1];
    if (t === 'NPS') return 'NPS';
    m = t.match(/^([A-Z]{1,4}\d{1,3}(?:_\d+)?)(?=$|[\s(（.．:：])/);
    return m ? m[1] : String(raw || '').trim().toUpperCase();
  }
  function normalizeQuoteSegment(raw) {
    const trimmed = String(raw || '').trim();
    if (!trimmed) return 'Total';
    const compact = trimmed.toLowerCase().replace(/[\s\-]+/g, '');
    if (compact === 'total' || compact === 'all' || compact === 'overall' || compact === '全体' || compact === '整体' || compact === '总体') return 'Total';
    if (compact === 'user' || compact === 'users' || compact === '用户' || compact === '平台用户' || compact === 'tiktokuser' || compact === 'tiktokusers') return 'user';
    if (compact === 'nonuser' || compact === 'nonusers' || compact === '非用户' || compact === 'tiktoknonuser' || compact === 'tiktoknonusers') return 'nonuser';
    if (compact === 'male' || compact === 'man' || compact === 'men' || compact === '男' || compact === '男性') return 'male';
    if (compact === 'female' || compact === 'woman' || compact === 'women' || compact === '女' || compact === '女性') return 'female';
    if (/initiate|发起/i.test(trimmed)) return /not|未|没/i.test(trimmed) ? 'P3M Not Initiate' : 'P3M Initiate';
    return trimmed;
  }

  // 用户原声格式检查 + 示例填入 + 分列预览表：与后端 parse_quotes 一致（3–7 列、原话必填、口径只能是 本期/长线、平台/题号/人群匹配 KPI 表）。
  function checkQuotes() {
    const text = $('anomaly-quotes').value;
    const errors = [];
    const rows = [];
    const kpiRows = (currentRun && (currentRun.kpi_rows || currentRun.records)) || [];
    const knownBrands = new Set(
      ((currentRun && currentRun.brands) || []).concat(kpiRows.map((r) => r && r.brand)).filter(Boolean).map(canonicalQuoteBrand),
    );
    const knownQids = new Set(kpiRows.map((r) => normalizeQuoteQid(r && r.question_id)).filter(Boolean));
    const knownTriples = new Set(
      kpiRows
        .filter((r) => r && r.brand && r.question_id)
        .map((r) => canonicalQuoteBrand(r.brand) + '|' + normalizeQuoteQid(r.question_id) + '|' + normalizeQuoteSegment(r.segment || 'Total')),
    );
    parseQuoteInputRows(text).forEach(({ lineNo, fields }) => {
      const i = lineNo - 1;
      if (fields.length < 3 || fields.length > 7) {
        errors.push('第 ' + (i + 1) + ' 行有 ' + fields.length + ' 列（需要 3–7 列，用 Tab 分隔；直接从 Excel 复制即可）');
        return;
      }
      if (!fields[2]) { errors.push('第 ' + (i + 1) + ' 行缺少原话（第 3 列）'); return; }
      if (fields[6] && fields[6] !== '本期' && fields[6] !== '长线') { errors.push('第 ' + (i + 1) + ' 行第 7 列应为「本期」或「长线」'); return; }
      const canonBrand = canonicalQuoteBrand(fields[0]);
      const qidNorm = normalizeQuoteQid(fields[1]);
      const segNorm = normalizeQuoteSegment(fields[5] || '');
      const brandWarn = knownBrands.size && !knownBrands.has(canonBrand) ? '未在看数表识别到该平台' : '';
      const qidWarn = knownQids.size && !knownQids.has(qidNorm) ? '未在看数表识别到该题号' : '';
      if (knownTriples.size && !brandWarn && !qidWarn && !knownTriples.has(canonBrand + '|' + qidNorm + '|' + segNorm)) {
        errors.push('第 ' + (i + 1) + ' 行的平台「' + fields[0] + '」、题号「' + fields[1] + '」、人群「' + (fields[5] || '全体') + '」在 KPI 表里找不到对应行');
        return;
      }
      rows.push({
        brand: fields[0], question: fields[1], quote: fields[2],
        zh: fields[3] || '', persona: fields[4] || '', segment: fields[5] || '', horizon: fields[6] || '本期',
        warn: [brandWarn, qidWarn].filter(Boolean).join('；'),
      });
    });
    return { count: rows.length, errors, rows };
  }
  function renderQuotesCheck() {
    const box = $('anomaly-quotes-check');
    const summary = $('anomaly-quotes-summary');
    const { count, errors, rows } = checkQuotes();
    if (!count && !errors.length) { box.hidden = true; box.innerHTML = ''; summary.textContent = ''; return { count, errors, rows }; }
    box.hidden = false;
    box.className = 'nps-quotes-check ' + (errors.length ? 'bad' : 'ok');
    const previewHtml = rows.length
      ? '<table class="nps-quotes-preview"><thead><tr><th>平台</th><th>题号</th><th>原话</th><th>中文译文</th><th>口径 / 核对</th></tr></thead><tbody>'
        + rows.slice(0, 3).map((r) => '<tr' + (r.warn ? ' class="is-warn"' : '') + '><td>' + esc(r.brand) + '</td><td>' + esc(r.question) + '</td><td>' + esc(r.quote.slice(0, 60)) + (r.quote.length > 60 ? '…' : '') + '</td><td>' + esc((r.zh || '').slice(0, 50) || '-') + '</td><td>' + esc(r.horizon) + (r.warn ? ' <span class="nps-tag cs">' + esc(r.warn) + '</span>' : '') + '</td></tr>').join('')
        + (rows.length > 3 ? '<tr><td colspan="5" style="color:#667085;text-align:center">…还有 ' + (rows.length - 3) + ' 条</td></tr>' : '')
        + '</tbody></table>'
      : '';
    box.innerHTML = (errors.length
      ? '<div>有 ' + errors.length + ' 行格式不对：' + errors.slice(0, 5).map(esc).join('；') + (errors.length > 5 ? '…' : '') + '</div>'
      : '<div>已识别 <b>' + count + '</b> 条原声，下方为前 ' + Math.min(3, count) + ' 条解析预览：</div>') + previewHtml;
    summary.textContent = errors.length ? '· ' + errors.length + ' 行格式有误' : '· 已填 ' + count + ' 条';
    summary.style.color = errors.length ? '#b42318' : '';
    return { count, errors, rows };
  }
  $('anomaly-quotes').addEventListener('input', renderQuotesCheck);
  if ($('anomaly-quotes-sample')) {
    $('anomaly-quotes-sample').addEventListener('click', () => {
      const opt = ((currentRun && currentRun.focus_options) || []).find((o) => o.question && o.question !== 'NPS') || {};
      const brand = opt.brand || (currentRun && currentRun.brands && currentRun.brands[0]) || 'TikTok Shop';
      const qid = opt.question || 'C6_1';
      const line = [brand, qid, 'Delivery arrived earlier than expected and packaging was intact.', '配送比预期更快，包裹完好。', '25-34岁女性用户', 'Total', '本期'].join('\t');
      const el = $('anomaly-quotes');
      el.value = el.value.trim() ? (el.value.trim() + '\n' + line) : line;
      renderQuotesCheck();
    });
  }
  if ($('anomaly-quotes-clear')) {
    $('anomaly-quotes-clear').addEventListener('click', () => {
      $('anomaly-quotes').value = '';
      renderQuotesCheck();
      syncReportButtonLabel();
    });
  }

  $('anomaly-quotes').addEventListener('input', syncReportButtonLabel);

  function setGenerating(on) {
    const body = $('anomaly-pick-body');
    body.classList.toggle('is-running', on);
    if (on) body.setAttribute('inert', ''); else body.removeAttribute('inert');
  }

  async function loadTasks() {
    const select = $('anomaly-task-select');
    if (!currentRun) return;
    const run = currentRun;
    const requestId = ++taskRequest;
    const dates = activeFieldDates(run);
    try {
      const qs = new URLSearchParams({
        country_code: currentRun.country_code,
        run_id: currentRun.run_id || '',
        start_date: dates.start || '',
        end_date: dates.end || '',
      });
      const payload = await api('/api/anomaly/tasks?' + qs.toString());
      if (run !== currentRun || requestId !== taskRequest) return;
      const prevVal = select.value;
      const tasks = payload.tasks || [];
      const total = tasks.reduce((sum, task) => sum + (Number(task.article_count) || 0), 0);
      const supplements = (Number(payload.supplement_count) || 0) + (Number(payload.coverage?.shared_articles) || 0);
      newsInventory = { articles: total, supplements };
      const newsLabel = total + supplements
        ? npsText('自动选择已有新闻（' + (total + supplements) + ' 条候选）', 'Auto-select available news (' + (total + supplements) + ' candidates)')
        : npsText('暂无已有新闻，可勾选联网查找', 'No saved news. Select online search below.');
      select.innerHTML = '<option value="__auto__">' + esc(newsLabel) + '</option>'
        + (() => {
          // 同名同日期的任务只靠序号区分，不显示任务编号
          const sameKey = (task) => String(task.task_name || '') + '|' + (task.start_date || '') + '|' + (task.end_date || '');
          const keyCount = {};
          const keySeen = {};
          tasks.forEach((task) => { const k = sameKey(task); keyCount[k] = (keyCount[k] || 0) + 1; });
          return tasks.map((task) => {
            const k = sameKey(task);
            keySeen[k] = (keySeen[k] || 0) + 1;
            const tag = keyCount[k] > 1 ? ' · 第 ' + keySeen[k] + ' 份' : '';
            return '<option value="' + esc(task.article_source) + '" data-start="' + esc(task.start_date || '') + '" data-end="' + esc(task.end_date || '') + '" data-count="' + esc(task.article_count) + '">'
              + esc(task.task_name) + '（' + esc((task.start_date || '').slice(5)) + ' – ' + esc((task.end_date || '').slice(5)) + ' · ' + esc(task.article_count) + ' 条' + tag + '）</option>';
          }).join('');
        })()
        + '<option value="__survey_only__">' + npsText('只用指标与用户原声', 'Metrics and quotes only') + '</option>';
      if (prevVal && Array.from(select.options).some((o) => o.value === prevVal)) select.value = prevVal;
      if (payload.coverage) renderCoverage(payload.coverage);
      else syncReportButtonLabel();
    } catch (error) {
      if (run !== currentRun || requestId !== taskRequest) return;
      const automatic = select.querySelector('option[value="__auto__"]');
      if (automatic) automatic.textContent = npsText('暂无法核对已有新闻', 'Saved news is temporarily unavailable');
      syncReportButtonLabel();
    }
  }

  function renderRun(run, options) {
    queueMicrotask(() => insight?.start());
    if (currentRun && currentRun !== run) reportAbort?.abort();
    currentRun = run;
    needsReadCheck = needsConfirmation(run) && !run.last_report;
    dateWrite = null;
    dateSaveError = false;
    ++confirmDateSeq;
    if (!projectBusy && !options?.keepInputs) { lastFile = null; lastFileOk = false; }
    ++matchSeq;
    ++planSequence;
    clearTimeout(focusTimer);
    clearTimeout(planTimer);
    appliedNote = run.custom_focus_note || '';
    selectionEdited = !!run.last_report || !!run.selection_saved;
    focusPending = autoBase = undoFocus = null;
    $('research-match').hidden = true;
    $('research-match').disabled = false;
    $('anomaly-task-select').value = '__auto__';
    $('anomaly-coverage-card').hidden = true;
    $('anomaly-auto-crawl').checked = false;
    $('anomaly-pick-search').value = '';
    $('nps-sources').open = false;
    $('anomaly-deepdive-details').open = false;
    showIndicators(false);
    pickTab = 'rec';
    $('research-undo').hidden = true;
    $('research-focus-status').textContent = '';
    $('research-examples').hidden = true;
    if (!projectBusy) {
      bundle.hidden = true;
      importStatus.textContent = '';
    }
    setResumeAction(false);
    historyArchived = !!run.history_archived;
    userToggledAutoCrawl = false;
    latestCoverage = (options && options.coverage) || null;
    latestCoveragePaint = null;
    newsInventory = null;
    hideMissing = false;
    pendingNewAdd = null;
    activeStatusFilter = '';
    hideDeleted = false;
    optionsDirty = false;
    fileOptDirty = false;
    store('anomalyLastRun:' + run.country_code, run.run_id);
    store(LAST_COUNTRY_KEY, run.country_code);
    $('anomaly-country-hidden').value = run.country_code;
    if (!(options && options.keepInputs)) {
      if ($('anomaly-min-gap')) $('anomaly-min-gap').value = (run.settings && run.settings.min_gap != null) ? run.settings.min_gap : 2.0;
      if ($('anomaly-min-segment-gap')) $('anomaly-min-segment-gap').value = (run.settings && run.settings.min_segment_gap != null) ? run.settings.min_segment_gap : 5;
      if ($('anomaly-study-context')) $('anomaly-study-context').value = run.study_context || '';
      if ($('anomaly-long-baseline')) $('anomaly-long-baseline').value = (run.settings && run.settings.long_baseline) || '';
      if ($('anomaly-sheet-name')) $('anomaly-sheet-name').value = run.sheet_name || '';
      if ($('anomaly-brand')) $('anomaly-brand').value = run.brand_hint || '';
      $('anomaly-focus-note').value = run.custom_focus_note || '';
      $('anomaly-focus-note').dataset.gxRun=String(run.run_id);
      GXUI.focusDraft(accountPrefix,run,$('anomaly-focus-note'),'restore');
      $('anomaly-quotes').value = '';
    }
    renderConfirm(run);
    syncLongBaselineOptions(run);
    picked = defaultPicked(run);
    recShown = new Set();
    renderQuotesCheck();
    refreshExamples();
    renderDeepDiveInputs(run);
    syncPreUploadDateFields();
    $('anomaly-pick-panel').hidden = false;
    drawPick();
    if (options && options.coverage) renderCoverage(options.coverage);
    loadTasks();
    if (historyArchived) {
      const archivedReport = run.last_report && run.last_report.platform_briefs ? run.last_report : null;
      const archivedEditsRec = archivedReport && run.report_edits && typeof run.report_edits.edits === 'object'
        && String(run.report_edits.report_generated_at || '') === String(archivedReport.generated_at || '') ? run.report_edits : null;
      edits = archivedEditsRec ? JSON.parse(JSON.stringify(archivedEditsRec.edits)) : {};
      if (archivedReport) renderReport(archivedReport, { archived: true });
      else hideDraft();
      capturePickSnapshot();
      setStep(currentReport ? 2 : 1);
      return;
    }
    let local = null;
    try {
      const data = JSON.parse(load('anomalyLastReport:' + run.run_id) || 'null');
      if (data && data.report && data.report.platform_briefs) local = data;
    } catch (error) { local = null; }
    const serverReport = run.last_report && run.last_report.platform_briefs ? run.last_report : null;
    const serverEditsRec = serverReport && run.report_edits && typeof run.report_edits.edits === 'object'
      && String(run.report_edits.report_generated_at || '') === String(serverReport.generated_at || '') ? run.report_edits : null;
    if (serverReport) {
      const sameReport = !!local && String(local.report.generated_at || '') === String(serverReport.generated_at || '');
      const localNewer = sameReport && local.edits && local.saved_at
        && (!serverEditsRec || Date.parse(local.saved_at) > Date.parse(serverEditsRec.saved_at));
      edits = localNewer ? local.edits : (serverEditsRec ? JSON.parse(JSON.stringify(serverEditsRec.edits)) : {});
      const savedAt = (localNewer ? local : serverEditsRec)?.saved_at || '';
      renderReport(serverReport, { restored: true, savedAt });
      if (localNewer) persist({ savedAt });
    } else if (local) {
      edits = local.edits || {};
      renderReport(local.report, { restored: true, savedAt: local.saved_at });
    } else {
      hideDraft();
    }
    capturePickSnapshot();
    const defaultStep = options?.step ?? (currentReport ? 2 : (needsReadCheck || projectBusy || options?.keepInputs ? 0 : 1));
    setStep(defaultStep);
    restoreRunningWork(run);
  }
  function hideDraft() { currentReport = null; edits = {}; historyArchived = false; pendingNewAdd = null; $('anomaly-draft-panel').hidden = true; }

  // ---------- 生成 ----------
  let timer = null;
  let progressStartTs = 0;
  let lastReportOverall = 0;

  function setStepProgress(message, completed, total) {
    const title = $('anomaly-progress-title');
    if (title.textContent !== message) title.textContent = message;
    const bar = $('anomaly-progress-bar');
    if (Number(total) > 0 && completed != null) {
      bar.max = total;
      bar.value = Math.min(completed, total);
    } else {
      bar.removeAttribute('value');
    }
  }

  // 归因稿生成耗时记在本机（最近 5 次，取中位数），用来告诉用户大约还要多久
  const REPORT_SECONDS_KEY = 'anomalyReportSeconds';
  let typicalReportSeconds = 0;
  function reportDurations() {
    try {
      const list = JSON.parse(load(REPORT_SECONDS_KEY) || '[]');
      return Array.isArray(list) ? list.filter((n) => Number(n) > 0) : [];
    } catch (error) { return []; }
  }
  function medianSeconds(list) {
    if (!list.length) return 0;
    const sorted = list.slice().sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    return Math.round(sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2);
  }
  function recordReportSeconds(job) {
    const seconds = Math.round(Number(job.updated_at) - Number(job.started_at));
    if (seconds > 0) store(REPORT_SECONDS_KEY, JSON.stringify([...reportDurations(), seconds].slice(-5)));
  }
  function progressTimeText(seconds) {
    let zh = '已用 ' + seconds + ' 秒', en = seconds + ' s elapsed';
    if (typicalReportSeconds) {
      const left = typicalReportSeconds - seconds;
      if (left > 0) {
        const about = left >= 90 ? [Math.round(left / 60) + ' 分钟', Math.round(left / 60) + ' min'] : [left + ' 秒', left + ' s'];
        zh += ' · 按以往耗时大约还要 ' + about[0];
        en += ' · about ' + about[1] + ' left';
      } else {
        zh += ' · 比以往久一些，仍在进行';
        en += ' · taking longer than usual';
      }
    }
    return npsText(zh, en);
  }

  function startProgress(withCrawl, startedAt = Date.now()) {
    clearInterval(timer);
    typicalReportSeconds = 0;
    progressStartTs = startedAt;
    $('anomaly-progress').hidden = false;
    $('anomaly-progress-bar').setAttribute('aria-label', npsText('当前阶段进度', 'Progress in current stage'));
    $('anomaly-stop-btn').textContent = npsText('稍后查看', 'View later');
    $('anomaly-cancel-crawl').textContent = npsText('停止抓取', 'Stop search');
    $('anomaly-cancel-crawl').hidden = !activeCrawlJobId;
    lastReportOverall = 0;
    setStepProgress(withCrawl ? npsText('正在准备联网查找新闻', 'Preparing news search')
      : npsText('正在准备归因稿', 'Preparing draft'));
    const tick = () => {
      const seconds = Math.max(0, Math.floor((Date.now() - progressStartTs) / 1000));
      $('anomaly-progress-time').textContent = progressTimeText(seconds);
    };
    tick();
    timer = setInterval(tick, 1000);
  }

  function stopProgress() {
    clearInterval(timer);
    $('anomaly-progress').hidden = true;
    $('anomaly-cancel-crawl').hidden = true;
  }

  function waitMs(ms, signal) {
    return new Promise((resolve, reject) => {
      if (signal.aborted) { reject(new DOMException('Aborted', 'AbortError')); return; }
      const abort = () => { clearTimeout(id); reject(new DOMException('Aborted', 'AbortError')); };
      const id = setTimeout(() => { signal.removeEventListener('abort', abort); resolve(); }, ms);
      signal.addEventListener('abort', abort, { once: true });
    });
  }

  const pendingCrawlKey = (runId) => 'anomalyPendingCrawl:' + runId;
  const pendingReportKey = (runId) => 'anomalyPendingReport:' + runId;
  const hasPendingReport = (run = currentRun) => Boolean(run && load(pendingReportKey(run.run_id)));
  const hasPendingCrawl = (run = currentRun) => Boolean(run && load(pendingCrawlKey(run.run_id)));
  function pendingReport(run) {
    try { return JSON.parse(load(pendingReportKey(run.run_id)) || 'null'); }
    catch (error) { return null; }
  }
  function recordPendingReport(run, jobId, requestedAt) {
    store(pendingReportKey(run.run_id), JSON.stringify({ job_id: jobId, requested_at: requestedAt }));
  }
  function clearPendingCrawl(runId) { store(pendingCrawlKey(runId), ''); }

  function setResumeAction(visible) {
    const button = $('anomaly-resume-report');
    button.textContent = npsText('查看进度', 'View progress');
    button.hidden = !visible;
  }

  $('anomaly-stop-btn').addEventListener('click', () => {
    if (reportAbort) reportAbort.abort();
  });
  $('anomaly-cancel-crawl').addEventListener('click', async () => {
    const jobId = activeCrawlJobId;
    const run = currentRun;
    const controller = reportAbort;
    if (!jobId || !run) return;
    const button = $('anomaly-cancel-crawl');
    button.disabled = true;
    try {
      const reply = await api('/api/jobs/' + encodeURIComponent(jobId) + '/cancel', { method: 'POST' });
      if (reply.status !== 'cancelled') return;
      clearPendingCrawl(run.run_id);
      if (currentRun === run && reportAbort === controller) {
        crawlStopRequested = true;
        controller?.abort();
      }
    } catch (error) {
      $('anomaly-report-status').textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });

  async function getCrawlJob(jobId, signal) {
    const resp = await fetch('/api/jobs/' + encodeURIComponent(jobId), { cache: 'no-store', signal });
    if (!resp.ok) throw new Error(npsText('无法读取新闻抓取状态，请重试。', 'Could not read the news search status. Try again.'));
    return resp.json();
  }

  async function pollCrawlJobUntilDone(jobId, signal) {
    activeCrawlJobId = jobId;
    $('anomaly-cancel-crawl').hidden = false;
    while (true) {
      const job = await getCrawlJob(jobId, signal);
      if (job.status === 'completed') return job;
      if (job.status === 'failed' || job.status === 'cancelled') {
        const error = new Error(job.failure_reason || job.progress_label || npsText('新闻抓取未完成。', 'News search did not finish.'));
        error.terminal = true;
        error.cancelled = job.status === 'cancelled';
        throw error;
      }
      const counts = job.stage === 'crawl_site' && Number(job.total_sites) > 0;
      let title = counts
        ? npsText('抓取站点 ' + (job.completed_sites || 0) + '/' + job.total_sites, 'Searching sites ' + (job.completed_sites || 0) + '/' + job.total_sites)
        : ['queued','worker_queue'].includes(job.stage) ? npsText('等待空闲采集进程', 'Waiting for a search slot')
        : job.stage === 'promo_search' ? npsText('补充搜索', 'Searching additional sources')
        : npsText('正在查找新闻', 'Finding news');
      const audit = job.acquisition;
      if (audit && audit.total > 0) {
        title += npsText(' · 已检查 ' + audit.total + ' 条，取到正文 ' + audit.body + ' 条',
                         ' · ' + audit.total + ' checked, ' + audit.body + ' with article text');
      }
      setStepProgress(title, counts ? Number(job.completed_sites) || 0 : null, counts ? Number(job.total_sites) : null);
      await waitMs(1500, signal);
    }
  }

  function reportStatus(run, signal, includeReport = false) {
    const query = includeReport ? '?include=report' : '';
    return api('/api/anomaly/report/status/' + encodeURIComponent(run.run_id) + query, { signal });
  }

  function showReportProgress(job) {
    // 只在写稿阶段给预估；之前的联网抓取耗时另算
    typicalReportSeconds = medianSeconds(reportDurations());
    $('anomaly-progress-bar').setAttribute('aria-label', npsText('归因稿生成总进度', 'Overall report progress'));
    const { phase, completed, total } = job.progress || {};
    const count = Number(total) > 0 && completed != null ? ' ' + completed + '/' + total : '';
    const stages = {
      prepare: npsText('正在整理可用资料', 'Preparing source material'),
      match: npsText('匹配新闻批次', 'Matching news batches') + count,
      verify: npsText('核对证据与指标变化', 'Checking evidence') + count,
      write: npsText('撰写平台归因', 'Drafting platform findings') + count,
      export: npsText('生成 Word 和 Excel', 'Preparing Word and Excel'),
      save: npsText('保存到历史归因报告', 'Saving to report history'),
    };
    // 整体进度条：各阶段按大致耗时占一段，阶段内有 完成数/总数 时按比例走，不再一直是不确定状态
    const ranges = { prepare: [0, 6], match: [6, 55], verify: [55, 65], write: [65, 90], export: [90, 97], save: [97, 99] };
    const range = ranges[phase] || [0, 6];
    const frac = Number(total) > 0 && completed != null ? Math.max(0, Math.min(1, Number(completed) / Number(total))) : 0;
    const overall = Math.round(range[0] + (range[1] - range[0]) * frac);
    lastReportOverall = Math.max(lastReportOverall, overall);
    setStepProgress((stages[phase] || npsText('正在处理资料', 'Processing sources')) + ' · ' + lastReportOverall + '%', lastReportOverall, 100);
  }

  function openGeneratedReport(run, payload, fallbackNote = '') {
    store(pendingReportKey(run.run_id), '');
    if (currentRun !== run) return;
    clearPendingCrawl(run.run_id);
    if (currentReport?.generated_at === payload.generated_at) {
      goStep(2, { scroll: section.classList.contains('is-active') });
      return;
    }
    historyArchived = false;
    run.history_archived = false;
    edits = {};
    activeStatusFilter = '';
    hideDeleted = false;
    hideMissing = false;
    pendingNewAdd = null;
    capturePickSnapshot();
    renderReport(payload);
    GXUI.focusDraft(accountPrefix,currentRun,$('anomaly-focus-note'),'clear');
    historyStale = true;
    refreshHistoryIfOpen();
    if (fallbackNote) $('anomaly-draft-notes').insertAdjacentHTML('afterbegin', note('warn', esc(fallbackNote)));
    goStep(2, { scroll: section.classList.contains('is-active') });
  }

  async function pollReport(run, signal, expectedJobId, fallbackNote) {
    while (true) {
      const job = await reportStatus(run, signal, true);
      if (expectedJobId && job.job_id !== expectedJobId) {
        const error = new Error(npsText('这个任务已被新版归因稿替代，请打开历史归因报告查看。', 'A newer draft has replaced this task. Open report history to view the drafts.'));
        error.terminal = true;
        throw error;
      }
      if (job.status === 'completed' && job.report) {
        recordReportSeconds(job);
        openGeneratedReport(run, job.report, fallbackNote);
        return;
      }
      if (job.status !== 'running') {
        const error = new Error(job.progress?.error || npsText('找不到这次生成的归因稿，请重试。', 'The generated draft could not be found. Try again.'));
        error.terminal = true;
        throw error;
      }
      if (Number(job.started_at) > 0) progressStartTs = Number(job.started_at) * 1000;
      showReportProgress(job);
      await waitMs(1200, signal);
    }
  }

  async function submitAnomalyReport(run, config, signal, fallbackNote) {
    activeCrawlJobId = '';
    $('anomaly-cancel-crawl').hidden = true;
    setStepProgress(npsText('正在提交生成任务', 'Starting draft generation'));
    const requestedAt = Date.now();
    recordPendingReport(run, '', requestedAt);
    const form = reportForm(run, config);
    let reply;
    try {
      // Keep the returned ID even after the user leaves the progress view.
      reply = await api('/api/anomaly/report', { method: 'POST', body: form });
      recordPendingReport(run, reply.job_id, requestedAt);
    } catch (error) {
      if (error.status && error.status < 500) error.terminal = true;
      throw error;
    }
    clearPendingCrawl(run.run_id);
    return pollReport(run, signal, reply.job_id, fallbackNote);
  }

  function reportForm(run, config) {
    const form = new FormData();
    form.append('background', '1');
    form.append('run_id', run.run_id);
    form.append('article_source', config.source);
    form.append('audit_survey', '1');
    form.append('auto_synthesis', '1');
    if (config.projectId) form.append('project_id', config.projectId);
    form.append('focus_ids', JSON.stringify(config.focusIds));
    form.append('excluded_ids', JSON.stringify(config.excludedIds));
    form.append('custom_focus_note', config.customNote);
    form.append('respondent_quotes', config.quotes);
    form.append('deep_dive_topics', selectedDeepDiveTopics().join('、'));
    if (config.dates.start) form.append('field_start', config.dates.start);
    if (config.dates.end) form.append('field_end', config.dates.end);

    return form;
  }
  function selectedReportConfig() {
    const options = currentRun.focus_options || [];
    const auto = new Set(options.filter((o) => o.auto).map((o) => o.id));
    return {
      ...reportSourcePlan(), dates: activeFieldDates(currentRun), projectId: projectId(),
      // CS requests stay explicit even if they also clear the statistical threshold.
      focusIds: options.filter(o => picked.has(o.id) && (!o.auto || o.is_cs)).map(o => o.id),
      excludedIds: [...auto].filter((id) => !picked.has(id)),
      customNote: $('anomaly-focus-note').value.trim(),
      quotes: normalizedQuotesTsv(),
    };
  }

  async function startCrawl(run, config) {
    // Receive the server's job IDs even if the user pauses the browser's wait.
    const reply = await api('/api/anomaly/crawl', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        run_id: run.run_id, focus_ids: config.focusIds, excluded_ids: config.excludedIds,
        custom_focus_note: config.customNote, start_date: config.dates.start, end_date: config.dates.end,
      }),
    });
    if (!reply.job_id) throw new Error(npsText('未能创建抓取任务。', 'Could not start news search.'));
    // 归因默认双任务：标准全网 + 付费墙专读（该国支持时）。两个 ID 都存下来，恢复时接着等。
    store(pendingCrawlKey(run.run_id), JSON.stringify({
      job_id: reply.job_id, paywall_job_id: reply.paywall_job_id || '', config, started_at: Date.now(),
    }));
    return { job_id: reply.job_id, paywall_job_id: reply.paywall_job_id || '' };
  }

  async function followWork(run, config, { crawlId = '', paywallCrawlId = '', reportJobId = '', startedAt } = {}) {
    if (reportAbort || currentRun !== run) return;
    const controller = new AbortController();
    reportAbort = controller;
    const signal = controller.signal;
    const status = $('anomaly-report-status');
    crawlStopRequested = false;
    activeCrawlJobId = crawlId;
    // Resume takes the user to the same progress view regardless of which step was opened last.
    setStep(1);
    status.textContent = '';
    setResumeAction(false);
    setGenerating(true);
    syncReportEnabled();
    startProgress(!reportJobId && (config.crawl || !!crawlId), startedAt);
    try {
      if (reportJobId) {
        await pollReport(run, signal, reportJobId);
        return;
      }
      let fallbackNote = '';
      if (config.crawl || crawlId) {
        try {
          let primaryId = crawlId;
          let secondaryId = paywallCrawlId;
          if (!primaryId) {
            const started = await startCrawl(run, config);
            primaryId = started.job_id;
            secondaryId = started.paywall_job_id || secondaryId;
          }
          const completedCrawl = await pollCrawlJobUntilDone(primaryId, signal);
          // 付费墙专读是补充任务：并行抓取，等它跑完；失败或没产出都不阻塞归因稿。
          let paywallArticles = 0;
          if (secondaryId) {
            try {
              const paywallCrawl = await pollCrawlJobUntilDone(secondaryId, signal);
              paywallArticles = Number(paywallCrawl.article_count) || 0;
            } catch (error) {
              if (error.name === 'AbortError' || error.cancelled) throw error;
            }
          }
          if (!Number(completedCrawl.article_count) && !paywallArticles) {
            fallbackNote = completedCrawl.acquisition_note || npsText('本次未筛出匹配新闻。', 'No new matching articles.');
          }
          config.source = '__auto__';
          await loadTasks();
          $('anomaly-auto-crawl').checked = false;
        } catch (error) {
          if (error.name === 'AbortError' || error.cancelled) throw error;
          if (load(pendingCrawlKey(run.run_id)) && !error.terminal) throw error;
          config.source = '__auto__';
          fallbackNote = npsText('联网查找未完成，归因稿使用这次可获得的资料。', 'Online search did not finish. The draft uses the material that was available.');
        }
      }
      await submitAnomalyReport(run, config, signal, fallbackNote);
    } catch (error) {
      if (error.terminal || crawlStopRequested) {
        store(pendingReportKey(run.run_id), '');
        clearPendingCrawl(run.run_id);
      }
      const waiting = hasPendingReport(run) || hasPendingCrawl(run);
      if (currentRun !== run) return;
      if (crawlStopRequested || error.cancelled) {
        status.textContent = npsText('抓取已停止，任务记录可以在任务管理中查看。', 'News search stopped. The task remains in Task management.');
      } else if (error.name === 'AbortError' && waiting) {
        status.textContent = hasPendingCrawl(run) && !hasPendingReport(run)
          ? npsText('新闻抓取继续运行，回来后可接着生成归因稿。', 'The news search continues. Return to pick up draft generation.')
          : npsText('归因稿继续在后台生成，稍后可查看进度。', 'The draft is still being generated. You can return to view progress.');
      } else {
        status.textContent = error.message;
      }
      setResumeAction(waiting);
    } finally {
      stopProgress();
      setGenerating(false);
      activeCrawlJobId = '';
      reportAbort = null;
      syncReportEnabled();
      if (currentRun && currentRun !== run) restoreRunningWork(currentRun);
    }
  }

  async function restoreRunningWork(run, manual = false) {
    if (!run || historyArchived || reportAbort) return;
    try {
      const job = await reportStatus(run);
      if (currentRun !== run || reportAbort) return;
      const request = pendingReport(run);
      const isRequested = request && (request.job_id
        ? request.job_id === job.job_id
        : Number(job.started_at) * 1000 >= request.requested_at - 1000);
      if (job.status === 'running' || (job.status === 'completed' && isRequested)) {
        recordPendingReport(run, job.job_id, request?.requested_at || Date.now());
        return followWork(run, selectedReportConfig(), { reportJobId: job.job_id, startedAt: job.started_at * 1000 });
      }
      if (hasPendingReport(run)) {
        store(pendingReportKey(run.run_id), '');
        $('anomaly-report-status').textContent = (isRequested && job.progress?.error)
          || npsText('没有找到这次生成任务。可以重新生成。', 'This draft job was not found. You can generate it again.');
        syncReportEnabled();
      }
      const pending = JSON.parse(load(pendingCrawlKey(run.run_id)) || 'null');
      const crawlId = pending?.job_id || run.last_crawl_job_id;
      if (!crawlId) return;
      const crawl = await getCrawlJob(crawlId);
      if (currentRun !== run || reportAbort) return;
      if (['running', 'queued'].includes(crawl.status) || (pending && crawl.status === 'completed')) {
        const config = pending?.config || selectedReportConfig();
        const paywallCrawlId = pending?.paywall_job_id || run.paywall_crawl_job_id || '';
        return followWork(run, config, { crawlId, paywallCrawlId, startedAt: pending?.started_at });
      }
      if (pending) {
        clearPendingCrawl(run.run_id);
        syncReportEnabled();
      }
    } catch (error) {
      if (currentRun === run && (manual || hasPendingReport(run) || load(pendingCrawlKey(run.run_id)))) {
        $('anomaly-report-status').textContent = error.message;
        setResumeAction(true);
      }
    }
  }

  $('anomaly-resume-report').addEventListener('click', () => restoreRunningWork(currentRun, true));

  $('anomaly-report-btn').addEventListener('click', async () => {
    if (!currentRun || reportAbort || selectingFocus) return;
    const intended = currentRun;
    const noteText = $('anomaly-focus-note').value.trim();
    selectingFocus = true;
    $('anomaly-report-btn').disabled = true;
    try {
      await matchFocus();
      if (intended !== currentRun || noteText !== $('anomaly-focus-note').value.trim()) return;
      if (!picked.size && !noteText) return;
      await generateSelectedReport();
    } finally {
      selectingFocus = false;
      syncReportEnabled();
    }
  });
  async function generateSelectedReport() {
    const config = selectedReportConfig();
    const quoteCheck = renderQuotesCheck();
    if (quoteCheck.errors.length) {
      $('anomaly-deepdive-details').open = true;
      $('anomaly-quotes-details').open = true;
      $('anomaly-report-status').innerHTML = '<span style="color:#b42318">用户原声有 ' + quoteCheck.errors.length + ' 行格式不对，请先修正或清空。</span>';
      $('anomaly-quotes').focus();
      return;
    }
    // 格式通过后再按后端规则核对平台 / 题号 / 人群，免得先抓十几分钟新闻再报错
    if (quoteCheck.count) {
      try {
        await api('/api/anomaly/check-quotes', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ run_id: currentRun.run_id, respondent_quotes: normalizedQuotesTsv() }),
        });
      } catch (error) {
        $('anomaly-deepdive-details').open = true;
        $('anomaly-quotes-details').open = true;
        $('anomaly-report-status').innerHTML = '<span style="color:#b42318">' + esc(error.message || '用户原声和看数表对不上') + '</span>';
        $('anomaly-quotes').focus();
        return;
      }
    }
    const regenBox = $('anomaly-regen-confirm');
    if (historyArchived) {
      if (!armButton($('anomaly-report-btn'), '确认基于当前勾选生成新版？')) {
        if (regenBox) regenBox.innerHTML = note('warn', '当前是只读旧版，再点一次按本页勾选生成新版。');
        return;
      }
    } else if (currentReport && editCount()) {
      if (!armButton($('anomaly-report-btn'), '确认保留旧版并生成新版（当前有 ' + editCount() + ' 处修改）？')) {
        if (regenBox) regenBox.innerHTML = note('info', '有 ' + editCount() + ' 处手动修改，再点一次生成新稿，这一版会留在历史里。');
        return;
      }
    }
    if (regenBox) regenBox.innerHTML = '';
    const run = currentRun;
    const key = draftVersionKey(run, currentReport);
    if (!historyArchived && pendingDraftSaves.has(key)) {
      const button = $('anomaly-report-btn');
      button.disabled = true;
      await saveDraft(key);
      if (pendingDraftSaves.has(key)) {
        $('anomaly-report-status').textContent = npsText(
          '请先保存当前修改，再生成新版。', 'Save your current edits before generating a new draft.');
        syncReportEnabled();
        return;
      }
    }
    if (currentRun === run) await followWork(run, config);
  }
  $('anomaly-back-pick').addEventListener('click', () => {
    goStep(1);
    showIndicators(true);
    $('nps-adjust').focus({preventScroll:true});
  });

  // ---------- 第三步：归因稿渲染与编辑 ----------
  function headlineSegments(text) {
    const out = [];
    let pos = 0;
    const re = /[+\-−]\s?\d+(?:\.\d+)?\s?pt/gi;
    let m;
    while ((m = re.exec(text))) {
      if (m.index > pos) out.push({ text: text.slice(pos, m.index), style: 'bold' });
      out.push({ text: m[0], style: m[0].startsWith('+') ? 'up' : 'down' });
      pos = m.index + m[0].length;
    }
    if (pos < text.length) out.push({ text: text.slice(pos), style: 'bold' });
    return out;
  }
  function refSegments(refs) {
    if (!refs.length) return [];
    const marks = '①②③④⑤⑥⑦⑧⑨⑩';
    const out = [{ text: '(', style: 'ref' }];
    refs.forEach((ref, i) => {
      out.push({ text: (refs.length === 1 ? '' : (marks[i] || '(' + (i + 1) + ')')) + ref.text, style: 'ref' });
      // 同一条依据有多个同类来源时编号（媒体1 媒体2），和原稿一致
      const counts = {};
      const seen = {};
      (ref.sources || []).forEach((s) => { counts[s.tag || ''] = (counts[s.tag || ''] || 0) + 1; });
      (ref.sources || []).forEach((s) => {
        const tag = s.tag || '';
        seen[tag] = (seen[tag] || 0) + 1;
        const label = tag && counts[tag] > 1 ? tag + seen[tag] : tag;
        out.push({ text: ' ', style: 'ref' });
        out.push(s.url ? { text: label || '链接', style: 'link', url: s.url } : { text: label, style: 'ref' });
      });
    });
    out.push({ text: ')', style: 'ref' });
    return out;
  }
  function lineRefs(line, edit) {
    const removed = new Set((edit && edit.removed) || []);
    // 访问期后的新闻（after_fieldwork）和上期调研之前的新闻（before_period）不再放进依据；按下标删除的记录仍对得上
    return (line.refs || []).filter((r, i) => !removed.has(i) && !outOfPeriod(r)).concat((edit && edit.extra) || []);
  }
  function outOfPeriod(ref) {
    if (!ref) return '';
    if (ref.after_fieldwork) return npsText('访问期后，已移出', 'After fieldwork, removed');
    if (ref.before_period) return npsText('早于上期调研，已移出', 'Before the previous wave, removed');
    return '';
  }
  // 标为待核实：句末已经写了「待核实」（如「原因待核实」「（待核实）」「（待核实具体日期）」）就不再重复加。
  function alreadyPendingWorded(claim) { return /待核实[^，。；,;]{0,16}[)）]?$/.test(String(claim || '').trim()); }
  function withPendingMark(claim, pending) {
    const c = String(claim == null ? '' : claim);
    return pending && !alreadyPendingWorded(c) ? c + '（待核实）' : c;
  }
  // 访问期改过（period_review）之前保存的改句可能写着期后的事：先用待核实的句子，研究员按这一版访问期重新保存后才用他的句子。
  // 复核记的是这一版访问期（period_review_key），不是 true：再改一次访问期，key 变了，之前的确认就不算数，改句重新暂停
  function periodKey(line) { return String((line && line.period_review_key) || 'reviewed'); }
  function claimSuspended(line, edit) { return !!(line && line.period_review && edit && edit.claim != null && edit.period_ok !== periodKey(line)); }
  function activeClaim(line, edit) { return edit && edit.claim != null && !claimSuspended(line, edit) ? edit.claim : line.claim; }
  // 改写过、还没确认依据能撑住新句的句子：原来的证据标签是对原句说的，不能直接沿用
  function claimRewritten(line, edit) { return !!(edit && edit.claim != null && !claimSuspended(line, edit) && !edit.claim_ok); }
  // 保存改过的归因句。和原句一样就当没改；句子变了，「依据能支撑」的确认作废，要重新勾（confirmed 为 true / false 时按勾选写）
  function storeClaim(edit, line, value, confirmed) {
    const orig = String((line && line.claim) || '').trim().replace(/[。；;]+$/, '');
    if (value === orig) {
      const reverted = edit.claim != null;
      delete edit.claim;
      delete edit.period_ok;
      if (!edit.extra?.length && !edit.removed?.length) delete edit.claim_ok;
      else if (confirmed === true) edit.claim_ok = true;
      else if (confirmed === false || reverted) delete edit.claim_ok;
      return;
    }
    if (edit.claim !== value) delete edit.claim_ok;
    edit.claim = value;
    if (line && line.period_review) edit.period_ok = periodKey(line); else delete edit.period_ok;
    if (confirmed === true) edit.claim_ok = true;
    else if (confirmed === false) delete edit.claim_ok;
  }
  function lineSegments(line, key, editsObj) {
    if (line.added) return line.segments;
    const edit = (editsObj || edits)[key];
    if (line.kind === 'headline' && edit && edit.text != null) return headlineSegments(edit.text);
    if (line.kind !== 'group' || !edit) return line.segments;
    const idx = line.segments.findIndex((s) => !s.style && String(s.text || '').startsWith('：'));
    if (idx < 0) return line.segments;
    const claim = withPendingMark(activeClaim(line, edit), edit.pending || line.period_review);
    const tail = line.refs ? refSegments(lineRefs(line, edit)) : line.segments.slice(idx + 1);
    return line.segments.slice(0, idx).concat([{ text: '：' + claim }], tail);
  }
  // 标签要和句子说的一致（与 evidence_rag.reconcile_status 同一规则）
  const OPPOSITE_RE = /方向(?:可能)?与指标(?:变化)?相反|方向相反|相反证据/;
  const HEDGED_RE = /暂缺|缺[^，。；]{0,4}依据|只能算间接|理论上|间接支持/;
  const LOCAL_ONLY_RE = /本地(?:核查|模型)/;
  const CAVEAT_RE = /未直接|不能直接|无法直接|并非直接|未区分|未量化|未说明|未写明|未给出|未提供|未见|不是平台|不是[^，。；]{0,8}(?:公告|事件|变更)|非官方|单一|单个|单品牌|单场|可信度|评论|仍需核对|待核|外推|仅限|集中在/;   // 与 evidence_rag._CAVEAT_RE 一致
  const strongOpposite = (t) => OPPOSITE_RE.test(t || '') && !LOCAL_ONLY_RE.test(t || '');
  function reconcileStatus(status, claim, refTexts, mainCardTexts) {
    if (status !== 'direct' && status !== 'indirect') return status;
    claim = claim || '';
    if (strongOpposite(claim)) return 'contradict';
    if (HEDGED_RE.test(claim) || OPPOSITE_RE.test(claim)) return 'indirect';
    if (refTexts.some(strongOpposite)) return 'contradict';
    // 超过一半的主要证据自己写着保留（未直接说明、范围不清、单个案例等）：最多间接解释
    if (status === 'direct' && Array.isArray(mainCardTexts) && (!mainCardTexts.length || mainCardTexts.filter((t) => CAVEAT_RE.test(t || '')).length * 2 > mainCardTexts.length)) return 'indirect';
    return status;
  }
  function lineStatus(line, key, editsObj) {
    if (line.added) return 'manual';
    const edit = (editsObj || edits)[key] || {};
    if (edit.pending) return 'pending';
    if (line.period_review) return line.evidence_status === 'missing' && !(edit.extra || []).length ? 'missing' : 'pending';   // 访问期改过，引用的期后新闻已移出
    const claim = activeClaim(line, edit);
    const hasRefEdits = Boolean((edit.removed && edit.removed.length) || (edit.extra && edit.extra.length));
    if (!hasRefEdits && (line.crosscheck || []).some(g=>g.result==='存在相反证据' || g.result==='方向相反')) return 'contradict';
    let status = line.evidence_status || '';
    let refs = line.refs || [];
    if (hasRefEdits) {
      refs = lineRefs(line, edit);
      if (!refs.length) return 'missing';
      if (refs.some((r) => r && r.opposite)) return 'contradict';
      const isLead = (r) => /^(?:待复核材料|背景参考|外部\/承运商线索)/.test(String((r && r.text) || ''));
      if ((edit.extra || []).some((r) => !isLead(r))) status = 'direct';
      else if (refs.every(isLead)) status = 'indirect';
      else status = line.evidence_status === 'contradict' ? 'direct' : (line.evidence_status || 'direct');
    } else if (status === 'direct' && Array.isArray(line.cards) && line.cards.length && !line.cards.some((c) => c && c.role === 'main')) {
      status = 'indirect';   // 只有辅助材料，最多算间接解释（旧稿也按这条显示）
    }
    const mainTexts = hasRefEdits || !Array.isArray(line.cards) ? null
      : line.cards.filter((c) => c && c.role === 'main').map((c) => [c.key_fact, c.news_detail, c.excerpt, c.mechanism, c.role_reason].concat(typeof c.open_questions === 'string' ? [c.open_questions] : (c.open_questions || [])).filter(Boolean).join(' '));
    const result = reconcileStatus(status, claim, refs.map((r) => String((r && r.text) || '')), mainTexts);
    // 改写成另一种说法后，「同期事件有报道」「间接解释」是对原句的判断：研究员勾「依据能支撑改后的句子」之前先算待核实
    if (claimRewritten(line, edit) && (result === 'direct' || result === 'indirect')) return 'pending';
    return result;
  }
  // Both action surfaces use the same effective status as the report badge.
  function reviewButton(key, status, inDrawer) {
    const edit = edits[key] || {};
    const explain = status === 'pending' && !edit.pending;
    const action = explain ? 'review-reason' : 'pending';
    const label = edit.pending ? npsText('取消人工标记', 'Remove manual flag')
      : explain ? npsText('查看核实原因', 'Why review?')
      : edit.claim_ok ? npsText('重新标记', 'Flag again')
      : npsText('标为待核实', 'Flag for review');
    const attrs = inDrawer ? 'class="nps-btn sm" data-dw="' + action + '"'
      : 'class="nps-qa-btn is-pending' + (edit.pending ? ' is-on' : '') + '" data-qa="' + action + '" data-qa-key="' + esc(key) + '"';
    return '<button type="button" ' + attrs + '>' + esc(label) + '</button>';
  }
  function reviewReason(line, edit) {
    if (line.period_review) return npsText(
      '调研日期已调整。请核对引用事件是否发生在新的调研时间范围内，再检查归因句是否仍有依据。',
      'Fieldwork dates changed. Check whether the events fall within the revised period and still support the claim.');
    if (line.evidence_status !== 'pending' && claimRewritten(line, edit)) return npsText(
      '归因句已改写，尚未确认原有依据能否支持新表述。请对照原文，确认后勾选“已核对依据，能支撑这句话”。',
      'The claim was rewritten. Compare it with the sources and confirm that the evidence supports the new wording.');
    return npsText('原报告将这条归因列为待核实，未提供更具体的原因。请对照原文检查事件时间、涉及范围和证据方向。',
      'The original report flagged this claim without a specific reason. Check the timing, scope and direction of the evidence.');
  }
  function showReviewReason() {
    const note = $('dw-review-reason');
    if (!note) return;
    note.hidden = false;
    syncDrawerPosition();
    note.focus({preventScroll:true});
    note.scrollIntoView({block:'nearest'});
  }
  function flagMessage(line, key) {
    if (edits[key]?.pending) return npsText('已标为待核实', 'Flagged for review');
    return lineStatus(line, key) === 'pending'
      ? npsText('已取消人工标记，系统仍提示待核实', 'Manual flag removed. The system still requires review.')
      : npsText('已取消人工标记', 'Manual flag removed');
  }
  // 来源标签说明（交付格式沿用「官方 / 媒体 / 链接」，这里只加悬浮提示）
  function sourceTagTitle(text) {
    const t = String(text || '');
    const tip = /^链接/.test(t) ? '链接：新闻稿、博客、论坛等，引用前点开核对'
      : '';
    return tip ? ' title="' + esc(tip) + '"' : '';
  }
  function segHtml(seg) {
    if (/^https?:\/\//i.test(seg.url || '')) return '<a href="' + esc(seg.url) + '" target="_blank" rel="noopener noreferrer" style="' + RICH.link + '"' + sourceTagTitle(seg.text) + '>' + esc(seg.text) + '</a>';
    const style = RICH[seg.style] || '';
    return style ? '<span style="' + style + '">' + esc(seg.text) + '</span>' : esc(seg.text);
  }
  // ---- 整条删除、人工补充、跨平台小结：都记在 edits 里（edits.__extra 存补充的归因和小结），随修改一起保存到本机和服务器 ----
  function peekExtra(editsObj) { const src = editsObj || edits; return (src && src.__extra) || { added: {} }; }
  function extraState() {
    if (!edits.__extra || typeof edits.__extra !== 'object') edits.__extra = { added: {}, seq: 0 };
    if (!edits.__extra.added) edits.__extra.added = {};
    return edits.__extra;
  }
  function cleanupExtra() {
    const ex = edits.__extra;
    if (!ex) return;
    Object.keys(ex.added || {}).forEach((pi) => { if (!ex.added[pi] || !ex.added[pi].length) delete ex.added[pi]; });
    if (!Object.keys(ex.added || {}).length && !Object.keys(ex.charts || {}).length && ex.summary == null) delete edits.__extra;
  }
  function editCount() {
    let n = Object.keys(edits).filter((k) => k !== '__extra').length;
    const ex = peekExtra();
    Object.values(ex.added || {}).forEach((arr) => { n += (arr || []).length; });
    if (ex.summary != null) n += 1;
    n += Object.keys(ex.charts || {}).length;
    return n;
  }
  function segText(line) { return ((line && line.segments) || []).map((s) => s.text || '').join(''); }
  function lineText(line) { return (line.kind === 'title' ? '' : BULLET) + segText(line); }
  function isLongTitle(line) { return !!line && line.kind === 'title' && (line.horizon === 'long' || /长线/.test(segText(line))); }
  // interactive=true 时（页面上）缺的部分显示占位提示；复制 / 导出时只输出填了的内容，占位提示不进交付稿。
  function addedLine(add, interactive) {
    const sign = ['up', 'down', 'flat'].includes(add.sign) ? add.sign : 'up';
    const mark = { up: '[+] ', down: '[-] ', flat: '[=] ' }[sign];
    const claim = String(add.claim || '').trim();
    const metrics = String(add.metrics || '').trim();
    const segs = [{ text: mark, style: sign }];
    if (interactive !== false) {
      segs.push({ text: metrics || '（填写指标及变化）', style: 'bold' }, { text: '：' + (claim || '（填写归因说明）') });
    } else if (metrics && claim) {
      segs.push({ text: metrics, style: 'bold' }, { text: '：' + claim });
    } else {
      segs.push(metrics ? { text: metrics, style: 'bold' } : { text: claim });
    }
    return {
      kind: 'group', added: true, manual_id: add.id != null ? '人工' + add.id : '', sign, claim, refs: add.refs || [], items: [], cards: [],
      horizon: add.horizon, horizon_title: add.horizon === 'long' ? '长线看' : '本季度变化',
      incomplete: !(metrics && claim),
      segments: segs.concat(refSegments(add.refs || [])),
    };
  }
  // 旧版归因稿把“【CS指定 · 显著性】”写在正文开头；按交付模板挪成页面上的标记，不进复制和导出。
  function normalizeReport(report) {
    ((report && report.platform_briefs) || []).forEach((b) => (b.rich || []).forEach((line) => {
      if (!line || line.kind !== 'group' || !Array.isArray(line.segments) || !line.segments.length) return;
      const m = /^【(CS指定[^】]*)】$/.exec(String(line.segments[0].text || ''));
      if (m) { line.segments = line.segments.slice(1); if (!line.focus_note) line.focus_note = m[1]; }
    }));
    return report;
  }
  // 没有长线看时的说明。整份表都没有更早一期：完整原因只在第一个缺长线的平台写一次，其余平台写短句；
  // 只有某个平台缺：写这个平台的原因。
  function noLongPlaceholder(brief, pi) {
    const manual = '可手动补充。';
    const info = longTermInfo(currentRun || {});
    if (info.baseline) {
      const rows = ((currentRun && (currentRun.kpi_rows || currentRun.records)) || [])
        .filter((r) => r.brand === brief.platform && (!r.segment || r.segment === 'Total'));
      return rows.some((r) => r.baseline != null)
        ? brief.platform + ' 在 ' + info.baseline + ' → ' + info.curr + ' 没有达到阈值的变化；' + manual
        : brief.platform + ' 在 ' + info.baseline + ' 没有数据，写不了长线看；' + manual;
    }
    const firstNoLong = (((currentReport && currentReport.platform_briefs) || []).findIndex((bb) => !(bb.rich || []).some((ln) => ln.kind === 'title' && isLongTitle(ln))));
    if (firstNoLong !== -1 && firstNoLong !== pi) return '暂无长线对比';
    return noLongReason(info) + '，写不了长线看。'
      + (info.yoy ? '需上传带去年同期（' + info.yoy + '）列的表，或手动补充。' : manual);
  }
  function briefEntries(brief, pi, interactive, editsObj) {
    const map = editsObj || edits;
    const rich = brief.rich || [];
    const added = (peekExtra(map).added || {})[pi] || [];
    const entries = [];
    if (!rich.length) return entries;
    const pushAdded = (secKey) => {
      added.forEach((add) => {
        if (add.section !== secKey) return;
        if (!interactive && !String(add.metrics || '').trim() && !String(add.claim || '').trim()) return;
        entries.push({ key: pi + '-a' + add.id, line: addedLine(add, interactive), added: add, secKey });
      });
      if (interactive) entries.push({ addSlot: secKey, secKey });
    };
    let secKey = null;
    let hasLong = false;
    if (rich[0].kind !== 'title') {
      secKey = pi + '-tc';
      if (!brief.compact && !rich[0].compact) entries.push({ key: secKey, synthetic: true, secKey, line: { kind: 'title', horizon: 'current', segments: [{ text: '✅本季度变化', style: 'title' }] } });
    }
    rich.forEach((line, li) => {
      const key = pi + '-' + li;
      if (line.kind === 'title') {
        if (secKey) pushAdded(secKey);
        secKey = key;
        if (isLongTitle(line)) hasLong = true;
      }
      entries.push({ key, line, secKey, deleted: !!(map[key] && map[key].deleted) });
    });
    if (secKey) pushAdded(secKey);
    if (!hasLong) {
      const longKey = pi + '-tl';
      const longAdds = added.filter((a) => a.section === longKey && (interactive || String(a.metrics || '').trim() || String(a.claim || '').trim()));
      // 整张表都没有长线对比期时，不在每个平台下重复空的「长线看」（第 1 步已写明没有长线看）
      const tableHasLong = !!longTermInfo(currentRun || {}).baseline;
      if ((interactive && tableHasLong) || longAdds.length) {
        entries.push({ key: longKey, synthetic: true, secKey: longKey, line: { kind: 'title', horizon: 'long', segments: [{ text: '✅长线看', style: 'title' }] } });
        if (interactive && !longAdds.length) entries.push({ placeholder: noLongPlaceholder(brief, pi), secKey: longKey });
        pushAdded(longKey);
      }
    }
    return entries;
  }
  function entryVisibleUnderFilter(entry) {
    if (!entry || !entry.line || entry.line.kind === 'title') return false;
    if (hideDeleted && entry.deleted && activeStatusFilter !== 'deleted') return false;
    if (hideMissing && !entry.deleted && !entry.line.focus_note && lineStatus(entry.line, entry.key) === 'missing') return false;
    if (!activeStatusFilter) return true;
    if (activeStatusFilter === 'deleted') return !!entry.deleted;
    return !entry.deleted && entry.line.kind === 'group' && lineStatus(entry.line, entry.key) === activeStatusFilter;
  }
  // 原声和新闻依据默认收起，正文只留结论；展开状态按条记住，重画不丢。只影响页面显示，复制和导出不变。
  const openEvidence = new Set();
  let allEvidenceOpen = false;
  const evidenceOpen = (key) => allEvidenceOpen !== openEvidence.has(key);
  function evidenceLabel(count, open) {
    return npsText((open ? '收起引用' : '引用 ' + count + ' 条'), (open ? 'Hide sources' : count + ' source' + (count > 1 ? 's' : '')));
  }
  function claimHtml(line, key) {
    const segments = lineSegments(line, key);
    const at = line.kind === 'group' ? segments.findIndex((s) => s.style === 'ref' && /^[(（]/.test(String(s.text || ''))) : -1;
    if (at < 0) return segments.map(segHtml).join('');
    const evidence = segments.slice(at);
    const text = evidence.map((s) => s.text || '').join('');
    const count = line.refs ? lineRefs(line, edits[key] || {}).length || 1 : (text.match(/[①②③④⑤⑥⑦⑧⑨⑩]/g) || [1]).length;
    const open = evidenceOpen(key);
    return segments.slice(0, at).map(segHtml).join('')
      + '<span class="nps-ev' + (open ? ' is-open' : '') + '">' + evidence.map(segHtml).join('') + '</span>'
      + '<button type="button" class="nps-ev-btn" data-ev="' + esc(key) + '" data-ev-count="' + count + '" aria-expanded="' + open + '">' + evidenceLabel(count, open) + '</button>';
  }
  function syncEvidenceToggle() {
    const toggle = $('anomaly-toggle-evidence');
    if (toggle) toggle.checked = Boolean(allEvidenceOpen);
  }
  $('anomaly-toggle-evidence')?.addEventListener('change', (event) => {
    allEvidenceOpen = Boolean(event.target.checked);
    openEvidence.clear();
    redraw();
  });
  function briefHtml(brief, pi) {
    const allEntries = briefEntries(brief, pi, !historyArchived);
    const visibleBySec = new Set();
    allEntries.forEach((e) => {
      if (entryVisibleUnderFilter(e) && e.secKey) visibleBySec.add(e.secKey);
    });
    let html = '';
    let open = false;
    let visibleCount = 0;
    const openUl = () => { if (!open) { html += '<ul style="margin:2px 0 6px;padding-left:20px">'; open = true; } };
    const closeUl = () => { if (open) { html += '</ul>'; open = false; } };
    allEntries.forEach((entry) => {
      const secHasVisible = !activeStatusFilter ? true : visibleBySec.has(entry.secKey);
      if (entry.placeholder) {
        openUl();
        html += '<li class="nps-add-li' + (activeStatusFilter ? ' is-filtered-out' : '') + '"><span class="nps-placeholder">' + esc(entry.placeholder) + '</span></li>';
        return;
      }
      if (entry.addSlot) {
        openUl();
        html += '<li class="nps-add-li' + (activeStatusFilter ? ' is-filtered-out' : '') + '"><button type="button" class="nps-add-btn" data-add-sec="' + esc(entry.addSlot) + '">' + npsText('＋ 补充一条归因', '＋ Add finding') + '</button></li>';
        return;
      }
      const { key, line } = entry;
      const body = claimHtml(line, key);
      if (line.kind === 'title') {
        closeUl();
        html += '<p style="margin:6px 0 2px"' + (!secHasVisible ? ' class="is-filtered-out"' : '') + '>' + body + '</p>';
        return;
      }
      openUl();
      const show = entryVisibleUnderFilter(entry);
      if (show) visibleCount += 1;
      const status = !entry.deleted && line.kind === 'group' ? lineStatus(line, key) : '';
      let badge = '';
      if (entry.deleted) badge = '<span class="ev-badge ev-missing">' + npsText('已删除 · 不复制不导出', 'Deleted · excluded') + '</span>';
      else if (line.kind === 'group') {
        const st = STATUS[status];
        if (st) badge = '<span class="ev-badge ' + st[1] + '">' + npsText(st[0], st[2]) + '</span>';
      }
      const focus = line.focus_note ? '<span class="nps-focus-badge">' + esc(line.focus_note) + '</span>' : '';
      const qaButtons = !historyArchived
        ? '<span class="nps-quick-acts">'
          + (entry.deleted
            ? '<button type="button" class="nps-qa-btn" data-qa="restore" data-qa-key="' + esc(key) + '">' + npsText('恢复', 'Restore') + '</button>'
            : '<button type="button" class="nps-qa-btn is-del" data-qa="delete" data-qa-key="' + esc(key) + '">' + npsText('删除', 'Delete') + '</button>')
          + (!entry.deleted && line.kind === 'group' && !entry.added
            ? reviewButton(key, status, false)
            : '')
          + '</span>'
        : '';
      const cls = [key === selectedKey ? 'is-sel' : '', entry.deleted ? 'is-deleted' : '', !show ? 'is-filtered-out' : ''].filter(Boolean).join(' ');
      html += '<li data-line="' + esc(key) + '" tabindex="0" role="button" aria-pressed="' + (key === selectedKey ? 'true' : 'false') + '" class="' + cls + '">' + body + focus + badge
        + (drawerDrafts[key] && Object.keys(drawerDrafts[key]).length ? '<span class="nps-draft-flag">' + npsText('未保存', 'Unsaved') + '</span>' : '')
        + qaButtons + '</li>';
    });
    closeUl();
    return { html, visibleCount };
  }
  // 复制 / 导出用：只含最终内容（去掉删除的、页面标记和空段落）
  function richListHtml(rich) {
    let html = '';
    let open = false;
    rich.forEach((line) => {
      const body = (line.segments || []).map(segHtml).join('');
      if (line.kind === 'title') {
        if (open) { html += '</ul>'; open = false; }
        html += '<p style="margin:6px 0 2px">' + body + '</p>';
        return;
      }
      if (!open) { html += '<ul style="margin:2px 0 6px;padding-left:20px">'; open = true; }
      html += '<li style="margin:3px 0">' + body + '</li>';
    });
    return html + (open ? '</ul>' : '');
  }
  function summaryOriginal(reportObj) {
    const rep = reportObj || currentReport;
    return String((rep && rep.stats && rep.stats.platform_summary) || '').trim();
  }
  function summaryText(reportObj, editsObj) {
    const s = peekExtra(editsObj).summary;
    if (s && s.deleted) return '';
    if (s && s.text != null) return String(s.text).trim();
    return summaryOriginal(reportObj);
  }
  function summaryTitle(countryCode) {
    const code = countryCode != null ? countryCode : (currentRun && currentRun.country_code);
    return '✅' + String(code || '').toUpperCase() + ' summary';
  }
  function editedBriefsFor(reportObj, editsObj) {
    const rep = reportObj || currentReport;
    const map = editsObj || edits;
    return ((rep && rep.platform_briefs) || []).map((b, pi) => {
      if (!(b.rich && b.rich.length)) return { platform: b.platform, attribution: b.attribution || '', rich: [] };
      const rich = briefEntries(b, pi, false, map)
        .filter((e) => e.line && !e.deleted)
        .map((e) => {
          const out = Object.assign({}, e.line, { segments: lineSegments(e.line, e.key, map) });
          delete out.focus_note;
        out._line_key = e.key;
        if (e.line.kind === 'group' && !e.line.added) {
          const change = map[e.key] || {};
          out.claim = activeClaim(e.line, change) || '';
          out.refs = lineRefs(e.line, change);
          out._needs_review = lineStatus(e.line, e.key, map) === 'pending' ||
            (!change.claim_ok && Boolean(change.removed?.length || change.extra?.length));
          out.evidence_status = lineStatus(e.line, e.key, map) || e.line.evidence_status;
        }
          if (e.line.kind === 'group') out.review_status = (STATUS[lineStatus(e.line, e.key, map)] || [''])[0];   // 导出 Excel「审稿状态」页
          return out;
        })
        // 段落下的条目全删光时，不留孤立的「✅本季度变化」「✅长线看」标题
        .filter((line, i, arr) => {
          if (line.kind !== 'title') return true;
          for (let j = i + 1; j < arr.length && arr[j].kind !== 'title'; j += 1) return true;
          return false;
        });
      return { platform: b.platform, attribution: rich.map(lineText).join('\n'), rich, emptied: !rich.length };
    })
      // 某平台的条目全删光：整行不进复制和导出
      .filter((b) => !b.emptied)
      .map((b) => { delete b.emptied; return b; });
  }
  function buildClipboardContent(reportObj, editsObj, countryCode) {
    const cell = 'border:1px solid #d0d5dd;padding:6px 10px;vertical-align:top;font-size:13.5px;line-height:1.75;color:#1d2939';
    const sTitle = summaryTitle(countryCode);
    const summary = summaryText(reportObj, editsObj);
    const briefs = editedBriefsFor(reportObj, editsObj);
    const summaryHtml = summary
      ? '<p style="margin:0 0 4px"><span style="' + RICH.title + '">' + esc(sTitle) + '</span></p><p style="margin:0 0 10px;font-weight:700">' + esc(summary) + '</p>'
      : '';
    const html = summaryHtml + '<table style="border-collapse:collapse;width:100%"><thead><tr><th style="' + cell + ';background:#f2f4f7;text-align:left">平台</th><th style="' + cell + ';background:#f2f4f7;text-align:center">归因</th></tr></thead><tbody>'
      + briefs.map((b) => '<tr><td style="' + cell + ';vertical-align:middle;font-weight:700;font-size:16px;white-space:nowrap">' + esc(b.platform) + '</td><td style="' + cell + '">'
        + (b.rich.length ? richListHtml(b.rich) : '<div style="white-space:pre-wrap">' + esc(b.attribution) + '</div>') + '</td></tr>').join('')
      + '</tbody></table>';
    const body = briefs.map((b) => b.platform + '\n' + b.attribution).join('\n\n');
    const text = summary ? sTitle + '\n' + summary + '\n\n' + body : body;
    return { html, text };
  }
  // 飞书版：有大表就排成「品牌总结 + 七列表」，旧稿没有大表时用两列表
  async function feishuContent(runObj, reportObj, editsObj) {
    const plain = buildClipboardContent(reportObj, editsObj, runObj.country_code);
    const briefs = editedBriefsFor(reportObj, editsObj);
    const summary = summaryText(reportObj, editsObj);
    const payload = await api('/api/anomaly/deep-dive-view', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_id: runObj.run_id, report_generated_at: String(reportObj.generated_at || ''), platform_briefs: briefs }),
    });
    const html = payload.deep_dive
      ? window.npsFeishu.build({ deep: withCharts(payload.deep_dive, editsObj), briefs, summary, countryLabel: runObj.country_label,
        fieldDates: runObj.field_start && runObj.field_end ? runObj.field_start + ' – ' + runObj.field_end : '' })
      : window.npsFeishu.buildTwoColumns({ title: summaryTitle(runObj.country_code), summary,
        briefs: briefs.map((b) => ({ platform: b.platform, attribution: b.attribution, html: b.rich.length ? richListHtml(b.rich) : '' })) });
    return { html, text: plain.text };
  }
  function tableHtml(interactive) {
    const briefs = (currentReport && currentReport.platform_briefs) || [];
    if (interactive) {
      const npsRows = ((currentRun && (currentRun.kpi_rows || currentRun.records)) || []).filter((r) => r.question_id === 'NPS' && isTotalSeg(r.segment));
      const npsChip = (platform) => {
        const r = npsRows.find((x) => String(x.brand || '').toLowerCase() === String(platform || '').toLowerCase());
        if (!r) return '';
        const g = Number(r.gap) || 0;
        return '<span class="pf-nps ' + (g > 0 ? 'up' : g < 0 ? 'down' : '') + '">' + (g > 0 ? '▲ ' : g < 0 ? '▼ ' : '') + 'NPS ' + esc(pt(g).replace(' ', '')) + '</span>';
      };
      let anyRow = false;
      const rowsHtml = briefs.map((b, pi) => {
        if (!(b.rich && b.rich.length)) {
          const showPlain = !activeStatusFilter;
          if (showPlain) anyRow = true;
          return '<tr' + (!showPlain ? ' class="is-filtered-out"' : '') + '><td class="pf">' + esc(b.platform) + npsChip(b.platform) + '</td><td><div style="white-space:pre-wrap">' + esc(b.attribution) + '</div></td></tr>';
        }
        const res = briefHtml(b, pi);
        const hideTr = activeStatusFilter && res.visibleCount === 0;
        if (!hideTr) anyRow = true;
        return '<tr' + (hideTr ? ' class="is-filtered-out"' : '') + '><td class="pf">' + esc(b.platform) + npsChip(b.platform) + '</td><td>' + res.html + '</td></tr>';
      }).join('');
      return '<table class="nps-table"><thead><tr><th>' + npsText('平台', 'Platform') + '</th><th>' + npsText('归因', 'Attribution') + '</th></tr></thead><tbody>'
        + rowsHtml
        + (!anyRow && activeStatusFilter ? '<tr><td colspan="2" style="padding:18px;text-align:center;color:#606c7d">没有符合筛选的条目。</td></tr>' : '')
        + '</tbody></table>';
    }
    return buildClipboardContent(currentReport, edits, currentRun && currentRun.country_code).html;
  }
  function editedBriefs() { return editedBriefsFor(currentReport, edits); }
  function plainCopyText() { return buildClipboardContent(currentReport, edits, currentRun && currentRun.country_code).text; }
  const pendingDraftSaves = new Map();
  const draftVersionKey = (run, report) => run && report ? run.run_id + ':' + (report.generated_at || '') : '';
  let savedDraftAt = '';

  function persist(options = {}) {
    if (historyArchived || !currentRun || !currentReport) return;
    exportCache = null;
    const key = draftVersionKey(currentRun, currentReport);
    const previous = pendingDraftSaves.get(key);
    const savedAt = options.savedAt || (options.localOnly ? '' :
      new Date(Math.max(Date.now(), (Date.parse(savedDraftAt) || 0) + 1)).toISOString());
    savedDraftAt = savedAt;
    const savedLocally = store('anomalyLastReport:' + currentRun.run_id,
      JSON.stringify({ report: currentReport, edits, saved_at: savedAt }));
    if (options.localOnly) return;

    clearTimeout(previous?.timer);
    const pending = {
      body: JSON.stringify({
        run_id: currentRun.run_id, report_generated_at: String(currentReport.generated_at || ''),
        edits, saved_at: savedAt,
      }),
      savedLocally,
      attempts: 0,
      sending: false,
      timer: null,
    };
    pendingDraftSaves.set(key, pending);
    setSaved(npsText('正在保存…', 'Saving…'), '');
    pending.timer = setTimeout(() => saveDraft(key), 500);
  }

  async function saveDraft(key) {
    const pending = pendingDraftSaves.get(key);
    if (!pending || pending.sending) return;
    clearTimeout(pending.timer);
    pending.sending = true;
    const visible = () => !historyArchived && key === draftVersionKey(currentRun, currentReport)
      && pendingDraftSaves.get(key) === pending;
    if (visible()) setSaved(npsText('正在保存…', 'Saving…'), '');
    try {
      await api('/api/anomaly/save-edits', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: pending.body,
      });
      if (visible()) setSaved(npsText('已保存到历史归因报告', 'Saved to report history'), 'is-ok');
      if (pendingDraftSaves.get(key) === pending) pendingDraftSaves.delete(key);
      historyStale = true;
      refreshHistoryIfOpen();
    } catch (error) {
      if (pendingDraftSaves.get(key) !== pending) return;
      const retryable = !error.status || error.status >= 500;
      if (visible()) {
        const where = pending.savedLocally
          ? npsText('修改已保留在此浏览器。', 'Edits are saved in this browser.')
          : npsText('修改仍在此页面。请先保存，再关闭页面。', 'Edits are available in this page. Save before closing it.');
        const message = error.status === 409
          ? npsText('服务器上已有更新的报告或修改。', 'The server has a newer report or newer edits.')
          : error.message;
        setSaved(where + ' ' + message, 'is-bad', retryable);
      }
      if (retryable && pending.attempts < 3 && navigator.onLine) {
        pending.attempts += 1;
        pending.timer = setTimeout(() => saveDraft(key), 1000 * 2 ** pending.attempts);
      }
    } finally {
      pending.sending = false;
    }
  }

  function setSaved(text, cls, retry = false) {
    const el = $('anomaly-saved');
    el.textContent = text;
    el.className = 'nps-saved' + (cls ? ' ' + cls : '');
    const button = $('anomaly-save-retry');
    button.textContent = npsText('重新保存', 'Retry save');
    button.hidden = !retry;
  }
  $('anomaly-save-retry').addEventListener('click', () => saveDraft(draftVersionKey(currentRun, currentReport)));
  window.addEventListener('online', () => {
    for (const key of pendingDraftSaves.keys()) saveDraft(key);
  });

  function renderLegend() {
    const counts = {};
    let deleted = 0;
    let missingNonCs = 0;
    let missingCs = 0;
    ((currentReport && currentReport.platform_briefs) || []).forEach((b, pi) => briefEntries(b, pi, true).forEach((entry) => {
      if (!entry.line || entry.line.kind !== 'group') return;
      if (entry.deleted) { deleted += 1; return; }
      const st = lineStatus(entry.line, entry.key);
      counts[st] = (counts[st] || 0) + 1;
      if (st === 'missing' && entry.line.focus_note) missingCs += 1;
      if (st === 'missing' && !entry.line.focus_note) missingNonCs += 1;
    }));
    const total = Object.values(counts).reduce((a, b) => a + b, 0);
    if (activeStatusFilter === 'deleted' && !deleted) activeStatusFilter = '';
    else if (activeStatusFilter && activeStatusFilter !== 'deleted' && !counts[activeStatusFilter]) activeStatusFilter = '';
    const filterPills = ['<button type="button" class="nps-filter-pill nps-filter-all' + (!activeStatusFilter ? ' is-active' : '') + '" data-filter="">' + npsText('全部 ', 'All ') + total + '</button>']
      .concat(Object.keys(STATUS).filter((k) => counts[k]).map((k) => '<button type="button" class="nps-filter-pill ' + STATUS[k][1] + (activeStatusFilter === k ? ' is-active' : '') + '" data-filter="' + k + '">' + npsText(STATUS[k][0], STATUS[k][2]) + ' ' + counts[k] + '</button>'));
    if (deleted) {
      filterPills.push('<button type="button" class="nps-filter-pill ev-missing' + (activeStatusFilter === 'deleted' ? ' is-active' : '') + '" data-filter="deleted">' + npsText('已删除 ', 'Deleted ') + deleted + '</button>');
      filterPills.push('<button type="button" class="nps-btn sm" data-act="toggle-hide-deleted" style="min-height:26px;padding:0 10px;font-size:13px">' + (hideDeleted ? npsText('显示已删除', 'Show deleted') : npsText('隐藏已删除', 'Hide deleted')) + '</button>');
    }
    if (missingNonCs) {
      filterPills.push('<button type="button" class="nps-btn sm" data-act="toggle-hide-missing" aria-pressed="' + hideMissing
        + '" title="' + npsText('只影响页面显示', 'Changes what appears on screen only') + '">'
        + (hideMissing ? npsText('显示缺依据项', 'Show unsupported') : npsText('隐藏缺依据项', 'Hide unsupported')) + '</button>');
    }
    if (!historyArchived && (missingNonCs || missingCs)) {
      filterPills.push('<button type="button" class="nps-btn sm nps-exclude" data-act="batch-del-missing" title="'
        + npsText('从复制和导出中排除非 CS 项。CS 指定项保留并标为待核实。', 'Exclude non-CS items from copies and downloads. Keep CS requests for review.') + '">'
        + (missingNonCs ? npsText('排除缺依据项', 'Exclude unsupported') + ' (' + missingNonCs + ')'
          : npsText('CS 项标待核实', 'Flag CS items')) + '</button>');
    }
    $('anomaly-legend').innerHTML = filterPills.join('');
    syncEvidenceToggle();
  }
  if ($('anomaly-legend')) {
    $('anomaly-legend').addEventListener('click', (event) => {
      const pill = event.target.closest('[data-filter]');
      if (pill) {
        const next = pill.dataset.filter || '';
        activeStatusFilter = (activeStatusFilter === next && next !== '') ? '' : next;
        if (activeStatusFilter === 'missing') hideMissing = false;
        redraw();
        $('anomaly-legend').querySelector('.nps-filter-pill.is-active')?.focus({ preventScroll: true });
        return;
      }
      const actBtn = event.target.closest('[data-act]');
      if (!actBtn) return;
      if (actBtn.dataset.act === 'toggle-hide-missing') {
        hideMissing = !hideMissing;
        if (hideMissing && activeStatusFilter === 'missing') activeStatusFilter = '';
        redraw();
        $('anomaly-legend').querySelector('[data-act="toggle-hide-missing"]')?.focus({ preventScroll: true });
        return;
      }
      if (actBtn.dataset.act === 'toggle-hide-deleted') {
        hideDeleted = !hideDeleted;
        if (hideDeleted && activeStatusFilter === 'deleted') activeStatusFilter = '';
        redraw();
        return;
      }
      if (actBtn.dataset.act === 'batch-del-missing' && currentReport && !historyArchived) {
        const prevEdits = JSON.parse(JSON.stringify(edits));
        let excluded = 0;
        let review = 0;
        (currentReport.platform_briefs || []).forEach((b, pi) => briefEntries(b, pi, true).forEach((entry) => {
          if (!entry.line || entry.line.kind !== 'group' || entry.deleted || entry.added) return;
          if (lineStatus(entry.line, entry.key) !== 'missing') return;
          if (entry.line.focus_note) {
            edits[entry.key] = { ...edits[entry.key], pending: true };
            review += 1;
          } else {
            edits[entry.key] = { ...edits[entry.key], deleted: true };
            excluded += 1;
          }
        }));
        if (!(excluded || review)) return;
        persist();
        redraw();
        $('anomaly-legend').querySelector('.nps-filter-all')?.focus({ preventScroll: true });
        if (selectedKey) openDrawer(selectedKey);
        const changes = [
          excluded && npsText('已从交付中排除 ' + excluded + ' 项', 'Excluded ' + excluded + ' items from delivery'),
          review && npsText('已保留 ' + review + ' 项 CS 指定项供复核', 'Kept ' + review + ' CS requests for review'),
        ].filter(Boolean);
        showUndoToast(changes.join(' · '), () => {
          edits = prevEdits;
          persist();
          redraw();
          if (selectedKey) openDrawer(selectedKey);
        });
      }
    });
  }
  function renderSummary() {
    const box = $('anomaly-summary-result');
    if (!box) return;
    const original = summaryOriginal();
    const s = peekExtra().summary;
    if (!original && !(s && s.text)) { box.innerHTML = ''; return; }
    const deleted = !!(s && s.deleted);
    const text = s && s.text != null ? s.text : original;
    box.innerHTML = '<div class="nps-summary-box' + (selectedKey === 'summary' ? ' is-sel' : '') + '" data-line="summary" tabindex="0" role="button"'
      + (deleted ? ' style="color:#606c7d;text-decoration:line-through"' : '') + '>'
      + '<div><span style="' + (deleted ? '' : RICH.title) + '">' + esc(summaryTitle()) + '</span>'
      + (deleted ? ' <span class="ev-badge ev-missing">已删除 · 不复制不导出</span>' : (s && s.text != null ? ' <span class="ev-badge ev-direct">已修改</span>' : ''))
      + (drawerDrafts.summary && Object.keys(drawerDrafts.summary).length ? '<span class="nps-draft-flag">未保存</span>' : '') + '</div>'
      + '<div style="font-weight:700;margin-top:2px">' + esc(text) + '</div></div>';
  }
  let deepDiveRefreshTimer = 0;
  function redraw() {
    insight?.schedule();
    $('anomaly-report-result').innerHTML = tableHtml(true);
    renderSummary();
    renderLegend();
    syncExtaiPanel();
    const ddView = $('anomaly-deepdive-view');
    if (ddView && !ddView.hidden && deepDiveHtml) {
      clearTimeout(deepDiveRefreshTimer);
      deepDiveRefreshTimer = setTimeout(() => {
        if (!$('anomaly-deepdive-view').hidden && deepDiveHtml) loadDeepDiveView();
      }, 1000);
    }
  }
  // 轻动画：刚改过的那一条闪一下；新打开的归因稿逐行出现（纯视觉，不影响数据）
  function flashLine(key) {
    if (!key) return;
    const sel = '[data-line="' + String(key).replace(/["\\]/g, '\\$&') + '"]';
    const el = $('anomaly-report-result').querySelector(sel) || (key === 'summary' && $('anomaly-summary-result') ? $('anomaly-summary-result').querySelector(sel) : null);
    if (el) el.classList.add('is-flash');
  }
  let enterTimer = 0;
  function playReportEnter() {
    const box = $('anomaly-report-result');
    box.classList.remove('is-entering');
    void box.offsetWidth;
    box.classList.add('is-entering');
    clearTimeout(enterTimer);
    enterTimer = setTimeout(() => box.classList.remove('is-entering'), 1000);
  }

  function uniqueExternalLeads(stats) {
    const out = [];
    const seen = new Set();
    ((stats && stats.external_context) || []).forEach((ld) => {
      if (!ld) return;
      const k = String(ld.url || ld.title || ld.excerpt || '').trim().toLowerCase();
      if (!k || seen.has(k)) return;
      seen.add(k);
      out.push(ld);
    });
    return out;
  }

  function matchingExternalLeads(platform, line) {
    const stats = currentReport && currentReport.stats;
    const cardUrls = new Set(((line && line.cards) || []).map((c) => String((c && c.url) || '').trim().toLowerCase()).filter(Boolean));
    const qids = new Set(((line && line.items) || []).map((it) => it && it.question_id).filter(Boolean));
    return uniqueExternalLeads(stats).filter((ld) => {
      const u = String(ld.url || '').trim().toLowerCase();
      if (u && cardUrls.has(u)) return false;
      if (ld.targets && ld.targets.length && !ld.targets.includes(platform)) return false;
      if (qids.size && ld.questions && ld.questions.length && !ld.questions.some((q) => qids.has(q))) return false;
      return true;
    });
  }

  function appendExtraRefIfNew(line, edit, text, url, tag, opposite) {
    const cleanText = String(text || '').trim().replace(/[。；;]+$/, '');
    if (!cleanText) return;
    const cleanUrl = /^https?:\/\//i.test(url || '') ? String(url).trim() : '';
    const dup = lineRefs(line, edit).some((r) => {
      const rUrl = ((r.sources || [])[0] && r.sources[0].url || '').trim().toLowerCase();
      return (cleanUrl && rUrl === cleanUrl.toLowerCase()) || String(r.text || '').trim().replace(/[。；;]+$/, '') === cleanText;
    });
    if (!dup) {
      edit.extra = (edit.extra || []).concat([{
        text: cleanText,
        opposite: !!opposite,
        sources: cleanUrl ? [{ tag: tag || '媒体', url: cleanUrl }] : [],
      }]);
    }
  }

  function renderReport(payload, options) {
    exportCache = null;
    Object.keys(quickFindState).forEach((k) => {
      if (quickFindState[k] && quickFindState[k].timer) clearInterval(quickFindState[k].timer);
      if (quickFindState[k] && quickFindState[k].abort) quickFindState[k].abort.abort();
      delete quickFindState[k];
    });
    currentReport = normalizeReport(payload);
    insight?.start();
    hideDeepDiveView();
    selectedKey = '';
    lastDrawerKey = '';
    drawerDrafts = {};
    pendingNewAdd = null;
    activeStatusFilter = '';
    hideDeleted = false;
    const surveyStats = currentReport.stats || {};
    const failedReview = surveyStats.survey_failed_batches || surveyStats.survey_retry_errors ||
      surveyStats.survey_audit_errors || surveyStats.survey_alternative_errors;
    $('anomaly-action-note').textContent = failedReview ? '部分原声核验未完成，保留已完成的结果。请复核相关题项。' :
      (surveyStats.survey_scope_skipped || surveyStats.survey_input_error ? '原声未参与本次匹配，请检查市场、季度与原声文件。' : '');
    closeMenus();
    showFilters(false);
    $('anomaly-tech').open = false;
    $('anomaly-extai').open = false;
    $('anomaly-draft-panel').hidden = false;
    playReportEnter();
    $('anomaly-drawer').hidden = true;
    $('anomaly-work').classList.add('no-drawer');
    $('anomaly-work').style.gridTemplateColumns = '';
    const stats = payload.stats || {};
    const notes = [];
    const archivedView = !!((options && options.archived) || historyArchived);
    $('project-share').hidden = archivedView;
    const editCnt = editCount();
    const genAt = payload.generated_at ? '（' + esc(payload.generated_at) + ' 生成）' : '';
    if (archivedView) {
      notes.push(note('warn', '旧版' + genAt + (editCnt ? '，含 ' + editCnt + ' 处修改' : '') + '，只读。'
        + '要修改请点 <button type="button" class="nps-btn sm" data-restore-version="1">改用这一版</button>'));
    }
    if (stats.used_local_rag_fallback) notes.push(note('warn', '未配置 AI 模型，本次用本地检索匹配。'));
    if (Number(stats.failed_batch_count || 0)) notes.push(note('warn', stats.failed_batch_count + ' 批模型调用失败，已改用本地检索。'));
    let leadsHtml = '';
    const extLeads = uniqueExternalLeads(stats);
    if (extLeads.length) {
      const leadListHtml = extLeads.slice(0, 20).map((ld) => {
        const safeUrl = /^https?:\/\//i.test(ld.url || '') ? '<a href="' + esc(ld.url) + '" target="_blank" rel="noopener noreferrer" style="' + RICH.link + '">原文</a>' : '';
        const topicStatus = [ld.topic, ld.status].filter(Boolean).join(' · ');
        return '<li style="margin:4px 0"><span class="nps-tag review" style="margin-right:6px">' + esc(topicStatus || '外部线索') + '</span>'
          + '<b>' + esc(ld.title || ld.excerpt) + '</b>'
          + (ld.published ? ' <span style="color:#667085;font-size:13px">(' + esc(ld.published) + (ld.source ? ' · ' + esc(ld.source) : '') + ')</span>' : '')
          + (safeUrl ? ' ' + safeUrl : '')
          + '</li>';
      }).join('');
      leadsHtml = '<div class="nps-note info"><details><summary style="cursor:pointer;font-weight:700">同期外部事件线索 ' + extLeads.length + '</summary><ul style="margin:6px 0 2px;padding-left:18px;font-size:12.5px">' + leadListHtml + '</ul></details></div>';
    }
    $('anomaly-draft-notes').innerHTML = notes.join('');
    redraw();
    renderTech(stats,leadsHtml);
    $('anomaly-draft-panel').classList.toggle('is-archived', archivedView);
    refreshHistoryIfOpen(); // 更新历史里“正在查看”的标记
    const restoredMsg = (options && options.restored)
      ? ((currentReport.generated_at ? String(currentReport.generated_at).slice(5, 16) + ' 生成' : '之前生成') + (editCnt ? ' · ' + editCnt + ' 处修改' : '') + ' · 自动保存')
      : '';
    setSaved(archivedView ? '' : restoredMsg, '');
    syncReady();
    if (!archivedView) persist({ localOnly: true, savedAt: options?.savedAt || '' });
  }
  function renderTech(stats,leadsHtml) {
    const parsed = stats.custom_focus_parsed;
    $('nps-search-details').innerHTML = '<div>' + leadsHtml
      + note('info', '新闻预筛：共 ' + esc(stats.input_row_count || 0) + ' 条 → 本国相关 ' + esc(stats.country_relevant_row_count || 0) + ' → 提到相关品牌 ' + esc(stats.brand_relevant_row_count || 0) + ' → 时间窗口内 ' + esc(stats.window_row_count || 0) + ' → 参与匹配 ' + esc(stats.article_count || 0))
      + note('info', '平台归因采用新闻 ' + esc(stats.attribution_card_count || 0) + ' 条，待复核 ' + esc(stats.attribution_review_count || 0) + ' 条')
      + (parsed && parsed.raw ? note('info', '补充研究重点：「' + esc(parsed.raw) + '」→ 扩展检索词：' + esc((parsed.expanded_terms || []).slice(0, 18).join('、'))) : '')
      + (stats.external_context && stats.external_context.length ? note('info', '外部事件线索 ' + stats.external_context.length + ' 条（天气、物流、政策等），明细见证据 Excel') : '')
      + '</div>';
  }

  // 以前的版本 → 改回当前版本继续编辑（服务器把现在的最新版收进历史）
  $('anomaly-draft-notes').addEventListener('click', async (event) => {
    const btn = event.target.closest('[data-restore-version]');
    if (!btn || !currentRun || !currentReport || !historyArchived) return;
    if (!armButton(btn, '再点一次确认切换为当前编辑版')) return;
    btn.disabled = true;
    btn.textContent = '正在切换…';
    try {
      const payload = await api('/api/anomaly/restore-version', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: currentRun.run_id, generated_at: String(currentReport.generated_at || '') }),
      });
      store('anomalyLastReport:' + currentRun.run_id, '');
      renderRun(payload.run, { coverage: payload.coverage });
      loadHistory(true);
      goStep(2);
    } catch (error) {
      btn.disabled = false;
      btn.textContent = '改用这一版';
      $('anomaly-action-note').innerHTML = note('bad', '切换失败：' + esc(error.message || '请重试'));
    }
  });
  $('anomaly-report-result').addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    const li = event.target.closest('[data-line]');
    if (!li || event.target !== li) return;
    event.preventDefault();
    li.click();
  });
  $('anomaly-summary-result').addEventListener('click', (event) => {
    if (!event.target.closest('[data-line="summary"]')) return;
    if (selectedKey && selectedKey !== 'summary') flushDraftForKey(selectedKey);
    selectedKey = 'summary';
    redraw();
    openDrawer('summary');
  });
  $('anomaly-report-result').addEventListener('click', (event) => {
    if (event.target.closest('a')) return;
    const evBtn = event.target.closest('[data-ev]');
    if (evBtn) {
      const key = evBtn.dataset.ev;
      openEvidence.has(key) ? openEvidence.delete(key) : openEvidence.add(key);
      const open = evidenceOpen(key);
      evBtn.previousElementSibling.classList.toggle('is-open', open);
      evBtn.setAttribute('aria-expanded', String(open));
      evBtn.textContent = evidenceLabel(evBtn.dataset.evCount, open);
      scheduleDrawerSync();
      return;
    }
    const qaBtn = event.target.closest('[data-qa]');
    if (qaBtn?.dataset.qa === 'review-reason') {
      const key = qaBtn.dataset.qaKey;
      if (key !== selectedKey || !$('dw-review-reason')) {
        if (selectedKey && selectedKey !== key) flushDraftForKey(selectedKey);
        selectedKey = key;
        redraw();
        openDrawer(key);
      }
      showReviewReason();
      return;
    }
    if (qaBtn && currentReport && !historyArchived) {
      event.stopPropagation();
      const qa = qaBtn.dataset.qa;
      const qaKey = qaBtn.dataset.qaKey;
      const prevEdits = JSON.parse(JSON.stringify(edits));
      const prevDrafts = JSON.parse(JSON.stringify(drawerDrafts));
      const ref = lineByKey(qaKey);
      let toastMsg = '';
      if (qa === 'delete') {
        if (ref.added) {
          const pi = Number(String(qaKey).split('-')[0]);
          extraState().added[pi] = (extraState().added[pi] || []).filter((a) => a !== ref.added);
          cleanupExtra();
          delete drawerDrafts[qaKey];
          if (selectedKey === qaKey) closeDrawer();
          toastMsg = '已删除人工补充的归因';
        } else {
          const edit = edits[qaKey] = edits[qaKey] || {};
          edit.deleted = true;
          delete drawerDrafts[qaKey];
          toastMsg = '已将该条标为删除（不复制不导出）';
        }
      } else if (qa === 'restore') {
        const edit = edits[qaKey] || {};
        delete edit.deleted;
        if (!Object.keys(edit).length) delete edits[qaKey];
        toastMsg = '已恢复该条归因';
      } else if (qa === 'pending') {
        const edit = edits[qaKey] = edits[qaKey] || {};
        edit.pending = !edit.pending;
        if (!edit.pending) delete edit.pending;
        if (!Object.keys(edit).length) delete edits[qaKey];
        toastMsg = flagMessage(ref.line, qaKey);
      }
      persist();
      redraw();
      if (selectedKey && selectedKey === qaKey) openDrawer(selectedKey);
      if (toastMsg) {
        showUndoToast(toastMsg, () => {
          edits = prevEdits;
          drawerDrafts = prevDrafts;
          persist();
          redraw();
          if (selectedKey) openDrawer(selectedKey);
        });
      }
      return;
    }
    const addBtn = event.target.closest('[data-add-sec]');
    if (addBtn) {
      if (selectedKey) flushDraftForKey(selectedKey);
      const secKey = addBtn.dataset.addSec;
      const pi = Number(secKey.split('-')[0]);
      const secLine = lineByKey(secKey).line;
      pendingNewAdd = {
        pi, section: secKey,
        horizon: (/-tl$/.test(secKey) || isLongTitle(secLine)) ? 'long' : 'current',
        sign: 'up', metrics: '', claim: '', refs: [],
      };
      selectedKey = '__new_add__';
      redraw();
      openDrawer('__new_add__');
      return;
    }
    const li = event.target.closest('[data-line]');
    if (!li) return;
    const nextKey = li.dataset.line;
    if (selectedKey && selectedKey !== nextKey) flushDraftForKey(selectedKey);
    selectedKey = nextKey;
    redraw();
    openDrawer(selectedKey);
    const selLi = $('anomaly-report-result').querySelector('[data-line="' + selectedKey + '"]');
    if (selLi && document.activeElement !== selLi && event.detail === 0) selLi.focus({ preventScroll: true });
    window.requestAnimationFrame(keepSelectedRowVisible);
  });

  // 窄屏（平板、手机、左侧历史栏挤窄时）抽屉是贴底的面板：把选中的那一行滚到面板上方，表格不被挡住
  function drawerIsSheet() {
    const work = $('anomaly-work');
    const rect = work ? work.getBoundingClientRect() : null;
    return !(window.innerWidth > 1020 && rect && rect.width >= 660);
  }
  function keepSelectedRowVisible() {
    const drawer = $('anomaly-drawer');
    if (!drawer || drawer.hidden || !drawerIsSheet()) return;
    const activeEl = $('anomaly-report-result').querySelector('[data-line].is-sel');
    if (!activeEl) return;
    const lr = activeEl.getBoundingClientRect();
    const sheetTop = drawer.getBoundingClientRect().top;
    const visibleBottom = sheetTop - 8;
    if (lr.bottom > visibleBottom || lr.top < 12) {
      const room = Math.max(0, visibleBottom - 12 - lr.height);
      window.scrollBy({ top: lr.top - 12 - Math.round(room * 0.3), behavior: 'smooth' });
    }
  }

  let lastDrawerKey = '';
  let drawerSyncTimer = 0;
  function syncDrawerPosition() {
    const drawer = $('anomaly-drawer');
    const work = $('anomaly-work');
    if (!drawer || drawer.hidden || !work) return;
    if (window.innerWidth <= 640) {
      // 手机：面板高度由样式定（最多 60vh），表格底部留出同样高度，最后几行也能滚到面板上方
      work.style.gridTemplateColumns = 'minmax(0,1fr)';
      work.style.paddingBottom = Math.round(drawer.offsetHeight + 24) + 'px';
      drawer.style.left = '';
      drawer.style.bottom = '';
      drawer.style.top = '';
      drawer.style.right = '';
      drawer.style.width = '';
      drawer.style.minWidth = '';
      drawer.style.maxHeight = '';
      return;
    }
    const rect = work.getBoundingClientRect();
    if (window.innerWidth > 1020 && rect.width >= 660) {
      work.style.paddingBottom = '';
      drawer.style.left = '';
      drawer.style.bottom = '';
      drawer.style.minWidth = '';
      const colWidth = Math.min(396, Math.max(290, Math.round(rect.width * 0.37)));
      work.style.gridTemplateColumns = 'minmax(0,1fr) ' + colWidth + 'px';
      const tblEl = $('anomaly-report-result');
      const tblRect = tblEl ? tblEl.getBoundingClientRect() : null;
      const rightPx = Math.max(16, Math.round(window.innerWidth - rect.right));
      // 归因稿工具条吸顶时，面板排在它下面，不盖住「复制 / 导出 / 更多」
      const bar = document.querySelector('#anomaly-draft-panel .nps-bar');
      const barBottom = bar ? bar.getBoundingClientRect().bottom : 0;
      const topPx = Math.max(16, Math.round(rect.top), barBottom > 0 ? Math.round(barBottom) + 8 : 0);
      const maxSafeWidth = tblRect ? Math.max(280, Math.floor(rect.right - tblRect.right - 12)) : colWidth;
      drawer.style.right = rightPx + 'px';
      drawer.style.width = Math.min(colWidth, maxSafeWidth) + 'px';
      drawer.style.top = topPx + 'px';
      drawer.style.maxHeight = 'calc(100vh - ' + (topPx + 16) + 'px)';
    } else {
      work.style.gridTemplateColumns = 'minmax(0,1fr)';
      work.style.paddingBottom = '46vh';
      let leftPx = Math.max(12, Math.round(rect.left));
      let rightPx = Math.max(12, Math.round(window.innerWidth - rect.right));
      if (window.innerWidth - leftPx - rightPx < 320) {
        leftPx = 12;
        rightPx = 12;
      }
      drawer.style.left = leftPx + 'px';
      drawer.style.right = rightPx + 'px';
      drawer.style.width = 'auto';
      drawer.style.minWidth = '0';
      drawer.style.top = 'auto';
      drawer.style.bottom = '12px';
      drawer.style.maxHeight = '44vh';
    }
  }
  function scheduleDrawerSync() {
    syncDrawerPosition();
    if (window.requestAnimationFrame) window.requestAnimationFrame(syncDrawerPosition);
    clearTimeout(drawerSyncTimer);
    drawerSyncTimer = setTimeout(syncDrawerPosition, 260);
  }
  window.addEventListener('scroll', syncDrawerPosition, { passive: true });
  window.addEventListener('resize', scheduleDrawerSync, { passive: true });
  if (window.ResizeObserver) {
    const workEl = $('anomaly-work');
    const reportEl = $('anomaly-report-result');
    const ro = new ResizeObserver(() => scheduleDrawerSync());
    if (workEl) ro.observe(workEl);
    if (reportEl) ro.observe(reportEl);
  }
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && selectedKey && !$('anomaly-drawer').hidden) {
      const target = event.target;
      if (target && target.closest && target.closest('#anomaly-drawer') && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) {
        target.blur();
        return;
      }
      closeDrawer();
    }
  });

  function lineByKey(key) {
    if (key === 'summary') return { brief: null, line: null, summary: true };
    if (key === '__new_add__' && pendingNewAdd) {
      const brief = currentReport && currentReport.platform_briefs[pendingNewAdd.pi];
      return { brief, line: addedLine(pendingNewAdd), added: pendingNewAdd, isNewAdd: true };
    }
    const [piStr, liStr] = String(key).split('-');
    const pi = Number(piStr);
    const brief = currentReport && currentReport.platform_briefs[pi];
    if (!brief) return { brief: null, line: null };
    if (/^a\d+$/.test(liStr || '')) {
      const add = ((peekExtra().added || {})[pi] || []).find((a) => 'a' + a.id === liStr) || null;
      return { brief, line: add ? addedLine(add) : null, added: add };
    }
    return { brief, line: brief.rich[Number(liStr)] };
  }
  function commitPendingNewAdd(metrics, claim, sign) {
    if (!pendingNewAdd) return null;
    const ex = extraState();
    ex.seq = (ex.seq || 0) + 1;
    const created = {
      id: ex.seq, section: pendingNewAdd.section, horizon: pendingNewAdd.horizon,
      sign: sign || pendingNewAdd.sign || 'up', metrics: metrics || '', claim: claim || '', refs: pendingNewAdd.refs || [],
    };
    (ex.added[pendingNewAdd.pi] = ex.added[pendingNewAdd.pi] || []).push(created);
    const newKey = pendingNewAdd.pi + '-a' + ex.seq;
    pendingNewAdd = null;
    delete drawerDrafts.__new_add__;
    return { newKey, created };
  }
  function flushDraftForKey(key) {
    if (historyArchived || !key || !currentReport) return false;
    if (key === '__new_add__') {
      if (!pendingNewAdd) return false;
      const mEl = selectedKey === '__new_add__' ? $('dw-add-metrics') : null;
      const cEl = selectedKey === '__new_add__' ? $('dw-add-claim') : null;
      const sEl = selectedKey === '__new_add__' ? $('dw-add-sign') : null;
      const d = drawerDrafts.__new_add__ || {};
      if (!sEl && d.sign) pendingNewAdd.sign = d.sign;
      const metrics = (mEl ? mEl.value : (d.metrics != null ? d.metrics : pendingNewAdd.metrics)).trim();
      const claim = (cEl ? cEl.value : (d.claim != null ? d.claim : pendingNewAdd.claim)).trim().replace(/[。；;]+$/, '');
      if (metrics || claim) {
        const committed = commitPendingNewAdd(metrics, claim, sEl ? sEl.value : pendingNewAdd.sign);
        if (committed) {
          selectedKey = committed.newKey;
          persist();
          redraw();
          return true;
        }
      }
      pendingNewAdd = null;
      delete drawerDrafts.__new_add__;
      return false;
    }
    const d = drawerDrafts[key];
    if (!d) return false;
    let changed = false;
    if (key === 'summary' && d.text != null) {
      const ex = extraState();
      const s = ex.summary || {};
      const val = String(d.text || '').trim();
      if (!val || val === summaryOriginal()) delete s.text; else s.text = val;
      delete s.deleted;
      ex.summary = Object.keys(s).length ? s : null;
      if (ex.summary == null) delete ex.summary;
      cleanupExtra();
      clearDraft('summary', ['text']);
      changed = true;
    } else {
      const ref = lineByKey(key);
      if (ref.added && (d.metrics != null || d.claim != null || d.sign != null)) {
        const metrics = (d.metrics != null ? d.metrics : ref.added.metrics || '').trim();
        const claim = (d.claim != null ? d.claim : ref.added.claim || '').trim().replace(/[。；;]+$/, '');
        if (metrics || claim) {
          if (d.sign != null && ['up', 'down', 'flat'].includes(d.sign)) ref.added.sign = d.sign;
          else if (selectedKey === key && $('dw-add-sign')) ref.added.sign = $('dw-add-sign').value;
          ref.added.metrics = metrics;
          ref.added.claim = claim;
          clearDraft(key, ['metrics', 'claim', 'sign']);
          changed = true;
        }
      } else if (ref.line && ref.line.kind === 'headline' && d.text != null) {
        const edit = edits[key] = edits[key] || {};
        const val = String(d.text || '').trim();
        const orig = ref.line.segments.map((s) => s.text).join('');
        if (!val || val === orig) delete edit.text; else edit.text = val;
        if (!Object.keys(edit).length) delete edits[key];
        clearDraft(key, ['text']);
        changed = true;
      } else if (ref.line && ref.line.kind === 'group' && d.claim != null) {
        const val = String(d.claim || '').trim().replace(/[。；;]+$/, '');
        if (val) {
          const edit = edits[key] = edits[key] || {};
          storeClaim(edit, ref.line, val);
          if (!Object.keys(edit).length) delete edits[key];
          clearDraft(key, ['claim']);
          changed = true;
        }
      }
    }
    if (changed) { persist(); redraw(); }
    return changed;
  }
  function flushAllDrafts() {
    let changed = false;
    if (pendingNewAdd) changed = flushDraftForKey('__new_add__') || changed;
    Object.keys(drawerDrafts).forEach((k) => { changed = flushDraftForKey(k) || changed; });
    return changed;
  }
  function closeDrawer() {
    if (selectedKey) flushDraftForKey(selectedKey);
    pendingNewAdd = null;
    delete drawerDrafts.__new_add__;
    selectedKey = '';
    lastDrawerKey = '';
    $('anomaly-drawer').hidden = true;
    $('anomaly-work').classList.add('no-drawer');
    $('anomaly-work').style.gridTemplateColumns = '';
    $('anomaly-work').style.paddingBottom = '';
    redraw();
  }
  function drawerHead(title, sub) {
    return '<div class="nps-drawer-head"><div><h4>' + esc(title) + '</h4>' + (sub ? '<div style="color:#606c7d;font-size:13px">' + sub + '</div>' : '') + '</div>'
      + '<button type="button" class="nps-drawer-close" data-dw="close" title="关闭面板 (Esc)">✕ 关闭</button></div>';
  }
  // 以前的版本：抽屉只看不改
  const RO_NOTE = '<div class="nps-note info" style="margin:4px 0 8px">旧版只读。要修改，先点上方「改用这一版」。</div>';
  function readonlyDrawer(title, sub, bodyHtml) {
    $('anomaly-drawer').innerHTML = drawerHead(title, sub) + '<div class="nps-drawer-body" id="anomaly-drawer-body">' + RO_NOTE + bodyHtml + '</div>';
    syncDrawerPosition();
  }
  function openSummaryDrawer() {
    const drawer = $('anomaly-drawer');
    const s = peekExtra().summary || {};
    const saved = s.text != null ? s.text : summaryOriginal();
    if (historyArchived) {
      readonlyDrawer(summaryTitle(), '', '<div class="sec"><div class="sec-t">小结' + (s.deleted ? '（已删除）' : '') + '</div><div style="white-space:pre-wrap">' + esc(saved) + '</div></div>');
      return;
    }
    drawer.innerHTML = drawerHead(summaryTitle(), '')
      + '<div class="nps-drawer-body" id="anomaly-drawer-body">'
      + (s.deleted ? '<div class="nps-note warn" style="margin:4px 0 8px">已删除。<button type="button" class="nps-link" data-dw="restore-summary">恢复</button></div>' : '')
      + '<div class="sec" style="margin-top:4px"><div class="sec-t">修改小结</div><textarea id="dw-summary">' + esc(draftValue('summary', 'text', saved)) + '</textarea>'
      + '<div class="nps-actions3"><button class="nps-btn sm primary" data-dw="save-summary">保存</button>'
      + (s.text != null ? '<button class="nps-btn sm" data-dw="reset-summary">恢复原文</button>' : '')
      + (s.deleted ? '' : '<button class="nps-btn sm" data-dw="del-summary" style="color:#b42318">删除</button>') + '</div></div></div>';
    syncDrawerPosition();
    bindDraft('summary', 'dw-summary', 'text', saved);
  }
  function addedRefsHtml(add) {
    return (add.refs || []).map((r, i) => '<div class="nps-card" style="border-color:#c9ead6"><span class="nps-tag" style="background:#dcfce7;color:#15803d">你补充的</span> ' + esc(r.text) + ' '
      + (r.sources || []).map((s) => s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.tag) + '</a>' : '').join(' ')
      + ' <button class="nps-link" data-dw="rm-add-ref" data-i="' + i + '" style="color:#b42318">删除</button></div>').join('');
  }
  function openAddedDrawer(key, brief, add, isNew) {
    const drawer = $('anomaly-drawer');
    if (historyArchived) {
      readonlyDrawer(brief.platform + ' · ' + (add.horizon === 'long' ? '长线看' : '本季度变化'), '人工补充',
        '<div class="sec"><div class="sec-t">归因</div><div>' + addedLine(add).segments.map(segHtml).join('') + '</div></div>');
      return;
    }
    const signOpts = [['up', '[+] 上升'], ['down', '[-] 下降'], ['flat', '[=] 持平']].map(([v, t]) => '<option value="' + v + '"' + ((add.sign || 'up') === v ? ' selected' : '') + '>' + t + '</option>').join('');
    drawer.innerHTML = drawerHead(brief.platform + ' · ' + (add.horizon === 'long' ? '长线看' : '本季度变化'), '<span class="ev-badge ev-direct">人工补充</span>')
      + '<div class="nps-drawer-body" id="anomaly-drawer-body">'
      + '<div class="sec" style="margin-top:4px"><div class="sec-t">方向</div><select id="dw-add-sign">' + signOpts + '</select>'
      + '<div class="sec-t" style="margin-top:8px">指标及变化</div><input id="dw-add-metrics" placeholder="例如：配送速度快(+2.2 pt)、按时送达(+2.2 pt)" value="' + esc(draftValue(key, 'metrics', add.metrics || '')) + '">'
      + '<div class="sec-t" style="margin-top:8px">归因说明</div><textarea id="dw-add-claim">' + esc(draftValue(key, 'claim', add.claim || '')) + '</textarea>'
      + '<div id="dw-add-err" style="color:#b42318;font-size:13px;margin-top:4px" hidden>请填写指标及变化和归因说明。</div>'
      + '<div class="nps-actions3"><button class="nps-btn sm primary" data-dw="save-add">保存</button><button class="nps-btn sm" data-dw="del-add" style="color:#b42318">' + (isNew ? '取消' : '删除') + '</button></div></div>'
      + '<div class="sec"><div class="sec-t">括号里的依据（' + (add.refs || []).length + ' 条）</div>' + (addedRefsHtml(add) || '<div style="color:#606c7d">暂无依据</div>') + '</div>'
      + '<div class="sec"><div class="sec-t">补充依据</div>'
      + '<input id="dw-ref-text" placeholder="事实或用户原声" value="' + esc(draftValue(key, 'refText', '')) + '">'
      + '<input id="dw-ref-url" placeholder="原文链接（可选）" value="' + esc(draftValue(key, 'refUrl', '')) + '">'
      + '<div id="dw-ref-err" style="color:#b42318;font-size:13px;margin-top:4px" hidden></div>'
      + '<div class="nps-row"><select id="dw-ref-tag" style="height:32px;border:1px solid #d0d5dd;border-radius:6px">' + ['官方', '媒体', '链接'].map((t) => '<option' + (t === lastRefTag ? ' selected' : '') + '>' + t + '</option>').join('') + '</select><button class="nps-btn sm primary" data-dw="add-ref">添加到依据</button></div></div>'
      + '</div>';
    syncDrawerPosition();
    bindDraft(key, 'dw-add-metrics', 'metrics', add.metrics || '');
    bindDraft(key, 'dw-add-claim', 'claim', add.claim || '');
    bindDraft(key, 'dw-add-sign', 'sign', add.sign || 'up', 'change');
    bindDraft(key, 'dw-ref-text', 'refText', '');
    bindDraft(key, 'dw-ref-url', 'refUrl', '');
    const refTagEl = $('dw-ref-tag');
    if (refTagEl) refTagEl.addEventListener('change', () => { lastRefTag = refTagEl.value; });
    if (isNew && $('dw-add-metrics') && !$('dw-add-metrics').value) $('dw-add-metrics').focus();
  }
  // 小结、人工补充条目的抽屉操作；处理了返回 true
  function handleExtraDrawerAction(action, key, ref, button) {
    if (ref.summary) {
      const ex = extraState();
      const s = ex.summary || {};
      if (action === 'save-summary') {
        const value = $('dw-summary').value.trim();
        if (!value || value === summaryOriginal()) delete s.text; else s.text = value;
        delete s.deleted;
        clearDraft('summary', ['text']);
      } else if (action === 'reset-summary') { delete s.text; clearDraft('summary', ['text']); }
      else if (action === 'del-summary') s.deleted = true;
      else if (action === 'restore-summary') delete s.deleted;
      else return false;
      ex.summary = Object.keys(s).length ? s : null;
      if (ex.summary == null) delete ex.summary;
      cleanupExtra();
      persist();
      redraw();
      flashLine(key);
      openDrawer(key);
      return true;
    }
    const add = ref.added;
    if (!add) return false;
    const pi = ref.isNewAdd ? add.pi : Number(String(key).split('-')[0]);
    if (action === 'save-add') {
      const metrics = $('dw-add-metrics').value.trim();
      const claim = $('dw-add-claim').value.trim().replace(/[。；;]+$/, '');
      if (!metrics || !claim) {
        const errEl = $('dw-add-err');
        errEl.textContent = !metrics && !claim ? '请填写指标及变化和归因说明。' : (!metrics ? '还缺「指标及变化」，例如：配送速度快(+2.2 pt)。' : '还缺「归因说明」。');
        errEl.hidden = false;
        (!metrics ? $('dw-add-metrics') : $('dw-add-claim')).focus();
        return true;
      }
      if (ref.isNewAdd) {
        const res = commitPendingNewAdd(metrics, claim, $('dw-add-sign').value);
        if (res) selectedKey = res.newKey;
      } else {
        add.sign = $('dw-add-sign').value;
        add.metrics = metrics;
        add.claim = claim;
        clearDraft(key, ['metrics', 'claim', 'sign']);
      }
    } else if (action === 'del-add') {
      if (ref.isNewAdd) {
        pendingNewAdd = null;
        delete drawerDrafts.__new_add__;
        closeDrawer();
        return true;
      }
      const prevEdits = JSON.parse(JSON.stringify(edits));
      const list = extraState().added[pi] || [];
      extraState().added[pi] = list.filter((a) => a !== add);
      delete drawerDrafts[key];
      cleanupExtra();
      persist();
      closeDrawer();
      showUndoToast('已删除人工补充的归因', () => {
        edits = prevEdits;
        persist();
        redraw();
      });
      return true;
    } else if (action === 'add-ref') {
      const text = $('dw-ref-text').value.trim().replace(/[。；;]+$/, '');
      const url = $('dw-ref-url').value.trim();
      const err = $('dw-ref-err');
      if (!text) { err.textContent = '请先填写事实或原声。'; err.hidden = false; $('dw-ref-text').focus(); return true; }
      if (url && !/^https?:\/\//i.test(url)) { err.textContent = '链接需以 http:// 或 https:// 开头（你填的内容已保留，改一下即可）。'; err.hidden = false; $('dw-ref-url').focus(); return true; }
      const metrics = $('dw-add-metrics').value.trim();
      const claim = $('dw-add-claim').value.trim().replace(/[。；;]+$/, '');
      const newRef = { text, sources: url ? [{ tag: $('dw-ref-tag').value, url }] : [] };
      if (ref.isNewAdd) {
        pendingNewAdd.refs = (pendingNewAdd.refs || []).concat([newRef]);
        const res = commitPendingNewAdd(metrics, claim, $('dw-add-sign').value);
        if (res) selectedKey = res.newKey;
        clearDraft(selectedKey, ['refText', 'refUrl']);
      } else {
        add.sign = $('dw-add-sign').value;
        if (metrics) add.metrics = metrics;
        if (claim) add.claim = claim;
        add.refs = (add.refs || []).concat([newRef]);
        clearDraft(key, ['refText', 'refUrl', 'metrics', 'claim', 'sign']);
      }
    } else if (action === 'rm-add-ref') {
      const idx = Number(button && button.dataset ? button.dataset.i : NaN);
      if (!Number.isInteger(idx) || idx < 0) return true;
      if (ref.isNewAdd) (pendingNewAdd.refs || []).splice(idx, 1);
      else (add.refs || []).splice(idx, 1);
    } else {
      return false;
    }
    persist();
    redraw();
    flashLine(selectedKey);
    openDrawer(selectedKey);
    return true;
  }
  // 抽屉每次操作都会整块重绘；输入框里还没保存的文字记在 drawerDrafts，重绘、切换条目、关闭面板都不会丢。
  let lastRefTag = '媒体';
  function syncDraftFlag(key) {
    const sel = '[data-line="' + String(key).replace(/["\\]/g, '\\$&') + '"]';
    const host = key === 'summary' ? $('anomaly-summary-result') : $('anomaly-report-result');
    const li = host ? host.querySelector(sel) : null;
    if (!li) return;
    const has = !!(drawerDrafts[key] && Object.keys(drawerDrafts[key]).length);
    const flag = li.querySelector('.nps-draft-flag');
    if (has && !flag) {
      const target = key === 'summary' ? (li.firstElementChild || li) : li;
      target.insertAdjacentHTML('beforeend', '<span class="nps-draft-flag">未保存</span>');
    }
    if (!has && flag) flag.remove();
  }
  function clearDraft(key, fields) {
    const d = drawerDrafts[key];
    if (!d) return;
    fields.forEach((f) => { delete d[f]; });
    if (!Object.keys(d).length) delete drawerDrafts[key];
  }
  function bindDraft(key, id, field, savedValue, eventName) {
    const el = $(id);
    if (!el) return;
    el.addEventListener(eventName || 'input', () => {
      const d = drawerDrafts[key] = drawerDrafts[key] || {};
      if (el.value === savedValue) delete d[field]; else d[field] = el.value;
      if (!Object.keys(d).length) delete drawerDrafts[key];
      syncDraftFlag(key);
    });
  }
  function draftValue(key, field, fallback) {
    const d = drawerDrafts[key];
    return d && d[field] != null ? d[field] : fallback;
  }
  function openDrawer(key) {
    queueMicrotask(() => { if (selectedKey === key) insight?.drawer(); });
    const ref = lineByKey(key);
    const { brief, line } = ref;
    if (!ref.summary && !line) return;
    const drawer = $('anomaly-drawer');
    const prevBody = $('anomaly-drawer-body');
    const keepScrollTop = (lastDrawerKey === key && prevBody) ? prevBody.scrollTop : 0;
    lastDrawerKey = key;
    drawer.hidden = false;
    $('anomaly-work').classList.remove('no-drawer');
    if (ref.summary) { openSummaryDrawer(); return; }
    if (ref.added) { openAddedDrawer(key, brief, ref.added, !!ref.isNewAdd); return; }
    const edit = edits[key] || {};
    const ro = historyArchived;
    const deletedBanner = edit.deleted
      ? '<div class="nps-note warn" style="margin:4px 0 8px">已删除。' + (ro ? '' : '<button type="button" class="nps-link" data-dw="restore-line">恢复</button>') + '</div>'
      : '';
    const deleteBtn = edit.deleted ? '' : '<button class="nps-btn sm" data-dw="del-line" style="color:#b42318" title="可随时恢复">删除</button>';
    if (line.kind === 'headline') {
      const savedText = edit.text != null ? edit.text : line.segments.map((s) => s.text).join('');
      if (historyArchived) {
        readonlyDrawer(brief.platform + ' · 总述句', '', '<div class="sec"><div class="sec-t">总述' + (edit.deleted ? '（已删除）' : '') + '</div><div>' + esc(savedText) + '</div></div>');
        return;
      }
      const text = draftValue(key, 'text', savedText);
      drawer.innerHTML = '<div class="nps-drawer-head"><div><h4>' + esc(brief.platform) + ' · 总述句</h4></div><button type="button" class="nps-drawer-close" data-dw="close" title="关闭面板 (Esc)">✕ 关闭</button></div>'
        + '<div class="nps-drawer-body" id="anomaly-drawer-body">' + deletedBanner + '<div class="sec" style="margin-top:4px"><div class="sec-t">修改总述</div><textarea id="dw-text">' + esc(text) + '</textarea>'
        + '<div class="nps-actions3"><button class="nps-btn sm primary" data-dw="save-head">保存</button>' + (edit.text != null || text !== savedText ? '<button class="nps-btn sm" data-dw="reset-text">恢复原文</button>' : '') + deleteBtn + '</div></div></div>';
      syncDrawerPosition();
      bindDraft(key, 'dw-text', 'text', savedText);
      return;
    }
    const stKey = lineStatus(line, key);
    const st = STATUS[stKey] || ['', ''];
    const qf = quickFindState[key] || {};
    const qfRunning = !!qf.running;
    const qfSec = qfRunning && qf.startedAt ? Math.max(0, Math.round((Date.now() - qf.startedAt) / 1000)) : 0;
    const needsEvidence = (stKey === 'missing' || stKey === 'indirect' || stKey === 'contradict' || stKey === 'pending');
    const qfBtnLabel = qfRunning
      ? ('检索中 (' + qfSec + 's)…')
      : (needsEvidence ? '查找证据' : '重新查找证据');
    const qfStatusHtml = qfRunning
      ? '<div style="margin-top:6px;font-size:13px;color:#1d4ed8">正在查找「' + esc(brief.platform) + ' · ' + esc(line.dimension || '本指标') + '」（' + qfSec + ' 秒）… <button type="button" class="nps-link" data-dw="abort-quick-find" style="color:#b42318">取消</button></div>'
      : (qf.message
        ? '<div style="margin-top:6px;font-size:13px;color:' + (qf.statusType === 'err' ? '#b42318' : '#15803d') + '">' + esc(qf.message) + '</div>'
        : '');
    const needCrawlBtn = line.group_id && !ro
      ? '<div style="margin-top:8px">'
        + '<input id="dw-quick-query" placeholder="补充搜索词（可选，中文会自动翻译）" value="' + esc(qf.query || '') + '"' + (qfRunning ? ' disabled' : '') + '>'
        + '<label style="display:flex;align-items:center;gap:6px;margin:6px 0 4px;font-size:13px;color:#475467;cursor:pointer">'
        + '<input type="checkbox" id="dw-quick-wide"' + (qf.wideWindow ? ' checked' : '') + (qfRunning ? ' disabled' : '') + '>'
        + '<span>放宽到近 1 年</span></label>'
        + '<div class="nps-actions3">'
        + '<button type="button" class="nps-btn sm' + (needsEvidence ? ' primary' : '') + '" data-dw="quick-find-group"' + (qfRunning ? ' disabled' : '') + '>' + qfBtnLabel + '</button>'
        + '<button type="button" class="nps-btn sm" data-dw="extai-copy-one"' + (qfRunning ? ' disabled' : '') + ' title="复制这一组的查找指令">复制给外部 AI</button>'
        + '</div>'
        + '<div id="dw-quick-status">' + qfStatusHtml + '</div>'
        + '</div>'
      : '';
    const items = (line.items || []).map((r) => '<tr><td>' + esc(r.label) + '<div style="color:#606c7d;font-size:12px">' + esc(r.question_id) + (r.cs_feedback ? ' · CS：' + esc(r.cs_feedback) : '') + '</div></td><td style="white-space:nowrap">' + esc(r.prev) + ' → ' + esc(r.curr) + '</td><td style="white-space:nowrap;font-weight:800;color:' + (r.gap > 0 ? '#16a34a' : r.gap < 0 ? '#dc2626' : '#475467') + '">' + esc(pt(r.gap)) + '</td><td>' + (r.significant ? '<span class="nps-tag sig">显著</span>' : '') + '</td></tr>').join('');
    const refs = lineRefs(line, edit);
    const savedClaim = edit.claim != null ? edit.claim : (line.claim || '');   // 被暂停的改句也放进输入框，方便按新访问期改好再保存
    const suspendedNote = claimSuspended(line, edit)
      ? '<div class="nps-note warn" style="margin:0 0 6px">' + esc(npsText('访问期改过，你之前改的这句先不用，稿里显示待核实的句子。按新访问期改好后点保存，才会用你的句子。', 'Fieldwork dates changed: your earlier edit is paused. Save it again to use it.')) + '</div>'
      : '';
    // 改过句子才出现：勾上表示括号里的依据能撑住新句，标签回到按依据判断；句子再改就自动取消
    const refsEdited = !!(edit.extra?.length || edit.removed?.length);
    const claimEdited = refsEdited || edit.claim != null || draftValue(key, 'claim', null) != null;
    const claimOkHtml = '<label class="nps-claim-ok" id="dw-claim-ok-wrap"' + (claimEdited ? '' : ' hidden') + '><input type="checkbox" id="dw-claim-ok" data-dw="claim-ok"'
      + (edit.claim_ok && draftValue(key, 'claim', null) == null ? ' checked' : '') + '> ' + npsText('已核对依据，能支撑这句话', 'The cited evidence supports the new wording') + '</label>';
    const citedUrls = new Set();
    const citedTexts = new Set();
    refs.forEach((r) => {
      if (r && r.text) citedTexts.add(String(r.text).trim().replace(/[。；;]+$/, ''));
      ((r && r.sources) || []).forEach((s) => {
        if (s && s.url) citedUrls.add(String(s.url).trim().toLowerCase());
      });
    });
    const cards = (line.cards || []).map((c, ci) => {
      const roleCls = c.role === 'contradict' ? ' is-contradict'
        : (c.role === 'main' ? ' is-main' : (c.role === 'support' ? ' is-support' : ' is-review'));
      const tagCls = c.role === 'contradict' ? ' cs'
        : (c.role === 'main' ? ' main' : (c.role === 'support' ? ' support' : ' review'));
      const proofText = c.proof_note || c.role_reason || '';
      const excerptText = String(c.excerpt || '');
      const original = c.citation_status === 'located' ? String(c.evidence_excerpt || '') : '';
      const verifiedLocation = original && Number.isInteger(c.citation_start) && Number.isInteger(c.citation_end);
      const canCite = !c.citation_status || !!verifiedLocation;
      const sourceLink = /^https?:\/\//i.test(String(c.url || '').trim()) ? String(c.url).trim() : '';
      const metaParts = [c.source_name, c.published_at, c.geo_label && c.geo_label !== '全国/不限' ? c.geo_label : ''].filter(Boolean);
      const cardUrl = String(c.url || '').trim().toLowerCase();
      const cardFact = String(c.key_fact || c.title || '').trim().replace(/[。；;]+$/, '');
      const isCited = (cardUrl && citedUrls.has(cardUrl)) || (cardFact && citedTexts.has(cardFact));
      const citeActionHtml = isCited
        ? ' · <span style="color:#15803d">已在括号依据中</span>'
        : (canCite && cardFact && !ro ? ' · <button type="button" class="nps-link" data-dw="cite-card" data-card-idx="' + ci + '">＋引用到依据</button>' : '');
      const detailParts = [
        c.mechanism ? '<div class="mech"><b>与指标关联：</b>' + esc(c.mechanism) + '</div>' : '',
        proofText ? '<div class="proof"><b>证明效力：</b>' + esc(proofText) + '</div>' : '',
        excerptText && excerptText !== original ? '<div class="proof"><b>' + npsText('报道概要', 'Summary') + '</b> ' + esc(excerptText.slice(0, 320)) + (excerptText.length > 320 ? '…' : '') + '</div>' : '',
        verifiedLocation ? '<div class="quote"><b>' + npsText('原文摘录', 'Source text') + '</b> · ' +
          npsText('采集文本第 ' + (c.citation_start + 1) + '–' + c.citation_end + ' 字', 'Characters ' + (c.citation_start + 1) + '–' + c.citation_end) +
          '<br>' + esc(original) + '</div>' : '',
        !canCite ? '<div class="proof">' + (c.citation_status === 'snippet'
          ? npsText('仅有摘要，暂作线索。', 'Summary only. Treat this as a lead.')
          : npsText('未能定位原文，请先核对。', 'Could not locate the source text. Check the article.')) + '</div>' : '',
      ].filter(Boolean).join('');
      const cardMoreHtml = detailParts ? '<details class="nps-card-more"><summary>详情</summary>' + detailParts + '</details>' : '';
      return '<div class="nps-card' + roleCls + '"><div><span class="nps-tag' + tagCls + '">' + esc(c.role_label || c.role) + '</span> <b>' + esc(c.key_fact || c.title) + '</b></div>'
        + cardMoreHtml
        + '<div class="meta">' + esc(metaParts.join(' · ')) + (sourceLink ? ' · <a href="' + esc(sourceLink) + '" target="_blank" rel="noopener noreferrer">' + esc(c.source_tag || '原文') + '</a>' : '') + citeActionHtml + '</div></div>';
    }).join('');
    const audit = (line.crosscheck || []).map(g => '<p><b>' + esc(g.label) + ' · ' + esc(g.result) +
      '</b></p>' + g.votes.map(v => '<blockquote class="case-quote"><b>' +
        esc(v.status === 'aligned' ? npsText('同向','Aligned') : npsText('反向','Opposite')) + '</b> · ' +
        (/^https?:\/\//i.test(v.url) ? '<a href="' + esc(v.url) + '" target="_blank" rel="noopener noreferrer">' + esc(v.source) + '</a>' : esc(v.source)) +
        ' ' + esc(v.date || '') + '<br>' + esc(v.excerpt) + '</blockquote>').join('') +
        (g.exclusions?.length ? '<div class="case-source">' + esc(g.exclusions.join(' · ')) + '</div>' : '')).join('');
    const auditPanel = audit ? '<details class="sec"><summary>' + esc(npsText('原文与指标方向核查','Original text vs. metric movement')) + ' · ' +
      esc([...new Set(line.crosscheck.map(g=>g.result))].join(' / ')) + '</summary>' +
      esc(npsText('按生成时的原文去重，仅核对变化方向。','Deduplicated at generation. Direction only.')) + audit + '</details>' : '';
    const legendHtml = currentRun?.writing_count || (matchedRun && matchedRun===currentRun?.run_id) ? '<details class="sec"><summary>' +
      esc(npsText('往期写法（仅供参考）', 'Past wording for reference')) + '</summary><div id="research-line-history"></div></details>' : '';
    if (legendHtml) {
      const form = new FormData();
      form.set('run_id', currentRun.run_id);
      const ids = new Set((line.items || []).map(item => item.question_id));
      for (const o of currentRun.focus_options || []) {
        if (o.brand === brief.platform && o.horizon === line.horizon && ids.has(o.question)) form.append('selected', o.id);
      }
      queueMicrotask(() => {
        const panel = $('research-line-history');
        if (!panel) return;
        panel.parentElement.addEventListener('toggle',async () => {
        if (!panel.parentElement.open) return;
        const activeProject = projectId();
        form.set('project_id', activeProject);
        panel.textContent=npsText('正在检索…','Searching…');
        try {
          const reply = await api('/api/anomaly/research-plan', {method:'POST', body:form});
          if (projectId() !== activeProject || !panel.isConnected) return;
          panel.innerHTML = historyHtml(reply.examples)
            || esc(npsText('没有匹配的往期案例', 'No matching examples'));
        } catch (error) { panel.textContent = error.message; }
        });
      });
    }
    const extLeadItems = matchingExternalLeads(brief.platform, line);
    const extLeadHtml = extLeadItems.map((ld, liIdx) => {
      const ldUrl = String(ld.url || '').trim().toLowerCase();
      const ldFact = String(ld.title || ld.excerpt || '').trim().replace(/[。；;]+$/, '');
      const ldTextPrefixed = '外部/承运商线索（待核实波及范围）：' + ldFact;
      const ldCited = (ldUrl && citedUrls.has(ldUrl)) || (ldFact && (citedTexts.has(ldFact) || citedTexts.has(ldTextPrefixed)));
      const ldCiteBtn = ldCited
        ? ' · <span style="color:#15803d">已在括号依据中</span>'
        : (ldFact && !ro ? ' · <button type="button" class="nps-link" data-dw="cite-lead" data-lead-idx="' + liIdx + '">＋引用到依据</button>' : '');
      const ldMeta = [ld.source, ld.published, ld.timing].filter(Boolean).join(' · ');
      const safeLdUrl = /^https?:\/\//i.test(ld.url || '') ? ' · <a href="' + esc(ld.url) + '" target="_blank" rel="noopener">原文</a>' : '';
      return '<div class="nps-card is-review"><div><span class="nps-tag review">' + esc((ld.topic || '外部线索') + ' · ' + (ld.status || '待核实')) + '</span> <b>' + esc(ld.title || ld.excerpt) + '</b></div>'
        + (ld.excerpt && ld.title && ld.excerpt !== ld.title ? '<div class="quote">“' + esc(String(ld.excerpt).slice(0, 260)) + (String(ld.excerpt).length > 260 ? '…' : '') + '”</div>' : '')
        + '<div class="meta">' + esc(ldMeta) + safeLdUrl + ldCiteBtn + '</div></div>';
    }).join('');
    const removed = new Set(edit.removed || []);
    const refList = (line.refs || []).map((r, i) => '<div class="nps-card' + (removed.has(i) || outOfPeriod(r) ? ' is-removed' : '') + '"><span style="color:#475467">' + esc(r.text) + '</span> ' + (r.sources || []).map((s) => s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.tag) + '</a>' : '').join(' ')
      + (outOfPeriod(r) ? ' <span style="color:#606c7d;font-size:13px">' + esc(outOfPeriod(r)) + '</span>'
        : removed.has(i)
        ? ' <span style="color:#606c7d;font-size:13px">已排除</span>' + (ro ? '' : ' <button class="nps-link" data-dw="restore-base" data-i="' + i + '">恢复</button>')
        : (ro ? '' : ' <button class="nps-link" data-dw="rm-base" data-i="' + i + '" style="color:#b42318">排除</button>')) + '</div>').join('')
      + (edit.extra || []).map((r, i) => '<div class="nps-card" style="border-color:#c9ead6"><span class="nps-tag" style="background:#dcfce7;color:#15803d">你补充的</span> ' + esc(r.text) + ' ' + (r.sources || []).map((s) => s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.tag) + '</a>' : '').join(' ') + (ro ? '' : ' <button class="nps-link" data-dw="rm-extra" data-i="' + i + '" style="color:#b42318">删除</button>') + '</div>').join('');
    const quickFindProminent = needsEvidence || qfRunning || !!qf.message;
    const quickFindHtml = needCrawlBtn
      ? (quickFindProminent
        ? '<div class="sec"><div class="sec-t">依据诊断与补搜</div>' + (line.missing_hint ? '<div class="nps-hint">' + esc(line.missing_hint) + '</div>' : '') + needCrawlBtn + '</div>'
        : (line.missing_hint ? '<div class="sec"><div class="sec-t">依据诊断</div><div class="nps-hint">' + esc(line.missing_hint) + '</div></div>' : ''))
      : (line.missing_hint ? '<div class="sec"><div class="sec-t">依据诊断</div><div class="nps-hint">' + esc(line.missing_hint) + '</div></div>' : '');
    const quickFindFoldHtml = (needCrawlBtn && !quickFindProminent)
      ? '<details class="nps-drawer-fold"><summary>重新查找新闻</summary>' + needCrawlBtn + '</details>'
      : '';
    const addRefOpen = !refs.length || !!draftValue(key, 'refText', '') || !!draftValue(key, 'refUrl', '');
    const addRefHtml = ro ? ''
      : '<details class="nps-drawer-fold"' + (addRefOpen ? ' open' : '') + '><summary>＋ 补充依据</summary>'
        + '<div style="margin-top:8px"><input id="dw-ref-text" placeholder="事实或用户原声" value="' + esc(draftValue(key, 'refText', '')) + '">'
        + '<input id="dw-ref-url" placeholder="原文链接（可选）" value="' + esc(draftValue(key, 'refUrl', '')) + '">'
        + '<div id="dw-ref-err" style="color:#b42318;font-size:13px;margin-top:4px" hidden></div>'
        + '<div class="nps-row"><select id="dw-ref-tag" style="height:32px;border:1px solid #d0d5dd;border-radius:6px">' + ['官方', '媒体', '链接'].map((t) => '<option' + (t === lastRefTag ? ' selected' : '') + '>' + t + '</option>').join('') + '</select><button class="nps-btn sm primary" data-dw="add-ref">添加到依据</button></div></div></details>';
    drawer.innerHTML = '<div class="nps-drawer-head"><div><h4>' + esc(brief.platform) + ' · ' + esc(line.horizon_title || '本季度变化') + '</h4>'
      + '<div style="color:#606c7d;font-size:13px">' + esc(line.period || '') + ' · ' + esc(line.dimension || '') + ' <span class="ev-badge ' + st[1] + '">' + st[0] + '</span></div></div>'
      + '<button type="button" class="nps-drawer-close" data-dw="close" title="关闭面板 (Esc)">✕ 关闭</button></div>'
      + '<div class="nps-drawer-body" id="anomaly-drawer-body">' + deletedBanner
      + (stKey === 'pending' && !edit.pending && !ro
        ? '<div class="nps-note warn" id="dw-review-reason" tabindex="-1" hidden><strong>' + npsText('核实原因', 'Review reason')
          + '</strong><div>' + esc(reviewReason(line, edit)) + '</div></div>' : '')
      + (line.focus_note ? '<div style="margin:2px 0 6px"><span class="nps-focus-badge" style="margin-left:0">' + esc(line.focus_note) + '</span></div>' : '')
      + '<div class="sec" style="margin-top:4px"><div class="sec-t">问卷数据</div><table>' + items + '</table></div>'
      + quickFindHtml
      + (ro ? RO_NOTE + '<div class="sec"><div class="sec-t">归因句</div><div>' + esc(withPendingMark(savedClaim, edit.pending)) + '</div></div>'
        : '<div class="sec"><div class="sec-t">修改归因句</div>' + suspendedNote
      + (line.period_review && line.claim_before_period_review ? '<div class="nps-orig-claim">' + esc(npsText('原句：', 'Original: ') + line.claim_before_period_review) + '</div>' : '')
      + '<textarea id="dw-claim">' + esc(draftValue(key, 'claim', savedClaim)) + '</textarea>'
      + '<div id="dw-claim-err" style="color:#b42318;font-size:13px;margin-top:4px" hidden>归因句不能为空。</div>'
      + claimOkHtml
      + '<div class="nps-actions3"><button class="nps-btn sm primary" data-dw="save-claim">保存</button>' + reviewButton(key, stKey, true)
      + (edit.claim != null || draftValue(key, 'claim', null) != null ? '<button class="nps-btn sm" data-dw="reset-claim">恢复原句</button>' : '') + deleteBtn + '</div>'
      + (Object.keys(edit).length ? '<div style="margin-top:6px"><button type="button" class="nps-link" data-dw="reset" style="color:#b42318;font-size:13px">撤销全部修改</button></div>' : '') + '</div>')
      + '<div class="sec"><div class="sec-t">括号里的依据（' + refs.length + ' 条）</div>' + (refList || '<div style="color:#606c7d">暂无依据</div>') + addRefHtml + '</div>'
      + auditPanel + legendHtml
      + (cards ? '<div class="sec"><div class="sec-t">新闻原文（' + (line.cards || []).length + ' 条）</div>' + cards + '</div>' : '')
      + (extLeadHtml ? '<div class="sec"><div class="sec-t">同期外部 / 承运商线索（' + extLeadItems.length + ' 条）</div>' + extLeadHtml + '</div>' : '')
      + quickFindFoldHtml
      + ((line.hypotheses || []).length ? '<details class="nps-drawer-fold"><summary>检索假设（' + line.hypotheses.length + ' 条）</summary><ul class="nps-hypo" style="padding-left:18px;margin:6px 0 0">' + line.hypotheses.map((h) => '<li>' + esc(h) + '</li>').join('') + '</ul>'
        + (line.chain_requirement ? '<div style="color:#606c7d;font-size:13px;margin-top:4px">' + esc(line.chain_requirement) + '</div>' : '') + '</details>' : '')
      + '</div>';
    syncDrawerPosition();
    const newBody = $('anomaly-drawer-body');
    if (newBody) newBody.scrollTop = keepScrollTop;
    bindDraft(key, 'dw-claim', 'claim', savedClaim);
    bindDraft(key, 'dw-ref-text', 'refText', '');
    bindDraft(key, 'dw-ref-url', 'refUrl', '');
    const claimEl = $('dw-claim');
    const claimOkWrap = $('dw-claim-ok-wrap');
    if (claimEl && claimOkWrap) {
      const trimClaim = (v) => String(v || '').trim().replace(/[。；;]+$/, '');
      claimEl.addEventListener('input', () => {
        const v = trimClaim(claimEl.value);
        claimOkWrap.hidden = !refsEdited && v === trimClaim(line.claim);
        $('dw-claim-ok').checked = !!edit.claim_ok && v === trimClaim(savedClaim);
      });
    }
    const refTagEl = $('dw-ref-tag');
    if (refTagEl) refTagEl.addEventListener('change', () => { lastRefTag = refTagEl.value; });
    const quickQueryEl = $('dw-quick-query');
    if (quickQueryEl) {
      quickQueryEl.addEventListener('input', () => {
        quickFindState[key] = Object.assign(quickFindState[key] || {}, { query: quickQueryEl.value });
      });
    }
    const quickWideEl = $('dw-quick-wide');
    if (quickWideEl) {
      quickWideEl.addEventListener('change', () => {
        quickFindState[key] = Object.assign(quickFindState[key] || {}, { wideWindow: quickWideEl.checked });
      });
    }
  }
  function refreshQuickFindStatusUi(key) {
    if (selectedKey !== key) return;
    const { brief, line } = lineByKey(key) || {};
    const qf = quickFindState[key] || {};
    const statusEl = $('dw-quick-status');
    const btn = $('anomaly-drawer') ? $('anomaly-drawer').querySelector('[data-dw="quick-find-group"]') : null;
    if (!statusEl || !line || !brief) return;
    if (qf.running) {
      const sec = qf.startedAt ? Math.max(0, Math.round((Date.now() - qf.startedAt) / 1000)) : 0;
      const phase = qf.external
        ? (sec < 20 ? '核对你贴进来的 ' + qf.external + ' 条新闻与指标是否相关…' : '核对方向并更新归因稿…')
        : (sec < 10
          ? '1/3 搜索平台与行业/承运商动态…'
          : (sec < 26 ? '2/3 AI 联想扩展并核对中文摘要与方向…' : '3/3 校验论证效力并更新归因稿…'));
      if (btn) { btn.disabled = true; btn.textContent = '检索中 (' + sec + 's)…'; }
      statusEl.innerHTML = '<div style="margin-top:6px;font-size:13px;color:#1d4ed8">正在只针对「' + esc(brief.platform) + ' · ' + esc(line.dimension || '本指标') + '」快搜（' + phase + ' 已用 ' + sec + ' 秒） <button type="button" class="nps-link" data-dw="abort-quick-find" style="color:#b42318">取消</button></div>';
    }
  }

  async function runQuickFindGroup(key, customQuery, wideWindow, externalRows) {
    const { brief, line } = lineByKey(key);
    if (!line || !line.group_id || !currentRun) return;
    const [pi, li] = key.split('-').map(Number);
    const prev = quickFindState[key];
    if (prev && prev.running && prev.abort) return;
    const abort = new AbortController();
    const requestId = 'qf_' + Date.now() + '_' + Math.random().toString(36).slice(2, 8);
    const startedAt = Date.now();
    const timerId = setInterval(() => refreshQuickFindStatusUi(key), 1000);
    quickFindState[key] = {
      running: true, abort, requestId, startedAt, timer: timerId, statusType: 'info', message: '',
      query: customQuery || '', wideWindow: Boolean(wideWindow),
      external: externalRows && externalRows.length ? externalRows.length : 0,
    };
    const wideEl = $('dw-quick-wide');
    if (wideEl) wideEl.disabled = true;
    refreshQuickFindStatusUi(key);
    try {
      const dates = activeFieldDates(currentRun);
      const payload = await api('/api/anomaly/quick-find-group', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: abort.signal,
        body: JSON.stringify({
          run_id: currentRun.run_id,
          group_id: line.group_id,
          request_id: requestId,
          custom_query: customQuery || '',
          audit_survey: true,
          auto_synthesis: true,
          wide_window: Boolean(wideWindow),
          field_start: dates.start || '',
          field_end: dates.end || '',
          respondent_quotes: normalizedQuotesTsv(),
          external_rows: externalRows && externalRows.length ? externalRows : undefined,
        }),
      });
      clearInterval(timerId);
      const rich = currentReport && currentReport.platform_briefs && currentReport.platform_briefs[pi] && currentReport.platform_briefs[pi].rich;
      if (payload.group_line && rich) {
        // “排除”记的是依据序号；整行换成新结果后序号会错位，按依据内容重新对齐到新行。
        const oldLine = rich[li] || {};
        const keptEdit = edits[key];
        if (keptEdit && keptEdit.removed && keptEdit.removed.length) {
          const refId = (r) => (String((r && r.text) || '').trim().replace(/[。；;]+$/, '') + '|' + String(((r && r.sources) || [])[0] && r.sources[0].url || '').trim()).toLowerCase();
          const removedIds = new Set(keptEdit.removed.map((i) => (oldLine.refs || [])[i]).filter(Boolean).map(refId));
          keptEdit.removed = (payload.group_line.refs || []).map((r, i) => (removedIds.has(refId(r)) ? i : -1)).filter((i) => i >= 0);
          if (!keptEdit.removed.length) delete keptEdit.removed;
          if (!Object.keys(keptEdit).length) delete edits[key];
        }
        rich[li] = payload.group_line;
        if (payload.headline_line) {
          for (let hi = li - 1; hi >= 0; hi--) {
            if (rich[hi] && rich[hi].kind === 'headline') {
              if (!edits[pi + '-' + hi]) rich[hi] = payload.headline_line;
              break;
            }
          }
        }
        normalizeReport(currentReport);
        currentReport.platform_briefs[pi].attribution = rich.map(lineText).join('\n');
      }
      if (payload.word_download_url && currentReport) currentReport.word_download_url = payload.word_download_url;
      if (payload.excel_download_url && currentReport) currentReport.excel_download_url = payload.excel_download_url;
      if (Number(payload.fresh_count || 0) > 0 && $('anomaly-task-select') && $('anomaly-task-select').value === '__survey_only__') {
        $('anomaly-task-select').value = '__auto__';
      }
      let conflictNote = '';
      const prevEdit = edits[key];
      if (prevEdit && prevEdit.pending && payload.group_line && payload.group_line.evidence_status && payload.group_line.evidence_status !== 'missing') {
        delete prevEdit.pending;
        if (!Object.keys(prevEdit).length) delete edits[key];
        conflictNote += ' 已找到依据，自动取消「待核实」标记。';
      }
      if (prevEdit && prevEdit.claim != null) {
        delete prevEdit.claim_ok;   // 依据换了：改过的句子要重新确认依据能不能撑住
        conflictNote += '（保留了你改的归因句）';
      }
      quickFindState[key] = {
        running: false, abort: null, requestId: '', startedAt: 0, timer: null, statusType: 'ok',
        message: (payload.message || '已完成单条检索。') + conflictNote,
        query: customQuery || '', wideWindow: Boolean(wideWindow),
      };
      persist();
      redraw();
      flashLine(key);
      if (selectedKey === key) openDrawer(key);
    } catch (error) {
      clearInterval(timerId);
      const errMsg = error.name === 'AbortError' ? '已取消本次单条检索（已通知后台停止）。' : (error.message || '检索失败，请稍后重试。');
      quickFindState[key] = {
        running: false, abort: null, requestId: '', startedAt: 0, timer: null, statusType: 'err',
        message: errMsg, query: customQuery || '', wideWindow: Boolean(wideWindow),
      };
      if (selectedKey === key) openDrawer(key);
    }
  }

  function commitDrawerClaimIfDirty(key, line, edit) {
    if (!(line && line.kind === 'group')) return;
    const el = $('dw-claim');
    if (!el) return;
    const val = el.value.trim().replace(/[。；;]+$/, '');
    if (!val) return;
    storeClaim(edit, line, val);
    clearDraft(key, ['claim']);
  }
  $('anomaly-drawer').addEventListener('click', (event) => {
    const button = event.target.closest('[data-dw]');
    if (!button || !selectedKey) return;
    const action = button.dataset.dw;
    if (action === 'review-reason') { showReviewReason(); return; }
    const key = selectedKey;
    // 只在真的有修改时才写进 edits，避免空对象让系统误判“有手动修改”。
    const edit = edits[key] || {};
    if (action === 'close') {
      closeDrawer();
      return;
    }
    if (historyArchived) return; // 以前的版本只读
    const extraRef = lineByKey(key);
    if ((extraRef.summary || extraRef.added) && handleExtraDrawerAction(action, key, extraRef, button)) return;
    let toastMsg = '';
    let undoSnap = null;
    const snapshotUndo = () => ({
      edits: JSON.parse(JSON.stringify(edits)),
      drafts: JSON.parse(JSON.stringify(drawerDrafts)),
    });
    if (action === 'del-line') {
      undoSnap = snapshotUndo();
      edit.deleted = true;
      delete drawerDrafts[key];
      toastMsg = '已将该条标为删除（不复制不导出）';
    }
    if (action === 'restore-line') delete edit.deleted;
    if (action === 'quick-find-group') {
      const queryInput = $('dw-quick-query');
      const wideInput = $('dw-quick-wide');
      runQuickFindGroup(key, queryInput ? queryInput.value.trim() : '', Boolean(wideInput && wideInput.checked));
      return;
    }
    if (action === 'extai-copy-one') {
      const { line: oneLine } = lineByKey(key);
      if (oneLine && oneLine.group_id) extaiCopyOne(oneLine.group_id);
      return;
    }
    if (action === 'abort-quick-find') {
      const qf = quickFindState[key];
      if (qf && qf.requestId && currentRun) {
        fetch('/api/anomaly/quick-find-cancel', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          keepalive: true,
          body: JSON.stringify({ run_id: currentRun.run_id, request_id: qf.requestId }),
        }).catch(() => {});
      }
      if (qf && qf.abort) qf.abort.abort();
      return;
    }
    if (action === 'save-head') {
      const value = $('dw-text').value.trim();
      const { line } = lineByKey(key);
      const original = line ? line.segments.map((s) => s.text).join('') : '';
      if (!value || value === original) delete edit.text; else edit.text = value;
      clearDraft(key, ['text']);
    }
    if (action === 'reset-text') { delete edit.text; clearDraft(key, ['text']); }
    if (action === 'save-claim' || action === 'claim-ok') {
      const value = $('dw-claim').value.trim().replace(/[。；;]+$/, '');
      if (!value) { $('dw-claim-err').hidden = false; $('dw-claim').focus(); return; }
      const okBox = $('dw-claim-ok');
      storeClaim(edit, extraRef.line, value, okBox && !okBox.closest('[hidden]') ? okBox.checked : undefined);
      clearDraft(key, ['claim']);
    }
    if (action === 'reset-claim') { delete edit.claim; delete edit.period_ok; delete edit.claim_ok; clearDraft(key, ['claim']); }
    if (action === 'pending') {
      undoSnap = snapshotUndo();
      if (!edit.pending) commitDrawerClaimIfDirty(key, extraRef.line, edit);
      edit.pending = !edit.pending;
    }
    if (action === 'reset') {
      if (!armButton(button, '再点一次确认撤销全部修改')) return;
      undoSnap = snapshotUndo();
      Object.keys(edit).forEach((k) => { delete edit[k]; });
      delete drawerDrafts[key];
      toastMsg = '已撤销该条的全部修改';
    }
    if (action === 'rm-base') edit.removed = [...new Set([...(edit.removed || []), Number(button.dataset.i)])];
    if (action === 'restore-base') edit.removed = (edit.removed || []).filter((i) => i !== Number(button.dataset.i));
    if (action === 'rm-extra') (edit.extra || []).splice(Number(button.dataset.i), 1);
    if (action === 'cite-card') {
      const { line } = lineByKey(key);
      const idx = Number(button.dataset.cardIdx);
      const card = line && line.cards && line.cards[idx];
      if (!card || (card.citation_status && (card.citation_status !== 'located' || !card.evidence_excerpt))) return;
      commitDrawerClaimIfDirty(key, line, edit);
      appendExtraRefIfNew(line, edit, card.key_fact || card.title, card.url, card.source_tag || '媒体', card.role === 'contradict');
    }
    if (action === 'cite-lead') {
      const { brief, line } = lineByKey(key);
      if (!brief || !line) return;
      const lead = matchingExternalLeads(brief.platform, line)[Number(button.dataset.leadIdx)];
      if (!lead) return;
      commitDrawerClaimIfDirty(key, line, edit);
      const leadFact = String(lead.title || lead.excerpt || '').trim().replace(/[。；;]+$/, '');
      if (leadFact) {
        appendExtraRefIfNew(line, edit, '外部/承运商线索（待核实波及范围）：' + leadFact, lead.url, '媒体', false);
      }
    }
    if (action === 'add-ref') {
      const text = $('dw-ref-text').value.trim().replace(/[。；;]+$/, '');
      const url = $('dw-ref-url').value.trim();
      const err = $('dw-ref-err');
      if (!text) { err.textContent = '请先填写事实或原声。'; err.hidden = false; $('dw-ref-text').focus(); return; }
      if (url && !/^https?:\/\//i.test(url)) { err.textContent = '链接需以 http:// 或 https:// 开头（你填的内容已保留，改一下即可）。'; err.hidden = false; $('dw-ref-url').focus(); return; }
      const { line } = lineByKey(key);
      commitDrawerClaimIfDirty(key, line, edit);
      const beforeLen = (edit.extra || []).length;
      appendExtraRefIfNew(line, edit, text, url, $('dw-ref-tag').value, false);
      if ((edit.extra || []).length === beforeLen) {
        err.textContent = '这条事实或链接已在依据中，无需重复添加。';
        err.hidden = false;
        return;
      }
      clearDraft(key, ['refText', 'refUrl']);
    }
    if (edit.removed && !edit.removed.length) delete edit.removed;
    if (edit.extra && !edit.extra.length) delete edit.extra;
    if (!edit.pending) delete edit.pending;
    if (Object.keys(edit).length) edits[key] = edit; else delete edits[key];
    if (action === 'pending') toastMsg = flagMessage(extraRef.line, key);
    persist();
    redraw();
    flashLine(key);
    openDrawer(key);
    if (toastMsg && undoSnap) {
      showUndoToast(toastMsg, () => {
        edits = undoSnap.edits;
        drawerDrafts = undoSnap.drafts;
        persist();
        redraw();
        if (selectedKey) openDrawer(selectedKey);
      });
    }
  });
  $('anomaly-drawer').addEventListener('keydown', (event) => {
    if (!((event.ctrlKey || event.metaKey) && event.key === 'Enter')) return;
    if (!selectedKey || historyArchived) return;
    const saveBtn = $('anomaly-drawer').querySelector('[data-dw="save-claim"], [data-dw="save-head"], [data-dw="save-summary"], [data-dw="save-add"]');
    if (saveBtn) {
      event.preventDefault();
      saveBtn.click();
    }
  });

  // ---------- 外部 AI 查新闻：复制查找指令给其他 AI，回复贴回来逐条核对，再按组走单指标补搜那套核对 ----------
  const extai = { runId: '', selected: null, results: [], labels: {}, scope: [], busy: false, prompt: '' };
  const EXTAI_NEEDS = new Set(['missing', 'indirect', 'contradict', 'pending']);
  function extaiDraftKey() { return currentRun ? 'nps-extai-text:' + currentRun.run_id : ''; }
  function extaiGroups() {
    const out = [];
    ((currentReport && currentReport.platform_briefs) || []).forEach((brief, pi) => {
      (brief.rich || []).forEach((line, li) => {
        if (!line || line.kind !== 'group' || !line.group_id) return;
        const key = pi + '-' + li;
        if ((edits[key] || {}).deleted) return;
        const st = lineStatus(line, key);
        const gap = (line.items || []).reduce((s, r) => s + (Number(r.gap) || 0), 0);
        out.push({ key, id: line.group_id, platform: brief.platform, dimension: line.dimension || '', gap, status: st, needs: EXTAI_NEEDS.has(st) });
      });
    });
    return out;
  }
  function extaiLabel(g) { return g.platform + ' · ' + (g.dimension || g.id); }
  function syncExtaiPanel() {
    const panel = $('anomaly-extai');
    if (!panel) return;
    panel.hidden = !currentReport || !!historyArchived;
    if (!currentRun) return;
    if (extai.runId !== currentRun.run_id) {
      // 换了报告：选择、核对结果都重来，粘贴框恢复这份报告上次没处理完的内容
      extai.runId = currentRun.run_id;
      extai.selected = null;
      extai.results = [];
      extai.prompt = '';
      $('extai-text').value = load(extaiDraftKey());
      $('extai-result').hidden = true;
      $('extai-copy-note').innerHTML = '';
      $('extai-check-note').innerHTML = '';
      $('extai-import-note').innerHTML = '';
      $('extai-preview').hidden = true;
      $('extai-preview-toggle').hidden = true;
    }
    if (panel.open) renderExtaiGroups();
  }
  function renderExtaiGroups() {
    const groups = extaiGroups();
    if (!extai.selected) extai.selected = new Set(groups.filter((g) => g.needs).map((g) => g.id));
    $('extai-groups').innerHTML = groups.length ? groups.map((g) => {
      const on = extai.selected.has(g.id);
      const st = STATUS[g.status];
      const arrow = g.gap > 0 ? '<span class="up">↑</span>' : (g.gap < 0 ? '<span class="down">↓</span>' : '');
      return '<label class="extai-g' + (on ? ' is-on' : '') + '"><input type="checkbox" data-extai-g="' + esc(g.id) + '"' + (on ? ' checked' : '') + '>'
        + '<span>' + esc(extaiLabel(g)) + '</span>' + arrow
        + (st ? '<span class="ev-badge ' + st[1] + '">' + npsText(st[0], st[2]) + '</span>' : '') + '</label>';
    }).join('') : '<span style="color:#667085;font-size:13px">这份归因稿里没有可以补查的指标组。</span>';
    const n = groups.filter((g) => extai.selected.has(g.id)).length;
    $('extai-copy').textContent = n ? '复制查找指令（' + n + ' 组）' : '复制查找指令';
    $('extai-copy').disabled = !n;
  }
  async function copyPlainText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) { await navigator.clipboard.writeText(text); return true; }
    } catch (error) { /* fallback below */ }
    try {
      const box = document.createElement('textarea');
      box.value = text;
      box.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
      document.body.appendChild(box);
      box.select();
      const ok = document.execCommand('copy');
      box.remove();
      return ok;
    } catch (error) { return false; }
  }
  async function extaiCopy(ids) {
    if (!currentRun || !ids.length) return false;
    const dates = activeFieldDates(currentRun);
    const button = $('extai-copy');
    button.disabled = true;
    try {
      const payload = await api('/api/anomaly/external-prompt', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: currentRun.run_id, group_ids: ids, show_numbers: $('extai-show-numbers').checked, field_start: dates.start || '', field_end: dates.end || '' }),
      });
      extai.prompt = payload.prompt;
      extai.scope = ids.slice();
      $('extai-preview').textContent = payload.prompt;
      $('extai-preview-toggle').hidden = false;
      const copied = await copyPlainText(payload.prompt);
      $('extai-copy-note').innerHTML = copied
        ? note('ok', '已复制 ' + payload.group_count + ' 组指令（' + Number(payload.chars).toLocaleString() + ' 字），贴给能联网的 AI。')
        : note('warn', '无法自动复制，请点「预览指令」手动复制。');
      if (!copied) $('extai-preview').hidden = false;
      return copied;
    } catch (error) {
      $('extai-copy-note').innerHTML = note('bad', esc(error.message || '生成指令失败'));
      return false;
    } finally {
      renderExtaiGroups();
    }
  }
  async function extaiCopyOne(groupId) {
    const panel = $('anomaly-extai');
    extai.selected = new Set([groupId]);
    panel.open = true;
    renderExtaiGroups();
    const ok = await extaiCopy([groupId]);
    showUndoToast(ok ? '已复制，AI 回复后贴到「更多 → 外部 AI 查新闻」。' : '复制失败，请在「更多 → 外部 AI 查新闻」手动复制。');
  }
  const EXTAI_DIR = { same: '能解释这个变化', opposite: '方向相反', unclear: '方向说不清' };
  function renderExtaiResults() {
    const groups = extaiGroups();
    const options = groups.map((g) => '<option value="' + esc(g.id) + '">' + esc(extaiLabel(g)) + '</option>').join('');
    $('extai-list').innerHTML = extai.results.map((r, i) => {
      const reject = r.verdict === 'reject' || !r.row;
      const done = !!r.imported;
      const notes = (r.notes || []).map((n) => '<span class="extai-chip ' + esc(n.level) + '">' + esc(n.text) + '</span>').join('');
      const meta = [r.source, r.date, EXTAI_DIR[r.direction] || ''].filter(Boolean).map(esc).join(' · ');
      const select = '<select data-extai-grp="' + i + '"' + (reject || done ? ' disabled' : '') + '><option value="">选指标组…</option>' + options + '</select>';
      return '<div class="extai-item v-' + esc(r.verdict) + (done ? ' is-done' : '') + '">'
        + '<input type="checkbox" data-extai-i="' + i + '"' + (r.selected && !reject && !done ? ' checked' : '') + (reject || done ? ' disabled' : '') + ' aria-label="收下这条">'
        + '<div><div class="extai-title">' + (r.url ? '<a href="' + esc(r.url) + '" target="_blank" rel="noopener noreferrer">' + esc(r.title || r.url) + '</a>' : esc(r.title || '（没有标题）')) + (done ? ' <span class="extai-chip ok">已收下</span>' : '') + '</div>'
        + (meta ? '<div class="extai-meta">' + meta + '</div>' : '')
        + (r.summary ? '<div class="extai-sum">' + esc(r.summary) + '</div>' : '')
        + (r.relation ? '<div class="extai-sum">关系：' + esc(r.relation) + '</div>' : '')
        + '<div class="extai-notes">' + notes + '</div></div>'
        + select + '</div>';
    }).join('');
    extai.results.forEach((r, i) => {
      const sel = $('extai-list').querySelector('[data-extai-grp="' + i + '"]');
      if (sel) sel.value = r.group_id || '';
    });
    updateExtaiCount();
  }
  function extaiPicked() { return extai.results.filter((r) => r.selected && r.row && !r.imported && r.verdict !== 'reject'); }
  function updateExtaiCount() {
    const usable = extai.results.filter((r) => r.row && r.verdict !== 'reject' && !r.imported).length;
    const rejected = extai.results.filter((r) => r.verdict === 'reject').length;
    const picked = extaiPicked();
    const noGroup = picked.filter((r) => !r.group_id).length;
    const groupCount = new Set(picked.filter((r) => r.group_id).map((r) => r.group_id)).size;
    $('extai-count').textContent = '共 ' + extai.results.length + ' 条：可收 ' + usable + ' 条，已勾 ' + picked.length + ' 条' + (rejected ? '，拒收 ' + rejected + ' 条' : '');
    const btn = $('extai-import');
    btn.textContent = picked.length ? '收下 ' + picked.length + ' 条（' + groupCount + ' 组）' : '收下选中的新闻';
    btn.disabled = extai.busy || !picked.length || noGroup > 0;
    btn.title = noGroup ? '有 ' + noGroup + ' 条还没选指标组' : '';
  }
  let extaiTimer = 0;
  async function extaiCheck() {
    const text = $('extai-text').value;
    if (!text.trim()) { $('extai-check-note').innerHTML = note('warn', '先把 AI 的回复粘贴进来。'); return; }
    if (!currentRun || extai.busy) return;
    const dates = activeFieldDates(currentRun);
    const links = $('extai-check-links').checked;
    const button = $('extai-check');
    const started = Date.now();
    extai.busy = true;
    button.disabled = true;
    clearInterval(extaiTimer);
    const tick = () => { button.textContent = (links ? '正在打开原文核对' : '正在核对') + '…（' + Math.round((Date.now() - started) / 1000) + ' 秒）'; };
    tick();
    extaiTimer = setInterval(tick, 1000);
    $('extai-check-note').innerHTML = '';
    try {
      const scope = extai.scope.length ? extai.scope : Array.from(extai.selected || []);
      const payload = await api('/api/anomaly/external-check', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: currentRun.run_id, text, group_ids: scope, check_links: links, field_start: dates.start || '', field_end: dates.end || '' }),
      });
      extai.results = payload.items || [];
      const notes = [];
      if (payload.message) notes.push(note('warn', esc(payload.message)));
      if (payload.format === 'links') notes.push(note('info', '未按格式回复，已按链接读出。'));
      if (payload.format === 'table') notes.push(note('info', '已按表格读出。'));
      if (payload.truncated) notes.push(note('warn', '条目太多，只读了前 40 条。'));
      if ((payload.not_found || []).length) notes.push(note('info', 'AI 未找到：' + payload.not_found.map((g) => esc(g.label)).join('；')));
      $('extai-check-note').innerHTML = notes.join('');
      $('extai-result').hidden = !extai.results.length;
      $('extai-import-note').innerHTML = '';
      renderExtaiResults();
    } catch (error) {
      $('extai-check-note').innerHTML = note('bad', esc(error.message || '核对失败，请稍后再试。'));
    } finally {
      clearInterval(extaiTimer);
      extai.busy = false;
      button.disabled = false;
      button.textContent = '核对';
      updateExtaiCount();
    }
  }
  async function extaiImport() {
    const picked = extaiPicked();
    if (!picked.length || extai.busy) return;
    const groups = extaiGroups();
    const byId = new Map(groups.map((g) => [g.id, g]));
    const order = [];
    const rowsBy = new Map();
    picked.forEach((r) => {
      if (!rowsBy.has(r.group_id)) { rowsBy.set(r.group_id, []); order.push(r.group_id); }
      rowsBy.get(r.group_id).push(r);
    });
    extai.busy = true;
    updateExtaiCount();
    const lines = [];
    try {
      for (let i = 0; i < order.length; i++) {
        const g = byId.get(order[i]);
        const list = rowsBy.get(order[i]);
        if (!g) { lines.push(esc(order[i]) + '：这一组已不在当前归因稿里，跳过'); continue; }
        $('extai-import-note').innerHTML = note('info', '正在核对第 ' + (i + 1) + '/' + order.length + ' 组：' + esc(extaiLabel(g)) + '（' + list.length + ' 条）… 每组大约半分钟。');
        await runQuickFindGroup(g.key, '', false, list.map((r) => Object.assign({}, r.row, { platform_label: r.row.platform_label || g.platform })));
        const qf = quickFindState[g.key] || {};
        if (qf.statusType !== 'err') list.forEach((r) => { r.imported = true; });
        lines.push('<b>' + esc(extaiLabel(g)) + '</b>：' + esc(qf.message || '已完成'));
      }
      $('extai-import-note').innerHTML = note('ok', lines.join('<br>'));
      if (extai.results.every((r) => r.imported || r.verdict === 'reject' || !r.row)) store(extaiDraftKey(), '');
    } finally {
      extai.busy = false;
      renderExtaiResults();
    }
  }
  $('anomaly-extai').addEventListener('toggle', () => { if ($('anomaly-extai').open) renderExtaiGroups(); });
  $('anomaly-extai').addEventListener('change', (event) => {
    const t = event.target;
    if (t.dataset.extaiG) {
      if (t.checked) extai.selected.add(t.dataset.extaiG); else extai.selected.delete(t.dataset.extaiG);
      renderExtaiGroups();
    } else if (t.dataset.extaiI != null) {
      const r = extai.results[Number(t.dataset.extaiI)];
      if (r) r.selected = t.checked;
      updateExtaiCount();
    } else if (t.dataset.extaiGrp != null) {
      const r = extai.results[Number(t.dataset.extaiGrp)];
      if (r) {
        r.group_id = t.value;
        const g = extaiGroups().find((x) => x.id === t.value);
        if (r.row && g) r.row.platform_label = g.platform;
        if (t.value) r.selected = true;
        renderExtaiResults();
      }
    }
  });
  $('anomaly-extai').addEventListener('click', (event) => {
    const pick = event.target.closest('[data-extai-pick]');
    if (pick) {
      const groups = extaiGroups();
      const mode = pick.dataset.extaiPick;
      extai.selected = new Set(groups.filter((g) => mode === 'all' || (mode === 'needs' && g.needs)).map((g) => g.id));
      renderExtaiGroups();
    }
  });
  $('extai-copy').addEventListener('click', () => extaiCopy(extaiGroups().filter((g) => extai.selected.has(g.id)).map((g) => g.id)));
  // 从预览里手动复制时也只放纯文本：带着 <pre> 的格式贴进聊天框，可能被当成代码块
  $('extai-preview').addEventListener('copy', (event) => {
    const picked = String(window.getSelection ? window.getSelection() : '');
    if (!picked || !event.clipboardData) return;
    event.preventDefault();
    event.clipboardData.setData('text/plain', picked);
  });
  $('extai-preview-toggle').addEventListener('click', () => {
    const pre = $('extai-preview');
    pre.hidden = !pre.hidden;
    $('extai-preview-toggle').textContent = pre.hidden ? '预览指令' : '收起指令';
  });
  $('extai-text').addEventListener('input', () => store(extaiDraftKey(), $('extai-text').value));
  $('extai-text').addEventListener('paste', () => setTimeout(() => { if (!extai.busy && $('extai-text').value.trim()) extaiCheck(); }, 50));
  $('extai-check').addEventListener('click', extaiCheck);
  $('extai-clear').addEventListener('click', () => {
    $('extai-text').value = '';
    store(extaiDraftKey(), '');
    extai.results = [];
    $('extai-result').hidden = true;
    $('extai-check-note').innerHTML = '';
  });
  $('extai-import').addEventListener('click', extaiImport);

  // ---------- 复制与下载（都使用编辑后的内容） ----------
  async function copyReportParts(html, text) {
    let parts = window.npsFeishu.copyBatches(html);
    if (parts.length < 2) return copyRichToClipboard(parts[0]?.body || html, text);
    const dialog = document.createElement('dialog');
    dialog.className = 'nps-copy-parts';
    dialog.setAttribute('aria-label','分批复制到飞书');
    dialog.innerHTML = '<header><strong>分批复制到飞书</strong><button type="button" aria-label="关闭">×</button></header>'
      + '<p>内容较多，已按品牌和指标行拆分。请在飞书中粘贴到表格下方的空行，再回来复制下一批。</p>'
      + '<select aria-label="选择批次"></select><div role="status" aria-live="polite"></div>'
      + '<footer><button type="button">拆小本批</button><button type="button">重新复制</button><button type="button">复制下一批</button></footer>';
    document.body.append(dialog);
    const [close,split,retry,next]=dialog.querySelectorAll('button');
    const select=dialog.querySelector('select'), status=dialog.querySelector('[role=status]');
    let index=0, busy=false;
    const done = new Set();
    function refresh() {
      select.replaceChildren(...parts.map((part,i)=>{
        if (!part.title) {
          const match=part.body.match(/<h[123][^>]*>(.*?)<\/h[123]>/i);
          const fragment=document.createElement('template');
          fragment.innerHTML=match?.[1] || '';
          part.title=fragment.content.textContent.trim().slice(0,36) || '报告';
        }
        return new Option((done.has(part)?'✓ ':'')+(i+1)+' / '+parts.length+' · '+part.title+' · '+part.images+' 张图',i);
      }));
      select.selectedIndex=index;
      retry.textContent=done.has(parts[index])?'重新复制':'复制本批';
      next.disabled=!done.has(parts[index]);
      next.textContent=index===parts.length-1?'关闭':'复制下一批';
    }
    async function copy(indexToCopy) {
      if (busy) return;
      busy=true; index=indexToCopy; refresh();
      [select,split,retry,next,close].forEach(el=>el.disabled=true);
      status.textContent='正在复制…';
      const part=parts[index];
      try {
        const plain=document.createElement('template');
        plain.innerHTML=part.body.replace(/<\/(?:p|li|tr|h[1-6])>/gi,'$&\n').replace(/<\/td>/gi,'</td>\t');
        const res=await copyRichToClipboard(part.body,plain.content.textContent);
        if (!res.ok) throw new Error();
        done.add(part);
        status.textContent='已复制第 '+(index+1)+' 批'+(res.mode==='plain'?'（仅纯文本，图片和格式未复制）':'，请到飞书粘贴。');
      } catch {
        done.delete(part);
        status.textContent='复制失败，请允许剪贴板权限后重试。';
      } finally {
        busy=false; [select,split,retry,close].forEach(el=>el.disabled=false); refresh();
      }
    }
    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    dialog.addEventListener('close',()=>dialog.remove(),{once:true});
    close.onclick=()=>dialog.close();
    select.onchange=()=>{index=select.selectedIndex; status.textContent='已切换批次，剪贴板未改变。'; refresh();};
    retry.onclick=()=>copy(index);
    next.onclick=()=>index===parts.length-1?dialog.close():copy(index+1);
    split.onclick=()=>{
      const part=parts[index];
      const smaller=window.npsFeishu.copyBatches(part.body,Math.max(part.blocks/700,part.images/65,part.bytes/8388608)*0.56);
      if (smaller.length<2 || smaller.some(x=>x.body===part.body)) {
        status.textContent='此批无法再按完整行拆分，请改用 Word 导入。'; return;
      }
      done.delete(part); parts.splice(index,1,...smaller); refresh();
      status.textContent='已拆小，请点「复制本批」后再粘贴。';
    };
    dialog.showModal();
    await copy(0);
    return {batched:true};
  }
  async function copyRichToClipboard(rawHtml, plainStr) {
    const htmlStr = window.npsFeishu.native(rawHtml);
    // 优先等待富文本写入完成，保留表格、图片及纯文本两种表示。
    try {
      if (window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
        await navigator.clipboard.write([new ClipboardItem({
          'text/html': new Blob([htmlStr], { type: 'text/html' }),
          'text/plain': new Blob([plainStr], { type: 'text/plain' }),
        })]);
        return { ok: true, mode: 'rich' };
      }
    } catch (error) { /* 局域网 HTTP 或受限浏览器继续尝试 copy 事件。 */ }
    let wrote = false;
    const write = (event) => {
      event.preventDefault();
      event.stopImmediatePropagation();
      event.clipboardData.setData('text/html', htmlStr);
      event.clipboardData.setData('text/plain', plainStr);
      wrote = true;
    };
    window.addEventListener('copy', write, true);
    try { if (document.execCommand('copy') && wrote) return { ok: true, mode: 'rich' }; }
    catch (error) { /* fallback below */ }
    finally { window.removeEventListener('copy', write, true); }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(plainStr);
        return { ok: true, mode: 'plain' };
      }
    } catch (error) { /* fallback below */ }
    // 浏览器不允许写剪贴板时，退回到选中文本 + execCommand；仍失败就提示改用下载。
    let copied = false;
    try {
      const box = document.createElement('textarea');
      box.value = plainStr;
      box.setAttribute('readonly', '');
      box.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0';
      document.body.appendChild(box);
      box.select();
      copied = document.execCommand('copy');
      box.remove();
    } catch (fallbackError) { copied = false; }
    return copied ? { ok: true, mode: 'plain' } : { ok: false, mode: '' };
  }
  $('focus-feishu-draft')?.addEventListener('click', async (event) => {
    const button = event.currentTarget, run = currentRun, report = currentReport;
    if (button.disabled || !run || !report) return;
    if (!window.confirm('将当前报告、图表和用户原声发送至管理员配置的飞书文件夹并新建草稿，文件夹成员可能可见。确认已获授权并完成脱敏？')) return;
    button.disabled = true;
    const target = $('anomaly-action-note');
    try {
      flushAllDrafts();
      await insight.verify();
      if (currentRun !== run || currentReport !== report) return;
      const { html } = await feishuContent(run, report, edits);
      if (currentRun !== run || currentReport !== report) return;
      target.textContent = '正在写入飞书草稿，请勿重复提交。';
      const data = await api('/api/anomaly/feishu-draft', {
        method:'POST', headers:{'Content-Type':'application/json', 'X-GX-Draft':'confirmed'},
        body: JSON.stringify({run_id:run.run_id, html})
      });
      if (currentRun === run) {
        const link = document.createElement('a');
        link.href = 'https://www.feishu.cn/docx/' + encodeURIComponent(data.document_id);
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.textContent = '打开飞书草稿';
        target.replaceChildren(link);
      }
    } catch (err) {
      if (currentRun === run) target.textContent = err.message + ' 重试前请先检查飞书文件夹。';
    } finally { button.disabled = false; }
  });
  $('anomaly-copy-feishu').addEventListener('click', async () => {
    if (!currentReport) return;
    flushAllDrafts();
    const button = $('anomaly-copy-feishu');
    let html, text;
    try {
      await insight.verify();
      ({ html, text } = await feishuContent(currentRun, currentReport, edits));
    } catch (e) { $('anomaly-action-note').textContent = e.message; return; }
    const res = await copyReportParts(html, text);
        if (res.batched) return;
    if (res.ok && res.mode === 'rich') {
      button.textContent = npsText("✓ 已复制，可粘贴到飞书", "Copied for Feishu");
      button.classList.add('is-ok');
      $('anomaly-action-note').innerHTML = '';
    } else if (res.ok) {
      button.textContent = npsText("已复制（纯文本）", "Copied as plain text");
      $('anomaly-action-note').innerHTML = note('info', '浏览器限制了富文本复制，已复制为纯文本；需要表格格式时请用「导出 → 完整 Word」。');
    } else {
      $('anomaly-action-note').innerHTML = note('bad', '浏览器不允许自动复制，请改用「导出 → 完整 Word」，或在页面上手动选中表格复制。');
    }
    setTimeout(() => { button.textContent = npsText("复制到飞书", "Copy to Feishu"); button.classList.remove('is-ok'); }, 2200);
  });
  // 下载一律按页面当前这版（含删除、补充、改写和小结）重新导出，保证 Word / Excel 与看到、复制的内容一致
  async function exportUrls() {
    const { body, fingerprint } = await insight.verify();
    if (exportCache?.fingerprint === fingerprint) return exportCache;
    let payload, deepImages = [], imageWarning = '';
    try {
      const view = await api('/api/anomaly/deep-dive-view', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      });
      if (view.deep_dive) deepImages = window.npsFeishu.images(withCharts(view.deep_dive, edits));
    } catch (error) { imageWarning = '大表里的小图没有带上，文字和数字完整。'; }
    try {
      payload = await api('/api/anomaly/export-edited', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...body, edits, saved_at: savedDraftAt, deep_images: deepImages }),
      });
    } catch (error) {
      if (error.qc) insight.onIssues(error.qc);
      throw error;
    }
    insight.ensureLatest(body);
    const urls = { word: payload.word_download_url, excel: payload.excel_download_url,
      verified: payload.verified_documents, fingerprint,
      feedbackCount: payload.feedback_count || 0, warning: payload.feedback_warning || imageWarning };
    exportCache = urls;
    historyStale = true;
    return urls;
  }
  async function download(kind, button) {
    if (!currentReport) return;
    flushAllDrafts();
    const label = button.textContent;
    button.disabled = true;
    button.textContent = npsText("正在准备…", "Preparing\u2026");
    $('anomaly-action-note').textContent = npsText('正在核对并准备文件…', 'Checking the report and preparing your file…');
    try {
      const exported = await exportUrls();
      const target = kind === 'compact' ? 'word' : kind;
      const hash = exported.verified?.sha256?.[target];
      if (kind==='compact' && !hash) throw Error('请刷新页面后重新生成核对记录。');
      const url = exported[target] + (hash ? '?verified=' + encodeURIComponent(hash) : '') + (kind==='compact' ? '&compact=1' : '');
      const response = await fetch(url, { cache: 'no-store' });
      if (!response.ok) throw new Error(await readDownloadError(response));
      const blob = await response.blob();
      if (exportCache?.fingerprint !== exported.fingerprint) throw new Error('内容已变化，请重新下载。');
      insight.receipt(exported.verified);
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = filenameFromDisposition(response.headers.get('Content-Disposition'), url.split('/').pop());
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1200);
      $('anomaly-action-note').textContent = exported.warning || (exported.feedbackCount ?
        npsText('已将 ' + exported.feedbackCount + ' 条确认改写存作往期参考。', exported.feedbackCount + ' confirmed edits saved for future reference.') : '');
      refreshHistoryIfOpen();
    } catch (error) {
      exportCache = null;
      $('anomaly-action-note').innerHTML = note('bad', esc((kind === 'excel' ? 'Excel' : 'Word') + ' 下载失败：' + (error.message || '请重试')));
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  }
  $('anomaly-dl-word').addEventListener('click', (event) => download('word', event.currentTarget));
  $('ir-compact').addEventListener('click', (event) => download('compact',event.currentTarget));
  $('anomaly-dl-excel').addEventListener('click', (event) => download('excel', event.currentTarget));

  // ---------- 二级指标大表：交叉表 / Raw Data 导入、专题、预览和复制 ----------
  var DD_KINDS = ['tabbook', 'questionnaire', 'verbatims']; // var：renderRun 可能在这段代码执行前就调到
  function ddRow(kind) { return document.querySelector('.nps-dd-row[data-dd-kind="' + kind + '"]'); }
  function ddInputSummary(kind, info) {
    if (!info) return '';
    if (kind === 'questionnaire') {
      const parts = [info.source, (info.waves || []).join('、') || '请确认本期适用'];
      if (info.key_metrics?.length) parts.push('关键指标 ' + info.key_metrics.join('、'));
      if (info.mapping?.length) parts.push('下钻 ' + info.mapping.join('、'));
      if (info.unresolved?.length) parts.push('待核对 ' + info.unresolved.join('、'));
      if (info.changes) {
        parts.push('对照 ' + info.previous_source);
        for (const [k,name] of [['added','新增'],['removed','移除'],['changed','题干或条件变化']]) {
          if (info.changes[k]?.length) parts.push(name + ' ' + info.changes[k].join('、'));
        }
        if (!Object.values(info.changes).some(v => v.length)) parts.push('未发现题目变化');
      }
      return esc(parts.join(' · '));
    }
    if (kind === 'tabbook') {
      return '已导入 ' + esc(info.source || '') + '：' + esc((info.brands || []).join('、')) + '；期次 ' + esc((info.waves || []).join(' → '))
        + '；指标 ' + (Number(info.metric_count) || 0) + ' 项，下钻题 ' + (Number(info.drilldown_count) || 0) + ' 张'
        + (info.imported_at ? '（' + esc(info.imported_at) + '）' : '');
    }
    const by = Object.entries(info.by_brand || {}).map(([b, n]) => esc(b) + ' ' + n).join('、');
    return '已导入 ' + esc(info.source || '') + '：' + (Number(info.respondents) || 0) + ' 位受访者，可用原声 ' + (Number(info.count) || 0) + ' 条'
      + (by ? '（' + by + '）' : '') + (info.imported_at ? '（' + esc(info.imported_at) + '）' : '')
      + (info.warning ? '<br><b style="color:#b54708">' + esc(info.warning) + '</b>' : '');
  }
  function renderDeepDiveInputs(run) {
    const inputs = (run && run.deep_dive_inputs) || {};
    const allowPath = !!(run && run.deep_dive_local_path_allowed);
    DD_KINDS.forEach((kind) => {
      const row = ddRow(kind);
      if (!row) return;
      const status = row.querySelector('[data-dd-status]');
      status.classList.remove('is-bad');
      status.innerHTML = ddInputSummary(kind, inputs[kind]);
      row.querySelector('[data-dd-act="clear"]').hidden = !inputs[kind];
      row.querySelector('[data-dd-path]').hidden = !allowPath;
      row.querySelector('[data-dd-file]').value = '';
    });
    $('nps-previous-survey').value = '';
    const n = DD_KINDS.filter((k) => inputs[k]).length;
    $('anomaly-deepdive-summary').textContent = n ? '（已导入 ' + n + ' / ' + DD_KINDS.length + '）' : '';
    if (!n) $('anomaly-deepdive-details').open = false;
    const options = (run && run.deep_dive_topic_options) || [];
    const saved = run ? savedDeepDiveTopics(run.run_id) : null;
    const chosen = new Set((saved || (run && run.deep_dive_topics) || []).filter((t) => options.includes(t)).slice(0, 3));
    if (run) run.deep_dive_topics = [...chosen];
    $('anomaly-deepdive-topics-note').textContent = '';
    $('anomaly-deepdive-topics').innerHTML = options.length
      ? options.map((t) => '<label class="' + (chosen.has(t) ? 'is-on' : '') + '"><input type="checkbox" value="' + esc(t) + '"' + (chosen.has(t) ? ' checked' : '') + '>' + esc(t) + '</label>').join('')
      : '<span style="color:#606c7d;font-size:13px">识别指标后可选</span>';
  }
  function selectedDeepDiveTopics() {
    return [...document.querySelectorAll('#anomaly-deepdive-topics input:checked')].map((el) => el.value);
  }
  // 专题勾选存在本机（按研究记录），刷新页面或换到别的记录再回来时不丢；生成后服务器记录的是同一份
  function savedDeepDiveTopics(runId) {
    try {
      const data = JSON.parse(load('anomalyDeepDiveTopics:' + runId) || 'null');
      return data && Array.isArray(data.topics) ? data.topics : null;
    } catch (error) { return null; }
  }
  $('anomaly-deepdive-topics').addEventListener('change', (event) => {
    const box = event.target.closest('input[type=checkbox]');
    if (!box) return;
    const note = $('anomaly-deepdive-topics-note');
    if (selectedDeepDiveTopics().length > 3) {
      box.checked = false;
      note.classList.add('is-bad');
      note.textContent = '最多选 3 个专题，先取消一个再选「' + box.value + '」';
      return;
    }
    note.classList.remove('is-bad');
    note.textContent = '';
    box.parentElement.classList.toggle('is-on', box.checked);
    if (currentRun) {
      currentRun.deep_dive_topics = selectedDeepDiveTopics();
      store('anomalyDeepDiveTopics:' + currentRun.run_id, JSON.stringify({ topics: currentRun.deep_dive_topics, saved_at: new Date().toISOString() }));
    }
  });
  const DD_BIG_FILE_MB = 100;
  async function runDdAction(row, btn) {
    if (!btn || !currentRun) return;
    const kind = row.dataset.ddKind;
    const status = row.querySelector('[data-dd-status]');
    const form = new FormData();
    form.append('run_id', currentRun.run_id);
    form.append('kind', kind);
    if (btn.dataset.ddAct === 'clear') {
      if (!armButton(btn, '再点确认清除')) return;
      form.append('action', 'clear');
    } else {
      const file = row.querySelector('[data-dd-file]').files[0];
      if (kind === 'questionnaire') {
        const prev = $('nps-previous-survey').files[0];
        if (prev) form.append('previous_questionnaire', prev);
      }
      const pathBox = row.querySelector('[data-dd-path]');
      const path = pathBox.hidden ? '' : pathBox.value.trim();
      if (file) form.append('file', file);
      else if (path) form.append('local_path', path);
      else { status.classList.add('is-bad'); status.textContent = '请先选择文件' + (pathBox.hidden ? '' : '或填本机路径'); return; }
    }
    const label = btn.textContent;
    const importing = btn.dataset.ddAct !== 'clear';
    btn.disabled = true;
    btn.textContent = importing ? '读取中…' : '清除中…';
    status.classList.remove('is-bad');
    // 上传时显示进度，传完后显示已读了几秒；同一文件第二次导入会直接用上次读的结果，几秒就好
    const started = Date.now();
    let uploaded = !form.has('file');
    let uploadText = '';
    const tick = () => {
      if (!importing) return;
      const secs = Math.round((Date.now() - started) / 1000);
      status.textContent = uploaded
        ? '正在读取（已 ' + secs + ' 秒），交叉表约 10 秒，大的 Raw Data 可能要一两分钟…'
        : '正在上传 ' + uploadText + '（已 ' + secs + ' 秒）…';
    };
    tick();
    const timer = importing ? setInterval(tick, 1000) : null;
    try {
      const send = () => apiUpload('/api/anomaly/deep-dive-data', form, (loaded, total) => {
        uploadText = Math.round(loaded / 1048576) + ' / ' + Math.round(total / 1048576) + ' MB';
        if (loaded >= total) uploaded = true;
        tick();
      });
      let payload;
      try {
        payload = await send();
      } catch (error) {
        // 文件名认不出季度或国家：服务器还没换掉现有原声，弹窗问一次，点「确定」才导入
        if (!(error.payload && error.payload.needs_confirm) || !window.confirm(error.message)) {
          if (error.payload && error.payload.needs_confirm) { error.message = '没导入，现有原声不变。换一份文件名带季度（如 26Q4）的文件再导入。'; error.cancelled = true; }
          throw error;
        }
        form.append('confirm_unknown', '1');
        uploaded = !form.has('file');
        payload = await send();
      }
      clearInterval(timer);
      currentRun.deep_dive_inputs = payload.inputs || {};
      if (kind === 'questionnaire') $('nps-previous-survey').value = '';
      renderDeepDiveInputs(currentRun);
      const rowStatus = ddRow(kind).querySelector('[data-dd-status]');
      // 服务器已按新数据重建大表（清除也一样）：打开着的大表重新取，不留旧原声
      if (payload.deep_dive_refreshed === 'rebuilt') {
        rowStatus.insertAdjacentHTML('beforeend', '<br>' + esc(npsText('大表已按新数据更新', 'Table updated')));
        if (!$('anomaly-deepdive-view').hidden) loadDeepDiveView();
      } else if (currentReport) {
        if (payload.deep_dive_refreshed === 'dropped') hideDeepDiveView();
        rowStatus.insertAdjacentHTML('beforeend',
          '<br><button type="button" class="nps-btn sm primary" data-dd-rebuild="1">刷新大表</button>');
      }
      return true;
    } catch (error) {
      clearInterval(timer);
      status.classList.add('is-bad');
      status.textContent = error.cancelled ? error.message : (importing ? '导入失败：' : '清除失败：') + (error.message || '请重试');
    } finally {
      btn.disabled = false;
      btn.textContent = label;
    }
  }
  document.querySelectorAll('.nps-dd-row').forEach((row) => {
    row.querySelector('[data-dd-file]').addEventListener('change', (event) => {
      const pathBox = row.querySelector('[data-dd-path]');
      if (pathBox) pathBox.value = '';
      const file = event.target.files[0];
      const status = row.querySelector('[data-dd-status]');
      if (!file) return;
      const mb = file.size / 1048576;
      status.classList.remove('is-bad');
      if (mb >= DD_BIG_FILE_MB && pathBox && !pathBox.hidden) {
        status.textContent = '已选 ' + file.name + '（' + Math.round(mb) + ' MB），文件较大，上传要一会儿；网站和文件在同一台电脑上时，建议在「本机文件路径」框里填路径，填了就优先用路径，免上传、更快。';
        return;
      }
      status.textContent = '已选 ' + file.name + '（' + mb.toFixed(1) + ' MB），正在导入…';
      runDdAction(row, row.querySelector('[data-dd-act="import"]'));
    });
    row.addEventListener('click', (event) => {
      const btn = event.target.closest('[data-dd-act]');
      if (btn) runDdAction(row, btn);
    });
  });

  const chartDialog = $('nps-chart-dialog');
  let activeChart = '', chartSource = null, chartDraft = '';
  function withCharts(deep, changes) {
    return { ...deep, chartPrefs: (changes || {}).__extra?.charts || {},
      showPeers: $('focus-peers')?.checked !== false, highlightQuotes: !!$('focus-quotes')?.checked };
  }
  ['focus-peers', 'focus-quotes'].forEach(id => $(id)?.addEventListener('change', () => {
    if (chartSource?.deep) paintCharts();
  }));
  function paintCharts() {
    const body = $('anomaly-deepdive-body');
    const { deep, appendix } = chartSource;
    const left = body.scrollLeft, top = body.scrollTop;
    deepDiveHtml = window.npsFeishu.buildDeep(withCharts(deep, edits), appendix);
    const safeDeepHtml = deepDiveHtml ? (window.GXUI?.sanitizeHtml ? window.GXUI.sanitizeHtml(deepDiveHtml) : deepDiveHtml) : '';
    body.innerHTML = safeDeepHtml || note('info', '大表为空。');
    body.querySelectorAll('img[data-chart-id]').forEach((img) => {
      img.tabIndex = 0;
      img.setAttribute('role', 'button');
      img.setAttribute('aria-haspopup', 'dialog');
      img.title = historyArchived ? npsText('查看大图', 'Enlarge chart') : npsText('查看大图、修改图注或移除图片', 'View chart, edit caption or remove chart');
    });
    body.scrollLeft = left;
    body.scrollTop = top;
    const removed = Object.values(peekExtra().charts || {}).filter((v) => v.hidden).length;
    $('nps-chart-restore').hidden = historyArchived || !removed;
    $('nps-chart-restore').textContent = npsText('恢复已移除的图（' + removed + '）', 'Restore charts (' + removed + ')');
  }
  function changeChart(id, pref) {
    if (historyArchived || !chartSource || draftVersionKey(currentRun, currentReport) !== chartDraft) return;
    const ex = extraState();
    if (!ex.charts) ex.charts = {};
    if (pref) ex.charts[id] = pref;
    else delete ex.charts[id];
    cleanupExtra();
    persist();
    paintCharts();
  }
  function openChart(event) {
    const img = event.target.closest('img[data-chart-id]');
    if (!img || !chartSource || !chartDialog || chartDialog.open) return;
    if (event.type === 'keydown' && !['Enter', ' '].includes(event.key)) return;
    event.preventDefault();
    activeChart = img.dataset.chartId;
    $('nps-chart-heading').textContent = historyArchived ? npsText('查看小图', 'View chart') : npsText('小图与图注', 'Chart and caption');
    $('nps-chart-removed').hidden = true;
    $('nps-chart-fields').hidden = false;
    $('nps-chart-large').src = img.src;
    $('nps-chart-large').alt = img.alt;
    $('nps-chart-caption').value = img.alt;
    $('nps-chart-scale').value = img.dataset.scale;
    $('nps-chart-scale').disabled = $('nps-chart-caption').disabled = historyArchived;
    $('nps-chart-actions').hidden = historyArchived;
    chartDialog.returnValue = '';
    chartDialog.showModal();
  }
  $('anomaly-deepdive-body').addEventListener('click', openChart);
  $('anomaly-deepdive-body').addEventListener('keydown', openChart);
  $('nps-chart-remove').addEventListener('click', () => chartDialog.close('remove'));
  $('nps-chart-default').addEventListener('click', () => chartDialog.close('default'));
  chartDialog.addEventListener('close', () => {
    const id = activeChart;
    activeChart = '';
    if (!id || !chartSource || historyArchived) return;
    const action = chartDialog.returnValue;
    if (action === 'default') changeChart(id, null);
    if (action === 'remove' || action === 'save') changeChart(id, {
      hidden: action === 'remove', caption: $('nps-chart-caption').value.trim(), scale: Number($('nps-chart-scale').value)
    });
  });
  $('nps-chart-restore').addEventListener('click', () => {
    if (historyArchived) return;
    const list = $('nps-chart-removed');
    list.replaceChildren();
    $('nps-chart-fields').hidden = true;
    $('nps-chart-heading').textContent = npsText('选择要恢复的图', 'Choose a chart to restore');
    list.hidden = false;
    Object.entries(peekExtra().charts || {}).filter(([, pref]) => pref.hidden).forEach(([id, pref]) => {
      let label;
      try { label = JSON.parse(decodeURIComponent(id)); } catch { return; }
      const button = document.createElement('button');
      button.className = 'nps-btn sm';
      button.type = 'button';
      button.textContent = label[0] + ' · ' + (pref.caption || label[3]);
      button.addEventListener('click', () => {
        chartDialog.close();
        changeChart(id, { ...pref, hidden: false });
      });
      list.append(button);
    });
    chartDialog.showModal();
  });

  var deepDiveHtml = '';
  function hideDeepDiveView() {
    chartSource = null;
    chartDraft = activeChart = '';
    if (chartDialog?.open) chartDialog.close();
    $('nps-chart-restore').hidden = true;
    clearTimeout(deepDiveRefreshTimer);
    deepDiveHtml = '';
    $('anomaly-deepdive-view').hidden = true;
    $('anomaly-deepdive-body').innerHTML = '';
    $('anomaly-deepdive-note').textContent = '';
  }
  function renderDeepDivePayload(payload) {
    const report = payload.deep_dive;
    $('nps-synthesize').hidden = historyArchived || !report;
    const review = [];
    const stats = report?.synthesis_stats;
    if (stats?.requested) review.push('<p>AI 综合归因采用 ' + Number(stats.accepted) + ' / ' + Number(stats.eligible) + ' 组，其余保留原稿</p>');
    const held = (title, sentence) => review.push('<p><b>' + esc(title) + '</b> ' + esc(sentence) + '<br>'
      + npsText('措辞不确定，未写入客户稿', 'Hedged wording, left out of the client copy') + '</p>');
    for (const claim of currentReport?.stats?.claims_for_review || []) held(claim.platform, claim.text);
    for (const group of [...(report?.platforms || []), ...(report?.new_brands || [])]) {
      for (const row of group.rows || []) {
        for (const sentence of row.internal_review || []) held([group.platform, row.dimension, ...(row.qids || [])].join(' · '), sentence);
        const notes = [];
        for (const a of row.assessment?.alternatives || []) {
          notes.push(a.topic + '（' + a.sources + '，' + a.note + '）');
        }
        const context = [...(row.related_findings || [])];
        for (const [i, v] of (row.voice_review || []).entries()) {
          context.push('原声 ' + (i+1) + ' · ' + v.note + (v.similarity == null ? '（仅主题检查）' : ' · E5 ' + v.similarity));
        }
        if (notes.length || context.length) review.push('<p><b>' + esc([group.platform,row.dimension,...(row.qids || [])].join(' · ')) +
          '</b><br>' + [notes.length ? '解释线索按证据排序 · ' + notes.join('；') : '', ...context].filter(Boolean).map(v=>esc(v)).join('<br>') + '</p>');
        for (const sentence of row.sentence_audit || []) {
          review.push('<p><b>' + esc([group.platform, row.dimension, ...(row.qids || [])].join(' · ')) +
            '</b> ' + esc(sentence.text) + '<br>' + esc([sentence.review, ...sentence.refs].join(' · ')) + '</p>');
        }
      }
    }
    $('nps-audit-list').innerHTML = review.join('');
    $('nps-audit').hidden = !review.length;
    const view = $('anomaly-deepdive-view');
    view.hidden = false;
    if (!payload.deep_dive) {
      chartSource = null;
      $('nps-chart-restore').hidden = true;
      deepDiveHtml = '';
      $('anomaly-deepdive-body').innerHTML = historyArchived
        ? note('info', '这一版没有大表。旧版只读，要做大表先点上方「改用这一版」。')
        : note('info', '还没生成大表 '
          + '<button type="button" class="nps-btn sm primary" data-dd-rebuild="1">刷新大表</button> '
          + '<button type="button" class="nps-btn sm" data-dd-goto="1">去上传交叉表/原声</button>');
      $('anomaly-deepdive-note').textContent = '';
      return;
    }
    chartDraft = draftVersionKey(currentRun, currentReport);
    chartSource = { deep: payload.deep_dive, appendix: window.npsFeishu.appendixOf(payload.html) };
    paintCharts();
    const inputs = payload.inputs || (currentRun && currentRun.deep_dive_inputs) || {};
    const source = payload.deep_dive.sources || {};
    const absent = [!inputs.tabbook && !source.tabbook && '交叉表', !inputs.verbatims && !source.verbatims && '原声'].filter(Boolean);
    const missingTip = absent.length ? '缺少' + absent.join('和') + (historyArchived ? '' : '，可在第 2 步补充') : '';
    const warnings = payload.deep_dive.warnings || [];
    const parts = [];
    if ($('anomaly-deepdive-body').querySelector('img[data-chart-id]')) parts.push(historyArchived ? '点击小图查看' : '点击小图可改图注、调整大小或移除');
    if (missingTip) parts.push(missingTip);
    const note = $('anomaly-deepdive-note');
    note.textContent = parts.length ? parts.join('；') : (warnings.length ? '' : '归因列已按页面上的修改同步');
    if (warnings.length) {   // 核对提醒逐条列出，不再连成一整段
      const list = document.createElement('ul');
      list.className = 'nps-dd-warnings';
      warnings.forEach((warning) => { const li = document.createElement('li'); li.textContent = warning; list.append(li); });
      note.append(list);
    }
  }
  async function loadDeepDiveView() {
    if (!currentRun || !currentReport) return;
    flushAllDrafts();
    const view = $('anomaly-deepdive-view');
    view.hidden = false;
    $('anomaly-deepdive-note').textContent = '正在读取…';
    try {
      const payload = await api('/api/anomaly/deep-dive-view', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: currentRun.run_id, report_generated_at: String(currentReport.generated_at || ''), platform_briefs: editedBriefs() }),
      });
      renderDeepDivePayload(payload);
    } catch (error) {
      $('anomaly-deepdive-note').textContent = '';
      $('anomaly-deepdive-body').innerHTML = note('bad', '读取大表失败：' + esc(error.message || '请重试'));
    }
  }
  async function rebuildDeepDiveView(triggerBtn, synthesize=false) {
    if (!currentRun || !currentReport || historyArchived) return;   // 旧版只读：不能用新稿的材料刷新它
    flushAllDrafts();
    const label = triggerBtn ? triggerBtn.textContent : '';
    if (triggerBtn) { triggerBtn.disabled = true; triggerBtn.textContent = '正在刷新大表…'; }
    goStep(2);
    const view = $('anomaly-deepdive-view');
    view.hidden = false;
    $('anomaly-deepdive-note').textContent = '正在按最新补充数据刷新大表…';
    try {
      const payload = await api('/api/anomaly/deep-dive-rebuild', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ synthesize_evidence: synthesize === true, run_id: currentRun.run_id, report_generated_at: String(currentReport.generated_at || ''), platform_briefs: editedBriefs() }),
      });
      exportCache = null;
      renderDeepDivePayload(payload);
    } catch (error) {
      $('anomaly-deepdive-note').textContent = '';
      $('anomaly-deepdive-body').innerHTML = note('bad', '刷新大表失败：' + esc(error.message || '请重试'));
    } finally {
      if (triggerBtn) { triggerBtn.disabled = false; triggerBtn.textContent = label; }
    }
  }
  $('anomaly-deepdive-btn').addEventListener('click', () => {
    if (!$('anomaly-deepdive-view').hidden) { hideDeepDiveView(); return; }
    loadDeepDiveView();
  });
  $('nps-synthesize').addEventListener('click', (event) => {
    if (!historyArchived && window.confirm(npsText(
      '将向已配置的模型发送本次大表的汇总指标、题目条件、政策和原声片段，可能产生费用。确认重新生成大表？',
      'Send metrics, survey conditions, policy and quote excerpts to the configured model and rebuild this table? Charges may apply.'
    ))) rebuildDeepDiveView(event.currentTarget, true);
  });
  $('anomaly-deepdive-close').addEventListener('click', hideDeepDiveView);
  section.addEventListener('click', async (event) => {
    const rebuildBtn = event.target.closest('[data-dd-rebuild]');
    if (rebuildBtn) { rebuildDeepDiveView(rebuildBtn); return; }
    const gotoBtn = event.target.closest('[data-dd-goto]');
    if (gotoBtn) {
      goStep(1);
      const ddDetails = $('anomaly-deepdive-details');
      if (ddDetails) { ddDetails.open = true; ddDetails.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
      return;
    }
  });
  $('anomaly-deepdive-copy').addEventListener('click', async (event) => {
    const button = event.currentTarget;
    if (!deepDiveHtml) { $('anomaly-deepdive-note').textContent = '还没有可复制的大表'; return; }
    button.disabled = true;
    button.textContent = '正在复制…';
    let res;
    try { res = await copyReportParts(deepDiveHtml, $('anomaly-deepdive-body').innerText); }
    catch (error) { res = { ok: false, mode: 'error' }; }
    finally { button.disabled = false; }
    if (res.batched) { button.textContent = '复制大表到飞书'; return; }
    button.textContent = res.ok ? (res.mode === 'rich' ? '✓ 已复制' : '已复制（纯文本）')
      : '复制失败，请下载 Word';
    setTimeout(() => { button.textContent = '复制大表到飞书'; }, 2200);
  });

  // ---------- 多国合并导出：历史里勾选不同国家的最新归因稿 ----------
  var mergePicked = new Map(); // run_id -> country_code
  function syncMergeButton() {
    const btn = $('anomaly-merge-btn');
    if (!btn) return;
    const codes = [...mergePicked.values()];
    const dup = codes.length !== new Set(codes).size;
    btn.disabled = mergePicked.size < 2 || dup;
    $('anomaly-merge-note').textContent = dup ? '同一个国家只能选一份' : (mergePicked.size ? '已选 ' + mergePicked.size + ' 国' : '勾选 2 个以上国家的报告');
  }
  function storedRunEdits(runObj) {
    const rawReport = runObj && runObj.last_report;
    if (!rawReport || !(rawReport.platform_briefs || []).length) return null;
    const at = String(rawReport.generated_at || '');
    const rec = runObj.report_edits;
    const serverRec = rec && typeof rec.edits === 'object' && rec.edits && String(rec.report_generated_at || '') === at ? rec : null;
    let local = null;
    try {
      const data = JSON.parse(load('anomalyLastReport:' + runObj.run_id) || 'null');
      if (data && data.report && String(data.report.generated_at || '') === at && data.edits && data.saved_at) local = data;
    } catch (error) { local = null; }
    const useLocal = local && (!serverRec || Date.parse(local.saved_at) > Date.parse(serverRec.saved_at));
    const editsObj = useLocal ? local.edits : (serverRec ? serverRec.edits : null);
    if (!editsObj || !Object.keys(editsObj).length) return null;
    const normRep = normalizeReport(JSON.parse(JSON.stringify(rawReport)));
    return { platform_briefs: editedBriefsFor(normRep, editsObj), platform_summary: summaryText(normRep, editsObj) };
  }
  function mergePickHtml(item) {
    // 不能勾的行留一个同宽的空位，日期列才左右对齐
    if (item.demo || item.current !== true) return '<span class="hist-merge-pick hist-merge-slot" aria-hidden="true"></span>';
    return '<input type="checkbox" class="hist-merge-pick" data-merge-run="' + esc(item.run_id) + '" data-merge-cc="' + esc(String(item.country_code || '').toLowerCase()) + '"'
      + (mergePicked.has(item.run_id) ? ' checked' : '') + ' aria-label="选入多国合并">';
  }
  $('anomaly-history-list').addEventListener('change', (event) => {
    const box = event.target.closest('[data-merge-run]');
    if (!box) return;
    if (box.checked) mergePicked.set(box.dataset.mergeRun, box.dataset.mergeCc); else mergePicked.delete(box.dataset.mergeRun);
    syncMergeButton();
  });
  if ($('anomaly-merge-btn')) $('anomaly-merge-btn').addEventListener('click', async (event) => {
    const btn = event.currentTarget;
    const runIds = [...mergePicked.keys()];
    if (runIds.length < 2) return;
    flushAllDrafts();
    const editsByRun = {};
    if (currentRun && currentReport && !historyArchived && mergePicked.has(currentRun.run_id)) {
      editsByRun[currentRun.run_id] = { report_generated_at: currentReport.generated_at, platform_briefs: editedBriefs(), platform_summary: summaryText() };
    }
    btn.disabled = true;
    const label = btn.textContent;
    btn.textContent = '正在合并…';
    try {
      // 没打开的那几国：按服务器上保存的页面修改（本机更新的草稿优先）算出改过的归因，免得合并稿退回原稿
      await Promise.all(runIds.filter((id) => !editsByRun[id]).map(async (id) => {
        const stored = await api('/api/anomaly/run/' + encodeURIComponent(id));
        const edited = storedRunEdits(stored && stored.run);
        editsByRun[id] = { ...(edited || {}), report_generated_at: stored.run?.last_report?.generated_at };
      }));
      const payload = await api('/api/anomaly/export-merged', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_ids: runIds, edits: editsByRun }),
      });
      const word = sameOriginDownloadUrl(payload.word_download_url);
      const excel = sameOriginDownloadUrl(payload.excel_download_url);
      $('anomaly-merge-note').innerHTML = '已生成：' + (word ? '<a href="' + esc(word) + '">下载 Word</a>' : '') + (excel ? ' · <a href="' + esc(excel) + '">下载 Excel</a>' : '');
    } catch (error) {
      $('anomaly-merge-note').textContent = '合并失败：' + (error.message || '请重试');
    } finally {
      btn.textContent = label;
      btn.disabled = mergePicked.size < 2;
    }
  });

  // ---------- 打开上次的研究 ----------
  async function loadStoredRun(runId, generatedAt) {
    if (!runId) return false;
    try {
      const payload = await apiPrefetched(storedRunUrl(runId, generatedAt));
      renderRun(payload.run, { coverage: payload.coverage });
      showLoadedFile(payload.run);
      return true;
    } catch (error) { return false; }
  }
  function showLoadedFile(run) {
    $('anomaly-drop-title').replaceChildren(npsText("上次的文件：", "Previous file: "), run.source_filename || '');
    $('anomaly-drop-sub').textContent = npsText("换一个文件：拖入或点击这里", "Choose another file or drop it here");
    drop.classList.remove('is-failed');
    drop.classList.add('is-loaded');
  }
  async function loadLatestServerRun(countryCode) {
    try {
      const qs = countryCode ? ('?country_code=' + encodeURIComponent(countryCode)) : '';
      const payload = await api('/api/anomaly/latest-run' + qs);
      if (!payload || !payload.run) return false;
      renderRun(payload.run, { coverage: payload.coverage });
      showLoadedFile(payload.run);
      return true;
    } catch (error) { return false; }
  }
  // ---------- 历史归因报告：按账号列出生成过的归因成品，可重新打开、复制、下载 ----------
  let historyStale = true;
  let historyLoading = null;
  function localTime(value) {
    const raw = String(value || '');
    if (!/T/.test(raw)) return raw.slice(0, 16);
    const d = new Date(raw);
    if (isNaN(d)) return raw;
    const p = (n) => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }
  function historyStatusHtml(item) {
    const parts = [];
    if (item.edited) parts.push('<span class="ev-badge ev-direct" title="' + esc('修改最后保存：' + localTime(item.edits_saved_at)) + '">' + npsText("含修改", "Edited") + '</span>');
    if (item.stale_export) parts.push('<span class="ev-badge ev-indirect">' + (item.basis_changed ? npsText("访问期或数据改过，下载时重新生成", "Inputs changed, re-exports on download") : item.exported_at ? npsText("导出后又改过", "Edited since export") : npsText("修改后未下载", "Edits ready to export")) + '</span>');
    else if (item.exported_at) parts.push('<span class="ev-badge ev-indirect" title="' + npsText('最近一次下载的成品', 'Last downloaded version') + '">' + npsText('已下载', 'Downloaded') + ' ' + esc(localTime(item.exported_at).slice(5)) + '</span>');
    if (item.demo) parts.push('<span class="ev-badge ev-missing">演示</span>');
    return parts.join('') || '<span style="color:#606c7d">' + npsText("未修改", "Unedited") + '</span>';
  }
  // 同一组（国家·季度）里可能有几次上传，各自都有当前版；只有组里最新的一份标「最新」
  function historyVersionBadge(item, groupNewest) {
    if (item.current === false) return '<span class="ev-badge ev-missing" title="只读">' + npsText("旧版", "Earlier version") + '</span>';
    if (item.current === true && groupNewest) return '<span class="ev-badge ev-direct">' + npsText("最新", "Latest") + '</span>';
    if (item.current === true) return '<span class="ev-badge ev-indirect">' + npsText("另一次上传", "Separate import") + '</span>';
    return '';
  }
  function historyWhenLabel(item) {
    const quarter = String(item.quarter || '').trim();
    if (quarter) return quarter;
    const period = String(item.period || '').trim();
    return period || npsText("未分期", "Period unspecified");
  }
  function historyGroupTitle(item) {
    if (item.demo) return npsText("演示", "Sample");
    const country = String(item.country_label || item.country_code || '').trim() || npsText("未标注国家", "Country unspecified");
    return country + ' · ' + historyWhenLabel(item);
  }
  function groupHistoryItems(items) {
    const groups = [];
    const byKey = new Map();
    items.forEach((item) => {
      const demo = !!item.demo;
      const title = historyGroupTitle(item);
      const key = demo ? '__demo__' : title;
      let group = byKey.get(key);
      if (!group) {
        group = { key: key, title: title, demo: demo, items: [] };
        byKey.set(key, group);
        groups.push(group);
      }
      group.items.push(item);
    });
    return groups.filter((group) => !group.demo).concat(groups.filter((group) => group.demo));
  }
  function historyActionsHtml(item) {
    const runId = esc(item.run_id);
    const at = esc(item.generated_at || '');
    return '<td class="acts"><button type="button" class="nps-btn sm primary" data-hist-run="' + runId + '" data-hist-at="' + at + '" data-hist-act="open">' + npsText("打开", "Open") + '</button>'
      + '<button type="button" class="nps-btn sm" data-hist-run="' + runId + '" data-hist-at="' + at + '" data-hist-act="copy">' + npsText("复制", "Copy") + '</button>'
      + '<button type="button" class="nps-btn sm" data-hist-run="' + runId + '" data-hist-at="' + at + '" data-hist-act="word">Word</button>'
      + '<button type="button" class="nps-btn sm" data-hist-run="' + runId + '" data-hist-at="' + at + '" data-hist-act="excel">Excel</button>'
      + '<button type="button" class="nps-btn sm" data-hist-run="' + runId + '" data-hist-at="' + at + '" data-hist-act="delete">' + npsText("删除", "Delete") + '</button></td>';
  }
  function historyRowOpen(item) {
    return !!(currentRun && currentReport && currentRun.run_id === item.run_id
      && String(currentReport.generated_at || '') === String(item.generated_at || ''));
  }
  // 这份归因稿用了哪些抓取任务的新闻：点任务名到「任务管理」查看原始新闻
  function historySourcesHtml(item) {
    if (item.demo) return '<span style="color:#606c7d">' + npsText("演示数据", "Sample data") + '</span>';
    if (item.news_source_mode === 'survey_only') return '<span style="color:#606c7d">' + npsText("未用新闻，仅指标与原声", "Metrics or quotes only") + '</span>';
    const sources = item.news_sources;
    if (!Array.isArray(sources)) return '<span style="color:#606c7d">' + npsText("未记录", "Unrecorded") + '</span>';
    const parts = sources.map((s) => {
      const named = String(s.task_name || '').includes(String(s.start_date || '-'));   // 任务名里已有日期时不再重复
      const range = s.start_date && s.end_date && !named ? ' ' + s.start_date.slice(5) + '~' + s.end_date.slice(5) : '';
      const tip = s.article_count ? s.article_count + ' 条' : '';
      return '<a class="hist-src" target="_blank" rel="noopener noreferrer" href="/tasks/' + encodeURIComponent(s.task_id) + '/result" title="' + esc(tip) + '">' + esc(s.task_name || s.task_id) + '</a>'
        + (range ? '<span class="hist-src-range">' + esc(range) + '</span>' : '');
    });
    const quick = item.quick_find_count ? '<span class="hist-src-range">+' + npsText('单指标补搜 ', 'Per-metric search ') + item.quick_find_count + npsText(' 条', '') + '</span>' : '';
    if (!parts.length) return quick || '<span style="color:#606c7d">' + npsText("该国没有可用的抓取任务", "No saved search for this country") + '</span>';
    const quickLine = quick ? '<div class="hist-src-quick">' + quick + '</div>' : '';
    if (parts.length <= 1) return parts.join('<br>') + quickLine;
    // 自动选择已有新闻时可能用到二三十个抓取任务：只写一行「N 个抓取任务 · M 条」，点开再看清单
    const total = sources.reduce((sum, s) => sum + (Number(s.article_count) || 0), 0);
    const label = npsText(sources.length + ' 个抓取任务' + (total ? ' · ' + total + ' 条' : ''), sources.length + ' searches' + (total ? ' · ' + total + ' articles' : ''));
    return '<details class="hist-src-more"><summary>' + esc(label) + '</summary>'
      + '<div class="hist-src-list">' + parts.join('<br>') + '</div></details>'
      + quickLine;
  }
  function historyRowHtml(item, groupNewest) {
    const isOpen = historyRowOpen(item);
    return '<tr' + (isOpen ? ' class="is-open"' : '') + '>'
      + '<td>' + mergePickHtml(item) + '<time class="history-date" title="' + esc(item.generated_at || '') + '">' + esc(localTime(item.generated_at)) + '</time> ' + historyVersionBadge(item, groupNewest) + (isOpen ? '<span class="hist-viewing">· ' + npsText('正在查看', 'Viewing') + '</span>' : '') + '</td>'
      + '<td class="hist-file" title="' + esc(item.source_filename || '') + '">' + esc(String(item.source_filename || '').split(/[\\/]/).pop()) + '</td>'
      + '<td class="hist-period">' + esc(item.period || '') + '</td>'
      + '<td>' + esc((item.platforms || []).join('、')) + '</td>'
      + '<td style="max-width:220px">' + historySourcesHtml(item) + '</td>'
      + '<td>' + historyStatusHtml(item) + '</td>'
      + historyActionsHtml(item) + '</tr>';
  }
  function historyTableHtml(items) {
    const body = groupHistoryItems(items).map((group) => (
      '<tr class="hist-group"><th colspan="7" scope="colgroup">' + esc(group.title) + '</th></tr>'
      + (() => {
        const newest = group.items.filter((it) => it.current === true)
          .reduce((best, it) => (!best || String(it.generated_at || '') > String(best.generated_at || '') ? it : best), null);
        return group.items.map((it) => historyRowHtml(it, it === newest)).join('');
      })()
    )).join('');
    return '<div class="hist-scroll" tabindex="0" role="region" aria-label="' + npsText('历史归因报告', 'Report history') + '"><table class="hist-table"><thead><tr><th>' + npsText("生成时间", "Created") + '</th><th>' + npsText("上传文件", "Source file") + '</th><th>' + npsText("比较期", "Comparison period") + '</th><th>' + npsText("平台", "Platform") + '</th><th>' + npsText("新闻来源", "News sources") + '</th><th>' + npsText("状态", "Status") + '</th><th>' + npsText("操作", "Actions") + '</th></tr></thead><tbody>'
      + body + '</tbody></table></div>';
  }
  function sameOriginDownloadUrl(url) {
    const raw = String(url || '').trim();
    if (!raw) return '';
    try {
      const resolved = new URL(raw, window.location.origin);
      if (resolved.origin !== window.location.origin) return '';
      if (resolved.protocol !== 'http:' && resolved.protocol !== 'https:') return '';
      return resolved.pathname + resolved.search + resolved.hash;
    } catch (error) {
      return '';
    }
  }
  function populateHistoryCountryFilter(items) {
    const sel = $('anomaly-history-country');
    if (!sel) return;
    const prev = sel.value;
    const map = new Map();
    items.forEach((it) => {
      if (it.demo) return;
      const code = String(it.country_code || '').trim().toLowerCase();
      if (!code || map.has(code)) return;
      map.set(code, String(it.country_label || it.country_code || code).trim() || code);
    });
    const entries = Array.from(map.entries()).sort((a, b) => a[1].localeCompare(b[1], 'zh-CN'));
    sel.innerHTML = '<option value="">' + npsText("全部国家", "All countries") + '</option>' + entries.map(([c, label]) => '<option value="' + esc(c) + '">' + esc(label) + '</option>').join('');
    sel.value = prev && map.has(prev) ? prev : '';
  }
  function renderFilteredHistory() {
    const list = $('anomaly-history-list');
    if (!list) return;
    const searchEl = $('anomaly-history-search');
    const countryEl = $('anomaly-history-country');
    const q = searchEl ? searchEl.value.trim().toLowerCase() : '';
    const cc = countryEl ? countryEl.value.trim().toLowerCase() : '';
    const filtered = historyItems.filter((it) => {
      if (cc) {
        if (it.demo) return false;
        if (String(it.country_code || '').trim().toLowerCase() !== cc) return false;
      }
      if (q) {
        const hay = [it.source_filename, it.period, it.quarter, it.country_label, it.country_code, it.generated_at, ...(it.platforms || [])].join(' ').toLowerCase();
        if (!GXUI.matches(hay,q)) return false;
      }
      return true;
    });
    const countEl = $('anomaly-history-count');
    if (countEl) {
      if (!historyItems.length) countEl.textContent = '';
      else countEl.textContent = String(historyItems.length);
    }
    if (!historyItems.length) {
      list.innerHTML = '<div style="color:#606c7d;font-size:13px">' + npsText("这个账号还没有生成过归因报告。", "No reports have been generated for this account.") + '</div>';
      return;
    }
    if (!filtered.length) {
      list.innerHTML = '<div style="color:#606c7d;font-size:13px">' + npsText("没有符合当前筛选条件的历史归因报告。", "No reports match the filters.") + '</div>';
      return;
    }
    list.innerHTML = historyTableHtml(filtered);
  }
  if ($('anomaly-history-search')) $('anomaly-history-search').addEventListener('input', renderFilteredHistory);
  if ($('anomaly-history-country')) $('anomaly-history-country').addEventListener('change', renderFilteredHistory);
  async function loadHistory(force) {
    if (historyLoading) return historyLoading;
    if (!force && !historyStale) return null;
    const list = $('anomaly-history-list');
    historyLoading = (async () => {
      try {
        const payload = await apiPrefetched('/api/anomaly/history');
        historyItems = payload.items || [];
        historyStale = false;
        populateHistoryCountryFilter(historyItems);
        renderFilteredHistory();
      } catch (error) {
        list.innerHTML = note('bad', '读取历史记录失败：' + esc(error.message || '请稍后重试'));
      } finally {
        historyLoading = null;
      }
    })();
    return historyLoading;
  }
  function refreshHistoryIfOpen() {
    if (!$('anomaly-history').hidden) loadHistory(true); else historyStale = true;
  }
  document.addEventListener('gx:intent', (event) => {
    const node = event.target;
    if (node.id === 'nps-history-toggle') {
      if (historyStale && $('anomaly-history').hidden) prefetch('/api/anomaly/history');
      return;
    }
    const act = node.closest('[data-hist-run]');
    if (act) prefetch(storedRunUrl(act.dataset.histRun, act.dataset.histAt || ''));
  });
  $('anomaly-history-list').addEventListener('click', async (event) => {
    const btn = event.target.closest('[data-hist-run]');
    if (!btn) return;
    const runId = btn.dataset.histRun;
    const act = btn.dataset.histAct;
    const generatedAt = btn.dataset.histAt || '';
    if (act === 'copy') {
      const origLabel = btn.textContent;
      btn.disabled = true;
      btn.textContent = npsText("复制中…", "Copying\u2026");
      try {
        const payload = await apiPrefetched(storedRunUrl(runId, generatedAt));
        const runObj = payload && payload.run;
        const rawReport = runObj && runObj.last_report;
        if (!rawReport || !(rawReport.platform_briefs || []).length) {
          throw new Error('这份记录还没有已生成的归因稿');
        }
        const normRep = normalizeReport(JSON.parse(JSON.stringify(rawReport)));
        // report_edits 是包装结构 { edits, report_generated_at, saved_at }：只在属于这一版稿子时取 .edits
        const editsRec = runObj.report_edits;
        const editsObj = (editsRec && typeof editsRec.edits === 'object' && editsRec.edits
          && String(editsRec.report_generated_at || '') === String(rawReport.generated_at || '')) ? editsRec.edits : {};
        await insight.verifyHistorical(runObj, normRep, editsObj);
        const { html, text } = await feishuContent(runObj, normRep, editsObj);
        const res = await copyReportParts(html, text);
        if (res.batched) return;
        if (res.ok) {
          btn.textContent = res.mode === 'rich' ? '✓ 已复制' : '已复制(纯文本)';
          btn.classList.add('is-ok');
          setTimeout(() => { btn.textContent = origLabel; btn.classList.remove('is-ok'); }, 2200);
        } else {
          throw new Error('浏览器拒绝访问剪贴板，请打开后点“复制到飞书”或下载 Word');
        }
      } catch (error) {
        btn.textContent = origLabel;
        $('anomaly-history-list').insertAdjacentHTML('afterbegin', note('bad', '复制历史报告失败：' + esc(error.message || '请重试')));
      } finally {
        btn.disabled = false;
      }
      return;
    }
    if (act === 'delete') {
      if (!armButton(btn, npsText("再点确认删除", "Click again to delete"))) return;
      const isViewing = historyRowOpen({ run_id: runId, generated_at: generatedAt });
      btn.disabled = true;
      btn.textContent = npsText("删除中…", "Deleting\u2026");
      try {
        const res = await api('/api/anomaly/delete-history', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ run_id: runId, generated_at: generatedAt }),
        });
        if (isViewing) {
          if (res.promoted_generated_at) {
            await loadStoredRun(runId, res.promoted_generated_at);
          } else {
            currentRun = null;
            hideDraft();
            $('anomaly-confirm-card').hidden = true;
            $('anomaly-pick-panel').hidden = true;
            renderContextStrip();
            setStep(0);
          }
        }
        await loadHistory(true);
        showUndoToast('已删除该条历史记录');
      } catch (error) {
        btn.disabled = false;
        btn.textContent = '删除';
        $('anomaly-history-list').insertAdjacentHTML('afterbegin', note('bad', '删除失败：' + esc(error.message || '请重试')));
      }
      return;
    }
    // 旧稿也需应用当前核对规则，不能直接下载上次缓存的文件。
    flushAllDrafts();
    const label = btn.textContent;
    btn.disabled = true;
    btn.textContent = npsText("正在打开…", "Opening\u2026");
    const sameVersion = !!(currentRun && currentReport && currentRun.run_id === runId && String(currentReport.generated_at || '') === String(generatedAt || ''));
    let ok = sameVersion;
    if (!ok) {
      ok = await loadStoredRun(runId, generatedAt);
      ok = ok && !!currentReport;
    }
    btn.disabled = false;
    btn.textContent = label;
    if (!ok) {
      $('anomaly-history-list').insertAdjacentHTML('afterbegin', note('bad', '这份报告打不开了，可能已被删除或不属于当前账号。'));
      return;
    }
    await loadHistory(true);
    goStep(2);
    setTimeout(() => $('anomaly-draft-panel').scrollIntoView({ block: 'start' }), 60);
    if (act === 'word' || act === 'excel') download(act, $('anomaly-dl-' + act));
  });
  window.addEventListener('workspace-language-changed', () => {
    if (currentRun) {
      showIndicators(!$('nps-indicators').hidden);
      renderConfirm(currentRun);
      if (latestCoverage) renderCoverage(latestCoverage);
      drawPick();
    }
    populateHistoryCountryFilter(historyItems);
    renderFilteredHistory();
    renderContextStrip();
    if (currentReport) redraw();
    if (selectedKey && !$('anomaly-drawer').hidden) openDrawer(selectedKey);
    setResumeAction(!$('anomaly-resume-report').hidden);
  });
  const histPromise = loadHistory(true);
  insight = window.bindInsightReview?.({
    api, text:npsText, esc, editedBriefsFor, summaryText,
    current:() => ({run:currentRun, report:currentReport, selectedKey, edits, savedDraftAt}),
    previewForm() {
      if (!currentRun || (!picked.size && !$('anomaly-focus-note').value.trim())) return null;
      const config=selectedReportConfig();
      if (config.crawl || config.surveyOnly) return {crawl:config.crawl};
      return {form:reportForm(currentRun,config)};
    },
    goToLine(key) {
      if (selectedKey && selectedKey !== key) flushDraftForKey(selectedKey);
      activeStatusFilter = '';
      if (!key) return;
      const location = lineByKey(key);
      if (key !== 'summary' && !location?.line && !location?.added) return;
      goStep(2,{scroll:false});
      selectedKey = key;
      redraw();
      openDrawer(key);
      const li = [...document.querySelectorAll('#anomaly-summary-result [data-line], #anomaly-report-result [data-line]')]
        .find((el) => el.dataset.line === key);
      if (li) { li.scrollIntoView({block:'center'}); flashLine(key); }
      scheduleDrawerSync();
    },
  });
  window.bindProjectShelf?.({
    api, npsText,
    clearReferences() {
      planSequence++;
      $('research-matches').replaceChildren();
      $('research-line-history')?.replaceChildren();
      if ($('research-line-history')) $('research-line-history').parentElement.open = false;
      $('research-examples').hidden = true;
    },
    refreshExamples,
    async shareContext() {
      if (!currentReport || !currentRun || historyArchived) throw new Error('请打开当前版本的归因稿。');
      flushAllDrafts();
      const key = draftVersionKey(currentRun, currentReport);
      if (pendingDraftSaves.has(key)) await saveDraft(key);
      if (pendingDraftSaves.has(key) || key !== draftVersionKey(currentRun, currentReport)) {
        throw new Error('请在草稿保存完成后重新分享。');
      }
      return {run_id: currentRun.run_id, report_generated_at: currentReport.generated_at, edits};
    }
  });

  window.gxOpenReport=async (runId,at)=>{
    if (reportAbort || selectingFocus) return GXUI.notify(npsText('请等待当前分析完成','Wait for this analysis to finish'));
    flushAllDrafts();
    if (await loadStoredRun(runId,at) && currentReport) {
      setTopSection('');
      goStep(2);
    } else GXUI.notify(npsText('报告已不可用','Report unavailable'));
  };

  // ---------- 按需加载：导出高清长图 (html2canvas) 与分步操作引导 (driver.js) ----------
  function pngFilename(prefix) {
    const country = String(currentRun?.country_label || currentRun?.country_code || 'report').replace(/[\\/:*?"<>|\s]+/g, '_');
    const period = String((typeof periodLabel === 'function' && currentRun ? periodLabel(currentRun) : '') || '').replace(/[\\/:*?"<>|\s→]+/g, '_');
    return [prefix, country, period].filter(Boolean).join('_') + '.png';
  }
  async function exportElementAsPng(targetEl, filenamePrefix, button, options = {}) {
    if (!targetEl) return;
    const noteEl = options.noteEl || $('anomaly-action-note');
    const oldLabel = button ? button.textContent : '';
    if (button) { button.disabled = true; button.textContent = npsText('正在生成图片…', 'Rendering PNG…'); }
    if (noteEl) noteEl.textContent = npsText('正在生成高清图片…', 'Rendering high-resolution PNG…');
    if (typeof closeMenus === 'function') closeMenus();
    let wrapper = null;
    try {
      await loadScriptOnce(
        'vendor/html2canvas.min.js',
        () => typeof window.html2canvas === 'function',
        npsText('截图组件加载失败，请稍后重试。', 'Could not load PNG export component.')
      );
      const captureWidth = options.fullScrollWidth
        ? Math.max(960, Math.ceil(targetEl.scrollWidth + 56))
        : Math.max(820, Math.ceil(targetEl.getBoundingClientRect().width + 56));
      wrapper = document.createElement('div');
      wrapper.className = 'nps-png-capture';
      wrapper.style.position = 'fixed';
      wrapper.style.left = '-100000px';
      wrapper.style.top = '0';
      wrapper.style.width = captureWidth + 'px';
      wrapper.style.zIndex = '-1';
      if (options.title) {
        const heading = document.createElement('div');
        heading.className = 'nps-png-title';
        heading.textContent = options.title;
        wrapper.appendChild(heading);
      }
      const nodes = Array.isArray(options.extraEls) ? options.extraEls.filter(Boolean) : [];
      nodes.forEach((node) => wrapper.appendChild(node.cloneNode(true)));
      const clone = targetEl.cloneNode(true);
      if (options.fullScrollWidth) {
        clone.style.overflow = 'visible';
        clone.style.maxHeight = 'none';
        clone.style.width = 'auto';
      }
      wrapper.appendChild(clone);
      document.body.appendChild(wrapper);
      const scale = captureWidth > 1800 ? 1.5 : 2;
      const canvas = await window.html2canvas(wrapper, {
        scale,
        backgroundColor: '#ffffff',
        useCORS: true,
        logging: false,
        width: captureWidth,
        windowWidth: captureWidth,
      });
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
      if (!blob) throw new Error(npsText('浏览器未能生成图片。', 'Browser could not create PNG.'));
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = pngFilename(filenamePrefix);
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 1500);
      if (noteEl) noteEl.textContent = npsText('已导出高清图片：', 'Saved PNG: ') + link.download;
      if (window.GXUI?.notify) window.GXUI.notify(npsText('图片已导出，可直接发群', 'PNG exported'));
    } catch (error) {
      if (noteEl) noteEl.textContent = (error && error.message) || npsText('导出图片失败，请稍后重试。', 'PNG export failed.');
    } finally {
      if (wrapper) wrapper.remove();
      if (button) { button.disabled = false; button.textContent = oldLabel; }
    }
  }
  const dlPngBtn = $('anomaly-dl-png');
  if (dlPngBtn) {
    dlPngBtn.addEventListener('click', () => {
      const target = $('anomaly-report-result');
      const summaryEl = $('anomaly-summary-result');
      const title = [npsText('NPS 归因分析', 'NPS Attribution'), currentRun?.country_label || '', (typeof periodLabel === 'function' && currentRun ? periodLabel(currentRun) : '')].filter(Boolean).join(' · ');
      exportElementAsPng(target, 'NPS归因稿', dlPngBtn, {
        title,
        extraEls: summaryEl && summaryEl.innerHTML.trim() ? [summaryEl] : [],
        noteEl: $('anomaly-action-note'),
      });
    });
  }
  const ddPngBtn = $('anomaly-deepdive-png');
  if (ddPngBtn) {
    ddPngBtn.addEventListener('click', () => {
      const target = $('anomaly-deepdive-body');
      if (!target || !target.querySelector('table')) {
        $('anomaly-deepdive-note').textContent = npsText('当前没有可导出的大表。', 'No table to export yet.');
        return;
      }
      const title = [npsText('二级指标大表', 'Sub-metric Table'), currentRun?.country_label || '', (typeof periodLabel === 'function' && currentRun ? periodLabel(currentRun) : '')].filter(Boolean).join(' · ');
      exportElementAsPng(target, 'NPS二级指标大表', ddPngBtn, {
        title,
        fullScrollWidth: true,
        noteEl: $('anomaly-deepdive-note'),
      });
    });
  }

  function tourVisible(selector) {
    const el = document.querySelector(selector);
    if (!el || el.hidden) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }
  async function startNpsQuickTour() {
    try {
      await Promise.all([
        loadStyleOnce('vendor/driver.css'),
        loadScriptOnce(
          'vendor/driver.js',
          () => Boolean(window.driver && window.driver.js && typeof window.driver.js.driver === 'function'),
          npsText('操作引导组件加载失败。', 'Could not load quick tour component.')
        ),
      ]);
    } catch (error) {
      if (window.GXUI?.notify) window.GXUI.notify(error.message || npsText('操作引导加载失败', 'Tour unavailable'));
      return;
    }
    const candidates = !$('anomaly-draft-panel').hidden ? [
      { element: '#anomaly-copy-feishu', popover: { title: npsText('复制到飞书', 'Copy to Feishu'), description: npsText('一键保留七列表格、红绿数字和小图，直接粘贴到飞书文档。', 'Copies the formatted table, colors, and inline charts straight into Feishu Docs.') } },
      { element: '#nps-export-menu', popover: { title: npsText('导出交付文件', 'Export deliverables'), description: npsText('支持导出完整 Word、精简 Word、证据 Excel 和适合发群的高清长图。', 'Download Full/Brief Word, Evidence Excel, or a shareable PNG image.') } },
      { element: '#nps-more-menu', popover: { title: npsText('二级指标大表与更多工具', 'Sub-metric table & more'), description: npsText('可打开二级指标大表、筛选归因状态、分享至项目库或查看运行详情。', 'Open the sub-metric table, filter attribution items, share to project library, or view run details.') } },
      { element: '#anomaly-report-result', popover: { title: npsText('点行核对证据', 'Click any row to verify'), description: npsText('点击任意一行即可在右侧展开新闻原文、证据角色和改写工具。', 'Click any line to inspect sources, evidence roles, and edit controls in the drawer.') } },
    ] : !$('anomaly-pick-panel').hidden ? [
      { element: '#nps-adjust', popover: { title: npsText('调整指标', 'Adjust metrics'), description: npsText('展开后可按推荐、CS 标注或全部指标筛选，搜索支持拼音首字母、题号缩写和模糊匹配。', 'Expand to filter recommended/CS metrics with fuzzy, typo-tolerant, and Pinyin search.') } },
      { element: '#anomaly-focus-note', popover: { title: npsText('补充研究重点', 'Optional research focus'), description: npsText('写下你关心的事件（如罢工、天气、关税），系统会自动扩展检索词。', 'Describe hypotheses like strikes, weather, or tariffs to steer news lookup.') } },
      { element: '#anomaly-deepdive-details', popover: { title: npsText('上传交叉表与原声', 'Cross-tab & verbatims'), description: npsText('上传交叉表、问卷或原始数据；手动粘贴原声也支持 Excel 换行单元格和 CSV。', 'Upload tab books, questionnaires, or raw data; manual paste handles multi-line Excel/CSV.') } },
      { element: '#anomaly-report-btn', popover: { title: npsText('生成归因报告', 'Generate report'), description: npsText('确认研究重点后点击生成，可随时切到其他页面，进度自动保留。', 'Click to start generating; progress is preserved if you switch tabs.') } },
    ] : [
      { element: '#anomaly-drop', popover: { title: npsText('上传项目材料', 'Upload study files'), description: npsText('拖入看数表、QC 表、CSV 或整个 ZIP 压缩包即可自动识别市场、比较期和文件角色。', 'Drop KPI tables, QC sheets, CSVs, or ZIP archives to auto-detect market, wave, and roles.') } },
      { element: '#research-folder-btn', popover: { title: npsText('或直接选文件夹', 'Or pick a folder'), description: npsText('一次选中整个项目文件夹，自动区分看数表、交叉表、问卷和原声。', 'Select a whole project folder to auto-classify KPI, cross-tab, questionnaire, and raw files.') } },
      { element: '#nps-history-toggle', popover: { title: npsText('查看历史报告', 'History reports'), description: npsText('随时重开往期归因稿或勾选多国合并导出。', 'Reopen saved reports or merge multiple countries for export.') } },
    ];
    const steps = candidates.filter((step) => tourVisible(step.element));
    if (!steps.length) return;
    window.driver.js.driver({
      showProgress: true,
      allowClose: true,
      popoverClass: 'gx-driver-popover',
      nextBtnText: npsText('下一步', 'Next'),
      prevBtnText: npsText('上一步', 'Back'),
      doneBtnText: npsText('完成', 'Done'),
      progressText: '{{current}} / {{total}}',
      steps,
    }).drive();
  }
  const tourBtn = $('nps-tour-btn');
  if (tourBtn) tourBtn.addEventListener('click', startNpsQuickTour);

  window.gxNpsReady=(async function restoreLastRun() {
    const params = new URLSearchParams(window.location.search);
    const runId = params.get('anomaly_run') || '';
    let restored = false;
    if (runId && await loadStoredRun(runId)) restored = true;
    if (!restored) {
      const savedCountry = load(LAST_COUNTRY_KEY);
      const country = params.get('country_code') || savedCountry || 'japan';
      if (await loadStoredRun(load('anomalyLastRun:' + country))) restored = true;
      else if (await loadLatestServerRun(country)) restored = true;
    }
    if (!restored) {
      await histPromise;
      if (!currentRun && historyItems.length && $('anomaly-history')) {
        setTopSection('anomaly-history');
      }
    }
  })();
};
