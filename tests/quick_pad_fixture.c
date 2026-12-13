/* Only the test binary links this PS5 ABI fixture. No shipping input or URL bridge. */
#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
static FILE *fixture(const char *suffix,const char *mode) {
  char name[1024];
  snprintf(name,sizeof(name),"%s/%s",getenv("PS5_AI_AGENT_TEST_MOUNTS"),suffix);
  return fopen(name,mode);
}
static int pad_read(int32_t handle,void *pad) {
  FILE *file=fixture("buttons","r");
  unsigned value=0;
  if(file) { if(fscanf(file,"%x",&value)!=1) value=0; fclose(file); }
  if(value==0xffffffffu || handle!=7) return -1;
  memcpy(pad,&value,4);
  return 0;
}
static int browser(const char *url,void *arg) {
  FILE *file=fixture("browser","a");
  if(!file || arg) return -1;
  fprintf(file,"%s\n",url);
  fclose(file);
  return 0;
}
static int init(void *args) {return args!=NULL;}
static int pad_init(void) {return 0;}
static int user(int32_t *uid) {*uid=23;return 0;}
static int pad_open(int32_t uid,int32_t type,int32_t i,const void *p) {return uid==23 && !type && !i && !p ? 7 : -1;}
static int pad_close(int32_t handle) {return handle!=7;}
static void *module(const char *name,int flags) {
  FILE *missing=fixture("missing","r");
  if(missing) {fclose(missing);return NULL;}
  return (void *)name;
}
static void *symbol(void *module,const char *name) {
  if(!strcmp(name,"sceUserServiceInitialize")) return init;
  if(!strcmp(name,"sceUserServiceGetInitialUser")) return user;
  if(!strcmp(name,"scePadInit")) return pad_init;
  if(!strcmp(name,"scePadOpen")) return pad_open;
  if(!strcmp(name,"scePadReadState")) return pad_read;
  if(!strcmp(name,"scePadClose")) return pad_close;
  if(!strcmp(name,"sceSystemServiceLaunchWebBrowser")) return browser;
  return NULL;
}
#define dlopen module
#define dlsym symbol
#define __PROSPERO__ 1
#include "quick.c"
