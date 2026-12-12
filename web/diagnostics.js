/* Local, read-only checks and a bounded history for this page session. */
(() => {
  'use strict';
  const root = $('diagnostics');
  const consoleBrowser = document.documentElement.classList.contains('ps5-browser');
  if (!root) return;
  const tr = (en, zh) => language() === 'zh' ? zh : en;
  const visible = () => !root.hidden && !document.hidden;
  let report, address = '', interval, locale, busy = false, sampling = false, failed = false;
  let result = '', confirming = false;
  const samples = [];

  function add(parent, tag, text, id) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (id) node.id = id;
    parent.appendChild(node);
    return node;
  }
  function card(title) {
    const node = add(root, 'article');
    add(node, 'h2', title);
    return node;
  }
  function button(parent, label, id, action) {
    const node = add(parent, 'button', label, id);
    node.type = 'button';
    node.onclick = action;
    return node;
  }
  function row(parent, label, value, warning = false) {
    add(parent, 'dt', label);
    add(parent, 'dd', value).className = warning ? 'diagWarning' : '';
  }

  function layout() {
    locale = language();
    root.textContent = '';
    const summary = card(tr('Service checks', '服务检查'));
    const actions = add(summary, 'div');
    button(actions, tr('Refresh checks', '刷新检查'), 'diagRefresh', () => refresh());
    const exportLabel = consoleBrowser ? tr('View diagnostic JSON', '查看诊断 JSON') : tr('Download JSON', '下载诊断 JSON');
    button(actions, exportLabel, 'diagExport', download).className = 'primary';
    add(summary, 'p', '', 'diagMessage').setAttribute('role', 'status');
    add(summary, 'dl', '', 'diagChecks');
    add(summary, 'p', tr('Exports omit addresses, paths, logs, file contents and credentials. No requests are sent to AI providers.',
                         '导出内容不含地址、路径、日志、文件内容或密钥。不会向 AI 服务商发送请求。'));
    const details = add(summary, 'details');
    add(details, 'summary', consoleBrowser ? tr('Diagnostic JSON', '诊断 JSON') : tr('View JSON or copy manually', '查看或手动复制 JSON'));
    add(details, 'pre', '', 'diagJSON').tabIndex = 0;
    if (consoleBrowser) add(details, 'p', tr('To save the report, open Diagnostics on a phone or computer.',
      '如需保存报告，请在手机或电脑上打开「诊断」。'));

    const history = card(tr('Live trends', '状态趋势'));
    add(history, 'p', '', 'diagSampling');
    add(history, 'div', '', 'diagTrends');
    const startup = card(tr('First startup attempt', '本次启动的首次尝试'));
    add(startup, 'p', tr('Timings and codes stay unchanged after retries. Current status is shown above.',
                         '重试后仍保留首次尝试的耗时与错误码。当前状态请看上方。'));
    add(startup, 'dl', '', 'diagStages');
    const directories = card(tr('Directory permissions', '目录权限'));
    add(directories, 'dl', '', 'diagPermissions');
    add(directories, 'p', tr('Checks access and private directory modes without writing files. Some directories are created on first use.',
                             '只检查访问权限和私有目录模式，不写入文件。部分目录会在首次使用时创建。'));
    const icon = card(tr('Media shortcut', '媒体图标'));
    add(icon, 'dl', '', 'diagAssets');
    add(icon, 'p', '', 'diagIconHelp');
    button(icon, tr('Review registration retry', '查看重新注册方案'), 'diagRetry', () => {
      confirming = true;
      result = '';
      controls();
      $('diagCancel').focus();
    });
    const approval = add(icon, 'div', '', 'diagApproval');
    add(approval, 'p', tr('Register only PS5 AI Agent (AIAG03010) again? Valid custom files are preserved. Damaged nonempty files are backed up before replacement. Check Media on your PS5 afterwards.',
                          '仅重新注册 PS5 AI Agent（AIAG03010）？保留有效的自定义文件，替换损坏的非空文件前先备份。操作后请在 PS5 的“媒体”中确认。'));
    button(approval, tr('Cancel', '取消'), 'diagCancel', () => {
      confirming = false;
      controls();
      $('diagRetry').focus();
    });
    button(approval, tr('Approve once and retry', '允许一次并重试'), 'diagApprove', repair).className = 'primary';
    add(icon, 'p', '', 'diagRepairStatus').setAttribute('role', 'status');
  }

  function label(code) {
    const labels = {
      ok: tr('OK', '正常'), unavailable: tr('Unavailable', '不可用'), ready: tr('Ready', '已就绪'),
      starting: tr('Starting', '正在启动'), retrying: tr('Retrying', '正在重试'), disabled: tr('Disabled', '已关闭'),
      waiting: tr('Waiting for LAN', '等待局域网'), direct: tr('Direct HTTP', 'HTTP 直连'),
      paired: tr('Paired HTTPS', 'HTTPS 证书配对'), registered: tr('Registration accepted', '注册请求成功'),
      cached: tr('Previous registration recorded', '有历史注册记录'), failed: tr('Failed', '失败'),
      not_applicable: tr('Desktop simulation', '桌面模拟'), embedded: tr('Bundled file valid', '内置文件有效'),
      missing: tr('Absent', '不存在'), invalid: tr('Invalid', '无效'), unsafe: tr('Check privacy permissions', '检查私有权限'),
      read_only: tr('Write access unavailable', '不可写')
    };
    return labels[code] || code || '—';
  }
  const codeText = code => code < 0 ? code + ' (0x' + (code >>> 0).toString(16).toUpperCase() + ')' : String(code);
  function controls() {
    const retry = !!report && report.platform === 'PS5' && report.canRetry === true;
    $('diagRefresh').disabled = busy;
    $('diagExport').disabled = !report || busy;
    $('diagRetry').hidden = !retry || confirming;
    $('diagRetry').disabled = busy;
    $('diagApproval').hidden = !retry || !confirming;
    $('diagApprove').disabled = busy || !retry || !confirming;
    $('diagMessage').textContent = busy ? tr('Checking…', '检查中…') :
      failed ? tr('Could not load diagnostics. Check the connection and refresh.', '诊断读取失败，请检查连接后刷新。') : '';
    const messages = {
      success: tr('Registration accepted. Verify the icon in Media.', '注册请求成功，请到“媒体”确认图标。'),
      denied: tr('Requires confirmation on the local PS5 page.', '需要在 PS5 本机页面确认。'),
      busy: tr('Registration in progress. Refresh before retrying.', '正在注册，请稍后刷新。'),
      unsupported: tr('Single-title registration is unavailable here.', '此环境不支持单独注册这一图标。'),
      failed: tr('Registration failed. Check the code and startup.log.', '注册失败，请检查错误码和 startup.log。')
    };
    $('diagRepairStatus').textContent = messages[result] || '';
  }

  function drawReport() {
    controls();
    for (const id of ['diagChecks', 'diagAssets', 'diagStages', 'diagPermissions', 'diagIconHelp', 'diagJSON']) $(id).textContent = '';
    if (!report) return;
    $('diagJSON').textContent = JSON.stringify(report, null, 2);
    const service = $('diagChecks'), desktop = report.platform === 'desktop';
    row(service, tr('Runtime', '运行环境'), (desktop ? label('not_applicable') : 'PS5') + ' · ' + report.version);
    row(service, tr('Local listener', '本机服务'), label(report.local), report.local !== 'ready');
    row(service, tr('LAN access', '局域网访问'), label(report.lanMode) + (report.lan === report.lanMode ? '' : ' · ' + label(report.lan)),
        !['ready', 'disabled'].includes(report.lan));
    if (address && report.lan === 'ready') row(service, tr('Phone address', '手机访问地址'), address);
    if (!desktop) row(service, tr('Notification language', '通知语言'), report.notificationLanguage === 'zh' ? '中文' : 'English');
    const health = report.health;
    if (health.firmware) row(service, tr('Firmware', '固件版本'), health.firmware);
    const volume = health.totalBytes > 0 && Number.isFinite(health.freeBytes);
    row(service, tr('Storage free / total', '剩余 / 总空间'), volume ?
        gib(health.freeBytes) + ' / ' + gib(health.totalBytes) : label('unavailable'), !volume || health.freeBytes === 0);
    const errors = {notification:tr('Notification error', '通知错误'), lan:tr('LAN code', '局域网错误码'), launcher:tr('Shortcut code', '图标错误码')};
    for (const key of Object.keys(errors)) if (report.errors[key]) row(service, errors[key], codeText(report.errors[key]), true);
    const stage = {log:tr('Log & notification', '启动日志与通知'), platform:tr('Instance check', '实例检查'),
      local:tr('Local HTTP', '本机 HTTP'), shortcut:tr('Media shortcut', '媒体图标'), lan:tr('LAN', '局域网')};
    for (const event of report.stages) {
      const duration = event.ms === null ? '—' : event.ms + ' ms';
      row($('diagStages'), stage[event.name], duration + (event.code ? ' · ' + codeText(event.code) : ''), !!event.code);
    }
    const dirs = {data:tr('Agent data', '项目数据'), workspace:tr('Workspace', '工作区'),
      providers:tr('Provider settings', '服务商设置'), backups:tr('Backups', '备份')};
    for (const key of Object.keys(dirs)) {
      const state = report.permissions[key];
      row($('diagPermissions'), dirs[key], label(state), !['ok', 'missing'].includes(state));
    }
    row($('diagAssets'), tr('Registration', '注册状态'), label(report.shortcut), report.shortcut === 'failed');
    for (const key of ['icon', 'params']) {
      const state = report.assets[key];
      row($('diagAssets'), key === 'icon' ? 'icon0.png' : 'param.json', label(state), !['ok', 'embedded'].includes(state));
    }
    $('diagIconHelp').textContent = desktop ?
      tr('Desktop simulation checks bundled assets only. It cannot register an icon on a PS5.', '桌面模拟仅检查内置文件，无法在 PS5 上注册图标。') :
      tr('Registration records cannot confirm visibility. Check Media on the PS5. Retry is only available on the local console page.',
         '注册记录无法确认图标是否显示，请在 PS5 的“媒体”中检查。只能在主机本地页面重试。');
  }

  const gib = bytes => (bytes / 1073741824).toFixed(2) + ' GiB';
  const uptime = seconds => Math.floor(seconds / 3600) + ' h ' + Math.floor(seconds / 60 % 60) + ' min';
  function plot(parent, values) {
    const numbers = values.filter(Number.isFinite);
    if (!numbers.length) return;
    const canvas = add(parent, 'canvas');
    canvas.width = 320;
    canvas.height = 64;
    canvas.setAttribute('aria-hidden', 'true');
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const low = Math.min(...numbers), high = Math.max(...numbers);
    ctx.strokeStyle = ctx.fillStyle = getComputedStyle(parent).getPropertyValue('--accent').trim();
    ctx.lineWidth = 3;
    let last = false;
    ctx.beginPath();
    values.forEach((value, i) => {
      if (!Number.isFinite(value)) { last = false; return; }
      const x = 4 + i * 312 / Math.max(1, values.length - 1);
      const y = high > low ? 59 - (value - low) / (high - low) * 54 : 32;
      if (last) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
      ctx.fillRect(x - 2, y - 2, 4, 4);
      last = true;
    });
    ctx.stroke();
  }
  function trends() {
    const parent = $('diagTrends');
    parent.textContent = '';
    $('diagSampling').textContent = tr('Every 15 s while visible. Last 40 samples in this tab. IPv4 indicates an assigned address only.',
      '页面可见时每 15 秒采样，当前标签页仅保留最近 40 次。IPv4 仅表示已分配地址。') + ' · ' + samples.length + '/40';
    const readings = [
      ['cpuC', tr('CPU temperature', 'CPU 温度'), n => n + ' °C'],
      ['socC', tr('SoC temperature', 'SoC 温度'), n => n + ' °C'],
      ['freeBytes', tr('Free storage', '剩余空间'), gib],
      ['uptimeSeconds', tr('System uptime', '系统运行时间'), uptime],
      ['networkState', 'IPv4', n => n ? tr('Assigned', '已分配') : tr('No address', '无地址')]
    ];
    for (const [key, title, format] of readings) {
      const values = samples.map(s => s[key]);
      const latest = values[values.length - 1];
      const panel = add(parent, 'div');
      add(panel, 'span', title);
      add(panel, 'strong', Number.isFinite(latest) ? format(latest) : label('unavailable'));
      plot(panel, values);
    }
  }
  function record(health) {
    const {cpuC, socC, freeBytes, uptimeSeconds, networkState} = health;
    samples.push({cpuC, socC, freeBytes, uptimeSeconds,
      networkState:networkState === 'ipv4' ? 1 : networkState === 'no-ipv4' ? 0 : null});
    if (samples.length > 40) samples.shift();
    trends();
  }
  async function sample() {
    if (!visible() || busy || sampling) return;
    sampling = true;
    try {
      const health = await consoleRequest('health');
      if (visible()) record(health);
    } catch (error) {
      if (visible()) record({});
    } finally { sampling = false; }
  }
  async function refresh(retry = false) {
    if (busy) return;
    confirming = false;
    busy = true;
    failed = false;
    result = '';
    controls();
    if (retry) {
      try {
        const outcome = await consoleRequest('diag/repair', {approved:true});
        result = outcome.shortcut === 'registered' ? 'success' : 'failed';
      } catch (error) {
        result = ({403:'denied', 409:'busy', 501:'unsupported'})[error.status] || 'failed';
      }
    }
    try {
      report = await consoleRequest('diag/report');
      address = runtime && runtime.lanUrl || '';
      record(report.health);
    } catch (error) {
      failed = true;
      report = null;
    } finally {
      busy = false;
      drawReport();
    }
  }
  function repair() {
    if (visible() && confirming && report && report.canRetry && report.platform === 'PS5') refresh(true);
  }
  function download() {
    if (!report || busy) return;
    const details = $('diagJSON').parentElement;
    if (consoleBrowser) {
      details.open = true;
      $('diagJSON').focus();
      return;
    }
    try {
      const blob = new Blob([$('diagJSON').textContent], {type:'application/json'});
      const link = document.createElement('a');
      if (!('download' in link)) { details.open = true; return; }
      link.download = 'ps5-ai-agent-diagnostics.json';
      link.href = URL.createObjectURL(blob);
      root.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch (error) { details.open = true; }
  }
  function sync() {
    if (!visible()) {
      clearInterval(interval);
      interval = null;
      confirming = false;
      return;
    }
    if (locale !== language()) layout();
    drawReport();
    trends();
    if (!interval) {
      interval = setInterval(sample, 15000);
      refresh();
    }
  }
  document.addEventListener('agent-render', sync);
  document.addEventListener('agent-status', () => {
    if (!visible() || !report || busy || confirming) return;
    if (runtime && (runtime.lan !== report.lan || runtime.local !== report.local ||
                    runtime.shortcut !== report.shortcut)) {
      refresh();
      return;
    }
    const current = runtime && runtime.lanUrl || '';
    if (current !== address) {
      address = current;
      drawReport();
    }
  });
  document.addEventListener('visibilitychange', sync);
  sync();
})();
