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
#ifdef __PROSPERO__
  return AGENT_DATA_DIR;
#else
  const char *root = getenv("PS5_AI_AGENT_DATA_DIR");

  if(!root || !*root) root = getenv("PS5_AI_DATA_DIR");
  if(!root || !*root) root = AGENT_DATA_DIR;
  return root;
#endif
}

int
profile_path(const provider_t *p, char *out, size_t size) {
  const char *root = agent_data_dir();
  if(root[0] != '/') return -1;
  if((size_t)snprintf(out, size, "%s/providers/%s", root, p->profile) >= size) return -1;
  return 0;
}

/* Only fixed application directories. Reject links at every component,
 * including when mkdir races another thread creating the same directory. */
static int
directory_tree(const char *path, int create) {
  char copy[1024];
  if(!path || path[0] != '/' || strlen(path) >= sizeof(copy)) { errno = EINVAL; return -1; }
  strcpy(copy,path);
  for(char *part = copy+1; ; ) {
    char *end = strchr(part,'/');
    if(end) *end = 0;
    struct stat st;
    if(lstat(copy,&st)) {
      if(!create || errno != ENOENT || (mkdir(copy,0700) && errno != EEXIST) || lstat(copy,&st)) return -1;
    }
    if(!S_ISDIR(st.st_mode)) { errno = ENOTDIR; return -1; }
    if(!end) return 0;
    *end = '/';
    part = end+1;
  }
}

int
agent_prepare_directory(const char *path) {
  return directory_tree(path,1);
}

/* Same-directory replacement. Never truncate a live file or reopen an
 * existing temporary name. Each target has a single writer under its lock. */
int
agent_write_private(const char *path, const char *text, size_t len) {
  char tmp[1200];
  int fd = -1;
  for(int i = 0; i < 16; i++) {
    int n = snprintf(tmp,sizeof(tmp),"%s.%ld.%d.tmp",path,(long)getpid(),i);
    if(n < 0 || (size_t)n >= sizeof(tmp)) return -1;
    fd = open(tmp,O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW,0600);
    if(fd >= 0 || errno != EEXIST) break;
  }
  if(fd < 0) return -1;
  struct stat st;
  if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 || (st.st_mode & 0777) != 0600) goto failed;
  for(size_t pos = 0; pos < len;) {
    ssize_t n = write(fd,text+pos,len-pos);
    if(n < 0 && errno == EINTR) continue;
    if(n <= 0) goto failed;
    pos += n;
  }
  if(fsync(fd)) goto failed;
  if(!close(fd) && !rename(tmp,path)) return 0;
  unlink(tmp);
  return -1;
failed:
  close(fd);
  unlink(tmp);
  return -1;
}

int
profile_read(const char *path, char **key, char **model) {
  struct stat st;
  cJSON *json, *item;
  char *data;
  char parent[1200];
  int ret = -1;

  *key = *model = NULL;
  if(strlen(path) >= sizeof(parent) || !strrchr(path,'/')) return -1;
  strcpy(parent,path);
  *strrchr(parent,'/') = 0;
  if(directory_tree(parent,0)) return errno == ENOENT ? 0 : -1;
  int fd = open(path,O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
  if(fd < 0) return errno == ENOENT ? 0 : -1;
  if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_nlink != 1 || (st.st_mode & 077) ||
     st.st_size <= 0 || st.st_size > 65536 || !(data = malloc((size_t)st.st_size+1))) {
    close(fd);
    return -1;
  }
  for(ssize_t pos = 0; pos < st.st_size;) {
    ssize_t n = read(fd,data+pos,st.st_size-pos);
    if(n < 0 && errno == EINTR) continue;
    if(n <= 0) { close(fd); free(data); return -1; }
    pos += n;
  }
  close(fd);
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
  char dir[1024];
  struct stat st;
  cJSON *json;
  char *text;


  if(strlen(path) >= sizeof(dir) || !strrchr(path,'/')) return -1;
  strcpy(dir, path);
  *strrchr(dir, '/') = 0;
  if(agent_prepare_directory(dir) || lstat(dir, &st) || !S_ISDIR(st.st_mode) || (st.st_mode & 077)) return -1;

  if(!(json = cJSON_CreateObject())) return -1;
  if(!cJSON_AddStringToObject(json,"key",key) || !cJSON_AddStringToObject(json,"model",model)) {
    cJSON_Delete(json);
    return -1;
  }
  text = cJSON_PrintUnformatted(json);
  cJSON_Delete(json);
  if(!text) return -1;
  int result = agent_write_private(path,text,strlen(text));
  free(text);
  return result;
}
