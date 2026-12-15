"""Quick chat: real HTTP, browser, model TLS fixture, and optional PS5 ABI simulation."""
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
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
from verify_device_agent import Provider, HOSTS, calls, MODELS

LOCAL=native.ORIGIN
KEYS='Control+Shift+Space'
PROVIDER='Zhipu GLM'
def screenshot(page,name):
    if os.getenv('QUICK_SCREENSHOTS'):
        page.screenshot(path=Path(os.environ['QUICK_SCREENSHOTS'])/(name+'.png'))

def exercise(browser,tmp,data,lan):
    initial=post('quick/get')['settings']
    assert initial==dict(enabled=False,attach=False,position='right',opacity=100,provider='',model='',revision=0)
    for action in ['get','set','active','claim']:
        post('quick/'+action,{},403,lan)
    post('quick/set',dict(settings=initial),403)
    post('quick/active',{},409)
    post('quick/claim',dict(ticket='a'*32,policyRevision=0),409)
    for bad in [dict(opacity=85),dict(chord='triangle'),dict(chord='l3r3'),dict(enabled=1),dict(position='top'),dict(revision=1.5),
                dict(attach=True,provider=PROVIDER,model=MODELS[0]),dict(attach=True,provider=PROVIDER,model=MODELS[1]),dict(provider=PROVIDER),dict(extra=True)]:
        post('quick/set',dict(settings=dict(initial,**bad),approved=True),422)
    print('PASS local-only quick API, opt-in, invalid button, type, opacity, revision, extra fields and text-only model')
    post('/api/profile/save',dict(provider=PROVIDER,model=MODELS[1],key=native.KEY))
    page=browser.new_page(locale='zh-CN')
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(6000)
    page.add_init_script("""window.pressedKeys=[];
      Object.defineProperty(navigator,'getGamepads',{value:()=>window.pressedKeys===null?[]:
        [{index:0,id:'fixture',connected:true,mapping:'standard',buttons:Array.from({length:18},(_,i)=>({pressed:pressedKeys.includes(i)}))}]});""")
    el=lambda id:page.locator('#'+id)
    page.goto(LOCAL)
    expect(el('snapshot')).to_be_visible()
    page.keyboard.press(KEYS)
    expect(el('chatMessage')).to_be_focused()
    el('chatMessage').fill('草稿')
    page.keyboard.press(KEYS)
    page.keyboard.press('Escape')
    expect(el('snapshot')).to_be_visible()
    expect(el('quickShade')).to_be_hidden()
    page.locator('[data-page="models"]').click()
    el('provider').select_option(PROVIDER)
    expect(el('model')).to_have_value(MODELS[1])
    page.keyboard.press(KEYS)
    expect(el('chatMessage')).to_be_focused()
    el('chatRecipient').click()
    expect(el('quickShade')).to_be_hidden()
    expect(el('models')).to_be_visible()
    expect(el('model')).to_have_value(MODELS[1])
    print('PASS opening quick chat from Models and returning to the same page keeps the selected model visible')
    page.locator('[data-page="settings"]').click()
    expect(el('quickSave')).to_be_enabled()
    el('quickEnabled').check()
    expect(el('quickPosition')).to_have_count(0)
    expect(el('quickOpacity')).to_have_count(0)
    expect(el('quickChord')).to_have_count(0)
    expect(el('quickControls')).to_contain_text('L3 + R3')
    el('quickSave').click()
    expect(el('quickStatus')).to_contain_text('仅限当前页面')
    post('quick/set',dict(approved=True,settings=initial),409)
    assert post('quick/get')['settings']['revision']==1
    print('PASS keyboard shortcut, repeated key, focus, Escape, fixed layout and stale settings refusal')
    def pad(keys,ms):
        page.evaluate('keys=>{window.pressedKeys=keys}',keys)
        page.wait_for_timeout(ms)
    pad([],200)
    pad([4,5,3],840)
    pad([4,5,2,1],840)
    pad([10,11],200)
    pad(None,150)
    pad([10,11],810)
    expect(el('quickShade')).to_be_hidden()
    pad([],180)
    pad([10,11,4],550)
    expect(el('chatMessage')).to_be_focused()
    expect(el('chatMessage')).to_have_value('草稿')
    expect(el('memory')).to_have_css('opacity','1')
    assert el('memory').bounding_box()['x']>70
    pad([],130)
    pad([10,11],980)
    expect(el('quickShade')).to_be_hidden()
    pad([],130)
    pad([10,11],550)
    expect(el('chatMessage')).to_be_focused()
    pad([],130)
    pad([1],140)
    expect(el('quickShade')).to_be_hidden()
    pad([],130)
    print('PASS standard gamepad fixed toggle, old shortcuts ignored, extra press, disconnect, release, circle and draft preservation')
    el('quickAttach').check()
    el('quickSave').click()
    expect(el('quickStatus')).to_contain_text(MODELS[1])
    el('quickSettings').scroll_into_view_if_needed()
    screenshot(page,'settings')
    saved=data/'quick-chat.json'
    assert saved.stat().st_mode&0o777==0o600 and native.KEY not in saved.read_text()
    assert json.loads(saved.read_text())==post('quick/get')['settings']
    el('quickTest').click()
    expect(el('screenAttachment')).to_contain_text('Create')
    el('quickClose').click()
    expect(el('quickTest')).to_be_focused()
    el('quickTest').click()
    expect(el('screenAttachment')).to_contain_text('Create')
    gallery=tmp/'mounts/user/av_contents/photo/game'
    gallery.mkdir(parents=True)
    (gallery/'test.png').write_bytes((native.ROOT/'launcher/icon0.png').read_bytes())
    expect(el('screenPreview')).to_be_visible()
    el('chatMessage').press('Enter')
    assert not calls
    el('quickClose').click()
    assert el('screenPreview').get_attribute('src') is None
    print('PASS saved private preferences without API key, fresh photo, explicit send only and cancellation')
    page.close()
    phone=browser.new_page(locale='en-US',viewport=dict(width=390,height=844))
    phone.goto(lan)
    expect(phone.locator('#snapshot')).to_be_visible()
    phone.locator('[data-page="settings"]').click()
    expect(phone.locator('#quickControls')).to_be_hidden()
    phone.locator('#quickTest').click()
    expect(phone.locator('#chatMessage')).to_be_focused()
    expect(phone.locator('#screenAttachment')).to_be_hidden()
    assert phone.evaluate('document.body.scrollWidth<=innerWidth')
    phone.locator('#chatRecipient').click()
    expect(phone.locator('#models')).to_be_visible()
    expect(phone.locator('#quickShade')).to_be_hidden()
    phone.close()
    assert not errors,errors
    print('PASS mobile English LAN chat, no native preferences, no automatic photo, modal navigation and no JS errors')

def instrument(tmp):
    objs=[p for p in Path('.build/host').rglob('*.o') if p.name!='quick.o']
    native.BIN=tmp/'simulated'
    subprocess.run(['cc','-std=gnu11','-D_GNU_SOURCE','-Isrc','-I.deps/src/cJSON','-I.deps/host/include',
        'tests/quick_pad_fixture.c',*objs,'-L.deps/host/lib','-lmicrohttpd','-lmbedtls','-lmbedx509',
        '-lmbedcrypto','-lpthread','-lm','-o',native.BIN],check=True)

def wait(check,seconds=7):
    for _ in range(seconds*20):
        if check(): return
        time.sleep(.05)
    raise AssertionError('timeout: '+str(post('quick/get')))

def simulated(browser,tmp,data):
    root=tmp/'mounts'
    def press(mask,delay=.2):
        (root/'buttons').write_text(mask)
        time.sleep(delay)
    def launches():
        f=root/'browser'
        return f.read_text().splitlines() if f.exists() else []
    state=lambda:post('quick/get')['status']
    assert post('quick/get')['settings']['attach']
    assert 'chord' not in post('quick/get')['settings']
    wait(lambda:state()=='unavailable')
    (root/'missing').unlink()
    press('6')
    wait(lambda:state()=='watching')
    time.sleep(.85)
    assert not launches()
    press('0')
    press('6',.18)
    press('ffffffff')
    wait(lambda:state()=='unavailable')
    press('6')
    wait(lambda:state()=='watching')
    time.sleep(.82)
    assert not launches()
    print('PASS native restart, missing PS5 module recovery, controller disconnect and no trigger until released')
    press('0')
    press('6',1.1)
    press('0')
    assert not launches()
    gallery=root/'user/av_contents/photo/game'
    (gallery/'fresh.png').write_bytes((native.ROOT/'launcher/icon0.png').read_bytes())
    wait(lambda:len(launches())==1)
    url=launches()[0]
    assert re.fullmatch(re.escape(LOCAL)+r'/#quick-[0-9a-f]{32}',url)
    args=dict(policyRevision=post('policy/get')['revision'],ticket=url.split('-')[-1])
    post('quick/claim',dict(args,ticket='b'*32),409)
    post('quick/claim',dict(args,policyRevision=-1),409)
    page=browser.new_page(locale='zh-CN',viewport=dict(width=1440,height=900))
    requests=[]
    page.on('request',lambda r:requests.append(r.url))
    page.goto(url)
    el=lambda name:page.locator('#'+name)
    expect(el('screenPreview')).to_be_visible(timeout=8000)
    assert '#' not in page.url and not calls and not any('/device/capture' in r for r in requests)
    post('quick/claim',args,409)
    el('chatMessage').fill('请帮我看一下这张截图')
    screenshot(page,'preview')
    el('chatSend').click()
    expect(el('chatTranscript')).to_contain_text('已收到图片')
    assert len(calls)==1 and not post('memory/get')['turns']
    expect(el('screenAttachment')).to_be_hidden()
    print('PASS native chord to fixed browser URL, fresh image handoff, revision and replay protection, one confirmed upload to mock TLS model')
    el('quickClose').click()
    press('6',1.04)
    press('0')
    permission('off')
    (gallery/'revoked.png').write_bytes((native.ROOT/'launcher/icon0.png').read_bytes())
    wait(lambda:state()=='paused')
    assert len(launches())==1 and len(calls)==1
    permission('ask')
    page.reload()
    wait(lambda:state()=='watching')
    page.wait_for_timeout(1800)
    press('6',1.05)
    press('0')
    expect(el('chatStatus')).to_contain_text('未收到新截图',timeout=16500)
    assert len(launches())==1 and len(calls)==1
    print('PASS native policy revocation cancels capture, foreground delivery without relaunch, 12-second timeout never reuses an old image')
    page.close()
    settings=post('quick/get')['settings']
    post('quick/set',dict(approved=True,settings=dict(settings,attach=False,provider='',model='')))
    wait(lambda:state()=='watching')
    press('0')
    press('6',1.7)
    wait(lambda:len(launches())==2)
    assert len(launches())==2
    ticket=launches()[-1].split('-')[-1]
    args=dict(policyRevision=post('policy/get')['revision'],ticket=ticket)
    event=post('quick/claim',args)['event']
    assert event['code']==0 and 'data' not in event
    press('0')
    print('PASS native text-only L3 + R3 shortcut without capture and single launch on sustained hold')

def main():
    with tempfile.TemporaryDirectory() as name, sync_playwright() as pw:
        tmp=Path(name)
        data=tmp/'data'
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
                browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-proxy-server'])
                with running_host(tmp,data,cert) as lan:
                    exercise(browser,tmp,data,lan)
                if Path('.build/host/src/quick.o').exists():
                    # A PS5 that already saved v0.5.5 settings must still start.
                    config=data/'quick-chat.json'
                    config.write_text(json.dumps(dict(json.loads(config.read_text()),chord='square')))
                    instrument(tmp)
                    (tmp/'mounts/missing').touch()
                    with running_host(tmp,data,cert):
                        simulated(browser,tmp,data)
                browser.close()
            finally:
                proxy.shutdown()

if __name__=='__main__':
    main()
