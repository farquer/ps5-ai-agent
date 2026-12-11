/* Optional, mutually authenticated TLS transport for the existing HTTP service. */
#include <arpa/inet.h>
#include <netinet/in.h>
#include <errno.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

#include <microhttpd.h>
#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"

#include "agent.h"

#define LAN_LIMIT 8

static struct {
  int listener;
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

static void *
serve(void *arg) {
  client_t *client = arg;
  mbedtls_ssl_context ssl;
  int pair[2];
  mbedtls_ssl_init(&ssl);
  set_timeout(client->fd);
  if(mbedtls_ssl_setup(&ssl, &lan.config)) goto done;
  mbedtls_ssl_set_bio(&ssl, &client->fd, net_write, net_read, NULL);
  if(mbedtls_ssl_handshake(&ssl) || mbedtls_ssl_get_verify_result(&ssl)) goto done;
  if(socketpair(AF_UNIX, SOCK_STREAM, 0, pair)) goto done;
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

static void *
accept_clients(void *unused) {
  (void)unused;
  for(;;) {
    struct sockaddr_in peer;
    socklen_t size = sizeof(peer);
    int fd = accept(lan.listener, (struct sockaddr *)&peer, &size);
    if(fd < 0) { if(errno != EINTR) sleep(1); continue; }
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

int
lan_start(void) {
  char path[1200], ip[32];
  const char *root = getenv("PS5_AI_AGENT_DATA_DIR");
  struct sockaddr_in addr = {0};
  struct stat st;
  pthread_t thread;
  if(!root || !*root) root = getenv("PS5_AI_DATA_DIR");
  if(!root || !*root) root = AGENT_DATA_DIR;
  if(root[0] != '/' || snprintf(path, sizeof(path), "%s/lan/address", root) >= (int)sizeof(path)) return -1;
  FILE *f = fopen(path, "r");
  if(!f) return errno == ENOENT ? 0 : -1;
  char *line = fgets(ip, sizeof(ip), f);
  fclose(f);
  if(!line) return -1;
  ip[strcspn(ip, "\r\n")] = 0;
  addr.sin_family = AF_INET;
  addr.sin_port = htons(AGENT_PORT);
  if(inet_pton(AF_INET, ip, &addr.sin_addr) != 1 || addr.sin_addr.s_addr == htonl(INADDR_ANY)) return -1;
  snprintf(lan.origin, sizeof(lan.origin), "https://%s:%d", ip, AGENT_PORT);
  mbedtls_entropy_init(&lan.entropy);
  mbedtls_ctr_drbg_init(&lan.random);
  mbedtls_ssl_config_init(&lan.config);
  mbedtls_x509_crt_init(&lan.cert);
  mbedtls_x509_crt_init(&lan.clients);
  mbedtls_pk_init(&lan.key);
  /* Address length check above leaves room for the longest filename. */
  if(strlen(root) + sizeof("/lan/server-key.pem") > sizeof(path)) return -1;
  if(mbedtls_ctr_drbg_seed(&lan.random, mbedtls_entropy_func, &lan.entropy, NULL, 0)) return -1;
  snprintf(path, sizeof(path), "%s/lan/server-key.pem", root);
  if(lstat(path, &st) || !S_ISREG(st.st_mode) || (st.st_mode & 077)) return -1;
  if(mbedtls_pk_parse_keyfile(&lan.key, path, NULL, mbedtls_ctr_drbg_random, &lan.random)) return -1;
  snprintf(path, sizeof(path), "%s/lan/server.pem", root);
  if(mbedtls_x509_crt_parse_file(&lan.cert, path)) return -1;
  snprintf(path, sizeof(path), "%s/lan/clients-ca.pem", root);
  if(mbedtls_x509_crt_parse_file(&lan.clients, path)) return -1;
  if(mbedtls_ssl_config_defaults(&lan.config, MBEDTLS_SSL_IS_SERVER,
                                 MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT)) return -1;
  mbedtls_ssl_conf_rng(&lan.config, mbedtls_ctr_drbg_random, &lan.random);
  mbedtls_ssl_conf_authmode(&lan.config, MBEDTLS_SSL_VERIFY_REQUIRED);
  mbedtls_ssl_conf_ca_chain(&lan.config, &lan.clients, NULL);
  if(mbedtls_ssl_conf_own_cert(&lan.config, &lan.cert, &lan.key)) return -1;
  if((lan.listener = socket(AF_INET, SOCK_STREAM, 0)) < 0) return -1;
  int reuse = 1;
  setsockopt(lan.listener, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));
  if(bind(lan.listener, (struct sockaddr *)&addr, sizeof(addr)) || listen(lan.listener, LAN_LIMIT)) goto failed;
  if(!(lan.http = server_for_tls(lan.origin))) goto failed;
  if(pthread_create(&thread, NULL, accept_clients, NULL)) { MHD_stop_daemon(lan.http); goto failed; }
  pthread_detach(thread);
  platform_notify(AGENT_NAME "\nLAN: %s", lan.origin);
  return 0;
failed:
  close(lan.listener);
  return -1;
}
