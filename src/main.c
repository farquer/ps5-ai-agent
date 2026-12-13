#include <signal.h>
#include <errno.h>
#include <stdatomic.h>
#include <time.h>
#include <unistd.h>

#include "agent.h"
#include "diagnostics.h"
#include "policies.h"
#include "quick.h"
#ifdef __PROSPERO__
#include "boot.h"
#endif

static _Atomic(const char *) local_state = "starting";
static atomic_int resume_requested;
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "SIGCONT requires a lock-free flag");

static void
on_resume(int sig) {
  (void)sig;
  atomic_store_explicit(&resume_requested, 1, memory_order_relaxed);
}

const char *local_status(void) { return local_state; }

static int
start_local(int first_attempt) {
  errno = 0;
  if(server_start(AGENT_PORT)) {
    int code = errno ? errno : -1;
    if(first_attempt)
      notify_localized(AGENT_NAME "\nCannot start HTTP on " AGENT_HOST ":" AGENT_PORT_STR "; retrying (%d)",
                       AGENT_NAME "\n本机端口 " AGENT_PORT_STR " 启动失败，正在重试（%d）", code);
    local_state = "retrying";
    return code;
  }
  local_state = "ready";
  startup_log("Local HTTP listening on " AGENT_HOST ":" AGENT_PORT_STR);
  return 0;
}

static void
local_ready(void) {
  notify_localized(AGENT_NAME " " VERSION_TAG "\nOpen http://" AGENT_HOST ":%d",
                   AGENT_NAME " " VERSION_TAG "\n本机地址 http://" AGENT_HOST ":%d", AGENT_PORT);
}

static void
install_shortcut(void) {
  startup_log("Checking Media shortcut " LAUNCHER_TITLE_ID);
  int shortcut = diagnostics_shortcut();
  diagnostics_stage(BOOT_SHORTCUT, shortcut);
  if(shortcut)
    notify_localized(AGENT_NAME "\nMedia shortcut registration failed (0x%08X)",
                     AGENT_NAME "\n媒体图标注册失败（0x%08X）", (unsigned)shortcut);
}

int
main(void) {
#ifdef __PROSPERO__
  const char *stage;
  int marker = boot_record(AGENT_DATA_DIR "/boot.log", "service", &stage);
  platform_boot_notice(stage, marker);
#endif
  signal(SIGPIPE, SIG_IGN);
  signal(SIGCONT, on_resume);
  diagnostics_begin();
  int log = startup_log_open();
  int log_code = log ? (errno ? errno : -1) : 0;
  if(log) startup_log(AGENT_NAME " " VERSION_TAG "\nStarting; startup.log unavailable (%d)", log_code);
  else startup_log(AGENT_NAME " " VERSION_TAG "\nStarting");
#ifdef __PROSPERO__
  startup_log("boot.log %s (errno %d)", stage, marker);
  if(log_code) platform_boot_notice("startup.log", log_code);
#endif
  diagnostics_stage(BOOT_LOG, log_code);
  startup_log("Checking previous instance");
  platform_init();
  diagnostics_stage(BOOT_PLATFORM, platform_init_error());
  startup_log("Starting local HTTP on " AGENT_HOST ":" AGENT_PORT_STR);
  int local = start_local(1);
  diagnostics_stage(BOOT_LOCAL, local);

  /* The tile opens a fixed loopback URL. Never create a new shortcut to
   * an unrelated listener if that port already belongs to another app. */
  int pending_shortcut = local != 0;
  if(pending_shortcut) startup_log("Deferring Media shortcut until local HTTP is ready");
  /* Start LAN independently of loopback before touching the Media modules. */
  startup_log("Checking LAN configuration");
  if(lan_start()) notify_localized(AGENT_NAME "\nLAN unavailable (%s) [%d]",
                                  AGENT_NAME "\n局域网不可用（%s）[%d]", lan_status(), lan_error_code());
  int monitor = lan_refresh();
  if(monitor && lan_error_code())
    notify_localized(AGENT_NAME "\nLAN waiting, retrying in 5 seconds (%d)",
                     AGENT_NAME "\n局域网暂不可用，每 5 秒重试（%d）", lan_error_code());
  diagnostics_stage(BOOT_LAN, lan_error_code());
  if(!local) {
    local_ready();
    install_shortcut();
  }
  quick_start();
  unsigned ticks = 0;
  for(;;) {
    /* As in ps5-signal, a wake may have no SIGCONT and the same address.
     * Check the sleep interval only, excluding potentially slow service work. */
    time_t before = time(NULL);
    sleep(5);
    time_t after = time(NULL);
    int resumed = atomic_exchange_explicit(&resume_requested, 0, memory_order_relaxed);
    if(resumed || (before != (time_t)-1 && after != (time_t)-1 && after - before > 10)) {
      local_state = "retrying";
      policy_revoke_temporary();
      quick_reset();
      startup_log("Refreshing listeners after %s", resumed ? "SIGCONT" : "clock gap");
      server_stop();
      lan_resume();
      local = 1;
    }
    if(!local && server_needs_restart()) {
      startup_log("Local HTTP health checks failed, restarting port " AGENT_PORT_STR);
      local_state = "retrying";
      server_stop();
      local = 1;
    }
    if(local && !(local = start_local(0))) {
      local_ready();
      if(pending_shortcut) {
        install_shortcut();
        pending_shortcut = 0;
      }
    }
    if(monitor) lan_refresh();
    if(++ticks % 60 == 0)
      startup_log("Service tick %u · local %s · LAN %s",ticks,local_status(),lan_info().status);
  }
}
