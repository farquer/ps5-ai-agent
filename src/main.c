#include <unistd.h>

#include "agent.h"

int
main(void) {
  int warned = 0;

  platform_init();
  if(https_init()) {
    platform_notify(AGENT_NAME "\nTLS initialisation failed");
    return 1;
  }
  while(server_start(AGENT_PORT)) {
    if(!warned++) platform_notify(AGENT_NAME "\nPort %d is busy, retrying", AGENT_PORT);
    sleep(5);
  }
  if(lan_start()) platform_notify(AGENT_NAME "\nLAN configuration failed; local access available");
  if(platform_install_launcher()) platform_notify(AGENT_NAME "\nHome screen shortcut install failed");
  platform_notify(AGENT_NAME " " VERSION_TAG "\nOpen http://" AGENT_HOST ":%d", AGENT_PORT);
  for(;;) pause();
}
