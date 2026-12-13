"""Exercise the PS5 notification path with a test-only loader and receiver.

The wire layout is from ps5-payload-dev/sdk v0.50 samples/hello_world/main.c
and owendswang/ps5-web-file-manager src/notify.c. This does not emulate the
console UI or assert that a successful request is displayed by the system.
"""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

# Unused process/launcher entry points only need declarations for compilation.
# The linker discards those functions. None of the tests call them.
KERNEL = """
#include <stdint.h>
#include <sys/types.h>
int kernel_dynlib_handle(pid_t, const char *, uint32_t *);
intptr_t kernel_dynlib_resolve(pid_t, uint32_t, const char *);
"""
SYSCTL = """
extern int CTL_KERN, KERN_PROC, KERN_PROC_PROC, SYS_thr_set_name;
int sysctl(const int *, unsigned, void *, size_t *, const void *, size_t);
"""

DRIVER = r'''
#include <assert.h>
#include <dlfcn.h>
#include <pthread.h>

static void *lookup(void *, const char *);
static void *open_service(const char *, int);
static int close_service(void *);
#define dlsym lookup
#define dlopen open_service
#define dlclose close_service
#include "platform.c"

static const char *mode;
static int service;
static atomic_int attempts, opens, closes, queries, deliveries;
static const char *expected;
static int is(const char *s) { return !strcmp(mode, s); }

int agent_open_root(void) {
  if(is("no-log")) { errno = EACCES; return -1; }
  return open(".", O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
}

static int receive_notice(int device, notify_request_t *request, size_t size, int blocking) {
  unsigned char bytes[3120] = {0};
  assert(device == 0 && size == sizeof(bytes) && blocking == 0);
  assert(strlen(expected) < 3075);
  memcpy(bytes+45, expected, strlen(expected));
  assert(!memcmp(bytes, request, sizeof(bytes)));
  deliveries++;
  return is("send-failed") ? -1234 : 0;
}

static int get_language(int parameter, int *code) {
  assert(parameter == 1 && code);
  queries++;
  *code = is("zh-hant") ? 10 : is("english") ? 1 : is("unknown") ? 200 : 11;
  return is("query-failed") ? -37 : 0;
}

static void *open_service(const char *name, int flags) {
  assert(!strcmp(name, "libSceSystemService.sprx") && flags == (RTLD_NOW | RTLD_LOCAL));
  opens++;
  return is("no-service") ? NULL : &service;
}

static int close_service(void *handle) {
  assert(handle == &service);
  closes++;
  return 0;
}

static void *lookup(void *handle, const char *symbol) {
  if(!strcmp(symbol, "sceKernelSendNotificationRequest")) {
    assert(handle == RTLD_DEFAULT);
    attempts++;
    if(is("concurrent")) usleep(10000);
    return is("no-notice") ? NULL : (void *)receive_notice;
  }
  assert(!strcmp(symbol, "sceSystemServiceParamGetInt"));
  if(handle == RTLD_DEFAULT) return is("preloaded") ? (void *)get_language : NULL;
  assert(handle == &service);
  return is("no-param") ? NULL : (void *)get_language;
}

static void *announce(void *unused) {
  (void)unused;
  notify_localized("Open %s:%d", "本机地址 %s:%d", "http://127.0.0.1", 3010);
  return NULL;
}

int main(int argc, char **argv) {
  assert(argc == 2);
  mode = argv[1];
  int missing = is("no-notice");
  int chinese = !(missing || is("no-service") || is("no-param") ||
                  is("query-failed") || is("english") || is("unknown"));
  expected = "PS5 AI Agent test START\nsaved (errno 0)";
  platform_boot_notice("saved", 0);
  assert(attempts == 1 && deliveries == !missing && !opens && !queries);
  assert(notification_error() == (missing ? ENOSYS : is("send-failed") ? -1234 : 0));
  attempts = deliveries = 0;
  notice_error = 0;
  assert((startup_log_open() < 0) == is("no-log"));
  startup_log("Starting request test");
  assert(!attempts && !deliveries && !notification_error());
  expected = chinese ? "本机地址 http://127.0.0.1:3010" : "Open http://127.0.0.1:3010";
  if(is("concurrent")) {
    pthread_t threads[12];
    for(int i = 0; i < 12; i++) assert(!pthread_create(&threads[i], NULL, announce, NULL));
    for(int i = 0; i < 12; i++) assert(!pthread_join(threads[i], NULL));
  } else announce(NULL);
  expected = "Service 3010";
  platform_notify("Service %d", 3010);
  assert(attempts == 1);
  assert(deliveries == (missing ? 0 : is("concurrent") ? 13 : 2));
  assert(opens == (!missing && !is("preloaded")));
  assert(closes == (opens && !is("no-service")));
  assert(queries == (!missing && !is("no-service") && !is("no-param")));
  assert(!strcmp(notification_language(), chinese ? "zh" : "en"));
  assert(notification_error() == (missing ? ENOSYS : is("send-failed") ? -1234 : 0));
  startup_log("Still running");
  return 0;
}
'''


def main():
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        (work/'ps5').mkdir()
        (work/'sys').mkdir()
        (work/'ps5/kernel.h').write_text(KERNEL)
        (work/'sys/sysctl.h').write_text(SYSCTL)
        (work/'driver.c').write_text(DRIVER)
        binary = work/'notifications'
        subprocess.run([os.environ.get('HOST_CC', 'cc'), '-std=gnu11', '-D_GNU_SOURCE',
                        '-D__PROSPERO__', '-DVERSION_TAG="test"', '-Wall', '-Wextra', '-Werror',
                        '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections', '-pthread',
                        '-Isrc', '-I.deps/src/cJSON', '-I'+str(work), work/'driver.c', '-o', binary],
                       cwd=ROOT, check=True)
        for case in ('english', 'zh-hant', 'zh-hans', 'unknown', 'preloaded', 'no-service',
                     'no-param', 'query-failed', 'no-notice', 'send-failed', 'no-log', 'concurrent'):
            data = work/case
            data.mkdir()
            result = subprocess.run([binary, case], cwd=data, timeout=10, capture_output=True, check=True)
            assert not result.stdout and not result.stderr, 'PS5 launch trace must not depend on loader stdio'
            path = data/'startup.log'
            if case == 'no-log':
                assert not path.exists()
                continue
            log = path.read_text()
            assert log.startswith('PS5 AI Agent test (PID ') and log.endswith('Still running\n')
            assert 'Open http://127.0.0.1:3010\n' in log and 'Service 3010\n' in log
            assert (path.stat().st_mode & 0o777) == 0o600
            assert log.count('System notification unavailable') == int(case == 'no-notice')
            assert ('System notification failed: 0xFFFFFB2E' in log) == (case == 'send-failed')
            assert ('System language unavailable' in log) == (case in ('no-param','no-service','query-failed'))
        print('PASS PS5 notification request layout, reserved bytes, argument order, language IDs and fallback')
        print('PASS optional symbol lookup, failure codes and independent startup trace with no loader stdout')
        print('PASS 12 simultaneous mock senders resolve the notification and language functions exactly once')


if __name__ == '__main__':
    main()
