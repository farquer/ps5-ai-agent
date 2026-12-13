"""Exercise the PS5-specific installer adapter with SDK-shaped test callbacks.

Only interface and lifecycle checks. All title files are under a temporary
directory, with the real embedded PNG/JSON. No console APIs run here.
"""
import os
from pathlib import Path
import subprocess
import tempfile

from verify_notifications import KERNEL, SYSCTL, ROOT

DRIVER = r'''
#include <assert.h>
#include <dlfcn.h>
#include "agent.h"
#undef LAUNCHER_DIR
#define LAUNCHER_DIR "apps/" LAUNCHER_TITLE_ID
static void *lookup(void *, const char *);
static void *load(const char *, int);
static int unload(void *);
#define dlopen load
#define dlclose unload
#define dlsym lookup
#include "platform.c"

static int source, requests, lookups, initialized, released, active, single, scans;
static int init_error_code, registration_error;
int agent_open_root(void) { return open(".", O_DIRECTORY | O_RDONLY); }
const asset_t *asset_find(const char *name) {
  for(const asset_t *a = assets; a->name; a++) if(!strcmp(name,a->name)) return a;
  return NULL;
}
static int title(const char *id, const char *dir, void *options) {
  assert(active && !strcmp(id,"AIAG03010") && !strcmp(dir,"/user/app/") && !options);
  single++;
  return registration_error;
}
int kernel_dynlib_handle(pid_t pid, const char *name, uint32_t *handle) {
  assert(pid == -1 && !strcmp(name,"libSceAppInstUtil.sprx"));
  requests++;
  *handle = 5;
  return source == 3 ? -1 : 0;
}
intptr_t kernel_dynlib_resolve(pid_t pid, uint32_t handle, const char *nid) {
  assert(pid == -1 && handle == 5 && !strcmp(nid,"Wudg3Xe3heE"));
  return source == 1 ? (intptr_t)title : 0;
}
static int app, ipmi, missing, depth;
int sceAppInstUtilInitialize(void);
int sceAppInstUtilTerminate(void);
int sceAppInstUtilAppInstallAll(void *);
static void *load(const char *name, int flags) {
  assert(flags == (RTLD_NOW | RTLD_LOCAL));
  if(!strcmp(name,"libSceIpmi.sprx")) {
    assert(!depth);
    depth = 1;
    return &ipmi;
  }
  assert(!strcmp(name,"libSceAppInstUtil.sprx") && depth == 1);
  if(missing == 1) return NULL;
  depth = 2;
  return &app;
}
static int unload(void *module) {
  assert(!active && (depth == 2 ? module == &app : depth == 1 && module == &ipmi));
  depth--;
  return 0;
}
static void *lookup(void *module, const char *name) {
  assert(module == &app);
  if(!strcmp(name,"sceAppInstUtilInitialize")) return sceAppInstUtilInitialize;
  if(!strcmp(name,"sceAppInstUtilTerminate")) return missing == 2 ? NULL : sceAppInstUtilTerminate;
  if(!strcmp(name,"sceAppInstUtilAppInstallAll")) return sceAppInstUtilAppInstallAll;
  assert(!strcmp(name,"Wudg3Xe3heE"));
  lookups++;
  return source == 2 ? title : NULL;
}
int sceAppInstUtilInitialize(void) {
  assert(!active);
  initialized++;
  active = !init_error_code;
  return init_error_code;
}
int sceAppInstUtilTerminate(void) {
  assert(active);
  active = 0;
  released++;
  return 0;
}
int sceAppInstUtilAppInstallAll(void *params) {
  assert(active && !params);
  scans++;
  return registration_error;
}
int main(void) {
  assert(startup_log_open() == 0);
  source = 1;
  for(missing = 1; missing <= 2; ++missing) {
    assert(platform_install_launcher() == LAUNCHER_FAILED && launcher_error() == ENOSYS);
    assert(platform_retry_launcher() == LAUNCHER_UNSUPPORTED);
    assert(!depth && !initialized && !scans && !active);
    assert(access(LAUNCHER_DIR "/sce_sys/param.json", F_OK));
  }
  puts("PASS missing Media module or termination symbol leaves the installer idle and permits recovery");
  missing = requests = 0;
  assert(platform_install_launcher() == LAUNCHER_REGISTERED);
  assert(initialized == 1 && released == 1 && single == 1 && !scans && !lookups);
  assert(platform_install_launcher() == LAUNCHER_CACHED);
  assert(initialized == 1 && released == 1 && single == 1);
  puts("PASS title-specific registration uses fixed ID and path, releases AppInst, cache skips initialization");
  source = 2;
  assert(platform_retry_launcher() == LAUNCHER_REGISTERED);
  assert(initialized == 2 && released == 2 && single == 2 && lookups == 1);
  registration_error = -25;
  assert(platform_retry_launcher() == LAUNCHER_FAILED && launcher_error() == -25);
  assert(released == 3 && !active && !scans && access("launcher.registered", F_OK));
  puts("PASS optional SDK lookup, failed single-title retry releases installer without a broad fallback");
  registration_error = 0;
  source = 3;
  assert(platform_retry_launcher() == LAUNCHER_UNSUPPORTED && initialized == 3);
  assert(platform_install_launcher() == LAUNCHER_REGISTERED);
  assert(scans == 1 && released == 4 && !active && requests == 6);
  puts("PASS missing installer export only permits the documented startup fallback, never on repair");
  source = 1;
  init_error_code = -3;
  assert(platform_retry_launcher() == LAUNCHER_FAILED && launcher_error() == -3);
  assert(!active && released == 4 && initialized == 5);
  init_error_code = 0;
  assert(platform_install_launcher() == LAUNCHER_REGISTERED && released == 5);
  puts("PASS initialization failure has no stale state and a later launch registers cleanly");
  FILE *f = fopen(LAUNCHER_DIR "/sce_sys/param.json","w");
  assert(f && fputs("{\"titleId\":\"OTHER1234\"}",f) >= 0 && !fclose(f));
  assert(platform_retry_launcher() == LAUNCHER_FAILED && launcher_error() == EEXIST);
  assert(initialized == 6 && released == 5 && !active);
  puts("PASS foreign manifest preserved even with a stale successful receipt");
  return 0;
}
'''


def main():
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        (tmp/"ps5").mkdir()
        (tmp/"sys").mkdir()
        (tmp/"ps5/kernel.h").write_text(KERNEL)
        (tmp/"sys/sysctl.h").write_text(SYSCTL)
        (tmp/"adapter.c").write_text(DRIVER)
        binary = tmp/"registration-test"
        subprocess.run([os.environ.get("HOST_CC", "cc"), "-std=gnu11", "-D_GNU_SOURCE",
                        "-ffunction-sections","-fdata-sections","-Wl,--gc-sections",
                        "-D__PROSPERO__",'-DVERSION_TAG="test"',"-I"+name,"-Isrc","-I.deps/src/cJSON",
                        tmp/"adapter.c", "src/launcher.c", "gen/assets.c", ".deps/src/cJSON/cJSON.c",
                        "-lpthread","-lm","-o",binary],cwd=ROOT,check=True)
        subprocess.run([binary],cwd=tmp,check=True)
        assert (tmp/"apps/AIAG03010/sce_sys/param.json").read_text() == '{"titleId":"OTHER1234"}'
        assert (tmp/"apps/AIAG03010/sce_sys/icon0.png").read_bytes() == (ROOT/"launcher/icon0.png").read_bytes()
        log = (tmp/"startup.log").read_text()
        for method in ("app-scan", "title-directory"):
            assert f"Media registration method: {method}" in log


if __name__ == "__main__":
    main()
