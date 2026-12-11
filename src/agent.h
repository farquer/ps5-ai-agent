#ifndef PS5_AI_AGENT_H
#define PS5_AI_AGENT_H

#include <stddef.h>

#define AGENT_NAME "PS5 AI Agent"
#define AGENT_HOST "127.0.0.1"
#define AGENT_PORT 3010
#define AGENT_PORT_STR "3010"
#define AGENT_DATA_DIR "/data/homebrew/ps5-ai-agent"
#define LAUNCHER_TITLE_ID "AIAG03010"
#define LAUNCHER_DIR "/user/app/" LAUNCHER_TITLE_ID
#define REQUEST_MAX (8 << 20)
#define PROVIDER_RESPONSE_MAX (8 << 20)

typedef struct asset {
  const char *name;
  const char *mime;
  const unsigned char *data;
  size_t size;
} asset_t;

extern const asset_t assets[];
const asset_t *asset_find(const char *name);

typedef enum { STYLE_OPENAI, STYLE_ANTHROPIC } provider_style_t;

typedef struct provider {
  const char *name;
  const char *profile;
  const char *host;
  const char *base_path;
  provider_style_t style;
} provider_t;

const provider_t *provider_find(const char *name);

typedef struct response {
  unsigned status;
  const char *type;
  const char *location;
  int no_store;
  char *body;
  size_t size;
  const unsigned char *static_body;
} response_t;

void api_handle(const char *path, const char *method, const char *host,
                const char *origin, const char *allowed_origin, const char *content_type,
                const char *body, size_t size, response_t *out);
void static_handle(const char *path, response_t *out);

int profile_path(const provider_t *p, char *out, size_t size);
int profile_read(const char *path, char **key, char **model);
int profile_store(const char *path, const char *key, const char *model);

typedef struct https_result {
  int status;
  char *body;
  size_t size;
} https_result_t;

int https_init(void);
int https_request(const char *host, const char *method, const char *path,
                  const char *headers, const char *body, size_t size,
                  https_result_t *out);

int lan_start(void);
struct MHD_Daemon *server_for_tls(const char *origin);
int server_start(unsigned short port);

void platform_init(void);
void platform_notify(const char *fmt, ...);
int platform_install_launcher(void);

#endif
