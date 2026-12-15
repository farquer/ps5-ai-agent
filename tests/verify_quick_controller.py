"""PS5 ABI fixture and in-page gamepad tests, no physical controller required."""
import json
from pathlib import Path
import tempfile
import time
from verify_direct_ui import running_host
from playwright.sync_api import expect
from verify_quick import LOCAL, post, wait
from verify_quick_regressions import sample, watching, hold, run, new_page


def refused(browser):
    with tempfile.TemporaryDirectory() as name:
        tmp=Path(name)
        root=tmp/'mounts'
        root.mkdir()
        (root/'refused').touch()
        with running_host(tmp,tmp/'data',tmp/'unused.pem') as lan:
            check_save(browser,root,lan)


def check_save(browser,root,lan):
    page=new_page(browser)
    page.add_init_script("""window.keys=null;
      Object.defineProperty(navigator,'getGamepads',{value:()=>keys===null?[]:[{
        index:0,id:'pad',mapping:'standard',connected:true,
        buttons:Array.from({length:18},(_,i)=>({pressed:keys.includes(i)}))
      }]});""")
    page.goto(LOCAL)
    page.locator('[data-page="settings"]').click()
    expect(page.locator('#quickSave')).to_be_enabled()
    page.locator('#quickEnabled').check()
    page.locator('#quickSave').click()
    wait(lambda:post('quick/get')['status']=='unavailable')
    status=post('quick/get')
    assert json.loads((root.parent/'data/quick-chat.json').read_text())==status['settings']
    assert status['settings']['revision']==1 and status['settings']['enabled']
    assert status.get('reason')=='pad-open',status
    for code in ['scePadGetHandle=0x80920008','scePadOpen=0x809B0081']:
        assert code in status['detail'] and code in post('quick/active')['detail']
        expect(page.locator('#quickStatus')).to_contain_text(code)
    expect(page.locator('#quickStatus')).to_contain_text('设置已保存')
    expect(page.locator('#quickStatus')).not_to_contain_text('正在监听')
    post('quick/get',{},403,lan)
    page.evaluate('window.keys=[]')
    expect(page.locator('#quickStatus')).to_contain_text('仅限当前页面')
    page.evaluate('window.keys=[10,11]')
    expect(page.locator('#chatMessage')).to_be_focused()
    page.evaluate('window.keys=null')
    page.keyboard.press('Escape')
    expect(page.locator('#quickStatus')).not_to_contain_text('仅限当前页面')
    assert not (root/'browser').exists()
    log=(root.parent/'data/startup.log').read_text()
    assert log.count('scePadOpen=0x809B0081')==1,log[-500:]
    (root/'refused').unlink()
    wait(watching)
    assert 'detail' not in post('quick/active') and 'reason' not in post('quick/get')
    expect(page.locator('#quickStatus')).to_contain_text('正在监听')
    expect(page.locator('#quickStatus')).not_to_contain_text('809B')
    page.close()
    print('PASS 13.60 dual refusal, saved settings and local-only codes, page chord, deduplicated log and recovery')


def failures():
    with sample(False) as (root,lan):
        for flag,reason,needle in [('logout','user','sceUserServiceGetForegroundUser=0xFFFFFFFF'),
                                   ('disconnected','disconnected','connected=0'),
                                   ('buttons','pad-read','scePadReadState=0xFFFFFFFF')]:
            path=root/flag
            path.write_text('ffffffff')
            wait(lambda:post('quick/get').get('reason')==reason)
            assert needle in post('quick/get')['detail']
            path.unlink()
            wait(watching)
    with sample(False,['disconnected','logout','user-init-failure']) as (root,lan):
        wait(lambda:post('quick/get').get('reason')=='user')
        assert 'sceUserServiceInitialize=0xFFFFFFFE' in post('quick/get')['detail']
        assert 'sceUserServiceGetForegroundUser=0xFFFFFFFF' in post('quick/get')['detail']
    with sample(False,['disconnected','module-failure']) as (root,lan):
        wait(lambda:post('quick/get').get('reason')=='pad-module')
        (root/'no-reader').touch()
        (root/'module-failure').unlink()
        wait(lambda:post('quick/get').get('reason')=='pad-symbol')
        assert 'scePadReadState' in post('quick/get')['detail']
        (root/'no-reader').unlink()
        (root/'disconnected').unlink()
        wait(watching)
        print('PASS separate account, disconnect, read, module and symbol failures and recovery')


def native_chords():
    # A hotkey change cannot fix a refused controller handle. On recovery,
    # require a release so a chord held during the outage cannot launch chat.
    with sample(False,['disconnected','refused']) as (root,_):
        mask='6'
        wait(lambda:post('quick/get').get('reason')=='pad-open')
        buttons=root/'buttons'
        launches=root/'browser'
        buttons.write_text(mask)
        time.sleep(.95)
        assert 'scePadOpen=0x809B0081' in post('quick/get')['detail']
        assert not launches.exists()
        (root/'disconnected').unlink()
        (root/'refused').unlink()
        wait(watching)
        time.sleep(.95)
        assert not launches.exists()
        buttons.write_text('0')
        time.sleep(.2)
        buttons.write_text(mask)
        wait(lambda:launches.exists() and launches.stat().st_size)
        time.sleep(.85)
        assert len(launches.read_text().splitlines())==1
        print('PASS native L3 + R3','refused handle, recovery while held, release and one launch')


def controller():
    with sample(False,['disconnected']) as (root,lan):
        wait(lambda:post('quick/get')['status']=='unavailable')
        (root/'disconnected').unlink()
        wait(watching)
        (root/'other-user').touch()
        wait(lambda:(root/'closed').exists() and '7' in (root/'closed').read_text())
        wait(watching)
        hold(root)
        wait(lambda:(root/'browser').exists())
        assert len((root/'browser').read_text().splitlines())==1
        print('PASS disconnected pad with successful read, foreground switch, reopen and dispatch')
    with sample(False,['borrow','positive']) as (root,lan):
        hold(root)
        wait(lambda:(root/'browser').exists())
        (root/'disconnected').touch()
        wait(lambda:not watching())
        assert not (root/'closed').exists()
        (root/'disconnected').unlink()
        wait(watching)
        print('PASS existing pad handle and positive read return, disconnect never closes borrowed handle')
    with sample(False) as (root,lan):
        (root/'buttons').write_text('6')
        time.sleep(.15)
        (root/'other-user').touch()
        time.sleep(1)
        assert not (root/'browser').exists()
        hold(root)
        wait(lambda:(root/'browser').exists())
        print('PASS user change during hold requires all chord keys to be released')


def browser_delivery(browser):
    with sample(False) as (root,lan):
        page=new_page(browser)
        page.goto(LOCAL)
        expect(page.locator('#snapshot')).to_be_visible()
        for origin in ('assistant','models','settings'):
            page.locator('[data-page="'+origin+'"]').click()
            page.locator('#quickEntry').click()
            expect(page.locator('#chatMessage')).to_be_focused()
            page.keyboard.press('Escape')
            expect(page.locator('#'+origin)).to_be_visible()
        page.wait_for_timeout(1700)
        hold(root)
        expect(page.locator('#chatMessage')).to_be_focused()
        page.wait_for_timeout(1900)
        hold(root)
        expect(page.locator('#quickShade')).to_be_hidden()
        assert not (root/'browser').exists() and 'ticket' not in post('quick/active')
        page.close()
        print('PASS quick entry from console, models and settings, focused native handoff without relaunch')


def dual_input(browser):
    with sample(False) as (root,lan):
        page=new_page(browser)
        page.add_init_script("""window.chord=[[],[]];
            Object.defineProperty(navigator,'getGamepads',{value:()=>window.chord.map((keys,index)=>({
              index,id:'dual',mapping:'standard',connected:true,
              buttons:Array.from({length:18},(_,i)=>({pressed:keys.includes(i)}))
            }))});""")
        page.goto(LOCAL)
        expect(page.locator('#quickEntry')).to_be_visible()
        page.wait_for_timeout(1700)
        page.evaluate("window.chord=[[10],[11]]")
        page.wait_for_timeout(910)
        expect(page.locator('#quickShade')).to_be_hidden()
        page.evaluate("window.chord=[[],[]]")
        page.wait_for_timeout(220)
        page.evaluate("window.chord=[[],[10,11]]")
        expect(page.locator('#chatMessage')).to_be_focused()
        page.evaluate("window.chord=[[],[]]")
        page.keyboard.press('Escape')
        page.wait_for_timeout(400)
        claims=[]
        page.on('request',lambda req:claims.append(req.url) if req.url.endswith('/quick/claim') else None)
        (root/'buttons').write_text('6')
        page.evaluate("window.chord=[[10,11],[]]")
        expect(page.locator('#chatMessage')).to_be_focused()
        (root/'buttons').write_text('0')
        page.evaluate("window.chord=[[],[]]")
        page.wait_for_timeout(2100)
        (root/'buttons').write_text('6')
        page.evaluate("window.chord=[[10,11],[]]")
        expect(page.locator('#quickShade')).to_be_hidden()
        page.wait_for_timeout(1100)
        (root/'buttons').write_text('0')
        page.evaluate("window.chord=[[],[]]")
        page.wait_for_timeout(1700)
        expect(page.locator('#quickShade')).to_be_hidden()
        assert len(claims)==1 and not (root/'browser').exists()
        page.close()
        print('PASS independent second pad, no split chord and single native/browser dispatch')


if __name__=='__main__':
    run(lambda browser:(refused(browser),failures(),native_chords(),controller(),browser_delivery(browser),dual_input(browser)))
