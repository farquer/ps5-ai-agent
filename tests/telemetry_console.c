/* ABI contract checks for the fixed read-only getters used on PS5.
 * This fixture supplies user-space callbacks only. No console APIs run. */
#include <assert.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>

static unsigned int lookups;
static const char *mode;
static int is(const char *name) { return !strcmp(mode, name); }

static int model_read(char *out) {
  if(is("bogus")) memset(out, 'x', 128);
  else strcpy(out, is("empty") ? "   " : "CFI-7121");
  return is("failed") ? -1 : 0;
}

static int version_read(void *out) {
  unsigned char *bytes = out;
  uint32_t size;
  memcpy(&size, bytes, sizeof(size));
  assert(size == 0x28);
  for(size_t i = sizeof(size); i < size; ++i) assert(!bytes[i]);
  if(is("bogus")) memset(bytes+8, 'y', 32);
  else strcpy((char *)bytes+8, is("empty") ? "\x01" : "13.40");
  return is("failed") ? -1 : 0;
}

static int cpu_read(int *out) {
  *out = is("bogus") ? -4 : is("bounds") ? 0 : 47;
  return is("failed") ? -1 : 0;
}

static int soc_read(int index, int *out) {
  assert(index == 0);
  *out = is("bogus") ? 131 : is("bounds") ? 130 : 53;
  return is("failed") ? -1 : 0;
}

static int duty_read(uint16_t *duty, uint64_t *chassis) {
  assert(*duty == UINT16_MAX && *chassis == 0);
  *chassis = UINT64_MAX;
  *duty = is("bogus") ? 1025 : is("bounds") ? 1024 : is("zero") ? 0 : 256;
  return is("failed") ? -1 : 0;
}

static void *find_sensor(void *handle, const char *symbol) {
  assert(handle == RTLD_DEFAULT && ++lookups <= 5);
  if(is("missing")) return NULL;
  if(!strcmp(symbol, "sceKernelGetHwModelName")) return model_read;
  if(!strcmp(symbol, "sceKernelGetSystemSwVersion")) return version_read;
  if(!strcmp(symbol, "sceKernelGetCpuTemperature")) return cpu_read;
  if(!strcmp(symbol, "sceKernelGetSocSensorTemperature")) return soc_read;
  if(!strcmp(symbol, "sceKernelGetCurrentFanDuty")) return is("no-fan") ? NULL : (void *)duty_read;
  abort();
}

static time_t fixed_clock(time_t *unused) {
  assert(!unused);
  return 10000;
}

#define dlsym find_sensor
#define time fixed_clock
#define __PROSPERO__ 1
#include "telemetry.c"

_Static_assert(_Generic(sensors.fan, int (*)(uint16_t *, uint64_t *):1, default:0), "fan duty ABI mismatch");
_Static_assert(_Generic(sensors.soc, int (*)(int, int *):1, default:0), "SoC sensor ABI mismatch");
_Static_assert(_Generic(sensors.cpu, int (*)(int *):1, default:0), "CPU sensor ABI mismatch");
_Static_assert(_Generic(sensors.model, int (*)(char *):1, default:0), "model ABI mismatch");
_Static_assert(_Generic(sensors.version, int (*)(void *):1, default:0), "version ABI mismatch");

uint32_t kernel_get_fw_version(void) {
  return is("failed") ? 0 : is("bogus") ? 0x13fa0007 : is("bounds") ? 0x09050001 : 0x13600007;
}

int sysctl(const int *mib, unsigned len, void *buf, size_t *size, const void *in, size_t n) {
  assert(len == 2 && mib[0] == CTL_KERN && mib[1] == KERN_BOOTTIME);
  assert(*size == sizeof(struct timeval) && in == NULL && n == 0);
  ((struct timeval *)buf)->tv_sec = is("bogus") ? 10001 : 9700;
  if(is("empty")) *size = 0;
  return is("failed") ? -1 : 0;
}

int main(int argc, char **argv) {
  assert(argc == 2);
  mode = argv[1];
  for(int i = 0; i < 2; i++) {
    cJSON *out = cJSON_CreateObject();
    console_telemetry(out);
    assert(lookups == 5);
    if(i) {
      char *body = cJSON_PrintUnformatted(out);
      puts(body);
      free(body);
    }
    cJSON_Delete(out);
  }
  return 0;
}
