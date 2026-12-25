const crawlForm = document.getElementById('user-crawl-form');
const articleForm = document.getElementById('user-article-form');
const runButton = document.getElementById('user-run-button');
const runFeedback = document.getElementById('user-run-feedback');
const brandFeedback = document.getElementById('user-brand-feedback');
const jobPanel = document.getElementById('user-job-panel');
const jobProgress = document.getElementById('user-job-progress');
const jobLabel = document.getElementById('user-job-label');
const jobTime = document.getElementById('user-job-time');
const runningSection = document.getElementById('user-create-running-section');
const runningTitleNode = document.getElementById('running-title');
const runningTaskIdNode = document.getElementById('running-task-id');
const runningStartTimeNode = document.getElementById('running-start-time');
const runningProgressFill = document.getElementById('running-progress-fill');
const runningProgressPercent = document.getElementById('running-progress-percent');
const runningStatusText = document.getElementById('running-status-text');
const runningStepItems = Array.from(document.querySelectorAll('[data-running-step]'));
const userDateMode = document.getElementById('user-date-mode');
const userDaysField = document.getElementById('user-days-field');
const userDaysInput = document.getElementById('user-days-input');
const userStartDateField = document.getElementById('user-start-date-field');
const userEndDateField = document.getElementById('user-end-date-field');
const userStartDateInput = document.getElementById('user-start-date');
const userEndDateInput = document.getElementById('user-end-date');
const customBrandInput = document.getElementById('user-custom-brand-input');
const addBrandButton = document.getElementById('user-add-brand-button');
const deleteBrandButton = document.getElementById('user-delete-brand-button');
const addedBrandList = document.getElementById('user-added-brand-list');
const addedBrandEmpty = document.getElementById('user-added-brand-empty');
const addedBrandCount = document.getElementById('user-added-brand-count');
const mappingVisual = document.getElementById('user-mapping-section');
const createMappingSlot = document.getElementById('create-mapping-slot');
const mappingToggle = document.getElementById('user-mapping-toggle');
const mappingLogicBanner = document.getElementById('mapping-logic-banner');
const mappingModeLogicLine = document.getElementById('mapping-mode-logic-line');
const mappingSheet = document.querySelector('.mapping-sheet');
let mappingTableBody = mappingSheet ? mappingSheet.querySelector('tbody') : null;
const mappingTemplateActions = document.querySelector('.mapping-template-actions');
const mappingTemplateDownload = document.getElementById('mapping-template-download');
const extraMappingUpload = document.getElementById('extra-mapping-upload');
const extraMappingUploadStatus = document.getElementById('extra-mapping-upload-status');
const mappingTemplateDropzone = document.getElementById('mapping-template-dropzone');
const mappingTemplateChoose = document.getElementById('mapping-template-choose');
const mappingTemplateFileRow = document.getElementById('mapping-template-file-row');
const mappingTemplateFileName = document.getElementById('mapping-template-file-name');
const mappingTemplateFileSize = document.getElementById('mapping-template-file-size');
const mappingTemplateFileTime = document.getElementById('mapping-template-file-time');
const mappingTemplateFileDelete = document.getElementById('mapping-template-file-delete');
const exportFeedback = document.getElementById('user-export-feedback');
const runningActionRow = document.querySelector('.running-action-row');
// Defer the self-contained guide until Help is visible. Unload on exit
// so narration cannot continue in the background.
const lu6ManualHost = document.getElementById('user-help-section');
const xunManualFrame = document.getElementById('workspace-manual');
const lu6ChannelMeta = document.querySelector('meta[name="gx-channel"]');
const xunChannelFallback = ['guan', 'xun'].join('') + ':close-guide';
const engChannelToken = lu6ChannelMeta && lu6ChannelMeta.content ? lu6ChannelMeta.content : xunChannelFallback;
let lu6ReturnId = 'user-home-section';
if (lu6ManualHost && xunManualFrame) {
  window.addEventListener('message', (event) => {
    if (event.origin !== location.origin || event.source !== xunManualFrame.contentWindow ||
        event.data !== engChannelToken || lu6ManualHost.hidden) return;
    showUserModule(lu6ReturnId, { instant: true });
    document.getElementById('workspace-help')?.focus({ preventScroll: true });
  });
  const syncManual = () => {
    if (!lu6ManualHost.hidden && lu6ManualHost.classList.contains('is-active')) {
      if (!xunManualFrame.hasAttribute('src')) xunManualFrame.src = xunManualFrame.dataset.src;
    } else if (xunManualFrame.hasAttribute('src')) {
      xunManualFrame.removeAttribute('src');
    }
  };
  new MutationObserver(syncManual).observe(lu6ManualHost, {
    attributes: true, attributeFilter: ['hidden', 'class'],
  });
  syncManual();
}
const runningActionFeedback = document.createElement('span');
runningActionFeedback.className = 'feedback running-action-feedback';
if (runningActionRow) {
  const firstRunningAction = runningActionRow.querySelector('[data-running-action]');
  runningActionRow.insertBefore(runningActionFeedback, firstRunningAction || null);
}
const summaryPanel = document.getElementById('user-summary-panel');
const summaryMeta = document.getElementById('user-summary-meta');
	    const summaryHtmlPreview = document.getElementById('user-summary-html-preview');
	    const userManualForm = document.getElementById('user-manual-article-form');
	    const userManualFeedback = document.getElementById('user-manual-feedback');
const userManualAiFill = document.getElementById('user-manual-ai-fill');
const userManualReset = document.getElementById('user-manual-article-reset');
const userManualDetails = document.getElementById('user-manual-details');
const apiSummary = document.getElementById('user-api-summary');
const apiDetails = document.getElementById('user-api-config-details');
const apiStatusCard = document.getElementById('user-api-status-card');
const apiEditToggle = document.getElementById('user-api-edit-toggle');
const apiUrlInput = document.getElementById('user-survey-api-url');
const apiKeyInput = document.getElementById('user-survey-api-key');
const apiModelInput = document.getElementById('user-survey-api-model');
const userLlmModelSelect = document.getElementById('user-llm-model-select');
const createAiModelSelect = document.getElementById('create-ai-model-select');
const createAiModelPicker = document.getElementById('create-ai-model-picker');
const createAiModelTrigger = document.getElementById('create-ai-model-trigger');
const createAiModelDropdown = document.getElementById('create-ai-model-dropdown');
const createAiModelValue = document.getElementById('create-ai-model-value');
let createAiModelOptions = Array.from(document.querySelectorAll('.range-ai-option[data-model-value]'));
let createTaskEntryMode = 'new';
let apiModelOptionButtons = Array.from(document.querySelectorAll('[data-api-model-option]'));
let apiModelKeyInputs = Array.from(document.querySelectorAll('[data-api-model-key]'));
let apiModelShowKeyInputs = Array.from(document.querySelectorAll('[data-api-model-show-key]'));
let apiModelTestButtons = Array.from(document.querySelectorAll('[data-api-model-test]'));
let customApiUrlInputs = Array.from(document.querySelectorAll('[data-custom-api-url]'));
let customApiModelInputs = Array.from(document.querySelectorAll('[data-custom-api-model]'));
	    let authSessionStatusTimer = 0;
	    let authSessionStatusChecking = false;
	    async function checkAuthSessionStatus() {
	      if (authSessionStatusChecking) return;
	      authSessionStatusChecking = true;
	      try {
	        const response = await fetch('/api/auth/session-status', {
	          method: 'GET',
	          headers: { 'Accept': 'application/json' },
	          cache: 'no-store',
	        });
	        if (response.status === 401) {
	          window.__marketNewsAuthSessionLost = true;
	        }
	      } catch (error) {
	        // Network interruptions should not disrupt in-progress work.
	      } finally {
	        authSessionStatusChecking = false;
	      }
	    }
	    function startAuthSessionStatusPolling() {
	      if (authSessionStatusTimer) window.clearInterval(authSessionStatusTimer);
	      authSessionStatusTimer = window.setInterval(checkAuthSessionStatus, 5000);
	      document.addEventListener('visibilitychange', () => {
	        if (document.visibilityState === 'visible') checkAuthSessionStatus();
	      });
	    }
	    startAuthSessionStatusPolling();
let apiModelStateNodes = Array.from(document.querySelectorAll('[data-api-model-state]'));
let customModelMaxIndex = 0;
const addCustomModelButton = document.getElementById('add-custom-model-button');
const deleteCustomModelModal = document.getElementById('delete-custom-model-modal');
const deleteCustomModelClose = document.getElementById('delete-custom-model-close');
const deleteCustomModelCancel = document.getElementById('delete-custom-model-cancel');
const deleteCustomModelConfirm = document.getElementById('delete-custom-model-confirm');
const deleteCustomModelName = document.getElementById('delete-custom-model-name');
const deleteCustomModelError = document.getElementById('delete-custom-model-error');
let pendingDeleteCustomModelValue = '';
const createAiTestResult = document.getElementById('create-ai-test-result');
const createAiTestWarning = document.getElementById('create-ai-test-warning');
const apiShowKey = document.getElementById('user-survey-api-show-key');
const apiTestButton = document.getElementById('user-survey-api-test');
const apiSaveButton = document.getElementById('user-survey-api-save');
const apiFeedback = document.getElementById('user-survey-api-feedback');
const apiTestTokenLimitMessage = '测试失败，已达到该模型今日Token消耗上限，请明日再尝试！';
const selectAllArticlesButton = document.getElementById('user-select-all-articles');
const clearAllArticlesButton = document.getElementById('user-clear-all-articles');
const selectedCountNode = document.getElementById('user-selected-count');
const devModeLink = document.getElementById('dev-mode-link');
const logoutLink = document.getElementById('user-logout-link');
const devModeModal = document.getElementById('dev-mode-modal');
const devModePasswordInput = document.getElementById('dev-mode-password');
const devModeError = document.getElementById('dev-mode-error');
const devModeSubmit = document.getElementById('dev-mode-submit');
const devModeCancel = document.getElementById('dev-mode-cancel');
const apiTestInlineButton = document.getElementById('user-api-test-inline');
const apiTestModal = document.getElementById('user-api-test-modal');
const apiTestModalMessage = document.getElementById('user-api-test-message');
const apiTestModalClose = document.getElementById('user-api-test-close');
const runInterceptModal = document.getElementById('user-run-intercept-modal');
const runInterceptMessage = document.getElementById('user-run-intercept-message');
const runInterceptCancel = document.getElementById('user-run-intercept-cancel');
const runInterceptConfirm = document.getElementById('user-run-intercept-confirm');
const createConfigAlertModal = document.getElementById('create-config-alert-modal');
const createConfigAlertTitle = document.getElementById('create-config-alert-title');
const createConfigAlertMessage = document.getElementById('create-config-alert-message');
const createConfigAlertConfirm = document.getElementById('create-config-alert-confirm');
const brandSuggestModal = document.getElementById('brand-suggest-modal');
const brandSuggestList = document.getElementById('brand-suggest-list');
const brandSuggestTitle = document.getElementById('brand-suggest-title');
const brandSuggestMessage = document.getElementById('brand-suggest-message');
const brandSuggestCancel = document.getElementById('brand-suggest-cancel');
const brandSuggestForce = document.getElementById('brand-suggest-force');
const deleteUserModal = document.getElementById('delete-user-modal');
const deleteUserClose = document.getElementById('delete-user-close');
const deleteUserCancel = document.getElementById('delete-user-cancel');
const deleteUserConfirm = document.getElementById('delete-user-confirm');
const deleteUserError = document.getElementById('delete-user-error');
const deleteUserAvatar = document.getElementById('delete-user-avatar');
const deleteUserName = document.getElementById('delete-user-name');
const deleteUserEmail = document.getElementById('delete-user-email');
const deleteTaskModal = document.getElementById('delete-task-modal');
const deleteTaskClose = document.getElementById('delete-task-close');
const deleteTaskCancel = document.getElementById('delete-task-cancel');
const deleteTaskConfirm = document.getElementById('delete-task-confirm');
const deleteTaskError = document.getElementById('delete-task-error');
const deleteTaskFlag = document.getElementById('delete-task-flag');
const deleteTaskName = document.getElementById('delete-task-name');
const deleteTaskMeta = document.getElementById('delete-task-meta');
let pendingDeleteTaskButton = null;
const deleteSourceModal = document.getElementById('delete-source-modal');
const deleteSourceClose = document.getElementById('delete-source-close');
const deleteSourceCancel = document.getElementById('delete-source-cancel');
const deleteSourceConfirm = document.getElementById('delete-source-confirm');
const deleteSourceError = document.getElementById('delete-source-error');
const deleteSourceLogo = document.getElementById('delete-source-logo');
const deleteSourceUrl = document.getElementById('delete-source-url');
const deleteSourceMeta = document.getElementById('delete-source-meta');
const deleteMappingModal = document.getElementById('delete-mapping-modal');
const deleteMappingClose = document.getElementById('delete-mapping-close');
const deleteMappingCancel = document.getElementById('delete-mapping-cancel');
const deleteMappingConfirm = document.getElementById('delete-mapping-confirm');
const deleteMappingError = document.getElementById('delete-mapping-error');
const deleteMappingQuestion = document.getElementById('delete-mapping-question');
const deleteMappingText = document.getElementById('delete-mapping-text');
let pendingDeleteMappingRow = null;
const resetSourceModal = document.getElementById('reset-source-modal');
const resetSourceClose = document.getElementById('reset-source-close');
const resetSourceCancel = document.getElementById('reset-source-cancel');
const resetSourceConfirm = document.getElementById('reset-source-confirm');
const resetSourceError = document.getElementById('reset-source-error');
const runModeBanner = document.getElementById('user-run-mode-banner');
const maskedApiKeyPlaceholder = '__CONFIGURED_API_KEY__';
const authSessionHeaderName = 'X-Market-News-Session';
const authSessionQueryName = 'auth_session';
const authSessionStorageKey = 'marketNewsAuthSessionToken';
const initialAuthSessionToken = String(renderedSessionId || '').trim();
if (initialAuthSessionToken) {
  try { window.sessionStorage.setItem(authSessionStorageKey, initialAuthSessionToken); } catch (error) {}
}

function activeAuthSessionToken() {
  if (typeof workspaceCookieLogin !== 'undefined' && workspaceCookieLogin) return '';
  if (initialAuthSessionToken) return initialAuthSessionToken;
  try {
    return String(window.sessionStorage.getItem(authSessionStorageKey) || '').trim();
  } catch (error) {
    return '';
  }
}

function urlWithAuthSession(urlValue) {
  const token = activeAuthSessionToken();
  if (!token) return urlValue;
  try {
    const url = new URL(urlValue, window.location.href);
    if (url.origin !== window.location.origin) return urlValue;
    url.searchParams.set(authSessionQueryName, token);
    return url.toString();
  } catch (error) {
    return urlValue;
  }
}

(function preserveAuthSessionInTabUrl() {
  const token = activeAuthSessionToken();
  if (!token || !window.history || !window.history.replaceState) return;
  try {
    const url = new URL(window.location.href);
    if (url.searchParams.get(authSessionQueryName) === token) return;
    url.searchParams.set(authSessionQueryName, token);
    window.history.replaceState(window.history.state, document.title, url.toString());
  } catch (error) {}
})();

(function patchAuthSessionFetch() {
  if (window.__marketNewsAuthSessionFetchPatched) return;
  window.__marketNewsAuthSessionFetchPatched = true;
  const nativeFetch = window.fetch.bind(window);
  window.fetch = function marketNewsAuthFetch(input, init) {
    const token = activeAuthSessionToken();
    const account = typeof renderedUserId === 'string' ? renderedUserId : '';
    if (!token && !account) return nativeFetch(input, init);
    try {
      const requestUrl = input instanceof Request ? input.url : input;
      const resolvedUrl = new URL(requestUrl, window.location.href);
      if (resolvedUrl.origin !== window.location.origin) return nativeFetch(input, init);
    } catch (error) {
      return nativeFetch(input, init);
    }
    const nextInit = init ? { ...init } : {};
    const baseHeaders = nextInit.headers || (input instanceof Request ? input.headers : undefined);
    const headers = new Headers(baseHeaders || {});
    if (token && !headers.has(authSessionHeaderName)) headers.set(authSessionHeaderName, token);
    if (account) headers.set('X-Workspace-Account', encodeURIComponent(account));
    nextInit.headers = headers;
    return nativeFetch(input, nextInit);
  };
})();

// 任务管理里「查看 NPS 归因」：带上本标签页的登录令牌跳到那次分析
document.addEventListener('click', (event) => {
  const link = event.target && event.target.closest ? event.target.closest('a.task-anomaly-link') : null;
  if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
  event.preventDefault();
  event.stopPropagation();
  window.location.href = urlWithAuthSession(link.href);
}, true);

if (logoutLink) {
  logoutLink.href = urlWithAuthSession(logoutLink.href);
}



let userConfigReloadingForSync = false;
let activeMappingCountryCode = currentCountryCode || '';
const lastRunSuccessTimeKey = 'marketNewsCrawlerUserLastRunSuccessTime';
const userLanguageStorageKey = 'marketNewsCrawlerUserLanguage';
const sessionAddedBrandsKey = `marketNewsCrawlerUserAddedBrands:v2:${currentCountryCode}`;
const sessionExtraMappingKey = `marketNewsCrawlerUserExtraMappings:${currentCountryCode}`;
const apiUserStorageSuffix = String(currentUserStorageKey || 'User').trim().toLowerCase() || 'user';
const apiTestSuccessCacheKey = `marketNewsCrawlerUserApiTestSuccessV1:${apiUserStorageSuffix}`;
const testedModelsStorageKey = `marketNewsCrawlerUserTestedModelsV2:${apiUserStorageSuffix}`;
const apiTestSuccessCacheVersion = 2;
let latestSummaryFilename = '';
let latestSummaryExcelUrl = '';
let latestSummaryHtml = '';
let latestSummaryText = '';

async function verifyRenderedAuthSession() {
  try {
    const response = await fetch('/api/auth/me', { cache: 'no-store', headers: { 'Accept': 'application/json' } });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok) {
      window.__marketNewsAuthSessionLost = true;
      return;
    }
    const liveUserId = String(payload.user_id || '').trim();
    const liveSessionId = String(payload.session_id || '').trim();
    if ((renderedUserId && liveUserId && liveUserId !== renderedUserId) || (renderedSessionId && liveSessionId && liveSessionId !== renderedSessionId)) {
      window.__marketNewsAuthSessionChanged = true;
    }
  } catch (error) {}
}

async function refreshSyncedTaskDashboard(serverVersion) {
  if (userConfigReloadingForSync) return;
  userConfigReloadingForSync = true;
  try {
    const response = await fetch(window.location.href, {
      cache: 'no-store',
      headers: { 'Accept': 'text/html' },
    });
    if (!response.ok) throw new Error('sync_failed');
    const html = await response.text();
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const nextDashboard = doc.querySelector('#user-home-section .task-dashboard');
    const currentDashboard = document.querySelector('#user-home-section .task-dashboard');
    if (!(nextDashboard instanceof HTMLElement) || !(currentDashboard instanceof HTMLElement)) {
      throw new Error('missing_task_dashboard');
    }
    currentDashboard.replaceWith(nextDashboard);
    currentUserConfigVersion = Math.max(currentUserConfigVersion || 0, Number.parseInt(String(serverVersion || '0'), 10) || 0);
    renderDefaultBrandLogos();
    applyTranslations(document.getElementById('user-home-section') || document);
    if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView();
    document.querySelectorAll('[data-task-table-row][data-task-status="running"][data-task-job-id]').forEach((row) => {
      const jobId = String(row.dataset.taskJobId || '').trim();
      if (jobId) pollJob(jobId).catch(() => {});
    });
  } catch (error) {
    window.location.reload();
  } finally {
    window.setTimeout(() => {
      userConfigReloadingForSync = false;
    }, 300);
  }
}

async function pollCurrentUserConfigVersion() {
  if (userConfigReloadingForSync || document.hidden) return;
  try {
    const response = await fetch('/api/user/config-version', {
      cache: 'no-store',
      headers: { 'Accept': 'application/json' },
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok) return;
    const serverVersion = Number.parseInt(String(payload.config_version || '0'), 10) || 0;
    if (serverVersion > currentUserConfigVersion) {
      await refreshSyncedTaskDashboard(serverVersion);
      return;
    }
    if (!currentUserConfigVersion) {
      currentUserConfigVersion = serverVersion;
    }
  } catch (error) {
    // Sync polling is best-effort; normal page actions remain available.
  }
}

window.setInterval(pollCurrentUserConfigVersion, 8000);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) pollCurrentUserConfigVersion();
});

function syncCurrentUserConfigVersion(payload) {
  const nextVersion = Number.parseInt(String((payload && payload.config_version) || '0'), 10) || 0;
  if (nextVersion > currentUserConfigVersion) currentUserConfigVersion = nextVersion;
}
verifyRenderedAuthSession();
let latestSummaryHtmlUrl = '';

const embeddedI18n = {
  'zh-CN': {
    draftLastSavedEmpty: '最后保存：--:--:--',
    draftLastSavedAt: '最后保存：{time}',
    draftAutoSaving: '正在自动保存草稿...',
    draftAutoSaved: '自动保存草稿已完成',
    draftAutoSaveReady: '草稿会自动保存',
    draftAutoSaveFailed: '自动保存失败',
    draftUnsavedChanges: '草稿有未保存更改',
    configIncomplete: '配置尚未完成',
    running: '抓取中',
    completed: '已完成',
    failed: '失败',
    draft: '草稿',
    notStarted: '未开始',
    executing: '执行中',
    waiting: '等待中',
    inProgress: '进行中',
    crawlTaskCompleted: '抓取任务已完成！',
    taskNotFoundTitle: '任务不存在',
    taskNotFoundMessage: '这个任务不存在或已被删除，已回到任务管理。',
    partiallyCompleted: '部分完成',
    taskCompletedTitle: '任务已完成',
    taskCompletedSubtitle: '抓取已结束，可以查看和下载结果',
    taskCompletedTip: '结果文件已生成，可以直接下载资讯表和新闻总结。',
    taskFilesMissingHeadline: '任务已完成，但导出文件不可用',
    taskFilesMissingTip: "导出文件已不可用。请重新运行任务生成文件。",
    taskFailedTitle: '任务失败',
    taskFailedSubtitle: '任务没有完成，请查看原因后重试',
    taskFailedHeadline: '抓取任务未能完成',
    taskFailedTip: "查看失败原因，再选择重试方式。",
    failureReasonUnknown: '没有记录具体原因。',
    rebuildExports: '重新生成结果文件',
    rebuildExportsNote: "新闻已抓取。可直接重新生成结果文件。",
    rebuildExportsRunning: '正在重新生成资讯表和新闻总结...',
    rebuildExportsFailed: '重新生成结果文件失败。',
    copyTaskToRetry: '复制任务重新创建',
    pendingTasksBreakdown: '草稿 {drafts} · 失败 {failed}',
    modelUsageTasks: '{count} 个任务',
    invalidCustomDateRange: '开始日期不能晚于结束日期，请按 YYYY-MM-DD 填写正确的日期。',
    runningStartingTitle: '任务已创建，正在启动抓取任务',
    submittingCrawlTask: '正在提交抓取任务',
    crawlingNews: '抓取中',
    estimating: '等待估算',
    stopped: '已停止',
    timeRemaining: '剩余 {time}',
    completedWebsites: '已完成 {done}/{total} 个网站',
    recentlyCompletedUrl: '最近完成：{url}',
    recent14Days: '最近 14 日',
    helpAnnouncement: '帮助',
    openManual: '在新窗口打开',
    helpRepository: '开源仓库',
    helpCatalog: '帮助目录',
    helpTopics: '帮助主题',
    helpTaskManagementTitle: '任务管理介绍',
    helpCreateTaskTitle: '新建抓取任务',
    helpEmailNotificationTitle: '邮箱与通知',
    helpFaqTitle: '常见问题',
    helpModelManagementLead: '管理员会在创建账号时自动为您配置 Gemini 和 GPT（Azure）的 API Key，无需用户手动填写。',
    helpModelManagementNotice: '每个 API Key 都有每日调用限额，并于每天 00:00 自动刷新。点击“测试API”后，如果状态显示“已通过”，即表示该模型能够正常调用，可用于网站新闻爬取。',
    helpTokensRemainingToday: 'Token今日剩余用量',
    helpModelAutoConfigTitle: 'API Key 自动配置',
    helpModelAutoConfigCopy: "管理员创建账号时会配置 Gemini 和 Azure 的 API Key。",
    helpConfiguredModelServices: '已配置的模型服务',
    helpConfiguredModelServicesCopy: '账号默认支持 Gemini 与 GPT（Azure）。您可以在模型管理中查看可用模型，并在创建抓取任务时选择需要使用的模型。',
    helpModelDailyLimitTitle: '查看每日限额',
    helpModelDailyLimitCopy: "每个 API Key 独立计量。模型管理显示今日剩余额度，限额每天 00:00 刷新。",
    helpTokenQuotaTitle: 'Token 今日剩余用量',
    helpTokenQuotaCopy: '进度条和数值用于查看当日剩余额度；如果额度不足，可等待次日 00:00 刷新后再继续使用。',
    helpModelTestTitle: '测试 API 是否可用',
    helpModelTestCopy: "在模型管理中测试连接。任务可使用已通过测试的模型。",
    helpModelPassedTitle: '状态显示“已通过”',
    helpModelPassedCopy: '只有测试通过的模型才能稳定用于新闻筛选、摘要生成和指标判断。若未通过，请联系管理员检查 API Key 或当日额度。',
    helpTwoModels: '2 个模型',
    helpThreeModels: '3 个模型',
    helpApiStatusGuideTitle: 'API 测试状态说明',
    helpApiNotTestedCopy: '尚未执行 API 测试。请选择需要使用的模型，然后点击“测试API”检查连接。',
    helpApiTestingTitle: '测试中...',
    helpApiTestingCopy: '系统正在验证 API Key 和模型连接，请稍候，不要重复点击测试按钮。',
    helpApiPassedCopy: 'API 调用正常，该模型可以用于网站新闻爬取、新闻筛选、摘要生成和指标判断。',
    helpApiFailedTitle: '测试失败',
    helpApiFailedCopy: "检查 API Key、额度和网络连接。",
    helpCustomModelsTitle: '添加自定义 AI 模型',
    helpCustomModelsCopy: "填入 API Key、URL 和模型名，保存后测试。",
    helpOneModel: '1 个模型',
    helpDefaultCountrySitesTitle: '各国家已预设抓取网址',
    helpDefaultCountrySitesCopy: "在网址管理中选择国家，查看默认网址。",
    helpCrawlFromManagedSitesTitle: '抓取任务会使用列表中的网址',
    helpCrawlFromManagedSitesCopy: "任务优先搜索所选国家的网址列表。",
    helpCustomizeCountrySitesTitle: '按需求自定义各国网址',
    helpCustomizeCountrySitesCopy: "可按国家新增、编辑或删除网址。",
    helpWebsiteInputPlaceholder: '可以输入单个网址或多个网址；输入多个网址时，请使用逗号或换行分隔。',
    helpAddedBrandsAppearHere: '添加的品牌将显示在这里',
    addWebsiteWithPlus: '+ 添加网址',
    searchWebsite: '搜索网址或描述',
    helpRestoreSaveTitle: '恢复默认与保存设置',
    helpRestoreSaveCopy: '恢复默认只作用于当前打开的国家；自定义修改则需要点击“保存设置”后才会正式保存并生效。',
    helpRestoreCurrentCountryTitle: '仅恢复当前国家',
    helpRestoreCurrentCountryCopy: "仅恢复当前国家的网址。",
    helpSaveToApplyTitle: '保存后正式生效',
    helpSaveToApplyCopy: "保存后，变更用于后续任务。",
    helpLatestAnnouncementsTitle: '最新公告',
    helpFillModelName: '填写任务名称',
    helpFillCountryRegion: '选择国家/地区',
    helpFillTimeRange: '选择时间范围',
    helpScheduledTaskOptional: '定时任务（可选）',
    helpAiModelSelection: 'AI模型选择',
    helpCustomBrandMetrics: '自定义品牌',
    helpConfigureMappingIndicators: '配置映射指标（可选）',
    helpConfirmAndCreateTask: '确认并创建任务',
    taskName: '任务名称',
    countryRegion: '国家 / 地区',
    countryRegionCompact: '国家/地区',
    crawlRange: '抓取范围',
    actions: '操作',
    openAnomalyRun: '查看 NPS 归因 ›',
    websiteUrl: '网址',
    websiteDescription: '网站描述',
    resultLibraryTitle: '成果档案库',
    resultLibrarySubtitle: '集中查看已完成任务的结果文件',
    resultLibrarySearchPlaceholder: '搜索任务名称、国家、AI 模型...',
    resultLibrarySearchAria: '搜索结果文件',
    resultLibraryAiModel: '所用 AI 模型',
    selectedBrands: '选择品牌',
    resultLibraryEmpty: '暂无已完成任务结果文件',
    resultLibraryTotal: '共 {count} 条任务',
    download: '下载',
    copyTemplate: '复制模板',
    helpCreateVideoTitle: '新建抓取任务快速介绍',
    helpCreateVideoText: '观看讲解视频，了解如何新建抓取任务、选择 AI 模型；NPS 归因等其他操作也在说明书里。',
    helpStartWatching: '开始观看',
    helpViewTextTutorial: '查看文字教程',
    helpTaskNameStepCopy: "任务名用于草稿、任务列表和结果文件，可加国家或时间范围区分。",
    helpTaskNameShotCopy: '请输入任务名称，任务名称会同步到草稿、任务列表和结果文件，建议包含国家 / 地区、平台或时间范围，方便后续区分。',
    helpCountryStepCopy: "国家决定默认网址、品牌和映射指标。",
    helpSelectCrawlCountryPlaceholder: '请选择需要抓取新闻的国家 / 地区',
    helpTimeRangeStepCopy: '选择最近 24 小时、最近 3 天、近 7 天等固定时间窗口，或自定义日期范围，用于限定本次新闻抓取的时间范围。',
    helpScheduleStepCopy: '如需周期执行，可启用定时任务，设置执行频率、时间及通知邮箱。系统将自动执行抓取，并在每次完成后发送邮件通知。',
    helpScheduleShotCopy: '设置任务自动执行计划（可选）',
    helpAiModelStepCopy: "先在「模型管理」中测试，再选择已通过测试的模型。",
    helpPresetStepCopy: "预设会加载对应的品牌和指标映射。",
    helpPresetShotCopy: '选择一个预设配置',
    helpBrandsStepCopy1: "默认品牌随国家加载。抓取范围以勾选项为准。",
    helpBrandsStepCopy2: "多个品牌可用换行、逗号或分号分隔。",
    helpBrandsStepCopy3: "系统会核对品牌与所选国家。重置会清空输入和已添加的品牌。",
    helpAddBrandShotCopy: '输入品牌信息，点击“添加品牌”快速创建',
    helpBrandTextareaPlaceholder: '每行一个新品牌，例如',
    helpMappingStepCopy: "映射规则决定新闻归入哪些指标。",
    helpMappingShotCopy: '维护一级指标、二级指标和批量导入模板，抓取任务会沿用这里的映射规则。',
    helpConfirmStepCopy: "创建后立即抓取。",
    helpConfirmShotCopy: '请确认以下配置信息，确认无误后创建任务',
    helpEmailNotificationManagement: '邮件通知管理',
    timeRange: '时间范围',
    last24Hours: '最近24小时',
    last3Days: '最近3天',
    last7Days: '最近7天',
    last30Days: '最近30天',
    last60Days: '最近60天',
    last90Days: '最近90天',
    last180Days: '最近180天',
    last360Days: '最近360天',
    custom: '自定义',
    customTimeRange: '自定义时间范围',
    startDate: '开始日期',
    endDate: '结束日期',
    executionFrequency: '执行频率',
    selectExecutionFrequency: '请选择执行频率',
    executionTime: '执行时间',
    executionTimePlaceholder: '请输入执行时间，例如 09:00',
    inputEmail: '输入邮箱',
    scheduleEmailPlaceholder: '请填写邮箱，任务执行完成后将通过邮件通知您',
    testAi: '测试 AI',
    waitingTest: '等待测试',
    addBrandOptional: '添加品牌（可选）',
    brandName: '品牌名称',
    addBrandWithPlus: '+ 添加品牌',
    selectPresetConfig: '选择预设配置',
    selectPreset: '选择预设',
    selectPresetHint: '选择一个预设配置',
    presetBadge: '预设',
    presetEcommerceNps: '电商NPS（默认）',
    presetEcommerceNpsDesc: '用于电商平台 NPS 相关品牌与指标监测',
    presetEcommerceBht: '电商BHT',
    presetEcommerceBhtDesc: '用于电商 BHT 相关品牌与指标监测',
    presetWorldFirst: 'WorldFirst',
    presetWorldFirstDesc: '用于 WorldFirst 相关品牌与指标监测',
    newBrand: '新增品牌',
    noNewBrands: '暂无新增品牌',
    noAddedBrand: '暂无新增品牌',
    addedBrandEmptyHint: '添加的品牌将显示在这里',
    newsMappingConfig: '新闻映射情况配置',
    taskNameColon: '任务名称:',
    unnamedTask: '未命名任务',
    countryRegionColon: '国家 / 地区:',
    pleaseSelectCountryRegion: '请先选择国家 / 地区',
    timeRangeColon: '时间范围:',
    pleaseSelectTimeRange: '请先选择时间范围',
    languageColon: '语言:',
    edit: '编辑',
    brandAndMetrics: '品牌与指标',
    selectedBrandsColon: '已选品牌:',
    pleaseSelectBrand: '请先选择品牌',
    newBrandsColon: '新增品牌:',
    pleaseAddNewBrand: '未添加（可选）',
    pleaseAddBrand: '未添加（可选）',
    mappingIndicatorsColon: '映射指标:',
    defaultMappingConfig: '默认映射配置',
    mappingNotConfigured: '暂无映射配置',
    mappingLoadedCount: '已加载 {count} 个映射指标',
    customMappingLoadedCount: '新映射配置：{count} 个指标',
    selectedModelColon: '已选模型:',
    pleaseConfigureModel: '请先配置模型',
    testResultColon: '测试结果:',
    mappingIndicatorManagement: '映射指标管理',
    helpTaskBreadcrumb: '帮助中心 / 任务管理介绍',
    helpTaskManagementLead: '了解任务列表各项信息及操作功能，帮助您更高效地管理新闻抓取任务。',
    helpTaskTableInfo: '任务信息 ↕',
    helpTaskTableScope: '监测范围 ↕',
    helpTaskTablePlatforms: '平台与品牌 ↕',
    helpTaskTableProgress: '进度 / 状态 ↕',
    helpTaskTableCreatedAt: '创建时间 ↕',
    helpTaskTableActions: '操作',
    helpPreviewTaskName: '日本电商新闻抓取',
    helpPreviewTaskDesc: '监测日本电商平台与品牌新闻',
    helpPreviewTaskScope: '日本',
    helpPreviewRecentDays: '最近7天',
    helpPreviewRecentDaysCompleted: '最近7天 · 已完成',
    brandQuantity: '品牌数量',
    helpPreviewTaskTotal: '共 1 条任务',
    helpActionButtonGuideTitle: '操作按钮功能说明',
    helpViewTaskDetailsTitle: '查看任务详情',
    helpViewTaskDetailsCopy: "草稿打开配置页。运行中或已结束的任务打开详情页。",
    helpDownloadTaskResultsTitle: '下载抓取结果',
    helpDownloadTaskResultsCopy: "同时下载资讯表 Excel 和新闻总结 Word。",
    helpCopyTaskConfigCopy: "沿用当前配置，生成可编辑的草稿。",
    helpDeleteTaskFullCopy: "永久删除任务记录、配置和已生成文件。",
    helpUpdatedDate: '更新时间：2026-08-03',
    helpPagePurposeTitle: '页面作用',
    helpPagePurposeCopy: '在「任务管理」页面，您可以查看所有抓取任务的执行状态、结果、进度与操作记录，便于跟踪和管理抓取工作。',
    helpMainAreasTitle: '页面主要区域',
    helpTaskListTitle: '查看任务列表',
    helpTaskListCopy: '查看抓取中、已完成、草稿等不同状态下的任务。',
    helpSearchFilterTitle: '搜索与筛选',
    helpSearchFilterCopy: '可按任务名称、国家或品牌搜索，快速定位目标任务。',
    helpTaskActionsTitle: '任务操作',
    helpTaskActionsCopy: '查看详情、复制任务、删除任务等，高效管理任务。',
    helpTaskStatusTitle: '任务状态说明',
    helpStatusRunning: '抓取中：任务正在执行中，可查看实时进度。',
    helpStatusCompleted: '已完成：任务已完成，可查看抓取结果及统计数据。',
    helpStatusDraft: '草稿：任务未开始，可继续编辑或再次提交。',
    helpStatusFailed: '失败：任务执行失败，可查看失败原因并重新提交。',
    helpCommonActionsTitle: '常用操作',
    helpViewResultTitle: '查看详情',
    helpViewResultCopy: '点击任务右侧的查看详情，进入目标任务配置详情页面。',
    helpDownloadResultTitle: '下载结果',
    helpDownloadResultCopy: '任务完成后，点击按钮下载资讯表和新闻总结文件。',
    helpCopyTaskTitle: '复制任务',
    helpCopyTaskCopy: '复制已有任务的设置，快速创建新任务。',
    helpDeleteTaskTitle: '删除任务',
    helpDeleteTaskCopy: '删除不需要的任务，任务记录将被清除。',
    helpPreviewDraftTask: '日本电商新闻抓取',
    helpPreviewCompletedTask: '欧洲电商新闻抓取',
    completeTaskConfigBeforeCreate: '请先补齐任务配置，再创建抓取任务。',
    gotIt: '知道了',
    selectCountryBeforeCreate: '请先选择国家 / 地区。',
    selectTimeRangeBeforeCreate: '请先选择时间范围。',
    completeCustomDateRange: '请完整填写自定义开始日期和结束日期。',
    selectAiModelPlaceholder: '请选择AI模型',
    recommendedModelBadge: '推荐',
    selectAiModelBeforeCreate: '请先选择 AI 模型。',
    missingCreateFields: '还需要填写：{fields}。',
    crawlMode: '抓取模式',
    rangeNotRecorded: '未记录',
    crawlModeColon: '抓取模式：',
    paywallModeStandard: '标准全网',
    paywallModeExclusive: '付费墙专读',
    paywallModeJapanOnly: '付费墙专读仅支持日本',
    aiModelFieldName: 'AI 模型',
    brandFieldName: '品牌',
    listSeparator: '、',
    apiTestInProgress: '{model} 正在测试中，请稍后。',
    attention: '注意！',
    aiTestWarningLead: "API 测试通过后才能创建任务。",
    aiTestWarningIntro: "多次失败时，请联系管理员。",
    aiTestWarningNetworkTitle: '网络连接异常',
    aiTestWarningNetworkText: "检查网络能否连接模型服务，再测试。",
    aiTestWarningKeyTitle: 'API Key 失效或额度不足',
    aiTestWarningKeyText: '检查 Key 状态和剩余额度。',
    aiTestWarningServiceTitle: '网站或接口临时异常',
    aiTestWarningServiceText: '稍后多试几次，仍不行可刷新或重启网站。',
    fillApiKeyAndTest: '请先为 {model} 填写 API Key 并测试连通性。',
    testApiConnectivity: '请先测试 {model} 的 API 连通性。',
    selectBrandBeforeCreate: '请至少选择一个默认品牌或新增品牌。',
    brandAddedCount: '已添加 {count} 个新增品牌',
    brandDeletedCount: '已删除 {count} 个新增品牌',
    checkingBrandsWithAi: 'AI 正在检查品牌...',
    brandAlreadyExists: '品牌已存在，无需重复添加',
    enterBrandToAdd: '请输入要添加的品牌',
    addCanceled: '已取消添加',
    aiBrandCheckFailed: 'AI 品牌检查失败',
    selectAddedBrandToDelete: '请选择要删除的新增品牌',
    cannotReadTargetTaskConfig: '无法读取目标任务配置，请刷新页面后重试。',
    copyTaskFailed: '复制任务失败',
    openTaskConfigFailed: '打开任务配置失败',
    recentDays: '最近{count}天',
    recentDaysWithStatus: '最近{count}天 · {status}',
    brandCount: '{count} 个品牌',
    taskCount: '{count}个任务',
    taskCountSummary: '共{count}个任务',
    taskRangeCount: '{count}个范围',
    scheduleTaskOptional: '定时任务（可选）（开发中）',
    scheduleTaskHint: '设置任务自动执行计划',
    emailNotificationManagement: '邮箱通知管理（开发中）',
    emailNotificationManagementHint: '任务成功或失败时，通过邮件通知指定邮箱。',
    emailNotificationOn: '已开启',
    emailNotificationOff: '已关闭',
    turnOnEmailNotification: '开启邮件通知',
    turnOffEmailNotification: '关闭邮件通知',
    emailNotificationRecipient: '邮件通知收件人',
    useScheduleEmail: '使用定时任务邮箱',
    useRegisteredEmail: '使用用户注册邮箱',
    useNewEmail: '使用新邮箱',
    newNotificationEmailPlaceholder: '填写新的通知邮箱',
    expand: '展开',
    collapse: '收起',
    batchImportMappingTemplate: '批量导入映射模板',
    noMappingTemplateSelected: '未选择文件，支持 .xlsx 映射模板',
    mappingUploadCustomConfig: '\u5f53\u524d\u4efb\u52a1\u5df2\u4e0a\u4f20\u65b0\u6620\u5c04\u914d\u7f6e',
    mappingDropMain: '将文件拖拽到此处，或',
    mappingChooseFile: '点击选择文件',
    mappingDropSub: '.xlsx，≤ 50MB',
    mappingUploadSuccess: '上传成功',
    waitingUpload: '等待上传',
    elapsedEmpty: '耗时 --:--',
    downloadTemplate: '下载模板',
    uploadTemplate: '上传模板',
    primaryMetric: '一级指标',
    questionId: '题号',
    secondaryMetric: '二级指标',
    insertPrimaryMetric: '新增一级指标',
    newPrimaryMetric: '新增一级指标',
    insertMappingIndicator: '插入映射指标',
    noSecondaryMetrics: '暂无二级指标',
    noMetricMappings: '暂无指标映射。',
    editQuestionId: '编辑题号',
    editSecondaryMetric: '编辑二级指标',
    newQuestionId: '新增题号',
    newSecondaryMetric: '新增二级指标',
    inputSecondaryMetric: '请输入二级指标内容',
    saveMappingFailed: '保存映射失败',
    mappingSaved: '映射已保存',
    addMappingFailed: '新增映射失败',
    mappingAdded: '映射已新增',
    selectedFile: '已选择：{filename}',
    uploadComplete: '处理完成',
    noNewMappingIndicators: '暂无新增指标',
    readingTemplate: '正在读取模板...',
    estimatedTime: '预计 {time}',
    parsingTemplate: '正在解析模板...',
    aiGeneratingMapping: 'AI 正在生成映射...',
    savingMapping: '正在保存映射...',
    elapsedAndRemaining: '已用时 {elapsed} · 剩余 {remaining}',
    aiProcessingMappingTemplate: 'AI 正在处理映射模板...',
    templateUploadedNoIndicators: '模板已上传，但未解析到可用指标。',
    importedMappingIndicators: '已导入 {count} 条映射指标',
    importComplete: '导入完成',
    savedIndicatorsCount: '已保存 {count} 条指标',
    uploadFailed: '上传失败',
    checkTemplateOrAiConfig: '请检查模板或 AI 配置',
    mappingModeKeyword: '仅关键词筛选，不用 AI',
    mappingModeAiKeyword: 'AI 关键词 + 指标映射',
    mappingModeAiCombined: 'AI 结合关键词与指标映射筛选',
    projectConfiguration: 'Project Configuration',
    targetSearchUrlSubtitle: '列表为空时搜索全网',
    restoreDefault: '恢复默认',
    targetWebsiteCountries: '目标网址国家',
    countryJapan: '日本',
    countryFrance: '法国',
    countryGermany: '德国',
    countrySpain: '西班牙',
    countryItaly: '意大利',
    countryUnitedKingdom: '英国',
    countryUnitedStates: '美国',
    countryBrazil: '巴西',
    countryMexico: '墨西哥',
    countryNetherlands: '荷兰',
    countryPoland: '波兰',
    countryMalaysia: '马来西亚',
    countrySingapore: '新加坡',
    countryVietnam: '越南',
    countrySouthKorea: '韩国',
    countryAustralia: '澳大利亚',
    countryTurkey: '土耳其',
    countryChina: '中国',
    countryIndonesia: '印度尼西亚',
    countryThailand: '泰国',
    countryPhilippines: '菲律宾',
    countryTargetSearchUrl: '{country}的目标搜索网址',
    url: '网址',
    urlCount: '（{count}条网址）',
    noCountryUrls: '{country}暂无任何网址',
    projectSourceInputPlaceholder: '请输入网址，如：https://www.example.com',
    projectSourceBatchPlaceholder: '可以输入单个网站或多个网站，如：https://www.example.com。输入多个网站时，用逗号或换行分隔这些网站',
    addWebsiteWithPlus: '+ 添加网址',
    searchWebsite: '搜索网址或描述',
    enterUrl: '请输入网址',
    editWebsite: '编辑网址',
    deleteWebsite: '删除网址',
    insertWebsite: '插入新网址',
    defaultSearchUrlDescription: '目标搜索网址',
    manualTargetSearchUrlDescription: '手动添加 · 目标搜索网址',
    countryTargetSearchUrlMeta: '{country} · {description}',
    currentCountry: '该国家',
    emptyUrl: '未填写网址',
    adding: '添加中...',
    processing: '处理中...',
    detectingUrl: '正在检测网址...',
    detectingBatchUrls: '正在批量检测网址...',
    validUrlRequired: '请输入有效的网址',
    duplicateUrlChange: '网址已存在，无需重复修改',
    urlUnchanged: '网址未变更',
    urlUpdatedWaiting: '网址已更新，等待匹配新网址信息',
    websiteRemovedSaveToApply: '网址已从看板移除，点击“保存设置”后生效',
    websiteDeleteFailed: '删除网址失败，请稍后重试。',
    restoreDefaultFailed: '恢复默认失败，请稍后重试。',
    defaultWebsitesRestored: '当前国家已恢复系统默认网址，点击“保存设置”后生效',
    settingsSaved: '设置已保存',
    websiteAddFailed: '添加网址失败',
    websiteAdded: '网址添加成功',
    batchAddWebsiteFailed: '批量添加网址失败',
    websiteProcessingComplete: '网址处理完成',
    failureDetails: '失败详情：{details}{more}',
    blankRowInserted: '已插入空白行，请填写网址',
    editingWebsite: '正在编辑网址',
    confirmDeleteWebsite: '确认删除该网址?',
    deleteWebsiteCopy: "点击「保存设置」后删除该网址。",
    confirmRestoreDefaultWebsites: '确认恢复默认网址?',
    restoreDefaultWebsitesCopy: "恢复当前国家的默认网址。点击「保存设置」后生效。",
    restoreSystemDefaultWebsites: '恢复系统默认网址',
    allCountriesTargetSearchUrl: '当前国家 · 目标搜索网址',
    confirmRestore: '确认恢复',
    accountManagementKicker: 'Account Management',
    accountManagementSubtitle: '查看和管理所有用户的账户信息、角色、状态及 API Key 配置。',
    refreshData: '刷新数据',
    exportExcelReport: '导出Excel报表',
    exportExcelReportDeveloping: '导出Excel报表（开发中）',
    exportingExcel: '正在导出...',
    exportExcelFailed: '导出Excel报表失败，请稍后重试。',
    userFilter: '用户筛选',
    allUsers: '全部用户',
    noMatchingUsers: '暂无匹配用户',
    department: '部门',
    systemTotalUsers: '用户总数',
    systemUsersUnit: '个用户',
    systemTotalProjects: '已完成任务数量',
    systemProjectsUnit: '个任务',
    systemTodayTokenUsage: '今日 Token 消耗',
    systemTotalTokenUsage: '总 Token 消耗',
    systemAverageProjectDuration: '平均项目耗时',
    systemTodayTokenDistribution: '今日 Token 消耗分布',
    systemTotalTokenDistribution: '总 Token 消耗分布',
    systemRecentUsageTrend: '使用趋势',
    systemTokenConsumptionTrend: '总 Token 消耗趋势',
    countrySelectionDistribution: "已完成任务 · 国家",
    completedTaskCountryCount: '已完成任务选择次数',
    timeRangeSelectionDistribution: "已完成任务 · 时间范围",
    completedTaskTimeRangeCount: '已完成任务时间范围选择次数',
    completedTaskDepartmentCount: '已完成任务部门分布',
    brandSelectionDistribution: "已完成任务 · 品牌",
    completedTaskBrandCount: '已完成任务品牌选择次数',
    contentTypeDistribution: '内容类型分布',
    successfulTranslationDocumentCount: '成功翻译文档数量',
    openEndedQuestions: '开放题回答',
    survey: '问卷',
    languagePairDistribution: '语言对分布',
    sourceToTargetLanguage: '源语言 → 目标语言',
    systemDepartmentUsageDistribution: "已完成任务 · 部门",
    systemTopUsers: '高频使用用户 Top 10',
    modelUsageRanking: '模型使用量排行',
    taskCountUnit: '任务数量（个）',
    activeUserCountUnit: '活跃用户数（个）',
    tokenUsageLegend: 'Token 消耗（Tokens）',
    consumedTokensLegend: '消耗 Tokens',
    rank: '排名',
    userEmail: '用户名',
    model: '模型',
    modelName: '模型名称',
    usageVolume: '使用量',
    modelCallCount: '模型调用次数',
    callPercentage: '调用占比',
    tokenPercentage: 'Token 占比',
    tokenConsumptionHeaderLine1: 'Token',
    tokenConsumptionHeaderLine2: '消耗',
    completedProjectCount: '已完成任务',
    tokenConsumption: '消耗 Tokens',
    medianProcessingDuration: '中位处理时长',
    timesUnit: '次',
    countLabel: '次数',
    percentage: '占比',
    unassignedDepartment: '未分配部门',
    noData: '暂无数据',
    minutesUnit: '分钟',
    systemUserSearchPlaceholder: '搜索用户名、邮箱或角色...',
    systemUserSearchAria: '搜索用户名、邮箱或角色',
    addUserWithPlus: '+ 添加用户',
    addCustomModel: '新增自定义模型',
    customModel: '自定义模型',
    adminRole: '管理员',
    powerUserRole: '高级用户',
    normalUserRole: '普通用户',
    enabledStatus: '启用',
    disabledStatus: '禁用',
    fixedAdminRoleLocked: '固定管理员不可更改',
    fixedAdminAlwaysEnabled: '固定管理员始终启用',
    expandApiKeyDetails: '展开 API Key 明细',
    emailAddressPlaceholder: '请输入邮箱地址',
    departmentPlaceholder: '请输入部门',
    apiKeyPlaceholder: '请输入 API Key',
    passwordPlaceholder: '请输入用户密码',
    passwordMinLength: '密码至少需要 6 位',
    passwordIsSet: '已设置',
    passwordNotSet: '未设置',
    passwordCellHint: '修改密码',
    newPasswordPlaceholder: '新密码（至少 6 位）',
    passwordUpdatedShort: '已更新',
    emailUpdateFailed: '邮箱更新失败',
    departmentUpdateFailed: '部门更新失败',
    passwordUpdateFailed: '密码更新失败',
    apiKeyUpdateFailed: 'API Key 更新失败',
    saving: '保存中...',
    saveSuccess: '保存成功！',
    saveFailed: '保存失败',
    saveConfigFailed: '保存配置失败',
    roleUpdateFailed: '角色更新失败',
    statusUpdateFailed: '状态更新失败',
    deleteUser: '删除用户',
    deleteUserFailed: '删除用户失败',
    confirmDeleteUser: '确认删除该用户?',
    deleteUserCopy: "账号及其数据将永久删除。",
    showPassword: '显示密码',
    hidePassword: '隐藏密码',
    previousPage: '上一页',
    nextPage: '下一页',
    save: '保存',
    confirmDeleteTask: '确认删除该任务?',
    deleteTaskCopy: "任务及相关记录将永久删除。",
    navWorkspace: '核心工作台',
    navSystemConfig: '系统配置',
    emailManagement: '邮箱管理（开发中）',
    emailManagementKicker: 'Email Management',
    emailManagementSubtitle: '配置系统邮件服务、通知场景与发送记录，确保验证码和任务提醒及时送达。',
    emailServiceConfig: '邮箱服务配置',
    emailServiceConfigSubtitle: '配置系统邮件服务，用于发送验证邮件、任务提醒等通知。',
    smtpHostPlaceholder: '例如 smtp.office365.com',
    smtpPortPlaceholder: '例如 587',
    selectEncryption: '请选择加密方式',
    noEncryption: '不加密',
    websiteEmailLabel: '网站邮箱（Outlook / Gmail / QQ / 163 / 阿里）',
    senderEmailPlaceholder: '请输入发件邮箱地址',
    emailPasswordAuthCode: '邮箱密码 / 授权码',
    emailPasswordPlaceholder: '请输入邮箱密码或应用授权码',
    testConnection: '测试连接',
    recentEmailLogs: '最近邮件发送记录',
    recentEmailLogsSubtitle: '查看最近的邮件发送状态和结果。',
    time: '时间',
    recipient: '收件人',
    scene: '场景',
    emailSubject: '邮件主题',
    emailContent: '邮件内容',
    loadingEmailLogs: '正在加载邮件发送记录...',
    emailLogCount: '共 {count} 条',
    noEmailLogs: '暂无邮件发送记录',
    emailLogsUnavailable: '邮件发送记录暂时无法加载',
    loadEmailLogsFailed: '加载邮件发送记录失败',
    viewDetails: '查看详情',
    sendSuccess: '发送成功',
    sendFailed: '发送失败',
    sending: '发送中',
    taskCompletedEmailScene: '任务完成通知',
    scheduledTaskEmailScene: '定时任务执行通知',
    taskFailedEmailScene: '任务失败通知',
    smtpTestScene: 'smtp_test',
    emailSendDetail: '邮件发送详情',
    basicInfo: '基本信息',
    emailMetadataTitle: '邮件信息',
    emailRecipientTitle: '收件人',
    emailSourceTitle: '邮箱来源',
    smtpProviderTitle: 'SMTP 服务',
    emailTemplateTitle: '使用模板',
    emailSubjectTitle: '邮件标题',
    emailContentPreview: '邮件内容（预览）',
    usedNotificationTemplate: '使用的通知模板',
    templateName: '模板名称',
    templateVersion: '模板版本',
    languageLabel: '语言',
    smtpProvider: '邮件服务',
    failureReason: '失败原因',
    errorCode: '错误代码',
    detailedError: '详细错误信息',
    resendEmail: '重新发送',
    viewTemplate: '查看模板',
    historicalEmailBodyMissing: '该历史记录未保存最终邮件正文，无法展示与实际收到邮件完全一致的内容。',
    emailResent: '邮件已重新发送',
    emailProviderDetected: '已识别邮箱服务商：{provider}',
    unsupportedEmailProvider: '暂不支持该邮箱服务，请使用 Microsoft 365、Gmail、QQ邮箱、网易163邮箱或阿里企业邮箱。',
    'This email service is not supported yet. Please use Microsoft 365, Gmail, QQ Mail, NetEase 163 Mail, or Aliyun Enterprise Mail.': '暂不支持该邮箱服务，请使用 Microsoft 365、Gmail、QQ邮箱、网易163邮箱或阿里企业邮箱。',
    savingEmailConfig: '正在写入邮箱服务配置',
    emailServiceConfigUpdated: '邮箱服务配置已更新',
    connectingSmtp: '正在连接 SMTP 服务并发送测试邮件',
    sendTestEmailFailed: '发送测试邮件失败',
    emailAuthCodeInvalid: '授权码错误，请重新填写。',
    emailConnectionFailedCheckPassword: '邮箱连接失败，请检查邮箱密码/授权码是否正确。',
    emailPasswordMissing: '邮件服务未配置密码/授权码。',
    remoteHostClosedConnectionError: '{code} 远程主机强迫关闭了一个现有的连接。',
    emailConnectionTimeoutError: '邮箱连接超时，请检查网络、SMTP 地址和端口。',
    emailSslCertificateError: '邮箱 SSL/TLS 连接失败，请检查加密方式、端口或证书配置。',
    emailDnsLookupError: '无法解析邮箱服务器地址，请检查 SMTP 服务器地址。',
    emailConnectionRefusedError: '邮箱服务器拒绝连接，请检查 SMTP 地址、端口和加密方式。',
    emailSmtpHostMissing: '邮件服务未配置 SMTP 服务器。',
    emailSmtpPortInvalid: 'SMTP 端口必须是数字。',
    connectionSuccess: '连接成功！',
    connectionFailed: '连接失败',
    testEmailSent: '测试邮件已发送',
    notificationTemplateKicker: 'Notification Template',
    notificationTemplateSubtitle: '管理验证码、任务完成与定时任务邮件的展示内容，统一系统通知口径。',
    taskCompleteTemplate: '任务完成通知',
    taskCompleteTemplateDesc: '任务抓取完成后发送的通知邮件',
    scheduledTaskTemplate: '定时任务执行通知',
    scheduledTaskTemplateDesc: '定时任务执行完成后发送的通知邮件',
    taskFailedTemplate: '任务失败通知',
    taskFailedTemplateDesc: '任务执行失败时发送的通知邮件',
    templateContent: '模板内容',
    emailSubject: '邮件主题',
    emailBody: '邮件内容',
    textStyle: '文本样式',
    bodyText: '正文',
    heading1: '标题1',
    heading2: '标题2',
    subheading: '小标题',
    bold: '加粗',
    italic: '斜体',
    underline: '下划线',
    fontColor: '字体颜色',
    defaultBlack: '默认黑色',
    gray: '灰色',
    brandYellow: '品牌黄色',
    successGreen: '成功绿色',
    errorRed: '错误红色',
    alignLeft: '左对齐',
    alignCenter: '居中',
    alignRight: '右对齐',
    unorderedList: '无序列表',
    orderedList: '有序列表',
    variableGuide: '变量说明',
    emailVariableColumnChinese: '中文变量',
    emailVariableColumnEnglish: '英文变量',
    emailVariableColumnCommon: '通用变量',
    variableUsername: '用户名',
    emailVariableUsername: '用户名',
    emailVariableTaskName: '任务名称',
    emailVariableTaskNameCn: '任务名称（中文）',
    emailVariableTaskNameEn: '任务名称（英文）',
    emailVariableDownloadLink: '下载链接',
    emailVariableDownloadLinkCn: '下载链接（中文）',
    emailVariableDownloadLinkEn: '下载链接（英文）',
    emailVariableBrandCount: '品牌数量',
    emailVariableTargetBrandList: '目标品牌列表',
    emailVariableNewsCount: '新闻数量',
    emailVariableCountry: '国家',
    emailVariableCountryCn: '国家（中文）',
    emailVariableCountryEn: '国家（英文）',
    emailVariableCompletionDate: '完成日期',
    emailVariableCompletionTime: '完成时间',
    emailVariableCrawlDateRange: '抓取时间范围',
    emailVariableCrawlDateRangeCn: '抓取时间范围（中文）',
    emailVariableCrawlDateRangeEn: '抓取时间范围（英文）',
    emailVariableScheduleInfo: '定时任务信息',
    emailVariableScheduleInfoCn: '定时任务信息（中文）',
    emailVariableScheduleInfoEn: '定时任务信息（英文）',
    emailVariableScheduleTaskLink: '定时任务链接',
    emailVariableStatusCn: '任务状态（中文）',
    emailVariableStatusEn: '任务状态（英文）',
    emailVariableErrorMessageCn: '错误信息（中文）',
    emailVariableErrorMessageEn: '错误信息（英文）',
    emailVariableFailureDetailLink: '任务失败详情链接',
    downloadLink: '下载链接',
    targetBrandList: '目标品牌列表',
    newsCount: '新闻数量',
    completionDate: '完成日期',
    completionTime: '完成时间',
    crawlDateRange: '抓取时间范围',
    scheduleInfo: '定时任务信息',
    scheduleTaskLink: '定时任务链接',
    failureDetailLink: '任务失败详情链接',
    emailPreview: '邮件预览',
    sendTestEmail: '发送测试邮件',
    testEmailRecipientPlaceholder: '请输入测试邮箱地址',
    sendPreviewToRecipient: '将发送预览内容到指定邮箱',
    reset: '重置',
    saveTemplate: '保存模板',
    templateSaved: '模板保存成功',
    templateResetToDefault: '已重置为默认模板，点击保存模板后生效',
    unsavedTemplateChanges: '未保存修改',
    unsavedTemplateChangesCopy: '当前模板存在未保存修改，是否保存？',
    saveAndSwitch: '保存并切换',
    discardChanges: '不保存',
    savingTemplate: '正在保存模板...',
    saveTemplateFailed: '保存模板失败',
    sendingTemplateTestEmail: '正在发送模板测试邮件...',
    sendTemplateTestEmailFailed: '发送模板测试邮件失败',
    templateTestEmailSent: '模板测试邮件已发送',
    emailPreviewSubjectPrefix: '主题：',
    viewTaskResult: '查看任务结果',
    delete: '删除',
    confirmDelete: '确认删除',
    confirmDeleteMappingIndicator: '确认删除该映射指标?',
    deleteMappingIndicatorCopy: '删除后，该映射指标将不再参与后续新闻抓取任务。',
    missingDeleteQuestionId: '缺少要删除的题号或二级指标。',
    deleteMappingFailed: '删除映射指标失败，请稍后重试。',
    mappingDeleted: '映射指标已删除',
    tokenUsage: 'Token消耗',
    tokenTotalUsage: 'Token总消耗',
    tokenDailyUsage: 'Token今日消耗',
    tokenDailyLimit: 'Token每日限额',
    tokenDailyRemaining: 'Token今日剩余用量',
  },
  'en-US': {
    '工作台导航': 'Workspace Navigation',
    '页面导航': 'Page Navigation',
    running: 'Running',
    completed: 'Completed',
    failed: 'Failed',
    draft: 'Draft',
    notStarted: 'Not Started',
    executing: 'Executing',
    waiting: 'Waiting',
    inProgress: 'In Progress',
    crawlTaskCompleted: 'Crawl Task Completed',
    taskNotFoundTitle: 'Task Not Found',
    taskNotFoundMessage: 'This task does not exist or has been deleted. You are back in Task Management.',
    partiallyCompleted: 'Partially Completed',
    taskCompletedTitle: 'Task Completed',
    taskCompletedSubtitle: 'The crawl has finished. Results are ready to view and download.',
    taskCompletedTip: 'Result files are ready. You can download the briefing table and news summary.',
    taskFilesMissingHeadline: 'Task completed, but export files are unavailable',
    taskFilesMissingTip: "Export files are unavailable. Run the task again to generate them.",
    taskFailedTitle: 'Task Failed',
    taskFailedSubtitle: 'The task did not finish. Check the reason and try again.',
    taskFailedHeadline: 'The crawl task could not finish',
    taskFailedTip: "Check the failure reason before choosing how to retry.",
    failureReasonUnknown: 'No specific reason was recorded.',
    rebuildExports: 'Rebuild result files',
    rebuildExportsNote: "News collection finished. You can rebuild the result files.",
    rebuildExportsRunning: 'Rebuilding the briefing table and news summary...',
    rebuildExportsFailed: 'Rebuilding the result files failed.',
    copyTaskToRetry: 'Copy task to create again',
    pendingTasksBreakdown: '{drafts} drafts · {failed} failed',
    modelUsageTasks: '{count} tasks',
    invalidCustomDateRange: 'The start date cannot be later than the end date. Please enter valid dates as YYYY-MM-DD.',
    runningStartingTitle: 'Task created. Starting crawl task',
    submittingCrawlTask: 'Submitting crawl task',
    crawlingNews: 'Crawling',
    estimating: 'Estimating',
    stopped: 'Stopped',
    timeRemaining: '{time} remaining',
    completedWebsites: 'Completed {done}/{total} websites',
    recentlyCompletedUrl: 'Recently completed: {url}',
    recent14Days: 'Recent 14 Days',
    '欢迎回来': 'Welcome back',
    '新建抓取任务': 'Create Task',
    '+ 新建抓取任务': '+ Create Task',
    '正在抓取任务': 'Running Tasks',
    '已完成任务': 'Completed Tasks',
    '累计抓取新闻': 'Total News Crawled',
    '全部任务': 'All Tasks',
    '抓取中': 'Running',
    '已完成': 'Completed',
    '失败': 'Failed',
    '草稿': 'Draft',
    '任务管理': 'Task Management',
    helpAnnouncement: 'Help',
    openManual: 'Open in new window',
    helpRepository: 'Open-source repo',
    helpCatalog: 'Help Catalog',
    helpTopics: 'Help Topics',
    helpTaskManagementTitle: 'Task Management Intro',
    helpCreateTaskTitle: 'Create Crawl Task',
    helpEmailNotificationTitle: 'Email and Notifications',
    helpFaqTitle: 'FAQ',
    helpModelManagementLead: 'When your account is created, the administrator automatically configures Gemini and GPT (Azure) API keys for you. No manual setup is required.',
    helpModelManagementNotice: 'Each API key has a daily usage limit that refreshes automatically at 00:00 every day. After clicking “Test API”, a “Passed” status means the model can be called normally and used for website news crawling.',
    helpTokensRemainingToday: 'Tokens remaining today',
    helpModelAutoConfigTitle: 'Automatic API Key setup',
    helpModelAutoConfigCopy: "An administrator configures Gemini and Azure API keys when creating the account.",
    helpConfiguredModelServices: 'Configured model services',
    helpConfiguredModelServicesCopy: 'Your account supports Gemini and GPT (Azure) by default. View available models in Model Management and select one when creating a crawl task.',
    helpModelDailyLimitTitle: 'Check the daily limit',
    helpModelDailyLimitCopy: "Each API key has its own quota. Check the remaining quota in Model Management. Limits reset at midnight.",
    helpTokenQuotaTitle: 'Tokens remaining today',
    helpTokenQuotaCopy: 'The bar and value show the remaining daily quota. If the quota is exhausted, wait until it refreshes at 00:00 the next day.',
    helpModelTestTitle: 'Test API availability',
    helpModelTestCopy: "Test the connection in Model Management. Tasks can use models that pass the test.",
    helpModelPassedTitle: 'Status: “Passed”',
    helpModelPassedCopy: 'Only a model that passes the test can be used reliably for news filtering, summary generation, and metric assessment. If it fails, contact the administrator to check the API key or daily quota.',
    helpTwoModels: '2 models',
    helpThreeModels: '3 models',
    helpApiStatusGuideTitle: 'API test status guide',
    helpApiNotTestedCopy: 'The API has not been tested. Select the model you want to use, then click “Test API” to check the connection.',
    helpApiTestingTitle: 'Testing...',
    helpApiTestingCopy: 'The system is validating the API key and model connection. Please wait and do not click the test button repeatedly.',
    helpApiPassedCopy: 'The API is working normally. This model can be used for website news crawling, filtering, summary generation, and metric assessment.',
    helpApiFailedTitle: 'Test failed',
    helpApiFailedCopy: "Check the API key, quota, and connection.",
    helpCustomModelsTitle: 'Add custom AI models',
    helpCustomModelsCopy: "Enter the API key, URL, and model name. Save and test the connection.",
    helpOneModel: '1 model',
    helpDefaultCountrySitesTitle: 'Default crawl websites by country',
    helpDefaultCountrySitesCopy: "Choose a country in Website Management to see its default sites.",
    helpCrawlFromManagedSitesTitle: 'Crawl tasks use websites in this list',
    helpCrawlFromManagedSitesCopy: "Tasks prioritize sites listed for the selected country.",
    helpCustomizeCountrySitesTitle: 'Customize websites for each country',
    helpCustomizeCountrySitesCopy: "Add, edit, or remove URLs by country.",
    helpWebsiteInputPlaceholder: 'Enter one or multiple websites. Separate multiple websites with commas or line breaks.',
    helpAddedBrandsAppearHere: 'Added brands will appear here',
    helpRestoreSaveTitle: 'Restore defaults and save settings',
    helpRestoreSaveCopy: 'Restore Default applies only to the country currently open. Custom changes are saved and activated only after you click “Save Settings”.',
    helpRestoreCurrentCountryTitle: 'Restore the current country only',
    helpRestoreCurrentCountryCopy: "Restores sites for the current country.",
    helpSaveToApplyTitle: 'Changes apply after saving',
    helpSaveToApplyCopy: "Saved changes apply to future tasks.",
    helpLatestAnnouncementsTitle: 'Latest Announcements',
    helpFillModelName: 'Fill Task Name',
    helpFillCountryRegion: 'Select Country/Region',
    helpFillTimeRange: 'Select Time Range',
    helpScheduledTaskOptional: 'Scheduled Task (Optional)',
    tokenUsage: 'Token Usage',
    tokenTotalUsage: 'Total Token Usage',
    tokenDailyUsage: 'Daily Token Usage',
    tokenDailyLimit: 'Daily Token Limit',
    tokenDailyRemaining: 'Daily Token Remaining',
    department: 'Department',
    systemTotalUsers: 'Total Users',
    systemUsersUnit: 'users',
    systemTotalProjects: 'Completed Tasks',
    systemProjectsUnit: 'tasks',
    systemTodayTokenUsage: 'Today Token Usage',
    systemTotalTokenUsage: 'Total Token Usage',
    systemAverageProjectDuration: 'Average Project Duration',
    systemTodayTokenDistribution: 'Today Token Distribution',
    systemTotalTokenDistribution: 'Total Token Distribution',
    systemRecentUsageTrend: 'Usage Trend',
    systemTokenConsumptionTrend: 'Total Token Consumption Trend',
    countrySelectionDistribution: "Completed tasks by country",
    completedTaskCountryCount: 'Completed task selections',
    timeRangeSelectionDistribution: "Completed tasks by date range",
    completedTaskTimeRangeCount: 'Completed task time range selections',
    completedTaskDepartmentCount: 'Completed task department distribution',
    brandSelectionDistribution: "Completed tasks by brand",
    completedTaskBrandCount: 'Completed task brand selections',
    contentTypeDistribution: 'Content Type Distribution',
    successfulTranslationDocumentCount: 'Successful translated documents',
    openEndedQuestions: 'Open-ended answers',
    survey: 'Survey',
    languagePairDistribution: 'Language Pair Distribution',
    sourceToTargetLanguage: 'Source language → Target language',
    systemDepartmentUsageDistribution: "Completed tasks by department",
    systemTopUsers: 'Frequent Users Top 10',
    modelUsageRanking: 'Model Usage Ranking',
    taskCountUnit: 'Tasks',
    activeUserCountUnit: 'Active Users',
    tokenUsageLegend: 'Token Usage',
    consumedTokensLegend: 'Consumed Tokens',
    rank: 'Rank',
    userEmail: 'Username',
    model: 'Model',
    modelName: 'Model Name',
    usageVolume: 'Usage',
    modelCallCount: 'Model Calls',
    callPercentage: 'Call Share',
    tokenPercentage: 'Token Share',
    tokenConsumptionHeaderLine1: 'Token',
    tokenConsumptionHeaderLine2: 'Consumption',
    completedProjectCount: 'Completed Tasks',
    tokenConsumption: 'Token Consumption',
    medianProcessingDuration: 'Median\u00a0Processing Duration',
    timesUnit: 'times',
    countLabel: 'Count',
    percentage: 'Percentage',
    unassignedDepartment: 'Unassigned',
    noData: 'No data',
    minutesUnit: 'min',
    helpAiModelSelection: 'AI Model Selection',
    helpCustomBrandMetrics: 'Custom Brands',
    helpConfigureMappingIndicators: 'Configure Mapping Indicators (Optional)',
    helpConfirmAndCreateTask: 'Confirm and Create Task',
    taskName: 'Task Name',
    countryRegion: 'Country / Region',
    countryRegionCompact: 'Country',
    crawlRange: 'Crawl Range',
    actions: 'Actions',
    openAnomalyRun: 'Open NPS attribution ›',
    websiteUrl: 'URL',
    websiteDescription: 'Website description',
    resultLibraryTitle: 'Deliverables Archive',
    resultLibrarySubtitle: 'View result files from completed tasks in one place',
    resultLibrarySearchPlaceholder: 'Search task name, country, AI model...',
    resultLibrarySearchAria: 'Search result files',
    resultLibraryAiModel: 'AI Model Used',
    selectedBrands: 'Selected Brands',
    resultLibraryEmpty: 'No completed task result files yet',
    resultLibraryTotal: '{count} tasks total',
    download: 'Download',
    copyTemplate: 'Copy Template',
    helpCreateVideoTitle: 'Create Crawl Task Quick Intro',
    helpCreateVideoText: 'Watch a walkthrough (in Chinese) on creating a crawl task and choosing an AI model. The manual also covers NPS attribution and other features.',
    helpStartWatching: 'Start Watching',
    helpViewTextTutorial: 'View Text Tutorial',
    helpTaskNameStepCopy: "The name appears on drafts, the task list, and result files. Add the country or date range to distinguish tasks.",
    helpTaskNameShotCopy: 'Enter a task name. It will sync to drafts, task lists, and result files. Include the country / region, platform, or time range to make tasks easier to distinguish.',
    helpCountryStepCopy: "The country determines the default sites, brands, and metric mappings.",
    helpSelectCrawlCountryPlaceholder: 'Select the country / region to crawl news from',
    helpTimeRangeStepCopy: 'Choose a fixed window such as the last 24 hours, last 3 days, or last 7 days, or use a custom date range to limit this crawl.',
    helpScheduleStepCopy: 'Enable scheduled tasks when recurring execution is needed. Set the frequency, time, and notification email; the system will run the crawl automatically and email you after each completion.',
    helpScheduleShotCopy: 'Set an automatic execution plan for this task (optional).',
    helpAiModelStepCopy: "Test the model in Model Management before choosing it for a task.",
    helpPresetStepCopy: "The preset loads its brands and metric mappings.",
    helpPresetShotCopy: 'Choose one preset configuration.',
    helpBrandsStepCopy1: "Default brands depend on the country. Searches use your selection.",
    helpBrandsStepCopy2: "Separate multiple brands with new lines, commas, or semicolons.",
    helpBrandsStepCopy3: "The site checks brands against the country. Reset clears the input and added brands.",
    helpAddBrandShotCopy: 'Enter brand information and click "Add Brand" to create it quickly.',
    helpBrandTextareaPlaceholder: 'One new brand per line, for example',
    helpMappingStepCopy: "Mapping rules determine which metrics articles are assigned to.",
    helpMappingShotCopy: 'Maintain primary metrics, secondary metrics, and batch import templates. Crawl tasks reuse these mapping rules.',
    helpConfirmStepCopy: "The search starts when you create the task.",
    helpConfirmShotCopy: 'Confirm the configuration below, then create the task.',
    helpEmailNotificationManagement: 'Email Notification Management',
    timeRange: 'Time Range',
    last24Hours: 'Last 24 Hours',
    last3Days: 'Last 3 Days',
    last7Days: 'Last 7 Days',
    last30Days: 'Last 30 Days',
    last60Days: 'Last 60 Days',
    last90Days: 'Last 90 Days',
    last180Days: 'Last 180 Days',
    last360Days: 'Last 360 Days',
    custom: 'Custom',
    customTimeRange: 'Custom Time Range',
    startDate: 'Start Date',
    endDate: 'End Date',
    executionFrequency: 'Execution Frequency',
    selectExecutionFrequency: 'Select execution frequency',
    executionTime: 'Execution Time',
    executionTimePlaceholder: 'Enter execution time, e.g. 09:00',
    inputEmail: 'Email',
    scheduleEmailPlaceholder: 'Enter an email. You will be notified after the task finishes.',
    testAi: 'Test AI',
    waitingTest: 'Waiting for Test',
    addBrandOptional: 'Add Brand (Optional)',
    brandName: 'Brand Name',
    addBrandWithPlus: '+ Add Brand',
    selectPresetConfig: 'Select preset configuration',
    selectPreset: 'Select Preset',
    selectPresetHint: 'Choose one preset configuration',
    presetBadge: 'Preset',
    presetEcommerceNps: 'E-commerce NPS (Default)',
    presetEcommerceNpsDesc: 'For e-commerce platform NPS brand and metric monitoring',
    presetEcommerceBht: 'E-commerce BHT',
    presetEcommerceBhtDesc: 'For e-commerce BHT brand and metric monitoring',
    presetWorldFirst: 'WorldFirst',
    presetWorldFirstDesc: 'For WorldFirst brand and metric monitoring',
    newBrand: 'New Brand',
    noNewBrands: 'No new brands yet',
    noAddedBrand: 'No new brands yet',
    addedBrandEmptyHint: 'Added brands will appear here',
    newsMappingConfig: 'News Mapping Configuration',
    taskNameColon: 'Task Name:',
    unnamedTask: 'Untitled Task',
    countryRegionColon: 'Country / Region:',
    pleaseSelectCountryRegion: 'Please select a country / region',
    timeRangeColon: 'Time Range:',
    pleaseSelectTimeRange: 'Please select a time range',
    languageColon: 'Language:',
    edit: 'Edit',
    brandAndMetrics: 'Brands & Metrics',
    selectedBrandsColon: 'Selected Brands:',
    pleaseSelectBrand: 'Please select brands',
    newBrandsColon: 'New Brands:',
    pleaseAddNewBrand: 'None added (optional)',
    pleaseAddBrand: 'None added (optional)',
    mappingIndicatorsColon: 'Mapping Indicators:',
    defaultMappingConfig: 'Default Mapping Config',
    mappingNotConfigured: 'No mapping config',
    mappingLoadedCount: '{count} mapping indicators loaded',
    customMappingLoadedCount: 'New mapping config: {count} indicators',
    selectedModelColon: 'Selected Model:',
    pleaseConfigureModel: 'Please configure a model',
    testResultColon: 'Test Result:',
    mappingIndicatorManagement: 'Mapping Indicator Management',
    helpTaskBreadcrumb: 'Help Center / Task Management Intro',
    helpTaskManagementLead: 'Learn the task list fields and action features so you can manage news crawling tasks more efficiently.',
    helpTaskTableInfo: 'Task Info ↕',
    helpTaskTableScope: 'Monitoring Scope ↕',
    helpTaskTablePlatforms: 'Platforms & Brands ↕',
    helpTaskTableProgress: 'Progress / Status ↕',
    helpTaskTableCreatedAt: 'Created At ↕',
    helpTaskTableActions: 'Actions',
    helpPreviewTaskName: 'Japan E-commerce News Crawl',
    helpPreviewTaskDesc: 'Monitor e-commerce platform and brand news in Japan',
    helpPreviewTaskScope: 'Japan',
    helpPreviewRecentDays: 'Last 7 Days',
    helpPreviewRecentDaysCompleted: 'Last 7 Days · Completed',
    brandQuantity: 'Brand Count',
    helpPreviewTaskTotal: '1 task total',
    helpActionButtonGuideTitle: 'Action Button Guide',
    helpViewTaskDetailsTitle: 'View Task Details',
    helpViewTaskDetailsCopy: "Drafts open in configuration. Running and finished tasks open in task details.",
    helpDownloadTaskResultsTitle: 'Download Crawl Results',
    helpDownloadTaskResultsCopy: "Downloads the briefing in Excel and the news summary in Word.",
    helpCopyTaskConfigCopy: "Creates an editable draft with the current settings.",
    helpDeleteTaskFullCopy: "Permanently deletes the task record, configuration, and generated files.",
    helpUpdatedDate: 'Updated: 2026-08-03',
    helpPagePurposeTitle: 'Page Purpose',
    helpPagePurposeCopy: "On the Task Management page, you can view every crawl task's status, results, progress, and action history, making it easier to track and manage crawler work.",
    helpMainAreasTitle: 'Main Page Areas',
    helpTaskListTitle: 'View Task List',
    helpTaskListCopy: 'View tasks in different states, including running, completed, and draft.',
    helpSearchFilterTitle: 'Search and Filter',
    helpSearchFilterCopy: 'Search by task name, country, or brand to quickly locate the target task.',
    helpTaskActionsTitle: 'Task Actions',
    helpTaskActionsCopy: 'View details, copy tasks, delete tasks, and manage work efficiently.',
    helpTaskStatusTitle: 'Task Status Guide',
    helpStatusRunning: 'Running: the task is executing, and real-time progress is available.',
    helpStatusCompleted: 'Completed: the task is finished, and results and statistics are available.',
    helpStatusDraft: 'Draft: the task has not started yet and can still be edited or submitted.',
    helpStatusFailed: 'Failed: the task failed. Review the reason and submit it again.',
    helpCommonActionsTitle: 'Common Actions',
    helpViewResultTitle: 'View Details',
    helpViewResultCopy: 'Click the view details action on the right side of a task to open the target task configuration details.',
    helpDownloadResultTitle: 'Download Results',
    helpDownloadResultCopy: 'After a task is complete, click the button to download the briefing table and news summary files.',
    helpCopyTaskTitle: 'Copy Task',
    helpCopyTaskCopy: "Copy an existing task's settings to quickly create a new task.",
    helpDeleteTaskTitle: 'Delete Task',
    helpDeleteTaskCopy: 'Delete tasks that are no longer needed. The task record will be removed.',
    helpPreviewDraftTask: 'Japan E-commerce News Crawl Draft',
    helpPreviewCompletedTask: 'Europe E-commerce News Crawl',
    '任务信息': 'Task Info',
    '监测范围': 'Monitoring Scope',
    '平台与品牌': 'Platforms & Brands',
    '进度 / 状态': 'Progress / Status',
    '创建时间': 'Created At',
    '操作': 'Actions',
    '模型管理': 'Model Management',
    '网址管理': 'Website Management',
    '账号管理': 'Account Management',
    '邮箱管理': 'Email Management (In Development)',
    '邮箱管理（开发中）': 'Email Management (In Development)',
    'Gemini': 'Gemini',
    'ChatGPT': 'ChatGPT',
    'DeepSeek': 'DeepSeek',
    '测试API': 'Test API',
    '测试 API': 'Test API',
    'API Key': 'API Key',
    '目标搜索网址': 'Target Search URL',
    '网站描述': 'Website Description',
    '添加网址': 'Add Website',
    '单条添加': 'Single Add',
    '批量添加': 'Batch Add',
    '保存设置': 'Save Settings',
    '用户': 'User',
    '邮箱': 'Email',
    '角色': 'Role',
    '状态': 'Status',
    'API Key配置概览': 'API Key Overview',
    '用户密码': 'User Password',
    '添加用户': 'Add User',
    '邮箱配置': 'Email Config',
    '发送测试邮件': 'Send Test Email',
    'SMTP配置': 'SMTP Config',
    'SMTP 配置': 'SMTP Config',
    '抓取范围': 'Crawl Range',
    '品牌与指标映射': 'Brand & Metric',
    '确认并创建': 'Confirm & Create',
    '通知模版': 'Notification Template',
    scheduleTaskOptional: 'Scheduled Task (Optional) (In Development)',
    scheduleTaskHint: 'Set an automatic execution plan',
    emailNotificationManagement: 'Email Notification Management (In Development)',
    emailNotificationManagementHint: 'Notify the specified email address when the task succeeds or fails.',
    emailNotificationOn: 'On',
    emailNotificationOff: 'Off',
    turnOnEmailNotification: 'Turn on email notifications',
    turnOffEmailNotification: 'Turn off email notifications',
    emailNotificationRecipient: 'Email notification recipient',
    useScheduleEmail: 'Use schedule email',
    useRegisteredEmail: 'Use account email',
    useNewEmail: 'Use new email',
    newNotificationEmailPlaceholder: 'Enter a new notification email',
    recentDays: 'Last {count} Days',
    recentDaysWithStatus: 'Last {count} Days · {status}',
    brandCount: '{count} Brands',
    taskCount: '{count} Tasks',
    taskCountSummary: '{count} tasks total',
    taskRangeCount: '{count} ranges',
    '退出登录': 'Log Out',
    '当前运行中的任务': 'Tasks currently running',
    '成功完成的任务': 'Tasks completed successfully',
    '待处理任务': 'Pending Tasks',
    '失败 / 草稿': 'Draft',
    '累计抓取新闻数量': 'Total number of crawled news items',
    '搜索任务名称、国家...': 'Search by task name or country...',
    '搜索任务名称或国家': 'Search by task name or country',
    '暂无任务。请点击“新建抓取任务”创建。': 'No tasks yet. Click "Create Task" to get started.',
    '没有找到匹配的任务。': 'No matching tasks found.',
    '返回任务管理': 'Back to Task Management',
    '← 返回任务管理': '← Back to Task Management',
    '下载任务结果': 'Download Task Results',
    '复制任务配置': 'Copy Task Config',
    '删除任务': 'Delete Task',
    '查看任务': 'View Task',
    '未开始': 'Not Started',
    '自定义': 'Custom',
    '自定义模型': 'Custom Model',
    '模型名称': 'Model Name',
    '查看自定义模型 API Key': 'View Custom Model API Key',
    '时间范围': 'Time Range',
    '最近30天 · 未开始': 'Last 30 Days · Not Started',
    '日本': 'Japan',
    '监测日本电商平台与品牌新闻': 'Monitor e-commerce platform and brand news in Japan',
    '关闭': 'Close',
    '取消': 'Cancel',
    '确认': 'Confirm',
    '知道了': 'OK',
    '保存': 'Save',
    '保存中...': 'Saving...',
    '保存成功！': 'Saved!',
    '保存配置失败': 'Failed to Save Config',
    '测试中...': 'Testing...',
    '测试通过': 'Test Passed',
    '等待测试': 'Waiting for Test',
    '已配置': 'Configured',
    '待配置': 'Not Configured',
    '待测试': 'Not Tested',
    '请先配置模型': 'Please configure a model first',
    '请选择模型': 'Select a model',
    '配置尚未完成': 'Configuration Incomplete',
    '请先补齐任务配置。': 'Please complete the task configuration first.',
    '请先选择国家 / 地区。': 'Please select a country / region first.',
    '请先选择时间范围。': 'Please select a time range first.',
    '请完整填写自定义开始日期和结束日期。': 'Please fill in both custom start and end dates.',
    '请先选择 AI 模型。': 'Please select an AI model first.',
    '请至少选择一个默认品牌或新增品牌。': 'Please select at least one default brand or add a brand.',
    '正在测试 API...': 'Testing API...',
    '正在提交抓取任务...': 'Submitting crawl task...',
    '抓取任务已启动': 'Crawl task started',
    '启动任务失败': 'Failed to start task',
    '任务已完成，结果已同步到任务管理。': 'Task completed. Results have been synced to Task Management.',
    '任务执行失败，请查看任务日志后重试。': 'Task failed. Please check the task logs and try again.',
    '请等待抓取任务彻底完成后再生成文件。': 'Please wait until the crawl task is fully complete before generating files.',
    '抓取结果还未同步完成，请返回任务管理刷新后再试。': 'Crawl results are still syncing. Return to Task Management, refresh, and try again.',
    '正在准备下载资讯表和新闻总结...': 'Preparing to download briefing table and news summary...',
    '资讯表和新闻总结已开始下载': 'Briefing table and news summary download started',
    '下载任务结果失败': 'Failed to download task results',
    '已重置': 'Reset',
    '请先填写新闻 URL': 'Please enter the news URL first',
    'AI 正在读取 URL 并补全信息...': 'AI is reading the URL and filling in the details...',
    'AI 已补全新闻信息': 'AI has completed the news details',
    'AI 补全失败': 'AI autofill failed',
    '保存失败': 'Save failed',
    '已更新新闻，正在刷新列表...': 'News updated. Refreshing list...',
    '已保存新闻，正在刷新列表...': 'News saved. Refreshing list...',
    '导出文件为空，请重试': 'The exported file is empty. Please try again.',
    '简报表生成完成': 'Briefing table generated',
    '简报表已下载': 'Briefing table downloaded',
    '生成简报表失败': 'Failed to generate briefing table',
    '生成失败': 'Generation failed',
    '新闻摘要生成完成': 'News summary generated',
    '新闻摘要已生成': 'News summary generated',
    '生成新闻摘要失败': 'Failed to generate news summary',
    '新闻总结 Excel 已开始下载': 'News summary Excel download started',
    '请先生成摘要': 'Please generate a summary first',
    '摘要已复制到剪贴板': 'Summary copied to clipboard',
    '摘要文本已复制到剪贴板': 'Summary text copied to clipboard',
    '复制失败，请手动选择内容复制': 'Copy failed. Please select the content manually.',
    '请先生成摘要后再下载 Excel': 'Please generate a summary before downloading Excel.',
    '请先生成摘要后再下载 HTML': 'Please generate a summary before downloading HTML.',
    '已开始下载 Excel 文件': 'Excel download started',
    '已开始下载 HTML 文件': 'HTML download started',
    '清空': 'Clear',
    '今天': 'Today',
    '上一年': 'Previous Year',
    '上个月': 'Previous Month',
    '下个月': 'Next Month',
    '下一年': 'Next Year',
    '展开': 'Expand',
    '收起': 'Collapse',
    expand: 'Expand',
    collapse: 'Collapse',
    '恢复': 'Restore',
    '重置': 'Reset',
    '添加中...': 'Adding...',
    '处理中...': 'Processing...',
    '请输入网址': 'Enter URL',
    '请输入网址，如：https://www.example.com': 'Enter a URL, e.g. https://www.example.com',
    '目标搜索网址': 'Target Search URL',
    '网址已更新，等待匹配新网址信息': 'URL updated. Waiting to match site information.',
    '网址未变更': 'URL unchanged',
    '请输入有效的网址': 'Please enter a valid URL',
    '网址已存在，无需重复修改': 'URL already exists. No change is needed.',
    '设置已保存': 'Settings saved',
    '保存设置失败': 'Failed to save settings',
    '暂无任何网址': 'No URLs yet',
    '请输入多个网址，用逗号或换行分隔': 'Enter multiple URLs separated by commas or line breaks',
    '编辑网址': 'Edit URL',
    '删除网址': 'Delete URL',
    '插入新网址': 'Insert New URL',
    '任务分页': 'Task Pagination',
    '上一页': 'Previous Page',
    '下一页': 'Next Page',
    '显示密码': 'Show Password',
    '隐藏密码': 'Hide Password',
    '请输入邮箱地址': 'Enter email address',
    '邮箱更新失败': 'Failed to update email',
    '请输入用户密码': 'Enter user password',
    '密码更新失败': 'Failed to update password',
    '请输入 API Key': 'Enter API Key',
    '未配置': 'Not Configured',
    'API Key 更新失败': 'Failed to update API Key',
    '角色更新失败': 'Failed to update role',
    '状态更新失败': 'Failed to update status',
    '删除用户失败': 'Failed to delete user',
    '共': 'Total',
    '暂无邮件发送记录': 'No email sending records yet',
    '邮件发送记录暂时无法加载': 'Email sending records cannot be loaded right now',
    '加载邮件发送记录失败': 'Failed to load email sending records',
    '保存中...': 'Saving...',
    '正在写入邮箱服务配置': 'Writing email service configuration',
    '邮箱服务配置已更新': 'Email service configuration updated',
    '正在连接 SMTP 服务并发送测试邮件': 'Connecting to SMTP service and sending a test email',
    '发送测试邮件失败': 'Failed to send test email',
    '暂不支持该邮箱服务，请使用 Microsoft 365、Gmail、QQ邮箱、网易163邮箱或阿里企业邮箱。': 'This email service is not supported yet. Please use Microsoft 365, Gmail, QQ Mail, NetEase 163 Mail, or Aliyun Enterprise Mail.',
    '授权码错误，请重新填写。': 'Invalid authorization code. Please enter it again.',
    '邮箱连接失败，请检查邮箱密码/授权码是否正确。': 'Email connection failed. Please check whether the email password / authorization code is correct.',
    '邮件服务未配置密码/授权码。': 'Email service password / authorization code is not configured.',
    '连接成功！': 'Connected!',
    '连接失败': 'Connection Failed',
    '测试邮件已发送': 'Test email sent',
    '模板保存成功': 'Template saved',
    '保存模板失败': 'Failed to save template',
    '正在保存模板...': 'Saving template...',
    '正在发送模板测试邮件...': 'Sending template test email...',
    '模板测试邮件已发送': 'Template test email sent',
    '未保存修改': 'Unsaved Changes',
    '当前模板存在未保存修改，是否保存？': 'This template has unsaved changes. Save them?',
    '保存并切换': 'Save and Switch',
    '不保存': 'Discard',
    '主题：': 'Subject: ',
    '查看任务结果': 'View Task Results',
    '文本': 'Text',
    '输入标签，最多 5 个': 'Enter tags, up to 5',
    '最后保存：--:--:--': 'Last saved: --:--:--',
    '正在自动保存草稿...': 'Auto-saving draft...',
    '自动保存草稿已完成': 'Draft auto-saved',
    '自动保存失败': 'Auto-save failed',
    '草稿有未保存更改': 'Draft has unsaved changes',
    draftLastSavedEmpty: 'Last saved: --:--:--',
    draftLastSavedAt: 'Last saved: {time}',
    draftAutoSaving: 'Auto-saving draft...',
    draftAutoSaved: 'Draft auto-saved',
    draftAutoSaveReady: 'Drafts save automatically',
    draftAutoSaveFailed: 'Auto-save failed',
    draftUnsavedChanges: 'Draft has unsaved changes',
    configIncomplete: 'Configuration Incomplete',
    completeTaskConfigBeforeCreate: 'Please complete the task configuration before creating the crawl task.',
    gotIt: 'OK',
    selectCountryBeforeCreate: 'Please select a country / region.',
    selectTimeRangeBeforeCreate: 'Please select a time range.',
    completeCustomDateRange: 'Please fill in both custom start and end dates.',
    selectAiModelPlaceholder: 'Select AI Model',
    recommendedModelBadge: 'Recommended',
    selectAiModelBeforeCreate: 'Please select an AI model.',
    missingCreateFields: 'Still needed: {fields}.',
    crawlMode: 'Crawl mode',
    rangeNotRecorded: 'Not recorded',
    crawlModeColon: 'Crawl mode: ',
    paywallModeStandard: 'Standard (all sites)',
    paywallModeExclusive: 'Paywalled sources only',
    paywallModeJapanOnly: 'Paywall reading is Japan-only',
    aiModelFieldName: 'AI model',
    brandFieldName: 'Brands',
    listSeparator: ', ',
    apiTestInProgress: '{model} is being tested. Please wait.',
    attention: 'Attention!',
    aiTestWarningLead: "The API test must pass before you create the task.",
    aiTestWarningIntro: "If tests keep failing, contact an administrator.",
    aiTestWarningNetworkTitle: 'Network connection issue',
    aiTestWarningNetworkText: "Check your connection to the model provider and retest.",
    aiTestWarningKeyTitle: 'Invalid API Key or insufficient quota',
    aiTestWarningKeyText: 'Check the key status and remaining quota.',
    aiTestWarningServiceTitle: 'Temporary website or API issue',
    aiTestWarningServiceText: 'Try again later; refresh or restart the site if it persists.',
    fillApiKeyAndTest: 'Please enter an API Key for {model} and test connectivity.',
    testApiConnectivity: 'Please test API connectivity for {model}.',
    selectBrandBeforeCreate: 'Please select at least one default brand or add a brand.',
    cannotReadTargetTaskConfig: 'Unable to read the target task configuration. Please refresh and try again.',
    copyTaskFailed: 'Copy Task Failed',
    openTaskConfigFailed: 'Open Task Config Failed',
    '运行时间 00:00 · 状态：启动中': 'Runtime 00:00 · Status: Starting',
    '估算中': 'Estimating',
    '已停止': 'Stopped',
    '剩余': 'remaining',
    '任务已创建，正在启动抓取任务': 'Task created. Starting crawl task',
    '抓取任务已完成!': 'Crawl task completed!',
    '当前国家暂无默认品牌 / 平台': 'No default brands / platforms for the current country',
    '请先选择国家 / 地区': 'Please select a country / region first',
    '选择开始日期': 'Select start date',
    '选择结束日期': 'Select end date',
    '开启定时任务': 'Enable scheduled task',
    '请输入执行时间，例如 09:00': 'Enter execution time, e.g. 09:00',
    '请填写邮箱，任务执行完成后将通过邮件通知您': 'Enter an email address to be notified when the task finishes'
    ,'正在新增指标...': 'Adding indicator...'
    ,'新增指标失败': 'Failed to add indicator'
    ,'删除指标失败': 'Failed to delete indicator'
    ,'删除一级指标失败': 'Failed to delete primary indicator'
    ,'恢复指标失败': 'Failed to restore indicator'
    ,'新增一级指标失败': 'Failed to add primary indicator'
    ,'暂无新增品牌': 'No added brands yet'
    ,'品牌已存在，无需重复添加': 'Brand already exists. No need to add it again.'
    ,'请输入要添加的品牌': 'Please enter a brand to add'
    ,'品牌匹配失败，请手动添加。': 'Brand matching failed. Please add it manually.'
    ,'品牌建议失败': 'Brand suggestion failed'
    ,'发现相似品牌': 'Similar brands found'
    ,'未找到相似品牌': 'No similar brands found'
    ,'已取消添加': 'Add canceled'
    ,'AI 品牌检查失败': 'AI brand check failed'
    ,'请选择要删除的新增品牌': 'Please select added brands to delete'
    ,'AI 正在检查品牌...': 'AI is checking brands...'
    ,'测试中': 'Testing'
    ,'密码错误': 'Incorrect password'
    ,'请先选择 SQLite 的 after 数据源，再保存新闻。': 'Please select a SQLite after data source before saving news.'
    ,'请选择模型并填写 API Key': 'Select a model and enter an API Key'
    ,'已选模型：': 'Selected Model: '
    ,'测试结果：': 'Test Result: '
    ,'等待开始': 'Waiting to Start'
    ,'未选择文件，支持 .xlsx 映射模板': 'No file selected. .xlsx mapping templates are supported.'
    ,'AI 正在处理映射模板...': 'AI is processing the mapping template...'
    ,'模板已上传，但未解析到可用指标。': 'Template uploaded, but no usable indicators were parsed.'
    ,'上传失败': 'Upload failed'
    ,batchImportMappingTemplate: 'Batch Import Mapping Template'
    ,noMappingTemplateSelected: 'No file selected. .xlsx mapping templates are supported.'
    ,mappingUploadCustomConfig: 'This task has an uploaded mapping configuration'
    ,mappingDropMain: 'Drag the file here, or'
    ,mappingChooseFile: 'click to choose a file'
    ,mappingDropSub: '.xlsx, up to 50MB'
    ,mappingUploadSuccess: 'Upload successful'
    ,waitingUpload: 'Waiting to upload'
    ,elapsedEmpty: 'Elapsed --:--'
    ,downloadTemplate: 'Download Template'
    ,uploadTemplate: 'Upload Template'
    ,primaryMetric: 'Primary Metric'
    ,questionId: 'Question ID'
    ,secondaryMetric: 'Secondary Metric'
    ,insertPrimaryMetric: 'Add primary metric'
    ,newPrimaryMetric: 'New primary metric'
    ,insertMappingIndicator: 'Insert mapping indicator'
    ,noSecondaryMetrics: 'No secondary metrics'
    ,noMetricMappings: 'No metric mappings.'
    ,editQuestionId: 'Edit question ID'
    ,editSecondaryMetric: 'Edit secondary metric'
    ,newQuestionId: 'New question ID'
    ,newSecondaryMetric: 'New secondary metric'
    ,inputSecondaryMetric: 'Enter secondary metric content'
    ,saveMappingFailed: 'Failed to save mapping'
    ,mappingSaved: 'Mapping saved'
    ,addMappingFailed: 'Failed to add mapping'
    ,mappingAdded: 'Mapping added'
    ,selectedFile: 'Selected: {filename}'
    ,uploadComplete: 'Complete'
    ,noNewMappingIndicators: 'No new indicators'
    ,readingTemplate: 'Reading template...'
    ,estimatedTime: 'Estimated {time}'
    ,parsingTemplate: 'Parsing template...'
    ,aiGeneratingMapping: 'AI is generating mappings...'
    ,savingMapping: 'Saving mappings...'
    ,elapsedAndRemaining: 'Elapsed {elapsed} · Remaining {remaining}'
    ,aiProcessingMappingTemplate: 'AI is processing the mapping template...'
    ,templateUploadedNoIndicators: 'Template uploaded, but no usable indicators were found.'
    ,importedMappingIndicators: 'Imported {count} mapping indicators'
    ,importComplete: 'Import complete'
    ,savedIndicatorsCount: 'Saved {count} indicators'
    ,uploadFailed: 'Upload failed'
    ,checkTemplateOrAiConfig: 'Check the template or AI configuration'
    ,mappingModeKeyword: 'Keywords only, no AI'
    ,mappingModeAiKeyword: 'AI keywords + metric mapping'
    ,mappingModeAiCombined: 'AI filtering with keywords and metric mapping'
    ,projectConfiguration: 'Project Configuration'
    ,targetSearchUrlSubtitle: 'Empty list = whole-web search'
    ,restoreDefault: 'Restore Default'
    ,targetWebsiteCountries: 'Target website countries'
    ,countryJapan: 'Japan'
    ,countryFrance: 'France'
    ,countryGermany: 'Germany'
    ,countrySpain: 'Spain'
    ,countryItaly: 'Italy'
    ,countryUnitedKingdom: 'United Kingdom'
    ,countryUnitedStates: 'United States'
    ,countryBrazil: 'Brazil'
    ,countryMexico: 'Mexico'
    ,countryNetherlands: 'Netherlands'
    ,countryPoland: 'Poland'
    ,countryMalaysia: 'Malaysia'
    ,countrySingapore: 'Singapore'
    ,countryVietnam: 'Vietnam'
    ,countrySouthKorea: 'South Korea'
    ,countryAustralia: 'Australia'
    ,countryTurkey: 'Turkey'
    ,countryChina: 'China'
    ,countryIndonesia: 'Indonesia'
    ,countryThailand: 'Thailand'
    ,countryPhilippines: 'Philippines'
    ,countryTargetSearchUrl: "{country}'s Target Search URLs"
    ,url: 'URL'
    ,urlCount: ' ({count} URLs)'
    ,noCountryUrls: 'No URLs for {country} yet'
    ,projectSourceInputPlaceholder: 'Enter a URL, e.g. https://www.example.com'
    ,projectSourceBatchPlaceholder: 'Enter one or more websites, e.g. https://www.example.com. Separate multiple websites with commas or line breaks.'
    ,addWebsiteWithPlus: '+ Add Website'
    ,searchWebsite: 'Search address or description'
    ,enterUrl: 'Enter URL'
    ,editWebsite: 'Edit URL'
    ,deleteWebsite: 'Delete URL'
    ,insertWebsite: 'Insert new URL'
    ,defaultSearchUrlDescription: 'Target Search URL'
    ,manualTargetSearchUrlDescription: 'Manual Add · Target Search URL'
    ,countryTargetSearchUrlMeta: '{country} · {description}'
    ,currentCountry: 'this country'
    ,emptyUrl: 'No URL entered'
    ,adding: 'Adding...'
    ,processing: 'Processing...'
    ,detectingUrl: 'Checking URL...'
    ,detectingBatchUrls: 'Checking URLs...'
    ,validUrlRequired: 'Please enter a valid URL'
    ,duplicateUrlChange: 'URL already exists. No change is needed.'
    ,urlUnchanged: 'URL unchanged'
    ,urlUpdatedWaiting: 'URL updated. Waiting to match site information.'
    ,websiteRemovedSaveToApply: 'URL removed from the panel. Click "Save Settings" to apply.'
    ,websiteDeleteFailed: 'Failed to delete URL. Please try again later.'
    ,restoreDefaultFailed: 'Failed to restore defaults. Please try again later.'
    ,defaultWebsitesRestored: 'Current country restored to system defaults. Click "Save Settings" to apply.'
    ,settingsSaved: 'Settings saved'
    ,websiteAddFailed: 'Failed to add URL'
    ,websiteAdded: 'URL added successfully'
    ,batchAddWebsiteFailed: 'Failed to add URLs'
    ,websiteProcessingComplete: 'URL processing complete'
    ,failureDetails: 'Failure details: {details}{more}'
    ,blankRowInserted: 'Blank row inserted. Please enter a URL.'
    ,editingWebsite: 'Editing URL'
    ,confirmDeleteWebsite: 'Delete this URL?'
    ,deleteWebsiteCopy: "Save settings to delete this URL."
    ,confirmRestoreDefaultWebsites: 'Restore default URLs?'
    ,restoreDefaultWebsitesCopy: "Restore defaults for this country. Changes apply after you save."
    ,restoreSystemDefaultWebsites: 'Restore system default URLs'
    ,allCountriesTargetSearchUrl: 'Current country · Target Search URL'
    ,confirmRestore: 'Confirm Restore'
    ,accountManagementKicker: 'Account Management'
    ,accountManagementSubtitle: 'View and manage all user account information, roles, status, and API Key configuration.'
    ,refreshData: 'Refresh Data'
    ,exportExcelReport: 'Export Excel Report'
    ,exportExcelReportDeveloping: 'Export Excel Report (In Development)'
    ,exportingExcel: 'Exporting...'
    ,exportExcelFailed: 'Failed to export Excel report. Please try again later.'
    ,userFilter: 'User Filter'
    ,allUsers: 'All Users'
    ,noMatchingUsers: 'No matching users'
    ,systemUserSearchPlaceholder: 'Search username, email, or role...'
    ,systemUserSearchAria: 'Search username, email, or role'
    ,addUserWithPlus: '+ Add User'
    ,addCustomModel: 'Add Custom Model'
    ,customModel: 'Custom Model'
    ,adminRole: 'Admin'
    ,powerUserRole: 'Power User'
    ,normalUserRole: 'User'
    ,enabledStatus: 'Enabled'
    ,disabledStatus: 'Disabled'
    ,fixedAdminRoleLocked: 'Fixed admin cannot be changed'
    ,fixedAdminAlwaysEnabled: 'Fixed admin is always enabled'
    ,expandApiKeyDetails: 'Expand API Key details'
    ,emailAddressPlaceholder: 'Enter email address'
    ,departmentPlaceholder: 'Enter department'
    ,apiKeyPlaceholder: 'Enter API Key'
    ,passwordPlaceholder: 'Enter user password'
    ,passwordMinLength: 'Password must be at least 6 characters'
    ,passwordIsSet: 'Set'
    ,passwordNotSet: 'Not set'
    ,passwordCellHint: 'Change'
    ,newPasswordPlaceholder: 'New password (min. 6 characters)'
    ,passwordUpdatedShort: 'Updated'
    ,emailUpdateFailed: 'Failed to update email'
    ,departmentUpdateFailed: 'Failed to update department'
    ,passwordUpdateFailed: 'Failed to update password'
    ,apiKeyUpdateFailed: 'Failed to update API Key'
    ,saving: 'Saving...'
    ,saveSuccess: 'Saved!'
    ,saveFailed: 'Save Failed'
    ,saveConfigFailed: 'Failed to Save Config'
    ,roleUpdateFailed: 'Failed to update role'
    ,statusUpdateFailed: 'Failed to update status'
    ,deleteUser: 'Delete user'
    ,deleteUserFailed: 'Failed to delete user'
    ,confirmDeleteUser: 'Delete this user?'
    ,deleteUserCopy: "The account and its data will be permanently deleted."
    ,showPassword: 'Show Password'
    ,hidePassword: 'Hide Password'
    ,previousPage: 'Previous Page'
    ,nextPage: 'Next Page'
    ,save: 'Save'
    ,confirmDeleteTask: 'Delete this task?'
    ,deleteTaskCopy: "The task and its records will be permanently deleted."
    ,brandAddedCount: '{count} new brands added'
    ,brandDeletedCount: '{count} new brands deleted'
    ,checkingBrandsWithAi: 'AI is checking brands...'
    ,brandAlreadyExists: 'Brand already exists. No need to add it again.'
    ,enterBrandToAdd: 'Please enter a brand to add'
    ,addCanceled: 'Add canceled'
    ,aiBrandCheckFailed: 'AI brand check failed'
    ,selectAddedBrandToDelete: 'Please select added brands to delete'
    ,navWorkspace: 'Workspace'
    ,navSystemConfig: 'System Config'
    ,emailManagement: 'Email Management (In Development)'
    ,emailManagementKicker: 'Email Management'
    ,emailManagementSubtitle: 'Configure system email service, notification scenarios, and sending records to keep verification codes and task reminders delivered on time.'
    ,emailServiceConfig: 'Email Service Config'
    ,emailServiceConfigSubtitle: 'Configure the system email service for verification emails, task reminders, and other notifications.'
    ,smtpHostPlaceholder: 'e.g. smtp.office365.com'
    ,smtpPortPlaceholder: 'e.g. 587'
    ,selectEncryption: 'Select encryption'
    ,noEncryption: 'No encryption'
    ,websiteEmailLabel: 'Website email (Outlook / Gmail / QQ / 163 / Aliyun)'
    ,senderEmailPlaceholder: 'Enter sender email address'
    ,emailPasswordAuthCode: 'Email password / authorization code'
    ,emailPasswordPlaceholder: 'Enter email password or app authorization code'
    ,testConnection: 'Test Connection'
    ,recentEmailLogs: 'Recent Email Sending Records'
    ,recentEmailLogsSubtitle: 'View recent email sending status and results.'
    ,time: 'Time'
    ,recipient: 'Recipient'
    ,scene: 'Scenario'
    ,emailContent: 'Email Content'
    ,loadingEmailLogs: 'Loading email sending records...'
    ,emailLogCount: '{count} records total'
    ,noEmailLogs: 'No email sending records yet'
    ,emailLogsUnavailable: 'Email sending records cannot be loaded right now'
    ,loadEmailLogsFailed: 'Failed to load email sending records'
    ,viewDetails: 'View Details'
    ,sendSuccess: 'Sent'
    ,sendFailed: 'Failed'
    ,sending: 'Sending'
    ,taskCompletedEmailScene: 'Task completion notification'
    ,scheduledTaskEmailScene: 'Scheduled task notification'
    ,taskFailedEmailScene: 'Task failed notification'
    ,smtpTestScene: 'smtp_test'
    ,emailSendDetail: 'Email Sending Details'
    ,basicInfo: 'Basic Info'
    ,emailMetadataTitle: 'Email Info'
    ,emailRecipientTitle: 'Recipient'
    ,emailSourceTitle: 'Email Source'
    ,smtpProviderTitle: 'SMTP Service'
    ,emailTemplateTitle: 'Template'
    ,emailSubjectTitle: 'Email Subject'
    ,emailContentPreview: 'Email Content (Preview)'
    ,usedNotificationTemplate: 'Notification Template Used'
    ,templateName: 'Template Name'
    ,templateVersion: 'Template Version'
    ,languageLabel: 'Language'
    ,smtpProvider: 'Email Service'
    ,failureReason: 'Failure Reason'
    ,errorCode: 'Error Code'
    ,detailedError: 'Detailed Error'
    ,resendEmail: 'Resend'
    ,viewTemplate: 'View Template'
    ,historicalEmailBodyMissing: 'This historical record did not save the final email body, so the exact received content cannot be displayed.'
    ,emailResent: 'Email resent'
    ,emailProviderDetected: 'Detected email provider: {provider}'
    ,unsupportedEmailProvider: 'This email service is not supported yet. Please use Microsoft 365, Gmail, QQ Mail, NetEase 163 Mail, or Aliyun Enterprise Mail.'
    ,savingEmailConfig: 'Writing email service configuration'
    ,emailServiceConfigUpdated: 'Email service configuration updated'
    ,connectingSmtp: 'Connecting to SMTP service and sending a test email'
    ,sendTestEmailFailed: 'Failed to send test email'
    ,emailAuthCodeInvalid: 'Invalid authorization code. Please enter it again.'
    ,emailConnectionFailedCheckPassword: 'Email connection failed. Please check whether the email password / authorization code is correct.'
    ,emailPasswordMissing: 'Email service password / authorization code is not configured.'
    ,remoteHostClosedConnectionError: '{code} The remote host forcibly closed an existing connection.'
    ,emailConnectionTimeoutError: 'Email connection timed out. Please check the network, SMTP host, and port.'
    ,emailSslCertificateError: 'Email SSL/TLS connection failed. Please check the encryption method, port, or certificate configuration.'
    ,emailDnsLookupError: 'Could not resolve the email server address. Please check the SMTP host.'
    ,emailConnectionRefusedError: 'The email server refused the connection. Please check the SMTP host, port, and encryption method.'
    ,emailSmtpHostMissing: 'SMTP server is not configured for the email service.'
    ,emailSmtpPortInvalid: 'SMTP port must be a number.'
    ,connectionSuccess: 'Connected!'
    ,connectionFailed: 'Connection Failed'
    ,testEmailSent: 'Test email sent'
    ,notificationTemplateKicker: 'Notification Template'
    ,notificationTemplateSubtitle: 'Manage verification, task completion, and scheduled task email content with consistent system messaging.'
    ,taskCompleteTemplate: 'Task Completion Notification'
    ,taskCompleteTemplateDesc: 'Notification email sent after a task finishes crawling'
    ,scheduledTaskTemplate: 'Scheduled Task Notification'
    ,scheduledTaskTemplateDesc: 'Notification email sent after a scheduled task completes'
    ,taskFailedTemplate: 'Task Failure Notification'
    ,taskFailedTemplateDesc: 'Notification email sent when a task fails'
    ,templateContent: 'Template Content'
    ,emailSubject: 'Email Subject'
    ,emailBody: 'Email Body'
    ,textStyle: 'Text Style'
    ,bodyText: 'Body'
    ,heading1: 'Heading 1'
    ,heading2: 'Heading 2'
    ,subheading: 'Subheading'
    ,bold: 'Bold'
    ,italic: 'Italic'
    ,underline: 'Underline'
    ,fontColor: 'Font Color'
    ,defaultBlack: 'Default Black'
    ,gray: 'Gray'
    ,brandYellow: 'Brand Yellow'
    ,successGreen: 'Success Green'
    ,errorRed: 'Error Red'
    ,alignLeft: 'Align Left'
    ,alignCenter: 'Align Center'
    ,alignRight: 'Align Right'
    ,unorderedList: 'Bulleted List'
    ,orderedList: 'Numbered List'
    ,variableGuide: 'Variables'
    ,emailVariableColumnChinese: 'Chinese Variables'
    ,emailVariableColumnEnglish: 'English Variables'
    ,emailVariableColumnCommon: 'Common Variables'
    ,variableUsername: 'Username'
    ,emailVariableUsername: 'Username'
    ,emailVariableTaskName: 'Task Name'
    ,emailVariableTaskNameCn: 'Task Name (Chinese)'
    ,emailVariableTaskNameEn: 'Task Name (English)'
    ,emailVariableDownloadLink: 'Download Link'
    ,emailVariableDownloadLinkCn: 'Download Link (Chinese)'
    ,emailVariableDownloadLinkEn: 'Download Link (English)'
    ,emailVariableBrandCount: 'Brand Count'
    ,emailVariableTargetBrandList: 'Target Brand List'
    ,emailVariableNewsCount: 'News Count'
    ,emailVariableCountry: 'Country'
    ,emailVariableCountryCn: 'Country (Chinese)'
    ,emailVariableCountryEn: 'Country (English)'
    ,emailVariableCompletionDate: 'Completion Date'
    ,emailVariableCompletionTime: 'Completion Time'
    ,emailVariableCrawlDateRange: 'Crawl Date Range'
    ,emailVariableCrawlDateRangeCn: 'Crawl Date Range (Chinese)'
    ,emailVariableCrawlDateRangeEn: 'Crawl Date Range (English)'
    ,emailVariableScheduleInfo: 'Schedule Info'
    ,emailVariableScheduleInfoCn: 'Schedule Info (Chinese)'
    ,emailVariableScheduleInfoEn: 'Schedule Info (English)'
    ,emailVariableScheduleTaskLink: 'Scheduled Task Link'
    ,emailVariableStatusCn: 'Task Status (Chinese)'
    ,emailVariableStatusEn: 'Task Status (English)'
    ,emailVariableErrorMessageCn: 'Error Message (Chinese)'
    ,emailVariableErrorMessageEn: 'Error Message (English)'
    ,emailVariableFailureDetailLink: 'Failure Detail Link'
    ,downloadLink: 'Download Link'
    ,targetBrandList: 'Target Brand List'
    ,newsCount: 'News Count'
    ,completionDate: 'Completion Date'
    ,completionTime: 'Completion Time'
    ,crawlDateRange: 'Crawl Date Range'
    ,scheduleInfo: 'Schedule Info'
    ,scheduleTaskLink: 'Scheduled Task Link'
    ,failureDetailLink: 'Failure Detail Link'
    ,emailPreview: 'Email Preview'
    ,sendTestEmail: 'Send Test Email'
    ,testEmailRecipientPlaceholder: 'Enter test recipient email'
    ,sendPreviewToRecipient: 'Preview content will be sent to the selected email'
    ,reset: 'Reset'
    ,saveTemplate: 'Save Template'
    ,templateSaved: 'Template saved'
    ,templateResetToDefault: 'Reset to the default template. Click Save Template to apply.'
    ,unsavedTemplateChanges: 'Unsaved Changes'
    ,unsavedTemplateChangesCopy: 'This template has unsaved changes. Do you want to save them?'
    ,saveAndSwitch: 'Save and Switch'
    ,discardChanges: 'Discard'
    ,savingTemplate: 'Saving template...'
    ,saveTemplateFailed: 'Failed to save template'
    ,sendingTemplateTestEmail: 'Sending template test email...'
    ,sendTemplateTestEmailFailed: 'Failed to send template test email'
    ,templateTestEmailSent: 'Template test email sent'
    ,emailPreviewSubjectPrefix: 'Subject: '
    ,viewTaskResult: 'View Task Result'
    ,delete: 'Delete'
    ,confirmDelete: 'Confirm Delete'
    ,confirmDeleteMappingIndicator: 'Delete this mapping indicator?'
    ,deleteMappingIndicatorCopy: 'After deletion, this mapping indicator will no longer participate in later news crawl tasks.'
    ,missingDeleteQuestionId: 'Missing the question ID or secondary metric to delete.'
    ,deleteMappingFailed: 'Failed to delete mapping indicator. Please try again later.'
    ,mappingDeleted: 'Mapping indicator deleted'
    ,'请填写完整的AI API Key': 'Please complete the AI API Key'
    ,'正在保存 AI 配置...': 'Saving AI configuration...'
    ,'AI 配置未通过测试': 'AI configuration did not pass the test'
    ,'当前未配置 AI API，继续后将仅启动基础抓取流程。': 'No AI API is configured. Continuing will start only the basic crawl flow.'
    ,'未配置 AI API': 'AI API not configured'
    ,'未测试': 'Not Tested'
    ,'未通过': 'Failed'
    ,'已通过': 'Passed'
  }
};
function normalizeUiLanguage(language) {
  const text = String(language || '').trim();
  return text === 'en-US' || text === 'en' ? 'en-US' : 'zh-CN';
}
function savedUiLanguageValue(language) {
  const text = String(language || '').trim();
  if (text === 'en-US' || text === 'en') return 'en-US';
  if (text === 'zh-CN' || text === 'zh' || text === 'cn') return 'zh-CN';
  return '';
}
function readStoredUiLanguage() {
  try {
    const storedLanguage = savedUiLanguageValue(window.localStorage.getItem(userLanguageStorageKey));
    if (storedLanguage) return storedLanguage;
  } catch (error) {
  }
  return savedUiLanguageValue(serverUiLanguage) || 'zh-CN';
}
function writeStoredUiLanguage(language) {
  try {
    window.localStorage.setItem(userLanguageStorageKey, normalizeUiLanguage(language));
  } catch (error) {}
}
function persistUiLanguage(language) {
  const formData = new FormData();
  formData.append('language', normalizeUiLanguage(language));
  fetch('/api/ui-language', { method: 'POST', body: formData, keepalive: true }).catch(() => {});
}
// messagesLanguage：messages 属于哪种语言；cache：下载过的词条，切回时立刻可用（以前切回中文要等 3 秒多，期间沿用英文词条）
const i18nState = { language: readStoredUiLanguage(), messages: {}, messagesLanguage: '', cache: {} };
function interpolateI18n(template, vars = {}) {
  return String(template || '').replace(/\{(\w+)\}/g, (_, key) => Object.prototype.hasOwnProperty.call(vars, key) ? vars[key] : '');
}
function normalizeEnglishPluralText(text, vars = {}) {
  if (i18nState.language !== 'en-US') return text;
  const count = Number(vars.count);
  if (!Number.isFinite(count) || count !== 1) return text;
  return String(text || '')
    .replace(/\b1 tasks total\b/i, '1 task total')
    .replace(/\b1 Tasks\b/g, '1 Task')
    .replace(/\b1 Brands\b/g, '1 Brand')
    .replace(/\b1 Models\b/g, '1 Model')
    .replace(/\b1 ranges\b/g, '1 range')
    .replace(/\b1 indicators\b/g, '1 indicator')
    .replace(/\b1 websites\b/g, '1 website')
    .replace(/\b1 articles\b/g, '1 article')
    .replace(/\bLast 1 Days\b/g, 'Last 1 Day');
}
function rawI18nValue(key) {
  const normalizedKey = String(key || '');
  const embeddedValue = embeddedI18n[i18nState.language]?.[normalizedKey];
  const loadedValue = i18nState.messagesLanguage === i18nState.language ? i18nState.messages[normalizedKey] : undefined;
  return i18nState.language === 'zh-CN'
    ? (embeddedValue || loadedValue || '')
    : (loadedValue || embeddedValue || '');
}
function readableI18nKey(key) {
  return String(key || '')
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/[_-]+/g, ' ')
    .replace(/^./, (char) => char.toUpperCase());
}
function t(key, vars = {}) {
  const value = rawI18nValue(key) || readableI18nKey(key);
  return normalizeEnglishPluralText(interpolateI18n(value, vars), vars);
}
function tWithFallback(key, vars = {}, fallback = '') {
  const value = rawI18nValue(key);
  return normalizeEnglishPluralText(interpolateI18n(value || fallback || readableI18nKey(key), vars), vars);
}
function formatTaskTotal(count) {
  const numericCount = Number(count) || 0;
  if (i18nState.language === 'en-US') {
    return `${numericCount} ${numericCount === 1 ? 'task' : 'tasks'} total`;
  }
  return `共 ${numericCount} 条任务`;
}
window.marketI18n = { t, getLanguage: () => i18nState.language, apply: applyTranslations };
async function loadLocaleMessages(language) {
  try {
    const response = await fetch(`/locales/${language}.json`, { cache: 'no-cache' });
    if (!response.ok) throw new Error(`Locale ${language} unavailable`);
    return await response.json();
  } catch (error) {
    return embeddedI18n[language] || {};
  }
}
function parseI18nVars(node) {
  try { return JSON.parse(node.getAttribute('data-i18n-vars') || '{}') || {}; }
  catch (error) { return {}; }
}
function translateTaskStatus(value) {
  const text = String(value || '').trim();
  const statusMap = {
    '抓取中': t('running'),
    'Running': t('running'),
    'running': t('running'),
    '部分完成': tWithFallback('partiallyCompleted', {}, '部分完成'),
    '已完成': t('completed'),
    'Completed': t('completed'),
    'completed': t('completed'),
    'success': t('completed'),
    '失败': t('failed'),
    '抓取失败': t('failed'),
    'Failed': t('failed'),
    'failed': t('failed'),
    'failure': t('failed'),
    'error': t('failed'),
    '已停止': tWithFallback('taskStopped', {}, i18nState.language === 'en-US' ? 'Stopped' : '已停止'),
    'cancelled': tWithFallback('taskStopped', {}, i18nState.language === 'en-US' ? 'Stopped' : '已停止'),
    '草稿': t('draft'),
    'Draft': t('draft'),
    'draft': t('draft'),
    '未开始': t('notStarted'),
    'Not Started': t('notStarted'),
    'notStarted': t('notStarted'),
    'not_started': t('notStarted'),
    '执行中': t('executing'),
    'executing': t('executing'),
    '有失败任务': t('hasFailedTasks'),
    'Has Failed Tasks': t('hasFailedTasks')
  };
  return statusMap[text] || text;
}
function normalizeRunningStatusText(value) {
  const text = String(value || '').trim();
  if (!text) return '';
  const lower = text.toLowerCase();
  if (text.includes('完成') || lower === 'completed' || lower === 'complete' || lower === 'done') return t('completed');
  if (text.includes('失败') || lower === 'failed' || lower === 'failure' || lower === 'error') return t('failed');
  if (text.includes('未开始') || lower === 'not started' || lower === 'pending') return t('notStarted');
  if (text.includes('抓取') || text.includes('执行') || lower === 'running' || lower === 'executing') return t('running');
  return translateTaskStatus(text);
}
function translateCountryLabel(value) {
  const text = String(value || '').trim();
  if (!text) return text;
  const countries = [
    { code: 'jp', zh: '日本', en: 'Japan', key: 'countryJapan' },
    { code: 'us', zh: '美国', en: 'United States', key: 'countryUnitedStates' },
    { code: 'gb', zh: '英国', en: 'United Kingdom', key: 'countryUnitedKingdom' },
    { code: 'de', zh: '德国', en: 'Germany', key: 'countryGermany' },
    { code: 'fr', zh: '法国', en: 'France', key: 'countryFrance' },
    { code: 'it', zh: '意大利', en: 'Italy', key: 'countryItaly' },
    { code: 'es', zh: '西班牙', en: 'Spain', key: 'countrySpain' },
    { code: 'br', zh: '巴西', en: 'Brazil', key: 'countryBrazil' },
    { code: 'mx', zh: '墨西哥', en: 'Mexico', key: 'countryMexico' },
    { code: 'nl', zh: '荷兰', en: 'Netherlands' },
    { code: 'pl', zh: '波兰', en: 'Poland' },
    { code: 'my', zh: '马来西亚', en: 'Malaysia' },
    { code: 'sg', zh: '新加坡', en: 'Singapore' },
    { code: 'vn', zh: '越南', en: 'Vietnam' },
    { code: 'kr', zh: '韩国', en: 'South Korea' },
    { code: 'au', zh: '澳大利亚', en: 'Australia' },
    { code: 'tr', zh: '土耳其', en: 'Turkey' },
    { code: 'cn', zh: '中国', en: 'China' },
    { code: 'id', zh: '印度尼西亚', en: 'Indonesia' },
    { code: 'th', zh: '泰国', en: 'Thailand' },
    { code: 'ph', zh: '菲律宾', en: 'Philippines' },
  ];
  const normalized = text.toLowerCase();
  const match = countries.find((country) => (
    country.code === normalized
    || country.zh === text
    || country.en.toLowerCase() === normalized
  ));
  if (!match) return text;
  if (match.key) return t(match.key);
  return i18nState.language === 'en-US' ? match.en : match.zh;
}
function translateResultLibraryDateRange(value) {
  const text = String(value || '').trim();
  if (!text) return text;
  const parenthetical = text.match(/^(最近)(\d+)(天|日|小时)（([^）]+)）$/);
  if (parenthetical) {
    const range = parenthetical[4];
    const isHours = parenthetical[3] === '小时';
    if (i18nState.language !== 'en-US') return `最近${parenthetical[2]}${isHours ? '小时' : '天'}（${range}）`;
    return `Last ${parenthetical[2]} ${isHours ? 'Hours' : 'Days'} (${range})`;
  }
  const recentHours = text.match(/^(最近|Last)\s*(\d+)\s*(小时|Hours?)$/i);
  if (recentHours) return i18nState.language === 'en-US' ? `Last ${recentHours[2]} Hours` : `最近${recentHours[2]}小时`;
  const customParenthetical = text.match(/^自定义（([^）]+)）$/);
  if (customParenthetical) {
    return i18nState.language === 'en-US'
      ? `Custom (${customParenthetical[1]})`
      : `自定义（${customParenthetical[1]}）`;
  }
  const recentMatch = text.match(/^(最近|Last)\s*(\d+)\s*(天|日|Days?)$/i);
  if (recentMatch) return t('recentDays', { count: recentMatch[2] });
  if (text === '自定义' || text.toLowerCase() === 'custom') return t('custom');
  return text;
}
function translateLanguagePreviewText(value) {
  const text = String(value || '').trim();
  if (!text) return text;
  const languageMap = i18nState.language === 'en-US'
    ? { '中文': 'Chinese', '英语': 'English', '日语': 'Japanese', '法语': 'French', '德语': 'German', '西班牙语': 'Spanish', '意大利语': 'Italian', '葡萄牙语': 'Portuguese' }
    : { 'Chinese': '中文', 'English': '英语', 'Japanese': '日语', 'French': '法语', 'German': '德语', 'Spanish': '西班牙语', 'Italian': '意大利语', 'Portuguese': '葡萄牙语' };
  return text
    .split(/[、,，]/)
    .map((item) => languageMap[item.trim()] || item.trim())
    .filter(Boolean)
    .join(i18nState.language === 'en-US' ? ', ' : '、');
}
function taskDescriptionCountryLabel(node) {
  const row = node?.closest?.('[data-task-table-row], [data-task-group-row]');
  const countryNode = row?.querySelector?.('[data-task-country-label]:not([data-task-range-count])');
  const countryText = countryNode?.textContent?.trim();
  if (countryText) return translateCountryLabel(countryText);
  const countryCode = row?.dataset?.taskCountryCode || currentCountryCode || '';
  return translateCountryLabel(countryCode);
}
// 系统自动生成的「监测X电商平台与品牌新闻」只是重复国家名，任务列表里不显示
function isDefaultTaskDescription(value) {
  const text = String(value || '').trim();
  return !text || /^monitorCountryEcommerceNews/.test(text) || /^监测.+电商平台与品牌新闻$/.test(text) || /^Monitor .+ e-commerce platform and brand news$/.test(text);
}
function translateTaskDescription(value, node = null) {
  const text = String(value || '').trim();
  if (text === 'monitorCountryEcommerceNews') {
    return t('monitorCountryEcommerceNews', { country: taskDescriptionCountryLabel(node) });
  }
  const keyCountryMatch = text.match(/^monitorCountryEcommerceNews[:|](.+)$/);
  if (keyCountryMatch) {
    return t('monitorCountryEcommerceNews', { country: translateCountryLabel(keyCountryMatch[1]) });
  }
  const zhMatch = text.match(/^监测(.+)电商平台与品牌新闻$/);
  if (i18nState.language === 'en-US' && zhMatch) {
    if (/\{[A-Za-z_][A-Za-z0-9_]*\}/.test(zhMatch[1])) return text;
    return t('monitorCountryEcommerceNews', { country: translateCountryLabel(zhMatch[1]) });
  }
  const enMatch = text.match(/^Monitor (.+) e-commerce platform and brand news$/);
  if (i18nState.language === 'zh-CN' && enMatch) {
    return t('monitorCountryEcommerceNews', { country: translateCountryLabel(enMatch[1]) });
  }
  const enInCountryMatch = text.match(/^Monitor e-commerce platform and brand news in (.+)$/);
  if (i18nState.language === 'zh-CN' && enInCountryMatch) {
    return t('monitorCountryEcommerceNews', { country: translateCountryLabel(enInCountryMatch[1]) });
  }
  return text;
}
// 2026-12-16 第三轮：模型名只用一种写法，跟新建任务下拉框一样（GPT-5.4 mini + GPT-5.5、GPT-5.5），
// 不再「Chat GPT（Azure）5.4 Mini」「Chat GPT (Azure)」「ChatGPT / Azure 5.5」几种混着出现。接口给的原文不动，只改显示
function displayModelLabel(value) {
  let text = String(value || '').replace(/\s+/g, ' ').trim();
  if (!text) return text;
  text = text.replace(/Chat\s?GPT\s*(?:[（(]\s*Azure\s*[）)]|\/\s*Azure)?\s*(?=\d)/gi, 'GPT-');
  text = text.replace(/(GPT-\d+(?:\.\d+)?)\s*Mini\b/gi, '$1 mini');
  // 后半个型号省略了「GPT-」：GPT-5.4 mini + 5.5 → GPT-5.4 mini + GPT-5.5
  text = text.replace(/(GPT-\d+(?:\.\d+)?(?: mini)?\s*\+\s*)(\d+(?:\.\d+)?)/g, '$1GPT-$2');
  // 只剩厂商名的：Chat GPT（Azure）→ GPT（Azure）
  return text.replace(/Chat\s?GPT/gi, 'GPT');
}
// 搜索框按页面上看到的模型名也能搜到（data-*-search 里原本只有接口原文）
function appendSearchText(row, key, text) {
  if (!(row instanceof HTMLElement) || !text) return;
  const current = String(row.dataset[key] || '');
  const extra = String(text).toLowerCase();
  if (!current.includes(extra)) row.dataset[key] = `${current} ${extra}`.trim();
}
// 2026-12-15 第二轮：监测范围里国家一行、模型一行（灰色小字），不再写成「日本（Chat GPT（Azure）…）」括号套括号
function taskModelLineText(value) {
  return displayModelLabel(value).replace(/\s*（\s*/g, ' (').replace(/\s*）\s*/g, ') ').replace(/\s+/g, ' ').trim();
}
function syncTaskModelLine(countryNode) {
  if (!(countryNode instanceof HTMLElement)) return;
  const text = taskModelLineText(countryNode.getAttribute('data-task-model-label'));
  let line = countryNode.nextElementSibling;
  if (!(line instanceof HTMLElement) || !line.classList.contains('task-model-line')) {
    if (!text) return;
    line = document.createElement('span');
    line.className = 'task-model-line';
    countryNode.after(line);
  }
  line.textContent = text;
  line.title = text; // 窄屏时模型名会以「…」截断，鼠标停留可看全名
  line.hidden = !text;
  appendSearchText(countryNode.closest('[data-task-table-row], [data-task-group-row]'), 'taskSearch', text);
}
// 日期区间的统一写法：2026.09.17~2026.11.18、2026-09-17至2026-11-18 都写成 2026-09-17 ~ 2026-11-18
function formatDateRangeText(value) {
  return String(value || '')
    .replace(/(\d{4})\.(\d{2})\.(\d{2})/g, '$1-$2-$3')
    .replace(/(\d{4}-\d{2}-\d{2})\s*[至~～]\s*(\d{4}-\d{2}-\d{2})/g, '$1 ~ $2');
}
// 2026-12-15 第二轮：任务名里的日期（2026-11-18）整段不折行。中文页面里浏览器会把「-」后面当成可以换行的地方，
// 所以把日期包成不换行的一段（.date-nowrap）。已经包过的跳过；只用在普通块级容器里
function keepDatesTogetherIn(el) {
  if (!(el instanceof HTMLElement)) return;
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const nodes = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (/\d{4}-\d{2}-\d{2}/.test(node.data) && !node.parentElement?.closest('.date-nowrap')) nodes.push(node);
  }
  nodes.forEach((node) => {
    const text = node.data;
    const fragment = document.createDocumentFragment();
    let last = 0;
    // 2026-12-16 第三轮：日期区间统一写成「2026-09-17 ~ 2026-11-18」（任务名里原来是「至」），和「监测范围」那行一样；整段不折行
    text.replace(/\d{4}-\d{2}-\d{2}(?:\s*[至~～]\s*\d{4}-\d{2}-\d{2})?/g, (match, offset) => {
      if (offset > last) fragment.append(text.slice(last, offset));
      const date = document.createElement('span');
      date.className = 'date-nowrap';
      date.textContent = formatDateRangeText(match);
      fragment.append(date);
      last = offset + match.length;
      return match;
    });
    if (last < text.length) fragment.append(text.slice(last));
    node.replaceWith(fragment);
  });
}
// 任务列表的任务名行是 flex：先把任务名整段包进一个 span（childNodes[0].textContent 仍是任务名），再在里面包日期
function keepTaskNameDatesTogether(root = document) {
  root.querySelectorAll?.('.task-name-line').forEach((line) => {
    const node = line.firstChild;
    if (!(node instanceof Text) || !/\d{4}-\d{2}-\d{2}/.test(node.data)) return;
    const wrap = document.createElement('span');
    wrap.className = 'task-title-text';
    wrap.textContent = node.data.trim();
    node.replaceWith(wrap);
    keepDatesTogetherIn(wrap);
    const date = wrap.querySelector('.date-nowrap');
    const lead = date?.previousSibling;
    const cut = lead instanceof Text ? lead.data.match(/\s*·\s*$/) : null;
    if (cut) {
      const sep = document.createElement('span');
      sep.className = 'task-title-sep';
      sep.textContent = cut[0];
      lead.data = lead.data.slice(0, cut.index);
      date.before(sep);
    }
  });
}
// 标题里的起止日期和「监测范围」一样时只留一处；标题里已经写了国家，范围列就不再写一遍
function hideDuplicateTaskText(root = document) {
  root.querySelectorAll?.('[data-task-table-row]').forEach((row) => {
    const range = row.querySelector('.task-range');
    if (!range) return;
    const rangeDigits = String(range.querySelector('[data-task-range-value]')?.textContent || '').replace(/\D/g, '');
    const titleDate = row.querySelector('.task-title-sep + .date-nowrap');
    if (titleDate) titleDate.classList.toggle('is-dup', rangeDigits.length === 16 && titleDate.textContent.replace(/\D/g, '') === rangeDigits);
    const country = range.querySelector('[data-task-country-label]');
    const countryText = String(country?.textContent || '').trim();
    const title = row.querySelector('.task-title-text')?.textContent || row.dataset.taskTitle || '';
    range.classList.toggle('is-country-dup', Boolean(countryText && !country.dataset.taskRangeCount && title.includes(countryText)));
  });
}
function translateTaskRangeNote(node) {
  // The range itself is already on the line above (data-task-range-value); only the status goes here.
  const rawStatus = String(node.dataset.taskRangeStatus || node.textContent || '').trim();
  return translateTaskStatus(rawStatus.replace(/^.*·\s*/, ''));
}
function translateTaskRangeValue(value) {
  const text = String(value || '').trim();
  if (!text) return text;
  if (text === '请先选择时间范围' || text === 'Please select a time range') return t('pleaseSelectTimeRange');
  if (text === '自定义' || text === '自定义日期' || /^Custom$/i.test(text)) return t('custom');
  if (text === '未记录' || /^Not recorded$/i.test(text)) return t('rangeNotRecorded');
  if (/^最近\s*24\s*小时$/.test(text) || /^Last\s+24\s+Hours$/i.test(text)) return t('last24Hours');
  const recentZhMatch = text.match(/^最近\s*(\d+)\s*天$/);
  if (recentZhMatch) return recentZhMatch[1] === '1' ? t('last24Hours') : t('recentDays', { count: recentZhMatch[1] });
  const recentEnMatch = text.match(/^Last\s+(\d+)\s+Days$/i);
  if (recentEnMatch) return recentEnMatch[1] === '1' ? t('last24Hours') : t('recentDays', { count: recentEnMatch[1] });
  const taskCountZhMatch = text.match(/^共\s*(\d+)\s*个任务$/);
  if (taskCountZhMatch) return t('taskCountSummary', { count: taskCountZhMatch[1] });
  const taskCountEnMatch = text.match(/^(\d+)\s+tasks?\s+total$/i);
  if (taskCountEnMatch) return t('taskCountSummary', { count: taskCountEnMatch[1] });
  return text;
}
function translateTaskRuntimeText(root = document) {
  keepTaskNameDatesTogether(root);
  root.querySelectorAll?.('[data-task-status-label]').forEach((node) => {
    node.textContent = translateTaskStatus(node.getAttribute('data-task-status-label') || node.textContent);
  });
  root.querySelectorAll?.('[data-task-progress-note]').forEach((node) => {
    node.textContent = translateTaskStatus(node.getAttribute('data-task-progress-note') || node.textContent);
  });
  root.querySelectorAll?.('[data-task-range-note]').forEach((node) => {
    node.textContent = translateTaskRangeNote(node);
  });
  root.querySelectorAll?.('[data-task-range-value]').forEach((node) => {
    node.textContent = translateTaskRangeValue(node.getAttribute('data-task-range-label') || node.textContent);
  });
  root.querySelectorAll?.('[data-task-brand-count]').forEach((node) => {
    node.textContent = t('brandCount', { count: node.getAttribute('data-task-brand-count') || '0' });
  });
  root.querySelectorAll?.('[data-task-group-count]').forEach((node) => {
    node.textContent = t('taskCount', { count: node.getAttribute('data-task-group-count') || '0' });
  });
  root.querySelectorAll?.('[data-task-country-label]').forEach((node) => {
    const rangeCount = node.getAttribute('data-task-range-count');
    const rawCountry = node.getAttribute('data-task-country-raw') || node.textContent;
    const countryLabel = translateCountryLabel(rawCountry);
    node.textContent = rangeCount ? t('taskRangeCount', { count: rangeCount }) : countryLabel;
    syncTaskModelLine(node);
  });
  root.querySelectorAll?.('[data-task-desc]').forEach((node) => {
    node.hidden = isDefaultTaskDescription(node.textContent);
    node.textContent = translateTaskDescription(node.textContent, node);
  });
  root.querySelectorAll?.('[data-task-count-summary]').forEach((node) => {
    node.textContent = t('taskCountSummary', { count: node.getAttribute('data-task-count-summary') || '0' });
  });
  const taskTotalNode = root.querySelector?.('#task-table-total');
  if (taskTotalNode instanceof HTMLElement) {
    taskTotalNode.textContent = formatTaskTotal(taskTotalNode.getAttribute('data-task-count-total') || parseI18nVars(taskTotalNode).count || 0);
  }
  hideDuplicateTaskText(root === document ? document : root.closest?.('.task-table') || root);
}
function systemRoleKey(value) {
  const text = String(value || '').trim().toLowerCase();
  if (text === 'admin' || text === '管理员' || text === 'administrator') return 'adminRole';
  if (text === 'power_user' || text === 'power user' || text === 'advanced_user' || text === 'advanced' || text === '高级用户') return 'powerUserRole';
  return 'normalUserRole';
}
function normalizeSystemRoleValue(value) {
  const text = String(value || '').trim().toLowerCase();
  if (text === 'admin' || text === '管理员' || text === 'administrator') return 'admin';
  if (text === 'power_user' || text === 'power user' || text === 'advanced_user' || text === 'advanced' || text === '高级用户') return 'power_user';
  return 'user';
}
function systemStatusKey(value) {
  const text = String(value || '').trim().toLowerCase();
  if (text === 'disabled' || text === '禁用' || text === 'disabledstatus') return 'disabledStatus';
  return 'enabledStatus';
}
function translateSystemManagementText(root = document) {
  root.querySelectorAll?.('[data-system-role-toggle]').forEach((button) => {
    const row = button.closest('[data-system-user-row]');
    const value = button.getAttribute('data-system-role-value') || row?.dataset.systemRole || button.textContent;
    button.textContent = t(systemRoleKey(value));
  });
  root.querySelectorAll?.('[data-system-status-toggle]').forEach((button) => {
    const row = button.closest('[data-system-user-row]');
    const value = button.getAttribute('data-system-status-value') || row?.dataset.systemStatus || button.textContent;
    button.textContent = t(systemStatusKey(value));
  });
  root.querySelectorAll?.('[data-system-api-key-cell]').forEach((cell) => {
    if (!String(cell.dataset.systemApiKey || '').trim() && ['未配置', 'Not Configured'].includes(String(cell.textContent || '').trim())) {
      cell.textContent = t('notConfigured');
    }
  });
}
function translateEmailManagementText(root = document) {
  const countNode = root.querySelector?.('#email-log-count');
  if (countNode instanceof HTMLElement) {
    countNode.textContent = t('emailLogCount', { count: countNode.dataset.emailLogCount || '0' });
  }
  const passwordInput = root.querySelector?.('#email-password');
  const passwordToggle = root.querySelector?.('#email-password-toggle');
  if (passwordInput instanceof HTMLInputElement && passwordToggle instanceof HTMLButtonElement) {
    passwordToggle.setAttribute('aria-label', passwordInput.classList.contains('is-masked') ? t('showPassword') : t('hidePassword'));
  }
  if (typeof renderEmailProviderDetectStatus === 'function') renderEmailProviderDetectStatus();
  if (typeof renderEmailSettingsFeedback === 'function') renderEmailSettingsFeedback();
  document.querySelectorAll?.('#email-provider option').forEach((option) => {
    if (option instanceof HTMLOptionElement && option.value) option.textContent = emailProviderLabel(option.value);
  });
  document.querySelectorAll?.('[data-email-provider-option]').forEach((option) => {
    if (option instanceof HTMLButtonElement && option.value) {
      const check = option.querySelector('.email-provider-check');
      option.textContent = emailProviderLabel(option.value);
      if (check) option.prepend(check);
    }
  });
  const selectedProvider = document.getElementById('email-provider')?.value || '';
  const providerTriggerLabel = document.getElementById('email-provider-trigger-label');
  if (providerTriggerLabel instanceof HTMLElement && selectedProvider) {
    providerTriggerLabel.textContent = emailProviderLabel(selectedProvider);
  }
}
function syncSystemDateRangeTriggerLabel() {
  const select = document.querySelector('[data-system-date-range-select]');
  const trigger = document.querySelector('[data-system-date-range-trigger]');
  if (!(select instanceof HTMLSelectElement) || !(trigger instanceof HTMLButtonElement)) return;
  const selectedOption = Array.from(select.options).find((option) => option.value === select.value);
  const key = selectedOption?.getAttribute('data-i18n') || trigger.getAttribute('data-i18n') || '';
  const fallback = selectedOption?.textContent?.trim() || trigger.textContent || '';
  trigger.textContent = key ? tWithFallback(key, {}, fallback) : fallback;
  if (key) trigger.setAttribute('data-i18n', key);
}
function applyTranslations(root = document) {
  document.documentElement.lang = i18nState.language;
  document.querySelectorAll('[data-language-option]').forEach((button) => {
    const active = button.getAttribute('data-language-option') === i18nState.language;
    button.classList.toggle('is-active', active);
    button.setAttribute('aria-pressed', active ? 'true' : 'false');
  });
  root.querySelectorAll?.('[data-i18n]').forEach((node) => {
    const key = node.getAttribute('data-i18n');
    const fallback = node.textContent && node.textContent !== key ? node.textContent : '';
    node.textContent = tWithFallback(key, parseI18nVars(node), fallback);
  });
  root.querySelectorAll?.('[data-i18n-prefix]').forEach((node) => {
    const count = node.querySelector('.task-count');
    const label = t(node.getAttribute('data-i18n-prefix'));
    node.firstChild ? node.firstChild.textContent = `${label} ` : node.prepend(document.createTextNode(`${label} `));
    if (count && !node.contains(count)) node.appendChild(count);
  });
  root.querySelectorAll?.('[data-i18n-attr]').forEach((node) => {
    String(node.getAttribute('data-i18n-attr') || '').split(';').forEach((pair) => {
      const [attr, key] = pair.split(':').map((part) => part && part.trim());
      if (attr && key) node.setAttribute(attr, tWithFallback(key, {}, node.getAttribute(attr) || ''));
    });
  });
  translateTaskRuntimeText(root);
  translateSystemManagementText(root);
  translateEmailManagementText(root);
  syncSystemDateRangeTriggerLabel();
  if (typeof syncSystemUserFilterLanguage === 'function') syncSystemUserFilterLanguage();
  if (typeof refreshAverageDurationLanguage === 'function') refreshAverageDurationLanguage(root);
  if (typeof refreshRecommendedModelLabels === 'function') refreshRecommendedModelLabels(root);
  if (typeof window.refreshResultLibraryLanguage === 'function') window.refreshResultLibraryLanguage();
  document.querySelectorAll('.task-desc,.task-name-line,.task-range span,.project-source-desc-cell').forEach((node) => {
    const text = node.textContent.trim();
    if (text) node.setAttribute('title', text);
  });
}
async function setLanguage(language, options = {}) {
  const preservedExpandedGroups = typeof captureExpandedTaskGroups === 'function' ? captureExpandedTaskGroups() : new Set();
  i18nState.language = normalizeUiLanguage(language);
  if (options.persist) {
    writeStoredUiLanguage(i18nState.language);
    persistUiLanguage(i18nState.language);
  }
  const cachedMessages = i18nState.cache[i18nState.language];
  if (cachedMessages) {
    i18nState.messages = cachedMessages;
    i18nState.messagesLanguage = i18nState.language;
  }
  applyTranslations();
  const requestedLanguage = i18nState.language;
  const messages = await loadLocaleMessages(requestedLanguage);
  if (requestedLanguage !== i18nState.language) return;
  i18nState.messages = messages;
  i18nState.messagesLanguage = requestedLanguage;
  i18nState.cache[requestedLanguage] = messages;
  applyTranslations();
  window.dispatchEvent(new Event('workspace-language-changed'));
  if (typeof window.renderProjectSources === 'function') window.renderProjectSources();
  if (typeof window.renderEmailLogs === 'function') window.renderEmailLogs();
  if (typeof renderEmailTemplatePreview === 'function') renderEmailTemplatePreview();
  if (currentEmailTemplateFeedback) setEmailTemplateFeedback(currentEmailTemplateFeedback.message, currentEmailTemplateFeedback.isError);
  if (typeof renderPendingDeleteTaskModal === 'function') renderPendingDeleteTaskModal();
  if (typeof refreshHomeTaskCounters === 'function') refreshHomeTaskCounters();
  if (typeof refreshSystemTokenDashboard === 'function') refreshSystemTokenDashboard();
  if (typeof restoreExpandedTaskGroups === 'function') restoreExpandedTaskGroups(preservedExpandedGroups);
  if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView({ preserveExpandedGroups: preservedExpandedGroups });
  try {
    if (typeof renderCreateRangeCountryOptionLabels === 'function') renderCreateRangeCountryOptionLabels();
    if (typeof renderCreateRangeCountries === 'function') renderCreateRangeCountries();
    if (typeof syncCreateRangeCountryPreview === 'function') syncCreateRangeCountryPreview();
    if (typeof syncCreateTaskNamePreview === 'function') syncCreateTaskNamePreview();
    if (typeof syncCreateLanguagePreview === 'function') syncCreateLanguagePreview();
    if (typeof syncCreateRangePreview === 'function') syncCreateRangePreview();
    if (typeof syncCreateBrandPreview === 'function') syncCreateBrandPreview();
    if (typeof renderCreateAddedBrandGrid === 'function') renderCreateAddedBrandGrid();
    if (typeof syncBrandPresetSelection === 'function') syncBrandPresetSelection();
    if (typeof refreshExtraMappingUploadLanguage === 'function') refreshExtraMappingUploadLanguage();
    if (typeof renderCreatePlatformCards === 'function' && createPlatformGrid?.querySelector?.('.platform-empty')) renderCreatePlatformCards();
    if (typeof applyScheduleFrequencyValues === 'function') applyScheduleFrequencyValues(selectedScheduleFrequencies());
    if (typeof refreshCreateApiSummary === 'function') refreshCreateApiSummary();
  if (typeof renderDraftAutosaveState === 'function') renderDraftAutosaveState();
  if (typeof renderCreateConfigAlertText === 'function') renderCreateConfigAlertText();
    if (typeof refreshRunningLanguageText === 'function') refreshRunningLanguageText();
  if (typeof setEmailNotificationEnabled === 'function') setEmailNotificationEnabled(isEmailNotificationEnabled());
  if (typeof filterSystemUserRows === 'function') filterSystemUserRows();
  } catch (error) {}
}
document.querySelectorAll('[data-language-option]').forEach((button) => {
  button.addEventListener('click', () => setLanguage(button.getAttribute('data-language-option'), { persist: true }));
});
const initialUiLanguage = readStoredUiLanguage();
writeStoredUiLanguage(initialUiLanguage);
let initialLanguageApplied = false;
function applyInitialLanguage() {
  if (initialLanguageApplied) return;
  initialLanguageApplied = true;
  setLanguage(initialUiLanguage);
}

(function initProjectSourcePanel() {
  const tabs = Array.from(document.querySelectorAll('[data-project-country]'));
  const list = document.getElementById('project-source-list');
  const countNode = document.getElementById('project-source-count');
  const urlCountLabelNode = document.getElementById('project-source-url-count-label');
  const cardTitleNode = document.getElementById('project-source-card-title');
  const input = document.getElementById('project-source-input');
  const batchInput = document.getElementById('project-source-batch-input');
  const addButton = document.getElementById('project-source-add');
  const focusAddButton = document.getElementById('project-source-focus-add');
  const uploadButton = document.getElementById('project-source-upload');
  const addModeTabs = Array.from(document.querySelectorAll('[data-project-add-mode]'));
  if (!list || !tabs.length) return;

  const countryLabels = {
    us: '美国',
    gb: '英国',
    jp: '日本',
    de: '德国',
    fr: '法国',
    it: '意大利',
    es: '西班牙',
    br: '巴西',
    mx: '墨西哥',
    nl: '荷兰',
    pl: '波兰',
    my: '马来西亚',
    sg: '新加坡',
    vn: '越南',
    kr: '韩国',
    au: '澳大利亚',
    tr: '土耳其',
    cn: '中国',
    id: '印度尼西亚',
    th: '泰国',
    ph: '菲律宾',
  };
  const countryI18nKeys = {
    us: 'countryUnitedStates',
    gb: 'countryUnitedKingdom',
    jp: 'countryJapan',
    de: 'countryGermany',
    fr: 'countryFrance',
    it: 'countryItaly',
    es: 'countrySpain',
    br: 'countryBrazil',
    mx: 'countryMexico',
    nl: 'countryNetherlands',
    pl: 'countryPoland',
    my: 'countryMalaysia',
    sg: 'countrySingapore',
    vn: 'countryVietnam',
    kr: 'countrySouthKorea',
    au: 'countryAustralia',
    tr: 'countryTurkey',
    cn: 'countryChina',
    id: 'countryIndonesia',
    th: 'countryThailand',
    ph: 'countryPhilippines',
  };
  const projectSourceText = (key, vars = {}) => t(key, vars);
  const projectCountryLabel = (countryCode) => projectSourceText(countryI18nKeys[countryCode] || '') || countryLabels[countryCode] || projectSourceText('currentCountry');
  const projectSourceDescription = (value) => {
    const text = String(value || '').trim();
    if (!text || text === '目标搜索网址' || text === 'Target Search URL') return projectSourceText('defaultSearchUrlDescription');
    if (text === '手动添加 · 目标搜索网址' || text === 'Manual Add · Target Search URL') return projectSourceText('manualTargetSearchUrlDescription');
    return text;
  };
  const extractProjectSourceUrl = (value) => {
    const text = String(value || '').trim();
    const markdownMatch = text.match(/\[[^\]]*]\((https?:\/\/[^)\s]+)\)/i);
    return markdownMatch ? markdownMatch[1] : text;
  };
  const normalizeProjectSourcePayload = (payload) => {
    const normalized = {};
    Object.keys(countryLabels).forEach((countryCode) => {
      const rawItems = payload && Array.isArray(payload[countryCode]) ? payload[countryCode] : [];
      normalized[countryCode] = rawItems.map((item) => {
        if (typeof item === 'string') {
          return { url: extractProjectSourceUrl(item), description: '目标搜索网址' };
        }
        return {
          url: extractProjectSourceUrl(item?.url || item?.source_url || ''),
          description: String(item?.description || '目标搜索网址'),
          favicon: String(item?.favicon || ''),
          domain: String(item?.domain || ''),
          website_name: String(item?.website_name || ''),
          brand: String(item?.brand || ''),
          source_type: String(item?.source_type || ''),
          country: String(item?.country || ''),
          created_time: String(item?.created_time || ''),
          created_by: String(item?.created_by || ''),
        };
      }).filter((item) => item.url);
    });
    return normalized;
  };
  const applyProjectSourcesPayload = (payload) => {
    const normalized = normalizeProjectSourcePayload(payload);
    Object.keys(countryLabels).forEach((countryCode) => {
      sourcesByCountry[countryCode] = normalized[countryCode] || [];
    });
    savedSources = {};
  };
  const sourcesByCountry = normalizeProjectSourcePayload(workspaceProjectSources);
  let savedSources = {};
  const sourceSignature = (code) => JSON.stringify((sourcesByCountry[code] || []).map((item) => [item.url || item, item.description || '']));
  let activeCountry = 'jp';
  let expanded = true;
  let addMode = 'batch';
  let editingOriginalUrl = '';
  let pendingDeleteSource = null;

  // 2026-12-16 第三轮：没有自己图标的新闻站（原来是「NET」「YAH」这种三字母彩块）改成和平台图标同尺寸的灰蓝小方块，只写一个首字母
  // 取主域名（去掉子域名和 co.jp / com.br 这类后缀）的首字母：edition.cnn.com → C，news.yahoo.co.jp → Y
  const SECOND_LEVEL_SUFFIXES = new Set(['co', 'com', 'ne', 'or', 'ac', 'go', 'gov', 'org', 'net', 'edu']);
  function projectSourceHostKey(value) {
    try {
      const host = new URL(value).hostname.toLowerCase().replace(/^www\./, '').replace(/^m\./, '');
      return host.replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
    } catch (error) {
      return '';
    }
  }
  function projectSourceMonogram(value) {
    try {
      const labels = new URL(value).hostname.toLowerCase().split('.').filter(Boolean);
      let suffixLength = 1;
      if (labels.length >= 3 && labels[labels.length - 1].length === 2 && SECOND_LEVEL_SUFFIXES.has(labels[labels.length - 2])) suffixLength = 2;
      const main = labels[labels.length - suffixLength - 1] || labels[0] || '';
      return (main.match(/[a-z0-9]/) || [''])[0].toUpperCase();
    } catch (error) {
      return '';
    }
  }
  // 删除确认框里用同一个首字母小方块（那里是 <img>）
  function projectSourceMonogramDataUrl(letter) {
    const safe = String(letter || '').trim().slice(0, 1).replace(/[^A-Za-z0-9]/g, '');
    if (!safe) return projectSourceFallbackLogo;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#eef2f7"/><text x="32" y="42" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="30" font-weight="600" fill="#475467">${safe}</text></svg>`;
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  }
  function projectSourceLogoMarkup(url) {
    const hostKey = projectSourceHostKey(url);
    const monogram = projectSourceMonogram(url);
    // 落到「按域名生成」的那张图（没有专门的平台图标）就用首字母小方块
    if (hostKey && monogram) {
      try {
        if (platformLogoKey(new URL(url).hostname) === hostKey) {
          return `<span class="project-source-logo is-monogram" aria-hidden="true">${escapeHtml(monogram)}</span>`;
        }
      } catch (error) {}
    }
    const logoUrl = projectSourceStaticDefaultLogoUrl(url);
    const logoFallbacks = projectSourceLogoFallbacks(url, logoUrl);
    return `<img class="project-source-logo" src="${escapeHtml(logoUrl)}" alt="" loading="lazy" data-logo-fallbacks="${escapeHtml(JSON.stringify(logoFallbacks))}" onerror="advanceProjectSourceLogoFallback(this);">`;
  }
  // 描述末尾的「（官方资讯/企业新闻…）」整段一起换行，不会只剩一两个字掉到下一行
  function projectSourceDescMarkup(description) {
    const text = String(description || '');
    const match = text.match(/^(.*?\S)\s*(（[^（）]*）|\([^()]*\))$/);
    if (!match) return escapeHtml(text);
    return `${escapeHtml(match[1])}<span class="project-source-desc-note">${escapeHtml(match[2])}</span>`;
  }

  function sourceRowMarkup(item, index) {
    const url = typeof item === 'string' ? item : item.url;
    const description = projectSourceDescription(typeof item === 'string' ? '目标搜索网址' : (item.description || '目标搜索网址'));
    const linkText = url || projectSourceText('enterUrl');
    return `
      <tr data-project-source-row data-project-url="${escapeHtml(url)}" data-project-index="${index}">
        <td><div class="project-source-url">${projectSourceLogoMarkup(url)}<a class="project-source-url-link" href="${escapeHtml(url || '#')}" target="_blank" rel="noopener noreferrer">${escapeHtml(linkText)}</a></div></td>
        <td class="project-source-desc-cell">${projectSourceDescMarkup(description)}</td>
        <td>
          <div class="project-source-row-actions">
            <button class="project-source-icon" type="button" data-project-edit aria-label="${escapeHtml(projectSourceText('editWebsite'))}"><svg viewBox="0 0 24 24"><path d="M12 20h9"></path><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"></path></svg></button>
            <button class="project-source-icon danger" type="button" data-project-delete aria-label="${escapeHtml(projectSourceText('deleteWebsite'))}"><svg viewBox="0 0 24 24"><path d="M4 7h16"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M6 7l1 14h10l1-14"></path><path d="M9 7V4h6v3"></path></svg></button>
          </div>
        </td>
      </tr>
    `;
  }

  function insertRowMarkup(index) {
    return `
      <tr class="project-source-insert-row">
        <td colspan="3">
          <div class="project-source-insert-line"></div>
          <button class="project-source-insert-btn" type="button" data-project-insert-index="${index}" aria-label="${escapeHtml(projectSourceText('insertWebsite'))}">+</button>
        </td>
      </tr>
    `;
  }

  const projectSourceFallbackLogo = `${staticAssetBaseUrl}platform-logos/default.svg`;

  function projectSourceLogoUrl(value) {
    return projectSourceStaticDefaultLogoUrl(value);
  }

  function projectSourceStaticDefaultLogoUrl(value) {
    try {
      const parsed = new URL(value);
      return `${staticAssetBaseUrl}platform-logos/${platformLogoFileName(platformLogoKey(parsed.hostname))}`;
    } catch (error) {
      return projectSourceFallbackLogo;
    }
  }

  function projectSourceLogoFallbacks(value, currentLogo = '') {
    return Array.from(new Set([currentLogo || projectSourceStaticDefaultLogoUrl(value), projectSourceFallbackLogo].filter(Boolean)));
  }

  function advanceProjectSourceLogoFallback(img) {
    if (!(img instanceof HTMLImageElement)) return;
    let fallbacks = [];
    try {
      fallbacks = JSON.parse(img.dataset.logoFallbacks || '[]');
    } catch (error) {
      fallbacks = [];
    }
    const currentIndex = Number.parseInt(img.dataset.logoFallbackIndex || '0', 10);
    const nextIndex = Number.isFinite(currentIndex) ? currentIndex + 1 : 1;
    if (fallbacks[nextIndex]) {
      img.dataset.logoFallbackIndex = String(nextIndex);
      img.src = fallbacks[nextIndex];
      img.classList.toggle('is-fallback', fallbacks[nextIndex] === projectSourceFallbackLogo);
      return;
    }
    img.onerror = null;
    img.src = projectSourceFallbackLogo;
    img.classList.add('is-fallback');
  }
  window.advanceProjectSourceLogoFallback = advanceProjectSourceLogoFallback;

  function normalizeProjectUrl(value) {
    const text = String(value || '').trim();
    if (!text) return '';
    try {
      const url = new URL(/^https?:\/\//i.test(text) ? text : `https://${text}`);
      return url.href.replace(/\/$/, '');
    } catch (error) {
      return '';
    }
  }

  function setProjectSourceFeedback(message, state = 'neutral') {
    if (!exportFeedback) return;
    exportFeedback.classList.remove('is-neutral', 'is-testing', 'is-success', 'is-warning', 'is-info', 'is-failed');
    exportFeedback.classList.add(`is-${state || 'neutral'}`);
    exportFeedback.textContent = message || '';
  }

  function findProjectSourceItem(sourceUrl, sourceIndex = -1) {
    const sources = sourcesByCountry[activeCountry] || [];
    if (sourceIndex >= 0 && sources[sourceIndex]) return sources[sourceIndex];
    return sources.find((item) => item.url === sourceUrl) || null;
  }

  // 2026-12-16 第三轮：编辑网址时图标不变；输入框是和别处一样的圆角细边；后面跟「保存」「取消」。
  // 回车 / 点保存 = 保存，Esc / 点取消 = 不改；和原来一样，点到别处也算保存（不会悄悄丢掉改动）
  function beginInlineProjectSourceEdit(row) {
    const currentUrl = row.dataset.projectUrl || '';
    const sourceIndex = Number(row.dataset.projectIndex || '-1');
    const urlWrap = row.querySelector('.project-source-url');
    const link = row.querySelector('.project-source-url-link');
    if (!urlWrap || !link || urlWrap.querySelector('.project-source-url-edit')) return;
    const editInput = document.createElement('input');
    editInput.className = 'project-source-url-edit';
    editInput.type = 'url';
    editInput.value = currentUrl;
    editInput.placeholder = projectSourceText('enterUrl');
    editInput.setAttribute('aria-label', projectSourceText('editWebsite'));
    const actions = document.createElement('span');
    actions.className = 'project-source-edit-actions';
    actions.innerHTML = `<button class="project-source-edit-btn is-primary" type="button" data-project-edit-save>${escapeHtml(t('save'))}</button><button class="project-source-edit-btn" type="button" data-project-edit-cancel>${escapeHtml(t('cancel'))}</button>`;
    link.replaceWith(editInput);
    editInput.after(actions);
    row.classList.add('is-editing');
    editInput.focus();
    editInput.select();

    let closed = false;
    const cancelInlineEdit = () => {
      if (closed) return;
      closed = true;
      const sources = sourcesByCountry[activeCountry] || [];
      // 刚插入的空行没填就取消：这一行一起去掉
      if (!currentUrl && sourceIndex >= 0 && sources[sourceIndex] && !sources[sourceIndex].url) sources.splice(sourceIndex, 1);
      renderProjectSources();
      setProjectSourceFeedback('', 'neutral');
    };
    const saveInlineEdit = () => {
      if (closed) return;
      closed = true;
      const nextUrl = normalizeProjectUrl(editInput.value);
      const normalizedCurrentUrl = normalizeProjectUrl(currentUrl);
      const sources = sourcesByCountry[activeCountry] || [];
      const sourceItem = findProjectSourceItem(currentUrl, sourceIndex);
      if (!nextUrl) {
        if (!currentUrl && sourceIndex >= 0) {
          sources.splice(sourceIndex, 1);
        }
        renderProjectSources();
        setProjectSourceFeedback(projectSourceText('validUrlRequired'), 'failed');
        return;
      }
      if (nextUrl !== normalizedCurrentUrl && sources.some((item, index) => index !== sourceIndex && normalizeProjectUrl(item.url) === nextUrl)) {
        renderProjectSources();
        setProjectSourceFeedback(projectSourceText('duplicateUrlChange'), 'failed');
        return;
      }
      if (sourceItem) {
        sourceItem.url = nextUrl;
        sourceItem.description = nextUrl === normalizedCurrentUrl ? sourceItem.description : '';
      }
      renderProjectSources();
      setProjectSourceFeedback(nextUrl === normalizedCurrentUrl ? projectSourceText('urlUnchanged') : projectSourceText('urlUpdatedWaiting'), nextUrl === normalizedCurrentUrl ? 'neutral' : 'warning');
    };

    // 按钮按下时不让输入框先失焦，点击再执行保存 / 取消
    actions.addEventListener('mousedown', (event) => event.preventDefault());
    actions.querySelector('[data-project-edit-save]')?.addEventListener('click', saveInlineEdit);
    actions.querySelector('[data-project-edit-cancel]')?.addEventListener('click', cancelInlineEdit);
    editInput.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        saveInlineEdit();
      }
      if (event.key === 'Escape') {
        event.preventDefault();
        cancelInlineEdit();
      }
    });
    // 焦点离开输入框和两个按钮才算「点到别处」；在输入框和按钮之间切换（含 Tab）不触发保存
    urlWrap.addEventListener('focusout', () => {
      window.setTimeout(() => {
        if (closed || urlWrap.contains(document.activeElement)) return;
        saveInlineEdit();
      }, 0);
    });
  }

  function syncProjectSourceTools() {
    if (savedSources[activeCountry] === undefined) savedSources[activeCountry] = sourceSignature(activeCountry);
    if (focusAddButton instanceof HTMLButtonElement) focusAddButton.disabled = savedSources[activeCountry] === sourceSignature(activeCountry);
    const keyword = String(document.getElementById('project-source-search')?.value || '').trim().toLowerCase();
    list.querySelectorAll('[data-project-source-row]').forEach((row) => {
      row.hidden = Boolean(keyword) && !(window.GXUI?.matches ? window.GXUI.matches(row.textContent, keyword) : row.textContent.toLowerCase().includes(keyword));
    });
    list.querySelectorAll('.project-source-insert-row').forEach((row) => { row.hidden = Boolean(keyword); });
  }

  function renderProjectSources() {
    renderProjectSourceRows();
    syncProjectSourceTools();
  }

  function renderProjectSourceRows() {
    const sources = sourcesByCountry[activeCountry] || [];
    const countryLabel = projectCountryLabel(activeCountry);
    if (!sources.length) {
      list.innerHTML = `<tr><td class="project-source-empty-cell" colspan="3">${escapeHtml(projectSourceText('noCountryUrls', { country: countryLabel }))}</td></tr>`;
      setText(countNode, '0');
      setText(urlCountLabelNode, projectSourceText('urlCount', { count: 0 }));
      setText(cardTitleNode, projectSourceText('countryTargetSearchUrl', { country: countryLabel }));
      return;
    }
    const visibleEntries = (expanded ? sources : sources.slice(0, 5))
      .map((item, index) => ({ item, index }));
    list.innerHTML = visibleEntries
      .map((entry) => insertRowMarkup(entry.index) + sourceRowMarkup(entry.item, entry.index))
      .join('') + insertRowMarkup(visibleEntries.length);
    setText(countNode, String(sources.length));
    setText(urlCountLabelNode, projectSourceText('urlCount', { count: sources.length }));
    setText(cardTitleNode, projectSourceText('countryTargetSearchUrl', { country: countryLabel }));
  }
  window.renderProjectSources = renderProjectSources;
  document.getElementById('project-source-search')?.addEventListener('input', syncProjectSourceTools);

  function sourceDeleteSummary(row, sourceItem, sourceIndex) {
    const currentUrl = row?.dataset?.projectUrl || sourceItem?.url || '';
    const description = sourceItem?.description
      || row?.querySelector?.('.project-source-desc-cell')?.textContent
      || projectSourceText('defaultSearchUrlDescription');
    const logo = row?.querySelector?.('.project-source-logo');
    const logoSrc = logo instanceof HTMLImageElement
      ? logo.getAttribute('src') || ''
      : (logo?.classList?.contains('is-monogram') ? projectSourceMonogramDataUrl(logo.textContent) : projectSourceLogoUrl(currentUrl));
    return {
      country: activeCountry,
      index: sourceIndex,
      url: currentUrl,
      description: String(description || '').trim() || projectSourceText('defaultSearchUrlDescription'),
      logoSrc: logoSrc || projectSourceFallbackLogo,
    };
  }

  function hideDeleteSourceModal() {
    if (deleteSourceModal instanceof HTMLElement) deleteSourceModal.classList.add('hidden');
    if (deleteSourceError instanceof HTMLElement) setText(deleteSourceError, '');
    if (deleteSourceConfirm instanceof HTMLButtonElement) deleteSourceConfirm.disabled = false;
    pendingDeleteSource = null;
  }

  function showDeleteSourceModal(row) {
    if (!(deleteSourceModal instanceof HTMLElement) || !(row instanceof HTMLElement)) return;
    const sourceIndex = Number(row.dataset.projectIndex || '-1');
    const currentUrl = row.dataset.projectUrl || '';
    const sourceItem = findProjectSourceItem(currentUrl, sourceIndex);
    pendingDeleteSource = sourceDeleteSummary(row, sourceItem, sourceIndex);
    if (deleteSourceLogo instanceof HTMLImageElement) {
      deleteSourceLogo.src = pendingDeleteSource.logoSrc || projectSourceFallbackLogo;
      deleteSourceLogo.onerror = () => {
        deleteSourceLogo.onerror = null;
        deleteSourceLogo.src = projectSourceFallbackLogo;
      };
    }
    setText(deleteSourceUrl, pendingDeleteSource.url || projectSourceText('emptyUrl'));
    setText(deleteSourceMeta, projectSourceText('countryTargetSearchUrlMeta', { country: projectCountryLabel(pendingDeleteSource.country), description: projectSourceDescription(pendingDeleteSource.description) }));
    setText(deleteSourceError, '');
    deleteSourceModal.classList.remove('hidden');
    if (deleteSourceCancel instanceof HTMLButtonElement) deleteSourceCancel.focus({ preventScroll: true });
  }

  function confirmDeleteSource() {
    if (!pendingDeleteSource) return;
    const { country, index, url } = pendingDeleteSource;
    const sources = sourcesByCountry[country] || [];
    if (index >= 0 && sources[index]) {
      sourcesByCountry[country] = sources.filter((item, itemIndex) => itemIndex !== index);
    } else {
      sourcesByCountry[country] = sources.filter((item) => String(item.url || '') !== url);
    }
    if (country === activeCountry) renderProjectSources();
    hideDeleteSourceModal();
    setProjectSourceFeedback(projectSourceText('websiteRemovedSaveToApply'), 'warning');
  }

  [deleteSourceClose, deleteSourceCancel].forEach((button) => {
    if (button instanceof HTMLButtonElement) button.addEventListener('click', hideDeleteSourceModal);
  });
  if (deleteSourceModal instanceof HTMLElement) {
    deleteSourceModal.addEventListener('click', (event) => {
      if (event.target === deleteSourceModal) hideDeleteSourceModal();
    });
  }
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && deleteSourceModal instanceof HTMLElement && !deleteSourceModal.classList.contains('hidden')) {
      hideDeleteSourceModal();
    }
  });
  if (deleteSourceConfirm instanceof HTMLButtonElement) {
    deleteSourceConfirm.addEventListener('click', () => {
      deleteSourceConfirm.disabled = true;
      try {
        confirmDeleteSource();
      } catch (error) {
        setText(deleteSourceError, error instanceof Error ? t(error.message) : projectSourceText('websiteDeleteFailed'));
        deleteSourceConfirm.disabled = false;
      }
    });
  }

  function hideResetSourceModal() {
    if (resetSourceModal instanceof HTMLElement) resetSourceModal.classList.add('hidden');
    if (resetSourceError instanceof HTMLElement) setText(resetSourceError, '');
    if (resetSourceConfirm instanceof HTMLButtonElement) resetSourceConfirm.disabled = false;
  }

  function showResetSourceModal() {
    if (!(resetSourceModal instanceof HTMLElement)) return;
    setText(resetSourceError, '');
    resetSourceModal.classList.remove('hidden');
    if (resetSourceCancel instanceof HTMLButtonElement) resetSourceCancel.focus({ preventScroll: true });
  }

  async function resetProjectSourcesToDefaults() {
    if (resetSourceConfirm instanceof HTMLButtonElement) resetSourceConfirm.disabled = true;
    setText(resetSourceError, '');
    try {
      const response = await fetch('/api/project-sources/defaults', {
        method: 'POST',
        headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ country: activeCountry }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || projectSourceText('restoreDefaultFailed'));
      }
      if (payload.sources_by_country && typeof payload.sources_by_country === 'object') applyProjectSourcesPayload(payload.sources_by_country);
      expanded = true;
      renderProjectSources();
      hideResetSourceModal();
      setProjectSourceFeedback(projectSourceText('defaultWebsitesRestored'), 'warning');
    } catch (error) {
      setText(resetSourceError, error instanceof Error ? t(error.message) : projectSourceText('restoreDefaultFailed'));
    } finally {
      if (resetSourceConfirm instanceof HTMLButtonElement) resetSourceConfirm.disabled = false;
    }
  }

  [resetSourceClose, resetSourceCancel].forEach((button) => {
    if (button instanceof HTMLButtonElement) button.addEventListener('click', hideResetSourceModal);
  });
  if (resetSourceModal instanceof HTMLElement) {
    resetSourceModal.addEventListener('click', (event) => {
      if (event.target === resetSourceModal) hideResetSourceModal();
    });
  }
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && resetSourceModal instanceof HTMLElement && !resetSourceModal.classList.contains('hidden')) {
      hideResetSourceModal();
    }
  });
  if (resetSourceConfirm instanceof HTMLButtonElement) {
    resetSourceConfirm.addEventListener('click', resetProjectSourcesToDefaults);
  }

  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      activeCountry = tab.dataset.projectCountry || 'us';
      expanded = true;
      tabs.forEach((item) => {
        const active = item === tab;
        item.classList.toggle('is-active', active);
        item.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      list.classList.add('is-switching');
      window.setTimeout(() => {
        renderProjectSources();
        window.requestAnimationFrame(() => list.classList.remove('is-switching'));
      }, 100);
    });
  });

  addModeTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      addMode = tab.dataset.projectAddMode || 'single';
      addModeTabs.forEach((item) => {
        const active = item === tab;
        item.classList.toggle('is-active', active);
        item.setAttribute('aria-selected', active ? 'true' : 'false');
      });
      if (input instanceof HTMLInputElement) {
        input.classList.toggle('hidden', addMode !== 'single');
        input.placeholder = projectSourceText('projectSourceInputPlaceholder');
      }
      if (batchInput instanceof HTMLTextAreaElement) {
        batchInput.classList.toggle('hidden', addMode !== 'batch');
      }
    });
  });

  async function saveProjectSources(button = null, successMessage = projectSourceText('settingsSaved')) {
    if (button instanceof HTMLButtonElement) button.disabled = true;
    try {
      const response = await fetch('/api/project-sources', {
        method: 'POST',
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          country: activeCountry,
          sources: sourcesByCountry[activeCountry] || [],
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || projectSourceText('saveConfigFailed'));
      }
      if (payload.sources_by_country && typeof payload.sources_by_country === 'object') applyProjectSourcesPayload(payload.sources_by_country);
      renderProjectSources();
      setProjectSourceFeedback(successMessage, 'success');
    } catch (error) {
      setProjectSourceFeedback(error instanceof Error ? t(error.message) : projectSourceText('saveConfigFailed'), 'failed');
    } finally {
      if (button instanceof HTMLButtonElement) button.disabled = false;
      syncProjectSourceTools();
    }
  }

  if (focusAddButton instanceof HTMLButtonElement) {
    focusAddButton.addEventListener('click', () => {
      saveProjectSources(focusAddButton);
    });
  }

  if (uploadButton instanceof HTMLButtonElement && input instanceof HTMLInputElement) {
    uploadButton.addEventListener('click', () => {
      showResetSourceModal();
    });
  }

  if (addButton instanceof HTMLButtonElement && input instanceof HTMLInputElement) {
    addButton.addEventListener('click', async () => {
      const rawValue = addMode === 'batch' && batchInput instanceof HTMLTextAreaElement
        ? batchInput.value
        : input.value;
      if (addMode === 'single' && !String(rawValue || '').trim()) {
        setProjectSourceFeedback(projectSourceText('enterUrl'), 'failed');
        return;
      }
      if (addMode === 'single') {
        const originalLabel = addButton.textContent;
        addButton.disabled = true;
        addButton.textContent = projectSourceText('adding');
        setProjectSourceFeedback(projectSourceText('detectingUrl'), 'testing');
        try {
          const response = await fetch('/api/project-sources/add', {
            method: 'POST',
            headers: {
              'Accept': 'application/json',
              'Content-Type': 'application/json',
            },
            body: JSON.stringify({
              country: activeCountry,
              url: rawValue,
            }),
          });
          const payload = await response.json().catch(() => ({}));
          if (!response.ok || !payload.ok) {
            throw new Error(payload.error || projectSourceText('websiteAddFailed'));
          }
          if (payload.sources_by_country && typeof payload.sources_by_country === 'object') {
            applyProjectSourcesPayload(payload.sources_by_country);
          } else if (payload.source) {
            const sources = sourcesByCountry[activeCountry] || (sourcesByCountry[activeCountry] = []);
            sources.push(payload.source);
          }
          input.value = '';
          expanded = true;
          renderProjectSources();
          setProjectSourceFeedback(t(payload.message || 'websiteAdded'), 'success');
        } catch (error) {
          setProjectSourceFeedback(error instanceof Error ? t(error.message) : projectSourceText('websiteAddFailed'), 'failed');
        } finally {
          addButton.disabled = false;
          addButton.textContent = originalLabel || projectSourceText('addWebsiteWithPlus');
        }
        return;
      }
      if (addMode === 'batch' && !String(rawValue || '').trim()) {
        setProjectSourceFeedback(projectSourceText('enterUrl'), 'failed');
        return;
      }
      const originalLabel = addButton.textContent;
      addButton.disabled = true;
      addButton.textContent = projectSourceText('processing');
      setProjectSourceFeedback(projectSourceText('detectingBatchUrls'), 'testing');
      try {
        const response = await fetch('/api/project-sources/batch-add', {
          method: 'POST',
          headers: {
            'Accept': 'application/json',
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            country: activeCountry,
            urls: rawValue,
          }),
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok || !payload.ok) {
          throw new Error(payload.error || projectSourceText('batchAddWebsiteFailed'));
        }
        if (payload.sources_by_country && typeof payload.sources_by_country === 'object') applyProjectSourcesPayload(payload.sources_by_country);
        if (batchInput instanceof HTMLTextAreaElement) batchInput.value = '';
        expanded = true;
        renderProjectSources();
        const result = payload.result || {};
        let message = t(payload.message || 'websiteProcessingComplete');
        if (Array.isArray(result.failures) && result.failures.length) {
          const details = result.failures.slice(0, 3).map((item) => `${item.url}: ${t(item.reason)}`).join(i18nState.language === 'en-US' ? '; ' : '；');
          message += `${i18nState.language === 'en-US' ? '. ' : '。'}${projectSourceText('failureDetails', { details, more: result.failures.length > 3 ? '...' : '' })}`;
        }
        const addedCount = Number(result.added || 0);
        const failedCount = Number(result.failed || 0);
        const existingCount = Number(result.existing || 0);
        const batchState = failedCount > 0 && addedCount === 0
          ? 'failed'
          : failedCount > 0
            ? 'warning'
            : addedCount > 0
              ? 'success'
              : existingCount > 0
                ? 'neutral'
                : 'info';
        setProjectSourceFeedback(message, batchState);
      } catch (error) {
        setProjectSourceFeedback(error instanceof Error ? t(error.message) : projectSourceText('batchAddWebsiteFailed'), 'failed');
      } finally {
        addButton.disabled = false;
        addButton.textContent = originalLabel || projectSourceText('addWebsiteWithPlus');
      }
    });
  }

  async function refreshProjectSourcesFromServer() {
    try {
      const response = await fetch('/api/project-sources', {
        method: 'GET',
        headers: { 'Accept': 'application/json' },
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || !payload.ok || !payload.sources_by_country || typeof payload.sources_by_country !== 'object') return;
      applyProjectSourcesPayload(payload.sources_by_country);
      renderProjectSources();
    } catch (error) {}
  }

  list.addEventListener('click', (event) => {
    const insertButton = event.target?.closest?.('[data-project-insert-index]');
    if (insertButton) {
      const insertIndex = Number(insertButton.dataset.projectInsertIndex || '0');
      const sources = sourcesByCountry[activeCountry] || (sourcesByCountry[activeCountry] = []);
      sources.splice(Math.max(0, Math.min(insertIndex, sources.length)), 0, {
        url: '',
        description: '手动添加 · 目标搜索网址',
      });
      expanded = true;
      renderProjectSources();
      const nextRow = list.querySelector(`[data-project-source-row][data-project-index="${insertIndex}"]`);
      if (nextRow) beginInlineProjectSourceEdit(nextRow);
      setProjectSourceFeedback(projectSourceText('blankRowInserted'), 'warning');
      return;
    }
    const row = event.target?.closest?.('[data-project-source-row]');
    if (!row) return;
    const currentUrl = row.dataset.projectUrl || '';
    const sourceIndex = Number(row.dataset.projectIndex || '-1');
    if (event.target?.closest?.('[data-project-delete]')) {
      showDeleteSourceModal(row);
    } else if (event.target?.closest?.('[data-project-edit]')) {
      // 另一行还开着编辑框就先收起（没点保存的改动不算数），再打开这一行
      let targetRow = row;
      const openEditor = list.querySelector('.project-source-url-edit');
      if (openEditor && !row.contains(openEditor)) {
        renderProjectSources();
        targetRow = list.querySelector(`[data-project-source-row][data-project-index="${sourceIndex}"]`) || row;
      }
      beginInlineProjectSourceEdit(targetRow);
      setProjectSourceFeedback(projectSourceText('editingWebsite'), 'testing');
    }
  });

  renderProjectSources();
  refreshProjectSourcesFromServer();
}());
let userApiConfigured = initialApiConfigured;
let pendingRunAfterIntercept = false;
let lastApiTestResult = null;
const userExportProgress = {};
const activeCrawlerJobs = new Map();
const deletedCrawlerJobIds = new Set();
const taskLastAppliedVersions = new Map();
const finalizedCrawlerJobs = new Set();
let currentRunningArticleSource = '';
let currentRunningArticleCount = 0;
let currentRunningBriefingDownloadUrl = '';
let currentRunningSummaryExcelDownloadUrl = '';
let runningDisplayedPercent = 0;
let runningStepMaxIndex = 0;
let pendingDeleteUserRow = null;
let runningStartedAtMs = 0;
// 后端按历史耗时估的剩余秒数；没有时才用进度直线推算
let runningServerRemaining = 0;
let currentRunningJobId = '';
const runningAiElapsed = document.getElementById('running-ai-elapsed');
const runningAiModel = document.getElementById('running-ai-model');
const runningAiTokenTotal = document.getElementById('running-ai-token-total');
const runningAiTokenBreakdown = document.getElementById('running-ai-token-breakdown');

function classifyExportFeedbackState(value) {
  const text = String(value || '');
  if (!text) return 'neutral';
  const busy = /正在|处理中|下载中/.test(text);
  if (busy && !/失败|错误/.test(text)) return 'testing';
  // 先判结果，再按动词猜“进行中”：否则“生成失败”“已生成”都会因为带“生成”被当成进行中
  if (/失败|错误|未通过|无法|不能|请先|请至少|请输入|不存在|重复|已存在|无效|重试|为空/.test(text)) return 'failed';
  if (/注意|需要人工复核|需复核|警告|未解析/.test(text)) return 'warning';
  if (/成功|已保存|已添加|已更新|已删除|已移除|已复制|已下载|已生成|已开始下载|已补全|已重置|已插入|已同步|已刷新/.test(text)) return 'success';
  if (/未变更|等待匹配|未测试/.test(text)) return 'neutral';
  if (/检测|生成|准备|刷新|编辑|补全/.test(text)) return 'testing';
  return 'info';
}

function applyExportFeedbackState(value) {
  if (!exportFeedback) return;
  exportFeedback.classList.remove('is-neutral', 'is-testing', 'is-success', 'is-warning', 'is-info', 'is-failed');
  exportFeedback.classList.add(`is-${classifyExportFeedbackState(value)}`);
}

function applyBrandFeedbackState(value) {
  if (!brandFeedback) return;
  brandFeedback.classList.remove('is-neutral', 'is-testing', 'is-success', 'is-warning', 'is-info', 'is-failed');
  brandFeedback.classList.add(`is-${classifyExportFeedbackState(value)}`);
}

function setText(node, value) {
  if (!node) return;
  if (node === exportFeedback) applyExportFeedbackState(value);
  if (node === brandFeedback) applyBrandFeedbackState(value);
  node.textContent = value || '';
}

function markInputAsNonCredential(input) {
  if (!(input instanceof HTMLInputElement)) return;
  input.autocomplete = 'off';
  input.autocapitalize = 'off';
  input.spellcheck = false;
  input.setAttribute('data-lpignore', 'true');
  input.setAttribute('data-1p-ignore', '');
}

document.querySelectorAll('.mapping-inline-input').forEach(markInputAsNonCredential);

if (createMappingSlot && mappingVisual) {
  createMappingSlot.appendChild(mappingVisual);
  mappingVisual.removeAttribute('data-user-module');
  mappingVisual.classList.remove('user-module');
  mappingVisual.hidden = false;
}

if (mappingSheet && mappingTemplateActions) {
  mappingSheet.insertAdjacentElement('afterend', mappingTemplateActions);
}

function selectedMappingCountryCode() {
  const createCountry = typeof selectedCreateCountryCode === 'function' ? selectedCreateCountryCode() : '';
  if (document.getElementById('create-range-country-trigger')) {
    return String(createCountry || '').trim();
  }
  const countrySelect = document.getElementById('user-country-select');
  const selectCountry = countrySelect instanceof HTMLSelectElement ? String(countrySelect.value || '').trim() : '';
  return String(createCountry || selectCountry || activeMappingCountryCode || currentCountryCode || '').trim();
}

function updateMappingTemplateDownloadUrl(countryCode = selectedMappingCountryCode()) {
  if (mappingTemplateDownload instanceof HTMLAnchorElement) {
    const params = new URLSearchParams({ country_code: countryCode || '' });
    if (typeof selectedBrandPreset !== 'undefined') params.set('preset_type', selectedBrandPreset || 'ecommerce_nps');
    const scopedMappingConfig = taskMappingConfigForCurrentContext();
    const mappingJson = scopedMappingConfig ? JSON.stringify(scopedMappingConfig) : '';
    if (mappingJson) params.set('task_mapping_config_json', mappingJson);
    mappingTemplateDownload.href = urlWithAuthSession(`/api/mapping-template/download?${params.toString()}`);
    const filenameCodeMap = { japan: 'JP', france: 'FR', germany: 'DE', italy: 'IT', es: 'ES', gb: 'GB', us: 'US', br: 'BR', mx: 'MX' };
    const normalizedCode = String(countryCode || '').trim().toLowerCase();
    const filenameCode = filenameCodeMap[normalizedCode] || String(countryCode || '').replace(/[^A-Za-z]/g, '').slice(0, 2).toUpperCase();
    mappingTemplateDownload.setAttribute('download', countryCode ? `${filenameCode || 'XX'}_mapping_template.xlsx` : '');
  }
}

let currentTaskMappingConfig = null;
let currentTaskMappingOwnerId = '';
let currentMappingUploadMeta = {
  source: initialMappingUploadMeta.source || 'default',
  filename: initialMappingUploadMeta.filename || '',
  updatedAt: initialMappingUploadMeta.updated_at || initialMappingUploadMeta.updatedAt || '',
};
let isRestoringTaskConfig = false;
let mappingRefreshSeq = 0;
let activeDraftTaskId = '';
const activeDraftTaskStorageKey = `marketNewsActiveDraftTaskId:${apiUserStorageSuffix}`;

function currentTaskMappingContextId() {
  const mode = String(createTaskEntryMode || 'new').trim() || 'new';
  const draftId = String(activeDraftTaskId || '').trim();
  const countryCode = typeof selectedCreateCountryCode === 'function' ? String(selectedCreateCountryCode() || '').trim() : '';
  const presetType = typeof selectedBrandPreset !== 'undefined' ? String(selectedBrandPreset || 'ecommerce_nps').trim() : 'ecommerce_nps';
  return `${mode}:${draftId || countryCode || 'new'}:${presetType || 'ecommerce_nps'}`;
}

function isGeneratedDraftTaskId(value) {
  return /^(draft|copy)-[A-Za-z0-9_.:-]+$/.test(String(value || '').trim());
}

function rememberActiveDraftTaskId() {
  try {
    if (isGeneratedDraftTaskId(activeDraftTaskId)) {
      window.sessionStorage.setItem(activeDraftTaskStorageKey, activeDraftTaskId);
    } else {
      window.sessionStorage.removeItem(activeDraftTaskStorageKey);
    }
  } catch (error) {}
}

function taskMappingConfigForCurrentContext() {
  if (currentTaskMappingOwnerId && currentTaskMappingOwnerId !== currentTaskMappingContextId()) return null;
  return currentTaskMappingConfig;
}

function collectCurrentMappingConfig() {
  const countryCode = selectedMappingCountryCode();
  const records = [];
  const disabledIds = [];
  const dimensions = [];
  if (mappingSheet) {
    mappingSheet.querySelectorAll('[data-mapping-row]').forEach((row) => {
      const dimension = String(row.dataset.dimension || '').trim();
      const displayedQuestionId = String(row.dataset.questionId || row.querySelector('.mapping-question')?.textContent || '').trim();
      const questionId = displayedQuestionId === '-' ? '' : displayedQuestionId;
      const text = mappingIndicatorPlainText(row.querySelector('.mapping-indicator'));
      if (dimension && !dimensions.includes(dimension)) dimensions.push(dimension);
      if (text) {
        records.push({ dimension, question_id: questionId, text, source: row.dataset.mappingExtra === '1' ? 'single' : 'edited' });
      } else if (questionId) {
        disabledIds.push(questionId.toLowerCase());
      }
    });
    mappingSheet.querySelectorAll('[data-mapping-primary-insert-row]').forEach((row) => {
      const dimension = String(row.dataset.afterDimension || '').trim();
      if (dimension && !dimensions.includes(dimension)) dimensions.push(dimension);
    });
  }
  return { country_code: countryCode, records, disabled_survey_question_ids: disabledIds, custom_mapping_dimensions: dimensions };
}

function ensureTaskMappingConfigInput() {
  if (!crawlForm) return null;
  let input = crawlForm.querySelector('input[name="task_mapping_config_json"]');
  if (!(input instanceof HTMLInputElement)) {
    input = document.createElement('input');
    input.type = 'hidden';
    input.name = 'task_mapping_config_json';
    crawlForm.appendChild(input);
  }
  const scopedMappingConfig = taskMappingConfigForCurrentContext();
  input.value = scopedMappingConfig ? JSON.stringify(scopedMappingConfig) : '';
  return input;
}

function setCurrentTaskMappingConfig(config, ownerId = currentTaskMappingContextId()) {
  currentTaskMappingConfig = config && typeof config === 'object' ? config : null;
  currentTaskMappingOwnerId = currentTaskMappingConfig ? String(ownerId || currentTaskMappingContextId()) : '';
  const input = ensureTaskMappingConfigInput();
  const scopedMappingConfig = taskMappingConfigForCurrentContext();
  if (input) input.value = scopedMappingConfig ? JSON.stringify(scopedMappingConfig) : '';
}

function resetCurrentTaskMappingState() {
  mappingRefreshSeq += 1;
  setCurrentTaskMappingConfig(null);
  currentMappingUploadMeta = { source: 'default', filename: '', updatedAt: '' };
  setExtraMappingUploadStatus('empty');
  if (typeof renderMappingVisualState === 'function') {
    renderMappingVisualState({ indicator_count: 0, dimension_count: 0, dimensions: [] });
  }
}

function appendTaskMappingConfig(formData) {
  const input = ensureTaskMappingConfigInput();
  if (input) formData.set('task_mapping_config_json', input.value || '');
  const scopedMappingConfig = taskMappingConfigForCurrentContext();
  formData.set('mapping_source', scopedMappingConfig ? (currentMappingUploadMeta.source || 'uploaded') : 'default');
  formData.set('uploaded_mapping_filename', scopedMappingConfig ? (currentMappingUploadMeta.filename || '') : '');
  formData.set('mapping_updated_at', scopedMappingConfig ? (currentMappingUploadMeta.updatedAt || '') : '');
}

function syncMappingCountryContext({ refresh = false } = {}) {
  const previousCountryCode = activeMappingCountryCode;
  activeMappingCountryCode = selectedMappingCountryCode();
  if (!isRestoringTaskConfig && previousCountryCode && activeMappingCountryCode && previousCountryCode !== activeMappingCountryCode) {
    resetCurrentTaskMappingState();
  }
  updateMappingTemplateDownloadUrl(activeMappingCountryCode);
  if (mappingToggle instanceof HTMLButtonElement) mappingToggle.disabled = !activeMappingCountryCode;
  if (!activeMappingCountryCode && mappingVisual instanceof HTMLElement) {
    mappingVisual.classList.add('is-collapsed');
    mappingToggle?.setAttribute('aria-expanded', 'false');
    if (mappingToggle) mappingToggle.textContent = t('expand');
  }
  if (refresh && activeMappingCountryCode && !isRestoringTaskConfig) {
    void refreshMappingVisual();
  }
}

async function refreshMappingVisual(countryCode = selectedMappingCountryCode()) {
  if (!mappingSheet) return;
  const refreshSeq = ++mappingRefreshSeq;
  const url = new URL(window.location.href);
  url.searchParams.set('country_code', countryCode || '');
  if (typeof selectedBrandPreset !== 'undefined') url.searchParams.set('preset_type', selectedBrandPreset || 'ecommerce_nps');
  const scopedMappingConfig = taskMappingConfigForCurrentContext();
  const mappingJson = scopedMappingConfig ? JSON.stringify(scopedMappingConfig) : '';
  if (mappingJson) url.searchParams.set('task_mapping_config_json', mappingJson);
  const response = await fetch(url.toString(), { cache: 'no-store' });
  if (!response.ok) throw new Error('刷新指标映射失败');
  const html = await response.text();
  if (refreshSeq !== mappingRefreshSeq) return;
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const nextSheet = doc.querySelector('.mapping-sheet');
  if (!nextSheet) throw new Error('刷新指标映射失败');
  if (refreshSeq !== mappingRefreshSeq) return;
  mappingSheet.innerHTML = nextSheet.innerHTML;
  mappingTableBody = mappingSheet.querySelector('tbody');
}

function selectHasValue(select, value) {
  if (!select || !value) return false;
  return Array.from(select.options).some((option) => option.value === value);
}

function mappingModeText(mode) {
  if (mode === 'keyword') {
    return t('mappingModeKeyword');
  }
  if (mode === 'ai_keyword') {
    return t('mappingModeAiKeyword');
  }
  return t('mappingModeAiCombined');
}

function updateMappingLogicBanner() {
  if (mappingModeLogicLine) mappingModeLogicLine.textContent = mappingModeText('ai_keyword');
}

function mappingIndicatorPlainText(cell) {
  return String(cell ? cell.textContent || '' : '').replace(/\s+/g, ' ').trim();
}

function renderMappingIndicatorText(value) {
  const container = document.createElement('span');
  String(value || '').split(/(\[Platform\])/g).forEach((part) => {
    if (part === '[Platform]') {
      const token = document.createElement('span');
      token.className = 'mapping-platform-token';
      token.textContent = '[Platform]';
      container.appendChild(token);
    } else if (part) {
      container.appendChild(document.createTextNode(part));
    }
  });
  return container.innerHTML;
}

function mappingActionButtonsHtml() {
  return `
    <button class="mapping-action-btn" type="button" data-mapping-edit title="${escapeHtml(t('actions'))}" aria-label="${escapeHtml(t('actions'))}">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9"></path><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"></path></svg>
    </button>
    <button class="mapping-delete-btn" type="button" data-mapping-delete title="${escapeHtml(t('delete'))}" aria-label="${escapeHtml(t('delete'))}">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M6 7l1 14h10l1-14"></path><path d="M9 7V4h6v3"></path></svg>
    </button>`;
}

function mappingPrimaryInsertRowHtml(afterDimension = '') {
  const afterAttr = afterDimension ? ` data-after-dimension="${escapeHtml(afterDimension)}"` : '';
  return `
    <tr class="mapping-insert-row mapping-primary-insert-row" data-mapping-insert-row data-mapping-primary-insert-row${afterAttr}>
      <td class="mapping-dimension mapping-insert-dimension-cell">
        <div class="mapping-insert-line"></div>
        <button class="mapping-insert-btn" type="button" data-mapping-insert title="${escapeHtml(t('insertPrimaryMetric'))}" aria-label="${escapeHtml(t('insertPrimaryMetric'))}" data-tooltip="${escapeHtml(t('insertPrimaryMetric'))}">+</button>
      </td>
      <td class="mapping-question mapping-insert-question-cell"></td>
      <td class="mapping-insert-cell"></td>
      <td class="mapping-delete-cell mapping-insert-actions"></td>
    </tr>`;
}

function mappingSecondaryInsertRowHtml(dimension, questionId) {
  return `
    <tr class="mapping-insert-row" data-mapping-insert-row data-dimension="${escapeHtml(dimension)}" data-after-question-id="${escapeHtml(questionId)}">
      <td class="mapping-question mapping-insert-question-cell"></td>
      <td class="mapping-insert-cell">
        <div class="mapping-insert-line"></div>
        <button class="mapping-insert-btn" type="button" data-mapping-insert title="${escapeHtml(t('insertMappingIndicator'))}" aria-label="${escapeHtml(t('insertMappingIndicator'))}" data-tooltip="${escapeHtml(t('insertMappingIndicator'))}">+</button>
      </td>
      <td class="mapping-delete-cell mapping-insert-actions"></td>
    </tr>`;
}

function renderMappingVisualState(state) {
  if (!mappingSheet || !state || !Array.isArray(state.dimensions)) return false;
  const body = mappingSheet.querySelector('tbody');
  if (!(body instanceof HTMLTableSectionElement)) return false;
  const rows = [mappingPrimaryInsertRowHtml()];
  state.dimensions.forEach((dimension) => {
    const dimensionName = String(dimension?.name || '').trim();
    const indicators = Array.isArray(dimension?.indicators) ? dimension.indicators : [];
    if (indicators.length) {
      indicators.forEach((indicator, index) => {
        const questionId = String(indicator?.question_id || '').trim();
        const text = String(indicator?.text || '').trim();
        const source = String(indicator?.source || '').trim().toLowerCase();
        const isUploaded = source === 'uploaded';
        const dimensionCell = index === 0
          ? `<td class="mapping-dimension" rowspan="${indicators.length * 2}"><span class="mapping-dimension-name">${escapeHtml(dimensionName || '-')}</span></td>`
          : '';
        rows.push(`
          <tr data-mapping-row data-question-id="${escapeHtml(questionId)}" data-dimension="${escapeHtml(dimensionName)}" data-mapping-source="${escapeHtml(source || 'default')}"${isUploaded ? ' data-mapping-extra="1"' : ''}>
            ${dimensionCell}
            <td class="mapping-question">${escapeHtml(questionId || '-')}</td>
            <td class="mapping-indicator ${isUploaded ? 'is-uploaded-mapping ' : ''}${index === indicators.length - 1 ? 'has-add-button' : ''}">${renderMappingIndicatorText(text)}</td>
            <td class="mapping-delete-cell">${mappingActionButtonsHtml()}</td>
          </tr>`);
        rows.push(mappingSecondaryInsertRowHtml(dimensionName, questionId));
      });
    }
    rows.push(mappingPrimaryInsertRowHtml(dimensionName));
  });
  if (!state.dimensions.length) {
    rows.push(`<tr class="mapping-empty-row"><td colspan="4">${escapeHtml(t('noMetricMappings'))}</td></tr>`);
  }
  body.innerHTML = rows.join('');
  mappingTableBody = body;
  if (typeof syncCreateMappingPreview === 'function') syncCreateMappingPreview(state);
  return true;
}

function restoreMappingRow(row) {
  if (!row || !row.dataset.mappingEditing) return;
  const questionCell = row.querySelector('.mapping-question');
  const indicatorCell = row.querySelector('.mapping-indicator');
  const actionCell = row.querySelector('.mapping-delete-cell');
  if (questionCell) questionCell.textContent = row.dataset.originalQuestion || '-';
  if (indicatorCell) indicatorCell.innerHTML = row.dataset.originalIndicatorHtml || '';
  if (actionCell) actionCell.innerHTML = row.dataset.originalActionsHtml || '';
  row.classList.remove('is-editing');
  delete row.dataset.mappingEditing;
  delete row.dataset.originalQuestion;
  delete row.dataset.originalIndicator;
  delete row.dataset.originalIndicatorHtml;
  delete row.dataset.originalActionsHtml;
}

async function saveMappingRowEdit(row) {
  if (!row || !row.dataset.mappingEditing) return;
  const questionInput = row.querySelector('.mapping-question-input');
  const indicatorInput = row.querySelector('.mapping-indicator-input');
  const questionCell = row.querySelector('.mapping-question');
  const indicatorCell = row.querySelector('.mapping-indicator');
  const actionCell = row.querySelector('.mapping-delete-cell');
  const nextQuestion = String(questionInput && questionInput.value || '').trim();
  const nextIndicator = String(indicatorInput && indicatorInput.value || '').trim() || mappingIndicatorPlainText(indicatorCell);
  const saveButton = row.querySelector('[data-mapping-save]');
  if (saveButton instanceof HTMLButtonElement) saveButton.disabled = true;
  try {
    const formData = new FormData();
    formData.append('country_code', selectedMappingCountryCode());
    formData.append('dimension', row.dataset.dimension || '');
    formData.append('original_question_id', row.dataset.originalQuestion || '');
    formData.append('original_text', row.dataset.originalIndicator || '');
    formData.append('question_id', nextQuestion);
    formData.append('text', nextIndicator);
    appendTaskMappingConfig(formData);
    const response = await fetch('/api/mapping-indicators/update', { method: 'POST', body: formData });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok || !payload.item) {
      throw new Error(payload.error || t('saveMappingFailed'));
    }
    const item = payload.item;
    if (payload.task_mapping_config) setCurrentTaskMappingConfig(payload.task_mapping_config);
    if (questionCell) questionCell.textContent = item.question_id || nextQuestion || '-';
    if (indicatorCell) {
      indicatorCell.innerHTML = renderMappingIndicatorText(item.text || nextIndicator);
      indicatorCell.classList.remove('has-add-button');
    }
    if (actionCell) actionCell.innerHTML = row.dataset.originalActionsHtml || '';
    row.dataset.questionId = item.question_id || nextQuestion;
    row.classList.remove('is-editing');
    delete row.dataset.mappingEditing;
    delete row.dataset.originalQuestion;
    delete row.dataset.originalIndicator;
    delete row.dataset.originalIndicatorHtml;
    delete row.dataset.originalActionsHtml;
  } catch (error) {
    if (saveButton instanceof HTMLButtonElement) saveButton.disabled = false;
    console.warn(error instanceof Error ? error.message : t('saveMappingFailed'));
  }
}

function beginMappingRowEdit(button) {
  const row = button && button.closest ? button.closest('[data-mapping-row]') : null;
  if (!row || row.dataset.mappingEditing) return;
  const questionCell = row.querySelector('.mapping-question');
  const indicatorCell = row.querySelector('.mapping-indicator');
  const actionCell = row.querySelector('.mapping-delete-cell');
  if (!questionCell || !indicatorCell || !actionCell) return;

  row.dataset.mappingEditing = '1';
  row.dataset.originalQuestion = questionCell.textContent.trim() === '-' ? '' : questionCell.textContent.trim();
  row.dataset.originalIndicator = mappingIndicatorPlainText(indicatorCell);
  row.dataset.originalIndicatorHtml = indicatorCell.innerHTML;
  row.dataset.originalActionsHtml = actionCell.innerHTML;
  row.classList.add('is-editing');

  const questionInput = document.createElement('input');
  questionInput.className = 'mapping-inline-input mapping-question-input';
  questionInput.type = 'text';
  questionInput.value = row.dataset.originalQuestion;
  questionInput.setAttribute('aria-label', t('editQuestionId'));
  markInputAsNonCredential(questionInput);

  const indicatorInput = document.createElement('input');
  indicatorInput.className = 'mapping-inline-input mapping-indicator-input';
  indicatorInput.type = 'text';
  indicatorInput.value = mappingIndicatorPlainText(indicatorCell);
  indicatorInput.setAttribute('aria-label', t('editSecondaryMetric'));
  markInputAsNonCredential(indicatorInput);

  questionCell.replaceChildren(questionInput);
  indicatorCell.replaceChildren(indicatorInput);
  const saveLabel = escapeHtml(t('save'));
  const cancelLabel = escapeHtml(t('cancel'));
  actionCell.innerHTML = `
    <button class="mapping-action-btn" type="button" data-mapping-save title="${saveLabel}" aria-label="${saveLabel}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"></path></svg></button>
    <button class="mapping-delete-btn" type="button" data-mapping-cancel title="${cancelLabel}" aria-label="${cancelLabel}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18"></path><path d="m6 6 12 12"></path></svg></button>
  `;
  indicatorInput.focus();
  indicatorInput.select();

  [questionInput, indicatorInput].forEach((input) => {
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        void saveMappingRowEdit(row);
      }
      if (event.key === 'Escape') {
        event.preventDefault();
        restoreMappingRow(row);
      }
    });
  });
}

function resetMappingInsertRow(row) {
  if (!row) return;
  const isPrimaryInsert = row.hasAttribute('data-mapping-primary-insert-row');
  const dimensionCell = row.querySelector('.mapping-insert-dimension-cell');
  const cell = row.querySelector('.mapping-insert-cell');
  const questionCell = row.querySelector('.mapping-insert-question-cell');
  const actionsCell = row.querySelector('.mapping-insert-actions');
  if (dimensionCell) {
    if (isPrimaryInsert) {
      const primaryLabel = escapeHtml(t('insertPrimaryMetric'));
      dimensionCell.innerHTML = `
        <div class="mapping-insert-line"></div>
        <button class="mapping-insert-btn" type="button" data-mapping-insert title="${primaryLabel}" aria-label="${primaryLabel}" data-tooltip="${primaryLabel}">+</button>
      `;
    } else {
      dimensionCell.innerHTML = '';
    }
  }
  if (questionCell) questionCell.innerHTML = '';
  if (actionsCell) actionsCell.innerHTML = '';
  const insertLabel = escapeHtml(t('insertMappingIndicator'));
  if (cell) cell.innerHTML = isPrimaryInsert ? '' : `
    <div class="mapping-insert-line"></div>
    <button class="mapping-insert-btn" type="button" data-mapping-insert title="${insertLabel}" aria-label="${insertLabel}" data-tooltip="${insertLabel}">+</button>
  `;
  row.classList.remove('is-inserting');
}

function beginMappingInsert(row) {
  if (!row || row.dataset.mappingInserting) return;
  const isPrimaryInsert = row.hasAttribute('data-mapping-primary-insert-row');
  const dimensionCell = row.querySelector('.mapping-insert-dimension-cell');
  const questionCell = row.querySelector('.mapping-insert-question-cell');
  const indicatorCell = row.querySelector('.mapping-insert-cell');
  const actionsCell = row.querySelector('.mapping-insert-actions');
  if (!questionCell || !indicatorCell || !actionsCell) return;
  row.dataset.mappingInserting = '1';
  row.classList.add('is-inserting');
  let dimensionInput = null;
  if (isPrimaryInsert) {
    if (!dimensionCell) return;
    dimensionInput = document.createElement('input');
    dimensionInput.className = 'mapping-inline-input mapping-dimension-input';
    dimensionInput.type = 'text';
    dimensionInput.placeholder = t('primaryMetric');
    dimensionInput.setAttribute('aria-label', t('newPrimaryMetric'));
    markInputAsNonCredential(dimensionInput);
    dimensionCell.replaceChildren(dimensionInput);
  }
  const questionInput = document.createElement('input');
  questionInput.className = 'mapping-inline-input mapping-question-input';
  questionInput.type = 'text';
  questionInput.placeholder = t('questionId');
  questionInput.setAttribute('aria-label', t('newQuestionId'));
  markInputAsNonCredential(questionInput);
  const indicatorInput = document.createElement('input');
  indicatorInput.className = 'mapping-inline-input mapping-indicator-input';
  indicatorInput.type = 'text';
  indicatorInput.placeholder = t('inputSecondaryMetric');
  indicatorInput.setAttribute('aria-label', t('newSecondaryMetric'));
  markInputAsNonCredential(indicatorInput);
  const save = document.createElement('button');
  save.className = 'mapping-action-btn';
  save.type = 'button';
  save.title = t('save');
  save.setAttribute('aria-label', t('save'));
  save.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6"></path></svg>';
  const cancel = document.createElement('button');
  cancel.className = 'mapping-delete-btn';
  cancel.type = 'button';
  cancel.title = t('cancel');
  cancel.setAttribute('aria-label', t('cancel'));
  cancel.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18"></path><path d="m6 6 12 12"></path></svg>';
  questionCell.replaceChildren(questionInput);
  indicatorCell.replaceChildren(indicatorInput);
  actionsCell.replaceChildren(save, cancel);
  const firstInput = dimensionInput || questionInput;
  firstInput.focus();

  cancel.addEventListener('click', () => {
    delete row.dataset.mappingInserting;
    resetMappingInsertRow(row);
  });
  save.addEventListener('click', () => {
    void saveMappingInsertRow(row, questionInput, indicatorInput, save, dimensionInput);
  });
  [dimensionInput, questionInput, indicatorInput].filter(Boolean).forEach((input) => {
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        void saveMappingInsertRow(row, questionInput, indicatorInput, save, dimensionInput);
      }
      if (event.key === 'Escape') {
        event.preventDefault();
        delete row.dataset.mappingInserting;
        resetMappingInsertRow(row);
      }
    });
  });
}

async function saveMappingInsertRow(row, questionInput, indicatorInput, button, dimensionInput = null) {
  if (!row || row.dataset.mappingSaving === '1') return;
  const questionId = String(questionInput && questionInput.value || '').trim();
  const text = String(indicatorInput && indicatorInput.value || '').trim();
  const dimension = String((dimensionInput && dimensionInput.value) || (row ? row.dataset.dimension || '' : '')).trim();
  if (!text) return;
  row.dataset.mappingSaving = '1';
  button.disabled = true;
  try {
    const formData = new FormData();
    formData.append('country_code', selectedMappingCountryCode());
    formData.append('dimension', dimension);
    formData.append('question_id', questionId);
    formData.append('text', text);
    formData.append('after_question_id', row.dataset.afterQuestionId || '');
    formData.append('after_dimension', row.dataset.afterDimension || '');
    appendTaskMappingConfig(formData);
    const response = await fetch('/api/mapping-indicators/add', { method: 'POST', body: formData });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok || !payload.item) {
      throw new Error(payload.error || t('addMappingFailed'));
    }
    if (payload.task_mapping_config) setCurrentTaskMappingConfig(payload.task_mapping_config);
    delete row.dataset.mappingInserting;
    await refreshMappingVisual();
  } catch (error) {
    delete row.dataset.mappingSaving;
    button.disabled = false;
    console.warn(error instanceof Error ? error.message : t('addMappingFailed'));
  }
}

function hideDeleteMappingModal() {
  if (deleteMappingModal instanceof HTMLElement) deleteMappingModal.classList.add('hidden');
  if (deleteMappingError instanceof HTMLElement) setText(deleteMappingError, '');
  if (deleteMappingConfirm instanceof HTMLButtonElement) deleteMappingConfirm.disabled = false;
  pendingDeleteMappingRow = null;
}

function showDeleteMappingModal(row) {
  if (!(deleteMappingModal instanceof HTMLElement) || !(row instanceof HTMLElement)) return;
  const questionId = row.dataset.questionId || row.querySelector('.mapping-question')?.textContent?.trim() || '';
  const dimension = row.dataset.dimension || '';
  const text = mappingIndicatorPlainText(row.querySelector('.mapping-indicator'));
  pendingDeleteMappingRow = row;
  setText(deleteMappingQuestion, questionId || '-');
  setText(deleteMappingText, [dimension, text].filter(Boolean).join(' · ') || '-');
  setText(deleteMappingError, '');
  deleteMappingModal.classList.remove('hidden');
  if (deleteMappingCancel instanceof HTMLButtonElement) deleteMappingCancel.focus({ preventScroll: true });
}

async function confirmDeleteMappingIndicator() {
  if (!(pendingDeleteMappingRow instanceof HTMLElement)) return;
  const questionId = pendingDeleteMappingRow.dataset.questionId || '';
  const dimension = pendingDeleteMappingRow.dataset.dimension || '';
  const text = mappingIndicatorPlainText(pendingDeleteMappingRow.querySelector('.mapping-indicator'));
  if (!questionId && !text) {
    setText(deleteMappingError, t('missingDeleteQuestionId'));
    return;
  }
  if (deleteMappingConfirm instanceof HTMLButtonElement) deleteMappingConfirm.disabled = true;
  try {
    const formData = new FormData();
    formData.append('country_code', selectedMappingCountryCode());
    formData.append('question_id', questionId);
    formData.append('dimension', dimension);
    formData.append('text', text);
    appendTaskMappingConfig(formData);
    const response = await fetch('/api/mapping-indicators/delete', { method: 'POST', body: formData });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.ok === false) {
      throw new Error(payload.error || t('deleteMappingFailed'));
    }
    if (payload.task_mapping_config) setCurrentTaskMappingConfig(payload.task_mapping_config);
    hideDeleteMappingModal();
    await refreshMappingVisual();
  } catch (error) {
    if (deleteMappingConfirm instanceof HTMLButtonElement) deleteMappingConfirm.disabled = false;
    setText(deleteMappingError, error instanceof Error ? error.message : t('deleteMappingFailed'));
  }
}

[deleteMappingClose, deleteMappingCancel].forEach((button) => {
  if (button instanceof HTMLButtonElement) button.addEventListener('click', hideDeleteMappingModal);
});
if (deleteMappingModal instanceof HTMLElement) {
  deleteMappingModal.addEventListener('click', (event) => {
    if (event.target === deleteMappingModal) hideDeleteMappingModal();
  });
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && deleteMappingModal instanceof HTMLElement && !deleteMappingModal.classList.contains('hidden')) {
    hideDeleteMappingModal();
  }
});
if (deleteMappingConfirm instanceof HTMLButtonElement) {
  deleteMappingConfirm.addEventListener('click', () => {
    void confirmDeleteMappingIndicator();
  });
}

updateMappingLogicBanner();
if (mappingSheet) {
  mappingSheet.addEventListener('click', (event) => {
    const editButton = event.target && event.target.closest ? event.target.closest('[data-mapping-edit]') : null;
    if (editButton) {
      beginMappingRowEdit(editButton);
      return;
    }
    const saveButton = event.target && event.target.closest ? event.target.closest('[data-mapping-save]') : null;
    if (saveButton) {
      void saveMappingRowEdit(saveButton.closest('[data-mapping-row]'));
      return;
    }
    const cancelButton = event.target && event.target.closest ? event.target.closest('[data-mapping-cancel]') : null;
    if (cancelButton) {
      restoreMappingRow(cancelButton.closest('[data-mapping-row]'));
      return;
    }
    const deleteButton = event.target && event.target.closest ? event.target.closest('[data-mapping-delete]') : null;
    if (deleteButton) {
      showDeleteMappingModal(deleteButton.closest('[data-mapping-row]'));
      return;
    }
    const insertButton = event.target && event.target.closest ? event.target.closest('[data-mapping-insert]') : null;
    if (insertButton) beginMappingInsert(insertButton.closest('[data-mapping-insert-row]'));
  });
}
function normalizeBrandName(value) {
  return String(value || '').trim().replace(/\s+/g, ' ');
}

function selectedCreateCountryCode() {
  const selectedCountry = Array.isArray(createRangeSelectedCountries) ? createRangeSelectedCountries[0] : null;
  return selectedCountry && selectedCountry.code ? selectedCountry.code : '';
}

function existingBrandNames() {
  if (!crawlForm) return new Set();
  return new Set(
    Array.from(crawlForm.querySelectorAll('input[name="news_builtin_platforms"]'))
      .map((input) => normalizeBrandName(input.value).toLowerCase())
      .filter(Boolean)
  );
}

function createBrandCheckbox(brandName) {
  const label = document.createElement('label');
  label.className = 'check';
  label.title = brandName;

  const input = document.createElement('input');
  input.type = 'checkbox';
  input.name = 'news_added_platforms';
  input.value = brandName;
  input.checked = true;

  const logo = document.createElement('span');
  logo.className = 'brand-logo-holder';
  logo.setAttribute('data-brand-logo-name', brandName);
  logo.setAttribute('data-brand-logo-mode', 'fallback');
  logo.innerHTML = platformLogoMarkup(brandName);

  const text = document.createElement('span');
  text.className = 'brand-label';
  text.textContent = brandName;

  label.append(input, logo, text);
  return label;
}

function customBrandInputHasValue() {
  if (!(customBrandInput instanceof HTMLTextAreaElement)) return false;
  return parseBrandText(customBrandInput.value).length > 0;
}

function syncAddBrandButtonState() {
  if (addBrandButton instanceof HTMLButtonElement) {
    addBrandButton.disabled = !customBrandInputHasValue();
  }
}

function syncDeleteBrandButtonState() {
  if (!(deleteBrandButton instanceof HTMLButtonElement)) return;
  const hasSelectedAddedBrand = Boolean(
    addedBrandList && addedBrandList.querySelector('input[name="news_added_platforms"]:checked')
  );
  deleteBrandButton.disabled = !hasSelectedAddedBrand;
}

function currentAddedBrandNames() {
  if (!addedBrandList) return [];
  const names = [];
  const seen = new Set();
  addedBrandList.querySelectorAll('input[name="news_added_platforms"]').forEach((input) => {
    const brandName = normalizeBrandName(input.value);
    const key = brandName.toLowerCase();
    if (brandName && !seen.has(key)) {
      seen.add(key);
      names.push(brandName);
    }
  });
  return names;
}

function findAddedBrandInput(brandName) {
  if (!addedBrandList) return null;
  const key = normalizeBrandName(brandName).toLowerCase();
  return Array.from(addedBrandList.querySelectorAll('input[name="news_added_platforms"]'))
    .find((input) => input instanceof HTMLInputElement && normalizeBrandName(input.value).toLowerCase() === key) || null;
}

function renderCreateAddedBrandGrid() {
  const grid = document.getElementById('create-added-brand-grid');
  const countNode = document.getElementById('create-added-brand-count');
  if (!grid) return;
  const brands = currentAddedBrandNames();
  grid.innerHTML = '';
  if (!brands.length) {
    const empty = document.createElement('div');
    empty.className = 'platform-empty';
    empty.innerHTML = `
      <div class="empty-brand-state">
        <span class="empty-brand-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke-width="2"><path d="M6 8h12l-1 10H7L6 8Z"/><path d="M9 8a3 3 0 0 1 6 0"/><path d="M9 13h6"/></svg></span>
        <span class="empty-brand-title" data-i18n="noAddedBrand">${escapeHtml(t('noAddedBrand'))}</span>
      </div>
    `;
    grid.appendChild(empty);
  } else {
    brands.forEach((brandName) => {
      const input = findAddedBrandInput(brandName);
      const isSelected = !(input instanceof HTMLInputElement) || input.checked;
      const card = document.createElement('div');
      card.className = `platform-card${isSelected ? ' is-selected' : ''}`;
      card.dataset.addedBrandValue = brandName;
      card.setAttribute('role', 'button');
      card.setAttribute('tabindex', '0');
      card.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
      card.innerHTML = `
        <div class="platform-brand">
          ${platformLogoMarkup(brandName)}
          <span></span>
        </div>
        <button class="added-brand-delete" type="button" data-added-brand-delete="${escapeHtml(brandName)}" aria-label="删除品牌" title="删除品牌">×</button>
        <span class="platform-check">${isSelected ? '✓' : ''}</span>
      `;
      const labelNode = card.querySelector('.platform-brand span:last-child');
      if (labelNode) labelNode.textContent = brandName;
      grid.appendChild(card);
    });
  }
  if (countNode) countNode.textContent = `共 ${brands.length} 个`;
  syncCreateBrandPreview();
}

function syncAddedBrandCount() {
  if (!addedBrandCount) return;
  const count = currentAddedBrandNames().length;
  addedBrandCount.textContent = `${count} 个`;
  renderCreateAddedBrandGrid();
}

function persistSessionAddedBrands() {
  try {
    if (!window.sessionStorage) return;
    const brands = currentAddedBrandNames();
    if (brands.length) {
      window.sessionStorage.setItem(sessionAddedBrandsKey, JSON.stringify(brands));
    } else {
      window.sessionStorage.removeItem(sessionAddedBrandsKey);
    }
  } catch (error) {
    // Session storage is best-effort; the form itself remains usable without it.
  }
}

async function persistAddedBrandsToServer(brandNames) {
  const brands = (Array.isArray(brandNames) ? brandNames : []).map(normalizeBrandName).filter(Boolean);
  if (!brands.length) return;
  const formData = new FormData();
  formData.append('country_code', selectedCreateCountryCode());
  formData.append('brands_text', brands.join('\n'));
  try {
    const response = await fetch('/api/brands/add', { method: 'POST', body: formData });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok) throw new Error(payload.error || '品牌匹配失败');
  } catch (error) {
    setText(brandFeedback, error instanceof Error ? `品牌匹配失败，请手动添加。${error.message}` : '品牌匹配失败，请手动添加。');
  }
}

async function deleteAddedBrandsFromServer(brandNames) {
  const brands = (Array.isArray(brandNames) ? brandNames : []).map(normalizeBrandName).filter(Boolean);
  if (!brands.length) return;
  const formData = new FormData();
  formData.append('country_code', selectedCreateCountryCode());
  formData.append('brands_text', brands.join('\n'));
  try {
    const response = await fetch('/api/brands/delete', { method: 'POST', body: formData });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok) throw new Error(payload.error || '品牌建议失败');
  } catch (error) {
    setText(brandFeedback, error instanceof Error ? `品牌建议失败：${error.message}` : '品牌建议失败');
  }
}

function restoreSessionAddedBrands() {
  if (!addedBrandList) return;
  let brands = [];
  try {
    const raw = window.sessionStorage ? window.sessionStorage.getItem(sessionAddedBrandsKey) : '';
    const parsed = raw ? JSON.parse(raw) : [];
    if (Array.isArray(parsed)) brands = parsed.map(normalizeBrandName).filter(Boolean);
  } catch (error) {
    brands = [];
  }
  if (!brands.length) return;
  const seen = existingBrandNames();
  brands.forEach((brandName) => {
    const key = brandName.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    addedBrandList.appendChild(createBrandCheckbox(brandName));
  });
  if (addedBrandList.querySelector('label.check') && addedBrandEmpty) {
    addedBrandEmpty.classList.add('hidden');
  }
  syncAddedBrandCount();
  syncDeleteBrandButtonState();
}

function appendAddedBrands(brandNames) {
  if (!(customBrandInput instanceof HTMLTextAreaElement) || !addedBrandList) return;
  const seen = existingBrandNames();
  const added = [];
  brandNames.forEach((brandName) => {
    brandName = normalizeBrandName(brandName);
    const key = brandName.toLowerCase();
    if (!brandName || seen.has(key)) return;
    seen.add(key);
    added.push(brandName);
    addedBrandList.appendChild(createBrandCheckbox(brandName));
  });
  if (added.length) {
    customBrandInput.value = '';
    syncAddBrandButtonState();
    syncDeleteBrandButtonState();
    persistSessionAddedBrands();
    persistAddedBrandsToServer(added);
    if (addedBrandEmpty) addedBrandEmpty.classList.add('hidden');
    syncAddedBrandCount();
    renderCreateAddedBrandGrid();
    scheduleCreateDraftAutosave();
    setText(brandFeedback, t('brandAddedCount', { count: added.length }));
  } else if (brandNames.length) {
    setText(brandFeedback, t('brandAlreadyExists'));
  } else {
    setText(brandFeedback, t('enterBrandToAdd'));
  }
}

function parseBrandText(value) {
  const seen = new Set();
  const values = [];
  String(value || '')
    .replace(/[，、；;]/g, ',')
    .split(/\r?\n|,/)
    .map(normalizeBrandName)
    .filter(Boolean)
    .forEach((brandName) => {
      const key = brandName.toLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      values.push(brandName);
  });
  return values;
}

function parseBrandInputLines() {
  if (!(customBrandInput instanceof HTMLTextAreaElement)) return [];
  return parseBrandText(customBrandInput.value);
}

async function matchBrandsWithAi(inputBrands) {
  const formData = new FormData();
  formData.append('country_code', selectedCreateCountryCode());
  formData.append('brands_text', inputBrands.join('\n'));
  formData.append('survey_api_url', apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '');
  formData.append('survey_api_key', apiKeyInput instanceof HTMLInputElement ? apiKeyInput.value.trim() : '');
  formData.append('survey_api_model', apiModelInput instanceof HTMLInputElement ? apiModelInput.value.trim() : '');
  existingBrandNames().forEach((brandName) => formData.append('current_brands', brandName));
  const response = await fetch('/api/brands/match', { method: 'POST', body: formData });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || !payload.ok) {
    throw new Error(payload.error || 'AI 品牌建议失败');
  }
  return Array.isArray(payload.items) ? payload.items : [];
}

function chooseBrandSuggestions(items) {
  if (!brandSuggestModal || !brandSuggestList) {
    return Promise.resolve({ selected: [], forceOriginal: false });
  }
  const rows = (Array.isArray(items) ? items : []).filter((item) => item && item.input);
  if (!rows.length) return Promise.resolve({ selected: [], forceOriginal: false });
  const hasSuggestions = rows.some((item) => Array.isArray(item.suggestions) && item.suggestions.length);
  if (brandSuggestTitle) brandSuggestTitle.textContent = hasSuggestions ? '发现相似品牌' : '未找到相似品牌';
  if (brandSuggestMessage) {
    brandSuggestMessage.innerHTML = hasSuggestions
      ? 'AI 找到可能重复或相近的品牌，请确认是否继续添加。'
      : '未发现明显重复品牌，可以继续添加。';
  }
  brandSuggestList.innerHTML = '';
  rows.forEach((item) => {
    const suggestions = Array.isArray(item.suggestions) ? item.suggestions : [];
    const block = document.createElement('div');
    block.className = 'brand-suggest-item';
    if (!suggestions.length) block.classList.add('no-options');
    const title = document.createElement('div');
    title.className = 'brand-suggest-input';
    title.textContent = suggestions.length ? `品牌：${item.input}` : `未匹配：${item.input}`;
    if (!suggestions.length) {
      block.append(title);
    } else {
      const options = document.createElement('div');
      options.className = 'brand-suggest-options';
      suggestions.forEach((brandName) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'mini-btn';
        button.dataset.suggestBrand = brandName;
        button.textContent = brandName;
        options.appendChild(button);
      });
      block.append(title, options);
    }
    brandSuggestList.appendChild(block);
  });
  brandSuggestModal.classList.remove('hidden');
  document.body.style.overflow = 'hidden';
  return new Promise((resolve) => {
    const cleanup = () => {
      brandSuggestModal.classList.add('hidden');
      document.body.style.overflow = '';
      brandSuggestList.onclick = null;
      if (brandSuggestCancel) brandSuggestCancel.onclick = null;
      if (brandSuggestForce) brandSuggestForce.onclick = null;
    };
    brandSuggestList.onclick = (event) => {
      const button = event.target && event.target.closest ? event.target.closest('[data-suggest-brand]') : null;
      if (!button) return;
      cleanup();
      resolve({ selected: [button.dataset.suggestBrand || ''], forceOriginal: false });
    };
    if (brandSuggestCancel) {
      brandSuggestCancel.onclick = () => {
        cleanup();
        resolve({ selected: [], forceOriginal: false });
      };
    }
    if (brandSuggestForce) {
      brandSuggestForce.onclick = () => {
        cleanup();
        resolve({ selected: rows.map((item) => item.input), forceOriginal: true });
      };
    }
  });
}

async function addCustomBrandsFromInput() {
  if (!(customBrandInput instanceof HTMLTextAreaElement) || !addedBrandList) return;
  const inputBrands = parseBrandInputLines();
  if (!inputBrands.length) {
    setText(brandFeedback, t('enterBrandToAdd'));
    return;
  }
  if (addBrandButton instanceof HTMLButtonElement) addBrandButton.disabled = true;
  setText(brandFeedback, t('checkingBrandsWithAi'));
  try {
    const matches = await matchBrandsWithAi(inputBrands);
    const matchedBrands = [];
    const unmatchedBrands = [];
    const suggestionItems = [];
    matches.forEach((item) => {
      if (item && item.matched && item.brand) {
        matchedBrands.push(item.brand);
      } else if (item && item.input) {
        unmatchedBrands.push(item.input);
        if (Array.isArray(item.suggestions) && item.suggestions.length) {
          suggestionItems.push(item);
        }
      }
    });
    inputBrands.forEach((brandName) => {
      const covered = matches.some((item) => normalizeBrandName(item && item.input).toLowerCase() === brandName.toLowerCase());
      if (!covered) unmatchedBrands.push(brandName);
    });
    let addedAny = false;
    if (matchedBrands.length) {
      appendAddedBrands(matchedBrands);
      addedAny = true;
    }
    for (const suggestionItem of suggestionItems) {
      const choice = await chooseBrandSuggestions([suggestionItem]);
      if (choice.selected && choice.selected.length) {
        appendAddedBrands(choice.selected);
        addedAny = true;
      }
    }
    const suggestionInputs = new Set(
      suggestionItems.map((item) => normalizeBrandName(item.input).toLowerCase())
    );
    const unrecognizedBrands = unmatchedBrands.filter((brandName) => !suggestionInputs.has(brandName.toLowerCase()));
    if (unrecognizedBrands.length) {
      const choiceItems = unrecognizedBrands.map((brandName) => ({ input: brandName, suggestions: [] }));
      const choice = await chooseBrandSuggestions(choiceItems);
      if (choice.selected && choice.selected.length) {
        appendAddedBrands(choice.selected);
        addedAny = true;
      }
    }
    if (!addedAny) {
      setText(brandFeedback, t('addCanceled'));
    }
  } catch (error) {
    const choice = await chooseBrandSuggestions(inputBrands.map((brandName) => ({ input: brandName, suggestions: [] })));
    if (choice.selected && choice.selected.length) {
      appendAddedBrands(choice.selected);
    } else {
      setText(brandFeedback, error.message || t('aiBrandCheckFailed'));
    }
  } finally {
    syncAddBrandButtonState();
  }
}

async function addCreateBrandFromForm() {
  if (!(createBrandNameInput instanceof HTMLTextAreaElement)) return;
  const rawBrandNames = createBrandNameInput instanceof HTMLTextAreaElement ? createBrandNameInput.value : '';
  const brandNames = parseBrandText(rawBrandNames);
  if (!brandNames.length) {
    setText(brandFeedback, t('enterBrandToAdd'));
    return;
  }
  customBrandInput.value = brandNames.join('\n');
  if (createBrandAddButton instanceof HTMLButtonElement) createBrandAddButton.disabled = true;
  try {
    await addCustomBrandsFromInput();
    if (createBrandNameInput instanceof HTMLTextAreaElement) createBrandNameInput.value = '';
    renderCreateAddedBrandGrid();
  } finally {
    if (createBrandAddButton instanceof HTMLButtonElement) createBrandAddButton.disabled = false;
  }
}

function resetCreateBrandForm() {
  if (createBrandNameInput instanceof HTMLTextAreaElement) createBrandNameInput.value = '';
}

function deleteSelectedAddedBrands() {
  if (!addedBrandList) return;
  const selectedItems = Array.from(
    addedBrandList.querySelectorAll('input[name="news_added_platforms"]:checked')
  )
    .map((input) => input.closest('label.check'))
    .filter(Boolean);
  if (!selectedItems.length) {
    setText(brandFeedback, t('selectAddedBrandToDelete'));
    return;
  }
  const removedBrands = selectedItems
    .map((item) => item.querySelector('input[name="news_added_platforms"]'))
    .map((input) => normalizeBrandName(input && input.value))
    .filter(Boolean);
  selectedItems.forEach((item) => item.remove());
  const remainingItems = addedBrandList.querySelectorAll('label.check').length;
  if (!remainingItems && addedBrandEmpty) {
    addedBrandEmpty.classList.remove('hidden');
  }
  syncAddedBrandCount();
  syncDeleteBrandButtonState();
  persistSessionAddedBrands();
  deleteAddedBrandsFromServer(removedBrands);
  renderCreateAddedBrandGrid();
  scheduleCreateDraftAutosave();
  setText(brandFeedback, t('brandDeletedCount', { count: selectedItems.length }));
}

function deleteAddedBrandByName(brandName) {
  if (!addedBrandList) return;
  const targetName = normalizeBrandName(brandName);
  if (!targetName) return;
  const input = findAddedBrandInput(targetName);
  const matchedItems = input instanceof HTMLInputElement ? [input.closest('label.check')].filter(Boolean) : [];
  if (!matchedItems.length) {
    const gridCard = createAddedBrandGrid?.querySelector?.(`[data-added-brand-value="${window.CSS && CSS.escape ? CSS.escape(targetName) : targetName.replace(/"/g, '\\"')}"]`);
    if (gridCard instanceof HTMLElement) gridCard.remove();
    return;
  }
  matchedItems.forEach((item) => item.remove());
  const remainingItems = addedBrandList.querySelectorAll('label.check').length;
  if (!remainingItems && addedBrandEmpty) {
    addedBrandEmpty.classList.remove('hidden');
  }
  syncAddedBrandCount();
  syncDeleteBrandButtonState();
  persistSessionAddedBrands();
  deleteAddedBrandsFromServer([targetName]);
  renderCreateAddedBrandGrid();
  scheduleCreateDraftAutosave();
  setText(brandFeedback, t('brandDeletedCount', { count: matchedItems.length }));
}

function syncUserDateModeFields() {
  if (!(userDateMode instanceof HTMLSelectElement)) return;
  const isRange = userDateMode.value === 'range';
  if (userDaysField) userDaysField.classList.toggle('hidden', isRange);
  if (userStartDateField) userStartDateField.classList.toggle('hidden', !isRange);
  if (userEndDateField) userEndDateField.classList.toggle('hidden', !isRange);
  if (userDaysInput instanceof HTMLSelectElement) userDaysInput.disabled = isRange;
  if (userStartDateInput instanceof HTMLInputElement) userStartDateInput.disabled = !isRange;
  if (userEndDateInput instanceof HTMLInputElement) userEndDateInput.disabled = !isRange;
}

function formatSeconds(seconds) {
  const totalSeconds = Math.max(0, Number.parseInt(seconds || '0', 10));
  const sec = String(totalSeconds % 60).padStart(2, '0');
  const totalMinutes = Math.floor(totalSeconds / 60);
  const min = String(totalMinutes % 60).padStart(2, '0');
  const hour = Math.floor(totalMinutes / 60);
  return hour > 0 ? `${String(hour).padStart(2, '0')}:${min}:${sec}` : `${min}:${sec}`;
}

function estimateExportSeconds(kind, selectedCount) {
  const count = Math.max(1, Number.parseInt(selectedCount || '1', 10));
  if (kind === 'summary') {
    return Math.min(900, Math.max(75, 45 + count * 12));
  }
  return Math.min(540, Math.max(45, 25 + count * 6));
}

function updateUserExportProgress(kind, percent, message) {
  const panel = document.getElementById(`user-${kind === 'summary' ? 'summary' : 'briefing'}-progress-panel`);
  const fill = document.getElementById(`user-${kind === 'summary' ? 'summary' : 'briefing'}-progress-fill`);
  const percentNode = document.getElementById(`user-${kind === 'summary' ? 'summary' : 'briefing'}-progress-percent`);
  const label = document.getElementById(`user-${kind === 'summary' ? 'summary' : 'briefing'}-progress-label`);
  const normalized = Math.max(0, Math.min(100, Math.round(percent || 0)));
  if (panel) panel.classList.remove('hidden');
  if (fill) fill.style.width = `${normalized}%`;
  setText(percentNode, `${normalized}%`);
  setText(label, message);
}

function startUserExportProgress(kind, selectedCount) {
  stopUserExportProgress(kind, false, '');
  const estimateSeconds = estimateExportSeconds(kind, selectedCount);
  const startedAt = Date.now();
  const title = kind === 'summary' ? '新闻摘要生成' : '简报表生成';
  const tick = () => {
    const elapsedSeconds = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
    const ratio = Math.min(0.95, elapsedSeconds / Math.max(estimateSeconds, 1));
    const eased = 1 - Math.pow(1 - ratio, 1.7);
    const percent = Math.min(95, Math.max(4, eased * 100));
    const remaining = Math.max(1, Math.ceil(estimateSeconds - elapsedSeconds));
    updateUserExportProgress(
      kind,
      percent,
      `${title}：共 ${selectedCount} 条 · 已用时 ${formatSeconds(elapsedSeconds)} · 预计剩余 ${formatSeconds(remaining)}`,
    );
  };
  tick();
  userExportProgress[kind] = { timer: window.setInterval(tick, 1000), startedAt };
}

function stopUserExportProgress(kind, success, finalPrefix) {
  const state = userExportProgress[kind];
  if (state && state.timer) {
    window.clearInterval(state.timer);
  }
  delete userExportProgress[kind];
  if (!state && !finalPrefix) return;
  const elapsedSeconds = state ? Math.max(0, Math.floor((Date.now() - state.startedAt) / 1000)) : 0;
  if (success) {
    updateUserExportProgress(kind, 100, `${finalPrefix || '已完成'} · 用时 ${formatSeconds(elapsedSeconds)} · 剩余 00:00`);
  } else if (finalPrefix) {
    const percentNode = document.getElementById(`user-${kind === 'summary' ? 'summary' : 'briefing'}-progress-percent`);
    const currentPercent = Number.parseInt(String(percentNode && percentNode.textContent || '0').replace('%', ''), 10) || 0;
    updateUserExportProgress(kind, currentPercent, `${finalPrefix} · 用时 ${formatSeconds(elapsedSeconds)}`);
  }
}

function waitForUserDownloadReady() {
  return new Promise((resolve) => window.setTimeout(resolve, 260));
}

function downloadUserExportUrl(url, feedbackNode, successText) {
  if (!url) return false;
  const link = document.createElement('a');
  link.href = urlWithAuthSession(url);
  link.download = '';
  document.body.appendChild(link);
  link.click();
  link.remove();
  setText(feedbackNode || exportFeedback, '');
  return true;
}

function setJobTime(payload, prefix = '') {
  const elapsed = formatSeconds(payload && payload.elapsed_seconds);
  const remainingValue = payload ? payload.remaining_seconds : null;
  const remaining = remainingValue === null || remainingValue === undefined ? '计算中' : formatSeconds(remainingValue);
  const text = `${prefix ? `${prefix} ` : ''}已用时 ${elapsed} · 预计剩余 ${remaining}`;
  setText(jobTime, text);
}

function setJobFinishedTime(payload, success) {
  const elapsed = formatSeconds(payload && payload.elapsed_seconds);
  const text = success ? `已完成 · 用时 ${elapsed}` : `未完成 · 用时 ${elapsed}`;
  setText(jobTime, text);
  return text;
}

function showRunModeBanner(mode, message) {
  if (!runModeBanner) return;
  runModeBanner.classList.remove('hidden', 'ai', 'keyword', 'alert');
  if (mode === 'ai') {
    runModeBanner.classList.add('ai');
  } else if (mode === 'keyword') {
    runModeBanner.classList.add('keyword');
  } else {
    runModeBanner.classList.add('alert');
  }
  runModeBanner.textContent = message;
  runModeBanner.classList.remove('hidden');
}

function hideRunModeBanner() {
  if (!runModeBanner) return;
  runModeBanner.classList.add('hidden');
  runModeBanner.textContent = '';
}

function initializeRunModeBanner() {
  const { apiUrl, apiKey, apiModel } = getCurrentApiInputs();
  if (apiUrl && apiKey && apiModel) {
    showRunModeBanner('ai', readyRunModeMessage(apiUrl, apiModel));
    return;
  }
  showRunModeBanner('alert', t('aiConfigNeedsTest'));
}

function restoreLastRunSuccessTime() {
  if (!jobTime || !window.sessionStorage) return;
  const text = window.sessionStorage.getItem(lastRunSuccessTimeKey);
  if (!text) return;
  setText(jobTime, text);
  window.sessionStorage.removeItem(lastRunSuccessTimeKey);
}

function readApiTestSuccessCache() {
  try {
    const raw = window.localStorage ? window.localStorage.getItem(apiTestSuccessCacheKey) : '';
    return raw ? JSON.parse(raw) : null;
  } catch (error) {
    return null;
  }
}

function writeApiTestSuccessCache(payload) {
  try {
    if (window.localStorage) {
      window.localStorage.setItem(apiTestSuccessCacheKey, JSON.stringify(payload));
    }
  } catch (error) {}
}

function readJsonStorage(key, fallback) {
  try {
    const raw = window.localStorage ? window.localStorage.getItem(key) : '';
    return raw ? JSON.parse(raw) : fallback;
  } catch (error) {
    return fallback;
  }
}

function writeJsonStorage(key, value) {
  try {
    if (window.localStorage) window.localStorage.setItem(key, JSON.stringify(value));
  } catch (error) {}
}

function normalizeModelValue(modelValue) {
  const value = String(modelValue || '').trim();
  if (value === 'gemini-2.5-pro') return 'gemini-3.5-flash';
  if (value === 'gemini-3-flash-preview') return 'gemini-3.5-flash';
  if (value === 'gemini-3.1-pro' || value === 'gemini-3.1-pro-preview') return 'gemini-3.5-flash';
  if (value === 'gpt-5.5' || value === 'gpt-5.4') return 'gpt-5.4-mini';
  return value;
}

function modelOptionForValue(modelValue, select = userLlmModelSelect) {
  if (!(select instanceof HTMLSelectElement) || !modelValue) return null;
  const normalizedValue = normalizeModelValue(modelValue);
  return Array.from(select.options).find((option) => option.value === normalizedValue) || null;
}

function providerForModel(modelValue) {
  const option = modelOptionForValue(modelValue) || modelOptionForValue(modelValue, createAiModelSelect);
  return option ? (option.dataset.provider || '') : '';
}

function keyScopeForModel(modelValue) {
  const value = String(modelValue || '').trim();
  if (value === 'azure' || value.startsWith('gpt-5.')) return 'azure';
  if (value === 'gemini' || value.startsWith('gemini')) return 'gemini';
  if (value.startsWith('deepseek-')) return value;
  const provider = providerForModel(modelValue);
  if (provider === 'azure') return 'azure';
  return provider === 'gemini' ? 'gemini' : modelValue;
}

function providerForKeyScope(keyScope) {
  const scope = String(keyScope || '').trim();
  if (scope === 'gemini') return 'gemini';
  if (scope === 'azure' || scope.startsWith('gpt-5.')) return 'azure';
  if (scope === 'custom-model' || scope.startsWith('custom-model-')) return 'custom';
  if (scope.startsWith('deepseek-')) return 'deepseek';
  return '';
}

function apiUrlForModel(modelValue) {
  const option = modelOptionForValue(modelValue) || modelOptionForValue(modelValue, createAiModelSelect);
  return option ? (option.dataset.apiUrl || '') : '';
}

function refreshApiModelCollections() {
  createAiModelOptions = Array.from(document.querySelectorAll('.range-ai-option[data-model-value]'));
  apiModelOptionButtons = Array.from(document.querySelectorAll('[data-api-model-option]'));
  apiModelKeyInputs = Array.from(document.querySelectorAll('[data-api-model-key]'));
  apiModelShowKeyInputs = Array.from(document.querySelectorAll('[data-api-model-show-key]'));
  apiModelTestButtons = Array.from(document.querySelectorAll('[data-api-model-test]'));
  customApiUrlInputs = Array.from(document.querySelectorAll('[data-custom-api-url]'));
  customApiModelInputs = Array.from(document.querySelectorAll('[data-custom-api-model]'));
  apiModelStateNodes = Array.from(document.querySelectorAll('[data-api-model-state]'));
}

function customModelLabel(modelValue) {
  const normalized = String(modelValue || '').trim();
  const configuredModel = customApiConfigForModel(normalized).apiModel;
  if (configuredModel) return configuredModel;
  // 2026-12-16 第三轮：中文界面写「自定义模型」，英文界面仍是 Custom Model
  if (normalized === 'custom-model') return t('customModel');
  const match = normalized.match(/^custom-model-(\d+)$/);
  return match ? `${t('customModel')}${match[1]}` : t('customModel');
}

function syncCustomModelDisplayName(modelValue) {
  const normalized = String(modelValue || '').trim();
  if (!normalized || !normalized.startsWith('custom-model')) return;
  const label = customModelLabel(normalized);
  // 用户填了模型名就照原样显示；没填时跟着界面语言走（自定义模型 / Custom Model），切换语言时不会被盖掉
  const isDefaultName = normalized === 'custom-model' && label === t('customModel');
  const setLabel = (node) => {
    if (!(node instanceof HTMLElement)) return;
    node.textContent = label;
    if (isDefaultName) node.setAttribute('data-i18n', 'customModel');
    else node.removeAttribute('data-i18n');
  };
  [userLlmModelSelect, createAiModelSelect].forEach((select) => {
    if (!(select instanceof HTMLSelectElement)) return;
    setLabel(Array.from(select.options).find((item) => item.value === normalized));
  });
  const dropdownOption = createAiModelDropdown instanceof HTMLElement
    ? createAiModelDropdown.querySelector(`[data-model-value="${CSS.escape(normalized)}"]`)
    : null;
  setLabel(dropdownOption);
  document.querySelectorAll(`[data-api-model-option][data-model-value="${CSS.escape(normalized)}"]`).forEach(setLabel);
  setLabel(document.querySelector(`[data-custom-model-card="${CSS.escape(normalized)}"] .api-provider-name`));
  if (isSelectedModelValue(normalized) && createAiModelValue) {
    createAiModelValue.removeAttribute('data-i18n');
    createAiModelValue.textContent = label;
  }
}

function customModelIndex(modelValue) {
  const match = String(modelValue || '').trim().match(/^custom-model-(\d+)$/);
  return match ? Number.parseInt(match[1], 10) || 0 : 0;
}

function ensureCustomModelSelectOption(modelValue, label) {
  [userLlmModelSelect, createAiModelSelect].forEach((select) => {
    if (!(select instanceof HTMLSelectElement) || !modelValue) return;
    let option = Array.from(select.options).find((item) => item.value === modelValue);
    if (!option) {
      option = document.createElement('option');
      option.value = modelValue;
      option.dataset.provider = 'custom';
      option.dataset.apiUrl = '';
      select.appendChild(option);
    }
    option.textContent = label;
  });
  if (createAiModelDropdown instanceof HTMLElement && modelValue && !createAiModelDropdown.querySelector(`[data-model-value="${CSS.escape(modelValue)}"]`)) {
    const button = document.createElement('button');
    button.className = 'range-ai-option';
    button.type = 'button';
    button.setAttribute('role', 'option');
    button.dataset.modelValue = modelValue;
    button.dataset.provider = 'custom';
    button.dataset.apiUrl = '';
    button.setAttribute('aria-selected', 'false');
    button.textContent = label;
    button.addEventListener('click', () => {
      selectCreateAiModel(button);
      scheduleCreateDraftAutosave();
    });
    createAiModelDropdown.appendChild(button);
  }
  refreshApiModelCollections();
}

function savedApiMatchesBuiltInOption() {
  const savedModel = apiModelInput instanceof HTMLInputElement ? apiModelInput.value.trim() : '';
  const savedUrl = apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '';
  if (!savedModel) return false;
  const option = modelOptionForValue(savedModel) || modelOptionForValue(savedModel, createAiModelSelect);
  if (!option) return false;
  const optionUrl = (option.dataset.apiUrl || '').trim();
  return !savedUrl || !optionUrl || normalizeApiUrlForCache(optionUrl) === normalizeApiUrlForCache(savedUrl);
}

function customApiInputForModel(modelValue, field) {
  const list = field === 'url' ? customApiUrlInputs : customApiModelInputs;
  const cached = list.find((input) => input instanceof HTMLInputElement && input.dataset.modelValue === modelValue);
  if (cached instanceof HTMLInputElement) return cached;
  const attr = field === 'url' ? 'data-custom-api-url' : 'data-custom-api-model';
  const selector = `[${attr}][data-model-value="${CSS.escape(String(modelValue || ''))}"]`;
  const direct = document.querySelector(selector);
  return direct instanceof HTMLInputElement ? direct : null;
}

function customApiConfigForModel(modelValue) {
  const urlInput = customApiInputForModel(modelValue, 'url');
  const modelInput = customApiInputForModel(modelValue, 'model');
  return {
    apiUrl: urlInput instanceof HTMLInputElement ? urlInput.value.trim() : '',
    apiModel: modelInput instanceof HTMLInputElement ? modelInput.value.trim() : '',
  };
}

function effectiveApiUrlForModel(modelValue) {
  const custom = customApiConfigForModel(modelValue);
  return custom.apiUrl || apiUrlForModel(modelValue);
}

function effectiveApiModelForModel(modelValue) {
  const custom = customApiConfigForModel(modelValue);
  if (String(modelValue || '').trim().startsWith('custom-model')) return custom.apiModel;
  return custom.apiModel || modelValue;
}

function syncCustomApiPreview(modelValue) {
  const urlInput = customApiInputForModel(modelValue, 'url');
  const preview = urlInput?.closest?.('.api-provider-card')?.querySelector?.('[data-custom-api-url-preview]');
  if (preview instanceof HTMLElement) {
    preview.textContent = (urlInput instanceof HTMLInputElement && urlInput.value.trim())
      ? urlInput.value.trim()
      : '填写 OpenAI-compatible API URL、API Key 和模型值';
  }
}

function customModelValues() {
  return apiModelOptionButtons
    .map((button) => button instanceof HTMLElement ? String(button.dataset.modelValue || '') : '')
    .filter((value) => value.startsWith('custom-model'));
}

function nextCustomModelValue() {
  customModelMaxIndex = Math.max(customModelMaxIndex, ...customModelValues().map(customModelIndex)) + 1;
  return `custom-model-${customModelMaxIndex}`;
}

function renderCustomModelCard(modelValue, settings = {}) {
  const label = customModelLabel(modelValue);
  const card = document.createElement('div');
  card.className = 'api-provider-card api-provider-deepseek api-provider-custom';
  card.dataset.customModelCard = modelValue;
  card.innerHTML = `
    <div class="api-provider-logo" aria-hidden="true">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <rect x="4" y="4" width="16" height="16" rx="4"></rect>
        <path d="M8 12h8"></path>
        <path d="M12 8v8"></path>
        <path d="M7 7l2 2"></path>
        <path d="M17 7l-2 2"></path>
        <path d="M7 17l2-2"></path>
        <path d="M17 17l-2-2"></path>
      </svg>
    </div>
    <div class="api-provider-head">
      <div><h3 class="api-provider-name">${escapeHtml(label)}</h3></div>
      <button class="mini-btn api-custom-delete" type="button" data-delete-custom-model="${escapeHtml(modelValue)}" title="${escapeHtml(t('delete'))}" aria-label="${escapeHtml(t('delete'))}" data-i18n-attr="title:delete;aria-label:delete"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M6 7l1 14h10l1-14"></path><path d="M9 7V4h6v3"></path></svg></button>
    </div>
    <div class="api-model-configs">
      <div class="api-model-pill-row">
        <button class="api-model-pill" type="button" data-api-model-option data-model-value="${escapeHtml(modelValue)}">${escapeHtml(label)}</button>
      </div>
      <div class="api-model-key-row api-custom-grid">
        <span class="api-model-inline-state" data-api-model-state data-model-value="${escapeHtml(modelValue)}" data-i18n="notTested">${escapeHtml(t('notTested'))}</span>
        <div class="api-model-key-shell">
          <input class="api-model-key secret-input is-masked" type="text" data-api-model-key data-model-value="${escapeHtml(modelValue)}" placeholder="${escapeHtml(t('customApiKeyPlaceholder'))}" autocomplete="off" data-lpignore="true" data-1p-ignore data-i18n-attr="placeholder:customApiKeyPlaceholder">
          <button class="api-model-eye" type="button" data-api-model-show-key data-model-value="${escapeHtml(modelValue)}" aria-label="${escapeHtml(t('viewCustomApiKey'))}" aria-pressed="false" data-i18n-attr="aria-label:viewCustomApiKey">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"></path><circle cx="12" cy="12" r="2.5"></circle></svg>
          </button>
        </div>
        <button class="api-model-test" type="button" data-api-model-test data-model-value="${escapeHtml(modelValue)}" data-i18n="testApi">${escapeHtml(t('testApi'))}</button>
      </div>
      <div class="api-model-key-row api-custom-grid api-custom-url-row">
        <label class="api-custom-field">
          <input class="api-model-key" type="url" data-custom-api-url data-model-value="${escapeHtml(modelValue)}" placeholder="${escapeHtml(t('apiUrlPlaceholder'))}" autocomplete="off" data-i18n-attr="placeholder:apiUrlPlaceholder">
        </label>
        <label class="api-custom-field api-custom-model-field">
          <input class="api-model-key" type="text" data-custom-api-model data-model-value="${escapeHtml(modelValue)}" placeholder="${escapeHtml(t('modelNamePlaceholder'))}" autocomplete="off" data-i18n-attr="placeholder:modelNamePlaceholder">
        </label>
      </div>
    </div>
  `;
  const keyInput = card.querySelector('[data-api-model-key]');
  const urlInput = card.querySelector('[data-custom-api-url]');
  const modelInput = card.querySelector('[data-custom-api-model]');
  if (keyInput instanceof HTMLInputElement) keyInput.value = String(settings.api_key || '');
  if (keyInput instanceof HTMLInputElement) setProtectedApiKeyInput(keyInput, apiKeyValueIsMasked(settings.api_key));
  if (urlInput instanceof HTMLInputElement) urlInput.value = String(settings.api_url || '');
  if (modelInput instanceof HTMLInputElement) modelInput.value = String(settings.api_model || '');
  const title = card.querySelector('.api-provider-name');
  const configuredLabel = String(settings.api_model || '').trim();
  if (configuredLabel && title instanceof HTMLElement) title.textContent = configuredLabel;
  const pill = card.querySelector('[data-api-model-option]');
  if (configuredLabel && pill instanceof HTMLElement) pill.textContent = configuredLabel;
  return card;
}

function getStoredTestedModels() {
  return readJsonStorage(testedModelsStorageKey, {});
}

function testedModelRecord(modelValue) {
  const tested = getStoredTestedModels();
  if (!modelValue || !tested || typeof tested !== 'object') return null;
  return tested[modelValue] || null;
}

function setStoredTestedModel(modelValue, record) {
  if (!modelValue) return;
  const tested = getStoredTestedModels();
  if (record) tested[modelValue] = record;
  else delete tested[modelValue];
  writeJsonStorage(testedModelsStorageKey, tested);
}

function apiKeyInputForModel(modelValue) {
  const scope = keyScopeForModel(modelValue);
  return apiModelKeyInputs.find((input) => (
    input instanceof HTMLInputElement
    && ((input.dataset.keyScope || input.dataset.modelValue || '') === scope)
  )) || null;
}

function apiKeyForModel(modelValue) {
  const input = apiKeyInputForModel(modelValue);
  if (input instanceof HTMLInputElement && input.value.trim()) return input.value.trim();
  if (String(modelValue || '').trim().startsWith('custom-model-')) return '';
  const scope = keyScopeForModel(modelValue);
  const provider = providerForModel(modelValue) || providerForKeyScope(scope);
  return provider && savedProviderApiKeys ? String(savedProviderApiKeys[provider] || '').trim() : '';
}

function setProviderApiKey(provider, apiKey) {
  const normalizedProvider = String(provider || '').trim();
  if (!normalizedProvider) return;
  const normalizedKey = String(apiKey || '').trim();
  if (normalizedKey) savedProviderApiKeys[normalizedProvider] = normalizedKey;
  else delete savedProviderApiKeys[normalizedProvider];
}

function providerLabelForOverview(provider) {
  return {
    gemini: 'Gemini',
    azure: 'GPT',
    deepseek: 'DeepSeek',
  }[String(provider || '').trim()] || provider;
}

function providerClassForOverview(provider) {
  return provider === 'azure' ? 'chatgpt' : provider;
}

function displayApiKeyLabel(apiKey) {
  const value = String(apiKey || '').trim();
  if (!value) return '未配置';
  return '•'.repeat(Math.min(Math.max(value.length, 18), 48));
}

function apiKeyValueIsMasked(value) {
  return String(value || '').trim() === maskedApiKeyPlaceholder;
}

function setProtectedApiKeyInput(input, protectedState) {
  if (!(input instanceof HTMLInputElement)) return;
  input.dataset.apiKeyProtected = protectedState ? '1' : '0';
  input.classList.add('is-masked');
  if (protectedState) {
    input.setAttribute('aria-label', 'API Key 已配置，密钥已隐藏');
    input.title = 'API Key 已配置，密钥已隐藏';
  } else {
    input.removeAttribute('title');
  }
}

function isProtectedApiKeyInput(input) {
  return input instanceof HTMLInputElement && input.dataset.apiKeyProtected === '1' && apiKeyValueIsMasked(input.value);
}

function syncCurrentAccountApiOverview(provider, apiKey) {
  const currentUser = String(currentUserStorageKey || '').trim().toLowerCase();
  if (!currentUser) return;
  const row = Array.from(document.querySelectorAll('[data-system-user-row]')).find((item) => (
    item instanceof HTMLElement && String(item.dataset.systemUsername || '').trim().toLowerCase() === currentUser
  ));
  if (!(row instanceof HTMLElement)) return;
  const providerClass = providerClassForOverview(provider);
  const detailRow = row.nextElementSibling;
  const detailCell = detailRow instanceof HTMLElement
    ? detailRow.querySelector(`[data-system-api-key-cell][data-system-provider="${provider}"]`)
    : null;
  if (detailCell instanceof HTMLElement) {
    detailCell.dataset.systemApiKey = String(apiKey || '').trim();
    detailCell.textContent = displayApiKeyLabel(apiKey);
  }
  const total = 1;
  const configured = String(apiKey || '').trim() ? 1 : 0;
  const overviewNode = row.querySelector(`.system-provider-mark.${providerClass}`);
  if (overviewNode) setText(overviewNode, `${providerLabelForOverview(provider)} ${configured}/${total}`);
}

function applyProviderApiKeyToModelInputs(provider, apiKey) {
  const normalizedProvider = String(provider || '').trim();
  const normalizedKey = String(apiKey || '').trim();
  apiModelKeyInputs.forEach((input) => {
    if (!(input instanceof HTMLInputElement)) return;
    const scope = input.dataset.keyScope || input.dataset.modelValue || '';
    if (providerForKeyScope(scope) !== normalizedProvider) return;
    input.value = normalizedKey;
  });
  if (
    apiModelInput instanceof HTMLInputElement
    && apiKeyInput instanceof HTMLInputElement
    && providerForModel(apiModelInput.value) === normalizedProvider
  ) {
    apiKeyInput.value = normalizedKey;
    syncApiHiddenInputs();
  }
}

function syncProviderApiKeyEverywhere(provider, apiKey) {
  setProviderApiKey(provider, apiKey);
  applyProviderApiKeyToModelInputs(provider, apiKey);
  syncCurrentAccountApiOverview(provider, apiKey);
}

function setModelTestState(modelValue, state, message = '') {
  const scope = keyScopeForModel(modelValue) || String(modelValue || '').trim();
  const defaultKey = state === 'success'
    ? 'testPassed'
    : (state === 'error' ? 'testFailed' : (state === 'testing' ? 'testing' : 'notTested'));
  const defaultFallbacks = {
    testPassed: '已通过',
    testFailed: '测试失败',
    testing: '测试中',
    notTested: '未测试',
  };
  const normalizedMessage = String(message || '').trim();
  const messageKey = embeddedI18n[i18nState.language]?.[normalizedMessage] || i18nState.messages[normalizedMessage]
    ? normalizedMessage
    : defaultKey;
  const defaultMessage = tWithFallback(messageKey, {}, defaultFallbacks[messageKey] || defaultFallbacks[defaultKey] || '');
  apiModelStateNodes.forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    const matchesModel = node.dataset.modelValue && node.dataset.modelValue === modelValue;
    const matchesScope = node.dataset.keyScope && node.dataset.keyScope === scope;
    if (!matchesModel && !matchesScope) return;
    node.dataset.i18n = messageKey;
    node.dataset.i18nVars = '{}';
    if (state === 'testing' && !message) {
      node.innerHTML = `${tWithFallback('testing', {}, defaultFallbacks.testing)}<span class="api-model-state-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span>`;
    } else {
      node.textContent = normalizedMessage && messageKey === defaultKey ? normalizedMessage : defaultMessage;
    }
    node.classList.toggle('is-success', state === 'success');
    node.classList.toggle('is-error', state === 'error');
    node.classList.toggle('is-testing', state === 'testing');
  });
  const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
  const selectedScope = selectedModel ? keyScopeForModel(selectedModel) : '';
  if (selectedModel && (selectedModel === modelValue || selectedScope === scope || selectedScope === modelValue)) {
    if (state === 'testing') {
      setCreateAiTestingState();
    } else if (state === 'success') {
      setCreateAiTestResultState('success', t('testPassed'));
    } else if (state === 'error') {
      setCreateAiTestResultState('error', message || t('testFailed'));
    } else {
      resetCreateAiTestState();
    }
    refreshCreateApiSummary();
  } else {
    syncConfirmCreateButtonState();
  }
}

function configForModelTestRecord(modelValue, apiUrl = '') {
  const apiKey = apiKeyForModel(modelValue);
  const provider = providerForKeyScope(modelValue);
  const isProviderScope = modelValue === 'gemini' || modelValue === 'azure';
  const apiModel = isProviderScope ? provider : effectiveApiModelForModel(modelValue);
  return {
    apiUrl: normalizeApiUrlForCache(isProviderScope ? provider : (effectiveApiUrlForModel(modelValue) || apiUrl)),
    apiKey,
    apiModel,
  };
}

function modelTestFingerprint(config) {
  const normalized = [
    normalizeApiUrlForCache(config && config.apiUrl),
    config && config.apiKey,
    config && config.apiModel,
  ].map((value) => String(value || '').trim()).join('\n');
  let hash = 0;
  for (let index = 0; index < normalized.length; index += 1) {
    hash = ((hash << 5) - hash + normalized.charCodeAt(index)) | 0;
  }
  return `model-test:${hash}:${normalized.length}`;
}

function rememberTestedModel(modelValue, apiUrl) {
  if (!modelValue) return;
  const config = configForModelTestRecord(modelValue, apiUrl);
  if (!config.apiUrl || !config.apiKey || !config.apiModel) {
    setStoredTestedModel(modelValue, null);
    setModelTestState(modelValue, 'idle');
    return;
  }
  setStoredTestedModel(modelValue, {
    state: 'success',
    fingerprint: modelTestFingerprint(config),
    api_url: config.apiUrl,
    api_model: config.apiModel,
    tested_at: new Date().toISOString(),
  });
  setModelTestState(modelValue, 'success', t('testPassed'));
  const scope = keyScopeForModel(modelValue);
  if (scope && scope !== modelValue) rememberTestedModel(scope, apiUrl);
}

function rememberFailedModelTest(modelValue, apiUrl) {
  if (!modelValue) return;
  const config = configForModelTestRecord(modelValue, apiUrl);
  if (!config.apiUrl || !config.apiKey || !config.apiModel) {
    setStoredTestedModel(modelValue, null);
    setModelTestState(modelValue, 'idle');
    return;
  }
  setStoredTestedModel(modelValue, {
    state: 'error',
    fingerprint: modelTestFingerprint(config),
    api_url: config.apiUrl,
    api_model: config.apiModel,
    tested_at: new Date().toISOString(),
  });
  setModelTestState(modelValue, 'error');
  const scope = keyScopeForModel(modelValue);
  if (scope && scope !== modelValue) rememberFailedModelTest(scope, apiUrl);
}

function modelValuesForProvider(provider) {
  const normalizedProvider = String(provider || '').trim();
  const values = new Set();
  [userLlmModelSelect, createAiModelSelect].forEach((select) => {
    if (!(select instanceof HTMLSelectElement)) return;
    Array.from(select.options).forEach((option) => {
      if (option.dataset.provider === normalizedProvider && option.value) values.add(option.value);
    });
  });
  if (normalizedProvider === 'gemini') values.add('gemini');
  if (normalizedProvider === 'azure') values.add('azure');
  if (normalizedProvider === 'deepseek') values.add('deepseek-v4-flash');
  return Array.from(values);
}

function currentAccountApiDetailCell(selector) {
  const currentUser = String(currentUserStorageKey || '').trim().toLowerCase();
  const row = Array.from(document.querySelectorAll('[data-system-user-row]')).find((item) => (
    item instanceof HTMLElement && String(item.dataset.systemUsername || '').trim().toLowerCase() === currentUser
  ));
  const detailRow = row instanceof HTMLElement ? row.nextElementSibling : null;
  return detailRow instanceof HTMLElement ? detailRow.querySelector(selector) : null;
}

function currentAccountTokenUsageForProvider(provider) {
  const cell = currentAccountApiDetailCell(`[data-system-token-daily-usage-cell][data-system-provider="${provider}"]`);
  return cell instanceof HTMLElement ? (Number.parseInt(String(cell.dataset.systemTokenDailyUsage || '0'), 10) || 0) : 0;
}

function renderApiTokenQuotaVisuals(provider = '') {
  document.querySelectorAll('[data-api-token-quota]').forEach((quota) => {
    if (!(quota instanceof HTMLElement)) return;
    const quotaProvider = String(quota.dataset.provider || '').trim();
    if (provider && quotaProvider !== provider) return;
    const usageCell = currentAccountApiDetailCell(`[data-system-token-daily-usage-cell][data-system-provider="${quotaProvider}"]`);
    const limitCell = currentAccountApiDetailCell(`[data-system-token-limit-cell][data-system-provider="${quotaProvider}"]`);
    const usage = usageCell instanceof HTMLElement
      ? (Number.parseInt(String(usageCell.dataset.systemTokenDailyUsage || '0'), 10) || 0)
      : (Number.parseInt(String(quota.dataset.tokenUsage || '0'), 10) || 0);
    const limit = limitCell instanceof HTMLElement
      ? (Number.parseInt(String(limitCell.dataset.systemTokenLimit || '0'), 10) || 0)
      : (Number.parseInt(String(quota.dataset.tokenLimit || '0'), 10) || 0);
    const remaining = Math.max(0, limit - usage);
    const percent = limit > 0 ? Math.min(100, Math.max(0, (remaining / limit) * 100)) : 0;
    quota.dataset.tokenUsage = String(usage);
    quota.dataset.tokenLimit = String(limit);
    quota.style.setProperty('--quota-percent', `${percent}%`);
    const fillNode = quota.querySelector('[data-token-quota-fill]');
    const percentNode = quota.querySelector('[data-token-quota-percent]');
    const amountNode = quota.querySelector('[data-token-quota-amount]');
    if (fillNode instanceof HTMLElement) fillNode.style.width = `${percent}%`;
    if (percentNode) percentNode.textContent = `${percent.toFixed(1).replace(/\.0$/, '')}%`;
    if (amountNode) amountNode.textContent = `${formatRunningTokenCount(remaining)}/${formatRunningTokenCount(limit)} Tokens`;
  });
}

function enforceTokenLimitModelTestStates(provider = '') {
  const providers = provider ? [provider] : ['gemini', 'azure', 'deepseek'];
  providers.forEach((itemProvider) => {
    const limitCell = currentAccountApiDetailCell(`[data-system-token-limit-cell][data-system-provider="${itemProvider}"]`);
    if (!(limitCell instanceof HTMLElement)) return;
    const dailyUsage = currentAccountTokenUsageForProvider(itemProvider);
    const dailyLimit = Number.parseInt(String(limitCell.dataset.systemTokenLimit || '0'), 10) || 0;
    if (dailyUsage < dailyLimit) return;
    modelValuesForProvider(itemProvider).forEach((modelValue) => {
      setStoredTestedModel(modelValue, null);
      setModelTestState(modelValue, 'error', t('testFailed'));
    });
    if (selectedCreateAiModelValue() && providerForModel(apiModelInput instanceof HTMLInputElement ? apiModelInput.value : '') === itemProvider) {
      clearApiTestSuccessCache();
      lastApiTestResult = { ok: false, message: apiTestTokenLimitMessage };
      showRunModeBanner('keyword', lastApiTestResult.message);
      if (createAiTestResult) {
        setCreateAiTestResultState('error', compactCreateAiTestMessage(lastApiTestResult.message), lastApiTestResult.message);
      }
    }
  });
}

function modelStoredTestState(modelValue) {
  const record = testedModelRecord(modelValue);
  if (!record || typeof record !== 'object') return 'idle';
  const config = configForModelTestRecord(modelValue, record.api_url || '');
  if (!config.apiUrl || !config.apiKey || !config.apiModel || !record.fingerprint) return 'idle';
  const fingerprint = modelTestFingerprint(config);
  if (fingerprint !== record.fingerprint) return 'idle';
  return record.state === 'success' ? 'success' : (record.state === 'error' ? 'error' : 'idle');
}

function modelHasPassedTest(modelValue) {
  return modelStoredTestState(modelValue) === 'success';
}

function clearTestedModel(modelValue) {
  if (!modelValue) return;
  setStoredTestedModel(modelValue, null);
  setModelTestState(modelValue, 'idle');
}

function restoreModelApiConfigUi() {
  const savedApiUrl = apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '';
  const savedApiModel = apiModelInput instanceof HTMLInputElement ? apiModelInput.value.trim() : '';
  const savedApiUsesCustomModel = Boolean(savedApiUrl && savedApiModel && !savedApiMatchesBuiltInOption());
  customApiUrlInputs.forEach((input) => {
    if (!(input instanceof HTMLInputElement)) return;
    const modelValue = input.dataset.modelValue || '';
    input.value = (savedApiUsesCustomModel && modelValue === 'custom-model' ? savedApiUrl : '')
      || (modelValue === 'custom-model' ? String(savedUserModelSettings.custom_api_url || '') : '')
      || input.value
      || '';
  });
  customApiModelInputs.forEach((input) => {
    if (!(input instanceof HTMLInputElement)) return;
    const modelValue = input.dataset.modelValue || '';
    input.value = (savedApiUsesCustomModel && modelValue === 'custom-model' ? savedApiModel : '')
      || (modelValue === 'custom-model' ? String(savedUserModelSettings.custom_api_model || '') : '')
      || input.value
      || '';
  });
  apiModelKeyInputs.forEach((input) => {
    if (!(input instanceof HTMLInputElement)) return;
    const keyScope = input.dataset.keyScope || input.dataset.modelValue || '';
    const provider = providerForKeyScope(keyScope);
    const serverKey = provider && savedProviderApiKeys ? String(savedProviderApiKeys[provider] || '').trim() : '';
    input.value = serverKey;
    setProtectedApiKeyInput(input, apiKeyValueIsMasked(serverKey));
  });
  apiModelStateNodes.forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    const modelValue = node.dataset.modelValue || node.dataset.keyScope || '';
    const state = modelStoredTestState(modelValue);
    setModelTestState(modelValue, state);
  });
  customModelValues().forEach((value) => syncCustomModelDisplayName(value));
}

function customModelSettingsPayload() {
  return customModelValues()
    .filter((value) => value !== 'custom-model')
    .map((value) => ({
      id: value,
      label: customModelLabel(value),
      api_key: apiKeyForModel(value),
      api_url: customApiConfigForModel(value).apiUrl,
      api_model: customApiConfigForModel(value).apiModel,
    }));
}

function mountSavedCustomModels() {
  const customModels = Array.isArray(savedUserModelSettings.custom_models) ? savedUserModelSettings.custom_models : [];
  const anchor = document.querySelector('[data-api-model-option][data-model-value="custom-model"]')?.closest?.('.api-provider-card');
  if (!(anchor instanceof HTMLElement)) return;
  let insertAfter = anchor;
  customModels.forEach((item, index) => {
    if (!item || typeof item !== 'object') return;
    const modelValue = String(item.id || `custom-model-${index + 1}`).trim();
    if (!modelValue || document.querySelector(`[data-custom-model-card="${CSS.escape(modelValue)}"]`)) return;
    customModelMaxIndex = Math.max(customModelMaxIndex, customModelIndex(modelValue));
    const card = renderCustomModelCard(modelValue, item);
    insertAfter.insertAdjacentElement('afterend', card);
    insertAfter = card;
    ensureCustomModelSelectOption(modelValue, customModelLabel(modelValue));
  });
  refreshApiModelCollections();
  customModelValues().forEach((value) => syncCustomModelDisplayName(value));
}

function bindApiModelControls(root) {
  const scopeRoot = root instanceof HTMLElement ? root : document;
  scopeRoot.querySelectorAll('[data-api-model-option]').forEach((button) => {
    if (!(button instanceof HTMLButtonElement) || button.dataset.boundApiModelOption === '1') return;
    button.dataset.boundApiModelOption = '1';
    button.addEventListener('click', () => {
      const value = button.dataset.modelValue || '';
      if (!value || !(userLlmModelSelect instanceof HTMLSelectElement)) return;
      userLlmModelSelect.value = value;
      applyInlineModelSelection(userLlmModelSelect);
      scheduleCreateDraftAutosave();
    });
  });
  scopeRoot.querySelectorAll('[data-api-model-key]').forEach((input) => {
    if (!(input instanceof HTMLInputElement) || input.dataset.boundApiModelKey === '1') return;
    input.dataset.boundApiModelKey = '1';
    input.addEventListener('copy', (event) => {
      if (!isProtectedApiKeyInput(input)) return;
      event.preventDefault();
      setText(apiFeedback, 'API Key 已隐藏，不允许复制');
    });
    input.addEventListener('cut', (event) => {
      if (!isProtectedApiKeyInput(input)) return;
      event.preventDefault();
      setText(apiFeedback, 'API Key 已隐藏，不允许复制');
    });
    input.addEventListener('beforeinput', () => {
      if (!isProtectedApiKeyInput(input)) return;
      input.value = '';
      setProtectedApiKeyInput(input, false);
    });
    input.addEventListener('input', () => {
      const modelValue = input.dataset.modelValue || '';
      const keyScope = input.dataset.keyScope || modelValue;
      const nextKey = input.value.trim();
      setProtectedApiKeyInput(input, apiKeyValueIsMasked(nextKey));
      if (modelValue.startsWith('custom-model')) syncCustomApiPreview(modelValue);
      const provider = providerForKeyScope(keyScope);
      if (provider && !modelValue.startsWith('custom-model-')) {
        setProviderApiKey(provider, nextKey);
        syncCurrentAccountApiOverview(provider, nextKey);
      }
      clearTestedModel(modelValue || keyScope);
      if (
        apiModelInput instanceof HTMLInputElement
        && (isSelectedModelValue(keyScope) || isSelectedModelValue(modelValue))
      ) {
        apiKeyInput.value = input.value.trim();
        syncApiHiddenInputs();
        scheduleCreateDraftAutosave();
      }
    });
  });
  scopeRoot.querySelectorAll('[data-custom-api-url], [data-custom-api-model]').forEach((input) => {
    if (!(input instanceof HTMLInputElement) || input.dataset.boundCustomApiField === '1') return;
    input.dataset.boundCustomApiField = '1';
    input.addEventListener('input', () => {
      const modelValue = input.dataset.modelValue || '';
      syncCustomApiPreview(modelValue);
      if (input.hasAttribute('data-custom-api-model')) syncCustomModelDisplayName(modelValue);
      clearTestedModel(modelValue);
      if (apiModelInput instanceof HTMLInputElement && isSelectedModelValue(modelValue)) {
        apiUrlInput.value = effectiveApiUrlForModel(modelValue);
        apiModelInput.value = effectiveApiModelForModel(modelValue);
        syncApiHiddenInputs();
        scheduleCreateDraftAutosave();
      }
    });
  });
  scopeRoot.querySelectorAll('[data-api-model-show-key]').forEach((control) => {
    if (!(control instanceof HTMLElement) || control.dataset.boundApiModelShowKey === '1') return;
    control.dataset.boundApiModelShowKey = '1';
    const toggleModelKeyVisibility = () => {
      const scope = control.dataset.keyScope || control.dataset.modelValue || '';
      const keyInput = apiModelKeyInputs.find((item) => (
        item instanceof HTMLInputElement
        && ((item.dataset.keyScope || item.dataset.modelValue || '') === scope)
      ));
      if (!(keyInput instanceof HTMLInputElement)) return;
      const shouldShow = control instanceof HTMLInputElement ? control.checked : keyInput.classList.contains('is-masked');
      if (isProtectedApiKeyInput(keyInput)) {
        keyInput.classList.add('is-masked');
        control.setAttribute('aria-pressed', 'false');
        control.classList.remove('is-active');
        setText(apiFeedback, 'API Key 已隐藏，不允许显示');
        return;
      }
      keyInput.classList.toggle('is-masked', !shouldShow);
      control.setAttribute('aria-pressed', shouldShow ? 'true' : 'false');
      control.classList.toggle('is-active', shouldShow);
    };
    control.addEventListener(control instanceof HTMLInputElement ? 'change' : 'click', toggleModelKeyVisibility);
  });
  scopeRoot.querySelectorAll('[data-api-model-test]').forEach((button) => {
    if (!(button instanceof HTMLButtonElement) || button.dataset.boundApiModelTest === '1') return;
    button.dataset.boundApiModelTest = '1';
    button.addEventListener('click', async () => {
      const value = modelValueForTestButton(button);
      if (!value || !(userLlmModelSelect instanceof HTMLSelectElement)) return;
      userLlmModelSelect.value = value;
      applyInlineModelSelection(userLlmModelSelect);
      resetCreateAiModelPlaceholder();
      syncApiInputsForModelCardTest(value);
      setModelTestState(value, 'testing');
      setProviderTestDetail(button, t('testingApi'));
      const result = await testCurrentApiConfig({ showModal: false, source: 'model-card' });
      setProviderTestDetail(button, result?.message || t('apiTestFailed'), result?.ok ? 'success' : 'error');
      if (result && result.ok) {
        rememberTestedModel(value, result.api_url || effectiveApiUrlForModel(value));
      } else {
        rememberFailedModelTest(value, effectiveApiUrlForModel(value));
        setModelTestState(value, 'error', (result && result.message) || t('apiTestFailed'));
      }
      scheduleCreateDraftAutosave();
    });
  });
}

function setProviderTestDetail(button, message, state = 'testing') {
  const row = button.closest('.api-model-key-row');
  if (!row) return;
  let detail = row.nextElementSibling;
  if (!detail?.matches('.api-test-detail')) {
    detail = document.createElement('p');
    detail.className = 'api-test-detail';
    detail.setAttribute('role', 'status');
    row.after(detail);
  }
  detail.dataset.state = state;
  detail.textContent = message;
}

function clearApiTestSuccessCache() {
  try {
    if (window.localStorage) window.localStorage.removeItem(apiTestSuccessCacheKey);
  } catch (error) {}
}

function normalizeApiUrlForCache(apiUrl) {
  const value = String(apiUrl || '').trim().replace(/\/+$/, '');
  if (!value) return '';
  return value.includes('/chat/completions') ? value : `${value}/chat/completions`;
}

function apiProviderName(apiUrl, apiModel) {
  const normalizedUrl = String(apiUrl || '').toLowerCase();
  const normalizedModel = String(apiModel || '').toLowerCase();
  if (normalizedUrl.includes('generativelanguage.googleapis.com') || normalizedModel.startsWith('gemini')) {
    return 'Gemini';
  }
  if (normalizedUrl.includes('openai.azure.com') || normalizedUrl.includes('services.ai.azure.com') || normalizedModel.startsWith('gpt-')) {
    return 'GPT（Azure）';
  }
  if (normalizedUrl.includes('api.deepseek.com') || normalizedModel.startsWith('deepseek')) {
    return 'DeepSeek';
  }
  return 'AI';
}

function apiModelDisplayName(apiModel) {
  const normalizedModel = String(apiModel || '').trim();
  const modelNames = {
    'gemini-3.1-pro-preview': 'Gemini 3.1 Pro',
    'gemini-3.5-flash': 'Gemini 3.5 Flash + 3.1 Pro',
    'gpt-5.5': 'GPT-5.5',
    'gpt-5.4': 'GPT-5.4',
    'gpt-5.4-mini': 'GPT-5.4 mini + GPT-5.5',
    'deepseek-v4-flash': 'DeepSeek V4 Flash',
    'custom-model': 'Custom Model',
    'deepseek-v4': 'Custom Model',
  };
  if (normalizedModel.startsWith('custom-model')) return customModelLabel(normalizedModel);
  return modelNames[normalizedModel] || normalizedModel || '未选择模型';
}

function readyRunModeMessage(apiUrl, apiModel, suffix = '') {
  const provider = apiProviderName(apiUrl, apiModel);
  const modelName = apiModelDisplayName(apiModel);
  return `AI 智能筛选已就绪：${provider} / ${modelName}${suffix}`;
}

async function fingerprintApiConfig(apiUrl, apiKey, apiModel) {
  const normalized = [normalizeApiUrlForCache(apiUrl), apiKey || '', apiModel || ''].map((value) => String(value).trim()).join('\n');
  if (window.crypto && window.crypto.subtle && window.TextEncoder) {
    const bytes = new TextEncoder().encode(normalized);
    const digest = await window.crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(digest)).map((byte) => byte.toString(16).padStart(2, '0')).join('');
  }
  let hash = 0;
  for (let index = 0; index < normalized.length; index += 1) {
    hash = ((hash << 5) - hash + normalized.charCodeAt(index)) | 0;
  }
  return `fallback:${hash}:${normalized.length}`;
}

async function getApiTestSuccessCacheForInputs(apiInputs) {
  const apiUrl = String(apiInputs && apiInputs.apiUrl || '').trim();
  const apiKey = String(apiInputs && apiInputs.apiKey || '').trim();
  const apiModel = String(apiInputs && apiInputs.apiModel || '').trim();
  if (!apiUrl || !apiKey || !apiModel) return null;
  const cache = readApiTestSuccessCache();
  if (!cache || cache.version !== apiTestSuccessCacheVersion || !cache.fingerprint) return null;
  const fingerprint = await fingerprintApiConfig(apiUrl, apiKey, apiModel);
  return fingerprint === cache.fingerprint ? cache : null;
}

async function rememberApiTestSuccess(apiInputs, payload) {
  const apiUrl = String(apiInputs && apiInputs.apiUrl || '').trim();
  const apiKey = String(apiInputs && apiInputs.apiKey || '').trim();
  const apiModel = String((payload && payload.api_model) || (apiInputs && apiInputs.apiModel) || '').trim();
  if (!apiUrl || !apiKey || !apiModel) return;
  const normalizedApiUrl = normalizeApiUrlForCache((payload && payload.api_url) || apiUrl);
  const provider = String((payload && payload.provider) || providerForModel(apiModel) || '').trim();
  const selectedModelValue = activeModelOptionValue();
  writeApiTestSuccessCache({
    version: apiTestSuccessCacheVersion,
    fingerprint: await fingerprintApiConfig(normalizedApiUrl, apiKey, apiModel),
    api_url: normalizedApiUrl,
    api_model: apiModel,
    tested_at: new Date().toISOString(),
  });
  if (provider) syncProviderApiKeyEverywhere(provider, apiKey);
  rememberTestedModel(apiModel, normalizedApiUrl);
  if (String(selectedModelValue || '').startsWith('custom-model')) rememberTestedModel(selectedModelValue, normalizedApiUrl);
}

function applyApiTestSuccessCache(cache, restored = false) {
  const apiModel = String(cache && cache.api_model || '').trim();
  lastApiTestResult = { ok: true, message: t('aiConfigPassed'), apiModel, cached: true };
  showRunModeBanner('ai', readyRunModeMessage(cache && cache.api_url, apiModel, restored ? '（已恢复 API 测试结果）' : ''));
}

async function restoreApiTestSuccessCache() {
  const cache = await getApiTestSuccessCacheForInputs(getCurrentApiInputs());
  if (cache) applyApiTestSuccessCache(cache, true);
}

function showDevModeModal() {
  if (!devModeModal || !devModePasswordInput) return;
  devModeModal.classList.remove('hidden');
  if (devModeError) devModeError.textContent = '';
  devModePasswordInput.value = '';
  devModePasswordInput.focus();
  document.body.style.overflow = 'hidden';
}

function hideDevModeModal() {
  if (!devModeModal) return;
  devModeModal.classList.add('hidden');
  document.body.style.overflow = '';
}

function validateDevModePassword() {
  if (!(devModePasswordInput instanceof HTMLInputElement)) return;
  const password = devModePasswordInput.value.trim();
  if (password === 'kantar.com') {
    hideDevModeModal();
    clearApiTestSuccessCache();
    const developerUrl = devModeLink instanceof HTMLElement
      ? String(devModeLink.dataset.developerUrl || '/developer')
      : '/developer';
    const opened = window.open(urlWithAuthSession(developerUrl), '_blank', 'noopener');
    if (opened) {
      opened.focus();
    } else {
      window.location.href = urlWithAuthSession(developerUrl);
    }
    return;
  }
  if (devModeError) devModeError.textContent = '密码错误';
  devModePasswordInput.focus();
}

function cleanUserProgressLabel(label) {
  return String(label || '')
    .replace(/\s*[·|-]?\s*elapsed\s+\d{1,2}:\d{2}(?::\d{2})?/gi, '')
    .replace(/\s*[·|-]?\s*remaining\s+\d{1,2}:\d{2}(?::\d{2})?/gi, '')
    .replace(/\s*[·|-]?\s*elapsed\s+[^·|-]+/gi, '')
    .replace(/\s*[·|-]?\s*remaining\s+[^·|-]+/gi, '')
    .trim();
}

async function parseJsonResponse(response) {
  const text = await response.text();
  try {
    return text ? JSON.parse(text) : {};
  } catch (error) {
    throw new Error(text ? text.slice(0, 500) : `请求失败：${response.status}`);
  }
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function filenameFromDisposition(disposition, fallback) {
  const header = String(disposition || '');
  const utfMatch = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (utfMatch) {
    try {
      return decodeURIComponent(utfMatch[1]);
    } catch (error) {
      return utfMatch[1];
    }
  }
  const match = header.match(/filename="?([^";]+)"?/i);
  return match ? match[1] : fallback;
}

async function readDownloadError(response) {
  const text = await response.text();
  try {
    const payload = JSON.parse(text);
    return payload.error || payload.message || text.slice(0, 500);
  } catch (error) {
    return text ? text.slice(0, 500) : `请求失败：${response.status}`;
  }
}

function currentArticleSource() {
  if (!(articleForm instanceof HTMLFormElement)) return '';
  return String(new FormData(articleForm).get('article_source') || '');
}

function getArticleSelectionCheckboxes() {
  return Array.from(document.querySelectorAll('.js-user-article-select'));
}

function getSelectedArticleIds() {
  return getArticleSelectionCheckboxes()
    .filter((checkbox) => checkbox instanceof HTMLInputElement && checkbox.checked)
    .map((checkbox) => checkbox.value.trim())
    .filter(Boolean);
}

function updateSelectedArticleState() {
  const checkboxes = getArticleSelectionCheckboxes();
  const selectedCount = getSelectedArticleIds().length;
  if (selectedCountNode) {
    setText(selectedCountNode, `已选择 ${selectedCount} 条新闻`);
  }
  if (selectAllArticlesButton instanceof HTMLButtonElement) {
    selectAllArticlesButton.disabled = checkboxes.length === 0 || selectedCount === checkboxes.length;
  }
  if (clearAllArticlesButton instanceof HTMLButtonElement) {
    clearAllArticlesButton.disabled = checkboxes.length === 0 || selectedCount === 0;
  }
}

function buildSelectedArticleFormData() {
  if (!(articleForm instanceof HTMLFormElement)) return null;
  const selectedArticleIds = getSelectedArticleIds();
  if (!selectedArticleIds.length) {
    setText(exportFeedback, '请至少选择 1 条新闻');
    return null;
  }
  const formData = new FormData(articleForm);
  appendCurrentApiSettings(formData);
  formData.append('article_selection_mode', 'selected');
  selectedArticleIds.forEach((articleId) => formData.append('selected_article_ids', articleId));
  return { formData, selectedCount: selectedArticleIds.length };
}

function buildCompletedTaskArticleFormData() {
  const articleSource = String(currentRunningArticleSource || currentArticleSource() || '').trim();
  if (!articleSource) {
    setText(runningActionFeedback || runFeedback || exportFeedback, '抓取结果还未同步完成，请返回任务管理刷新后再试。');
    return null;
  }
  const formData = new FormData();
  formData.append('country_code', currentCountryCode);
  formData.append('article_source', articleSource);
  appendCurrentApiSettings(formData);
  return { formData, selectedCount: Math.max(1, Number.parseInt(currentRunningArticleCount || '1', 10) || 1) };
}

function syncRunningDownloadButtons() {
  const briefingReady = Boolean(String(currentRunningBriefingDownloadUrl || '').trim());
  const summaryReady = Boolean(String(currentRunningSummaryExcelDownloadUrl || '').trim());
  document.querySelectorAll('[data-running-action]').forEach((button) => {
    if (!(button instanceof HTMLButtonElement)) return;
    const action = button.getAttribute('data-running-action') || '';
    const ready = action === 'briefing' ? briefingReady : summaryReady;
    button.disabled = !ready;
    button.classList.toggle('is-disabled', !ready);
    button.setAttribute('aria-disabled', ready ? 'false' : 'true');
  });
}

function syncRunningDownloadStateFromPayload(payload) {
  if (!payload || typeof payload !== 'object') return;
  currentRunningArticleSource = payload.article_source || currentRunningArticleSource || '';
  currentRunningArticleCount = Number.parseInt(payload.article_count ?? currentRunningArticleCount ?? '0', 10) || 0;
  currentRunningBriefingDownloadUrl = payload.briefing_download_url || currentRunningBriefingDownloadUrl || '';
  currentRunningSummaryExcelDownloadUrl = payload.summary_excel_download_url || currentRunningSummaryExcelDownloadUrl || '';
  syncRunningDownloadButtons();
}

async function refreshCurrentRunningDownloadState() {
  const jobId = String(currentRunningJobId || '').trim();
  if (!jobId || jobId.startsWith('view-') || jobId.startsWith('pending-')) return null;
  const response = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
  const payload = await parseJsonResponse(response);
  if (!response.ok) throw new Error(payload.error || '获取任务结果失败');
  syncRunningDownloadStateFromPayload(payload);
  return payload;
}

function setUserManualField(id, value) {
  const field = document.getElementById(id);
  if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement || field instanceof HTMLSelectElement) {
    field.value = value || '';
  }
}

function fillUserManualArticleForm(dataset) {
  setUserManualField('user-manual-article-id', dataset.manualArticleId || '');
  setUserManualField('user-manual-article-platform', dataset.platformLabel || '');
  setUserManualField('user-manual-article-title', dataset.title || '');
  setUserManualField('user-manual-article-title-zh', dataset.titleTranslated || '');
  setUserManualField('user-manual-article-url', dataset.articleUrl || '');
  setUserManualField('user-manual-article-source-name', dataset.sourceName || '');
  setUserManualField('user-manual-article-published', dataset.publishedAt || '');
  setUserManualField('user-manual-article-summary', dataset.summary || '');
  setUserManualField('user-manual-article-dimensions', dataset.surveyDimensions || '');
  setUserManualField('user-manual-article-question-ids', dataset.surveyQuestionIds || '');
  setUserManualField('user-manual-article-examples', dataset.surveyIndicatorExamples || '');
  setUserManualField('user-manual-article-sentiment', dataset.briefingSentiment || 'Neutral');
  setUserManualField('user-manual-article-industry-category', dataset.industryTrendCategory || '');
  setUserManualField('user-manual-article-industry-impact', dataset.industryTrendImpact || '');
  setUserManualField('user-manual-article-industry-reason', dataset.industryTrendReason || '');
  const trendFlag = document.getElementById('user-manual-article-industry-flag');
  if (trendFlag instanceof HTMLInputElement) {
    trendFlag.checked = dataset.industryTrendFlag === '1';
  }
}

function resetUserManualArticleForm() {
  if (userManualForm instanceof HTMLFormElement) {
    userManualForm.reset();
    setUserManualField('user-manual-article-id', '');
  }
}

function ensureDbAfterSourceForManual() {
  const selectedSource = currentArticleSource();
  if (!selectedSource.startsWith('db:') || !selectedSource.endsWith(':after')) {
    setText(userManualFeedback, '请先选择 SQLite 的 after 数据源，再保存新闻。');
    return '';
  }
  return selectedSource;
}

function syncApiHiddenInputs() {
  return;
}

function ensureCurrentApiSettingsForSubmit() {
  if (!(apiUrlInput instanceof HTMLInputElement) || !(apiKeyInput instanceof HTMLInputElement) || !(apiModelInput instanceof HTMLInputElement)) return;
  if (apiUrlInput.disabled || apiKeyInput.disabled || apiModelInput.disabled) {
    return;
  }
  const currentActiveModule = document.querySelector('[data-user-module].is-active');
  const inCreateConfigFlow = currentActiveModule instanceof HTMLElement && isCreateConfigModuleId(currentActiveModule.id);
  const createFlowModel = inCreateConfigFlow && createAiModelSelect instanceof HTMLSelectElement
    ? createAiModelSelect.value
    : '';
  if (inCreateConfigFlow && !resolveModelSelectionValue(createFlowModel)) {
    return;
  }
  const selectedModel = resolveModelSelectionValue(
    createFlowModel
      || (!inCreateConfigFlow && activeModelOptionValue())
      || (!inCreateConfigFlow && userLlmModelSelect instanceof HTMLSelectElement ? userLlmModelSelect.value : '')
      || (!inCreateConfigFlow && apiModelInput instanceof HTMLInputElement ? apiModelInput.value : '')
  );
  if (selectedModel) {
    const apiUrl = effectiveApiUrlForModel(selectedModel);
    const apiModel = effectiveApiModelForModel(selectedModel);
    const apiKey = apiKeyForModel(selectedModel);
    if (apiUrl) apiUrlInput.value = apiUrl;
    if (apiModel) apiModelInput.value = apiModel;
    if (apiKey) apiKeyInput.value = apiKey;
    [userLlmModelSelect, createAiModelSelect].forEach((select) => {
      if (select instanceof HTMLSelectElement && Array.from(select.options).some((option) => option.value === selectedModel)) {
        select.value = selectedModel;
      }
    });
  }
}

function syncInlineModelSelectFromInputs() {
  let selectedModel = '';
  if (apiModelInput instanceof HTMLInputElement) selectedModel = apiModelInput.value.trim();
  selectedModel = normalizeModelValue(selectedModel);
  if (
    selectedModel
    && !apiModelOptionButtons.some((button) => button instanceof HTMLElement && button.dataset.modelValue === selectedModel)
    && customApiModelInputs.some((input) => input instanceof HTMLInputElement && input.value.trim() === selectedModel)
  ) {
    const matchedCustomInput = customApiModelInputs.find((input) => input instanceof HTMLInputElement && input.value.trim() === selectedModel);
    selectedModel = matchedCustomInput?.dataset.modelValue || selectedModel;
  }
  if (selectedModel === 'deepseek-v4') selectedModel = 'custom-model';
  if (
    selectedModel.startsWith('gpt-5.')
    && !apiModelOptionButtons.some((button) => button instanceof HTMLElement && button.dataset.modelValue === selectedModel)
  ) {
    selectedModel = 'gpt-5.4-mini';
  }
  if (
    selectedModel
    && !apiModelOptionButtons.some((button) => button instanceof HTMLElement && button.dataset.modelValue === selectedModel)
    && customApiModelInputs.some((input) => input instanceof HTMLInputElement && input.value.trim() === selectedModel)
  ) {
    const matchedCustomInput = customApiModelInputs.find((input) => input instanceof HTMLInputElement && input.value.trim() === selectedModel);
    selectedModel = matchedCustomInput?.dataset.modelValue || selectedModel;
  }
  if (selectedModel && !apiModelOptionButtons.some((button) => button instanceof HTMLElement && button.dataset.modelValue === selectedModel)) {
    selectedModel = apiModelOptionButtons.find((button) => button instanceof HTMLElement && button.dataset.modelValue)?.dataset.modelValue || selectedModel;
  }
  [userLlmModelSelect].forEach((select) => {
    if (!(select instanceof HTMLSelectElement)) return;
    const option = Array.from(select.options).find((item) => item.value === selectedModel);
    if (option) select.value = selectedModel;
  });
  apiModelOptionButtons.forEach((button) => {
    const selected = button instanceof HTMLElement && button.dataset.modelValue === selectedModel;
    button.classList.toggle('is-selected', selected);
    button.setAttribute('aria-pressed', selected ? 'true' : 'false');
  });
  document.querySelectorAll('[data-provider-api-url-preview]').forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    const provider = node.dataset.providerApiUrlPreview || '';
    const card = node.closest('.api-provider-card');
    const selectedProviderModel = card?.querySelector?.('[data-api-model-option].is-selected[data-model-value]');
    const fallbackProviderModel = card?.querySelector?.('[data-api-model-option][data-model-value]');
    const modelValue = selectedProviderModel instanceof HTMLElement
      ? selectedProviderModel.dataset.modelValue
      : (fallbackProviderModel instanceof HTMLElement ? fallbackProviderModel.dataset.modelValue : '');
    const option = modelValue && providerForModel(modelValue) === provider ? modelOptionForValue(modelValue) : null;
    if (option) node.textContent = option.dataset.apiUrl || '';
  });
  const activeCreateOption = selectedModel
    ? createAiModelOptions.find((option) => option.dataset.modelValue === selectedModel)
    : null;
  if (activeCreateOption) {
    if (createAiModelValue) {
      createAiModelValue.removeAttribute('data-i18n');
      createAiModelValue.textContent = activeCreateOption.textContent.trim();
    }
    createAiModelOptions.forEach((option) => {
      const selected = option === activeCreateOption;
      option.classList.toggle('is-selected', selected);
      option.setAttribute('aria-selected', selected ? 'true' : 'false');
    });
  } else {
    if (createAiModelValue) {
      createAiModelValue.setAttribute('data-i18n', 'selectAiModelPlaceholder');
      createAiModelValue.textContent = t('selectAiModelPlaceholder');
    }
    createAiModelOptions.forEach((option) => {
      option.classList.remove('is-selected');
      option.setAttribute('aria-selected', 'false');
    });
  }
}

function activeModelOptionValue() {
  const activeButton = apiModelOptionButtons.find((button) => button instanceof HTMLElement && button.classList.contains('is-selected'));
  if (activeButton instanceof HTMLElement && activeButton.dataset.modelValue) return activeButton.dataset.modelValue;
  if (userLlmModelSelect instanceof HTMLSelectElement && userLlmModelSelect.value) return userLlmModelSelect.value;
  return '';
}

function isSelectedModelValue(modelValue) {
  const value = String(modelValue || '').trim();
  return Boolean(value && activeModelOptionValue() === value);
}

function resolveModelSelectionValue(modelValue) {
  const value = String(modelValue || '').trim();
  if (!value) return '';
  if (modelOptionForValue(value) || modelOptionForValue(value, createAiModelSelect)) return value;
  const matchedCustomInput = customApiModelInputs.find((input) => (
    input instanceof HTMLInputElement
    && input.value.trim() === value
    && String(input.dataset.modelValue || '').startsWith('custom-model')
  ));
  return matchedCustomInput?.dataset.modelValue || value;
}

function modelValueForTestButton(button) {
  if (!(button instanceof HTMLElement)) return '';
  if (button.dataset.modelValue) return button.dataset.modelValue;
  const card = button.closest('.api-provider-card');
  const selectedModel = card ? card.querySelector('[data-api-model-option].is-selected[data-model-value]') : null;
  if (selectedModel instanceof HTMLElement && selectedModel.dataset.modelValue) return selectedModel.dataset.modelValue;
  const firstModel = card ? card.querySelector('[data-api-model-option][data-model-value]') : null;
  return firstModel instanceof HTMLElement ? (firstModel.dataset.modelValue || '') : '';
}

function applyInlineModelSelection(sourceSelect = userLlmModelSelect) {
  if (!(sourceSelect instanceof HTMLSelectElement)) return;
  if (!(apiUrlInput instanceof HTMLInputElement) || !(apiKeyInput instanceof HTMLInputElement) || !(apiModelInput instanceof HTMLInputElement)) return;
  const selectedOption = sourceSelect.selectedOptions[0];
  if (!selectedOption) return;
  if (sourceSelect === createAiModelSelect && !selectedOption.value) {
    apiUrlInput.value = '';
    apiKeyInput.value = '';
    apiModelInput.value = '';
    if (userLlmModelSelect instanceof HTMLSelectElement) userLlmModelSelect.value = '';
    apiModelOptionButtons.forEach((button) => {
      button.classList.remove('is-selected');
      button.setAttribute('aria-pressed', 'false');
    });
    if (createAiModelValue) {
      createAiModelValue.setAttribute('data-i18n', 'selectAiModelPlaceholder');
      createAiModelValue.textContent = t('selectAiModelPlaceholder');
    }
    clearApiTestSuccessCache();
    resetCreateAiTestState();
    syncApiHiddenInputs();
    refreshCreateApiSummary();
    initializeRunModeBanner();
    return;
  }
  const apiUrl = effectiveApiUrlForModel(selectedOption.value) || selectedOption.dataset.apiUrl || '';
  apiUrlInput.value = apiUrl;
  apiModelInput.value = effectiveApiModelForModel(selectedOption.value);
  apiKeyInput.value = apiKeyForModel(selectedOption.value);
  [userLlmModelSelect, createAiModelSelect].forEach((select) => {
    if (select instanceof HTMLSelectElement && select !== sourceSelect) select.value = selectedOption.value;
  });
  apiModelOptionButtons.forEach((button) => {
    const selected = button instanceof HTMLElement && button.dataset.modelValue === selectedOption.value;
    button.classList.toggle('is-selected', selected);
    button.setAttribute('aria-pressed', selected ? 'true' : 'false');
  });
  clearApiTestSuccessCache();
  resetCreateAiTestState();
  syncApiHiddenInputs();
  refreshCreateApiSummary();
  initializeRunModeBanner();
}

function setCreateAiModelDropdown(open) {
  if (!createAiModelDropdown || !createAiModelTrigger) return;
  if (open && createAiModelTrigger.disabled) return;
  if (open && typeof setBrandPresetDropdown === 'function') setBrandPresetDropdown(false);
  createAiModelDropdown.hidden = !open;
  createAiModelTrigger.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (createAiModelPicker) createAiModelPicker.classList.toggle('is-layer-active', open);
  createAiModelPicker?.closest?.('.create-form-actions')?.classList.toggle('is-layer-active', open);
  createAiModelPicker?.closest?.('.create-main')?.classList.toggle('is-layer-active', open);
}

function recommendedModelLabel() {
  return t('recommendedModelBadge');
}

function modelOptionDisplayText(option) {
  if (!(option instanceof HTMLElement)) return '';
  const value = option.dataset.modelValue || (option instanceof HTMLOptionElement ? option.value : '');
  const base = String(option.dataset.modelBaseLabel || '').trim()
    || String(option.textContent || '').replace(/\s*(?:★\s*)?(?:推荐|Recommended)\s*$/i, '').trim();
  if (base) option.dataset.modelBaseLabel = base;
  return base;
}

function refreshRecommendedModelLabels(root = document) {
  const scope = root && typeof root.querySelectorAll === 'function' ? root : document;
  scope.querySelectorAll('.range-ai-option[data-model-value="gpt-5.4"], option[value="gpt-5.4"]').forEach((option) => {
    const label = modelOptionDisplayText(option);
    if (!(option instanceof HTMLElement) || !label) return;
    if (option.classList.contains('range-ai-option')) {
      const base = option.dataset.modelBaseLabel || label.replace(/\s*(?:★\s*)?(?:推荐|Recommended)\s*$/i, '').trim();
      option.innerHTML = `<span>${escapeHtml(base)}</span><span class="range-ai-recommended-badge" data-i18n="recommendedModelBadge">${escapeHtml(recommendedModelLabel())}</span>`;
    } else {
      option.textContent = label;
    }
  });
  if (createAiModelSelect instanceof HTMLSelectElement && createAiModelSelect.value === 'gpt-5.4' && createAiModelValue) {
    const selectedOption = createAiModelDropdown?.querySelector?.('[data-model-value="gpt-5.4"]')
      || Array.from(createAiModelSelect.options).find((item) => item.value === 'gpt-5.4');
    if (selectedOption instanceof HTMLElement) createAiModelValue.textContent = modelOptionDisplayText(selectedOption);
  }
}

function setCreateAiControlsLocked(locked) {
  const isLocked = Boolean(locked);
  if (isLocked) setCreateAiModelDropdown(false);
  if (createAiModelTrigger instanceof HTMLButtonElement) {
    if (isLocked && document.activeElement === createAiModelTrigger) createAiModelTrigger.blur();
    createAiModelTrigger.disabled = isLocked;
    createAiModelTrigger.setAttribute('aria-disabled', isLocked ? 'true' : 'false');
  }
  if (createAiModelSelect instanceof HTMLSelectElement) createAiModelSelect.disabled = isLocked;
  createAiModelOptions.forEach((option) => {
    if (isLocked && document.activeElement === option) option.blur();
    if (option instanceof HTMLButtonElement) option.disabled = isLocked;
    option.setAttribute('aria-disabled', isLocked ? 'true' : 'false');
  });
  if (createAiModelPicker) createAiModelPicker.classList.toggle('is-disabled', isLocked);
}

function selectCreateAiModel(option, options = {}) {
  if (createAiModelTrigger instanceof HTMLButtonElement && createAiModelTrigger.disabled) return;
  if (!(option instanceof HTMLElement) || !(createAiModelSelect instanceof HTMLSelectElement)) return;
  const value = option.dataset.modelValue || '';
  refreshApiModelCollections();
  createAiModelSelect.value = value;
  const selectOption = Array.from(createAiModelSelect.options).find((item) => item.value === value);
  if (selectOption) {
    selectOption.dataset.provider = option.dataset.provider || '';
    selectOption.dataset.apiUrl = option.dataset.apiUrl || '';
  }
  if (createAiModelValue) {
    if (value) createAiModelValue.removeAttribute('data-i18n');
    else createAiModelValue.setAttribute('data-i18n', 'selectAiModelPlaceholder');
    createAiModelValue.textContent = value ? modelOptionDisplayText(option) : t('selectAiModelPlaceholder');
  }
  createAiModelOptions.forEach((item) => {
    const selected = item === option;
    item.classList.toggle('is-selected', selected);
    item.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  applyInlineModelSelection(createAiModelSelect);
  setCreateAiModelDropdown(false);
  if (options.autoTest && value) {
    window.setTimeout(() => {
      testCurrentApiConfig({ showModal: false, source: 'create' });
    }, 0);
  }
}

function resetCreateAiModelPlaceholder(options = {}) {
  if (!options.force && createTaskEntryMode !== 'new') return;
  if (createAiModelSelect instanceof HTMLSelectElement) createAiModelSelect.value = '';
  if (createAiModelValue) {
    createAiModelValue.setAttribute('data-i18n', 'selectAiModelPlaceholder');
    createAiModelValue.textContent = t('selectAiModelPlaceholder');
  }
  createAiModelOptions.forEach((option) => {
    option.classList.toggle('is-selected', !String(option.dataset.modelValue || '').trim());
    option.setAttribute('aria-selected', String(option.dataset.modelValue || '').trim() ? 'false' : 'true');
  });
  resetCreateAiTestState();
}

function selectedCreateAiModelValue() {
  return createAiModelSelect instanceof HTMLSelectElement ? String(createAiModelSelect.value || '').trim() : '';
}

function resetCreateAiTestState() {
  if (!createAiTestResult) return;
  createAiTestResult.textContent = t('notTested');
  createAiTestResult.removeAttribute('title');
  createAiTestResult.classList.remove('is-testing', 'is-success', 'is-error');
  syncConfirmCreateButtonState();
}

function compactCreateAiTestMessage(message, fallbackKey = 'testFailed') {
  const text = String(message || '').trim();
  if (!text) return t(fallbackKey);
  if (text === t('completeAiApiFields') || text === t('notTested') || text === t('testPassed')) return text;
  if (/timeout|超时/i.test(text)) return 'API 测试超时';
  if (/token.*limit|Token消耗上限|消耗上限/i.test(text)) return apiTestTokenLimitMessage;
  return t(fallbackKey);
}

function setCreateAiTestResultState(state, message = '', title = '') {
  if (!createAiTestResult) return;
  createAiTestResult.textContent = message;
  const detail = String(title || '').trim();
  if (detail && detail !== message) createAiTestResult.title = detail;
  else createAiTestResult.removeAttribute('title');
  createAiTestResult.classList.toggle('is-testing', state === 'testing');
  createAiTestResult.classList.toggle('is-success', state === 'success');
  createAiTestResult.classList.toggle('is-error', state === 'error');
  syncConfirmCreateButtonState();
}

function setCreateAiTestingState() {
  if (!createAiTestResult) return;
  createAiTestResult.innerHTML = `${t('testing')}<span class="api-model-state-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span>`;
  createAiTestResult.removeAttribute('title');
  createAiTestResult.classList.remove('is-success', 'is-error');
  createAiTestResult.classList.add('is-testing');
  syncConfirmCreateButtonState();
}

function setApiInputsEnabled(enabled) {
  [apiUrlInput, apiKeyInput, apiModelInput].forEach((input) => {
    if (input instanceof HTMLInputElement) input.disabled = !enabled;
  });
  syncApiHiddenInputs();
}

function formatRunningDateTime(date) {
  const pad = (value) => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

function parseRunningProgressMeta(label) {
  const text = String(label || '');
  const countMatch = text.match(/\((\d+)\s*\/\s*(\d+)\)/);
  const urlMatch = text.match(/https?:\/\/[^\s)）]+/i);
  return {
    done: countMatch ? Number.parseInt(countMatch[1], 10) : null,
    total: countMatch ? Number.parseInt(countMatch[2], 10) : null,
    url: urlMatch ? urlMatch[0] : '',
  };
}

function runningStepIndexFromProgress(percent, label, stage = '') {
  const normalizedStage = String(stage || '').trim();
  if (['finalize_output', 'export_prebuild', 'capability_refresh', 'done'].includes(normalizedStage)) return 3;
  if (['survey_filter', 'ai_dedupe', 'translation'].includes(normalizedStage)) return 2;
  if (['crawl_site', 'promo_search'].includes(normalizedStage)) return 1;
  if (['queued', 'setup'].includes(normalizedStage)) return 0;
  const text = String(label || '').toLowerCase();
  const meta = parseRunningProgressMeta(label);
  if (/(保存|整理|输出|预生成|资讯表|新闻总结|简报|excel|xlsx|summary|briefing|全部完成|任务完成|finish|finished|done)/i.test(text)) return 3;
  if (/(去重|过滤|筛选|分析|dedupe|filter|survey)/i.test(text)) return 2;
  if (/(抓取新闻|新闻内容|正文|标题|摘要|article|content|fetch|crawler|completed\s+\d+)/i.test(text)) return 1;
  if (Number.isFinite(meta.done) && meta.done > 0) return 1;
  if (/(发现|新闻源|网站|source|site|start|启动)/i.test(text)) return 0;
  const normalizedPercent = Math.max(0, Math.min(100, Number(percent) || 0));
  if (normalizedPercent >= 88) return 3;
  if (normalizedPercent >= 62) return 2;
  if (normalizedPercent >= 12) return 1;
  return 0;
}

// True when the open task failed after its crawl finished (only the Excel / Word step failed).
let runningFailureCrawlDone = false;

function renderRunningFailure(payload = {}) {
  const box = document.getElementById('running-failure');
  if (!(box instanceof HTMLElement)) return;
  const failed = payload?.status === 'failed';
  box.hidden = !failed;
  runningFailureCrawlDone = failed && Boolean(payload?.can_rebuild_exports);
  if (!failed) return;
  const reason = String(payload?.failure_reason || '').trim();
  setText(document.getElementById('running-failure-reason'), reason || t('failureReasonUnknown'));
  const note = document.getElementById('running-failure-rebuild-note');
  const rebuildButton = document.getElementById('running-rebuild-exports');
  if (note) note.hidden = !runningFailureCrawlDone;
  if (rebuildButton) rebuildButton.hidden = !runningFailureCrawlDone;
}

function updateRunningSteps(percent, status, label, stage = '') {
  const stepOrder = ['discover', 'fetch', 'filter', 'save'];
  const normalizedPercent = Math.max(0, Math.min(100, Number(percent) || 0));
  const isComplete = status === 'completed' && normalizedPercent >= 100;
  const isFailed = status === 'failed';
  const isStopped = status === 'cancelled';
  const detectedIndex = isComplete || (isFailed && runningFailureCrawlDone)
    ? stepOrder.length - 1
    : runningStepIndexFromProgress(normalizedPercent, label, stage);
  runningStepMaxIndex = Math.max(runningStepMaxIndex || 0, detectedIndex);
  const activeIndex = isComplete ? stepOrder.length - 1 : runningStepMaxIndex;
  const stateMarkup = {
    waiting: `${t('waiting')} <span class="running-progress-mark" aria-hidden="true"></span>`,
    // A failed task's current step stopped there; it is not still running.
    active: isStopped ? t('stopped') : (isFailed
      ? `${t('failed')} <span class="running-progress-failed" aria-hidden="true">!</span>`
      : `${t('inProgress')} <span class="running-progress-spinner" aria-hidden="true"></span>`),
    done: `${t('completed')} <span class="running-progress-check" aria-hidden="true">✓</span>`,
  };
  runningStepItems.forEach((item) => {
    const stepIndex = stepOrder.indexOf(item.dataset.runningStep || '');
    const state = item.querySelector('.running-progress-state');
    const isDone = isComplete || stepIndex < activeIndex;
    const isActive = !isComplete && stepIndex === activeIndex;
    const wasDone = item.classList.contains('is-done');
    item.classList.toggle('is-active', isActive);
    item.classList.toggle('is-done', isDone);
    item.classList.toggle('is-failed', isActive && isFailed);
    if (isDone && !wasDone) {
      item.classList.remove('just-completed');
      window.requestAnimationFrame(() => {
        item.classList.add('just-completed');
        window.setTimeout(() => item.classList.remove('just-completed'), 520);
      });
    }
    if (state) {
      state.classList.toggle('active', isActive);
      state.classList.toggle('done', isDone);
      if (isDone) {
        state.innerHTML = stateMarkup.done;
      } else if (isActive) {
        state.innerHTML = stateMarkup.active;
      } else {
        state.innerHTML = stateMarkup.waiting;
      }
    }
  });
}

function setRunningStartTime(value) {
  if (!runningStartTimeNode) return;
  if (value) {
    delete runningStartTimeNode.dataset.i18n;
    setText(runningStartTimeNode, value);
  } else {
    runningStartTimeNode.dataset.i18n = 'waitingStart';
    setText(runningStartTimeNode, t('waitingStart'));
  }
}

const RUNNING_VIEW_TEXT = {
  running: { title: 'taskRunningTitle', tip: 'runningTipText' },
  completed: { title: 'taskCompletedTitle', headline: 'crawlTaskCompleted' },
  missing: { title: 'taskCompletedTitle', tip: 'taskFilesMissingTip', headline: 'taskFilesMissingHeadline' },
  failed: { title: 'taskFailedTitle', tip: 'taskFailedTip', headline: 'taskFailedHeadline' },
  cancelled: { title: 'taskStopped', tip: 'taskStoppedDetail', headline: 'taskStopped' },
};
let runningViewState = 'running';

function setRunningCompletionState(state) {
  const nextState = state === true ? 'completed' : (RUNNING_VIEW_TEXT[state] ? state : 'running');
  runningViewState = nextState;
  if (runningSection) {
    runningSection.classList.toggle('is-complete', nextState !== 'running');
    runningSection.classList.toggle('is-failed', nextState === 'failed');
  }
  const text = RUNNING_VIEW_TEXT[nextState];
  const guidance = document.querySelector('[data-running-guidance]');
  if (guidance) guidance.hidden = !text.tip;
  [['running-page-title', text.title], ['running-page-tip', text.tip]].forEach(([id, key]) => {
    const node = document.getElementById(id);
    if (!node) return;
    if (key) node.dataset.i18n = key;
    else delete node.dataset.i18n;
    node.textContent = key ? t(key) : '';
  });
  if (!runningTitleNode) return;
  if (text.headline) {
    runningTitleNode.textContent = t(text.headline);
  } else {
    runningTitleNode.innerHTML = `${t('runningStartingTitle')}<span class="running-title-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span>`;
  }
}

function initializeRunningStatus() {
  const now = new Date();
  const startText = formatRunningDateTime(now);
  setRunningCompletionState(false);
  runningStartedAtMs = now.getTime();
  runningServerRemaining = 0;
  setText(runningTaskIdNode, t('estimating'));
  if (runningTaskIdNode?.parentElement) runningTaskIdNode.parentElement.hidden = false;
  setRunningStartTime(startText);
  runningDisplayedPercent = 0;
  runningStepMaxIndex = 0;
  if (runningProgressFill) runningProgressFill.style.width = '0%';
  setText(runningProgressPercent, '0.00%');
  setText(runningStatusText, t('submittingCrawlTask'));
  const submittedModel = apiModelInput instanceof HTMLInputElement ? apiModelInput.value : '';
  updateRunningAiSummary({
    elapsed_seconds: 0,
    token_usage: {},
    ai_model: submittedModel,
    ai_model_label: submittedModel ? taskModelDisplayName(submittedModel) : '',
  });
  updateRunningSteps(0, 'running', t('submittingCrawlTask'), 'setup');
  syncRunningDownloadButtons();
}

function updateRunningEstimatedTime(percent, status) {
  if (!runningTaskIdNode) return;
  delete runningTaskIdNode.dataset.i18n;
  // 2026-12-16 第三轮：任务结束（完成、失败、停止）后整行「预计 …」收起，不再挂着「预计 00:00」
  const etaLine = runningTaskIdNode.parentElement;
  const finished = status === 'completed' || status === 'failed' || status === 'cancelled';
  if (etaLine instanceof HTMLElement) etaLine.hidden = finished;
  if (status === 'completed') {
    setText(runningTaskIdNode, '');
    return;
  }
  if (status === 'failed' || status === 'cancelled') {
    setText(runningTaskIdNode, t('stopped'));
    return;
  }
  if (runningServerRemaining > 0) {
    setText(runningTaskIdNode, t('timeRemaining', { time: formatSeconds(runningServerRemaining) }));
    return;
  }
  const safePercent = Math.max(0, Math.min(99.5, Number(percent) || 0));
  if (!runningStartedAtMs || safePercent <= 0) {
    setText(runningTaskIdNode, t('estimating'));
    return;
  }
  const elapsedSeconds = Math.max(1, Math.round((Date.now() - runningStartedAtMs) / 1000));
  const estimatedTotalSeconds = Math.max(elapsedSeconds, Math.round(elapsedSeconds / (safePercent / 100)));
  const remainingSeconds = Math.max(0, estimatedTotalSeconds - elapsedSeconds);
  setText(runningTaskIdNode, t('timeRemaining', { time: formatSeconds(remainingSeconds) }));
}

function formatRunningTokenCount(value) {
  const count = Math.max(0, Number.parseInt(value || '0', 10) || 0);
  return count.toLocaleString('en-US');
}

function formatRunningTokenTotalText(totalTokens) {
  return i18nState.language === 'en-US'
    ? `${formatRunningTokenCount(totalTokens)} Tokens`
    : `${formatRunningTokenCount(totalTokens)} Token`;
}

function parseTokenNumberText(value) {
  return Number.parseInt(String(value || '').replace(/[^\d]/g, ''), 10) || 0;
}

function systemTokenProviderColor(provider) {
  const normalized = String(provider || '').trim().toLowerCase();
  if (normalized === 'azure' || normalized === 'chatgpt') return '#4fd1a5';
  if (normalized === 'deepseek') return '#8b6cf6';
  return '#3b9cff';
}

function formatSystemTokenDashboardCount(value) {
  const count = Math.max(0, Number.parseInt(value || '0', 10) || 0);
  if (count >= 1000000000) {
    return `${(count / 1000000000).toFixed(2).replace(/\.?0+$/, '')}B`;
  }
  if (count >= 1000000) {
    return `${(count / 1000000).toFixed(2).replace(/\.?0+$/, '')}M`;
  }
  return formatRunningTokenCount(count);
}

function renderSystemDonut(donut, legend, totalNode, entries) {
  const total = entries.reduce((sum, item) => sum + item.value, 0);
  if (totalNode) totalNode.textContent = formatSystemTokenDashboardCount(total);
  if (donut instanceof HTMLElement) {
    let cursor = 0;
    const segments = entries.map((item) => {
      const start = cursor;
      const end = cursor + (total > 0 ? (item.value / total) * 360 : 0);
      cursor = end;
      return `${item.color || systemTokenProviderColor(item.provider)} ${start.toFixed(2)}deg ${end.toFixed(2)}deg`;
    });
    donut.style.background = total > 0
      ? `conic-gradient(${segments.join(',')})`
      : 'conic-gradient(#eef2f7 0deg 360deg)';
  }
  if (legend instanceof HTMLElement) {
    if (legend.matches('[data-system-country-legend]')) {
      legend.innerHTML = entries.map((item) => {
        return `<div class="system-token-legend-row"><span class="system-token-legend-dot" style="background:${item.color || systemTokenProviderColor(item.provider)}"></span><span class="system-token-legend-name">${escapeHtml(item.label)}</span></div>`;
      }).join('');
      return;
    }
    legend.innerHTML = entries.map((item) => {
      const percent = total > 0 ? (item.value / total) * 100 : 0;
      const unitGap = item.unit && i18nState.language === 'en-US' ? ' ' : '';
      const valueLabel = item.unit ? `${formatRunningTokenCount(item.value)}${unitGap}${item.unit}` : `${percent.toFixed(1).replace(/\\.0$/, '')}%`;
      return `<div class="system-token-legend-row"><span class="system-token-legend-dot" style="background:${item.color || systemTokenProviderColor(item.provider)}"></span><span class="system-token-legend-name">${escapeHtml(item.label)}</span><span class="system-token-legend-value">${valueLabel}</span></div>`;
    }).join('');
  }
}

function systemAccountTokenRows() {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  try {
    const payload = JSON.parse(String(dashboard?.dataset.systemDashboardUserRows || '[]'));
    if (Array.isArray(payload)) {
      return payload.map((item) => ({
        rank: Number.parseInt(String(item?.rank || '0'), 10) || 0,
        username: String(item?.username || '').trim(),
        email: String(item?.email || item?.username || '').trim(),
        department: displayDepartmentLabel(item?.department),
        total: Number.parseInt(String(item?.total ?? item?.total_tokens ?? '0'), 10) || 0,
        today: Number.parseInt(String(item?.today || '0'), 10) || 0,
        completedTaskCount: Number.parseInt(String(item?.completedTaskCount ?? item?.completed_tasks ?? '0'), 10) || 0,
        medianSeconds: Number.parseInt(String(item?.medianSeconds ?? item?.median_duration_seconds ?? '0'), 10) || 0,
      })).filter((item) => item.username);
    }
  } catch (_) {}
  const domRows = Array.from(document.querySelectorAll('[data-system-user-row]')).map((row) => {
    if (!(row instanceof HTMLElement)) return null;
    const detailRow = row.nextElementSibling;
    const email = String(row.querySelector('[data-system-email-cell]')?.textContent || '').trim();
    const username = String(row.dataset.systemUsername || '').trim();
    const department = String(row.querySelector('[data-system-department-cell]')?.textContent || '').trim() || t('unassignedDepartment');
    const completedTaskCount = Number.parseInt(String(row.dataset.systemCompletedTaskCount || '0'), 10) || 0;
    const medianSeconds = Number.parseInt(String(row.dataset.systemCompletedTaskMedianSeconds || '0'), 10) || 0;
    let total = 0;
    let today = 0;
    if (detailRow instanceof HTMLElement) {
      detailRow.querySelectorAll('[data-system-token-daily-usage-cell]').forEach((cell) => {
        if (cell instanceof HTMLElement) today += Number.parseInt(String(cell.dataset.systemTokenDailyUsage || '0'), 10) || 0;
      });
      detailRow.querySelectorAll('.system-api-dropdown-row').forEach((detail) => {
        const totalMeta = Array.from(detail.querySelectorAll('.system-api-token-meta')).find((node) => (
          node instanceof HTMLElement
          && !node.matches('[data-system-token-daily-usage-cell]')
          && !node.matches('[data-system-token-limit-cell]')
        ));
        total += parseTokenNumberText(totalMeta ? totalMeta.textContent : '');
      });
    }
    return { username, email: email && email !== '-' ? email : username, department: displayDepartmentLabel(department), total, today, completedTaskCount, medianSeconds };
  }).filter(Boolean);
  if (domRows.length) return domRows;
  try {
    const payload = JSON.parse(String(dashboard?.dataset.systemDashboardUserRows || '[]'));
    if (!Array.isArray(payload)) return [];
    return payload.map((item) => ({
      username: String(item?.username || '').trim(),
      email: String(item?.email || item?.username || '').trim(),
      department: displayDepartmentLabel(item?.department),
      total: Number.parseInt(String(item?.total || '0'), 10) || 0,
      today: Number.parseInt(String(item?.today || '0'), 10) || 0,
      completedTaskCount: Number.parseInt(String(item?.completedTaskCount || '0'), 10) || 0,
      medianSeconds: Number.parseInt(String(item?.medianSeconds || '0'), 10) || 0,
      rank: Number.parseInt(String(item?.rank || '0'), 10) || 0,
    })).filter((item) => item.username);
  } catch (_) {
    return [];
  }
}

function displayDepartmentLabel(value) {
  const normalized = String(value || '').trim();
  if (!normalized || normalized === '-' || normalized === '__unassigned__' || normalized === '未分配部门') return t('unassignedDepartment');
  return normalized;
}

function parseSystemDepartmentCallCounts(rawValue) {
  try {
    const payload = JSON.parse(String(rawValue || '{}'));
    if (!payload || typeof payload !== 'object') return {};
    return Object.fromEntries(Object.entries(payload).map(([key, value]) => [
      String(key || '__unassigned__').trim() || '__unassigned__',
      Number.parseInt(String(value || '0'), 10) || 0,
    ]));
  } catch (_) {
    return {};
  }
}

function parseSystemDepartmentUserCounts(rawValue) {
  return parseSystemDepartmentCallCounts(rawValue);
}
function parseSystemDepartmentCompletedTaskCounts(rawValue) {
  return parseSystemDepartmentCallCounts(rawValue);
}

function parseSystemUserCallCounts(rawValue) {
  try {
    const payload = JSON.parse(String(rawValue || '{}'));
    if (!payload || typeof payload !== 'object') return {};
    return Object.fromEntries(Object.entries(payload).map(([key, value]) => [
      String(key || '').trim().toLowerCase(),
      Number.parseInt(String(value || '0'), 10) || 0,
    ]));
  } catch (_) {
    return {};
  }
}

function formatMedianProcessingDuration(secondsValue) {
  const totalSeconds = Math.max(0, Number.parseInt(String(secondsValue || '0'), 10) || 0);
  if (!totalSeconds) return i18nState.language === 'en-US' ? '0m 0s' : '0分0秒';
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (i18nState.language === 'en-US') {
    if (hours > 0) return `${hours}h ${minutes}m ${seconds}s`;
    return `${minutes}m ${seconds}s`;
  }
  if (hours > 0) return `${hours}小时${minutes}分${seconds}秒`;
  return `${minutes}分${seconds}秒`;
}

// 2026-12-16 第三轮：「平均项目耗时」的「分」「秒」和旁边几张卡的「个用户」「Tokens」一样小一号；文字内容不变（10分55秒）
function setDurationStatMarkup(node, text) {
  if (!(node instanceof HTMLElement)) return;
  const value = String(text ?? '');
  const parts = value.split(/(\d+(?:\.\d+)?)/).filter(Boolean);
  if (!parts.some((part) => /^\d/.test(part))) {
    node.textContent = value;
    return;
  }
  node.innerHTML = parts.map((part) => (/^\d/.test(part)
    ? escapeHtml(part)
    : `<span class="system-token-stat-unit">${escapeHtml(part)}</span>`)).join('');
}

function refreshAverageDurationLanguage(root = document) {
  const scope = root && typeof root.querySelectorAll === 'function' ? root : document;
  scope.querySelectorAll('[data-system-token-stat="averageDuration"]').forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    const seconds = Number.parseInt(String(node.dataset.averageDurationSeconds || '0'), 10) || 0;
    setDurationStatMarkup(node, formatMedianProcessingDuration(seconds));
  });
}

function formatTopUserMedianProcessingDuration(secondsValue) {
  const totalSeconds = Math.max(0, Number.parseInt(String(secondsValue || '0'), 10) || 0);
  if (!totalSeconds) return '-';
  return formatMedianProcessingDuration(totalSeconds);
}

function renderSystemTrendChart(chart, values, options = {}) {
  if (!(chart instanceof SVGElement)) return;
  if (chart.dataset.systemTrendChart === 'recent' && options && Array.isArray(options.projectValues)) {
    renderSystemUsageTrendChart(chart, options.projectValues, options.activeUserValues || values, options);
    return;
  }
  if (chart.dataset.systemTrendChart === 'token') {
    renderSystemTokenAreaTrendChart(chart, values);
    return;
  }
  const grid = chart.querySelector('[data-system-trend-grid]');
  const axis = chart.querySelector('[data-system-trend-axis]');
  const area = chart.querySelector('[data-system-trend-area]');
  const line = chart.querySelector('[data-system-trend-token-line]');
  const projectLine = chart.querySelector('[data-system-trend-project-line]');
  const dots = chart.querySelector('[data-system-trend-dots]');
  const width = 520, height = 150, left = 28, right = 12, top = 12, bottom = 24;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const maxValue = Math.max(1, ...values);
  const point = (value, index) => {
    const x = left + (chartWidth * index / Math.max(values.length - 1, 1));
    const y = top + chartHeight - (chartHeight * value / maxValue);
    return [x, y];
  };
  const points = values.map(point);
  const path = points.map(([x, y], index) => `${index ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
  const areaPath = `${path} L${(left + chartWidth).toFixed(1)} ${(top + chartHeight).toFixed(1)} L${left} ${(top + chartHeight).toFixed(1)} Z`;
  if (grid) grid.innerHTML = [0, .25, .5, .75, 1].map((ratio) => `<line x1="${left}" x2="${left + chartWidth}" y1="${top + chartHeight * ratio}" y2="${top + chartHeight * ratio}"></line>`).join('');
  if (axis) axis.innerHTML = values.map((_, index) => {
    if (index % 2 && index !== values.length - 1) return '';
    const [x] = point(0, index);
    return `<text class="system-token-trend-axis" x="${x}" y="${height - 6}" text-anchor="middle">${String(index + 1).padStart(2, '0')}</text>`;
  }).join('');
  if (area) {
    area.setAttribute('d', areaPath);
    area.setAttribute('fill', chart.dataset.systemTrendChart === 'token' ? 'url(#systemTokenTrendSlate)' : 'url(#systemTokenTrendGold)');
  }
  if (line) line.setAttribute('d', path);
  if (dots) dots.innerHTML = points.map(([x, y]) => `<circle class="system-token-trend-dot" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3"></circle>`).join('');
  if (projectLine instanceof SVGPathElement) {
    const projectValues = values.map((value, index) => Math.max(1, Math.round((value / Math.max(maxValue, 1)) * 8 + (index % 3))));
    const projectMax = Math.max(1, ...projectValues);
    const projectPath = projectValues.map((value, index) => {
      const x = left + (chartWidth * index / Math.max(projectValues.length - 1, 1));
      const y = top + chartHeight - (chartHeight * value / projectMax);
      return `${index ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join(' ');
    projectLine.setAttribute('d', projectPath);
  }
}

function formatSystemAxisToken(value) {
  const count = Math.max(0, Number(value) || 0);
  if (count >= 1000000) return `${(count / 1000000).toFixed(count >= 10000000 ? 0 : 1).replace(/\.0$/, '')}M`;
  if (count >= 1000) return `${(count / 1000).toFixed(count >= 10000 ? 0 : 1).replace(/\.0$/, '')}K`;
  return String(Math.round(count));
}

// 2026-12-16 第三轮：纵轴用整齐的刻度（0 / 1M / 2M / 3M），不再是把最大值四等分出来的 650K、1.3M、1.9M（实为 1.95M）。
// 步长取 1、2、5 × 10ⁿ，分 3–5 格，选能装下最大值的最小顶值
function niceAxisScale(maxValue, options = {}) {
  const minTop = Number(options.minTop) || 1;
  const integer = Boolean(options.integer);
  const target = Math.max(minTop, Number(maxValue) || 0);
  const exponent = Math.floor(Math.log10(target / 5));
  let best = null;
  for (let power = exponent - 1; power <= exponent + 2; power += 1) {
    [1, 2, 5].forEach((factor) => {
      const step = factor * Math.pow(10, power);
      if (integer && step < 1) return;
      const intervals = Math.ceil(target / step - 1e-9);
      if (intervals < 3 || intervals > 5) return;
      const top = intervals * step;
      if (!best || top < best.top - 1e-9 || (Math.abs(top - best.top) < 1e-9 && intervals > best.intervals)) {
        best = { top, step, intervals };
      }
    });
  }
  if (!best) best = { top: target, step: target / 4, intervals: 4 };
  best.ratios = Array.from({ length: best.intervals + 1 }, (_, index) => index / best.intervals);
  return best;
}

function smoothPathFromPoints(points) {
  if (!points.length) return '';
  if (points.length === 1) return `M${points[0][0].toFixed(1)} ${points[0][1].toFixed(1)}`;
  let path = `M${points[0][0].toFixed(1)} ${points[0][1].toFixed(1)}`;
  for (let index = 0; index < points.length - 1; index += 1) {
    const [x0, y0] = points[index];
    const [x1, y1] = points[index + 1];
    const cp1x = x0 + (x1 - x0) / 2;
    const cp2x = x0 + (x1 - x0) / 2;
    path += ` C${cp1x.toFixed(1)} ${y0.toFixed(1)}, ${cp2x.toFixed(1)} ${y1.toFixed(1)}, ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  return path;
}

function renderSystemTokenAreaTrendChart(chart, values, options = {}) {
  const grid = chart.querySelector('[data-system-trend-grid]');
  const axis = chart.querySelector('[data-system-trend-axis]');
  const yAxis = chart.querySelector('[data-system-token-y-axis]');
  const area = chart.querySelector('[data-system-trend-area]');
  const line = chart.querySelector('[data-system-trend-token-line]');
  const dots = chart.querySelector('[data-system-trend-dots]');
  const hover = chart.querySelector('[data-system-token-hover]');
  const tooltip = chart.closest('.system-token-chart-card')?.querySelector('[data-system-token-tooltip]');
  const labels = Array.isArray(options.labels) && options.labels.length === values.length
    ? options.labels
    : systemLast14DateLabels();
  const width = 520, height = 240, left = 42, right = 12, top = 10, bottom = 32;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const maxValue = Math.max(1, ...values);
  const tokenScale = niceAxisScale(maxValue, { minTop: 1000 });
  const niceMax = tokenScale.top;
  const xFor = (index) => left + (chartWidth * index / Math.max(values.length - 1, 1));
  const yFor = (value) => top + chartHeight - (chartHeight * value / niceMax);
  const points = values.map((value, index) => [xFor(index), yFor(value)]);
  const linePath = smoothPathFromPoints(points);
  const areaPath = `${linePath} L${xFor(points.length - 1).toFixed(1)} ${(top + chartHeight).toFixed(1)} L${left} ${(top + chartHeight).toFixed(1)} Z`;
  const yTicks = tokenScale.ratios;
  if (grid) grid.innerHTML = yTicks.map((ratio) => `<line x1="${left}" x2="${left + chartWidth}" y1="${top + chartHeight * ratio}" y2="${top + chartHeight * ratio}"></line>`).join('');
  if (yAxis) yAxis.innerHTML = yTicks.map((ratio) => {
    const value = Math.round(niceMax * (1 - ratio));
    return `<text class="system-token-trend-axis" x="${left - 10}" y="${top + chartHeight * ratio + 3}" text-anchor="end">${formatSystemAxisToken(value)}</text>`;
  }).join('');
  if (axis) axis.innerHTML = labels.map((label, index) => {
    const step = Math.max(1, Math.ceil(labels.length / 8));
    if (index !== 0 && index !== labels.length - 1 && index % step) return '';
    if (index === labels.length - 2) return '';
    return `<text class="system-token-trend-axis" x="${xFor(index).toFixed(1)}" y="${height - 7}" text-anchor="middle">${label}</text>`;
  }).join('');
  if (area) {
    area.setAttribute('d', areaPath);
    area.setAttribute('fill', 'url(#systemTokenTrendSlate)');
  }
  if (line) line.setAttribute('d', linePath);
  if (dots) dots.innerHTML = '';
  if (hover) {
    const bandWidth = chartWidth / Math.max(values.length - 1, 1);
    hover.innerHTML = labels.map((label, index) => `<rect class="system-token-trend-hover-zone" x="${(xFor(index) - bandWidth / 2).toFixed(1)}" y="${top}" width="${bandWidth.toFixed(1)}" height="${chartHeight}" data-token-index="${index}"></rect>`).join('');
    hover.querySelectorAll('[data-token-index]').forEach((zone) => {
      zone.addEventListener('mouseenter', () => {
        const index = Number.parseInt(zone.getAttribute('data-token-index') || '0', 10) || 0;
        const x = xFor(index);
        const y = yFor(values[index] || 0);
        if (dots) dots.innerHTML = `<circle class="system-token-trend-dot is-hover-token" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.2"></circle>`;
        if (tooltip instanceof HTMLElement) {
          tooltip.innerHTML = `<strong>${labels[index]}</strong><div>${t('tokenConsumption')}：${formatRunningTokenCount(values[index] || 0)} Tokens</div>`;
          tooltip.hidden = false;
          const tooltipWidth = tooltip.offsetWidth || 160;
          const tooltipHeight = tooltip.offsetHeight || 56;
          let leftPos = x + 12;
          let topPos = y - tooltipHeight - 10;
          if (leftPos + tooltipWidth > width - 8) leftPos = x - tooltipWidth - 12;
          if (topPos < 8) topPos = y + 12;
          tooltip.style.left = `${Math.max(8, Math.min(width - tooltipWidth - 8, leftPos))}px`;
          tooltip.style.top = `${Math.max(8, Math.min(height - tooltipHeight - 8, topPos))}px`;
        }
      });
      zone.addEventListener('mouseleave', () => {
        if (dots) dots.innerHTML = '';
        if (tooltip instanceof HTMLElement) tooltip.hidden = true;
      });
    });
  }
}

function systemLast14DateLabels() {
  const labels = [];
  const now = new Date();
  for (let index = 13; index >= 0; index -= 1) {
    const date = new Date(now);
    date.setDate(now.getDate() - index);
    labels.push(`${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`);
  }
  return labels;
}

function renderSystemUsageTrendChart(chart, completedTaskValues, activeUserValues, options = {}) {
  if (!(chart instanceof SVGElement)) return;
  const completedSeries = Array.isArray(completedTaskValues) ? completedTaskValues : [];
  const activeSeries = Array.isArray(activeUserValues) ? activeUserValues : [];
  const grid = chart.querySelector('[data-system-trend-grid]');
  const axis = chart.querySelector('[data-system-trend-axis]');
  const leftAxis = chart.querySelector('[data-system-trend-y-left]');
  const rightAxis = chart.querySelector('[data-system-trend-y-right]');
  const tokenArea = chart.querySelector('[data-system-trend-area]');
  const projectArea = chart.querySelector('[data-system-trend-project-area]');
  const tokenLine = chart.querySelector('[data-system-trend-token-line]');
  const projectLine = chart.querySelector('[data-system-trend-project-line]');
  const activeUserLine = chart.querySelector('[data-system-trend-active-user-line]');
  const dots = chart.querySelector('[data-system-trend-dots]');
  const hover = chart.querySelector('[data-system-trend-hover]');
  const tooltip = chart.closest('.system-token-chart-card')?.querySelector('[data-system-trend-tooltip]');
  const pointCount = Math.max(completedSeries.length, activeSeries.length, 1);
  const taskValues = Array.from({ length: pointCount }, (_, index) => Number.parseInt(String(completedSeries[index] || '0'), 10) || 0);
  const userValues = Array.from({ length: pointCount }, (_, index) => Number.parseInt(String(activeSeries[index] || '0'), 10) || 0);
  // 2026-12-15：画出来之前卡片显示「加载中」（theme.css），这段时间全是 0 时写「暂无数据」，不再留一块空白
  const trendCard = chart.closest('.system-token-chart-card');
  if (trendCard instanceof HTMLElement) {
    const hasTrendData = taskValues.some((value) => value > 0) || userValues.some((value) => value > 0);
    let emptyNote = trendCard.querySelector('[data-system-trend-empty]');
    if (!hasTrendData && !emptyNote) {
      emptyNote = document.createElement('div');
      emptyNote.className = 'system-trend-empty';
      emptyNote.setAttribute('data-system-trend-empty', '');
      emptyNote.dataset.i18n = 'noData';
      trendCard.appendChild(emptyNote);
    }
    if (emptyNote) {
      emptyNote.textContent = t('noData');
      emptyNote.hidden = hasTrendData;
    }
    trendCard.classList.toggle('is-trend-empty', !hasTrendData);
    trendCard.classList.add('is-trend-ready');
  }
  const labels = Array.isArray(options.labels) && options.labels.length === pointCount
    ? options.labels
    : systemLast14DateLabels();
  const width = 520, height = 240, left = 38, right = 44, top = 10, bottom = 32;
  const chartWidth = width - left - right;
  const chartHeight = height - top - bottom;
  const sharedMax = Math.max(1, ...taskValues, ...userValues);
  // 和 Token 图一样用整齐刻度；原来最大值是 6 时刻度画在 1.5、4.5，却标成 2、5
  const projectScale = niceAxisScale(sharedMax, { minTop: 4, integer: true });
  const niceProjectMax = projectScale.top;
  const xFor = (index) => left + (chartWidth * index / Math.max(pointCount - 1, 1));
  const yProject = (value) => top + chartHeight - (chartHeight * value / niceProjectMax);
  const projectPoints = taskValues.map((value, index) => [xFor(index), yProject(value)]);
  const activeUserPoints = userValues.map((value, index) => [xFor(index), yProject(value)]);
  const pathFrom = (points) => points.map(([x, y], index) => `${index ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
  const areaFrom = (points) => `${pathFrom(points)} L${xFor(points.length - 1).toFixed(1)} ${(top + chartHeight).toFixed(1)} L${left} ${(top + chartHeight).toFixed(1)} Z`;
  const yTicks = projectScale.ratios;
  if (grid) grid.innerHTML = yTicks.map((ratio) => `<line x1="${left}" x2="${left + chartWidth}" y1="${top + chartHeight * ratio}" y2="${top + chartHeight * ratio}"></line>`).join('');
  if (leftAxis) leftAxis.innerHTML = yTicks.map((ratio) => {
    const value = Math.round(niceProjectMax * (1 - ratio));
    return `<text class="system-token-trend-axis" x="${left - 10}" y="${top + chartHeight * ratio + 3}" text-anchor="end">${value}</text>`;
  }).join('');
  if (rightAxis) rightAxis.innerHTML = '';
  if (axis) axis.innerHTML = labels.map((label, index) => {
    const step = Math.max(1, Math.ceil(labels.length / 8));
    if (index !== 0 && index !== labels.length - 1 && index % step) return '';
    if (index === labels.length - 2) return '';
    return `<text class="system-token-trend-axis" x="${xFor(index).toFixed(1)}" y="${height - 7}" text-anchor="middle">${label}</text>`;
  }).join('');
  if (tokenArea) {
    tokenArea.setAttribute('d', '');
    tokenArea.setAttribute('hidden', '');
  }
  if (projectArea) projectArea.setAttribute('d', areaFrom(projectPoints));
  if (tokenLine) {
    tokenLine.setAttribute('d', '');
    tokenLine.setAttribute('hidden', '');
  }
  if (projectLine) projectLine.setAttribute('d', pathFrom(projectPoints));
  if (activeUserLine) activeUserLine.setAttribute('d', pathFrom(activeUserPoints));
  if (dots) {
    dots.innerHTML = [
      ...activeUserPoints.map(([x, y], index) => `<circle class="system-token-trend-dot is-active-user" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.7" data-trend-active-index="${index}"></circle>`),
      ...projectPoints.map(([x, y], index) => `<circle class="system-token-trend-dot is-project" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.7" data-trend-index="${index}"></circle>`),
    ].join('');
  }
  if (hover) {
    const bandWidth = chartWidth / Math.max(pointCount - 1, 1);
    hover.innerHTML = labels.map((label, index) => `<rect class="system-token-trend-hover-zone" x="${(xFor(index) - bandWidth / 2).toFixed(1)}" y="${top}" width="${bandWidth.toFixed(1)}" height="${chartHeight}" data-trend-index="${index}"></rect>`).join('');
    hover.querySelectorAll('[data-trend-index]').forEach((zone) => {
      zone.addEventListener('mouseenter', () => {
        if (!(tooltip instanceof HTMLElement)) return;
        const index = Number.parseInt(zone.getAttribute('data-trend-index') || '0', 10) || 0;
        tooltip.innerHTML = `<strong>${labels[index]}</strong><div>${t('taskCountUnit')}：${formatRunningTokenCount(taskValues[index] || 0)}</div><div>${t('activeUserCountUnit')}：${formatRunningTokenCount(userValues[index] || 0)}</div>`;
        tooltip.hidden = false;
        const pointX = xFor(index);
        const pointY = yProject(taskValues[index] || 0);
        const tooltipWidth = tooltip.offsetWidth || 170;
        const tooltipHeight = tooltip.offsetHeight || 70;
        let leftPos = pointX + 12;
        let topPos = pointY - tooltipHeight - 10;
        if (leftPos + tooltipWidth > width - 10) leftPos = pointX - tooltipWidth - 12;
        if (topPos < 8) topPos = pointY + 12;
        tooltip.style.left = `${Math.max(8, Math.min(width - tooltipWidth - 8, leftPos))}px`;
        tooltip.style.top = `${Math.max(8, Math.min(height - tooltipHeight - 8, topPos))}px`;
      });
      zone.addEventListener('mouseleave', () => {
        if (tooltip instanceof HTMLElement) tooltip.hidden = true;
      });
    });
  }
}

function selectedSystemTrendDays() {
  const select = document.querySelector('[data-system-date-range-select]');
  if (!(select instanceof HTMLSelectElement)) return 30;
  const value = String(select.value || '').trim();
  if (value === 'custom') return Number.parseInt(String(select.dataset.previousDays || '30'), 10) || 30;
  const days = Number.parseInt(value, 10);
  if (Number.isFinite(days) && days > 0) {
    select.dataset.previousDays = String(days);
    return days;
  }
  return 30;
}

function systemCustomTrendDates() {
  const startInput = document.querySelector('[data-system-date-start]');
  const endInput = document.querySelector('[data-system-date-end]');
  const startDate = startInput instanceof HTMLInputElement ? startInput.value.trim() : '';
  const endDate = endInput instanceof HTMLInputElement ? endInput.value.trim() : '';
  return { startDate, endDate };
}

var systemUserFilterOptions = [];
var systemSelectedUserFilter = { user_id: '', username: t('allUsers') };

function selectedSystemUserFilterId() {
  const picker = document.querySelector('[data-system-user-filter-picker]');
  if (picker instanceof HTMLElement) return String(picker.dataset.selectedUserId || '').trim();
  return '';
}

function systemUserFilterOptionsFromRows() {
  const seen = new Set();
  return Array.from(document.querySelectorAll('[data-system-user-row]')).map((row) => {
    if (!(row instanceof HTMLElement)) return null;
    const username = String(row.dataset.systemUsername || '').trim();
    const userId = username.toLowerCase();
    if (!username || !userId || seen.has(userId)) return null;
    seen.add(userId);
    return {
      user_id: userId,
      username,
      department: '',
      email: '',
    };
  }).filter(Boolean);
}

function systemAllUsersLabel() {
  return tWithFallback('allUsers', {}, '全部用户');
}

function setSystemUserFilterSelection(userId = '', username = '') {
  const normalizedId = String(userId || '').trim().toLowerCase();
  const label = String(username || '').trim() || systemAllUsersLabel();
  systemSelectedUserFilter = { user_id: normalizedId, username: normalizedId ? label : systemAllUsersLabel() };
  const picker = document.querySelector('[data-system-user-filter-picker]');
  const input = document.querySelector('[data-system-user-filter-input]');
  if (picker instanceof HTMLElement) picker.dataset.selectedUserId = systemSelectedUserFilter.user_id;
  if (input instanceof HTMLInputElement) input.value = systemSelectedUserFilter.username;
}

function syncSystemUserFilterLanguage() {
  if (!selectedSystemUserFilterId()) setSystemUserFilterSelection('', systemAllUsersLabel());
  renderSystemUserFilterDropdown(currentSystemUserFilterSearchText());
}

function renderSystemUserFilterDropdown(queryText = '') {
  const dropdown = document.querySelector('[data-system-user-filter-dropdown]');
  if (!(dropdown instanceof HTMLElement)) return;
  const query = String(queryText || '').trim().toLowerCase();
  const selectedId = selectedSystemUserFilterId();
  const users = Array.isArray(systemUserFilterOptions) ? systemUserFilterOptions : [];
  const filteredUsers = users.filter((user) => {
    const username = String(user.username || '').trim();
    return !query || username.toLowerCase().includes(query);
  });
  const allSelected = !selectedId;
  const allUsersLabel = systemAllUsersLabel();
  const allMatches = !query || allUsersLabel.toLowerCase().includes(query) || '全部用户'.toLowerCase().includes(query) || 'all users'.includes(query);
  const rows = [];
  if (allMatches) {
    rows.push(`<button class="system-token-range-option${allSelected ? ' is-selected' : ''}" type="button" role="option" data-system-user-option data-user-id="" data-username="${escapeHtml(allUsersLabel)}" aria-selected="${allSelected ? 'true' : 'false'}">${escapeHtml(allUsersLabel)}</button>`);
  }
  filteredUsers.forEach((user) => {
    const userId = String(user.user_id || '').trim().toLowerCase();
    const username = String(user.username || '').trim();
    const selected = Boolean(userId && userId === selectedId);
    rows.push(`<button class="system-token-range-option${selected ? ' is-selected' : ''}" type="button" role="option" data-system-user-option data-user-id="${escapeHtml(userId)}" data-username="${escapeHtml(username)}" aria-selected="${selected ? 'true' : 'false'}">${escapeHtml(username)}</button>`);
  });
  dropdown.innerHTML = rows.length ? rows.join('') : `<div class="system-token-range-option is-empty" role="option" aria-disabled="true">${escapeHtml(tWithFallback('noMatchingUsers', {}, '暂无匹配用户'))}</div>`;
}

function currentSystemUserFilterSearchText() {
  const input = document.querySelector('[data-system-user-filter-input]');
  if (!(input instanceof HTMLInputElement)) return '';
  const value = input.value.trim();
  return value === String(systemSelectedUserFilter.username || '').trim() ? '' : value;
}

async function refreshSystemUserFilterOptions({ resetDeleted = false } = {}) {
  const previousId = selectedSystemUserFilterId();
  try {
    const response = await fetch('/api/dashboard/user-filter-options', { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'user options unavailable');
    const seen = new Set();
    systemUserFilterOptions = (Array.isArray(payload.users) ? payload.users : []).map((user) => {
      const username = String(user.username || '').trim();
      const userId = String(user.user_id || '').trim().toLowerCase();
      if (!username || !userId || seen.has(userId)) return null;
      seen.add(userId);
      return { user_id: userId, username, department: user.department || '', email: user.email || '' };
    }).filter(Boolean);
  } catch (_) {
    systemUserFilterOptions = systemUserFilterOptionsFromRows();
  }
  if (previousId && !systemUserFilterOptions.some((user) => String(user.user_id || '').toLowerCase() === previousId)) {
    setSystemUserFilterSelection('', systemAllUsersLabel());
    if (resetDeleted) refreshSystemFilteredAnalytics();
  } else if (!previousId) {
    setSystemUserFilterSelection('', systemAllUsersLabel());
  }
  renderSystemUserFilterDropdown(currentSystemUserFilterSearchText());
  return systemUserFilterOptions;
}

function openSystemUserFilterDropdown() {
  const dropdown = document.querySelector('[data-system-user-filter-dropdown]');
  if (dropdown instanceof HTMLElement) dropdown.hidden = false;
  renderSystemUserFilterDropdown(currentSystemUserFilterSearchText());
  refreshSystemUserFilterOptions();
}

function closeSystemUserFilterDropdown() {
  const dropdown = document.querySelector('[data-system-user-filter-dropdown]');
  if (dropdown instanceof HTMLElement) dropdown.hidden = true;
  const input = document.querySelector('[data-system-user-filter-input]');
  if (input instanceof HTMLInputElement) input.value = systemSelectedUserFilter.username || systemAllUsersLabel();
}

function systemTrendQueryString() {
  const params = new URLSearchParams();
  const { startDate, endDate } = systemCustomTrendDates();
  if (startDate && endDate) {
    params.set('start_date', startDate);
    params.set('end_date', endDate);
  }
  const select = document.querySelector('[data-system-date-range-select]');
  const isCustom = select instanceof HTMLSelectElement && select.value === 'custom';
  if (isCustom) {
    if (startDate && endDate) {
      params.set('days', String(selectedSystemTrendDays()));
      const selectedUserId = selectedSystemUserFilterId();
      if (selectedUserId) params.set('user_id', selectedUserId);
      return params.toString();
    }
  }
  params.set('days', String(selectedSystemTrendDays()));
  const selectedUserId = selectedSystemUserFilterId();
  if (selectedUserId) params.set('user_id', selectedUserId);
  return params.toString();
}

function appendSystemRefreshParam(queryString, refreshToken) {
  if (!refreshToken) return queryString || '';
  const params = new URLSearchParams(queryString || '');
  params.set('refresh', String(refreshToken));
  return params.toString();
}

function currentSystemDashboardFilterKey() {
  return systemTrendQueryString();
}

let systemDashboardRefreshTimer = 0;
let systemDashboardRefreshSequence = 0;
let lastAppliedSystemDashboardFilterKey = '';

function isCurrentSystemDashboardRefresh(sequence) {
  return sequence === systemDashboardRefreshSequence;
}

function systemDashboardAnimatedTargets() {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return [];
  return Array.from(dashboard.querySelectorAll('.system-token-stat, .system-token-chart-card'));
}

function setSystemDashboardRefreshing(isRefreshing) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (dashboard instanceof HTMLElement) dashboard.classList.toggle('is-refreshing', Boolean(isRefreshing));
}

function animateSystemDashboardNode(node) {
  if (!(node instanceof HTMLElement)) return;
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement) || dashboard.dataset.animationReady !== '1') return;
  node.classList.remove('is-data-entering');
  void node.offsetWidth;
  node.classList.add('is-data-entering');
}

function animateSystemDashboardScope(selector) {
  document.querySelectorAll(selector).forEach((node) => {
    const card = node instanceof HTMLElement || node instanceof SVGElement ? node.closest('.system-token-chart-card') : null;
    animateSystemDashboardNode(card instanceof HTMLElement ? card : node);
  });
}

function setSystemStatText(node, value) {
  if (!(node instanceof HTMLElement)) return;
  const nextValue = String(value);
  if (node.textContent === nextValue) return;
  node.textContent = nextValue;
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement) || dashboard.dataset.animationReady !== '1') return;
  node.classList.remove('is-value-updating');
  void node.offsetWidth;
  node.classList.add('is-value-updating');
}

function refreshSystemFilteredAnalytics(options = {}) {
  const force = Boolean(options.force);
  const refreshToken = options.refreshData ? Date.now() : '';
  const delay = Number.parseInt(String(options.delay ?? 0), 10) || 0;
  if (systemDashboardRefreshTimer) window.clearTimeout(systemDashboardRefreshTimer);
  systemDashboardRefreshTimer = window.setTimeout(async () => {
    await refreshSystemUserFilterOptions();
    const filterKey = currentSystemDashboardFilterKey();
    if (!force && filterKey === lastAppliedSystemDashboardFilterKey) return;
    lastAppliedSystemDashboardFilterKey = filterKey;
    const requestQueryString = appendSystemRefreshParam(filterKey, refreshToken);
    const sequence = ++systemDashboardRefreshSequence;
    setSystemDashboardRefreshing(true);
    try {
      const accountSummaryPromise = refreshSystemAccountSummary(requestQueryString, sequence).then(() => {
        if (!isCurrentSystemDashboardRefresh(sequence)) return;
        const dashboard = document.querySelector('[data-system-token-dashboard]');
        const totalValues = parseSystemTokenProviderValues(dashboard instanceof HTMLElement ? dashboard.dataset.systemTotalTokenValues : '{}');
        renderSystemDepartmentAndTopUsers(totalValues);
      });
      const adminSummaryPromise = refreshAdminDashboardSummaryCards(sequence, requestQueryString);
      const chartRefreshes = [
        refreshCompletedTaskTrendChart(requestQueryString, sequence),
        refreshTokenUsageTrendChart(requestQueryString, sequence),
        refreshCompletedCountryDistribution(requestQueryString, sequence),
        refreshCompletedTimeRangeDistribution(requestQueryString, sequence),
        refreshCompletedDepartmentDistribution(requestQueryString, sequence),
        refreshCompletedBrandDistribution(requestQueryString, sequence),
        refreshCompletedModelUsageRanking(requestQueryString, sequence),
      ];
      await accountSummaryPromise;
      await adminSummaryPromise;
      await Promise.allSettled(chartRefreshes);
    } catch (_) {
    } finally {
      if (isCurrentSystemDashboardRefresh(sequence)) setSystemDashboardRefreshing(false);
    }
  }, Math.max(0, delay));
}

function legacyRefreshSystemFilteredAnalytics() {
  refreshSystemAccountSummary().then(() => {
    const dashboard = document.querySelector('[data-system-token-dashboard]');
    const totalValues = parseSystemTokenProviderValues(dashboard instanceof HTMLElement ? dashboard.dataset.systemTotalTokenValues : '{}');
    renderSystemDepartmentAndTopUsers(totalValues);
  });
  refreshCompletedTaskTrendChart();
  refreshTokenUsageTrendChart();
  refreshCompletedCountryDistribution();
  refreshCompletedTimeRangeDistribution();
  refreshCompletedBrandDistribution();
  refreshCompletedModelUsageRanking();
}

function applySystemCustomDateRange() {
  const select = document.querySelector('[data-system-date-range-select]');
  if (select instanceof HTMLSelectElement) select.value = 'custom';
  const trigger = document.querySelector('[data-system-date-range-trigger]');
  const customOption = select instanceof HTMLSelectElement ? Array.from(select.options).find((option) => option.value === 'custom') : null;
  if (trigger instanceof HTMLButtonElement && customOption) trigger.textContent = customOption.textContent.trim();
  document.querySelectorAll('[data-system-date-range-dropdown] .system-token-range-option').forEach((option) => {
    if (!(option instanceof HTMLElement)) return;
    const selected = option.dataset.rangeValue === 'custom';
    option.classList.toggle('is-selected', selected);
    option.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  const { startDate, endDate } = systemCustomTrendDates();
  if (!startDate || !endDate) return;
  refreshSystemFilteredAnalytics();
}

function systemSyntheticTrendValues(total, days = 14) {
  const base = Math.max(0, Number.parseInt(total || '0', 10) || 0);
  const weights = [0.06,0.12,0.07,0.06,0.09,0.06,0.06,0.11,0.06,0.07,0.2,0.08,0.04,0.06];
  const safeDays = Math.max(1, Math.min(360, Number.parseInt(String(days || 14), 10) || 14));
  return Array.from({ length: safeDays }, (_, index) => {
    const weight = weights[index % weights.length];
    return Math.max(0, Math.round(base * weight + (base ? 0 : (index % 4) * 1200)));
  });
}

function renderCompletedTaskTrendData(trendRows) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  const chart = dashboard.querySelector('[data-system-trend-chart="recent"]');
  const rows = Array.isArray(trendRows) ? trendRows : [];
  const labels = rows.map((item) => String(item.date || '').slice(5));
  const projectValues = rows.map((item) => Number.parseInt(String(item.completed_tasks || '0'), 10) || 0);
  const activeUserValues = rows.map((item) => Number.parseInt(String(item.active_users || '0'), 10) || 0);
  renderSystemUsageTrendChart(chart, projectValues, activeUserValues, { labels });
}

async function refreshCompletedTaskTrendChart(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  try {
    const response = await fetch(`/api/dashboard/completed-task-trend?${queryString}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'trend unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    renderCompletedTaskTrendData(payload.trend || []);
    animateSystemDashboardScope('[data-system-trend-chart="recent"]');
  } catch (_) {
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const projectCountNode = dashboard.querySelector('[data-system-token-stat="projects"]');
    const projectCount = projectCountNode instanceof HTMLElement ? Number.parseInt(String(projectCountNode.dataset.systemServerValue || projectCountNode.textContent || '0'), 10) || 0 : 0;
    const days = selectedSystemTrendDays();
    const projectValues = systemSyntheticTrendValues(projectCount, days).map((value) => Math.max(0, Math.round(value / Math.max(1, Math.ceil((projectCount || 1) / 8)))));
    renderSystemUsageTrendChart(dashboard.querySelector('[data-system-trend-chart="recent"]'), projectValues, projectValues.map(() => 0));
  }
}

function renderTokenUsageTrendData(trendRows) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  const rows = Array.isArray(trendRows) ? trendRows : [];
  const labels = rows.map((item) => String(item.date || '').slice(5));
  updateSystemTokenDateRange(rows);
  const tokenValues = rows.map((item) => Number.parseInt(String(item.tokens || '0'), 10) || 0);
  renderSystemTokenAreaTrendChart(dashboard.querySelector('[data-system-trend-chart="token"]'), tokenValues, { labels });
}

function formatSystemDashboardDate(date) {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) return '';
  const pad = (value) => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function recentSystemDashboardRange(days = 14) {
  const end = new Date();
  const start = new Date(end);
  start.setDate(start.getDate() - Math.max(1, days) + 1);
  return { start: formatSystemDashboardDate(start), end: formatSystemDashboardDate(end) };
}

function updateSystemTokenDateRange(trendRows = []) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  const rows = Array.isArray(trendRows) ? trendRows : [];
  const dates = rows.map((item) => String(item.date || '').slice(0, 10)).filter(Boolean);
  const fallback = recentSystemDashboardRange(selectedSystemTrendDays());
  const start = dates[0] || fallback.start;
  const end = dates[dates.length - 1] || fallback.end;
  const startNode = dashboard.querySelector('[data-system-date-start]');
  const endNode = dashboard.querySelector('[data-system-date-end]');
  if (startNode instanceof HTMLInputElement) startNode.value = start || '';
  else if (startNode) startNode.textContent = start || '-';
  if (endNode instanceof HTMLInputElement) endNode.value = end || '';
  else if (endNode) endNode.textContent = end || '-';
}

async function refreshTokenUsageTrendChart(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  try {
    const response = await fetch(`/api/dashboard/token-usage-trend?${queryString}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'token trend unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    renderTokenUsageTrendData(payload.trend || []);
    animateSystemDashboardScope('[data-system-trend-chart="token"]');
  } catch (_) {
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const totalValues = parseSystemTokenProviderValues(dashboard.dataset.systemTotalTokenValues);
    const totalTotal = totalValues.gemini + totalValues.azure + totalValues.deepseek;
    updateSystemTokenDateRange([]);
    renderSystemTokenAreaTrendChart(dashboard.querySelector('[data-system-trend-chart="token"]'), systemSyntheticTrendValues(totalTotal, selectedSystemTrendDays()));
  }
}

// 2026-12-15：第二色原来是近黑 #111827，和灰蓝界面不搭，换成浅蓝
const completedDistributionBaseColors = ['#5b8bd9','#a9c1ea','#526173','#9aa5b3','#2fa4b7','#4fd1a5','#8b6cf6','#ef7b45','#c6cdd5'];

function completedDistributionColor(index) {
  if (index < completedDistributionBaseColors.length) return completedDistributionBaseColors[index];
  const extraIndex = index - completedDistributionBaseColors.length;
  const hue = (extraIndex * 47 + 18) % 360;
  const saturation = 68 + (extraIndex % 3) * 8;
  const lightness = 42 + (extraIndex % 4) * 7;
  return `hsl(${hue} ${saturation}% ${lightness}%)`;
}

function renderCompletedCountryDistribution(items = []) {
  const entries = (Array.isArray(items) ? items : [])
    .map((item, index) => ({
      label: translateCountryLabel(item.label || item.country_code || 'Unknown'),
      value: Number.parseInt(String(item.count || '0'), 10) || 0,
      color: completedDistributionColor(index),
      unit: t('timesUnit'),
    }))
    .filter((item) => item.value > 0)
    .slice(0, 24);
  renderCompletedPagedDonutDistribution(
    document.querySelector('[data-system-country-donut]'),
    document.querySelector('[data-system-country-legend]'),
    entries
  );
}

function renderCompletedTimeRangeDistribution(items = []) {
  const normalizeTimeRangeLabel = (value) => {
    const label = String(value || '').trim();
    if (label === '最近24小时' || /^last\s*24\s*hours$/i.test(label)) return '最近24小时';
    const daysMatch = label.match(/最近\s*(\d+)\s*天|last\s*(\d+)\s*days?/i);
    const days = daysMatch ? String(daysMatch[1] || daysMatch[2] || '').trim() : '';
    if (days === '3') return '最近3天';
    if (days === '7') return '最近7天';
    if (days === '30') return '最近30天';
    if (days === '60') return '最近60天';
    if (days === '90') return '最近90天';
    if (days === '180') return '最近180天';
    if (days === '360') return '最近360天';
    if (label === '自定义' || /^custom$/i.test(label) || label.includes('~')) return '自定义';
    return label;
  };
  const entries = (Array.isArray(items) ? items : [])
    .map((item, index) => {
      const normalizedLabel = normalizeTimeRangeLabel(item.label || 'Unknown');
      return {
        label: translateTaskRangeValue(normalizedLabel),
        value: Number.parseInt(String(item.count || '0'), 10) || 0,
        color: completedDistributionColor(index),
        unit: t('timesUnit'),
      };
    })
    .filter((item) => item.value > 0)
    .slice(0, 24);
  renderCompletedPagedDonutDistribution(
    document.querySelector('[data-system-time-range-donut]'),
    document.querySelector('[data-system-time-range-legend]'),
    entries
  );
}

function renderCompletedDepartmentDistribution(items = []) {
  const entries = (Array.isArray(items) ? items : [])
    .map((item, index) => ({
      label: displayDepartmentLabel(item.label || ''),
      value: Number.parseInt(String(item.count || '0'), 10) || 0,
      color: completedDistributionColor(index),
      unit: t('timesUnit'),
    }))
    .filter((item) => item.value > 0)
    .slice(0, 24);
  renderCompletedPagedDonutDistribution(
    document.querySelector('[data-system-department-donut]'),
    document.querySelector('[data-system-department-legend]'),
    entries
  );
}

function renderCompletedBrandDistribution(items = []) {
  const entries = (Array.isArray(items) ? items : [])
    .map((item, index) => ({
      label: String(item.label || 'Unknown').trim(),
      value: Number.parseInt(String(item.count || '0'), 10) || 0,
      color: completedDistributionColor(index),
      unit: t('timesUnit'),
    }))
    .filter((item) => item.value > 0)
    .slice(0, 24);
  renderCompletedPagedDonutDistribution(
    document.querySelector('[data-system-brand-donut]'),
    document.querySelector('[data-system-brand-legend]'),
    entries
  );
}

function renderCompletedPagedDonutDistribution(donut, legend, entries) {
  const displayEntries = entries.length ? entries : [{ label: t('noData'), value: 0, color: '#eef2f7', unit: t('timesUnit') }];
  renderCompletedCountryDonut(donut, displayEntries);
  if (!(legend instanceof HTMLElement)) return;
  // 2026-12-15 第二轮：图例在环形图右边一次列全（theme.css 排成两列，太多时滚动），不再一页 3 个来回翻
  const pages = [displayEntries];
  const totalPages = 1;
  const currentPage = Math.max(1, Math.min(totalPages, Number.parseInt(legend.dataset.pagedLegendPage || '1', 10) || 1));
  legend.dataset.pagedLegendPage = String(currentPage);
  legend.classList.toggle('has-pages', totalPages > 1);
  const pageItems = pages[currentPage - 1] || [];
  const itemHtml = pageItems.map((item) => {
    return `<div class="system-token-legend-row"><span class="system-token-legend-dot" style="background:${item.color || systemTokenProviderColor(item.provider)}"></span><span class="system-token-legend-name" title="${escapeHtml(item.label)}">${escapeHtml(item.label)}</span></div>`;
  }).join('');
  const pagerHtml = totalPages > 1
    ? `<div class="system-token-legend-pager"><button class="system-token-country-page-btn" type="button" data-country-page-prev ${currentPage <= 1 ? 'disabled' : ''}>‹</button><span class="system-token-country-page-count">${currentPage}/${totalPages}</span><button class="system-token-country-page-btn" type="button" data-country-page-next ${currentPage >= totalPages ? 'disabled' : ''}>›</button></div>`
    : '';
  legend.innerHTML = `<div class="system-token-legend-items">${itemHtml}</div>${pagerHtml}`;
  const rerenderPage = (nextPage) => {
    legend.dataset.pagedLegendPage = String(Math.max(1, Math.min(totalPages, nextPage)));
    renderCompletedPagedDonutDistribution(donut, legend, entries);
  };
  legend.querySelector('[data-country-page-prev]')?.addEventListener('click', () => rerenderPage(currentPage - 1));
  legend.querySelector('[data-country-page-next]')?.addEventListener('click', () => rerenderPage(currentPage + 1));
}

function countryDonutArcPath(cx, cy, radius, startAngle, endAngle) {
  const polar = (angle) => {
    const radian = (angle - 90) * Math.PI / 180;
    return [cx + radius * Math.cos(radian), cy + radius * Math.sin(radian)];
  };
  const [startX, startY] = polar(endAngle);
  const [endX, endY] = polar(startAngle);
  const largeArc = endAngle - startAngle > 180 ? 1 : 0;
  return `M ${startX.toFixed(3)} ${startY.toFixed(3)} A ${radius} ${radius} 0 ${largeArc} 0 ${endX.toFixed(3)} ${endY.toFixed(3)}`;
}

// 2026-12-15 第二轮：圈中间的类别名要整段放进白色圆心（直径 60，文字最宽 50）。按字宽估算：先把字号从 10 缩到最小 8.5，
// 还放不下才截断加「…」；全名在悬停提示和右边图例里
function donutCenterLabelFit(label, maxWidth = 50) {
  const em = (ch) => {
    if (/[…⺀-鿿豈-﫿＀-￯]/.test(ch)) return 1;
    if (ch === ' ') return 0.26;
    if (/[ijlrtf.,'|!:;()]/.test(ch)) return 0.3;
    if (/[A-Z0-9%&@#]/.test(ch)) return 0.65;
    return 0.57;
  };
  const chars = Array.from(String(label || '').trim());
  const widthOf = (list) => list.reduce((sum, ch) => sum + em(ch), 0);
  const full = widthOf(chars);
  if (full * 10 <= maxWidth) return { text: chars.join(''), size: 10 };
  if (full * 8.5 <= maxWidth) return { text: chars.join(''), size: Math.floor((maxWidth / full) * 10) / 10 };
  const kept = [];
  for (const ch of chars) {
    if ((widthOf(kept) + em(ch) + em('…')) * 8.5 > maxWidth) break;
    kept.push(ch);
  }
  let text = kept.join('');
  const lastSpace = text.lastIndexOf(' ');
  if (lastSpace >= 3 && chars[kept.length] !== ' ') text = text.slice(0, lastSpace); // 英文在整词处截断：Rakuten…，不写 Rakuten I…
  text = text.replace(/[\s（(·・\-–—]+$/, ''); // 不留半个括号：美客多…，不写 美客多（…
  return { text: `${text}…`, size: 8.5 };
}

function renderCompletedCountryDonut(donut, entries) {
  if (!(donut instanceof HTMLElement)) return;
  const total = entries.reduce((sum, item) => sum + (Number(item.value) || 0), 0);
  let cursor = 0;
  const segments = total > 0 ? entries.map((item, index) => {
    const start = cursor;
    const end = cursor + ((Number(item.value) || 0) / total) * 360;
    cursor = end;
    return { ...item, index, start, end, path: countryDonutArcPath(75, 75, 51, start, end) };
  }) : [{ label: t('noData'), value: 0, color: '#eef2f7', index: 0, start: 0, end: 359.99, path: countryDonutArcPath(75, 75, 51, 0, 359.99) }];
  // 2026-12-15：只有一类时整圈一个颜色看不出东西，圈中间写「100%」和类别名
  const singleSegment = total > 0 && segments.filter((item) => (Number(item.value) || 0) > 0).length === 1
    ? segments.find((item) => (Number(item.value) || 0) > 0)
    : null;
  const singleLabel = singleSegment ? String(singleSegment.label || '') : '';
  const singleLabelFit = donutCenterLabelFit(singleLabel);
  const centerHtml = singleSegment
    ? `<text class="ui-donut-pct" x="75" y="72" text-anchor="middle">100%</text><text class="ui-donut-cat" x="75" y="86.5" text-anchor="middle" style="font-size:${singleLabelFit.size}px"><title>${escapeHtml(singleLabel)}</title>${escapeHtml(singleLabelFit.text)}</text>`
    : '';
  donut.innerHTML = `
    <svg class="system-token-country-donut-svg" viewBox="0 0 150 150" role="img" aria-label="${escapeHtml(t('countrySelectionDistribution'))}">
      ${centerHtml}
      ${segments.map((item) => {
        const fullCircle = Math.abs((item.end || 0) - (item.start || 0)) >= 359.9;
        if (fullCircle) {
          return `<circle class="system-token-country-segment" cx="75" cy="75" r="51" fill="none" stroke="${item.color}" stroke-width="42" data-country-segment="${item.index}"></circle>`;
        }
        return `<path class="system-token-country-segment" d="${item.path}" fill="none" stroke="${item.color}" stroke-width="42" stroke-linecap="butt" data-country-segment="${item.index}"></path>`;
      }).join('')}
    </svg>
  `;
  let tooltip = document.querySelector('[data-system-country-tooltip]');
  if (!(tooltip instanceof HTMLElement)) {
    tooltip = document.createElement('div');
    tooltip.className = 'system-token-country-tooltip';
    tooltip.setAttribute('data-system-country-tooltip', '');
    document.body.appendChild(tooltip);
  }
  tooltip.hidden = true;
  let tooltipFrame = 0;
  let currentX = 104;
  let currentY = 44;
  let targetX = 104;
  let targetY = 44;
  const moveTooltip = (event, immediate = false) => {
    if (!(tooltip instanceof HTMLElement)) return;
    const tooltipWidth = tooltip.offsetWidth || 130;
    const tooltipHeight = tooltip.offsetHeight || 90;
    const tooltipGap = 24;
    targetX = event.clientX + tooltipGap;
    targetY = event.clientY > window.innerHeight * 0.58
      ? event.clientY - tooltipHeight - tooltipGap
      : event.clientY + tooltipGap;
    if (targetX + tooltipWidth > window.innerWidth - 12) targetX = event.clientX - tooltipWidth - tooltipGap;
    targetX = Math.max(12, Math.min(window.innerWidth - tooltipWidth - 12, targetX));
    targetY = Math.max(12, Math.min(window.innerHeight - tooltipHeight - 12, targetY));
    if (immediate) {
      if (tooltipFrame) {
        window.cancelAnimationFrame(tooltipFrame);
        tooltipFrame = 0;
      }
      currentX = targetX;
      currentY = targetY;
      tooltip.style.left = `${currentX.toFixed(1)}px`;
      tooltip.style.top = `${currentY.toFixed(1)}px`;
      tooltip.style.transform = '';
      return;
    }
    if (tooltipFrame) return;
    const tick = () => {
      currentX += (targetX - currentX) * 0.22;
      currentY += (targetY - currentY) * 0.22;
      tooltip.style.left = `${currentX.toFixed(1)}px`;
      tooltip.style.top = `${currentY.toFixed(1)}px`;
      if (Math.abs(targetX - currentX) > .4 || Math.abs(targetY - currentY) > .4) {
        tooltipFrame = window.requestAnimationFrame(tick);
      } else {
        currentX = targetX;
        currentY = targetY;
        tooltip.style.left = `${currentX.toFixed(1)}px`;
        tooltip.style.top = `${currentY.toFixed(1)}px`;
        tooltipFrame = 0;
      }
    };
    tooltipFrame = window.requestAnimationFrame(tick);
  };
  donut.querySelectorAll('[data-country-segment]').forEach((segment) => {
    segment.addEventListener('mouseenter', (event) => {
      if (!(tooltip instanceof HTMLElement)) return;
      const item = segments[Number.parseInt(segment.getAttribute('data-country-segment') || '0', 10)] || segments[0];
      const percent = total > 0 ? ((Number(item.value) || 0) / total) * 100 : 0;
      tooltip.innerHTML = `<strong>${escapeHtml(item.label)}</strong><div>${t('countLabel')}：${formatRunningTokenCount(item.value || 0)}</div><div>${t('percentage')}：${percent.toFixed(2)}%</div>`;
      tooltip.hidden = false;
      moveTooltip(event, true);
    });
    segment.addEventListener('mousemove', moveTooltip);
    segment.addEventListener('mouseleave', () => {
      if (tooltipFrame) {
        window.cancelAnimationFrame(tooltipFrame);
        tooltipFrame = 0;
      }
      if (tooltip instanceof HTMLElement) tooltip.hidden = true;
    });
  });
}

async function refreshCompletedCountryDistribution(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  try {
    const response = await fetch(`/api/dashboard/completed-country-distribution?${queryString}&all_time=0`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'country distribution unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const legend = document.querySelector('[data-system-country-legend]');
    if (legend instanceof HTMLElement) legend.dataset.pagedLegendPage = '1';
    renderCompletedCountryDistribution(payload.distribution || []);
    animateSystemDashboardScope('[data-system-country-donut]');
  } catch (_) {}
}

async function refreshCompletedTimeRangeDistribution(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  try {
    const response = await fetch(`/api/dashboard/completed-time-range-distribution?${queryString}&all_time=0`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'time range distribution unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const legend = document.querySelector('[data-system-time-range-legend]');
    if (legend instanceof HTMLElement) legend.dataset.pagedLegendPage = '1';
    renderCompletedTimeRangeDistribution(payload.distribution || []);
    animateSystemDashboardScope('[data-system-time-range-donut]');
  } catch (_) {}
}

async function refreshCompletedDepartmentDistribution(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  try {
    const response = await fetch(`/api/dashboard/completed-department-distribution?${queryString}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'department distribution unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const legend = document.querySelector('[data-system-department-legend]');
    if (legend instanceof HTMLElement) legend.dataset.pagedLegendPage = '1';
    renderCompletedDepartmentDistribution(payload.distribution || []);
    animateSystemDashboardScope('[data-system-department-donut]');
  } catch (_) {}
}

async function refreshCompletedBrandDistribution(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  try {
    const response = await fetch(`/api/dashboard/completed-brand-distribution?${queryString}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'brand distribution unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const legend = document.querySelector('[data-system-brand-legend]');
    if (legend instanceof HTMLElement) legend.dataset.pagedLegendPage = '1';
    renderCompletedBrandDistribution(payload.distribution || []);
    animateSystemDashboardScope('[data-system-brand-donut]');
  } catch (_) {}
}

function formatSystemPercent(value) {
  const percent = Math.max(0, Number.parseFloat(String(value || '0')) || 0);
  return `${percent.toFixed(2)}%`;
}

function renderCompletedModelUsageRanking(items = []) {
  const tbody = document.querySelector('[data-system-model-ranking]');
  if (!(tbody instanceof HTMLElement)) return;
  const rows = (Array.isArray(items) ? items : [])
    .filter((item) => (Number.parseInt(String(item && item.token_total || '0'), 10) || 0) > 0)
    .slice(0, 6);
  if (!rows.length) {
    tbody.innerHTML = `<tr class="system-token-no-data"><td colspan="4">${escapeHtml(t('noData'))}</td></tr>`;
    return;
  }
  tbody.innerHTML = rows.map((item) => {
    const callCount = Number.parseInt(String(item.call_count || '0'), 10) || 0;
    // Usage = how many tasks used the model; the old bar had no number and often showed empty.
    return `
    <tr>
      <td class="system-model-name-cell" title="${escapeHtml(displayModelLabel(item.model) || '-')}">${escapeHtml(displayModelLabel(item.model) || '-')}</td>
      <td><span class="system-model-usage-count">${callCount > 0 ? escapeHtml(t('modelUsageTasks', { count: formatRunningTokenCount(callCount) })) : '-'}</span></td>
      <td>${formatSystemTokenDashboardCount(item.token_total || 0)}</td>
      <td>${formatSystemPercent(item.token_percent)}</td>
    </tr>`;
  }).join('');
  animateSystemDashboardScope('[data-system-model-ranking]');
}

async function refreshCompletedModelUsageRanking(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  try {
    const response = await fetch(`/api/dashboard/completed-model-usage-ranking?${queryString}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'model usage ranking unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    const ranking = payload.ranking || [];
    if (dashboard instanceof HTMLElement) dashboard.dataset.systemModelUsageRanking = JSON.stringify(ranking);
    renderCompletedModelUsageRanking(ranking);
  } catch (_) {
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return;
    try {
      const fallback = dashboard instanceof HTMLElement ? JSON.parse(dashboard.dataset.systemModelUsageRanking || '[]') : [];
      renderCompletedModelUsageRanking(Array.isArray(fallback) ? fallback : []);
    } catch (__) {
      renderCompletedModelUsageRanking([]);
    }
  }
}

async function refreshSystemAccountSummary(queryString = systemTrendQueryString(), refreshSequence = systemDashboardRefreshSequence) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return null;
  try {
    const response = await fetch(`/api/dashboard/system-account-summary?${queryString}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok || !payload.summary) throw new Error(payload.error || 'summary unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return null;
    const summary = payload.summary || {};
    dashboard.dataset.systemTodayTokenValues = JSON.stringify(summary.today_token_by_provider || {});
    dashboard.dataset.systemTotalTokenValues = JSON.stringify(summary.total_token_by_provider || {});
    dashboard.dataset.systemDepartmentCallCounts = JSON.stringify(summary.department_call_counts || {});
    dashboard.dataset.systemDepartmentUserCounts = JSON.stringify(summary.department_user_counts || {});
    dashboard.dataset.systemDepartmentCompletedTaskCounts = JSON.stringify(summary.department_completed_task_counts || {});
    dashboard.dataset.systemUserCallCounts = JSON.stringify(summary.user_call_counts || {});
    dashboard.dataset.systemUserCompletedTaskCounts = JSON.stringify(summary.user_completed_task_counts || {});
    dashboard.dataset.systemUserCompletedTaskMedianSeconds = JSON.stringify(summary.user_completed_task_median_seconds || {});
    if (Array.isArray(summary.dashboard_user_rows)) {
      dashboard.dataset.systemDashboardUserRows = JSON.stringify(summary.dashboard_user_rows);
    }
    const completedTaskCounts = summary.user_completed_task_counts || {};
    const medianSecondsByUser = summary.user_completed_task_median_seconds || {};
    document.querySelectorAll('[data-system-user-row]').forEach((row) => {
      if (!(row instanceof HTMLElement)) return;
      const key = String(row.dataset.systemUsername || '').trim().toLowerCase();
      row.dataset.systemCompletedTaskCount = String(completedTaskCounts[key] || 0);
      row.dataset.systemCompletedTaskMedianSeconds = String(medianSecondsByUser[key] || 0);
    });
    const userCountNode = dashboard.querySelector('[data-system-token-stat="users"]');
    if (userCountNode instanceof HTMLElement) userCountNode.dataset.systemServerValue = String(summary.user_count || 0);
    const projectCountNode = dashboard.querySelector('[data-system-token-stat="projects"]');
    if (projectCountNode instanceof HTMLElement) projectCountNode.dataset.systemServerValue = String(summary.completed_project_count || 0);
    return summary;
  } catch (_) {
    return null;
  }
}

function renderAdminDashboardSummaryCards(summary = {}) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  const setStat = (key, value) => {
    const node = dashboard.querySelector(`[data-system-token-stat="${key}"]`);
    if (node) setSystemStatText(node, value);
  };
  setStat('users', formatRunningTokenCount(summary.total_users || 0));
  setStat('projects', formatRunningTokenCount(summary.completed_tasks || 0));
  setStat('todayTokens', formatSystemTokenDashboardCount(summary.today_tokens || 0));
  setStat('totalTokens', formatSystemTokenDashboardCount(summary.total_tokens || 0));
  const averageSeconds = Number.parseInt(String(summary.average_task_duration_seconds || '0'), 10) || 0;
  const averageNode = dashboard.querySelector('[data-system-token-stat="averageDuration"]');
  if (averageNode instanceof HTMLElement) averageNode.dataset.averageDurationSeconds = String(averageSeconds);
  setStat('averageDuration', formatMedianProcessingDuration(averageSeconds));
  setDurationStatMarkup(averageNode, formatMedianProcessingDuration(averageSeconds));
  dashboard.querySelectorAll('.system-token-stat').forEach((node) => animateSystemDashboardNode(node));
}

function renderInitialAdminDashboardSummaryCards() {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  try {
    const summary = JSON.parse(dashboard.dataset.adminDashboardSummary || '{}');
    if (summary && typeof summary === 'object' && !summary.loading) renderAdminDashboardSummaryCards(summary);
  } catch (_) {
    const node = dashboard.querySelector('[data-system-token-stat="averageDuration"]');
    if (node instanceof HTMLElement) {
      const seconds = Number.parseInt(String(node.dataset.averageDurationSeconds || '0'), 10) || 0;
      setDurationStatMarkup(node, formatMedianProcessingDuration(seconds));
    }
  }
}

async function refreshAdminDashboardSummaryCards(refreshSequence = systemDashboardRefreshSequence, queryString = '') {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return null;
  try {
    const response = await fetch(`/api/admin/dashboard-summary${queryString ? `?${queryString}` : ''}`, { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'admin dashboard summary unavailable');
    if (!isCurrentSystemDashboardRefresh(refreshSequence)) return null;
    dashboard.dataset.adminDashboardSummary = JSON.stringify(payload);
    renderAdminDashboardSummaryCards(payload);
    return payload;
  } catch (_) {
    return null;
  }
}

function renderSystemDepartmentAndTopUsers(totalTokenValues) {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  const accountRows = systemAccountTokenRows();
  const tbody = document.querySelector('[data-system-top-users]');
  if (tbody instanceof HTMLElement) {
    const userCompletedTaskCounts = dashboard instanceof HTMLElement ? parseSystemUserCallCounts(dashboard.dataset.systemUserCompletedTaskCounts) : {};
    const userMedianSeconds = dashboard instanceof HTMLElement ? parseSystemUserCallCounts(dashboard.dataset.systemUserCompletedTaskMedianSeconds) : {};
    const rows = accountRows
      .map((item) => {
        const key = String(item.username || '').trim().toLowerCase();
        return {
          ...item,
          completedTaskCount: userCompletedTaskCounts[key] ?? item.completedTaskCount ?? 0,
          medianSeconds: userMedianSeconds[key] ?? item.medianSeconds ?? 0,
        };
      })
      .filter((item) => (Number.parseInt(String(item.completedTaskCount || '0'), 10) || 0) > 0)
      .sort((a, b) => (
        (Number.parseInt(String(b.completedTaskCount || '0'), 10) || 0) - (Number.parseInt(String(a.completedTaskCount || '0'), 10) || 0)
      ) || (
        (Number.parseInt(String(b.total || '0'), 10) || 0) - (Number.parseInt(String(a.total || '0'), 10) || 0)
      ) || String(a.username || '').localeCompare(String(b.username || ''), 'zh-Hans-CN'))
      .slice(0, 10);
    if (!rows.length) {
      tbody.innerHTML = `<tr class="system-token-no-data"><td colspan="6">${escapeHtml(t('noData'))}</td></tr>`;
      return;
    }
    tbody.innerHTML = rows.map((item, index) => `
      <tr>
        <td><span class="system-token-rank">${index + 1}</span></td>
        <td>${escapeHtml(item.username)}</td>
        <td><span class="system-token-dept-pill">${escapeHtml(item.department)}</span></td>
        <td>${formatRunningTokenCount(item.completedTaskCount || 0)}</td>
        <td>${formatSystemTokenDashboardCount(item.total)} Tokens</td>
        <td>${formatTopUserMedianProcessingDuration(item.medianSeconds || 0)}</td>
      </tr>
    `).join('');
    animateSystemDashboardScope('[data-system-top-users]');
  }
}

function parseSystemTokenProviderValues(rawValue) {
  try {
    const payload = JSON.parse(String(rawValue || '{}'));
    if (!payload || typeof payload !== 'object') return { gemini: 0, azure: 0, deepseek: 0 };
    return {
      gemini: Number.parseInt(String(payload.gemini || '0'), 10) || 0,
      azure: Number.parseInt(String(payload.azure || '0'), 10) || 0,
      deepseek: Number.parseInt(String(payload.deepseek || '0'), 10) || 0,
    };
  } catch (_) {
    return { gemini: 0, azure: 0, deepseek: 0 };
  }
}

async function refreshSystemTokenDashboard() {
  const dashboard = document.querySelector('[data-system-token-dashboard]');
  if (!(dashboard instanceof HTMLElement)) return;
  if (dashboard.closest('[data-user-module]')?.hidden) return;
  renderInitialAdminDashboardSummaryCards();
  const currentDates = systemCustomTrendDates();
  if (!currentDates.startDate || !currentDates.endDate) updateSystemTokenDateRange([]);
  try {
    const initialModelRanking = JSON.parse(dashboard.dataset.systemModelUsageRanking || '[]');
    if (Array.isArray(initialModelRanking) && initialModelRanking.length) renderCompletedModelUsageRanking(initialModelRanking);
  } catch (_) {}
  renderSystemDepartmentAndTopUsers(parseSystemTokenProviderValues(dashboard.dataset.systemTotalTokenValues));
  await refreshSystemUserFilterOptions();
  const filterKey = currentSystemDashboardFilterKey();
  lastAppliedSystemDashboardFilterKey = filterKey;
  const sequence = ++systemDashboardRefreshSequence;
  const accountSummaryPromise = refreshSystemAccountSummary(filterKey, sequence);
  const adminSummaryPromise = refreshAdminDashboardSummaryCards(sequence, filterKey);
  const chartRefreshes = [
    refreshCompletedTaskTrendChart(filterKey, sequence),
    refreshTokenUsageTrendChart(filterKey, sequence),
    refreshCompletedCountryDistribution(filterKey, sequence),
    refreshCompletedTimeRangeDistribution(filterKey, sequence),
    refreshCompletedDepartmentDistribution(filterKey, sequence),
    refreshCompletedBrandDistribution(filterKey, sequence),
    refreshCompletedModelUsageRanking(filterKey, sequence),
  ];
  await accountSummaryPromise;
  if (!isCurrentSystemDashboardRefresh(sequence)) return;
  const totalValues = parseSystemTokenProviderValues(dashboard.dataset.systemTotalTokenValues);
  renderSystemDepartmentAndTopUsers(totalValues);
  await adminSummaryPromise;
  await Promise.allSettled(chartRefreshes);
  dashboard.dataset.animationReady = '1';
}

function updateRunningAiSummary(payload = {}) {
  const executionInfo = payload && typeof payload.execution_info === 'object' ? payload.execution_info : {};
  const elapsed = Number.parseInt(
    (payload && payload.elapsed_seconds) || executionInfo.execution_seconds || '0',
    10
  ) || 0;
  // 执行时间写成「16分10秒」，不用 16:10（分不清是 16 分钟还是下午 4 点 10 分），和账号页的耗时一个写法
  setText(runningAiElapsed, formatMedianProcessingDuration(elapsed));
  const previousModelName = runningAiModel ? String(runningAiModel.textContent || '').trim() : '';
  const fallbackModelName = previousModelName && previousModelName !== '未选择模型' && previousModelName !== '未指定模型'
    ? previousModelName
    : '';
  // payload.ai_model_label is the server label with every model the run used (e.g. 5.4 Mini + 5.5);
  // execution_info.model_label only holds the picked model.
  const modelName = (payload && payload.ai_model_label)
    || executionInfo.model_label
    || (executionInfo.model || (payload && payload.ai_model) ? apiModelDisplayName((executionInfo.model || (payload && payload.ai_model) || '')) : '')
    || fallbackModelName
    || '-';
  setText(runningAiModel, displayModelLabel(modelName) || '-');
  const usage = executionInfo.token_usage && typeof executionInfo.token_usage === 'object'
    ? executionInfo.token_usage
    : (payload && typeof payload.token_usage === 'object' ? payload.token_usage : {});
  const inputTokens = Number.parseInt(usage.input_tokens || usage.prompt_tokens || '0', 10) || 0;
  const outputTokens = Number.parseInt(usage.output_tokens || usage.completion_tokens || '0', 10) || 0;
  const totalTokens = Number.parseInt(usage.total_tokens || '0', 10) || (inputTokens + outputTokens);
  setText(runningAiTokenTotal, formatRunningTokenTotalText(totalTokens));
  setText(runningAiTokenBreakdown, '');
}

function parseTaskExecutionInfo(row) {
  if (!row) return {};
  try {
    const parsed = JSON.parse(row.dataset.taskExecutionInfo || '{}');
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch (_) {
    return {};
  }
}

function taskModelLabelFromRow(row) {
  if (!(row instanceof HTMLElement)) return '';
  const executionInfo = parseTaskExecutionInfo(row);
  const copyConfig = parseTaskCopyConfig(row);
  return String(
    row.dataset.taskAiModelLabel
    || executionInfo.model_label
    || copyConfig?.api_settings?.ai_model_label
    || copyConfig?.api_settings?.survey_api_model_label
    || ''
  ).trim();
}

function updateRunningProgress(payload, percent, label) {
  const rawPercent = parseProgressValue(percent);
  const status = payload && payload.status;
  renderRunningFailure(payload || {});
  const outputsReady = Boolean(payload?.final_outputs_ready)
    && Boolean(String(payload?.briefing_download_url || currentRunningBriefingDownloadUrl || '').trim())
    && Boolean(String(payload?.summary_excel_download_url || currentRunningSummaryExcelDownloadUrl || '').trim());
  const outputsMissing = status === 'completed' && Boolean(payload?.outputs_missing);
  const isComplete = status === 'completed' && (outputsReady || outputsMissing || payload?.exports_deferred || payload?.empty_selection) && rawPercent >= 100;
  setRunningCompletionState(outputsMissing ? 'missing' : (isComplete ? 'completed' : status));
  if (isComplete) {
    runningDisplayedPercent = 100;
  } else if (status === 'failed') {
    runningDisplayedPercent = Math.max(runningDisplayedPercent || 0, rawPercent);
  } else {
    // The task list already receives the smoothed, time-based progress from
    // the backend. Keep the running-detail bar aligned with that same value
    // instead of preserving an older, stage-based jump.
    runningDisplayedPercent = Math.min(rawPercent, 99.99);
  }
  const safePercent = runningDisplayedPercent;
  const currentDetailPercent = parseProgressValue(runningProgressPercent?.textContent || runningProgressFill?.style.width || '0');
  if (safePercent < currentDetailPercent - 0.001) {
    const oldAnimation = taskProgressAnimations.get('running-detail');
    if (oldAnimation) window.cancelAnimationFrame(oldAnimation.frame);
    taskProgressAnimations.delete('running-detail');
    if (runningProgressFill) runningProgressFill.style.width = `${safePercent}%`;
    if (runningProgressPercent) setNodeTextIfChanged(runningProgressPercent, `${formatProgressValue(safePercent)}%`);
  }
  const acquisitionInfo = acquisitionProgressText(payload);
  let progressText = formatProgressValue(safePercent);
  animateProgressElements(
    'running-detail',
    runningProgressFill,
    runningProgressPercent,
    safePercent,
    (value) => {
      progressText = formatProgressValue(value);
      if (runningStatusText) {
        const progressMeta = parseRunningProgressMeta(label);
        const detailParts = [];
        if (Number.isFinite(progressMeta.done) && Number.isFinite(progressMeta.total)) {
          detailParts.push(t('completedWebsites', { done: progressMeta.done, total: progressMeta.total }));
        }
        if (progressMeta.url) detailParts.push(t('recentlyCompletedUrl', { url: progressMeta.url }));
        if (acquisitionInfo) detailParts.push(acquisitionInfo);
        detailParts.push(`${progressText}%`);
        runningStatusText.textContent = detailParts.join(' · ');
      }
    }
  );
  updateRunningAiSummary(payload || {});
  runningServerRemaining = Number(payload?.remaining_seconds) || 0;
  updateRunningEstimatedTime(safePercent, status);
  const progressMeta = parseRunningProgressMeta(label);
  const baseLabel = normalizeRunningStatusText(label) || t('crawlingNews');
  const detailParts = [];
  if (Number.isFinite(progressMeta.done) && Number.isFinite(progressMeta.total)) {
    detailParts.push(t('completedWebsites', { done: progressMeta.done, total: progressMeta.total }));
  }
  if (progressMeta.url) detailParts.push(t('recentlyCompletedUrl', { url: progressMeta.url }));
  if (acquisitionInfo) detailParts.push(acquisitionInfo);
  detailParts.push(`${progressText}%`);
  if (runningStatusText && !taskProgressAnimations.has('running-detail')) {
    runningStatusText.textContent = detailParts.join(' · ');
  }
  updateRunningSteps(safePercent, isComplete ? 'completed' : status, baseLabel, payload && payload.stage);
}

function refreshRunningLanguageText() {
  if (!(runningSection instanceof HTMLElement)) return;
  const percent = parseProgressValue(runningProgressPercent?.textContent || `${runningDisplayedPercent || 0}`);
  const isComplete = runningViewState === 'completed' || runningViewState === 'missing';
  const status = isComplete ? 'completed' : runningViewState;
  setRunningCompletionState(runningViewState);
  updateRunningEstimatedTime(isComplete ? 100 : percent, status);
  updateRunningSteps(isComplete ? 100 : percent, status, isComplete ? t('completed') : (runningViewState === 'failed' ? t('failed') : t('crawlingNews')), isComplete ? 'done' : '');
  if (runningAiTokenTotal) {
    const totalTokens = Number.parseInt((runningAiTokenTotal.textContent || '').replace(/[^\d]/g, ''), 10) || 0;
    setText(runningAiTokenTotal, formatRunningTokenTotalText(totalTokens));
  }
}

function showApiConfigEditor() {
  if (apiDetails) apiDetails.classList.remove('hidden');
  if (apiEditToggle) apiEditToggle.classList.add('hidden');
  setApiInputsEnabled(true);
  if (apiKeyInput instanceof HTMLInputElement && userApiConfigured) {
    apiKeyInput.value = '';
  }
  setText(apiFeedback, '');
}

function setApiConfiguredState(apiUrl, apiModel) {
  userApiConfigured = Boolean(apiUrl && apiModel);
  if (runButton) runButton.disabled = false;
  if (apiStatusCard) {
    const dot = apiStatusCard.querySelector('.api-status-dot');
    if (dot) dot.classList.toggle('is-ready', userApiConfigured);
    const title = apiStatusCard.querySelector('strong');
    if (title) title.textContent = userApiConfigured ? t('configured') : t('notConfigured');
    const desc = apiStatusCard.querySelector('span:last-child');
    if (desc) desc.textContent = apiModel || t('selectModelAndApiKey');
  }
  if (apiSummary) {
    if (apiSummary.classList.contains('create-api-summary')) {
      refreshCreateApiSummary();
    } else if (apiSummary.classList.contains('create-api-status')) {
      apiSummary.innerHTML = userApiConfigured
        ? `<strong>${t('configured')}</strong><span>${apiModel || t('aiModel')}</span>`
        : `<strong>${t('notConfigured')}</strong><span>${t('fillUrlKeyModel')}</span>`;
    } else {
      apiSummary.innerHTML = userApiConfigured
        ? `<div><strong>${t('aiApiConfigured', { model: apiModel })}</strong><div class="muted">${t('syncToCurrentTaskConfig')}</div></div><div class="actions" style="margin-top:0"><button class="mini-btn" type="button" id="user-api-edit-toggle">${t('editConfig')}</button></div>`
        : `<div><strong>${t('pleaseConfigureAiApi')}</strong><div class="muted">${t('aiApiUsageDesc')}</div></div><div class="actions" style="margin-top:0"></div>`;
    }
  }
  const newToggle = document.getElementById('user-api-edit-toggle');
  if (newToggle) {
    newToggle.addEventListener('click', showApiConfigEditor);
  }
}

function showApiTestModal(message, isSuccess) {
  if (!apiTestModal || !apiTestModalMessage) return;
  apiTestModalMessage.textContent = message;
  apiTestModalMessage.style.color = isSuccess ? 'var(--success)' : 'var(--danger)';
  apiTestModal.classList.remove('hidden');
  document.body.style.overflow = 'hidden';
}

function hideApiTestModal() {
  if (!apiTestModal) return;
  apiTestModal.classList.add('hidden');
  document.body.style.overflow = '';
}

function hideRunInterceptModal() {
  if (!runInterceptModal) return;
  runInterceptModal.classList.add('hidden');
  document.body.style.overflow = '';
}

let createConfigAlertState = { messageKey: 'selectCountryBeforeCreate', messageVars: {}, titleKey: 'configIncomplete', titleVars: {} };
function renderCreateConfigAlertText() {
  if (!createConfigAlertModal || !createConfigAlertMessage) {
    return;
  }
  if (createConfigAlertTitle) createConfigAlertTitle.textContent = t(createConfigAlertState.titleKey, createConfigAlertState.titleVars);
  createConfigAlertMessage.textContent = t(createConfigAlertState.messageKey, createConfigAlertState.messageVars);
  const alertSubtitle = createConfigAlertModal.querySelector('.config-alert-sub');
  if (alertSubtitle) alertSubtitle.hidden = createConfigAlertState.titleKey !== 'configIncomplete';
}
function showCreateConfigAlert(messageKey = 'selectCountryBeforeCreate', titleKey = 'configIncomplete', messageVars = {}, titleVars = {}) {
  createConfigAlertState = { messageKey, messageVars, titleKey, titleVars };
  renderCreateConfigAlertText();
  createConfigAlertModal.classList.remove('hidden');
  document.body.style.overflow = 'hidden';
  if (createConfigAlertConfirm instanceof HTMLButtonElement) {
    window.setTimeout(() => createConfigAlertConfirm.focus(), 40);
  }
}
function showCreateConfigAlertText(message = '', title = '') {
  if (!createConfigAlertModal || !createConfigAlertMessage) return;
  if (createConfigAlertTitle) createConfigAlertTitle.textContent = title || t('configIncomplete');
  createConfigAlertMessage.textContent = message || t('completeTaskConfigBeforeCreate');
  createConfigAlertModal.classList.remove('hidden');
  document.body.style.overflow = 'hidden';
  if (createConfigAlertConfirm instanceof HTMLButtonElement) {
    window.setTimeout(() => createConfigAlertConfirm.focus(), 40);
  }
}

let createAlertFocusTarget = null;
function hideCreateConfigAlert() {
  if (!createConfigAlertModal) return;
  createConfigAlertModal.classList.add('hidden');
  createConfigAlertState = { messageKey: 'selectCountryBeforeCreate', messageVars: {}, titleKey: 'configIncomplete', titleVars: {} };
  renderCreateConfigAlertText();
  document.body.style.overflow = '';
  GXUI.locate(createAlertFocusTarget);
  createAlertFocusTarget = null;
}

function selectedCreateAiModelTestState() {
  const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
  if (!selectedModel) return 'idle';
  if (createAiTestResult instanceof HTMLElement) {
    if (createAiTestResult.classList.contains('is-testing')) return 'testing';
    if (createAiTestResult.classList.contains('is-success')) return 'success';
    if (createAiTestResult.classList.contains('is-error')) return 'error';
    const liveText = String(createAiTestResult.textContent || '').trim();
    if (!liveText || liveText === t('notTested') || liveText === '未测试') return 'idle';
  }
  return modelStoredTestState(selectedModel);
}

function selectedCreateAiModelCanStart() {
  return selectedCreateAiModelTestState() === 'success';
}

function selectedCreateAiModelBlockMessageKey() {
  const state = selectedCreateAiModelTestState();
  if (state === 'testing') return 'apiTestInProgress';
  return 'testApiConnectivity';
}

function syncCreateAiTestWarningState() {
  if (!(createAiTestWarning instanceof HTMLElement)) return;
  const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
  const state = selectedCreateAiModelTestState();
  createAiTestWarning.hidden = false;
  createAiTestWarning.classList.toggle('is-api-testing', Boolean(selectedModel && state === 'testing'));
  createAiTestWarning.classList.toggle('is-api-error', Boolean(selectedModel && state === 'error'));
  createAiTestWarning.classList.toggle('is-api-success', Boolean(selectedModel && state === 'success'));
}

function syncCreateAiModelCardState() {
  const card = document.getElementById('user-api-config-details');
  if (!(card instanceof HTMLElement)) return;
  const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
  const state = selectedCreateAiModelTestState();
  card.classList.toggle('is-api-success', Boolean(selectedModel && state === 'success'));
  card.classList.toggle('is-api-testing', Boolean(selectedModel && state === 'testing'));
  card.classList.toggle('is-api-error', Boolean(selectedModel && state === 'error'));
}

function syncConfirmCreateButtonState() {
  const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
  const canStart = Boolean(selectedModel && selectedCreateAiModelCanStart());
  document.querySelectorAll('.confirm-create-btn').forEach((button) => {
    if (!(button instanceof HTMLButtonElement)) return;
    button.classList.toggle('is-disabled', !canStart);
    button.setAttribute('aria-disabled', canStart ? 'false' : 'true');
    if (canStart) {
      button.removeAttribute('title');
    } else if (selectedModel) {
      button.title = t(selectedCreateAiModelBlockMessageKey(), { model: apiModelDisplayName(selectedModel) });
    } else {
      button.title = t('selectAiModelBeforeCreate');
    }
  });
  syncCreateAiTestWarningState();
  syncCreateAiModelCardState();
}

function getCurrentApiInputs() {
  const apiModel = apiModelInput instanceof HTMLInputElement ? apiModelInput.value.trim() : '';
  let apiKey = apiKeyInput instanceof HTMLInputElement ? apiKeyInput.value.trim() : '';
  if (!apiKey && apiModel) apiKey = apiKeyForModel(apiModel);
  return {
    apiUrl: apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '',
    apiKey,
    apiModel,
  };
}

function currentApiSummaryModelLabel() {
  const selectedModelValue = selectedCreateAiModelValue();
  const { apiModel } = getCurrentApiInputs();
  if (!selectedModelValue) return t('selectAiModelPlaceholder');
  if (String(selectedModelValue || '').startsWith('custom-model')) return customModelLabel(selectedModelValue);
  return apiModelDisplayName(selectedModelValue || apiModel);
}

function currentApiSummaryTestLabel() {
  if (!selectedCreateAiModelValue()) return t('notTested');
  if (createAiTestResult) {
    const liveText = createAiTestResult.textContent.trim();
    if (liveText) return liveText;
  }
  return t('notTested');
}

function refreshCreateApiSummary() {
  if (!apiSummary || !apiSummary.classList.contains('create-api-summary')) return;
  const { apiUrl, apiKey, apiModel } = getCurrentApiInputs();
  const hasCreateModel = Boolean(selectedCreateAiModelValue());
  const configured = Boolean(hasCreateModel && apiUrl && apiKey && apiModel);
  const modelLabel = hasCreateModel ? currentApiSummaryModelLabel() : t('selectAiModelPlaceholder');
  // 确认页直接测试所选模型：以前要点「编辑」绕到模型管理去测，测完再回来，「创建」才可用
  const testState = hasCreateModel ? selectedCreateAiModelTestState() : 'idle';
  const testButton = hasCreateModel && testState !== 'success'
    ? ` <button type="button" class="confirm-inline-test-btn" data-confirm-ai-test ${testState === 'testing' ? 'disabled' : ''} style="margin-left:8px;padding:2px 10px;border:1px solid #cfd7e3;border-radius:999px;background:#ffffff;color:#3b4a61;font-weight:700;font-size:12px;cursor:pointer">${escapeHtml(testState === 'testing' ? t('testingApi') : t('testConnection'))}</button>`
    : '';
  apiSummary.innerHTML = `<div class="confirm-detail-row"><span data-i18n="selectedModel">${t('selectedModel')}</span><span${hasCreateModel ? '' : ' class="is-placeholder"'}>${escapeHtml(modelLabel)}</span></div><div class="confirm-detail-row"><span data-i18n="testResult">${t('testResult')}</span><span>${configured ? currentApiSummaryTestLabel() : t('notTested')}${testButton}</span></div>`;
  syncConfirmCreateButtonState();
}
if (apiSummary instanceof HTMLElement && apiSummary.classList.contains('create-api-summary')) {
  apiSummary.addEventListener('click', async (event) => {
    const button = event.target && event.target.closest ? event.target.closest('[data-confirm-ai-test]') : null;
    if (!button) return;
    event.preventDefault();
    button.disabled = true;
    try {
      await testCurrentApiConfig({ showModal: true, source: 'create' });
    } finally {
      refreshCreateApiSummary();
    }
  });
}

function syncApiInputsForModelCardTest(modelValue) {
  if (!modelValue) return false;
  if (!(apiUrlInput instanceof HTMLInputElement) || !(apiKeyInput instanceof HTMLInputElement) || !(apiModelInput instanceof HTMLInputElement)) return false;
  const modelKeyInput = apiKeyInputForModel(modelValue);
  const apiUrl = effectiveApiUrlForModel(modelValue);
  const apiKey = modelKeyInput instanceof HTMLInputElement ? modelKeyInput.value.trim() : apiKeyForModel(modelValue);
  apiUrlInput.value = apiUrl;
  apiKeyInput.value = apiKey;
  apiModelInput.value = effectiveApiModelForModel(modelValue);
  syncApiHiddenInputs();
  return true;
}

function appendCurrentApiSettings(formData) {
  const { apiUrl, apiKey, apiModel } = getCurrentApiInputs();
  formData.set('survey_api_url', apiUrl);
  formData.set('survey_api_key', '');
  formData.set('survey_api_model', apiModel);
  const geminiKey = apiKeyForModel('gemini-3.5-flash') || apiKeyForModel('gemini-3.1-pro-preview');
  const azureKey = apiKeyForModel('azure') || apiKeyForModel('gpt-5.5') || apiKeyForModel('gpt-5.4') || apiKeyForModel('gpt-5.4-mini');
  const selectedDeepseekKey = providerForModel(apiModel) === 'deepseek' ? apiKeyForModel(apiModel) : '';
  const deepseekKey = selectedDeepseekKey || apiKeyForModel('deepseek-v4-flash');
  formData.set('gemini_api_key', geminiKey);
  formData.set('azure_api_key', azureKey);
  formData.set('deepseek_api_key', deepseekKey);
  formData.set('custom_api_key', apiKeyForModel('custom-model'));
  formData.set('custom_api_url', customApiConfigForModel('custom-model').apiUrl);
  formData.set('custom_api_model', customApiConfigForModel('custom-model').apiModel);
  formData.set('custom_models', JSON.stringify(customModelSettingsPayload()));
}

async function persistCurrentNewsFormState() {
  if (!(crawlForm instanceof HTMLFormElement)) return;
  ensureCurrentApiSettingsForSubmit();
  const formData = new FormData(crawlForm);
  appendCurrentApiSettings(formData);
  const response = await fetch('/api/news-form-state', { method: 'POST', body: formData });
  const payload = await parseJsonResponse(response);
  if (!response.ok || !payload.ok) throw new Error(payload.error || '保存 AI 配置失败');
  syncCurrentUserConfigVersion(payload);
}

async function testCurrentApiConfig({ showModal = true, source = 'inline' } = {}) {
  if (source === 'create' && !selectedCreateAiModelValue()) {
    resetCreateAiTestState();
    refreshCreateApiSummary();
    return { ok: false, message: t('notTested') };
  }
  const updateCreateTestResult = source === 'create';
  const { apiUrl, apiKey, apiModel } = getCurrentApiInputs();
  if (!apiUrl || !apiModel) {
    const message = t('completeAiApiFields');
    const selectedModelValue = activeModelOptionValue() || apiModel;
    if (selectedModelValue) clearTestedModel(selectedModelValue);
    if (showModal) showApiTestModal(message, false);
    setText(apiFeedback, message);
    if (updateCreateTestResult && createAiTestResult) {
      setCreateAiTestResultState('error', compactCreateAiTestMessage(message), message);
    }
    return { ok: false, message };
  }
  if (apiTestInlineButton) apiTestInlineButton.disabled = true;
  if (apiTestButton) apiTestButton.disabled = true;
  setCreateAiControlsLocked(updateCreateTestResult);
  apiModelTestButtons.forEach((button) => {
    if (button instanceof HTMLButtonElement) button.disabled = true;
  });
  setText(apiFeedback, t('testingApi'));
  if (updateCreateTestResult && createAiTestResult) {
    setCreateAiTestingState();
  }
  refreshCreateApiSummary();
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timeoutMs = 60000;
  let timeoutHandle = null;
  if (controller) {
    timeoutHandle = window.setTimeout(() => controller.abort(), timeoutMs);
  }
  try {
    const formData = new FormData();
    formData.append('survey_api_url', apiUrl);
    formData.append('survey_api_key', apiKey);
    formData.append('survey_api_model', apiModel);
    const response = await fetch('/api/test/survey-api', { method: 'POST', body: formData, signal: controller ? controller.signal : undefined });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) {
      const detail = String(payload.detail || payload.error || '').trim();
      const apiError = new Error(detail || t('apiTestFailed'));
      apiError.provider = payload.provider || '';
      throw apiError;
    }
    await rememberApiTestSuccess({ apiUrl, apiKey, apiModel }, payload);
    await persistCurrentNewsFormState();
    lastApiTestResult = { ok: true, message: t('aiConfigPassed'), apiModel };
    const message = t('aiConfigPassed');
    showRunModeBanner('ai', readyRunModeMessage((payload && payload.api_url) || apiUrl, (payload && payload.api_model) || apiModel));
    setText(apiFeedback, message);
    if (updateCreateTestResult && createAiTestResult) {
      setCreateAiTestResultState('success', t('testPassed'));
    }
    refreshCreateApiSummary();
    return { ok: true, message, api_url: (payload && payload.api_url) || apiUrl, api_model: (payload && payload.api_model) || apiModel };
  } catch (error) {
    const isTimeout = error && error.name === 'AbortError';
    const errorMessage = error instanceof Error ? String(error.message || '').trim() : '';
    const timeoutMessage = i18nState.language === 'en-US'
      ? 'API test timed out. Check the connection and try again.'
      : 'API 测试超时，请检查网络后重试。';
    const message = isTimeout ? timeoutMessage : (errorMessage || t('connectionFailed'));
    const selectedModelValue = activeModelOptionValue() || apiModel;
    if (selectedModelValue) rememberFailedModelTest(selectedModelValue, apiUrl);
    const failedProvider = error?.provider || providerForModel(selectedModelValue) || providerForModel(apiModel) || providerForKeyScope(keyScopeForModel(selectedModelValue));
    if (failedProvider && message.includes('Token消耗上限')) enforceTokenLimitModelTestStates(failedProvider);
    lastApiTestResult = { ok: false, message };
    showRunModeBanner('keyword', message);
    setText(apiFeedback, message);
    if (updateCreateTestResult && createAiTestResult) {
      setCreateAiTestResultState('error', compactCreateAiTestMessage(message), message);
    }
    refreshCreateApiSummary();
    return { ok: false, message };
  } finally {
    if (timeoutHandle) window.clearTimeout(timeoutHandle);
    if (apiTestInlineButton) apiTestInlineButton.disabled = false;
    if (apiTestButton) apiTestButton.disabled = false;
    setCreateAiControlsLocked(false);
    apiModelTestButtons.forEach((button) => {
      if (button instanceof HTMLButtonElement) button.disabled = false;
    });
  }
}

function getTaskTableBody() {
  return document.querySelector('.task-table tbody');
}

function syncTaskEmptyState() {
  const tableBody = getTaskTableBody();
  if (!tableBody) return;
  const activeRows = Array.from(tableBody.querySelectorAll('[data-task-table-row]'))
    .filter((row) => row instanceof HTMLElement && row.dataset.taskDeleting !== '1');
  let emptyRow = tableBody.querySelector('[data-task-empty-state]');
  if (!emptyRow) {
    emptyRow = document.createElement('tr');
    emptyRow.dataset.taskEmptyState = '';
      emptyRow.innerHTML = '<td class="task-empty-cell" colspan="6"><div class="task-muted task-empty-message" data-i18n="emptyTasks">暂无任务。请点击“新建抓取任务”创建。</div></td>';
  }
  if (activeRows.length > 0) {
    return;
  }
  emptyRow.classList.remove('task-row-removing', 'is-collapsed', 'task-child-row');
  emptyRow.removeAttribute('data-task-group-row');
  emptyRow.removeAttribute('data-task-table-row');
  emptyRow.removeAttribute('data-task-deleting');
  emptyRow.removeAttribute('aria-hidden');
  emptyRow.hidden = false;
  emptyRow.style.display = 'table-row';
  Array.from(emptyRow.children).forEach((cell) => {
    if (!(cell instanceof HTMLElement)) return;
    cell.removeAttribute('style');
  });
  const emptyText = emptyRow.querySelector('.task-empty-message');
  if (emptyText) {
    emptyText.dataset.i18n = 'emptyTasks';
    emptyText.textContent = tWithFallback('emptyTasks', {}, '暂无任务。请点击“新建抓取任务”创建。');
  }
  tableBody.appendChild(emptyRow);
}

function selectedTaskCountryInfo() {
  const selectedCountry = Array.isArray(createRangeSelectedCountries) ? createRangeSelectedCountries[0] : null;
  const code = selectedCountry?.code || '';
  const label = selectedCountry?.label || code || '国家 / 地区';
  return { code, label };
}

// Short text for the chosen time range, e.g. 最近7天 or 09-17~11-18; '' when none is chosen.
function createRangeShortLabel() {
  const activeButton = document.querySelector('[data-range-chip].is-active');
  if (!(activeButton instanceof HTMLElement)) return '';
  if (activeButton.dataset.rangeCustom === '1') {
    const start = String(document.getElementById('create-range-start-date')?.value || '').slice(5);
    const end = String(document.getElementById('create-range-end-date')?.value || '').slice(5);
    return start && end ? `${start}~${end}` : '';
  }
  const days = String(activeButton.dataset.rangeDays || '').trim();
  if (days === '1') return '最近24小时';
  return days ? `最近${days}天` : '';
}

// Generated names carry the range and today's date, so tasks made on different days or
// for different ranges are told apart in the task list and the results table.
function defaultDraftTaskName(countryLabel) {
  const base = `${String(countryLabel || '国家 / 地区').trim()}电商新闻抓取`;
  const now = new Date();
  const today = `${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
  return [base, createRangeShortLabel(), today].filter(Boolean).join(' · ');
}

function isGeneratedDraftTaskName(value) {
  const text = String(value || '').trim();
  return !text || /^.+电商新闻抓取(?:草稿)?(?: · .+)?$/u.test(text) || text === '新闻抓取任务';
}

function refreshGeneratedCreateTaskName() {
  const input = document.getElementById('create-task-name-input');
  if (!(input instanceof HTMLInputElement)) return;
  if (!isGeneratedDraftTaskName(input.value)) return;
  const country = selectedTaskCountryInfo();
  if (!country.code) return;
  input.value = defaultDraftTaskName(country.label);
  syncCreateTaskNamePreview();
}

function selectedTaskPlatformNames() {
  if (typeof selectedCreateBrandValues === 'function') return selectedCreateBrandValues();
  const defaults = selectedDefaultTaskPlatformNames();
  const added = selectedAddedTaskPlatformNames();
  return Array.from(new Set([...defaults, ...added].map((item) => String(item || '').trim()).filter(Boolean)));
}

function selectedDefaultTaskPlatformNames() {
  return createPlatformGrid
    ? Array.from(createPlatformGrid.querySelectorAll('.platform-card.is-selected'))
        .map((item) => item.dataset.platformValue || item.querySelector('.platform-brand span:last-child')?.textContent || '')
        .map((item) => String(item || '').trim())
        .filter(Boolean)
    : [];
}

function selectedAddedTaskPlatformNames() {
  return addedBrandList
    ? Array.from(addedBrandList.querySelectorAll('input[name="news_added_platforms"]:checked'))
        .map((input) => String(input.value || '').trim())
        .filter(Boolean)
    : [];
}

function taskPlatformDisplay(platformNames) {
  const names = Array.from(new Set((platformNames || []).map((item) => String(item || '').trim()).filter(Boolean)));
  // 和模板一致：一行最多 5 个图标；超过 5 个只放 4 个再接「+N」，不折到第二行
  const logoNames = names.slice(0, names.length > 5 ? 4 : 5);
  const moreCount = Math.max(0, names.length - logoNames.length);
  const icons = logoNames.map((name) => `<span class="task-brand-icon" data-task-brand-logo-name="${escapeHtml(name)}">${escapeHtml(name.slice(0, 1))}</span>`).join('');
  const iconRow = logoNames.length
    ? `<div class="task-brand-icons">${icons}${moreCount ? `<span class="task-brand-more">+${moreCount}</span>` : ''}</div>`
    : '';
  return {
    names,
    count: names.length,
    logoNames,
    moreCount,
    html: `<div class="task-platform-cell">${iconRow}<span class="task-muted" data-task-brand-count="${names.length}">${names.length} 个品牌</span></div>`,
  };
}

// Same text the server uses for a task's model pair (model_label_with_usage in web_app.py),
// so a newly submitted row does not change wording when the first status update arrives.
const TASK_MODEL_PAIR_LABELS = {
  'gpt-5.4-mini': 'Chat GPT（Azure）5.4 Mini + 5.5',
  'gpt-5.5': 'Chat GPT（Azure）5.4 Mini + 5.5',
  'gemini-3.5-flash': 'Gemini 3.5 Flash + 3.1 Pro',
  'gemini-3.1-pro': 'Gemini 3.5 Flash + 3.1 Pro',
  'gemini-3.1-pro-preview': 'Gemini 3.5 Flash + 3.1 Pro',
};

function taskModelDisplayName(modelValue) {
  const normalized = String(modelValue || '').trim();
  if (!normalized) return '未指定模型';
  if (TASK_MODEL_PAIR_LABELS[normalized]) return TASK_MODEL_PAIR_LABELS[normalized];
  const selectedOption = Array.from(document.querySelectorAll('[data-model-value]'))
    .find((option) => option instanceof HTMLElement && option.dataset.modelValue === normalized);
  const optionText = (
    selectedOption?.dataset?.modelBaseLabel
    || selectedOption?.textContent
    || ''
  ).replace(/\s*(?:★\s*)?(?:推荐|Recommended)\s*$/i, '').trim();
  const modelNames = {
    'gemini-3.1-pro-preview': 'Gemini 3.1 Pro',
    'gemini-3.1-pro': 'Gemini 3.1 Pro',
    'gemini-3.5-flash': 'Gemini 3.5 Flash + 3.1 Pro',
    'gemini-3-flash-preview': 'Gemini 3.1 Pro',
    'gemini-2.5-pro': 'Gemini 3.5 Flash',
    'gpt-5.5': 'GPT-5.5',
    'gpt-5.4': 'GPT-5.4',
    'gpt-5.4-mini': 'GPT-5.4 mini + GPT-5.5',
    'deepseek-v4-flash': 'DeepSeek V4 Flash',
    'custom-model': 'Custom Model',
    'deepseek-v4': 'Custom Model',
  };
  return optionText || modelNames[normalized] || normalized;
}

function taskCountryModelLabel(countryLabel, modelLabel) {
  const label = String(countryLabel || '').trim();
  const model = String(modelLabel || '').trim();
  return label && model ? `${label}（${model}）` : label;
}

function createActiveTaskSnapshot() {
  const country = selectedTaskCountryInfo();
  const rangeState = typeof createRangePreviewState === 'function'
    ? createRangePreviewState()
    : { value: '时间范围', note: '' };
  const defaultPlatformNames = selectedDefaultTaskPlatformNames();
  const addedPlatformNames = selectedAddedTaskPlatformNames();
  const platformNames = selectedTaskPlatformNames();
  const scheduleConfig = typeof currentScheduleConfig === 'function'
    ? currentScheduleConfig()
    : { enabled: false, frequency: '', time: '', email: '' };
  const emailNotificationConfig = typeof currentEmailNotificationConfig === 'function'
    ? currentEmailNotificationConfig()
    : { success: true, failure: true };
  const taskNotificationEmail = typeof notificationRecipientEmail === 'function' && isEmailNotificationEnabled()
    ? notificationRecipientEmail()
    : '';
  const emailNotificationSource = typeof currentEmailNotificationSource === 'function' && isEmailNotificationEnabled()
    ? currentEmailNotificationSource()
    : '';
  const activeRangeButton = createRangeChipButtons.find((button) => button.classList.contains('is-active'));
  const isCustomRange = Boolean(activeRangeButton && activeRangeButton.dataset.rangeCustom === '1');
  const rangeDays = activeRangeButton && activeRangeButton.dataset.rangeDays ? String(activeRangeButton.dataset.rangeDays).trim() : '';
  const selectedSurveyModel = resolveModelSelectionValue(selectedCreateAiModelValue());
  const surveyApiModel = selectedSurveyModel || '';
  const surveyApiModelLabel = taskModelDisplayName(surveyApiModel);
  const now = new Date();
  const defaultTitle = defaultDraftTaskName(country.label || '国家 / 地区');
  return {
    title: createTaskNameInput instanceof HTMLInputElement && createTaskNameInput.value.trim()
      ? createTaskNameInput.value.trim()
      : defaultTitle,
    desc: `监测${country.label}电商平台与品牌新闻`,
    countryCode: country.code,
    countryFlagCode: typeof flagCodeForCreateRangeCountry === 'function' ? flagCodeForCreateRangeCountry(country.code) : '',
    countryLabel: country.label,
    countryModelLabel: taskCountryModelLabel(country.label, surveyApiModelLabel),
    surveyApiModel,
    surveyApiModelLabel,
    dateMode: isCustomRange ? 'range' : 'days',
    days: isCustomRange ? '' : rangeDays,
    rangeValue: rangeState.value || '时间范围',
    rangeNote: rangeState.note || '抓取中',
    rangePlaceholder: Boolean(rangeState.placeholder),
    rangeStartDate: createRangeStartDateInput instanceof HTMLInputElement ? createRangeStartDateInput.value.trim() : '',
    rangeEndDate: createRangeEndDateInput instanceof HTMLInputElement ? createRangeEndDateInput.value.trim() : '',
    platformNames,
    defaultPlatformNames,
    addedPlatformNames,
    brand_preset: selectedBrandPreset || 'ecommerce_nps',
    scheduleConfig,
    emailNotificationConfig,
    taskNotificationEmail,
    emailNotificationSource,
    taskMappingConfig: taskMappingConfigForCurrentContext() || collectCurrentMappingConfig(),
    mapping_source: currentMappingUploadMeta.source || 'default',
    uploaded_mapping_filename: currentMappingUploadMeta.filename || '',
    mapping_updated_at: currentMappingUploadMeta.updatedAt || '',
    createdLabel: formatRunningDateTime(now),
    startedAt: now.getTime(),
  };
}

function acquisitionProgressText(payload) {
  const audit = payload?.acquisition;
  const english = i18nState.language === 'en-US';
  if (['queued','worker_queue'].includes(payload?.stage)) return english ? 'In queue' : '排队中';
  if (payload?.empty_selection) return english ? 'No matching articles. Check date range and source access.' : payload.acquisition_note || '未入选新闻';
  if (!audit || !audit.total) return '';
  const chunks = english
    ? [audit.total + ' checked', audit.body + ' with article text']
    : ['已检查 ' + audit.total + ' 条', '正文 ' + audit.body + ' 条'];
  if (audit.snippet) chunks.push(english ? audit.snippet + ' previews' : '摘要 ' + audit.snippet + ' 条');
  if (Number.isInteger(audit.selected)) chunks.push(english ? audit.selected + ' selected' : '入选 ' + audit.selected + ' 条');
  const layers = audit.reuse?.layers || {};
  for (const [k,zh,en] of [['translation','翻译','translations'],['mapping','指标匹配','matches'],['sentiment','情绪','sentiment'],['page','网页','pages']]) {
    const layer=layers[k];
    if (!layer?.total) continue;
    chunks.push(english ? (layer.reused||0)+' / '+layer.total+' '+en+' reused' : zh+'复用 '+(layer.reused||0)+' / '+layer.total);
  }
  return chunks.join(' · ');
}

function taskStatusView(payload, percent) {
  const outputsReady = Boolean(payload?.final_outputs_ready)
    && Boolean(String(payload?.briefing_download_url || '').trim())
    && Boolean(String(payload?.summary_excel_download_url || '').trim());
  if (payload?.status === 'completed' && Number(payload.exit_code || 0) === 0 && (outputsReady || payload?.exports_deferred || payload?.empty_selection)) {
    if (payload.empty_selection) return {badge:'gray', label:'已完成', bar:'gray', note: i18nState.language === 'en-US' ? '0 selected' : '0 条入选'};
    return { badge: 'green', label: '已完成', bar: 'green', note: '已完成' };
  }
  if (payload?.status === 'cancelled') {
    return { badge: 'gray', label: '已停止', bar: 'gray', note: '已停止' };
  }
  if (payload?.status === 'failed' || (payload?.status === 'completed' && Number(payload.exit_code || 0) !== 0)) {
    return { badge: 'red', label: '失败', bar: 'red', note: '失败' };
  }
  const safePercent = Math.max(0, Math.min(100, Number(percent) || 0));
  const bar = safePercent >= 100 ? 'green' : (safePercent >= 50 ? 'blue' : 'orange');
  return { badge: 'blue', label: '抓取中', bar, note: '抓取中' };
}

function ensureActiveTaskRow(jobId, snapshot = createActiveTaskSnapshot()) {
  const tableBody = getTaskTableBody();
  if (!tableBody || !jobId) return null;
  let row = Array.from(tableBody.querySelectorAll('[data-task-job-id]'))
    .find((item) => item.dataset.taskJobId === String(jobId));
  if (row) return row;
  Array.from(tableBody.querySelectorAll('tr:not([data-task-table-row]):not([data-task-group-row]):not([data-task-empty-state])')).forEach((item) => item.remove());
  const platformDisplay = taskPlatformDisplay(snapshot.platformNames);
  row = document.createElement('tr');
  row.dataset.taskTableRow = '';
  row.dataset.taskId = String(jobId);
  row.dataset.taskJobId = String(jobId);
  row.dataset.taskTitle = snapshot.title;
  row.dataset.taskStatus = 'running';
  row.dataset.taskSortTs = String(snapshot.startedAt || Date.now());
  if (!String(jobId).startsWith('pending-')) {
    row.dataset.taskDeleteKind = 'job';
    row.dataset.taskDeleteId = String(jobId);
  }
  row.dataset.taskSearch = `${snapshot.title} ${snapshot.countryLabel} ${snapshot.countryModelLabel || ''} ${snapshot.desc} 抓取中`.toLowerCase();
  row.dataset.taskCountryCode = snapshot.countryCode || currentCountryCode;
  row.dataset.taskArticleSource = '';
  row.dataset.taskBriefingDownloadUrl = '';
  row.dataset.taskSummaryDownloadUrl = '';
  row.dataset.taskExecutionInfo = '{}';
  row.dataset.taskCopyConfig = JSON.stringify({
    title: snapshot.title,
    country_code: snapshot.countryCode,
    country_label: snapshot.countryLabel,
    date_mode: snapshot.dateMode || 'days',
    days: snapshot.days || '',
    range_value: snapshot.rangeValue || '',
    range_note: snapshot.rangeNote || '',
    range_placeholder: Boolean(snapshot.rangePlaceholder),
    start_date: snapshot.rangeStartDate || '',
    end_date: snapshot.rangeEndDate || '',
    platforms: platformDisplay.names,
    default_platforms: snapshot.defaultPlatformNames || [],
    added_platforms: snapshot.addedPlatformNames || [],
    survey_api_url: apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '',
    survey_api_key: '',
    survey_api_model: snapshot.surveyApiModel || '',
    schedule_enabled: Boolean(snapshot.scheduleConfig && snapshot.scheduleConfig.enabled),
    schedule_frequency: snapshot.scheduleConfig?.frequency || '',
    schedule_time: snapshot.scheduleConfig?.time || '',
    schedule_email: snapshot.scheduleConfig?.email || '',
    task_notification_email: snapshot.taskNotificationEmail || '',
    email_notification_source: snapshot.emailNotificationSource || '',
    email_notify_success: Boolean(snapshot.emailNotificationConfig?.success),
    email_notify_failure: Boolean(snapshot.emailNotificationConfig?.failure),
    mapping_country_code: snapshot.countryCode,
    task_mapping_config: snapshot.taskMappingConfig || null,
    mapping_source: snapshot.mapping_source || (snapshot.taskMappingConfig ? 'uploaded' : 'default'),
    uploaded_mapping_filename: snapshot.uploaded_mapping_filename || '',
    mapping_updated_at: snapshot.mapping_updated_at || '',
  });
  const flagMarkup = snapshot.countryFlagCode
    ? `<img class="task-flag" src="https://flagcdn.com/w40/${escapeHtml(snapshot.countryFlagCode)}.png" alt="">`
    : '<span class="task-flag" style="background:#cfd7e3"></span>';
  row.innerHTML = `
    <td>
      <div class="task-info">
        ${flagMarkup}
        <div>
          <div class="task-name-line">${escapeHtml(snapshot.title)} <span class="task-badge blue" data-task-status-label="抓取中">抓取中</span></div>
          <div class="task-desc" data-task-desc${isDefaultTaskDescription(snapshot.desc) ? ' hidden' : ''}>${escapeHtml(snapshot.desc)}</div>
        </div>
      </div>
    </td>
    <td><div class="task-range"><span data-task-country-label data-task-country-raw="${escapeHtml(snapshot.countryLabel)}" data-task-model-label="${escapeHtml(snapshot.surveyApiModelLabel || '')}">${escapeHtml(snapshot.countryLabel)}</span><span data-task-range-value data-task-range-label="${escapeHtml(snapshot.rangeValue)}">${escapeHtml(snapshot.rangeValue)}</span><span class="task-muted" data-task-range-note data-task-range-label="${escapeHtml(snapshot.rangeValue)}" data-task-days-count="${escapeHtml(snapshot.days || '')}" data-task-range-status="${escapeHtml(snapshot.rangeNote || '抓取中')}">${escapeHtml(snapshot.rangeValue && !snapshot.rangePlaceholder ? `${snapshot.rangeValue} · ${snapshot.rangeNote || '抓取中'}` : (snapshot.rangeNote || '抓取中'))}</span></div></td>
    <td>${platformDisplay.html}</td>
    <td><div class="task-progress"><div class="task-progress-line"><div class="task-bar orange"><span style="width:0%"></span></div><span>0%</span></div><span class="task-muted task-progress-note gray" data-task-progress-note="抓取中">抓取中</span></div></td>
    <td>${escapeHtml(snapshot.createdLabel)}</td>
    <td><div class="task-actions"><button class="task-action-btn" type="button" title="查看任务" aria-label="查看任务" data-i18n-attr="title:viewTask;aria-label:viewTask"><svg viewBox="0 0 24 24"><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"></path><circle cx="12" cy="12" r="2.5"></circle></svg></button><button class="task-action-btn" type="button" data-copy-task-row title="复制任务配置" aria-label="复制任务配置" data-i18n-attr="title:copyTaskConfig;aria-label:copyTaskConfig"><svg viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg></button><button class="task-action-btn task-delete-btn" type="button" data-delete-task-row title="删除任务" aria-label="删除任务" data-i18n-attr="title:deleteTask;aria-label:deleteTask"><svg viewBox="0 0 24 24"><path d="M4 7h16"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M6 7l1 14h10l1-14"></path><path d="M9 7V4h6v3"></path></svg></button></div></td>
  `;
  tableBody.prepend(row);
  renderDefaultBrandLogos();
  applyTranslations(row);
  refreshHomeTaskCounters();
  if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView({ revealRow: row });
  return row;
}

function upsertDraftTaskRow(snapshot = createActiveTaskSnapshot(), draftTaskId = activeDraftTaskId) {
  const tableBody = getTaskTableBody();
  if (!tableBody) return null;
  if (!canPersistCreateDraft(snapshot)) return null;
  Array.from(tableBody.querySelectorAll('tr:not([data-task-table-row]):not([data-task-group-row]):not([data-task-empty-state])')).forEach((item) => item.remove());
  const draftId = draftTaskIdForSnapshot(snapshot, draftTaskId);
  let row = Array.from(tableBody.querySelectorAll('[data-task-table-row]'))
    .find((item) => item.dataset.taskDeleteKind === 'draft' && item.dataset.taskDeleteId === draftId);
  const isNewDraftRow = !row;
  if (!row) {
    row = document.createElement('tr');
    row.dataset.taskTableRow = '';
  }
  const taskTitle = String(snapshot.title || '').trim();
  const draftTitle = taskTitle && taskTitle !== '新闻抓取任务'
    ? taskTitle
    : defaultDraftTaskName(snapshot.countryLabel || '');
  const draftConfigTitle = taskTitle && taskTitle !== '新闻抓取任务'
    ? taskTitle
    : draftTitle;
  const platformDisplay = taskPlatformDisplay(snapshot.platformNames);
  row.dataset.taskDeleteKind = 'draft';
  row.dataset.taskDeleteId = draftId;
  row.dataset.taskId = draftId;
  row.dataset.taskSortTs = String(snapshot.startedAt || Date.now());
  row.dataset.taskCountryCode = snapshot.countryCode || '';
  row.dataset.taskArticleSource = '';
  row.dataset.taskBriefingDownloadUrl = '';
  row.dataset.taskSummaryDownloadUrl = '';
  row.dataset.taskTitle = draftTitle;
  row.dataset.taskStatus = 'draft';
  row.dataset.taskSearch = `${draftTitle} ${snapshot.countryLabel} ${snapshot.countryModelLabel || ''} ${snapshot.desc} 草稿 未开始`.toLowerCase();
  row.dataset.taskCopyConfig = JSON.stringify({
    title: draftConfigTitle,
    country_code: snapshot.countryCode,
    country_label: snapshot.countryLabel,
    date_mode: snapshot.dateMode || 'days',
    days: snapshot.days || '',
    range_value: snapshot.rangeValue || '',
    range_note: snapshot.rangeNote || '',
    range_placeholder: Boolean(snapshot.rangePlaceholder),
    start_date: snapshot.rangeStartDate || '',
    end_date: snapshot.rangeEndDate || '',
    platforms: platformDisplay.names,
    default_platforms: snapshot.defaultPlatformNames || [],
    added_platforms: snapshot.addedPlatformNames || [],
    survey_api_url: apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '',
    survey_api_key: '',
    survey_api_model: snapshot.surveyApiModel || '',
    schedule_enabled: Boolean(snapshot.scheduleConfig && snapshot.scheduleConfig.enabled),
    schedule_frequency: snapshot.scheduleConfig?.frequency || '',
    schedule_time: snapshot.scheduleConfig?.time || '',
    schedule_email: snapshot.scheduleConfig?.email || '',
    task_notification_email: snapshot.taskNotificationEmail || '',
    email_notification_source: snapshot.emailNotificationSource || '',
    email_notify_success: Boolean(snapshot.emailNotificationConfig?.success),
    email_notify_failure: Boolean(snapshot.emailNotificationConfig?.failure),
    mapping_country_code: snapshot.countryCode,
    task_mapping_config: snapshot.taskMappingConfig || null,
    mapping_source: snapshot.mapping_source || (snapshot.taskMappingConfig ? 'uploaded' : 'default'),
    uploaded_mapping_filename: snapshot.uploaded_mapping_filename || '',
    mapping_updated_at: snapshot.mapping_updated_at || '',
  });
  const flagMarkup = snapshot.countryFlagCode
    ? `<img class="task-flag" src="https://flagcdn.com/w40/${escapeHtml(snapshot.countryFlagCode)}.png" alt="">`
    : '<span class="task-flag" style="background:#cfd7e3"></span>';
  const recentRangeLabel = snapshot.days ? (String(snapshot.days) === '1' ? '最近24小时' : ['最近', snapshot.days, '天'].join('')) : '';
  const rangeText = snapshot.rangePlaceholder
    ? t('pleaseSelectTimeRange')
    : snapshot.dateMode === 'range'
    ? `${snapshot.rangeStartDate || '-'} ~ ${snapshot.rangeEndDate || '-'}`
    : (snapshot.rangeValue || recentRangeLabel || '-');
  const rangeNote = snapshot.rangePlaceholder
    ? t('notStarted')
    : snapshot.dateMode === 'range'
    ? '自定义 · 未开始'
    : `${snapshot.rangeValue || recentRangeLabel || '时间范围'} · 未开始`;
  row.innerHTML = `
    <td>
      <div class="task-info">
        ${flagMarkup}
        <div>
          <div class="task-name-line">${escapeHtml(draftTitle)} <span class="task-badge gray" data-task-status-label="草稿">草稿</span></div>
          <div class="task-desc" data-task-desc${isDefaultTaskDescription(snapshot.desc) ? ' hidden' : ''}>${escapeHtml(snapshot.desc)}</div>
        </div>
      </div>
    </td>
    <td><div class="task-range"><span data-task-country-label data-task-country-raw="${escapeHtml(snapshot.countryLabel)}" data-task-model-label="${escapeHtml(snapshot.surveyApiModelLabel || '')}">${escapeHtml(snapshot.countryLabel)}</span><span data-task-range-value data-task-range-label="${escapeHtml(rangeText)}">${escapeHtml(rangeText)}</span><span class="task-muted" data-task-range-note data-task-range-label="${escapeHtml(rangeText)}" data-task-days-count="${escapeHtml(snapshot.days || '')}" data-task-range-status="未开始">${escapeHtml(rangeNote)}</span></div></td>
    <td>${platformDisplay.html}</td>
    <td><div class="task-progress"><div class="task-progress-line"><div class="task-bar orange"><span style="width:0%"></span></div><span>0%</span></div><span class="task-muted task-progress-note gray" data-task-progress-note="未开始">未开始</span></div></td>
    <td>-</td>
    <td><div class="task-actions"><button class="task-action-btn" type="button" title="查看任务" aria-label="查看任务" data-i18n-attr="title:viewTask;aria-label:viewTask"><svg viewBox="0 0 24 24"><path d="M2.5 12s3.5-6 9.5-6 9.5 6 9.5 6-3.5 6-9.5 6-9.5-6-9.5-6z"></path><circle cx="12" cy="12" r="2.5"></circle></svg></button><button class="task-action-btn task-delete-btn" type="button" data-delete-task-row title="删除任务" aria-label="删除任务" data-i18n-attr="title:deleteTask;aria-label:deleteTask"><svg viewBox="0 0 24 24"><path d="M4 7h16"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M6 7l1 14h10l1-14"></path><path d="M9 7V4h6v3"></path></svg></button></div></td>
  `;
  if (isNewDraftRow) tableBody.prepend(row);
  renderDefaultBrandLogos();
  applyTranslations(row);
  rebuildTaskGroups();
  refreshHomeTaskCounters();
  if (typeof window.refreshTaskTableView === 'function') {
    const revealRow = row.classList.contains('task-child-row') ? taskGroupRowForChild(row) : row;
    window.refreshTaskTableView({ revealRow: revealRow || row });
  }
  return row;
}

function taskRowRealId(row) {
  const directId = String(row?.dataset?.taskId || row?.dataset?.taskJobId || row?.dataset?.taskDeleteId || '').trim();
  return directId && !directId.startsWith('pending-') ? directId : '';
}

function taskRowConfigKey(row) {
  if (!(row instanceof HTMLElement)) return '';
  let copyConfig = {};
  try {
    copyConfig = JSON.parse(row.dataset.taskCopyConfig || '{}') || {};
  } catch (error) {
    copyConfig = {};
  }
  const title = String(row.dataset.taskTitle || row.querySelector('.task-name-line')?.childNodes?.[0]?.textContent || '').trim();
  const country = String(row.dataset.taskCountryCode || copyConfig.country_code || '').trim();
  const normalizePlatformForDedupe = (value) => {
    const normalized = String(value || '').trim().toLowerCase();
    const aliases = {
      rakuten: 'rakuten ichiba',
      'rakuten ichiba': 'rakuten ichiba',
      tts: 'tiktok shop',
      'tik tok shop': 'tiktok shop',
      'tiktok shop': 'tiktok shop',
      qoo10: 'qoo10',
      temu: 'temu',
      shein: 'shein',
      amazon: 'amazon japan',
      'amazon japan': 'amazon japan',
      instagram: 'instagram',
      ig: 'instagram',
    };
    return aliases[normalized] || normalized;
  };
  const platforms = Array.isArray(copyConfig.platforms)
    ? copyConfig.platforms.map(normalizePlatformForDedupe).filter(Boolean).sort().join('|')
    : '';
  const range = [
    String(copyConfig.date_mode || '').trim(),
    String(copyConfig.days || '').trim(),
    String(copyConfig.start_date || '').trim(),
    String(copyConfig.end_date || '').trim(),
  ].join('|');
  return title && country && (platforms || range) ? `config:${country}:${title.toLowerCase()}:${platforms}:${range}` : '';
}

function taskRowDedupeKey(row) {
  if (!(row instanceof HTMLElement)) return '';
  const realId = taskRowRealId(row);
  if (realId) return `id:${realId}`;
  const configKey = taskRowConfigKey(row);
  if (configKey) return configKey;
  const title = String(row.dataset.taskTitle || row.querySelector('.task-name-line')?.childNodes?.[0]?.textContent || '').trim();
  const country = String(row.dataset.taskCountryCode || '').trim();
  const created = String(row.children?.[4]?.textContent || '').trim();
  return title && country && created && created !== '-' ? `fallback:${country}:${title}:${created}` : '';
}

function removeMatchingDraftRowsForSnapshot(snapshot, submittedDraftTaskId = activeDraftTaskId) {
  document.querySelectorAll('[data-task-table-row][data-task-delete-kind="draft"]').forEach((row) => {
    if (!(row instanceof HTMLElement)) return;
    const rowDraftId = String(row.dataset.taskDeleteId || '').trim();
    const targetDraftId = String(submittedDraftTaskId || '').trim();
    const sameId = targetDraftId && rowDraftId === targetDraftId;
    if (sameId) row.remove();
  });
}

function taskRowPriority(row) {
  if (!(row instanceof HTMLElement)) return 0;
  let score = 0;
  if (row.dataset.taskDeleteKind === 'output') score += 100;
  if (row.dataset.taskDeleteKind === 'job') score += 80;
  if (row.dataset.taskStatus === 'completed') score += 40;
  if (row.dataset.taskStatus === 'running') score += 30;
  if (row.dataset.taskBriefingDownloadUrl || row.dataset.taskSummaryDownloadUrl || row.querySelector('[data-download-task-row]')) score += 20;
  if (row.querySelector('[data-copy-task-row]')) score += 5;
  if (row.querySelector('[data-delete-task-row]')) score += 5;
  return score;
}

function dedupeTaskTableRows() {
  const seen = new Map();
  Array.from(document.querySelectorAll('[data-task-table-row]')).forEach((row) => {
    if (!(row instanceof HTMLElement) || row.classList.contains('task-child-row')) return;
    if (row.dataset.taskDeleteKind === 'draft') return;
    const key = taskRowDedupeKey(row);
    if (!key) return;
    const existing = seen.get(key);
    if (!existing) {
      seen.set(key, row);
      return;
    }
    const keep = taskRowPriority(row) > taskRowPriority(existing) ? row : existing;
    const remove = keep === row ? existing : row;
    seen.set(key, keep);
    remove.remove();
  });
  // 提交中的临时行没有真实 ID：同配置的真实任务一出现就去掉临时行，真实任务之间绝不合并。
  const realRowConfigKeys = new Set();
  seen.forEach((row) => {
    if (taskRowRealId(row)) realRowConfigKeys.add(taskRowConfigKey(row));
  });
  seen.forEach((row) => {
    if (!taskRowRealId(row) && realRowConfigKeys.has(taskRowConfigKey(row))) row.remove();
  });
}

function refreshHomeTaskCounters() {
  dedupeTaskTableRows();
  syncExpandedTaskGroupsFromDom();
  const rows = Array.from(document.querySelectorAll('[data-task-table-row]'))
    .filter((row) => !(row instanceof HTMLElement) || row.dataset.taskDeleting !== '1');
  const counts = rows.reduce((memo, row) => {
    const statusText = row.querySelector('.task-badge')?.textContent?.trim() || '';
    row.dataset.taskStatus = normalizeTaskStatus(statusText);
    memo.all += 1;
    if (row.dataset.taskStatus === 'running') memo.running += 1;
    if (row.dataset.taskStatus === 'completed') memo.completed += 1;
    if (row.dataset.taskStatus === 'failed') memo.failed += 1;
    if (row.dataset.taskStatus === 'draft') memo.draft += 1;
    return memo;
  }, { all: 0, running: 0, completed: 0, failed: 0, draft: 0 });
  const pendingCount = counts.failed + counts.draft;
  const runningStat = document.querySelector('[data-task-stat-value="running"]');
  const completedStat = document.querySelector('[data-task-stat-value="completed"]');
  const pendingStat = document.querySelector('[data-task-stat-value="pending"]');
  const totalArticlesStat = document.querySelector('[data-task-stat-value="total-articles"]');
  if (runningStat) runningStat.textContent = String(counts.running);
  if (completedStat) completedStat.textContent = String(counts.completed);
  if (pendingStat) pendingStat.textContent = String(pendingCount);
  // 待处理 = drafts + failed tasks; say both so the number matches the tabs below.
  const pendingNote = document.querySelector('[data-task-stat-pending-note]');
  if (pendingNote instanceof HTMLElement) {
    pendingNote.dataset.draftCount = String(counts.draft);
    pendingNote.dataset.failedCount = String(counts.failed);
    pendingNote.textContent = t('pendingTasksBreakdown', { drafts: counts.draft, failed: counts.failed });
  }
  if (totalArticlesStat) {
    const serverTotalArticles = Number.parseInt(totalArticlesStat.dataset.serverTotal || '', 10);
    const rowTotalArticles = rows.reduce((sum, row) => {
      const value = Number.parseInt(row.dataset.taskArticleCount || '0', 10);
      return sum + (Number.isFinite(value) && value > 0 ? value : 0);
    }, 0);
    const totalArticles = Number.isFinite(serverTotalArticles) && serverTotalArticles > 0
      ? serverTotalArticles
      : rowTotalArticles;
    totalArticlesStat.textContent = String(totalArticles);
  }
  document.querySelectorAll('.task-tab .task-count').forEach((node, index) => {
    const values = [counts.all, counts.running, counts.completed, counts.failed, counts.draft];
    node.textContent = String(values[index] ?? 0);
  });
  const totalNode = document.getElementById('task-table-total');
  if (totalNode) {
    totalNode.dataset.i18n = 'taskTotal';
    totalNode.dataset.i18nVars = JSON.stringify({ count: counts.all });
    totalNode.dataset.taskCountTotal = String(counts.all);
    totalNode.textContent = formatTaskTotal(counts.all);
  }
  syncTaskEmptyState();
  translateTaskRuntimeText();
}

function normalizeTaskStatus(statusText = '') {
  const normalizedStatus = String(statusText || '').trim();
  const lowerStatus = normalizedStatus.toLowerCase();
  if (['已停止', 'stopped', 'cancelled', 'canceled'].includes(lowerStatus)) return 'cancelled';
  if (normalizedStatus.includes('失败') || lowerStatus.includes('failed')) return 'failed';
  if (normalizedStatus.includes('完成') || lowerStatus.includes('completed')) return 'completed';
  if (normalizedStatus.includes('抓取中') || normalizedStatus.includes('运行') || lowerStatus.includes('running')) return 'running';
  if (normalizedStatus.includes('草稿') || lowerStatus.includes('draft')) return 'draft';
  return 'draft';
}

const expandedTaskGroups = new Set();

function captureExpandedTaskGroups() {
  syncExpandedTaskGroupsFromDom();
  return new Set(expandedTaskGroups);
}

function restoreExpandedTaskGroups(groupKeys) {
  if (!(groupKeys instanceof Set)) return;
  groupKeys.forEach((groupKey) => {
    if (groupKey) expandedTaskGroups.add(groupKey);
  });
}

function applyExpandedTaskGroupVisibility(groupKeys = expandedTaskGroups) {
  if (!(groupKeys instanceof Set)) return;
  const tableBody = getTaskTableBody();
  if (!tableBody) return;
  groupKeys.forEach((groupKey) => {
    if (!groupKey) return;
    const groupRow = Array.from(tableBody.querySelectorAll('[data-task-group-row]'))
      .find((item) => item.dataset.taskGroupKey === groupKey);
    if (!(groupRow instanceof HTMLElement)) return;
    groupRow.classList.add('is-expanded');
    const groupInfo = groupRow.querySelector('.task-info.is-group');
    if (groupInfo) groupInfo.setAttribute('aria-expanded', 'true');
    tableBody.querySelectorAll('[data-task-table-row].task-child-row').forEach((child) => {
      if (!(child instanceof HTMLElement) || child.dataset.taskGroupKey !== groupKey) return;
      child.hidden = groupRow.hidden;
    });
  });
}

function syncExpandedTaskGroupsFromDom() {
  const tableBody = getTaskTableBody();
  if (!tableBody) return;
  tableBody.querySelectorAll('[data-task-group-row]').forEach((row) => {
    const groupKey = row.dataset.taskGroupKey || '';
    if (!groupKey) return;
    if (row.classList.contains('is-expanded')) expandedTaskGroups.add(groupKey);
    else expandedTaskGroups.delete(groupKey);
  });
}

function taskGroupKeyForRow(row) {
  if (!(row instanceof HTMLElement)) return '';
  return String(row.dataset.taskTitle || row.querySelector('.task-name-line')?.childNodes?.[0]?.textContent || '').trim();
}

function taskGroupTitleForKey(groupRows) {
  const firstRow = Array.isArray(groupRows) ? groupRows[0] : null;
  return String(firstRow?.dataset?.taskTitle || firstRow?.querySelector?.('.task-name-line')?.childNodes?.[0]?.textContent || '').trim();
}

function badgeKindForTaskStatus(status) {
  if (status === 'completed') return 'green';
  if (status === 'running') return 'blue';
  if (status === 'failed') return 'red';
  return 'gray';
}

function aggregateTaskGroupStatus(groupRows) {
  const statuses = groupRows.map((row) => row.dataset.taskStatus || normalizeTaskStatus(row.querySelector('.task-badge')?.textContent || ''));
  if (statuses.length && statuses.every((status) => status === 'completed')) return { status: 'completed', label: '已完成' };
  if (statuses.some((status) => status === 'running')) return { status: 'running', label: '执行中' };
  if (statuses.some((status) => status === 'failed')) return { status: 'failed', label: '有失败任务' };
  if (statuses.some((status) => status === 'completed')) return { status: 'draft', label: '部分完成' };
  return { status: 'draft', label: '草稿' };
}

function taskDisplayRows() {
  const tableBody = getTaskTableBody();
  if (!tableBody) return [];
  return Array.from(tableBody.querySelectorAll('[data-task-group-row], [data-task-table-row]:not(.task-child-row)'))
    .filter((row) => !(row instanceof HTMLElement) || row.dataset.taskDeleting !== '1');
}

function taskSortTimestamp(row) {
  if (!(row instanceof HTMLElement)) return 0;
  const direct = Number.parseFloat(row.dataset.taskSortTs || '');
  if (Number.isFinite(direct) && direct > 0) return direct;
  const idText = String(row.dataset.taskId || row.dataset.taskJobId || row.dataset.taskDeleteId || '');
  const idMatch = idText.match(/(?:draft|copy|pending)-(\d{10,})/);
  if (idMatch) return Number.parseFloat(idMatch[1]);
  const createdText = String(row.children?.[4]?.textContent || '').trim();
  const parsed = Date.parse(createdText.replace(/-/g, '/'));
  return Number.isFinite(parsed) ? parsed : 0;
}

function sortTaskTableRowsByCreatedAt() {
  const tableBody = getTaskTableBody();
  if (!tableBody) return;
  const rows = Array.from(tableBody.querySelectorAll('[data-task-table-row]'))
    .filter((row) => row instanceof HTMLElement && !row.classList.contains('task-child-row') && row.dataset.taskDeleting !== '1')
    .map((row, index) => ({ row, index, ts: taskSortTimestamp(row) }))
    .sort((a, b) => (b.ts - a.ts) || (a.index - b.index));
  const emptyRow = tableBody.querySelector('[data-task-empty-state]');
  rows.forEach((item) => tableBody.appendChild(item.row));
  if (emptyRow) tableBody.appendChild(emptyRow);
}

function taskGroupAnchorTimestamp(groupRows) {
  const timestamps = (Array.isArray(groupRows) ? groupRows : [])
    .map((row) => taskSortTimestamp(row))
    .filter((value) => Number.isFinite(value) && value > 0);
  if (!timestamps.length) return 0;
  return Math.min(...timestamps);
}

function sortTaskGroupRowsNewestFirst(groupRows) {
  return (Array.isArray(groupRows) ? groupRows : [])
    .map((row, index) => ({ row, index, ts: taskSortTimestamp(row) }))
    .sort((a, b) => (b.ts - a.ts) || (a.index - b.index))
    .map((item) => item.row);
}

function taskGroupRowForChild(row) {
  const groupKey = row?.dataset?.taskGroupKey || '';
  let previous = row?.previousElementSibling || null;
  while (previous) {
    if (previous.matches?.('[data-task-group-row]') && (!groupKey || previous.dataset.taskGroupKey === groupKey)) return previous;
    previous = previous.previousElementSibling;
  }
  return groupKey
    ? Array.from((getTaskTableBody() || document).querySelectorAll('[data-task-group-row]')).find((item) => item.dataset.taskGroupKey === groupKey) || null
    : null;
}

function isTaskGroupExpandedForRow(row, groupKey) {
  if (groupKey && expandedTaskGroups.has(groupKey)) return true;
  const groupRow = taskGroupRowForChild(row);
  if (groupRow?.classList?.contains('is-expanded')) return true;
  if (groupKey) {
    const tableBody = getTaskTableBody();
    return Array.from(tableBody?.querySelectorAll('[data-task-table-row].task-child-row') || [])
      .some((child) => child instanceof HTMLElement && child.dataset.taskGroupKey === groupKey && child.hidden === false);
  }
  return false;
}

// 2026-12-16 第三轮：表头点了真能排序（原来每列都挂着「↕」却点不动）。默认按创建时间新→旧；一组任务按组整体排
let taskTableSort = { key: 'created', dir: 'desc' };
const TABLE_SORT_TEXT_COLLATOR = new Intl.Collator(['zh-Hans-CN', 'en'], { numeric: true, sensitivity: 'base' });

function taskUnitSortValue(unit, key) {
  const rows = unit.kind === 'group' ? (unit.groupRows || []) : [unit.row];
  const lead = rows[0];
  if (!(lead instanceof HTMLElement)) return '';
  if (key === 'title') return String(lead.dataset.taskTitle || '').trim();
  if (key === 'scope') {
    const country = String(lead.querySelector('[data-task-country-label]')?.textContent || '').trim();
    const range = String(lead.querySelector('[data-task-range-value]')?.textContent || '').trim();
    return `${country} ${range}`;
  }
  if (key === 'brands') return Number.parseInt(lead.querySelector('[data-task-brand-count]')?.dataset.taskBrandCount || '0', 10) || 0;
  if (key === 'progress') {
    const values = rows.map((row) => parseProgressValue(row.querySelector('.task-progress-line > span')?.textContent || '0'));
    return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : 0;
  }
  return Number(unit.ts) || 0;
}

function compareTableSortValues(a, b) {
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  // 和 Excel 的中文排序一样：英文、数字开头的在前，中文按拼音排在后（中文排序规则默认把英文放到最后）
  const textA = String(a).trim();
  const textB = String(b).trim();
  const rankA = /^[\x00-\x7f]/.test(textA) ? 0 : 1;
  const rankB = /^[\x00-\x7f]/.test(textB) ? 0 : 1;
  if (rankA !== rankB) return rankA - rankB;
  return TABLE_SORT_TEXT_COLLATOR.compare(textA, textB);
}

function compareTaskDisplayUnits(a, b) {
  const { key, dir } = taskTableSort;
  const diff = compareTableSortValues(taskUnitSortValue(a, key), taskUnitSortValue(b, key));
  if (diff) return dir === 'asc' ? diff : -diff;
  return (b.ts - a.ts) || (a.index - b.index);
}

// 表头的排序状态：当前列显示 ↑/↓，其他可排序的列显示浅灰 ↕
function syncTableSortHeaders(headers, activeKey, dir, keyAttr) {
  headers.forEach((th) => {
    const isActive = th.getAttribute(keyAttr) === activeKey;
    th.setAttribute('aria-sort', isActive ? (dir === 'asc' ? 'ascending' : 'descending') : 'none');
    th.classList.toggle('is-sorted', isActive);
    const icon = th.querySelector('.th-sort-icon');
    if (icon) icon.textContent = isActive ? (dir === 'asc' ? '↑' : '↓') : '↕';
  });
}

// 数字和时间第一次点先从大到小，文字先从 A 到 Z
function nextTableSort(current, key, descFirstKeys) {
  if (current && current.key === key) return { key, dir: current.dir === 'asc' ? 'desc' : 'asc' };
  return { key, dir: descFirstKeys.includes(key) ? 'desc' : 'asc' };
}

function initializeTaskTableSorting() {
  const headers = Array.from(document.querySelectorAll('.task-table thead th[data-sort-key]'));
  if (!headers.length) return;
  syncTableSortHeaders(headers, taskTableSort.key, taskTableSort.dir, 'data-sort-key');
  headers.forEach((th) => {
    th.querySelector('.th-sort-btn')?.addEventListener('click', () => {
      taskTableSort = nextTableSort(taskTableSort, th.dataset.sortKey || 'created', ['created', 'brands', 'progress']);
      syncTableSortHeaders(headers, taskTableSort.key, taskTableSort.dir, 'data-sort-key');
      if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView();
    });
  });
}

function rebuildTaskGroups() {
  const tableBody = getTaskTableBody();
  if (!tableBody) return;
  dedupeTaskTableRows();
  tableBody.querySelectorAll('[data-task-group-row]').forEach((row) => row.remove());
  sortTaskTableRowsByCreatedAt();
  const rows = Array.from(tableBody.querySelectorAll('[data-task-table-row]'))
    .filter((row) => !(row instanceof HTMLElement) || row.dataset.taskDeleting !== '1');
  rows.forEach((row) => {
    row.classList.remove('task-child-row');
    row.removeAttribute('data-task-group-key');
    row.hidden = false;
  });
  const groups = new Map();
  const rowGroupKeys = new Map();
  rows.forEach((row) => {
    const title = String(row.dataset.taskTitle || row.querySelector('.task-name-line')?.childNodes?.[0]?.textContent || '').trim();
    const groupKey = taskGroupKeyForRow(row);
    if (!title || !groupKey) return;
    row.dataset.taskTitle = title;
    rowGroupKeys.set(row, groupKey);
    if (!groups.has(groupKey)) groups.set(groupKey, []);
    groups.get(groupKey).push(row);
  });
  const groupedTaskKeys = new Set();
  groups.forEach((groupRows, groupKey) => {
    if (groupRows.length >= 2) groupedTaskKeys.add(groupKey);
  });
  const displayUnits = [];
  const handledGroups = new Set();
  rows.forEach((row, index) => {
    const groupKey = rowGroupKeys.get(row) || '';
    if (groupedTaskKeys.has(groupKey)) {
      if (handledGroups.has(groupKey)) return;
      const groupRows = sortTaskGroupRowsNewestFirst(groups.get(groupKey) || []);
      displayUnits.push({
        kind: 'group',
        groupKey,
        groupRows,
        ts: taskGroupAnchorTimestamp(groupRows),
        index,
      });
      handledGroups.add(groupKey);
      return;
    }
    displayUnits.push({
      kind: 'row',
      row,
      ts: taskSortTimestamp(row),
      index,
    });
  });
  displayUnits
    .sort(compareTaskDisplayUnits)
    .forEach((unit) => {
      if (unit.kind === 'row' && unit.row instanceof HTMLElement) tableBody.appendChild(unit.row);
      if (unit.kind === 'group' && Array.isArray(unit.groupRows)) {
        unit.groupRows.forEach((row) => tableBody.appendChild(row));
      }
    });
  const emptyRow = tableBody.querySelector('[data-task-empty-state]');
  if (emptyRow) tableBody.appendChild(emptyRow);
  groupedTaskKeys.forEach((groupKey) => {
    const groupRows = sortTaskGroupRowsNewestFirst(groups.get(groupKey) || []);
    if (groupRows.length < 2) return;
    const title = taskGroupTitleForKey(groupRows);
    if (!title) return;
    const isExpanded = expandedTaskGroups.has(groupKey);
    const statusView = aggregateTaskGroupStatus(groupRows);
    const parentRow = groupRows[0].cloneNode(true);
    // 2026-12-16 第三轮：一组任务一直按最早那次的创建时间排位，这一格也写最早那次的时间，
    // 和表头「创建时间 ↓」的顺序对得上（原来显示最新那次，看起来像乱序）；每次运行的时间展开后能看到
    const firstCreatedRow = groupRows.filter((row) => taskSortTimestamp(row) > 0).pop();
    if (firstCreatedRow && firstCreatedRow !== groupRows[0] && parentRow.children[4] && firstCreatedRow.children[4]) {
      parentRow.children[4].innerHTML = firstCreatedRow.children[4].innerHTML;
      parentRow.dataset.taskSortTs = String(taskSortTimestamp(firstCreatedRow));
    }
    parentRow.removeAttribute('data-task-table-row');
    delete parentRow.dataset.taskId;
    parentRow.dataset.taskGroupRow = '';
    parentRow.dataset.taskGroupKey = groupKey;
    parentRow.dataset.taskTitle = title;
    parentRow.dataset.taskStatus = statusView.status;
    parentRow.dataset.taskSearch = groupRows.map((row) => row.dataset.taskSearch || row.textContent || '').join(' ').toLowerCase();
    parentRow.classList.add('task-group-row');
    parentRow.classList.toggle('is-expanded', isExpanded);
    delete parentRow.dataset.taskDeleteKind;
    delete parentRow.dataset.taskDeleteId;
    delete parentRow.dataset.taskJobId;
    const groupProgressValues = groupRows.map((row) => {
      const value = parseProgressValue(row.querySelector('.task-progress-line > span')?.textContent || '0');
      return Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
    });
    const groupProgress = groupProgressValues.length
      ? Math.floor(groupProgressValues.reduce((sum, value) => sum + value, 0) / groupProgressValues.length)
      : 0;
    const groupSummary = `共${groupRows.length}个任务`;
    const infoCell = parentRow.querySelector('td:first-child');
    if (infoCell) {
      infoCell.innerHTML = `
        <div class="task-info is-group" role="button" tabindex="0" aria-expanded="${isExpanded ? 'true' : 'false'}">
          <span class="task-group-toggle" aria-hidden="true">▶</span>
          <div>
            <div class="task-name-line">${escapeHtml(title)} <span class="task-count-badge" data-task-group-count="${groupRows.length}">${groupRows.length}个任务</span> <span class="task-badge ${badgeKindForTaskStatus(statusView.status)}" data-task-status-label="${escapeHtml(statusView.label)}">${escapeHtml(statusView.label)}</span></div>
            <div class="task-desc" data-task-count-summary="${groupRows.length}">${escapeHtml(groupSummary)}</div>
          </div>
        </div>
      `;
    }
    // 2026-12-15：分组行的「监测范围」「平台与品牌」「创建时间」沿用组里最新一次任务（parentRow 就是它的副本），不再清空成一片空白
    const progressCell = parentRow.children[3];
    if (progressCell) {
      progressCell.innerHTML = `<div class="task-progress"><div class="task-progress-line"><div class="task-bar ${taskProgressBarColor(groupProgress, statusView.label)}"><span style="width:${groupProgress}%"></span></div><span>${groupProgress}%</span></div><span class="task-muted task-progress-note gray" data-task-progress-note="${escapeHtml(statusView.label)}">${escapeHtml(statusView.label)}</span></div>`;
    }
    const actionsCell = parentRow.children[5];
    if (actionsCell) actionsCell.innerHTML = '';
    groupRows[0].before(parentRow);
    let insertAfter = parentRow;
    groupRows.forEach((row) => {
      row.classList.add('task-child-row');
      row.dataset.taskGroupKey = groupKey;
      row.hidden = true;
      insertAfter.after(row);
      insertAfter = row;
    });
  });
  translateTaskRuntimeText(tableBody);
}

function taskProgressBarColor(percent, statusText = '') {
  const normalizedStatus = String(statusText || '');
  const lowerStatus = normalizedStatus.toLowerCase();
  if (normalizedStatus.includes('失败') || lowerStatus.includes('failed')) return 'red';
  if (normalizedStatus.includes('完成') || lowerStatus.includes('completed') || Number(percent) >= 100) return 'green';
  return parseProgressValue(percent) >= 50 ? 'blue' : 'orange';
}

function parseProgressValue(value) {
  const parsed = Number.parseFloat(String(value ?? '').replace('%', ''));
  if (!Number.isFinite(parsed)) return 0;
  return Math.max(0, Math.min(100, parsed));
}

// 2026-12-15 第二轮：进度统一写整数百分比（不再 94%、100%、100.00% 混用）；向下取整，没跑完不会显示 100%
function formatProgressValue(value) {
  const safe = parseProgressValue(value);
  return String(Math.floor(safe));
}

const taskProgressAnimations = new Map();

function animateProgressElements(key, fill, percentNode, targetPercent, onFrame) {
  const safeTarget = parseProgressValue(targetPercent);
  const existingText = percentNode?.textContent || fill?.style.width || '0';
  const current = parseProgressValue(existingText);
  if (safeTarget < current - 0.001) {
    if (fill) fill.style.width = `${current}%`;
    if (percentNode) setNodeTextIfChanged(percentNode, `${formatProgressValue(current)}%`);
    if (typeof onFrame === 'function') onFrame(current);
    return;
  }
  if (safeTarget <= current + 0.001) {
    if (fill) fill.style.width = `${safeTarget}%`;
    if (percentNode) setNodeTextIfChanged(percentNode, `${formatProgressValue(safeTarget)}%`);
    if (typeof onFrame === 'function') onFrame(safeTarget);
    return;
  }

  const oldAnimation = taskProgressAnimations.get(key);
  if (oldAnimation) window.cancelAnimationFrame(oldAnimation.frame);

  const start = current;
  const diff = safeTarget - start;
  const duration = safeTarget >= 100
    ? 1200
    : Math.max(700, Math.min(2200, diff * 420));
  const startedAt = performance.now();

  const tick = (now) => {
    const ratio = Math.min(1, (now - startedAt) / duration);
    const next = Math.min(safeTarget, start + diff * ratio);
    const rounded = Math.min(safeTarget, Math.floor(next * 100) / 100);
    if (fill) fill.style.width = `${rounded}%`;
    if (percentNode) setNodeTextIfChanged(percentNode, `${formatProgressValue(rounded)}%`);
    if (typeof onFrame === 'function') onFrame(rounded);
    if (ratio < 1 && rounded < safeTarget) {
      const animation = taskProgressAnimations.get(key);
      if (animation) animation.frame = window.requestAnimationFrame(tick);
    } else {
      if (fill) fill.style.width = `${safeTarget}%`;
      if (percentNode) setNodeTextIfChanged(percentNode, `${formatProgressValue(safeTarget)}%`);
      if (typeof onFrame === 'function') onFrame(safeTarget);
      taskProgressAnimations.delete(key);
    }
  };

  taskProgressAnimations.set(key, { frame: window.requestAnimationFrame(tick) });
}

function applyTaskProgressBarColor(row) {
  if (!row) return;
  const progressText = row.querySelector('.task-progress-line > span')?.textContent || '0%';
  const percent = parseProgressValue(progressText);
  const statusText = row.querySelector('.task-badge')?.textContent?.trim() || '';
  const color = taskProgressBarColor(percent, statusText);
  const bar = row.querySelector('.task-bar');
  if (bar) bar.className = `task-bar ${color}`;
  const note = row.querySelector('.task-progress-note');
  if (note) {
    note.className = 'task-muted task-progress-note gray';
  }
}

function applyAllTaskProgressBarColors() {
  document.querySelectorAll('[data-task-table-row]').forEach((row) => applyTaskProgressBarColor(row));
}

function setNodeTextIfChanged(node, value) {
  if (!node) return false;
  const nextValue = String(value ?? '');
  if (node.textContent === nextValue) return false;
  node.textContent = nextValue;
  return true;
}

function setDatasetIfChanged(element, key, value) {
  if (!element || !key) return false;
  const nextValue = String(value ?? '');
  if (element.dataset[key] === nextValue) return false;
  element.dataset[key] = nextValue;
  return true;
}

function ensureTaskDownloadAction(row) {
  if (!(row instanceof HTMLElement)) return;
  if (row.querySelector('[data-download-task-row]')) return;
  const actions = row.querySelector('.task-actions');
  const copyButton = actions?.querySelector('[data-copy-task-row]');
  const deleteButton = actions?.querySelector('[data-delete-task-row]');
  if (!(actions instanceof HTMLElement)) return;
  const downloadButton = document.createElement('button');
  downloadButton.className = 'task-action-btn';
  downloadButton.type = 'button';
  downloadButton.setAttribute('data-download-task-row', '');
  downloadButton.setAttribute('title', '下载任务结果');
  downloadButton.setAttribute('aria-label', '下载任务结果');
  downloadButton.setAttribute('data-i18n-attr', 'title:downloadTaskResults;aria-label:downloadTaskResults');
  downloadButton.innerHTML = '<svg viewBox="0 0 24 24"><path d="M12 3v12"></path><path d="m7 10 5 5 5-5"></path><path d="M5 21h14"></path></svg>';
  actions.insertBefore(downloadButton, copyButton || deleteButton || null);
  applyTranslations(downloadButton);
}

function removeTaskDownloadAction(row) {
  if (!(row instanceof HTMLElement)) return;
  row.querySelectorAll('[data-download-task-row]').forEach((button) => button.remove());
}

function removeTaskDeleteAction(row) {
  if (!(row instanceof HTMLElement) || row.matches('[data-result-library-row]')) return;
  row.querySelectorAll('[data-delete-task-row]').forEach((button) => button.remove());
}

function syncActiveTaskRow(jobId, payload, percent, progressLabel) {
  const job = activeCrawlerJobs.get(String(jobId));
  const row = ensureActiveTaskRow(jobId, job?.snapshot);
  if (!row) return;
  const key = String(jobId);
  const incomingVersion = Number.parseInt(String(payload?.state_version ?? payload?.progress_version ?? '0'), 10) || 0;
  const lastVersion = taskLastAppliedVersions.get(key) || 0;
  if (incomingVersion > 0 && incomingVersion < lastVersion) return;
  const rowDownloadsReady = Boolean(String(row.dataset.taskBriefingDownloadUrl || '').trim())
    && Boolean(String(row.dataset.taskSummaryDownloadUrl || '').trim());
  const rowProgress = parseProgressValue(row.querySelector('.task-progress-line > span')?.textContent || '0');
  if (finalizedCrawlerJobs.has(key) || (row.dataset.taskStatus === 'completed' && rowDownloadsReady && rowProgress >= 100)) {
    finalizedCrawlerJobs.add(key);
    const incomingComplete = payload?.status === 'completed'
      && Boolean(payload?.final_outputs_ready || payload?.exports_deferred || payload?.empty_selection)
      && parseProgressValue(percent) >= 100;
    if (!incomingComplete) return;
  }
  if (incomingVersion > 0) taskLastAppliedVersions.set(key, incomingVersion);
  const view = taskStatusView(payload, percent);
  const previousStatus = row.dataset.taskStatus || '';
  const articleCount = Number.parseInt(payload.article_count || '0', 10);
  const articleCountChanged = Number.isFinite(articleCount) && articleCount >= 0
    ? setDatasetIfChanged(row, 'taskArticleCount', String(articleCount))
    : false;
  const badge = row.querySelector('.task-badge');
  if (badge) {
    const badgeClassName = `task-badge ${view.badge}`;
    if (badge.className !== badgeClassName) badge.className = badgeClassName;
    setDatasetIfChanged(badge, 'taskStatusLabel', view.label);
    setNodeTextIfChanged(badge, view.label);
  }
  const bar = row.querySelector('.task-bar');
  const percentNode = row.querySelector('.task-progress-line > span');
  if (bar) {
    const currentRowPercent = parseProgressValue(percentNode?.textContent || '0');
    const safePercent = Math.max(currentRowPercent, parseProgressValue(percent));
    const barClassName = `task-bar ${taskProgressBarColor(safePercent, view.label)}`;
    if (bar.className !== barClassName) bar.className = barClassName;
    const fill = bar.querySelector('span');
    animateProgressElements(`task-row-${jobId}`, fill, percentNode, safePercent);
  }
  const note = row.querySelector('.task-progress-note');
  if (note) {
    const noteClassName = 'task-muted task-progress-note gray';
    if (note.className !== noteClassName) note.className = noteClassName;
    setDatasetIfChanged(note, 'taskProgressNote', view.note);
    setNodeTextIfChanged(note, view.note);
  }
  setDatasetIfChanged(row, 'taskArticleSource', payload.article_source || row.dataset.taskArticleSource || '');
  setDatasetIfChanged(row, 'taskCountryCode', payload.country_code || row.dataset.taskCountryCode || currentCountryCode);
  setDatasetIfChanged(row, 'taskBriefingDownloadUrl', payload.briefing_download_url || row.dataset.taskBriefingDownloadUrl || '');
  setDatasetIfChanged(row, 'taskSummaryDownloadUrl', payload.summary_excel_download_url || row.dataset.taskSummaryDownloadUrl || '');
  const countryLabelNode = row.querySelector('[data-task-country-label]');
  if (countryLabelNode && payload.ai_model_label) {
    const rawCountry = countryLabelNode.getAttribute('data-task-country-raw') || countryLabelNode.textContent.replace(/（[^）]*）$/u, '');
    countryLabelNode.setAttribute('data-task-model-label', payload.ai_model_label);
    countryLabelNode.textContent = translateCountryLabel(rawCountry);
    syncTaskModelLine(countryLabelNode);
  }
  if (payload.execution_info && typeof payload.execution_info === 'object') {
    setDatasetIfChanged(row, 'taskExecutionInfo', JSON.stringify(payload.execution_info));
  }
  setDatasetIfChanged(row, 'taskSearch', `${row.textContent || ''} ${view.label}`.toLowerCase());
  setDatasetIfChanged(row, 'taskStatus', normalizeTaskStatus(view.label));
  const downloadsReady = Boolean(String(payload.briefing_download_url || row.dataset.taskBriefingDownloadUrl || '').trim())
    && Boolean(String(payload.summary_excel_download_url || row.dataset.taskSummaryDownloadUrl || '').trim());
  if (view.label === '已完成' && Number(percent) >= 100 && downloadsReady) {
    finalizedCrawlerJobs.add(key);
    ensureTaskDownloadAction(row);
    removeTaskDeleteAction(row);
  } else {
    removeTaskDownloadAction(row);
  }
  translateTaskRuntimeText(row);
  if (previousStatus !== row.dataset.taskStatus || articleCountChanged) {
    refreshHomeTaskCounters();
  }
}

function registerActiveCrawlerJob(jobId, snapshot = createActiveTaskSnapshot()) {
  if (!jobId) return null;
  const key = String(jobId);
  if (deletedCrawlerJobIds.has(key)) return null;
  const job = activeCrawlerJobs.get(key) || {};
  job.jobId = key;
  job.snapshot = job.snapshot || snapshot;
  job.row = ensureActiveTaskRow(key, job.snapshot);
  activeCrawlerJobs.set(key, job);
  return job;
}

function createPendingCrawlerTaskRow(snapshot = createActiveTaskSnapshot()) {
  const tempJobId = `pending-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  deletedCrawlerJobIds.delete(tempJobId);
  const row = ensureActiveTaskRow(tempJobId, snapshot);
  activeCrawlerJobs.set(tempJobId, { jobId: tempJobId, snapshot, row, pending: true });
  currentRunningJobId = tempJobId;
  return { tempJobId, snapshot, row };
}

function bindPendingCrawlerTaskRow(pendingTask, jobId) {
  if (!pendingTask || !pendingTask.row || !jobId) return registerActiveCrawlerJob(jobId);
  const key = String(jobId);
  if (deletedCrawlerJobIds.has(String(pendingTask.tempJobId || '')) || deletedCrawlerJobIds.has(key)) {
    deletedCrawlerJobIds.add(key);
    const formData = new FormData();
    formData.append('kind', 'job');
    formData.append('id', key);
    fetch('/api/tasks/delete', { method: 'POST', body: formData }).catch(() => {});
    return null;
  }
  const row = pendingTask.row;
  if (!row.isConnected) {
    deletedCrawlerJobIds.add(key);
    const formData = new FormData();
    formData.append('kind', 'job');
    formData.append('id', key);
    fetch('/api/tasks/delete', { method: 'POST', body: formData }).catch(() => {});
    return null;
  }
  activeCrawlerJobs.delete(String(pendingTask.tempJobId || ''));
  row.dataset.taskJobId = key;
  row.dataset.taskDeleteKind = 'job';
  row.dataset.taskDeleteId = key;
  if (currentRunningJobId === String(pendingTask.tempJobId || '')) currentRunningJobId = key;
  if (isRunningTaskModuleActive()) setRunningTaskUrl(key, 'running');
  const job = {
    jobId: key,
    snapshot: pendingTask.snapshot || createActiveTaskSnapshot(),
    row,
  };
  activeCrawlerJobs.set(key, job);
  return job;
}

// 开始抓取前给一个耗时参考：本机记下同一国家、同样天数的任务实际跑了多久
const CRAWL_TIMES_KEY = 'gxCrawlTimes';
function readCrawlTimes() {
  try {
    const data = JSON.parse(window.localStorage.getItem(CRAWL_TIMES_KEY) || '{}');
    return { pending: data.pending || {}, done: Array.isArray(data.done) ? data.done : [] };
  } catch (error) { return { pending: {}, done: [] }; }
}
function writeCrawlTimes(data) {
  try { window.localStorage.setItem(CRAWL_TIMES_KEY, JSON.stringify(data)); } catch (error) { /* 存不了就不给参考 */ }
}
// 直接读分步向导里当前选的国家、时间范围、模式和品牌
function crawlShape() {
  const chip = createRangeChipButtons.find((button) => button.classList.contains('is-active'));
  let days = Number(chip?.dataset.rangeDays) || 0;
  if (chip?.dataset.rangeCustom === '1') {
    const span = Date.parse(createRangeEndDateInput?.value || '') - Date.parse(createRangeStartDateInput?.value || '');
    days = Number.isFinite(span) && span >= 0 ? Math.round(span / 86400000) + 1 : 0;
  }
  const mode = document.getElementById('user-paywall-mode')?.value || 'standard';
  return { country: selectedCreateCountryCode(), days, mode, brands: selectedCreateBrandValues().length };
}
function rememberCrawlStart(jobId) {
  if (!jobId) return;
  const data = readCrawlTimes();
  const entries = Object.entries(data.pending).slice(-9);
  data.pending = Object.fromEntries([...entries, [String(jobId), crawlShape()]]);
  writeCrawlTimes(data);
}
function rememberCrawlSeconds(jobId, seconds) {
  const data = readCrawlTimes();
  const shape = data.pending[String(jobId)];
  if (!shape || !(Number(seconds) > 0)) return;
  delete data.pending[String(jobId)];
  data.done = [...data.done, { ...shape, seconds: Number(seconds) }].slice(-30);
  writeCrawlTimes(data);
  refreshCrawlEstimate();
}
function crawlEstimateText(shape, done) {
  const same = done.filter((item) => item.country === shape.country && item.days === shape.days && item.mode === shape.mode).slice(-5);
  if (!same.length) return '';
  const sorted = same.map((item) => item.seconds).sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  const median = sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  const brands = same[same.length - 1].brands;
  return `参考：同国家、同天数最近 ${same.length} 次约 ${Math.max(1, Math.round(median / 60))} 分钟（上次 ${brands} 个品牌）`;
}
function refreshCrawlEstimate() {
  const node = document.getElementById('user-run-estimate');
  if (!node) return;
  const shape = crawlShape();
  node.textContent = shape.country && shape.days ? crawlEstimateText(shape, readCrawlTimes().done) : '';
}
// 向导里的选项是按钮和自定义下拉，不一定发 change；等各自的点击处理完再读一次
['click', 'change'].forEach((type) => document.addEventListener(type, () => window.setTimeout(refreshCrawlEstimate, 0), true));
window.setTimeout(refreshCrawlEstimate, 0);

async function pollJob(jobId) {
  if (!jobId) return;
  const key = String(jobId);
  if (deletedCrawlerJobIds.has(key)) return;
  const activeJob = activeCrawlerJobs.get(key) || registerActiveCrawlerJob(key);
  if (!activeJob || deletedCrawlerJobIds.has(key)) return;
  if (activeJob?.polling) return;
  activeJob.polling = true;
  const scheduleNextPoll = (delay = 1000) => {
    window.setTimeout(() => pollJob(key).catch((error) => {
      if (deletedCrawlerJobIds.has(key)) return;
      if (currentRunningJobId === key) setText(runFeedback, error.message);
      scheduleNextPoll(2000);
    }), delay);
  };
  try {
    const response = await fetch(`/api/jobs/${jobId}`);
    const payload = await parseJsonResponse(response);
    if (!response.ok) throw new Error(payload.error || '获取任务进度失败');
    const percent = parseProgressValue(payload.progress_percent || '0');
    const progressLabel = cleanUserProgressLabel(payload.progress_label || '正在抓取新闻');
    const finalOutputsReady = Boolean(payload.exports_deferred || payload.empty_selection) || Boolean(payload.final_outputs_ready)
      && Boolean(String(payload.briefing_download_url || currentRunningBriefingDownloadUrl || '').trim())
      && Boolean(String(payload.summary_excel_download_url || currentRunningSummaryExcelDownloadUrl || '').trim());
    const incomingVersion = Number.parseInt(String(payload.state_version ?? payload.progress_version ?? '0'), 10) || 0;
    const lastVersion = taskLastAppliedVersions.get(key) || 0;
    if (incomingVersion > 0 && incomingVersion < lastVersion) return;
    if (finalizedCrawlerJobs.has(key)) {
      const incomingComplete = payload.status === 'completed' && finalOutputsReady && percent >= 100;
      if (!incomingComplete) return;
    }
    if (incomingVersion > 0) taskLastAppliedVersions.set(key, incomingVersion);
    const isCurrentRunningJob = currentRunningJobId === key;
    if (isCurrentRunningJob) {
      if (isRunningTaskModuleActive()) {
        setRunningTaskUrl(String(payload.task_id || payload.job_id || key), payload.status || 'running');
      }
      currentRunningArticleSource = payload.article_source || currentRunningArticleSource || '';
      currentRunningArticleCount = Number.parseInt(payload.article_count ?? currentRunningArticleCount ?? '0', 10) || 0;
      currentRunningBriefingDownloadUrl = payload.briefing_download_url || currentRunningBriefingDownloadUrl || '';
      currentRunningSummaryExcelDownloadUrl = payload.summary_excel_download_url || currentRunningSummaryExcelDownloadUrl || '';
      syncRunningDownloadButtons();
      animateProgressElements(
        `job-inline-${key}`,
        jobProgress,
        null,
        percent,
        (value) => setText(jobLabel, `${progressLabel} · ${formatProgressValue(value)}%`)
      );
      setJobTime(payload);
      updateRunningProgress(payload, percent, progressLabel);
    }
    syncActiveTaskRow(key, payload, percent, progressLabel);
    if (payload.status === 'completed' && finalOutputsReady) {
      if (Number(payload.exit_code || 0) === 0) {
        finalizedCrawlerJobs.add(key);
        rememberCrawlSeconds(key, payload.elapsed_seconds);
        if (isCurrentRunningJob) {
          const finishText = setJobFinishedTime(payload, true);
          if (window.sessionStorage) {
            window.sessionStorage.setItem(lastRunSuccessTimeKey, finishText);
          }
          updateRunningProgress(payload, 100, '抓取完成');
          setText(runFeedback, payload.empty_selection ? acquisitionProgressText(payload) : '任务已完成，结果已同步到任务管理。');
        }
        syncActiveTaskRow(key, payload, 100, '已完成');
        if (typeof window.refreshResultLibrary === 'function') window.refreshResultLibrary();
      } else {
        if (isCurrentRunningJob) {
          setJobFinishedTime(payload, false);
          setText(runFeedback, '任务执行失败，请查看任务日志后重试。');
        }
        syncActiveTaskRow(key, { ...payload, status: 'failed' }, percent, '失败');
      }
      if (isCurrentRunningJob && runButton) runButton.disabled = false;
      return;
    }
    if (payload.status !== 'cancelled' && payload.status !== 'failed') scheduleNextPoll(1000);
  } catch (error) {
    if (!deletedCrawlerJobIds.has(key)) {
      if (currentRunningJobId === key) setText(runFeedback, error.message || '获取任务进度失败，正在重试...');
      scheduleNextPoll(2000);
    }
  } finally {
    activeJob.polling = false;
  }
}

function runningPageTaskId() {
  const current = String(currentRunningJobId || '').trim();
  if (current && !current.startsWith('view-')) return current;
  return String(new URLSearchParams(window.location.search).get('task_id') || '').trim();
}

// Failed task: rebuild only the Excel / Word files from the news already crawled.
document.getElementById('running-rebuild-exports')?.addEventListener('click', async (event) => {
  const button = event.currentTarget;
  const statusNode = document.getElementById('running-failure-rebuild-status');
  const jobId = runningPageTaskId();
  if (!jobId || !(button instanceof HTMLButtonElement)) return;
  button.disabled = true;
  if (statusNode) statusNode.hidden = true;
  try {
    const response = await fetch(`/api/tasks/${encodeURIComponent(jobId)}/rebuild-exports`, { method: 'POST' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || payload.ok === false) throw new Error(payload.error || t('rebuildExportsFailed'));
    currentRunningJobId = jobId;
    finalizedCrawlerJobs.delete(jobId);
    taskLastAppliedVersions.delete(jobId);
    updateRunningProgress({ status: 'running', stage: 'export_prebuild' }, runningDisplayedPercent || 0, t('rebuildExportsRunning'));
    void pollJob(jobId);
  } catch (error) {
    if (statusNode) {
      statusNode.hidden = false;
      setText(statusNode, error instanceof Error ? error.message : t('rebuildExportsFailed'));
    }
  } finally {
    button.disabled = false;
  }
});

// Failed task: open its configuration as a new draft, same as the list's copy button.
document.getElementById('running-copy-failed-task')?.addEventListener('click', () => {
  const jobId = runningPageTaskId();
  const row = Array.from(document.querySelectorAll('[data-task-table-row]'))
    .find((item) => item instanceof HTMLElement && (item.dataset.taskJobId === jobId || item.dataset.taskDeleteId === jobId));
  const copyButton = row?.querySelector('[data-copy-task-row]');
  if (!copyButton) {
    showCreateConfigAlert('cannotReadTargetTaskConfig', 'copyTaskFailed');
    return;
  }
  copyTaskTableRow(copyButton).catch((error) => {
    showCreateConfigAlertText(error instanceof Error ? error.message : t('copyTaskFailed'), t('copyTaskFailed'));
  });
});

mountSavedCustomModels();
restoreModelApiConfigUi();
renderApiTokenQuotaVisuals();
refreshSystemTokenDashboard();
const systemDateRangeSelect = document.querySelector('[data-system-date-range-select]');
if (systemDateRangeSelect instanceof HTMLSelectElement) {
  systemDateRangeSelect.dataset.previousDays = String(selectedSystemTrendDays());
  const picker = document.querySelector('[data-system-date-range-picker]');
  const trigger = document.querySelector('[data-system-date-range-trigger]');
  const dropdown = document.querySelector('[data-system-date-range-dropdown]');
  const syncSystemDateRangePicker = () => {
    const selectedOption = Array.from(systemDateRangeSelect.options).find((option) => option.value === systemDateRangeSelect.value);
    if (trigger instanceof HTMLButtonElement && selectedOption) {
      const key = selectedOption.getAttribute('data-i18n') || '';
      if (key) trigger.setAttribute('data-i18n', key);
      trigger.textContent = key ? tWithFallback(key, {}, selectedOption.textContent.trim()) : selectedOption.textContent.trim();
    }
    document.querySelectorAll('[data-system-date-range-dropdown] .system-token-range-option').forEach((option) => {
      if (!(option instanceof HTMLElement)) return;
      const selected = option.dataset.rangeValue === systemDateRangeSelect.value;
      option.classList.toggle('is-selected', selected);
      option.setAttribute('aria-selected', selected ? 'true' : 'false');
    });
  };
  if (trigger instanceof HTMLButtonElement && dropdown instanceof HTMLElement) {
    trigger.addEventListener('click', (event) => {
      event.stopPropagation();
      const open = dropdown.hidden;
      dropdown.hidden = !open;
      trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  if (dropdown instanceof HTMLElement) {
    dropdown.addEventListener('click', (event) => {
      event.stopPropagation();
      const option = event.target && event.target.closest ? event.target.closest('.system-token-range-option[data-range-value]') : null;
      if (!(option instanceof HTMLElement)) return;
      systemDateRangeSelect.value = option.dataset.rangeValue || '30';
      syncSystemDateRangePicker();
      dropdown.hidden = true;
      if (trigger instanceof HTMLButtonElement) trigger.setAttribute('aria-expanded', 'false');
      if (systemDateRangeSelect.value === 'custom') return;
      updateSystemTokenDateRange([]);
      refreshSystemFilteredAnalytics();
    });
  }
  document.addEventListener('click', (event) => {
    if (!(picker instanceof HTMLElement) || !(dropdown instanceof HTMLElement)) return;
    if (!picker.contains(event.target)) {
      dropdown.hidden = true;
      if (trigger instanceof HTMLButtonElement) trigger.setAttribute('aria-expanded', 'false');
    }
  });
  systemDateRangeSelect.addEventListener('change', () => {
    syncSystemDateRangePicker();
    if (systemDateRangeSelect.value === 'custom') return;
    updateSystemTokenDateRange([]);
    refreshSystemFilteredAnalytics();
  });
  syncSystemDateRangePicker();
}
const systemUserFilterPicker = document.querySelector('[data-system-user-filter-picker]');
const systemUserFilterInput = document.querySelector('[data-system-user-filter-input]');
const systemUserFilterDropdown = document.querySelector('[data-system-user-filter-dropdown]');
const systemRefreshDataButton = document.querySelector('[data-system-refresh-data]');
const systemExportExcelButton = document.querySelector('[data-system-export-excel]');
if (systemUserFilterPicker instanceof HTMLElement && systemUserFilterInput instanceof HTMLInputElement && systemUserFilterDropdown instanceof HTMLElement) {
  systemUserFilterOptions = systemUserFilterOptionsFromRows();
  setSystemUserFilterSelection('', systemAllUsersLabel());
  renderSystemUserFilterDropdown('');
  systemUserFilterInput.addEventListener('focus', () => {
    openSystemUserFilterDropdown();
  });
  systemUserFilterInput.addEventListener('click', (event) => {
    event.stopPropagation();
    openSystemUserFilterDropdown();
  });
  systemUserFilterInput.addEventListener('input', () => {
    systemUserFilterDropdown.hidden = false;
    renderSystemUserFilterDropdown(systemUserFilterInput.value);
  });
  systemUserFilterDropdown.addEventListener('click', (event) => {
    event.stopPropagation();
    const option = event.target && event.target.closest ? event.target.closest('[data-system-user-option]') : null;
    if (!(option instanceof HTMLElement)) return;
    setSystemUserFilterSelection(option.dataset.userId || '', option.dataset.username || systemAllUsersLabel());
    systemUserFilterDropdown.hidden = true;
    refreshSystemFilteredAnalytics();
  });
  document.addEventListener('click', (event) => {
    if (!systemUserFilterPicker.contains(event.target)) closeSystemUserFilterDropdown();
  });
}
if (systemRefreshDataButton instanceof HTMLButtonElement) {
  systemRefreshDataButton.addEventListener('click', () => {
    refreshSystemFilteredAnalytics({ force: true, refreshData: true });
  });
}
if (systemExportExcelButton instanceof HTMLButtonElement) {
  systemExportExcelButton.disabled = false;
  systemExportExcelButton.removeAttribute('aria-disabled');
  systemExportExcelButton.textContent = tWithFallback('exportExcelReport', {}, '导出 Excel 报表');
  systemExportExcelButton.addEventListener('click', async () => {
    if (systemExportExcelButton.disabled) return;
    const query = systemTrendQueryString();
    const previousText = systemExportExcelButton.textContent;
    systemExportExcelButton.disabled = true;
    systemExportExcelButton.textContent = tWithFallback('exportingExcel', {}, '正在导出...');
    try {
      const response = await fetch(`/api/dashboard/export-excel?${query}`, { cache: 'no-store' });
      if (!response.ok) {
        let errorMessage = tWithFallback('exportExcelFailed', {}, '导出Excel报表失败，请稍后重试。');
        try {
          const payload = await parseJsonResponse(response);
          errorMessage = payload.error || errorMessage;
        } catch (_) {}
        throw new Error(errorMessage);
      }
      const blob = await response.blob();
      const downloadUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.download = filenameFromDisposition(response.headers.get('Content-Disposition'), 'account_dashboard_report.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1200);
    } catch (error) {
      window.alert(error instanceof Error ? error.message : tWithFallback('exportExcelFailed', {}, '导出Excel报表失败，请稍后重试。'));
    } finally {
      systemExportExcelButton.disabled = false;
      systemExportExcelButton.removeAttribute('aria-disabled');
      systemExportExcelButton.textContent = previousText || tWithFallback('exportExcelReport', {}, '导出 Excel 报表');
    }
  });
}
customApiUrlInputs.forEach((input) => {
  if (input instanceof HTMLInputElement) syncCustomApiPreview(input.dataset.modelValue || '');
});

if (apiShowKey && apiKeyInput instanceof HTMLInputElement) {
  apiShowKey.addEventListener('change', () => {
    if (apiKeyInput.type !== 'hidden' && !isProtectedApiKeyInput(apiKeyInput)) apiKeyInput.classList.toggle('is-masked', !apiShowKey.checked);
    apiModelKeyInputs.forEach((input) => {
      if (input instanceof HTMLInputElement && !isProtectedApiKeyInput(input)) input.classList.toggle('is-masked', !apiShowKey.checked);
    });
  });
}
function animateCustomModelCardEnter(card) {
  if (!(card instanceof HTMLElement)) return;
  card.classList.add('custom-model-animating', 'is-entering');
  window.requestAnimationFrame(() => {
    window.requestAnimationFrame(() => {
      card.classList.remove('is-entering');
      card.classList.add('is-visible');
    });
  });
  window.setTimeout(() => {
    card.classList.remove('custom-model-animating', 'is-visible');
  }, 260);
}

function animateCustomModelCardRemove(card) {
  if (!(card instanceof HTMLElement)) return Promise.resolve();
  card.classList.add('custom-model-animating', 'is-removing');
  return new Promise((resolve) => window.setTimeout(resolve, 240));
}

function addCustomModelCard(settings = {}) {
  refreshApiModelCollections();
  const modelValue = String(settings.id || nextCustomModelValue()).trim();
  const label = customModelLabel(modelValue);
  const anchor = Array.from(document.querySelectorAll('.api-provider-card.api-provider-custom')).pop();
  if (!(anchor instanceof HTMLElement)) return null;
  const card = renderCustomModelCard(modelValue, settings);
  anchor.insertAdjacentElement('afterend', card);
  ensureCustomModelSelectOption(modelValue, label);
  refreshApiModelCollections();
  bindApiModelControls(card);
  applyTranslations(card);
  if (!settings.skipAnimation) animateCustomModelCardEnter(card);
  return card;
}

async function removeCustomModelEverywhere(modelValue) {
  const wasSelected = isSelectedModelValue(modelValue);
  const card = document.querySelector(`[data-custom-model-card="${CSS.escape(modelValue)}"]`);
  if (card instanceof HTMLElement) {
    await animateCustomModelCardRemove(card);
    card.remove();
  }
  [userLlmModelSelect, createAiModelSelect].forEach((select) => {
    if (!(select instanceof HTMLSelectElement)) return;
    Array.from(select.options).forEach((option) => {
      if (option.value === modelValue) option.remove();
    });
    if (select.value === modelValue) select.value = 'custom-model';
  });
  createAiModelDropdown?.querySelector?.(`[data-model-value="${CSS.escape(modelValue)}"]`)?.remove();
  refreshApiModelCollections();
  if (wasSelected && userLlmModelSelect instanceof HTMLSelectElement) {
    userLlmModelSelect.value = 'custom-model';
    applyInlineModelSelection(userLlmModelSelect);
  } else {
    syncInlineModelSelectFromInputs();
  }
  scheduleCreateDraftAutosave();
}

function hideDeleteCustomModelModal() {
  if (deleteCustomModelModal instanceof HTMLElement) deleteCustomModelModal.classList.add('hidden');
  if (deleteCustomModelError instanceof HTMLElement) setText(deleteCustomModelError, '');
  if (deleteCustomModelConfirm instanceof HTMLButtonElement) deleteCustomModelConfirm.disabled = false;
  pendingDeleteCustomModelValue = '';
}

function showDeleteCustomModelModal(modelValue) {
  pendingDeleteCustomModelValue = String(modelValue || '').trim();
  if (!pendingDeleteCustomModelValue || pendingDeleteCustomModelValue === 'custom-model') return;
  if (deleteCustomModelName instanceof HTMLElement) setText(deleteCustomModelName, customModelLabel(pendingDeleteCustomModelValue));
  if (deleteCustomModelError instanceof HTMLElement) setText(deleteCustomModelError, '');
  if (deleteCustomModelModal instanceof HTMLElement) deleteCustomModelModal.classList.remove('hidden');
  if (deleteCustomModelCancel instanceof HTMLButtonElement) deleteCustomModelCancel.focus({ preventScroll: true });
}

if (addCustomModelButton instanceof HTMLButtonElement) {
  addCustomModelButton.addEventListener('click', () => {
    const card = addCustomModelCard();
    const value = card instanceof HTMLElement ? card.dataset.customModelCard || '' : '';
    if (value && userLlmModelSelect instanceof HTMLSelectElement) {
      userLlmModelSelect.value = value;
      applyInlineModelSelection(userLlmModelSelect);
      resetCreateAiModelPlaceholder();
    }
    scheduleCreateDraftAutosave();
  });
}

[deleteCustomModelClose, deleteCustomModelCancel].forEach((button) => {
  if (button instanceof HTMLButtonElement) button.addEventListener('click', hideDeleteCustomModelModal);
});
if (deleteCustomModelModal instanceof HTMLElement) {
  deleteCustomModelModal.addEventListener('click', (event) => {
    if (event.target === deleteCustomModelModal) hideDeleteCustomModelModal();
  });
}
if (deleteCustomModelConfirm instanceof HTMLButtonElement) {
  deleteCustomModelConfirm.addEventListener('click', async () => {
    if (!pendingDeleteCustomModelValue) return;
    deleteCustomModelConfirm.disabled = true;
    await removeCustomModelEverywhere(pendingDeleteCustomModelValue);
    hideDeleteCustomModelModal();
  });
}
document.addEventListener('click', (event) => {
  const button = event.target && event.target.closest ? event.target.closest('[data-delete-custom-model]') : null;
  if (button instanceof HTMLElement) showDeleteCustomModelModal(button.dataset.deleteCustomModel || '');
});
if (apiUrlInput instanceof HTMLInputElement) apiUrlInput.addEventListener('input', () => {
  syncApiHiddenInputs();
  scheduleCreateDraftAutosave();
});
if (apiKeyInput instanceof HTMLInputElement) apiKeyInput.addEventListener('input', () => {
  syncApiHiddenInputs();
  scheduleCreateDraftAutosave();
});
if (apiModelInput instanceof HTMLInputElement) apiModelInput.addEventListener('input', () => {
  syncApiHiddenInputs();
  scheduleCreateDraftAutosave();
});
if (userLlmModelSelect instanceof HTMLSelectElement) {
  syncInlineModelSelectFromInputs();
  applyInlineModelSelection();
  resetCreateAiModelPlaceholder();
  userLlmModelSelect.addEventListener('change', () => {
    applyInlineModelSelection(userLlmModelSelect);
    resetCreateAiModelPlaceholder();
    scheduleCreateDraftAutosave();
  });
}
apiModelOptionButtons.forEach((button) => {
  if (!(button instanceof HTMLButtonElement) || button.dataset.boundApiModelOption === '1') return;
  button.dataset.boundApiModelOption = '1';
  button.addEventListener('click', () => {
    const value = button.dataset.modelValue || '';
    if (!value || !(userLlmModelSelect instanceof HTMLSelectElement)) return;
    userLlmModelSelect.value = value;
    applyInlineModelSelection(userLlmModelSelect);
    scheduleCreateDraftAutosave();
  });
});
apiModelKeyInputs.forEach((input) => {
  if (!(input instanceof HTMLInputElement) || input.dataset.boundApiModelKey === '1') return;
  input.dataset.boundApiModelKey = '1';
  input.addEventListener('input', () => {
    const modelValue = input.dataset.modelValue || '';
    const keyScope = input.dataset.keyScope || modelValue;
    const nextKey = input.value.trim();
    if (modelValue.startsWith('custom-model')) syncCustomApiPreview(modelValue);
    const provider = providerForKeyScope(keyScope);
    if (provider && !modelValue.startsWith('custom-model-')) {
      setProviderApiKey(provider, nextKey);
      syncCurrentAccountApiOverview(provider, nextKey);
    }
    if (keyScope === 'gemini') {
      clearTestedModel('gemini-3.5-flash');
      clearTestedModel('gemini-3.1-pro-preview');
    } else if (keyScope === 'azure') {
      clearTestedModel('gpt-5.5');
      clearTestedModel('gpt-5.4');
      clearTestedModel('gpt-5.4-mini');
    } else {
      clearTestedModel(modelValue);
    }
    if (
      apiModelInput instanceof HTMLInputElement
      && (isSelectedModelValue(keyScope) || isSelectedModelValue(modelValue))
    ) {
      apiKeyInput.value = input.value.trim();
      syncApiHiddenInputs();
      scheduleCreateDraftAutosave();
    }
  });
});
[...customApiUrlInputs, ...customApiModelInputs].forEach((input) => {
  if (!(input instanceof HTMLInputElement) || input.dataset.boundCustomApiField === '1') return;
  input.dataset.boundCustomApiField = '1';
  input.addEventListener('input', () => {
    const modelValue = input.dataset.modelValue || '';
    syncCustomApiPreview(modelValue);
    if (input.hasAttribute('data-custom-api-model')) syncCustomModelDisplayName(modelValue);
    clearTestedModel(modelValue);
    if (apiModelInput instanceof HTMLInputElement && isSelectedModelValue(modelValue)) {
      apiUrlInput.value = effectiveApiUrlForModel(modelValue);
      apiModelInput.value = effectiveApiModelForModel(modelValue);
      syncApiHiddenInputs();
      scheduleCreateDraftAutosave();
    }
  });
});
apiModelShowKeyInputs.forEach((control) => {
  if (!(control instanceof HTMLElement) || control.dataset.boundApiModelShowKey === '1') return;
  control.dataset.boundApiModelShowKey = '1';
  const toggleModelKeyVisibility = () => {
    const scope = control.dataset.keyScope || control.dataset.modelValue || '';
    const keyInput = apiModelKeyInputs.find((item) => (
      item instanceof HTMLInputElement
      && ((item.dataset.keyScope || item.dataset.modelValue || '') === scope)
    ));
    if (!(keyInput instanceof HTMLInputElement)) return;
    const shouldShow = control instanceof HTMLInputElement ? control.checked : keyInput.classList.contains('is-masked');
    keyInput.classList.toggle('is-masked', !shouldShow);
    control.setAttribute('aria-pressed', shouldShow ? 'true' : 'false');
    control.classList.toggle('is-active', shouldShow);
  };
  control.addEventListener(control instanceof HTMLInputElement ? 'change' : 'click', toggleModelKeyVisibility);
});
bindApiModelControls(document);
if (createAiModelSelect instanceof HTMLSelectElement) {
  resetCreateAiModelPlaceholder();
  createAiModelSelect.addEventListener('change', () => {
    if (createAiModelSelect.disabled) return;
    applyInlineModelSelection(createAiModelSelect);
    scheduleCreateDraftAutosave();
  });
}
if (createAiModelTrigger instanceof HTMLButtonElement) {
  createAiModelTrigger.addEventListener('click', (event) => {
    event.stopPropagation();
    if (createAiModelTrigger.disabled) return;
    closeRangeCalendar();
    setCreateRangeCountryDropdown(false);
    setRangeFrequencyDropdown(false);
    setCreateAiModelDropdown(createAiModelDropdown ? createAiModelDropdown.hidden : false);
  });
}
if (createAiModelDropdown) {
  createAiModelDropdown.addEventListener('click', (event) => {
    event.stopPropagation();
    if (createAiModelTrigger instanceof HTMLButtonElement && createAiModelTrigger.disabled) return;
    const option = event.target && event.target.closest ? event.target.closest('.range-ai-option[data-model-value]') : null;
    if (option instanceof HTMLElement) {
      selectCreateAiModel(option, { autoTest: true });
      scheduleCreateDraftAutosave();
    }
  });
}
createAiModelOptions.forEach((option) => {
  option.addEventListener('click', (event) => {
    event.stopPropagation();
    if (createAiModelTrigger instanceof HTMLButtonElement && createAiModelTrigger.disabled) return;
    selectCreateAiModel(option, { autoTest: true });
    scheduleCreateDraftAutosave();
  });
});
if (apiEditToggle) apiEditToggle.addEventListener('click', showApiConfigEditor);
if (userDateMode instanceof HTMLSelectElement) {
  userDateMode.addEventListener('change', syncUserDateModeFields);
}
syncUserDateModeFields();

if (addBrandButton instanceof HTMLButtonElement) {
  addBrandButton.addEventListener('click', addCustomBrandsFromInput);
}
if (deleteBrandButton instanceof HTMLButtonElement) {
  deleteBrandButton.addEventListener('click', deleteSelectedAddedBrands);
}
if (addedBrandList) {
  restoreSessionAddedBrands();
  addedBrandList.addEventListener('change', (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.name === 'news_added_platforms') {
      syncDeleteBrandButtonState();
      renderCreateAddedBrandGrid();
      scheduleCreateDraftAutosave();
    }
  });
  syncDeleteBrandButtonState();
}
if (customBrandInput instanceof HTMLTextAreaElement) {
  customBrandInput.addEventListener('input', syncAddBrandButtonState);
  customBrandInput.addEventListener('change', syncAddBrandButtonState);
  customBrandInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      addCustomBrandsFromInput();
    }
  });
  syncAddBrandButtonState();
}

function persistSessionExtraMappings(items) {
  try {
    if (!window.sessionStorage) return;
    const current = Array.isArray(items) ? items.filter((item) => item && item.dimension && item.question_id) : [];
    if (current.length) {
      window.sessionStorage.setItem(sessionExtraMappingKey, JSON.stringify(current));
    } else {
      window.sessionStorage.removeItem(sessionExtraMappingKey);
    }
  } catch (error) {
    // Session storage is best-effort; the server-side upload remains usable.
  }
}

function formatMappingFileSize(size) {
  const numericSize = Number(size || 0);
  if (!Number.isFinite(numericSize) || numericSize <= 0) return '--';
  if (numericSize < 1024) return `${numericSize} B`;
  if (numericSize < 1024 * 1024) return `${(numericSize / 1024).toFixed(1)} KB`;
  return `${(numericSize / 1024 / 1024).toFixed(1)} MB`;
}

function formatMappingUploadTime(value = '') {
  const date = value ? new Date(value) : new Date();
  if (Number.isNaN(date.getTime())) return '--';
  const pad = (number) => String(number).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function setMappingTemplateFileRow(visible, meta = {}) {
  if (!(mappingTemplateFileRow instanceof HTMLElement)) return;
  mappingTemplateFileRow.hidden = !visible;
  if (!visible) return;
  if (!String(meta.filename || '').trim()) {
    mappingTemplateFileRow.hidden = true;
    return;
  }
  if (mappingTemplateFileName instanceof HTMLElement) mappingTemplateFileName.textContent = meta.filename;
  if (mappingTemplateFileSize instanceof HTMLElement) {
    const sizeText = String(meta.sizeText || '').trim();
    mappingTemplateFileSize.textContent = sizeText;
    mappingTemplateFileSize.hidden = !sizeText;
  }
  if (mappingTemplateFileTime instanceof HTMLElement) mappingTemplateFileTime.textContent = meta.timeText || formatMappingUploadTime(meta.updatedAt);
}

function setExtraMappingUploadStatus(state, filename = '', meta = {}) {
  if (!(extraMappingUploadStatus instanceof HTMLElement)) return;
  extraMappingUploadStatus.hidden = true;
  extraMappingUploadStatus.classList.remove('is-uploading', 'is-uploaded', 'is-failed');
  const safeFilename = String(filename || '').trim();
  if (state === 'uploading') {
    extraMappingUploadStatus.classList.add('is-uploading');
    extraMappingUploadStatus.textContent = '';
    setMappingTemplateFileRow(false);
    return;
  }
  if (state === 'uploaded') {
    extraMappingUploadStatus.classList.add('is-uploaded');
    extraMappingUploadStatus.textContent = '';
    setMappingTemplateFileRow(true, {
      filename: safeFilename,
      sizeText: meta.sizeText || meta.size || '--',
      updatedAt: meta.updatedAt || currentMappingUploadMeta.updatedAt,
      timeText: meta.timeText,
    });
    return;
  }
  if (state === 'failed') {
    extraMappingUploadStatus.classList.add('is-failed');
    extraMappingUploadStatus.textContent = '';
    setMappingTemplateFileRow(false);
    return;
  }
  extraMappingUploadStatus.textContent = '';
  setMappingTemplateFileRow(false);
}

function refreshExtraMappingUploadLanguage() {
  if (!(extraMappingUploadStatus instanceof HTMLElement)) return;
  const filename = currentMappingUploadMeta.filename || '';
  if (extraMappingUploadStatus.classList.contains('is-uploading')) {
    setExtraMappingUploadStatus('uploading', filename);
    return;
  }
  if (extraMappingUploadStatus.classList.contains('is-uploaded') || filename) {
    setExtraMappingUploadStatus(filename ? 'uploaded' : 'empty', filename, {
      updatedAt: currentMappingUploadMeta.updatedAt,
    });
    return;
  }
  if (extraMappingUploadStatus.classList.contains('is-failed')) return;
  setExtraMappingUploadStatus('empty');
}

function persistDraftAfterMappingUpload() {
  if (typeof scheduleCreateDraftAutosave === 'function') scheduleCreateDraftAutosave();
  if (typeof saveCreateDraftOnLeave === 'function') saveCreateDraftOnLeave();
}

async function uploadMappingTemplateFile(selectedFile) {
  if (!selectedFile) return;
  const filename = String(selectedFile.name || '');
  if (!filename.toLowerCase().endsWith('.xlsx')) {
    setExtraMappingUploadStatus('failed', filename || t('mappingChooseFile'));
    return;
  }
  if (Number(selectedFile.size || 0) > 50 * 1024 * 1024) {
    setExtraMappingUploadStatus('failed', filename);
    return;
  }
  const fileMeta = {
    sizeText: formatMappingFileSize(selectedFile.size),
    updatedAt: new Date().toISOString(),
  };
  setExtraMappingUploadStatus('uploading', selectedFile.name);
  try {
    if (!draftTaskIdForSnapshot(createActiveTaskSnapshot())) {
      activeDraftTaskId = newLocalDraftTaskId(createTaskEntryMode === 'copy' ? 'copy' : 'draft');
      createTaskEntryMode = 'edit';
      rememberActiveDraftTaskId();
    }
    const formData = new FormData(crawlForm);
    formData.set('country_code', selectedMappingCountryCode());
    const uploadSnapshot = createActiveTaskSnapshot();
    formData.set('draft_task_id', draftTaskIdForSnapshot(uploadSnapshot));
    formData.set('extra_mapping_file', selectedFile);
    appendTaskMappingConfig(formData);
    const response = await fetch('/api/mapping-template/upload', { method: 'POST', body: formData });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.ok === false) {
      throw new Error(payload.error || t('uploadFailed'));
    }
    if (payload.empty_template) {
      if (payload.task_mapping_config) setCurrentTaskMappingConfig(payload.task_mapping_config);
      currentMappingUploadMeta = {
        source: payload.mapping_source || 'uploaded',
        filename: payload.uploaded_mapping_filename || selectedFile.name,
        updatedAt: payload.mapping_updated_at || fileMeta.updatedAt,
      };
      updateMappingLogicBanner();
      setExtraMappingUploadStatus('uploaded', currentMappingUploadMeta.filename || selectedFile.name, {
        ...fileMeta,
        updatedAt: currentMappingUploadMeta.updatedAt,
      });
      persistDraftAfterMappingUpload();
      return;
    }
    persistSessionExtraMappings(payload.items || []);
    if (payload.task_mapping_config) setCurrentTaskMappingConfig(payload.task_mapping_config);
    currentMappingUploadMeta = {
      source: payload.mapping_source || 'uploaded',
      filename: payload.uploaded_mapping_filename || selectedFile.name,
      updatedAt: payload.mapping_updated_at || fileMeta.updatedAt,
    };
    if (!renderMappingVisualState(payload.mapping_visual_state)) {
      await refreshMappingVisual();
    }
    setExtraMappingUploadStatus('uploaded', currentMappingUploadMeta.filename || selectedFile.name, {
      ...fileMeta,
      updatedAt: currentMappingUploadMeta.updatedAt,
    });
    persistDraftAfterMappingUpload();
  } catch (error) {
    console.warn(error instanceof Error ? error.message : t('uploadFailed'));
    setExtraMappingUploadStatus('failed', selectedFile.name);
  } finally {
    if (extraMappingUpload instanceof HTMLInputElement) extraMappingUpload.value = '';
  }
}

if (extraMappingUpload) {
  extraMappingUpload.addEventListener('change', () => {
    const selectedFile = extraMappingUpload.files && extraMappingUpload.files[0];
    void uploadMappingTemplateFile(selectedFile);
  });
}

if (mappingTemplateChoose instanceof HTMLElement && extraMappingUpload instanceof HTMLInputElement) {
  mappingTemplateChoose.addEventListener('click', (event) => {
    event.preventDefault();
    extraMappingUpload.click();
  });
}

if (mappingTemplateDropzone instanceof HTMLElement) {
  ['dragenter', 'dragover'].forEach((eventName) => {
    mappingTemplateDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      mappingTemplateDropzone.classList.add('is-dragover');
    });
  });
  ['dragleave', 'drop'].forEach((eventName) => {
    mappingTemplateDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      mappingTemplateDropzone.classList.remove('is-dragover');
    });
  });
  mappingTemplateDropzone.addEventListener('drop', (event) => {
    const selectedFile = event.dataTransfer?.files?.[0];
    void uploadMappingTemplateFile(selectedFile);
  });
}

if (mappingTemplateFileDelete instanceof HTMLButtonElement) {
  mappingTemplateFileDelete.addEventListener('click', () => {
    resetCurrentTaskMappingState();
    setExtraMappingUploadStatus('empty');
    updateMappingLogicBanner();
    void refreshMappingVisual();
  });
}

if (mappingToggle && mappingVisual) {
  const syncMappingCollapseButton = () => {
    const isCollapsed = mappingVisual.classList.contains('is-collapsed');
    mappingToggle.textContent = isCollapsed ? t('expand') : t('collapse');
    mappingToggle.setAttribute('aria-expanded', isCollapsed ? 'false' : 'true');
  };
  syncMappingCollapseButton();
  mappingToggle.addEventListener('click', () => {
    if (!selectedMappingCountryCode()) {
      mappingVisual.classList.add('is-collapsed');
      syncMappingCollapseButton();
      return;
    }
    mappingVisual.classList.toggle('is-collapsed');
    syncMappingCollapseButton();
  });
}

if (apiTestButton) {
  apiTestButton.addEventListener('click', () => testCurrentApiConfig({ showModal: true, source: 'editor' }));
}
if (apiTestInlineButton) {
  apiTestInlineButton.addEventListener('click', () => testCurrentApiConfig({ showModal: true, source: 'inline' }));
}
if (apiTestModalClose) {
  apiTestModalClose.addEventListener('click', hideApiTestModal);
}
if (logoutLink) {
  logoutLink.addEventListener('click', clearApiTestSuccessCache);
}
if (runInterceptCancel) {
  runInterceptCancel.addEventListener('click', hideRunInterceptModal);
}
if (runInterceptConfirm) {
  runInterceptConfirm.addEventListener('click', () => {
    hideRunInterceptModal();
    pendingRunAfterIntercept = true;
    crawlForm.requestSubmit();
  });
}
if (createConfigAlertConfirm) {
  createConfigAlertConfirm.addEventListener('click', hideCreateConfigAlert);
}
if (createConfigAlertModal) {
  createConfigAlertModal.addEventListener('click', (event) => {
    if (event.target === createConfigAlertModal) {
      hideCreateConfigAlert();
    }
  });
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && createConfigAlertModal && !createConfigAlertModal.classList.contains('hidden')) {
    hideCreateConfigAlert();
  }
});

if (apiSaveButton && crawlForm instanceof HTMLFormElement) {
  apiSaveButton.addEventListener('click', async () => {
    ensureCurrentApiSettingsForSubmit();
    const apiUrl = apiUrlInput instanceof HTMLInputElement ? apiUrlInput.value.trim() : '';
    const apiKey = apiKeyInput instanceof HTMLInputElement ? apiKeyInput.value.trim() : '';
    const apiModel = apiModelInput instanceof HTMLInputElement ? apiModelInput.value.trim() : '';
    apiSaveButton.disabled = true;
    setText(apiFeedback, t('savingAiConfig'));
    try {
      const formData = new FormData(crawlForm);
      appendCurrentApiSettings(formData);
      const response = await fetch('/api/survey-api-settings', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('saveConfigFailed'));
      syncCurrentUserConfigVersion(payload);
      syncProviderApiKeyEverywhere(providerForModel(apiModel), apiKey);
      setApiInputsEnabled(true);
      if (apiDetails) apiDetails.classList.remove('hidden');
      syncApiHiddenInputs();
      setApiConfiguredState(apiUrl, apiModel);
      const successMessage = t('allConfigSaved');
      setText(apiFeedback, successMessage);
    showCreateConfigAlertText(successMessage, t('saveSuccess'));
    } catch (error) {
      setText(apiFeedback, error instanceof Error ? error.message : t('saveConfigFailed'));
    } finally {
      apiSaveButton.disabled = false;
    }
  });
}

if (document.getElementById('user-country-select')) {
  document.getElementById('user-country-select').addEventListener('change', (event) => {
    syncMappingCountryContext({ refresh: true });
  });
}

const userModuleSections = Array.from(document.querySelectorAll('[data-user-module]'));
function getUserModuleButtons() {
  return Array.from(document.querySelectorAll('.js-user-nav[data-target]'));
}
const emailNavGroup = document.querySelector('.email-nav-group');
const emailNavToggle = document.querySelector('.email-nav-toggle');
const userModuleStorageKey = `marketNewsUserActiveModuleV2:${apiUserStorageSuffix}`;
const legacyUserModuleStorageKey = 'marketNewsUserActiveModuleV2';
const forceTaskHomeStorageKey = `marketNewsForceTaskHomeOnNextLoad:${apiUserStorageSuffix}`;
const legacyForceTaskHomeStorageKey = 'marketNewsForceTaskHomeOnNextLoad';
const defaultUserModuleId = 'user-home-section';
const adminOnlyUserModules = new Set(['user-system-settings-section', 'user-email-settings-section', 'user-email-template-section']);
	    const systemUserSearchInput = document.getElementById('system-user-search');
	    const systemAddUserButton = document.getElementById('system-add-user-button');
const systemUserRows = Array.from(document.querySelectorAll('[data-system-user-row]'));
const systemExpandedOwner = document.querySelector('[data-system-expanded-owner]');
const systemExpandedDetail = document.querySelector('[data-system-expanded-detail]');
let userCreateTaskReadyToRun = false;
const createTaskTagInput = document.getElementById('create-task-tag-input');
const createTaskTagList = document.getElementById('create-task-tag-list');
const createTaskTagCounter = document.getElementById('create-task-tag-counter');
const createTaskTagsValue = document.getElementById('create-task-tags-value');
const createTaskTagEditor = document.getElementById('create-task-tag-editor');
const createTaskTags = [];
const createTaskNameInput = document.getElementById('create-task-name-input');
const createTaskNamePreviewNodes = Array.from(document.querySelectorAll('[data-create-task-name-preview]'));
const createRangeCountryTrigger = document.getElementById('create-range-country-trigger');
const createRangeCountryDropdown = document.getElementById('create-range-country-dropdown');
const createRangeCountryChipList = document.getElementById('create-range-country-chip-list');
const createRangeCountryPlaceholder = document.getElementById('create-range-country-placeholder');
const createRangeCountryOptions = Array.from(document.querySelectorAll('.range-country-option[data-country-code]'));
const createRangeCountryPreviewNodes = Array.from(document.querySelectorAll('[data-create-country-preview]'));
const createLanguagePreviewNodes = Array.from(document.querySelectorAll('[data-create-language-preview]'));
const createRangeChipButtons = Array.from(document.querySelectorAll('[data-range-chip]'));
const createRangePreviewNodes = Array.from(document.querySelectorAll('[data-create-range-preview]'));
const createCustomRangePanel = document.getElementById('create-custom-range-panel');
const createRangeStartDateInput = document.getElementById('create-range-start-date');
const createRangeEndDateInput = document.getElementById('create-range-end-date');
const rangeFrequencyPicker = document.getElementById('range-frequency-picker');
const rangeFrequencyTrigger = document.getElementById('range-frequency-trigger');
const rangeFrequencyDropdown = document.getElementById('range-frequency-dropdown');
const rangeFrequencyValue = document.getElementById('range-frequency-value');
const rangeFrequencyOptions = Array.from(document.querySelectorAll('.range-frequency-option[data-frequency-value]'));
const rangeScheduleCard = document.getElementById('range-schedule-card');
const rangeScheduleGrid = document.getElementById('range-schedule-grid');
const rangeScheduleToggle = document.getElementById('range-schedule-toggle');
const rangeTimeInput = document.getElementById('range-time-input');
const rangeEmailInput = document.getElementById('range-email-input');
const rangeTimeFeedback = document.getElementById('range-time-feedback');
const scheduleEnabledInput = document.getElementById('schedule-enabled-input');
const scheduleFrequencyInput = document.getElementById('schedule-frequency-input');
const scheduleTimeHiddenInput = document.getElementById('schedule-time-hidden-input');
const scheduleEmailHiddenInput = document.getElementById('schedule-email-hidden-input');
const taskNotificationEmailHiddenInput = document.getElementById('task-notification-email-hidden-input');
const emailNotificationSourceHiddenInput = document.getElementById('email-notification-source-hidden-input');
const emailNotifyToggle = document.getElementById('create-email-notification-toggle');
const emailNotifyStatus = document.getElementById('create-email-notification-status');
const emailNotifySuccessInput = document.getElementById('email-notify-success-input');
const emailNotifyFailureInput = document.getElementById('email-notify-failure-input');
const emailNotifyCustomInput = document.getElementById('email-notify-custom-email');
const emailRecipientControls = document.getElementById('email-notification-recipient-controls');
const emailRecipientModeButtons = Array.from(document.querySelectorAll('[data-email-recipient-mode]'));
const createPlatformGrid = document.getElementById('create-platform-grid');
const addedPresetCountryCodes = new Set(['nl', 'pl', 'my', 'sg', 'vn', 'kr', 'au', 'tr', 'cn', 'id', 'th', 'ph']);
const createBrandNameInput = document.getElementById('create-brand-name-input');
const createBrandAddButton = document.getElementById('create-brand-add-button');
const createBrandResetButton = document.getElementById('create-brand-reset-button');
const createAddedBrandGrid = document.getElementById('create-added-brand-grid');
const createAddedBrandCount = document.getElementById('create-added-brand-count');
const brandPresetPicker = document.getElementById('brand-preset-picker');
const brandPresetTrigger = document.getElementById('brand-preset-trigger');
const brandPresetDropdown = document.getElementById('brand-preset-dropdown');
const brandPresetTriggerLabel = document.getElementById('brand-preset-trigger-label');
const brandPresetOptions = Array.from(document.querySelectorAll('.brand-preset-option[data-preset-value]'));
let selectedBrandPreset = ['ecommerce_nps', 'ecommerce_bht', 'worldfirst'].includes(String(initialBrandPreset || '').trim())
  ? String(initialBrandPreset || '').trim()
  : 'ecommerce_nps';
let presetPlatformOptionsOverride = null;
const createSelectedBrandPreviewNodes = Array.from(document.querySelectorAll('[data-create-selected-brand-preview]'));
const createAddedBrandPreviewNodes = Array.from(document.querySelectorAll('[data-create-added-brand-preview]'));
const createMappingPreviewNodes = Array.from(document.querySelectorAll('[data-create-mapping-preview]'));
const createRangeSelectedCountries = [];
syncMappingCountryContext();
const createRangeCountryFlagMap = {
  australia: 'au',
  br: 'br',
  brazil: 'br',
  es: 'es',
  france: 'fr',
  gb: 'gb',
  germany: 'de',
  india: 'in',
  italy: 'it',
  japan: 'jp',
  korea: 'kr',
  mx: 'mx',
  spain: 'es',
  uk: 'gb',
  united_kingdom: 'gb',
  us: 'us',
  usa: 'us',
  united_states: 'us',
};

function syncCreateTaskNamePreview() {
  const fallback = t('untitledTask');
  const value = createTaskNameInput instanceof HTMLInputElement ? createTaskNameInput.value.trim() : '';
  createTaskNamePreviewNodes.forEach((node) => {
    node.textContent = value || fallback;
    node.classList.toggle('is-placeholder', !value);
  });
}

function appendCreateTaskNameToFormData(formData) {
  if (!(formData instanceof FormData)) return;
  const taskName = createTaskNameInput instanceof HTMLInputElement ? createTaskNameInput.value.trim() : '';
  formData.set('task_name', taskName);
}

if (createTaskNameInput instanceof HTMLInputElement) {
  createTaskNameInput.addEventListener('input', () => {
    syncCreateTaskNamePreview();
    scheduleCreateDraftAutosave();
  });
  createTaskNameInput.addEventListener('change', syncCreateTaskNamePreview);
  syncCreateTaskNamePreview();
}

function isEmailNotificationEnabled() {
  return Boolean(emailNotifyToggle instanceof HTMLButtonElement && emailNotifyToggle.classList.contains('is-on'));
}

function currentEmailRecipientMode() {
  const activeButton = emailRecipientModeButtons.find((button) => button instanceof HTMLButtonElement && button.classList.contains('is-active'));
  const mode = activeButton?.getAttribute('data-email-recipient-mode');
  return mode === 'custom' || mode === 'account' ? mode : 'schedule';
}

function hasRegisteredNotificationEmail() {
  return Boolean(String(currentUserRegisteredEmail || '').trim());
}

function hasScheduledNotificationEmail() {
  const config = currentScheduleConfig();
  return Boolean(config.enabled && String(config.email || '').trim());
}

function emailRecipientModeAvailability() {
  return {
    schedule: hasScheduledNotificationEmail(),
    account: hasRegisteredNotificationEmail(),
    custom: true,
  };
}

function availableEmailRecipientModes() {
  const availability = emailRecipientModeAvailability();
  return ['schedule', 'account', 'custom'].filter((mode) => availability[mode]);
}

function normalizeEmailRecipientMode(mode) {
  return availableEmailRecipientModes().includes(mode) ? mode : null;
}

function fallbackEmailRecipientModeForUnavailableAccount() {
  return 'custom';
}

function setEmailRecipientMode(mode) {
  const normalizedMode = normalizeEmailRecipientMode(mode) || fallbackEmailRecipientModeForUnavailableAccount();
  const toggle = emailRecipientModeButtons[0]?.closest?.('.confirm-email-recipient-toggle');
  if (toggle instanceof HTMLElement) toggle.dataset.mode = normalizedMode;
  const availability = emailRecipientModeAvailability();
  const notificationEnabled = isEmailNotificationEnabled();
  emailRecipientModeButtons.forEach((button) => {
    if (!(button instanceof HTMLButtonElement)) return;
    const buttonMode = button.getAttribute('data-email-recipient-mode');
    const available = Boolean(availability[buttonMode || '']);
    const active = buttonMode === normalizedMode;
    button.classList.toggle('is-active', active && available);
    button.classList.toggle('is-disabled', !available);
    button.setAttribute('aria-pressed', active ? 'true' : 'false');
    button.setAttribute('aria-disabled', available ? 'false' : 'true');
    button.disabled = !notificationEnabled || !available;
  });
  if (emailNotifyCustomInput instanceof HTMLInputElement) {
    emailNotifyCustomInput.disabled = !notificationEnabled || normalizedMode !== 'custom';
    emailNotifyCustomInput.classList.toggle('is-hidden', !notificationEnabled || normalizedMode !== 'custom');
  }
  syncScheduleHiddenInputs();
}

function notificationRecipientEmail() {
  if (currentEmailRecipientMode() === 'custom') {
    return emailNotifyCustomInput instanceof HTMLInputElement ? emailNotifyCustomInput.value.trim() : '';
  }
  if (currentEmailRecipientMode() === 'account') return String(currentUserRegisteredEmail || '').trim();
  return rangeEmailInput instanceof HTMLInputElement ? rangeEmailInput.value.trim() : '';
}

function currentEmailNotificationSource() {
  const mode = currentEmailRecipientMode();
  if (mode === 'custom') return 'task_email';
  if (mode === 'account') return 'user_email';
  return 'scheduled_email';
}

function syncEmailNotificationHiddenInputs() {
  const enabled = isEmailNotificationEnabled();
  if (emailNotifySuccessInput instanceof HTMLInputElement) emailNotifySuccessInput.value = enabled ? '1' : '';
  if (emailNotifyFailureInput instanceof HTMLInputElement) emailNotifyFailureInput.value = enabled ? '1' : '';
}

function setEmailNotificationEnabled(enabled) {
  enabled = Boolean(enabled);
  if (emailNotifyToggle instanceof HTMLButtonElement) {
    emailNotifyToggle.disabled = false;
    emailNotifyToggle.classList.toggle('is-on', enabled);
    emailNotifyToggle.setAttribute('aria-pressed', enabled ? 'true' : 'false');
    emailNotifyToggle.setAttribute('aria-disabled', 'false');
    emailNotifyToggle.setAttribute('aria-label', t('emailNotificationManagement'));
  }
  if (emailNotifyStatus) {
    emailNotifyStatus.dataset.i18n = enabled ? 'emailNotificationOn' : 'emailNotificationOff';
    emailNotifyStatus.textContent = t(enabled ? 'emailNotificationOn' : 'emailNotificationOff');
  }
  setEmailRecipientMode(currentEmailRecipientMode());
  syncEmailNotificationHiddenInputs();
  syncScheduleHiddenInputs();
}

function currentEmailNotificationConfig() {
  const enabled = isEmailNotificationEnabled();
  return {
    success: enabled,
    failure: enabled,
  };
}

if (emailNotifyToggle instanceof HTMLButtonElement) {
  emailNotifyToggle.addEventListener('click', () => {
    if (emailNotifyToggle.disabled) return;
    setEmailNotificationEnabled(!isEmailNotificationEnabled());
    scheduleCreateDraftAutosave();
  });
  setEmailNotificationEnabled(false);
}
emailRecipientModeButtons.forEach((button) => {
  if (!(button instanceof HTMLButtonElement)) return;
  button.addEventListener('click', () => {
    if (button.getAttribute('aria-disabled') === 'true') return;
    setEmailRecipientMode(button.getAttribute('data-email-recipient-mode'));
    scheduleCreateDraftAutosave();
  });
});
if (emailNotifyCustomInput instanceof HTMLInputElement) {
  emailNotifyCustomInput.addEventListener('input', () => {
    syncScheduleHiddenInputs();
    scheduleCreateDraftAutosave();
  });
  emailNotifyCustomInput.addEventListener('change', syncScheduleHiddenInputs);
}
setEmailRecipientMode('custom');

	    function filterSystemUserRows() {
	      const keyword = systemUserSearchInput instanceof HTMLInputElement ? systemUserSearchInput.value.trim().toLowerCase() : '';
	      Array.from(document.querySelectorAll('[data-system-user-row]')).forEach((row) => {
	        if (!(row instanceof HTMLElement)) return;
	        const roleText = t(systemRoleKey(row.dataset.systemRole || '')).toLowerCase();
	        const statusText = t(systemStatusKey(row.dataset.systemStatus || '')).toLowerCase();
	        const searchText = `${row.dataset.systemSearch || ''} ${roleText} ${statusText}`.toLowerCase();
	        const matchesKeyword = !keyword || (window.GXUI?.matches ? window.GXUI.matches(searchText, keyword) : searchText.includes(keyword));
	        const shouldShow = matchesKeyword;
	        row.hidden = !shouldShow;
    const detailRow = row.nextElementSibling;
    if (detailRow instanceof HTMLTableRowElement && detailRow.matches('[data-system-api-detail]')) {
      detailRow.hidden = !shouldShow || !detailRow.classList.contains('is-open');
    }
  });
  if (systemExpandedDetail instanceof HTMLTableRowElement && systemExpandedOwner instanceof HTMLTableRowElement) {
    systemExpandedDetail.hidden = systemExpandedOwner.hidden;
  }
}

	    if (systemUserSearchInput instanceof HTMLInputElement) {
	      systemUserSearchInput.addEventListener('input', filterSystemUserRows);
	    }
	    document.querySelectorAll('[data-system-email-cell]').forEach((cell) => {
	      cell.addEventListener('dblclick', () => {
	        if (!(cell instanceof HTMLTableCellElement) || cell.querySelector('input')) return;
    const row = cell.closest('[data-system-user-row]');
    const username = row ? String(row.dataset.systemUsername || '').trim() : '';
    if (!username) return;
    const previousEmail = String(cell.dataset.systemEmail || '').trim();
    const input = document.createElement('input');
    input.className = 'system-email-edit';
    input.type = 'email';
    input.value = previousEmail;
    input.placeholder = t('emailAddressPlaceholder');
    cell.classList.add('is-editing');
    cell.textContent = '';
    cell.appendChild(input);
    input.focus();
    input.select();

    let isSaving = false;
    const finishEdit = async (shouldSave) => {
      if (isSaving) return;
      const nextEmail = input.value.trim();
      if (!shouldSave) {
        cell.classList.remove('is-editing');
        cell.textContent = previousEmail || '-';
        return;
      }
      if (nextEmail && !input.checkValidity()) {
        input.reportValidity();
        return;
      }
      isSaving = true;
      input.disabled = true;
      const formData = new FormData();
      formData.append('username', username);
      formData.append('email', nextEmail);
      try {
        const response = await fetch('/api/system/users/email', { method: 'POST', body: formData });
        const payload = await parseJsonResponse(response);
        if (!response.ok || !payload.ok) throw new Error(payload.error || t('emailUpdateFailed'));
        const emailLabel = payload.email_label || '-';
        cell.dataset.systemEmail = payload.email || '';
        cell.classList.remove('is-editing');
        cell.textContent = emailLabel;
        if (row instanceof HTMLElement) {
          row.dataset.systemSearch = `${row.dataset.systemUsername || ''} ${emailLabel} ${row.children[2]?.textContent || ''} ${row.dataset.systemRole || ''} ${row.dataset.systemStatus || ''}`.toLowerCase();
        }
        if (String(username || '').trim().toLowerCase() === String(currentUserStorageKey || '').trim().toLowerCase()) {
          currentUserRegisteredEmail = String(payload.email || '').trim();
          setEmailRecipientMode(currentEmailRecipientMode());
          syncScheduleHiddenInputs();
        }
      } catch (error) {
        cell.classList.remove('is-editing');
        cell.textContent = previousEmail || '-';
        setText(exportFeedback, error instanceof Error ? t(error.message) : t('emailUpdateFailed'));
      }
    };
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        finishEdit(true);
      } else if (event.key === 'Escape') {
        event.preventDefault();
        finishEdit(false);
      }
    });
	        input.addEventListener('blur', () => finishEdit(true));
	      });
	    });
	    document.querySelectorAll('[data-system-department-cell]').forEach((cell) => {
	      cell.addEventListener('dblclick', () => {
	        if (!(cell instanceof HTMLTableCellElement) || cell.querySelector('input')) return;
    const row = cell.closest('[data-system-user-row]');
    const username = row ? String(row.dataset.systemUsername || '').trim() : '';
    if (!username) return;
    const previousDepartment = String(cell.dataset.systemDepartment || '').trim();
    const input = document.createElement('input');
    input.className = 'system-department-edit';
    input.type = 'text';
    input.value = previousDepartment;
    input.placeholder = t('departmentPlaceholder');
    cell.classList.add('is-editing');
    cell.textContent = '';
    cell.appendChild(input);
    input.focus();
    input.select();

    let isSaving = false;
    const finishEdit = async (shouldSave) => {
      if (isSaving) return;
      const nextDepartment = input.value.trim();
      if (!shouldSave) {
        cell.classList.remove('is-editing');
        cell.textContent = previousDepartment || '-';
        return;
      }
      isSaving = true;
      input.disabled = true;
      const formData = new FormData();
      formData.append('username', username);
      formData.append('department', nextDepartment);
      try {
        const response = await fetch('/api/system/users/department', { method: 'POST', body: formData });
        const payload = await parseJsonResponse(response);
        if (!response.ok || !payload.ok) throw new Error(payload.error || t('departmentUpdateFailed'));
        const departmentLabel = payload.department_label || '-';
        cell.dataset.systemDepartment = payload.department || '';
        cell.classList.remove('is-editing');
        cell.textContent = departmentLabel;
        if (row instanceof HTMLElement) {
          row.dataset.systemSearch = `${row.dataset.systemUsername || ''} ${row.children[1]?.textContent || ''} ${departmentLabel} ${row.dataset.systemRole || ''} ${row.dataset.systemStatus || ''}`.toLowerCase();
        }
        refreshSystemFilteredAnalytics({ force: true });
      } catch (error) {
        cell.classList.remove('is-editing');
        cell.textContent = previousDepartment || '-';
        setText(exportFeedback, error instanceof Error ? t(error.message) : t('departmentUpdateFailed'));
      }
    };
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        finishEdit(true);
      } else if (event.key === 'Escape') {
        event.preventDefault();
        finishEdit(false);
      }
    });
	        input.addEventListener('blur', () => finishEdit(true));
	      });
	    });
// Passwords are never shown. Double-click the cell to set a new one (input starts empty).
function systemPasswordCellLabel(isSet) {
  return isSet ? t('passwordIsSet') : t('passwordNotSet');
}
document.querySelectorAll('[data-system-password-cell]').forEach((cell) => {
  const edit = cell.querySelector('[data-edit-system-password]');
  const status = cell.querySelector('[data-i18n]');
  const feedback = cell.querySelector('.system-password-feedback');
  edit?.addEventListener('click', () => {
    const username = String(cell.closest('[data-system-user-row]')?.dataset.systemUsername || '').trim();
    if (!username || cell.classList.contains('is-editing')) return;
    const editor = document.createElement('div');
    editor.className = 'system-password-editor';
    const input = document.createElement('input');
    input.className = 'system-password-edit';
    input.type = 'password';
    input.autocomplete = 'new-password';
    input.required = true;
    input.minLength = 6;
    input.placeholder = t('newPasswordPlaceholder');
    input.setAttribute('aria-label', t('newPasswordPlaceholder') + ' · ' + username);
    const save = document.createElement('button');
    save.className = 'system-password-action';
    save.type = 'button';
    save.textContent = tWithFallback('save', {}, i18nState.language === 'en-US' ? 'Save' : '保存');
    const cancel = document.createElement('button');
    cancel.className = 'system-password-action';
    cancel.type = 'button';
    cancel.textContent = t('cancel');
    editor.append(input, save, cancel);
    edit.before(editor);
    edit.hidden = true;
    feedback.textContent = '';
    cell.classList.add('is-editing');
    input.focus();

    function closeEditor() {
      editor.remove();
      cell.classList.remove('is-editing');
      edit.hidden = false;
      edit.focus();
    }

    async function savePassword() {
      if (save.disabled) return;
      if (input.value.length < 6) {
        input.setCustomValidity(t('passwordMinLength'));
        input.reportValidity();
        input.setCustomValidity('');
        return;
      }
      const formData = new FormData();
      formData.append('username', username);
      formData.append('password', input.value);
      input.disabled = save.disabled = cancel.disabled = true;
      try {
        const response = await fetch('/api/system/users/password', { method: 'POST', body: formData });
        const payload = await parseJsonResponse(response);
        if (!response.ok || !payload.ok) throw new Error(payload.error || t('passwordUpdateFailed'));
        cell.dataset.systemPasswordSet = '1';
        status.dataset.i18n = 'passwordIsSet';
        status.textContent = systemPasswordCellLabel(true);
        closeEditor();
        feedback.textContent = t('passwordUpdatedShort');
        if (payload.should_relogin) window.location.href = payload.redirect_url || '/login';
      } catch (error) {
        feedback.textContent = error.message || t('passwordUpdateFailed');
        input.disabled = save.disabled = cancel.disabled = false;
        input.focus();
      }
    }

    save.addEventListener('click', savePassword);
    cancel.addEventListener('click', closeEditor);
    editor.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && event.target === input) {
        event.preventDefault();
        savePassword();
      } else if (event.key === 'Escape' && !save.disabled) {
        event.preventDefault();
        closeEditor();
      }
    });
  });
});
	    document.querySelectorAll('[data-system-api-toggle]').forEach((toggle) => {
  toggle.addEventListener('click', () => {
    const row = toggle.closest('[data-system-user-row]');
    const detailRow = row ? row.nextElementSibling : null;
    if (!(detailRow instanceof HTMLTableRowElement) || !detailRow.matches('[data-system-api-detail]')) return;
    const shouldOpen = !detailRow.classList.contains('is-open');
    toggle.classList.toggle('is-open', shouldOpen);
    toggle.setAttribute('aria-expanded', String(shouldOpen));
    if (shouldOpen) {
      detailRow.hidden = false;
      window.requestAnimationFrame(() => detailRow.classList.add('is-open'));
    } else {
      detailRow.classList.remove('is-open');
      window.setTimeout(() => {
        if (!detailRow.classList.contains('is-open')) detailRow.hidden = true;
      }, 320);
    }
  });
});
document.querySelectorAll('[data-system-api-key-cell]').forEach((cell) => {
  cell.addEventListener('dblclick', () => {
    if (!(cell instanceof HTMLElement) || cell.querySelector('input')) return;
    const detailRow = cell.closest('[data-system-api-detail]');
    const row = detailRow ? detailRow.previousElementSibling : null;
    const username = row instanceof HTMLElement ? String(row.dataset.systemUsername || '').trim() : '';
    const provider = String(cell.dataset.systemProvider || '').trim();
    if (!username || !provider) return;
    const isProtectedKey = cell.dataset.systemApiKeyProtected === '1';
    const previousKey = String(cell.dataset.systemApiKey || '').trim();
    const previousConfigured = isProtectedKey
      ? !['', t('notConfigured'), '未配置', 'Not Configured'].includes(String(cell.textContent || '').trim())
      : Boolean(previousKey);
    const input = document.createElement('input');
    input.className = 'system-api-key-edit secret-input is-masked';
    input.type = 'password';
    input.autocomplete = 'off';
    input.setAttribute('data-lpignore', 'true');
    input.setAttribute('data-1p-ignore', '');
    input.setAttribute('spellcheck', 'false');
    input.value = isProtectedKey ? '' : previousKey;
    input.placeholder = isProtectedKey ? '输入新 API Key；留空回车清空；Esc 取消' : t('apiKeyPlaceholder');
    cell.classList.add('is-editing');
    cell.textContent = '';
    cell.appendChild(input);
    input.focus();
    input.select();

    let isSaving = false;
    const finishEdit = async (shouldSave, source = '') => {
      if (isSaving) return;
      const nextKey = input.value.trim();
      const protectedDeleteRequested = isProtectedKey && (nextKey === '-' || (!nextKey && source === 'enter'));
      if (isProtectedKey && shouldSave && !nextKey && source !== 'enter') shouldSave = false;
      if (!shouldSave) {
        cell.classList.remove('is-editing');
        cell.textContent = previousConfigured ? displayApiKeyLabel(maskedApiKeyPlaceholder) : t('notConfigured');
        return;
      }
      isSaving = true;
      input.disabled = true;
      const formData = new FormData();
      formData.append('username', username);
      formData.append('provider', provider);
      formData.append('api_key', protectedDeleteRequested ? '' : nextKey);
      try {
        const response = await fetch('/api/system/users/api-key', { method: 'POST', body: formData });
        const payload = await parseJsonResponse(response);
        if (!response.ok || !payload.ok) throw new Error(payload.error || t('apiKeyUpdateFailed'));
        if (String(username || '').trim().toLowerCase() === String(currentUserStorageKey || '').trim().toLowerCase()) {
          syncCurrentUserConfigVersion(payload);
        }
        const detail = payload.detail && typeof payload.detail === 'object' ? payload.detail : {};
        const isConfiguredAfterSave = Object.prototype.hasOwnProperty.call(detail, 'api_key_configured')
          ? Boolean(detail.api_key_configured)
          : Boolean(payload.api_key || (!protectedDeleteRequested && nextKey));
        cell.dataset.systemApiKey = isConfiguredAfterSave ? (payload.api_key || '') : '';
        cell.classList.remove('is-editing');
        cell.textContent = isConfiguredAfterSave ? displayApiKeyLabel(payload.api_key || maskedApiKeyPlaceholder) : t('notConfigured');
        const overviewItems = Array.isArray(payload.overview) ? payload.overview : [];
        overviewItems.forEach((item) => {
          const providerClass = item.provider;
          const target = row instanceof HTMLElement ? row.querySelector(`.system-provider-mark.${providerClass}`) : null;
          if (target) setText(target, `${item.label} ${item.configured}/${item.total}`);
        });
        const currentUser = String(currentUserStorageKey || '').trim().toLowerCase();
        if (String(username || '').trim().toLowerCase() === currentUser) {
          syncProviderApiKeyEverywhere(provider, isProtectedKey && isConfiguredAfterSave ? maskedApiKeyPlaceholder : (payload.api_key || ''));
        }
      } catch (error) {
        cell.classList.remove('is-editing');
        cell.textContent = previousConfigured ? displayApiKeyLabel(previousKey || maskedApiKeyPlaceholder) : t('notConfigured');
        setText(exportFeedback, error instanceof Error ? t(error.message) : t('apiKeyUpdateFailed'));
      }
    };
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        finishEdit(true, 'enter');
      } else if (event.key === 'Escape') {
        event.preventDefault();
        finishEdit(false, 'escape');
      }
    });
    input.addEventListener('blur', () => finishEdit(true, 'blur'));
  });
});
document.querySelectorAll('[data-system-token-limit-cell]').forEach((cell) => {
  cell.addEventListener('dblclick', () => {
    if (!(cell instanceof HTMLElement) || cell.querySelector('input')) return;
    const detailRow = cell.closest('[data-system-api-detail]');
    const row = detailRow ? detailRow.previousElementSibling : null;
    const username = row instanceof HTMLElement ? String(row.dataset.systemUsername || '').trim() : '';
    const provider = String(cell.dataset.systemProvider || '').trim();
    if (!username || !provider) return;
    const previousLimit = String(cell.dataset.systemTokenLimit || '').trim();
    const prefix = document.createElement('span');
    prefix.className = 'system-token-limit-edit-prefix';
    prefix.textContent = `${t('tokenDailyLimit')}：`;
    const suffix = document.createElement('span');
    suffix.className = 'system-token-limit-edit-suffix';
    suffix.textContent = ' Tokens';
    const input = document.createElement('input');
    input.className = 'system-token-limit-edit';
    input.type = 'text';
    input.inputMode = 'numeric';
    input.autocomplete = 'off';
    input.value = previousLimit ? previousLimit : '';
    input.placeholder = 'Tokens';
    cell.textContent = '';
    cell.appendChild(prefix);
    cell.appendChild(input);
    cell.appendChild(suffix);
    input.focus();
    input.select();

    let isSaving = false;
    const renderLimit = (label, value) => {
      cell.dataset.systemTokenLimit = String(value ?? 0);
      cell.textContent = `${t('tokenDailyLimit')}：${label || '0 Tokens'}`;
    };
    const finishEdit = async (shouldSave) => {
      if (isSaving) return;
      const nextLimit = input.value.trim();
      if (!shouldSave) {
        renderLimit(`${Number(previousLimit || 0).toLocaleString()} Tokens`, previousLimit || 0);
        return;
      }
      isSaving = true;
      input.disabled = true;
      const formData = new FormData();
      formData.append('username', username);
      formData.append('provider', provider);
      formData.append('token_daily_limit', nextLimit);
      try {
        const response = await fetch('/api/system/users/token-daily-limit', { method: 'POST', body: formData });
        const payload = await parseJsonResponse(response);
        if (!response.ok || !payload.ok) throw new Error(payload.error || t('apiKeyUpdateFailed'));
        if (String(username || '').trim().toLowerCase() === String(currentUserStorageKey || '').trim().toLowerCase()) {
          syncCurrentUserConfigVersion(payload);
        }
        renderLimit(payload.token_daily_limit || '-', payload.token_daily_limit_value || 0);
        renderApiTokenQuotaVisuals(provider);
        refreshSystemTokenDashboard();
        enforceTokenLimitModelTestStates(provider);
      } catch (error) {
        renderLimit(`${Number(previousLimit || 0).toLocaleString()} Tokens`, previousLimit || 0);
        setText(exportFeedback, error instanceof Error ? t(error.message) : t('apiKeyUpdateFailed'));
      }
    };
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        finishEdit(true);
      } else if (event.key === 'Escape') {
        event.preventDefault();
        finishEdit(false);
      }
    });
    input.addEventListener('blur', () => finishEdit(true));
  });
});
document.querySelectorAll('[data-system-role-toggle]').forEach((button) => {
  button.addEventListener('click', async () => {
    const row = button.closest('[data-system-user-row]');
    const username = row ? String(row.dataset.systemUsername || '').trim() : '';
    if (!username || !(button instanceof HTMLButtonElement) || button.disabled) return;
    if (row.dataset.systemFixedAdmin === '1') return;
    const currentRole = normalizeSystemRoleValue(button.getAttribute('data-system-role-value') || row.dataset.systemRole || button.textContent);
    const nextRole = currentRole === 'user' ? 'power_user' : (currentRole === 'power_user' ? 'admin' : 'user');
    button.disabled = true;
    const formData = new FormData();
    formData.append('username', username);
    formData.append('role', nextRole);
    try {
      const response = await fetch('/api/system/users/role', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('roleUpdateFailed'));
      const payloadRole = normalizeSystemRoleValue(payload.role || payload.role_label);
      const roleLabel = payload.role_label || (payloadRole === 'admin' ? '管理员' : (payloadRole === 'power_user' ? '高级用户' : '普通用户'));
      row.dataset.systemRole = roleLabel;
      row.dataset.systemSearch = `${row.dataset.systemUsername || ''} ${row.children[1]?.textContent || ''} ${row.children[2]?.textContent || ''} ${roleLabel} ${row.dataset.systemStatus || ''}`.toLowerCase();
      button.setAttribute('data-system-role-value', payloadRole);
      button.classList.toggle('user', payloadRole === 'user');
      button.classList.toggle('power-user', payloadRole === 'power_user');
      setText(button, t(systemRoleKey(payloadRole)));
      filterSystemUserRows();
    } catch (error) {
      setText(exportFeedback, error instanceof Error ? t(error.message) : t('roleUpdateFailed'));
    } finally {
      button.disabled = false;
    }
  });
});
if (systemAddUserButton instanceof HTMLButtonElement) {
  systemAddUserButton.addEventListener('click', () => {
    const targetUrl = systemAddUserButton.dataset.addUserUrl || '/setup-admin';
    window.location.href = urlWithAuthSession(targetUrl);
  });
}

document.querySelectorAll('[data-system-status-toggle]').forEach((button) => {
  button.addEventListener('click', async () => {
    const row = button.closest('[data-system-user-row]');
    const username = row ? String(row.dataset.systemUsername || '').trim() : '';
    if (!username || !(button instanceof HTMLButtonElement)) return;
    if (row.dataset.systemFixedAdmin === '1') return;
    const nextStatus = row.dataset.systemStatus === '启用' ? 'disabled' : 'enabled';
    button.disabled = true;
    const formData = new FormData();
    formData.append('username', username);
    formData.append('status', nextStatus);
    try {
      const response = await fetch('/api/system/users/status', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('statusUpdateFailed'));
      const statusLabel = payload.status_label || (payload.status === 'disabled' ? '禁用' : '启用');
      row.dataset.systemStatus = statusLabel;
      row.dataset.systemSearch = `${row.dataset.systemUsername || ''} ${row.children[1]?.textContent || ''} ${row.children[2]?.textContent || ''} ${row.dataset.systemRole || ''} ${statusLabel}`.toLowerCase();
      button.setAttribute('data-system-status-value', payload.status || (statusLabel === '禁用' ? 'disabled' : 'enabled'));
      button.classList.toggle('disabled', payload.status === 'disabled');
      setText(button, t(systemStatusKey(payload.status || statusLabel)));
      filterSystemUserRows();
    } catch (error) {
      setText(exportFeedback, error instanceof Error ? t(error.message) : t('statusUpdateFailed'));
    } finally {
      button.disabled = false;
    }
  });
});

function showDeleteUserModal(row) {
  if (!(deleteUserModal instanceof HTMLElement) || !(row instanceof HTMLElement)) return;
  pendingDeleteUserRow = row;
  const nameCell = row.querySelector('.system-user-name-cell');
  const avatarText = nameCell ? String(nameCell.querySelector('.system-avatar-small')?.textContent || '?').trim() : '?';
  const nameText = nameCell ? String(nameCell.querySelector('span:last-child')?.textContent || row.dataset.systemUsername || '').trim() : '';
  const emailText = String(row.children[1]?.textContent || '-').trim();
  setText(deleteUserAvatar, avatarText || '?');
  setText(deleteUserName, nameText || row.dataset.systemUsername || '-');
  setText(deleteUserEmail, emailText || '-');
  setText(deleteUserError, '');
  deleteUserModal.classList.remove('hidden');
  if (deleteUserCancel instanceof HTMLButtonElement) deleteUserCancel.focus({ preventScroll: true });
}

function hideDeleteUserModal() {
  if (deleteUserModal instanceof HTMLElement) deleteUserModal.classList.add('hidden');
  pendingDeleteUserRow = null;
  setText(deleteUserError, '');
  if (deleteUserConfirm instanceof HTMLButtonElement) deleteUserConfirm.disabled = false;
}

document.querySelectorAll('[data-system-delete-user]').forEach((button) => {
  button.addEventListener('click', () => {
    const row = button.closest('[data-system-user-row]');
    if (row instanceof HTMLElement) showDeleteUserModal(row);
  });
});
[deleteUserClose, deleteUserCancel].forEach((button) => {
  if (button instanceof HTMLButtonElement) button.addEventListener('click', hideDeleteUserModal);
});
if (deleteUserModal instanceof HTMLElement) {
  deleteUserModal.addEventListener('click', (event) => {
    if (event.target === deleteUserModal) hideDeleteUserModal();
  });
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && deleteUserModal instanceof HTMLElement && !deleteUserModal.classList.contains('hidden')) {
    hideDeleteUserModal();
  }
});
if (deleteUserConfirm instanceof HTMLButtonElement) {
  deleteUserConfirm.addEventListener('click', async () => {
    const row = pendingDeleteUserRow;
    const username = row instanceof HTMLElement ? String(row.dataset.systemUsername || '').trim() : '';
    if (!username) return;
    deleteUserConfirm.disabled = true;
    setText(deleteUserError, '');
    const formData = new FormData();
    formData.append('username', username);
    try {
	          const response = await fetch('/api/system/users/delete', { method: 'POST', body: formData });
	          const payload = await parseJsonResponse(response);
	          if (!response.ok || !payload.ok) throw new Error(payload.error || t('deleteUserFailed'));
	          const detailRow = row.nextElementSibling;
      if (detailRow instanceof HTMLTableRowElement && detailRow.matches('[data-system-api-detail]')) detailRow.remove();
      row.remove();
      hideDeleteUserModal();
      await refreshSystemUserFilterOptions();
      refreshSystemTokenDashboard();
      filterSystemUserRows();
    } catch (error) {
      setText(deleteUserError, error instanceof Error ? t(error.message) : t('deleteUserFailed'));
    } finally {
      deleteUserConfirm.disabled = false;
    }
  });
}

[deleteTaskClose, deleteTaskCancel].forEach((button) => {
  if (button instanceof HTMLButtonElement) button.addEventListener('click', hideDeleteTaskModal);
});
if (deleteTaskModal instanceof HTMLElement) {
  deleteTaskModal.addEventListener('click', (event) => {
    if (event.target === deleteTaskModal) hideDeleteTaskModal();
  });
}
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && deleteTaskModal instanceof HTMLElement && !deleteTaskModal.classList.contains('hidden')) {
    hideDeleteTaskModal();
  }
});
if (deleteTaskConfirm instanceof HTMLButtonElement) {
  deleteTaskConfirm.addEventListener('click', async () => {
    const button = pendingDeleteTaskButton;
    if (!(button instanceof HTMLButtonElement)) return;
    deleteTaskConfirm.disabled = true;
    setText(deleteTaskError, '');
    hideDeleteTaskModal();
    try {
      if (await GXUI.confirmLater(button)) await deleteTaskTableRow(button);
    } catch (error) {
      pendingDeleteTaskButton = button;
      renderPendingDeleteTaskModal();
      if (deleteTaskModal instanceof HTMLElement) deleteTaskModal.classList.remove('hidden');
      setText(deleteTaskError, error instanceof Error ? error.message : '删除任务失败，请稍后重试。');
    } finally {
      deleteTaskConfirm.disabled = false;
    }
  });
}

if (createBrandAddButton instanceof HTMLButtonElement) {
  createBrandAddButton.addEventListener('click', addCreateBrandFromForm);
}
if (createBrandResetButton instanceof HTMLButtonElement) {
  createBrandResetButton.addEventListener('click', resetCreateBrandForm);
}
function setBrandPresetDropdown(open) {
  if (!(brandPresetPicker instanceof HTMLElement) || !(brandPresetTrigger instanceof HTMLButtonElement) || !(brandPresetDropdown instanceof HTMLElement)) return;
  brandPresetDropdown.hidden = !open;
  brandPresetPicker.classList.toggle('is-layer-active', open);
  brandPresetTrigger.setAttribute('aria-expanded', open ? 'true' : 'false');
}
function syncBrandPresetSelection() {
  brandPresetOptions.forEach((option) => {
    const selected = option.dataset.presetValue === selectedBrandPreset;
    option.classList.toggle('is-selected', selected);
    option.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  const selectedOption = brandPresetOptions.find((option) => option.dataset.presetValue === selectedBrandPreset);
  const titleNode = selectedOption?.querySelector('.brand-preset-option-title [data-i18n]');
  if (brandPresetTriggerLabel instanceof HTMLElement && titleNode instanceof HTMLElement) {
    const key = titleNode.getAttribute('data-i18n') || '';
    brandPresetTriggerLabel.setAttribute('data-i18n', key || 'selectPresetConfig');
    brandPresetTriggerLabel.textContent = key ? t(key) : (titleNode.textContent || t('selectPresetConfig'));
  }
}

function currentPresetCountryDefaults(countryCode = selectedCreateCountryCode(), presetType = selectedBrandPreset) {
  const normalizedCountry = String(countryCode || '').trim();
  const normalizedPreset = String(presetType || 'ecommerce_nps').trim() || 'ecommerce_nps';
  return createTaskCountryPresetDefaults?.[normalizedCountry]?.[normalizedPreset] || null;
}

// 首页只带各国平台列表；映射默认值（原来塞在页面里近 800 KB）在页面空闲时取一次并入缓存。
// 取到之前切国家照旧走单国接口，只是映射区会晚一点出来。
let createTaskPresetMappingsRequest = null;
function loadCreateTaskPresetMappings() {
  if (createTaskPresetMappingsRequest) return createTaskPresetMappingsRequest;
  createTaskPresetMappingsRequest = fetch(urlWithAuthSession('/api/create-task/preset-defaults-all'), { cache: 'no-store' })
    .then((response) => (response.ok ? response.json() : null))
    .then((payload) => {
      const defaults = payload && payload.ok !== false ? payload.defaults : null;
      if (!defaults || typeof defaults !== 'object') throw new Error('Load preset defaults failed');
      Object.entries(defaults).forEach(([countryCode, presets]) => {
        if (!presets || typeof presets !== 'object') return;
        const target = createTaskCountryPresetDefaults[countryCode] || (createTaskCountryPresetDefaults[countryCode] = {});
        Object.entries(presets).forEach(([presetType, value]) => {
          if (value && typeof value === 'object') target[presetType] = { ...(target[presetType] || {}), ...value };
        });
      });
    })
    .catch(() => {
      createTaskPresetMappingsRequest = null;
    });
  return createTaskPresetMappingsRequest;
}
window.addEventListener('load', () => {
  window.setTimeout(() => {
    if (typeof window.requestIdleCallback === 'function') window.requestIdleCallback(() => loadCreateTaskPresetMappings(), { timeout: 4000 });
    else loadCreateTaskPresetMappings();
  }, 800);
}, { once: true });

function defaultPresetPlatforms(countryCode = selectedCreateCountryCode(), presetType = selectedBrandPreset) {
  const normalizedCountry = String(countryCode || '').trim();
  const normalizedPreset = String(presetType || 'ecommerce_nps').trim() || 'ecommerce_nps';
  if (
    presetPlatformOptionsOverride
    && presetPlatformOptionsOverride.countryCode === normalizedCountry
    && presetPlatformOptionsOverride.presetType === normalizedPreset
    && Array.isArray(presetPlatformOptionsOverride.platforms)
  ) {
    return presetPlatformOptionsOverride.platforms;
  }
  const defaults = currentPresetCountryDefaults(countryCode, presetType);
  if (defaults && Array.isArray(defaults.platforms)) return defaults.platforms;
  return [];
}

async function applyPresetCountryMappingDefaults(options = {}) {
  if (isRestoringTaskConfig) return;
  const countryCode = selectedCreateCountryCode();
  if (!countryCode) {
    resetCurrentTaskMappingState();
    syncMappingCountryContext();
    return;
  }
  resetCurrentTaskMappingState();
  void loadCreateTaskPresetMappings();
  const presetType = selectedBrandPreset || 'ecommerce_nps';
  const requestCountryCode = countryCode;
  const requestPresetType = presetType;
  const cachedDefaults = currentPresetCountryDefaults(countryCode, presetType);
  if (cachedDefaults && (cachedDefaults.mapping_config || cachedDefaults.mapping_visual_state)) {
    if (cachedDefaults.mapping_config) setCurrentTaskMappingConfig(cachedDefaults.mapping_config);
    if (cachedDefaults.mapping_visual_state) renderMappingVisualState(cachedDefaults.mapping_visual_state);
    updateMappingTemplateDownloadUrl(countryCode);
  }
  try {
    const params = new URLSearchParams({ country_code: countryCode, preset_type: presetType });
    const response = await fetch(urlWithAuthSession(`/api/create-task/preset-defaults?${params.toString()}`), { cache: 'no-store' });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.ok === false) throw new Error(payload.error || 'Load preset defaults failed');
    if (selectedCreateCountryCode() !== requestCountryCode || (selectedBrandPreset || 'ecommerce_nps') !== requestPresetType) return;
    if (Array.isArray(payload.platforms)) {
      presetPlatformOptionsOverride = { countryCode, presetType, platforms: payload.platforms };
      renderCreatePlatformCards();
    }
    if (payload.task_mapping_config || payload.mapping_config) setCurrentTaskMappingConfig(payload.task_mapping_config || payload.mapping_config);
    if (renderMappingVisualState(payload.mapping_visual_state)) {
      updateMappingTemplateDownloadUrl(countryCode);
      return;
    }
  } catch (error) {
    console.warn(error instanceof Error ? error.message : 'Load preset defaults failed');
  }
  if (selectedCreateCountryCode() !== requestCountryCode || (selectedBrandPreset || 'ecommerce_nps') !== requestPresetType) return;
  await refreshMappingVisual(countryCode).catch((error) => {
    console.warn(error instanceof Error ? error.message : 'Refresh mapping failed');
  });
}

function applyPresetCountryDefaults(options = {}) {
  renderCreatePlatformCards();
  void applyPresetCountryMappingDefaults(options);
  syncCreateTaskConfigurationToCrawlForm();
  if (!options.skipAutosave && !isRestoringTaskConfig) scheduleCreateDraftAutosave();
}

if (brandPresetTrigger instanceof HTMLButtonElement) {
  brandPresetTrigger.addEventListener('click', (event) => {
    event.stopPropagation();
    const isOpen = brandPresetDropdown instanceof HTMLElement && !brandPresetDropdown.hidden;
    if (!isOpen && typeof setCreateAiModelDropdown === 'function') setCreateAiModelDropdown(false);
    setBrandPresetDropdown(!isOpen);
  });
}
if (brandPresetDropdown instanceof HTMLElement) {
  brandPresetDropdown.addEventListener('click', (event) => {
    event.stopPropagation();
    const option = event.target && event.target.closest ? event.target.closest('.brand-preset-option[data-preset-value]') : null;
    if (!(option instanceof HTMLElement)) return;
    selectedBrandPreset = option.dataset.presetValue || selectedBrandPreset;
    syncBrandPresetSelection();
    setBrandPresetDropdown(false);
    applyPresetCountryDefaults();
  });
}
document.addEventListener('click', (event) => {
  if (!(brandPresetPicker instanceof HTMLElement) || brandPresetPicker.contains(event.target)) return;
  setBrandPresetDropdown(false);
});
syncBrandPresetSelection();
if (createBrandNameInput instanceof HTMLTextAreaElement) {
  createBrandNameInput.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault();
      addCreateBrandFromForm();
    }
  });
}
if (createAddedBrandGrid) {
  createAddedBrandGrid.addEventListener('click', (event) => {
    const deleteButton = event.target && event.target.closest ? event.target.closest('[data-added-brand-delete]') : null;
    if (deleteButton instanceof HTMLElement) {
      event.preventDefault();
      event.stopPropagation();
      deleteAddedBrandByName(deleteButton.dataset.addedBrandDelete || '');
      return;
    }
    const card = event.target && event.target.closest ? event.target.closest('[data-added-brand-value]') : null;
    if (!(card instanceof HTMLElement)) return;
    const input = findAddedBrandInput(card.dataset.addedBrandValue || '');
    if (!(input instanceof HTMLInputElement)) return;
    input.checked = !input.checked;
    card.classList.toggle('is-selected', input.checked);
    card.setAttribute('aria-pressed', input.checked ? 'true' : 'false');
    const check = card.querySelector('.platform-check');
    if (check) check.textContent = input.checked ? '✓' : '';
    syncDeleteBrandButtonState();
    syncCreateBrandPreview();
    scheduleCreateDraftAutosave();
  });
  createAddedBrandGrid.addEventListener('keydown', (event) => {
    const deleteButton = event.target && event.target.closest ? event.target.closest('[data-added-brand-delete]') : null;
    if (deleteButton instanceof HTMLElement) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      event.stopPropagation();
      deleteAddedBrandByName(deleteButton.dataset.addedBrandDelete || '');
      return;
    }
    const card = event.target && event.target.closest ? event.target.closest('[data-added-brand-value]') : null;
    if (!(card instanceof HTMLElement) || event.target !== card) return;
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    const input = findAddedBrandInput(card.dataset.addedBrandValue || '');
    if (!(input instanceof HTMLInputElement)) return;
    input.checked = !input.checked;
    card.classList.toggle('is-selected', input.checked);
    card.setAttribute('aria-pressed', input.checked ? 'true' : 'false');
    const check = card.querySelector('.platform-check');
    if (check) check.textContent = input.checked ? '✓' : '';
    syncDeleteBrandButtonState();
    syncCreateBrandPreview();
    scheduleCreateDraftAutosave();
  });
}
function flagCodeForCreateRangeCountry(code) {
  const normalized = String(code || '').trim().toLowerCase();
  return createRangeCountryFlagMap[normalized] || (normalized.length === 2 ? normalized : '');
}

function createRangeCountryDisplayLabel(countryOrCode, fallbackLabel = '') {
  const code = typeof countryOrCode === 'object' && countryOrCode !== null
    ? String(countryOrCode.code || '').trim()
    : String(countryOrCode || '').trim();
  const storedLabel = typeof countryOrCode === 'object' && countryOrCode !== null
    ? String(countryOrCode.label || '').trim()
    : '';
  const option = code ? createRangeCountryOptions.find((item) => item.dataset.countryCode === code) : null;
  const rawLabel = storedLabel || String(fallbackLabel || '').trim() || (option && option.dataset.countryLabel) || code;
  return translateCountryLabel(rawLabel);
}

function renderCreateRangeCountryOptionLabels() {
  createRangeCountryOptions.forEach((option) => {
    const labelNode = option.querySelector('span');
    if (labelNode) labelNode.textContent = createRangeCountryDisplayLabel(option.dataset.countryCode || '', option.dataset.countryLabel || option.textContent.trim());
  });
}

function renderCreateRangeCountries() {
  if (!createRangeCountryChipList) return;
  createRangeCountryChipList.innerHTML = '';
  createRangeSelectedCountries.forEach((country) => {
    const flagCode = flagCodeForCreateRangeCountry(country.code);
    const chip = document.createElement('span');
    chip.className = 'range-country-chip';
    chip.innerHTML = `${flagCode ? `<img src="https://flagcdn.com/w40/${flagCode}.png" alt="">` : ''}<span></span>`;
    const labelNode = chip.querySelector('span');
    if (labelNode) labelNode.textContent = createRangeCountryDisplayLabel(country);
    const img = chip.querySelector('img');
    if (img) img.addEventListener('error', () => { img.hidden = true; });
    createRangeCountryChipList.appendChild(chip);
  });
  renderCreateRangeCountryOptionLabels();
  createRangeCountryOptions.forEach((option) => {
    const isSelected = createRangeSelectedCountries.some((country) => country.code === option.dataset.countryCode);
    option.classList.toggle('is-selected', isSelected);
    option.setAttribute('aria-selected', isSelected ? 'true' : 'false');
  });
  const selectedCountry = createRangeSelectedCountries[0];
  const countrySelect = document.getElementById('user-country-select');
  if (selectedCountry && countrySelect instanceof HTMLSelectElement) {
    countrySelect.value = selectedCountry.code;
  }
  syncMappingCountryContext({ refresh: true });
  if (createRangeCountryPlaceholder) createRangeCountryPlaceholder.hidden = createRangeSelectedCountries.length > 0;
  syncCreateRangeCountryPreview();
  syncCreateLanguagePreview();
}

function syncCreateRangeCountryPreview() {
  const selectedCountry = createRangeSelectedCountries[0];
  if (!selectedCountry || !selectedCountry.code) {
    createRangeCountryPreviewNodes.forEach((node) => {
      node.textContent = t('pleaseSelectCountryRegion');
      node.classList.add('is-placeholder');
    });
    return;
  }
  const code = selectedCountry.code;
  const option = createRangeCountryOptions.find((item) => item.dataset.countryCode === code);
  const label = createRangeCountryDisplayLabel(selectedCountry, option && option.dataset.countryLabel);
  const flagCode = flagCodeForCreateRangeCountry(code);
  createRangeCountryPreviewNodes.forEach((node) => {
    node.classList.remove('is-placeholder');
    const mode = node.getAttribute('data-create-country-preview') || 'label';
    const suffixCode = flagCode || code;
    const suffix = mode === 'with-code' && suffixCode ? `（${String(suffixCode).toUpperCase()}）` : '';
    node.innerHTML = `${flagCode ? `<img src="https://flagcdn.com/w40/${flagCode}.png" alt="">` : ''}${label}${suffix}`;
    const img = node.querySelector('img');
    if (img) img.addEventListener('error', () => { img.hidden = true; });
  });
}

function syncCreateLanguagePreview() {
  const selectedCountry = createRangeSelectedCountries[0];
  const languageText = selectedCountry && selectedCountry.code
    ? translateLanguagePreviewText(countryLanguagePreviewMap[selectedCountry.code] || t('defaultLanguage'))
    : t('pleaseSelectCountryRegion');
  createLanguagePreviewNodes.forEach((node) => {
    node.textContent = languageText;
    node.classList.toggle('is-placeholder', !(selectedCountry && selectedCountry.code));
  });
}

function clearRangeActiveLayers(exceptElement = null) {
  document.querySelectorAll('.range-country-picker.is-layer-active, .range-frequency-picker.is-layer-active, .range-ai-picker.is-layer-active, .range-date-wrap.is-layer-active, .range-schedule-card.is-layer-active').forEach((element) => {
    if (element !== exceptElement) element.classList.remove('is-layer-active');
  });
}

function toggleCreateRangeCountry(code, label) {
  if (!code) return;
  const countryLabel = label || code;
  const previousTaskName = createTaskNameInput instanceof HTMLInputElement ? createTaskNameInput.value : '';
  createRangeSelectedCountries.splice(0, createRangeSelectedCountries.length, { code, label: countryLabel });
  if (createTaskNameInput instanceof HTMLInputElement && isGeneratedDraftTaskName(previousTaskName)) {
    createTaskNameInput.value = defaultDraftTaskName(countryLabel);
    syncCreateTaskNamePreview();
  }
  renderCreateRangeCountries();
  syncCreateRangeToCrawlForm();
  applyPresetCountryDefaults();
}

function platformLogoClass(name) {
  const key = String(name || '').toLowerCase();
  if (key.includes('tiktok')) return 'tiktok';
  if (key.includes('mercado')) return 'mercado';
  if (key.includes('shopee')) return 'shopee';
  if (key.includes('amazon')) return 'amazon';
  if (key.includes('rakuten')) return 'rakuten';
  if (key.includes('ebay')) return 'ebay';
  if (key.includes('qoo')) return 'qoo';
  return '';
}

function platformLogoText(name) {
  const trimmed = String(name || '').trim();
  const key = trimmed.toLowerCase();
  if (key.includes('tiktok')) return '?';
  if (key.includes('amazon')) return 'a';
  return (trimmed.match(/[A-Za-z0-9]/) || [trimmed.charAt(0) || '+'])[0].toUpperCase();
}

function platformLogoUrl(name) {
  const key = String(name || '').toLowerCase();
  return `${staticAssetBaseUrl}platform-logos/${platformLogoFileName(platformLogoKey(key))}`;
}

function platformLogoFileName(logoKey) {
  const staticLogoFiles = {
    worldfirst: 'worldfirst.png',
    payoneer: 'payoneer.svg',
    'wise-business': 'wise-business.svg',
    pingpong: 'pingpong.png',
    xtransfer: 'xtransfer.png',
    lianlian: 'lianlian.png',
    airwallex: 'airwallex.png',
    'revolut-business': 'revolut-business.svg',
    ofx: 'ofx.png',
    monzo: 'monzo.svg',
    ebury: 'ebury.png',
    aspire: 'aspire.png',
    corpay: 'corpay.png',
    cenoa: 'cenoa.png',
  };
  const key = String(logoKey || 'default').trim() || 'default';
  const fileName = staticLogoFiles[key] || `${key}.svg`;
  // 没有这张图标就直接用默认图标，不去请求一个必然 404 的地址
  if (typeof platformLogoFileSet !== 'undefined' && platformLogoFileSet.size && !platformLogoFileSet.has(fileName)) return 'default.svg';
  return fileName;
}

  function platformLogoKey(value) {
    const key = String(value || '').toLowerCase();
    if (key.includes('ecommercemag')) return 'ecommercemag';
    if (key.includes('journaldunet')) return 'journaldunet';
    if (key.includes('ecommerce-nation')) return 'ecommerce-nation';
    if (key.includes('tiktok') || key === 'tts') return 'tiktok';
    if (key.includes('amazon')) return 'amazon';
  if (key.includes('rakuten')) return 'rakuten';
  if (key.includes('qoo10') || key.includes('qoo')) return 'qoo10';
  if (key.includes('temu')) return 'temu';
  if (key.includes('shein')) return 'shein';
  if (key.includes('zalando')) return 'zalando';
  if (key.includes('aliexpress') || key.includes('ali express')) return 'aliexpress';
  if (key.includes('ebay')) return 'ebay';
  if (key.includes('instagram') || key === 'ig' || key.includes('ins-dtc') || key.includes('instagram shopping')) return 'instagram';
  if (key.includes('facebook') || key === 'fb') return 'facebook';
  if (key.includes('whatnot') || key.includes('whatno')) return 'whatnot';
  if (key.includes('mercado')) return 'mercado';
  if (key.includes('shopee')) return 'shopee';
  if (key.includes('lazada')) return 'lazada';
  if (key.includes('zalora')) return 'zalora';
  if (key.includes('pg mall') || key.includes('pgmall')) return 'pgmall';
  if (key.includes('tokopedia')) return 'tokopedia';
  if (key.includes('taobao')) return 'taobao';
  if (key.includes('beauty mnl') || key.includes('beautymnl')) return 'beautymnl';
  if (key.includes('bukalapak')) return 'bukalapak';
  if (key.includes('blibli') || key.includes('bli bli')) return 'blibli';
  if (key.includes('tiki')) return 'tiki';
  if (key.includes('sendo')) return 'sendo';
  if (key.includes('line shopping')) return 'line';
  if (key.includes('central app') || key.includes('central online')) return 'central';
  if (key.includes('jd central') || key.includes('jdcentral')) return 'jdcentral';
  if (key.includes('worldfirst')) return 'worldfirst';
  if (key.includes('payoneer')) return 'payoneer';
  if (key.includes('wise business') || key === 'wise') return 'wise-business';
  if (key.includes('pingpong') || key.includes('ping pong')) return 'pingpong';
  if (key.includes('xtransfer') || key.includes('x transfer')) return 'xtransfer';
  if (key.includes('lianlian') || key.includes('lian lian')) return 'lianlian';
  if (key.includes('airwallex')) return 'airwallex';
  if (key.includes('revolut business') || key === 'revolut') return 'revolut-business';
  if (key === 'ofx' || key.includes('ofx')) return 'ofx';
  if (key.includes('monzo')) return 'monzo';
  if (key.includes('ebury')) return 'ebury';
    if (key.includes('aspire')) return 'aspire';
    if (key.includes('corpay')) return 'corpay';
    if (key.includes('cenoa')) return 'cenoa';
    const domainLike = key
      .replace(/^https?:\/\//, '')
      .replace(/^www\./, '')
      .replace(/^m\./, '')
      .split(/[/?#:]/)[0]
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '');
    return domainLike || 'default';
  }

function platformLogoStaticUrl(name) {
  return platformLogoUrl(name);
}

function platformLogoFallbackUrls(name) {
  return [platformLogoUrl(name), `${staticAssetBaseUrl}platform-logos/default.svg`];
}

function advancePlatformLogoFallback(img) {
  if (!(img instanceof HTMLImageElement)) return;
  let fallbacks = [];
  try {
    fallbacks = JSON.parse(img.dataset.logoFallbacks || '[]');
  } catch (error) {
    fallbacks = [];
  }
  const fallbackText = img.dataset.logoFallbackText || '';
  const currentIndex = Number.parseInt(img.dataset.logoFallbackIndex || '0', 10);
  const nextIndex = Number.isFinite(currentIndex) ? currentIndex + 1 : 1;
  if (fallbacks[nextIndex]) {
    img.dataset.logoFallbackIndex = String(nextIndex);
    img.src = fallbacks[nextIndex];
    return;
  }
  const parent = img.parentElement;
  if (parent) parent.textContent = fallbackText;
}
window.advancePlatformLogoFallback = advancePlatformLogoFallback;

function platformLogoMarkup(name, options = {}) {
  const logoClass = platformLogoClass(name);
  const fallback = platformLogoText(name);
  if (options.staticLogo) {
    const staticSrc = platformLogoStaticUrl(name);
    if (!staticSrc) return `<span class="platform-logo ${logoClass}">${fallback}</span>`;
    return `<span class="platform-logo ${logoClass}"><img src="${staticSrc}" alt="" loading="lazy"></span>`;
  }
  const logoFallbacks = platformLogoFallbackUrls(name);
  const src = logoFallbacks[0] || '';
  if (!src) return `<span class="platform-logo ${logoClass}">${fallback}</span>`;
  return `<span class="platform-logo ${logoClass}"><img src="${src}" alt="" loading="lazy" data-logo-fallbacks="${escapeHtml(JSON.stringify(logoFallbacks))}" data-logo-fallback-text="${escapeHtml(fallback)}" onerror="advancePlatformLogoFallback(this);"></span>`;
}

function renderDefaultBrandLogos() {
  document.querySelectorAll('[data-brand-logo-name]').forEach((holder) => {
    const name = holder.getAttribute('data-brand-logo-name') || '';
    holder.innerHTML = platformLogoMarkup(name, { staticLogo: holder.getAttribute('data-brand-logo-mode') === 'static' });
  });
  document.querySelectorAll('[data-task-brand-logo-name]').forEach((holder) => {
    const name = holder.getAttribute('data-task-brand-logo-name') || '';
    const markup = platformLogoMarkup(name).replace('platform-logo', 'task-brand-icon-logo');
    holder.innerHTML = markup;
  });
}

function resultLibraryDownloadIcon() {
  return '<svg viewBox="0 0 24 24"><path d="M12 3v12"></path><path d="m7 10 5 5 5-5"></path><path d="M5 21h14"></path></svg>';
}

function resultLibraryCopyIcon() {
  return '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>';
}

function resultLibraryDeleteIcon() {
  return '<svg viewBox="0 0 24 24"><path d="M4 7h16"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M6 7l1 14h10l1-14"></path><path d="M9 7V4h6v3"></path></svg>';
}

function resultLibraryCountryMarkup(row) {
  const flagCode = String(row.country_flag_code || '').trim().toLowerCase();
  const countryLabel = row.country_label || '-';
  const flagMarkup = flagCode
    ? `<img src="https://flagcdn.com/w40/${escapeHtml(flagCode)}.png" alt="">`
    : '<span class="file-share-country-dot" aria-hidden="true"></span>';
  return `<span class="file-share-country">${flagMarkup}<span data-result-country-label="${escapeHtml(countryLabel)}">${escapeHtml(translateCountryLabel(countryLabel))}</span></span>`;
}

function resultLibraryBrandsMarkup(row, brandsLabel) {
  const allBrands = Array.isArray(row.selected_brands)
    ? row.selected_brands.map((item) => String(item || '').trim()).filter(Boolean)
    : String(brandsLabel || '').split('、').map((item) => item.trim()).filter(Boolean);
  // 只放 2 个品牌标签加「+N」，一行放得下，不再两行塞满格子
  const preview = (Array.isArray(row.selected_brand_preview) && row.selected_brand_preview.length
    ? row.selected_brand_preview.map((item) => String(item || '').trim()).filter(Boolean)
    : allBrands).slice(0, 2);
  const overflowCount = Math.max(0, allBrands.length - preview.length);
  if (!preview.length) return '<span class="file-share-muted">-</span>';
  const chips = preview
    .map((brandName) => `<span class="file-share-brand-chip">${escapeHtml(brandName)}</span>`)
    .join('');
  const more = overflowCount > 0 ? `<span class="file-share-brand-more">+${overflowCount}</span>` : '';
  return `<span class="file-share-brand-list" title="${escapeHtml(brandsLabel)}">${chips}${more}</span>`;
}

function resultLibraryRowMarkup(row) {
  const copyConfig = JSON.stringify(row.copy_config || {});
  const brandsLabel = String(row.selected_brands_label || '-');
  const searchText = String(row.search_text || `${row.task_name || ''} ${row.country_label || ''} ${row.ai_model || ''} ${row.date_range || ''} ${brandsLabel}`).toLowerCase();
  return `
    <tr data-result-library-row
      data-task-id="${escapeHtml(row.task_id || '')}"
      data-task-job-id="${escapeHtml(row.task_id || '')}"
      data-task-delete-kind="job"
      data-task-delete-id="${escapeHtml(row.task_id || '')}"
      data-task-title="${escapeHtml(row.task_name || '')}"
      data-task-status="completed"
      data-task-country-code="${escapeHtml(row.country_code || '')}"
      data-task-article-source="${escapeHtml(row.article_source || '')}"
      data-task-article-count="${escapeHtml(row.article_count || 0)}"
      data-task-briefing-download-url="${escapeHtml(row.briefing_download_url || '')}"
      data-task-summary-download-url="${escapeHtml(row.summary_excel_download_url || '')}"
      data-task-copy-config="${escapeHtml(copyConfig)}"
      data-result-search="${escapeHtml(searchText)}">
      <td>${escapeHtml(row.task_name || t('unnamedTask'))}</td>
      <td>${resultLibraryCountryMarkup(row)}</td>
      <td class="file-share-muted" data-result-date-range="${escapeHtml(row.date_range || '-')}">${resultLibraryDateRangeHtml(row.date_range || '-')}</td>
      <td>${escapeHtml(displayModelLabel(row.ai_model) || '-')}</td>
      <td class="file-share-brands" title="${escapeHtml(brandsLabel)}">${resultLibraryBrandsMarkup(row, brandsLabel)}</td>
      <td class="file-share-muted file-share-time">${escapeHtml(row.created_at || '-')}</td>
      <td><div class="file-share-actions"><button class="file-share-action" type="button" data-download-task-row aria-label="${escapeHtml(t('download'))}" title="${escapeHtml(t('downloadTaskResults'))}" data-i18n-attr="aria-label:download;title:downloadTaskResults">${resultLibraryDownloadIcon()}</button><button class="file-share-action" type="button" data-copy-task-row aria-label="${escapeHtml(t('copyTemplate'))}" title="${escapeHtml(t('copyTaskConfig'))}" data-i18n-attr="aria-label:copyTemplate;title:copyTaskConfig">${resultLibraryCopyIcon()}</button><button class="file-share-action danger" type="button" data-delete-task-row aria-label="${escapeHtml(t('deleteTask'))}" title="${escapeHtml(t('deleteTask'))}" data-i18n-attr="aria-label:deleteTask;title:deleteTask">${resultLibraryDeleteIcon()}</button></div></td>
    </tr>`;
}

function updateResultLibraryRowLanguage(row) {
  if (!(row instanceof HTMLElement)) return;
  const countryNode = row.querySelector('[data-result-country-label]');
  if (countryNode instanceof HTMLElement) {
    countryNode.textContent = translateCountryLabel(countryNode.dataset.resultCountryLabel || countryNode.textContent || '');
  }
  const rangeNode = row.querySelector('[data-result-date-range]');
  if (rangeNode instanceof HTMLElement) {
    rangeNode.innerHTML = resultLibraryDateRangeHtml(rangeNode.dataset.resultDateRange || rangeNode.textContent || '');
  }
  keepDatesTogetherIn(row.cells?.[0]);
  const modelCell = row.cells?.[3];
  if (modelCell instanceof HTMLElement) {
    const modelText = displayModelLabel(modelCell.textContent);
    if (modelText && modelCell.textContent !== modelText) modelCell.textContent = modelText;
    appendSearchText(row, 'resultSearch', modelText);
  }
}

// 2026-12-15：「自定义（2026.09.17~2026.11.18）」在窄列里会从日期中间折断；拆成两行，类别一行、日期一行
function resultLibraryDateRangeHtml(value) {
  const text = String(translateResultLibraryDateRange(value) || '');
  const match = text.match(/^(.+?)\s*[（(]([^）)]+)[）)]$/);
  if (!match) return escapeHtml(formatDateRangeText(text));
  return `<span class="file-share-range-kind">${escapeHtml(match[1])}</span><span class="file-share-range-dates">${escapeHtml(formatDateRangeText(match[2]))}</span>`;
}

function initializeResultLibrary() {
  const body = document.getElementById('result-library-body');
  const searchInput = document.getElementById('result-library-search');
  const totalNode = document.getElementById('result-library-total');
  if (!(body instanceof HTMLElement)) return;
  const allRows = () => Array.from(body.querySelectorAll('[data-result-library-row]'))
    .filter((row) => row instanceof HTMLElement);
  const filteredRows = () => {
    const query = searchInput instanceof HTMLInputElement ? searchInput.value.trim().toLowerCase() : '';
    return allRows().filter((row) => {
      if (!query) return true;
      return GXUI.matches(row.dataset.resultSearch || row.textContent,query);
    });
  };
  const renderEmpty = (visibleCount) => {
    let emptyRow = body.querySelector('[data-result-library-empty]');
    if (visibleCount > 0) {
      if (emptyRow instanceof HTMLElement) emptyRow.hidden = true;
      return;
    }
    if (!emptyRow) {
      emptyRow = document.createElement('tr');
      emptyRow.dataset.resultLibraryEmpty = '';
      emptyRow.innerHTML = `<td colspan="7" class="file-share-muted" data-i18n="resultLibraryEmpty">${escapeHtml(t('resultLibraryEmpty'))}</td>`;
      body.appendChild(emptyRow);
    }
    emptyRow.hidden = false;
  };
  // 2026-12-16 第三轮：表头点了按这一列排序；默认和接口给的顺序一样（创建时间新→旧）
  let resultSort = { key: 'created', dir: 'desc' };
  const sortHeaders = Array.from(document.querySelectorAll('.file-share-table thead th[data-result-sort-key]'));
  const resultSortValue = (row, key) => {
    const cellText = (index) => String(row.cells?.[index]?.textContent || '').trim();
    if (key === 'name') return String(row.dataset.taskTitle || cellText(0)).trim();
    if (key === 'country') return cellText(1);
    if (key === 'range') {
      const raw = String(row.querySelector('[data-result-date-range]')?.dataset.resultDateRange || '');
      const date = raw.match(/(\d{4})[.-](\d{2})[.-](\d{2})/);
      return date ? Number(`${date[1]}${date[2]}${date[3]}`) : 0;
    }
    if (key === 'model') return cellText(3);
    if (key === 'brands') {
      const label = String(row.querySelector('.file-share-brands')?.getAttribute('title') || '').trim();
      return label && label !== '-' ? label.split('、').filter(Boolean).length : 0;
    }
    const created = Date.parse(cellText(5).replace(/-/g, '/'));
    return Number.isFinite(created) ? created : 0;
  };
  const sortRows = () => {
    const rows = allRows();
    rows.forEach((row, index) => { if (!row.dataset.resultOrder) row.dataset.resultOrder = String(index); });
    rows
      .map((row) => ({ row, value: resultSortValue(row, resultSort.key), order: Number(row.dataset.resultOrder) || 0 }))
      .sort((a, b) => {
        const diff = compareTableSortValues(a.value, b.value);
        if (diff) return resultSort.dir === 'asc' ? diff : -diff;
        return a.order - b.order;
      })
      .forEach((item) => body.appendChild(item.row));
    const emptyRow = body.querySelector('[data-result-library-empty]');
    if (emptyRow) body.appendChild(emptyRow);
  };
  const renderRows = () => {
    sortRows();
    const rows = filteredRows();
    allRows().forEach((row) => { row.hidden = true; });
    rows.forEach((row) => {
      updateResultLibraryRowLanguage(row);
      row.hidden = false;
    });
    if (totalNode) {
      totalNode.dataset.resultLibraryCount = String(rows.length);
      totalNode.textContent = t('resultLibraryTotal', { count: rows.length });
    }
    renderEmpty(rows.length);
  };
  syncTableSortHeaders(sortHeaders, resultSort.key, resultSort.dir, 'data-result-sort-key');
  sortHeaders.forEach((th) => {
    th.querySelector('.th-sort-btn')?.addEventListener('click', () => {
      resultSort = nextTableSort(resultSort, th.dataset.resultSortKey || 'created', ['created', 'brands', 'range']);
      syncTableSortHeaders(sortHeaders, resultSort.key, resultSort.dir, 'data-result-sort-key');
      renderRows();
    });
  });
  window.refreshResultLibraryLanguage = renderRows;
  window.refreshResultLibrary = async () => {
    try {
      const response = await fetch(urlWithAuthSession('/api/result-library'), { cache: 'no-store' });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || payload.ok === false || !Array.isArray(payload.rows)) return;
      body.innerHTML = payload.rows.length
        ? payload.rows.map((row) => resultLibraryRowMarkup(row)).join('')
        : `<tr data-result-library-empty><td colspan="7" class="file-share-muted" data-i18n="resultLibraryEmpty">${escapeHtml(t('resultLibraryEmpty'))}</td></tr>`;
      applyTranslations(body);
      renderRows();
    } catch (error) {
      console.warn('Result library refresh failed:', error);
    }
  };
  if (searchInput instanceof HTMLInputElement) {
    searchInput.addEventListener('input', renderRows);
  }
  renderRows();
}

function initializeTaskTableView() {
  rebuildTaskGroups();
  let rows = taskDisplayRows();
  const searchInput = document.getElementById('task-table-search');
  const totalNode = document.getElementById('task-table-total');
  const filterButtons = Array.from(document.querySelectorAll('[data-task-filter]'));
  const tableBody = document.querySelector('.task-table tbody');
  let filteredRows = rows.slice();
  let activeFilter = filterButtons.find((button) => button.classList.contains('is-active'))?.dataset.taskFilter || 'all';
  const ensureTaskEmptyRow = () => {
    if (!tableBody) return null;
    let row = tableBody.querySelector('[data-task-empty-state]');
    if (!row) {
      row = document.createElement('tr');
      row.dataset.taskEmptyState = '';
      row.innerHTML = '<td class="task-empty-cell" colspan="6"><div class="task-muted task-empty-message" data-i18n="emptyTasks">暂无任务。请点击“新建抓取任务”创建。</div></td>';
    }
    row.classList.remove('task-row-removing', 'is-collapsed');
    row.removeAttribute('style');
    Array.from(row.children).forEach((cell) => {
      if (cell instanceof HTMLElement) {
        cell.removeAttribute('style');
      }
    });
    tableBody.appendChild(row);
    return row;
  };
  let emptyRow = ensureTaskEmptyRow();
  const updateTotal = (count = filteredRows.length) => {
    if (totalNode) {
      totalNode.dataset.i18n = 'taskTotal';
      totalNode.dataset.i18nVars = JSON.stringify({ count });
      totalNode.dataset.taskCountTotal = String(count);
      totalNode.textContent = formatTaskTotal(count);
    }
  };
  const singleRowMatchesFilter = (row) => {
    if (activeFilter === 'all') return true;
    const status = row.dataset.taskStatus || normalizeTaskStatus(row.querySelector('.task-badge')?.textContent || '');
    row.dataset.taskStatus = status;
    return status === activeFilter;
  };
  const rowMatchesQuery = (row, query) => !query || GXUI.matches(row.dataset.taskSearch || row.textContent,query);
  const currentTaskQuery = () => (searchInput instanceof HTMLInputElement ? searchInput.value.trim().toLowerCase() : '');
  const childRowsOfGroup = (groupRow) => Array.from((tableBody || document).querySelectorAll('[data-task-table-row].task-child-row'))
    .filter((child) => child.dataset.taskGroupKey === (groupRow.dataset.taskGroupKey || ''));
  const childMatchesCurrentView = (child, query = currentTaskQuery()) => singleRowMatchesFilter(child) && rowMatchesQuery(child, query);
  window.taskChildMatchesCurrentView = (child) => childMatchesCurrentView(child);
  const rowMatchesActiveFilter = (row) => {
    // 组的状态是汇总值，页签要看组里实际的任务，否则混合状态的任务在页签下找不到。
    if (row.matches?.('[data-task-group-row]')) return childRowsOfGroup(row).some((child) => singleRowMatchesFilter(child));
    return singleRowMatchesFilter(row);
  };
  const emptyStateI18n = () => {
    if ((tableBody || document).querySelectorAll('[data-task-table-row]').length === 0) return { key: 'emptyTasks', vars: {} };
    const query = searchInput instanceof HTMLInputElement ? searchInput.value.trim() : '';
    if (query) return { key: 'noMatchedTasks', vars: {} };
    const labels = {
      all: t('allTasks'),
      running: t('runningTasks'),
      completed: t('completedTasks'),
      failed: t('failed'),
      draft: t('draft'),
    };
    return { key: 'noTasksForFilter', vars: { label: labels[activeFilter] || t('taskManagement') } };
  };
  if (tableBody) {
    Array.from(tableBody.querySelectorAll('tr:not([data-task-table-row]):not([data-task-group-row]):not([data-task-empty-state])')).forEach((item) => item.remove());
    emptyRow = ensureTaskEmptyRow();
  }
  const renderRows = () => {
    rows.forEach((row) => {
      row.hidden = true;
    });
    (tableBody || document).querySelectorAll('[data-task-table-row].task-child-row').forEach((row) => {
      row.hidden = true;
    });
    filteredRows.forEach((row) => {
      row.hidden = false;
      if (row.matches('[data-task-group-row]') && expandedTaskGroups.has(row.dataset.taskGroupKey || '')) {
        childRowsOfGroup(row).forEach((child) => {
          child.hidden = !childMatchesCurrentView(child);
        });
      }
    });
    if (emptyRow) {
      const query = searchInput instanceof HTMLInputElement ? searchInput.value.trim() : '';
      const emptyText = emptyRow.querySelector('.task-muted');
      if (emptyText) {
        const i18n = emptyStateI18n();
        emptyText.dataset.i18n = i18n.key;
        emptyText.dataset.i18nVars = JSON.stringify(i18n.vars);
        const fallbackMap = {
          emptyTasks: '暂无任务。请点击“新建抓取任务”创建。',
          noMatchedTasks: '没有找到匹配的任务。',
          noTasksForFilter: '暂无任务',
        };
        emptyText.textContent = tWithFallback(i18n.key, i18n.vars, fallbackMap[i18n.key] || '');
      }
      const showEmpty = filteredRows.length === 0;
      emptyRow.hidden = !showEmpty;
      emptyRow.style.display = showEmpty ? 'table-row' : 'none';
      emptyRow.classList.toggle('is-search-empty', Boolean(query) && (tableBody || document).querySelectorAll('[data-task-table-row]').length > 0);
    }
  };
  const applySearch = () => {
    const query = searchInput instanceof HTMLInputElement ? searchInput.value.trim().toLowerCase() : '';
    filteredRows = rows.filter((row) => {
      if (row.matches?.('[data-task-group-row]')) return childRowsOfGroup(row).some((child) => childMatchesCurrentView(child, query));
      return singleRowMatchesFilter(row) && rowMatchesQuery(row, query);
    });
    // 底栏按任务条数算（一组算组里的条数），和上面页签「全部任务 N」对得上
    updateTotal(filteredRows.reduce((sum, row) => sum + (row.matches?.('[data-task-group-row]')
      ? childRowsOfGroup(row).filter((child) => childMatchesCurrentView(child, query)).length
      : 1), 0));
    renderRows();
    syncTaskEmptyState();
  };
  window.refreshTaskTableView = (options = {}) => {
    if (options && options.preserveExpandedGroups instanceof Set) {
      restoreExpandedTaskGroups(options.preserveExpandedGroups);
    } else {
      syncExpandedTaskGroupsFromDom();
    }
    rebuildTaskGroups();
    rows = taskDisplayRows();
    emptyRow = ensureTaskEmptyRow();
    let revealRow = options && options.revealRow instanceof HTMLElement ? options.revealRow : null;
    const revealGroupKey = options && options.revealGroupKey ? String(options.revealGroupKey) : '';
    if (!revealRow && revealGroupKey) {
      revealRow = Array.from((tableBody || document).querySelectorAll('[data-task-group-row]'))
        .find((row) => row.dataset.taskGroupKey === revealGroupKey) || null;
    }
    if (revealRow && revealRow.matches('[data-task-table-row].task-child-row')) {
      const groupKey = revealRow.dataset.taskGroupKey || revealRow.dataset.taskTitle || '';
      revealRow = Array.from((tableBody || document).querySelectorAll('[data-task-group-row]'))
        .find((row) => row.dataset.taskGroupKey === groupKey) || null;
    }
    if (revealRow && searchInput instanceof HTMLInputElement) {
      const query = searchInput.value.trim().toLowerCase();
      const searchable = String(revealRow.dataset.taskSearch || revealRow.textContent || '').toLowerCase();
      if (query && !searchable.includes(query)) searchInput.value = '';
    }
    if (revealRow && !rowMatchesActiveFilter(revealRow)) {
      activeFilter = 'all';
      filterButtons.forEach((button) => {
        button.classList.toggle('is-active', button.dataset.taskFilter === activeFilter);
      });
    }
    applySearch();
    if (revealRow instanceof HTMLElement && !revealRow.hidden) {
      revealRow.scrollIntoView({ block: 'nearest' });
    }
    applyExpandedTaskGroupVisibility(expandedTaskGroups);
    syncTaskEmptyState();
  };
  if (searchInput instanceof HTMLInputElement) {
    searchInput.addEventListener('input', applySearch);
  }
  filterButtons.forEach((button) => {
    button.addEventListener('click', () => {
      activeFilter = button.dataset.taskFilter || 'all';
      filterButtons.forEach((item) => item.classList.toggle('is-active', item === button));
      applySearch();
    });
  });
  renderRows();
  syncTaskEmptyState();
}

function animateRemoveTaskRow(row) {
  if (!(row instanceof HTMLTableRowElement)) return Promise.resolve();
  const cells = Array.from(row.children).filter((cell) => cell instanceof HTMLTableCellElement);
  cells.forEach((cell) => {
    const rect = cell.getBoundingClientRect();
    cell.style.height = `${rect.height}px`;
  });
  row.classList.add('task-row-removing');
  return new Promise((resolve) => {
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        row.classList.add('is-collapsed');
      });
    });
    window.setTimeout(resolve, 280);
  });
}

function taskGroupChildRows(groupKey) {
  const tableBody = getTaskTableBody();
  return Array.from((tableBody || document).querySelectorAll('[data-task-table-row].task-child-row'))
    .filter((row) => row instanceof HTMLTableRowElement && row.dataset.taskGroupKey === groupKey);
}

function clearTaskChildAnimationStyles(rows) {
  rows.forEach((row) => {
    row.classList.remove('task-child-animating', 'is-expanding', 'is-collapsing', 'is-entering', 'is-visible');
    Array.from(row.children).forEach((cell) => {
      if (!(cell instanceof HTMLTableCellElement)) return;
      cell.style.opacity = '';
      cell.style.transform = '';
      cell.style.transitionDelay = '';
    });
  });
}

function animateTaskGroupChildren(groupKey, shouldExpand) {
  const rows = taskGroupChildRows(groupKey)
    .filter((row) => !shouldExpand || typeof window.taskChildMatchesCurrentView !== 'function' || window.taskChildMatchesCurrentView(row));
  if (!rows.length) return Promise.resolve();
  rows.forEach((row, index) => {
    if (shouldExpand) row.hidden = false;
    row.classList.add('task-child-animating', shouldExpand ? 'is-expanding' : 'is-collapsing');
    if (shouldExpand) row.classList.add('is-entering');
    Array.from(row.children).forEach((cell) => {
      if (!(cell instanceof HTMLTableCellElement)) return;
      cell.style.transitionDelay = `${Math.min(index * 22, 90)}ms`;
      if (shouldExpand) {
        cell.style.opacity = '0';
        cell.style.transform = 'translateY(-8px)';
      } else {
        cell.style.opacity = '1';
        cell.style.transform = 'translateY(0)';
      }
    });
  });

  return new Promise((resolve) => {
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        rows.forEach((row) => {
          row.classList.toggle('is-entering', false);
          row.classList.toggle('is-visible', shouldExpand);
          Array.from(row.children).forEach((cell) => {
            if (!(cell instanceof HTMLTableCellElement)) return;
            cell.style.opacity = shouldExpand ? '1' : '0';
            cell.style.transform = shouldExpand ? 'translateY(0)' : 'translateY(-8px)';
          });
        });
      });
    });
    window.setTimeout(() => {
      if (!shouldExpand) rows.forEach((row) => { row.hidden = true; });
      clearTaskChildAnimationStyles(rows);
      resolve();
    }, 260);
  });
}

let taskDeleteRefreshTimer = null;

function scheduleTaskTableRefreshAfterDelete(options = {}) {
  if (taskDeleteRefreshTimer) window.clearTimeout(taskDeleteRefreshTimer);
  taskDeleteRefreshTimer = window.setTimeout(() => {
    taskDeleteRefreshTimer = null;
    if (typeof window.refreshTaskTableView === 'function') {
      window.refreshTaskTableView(options);
    }
    refreshHomeTaskCounters();
    syncTaskEmptyState();
  }, 40);
}

function scheduleResultLibraryRefreshAfterDelete() {
  window.setTimeout(() => {
    if (typeof window.refreshResultLibraryLanguage === 'function') {
      window.refreshResultLibraryLanguage();
    }
  }, 40);
}

function matchingTaskTableRowsForResultLibraryRow(resultRow) {
  if (!(resultRow instanceof HTMLElement)) return [];
  const identifiers = new Set([
    resultRow.dataset.taskId,
    resultRow.dataset.taskJobId,
    resultRow.dataset.taskDeleteId,
  ].map((value) => String(value || '').trim()).filter(Boolean));
  if (!identifiers.size) return [];
  return Array.from(document.querySelectorAll('[data-task-table-row]')).filter((taskRow) => {
    if (!(taskRow instanceof HTMLElement)) return false;
    const rowIdentifiers = [
      taskRow.dataset.taskId,
      taskRow.dataset.taskJobId,
      taskRow.dataset.taskDeleteId,
    ].map((value) => String(value || '').trim()).filter(Boolean);
    return rowIdentifiers.some((value) => identifiers.has(value));
  });
}

async function deleteTaskTableRow(button) {
  const row = button?.closest?.('[data-task-table-row], [data-result-library-row]');
  const isResultLibraryRow = row?.matches?.('[data-result-library-row]');
  const jobId = row?.dataset.taskJobId || '';
  const isPendingJob = String(jobId).startsWith('pending-');
  const deleteKind = row?.dataset.taskDeleteKind || (jobId && !isPendingJob ? 'job' : '');
  const deleteId = row?.dataset.taskDeleteId || (jobId && !isPendingJob ? jobId : '');
  const deletedGroupKey = row?.dataset.taskGroupKey || taskGroupKeyForRow(row);
  const keepGroupExpanded = Boolean(deletedGroupKey);
  const preservedExpandedGroups = captureExpandedTaskGroups();
  if (keepGroupExpanded) preservedExpandedGroups.add(deletedGroupKey);
  if (!row || button.disabled) return;
  if (!isPendingJob && (!deleteKind || !deleteId)) return;
  const matchedResultTaskRows = isResultLibraryRow ? matchingTaskTableRowsForResultLibraryRow(row) : [];
  row.dataset.taskDeleting = '1';
  row.setAttribute('aria-hidden', 'true');
  row.hidden = true;
  row.style.display = 'none';
  if (isResultLibraryRow) {
    matchedResultTaskRows.forEach((taskRow) => {
      if (!(taskRow instanceof HTMLElement)) return;
      taskRow.dataset.taskDeleting = '1';
      taskRow.setAttribute('aria-hidden', 'true');
      taskRow.hidden = true;
      taskRow.style.display = 'none';
    });
    scheduleResultLibraryRefreshAfterDelete();
    if (typeof window.refreshTaskTableView === 'function') {
      window.refreshTaskTableView();
    }
    refreshHomeTaskCounters();
  } else {
    scheduleTaskTableRefreshAfterDelete({
      revealGroupKey: keepGroupExpanded ? deletedGroupKey : '',
      preserveExpandedGroups: preservedExpandedGroups,
    });
  }
  const deleteKey = String(isPendingJob ? jobId : deleteId);
  let backgroundDeleteRequest = null;
  if (deleteKind === 'draft' && deleteId) {
    const deletingActiveDraft = activeDraftTaskId === String(deleteId);
    const deletingInFlightDraft = draftAutosaveInFlightDraftId === String(deleteId);
    if (deletingActiveDraft || deletingInFlightDraft) {
      if (draftAutosaveTimer) {
        window.clearTimeout(draftAutosaveTimer);
        draftAutosaveTimer = null;
      }
      if (deletingInFlightDraft && draftAutosaveAbortController) {
        draftAutosaveAbortController.abort();
      }
      if (deletingActiveDraft) {
        activeDraftTaskId = '';
        rememberActiveDraftTaskId();
        createDraftHasUnsavedChanges = false;
        setDraftAutosaveState('draftAutoSaved');
      }
      draftAutosaveSequence += 1;
    }
  }
  if (!isPendingJob) {
    const formData = new FormData();
    formData.append('kind', deleteKind);
    formData.append('id', deleteId);
    button.disabled = true;
    const deleteRequest = fetch('/api/tasks/delete', {
        method: 'POST',
        body: formData,
      })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok || payload.ok === false) {
          throw new Error(payload.error || '删除任务失败，请稍后重试。');
        }
        syncCurrentUserConfigVersion(payload);
        return payload;
      })
      .finally(() => {
        button.disabled = false;
      });
    if (deleteKind === 'draft') {
      backgroundDeleteRequest = deleteRequest.catch((error) => {
        console.warn('Task delete request failed:', error);
        showCreateConfigAlertText(error instanceof Error ? error.message : '删除任务失败，请刷新后重试。', '删除任务失败');
        if (typeof pollCurrentUserConfigVersion === 'function') pollCurrentUserConfigVersion();
      });
    } else {
      try {
        await deleteRequest;
      } catch (error) {
        console.warn('Task delete request failed:', error);
        delete row.dataset.taskDeleting;
        row.removeAttribute('aria-hidden');
        row.hidden = false;
        row.style.display = '';
        if (isResultLibraryRow) {
          matchedResultTaskRows.forEach((taskRow) => {
            if (!(taskRow instanceof HTMLElement)) return;
            delete taskRow.dataset.taskDeleting;
            taskRow.removeAttribute('aria-hidden');
            taskRow.hidden = false;
            taskRow.style.display = '';
          });
          scheduleResultLibraryRefreshAfterDelete();
          if (typeof window.refreshTaskTableView === 'function') {
            window.refreshTaskTableView();
          }
          refreshHomeTaskCounters();
        } else {
          scheduleTaskTableRefreshAfterDelete({
            revealGroupKey: keepGroupExpanded ? deletedGroupKey : '',
            preserveExpandedGroups: preservedExpandedGroups,
          });
        }
        throw error;
      }
    }
  }
  if (deleteKind === 'job' || isPendingJob) {
    const pendingJob = activeCrawlerJobs.get(deleteKey);
    if (pendingJob) pendingJob.deleted = true;
    deletedCrawlerJobIds.add(deleteKey);
    activeCrawlerJobs.delete(deleteKey);
    if (currentRunningJobId === deleteKey) currentRunningJobId = '';
  }
  if (!row.hidden) await animateRemoveTaskRow(row);
  matchedResultTaskRows.forEach((taskRow) => taskRow.remove());
  row.remove();
  if (isResultLibraryRow) {
    scheduleResultLibraryRefreshAfterDelete();
    if (typeof window.refreshTaskTableView === 'function') {
      window.refreshTaskTableView();
    }
    refreshHomeTaskCounters();
  } else {
    restoreExpandedTaskGroups(preservedExpandedGroups);
    scheduleTaskTableRefreshAfterDelete({
      revealGroupKey: keepGroupExpanded ? deletedGroupKey : '',
      preserveExpandedGroups: preservedExpandedGroups,
    });
    applyExpandedTaskGroupVisibility(preservedExpandedGroups);
  }
  if (backgroundDeleteRequest) backgroundDeleteRequest.catch(() => {});
}

function taskRowSummary(row) {
  if (!(row instanceof HTMLElement)) {
    return { title: '-', meta: '-', flagSrc: '' };
  }
  const title = row.dataset.taskTitle
    || row.querySelector('.task-name-line')?.textContent
    || row.querySelector('[data-task-desc]')?.textContent
    || '未命名任务';
  const descNode = row.querySelector('[data-task-desc]');
  const desc = descNode ? translateTaskDescription(descNode.textContent, descNode) : '';
  const status = translateTaskStatus(row.querySelector('.task-badge')?.textContent || row.dataset.taskStatus || '');
  const metaParts = [desc, status].map((item) => String(item || '').trim()).filter(Boolean);
  const flagImg = row.querySelector('.task-flag');
  const rowFlagSrc = flagImg instanceof HTMLImageElement ? flagImg.getAttribute('src') || '' : '';
  const countryCode = String(row.dataset.taskCountryCode || '').trim().toLowerCase();
  const normalizedFlagCode = flagCodeForCreateRangeCountry(countryCode);
  return {
    title: String(title).trim() || '未命名任务',
    meta: metaParts.join(' · ') || '任务记录',
    flagSrc: rowFlagSrc || (normalizedFlagCode ? `https://flagcdn.com/w40/${normalizedFlagCode}.png` : ''),
  };
}

function hideDeleteTaskModal() {
  if (deleteTaskModal instanceof HTMLElement) deleteTaskModal.classList.add('hidden');
  if (deleteTaskError instanceof HTMLElement) setText(deleteTaskError, '');
  if (deleteTaskConfirm instanceof HTMLButtonElement) deleteTaskConfirm.disabled = false;
  pendingDeleteTaskButton = null;
}

function showDeleteTaskModal(button) {
  const row = button?.closest?.('[data-task-table-row], [data-result-library-row]');
  if (!(deleteTaskModal instanceof HTMLElement) || !(row instanceof HTMLElement)) return;
  pendingDeleteTaskButton = button;
  renderPendingDeleteTaskModal();
  deleteTaskModal.classList.remove('hidden');
  if (deleteTaskCancel instanceof HTMLButtonElement) deleteTaskCancel.focus({ preventScroll: true });
}

function renderPendingDeleteTaskModal() {
  const row = pendingDeleteTaskButton?.closest?.('[data-task-table-row], [data-result-library-row]');
  if (!(row instanceof HTMLElement)) return;
  const summary = taskRowSummary(row);
  if (deleteTaskFlag instanceof HTMLImageElement) {
    deleteTaskFlag.src = summary.flagSrc;
    deleteTaskFlag.hidden = !summary.flagSrc;
  }
  setText(deleteTaskName, summary.title);
  keepDatesTogetherIn(deleteTaskName);
  setText(deleteTaskMeta, summary.meta);
  setText(deleteTaskError, '');
}

document.addEventListener('click', (event) => {
  const groupRowTarget = event.target?.closest?.('[data-task-group-row]');
  if (groupRowTarget && !event.target?.closest?.('button,a,input,select,textarea,[data-delete-task-row],[data-copy-task-row],[data-download-task-row]')) {
    const groupRow = groupRowTarget;
    const groupInfo = groupRow.querySelector('.task-info.is-group');
    const groupKey = groupRow?.dataset.taskGroupKey || '';
    if (groupKey) {
      const nextExpandedGroups = captureExpandedTaskGroups();
      const shouldExpand = !groupRow.classList.contains('is-expanded');
      if (shouldExpand) nextExpandedGroups.add(groupKey);
      else nextExpandedGroups.delete(groupKey);
      expandedTaskGroups.clear();
      nextExpandedGroups.forEach((item) => expandedTaskGroups.add(item));
      groupRow.classList.toggle('is-expanded', shouldExpand);
      groupInfo.setAttribute('aria-expanded', shouldExpand ? 'true' : 'false');
      animateTaskGroupChildren(groupKey, shouldExpand)
        .catch(() => {});
    }
    return;
  }
  const button = event.target?.closest?.('[data-delete-task-row]');
  if (!button) return;
  showDeleteTaskModal(button);
});

document.addEventListener('keydown', (event) => {
  if (event.key !== 'Enter' && event.key !== ' ') return;
  const groupRow = event.target?.closest?.('[data-task-group-row]');
  if (!groupRow) return;
  event.preventDefault();
  groupRow.click();
});

function escapeRegExp(value) {
  return String(value || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function copiedTaskName(config) {
  const baseName = typeof config === 'string' ? config : config?.title;
  const countryLabel = typeof config === 'object' && config ? config.country_label : '';
  return String(baseName || '').trim() || defaultDraftTaskName(countryLabel || selectedTaskCountryInfo().label);
}

function parseTaskCopyConfig(row) {
  if (!row) return null;
  try {
    const parsed = JSON.parse(row.dataset.taskCopyConfig || '{}');
    return parsed && typeof parsed === 'object' ? parsed : null;
  } catch (error) {
    return null;
  }
}

function deepCloneTaskConfig(value) {
  if (!value || typeof value !== 'object') return value;
  if (typeof structuredClone === 'function') {
    try {
      return structuredClone(value);
    } catch (error) {}
  }
  try {
    return JSON.parse(JSON.stringify(value));
  } catch (error) {
    return value;
  }
}

function taskActionRowFromButton(button) {
  return button?.closest?.('[data-task-table-row], [data-result-library-row]');
}

function flashResultLibraryAction(button) {
  if (!(button instanceof HTMLElement) || !button.classList.contains('file-share-action')) return;
  button.classList.add('is-feedback');
  window.setTimeout(() => {
    button.classList.remove('is-feedback');
  }, 450);
}

function setCreateRangeFromCopyConfig(config) {
  const countryCode = String(config.country_code || '').trim();
  const countryOption = createRangeCountryOptions.find((option) => option.dataset.countryCode === countryCode);
  const countryLabel = String(config.country_label || countryOption?.dataset.countryLabel || countryOption?.textContent || countryCode).trim();
  if (countryCode) toggleCreateRangeCountry(countryCode, countryLabel);

  const dateMode = String(config.date_mode || '').trim();
  const startDate = String(config.start_date || '').slice(0, 10);
  const endDate = String(config.end_date || '').slice(0, 10);
  let days = String(config.days || '').trim();
  let daysInferredFromRangeText = false;
  if (!days) {
    const rangeText = `${config.range_value || ''} ${config.range_note || ''}`;
    const dayMatch = rangeText.match(/最近\s*(\d+)\s*天/);
    if (dayMatch) {
      days = dayMatch[1];
      daysInferredFromRangeText = true;
    }
  }
  if (typeof setPaywallMode === 'function') {
    // 没有记录模式的旧草稿按标准全网恢复，不沿用上一个任务的选择。
    setPaywallMode(config.paywall_mode || 'standard');
  }

createRangeChipButtons.forEach((button) => {
    const isTarget = dateMode === 'range' && !daysInferredFromRangeText
      ? button.dataset.rangeCustom === '1'
      : button.dataset.rangeDays === days;
    button.classList.toggle('is-active', Boolean(isTarget));
  });
  if (!createRangeChipButtons.some((button) => button.classList.contains('is-active'))) {
    const fallback = createRangeChipButtons.find((button) => button.dataset.rangeCustom === '1') || createRangeChipButtons[0];
    if (fallback) fallback.classList.add('is-active');
  }
  if (createRangeStartDateInput instanceof HTMLInputElement) createRangeStartDateInput.value = startDate;
  if (createRangeEndDateInput instanceof HTMLInputElement) createRangeEndDateInput.value = endDate;
  syncCreateCustomRangePanel();
  syncCreateRangeToCrawlForm();
}

function clearCreateAddedBrandsForCopy() {
  if (!addedBrandList) return;
  addedBrandList.querySelectorAll('label.check').forEach((item) => item.remove());
  if (addedBrandEmpty) addedBrandEmpty.classList.remove('hidden');
  persistSessionAddedBrands();
  syncDeleteBrandButtonState();
  syncAddedBrandCount();
}

function setCreateBrandsFromCopyConfig(config) {
  const defaultBrands = Array.from(new Set(
    (Array.isArray(config.default_platforms) ? config.default_platforms : [])
      .map((item) => String(item || '').trim())
      .filter(Boolean)
  ));
  const addedBrands = Array.from(new Set(
    (Array.isArray(config.added_platforms) ? config.added_platforms : [])
      .map((item) => String(item || '').trim())
      .filter(Boolean)
  ));
  const fallbackBrands = Array.from(new Set(
    (Array.isArray(config.platforms) ? config.platforms : [])
      .map((item) => String(item || '').trim())
      .filter(Boolean)
  ));
  const selectedDefaultBrands = defaultBrands.length || addedBrands.length ? defaultBrands : fallbackBrands;
  const targetSet = new Set(selectedDefaultBrands.map((item) => item.toLowerCase()));
  clearCreateAddedBrandsForCopy();
  if (createPlatformGrid) {
    createPlatformGrid.querySelectorAll('.platform-card[data-platform-value]').forEach((card) => {
      const selected = targetSet.has(String(card.dataset.platformValue || '').toLowerCase());
      card.classList.toggle('is-selected', selected);
      const check = card.querySelector('.platform-check');
      if (check) check.textContent = selected ? '✓' : '';
    });
  }
  const defaultSet = new Set(
    Array.from(createPlatformGrid?.querySelectorAll('.platform-card[data-platform-value]') || [])
      .map((card) => String(card.dataset.platformValue || '').toLowerCase())
  );
  const customBrands = addedBrands.length || defaultBrands.length
    ? addedBrands
    : fallbackBrands.filter((brand) => !defaultSet.has(brand.toLowerCase()));
  if (customBrands.length && addedBrandList) {
    const seen = new Set(currentAddedBrandNames().map((item) => item.toLowerCase()));
    customBrands.forEach((brandName) => {
      const key = normalizeBrandName(brandName).toLowerCase();
      if (!key || seen.has(key)) return;
      seen.add(key);
      addedBrandList.appendChild(createBrandCheckbox(brandName));
    });
    if (addedBrandEmpty) addedBrandEmpty.classList.add('hidden');
  }
  syncAddedBrandCount();
  renderCreateAddedBrandGrid();
  syncCreatePlatformsToCrawlForm(selectedCreateBrandValues());
  syncCreateBrandPreview();
}

function ensureModelOption(select, modelValue) {
  if (!(select instanceof HTMLSelectElement) || !modelValue) return;
  if (Array.from(select.options).some((option) => option.value === modelValue)) return;
  const option = document.createElement('option');
  option.value = modelValue;
  option.textContent = modelValue;
  select.appendChild(option);
}

function setCreateAiFromCopyConfig(config) {
  const apiUrl = String(config.survey_api_url || '').trim();
  const apiKey = String(config.survey_api_key || '').trim();
  let apiModel = String(config.survey_api_model || '').trim();
  if (apiModel === 'deepseek-v4') apiModel = 'custom-model';
  if (apiUrlInput instanceof HTMLInputElement) apiUrlInput.value = apiUrl;
  if (apiKeyInput instanceof HTMLInputElement) apiKeyInput.value = apiKey;
  if (apiModelInput instanceof HTMLInputElement) apiModelInput.value = apiModel;
  ensureModelOption(userLlmModelSelect, apiModel);
  ensureModelOption(createAiModelSelect, apiModel);
  if (userLlmModelSelect instanceof HTMLSelectElement && apiModel) userLlmModelSelect.value = apiModel;
  if (createAiModelSelect instanceof HTMLSelectElement && apiModel) {
    createAiModelSelect.value = apiModel;
  }
  const activeCreateOption = createAiModelOptions.find((option) => option.dataset.modelValue === apiModel);
  if (createAiModelValue) {
    createAiModelValue.textContent = activeCreateOption?.textContent?.trim() || apiModel || '请选择模型';
  }
  createAiModelOptions.forEach((option) => {
    const selected = option.dataset.modelValue === apiModel;
    option.classList.toggle('is-selected', selected);
    option.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  apiModelOptionButtons.forEach((button) => {
    const selected = button.dataset.modelValue === apiModel;
    button.classList.toggle('is-selected', selected);
    button.setAttribute('aria-pressed', selected ? 'true' : 'false');
  });
  syncApiHiddenInputs();
  setApiConfiguredState(apiUrl, apiModel);
  resetCreateAiTestState();
}

const defaultScheduleFrequencies = [];

function selectedScheduleFrequencies() {
  return rangeFrequencyOptions
    .filter((option) => option.classList.contains('is-selected'))
    .map((option) => option.dataset.frequencyValue || option.textContent.trim())
    .filter(Boolean);
}

function formatScheduleFrequency(values) {
  return (values || []).join('、');
}

function scheduleFrequencyDisplayText(values) {
  return (values || [])
    .map((value) => {
      const option = rangeFrequencyOptions.find((item) => (item.dataset.frequencyValue || '') === value);
      return option?.textContent?.trim() || value;
    })
    .filter(Boolean)
    .join(i18nState.language === 'en-US' ? ', ' : '、');
}

function scheduleFrequencyValuesFromText(rawValue) {
  const raw = String(rawValue || '').trim();
  if (!raw || raw === '每天' || /^每\d+天$/.test(raw)) return defaultScheduleFrequencies;
  const optionValues = rangeFrequencyOptions
    .map((option) => option.dataset.frequencyValue || option.textContent.trim())
    .filter(Boolean);
  const matches = optionValues.filter((value) => raw.includes(value));
  if (matches.length) return matches;
  const weekdayMatches = Array.from(raw.matchAll(/周([一二三四五六日天])/g))
    .map((match) => `每周${match[1] === '天' ? '日' : match[1]}`);
  const validWeekdays = weekdayMatches.filter((value) => optionValues.includes(value));
  return validWeekdays.length ? Array.from(new Set(validWeekdays)) : defaultScheduleFrequencies;
}

function applyScheduleFrequencyValues(values) {
  const selectedSet = new Set(values || []);
  rangeFrequencyOptions.forEach((option) => {
    const value = option.dataset.frequencyValue || option.textContent.trim();
    const selected = selectedSet.has(value);
    option.classList.toggle('is-selected', selected);
    option.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  if (rangeFrequencyValue) {
    const selectedValues = selectedScheduleFrequencies();
    const displayText = scheduleFrequencyDisplayText(selectedValues);
    rangeFrequencyValue.textContent = displayText || t('selectExecutionFrequency');
    rangeFrequencyValue.classList.toggle('range-frequency-placeholder', !displayText);
  }
}

function setCreateScheduleFromCopyConfig(config) {
  const enabled = Boolean(config?.schedule_enabled);
  const frequency = String(config.schedule_frequency || '').trim();
  const time = String(config.schedule_time || '').trim();
  const email = String(config.schedule_email || '').trim();
  applyScheduleFrequencyValues(scheduleFrequencyValuesFromText(frequency));
  if (rangeTimeInput instanceof HTMLInputElement) rangeTimeInput.value = time;
  if (rangeEmailInput instanceof HTMLInputElement) rangeEmailInput.value = email;
  setScheduleEnabled(enabled);
  syncScheduleHiddenInputs();
}

function setCreateEmailNotificationFromCopyConfig(config) {
  const enabled = Boolean(
    config?.email_notification_enabled
    || config?.email_notify_enabled
    || config?.email_notify_success
    || config?.email_notify_failure
    || String(config?.task_notification_email || '').trim()
  );
  setEmailNotificationEnabled(enabled);
  const source = String(config.email_notification_source || '').trim();
  if (enabled) {
    if (source === 'task_email') {
      if (emailNotifyCustomInput instanceof HTMLInputElement) emailNotifyCustomInput.value = String(config.task_notification_email || '').trim();
      setEmailRecipientMode('custom');
    } else if (source === 'user_email') {
      setEmailRecipientMode('account');
    } else {
      setEmailRecipientMode('schedule');
    }
  } else {
    setEmailRecipientMode('custom');
  }
  syncScheduleHiddenInputs();
}

function mappingVisualStateFromConfig(config) {
  const mappingConfig = config && typeof config === 'object' ? config.task_mapping_config : null;
  const records = Array.isArray(mappingConfig?.records) ? mappingConfig.records : [];
  const dimensionNames = Array.isArray(mappingConfig?.custom_mapping_dimensions)
    ? mappingConfig.custom_mapping_dimensions.map((item) => String(item || '').trim()).filter(Boolean)
    : [];
  const dimensions = [];
  const byDimension = new Map();
  const ensureDimension = (dimensionName) => {
    const name = String(dimensionName || '').trim() || '-';
    const key = name.toLowerCase();
    if (byDimension.has(key)) return byDimension.get(key);
    const dimension = { name, indicators: [] };
    byDimension.set(key, dimension);
    dimensions.push(dimension);
    return dimension;
  };
  dimensionNames.forEach((name) => ensureDimension(name));
  records.forEach((record) => {
    const dimension = ensureDimension(record?.dimension || record?.primary_metric || record?.primary_indicator || '-');
    dimension.indicators.push({
      question_id: String(record?.question_id || record?.questionId || '').trim(),
      text: String(record?.text || record?.indicator || record?.secondary_indicator || '').trim(),
      source: String(record?.source || config?.mapping_source || 'uploaded').trim() || 'uploaded',
    });
  });
  return {
    indicator_count: records.length,
    dimension_count: dimensions.length,
    dimensions,
  };
}

function setCreateMappingFromCopyConfig(config) {
  if (config && config.task_mapping_config) {
    setCurrentTaskMappingConfig(deepCloneTaskConfig(config.task_mapping_config));
    currentMappingUploadMeta = {
      source: config.mapping_source || 'uploaded',
      filename: config.uploaded_mapping_filename || '',
      updatedAt: config.mapping_updated_at || '',
    };
    setExtraMappingUploadStatus(
      currentMappingUploadMeta.filename ? 'uploaded' : 'empty',
      currentMappingUploadMeta.filename,
      { updatedAt: currentMappingUploadMeta.updatedAt }
    );
    if (!renderMappingVisualState(mappingVisualStateFromConfig(config))) {
      void refreshMappingVisual(config.country_code || selectedMappingCountryCode()).catch((error) => {
        console.warn(error instanceof Error ? error.message : 'Refresh mapping failed');
      });
    }
    return;
  }
  resetCurrentTaskMappingState();
  void refreshMappingVisual(config?.country_code || selectedMappingCountryCode()).catch((error) => {
    console.warn(error instanceof Error ? error.message : 'Refresh mapping failed');
  });
}

function normalizeBrandPresetValue(value) {
  const normalized = String(value || '').trim();
  return ['ecommerce_nps', 'ecommerce_bht', 'worldfirst'].includes(normalized) ? normalized : 'ecommerce_nps';
}

function setBrandPresetFromConfig(config) {
  selectedBrandPreset = normalizeBrandPresetValue(config?.brand_preset || config?.preset_type || config?.brandPreset);
  syncBrandPresetSelection();
  renderCreatePlatformCards();
}

function syncCopiedDraftUrl(draftTaskId, countryCode, presetType) {
  if (!window.history || !window.history.replaceState || !isGeneratedDraftTaskId(draftTaskId)) return;
  const url = new URL(window.location.href);
  url.searchParams.delete('task_id');
  url.searchParams.delete('view');
  url.searchParams.set('draft_task_id', draftTaskId);
  if (countryCode) url.searchParams.set('country_code', countryCode);
  if (presetType) url.searchParams.set('preset_type', presetType);
  url.hash = readableModuleHash('user-create-range-section');
  window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
}

function researchCountryKey() {
  return 'ie.last-news-country:' + (renderedUserId || currentUserStorageKey);
}
function rememberResearchCountry(code) {
  if (!code) return;
  try { localStorage.setItem(researchCountryKey(), code); } catch (_) {}
}
function fallbackTaskFlag(img) {
  if (!(img instanceof HTMLImageElement) || !img.matches('img.task-flag') || !img.isConnected) return;
  const iso = img.src.match(/\/([a-z]{2})\.png(?:\?|$)/i)?.[1];
  if (!iso) return;
  const tag=document.createElement('span');
  tag.className='task-flag ir-iso';
  tag.setAttribute('aria-hidden','true');
  tag.textContent=iso.toUpperCase();
  img.replaceWith(tag);
}
document.addEventListener('error',event=>fallbackTaskFlag(event.target),true);
document.querySelectorAll('img.task-flag').forEach(img=>{
  if (img.complete && !img.naturalWidth) fallbackTaskFlag(img);
});
function previousResearchCountry() {
  let preferred = '';
  try { preferred = localStorage.getItem(researchCountryKey()) || ''; } catch (_) {}
  const fallback = lastCompletedTask();
  for (const candidate of [preferred,parseTaskCopyConfig(fallback)?.country_code,currentCountryCode]) {
    const option = createRangeCountryOptions.find(o => o.dataset.countryCode === candidate);
    if (option) return option;
  }
  return null;
}
function applyRepeatDates(config) {
  const today = new Date();
  const wasRelative = config.date_mode !== 'range';
  let days = wasRelative ? Number(config.days) : NaN;
  if (!(Number.isInteger(days) && days>0 && days<=3660)) {
    const a = Date.parse(String(config.start_date||'').slice(0,10));
    const b = Date.parse(String(config.end_date||'').slice(0,10));
    if (!Number.isFinite(b-a) || b<a || b-a>3660*86400000) throw new Error(i18nState.language==='en-US'?'Select dates manually.':'上次任务缺少有效的日期，请重新选择日期。');
    days = Math.round((b-a)/86400000)+1;
  }
  const start = new Date(today);
  start.setDate(today.getDate()-days+1);
  config.start_date = formatRangeCalendarDate(start);
  config.end_date = formatRangeCalendarDate(today);
  config.date_mode = wasRelative && createRangeChipButtons.some(b=>b.dataset.rangeDays===String(days))?'days':'range';
  config.days = config.date_mode==='days' ? String(days) : '';
  config.range_value = '';
  config.range_note = '';
}
function lastCompletedTask() {
  const body = getTaskTableBody();
  if (!body) return null;
  let best = null, newest = -1;
  // Only the authenticated account's job table. The administrator result library includes other accounts.
  for (const row of body.querySelectorAll('[data-task-table-row][data-task-status="completed"]')) {
    if (row.dataset.taskDeleting==='1' || row.dataset.taskDeleteKind!=='job' || !row.dataset.taskJobId) continue;
    const stamp=taskSortTimestamp(row);
    const ts = stamp<1e12 ? stamp*1000 : stamp;
    if (ts<=newest) continue;
    const cfg=parseTaskCopyConfig(row);
    if (!cfg?.country_code || !(cfg.platforms?.length || cfg.default_platforms?.length || cfg.added_platforms?.length)) continue;
    if (!createRangeCountryOptions.some(o=>o.dataset.countryCode===cfg.country_code)) continue;
    best=row;newest=ts;
  }
  return best;
}
function refreshRepeatTask() {
  const btn=document.getElementById('ir-repeat');
  if (!btn) return;
  const row=lastCompletedTask();
  btn.hidden=!row;
  btn.textContent=i18nState.language==='en-US'?'Reuse last task':'沿用上次任务';
  btn.title=row?.dataset.taskTitle || '';
}
async function copyTaskTableRow(button, options = {}) {
  const row = taskActionRowFromButton(button);
  const config = deepCloneTaskConfig(parseTaskCopyConfig(row));
  if (!config) {
    showCreateConfigAlert('cannotReadTargetTaskConfig', 'copyTaskFailed');
    return;
  }
  if (options.repeat) {
    applyRepeatDates(config);
    // Only reuse research inputs. Don't carry over scheduling, addresses or credentials.
    Object.assign(config, {schedule_enabled:false,schedule_frequency:'',schedule_time:'',schedule_email:'',
      email_notify_enabled:false,email_notification_enabled:false,email_notify_success:false,email_notify_failure:false,
      task_notification_email:'',email_notification_source:'',survey_api_key:''});
    rememberResearchCountry(config.country_code);
  }
  const newDraftTaskId = newLocalDraftTaskId('copy');
  isRestoringTaskConfig = true;
  try {
    if (createTaskNameInput instanceof HTMLInputElement) {
      createTaskNameInput.value = copiedTaskName(config);
      syncCreateTaskNamePreview();
    }
    createTaskEntryMode = 'edit';
    activeDraftTaskId = newDraftTaskId;
    rememberActiveDraftTaskId();
    setCreateRangeFromCopyConfig(config);
    setBrandPresetFromConfig(config);
    setCreateBrandsFromCopyConfig(config);
    setCreateAiFromCopyConfig(config);
    setCreateScheduleFromCopyConfig(config);
    setCreateEmailNotificationFromCopyConfig(config);
    setCreateMappingFromCopyConfig(config);
    syncCreateTaskConfigurationToCrawlForm();
    createDraftHasUnsavedChanges = true;
    setDraftAutosaveState('draftUnsavedChanges');
    syncCopiedDraftUrl(activeDraftTaskId, config.country_code || selectedCreateCountryCode(), selectedBrandPreset || config.brand_preset || config.preset_type);
    showUserModule('user-create-range-section', { focusHighlight: true });
    void saveCreateDraftNow({ allowCreate: false }).catch((error) => {
      console.warn(error instanceof Error ? error.message : 'Save copied draft failed');
      showCreateConfigAlertText(error instanceof Error ? error.message : t('copyTaskFailed'), t('copyTaskFailed'));
    });
  } finally {
    isRestoringTaskConfig = false;
  }
}

function editTaskTableRowConfig(button, options = {}) {
  const row = button?.closest?.('[data-task-table-row]');
  const config = parseTaskCopyConfig(row);
  if (!config) {
    showCreateConfigAlert('cannotReadTargetTaskConfig', 'openTaskConfigFailed');
    return;
  }
  isRestoringTaskConfig = true;
  try {
    createTaskEntryMode = 'edit';
    activeDraftTaskId = isGeneratedDraftTaskId(row?.dataset.taskDeleteId) ? String(row.dataset.taskDeleteId || '').trim() : '';
    rememberActiveDraftTaskId();
    if (createTaskNameInput instanceof HTMLInputElement) {
      createTaskNameInput.value = String(config.title || '').trim();
      syncCreateTaskNamePreview();
    }
    setCreateRangeFromCopyConfig(config);
    setBrandPresetFromConfig(config);
    setCreateBrandsFromCopyConfig(config);
    setCreateAiFromCopyConfig(config);
    setCreateScheduleFromCopyConfig(config);
    setCreateEmailNotificationFromCopyConfig(config);
    if (config.task_mapping_config) {
      setCurrentTaskMappingConfig(config.task_mapping_config);
      currentMappingUploadMeta = {
        source: config.mapping_source || 'uploaded',
        filename: config.uploaded_mapping_filename || '',
        updatedAt: config.mapping_updated_at || '',
      };
      setExtraMappingUploadStatus(
        currentMappingUploadMeta.filename ? 'uploaded' : 'empty',
        currentMappingUploadMeta.filename,
        { updatedAt: currentMappingUploadMeta.updatedAt }
      );
      renderMappingVisualState(mappingVisualStateFromConfig(config));
    } else {
      resetCurrentTaskMappingState();
      void refreshMappingVisual(config.country_code || selectedMappingCountryCode());
    }
    syncCreateTaskConfigurationToCrawlForm();
    createDraftHasUnsavedChanges = Boolean(options.markUnsaved);
    setDraftAutosaveState(createDraftHasUnsavedChanges ? 'draftUnsavedChanges' : 'draftAutoSaved');
    showUserModule('user-create-range-section', { focusHighlight: true });
  } finally {
    isRestoringTaskConfig = false;
  }
}

document.addEventListener('click', (event) => {
  const button = event.target?.closest?.('[data-copy-task-row]');
  if (!button) return;
  event.preventDefault();
  event.stopPropagation();
  flashResultLibraryAction(button);
  copyTaskTableRow(button).catch((error) => {
    console.warn(error instanceof Error ? error.message : 'Copy task config failed');
    showCreateConfigAlertText(error instanceof Error ? error.message : t('copyTaskFailed'), t('copyTaskFailed'));
  });
});

function triggerBrowserDownload(url) {
  const normalizedUrl = String(url || '').trim();
  if (!normalizedUrl) return false;
  const link = document.createElement('a');
  link.href = urlWithAuthSession(normalizedUrl);
  link.download = '';
  document.body.appendChild(link);
  link.click();
  link.remove();
  return true;
}

async function downloadTaskTableRowOutputs(button) {
  const row = taskActionRowFromButton(button);
  if (!(row instanceof HTMLElement)) return;
  const articleSource = String(row.dataset.taskArticleSource || '').trim();
  const briefingUrl = String(row.dataset.taskBriefingDownloadUrl || '').trim();
  const summaryUrl = String(row.dataset.taskSummaryDownloadUrl || '').trim();
  if (briefingUrl && summaryUrl) {
    triggerBrowserDownload(briefingUrl);
    window.setTimeout(() => triggerBrowserDownload(summaryUrl), 180);
    return;
  }
  if (briefingUrl || summaryUrl) {
    showCreateConfigAlertText(t('taskResultsNotReady'), t('cannotDownloadYet'));
    return;
  }
  if (!articleSource) {
    showCreateConfigAlertText(t('taskResultsNotReady'), t('cannotDownloadYet'));
    return;
  }
  const countryCode = String(row.dataset.taskCountryCode || currentCountryCode || '').trim();
  const formData = new FormData();
  formData.append('country_code', countryCode);
  formData.append('article_source', articleSource);
  appendCurrentApiSettings(formData);
  button.disabled = true;
  setText(exportFeedback, t('preparingTaskResultDownloads'));
  try {
    const selection = { formData, selectedCount: Number.parseInt(row.dataset.taskArticleCount || '0', 10) || 0 };
    await generateUserBriefingTable(selection, button);
    await generateUserNewsSummary(selection, button, { autoDownloadExcel: true });
    setText(exportFeedback, t('taskResultDownloadsStarted'));
  } finally {
    button.disabled = false;
  }
}

document.addEventListener('click', (event) => {
  const button = event.target?.closest?.('[data-download-task-row]');
  if (!button) return;
  event.preventDefault();
  event.stopPropagation();
  flashResultLibraryAction(button);
  downloadTaskTableRowOutputs(button).catch((error) => {
    setText(exportFeedback, error instanceof Error ? error.message : t('downloadTaskResultsFailed'));
  });
});

function taskIdFromRow(row) {
  if (!(row instanceof HTMLElement)) return '';
  const executionInfo = parseTaskExecutionInfo(row);
  return String(row.dataset.taskId || row.dataset.taskJobId || executionInfo.task_id || '').trim();
}

function setRunningTaskUrl(taskId, view = 'running') {
  const normalizedTaskId = String(taskId || '').trim();
  if (!normalizedTaskId || !window.history || !window.history.replaceState) return;
  const url = new URL(window.location.href);
  url.searchParams.set('task_id', normalizedTaskId);
  url.searchParams.set('view', view);
  url.hash = readableModuleHash('user-create-running-section');
  window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
}

function readableModuleHash(moduleId) {
  return (window.readableModuleHashes && window.readableModuleHashes[moduleId]) || moduleId;
}

function showReadableModuleHash() {
  if (!window.history || !window.history.replaceState) return;
  const moduleId = String(window.location.hash || '').replace(/^#/, '');
  const readable = readableModuleHash(moduleId);
  if (!moduleId || readable === moduleId) return;
  const url = new URL(window.location.href);
  url.hash = readable;
  window.history.replaceState(window.history.state, '', `${url.pathname}${url.search}${url.hash}`);
}

function clearRunningTaskUrlForTaskHome() {
  if (!window.history || !window.history.replaceState) return;
  const url = new URL(window.location.href);
  const hadTaskContext = url.searchParams.has('task_id') || url.searchParams.has('view') || url.searchParams.has('draft_task_id');
  url.searchParams.delete('task_id');
  url.searchParams.delete('view');
  url.searchParams.delete('draft_task_id');
  url.hash = readableModuleHash(defaultUserModuleId);
  if (hadTaskContext || window.location.hash !== `#${readableModuleHash(defaultUserModuleId)}`) {
    window.history.replaceState(null, '', `${url.pathname}${url.search}${url.hash}`);
  }
}

function isRunningTaskModuleActive() {
  return runningSection instanceof HTMLElement
    && !runningSection.hidden
    && runningSection.classList.contains('is-active');
}

function releaseInitialUserModuleStyle() {
  const styleNode = document.getElementById('initial-user-module-style');
  if (styleNode) styleNode.remove();
  document.documentElement.removeAttribute('data-initial-user-module');
}

function taskRowByTaskId(taskId) {
  const normalizedTaskId = String(taskId || '').trim();
  if (!normalizedTaskId) return null;
  return Array.from(document.querySelectorAll('[data-task-table-row]')).find((row) => {
    if (!(row instanceof HTMLElement)) return false;
    return taskIdFromRow(row) === normalizedTaskId
      || String(row.dataset.taskDeleteId || '').trim() === normalizedTaskId
      || String(row.dataset.taskJobId || '').trim() === normalizedTaskId;
  }) || null;
}

function showTaskNotFoundAndGoHome(taskId) {
  showUserModule(defaultUserModuleId, { instant: true, updateHash: false });
  showCreateConfigAlert('taskNotFoundMessage', 'taskNotFoundTitle');
  if (window.history && window.history.replaceState) {
    const url = new URL(window.location.href);
    url.searchParams.delete('task_id');
    url.searchParams.delete('view');
    url.searchParams.delete('draft_task_id');
    window.history.replaceState(null, '', `${url.pathname}${url.search}#${readableModuleHash(defaultUserModuleId)}`);
  }
}

function restoreTaskDetailFromUrl() {
  const urlParams = new URLSearchParams(window.location.search || '');
  if (urlParams.get('task_error') === 'not_found') {
    showTaskNotFoundAndGoHome('');
    const cleanUrl = new URL(window.location.href);
    cleanUrl.searchParams.delete('task_error');
    window.history.replaceState?.(null, '', `${cleanUrl.pathname}${cleanUrl.search}${cleanUrl.hash}`);
    return true;
  }
  const taskId = String(urlParams.get('task_id') || '').trim();
  if (!taskId) return false;
  const hashTarget = currentModuleFromUrl();
  if (hashTarget === defaultUserModuleId) {
    clearRunningTaskUrlForTaskHome();
    return false;
  }
  const row = taskRowByTaskId(taskId);
  if (!(row instanceof HTMLElement)) {
    showTaskNotFoundAndGoHome(taskId);
    return true;
  }
  const viewButton = row.querySelector('.task-actions .task-action-btn:not(.task-delete-btn)');
  if (!(viewButton instanceof HTMLButtonElement)) {
    showTaskNotFoundAndGoHome(taskId);
    return true;
  }
  viewTaskTableRow(viewButton, { updateUrl: false, allowDraft: false });
  return true;
}

function viewTaskTableRow(button, options = {}) {
  const actions = button?.closest?.('.task-actions');
  const row = button?.closest?.('[data-task-table-row]');
  if (!actions || !row) return;
  const jobId = row.dataset.taskJobId || '';
  const progressText = row.querySelector('.task-progress-line > span')?.textContent || '0%';
  const progress = parseProgressValue(progressText);
  const statusText = row.querySelector('.task-badge')?.textContent?.trim() || '';
  const progressNote = row.querySelector('.task-progress-note')?.textContent?.trim() || '';
  const deleteKind = row.dataset.taskDeleteKind || '';
  const isNotStartedTask = deleteKind === 'draft'
    || statusText.includes('草稿')
    || (progress <= 0 && (progressNote.includes('未开始') || row.querySelector('.task-badge.gray')));
  if (isNotStartedTask) {
    if (options.allowDraft === false) {
      showTaskNotFoundAndGoHome(taskIdFromRow(row));
      return;
    }
    editTaskTableRowConfig(button);
    return;
  }
  const taskId = taskIdFromRow(row);
  const createdLabel = row.children?.[4]?.textContent?.trim() || '';
  const executionInfo = parseTaskExecutionInfo(row);
  const rowModelLabel = taskModelLabelFromRow(row);
  currentRunningArticleSource = String(row.dataset.taskArticleSource || '').trim();
  currentRunningArticleCount = Number.parseInt(row.dataset.taskArticleCount || '0', 10) || 0;
  currentRunningBriefingDownloadUrl = String(row.dataset.taskBriefingDownloadUrl || '').trim();
  currentRunningSummaryExcelDownloadUrl = String(row.dataset.taskSummaryDownloadUrl || '').trim();
  syncRunningDownloadButtons();
  const rowDownloadsReady = Boolean(currentRunningBriefingDownloadUrl && currentRunningSummaryExcelDownloadUrl);
  // 服务器标记为已完成的任务，导出早已结束；此时没有下载地址说明文件已丢失，不是还在运行。
  const rowFinished = statusText.includes('完成') || row.dataset.taskStatus === 'completed';
  const outputsMissing = rowFinished && !rowDownloadsReady;
  const rowStatus = normalizeTaskStatus(statusText);
  const normalizedStatus = rowFinished ? 'completed'
    : (['failed', 'cancelled'].includes(rowStatus) ? rowStatus : 'running');
  currentRunningJobId = jobId ? String(jobId) : `view-${createdLabel}-${progress}`;
  const parsedStartedAt = Number(executionInfo.start_time || 0) > 0
    ? Number(executionInfo.start_time) * 1000
    : Date.parse(createdLabel || '');
  runningStartedAtMs = Number.isFinite(parsedStartedAt) ? parsedStartedAt : Date.now();
  runningServerRemaining = 0;
  updateRunningEstimatedTime(progress, normalizedStatus);
  const hasCreatedLabel = createdLabel && createdLabel !== '-';
  setRunningStartTime(Number(executionInfo.start_time || 0) > 0
    ? formatRunningDateTime(new Date(Number(executionInfo.start_time) * 1000))
    : (hasCreatedLabel ? createdLabel : ''));
  runningDisplayedPercent = rowFinished ? 100 : progress;
  updateRunningProgress(
    {
      status: normalizedStatus,
      progress_percent: progress,
      progress_label: statusText || (progress >= 100 ? '已完成' : '正在抓取'),
      progress_meta: {},
      execution_info: executionInfo,
      elapsed_seconds: executionInfo.execution_seconds || 0,
      ai_model: executionInfo.model || '',
      ai_model_label: rowModelLabel || executionInfo.model_label || '',
      failure_reason: String(row.dataset.taskFailureReason || '').trim(),
      can_rebuild_exports: row.dataset.taskCanRebuild === '1',
      article_source: currentRunningArticleSource,
      article_count: currentRunningArticleCount,
      briefing_download_url: currentRunningBriefingDownloadUrl,
      summary_excel_download_url: currentRunningSummaryExcelDownloadUrl,
      final_outputs_ready: rowDownloadsReady,
      outputs_missing: outputsMissing,
      token_usage: executionInfo.token_usage || {
        input_tokens: executionInfo.input_tokens || 0,
        output_tokens: executionInfo.output_tokens || 0,
        total_tokens: executionInfo.total_tokens || 0,
      },
    },
    rowFinished ? 100 : progress,
    statusText || (progress >= 100 ? '已完成' : '正在抓取'),
  );
  showUserModule('user-create-running-section', { allowRunning: true, updateHash: options.updateUrl !== false });
  if (options.updateUrl !== false) setRunningTaskUrl(taskId || currentRunningJobId, normalizedStatus);
  if (jobId && normalizedStatus === 'running') {
    registerActiveCrawlerJob(jobId);
    pollJob(jobId).catch((error) => {
      if (deletedCrawlerJobIds.has(String(jobId))) return;
      if (currentRunningJobId === String(jobId)) setText(runFeedback, error.message);
    });
  }
}

document.addEventListener('click', (event) => {
  const button = event.target?.closest?.('.task-actions .task-action-btn');
  if (!button || button.matches('[data-delete-task-row], [data-copy-task-row], [data-download-task-row]')) return;
  const actions = button.closest('.task-actions');
  if (!actions || button !== actions.querySelector('.task-action-btn')) return;
  viewTaskTableRow(button);
});

function syncTaskViewActions() {
  document.querySelectorAll('[data-task-table-row]').forEach((row) => {
    const viewButton = row.querySelector('.task-actions .task-action-btn:not(.task-delete-btn)');
    if (!viewButton) return;
    viewButton.hidden = false;
  });
}
renderDefaultBrandLogos();
initializeTaskTableView();
initializeTaskTableSorting();
refreshRepeatTask();
document.getElementById('ir-repeat')?.addEventListener('click', async function () {
  const row=lastCompletedTask();
  if (!row) {refreshRepeatTask();return;}
  this.disabled=true;
  try {
    if (createDraftHasUnsavedChanges && activeDraftTaskId) await saveCreateDraftNow({allowCreate:false});
    await copyTaskTableRow(row,{repeat:true});
  } catch(e) {
    showCreateConfigAlertText(e.message || t('copyTaskFailed'),t('copyTaskFailed'));
  } finally {this.disabled=false;}
});
if (getTaskTableBody()) {
  let repeatFrame;
  new MutationObserver(() => {
    cancelAnimationFrame(repeatFrame);
    repeatFrame=requestAnimationFrame(refreshRepeatTask);
  }).observe(getTaskTableBody(),{childList:true,subtree:true,attributes:true,attributeFilter:['data-task-status','data-task-copy-config']});
}
new MutationObserver(refreshRepeatTask).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
if (currentUserRole === 'admin') {
  initializeResultLibrary();
  window.setInterval(() => {
    if (typeof window.refreshResultLibrary === 'function') window.refreshResultLibrary();
  }, 30000);
}
syncTaskViewActions();
applyAllTaskProgressBarColors();
document.querySelectorAll('[data-task-table-row][data-task-status="running"][data-task-job-id]').forEach((row) => {
  const jobId = row.dataset.taskJobId || '';
  if (!jobId) return;
  registerActiveCrawlerJob(jobId);
  pollJob(jobId).catch(() => {});
});
renderCreateAddedBrandGrid();

function syncCreatePlatformsToCrawlForm(selectedValues) {
  if (!(crawlForm instanceof HTMLFormElement)) return;
  const selectedSet = new Set((selectedValues || []).map((item) => String(item || '').toLowerCase()));
  (selectedValues || []).forEach((value) => {
    const exists = Array.from(crawlForm.querySelectorAll('input[name="news_builtin_platforms"]'))
      .some((input) => input instanceof HTMLInputElement && input.value.toLowerCase() === String(value || '').toLowerCase());
    if (!exists) {
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.name = 'news_builtin_platforms';
      input.value = value;
      input.hidden = true;
      crawlForm.appendChild(input);
    }
  });
  crawlForm.querySelectorAll('input[name="news_builtin_platforms"]').forEach((input) => {
    if (input instanceof HTMLInputElement) {
      input.checked = selectedSet.has(String(input.value || '').toLowerCase());
    }
  });
  syncCreateBrandPreview();
}

function setCreatePreviewNodes(nodes, value, placeholder) {
  nodes.forEach((node) => {
    node.textContent = value;
    node.classList.toggle('is-placeholder', Boolean(placeholder));
  });
}

function currentMappingIndicatorCount(state = null) {
  if (state && Number.isFinite(Number(state.indicator_count))) {
    return Math.max(0, Number(state.indicator_count) || 0);
  }
  if (mappingSheet instanceof HTMLElement) {
    return Array.from(mappingSheet.querySelectorAll('[data-mapping-row]'))
      .filter((row) => mappingIndicatorPlainText(row.querySelector('.mapping-indicator'))).length;
  }
  return 0;
}

function syncCreateMappingPreview(state = null) {
  const count = currentMappingIndicatorCount(state);
  const hasCustomMapping = Boolean(
    (currentMappingUploadMeta && (currentMappingUploadMeta.filename || currentMappingUploadMeta.source !== 'default'))
    || (mappingSheet instanceof HTMLElement && Array.from(mappingSheet.querySelectorAll('[data-mapping-row]'))
      .some((row) => {
        const source = String(row.dataset.mappingSource || '').trim().toLowerCase();
        return source && source !== 'default';
      }))
  );
  if (count > 0) {
    setCreatePreviewNodes(
      createMappingPreviewNodes,
      hasCustomMapping ? t('customMappingLoadedCount', { count }) : t('mappingLoadedCount', { count }),
      false
    );
    return;
  }
  setCreatePreviewNodes(createMappingPreviewNodes, t('mappingNotConfigured'), true);
}

function syncCreateBrandPreview() {
  const selectedBrands = createPlatformGrid
    ? Array.from(createPlatformGrid.querySelectorAll('.platform-card.is-selected'))
        .map((item) => item.querySelector('.platform-brand span:last-child')?.textContent?.trim() || item.dataset.platformValue || '')
        .filter(Boolean)
    : [];
  setCreatePreviewNodes(
    createSelectedBrandPreviewNodes,
    selectedBrands.length ? selectedBrands.join('、') : t('pleaseSelectBrand'),
    !selectedBrands.length
  );

  const addedBrands = createAddedBrandGrid
    ? Array.from(createAddedBrandGrid.querySelectorAll('.platform-card.is-selected'))
        .map((item) => item.querySelector('.platform-brand span:last-child')?.textContent?.trim() || item.dataset.addedBrandValue || '')
        .filter(Boolean)
    : [];
  setCreatePreviewNodes(
    createAddedBrandPreviewNodes,
    addedBrands.length ? addedBrands.join('、') : t('pleaseAddBrand'),
    !addedBrands.length
  );

  syncCreateMappingPreview();
}

function renderCreatePlatformCards() {
  if (!createPlatformGrid) return;
  const platforms = [];
  const seen = new Set();
  const selectedCountry = createRangeSelectedCountries[0];
  const items = selectedCountry ? defaultPresetPlatforms(selectedCountry.code, selectedBrandPreset) : [];
  items.forEach((item) => {
    const value = String(item && item.value || '').trim();
    const key = value.toLowerCase();
    if (!value || seen.has(key)) return;
    seen.add(key);
    platforms.push({ value, label: String(item.label || value) });
  });
  createPlatformGrid.innerHTML = '';
  if (!platforms.length) {
    const empty = document.createElement('div');
    empty.className = 'platform-empty';
    const emptyKey = createRangeSelectedCountries.length ? 'noDefaultBrandForCountry' : 'pleaseSelectCountryRegion';
    empty.setAttribute('data-i18n', emptyKey);
    empty.textContent = t(emptyKey);
    createPlatformGrid.appendChild(empty);
    syncCreatePlatformsToCrawlForm([]);
    syncCreateBrandPreview();
    return;
  }
  platforms.forEach((platform) => {
    const card = document.createElement('button');
    card.className = 'platform-card is-selected';
    card.type = 'button';
    card.dataset.platformValue = platform.value;
      card.innerHTML = `
        <div class="platform-brand">
          ${platformLogoMarkup(platform.label, { staticLogo: true })}
          <span></span>
        </div>
      <span class="platform-check">✓</span>
    `;
    const labelNode = card.querySelector('.platform-brand span:last-child');
    if (labelNode) labelNode.textContent = platform.label;
    card.addEventListener('click', () => {
      card.classList.toggle('is-selected');
      const check = card.querySelector('.platform-check');
      if (check) check.textContent = card.classList.contains('is-selected') ? '✓' : '';
      const selectedValues = Array.from(createPlatformGrid.querySelectorAll('.platform-card.is-selected'))
        .map((item) => item.dataset.platformValue || '');
      syncCreatePlatformsToCrawlForm(selectedValues);
      scheduleCreateDraftAutosave();
    });
    createPlatformGrid.appendChild(card);
  });
  syncCreatePlatformsToCrawlForm(platforms.map((platform) => platform.value));
  syncCreateBrandPreview();
}

function setCreateRangeCountryDropdown(open) {
  if (!createRangeCountryDropdown || !createRangeCountryTrigger) return;
  const picker = createRangeCountryTrigger.closest('.range-country-picker');
  if (open) {
    closeRangeCalendar();
    setRangeFrequencyDropdown(false);
    setCreateAiModelDropdown(false);
    clearRangeActiveLayers(picker);
  }
  createRangeCountryDropdown.hidden = !open;
  createRangeCountryTrigger.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (picker) picker.classList.toggle('is-layer-active', open);
}

createRangeCountryOptions.forEach((option) => {
  const flagCode = flagCodeForCreateRangeCountry(option.dataset.countryCode);
  const img = option.querySelector('img');
  if (img && flagCode) img.src = `https://flagcdn.com/w40/${flagCode}.png`;
  if (img) img.addEventListener('error', () => { img.hidden = true; });
  option.addEventListener('click', () => {
        rememberResearchCountry(option.dataset.countryCode);
    toggleCreateRangeCountry(option.dataset.countryCode || '', option.dataset.countryLabel || option.textContent.trim());
    setCreateRangeCountryDropdown(false);
    createRangeCountryTrigger?.focus();
  });
});
if (createRangeCountryTrigger && createRangeCountryDropdown) {
  const focusCountryOption = (last = false) => {
    const selected = createRangeCountryOptions.find((option) => option.getAttribute('aria-selected') === 'true');
    (selected || createRangeCountryOptions[last ? createRangeCountryOptions.length - 1 : 0])?.focus();
  };
  createRangeCountryTrigger.addEventListener('click', (event) => {
    setCreateRangeCountryDropdown(createRangeCountryDropdown.hidden);
    if (event.detail === 0 && !createRangeCountryDropdown.hidden) focusCountryOption();
  });
  createRangeCountryTrigger.addEventListener('keydown', (event) => {
    if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
    event.preventDefault();
    setCreateRangeCountryDropdown(true);
    focusCountryOption(event.key === 'ArrowUp');
  });
  const picker = createRangeCountryTrigger.closest('.range-country-picker');
  picker?.addEventListener('keydown', (event) => {
    if (createRangeCountryDropdown.hidden) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      setCreateRangeCountryDropdown(false);
      createRangeCountryTrigger.focus();
      return;
    }
    const index = createRangeCountryOptions.indexOf(document.activeElement);
    if (index < 0 || !['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const last = createRangeCountryOptions.length - 1;
    const next = { ArrowDown: Math.min(last, index + 1), ArrowUp: Math.max(0, index - 1), Home: 0, End: last };
    createRangeCountryOptions[next[event.key]]?.focus();
  });
  picker?.addEventListener('focusout', (event) => {
    if (event.relatedTarget && !picker.contains(event.relatedTarget)) setCreateRangeCountryDropdown(false);
  });
}

let rangeFrequencyHideTimer = null;
function setRangeFrequencyDropdown(open) {
  if (!rangeFrequencyDropdown || !rangeFrequencyTrigger) return;
  if (rangeFrequencyTrigger instanceof HTMLButtonElement && rangeFrequencyTrigger.disabled) open = false;
  if (rangeFrequencyHideTimer) {
    window.clearTimeout(rangeFrequencyHideTimer);
    rangeFrequencyHideTimer = null;
  }
  if (open) {
    closeRangeCalendar();
    setCreateRangeCountryDropdown(false);
    setCreateAiModelDropdown(false);
    clearRangeActiveLayers(rangeFrequencyPicker);
    rangeFrequencyDropdown.hidden = false;
    window.requestAnimationFrame(() => {
      rangeFrequencyDropdown.classList.add('is-open');
    });
  } else {
    rangeFrequencyDropdown.classList.remove('is-open');
    rangeFrequencyHideTimer = window.setTimeout(() => {
      rangeFrequencyDropdown.hidden = true;
    }, 340);
  }
  rangeFrequencyTrigger.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (rangeFrequencyPicker) rangeFrequencyPicker.classList.toggle('is-layer-active', open);
  if (rangeScheduleCard) rangeScheduleCard.classList.toggle('is-layer-active', open);
}

function currentScheduleConfig() {
  const enabled = Boolean(rangeScheduleToggle instanceof HTMLButtonElement && rangeScheduleToggle.classList.contains('is-on'));
  return {
    enabled,
    frequency: formatScheduleFrequency(selectedScheduleFrequencies()),
    time: rangeTimeInput instanceof HTMLInputElement ? rangeTimeInput.value.trim() : '',
    email: rangeEmailInput instanceof HTMLInputElement ? rangeEmailInput.value.trim() : '',
  };
}

function syncScheduleHiddenInputs() {
  const config = currentScheduleConfig();
  if (scheduleEnabledInput instanceof HTMLInputElement) scheduleEnabledInput.value = config.enabled ? '1' : '';
  if (scheduleFrequencyInput instanceof HTMLInputElement) scheduleFrequencyInput.value = config.enabled ? config.frequency : '';
  if (scheduleTimeHiddenInput instanceof HTMLInputElement) scheduleTimeHiddenInput.value = config.enabled ? config.time : '';
  if (scheduleEmailHiddenInput instanceof HTMLInputElement) scheduleEmailHiddenInput.value = config.enabled ? config.email : '';
  if (taskNotificationEmailHiddenInput instanceof HTMLInputElement) taskNotificationEmailHiddenInput.value = isEmailNotificationEnabled() ? notificationRecipientEmail() : '';
  if (emailNotificationSourceHiddenInput instanceof HTMLInputElement) emailNotificationSourceHiddenInput.value = isEmailNotificationEnabled() ? currentEmailNotificationSource() : '';
}

let rangeScheduleHideTimer = null;
function syncRangeSchedulePanel(enabled) {
  if (!rangeScheduleGrid) return;
  if (rangeScheduleHideTimer) {
    window.clearTimeout(rangeScheduleHideTimer);
    rangeScheduleHideTimer = null;
  }
  if (enabled) {
    rangeScheduleGrid.hidden = false;
    window.requestAnimationFrame(() => {
      rangeScheduleGrid.classList.remove('is-collapsed');
    });
  } else {
    rangeScheduleGrid.classList.add('is-collapsed');
    rangeScheduleHideTimer = window.setTimeout(() => {
      rangeScheduleGrid.hidden = true;
    }, 340);
  }
}

function setScheduleEnabled(enabled) {
  enabled = false;
  if (rangeScheduleCard) {
    rangeScheduleCard.classList.toggle('is-enabled', enabled);
    rangeScheduleCard.classList.toggle('is-disabled', !enabled);
  }
  syncRangeSchedulePanel(enabled);
  if (rangeScheduleToggle instanceof HTMLButtonElement) {
    rangeScheduleToggle.disabled = true;
    rangeScheduleToggle.classList.toggle('is-on', enabled);
    rangeScheduleToggle.setAttribute('aria-pressed', enabled ? 'true' : 'false');
    rangeScheduleToggle.setAttribute('aria-disabled', 'true');
    rangeScheduleToggle.setAttribute('aria-label', t('scheduleTaskOptional'));
  }
  if (rangeFrequencyTrigger instanceof HTMLButtonElement) {
    rangeFrequencyTrigger.disabled = !enabled;
  }
  if (rangeTimeInput instanceof HTMLInputElement) {
    rangeTimeInput.disabled = !enabled;
  }
  if (rangeEmailInput instanceof HTMLInputElement) {
    rangeEmailInput.disabled = !enabled;
  }
  if (!enabled) setRangeFrequencyDropdown(false);
  syncScheduleHiddenInputs();
  setEmailRecipientMode(currentEmailRecipientMode());
}

if (rangeScheduleToggle instanceof HTMLButtonElement) {
  rangeScheduleToggle.addEventListener('click', () => {
    if (rangeScheduleToggle.disabled) return;
    setScheduleEnabled(!rangeScheduleToggle.classList.contains('is-on'));
    scheduleCreateDraftAutosave();
  });
}
setScheduleEnabled(false);
applyScheduleFrequencyValues(defaultScheduleFrequencies);

rangeFrequencyOptions.forEach((option) => {
  option.addEventListener('click', () => {
    option.classList.toggle('is-selected');
    option.classList.remove('is-toggling');
    void option.offsetWidth;
    option.classList.add('is-toggling');
    window.setTimeout(() => option.classList.remove('is-toggling'), 240);
    applyScheduleFrequencyValues(selectedScheduleFrequencies());
    syncScheduleHiddenInputs();
    setEmailRecipientMode(currentEmailRecipientMode());
    scheduleCreateDraftAutosave();
  });
});
if (rangeFrequencyTrigger) {
  rangeFrequencyTrigger.addEventListener('click', (event) => {
    event.stopPropagation();
    closeRangeCalendar();
    setRangeFrequencyDropdown(rangeFrequencyDropdown ? !rangeFrequencyDropdown.classList.contains('is-open') : false);
  });
}
if (rangeFrequencyDropdown) {
  rangeFrequencyDropdown.addEventListener('click', (event) => {
    event.stopPropagation();
  });
}

function parseScheduleTime(rawValue, options = {}) {
  const raw = String(rawValue || '').trim();
  if (!raw) return { status: 'empty', value: '' };
  let normalized = raw
    .replace(/[：时hH]/g, ':')
    .replace(/[分mM]/g, '.')
    .replace(/\s+/g, '');
  let hour = null;
  let minute = null;
  const allowHourOnly = options.allowHourOnly !== false;
  let match = normalized.match(/^(\d{1,2})[:.](\d{1,2})$/);
  if (match) {
    hour = Number(match[1]);
    minute = Number(match[2]);
  } else if (/^\d{1,4}$/.test(normalized)) {
    if (normalized.length <= 2) {
      if (!allowHourOnly) return { status: 'partial', value: '' };
      hour = Number(normalized);
      minute = 0;
    } else {
      hour = Number(normalized.slice(0, -2));
      minute = Number(normalized.slice(-2));
    }
  }
  if (hour === null || minute === null || !Number.isInteger(hour) || !Number.isInteger(minute)) {
    return { status: 'invalid', value: '' };
  }
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
    return { status: 'invalid', value: '' };
  }
  return {
    status: 'valid',
    value: `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`,
  };
}

function setScheduleTimeFeedback(message, isError = false) {
  if (rangeTimeFeedback) {
    rangeTimeFeedback.textContent = message || '';
    rangeTimeFeedback.classList.toggle('is-error', Boolean(isError));
  }
  if (rangeTimeInput instanceof HTMLInputElement) {
    rangeTimeInput.classList.toggle('has-error', Boolean(isError));
  }
}

function normalizeScheduleTimeInput({ clearInvalid = false, allowHourOnly = true } = {}) {
  if (!(rangeTimeInput instanceof HTMLInputElement)) return;
  const parsed = parseScheduleTime(rangeTimeInput.value, { allowHourOnly });
  if (parsed.status === 'valid') {
    rangeTimeInput.value = parsed.value;
    setScheduleTimeFeedback('', false);
    return;
  }
  if (parsed.status === 'empty') {
    setScheduleTimeFeedback('', false);
    return;
  }
  if (parsed.status === 'partial') return;
  if (clearInvalid) {
    rangeTimeInput.value = '';
    setScheduleTimeFeedback('请输入有效时间，例如 09:00', true);
  }
}

if (rangeTimeInput instanceof HTMLInputElement) {
  rangeTimeInput.addEventListener('input', () => {
    normalizeScheduleTimeInput({ clearInvalid: false, allowHourOnly: false });
    syncScheduleHiddenInputs();
    scheduleCreateDraftAutosave();
  });
  rangeTimeInput.addEventListener('blur', () => {
    normalizeScheduleTimeInput({ clearInvalid: true });
    syncScheduleHiddenInputs();
    scheduleCreateDraftAutosave();
  });
}
if (rangeEmailInput instanceof HTMLInputElement) {
  rangeEmailInput.addEventListener('input', () => {
    syncScheduleHiddenInputs();
    setEmailRecipientMode(currentEmailRecipientMode());
    scheduleCreateDraftAutosave();
  });
  rangeEmailInput.addEventListener('change', () => {
    syncScheduleHiddenInputs();
    setEmailRecipientMode(currentEmailRecipientMode());
    scheduleCreateDraftAutosave();
  });
}

document.addEventListener('click', (event) => {
  const picker = document.getElementById('create-range-country-picker');
  if (picker && !picker.contains(event.target)) setCreateRangeCountryDropdown(false);
  if (rangeFrequencyPicker && !rangeFrequencyPicker.contains(event.target)) setRangeFrequencyDropdown(false);
  if (createAiModelPicker && !createAiModelPicker.contains(event.target)) setCreateAiModelDropdown(false);
});
renderCreateRangeCountries();
renderCreatePlatformCards();
let createCustomRangeHideTimer = null;
function syncCreateCustomRangePanel() {
  if (!createCustomRangePanel) return;
  const activeButton = createRangeChipButtons.find((button) => button.classList.contains('is-active'));
  const shouldShow = Boolean(activeButton && activeButton.dataset.rangeCustom === '1');
  if (createCustomRangeHideTimer) {
    window.clearTimeout(createCustomRangeHideTimer);
    createCustomRangeHideTimer = null;
  }
  if (shouldShow) {
    createCustomRangePanel.hidden = false;
    window.requestAnimationFrame(() => {
      createCustomRangePanel.classList.remove('is-collapsed');
    });
  } else {
    createCustomRangePanel.classList.add('is-collapsed');
    createCustomRangeHideTimer = window.setTimeout(() => {
      createCustomRangePanel.hidden = true;
    }, 340);
  }
}
function ensureUserDaysOption(days) {
  if (!(userDaysInput instanceof HTMLSelectElement)) return;
  const value = String(days || '').trim();
  if (!value) return;
  if (!Array.from(userDaysInput.options).some((option) => option.value === value)) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = value === '1' ? '最近 24 小时' : `最近 ${value} 天`;
    userDaysInput.appendChild(option);
  }
}

function createRangePreviewState() {
  const activeButton = createRangeChipButtons.find((button) => button.classList.contains('is-active'));
  if (!activeButton) return { value: t('pleaseSelectTimeRange'), note: '', placeholder: true };
  const isCustom = activeButton.dataset.rangeCustom === '1';
  if (isCustom) {
    const startDate = createRangeStartDateInput instanceof HTMLInputElement ? createRangeStartDateInput.value.trim() : '';
    const endDate = createRangeEndDateInput instanceof HTMLInputElement ? createRangeEndDateInput.value.trim() : '';
    const value = startDate && endDate ? `${startDate} ~ ${endDate}` : (startDate || endDate || t('pleaseSelectTimeRange'));
    return { value, note: t('customRange'), placeholder: value === t('pleaseSelectTimeRange') };
  }
  const days = activeButton.dataset.rangeDays || '';
  const label = days === '1' ? t('last24Hours') : t(`last${days || '7'}Days`);
  return { value: label, note: '', placeholder: false };
}

function syncCreateRangePreview() {
  const { value, note, placeholder } = createRangePreviewState();
  createRangePreviewNodes.forEach((node) => {
    const mode = node.getAttribute('data-create-range-preview') || 'value';
    if (mode === 'inline') {
      node.textContent = `${value}${note}`;
    } else if (mode === 'note') {
      node.textContent = note;
      node.hidden = !note;
    } else {
      node.textContent = value;
    }
    node.classList.toggle('is-placeholder', Boolean(placeholder));
  });
}

function syncCreateRangeToCrawlForm() {
  const userCountrySelect = document.getElementById('user-country-select');
  if (userCountrySelect instanceof HTMLSelectElement) {
    userCountrySelect.value = selectedCreateCountryCode();
  }
  if (typeof window.syncPaywallModeAvailability === 'function') window.syncPaywallModeAvailability();
  const activeButton = createRangeChipButtons.find((button) => button.classList.contains('is-active'));
  if (!activeButton) {
    syncCreateRangePreview();
    syncUserDateModeFields();
    return;
  }
  const isCustom = activeButton.dataset.rangeCustom === '1';
  if (userDateMode instanceof HTMLSelectElement) userDateMode.value = isCustom ? 'range' : 'days';
  if (isCustom) {
    if (userStartDateInput instanceof HTMLInputElement && createRangeStartDateInput instanceof HTMLInputElement) {
      userStartDateInput.value = createRangeStartDateInput.value;
    }
    if (userEndDateInput instanceof HTMLInputElement && createRangeEndDateInput instanceof HTMLInputElement) {
      userEndDateInput.value = createRangeEndDateInput.value;
    }
  } else {
    const days = activeButton.dataset.rangeDays || '';
    ensureUserDaysOption(days);
    if (userDaysInput instanceof HTMLSelectElement) userDaysInput.value = days;
  }
  syncUserDateModeFields();
  syncCreateRangePreview();
}
createRangeChipButtons.forEach((button) => {
  button.addEventListener('click', () => {
    const shouldCollapseCustom = button.dataset.rangeCustom === '1' && button.classList.contains('is-active');
    createRangeChipButtons.forEach((item) => item.classList.toggle('is-active', !shouldCollapseCustom && item === button));
    syncCreateCustomRangePanel();
    syncCreateRangeToCrawlForm();
    refreshGeneratedCreateTaskName();
    scheduleCreateDraftAutosave();
  });
});
[createRangeStartDateInput, createRangeEndDateInput].forEach((input) => {
  input?.addEventListener('change', refreshGeneratedCreateTaskName);
});
syncCreateCustomRangePanel();

const paywallModeButtons = Array.from(document.querySelectorAll('[data-paywall-mode-btn]'));
const paywallModeHiddenInput = document.getElementById('paywall-mode-hidden-input');
const paywallConfirmPreview = document.querySelector('[data-create-mode-preview]');

const paywallModeHint = document.getElementById('create-paywall-mode-hint');

function paywallModeCountryCode() {
  const userCountrySelect = document.getElementById('user-country-select');
  if (typeof selectedCreateCountryCode === 'function') {
    const code = String(selectedCreateCountryCode() || '').trim().toLowerCase();
    if (code) return code;
  }
  return userCountrySelect instanceof HTMLSelectElement ? String(userCountrySelect.value || '').toLowerCase() : '';
}

function paywallModeSupported() {
  return paywallModeCountries.has(paywallModeCountryCode());
}

// 付费墙专读只有日本的媒体名单：其他国家禁用该选项并回到标准全网，和服务器端的处理一致。
function syncPaywallModeAvailability() {
  const supported = paywallModeSupported();
  paywallModeButtons.forEach((b) => {
    if ((b.dataset.paywallModeBtn || 'standard') !== 'paywall_exclusive') return;
    b.disabled = !supported;
    b.setAttribute('aria-disabled', supported ? 'false' : 'true');
    b.title = supported ? '' : '付费墙专读目前仅支持日本';
    b.style.opacity = supported ? '' : '0.45';
    b.style.cursor = supported ? '' : 'not-allowed';
  });
  const userPaywallSelect = document.getElementById('user-paywall-mode');
  if (userPaywallSelect instanceof HTMLSelectElement) {
    const option = userPaywallSelect.querySelector('option[value="paywall_exclusive"]');
    if (option) option.disabled = !supported;
  }
  if (paywallModeHint) paywallModeHint.hidden = supported;
  const currentMode = (paywallModeHiddenInput && paywallModeHiddenInput.value) || 'standard';
  if (!supported && currentMode === 'paywall_exclusive') setPaywallMode('standard');
}
window.syncPaywallModeAvailability = syncPaywallModeAvailability;

function setPaywallMode(mode) {
  let targetMode = mode === 'paywall_exclusive' ? 'paywall_exclusive' : 'standard';
  if (targetMode === 'paywall_exclusive' && !paywallModeSupported()) targetMode = 'standard';
  paywallModeButtons.forEach((b) => {
    const isActive = (b.dataset.paywallModeBtn || 'standard') === targetMode;
    b.classList.toggle('is-active', isActive);
    b.setAttribute('aria-pressed', isActive ? 'true' : 'false');
  });
  if (paywallModeHiddenInput) paywallModeHiddenInput.value = targetMode;
  if (paywallConfirmPreview) {
    const modeKey = targetMode === 'paywall_exclusive' ? 'paywallModeExclusive' : 'paywallModeStandard';
    paywallConfirmPreview.dataset.i18n = modeKey;
    paywallConfirmPreview.textContent = t(modeKey);
  }
  const userPaywallSelect = document.getElementById('user-paywall-mode');
  if (userPaywallSelect instanceof HTMLSelectElement && userPaywallSelect.value !== targetMode) {
    userPaywallSelect.value = targetMode;
  }
  if (typeof markCreateDraftDirty === 'function') markCreateDraftDirty();
}
window.setPaywallMode = setPaywallMode;

paywallModeButtons.forEach((btn) => {
  btn.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    const mode = btn.dataset.paywallModeBtn || 'standard';
    setPaywallMode(mode);
    if (typeof scheduleCreateDraftAutosave === 'function') {
      scheduleCreateDraftAutosave();
    }
  });
});

document.addEventListener('click', (e) => {
  const btn = e.target && e.target.closest && e.target.closest('[data-paywall-mode-btn]');
  if (!btn) return;
  e.preventDefault();
  const mode = btn.dataset.paywallModeBtn || 'standard';
  setPaywallMode(mode);
  if (typeof scheduleCreateDraftAutosave === 'function') {
    scheduleCreateDraftAutosave();
  }
});

const initialPaywallMode = (paywallModeHiddenInput && paywallModeHiddenInput.value) || 'standard';
setPaywallMode(initialPaywallMode);
syncPaywallModeAvailability();
const paywallCountrySelect = document.getElementById('user-country-select');
if (paywallCountrySelect) paywallCountrySelect.addEventListener('change', syncPaywallModeAvailability);
// 依赖上面的付费墙常量，必须在它们声明之后才能首次调用，否则整段脚本会中断。
syncCreateRangeToCrawlForm();

const createRangeCalendarWeekdays = ['日', '一', '二', '三', '四', '五', '六'];
let activeRangeCalendarInput = null;
let activeRangeCalendarMonth = new Date();

function formatRangeCalendarDate(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function parseRangeCalendarDate(value) {
  const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) return new Date();
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

function notifyRangeCalendarInputChanged(input) {
  if (!(input instanceof HTMLInputElement)) return;
  if (input.hasAttribute('data-system-date-start') || input.hasAttribute('data-system-date-end')) {
    applySystemCustomDateRange();
    return;
  }
  syncCreateRangeToCrawlForm();
  scheduleCreateDraftAutosave();
}

function closeRangeCalendar() {
  document.querySelectorAll('.range-calendar-popover').forEach((popover) => { popover.hidden = true; });
  document.querySelectorAll('.range-calendar-button.is-open').forEach((button) => {
    button.classList.remove('is-open');
    button.setAttribute('aria-expanded', 'false');
  });
  document.querySelectorAll('.range-date-wrap.is-calendar-open').forEach((wrap) => wrap.classList.remove('is-calendar-open'));
  document.querySelectorAll('.range-date-wrap.is-layer-active').forEach((wrap) => wrap.classList.remove('is-layer-active'));
  document.querySelectorAll('.range-section-card.is-layer-active').forEach((card) => card.classList.remove('is-layer-active'));
  activeRangeCalendarInput = null;
}

function renderRangeCalendar(input, monthDate) {
  const wrap = input.closest('.range-date-wrap');
  if (!wrap) return;
  document.querySelectorAll('.range-date-wrap.is-calendar-open').forEach((openWrap) => {
    if (openWrap !== wrap) openWrap.classList.remove('is-calendar-open');
  });
  clearRangeActiveLayers(wrap);
  let popover = wrap.querySelector('.range-calendar-popover');
  if (!popover) {
    popover = document.createElement('div');
    popover.className = 'range-calendar-popover';
    popover.addEventListener('click', (event) => {
      event.stopPropagation();
    });
    wrap.appendChild(popover);
  }
  const selectedDate = parseRangeCalendarDate(input.value);
  const year = monthDate.getFullYear();
  const month = monthDate.getMonth();
  const firstDay = new Date(year, month, 1);
  const gridStart = new Date(year, month, 1 - firstDay.getDay());
  popover.innerHTML = `
    <div class="range-calendar-head">
      <button class="range-calendar-nav is-double is-prev-double" type="button" data-calendar-prev-year aria-label="上一年">«</button>
      <button class="range-calendar-nav is-single" type="button" data-calendar-prev aria-label="上个月">‹</button>
      <div class="range-calendar-title" aria-live="polite"><span>${year}年${String(month + 1).padStart(2, '0')}月</span></div>
      <button class="range-calendar-nav is-single" type="button" data-calendar-next aria-label="下个月">›</button>
      <button class="range-calendar-nav is-double is-next-double" type="button" data-calendar-next-year aria-label="下一年">»</button>
    </div>
    <div class="range-calendar-date-panel" data-calendar-date-panel>
      <div class="range-calendar-week">${createRangeCalendarWeekdays.map((day) => `<span>${day}</span>`).join('')}</div>
      <div class="range-calendar-grid"></div>
      <div class="range-calendar-actions">
        <button class="range-calendar-action" type="button" data-calendar-clear>清空</button>
        <button class="range-calendar-action" type="button" data-calendar-today>今天</button>
      </div>
    </div>
  `;
  const grid = popover.querySelector('.range-calendar-grid');
  for (let index = 0; index < 42; index += 1) {
    const date = new Date(gridStart);
    date.setDate(gridStart.getDate() + index);
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'range-calendar-day';
    button.textContent = String(date.getDate());
    if (date.getMonth() !== month) button.classList.add('is-outside');
    if (formatRangeCalendarDate(date) === formatRangeCalendarDate(selectedDate)) button.classList.add('is-selected');
    button.addEventListener('click', () => {
      input.value = formatRangeCalendarDate(date);
      notifyRangeCalendarInputChanged(input);
      closeRangeCalendar();
    });
    grid.appendChild(button);
  }
  popover.querySelectorAll('[data-calendar-prev]').forEach((button) => {
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      activeRangeCalendarMonth = new Date(year, month - 1, 1);
      renderRangeCalendar(input, activeRangeCalendarMonth);
    });
  });
  popover.querySelectorAll('[data-calendar-prev-year]').forEach((button) => {
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      activeRangeCalendarMonth = new Date(year - 1, month, 1);
      renderRangeCalendar(input, activeRangeCalendarMonth);
    });
  });
  popover.querySelectorAll('[data-calendar-next]').forEach((button) => {
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      activeRangeCalendarMonth = new Date(year, month + 1, 1);
      renderRangeCalendar(input, activeRangeCalendarMonth);
    });
  });
  popover.querySelectorAll('[data-calendar-next-year]').forEach((button) => {
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      activeRangeCalendarMonth = new Date(year + 1, month, 1);
      renderRangeCalendar(input, activeRangeCalendarMonth);
    });
  });
  popover.querySelector('[data-calendar-clear]').addEventListener('click', () => {
    input.value = '';
    notifyRangeCalendarInputChanged(input);
    closeRangeCalendar();
  });
  popover.querySelector('[data-calendar-today]').addEventListener('click', () => {
    const today = new Date();
    input.value = formatRangeCalendarDate(today);
    notifyRangeCalendarInputChanged(input);
    closeRangeCalendar();
  });
  closeRangeCalendar();
  clearRangeActiveLayers(wrap);
  wrap.classList.add('is-calendar-open');
  wrap.classList.add('is-layer-active');
  wrap.closest('.range-section-card')?.classList.add('is-layer-active');
  activeRangeCalendarInput = input;
  const trigger = wrap.querySelector('.range-calendar-button');
  if (trigger) {
    trigger.classList.add('is-open');
    trigger.setAttribute('aria-expanded', 'true');
  }
  popover.hidden = false;
}

function openRangeCalendar(input) {
  if (!(input instanceof HTMLInputElement)) return;
  setCreateRangeCountryDropdown(false);
  setRangeFrequencyDropdown(false);
  setCreateAiModelDropdown(false);
  activeRangeCalendarInput = input;
  activeRangeCalendarMonth = parseRangeCalendarDate(input.value);
  renderRangeCalendar(input, new Date(activeRangeCalendarMonth.getFullYear(), activeRangeCalendarMonth.getMonth(), 1));
}

[createRangeStartDateInput, createRangeEndDateInput].forEach((input) => {
  if (!(input instanceof HTMLInputElement)) return;
  const wrap = input.closest('.range-date-wrap');
  const trigger = wrap?.querySelector('.range-calendar-button');
  input.addEventListener('focus', closeRangeCalendar);
  input.addEventListener('input', () => {
    closeRangeCalendar();
    input.removeAttribute('aria-invalid');
    syncCreateRangeToCrawlForm();
    scheduleCreateDraftAutosave();
  });
  if (!(trigger instanceof HTMLButtonElement)) return;
  trigger.setAttribute('aria-expanded', 'false');
  trigger.addEventListener('click', (event) => {
    event.stopPropagation();
    if (activeRangeCalendarInput === input) closeRangeCalendar();
    else {
      openRangeCalendar(input);
      if (event.detail === 0) (wrap.querySelector('.range-calendar-day.is-selected')
        || wrap.querySelector('.range-calendar-day'))?.focus();
    }
  });
  wrap.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || activeRangeCalendarInput !== input) return;
    event.preventDefault();
    closeRangeCalendar();
    trigger.focus();
  });
  wrap.addEventListener('focusout', (event) => {
    if (event.relatedTarget && !wrap.contains(event.relatedTarget) && activeRangeCalendarInput === input) closeRangeCalendar();
  });
});
let systemDateFilterTimer = 0;
function applySystemDateInputFilter() {
  const select = document.querySelector('[data-system-date-range-select]');
  const trigger = document.querySelector('[data-system-date-range-trigger]');
  if (select instanceof HTMLSelectElement) {
    select.value = 'custom';
    const customOption = Array.from(select.options).find((option) => option.value === 'custom');
    if (trigger instanceof HTMLButtonElement && customOption) {
      const key = customOption.getAttribute('data-i18n') || '';
      if (key) trigger.setAttribute('data-i18n', key);
      trigger.textContent = key ? tWithFallback(key, {}, customOption.textContent.trim()) : customOption.textContent.trim();
    }
  }
  document.querySelectorAll('[data-system-date-range-dropdown] .system-token-range-option').forEach((option) => {
    if (!(option instanceof HTMLElement)) return;
    const selected = option.dataset.rangeValue === 'custom';
    option.classList.toggle('is-selected', selected);
    option.setAttribute('aria-selected', selected ? 'true' : 'false');
  });
  const { startDate, endDate } = systemCustomTrendDates();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(startDate) || !/^\d{4}-\d{2}-\d{2}$/.test(endDate)) return;
  if (startDate > endDate) {
    window.alert('开始日期不能晚于结束日期。');
    return;
  }
  refreshSystemFilteredAnalytics();
}
function scheduleSystemDateInputFilter() {
  if (systemDateFilterTimer) window.clearTimeout(systemDateFilterTimer);
  systemDateFilterTimer = window.setTimeout(applySystemDateInputFilter, 320);
}
document.querySelectorAll('[data-system-date-start], [data-system-date-end]').forEach((input) => {
  if (!(input instanceof HTMLInputElement)) return;
  input.addEventListener('input', () => {
    if (/^\d{4}-\d{2}-\d{2}$/.test(input.value.trim())) notifyRangeCalendarInputChanged(input);
    scheduleSystemDateInputFilter();
  });
  input.addEventListener('change', () => {
    notifyRangeCalendarInputChanged(input);
    applySystemDateInputFilter();
  });
  input.addEventListener('focus', () => openRangeCalendar(input));
  input.addEventListener('click', (event) => {
    event.stopPropagation();
  });
  const trigger = input.closest('.range-date-wrap')?.querySelector('.range-calendar-button');
  if (trigger instanceof HTMLButtonElement) {
    trigger.addEventListener('click', (event) => {
      event.stopPropagation();
      openRangeCalendar(input);
    });
  }
});
document.addEventListener('click', (event) => {
  const target = event.target;
  if (!(target instanceof Node)) return;
  if (!Array.from(document.querySelectorAll('.range-date-wrap')).some((wrap) => wrap.contains(target))) {
    closeRangeCalendar();
  }
});

function renderCreateTaskTags() {
  if (!createTaskTagList) return;
  createTaskTagList.innerHTML = '';
  createTaskTags.forEach((tag, index) => {
    const chip = document.createElement('span');
    chip.className = 'create-tag-chip';
    chip.innerHTML = '<span></span><button type="button">×</button>';
    const label = chip.querySelector('span');
    if (label) label.textContent = tag;
    const removeButton = chip.querySelector('button');
    if (removeButton) {
      removeButton.setAttribute('aria-label', `删除 ${tag}`);
      removeButton.addEventListener('click', () => {
        createTaskTags.splice(index, 1);
        renderCreateTaskTags();
        if (createTaskTagInput instanceof HTMLInputElement) createTaskTagInput.focus();
      });
    }
    createTaskTagList.appendChild(chip);
  });
  if (createTaskTagCounter) createTaskTagCounter.textContent = `${createTaskTags.length}/5`;
  if (createTaskTagsValue instanceof HTMLInputElement) createTaskTagsValue.value = createTaskTags.join(',');
  if (createTaskTagInput instanceof HTMLInputElement) {
    createTaskTagInput.disabled = createTaskTags.length >= 5;
    createTaskTagInput.placeholder = createTaskTags.length >= 5 ? '' : '输入标签，最多 5 个';
  }
}

function selectedCreateBrandValues() {
  const defaultValues = createPlatformGrid
    ? Array.from(createPlatformGrid.querySelectorAll('.platform-card.is-selected'))
        .map((item) => item.dataset.platformValue || '')
        .filter(Boolean)
    : [];
  const addedValues = addedBrandList
    ? Array.from(addedBrandList.querySelectorAll('input[name="news_added_platforms"]:checked'))
        .map((input) => input.value || '')
        .filter(Boolean)
    : [];
  return Array.from(new Set([...defaultValues, ...addedValues].map((item) => String(item || '').trim()).filter(Boolean)));
}

function syncBrandPresetHiddenInput() {
  if (!crawlForm) return;
  let input = crawlForm.querySelector('input[name="brand_preset"]');
  if (!(input instanceof HTMLInputElement)) {
    input = document.createElement('input');
    input.type = 'hidden';
    input.name = 'brand_preset';
    crawlForm.appendChild(input);
  }
  input.value = selectedBrandPreset || 'ecommerce_nps';
}

function syncCreateTaskConfigurationToCrawlForm() {
  syncCreateRangeToCrawlForm();
  syncCreatePlatformsToCrawlForm(selectedCreateBrandValues());
  syncBrandPresetHiddenInput();
  syncScheduleHiddenInputs();
  syncEmailNotificationHiddenInputs();
  syncApiHiddenInputs();
}

let suppressDraftAutosave = false;

const CREATE_TASK_DEFAULT_RANGE_DAYS = '7';
const CREATE_TASK_DEFAULT_MODEL = 'gpt-5.4-mini';
function applyCreateTaskDefaults() {
  const defaultRange = createRangeChipButtons.find((button) => button.dataset.rangeDays === CREATE_TASK_DEFAULT_RANGE_DAYS);
  if (defaultRange) createRangeChipButtons.forEach((button) => button.classList.toggle('is-active', button === defaultRange));
  const defaultModel = createAiModelOptions.find((option) => option.dataset.modelValue === CREATE_TASK_DEFAULT_MODEL);
  if (defaultModel) {
    // Select without testing: opening a new task should not spend an API call.
    selectCreateAiModel(defaultModel);
    if (modelHasPassedTest(CREATE_TASK_DEFAULT_MODEL)) setCreateAiTestResultState('success', t('testPassed'));
  }
}

function resetCreateTaskForNewEntry() {
  suppressDraftAutosave = true;
  createTaskEntryMode = 'new';
  draftAutosaveSequence += 1;
  activeDraftTaskId = '';
  rememberActiveDraftTaskId();
  createDraftHasUnsavedChanges = false;
  selectedBrandPreset = 'ecommerce_nps';
  syncBrandPresetSelection();
  if (createTaskNameInput instanceof HTMLInputElement) {
    createTaskNameInput.value = '';
    syncCreateTaskNamePreview();
  }
  createRangeSelectedCountries.splice(0, createRangeSelectedCountries.length);
  createRangeChipButtons.forEach((button) => button.classList.remove('is-active'));
  if (createRangeStartDateInput instanceof HTMLInputElement) createRangeStartDateInput.value = '';
  if (createRangeEndDateInput instanceof HTMLInputElement) createRangeEndDateInput.value = '';
  activeMappingCountryCode = '';
  resetCurrentTaskMappingState();
  clearCreateAddedBrandsForCopy();
  renderCreateRangeCountries();
  renderCreatePlatformCards();
  resetCreateAiModelPlaceholder({ force: true });
  const priorOption=previousResearchCountry();
  if (priorOption) toggleCreateRangeCountry(priorOption.dataset.countryCode, priorOption.dataset.countryLabel);
  applyCreateTaskDefaults();
  refreshGeneratedCreateTaskName();
  syncCreateCustomRangePanel();
  syncCreateRangeToCrawlForm();
  syncCreateBrandPreview();
  if (emailNotifyCustomInput instanceof HTMLInputElement) emailNotifyCustomInput.value = '';
  setEmailRecipientMode('custom');
  setEmailNotificationEnabled(false);
  setDraftAutosaveState('draftAutoSaved');
  window.setTimeout(() => {
    suppressDraftAutosave = false;
  }, 0);
}

const draftAutosaveStatus = document.getElementById('draft-autosave-status');
const draftAutosaveTime = document.getElementById('draft-autosave-time');
let draftAutosaveTimer = null;
let draftAutosaveInFlight = null;
let draftAutosaveInFlightDraftId = '';
let draftAutosaveAbortController = null;
let draftAutosaveSequence = 0;
let lastDraftAutosavedAt = null;
let draftAutosaveStatusKey = 'draftAutoSaved';
let isSubmittingCreateTask = false;
let createDraftHasUnsavedChanges = false;

function newLocalDraftTaskId(prefix = 'draft') {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function draftTaskIdForSnapshot(snapshot = createActiveTaskSnapshot(), preferredDraftTaskId = activeDraftTaskId) {
  const draftTaskId = String(preferredDraftTaskId || '').trim();
  return isGeneratedDraftTaskId(draftTaskId) ? draftTaskId : '';
}

function canPersistCreateDraft(snapshot = createActiveTaskSnapshot()) {
  if (!snapshot) return false;
  return Boolean(String(snapshot.countryCode || '').trim());
}

function renderDraftAutosaveState() {
  const date = lastDraftAutosavedAt;
  // "Saved" with no save time reads as a broken status; say what will happen instead.
  const statusKey = draftAutosaveStatusKey === 'draftAutoSaved' && !date ? 'draftAutoSaveReady' : draftAutosaveStatusKey;
  if (draftAutosaveStatus) draftAutosaveStatus.textContent = t(statusKey);
  if (draftAutosaveTime) {
    const time = date ? date.toLocaleTimeString(i18nState.language === 'en-US' ? 'en-US' : 'zh-CN', { hour12: false }) : '';
    draftAutosaveTime.textContent = date ? t('draftLastSavedAt', { time }) : '';
  }
}

function setDraftAutosaveState(statusKey, savedAt = null) {
  draftAutosaveStatusKey = statusKey || 'draftAutoSaved';
  if (savedAt instanceof Date) lastDraftAutosavedAt = savedAt;
  renderDraftAutosaveState();
}
renderDraftAutosaveState();

async function saveCreateDraftNow(options = {}) {
  const allowCreate = Boolean(options.allowCreate);
  if (isSubmittingCreateTask) return null;
  if (!(crawlForm instanceof HTMLFormElement)) return null;
  syncCreateTaskConfigurationToCrawlForm();
  ensureCurrentApiSettingsForSubmit();
  let draftSnapshot = createActiveTaskSnapshot();
  if (!canPersistCreateDraft(draftSnapshot)) return null;
  if (!draftTaskIdForSnapshot(draftSnapshot) && allowCreate) {
    activeDraftTaskId = newLocalDraftTaskId(createTaskEntryMode === 'copy' ? 'copy' : 'draft');
    createTaskEntryMode = 'edit';
    rememberActiveDraftTaskId();
    draftSnapshot = createActiveTaskSnapshot();
  }
  if (!draftTaskIdForSnapshot(draftSnapshot)) return null;
  setDraftAutosaveState('draftAutoSaving');
  const formData = new FormData(crawlForm);
  appendCreateTaskNameToFormData(formData);
  const draftTaskId = draftTaskIdForSnapshot(draftSnapshot);
  formData.set('country_code', draftSnapshot.countryCode);
  formData.set('draft_task_id', draftTaskId);
  appendTaskMappingConfig(formData);
  draftAutosaveSequence += 1;
  const saveSequence = draftAutosaveSequence;
  draftAutosaveInFlightDraftId = draftTaskId;
  const abortController = new AbortController();
  draftAutosaveAbortController = abortController;
  const autosaveRequest = fetch('/api/news-form-state', {
    method: 'POST',
    body: formData,
    signal: abortController.signal,
  })
    .then(async (response) => {
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || payload.ok === false) throw new Error(payload.error || t('draftAutoSaveFailed'));
      // 自己保存草稿带来的版本号变化不算“别处改了配置”，不触发同步刷新
      syncCurrentUserConfigVersion(payload);
      if (saveSequence !== draftAutosaveSequence) return payload;
      setDraftAutosaveState('draftAutoSaved', new Date());
      createDraftHasUnsavedChanges = false;
      return payload;
    })
    .catch((error) => {
      if (error?.name === 'AbortError') return null;
      if (saveSequence !== draftAutosaveSequence) return null;
      setDraftAutosaveState('draftAutoSaveFailed');
      throw error;
    })
    .finally(() => {
      if (saveSequence === draftAutosaveSequence) {
        draftAutosaveInFlight = null;
        draftAutosaveInFlightDraftId = '';
        draftAutosaveAbortController = null;
      }
    });
  draftAutosaveInFlight = autosaveRequest;
  return draftAutosaveInFlight;
}

function isCreateConfigModuleId(moduleId) {
  return moduleId === 'user-create-range-section'
    || moduleId === 'user-create-brand-section'
    || moduleId === 'user-create-confirm-section';
}

function saveCreateDraftOnLeave() {
  if (suppressDraftAutosave || isSubmittingCreateTask || !createDraftHasUnsavedChanges) return;
  try {
    if (draftAutosaveTimer) {
      window.clearTimeout(draftAutosaveTimer);
      draftAutosaveTimer = null;
    }
    syncCreateTaskConfigurationToCrawlForm();
    ensureCurrentApiSettingsForSubmit();
    let draftSnapshot = createActiveTaskSnapshot();
    const draftTaskId = draftTaskIdForSnapshot(draftSnapshot);
    const allowCreate = !draftTaskId;
    if (allowCreate) {
      activeDraftTaskId = newLocalDraftTaskId(createTaskEntryMode === 'copy' ? 'copy' : 'draft');
      createTaskEntryMode = 'edit';
      rememberActiveDraftTaskId();
      draftSnapshot = createActiveTaskSnapshot();
    }
    const effectiveDraftTaskId = draftTaskIdForSnapshot(draftSnapshot);
    if (!effectiveDraftTaskId) return;
    upsertDraftTaskRow(draftSnapshot, effectiveDraftTaskId);
    saveCreateDraftNow({ allowCreate: false }).catch((error) => {
      console.warn(error instanceof Error ? error.message : 'Draft autosave failed');
    });
  } catch (error) {
    console.warn(error instanceof Error ? error.message : 'Draft autosave failed');
  }
}

function saveCreateDraftBeforeUnload() {
  if (suppressDraftAutosave || isSubmittingCreateTask || !createDraftHasUnsavedChanges) return;
  const currentActive = document.querySelector('[data-user-module].is-active');
  if (!currentActive || !isCreateConfigModuleId(currentActive.id)) return;
  if (!(crawlForm instanceof HTMLFormElement)) return;
  syncCreateTaskConfigurationToCrawlForm();
  ensureCurrentApiSettingsForSubmit();
  let draftSnapshot = createActiveTaskSnapshot();
  if (!canPersistCreateDraft(draftSnapshot)) return;
  if (!draftTaskIdForSnapshot(draftSnapshot)) {
    // 新建任务还没存过草稿时直接刷新页面：先给它一个草稿编号再存，刷新后按编号恢复，选好的国家、模型、映射和名称不丢
    activeDraftTaskId = newLocalDraftTaskId(createTaskEntryMode === 'copy' ? 'copy' : 'draft');
    createTaskEntryMode = 'edit';
    rememberActiveDraftTaskId();
    draftSnapshot = createActiveTaskSnapshot();
    if (!draftTaskIdForSnapshot(draftSnapshot)) return;
  }
  const formData = new FormData(crawlForm);
  appendCreateTaskNameToFormData(formData);
  const draftTaskId = draftTaskIdForSnapshot(draftSnapshot);
  formData.set('country_code', draftSnapshot.countryCode);
  formData.set('draft_task_id', draftTaskId);
  appendTaskMappingConfig(formData);
  if (navigator.sendBeacon) {
    navigator.sendBeacon(urlWithAuthSession('/api/news-form-state'), formData);
    createDraftHasUnsavedChanges = false;
  }
}

function refreshCurrentDraftTaskRow() {
  return;
}

function scheduleCreateDraftAutosave() {
  if (suppressDraftAutosave || isRestoringTaskConfig) return;
  if (draftAutosaveTimer) window.clearTimeout(draftAutosaveTimer);
  createDraftHasUnsavedChanges = true;
  setDraftAutosaveState('draftUnsavedChanges');
}

let createMissingEntries = [];
function createMissingHost(anchor) {
  return anchor?.closest?.('.create-field, .range-ai-tools, .range-date-field') || anchor?.parentElement || null;
}
function clearCreateMissing(entry) {
  (entry ? [entry] : createMissingEntries).forEach(({ host }) => {
    host.classList.remove('gx-missing');
    host.removeAttribute('data-missing');
  });
  createMissingEntries = entry ? createMissingEntries.filter((item) => item !== entry) : [];
}
function markCreateMissing(items) {
  clearCreateMissing();
  createMissingEntries = items.map((item) => ({ ...item, host: createMissingHost(item.anchor) })).filter((item) => item.host);
  createMissingEntries.forEach(({ host, text }) => {
    host.classList.add('gx-missing');
    host.setAttribute('data-missing', text);
  });
  const first = createMissingEntries[0];
  if (!first) return;
  window.requestAnimationFrame(() => {
    first.host.scrollIntoView({ block: 'center', behavior: 'smooth' });
    items[0].anchor?.focus?.({ preventScroll: true });
  });
}
// 补上哪一项，哪一项的红框就撤掉
['click', 'change', 'input'].forEach((type) => document.addEventListener(type, () => {
  if (!createMissingEntries.length) return;
  window.setTimeout(() => createMissingEntries.filter((item) => item.done()).forEach(clearCreateMissing), 0);
}, true));

function validateCreateRangeStepConfiguration(options = {}) {
  const requireAiTest = options.requireAiTest !== false;
  syncCreateTaskConfigurationToCrawlForm();
  const selectedCountry = createRangeSelectedCountries[0];
  const activeRangeButton = createRangeChipButtons.find((button) => button.classList.contains('is-active'));
  const pickedModel = resolveModelSelectionValue(createAiModelSelect instanceof HTMLSelectElement ? createAiModelSelect.value.trim() : '');
  const missing = [];
  const need = (label, anchor, done) => missing.push({ anchor, done, text: t('missingCreateFields', { fields: label }) });
  if (!selectedCountry || !selectedCountry.code) need(t('countryRegion'), createRangeCountryTrigger, () => Boolean(selectedCreateCountryCode()));
  if (!activeRangeButton) need(t('timeRange'), createRangeChipButtons[0], () => createRangeChipButtons.some((button) => button.classList.contains('is-active')));
  if (!pickedModel) need(t('aiModelFieldName'), createAiModelTrigger, () => Boolean(selectedCreateAiModelValue()));
  if (options.includeBrand && !selectedCreateBrandValues().length) need(t('brandFieldName'), createPlatformGrid, () => selectedCreateBrandValues().length > 0);
  createAlertFocusTarget = null;
  if (missing.length) {
    showUserModule(selectedCountry?.code && activeRangeButton && pickedModel ? 'user-create-brand-section' : 'user-create-range-section');
    markCreateMissing(missing);
    return false;
  }
  clearCreateMissing();
  if (activeRangeButton.dataset.rangeCustom === '1') {
    const startDate = createRangeStartDateInput instanceof HTMLInputElement ? createRangeStartDateInput.value.trim() : '';
    const endDate = createRangeEndDateInput instanceof HTMLInputElement ? createRangeEndDateInput.value.trim() : '';
    const validDate = (value) => {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
      const parsed = new Date(value + 'T00:00:00Z');
      return Number.isFinite(parsed.valueOf()) && parsed.toISOString().slice(0, 10) === value;
    };
    const startValid = validDate(startDate);
    const endValid = validDate(endDate);
    if (!startValid || !endValid || startDate > endDate) {
      const badInput = !startValid || (endValid && startDate > endDate)
        ? createRangeStartDateInput : createRangeEndDateInput;
      closeRangeCalendar();
      badInput?.setAttribute('aria-invalid', 'true');
      createAlertFocusTarget = badInput;
      showUserModule('user-create-range-section', { focusHighlight: true });
      showCreateConfigAlert(startDate && endDate ? 'invalidCustomDateRange' : 'completeCustomDateRange');
      return false;
    }
  }
  const createSelectedModel = resolveModelSelectionValue(createAiModelSelect instanceof HTMLSelectElement ? createAiModelSelect.value.trim() : '');
  if (!createSelectedModel) {
    showUserModule('user-create-range-section', { focusHighlight: true });
    showCreateConfigAlert('selectAiModelBeforeCreate');
    return false;
  }
  const selectedModelValue = createSelectedModel;
  if (requireAiTest && !apiKeyForModel(selectedModelValue)) {
    showUserModule('user-results-section', { focusHighlight: true });
    showCreateConfigAlert('fillApiKeyAndTest', 'configIncomplete', { model: apiModelDisplayName(selectedModelValue) });
    return false;
  }
  if (requireAiTest && !modelHasPassedTest(selectedModelValue)) {
    showUserModule('user-results-section', { focusHighlight: true });
    showCreateConfigAlert('testApiConnectivity', 'configIncomplete', { model: apiModelDisplayName(selectedModelValue) });
    return false;
  }
  return true;
}

function validateCreateTaskConfiguration(options = {}) {
  if (!validateCreateRangeStepConfiguration({ ...options, includeBrand: true })) return false;
  if (!selectedCreateBrandValues().length) {
    showUserModule('user-create-brand-section', { focusHighlight: true });
    createAlertFocusTarget = createBrandNameInput;
    showCreateConfigAlert('selectBrandBeforeCreate');
    return false;
  }
  return true;
}

function addCreateTaskTag(rawTag) {
  const tag = String(rawTag || '').trim();
  if (!tag || createTaskTags.length >= 5) return;
  const exists = createTaskTags.some((item) => item.toLowerCase() === tag.toLowerCase());
  if (!exists) {
    createTaskTags.push(tag);
    renderCreateTaskTags();
  }
  if (createTaskTagInput instanceof HTMLInputElement) createTaskTagInput.value = '';
}

if (createTaskTagInput instanceof HTMLInputElement) {
  createTaskTagInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault();
      addCreateTaskTag(createTaskTagInput.value);
    } else if (event.key === 'Backspace' && !createTaskTagInput.value && createTaskTags.length) {
      createTaskTags.pop();
      renderCreateTaskTags();
    }
  });
  createTaskTagInput.addEventListener('blur', () => addCreateTaskTag(createTaskTagInput.value));
}
if (createTaskTagEditor) {
  createTaskTagEditor.addEventListener('click', () => {
    if (createTaskTagInput instanceof HTMLInputElement && !createTaskTagInput.disabled) createTaskTagInput.focus();
  });
}
renderCreateTaskTags();

function isEmailModuleTarget(targetId) {
  return targetId === 'user-email-settings-section' || targetId === 'user-email-template-section';
}

function canAccessUserModule(targetId) {
  if (isEmailModuleTarget(String(targetId || ''))) {
    return false;
  }
  if (String(targetId || '') === 'user-system-settings-section') {
    return currentUserRole === 'admin' || currentUserRole === 'power_user';
  }
  return currentUserRole === 'admin' || !adminOnlyUserModules.has(String(targetId || ''));
}

function showPermissionDeniedMessage() {
  try {
    window.localStorage.removeItem('marketNewsPermissionDenied');
  } catch (error) {}
  const message = '您没有权限访问该页面。';
  const feedback = document.getElementById('export-feedback') || document.querySelector('.muted');
  if (feedback instanceof HTMLElement) {
    feedback.textContent = message;
  } else {
    window.alert(message);
  }
}

function setEmailNavOpen(isOpen) {
  if (emailNavGroup instanceof HTMLElement) emailNavGroup.classList.toggle('is-open', Boolean(isOpen));
  if (emailNavToggle instanceof HTMLButtonElement) emailNavToggle.setAttribute('aria-expanded', String(Boolean(isOpen)));
}

if (emailNavToggle instanceof HTMLButtonElement) {
  emailNavToggle.addEventListener('click', () => {
    return;
    const isOpen = emailNavGroup instanceof HTMLElement && emailNavGroup.classList.contains('is-open');
    if (isOpen) {
      setEmailNavOpen(false);
      return;
    }
    showUserModule('user-email-settings-section');
  });
}

const sidebarMenuToggle = document.getElementById('workspace-menu-toggle');
const sidebar = sidebarMenuToggle?.closest('.app-sidebar');

function setSidebarMenuOpen(open) {
  if (!sidebar || !sidebarMenuToggle) return;
  sidebar.toggleAttribute('data-menu-open', open);
  sidebarMenuToggle.setAttribute('aria-expanded', String(open));
}
sidebarMenuToggle?.addEventListener('click', () => setSidebarMenuOpen(!sidebar.hasAttribute('data-menu-open')));
sidebar?.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape' || !sidebar.hasAttribute('data-menu-open')) return;
  setSidebarMenuOpen(false);
  sidebarMenuToggle.focus();
});

function currentModuleFromUrl() {
  const hash = String(window.location.hash || '').replace(/^#/, '');
  if (hash.startsWith('user-')) return hash;
  return Object.keys(window.readableModuleHashes || {}).find((id) => readableModuleHash(id) === hash) || '';
}

function updateModuleUrl(targetId, previousTargetId) {
  const url = new URL(window.location.href);
  const sameView = currentModuleFromUrl() === targetId;
  if (targetId !== 'user-create-running-section') {
    url.searchParams.delete('task_id');
    url.searchParams.delete('view');
  }
  if (!isCreateConfigModuleId(targetId)) url.searchParams.delete('draft_task_id');
  url.hash = readableModuleHash(targetId);
  if (url.href === window.location.href) return;
  const method = previousTargetId && !sameView ? 'pushState' : 'replaceState';
  window.history[method](null, '', url.pathname + url.search + url.hash);
}

let npsModuleLoad = null;
let npsStylesLoad = null;
function loadNpsModule(section) {
  if (!section || section.dataset.npsReady === '1' || npsModuleLoad) return npsModuleLoad;
  const status = section.querySelector('.nps-load-status');
  const retry = section.querySelector('[data-load-nps]');
  const loadingText = () => i18nState.language === 'en-US' ? 'Opening NPS attribution…' : '正在打开归因分析…';
  status.textContent = loadingText();
  section.setAttribute('aria-busy', 'true');
  retry.hidden = true;
  const loadAsset = (tag, url) => {
    const link = tag === 'link';
    return new Promise((resolve, reject) => {
      const node = document.createElement(tag);
      if (link) {
        node.rel = 'stylesheet';
        node.href = url;
      } else {
        node.src = url;
      }
      node.addEventListener('load', resolve, { once: true });
      node.addEventListener('error', () => { node.remove(); reject(new Error('Asset unavailable')); }, { once: true });
      document.head.append(node);
    });
  };
  npsStylesLoad ||= loadAsset('link', section.dataset.npsStyle).catch((error) => {
    npsStylesLoad = null;
    throw error;
  });
  const script = window.bindAnomalyModule ? Promise.resolve() : loadAsset('script', section.dataset.npsScript);
  const view = fetch(section.dataset.npsView, { headers: { Accept: 'application/json' } })
    .then(async (response) => {
      if (!response.ok) throw new Error('View unavailable');
      const payload = await response.json();
      if (!payload.html) throw new Error('View unavailable');
      return payload.html;
    });
  npsModuleLoad = Promise.all([npsStylesLoad, script, view]).then(([, , html]) => {
    const previous = section.innerHTML;
    section.innerHTML = html;
    try {
      applyTranslations(section);
      window.bindAnomalyModule();
      section.dataset.npsReady = '1';
    } catch (error) {
      section.innerHTML = previous;
      throw error;
    }
  }).catch(() => {
    const newStatus = section.querySelector('.nps-load-status');
    const newRetry = section.querySelector('[data-load-nps]');
    if (newStatus) {
      newStatus.dataset.i18n = 'npsLoadFailed';
      newStatus.textContent = i18nState.language === 'en-US'
        ? 'NPS attribution could not load.' : '归因分析暂时无法打开。';
    }
    if (newRetry) newRetry.hidden = false;
  }).finally(() => {
    section.removeAttribute('aria-busy');
    npsModuleLoad = null;
  });
  return npsModuleLoad;
}
document.getElementById('user-anomaly-section')?.addEventListener('click', (event) => {
  if (event.target.closest('[data-load-nps]')) loadNpsModule(event.currentTarget);
});

function showUserModule(targetId, options = {}) {
  const safeTargetId = targetId === 'user-range-section' ? defaultUserModuleId : targetId;
  if (!canAccessUserModule(safeTargetId)) {
    showUserModule(defaultUserModuleId, { ...options, updateHash: true, instant: true });
    showPermissionDeniedMessage();
    return;
  }
  if (safeTargetId === 'user-create-running-section' && !options.allowRunning && !selectedCreateAiModelCanStart()) {
    const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
    if (selectedModel) {
      showCreateConfigAlert(selectedCreateAiModelBlockMessageKey(), 'configIncomplete', { model: apiModelDisplayName(selectedModel) });
    } else {
      showCreateConfigAlert('selectAiModelBeforeCreate');
    }
    showUserModule(selectedModel ? 'user-create-confirm-section' : 'user-create-range-section', { focusHighlight: true });
    return;
  }
  if (safeTargetId === 'user-create-running-section' && !options.allowRunning && !userCreateTaskReadyToRun) {
    showUserModule('user-create-confirm-section', { focusHighlight: true });
    return;
  }
  const requestedTarget = document.getElementById(safeTargetId);
  const inlineTarget = requestedTarget && !requestedTarget.matches('[data-user-module]') ? requestedTarget : null;
  const inlineHost = inlineTarget ? inlineTarget.closest('[data-user-module]') : null;
  const target = inlineTarget
    ? (inlineHost || document.getElementById('user-create-range-section'))
    : (requestedTarget || document.getElementById(defaultUserModuleId));
  if (!target || !target.matches('[data-user-module]')) return;
  const currentActiveBeforeSwitch = document.querySelector('[data-user-module].is-active');
  GXUI.savePosition(currentActiveBeforeSwitch,target);
  if (target === lu6ManualHost && currentActiveBeforeSwitch && currentActiveBeforeSwitch !== target) {
    lu6ReturnId = currentActiveBeforeSwitch.id;
  }
  const shouldSaveCreateDraftAfterSwitch = (
    currentActiveBeforeSwitch
    && isCreateConfigModuleId(currentActiveBeforeSwitch.id)
    && !isCreateConfigModuleId(target.id)
    && target.id !== 'user-create-running-section'
  );
  releaseInitialUserModuleStyle();
  userModuleSections.forEach((section) => {
    const isActive = section === target;
    section.hidden = !isActive;
    section.classList.toggle('is-active', isActive);
  });
  if (target.id === 'user-anomaly-section') loadNpsModule(target);
  const activeNavTargetId = inlineTarget ? inlineTarget.id : target.id;
  getUserModuleButtons().forEach((button) => {
    const isActive = button.dataset.target === activeNavTargetId;
    button.classList.toggle('is-active', isActive);
    if (isActive) {
      button.setAttribute('aria-current', 'page');
    } else {
      button.removeAttribute('aria-current');
    }
  });
  setEmailNavOpen(isEmailModuleTarget(activeNavTargetId));
  if (target.id === 'user-results-section' && userManualDetails instanceof HTMLDetailsElement && options.openManual) {
    userManualDetails.open = true;
  }
  if (target.id === defaultUserModuleId) {
    if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView();
    refreshHomeTaskCounters();
  }
  if (target.id === 'user-system-settings-section' && (!currentActiveBeforeSwitch || currentActiveBeforeSwitch.id !== target.id)) {
    refreshSystemTokenDashboard();
  }
  if (target.id === 'user-email-settings-section' && (!currentActiveBeforeSwitch || currentActiveBeforeSwitch.id !== target.id)) {
    if (typeof refreshEmailLogs === 'function') refreshEmailLogs();
  }
  if (options.updateHash !== false && window.history?.replaceState) {
    updateModuleUrl(activeNavTargetId, currentActiveBeforeSwitch?.id);
  }
  if (sidebar?.hasAttribute('data-menu-open')) {
    const wasFocusedInNav = sidebar.contains(document.activeElement);
    setSidebarMenuOpen(false);
    if (wasFocusedInNav && sidebarMenuToggle.offsetWidth) {
      const heading = target.querySelector('h1, h2');
      if (heading) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
      } else {
        sidebarMenuToggle.focus({ preventScroll: true });
      }
    }
  }
  try {
    window.localStorage.setItem(userModuleStorageKey, target.id);
  } catch (error) {}
  if (inlineTarget) {
    inlineTarget.scrollIntoView({ behavior: options.instant ? 'auto' : 'smooth', block: 'start' });
  } else if (!GXUI.restorePosition(target,options)) {
    window.scrollTo({ top: 0, behavior: options.instant ? 'auto' : 'smooth' });
  }
  if (options.focusHighlight) {
    const highlightTarget = inlineTarget || target;
    if (highlightTarget) {
      highlightTarget.classList.remove('create-focus-highlight');
      window.requestAnimationFrame(() => {
        highlightTarget.classList.add('create-focus-highlight');
        window.setTimeout(() => {
          highlightTarget.classList.remove('create-focus-highlight');
        }, 2300);
      });
    }
  }
  syncCreateStepNavWithScroll();
  if (shouldSaveCreateDraftAfterSwitch) {
    window.setTimeout(saveCreateDraftOnLeave, 0);
  }
}

function setCreateStepNavActive(stepId) {
  if (!stepId) return;
  getUserModuleButtons().forEach((button) => {
    const isCreateStep = button.dataset.target === 'user-create-range-section'
      || button.dataset.target === 'user-create-brand-section'
      || button.dataset.target === 'user-create-confirm-section';
    if (!isCreateStep) return;
    const isActive = button.dataset.target === stepId;
    button.classList.toggle('is-active', isActive);
    if (isActive) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });
}

function syncCreateStepNavWithScroll() {
  const createPage = document.getElementById('user-create-range-section');
  if (!(createPage instanceof HTMLElement) || createPage.hidden || !createPage.classList.contains('is-active')) return;
  const brandSection = document.getElementById('user-create-brand-section');
  const confirmSection = document.getElementById('user-create-confirm-section');
  const threshold = Math.min(window.innerHeight * 0.34, 260);
  let activeStepId = 'user-create-range-section';
  if (brandSection instanceof HTMLElement && brandSection.getBoundingClientRect().top <= threshold) {
    activeStepId = 'user-create-brand-section';
  }
  if (confirmSection instanceof HTMLElement && confirmSection.getBoundingClientRect().top <= threshold) {
    activeStepId = 'user-create-confirm-section';
  }
  setCreateStepNavActive(activeStepId);
}

let createStepScrollTicking = false;
window.addEventListener('scroll', () => {
  if (createStepScrollTicking) return;
  createStepScrollTicking = true;
  window.requestAnimationFrame(() => {
    createStepScrollTicking = false;
    syncCreateStepNavWithScroll();
  });
}, { passive: true });
window.addEventListener('resize', syncCreateStepNavWithScroll);

document.addEventListener('click', (event) => {
  const button = event.target?.closest?.('.js-user-nav[data-target]');
  if (!(button instanceof HTMLElement)) return;
  event.preventDefault();
  if (button.hasAttribute('data-new-create-task')) {
    resetCreateTaskForNewEntry();
  }
  const targetId = button.dataset.target || defaultUserModuleId;
  const isForwardCreateNav = !button.classList.contains('confirm-edit-btn');
  if (isForwardCreateNav && targetId === 'user-create-brand-section' && !validateCreateRangeStepConfiguration({ requireAiTest: false })) {
    return;
  }
  if (button.classList.contains('confirm-create-btn') && !validateCreateTaskConfiguration({ requireAiTest: false })) {
    return;
  }
  if (isForwardCreateNav && targetId === 'user-create-confirm-section' && !validateCreateTaskConfiguration({ requireAiTest: false })) {
    return;
  }
  showUserModule(targetId, {
    focusHighlight: button.classList.contains('confirm-edit-btn'),
  });
});
window.__marketNewsPrimaryNavReady = () => true;

if (crawlForm instanceof HTMLFormElement) {
  crawlForm.addEventListener('input', (event) => {
    if (event.target instanceof HTMLElement && event.target.closest('[data-user-module]')) {
      scheduleCreateDraftAutosave();
    }
  });
  crawlForm.addEventListener('change', (event) => {
    if (event.target instanceof HTMLElement && event.target.closest('[data-user-module]')) {
      scheduleCreateDraftAutosave();
    }
  });
}
window.addEventListener('pagehide', saveCreateDraftBeforeUnload);

document.querySelectorAll('.confirm-create-btn').forEach((button) => {
  button.addEventListener('click', () => {
    if (button instanceof HTMLButtonElement && button.disabled) return;
    if (!validateCreateTaskConfiguration({ requireAiTest: false })) return;
    if (!selectedCreateAiModelCanStart()) {
      const selectedModel = resolveModelSelectionValue(selectedCreateAiModelValue());
      if (selectedModel) {
        showCreateConfigAlert(selectedCreateAiModelBlockMessageKey(), 'configIncomplete', { model: apiModelDisplayName(selectedModel) });
      } else {
        showCreateConfigAlert('selectAiModelBeforeCreate');
      }
      return;
    }
    if (crawlForm instanceof HTMLFormElement) {
      crawlForm.requestSubmit();
    }
  });
});
syncConfirmCreateButtonState();

document.querySelectorAll('[data-running-action]').forEach((button) => {
  button.addEventListener('click', async (event) => {
    event.preventDefault();
    event.stopPropagation();
    const action = button.getAttribute('data-running-action');
    if (!currentRunningArticleSource || (action === 'briefing' && !currentRunningBriefingDownloadUrl) || (action === 'summary' && !currentRunningSummaryExcelDownloadUrl)) {
      try {
        await refreshCurrentRunningDownloadState();
      } catch (error) {}
    }
    if (action === 'briefing') {
      if (downloadUserExportUrl(currentRunningBriefingDownloadUrl, runningActionFeedback)) return;
      setText(runningActionFeedback || exportFeedback, '');
    } else {
      if (downloadUserExportUrl(currentRunningSummaryExcelDownloadUrl, runningActionFeedback)) return;
      setText(runningActionFeedback || exportFeedback, '');
    }
  });
});

const initialUserModuleId = (() => {
  const urlParams = new URLSearchParams(window.location.search || '');
  const hashTarget = String(window.location.hash || '').replace(/^#/, '');
  if (hashTarget === defaultUserModuleId) return defaultUserModuleId;
  const hasTaskDetailQuery = Boolean(String(urlParams.get('task_id') || '').trim());
  if (hasTaskDetailQuery) return 'user-create-running-section';
  let forceTaskHome = false;
  try {
    forceTaskHome = window.sessionStorage.getItem(forceTaskHomeStorageKey) === '1';
    window.sessionStorage.removeItem(forceTaskHomeStorageKey);
    window.sessionStorage.removeItem(legacyForceTaskHomeStorageKey);
  } catch (error) {}
  if (forceTaskHome) {
    try {
      window.localStorage.removeItem(userModuleStorageKey);
      window.localStorage.removeItem(legacyUserModuleStorageKey);
    } catch (error) {}
    if (window.location.hash && window.history && window.history.replaceState) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    return defaultUserModuleId;
  }
  const hasArticleQuery = ['article_source', 'article_platform', 'article_keyword', 'article_limit', 'article_starred_only']
    .some((key) => urlParams.has(key));
  if (hasArticleQuery) return defaultUserModuleId;
  if (hashTarget === 'user-range-section') return defaultUserModuleId;
  if (hashTarget === 'user-create-running-section') return hashTarget;
  if (hashTarget === 'user-manual-section') return defaultUserModuleId;
  if (hashTarget === 'user-create-brand-section') return hashTarget;
  if (hashTarget === 'user-create-confirm-section') return hashTarget;
  if (userModuleSections.some((section) => section.id === hashTarget)) {
    if (canAccessUserModule(hashTarget)) return hashTarget;
    try {
      window.localStorage.setItem('marketNewsPermissionDenied', '1');
      window.localStorage.removeItem(userModuleStorageKey);
      window.localStorage.removeItem(legacyUserModuleStorageKey);
    } catch (error) {}
    if (window.history && window.history.replaceState) {
      const deniedUrl = new URL(window.location.href);
      deniedUrl.hash = 'user-home-section';
      window.history.replaceState(null, '', `${deniedUrl.pathname}${deniedUrl.search}${deniedUrl.hash}`);
    }
    return defaultUserModuleId;
  }
  try {
    const storedTarget = window.localStorage.getItem(userModuleStorageKey);
    if (storedTarget === 'user-range-section') return defaultUserModuleId;
    if (userModuleSections.some((section) => section.id === storedTarget)) {
      if (canAccessUserModule(storedTarget)) return storedTarget;
      window.localStorage.removeItem(userModuleStorageKey);
      window.localStorage.removeItem(legacyUserModuleStorageKey);
      window.localStorage.setItem('marketNewsPermissionDenied', '1');
    }
  } catch (error) {}
  return defaultUserModuleId;
})();
const hasRestoredTaskDetail = restoreTaskDetailFromUrl();
if (!hasRestoredTaskDetail) {
  showUserModule(initialUserModuleId, { instant: true, updateHash: false, openManual: window.location.hash === '#user-manual-section', allowRunning: initialUserModuleId === 'user-create-running-section' });
}
showReadableModuleHash();
if (!currentModuleFromUrl() && !hasRestoredTaskDetail) {
  updateModuleUrl(initialUserModuleId);
}
window.addEventListener('popstate', () => {
  const targetId = currentModuleFromUrl() || defaultUserModuleId;
  if (targetId === 'user-create-running-section' && restoreTaskDetailFromUrl()) return;
  showUserModule(targetId === 'user-create-running-section' ? defaultUserModuleId : targetId, {
    instant: true, updateHash: false,
  });
});
try {
  const urlDraftTaskId = new URLSearchParams(window.location.search || '').get('draft_task_id') || '';
  const restoredDraftTaskId = urlDraftTaskId || (isCreateConfigModuleId(initialUserModuleId)
    ? window.sessionStorage.getItem(activeDraftTaskStorageKey) || '' : '');
  if (isGeneratedDraftTaskId(restoredDraftTaskId)) {
    const findDraftRestoreButton = () => {
      const draftRow = Array.from(document.querySelectorAll('[data-task-table-row][data-task-delete-kind="draft"]'))
        .find((row) => row instanceof HTMLElement && row.dataset.taskDeleteId === restoredDraftTaskId);
      return draftRow instanceof HTMLElement ? draftRow.querySelector('button') : null;
    };
    const restoreButton = findDraftRestoreButton();
    if (restoreButton) {
      editTaskTableRowConfig(restoreButton, { markUnsaved: false });
    } else {
      // 刷新时草稿是在离开页面那一刻发出去的，可能比新页面的请求晚到：先别丢编号，重新读几次任务表再恢复
      (async () => {
        for (let attempt = 0; attempt < 4; attempt += 1) {
          await new Promise((resolve) => window.setTimeout(resolve, 600 + attempt * 600));
          try {
            const response = await fetch(window.location.href, { cache: 'no-store', headers: { 'Accept': 'text/html' } });
            if (!response.ok) continue;
            const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
            const nextDashboard = doc.querySelector('#user-home-section .task-dashboard');
            const currentDashboard = document.querySelector('#user-home-section .task-dashboard');
            if (!(nextDashboard instanceof HTMLElement) || !(currentDashboard instanceof HTMLElement)) continue;
            if (!nextDashboard.querySelector(`[data-task-delete-kind="draft"][data-task-delete-id="${CSS.escape(restoredDraftTaskId)}"]`)) continue;
            currentDashboard.replaceWith(nextDashboard);
            renderDefaultBrandLogos();
            applyTranslations(document.getElementById('user-home-section') || document);
            if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView();
            const lateButton = findDraftRestoreButton();
            const activeModule = document.querySelector('[data-user-module].is-active');
            if (lateButton && activeModule && isCreateConfigModuleId(activeModule.id)) {
              editTaskTableRowConfig(lateButton, { markUnsaved: false });
            }
            return;
          } catch (error) {}
        }
        try { window.sessionStorage.removeItem(activeDraftTaskStorageKey); } catch (error) {}
      })();
    }
  } else if (isCreateConfigModuleId(initialUserModuleId) && !selectedCreateCountryCode()) {
    resetCreateTaskForNewEntry();
  }
} catch (error) {}
try {
  const deniedByUrl = new URLSearchParams(window.location.search || '').get('permission_denied') === '1';
  const deniedByStorage = window.localStorage.getItem('marketNewsPermissionDenied') === '1';
  if (deniedByUrl || deniedByStorage) showPermissionDeniedMessage();
} catch (error) {}

getArticleSelectionCheckboxes().forEach((checkbox) => {
  checkbox.addEventListener('change', updateSelectedArticleState);
});
if (selectAllArticlesButton) {
  selectAllArticlesButton.addEventListener('click', () => {
    getArticleSelectionCheckboxes().forEach((checkbox) => {
      if (checkbox instanceof HTMLInputElement) checkbox.checked = true;
    });
    updateSelectedArticleState();
  });
}
if (clearAllArticlesButton) {
  clearAllArticlesButton.addEventListener('click', () => {
    getArticleSelectionCheckboxes().forEach((checkbox) => {
      if (checkbox instanceof HTMLInputElement) checkbox.checked = false;
    });
    updateSelectedArticleState();
  });
}

const userPaywallSelect = document.getElementById('user-paywall-mode');
  if (userPaywallSelect) {
userPaywallSelect.addEventListener('change', () => {
  setPaywallMode(userPaywallSelect.value);
});
  }
  if (crawlForm) {
  let startingCrawl = false;
  crawlForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (startingCrawl) return;
    startingCrawl = true;
    try {
      await startCrawlOnce();
    } finally {
      startingCrawl = false;
    }
  });
  async function startCrawlOnce() {
    userCreateTaskReadyToRun = false;
    ensureCurrentApiSettingsForSubmit();
    if (!validateCreateTaskConfiguration()) return;
    ensureCurrentApiSettingsForSubmit();
    const { apiUrl, apiKey, apiModel } = getCurrentApiInputs();
    const shouldRequirePreflight = Boolean(apiUrl && apiKey && apiModel);
    const cachedPreflight = shouldRequirePreflight
      ? await getApiTestSuccessCacheForInputs({ apiUrl, apiKey, apiModel })
      : null;
    if (cachedPreflight) {
      applyApiTestSuccessCache(cachedPreflight);
    }
    if (shouldRequirePreflight && !pendingRunAfterIntercept && !cachedPreflight) {
      const preflight = await testCurrentApiConfig({ showModal: false, source: 'run' });
      if (!preflight.ok) {
        if (runInterceptMessage) {
          runInterceptMessage.textContent = t('aiPreflightRetryAdvice', { message: preflight.message || t('aiConfigNotPassed') });
        }
        if (runInterceptModal) {
          runInterceptModal.classList.remove('hidden');
          document.body.style.overflow = 'hidden';
        }
        return;
      }
    } else if (!shouldRequirePreflight && !pendingRunAfterIntercept) {
      lastApiTestResult = { ok: false, message: t('aiApiNotConfigured') };
      if (runInterceptMessage) {
        runInterceptMessage.textContent = t('aiApiNotConfiguredContinueBasic');
      }
      if (runInterceptModal) {
        runInterceptModal.classList.remove('hidden');
        document.body.style.overflow = 'hidden';
      }
      return;
    }
    pendingRunAfterIntercept = false;
    isSubmittingCreateTask = true;
    const submittedSnapshot = createActiveTaskSnapshot();
    const submittedDraftTaskId = draftTaskIdForSnapshot(submittedSnapshot);
    userCreateTaskReadyToRun = true;
    showUserModule('user-create-running-section', { allowRunning: true });
    if (runButton) runButton.disabled = true;
    if (jobPanel) jobPanel.classList.remove('hidden');
    if (window.sessionStorage) {
      window.sessionStorage.removeItem(lastRunSuccessTimeKey);
    }
    initializeRunningStatus();
    currentRunningArticleSource = '';
    currentRunningArticleCount = 0;
    currentRunningBriefingDownloadUrl = '';
    currentRunningSummaryExcelDownloadUrl = '';
    syncRunningDownloadButtons();
    setText(jobTime, t('jobStartingStatus'));
    setText(runFeedback, t('submittingCrawlTask'));
    const pendingTaskRow = createPendingCrawlerTaskRow(submittedSnapshot);
    if (draftAutosaveTimer) {
      window.clearTimeout(draftAutosaveTimer);
      draftAutosaveTimer = null;
    }
    try {
      if (draftAutosaveInFlight) {
        await draftAutosaveInFlight.catch(() => {});
      }
      if (createDraftHasUnsavedChanges || taskMappingConfigForCurrentContext()) {
        await saveCreateDraftNow({ allowCreate: true });
      }
      activeDraftTaskId = '';
      rememberActiveDraftTaskId();
      createDraftHasUnsavedChanges = false;
      removeMatchingDraftRowsForSnapshot(submittedSnapshot, submittedDraftTaskId);
      if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView();
      refreshHomeTaskCounters();
      const formData = new FormData(crawlForm);
      appendCreateTaskNameToFormData(formData);
      formData.set('draft_task_id', submittedDraftTaskId);
      const selectedCountryCode = selectedCreateCountryCode();
      if (selectedCountryCode) formData.set('country_code', selectedCountryCode);
      const submittedTaskName = String(formData.get('task_name') || '').trim();
      const snapshotTaskName = String(pendingTaskRow?.snapshot?.title || '').trim();
      if (!submittedTaskName && snapshotTaskName) formData.set('task_name', snapshotTaskName);
      appendCurrentApiSettings(formData);
      appendTaskMappingConfig(formData);
      const response = await fetch('/api/run/news-crawler', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || payload.ok === false) throw new Error(payload.error || t('startTaskFailed'));
      syncCurrentUserConfigVersion(payload);
      setText(runFeedback, t('crawlTaskStarted'));
      rememberCrawlStart(payload.job_id);
      const boundJob = bindPendingCrawlerTaskRow(pendingTaskRow, payload.job_id);
      if (!boundJob) return;
      pollJob(payload.job_id).catch((error) => {
        if (deletedCrawlerJobIds.has(String(payload.job_id || ''))) return;
        if (currentRunningJobId === String(payload.job_id || '')) setText(runFeedback, error.message);
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : t('startTaskFailed');
      setText(runFeedback, message);
      showCreateConfigAlertText(message, t('startTaskFailed'));
      const failedPendingJob = activeCrawlerJobs.get(pendingTaskRow.tempJobId);
      if (failedPendingJob?.row instanceof HTMLElement) failedPendingJob.row.remove();
      activeCrawlerJobs.delete(pendingTaskRow.tempJobId);
      if (currentRunningJobId === String(pendingTaskRow.tempJobId || '')) currentRunningJobId = '';
      refreshHomeTaskCounters();
      if (typeof window.refreshTaskTableView === 'function') window.refreshTaskTableView();
      const currentModel = currentApiSummaryModelLabel();
      updateRunningAiSummary({
        elapsed_seconds: 0,
        token_usage: {},
        ai_model: apiModelInput instanceof HTMLInputElement ? apiModelInput.value : '',
        ai_model_label: currentModel && currentModel !== t('pleaseConfigureModel') ? currentModel : '',
      });
      updateRunningEstimatedTime(0, 'running');
      if (runButton) runButton.disabled = false;
      isSubmittingCreateTask = false;
    }
  }
}

initializeRunModeBanner();
restoreApiTestSuccessCache()
  .catch(() => {})
  .finally(() => enforceTokenLimitModelTestStates());
restoreLastRunSuccessTime();

if (userManualReset) {
  userManualReset.addEventListener('click', () => {
    resetUserManualArticleForm();
    setText(userManualFeedback, '已重置');
  });
}

if (userManualAiFill && userManualForm instanceof HTMLFormElement) {
  userManualAiFill.addEventListener('click', async () => {
    const selectedSource = ensureDbAfterSourceForManual();
    if (!selectedSource) return;
    const formData = new FormData(userManualForm);
    appendCurrentApiSettings(formData);
    const articleUrl = String(formData.get('article_url') || '').trim();
    if (!articleUrl) {
      setText(userManualFeedback, '请先填写新闻 URL');
      return;
    }
    formData.append('country_code', currentCountryCode);
    formData.append('article_source', selectedSource);
    formData.append('platform_hint', String(formData.get('platform_label') || ''));
    userManualAiFill.disabled = true;
    setText(userManualFeedback, 'AI 正在读取 URL 并补全信息...');
    try {
      const response = await fetch('/api/articles/manual/suggest', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'AI 补全失败');
      fillUserManualArticleForm(payload.dataset || {});
      setText(userManualFeedback, 'AI 已补全新闻信息');
    } catch (error) {
      setText(userManualFeedback, error instanceof Error ? error.message : 'AI 补全失败');
    } finally {
      userManualAiFill.disabled = false;
    }
  });
}

if (userManualForm instanceof HTMLFormElement && articleForm instanceof HTMLFormElement) {
  userManualForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const selectedSource = ensureDbAfterSourceForManual();
    if (!selectedSource) return;
    const saveButton = document.getElementById('user-manual-article-save');
    if (saveButton?.disabled) return;
    if (saveButton instanceof HTMLButtonElement) saveButton.disabled = true;
    try {
      const formData = new FormData(userManualForm);
      formData.append('country_code', currentCountryCode);
      formData.append('article_source', selectedSource);
      const response = await fetch('/api/articles/manual', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || '保存失败');
      setText(userManualFeedback, payload.updated_existing ? '已更新新闻，正在刷新列表...' : '已保存新闻，正在刷新列表...');
      resetUserManualArticleForm();
      window.setTimeout(() => articleForm.requestSubmit(), 150);
    } catch (error) {
      setText(userManualFeedback, error instanceof Error ? error.message : '保存失败');
    } finally {
      if (saveButton instanceof HTMLButtonElement) saveButton.disabled = false;
    }
  });
}

async function generateUserBriefingTable(selection, button, options = {}) {
  if (!selection) return false;
  const feedbackNode = options.feedbackNode || exportFeedback;
  if (button instanceof HTMLButtonElement) button.disabled = true;
  setText(feedbackNode, `正在为 ${selection.selectedCount} 条新闻生成简报表...`);
  startUserExportProgress('briefing', selection.selectedCount);
  let succeeded = false;
  try {
    const response = await fetch('/api/articles/briefing-table', { method: 'POST', body: selection.formData });
    if (!response.ok) throw new Error(await readDownloadError(response));
    const blob = await response.blob();
    if (!blob || blob.size <= 0) throw new Error('导出文件为空，请重试');
    succeeded = true;
    stopUserExportProgress('briefing', true, '简报表生成完成');
    await waitForUserDownloadReady();
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = filenameFromDisposition(response.headers.get('Content-Disposition'), 'briefing_table.xlsx');
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 500);
    const failedRows = Number.parseInt(response.headers.get('X-Briefing-AI-Failed-Row-Count') || '0', 10);
    setText(feedbackNode, failedRows > 0 ? `简报表已下载，${failedRows} 条新闻需要人工复核` : '简报表已下载');
    return true;
  } catch (error) {
    setText(feedbackNode, error instanceof Error ? error.message : '生成简报表失败');
    return false;
  } finally {
    if (!succeeded) stopUserExportProgress('briefing', false, '生成失败');
    if (button instanceof HTMLButtonElement) button.disabled = false;
  }
}

async function generateUserNewsSummary(selection, button, options = {}) {
  if (!selection) return false;
  const autoDownloadExcel = Boolean(options.autoDownloadExcel);
  const feedbackNode = options.feedbackNode || exportFeedback;
  setText(feedbackNode, `正在为 ${selection.selectedCount} 条新闻生成摘要...`);
  if (button instanceof HTMLButtonElement) button.disabled = true;
  latestSummaryExcelUrl = '';
  latestSummaryHtml = '';
  latestSummaryText = '';
  latestSummaryHtmlUrl = '';
  startUserExportProgress('summary', selection.selectedCount);
  let succeeded = false;
  try {
    const response = await fetch('/api/articles/news-summary', { method: 'POST', body: selection.formData });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || '生成新闻摘要失败');
    latestSummaryFilename = payload.filename || 'news_summary.txt';
    latestSummaryExcelUrl = payload.word_download_url || payload.excel_download_url || '';
    latestSummaryHtml = payload.html || '';
    latestSummaryText = payload.text || '';
    latestSummaryHtmlUrl = payload.html_download_url || '';
    if (!autoDownloadExcel) {
      if (summaryHtmlPreview) summaryHtmlPreview.innerHTML = window.GXUI?.sanitizeHtml ? window.GXUI.sanitizeHtml(latestSummaryHtml || '') : (latestSummaryHtml || '');
      if (summaryPanel) summaryPanel.classList.remove('hidden');
    }
    const failedRows = Number.parseInt((payload.stats || {}).failed_row_count || '0', 10);
    const bodyFailed = Number.parseInt((payload.stats || {}).article_fetch_failed_count || '0', 10);
    const needsReview = Number.parseInt((payload.stats || {}).summary_needs_review_count || '0', 10);
    const unresolved = Number.parseInt((payload.stats || {}).unresolved_source_url_count || '0', 10);
    const warnings = [];
    if (failedRows > 0) warnings.push(`${failedRows} 条 AI 处理失败`);
    if (unresolved > 0) warnings.push(`${unresolved} 条来源 URL 未解析`);
    if (bodyFailed > 0) warnings.push(`${bodyFailed} 条正文抓取失败`);
    if (needsReview > 0) warnings.push(`${needsReview} 条需复核`);
    setText(summaryMeta, warnings.length ? `注意：${warnings.join('、')}` : `已生成 ${payload.matching_rows || selection.selectedCount} 条新闻摘要`);
    succeeded = true;
    if (autoDownloadExcel) {
      if (!latestSummaryExcelUrl) throw new Error('新闻总结 Excel 未生成，请重试');
      await waitForUserDownloadReady();
      const link = document.createElement('a');
      link.href = urlWithAuthSession(latestSummaryExcelUrl);
      document.body.appendChild(link);
      link.click();
      link.remove();
      setText(feedbackNode, '新闻总结 Excel 已开始下载');
    } else {
      setText(feedbackNode, '新闻摘要已生成');
    }
    return true;
  } catch (error) {
    setText(feedbackNode, error instanceof Error ? error.message : '生成新闻摘要失败');
    return false;
  } finally {
    stopUserExportProgress('summary', succeeded, succeeded ? '新闻摘要生成完成' : '生成失败');
    if (button instanceof HTMLButtonElement) button.disabled = false;
  }
}

if (document.getElementById('user-briefing-table')) {
  document.getElementById('user-briefing-table').addEventListener('click', async () => {
    const selection = buildSelectedArticleFormData();
    if (!selection) return;
    await generateUserBriefingTable(selection, document.getElementById('user-briefing-table'));
    return;
    const button = document.getElementById('user-briefing-table');
    if (button instanceof HTMLButtonElement) button.disabled = true;
    setText(exportFeedback, `正在为 ${selection.selectedCount} 条新闻生成简报表...`);
    startUserExportProgress('briefing', selection.selectedCount);
    let succeeded = false;
    try {
      const response = await fetch('/api/articles/briefing-table', { method: 'POST', body: selection.formData });
      if (!response.ok) throw new Error(await readDownloadError(response));
      const blob = await response.blob();
      if (!blob || blob.size <= 0) throw new Error('导出文件为空，请重试');
      succeeded = true;
      stopUserExportProgress('briefing', true, '简报表生成完成');
      await waitForUserDownloadReady();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = filenameFromDisposition(response.headers.get('Content-Disposition'), 'briefing_table.xlsx');
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 500);
      const failedRows = Number.parseInt(response.headers.get('X-Briefing-AI-Failed-Row-Count') || '0', 10);
      setText(exportFeedback, failedRows > 0 ? `简报表已下载，${failedRows} 条新闻需要人工复核` : '简报表已下载');
    } catch (error) {
      setText(exportFeedback, error instanceof Error ? error.message : '生成简报表失败');
    } finally {
      if (!succeeded) stopUserExportProgress('briefing', false, '生成失败');
      if (button instanceof HTMLButtonElement) button.disabled = false;
    }
  });
}

if (document.getElementById('user-news-summary')) {
  document.getElementById('user-news-summary').addEventListener('click', async () => {
    const selection = buildSelectedArticleFormData();
    if (!selection) return;
    setText(exportFeedback, `正在为 ${selection.selectedCount} 条新闻生成摘要...`);
    await generateUserNewsSummary(selection, document.getElementById('user-news-summary'));
    return;
    const button = document.getElementById('user-news-summary');
    if (button instanceof HTMLButtonElement) button.disabled = true;
    latestSummaryExcelUrl = '';
    latestSummaryHtml = '';
    latestSummaryText = '';
    latestSummaryHtmlUrl = '';
    startUserExportProgress('summary', selection.selectedCount);
    let succeeded = false;
    try {
      const response = await fetch('/api/articles/news-summary', { method: 'POST', body: selection.formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || '生成新闻摘要失败');
      latestSummaryFilename = payload.filename || 'news_summary.txt';
      latestSummaryExcelUrl = payload.word_download_url || payload.excel_download_url || '';
      latestSummaryHtml = payload.html || '';
      latestSummaryText = payload.text || '';
      latestSummaryHtmlUrl = payload.html_download_url || '';
      if (summaryHtmlPreview) summaryHtmlPreview.innerHTML = window.GXUI?.sanitizeHtml ? window.GXUI.sanitizeHtml(latestSummaryHtml || '') : (latestSummaryHtml || '');
      if (summaryPanel) summaryPanel.classList.remove('hidden');
      const failedRows = Number.parseInt((payload.stats || {}).failed_row_count || '0', 10);
      const bodyFailed = Number.parseInt((payload.stats || {}).article_fetch_failed_count || '0', 10);
      const needsReview = Number.parseInt((payload.stats || {}).summary_needs_review_count || '0', 10);
      const unresolved = Number.parseInt((payload.stats || {}).unresolved_source_url_count || '0', 10);
      const warnings = [];
      if (failedRows > 0) warnings.push(`${failedRows} 条 AI 处理失败`);
      if (unresolved > 0) warnings.push(`${unresolved} 条来源 URL 未解析`);
      if (bodyFailed > 0) warnings.push(`${bodyFailed} 条正文抓取失败`);
      if (needsReview > 0) warnings.push(`${needsReview} 条需复核`);
      setText(summaryMeta, warnings.length ? `注意：${warnings.join('、')}` : `已生成 ${payload.matching_rows || selection.selectedCount} 条新闻摘要`);
      setText(exportFeedback, '新闻摘要已生成');
      succeeded = true;
    } catch (error) {
      setText(exportFeedback, error instanceof Error ? error.message : '生成新闻摘要失败');
    } finally {
      stopUserExportProgress('summary', succeeded, succeeded ? '新闻摘要生成完成' : '生成失败');
      if (button instanceof HTMLButtonElement) button.disabled = false;
    }
  });
}

if (document.getElementById('user-summary-copy-rich')) {
  document.getElementById('user-summary-copy-rich').addEventListener('click', async () => {
    if (!latestSummaryHtml && !latestSummaryText.trim()) {
      setText(exportFeedback, '请先生成摘要');
      return;
    }
    try {
      if (latestSummaryHtml && window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
        await navigator.clipboard.write([
          new ClipboardItem({
            'text/html': new Blob([latestSummaryHtml], { type: 'text/html' }),
            'text/plain': new Blob([latestSummaryText], { type: 'text/plain' }),
          }),
        ]);
        setText(exportFeedback, '摘要已复制到剪贴板');
        return;
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(latestSummaryText);
      }
      setText(exportFeedback, '摘要文本已复制到剪贴板');
    } catch (error) {
      setText(exportFeedback, '复制失败，请手动选择内容复制');
    }
  });
}

if (document.getElementById('user-summary-download-excel')) {
  document.getElementById('user-summary-download-excel').addEventListener('click', () => {
    if (!latestSummaryExcelUrl) {
      setText(exportFeedback, '请先生成摘要后再下载 Excel');
      return;
    }
    const link = document.createElement('a');
    link.href = urlWithAuthSession(latestSummaryExcelUrl);
    document.body.appendChild(link);
    link.click();
    link.remove();
    setText(exportFeedback, '已开始下载 Excel 文件');
  });
}

if (document.getElementById('user-summary-download-html')) {
  document.getElementById('user-summary-download-html').addEventListener('click', () => {
    if (!latestSummaryHtmlUrl) {
      setText(exportFeedback, '请先生成摘要后再下载 HTML');
      return;
    }
    const link = document.createElement('a');
    link.href = urlWithAuthSession(latestSummaryHtmlUrl);
    document.body.appendChild(link);
    link.click();
    link.remove();
    setText(exportFeedback, '已开始下载 HTML 文件');
  });
}

if (devModeLink instanceof HTMLElement) {
  devModeLink.addEventListener('click', () => {
    clearApiTestSuccessCache();
    showDevModeModal();
  });
}
if (devModeSubmit instanceof HTMLButtonElement) {
  devModeSubmit.addEventListener('click', validateDevModePassword);
}
if (devModeCancel instanceof HTMLButtonElement) {
  devModeCancel.addEventListener('click', () => {
    hideDevModeModal();
  });
}
if (devModePasswordInput instanceof HTMLInputElement) {
  devModePasswordInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      validateDevModePassword();
    }
  });
}

const emailSettingsInputs = {
  provider: document.getElementById('email-provider'),
  smtpHost: document.getElementById('email-smtp-host'),
  smtpPort: document.getElementById('email-smtp-port'),
  security: document.getElementById('email-smtp-security'),
  fromAddress: document.getElementById('email-from-address'),
  password: document.getElementById('email-password')
};
const emailSaveButton = document.getElementById('email-save-button');
const emailTestButton = document.getElementById('email-test-button');
const emailPasswordToggle = document.getElementById('email-password-toggle');
const emailSettingsFeedback = document.getElementById('email-settings-feedback');
const emailProviderDetectStatus = document.getElementById('email-provider-detect-status');
const emailLogTableBody = document.getElementById('email-log-table-body');
const emailLogCount = document.getElementById('email-log-count');
const emailLogPrevPage = document.getElementById('email-log-prev-page');
const emailLogCurrentPage = document.getElementById('email-log-current-page');
const emailLogNextPage = document.getElementById('email-log-next-page');
const emailDetailBackdrop = document.getElementById('email-detail-backdrop');
const emailDetailDrawer = document.getElementById('email-detail-drawer');
const emailDetailBody = document.getElementById('email-detail-body');
const emailDetailClose = document.getElementById('email-detail-close');
const emailDetailCloseFooter = document.getElementById('email-detail-close-footer');
const emailDetailResendButton = document.getElementById('email-detail-resend-button');
const emailAutoFields = Array.from(document.querySelectorAll('[data-email-auto-field]'));
const emailProviderCombobox = document.getElementById('email-provider-combobox');
const emailProviderTrigger = document.getElementById('email-provider-trigger');
const emailProviderTriggerLabel = document.getElementById('email-provider-trigger-label');
const emailProviderDropdown = document.getElementById('email-provider-dropdown');
const emailProviderOptions = Array.from(document.querySelectorAll('[data-email-provider-option]'));
const emailSecurityCombobox = document.getElementById('email-security-combobox');
const emailSecurityTrigger = document.getElementById('email-security-trigger');
const emailSecurityTriggerLabel = document.getElementById('email-security-trigger-label');
const emailSecurityDropdown = document.getElementById('email-security-dropdown');
const emailSecurityOptions = Array.from(document.querySelectorAll('[data-email-security-option]'));
const emailLogPageSize = 10;
let latestEmailLogs = null;
let emailLogCurrentPageNumber = 1;
let currentEmailFeedback = null;
let currentEmailDetectStatus = null;
const emailProviderPresets = {
  office365: { host: 'smtp.office365.com', port: '587', security: 'starttls' },
  gmail: { host: 'smtp.gmail.com', port: '587', security: 'starttls' },
  qq: { host: 'smtp.qq.com', port: '465', security: 'ssl' },
  netease163: { host: 'smtp.163.com', port: '465', security: 'ssl' },
  aliyun: { host: 'smtp.qiye.aliyun.com', port: '465', security: 'ssl' }
};
const emailProviderLabels = {
  'zh-CN': {
    office365: 'Microsoft 365 / Outlook',
    gmail: 'Gmail',
    qq: 'QQ邮箱',
    netease163: '网易163邮箱',
    aliyun: '阿里企业邮箱'
  },
  'en-US': {
    office365: 'Microsoft 365 / Outlook',
    gmail: 'Gmail',
    qq: 'QQ Mail',
    netease163: 'NetEase 163 Mail',
    aliyun: 'Aliyun Enterprise Mail'
  }
};
function emailProviderLabel(provider) {
  const key = String(provider || '').trim();
  return emailProviderLabels[i18nState.language]?.[key] || emailProviderLabels['zh-CN'][key] || key;
}
let emailTestSuccessSignature = '';
let emailDetectedProvider = emailSettingsInputs.provider instanceof HTMLSelectElement ? emailSettingsInputs.provider.value : '';
let emailDetectRequestId = 0;

function translatedEmailFeedbackPart(part) {
  if (!part) return '';
  if (typeof part === 'string') {
    const normalized = normalizeEmailRuntimeMessageKey(part);
    if (normalized && typeof normalized === 'object') return t(normalized.key, normalized.vars || {});
    return t(normalized);
  }
  const vars = { ...(part.vars || {}) };
  if (vars.providerCode) vars.provider = emailProviderLabel(vars.providerCode);
  return t(part.key, vars);
}

function normalizeEmailRuntimeMessageKey(value) {
  const text = String(value || '').trim();
  const runtimeMessageKeys = {
    '暂不支持该邮箱服务，请使用 Microsoft 365、Gmail、QQ邮箱、网易163邮箱或阿里企业邮箱。': 'unsupportedEmailProvider',
    'This email service is not supported yet. Please use Microsoft 365, Gmail, QQ Mail, NetEase 163 Mail, or Aliyun Enterprise Mail.': 'unsupportedEmailProvider',
    '授权码错误，请重新填写。': 'emailAuthCodeInvalid',
    'Invalid authorization code. Please enter it again.': 'emailAuthCodeInvalid',
    '邮箱连接失败，请检查邮箱密码/授权码是否正确。': 'emailConnectionFailedCheckPassword',
    'Email connection failed. Please check whether the email password / authorization code is correct.': 'emailConnectionFailedCheckPassword',
    '邮件服务未配置密码/授权码。': 'emailPasswordMissing',
    'Email service password / authorization code is not configured.': 'emailPasswordMissing',
    '邮件服务未配置 SMTP 服务器。': 'emailSmtpHostMissing',
    'SMTP server is not configured for the email service.': 'emailSmtpHostMissing',
    'SMTP 端口必须是数字。': 'emailSmtpPortInvalid',
    'SMTP port must be a number.': 'emailSmtpPortInvalid',
    '测试邮件已发送': 'testEmailSent',
    'Test email sent': 'testEmailSent',
  };
  const winError10054 = text.match(/^\[?WinError\s+10054\]?\s*(.*)$/i);
  if (winError10054) {
    return { key: 'remoteHostClosedConnectionError', vars: { code: 'WinError 10054' } };
  }
  if (/远程主机.*关闭.*现有.*连接/.test(text) || /remote host.*closed.*connection/i.test(text)) {
    return { key: 'remoteHostClosedConnectionError', vars: { code: '' } };
  }
  if (/timed?\s*out|timeout|超时/i.test(text)) return 'emailConnectionTimeoutError';
  if (/ssl|tls|certificate|证书/i.test(text)) return 'emailSslCertificateError';
  if (/name resolution|getaddrinfo|nodename|dns|resolve|解析/i.test(text)) return 'emailDnsLookupError';
  if (/connection refused|actively refused|拒绝连接/i.test(text)) return 'emailConnectionRefusedError';
  return runtimeMessageKeys[text] || text;
}

function renderEmailSettingsFeedback() {
  if (!(emailSettingsFeedback instanceof HTMLElement)) return;
  if (!currentEmailFeedback) {
    emailSettingsFeedback.hidden = true;
    return;
  }
  const titleNode = emailSettingsFeedback.querySelector('strong');
  const messageNode = emailSettingsFeedback.querySelector('span');
  if (titleNode) titleNode.textContent = translatedEmailFeedbackPart(currentEmailFeedback.title);
  if (messageNode) messageNode.textContent = translatedEmailFeedbackPart(currentEmailFeedback.message);
  emailSettingsFeedback.hidden = false;
  emailSettingsFeedback.classList.toggle('is-error', Boolean(currentEmailFeedback.isError));
  emailSettingsFeedback.classList.toggle('is-pending', Boolean(currentEmailFeedback.isPending));
}

function setEmailSettingsFeedback(title, message, isError, isPending) {
  currentEmailFeedback = { title, message, isError: Boolean(isError), isPending: Boolean(isPending) };
  renderEmailSettingsFeedback();
}

function translateEmailStatus(log) {
  const status = String(log?.status || '').toLowerCase();
  const label = String(log?.status_label || '').trim();
  if (status === 'failed' || label === '发送失败' || label.toLowerCase() === 'failed') return t('sendFailed');
  if (status === 'sending' || label === '发送中' || label.toLowerCase() === 'sending') return t('sending');
  if (status === 'sent' || status === 'success' || label === '发送成功' || label.toLowerCase() === 'sent') return t('sendSuccess');
  return label;
}
function translateEmailScene(value, templateType = '') {
  const type = String(templateType || '').trim();
  if (type === 'task_completed' || type === 'task_complete') return t('taskCompletedEmailScene');
  if (type === 'scheduled_task_completed' || type === 'scheduled_task') return t('scheduledTaskEmailScene');
  if (type === 'task_failed') return t('taskFailedEmailScene');
  const text = String(value || '').trim();
  if (text === '任务完成通知' || text === 'Task completion notification') return t('taskCompletedEmailScene');
  if (text === '定时任务执行通知' || text === 'Scheduled task notification') return t('scheduledTaskEmailScene');
  if (text === '任务失败通知' || text === 'Task failed notification') return t('taskFailedEmailScene');
  if (text === 'smtp_test') return t('smtpTestScene');
  return text;
}

let activeEmailDetailLog = null;

function emailTemplateDisplayName(log) {
  const type = String(log?.template_type || log?.template_id || '').trim();
  if (type === 'task_completed' || type === 'task_complete') return `${t('taskCompletedEmailScene')}模板`;
  if (type === 'scheduled_task_completed' || type === 'scheduled_task') return `${t('scheduledTaskEmailScene')}模板`;
  if (type === 'task_failed') return `${t('taskFailedEmailScene')}模板`;
  return translateEmailScene(log?.scene || '', type);
}

function renderEmailBodySnapshot(log) {
  const htmlBody = String(log?.body_html || '');
  const textBody = String(log?.body_text || '');
  if (htmlBody) return htmlBody;
  if (!textBody) return `<div class="email-detail-empty"><strong>${escapeHtml(t('emailContentPreview'))}</strong><span>${escapeHtml(t('historicalEmailBodyMissing'))}</span></div>`;
  const linked = escapeHtml(textBody)
    .replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>')
    .replace(/\n/g, '<br>');
  return linked;
}

function openEmailDetailDrawer(log) {
  activeEmailDetailLog = log;
  const failed = String(log.status || '').toLowerCase() === 'failed';
  if (emailDetailResendButton instanceof HTMLButtonElement) emailDetailResendButton.hidden = !failed;
  if (emailDetailBody instanceof HTMLElement) {
    emailDetailBody.innerHTML = `
      <section class="email-detail-section">
        <h4>${escapeHtml(t('emailSubjectTitle'))}</h4>
        <div class="email-detail-title">${escapeHtml(log.subject || '-')}</div>
      </section>
      <section class="email-detail-section">
        <h4>${escapeHtml(t('emailContentPreview'))}</h4>
        <div class="email-detail-preview">${renderEmailBodySnapshot(log)}</div>
      </section>
    `;
  }
  [emailDetailBackdrop, emailDetailDrawer].forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    node.hidden = false;
    requestAnimationFrame(() => node.classList.add('is-open'));
  });
}

function closeEmailDetailDrawer() {
  [emailDetailBackdrop, emailDetailDrawer].forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    node.classList.remove('is-open');
    window.setTimeout(() => { node.hidden = true; }, 220);
  });
}

async function loadEmailDetail(logId) {
  if (!logId || !(emailDetailBody instanceof HTMLElement)) return;
  emailDetailBody.innerHTML = `<section class="email-detail-section">${escapeHtml(t('loadingEmailLogs'))}</section>`;
  [emailDetailBackdrop, emailDetailDrawer].forEach((node) => {
    if (!(node instanceof HTMLElement)) return;
    node.hidden = false;
    requestAnimationFrame(() => node.classList.add('is-open'));
  });
  const response = await fetch(`/api/system/email-logs/${encodeURIComponent(logId)}`, { cache: 'no-store' });
  const payload = await parseJsonResponse(response);
  if (!response.ok || !payload.ok) throw new Error(payload.error || t('loadEmailLogsFailed'));
  openEmailDetailDrawer(payload.log || {});
}

function compactEmailSubject(subject) {
  const firstLine = String(subject || '')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find(Boolean) || '';
  return firstLine
    .replace(/^【\s*Kantar Insight Engine\s*】\s*/i, '')
    .replace(/^\[\s*Kantar Insight Engine\s*\]\s*/i, '')
    .trim() || '-';
}

function syncEmailLogPagination(totalRows) {
  const totalPages = Math.max(1, Math.ceil((Number(totalRows) || 0) / emailLogPageSize));
  emailLogCurrentPageNumber = Math.min(Math.max(emailLogCurrentPageNumber, 1), totalPages);
  if (emailLogCurrentPage instanceof HTMLElement) setText(emailLogCurrentPage, String(emailLogCurrentPageNumber));
  if (emailLogPrevPage instanceof HTMLButtonElement) emailLogPrevPage.disabled = emailLogCurrentPageNumber <= 1;
  if (emailLogNextPage instanceof HTMLButtonElement) emailLogNextPage.disabled = emailLogCurrentPageNumber >= totalPages;
}

function renderEmailLogs(logs = latestEmailLogs) {
  if (!(emailLogTableBody instanceof HTMLElement)) return;
  if (logs === null) {
    if (emailLogCount instanceof HTMLElement) {
      const count = emailLogCount.dataset.emailLogCount || '0';
      emailLogCount.textContent = t('emailLogCount', { count });
    }
    return;
  }
  const rows = Array.isArray(logs) ? logs : [];
  latestEmailLogs = rows;
  if (emailLogCount instanceof HTMLElement) {
    emailLogCount.dataset.emailLogCount = String(rows.length);
    emailLogCount.textContent = t('emailLogCount', { count: rows.length });
  }
  if (!rows.length) {
    syncEmailLogPagination(0);
    emailLogTableBody.innerHTML = `<tr><td colspan="5">${escapeHtml(t('noEmailLogs'))}</td></tr>`;
    return;
  }
  syncEmailLogPagination(rows.length);
  const startIndex = (emailLogCurrentPageNumber - 1) * emailLogPageSize;
  const pageRows = rows.slice(startIndex, startIndex + emailLogPageSize);
  emailLogTableBody.innerHTML = pageRows.map((log) => {
    const status = String(log.status || '');
    const statusClass = status === 'failed' ? ' fail' : status === 'sending' ? ' pending' : '';
    return `<tr>
      <td>${escapeHtml(log.created_at || '')}</td>
      <td>${escapeHtml(log.receiver_email || '')}</td>
      <td>${escapeHtml(compactEmailSubject(log.subject || ''))}</td>
      <td><span class="email-status${statusClass}">${escapeHtml(translateEmailStatus(log))}</span></td>
      <td><button class="email-detail-btn" type="button" data-email-log-detail-id="${escapeHtml(log.id || '')}">${escapeHtml(t('viewDetails'))}</button></td>
    </tr>`;
  }).join('');
}
window.renderEmailLogs = renderEmailLogs;

async function refreshEmailLogs() {
  if (!(emailLogTableBody instanceof HTMLElement)) return;
  if (emailLogTableBody.closest('[data-user-module]')?.hidden) return;
  try {
    const response = await fetch('/api/system/email-logs?limit=100', { cache: 'no-store' });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || t('loadEmailLogsFailed'));
    renderEmailLogs(payload.logs || []);
  } catch (error) {
    if (!emailLogTableBody.children.length) {
      emailLogTableBody.innerHTML = `<tr><td colspan="5">${escapeHtml(t('emailLogsUnavailable'))}</td></tr>`;
    }
  }
}

if (emailLogPrevPage instanceof HTMLButtonElement) {
  emailLogPrevPage.addEventListener('click', () => {
    emailLogCurrentPageNumber -= 1;
    renderEmailLogs();
  });
}
if (emailLogNextPage instanceof HTMLButtonElement) {
  emailLogNextPage.addEventListener('click', () => {
    emailLogCurrentPageNumber += 1;
    renderEmailLogs();
  });
}

if (emailLogTableBody instanceof HTMLElement) {
  emailLogTableBody.addEventListener('click', async (event) => {
    const button = event.target instanceof HTMLElement ? event.target.closest('[data-email-log-detail-id]') : null;
    if (!(button instanceof HTMLButtonElement)) return;
    button.disabled = true;
    try {
      await loadEmailDetail(button.dataset.emailLogDetailId || '');
    } catch (error) {
      if (emailDetailBody instanceof HTMLElement) {
        emailDetailBody.innerHTML = `<section class="email-detail-error">${escapeHtml(error instanceof Error ? error.message : t('loadEmailLogsFailed'))}</section>`;
      }
    } finally {
      button.disabled = false;
    }
  });
}
[emailDetailClose, emailDetailCloseFooter, emailDetailBackdrop].forEach((node) => {
  if (!(node instanceof HTMLElement)) return;
  node.addEventListener('click', closeEmailDetailDrawer);
});
if (emailDetailResendButton instanceof HTMLButtonElement) {
  emailDetailResendButton.addEventListener('click', async () => {
    if (!activeEmailDetailLog?.id) return;
    emailDetailResendButton.disabled = true;
    try {
      const response = await fetch(`/api/system/email-logs/${encodeURIComponent(activeEmailDetailLog.id)}/resend`, { method: 'POST' });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('sendTestEmailFailed'));
      await refreshEmailLogs();
      closeEmailDetailDrawer();
    } catch (error) {
      if (emailDetailBody instanceof HTMLElement) {
        emailDetailBody.insertAdjacentHTML('afterbegin', `<div class="email-detail-error">${escapeHtml(error instanceof Error ? error.message : t('sendTestEmailFailed'))}</div>`);
      }
    } finally {
      emailDetailResendButton.disabled = false;
    }
  });
}

function renderEmailProviderDetectStatus() {
  if (!(emailProviderDetectStatus instanceof HTMLElement)) return;
  const message = translatedEmailFeedbackPart(currentEmailDetectStatus?.message);
  emailProviderDetectStatus.textContent = message || '';
  emailProviderDetectStatus.hidden = !message;
  emailProviderDetectStatus.classList.toggle('is-error', Boolean(currentEmailDetectStatus?.isError));
}

function setEmailProviderDetectStatus(message, isError) {
  currentEmailDetectStatus = message ? { message, isError: Boolean(isError) } : null;
  renderEmailProviderDetectStatus();
}

function applyDetectedEmailSettings(settings) {
  const provider = String((settings && settings.provider) || '');
  if (emailSettingsInputs.provider instanceof HTMLSelectElement) emailSettingsInputs.provider.value = provider;
  if (emailSettingsInputs.smtpHost instanceof HTMLInputElement) emailSettingsInputs.smtpHost.value = String((settings && (settings.smtp_host || settings.smtp_server)) || '');
  if (emailSettingsInputs.smtpPort instanceof HTMLInputElement) emailSettingsInputs.smtpPort.value = String((settings && (settings.smtp_port || settings.port)) || '');
  if (emailSettingsInputs.security instanceof HTMLSelectElement) emailSettingsInputs.security.value = String((settings && settings.security) || '').toLowerCase();
  emailDetectedProvider = provider;
}

function detectEmailProviderFromAddress() {
  const fromAddress = emailSettingsInputs.fromAddress instanceof HTMLInputElement ? emailSettingsInputs.fromAddress.value.trim() : '';
  emailDetectedProvider = '';
  applyDetectedEmailSettings({});
  if (!fromAddress) {
    setEmailProviderDetectStatus('', false);
    syncEmailTestButtonState();
    syncEmailSaveButtonState();
    return;
  }
  if (!fromAddress.includes('@')) {
    setEmailProviderDetectStatus('', false);
    syncEmailTestButtonState();
    syncEmailSaveButtonState();
    return;
  }
  const requestId = ++emailDetectRequestId;
  const formData = new FormData();
  formData.append('email', fromAddress);
  fetch('/api/system/email-settings/detect', { method: 'POST', body: formData })
    .then(async (response) => {
      const payload = await parseJsonResponse(response);
      if (requestId !== emailDetectRequestId) return;
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('unsupportedEmailProvider'));
      applyDetectedEmailSettings(payload.settings || {});
      setEmailProviderDetectStatus({ key: 'emailProviderDetected', vars: { providerCode: emailDetectedProvider, provider: payload.provider || emailProviderLabel(emailDetectedProvider) || '' } }, false);
      syncEmailTestButtonState();
      syncEmailSaveButtonState();
    })
    .catch((error) => {
      if (requestId !== emailDetectRequestId) return;
      applyDetectedEmailSettings({});
      setEmailProviderDetectStatus(error instanceof Error ? error.message : 'unsupportedEmailProvider', true);
      syncEmailTestButtonState();
      syncEmailSaveButtonState();
    });
}

function collectEmailSettingsFormData() {
  const formData = new FormData();
  formData.append('provider', emailSettingsInputs.provider instanceof HTMLSelectElement ? emailSettingsInputs.provider.value : '');
  formData.append('smtp_host', emailSettingsInputs.smtpHost instanceof HTMLInputElement ? emailSettingsInputs.smtpHost.value.trim() : '');
  formData.append('smtp_port', emailSettingsInputs.smtpPort instanceof HTMLInputElement ? emailSettingsInputs.smtpPort.value.trim() : '');
  formData.append('security', emailSettingsInputs.security instanceof HTMLSelectElement ? emailSettingsInputs.security.value : '');
  const fromAddress = emailSettingsInputs.fromAddress instanceof HTMLInputElement ? emailSettingsInputs.fromAddress.value.trim() : '';
  formData.append('from_address', fromAddress);
  formData.append('from_name', '');
  formData.append('username', fromAddress);
  formData.append('password', emailSettingsInputs.password instanceof HTMLInputElement ? emailSettingsInputs.password.value : '');
  return formData;
}

function emailSettingsReadyForTest() {
  const provider = emailDetectedProvider || (emailSettingsInputs.provider instanceof HTMLSelectElement ? emailSettingsInputs.provider.value.trim() : '');
  const fromAddress = emailSettingsInputs.fromAddress instanceof HTMLInputElement ? emailSettingsInputs.fromAddress.value.trim() : '';
  const password = emailSettingsInputs.password instanceof HTMLInputElement ? emailSettingsInputs.password.value.trim() : '';
  if (!provider || !fromAddress || !password) return false;
  return true;
}

function currentEmailSettingsSignature() {
  const formData = collectEmailSettingsFormData();
  return JSON.stringify(Array.from(formData.entries()));
}

function syncEmailTestButtonState() {
  if (emailTestButton instanceof HTMLButtonElement) {
    emailTestButton.disabled = !emailSettingsReadyForTest();
  }
}

function syncEmailSaveButtonState() {
  if (emailSaveButton instanceof HTMLButtonElement) {
    emailSaveButton.disabled = !emailTestSuccessSignature || emailTestSuccessSignature !== currentEmailSettingsSignature();
  }
}

function invalidateEmailTestSuccess() {
  emailTestSuccessSignature = '';
  syncEmailSaveButtonState();
}

function syncEmailProviderPreset() {
  const provider = emailSettingsInputs.provider instanceof HTMLSelectElement ? emailSettingsInputs.provider.value : '';
  const preset = emailProviderPresets[provider];
  const savedSettings = emailProviderSettings[provider] || {};
  if (preset) {
    if (emailSettingsInputs.smtpHost instanceof HTMLInputElement) emailSettingsInputs.smtpHost.value = preset.host;
    if (emailSettingsInputs.smtpPort instanceof HTMLInputElement) emailSettingsInputs.smtpPort.value = preset.port;
    if (emailSettingsInputs.security instanceof HTMLSelectElement) emailSettingsInputs.security.value = preset.security;
  } else {
    if (emailSettingsInputs.smtpHost instanceof HTMLInputElement) emailSettingsInputs.smtpHost.value = savedSettings.smtp_host || '';
    if (emailSettingsInputs.smtpPort instanceof HTMLInputElement) emailSettingsInputs.smtpPort.value = savedSettings.smtp_port || '';
    if (emailSettingsInputs.security instanceof HTMLSelectElement) emailSettingsInputs.security.value = savedSettings.security || '';
  }
  if (emailSettingsInputs.fromAddress instanceof HTMLInputElement && !emailSettingsInputs.fromAddress.value) emailSettingsInputs.fromAddress.value = savedSettings.from_address || savedSettings.username || '';
  if (emailSettingsInputs.password instanceof HTMLInputElement && !emailSettingsInputs.password.value) emailSettingsInputs.password.value = savedSettings.password || '';
  emailAutoFields.forEach((field) => {
    if (field instanceof HTMLElement) field.hidden = true;
  });
  emailProviderOptions.forEach((option) => {
    if (!(option instanceof HTMLButtonElement)) return;
    const isSelected = option.value === provider;
    option.classList.toggle('is-selected', isSelected);
    option.setAttribute('aria-selected', String(isSelected));
    if (isSelected && emailProviderTriggerLabel) {
      emailProviderTriggerLabel.textContent = emailProviderLabel(provider);
    }
  });
  syncEmailSecurityDisplay();
  syncEmailTestButtonState();
  syncEmailSaveButtonState();
}

function setEmailProviderDropdownOpen(isOpen) {
  if (isOpen) setEmailSecurityDropdownOpen(false);
  if (emailProviderDropdown instanceof HTMLElement) emailProviderDropdown.hidden = !isOpen;
  if (emailProviderCombobox instanceof HTMLElement) emailProviderCombobox.classList.toggle('is-open', isOpen);
  if (emailProviderTrigger instanceof HTMLButtonElement) emailProviderTrigger.setAttribute('aria-expanded', String(isOpen));
}

function syncEmailSecurityDisplay() {
  const securityValue = emailSettingsInputs.security instanceof HTMLSelectElement ? emailSettingsInputs.security.value : '';
  emailSecurityOptions.forEach((option) => {
    if (!(option instanceof HTMLButtonElement)) return;
    const isSelected = option.value === securityValue;
    option.classList.toggle('is-selected', isSelected);
    option.setAttribute('aria-selected', String(isSelected));
    if (isSelected && emailSecurityTriggerLabel) {
      emailSecurityTriggerLabel.textContent = option.textContent.replace('✓', '').trim();
    }
  });
  syncEmailTestButtonState();
  syncEmailSaveButtonState();
}

function setEmailSecurityDropdownOpen(isOpen) {
  if (isOpen) setEmailProviderDropdownOpen(false);
  if (emailSecurityDropdown instanceof HTMLElement) emailSecurityDropdown.hidden = !isOpen;
  if (emailSecurityCombobox instanceof HTMLElement) emailSecurityCombobox.classList.toggle('is-open', isOpen);
  if (emailSecurityTrigger instanceof HTMLButtonElement) emailSecurityTrigger.setAttribute('aria-expanded', String(isOpen));
}

if (emailSettingsInputs.provider instanceof HTMLSelectElement) {
  emailSettingsInputs.provider.addEventListener('change', syncEmailProviderPreset);
  syncEmailProviderPreset();
}
if (emailSettingsInputs.security instanceof HTMLSelectElement) {
  emailSettingsInputs.security.addEventListener('change', syncEmailSecurityDisplay);
  syncEmailSecurityDisplay();
}
[emailSettingsInputs.smtpHost, emailSettingsInputs.smtpPort, emailSettingsInputs.fromAddress, emailSettingsInputs.password].forEach((input) => {
  if (input instanceof HTMLInputElement) {
    input.addEventListener('input', () => {
      if (input === emailSettingsInputs.fromAddress) detectEmailProviderFromAddress();
      syncEmailTestButtonState();
      invalidateEmailTestSuccess();
    });
    input.addEventListener('change', () => {
      if (input === emailSettingsInputs.fromAddress) detectEmailProviderFromAddress();
      syncEmailTestButtonState();
      invalidateEmailTestSuccess();
    });
  }
});
if (emailProviderTrigger instanceof HTMLButtonElement) {
  emailProviderTrigger.addEventListener('click', () => {
    const isOpen = emailProviderDropdown instanceof HTMLElement && !emailProviderDropdown.hidden;
    setEmailProviderDropdownOpen(!isOpen);
  });
}
emailProviderOptions.forEach((option) => {
  if (!(option instanceof HTMLButtonElement)) return;
  option.addEventListener('click', () => {
    if (emailSettingsInputs.provider instanceof HTMLSelectElement) {
      emailSettingsInputs.provider.value = option.value;
      invalidateEmailTestSuccess();
      emailSettingsInputs.provider.dispatchEvent(new Event('change', { bubbles: true }));
    }
    setEmailProviderDropdownOpen(false);
  });
});
if (emailSecurityTrigger instanceof HTMLButtonElement) {
  emailSecurityTrigger.addEventListener('click', () => {
    const isOpen = emailSecurityDropdown instanceof HTMLElement && !emailSecurityDropdown.hidden;
    setEmailSecurityDropdownOpen(!isOpen);
  });
}
emailSecurityOptions.forEach((option) => {
  if (!(option instanceof HTMLButtonElement)) return;
  option.addEventListener('click', () => {
    if (emailSettingsInputs.security instanceof HTMLSelectElement) {
      emailSettingsInputs.security.value = option.value;
      invalidateEmailTestSuccess();
      emailSettingsInputs.security.dispatchEvent(new Event('change', { bubbles: true }));
    }
    setEmailSecurityDropdownOpen(false);
  });
});
document.addEventListener('click', (event) => {
  if (emailProviderCombobox instanceof HTMLElement && !emailProviderCombobox.contains(event.target)) {
    setEmailProviderDropdownOpen(false);
  }
  if (emailSecurityCombobox instanceof HTMLElement && !emailSecurityCombobox.contains(event.target)) {
    setEmailSecurityDropdownOpen(false);
  }
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    setEmailProviderDropdownOpen(false);
    setEmailSecurityDropdownOpen(false);
  }
});
detectEmailProviderFromAddress();

if (emailPasswordToggle instanceof HTMLButtonElement && emailSettingsInputs.password instanceof HTMLInputElement) {
  emailPasswordToggle.addEventListener('click', () => {
    const isMasked = emailSettingsInputs.password.classList.contains('is-masked');
    emailSettingsInputs.password.classList.toggle('is-masked', !isMasked);
    emailPasswordToggle.setAttribute('aria-label', isMasked ? t('hidePassword') : t('showPassword'));
  });
}

if (emailSaveButton instanceof HTMLButtonElement) {
  syncEmailSaveButtonState();
  emailSaveButton.addEventListener('click', async () => {
    if (!emailTestSuccessSignature || emailTestSuccessSignature !== currentEmailSettingsSignature()) {
      syncEmailSaveButtonState();
      return;
    }
    emailSaveButton.disabled = true;
    setEmailSettingsFeedback('saving', 'savingEmailConfig', false, true);
    try {
      const response = await fetch('/api/system/email-settings', { method: 'POST', body: collectEmailSettingsFormData() });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('saveConfigFailed'));
      const provider = emailSettingsInputs.provider instanceof HTMLSelectElement ? emailSettingsInputs.provider.value : '';
      if (provider) {
        const settings = payload.settings && payload.settings.provider_settings && payload.settings.provider_settings[provider]
          ? payload.settings.provider_settings[provider]
          : {};
        emailProviderSettings[provider] = settings;
      }
      setEmailSettingsFeedback('saveSuccess', 'emailServiceConfigUpdated', false);
    } catch (error) {
      setEmailSettingsFeedback('saveFailed', error instanceof Error ? error.message : 'saveConfigFailed', true);
    } finally {
      syncEmailSaveButtonState();
    }
  });
}

if (emailTestButton instanceof HTMLButtonElement) {
  syncEmailTestButtonState();
  emailTestButton.addEventListener('click', async () => {
    if (!emailSettingsReadyForTest()) {
      syncEmailTestButtonState();
      return;
    }
    emailTestButton.disabled = true;
    setEmailSettingsFeedback('testing', 'connectingSmtp', false, true);
    try {
      const formData = collectEmailSettingsFormData();
      formData.append('recipient', currentUserEmailForTest);
      const response = await fetch('/api/system/email-settings/test', { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('sendTestEmailFailed'));
      emailTestSuccessSignature = currentEmailSettingsSignature();
      syncEmailSaveButtonState();
      setEmailSettingsFeedback('connectionSuccess', payload.message || 'testEmailSent', false);
    } catch (error) {
      invalidateEmailTestSuccess();
      setEmailSettingsFeedback('connectionFailed', error instanceof Error ? error.message : 'sendTestEmailFailed', true);
    } finally {
      syncEmailTestButtonState();
      refreshEmailLogs();
    }
  });
}

refreshEmailLogs();
window.setInterval(refreshEmailLogs, 5000);

const emailTemplateSubjectInput = document.getElementById('template-subject');
const emailTemplateBody = document.getElementById('template-body');
const emailTemplateResetButton = document.getElementById('email-template-reset-button');
const emailTemplateSaveButton = document.getElementById('email-template-save-button');
const emailTemplateTestButton = document.getElementById('email-template-test-button');
const emailTemplateTestRecipient = document.getElementById('email-template-test-recipient');
const emailTemplateFeedback = document.getElementById('email-template-feedback');
const emailTemplateToast = document.getElementById('email-template-toast');
const emailTemplatePreviewBox = document.getElementById('email-template-preview-box');
const emailTemplateCards = Array.from(document.querySelectorAll('[data-email-template-key]'));
const emailVariableButtons = Array.from(document.querySelectorAll('[data-email-variable]'));
const emailEditorCommandButtons = Array.from(document.querySelectorAll('[data-email-command]'));
const emailEditorBlockSelect = document.getElementById('email-editor-block');
const emailEditorColorButtons = Array.from(document.querySelectorAll('[data-email-color]'));
const emailTemplateVar = (name) => '{' + '{' + name + '}' + '}';
const emailBrandPlainText = 'KANTAR\nInsight Engine\n\n';
const emailTemplates = {
  task_complete: {
    name: '任务完成通知',
    subject: `【Kantar Insight Engine】任务「${emailTemplateVar('task_name_cn')}」执行完成\n[Kantar Insight Engine] Task "${emailTemplateVar('task_name_en')}" Completed Successfully`,
    body: `KANTAR\nInsight Engine\n\n您好，${emailTemplateVar('username')}：\n\n您的任务「${emailTemplateVar('task_name_cn')}」已于 ${emailTemplateVar('date')} ${emailTemplateVar('time')} 完成。\n\n任务摘要：\n\n监测国家：\n${emailTemplateVar('country_cn')}\n\n抓取时间范围：\n${emailTemplateVar('date_range_cn')}\n\n目标品牌：\n${emailTemplateVar('brands')}\n\n覆盖品牌数量：\n${emailTemplateVar('brand_count')} 个\n\n新闻数量：\n${emailTemplateVar('news_count')} 条\n\n系统已完成新闻抓取、筛选与结果整理。\n\n点击下方链接查看完整结果：\n\n${emailTemplateVar('download_url_cn')}\n\n━━━━━━━━━━━━━━━━━━━━\n\nDear ${emailTemplateVar('username')},\n\nYour task "${emailTemplateVar('task_name_en')}" was completed successfully on ${emailTemplateVar('date')} ${emailTemplateVar('time')}.\n\nTask Summary:\n\nMonitoring Country:\n${emailTemplateVar('country_en')}\n\nData Collection Period:\n${emailTemplateVar('date_range_en')}\n\nTarget Brands:\n${emailTemplateVar('brands')}\n\nNumber of Covered Brands:\n${emailTemplateVar('brand_count')} brands\n\nNumber of News Articles:\n${emailTemplateVar('news_count')} articles\n\nThe system has completed news collection, filtering, and result organization.\n\nClick the link below to view the complete results:\n\n${emailTemplateVar('download_url_en')}\n\nThank you for using Kantar Insight Engine.`
  },
  scheduled_task: {
    name: '定时任务执行通知',
    subject: `【Kantar Insight Engine】定时任务「${emailTemplateVar('task_name_cn')}」执行完成\n[Kantar Insight Engine] Scheduled Task "${emailTemplateVar('task_name_en')}" Completed Successfully`,
    body: `KANTAR\nInsight Engine\n\n您好，${emailTemplateVar('username')}：\n\n您的定时任务「${emailTemplateVar('task_name_cn')}」已于 ${emailTemplateVar('date')} ${emailTemplateVar('time')} 自动执行完成。\n\n任务摘要：\n\n监测国家：\n${emailTemplateVar('country_cn')}\n\n抓取时间范围：\n${emailTemplateVar('date_range_cn')}\n\n目标品牌：\n${emailTemplateVar('brands')}\n\n覆盖品牌数量：\n${emailTemplateVar('brand_count')} 个\n\n新闻数量：\n${emailTemplateVar('news_count')} 条\n\n定时任务设置：\n\n${emailTemplateVar('schedule_info_cn')}\n\n系统已完成新闻抓取、筛选与结果整理。\n\n点击下方链接查看完整结果：\n\n${emailTemplateVar('download_url_cn')}\n\n如需调整任务执行计划，可点击以下链接修改定时任务：\n\n${emailTemplateVar('schedule_manage_url')}\n\n感谢使用 Kantar Insight Engine。\n\n━━━━━━━━━━━━━━━━━━━━\n\nDear ${emailTemplateVar('username')},\n\nYour scheduled task "${emailTemplateVar('task_name_en')}" was automatically completed on ${emailTemplateVar('date')} ${emailTemplateVar('time')}.\n\nTask Summary:\n\nMonitoring Country:\n${emailTemplateVar('country_en')}\n\nData Collection Period:\n${emailTemplateVar('date_range_en')}\n\nTarget Brands:\n${emailTemplateVar('brands')}\n\nNumber of Covered Brands:\n${emailTemplateVar('brand_count')} brands\n\nNumber of News Articles:\n${emailTemplateVar('news_count')} articles\n\nScheduled Task Settings:\n\n${emailTemplateVar('schedule_info_en')}\n\nThe system has completed news collection, filtering, and result organization.\n\nClick the link below to view the complete results:\n\n${emailTemplateVar('download_url_en')}\n\nTo modify the scheduled task settings, please click the link below:\n\n${emailTemplateVar('schedule_manage_url')}\n\nThank you for using Kantar Insight Engine.`
  },
  task_failed: {
    name: '任务失败通知',
    subject: `【Kantar Insight Engine】任务「${emailTemplateVar('task_name_cn')}」执行失败\n[Kantar Insight Engine] Task "${emailTemplateVar('task_name_en')}" Failed`,
    body: `KANTAR\nInsight Engine\n\n您好，${emailTemplateVar('username')}：\n\n您的任务「${emailTemplateVar('task_name_cn')}」于 ${emailTemplateVar('date')} ${emailTemplateVar('time')} 执行失败。\n\n任务信息：\n\n监测国家：\n${emailTemplateVar('country_cn')}\n\n抓取时间范围：\n${emailTemplateVar('date_range_cn')}\n\n目标品牌：\n${emailTemplateVar('brands')}\n\n覆盖品牌数量：\n${emailTemplateVar('brand_count')} 个\n\n系统未能完成本次新闻抓取任务。\n\n请点击下方链接查看失败原因：\n\n${emailTemplateVar('failure_detail_url')}\n\n请检查任务配置或系统状态后重新执行任务。\n\n感谢使用 Kantar Insight Engine。\n\n━━━━━━━━━━━━━━━━━━━━\n\nDear ${emailTemplateVar('username')},\n\nYour task "${emailTemplateVar('task_name_en')}" failed to execute on ${emailTemplateVar('date')} ${emailTemplateVar('time')}.\n\nTask Information:\n\nMonitoring Country:\n${emailTemplateVar('country_en')}\n\nData Collection Period:\n${emailTemplateVar('date_range_en')}\n\nTarget Brands:\n${emailTemplateVar('brands')}\n\nNumber of Covered Brands:\n${emailTemplateVar('brand_count')} brands\n\nThe system was unable to complete this news collection task.\n\nPlease click the link below to view the failure details:\n\n${emailTemplateVar('failure_detail_url')}\n\nPlease review the task configuration or system status and try running the task again.\n\nThank you for using Kantar Insight Engine.`
  }
};
const emailTemplateDefaults = JSON.parse(JSON.stringify(emailTemplates));
function defaultEmailEnglishSubject(templateKey) {
  const subject = emailTemplateDefaults[templateKey]?.subject || '';
  return String(subject).split(/\r?\n/)[1] || '';
}
function ensureBilingualEmailSubject(templateKey, subject) {
  const value = String(subject || '').trim();
  if (!value) return emailTemplateDefaults[templateKey]?.subject || '';
  if (/\r?\n/.test(value)) return value;
  const englishLine = defaultEmailEnglishSubject(templateKey);
  return englishLine ? `${value}\n${englishLine}` : value;
}
function migrateDownloadUrlVariables(content) {
  const value = String(content || '');
  if (!value.includes(emailTemplateVar('download_url'))) return value;
  const englishSectionIndex = value.search(/\n\s*Dear\s+\{\{username\}\}/i);
  if (englishSectionIndex < 0) {
    return value.split(emailTemplateVar('download_url')).join(emailTemplateVar('download_url_cn'));
  }
  const chineseSection = value.slice(0, englishSectionIndex).split(emailTemplateVar('download_url')).join(emailTemplateVar('download_url_cn'));
  const englishSection = value.slice(englishSectionIndex).split(emailTemplateVar('download_url')).join(emailTemplateVar('download_url_en'));
  return `${chineseSection}${englishSection}`;
}
Object.entries(emailTemplates).forEach(([key, template]) => {
  const saved = savedEmailTemplates && typeof savedEmailTemplates === 'object' ? savedEmailTemplates[key] : null;
  template.template_id = key;
  template.status = 'enabled';
  template.variables = [];
  if (saved && typeof saved === 'object') {
    template.name = saved.name || template.name;
    template.subject = ensureBilingualEmailSubject(key, saved.subject || template.subject);
    template.body = migrateDownloadUrlVariables(saved.content || saved.body || template.body);
    if ((key === 'task_complete' || key === 'scheduled_task' || key === 'task_failed') && template.body && !template.body.startsWith(emailBrandPlainText)) {
      template.body = `${emailBrandPlainText}${template.body}`;
    }
    if (key === 'task_complete' || key === 'scheduled_task' || key === 'task_failed') {
      template.body = `${emailBrandPlainText}${stripDuplicateEmailBrandPlainText(template.body)}`;
    }
    template.status = 'enabled';
    template.variables = Array.isArray(saved.variables) ? saved.variables : [];
  }
});
let activeEmailTemplateKey = 'task_complete';
let emailTemplateBodySelection = null;
let activeEmailTemplateField = 'body';
let emailEditorHtmlMode = false;
let emailTemplateSavedSignatures = {};
let emailTemplateToastTimer = null;
let currentEmailTemplateFeedback = null;

function translateEmailTemplateMessage(message) {
  if (!message) return '';
  if (typeof message === 'object' && message.key) return t(message.key, message.vars || {});
  const key = normalizeEmailRuntimeMessageKey(String(message));
  return key ? t(key) : String(message);
}

function setEmailTemplateFeedback(message, isError) {
  currentEmailTemplateFeedback = { message, isError: Boolean(isError) };
  if (emailTemplateFeedback instanceof HTMLElement) {
    emailTemplateFeedback.textContent = translateEmailTemplateMessage(message);
    emailTemplateFeedback.style.color = isError ? '#ef4444' : '#22c55e';
  }
}

function showEmailTemplateToast(message) {
  if (!(emailTemplateToast instanceof HTMLElement)) return;
  emailTemplateToast.textContent = translateEmailTemplateMessage(message || { key: 'templateSaved' });
  emailTemplateToast.hidden = false;
  requestAnimationFrame(() => emailTemplateToast.classList.add('is-visible'));
  window.clearTimeout(emailTemplateToastTimer);
  emailTemplateToastTimer = window.setTimeout(() => {
    emailTemplateToast.classList.remove('is-visible');
    window.setTimeout(() => {
      emailTemplateToast.hidden = true;
    }, 180);
  }, 2200);
}

function extractEmailTemplateVariables(subject, content) {
  const variables = new Set();
  String(`${subject || ''}\n${content || ''}`).replace(/\{\{([a-zA-Z0-9_]+)\}\}/g, (_match, name) => {
    variables.add(name);
    return _match;
  });
  return Array.from(variables);
}

function isEmailSubjectField(node) {
  return node instanceof HTMLInputElement || node instanceof HTMLTextAreaElement;
}

function collectEmailTemplateSnapshot() {
  const subject = isEmailSubjectField(emailTemplateSubjectInput) ? emailTemplateSubjectInput.value.trim() : '';
  const content = getEmailTemplateBodyText().trim();
  const template = emailTemplates[activeEmailTemplateKey] || {};
  return {
    template_id: template.template_id || activeEmailTemplateKey,
    template_name: template.name || '',
    subject,
    content,
    variables: extractEmailTemplateVariables(subject, content),
    status: 'enabled'
  };
}

function getEmailTemplateSignature(templateKey = activeEmailTemplateKey) {
  const template = emailTemplates[templateKey] || {};
  const normalizedContent = activeEmailTemplateUsesFixedBrandKey(templateKey)
    ? `${emailBrandPlainText}${stripDuplicateEmailBrandPlainText(template.body || template.content || '').trim()}`
    : String(template.body || template.content || '').trim();
  return JSON.stringify({
    template_id: template.template_id || templateKey,
    template_name: template.name || '',
    subject: String(template.subject || '').trim(),
    content: normalizedContent,
    variables: Array.isArray(template.variables) ? template.variables : [],
    status: template.status || 'enabled'
  });
}

function updateActiveEmailTemplateFromEditor() {
  const template = emailTemplates[activeEmailTemplateKey];
  if (!template) return null;
  const snapshot = collectEmailTemplateSnapshot();
  template.template_id = snapshot.template_id;
  template.subject = snapshot.subject;
  template.body = snapshot.content;
  template.content = snapshot.content;
  template.variables = snapshot.variables;
  template.status = snapshot.status;
  return snapshot;
}

function activeEmailTemplateHasUnsavedChanges() {
  updateActiveEmailTemplateFromEditor();
  return getEmailTemplateSignature(activeEmailTemplateKey) !== emailTemplateSavedSignatures[activeEmailTemplateKey];
}

function resetEmailTemplateToDefault(templateKey = activeEmailTemplateKey) {
  if (!templateKey || !emailTemplateDefaults[templateKey] || !emailTemplates[templateKey]) return;
  if (templateKey !== activeEmailTemplateKey) {
    storeActiveEmailTemplate();
    applyEmailTemplate(templateKey);
  }
  const defaults = emailTemplateDefaults[templateKey];
  const template = emailTemplates[templateKey];
  if (!defaults || !template) return;
  template.subject = defaults.subject || '';
  template.body = defaults.body || '';
  template.content = defaults.body || '';
  template.variables = extractEmailTemplateVariables(template.subject, template.content);
  template.status = 'enabled';
  applyEmailTemplate(templateKey);
  setEmailTemplateFeedback({ key: 'templateResetToDefault' }, false);
}

function confirmEmailTemplateSwitch() {
  return new Promise((resolve) => {
    const backdrop = document.createElement('div');
    backdrop.className = 'email-template-dialog-backdrop';
    backdrop.innerHTML = `
      <div class="email-template-dialog" role="dialog" aria-modal="true" aria-label="${escapeHtml(t('unsavedTemplateChanges'))}">
        <div class="email-template-dialog-body">${escapeHtml(t('unsavedTemplateChangesCopy'))}</div>
        <div class="email-template-dialog-actions">
          <button type="button" data-email-template-dialog-action="save" class="is-primary">${escapeHtml(t('saveAndSwitch'))}</button>
          <button type="button" data-email-template-dialog-action="discard">${escapeHtml(t('discardChanges'))}</button>
          <button type="button" data-email-template-dialog-action="cancel">${escapeHtml(t('cancel'))}</button>
        </div>
      </div>`;
    const finish = (value) => {
      backdrop.remove();
      resolve(value);
    };
    backdrop.addEventListener('click', (event) => {
      const target = event.target;
      if (target === backdrop) finish('cancel');
      if (target instanceof HTMLButtonElement) finish(target.dataset.emailTemplateDialogAction || 'cancel');
    });
    document.body.appendChild(backdrop);
    const firstButton = backdrop.querySelector('button');
    if (firstButton instanceof HTMLButtonElement) firstButton.focus();
  });
}

function collectEmailTemplateFormData() {
  const snapshot = updateActiveEmailTemplateFromEditor() || collectEmailTemplateSnapshot();
  const formData = new FormData();
  formData.append('template_id', snapshot.template_id);
  formData.append('template_name', snapshot.template_name);
  formData.append('name', snapshot.template_name);
  formData.append('subject', snapshot.subject);
  formData.append('content', snapshot.content);
  formData.append('body', snapshot.content);
  formData.append('variables', JSON.stringify(snapshot.variables));
  formData.append('status', 'enabled');
  formData.append('enabled', '1');
  return formData;
}

function getEmailTemplateBodyText() {
  if (!(emailTemplateBody instanceof HTMLElement)) return '';
  if (emailEditorHtmlMode) return emailTemplateBody.innerText || '';
  const clone = emailTemplateBody.cloneNode(true);
  const brand = clone.querySelector('[data-email-editor-brand]');
  if (brand) brand.remove();
  clone.querySelectorAll('[data-email-editor-token]').forEach((token) => {
    token.replaceWith(document.createTextNode(emailTemplateVar(token.dataset.emailEditorToken || '')));
  });
  if (activeEmailTemplateUsesFixedBrand()) {
    const bodyText = getEmailEditorPlainText(clone);
    return `${emailBrandPlainText}${stripDuplicateEmailBrandPlainText(bodyText)}`;
  }
  const hasRichHtml = clone.querySelector('h1,h2,h3,b,strong,i,em,u,span[style],div[style],p,ul,ol,li,a,img,hr');
  if (hasRichHtml) {
    const htmlBody = stripDuplicateEmailBrandPlainText(clone.innerHTML.replace(/^\s+/, ''));
    return brand ? `${renderEmailBrandHeaderHtml()}${htmlBody}` : htmlBody;
  }
  const bodyText = clone.innerText || '';
  return brand ? `${emailBrandPlainText}${stripDuplicateEmailBrandPlainText(bodyText.replace(/^\n+/, ''))}` : bodyText;
}

function renderEmailBrandHeaderHtml() {
  return `<div class="email-editor-brand" data-email-editor-brand="true"><img src="${emailPreviewBrandLogoUrl}" alt="KANTAR"><div class="email-editor-brand-title">Insight Engine</div></div>`;
}

function stripDuplicateEmailBrandPlainText(content) {
  let normalized = String(content || '');
  while (normalized.startsWith(emailBrandPlainText)) {
    normalized = normalized.slice(emailBrandPlainText.length);
  }
  return normalized
    .replace(/^\s*<div>\s*KANTAR\s*<\/div>\s*<div>\s*Insight Engine\s*<\/div>\s*/i, '')
    .replace(/^\s*<p>\s*KANTAR\s*<\/p>\s*<p>\s*Insight Engine\s*<\/p>\s*/i, '')
    .replace(/^\s*KANTAR\s+Insight Engine\s*/i, '');
}

function getEmailEditorPlainText(container) {
  if (!(container instanceof HTMLElement)) return '';
  const lines = [];
  let current = '';
  const pushLine = () => {
    lines.push(current.replace(/[ \t]+$/g, ''));
    current = '';
  };
  const walk = (node) => {
    if (node.nodeType === Node.TEXT_NODE) {
      current += node.textContent || '';
      return;
    }
    if (!(node instanceof HTMLElement)) return;
    if (node.dataset.emailEditorBrand) return;
    if (node.dataset.emailEditorToken) {
      current += emailTemplateVar(node.dataset.emailEditorToken || '');
      return;
    }
    if (node.tagName === 'BR') {
      pushLine();
      return;
    }
    const isBlock = /^(DIV|P|H1|H2|H3|LI|UL|OL)$/i.test(node.tagName);
    if (isBlock && current.trim()) pushLine();
    Array.from(node.childNodes).forEach(walk);
    if (isBlock && current.trim()) pushLine();
  };
  Array.from(container.childNodes).forEach(walk);
  if (current.trim()) pushLine();
  return lines.join('\n').replace(/\n{4,}/g, '\n\n\n').trim();
}

function createEmailEditorToken(variableName) {
  const token = document.createElement('span');
  token.className = 'email-editor-token';
  token.contentEditable = 'false';
  token.dataset.emailEditorToken = variableName;
  token.textContent = emailTemplateVar(variableName);
  return token;
}

function createEmailEditorBrandHeader() {
  const brand = document.createElement('div');
  brand.className = 'email-editor-brand';
  brand.contentEditable = 'false';
  brand.dataset.emailEditorBrand = 'true';
  brand.innerHTML = `<img src="${emailPreviewBrandLogoUrl}" alt="KANTAR"><div class="email-editor-brand-title">Insight Engine</div>`;
  return brand;
}

function activeEmailTemplateUsesFixedBrand() {
  return activeEmailTemplateUsesFixedBrandKey(activeEmailTemplateKey);
}

function activeEmailTemplateUsesFixedBrandKey(templateKey) {
  return templateKey === 'task_complete' || templateKey === 'scheduled_task' || templateKey === 'task_failed';
}

function removeLeadingEmailBrandText(container) {
  if (!(container instanceof HTMLElement)) return;
  let safety = 0;
  while (container.firstChild && safety < 8) {
    safety += 1;
    const first = container.firstChild;
    if (first.nodeType === Node.TEXT_NODE) {
      const value = first.textContent || '';
      const nextValue = value
        .replace(/^\s*KANTAR\s+Insight Engine\s*/i, '')
        .replace(/^\s*KANTAR\s*/i, '')
        .replace(/^\s*Insight Engine\s*/i, '');
      if (nextValue !== value) {
        first.textContent = nextValue;
        continue;
      }
      if (!value.trim()) {
        first.remove();
        continue;
      }
      break;
    }
    if (first instanceof HTMLElement) {
      const text = (first.innerText || first.textContent || '').trim();
      if (!text || /^KANTAR$/i.test(text) || /^Insight Engine$/i.test(text) || /^KANTAR\s+Insight Engine$/i.test(text)) {
        first.remove();
        continue;
      }
    }
    break;
  }
}

function enforceFixedEmailBrandHeader() {
  if (!(emailTemplateBody instanceof HTMLElement) || !activeEmailTemplateUsesFixedBrand()) return;
  emailTemplateBody.querySelectorAll('[data-email-editor-brand], .email-editor-brand').forEach((brand) => brand.remove());
  removeLeadingEmailBrandText(emailTemplateBody);
  emailTemplateBody.prepend(createEmailEditorBrandHeader());
}

function renderEmailEditorBody(text) {
  if (!(emailTemplateBody instanceof HTMLElement)) return;
  emailTemplateBody.textContent = '';
  let content = String(text || '');
  if (/<[a-z][\s\S]*>/i.test(content)) {
    emailTemplateBody.innerHTML = content;
    enforceFixedEmailBrandHeader();
    return;
  }
  if (content.startsWith(emailBrandPlainText)) {
    content = content.slice(emailBrandPlainText.length);
    content = stripDuplicateEmailBrandPlainText(content);
  }
  const pattern = /\{\{([a-zA-Z0-9_]+)\}\}/g;
  let lastIndex = 0;
  let match;
  const appendTextWithLineBreaks = (value) => {
    const parts = String(value || '').split('\n');
    parts.forEach((part, index) => {
      if (index > 0) emailTemplateBody.appendChild(document.createElement('br'));
      if (part) emailTemplateBody.appendChild(document.createTextNode(part));
    });
  };
  while ((match = pattern.exec(content)) !== null) {
    if (match.index > lastIndex) {
      appendTextWithLineBreaks(content.slice(lastIndex, match.index));
    }
    emailTemplateBody.appendChild(createEmailEditorToken(match[1]));
    lastIndex = pattern.lastIndex;
  }
  if (lastIndex < content.length) {
    appendTextWithLineBreaks(content.slice(lastIndex));
  }
  enforceFixedEmailBrandHeader();
}

function restoreEmailEditorSelection() {
  if (!(emailTemplateBody instanceof HTMLElement)) return false;
  emailTemplateBody.focus();
  const selection = window.getSelection();
  if (!selection) return false;
  selection.removeAllRanges();
  if (emailTemplateBodySelection) {
    selection.addRange(emailTemplateBodySelection);
    return true;
  }
  const range = document.createRange();
  range.selectNodeContents(emailTemplateBody);
  range.collapse(false);
  selection.addRange(range);
  return true;
}

function runEmailEditorCommand(command, value = null) {
  if (emailEditorHtmlMode) return;
  restoreEmailEditorSelection();
  document.execCommand(command, false, value);
  saveEmailTemplateBodySelection();
  renderEmailTemplatePreview();
}

function wrapEmailSelectionWithSpan(styleText) {
  if (emailEditorHtmlMode) return;
  restoreEmailEditorSelection();
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0) return;
  const range = selection.getRangeAt(0);
  const span = document.createElement('span');
  span.setAttribute('style', styleText);
  if (range.collapsed) {
    span.appendChild(document.createTextNode('文本'));
    range.insertNode(span);
  } else {
    span.appendChild(range.extractContents());
    range.insertNode(span);
  }
  range.selectNodeContents(span);
  range.collapse(false);
  selection.removeAllRanges();
  selection.addRange(range);
  saveEmailTemplateBodySelection();
  renderEmailTemplatePreview();
}

function insertEmailEditorHtml(html) {
  if (emailEditorHtmlMode) {
    document.execCommand('insertText', false, html);
    renderEmailTemplatePreview();
    return;
  }
  restoreEmailEditorSelection();
  document.execCommand('insertHTML', false, html);
  saveEmailTemplateBodySelection();
  renderEmailTemplatePreview();
}

function emailTemplatePreviewVariables() {
  return {
    username: 'Ethan',
    code: '829341',
    expire_minutes: '10',
    site_name: 'Kantar Insight Engine',
    task: '日本电商新闻监控',
    task_name: '日本电商新闻监控',
    task_cn: '日本电商新闻监控',
    task_en: 'Japan e-commerce news monitoring',
    task_name_cn: '日本电商新闻监控',
    task_name_en: 'Japan e-commerce news monitoring',
    download_url: 'https://example.com/task/result/demo',
    download_url_cn: 'https://example.com/task/result/demo',
    download_url_en: 'https://example.com/task/result/demo',
    brand_count: '6',
    brands: 'Amazon、TikTok Shop、Rakuten、Qoo10、SHEIN',
    news_count: '128',
    country: '日本',
    country_cn: '日本',
    country_en: 'Japan',
    status: '已完成',
    status_cn: '已完成',
    status_en: 'Completed',
    error_message: 'API Key 配置异常，请检查密钥权限与额度。',
    error_message_cn: 'API Key 配置异常，请检查密钥权限与额度。',
    error_message_en: 'API Key configuration error. Please check key permissions and quota.',
    date: '2026-07-26',
    time: '19:15:30',
    date_range: '2026-06-01 至 2026-07-01',
    date_range_cn: '2026-06-01 至 2026-07-01',
    date_range_en: '2026-06-01 to 2026-07-01',
    schedule_info: '每天 09:00 自动执行',
    schedule_info_cn: '每天 09:00 自动执行',
    schedule_info_en: 'Runs daily at 09:00',
    schedule_manage_url: 'https://example.com/?task_id=demo&panel=schedule#user-home-section',
    failure_detail_url: 'https://example.com/tasks/demo/failure'
  };
}

function renderEmailTemplatePreview() {
  if (!(emailTemplatePreviewBox instanceof HTMLElement)) return;
  const body = getEmailTemplateBodyText();
  const subject = isEmailSubjectField(emailTemplateSubjectInput) ? emailTemplateSubjectInput.value : '';
  const variables = emailTemplatePreviewVariables();
  const resultLinkLabelCn = '查看任务结果';
  const resultLinkLabelEn = 'View task results';
  const emailTemplateVariableReplacement = (key, value, asHtml) => {
    const textValue = String(value || '');
    const label = key === 'download_url_en'
      ? resultLinkLabelEn
      : ((key === 'download_url_cn' || key === 'download_url') ? resultLinkLabelCn : '');
    if (label && textValue) {
      return asHtml
        ? `<a href="${escapeHtml(textValue)}" target="_blank" rel="noopener">${escapeHtml(label)}</a>`
        : label;
    }
    if ((key === 'schedule_manage_url' || key === 'failure_detail_url') && textValue && asHtml) {
      return `<a href="${escapeHtml(textValue)}" target="_blank" rel="noopener">${escapeHtml(textValue)}</a>`;
    }
    return asHtml ? escapeHtml(textValue) : textValue;
  };
  const renderText = (text) => {
    let rendered = text || '';
    Object.entries(variables).forEach(([key, value]) => {
      rendered = rendered.split('{' + '{' + key + '}' + '}').join(emailTemplateVariableReplacement(key, value, false));
    });
    return rendered;
  };
  const escapeHtml = (text) => String(text || '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  }[char]));
  const renderHtml = (htmlText) => {
    let rendered = htmlText || '';
    Object.entries(variables).forEach(([key, value]) => {
      const token = emailTemplateVar(key);
      const replacement = emailTemplateVariableReplacement(key, value, true);
      rendered = rendered.split(token).join(replacement);
    });
    return rendered;
  };
  const renderedSubject = escapeHtml(renderText(subject)).replace(/\r?\n/g, '<br>');
  const renderPreviewBrandHeader = (html) => {
    const brandPrefix = emailBrandPlainText.replace(/\n/g, '<br>');
    if (!html.startsWith(brandPrefix)) return html;
    const brandHeader = `<div class="email-preview-brand"><img src="${escapeHtml(emailPreviewBrandLogoUrl)}" alt="KANTAR"><div class="email-preview-brand-title">Insight Engine</div></div>`;
    return `${brandHeader}${html.slice(brandPrefix.length)}`;
  };
  const renderPlainPreviewBody = (text) => {
    const escaped = escapeHtml(renderText(text));
    const withBrand = renderPreviewBrandHeader(escaped.replace(/\n/g, '<br>'));
    const parts = withBrand.split(/(?:<br>){2,}/);
    return parts
      .map((part) => {
        if (!part) return '';
        if (part.includes('email-preview-brand')) return part;
        return `<p>${part.replace(/<br>/g, '<br>')}</p>`;
      })
      .join('<div class="email-preview-paragraph-gap" aria-hidden="true"></div>');
  };
  const bodyLooksHtml = /<[a-z][\s\S]*>/i.test(body);
  const renderedBody = bodyLooksHtml
    ? renderHtml(body)
    : renderPlainPreviewBody(body);
  let renderedBodyWithLinks = renderedBody;
  if (!bodyLooksHtml) {
    [
      [resultLinkLabelCn, variables.download_url_cn || variables.download_url],
      [resultLinkLabelEn, variables.download_url_en]
    ].forEach(([label, url]) => {
      if (!url) return;
      renderedBodyWithLinks = renderedBodyWithLinks.replace(
        new RegExp(escapeHtml(label).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g'),
        `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label)}</a>`
      );
    });
  }
  if (!bodyLooksHtml && variables.schedule_manage_url) {
    renderedBodyWithLinks = renderedBodyWithLinks.replace(
      new RegExp(escapeHtml(variables.schedule_manage_url).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g'),
      `<a href="${escapeHtml(variables.schedule_manage_url)}" target="_blank" rel="noopener">${escapeHtml(variables.schedule_manage_url)}</a>`
    );
  }
  if (!bodyLooksHtml && variables.failure_detail_url) {
    renderedBodyWithLinks = renderedBodyWithLinks.replace(
      new RegExp(escapeHtml(variables.failure_detail_url).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g'),
      `<a href="${escapeHtml(variables.failure_detail_url)}" target="_blank" rel="noopener">${escapeHtml(variables.failure_detail_url)}</a>`
    );
  }
  const emailPreviewHtml = `<div class="email-preview-subject"><span>${escapeHtml(t('emailPreviewSubjectPrefix'))}</span>${renderedSubject}</div><div class="email-preview-content">${renderedBodyWithLinks}</div>`;
  emailTemplatePreviewBox.innerHTML = window.GXUI?.sanitizeHtml ? window.GXUI.sanitizeHtml(emailPreviewHtml) : emailPreviewHtml;
}

function setEmailEditorHtmlMode(enabled) {
  if (!(emailTemplateBody instanceof HTMLElement)) return;
  if (emailEditorHtmlMode === enabled) return;
  if (enabled) {
    emailTemplateBody.innerText = getEmailTemplateBodyText();
    emailTemplateBody.classList.add('is-html-mode');
  } else {
    renderEmailEditorBody(emailTemplateBody.innerText || '');
    emailTemplateBody.classList.remove('is-html-mode');
  }
  emailEditorHtmlMode = enabled;
  if (emailEditorHtmlButton instanceof HTMLButtonElement) emailEditorHtmlButton.classList.toggle('is-active', enabled);
  renderEmailTemplatePreview();
}

function storeActiveEmailTemplate() {
  updateActiveEmailTemplateFromEditor();
}

function markEmailTemplateClean(templateKey = activeEmailTemplateKey) {
  if (!templateKey) return;
  emailTemplateSavedSignatures[templateKey] = getEmailTemplateSignature(templateKey);
}

function syncEmailVariableVisibility() {
  emailVariableButtons.forEach((button) => {
    if (!(button instanceof HTMLElement)) return;
    const scopedTemplate = button.dataset.emailVariableTemplate || '';
    button.hidden = Boolean(scopedTemplate && scopedTemplate !== activeEmailTemplateKey);
  });
}

function applyEmailTemplate(templateKey) {
  const template = emailTemplates[templateKey];
  if (!template) return;
  activeEmailTemplateKey = templateKey;
  emailTemplateCards.forEach((card) => {
    card.classList.toggle('is-active', card.dataset.emailTemplateKey === templateKey);
  });
  if (isEmailSubjectField(emailTemplateSubjectInput)) emailTemplateSubjectInput.value = template.subject;
  renderEmailEditorBody(template.content || template.body);
  updateActiveEmailTemplateFromEditor();
  setEmailTemplateFeedback({ key: 'sendPreviewToRecipient' }, false);
  syncEmailVariableVisibility();
  renderEmailTemplatePreview();
}

async function saveActiveEmailTemplate() {
  if (!(emailTemplateSaveButton instanceof HTMLButtonElement)) return false;
  emailTemplateSaveButton.disabled = true;
  setEmailTemplateFeedback({ key: 'savingTemplate' }, false);
  try {
    const templateId = emailTemplates[activeEmailTemplateKey]?.template_id || activeEmailTemplateKey;
    const formData = collectEmailTemplateFormData();
    const submittedContent = String(formData.get('content') || '');
    const response = await fetch(`/api/system/email-templates/${encodeURIComponent(templateId)}`, { method: 'POST', body: formData });
    const payload = await parseJsonResponse(response);
    if (!response.ok || !payload.ok) throw new Error(payload.error || t('saveTemplateFailed'));
    const saved = payload.template && typeof payload.template === 'object' ? payload.template : {};
    const template = emailTemplates[activeEmailTemplateKey];
    if (template) {
      template.template_id = saved.template_id || templateId;
      template.name = saved.name || template.name;
      template.subject = saved.subject || template.subject;
      template.body = submittedContent || saved.content || saved.body || template.body;
      if (activeEmailTemplateUsesFixedBrand()) {
        template.body = `${emailBrandPlainText}${stripDuplicateEmailBrandPlainText(template.body)}`;
      }
      template.content = submittedContent || saved.content || saved.body || template.body;
      if (activeEmailTemplateUsesFixedBrand()) {
        template.content = template.body;
      }
      template.variables = Array.isArray(saved.variables) ? saved.variables : template.variables;
      template.status = saved.status || template.status;
    }
    applyEmailTemplate(activeEmailTemplateKey);
    updateActiveEmailTemplateFromEditor();
    emailTemplateSavedSignatures[activeEmailTemplateKey] = getEmailTemplateSignature(activeEmailTemplateKey);
    setEmailTemplateFeedback({ key: 'templateSaved' }, false);
    showEmailTemplateToast({ key: 'templateSaved' });
    return true;
  } catch (error) {
    setEmailTemplateFeedback(error instanceof Error ? error.message : { key: 'saveTemplateFailed' }, true);
    return false;
  } finally {
    emailTemplateSaveButton.disabled = false;
  }
}

function saveEmailTemplateBodySelection() {
  if (!(emailTemplateBody instanceof HTMLElement)) return;
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0) return;
  const range = selection.getRangeAt(0);
  if (!emailTemplateBody.contains(range.commonAncestorContainer)) return;
  emailTemplateBodySelection = range.cloneRange();
}

function insertEmailSubjectVariable(variableName) {
  if (!isEmailSubjectField(emailTemplateSubjectInput) || !variableName) return;
  const variableText = emailTemplateVar(variableName);
  const start = emailTemplateSubjectInput.selectionStart ?? emailTemplateSubjectInput.value.length;
  const end = emailTemplateSubjectInput.selectionEnd ?? start;
  emailTemplateSubjectInput.value = `${emailTemplateSubjectInput.value.slice(0, start)}${variableText}${emailTemplateSubjectInput.value.slice(end)}`;
  const nextPosition = start + variableText.length;
  emailTemplateSubjectInput.focus();
  emailTemplateSubjectInput.setSelectionRange(nextPosition, nextPosition);
  renderEmailTemplatePreview();
}

function insertEmailBodyVariable(variableName) {
  if (!(emailTemplateBody instanceof HTMLElement) || !variableName) return;
  if (emailEditorHtmlMode) {
    restoreEmailEditorSelection();
    document.execCommand('insertText', false, emailTemplateVar(variableName));
    renderEmailTemplatePreview();
    return;
  }
  emailTemplateBody.focus();
  const selection = window.getSelection();
  if (!selection) return;
  selection.removeAllRanges();
  if (emailTemplateBodySelection) {
    selection.addRange(emailTemplateBodySelection);
  } else {
    const range = document.createRange();
    range.selectNodeContents(emailTemplateBody);
    range.collapse(false);
    selection.addRange(range);
  }
  const range = selection.getRangeAt(0);
  range.deleteContents();
  range.insertNode(createEmailEditorToken(variableName));
  range.collapse(false);
  selection.removeAllRanges();
  selection.addRange(range);
  saveEmailTemplateBodySelection();
  renderEmailTemplatePreview();
}

function insertEmailVariable(variableName) {
  if (activeEmailTemplateField === 'subject') {
    insertEmailSubjectVariable(variableName);
    return;
  }
  insertEmailBodyVariable(variableName);
}

function deleteAdjacentEmailToken(direction) {
  if (!(emailTemplateBody instanceof HTMLElement)) return false;
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0 || !selection.isCollapsed) return false;
  const range = selection.getRangeAt(0);
  if (!emailTemplateBody.contains(range.commonAncestorContainer)) return false;
  const container = range.startContainer;
  const offset = range.startOffset;
  let target = null;
  if (container instanceof Text) {
    if (direction === 'backward' && offset === 0) target = container.previousSibling;
    if (direction === 'forward' && offset === container.textContent.length) target = container.nextSibling;
  } else if (container instanceof Element) {
    target = container.childNodes[offset + (direction === 'forward' ? 0 : -1)] || null;
  }
  if (!(target instanceof HTMLElement) || !target.dataset.emailEditorToken) return false;
  target.remove();
  renderEmailTemplatePreview();
  saveEmailTemplateBodySelection();
  return true;
}

function deleteAdjacentEmailSubjectVariable(direction) {
  if (!isEmailSubjectField(emailTemplateSubjectInput)) return false;
  const start = emailTemplateSubjectInput.selectionStart ?? 0;
  const end = emailTemplateSubjectInput.selectionEnd ?? start;
  if (start !== end) return false;
  const value = emailTemplateSubjectInput.value;
  let from = -1;
  let to = -1;
  if (direction === 'backward') {
    const before = value.slice(0, start);
    const match = before.match(/\{\{[a-zA-Z0-9_]+\}\}$/);
    if (!match) return false;
    from = start - match[0].length;
    to = start;
  } else {
    const after = value.slice(start);
    const match = after.match(/^\{\{[a-zA-Z0-9_]+\}\}/);
    if (!match) return false;
    from = start;
    to = start + match[0].length;
  }
  emailTemplateSubjectInput.value = `${value.slice(0, from)}${value.slice(to)}`;
  emailTemplateSubjectInput.setSelectionRange(from, from);
  renderEmailTemplatePreview();
  return true;
}

Object.keys(emailTemplates).forEach((key) => {
  const template = emailTemplates[key];
  if (template && (!Array.isArray(template.variables) || template.variables.length === 0)) {
    template.variables = extractEmailTemplateVariables(template.subject, template.content || template.body);
  }
});
const initialEmailTemplateKey = activeEmailTemplateKey;
Object.keys(emailTemplates).forEach((key) => {
  applyEmailTemplate(key);
  markEmailTemplateClean(key);
});
applyEmailTemplate(initialEmailTemplateKey);

emailTemplateCards.forEach((card) => {
  card.addEventListener('click', async () => {
    const templateKey = card.dataset.emailTemplateKey || '';
    if (!templateKey || templateKey === activeEmailTemplateKey) return;
    if (activeEmailTemplateHasUnsavedChanges()) {
      const action = await confirmEmailTemplateSwitch();
      if (action === 'cancel') return;
      if (action === 'save') {
        const saved = await saveActiveEmailTemplate();
        if (!saved) return;
      }
      if (action === 'discard') {
        const savedTemplate = emailTemplates[activeEmailTemplateKey];
        const savedSignature = emailTemplateSavedSignatures[activeEmailTemplateKey];
        if (savedTemplate && savedSignature) {
          const snapshot = JSON.parse(savedSignature);
          savedTemplate.subject = snapshot.subject;
          savedTemplate.body = snapshot.content;
          savedTemplate.content = snapshot.content;
          savedTemplate.variables = snapshot.variables;
          savedTemplate.status = snapshot.status;
        }
      }
    } else {
      storeActiveEmailTemplate();
    }
    applyEmailTemplate(templateKey);
  });
});

if (isEmailSubjectField(emailTemplateSubjectInput)) {
  emailTemplateSubjectInput.addEventListener('focus', () => {
    activeEmailTemplateField = 'subject';
  });
  emailTemplateSubjectInput.addEventListener('click', () => {
    activeEmailTemplateField = 'subject';
  });
  emailTemplateSubjectInput.addEventListener('keyup', () => {
    activeEmailTemplateField = 'subject';
  });
  emailTemplateSubjectInput.addEventListener('keydown', (event) => {
    if (event.key === 'Backspace' && deleteAdjacentEmailSubjectVariable('backward')) event.preventDefault();
    if (event.key === 'Delete' && deleteAdjacentEmailSubjectVariable('forward')) event.preventDefault();
  });
  emailTemplateSubjectInput.addEventListener('input', renderEmailTemplatePreview);
}
if (emailTemplateBody instanceof HTMLElement) {
  emailTemplateBody.addEventListener('focus', () => {
    activeEmailTemplateField = 'body';
  });
  ['focus', 'keyup', 'mouseup', 'input'].forEach((eventName) => {
    emailTemplateBody.addEventListener(eventName, saveEmailTemplateBodySelection);
  });
  emailTemplateBody.addEventListener('keydown', (event) => {
    if (event.key === 'Backspace' && deleteAdjacentEmailToken('backward')) event.preventDefault();
    if (event.key === 'Delete' && deleteAdjacentEmailToken('forward')) event.preventDefault();
  });
  emailTemplateBody.addEventListener('input', renderEmailTemplatePreview);
  applyEmailTemplate(activeEmailTemplateKey);
}
if (emailTemplateResetButton instanceof HTMLButtonElement) {
  emailTemplateResetButton.addEventListener('click', () => {
    resetEmailTemplateToDefault(emailTemplateResetButton.dataset.emailTemplateResetKey || activeEmailTemplateKey);
  });
}
emailEditorCommandButtons.forEach((button) => {
  button.addEventListener('mousedown', (event) => event.preventDefault());
  button.addEventListener('click', () => runEmailEditorCommand(button.dataset.emailCommand || ''));
});
if (emailEditorBlockSelect instanceof HTMLSelectElement) {
  emailEditorBlockSelect.addEventListener('change', () => runEmailEditorCommand('formatBlock', emailEditorBlockSelect.value || 'P'));
}
emailEditorColorButtons.forEach((button) => {
  button.addEventListener('mousedown', (event) => event.preventDefault());
  button.addEventListener('click', () => {
    emailEditorColorButtons.forEach((item) => item.classList.toggle('is-active', item === button));
    wrapEmailSelectionWithSpan(`color:${button.dataset.emailColor || '#20242a'};`);
  });
});
emailVariableButtons.forEach((button) => {
  button.addEventListener('mousedown', (event) => event.preventDefault());
  button.addEventListener('click', () => insertEmailVariable(button.dataset.emailVariable || ''));
});

if (emailTemplateSaveButton instanceof HTMLButtonElement) {
  emailTemplateSaveButton.addEventListener('click', async () => {
    await saveActiveEmailTemplate();
  });
}

if (emailTemplateTestButton instanceof HTMLButtonElement) {
  emailTemplateTestButton.addEventListener('click', async () => {
    emailTemplateTestButton.disabled = true;
    setEmailTemplateFeedback({ key: 'sendingTemplateTestEmail' }, false);
    try {
      const formData = collectEmailTemplateFormData();
      formData.append('recipient', emailTemplateTestRecipient instanceof HTMLInputElement ? emailTemplateTestRecipient.value.trim() : '');
      const templateId = emailTemplates[activeEmailTemplateKey]?.template_id || activeEmailTemplateKey;
      const response = await fetch(`/api/system/email-templates/${encodeURIComponent(templateId)}/test`, { method: 'POST', body: formData });
      const payload = await parseJsonResponse(response);
      if (!response.ok || !payload.ok) throw new Error(payload.error || t('sendTemplateTestEmailFailed'));
      setEmailTemplateFeedback(payload.message || { key: 'templateTestEmailSent' }, false);
    } catch (error) {
      setEmailTemplateFeedback(error instanceof Error ? error.message : { key: 'sendTemplateTestEmailFailed' }, true);
    } finally {
      emailTemplateTestButton.disabled = false;
      refreshEmailLogs();
    }
  });
}

syncApiHiddenInputs();
updateSelectedArticleState();
applyInitialLanguage();
