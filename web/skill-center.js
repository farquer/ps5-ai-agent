/* Skill documents are displayed as text. They are never rendered as HTML or executed. */
(function () {
  'use strict';
  const root = $('skills');
  if (!root) return;
  const consoleBrowser = document.documentElement.classList.contains('ps5-browser');
  const labels = {
    library:['已安装的技能','Installed skills'],
    refresh:['刷新列表','Refresh list'],
    local:['本机可管理技能。修改对所有连接设备生效。','Manage skills here on the console. Changes apply to all connected devices.'],
    lan:['局域网只允许查看和预览。请在 PS5 本机页面确认修改。','LAN access is for inspection and preview. Confirm changes in the browser on the PS5.'],
    loading:['正在读取技能…','Loading skills…'],
    offline:['需要连接 PS5 原生服务。','Connect to the native PS5 service to manage skills.'],
    pick:['选择技能','Choose a skill'],
    builtin:['ELF 内置','Bundled in ELF'],
    override:['本机更新','Local override'],
    user:['自定义','Custom'],
    enabled:['已启用','Enabled'], disabled:['已停用','Disabled'],
    inspect:['查看原文和 SHA-256','View source and SHA-256'],
    enable:['启用','Enable'], disable:['停用','Disable'],
    reset:['恢复内置版本','Restore built-in'], remove:['删除自定义技能','Delete custom skill'],
    edit:['编辑副本','Edit a copy'], create:['新建自定义技能','New custom skill'],
    import:['本地导入与更新','Import or update locally'],
    consoleHelp:['在下方编辑或粘贴完整的 SKILL.md（最多 16 KiB）。使用原名称更新，或用 user- 开头的新名称创建技能，最多 8 个。',
      'Edit or paste a complete SKILL.md below (up to 16 KiB). Keep its name to update it, or use a new user- name to create up to eight custom skills.'],
    help:['选择 Markdown 文件或粘贴完整 SKILL.md，最多 16 KiB。保留原名称可更新已有技能，使用 user- 开头的新名称可创建自定义技能，最多 8 个。','Choose a Markdown file or paste a complete SKILL.md up to 16 KiB. Keep the existing name to update it. Use a new user- name for a custom skill, up to eight.'],
    warning:['仅导入可信内容。启用后，选中此技能并批准发送时，模型会收到其中的指令。技能无法执行代码，也不能授予额外文件权限。','Only import trusted instructions. When you select an enabled skill and approve a request, its instructions go to the model. Skills cannot execute code or grant file access.'],
    choose:['选择 SKILL.md','Choose SKILL.md'], draft:['技能文档','Skill document'],
    preview:['检查并预览','Validate and preview'], apply:['确认安装','Confirm installation'],
    confirm:['确认更改','Confirm change'], cancel:['取消','Cancel'],
    old:['当前文档','Current document'], proposed:['待安装文档','Proposed document'],
    fresh:['尚未安装','New skill'], noChange:['内容与当前技能相同。','The document is unchanged.'],
    saved:['已保存。','Saved.'], busy:['正在处理…','Working…'],
    invalid:['请检查 UTF-8、16 KiB 上限、名称、描述和非空正文。名称仅限内置 ID 或 user- 开头的小写字母、数字和单连字符，最长 48 个字符。','Check UTF-8, the 16 KiB limit, name, description and nonempty body. Use a built-in ID or a user- name with lowercase letters, digits and single hyphens, up to 48 characters.'],
    stale:['技能或预览已变化，请刷新列表并重新预览。','The skill or preview changed. Refresh the list and review again.'],
    failed:['无法读取或保存技能，请检查主机项目目录和技能文件权限。','Could not load or save skills. Check the project directory and skill file permissions.'],
    resetHint:['移除本机修改并重新启用 ELF 内置版本。','Remove local changes and enable the built-in version.'],
    removeHint:['删除此自定义技能及其内容。此操作无法撤销。','This permanently removes the custom skill and its content.']
  };
  const titles = {
    'ps5-app-localization':['本地化应用文本','Localize app strings'],
    'ps5-console-report':['解读主机快照','Interpret console snapshot'],
    'ps5-file-review':['解读文件与日志','Review files and logs'],
    'ps5-storage-inventory':['整理存储清单','Organize storage inventory']
  };
  const tr = key => labels[key][language() === 'zh' ? 0 : 1];
  const title = row => titles[row.id] ? titles[row.id][language() === 'zh' ? 0 : 1] : row.id;
  // Static markup only. Filenames and imported text are assigned via textContent/value.
  root.innerHTML = `
    <article>
      <div class="skill-row"><h2 data-sk="library"></h2><button id="skillsRefresh" data-sk="refresh"></button></div>
      <p id="skillAccess"></p>
      <div id="skillLibrary" hidden>
        <label for="skillPick" data-sk="pick"></label><select id="skillPick"></select>
        <p id="skillOrigin"></p><p id="skillDescription"></p>
        <details><summary data-sk="inspect"></summary><code id="skillDigest"></code><pre id="skillSource" tabindex="0"></pre></details>
        <div class="skill-row"><button id="skillEdit" data-sk="edit"></button>
          <button id="skillToggle"></button><button id="skillReset"></button></div>
      </div>
    </article>
    <article id="skillImport" hidden>
      <details id="skillAdvanced"><summary data-sk="import"></summary><p data-sk="help"></p>
      <div class="skill-row"><button id="skillNew" data-sk="create"></button>
        <label class="button" for="skillFile" data-sk="choose"></label>
        <input type="file" id="skillFile" accept=".md,text/markdown"></div>
      <label for="skillDraft" data-sk="draft"></label>
      <textarea id="skillDraft" rows="7" spellcheck="false" maxlength="16384" dir="auto"></textarea>
      <button class="primary" id="skillPreview" data-sk="preview"></button></details>
    </article>
    <article id="skillDecision" tabindex="-1" hidden>
      <h2 id="skillAction"></h2><p id="skillCaution"></p>
      <div class="compare" id="skillComparison">
        <div><h3 data-sk="old"></h3><pre tabindex="0" id="skillBefore"></pre></div>
        <div><h3 data-sk="proposed"></h3><pre tabindex="0" id="skillAfter"></pre></div>
      </div>
      <code id="skillNewDigest"></code>
      <div class="skill-row"><button id="skillCancel" data-sk="cancel"></button>
        <button class="primary" id="skillApprove"></button></div>
    </article>
    <p id="skillCenterNotice" role="status"></p>`;

  if (consoleBrowser) {
    $('skillFile').hidden = root.querySelector('label[for="skillFile"]').hidden = true;
    root.querySelector('[data-sk="help"]').dataset.sk = 'consoleHelp';
  }

  let items = [], loaded = false, local = false, loading = null, busy = false;
  let selected = '', draft = '', decision = null, notice = '', lastLanguage;
  const lookup = id => items.find(item => item.id === id);
  const active = id => !!(loaded && lookup(id) && lookup(id).enabled);
  const rows = () => items.slice();
  const current = () => lookup(selected);
  const enabledLabel = row => tr(row.enabled ? 'enabled' : 'disabled');
  function render() {
    if (page !== 'skills') return;
    const changed = lastLanguage !== language();
    if (changed) {
      root.querySelectorAll('[data-sk]').forEach(el => { el.textContent = tr(el.dataset.sk); });
      lastLanguage = language();
    }
    const row = current();
    const locked = !!loading || busy;
    $('skillAccess').textContent = tr(loaded ? (local ? 'local' : 'lan') : (loading ? 'loading' : 'offline'));
    $('skillLibrary').hidden = !row;
    $('skillImport').hidden = !loaded;
    $('skillsRefresh').disabled = locked;
    if (row) {
      const picker = $('skillPick');
      const choices = items.map(item => title(item) + ' · ' + enabledLabel(item));
      if (changed || picker.options.length !== choices.length ||
          choices.some((label,i) => picker.options[i].text !== label || picker.options[i].value !== items[i].id)) {
        picker.textContent = '';
        items.forEach((item,i) => picker.appendChild(new Option(choices[i],item.id)));
      }
      picker.value = row.id;
      $('skillOrigin').textContent = row.id + ' · ' + tr(row.source) + ' · ' + enabledLabel(row);
      $('skillDescription').textContent = row.text.split(/\r?\n/,3)[2].slice(13);
      $('skillDigest').textContent = 'SHA-256 ' + row.hash;
      $('skillSource').textContent = row.text;
      $('skillToggle').hidden = !local;
      $('skillToggle').textContent = tr(row.enabled ? 'disable' : 'enable');
      $('skillReset').hidden = !local || (row.source === 'builtin' && row.enabled);
      $('skillReset').textContent = tr(row.source === 'user' ? 'remove' : 'reset');
    }
    for (const id of ['skillPick','skillToggle','skillReset','skillEdit','skillFile','skillNew','skillDraft','skillCancel']) {
      $(id).disabled = locked;
    }
    $('skillPreview').disabled = locked || !draft;
    $('skillDecision').hidden = !decision;
    $('skillApprove').hidden = !local;
    $('skillApprove').disabled = locked || !decision || !local;
    if (decision) {
      const {action, target, original} = decision;
      const installing = action === 'apply';
      const label = installing ? 'preview' : action === 'toggle' ? (target.enabled ? 'enable' : 'disable') :
        (original.source === 'user' ? 'remove' : 'reset');
      $('skillAction').textContent = tr(label) + ' · ' + target.id;
      $('skillCaution').textContent = installing ? tr('warning') + ' ' + enabledLabel(target) :
        (action === 'toggle' ? title(original) : tr(label + 'Hint'));
      $('skillComparison').hidden = $('skillNewDigest').hidden = !installing;
      $('skillBefore').textContent = original ? original.text : tr('fresh');
      $('skillAfter').textContent = installing ? target.text : '';
      $('skillNewDigest').textContent = installing ? 'SHA-256 ' + target.hash : '';
      $('skillApprove').textContent = tr(installing ? 'apply' : 'confirm');
    }
    $('skillCenterNotice').textContent = busy ? tr('busy') : notice ? tr(notice) : '';
  }

  function failure(err) {
    decision = null;
    notice = ({403:'lan',409:'stale',422:'invalid'})[err.status] || 'failed';
  }
  function refresh() {
    if (loading) return loading;
    const run = async () => {
      try {
        const result = await consoleRequest('skills/list');
        if (!Array.isArray(result.skills)) throw Error();
        items = result.skills.map(row => Object.freeze(row));
        local = result.local === true;
        loaded = true;
        if (!current()) selected = items.length ? items[0].id : '';
        if (decision) {
          const row = lookup(decision.target.id);
          if ((row ? row.revision : 'new') !== decision.target.revision) failure({status:409});
        }
        return rows();
      } catch (err) {
        items = [];
        local = loaded = false;
        failure(err);
        throw err;
      } finally {
        loading = null;
        render();
        document.dispatchEvent(new Event('agent-skills'));
      }
    };
    loading = run();
    render();
    return loading;
  }
  window.AgentSkills = Object.freeze({
    refresh, rows, active, get loaded() { return loaded; },
    ids:() => items.filter(row => row.enabled).map(row => row.id),
    prompt:id => active(id) ? lookup(id).text : null
  });

  async function operate(action) {
    if (busy || loading) return;
    busy = true;
    notice = '';
    render();
    try { await action(); }
    catch (err) { failure(err); }
    finally {
      busy = false;
      render();
      if (decision) $('skillDecision').focus();
    }
  }
  function setDraft(value) {
    $('skillAdvanced').open = true;
    draft = value;
    $('skillDraft').value = value;
    decision = null;
    notice = '';
    render();
    $('skillDraft').focus();
  }
  $('skillsRefresh').onclick = () => {
    notice = '';
    decision = null;
    refresh().catch(() => {});
  };
  $('skillPick').onchange = () => {
    selected = $('skillPick').value;
    notice = '';
    decision = null;
    render();
  };
  $('skillEdit').onclick = () => setDraft(current().text);
  $('skillNew').onclick = () => {
    let i = 1;
    while (lookup('user-skill-' + i)) i++;
    setDraft('---\nname: user-skill-' + i + '\ndescription: \n---\n\n');
  };
  $('skillFile').onchange = () => operate(async () => {
    const file = $('skillFile').files[0];
    $('skillFile').value = '';
    if (!file) return;
    if (!/\.md$/i.test(file.name) || file.size > 16384) throw {status:422};
    try {
      const bytes = await readBytes(file);
      setDraft(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes));
    } catch (err) { throw {status:422}; }
  });
  $('skillDraft').oninput = () => {
    draft = $('skillDraft').value;
    decision = null;
    notice = '';
    render();
  };
  $('skillToggle').onclick = () => stage('toggle');
  $('skillReset').onclick = () => stage('reset');
  function stage(action) {
    const original = current();
    if (!local || !original) return;
    notice = '';
    decision = {action, original, target:{id:original.id, revision:original.revision, enabled:!original.enabled}};
    render();
    $('skillDecision').focus();
  }
  $('skillPreview').onclick = () => operate(async () => {
    decision = null;
    const target = await consoleRequest('skills/preview', {text:draft});
    const original = lookup(target.id);
    if ((original ? original.revision : 'new') !== target.revision || target.text !== draft) throw {status:409};
    if (original && original.hash === target.hash) { notice = 'noChange'; return; }
    decision = {action:'apply', target, original};
  });
  $('skillCancel').onclick = () => { decision = null; notice = ''; render(); };
  $('skillApprove').onclick = () => operate(async () => {
    if (!local || !decision) return;
    const {action, target} = decision;
    const payload = {id:target.id, revision:target.revision, approved:true};
    if (action === 'apply') Object.assign(payload,{text:target.text,hash:target.hash});
    if (action === 'toggle') payload.enabled = target.enabled;
    await consoleRequest('skills/' + action, payload);
    decision = null;
    selected = target.id;
    if (action === 'apply') draft = $('skillDraft').value = '';
    await refresh();
    notice = 'saved';
  });

  function onStatus() {
    if (runtime && runtime.consoleTools && !loaded && !loading && !notice) refresh().catch(() => {});
    else render();
  }
  document.addEventListener('agent-status', onStatus);
  document.addEventListener('agent-render', render);
  onStatus();
})();
