/* Only the test binary links this PS5 ABI fixture. No shipping input or URL bridge. */
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static FILE *fixture(const char *suffix,const char *mode) {
  char name[1024];
  snprintf(name,sizeof(name),"%s/%s",getenv("PS5_AI_AGENT_TEST_MOUNTS"),suffix);
  return fopen(name,mode);
}
static int flag(const char *name) {
  FILE *f=fixture(name,"r");
  if(!f) return 0;
  fclose(f);
  return 1;
}
static int front(int32_t *uid) {
  if(flag("slow-user")) usleep(55000);
  if(flag("logout")) return -1;
  *uid=flag("other-user") ? 24 : 23;
  return 0;
}
static int pad_read(int32_t handle,void *pad) {
  if(handle==9 && flag("stale")) return -1;
  FILE *file=fixture("buttons","r");
  unsigned value=0;
  if(file) { if(fscanf(file,"%x",&value)!=1) value=0; fclose(file); }
  if(value==0xffffffffu || (handle!=7 && handle!=8 && handle!=9)) return -1;
  ((unsigned char *)pad)[76]=!flag("disconnected");
  memcpy(pad,&value,4);
  return flag("positive") ? 1 : 0;
}
static int browser(const char *url,void *arg) {
  FILE *file=fixture("browser","a");
  if(!file || arg) return -1;
  fprintf(file,"%s\n",url);
  fclose(file);
  return 0;
}
static int init(void *args) {return flag("user-init-failure") ? -2 : args!=NULL;}
static int pad_init(void) {return 0;}
static int user(int32_t *uid) {*uid=99;return 0;}
static int pad_get(int32_t uid,uint32_t type,uint32_t i) {
  if(flag("refused")) return (int32_t)0x80920008u;
  return (flag("borrow") || flag("stale")) && uid==23 && !type && !i ? 9 : -1;
}
static int pad_open(int32_t uid,int32_t type,int32_t i,const void *p) {
  if(flag("refused")) return (int32_t)0x809b0081u;
  return (uid==23 || uid==24) && !type && !i && !p && !flag("borrow") ? uid-16 : -1;
}
static int pad_close(int32_t handle) {
  if(handle==9) abort();
  FILE *f=fixture("closed","a");
  if(f) { fprintf(f,"%d\n",handle); fclose(f); }
  return 0;
}
static void *module(const char *name,int flags) {
  FILE *missing=fixture("missing","r");
  if(strstr(name,"libScePad") && flag("module-failure")) {if(missing) fclose(missing);return NULL;}
  if(missing) {fclose(missing);return NULL;}
  return (void *)name;
}
static void *symbol(void *module,const char *name) {
  if(!strcmp(name,"sceUserServiceInitialize")) return init;
  if(!strcmp(name,"sceUserServiceGetInitialUser")) return user;
  if(!strcmp(name,"sceUserServiceGetForegroundUser")) return front;
  if(!strcmp(name,"scePadGetHandle")) return pad_get;
  if(!strcmp(name,"scePadInit")) return pad_init;
  if(!strcmp(name,"scePadOpen")) return pad_open;
  if(!strcmp(name,"scePadReadState")) return flag("no-reader") ? NULL : pad_read;
  if(!strcmp(name,"scePadClose")) return pad_close;
  if(!strcmp(name,"sceSystemServiceLaunchWebBrowser")) return browser;
  return NULL;
}
#define dlopen module
#define dlsym symbol
#define __PROSPERO__ 1
#include "quick.c"
