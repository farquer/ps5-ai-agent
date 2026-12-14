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
#include <mbedtls/sha256.h>
#include <pthread.h>
#include "quick.h"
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
  struct timespec start;
  int revision, local;
  uint64_t session;
  int64_t lease, deadline;
} capture;
static int quick_busy;
static pthread_mutex_t capture_lock=PTHREAD_MUTEX_INITIALIZER;

static int64_t ticks(void) {
  struct timespec now;
  if(clock_gettime(CLOCK_MONOTONIC,&now)) return -1;
  return (int64_t)now.tv_sec*1000+now.tv_nsec/1000000;
}

enum { CAPTURE_MS=45000, LEASE_MS=8000 };

static void renew_lease(int64_t now) {
  capture.lease=now+LEASE_MS;
  if(capture.lease>capture.deadline) capture.lease=capture.deadline;
}

static int owner_active(int64_t now) {
  return capture.token[0] && now<capture.lease && capture.revision==policy_quick_revision() &&
         quick_capture_status(capture.session)!=409;
}

int device_reserve_quick(void) {
  pthread_mutex_lock(&capture_lock);
  int64_t now=ticks();
  int available=now>=0 && !quick_busy && !owner_active(now);
  if(available) { quick_busy=1; capture.token[0]=0; }
  pthread_mutex_unlock(&capture_lock);
  return available;
}

void device_release_quick(void) {
  pthread_mutex_lock(&capture_lock);
  quick_busy=0;
  pthread_mutex_unlock(&capture_lock);
}

struct preview {
  char proof[33],ticket[33],provider[64],model[129];
  unsigned char hash[32];
  int revision,local;
  int64_t expires;
  uint64_t session;
};
static struct preview previews[8];

static void random_token(char *buf) {
  for(int i=0;i<4;i++) snprintf(buf+i*8,9,"%08x",arc4random());
}

static int digest(const char *mime,const char *data,unsigned char hash[32]) {
  mbedtls_sha256_context ctx;
  mbedtls_sha256_init(&ctx);
  int failed=mbedtls_sha256_starts(&ctx,0) ||
    (mime && (mbedtls_sha256_update(&ctx,(const unsigned char *)"data:",5) ||
              mbedtls_sha256_update(&ctx,(const unsigned char *)mime,strlen(mime)) ||
              mbedtls_sha256_update(&ctx,(const unsigned char *)";base64,",8))) ||
    mbedtls_sha256_update(&ctx,(const unsigned char *)data,strlen(data)) ||
    mbedtls_sha256_finish(&ctx,hash);
  mbedtls_sha256_free(&ctx);
  return failed;
}

/* Keep only a short-lived digest. A ticket may revoke a delivered image
 * when the preview response and a cancel cross on the wire. */
static int bind_locked(cJSON *out,const char *provider,const char *model,int rev,uint64_t session,
                       int local,const char *ticket) {
  struct preview *slot=NULL;
  int64_t now=ticks();
  if(now<0) return 503;
  for(size_t i=0;i<8;i++) {
    struct preview *v=previews+i;
    if(!v->proof[0] || v->expires<=now || v->revision!=rev) { slot=v; break; }
  }
  if(!slot) return 423;
  struct preview next={.session=session,.revision=rev,.local=local,.expires=now+60000};
  if(digest(STRING(out,"mime"),STRING(out,"data"),next.hash)) return 500;
  int status=quick_capture_status(session);
  if(status!=200 || policy_quick_revision()!=rev) return status==200 ? 409 : status;
  random_token(next.proof);
  strcpy(next.provider,provider);
  strcpy(next.model,model);
  if(ticket) strcpy(next.ticket,ticket);
  if(!cJSON_AddStringToObject(out,"proof",next.proof)) return 500;
  *slot=next;
  return 200;
}

int device_bind_preview(cJSON *out,const char *provider,const char *model,int rev,uint64_t session) {
  pthread_mutex_lock(&capture_lock);
  int rc=bind_locked(out,provider,model,rev,session,1,NULL);
  pthread_mutex_unlock(&capture_lock);
  return rc;
}

static int preview_locked(const cJSON *in,int local,int cancel,int consume) {
  const char *proof=STRING(in,"proof"), *ticket=STRING(in,"ticket");
  const char *provider=STRING(in,"provider"), *model=STRING(in,"model");
  if(!provider || !model || !FIELD(in,"policyRevision")) return 409;
  for(size_t i=0;i<8;i++) {
    struct preview *v=previews+i;
    if(!v->proof[0] || v->local!=local || v->revision!=FIELD(in,"policyRevision")->valueint ||
       strcmp(v->provider,provider) || strcmp(v->model,model)) continue;
    if(proof ? strcmp(proof,v->proof) : (!cancel || !ticket || !*ticket || strcmp(ticket,v->ticket))) continue;
    int status=200;
    if(!cancel) {
      if(consume) {
        unsigned char hash[32];
        const char *image=STRING(in,"image");
        if(!image || digest(NULL,image,hash) || memcmp(hash,v->hash,32)) return 409;
      }
      status=quick_capture_status(v->session);
      int64_t now=ticks();
      if(now<0 || now>=v->expires || policy_quick_revision()!=v->revision) status=409;
      else if(status==200 && !consume) v->expires=now+60000;
    }
    if(cancel || consume || status!=200) memset(v,0,sizeof(*v));
    return status;
  }
  return 409;
}

int device_consume_preview(const cJSON *in,int local) {
  pthread_mutex_lock(&capture_lock);
  int rc=preview_locked(in,local,0,1);
  pthread_mutex_unlock(&capture_lock);
  return rc;
}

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
  int fd, unsupported, incomplete, tied, found;
  unsigned entries;
  struct stat st;
};

static void
scan(int dir, unsigned depth, struct latest *best) {
  DIR *list=fdopendir(dir);
  if(!list) { best->incomplete=1; close(dir); return; }
  struct dirent *e;
  while(!best->incomplete) {
    errno=0;
    e=readdir(list);
    if(!e) { if(errno) best->incomplete=1; break; }
    if(best->entries>=8192) { best->incomplete=1; break; }
    if(e->d_name[0]=='.') continue;
    best->entries++;
    struct stat st;
    if(fstatat(dir,e->d_name,&st,AT_SYMLINK_NOFOLLOW)) { best->incomplete=1; break; }
    if(S_ISDIR(st.st_mode)) {
      if(depth>=6) { best->incomplete=1; break; }
      int sub=openat(dir,e->d_name,DIR_FLAGS);
      if(sub>=0) scan(sub,depth+1,best); else best->incomplete=1;
      continue;
    }
    const char *ext=strrchr(e->d_name,'.');
    if(!ext || !S_ISREG(st.st_mode) || st.st_nlink!=1 || compare_time(modified(&st),best->start)<=0 ||
       compare_time(modified(&st),best->now)>0 || strcasestr(e->d_name,"thumb")) continue;
    int hdr=!strcasecmp(ext,".jxr");
    if(!hdr && strcasecmp(ext,".jpg") && strcasecmp(ext,".jpeg") && strcasecmp(ext,".png")) continue;
    if(best->found) {
      int order=compare_time(modified(&best->st),modified(&st));
      if(order>0) continue;
      if(!order) { best->tied=1; continue; }
    }
    if(best->fd>=0) close(best->fd);
    best->fd=-1;
    best->found=1;
    best->tied=0;
    best->st=st;
    best->unsupported=hdr ? 415 : st.st_size>MAX_IMAGE ? 413 : 0;
    if(best->unsupported || st.st_size<16) continue;
    best->fd=openat(dir,e->d_name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if(best->fd<0) best->incomplete=1;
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
  if(best.incomplete || best.tied) {
    if(best.fd>=0) close(best.fd);
    return best.incomplete ? 507 : 422;
  }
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
capture_action(const char *tool, const cJSON *in, cJSON *out,int local) {
  const char *provider=STRING(in,"provider"), *model=STRING(in,"model");
  if(!device_vision(provider,model)) return 415;
  int rev=FIELD(in,"policyRevision")->valueint;
  int64_t ms=ticks();
  if(ms<0) return 503;
  if(!strcmp(tool,"check")) return preview_locked(in,local,0,0);
  if(!strcmp(tool,"cancel") && (STRING(in,"proof") || !capture.token[0] ||
     !STRING(in,"ticket") || strcmp(STRING(in,"ticket"),capture.token))) return preview_locked(in,local,1,0);
  if(!strcmp(tool,"capture")) {
    if(!cJSON_IsTrue(FIELD(in,"approved"))) return 403;
    if(quick_busy || owner_active(ms)) return 423;
    capture.token[0]=0;
    capture.session=quick_capture_session(NULL);
    if(!capture.session) return 412;
    capture.local=local;
    capture.deadline=ms+CAPTURE_MS;
    renew_lease(ms);
    random_token(capture.token);
    strcpy(capture.provider,provider);
    strcpy(capture.model,model);
    capture.revision=rev;
    if(clock_gettime(CLOCK_REALTIME,&capture.start) || capture.start.tv_sec<=0) {
      capture.token[0]=0;
      return 503;
    }
    return cJSON_AddStringToObject(out,"ticket",capture.token) &&
           cJSON_AddNumberToObject(out,"timeoutMs",CAPTURE_MS) ? 200 : 500;
  }
  const char *ticket=STRING(in,"ticket");
  if(!ticket || !*ticket || local!=capture.local || strcmp(ticket,capture.token) || rev!=capture.revision ||
     ms>=capture.deadline || strcmp(provider,capture.provider) || strcmp(model,capture.model)) return 409;
  if(!strcmp(tool,"cancel")) { capture.token[0]=0; return 200; }
  int rc=quick_capture_status(capture.session);
  if(rc==200) rc=device_fresh_image(capture.start,out);
  if(rc==200) rc=quick_capture_status(capture.session);
  if(rc==200 && FIELD(out,"data")) {
    int64_t finished=ticks();
    if(finished<0 || finished>=capture.deadline) rc=409;
    else rc=bind_locked(out,provider,model,rev,capture.session,local,ticket);
  }
  if(FIELD(out,"data") || rc==409 || rc==412) capture.token[0]=0;
  else renew_lease(ms);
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
  } else if(!strcmp(tool,"capture") || !strcmp(tool,"preview") || !strcmp(tool,"cancel") || !strcmp(tool,"check")) {
    pthread_mutex_lock(&capture_lock);
    status=capture_action(tool,in,out,local);
    pthread_mutex_unlock(&capture_lock);
  }
  console_unlock();
  return status;
}
