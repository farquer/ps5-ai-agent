#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "cJSON.h"
#include "agent.h"

const char *
agent_data_dir(void) {
  const char *root = getenv("PS5_AI_AGENT_DATA_DIR");

  if(!root || !*root) root = getenv("PS5_AI_DATA_DIR");
  if(!root || !*root) root = AGENT_DATA_DIR;
  return root;
}

int
profile_path(const provider_t *p, char *out, size_t size) {
  const char *root = agent_data_dir();
  if(root[0] != '/') return -1;
  if((size_t)snprintf(out, size, "%s/providers/%s", root, p->profile) >= size) return -1;
  return 0;
}

static int
mkdirs(char *path, mode_t mode) {
  for(char *s = path + 1; *s; s++) {
    if(*s != '/') continue;
    *s = 0;
    if(mkdir(path, mode) && errno != EEXIST) { *s = '/'; return -1; }
    *s = '/';
  }
  return mkdir(path, mode) && errno != EEXIST ? -1 : 0;
}

int
profile_read(const char *path, char **key, char **model) {
  struct stat st;
  cJSON *json, *item;
  char *data;
  FILE *f;
  int ret = -1;

  *key = *model = NULL;
  if(lstat(path, &st)) return errno == ENOENT ? 0 : -1;
  if(!S_ISREG(st.st_mode) || (st.st_mode & 077) || st.st_size > 65536) return -1;
  if(!(data = malloc((size_t)st.st_size + 1))) return -1;
  if(!(f = fopen(path, "rb"))) { free(data); return -1; }
  if(fread(data, 1, (size_t)st.st_size, f) != (size_t)st.st_size) { fclose(f); free(data); return -1; }
  fclose(f);
  data[st.st_size] = 0;

  if((json = cJSON_Parse(data)) && cJSON_IsObject(json)) {
    ret = 0;
    if((item = cJSON_GetObjectItem(json, "key")) && cJSON_IsString(item)) *key = strdup(item->valuestring);
    if((item = cJSON_GetObjectItem(json, "model")) && cJSON_IsString(item)) *model = strdup(item->valuestring);
  }
  cJSON_Delete(json);
  free(data);
  return ret;
}

int
profile_store(const char *path, const char *key, const char *model) {
  char dir[1024], tmp[1100];
  struct stat st;
  cJSON *json;
  char *text;
  size_t len;
  int fd, ok;

  if(strlen(path) >= sizeof(dir)) return -1;
  strcpy(dir, path);
  *strrchr(dir, '/') = 0;
  if(mkdirs(dir, 0700) || lstat(dir, &st) || !S_ISDIR(st.st_mode) || (st.st_mode & 077)) return -1;

  if(!(json = cJSON_CreateObject())) return -1;
  cJSON_AddStringToObject(json, "key", key);
  cJSON_AddStringToObject(json, "model", model);
  text = cJSON_PrintUnformatted(json);
  cJSON_Delete(json);
  if(!text) return -1;

  snprintf(tmp, sizeof(tmp), "%s/.profile-XXXXXX", dir);
  if((fd = mkstemp(tmp)) < 0) { free(text); return -1; }
  len = strlen(text);
  ok = fchmod(fd, 0600) == 0 && write(fd, text, len) == (ssize_t)len &&
       write(fd, "\n", 1) == 1 && fsync(fd) == 0;
  free(text);
  if(close(fd)) ok = 0;
  if(!ok || rename(tmp, path)) { unlink(tmp); return -1; }
  return 0;
}
