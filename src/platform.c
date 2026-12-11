#include <signal.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/stat.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "agent.h"

static FILE *startup_file;

int
startup_log_open(void) {
  int dir = agent_open_root();
  if(dir < 0) { perror("startup log directory"); return -1; }
  /* Publish only after the new log contains an identifiable first line. */
  char tmp[64];
  long pid = (long)getpid();
  int fd = -1;
  for(int attempt = 0; attempt < 16; attempt++) {
    snprintf(tmp, sizeof(tmp), ".startup-%ld-%d", pid, attempt);
    fd = openat(dir, tmp, O_CREAT | O_EXCL | O_NOFOLLOW | O_WRONLY, 0600);
    if(fd >= 0 || errno != EEXIST) break;
  }
  if(fd < 0) { perror("create startup.log"); close(dir); return -1; }
  FILE *stream = fdopen(fd, "w");
  if(!stream || fprintf(stream, AGENT_NAME " " VERSION_TAG " (PID %ld)\n", pid) < 0 ||
     fflush(stream) || renameat(dir, tmp, dir, "startup.log")) {
    perror("publish startup.log");
    if(stream) fclose(stream);
    else close(fd);
    unlinkat(dir, tmp, 0);
    close(dir);
    return -1;
  }
  startup_file = stream;
  close(dir);
  return 0;
}

void
startup_log(const char *fmt, ...) {
  char msg[512];
  va_list args;
  va_start(args, fmt);
  vsnprintf(msg, sizeof(msg), fmt, args);
  va_end(args);
  if(startup_file && (fprintf(startup_file, "%s\n", msg) < 0 || fflush(startup_file)))
    perror("write startup.log");
  puts(msg);
  fflush(stdout);
}

#ifdef __PROSPERO__
#include <stdint.h>
#include <sys/syscall.h>

#include <ps5/kernel.h>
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
    if(structsize < KP_TDNAME_OFFSET + KP_TDNAME_SIZE || (size_t)structsize > (size_t)(buf + size - p)) break;
    if(pid != self && !strncmp(p + KP_TDNAME_OFFSET, PROCESS_NAME, KP_TDNAME_SIZE)) found = pid;
    p += structsize;
  }
  free(buf);
  return found;
}

int sceAppInstUtilInitialize(void);
int sceAppInstUtilAppInstallAll(void *reserved);

/* Resolved at runtime so firmware without this export can still load the payload. */
static int
install_title(void) {
  int (*install_title_dir)(const char *, const char *, void *) = 0;
  uint32_t handle;

  if(!kernel_dynlib_handle(-1, "libSceAppInstUtil.sprx", &handle))
    install_title_dir = (void *)kernel_dynlib_resolve(-1, handle, "Wudg3Xe3heE");
  if(install_title_dir) return install_title_dir(LAUNCHER_TITLE_ID, "/user/app/", 0);
  return sceAppInstUtilAppInstallAll(0);
}

#endif

int
platform_install_launcher(void) {
#ifdef __PROSPERO__
  return launcher_install(LAUNCHER_DIR, sceAppInstUtilInitialize, install_title);
#else
  return 0;
#endif
}

void
platform_init(void) {
#ifdef __PROSPERO__
  pid_t pid, previous = 0;

  syscall(SYS_thr_set_name, -1, PROCESS_NAME);
  while((pid = find_instance()) > 0) {
    if(pid == previous || kill(pid, SIGKILL)) { startup_log("Previous instance still present"); break; }
    previous = pid;
    sleep(1);
  }
#endif
}

void
platform_notify(const char *fmt, ...) {
  va_list args;
  char message[512];
  va_start(args, fmt);
  vsnprintf(message, sizeof(message), fmt, args);
  va_end(args);
  startup_log("%s", message);
#ifdef __PROSPERO__
  notify_request_t req;

  memset(&req, 0, sizeof(req));
  snprintf(req.message, sizeof(req.message), "%s", message);
  int err = sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);
  if(err) startup_log("System notification failed: 0x%08X", (unsigned)err);
#endif
}
