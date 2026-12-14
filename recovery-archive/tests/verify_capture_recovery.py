"""dev.4 regressions. Only local HTTP, a simulated account service and Chromium."""
from pathlib import Path
from types import SimpleNamespace
import os
import tempfile
import time

from playwright.sync_api import sync_playwright, expect
from verify_capture_lifecycle import start_capture
from verify_quick_regressions import sample,args,new_page,hold,picture,PNG
from verify_quick import instrument,post,wait,LOCAL
import verify_native as native


def lag(root):
    slow=root/'slow-user'
    slow.touch()
    time.sleep(.18)
    slow.unlink()


def fallback(browser):
    for phase in ['waiting','unclaimed']:
        with sample() as (root,lan):
            hold(root)
            if phase=='waiting':
                lag(root)
            picture(root).write_bytes(PNG)
            wait(lambda:(root/'browser').exists(),4)
            if phase=='unclaimed':
                lag(root)
            page=new_page(browser)
            claims=[]
            network=[]
            def observe(response):
                if response.url.endswith('/quick/claim') and response.ok:
                    claims.append(response.json()['event'])
            page.on('request',lambda r:network.append(r.url))
            page.on('response',observe)
            page.goto((root/'browser').read_text().strip())
            expect(page.locator('#chatMessage')).to_be_focused()
            expect(page.locator('#chatStatus')).to_contain_text('账号检查中断')
            expect(page.locator('#screenAttachment')).to_be_hidden()
            assert len(claims)==1 and claims[0]['code']==412
            assert not {'proof','data','mime'}.intersection(claims[0])
            assert not any(s.endswith(('/api/edit','/device/capture')) for s in network)
            page.locator('#chatMessage').fill('检查系统版本')
            page.locator('#chatSend').click()
            expect(page.locator('#chatTranscript')).to_contain_text('未返回系统版本')
            assert not any(s.endswith('/api/edit') for s in network)
            page.close()
            print('PASS 55ms identity gap during '+phase+' opens usable text chat with no picture or upload')
    with sample() as (root,lan):
        page=start_capture(browser,lan)
        lag(root)
        picture(root).write_bytes(PNG)
        expect(page.locator('#chatStatus')).to_contain_text('账号检查中断')
        expect(page.locator('#screenAttachment')).to_be_hidden()
        page.locator('#chatScreen').click()
        expect(page.locator('#screenAttachment')).to_contain_text('45')
        picture(root).write_bytes(PNG)
        expect(page.locator('#screenPreview')).to_be_visible()
        page.close()
        print('PASS manual identity gap shows the correct cause and a new capture succeeds')


def offline(browser):
    for phase in ['preview','waiting']:
        with sample() as (root,lan):
            page=start_capture(browser,lan)
            proofs=[]
            attempts=[]
            def observe(res):
                if res.url.endswith('/device/preview') and res.ok:
                    data=res.json()
                    if data.get('proof'): proofs.append(data['proof'])
            page.on('response',observe)
            page.on('request',lambda r:attempts.append(r) if r.url.endswith(('/device/cancel','/api/edit')) else None)
            if phase=='preview':
                picture(root).write_bytes(PNG)
                expect(page.locator('#screenPreview')).to_be_visible()
                assert proofs
            page.context.set_offline(True)
            page.locator('#screenRemove').click()
            expect(page.locator('#screenAttachment')).to_be_hidden()
            expect(page.locator('#captureCancelStatus')).to_contain_text('尚未确认')
            if proofs: post('device/check',dict(args(),proof=proofs[0]),origin=lan)
            else: post('device/capture',args(),423)
            page.context.set_offline(False)
            expect(page.locator('#captureCancelStatus')).to_be_hidden(timeout=6500)
            if proofs: post('device/check',dict(args(),proof=proofs[0]),409,lan)
            fresh=post('device/capture',args())
            assert len(attempts)>=2
            for req in attempts:
                assert req.url.endswith('/device/cancel')
                assert set(req.post_data_json).issubset({'ticket','proof','provider','model','policyRevision'})
            page.evaluate("window.dispatchEvent(new Event('online'))")
            page.wait_for_timeout(1100)
            picture(root).write_bytes(PNG)
            assert post('device/preview',dict(args(),**fresh))['data']
            page.close()
            print('PASS offline '+phase+' cancellation warns, revokes on reconnect and leaves new captures intact')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as name:
        native.PROXY=SimpleNamespace(server_port=1)
        instrument(Path(name))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-proxy-server'])
            fallback(browser)
            offline(browser)
            browser.close()
