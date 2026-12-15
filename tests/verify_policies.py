"""Native loopback + real same-subnet HTTP service. No cloud credentials or internet."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import stat
import tempfile
from urllib.parse import urlparse

from verify_direct_lan import host, wait_for_lan
from verify_native import ORIGIN


def post(action, data=None, code=200, origin=ORIGIN, raw=None):
    conn = HTTPConnection(urlparse(origin).netloc, timeout=6)
    try:
        path = action if action.startswith('/') else '/api/console/' + action
        conn.request('POST', path, raw if raw is not None else json.dumps(data or {}).encode(),
                     {'Origin': origin, 'Content-Type': 'application/json'})
        r = conn.getresponse()
        body = r.read()
        if code is None:
            return r.status
        assert r.status == code, (action, code, r.status, body[:160])
        if r.status == 200:
            assert 'no-store' in r.getheader('Cache-Control', ''), action
            return json.loads(body)
    finally:
        conn.close()


def exercise(data):
    ws = data/'workspace'
    for name in ['档案', '档案2', '备份']:
        (ws/name).mkdir(parents=True)
        (ws/name/'测试.txt').write_text('start')
    target = dict(scope='workspace', path='档案/测试.txt')
    with host(data) as proc:
        status = wait_for_lan(proc, 'ready')
        lan = status['lanUrl']
        first = post('policy/get')
        assert first == dict(local=True, revision=0, agentAccess="ask", allowAI=True, readOnly=False, access='once',
                             scope='all', directory='', grantSeconds=0, writable=True)
        assert not post('policy/get', origin=lan)['local']
        assert post('read', target, origin=lan)['text'] == 'start'
        cfg = dict(approved=True, scope='workspace', directory='档案', readOnly=True, allowAI=False,
                   access='session', revision=0)
        for a in ['policy/set','policy/grant','policy/revoke','diag/repair','skills/toggle']:
            post(a, cfg, 403, origin=lan)
        for a in ['policy/set','policy/grant','policy/revoke']:
            post(a, dict(cfg, approved=False), 403)
            post(a, dict(cfg, revision=1), 409)
        print('PASS direct HTTP access, loopback-only administration, stale approval and missing consent')
        for invalid in ['.', './a', 'a/', 'a//b', '../', 'a/../b', '/data', '.secret', 'a/.env',
                        'a\\b', 'a\nb', 'a\0b', '字'*90, 0, False]:
            post('policy/set', dict(cfg, directory=invalid), 400)
        for bad in [dict(scope='all'), dict(scope='fan'), dict(scope='usb'), dict(access='always'),
                    dict(allowAI='true'), dict(readOnly=0), dict(readOnly=None)]:
            post('policy/set', dict(cfg, **bad), 400)
        for raw in [b'{} {}',b'{"a":0,"a":1}',b'{"key":0,"KEY":1}',b'{"a":"\\u0000"}',
                    b'{"a":"\x00"}',b'{"a":"\xfe"}',b'{"a":"\n"}',b'{"a":'+b'['*60+b']'*60+b'}']:
            post('memory/get',code=400,raw=raw)
        post('memory/get',raw=br'{"literal":"\\u0000"}')
        print('PASS path limits, noncanonical folders, invalid types, duplicate fields, NUL, UTF-8, nesting and trailing input')
        one = post('policy/set', cfg)
        post('policy/set', cfg, 409)
        assert one['revision'] == 1 and not one['writable']
        assert [f['path'] for f in post('inventory', origin=lan)['files']] == [target['path']]
        post('read', dict(target,path='档案2/测试.txt'),403,lan)
        post('sample', {'approved':True},404,lan)
        for action in ['edit','models']:
            post('/api/'+action,dict(provider='Claude',instruction='hi',mode='chat',model='test'),403,lan)
        print('PASS UTF-8 directory boundary, excluded sibling, removed endpoint and provider policy on real LAN')
        grant = dict(approved=True, revision=1)
        active = post('policy/grant',grant)
        assert active['writable'] and 0 < active['grantSeconds'] <= 1800
        post('policy/grant',grant,409)
        for text in ['A','B']:
            revision = post('read',target,origin=lan)['revision']
            post('write',dict(target,approved=True,revision=revision,text=text),origin=lan)
        stopped = post('policy/revoke',dict(approved=True,revision=active['revision']))
        assert not stopped['writable']
        post('policy/grant',grant,409)
        post('policy/grant',dict(approved=True,revision=stopped['revision']))
        print('PASS repeated LAN edits under a temporary grant, revocation and replay refusal')
        empty = post('memory/get')
        assert empty == dict(revision=0, project='', preferences='', turns=[], remember=False)
        memory = dict(approved=True, project='中文项目', preferences='concise', remember=True,
                      turns=[dict(user='hello',assistant='hello back')], revision=0)
        post('memory/save',dict(memory,approved=False),403)
        for invalid in [dict(project='A'*4097),dict(preferences='你'*700),dict(remember=False),
                        dict(turns=memory['turns']*13),dict(turns=[dict(user='a',assistant='b',key='no')]),
                        dict(project='Bearer fixture'),dict(project='sk-'+'x'*28)]:
            post('memory/save',dict(memory,**invalid),422)
        post('memory/save',dict(memory,turns=[dict(user='a',assistant='b'*16384)]*12),413)
        assert post('memory/get') == empty
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda addr:post('memory/save',memory,None,addr),[ORIGIN,lan]))
        assert sorted(results) == [200,409] and post('memory/get',origin=lan)['turns'] == memory['turns']
        for name in ['policy.json','memory.json']:
            assert stat.S_IMODE((data/name).stat().st_mode) == 0o600
        assert 'grantSeconds' not in (data/'policy.json').read_text()
        print('PASS notebook validation, secret markers, size limits, private modes and two simultaneous edits')
    with host(data) as proc:
        wait_for_lan(proc,'ready')
        restarted = post('policy/get')
        assert not restarted['writable'] and not restarted['allowAI'] and restarted['directory'] == '档案'
        assert post('memory/get')['project'] == '中文项目'
        post('memory/clear',dict(approved=True,revision=0),409)
        cleared = post('memory/clear',dict(approved=True,revision=1))
        assert cleared == dict(empty,revision=2)
        assert 'concise' not in (data/'memory.json').read_text()
        assert (ws/target['path']).read_text() == 'B'
        print('PASS persistence without temporary grants, stale erase denied and successful memory clearing')
    for mode in ['symlink','hardlink','permissions','corrupt']:
        root = data/mode
        root.mkdir()
        for name in ['memory.json','policy.json']:
            path = root/name
            if mode == 'symlink':
                path.symlink_to(data/name)
            elif mode == 'hardlink':
                os.link(data/name,path)
            else:
                path.write_bytes((data/name).read_bytes() if mode == 'permissions' else b'{')
                path.chmod(0o644 if mode == 'permissions' else 0o600)
        with host(root) as proc:
            wait_for_lan(proc,'ready')
            post('memory/get',code=503)
            post('policy/get',code=503)
            for action in ['edit','models']:
                post('/api/'+action,dict(provider='Zhipu GLM'),code=503)
            post('sample',{'approved':True},404)
        for name in ['memory.json','policy.json']:
            (root/name).unlink()
    print('PASS unsafe links, public modes and corrupt state cannot enable writes or expose shared memory')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as t:
        exercise(Path(t))
