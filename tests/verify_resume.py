"""Linux host simulation of wake recovery and PS5 entropy source selection.

Run python3 tests/verify_resume.py after make host. Uses /proc, OpenSSL, a
private local IPv4 interface, and TCP 3010. No external network requests.
"""
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from verify_direct_lan import ROOT, LOCAL, PORT, host, local_interfaces, request, wait_for_lan
from verify_policies import post


def listeners(proc):
    """Match kernel TCP listeners to this process. A 200 alone may come from a stale listener."""
    base = Path('/proc')/str(proc.pid)
    sockets = set()
    for link in (base/'fd').iterdir():
        try:
            sockets.add(os.readlink(link))
        except FileNotFoundError:
            pass
    return {row[9] for line in (base/'net/tcp').read_text().splitlines()[1:]
            if (row := line.split())[3] == '0A' and int(row[1].split(':')[1], 16) == PORT
            and 'socket:['+row[9]+']' in sockets}


def wait_rebound(proc, previous, status):
    deadline = time.monotonic()+12
    while time.monotonic() < deadline:
        assert proc.poll() is None
        current = listeners(proc)
        if len(current) == len(previous) and current.isdisjoint(previous):
            info = wait_for_lan(proc, status['lan'])
            assert all(info[key] == status[key] for key in ['version','local','lanMode','lanUrl','shortcut'])
            assert request(LOCAL,'/')[0] == 200
            return
        time.sleep(.05)
    raise AssertionError(('stale TCP listeners', previous, listeners(proc)))


def grant():
    state = post('policy/get')
    if not state['readOnly']:
        state = post('policy/set', dict(scope='workspace',directory='',allowAI=False,access='session',
                                        approved=True,revision=state['revision'],readOnly=True))
    assert post('policy/grant',dict(approved=True,revision=state['revision']))['writable']


def resume(proc, status, data):
    path = data/'workspace/resume.ini'
    path.parent.mkdir(exist_ok=True)
    path.write_text('original')
    old = listeners(proc)
    assert len(old) == (2 if status['lan']=='ready' else 1),old
    grant()
    proc.send_signal(signal.SIGSTOP)
    try:
        assert os.WIFSTOPPED(os.waitpid(proc.pid,os.WUNTRACED)[1])
    finally:
        proc.send_signal(signal.SIGCONT)
    wait_rebound(proc, old, status)
    policy = post('policy/get')
    assert not policy['writable'] and policy['grantSeconds'] == 0 and not policy['allowAI']
    target = dict(scope='workspace',path=path.name)
    post('write',dict(target,revision=post('read',target)['revision'],text='new',approved=True),403)
    assert path.read_text() == 'original'


def direct(data, addresses):
    with host(data) as proc:
        status = wait_for_lan(proc,'ready')
        ip = urlsplit(status['lanUrl']).hostname
        assert ip in addresses
        assert request(ip,'/')[0] == 200
        for _ in range(3):
            resume(proc, status, data)
            assert request(ip,'/')[0] == 200
            assert request(ip,'/',headers={'Host':'example.invalid'})[0] == 403
        assert (data/'startup.log').read_text().count('Refreshing listeners after SIGCONT') == 3
        print('PASS three real STOP/CONT cycles reopen loopback and same-IP LAN, clear temporary grants and retain Host checks')


def disabled(data):
    (data/'lan').mkdir(parents=True)
    (data/'lan/disabled').touch()
    with host(data) as proc:
        status = wait_for_lan(proc,'disabled')
        assert not status['lanUrl']
        resume(proc, status, data)
        print('PASS SIGCONT with LAN disabled refreshes only loopback and preserves local-only mode')


def paired(data, ip):
    subprocess.run([ROOT/'scripts/pair-lan.sh',ip,data],input=b'fixture-only\nfixture-only\n',
                   start_new_session=True,capture_output=True,check=True)
    pem = data/'browser/client.pem'
    subprocess.run(['openssl','pkcs12','-in',data/'browser/client.p12','-nodes','-out',pem,
                    '-passin','pass:fixture-only'],check=True,capture_output=True)
    ctx = ssl.create_default_context(cafile=str(data/'browser/server-ca.pem'))
    with host(data) as proc:
        status = wait_for_lan(proc,'ready')
        assert status['lanMode']=='paired' and status['lanUrl']==f'https://{ip}:{PORT}'
        resume(proc, status, data)
        bad = http.client.HTTPSConnection(ip,PORT,timeout=4,context=ctx)
        try:
            bad.request('GET','/')
            bad.getresponse()
        except (ssl.SSLError,ConnectionError,http.client.RemoteDisconnected):
            pass
        else:
            raise AssertionError('accepted a client without its certificate')
        finally:
            bad.close()
        ctx.load_cert_chain(pem)
        good = http.client.HTTPSConnection(ip,PORT,timeout=4,context=ctx)
        try:
            good.request('GET','/api/status')
            res = good.getresponse()
            assert res.status==200 and json.load(res)['lanMode']=='paired'
        finally:
            good.close()
        print('PASS SIGCONT reopens paired TLS on the certified IP, rejects unpaired and accepts paired client')
    (data/'lan/server-key.pem').chmod(0o644)
    with host(data) as proc:
        status = wait_for_lan(proc,'key_permissions')
        assert not status['lanUrl']
        resume(proc, status, data)
        print('PASS invalid paired credentials stay unavailable after SIGCONT without opening plain LAN')


# Inject a wall-clock step in the supervisor loop only. The desktop OS clock
# and the monotonic timers of MHD, grants and sockets remain real.
CLOCK = r'''
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdlib.h>

static int gap;
time_t simulated_time(time_t *out) {
  time_t value = time(NULL) + gap;
  if(out) *out = value;
  return value;
}

unsigned simulated_sleep(unsigned seconds) {
  if(seconds != 5) return sleep(seconds);
  const char *marker = getenv("TEST_CLOCK_JUMP");
  if(!gap && marker && !access(marker,F_OK)) gap = 900;
  usleep(70000);
  return 0;
}
'''


def clock_gap(work):
    cc = os.environ.get('HOST_CC','cc')
    main = work/'main.o'
    source = work/'clock.c'
    source.write_text(CLOCK)
    subprocess.run([cc,'-Wall','-Wextra','-Werror','-std=gnu11','-D_GNU_SOURCE','-Isrc','-I.deps/src/cJSON',
                    '-I.deps/host/include','-Dtime=simulated_time','-Dsleep=simulated_sleep',
                    '-DVERSION_TAG="'+(ROOT/'VERSION').read_text().strip()+'"','-c','src/main.c','-o',main],
                   cwd=ROOT,check=True)
    objects = sorted((ROOT/'.build/host').rglob('*.o'))
    objects.remove(ROOT/'.build/host/src/main.o')
    binary = work/'clock-host'
    subprocess.run([cc,'-Wall','-Wextra','-Werror',source,main,*objects,'-L.deps/host/lib',
                    '-lmicrohttpd','-lmbedtls','-lmbedx509','-lmbedcrypto','-lpthread','-o',binary],
                   cwd=ROOT,check=True)
    jump = work/'jump'
    data = work/'clock-test'
    with subprocess.Popen([binary],env=dict(os.environ,PS5_AI_AGENT_DATA_DIR=str(data),TEST_CLOCK_JUMP=str(jump)),
                          stdout=subprocess.DEVNULL) as proc:
        try:
            status = wait_for_lan(proc,'ready')
            old = listeners(proc)
            assert len(old)==2
            grant()
            jump.touch()
            wait_rebound(proc,old,status)
            assert not post('policy/get')['writable']
            assert 'Refreshing listeners after clock gap' in (data/'startup.log').read_text()
            print('PASS simulated 15-minute clock step without SIGCONT refreshes real listeners and expires a temporary grant')
        finally:
            proc.terminate()


# Compile the PS5 conditional branch against test interfaces. The SDK ELF
# check separately verifies that the native build can resolve its imports.
ENTROPY = r'''
#include <assert.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/sysctl.h>
#include "mbedtls/entropy.h"
int mbedtls_hardware_poll(void *,unsigned char *,size_t,size_t *);
static int mode, calls, opens, reads;
int fake_sysctl(int *mib,unsigned int count,void *buf,size_t *n,void *arg,size_t size) {
  assert(count==2 && mib[0]==CTL_KERN && mib[1]==KERN_ARND && !arg && !size);
  if(++calls==1) { errno=EINTR; return -1; }
  if(mode==1) { *n=0; return 0; }
  if(mode>=2) { errno=ENOSYS; return -1; }
  if(*n>4) *n=4;
  memset(buf,42,*n);
  return 0;
}
int fake_open(const char *path,int flags,...) {
  assert(!strcmp(path,"/dev/random") && flags==O_RDONLY);
  if(++opens==1) { errno=EINTR; return -1; }
  if(mode==2) { errno=ENOENT; return -1; }
  return 7;
}
ssize_t fake_read(int fd,void *buf,size_t n) {
  assert(fd==7);
  if(++reads==1) { errno=EINTR; return -1; }
  if(mode==3 && reads==3) return 0;
  if(n>5) n=5;
  memset(buf,55,n);
  return n;
}
int fake_close(int fd) { assert(fd==7); return 0; }
int main(void) {
  for(mode=0;mode<4;mode++) {
    calls=opens=reads=0;
    unsigned char out[32]={0};
    size_t len=777;
    int result=mbedtls_hardware_poll(NULL,out,sizeof(out),&len);
    if(mode<2) {
      assert(!result && len==sizeof(out));
      for(size_t i=0;i<len;i++) assert(out[i]==(mode ? 55 : 42));
      assert(mode ? opens==2 : !opens);
    } else assert(result==MBEDTLS_ERR_ENTROPY_SOURCE_FAILED && !len);
  }
}
'''


def entropy(work):
    (work/'sys').mkdir()
    (work/'sys/sysctl.h').write_text('#include <stddef.h>\n#define CTL_KERN 1\n#define KERN_ARND 37\n'
                                    'int fake_sysctl(int*,unsigned int,void*,size_t*,void*,size_t);\n')
    source = work/'entropy.c'
    source.write_text(ENTROPY)
    binary = work/'entropy-test'
    cc = os.environ.get('HOST_CC','cc')
    subprocess.run([cc,'-std=gnu11','-Wall','-Wextra','-Werror','-D__PROSPERO__','-I'+str(work),
                    '-I.deps/host/include','-Dopen=fake_open','-Dread=fake_read','-Dclose=fake_close',
                    '-Dsysctl=fake_sysctl','src/entropy.c',source,'-o',binary],cwd=ROOT,check=True)
    subprocess.run([binary],check=True)
    print('PASS PS5 entropy branch accepts short kernel reads and /dev/random fallback, rejects missing or incomplete sources')


if __name__ == '__main__':
    addresses = [str(item.ip) for item in local_interfaces()]
    if not addresses or not __debug__:
        raise SystemExit('Tests require assertions and at least one private IPv4 address')
    with tempfile.TemporaryDirectory() as t:
        workspace = Path(t)
        entropy(workspace)
        direct(workspace/'direct',addresses)
        disabled(workspace/'disabled')
        paired(workspace/'paired',addresses[0])
        clock_gap(workspace)
