#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#include "agent.h"
#include "console.h"
#include "diagnostics.h"

/* Only main records startup. Publish each immutable entry after its last write
 * so that a local request during initialization can return a partial report. */
static const char *const names[] = {"log", "platform", "local", "shortcut", "lan"};
static struct {
  int64_t ms;
  int code;
  atomic_int complete;
} stages[BOOT_COUNT];
static int64_t previous;

static int64_t
milliseconds(void) {
  struct timespec now;
  if(clock_gettime(CLOCK_MONOTONIC, &now)) return -1;
  return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

void diagnostics_begin(void) { previous = milliseconds(); }

void
diagnostics_stage(enum startup_stage stage, int code) {
  int64_t now = milliseconds();
  int64_t ms = previous < 0 || now < previous ? -1 : now - previous;
  previous = now;
  stages[stage].ms = ms;
  stages[stage].code = code;
  stages[stage].complete = 1;
  startup_log("Startup stage %s: %lld ms, code %d", names[stage], (long long)ms, code);
}

static _Atomic(const char *) shortcut = "starting";
const char *shortcut_status(void) { return shortcut; }

#ifdef __PROSPERO__
static pthread_mutex_t shortcut_lock = PTHREAD_MUTEX_INITIALIZER;

static int
register_shortcut(int retry) {
  const char *before = shortcut;
  shortcut = "starting";
  int result = retry ? platform_retry_launcher() : platform_install_launcher();
  if(result == LAUNCHER_UNSUPPORTED) { shortcut = before; return 501; }
  shortcut = result == LAUNCHER_FAILED ? "failed" :
             result == LAUNCHER_CACHED ? "cached" : "registered";
  return result == LAUNCHER_FAILED ? 500 : 200;
}
#endif

int
diagnostics_shortcut(void) {
#ifdef __PROSPERO__
  pthread_mutex_lock(&shortcut_lock);
  int status = register_shortcut(0);
  int code = status == 200 ? 0 : launcher_error();
  pthread_mutex_unlock(&shortcut_lock);
  return code;
#else
  shortcut = "not_applicable";
  return 0;
#endif
}

/* Inspect only directory metadata. No probe files, profile reads, or directory
 * creation. A first-run directory can legitimately be missing. */
#define DIR_FLAGS (O_RDONLY | O_DIRECTORY | O_NOFOLLOW)
static const char *
permissions(int fd, int private_dir) {
  struct stat st;
  if(fd < 0 || fstat(fd, &st)) return "unavailable";
  if(private_dir && ((st.st_mode & 07777) != 0700 || st.st_uid != geteuid())) return "unsafe";
  if(faccessat(fd, ".", W_OK | X_OK, 0)) return "read_only";
  return "ok";
}

static void
check_permissions(cJSON *out) {
  const char *path = agent_data_dir();
  int root = path[0] == '/' ? open(path, DIR_FLAGS) : -1;
  cJSON_AddStringToObject(out, "data", permissions(root, 0));
  const char *const dirs[] = {"workspace", "providers", "backups"};
  for(size_t i = 0; i < sizeof(dirs)/sizeof(dirs[0]); i++) {
    int fd = root >= 0 ? openat(root, dirs[i], DIR_FLAGS) : -1;
    const char *state = root >= 0 && fd < 0 && errno == ENOENT ? "missing" : permissions(fd, i > 0);
    cJSON_AddStringToObject(out, dirs[i], state);
    if(fd >= 0) close(fd);
  }
  if(root >= 0) close(root);
}

/* Export by inclusion, never by redacting the raw log or status document. */
static int
report(cJSON *out, int local) {
  lan_info_t lan = lan_info();
#ifdef __PROSPERO__
  cJSON_AddStringToObject(out, "platform", "PS5");
  cJSON_AddBoolToObject(out, "canRetry", local && stages[BOOT_SHORTCUT].complete &&
                        strcmp(shortcut_status(), "starting"));
#else
  (void)local;
  cJSON_AddStringToObject(out, "platform", "desktop");
  cJSON_AddFalseToObject(out, "canRetry");
#endif
  cJSON_AddStringToObject(out, "version", VERSION_TAG);
  cJSON_AddStringToObject(out, "notificationLanguage", notification_language());
  cJSON_AddStringToObject(out, "local", local_status());
  cJSON_AddStringToObject(out, "lan", lan.status);
  cJSON_AddStringToObject(out, "lanMode", lan.mode);
  cJSON_AddStringToObject(out, "shortcut", shortcut_status());
  cJSON *codes = cJSON_AddObjectToObject(out, "errors");
  cJSON_AddNumberToObject(codes, "notification", notification_error());
  cJSON_AddNumberToObject(codes, "launcher", launcher_error());
  cJSON_AddNumberToObject(codes, "lan", lan_error_code());
  check_permissions(cJSON_AddObjectToObject(out, "permissions"));
  launcher_assets(cJSON_AddObjectToObject(out, "assets"));
  cJSON *events = cJSON_AddArrayToObject(out, "stages");
  /* LAN can finish before the shortcut if another service holds loopback. */
  for(int i = 0; i < BOOT_COUNT; i++) {
    if(!stages[i].complete) continue;
    cJSON *event = cJSON_CreateObject();
    if(!cJSON_AddItemToArray(events, event)) { cJSON_Delete(event); return 500; }
    cJSON_AddStringToObject(event, "name", names[i]);
    if(stages[i].ms >= 0) cJSON_AddNumberToObject(event, "ms", (double)stages[i].ms);
    else cJSON_AddNullToObject(event, "ms");
    cJSON_AddNumberToObject(event, "code", stages[i].code);
  }
  cJSON *health = cJSON_AddObjectToObject(out, "health");
  cJSON *raw = cJSON_CreateObject();
  if(!raw || !health) { cJSON_Delete(raw); return 500; }
  console_telemetry(raw);
  const char *const keys[] = {"cpuC", "socC", "fanPercent", "uptimeSeconds", "totalBytes",
                              "freeBytes", "networkState", "firmware"};
  for(size_t i = 0; i < sizeof(keys)/sizeof(keys[0]); i++) {
    cJSON *item = cJSON_DetachItemFromObjectCaseSensitive(raw, keys[i]);
    if(!cJSON_AddItemToObject(health, keys[i], item)) {
      cJSON_Delete(item);
      cJSON_Delete(raw);
      return 500;
    }
  }
  cJSON_Delete(raw);
  return 200;
}

int
diagnostics_request(const char *action, const cJSON *in, cJSON *out, int local) {
  if(!strcmp(action, "report")) return report(out, local);
  if(strcmp(action, "repair")) return 404;
  if(!local || !cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in, "approved"))) return 403;
  if(cJSON_GetArraySize(in) != 1) return 400;
#ifdef __PROSPERO__
  if(!stages[BOOT_SHORTCUT].complete || pthread_mutex_trylock(&shortcut_lock)) return 409;
  startup_log("Local user requested Media shortcut registration");
  int status = register_shortcut(1);
  pthread_mutex_unlock(&shortcut_lock);
  if(status == 200) cJSON_AddStringToObject(out, "shortcut", "registered");
  return status;
#else
  return 501;
#endif
}
