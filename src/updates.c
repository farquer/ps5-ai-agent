#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <mbedtls/base64.h>
#include <mbedtls/sha256.h>

#include "updates.h"

#define ELF_NAME "ps5-ai-agent.elf"
#define RELEASE_PATH "/farquer/ps5-ai-agent/releases/download/%s/" ELF_NAME
#define INDEX_NAME "index.json"

typedef struct {
  char tag[32], sha256[65];
  size_t bytes;
  int slot;
} release_t;

/* This published release is usable for offline verification before the first
 * successful API request. Never accept a digest supplied by the browser. */
static release_t latest = {"v0.4.2", "fdd8efb9eb95785c9d4f9a4dac402e17b76b85f936d883d8a466df1bdcd727fa",
                           1083232, 0};
static int checked;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static const char *const slots[] = {"a.elf", "b.elf", "c.elf"};

static const char *
string_field(const cJSON *obj, const char *name) {
  return cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(obj, name));
}

static int
stable(const char *tag) {
  if(!tag || strlen(tag) >= sizeof(latest.tag) || *tag++ != 'v') return 0;
  for(int i = 0; i < 3; ++i) {
    if(i && *tag++ != '.') return 0;
    size_t n = strspn(tag, "0123456789");
    if(!n || n > 8 || (*tag == '0' && n > 1)) return 0;
    tag += n;
  }
  return !*tag;
}

static int
metadata(release_t *rel, const char *tag, const char *digest, const cJSON *size) {
  if(!stable(tag) || !digest || strlen(digest) != 64 ||
     strspn(digest, "0123456789abcdef") != 64 || !cJSON_IsNumber(size) ||
     size->valuedouble != size->valueint || size->valueint < 64 ||
     size->valueint > (int)UPDATE_ELF_MAX) return -1;
  strcpy(rel->tag, tag);
  strcpy(rel->sha256, digest);
  rel->bytes = (size_t)size->valueint;
  return 0;
}

static cJSON *
parse(const char *data, size_t size) {
  if(!data || !size || memchr(data, 0, size) || strstr(data, "\\u0000")) return NULL;
  return cJSON_ParseWithLengthOpts(data, size + 1, NULL, 1);
}

static int
check_release(void) {
  https_result_t result = {0};
  cJSON *response = NULL;
  int status = 502;
  if(https_update_get(NULL, 0, &result)) goto done;
  if(result.status == 404) { status = 404; goto done; }
  if(result.status != 200 || result.size > UPDATE_META_MAX) goto done;
  response = parse(result.body, result.size);
  const char *tag = string_field(response, "tag_name");
  const cJSON *assets = cJSON_GetObjectItemCaseSensitive(response, "assets");
  if(!stable(tag) || !cJSON_IsFalse(cJSON_GetObjectItemCaseSensitive(response, "draft")) ||
     !cJSON_IsFalse(cJSON_GetObjectItemCaseSensitive(response, "prerelease")) ||
     !cJSON_IsArray(assets)) goto done;
  char url[160];
  snprintf(url, sizeof(url), "https://github.com" RELEASE_PATH, tag);
  const cJSON *asset;
  release_t candidate = {0};
  cJSON_ArrayForEach(asset, assets) {
    const char *name = string_field(asset, "name");
    if(!name || strcmp(name, ELF_NAME)) continue;
    const char *link = string_field(asset, "browser_download_url");
    const char *digest = string_field(asset, "digest");
    const char *state = string_field(asset, "state");
    if(candidate.bytes || !link || strcmp(link, url) || !state || strcmp(state, "uploaded") ||
       !digest || strncmp(digest, "sha256:", 7) ||
       metadata(&candidate, tag, digest + 7, cJSON_GetObjectItemCaseSensitive(asset, "size"))) goto done;
  }
  if(!candidate.bytes) goto done;
  latest = candidate;
  checked = 1;
  status = 200;
done:
  free(result.body);
  cJSON_Delete(response);
  return status;
}

/* ELF64, little endian, x86-64 ET_DYN, PT_LOAD & PT_DYNAMIC, no interpreter.
 * Read integers via memcpy to avoid unaligned access on arbitrary uploads. */
static int
valid_payload(const release_t *rel, const unsigned char *data, size_t size) {
  unsigned char digest[32];
  char hex[65];
  if(!data || size != rel->bytes || size < 64 || memcmp(data, "\177ELF\2\1\1", 7) ||
     (data[7] && data[7] != 9) || memcmp(data+16, "\3\0\76\0\1\0\0\0", 8) ||
     memcmp(data+52, "\100\0\70\0", 4)) return 0;
  uint64_t off;
  uint16_t count;
  memcpy(&off, data+32, 8);
  memcpy(&count, data+56, 2);
  if(off < 64 || off > size || count > (size - off) / 56) return 0;
  int load = 0, dynamic = 0;
  for(unsigned i = 0; i < count; ++i, off += 56) {
    uint32_t type;
    uint64_t start, bytes;
    memcpy(&type, data+off, 4);
    memcpy(&start, data+off+8, 8);
    memcpy(&bytes, data+off+32, 8);
    if(type == 3 || start > size || bytes > size-start) return 0;
    if(type == 1 && bytes) load = 1;
    if(type == 2 && bytes) dynamic = 1;
  }
  if(!load || !dynamic || mbedtls_sha256(data, size, digest, 0)) return 0;
  for(int i = 0; i < 32; ++i) snprintf(hex+i*2, 3, "%02x", digest[i]);
  return !strcmp(hex, rel->sha256);
}

static int
describe(cJSON *out, const char *key, const release_t *rel) {
  if(!rel->bytes) return 0;
  cJSON *item = cJSON_AddObjectToObject(out, key);
  return !(item && cJSON_AddStringToObject(item, "tag", rel->tag) &&
           cJSON_AddStringToObject(item, "sha256", rel->sha256) &&
           cJSON_AddNumberToObject(item, "size", rel->bytes) &&
           (rel == &latest || cJSON_AddStringToObject(item, "file", slots[rel->slot])));
}

/* Private directory and fixed names only. One spare slot permits atomic
 * publication of both retained versions even if staging is interrupted. */
static int
update_dir(int create) {
  int root = agent_open_root();
  if(root < 0) return -1;
  if(create && mkdirat(root, "updates", 0700) && errno != EEXIST) {
    close(root);
    return -1;
  }
  int dir = openat(root, "updates", O_DIRECTORY | O_NOFOLLOW | O_RDONLY);
  int error = errno;
  close(root);
  if(dir < 0) { errno = error; return -1; }
  struct stat st;
  if(fstat(dir, &st) || (st.st_mode & 077)) {
    close(dir);
    errno = EACCES;
    return -1;
  }
  return dir;
}

static int
private_file(const struct stat *st) {
  return S_ISREG(st->st_mode) && st->st_nlink == 1 && !(st->st_mode & 077);
}

static int
read_file(int dir, const char *name, void *buf, size_t limit) {
  int fd = openat(dir, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
  if(fd < 0) return errno == ENOENT ? 0 : -1;
  struct stat st;
  size_t n = 0;
  if(fstat(fd, &st) || !private_file(&st) || st.st_size < 1 || st.st_size > (off_t)limit) goto fail;
  while(n < (size_t)st.st_size) {
    ssize_t r = read(fd, (unsigned char *)buf+n, (size_t)st.st_size-n);
    if(r < 0 && errno == EINTR) continue;
    if(r <= 0) goto fail;
    n += (size_t)r;
  }
  close(fd);
  return (int)n;
fail:
  close(fd);
  return -1;
}

static int
read_index(int dir, release_t saved[2]) {
  char data[1024];
  int n = read_file(dir, INDEX_NAME, data, sizeof(data)-1);
  if(n <= 0) return n;
  data[n] = 0;
  cJSON *index = parse(data, (size_t)n);
  int ok = 0;
  for(int i = 0; i < 2; ++i) {
    cJSON *item = cJSON_GetObjectItemCaseSensitive(index, i ? "previous" : "current");
    if(i && !item) break;
    const char *file = string_field(item, "file");
    if(!file || metadata(saved+i, string_field(item, "tag"), string_field(item, "sha256"),
                         cJSON_GetObjectItemCaseSensitive(item, "size"))) goto done;
    int slot = 0;
    while(slot < 3 && strcmp(file, slots[slot])) slot++;
    if(slot == 3 || (i && slot == saved[0].slot)) goto done;
    saved[i].slot = slot;
  }
  ok = 1;
done:
  cJSON_Delete(index);
  return ok ? 0 : -1;
}

static int
store(int dir, const char *file, const void *data, size_t len) {
  char tmp[48];
  snprintf(tmp, sizeof(tmp), ".stage-%08x%08x", arc4random(), arc4random());
  int fd = openat(dir, tmp, O_WRONLY | O_NOFOLLOW | O_CREAT | O_EXCL, 0600);
  if(fd < 0) return -1;
  size_t n = 0;
  while(n < len) {
    ssize_t w = write(fd, (const unsigned char *)data+n, len-n);
    if(w < 0 && errno == EINTR) continue;
    if(w <= 0) break;
    n += (size_t)w;
  }
  int ok = n == len && !fsync(fd);
  if(close(fd)) ok = 0;
  struct stat st;
  if(ok) ok = !fstatat(dir, file, &st, AT_SYMLINK_NOFOLLOW) ? private_file(&st) : errno == ENOENT;
  if(ok && !renameat(dir, tmp, dir, file)) return 0;
  unlinkat(dir, tmp, 0);
  return -1;
}

static int
load_verified(int dir, const release_t *rel, unsigned char *data) {
  int len = read_file(dir, slots[rel->slot], data, rel->bytes);
  return len > 0 && valid_payload(rel, data, (size_t)len);
}

static int
stage(int dir, release_t saved[2], const unsigned char *data, unsigned char *scratch) {
  for(int i = 0; i < 2; ++i)
    if(saved[i].bytes && !load_verified(dir, saved+i, scratch)) return 503;
  if(!strcmp(saved[0].sha256, latest.sha256)) return 200;
  if(!strcmp(saved[1].sha256, latest.sha256)) return 409;
  release_t next = latest;
  while((saved[0].bytes && saved[0].slot == next.slot) ||
        (saved[1].bytes && saved[1].slot == next.slot)) next.slot++;
  int ok = !store(dir, slots[next.slot], data, next.bytes) && load_verified(dir, &next, scratch);
  if(!ok) return 503;
  cJSON *index = cJSON_CreateObject();
  char *json = NULL;
  if(index && !describe(index, "current", &next) && !describe(index, "previous", saved))
    json = cJSON_PrintUnformatted(index);
  cJSON_Delete(index);
  ok = json && !store(dir, INDEX_NAME, json, strlen(json));
  free(json);
  if(!ok) return 503;
  if(saved[1].bytes) unlinkat(dir, slots[saved[1].slot], 0);
  saved[1] = saved[0];
  saved[0] = next;
  return 200;
}

static int
send_bytes(cJSON *out, const unsigned char *data, size_t size) {
  size_t cap = (size+2)/3*4+1, n;
  unsigned char *encoded = malloc(cap);
  if(!encoded) return 500;
  int ok = !mbedtls_base64_encode(encoded, cap, &n, data, size) &&
           cJSON_AddStringToObject(out, "data", (char *)encoded);
  free(encoded);
  return ok ? 200 : 500;
}

static int
handle(const char *action, const cJSON *in, cJSON *out, int local) {
  int status = !strcmp(action, "status"), check = !strcmp(action, "check");
  int fetch = !strcmp(action, "download"), verify = !strcmp(action, "verify");
  int persist = !strcmp(action, "stage"), restore = !strcmp(action, "export");
  if(!status && !check && !fetch && !verify && !persist && !restore) return 404;
  if(persist && (!local || !cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(in, "approved")))) return 403;
  const char *hash = string_field(in, "sha256");
  const char *encoded = string_field(in, "data");
  if(cJSON_GetArraySize(in) != (status || check ? 0 : persist ? 3 : verify ? 2 : 1) ||
     (!status && !check && !hash) || ((verify || persist) && !encoded)) return 400;
  if(hash && !restore && strcmp(hash, latest.sha256)) return 409;
  if(check) {
    int rc = check_release();
    if(rc != 200) return rc;
  }
  if(fetch) {
    char path[128];
    snprintf(path, sizeof(path), RELEASE_PATH, latest.tag);
    https_result_t result = {0};
    int rc = 502;
    if(!https_update_get(path, latest.bytes, &result) && result.status == 200)
      rc = valid_payload(&latest, (unsigned char *)result.body, result.size) ?
           send_bytes(out, (unsigned char *)result.body, result.size) : 422;
    free(result.body);
    return rc;
  }

  int rc = 500, dir = -1;
  unsigned char *data = NULL, *scratch = NULL;
  if(encoded) {
    size_t len;
    if(strlen(encoded) != (latest.bytes+2)/3*4) return 422;
    if(!(data = malloc(latest.bytes))) return 500;
    rc = 422;
    if(mbedtls_base64_decode(data, latest.bytes, &len, (const unsigned char *)encoded, strlen(encoded)) ||
       !valid_payload(&latest, data, len)) goto done;
    if(verify) { rc = 200; goto done; }
  }
  dir = update_dir(persist);
  release_t saved[2] = {0};
  int unavailable = dir < 0 ? errno != ENOENT : read_index(dir, saved);
  if(restore || persist) {
    rc = 503;
    if(unavailable || dir < 0) goto done;
    if(restore) {
      const release_t *target = !strcmp(hash, saved[0].sha256) ? saved : saved+1;
      if(!target->bytes || strcmp(hash, target->sha256)) { rc = 409; goto done; }
      if(!(data = malloc(target->bytes))) goto done;
      if(load_verified(dir, target, data)) rc = send_bytes(out, data, target->bytes);
      goto done;
    }
    if(!(scratch = malloc(UPDATE_ELF_MAX))) goto done;
    rc = stage(dir, saved, data, scratch);
    if(rc != 200) goto done;
  }
  rc = 500;
  if(!cJSON_AddBoolToObject(out, "local", local) || !cJSON_AddBoolToObject(out, "checked", checked) ||
     !cJSON_AddBoolToObject(out, "storageError", unavailable) || describe(out, "latest", &latest)) goto done;
  if(!unavailable && (describe(out, "current", saved) || describe(out, "previous", saved+1))) goto done;
  rc = 200;
done:
  free(scratch);
  free(data);
  if(dir >= 0) close(dir);
  return rc;
}

int
updates_request(const char *action, const cJSON *in, cJSON *out, int local) {
  if(pthread_mutex_trylock(&lock)) return 429;
  int status = handle(action, in, out, local);
  pthread_mutex_unlock(&lock);
  return status;
}
