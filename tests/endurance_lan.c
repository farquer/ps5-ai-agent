/* Test-only link wrappers. The service still starts and stops real listeners. */
#include <ifaddrs.h>
#include <stdlib.h>
#include <unistd.h>

int __real_getifaddrs(struct ifaddrs **list);
unsigned __real_sleep(unsigned seconds);

int
__wrap_getifaddrs(struct ifaddrs **list) {
  const char *path = getenv("AGENT_TEST_OFFLINE");
  if(path && !access(path, F_OK)) {
    *list = NULL;
    return 0;
  }
  return __real_getifaddrs(list);
}

unsigned
__wrap_sleep(unsigned seconds) {
  if(seconds != 5) return __real_sleep(seconds);
  usleep(20000);
  return 0;
}
