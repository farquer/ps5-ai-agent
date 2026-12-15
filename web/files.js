// One native editor for all sources. Multiple selection is read-only.
(function () {
  'use strict';
  const panel = $('files');
  const maxFiles = 6, maxBytes = 1048576;
  const words = {
    browse:['主机文件','Console files'], refresh:['刷新目录','Refresh list'],
    search:['搜索文件名或应用','Search by file or app name'], filter:['范围','Scope'],
    all:['全部文件','All files'], work:['工作区','Workspace'], apps:['应用配置','App configs'], fan:['风扇配置','Fan config'],
    writable:['可编辑','Editable'], readonly:['只读','Read only'], unsupported:['无法打开','Unsupported'],
    limit:['点击文件名直接打开。支持编辑 1 MiB 以内的 UTF-8 文本。','Open a file by name. The editor supports UTF-8 text up to 1 MiB.'],
    none:['没有可用文件。请检查应用配置，或将 UTF-8 文本放入 /data/ps5-ai-agent/workspace/ 后刷新。','No files found. Check app configurations or place UTF-8 text in /data/ps5-ai-agent/workspace/ and refresh.'],
    multi:['多选分析','Analyze multiple'], single:['退出多选','Exit selection'],
    matches:['匹配文件','Matches'], selected:['已选','Selected'], clear:['清空选择','Clear selection'],
    partial:['清单不完整，请检查目录及授权清单。','Inventory incomplete. Check the directory and file grants.'],
    empty:['没有匹配的文件。','No matching files.'], versions:['历史版本','Versions'],
    request:['想了解什么？','Question'],
    readHint:['合并后限 1 MiB。只向模型发送编号、原文和问题。结果无法直接写入。','Combined limit of 1 MiB. Send file numbers, contents and your question. The answer is read only.'],
    prepare:['预览将发送的内容','Preview before sending'], preparing:['正在读取…','Reading…'],
    review:['核对本次操作','Review this selection'], cancel:['返回文件列表','Back to files'],
    recipient:['模型','Model'], outbound:['请检查原文中的密钥和隐私信息。确认后才会向上方模型发送。','Check for secrets and private information before sending to this model.'],
    setup:['请在模型管理中选择可调用的模型并配置访问权限。','Choose a callable model and configure access in Models.'],
    approvedSend:['允许发送并分析','Allow sending for analysis'],
    tooLarge:['内容超过 1 MiB，请减少文件或缩短内容。','Content exceeds 1 MiB. Select fewer files or shorten the text.'],
    blocked:['有文件无法读取，请关闭预览并重新选择。','A file could not be read. Close this preview and reselect.'],
    changed:['选择、权限或模型已变化，请重新预览。','Selection, permissions or model changed. Preview again.'],
    modelError:['模型请求失败，请检查访问权限、模型和服务状态。','Model request failed. Check permissions, model and service status.'],
    answer:['联合分析结果','Combined analysis'], processing:['正在请求模型…','Waiting for the model…'],
    original:['原文','Original'], modified:['修改后','Proposed'],
    compare:['查看完整前后文本','Compare full texts'],
    diff:['变更范围','Changed range'], shortened:['仅显示变更范围的开头，请展开核对全文。','Only the start of this range is shown. Expand to review the full texts.'],
    same:['内容一致，没有修改。','No changes.'],
    check:['请核对路径及差异。确认后将备份当前文件并回读校验。','Check the path and changes. Approval backs up the current file and verifies the write.'],
    reject:['拒绝','Reject'], restore:['允许一次并恢复','Approve this restore'],
    rejected:['已拒绝，未写入。','Rejected. No write.'], saving:['正在核对版本并写入…','Rechecking and saving…'],
    restored:['已恢复并回读核对。','Restored and verified.'],
    stale:['当前文件或备份已变化，请重新打开核对。','File or backup changed. Reopen it to check.'],
    unavailable:['文件已移除或不可访问。','File missing or inaccessible.'],
    denied:['权限不足，已停止。','Insufficient permissions. Stopped.'],
    invalid:['内容无效或文件过大。','Invalid content or oversized file.'],
    backups:['备份不可用，请检查备份、权限和空间。','Backup unavailable. Check history, permissions and space.'],
    uncertain:['写入结果未知，请重新打开文件核对，再决定是否重试。','Write outcome unknown. Reopen the file before retrying.'],
    failure:['无法完成请求，请刷新重试。','Request failed. Refresh and try again.'],
    history:['版本历史','Version history'], pick:['按时间选择备份','Choose a backup by date'],
    showVersion:['预览选中版本','Preview selected version'], noHistory:['尚无可用备份。','No backups available.'],
    current:['当前版本','Current revision'], backup:['备份版本','Backup revision'],
    audit:['操作记录','Activity log'], loadAudit:['查看最近记录','Load recent activity'], failedOnly:['仅显示失败','Failures only'],
    noEntries:['没有匹配记录。','No matching activity.'], readOp:['读取','Read'], writeOp:['写入','Write'],
    restoreOp:['恢复','Restore'], versionOp:['读取备份','Read backup'], listOp:['列出版本','List versions']
  };
  const tr = key => words[key][language() === 'zh' ? 0 : 1];
  panel.innerHTML = `
    <div id="fileDocument"></div>
    <article id="fBrowser">
      <div class="f-bar"><h2 id="fHeading" tabindex="-1" data-fl="browse"></h2><button id="fMulti" data-fl="multi"></button><button id="fRefresh" data-fl="refresh"></button></div>
      <p data-fl="limit"></p>
      <div class="f-filters">
        <label><span data-fl="search"></span><input type="search" id="fSearch" autocomplete="off"></label>
        <label><span data-fl="filter"></span><select id="fScope">
          <option value="all" data-fl="all"></option><option value="workspace" data-fl="work"></option>
          <option value="app" data-fl="apps"></option><option value="fan" data-fl="fan"></option><option value="edit" data-fl="writable"></option>
          <option value="read" data-fl="readonly"></option></select></label>
      </div>
      <p id="fMessage" role="status"></p>
      <div id="fList"></div>
      <div id="fAnalysis" hidden>
      <div class="f-bar"><strong id="fCount" role="status"></strong><button id="fClear" data-fl="clear"></button></div>
      <ul id="fSelected"></ul>
      <p data-fl="readHint"></p>
      <label id="fPrompt"><span data-fl="request"></span><textarea rows="2" id="fInstruction" maxlength="4000"></textarea></label>
      <p id="fRestriction" role="status"></p>
      <button id="fPrepare" data-fl="prepare" class="primary"></button></div>
    </article>
    <article id="fReview" hidden>
      <div class="f-bar"><h2 id="fTitle" tabindex="-1"></h2><button id="fClose" data-fl="cancel"></button></div>
      <div id="fSession"></div>
      <p id="fProgress" role="status"></p>
      <button id="fSend" class="primary" hidden></button>
      <div id="fAnswer" hidden><h3 data-fl="answer"></h3><pre></pre></div>
    </article>
    <article id="fActivity">
      <div class="f-bar"><h2 data-fl="audit"></h2><button id="fAudit" data-fl="loadAudit"></button></div>
      <label id="fAuditFilter" hidden><input type="checkbox" id="fFailures"> <span data-fl="failedOnly"></span></label>
      <p id="fAuditStatus" role="status"></p>
      <ol id="fLog"></ol>
    </article>`;

  function add(parent, tag, cls, content) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (content !== undefined) node.textContent = content;
    parent.appendChild(node);
    return node;
  }
  function label(node, key) {
    node.dataset.fl = key;
    node.textContent = key ? tr(key) : '';
    return node;
  }
  function button(parent, key, cls, action) {
    const node = label(add(parent, 'button', cls), key);
    node.onclick = action;
    return node;
  }
  const target = f => ({scope:f.scope, path:f.path});
  const locationOf = f => (f.scope === 'app' ? '/data/homebrew/' : f.scope === 'workspace' ? 'workspace/' : '') + f.path;
  const readable = f => ['workspace','app','fan'].includes(f.scope) && window.AgentPolicy && window.AgentPolicy.canRead(f.scope,f.path);
  const writable = f => readable(f) && f.editable && !f.readOnly && window.AgentPolicy.canWrite(f.scope,f.path);
  const date = seconds => new Date(seconds * 1000).toLocaleString(language() === 'zh' ? 'zh-CN' : 'en');
  const size = text => new Blob([text]).size;
  const model = () => $('provider').value + ' / ' + $('model').value.trim();
  const aiReady = () => (!isBuddy() || wbSignedIn) && !!$('model').value.trim();
  const errorKey = (err, committing) => ({
    403:'denied',404:'unavailable',409:'stale',413:'invalid',422:'invalid',503:'backups'
  }[err.status] || (committing ? 'uncertain' : 'failure'));

  let inventory = null, session = null, loading = false, writingFile = false, entries = null;
  let multi = false, opening = false, lastPath = '', accessId = 0;
  const selected = new Set();
  function selectionControls() {
    const files = Array.from(selected);
    $('fAnalysis').hidden = !multi;
    label($('fMulti'),multi ? 'single' : 'multi');
    $('fMulti').setAttribute('aria-pressed',String(multi));
    $('fCount').textContent = tr('matches') + ' ' + $('fList').childElementCount + ' · ' + tr('selected') + ' ' + files.length + '/' + maxFiles;
    $('fClear').disabled = !files.length;
    $('fSelected').textContent = '';
    files.forEach(f => add($('fSelected'),'li','',locationOf(f)));
    const reason = !aiReady() ? 'setup' : '';
    label($('fRestriction'),reason);
    $('fPrepare').disabled = !multi || !files.length || !!reason || loading;
  }
  function listFiles() {
    const list = $('fList'), term = $('fSearch').value.toLowerCase().trim(), scope = $('fScope').value;
    list.textContent = '';
    if (inventory) {
      for (const f of inventory.files) {
        if (!readable(f)) { selected.delete(f); continue; }
        const write = writable(f), open = f.editable || f.readOnly;
        if (!locationOf(f).toLowerCase().includes(term) ||
            (scope !== 'all' && scope !== f.scope && !(scope === 'edit' && write) && !(scope === 'read' && open && !write))) continue;
        const row = add(list,'div','f-row');
        const picker = add(row,multi ? 'label' : 'button','f-open');
        if (multi) {
          const input = add(picker,'input');
          input.type = 'checkbox';
          input.checked = selected.has(f);
          input.disabled = !open || (!input.checked && selected.size >= maxFiles);
          input.onchange = () => {
            if (input.checked) selected.add(f); else selected.delete(f);
            for (const box of list.querySelectorAll('input[data-open]')) box.disabled = !box.checked && selected.size >= maxFiles;
            selectionControls();
          };
          if (open) input.dataset.open = 'yes';
        } else {
          picker.disabled = !open;
          picker.dataset.target = f.scope + '/' + f.path;
          picker.onclick = () => openFile(f);
        }
        const info = add(picker,'span');
        const path = locationOf(f), split = path.lastIndexOf('/') + 1;
        const filename = add(info,'bdi','f-name');
        filename.dir = 'ltr';
        add(filename,'small','',path.slice(0,split));
        add(filename,'strong','',path.slice(split));
        add(info,'small','',(f.bytes == null ? '' : f.bytes.toLocaleString() + ' B · ') + tr(!open ? 'unsupported' : write ? 'writable' : 'readonly'));
        if (!multi && open && !/\.log$/i.test(f.path)) button(row,'versions','f-versions',() => history(f));
      }
      if (!opening && !loading) label($('fMessage'), inventory.partial || inventory.grantPermissionsInvalid ? 'partial' : !inventory.files.length ? 'none' : !list.childElementCount ? 'empty' : '');
    }
    selectionControls();
  }
  async function openFile(f) {
    if (session || multi || loading || opening || !readable(f)) return;
    lastPath = f.scope + '/' + f.path;
    const id = accessId;
    opening = $('fMulti').disabled = $('fRefresh').disabled = true;
    label($('fMessage'),'preparing');
    try {
      await openDocument(target(f),() => id === accessId && readable(f));
    } catch (err) {
      if (id === accessId) label($('fMessage'),errorKey(err));
    } finally {
      opening = $('fMulti').disabled = $('fRefresh').disabled = false;
    }
  }
  document.addEventListener('file-closed',() => {
    const prev = Array.from($('fList').querySelectorAll('button.f-open')).find(node => node.dataset.target === lastPath);
    (prev || $('fSearch')).focus();
  });
  $('fMulti').onclick = () => {
    multi = !multi;
    selected.clear();
    listFiles();
  };
  async function refresh() {
    if (loading || session || opening || consoleFile || !window.AgentPolicy.ready()) return;
    const id = accessId;
    loading = $('fRefresh').disabled = true;
    label($('fMessage'),'preparing');
    selectionControls();
    try {
      const result = await consoleRequest('inventory');
      if (id !== accessId) return;
      if (result.fanConfig) result.files.push({scope:'fan',path:result.fanConfig,editable:true});
      const seen = new Set();
      result.files = result.files.filter(f => {
        f.scope = f.scope || 'workspace';
        const path = locationOf(f);
        if (seen.has(path) || !readable(f)) return false;
        seen.add(path);
        return true;
      }).sort((a,b) => locationOf(a).localeCompare(locationOf(b)));
      selected.clear();
      inventory = result;
    } catch (err) {
      inventory = null;
      selected.clear();
      label($('fMessage'),errorKey(err));
    } finally {
      loading = $('fRefresh').disabled = false;
      if (id !== accessId) renderFiles();
      else listFiles();
    }
  }
  // Navigate rows without taking arrow keys from the filter or editor.
  if (playStationBrowser) $('fList').addEventListener('keydown', event => {
    if (event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) return;
    const key = event.keyCode || {ArrowUp:38,ArrowDown:40}[event.key];
    if (key !== 38 && key !== 40) return;
    const rows = Array.from($('fList').querySelectorAll('button.f-open:enabled,input:enabled'));
    const index = rows.indexOf(event.target);
    const next = rows[index + (key === 38 ? -1 : 1)];
    if (index < 0 || !next) return;
    event.preventDefault();
    next.focus();
  });
  $('fRefresh').onclick = refresh;
  $('fClear').onclick = () => { selected.clear(); listFiles(); };
  $('fScope').onchange = $('fSearch').oninput = listFiles;


  function start(mode, files) {
    const s = {mode, files, model:model(), instruction:$('fInstruction').value.trim(), items:[]};
    session = s;
    $('fBrowser').hidden = true;
    $('fReview').hidden = false;
    label($('fTitle'),mode === 'history' ? 'history' : 'review').focus();
    label($('fProgress'),'preparing');
    return s;
  }
  function close() {
    session = null;
    $('fSession').textContent = '';
    $('fReview').hidden = $('fAnswer').hidden = $('fSend').hidden = true;
    $('fAnswer').querySelector('pre').textContent = '';
    $('fBrowser').hidden = false;
    listFiles();
  }
  $('fClose').onclick = () => { if (!writingFile) close(); };
  function card(s, file) {
    const box = add($('fSession'),'div','f-card');
    add(box,'h3','',(s.items.length + 1) + ' · ' + locationOf(file)).dir = 'ltr';
    const status = add(box,'p','f-state');
    status.setAttribute('role','status');
    const item = {file,box,status,s};
    s.items.push(item);
    return item;
  }
  function original(item) {
    const details = add(item.box,'details');
    label(add(details,'summary'),'original');
    add(details,'pre','',item.source.text);
  }
  async function prepare() {
    if (session || $('fPrepare').disabled) return;
    const s = start('analyze',Array.from(selected));
    add($('fSession'),'strong','',s.model);
    add($('fSession'),'p','',s.instruction);
    label(add($('fSession'),'p'),'outbound');
    for (const f of s.files) {
      if (session !== s) return;
      const item = card(s,f);
      if (!readable(f)) { label(item.status,'denied'); continue; }
      try {
        const source = await consoleRequest('read',target(f));
        if (session !== s) return;
        item.source = source;
        original(item);
      } catch (err) { label(item.status,errorKey(err)); }
    }
    if (session !== s) return;
    label($('fProgress'),'');
    if (s.items.some(item => !item.source || item.status.textContent)) {
      label($('fProgress'),'blocked');
      return;
    }
    // Use numbers so the provider doesn't receive full console paths.
    s.document = JSON.stringify(s.items.map((item,i) => ({file:i+1,text:item.source.text})));
    if (size(s.document) > maxBytes) { label($('fProgress'),'tooLarge'); return; }
    label($('fSend'),'approvedSend').hidden = false;
  }
  $('fPrepare').onclick = prepare;

  $('fSend').onclick = async () => {
    const s = session;
    if (!s || $('fSend').hidden) return;
    $('fSend').hidden = true;
    const valid = () => session === s && page === 'files' && model() === s.model && aiReady() && s.files.every(readable);
    if (!valid()) { label($('fProgress'),'changed'); return; }
    label($('fProgress'),'processing');
    try {
      const result = await providerRequest('edit',{
        content:s.document, instruction:s.instruction, skill:'ps5-file-review'
      },valid);
      if (session !== s) return;
      if (!result || typeof result.text !== 'string') throw Error();
      label($('fProgress'),'');
      $('fAnswer').querySelector('pre').textContent = result.text;
      $('fAnswer').hidden = false;
    } catch (err) { if (session === s) label($('fProgress'),'modelError'); }
  };

  // Show one bounded replacement range. Avoid quadratic line matching on
  // large logs, and preserve the exact old and new text for full review.
  function compare(parent, before, after) {
    const old = before.split('\n'), next = after.split('\n');
    let start = 0, end = 0;
    while (start < old.length && old[start] === next[start]) start++;
    while (end < Math.min(old.length,next.length) - start &&
           old[old.length-1-end] === next[next.length-1-end]) end++;
    const removed = old.length-start-end, added = next.length-start-end;
    const header = add(parent,'h4');
    label(add(header,'span'),'diff');
    add(header,'code','', '  L' + (start+1) + '  −' + removed + '  +' + added);
    const diff = add(parent,'pre','f-diff');
    function range(lines, count, sign, cls) {
      if (!count) return false;
      const text = lines.slice(start,start + Math.min(count,60)).map(line => sign + ' ' + line).join('\n');
      add(diff,'span',cls,text.slice(0,4096));
      return count > 60 || text.length > 4096;
    }
    const croppedOld = range(old,removed,'−','f-minus'), croppedNew = range(next,added,'+','f-plus');
    if (croppedOld || croppedNew) label(add(parent,'p'),'shortened');
    if (parent === $('fileDiff')) return;
    const details = add(parent,'details');
    label(add(details,'summary'),'compare');
    const full = add(details,'div','compare');
    for (const [key,text] of [['original',before],['modified',after]]) {
      const side = add(full,'div');
      label(add(side,'h4'),key);
      add(side,'pre','',text);
    }
  }
  window.renderFileDiff = compare;
  function finish(item, status) {
    item.pending = null;
    item.controls.textContent = '';
    label(item.status,status);
  }
  function preview(item, text) {
    const box = item.approval;
    box.textContent = '';
    item.pending = null;
    if (item.source.text === text) { label(item.status,'same'); return; }
    if (size(text) > maxBytes) { label(item.status,'tooLarge'); return; }
    if (text.includes('\0')) { label(item.status,'invalid'); return; }
    compare(box,item.source.text,text);
    if (!writable(item.file)) { label(item.status,'readonly'); return; }
    item.pending = text;
    label(item.status,'check');
    const actions = add(box,'div','f-actions');
    button(actions,'reject','f-reject',() => finish(item,'rejected'));
    button(actions,'restore','primary f-approve',() => commit(item));
  }
  async function commit(item) {
    const s = item.s, f = item.file, text = item.pending;
    if (session !== s || text === null || writingFile || page !== 'files') return;
    if (!writable(f)) { finish(item,'denied'); return; }
    if (s.mode !== 'history') return;
    writingFile = $('fClose').disabled = true;
    for (const control of panel.querySelectorAll('#fReview button, #fReview textarea, #fReview select')) control.disabled = true;
    label(item.status,'saving');
    let submitted = false;
    try {
      // The native handler performs another revision check at commit time.
      const current = await consoleRequest('read',target(f));
      if (session !== s) return;
      if (current.revision !== item.source.revision || current.text !== item.source.text) { finish(item,'stale'); return; }
      if (current.readOnly || !writable(f) || page !== 'files') { finish(item,'denied'); return; }
      if (current.backupUnavailable) { finish(item,'backups'); return; }
      const request = {scope:f.scope,path:f.path,revision:current.revision,approved:true};
      request.backupRevision = item.backupRevision;
      submitted = true;
      const result = await consoleRequest('restore',request);
      if (session !== s) return;
      if (result.text !== text || !result.revision) { finish(item,'uncertain'); return; }
      f.bytes = size(text);
      finish(item,'restored');
      if (entries) loadAudit();
    } catch (err) {
      if (session === s) finish(item,errorKey(err,submitted));
    } finally {
      writingFile = false;
      for (const control of panel.querySelectorAll('#fReview button, #fReview textarea, #fReview select')) control.disabled = false;
    }
  }
  async function history(f) {
    if (session || loading || opening || !readable(f)) return;
    const s = start('history',[f]), item = card(s,f);
    try {
      const source = await consoleRequest('read',target(f));
      if (session !== s) return;
      item.source = source;
      const existing = label(add(item.box,'p'),'current');
      // Revision identifiers distinguish backups with identical timestamps.
      add(item.box,'code','',source.revision);
      original(item);
      if (source.backupUnavailable) { label($('fProgress'),'backups'); return; }
      const history = await consoleRequest('versions',target(f));
      if (session !== s) return;
      if (history.revision !== source.revision) { label($('fProgress'),'stale'); return; }
      if (!history.versions.length) { label($('fProgress'),'noHistory'); return; }
      label($('fProgress'),'');
      const picker = label(add(item.box,'label'),'pick');
      const select = add(item.box,'select');
      select.id = picker.htmlFor = 'fVersion';
      for (const v of history.versions) {
        select.add(new Option(date(v.timestamp) + ' · ' + v.bytes + ' B · ' + v.revision.slice(0,12),v.revision));
      }
      const load = button(item.box,'showVersion','f-version-preview',async () => {
        const revision = select.value;
        load.disabled = select.disabled = true;
        item.controls.textContent = '';
        label(item.status,'preparing');
        try {
          const previous = await consoleRequest('version',{
            scope:f.scope,path:f.path,revision:source.revision,backupRevision:revision
          });
          if (session !== s) return;
          if (previous.revision !== revision) { label(item.status,'stale'); return; }
          item.backupRevision = revision;
          label(add(item.controls,'p'),'backup');
          add(item.controls,'code','',revision);
          item.approval = add(item.controls,'div');
          preview(item,previous.text);
        } catch (err) { label(item.status,errorKey(err)); }
        finally { load.disabled = select.disabled = false; }
      });
      item.controls = add(item.box,'div');
      select.onchange = () => { item.controls.textContent = ''; item.pending = null; label(item.status,''); };
    } catch (err) { if (session === s) label($('fProgress'),errorKey(err)); }
  }

  function drawAudit() {
    const log = $('fLog');
    log.textContent = '';
    if (!entries) return;
    const names = {write:'writeOp',restore:'restoreOp',read:'readOp',versions:'listOp',version:'versionOp'};
    for (const entry of entries) {
      const ok = entry.result >= 200 && entry.result < 300;
      if (ok && $('fFailures').checked) continue;
      const row = add(log,'li');
      add(row,'small','',date(entry.timestamp));
      const operation = Object.prototype.hasOwnProperty.call(names,entry.operation) ? tr(names[entry.operation]) : entry.operation;
      add(row,'strong',ok ? '' : 'f-error',operation + ' · HTTP ' + entry.result);
      add(row,'bdi','',locationOf(entry)).dir = 'ltr';
    }
    label($('fAuditStatus'),log.childElementCount ? '' : 'noEntries');
  }
  async function loadAudit() {
    if ($('fAudit').disabled) return;
    const id = accessId;
    $('fAudit').disabled = true;
    label($('fAuditStatus'),'preparing');
    try {
      const result = await consoleRequest('audit');
      if (id !== accessId) return;
      entries = result.entries;
      $('fAuditFilter').hidden = false;
      drawAudit();
    } catch (err) { label($('fAuditStatus'),errorKey(err)); }
    finally { $('fAudit').disabled = false; }
  }
  $('fAudit').onclick = loadAudit;
  $('fFailures').onchange = drawAudit;
  function forgetFiles() {
    accessId++;
    multi = false;
    selected.clear();
    inventory = entries = null;
    $('fInstruction').value = $('fSearch').value = '';
    $('fAuditFilter').hidden = true;
    label($('fAuditStatus'),'');
    close();
    drawAudit();
  }
  $('revoke').addEventListener('click',forgetFiles);
  document.addEventListener('agent-permissions',forgetFiles);
  function renderFiles() {
    $('fBrowser').hidden = !!session || !!consoleFile;
    $('fActivity').hidden = !!consoleFile;
    if (page !== 'files') return;
    for (const el of panel.querySelectorAll('[data-fl]')) {
      if (el.dataset.fl) el.textContent = tr(el.dataset.fl);
    }
    if (!window.AgentPolicy.ready()) {
      label($('fMessage'),'denied');
      return;
    }
    if (consoleFile) {
      if (inventory) {
        const f = inventory.files.find(entry => entry.scope === consoleFile.scope && entry.path === consoleFile.path);
        if (f) f.bytes = size(source);
      }
      return;
    }
    if (session && session.files.some(f => !readable(f))) close();
    if (!session && !inventory && !loading) refresh();
    else if (!session) listFiles();
    drawAudit();
  }
  document.addEventListener('agent-render',renderFiles);
  renderFiles();
})();
