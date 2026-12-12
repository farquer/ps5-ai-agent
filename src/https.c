#include <ctype.h>
#include <errno.h>
#include <netdb.h>
#include <stdio.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#include "mbedtls/ctr_drbg.h"
#include "mbedtls/entropy.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"
#include "mbedtls/x509_crt.h"
#include "psa/crypto.h"

#include "agent.h"
#include "updates.h"

#define IO_TIMEOUT_SECONDS 60
#define HEADER_MAX 65536

static mbedtls_x509_crt g_ca;
static mbedtls_entropy_context g_entropy;
static mbedtls_ctr_drbg_context g_drbg;

static pthread_once_t crypto_once = PTHREAD_ONCE_INIT;
static pthread_once_t provider_once = PTHREAD_ONCE_INIT;
static int crypto_status = -1, provider_status = -1;

static void
init_crypto(void) {
  if(psa_crypto_init() == PSA_SUCCESS) crypto_status = 0;
}

int
crypto_ready(void) {
  pthread_once(&crypto_once, init_crypto);
  return crypto_status;
}

static int
https_init(void) {
  static const unsigned char pers[] = "ps5-ai-agent";
  const asset_t *bundle = asset_find("cacert.pem");
  int ret;

  if(crypto_ready()) return -1;
  mbedtls_x509_crt_init(&g_ca);
  mbedtls_entropy_init(&g_entropy);
  mbedtls_ctr_drbg_init(&g_drbg);
  if(mbedtls_ctr_drbg_seed(&g_drbg, mbedtls_entropy_func, &g_entropy, pers, sizeof(pers) - 1)) return -1;
#ifndef __PROSPERO__
  const char *file = getenv("SSL_CERT_FILE");
  if(file && *file) {
    ret = mbedtls_x509_crt_parse_file(&g_ca, file);
  } else
#endif
  ret = bundle ? mbedtls_x509_crt_parse(&g_ca, bundle->data, bundle->size + 1) : -1;
  return ret < 0 || !g_ca.version ? -1 : 0;
}

static void
init_provider(void) {
  provider_status = https_init();
  if(provider_status) startup_log("Provider TLS initialisation failed");
}

static int
tcp_connect(const char *host, const char *port) {
  struct timeval tv = {IO_TIMEOUT_SECONDS, 0};
  struct addrinfo hints, *list, *ai;
  int fd = -1;

  memset(&hints, 0, sizeof(hints));
  hints.ai_family = AF_UNSPEC;
  hints.ai_socktype = SOCK_STREAM;
  if(getaddrinfo(host, port, &hints, &list)) return -1;
  for(ai = list; ai; ai = ai->ai_next) {
    if((fd = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol)) < 0) continue;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
    if(!connect(fd, ai->ai_addr, ai->ai_addrlen)) break;
    close(fd);
    fd = -1;
  }
  freeaddrinfo(list);
  return fd;
}

#ifndef __PROSPERO__
static int
write_all(int fd, const char *buf, size_t len) {
  while(len) {
    ssize_t n = send(fd, buf, len, 0);
    if(n < 0 && errno == EINTR) continue;
    if(n <= 0) return -1;
    buf += n;
    len -= (size_t)n;
  }
  return 0;
}

/* Desktop test builds may tunnel through an HTTP CONNECT proxy (HTTPS_PROXY). */
static int
proxy_connect(const char *proxy, const char *host) {
  char addr[256], req[512], line[4096];
  const char *port = "80";
  size_t len = 0;
  char *colon;
  int fd;

  if(strncmp(proxy, "http://", 7) || strlen(proxy + 7) >= sizeof(addr)) return -1;
  strcpy(addr, proxy + 7);
  addr[strcspn(addr, "/")] = 0;
  if((colon = strrchr(addr, ':'))) { *colon = 0; port = colon + 1; }
  if((fd = tcp_connect(addr, port)) < 0) return -1;
  snprintf(req, sizeof(req), "CONNECT %s:443 HTTP/1.1\r\nHost: %s:443\r\n\r\n", host, host);
  if(write_all(fd, req, strlen(req))) { close(fd); return -1; }
  while(len < sizeof(line) - 1) {
    if(recv(fd, line + len, 1, 0) != 1) break;
    line[++len] = 0;
    if(len >= 4 && !memcmp(line + len - 4, "\r\n\r\n", 4)) {
      if(!strncmp(line, "HTTP/1.", 7) && !strncmp(line + 8, " 200", 4)) return fd;
      break;
    }
  }
  close(fd);
  return -1;
}
#endif

static int
open_connection(const char *host) {
#ifndef __PROSPERO__
  const char *proxy = getenv("HTTPS_PROXY");
  if(!proxy || !*proxy) proxy = getenv("https_proxy");
  if(proxy && *proxy) return proxy_connect(proxy, host);
#endif
  return tcp_connect(host, "443");
}

static int
bio_send(void *ctx, const unsigned char *buf, size_t len) {
  ssize_t n = send(*(int *)ctx, buf, len, 0);
  if(n >= 0) return (int)n;
  return errno == EINTR ? MBEDTLS_ERR_SSL_WANT_WRITE : MBEDTLS_ERR_NET_SEND_FAILED;
}

static int
bio_recv(void *ctx, unsigned char *buf, size_t len) {
  ssize_t n = recv(*(int *)ctx, buf, len, 0);
  if(n >= 0) return (int)n;
  return errno == EINTR ? MBEDTLS_ERR_SSL_WANT_READ : MBEDTLS_ERR_NET_RECV_FAILED;
}

static int
ssl_write_all(mbedtls_ssl_context *ssl, const char *buf, size_t len) {
  while(len) {
    int n = mbedtls_ssl_write(ssl, (const unsigned char *)buf, len);
    if(n == MBEDTLS_ERR_SSL_WANT_READ || n == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
    if(n <= 0) return -1;
    buf += n;
    len -= (size_t)n;
  }
  return 0;
}

static const char *
find_header_end(const char *buf, size_t len) {
  for(size_t i = 3; i < len; i++) {
    if(buf[i - 3] == '\r' && buf[i - 2] == '\n' && buf[i - 1] == '\r' && buf[i] == '\n') return buf + i + 1;
  }
  return NULL;
}

static int
header_is(const char *line, const char *name, const char **value) {
  size_t n = strlen(name);
  if(strncasecmp(line, name, n) || line[n] != ':') return 0;
  for(*value = line + n + 1; **value == ' ' || **value == '\t'; (*value)++);
  return 1;
}

/* Decode a chunked body in place. Returns the decoded size or -1 if incomplete/invalid. */
static long
dechunk(char *body, size_t len) {
  size_t in = 0, out = 0;

  for(;;) {
    char *end;
    unsigned long n;
    if(in >= len || !isxdigit((unsigned char)body[in])) return -1;
    n = strtoul(body + in, &end, 16);
    if(!(end = memchr(body + in, '\n', len - in))) return -1;
    in = (size_t)(end - body) + 1;
    if(!n) return (long)out;
    if(n > len - in || len - in - n < 2 || body[in + n] != '\r' || body[in + n + 1] != '\n') return -1;
    memmove(body + out, body + in, n);
    out += n;
    in += n + 2;
  }
}

static void
parse_response(char *raw, size_t len, https_result_t *out) {
  const char *end = find_header_end(raw, len), *value;
  long content_length = -1;
  int chunked = 0;
  size_t head, body_len;

  if(!end || sscanf(raw, "HTTP/1.%*d %d", &out->status) != 1) { out->status = 0; return; }
  head = (size_t)(end - raw);
  for(char *line = strstr(raw, "\r\n") + 2; line < end - 2; line = strstr(line, "\r\n") + 2) {
    if(header_is(line, "Content-Length", &value)) content_length = strtol(value, NULL, 10);
    if(header_is(line, "Transfer-Encoding", &value) && !strncasecmp(value, "chunked", 7)) chunked = 1;
  }
  body_len = len - head;
  memmove(raw, raw + head, body_len);
  if(chunked) {
    long n = dechunk(raw, body_len);
    if(n < 0) return;
    body_len = (size_t)n;
  } else if(content_length >= 0) {
    if(body_len < (size_t)content_length) return;
    body_len = (size_t)content_length;
  }
  raw[body_len] = 0;
  out->body = raw;
  out->size = body_len;
}

static int
response_complete(const char *raw, size_t len) {
  const char *end = find_header_end(raw, len), *value;

  if(!end) return 0;
  for(const char *line = strstr(raw, "\r\n") + 2; line < end - 2; line = strstr(line, "\r\n") + 2) {
    if(header_is(line, "Content-Length", &value)) return len - (size_t)(end - raw) >= (size_t)strtol(value, NULL, 10);
    if(header_is(line, "Transfer-Encoding", &value)) return len >= 5 && !memcmp(raw + len - 5, "0\r\n\r\n", 5);
  }
  return 0;
}

/* Keep redirects disabled for all provider requests. A release GET can
 * inspect one Location header before the response buffer is compacted. */
static char *
release_location(const char *raw, size_t len) {
  const char *end = find_header_end(raw, len), *value;
  if(!end || (size_t)(end - raw) > HEADER_MAX || memchr(raw, 0, end - raw)) return NULL;
  const char *location = NULL;
  size_t size = 0;
  for(const char *line = raw; line < end - 2;) {
    const char *next = strstr(line, "\r\n");
    if(!next) return NULL;
    if(header_is(line, "Location", &value)) {
      if(location || value >= next || next - value > 4096) return NULL;
      for(const char *p = value; p < next; ++p)
        if((unsigned char)*p < 33 || (unsigned char)*p > 126 || *p == '\\' || *p == '#') return NULL;
      location = value;
      size = (size_t)(next - value);
    }
    line = next + 2;
  }
  return location ? strndup(location, size) : NULL;
}

static int
request(const char *host, const char *method, const char *path,
        const char *headers, const char *body, size_t size,
        https_result_t *out, const char *accept, size_t limit, char **location) {
  const size_t cap = limit + HEADER_MAX;
  mbedtls_ssl_context ssl;
  mbedtls_ssl_config conf;
  char *request = NULL, *raw = NULL;
  size_t len = 0;
  int fd = -1, ret = -1, n;

  memset(out, 0, sizeof(*out));
  pthread_once(&provider_once, init_provider);
  if(provider_status) return -1;
  mbedtls_ssl_init(&ssl);
  mbedtls_ssl_config_init(&conf);
  if(mbedtls_ssl_config_defaults(&conf, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT)) goto done;
  mbedtls_ssl_conf_authmode(&conf, MBEDTLS_SSL_VERIFY_REQUIRED);
  mbedtls_ssl_conf_ca_chain(&conf, &g_ca, NULL);
  mbedtls_ssl_conf_rng(&conf, mbedtls_ctr_drbg_random, &g_drbg);
  if(mbedtls_ssl_setup(&ssl, &conf) || mbedtls_ssl_set_hostname(&ssl, host)) goto done;
  if((fd = open_connection(host)) < 0) goto done;
  mbedtls_ssl_set_bio(&ssl, &fd, bio_send, bio_recv, NULL);
  while((n = mbedtls_ssl_handshake(&ssl))) {
    if(n != MBEDTLS_ERR_SSL_WANT_READ && n != MBEDTLS_ERR_SSL_WANT_WRITE) {
      fprintf(stderr, "TLS handshake with %s failed: -0x%04x\n", host, (unsigned)-n);
      goto done;
    }
  }

  n = asprintf(&request, "%s %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: ps5-ai-agent/" VERSION_TAG
               "\r\nAccept: %s\r\nConnection: close\r\nContent-Length: %zu\r\n%s\r\n",
               method, path, host, accept, size, headers);
  if(n < 0) { request = NULL; goto done; }
  if(ssl_write_all(&ssl, request, (size_t)n) || ssl_write_all(&ssl, body, size)) goto done;

  if(!(raw = malloc(cap + 1))) goto done;
  while(len < cap) {
    n = mbedtls_ssl_read(&ssl, (unsigned char *)raw + len, cap - len);
    if(n == MBEDTLS_ERR_SSL_WANT_READ || n == MBEDTLS_ERR_SSL_WANT_WRITE ||
       n == MBEDTLS_ERR_SSL_RECEIVED_NEW_SESSION_TICKET) continue;
    if(n <= 0) break;
    len += (size_t)n;
    raw[len] = 0;
    if(response_complete(raw, len)) break;
  }
  raw[len] = 0;
  if(location) *location = release_location(raw, len);
  parse_response(raw, len, out);
  if(out->status) {
    ret = 0;
    if(!out->body) free(raw);
    raw = NULL;
  }
  mbedtls_ssl_close_notify(&ssl);

done:
  if(ret) memset(out, 0, sizeof(*out));
  free(raw);
  free(request);
  if(fd >= 0) close(fd);
  mbedtls_ssl_free(&ssl);
  mbedtls_ssl_config_free(&conf);
  return ret;
}

int
https_request(const char *host, const char *method, const char *path,
              const char *headers, const char *body, size_t size,
              https_result_t *out) {
  return request(host, method, path, headers, body, size, out, "application/json",
                 PROVIDER_RESPONSE_MAX, NULL);
}

int
https_update_get(const char *path, size_t expected, https_result_t *out) {
  if(!path)
    return request("api.github.com", "GET", "/repos/farquer/ps5-ai-agent/releases/latest",
                   "", NULL, 0, out, "application/vnd.github+json", UPDATE_META_MAX, NULL);

  /* The caller generates the initial path solely from the validated tag.
   * GitHub's signed URL stays private and cannot change the host or repo. */
  static const char host[] = "release-assets.githubusercontent.com";
  static const char prefix[] = "https://release-assets.githubusercontent.com/github-production-release-asset/1492302896/";
  char *location = NULL;
  if(expected > UPDATE_ELF_MAX) return -1;
  int rc = request("github.com", "GET", path, "", NULL, 0, out,
                   "application/octet-stream", expected, &location);
  if(!rc && out->status == 302) {
    free(out->body);
    memset(out, 0, sizeof(*out));
    rc = -1;
    if(location && !strncmp(location, prefix, sizeof(prefix)-1)) {
      const char *id = location + sizeof(prefix)-1;
      size_t n = strspn(id, "0123456789abcdefABCDEF-");
      if(n == 36 && (id[n] == '?' || !id[n]))
        rc = request(host, "GET", location + 8 + strlen(host), "", NULL, 0, out,
                     "application/octet-stream", expected, NULL);
    }
  }
  free(location);
  return rc;
}
