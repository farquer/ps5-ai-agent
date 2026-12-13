#ifndef PS5_AGENT_LAN_NETWORK_H
#define PS5_AGENT_LAN_NETWORK_H

#include <stdint.h>
#include <sys/socket.h>

/* Both values are in host byte order. No wildcard or inferred netmask. */
struct lan_network {
  uint32_t ip;
  uint32_t mask;
};

struct ifaddrs;
int lan_choose_network(const struct ifaddrs *interfaces, struct lan_network *network);
int lan_same_network(const struct lan_network *network, const struct sockaddr *peer, socklen_t size);
struct MHD_Daemon;
struct listener_health { int verified, failures; };
int listener_lost(struct MHD_Daemon *daemon, struct listener_health *health);
struct MHD_Daemon *server_for_lan(const char *origin, const struct lan_network *network);

#endif
