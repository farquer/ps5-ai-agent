/* Run from an empty temporary directory using the service's real embedded assets. */
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "agent.h"

#define TITLE "apps/" LAUNCHER_TITLE_ID
#define ICON TITLE "/sce_sys/icon0.png"
#define PARAM TITLE "/sce_sys/param.json"
#define RECEIPT "launcher.registered"

static int attempts, init_result, can_backup = 1;
static int initialize(void) { return init_result; }
static int register_title(void) { return ++attempts == 1 ? -1 : 0; }
static int install(void) { return launcher_install(TITLE, initialize, register_title); }
int agent_open_root(void) { return can_backup ? open(".", O_RDONLY | O_DIRECTORY) : -1; }
void startup_log(const char *fmt, ...) { (void)fmt; }

const asset_t *asset_find(const char *name) {
  for(const asset_t *a = assets; a->name; a++) if(!strcmp(a->name, name)) return a;
  return NULL;
}

static void
write_file(const char *path, const void *data, size_t size) {
  FILE *f = fopen(path, "wb");
  assert(f && fwrite(data, 1, size, f) == size && !fclose(f));
}

static void
check_file(const char *path, const void *data, size_t size) {
  FILE *f = fopen(path, "rb");
  unsigned char *buffer = malloc(size+1);
  assert(f && buffer && fread(buffer, 1, size+1, f) == size && !memcmp(buffer, data, size));
  assert(!fclose(f));
  free(buffer);
}

int main(void) {
  const asset_t *icon = asset_find("launcher/icon0.png");
  const asset_t *param = asset_find("launcher/param.json");
  assert(icon && param);
  assert(install() == LAUNCHER_FAILED && attempts == 1 && access(RECEIPT, F_OK) != 0);
  check_file(ICON, icon->data, icon->size);
  check_file(PARAM, param->data, param->size);
  char *custom = strdup((const char *)param->data);
  char *name = strstr(custom, "PS5 AI Agent");
  assert(name);
  memcpy(name, "Custom Title", 12);
  write_file(PARAM, custom, strlen(custom));
  assert(install() == LAUNCHER_REGISTERED && attempts == 2);
  assert(install() == LAUNCHER_CACHED && attempts == 2);
  check_file(PARAM, custom, strlen(custom));
  puts("PASS embedded launcher assets, failed registration retried, valid custom title preserved");

  char *port = strstr(custom, ":3010/");
  assert(port);
  memcpy(port, ":8888/", 6);
  write_file(PARAM, custom, strlen(custom));
  init_result = -1;
  assert(install() == LAUNCHER_FAILED && attempts == 2 && access(RECEIPT, F_OK) != 0);
  init_result = 0;
  assert(install() == LAUNCHER_REGISTERED && attempts == 3);
  check_file(PARAM, param->data, param->size);
  check_file("param.json.1.bak", custom, strlen(custom));
  write_file(PARAM, "{", 1);
  assert(install() == LAUNCHER_REGISTERED && attempts == 4);
  check_file("param.json.1.bak", custom, strlen(custom));
  check_file("param.json.2.bak", "{", 1);
  check_file(PARAM, param->data, param->size);
  free(custom);
  puts("PASS cached registration invalidated, stale URL and invalid JSON backed up and restored");

  unsigned char *bad = malloc(icon->size);
  assert(bad);
  memcpy(bad, icon->data, icon->size);
  bad[icon->size/2] ^= 1;
  write_file(ICON, bad, icon->size);
  can_backup = 0;
  assert(install() == LAUNCHER_FAILED && attempts == 4);
  check_file(ICON, bad, icon->size);
  can_backup = 1;
  assert(install() == LAUNCHER_REGISTERED && attempts == 5);
  check_file("icon0.png.1.bak", bad, icon->size);
  check_file(ICON, icon->data, icon->size);
  free(bad);
  assert(!unlink(ICON));
  assert(install() == LAUNCHER_REGISTERED && attempts == 6);
  check_file(ICON, icon->data, icon->size);
  write_file(ICON, "", 0);
  assert(install() == LAUNCHER_REGISTERED && attempts == 7);
  check_file(ICON, icon->data, icon->size);
  assert(!unlink(ICON) && !symlink("param.json", ICON));
  assert(install() == LAUNCHER_FAILED && attempts == 7);
  check_file(PARAM, param->data, param->size);
  puts("PASS bad PNG CRC, backup failure, missing/empty icon, and unsafe link handling");
}
