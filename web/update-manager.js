'use strict';
(() => {
  const mount = $('updateManager');
  if (!mount) return;
  mount.hidden = true;
  const consoleBrowser = document.documentElement.classList.contains('ps5-browser');
  const label = (zh, en) => language() === 'zh' ? zh : en;
  const add = (type, id) => {
    const node = document.createElement(type);
    if (id) node.id = id;
    mount.appendChild(node);
    mount.appendChild(document.createTextNode(' '));
    return node;
  };
  const title = add('h2');
  const running = add('p','updateVersions');
  const trust = add('p','updateSource');
  const hash = add('pre','updateHash');
  const fetchElf = add('button','updateFetch');
  const picker = add('button','updateSelect');
  const file = add('input','updateFile');
  file.type = 'file';
  file.accept = '.elf';
  file.hidden = true;
  const notice = add('p','updateNotice');
  notice.setAttribute('role', 'status');
  const saveFile = add('button','updateSave');
  const stage = add('button','updateStage');
  const prompt = add('p','updateApproval');
  const cancel = add('button','updateCancel');
  const confirm = add('button','updateConfirm');
  const storage = add('p','updateStorage');
  const current = add('button','updateCurrent');
  const previous = add('button','updatePrevious');
  const usage = add('p');
  const originWarning = add('p');
  const official = add('a','updateOfficial');
  official.className = 'button';
  official.target = '_blank';
  official.rel = 'noopener noreferrer';
  official.href = 'https://github.com/farquer/ps5-ai-agent/releases';
  fetchElf.className = confirm.className = 'primary';

  let state = null, busy = false, verified = '', pending = false, visible = false;
  let message = null;
  function draw() {
    if (mount.hidden) return;
    const latest = state && state.latest;
    const local = state && state.local;
    const saved = state && state.current;
    const older = state && state.previous;
    const target = latest && latest.tag;
    title.textContent = label('核验并保存 PS5 版本', 'Verify and save a PS5 release');
    running.textContent = label('运行版本 ', 'Running ') + runtime.version;
    if (target) {
      running.textContent += (state.checked ? label(' · 最近查询的稳定版 ', ' · Last stable release checked ') :
        label(' · 内置校验版本 ', ' · Bundled reference ')) + target + ' · ' + latest.size.toLocaleString() + ' B';
    }
    trust.textContent = state && state.checked ?
      (consoleBrowser ? label('核验使用本次运行中最近一次从 GitHub 取得的 SHA-256。',
        'Checks use the latest GitHub SHA-256 fetched during this run.') : label('使用本次运行中最近一次从 GitHub 取得的 SHA-256。断网时可选择相同版本的 ELF。',
        'Uses the last GitHub SHA-256 fetched in this session. Offline, choose the same release ELF.')) :
      label('点击「检查更新」查询最新稳定版。首次联网成功前，只能核验内置摘要对应的版本。',
        'Use Check for updates to find the latest stable release. Until then, only the bundled digest is available.');
    hash.textContent = latest ? 'SHA-256  ' + latest.sha256 : '';
    fetchElf.textContent = label('下载并核验 ', 'Fetch and verify ') + (target || 'ELF');
    picker.textContent = label('选择已有 ELF 核验', 'Verify an existing ELF');
    saveFile.textContent = label('保存到此设备', 'Save to this device');
    stage.textContent = label('在主机上暂存', 'Stage on console');
    prompt.textContent = label('确认暂存 ', 'Stage ') + target +
      label('？保留上一次暂存版本，更早的副本将被移除。', '? The last staged file stays available. An older copy will be removed.');
    cancel.textContent = label('取消', 'Cancel');
    confirm.textContent = label('确认暂存', 'Confirm staging');
    picker.hidden = consoleBrowser;
    saveFile.hidden = consoleBrowser || !verified || pending;
    stage.hidden = !verified || pending || !local || state.storageError ||
      !!(saved && saved.sha256 === latest.sha256);
    prompt.hidden = cancel.hidden = confirm.hidden = !pending;
    current.hidden = consoleBrowser || !saved;
    previous.hidden = consoleBrowser || !older;
    storage.hidden = !state || (!state.storageError && !saved);
    storage.textContent = state && state.storageError ?
      label('暂存区不可用，请检查 updates 目录权限和索引。', 'Staging unavailable. Check permissions and the index in updates/.') :
      label('暂存目录 ', 'Staging directory ') + '/data/homebrew/ps5-ai-agent/updates/';
    if (consoleBrowser && saved && !state.storageError) {
      const describe = entry => entry.tag + ' · /data/homebrew/ps5-ai-agent/updates/' + entry.file;
      storage.textContent = label('暂存版 ', 'Staged ') + describe(saved);
      if (older) storage.textContent += '\n' + label('上一版 ', 'Previous ') + describe(older);
    }
    if (saved) current.textContent = label('保存暂存版 ', 'Save staged ') + saved.tag + ' · ' + saved.file;
    if (older) previous.textContent = label('保存上一版 ', 'Save previous ') + older.tag + ' · ' + older.file;
    for (const button of [fetchElf,picker,stage,saveFile,current,previous,cancel,confirm])
      button.disabled = busy || !latest || (pending && button !== cancel && button !== confirm);
    if (consoleBrowser) $('check').disabled = busy || pending;
    notice.textContent = busy ? label('正在处理…', 'Working…') : message ? label(...message) : '';
    usage.textContent = label('仅本机可暂存。暂存不改变当前运行版本。需要更新或回退时，手动加载已核验的 ELF。',
      'Only the local console can stage files. Staging leaves the running version unchanged. Manually load a verified ELF to update or roll back.');
    if (consoleBrowser) usage.textContent += label(' 如需选择已有文件或另存到设备，请使用手机或电脑。',
      ' Use a phone or computer to select an existing file or save a copy.');
    originWarning.hidden = location.protocol === 'https:' || local;
    originWarning.textContent = label('局域网 HTTP 为明文传输。加载前请通过 GitHub 独立核对下载文件的 SHA-256。',
      'LAN HTTP is unencrypted. Independently compare the saved file with the GitHub SHA-256 before loading it.');
    official.textContent = label('打开 GitHub 发行版', 'Open GitHub releases');
  }

  function save(data, tag) {
    const raw = atob(data);
    const bytes = new Uint8Array(raw.length);
    for (let i=0; i<bytes.length; ++i) bytes[i] = raw.charCodeAt(i);
    const href = URL.createObjectURL(new Blob([bytes], {type:'application/octet-stream'}));
    const a = document.createElement('a');
    a.href = href;
    a.download = 'ps5-ai-agent-' + tag + '.elf';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 60000);
  }

  function encode(bytes) {
    let raw = '';
    for (let i=0; i<bytes.length; i+=8192)
      raw += String.fromCharCode.apply(null,bytes.subarray(i,i+8192));
    return btoa(raw);
  }

  async function run(action, selected) {
    if (busy) return;
    busy = true;
    pending = false;
    message = null;
    if (action !== 'stage' && action !== 'export') verified = '';
    draw();
    const api = body => consoleRequest('updates/' + action, body);
    try {
      const latest = state && state.latest;
      if (action === 'check' || action === 'status') {
        state = await api({});
        if (action === 'check') message = ['已从 GitHub 取得版本、大小和 SHA-256。','Fetched release version, size and SHA-256 from GitHub.'];
      } else if (action === 'stage') {
        state = await api({sha256:latest.sha256,data:verified,approved:true});
        message = ['已暂存并回读验证。运行版本未变。','Staged and verified by rereading. Running version unchanged.'];
      } else if (action === 'export') {
        const result = await api({sha256:selected.sha256});
        save(result.data,selected.tag);
        message = ['已重新核对存档摘要并准备下载。','Stored digest rechecked. Download prepared.'];
      } else {
        if (action === 'verify') {
          if (selected.size !== latest.size) throw Object.assign(Error(),{status:422});
          const data = encode(new Uint8Array(await readBytes(selected)));
          await api({sha256:latest.sha256,data});
          verified = data;
        } else {
          verified = (await api({sha256:latest.sha256})).data;
        }
        message = ['文件大小、PS5 ELF 头和 SHA-256 均通过核验。','Size, PS5 ELF header and SHA-256 verified.'];
      }
    } catch (error) {
      verified = '';
      const errors = {
        403:['只能在主机本机确认暂存。','Confirm staging on the console itself.'],
        404:['找不到公开稳定版。','No public stable release found.'],
        409:['版本已变化，请重新检查更新。','Release changed. Check for updates again.'],
        422:['核验失败。请选择对应版本的 ps5-ai-agent.elf。','Verification failed. Choose the matching ps5-ai-agent.elf.'],
        429:['已有核验操作进行中，请稍后重试。','Another update operation is in progress. Retry shortly.'],
        503:['暂存失败。请检查存档完整性、目录权限和空间。','Staging failed. Check existing files, directory permissions and free space.']
      };
      message = errors[error.status] || (consoleBrowser ?
        ['无法取得可信文件或版本信息，请检查主机网络。', 'Could not retrieve trusted release data. Check the console network.'] :
        ['无法取得可信文件或版本信息。可以选择与上方摘要对应的本地 ELF。',
          'Could not retrieve trusted release data. Select a local ELF matching the digest above.']);
    } finally {
      busy = false;
      draw();
    }
  }

  function renderManager() {
    const show = page === 'updates' && runtime && runtime.consoleTools;
    mount.hidden = !show;
    if (!show) {
      visible = false;
      pending = false;
      if (consoleBrowser) $('check').disabled = false;
      return;
    }
    if (!visible) {
      visible = true;
      run('status');
    }
    draw();
  }

  $('check').addEventListener('click', () => { if (visible) run('check'); });
  fetchElf.onclick = () => run('download');
  picker.onclick = () => { file.value = ''; file.click(); };
  file.onchange = () => { if (file.files.length) run('verify',file.files[0]); };
  saveFile.onclick = () => save(verified,state.latest.tag);
  stage.onclick = () => { pending = true; draw(); };
  cancel.onclick = () => { pending = false; draw(); };
  confirm.onclick = () => { if (pending) run('stage'); };
  current.onclick = () => run('export',state.current);
  previous.onclick = () => run('export',state.previous);
  document.addEventListener('agent-render',renderManager);
  document.addEventListener('agent-status',renderManager);
  renderManager();
})();
