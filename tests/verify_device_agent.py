"""Native device actions, standalone PS5 standby ABI fixture and private HTTPS model traffic."""
import base64
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import time

from playwright.sync_api import expect, sync_playwright
import verify_native as native
from verify_direct_ui import running_host
from verify_chat_actions import permission
from verify_policies import post

HOSTS = ['open.bigmodel.cn','api.anthropic.com','api.openai.com']
MODELS = ['glm-4.5-flash','glm-4.5v']
calls = []


class Provider(native.Quiet):
    def respond(self, response):
        body = json.dumps(response).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        assert self.headers['Authorization'] == 'Bearer '+native.KEY
        self.respond(dict(data=[dict(id=name) for name in MODELS]))

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        calls.append(body)
        if self.headers['Host'] == HOSTS[1]:
            return self.respond(dict(stop_reason='end_turn',content=[dict(type='text',text='OK')]))
        if self.path == '/v1/responses':
            return self.respond(native.codex_response(body['model']))
        system, message = body['messages']
        if isinstance(message['content'],list):
            text = '已收到图片'
        elif 'ps5Tool' in system['content'] and '综合' in json.loads(message['content'])['instruction']:
            text = json.dumps(dict(ps5Tool='health'))
        elif 'PS5 file assistant' in system['content']:
            doc = json.loads(message['content'])
            instruction = json.loads(doc['instruction'])
            if instruction['task'] == 'locate':
                action = dict(action='status')
            else:
                observation = json.loads(doc['document'])['observations']
                assert 'lanIp' not in observation['status']
                action = dict(action='diagnostics') if 'diagnostics' not in observation else dict(action='answer',text='诊断已读取')
            text = json.dumps(action)
        else:
            text = '开启待机模式'
        self.respond(dict(choices=[dict(finish_reason='stop',message=dict(content=text))]))


def standby_driver(tmp):
    source = tmp/'sleep.c'
    source.write_text(r"""
#include <assert.h>
#include <string.h>
#include <dlfcn.h>
static int count, fail;
static int enter(int trigger) { assert(!trigger); count++; return fail ? -1 : 0; }
static void *fake_module(const char *name, int flags) {
  assert(!strcmp(name,"libSceSystemService.sprx")); return fail==2 ? NULL : &count;
}
static void *symbol(void *h,const char *name) {
  assert(h==&count && !strcmp(name,"sceSystemStateMgrEnterStandby")); return fail==3 ? NULL : enter;
}
#define dlopen fake_module
#define dlsym symbol
#define dlclose(handle) ((void)(handle))
#define __PROSPERO__
#include "device.c"
int main(void) {
  assert(standby()==200 && count==1);
  fail=1; assert(standby()==503 && count==2);
  fail=2; assert(standby()==501 && count==2);
  fail=3; assert(standby()==501 && count==2);
}
""")
    subprocess.run(['cc','-D_GNU_SOURCE','-ffunction-sections','-Wl,--gc-sections','-Isrc',
                    '-I.deps/src/cJSON','-I.deps/host/include',source,'-o',tmp/'abi'],check=True)
    subprocess.run([tmp/'abi'],check=True)
    print('PASS PS5 standby ABI stub, trigger 0, refusal and missing module or symbol')


def exercise(browser,tmp,data,lan):
    gallery = tmp/'mounts/user/av_contents/photo/game'
    gallery.mkdir(parents=True)
    png=(native.ROOT/'launcher/icon0.png').read_bytes()
    (gallery/'old.png').write_bytes(png)
    old=time.time()-120
    os.utime(gallery/'old.png',(old,old))
    (gallery/'link.png').symlink_to(gallery/'old.png')
    assert post('policy/get')['agentAccess']=='ask'
    post('device/status',dict(policyRevision=0),origin=lan)
    post('device/standby',dict(policyRevision=0),403,lan)
    post('device/status',dict(policyRevision=permission('off')['revision']),403,lan)
    rev=permission('read')['revision']
    info=post('device/status',dict(policyRevision=rev),origin=lan)
    assert 'lanIp' not in info and 'firmware' in info
    post('device/standby',dict(policyRevision=rev,approved=True),403,lan)
    post('device/unknown',dict(policyRevision=rev),404,lan)
    print('PASS closed, read-only and unsupported tools, no IP sent in status')
    phone=browser.new_page(locale='zh-CN',is_mobile=True,has_touch=True,viewport={'width':390,'height':844})
    errors,requests=[],[]
    phone.on('pageerror',lambda err:errors.append(str(err)))
    phone.on('request',lambda req:requests.append(req.url))
    phone.set_default_timeout(8000)
    el=lambda name:phone.locator('#'+name)
    nav=lambda page:phone.locator('[data-page="'+page+'"]').click()
    def send(q):
        el('chatMessage').fill(q)
        el('chatSend').click()
        expect(el('chatSend')).to_be_enabled()
    phone.goto(lan)
    expect(el('snapshot')).to_be_visible()
    assert requests.count(lan+'/api/console/health')==1
    nav('settings')
    nav('assistant')
    expect(el('refreshTools')).to_be_enabled()
    assert requests.count(lan+'/api/console/health')==2
    print('PASS auto status on first open and return, no render loop')
    nav('memory')
    send('检查系统版本')
    expect(el('chatTranscript')).to_contain_text('未返回系统版本')
    phone.route('**/api/console/device/status',lambda r:r.fulfill(json=dict(firmware='13.60',systemVersion='26.01-13.60.00')))
    send('我的PS5系统版本是多少？')
    expect(el('chatTranscript')).to_contain_text('26.01-13.60.00')
    phone.unroute('**/api/console/device/status')
    send('开启待机模式')
    expect(el('chatStatus')).to_contain_text('只读')
    assert not calls and not any(x.endswith('/device/standby') for x in requests)
    rev=permission('write')['revision']
    phone.reload()
    nav('memory')
    send('开启待机模式')
    expect(el('chatStatus')).to_contain_text('没有可用的 PS5 待机接口')
    post('device/standby',dict(policyRevision=rev),403,lan)
    post('device/standby',dict(policyRevision=rev,approved=True,extra=True),403,lan)
    post('device/standby',dict(policyRevision=rev-1,approved=True),409,lan)
    print('PASS real status API fallback, simulated version, desktop refusal, stale or malformed standby')
    nav('models')
    el('provider').select_option('Zhipu GLM')
    assert el('model').evaluate('el=>el.tagName')=='SELECT'
    el('key').fill(native.KEY)
    el('model').select_option(MODELS[0])
    el('saveProfile').click()
    expect(el('key')).to_have_value('')
    assert json.loads((data/'providers/zhipu.json').read_text())['model']==MODELS[0]
    nav('memory')
    send('不要开启待机模式')
    send('如何开启待机模式？')
    assert requests.count(lan+'/api/console/device/standby')==1
    el('chatMessage').fill('帮我综合检查机器和服务是否正常')
    el('chatSend').click()
    expect(el('chatTranscript')).to_contain_text('诊断已读取')
    assert len(calls)==5
    print('PASS automatic model dropdown and saved ID, model requests status then diagnostics, no power from model text')
    el('chatScreen').click()
    expect(el('chatStatus')).to_contain_text('不允许发送图片')
    assert not any(x.endswith('/device/preview') for x in requests)
    nav('models')
    el('model').select_option(MODELS[1])
    nav('memory')
    el('chatScreen').click()
    expect(el('screenAttachment')).to_contain_text('Create')
    time.sleep(1.9)
    assert not el('screenPreview').is_visible() and len(calls)==5
    (gallery/'current.png').write_bytes(png)
    expect(el('screenPreview')).to_be_visible()
    assert len(calls)==5
    assert el('chatSend').bounding_box()['y'] < 844
    assert phone.evaluate('document.documentElement.scrollWidth<=innerWidth')
    send('请分析这张图')
    expect(el('chatTranscript')).to_contain_text('已收到图片')
    assert el('screenAttachment').is_hidden()
    url='data:image/png;base64,'+base64.b64encode(png).decode()
    assert calls[-1]['messages'][-1]['content'][1]['image_url']['url']==url
    assert not post('memory/get')['turns']
    assert (gallery/'current.png').read_bytes()==png
    print('PASS text-only blocked before scan, stale still ignored, fresh PNG preview, explicit GLM image send without memory')
    shot=dict(provider='Zhipu GLM',model=MODELS[1],policyRevision=rev,approved=True)
    ticket=post('device/capture',shot,origin=lan)['ticket']
    post('device/preview',dict(shot,ticket='wrong'),409,lan)
    post('device/cancel',dict(shot,ticket=ticket),origin=lan)
    post('device/preview',dict(shot,ticket=ticket),409,lan)
    req=dict(shot,image=url,mode='chat',instruction='describe',key=native.KEY)
    post('/api/edit',dict(req,approved=False),422,lan)
    post('/api/edit',dict(req,model=MODELS[0]),415,lan)
    post('/api/edit',dict(req,image='https://example.invalid/x'),422,lan)
    assert len(calls)==6
    post('/api/edit',req,409,lan)
    def reviewed(provider,model):
        data=dict(shot,provider=provider,model=model)
        token=post('device/capture',data,origin=lan)
        time.sleep(.02)
        (gallery/'current.png').write_bytes(png)
        review=post('device/preview',dict(data,**token),origin=lan)
        assert review['data']==url.split(',')[1]
        return dict(req,provider=provider,model=model,proof=review['proof'])
    claude=reviewed('Claude','claude-sonnet-4-6')
    post('/api/edit',claude,409)
    post('/api/edit',dict(claude,model='claude-opus-4-6'),409,lan)
    other='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xff'+b'A'*20+b'\xff\xd9').decode()
    post('/api/edit',dict(claude,image=other),409,lan)
    assert len(calls)==6
    post('/api/edit',claude,origin=lan)
    post('/api/edit',claude,409,lan)
    assert len(calls)==7
    print('PASS image proof bound to owner, provider, model and exact bytes; forged and replayed uploads rejected')
    img=calls[-1]['messages'][0]['content'][1]
    assert img['source']['media_type']=='image/png' and base64.b64decode(img['source']['data'])==png
    post('/api/edit',reviewed('OpenAI / Codex','gpt-5-codex'),origin=lan)
    assert calls[-1]['input'][0]['content'][1]==dict(type='input_image',image_url=url)
    permission('off')
    post('/api/edit',req,409,lan)
    assert not errors,errors
    print('PASS ticket cancellation, malformed or unauthorized image rejection, Anthropic and Responses formats, revocation')
    permission('ask')
    phone.reload()
    nav('memory')
    send('检查系统版本')
    expect(el('chatApproval')).to_be_hidden()
    for choice in ('chatDecline','chatApprove'):
        el('chatMessage').fill('开启待机模式')
        el('chatSend').click()
        expect(el('approvalDescription')).to_contain_text('待机')
        assert requests.count(lan+'/api/console/device/standby')==1
        el(choice).click()
        expect(el('chatSend')).to_be_enabled()
    assert requests.count(lan+'/api/console/device/standby')==2
    assert post('policy/get')['agentAccess']=='ask'
    print('PASS read without prompt, standby approval only on change, cancel does not call standby, no persistent grant')
    nav('models')
    # No configured API or active session is needed for local commands.
    phone.evaluate("document.getElementById('provider').value='WorkBuddy'")
    nav('memory')
    before = len(calls)
    el('chatMessage').fill('普通对话')
    expect(el('chatSend')).to_be_disabled()
    el('chatMessage').fill('检查系统版本')
    expect(el('chatSend')).to_be_enabled()
    count = requests.count(lan+'/api/console/device/status')
    el('chatSend').click()
    expect(el('chatMessage')).to_have_value('')
    assert requests.count(lan+'/api/console/device/status')==count+1 and len(calls)==before
    print('PASS offline version command stays available with an unavailable provider, chat remains disabled')
    phone.close()
    # Pin the fresh capture and two competing images to the same second.
    shot['policyRevision']=post('policy/get')['revision']
    while time.time()%1 > 0.5:
        time.sleep(.02)
    sec=int(time.time())
    same=post('device/capture',shot,origin=lan)
    def stamped(name,ns,data):
        f=gallery/name
        f.write_bytes(data)
        stamp=sec*10**9+ns
        os.utime(f,ns=(stamp,stamp))
    stamped('earlier.png',0,png)
    assert 'data' not in post('device/preview',dict(shot,**same),origin=lan)
    stamped('new.png',800000000,png)
    stamped('newest.jpg',900000000,b'\xff\xd8\xff'+b'A'*20+b'\xff\xd9')
    time.sleep(max(0,sec+1-time.time()))
    preview=post('device/preview',dict(shot,**same),origin=lan)
    assert preview.get('mime')=='image/jpeg', 'newest same-second image was not selected'
    post('device/preview',dict(shot,**same),409,lan)
    print('PASS same-second old picture ignored, later smaller image selected and preview ticket consumed')
    for name,size,status in [('full.png',4*1024*1024+1,413),('hdr.jxr',80,415)]:
        ticket=post('device/capture',shot,origin=lan)
        path=gallery/name
        with path.open('wb') as f:
            f.truncate(size)
        stamp=time.time_ns()
        os.utime(path,ns=(stamp,stamp))
        post('device/preview',dict(shot,**ticket),status,lan)
        post('device/cancel',dict(shot,**ticket),origin=lan)
        path.unlink()
    print('PASS oversized and HDR gallery captures rejected before provider upload')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        standby_driver(tmp)
        cert,key=tmp/'model.pem',tmp/'model.key'
        san=','.join('DNS:'+h for h in HOSTS)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=fixture','-addext','subjectAltName='+san,
                        '-keyout',key,'-out',cert],check=True,capture_output=True)
        native.Provider=Provider
        with ThreadingHTTPServer(('127.0.0.1',0),native.Proxy) as proxy:
            native.PROXY=proxy
            proxy.tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert,key)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            try:
                with running_host(tmp,tmp/'data',cert) as lan,sync_playwright() as pw:
                    browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-proxy-server'])
                    exercise(browser,tmp,tmp/'data',lan)
                    browser.close()
            finally:
                proxy.shutdown()
