// Only embedded by the Linux Go demo. The PS5 service never serves this module.
(() => {
  'use strict';
  if (!runtime || runtime.platform !== 'Desktop Go') return;
  Object.assign(strings, {
    workspace:['文件工作区','File workspace'],
    intro:['选择一个 UTF-8 文本文件，在本机预览编辑并审批导出。点击允许发送时，原文和编辑要求将发往所选供应商。','Choose a UTF-8 text file to edit locally and review before export. Approving generation sends the original text and instruction to your selected provider.'],
    choose:['选择文本文件','Choose text file'],
    approval:['确认导出修改后的副本','Approve edited copy'],
    allow:['允许一次并下载','Allow once and download'],
    invalid:['请选择不超过 1 MiB 的 UTF-8 文本文件。','Choose a UTF-8 text file up to 1 MiB.'],
    exported:['已创建下载副本。','Download prepared.']
  });
  $('assistantDocument').insertAdjacentHTML('beforebegin', `<article id="browserImport"><h2 data-t="workspace"></h2><p data-t="intro"></p><label class="button" for="file" data-t="choose"></label><input id="file" type="file" accept="text/*,.json,.ini,.cfg,.md"></article>`);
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
