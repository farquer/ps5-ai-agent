'use strict';

// Search only local metadata. No query text is ever used as a filesystem path.
window.ChatFiles = (() => {
  const name = f => f.path.split('/').pop();
  const same = (a,b) => a.scope===b.scope && a.path===b.path;
  const target = f => ({scope:f.scope,path:f.path});
  function search(text) {
    const q = text.trim().replace(/[?？。！!]+$/,'');
    if (!q || window.ChatAgent.intent(q)) return null;
    if (/^(?:请)?(?:帮我)?(?:(?:查看|打开|显示)(?:一下)?(?:文件)?(?:修改历史|修改记录|历史版本)|(?:我|你|AI)?(?:最近)?(?:修改|改)(?:过|了)哪些文件|(?:show |open )?(?:file history|recent changes))$/i.test(q)) return '最近修改';
    if (/^(?:请)?(?:帮我)?(?:查看|查找|找|列出|显示|有哪些)?(?:我)?最近修改(?:过)?的?文件(?:有哪些)?$|^(?:(?:list|show)(?: me)? )?recent(?:ly (?:changed|modified))? files$/i.test(q)) return '最近修改';
    if (/(?:修改|更改|改成|改为|替换|删除|写入|恢复|回滚|分析|解释|内容|参数|当前值|错误|原因|问题|\b(?:edit|update|change|delete|replace|restore|explain|analy[sz]e)\b)/i.test(q)) return null;
    const zh = q.match(/^(?:请|麻烦)?(?:帮我|给我|替我)?(?:在(?:我的)?(?:PS5|主机)(?:上|里)?)?(?:查找|找找|找|搜索|搜搜|搜|列出|列举|筛选|打开文件选择器)(?:一下|下|出)?\s*(.*)$/i);
    const en = q.match(/^(?:please )?(?:find|search(?: for)?|look for|list|show me)\b\s*(.*)$/i);
    const fileHint=/(文件|配置|日志|风扇|工作区|备份|\.(?:ini|conf|cfg|md|txt|json|toml|ya?ml|log)\b|\b(?:files?|config(?:uration)?s?|settings|logs?|workspace|json|ini|txt|yaml|backups?)\b)/i.test(q);
    if (!zh && !en && !/(?:有哪些|在哪(?:里|儿)?|\bwhat files\b)/i.test(q)) return null;
    if (!fileHint && !(zh && /^[a-z0-9_-]*$/i.test(zh[1]))) return null;
    return (zh || en || [q,q])[1].trim();
  }
  function matches(f,raw) {
    const query = raw.toLowerCase().trim();
    const path = f.path.toLowerCase();
    if (!query || path.includes(query)) return true;
    const filename=query.match(/[a-z0-9_-]+(?:\.[a-z0-9_-]+)*\.(?:ini|conf|cfg|txt|md|log|ya?ml|json|toml)\b/);
    if (filename && !path.includes(filename[0])) return false;
    if (/工作区|\bworkspace\b/.test(query) && f.scope!=='workspace') return false;
    if (/风扇|\bfan\b/.test(query) && f.scope!=='fan' && !path.includes('fan')) return false;
    if (/日志|\blogs?\b/.test(query) && !path.endsWith('.log')) return false;
    if (/配置|\bconfig(?:uration)?s?\b/.test(query) && !/\.(?:ini|cfg|conf|toml|json|ya?ml)$/.test(path)) return false;
    const terms = query.replace(/(?:文件夹|文件|控制|风扇|配置|日志|工作区|所有|全部|主机|应用|我的|一下|一个叫|一个|名字|名叫|名为|包含|带有|相关|关于|类型|格式|里面|里的|当前|有哪些|在哪里|在哪儿|在哪|有没有|这个|那个|帮我|最近修改|备份|的|吗|上|中|ps5)/g,' ')
      .replace(/\b(?:ps5|my|the|all|on|in|for|named|files?|logs?|config(?:uration)?s?|fan|workspace|what|backups?)\b/g,' ')
      .replace(/["'“”‘’《》]/g,' ').trim();
    return !terms || terms.split(/\s+/).every(word=>path.includes(word));
  }
  function install({chat,composer,actions,message,tr,ready,policy,writable,refresh,restore}) {
    let epoch=0, selected=[], inventory=[], recent=false, partial=false;
    const node = (parent,tag,id,text) => {
      const n=document.createElement(tag);
      if (id) n.id=id;
      if (text) n.textContent=text;
      parent.appendChild(n);
      return n;
    };
    const button=(parent,id,text,fn)=>{
      const b=node(parent,'button',id,text);
      b.onclick=fn;
      return b;
    };
    const open=button(actions,'chatFiles','',()=>browse());
    open.setAttribute('aria-controls','fileTray');
    const chips=node(composer,'div','chatAttachments');
    composer.insertBefore(chips,message);
    const tray=node(chat,'section','fileTray');
    tray.hidden=true;
    const top=node(tray,'div','fileTrayHead');
    const title=node(top,'strong','fileTrayTitle');
    const close=button(top,'fileTrayClose','',()=>hide(true));
    const filters=node(tray,'div','fileTrayFilters');
    const input=node(filters,'input','chatFileSearch');
    input.type='search';
    const history=button(filters,'chatChanges','',()=>load(!recent));
    const note=node(tray,'div','fileTrayNote');
    note.setAttribute('role','status');
    const list=node(tray,'div','chatFileList');
    const stamp=seconds=>new Date(seconds*1000).toLocaleString(language()==='zh'?'zh-CN':'en');
    function label(f) {
      const base=f.scope==='app'?tr('应用','App'):f.scope==='fan'?tr('风扇','Fan'):tr('工作区','Workspace');
      return [base,...f.path.split('/').slice(0,-1).filter(Boolean)].join(' › ');
    }
    function hide(focus=false) {
      epoch++;
      tray.hidden=true;
      open.setAttribute('aria-expanded','false');
      chat.classList.remove('picking');
      input.value=list.textContent=note.textContent='';
      inventory=[];
      if (focus) message.focus();
    }
    function reset() { hide(); selected=[]; chips.textContent=''; chips.hidden=true; }
    function render(disabled) {
      open.textContent=tr('文件','Files');
      open.title=tr('选择 PS5 文件','Choose PS5 files');
      open.disabled=disabled;
      open.setAttribute('aria-expanded',String(!tray.hidden));
      chips.textContent='';
      chips.hidden=!selected.length;
      for (const f of selected) {
        const remove=button(chips,'',(f.scope==='app'?f.path.split('/')[0]+' · ':'')+name(f)+' ×',()=>{
          selected=selected.filter(x=>x!==f);
          refresh();
          message.focus();
        });
        remove.title=label(f);
        remove.setAttribute('aria-label',tr('移除 ','Remove ')+label(f)+' › '+name(f));
        remove.disabled=disabled;
      }
      if (selected.length) node(chips,'small','',selected.length>1 || selected[0].readOnly || selected[0].bytes>65536 || !writable()
        ?tr('发送原文给模型 · 仅分析','Sends contents · Read only')
        :tr('发送原文给模型 · 可要求修改','Sends contents · Can request edits'));
    }
    function panel(heading) {
      chat.classList.add('picking');
      tray.hidden=false;
      open.setAttribute('aria-expanded','true');
      title.textContent=heading;
      close.textContent=tr('返回对话','Back to chat');
      note.textContent=tr('正在读取…','Loading…');
      list.textContent='';
      list.scrollTop=0;
      close.focus();
      return ++epoch;
    }
    function error(id,e) {
      if (epoch!==id) return;
      list.textContent='';
      note.textContent=e.status===409?tr('文件或权限已变化，请重新打开。','File or access changed. Reopen the picker.'):
        e.status===403?tr('权限不足或文件可能含凭据。','Access denied or sensitive file.'):
        e.status===503?t('backupError'):tr('读取失败，请重新选择文件。','Could not read. Select again.');
    }
    function choose(f) {
      if (!ready() || selected.length>=6 || selected.some(x=>same(x,f))) return;
      selected.push(f);
      hide(true);
      refresh();
    }
    function rows() {
      list.textContent='';
      list.scrollTop=0;
      const shown=inventory.filter(f=>(!recent || f.backedUpAt!=null) && matches(f,input.value));
      note.textContent=(partial?tr('清单不完整 · ','Partial list · '):'')+
        (shown.length ? recent ? tr('选择文件查看可恢复的版本','Choose a file to review backups') :
        tr('点选后附到对话，发送前不会上传。最多 6 个。','Tap to attach up to 6. Nothing is sent until you press Send.') :
        recent ? tr('没有匹配的备份。','No matching backups.') : tr('没有匹配的文件，试试其他关键词。','No matches. Try another keyword.'));
      for (const f of shown) {
        const row=button(list,'','',()=>recent?versions(f):choose(f));
        row.className='chat-file-row';
        const chosen=selected.some(x=>same(x,f));
        row.disabled=!recent && (chosen || selected.length>=6);
        node(row,'strong','',name(f)).dir='ltr';
        node(row,'small','',label(f)).dir='ltr';
        node(row,'span','',recent?stamp(f.backedUpAt):chosen?tr('已选','Selected'):
          f.readOnly || f.bytes>65536 || !writable()?tr('只读','Read only'):tr('添加','Attach'));
      }
    }
    async function load(changes) {
      recent=changes;
      const id=panel(tr('PS5 文件','PS5 files'));
      inventory=[];
      filters.hidden=false;
      history.textContent=recent?tr('全部文件','All files'):tr('最近修改','Changes');
      input.placeholder=tr('搜索文件名或应用','File or app name');
      input.setAttribute('aria-label',input.placeholder);
      input.disabled=true;
      try {
        const data=await consoleRequest('agent/inventory',{policyRevision:policy().revision,picker:true,withHistory:recent});
        if (epoch!==id) return;
        partial=data.partial;
        inventory=data.files.map(f=>({scope:'workspace',...f}));
        if (data.fanConfig) inventory.push({scope:'fan',path:data.fanConfig,backedUpAt:data.backedUpAt});
        inventory.sort((a,b)=>(recent && (b.backedUpAt||0)-(a.backedUpAt||0)) || name(a).localeCompare(name(b)));
        input.disabled=false;
        rows();
        (list.querySelector('button:enabled')||input).focus();
      } catch(e) { error(id,e); }
    }
    function browse(query='') {
      if (!ready()) return;
      const changes=/最近修改|备份|\bbackups?\b/i.test(query);
      input.value=changes?'':query;
      return load(changes);
    }
    async function versions(f) {
      if (!ready()) return;
      const id=panel(name(f));
      filters.hidden=true;
      const args={...target(f),policyRevision:policy().revision};
      try {
        const current=await consoleRequest('agent/read',args);
        if (id!==epoch) return;
        const result=await consoleRequest('agent/versions',args);
        if (id!==epoch) return;
        if (result.revision!==current.revision) throw {status:409};
        note.textContent=label(f);
        const back=button(list,'chatFileBack',tr('‹ 最近修改','‹ Changes'),()=>{input.value='';load(true);});
        back.focus();
        if (!result.versions.length) node(list,'p','',tr('暂无备份','No backups yet'));
        for (const v of result.versions) {
          const option=button(list,'',stamp(v.timestamp)+' · '+v.bytes+' B · '+v.revision.slice(0,8),async()=>{
            const view=++epoch;
            const body={...args,revision:current.revision,backupRevision:v.revision};
            try {
              const backup=await consoleRequest('agent/version',body);
              if (view!==epoch) return;
              if (backup.revision!==v.revision) throw {status:409};
              list.textContent='';
              const cancel=button(list,'chatFileCancel',tr('‹ 返回版本列表','‹ All versions'),()=>versions(f));
              cancel.focus();
              node(list,'p','',tr('当前版本 → 备份版本','Current → backup')+' · '+stamp(v.timestamp));
              if (current.text===backup.text) { node(list,'p','',tr('内容相同','No differences')); return; }
              window.renderFileDiff(list,current.text,backup.text);
              if (!writable()) { node(list,'p','',tr('当前只读','Read only')); return; }
              button(list,'chatFileRestore',tr('恢复此版本','Restore this version'),()=>{
                if (view!==epoch || !ready() || !writable()) return;
                hide();
                restore({...target(f),revision:current.revision,backupRevision:v.revision});
              }).className='primary';
            } catch(e) { error(view,e); }
          });
          option.className='chat-file-version';
        }
      } catch(e) { error(id,e); }
    }
    input.oninput=rows;
    tray.onkeydown=e=>{
      if (playStationBrowser && !e.defaultPrevented && e.target.tagName==='BUTTON' &&
          (e.key==='ArrowUp' || e.key==='ArrowDown')) {
        const buttons=Array.from(tray.querySelectorAll('button:enabled')).filter(b=>b.getClientRects().length);
        const next=buttons[buttons.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)];
        if (next) { e.preventDefault(); next.focus(); }
      }
      if (e.key==='Escape' && !e.isComposing) { e.preventDefault(); hide(true); }
    };
    return {render,browse,versions,reset,hide,selected:()=>selected.slice(),active:()=>!tray.hidden};
  }
  return Object.freeze({install,search,matches,name});
})();
