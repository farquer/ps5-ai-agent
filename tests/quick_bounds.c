/* Exact time boundaries and competing claimants with a deterministic monotonic clock. */
#include <assert.h>
#include <time.h>
static long now_ms=12000;
static int fake_clock(clockid_t clock,struct timespec *ts) {
  assert(clock==CLOCK_MONOTONIC);
  *ts=(struct timespec){.tv_sec=now_ms/1000,.tv_nsec=now_ms%1000*1000000};
  return 0;
}
#define clock_gettime fake_clock
#include "quick_pad_fixture.c"
static int rev=1;
void startup_log(const char *fmt, ...) {}
int device_bind_preview(cJSON *out,const char *p,const char *m,int revision,uint64_t session) { abort(); }
static int32_t account=23;
static int read_user(int32_t *uid) { *uid=account; return 0; }
int policy_quick_revision(void) { return rev; }
cJSON *quick_load_settings(void) { abort(); }
int quick_store_settings(const cJSON *value) { abort(); }
int device_vision(const char *p,const char *m) { abort(); }
const provider_t *provider_find(const char *name) { abort(); }
int profile_path(const provider_t *p,char *out,size_t size) { abort(); }
int profile_read(const char *file,char **key,char **model) { abort(); }

static void queue(void) {
  assert(!pending);
  pending=cJSON_CreateObject();
  cJSON_AddStringToObject(pending,"data","fixture");
  strcpy(nonce,"abcdef0123456789abcdef0123456789");
  expires=now_ms+45000;
  pending_policy=rev;
}
static void *claim(void *result) {
  cJSON *body=cJSON_Parse("{\"ticket\":\"abcdef0123456789abcdef0123456789\",\"policyRevision\":1}");
  cJSON *out=cJSON_CreateObject();
  int rc=quick_request("claim",body,out,1);
  if(rc==200) assert(!strcmp(STR(FIELD(out,"event"),"data"),"fixture"));
  else assert(rc==409 && !FIELD(out,"event"));
  *(int *)result=rc;
  cJSON_Delete(body);
  cJSON_Delete(out);
  return NULL;
}
int main(void) {
  const unsigned key=0x6; /* L3 + R3 */
  struct hold h={0};
  assert(!pressed(&h,0,key,900));
  assert(!pressed(&h,0x1c00,key,1000));
  assert(!pressed(&h,0x1c00,key,1250));
  assert(!pressed(&h,0x1c00,key,1450));
  assert(!pressed(&h,2,key,1500));
  assert(!pressed(&h,4,key,1600));
  assert(!pressed(&h,key,key,1700));
  assert(!pressed(&h,key,key,2049));
  assert(pressed(&h,key|0x400,key,2050));
  for(int t=2100;t<=2800;t+=100) assert(!pressed(&h,key,key,t));
  assert(!pressed(&h,2,key,2900));
  assert(!pressed(&h,key,key,2950));
  assert(pressed(&h,key,key,3300));
  assert(!pressed(&h,0,key,3400));
  assert(!pressed(&h,key,key,3500));
  assert(!pressed(&h,key,key,3851));
  for(int t=3900;t<=4400;t+=100) assert(!pressed(&h,key,key,t));
  assert(!pressed(&h,0,key,4500));
  assert(!pressed(&h,key,key,4550));
  assert(!pressed(&h,key,key,4350));
  assert(!h.released);
  puts("PASS native L3 + R3 349/350 ms boundary, latch, partial release, extra button, sampling gap and clock rollback");
  prefs=cJSON_Parse("{\"enabled\":true,\"attach\":false}");
  queue();
  front_user=read_user;
  guard_started=1;
  pending_session=quick_capture_session(NULL);
  now_ms+=55;
  cJSON *body=cJSON_Parse("{\"ticket\":\"abcdef0123456789abcdef0123456789\",\"policyRevision\":1}");
  cJSON *out=cJSON_CreateObject();
  assert(quick_request("claim",body,out,1)==200);
  assert(number(FIELD(out,"event"),"code")==412 && !FIELD(FIELD(out,"event"),"data"));
  assert(quick_request("claim",body,out,1)==409);
  cJSON_Delete(body);
  cJSON_Delete(out);
  queue();
  pending_session=quick_capture_session(NULL);
  account=24;
  assert(quick_capture_status(pending_session)==409);
  account=23;
  int changed;
  claim(&changed);
  assert(changed==409 && !pending);
  puts("PASS identity observation gap gives text only, account switch and replay rejected");
  queue();
  now_ms+=44999;
  pthread_t threads[12];
  int results[12]={0},count=0;
  for(int i=0;i<12;i++) assert(!pthread_create(&threads[i],NULL,claim,&results[i]));
  for(int i=0;i<12;i++) { pthread_join(threads[i],NULL); count+=results[i]==200; }
  assert(count==1 && !pending && !nonce[0]);
  queue();
  now_ms+=45000;
  int rc;
  claim(&rc);
  assert(rc==409 && !pending && !nonce[0]);
  queue();
  quick_reset();
  claim(&rc);
  assert(rc==409 && !pending && !nonce[0]);
  queue();
  rev++;
  claim(&rc);
  assert(rc==409 && !pending && !nonce[0]);
  cJSON_Delete(prefs);
  puts("PASS native 12 concurrent claims deliver once, 45000 ms expiry, resume and permission revision invalidate pending data");
}
