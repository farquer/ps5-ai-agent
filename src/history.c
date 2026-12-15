#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "history.h"

#define RECORD_OVERHEAD 100
#define ARCHIVE_MAX (80 + (VERSION_LIMIT - 1) * (TEXT_LIMIT + RECORD_OVERHEAD))
#define AUDIT_LIMIT 100
#define AUDIT_MAX (256U << 10)
#define AUDIT_NAME "audit.json"

/* Keep the existing backups/<target>.bak as the newest revision. The sibling
 * history/<target>.bak is an atomically replaced, bounded archive:
 * <target>.bak LF, then repeated <sha256> SP <time> SP <bytes> LF <text> LF.
 * Length framing preserves arbitrary UTF-8, CRLF, embedded lines and empty files.
 * No filenames, offsets or blob contents are supplied by the restoring client. */
static int
number(char **at, char delim, long limit, long *value) {
  if(**at < '0' || **at > '9') return 0;
  errno = 0;
  *value = strtol(*at, at, 10);
  if(errno || *value < 0 || *value > limit || **at != delim) return 0;
  (*at)++;
  return 1;
}

int
history_load(const char *name, const struct document *backup, struct history *history) {
  if(backup->text)
    history->items[history->count++] = (struct revision){backup->revision, backup->text, backup->st.st_mtime};
  int status = private_read(name, ARCHIVE_MAX, &history->storage);
  if(status == 404) return 200;
  if(status != 200) return 503;
  char *p = history->storage.text, *end = p + history->storage.st.st_size;
  size_t n = strlen(name);
  if((size_t)(end-p) <= n || memcmp(p, name, n) || p[n] != '\n') return 503;
  p += n + 1;
  unsigned records = 0;
  while(p < end) {
    if(++records >= VERSION_LIMIT || end-p < 65 || p[64] != ' ') return 503;
    char *id = p, digest[65];
    p[64] = 0;
    p += 65;
    long stamp, length;
    if(!number(&p, ' ', 253402300799L, &stamp) || !number(&p, '\n', TEXT_LIMIT, &length) ||
       end-p <= length || p[length] != '\n' ||
       digest_hex(p, (size_t)length, digest) || strcmp(digest, id)) return 503;
    p[length] = 0;
    /* An interrupted write may leave the old head in both places. */
    size_t i = 0;
    while(i < history->count && strcmp(history->items[i].revision, id)) i++;
    if(i == history->count)
      history->items[history->count++] = (struct revision){id, p, (time_t)stamp};
    p += length + 1;
  }
  return 200;
}

int
history_push(const char *name, const char *revision, const struct history *history) {
  if(!history->count) return 200;
  size_t cap = strlen(name)+2;
  for(size_t i = 0; i < history->count; i++) cap += strlen(history->items[i].text) + RECORD_OVERHEAD;
  if(cap > ARCHIVE_MAX+TEXT_LIMIT+RECORD_OVERHEAD) return 503;
  char *buf = malloc(cap);
  if(!buf) return 503;
  int status = 503;
  size_t used = (size_t)snprintf(buf, cap, "%s\n", name), count = 0;
  for(size_t i = 0; i < history->count && count < VERSION_LIMIT-1; i++) {
    const struct revision *item = &history->items[i];
    if(!strcmp(revision,item->revision)) continue;
    size_t len = strlen(item->text);
    int n = snprintf(buf+used, cap-used, "%s %ld %zu\n", item->revision, (long)item->timestamp, len);
    if(n < 0 || (size_t)n + len + 2 > cap-used || item->timestamp < 0 || item->timestamp > 253402300799L) goto done;
    used += (size_t)n;
    memcpy(buf+used,item->text,len);
    used += len;
    buf[used++] = '\n';
    count++;
  }
  buf[used] = 0;
  if(used <= ARCHIVE_MAX) status = private_replace(name, buf, &history->storage);
done:
  free(buf);
  return status;
}

int
history_list(const struct history *history, const char *revision, cJSON *out) {
  cJSON *versions = cJSON_AddArrayToObject(out, "versions");
  if(!versions || !cJSON_AddStringToObject(out, "revision", revision)) return 500;
  for(size_t i = 0; i < history->count; i++) {
    const struct revision *item = &history->items[i];
    cJSON *row = cJSON_CreateObject();
    if(!row || !cJSON_AddItemToArray(versions,row)) { cJSON_Delete(row); return 500; }
    if(!cJSON_AddStringToObject(row,"revision",item->revision) ||
       !cJSON_AddNumberToObject(row,"bytes",(double)strlen(item->text)) ||
       !cJSON_AddNumberToObject(row,"timestamp",(double)item->timestamp)) return 500;
  }
  return 200;
}

/* Only persist the five fields below. Never store request bodies, proposed
 * edits, model identifiers, authentication details or raw error messages. */
static const char *
field(const cJSON *obj, const char *name) {
  return cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(obj, name));
}

static cJSON *
audit_load(struct document *doc) {
  int status = private_read(AUDIT_NAME, AUDIT_MAX, doc);
  if(status == 404) return cJSON_CreateArray();
  if(status != 200) return NULL;
  cJSON *log = cJSON_ParseWithOpts(doc->text,NULL,1);
  if(!cJSON_IsArray(log) || cJSON_GetArraySize(log)>AUDIT_LIMIT) goto invalid;
  cJSON *row;
  cJSON_ArrayForEach(row,log) {
    const char *op = field(row,"operation");
    if(!cJSON_IsObject(row) || cJSON_GetArraySize(row)!=5 || !op ||
       (strcmp(op,"read") && strcmp(op,"write") && strcmp(op,"versions") &&
        strcmp(op,"version") && strcmp(op,"restore")) ||
       !field(row,"path") || !field(row,"scope") ||
       !cJSON_IsNumber(cJSON_GetObjectItemCaseSensitive(row,"timestamp")) ||
       !cJSON_IsNumber(cJSON_GetObjectItemCaseSensitive(row,"result"))) goto invalid;
  }
  return log;
invalid:
  cJSON_Delete(log);
  return NULL;
}

void
audit_record(const char *operation, const char *scope, const char *path, int status, cJSON *out, int agent) {
  /* Reject client-supplied junk paths, even on unsuccessful operations. */
  if(!audit_visible(scope,path,agent)) return;
  struct document doc = {0};
  cJSON *log = audit_load(&doc), *row = cJSON_CreateObject();
  char *raw = NULL;
  int ok = 0;
  if(!log || !row || !cJSON_InsertItemInArray(log,0,row)) { cJSON_Delete(row); goto done; }
  if(!cJSON_AddStringToObject(row,"operation",operation) ||
     !cJSON_AddStringToObject(row,"scope",scope) ||
     !cJSON_AddStringToObject(row,"path",path) ||
     !cJSON_AddNumberToObject(row,"timestamp",(double)time(NULL)) ||
     !cJSON_AddNumberToObject(row,"result",status)) goto done;
  if(cJSON_GetArraySize(log) > AUDIT_LIMIT) cJSON_DeleteItemFromArray(log,AUDIT_LIMIT);
  raw = cJSON_PrintUnformatted(log);
  ok = raw && strlen(raw)<=AUDIT_MAX && private_replace(AUDIT_NAME,raw,&doc)==200;
done:
  /* A logging failure cannot retroactively undo a successful filesystem write. */
  if(!ok) cJSON_AddBoolToObject(out,"auditUnavailable",1);
  free(raw);
  cJSON_Delete(log);
  free(doc.text);
}

int
audit_list(cJSON *out, int agent) {
  struct document doc = {0};
  cJSON *log = audit_load(&doc);
  free(doc.text);
  if(!log) return 503;
  for(cJSON *row = log->child, *next; row; row = next) {
    next = row->next;
    /* A revoked file grant also hides the old filename from future viewers. */
    if(!audit_visible(field(row,"scope"),field(row,"path"),agent))
      cJSON_Delete(cJSON_DetachItemViaPointer(log,row));
  }
  if(!cJSON_AddItemToObject(out,"entries",log)) { cJSON_Delete(log); return 500; }
  return 200;
}
