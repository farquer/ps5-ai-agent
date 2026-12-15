'use strict';
window.installQuickChat = function({tr,native,add,field,select,status,bar,message,response,
    agentEnabled,ready,busy,blocked,policy,armScreen,discard}) {
  const entry=add(document.querySelector('header'),'button','quickEntry','快捷对话','Quick chat');
  entry.hidden=true;
  const panel = add($('settings'),'article','quickSettings');
  add(panel,'h2','','快捷对话','Quick chat');
  add(panel,'p','','助手页面按 Ctrl + Shift + 空格打开，Esc 或 ○ 关闭。游戏中能否响应手柄并打开系统浏览器，取决于主机。','In the assistant, press Ctrl + Shift + Space to open and Esc or ○ to close. Controller access and browser launch during games depend on the console.');
  const controls = add(panel,'div','quickControls');
  const enabled = field(controls,'input','quickEnabled','启用手柄快捷键','Enable controller shortcut');
  add(controls,'p','quickBinding','同时按住 L3 + R3（按下两个摇杆）350 毫秒打开，松开后再次长按关闭。','Hold L3 + R3 (press both sticks) for 350 ms to open. Release and hold again to close.');
  const attach = field(controls,'input','quickAttach','唤起时等待新截图，使用当前已保存的视觉模型','Wait for a new screenshot and use the current saved vision model');
  add(controls,'p','','手柄触发后，按提示在 12 秒内长按 Create。核对预览，点击「发送截图」才会上传。','When prompted by the controller shortcut, hold Create within 12 s. Review the preview and click Send image to upload.');
  const saveButton = add(controls,'button','quickSave','保存快捷设置','Save shortcut');
  saveButton.className='primary';
  const test = add(panel,'button','quickTest','打开快捷对话','Open quick chat');
  const info = status(panel,'quickStatus');
  const box = $('memory'), close = add(bar,'button','quickClose','关闭','Close');
  const shade = add(document.body,'div','quickShade');
  close.hidden = shade.hidden = true;
  const local = () => native() && policy() && policy().local;
  const sleep = ms => new Promise(resolve=>setTimeout(resolve,ms));
  let settings, mode='', dirty=false, saving=false, reading=false, opening=false, polling=false;
  let originFocus, scroll, instance=0, initialTicket='', lastError='';
  let reason='', detail='', pagePad=false;
  function nativeStatus(data) {
    mode=data.status;
    reason=data.reason || '';
    detail=data.detail || '';
  }
  function unavailable() {
    const causes={
      worker:tr('监听线程未启动','Controller worker failed to start'),
      listener:tr('本机服务尚未就绪','Local service is not ready'),
      'user-service':tr('前台用户服务不可用','Foreground user service unavailable'),
      user:tr('无法确认前台用户','Cannot verify the foreground user'),
      'pad-module':tr('无法加载手柄模块','Cannot load the controller module'),
      'pad-symbol':tr('手柄接口缺失','Controller function missing'),
      'pad-open':tr('后台服务未获得手柄句柄','Background service could not acquire a controller handle'),
      'pad-read':tr('后台服务读取手柄失败','Background controller read failed'),
      disconnected:tr('手柄接口报告未连接','Controller API reports disconnected')
    };
    const scope=pagePad ? tr('手柄组合键仅限当前页面','Controller shortcut on this page only') :
      tr('页面未检测到标准手柄，可点「打开快捷对话」','No standard gamepad detected on this page. Select Open quick chat.');
    return [!dirty && !saving && tr('设置已保存','Settings saved'),
      causes[reason] || tr('后台监听不可用','Background listener unavailable'),detail,scope].filter(Boolean).join(' · ');
  }
  function display() {
    panel.hidden = !native();
    entry.hidden=!native() || !local() || !!quickOrigin || page==='memory';
    controls.hidden = !local();
    saveButton.disabled = !settings || saving;
    test.disabled = !policy() || saving;
    const labels = {
      inactive:tr('手柄快捷键已关闭','Controller shortcut off'),
      starting:tr('正在连接手柄…','Connecting controller…'),
      watching:tr('正在监听手柄','Listening for controller input'),
      unavailable:unavailable(),
      paused:tr('已暂停，请检查 AI 权限','Paused. Check AI permissions.'),
      browser:tr('仅限当前页面','Active page only')
    };
    info.textContent = local() ? lastError || [labels[mode],settings && settings.model].filter(Boolean).join(' · ') :
      tr('手柄设置仅能在 PS5 本机修改。','Configure the controller on the PS5 itself.');
  }
  function apply(data) {
    settings=data.settings;
    nativeStatus(data);
    if (!dirty) {
      enabled.checked=settings.enabled;
      attach.checked=settings.attach;
    }
    display();
  }
  controls.onchange=()=>{dirty=true; display();};
  saveButton.onclick=async()=>{
    if (!local() || !settings || saving) return;
    const use=attach.checked;
    if (use && (!configured || !savedModel || savedModel!==$('model').value || $('key').value.trim())) {
      info.textContent=tr('请先在模型页面保存视觉模型。','Save a vision model on the Models page first.');
      return;
    }
    saving=true;
    lastError='';
    display();
    try {
      const result=await consoleRequest('quick/set',{approved:true,settings:{
        enabled:enabled.checked,position:settings.position,opacity:settings.opacity,
        attach:use,provider:use ? $('provider').value : '',model:use ? savedModel : '',revision:settings.revision}});
      dirty=false;
      apply(result);
    } catch(e) {
      lastError=e.status===422 ? tr('不允许发送图片，请选择支持图片的模型。','Image blocked. Choose a supported vision model.') :
        tr('设置未保存，请刷新并重试。','Settings not saved. Reload and retry.');
    } finally { saving=false; display(); }
  };
  async function refresh() {
    display();
    if (!local() || reading || saving) return;
    reading=true;
    try {
      const data=await consoleRequest('quick/get');
      if (!saving && (!settings || data.settings.revision>=settings.revision)) {
        if (dirty && settings && data.settings.revision!==settings.revision) {
          lastError=tr('设置已改变，请刷新页面。','Settings changed. Reload the page.');
        } else apply(data);
      }
    } catch(e) { lastError=tr('快捷设置不可用','Shortcut settings unavailable'); }
    finally { reading=false; display(); }
  }

  function dismiss() {
    if (!quickOrigin) return;
    const origin=quickOrigin;
    quickOrigin='';
    owner='';
    instance++;
    reportView();
    discard();
    close.hidden=shade.hidden=true;
    box.removeAttribute('role');
    box.removeAttribute('aria-modal');
    box.removeAttribute('aria-label');
    box.style.removeProperty('opacity');
    document.body.classList.remove('quick-mode');
    if (page==='memory') {
      page=origin;
      render();
      if (originFocus && originFocus.isConnected) originFocus.focus();
      window.scrollTo(0,scroll);
    } else if (origin!==page) $(origin).hidden=true;
  }
  function quit() {
    if (!$('chatApproval').hidden) { $('chatDecline').click(); return; }
    if (!busy()) dismiss();
  }
  close.onclick=quit;
  shade.onclick=quit;
  function modal(pref) {
    originFocus=document.activeElement;
    scroll=window.scrollY;
    quickOrigin=page;
    reportView();
    page='memory';
    if (!$('memoryPanel').hidden) $('memoryToggle').click();
    close.hidden=shade.hidden=false;
    box.setAttribute('role','dialog');
    box.setAttribute('aria-modal','true');
    box.setAttribute('aria-label',tr('快捷对话','Quick chat'));
    box.dataset.position=pref ? pref.position : 'right';
    box.style.opacity=pref ? pref.opacity/100 : 1;
    document.body.classList.add('quick-mode');
    render();
    close.focus();
  }
  async function open(ticket,textOnly=false,snapshot) {
    if (!native() || !policy() || document.hidden || opening || quickOrigin || blocked() ||
        generating || writing || pending || !$('approval').hidden || $('app').hidden) return;
    opening=true;
    const id=++instance, revision=policy().revision, pref=snapshot || settings;
    const current=()=>id===instance && local() && agentEnabled() && policy().revision===revision &&
      pref && settings && pref.revision>=settings.revision && !document.hidden;
    try {
      let event;
      if (ticket) {
        if (!current() || !pref.enabled) return;
        if (pref.revision!==settings.revision) {
          // Preserve a dirty form and its original revision for conflict detection.
          if (dirty) {
            lastError=tr('设置已改变，请刷新页面。','Settings changed. Reload the page.');
            display();
          } else apply({settings:pref,status:mode,reason,detail});
        }
        if (pref.attach && !textOnly && !$('key').value && $('provider').value===pref.provider && !configured) {
          for (let n=0;n<80 && !configured && current() && !$('key').value;n++) await sleep(50);
          if (!current() || blocked()) return;
        }
        const result=await consoleRequest('quick/claim',{ticket,policyRevision:policy().revision});
        event=result.event;
        if (!event || !current() || event.revision!==pref.revision || blocked()) return;
      }
      modal(pref);
      for (let n=0; n<100 && !ready() && id===instance; n++) await sleep(50);
      if (!ready() || id!==instance) return;
      message.focus();
      if (!current() || !pref.attach) return;
      if (event && event.code!==200) {
        response.textContent=event.code===412 ? tr('账号检查中断，截图已丢弃。可继续文字对话，或点 ＋ 重新截图。','Account check interrupted. Image discarded. Continue with text or retry with +.') :
          event.code===424 ? tr('视觉模型已改变，请重新保存快捷设置。可继续文字对话。','Vision model changed. Save the shortcut again. Text chat is available.') :
          event.code===423 ? tr('已有截图请求，可继续文字对话。','Capture busy. Text chat is available.') :
          event.code===507 ? tr('相册扫描未完成，未选择图片。','Gallery scan incomplete. No image selected.') :
          event.code===422 ? tr('多张截图时间相同，请重新截图。','Several images have the same time. Please retry.') :
          event.code===503 ? tr('无法访问主机相册。','Gallery unavailable.') :
          event.code===408 ? tr('未收到新截图，可点 ＋ 重试。','No new screenshot. Retry with +.') :
          tr('截图不可用，请使用 4 MiB 以内的 JPEG 或 PNG。','Capture unavailable. Use JPEG or PNG up to 4 MiB.');
        return;
      }
      const {provider,model}=pref;
      if (!$('key').value && $('provider').value!==provider &&
          Array.from($('provider').options).some(o=>o.value===provider)) {
        $('provider').value=provider;
        await loadModel();
        render();
      }
      if (!current()) return;
      if (!configured || $('key').value || $('provider').value!==provider || savedModel!==model ||
          !Array.from($('model').options).some(o=>o.value===model)) {
        response.textContent=tr('视觉模型已改变，请重新保存快捷设置。','Vision model changed. Save the shortcut again.');
        return;
      }
      $('model').value=model;
      $('model').dispatchEvent(new Event('change'));
      armScreen(event);
    } catch(e) {
      if (quickOrigin) response.textContent=tr('快捷请求已失效，请重试。','Shortcut expired. Retry.');
    } finally { opening=false; }
  }
  entry.onclick=test.onclick=()=>open();
  document.addEventListener('keydown',e=>{
    if (e.isComposing || e.defaultPrevented || !native()) return;
    if (e.ctrlKey && e.shiftKey && !e.altKey && !e.metaKey && (e.code==='Space' || e.key===' ')) {
      e.preventDefault();
      if (!e.repeat) open();
    } else if (quickOrigin && e.key==='Escape') {
      e.preventDefault();
      quit();
    } else if (quickOrigin && e.key==='Tab') {
      const items=Array.from(box.querySelectorAll('button,textarea,input,summary,[tabindex]')).filter(n=>!n.disabled && n.getClientRects().length);
      const i=items.indexOf(document.activeElement);
      if (i<0 || i===(e.shiftKey ? 0 : items.length-1)) {
        e.preventDefault();
        items[e.shiftKey ? items.length-1 : 0].focus();
      }
    }
  });

  // The URL fragment stays local. The server will release a preview only once.
  function hash() {
    const match=/^#quick-([0-9a-f]{32})$/.exec(location.hash);
    if (!match) return;
    initialTicket=match[1];
    try { history.replaceState(null,'',location.pathname+location.search); } catch(e) {}
  }
  // Only the focused local page can consume a native toggle. Never interpret
  // closing the panel as consent to a pending operation.
  async function heartbeat() {
    const id=instance;
    const data=await consoleRequest('quick/active',{shown:!!quickOrigin});
    if (data.close && id===instance && quickOrigin && !document.hidden && document.hasFocus()) quit();
    return data;
  }
  function reportView() {
    if (local() && settings && settings.enabled && document.hasFocus() && !document.hidden)
      heartbeat().catch(()=>{});
  }
  async function active() {
    if (!local() || !settings || !settings.enabled || !agentEnabled() || document.hidden ||
        (!initialTicket && !document.hasFocus()) || polling || opening) return;
    polling=true;
    const revision=settings.revision;
    try {
      const data=await heartbeat();
      if (data.status && !saving && revision===settings.revision && (mode!==data.status || reason!==(data.reason || '') || detail!==(data.detail || ''))) {
        nativeStatus(data);
        display();
      }
      const ticket=data.ticket || initialTicket;
      initialTicket='';
      if (ticket) await open(ticket,data.textOnly,data.settings);
    } catch(e) { /* A disabled shortcut or service restart invalidates the handoff. */ }
    finally { polling=false; }
  }
  hash();
  window.addEventListener('hashchange',()=>{hash();active();});
  document.addEventListener('agent-status',refresh);
  document.addEventListener('agent-permissions',()=>{
    if (quickOrigin) discard();
  });
  document.addEventListener('agent-render',()=>{
    if (quickOrigin && page!=='memory') dismiss();
    if (local() && !settings) refresh();
    display();
  });
  window.addEventListener('focus',active);
  setInterval(active,1400);
  refresh();

  // Foreground fallback for standard browser gamepads. Never compete with the native reader.
  const pads=new Map();
  let deciding=false, owner='';
  async function gamepadToggle(id,pad) {
    if (deciding || opening || (quickOrigin && owner && owner!==id)) return;
    const before=instance;
    async function toggle() {
      if (before!==instance || pads.get(id)!==pad) return;
      if (quickOrigin) return quit();
      await open();
      if (quickOrigin && instance===before+1) owner=id;
    }
    deciding=true;
    try {
      if (mode==='browser') return await toggle();
      // Let the native worker finish sampling first. A listening controller
      // can be idle while a second pad is visible to the browser alone.
      for (let i=0;i<3;i++) {
        if (i) await sleep(120);
        if (pads.get(id)!==pad || before!==instance || opening) return;
        const data=await heartbeat();
        if (pads.get(id)!==pad || before!==instance || opening) return;
        if (data.ticket) return await open(data.ticket,data.textOnly,data.settings);
        if (data.nativeChord) return;
        if (data.status==='unavailable' || i===2) return await toggle();
      }
    } catch(e) { /* Don't start another capture when the handoff is unknown. */ }
    finally { deciding=false; }
  }
  function seenPagePad(value) {
    if (pagePad===value) return;
    pagePad=value;
    if (mode==='unavailable') display();
  }
  function reset() { pads.clear(); owner=''; seenPagePad(false); }
  for (const name of ['blur','gamepaddisconnected']) window.addEventListener(name,reset);
  for (const name of ['visibilitychange','agent-permissions']) document.addEventListener(name,reset);
  setInterval(()=>{
    if (!settings || !settings.enabled || !agentEnabled() || !navigator.getGamepads || document.hidden ||
        !document.hasFocus() || (!quickOrigin && mode==='paused')) return reset();
    let list;
    try { list=Array.from(navigator.getGamepads()); }
    catch(e) { return reset(); }
    const now=performance.now(), seen=new Set();
    for (const pad of list) {
      if (!pad || !pad.connected || pad.mapping!=='standard') continue;
      const id=pad.index+'-'+pad.id+'-'+settings.revision;
      seen.add(id);
      let h=pads.get(id);
      if (!h || now<h.last || now-h.last>350) {
        h={released:false,latched:false,since:0,circle:false};
        pads.set(id,h);
      }
      h.last=now;
      const down=i=>pad.buttons[i] && pad.buttons[i].pressed;
      // Standard Gamepad indices 10 and 11 are the two stick clicks.
      const left=down(10), right=down(11);
      if (quickOrigin && (!owner || owner===id) && down(1) && !h.circle && h.released && !h.latched) quit();
      h.circle=down(1);
      if (!left && !right && !h.circle) h.released=true;
      if (!left || !right) { h.since=0; h.latched=false; }
      else if (h.released && !h.latched) {
        if (!h.since) h.since=now;
        else if (now-h.since>=350) { h.latched=true; h.since=0; gamepadToggle(id,h); }
      }
    }
    for (const id of pads.keys()) if (!seen.has(id)) {
      pads.delete(id);
      if (id===owner) owner='';
    }
    seenPagePad(seen.size>0);
  },60);
};
