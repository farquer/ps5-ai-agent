"""Regressions found by comparing v0.5.1 and v0.5.2. Local fixtures only."""
from contextlib import contextmanager
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from playwright.sync_api import expect

import verify_native as native
from verify_capture_lifecycle import start_capture
from verify_direct_ui import running_host
from verify_quick import LOCAL, MODELS, PROVIDER, post, wait
from verify_quick_regressions import PNG, args, hold, new_page, picture, run, sample, watching


def stale_handle():
    # Handle 9 is borrowed and always fails. Closing it aborts the fixture.
    with sample(False, ['stale']) as (root, _):
        hold(root)
        wait(lambda: (root/'browser').exists())
        (root/'other-user').touch()
        wait(lambda: (root/'closed').exists() and '7' in (root/'closed').read_text())
        assert len((root/'browser').read_text().splitlines()) == 1
        print('PASS R1 stale borrowed pad recovers using a fresh handle, only owned handle closed')


def change_model(lan):
    post('/api/profile/save', dict(provider=PROVIDER, model='glm-4.6v', key=''), origin=lan)
    assert post('/api/profile/status', dict(provider=PROVIDER), origin=lan)['model'] == 'glm-4.6v'


def handoff(browser):
    for case, code in [('model', 424), ('position', 0), ('capacity', 423)]:
        with sample(attach=case != 'position') as (root, lan):
            page = new_page(browser)
            requests = []
            page.on('request', lambda req: requests.append(req.url))
            page.goto(LOCAL)
            expect(page.locator('#snapshot')).to_be_visible()
            expect(page.locator('#quickEnabled')).to_be_checked()
            if case == 'model':
                change_model(lan)
            elif case == 'position':
                settings = post('quick/get')['settings']
                post('quick/set', dict(settings=dict(settings, position='center'), approved=True))
                wait(watching)
            else:
                for _ in range(8):
                    ticket = post('device/capture', args(), origin=lan)
                    time.sleep(.03)
                    picture(root).write_bytes(PNG)
                    assert post('device/preview', dict(args(), **ticket), origin=lan)['proof']
            with page.expect_response('**/quick/claim', timeout=9000) as result:
                hold(root)
                if case == 'capacity':
                    picture(root).write_bytes(PNG)
            event = result.value.json()['event']
            assert event['code'] == code and not {'data', 'proof', 'mime'}.intersection(event)
            expect(page.locator('#chatMessage')).to_be_focused()
            expect(page.locator('#screenAttachment')).to_be_hidden()
            if case == 'position':
                expect(page.locator('#memory')).to_have_attribute('data-position', 'center')
            else:
                expect(page.locator('#chatStatus')).to_contain_text('文字对话')
            assert not any(url.endswith(('/api/edit', '/device/capture')) for url in requests)
            assert 'ticket' not in post('quick/active')
            page.close()
            print('PASS', {'model':'R2', 'position':'R3', 'capacity':'R4'}[case],
                  case, 'handoff opens once without image or upload')

    # Also change the destination after capture, before the first claim.
    with sample() as (root, lan):
        hold(root)
        picture(root).write_bytes(PNG)
        wait(lambda: (root/'browser').exists())
        ticket = (root/'browser').read_text().strip().split('-')[-1]
        change_model(lan)
        query = dict(ticket=ticket, policyRevision=0)
        event = post('quick/claim', query)['event']
        assert event['code'] == 424 and set(event) == {'code', 'revision'}
        post('quick/claim', query, 409)
        print('PASS R2 profile changed after Create drops the picture before claim and rejects replay')


@contextmanager
def manual_capture_host():
    # Isolate the wall-clock test from the mock controller monitor's 40 ms
    # identity sampling requirement. Account gaps have their own fault tests.
    with tempfile.TemporaryDirectory() as name, patch.object(native, 'BIN', native.ROOT/'dist/ps5-ai-agent-host'):
        tmp = Path(name)
        root = tmp/'mounts'
        picture(root).parent.mkdir(parents=True)
        with running_host(tmp, tmp/'data', tmp/'unused.pem') as lan:
            post('/api/profile/save', dict(provider=PROVIDER, model=MODELS[1], key=native.KEY))
            yield root, lan


def deadlines(browser):
    # Exercise both clocks in real time, without weakening the 45 s limit.
    with manual_capture_host() as (_, lan):
        auth = post('device/capture', args(), origin=lan)
        assert auth['timeoutMs'] == 45000
        request = dict(args(), ticket=auth['ticket'])
        start = time.monotonic()
        for elapsed in range(6, 43, 6):
            time.sleep(max(0, start + elapsed - time.monotonic()))
            assert 'data' not in post('device/preview', request, origin=lan)
        time.sleep(max(0, start + 45.5 - time.monotonic()))
        post('device/preview', request, 409, lan)
        fresh = post('device/capture', args(), origin=lan)
        assert fresh['ticket'] != auth['ticket']
        post('device/cancel', request, 409, lan)
        post('device/preview', dict(args(), ticket=fresh['ticket']), origin=lan)
        print('PASS R5 poll at 42 seconds cannot reserve the gallery past 45 seconds')
    with manual_capture_host() as (root, lan):
        page = start_capture(browser, lan)
        page.wait_for_timeout(43300)
        expect(page.locator('#screenAttachment')).to_be_visible()
        picture(root).write_bytes(PNG)
        expect(page.locator('#screenPreview')).to_be_visible()
        page.close()
        print('PASS R6 Create at 43.3 seconds still reaches manual preview')


def cached_page(browser):
    with sample() as (root, lan):
        page = start_capture(browser, lan)
        with page.expect_response('**/device/preview') as result:
            picture(root).write_bytes(PNG)
        proof = result.value.json()['proof']
        expect(page.locator('#screenPreview')).to_be_visible()
        page.context.set_offline(True)
        page.evaluate("dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}))")
        expect(page.locator('#screenAttachment')).to_be_hidden()
        expect(page.locator('#captureCancelStatus')).to_be_visible()
        page.wait_for_timeout(350)
        post('device/check', dict(args(), proof=proof), origin=lan)
        page.context.set_offline(False)
        page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))")
        expect(page.locator('#captureCancelStatus')).to_be_hidden()
        post('device/check', dict(args(), proof=proof), 409, lan)
        page.close()
        print('PASS R7 offline pagehide retains the cancellation, pageshow confirms revocation')


def script_recovery(browser):
    with sample(False) as (_, lan):
        for name in ['app.js', 'chat-files.js', 'quick-chat.js', 'agent-tools.js']:
            page = new_page(browser)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/'+name, lambda route: route.abort('connectionreset'), times=1)
            page.goto(lan)
            expect(page.locator('#snapshot')).to_be_visible()
            expect(page.locator('#bootFailure')).to_be_hidden()
            expect(page.locator('#chatMessage')).to_have_count(1)
            assert not errors, errors
            page.close()
            print('PASS R8 single network loss recovers without a duplicate composer', name)
        page = new_page(browser)
        page.route('**/quick-chat.js', lambda route: route.abort(), times=2)
        page.goto(lan)
        expect(page.locator('#bootFailure')).to_contain_text('quick-chat.js')
        expect(page.locator('#app')).to_be_hidden()
        page.locator('#retryBoot').click()
        expect(page.locator('#snapshot')).to_be_visible()
        expect(page.locator('#bootFailure')).to_be_hidden()
        page.close()
        print('PASS R8 persistent failure identifies the failed script and offers working reload')


def main(browser):
    stale_handle()
    handoff(browser)
    cached_page(browser)
    script_recovery(browser)
    deadlines(browser)


if __name__ == '__main__':
    run(main)
