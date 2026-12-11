#include <signal.h>
#include <stdatomic.h>
#include <unistd.h>

#include "agent.h"

static _Atomic(const char *) local_state = "starting";
static _Atomic(const char *) shortcut_state = "starting";

const char *local_status(void) { return local_state; }
const char *shortcut_status(void) { return shortcut_state; }

static int
start_local(int first_attempt) {
  if(server_start(AGENT_PORT)) {
    if(first_attempt)
      platform_notify(AGENT_NAME "\nCannot start HTTP on " AGENT_HOST ":" AGENT_PORT_STR "; retrying");
    local_state = "retrying";
    return -1;
  }
  local_state = "ready";
  startup_log("Local HTTP listening on " AGENT_HOST ":" AGENT_PORT_STR);
  return 0;
}

int
main(void) {
  signal(SIGPIPE, SIG_IGN);
  if(startup_log_open())
    platform_notify(AGENT_NAME " " VERSION_TAG "\nStarting; startup.log unavailable");
  else
    platform_notify(AGENT_NAME " " VERSION_TAG "\nStarting");
  startup_log("Checking previous instance");
  platform_init();
  startup_log("Starting local HTTP on " AGENT_HOST ":" AGENT_PORT_STR);
  int local = start_local(1);

  startup_log("Checking Media shortcut " LAUNCHER_TITLE_ID);
#ifdef __PROSPERO__
  int shortcut = platform_install_launcher();
  if(shortcut == LAUNCHER_FAILED) {
    shortcut_state = "failed";
    platform_notify(AGENT_NAME "\nMedia shortcut registration failed");
  } else shortcut_state = shortcut == LAUNCHER_CACHED ? "cached" : "registered";
#else
  shortcut_state = "not_applicable";
#endif
  /* The optional TLS setup must not gate the shortcut or wait on loopback. */
  startup_log("Checking LAN configuration");
  if(lan_start()) platform_notify(AGENT_NAME "\nLAN unavailable (%s)", lan_status());
  int monitor = lan_refresh();
  if(!local) platform_notify(AGENT_NAME " " VERSION_TAG "\nOpen http://" AGENT_HOST ":%d", AGENT_PORT);
  for(;;) {
    if(!local && !monitor) { pause(); continue; }
    sleep(5);
    if(local && !(local = start_local(0)))
      platform_notify(AGENT_NAME " " VERSION_TAG "\nOpen http://" AGENT_HOST ":%d", AGENT_PORT);
    if(monitor) lan_refresh();
  }
}
