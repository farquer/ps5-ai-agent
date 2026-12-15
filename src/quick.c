/* Controller shortcut. The only launcher target is this process's loopback
 * UI. No URLs, input events, file names or capture times come from a client. */
#include <pthread.h>
#include <stdarg.h>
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
static uint64_t pending_session;
static pthread_mutex_t identity_lock=PTHREAD_MUTEX_INITIALIZER;
static uint64_t capture_generation=1, identity_floor=1;
#ifdef __PROSPERO__
#include <dlfcn.h>
static int32_t last_front=-1;
static int64_t last_sample, guard_until;
static int guard_started, user_result;
static char user_init[12];
static const char *user_missing="libSceUserService.sprx";
static int (*front_user)(int32_t *);
#endif
static int64_t expires, foreground, chord_until, modal_until, close_until;
static unsigned epoch;
static const char *state="inactive";
#ifdef __PROSPERO__
/* Only fixed operation names and result codes. No account identifiers,
 * handle values, input events or loader error strings leave the worker. */
static const char *reason="", *worker_error;
static char detail[224];
static int worker_rc;

static int report_state(cJSON *out) {
  return cJSON_AddStringToObject(out,"status",state) &&
    (!*reason || (cJSON_AddStringToObject(out,"reason",reason) &&
                  cJSON_AddStringToObject(out,"detail",detail)));
}
#endif

static int64_t millis(void) {
  struct timespec ts;
  if(clock_gettime(CLOCK_MONOTONIC,&ts)) return -1;
  return (int64_t)ts.tv_sec*1000+ts.tv_nsec/1000000;
}

/* A foreground change (even A -> B -> A) invalidates the whole request.
 * A missed observation only invalidates the picture. Never keep a picture
 * across a gap just because the next account number happens to match. */
static uint64_t sample_locked(int32_t *user) {
#ifdef __PROSPERO__
  int32_t front=-1;
  user_result=guard_started && front_user ? front_user(&front) : -1;
  if(user_result!=0 || front<0) front=-1;
  int64_t now=millis();
  if(now<0) front=-1;
  if(last_front!=front) identity_floor=++capture_generation;
  else if(last_sample && (now<last_sample || now-last_sample>40)) ++capture_generation;
  last_sample=now;
  last_front=front;
  if(user) *user=front;
  if(front<0) return 0;
#else
  (void)user;
#endif
  return capture_generation;
}

uint64_t quick_capture_session(int32_t *user) {
  pthread_mutex_lock(&identity_lock);
  uint64_t session=sample_locked(user);
#ifdef __PROSPERO__
  if(!user) guard_until=last_sample+65000;
#endif
  pthread_mutex_unlock(&identity_lock);
  return session;
}

int quick_capture_status(uint64_t session) {
  pthread_mutex_lock(&identity_lock);
  uint64_t current=sample_locked(NULL);
#ifdef __PROSPERO__
  if(session && session==current) guard_until=last_sample+65000;
#endif
  int status=!current || !session || session<identity_floor ? 409 : session==current ? 200 : 412;
  pthread_mutex_unlock(&identity_lock);
  return status;
}

static int text_fallback(cJSON **event,int revision,int code) {
  cJSON_Delete(*event);
  *event=cJSON_CreateObject();
  startup_log("Quick chat: screenshot dropped, text only (%d)",code);
  return *event && cJSON_AddNumberToObject(*event,"code",code) &&
         cJSON_AddNumberToObject(*event,"revision",revision);
}

static int number(const cJSON *obj, const char *key) {
  const cJSON *v=FIELD(obj,key);
  return cJSON_IsNumber(v) && v->valueint==v->valuedouble ? v->valueint : -1;
}

static int valid(const cJSON *obj) {
  const char *pos=STR(obj,"position");
  const char *provider=STR(obj,"provider"), *model=STR(obj,"model");
  int opacity=number(obj,"opacity"), rev=number(obj,"revision");
  return cJSON_IsObject(obj) && cJSON_GetArraySize(obj)==7 && rev>=0 && rev<2147483646 &&
    cJSON_IsBool(FIELD(obj,"enabled")) && cJSON_IsBool(FIELD(obj,"attach")) &&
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
    /* Discard the obsolete local field only on read. Never accept it from an API client. */
    if(prefs) cJSON_DeleteItemFromObjectCaseSensitive(prefs,"chord");
    if(!valid(prefs)) { cJSON_Delete(prefs); prefs=NULL; }
  }
  return prefs!=NULL;
}

static void clear_pending(void) {
  cJSON_Delete(pending);
  pending=NULL;
  pending_session=0;
  nonce[0]=0;
  expires=0;
}

static void reset_locked(void) {
  clear_pending();
  epoch++;
  foreground=chord_until=modal_until=close_until=0;
}

void quick_reset(void) {
  pthread_mutex_lock(&lock);
  pthread_mutex_lock(&identity_lock);
  identity_floor=++capture_generation;
  pthread_mutex_unlock(&identity_lock);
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
    /* Settings changes reset the pending ticket. Never deliver a screenshot
     * to a different saved model, even if the profile changed during Create. */
    int match=saved_destination(prefs);
    int rc=pending_session ? quick_capture_status(pending_session) : 200;
    if(rc==409 || millis()>=expires || pending_policy!=policy_quick_revision()) {
      clear_pending();
      return 409;
    }
    if(!match) rc=424;
    else if(pending_session && FIELD(pending,"data")) {
      if(rc==200)
        rc=device_bind_preview(pending,STR(prefs,"provider"),STR(prefs,"model"),pending_policy,pending_session);
    } else rc=200;
    if(rc==412 || rc==423 || rc==424) {
      if(!text_fallback(&pending,number(prefs,"revision"),rc)) { clear_pending(); return 500; }
    } else if(rc!=200) { clear_pending(); return rc; }
    if(!cJSON_AddItemToObject(out,"event",pending)) return 500;
    pending=NULL;
    clear_pending();
    return 200;
  }
  if(!strcmp(tool,"active")) {
    /* An already open local browser can handle the shortcut in-page. */
    if(!YES(prefs,"enabled")) return 409;
    foreground=now+3500;
    if(cJSON_IsBool(FIELD(in,"shown"))) {
      modal_until=YES(in,"shown") ? foreground : 0;
      if(modal_until && now<close_until) cJSON_AddBoolToObject(out,"close",1);
      close_until=0;
    }
    cJSON_AddBoolToObject(out,"nativeChord",now<chord_until);
#ifdef __PROSPERO__
    if(!report_state(out)) return 500;
#endif
    if(pending) {
      /* Return the preferences and ticket under the same lock. */
      if(!cJSON_AddItemToObject(out,"settings",cJSON_Duplicate(prefs,1)) ||
         !cJSON_AddStringToObject(out,"ticket",nonce)) return 500;
      cJSON_AddBoolToObject(out,"textOnly",!FIELD(pending,"data") ||
        (pending_session && quick_capture_status(pending_session)!=200));
    }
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
#ifdef __PROSPERO__
    reason="";
    detail[0]=0;
    if(worker_error && YES(prefs,"enabled")) {
      state="unavailable";
      reason="worker";
      snprintf(detail,sizeof(detail),"%s=%d",worker_error,worker_rc);
    }
#endif
  } else if(strcmp(tool,"get")) return 404;
#ifdef __PROSPERO__
  if(!report_state(out)) return 500;
#else
  const char *status=YES(prefs,"enabled") ? "browser" : "inactive";
  if(!cJSON_AddStringToObject(out,"status",status)) return 500;
#endif
  return cJSON_AddItemToObject(out,"settings",cJSON_Duplicate(prefs,1)) ? 200 : 500;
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
  void *pad, *sys;
  int (*get)(int32_t,uint32_t,uint32_t);
  int (*init_pad)(void);
  int (*open)(int32_t,int32_t,int32_t,const void *);
  int (*read)(int32_t,void *);
  int (*close)(int32_t);
  int (*browser)(const char *,void *);
} api;

static void result_code(char *out,int called,int rc) {
  if(called) snprintf(out,12,"0x%08X",(unsigned)rc);
  else strcpy(out,"missing");
}

/* The guard continues sampling even while the controller worker is
 * waiting for Create, a slow gallery scan, or the browser. */
static void *guard(void *unused) {
  (void)unused;
  void *usr=NULL;
  for(;;) {
    if(!front_user) {
      if(!usr) usr=dlopen("libSceUserService.sprx",RTLD_NOW|RTLD_LOCAL);
      int (*init)(void *)=usr ? dlsym(usr,"sceUserServiceInitialize") : NULL;
      int (*reader)(int32_t *)=usr ? dlsym(usr,"sceUserServiceGetForegroundUser") : NULL;
      if(!reader) {
        pthread_mutex_lock(&identity_lock);
        user_missing=usr ? "sceUserServiceGetForegroundUser" : "libSceUserService.sprx";
        pthread_mutex_unlock(&identity_lock);
        usleep(500000);
        continue;
      }
      int init_rc=init ? init(NULL) : -1;
      pthread_mutex_lock(&identity_lock);
      result_code(user_init,init!=NULL,init_rc);
      front_user=reader;
      guard_started=1;
      pthread_mutex_unlock(&identity_lock);
    }
    pthread_mutex_lock(&identity_lock);
    int active=millis()<guard_until;
    if(active) sample_locked(NULL);
    pthread_mutex_unlock(&identity_lock);
    usleep(active ? 10000 : 20000);
  }
  return NULL;
}

static const char *resolve(void) {
  if(!api.pad) api.pad=dlopen("libScePad.sprx",RTLD_NOW|RTLD_LOCAL);
  if(!api.sys) api.sys=dlopen("libSceSystemService.sprx",RTLD_NOW|RTLD_LOCAL);
  if(api.sys) api.browser=dlsym(api.sys,"sceSystemServiceLaunchWebBrowser");
  if(!api.pad) return "libScePad.sprx";
  api.init_pad=dlsym(api.pad,"scePadInit");
  api.get=dlsym(api.pad,"scePadGetHandle");
  api.open=dlsym(api.pad,"scePadOpen");
  api.read=dlsym(api.pad,"scePadReadState");
  api.close=dlsym(api.pad,"scePadClose");
  if(!api.read) return "scePadReadState";
  if(!api.get && !(api.open && api.close)) return !api.open ? "scePadOpen" : "scePadClose";
  return NULL;
}

/* Standard pad bits. Fire once per hold on the same pad
 * until either stick is released. On a new session require a neutral sample. */
#define QUICK_CHORD (0x0002u | 0x0004u)
struct hold { int released, latched; int64_t since, last; };
static int pressed(struct hold *h,uint32_t mask,uint32_t wanted,int64_t now) {
  if(now<0 || now<h->last || now-h->last>350) *h=(struct hold){0};
  h->last=now;
  if(!(mask&wanted)) h->released=1;
  if((mask&wanted)!=wanted) { h->since=0; h->latched=0; return 0; }
  if(!h->released || h->latched) return 0;
  if(!h->since) h->since=now;
  if(now-h->since<350) return 0;
  h->latched=1;
  h->since=0;
  return 1;
}

static int valid_trigger(unsigned id,int rev) {
  return id==epoch && rev>=0 && rev==policy_quick_revision() && !strcmp(local_status(),"ready");
}

/* Called by one worker. Never hold lock while reading the gallery, waiting
 * for Create, opening a system UI, or notifying the user. */
static void trigger(unsigned id,int rev,int attach,uint64_t session) {
  /* A second press closes the active local panel. It must never start a
   * capture or relaunch the browser. Expire the hint when the page goes away. */
  pthread_mutex_lock(&lock);
  int64_t at=millis();
  int closing=at>=0 && at<modal_until && valid_trigger(id,rev);
  if(closing) close_until=modal_until;
  pthread_mutex_unlock(&lock);
  if(closing) return;
  cJSON *event=cJSON_CreateObject();
  if(!event) return;
  int rc=0, reserved=0;
  if(attach) {
    pthread_mutex_lock(&lock);
    if(!valid_trigger(id,rev) || !saved_destination(prefs)) rc=424;
    pthread_mutex_unlock(&lock);
  }
  if(attach && !rc) {
    struct timespec start;
    int64_t t=millis();
    if(t<0 || clock_gettime(CLOCK_REALTIME,&start) || start.tv_sec<=0) goto done;
    reserved=device_reserve_quick();
    if(!reserved) rc=423;
    else notify_localized("Quick chat: hold Create within 12 seconds","快捷对话：请在 12 秒内长按 Create 截图");
    for(int i=0;reserved && i<16;i++) {
      usleep(750000);
      pthread_mutex_lock(&lock);
      int ok=valid_trigger(id,rev);
      pthread_mutex_unlock(&lock);
      int64_t n=millis();
      if(!ok) goto done;
      if(n<t || n-t>14000 || time(NULL)-start.tv_sec>15) { rc=408; break; }
      rc=quick_capture_status(session);
      if(rc!=200) break;
      rc=device_fresh_image(start,event);
      if(rc!=200 || FIELD(event,"data")) break;
    }
    if(rc==200 && !FIELD(event,"data")) rc=408;
  }
  pthread_mutex_lock(&lock);
  int64_t now=millis();
  int identity=quick_capture_status(session);
  if(identity==409 || (attach && identity==412)) rc=identity;
  int revision=number(prefs,"revision");
  if(!valid_trigger(id,rev) || now<0 || rc==500 || rc==409 ||
     (rc==412 && attach ? !text_fallback(&event,revision,rc) :
     (!cJSON_AddNumberToObject(event,"code",rc) || !cJSON_AddNumberToObject(event,"revision",revision)))) {
    pthread_mutex_unlock(&lock);
    goto done;
  }
  clear_pending();
  pending=event;
  pending_session=session;
  event=NULL;
  pending_policy=rev;
  expires=now+45000;
  for(int i=0;i<4;i++) snprintf(nonce+i*8,9,"%08x",arc4random());
  char url[128];
  snprintf(url,sizeof(url),"http://" AGENT_HOST ":" AGENT_PORT_STR "/#quick-%s",nonce);
  int active=foreground>now;
  pthread_mutex_unlock(&lock);
  if(reserved) { device_release_quick(); reserved=0; }
  for(int i=0;active && i<36;i++) {
    usleep(50000);
    pthread_mutex_lock(&lock);
    int claimed=!pending || id!=epoch;
    pthread_mutex_unlock(&lock);
    if(claimed) return;
  }
  pthread_mutex_lock(&lock);
  int launch=pending && valid_trigger(id,rev) && quick_capture_status(session)!=409 &&
    (!active || foreground<=now+3500);
  pthread_mutex_unlock(&lock);
  if(launch && (!api.browser || api.browser(url,NULL)<0)) {
    startup_log("Quick chat: system browser launch failed");
    notify_localized("Quick chat: open the Media shortcut","快捷对话：请从媒体图标打开助手");
  }
done:
  if(reserved) device_release_quick();
  cJSON_Delete(event);
}

static void set_state(unsigned id,const char *value,const char *why,const char *fmt,...) {
  char text[sizeof(detail)];
  va_list args;
  va_start(args,fmt);
  if(*fmt) vsnprintf(text,sizeof(text),fmt,args);
  else text[0]=0;
  va_end(args);
  pthread_mutex_lock(&lock);
  /* A completed read from before Save must not overwrite the new status. */
  if(id==epoch && (strcmp(state,value) || strcmp(reason,why) || strcmp(detail,text))) {
    state=value;
    reason=why;
    strcpy(detail,text);
    if(*reason) startup_log("Quick chat: %s %s %s",state,reason,detail);
    else startup_log("Quick chat: %s",state);
  }
  pthread_mutex_unlock(&lock);
}

static void *monitor(void *unused) {
  (void)unused;
  int handle=-1, owned=0, previous_rev=-1, failed_borrowed=-1;
  int32_t owner=-1;
  int initialized=0, init_rc=0;
  unsigned previous=0;
  struct hold hold={0};
  for(;;) {
    pthread_mutex_lock(&lock);
    int enabled=load() && YES(prefs,"enabled");
    unsigned id=epoch;
    int attach=enabled && YES(prefs,"attach");
    int rev=enabled ? policy_quick_revision() : -1;
    if(pending && (millis()>=expires || pending_policy!=rev)) clear_pending();
    pthread_mutex_unlock(&lock);
    int32_t user=-1;
    int ready=rev>=0 && !strcmp(local_status(),"ready");
    const char *missing=NULL;
    int user_rc=0;
    if(ready) {
      pthread_mutex_lock(&identity_lock);
      sample_locked(&user);
      if(!guard_started) missing=user_missing;
      user_rc=user_result;
      pthread_mutex_unlock(&identity_lock);
    }
    if(previous!=id || previous_rev!=rev || owner!=user || user<0) {
      if(handle>=0 && owned) api.close(handle);
      handle=-1;
      hold=(struct hold){0};
      failed_borrowed=-1;
      if(previous!=id) initialized=0;
      previous=id;
      previous_rev=rev;
      owner=user;
    }
    if(user<0) {
      if(!enabled || rev<0) set_state(id,!enabled ? "inactive" : "paused","","");
      else if(!ready) set_state(id,"unavailable","listener","loopback");
      else if(missing) set_state(id,"unavailable","user-service","%s",missing);
      else set_state(id,"unavailable","user",
        "sceUserServiceInitialize=%s sceUserServiceGetForegroundUser=0x%08X",user_init,(unsigned)user_rc);
      usleep(250000);
      continue;
    }
    if(handle<0) {
      missing=resolve();
      if(missing) {
        set_state(id,"unavailable",api.pad ? "pad-symbol" : "pad-module","%s",missing);
        usleep(500000);
        continue;
      }
      if(!initialized && api.init_pad) {
        init_rc=api.init_pad();
        initialized=init_rc==0;
      }
      /* An existing handle belongs to its opener. Never close it. */
      handle=api.get ? api.get(user,0,0) : -1;
      int get_rc=handle, open_rc=-1;
      owned=0;
      /* A disconnected handle may still be returned indefinitely. Try one
       * fresh open for the same user, then recheck the borrowed handle if
       * opening failed. Never take ownership of an alias of the old handle. */
      if((handle<0 || handle==failed_borrowed) && api.open && api.close) {
        int fresh=api.open(user,0,0,NULL);
        open_rc=fresh;
        if(fresh>=0) {
          owned=fresh!=handle && fresh!=failed_borrowed;
          handle=fresh;
        }
      }
      failed_borrowed=-1;
      if(handle<0) {
        char init[12],get[12],opened[12];
        result_code(init,api.init_pad!=NULL,init_rc);
        result_code(get,api.get!=NULL,get_rc);
        result_code(opened,api.open && api.close,open_rc);
        if(api.open && !api.close) strcpy(opened,"no-close");
        set_state(id,"unavailable","pad-open","scePadInit=%s scePadGetHandle=%s scePadOpen=%s",init,get,opened);
        usleep(500000);
        continue;
      }
    }
    /* Standard pad prefix in the pinned public pad declaration. */
    _Alignas(16) struct {
      uint32_t buttons;
      unsigned char axes_motion_touch[72], connected, rest[435];
    } pad={0};
    int read_status=api.read(handle,&pad);
    if(read_status<0 || !pad.connected) {
      if(owned) api.close(handle);
      else failed_borrowed=handle;
      handle=-1;
      hold=(struct hold){0};
      set_state(id,"unavailable",read_status<0 ? "pad-read" : "disconnected",
        "scePadReadState=0x%08X connected=%u %s",(unsigned)read_status,(unsigned)pad.connected,
        owned ? "owned" : "borrowed");
      usleep(500000);
      continue;
    }
    set_state(id,"watching","","");
    int64_t sample_time=millis();
    int fired=pressed(&hold,pad.buttons,QUICK_CHORD,sample_time);
    if(hold.since || fired) {
      pthread_mutex_lock(&lock);
      if(id==epoch) chord_until=sample_time+(fired ? 18000 : 400);
      pthread_mutex_unlock(&lock);
    }
    if(fired) {
      uint64_t session=quick_capture_session(NULL);
      int32_t current;
      if(session && quick_capture_session(&current) && current==owner && quick_capture_status(session)!=409)
        trigger(id,rev,attach,session);
      pthread_mutex_lock(&lock);
      if(id==epoch) chord_until=millis()+350;
      pthread_mutex_unlock(&lock);
    }
    usleep(50000);
  }
  return NULL;
}

void quick_start(void) {
  pthread_t thread;
  int rc=pthread_create(&thread,NULL,guard,NULL);
  const char *failed="guard";
  if(!rc) {
    pthread_detach(thread);
    failed="monitor";
    rc=pthread_create(&thread,NULL,monitor,NULL);
    if(!rc) { pthread_detach(thread); return; }
  }
  pthread_mutex_lock(&lock);
  worker_error=failed;
  worker_rc=rc;
  state="unavailable";
  reason="worker";
  snprintf(detail,sizeof(detail),"%s=%d",failed,rc);
  startup_log("Quick chat: unavailable worker %s",detail);
  pthread_mutex_unlock(&lock);
}
#else
void quick_start(void) {}
#endif
