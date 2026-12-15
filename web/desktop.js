// Only embedded by the Linux Go demo. The PS5 service never serves this module.
(() => {
  'use strict';
  if (!runtime || runtime.platform !== 'Desktop Go') return;
  Object.assign(strings, {
    review:['预览修改','Review changes'],
    before:['原文','Original'],
    after:['修改后','Proposed'],
    deny:['拒绝','Reject'],
    permissions:['文件权限','File permissions'],
    permInfo:['导出修改后的副本前需确认。','Review changes before exporting a copy.'],
    revoke:['清除文件与待审批操作','Clear file and pending approval'],
    cleared:['文件和审批已清除。','File and approval cleared.'],
    unchanged:['草稿与原文相同。','No changes to review.'],
    rejected:['修改已拒绝。','Changes rejected.'],
    workspace:['文件工作区','File workspace'],
    intro:['选择一个 UTF-8 文本文件，在本机预览编辑并审批导出。点击允许发送时，原文和编辑要求将发往所选供应商。','Choose a UTF-8 text file to edit locally and review before export. Approving generation sends the original text and instruction to your selected provider.'],
    choose:['选择文本文件','Choose text file'],
    approval:['确认导出修改后的副本','Approve edited copy'],
    allow:['允许一次并下载','Allow once and download'],
    invalid:['请选择不超过 1 MiB 的 UTF-8 文本文件。','Choose a UTF-8 text file up to 1 MiB.'],
    exported:['已创建下载副本。','Download prepared.']
  });
  $('assistantDocument').insertAdjacentHTML('beforebegin', `<article id="browserImport"><h2 data-t="workspace"></h2><p data-t="intro"></p><label class="button" for="file" data-t="choose"></label><input id="file" type="file" accept="text/*,.json,.ini,.cfg,.md"></article>`);
  $('aiOptions').insertAdjacentHTML('beforebegin', `<button id="review" class="primary" data-t="review"></button>`);
  $('documentView').insertAdjacentHTML('beforeend', `<article id="approval" hidden><h2 data-t="approval"></h2><p id="approvalTarget" dir="ltr"></p><div class="compare"><div><h3 data-t="before"></h3><pre id="before"></pre></div><div><h3 data-t="after"></h3><pre id="after"></pre></div></div><button id="deny" data-t="deny"></button> <button id="allow" class="primary" data-t="allow"></button></article>`);
  $('settings').insertAdjacentHTML('beforeend', `<article><h2 data-t="permissions"></h2><p data-t="permInfo"></p><button id="revoke" data-t="revoke"></button></article>`);
  let pending = null, reviewDraft = null;
  window.desktopReview = {
    reset() { reviewDraft = null; },
    cancel() {
      pending = null;
      $('approval').hidden = true;
      $('approvalTarget').textContent = $('before').textContent = $('after').textContent = '';
    },
    render(busy,locked) {
      $('review').hidden = locked;
      $('review').disabled = $('allow').disabled = busy || locked;
      $('revoke').disabled = busy;
    }
  };
  $('proposal').oninput = cancelReview;
  $('review').onclick = () => {
    if (readOnly() || generating) return;
    const proposal = $('proposal').value;
    if (proposal === source.replace(/\r\n?/g,'\n')) { notice = 'unchanged'; render(); return; }
    notice = '';
    pending = proposal;
    $('approvalTarget').textContent = 'edited-' + name;
    $('before').textContent = source;
    $('after').textContent = pending;
    $('approval').hidden = false;
    render();
    $('deny').focus();
  };
  $('allow').onclick = () => {
    if (pending !== null && !readOnly() && !generating) window.desktopExport(name,pending);
  };
  $('deny').onclick = () => { cancelReview(); notice = 'rejected'; render(); };
  $('revoke').onclick = () => { clearFile(); notice = 'cleared'; render(); };
  $('skill').onchange = () => {
    cancelReview();
    $('snapshotAnswer').hidden = true;
    if (readOnly()) {
      if (!$('proposal').readOnly) reviewDraft = $('proposal').value;
      $('proposal').value = source;
    } else if ($('proposal').readOnly) { $('proposal').value = reviewDraft; reviewDraft = null; }
    render();
  };
  $('file').onchange = async () => {
    const file = $('file').files[0];
    $('file').value = '';
    clearFile();
    notice = '';
    render();
    if (!file) return;
    const token = generation;
    try {
      if (file.size > 1048576) throw Error();
      const content = new TextDecoder('utf-8',{fatal:true}).decode(await readBytes(file));
      if (token !== generation) return;
      if (content.includes('\0')) throw Error();
      showDocument(file.name,content);
    } catch (err) {
      if (token === generation) { notice = 'invalid'; render(); }
    }
  };
  window.desktopExport = (name,text) => {
    if (!runtime || runtime.platform !== 'Desktop Go') return;
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
    link.download = 'edited-' + name;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    cancelReview();
    notice = 'exported';
    render();
  };
  render();
})();
