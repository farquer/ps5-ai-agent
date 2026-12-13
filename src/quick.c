/* Controller shortcut. The only launcher target is this process's loopback
 * UI. No URLs, input events, file names or capture times come from a client. */
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "agent.h"
#include "device.h"
#include "diagnostics.h"
#include "policies.h"
#include "quick.h"

#define FIELD(o,k) cJSON_GetObjectItemCaseSensitive(o,k)
#define STR(o,k) cJSON_GetStringValue(FIELD(o,k))
#define YES(o,k) cJSON_IsTrue(FIELD(o,k))
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static cJSON *prefs, *pending;
static char nonce[33];
static int pending_policy;
static int64_t expires, foreground;
static unsigned epoch;
static const char *state="inactive";

static int64_t millis(void) {
  struct timespec ts;
  if(clock_gettime(CLOCK_MONOTONIC,&ts)) return -1;
  return (int64_t)ts.tv_sec*1000+ts.tv_nsec/1000000;
}

static int number(const cJSON *obj, const char *key) {
  const cJSON *v=FIELD(obj,key);
  return cJSON_IsNumber(v) && v->valueint==v->valuedouble ? v->valueint : -1;
}

static int valid(const cJSON *obj) {
  const char *button=STR(obj,"chord"), *pos=STR(obj,"position");
  const char *provider=STR(obj,"provider"), *model=STR(obj,"model");
  int opacity=number(obj,"opacity"), rev=number(obj,"revision");
  return cJSON_IsObject(obj) && cJSON_GetArraySize(obj)==8 && rev>=0 && rev<2147483646 &&
    cJSON_IsBool(FIELD(obj,"enabled")) && cJSON_IsBool(FIELD(obj,"attach")) &&
    button && (!strcmp(button,"triangle") || !strcmp(button,"square") || !strcmp(button,"r3")) &&
    pos && (!strcmp(pos,"left") || !strcmp(pos,"right") || !strcmp(pos,"center")) &&
    (opacity==100 || opacity==90 || opacity==80) && provider && model &&
    (YES(obj,"attach") ? device_vision(provider,model) : (!*provider && !*model));
}

static int saved_destination(const cJSON *value) {
  if(!YES(value,"attach")) return 1;
  const provider_t *p=provider_find(STR(value,"provider"));
  char path[1200], *key=NULL, *model=NULL;
  int match=p && !profile_path(p,path,sizeof(path)) &&
    !profile_read(path,&key,&model) && key && *key && model && !strcmp(model,STR(value,"model"));
  free(key);
  free(model);
  return match;
}

static int load(void) {
  if(!prefs) {
    prefs=quick_load_settings();
    if(!valid(prefs)) { cJSON_Delete(prefs); prefs=NULL; }
  }
  return prefs!=NULL;
}

static void clear_pending(void) {
  cJSON_Delete(pending);
  pending=NULL;
  nonce[0]=0;
  expires=0;
}

static void reset_locked(void) {
  clear_pending();
  epoch++;
  foreground=0;
}

void quick_reset(void) {
  pthread_mutex_lock(&lock);
  reset_locked();
  pthread_mutex_unlock(&lock);
}

static int request_locked(const char *tool,const cJSON *in,cJSON *out) {
  if(!load()) return 503;
  int64_t now=millis();
  if(now<0) return 503;
  if(pending && (now>=expires || pending_policy!=policy_quick_revision())) clear_pending();
  if(!strcmp(tool,"claim")) {
    const char *ticket=STR(in,"ticket");
    if(!pending || !ticket || strcmp(ticket,nonce) || number(in,"policyRevision")!=pending_policy) return 409;
    if(!saved_destination(prefs)) { clear_pending(); return 409; }
    if(!cJSON_AddItemToObject(out,"event",pending)) return 500;
    pending=NULL;
    clear_pending();
    return 200;
  }
  if(!strcmp(tool,"active")) {
    /* An already open local browser can handle the shortcut in-page. */
    if(!YES(prefs,"enabled")) return 409;
    foreground=now+3500;
#ifdef __PROSPERO__
    cJSON_AddStringToObject(out,"status",state);
#endif
    if(pending) cJSON_AddStringToObject(out,"ticket",nonce);
    return 200;
  }
  if(!strcmp(tool,"set")) {
    const cJSON *value=FIELD(in,"settings");
    if(!YES(in,"approved")) return 403;
    if(!valid(value) || !saved_destination(value)) return 422;
    int rev=number(prefs,"revision");
    if(number(value,"revision")!=rev) return 409;
    cJSON *next=cJSON_Duplicate(value,1);
    if(!next) return 500;
    cJSON_SetNumberValue(FIELD(next,"revision"),rev+1);
    int rc=quick_store_settings(next);
    if(rc!=200) { cJSON_Delete(next); return rc; }
    cJSON_Delete(prefs);
    prefs=next;
    reset_locked();
    state=YES(prefs,"enabled") ? "starting" : "inactive";
  } else if(strcmp(tool,"get")) return 404;
#ifdef __PROSPERO__
  const char *status=state;
#else
  const char *status=YES(prefs,"enabled") ? "browser" : "inactive";
#endif
  return cJSON_AddItemToObject(out,"settings",cJSON_Duplicate(prefs,1)) &&
         cJSON_AddStringToObject(out,"status",status) ? 200 : 500;
}

int quick_request(const char *tool,const cJSON *in,cJSON *out,int local) {
  if(!local) return 403;
  pthread_mutex_lock(&lock);
  int rc=request_locked(tool,in,out);
  pthread_mutex_unlock(&lock);
  return rc;
}

#ifdef __PROSPERO__
#include <dlfcn.h>

/* Ordinary pad reads only. The foreground title keeps its controller. All
 * three modules are optional and resolved after the HTTP server is ready. */
static struct {
  void *usr, *pad, *sys;
  int (*init_user)(void *);
  int (*user)(int32_t *);
  int (*init_pad)(void);
  int (*open)(int32_t,int32_t,int32_t,const void *);
  int (*read)(int32_t,void *);
  int (*close)(int32_t);
  int (*browser)(const char *,void *);
} api;

static int resolve(void) {
  if(!api.usr) api.usr=dlopen("libSceUserService.sprx",RTLD_NOW|RTLD_LOCAL);
  if(!api.pad) api.pad=dlopen("libScePad.sprx",RTLD_NOW|RTLD_LOCAL);
  if(!api.sys) api.sys=dlopen("libSceSystemService.sprx",RTLD_NOW|RTLD_LOCAL);
  if(!api.usr || !api.pad || !api.sys) return 0;
  api.init_user=dlsym(api.usr,"sceUserServiceInitialize");
  api.user=dlsym(api.usr,"sceUserServiceGetInitialUser");
  api.init_pad=dlsym(api.pad,"scePadInit");
  api.open=dlsym(api.pad,"scePadOpen");
  api.read=dlsym(api.pad,"scePadReadState");
  api.close=dlsym(api.pad,"scePadClose");
  api.browser=dlsym(api.sys,"sceSystemServiceLaunchWebBrowser");
  return api.init_user && api.user && api.init_pad && api.open && api.read && api.close && api.browser;
}

struct hold { int released; int64_t since, last; };
static int pressed(struct hold *h,uint32_t mask,uint32_t wanted,int64_t now) {
  if(now<0 || now<h->last || now-h->last>350) *h=(struct hold){0};
  h->last=now;
  if(!(mask&wanted)) h->released=1;
  if(!h->released || mask!=wanted) { h->since=0; return 0; }
  if(!h->since) h->since=now;
  if(now-h->since<700) return 0;
  h->released=0;
  h->since=0;
  return 1;
}

static int valid_trigger(unsigned id,int rev) {
  return id==epoch && rev>=0 && rev==policy_quick_revision() && !strcmp(local_status(),"ready");
}

/* Called by one worker. Never hold lock while reading the gallery, waiting
 * for Create, opening a system UI, or notifying the user. */
static void trigger(unsigned id,int rev,int attach) {
  cJSON *event=cJSON_CreateObject();
  if(!event) return;
  int rc=0;
  if(attach) {
    struct timespec start;
    int64_t t=millis();
    if(t<0 || clock_gettime(CLOCK_REALTIME,&start) || start.tv_sec<=0) goto done;
    notify_localized("Quick chat: hold Create within 12 seconds","快捷对话：请在 12 秒内长按 Create 截图");
    for(int i=0;i<16;i++) {
      usleep(750000);
      pthread_mutex_lock(&lock);
      int ok=valid_trigger(id,rev);
      pthread_mutex_unlock(&lock);
      int64_t n=millis();
      if(!ok || n<t || n-t>14000 || time(NULL)-start.tv_sec>15) goto done;
      rc=device_fresh_image(start,event);
      if(rc!=200 || FIELD(event,"data")) break;
    }
    if(rc==200 && !FIELD(event,"data")) rc=408;
  }
  pthread_mutex_lock(&lock);
  int64_t now=millis();
  if(!valid_trigger(id,rev) || now<0 || rc==500 ||
     !cJSON_AddNumberToObject(event,"code",rc) ||
     !cJSON_AddNumberToObject(event,"revision",number(prefs,"revision"))) {
    pthread_mutex_unlock(&lock);
    goto done;
  }
  clear_pending();
  pending=event;
  event=NULL;
  pending_policy=rev;
  expires=now+45000;
  for(int i=0;i<4;i++) snprintf(nonce+i*8,9,"%08x",arc4random());
  char url[128];
  snprintf(url,sizeof(url),"http://" AGENT_HOST ":" AGENT_PORT_STR "/#quick-%s",nonce);
  int active=foreground>now;
  pthread_mutex_unlock(&lock);
  /* An app may lose focus between its heartbeat and the button press.
   * Allow one polling round before falling back to the browser. */
  if(active) {
    usleep(900000);
    usleep(900000);
    pthread_mutex_lock(&lock);
    active=!pending || !valid_trigger(id,rev) || foreground>now+3500;
    pthread_mutex_unlock(&lock);
  }
  if(!active && api.browser(url,NULL)) {
    startup_log("Quick chat: system browser launch failed");
    notify_localized("Quick chat: open the Media shortcut","快捷对话：请从媒体图标打开助手");
  }
done:
  cJSON_Delete(event);
}

static void set_state(const char *value) {
  pthread_mutex_lock(&lock);
  if(strcmp(state,value)) startup_log("Quick chat: %s",value);
  state=value;
  pthread_mutex_unlock(&lock);
}

static void *monitor(void *unused) {
  (void)unused;
  int handle=-1;
  unsigned previous=0;
  struct hold hold={0};
  for(;;) {
    pthread_mutex_lock(&lock);
    int enabled=load() && YES(prefs,"enabled");
    unsigned id=epoch;
    int attach=enabled && YES(prefs,"attach");
    const char *key=enabled ? STR(prefs,"chord") : "";
    uint32_t wanted=0xc00u|(!strcmp(key,"triangle") ? 0x1000u : !strcmp(key,"square") ? 0x8000u : 4u);
    int rev=enabled ? policy_quick_revision() : -1;
    if(pending && (millis()>=expires || pending_policy!=rev)) clear_pending();
    pthread_mutex_unlock(&lock);
    if(previous!=id || rev<0 || strcmp(local_status(),"ready")) {
      if(handle>=0) api.close(handle);
      handle=-1;
      hold=(struct hold){0};
      previous=id;
      if(rev<0 || strcmp(local_status(),"ready")) {
        set_state(enabled ? "paused" : "inactive");
        sleep(1);
        continue;
      }
    }
    if(handle<0) {
      int32_t user=-1;
      if(!resolve()) { set_state("unavailable"); sleep(5); continue; }
      api.init_user(NULL);
      api.init_pad();
      if(api.user(&user) || user<0 || (handle=api.open(user,0,0,NULL))<0) {
        set_state("unavailable"); sleep(5); continue;
      }
    }
    struct { uint32_t buttons; unsigned char rest[508]; } pad={0};
    if(api.read(handle,&pad)) {
      api.close(handle);
      handle=-1;
      hold=(struct hold){0};
      set_state("unavailable");
      sleep(2);
      continue;
    }
    set_state("watching");
    if(pressed(&hold,pad.buttons,wanted,millis())) trigger(id,rev,attach);
    usleep(50000);
  }
  return NULL;
}

void quick_start(void) {
  pthread_t thread;
  if(!pthread_create(&thread,NULL,monitor,NULL)) pthread_detach(thread);
  else set_state("unavailable");
}
#else
void quick_start(void) {}
#endif
