const strings = {
  skill:['PS5 技能','PS5 skill'],custom:['自定义编辑','Custom edit'],translate:['本地化应用文本','Localize app strings'],inventory:['整理存储清单','Organize storage inventory'],
  instruction:['编辑要求','Editing instruction'],generate:['允许发送并生成草稿','Allow sending and generate draft'],key:['供应商 API Key','Provider API key'],sync:['从供应商刷新模型','Refresh provider models'],missing:['请先填写模型、密钥及编辑要求。','Enter the model, key and editing instruction first.'],unsupported:['此产品暂无可调用的适配器。','No adapter is available for this product.'],empty:['未返回模型 ID，请手动填写。','No model IDs returned. Enter one manually.'],
  saveProfile:['保存密钥和模型','Save key and model'],removeProfile:['移除已保存的配置','Remove saved profile'],configured:['服务端已保存密钥','Key saved on server'],noProfile:['尚无已保存的密钥','No saved key'],
  assistant:['主机助手','Assistant'],updates:['更新中心','Updates'],models:['模型管理','Models'],settings:['设置','Settings'],
  device:['正在连接','Connecting'], offline:['服务未连接','Service offline'], connected:['已连接','Connected'],workspace:['文件工作区','File workspace'],
  intro:['选择一个 UTF-8 文本文件，在本机预览编辑并审批导出。点击允许发送时，原文和编辑要求将发往所选供应商。','Choose a UTF-8 text file to edit locally and review before export. Approving generation sends the original text and instruction to your selected provider.'],
  choose:['选择文本文件','Choose text file'],proposal:['修改草稿','Proposed text'],review:['预览修改','Review changes'],
  approval:['确认导出修改后的副本','Approve edited copy'],before:['原文','Original'],after:['修改后','Proposed'],
  deny:['拒绝','Reject'],allow:['允许一次并下载','Allow once and download'],project:['项目更新','Project updates'],
  releaseInfo:['查询 farquer/ps5-ai-agent 的公开稳定发行版。','Check public stable releases from farquer/ps5-ai-agent.'],
  check:['检查更新','Check for updates'],catalog:['模型目录更新','Model catalog updates'],
  catalogInfo:['在模型管理中刷新供应商目录，选择默认模型。','Open Models to refresh the provider catalog and select a model.'],
  provider:['供应商或产品','Provider or product'],model:['首选模型 ID','Preferred model ID'],
  modelInfo:['保存后，下次打开页面可继续使用该供应商。','Save the profile to use this provider again after reopening the page.'],
  theme:['外观','Appearance'],language:['语言','Language'],permissions:['文件权限','File permissions'],
  permInfo:['选择的文件只在本页内存中保留。每次导出都需要确认。','Selected text stays in page memory. Each export requires approval.'],
  revoke:['清除文件与待审批操作','Clear file and pending approval'],system:['跟随系统','System'],dark:['深色','Dark'],light:['浅色','Light'],
  none:['尚无公开稳定发行版，或仓库未公开。','No public stable release found, or the repository is private.'],
  failed:['查询失败，请稍后重试。','Check failed. Try again later.'],checking:['正在查询…','Checking…'],
  invalid:['请选择不超过 1 MiB 的 UTF-8 文本文件。','Choose a UTF-8 text file up to 1 MiB.'],
  cleared:['文件和审批已清除。','File and approval cleared.'],unchanged:['草稿与原文相同。','No changes to review.'],
  rejected:['已拒绝导出。','Export rejected.'],exported:['已创建下载副本。','Download prepared.']
};
const $ = id => document.getElementById(id);
const pages = ['assistant','updates','models','settings'];
const providers = ['OpenAI / Codex','Claude','Grok','DeepSeek','豆包 / Ark','OpenRouter','Qwen / DashScope','Kimi','Zhipu GLM','Cursor','WorkBuddy'];
const pref = (key, fallback) => localStorage.getItem('ps5-ai-agent.' + key) ?? localStorage.getItem('ps5ai.' + key) ?? fallback;
const save = (key, value) => localStorage.setItem('ps5-ai-agent.' + key, value);
const color = matchMedia('(prefers-color-scheme: dark)');
let page = 'assistant', source = '', name = '', pending = null, generation = 0, notice = '', releaseStatus = '', tag = '';
function language() {
  const setting = pref('lang','system');
  return setting === 'system' ? (navigator.language.toLowerCase().startsWith('zh') ? 'zh' : 'en') : setting;
}
const t = key => strings[key][language() === 'zh' ? 0 : 1];
function options(id, pairs, value) {
  $(id).replaceChildren(...pairs.map(([key,label]) => new Option(label,key)));
  $(id).value = value;
}
let runtime = null;
let connection = 'device';
function renderStatus() {
  $('device').textContent = runtime ? [runtime.platform, runtime.version, t(connection)].join(' · ') : t(connection);
}
async function checkStatus() {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(),8000);
  try {
    const res = await fetch('/api/status',{cache:'no-store',signal:controller.signal});
    if (!res.ok) throw Error();
    const info = await res.json();
    if (!info.platform || !info.version) throw Error();
    runtime = info;
    connection = 'connected';
  } catch {
    runtime = null;
    connection = 'offline';
  } finally { clearTimeout(timeout); }
  renderStatus();
}
function render() {
  document.documentElement.lang = language() === 'zh' ? 'zh-CN' : 'en';
  const mode = pref('theme','system');
  document.documentElement.dataset.mode = mode === 'system' ? (color.matches ? 'dark' : 'light') : mode;
  document.querySelectorAll('[data-t]').forEach(el => el.textContent = t(el.dataset.t));
  document.querySelectorAll('nav button').forEach((el,i) => {
    el.textContent = t(pages[i]);
    el.setAttribute('aria-current',pages[i] === page ? 'page' : 'false');
  });
  pages.forEach(key => $(key).hidden = key !== page);
  $('recipient').textContent = [$('provider').value,$('model').value,name].filter(Boolean).join(' · ');
  renderStatus();
  $('title').textContent = t(page);
  $('notice').textContent = notice ? t(notice) : '';
  $('release').textContent = tag || (releaseStatus ? t(releaseStatus) : '');
  options('theme',['light','dark','system'].map(k=>[k,t(k)]),mode);
  options('lang',[['zh','简体中文'],['en','English'],['system',t('system')]],pref('lang','system'));
}
for (const key of pages) {
  const button = document.createElement('button');
  button.onclick = () => { page = key; notice = ''; render(); };
  document.querySelector('nav').append(button);
}
for (const key of ['theme','lang']) $(key).onchange = () => { save(key,$(key).value); render(); };
color.addEventListener('change',render);
window.addEventListener('languagechange',render);
options('provider',providers.map(p=>[p,p]),pref('provider',providers[0]));
function loadModel() { $('profileStatus').textContent = ''; refreshProfile(); $('key').value = ''; $('catalogList').hidden = true; $('model').value = pref('model.' + $('provider').value,''); }
$('provider').onchange = () => { save('provider',$('provider').value); loadModel(); render(); };
$('model').oninput = () => save('model.' + $('provider').value,$('model').value);
function cancelReview() {
  pending = null;
  $('approval').hidden = true;
  $('before').textContent = $('after').textContent = '';
}
function clearFile() {
  generation++;
  cancelReview();
  $('instruction').value = '';
  source = name = $('proposal').value = $('file').value = $('filename').textContent = '';
  $('editor').hidden = true;
}
$('file').onchange = async () => {
  const file = $('file').files[0];
  clearFile();
  notice = '';
  render();
  if (!file) return;
  const token = generation;
  try {
    if (file.size > 1048576) throw Error();
    const content = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if (token !== generation) return;
    if (content.includes('\0')) throw Error();
    source = $('proposal').value = content;
    name = $('filename').textContent = file.name;
    render();
    $('editor').hidden = false;
  } catch { if (token === generation) { notice = 'invalid'; render(); } }
};
$('proposal').oninput = cancelReview;
$('review').onclick = () => {
  if ($('proposal').value === source) { notice = 'unchanged'; render(); return; }
  notice = '';
  pending = $('proposal').value;
  $('before').textContent = source;
  $('after').textContent = pending;
  $('approval').hidden = false;
  render();
  $('deny').focus();
};
$('deny').onclick = () => { cancelReview(); notice = 'rejected'; render(); };
$('allow').onclick = () => {
  if (pending === null) return;
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([pending],{type:'text/plain;charset=utf-8'}));
  link.download = 'edited-' + name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  cancelReview(); notice = 'exported'; render();
};
$('revoke').onclick = () => { clearFile(); notice = 'cleared'; render(); };
$('check').onclick = async () => {
  $('check').disabled = true; tag = ''; releaseStatus = 'checking'; render();
  try {
    const res = await fetch('https://api.github.com/repos/farquer/ps5-ai-agent/releases/latest',{credentials:'omit',signal:AbortSignal.timeout(12000)});
    if (res.status === 404) releaseStatus = 'none';
    else {
      if (!res.ok) throw Error();
      const release = await res.json();
      if (typeof release.tag_name !== 'string' || !release.tag_name) throw Error();
      tag = release.tag_name; releaseStatus = '';
    }
  } catch { releaseStatus = 'failed'; }
  finally { $('check').disabled = false; render(); }
};
loadModel();
render();

const unavailable = ['Cursor','WorkBuddy'];
async function providerRequest(path, extras) {
  const provider = $('provider').value;
  if (unavailable.includes(provider)) throw Error(t('unsupported'));
  const key = $('key').value.trim();
  
  const res = await fetch('/api/' + path,{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({provider,key,model:$('model').value.trim(),...extras})
  });
  if (!res.ok) throw Error((await res.text()).slice(0,120));
  return res.json();
}
$('sync').onclick = async () => {
  const provider = $('provider').value;
  $('sync').disabled = true;
  try {
    const ids = await providerRequest('models',{});
    if (provider !== $('provider').value) return;
    options('catalogList',[['','—'],...ids.map(id=>[id,id])],'');
    $('catalogList').hidden = !ids.length;
    $('notice').textContent = ids.length ? '' : t('empty');
  } catch (err) { $('notice').textContent = err.message; }
  finally { $('sync').disabled = false; }
};
$('catalogList').onchange = () => {
  if (!$('catalogList').value) return;
  $('model').value = $('catalogList').value;
  $('model').oninput();
};
$('generate').onclick = async () => {
  const token = generation;
  const instruction = $('instruction').value.trim();
  if ((!instruction && !$('skill').value) || !$('model').value.trim()) { notice = 'missing'; render(); return; }
  $('generate').disabled = true;
  $('proposal').readOnly = true;
  try {
    const result = await providerRequest('edit',{instruction,content:source,skill:$('skill').value});
    if (token !== generation) return;
    cancelReview();
    $('proposal').value = result.text;
    $('review').click();
  } catch (err) { if (token === generation) $('notice').textContent = err.message; }
  finally { $('generate').disabled = false; $('proposal').readOnly = false; }
};

async function profileAction(action) {
  const provider = $('provider').value;
  const model = $('model').value;
  const payload = {provider};
  if (action === 'save') Object.assign(payload,{model,key:$('key').value.trim()});
  const response = await fetch('/api/profile/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if (!response.ok) throw Error((await response.text()).slice(0,120));
  const profile = await response.json();
  if (provider !== $('provider').value) return;
  $('profileStatus').textContent = t(profile.configured ? 'configured' : 'noProfile');
  if (action !== 'status') $('key').value = '';
  if (profile.model && $('model').value === model) {
    $('model').value = profile.model;
    $('model').oninput();
  }
}
async function refreshProfile() {
  if (['Cursor','WorkBuddy'].includes($('provider').value)) return;
  try { await profileAction('status'); }
  catch (err) { $('profileStatus').textContent = err.message; }
}
for (const [button,action] of [['saveProfile','save'],['removeProfile','remove']]) {
  $(button).onclick = async () => {
    try { await profileAction(action); }
    catch (err) { $('profileStatus').textContent = err.message; }
  };
}

checkStatus();
setInterval(() => { if (!document.hidden) checkStatus(); }, 15000);
