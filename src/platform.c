#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "agent.h"

#ifdef __PROSPERO__
#include <errno.h>
#include <stdint.h>
#include <sys/stat.h>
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
    if(structsize < KP_TDNAME_OFFSET + KP_TDNAME_SIZE) break;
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

/* Write an embedded asset unless the file already exists, preserving user edits. */
static int
install_file(const char *path, const char *asset) {
  const asset_t *a = asset_find(asset);
  struct stat st;
  FILE *f;
  int err;

  if(!stat(path, &st)) return 0;
  if(errno != ENOENT || !a || !(f = fopen(path, "wb"))) return -1;
  err = fwrite(a->data, 1, a->size, f) != a->size;
  return fclose(f) || err ? -1 : 0;
}
#endif

int
platform_install_launcher(void) {
#ifdef __PROSPERO__
  struct stat st;
  int err;

  if(!stat(LAUNCHER_DIR "/sce_sys/param.json", &st) && !stat(LAUNCHER_DIR "/sce_sys/icon0.png", &st)) return 0;
  if((err = sceAppInstUtilInitialize())) {
    printf("sceAppInstUtilInitialize: 0x%08X\n", err);
    return -1;
  }
  if((mkdir("/user/app", 0700) && errno != EEXIST) || (mkdir(LAUNCHER_DIR, 0755) && errno != EEXIST) ||
     (mkdir(LAUNCHER_DIR "/sce_sys", 0755) && errno != EEXIST) ||
     install_file(LAUNCHER_DIR "/sce_sys/param.json", "launcher/param.json") ||
     install_file(LAUNCHER_DIR "/sce_sys/icon0.png", "launcher/icon0.png")) {
    perror("install launcher");
    return -1;
  }
  if((err = install_title())) {
    printf("install launcher title: 0x%08X\n", err);
    return -1;
  }
#endif
  return 0;
}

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
