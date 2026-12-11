#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "agent.h"

#ifdef __PROSPERO__
#include <sys/syscall.h>
#include <sys/sysctl.h>

#define PROCESS_NAME "ps5-ai-agent.elf"

typedef struct notify_request {
  char reserved[45];
  char message[3075];
} notify_request_t;

int sceKernelSendNotificationRequest(int device, notify_request_t *req, size_t size, int blocking);

/* The PS5 kernel's kinfo_proc differs from the SDK header; these offsets match the console. */
#define KP_PID_OFFSET 72
#define KP_TDNAME_OFFSET 447
#define KP_TDNAME_SIZE 17

/* Return the PID of another running instance, 0 if none, -1 on error. */
static pid_t
find_instance(void) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  pid_t self = getpid(), found = 0;
  size_t size = 0;
  char *buf;

  if(sysctl(mib, 4, NULL, &size, NULL, 0) || !(buf = malloc(size))) return -1;
  if(sysctl(mib, 4, buf, &size, NULL, 0)) { free(buf); return -1; }
  for(char *p = buf; p + KP_TDNAME_OFFSET + KP_TDNAME_SIZE <= buf + size;) {
    int structsize;
    pid_t pid;
    memcpy(&structsize, p, sizeof(structsize));
    memcpy(&pid, p + KP_PID_OFFSET, sizeof(pid));
    if(structsize < KP_TDNAME_OFFSET + KP_TDNAME_SIZE) break;
    if(pid != self && !strncmp(p + KP_TDNAME_OFFSET, PROCESS_NAME, KP_TDNAME_SIZE)) found = pid;
    p += structsize;
  }
  free(buf);
  return found;
}
#endif

void
platform_init(void) {
#ifdef __PROSPERO__
  pid_t pid;

  syscall(SYS_thr_set_name, -1, PROCESS_NAME);
  while((pid = find_instance()) > 0) {
    if(kill(pid, SIGKILL)) break;
    sleep(1);
  }
#endif
  signal(SIGPIPE, SIG_IGN);
}

void
platform_notify(const char *fmt, ...) {
  va_list args;
#ifdef __PROSPERO__
  notify_request_t req;

  memset(&req, 0, sizeof(req));
  va_start(args, fmt);
  vsnprintf(req.message, sizeof(req.message), fmt, args);
  va_end(args);
  sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);
#endif
  va_start(args, fmt);
  vprintf(fmt, args);
  va_end(args);
  putchar('\n');
  fflush(stdout);
}
