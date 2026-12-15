#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/vfs.h>
#else
#include <sys/param.h>
#include <sys/mount.h>
#endif
#include <mbedtls/sha256.h>
#include "agent.h"
#include "console.h"
#include "history.h"
#include "policies.h"

#define PATH_CAP 1024
#define SCAN_LIMIT 1024
#define MAX_DEPTH 12
#define DIR_FLAGS (O_RDONLY | O_DIRECTORY | O_NOFOLLOW)
static pthread_mutex_t file_lock = PTHREAD_MUTEX_INITIALIZER;

void console_lock(void) { pthread_mutex_lock(&file_lock); }
void console_unlock(void) { pthread_mutex_unlock(&file_lock); }

int
console_valid_utf8(const unsigned char *p, size_t n) {
  for(size_t i = 0; i < n;) {
    unsigned c = p[i++], value, min;
    size_t tails;
    if(!c) return 0;
    if(c < 128) continue;
    if(c >= 194 && c <= 223) { tails = 1; min = 128; value = c & 31; }
    else if(c >= 224 && c <= 239) { tails = 2; min = 2048; value = c & 15; }
    else if(c >= 240 && c <= 244) { tails = 3; min = 65536; value = c & 7; }
    else return 0;
    if(tails > n-i) return 0;
    while(tails--) {
      if((p[i] & 192) != 128) return 0;
      value = (value << 6) | (p[i++] & 63);
    }
    if(value < min || value > 0x10ffff || (value >= 0xd800 && value <= 0xdfff)) return 0;
  }
  return 1;
}

static int
safe_name(const char *s) {
  size_t n = strlen(s);
  if(!n || *s == '.' || n > 255 || !console_valid_utf8((const unsigned char *)s, n)) return 0;
  for(; *s; s++) if((unsigned char)*s < 32 || *s == 127 || *s == '/' || *s == '\\') return 0;
  return 1;
}

static int
text_name(const char *s) {
  const char *ext = strrchr(s, '.');
  const char *const types[] = {".ini", ".cfg", ".conf", ".toml", ".json", ".yaml", ".yml", ".txt", ".md"};
  for(size_t i = 0; ext && i < sizeof(types)/sizeof(types[0]); i++)
    if(!strcasecmp(ext, types[i])) return 1;
  return 0;
}

static int
log_name(const char *name) {
  const char *ext = strrchr(name, '.');
  return ext && !strcasecmp(ext, ".log");
}

static void
add_access(cJSON *row, const char *path, off_t size) {
  cJSON_AddBoolToObject(row, "editable", size <= TEXT_LIMIT && text_name(path));
  if(size <= TEXT_LIMIT && log_name(path)) cJSON_AddBoolToObject(row, "readOnly", 1);
}

/* Walk from a pinned directory, never through a symlink. */
static int
directory(int parent, const char *name, int create) {
  int fd = openat(parent, name, DIR_FLAGS);
  if(fd < 0 && errno == ENOENT && create && (!mkdirat(parent, name, 0700) || errno == EEXIST))
    fd = openat(parent, name, DIR_FLAGS);
  return fd;
}

static int
absolute_dir(const char *path, int create) {
  char copy[PATH_CAP], *rest = NULL;
  if(!path || path[0] != '/' || strlen(path) >= sizeof(copy)) return -1;
  strcpy(copy, path);
  int fd = open("/", DIR_FLAGS);
  for(char *s = strtok_r(copy, "/", &rest); fd >= 0 && s; s = strtok_r(NULL, "/", &rest)) {
    int child = strcmp(s, ".") && strcmp(s, "..") ? directory(fd, s, create) : -1;
    close(fd);
    fd = child;
  }
  return fd;
}

int
agent_open_root(void) {
  return absolute_dir(agent_data_dir(), 1);
}

static int
workspace(void) {
  int root = agent_open_root();
  if(root < 0) return -1;
  int fd = directory(root, "workspace", 1);
  close(root);
  return fd;
}

static int
eligible(const struct stat *st) {
  return S_ISREG(st->st_mode) && st->st_nlink == 1;
}

/* A global opt-in covers ordinary homebrew settings, never this project's
 * data, executable files, or credential stores. Keep the narrow explicit
 * grants available to the manual editor when automation is off. */
static int
private_name(const char *path) {
  static const char *const deny[] = {"password","passwd","secret","credential","private","token",
    "session","cookie","login","auth","api_key","apikey","api-key","keychain","wallet","account",
    "ps5-ai-agent/","ps5-ai/","providers/","certs/","ssh/","keys/","key.json","keys.json",NULL};
  for(size_t i=0; deny[i]; i++) if(strcasestr(path,deny[i])) return 1;
  return 0;
}

static int
app_setting(const char *path) {
  const char *ext = strrchr(path,'.');
  return strchr(path,'/') && ext && text_name(path) && !private_name(path) &&
         strcasecmp(ext,".txt") && strcasecmp(ext,".md");
}

static int
app_root(void) {
#ifdef __PROSPERO__
  return absolute_dir("/data/homebrew",0);
#else
  char base[PATH_CAP];
  const char *mounts = getenv("PS5_AI_AGENT_TEST_MOUNTS");
  if(!mounts || !*mounts || snprintf(base,sizeof(base),"%s/data/homebrew",mounts) >= (int)sizeof(base)) return -1;
  return absolute_dir(base,0);
#endif
}

struct scan { unsigned seen; int partial; cJSON *files; int apps; int agent; int attachments; };

static void
scan_dir(int fd, const char *prefix, unsigned depth, struct scan *scan) {
  int copy = dup(fd);
  DIR *dir = copy >= 0 ? fdopendir(copy) : NULL;
  if(!dir) { if(copy >= 0) close(copy); scan->partial = 1; return; }
  struct dirent *e;
  while(1) {
    errno = 0;
    if(!(e = readdir(dir))) { if(errno) scan->partial = 1; break; }
    if(!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
    if(scan->seen >= SCAN_LIMIT) { scan->partial = 1; break; }
    scan->seen++;
    if(!safe_name(e->d_name)) continue;
    char path[PATH_CAP];
    struct stat st;
    if(snprintf(path, sizeof(path), "%s%s%s", prefix, *prefix ? "/" : "", e->d_name) >= (int)sizeof(path) ||
       fstatat(fd, e->d_name, &st, AT_SYMLINK_NOFOLLOW)) { scan->partial = 1; continue; }
    if((scan->apps || scan->agent) && private_name(path)) continue;
    if(S_ISDIR(st.st_mode)) {
      int sub = depth < MAX_DEPTH ? directory(fd, e->d_name, 0) : -1;
      if(sub < 0) { scan->partial = 1; continue; }
      scan_dir(sub, path, depth+1, scan);
      close(sub);
    } else if(eligible(&st) && (!scan->agent || ((text_name(path) || (scan->attachments && log_name(path))) && st.st_size <= TEXT_LIMIT)) &&
              (!scan->apps || app_setting(path)) &&
              policy_permits(scan->apps ? "app" : "workspace",path,0)) {
      cJSON *row = cJSON_CreateObject();
      if(scan->apps) cJSON_AddStringToObject(row,"scope","app");
      cJSON_AddStringToObject(row, "path", path);
      cJSON_AddNumberToObject(row, "bytes", st.st_size);
      add_access(row, path, st.st_size);
      cJSON_AddItemToArray(scan->files, row);
    }
  }
  closedir(dir);
}

/* Return the first configured fan location. If a higher-priority path is
 * inaccessible or unsafe, do not accidentally offer a lower-priority write. */
static int
fan_dir(char label[64]) {
  const char *base = "";
#ifndef __PROSPERO__
  base = getenv("PS5_AI_AGENT_TEST_MOUNTS");
  if(!base || !*base) return -1;
#endif
  for(int i = 0; i <= 8; i++) {
    char sub[32], path[PATH_CAP];
    if(i < 8) snprintf(sub, sizeof(sub), "/mnt/usb%d", i);
    else strcpy(sub, "/data");
    if(snprintf(path, sizeof(path), "%s%s", base, sub) >= (int)sizeof(path)) return -1;
    int fd = absolute_dir(path, 0);
    if(fd < 0) { if(errno == ENOENT) continue; return -1; }
    struct stat st;
    if(!fstatat(fd, "fan_control.ini", &st, AT_SYMLINK_NOFOLLOW)) {
      if(!eligible(&st)) { close(fd); return -1; }
      snprintf(label, 64, "%s/fan_control.ini", sub);
      return fd;
    }
    int missing = errno == ENOENT;
    close(fd);
    if(!missing) return -1;
  }
  return -1;
}

/* Takes ownership of the root descriptor. */
static int
relative_parent(int fd, const char *path, char leaf[256]) {
  char copy[PATH_CAP];
  if(fd < 0) return -1;
  if(!*path || *path == '/' || strlen(path) >= sizeof(copy)) { close(fd); return -1; }
  strcpy(copy, path);
  char *s = copy;
  for(unsigned depth = 0; fd >= 0; depth++) {
    char *slash = strchr(s, '/');
    if(slash) *slash = 0;
    if(!safe_name(s) || depth > MAX_DEPTH) break;
    if(!slash) {
      if(!text_name(s) && !log_name(s)) break;
      strcpy(leaf, s);
      return fd;
    }
    int next = directory(fd, s, 0);
    close(fd);
    fd = next;
    s = slash+1;
  }
  if(fd >= 0) close(fd);
  return -1;
}

/* Device-side grants name individual files relative to /data/homebrew.
 * This list can only be provisioned outside the web API. */
static int
granted_files(const char *wanted, char leaf[256], cJSON *inventory) {
  int parent = absolute_dir(agent_data_dir(), 0);
  if(parent < 0) return -1;
  int fd = openat(parent, "console-files.txt", O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
  close(parent);
  if(fd < 0) return -1;
  struct stat st;
  if(fstat(fd, &st) || !eligible(&st) || st.st_size > 65536) { close(fd); return -1; }
  if(st.st_mode & 022) {
    if(inventory) cJSON_AddBoolToObject(inventory, "grantPermissionsInvalid", 1);
    close(fd);
    return -1;
  }
  FILE *list = fdopen(fd, "r");
  if(!list) { close(fd); return -1; }
  char line[PATH_CAP], name[256];
  int found = -1;
  for(unsigned i = 0; i < 64 && fgets(line, sizeof(line), list); i++) {
    if(!strchr(line, '\n') && !feof(list)) break;
    line[strcspn(line, "\r\n")] = 0;
    const char *slash = strchr(line, '/');
    if(!slash || !strncasecmp(line, "ps5-ai-agent/", 13) || !strncasecmp(line, "ps5-ai/", 7) ||
       (wanted && strcmp(line, wanted))) continue;
    int dir = relative_parent(app_root(), line, name);
    if(dir < 0) continue;
    if(!fstatat(dir, name, &st, AT_SYMLINK_NOFOLLOW) && eligible(&st)) {
      if(wanted) {
        if(!leaf) { close(dir); found = 0; break; }
        strcpy(leaf, name);
        found = dir;
        break;
      }
      if(policy_agent_access(NULL) && app_setting(line)) { close(dir); continue; }
      if(!policy_permits("app",line,0)) { close(dir); continue; }
      cJSON *row = cJSON_CreateObject();
      cJSON_AddStringToObject(row, "scope", "app");
      cJSON_AddStringToObject(row, "path", line);
      cJSON_AddNumberToObject(row, "bytes", st.st_size);
      add_access(row, line, st.st_size);
      cJSON_AddItemToArray(cJSON_GetObjectItemCaseSensitive(inventory, "files"), row);
    }
    close(dir);
  }
  fclose(list);
  return found;
}

static int
inventory(cJSON *out, int agent, int attachments) {
  int fd = workspace();
  if(fd < 0) return 503;
  struct statfs fs;
  /* Reserved blocks can make the PS5's signed f_bavail negative. */
  if(!fstatfs(fd, &fs) && fs.f_bsize > 0 && fs.f_blocks > 0 &&
     (double)fs.f_bavail <= (double)fs.f_blocks)
    cJSON_AddNumberToObject(out, "availableBytes", fs.f_bavail > 0 ? (double)fs.f_bavail * fs.f_bsize : 0);
  else cJSON_AddNullToObject(out, "availableBytes");
  struct scan scan = { .agent = agent, .attachments = attachments, .files = cJSON_AddArrayToObject(out, "files") };
  scan_dir(fd, "", 0, &scan);
  if(agent || policy_agent_access(NULL)) {
    int home = app_root();
    if(home >= 0) {
      scan.seen = 0;
      scan.apps = 1;
      scan_dir(home,"",0,&scan);
      close(home);
    } else if(errno != ENOENT) scan.partial = 1;
  }
  if(!agent) granted_files(NULL, NULL, out);
  close(fd);
  cJSON_AddBoolToObject(out, "partial", scan.partial);
  char label[64];
  fd = fan_dir(label);
  if(fd >= 0) close(fd);
  if(fd >= 0 && policy_permits("fan",label,0)) cJSON_AddStringToObject(out, "fanConfig", label);
  else cJSON_AddNullToObject(out, "fanConfig");
  return 200;
}

static int
file_parent(const char *scope, const char *path, char leaf[256], int agent) {
  if(!strcmp(scope, "app")) {
    if((agent || policy_agent_access(NULL)) && app_setting(path)) return relative_parent(app_root(),path,leaf);
    return granted_files(path, leaf, NULL);
  }
  if(!strcmp(scope, "fan")) {
    char label[64];
    int fd = fan_dir(label);
    if(fd < 0) return -1;
    if(strcmp(label, path)) { close(fd); return -1; }
    strcpy(leaf, "fan_control.ini");
    return fd;
  }
  return relative_parent(workspace(), path, leaf);
}

int
audit_visible(const char *scope, const char *path, int agent) {
  if(!scope || !path || (strcmp(scope,"workspace") && strcmp(scope,"app") && strcmp(scope,"fan")) ||
     !policy_permits(scope,path,0)) return 0;
  char leaf[256];
  /* Apply the same discovery rules to names in chat as to attachments.
   * In ask mode the request authorizes discovery, never a manual grant. */
  if(agent && (private_name(path) || (!strcmp(scope,"app") && !app_setting(path)) ||
               (!strcmp(scope,"workspace") && !text_name(path) && !log_name(path)))) return 0;
  int parent = file_parent(scope,path,leaf,agent);
  if(parent < 0) return 0;
  struct stat st;
  int ok = !fstatat(parent,leaf,&st,AT_SYMLINK_NOFOLLOW) && eligible(&st);
  close(parent);
  return ok;
}

int
digest_hex(const char *data, size_t len, char out[65]) {
  unsigned char digest[32];
  if(mbedtls_sha256((const unsigned char *)data, len, digest, 0)) return -1;
  for(unsigned i = 0; i < sizeof(digest); i++) snprintf(out+2*i, 3, "%02x", digest[i]);
  return 0;
}

/* Each target gets one private file: "<sha256(scope:path)>.bak\n<sha256(text)>\n" + text.
 * Detect swapped or damaged backups even after restarting the service. */
#define BACKUP_NAME (64 + 4)
#define BACKUP_HEADER (BACKUP_NAME + 1 + 64 + 1)

static int
private_dir(const char *name, int create) {
  int root = agent_open_root();
  if(root < 0) return -1;
  int fd = directory(root, name, create);
  int err = errno;
  close(root);
  if(fd < 0) { errno = err; return -1; }
  struct stat st;
  if(fstat(fd, &st) || st.st_uid != geteuid() || (st.st_mode & 07777) != 0700) {
    close(fd);
    errno = EACCES;
    return -1;
  }
  return fd;
}

static int
backup_name(const char *scope, const char *path, char name[BACKUP_NAME+1]) {
  char key[PATH_CAP+16];
  int n = snprintf(key, sizeof(key), "%s:%s", scope, path);
  if(n < 0 || n >= (int)sizeof(key) || digest_hex(key, (size_t)n, name)) return -1;
  strcpy(name+64, ".bak");
  return 0;
}

/* Only annotate authorized inventory rows. Never enumerate or return raw backup
 * names. The full version and content checks still run at preview and restore. */
static void
mark_backup(int fd, cJSON *row, const char *scope, const char *path) {
  struct stat st;
  char name[BACKUP_NAME+1];
  if(path && !backup_name(scope,path,name) &&
     !fstatat(fd,name,&st,AT_SYMLINK_NOFOLLOW) && eligible(&st) &&
     st.st_uid == geteuid() && (st.st_mode & 07777) == 0600)
    cJSON_AddNumberToObject(row,"backedUpAt",(double)st.st_mtime);
}

static int
mark_history(cJSON *out) {
  int fd = private_dir("backups",0);
  if(fd < 0) return errno == ENOENT ? 200 : 503;
  cJSON *row;
  cJSON_ArrayForEach(row,cJSON_GetObjectItemCaseSensitive(out,"files")) {
    const char *scope = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(row,"scope"));
    mark_backup(fd,row,scope ? scope : "workspace",cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(row,"path")));
  }
  mark_backup(fd,out,"fan",cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(out,"fanConfig")));
  close(fd);
  return 200;
}

enum file_kind { TARGET, BACKUP, HISTORY };

static int
read_bounded(int parent, const char *leaf, enum file_kind kind, size_t limit, struct document *doc) {
  struct stat initial, *st = &doc->st;
  if(fstatat(parent, leaf, &initial, AT_SYMLINK_NOFOLLOW))
    return errno == ENOENT ? 404 : 500;
  if(!eligible(&initial)) return 422;
  int fd = openat(parent, leaf, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
  if(fd < 0) return kind == TARGET ? 404 : 503;
  int status = 422;
  size_t prefix = kind == BACKUP ? BACKUP_HEADER : 0;
  if(fstat(fd, st) || st->st_dev != initial.st_dev || st->st_ino != initial.st_ino || !eligible(st) ||
     st->st_size < (off_t)prefix || st->st_size > (off_t)(limit + prefix) ||
     (kind != TARGET && (st->st_uid != geteuid() || (st->st_mode & 07777) != 0600))) goto done;
  size_t len = st->st_size, n = 0;
  if(!(doc->text = malloc(len+1))) { status = 500; goto done; }
  while(n <= len) {
    ssize_t got = read(fd, doc->text+n, len+1-n);
    if(got < 0 && errno == EINTR) continue;
    if(got < 0) goto done;
    if(!got) break;
    n += got;
  }
  if(n != len) { status = 409; goto done; }
  if(!console_valid_utf8((unsigned char *)doc->text, len)) goto done;
  doc->text[len] = 0;
  if(kind != HISTORY && digest_hex(doc->text+prefix, len-prefix, doc->revision)) { status = 500; goto done; }
  if(kind == BACKUP) {
    char header[BACKUP_HEADER+1];
    if(snprintf(header, sizeof(header), "%s\n%s\n", leaf, doc->revision) != BACKUP_HEADER ||
       memcmp(doc->text, header, prefix)) goto done;
    memmove(doc->text, doc->text+prefix, len-prefix+1);
  }
  status = 200;
done:
  close(fd);
  if(status != 200) { free(doc->text); doc->text = NULL; }
  return status;
}

static int
read_text(int parent, const char *leaf, enum file_kind kind, struct document *doc) {
  return read_bounded(parent,leaf,kind,TEXT_LIMIT,doc);
}

int
private_read(const char *name, size_t limit, struct document *doc) {
  int dir = private_dir("history",0);
  if(dir < 0) return errno == ENOENT ? 404 : 503;
  int status = read_bounded(dir,name,HISTORY,limit,doc);
  close(dir);
  return status;
}

static char *
trim(char *s) {
  /* Match ps5-fan-control's parser, including which bytes count as space. */
  s += strspn(s, " \t\r\n");
  size_t n = strlen(s);
  while(n && strchr(" \t\r\n", s[n-1])) s[--n] = 0;
  return s;
}

/* Validate with the same units/ranges as ps5-fan-control. */
static int
fan_config_valid(const char *text) {
  const char *keys[] = {"enable", "show_status", "interval", "use_fahrenheit", "target_temperature", "xmb_target_temperature"};
  long value[] = {1, 0, 7, 0, -1, 0};
  unsigned seen = 0;
  char *copy = strdup(text), *rest = NULL;
  if(!copy) return 0;
  int ok = 0;
  for(char *line = strtok_r(copy, "\n", &rest); line; line = strtok_r(NULL, "\n", &rest)) {
    if(strlen(line) > 254) goto done;
    line = trim(line);
    if(!*line || *line == ';' || *line == '#' || *line == '[') continue;
    char *eq = strchr(line, '=');
    if(!eq) goto done;
    *eq = 0;
    char *key = trim(line), *s = trim(eq+1), *end;
    unsigned i = 0;
    while(i < 6 && strcmp(key, keys[i])) i++;
    if(i == 6 || (seen & (1U << i)) || !isdigit((unsigned char)*s)) goto done;
    seen |= 1U << i;
    errno = 0;
    value[i] = strtol(s, &end, 10);
    if(errno || *end) goto done;
  }
  long lo = value[3] ? 86 : 30, hi = value[3] ? 194 : 90;
  ok = seen && value[0] <= 1 && value[1] <= 1 && value[2] >= 1 && value[2] <= 3600 &&
       value[3] <= 1 && (value[4] == -1 || (value[4] >= lo && value[4] <= hi)) &&
       (!value[5] || (value[5] >= lo && value[5] <= hi));
done:
  free(copy);
  return ok;
}

static int
write_all(int fd, const char *text) {
  size_t len = strlen(text), n = 0;
  while(n < len) {
    ssize_t wrote = write(fd, text+n, len-n);
    if(wrote < 0 && errno == EINTR) continue;
    if(wrote <= 0) return -1;
    n += wrote;
  }
  return 0;
}

static int
usb_fixed_mode(int fd, const char *fan_path, const struct stat *old, const struct stat *staged) {
#ifdef __PROSPERO__
  /* PS5 Web File Manager src/fs_util.c lists these filesystems as lacking
   * Unix modes. Only omit a redundant chmod on an existing USB fan config. */
  if(!fan_path || strncmp(fan_path,"/mnt/usb",8) || fan_path[8] < '0' || fan_path[8] > '7' ||
     strcmp(fan_path+9,"/fan_control.ini") || !eligible(staged) ||
     staged->st_dev != old->st_dev || staged->st_uid != old->st_uid ||
     staged->st_gid != old->st_gid || staged->st_mode != old->st_mode || (old->st_mode & 07000))
    return 0;
  struct statfs fs;
  if(fstatfs(fd,&fs)) return 0;
  const char *type = fs.f_fstypename;
  return !strcmp(type,"exfat") || !strcmp(type,"exfatfs") || !strcmp(type,"msdosfs") ||
         !strcmp(type,"fat") || !strcmp(type,"vfat");
#else
  (void)fd; (void)fan_path; (void)old; (void)staged;
  return 0;
#endif
}

static int
stage_text(int parent, char tmp[48], const char *header, const char *text,
           const struct stat *old, const char *fan_path) {
  snprintf(tmp, 48, ".agent-%08x%08x", arc4random(), arc4random());
  int fd = openat(parent, tmp, O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW, 0600);
  if(fd < 0) return -1;
  int ok = !write_all(fd, header) && !write_all(fd, text);
  int fixed_mode = 0;
  struct stat now;
  if(ok && old) {
    ok = !fstat(fd, &now);
    if(ok) fixed_mode = usb_fixed_mode(fd,fan_path,old,&now);
    if(ok && (now.st_uid != old->st_uid || now.st_gid != old->st_gid))
      ok = !fchown(fd, old->st_uid, old->st_gid);
  }
  if(ok && !fixed_mode) ok = !fchmod(fd, old ? old->st_mode & 0777 : 0600);
  if(ok) ok = !fsync(fd);
  if(close(fd)) ok = 0;
  if(!ok) unlinkat(parent, tmp, 0);
  return ok ? 0 : -1;
}

static int
unchanged(int parent, const char *name, const struct document *old) {
#ifdef __APPLE__
#define FILE_CTIME st_ctimespec
#else
#define FILE_CTIME st_ctim
#endif
  struct stat st;
  if(fstatat(parent, name, &st, AT_SYMLINK_NOFOLLOW)) return !old->text && errno == ENOENT;
  return old->text && eligible(&st) && st.st_dev == old->st.st_dev && st.st_ino == old->st.st_ino &&
         st.st_size == old->st.st_size && st.FILE_CTIME.tv_sec == old->st.FILE_CTIME.tv_sec &&
         st.FILE_CTIME.tv_nsec == old->st.FILE_CTIME.tv_nsec;
}

/* Recheck the original authority (including device-side grants and active USB
 * mount) after staging. The backup directory must also still be pinned. */
static int
same_dir(int parent, int current) {
  struct stat expected, active;
  int same = current >= 0 && !fstat(parent, &expected) && !fstat(current, &active) &&
             expected.st_dev == active.st_dev && expected.st_ino == active.st_ino;
  if(current >= 0) close(current);
  return same;
}

int
private_replace(const char *name, const char *text, const struct document *old) {
  int dir = private_dir("history",1);
  if(dir < 0) return 503;
  int status = 503;
  char tmp[48];
  if(!stage_text(dir,tmp,"",text,NULL,NULL)) {
    if(!same_dir(dir,private_dir("history",0)) || !unchanged(dir,name,old)) status = 409;
    else if(!renameat(dir,tmp,dir,name)) status = 200;
    if(status != 200) unlinkat(dir,tmp,0);
  }
  close(dir);
  return status;
}

static int
check_commit(int parent, const char *leaf, const char *scope, const char *path,
             const struct document *old, int backups, const char *name, const struct document *previous, int agent) {
  char current_leaf[256];
  if(!same_dir(backups,private_dir("backups",0))) return 503;
  if(!unchanged(backups,name,previous) || !unchanged(parent,leaf,old) ||
     !same_dir(parent,file_parent(scope,path,current_leaf,agent)) || strcmp(leaf,current_leaf)) return 409;
  return policy_permits(scope,path,1) ? 200 : 403;
}

static int
replace_text(int parent, const char *leaf, const char *scope, const char *path,
             const struct document *old, const char *proposal, int backups,
             const char *name, const struct document *previous, const struct history *history, int agent) {
  char header[BACKUP_HEADER+1], tmp[48], saved[48];
  if(snprintf(header, sizeof(header), "%s\n%s\n", name, old->revision) != BACKUP_HEADER) return 503;
  if(stage_text(parent, tmp, "", proposal, &old->st, !strcmp(scope,"fan") ? path : NULL)) return 500;
  int status = 503;
  if(stage_text(backups, saved, header, old->text, NULL, NULL)) goto done;
  /* A stale source must not evict the oldest retained revision. Check again
   * after staging the archive, before the final backup and file renames. */
  status = check_commit(parent,leaf,scope,path,old,backups,name,previous,agent);
  if(status != 200) goto discard;
  status = history_push(name,old->revision,history);
  if(status != 200) goto discard;
  status = check_commit(parent,leaf,scope,path,old,backups,name,previous,agent);
  if(status != 200) goto discard;
  status = 503;
  if(renameat(backups, saved, backups, name)) goto discard;
  /* Never commit the proposed edit until the original is available for recovery. */
  if(!renameat(parent, tmp, parent, leaf)) { policy_written(); return 200; }
  status = 500;
  goto done;
discard:
  unlinkat(backups, saved, 0);
done:
  unlinkat(parent, tmp, 0);
  return status;
}

static int
add_document(cJSON *out, const struct document *doc) {
  return out && cJSON_AddStringToObject(out, "text", doc->text) &&
         cJSON_AddStringToObject(out, "revision", doc->revision);
}

/* Prevent accidental disclosure of common credentials during discovery.
 * This is a conservative filter, not a complete classifier of sensitive data. */
static int
has_credentials(const char *text) {
  static const char *const markers[] = {"PRIVATE KEY","Bearer ","password","passwd","api_key",
    "api-key","apiKey","client_secret","access_token","refresh_token","secret_key","authorization",
    "token=","token =", "\"token\"", "\"key\"", "sk-proj-","sk-ant-","ghp_",NULL};
  for(size_t i=0; markers[i]; i++) if(strcasestr(text,markers[i])) return 1;
  return 0;
}

static int
file_action(const cJSON *in, const char *action, cJSON *out, int agent) {
  int restoring = !strcmp(action,"restore"), writing = restoring || !strcmp(action,"write");
  int listing = !strcmp(action,"versions"), selecting = !strcmp(action,"version");
  const char *path = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in, "path"));
  const char *scope = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in, "scope"));
  if(!path || !scope || (strcmp(scope, "fan") && strcmp(scope, "workspace") && strcmp(scope, "app"))) return 400;
  int fan = !strcmp(scope, "fan"), backups = -1;
  int discovered = !strcmp(scope,"app") && app_setting(path) && policy_agent_access(NULL) &&
                   granted_files(path,NULL,NULL) < 0;
  int attachment = agent && !strcmp(action,"attachment");
  if(attachment && !cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in,"approved"))) return 403;
  if(agent && (private_name(path) || (log_name(path) && !attachment) || (!strcmp(scope,"app") && !app_setting(path)))) return 403;
  if(!agent && discovered && writing && policy_agent_access(NULL) != 2) return 403;
  char leaf[256], name[BACKUP_NAME+1];
  int parent = file_parent(scope, path, leaf,agent);
  if(parent < 0) return fan && writing ? 409 : 404;
  if(!policy_permits(scope,path,writing)) { close(parent); return 403; }
  struct document current = {0}, previous = {0}, saved = {0};
  struct history history = {0};
  int status = read_text(parent, leaf, TARGET, &current);
  if(status != 200) goto done;
  if((agent || discovered) && has_credentials(current.text)) { status = 403; goto done; }
  if(log_name(leaf)) {
    if(writing || listing || selecting) status = 403;
    else if(!cJSON_AddBoolToObject(out, "readOnly", 1) || !add_document(out, &current)) status = 500;
    goto done;
  }
  const char *proposal = NULL, *backup_revision = NULL;
  if(writing || selecting) {
    const char *expected = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in, "revision"));
    const cJSON *input = cJSON_GetObjectItemCaseSensitive(in, "text");
    proposal = cJSON_GetStringValue(input);
    backup_revision = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in, "backupRevision"));
    if(writing && !agent && !cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in, "approved"))) { status = 403; goto done; }
    if(!expected || ((restoring || selecting) ? (input || !backup_revision) : !proposal)) { status = 400; goto done; }
    if(strcmp(expected, current.revision)) { status = 409; goto done; }
  }
  if(backup_name(scope,path,name)) { status = 500; goto done; }
  backups = private_dir("backups",writing);
  int found = backups >= 0 ? read_text(backups, name, BACKUP, &previous) : (errno == ENOENT ? 404 : 503);
  if((found != 200 && found != 404) || (writing && backups < 0)) {
    if(writing || listing || selecting) { status = 503; goto done; }
    cJSON_AddBoolToObject(out, "backupUnavailable", 1);
  }
  if(writing || listing || selecting) {
    status = history_load(name,&previous,&history);
    if(status != 200) goto done;
    if(listing) { status = history_list(&history,current.revision,out); goto done; }
    if(restoring || selecting) {
      size_t i = 0;
      while(i < history.count && strcmp(backup_revision,history.items[i].revision)) i++;
      if(i == history.count) { status = 409; goto done; }
      proposal = history.items[i].text;
      if((agent || discovered) && has_credentials(proposal)) { status = 403; goto done; }
      if(selecting) {
        if(!cJSON_AddStringToObject(out,"text",proposal) ||
           !cJSON_AddStringToObject(out,"revision",backup_revision)) status = 500;
        goto done;
      }
    }
  }
  const struct document *result = &current, *backup = &previous;
  if(writing) {
    if((agent || discovered) && has_credentials(proposal)) { status = 403; goto done; }
    size_t len = strlen(proposal);
    if(len > TEXT_LIMIT || !console_valid_utf8((const unsigned char *)proposal, len) ||
       (fan && !fan_config_valid(proposal))) { status = 422; goto done; }
    if(strcmp(current.text, proposal)) {
      status = replace_text(parent, leaf, scope, path, &current, proposal, backups, name, &previous, &history, agent);
      if(status != 200) goto done;
      if(read_text(parent, leaf, TARGET, &saved) != 200 || strcmp(saved.text, proposal)) { status = 409; goto done; }
      result = &saved;
      backup = &current;
    }
  }
  if(!add_document(out, result) ||
     (!agent && backup->text && (!discovered || !has_credentials(backup->text)) &&
      !add_document(cJSON_AddObjectToObject(out, "backup"), backup))) status = 500;
done:
  free(history.storage.text);
  free(current.text);
  free(previous.text);
  free(saved.text);
  if(backups >= 0) close(backups);
  close(parent);
  return status;
}

int
console_request(const char *action, const cJSON *in, const char *raw, size_t size, cJSON **out) {
  /* cJSON represents strings as C strings; reject embedded NUL before using them. */
  if(!console_valid_utf8((const unsigned char *)raw, size)) return 400;
  for(size_t i = 0; i+1 < size; i++)
    if(raw[i] == '\\' && raw[++i] == 'u' && size-i >= 5 && !memcmp(raw+i, "u0000", 5)) return 400;
  if(!(*out = cJSON_CreateObject())) return 500;
  if(!strcmp(action, "health")) { console_telemetry(*out); return 200; }
  int agent = !strncmp(action,"agent/",6);
  if(agent) action += 6;
  int scan = !strcmp(action,"inventory");
  int audit = !strcmp(action,"audit");
  if(!scan && !audit && !(agent && !strcmp(action,"attachment")) && strcmp(action,"read") && strcmp(action,"write") &&
     strcmp(action,"versions") && strcmp(action,"version") && strcmp(action,"restore")) return 404;
  console_lock();
  int status;
  if(agent) {
    int access = policy_agent_access(in);
    if(access < 1 || (access < 2 && (!strcmp(action,"write") || !strcmp(action,"restore")))) {
      console_unlock();
      return access < 0 ? 409 : 403;
    }
  }
  if(scan) {
    int picker = agent && cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in,"picker"));
    status = inventory(*out,agent,picker);
    if(status == 200 && picker && cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in,"withHistory")))
      status = mark_history(*out);
  }
  else if(audit) status = audit_list(*out,agent);
  else {
    status = file_action(in,action,*out,agent);
    const char *scope = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in,"scope"));
    const char *path = cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in,"path"));
    audit_record(!strcmp(action,"attachment") ? "read" : action,scope,path,status,*out,agent);
  }
  console_unlock();
  return status;
}
