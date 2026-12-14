"""Cancellation during and after preview delivery on a simulated phone."""
from playwright.sync_api import expect
from verify_quick_regressions import sample, picture, args, PNG, run
from verify_quick import post, PROVIDER, MODELS


def start_capture(browser,lan):
    page=browser.new_page(locale='zh-CN',viewport=dict(width=390,height=844),is_mobile=True,has_touch=True)
    page.goto(lan)
    expect(page.locator('#snapshot')).to_be_visible()
    page.locator('[data-page="models"]').click()
    page.locator('#provider').select_option(PROVIDER)
    expect(page.locator('#model')).to_have_value(MODELS[1])
    page.locator('[data-page="memory"]').click()
    page.locator('#chatScreen').click()
    expect(page.locator('#screenAttachment')).to_contain_text('45')
    return page


def cancel(browser):
    for phase in ['before','after']:
        with sample() as (root,lan):
            page=start_capture(browser,lan)
            records=[]
            def intercept(route):
                records.append(route.request.post_data_json)
                if len(records)==1:
                    route.fulfill(status=503,body='retry')
                else:
                    route.continue_()
            page.route('**/device/cancel',intercept)
            if phase=='after':
                picture(root).write_bytes(PNG)
                expect(page.locator('#screenPreview')).to_be_visible()
            page.locator('#screenRemove').click()
            expect(page.locator('#captureCancelStatus')).to_be_visible()
            expect(page.locator('#captureCancelStatus')).to_be_hidden()
            assert len(records)==2 and records[0]==records[1]
            if phase=='after':
                post('device/check',records[0],409,lan)
            else:
                post('device/preview',records[0],409,lan)
            page.close()
            print('PASS transient 503 is retried without an online event '+phase+' preview')


def page_exit(browser):
    with sample() as (root,lan):
        page=start_capture(browser,lan)
        with page.expect_response('**/device/cancel') as resp:
            page.evaluate("dispatchEvent(new Event('pagehide'))")
        assert resp.value.ok
        expect(page.locator('#screenAttachment')).to_be_hidden()
        post('device/capture',args())
        page.close()
        print('PASS page exit clears pending ticket using beacon')


if __name__=='__main__':
    run(lambda browser:(cancel(browser),page_exit(browser)))
