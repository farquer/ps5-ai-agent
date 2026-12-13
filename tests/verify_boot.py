"""Exercise the actual minimal PS5 probe and service marker against temp storage."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DRIVER = r'''
#include "agent.h"
#undef AGENT_DATA_DIR
#define AGENT_BOOT_PARENT "data"
#define AGENT_DATA_DIR AGENT_BOOT_PARENT "/ps5-ai-agent"
#define main probe_main
#include "startup-probe.c"
#undef main
#include <assert.h>
#include <string.h>
static int calls;
int sceKernelSendNotificationRequest(int d, probe_notice *req, size_t size, int b) {
  assert(!d && !b && size == 3120);
  assert(!strncmp(req->message, "PS5 AI Agent test PROBE\n", 24));
  puts(req->message);
  calls++;
  return 0;
}
int main(void) {
  int code = probe_main();
  assert(calls == 1);
  if(!code) {
    const char *stage;
    assert(!boot_record(AGENT_DATA_DIR "/boot.log", "service", &stage));
    assert(!strcmp(stage, "saved"));
  }
  return code;
}
'''



ENTRY = r'''
#include "agent.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#undef AGENT_DATA_DIR
#define AGENT_BOOT_PARENT "data"
#define AGENT_DATA_DIR AGENT_BOOT_PARENT "/ps5-ai-agent"
#define __PROSPERO__ 1
#define main agent_entry
#define sleep finish
static unsigned finish(unsigned);
#include "main.c"
#undef main
#undef sleep

static int event, log_failed, storage_failed, marker_seen;
void quick_start(void) { assert(event == 12); }
void quick_reset(void) {}
void platform_boot_notice(const char *stage, int code) {
  if(!event) {
    assert(storage_failed ? code && !strcmp(stage,"project") : !code && !strcmp(stage,"saved"));
    assert(storage_failed || !access(AGENT_DATA_DIR "/boot.log",F_OK));
    event = marker_seen = 1;
  } else {
    assert(event == 3 && log_failed && code == EACCES && !strcmp(stage,"startup.log"));
    event = 4;
  }
}
void diagnostics_begin(void) { assert(event == 1); event = 2; }
int startup_log_open(void) {
  assert(event == 2);
  event = 3;
  errno = EACCES;
  return log_failed ? -1 : 0;
}
void startup_log(const char *fmt, ...) { (void)fmt; }
void diagnostics_stage(enum startup_stage step, int code) {
  if(step == BOOT_LOG) {
    assert(event == (log_failed ? 4 : 3) && code == (log_failed ? EACCES : 0));
    event = 5;
  }
}
void platform_init(void) { assert(event == 5); event = 6; }
int platform_init_error(void) { return 0; }
int server_start(unsigned short port) { assert(event == 6 && port == 3010); event = 7; return 0; }
int lan_start(void) { assert(event == 7); event = 8; return 0; }
int lan_refresh(void) { assert(event == 8); event = 9; return 1; }
int lan_error_code(void) { return 0; }
lan_info_t lan_info(void) { return (lan_info_t){.status="ready"}; }
const char *lan_status(void) { return "ready"; }
void notify_localized(const char *msg, const char *zh, ...) {
  (void)zh;
  if(event == 9) { assert(strstr(msg, "127.0.0.1")); event = 10; }
  else { assert(event == 11 && strstr(msg, "registration failed")); event = 12; }
}
int diagnostics_shortcut(void) { assert(event == 10); event = 11; return ENOSYS; }
static unsigned finish(unsigned seconds) {
  assert(seconds == 5 && marker_seen && event == 12 && !strcmp(local_status(), "ready"));
  exit(0);
}
void policy_revoke_temporary(void) { abort(); }
int server_needs_restart(void) { abort(); }
void server_stop(void) { abort(); }
void lan_resume(void) { abort(); }
int main(int argc, char **argv) {
  (void)argv;
  log_failed = argc > 1;
  storage_failed = argc > 2;
  return agent_entry();
}
'''


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        (tmp / 'test.c').write_text(DRIVER)
        program = tmp / 'probe'
        subprocess.run([os.environ.get("HOST_CC","cc"), "-Wall", "-Wextra", "-Werror",
                        '-DVERSION_TAG="test"', "-Isrc", "-Itools", tmp / "test.c", "-o", program],
                       cwd=ROOT, check=True)

        def exercise(stage, success=False):
            result = subprocess.run([program], cwd=tmp, text=True, capture_output=True, timeout=4)
            assert (result.returncode == 0) == success, result
            assert f"probe.log {stage} (errno {result.returncode})" in result.stdout, result

        parent = tmp / 'data'
        project = parent / 'ps5-ai-agent'
        entry = tmp / "service"
        (tmp / "service.c").write_text(ENTRY)
        subprocess.run([os.environ.get("HOST_CC","cc"), "-Wall", "-Wextra", "-Werror",
                        '-DVERSION_TAG="test"', "-Isrc", "-I.deps/src/cJSON", tmp / "service.c", "-o", entry],
                       cwd=ROOT, check=True)
        exercise('data')
        parent.mkdir(parents=True)
        project.symlink_to(tmp, target_is_directory=True)
        exercise('project')
        subprocess.run([entry, "no-log", "no-marker"], cwd=tmp, check=True, timeout=4)
        assert not (tmp / 'probe.log').exists()
        project.unlink()
        print("PASS absent data mount and redirected project directory give distinct probe notifications")
        old = parent/'homebrew'/'ps5-ai-agent'
        old.mkdir(parents=True)
        (old/'policy.json').write_text('ignore')
        exercise('saved', True)
        assert not (project/'policy.json').exists() and (old/'policy.json').read_text() == 'ignore'
        print('PASS root under /data is independent of old directories')
        for file, kind in [('boot.log','service'),('probe.log','probe')]:
            marker = project / file
            assert marker.read_text().startswith(f'PS5 AI Agent test {kind} entered main (PID ')
            assert marker.stat().st_mode & 0o777 == 0o600
        assert not (project / "startup.log").exists()
        print("PASS first run creates private separate markers without needing startup.log")
        for args in ([], ["no-log"]):
            subprocess.run([entry, *args], cwd=tmp, check=True, timeout=4)
        print("PASS PS5 main with mocked services requests START before log open, then both listeners before installer failure")
        original = project / 'startup.log'
        original.write_text('keep me')
        probe = project / 'probe.log'
        probe.unlink()
        probe.symlink_to(original)
        exercise('saved', True)
        assert original.read_text() == 'keep me' and not probe.is_symlink()
        probe.unlink()
        probe.mkdir()
        exercise('rename')
        assert not list(project.glob('*.tmp'))
        print("PASS existing logs preserved, no symlink following, publication failure reported")


if __name__ == "__main__":
    main()
