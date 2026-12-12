#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "agent.h"
#include "diagnostics.h"

#define RECEIPT "launcher.registered"
#define SHORTCUT_URI "http://" AGENT_HOST ":" AGENT_PORT_STR "/"

static atomic_int last_error;
int launcher_error(void) { return last_error; }

static int
valid_params(const unsigned char *data, size_t len) {
  if(memchr(data, 0, len)) return 0;
  cJSON *json = cJSON_ParseWithLengthOpts((const char *)data, len + 1, NULL, 1);
  const char *title = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(json, "titleId"));
  const char *url = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(json, "deeplinkUri"));
  cJSON *category = cJSON_GetObjectItemCaseSensitive(json, "applicationCategoryType");
  cJSON *locales = cJSON_GetObjectItemCaseSensitive(json, "localizedParameters");
  const char *language = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(locales, "defaultLanguage"));
  cJSON *locale = language ? cJSON_GetObjectItemCaseSensitive(locales, language) : NULL;
  const char *name = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(locale, "titleName"));
  int valid = title && !strcmp(title, LAUNCHER_TITLE_ID) && url && !strcmp(url, SHORTCUT_URI) &&
              cJSON_IsNumber(category) && category->valuedouble == 65536 && name && *name;
  cJSON_Delete(json);
  return valid;
}

static uint32_t
big_endian(const unsigned char *p) {
  return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

/* Preserve custom icons with intact PNG chunks. Avoid a PNG decoder in the service. */
static int
valid_icon(const unsigned char *data, size_t len) {
  if(len < 33 || memcmp(data, "\x89PNG\r\n\x1a\n", 8) || big_endian(data+8) != 13 ||
     memcmp(data+12, "IHDR", 4) || big_endian(data+16) != 512 || big_endian(data+20) != 512) return 0;
  int pixels = 0;
  for(size_t off = 8; off + 12 <= len;) {
    size_t n = big_endian(data + off);
    if(n > len - off - 12) return 0;
    const unsigned char *chunk = data + off + 4;
    uint32_t crc = UINT32_MAX;
    for(size_t i = 0; i < n + 4; i++) {
      crc ^= chunk[i];
      for(int bit = 0; bit < 8; bit++) crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320U : 0);
    }
    if(~crc != big_endian(chunk + n + 4)) return 0;
    off += n + 12;
    if(n && !memcmp(chunk, "IDAT", 4)) pixels = 1;
    if(!memcmp(chunk, "IEND", 4)) return pixels && !n && off == len;
  }
  return 0;
}

struct launcher_file {
  char path[550];
  const char *name;
  int (*valid)(const unsigned char *, size_t);
  unsigned char *damaged;
  size_t size;
  int repair;
};

static int
inspect_file(struct launcher_file *file) {
  int fd = open(file->path, O_NOFOLLOW | O_RDONLY | O_NONBLOCK);
  if(fd < 0) {
    if(errno != ENOENT) return -1;
    file->repair = 1;
    return 0;
  }
  struct stat st;
  if(fstat(fd, &st)) { int err = errno; close(fd); errno = err; return -1; }
  if(!S_ISREG(st.st_mode) || st.st_nlink != 1 || st.st_size < 0 || st.st_size > 4 * 1024 * 1024) {
    close(fd);
    errno = EINVAL;
    return -1;
  }
  file->size = (size_t)st.st_size;
  unsigned char *data = malloc(file->size + 1);
  if(!data) { close(fd); return -1; }
  size_t used = 0;
  while(used < file->size) {
    ssize_t n = read(fd, data + used, file->size - used);
    if(n < 0 && errno == EINTR) continue;
    if(n <= 0) { free(data); close(fd); return -1; }
    used += n;
  }
  close(fd);
  data[used] = 0;
  if(file->valid(data, used)) free(data);
  else { file->damaged = data; file->repair = 1; }
  return 0;
}

/* Keep desktop bundle validation distinct from installed PS5 file checks. */
void
launcher_assets(cJSON *out) {
  struct launcher_file files[] = {
    {.path = LAUNCHER_DIR "/sce_sys/param.json", .name = "params", .valid = valid_params},
    {.path = LAUNCHER_DIR "/sce_sys/icon0.png", .name = "icon", .valid = valid_icon},
  };
  for(size_t i = 0; i < sizeof(files)/sizeof(files[0]); i++) {
    struct launcher_file *file = &files[i];
#ifdef __PROSPERO__
    const char *state = inspect_file(file) ? "unavailable" :
                        !file->repair ? "ok" : file->damaged ? "invalid" : "missing";
    free(file->damaged);
#else
    const asset_t *a = asset_find(i ? "launcher/icon0.png" : "launcher/param.json");
    const char *state = !a ? "missing" : file->valid(a->data, a->size) ? "embedded" : "invalid";
#endif
    cJSON_AddStringToObject(out, file->name, state);
  }
}

static int
backup(int root, const struct launcher_file *file) {
  char name[80];
  for(int i = 1; i <= 100; i++) {
    snprintf(name, sizeof(name), "%s.%d.bak", file->name, i);
    int fd = openat(root, name, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if(fd < 0 && errno == EEXIST) continue;
    if(fd < 0) return -1;
    int ok = write(fd, file->damaged, file->size) == (ssize_t)file->size && !fsync(fd);
    if(close(fd) || !ok) { unlinkat(root, name, 0); return -1; }
    startup_log("Saved incompatible %s to %s", file->name, name);
    return 0;
  }
  return -1;
}

static int
restore_file(int root, const struct launcher_file *file) {
  char tmp[600], key[64];
  snprintf(key, sizeof(key), "launcher/%s", file->name);
  const asset_t *asset = asset_find(key);
  if(!asset || !file->valid(asset->data, asset->size)) {
    startup_log("Invalid embedded %s", key);
    return -1;
  }
  if(file->size && (root < 0 || backup(root, file))) {
    startup_log("Cannot back up %s, original kept", file->path);
    return -1;
  }
  if(snprintf(tmp, sizeof(tmp), "%s.XXXXXX", file->path) >= (int)sizeof(tmp)) return -1;
  int fd = mkstemp(tmp);
  if(fd < 0) return -1;
  int ok = write(fd, asset->data, asset->size) == (ssize_t)asset->size && !fchmod(fd, 0644);
  if(close(fd) || !ok || rename(tmp, file->path)) { unlink(tmp); return -1; }
  startup_log("Restored %s", file->path);
  return 0;
}

static int
ensure_directory(const char *path, mode_t mode) {
  struct stat st;
  if(!mkdir(path, mode)) return 0;
  if(errno == EEXIST && !lstat(path, &st) && S_ISDIR(st.st_mode)) return 0;
  startup_log("Cannot use launcher directory %s (errno %d)", path, errno);
  return -1;
}

int
launcher_install_mode(const char *title, int (*initialize)(void), int (*install_title)(void), int force) {
  char app_dir[460], sys[512];
  last_error = 0;
  if(strlen(title) >= sizeof(app_dir)) { last_error = EINVAL; return -1; }
  strcpy(app_dir, title);
  char *slash = strrchr(app_dir, '/');
  if(!slash || slash == app_dir) { last_error = EINVAL; return -1; }
  *slash = 0;
  snprintf(sys, sizeof(sys), "%s/sce_sys", title);
  if(ensure_directory(app_dir, 0700) || ensure_directory(title, 0755) || ensure_directory(sys, 0755)) {
    last_error = errno ? errno : -1;
    return -1;
  }

  struct launcher_file files[] = {
    {.name = "param.json", .valid = valid_params},
    {.name = "icon0.png", .valid = valid_icon},
  };
  const size_t count = sizeof(files) / sizeof(files[0]);
  int root = agent_open_root();
  struct stat st;
  int registered = root >= 0 && !fstatat(root, RECEIPT, &st, AT_SYMLINK_NOFOLLOW) && S_ISREG(st.st_mode);
  int result = LAUNCHER_FAILED, repair = 0;
  for(size_t i = 0; i < count; i++) {
    snprintf(files[i].path, sizeof(files[i].path), "%s/%s", sys, files[i].name);
    if(inspect_file(&files[i])) {
      last_error = errno ? errno : -1;
      startup_log("Cannot safely inspect %s", files[i].path);
      goto done;
    }
    if(files[i].repair) repair = 1;
  }
  /* A stale receipt does not authorize replacing another application's
   * manifest. Only repair unidentified damaged metadata we already owned. */
  if(files[0].damaged) {
    cJSON *json = cJSON_ParseWithLength((const char *)files[0].damaged, files[0].size);
    const char *id = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(json, "titleId"));
    int ours = id ? !strcmp(id, LAUNCHER_TITLE_ID) : registered;
    cJSON_Delete(json);
    if(!ours) {
      last_error = EEXIST;
      startup_log("Existing Media title cannot be identified as " LAUNCHER_TITLE_ID);
      goto done;
    }
  }
  if(registered && !repair && !force) {
    startup_log("Media shortcut previously registered");
    result = LAUNCHER_CACHED;
    goto done;
  }
  if(registered && unlinkat(root, RECEIPT, 0)) {
    last_error = errno;
    startup_log("Cannot reset launcher registration receipt (errno %d)", errno);
    goto done;
  }
  int err = initialize();
  if(err) {
    last_error = err;
    startup_log("sceAppInstUtilInitialize: 0x%08X", err);
    goto done;
  }
  for(size_t i = 0; i < count; i++) {
    errno = 0;
    if(files[i].repair && restore_file(root, &files[i])) {
      last_error = errno ? errno : -1;
      startup_log("Failed to restore %s (errno %d)", files[i].path, errno);
      goto done;
    }
  }
  if((err = install_title())) {
    last_error = err;
    startup_log("Registering " LAUNCHER_TITLE_ID " failed: 0x%08X", err);
    goto done;
  }
  startup_log("Media shortcut registered");
  int fd = root < 0 ? -1 : openat(root, RECEIPT, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
  if(fd >= 0) close(fd);
  else startup_log("Registration receipt unavailable, will retry on startup");
  result = LAUNCHER_REGISTERED;
done:
  if(result != LAUNCHER_FAILED) last_error = 0;
  for(size_t i = 0; i < count; i++) free(files[i].damaged);
  if(root >= 0) close(root);
  return result;
}

int
launcher_install(const char *title, int (*initialize)(void), int (*install_title)(void)) {
  return launcher_install_mode(title, initialize, install_title, 0);
}
