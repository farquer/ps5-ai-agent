#include <sys/stat.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#ifdef __PROSPERO__
#include <dlfcn.h>
#endif
#include <mbedtls/base64.h>
#include "device.h"
#include "diagnostics.h"
#include "console.h"
#include "policies.h"

#define MAX_IMAGE (4u*1024*1024)
#define DIR_FLAGS (O_RDONLY|O_DIRECTORY|O_NOFOLLOW)
#define FIELD(o,k) cJSON_GetObjectItemCaseSensitive(o,k)
#define STRING(o,k) cJSON_GetStringValue(FIELD(o,k))

/* An OpenAI-compatible transport does not imply image support. Only reviewed
 * image-input model IDs are eligible. Never infer this from an arbitrary alias. */
int
device_vision(const char *provider, const char *model) {
  static const struct { const char *name, *ids; } known[] = {
    {"OpenAI / Codex"," gpt-4o gpt-4o-mini gpt-4.1 gpt-4.1-mini gpt-4.1-nano gpt-5 gpt-5-mini gpt-5-nano gpt-5.1 gpt-5.2 gpt-5.4 gpt-5-codex gpt-5.1-codex gpt-5.2-codex gpt-5.3-codex o3 o4-mini "},
    {"Claude"," claude-sonnet-4-6 claude-opus-4-6 claude-opus-4-5 claude-sonnet-4-5 claude-haiku-4-5 claude-sonnet-4-5-20250929 claude-sonnet-4-20250514 claude-opus-4-20250514 claude-haiku-4-5-20251001 "},
    {"Grok"," grok-2-vision-1212 grok-4-0709 grok-4-fast-reasoning grok-4-fast-non-reasoning "},
    {"Zhipu GLM"," glm-4v glm-4v-plus glm-4v-flash glm-4.1v-thinking-flash glm-4.1v-thinking-plus glm-4.5v glm-4.6v glm-4.6v-flash glm-4.6v-flashx "},
    {"Qwen / DashScope"," qwen-vl-plus qwen-vl-max qwen3-vl-plus qwen3-vl-flash "},
    {"Kimi"," moonshot-v1-8k-vision-preview moonshot-v1-32k-vision-preview moonshot-v1-128k-vision-preview kimi-k2.5 "},
    {"豆包 / Ark"," doubao-1-5-vision-pro-32k-250115 doubao-seed-1-6-250615 doubao-seed-1-6-vision-250815 "},
    {"OpenRouter"," openai/gpt-4o openai/gpt-4o-mini openai/gpt-4.1 anthropic/claude-sonnet-4.5 google/gemini-2.5-flash google/gemini-2.5-pro "}
  };
  if(!provider || !model || !*model || strlen(model)>128 || strchr(model,' ')) return 0;
  char needle[132];
  snprintf(needle,sizeof(needle)," %s ",model);
  for(size_t i=0;i<sizeof(known)/sizeof(known[0]);i++)
    if(!strcmp(provider,known[i].name)) return strstr(known[i].ids,needle)!=NULL;
  return 0;
}

static int
picture(const unsigned char *data, size_t n) {
  if(n<16) return 0;
  if(!memcmp(data,"\xff\xd8\xff",3) && !memcmp(data+n-2,"\xff\xd9",2)) return 1;
  if(!memcmp(data,"\x89PNG\r\n\x1a\n",8) && !memcmp(data+n-8,"IEND\xae\x42\x60\x82",8)) return 2;
  return 0;
}

int
device_image_valid(const char *url) {
  int type = !strncmp(url,"data:image/jpeg;base64,",23) ? 1 :
             !strncmp(url,"data:image/png;base64,",22) ? 2 : 0;
  if(!type) return 0;
  const unsigned char *b64=(const unsigned char *)url+(type==1 ? 23 : 22);
  size_t size=strlen((const char *)b64), n=0;
  if(!size || size>(MAX_IMAGE+2)/3*4 || size%4) return 0;
  unsigned char *data=malloc(size/4*3);
  if(!data) return 0;
  int ok=!mbedtls_base64_decode(data,size/4*3,&n,b64,size) && n<=MAX_IMAGE && picture(data,n)==type;
  free(data);
  return ok;
}

static int
standby(void) {
#ifdef __PROSPERO__
  void *module=dlopen("libSceSystemService.sprx",RTLD_NOW|RTLD_LOCAL);
  if(!module) return 501;
  int (*enter)(int)=dlsym(module,"sceSystemStateMgrEnterStandby");
  int status=!enter ? 501 : enter(0)<0 ? 503 : 200;
  dlclose(module);
  return status;
#else
  return 501;
#endif
}

/* One foreground capture request. Never accept a client path, timestamp or
 * gallery index. The user takes a new still with Create after arming. */
static struct {
  char token[33], provider[64], model[129];
  struct timespec start, deadline;
  int revision;
} capture;

static struct timespec
modified(const struct stat *st) {
#ifdef __APPLE__
  return st->st_mtimespec;
#else
  return st->st_mtim;
#endif
}

static int
compare_time(struct timespec a, struct timespec b) {
  if(a.tv_sec != b.tv_sec) return a.tv_sec > b.tv_sec ? 1 : -1;
  return (a.tv_nsec > b.tv_nsec) - (a.tv_nsec < b.tv_nsec);
}

struct latest {
  struct timespec start;
  struct timespec now;
  int fd, unsupported;
  unsigned entries;
  struct stat st;
};

static void
scan(int dir, unsigned depth, struct latest *best) {
  DIR *list=fdopendir(dir);
  if(!list) { close(dir); return; }
  struct dirent *e;
  while(best->entries<8192 && (e=readdir(list))) {
    if(e->d_name[0]=='.') continue;
    best->entries++;
    struct stat st;
    if(fstatat(dir,e->d_name,&st,AT_SYMLINK_NOFOLLOW)) continue;
    if(S_ISDIR(st.st_mode) && depth<6) {
      int sub=openat(dir,e->d_name,DIR_FLAGS);
      if(sub>=0) scan(sub,depth+1,best);
      continue;
    }
    const char *ext=strrchr(e->d_name,'.');
    if(!ext || !S_ISREG(st.st_mode) || st.st_nlink!=1 || compare_time(modified(&st),best->start)<=0 ||
       compare_time(modified(&st),best->now)>0 || st.st_size<16 || strcasestr(e->d_name,"thumb")) continue;
    if(!strcasecmp(ext,".jxr")) best->unsupported=415;
    if(strcasecmp(ext,".jpg") && strcasecmp(ext,".jpeg") && strcasecmp(ext,".png")) continue;
    if(st.st_size>MAX_IMAGE) { best->unsupported=413; continue; }
    if(best->fd>=0) {
      int order=compare_time(modified(&best->st),modified(&st));
      if(order>0 || (!order && best->st.st_size>=st.st_size)) continue;
    }
    int fd=openat(dir,e->d_name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0) continue;
    if(best->fd>=0) close(best->fd);
    best->fd=fd;
    best->st=st;
  }
  closedir(list);
}

int
device_fresh_image(struct timespec start, cJSON *out) {
#ifdef __PROSPERO__
  int fd=open("/",DIR_FLAGS);
#else
  const char *root=getenv("PS5_AI_AGENT_TEST_MOUNTS");
  int fd=root && *root ? open(root,DIR_FLAGS) : -1;
#endif
  const char *parts[]={"user","av_contents","photo"};
  for(unsigned i=0;fd>=0 && i<3;i++) {
    int child=openat(fd,parts[i],DIR_FLAGS);
    close(fd);
    fd=child;
  }
  if(fd<0) return errno==ENOENT ? 200 : 503;
  struct latest best={.start=start,.fd=-1};
  if(clock_gettime(CLOCK_REALTIME,&best.now)) { close(fd); return 503; }
  scan(fd,0,&best);
  if(best.fd<0) return best.unsupported ? best.unsupported : 200;
  struct stat st;
  size_t bytes=(size_t)best.st.st_size, used=0;
  unsigned char *raw=malloc(bytes);
  int rc=200;
  if(!raw) { close(best.fd); return 500; }
  while(used<bytes) {
    ssize_t n=read(best.fd,raw+used,bytes-used);
    if(n<=0) break;
    used+=(size_t)n;
  }
  if(used==bytes && !fstat(best.fd,&st) && st.st_ino==best.st.st_ino &&
     st.st_dev==best.st.st_dev && st.st_size==best.st.st_size && !compare_time(modified(&st),modified(&best.st)) &&
     S_ISREG(st.st_mode) && st.st_nlink==1) {
    int type=picture(raw,bytes);
    if(type) {
      size_t cap=(bytes+2)/3*4+1, n;
      unsigned char *encoded=malloc(cap);
      if(!encoded || mbedtls_base64_encode(encoded,cap,&n,raw,bytes) ||
         !cJSON_AddStringToObject(out,"data",(char *)encoded) ||
         !cJSON_AddStringToObject(out,"mime",type==1?"image/jpeg":"image/png")) rc=500;
      free(encoded);
    }
  }
  close(best.fd);
  free(raw);
  return rc;
}

static int
capture_action(const char *tool, const cJSON *in, cJSON *out) {
  const char *provider=STRING(in,"provider"), *model=STRING(in,"model");
  if(!device_vision(provider,model)) return 415;
  int rev=FIELD(in,"policyRevision")->valueint;
  struct timespec now;
  if(clock_gettime(CLOCK_MONOTONIC,&now)) return 503;
  if(!strcmp(tool,"capture")) {
    if(!cJSON_IsTrue(FIELD(in,"approved"))) return 403;
    for(int i=0;i<4;i++) snprintf(capture.token+i*8,9,"%08x",arc4random());
    strcpy(capture.provider,provider);
    strcpy(capture.model,model);
    capture.revision=rev;
    if(clock_gettime(CLOCK_REALTIME,&capture.start) || capture.start.tv_sec<=0) {
      capture.token[0]=0;
      return 503;
    }
    capture.deadline=now;
    capture.deadline.tv_sec+=45;
    return cJSON_AddStringToObject(out,"ticket",capture.token) ? 200 : 500;
  }
  const char *ticket=STRING(in,"ticket");
  if(!ticket || !*ticket || strcmp(ticket,capture.token) || rev!=capture.revision ||
     compare_time(now,capture.deadline)>=0 || strcmp(provider,capture.provider) || strcmp(model,capture.model)) return 409;
  if(!strcmp(tool,"cancel")) { capture.token[0]=0; return 200; }
  int rc=device_fresh_image(capture.start,out);
  if(FIELD(out,"data")) capture.token[0]=0;
  return rc;
}

int
device_request(const char *tool,const cJSON *in,cJSON *out,int local) {
  console_lock();
  int access=policy_agent_access(in), status=404;
  if(access<1) status=access<0 ? 409 : 403;
  else if(!strcmp(tool,"diagnostics")) status=diagnostics_request("report",in,out,local);
  else if(!strcmp(tool,"status")) {
    console_telemetry(out);
    cJSON_DeleteItemFromObjectCaseSensitive(out,"lanIp");
    status=200;
  } else if(!strcmp(tool,"standby")) {
    if(access!=2 || !cJSON_IsTrue(FIELD(in,"approved")) || cJSON_GetArraySize(in)!=2) status=403;
    else {
      status=standby();
      if(status==200) {
        policy_written();
        cJSON_AddBoolToObject(out,"requested",1);
      }
    }
  } else if(!strcmp(tool,"capture") || !strcmp(tool,"preview") || !strcmp(tool,"cancel"))
    status=capture_action(tool,in,out);
  console_unlock();
  return status;
}
