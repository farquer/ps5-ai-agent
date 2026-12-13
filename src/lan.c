/* Direct subnet HTTP by default, or the existing explicitly paired HTTPS service. */
#include <sys/types.h>
#include <sys/socket.h>
#include <net/if.h>
#include <ifaddrs.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

#include <microhttpd.h>
#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"

#include "agent.h"
#include "diagnostics.h"
#include "lan_network.h"

#define LAN_LIMIT 8
#ifdef __PROSPERO__
#include <dlfcn.h>
/* Used only by the optional authenticated TLS relay. */
static int (*relay_pair)(int, int, int, int *);
#else
#define relay_pair socketpair
#endif

static struct {
  int listener;
  struct sockaddr_in address;
  struct MHD_Daemon *http;
  char origin[64];
  mbedtls_ssl_config config;
  mbedtls_pk_context key;
  mbedtls_x509_crt cert, clients;
  mbedtls_entropy_context entropy;
  mbedtls_ctr_drbg_context random;
} lan;

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned active;
/* Only fixed status codes go into the status JSON. */
static _Atomic(const char *) state = "starting";
static atomic_int last_error, reopen_tls;

static int
net_read(void *fd, unsigned char *p, size_t len) {
  ssize_t n;
  do { n = recv(*(int *)fd, p, len, 0); } while(n < 0 && errno == EINTR);
  return n < 0 ? MBEDTLS_ERR_NET_RECV_FAILED : (int)n;
}

static int
net_write(void *fd, const unsigned char *p, size_t len) {
  ssize_t n;
  do { n = send(*(int *)fd, p, len, 0); } while(n < 0 && errno == EINTR);
  return n < 0 ? MBEDTLS_ERR_NET_SEND_FAILED : (int)n;
}

static void
set_timeout(int fd) {
  struct timeval tv = {90, 0};
  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
  setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
}

/* Move bytes on one thread per TLS context; MHD owns HTTP parsing and limits. */
static void
relay(mbedtls_ssl_context *ssl, int client, int http) {
  unsigned char buf[8192];
  struct pollfd fds[] = {{client, POLLIN, 0}, {http, POLLIN, 0}};
  for(;;) {
    int ready = poll(fds, 2, mbedtls_ssl_check_pending(ssl) ? 0 : 90000);
    if(ready < 0 && errno == EINTR) continue;
    if(ready < 0 || (!ready && !mbedtls_ssl_check_pending(ssl))) return;
    if(fds[0].revents || mbedtls_ssl_check_pending(ssl)) {
      int n = mbedtls_ssl_read(ssl, buf, sizeof(buf));
      if(n == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET) continue;
      if(n <= 0) return;
      for(int off = 0; off < n;) {
        int sent = net_write(&http, buf + off, (size_t)(n - off));
        if(sent <= 0) return;
        off += sent;
      }
    }
    if(fds[1].revents) {
      int n = net_read(&http, buf, sizeof(buf));
      if(n <= 0) return;
      for(int off = 0; off < n;) {
        int sent = mbedtls_ssl_write(ssl, buf + off, (size_t)(n - off));
        if(sent <= 0) return;
        off += sent;
      }
    }
  }
}

typedef struct {
  int fd;
  struct sockaddr_in peer;
} client_t;

/* Keep logs bounded even if clients repeatedly fail certificate selection. */
static void
handshake_failure(int code) {
  static atomic_uint reported;
  if(atomic_fetch_add(&reported, 1) < 3) startup_log("LAN TLS handshake failed (error %d)", code);
}

static void *
serve(void *arg) {
  client_t *client = arg;
  mbedtls_ssl_context ssl;
  int pair[2];
  mbedtls_ssl_init(&ssl);
  set_timeout(client->fd);
  if(mbedtls_ssl_setup(&ssl, &lan.config)) goto done;
  mbedtls_ssl_set_bio(&ssl, &client->fd, net_write, net_read, NULL);
  int err = mbedtls_ssl_handshake(&ssl);
  if(err || mbedtls_ssl_get_verify_result(&ssl)) {
    if(err != MBEDTLS_ERR_SSL_CONN_EOF) handshake_failure(err);
    goto done;
  }
  if(relay_pair(AF_UNIX, SOCK_STREAM, 0, pair)) {
    startup_log("LAN authenticated, socketpair failed (errno %d)", errno);
    goto done;
  }
  set_timeout(pair[0]);
  /* MHD takes ownership of pair[1], including on error. */
  if(MHD_add_connection(lan.http, pair[1], (struct sockaddr *)&client->peer, sizeof(client->peer)) == MHD_YES)
    relay(&ssl, client->fd, pair[0]);
  close(pair[0]);
  mbedtls_ssl_close_notify(&ssl);
done:
  mbedtls_ssl_free(&ssl);
  close(client->fd);
  free(client);
  pthread_mutex_lock(&lock);
  active--;
  pthread_mutex_unlock(&lock);
  return NULL;
}

/* Only the TLS accept thread replaces this descriptor after startup. Retain
 * the validated certificate, peer authentication and exact configured IP. */
static int
open_paired_listener(void) {
  int fd = socket(AF_INET, SOCK_STREAM, 0);
  if(fd < 0) return -1;
  int reuse = 1;
  setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
  /* poll() is the primary wait. Bound a stale ready event where supported.
   * Some PS5 app contexts reject fcntl on sockets. */
  struct timeval timeout = {1, 0};
  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
  if(bind(fd, (struct sockaddr *)&lan.address, sizeof(lan.address)) || listen(fd, LAN_LIMIT)) {
    int saved = errno;
    close(fd);
    errno = saved;
    return -1;
  }
  return fd;
}

static void *
accept_clients(void *unused) {
  (void)unused;
  for(;;) {
    if(atomic_exchange(&reopen_tls, 0)) {
      state = "waiting";
      close(lan.listener);
      while((lan.listener = open_paired_listener()) < 0) {
        last_error = errno;
        sleep(5);
      }
      last_error = 0;
      state = "ready";
      startup_log("Reopened paired HTTPS listener");
    }
    struct pollfd listener = {.fd = lan.listener, .events = POLLIN};
    int ready = poll(&listener, 1, 1000);
    if(ready < 0) { if(errno != EINTR) sleep(1); continue; }
    if(!ready) continue;
    if(listener.revents & (POLLNVAL | POLLHUP | POLLERR)) { reopen_tls = 1; continue; }
    struct sockaddr_in peer;
    socklen_t size = sizeof(peer);
    int fd = accept(lan.listener, (struct sockaddr *)&peer, &size);
    if(fd < 0) { if(errno != EINTR && errno != EAGAIN) sleep(1); continue; }
    pthread_mutex_lock(&lock);
    if(active < LAN_LIMIT) {
      client_t *client = malloc(sizeof(*client));
      pthread_t thread;
      if(client) {
        client->fd = fd;
        client->peer = peer;
        if(!pthread_create(&thread, NULL, serve, client)) {
          active++;
          pthread_detach(thread);
          fd = -1;
        } else free(client);
      }
    }
    pthread_mutex_unlock(&lock);
    if(fd >= 0) close(fd);
  }
  return NULL;
}

int lan_error_code(void) { return last_error; }

const char *
lan_status(void) {
  return state;
}

/* Only the main thread starts/stops this daemon. Keep its callback context
 * immutable until MHD_stop_daemon has joined all active HTTP workers. */
static struct lan_network direct_network;
static struct listener_health direct_socket;
static _Atomic uint32_t published_ip;
static _Atomic(const char *) mode = "starting";

static void
direct_url(char *dest, size_t size, uint32_t ip) {
  snprintf(dest, size, "http://%u.%u.%u.%u:" AGENT_PORT_STR,
           ip >> 24, (ip >> 16) & 255U, (ip >> 8) & 255U, ip & 255U);
}

lan_info_t
lan_info(void) {
  lan_info_t info = {.mode = mode, .status = state};
  if(!strcmp(info.mode, "direct")) {
    uint32_t ip = published_ip;
    info.status = ip ? "ready" : "waiting";
    if(ip) direct_url(info.url, sizeof(info.url), ip);
  } else if(!strcmp(info.status, "ready")) {
    /* The TLS listener's origin is immutable after publishing ready. */
    snprintf(info.url, sizeof(info.url), "%s", lan.origin);
  }
  return info;
}

static void
stop_direct(void) {
  published_ip = 0;
  MHD_stop_daemon(lan.http);
  lan.http = NULL;
}

void
lan_resume(void) {
  if(!strcmp(mode, "direct") && lan.http) stop_direct();
  else if(!strcmp(mode, "paired") && !strcmp(state, "ready")) reopen_tls = 1;
}

int
lan_refresh(void) {
  if(strcmp(mode, "direct")) return 0;
  struct ifaddrs *interfaces = NULL;
  struct lan_network chosen = {0};
  int network_error = EADDRNOTAVAIL;
  if(!getifaddrs(&interfaces)) {
    lan_choose_network(interfaces, &chosen);
    if(interfaces) freeifaddrs(interfaces);
  } else network_error = errno ? errno : -1;
  if(lan.http && chosen.ip == direct_network.ip && chosen.mask == direct_network.mask) {
    if(!listener_lost(lan.http,&direct_socket)) return 1;
    startup_log("LAN socket no longer listening, restarting port " AGENT_PORT_STR);
    stop_direct();
  }
  if(lan.http) {
    startup_log("LAN IPv4 address or subnet changed; stopping previous HTTP listener");
    stop_direct();
  }
  static int waiting;
  if(!chosen.ip) {
    last_error = network_error;
    if(waiting != 1) startup_log("LAN waiting for a private IPv4 address and subnet mask (error %d)", network_error);
    waiting = 1;
    return 1;
  }
  direct_socket = (struct listener_health){0};
  direct_network = chosen;
  direct_url(lan.origin, sizeof(lan.origin), chosen.ip);
  errno = 0;
  lan.http = server_for_lan(lan.origin, &direct_network);
  if(!lan.http) {
    last_error = errno ? errno : -1;
    if(waiting != 2) startup_log("LAN cannot bind %s, retrying in 5 seconds (error %d)", lan.origin, lan_error_code());
    waiting = 2;
    return 1;
  }
  waiting = 0;
  last_error = 0;
  published_ip = chosen.ip;
  notify_localized(AGENT_NAME "\nLAN: %s\nSame subnet, no login",
                   AGENT_NAME "\n局域网：%s\n同一子网可直接访问，无需登录", lan.origin);
  return 1;
}

static int
lan_error(const char *code, int error) {
  last_error = error;
  state = code;
  startup_log("LAN %s (error %d)", code, error);
  return -1;
}

static int
server_ip_matches(const struct in_addr *address) {
  const mbedtls_x509_sequence *san = &lan.cert.subject_alt_names;
  for(; san; san = san->next) {
    if(san->buf.tag == (MBEDTLS_ASN1_CONTEXT_SPECIFIC | MBEDTLS_X509_SAN_IP_ADDRESS) &&
       san->buf.len == sizeof(*address) && !memcmp(san->buf.p, address, sizeof(*address))) return 1;
  }
  return 0;
}

int
lan_start(void) {
  char path[1200], ip[32];
  const char *root = agent_data_dir();
  struct sockaddr_in addr = {0};
  struct stat st;
  pthread_t thread;
  int err;

  if(root[0] != '/' || strlen(root) + sizeof("/lan/server-key.pem") > sizeof(path))
    return lan_error("data_dir", EINVAL);
  snprintf(path, sizeof(path), "%s/lan/disabled", root);
  if(!lstat(path, &st)) {
    mode = "disabled";
    state = "disabled";
    startup_log("LAN disabled by lan/disabled");
    return 0;
  }
  if(errno != ENOENT) return lan_error("address_read", errno);
  /* Only an explicit HTTPS choice changes the transport. Key material and
   * the presence of a saved IP alone have no bearing on direct access. */
  snprintf(path, sizeof(path), "%s/lan/https", root);
  if(lstat(path, &st)) {
    if(errno != ENOENT) return lan_error("mode_read", errno);
    mode = "direct";
    return 0;
  }
  mode = "paired";
  if(!S_ISREG(st.st_mode)) return lan_error("mode_read", EINVAL);
  snprintf(path, sizeof(path), "%s/lan/address", root);
  if(lstat(path, &st)) return lan_error("address_read", errno);
  if(!S_ISREG(st.st_mode)) return lan_error("address_invalid", EINVAL);
  FILE *f = fopen(path, "r");
  if(!f) return lan_error("address_read", errno);
  char *line = fgets(ip, sizeof(ip), f);
  fclose(f);
  if(!line) return lan_error("address_invalid", EINVAL);
  ip[strcspn(ip, "\r\n")] = 0;
#if defined(__PROSPERO__) || defined(__APPLE__) || defined(__FreeBSD__)
  addr.sin_len = sizeof(addr);
#endif
  addr.sin_family = AF_INET;
  addr.sin_port = htons(AGENT_PORT);
  if(inet_pton(AF_INET, ip, &addr.sin_addr) != 1 || addr.sin_addr.s_addr == htonl(INADDR_ANY) ||
     (ntohl(addr.sin_addr.s_addr) >> 24) == 127)
    return lan_error("address_invalid", EINVAL);
  snprintf(lan.origin, sizeof(lan.origin), "https://%s:%d", ip, AGENT_PORT);
  snprintf(path, sizeof(path), "%s/lan/server-key.pem", root);
  if(lstat(path, &st)) return lan_error("server_key_missing", errno);
  if(!S_ISREG(st.st_mode) || st.st_nlink != 1 || (st.st_mode & 077)) {
    startup_log("LAN server-key.pem mode %04o; use a private regular file with mode 0600",
                (unsigned)st.st_mode & 0777);
    return lan_error("key_permissions", EACCES);
  }

#ifdef __PROSPERO__
  relay_pair = dlsym(RTLD_DEFAULT, "socketpair");
  if(!relay_pair) return lan_error("socketpair", ENOSYS);
#endif
  if(crypto_ready()) return lan_error("crypto_init", -1);
  mbedtls_entropy_init(&lan.entropy);
  mbedtls_ctr_drbg_init(&lan.random);
  mbedtls_ssl_config_init(&lan.config);
  mbedtls_x509_crt_init(&lan.cert);
  mbedtls_x509_crt_init(&lan.clients);
  mbedtls_pk_init(&lan.key);
  err = mbedtls_ctr_drbg_seed(&lan.random, mbedtls_entropy_func, &lan.entropy, NULL, 0);
  if(err) return lan_error("entropy", err);
  err = mbedtls_pk_parse_keyfile(&lan.key, path, NULL, mbedtls_ctr_drbg_random, &lan.random);
  if(err) return lan_error("server_key_invalid", err);
  snprintf(path, sizeof(path), "%s/lan/server.pem", root);
  if((err = mbedtls_x509_crt_parse_file(&lan.cert, path))) return lan_error("server_cert_invalid", err);
  if(mbedtls_x509_time_is_past(&lan.cert.valid_to) || mbedtls_x509_time_is_future(&lan.cert.valid_from))
    return lan_error("certificate_time", EINVAL);
  if(!server_ip_matches(&addr.sin_addr)) return lan_error("certificate_ip_mismatch", EINVAL);
  err = mbedtls_pk_check_pair(&lan.cert.pk, &lan.key, mbedtls_ctr_drbg_random, &lan.random);
  if(err) return lan_error("key_mismatch", err);
  snprintf(path, sizeof(path), "%s/lan/clients-ca.pem", root);
  if((err = mbedtls_x509_crt_parse_file(&lan.clients, path))) return lan_error("client_ca_invalid", err);
  err = mbedtls_ssl_config_defaults(&lan.config, MBEDTLS_SSL_IS_SERVER,
                                    MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT);
  if(err) return lan_error("tls_config", err);
  mbedtls_ssl_conf_rng(&lan.config, mbedtls_ctr_drbg_random, &lan.random);
  mbedtls_ssl_conf_authmode(&lan.config, MBEDTLS_SSL_VERIFY_REQUIRED);
  mbedtls_ssl_conf_ca_chain(&lan.config, &lan.clients, NULL);
  if((err = mbedtls_ssl_conf_own_cert(&lan.config, &lan.cert, &lan.key))) return lan_error("tls_cert", err);

  lan.address = addr;
  lan.listener = open_paired_listener();
  if(lan.listener < 0) return lan_error("bind", errno);
  if(!(lan.http = server_for_tls(lan.origin))) {
    close(lan.listener);
    return lan_error("http", -1);
  }
  if((err = pthread_create(&thread, NULL, accept_clients, NULL))) {
    MHD_stop_daemon(lan.http);
    close(lan.listener);
    return lan_error("thread", err);
  }
  pthread_detach(thread);
  state = "ready";
  notify_localized(AGENT_NAME "\nLAN: %s", AGENT_NAME "\n局域网：%s", lan.origin);
  return 0;
}
