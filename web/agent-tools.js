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
  const agentAccess = select(panel,'policyAgent','AI 主机操作','AI console actions',[
    ['ask','写入前询问','Ask before changes'],['off','禁止','Disabled'],['read','只读','Read only'],['write','允许直接修改','Allow direct changes']]);
  add(panel,'p','','仅在可信局域网使用。同网段的设备都可以读取主机数据，向模型发送数据，并在自己的页面确认写入或待机。「允许直接修改」会跳过写入确认。',
    'Use a trusted network. Subnet clients can read console data, share it with models and approve writes or rest mode on their own device. Direct changes skip confirmation.');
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
    for (const input of [locked,ai,access,apply,agentAccess]) input.disabled = busy || !local;
    access.disabled = access.disabled || !locked.checked;
    grant.hidden = !local || !state.readOnly || !!temporary();
    revoke.hidden = !local || !temporary();
    apply.hidden = !local;
    revoke.disabled = refresh.disabled = busy;
    grant.disabled = busy || dirty;
    policyState.textContent = !state ? tr('策略不可用','Policy unavailable') :
      [local ? tr('本机管理','Local control') : tr('仅主机可更改','Change on console only'),
       state.scope + (state.directory ? '/'+state.directory : ''),
       !state.allowAI || state.agentAccess === 'off' ? tr('PS5 操作已关闭','PS5 actions off') :
       allowed() && state.agentAccess !== 'read' ? state.agentAccess === 'write' ? tr('AI 可直接修改','Direct AI changes') :
         tr('写入前询问','Ask before changes') : tr('只读','Read-only'),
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
      agentAccess.value = state.agentAccess || 'off';
      locked.checked = state.readOnly;
      ai.checked = state.allowAI;
      access.value = state.access;
      dirty = false;
    }
    if (invalidate) {
      refreshId++;
      toolMessage = '';
      snapshot = null;
      $('readings').textContent = '';
      clearFile();
      document.dispatchEvent(new Event('agent-permissions'));
    }
    showPolicy();
    showChat();
    if (changed) render();
  }
  function policyError(e) {
    const stage = ['directory','open','metadata','read','format'].includes(e.stage) ? ' · '+e.stage : '';
    return t(e.status === 503 ? 'policyStorage' : e.status === 403 ? 'policyOrigin' : 'policyOffline')+stage;
  }
  async function loadPolicy(reset) {
    if (!native() || busy || (dirty && !reset)) return;
    const id = ++fetching;
    try {
      const data = await consoleRequest('policy/get');
      if (id === fetching) { assignPolicy(data,reset); note.textContent = ''; }
    } catch (e) {
      if (id === fetching) { assignPolicy(null,false); note.textContent = policyError(e); }
    }
  }
  async function setPolicy(action) {
    if (busy || !state || !state.local) return;
    const body = {approved:true,revision:state.revision};
    if (action === 'set') Object.assign(body,{scope:state.scope,directory:state.directory,
      readOnly:locked.checked,allowAI:ai.checked,agentAccess:agentAccess.value,access:access.value});
    fetching++;
    busy = true;
    showPolicy();
    try {
      assignPolicy(await consoleRequest('policy/'+action,body),true);
      note.textContent = tr('策略已生效。','Policy applied.');
    } catch (e) {
      note.textContent = e.status === 409 ? stale() : e.status === 400 ?
        tr('设置无效，请重新读取策略。','Invalid settings. Reload the policy.') : failed();
    } finally { busy = false; showPolicy(); }
  }
  panel.addEventListener('input',() => { dirty = true; showPolicy(); });
  panel.addEventListener('change',() => { dirty = true; showPolicy(); });
  apply.onclick = () => setPolicy('set');
  grant.onclick = () => setPolicy('grant');
  revoke.onclick = () => setPolicy('revoke');
  refresh.onclick = () => loadPolicy(true);
  window.AgentPolicy = Object.freeze({
    ready:() => !!state, canRead, canWrite:(s,p) => !!(canRead(s,p) && allowed()),
    async checkAI(skill,catalog = false) {
      if (!runtime) await checkStatus();
      if (runtime && runtime.platform === 'Desktop Go') return;
      if (!native()) throw Error(t('policyOffline'));
      if (busy) throw Error(t('policyChanged'));
      // Always fetch a fresh decision, including after a failed initial load.
      // A catalog contains no document or draft from a previous grant.
      const prior = state;
      const id = ++fetching;
      let current;
      try {
        current = await consoleRequest('policy/get');
        if (!current || typeof current.allowAI !== 'boolean' || !Number.isInteger(current.revision)) throw Error();
      } catch (e) {
        if (id === fetching) { assignPolicy(null,false); note.textContent = policyError(e); }
        throw Error(policyError(e));
      }
      if (busy || !native() || (state !== prior && (!state || state.revision !== current.revision)))
        throw Error(t('policyChanged'));
      const changed = prior && (current.revision !== prior.revision || current.writable !== prior.writable);
      if (!state || changed) assignPolicy(current,false);
      if (id === fetching) note.textContent = '';
      if (!current.allowAI) throw Error(t('policyDenied'));
      if (changed && !catalog) throw Error(t('policyChanged'));
      if (skill) {
        if (!window.AgentSkills) throw Error(t('disabledSkill'));
        await window.AgentSkills.refresh();
        if (!window.AgentSkills.active(skill)) throw Error(t('disabledSkill'));
      }
      if (!native() || busy || !state || !state.allowAI || state.revision !== current.revision)
        throw Error(t('policyChanged'));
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
    checkKey.disabled = checkModel.disabled = testing || unavailable() || (isBuddy() && !wbSignedIn);
  }
  function reason(e) {
    const msg = String(e.message);
    if (['disabledSkill','policyDenied','policyOffline','policyStorage','policyOrigin','policyChanged','profileStorage','catalogUnavailable']
        .some(key => msg.startsWith(t(key)))) return msg;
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
  for (const id of ['provider','model','key','saveProfile','removeProfile']) {
    $(id).addEventListener(id.endsWith('Profile') ? 'click' : id === 'provider' ? 'change' : 'input',
      () => { healthId++; health.textContent = ''; showModels(); });
  }
  checkKey.onclick = () => probe(false);
  checkModel.onclick = () => probe(true);

  const chat = add($('memory'),'div','chatWindow');
  const bar = add(chat,'div','chatBar');
  add(bar,'h2','','对话','Chat');
  const forget = add(bar,'button','chatForget','清空对话','Clear chat');
  const notebookToggle = add(bar,'button','memoryToggle','共享记忆','Shared memory');
  notebookToggle.setAttribute('aria-controls','memoryPanel');
  const transcript = add(chat,'div','chatTranscript');
  transcript.setAttribute('role','log');
  transcript.tabIndex = 0;
  const response = status(chat,'chatStatus');
  const undo = add(chat,'button','chatUndo','撤销上次 AI 修改','Undo last AI change');
  const picture = add(chat,'div','screenAttachment');
  picture.hidden = true;
  const preview = add(picture,'img','screenPreview');
  const previewNote = add(picture,'span');
  const dismiss = add(picture,'button','screenRemove','取消','Cancel');
  const approval = add(chat,'div','chatApproval');
  approval.hidden = true;
  approval.setAttribute('role','group');
  approval.setAttribute('aria-labelledby','approvalTitle');
  add(approval,'strong','approvalTitle','允许这次操作吗？','Allow this change?');
  const description = add(approval,'pre','approvalDescription');
  description.tabIndex = 0;
  const decline = add(approval,'button','chatDecline','取消','Cancel');
  const accept = add(approval,'button','chatApprove','允许一次','Allow once');
  accept.className = 'primary';
  let pending = null;
  function finishApproval(ok) {
    const done = pending;
    pending = null;
    approval.hidden = true;
    description.textContent = '';
    if (done) done(ok);
  }
  approval.addEventListener('keydown',event => {
    if (pending && (event.key === 'Escape' || event.keyCode === 27)) {
      event.preventDefault();
      finishApproval(false);
    }
  });
  decline.onclick = () => finishApproval(false);
  accept.onclick = () => finishApproval(true);
  function authorize(text) {
    if (state.agentAccess === 'write') return true;
    if (state.agentAccess !== 'ask' || pending) return false;
    response.textContent = '';
    description.textContent = text;
    approval.hidden = false;
    description.scrollTop = 0;
    decline.focus();
    return new Promise(resolve => { pending = resolve; });
  }
  const composer = add(chat,'div','composer');
  const message = add(composer,'textarea','chatMessage');
  message.rows = 2;
  message.maxLength = 4096;
  const actions = add(composer,'div','chatActions');
  const screenButton = add(actions,'button','chatScreen');
  const files = window.ChatFiles.install({
    chat,bar,composer,actions,message,tr,policy:()=>state,writable:()=>agentWritable(),
    ready:()=>!!loaded && !working && !ticket && !attachment && agentEnabled(),
    refresh:showChat,restore:target=>runAction(true,'',target)
  });
  const recipient = add(actions,'button','chatRecipient');
  recipient.onclick = () => document.querySelector('nav [data-page="models"]').click();
  const send = add(actions,'button','chatSend','发送','Send');
  send.className = 'primary';
  const options = add(chat,'div','chatOptions');
  const include = field(options,'input','chatContext','附带上下文','Include context');
  const info = add(options,'details','chatHelp');
  const badge = add(info,'summary');
  const agentInfo = status(info,'chatAgentInfo');
  add(info,'p','','发送会自动识别主机操作。只读免确认，写入前备份。操作可能向模型发送主机读数、候选路径和目标文件。勾选上下文会附带项目、偏好和最近的普通对话。',
    'Send detects console actions. Reads need no prompt. Writes are backed up. Models may receive readings, paths and a file. Optional context includes project notes, preferences and recent chats.');
  const notes = add($('memory'),'article','memoryPanel');
  notes.hidden = true;
  notebookToggle.setAttribute('aria-expanded','false');
  notebookToggle.onclick = () => {
    notes.hidden = !notes.hidden;
    notebookToggle.setAttribute('aria-expanded',String(!notes.hidden));
    chat.classList.toggle('show-notes',!notes.hidden);
    if (notes.hidden) transcript.scrollTop = transcript.scrollHeight;
  };
  message.onkeydown = e => {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229 ||
        (!e.ctrlKey && !e.metaKey && (playStationBrowser || navigator.maxTouchPoints))) return;
    e.preventDefault();
    if (!attachment) send.click();
  };
  message.oninput = () => {
    updateSend();
    message.style.height = 'auto';
    message.style.height = Math.min(message.scrollHeight,144)+'px';
  };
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
  let attachment = null, ticket = null, captureId = 0;
  let loaded = null, turns = [], working = false, undoTarget = null, session = 0;
  const agentEnabled = () => state && state.allowAI && ['ask','read','write'].includes(state.agentAccess);
  const agentWritable = () => agentEnabled() && state.agentAccess !== 'read' && allowed();
  // Retry only the exact cancellation. Never retain the image, prompt or API key.
  const cancelStatus=status(document.body,'captureCancelStatus');
  const cancellations=new Map(), cancelUrl='/api/console/device/cancel';
  cancelStatus.hidden=true;
  function showCancellations() {
    cancelStatus.hidden=![...cancellations.values()].some(row=>row.failed);
    cancelStatus.textContent=cancelStatus.hidden ? '' : tr(
      '截图已在本页移除，PS5 尚未确认取消。请保持本页打开，重连后会自动重试。',
      'Removed here. PS5 cancellation is unconfirmed. Keep this page open to retry on reconnect.');
  }
  function beacon(body) {
    try {
      if (navigator.sendBeacon && navigator.sendBeacon(cancelUrl,new Blob([body],{type:'application/json'}))) return;
    } catch(e) {}
    fetch(cancelUrl,{method:'POST',headers:{'Content-Type':'application/json'},body,keepalive:true}).catch(()=>{});
  }
  async function retryCancel(row) {
    if (row.busy || cancellations.get(row.key)!==row) return;
    clearTimeout(row.timer);
    row.busy=true;
    try {
      const res=await getWithTimeout(cancelUrl,{method:'POST',headers:{'Content-Type':'application/json'},body:row.body},3500);
      if (!res.ok && res.status!==409) throw Error('Unconfirmed');
      cancellations.delete(row.key);
    } catch(e) {
      row.failed=true;
      row.timer=setTimeout(()=>retryCancel(row),row.delay);
      row.delay=Math.min(row.delay*2,15000);
    } finally {
      row.busy=false;
      showCancellations();
    }
  }
  function cancelCapture(item,leaving=false) {
    if (!item || (!item.proof && !item.ticket)) return;
    const {provider,model,policyRevision,proof,ticket}=item;
    const key=proof || ticket, body=JSON.stringify({provider,model,policyRevision,proof,ticket});
    if (cancellations.has(key)) return;
    const row={key,body,delay:1000,failed:leaving};
    cancellations.set(key,row);
    // A queued beacon is not confirmation. On a cached page, retain only
    // the cancellation parameters and confirm revocation on pageshow.
    if (leaving) { beacon(body); showCancellations(); }
    else retryCancel(row);
  }
  for (const event of ['online','focus','pageshow'])
    window.addEventListener(event,()=>cancellations.forEach(retryCancel));
  function discardScreen(leaving=false,retired=false) {
    ++captureId;
    if (!retired) cancelCapture(attachment || ticket,leaving);
    ticket = attachment = null;
    preview.removeAttribute('src');
    picture.hidden = true;
  }
  window.addEventListener('pagehide',()=>{
    cancellations.forEach(row=>beacon(row.body));
    if (ticket || attachment) {
      discardScreen(true);
      showChat();
    }
  });
  let checking=false;
  async function checkScreen() {
    const item=attachment;
    if (!item || working || checking || document.hidden) return;
    checking=true;
    try {
      const {proof,provider,model,policyRevision}=item;
      await consoleRequest('device/check',{proof,provider,model,policyRevision});
    } catch(e) {
      if (!working && item===attachment) {
        discardScreen();
        response.textContent=screenError(e);
        showChat();
      }
    } finally { checking=false; }
  }
  setInterval(checkScreen,2000);
  document.addEventListener('visibilitychange',checkScreen);
  function invalidate(event) {
    // A model change should not lose an unsent selection. Only local references
    // survive. Read the contents and check the live policy on the next Send.
    if (!event || event.type==='agent-permissions' || working) files.reset();
    else files.hide();
    finishApproval(false);
    session++;
    undoTarget = null;
    discardScreen();
  }
  document.addEventListener('agent-permissions',invalidate);
  for (const id of ['provider','model','key','saveProfile','removeProfile'])
    $(id).addEventListener(id.endsWith('Profile') ? 'click' : id === 'provider' ? 'change' : 'input',invalidate);

  function confirmErase(open) {
    clear.hidden = forget.hidden = open;
    erase.hidden = cancel.hidden = !open;
  }
  confirmErase(false);
  function updateSend() {
    const local = (!files.selected().length && ['version','status','standby'].includes(window.ChatAgent.intent(message.value))) ||
      window.ChatFiles.search(message.value)!==null;
    const noProvider = unavailable() || (isBuddy() && !wbSignedIn);
    send.disabled = working || !loaded || !!ticket || (noProvider && (!local || !!attachment));
  }
  function showChat() {
    recipient.textContent = ($('model').value || tr('选择模型','Choose model'))+' ▾';
    recipient.title = destination();
    recipient.disabled = working || !!ticket;
    screenButton.textContent = tr('截图','Image');
    screenButton.title = tr('附上 PS5 屏幕截图','Attach a PS5 screenshot');
    screenButton.setAttribute('aria-label',screenButton.title);
    preview.alt = tr('新截图预览','New screenshot preview');
    const hasFiles = files.selected().length>0;
    files.render(working || !loaded || !!ticket || !!attachment || !agentEnabled());
    screenButton.disabled = working || !!ticket || !!attachment || hasFiles;
    send.textContent = attachment ? tr('发送截图','Send image') : tr('发送','Send');
    message.placeholder = hasFiles ? tr('想了解或修改什么？','Ask about these files…') :
      tr('发消息，或说「帮我找配置文件」','Message or ask “Find config files”');
    message.setAttribute('aria-label',message.placeholder);
    transcript.setAttribute('aria-label',tr('对话记录','Conversation'));
    if (transcript.firstChild && !turns.length && transcript.lang !== language()) draw();
    if (!message.value) message.style.height = '';
    for (const node of [send,forget,clear,commit,erase,cancel,message,include,project,prefs,remember])
      node.disabled = working || !loaded;
    // Opening notes hides the approval controls, so keep them accessible while a turn runs.
    notebookToggle.disabled = working;
    reload.disabled = working;
    updateSend();
    dismiss.disabled = working;
    if (ticket || attachment || hasFiles) { include.disabled = true; include.checked = false; }
    undo.hidden = !undoTarget;
    undo.disabled = working || !agentWritable() || !!ticket || !!attachment;
    badge.textContent = !agentEnabled() ? tr('PS5 操作已关闭','PS5 actions off') :
      agentWritable() && state.agentAccess === 'ask' ? tr('写入前询问','Ask before changes') :
      agentWritable() ? tr('PS5 可直接修改','PS5 direct changes') : tr('PS5 只读','PS5 read only');
    agentInfo.textContent = !agentEnabled() ?
      tr('请在 PS5 本机「设置 → AI 主机操作」开启。','Enable AI console actions in Settings on the PS5.') :
      agentWritable() ? tr('更改写入策略请前往「设置」。','Manage changes in Settings.') :
      tr('当前仅允许读取。','Currently read only.');
  }
  function draw(pendingUser) {
    transcript.textContent = '';
    transcript.lang = language();
    if (!turns.length && !pendingUser) {
      const empty = add(transcript,'div','chatEmpty');
      add(empty,'strong').textContent = tr('今天想做什么？','What would you like to do?');
      for (const text of [tr('检查系统版本','Check system version'),
                          tr('查看主机状态','Show console status'),tr('帮我找配置文件','Find config files')]) {
        const suggestion = add(empty,'button');
        suggestion.textContent = text;
        suggestion.onclick = () => { if (!working) { message.value = text; updateSend(); message.focus(); } };
      }
    }
    function bubble(text) {
      const item = add(transcript,'pre');
      item.className = 'chat-user';
      item.textContent = text;
    }
    for (const turn of turns) {
      bubble(turn.user);
      const row = add(transcript,'div');
      row.className = 'chat-reply';
      add(row,'strong').textContent = turn.operation ? tr('PS5 操作','PS5 action') : 'PS5 AI Agent';
      add(row,'pre').textContent = turn.assistant;
      if (turn.file) {
        const history=add(row,'button');
        history.className='chat-history';
        history.textContent=tr('查看历史与回滚','History and rollback');
        history.onclick=()=>files.versions(turn.file);
      }
    }
    if (pendingUser) bubble(pendingUser);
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
        invalidate();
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
  async function runAction(restore,tool = '',version = null) {
    if (working || !agentEnabled() || !loaded) return;
    const selected=restore ? [] : files.selected();
    const user = message.value.trim() || (selected.length ? tr('请分析所选文件。','Review the selected files.') : '');
    const restoring=version || undoTarget;
    const prompt=restore ? (version ? tr('恢复历史版本','Restore a backup') : undo.textContent) :
      selected.length ? selected.map(window.ChatFiles.displayName).join(' · ')+'\n'+user : user;
    if (selected.length && !$('model').value.trim()) {
      response.textContent=tr('请点「选择模型」，附件会保留。','Choose a model. Your selection will stay attached.');
      return;
    }
    if (!restore && !selected.length && window.ChatAgent.intent(user) === 'capture') return armScreen();
    if (restore ? !restoring : (!user || (!$('model').value.trim() && !window.ChatAgent.intent(user)))) {
      response.textContent = t('missing'); return;
    }
    const token = ++session, dest = destination(), rev = state.revision;
    const valid = () => token === session && page === 'memory' && agentEnabled() && state.revision === rev &&
      !busy && destination() === dest;
    working = true;
    include.checked = false;
    showChat();
    try {
      draw(prompt);
      const answer = await window.ChatAgent.run({user,restore:restore ? restoring : null,rev,valid,tr,selected,skill:files.skill(),
        tool,authorize,writable:agentWritable,progress:text => { response.textContent = text; }});
      if (answer.picker) {
        draw();
        working=false;
        response.textContent='';
        if (valid()) await files.browse(answer.query);
        return;
      }
      if (answer.capture) {
        draw();
        working = false;
        return armScreen();
      }
      if (answer.changed) undoTarget = answer.undo || null;
      if (selected.length) files.reset();
      turns = turns.concat({operation:true,user:prompt,assistant:answer.text,
        file:answer.changed ? answer.undo || restoring : null}).slice(-12);
      draw();
      if (!restore) message.value = '';
      response.textContent = '';
    } catch (e) {
      draw();
      response.textContent = e.agentMessage || (e.status === 409 ?
        tr('权限或文件已更改，请刷新后核对。','Permissions or file changed. Reload and verify.') : e.status === 403 ?
        tr('权限不足或文件可能含凭据。','Access denied or file may contain credentials.') :
        e.status === 422 ? t('configInvalid') : e.status === 503 ? t('backupError') : e.status ? failed() : reason(e));
    } finally { working = false; showChat(); }
  }
  function screenError(e) {
    if (e.status === 415) return tr('不允许发送图片。模型不支持图片或无法确认其视觉能力。','Image blocked. This model has no verified image support.');
    if (e.status === 413) return tr('截图超过 4 MiB，请使用 JPEG。','Screenshot exceeds 4 MiB. Use JPEG.');
    if (e.status === 409) return tr('截图请求已失效，请重新截图。','Capture expired. Take a new screenshot.');
    if (e.status === 412) return tr('账号检查中断或无法确认前台用户，截图已取消。请重新截图。','Account check interrupted or user unavailable. Take a new screenshot.');
    if (e.status === 423) return tr('正在处理其他截图，请稍后重试。','Another capture is active. Retry shortly.');
    if (e.status === 422) return tr('多张截图时间相同，请重新截图。','Several images have the same time. Take a new screenshot.');
    if (e.status === 507) return tr('相册扫描未完成，未选择图片。','Gallery scan incomplete. No image selected.');
    if (e.status === 403) return tr('截图请求已失效，请检查授权后重试。','Capture expired. Check permissions and retry.');
    return tr('无法读取新截图，请检查主机相册与网络。','Cannot read a fresh capture. Check gallery access and connection.');
  }
  async function armScreen(incoming) {
    if (working || ticket || attachment || files.selected().length || files.active()) return;
    if (!agentEnabled()) { response.textContent = agentInfo.textContent; return; }
    if (!$('model').value || isBuddy()) { response.textContent = screenError({status:415}); return; }
    const id = ++captureId;
    const args = {policyRevision:state.revision,provider:$('provider').value,model:$('model').value};
    ticket = args;
    include.checked = false;
    picture.hidden = false;
    preview.hidden = true;
    response.textContent = '';
    previewNote.textContent = tr('正在检查模型…','Checking model…');
    showChat();
    try {
      if (incoming) {
        await attachPreview(incoming,id,args);
        return;
      }
      const auth = await consoleRequest('device/capture',{...args,approved:true});
      if (id !== captureId) { cancelCapture({...args,ticket:auth.ticket}); return; }
      ticket = {...args,ticket:auth.ticket};
      previewNote.textContent = tr('请在 45 秒内长按手柄 Create 键截取当前画面。仅预览，不自动发送。',
        'Hold Create within 45 seconds to take a screenshot. Preview only until you send.');
      // Poll to the service deadline. Shorten the final interval so a new
      // screenshot in the last few seconds still gets a chance to arrive.
      const deadline=performance.now()+(auth.timeoutMs || 45000);
      while (performance.now()<deadline) {
        const remaining=deadline-performance.now();
        await new Promise(resolve => setTimeout(resolve,Math.min(1500,Math.max(100,remaining-500))));
        if (id !== captureId) return;
        const result = await consoleRequest('device/preview',ticket);
        if (id !== captureId) { cancelCapture({...args,proof:result.proof}); return; }
        if (!result.data) continue;
        await attachPreview(result,id,args);
        return;
      }
      throw {status:409};
    } catch (e) {
      if (id !== captureId) return;
      response.textContent = e.status === 415 && ticket.ticket ?
        tr('无法解析 HDR 截图，请改用 JPEG 或 PNG。','Unsupported HDR capture. Use JPEG or PNG.') : screenError(e);
      discardScreen();
      showChat();
    }
  }
  async function attachPreview(result,id,args) {
    if (!result.proof) throw {status:409};
    ticket={...args,proof:result.proof};
    const image = 'data:'+result.mime+';base64,'+result.data;
    preview.src = image;
    if (preview.decode) await preview.decode();
    if (id !== captureId) return;
    await consoleRequest('device/check',ticket);
    if (id !== captureId) return;
    attachment = {...args,image,proof:result.proof};
    ticket = null;
    preview.hidden = false;
    previewNote.textContent = tr('确认只发送这张截图和本次问题给 ','Send only this image and question to ')+destination()+'?';
    showChat();
  }
  screenButton.onclick = () => armScreen();
  dismiss.onclick = () => { discardScreen(); showChat(); };
  undo.onclick = () => runAction(true);
  send.onclick = async () => {
    if (working || !loaded || ticket || files.active()) return;
    const query = !attachment ? window.ChatFiles.search(message.value) : null;
    if (query!==null) {
      if (!agentEnabled()) { response.textContent=agentInfo.textContent; return; }
      response.textContent=message.value='';
      return files.browse(query);
    }
    if (files.selected().length) return runAction(false);
    const shot = attachment;
    const routing = !shot && agentEnabled();
    const sentAt = session, recipientAtSend = destination();
    const user = message.value.trim() || (shot ? tr('请解读这张 PS5 截图。','Explain this PS5 screenshot.') : '');
    if (!shot && window.ChatAgent.intent(user)) {
      if (!agentEnabled()) { response.textContent = agentInfo.textContent; return; }
      return runAction(false);
    }
    if (!user || !$('model').value.trim()) { response.textContent = t('missing'); return; }
    if (!loaded || working) return;
    const content = include.checked ? JSON.stringify({project:project.value,preferences:prefs.value,turns:turns.filter(turn => !turn.operation)}) : '';
    include.checked = false;
    working = true;
    showChat();
    response.textContent = t('generating');
    draw(user);
    try {
      const valid = () => attachment === shot && page === 'memory' && agentEnabled() &&
        state.revision === shot.policyRevision && $('provider').value === shot.provider && $('model').value === shot.model;
      const answer = shot ? await providerRequest('edit',{mode:'chat',instruction:user,content:'',
        policyRevision:shot.policyRevision,proof:shot.proof,image:shot.image,approved:true},valid) :
        await providerRequest('edit',{mode:routing ? 'route' : 'chat',instruction:user,content});
      if (routing) {
        const tool = window.ChatAgent.route(answer.text || '');
        if (tool) {
          draw();
          if (page !== 'memory' || sentAt !== session || !agentEnabled() ||
              recipientAtSend !== destination() || user !== message.value.trim()) {
            response.textContent = t('policyChanged'); return;
          }
          working = false;
          return await (tool === 'capture' ? armScreen() : runAction(false,tool));
        }
      }
      if (shot && !valid()) { draw(); response.textContent = t('policyChanged'); return; }
      if (!answer.text || !answer.text.trim()) throw Error('Incomplete');
      if (shot) discardScreen(false,true);
      turns = turns.concat({operation:!!shot,user:shot ? '▣ '+user : user,assistant:answer.text}).slice(-12);
      draw();
      message.value = '';
      response.textContent = '';
      if (!shot && loaded.remember && remember.checked) {
        try {
          const history = loaded.turns.concat({user,assistant:answer.text}).slice(-12);
          const row = Object.assign({},loaded,{turns:history});
          while (history.length > 1 && new Blob([JSON.stringify(row)]).size > 130000) history.shift();
          await changeMemory('save',row);
        }
        catch (e) { memoryError(e); }
      }
    } catch (e) {
      if (shot && shot===attachment) discardScreen();
      draw();
      response.textContent = shot && [409,412].includes(e.status) ? screenError(e) : reason(e);
    }
    finally { working = false; showChat(); }
  };
  commit.onclick = () => notebook('save');
  reload.onclick = () => notebook('get');
  clear.onclick = () => confirmErase(true);
  cancel.onclick = () => confirmErase(false);
  erase.onclick = () => notebook('clear');
  forget.onclick = () => notebook('forget');
  document.addEventListener('agent-model',showChat);
  $('model').addEventListener('change',invalidate);
  function update() {
    showCancellations();
    document.body.classList.toggle('chat-page',page === 'memory' && !quickOrigin);
    for (const [node,zh,en] of labels) node.textContent = tr(zh,en);
    if (page !== 'memory' && files.active()) files.hide();
    if (page !== 'memory' && working) { session++; finishApproval(false); }
    if (page !== 'memory' && (ticket || attachment)) discardScreen();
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
  window.installQuickChat({tr,native,add,field,select,status,bar,message,response,agentEnabled,
    ready:() => loaded && !working, busy:()=>working && !!loaded, blocked:() => working || pending || ticket || attachment || files.active() || files.selected().length,
    policy:() => state, armScreen, discard:() => { files.reset(); discardScreen(); showChat(); }});
  document.addEventListener('agent-status',connected);
  document.addEventListener('agent-render',update);
  connected();
})();
