#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include <mbedtls/sha256.h>

#include "agent.h"
#include "skill_store.h"

#define ID_MAX 48
#define SKILL_LIMIT 16384
#define USER_LIMIT 8
#define HASH_SIZE 65

static const char *const builtin[] = {
  "ps5-app-localization", "ps5-console-report", "ps5-file-review", "ps5-storage-inventory"
};
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
/* One local review at a time. A LAN preview cannot replace the console's decision. */
static struct {
  char id[ID_MAX+1], hash[HASH_SIZE], revision[HASH_SIZE];
} pending;

typedef struct {
  int enabled;
  const char *source;
  char *text;
  char hash[HASH_SIZE], revision[HASH_SIZE];
} record_t;

static int
user_id(const char *id) {
  return !strncmp(id, "user-", 5);
}

static int
valid_id(const char *id) {
  if(!id) return 0;
  if(!user_id(id)) {
    for(size_t i = 0; i < sizeof(builtin)/sizeof(*builtin); i++)
      if(!strcmp(id, builtin[i])) return 1;
    return 0;
  }
  size_t n = strlen(id);
  if(n > ID_MAX || id[n-1] == '-' || strstr(id, "--")) return 0;
  for(size_t i = 5; i < n; i++)
    if(!(id[i] >= 'a' && id[i] <= 'z') && !(id[i] >= '0' && id[i] <= '9') && id[i] != '-') return 0;
  return 1;
}

/* Reject malformed UTF-8, control bytes and bidi overrides that can obscure the preview. */
static int
valid_text(const unsigned char *s, size_t n) {
  for(size_t i = 0; i < n;) {
    unsigned c = s[i++], cp, min, left;
    if(c < 128) {
      if(c == '\r' && i < n && s[i] == '\n') continue;
      if((c < 32 && c != '\n' && c != '\t') || c == 127) return 0;
      continue;
    }
    if(c >= 194 && c <= 223) { cp = c & 31; min = 128; left = 1; }
    else if(c >= 224 && c <= 239) { cp = c & 15; min = 2048; left = 2; }
    else if(c >= 240 && c <= 244) { cp = c & 7; min = 65536; left = 3; }
    else return 0;
    if(left > n-i) return 0;
    while(left--) {
      c = s[i++];
      if((c & 192) != 128) return 0;
      cp = (cp << 6) | (c & 63);
    }
    if(cp < min || cp < 160 || cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff) ||
       (cp >= 0x202a && cp <= 0x202e) || (cp >= 0x2066 && cp <= 0x2069)) return 0;
  }
  return 1;
}

/* A deliberately narrow front matter grammar. The body stays inert Markdown. */
static int
parse_document(const char *text, char id[ID_MAX+1]) {
  if(!text) return 0;
  size_t n = strlen(text);
  if(n > SKILL_LIMIT || !valid_text((const unsigned char *)text, n)) return 0;
  const char *line = text;
  for(int i = 0; i < 4; i++) {
    const char *end = strchr(line, '\n');
    if(!end) return 0;
    size_t size = (size_t)(end-line);
    if(size && line[size-1] == '\r') size--;
    if(i == 1) {
      if(size <= 6 || size > ID_MAX+6 || memcmp(line, "name: ", 6)) return 0;
      memcpy(id, line+6, size-6);
      id[size-6] = 0;
      if(!valid_id(id)) return 0;
    } else if(i == 2) {
      if(size <= 13 || size > 525 || memcmp(line, "description: ", 13) ||
         strspn(line+13, " \t") == size-13) return 0;
    } else if(size != 3 || memcmp(line, "---", 3)) return 0;
    line = end+1;
  }
  return line[strspn(line, " \t\r\n")] != 0;
}

static int
digest(const char *s, char out[HASH_SIZE]) {
  unsigned char bytes[32];
  if(mbedtls_sha256((const unsigned char *)s, strlen(s), bytes, 0)) return -1;
  for(size_t i = 0; i < sizeof(bytes); i++) snprintf(out+i*2, 3, "%02x", bytes[i]);
  return 0;
}

/* Never create skill state merely to inspect the built-in catalog.
 * -1 means no overrides yet, -2 means storage was unsafe or inaccessible. */
static int
open_store(int create) {
  int root = agent_open_root();
  if(root < 0) return -2;
  struct stat st;
  if(fstat(root, &st) || (st.st_mode & 022) ||
     (create && mkdirat(root, "skills", 0700) && errno != EEXIST)) {
    close(root);
    return -2;
  }
  int dir = openat(root, "skills", O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
  int err = errno;
  close(root);
  if(dir < 0) return !create && err == ENOENT ? -1 : -2;
  if(fstat(dir, &st) || !S_ISDIR(st.st_mode) || (st.st_mode & 077)) {
    close(dir);
    return -2;
  }
  return dir;
}

static int
safe_file(const struct stat *st) {
  return S_ISREG(st->st_mode) && st->st_nlink == 1 && !(st->st_mode & 077) &&
    st->st_size >= 2 && st->st_size <= SKILL_LIMIT+2;
}

/* A record is one ASCII enable flag, LF, then optional SKILL.md bytes.
 * For an unmodified built-in the empty body always follows the current ELF. */
static int
read_file(int dir, const char *id, record_t *doc) {
  char name[ID_MAX+8];
  struct stat st;
  snprintf(name, sizeof(name), "%s.skill", id);
  if(dir < 0) return 0;
  if(fstatat(dir, name, &st, AT_SYMLINK_NOFOLLOW)) return errno == ENOENT ? 0 : -1;
  if(!safe_file(&st)) return -1;
  int fd = openat(dir, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
  if(fd < 0) return -1;
  int result = -1;
  char *buf = NULL;
  if(fstat(fd, &st) || !safe_file(&st)) goto done;
  size_t size = (size_t)st.st_size, used = 0;
  buf = malloc(size+1);
  if(!buf) goto done;
  while(used <= size) {
    ssize_t count = read(fd, buf+used, size+1-used);
    if(count < 0 && errno == EINTR) continue;
    if(count < 0) goto done;
    if(count == 0) break;
    used += (size_t)count;
  }
  if(used != size || memchr(buf, 0, size) || (buf[0] != '0' && buf[0] != '1') || buf[1] != '\n') goto done;
  doc->enabled = buf[0] == '1';
  buf[size] = 0;
  if(size > 2) {
    doc->text = strdup(buf+2);
    if(!doc->text) goto done;
    doc->source = user_id(id) ? "user" : "override";
  } else if(user_id(id)) goto done;
  result = 0;
done:
  free(buf);
  close(fd);
  return result;
}

static int
load(int dir, const char *id, record_t *doc) {
  char path[96], parsed[ID_MAX+1];
  doc->enabled = 1;
  if(read_file(dir, id, doc)) return 500;
  if(!doc->text) {
    if(user_id(id)) { strcpy(doc->revision, "new"); return 404; }
    snprintf(path, sizeof(path), "skills/%s/SKILL.md", id);
    const asset_t *asset = asset_find(path);
    if(!asset || asset->size > SKILL_LIMIT || memchr(asset->data, 0, asset->size)) return 500;
    doc->source = "builtin";
    doc->text = strndup((const char *)asset->data, asset->size);
  }
  if(!parse_document(doc->text, parsed) || strcmp(parsed, id) || digest(doc->text, doc->hash)) return 500;
  snprintf(path, sizeof(path), "%s:%d:%s", doc->source, doc->enabled, doc->hash);
  return digest(path, doc->revision) ? 500 : 200;
}

static int
write_all(int fd, const char *s, size_t n) {
  while(n) {
    ssize_t count = write(fd, s, n);
    if(count < 0 && errno == EINTR) continue;
    if(count <= 0) return -1;
    n -= (size_t)count;
    s += count;
  }
  return 0;
}

static int
save(int dir, const char *id, int enabled, const char *text, int reset) {
  char name[ID_MAX+8], tmp[64];
  static unsigned serial;
  snprintf(name, sizeof(name), "%s.skill", id);
  if(reset) return !unlinkat(dir, name, 0) || errno == ENOENT ? 200 : 500;
  snprintf(tmp, sizeof(tmp), ".save-%ld-%u", (long)getpid(), ++serial);
  int fd = openat(dir, tmp, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
  if(fd < 0) return 500;
  int ok = !write_all(fd, enabled ? "1\n" : "0\n", 2) &&
           (!text || !write_all(fd, text, strlen(text))) && !fsync(fd);
  if(close(fd) || !ok || renameat(dir, tmp, dir, name)) {
    unlinkat(dir, tmp, 0);
    return 500;
  }
  return 200;
}

static int
describe(cJSON *out, const char *id, const record_t *doc) {
  return cJSON_AddStringToObject(out, "id", id) && cJSON_AddStringToObject(out, "source", doc->source) &&
    cJSON_AddBoolToObject(out, "enabled", doc->enabled) && cJSON_AddStringToObject(out, "text", doc->text) &&
    cJSON_AddStringToObject(out, "hash", doc->hash) && cJSON_AddStringToObject(out, "revision", doc->revision);
}

static int
append(cJSON *list, int dir, const char *id) {
  record_t doc = {0};
  int status = load(dir, id, &doc);
  if(status == 200) {
    cJSON *item = cJSON_CreateObject();
    if(!item || !describe(item, id, &doc) || !cJSON_AddItemToArray(list, item)) {
      cJSON_Delete(item);
      status = 500;
    }
  }
  free(doc.text);
  return status;
}

/* Optionally collect the catalog while enforcing the count limit. */
static int
users(int dir, cJSON *list) {
  if(dir < 0) return 0;
  int duplicate = dup(dir);
  if(duplicate < 0) return -1;
  DIR *entries = fdopendir(duplicate);
  if(!entries) { close(duplicate); return -1; }
  int count = 0;
  for(;;) {
    errno = 0;
    struct dirent *entry = readdir(entries);
    if(!entry) { if(errno) count = -1; break; }
    const char *name = entry->d_name;
    size_t n = strlen(name);
    if(n > ID_MAX+6 || n <= 6 || !user_id(name) || strcmp(name+n-6, ".skill")) continue;
    char id[ID_MAX+1];
    memcpy(id, name, n-6);
    id[n-6] = 0;
    if(!valid_id(id) || ++count > USER_LIMIT || (list && append(list, dir, id) != 200)) { count = -1; break; }
  }
  closedir(entries);
  return count;
}

static int
catalog(int dir, cJSON *out, int local) {
  cJSON *list = cJSON_AddArrayToObject(out, "skills");
  if(!list || !cJSON_AddBoolToObject(out, "local", local) || !cJSON_AddNumberToObject(out, "limit", SKILL_LIMIT)) return 500;
  for(size_t i = 0; i < sizeof(builtin)/sizeof(*builtin); i++) {
    int status = append(list, dir, builtin[i]);
    if(status != 200) return status;
  }
  return users(dir, list) < 0 ? 500 : 200;
}

static const char *
field(const cJSON *in, const char *name) {
  return cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(in, name));
}

static int
edit(int dir, const char *action, const cJSON *in, cJSON *out, int local) {
  int preview = !strcmp(action, "preview"), apply = !strcmp(action, "apply");
  int toggle = !strcmp(action, "toggle"), reset = !strcmp(action, "reset");
  if(!preview && !apply && !toggle && !reset) return 404;
  if(!preview && (!local || !cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in, "approved")))) return 403;

  char parsed[ID_MAX+1], hash[HASH_SIZE];
  const char *id = field(in, "id"), *text = field(in, "text");
  if(preview && local) pending.id[0] = 0;
  if(preview || apply) {
    if(!parse_document(text, parsed) || (id && strcmp(id, parsed))) return 422;
    if(preview) id = parsed;
    if(digest(text, hash)) return 500;
  }
  if(!valid_id(id)) return 422;
  record_t doc = {0};
  int status = load(dir, id, &doc);
  if(status == 404 && (preview || apply)) {
    int count = users(dir, NULL);
    status = count < 0 ? 500 : count >= USER_LIMIT ? 422 : 200;
  }
  if(status != 200) goto done;
  if(preview) {
    record_t candidate = {.enabled=doc.enabled, .source=user_id(id) ? "user" : "override"};
    candidate.text = (char *)text;
    strcpy(candidate.hash, hash);
    strcpy(candidate.revision, doc.revision);
    if(!describe(out, id, &candidate)) { status = 500; goto done; }
    if(local) {
      strcpy(pending.id, id);
      strcpy(pending.hash, hash);
      strcpy(pending.revision, doc.revision);
    }
    goto done;
  }
  const char *revision = field(in, "revision");
  if(!revision || strcmp(revision, doc.revision)) { status = 409; goto done; }
  if(apply) {
    const char *proof = field(in, "hash");
    if(!proof || strcmp(proof, hash) || strcmp(id, pending.id) ||
       strcmp(hash, pending.hash) || strcmp(revision, pending.revision)) { status = 409; goto done; }
  }
  const cJSON *enable = cJSON_GetObjectItemCaseSensitive(in, "enabled");
  if(toggle && !cJSON_IsBool(enable)) { status = 422; goto done; }
  int enabled = toggle ? cJSON_IsTrue(enable) : doc.enabled;
  const char *body = apply ? text : !strcmp(doc.source, "builtin") ? NULL : doc.text;
  int store = dir < 0 ? open_store(1) : dir;
  status = store < 0 ? 500 : save(store, id, enabled, body, reset);
  if(store >= 0 && store != dir) close(store);
  if(status == 200) {
    pending.id[0] = 0;
    cJSON_AddBoolToObject(out, "saved", 1);
  }
done:
  free(doc.text);
  return status;
}

int
skill_request(const char *action, const cJSON *in, cJSON *out, int local) {
  pthread_mutex_lock(&lock);
  int dir = open_store(0);
  int status = dir < -1 ? 500 : !strcmp(action, "list") ? catalog(dir, out, local) :
               edit(dir, action, in, out, local);
  if(dir >= 0) close(dir);
  pthread_mutex_unlock(&lock);
  return status;
}

char *
skill_prompt(const char *id) {
  if(!valid_id(id)) return NULL;
  pthread_mutex_lock(&lock);
  int dir = open_store(0);
  record_t doc = {0};
  int valid = dir >= -1 && load(dir, id, &doc) == 200 && doc.enabled;
  if(dir >= 0) close(dir);
  pthread_mutex_unlock(&lock);
  if(valid) return doc.text;
  free(doc.text);
  return NULL;
}
