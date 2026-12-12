#include <sys/types.h>
#include <sys/socket.h>
#include <net/if.h>
#include <netinet/in.h>
#include <ifaddrs.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/vfs.h>
#else
#include <sys/param.h>
#include <sys/mount.h>
#endif
#ifdef __PROSPERO__
#include <dlfcn.h>
#include <pthread.h>
#include <ps5/kernel.h>
#include <sys/time.h>
#include <sys/sysctl.h>
#endif
#include "agent.h"
#include "console.h"

#ifdef __PROSPERO__
/* ps5-payload-dev/sdk v0.50 samples/hwinfo/main.c and Marice/ps5-exporter
 * 0b0c5b0 src/metrics.c (info), src/sensors.c (fan). All five exports are
 * optional. The SDK's dlsym resolves SPRX symbols by name or NID. */
static struct {
  int (*model)(char *);
  int (*version)(void *);
  int (*cpu)(int *);
  int (*soc)(int, int *);
  int (*fan)(uint16_t *, uint64_t *);
} sensors;
static pthread_once_t sensors_once = PTHREAD_ONCE_INIT;

static void
resolve_sensors(void) {
  sensors.model = dlsym(RTLD_DEFAULT, "sceKernelGetHwModelName");
  sensors.version = dlsym(RTLD_DEFAULT, "sceKernelGetSystemSwVersion");
  sensors.cpu = dlsym(RTLD_DEFAULT, "sceKernelGetCpuTemperature");
  sensors.soc = dlsym(RTLD_DEFAULT, "sceKernelGetSocSensorTemperature");
  sensors.fan = dlsym(RTLD_DEFAULT, "sceKernelGetCurrentFanDuty");
}

struct system_version {
  uint32_t size, reserved;
  char text[32];
};
_Static_assert(sizeof(struct system_version) == 0x28 && offsetof(struct system_version, text) == 8,
               "unexpected sceKernelGetSystemSwVersion layout");

/* Model identifiers and system version strings are printable ASCII. Do
 * not publish an unterminated, blank or malformed reading as an identifier. */
static int
identifier(const char *s, size_t capacity) {
  int visible = 0;
  for(size_t i = 0; i < capacity; i++) {
    if(!s[i]) return visible;
    if((unsigned char)s[i] < 32 || (unsigned char)s[i] > 126) return 0;
    if(s[i] != ' ') visible = 1;
  }
  return 0;
}

static int
firmware_bcd(uint32_t fw) {
  if(!(fw >> 24)) return 0;
  for(unsigned shift = 16; shift < 32; shift += 4)
    if(((fw >> shift) & 15) > 9) return 0;
  return 1;
}
#endif

/* An assigned address says nothing about Internet reachability or TLS pairing. */
static void
network_info(cJSON *out) {
  struct ifaddrs *interfaces = NULL;
  char ip[INET_ADDRSTRLEN] = "";
  if(getifaddrs(&interfaces)) {
    cJSON_AddNullToObject(out, "networkState");
    cJSON_AddNullToObject(out, "lanIp");
    return;
  }
  for(const struct ifaddrs *it = interfaces; it; it = it->ifa_next) {
    if(!it->ifa_addr || it->ifa_addr->sa_family != AF_INET ||
       !(it->ifa_flags & IFF_UP) || (it->ifa_flags & IFF_LOOPBACK)) continue;
    const struct sockaddr_in *addr = (const struct sockaddr_in *)it->ifa_addr;
    const unsigned char *bytes = (const unsigned char *)&addr->sin_addr.s_addr;
    if(!bytes[0] || bytes[0] == 127 || bytes[0] >= 224) continue;
    snprintf(ip, sizeof(ip), "%u.%u.%u.%u", bytes[0], bytes[1], bytes[2], bytes[3]);
    break;
  }
  if(interfaces) freeifaddrs(interfaces);
  cJSON_AddStringToObject(out, "networkState", *ip ? "ipv4" : "no-ipv4");
  cJSON_AddItemToObject(out, "lanIp", *ip ? cJSON_CreateString(ip) : cJSON_CreateNull());
}

static void
volume_info(cJSON *out) {
  const char *root = agent_data_dir();
  int fd = root[0] == '/' ? open(root, O_RDONLY | O_DIRECTORY | O_NOFOLLOW) : -1;
  struct statfs fs;
  if(fd >= 0 && !fstatfs(fd, &fs) && fs.f_bsize > 0 && fs.f_blocks > 0 && fs.f_bfree <= fs.f_blocks) {
    cJSON_AddNumberToObject(out, "totalBytes", (double)fs.f_blocks * fs.f_bsize);
    cJSON_AddNumberToObject(out, "freeBytes", (double)fs.f_bfree * fs.f_bsize);
  } else {
    cJSON_AddNullToObject(out, "totalBytes");
    cJSON_AddNullToObject(out, "freeBytes");
  }
  if(fd >= 0) close(fd);
}

void
console_telemetry(cJSON *out) {
  char model[128] = "", firmware[16] = "", version[32] = "";
  int cpu = -1, soc = -1;
  double fan = -1;
  double uptime = -1;
#ifdef __PROSPERO__
  pthread_once(&sensors_once, resolve_sensors);
  struct system_version sw = { .size = sizeof(sw) };
  uint16_t duty = UINT16_MAX;
  /* ps5-fan-control v0.3 also reserves 64 bytes for this output. */
  uint64_t chassis[8] = {0};
  uint32_t fw = kernel_get_fw_version();
  if(firmware_bcd(fw)) snprintf(firmware, sizeof(firmware), "%x.%02x", fw >> 24, (fw >> 16) & 255);
  if(sensors.model && (sensors.model(model) || !identifier(model,sizeof(model)))) model[0] = 0;
  if(sensors.version && !sensors.version(&sw) && identifier(sw.text,sizeof(sw.text)))
    memcpy(version, sw.text, sizeof(version));
  if(sensors.cpu && sensors.cpu(&cpu)) cpu = -1;
  if(sensors.soc && sensors.soc(0, &soc)) soc = -1;
  if(sensors.fan && !sensors.fan(&duty, chassis) && duty <= 1024) fan = duty * 100.0 / 1024;
#endif
  cJSON_AddItemToObject(out, "model", *model ? cJSON_CreateString(model) : cJSON_CreateNull());
  cJSON_AddItemToObject(out, "firmware", *firmware ? cJSON_CreateString(firmware) : cJSON_CreateNull());
  cJSON_AddItemToObject(out, "systemVersion", *version ? cJSON_CreateString(version) : cJSON_CreateNull());
  cJSON_AddItemToObject(out, "cpuC", cpu >= 0 && cpu <= 130 ? cJSON_CreateNumber(cpu) : cJSON_CreateNull());
  cJSON_AddItemToObject(out, "socC", soc >= 0 && soc <= 130 ? cJSON_CreateNumber(soc) : cJSON_CreateNull());
  cJSON_AddItemToObject(out, "fanPercent", fan >= 0 ? cJSON_CreateNumber(fan) : cJSON_CreateNull());
#ifdef __PROSPERO__
  struct timeval boot;
  size_t size = sizeof(boot);
  int mib[] = {CTL_KERN, KERN_BOOTTIME};
  time_t now = time(NULL);
  if(!sysctl(mib, 2, &boot, &size, NULL, 0) && size == sizeof(boot) &&
     boot.tv_sec > 0 && now >= boot.tv_sec) uptime = difftime(now, boot.tv_sec);
#else
  struct timespec ts;
#ifdef CLOCK_BOOTTIME
  const clockid_t boot_clock = CLOCK_BOOTTIME;
#else
  const clockid_t boot_clock = CLOCK_MONOTONIC;
#endif
  if(!clock_gettime(boot_clock, &ts)) uptime = ts.tv_sec;
#endif
  cJSON_AddItemToObject(out, "uptimeSeconds", uptime >= 0 ? cJSON_CreateNumber(uptime) : cJSON_CreateNull());
  network_info(out);
  volume_info(out);
}
