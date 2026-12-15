'use strict';

// File Manager uses this hint for unsupported browser actions. Only the
// serving socket determines which clients may perform local operations.
const playStationBrowser = /PlayStation/i.test(navigator.userAgent || '');
const strings = {
  browseFiles:['浏览 PS5 文件','Browse PS5 files'],backToFiles:['‹ 返回文件列表','‹ Back to files'],
  aiOptions:['用 AI 分析或修改','Analyze or edit with AI'],
  discard:['有尚未保存的修改。确定放弃这些修改吗？','Discard unsaved changes?'],
  keepDraft:['继续编辑','Keep editing'],discardDraft:['放弃修改','Discard changes'],
  replaceDraft:['这会用基于原文件的结果替换当前草稿。继续吗？','Replace your draft with a new version based on the original file?'],
  fileLocked:['当前权限只允许读取。','Read only under the current permissions.'],
  files:['文件管理','Files'], memory:['对话与记忆','Chat & memory'],
  diagnostics:['诊断','Diagnostics'], skills:['技能中心','Skills'],
  policyDenied:['主机已禁用模型请求。请在 PS5 的「设置 → 主机文件与模型权限」中开启。','Console policy disables model requests. Enable them in Settings on the PS5.'],
  policyStorage:['策略不可用，请检查 /data/ps5-ai-agent/policy.json 的权限和格式。','Policy unavailable. Check permissions and format of /data/ps5-ai-agent/policy.json.'],
  policyOffline:['无法读取主机策略，请检查 3010 连接后重试。','Cannot read console policy. Check port 3010 and retry.'],
  policyOrigin:['主机拒绝读取策略，请从 PS5 的 IP 和 3010 端口重新打开页面。','Policy request refused. Reopen the page at the PS5 IP on port 3010.'],
  policyChanged:['主机权限或输入已变化，请核对后重试。','Permissions or inputs changed. Review and retry.'],
  profileStorage:['密钥配置读写失败，请检查 /data/ps5-ai-agent/providers/ 的权限和剩余空间。','Profile storage unavailable. Check /data/ps5-ai-agent/providers/ permissions and free space.'],
  catalogUnavailable:['供应商未提供可用的模型列表，请重试或切换供应商。','Provider catalog unavailable. Retry or switch providers.'],
  disabledSkill:['技能未启用，请检查技能中心。','Skill unavailable. Check Skills.'],
  cached:['曾登记，请核对媒体页图标','Previously registered. Check Media for the tile.'],
  restore:['预览恢复上一版','Preview previous version'],restoreOnce:['允许一次并恢复','Allow once and restore'],
  restoreTitle:['确认恢复主机文件','Approve restoring the console file'],
  backupHint:['写回前将自动备份原文件，每个目标保留上一版。','Each write saves the previous version of this file.'],
  backupReady:['已有上一版备份。写回前会更新备份。','Previous version available. The next write replaces the backup.'],
  backupError:['备份不可用，请检查 backups 目录权限、备份完整性和剩余空间。','Backup unavailable. Check backups permissions, integrity and free space.'],
  writePlan:['备份当前内容 → 写入下方草稿 → 回读核对','Back up current contents → Write the proposed version → Verify by rereading'],
  restorePlan:['备份当前内容 → 恢复上一版 → 回读核对，可再次恢复以撤销','Save current contents → Restore the previous version → Verify. Restore again to undo.'],
  restored:['恢复完成，已回读核对。可再次恢复以撤销。','Restored and verified by rereading. Restore again to undo.'],
  fileReview:['只读分析文件或日志','Review a file or log (read-only)'],askFile:['允许发送原文并分析','Allow sending file for review'],
  originalText:['将发送的原文','Original text to send'], logOnly:['日志只允许读取和分析，发送前请核对是否含有隐私信息。','Logs are read-only. Check for private information before sending.'],
  lanIp:['本机网卡 IPv4','Local IPv4'], noLan:['无活动 IPv4','No active IPv4'], volumeUsed:['数据卷已用','Data volume used'],
  statusOn:['预览开启风扇应用状态显示','Preview enabling fan app status'],statusOff:['预览关闭风扇应用状态显示','Preview disabling fan app status'],
  signIn:['登录 WorkBuddy','Sign in with WorkBuddy'],signOut:['退出 WorkBuddy','Sign out of WorkBuddy'],
  wbActive:['本浏览器已验证 WorkBuddy 账号','WorkBuddy sign-in verified in this browser'],wbOff:['请在本浏览器登录 WorkBuddy','Sign in to WorkBuddy in this browser'],
  wbHelp:['WorkBuddy 登录仅在当前浏览器生效。选择模型后可发送请求，计费取决于云应用。','Sign-in is specific to this browser. Choose a model before sending. Billing depends on the cloud app.'],
  wbGuide:['WorkBuddy 登录需要配对手机浏览器、已登记的 HTTPS 回调和主机上的 workbuddy.json。','WorkBuddy requires a paired browser, a registered HTTPS callback and workbuddy.json on the console.'],
  wbNeeds:['需配置 HTTPS 授权','HTTPS setup required'],
  wbSaveFirst:['请先完成或清除当前编辑，再登录以免丢失内容。','Finish or clear the current review before leaving for sign-in.'],
  privacy:['仅发送下列快照，不含本机 IPv4 或文件内容。','Only this snapshot is sent. Local IPv4 and file contents are excluded.'],
  serviceState:['连接与启动状态','Connection and startup'], serviceJson:['查看服务状态 JSON','View status JSON'],
  onConsole:['本机入口','Local browser'], lanAccess:['手机与局域网','LAN browser'],mediaIcon:['媒体快捷方式','Media shortcut'],
  retrying:['正在重试端口 3010','Retrying port 3010'],registered:['已登记','Registered'],shortcutFailed:['注册失败，请查看 startup.log','Registration failed. Check startup.log.'],
  lanDisabled:['未启用','Disabled'],lanOff:['仅限本机访问。','Only the console browser can connect.'],
  lanDirect:['用同一子网的手机或电脑打开上方 HTTP 地址，无需密码或证书。流量未加密，请仅在可信局域网使用。','Open the HTTP address above from the same subnet. No password or certificate is needed. Traffic is unencrypted. Use only on a trusted LAN.'],
  lanWaiting:['等待内网地址或端口','Waiting for LAN address or port'],
  lanRetry:['请检查主机是否已获取内网 IPv4，以及端口 3010 是否被占用。服务每 5 秒重试。','Check the local IPv4 assignment and port 3010. The service retries every 5 seconds.'],
  chatLan:['局域网直连已开启，同网段设备可使用已保存的模型。','Direct LAN access is on. Devices on this subnet can use saved models.'],
  directNotice:['局域网直连已开启。同一子网的设备均可使用已保存的模型和读写获授权的文件。','Direct LAN access is on. Any device on the same subnet can use saved models and edit authorized files.'],
  directKey:['此连接使用明文 HTTP。建议在 PS5 本机填写并保存 API Key。','This HTTP connection is unencrypted. Enter and save API keys on the console when possible.'],
  lanReady:['在同一局域网用已配对的手机打开上方 HTTPS 地址。','Open this HTTPS address on the paired phone on the same network.'],
  lanMode:['在文件管理器中将 lan/server-key.pem 的权限设为 0600，再重启服务。','Set lan/server-key.pem to mode 0600 in File Manager and restart the service.'],
  lanClock:['请核对主机时间和证书有效期。','Check the console clock and certificate dates.'],
  lanMismatch:['请按 PS5 当前的 IPv4 地址重新配对，并使用同一套证书。','Pair again using the current PS5 IPv4 address and one matching set of certificates.'],
  lanFail:['请查看项目目录下的 startup.log。','Check startup.log in the project directory.'],
  missingAdapter:['暂未接入','Unavailable'], generating:['正在等待模型回复…','Waiting for model…'], writing:['正在写回并核对文件…','Writing and verifying…'],
  answer:['AI 解读','AI response'],question:['想了解什么？','Question'],askSnapshot:['允许发送快照并咨询 AI','Allow sending snapshot and ask AI'],snapshotText:['将发送的快照','Snapshot to send'],
  reportSkill:['解读主机快照','Interpret console snapshot'],consoleTitle:['主机状态与文件','Console status and files'],refreshTools:['刷新状态和目录','Refresh status and inventory'],
  useReport:['用此快照咨询 AI','Use snapshot with AI'], noFiles:['没有可编辑的文件','No editable files'],
  grantWarning:['授权清单未生效。请把 console-files.txt 权限设为 0644 后刷新。','The grant list is inactive. Set console-files.txt to 0644 and refresh.'],
  workspaceHint:['工作区目录','Workspace directory'], partial:['目录清单不完整','Partial inventory'], unavailableValue:['不可用','Unavailable'],
  hwModel:['主机型号','Console model'],firmware:['固件版本','Firmware'],systemVersion:['应用报告的系统版本','App-reported system version'],
  cpuC:['CPU 温度','CPU temperature'],socC:['SoC 温度','SoC temperature'],fanPercent:['风扇占空比','Fan duty'],
  uptimeSeconds:['开机时长','Uptime'],availableBytes:['工作区所在卷的可用空间','Available space on workspace volume'],
  loadingTools:['正在读取…','Reading…'], toolError:['主机读取失败，请刷新重试。','Could not read from the service. Refresh and retry.'],
  writeError:['写入未确认，请重新打开文件核对。','Write unconfirmed. Reopen the file to check.'], configInvalid:['文本或风扇配置参数无效。','Invalid text or fan settings.'],
  conflictDraft:['文件已被更改。草稿还在此页，请核对最新原文后再决定是否写入。','The file changed. Your draft is still here. Reopen the latest text and review before writing.'],
  checkLatest:['读取最新原文并对比草稿','Reopen and compare with draft'],
  conflict:['原文或生效路径已变化，请重新打开文件。','The source or active path changed. Reopen the file.'],
  approveWrite:['确认写回主机文件','Approve writing to the console file'],writeOnce:['允许一次并写回','Allow once and write back'],
  written:['写入完成，已回读核对。','Saved and verified by rereading.'],
  skill:['PS5 技能','PS5 skill'],custom:['自定义编辑','Custom edit'],translate:['本地化应用文本','Localize app strings'],inventory:['整理存储清单','Organize storage inventory'],
  instruction:['编辑要求','Editing instruction'],generate:['允许发送并生成草稿','Allow sending and generate draft'],key:['供应商 API Key','Provider API key'],sync:['从供应商刷新模型','Refresh provider models'],missing:['请选择模型并检查密钥和输入内容。','Choose a model and check the key and your request.'],unsupported:['此产品暂无可调用的适配器。','No adapter is available for this product.'],empty:['未返回可用模型，请检查密钥权限。','No models returned. Check key permissions.'],
  saveProfile:['保存密钥和模型','Save key and model'],removeProfile:['移除已保存的配置','Remove saved profile'],configured:['服务端已保存密钥','Key saved on server'],noProfile:['尚无已保存的密钥','No saved key'],
  assistant:['主机助手','Assistant'],updates:['更新中心','Updates'],models:['模型管理','Models'],settings:['设置','Settings'],
  device:['正在连接','Connecting'], offline:['服务未连接','Service offline'], connected:['已连接','Connected'],

  proposal:['修改草稿','Proposed text'],review:['预览修改','Review changes'],
  before:['原文','Original'],after:['修改后','Proposed'],
  deny:['拒绝','Reject'],
  check:['检查更新','Check for updates'],updateNow:['立即更新','Update now'],
  provider:['供应商或产品','Provider or product'],model:['模型','Model'],
  modelInfo:['输入 Key 后自动获取模型。已有密钥可留空。','Models load automatically. Leave the key blank to reuse a saved key.'],
  chooseModel:['选择模型','Choose a model'],needKey:['请先输入 API Key','Enter an API key first'],
  catalogDenied:['密钥无效或无模型目录权限。','Invalid key or catalog access denied.'],
  missingModel:['已保存的模型不在目录中，请重新选择。','The saved model is unavailable. Choose another model.'],
  theme:['外观','Appearance'],language:['语言','Language'],permissions:['文件权限','File permissions'],
  permInfo:['编辑器保留单次审批。对话中的主机操作使用上方统一权限。','Editor changes require approval. PS5 actions in chat use the global permission above.'],
  revoke:['清除文件与待审批操作','Clear file and pending approval'],system:['跟随系统','System'],dark:['深色','Dark'],light:['浅色','Light'],
  none:['尚无公开稳定发行版，或仓库未公开。','No public stable release found, or the repository is private.'],
  failed:['查询失败，请稍后重试。','Check failed. Try again later.'],checking:['正在查询…','Checking…'],

  cleared:['文件和审批已清除。','File and approval cleared.'],unchanged:['草稿与原文相同。','No changes to review.'],
  rejected:['修改已拒绝。','Changes rejected.']
};
const $ = id => document.getElementById(id);
if (playStationBrowser) {
  document.documentElement.classList.add('ps5-browser');
}
const pages = ['assistant','updates','models','settings','files','memory','diagnostics','skills'];
const providers = ['OpenAI / Codex','Claude','Grok','DeepSeek','豆包 / Ark','OpenRouter','Qwen / DashScope','Kimi','Zhipu GLM','WorkBuddy'];
const wb = window.PS5WorkBuddy || {available:false};
const isBuddy = () => $('provider').value === 'WorkBuddy';
let wbReady = false;
const buddyAvailable = () => wbReady && wb.available;
const unavailable = () => isBuddy() && !buddyAvailable();
const policyLocked = () => consoleFile && (consoleFile.readOnly ||
  (window.AgentPolicy && !window.AgentPolicy.canWrite(consoleFile.scope,consoleFile.path)));
const readOnly = () => policyLocked() || reportMode || $('skill').value === 'ps5-file-review';
let previousVersion = null, restoring = false, reviewDraft = null, backupBlocked = false;
let wbSignedIn = false, wbBusy = false;
// Embedded browsers may block persistent storage. Keep preferences usable in this tab.
const preferences = new Map();
function pref(key, fallback) {
  if (preferences.has(key)) return preferences.get(key);
  let value = null;
  try {
    value = localStorage.getItem('ps5-ai-agent.' + key);
    if (value === null) value = localStorage.getItem('ps5ai.' + key);
  } catch (err) { /* Storage disabled. */ }
  preferences.set(key, value === null ? fallback : value);
  return preferences.get(key);
}
function save(key, value) {
  preferences.set(key,value);
  try { localStorage.setItem('ps5-ai-agent.' + key, value); }
  catch (err) { /* Keep the in-memory value. */ }
}
const color = window.matchMedia ? matchMedia('(prefers-color-scheme: dark)') : {matches:false};
let profileRequest = 0, generating = false, writing = false;
let quickOrigin = '', page = 'assistant', source = '', name = '', pending = null, generation = 0, notice = '';
function language() {
  const setting = pref('lang','system');
  return setting === 'system' ? ((navigator.language || 'en').toLowerCase().startsWith('zh') ? 'zh' : 'en') : setting;
}
const t = key => strings[key][language() === 'zh' ? 0 : 1];
function replaceNodes(element, nodes) {
  element.textContent = '';
  for (const node of nodes) element.appendChild(node);
}
function options(id, pairs, value) {
  replaceNodes($(id),pairs.map(([key,label]) => new Option(label,key)));
  $(id).value = value;
}
let runtime = null, consoleFile = null, snapshot = null, reportMode = false, refreshId = 0, toolMessage = '';
let connection = 'device';
function renderStatus() {
  $('device').textContent = runtime ? [runtime.platform, runtime.version, t(connection)].join(' · ') : t(connection);
  const direct = runtime && runtime.lanMode === 'direct' && runtime.lan === 'ready';
  $('directNotice').hidden = !direct;
  $('directNotice').textContent = direct ?
    (page === 'models' && location.origin === runtime.lanUrl ? t('directKey') : t(page === 'memory' ? 'chatLan' : 'directNotice')) : '';
  $('connectionPanel').hidden = !runtime || !runtime.lan;
  if ($('connectionPanel').hidden) return;
  $('localState').textContent = runtime.local === 'ready' ? 'http://127.0.0.1:3010/' : t(runtime.local === 'retrying' ? 'retrying' : 'device');
  $('shortcutLabel').hidden = $('shortcutState').hidden = runtime.shortcut === 'not_applicable';
  $('shortcutState').textContent = t(runtime.shortcut === 'registered' ? 'registered' : runtime.shortcut === 'cached' ? 'cached' : runtime.shortcut === 'failed' ? 'shortcutFailed' : 'device');
  const help = {
    disabled:'lanOff', ready:direct ? 'lanDirect' : 'lanReady', waiting:'lanRetry', starting:'device', key_permissions:'lanMode',
    certificate_ip_mismatch:'lanMismatch', key_mismatch:'lanMismatch', certificate_time:'lanClock'
  };
  $('lanState').textContent = runtime.lanUrl || (runtime.lan === 'disabled' ? t('lanDisabled') : runtime.lan === 'waiting' ? t('lanWaiting') : runtime.lan);
  $('lanHelp').textContent = t(help[runtime.lan] || 'lanFail');
}
async function getWithTimeout(url, options, milliseconds, read = res => res) {
  const controller = window.AbortController ? new AbortController() : null;
  if (controller) options.signal = controller.signal;
  let timer;
  const timeout = new Promise((resolve, reject) => {
    timer = setTimeout(() => {
      if (controller) controller.abort();
      reject(Error('Timeout'));
    },milliseconds);
  });
  try { return await Promise.race([fetch(url,options).then(read),timeout]); }
  finally { clearTimeout(timer); }
}
async function checkStatus() {
  try {
    const info = await getWithTimeout('/api/status',{cache:'no-store'},8000,res => {
      if (!res.ok) throw Error();
      return res.json();
    });
    if (!info.platform || !info.version) throw Error();
    runtime = info;
    connection = 'connected';
  } catch (err) {
    runtime = null;
    connection = 'offline';
  }
  renderStatus();
  // The separate Linux demonstration has no console filesystem.
  if (runtime && runtime.platform === 'Desktop Go' && !$('desktopScript')) {
    const script = document.createElement('script');
    script.id = 'desktopScript';
    script.src = 'desktop.js';
    script.onerror = () => script.remove();
    document.body.appendChild(script);
  }
  $('consoleTools').hidden = !runtime || !runtime.consoleTools;
  document.querySelectorAll('nav [data-native]').forEach(button => {
    button.hidden = !!runtime && !runtime.consoleTools;
  });
  document.dispatchEvent(new Event('agent-status'));
}
function renderRecipient() {
  $('recipient').textContent = [$('provider').value,$('model').value,name,reportMode ? t('privacy') : ''].filter(Boolean).join(' · ');
}
function renderEditorState() {
  const busy = generating || writing, locked = readOnly();
  const file = consoleFile && !consoleFile.readOnly;
  const blockedSkill = $('skill').value && window.AgentSkills && window.AgentSkills.loaded && !window.AgentSkills.active($('skill').value);
  $('generate').disabled = blockedSkill || busy || unavailable() || (isBuddy() && !wbSignedIn);
  const conflict = consoleFile && consoleFile.stale;
  $('checkLatest').hidden = !conflict || locked;
  $('checkLatest').disabled = busy;
  $('review').disabled = busy || locked || backupBlocked || !!conflict;
  if (conflict) $('generate').disabled = true;
  $('review').hidden = locked || !!conflict;
  $('proposal').readOnly = locked || busy;
  $('discardDraft').disabled = busy;
  $('skill').disabled = reportMode || !!policyLocked() || busy || !!conflict;
  $('instruction').readOnly = busy;
  $('allow').disabled = busy || locked;
  $('provider').disabled = busy || wbBusy;
  $('model').disabled = busy || catalogBusy || !catalog.length || unavailable();
  for (const id of ['revoke','backToFiles']) $(id).disabled = busy;
  $('backToFiles').hidden = !consoleFile;
  $('useReport').disabled = busy || !!consoleFile;
  $('browseFiles').disabled = busy;
  $('refreshTools').disabled = writing || toolMessage === 'loadingTools';
  $('restore').hidden = !file || locked || !previousVersion || backupBlocked || !!conflict;
  $('restore').disabled = $('fanDisplay').disabled = busy;
  $('backupState').hidden = !consoleFile;
  $('backupState').textContent = t(conflict ? 'conflictDraft' : consoleFile && consoleFile.readOnly ? 'logOnly' : policyLocked() ? 'fileLocked' : backupBlocked ? 'backupError' : previousVersion ? 'backupReady' : 'backupHint');
  const fan = file && !conflict && consoleFile.scope === 'fan' && !locked && !backupBlocked;
  $('fanPanel').hidden = !fan;
  if (fan) $('fanDisplay').textContent = t(/^[ \t]*show_status[ \t]*=[ \t]*1\b/m.test(source) ? 'statusOff' : 'statusOn');
}
function renderProvider() {
  const buddy = isBuddy();
  const placeholder = $('model').options[0];
  if (placeholder) placeholder.textContent = t(catalogBusy ? 'checking' :
    !catalog.length && !buddy && !configured && !$('key').value.trim() ? 'needKey' : 'chooseModel');
  for (const op of $('provider').options) {
    if (op.value === 'WorkBuddy') {
      op.disabled = !buddyAvailable();
      op.textContent = 'WorkBuddy' + (buddyAvailable() ? '' : ' · ' + t('wbNeeds'));
    }
  }
  $('key').hidden = document.querySelector('label[for="key"]').hidden = $('keyInfo').hidden = buddy;
  $('saveProfile').textContent = t(buddy ? 'signIn' : 'saveProfile');
  $('removeProfile').textContent = t(buddy ? 'signOut' : 'removeProfile');
  $('wbGuide').hidden = location.protocol !== 'https:' || buddyAvailable();
  $('providerInfo').hidden = !buddy;
  $('providerInfo').textContent = buddy ? t('wbHelp') : '';
  if (buddy) {
    $('saveProfile').disabled = !buddyAvailable() || wbBusy || wbSignedIn;
    $('removeProfile').disabled = !wbSignedIn || wbBusy || generating;
    $('sync').disabled = !wbSignedIn || wbBusy || generating || catalogBusy;
  }
}
function render() {
  document.documentElement.lang = language() === 'zh' ? 'zh-CN' : 'en';
  const mode = pref('theme','system');
  document.documentElement.dataset.mode = mode === 'system' ? (color.matches ? 'dark' : 'light') : mode;
  document.querySelectorAll('[data-t]').forEach(el => el.textContent = t(el.dataset.t));
  document.querySelectorAll('nav button').forEach((el,i) => {
    el.textContent = t(pages[i]);
    el.setAttribute('aria-current',pages[i] === (quickOrigin || page) ? 'page' : 'false');
  });
  pages.forEach(key => $(key).hidden = key !== page && key !== quickOrigin);
  renderRecipient();
  renderStatus();
  renderProvider();
  $('allow').textContent = t(restoring ? 'restoreOnce' : window.desktopExport ? 'allow' : 'writeOnce');
  $('approval').querySelector('h2').textContent = t(restoring ? 'restoreTitle' : window.desktopExport ? 'approval' : 'approveWrite');
  $('approvalPlan').hidden = !consoleFile;
  $('approvalPlan').textContent = t(restoring ? 'restorePlan' : 'writePlan');
  $('editor').querySelector('label[for="instruction"]').textContent = t(readOnly() ? 'question' : 'instruction');
  $('editor').querySelector('label[for="proposal"]').textContent = t(reportMode ? 'snapshotText' : readOnly() ? 'originalText' : 'proposal');
  $('generate').textContent = t(reportMode ? 'askSnapshot' : readOnly() ? 'askFile' : 'generate');
  renderTools();
  renderEditorState();
  $('title').textContent = t(quickOrigin || page);
  const message = writing ? 'writing' : generating ? 'generating' : notice;
  $('notice').textContent = message ? t(message) : '';
  options('theme',['light','dark','system'].map(k=>[k,t(k)]),mode);
  options('lang',[['zh','简体中文'],['en','English'],['system',t('system')]],pref('lang','system'));
  document.dispatchEvent(new Event('agent-render'));
}
for (const key of pages) {
  const button = document.createElement('button');
  button.dataset.page = key;
  if (['files','memory','diagnostics','skills'].includes(key)) button.dataset.native = 'true';
  button.onclick = () => { page = key; notice = ''; render(); };
  document.querySelector('nav').appendChild(button);
}
if (playStationBrowser) {
  // PlayStation WebKit can send ordinary directional key events. Scope
  // them to navigation so native editing, selection and scrolling survive.
  const nav = document.querySelector('nav');
  nav.addEventListener('keydown',event => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const code = event.keyCode || {ArrowLeft:37,ArrowUp:38,ArrowRight:39,ArrowDown:40}[event.key];
    if (!code || code < 37 || code > 40) return;
    const items = Array.from(nav.querySelectorAll('button:not([hidden]):enabled'));
    const index = items.indexOf(event.target);
    const next = items[index + (code < 39 ? -1 : 1)];
    if (index < 0 || !next) return;
    event.preventDefault();
    next.focus();
  });
  // Escape can only reject an active comparison. Never map a key to approval.
  $('approval').addEventListener('keydown',event => {
    if (event.defaultPrevented || (event.key !== 'Escape' && event.keyCode !== 27) ||
        $('approval').hidden || writing) return;
    event.preventDefault();
    const back = restoring ? $('restore') : $('review');
    $('deny').click();
    back.focus();
  });
}
for (const key of ['theme','lang']) $(key).onchange = () => { save(key,$(key).value); render(); };
if (color.addEventListener) color.addEventListener('change',render);
else if (color.addListener) color.addListener(render);
window.addEventListener('languagechange',render);
const providerLabels = {
  'OpenAI / Codex':'OpenAI / Codex · API Key',
  '豆包 / Ark':'豆包 / Ark API'
};
options('provider',providers.map(p=>[p,providerLabels[p] || p]),pref('provider',providers[0]));
if (!$('provider').value) $('provider').value = providers[0];
let catalog = [], catalogId = 0, catalogTimer = 0, catalogBusy = false;
let configured = false, savedModel = '', catalogRequested = false;
function setModels(ids, selected) {
  catalog = ids;
  const choice = ids.includes(selected) ? selected : '';
  options('model',[['',t('chooseModel')], ...ids.map(id => [id,id])],choice);
  $('model').disabled = !ids.length || catalogBusy || generating;
  renderProvider();
  renderRecipient();
  document.dispatchEvent(new Event('agent-model'));
}
function resetCatalog() {
  clearTimeout(catalogTimer);
  catalogId++;
  catalogBusy = catalogRequested = false;
  $('catalogStatus').textContent = '';
  $('sync').disabled = unavailable();
  setModels([], '');
}
function loadModel() {
  ++profileRequest;
  const unsupported = unavailable();
  configured = wbSignedIn = false;
  savedModel = '';
  $('profileStatus').textContent = unsupported ? t('unsupported') : '';
  $('key').value = '';
  resetCatalog();
  for (const id of ['key','saveProfile','removeProfile']) $(id).disabled = unsupported;
  if (!unsupported) return profileAction('status');
}
$('provider').onchange = () => { cancelReview(); save('provider',$('provider').value); loadModel(); render(); };
$('model').onchange = () => {
  if (isBuddy()) save('model.WorkBuddy',$('model').value);
  renderRecipient();
  document.dispatchEvent(new Event('agent-model'));
};
function autoCatalog() {
  if (page !== 'models' || catalogRequested || unavailable()) return;
  if (isBuddy() ? wbSignedIn : configured && !$('key').value.trim()) fetchCatalog();
}
document.addEventListener('agent-render',autoCatalog);
$('key').oninput = () => {
  resetCatalog();
  if (!$('key').value.trim() && savedModel) setModels([savedModel],savedModel);
  if ($('key').value.trim() || configured) catalogTimer = setTimeout(fetchCatalog,700);
};
function cancelReview() {
  restoring = false;
  pending = null;
  $('approval').hidden = true;
  $('fileDiff').textContent = '';
  $('approvalTarget').textContent = $('before').textContent = $('after').textContent = '';
}
function clearFile() {
  consoleFile = previousVersion = null;
  reportMode = backupBlocked = false;
  reviewDraft = null;
  generating = false;
  $('snapshotAnswer').hidden = true;
  $('answerText').textContent = '';
  generation++;
  $('reportOption').hidden = $('reportOption').disabled = true;
  if (['ps5-console-report','ps5-file-review'].includes($('skill').value)) $('skill').value = '';
  cancelReview();
  $('instruction').value = '';
  source = name = $('proposal').value = $('filename').textContent = '';
  $('editor').hidden = true;
  $('aiOptions').open = false;
  $('leaveDraft').hidden = true;
  $('assistantDocument').appendChild($('documentView'));
}
function readBytes(file) {
  if (file.arrayBuffer) return file.arrayBuffer();
  return new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(file);
  });
}
$('proposal').oninput = () => {
  $('leaveDraft').hidden = true;
  cancelReview();
};
function reviewChanges() {
  if (readOnly() || writing || generating || backupBlocked || (consoleFile && consoleFile.stale)) return;
  let proposal = $('proposal').value;
  if (proposal === source.replace(/\r\n?/g,'\n')) { notice = 'unchanged'; render(); return; }
  notice = '';
  if (consoleFile && source.includes('\r\n') && !/[\r\n]/.test(source.replace(/\r\n/g,''))) {
    proposal = proposal.replace(/\n/g,'\r\n');
  }
  showApproval(proposal, false);
}
$('review').onclick = reviewChanges;
function showApproval(proposal, recovery) {
  $('leaveDraft').hidden = true;
  restoring = recovery;
  pending = proposal;
  if (consoleFile) {
    $('approvalTarget').textContent = consoleFile.scope === 'workspace' ? 'workspace/' + consoleFile.path : name;
  } else $('approvalTarget').textContent = 'edited-' + name;
  $('before').textContent = source;
  $('after').textContent = pending;
  if (consoleFile) window.renderFileDiff($('fileDiff'),source,proposal);
  $('approval').hidden = false;
  render();
  $('deny').focus();
  if (consoleFile && page === 'files') $('approval').scrollIntoView({block:'start'});
}
$('restore').onclick = () => {
  if (consoleFile && previousVersion && !readOnly() && !writing && !generating) {
    notice = '';
    showApproval(previousVersion.text,true);
  }
};
$('skill').onchange = () => {
  cancelReview();
  $('snapshotAnswer').hidden = true;
  if (readOnly()) {
    if (!$('proposal').readOnly) reviewDraft = $('proposal').value;
    $('proposal').value = source;
  } else if ($('proposal').readOnly) { $('proposal').value = reviewDraft; reviewDraft = null; }
  render();
};
$('fanDisplay').onclick = () => {
  if (!consoleFile || consoleFile.scope !== 'fan' || readOnly() || writing || generating) return;
  if (dirtyFile() && !window.confirm(t('replaceDraft'))) return;
  const entry = /^([ \t]*show_status[ \t]*=[ \t]*)([01])\b/m;
  const line = entry.exec(source);
  $('proposal').value = line ? source.replace(entry, (all,prefix,value) => prefix + (value === '1' ? '0' : '1')) :
    source + (source && !source.endsWith('\n') ? '\n' : '') + 'show_status=1\n';
  $('review').click();
};
// A conflict never retries a write. Keep the draft, read the same path, and
// require another explicit comparison against that revision.
$('checkLatest').onclick = async () => {
  const target = consoleFile;
  if (!target || !target.stale || writing || generating || readOnly()) return;
  $('checkLatest').disabled = true;
  try {
    const latest = await consoleRequest('read',{scope:target.scope,path:target.path});
    if (target !== consoleFile || !target.stale || page !== 'files' || readOnly()) return;
    if (latest.readOnly) { clearFile(); notice = 'fileLocked'; return; }
    target.revision = latest.revision;
    target.stale = false;
    source = latest.text;
    previousVersion = latest.backup || null;
    backupBlocked = !!latest.backupUnavailable;
    notice = backupBlocked ? 'backupError' : '';
    if (!backupBlocked) reviewChanges();
  } catch (err) {
    if (target !== consoleFile) return;
    if (err.status === 403 || err.status === 404) clearFile();
    notice = 'toolError';
  } finally { render(); }
};
$('deny').onclick = () => { cancelReview(); notice = 'rejected'; render(); };
$('allow').onclick = async () => {
  if (pending === null || writing || readOnly()) return;
  if (!consoleFile) {
    if (window.desktopExport) window.desktopExport(name,pending);
    return;
  }
  if (page !== 'files' || consoleFile.stale) return;
  const token = generation, target = consoleFile, proposal = pending, recover = restoring;
  const body = {scope:target.scope,path:target.path,revision:target.revision,approved:true};
  if (recover) body.backupRevision = previousVersion.revision;
  else body.text = proposal;
  cancelReview();
  writing = true;
  render();
  try {
    const saved = await consoleRequest(recover ? 'restore' : 'write',body);
    if (token === generation) {
      target.revision = saved.revision;
      previousVersion = saved.backup || null;
      source = $('proposal').value = saved.text;
      notice = recover ? 'restored' : 'written';
      cancelReview();
    }
  } catch (err) {
    if (token === generation) {
      if (err.status === 503) backupBlocked = true;
      if (err.status === 409 && dirtyFile()) target.stale = true;
      else if ([403,404,409].includes(err.status)) clearFile();
      notice = err.status === 503 ? 'backupError' : err.status === 409 ? 'conflict' : err.status === 422 ? 'configInvalid' : 'writeError';
    }
  } finally { writing = false; render(); }
};
$('revoke').onclick = () => { clearFile(); refreshId++; snapshot = null; toolMessage = ''; notice = 'cleared'; render(); };
async function consoleRequest(action, data = {}) {
  const dataOut = await getWithTimeout('/api/console/' + action, {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  },action.startsWith('updates/') ? 120000 : 30000,async res => {
    if (action === 'policy/get' && res.status === 503) {
      const info = await res.json().catch(() => null);
      throw Object.assign(Error(),{status:503,stage:info && info.stage});
    }
    if (!res.ok) throw Object.assign(Error(),{status:res.status});
    return res.json();
  });
  if (['write','restore','agent/write','agent/restore','device/standby'].includes(action) && window.AgentPolicy) window.AgentPolicy.afterWrite();
  return dataOut;
}

function renderTools() {
  $('toolMessage').textContent = toolMessage ? t(toolMessage) : '';
  $('snapshot').hidden = !snapshot;
  if (!snapshot) return;
  const health = snapshot.health || {}, inventory = snapshot.inventory || {};
  const volume = health.totalBytes > 0 && health.freeBytes != null;
  $('volumeUsage').hidden = $('volumeInfo').hidden = !volume;
  if (volume) {
    const used = health.totalBytes - health.freeBytes;
    const gib = bytes => (bytes / 1073741824).toLocaleString(language(), {maximumFractionDigits:1}) + ' GiB';
    $('volumeUsage').value = used / health.totalBytes;
    $('volumeInfo').textContent = t('volumeUsed') + ' · ' + gib(used) + ' / ' + gib(health.totalBytes);
    $('volumeUsage').setAttribute('aria-label',$('volumeInfo').textContent);
  }
  const fields = [
    ['lanIp', health.lanIp || (health.networkState === 'no-ipv4' ? t('noLan') : null),''],
    ['hwModel',health.model,''],['firmware',health.firmware,''],['systemVersion',health.systemVersion,''],
    ['cpuC',health.cpuC,' °C'],['socC',health.socC,' °C'],['fanPercent',health.fanPercent,' %'],
    ['uptimeSeconds',health.uptimeSeconds,' s'],['availableBytes',inventory.availableBytes,' B']
  ];
  const readings = [];
  for (const [label,value,unit] of fields) {
    const term = document.createElement('dt'), desc = document.createElement('dd');
    term.textContent = t(label);
    desc.textContent = value == null ? t('unavailableValue') : (typeof value === 'number' ? value.toLocaleString(language(),{maximumFractionDigits:1}) : value) + unit;
    readings.push(term,desc);
  }
  replaceNodes($('readings'),readings);
  const hints = [t('workspaceHint') + ' · workspace/'];
  if (inventory.partial) hints.push(t('partial'));
  if (inventory.grantPermissionsInvalid) hints.push(t('grantWarning'));
  $('scanInfo').textContent = hints.join(' · ');
}

let assistantVisible = false;
function syncAssistant() {
  const visible = !!(runtime && runtime.consoleTools && page === 'assistant');
  const entered = visible && !assistantVisible;
  assistantVisible = visible;
  if (!entered || writing || toolMessage === 'loadingTools') return;
  // Returning to an open editor must not discard its draft or pending review.
  if (snapshot && (consoleFile || reportMode)) {
    const id = ++refreshId;
    consoleRequest('health').then(health => {
      if (id !== refreshId || !snapshot) return;
      snapshot.health = health;
      renderTools();
    }).catch(() => {
      if (id !== refreshId || !snapshot) return;
      snapshot.health = null;
      toolMessage = 'toolError';
      renderTools();
    });
  } else refreshTools();
}
document.addEventListener('agent-status',syncAssistant);
document.addEventListener('agent-render',syncAssistant);
$('refreshTools').onclick = refreshTools;
async function refreshTools() {
  const token = ++refreshId;
  $('refreshTools').disabled = true;
  toolMessage = 'loadingTools'; renderTools();
  const [health,inventory] = await Promise.all([
    consoleRequest('health').catch(() => null), consoleRequest('inventory').catch(() => null)
  ]);
  $('refreshTools').disabled = false;
  if (token !== refreshId) { renderEditorState(); return; }
  snapshot = health || inventory ? {health,inventory} : null;
  if (reportMode) cancelReview();
  if (inventory) inventory.files.sort((a,b)=>b.bytes-a.bytes || a.path.localeCompare(b.path));
  toolMessage = !health || !inventory ? 'toolError' : '';
  render();
}

$('browseFiles').onclick = () => {
  page = 'files';
  render();
  const entry = consoleFile ? $('filename') : $('fReview').hidden ? $('fHeading') : $('fTitle');
  entry.focus();
};
function dirtyFile() {
  if (!consoleFile) return false;
  const draft = reviewDraft !== null ? reviewDraft : $('proposal').value;
  return draft !== source.replace(/\r\n?/g,'\n');
}
function closeDocument() {
  if (!consoleFile || writing || generating) return;
  clearFile();
  notice = '';
  render();
  document.dispatchEvent(new Event('file-closed'));
}
$('backToFiles').onclick = () => {
  if (!dirtyFile()) { closeDocument(); return; }
  $('leaveDraft').hidden = false;
  $('keepDraft').focus();
};
$('keepDraft').onclick = () => {
  $('leaveDraft').hidden = true;
  $('proposal').focus();
};
$('discardDraft').onclick = closeDocument;

function showDocument(label, content) {
  source = $('proposal').value = content;
  name = $('filename').textContent = label;
  $('editor').hidden = false;
  $('aiOptions').open = reportMode || !consoleFile;
  notice = '';
  render();
}
async function openDocument(target, stillCurrent) {
  if (writing || generating || consoleFile || page !== 'files') return;
  const token = generation;
  const file = await consoleRequest('read',target);
  if (token !== generation || page !== 'files' || !stillCurrent()) return;
  clearFile();
  consoleFile = Object.assign({},target,{revision:file.revision, readOnly:!!file.readOnly});
  previousVersion = file.backup || null;
  backupBlocked = !!file.backupUnavailable;
  $('skill').value = policyLocked() ? 'ps5-file-review' : '';
  $('fileDocument').appendChild($('documentView'));
  showDocument(target.scope === 'app' ? '/data/homebrew/' + target.path : target.path,file.text);
  $('filename').focus();
  $('editor').scrollIntoView({block:'start'});
}
$('useReport').onclick = () => {
  if (!snapshot || consoleFile || writing || generating) return;
  clearFile();
  // Include only visible telemetry and names/sizes. No file body is read here.
  reportMode = true;
  $('proposal').readOnly = true;
  $('reportOption').hidden = $('reportOption').disabled = false;
  $('skill').value = 'ps5-console-report';
  const share = Object.assign({},snapshot);
  if (share.health) {
    share.health = Object.assign({},share.health);
    delete share.health.lanIp;
  }
  showDocument('console-snapshot.json',JSON.stringify(share,null,2));
};


async function providerRequest(path, extras, valid = null) {
  const token = generation;
  const provider = $('provider').value;
  if (unavailable()) throw Error(t('unsupported'));
  const key = $('key').value.trim(), model = $('model').value.trim();
  if (window.AgentPolicy) await window.AgentPolicy.checkAI(extras.skill,path === 'models');
  else if (runtime && runtime.consoleTools) throw Error(t('policyOffline'));
  if ((valid && !valid()) || (path === 'edit' && extras.mode !== 'chat' && token !== generation) ||
      provider !== $('provider').value || (path !== 'models' && model !== $('model').value.trim()) || key !== $('key').value.trim())
    throw Error(t('policyChanged'));
  if (isBuddy()) return wb.request(path, Object.assign({model},extras));
  return getWithTimeout('/api/' + path,{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(Object.assign({provider,key,model},extras))
  },100000,async res => {
    if (!res.ok) {
      const message = (await res.text()).slice(0,120).trim();
      if (message === 'Screenshot expired or changed') throw Object.assign(Error(message),{status:res.status});
      if (message === 'Console agent permission changed') throw Error(t('policyChanged'));
      if (message === 'Console policy unavailable') throw Error(t('policyStorage'));
      if (message === 'AI requests disabled by console policy') throw Error(t('policyDenied'));
      if (message === 'Profile storage unavailable') throw Error(t('profileStorage'));
      if (path === 'models' && /^(Provider HTTP (404|405|501)|Invalid provider response)$/.test(message))
        throw Error(t('catalogUnavailable')+' ('+message+')');
      throw Error(message);
    }
    return res.json();
  });
}
async function fetchCatalog() {
  if (unavailable() || (isBuddy() && !wbSignedIn)) return;
  clearTimeout(catalogTimer);
  const token = ++catalogId;
  const current = () => token === catalogId;
  catalogRequested = catalogBusy = true;
  $('sync').disabled = $('model').disabled = true;
  $('catalogStatus').textContent = t('checking');
  try {
    const values = await providerRequest('models',{},current);
    if (!current()) return;
    const ids = [...new Set(values.filter(id => typeof id === 'string' && id.trim()))];
    const selected = $('model').value || (isBuddy() ? pref('model.WorkBuddy','') : savedModel);
    setModels(ids,selected);
    $('catalogStatus').textContent = !ids.length ? t('empty') :
      selected && !ids.includes(selected) ? t('missingModel') : '';
  } catch (err) {
    if (current()) $('catalogStatus').textContent = /Provider HTTP (401|403)|Missing provider or key/.test(err.message) ?
      t('catalogDenied') : err.message;
  } finally {
    if (current()) {
      catalogBusy = false;
      $('sync').disabled = false;
      renderProvider();
      renderEditorState();
    }
  }
}
$('sync').onclick = fetchCatalog;
$('generate').onclick = async () => {
  const token = generation;
  const instruction = $('instruction').value.trim();
  if ((!instruction && !$('skill').value) || !$('model').value.trim()) { notice = 'missing'; render(); return; }
  if (!readOnly() && dirtyFile() && !window.confirm(t('replaceDraft'))) return;
  cancelReview();
  generating = true;
  notice = '';
  $('snapshotAnswer').hidden = true;
  render();
  let result;
  try {
    result = await providerRequest('edit',{instruction,content:source,
      skill:policyLocked() ? 'ps5-file-review' : $('skill').value});
  } catch (err) {
    if (token === generation) $('notice').textContent = err.message;
    return;
  } finally {
    if (token === generation) {
      generating = false;
      renderEditorState();
    }
  }
  if (token !== generation) return;
  $('notice').textContent = '';
  if (readOnly()) {
    $('answerText').textContent = result.text;
    $('snapshotAnswer').hidden = false;
  } else {
    $('proposal').value = result.text;
    $('review').click();
  }
};

async function buddyProfile(action, token) {
  if (action === 'save' && !$('editor').hidden) {
    notice = 'wbSaveFirst'; render(); return;
  }
  wbBusy = true;
  render();
  try {
    if (action === 'save') return await wb.signIn();
    if (action === 'remove') await wb.signOut();
    const state = await wb.status();
    if (token !== profileRequest || !isBuddy()) return;
    wbSignedIn = state.configured;
    $('profileStatus').textContent = t(wbSignedIn ? 'wbActive' : 'wbOff');
    if (!wbSignedIn) resetCatalog();
  } catch (err) {
    wbSignedIn = false;
    if (token === profileRequest && isBuddy()) $('profileStatus').textContent = err.message;
  } finally {
    wbBusy = false;
    render();
  }
}
async function profileAction(action) {
  const token = ++profileRequest;
  if (unavailable()) return;
  if (isBuddy()) return buddyProfile(action, token);
  const provider = $('provider').value;
  const model = $('model').value;
  const payload = {provider};
  if (action === 'save') Object.assign(payload,{model,key:$('key').value.trim()});
  if (action !== 'status') {
    $('catalogStatus').textContent = '';
    $('profileStatus').textContent = t('checking');
    clearTimeout(catalogTimer);
    $('key').disabled = $('saveProfile').disabled = $('removeProfile').disabled = $('sync').disabled = true;
  }
  try {
    const response = await fetch('/api/profile/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    if (response.status === 500) throw Error(t('profileStorage'));
    if (!response.ok) throw Error((await response.text()).slice(0,120));
    const profile = await response.json();
    if (token !== profileRequest || provider !== $('provider').value) return;
    $('profileStatus').textContent = t(profile.configured ? 'configured' : 'noProfile');
    if (action !== 'status' && (!payload.key || payload.key === $('key').value.trim())) $('key').value = '';
    configured = !!profile.configured;
    savedModel = profile.model || '';
    if (action === 'remove') resetCatalog();
    else if (!$('key').value.trim()) {
      if (savedModel && !catalog.length && !catalogRequested) setModels([savedModel],savedModel);
      if (action === 'save' && !catalog.length) resetCatalog();
      autoCatalog();
    }
  } catch (err) {
    if (token === profileRequest) $('profileStatus').textContent = err.message;
  } finally {
    if (token === profileRequest && action !== 'status') {
      $('key').disabled = $('saveProfile').disabled = $('removeProfile').disabled = false;
      $('sync').disabled = catalogBusy;
    }
  }
}
$('saveProfile').onclick = () => profileAction('save');
$('removeProfile').onclick = () => profileAction('remove');

// A fast callback can finish before app.js is parsed. Wait for initial SDK
// readiness once so that a callback never triggers duplicate profile lookups.
if (!isBuddy()) loadModel();
render();
if (wb.ready) wb.ready.then(() => {
  wbReady = true;
  if (isBuddy()) { page = 'models'; loadModel(); }
  render();
});
// The bootstrap starts status polling once all panels have registered their listeners.
window.startAgentUI = function () {
  $('startup').hidden = true;
  $('app').hidden = false;
  if (playStationBrowser) document.querySelector('nav [aria-current="page"]').focus();
  checkStatus();
  setInterval(() => { if (!document.hidden) checkStatus(); }, 15000);
};
