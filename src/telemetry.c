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
#include <ps5/kernel.h>
#include <sys/time.h>
#include <sys/sysctl.h>
#endif
#include "agent.h"
#include "console.h"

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
  /* Resolve optional getters in this process so a missing export affects only its reading. */
  int (*model_get)(char *) = dlsym(RTLD_DEFAULT, "sceKernelGetHwModelName");
  int (*version_get)(void *) = dlsym(RTLD_DEFAULT, "sceKernelGetSystemSwVersion");
  int (*cpu_get)(int *) = dlsym(RTLD_DEFAULT, "sceKernelGetCpuTemperature");
  int (*soc_get)(int, int *) = dlsym(RTLD_DEFAULT, "sceKernelGetSocSensorTemperature");
  int (*fan_get)(uint16_t *, void *) = dlsym(RTLD_DEFAULT, "sceKernelGetCurrentFanDuty");
  struct { uint32_t size, reserved; char text[32]; } sw = { .size = sizeof(sw) };
  uint16_t duty = UINT16_MAX;
  uint64_t chassis[8] = {0};
  uint32_t fw = kernel_get_fw_version();
  if(fw) snprintf(firmware, sizeof(firmware), "%x.%02x", fw >> 24, (fw >> 16) & 255);
  if(model_get && model_get(model)) model[0] = 0;
  model[sizeof(model)-1] = 0;
  if(version_get && !version_get(&sw)) memcpy(version, sw.text, sizeof(version)-1);
  if(cpu_get && cpu_get(&cpu)) cpu = -1;
  if(soc_get && soc_get(0, &soc)) soc = -1;
  if(fan_get && !fan_get(&duty, chassis) && duty <= 1024) fan = duty * 100.0 / 1024;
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
