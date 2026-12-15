"""Two real clients against native HTTP and an isolated local provider TLS proxy."""
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

import verify_native as native
from verify_direct_lan import wait_for_lan
from verify_policies import post


def exercise(browser, data, lan):
    pages = [browser.new_page(locale=locale, viewport={'width':width,'height':840})
             for locale,width in [('en-US',1280),('zh-CN',390)]]
    errors = []
    def guard(route):
        if route.request.url.startswith((native.ORIGIN+'/', lan+'/')):
            route.continue_()
        else:
            errors.append('Unplanned external browser request')
            route.abort()
    for page,origin in zip(pages,[native.ORIGIN,lan]):
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.route('**/*',guard)
        page.set_default_timeout(5000)
        page.goto(origin)
        page.wait_for_function("window.AgentSkills && AgentSkills.loaded && AgentPolicy.canRead('workspace','x')")
    pc,phone = pages
    el = lambda id:pc.locator('#'+id)
    m = lambda id:phone.locator('#'+id)
    nav = lambda id:pc.locator('[data-page="'+id+'"]').click()
    mobile = lambda id:phone.locator('[data-page="'+id+'"]').click()
    nav('models')
    el('provider').select_option('Claude')
    el('key').fill('invalid')
    el('testCatalog').click()
    expect(el('providerHealth')).to_contain_text('credentials')
    el('key').fill(native.KEY)
    el('model').select_option('fixture-model')
    el('testCatalog').click()
    expect(el('providerHealth')).to_contain_text('model listed')
    native.Provider.models.remove('fixture-model')
    el('testCatalog').click()
    expect(el('providerHealth')).to_contain_text('unlisted')
    native.Provider.models.append('fixture-model')
    el('testModel').click()
    expect(el('providerHealth')).to_contain_text('Model responded')
    expect(el('providerHealth')).to_contain_text('ms')
    body = native.calls[-1][-1]
    assert json.loads(body['messages'][0]['content']) == {'instruction':'Reply with OK.','document':''}
    assert 'Answer the current question' in body['system'] and native.KEY not in str(body)
    print('PASS catalog authorization, listed and unlisted model, isolated generation probe, latency and fixed payload')
    for name,expected in [('busy','quota'),('claude-bad-part','incomplete')]:
        el('model').select_option(name)
        el('testModel').click()
        expect(el('providerHealth')).to_contain_text(expected)
        assert native.KEY not in el('providerHealth').inner_text()
    el('model').select_option('fixture-model')
    with pc.expect_response('**/api/profile/save'):
        el('saveProfile').click()
    expect(el('key')).to_have_value('')
    print('PASS provider errors, quota, incomplete response, key never displayed, switch to on-console credentials')
    nav('memory')
    expect(el('chatSend')).to_be_enabled()
    el('chatMessage').fill('private-unsaved')
    el('chatSend').click()
    expect(el('chatTranscript')).to_contain_text('开始')
    assert not (data/'memory.json').exists()
    el('memoryToggle').click()
    el('memoryProject').fill('独立项目')
    el('memoryPreferences').fill('只用中文')
    el('memoryRemember').check()
    el('memorySave').click()
    expect(el('memoryStatus')).to_contain_text('Saved')
    assert 'private-unsaved' not in (data/'memory.json').read_text()
    el('memoryToggle').click()
    el('chatMessage').fill('remember this')
    el('chatSend').click()
    expect(el('chatSend')).to_be_enabled()
    assert json.loads(native.calls[-1][-1]['messages'][0]['content'])['document'] == ''
    assert len(post('memory/get')['turns']) == 1
    assert 'private-unsaved' not in (data/'memory.json').read_text()
    el('chatContext').check()
    el('chatMessage').fill('include notes')
    el('chatSend').click()
    expect(el('chatSend')).to_be_enabled()
    body = json.loads(native.calls[-1][-1]['messages'][0]['content'])
    context = json.loads(body['document'])
    assert context['project'] == '独立项目' and context['preferences'] == '只用中文' and len(context['turns']) == 2
    expect(el('chatContext')).not_to_be_checked()
    assert native.KEY not in (data/'memory.json').read_text()
    print('PASS storage opt-in excludes earlier chat, separate single-use context consent, UTF-8 notes and approved history')
    mobile('memory')
    expect(m('chatTranscript')).to_contain_text('include notes')
    expect(m('chatTranscript')).not_to_contain_text('private-unsaved')
    m('memoryToggle').click()
    el('memoryToggle').click()
    m('memoryProject').fill('项目二')
    m('memorySave').click()
    expect(m('memoryStatus')).to_contain_text('已保存')
    el('memoryProject').fill('stale')
    el('memorySave').click()
    expect(el('memoryStatus')).to_contain_text('another device')
    el('memoryReload').click()
    expect(el('memoryProject')).to_have_value('项目二')
    el('memoryClear').click()
    el('memoryCancel').click()
    assert post('memory/get')['project'] == '项目二'
    el('memoryClear').click()
    el('memoryConfirm').click()
    expect(el('memoryProject')).to_have_value('')
    assert post('memory/get')['turns'] == []
    assert phone.evaluate('document.documentElement.scrollWidth <= innerWidth')
    print('PASS independent mobile reader, stale notebook conflict, cancellation, explicit erase and 390px layout')
    for provider,model in [('OpenAI / Codex','codex-device'),('Claude','fixture-model'),('Grok','fixture-model')]:
        post('/api/edit',dict(provider=provider,model=model,instruction='question',content='{}',mode='chat',key=native.KEY))
        path, body = native.calls[-1][-2:]
        assert 'Answer the current question' in str(body)
        if 'codex' in model:
            assert path.endswith('/responses') and body['store'] is False
    print('PASS independent chat via Responses, Anthropic Messages and Chat Completions wire formats')
    spec = '---\nname: user-titles\ndescription: Translation\n---\nTranslate menu titles only.\n'
    preview = post('skills/preview',dict(text=spec))
    post('skills/apply',dict(preview,approved=True))
    pc.evaluate('AgentSkills.refresh()')
    nav('assistant')
    target = data/'workspace/配置.txt'
    target.write_text('title=Play')
    nav('memory')
    el('memoryToggle').click()
    def attach():
        el('chatFiles').click()
        pc.locator('.chat-file-row').filter(has_text=target.name).click()
        el('chatFileSkill').select_option('user-titles')
    attach()
    el('chatSend').click()
    expect(el('chatTranscript')).to_contain_text('开始')
    assert target.read_text() == 'title=Play'
    assert 'Translate menu titles only.' in native.calls[-1][-1]['system']
    attach()
    row = next(item for item in post('skills/list')['skills'] if item['id']=='user-titles')
    post('skills/toggle',dict(id=row['id'],revision=row['revision'],enabled=False,approved=True))
    before = len(native.calls)
    el('chatSend').click()
    expect(el('chatStatus')).to_contain_text('Skill unavailable')
    post('/api/edit',dict(provider='Claude',model='fixture-model',skill='user-titles',content='msg'),400)
    assert len(native.calls) == before
    print('PASS real skill installation to selector and native provider prompt, disabling blocks a stale browser and direct API')
    mobile('settings')
    expect(m('policySave')).to_be_hidden()
    expect(m('policyScope')).to_have_count(0)
    expect(m('policyReadOnly')).to_be_disabled()
    nav('settings')
    el('policyReadOnly').check()
    el('policyAI').uncheck()
    el('policySave').click()
    expect(el('policyState')).to_contain_text('Model requests disabled')
    nav('models')
    el('testModel').click()
    expect(el('providerHealth')).to_contain_text('policy')
    assert len(native.calls) == before
    nav('settings')
    el('policyGrant').click()
    expect(el('policyState')).to_contain_text('One left')
    nav('memory')
    expect(el('chatFiles')).to_be_disabled()
    args = dict(scope='workspace',path=target.name)
    doc = post('read',args)
    post('write',dict(args,approved=True,revision=doc['revision'],text='title=Updated'))
    assert target.read_text() == 'title=Updated'
    assert not post('policy/get',origin=lan)['writable']
    nav('settings')
    el('policyAI').check()
    el('policyAccess').select_option('session')
    el('policySave').click()
    expect(el('policyState')).not_to_contain_text('Model requests disabled')
    el('policyGrant').click()
    expect(el('policyRevoke')).to_be_visible()
    el('policyRevoke').click()
    expect(el('policyState')).to_contain_text('Read-only')
    print('PASS console-only permission controls, AI denial before provider, one-shot file edit, temporary grant and revoke')
    nav('models')
    for vendor in ('Cursor','豆包工作'):
        expect(el('provider').locator(f'option[value="{vendor}"]')).to_have_count(0)
    assert len(native.calls) == before and not errors, errors
    print('PASS no manual providers or unrequested traffic, no browser errors')
    # Existing backend restrictions must survive a save in the simplified form.
    state = post('policy/get')
    post('policy/set',dict(scope='workspace',directory='save',agentAccess='ask',
         readOnly=False,allowAI=True,access='once',approved=True,revision=state['revision']))
    nav('settings')
    el('policyRefresh').click()
    expect(el('policyState')).to_contain_text('workspace/save')
    expect(el('policyDirectory')).to_have_count(0)
    el('policyReadOnly').check()
    with pc.expect_response('**/api/console/policy/set') as saved:
        el('policySave').click()
    assert saved.value.ok
    policy = post('policy/get')
    assert policy['scope']=='workspace' and policy['directory']=='save' and policy['readOnly']
    print('PASS hidden directory and scope survive settings changes without widening permissions')
    for p in pages:
        p.close()


if __name__ == '__main__':
    native.Provider.models = ['fixture-model','busy','claude-bad-part']
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        data = tmp/'data'
        cert,key = tmp/'fixture.pem', tmp/'fixture.key'
        san = ','.join('DNS:'+h for h in sorted(native.HOSTS))
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=fixture','-addext','subjectAltName='+san,
                        '-keyout',key,'-out',cert],check=True,capture_output=True)
        with ThreadingHTTPServer(('127.0.0.1',0),native.Proxy) as proxy:
            native.PROXY = proxy
            proxy.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            proxy.tls.load_cert_chain(cert,key)
            threading.Thread(target=proxy.serve_forever,daemon=True).start()
            proc = native.start(tmp,data,cert)
            try:
                lan = wait_for_lan(proc,'ready')['lanUrl']
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),
                                                 args=['--no-proxy-server'])
                    exercise(browser,data,lan)
                    browser.close()
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                proxy.shutdown()
