#include <signal.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/stat.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "agent.h"
#include "diagnostics.h"

static FILE *startup_file;
static atomic_int notice_error;
static _Atomic(const char *) language = "en";
static int init_error;

int notification_error(void) { return notice_error; }
const char *notification_language(void) { return language; }
int platform_init_error(void) { return init_error; }

/* A payload manager can close the socket behind stdout and stderr as soon
 * as the ELF is delivered. Surface errors via the caller on the console. */
static void
log_error(const char *operation) {
#ifdef __PROSPERO__
  (void)operation;
#else
  int err = errno;
  perror(operation);
  errno = err;
#endif
}

int
startup_log_open(void) {
  int dir = agent_open_root();
  if(dir < 0) { log_error("startup log directory"); return -1; }
  /* Publish only after the new log contains an identifiable first line. */
  char tmp[64];
  long pid = (long)getpid();
  int fd = -1;
  for(int attempt = 0; attempt < 16; attempt++) {
    snprintf(tmp, sizeof(tmp), ".startup-%ld-%d", pid, attempt);
    fd = openat(dir, tmp, O_CREAT | O_EXCL | O_NOFOLLOW | O_WRONLY, 0600);
    if(fd >= 0 || errno != EEXIST) break;
  }
  if(fd < 0) { int err = errno; log_error("create startup.log"); close(dir); errno = err; return -1; }
  FILE *stream = fdopen(fd, "w");
  if(!stream || fprintf(stream, AGENT_NAME " " VERSION_TAG " (PID %ld)\n", pid) < 0 ||
     fflush(stream) || renameat(dir, tmp, dir, "startup.log")) {
    int err = errno;
    log_error("publish startup.log");
    if(stream) fclose(stream);
    else close(fd);
    unlinkat(dir, tmp, 0);
    close(dir);
    errno = err;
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
  if(startup_file) {
    if(fprintf(startup_file, "%s\n", msg) < 0 || fflush(startup_file))
      log_error("write startup.log");
#ifdef __PROSPERO__
    else
      (void)fsync(fileno(startup_file));
#endif
  }
#ifndef __PROSPERO__
  puts(msg);
  fflush(stdout);
#endif
}

#ifdef __PROSPERO__
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <sys/syscall.h>

#include <ps5/kernel.h>
#include <sys/sysctl.h>

#define PROCESS_NAME "ps5-ai-agent.elf"

/* PS5 payload SDK v0.50, samples/hello_world/main.c and
 * owendswang/ps5-web-file-manager, src/notify.c. */
typedef struct notify_request {
  char reserved[45];
  char message[3075];
} notify_request_t;

_Static_assert(offsetof(notify_request_t, message) == 45, "notification message offset");
_Static_assert(sizeof(notify_request_t) == 3120, "notification request size");
typedef int (*notify_fn)(int, notify_request_t *, size_t, int);
static notify_fn send_notification;
static pthread_once_t notice_once = PTHREAD_ONCE_INIT;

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
int sceAppInstUtilTerminate(void);
int sceAppInstUtilAppInstallAll(void *reserved);

/* An optional export must never prevent the HTTP service from loading.
 * See phantomptr/ps5upload, payload/src/main.c (pop_notification).
 * The language query follows Chiral-FTP's platform/ps5/system.c. */
static void
resolve_notifications(void) {
  send_notification = dlsym(RTLD_DEFAULT, "sceKernelSendNotificationRequest");
  if(!send_notification) {
    notice_error = ENOSYS;
    startup_log("System notification unavailable (error %d)", ENOSYS);
    return;
  }
  enum { PARAM_LANGUAGE = 1, CHINESE_TRADITIONAL = 10, CHINESE_SIMPLIFIED = 11 };
  int (*get_param)(int, int *) = dlsym(RTLD_DEFAULT, "sceSystemServiceParamGetInt");
  void *handle = NULL;
  if(!get_param && (handle = dlopen("libSceSystemService.sprx", RTLD_NOW | RTLD_LOCAL)))
    get_param = dlsym(handle, "sceSystemServiceParamGetInt");
  int code = -1;
  int error = get_param ? get_param(PARAM_LANGUAGE, &code) : ENOSYS;
  if(error)
    startup_log("System language unavailable (error %d), using English", error);
  else if(code == CHINESE_SIMPLIFIED || code == CHINESE_TRADITIONAL)
    language = "zh";
  if(handle) dlclose(handle);
}

/* Startup and the local repair action are serialized by diagnostics.c.
 * See the PS5 launchers cited in PS5-REFERENCES.md. No request can supply
 * a title, installation path or system export. */
typedef int (*install_fn)(const char *, const char *, void *);
static int installer_active;
static install_fn install_one;

static install_fn
title_installer(void) {
  const char *nid = "Wudg3Xe3heE";
  uint32_t handle;
  install_fn fn = NULL;
  if(!kernel_dynlib_handle(-1, "libSceAppInstUtil.sprx", &handle))
    fn = (install_fn)kernel_dynlib_resolve(-1, handle, nid);
  /* SDK v0.50 rtld_sprx.c accepts the literal identifier as well. */
  if(!fn) fn = (install_fn)dlsym(RTLD_DEFAULT, nid);
  return fn;
}

static int
initialize_installer(void) {
  int code = sceAppInstUtilInitialize();
  installer_active = !code;
  return code;
}

static int
install_title(void) {
  startup_log("Media registration method: %s", install_one ? "title-directory" : "app-scan");
  if(install_one) return install_one(LAUNCHER_TITLE_ID, "/user/app/", NULL);
  return sceAppInstUtilAppInstallAll(NULL);
}

static int
register_launcher(int retry) {
  install_one = title_installer();
  /* The broader startup fallback must never be triggered over HTTP. */
  if(retry && !install_one) {
    startup_log("Media retry unavailable: single-title installer missing");
    return LAUNCHER_UNSUPPORTED;
  }
  int result = launcher_install_mode(LAUNCHER_DIR, initialize_installer, install_title, retry);
  if(installer_active) {
    int error = sceAppInstUtilTerminate();
    installer_active = 0;
    if(error) startup_log("sceAppInstUtilTerminate: 0x%08X", (unsigned)error);
  }
  install_one = NULL;
  return result;
}
#endif

int
platform_install_launcher(void) {
#ifdef __PROSPERO__
  return register_launcher(0);
#else
  return 0;
#endif
}

int
platform_retry_launcher(void) {
#ifdef __PROSPERO__
  return register_launcher(1);
#else
  return LAUNCHER_UNSUPPORTED;
#endif
}

void
platform_init(void) {
#ifdef __PROSPERO__
  pid_t pid, previous = 0;

  syscall(SYS_thr_set_name, -1, PROCESS_NAME);
  while((pid = find_instance()) > 0) {
    if(pid == previous || kill(pid, SIGKILL)) {
      init_error = pid == previous ? EBUSY : errno;
      startup_log("Previous instance still present (errno %d)", init_error);
      break;
    }
    previous = pid;
    sleep(1);
  }
  if(pid < 0) {
    init_error = errno ? errno : -1;
    startup_log("Previous instance check unavailable (errno %d)", init_error);
  }
#endif
}

static void
send_notice(const char *english, const char *chinese, va_list args) {
  char message[512];
  va_list copy;
  va_copy(copy, args);
  vsnprintf(message, sizeof(message), english, copy);
  va_end(copy);
  startup_log("%s", message);
#ifdef __PROSPERO__
  int err = pthread_once(&notice_once, resolve_notifications);
  if(err) {
    notice_error = err;
    startup_log("System notification setup failed (error %d)", err);
    return;
  }
  if(!send_notification) return;
  notify_request_t req = {0};
  if(chinese && !strcmp(notification_language(), "zh"))
    vsnprintf(req.message, sizeof(req.message), chinese, args);
  else
    snprintf(req.message, sizeof(req.message), "%s", message);
  err = send_notification(0, &req, sizeof(req), 0);
  if(err) {
    notice_error = err;
    startup_log("System notification failed: 0x%08X", (unsigned)err);
  }
#else
  (void)chinese;
#endif
}

void
notify_localized(const char *english, const char *chinese, ...) {
  va_list args;
  va_start(args, chinese);
  send_notice(english, chinese, args);
  va_end(args);
}

void
platform_notify(const char *fmt, ...) {
  va_list args;
  va_start(args, fmt);
  send_notice(fmt, NULL, args);
  va_end(args);
}
