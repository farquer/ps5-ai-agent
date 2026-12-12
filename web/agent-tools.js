'use strict';
(() => {
  const tr = (zh,en) => language() === 'zh' ? zh : en;
  const labels = [];
  const native = () => !!(runtime && runtime.consoleTools);
  function add(parent, tag, id, zh, en) {
    const node = document.createElement(tag);
    if (id) node.id = id;
    if (zh) labels.push([node,zh,en]);
    parent.appendChild(node);
    return node;
  }
  function field(panel, tag, id, zh, en, rows) {
    const label = add(panel,'label');
    label.htmlFor = id;
    const node = add(panel,tag,id);
    if (tag === 'input' && !rows) {
      node.type = 'checkbox';
      label.appendChild(node);
      add(label,'span','',zh,en);
    } else {
      labels.push([label,zh,en]);
      if (tag === 'textarea') node.rows = rows;
      if (tag === 'input') node.type = 'text';
    }
    return node;
  }
  function select(panel, id, zh, en, choices) {
    const menu = field(panel,'select',id,zh,en);
    for (const [value,cn,us] of choices) add(menu,'option','',cn,us).value = value;
    return menu;
  }
  function status(panel,id) {
    const p = add(panel,'p',id);
    p.setAttribute('role','status');
    return p;
  }
  const stale = () => tr('其他设备已更改内容，请重新读取。','Changed on another device. Reload before continuing.');
  const failed = () => tr('未完成，请检查连接、权限和可用空间。','Could not complete. Check connectivity, access and free space.');

  const panel = $('policyPanel');
  add(panel,'h2','','主机文件与模型权限','Console file and model access');
  const policyState = status(panel,'policyState');
  add(panel,'p','','策略适用于所有连接。目录只能缩小已有授权。临时放行也需要逐次确认修改，重启或 30 分钟后自动失效。',
    'Applies to every client. A folder narrows existing permissions. Temporary grants expire after 30 minutes or restart. Each change still requires review.');
  const scope = select(panel,'policyScope','允许的范围','Allowed scope',[
    ['all','所有已授权文件','All authorized files'],['workspace','工作区','Workspace'],
    ['app','已授权应用','Authorized apps'],['fan','风扇配置','Fan configuration']]);
  const directory = field(panel,'input','policyDirectory','相对目录，可留空','Relative folder, optional',1);
  directory.maxLength = 1023;
  const locked = field(panel,'input','policyReadOnly','仅允许读取主机文件','Read-only console files');
  const ai = field(panel,'input','policyAI','允许通过助手向模型发起请求','Allow model requests through the assistant');
  const access = select(panel,'policyAccess','只读时的临时授权','Temporary access while read-only',[
    ['once','一次成功写入','One successful write'],['session','30 分钟会话','30-minute session']]);
  const apply = add(panel,'button','policySave','确认并保存策略','Confirm and save policy');
  const grant = add(panel,'button','policyGrant','临时允许写入','Grant temporary writes');
  const revoke = add(panel,'button','policyRevoke','撤销临时授权','Revoke temporary access');
  const refresh = add(panel,'button','policyRefresh','重新读取','Reload policy');
  const note = status(panel,'policyNotice');
  let state = null, deadline = 0, fetching = 0, busy = false, dirty = false;
  const canRead = (s,p) => !!(state && (state.scope === 'all' || s === state.scope) &&
    (!state.directory || p.startsWith(state.directory+'/')));
  const allowed = () => state && (!state.readOnly || deadline > performance.now());
  const temporary = () => state && state.readOnly && allowed();
  function showPolicy() {
    panel.hidden = !native();
    const local = state && state.local;
    for (const input of [locked,ai,access,scope,directory,apply]) input.disabled = busy || !local;
    directory.disabled = directory.disabled || !['workspace','app'].includes(scope.value);
    access.disabled = access.disabled || !locked.checked;
    grant.hidden = !local || !state.readOnly || !!temporary();
    revoke.hidden = !local || !temporary();
    apply.hidden = !local;
    revoke.disabled = refresh.disabled = busy;
    grant.disabled = busy || dirty;
    policyState.textContent = !state ? tr('策略不可用','Policy unavailable') :
      [local ? tr('本机管理','Local control') : tr('仅主机可更改','Change on console only'),
       state.scope + (state.directory ? '/'+state.directory : ''),
       allowed() ? tr('可审批写入','Writes with approval') : tr('只读','Read-only'),
       temporary() ? (state.access === 'once' ? tr('剩余 1 次','One left') :
         Math.ceil((deadline-performance.now())/60000)+tr(' 分钟',' min')) : '',
       state.allowAI ? '' : tr('模型请求已禁用','Model requests disabled')].filter(Boolean).join(' · ');
  }
  function assignPolicy(data,reset) {
    const invalidate = !data || (state && data.revision !== state.revision);
    const changed = !state || invalidate || data.writable !== state.writable;
    state = data;
    deadline = state ? performance.now()+state.grantSeconds*1000 : 0;
    if (state && (reset || !dirty)) {
      scope.value = state.scope;
      directory.value = state.directory;
      locked.checked = state.readOnly;
      ai.checked = state.allowAI;
      access.value = state.access;
      dirty = false;
    }
    if (invalidate) {
      refreshId++;
      toolMessage = '';
      snapshot = null;
      $('consoleFiles').textContent = '';
      $('readings').textContent = '';
      if (consoleFile || reportMode || $('editor').hidden) clearFile();
      else clearTransfer();
      document.dispatchEvent(new Event('agent-permissions'));
    } else if (changed && consoleFile && !writing) clearFile();
    if (state && !state.allowAI) clearTransfer();
    showPolicy();
    if (changed) render();
  }
  async function loadPolicy(reset) {
    if (!native() || busy || (dirty && !reset)) return;
    const id = ++fetching;
    try {
      const data = await consoleRequest('policy/get');
      if (id === fetching) { assignPolicy(data,reset); note.textContent = ''; }
    } catch (e) { if (id === fetching) assignPolicy(null,false); }
  }
  async function setPolicy(action) {
    if (busy || !state || !state.local) return;
    const body = {approved:true,revision:state.revision};
    if (action === 'set') Object.assign(body,{scope:scope.value,directory:directory.disabled ? '' : directory.value,
      readOnly:locked.checked,allowAI:ai.checked,access:access.value});
    fetching++;
    busy = true;
    showPolicy();
    try {
      assignPolicy(await consoleRequest('policy/'+action,body),true);
      note.textContent = tr('策略已生效。','Policy applied.');
    } catch (e) {
      note.textContent = e.status === 409 ? stale() : e.status === 400 ?
        tr('请填写有效的相对目录。','Enter a valid relative folder.') : failed();
    } finally { busy = false; showPolicy(); }
  }
  panel.addEventListener('input',() => { dirty = true; showPolicy(); });
  panel.addEventListener('change',() => { dirty = true; showPolicy(); });
  apply.onclick = () => setPolicy('set');
  grant.onclick = () => setPolicy('grant');
  revoke.onclick = () => setPolicy('revoke');
  refresh.onclick = () => loadPolicy(true);
  window.AgentPolicy = Object.freeze({
    canRead, canWrite:(s,p) => !!(canRead(s,p) && allowed()),
    async checkAI(skill) {
      if (runtime && runtime.platform === 'Desktop Go') return;
      if (!native() || busy || !state) throw Error(t('policyDenied'));
      const prior = state.revision;
      const current = await consoleRequest('policy/get');
      if (busy || !state || state.revision !== prior) throw Error(t('policyDenied'));
      if (current.revision !== prior || current.writable !== state.writable) {
        assignPolicy(current,false);
        throw Error(t('policyDenied'));
      }
      if (!current.allowAI) throw Error(t('policyDenied'));
      if (skill) {
        if (!window.AgentSkills) throw Error(t('disabledSkill'));
        await window.AgentSkills.refresh();
        if (!window.AgentSkills.active(skill)) throw Error(t('disabledSkill'));
      }
      if (!native() || busy || !state || !state.allowAI || state.revision !== prior)
        throw Error(t('policyDenied'));
    },
    afterWrite() {
      if (!temporary() || state.access !== 'once') return;
      deadline = 0;
      state.writable = false;
      showPolicy();
      setTimeout(() => { render(); loadPolicy(false); },0);
    }
  });
  document.addEventListener('agent-skills',() => {
    const menu = $('skill');
    const id = menu.value;
    const center = window.AgentSkills;
    for (const op of Array.from(menu.options)) {
      if (op.dataset.user) op.remove();
      else if (op.value && op.id !== 'reportOption') op.disabled = center.loaded && !center.active(op.value);
    }
    for (const name of center.ids()) {
      if (!name.startsWith('user-')) continue;
      const op = new Option(name,name);
      op.dataset.user = 'true';
      menu.appendChild(op);
    }
    menu.value = id;
    if (id && menu.value !== id) { menu.value = ''; cancelReview(); }
    renderEditorState();
  });

  const models = $('providerTest');
  add(models,'h2','','模型连接测试','Test model access');
  add(models,'p','','目录测试验证密钥和模型可见性。生成测试只发送一句固定问候，可能产生费用，不会提交文件、记忆或聊天内容。',
    'The catalog check tests credentials and model visibility. Generation sends a fixed greeting only and may incur charges. Files, memory and chats stay private.');
  const checkKey = add(models,'button','testCatalog','测试密钥和目录','Test key and catalog');
  const checkModel = add(models,'button','testModel','确认发送测试请求','Send generation test');
  const health = status(models,'providerHealth');
  let testing = false, healthId = 0;
  const destination = () => [$('provider').value, $('model').value.trim()].filter(Boolean).join(' · ');
  function showModels() {
    models.hidden = !native();
    checkKey.disabled = checkModel.disabled = testing || manual() || unavailable() || (isBuddy() && !wbSignedIn);
    if (manual()) health.textContent = t('manualInfo');
  }
  function reason(e) {
    const msg = String(e.message);
    if (/40[13]|Missing provider or key/.test(msg)) return tr('检查密钥和模型访问权限','Check credentials and model access');
    if (/402/.test(msg)) return tr('检查账户余额','Check account balance');
    if (/429/.test(msg)) return tr('请求受限或配额不足','Rate limited or quota exceeded');
    if (/Incomplete|Invalid provider/.test(msg)) return tr('模型回复格式错误或不完整','Invalid or incomplete provider response');
    if (msg === t('policyDenied') || msg === t('unsupported')) return msg;
    return tr('连接失败，请检查网络和供应商状态','Connection failed. Check network and provider status');
  }
  async function probe(generate) {
    if (testing) return;
    const token = ++healthId, model = $('model').value.trim(), label = destination();
    if (generate && !model) { health.textContent = t('missing'); return; }
    testing = true;
    showModels();
    health.textContent = t('checking');
    const start = performance.now();
    let result;
    try {
      if (generate) {
        const answer = await providerRequest('edit',{mode:'chat',instruction:'Reply with OK.',content:''});
        if (!answer.text || !answer.text.trim()) throw Error('Incomplete');
        result = tr('模型已回复','Model responded');
      } else {
        const ids = await providerRequest('models',{});
        result = !ids.length ? t('empty') : model && ids.includes(model) ? tr('密钥可用，目录包含所选模型','Key accepted, model listed') :
          model ? tr('密钥可用，目录未列出此模型，可单独测试生成','Key accepted, model unlisted. Try generation separately') :
          tr('目录可用','Catalog available');
      }
    } catch (e) { result = reason(e); }
    finally {
      testing = false;
      if (token === healthId && label === destination())
        health.textContent = label+' · '+result+' · '+Math.round(performance.now()-start)+' ms';
      else health.textContent = '';
      showModels();
    }
  }
  for (const id of ['provider','model','key','catalogList','saveProfile','removeProfile']) {
    $(id).addEventListener(id.endsWith('Profile') ? 'click' : id === 'provider' || id === 'catalogList' ? 'change' : 'input',
      () => { healthId++; health.textContent = ''; showModels(); });
  }
  checkKey.onclick = () => probe(false);
  checkModel.onclick = () => probe(true);

  const chat = add($('memory'),'article');
  const recipient = add(chat,'h2','chatRecipient');
  add(chat,'p','','只有点击发送才会请求上方模型。对话不会自动操作文件或更改主机设置。',
    'Send submits to the model above. This chat cannot change files or console settings.');
  const transcript = add(chat,'div','chatTranscript');
  transcript.setAttribute('role','log');
  const message = field(chat,'textarea','chatMessage','输入问题','Your message',3);
  message.maxLength = 4096;
  const include = field(chat,'input','chatContext','本次附带项目说明、偏好与最近 12 轮对话','Include project, preferences and up to 12 recent turns with this request');
  const send = add(chat,'button','chatSend','发送','Send');
  send.className = 'primary';
  const forget = add(chat,'button','chatForget','清空对话','Clear conversation');
  const response = status(chat,'chatStatus');
  const notes = add($('memory'),'article');
  add(notes,'h2','','共享记忆','Shared memory');
  add(notes,'p','','默认不保存对话。保存的项目、偏好和对话保存在主机上，所有能访问本服务的设备都能读取和修改。请勿填写密钥或隐私信息。关闭记录并保存会清除已保存对话。',
    'Chat storage is off by default. All clients with access can read and edit saved notes and chats on this console. Keep secrets out. Saving with history off removes saved turns.');
  const project = field(notes,'textarea','memoryProject','项目说明','Project context',3);
  const prefs = field(notes,'textarea','memoryPreferences','回答偏好','Response preferences',2);
  project.maxLength = 4096;
  prefs.maxLength = 2048;
  const remember = field(notes,'input','memoryRemember','保存最近 12 轮对话（总计最多 128 KiB）','Save up to 12 recent turns (128 KiB total)');
  const commit = add(notes,'button','memorySave','保存共享记忆','Save shared memory');
  const reload = add(notes,'button','memoryReload','重新读取','Reload memory');
  const clear = add(notes,'button','memoryClear','清除全部记忆','Erase all memory');
  const erase = add(notes,'button','memoryConfirm','确认清除','Confirm erase');
  const cancel = add(notes,'button','memoryCancel','取消','Cancel');
  const result = status(notes,'memoryStatus');
  let loaded = null, turns = [], working = false;
  function confirmErase(open) {
    clear.hidden = forget.hidden = open;
    erase.hidden = cancel.hidden = !open;
  }
  confirmErase(false);
  function showChat() {
    recipient.textContent = destination();
    for (const node of [send,forget,clear,commit,erase,cancel,message,include,project,prefs,remember])
      node.disabled = working || !loaded;
    reload.disabled = working;
    send.disabled = send.disabled || manual() || unavailable() || (isBuddy() && !wbSignedIn);
    if (manual()) response.textContent = t('manualInfo');
    else if (response.textContent === t('manualInfo')) response.textContent = '';
  }
  function draw() {
    transcript.textContent = '';
    for (const turn of turns) {
      const row = add(transcript,'div');
      add(row,'strong').textContent = tr('你','You');
      add(row,'pre').textContent = turn.user;
      add(row,'strong').textContent = 'AI';
      add(row,'pre').textContent = turn.assistant;
    }
    transcript.scrollTop = transcript.scrollHeight;
  }
  async function changeMemory(action,body) {
    const row = await consoleRequest('memory/'+action,Object.assign({approved:true,revision:loaded.revision},body));
    loaded = row;
    result.textContent = tr('已保存到主机。','Saved on this console.');
  }
  function memoryError(e) {
    result.textContent = e.status === 409 ? stale() : [413,422].includes(e.status) ?
      tr('未保存。请缩短内容并移除密钥。','Not saved. Shorten the text and remove credentials.') : failed();
  }
  async function notebook(action) {
    if (working || !native()) return;
    working = true;
    confirmErase(false);
    showChat();
    result.textContent = response.textContent = '';
    try {
      if (action === 'get') loaded = await consoleRequest('memory/get');
      if (action === 'clear') await changeMemory('clear');
      if (action === 'forget') {
        if (loaded.remember) await changeMemory('save',Object.assign({},loaded,{turns:[]}));
        turns = [];
      } else {
        if (action === 'save') {
          await changeMemory('save',{project:project.value,preferences:prefs.value,
            remember:remember.checked,turns:remember.checked && loaded.remember ? loaded.turns : []});
        }
        project.value = loaded.project;
        prefs.value = loaded.preferences;
        remember.checked = loaded.remember;
        if (action !== 'save') { turns = loaded.turns; message.value = ''; }
      }
      draw();
      include.checked = false;
    } catch (e) { memoryError(e); }
    finally { working = false; showChat(); }
  }
  send.onclick = async () => {
    const user = message.value.trim();
    if (!user || !$('model').value.trim()) { response.textContent = t('missing'); return; }
    if (!loaded || working) return;
    const content = include.checked ? JSON.stringify({project:project.value,preferences:prefs.value,turns}) : '';
    include.checked = false;
    working = true;
    showChat();
    response.textContent = t('generating');
    const dest = destination();
    try {
      const answer = await providerRequest('edit',{mode:'chat',instruction:user,content});
      if (!answer.text || !answer.text.trim()) throw Error('Incomplete');
      turns = turns.concat({user,assistant:answer.text}).slice(-12);
      draw();
      message.value = '';
      response.textContent = dest;
      if (loaded.remember && remember.checked) {
        try {
          const history = loaded.turns.concat({user,assistant:answer.text}).slice(-12);
          const row = Object.assign({},loaded,{turns:history});
          while (history.length > 1 && new Blob([JSON.stringify(row)]).size > 130000) history.shift();
          await changeMemory('save',row);
        }
        catch (e) { memoryError(e); }
      }
    } catch (e) { response.textContent = reason(e); }
    finally { working = false; showChat(); }
  };
  commit.onclick = () => notebook('save');
  reload.onclick = () => notebook('get');
  clear.onclick = () => confirmErase(true);
  cancel.onclick = () => confirmErase(false);
  erase.onclick = () => notebook('clear');
  forget.onclick = () => notebook('forget');
  function update() {
    for (const [node,zh,en] of labels) node.textContent = tr(zh,en);
    showPolicy();
    showChat();
    showModels();
    if (page === 'memory' && native() && !loaded && !working) notebook('get');
  }
  function connected() {
    update();
    if (native()) loadPolicy(false);
    else if (state) { fetching++; assignPolicy(null,false); }
  }
  document.addEventListener('agent-status',connected);
  document.addEventListener('agent-render',update);
  connected();
})();
