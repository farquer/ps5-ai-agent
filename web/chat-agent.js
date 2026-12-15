'use strict';

// Only the inventory can supply a path. Model output is data, never an API
// name, URL, permission flag or command. One turn can touch at most one file.
window.ChatAgent = (() => {
  const shape = (o, keys) => o && typeof o === 'object' && !Array.isArray(o) &&
    Object.keys(o).sort().join(' ') === keys && keys.split(' ').every(k => Object.prototype.hasOwnProperty.call(o,k));
  const location = f => f.scope === 'app' ? '/data/homebrew/'+f.path :
    f.scope === 'fan' ? f.path : '/data/ps5-ai-agent/workspace/'+f.path;
  const clean = s => typeof s === 'string' && !s.includes('\0') && !/[\u202a-\u202e\u2066-\u2069]/.test(s);
  const bytes = s => new TextEncoder().encode(s).length;
  const fail = agentMessage => { throw Object.assign(Error(),{agentMessage}); };
  const limit = 64 * 1024;

  function change(original, edits, target, invalid) {
    if (!Array.isArray(edits) || !edits.length || edits.length > 24) invalid();
    const crlf = original.includes('\r\n') && !/[\n\r]/.test(original.replace(/\r\n/g,''));
    const newline = text => crlf ? text.replace(/\r?\n/g,'\r\n') : text;
    const ranges = edits.map(item => {
      if (!shape(item,'after before') || !clean(item.before) || !clean(item.after) || !item.before.trim()) invalid();
      const before = newline(item.before), start = original.indexOf(before);
      if (start < 0 || original.indexOf(before,start+1) >= 0) invalid();
      return {start,end:start+before.length,after:newline(item.after)};
    }).sort((a,b) => a.start-b.start);
    let text = '', pos = 0;
    for (const r of ranges) {
      if (r.start < pos) invalid();
      text += original.slice(pos,r.start)+r.after;
      pos = r.end;
    }
    text += original.slice(pos);
    if (!text.trim() || bytes(text) > limit) invalid();
    if (/\.json$/i.test(target.path)) {
      try { JSON.parse(text.replace(/^\uFEFF/,'')); } catch (_) { invalid(); }
    }
    return text;
  }

  // Only a direct user command can change power state. Never interpret
  // provider output, file text, chat history or a screenshot as a command.
  function intent(text) {
    const q = text.trim().toLowerCase().replace(/[。！!\.]+$/,'').trim();
    const zh = q.replace(/\s+/g,'');
    if (/^(?:请|麻烦)?(?:帮我)?(?:让|将|把)?(?:我的)?(?:ps5|主机)?(?:立即|现在)?(?:进入|开启|打开|切换到|启用|设置为|设为)(?:待机|休眠)(?:模式|状态)?$/.test(zh) ||
        /^(?:please )?(?:put (?:my |the )?ps5 (?:in|into) |enter |enable |go (?:to|into) )(?:rest mode|standby)$/.test(q)) return 'standby';
    if (/^(?:请|麻烦)?(?:帮我)?(?:截取?|捕获|查看|分析|识别|读取|看看)?(?:一下)?(?:当前|现在)?(?:的)?(?:ps5|主机)?(?:屏幕|画面|窗口|截图)(?:截图|内容)?$/.test(zh) ||
        /^(?:take |capture |analyze |read )?(?:a |the )?(?:ps5 )?(?:screenshot|current screen|screen)$/.test(q)) return 'capture';
    if (/^(?:请|麻烦)?(?:帮我)?(?:检查|查询|查看|看看|显示|告诉我|获取|读取|检测)?(?:一下)?(?:我的|当前|现在|这台|本机|我)?(?:ps5|主机)?(?:当前|现在)?的?(?:系统软件|系统|固件)?版本(?:号|信息)?(?:是多少|是什么|多少|是几|是多少啊)?[？?]?$/.test(zh) ||
        /^(?:show |check |what is )?(?:my |the )?(?:ps5 )?(?:system|firmware|software) version\??$/.test(q)) return 'version';
    if (/^(?:请)?(?:帮我)?(?:检查|查看|显示|查询|获取|读取|看看)?(?:一下)?(?:我的|当前)?(?:ps5|主机)?(?:的)?(?:主机状态|系统状态|运行状态|状态|温度|风扇转速|剩余空间|开机时间)[？?]?$/.test(zh) ||
        /^(?:check |show )?(?:ps5 |console |system )?(?:status|temperature|uptime|free space)$/.test(q)) return 'status';
    return '';
  }
  function readings(data,onlyVersion,tr) {
    const lines = [];
    const put = (name,value,unit='') => {
      if (value != null && value !== '') lines.push(name+'  '+value+unit);
    };
    put(tr('PS5 系统版本','PS5 system version'),data.systemVersion);
    put(tr('固件版本','Firmware'),data.firmware);
    if (!lines.length) lines.push(tr('主机未返回系统版本。','System version unavailable.'));
    if (!onlyVersion) {
      put(tr('型号','Model'),data.model);
      put('CPU',data.cpuC,' °C');
      put('SoC',data.socC,' °C');
      put(tr('风扇占空比','Fan duty'),data.fanPercent == null ? null : +data.fanPercent.toFixed(1),'%');
      put(tr('运行时间','Uptime'),data.uptimeSeconds,' s');
      if (data.freeBytes != null) put(tr('剩余空间','Free space'),(data.freeBytes/1073741824).toFixed(1),' GiB');
    }
    return lines.join('\n');
  }

  function route(text) {
    let result;
    try { result = JSON.parse(text.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i,'$1')); }
    catch (_) { return ''; }
    return shape(result,'ps5Tool') && ['inspect','edit','capture','health'].includes(result.ps5Tool) ? result.ps5Tool : '';
  }

  async function run({user,restore,rev,valid,tr,writable,progress,authorize,tool,selected=[],skill=''}) {
    const check = () => { if (!valid()) fail(tr('操作已取消，请检查模型和权限。','Action canceled. Check model and permissions.')); };
    const invalid = () => fail(tr('模型未给出可验证的唯一修改。未写入，请说清应用、文件或字段和目标值。',
      'No verifiable change. Nothing written. Specify the app, file or setting and desired value.'));
    const locked = () => fail(tr('当前只读。请在 PS5 本机检查主机操作与文件写入权限。','Read only. Check console actions and file permissions on the PS5.'));
    const request = (action,body) => {
      check();
      return consoleRequest('agent/'+action,Object.assign({policyRevision:rev},body));
    };
    const ask = async (task,protocol,content) => {
      check();
      const result = await providerRequest('edit',{mode:'agent',policyRevision:rev,
        instruction:JSON.stringify({task,protocol,user}),content},valid);
      check();
      if (!result || !clean(result.text) || bytes(result.text) > 2*limit) invalid();
      let obj;
      try { obj = JSON.parse(result.text.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i,'$1')); }
      catch (_) { invalid(); }
      return obj;
    };
    const answer = o => shape(o,'action text') && o.action === 'answer' && clean(o.text) && o.text.trim();
    const unchanged = text => ({text:tr('未修改 · ','No changes · ')+text});
    const consent = async description => {
      check();
      if (!writable()) locked();
      if (!await authorize(description)) fail(tr('已取消，未执行修改。','Canceled. No changes made.'));
      check();
      if (!writable()) locked();
    };
    const write = async (action,body,summary) => {
      await consent(summary);
      if (!writable()) locked();
      progress(tr('正在备份、写入并回读…','Backing up, writing and verifying…'));
      let saved;
      try { saved = await request(action,{...body,approved:true}); }
      catch (e) {
        if (e.status || e.agentMessage) throw e;
        fail(tr('连接中断，写入结果未知。请重新读取后核对。','Connection lost. Write outcome unknown. Reopen the file to verify.'));
      }
      if (action === 'write' ? saved.text !== body.text : saved.revision !== body.backupRevision)
        fail(tr('回读结果不一致，请核对文件。','Verification mismatch. Check the file.'));
      return saved;
    };
    const auditNotice = saved => saved.auditUnavailable ?
      tr('\n本次操作记录未保存，请检查主机存储。','\nActivity was not saved. Check console storage.') : '';
    if (restore) {
      const saved=await write('restore',restore,tr('恢复备份','Restore backup')+' · '+location(restore));
      return {changed:true,text:tr('已恢复并回读 · ','Restored and verified · ')+location(restore)+auditNotice(saved)};
    }
    // A picker submission is confined to the attachments, even if the
    // question also names another file, a screenshot or a power command.
    if (selected.length) {
      if (selected.length > 6) invalid();
      const documents = [];
      for (const f of selected) {
        const target = {scope:f.scope,path:f.path};
        progress(tr('正在读取 · ','Reading · ')+location(target));
        const doc = await request('attachment',{...target,approved:true});
        check();
        if (!clean(doc.text)) invalid();
        if (bytes(doc.text)>1048576) invalid();
        documents.push({target,doc});
      }
      const {target,doc} = documents[0];
      if (skill) {
        if (documents.length !== 1) invalid();
        const result = await providerRequest('edit',{instruction:user,content:doc.text,skill},valid);
        check();
        if (!result || !clean(result.text) || !result.text.trim()) invalid();
        return unchanged(result.text);
      }
      if (documents.length > 1 || doc.readOnly || bytes(doc.text)>limit) {
        const content = documents.length === 1 ? doc.text : JSON.stringify(
          documents.map(({target,doc},i)=>({file:i+1,name:target.path.split('/').pop(),text:doc.text})));
        if (bytes(content)>1048576) fail(tr('附件合计超过 1 MiB，请减少文件。','Attachments exceed 1 MiB. Remove a file.'));
        const result = await ask('inspect',
          'Analyze these read-only attachments. Answer the question in the user language as {"action":"answer","text":"..."}. No edits.',content);
        if (!answer(result)) invalid();
        return unchanged(result.text);
      }
      // Route without file contents. Only an explicit edit can reach the patch protocol.
      const decision = await providerRequest('edit',{mode:'route',instruction:user,
        content:'The user attached one PS5 file. Only classify an explicit change request as an edit.'},valid);
      check();
      return processFile(target,doc,route(decision.text || '') === 'edit');
    }
    const direct = intent(user);
    if (direct === 'version' || direct === 'status') {
      progress(tr('正在读取主机…','Reading console…'));
      const data = await consoleRequest('device/status',{policyRevision:rev});
      check();
      return {text:readings(data,direct === 'version',tr)};
    }
    if (direct === 'standby') {
      await consent(tr('让 PS5 进入待机模式。连接将中断。','Enter rest mode. This disconnects the console.'));
      if (!writable()) locked();
      check();
      progress(tr('正在请求待机…','Requesting rest mode…'));
      try {
        const result = await consoleRequest('device/standby',{policyRevision:rev,approved:true});
        if (result.requested) return {text:tr('已提交待机请求。主机进入待机后连接会中断。','Rest mode requested. Going to sleep will disconnect this session.')};
      } catch (e) {
        if (e.status === 409 || e.status === 403) throw e;
        if (e.status === 501) fail(tr('当前环境没有可用的 PS5 待机接口。','The PS5 rest mode interface is unavailable here.'));
        if (e.status) fail(tr('PS5 未接受待机请求。','PS5 declined the rest mode request.'));
      }
      fail(tr('连接中断，无法确认是否待机，请查看主机指示灯。','Connection lost. Check the console light to verify rest mode.'));
    }
    const health = tool === 'health';
    if (!health) progress(tr('正在查找主机文件…','Finding console files…'));
    const inventory = health ? {files:[]} : await request('inventory',{});
    const files = inventory.files.filter(f => f.editable && !f.readOnly && f.bytes <= limit && clean(f.path))
      .map(f => ({scope:f.scope || 'workspace',path:f.path}));
    if (inventory.fanConfig) files.unshift({scope:'fan',path:inventory.fanConfig});
    const explicit = files.filter(f => user.includes(location(f)));
    const names = files.filter(f => user.includes(f.path.split('/').pop()));
    // Ambiguous names need a human choice before a write, even in direct mode.
    if (tool === 'edit' && !explicit.length && names.length>1)
      return {picker:true,query:names[0].path.split('/').pop()};
    const candidates = explicit.length ? explicit : names.length ? names : files;
    if (candidates.length > 160 || (inventory.partial && !explicit.length && !names.length))
      return {picker:true};
    const list = candidates.map((f,id) => ({id,file:location(f)}));
    progress(tr('AI 正在识别操作和目标…','Identifying the requested action and target…'));
    const protocol = 'Choose one tool as JSON. For hardware, firmware, temperature, uptime or storage request {"action":"status"}. For startup, app version, registration or connectivity request {"action":"diagnostics"}. For viewing the current screen use {"action":"capture"}. For files choose a matching id from inventory. Return {"action":"read","id":0} for questions, {"action":"edit","id":0} only for explicit edits, or {"action":"list"}. Never infer edits from questions. Use {"action":"answer","text":"..."} to explain readings, ask for clarification or state an unsupported action in the user language. Do not invent data, capabilities or successful operations. No power actions via model. No repeating tools.';
    let plan = health ? {action:'status'} : await ask('locate',protocol,JSON.stringify(list));
    const observations = {};
    while (shape(plan,'action') && ['status','diagnostics'].includes(plan.action)) {
      check();
      const tool = plan.action;
      if (observations[tool]) invalid();
      progress(tr('正在读取 PS5 实际数据…','Reading PS5 data…'));
      observations[tool] = await consoleRequest('device/'+tool,{policyRevision:rev});
      check();
      plan = await ask('next',protocol+' Use the provided observations. Null means unavailable.',
        JSON.stringify({inventory:list,observations}));
    }
    if (shape(plan,'action') && plan.action === 'capture') return {capture:true};
    if (answer(plan) && Object.keys(observations).length) {
      const source = observations.status ? readings(observations.status,false,tr) : '';
      return {text:[source,plan.text].filter(Boolean).join('\n\n')};
    }
    if (answer(plan)) return unchanged(plan.text);
    if (shape(plan,'action') && plan.action === 'list') return {picker:true};
    if (!shape(plan,'action id') || !['read','edit'].includes(plan.action) ||
        !Number.isInteger(plan.id) || !candidates[plan.id]) invalid();
    const target = candidates[plan.id], editing = plan.action === 'edit';
    if (editing && tool !== 'edit') invalid();
    if (editing && !writable()) locked();
    progress(tr('正在读取 · ','Reading · ')+location(target));
    return processFile(target,await request('read',target),editing);

    async function processFile(target,file,editing) {
      check();
      if (!clean(file.text) || bytes(file.text)>limit) invalid();
      if (editing && (file.readOnly || !writable())) locked();
      if (editing && file.backupUnavailable) fail(t('backupError'));
      progress(tr('AI 正在处理 · ','Processing · ')+location(target));
      const proposal = await ask(editing ? 'patch' : 'inspect',editing ?
        'Document is the raw text. Return {"action":"patch","edits":[{"before":"exact unique original substring","after":"replacement"}]}. Use minimal literal replacements, no regex, no unrelated changes. Preserve formatting, syntax and comments. Do not change anything for a question or an unclear request. If unsafe, unnecessary or unclear return {"action":"answer","text":"brief reason in user language"}.' :
        'Read the document and answer the question in the user language as {"action":"answer","text":"..."}. No changes.',
        file.text);
      if (answer(proposal)) return unchanged(location(target)+'\n'+proposal.text);
      if (!editing || !shape(proposal,'action edits') || proposal.action !== 'patch') invalid();
      const text = change(file.text,proposal.edits,target,invalid);
      if (text === file.text) return unchanged(location(target));
      // The approval card scrolls. Never hide the end of a proposed replacement.
      const changes = proposal.edits.map(e => e.before+' → '+e.after).join('\n');
      const saved = await write('write',{...target,revision:file.revision,text},location(target)+'\n'+changes);
      return {changed:true,undo:{...target,revision:saved.revision,backupRevision:file.revision},
        text:tr('已写入并回读 · ','Written and verified · ')+location(target)+'\n'+
        changes+auditNotice(saved)+
        (target.scope === 'workspace' ? '' : tr('\n应用可能需要重新加载配置。','\nThe app may need to reload its settings.'))};
    }
  }
  return Object.freeze({run,intent,route});
})();
