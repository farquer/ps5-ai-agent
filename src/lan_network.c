#include <sys/types.h>
#include <sys/socket.h>
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <stddef.h>
#include <string.h>
#include "lan_network.h"

static int
private_subnet(uint32_t ip, uint32_t mask) {
  uint32_t hosts = ~mask;
  /* Require a contiguous subnet wholly contained in one RFC 1918 block. */
  if(!mask || (hosts & (hosts + 1)) || hosts < 3 ||
     !(ip & hosts) || (ip & hosts) == hosts) return 0;
  return ((ip >> 24) == 10 && mask >= 0xff000000U) ||
         ((ip >> 20) == 0xac1 && mask >= 0xfff00000U) ||
         ((ip >> 16) == 0xc0a8 && mask >= 0xffff0000U);
}

int
lan_choose_network(const struct ifaddrs *interfaces, struct lan_network *network) {
  for(const struct ifaddrs *it = interfaces; it; it = it->ifa_next) {
    if(!(it->ifa_flags & IFF_UP) || (it->ifa_flags & (IFF_LOOPBACK | IFF_POINTOPOINT)) ||
       !it->ifa_addr || it->ifa_addr->sa_family != AF_INET || !it->ifa_netmask ||
       (it->ifa_netmask->sa_family != AF_INET && it->ifa_netmask->sa_family != AF_UNSPEC)) continue;
    struct sockaddr_in netmask = {0};
    size_t len = sizeof(netmask);
#if defined(__PROSPERO__) || defined(__APPLE__) || defined(__FreeBSD__)
    /* BSD permits a short AF_UNSPEC netmask with trailing zeros omitted. */
    if(it->ifa_netmask->sa_len < len) len = it->ifa_netmask->sa_len;
    if(len <= offsetof(struct sockaddr_in, sin_addr)) continue;
#endif
    memcpy(&netmask, it->ifa_netmask, len);
    const struct sockaddr_in *addr = (const struct sockaddr_in *)it->ifa_addr;
    uint32_t ip = ntohl(addr->sin_addr.s_addr), mask = ntohl(netmask.sin_addr.s_addr);
    if(!private_subnet(ip, mask)) continue;
    *network = (struct lan_network){ip, mask};
    return 1;
  }
  return 0;
}

int
lan_same_network(const struct lan_network *network, const struct sockaddr *peer, socklen_t size) {
  if(!peer || size < sizeof(struct sockaddr_in) || peer->sa_family != AF_INET) return 0;
  const struct sockaddr_in *addr = (const struct sockaddr_in *)peer;
  uint32_t ip = ntohl(addr->sin_addr.s_addr);
  return private_subnet(ip, network->mask) && !((ip ^ network->ip) & network->mask);
}
