"""Capture ownership, account changes, gallery ambiguity and bounded leases."""
import os
import time
from playwright.sync_api import expect
from verify_quick import post
from verify_quick_regressions import sample, args, picture, PNG, run
from verify_capture_lifecycle import start_capture


def owners():
    with sample() as (root,lan):
        req=dict(args(),**post('device/capture',args(),origin=lan))
        for action in ('preview','cancel'):
            post('device/'+action,req,409)
        post('device/capture',args(),423)
        time.sleep(.03)
        picture(root).write_bytes(PNG)
        proof=post('device/preview',req,origin=lan)['proof']
        check=dict(args(),proof=proof)
        post('device/check',check,409)
        post('device/check',check,origin=lan)
        # Simulate a stale cancel sent before the delivery response arrived.
        newer=dict(args(),**post('device/capture',args()))
        post('device/cancel',req,origin=lan)
        post('device/check',check,409,lan)
        post('device/preview',newer)
        print('PASS local/LAN separation, late cancel by ticket revokes its proof only')
    with sample() as (root,lan):
        req=dict(args(),**post('device/capture',args()))
        time.sleep(8.4)
        post('device/capture',args(),origin=lan)
        post('device/preview',req,409)
        print('PASS abandoned request releases ownership for takeover after 8 s')


def gallery():
    with sample() as (root,lan):
        req=dict(args(),**post('device/capture',args()))
        time.sleep(.05)
        a=picture(root)
        b=a.with_name('b.jpg')
        a.write_bytes(PNG)
        b.write_bytes(b'jpeg'*12)
        stamp=time.time_ns()
        for f in (a,b):
            os.utime(f,ns=(stamp,stamp))
        post('device/preview',req,422)
        b.unlink()
        bad=a.parent.joinpath(*['sub']*7)
        bad.mkdir(parents=True)
        post('device/preview',req,507)
        print('PASS equal timestamps and incomplete gallery refuse ambiguous or stale previews')


def preview_switch(browser):
    with sample() as (root,lan):
        page=start_capture(browser,lan)
        picture(root).write_bytes(PNG)
        expect(page.locator('#screenPreview')).to_be_visible()
        (root/'other-user').touch()
        expect(page.locator('#screenAttachment')).to_be_hidden()
        expect(page.locator('#chatStatus')).to_contain_text('失效')
        assert page.locator('#screenPreview').get_attribute('src') is None
        page.close()
        print('PASS preview revoked on foreground switch and removed from phone DOM')


if __name__=='__main__':
    run(lambda browser:(owners(),gallery(),preview_switch(browser)))
