"""Exercise the PS5 file-service branch on an isolated host directory.

No listeners or devices. The fixture intercepts mount metadata, permission
and sync failures. Reads, writes, backups, policy checks and renames are real.
Run after make host on Linux with /proc. Optionally pass --fan-source
with main.c from owendswang/ps5-fan-control at the pinned commit below.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OLD = "show_status=0\r\ninterval=7\r\n"
NEW = "show_status=1\r\ninterval=7\r\n"

DRIVER = r"""
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <unistd.h>
static const char *volume, *failure;
static unsigned changes, syncs, backups, history;
static int inject(const char *mode) { return !strcmp(failure,mode); }

/* Start all production absolute directory walks at the fixture directory. */
static int local_root(const char *path, int flags) {
  assert(!strcmp(path, "/"));
  return open(".",flags);
}
static int is_at(int fd, const char *where) {
  char link[64], path[4096];
  snprintf(link,sizeof(link),"/proc/self/fd/%d",fd);
  ssize_t n = readlink(link,path,sizeof(path)-1);
  assert(n>0 && n<(ssize_t)sizeof(path)-1);
  path[n]=0;
  return strstr(path,where)!=NULL;
}
struct fixture_statfs {
  char f_fstypename[32];
  int64_t f_bavail;
  uint64_t f_bsize, f_blocks;
};
static int volume_info(int fd, struct fixture_statfs *fs) {
  assert(fd>=0);
  if(!strcmp(volume,"unavailable")) { errno=EIO; return -1; }
  *fs=(struct fixture_statfs){ .f_bavail=inject("reserved") ? -9 : inject("over") ? 99 : 16,
    .f_bsize=inject("unknown-size") ? 0 : 1024, .f_blocks=64 };
  snprintf(fs->f_fstypename,sizeof(fs->f_fstypename),"%s",volume);
  return 0;
}
static int metadata(int fd, struct stat *st) {
  if(fstat(fd,st)) return -1;
  if(is_at(fd,"/.agent-") && is_at(fd,"/mnt/usb")) {
    if(inject("uid")) st->st_uid++;
    if(inject("gid")) st->st_gid++;
    if(inject("device")) st->st_dev++;
    if(inject("mode")) st->st_mode^=0040;
  }
  return 0;
}
static int owner(int fd, uid_t uid, gid_t gid) {
  (void)fd; (void)uid; (void)gid;
  assert(inject("uid") || inject("gid"));
  return 0;
}
static int permissions(int fd, mode_t mode) {
  int deny;
  if(is_at(fd,"/backups/")) { backups++; assert(mode==0600); deny=inject("backups"); }
  else if(is_at(fd,"/history/")) { history++; assert(mode==0600); deny=inject("history"); }
  else { changes++; deny=!inject("normal"); }
  if(deny) { errno=ENOTSUP; return -1; }
  return fchmod(fd,mode);
}
static int sync_file(int fd) {
  if(is_at(fd,"/mnt/usb")) {
    syncs++;
    if(inject("sync")) { errno=EIO; return -1; }
    if(inject("switch")) {
      FILE *fp=fopen("mnt/usb0/fan_control.ini","wx");
      assert(fp && fputs("show_status=0\n",fp)>=0 && !fclose(fp));
    }
  }
  return fsync(fd);
}
#define __PROSPERO__ 1
#define open local_root
#define fstat metadata
#define statfs fixture_statfs
#define fstatfs volume_info
#define fchmod permissions
#define fchown owner
#define fsync sync_file
#include "console.c"
const char *agent_data_dir(void) { return AGENT_DATA_DIR; }
void console_telemetry(cJSON *out) { (void)out; }
int main(int argc, char **argv) {
  assert(argc==5);
  volume=argv[1]; failure=argv[2];
  cJSON *in=agent_parse_object(argv[4],strlen(argv[4])), *out=NULL;
  assert(in);
  int code=console_request(argv[3],in,argv[4],strlen(argv[4]),&out);
  printf("%d %u %u %u %u\n",code,changes,syncs,backups,history);
  char *body=cJSON_PrintUnformatted(out);
  assert(body);
  puts(body);
  free(body);
  cJSON_Delete(out);
  cJSON_Delete(in);
  return 0;
}
"""


def revision(text):
    return hashlib.sha256(text.encode()).hexdigest()


def exercise(directory):
    driver = directory/"driver.c"
    driver.write_text(DRIVER)
    binary = directory/"usb"
    subprocess.run([os.getenv("HOST_CC","cc"),"-std=gnu11","-D_GNU_SOURCE","-Wall","-Wextra","-Werror",
                    "-Isrc","-I.deps/src/cJSON","-I.deps/host/include",driver,"src/history.c",
                    "src/policies.c",".deps/src/cJSON/cJSON.c","-L.deps/host/lib","-lmbedcrypto",
                    "-lpthread","-lm","-o",binary], cwd=ROOT, check=True)

    def request(root, fs, fail, action, expected, **body):
        raw = subprocess.check_output([binary,fs,fail,action,json.dumps(body)],cwd=root,text=True)
        first, result = raw.split('\n',1)
        code, changes, syncs, backups, history = map(int,first.split())
        assert code == expected, (fs,fail,action,code,expected,result)
        assert not list(root.rglob(".agent-*"))
        return json.loads(result), changes, syncs, backups, history

    def case(fs='exfat', fail='denied', expected=200, slot=7, scope='fan', proposal=NEW):
        root = Path(tempfile.mkdtemp(dir=directory))
        project = root/"data/homebrew/ps5-ai-agent"
        (project/"workspace").mkdir(parents=True)
        (root/"mnt/usb0").mkdir(parents=True)
        if scope == 'fan':
            name = f"/mnt/usb{slot}/fan_control.ini" if slot is not None else "/data/fan_control.ini"
            path = root/name[1:]
        elif scope == 'workspace':
            name = 'fan_control.ini'
            path = project/'workspace'/name
        else:
            name = 'Demo/fan_control.ini'
            path = root/'data/homebrew'/name
            (project/'console-files.txt').write_text(name+'\n')
            (project/'console-files.txt').chmod(0o600)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(OLD.encode())
        path.chmod(0o600)
        target = dict(scope=scope,path=name,approved=True)
        row, changes, syncs, backups, history = request(root,fs,fail,'write',expected,
            **target,revision=revision(OLD),text=proposal)
        assert path.read_bytes() == (proposal if expected==200 else OLD).encode()
        if expected==200:
            assert row['text']==proposal and row['backup']['text']==OLD
            assert backups==1 and history==1 and (path.stat().st_mode & 0o777)==0o600
            if fail == 'history':
                assert row['auditUnavailable']
                request(root,fs,fail,'restore',503,**target,revision=revision(proposal),
                        backupRevision=revision(OLD))
                assert path.read_bytes()==proposal.encode()
                return changes, syncs, backups, history
            restored, c, s, b, h = request(root,fs,fail,'restore',200,**target,
                revision=revision(proposal),backupRevision=revision(OLD))
            assert restored['text']==OLD and (c,s,b,h)==(changes,syncs,1,2)
            assert path.read_bytes()==OLD.encode()
        return changes, syncs, backups, history

    volumes = ('exfat','exfatfs','msdosfs','fat','vfat')
    for slot in range(8):
        assert case(volumes[slot%5],slot=slot)==(0,1,1,1)
    print('PASS USB 0-7 on five simulated FAT type names skip only redundant chmod, sync, back up and restore')
    for fs in ['bfs','nullfs','exfat-new','unavailable']:
        assert case(fs,'normal')[:2]==(1,1)
        assert case(fs,'denied',500)[:2]==(1,0)
    for mismatch in ['uid','gid','mode','device']:
        assert case(fail=mismatch,expected=500)[:2]==(1,0)
    print('PASS unrecognized or unavailable filesystem and changed ownership, mode or device retain strict chmod')
    for scope in ['workspace','app','fan']:
        assert case(scope=scope,slot=None,expected=500)[:2]==(1,0)
    assert case(fail='backups',expected=503)[:3]==(0,1,1)
    assert case(fail='history')==(0,1,1,1)
    assert case(fail='sync',expected=500)[:3]==(0,1,0)
    assert case(fail='switch',expected=409)[:3]==(0,1,1)
    assert case(slot=8,expected=409)==(0,0,0,0)
    print('PASS local fan config, workspace and app targets remain strict, backup, sync and active mount failures stop writes')
    assert case(proposal=' \tshow_status \t= 1\r\ninterval = 9\r\n')[:2]==(0,1)
    for malformed in ['\vshow_status=1','interval=8\f','enable\f=1']:
        assert case(expected=422,proposal=malformed)[:3]==(0,0,0)
    print('PASS ps5-fan-control whitespace rules preserve CRLF and reject vertical tabs and form feeds')
    for mode, expected in [('normal',16384),('reserved',0),('over',None),('unknown-size',None)]:
        row,*_ = request(directory,'bfs',mode,'inventory',200)
        assert row['availableBytes']==expected
    assert request(directory,'unavailable','normal','inventory',200)[0]['availableBytes'] is None
    print('PASS signed negative available blocks clamp to zero, invalid or unavailable volume measurements return null')


def compare_parser(directory, source):
    # https://github.com/owendswang/ps5-fan-control/blob/9879f4971897933f2097ea66ca083ff5db6377d6/main.c
    content = source.read_bytes()
    if hashlib.sha256(content).hexdigest() != '59da10ec816ded6bf7e9591471c93af0eb9f42af9e33af137a723d84985d5225':
        raise SystemExit("Unexpected ps5-fan-control source. Use commit 9879f4971897933f2097ea66ca083ff5db6377d6.")
    # Extract only definitions and the parser. Redirect its input to a memory
    # buffer. No device access, daemon loop, or upstream binaries are needed.
    lines = content.decode().splitlines(keepends=True)
    parser = ''.join(lines[20:26] + lines[28:31] + lines[37:61] + lines[136:359])
    driver = directory/"compare.c"
    driver.write_text(r"""
#include <assert.h>
#include <stdbool.h>
#include <limits.h>
#define trim agent_trim
#include "console.c"
#undef trim
#define fopen(input, mode) fmemopen((void *)(input),strlen(input),mode)
""" + parser + r"""
#undef fopen
int main(void) {
  int accepted=0, rejected=0;
  char input[256];
  for(int unit=0;unit<2;unit++) {
    int lo=unit ? 86 : 30, hi=unit ? 194 : 90;
    for(int temp=-1;temp<=200;temp++) for(int xmb=-1;xmb<=200;xmb++) {
      snprintf(input,sizeof(input),"; case\r\n [Options] \r\ntarget_temperature=%d\r\n"
        "xmb_target_temperature=%d\r\nuse_fahrenheit=%d\r\n\tshow_status\t = 1\r\nenable=0\r\ninterval=3600\r\n",
        temp,xmb,unit);
      int valid=fan_config_valid(input);
      assert(valid==(temp>=lo && temp<=hi && (!xmb || (xmb>=lo && xmb<=hi))));
      fan_config_t app;
      assert(read_config_from_path(input,&app)==CONFIG_VALID);
      if(valid) {
        assert(!app.defaults_used && app.threshold_raw==temp && app.xmb_threshold_raw==xmb);
        assert(app.use_fahrenheit==unit && app.show_status && !app.enable && app.interval==3600);
        accepted++;
      } else {
        assert(app.defaults_used);
        rejected++;
      }
    }
  }
  printf("PASS pinned upstream fan parser, %d approved matches, %d rejected here and defaulted upstream\n",
         accepted,rejected);
}
""")
    binary = directory/"compare"
    subprocess.run([os.getenv("HOST_CC","cc"),"-std=gnu11","-D_GNU_SOURCE","-Wall","-Wextra","-Werror",
                    "-ffunction-sections","-Wl,--gc-sections","-Isrc","-I.deps/src/cJSON","-I.deps/host/include",
                    driver,"-o",binary], cwd=ROOT, check=True)
    subprocess.run([binary],check=True,cwd=directory)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--fan-source', type=Path)
    options = args.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
        if options.fan_source:
            compare_parser(Path(tmp),options.fan_source)
