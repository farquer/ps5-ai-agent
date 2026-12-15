"""Exercise chat-to-console changes through Chromium, real native HTTP and a local GLM TLS fixture."""
from http.server import ThreadingHTTPServer
from pathlib import Path
import json
import os
import ssl
import subprocess
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
import verify_native as native
from verify_direct_ui import running_host
from verify_policies import post

calls = []


def permission(mode, **extra):
    cfg = dict(scope='all',directory='',allowAI=True,readOnly=False,access='once',
               agentAccess=mode,revision=post('policy/get')['revision'],approved=True)
    return post('policy/set',dict(cfg,**extra))


class GLM(native.Quiet):
    def do_GET(self):
        assert self.path == '/api/paas/v4/models'
        body = b'{"data":[{"id":"fixture"}]}'
        self.send_response(200)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        assert self.path == '/api/paas/v4/chat/completions'
        assert self.headers['Authorization'] == 'Bearer '+native.KEY
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        system, msg = payload['messages']
        body = json.loads(msg['content'])
        if 'ps5Tool' in system['content'] and body['instruction'] != 'Just chat':
            return self.respond(json.dumps({'ps5Tool':'inspect' if '查询' in body['instruction'] else 'edit'}))
        if 'Answer the current question' in system['content']:
            assert json.loads(body['document']) == {'project':'','preferences':'','turns':[]}
            return self.respond('chat-only')
        assert 'PS5 file assistant' in system['content']
        ins = json.loads(body['instruction'])
        task, user = ins['task'],ins['user']
        doc = body['document']
        calls.append((task,user,doc))
        if task == 'locate':
            rows = json.loads(doc)
            assert not any('providers' in r['file'] or 'secrets' in r['file'] for r in rows)
            target = 'fan_control.ini' if '风扇' in user else 'demo/settings.ini'
            if '首页' in user: target = 'workspace/title.txt'
            if 'json' in user: target = 'demo/options.json'
            index = next(r['id'] for r in rows if r['file'].endswith(target))
            result = dict(action='read' if '查询' in user else 'edit', id=index)
            if 'escape' in user: result['path']='../../forbidden'
        elif task == 'inspect':
            result = dict(action='answer',text='语言为英文')
        else:
            assert task == 'patch'
            if '撤权' in user: permission('off')
            before,after = 'language=en','language=zh'
            if '首页' in user: before,after='Start','开始'
            if '风扇' in user: before,after='show_status=0','show_status=7' if '非法' in user else 'show_status=1'
            if 'json' in user: before,after='true','bad'
            if '重复' in user: before='foo'
            result = dict(action='patch',edits=[dict(before=before,after=after)])
            if 'inject' in user: result['action']='delete'
        self.respond(json.dumps(result,ensure_ascii=False))

    def respond(self,text):
        data = json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=text))])).encode()
        self.send_response(200)
        self.send_header('Content-type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def exercise(browser,tmp,cert):
    data=tmp/'state'
    ws=data/'workspace'
    ws.mkdir(parents=True)
    title=ws/'title.txt'
    title.write_text('Start\n')
    (ws/'secrets.json').write_text('{}')
    apps=tmp/'mounts/data/homebrew'
    app=apps/'demo'
    app.mkdir(parents=True)
    cfg=app/'settings.ini'
    original=b'language=en\r\nfoo=1\r\nfoo=2\r\n'
    cfg.write_bytes(original)
    fan=tmp/'mounts/data/fan_control.ini'
    fan.write_text('show_status=0\n')
    (app/'options.json').write_text('{"flag":true}')
    (app/'secrets.ini').write_text('hidden')
    (app/'account-link.ini').symlink_to(title)
    (app/'redirect.ini').symlink_to(title)
    (app/'other.ini').write_text('password=sentinel')
    (app/'run.sh').write_text('unavailable')
    errors=[]
    with running_host(tmp,data,cert) as lan:
        assert not (data/'console-files.txt').exists()
        assert post('agent/inventory',{'policyRevision':0},origin=lan)['files']
        post('policy/set',dict(approved=True,agentAccess='write',revision=0),403,lan)
        post('read',dict(scope='app',path='demo/settings.ini'),404,lan)
        post('/api/profile/save',dict(provider='Zhipu GLM',key=native.KEY,model='fixture'))
        desk=browser.new_page(locale='en-US',viewport={'width':1920,'height':1080},
                              user_agent='Mozilla/5.0 (PlayStation 5) AppleWebKit/605.1.15')
        desk.on('pageerror',lambda e:errors.append(str(e)))
        desk.add_init_script("""
          for (const id of ['localStorage','sessionStorage']) {
            Object.defineProperty(window,id,{get(){throw Error('Storage disabled')}});
          }
          window.AbortController = undefined;
        """)
        desk.goto(native.ORIGIN)
        desk.locator('[data-page="settings"]').click()
        desk.locator('#policyAgent').select_option('read')
        desk.locator('#policySave').click()
        expect(desk.locator('#policyNotice')).to_have_text('Policy applied.')
        assert post('policy/get')['agentAccess']=='read'
        args=dict(scope='app',path='demo/settings.ini',policyRevision=1)
        doc=post('agent/read',args,origin=lan)
        for path in ['demo/secrets.ini','demo/redirect.ini','demo/run.sh','demo/../settings.ini','demo/other.ini']:
            assert post('agent/read',dict(args,path=path),None,lan) in (403,404,422)
        post('agent/write',dict(args,text='no',approved=True,revision=doc['revision']),403,lan)
        post('write',dict(args,text='no',approved=True,revision=doc['revision']),403,lan)
        print('PASS global opt-in, LAN cannot grant, read-only enforced, no grant file, private/path/link exclusions')

        mobile=browser.new_page(locale='zh-CN',is_mobile=True,has_touch=True,viewport={'width':390,'height':844})
        mobile.on('pageerror',lambda e:errors.append(str(e)))
        mobile.set_default_timeout(8000)
        el=lambda x: mobile.locator('#'+x)
        def open_chat():
            mobile.goto(lan)
            mobile.locator('[data-page="models"]').click()
            el('provider').select_option('Zhipu GLM')
            expect(el('model')).to_have_value('fixture')
            mobile.locator('[data-page="memory"]').click()
            expect(el('chatSend')).to_be_enabled()
        def run(user,expected):
            el('chatMessage').fill(user)
            el('chatSend').click()
            expect(el('chatSend')).to_be_enabled()
            expect(el('chatTranscript' if '回读' in expected or '语言为' in expected else 'chatStatus')).to_contain_text(expected)
        open_chat()
        run('查询 demo 的语言','语言为英文')
        run('修改 demo 语言','只读')
        assert cfg.read_bytes()==original and [c[0] for c in calls]==['locate','inspect','locate']
        assert 'sentinel' not in str(calls)
        print('PASS Chinese mobile chat reads app config and refuses edits in global read mode')
        desk.locator('#policyAgent').select_option('write')
        desk.locator('#policySave').click()
        desk.wait_for_function("document.querySelector('#policyState').textContent.includes('Direct AI changes')")
        post('agent/read',args,409,lan)
        desk.locator('[data-page="models"]').click()
        desk.locator('#provider').select_option('Zhipu GLM')
        expect(desk.locator('#model')).to_have_value('fixture')
        desk.locator('[data-page="memory"]').click()
        desk.locator('#chatMessage').fill('Set language to zh in settings.ini')
        desk.locator('#chatSend').press('Enter')
        expect(desk.locator('#chatTranscript')).to_contain_text('Written and verified')
        assert cfg.read_bytes()==original.replace(b'en',b'zh')
        desk.locator('#chatUndo').press('Enter')
        expect(desk.locator('#chatTranscript')).to_contain_text('Restored and verified')
        assert cfg.read_bytes()==original
        print('PASS English PS5 user agent with disabled storage, keyboard action and undo')
        current=dict(args,policyRevision=post('policy/get')['revision'])
        post('agent/write',dict(current,text='password=sentinel',revision=doc['revision']),403,lan)
        post('agent/write',dict(current,text='stale',revision='old'),409,lan)
        assert cfg.read_bytes()==original
        open_chat()
        run('把 demo 的语言改为中文','已写入并回读')
        assert cfg.read_bytes()==original.replace(b'en',b'zh')
        assert not (data/'memory.json').exists() and list((data/'backups').glob('*.bak'))
        assert mobile.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert 'backup' not in post('agent/read',current,origin=lan)
        el('chatContext').check()
        el('chatMessage').fill('Just chat')
        el('chatSend').click()
        expect(el('chatTranscript')).to_contain_text('chat-only')
        assert cfg.read_bytes()==original.replace(b'en',b'zh')
        print('PASS stale and credential writes refused, action turns and backup excluded from chat context')
        el('chatUndo').click()
        expect(el('chatTranscript')).to_contain_text('已恢复并回读')
        assert cfg.read_bytes()==original
        run('将首页 Start 改为中文','已写入并回读')
        assert title.read_text()=='开始\n'
        run('打开风扇状态显示','已写入并回读')
        assert fan.read_text()=='show_status=1\n'
        print('PASS one local permission covers app, workspace and fan writes, CRLF, backup, undo and readback')
        fan.write_text('show_status=0\n')
        run('非法风扇参数','无效')
        run('修改 json 内容','未写入')
        for reason in ['escape','inject','重复']:
            run(reason,'未写入')
        assert fan.read_text()=='show_status=0\n' and cfg.read_bytes()==original
        assert (app/'options.json').read_text()=='{"flag":true}'
        print('PASS invalid fan and JSON changes, ambiguous patch, injected operation/path rejected')
        el('chatMessage').fill('执行时撤权')
        el('chatSend').click()
        expect(el('chatStatus')).to_contain_text('权限')
        assert post('policy/get')['agentAccess']=='off' and cfg.read_bytes()==original
        assert not errors,errors
        print('PASS policy revoked during generation prevents write, no browser errors')
        ask = permission('ask')
        open_chat()
        expect(mobile.locator('#chatOperate')).to_have_count(0)
        expect(mobile.locator('#chatActions .primary')).to_have_count(1)
        run('查询 demo 的语言','语言为英文')
        expect(el('chatApproval')).to_be_hidden()
        args['policyRevision'] = ask['revision']
        post('agent/write',dict(args,text='blocked',revision=doc['revision']),403,lan)
        for dismissal in ('escape','navigate'):
            el('chatMessage').fill('把 demo 的语言改为中文')
            el('chatSend').click()
            expect(el('chatDecline')).to_be_focused()
            expect(el('chatSend')).to_be_disabled()
            if dismissal=='escape':
                mobile.keyboard.press('Escape')
            else:
                mobile.locator('[data-page="assistant"]').click()
                mobile.locator('[data-page="memory"]').click()
            expect(el('chatApproval')).to_be_hidden()
            expect(el('chatSend')).to_be_enabled()
            assert cfg.read_bytes()==original and post('policy/get')==ask
        print('PASS default focus on cancel, Escape and page navigation dismiss pending approvals without a write')
        for approved in (False,True):
            el('chatMessage').fill('把 demo 的语言改为中文')
            el('chatSend').click()
            expect(el('approvalDescription')).to_contain_text('language=zh')
            assert cfg.read_bytes()==original
            el('chatApprove' if approved else 'chatDecline').click()
            expect(el('chatSend')).to_be_enabled()
            if not approved:
                expect(el('chatStatus')).to_contain_text('已取消')
                assert cfg.read_bytes()==original
        assert cfg.read_bytes()==original.replace(b'en',b'zh')
        assert post('policy/get')==ask
        el('chatUndo').click()
        expect(el('chatApproval')).to_be_visible()
        el('chatApprove').click()
        expect(el('chatTranscript')).to_contain_text('已恢复并回读')
        assert cfg.read_bytes()==original
        el('chatMessage').fill('把 demo 的语言改为中文')
        el('chatSend').click()
        expect(el('chatApproval')).to_be_visible()
        permission('read')
        el('chatApprove').click()
        expect(el('chatStatus')).to_contain_text('权限')
        assert cfg.read_bytes()==original
        assert not errors,errors
        print('PASS one Send, automatic reads, write cancel then accept, separate undo approval, unchanged policy and stale approval')
        mobile.close()
        desk.close()
        permission('write',readOnly=True)
        locked=dict(args,policyRevision=post('policy/get')['revision'])
        post('agent/write',dict(locked,text='blocked',revision=doc['revision']),403,lan)
        permission('write',scope='workspace')
        post('agent/read',dict(locked,policyRevision=post('policy/get')['revision']),403,lan)
        permission('write',allowAI=False)
        post('agent/inventory',dict(policyRevision=post('policy/get')['revision']),403,lan)
        assert cfg.read_bytes()==original
        print('PASS global read-only, optional scope and model denial override direct changes')
        permission('write')
    with running_host(tmp,data,cert):
        assert post('policy/get')['agentAccess']=='write'
        assert post('read',dict(scope='workspace',path='title.txt'))['text']=='开始\n'
        print('PASS global setting and changed workspace file survive service restart')
    picker_tests(browser,tmp,data,cert,cfg,original)



def picker_tests(browser,tmp,data,cert,cfg,original):
    ws=data/'workspace'
    twin=ws/'settings.ini'
    twin.write_bytes(b'language=en\nsource=workspace\n')
    cfg.write_bytes(original)
    log=ws/'game.log'
    log.write_text('game started')
    (ws/'crash.log').write_text('token=should-not-leave')
    errors=[]
    phone=browser.new_page(locale='zh-CN',is_mobile=True,has_touch=True,viewport={'width':390,'height':844})
    phone.on('pageerror',lambda e:errors.append(str(e)))
    phone.set_default_timeout(6000)
    el=lambda x:phone.locator('#'+x)
    def chat(lan):
        phone.goto(lan)
        phone.locator('[data-page="models"]').click()
        el('provider').select_option('Zhipu GLM')
        expect(el('model')).to_have_value('fixture')
        phone.locator('[data-page="memory"]').click()
        expect(el('chatFiles')).to_be_enabled()
    def send(q):
        el('chatMessage').fill(q)
        el('chatSend').click()
    def row(term):
        return phone.locator('.chat-file-row').filter(has_text=term)
    def choose(term):
        el('chatFiles').click()
        row(term).click()
    def changes():
        el('chatFiles').click()
        el('chatChanges').click()
        row('demo').filter(has_text='settings.ini').click()
        phone.locator('.chat-file-version').first.click()
        expect(el('chatFileList').locator('.f-diff')).to_contain_text('language=')
    with running_host(tmp,data,cert) as lan:
        rev=permission('ask')['revision']
        chat(lan)
        calls.clear()
        outbound=[]
        phone.on('request',lambda req:outbound.append(req.url) if req.url.endswith('/api/edit') else None)
        send('帮我找一下 demo 的配置文件')
        expect(row('settings.ini')).to_have_count(1)
        expect(row('settings.ini')).to_contain_text('demo')
        assert not outbound
        assert phone.evaluate('document.documentElement.scrollWidth<=innerWidth')
        el('chatFileSearch').fill('settings.ini')
        expect(row('settings.ini')).to_have_count(2)
        row('demo').click()
        expect(el('chatAttachments')).to_contain_text('settings.ini')
        expect(el('chatScreen')).to_be_disabled()
        el('chatAttachments').locator('button').click()
        expect(el('chatAttachments')).to_be_hidden()
        assert not outbound
        print('PASS mobile local search, app labels distinguish identical names, remove file, no model traffic')
        send('找一下 demo 的 settings.ini')
        row('settings.ini').click()
        send('查询当前语言')
        expect(el('chatTranscript')).to_contain_text('语言为英文')
        assert [r[0] for r in calls]==['inspect'] and calls[-1][2]==original.decode()
        assert not (data/'memory.json').exists()
        print('PASS one selected file only, no other candidates sent and no chat history persisted')
        choose('game.log')
        choose('title.txt')
        send('分析这两个文件')
        expect(el('chatAttachments')).to_be_hidden()
        assert [f['text'] for f in json.loads(calls[-1][2])]==['game started', '开始\n']
        assert log.read_text()=='game started'
        arg=dict(scope='workspace',path='game.log',policyRevision=rev)
        for op in ['read','write','restore','versions','version','attachment']:
            post('agent/'+op,arg,403,lan)
        assert post('agent/attachment',dict(arg,approved=True),origin=lan)['readOnly']
        choose('crash.log')
        n=len(outbound)
        send('查询日志')
        expect(el('chatStatus')).to_contain_text('凭据')
        assert len(outbound)==n
        el('chatAttachments').locator('button').click()
        print('PASS selected logs are read only, joint analysis and credential filtering before any model call')
        send('修改 settings.ini 的语言为中文')
        expect(row('settings.ini')).to_have_count(2)
        row('settings.ini').filter(has_text='工作区').click()
        expect(el('chatMessage')).to_have_value('修改 settings.ini 的语言为中文')
        el('chatSend').click()
        expect(el('chatDecline')).to_be_focused()
        el('chatDecline').click()
        expect(el('chatStatus')).to_contain_text('取消')
        assert twin.read_bytes()==b'language=en\nsource=workspace\n' and cfg.read_bytes()==original
        el('chatSend').click()
        expect(el('approvalDescription')).to_contain_text('workspace/settings.ini')
        el('chatApprove').click()
        expect(el('chatTranscript')).to_contain_text('已写入并回读')
        assert twin.read_bytes()==b'language=zh\nsource=workspace\n' and cfg.read_bytes()==original
        phone.locator('.chat-history').last.click()
        phone.locator('.chat-file-version').first.click()
        expect(el('chatFileList')).to_contain_text('language=en')
        el('fileTrayClose').click()
        print('PASS a canceled change keeps the attachment. Approval changes the exact selected twin and links to its backup')
        el('chatFiles').click()
        row('settings.ini').filter(has_text='demo').click()
        send('修改选中的语言为中文')
        el('chatApprove').click()
        expect(el('chatAttachments')).to_be_hidden()
        assert cfg.read_bytes()==original.replace(b'en',b'zh')
        assert not (data/'console-files.txt').exists()
        print('PASS ask mode app edit through picker, on-disk CRLF preserved without a file grant list')
    with running_host(tmp,data,cert) as lan:
        chat(lan)
        n=len(outbound)
        changes()
        el('chatFileRestore').click()
        el('chatApprove').click()
        expect(el('chatTranscript')).to_contain_text('已恢复并回读')
        assert cfg.read_bytes()==original and len(outbound)==n
        changes()
        cfg.write_text('changed externally')
        el('chatFileRestore').click()
        el('chatApprove').click()
        expect(el('chatStatus')).to_contain_text('已更改')
        assert cfg.read_text()=='changed externally'
        print('PASS changes survive service restart, local version comparison and verified restore, stale restore rejected')
        permission('read')
        chat(lan)
        changes()
        expect(el('chatFileRestore')).to_have_count(0)
        el('fileTrayClose').click()
        assert not errors,errors
        phone.close()
        print('PASS read-only history has no restore action, no mobile JS errors')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as work:
        tmp=Path(work)
        cert,key=tmp/'provider.pem',tmp/'provider.key'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=fixture','-addext','subjectAltName=DNS:open.bigmodel.cn',
                        '-keyout',key,'-out',cert],check=True,capture_output=True)
        native.Provider=GLM
        with ThreadingHTTPServer(('127.0.0.1',0),native.Proxy) as proxy:
            native.PROXY=proxy
            proxy.tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert,key)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            try:
                with sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),
                                               args=['--no-proxy-server'])
                    exercise(browser,tmp,cert)
                    browser.close()
            finally:
                proxy.shutdown()
