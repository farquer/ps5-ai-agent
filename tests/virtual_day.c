/* Only src/policies.c in the test binary uses this clock. All network,
 * filesystem, TLS, diagnostic and polling clocks remain unmodified. */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

int
simulated_time(clockid_t id, struct timespec *value) {
  if(id != CLOCK_MONOTONIC) return clock_gettime(id, value);
  const char *path = getenv("AGENT_TEST_CLOCK_FILE");
  if(!path) { errno = EINVAL; return -1; }
  int fd = open(path, O_RDONLY | O_NOFOLLOW);
  if(fd < 0) return -1;
  int64_t seconds = -1;
  ssize_t count = read(fd, &seconds, sizeof(seconds));
  close(fd);
  if(count != sizeof(seconds) || seconds < 0) { errno = EIO; return -1; }
  value->tv_sec = seconds;
  value->tv_nsec = 0;
  return 0;
}
