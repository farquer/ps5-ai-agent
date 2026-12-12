/* Link into a private Linux test executable only. No filesystem quota changes. */
#include <errno.h>
#include <netdb.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

ssize_t __real_write(int fd, const void *buf, size_t size);
int __real_fsync(int fd);
int __real_renameat(int dir, const char *from, int dest, const char *to);
int __real_setsockopt(int fd, int level, int option, const void *value, socklen_t size);
int __real_getaddrinfo(const char *node, const char *service,
                       const struct addrinfo *hints, struct addrinfo **result);

/* Inject faults only into staged console files under the temporary data root.
 * A rename passes its directory fd and leaf, writes and syncs pass a file fd. */
static const char *
fault(int fd, const char *leaf) {
  const char *operation = getenv("AGENT_TEST_FAULT");
  const char *root = getenv("PS5_AI_AGENT_DATA_DIR");
  const char *folder = getenv("AGENT_TEST_FOLDER");
  if(!operation || !root || !folder) return "";
  char proc[64], path[4096], expected[4096];
  snprintf(proc, sizeof(proc), "/proc/self/fd/%d", fd);
  ssize_t n = readlink(proc, path, sizeof(path) - 1);
  if(n < 0) return "";
  path[n] = 0;
  if(!leaf) {
    char *name = strrchr(path, '/');
    if(!name) return "";
    *name = 0;
    leaf = name + 1;
  }
  if(strncmp(leaf, ".agent-", 7)) return "";
  snprintf(expected, sizeof(expected), "%s/%s", root, folder);
  return !strcmp(expected, path) ? operation : "";
}

static int
full(void) {
  errno = ENOSPC;
  return -1;
}

ssize_t
__wrap_write(int fd, const void *buf, size_t size) {
  const char *op = fault(fd, NULL);
  if(!strcmp(op, "write") || !strcmp(op, "kill-write")) {
    /* One partial write followed by ENOSPC, or an immediate process death. */
    if(lseek(fd, 0, SEEK_CUR) != 0 || size < 2) return full();
    ssize_t result = __real_write(fd, buf, size / 2);
    if(result > 0 && !strcmp(op, "kill-write")) kill(getpid(), SIGKILL);
    return result;
  }
  return __real_write(fd, buf, size);
}

int
__wrap_fsync(int fd) {
  return !strcmp(fault(fd, NULL), "fsync") ? full() : __real_fsync(fd);
}

int
__wrap_renameat(int dir, const char *from, int dest, const char *to) {
  const char *op = fault(dir, from);
  if(!strcmp(op, "rename")) return full();
  int rc = __real_renameat(dir, from, dest, to);
  if(!rc && !strcmp(op, "kill-rename")) kill(getpid(), SIGKILL);
  return rc;
}

/* Accelerate the provider read timeout without bypassing TCP, TLS or HTTP. */
int
__wrap_setsockopt(int fd, int level, int option, const void *value, socklen_t size) {
  struct timeval short_wait = {0, 500000};
  if(level == SOL_SOCKET && option == SO_RCVTIMEO && size == sizeof(short_wait) &&
     ((const struct timeval *)value)->tv_sec >= 1)
    value = &short_wait;
  return __real_setsockopt(fd, level, option, value, size);
}

/* Even a broken HTTPS_PROXY implementation cannot resolve an upstream host. */
int
__wrap_getaddrinfo(const char *node, const char *service, const struct addrinfo *hints,
                   struct addrinfo **result) {
  if(!node || strcmp(node, "127.0.0.1")) return EAI_NONAME;
  return __real_getaddrinfo(node, service, hints, result);
}
