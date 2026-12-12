#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "agent.h"
#include "console.h"
#include "policies.h"

#define STATE_MAX (128U << 10)
#define FIELD(obj, name) cJSON_GetObjectItemCaseSensitive(obj, name)
#define STR(obj, name) cJSON_GetStringValue(FIELD(obj, name))
#define YES(obj, name) cJSON_IsTrue(FIELD(obj, name))

/* cJSON stops at embedded NUL. Check the complete wire representation first.
 * Bound the nesting before parsing to keep the console worker stack small. */
cJSON *
agent_parse_object(const char *bytes, size_t len) {
  if(!bytes || !len || !console_valid_utf8((const unsigned char *)bytes, len)) return NULL;
  int depth = 0, string = 0;
  for(size_t i = 0; i < len; i++) {
    char c = bytes[i];
    if(c == '"') string = !string;
    else if(string) {
      if((unsigned char)c < 32) return NULL;
      if(c == '\\' && ++i < len && len-i >= 5 && !memcmp(bytes+i, "u0000", 5)) return NULL;
    } else if(c == '{' || c == '[') {
      if(++depth > 48) return NULL;
    } else if(c == '}' || c == ']') depth--;
  }
  if(depth || string) return NULL;
  const char *end = NULL;
  cJSON *obj = cJSON_ParseWithLengthOpts(bytes, len, &end, 0);
  if(!cJSON_IsObject(obj)) goto bad;
  while(end < bytes+len && strchr(" \t\n\r", *end)) end++;
  if(end != bytes+len) goto bad;
  int n = 0;
  const cJSON *field;
  cJSON_ArrayForEach(field, obj) {
    if(++n > 256 || cJSON_GetObjectItem(obj, field->string) != field) goto bad;
  }
  return obj;
bad:
  cJSON_Delete(obj);
  return NULL;
}

static int
private_file(int fd, struct stat *s) {
  return !fstat(fd,s) && S_ISREG(s->st_mode) && s->st_nlink == 1 &&
         !(s->st_mode & 077) && s->st_size > 0 && s->st_size <= STATE_MAX;
}

/* Files are never web assets and are not inside the editable workspace. */
static cJSON *
read_state(const char *name, const char *defaults) {
  int root = agent_open_root();
  if(root < 0) return NULL;
  int fd = openat(root, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
  int missing = fd < 0 && errno == ENOENT;
  close(root);
  if(fd < 0) return missing ? cJSON_Parse(defaults) : NULL;
  struct stat st;
  char *buf = NULL;
  cJSON *obj = NULL;
  if(!private_file(fd,&st) || !(buf = malloc(st.st_size))) goto done;
  for(ssize_t pos = 0; pos < st.st_size;) {
    ssize_t n = read(fd,buf+pos,st.st_size-pos);
    if(n < 0 && errno == EINTR) continue;
    if(n <= 0) goto done;
    pos += n;
  }
  obj = agent_parse_object(buf,st.st_size);
done:
  close(fd);
  free(buf);
  return obj;
}

static int
write_state(const char *name, const cJSON *obj) {
  int root = agent_open_root();
  if(root < 0) return 503;
  int status = 503, fd = -1;
  char tmp[80];
  char *text = cJSON_PrintUnformatted(obj);
  if(!text) goto done;
  size_t len = strlen(text);
  if(len > STATE_MAX) { status = 413; goto done; }
  snprintf(tmp,sizeof(tmp),".%s.%ld.tmp",name,(long)getpid());
  /* Only one writer per state file. Clean a stale partial write after a crash. */
  if(unlinkat(root,tmp,0) && errno != ENOENT) goto done;
  fd = openat(root,tmp,O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW,0600);
  if(fd < 0) goto done;
  for(size_t pos = 0; pos < len;) {
    ssize_t n = write(fd,text+pos,len-pos);
    if(n < 0 && errno == EINTR) continue;
    if(n <= 0) goto cleanup;
    pos += n;
  }
  if(fsync(fd)) goto cleanup;
  int err = close(fd);
  fd = -1;
  if(err || renameat(root,tmp,root,name)) goto cleanup;
  (void)fsync(root);
  status = 200;
  goto done;
cleanup:
  if(fd >= 0) close(fd);
  unlinkat(root,tmp,0);
done:
  free(text);
  close(root);
  return status;
}

static int
revision(const cJSON *obj) {
  const cJSON *r = FIELD(obj,"revision");
  return cJSON_IsNumber(r) && r->valuedouble == r->valueint && r->valueint >= 0 &&
         r->valueint < 2147483646 ? r->valueint : -1;
}

static int
copy_fields(cJSON *to, const cJSON *from, const char *const *names) {
  for(; *names; names++) {
    cJSON *field = cJSON_Duplicate(FIELD(from,*names),1);
    if(!field || !cJSON_AddItemToObject(to,*names,field)) {
      cJSON_Delete(field);
      return 0;
    }
  }
  return 1;
}

static pthread_mutex_t gate = PTHREAD_MUTEX_INITIALIZER;
static cJSON *policy;
static time_t until;
static const char *const settings[] = {"scope","directory","readOnly","allowAI","access",NULL};
static const char initial[] = "{\"revision\":0,\"scope\":\"all\",\"directory\":\"\","
                              "\"readOnly\":false,\"allowAI\":true,\"access\":\"once\"}";

static int
valid_settings(const cJSON *obj) {
  const char *scope = STR(obj,"scope"), *dir = STR(obj,"directory"), *access = STR(obj,"access");
  if(!scope || !dir || !access || !cJSON_IsBool(FIELD(obj,"readOnly")) ||
     !cJSON_IsBool(FIELD(obj,"allowAI")) || (strcmp(access,"once") && strcmp(access,"session"))) return 0;
  if(strcmp(scope,"workspace") && strcmp(scope,"app"))
    return (!strcmp(scope,"all") || !strcmp(scope,"fan")) && !*dir;
  if(strlen(dir) >= 1024) return 0;
  size_t segment = 0;
  for(; *dir; dir++) {
    if(*dir == '/') {
      if(!segment || !dir[1]) return 0;
      segment = 0;
    } else if((!segment && *dir == '.') || (unsigned char)*dir < 32 ||
              *dir == 127 || *dir == '\\' || ++segment > 255) return 0;
  }
  return 1;
}

/* Cache only the validated policy. All changes go through the local API.
 * A malformed file is never interpreted as a fresh default policy. */
static int
load_policy(void) {
  if(policy) return 1;
  policy = read_state("policy.json",initial);
  if(policy && valid_settings(policy) && revision(policy) >= 0 && cJSON_GetArraySize(policy) == 6) return 1;
  cJSON_Delete(policy);
  policy = NULL;
  return 0;
}

static time_t
now(void) {
  struct timespec ts;
  return clock_gettime(CLOCK_MONOTONIC,&ts) ? -1 : ts.tv_sec;
}

static int
remaining(void) {
  time_t n = now();
  if(n < 0 || until <= n) until = 0;
  return until ? (int)(until-n) : 0;
}

int
policy_permits(const char *scope, const char *path, int write) {
  pthread_mutex_lock(&gate);
  int ok = 0;
  if(scope && path && load_policy()) {
    const char *s = STR(policy,"scope"), *d = STR(policy,"directory");
    ok = (!strcmp(s,"all") || !strcmp(s,scope)) &&
         (!*d || (!strncmp(d,path,strlen(d)) && path[strlen(d)] == '/')) &&
         (!write || !YES(policy,"readOnly") || remaining());
  }
  pthread_mutex_unlock(&gate);
  return ok;
}

/* Sleep can stop the monotonic clock. Drop the process-only grant on wake
 * before accepting new work, even if the settings volume is unavailable. */
void
policy_revoke_temporary(void) {
  pthread_mutex_lock(&gate);
  until = 0;
  pthread_mutex_unlock(&gate);
}

int
policy_ai(void) {
  pthread_mutex_lock(&gate);
  int ok = load_policy() && YES(policy,"allowAI");
  pthread_mutex_unlock(&gate);
  return ok;
}

/* Caller holds the same console lock across authorization, replacement and
 * consumption. A stale revision or failed write never consumes the grant. */
void
policy_written(void) {
  pthread_mutex_lock(&gate);
  if(policy && !strcmp(STR(policy,"access"),"once")) until = 0;
  pthread_mutex_unlock(&gate);
}

int
policy_request(const char *action, const cJSON *in, cJSON *out, int local) {
  int set = !strcmp(action,"set"), grant = !strcmp(action,"grant"), revoke = !strcmp(action,"revoke");
  if(!set && !grant && !revoke && strcmp(action,"get")) return 404;
  int change = set || grant || revoke;
  if(change && (!local || !YES(in,"approved"))) return 403;
  if(change) console_lock();
  pthread_mutex_lock(&gate);
  int status = 503;
  if(!load_policy()) goto done;
  int rev = revision(policy);
  if(change) {
    if(revision(in) != rev) { status = 409; goto done; }
    if(revoke) until = 0; /* Revocation is immediate, even on a full disk. */
    if(set && !valid_settings(in)) { status = 400; goto done; }
    if(grant && (!YES(policy,"readOnly") || remaining())) { status = 409; goto done; }
    time_t n = now();
    if(grant && n < 0) goto done;
    /* A grant/revoke advances the persisted revision, never the grant itself.
     * Replayed approvals cannot unlock the console after expiry or restart. */
    cJSON *fresh = cJSON_CreateObject();
    if(!fresh || !copy_fields(fresh,set ? in : policy,settings) ||
       !cJSON_AddNumberToObject(fresh,"revision",rev+1)) {
      cJSON_Delete(fresh);
      goto done;
    }
    status = write_state("policy.json",fresh);
    if(status != 200) { cJSON_Delete(fresh); goto done; }
    cJSON_Delete(policy);
    policy = fresh;
    until = grant ? n + 1800 : 0;
  }
  int left = remaining();
  status = copy_fields(out,policy,settings) &&
           cJSON_AddNumberToObject(out,"revision",revision(policy)) &&
           cJSON_AddBoolToObject(out,"local",local) &&
           cJSON_AddNumberToObject(out,"grantSeconds",left) &&
           cJSON_AddBoolToObject(out,"writable",!YES(policy,"readOnly") || left) ? 200 : 500;
done:
  pthread_mutex_unlock(&gate);
  if(change) console_unlock();
  return status;
}

/* An explicitly shared notebook, never populated from the file editor, API
 * profiles, diagnostics or the provider connection test. */
static const char empty[] = "{\"project\":\"\",\"preferences\":\"\",\"remember\":false,\"turns\":[],\"revision\":0}";
static const char *const fields[] = {"project","preferences","remember","turns",NULL};
static pthread_mutex_t notebook = PTHREAD_MUTEX_INITIALIZER;

static int
plain(const char *s, size_t size) {
  if(!s || strlen(s) > size) return 0;
  static const char *const markers[] = {"Bearer ","sk-proj-","sk-ant-","-----BEGIN PRIVATE KEY",
                                         "api_key=","api_key:","x-api-key:","ghp_","github_pat_",NULL};
  for(size_t i = 0; markers[i]; i++) if(strcasestr(s,markers[i])) return 0;
  for(const char *p = s; (p = strstr(p,"sk-")); p += 3)
    if(strcspn(p+3," \t\r\n\"'") >= 16) return 0;
  return 1;
}

static int
valid_memory(const cJSON *in) {
  const cJSON *turns = FIELD(in,"turns"), *turn;
  if(!plain(STR(in,"project"),4096) || !plain(STR(in,"preferences"),2048) ||
     !cJSON_IsBool(FIELD(in,"remember")) || !cJSON_IsArray(turns) ||
     cJSON_GetArraySize(turns) > (YES(in,"remember") ? 12 : 0)) return 0;
  cJSON_ArrayForEach(turn,turns) {
    if(!cJSON_IsObject(turn) || cJSON_GetArraySize(turn) != 2 ||
       !plain(STR(turn,"user"),4096) || !plain(STR(turn,"assistant"),16384)) return 0;
  }
  return 1;
}

int
memory_request(const char *action, const cJSON *in, cJSON *out) {
  int clear = !strcmp(action,"clear"), save = !strcmp(action,"save");
  if(!clear && !save && strcmp(action,"get")) return 404;
  if((clear || save) && !YES(in,"approved")) return 403;
  if(save && !valid_memory(in)) return 422;
  pthread_mutex_lock(&notebook);
  cJSON *old = read_state("memory.json",empty), *reset = NULL;
  int status = 503;
  if(!old || cJSON_GetArraySize(old) != 5 || !valid_memory(old) || revision(old) < 0) goto done;
  int rev = revision(old);
  if((clear || save) && revision(in) != rev) { status = 409; goto done; }
  if(clear) reset = cJSON_Parse(empty);
  if(!copy_fields(out,clear ? reset : save ? in : old,fields) ||
     !cJSON_AddNumberToObject(out,"revision",rev + (clear || save))) goto done;
  status = clear || save ? write_state("memory.json",out) : 200;
done:
  cJSON_Delete(reset);
  cJSON_Delete(old);
  pthread_mutex_unlock(&notebook);
  return status;
}
