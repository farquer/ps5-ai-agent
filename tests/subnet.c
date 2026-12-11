/* Exercise the interface selector independently of the host's real routes. */
#include <sys/types.h>
#include <sys/socket.h>
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <assert.h>
#include <stdio.h>
#include "lan_network.h"

static struct sockaddr_in ipv4(const char *literal) {
  struct sockaddr_in addr = {.sin_family = AF_INET};
#if defined(__APPLE__) || defined(__FreeBSD__)
  addr.sin_len = sizeof(addr);
#endif
  assert(inet_pton(AF_INET, literal, &addr.sin_addr) == 1);
  return addr;
}

static void check_subnet(const char *local, const char *mask, const char *peer, const char *other) {
  struct sockaddr_in ip = ipv4(local), subnet = ipv4(mask), yes = ipv4(peer), no = ipv4(other);
  struct ifaddrs it = {.ifa_flags = IFF_UP, .ifa_addr = (struct sockaddr *)&ip,
                      .ifa_netmask = (struct sockaddr *)&subnet};
  struct lan_network net;
  assert(lan_choose_network(&it, &net));
  assert(net.ip == ntohl(ip.sin_addr.s_addr) && net.mask == ntohl(subnet.sin_addr.s_addr));
  assert(lan_same_network(&net, (struct sockaddr *)&yes, sizeof(yes)));
  assert(!lan_same_network(&net, (struct sockaddr *)&no, sizeof(no)));
  assert(!lan_same_network(&net, (struct sockaddr *)&yes, sizeof(yes)-1));
  yes.sin_family = AF_INET6;
  assert(!lan_same_network(&net, (struct sockaddr *)&yes, sizeof(yes)));
}

int main(void) {
  check_subnet("10.1.2.3", "255.0.0.0", "10.255.255.254", "11.0.0.1");
  check_subnet("172.16.0.1", "255.240.0.0", "172.31.255.254", "172.32.0.1");
  check_subnet("192.168.1.50", "255.255.0.0", "192.168.2.1", "192.169.0.1");
  check_subnet("192.168.1.50", "255.255.252.0", "192.168.3.254", "192.168.4.1");
  check_subnet("192.168.1.50", "255.255.255.0", "192.168.1.1", "192.168.2.1");
  check_subnet("10.0.0.5", "255.255.255.252", "10.0.0.6", "10.0.0.7");
  puts("PASS direct HTTP subnet boundaries /8 /12 /16 /22 /24 /30 and invalid peer addresses");

  struct lan_network net;
  struct sockaddr_in mask = ipv4("255.255.255.0"), addr;
  struct ifaddrs it = {.ifa_flags = IFF_UP, .ifa_addr = (struct sockaddr *)&addr,
                      .ifa_netmask = (struct sockaddr *)&mask};
  assert(!lan_choose_network(NULL, &net));
  const char *invalid[] = {"0.0.0.0", "127.0.0.1", "169.254.1.2", "203.0.113.1",
                          "192.168.1.0", "192.168.1.255", "172.15.255.1", "172.32.1.1", NULL};
  for(int i=0; invalid[i]; ++i) {
    addr = ipv4(invalid[i]);
    assert(!lan_choose_network(&it, &net));
  }
  addr = ipv4("192.168.1.50");
  const char *masks[] = {"0.0.0.0", "255.254.0.0", "255.255.0.255",
                         "255.255.255.254", "255.255.255.255", NULL};
  for(int i=0; masks[i]; ++i) {
    mask = ipv4(masks[i]);
    assert(!lan_choose_network(&it, &net));
  }
  mask = ipv4("255.255.255.0");
  mask.sin_family = AF_UNSPEC;
  struct ifaddrs valid = it;
  it.ifa_netmask = NULL;
  assert(!lan_choose_network(&it, &net));
  it.ifa_netmask = valid.ifa_netmask;
  unsigned flags[] = {0, IFF_UP | IFF_LOOPBACK, IFF_UP | IFF_POINTOPOINT};
  for(unsigned i=0; i<sizeof(flags)/sizeof(*flags); ++i) {
    it.ifa_flags = flags[i];
    assert(!lan_choose_network(&it, &net));
    it.ifa_next = &valid;
    assert(lan_choose_network(&it, &net) && net.mask == 0xffffff00U);
    it.ifa_next = NULL;
  }
  puts("PASS direct HTTP excludes non-private addresses, invalid masks, down, loopback and point-to-point interfaces");
  return 0;
}
