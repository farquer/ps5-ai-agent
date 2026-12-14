"""Exercise a real HTTP listener with the instrumented native pad and gallery."""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import os
import tempfile
import time

from playwright.sync_api import expect, sync_playwright
import verify_native as native
from verify_direct_ui import running_host
from verify_quick import post, wait, instrument, LOCAL, PROVIDER, MODELS

PNG=(native.ROOT/'launcher/icon0.png').read_bytes()


def args():
    return dict(provider=PROVIDER,model=MODELS[1],approved=True,policyRevision=0)


def picture(root):
    return root/'user/av_contents/photo/game/new.png'


def new_page(browser):
    page=browser.new_page(locale='zh-CN')
    page.set_default_timeout(8000)
    return page


def watching():
    return post('quick/get')['status']=='watching'


@contextmanager
def sample(attach=True, flags=()):
    with tempfile.TemporaryDirectory() as name:
        tmp=Path(name)
        root=tmp/'mounts'
        picture(root).parent.mkdir(parents=True)
        for flag in flags:
            (root/flag).touch()
        with running_host(tmp,tmp/'data',tmp/'unused.pem') as lan:
            post('/api/profile/save',dict(provider=PROVIDER,model=MODELS[1],key=native.KEY))
            config=post('quick/get')['settings']
            config.update(enabled=True,attach=attach,provider=PROVIDER if attach else '',model=MODELS[1] if attach else '')
            post('quick/set',dict(settings=config,approved=True))
            if 'disconnected' not in flags:
                wait(watching)
            yield root,lan


def hold(root):
    (root/'buttons').write_text('0')
    time.sleep(.16)
    (root/'buttons').write_text('1c00')
    time.sleep(1.03)
    (root/'buttons').write_text('0')


def simultaneous():
    from concurrent.futures import ThreadPoolExecutor
    with sample() as (root,lan):
        with ThreadPoolExecutor(6) as jobs:
            codes=list(jobs.map(lambda _: post('device/capture',args(),None,lan),range(6)))
        assert sorted(codes)==[200]+[423]*5,codes
        hold(root)
        wait(lambda:(root/'browser').exists())
        ticket=(root/'browser').read_text().strip().split('-')[-1]
        event=post('quick/claim',dict(ticket=ticket,policyRevision=0))['event']
        assert event['code']==423 and 'data' not in event
        print('PASS one of six simultaneous requests owns Create, native shortcut gets text only')


def identity():
    for flag in ['other-user','logout']:
        with sample() as (root,lan):
            hold(root)
            (root/flag).touch()
            time.sleep(.22)
            (root/flag).unlink()
            picture(root).write_bytes(PNG)
            time.sleep(.92)
            assert not (root/'browser').exists()
            assert 'ticket' not in post('quick/active')
            print('PASS transient '+flag+' invalidates the entire pending shortcut')


def delayed_profile(browser):
    with sample() as (root,lan):
        hold(root)
        picture(root).write_bytes(PNG)
        wait(lambda:(root/'browser').exists())
        page=new_page(browser)
        def delay(route):
            time.sleep(.6)
            route.continue_()
        page.route('**/api/profile/status',delay)
        page.goto((root/'browser').read_text().strip())
        expect(page.locator('#screenPreview')).to_be_visible()
        expect(page.locator('#chatMessage')).to_be_focused()
        page.close()
        print('PASS delayed model profile and native-to-browser handoff')


def run(fn):
    native.PROXY=SimpleNamespace(server_port=1)
    with tempfile.TemporaryDirectory() as name:
        if os.getenv('PS5_TEST_BIN'):
            native.BIN=Path(os.environ['PS5_TEST_BIN'])
        else:
            instrument(Path(name))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-proxy-server'])
            fn(browser)
            browser.close()


if __name__=='__main__':
    def main(browser):
        simultaneous()
        identity()
        delayed_profile(browser)
    run(main)
