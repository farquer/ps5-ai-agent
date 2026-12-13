"""Accelerate the main loop. Both HTTP listeners and all rebinds are real."""
from pathlib import Path
import os
import subprocess
import tempfile
import time
from urllib.parse import urlparse

from verify_direct_lan import ROOT, request, wait_for_lan
from verify_resume import listeners

FIXTURE = r"""
#include <sys/socket.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <stdlib.h>
#include <fcntl.h>
unsigned __wrap_sleep(unsigned seconds) {
  usleep(seconds == 5 ? 60000 : 5000);
  return 0;
}
int __real_getsockopt(int,int,int,void *,socklen_t *);
ssize_t __real_send(int,const void *,size_t,int);
int __wrap_getsockopt(int fd,int level,int option,void *value,socklen_t *len) {
  int result = __real_getsockopt(fd,level,option,value,len);
  if(!result && level == SOL_SOCKET && option == SO_ACCEPTCONN) {
    if(!access("lost",F_OK) || !unlink("transient")) *(int *)value = 0;
  }
  return result;
}
ssize_t __wrap_send(int fd,const void *data,size_t n,int flags) {
  const char *prefix = "GET /api/status HTTP/1.0";
  if(n >= strlen(prefix) && !memcmp(data,prefix,strlen(prefix))) {
    if(!access("stall",F_OK)) { errno = EPIPE; return -1; }
    close(open("alive",O_CREAT | O_WRONLY,0600));
  }
  return __real_send(fd,data,n,flags);
}
"""

def wait(proc, predicate):
    deadline = time.monotonic()+6
    while time.monotonic() < deadline:
        assert proc.poll() is None
        if predicate():
            return
        time.sleep(.025)
    raise AssertionError("health check timed out")


def main():
    with tempfile.TemporaryDirectory() as t:
        work = Path(t)
        binary = work/'watch'
        source = work/'watch.c'
        source.write_text(FIXTURE)
        objects = sorted((ROOT/'.build/host').rglob('*.o'))
        subprocess.run([os.environ.get('HOST_CC','cc'),'-Wall','-Wextra','-Werror',source,*objects,
                        '-Wl,--wrap=getsockopt','-Wl,--wrap=sleep','-Wl,--wrap=send',
                        '-L.deps/host/lib','-lmicrohttpd','-lmbedtls','-lmbedx509','-lmbedcrypto',
                        '-lpthread','-o',binary],cwd=ROOT,check=True)
        data = work/'state'
        log = data/'startup.log'
        env = dict(os.environ,PS5_AI_AGENT_DATA_DIR=str(data))
        proc = subprocess.Popen([binary],cwd=work,env=env,stdout=subprocess.DEVNULL)
        try:
            info = wait_for_lan(proc,'ready')
            ip = urlparse(info['lanUrl']).hostname
            wait(proc,lambda:(work/'alive').exists())
            old = listeners(proc)
            assert len(old) == 2
            (work/'transient').touch()
            wait(proc,lambda:not (work/'transient').exists())
            time.sleep(.25)
            assert listeners(proc) == old
            print("PASS one transient socket check failure leaves both listeners running")
            (work/'lost').touch()
            wait(proc,lambda:len(listeners(proc)) == 2 and old.isdisjoint(listeners(proc)))
            (work/'lost').unlink()
            assert request(ip,'/')[0] == 200 and request('127.0.0.1','/api/status')[0] == 200
            assert 'LAN socket no longer listening' in log.read_text()
            print("PASS simultaneous LAN and loopback listen-state failures rebind both on 3010 in same process")
            (work/'alive').unlink()
            wait(proc,lambda:(work/'alive').exists())
            time.sleep(.1)
            old = listeners(proc)
            (work/'stall').touch()
            wait(proc,lambda:len(listeners(proc)) == 2 and len(old & listeners(proc)) == 1)
            (work/'stall').unlink()
            assert request(ip,'/api/status')[0] == request('127.0.0.1','/')[0] == 200
            assert log.read_text().count('Local HTTP health checks failed') == 2
            print("PASS three failed HTTP probes recover loopback without restarting LAN")
        finally:
            proc.terminate()
            proc.wait(timeout=5)
        previous = log.read_bytes()
        proc = subprocess.Popen([binary],cwd=work,env=env,stdout=subprocess.DEVNULL)
        try:
            wait_for_lan(proc,'ready')
            assert (data/'startup.previous.log').read_bytes() == previous
            print("PASS restart preserves preceding service log")
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == '__main__':
    main()
