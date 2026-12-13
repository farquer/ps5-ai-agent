'use strict';
(() => {
  const check = $('check'), update = $('updateNow'), notice = $('updateNotice');
  const tr = (zh,en) => language() === 'zh' ? zh : en;
  let busy = false, offer = null, message = null;

  function newer(tag, running) {
    const next = /^v(\d+)\.(\d+)\.(\d+)$/.exec(tag);
    const current = /^v?(\d+)\.(\d+)\.(\d+)(-.*)?$/.exec(running);
    if (!next || !current) return false;
    for (let i=1; i<=3; i++) {
      const delta = Number(next[i]) - Number(current[i]);
      if (delta) return delta > 0;
    }
    return !!current[4];
  }
  function draw() {
    check.disabled = busy || !runtime;
    update.hidden = !!runtime && !runtime.consoleTools;
    update.disabled = check.disabled || !offer || runtime.version !== offer.running;
    notice.textContent = message ? tr(...message) : '';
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
  async function inspect() {
    const running = runtime.version;
    if (!runtime.consoleTools) {
      const response = await getWithTimeout('https://api.github.com/repos/farquer/ps5-ai-agent/releases/latest',
        {credentials:'omit'},12000);
      if (!response.ok) throw Object.assign(Error(),{status:response.status});
      const tag = (await response.json()).tag_name;
      if (!tag) throw Error();
      message = [tag,tag];
      return;
    }
    const state = await consoleRequest('updates/check');
    const {tag,sha256} = state.latest;
    if (!state.checked || !sha256) throw Error();
    if (!newer(tag,running)) {
      message = ['没有可用更新。','No updates available.'];
    } else if (!state.local && playStationBrowser) {
      message = [tag+' 可用，请从 PS5 媒体图标打开后更新。',tag+' available. Open the Media shortcut to update.'];
    } else if (state.local && state.storageError) {
      throw Object.assign(Error(),{status:503});
    } else {
      offer = {tag,sha256,local:state.local,running};
      message = state.local ?
        [tag+' 可用，更新后需用加载器重新加载。',tag+' available. Reload the ELF after updating.'] :
        [tag+' 可用，将下载到此设备。',tag+' available for download to this device.'];
    }
  }
  async function install({tag,sha256,local}) {
    const {data} = await consoleRequest('updates/download',{sha256});
    if (!local) {
      save(data,tag);
      message = ['已请求下载 '+tag+'。请核对 SHA-256 后用加载器加载。','Download requested for '+tag+'. Check SHA-256 before loading.'];
      return;
    }
    const {current} = await consoleRequest('updates/stage',{sha256,data,approved:true});
    if (!current || current.sha256 !== sha256) throw Error();
    const file = '/data/ps5-ai-agent/updates/'+current.file;
    message = [tag+' 已核验并保存。请用加载器加载 '+file+' 后生效。',tag+' verified and saved. Load '+file+' to apply it.'];
  }
  async function run(apply) {
    if (busy || !runtime || (apply && update.disabled)) return;
    const target = offer;
    busy = true;
    offer = null;
    message = apply ? ['正在下载并核验…','Downloading and verifying…'] : ['正在检查更新…','Checking for updates…'];
    draw();
    try {
      if (apply) await install(target);
      else await inspect();
    } catch (error) {
      const errors = {
        403:['请在 PS5 本机更新。','Update from the console.'],
        404:['没有找到稳定版。','No stable release found.'],
        409:['版本已变化，请重新检查更新。','Release changed. Check again.'],
        422:['文件核验失败，请重新检查更新。','Verification failed. Check again.'],
        429:['另一项更新正在进行，请稍后重试。','Update in progress. Try again later.'],
        503:['请检查更新目录权限和可用空间。','Check update folder permissions and available space.']
      };
      message = errors[error.status] || ['更新请求失败，请检查网络后重试。','Update request failed. Check your connection and try again.'];
    } finally {
      busy = false;
      draw();
    }
  }
  check.onclick = () => run(false);
  update.onclick = () => run(true);
  document.addEventListener('agent-render',draw);
  document.addEventListener('agent-status',draw);
  draw();
})();
