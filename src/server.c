#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>

#include <microhttpd.h>

#include "agent.h"
#include "lan_network.h"

typedef struct request {
  char *body;
  size_t size;
  int too_large;
} request_t;

static int
is_api(const char *url) {
  return !strcmp(url, "/api/workbuddy/config") || !strncmp(url, "/api/console/", 13) || !strncmp(url, "/api/profile/", 13) || !strcmp(url, "/api/edit") || !strcmp(url, "/api/models");
}

static enum MHD_Result
send_response(struct MHD_Connection *conn, response_t *r) {
  struct MHD_Response *resp;
  enum MHD_Result ret;

  if(r->static_body) {
    resp = MHD_create_response_from_buffer(r->size, (void *)r->static_body, MHD_RESPMEM_PERSISTENT);
  } else {
    resp = MHD_create_response_from_buffer(r->size, r->body, MHD_RESPMEM_MUST_FREE);
  }
  if(!resp) {
    free(r->body);
    return MHD_NO;
  }
  if(r->type) MHD_add_response_header(resp, MHD_HTTP_HEADER_CONTENT_TYPE, r->type);
  if(r->location) MHD_add_response_header(resp, MHD_HTTP_HEADER_LOCATION, r->location);
  if(r->no_store) MHD_add_response_header(resp, MHD_HTTP_HEADER_CACHE_CONTROL, "no-store");
  MHD_add_response_header(resp, "Referrer-Policy", "no-referrer");
  MHD_add_response_header(resp, "X-Frame-Options", "DENY");
  MHD_add_response_header(resp, "X-PS5-AI-Agent", VERSION_TAG);
  MHD_add_response_header(resp, "X-Content-Type-Options", "nosniff");
  ret = MHD_queue_response(conn, r->status, resp);
  MHD_destroy_response(resp);
  return ret;
}

static enum MHD_Result
on_request(void *cls, struct MHD_Connection *conn, const char *url, const char *method,
           const char *version, const char *upload, size_t *upload_size, void **con_cls) {
  request_t *req = *con_cls;
  response_t r;

  const char *origin = cls;
  (void)version;
  if(!req) {
    if(!(req = calloc(1, sizeof(*req)))) return MHD_NO;
    *con_cls = req;
    return MHD_YES;
  }
  if(*upload_size) {
    if(req->too_large || *upload_size > REQUEST_MAX - req->size) {
      req->too_large = 1;
    } else {
      char *grown = realloc(req->body, req->size + *upload_size + 1);
      if(!grown) return MHD_NO;
      req->body = grown;
      memcpy(req->body + req->size, upload, *upload_size);
      req->size += *upload_size;
      req->body[req->size] = 0;
    }
    *upload_size = 0;
    return MHD_YES;
  }

  memset(&r, 0, sizeof(r));
  const char *host = MHD_lookup_connection_value(conn, MHD_HEADER_KIND, "Host");
  /* The plain LAN UI must only load under its own numeric IP and port. */
  if(!strncmp(origin, "http://", 7) && strcmp(origin, "http://" AGENT_HOST ":" AGENT_PORT_STR) &&
     (!host || strcmp(host, origin+7))) {
    r.status = 403;
    r.no_store = 1;
  } else if(!strcmp(url, "/api/status") && !strcmp(method, "GET")) {
    lan_info_t lan = lan_info();
#ifdef __PROSPERO__
    const char *platform = "PS5";
#else
    const char *platform = "Desktop C";
#endif
    r.body = NULL;
    int count = asprintf(&r.body,
        "{\"service\":\"ps5-ai-agent\",\"consoleTools\":true,\"platform\":\"%s\","
        "\"version\":\"" VERSION_TAG "\",\"local\":\"%s\",\"lan\":\"%s\",\"lanMode\":\"%s\",\"lanUrl\":\"%s\",\"shortcut\":\"%s\"}",
        platform, local_status(), lan.status, lan.mode, lan.url, shortcut_status());
    if(count < 0) return MHD_NO;
    r.size = (size_t)count;
    r.status = 200;
    r.no_store = 1;
    r.type = "application/json";
  } else if(is_api(url)) {
    api_handle(url, method, host,
               MHD_lookup_connection_value(conn, MHD_HEADER_KIND, "Origin"),
               origin, MHD_lookup_connection_value(conn, MHD_HEADER_KIND, "Content-Type"),
               req->body, req->too_large ? (size_t)REQUEST_MAX + 1 : req->size, &r);
  } else if(!strcmp(method, "GET") || !strcmp(method, "HEAD")) {
    static_handle(url, &r);
    r.no_store = 1;
  } else {
    r.status = 405;
  }
  return send_response(conn, &r);
}

static void
on_completed(void *cls, struct MHD_Connection *conn, void **con_cls, enum MHD_RequestTerminationCode toe) {
  request_t *req = *con_cls;

  (void)cls;
  (void)conn;
  (void)toe;
  if(req) {
    free(req->body);
    free(req);
  }
  *con_cls = NULL;
}

static enum MHD_Result
accept_lan(void *cls, const struct sockaddr *peer, socklen_t size) {
  return lan_same_network(cls, peer, size) ? MHD_YES : MHD_NO;
}

static struct MHD_Daemon *
bind_http(unsigned short port, uint32_t ip, const char *origin, const struct lan_network *network) {
  struct sockaddr_in addr = {0};
#if defined(__PROSPERO__) || defined(__APPLE__) || defined(__FreeBSD__)
  addr.sin_len = sizeof(addr);
#endif
  addr.sin_family = AF_INET;
  addr.sin_port = htons(port);
  addr.sin_addr.s_addr = htonl(ip);
  return MHD_start_daemon(MHD_USE_INTERNAL_POLLING_THREAD | MHD_USE_THREAD_PER_CONNECTION | MHD_USE_ITC,
                          port, network ? accept_lan : NULL, (void *)network, &on_request, (void *)origin,
                          MHD_OPTION_SOCK_ADDR_LEN, (socklen_t)sizeof(addr), (const struct sockaddr *)&addr,
                          MHD_OPTION_CONNECTION_LIMIT, (unsigned)16,
                          MHD_OPTION_CONNECTION_TIMEOUT, (unsigned)90,
                          MHD_OPTION_NOTIFY_COMPLETED, &on_completed, NULL, MHD_OPTION_END);
}

/* The main thread owns the loopback listener for the life of the process. */
static struct MHD_Daemon *local_http;

int
server_start(unsigned short port) {
  local_http = bind_http(port, INADDR_LOOPBACK, "http://" AGENT_HOST ":" AGENT_PORT_STR, NULL);
  return local_http ? 0 : -1;
}

void
server_stop(void) {
  if(local_http) MHD_stop_daemon(local_http);
  local_http = NULL;
}

struct MHD_Daemon *
server_for_lan(const char *origin, const struct lan_network *network) {
  return bind_http(AGENT_PORT, network->ip, origin, network);
}

/* Only authenticated TLS streams are passed to this HTTP parser. */
struct MHD_Daemon *
server_for_tls(const char *origin) {
  return MHD_start_daemon(MHD_USE_INTERNAL_POLLING_THREAD | MHD_USE_THREAD_PER_CONNECTION |
                          MHD_USE_NO_LISTEN_SOCKET, 0, NULL, NULL, &on_request, (void *)origin,
                          MHD_OPTION_CONNECTION_TIMEOUT, (unsigned)90,
                          MHD_OPTION_NOTIFY_COMPLETED, &on_completed, NULL, MHD_OPTION_END);
}
