"""PS5 ABI fixture and in-page gamepad tests, no physical controller required."""
import time
from playwright.sync_api import expect
from verify_quick import LOCAL, post, wait
from verify_quick_regressions import sample, watching, hold, run, new_page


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
        (root/'buttons').write_text('1c00')
        time.sleep(.35)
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
        assert not (root/'browser').exists()
        page.close()
        print('PASS quick entry from console, models and settings, focused native handoff without relaunch')


if __name__=='__main__':
    run(lambda browser:(controller(),browser_delivery(browser)))
