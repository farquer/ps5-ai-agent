#ifndef PS5_AI_AGENT_H
#define PS5_AI_AGENT_H

#include <stddef.h>

#define AGENT_NAME "PS5 AI Agent"
#define AGENT_HOST "127.0.0.1"
#define AGENT_PORT 3010
#define AGENT_PORT_STR "3010"
#define AGENT_DATA_DIR "/data/ps5-ai-agent"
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

const char *agent_data_dir(void);
int agent_open_root(void);
int agent_prepare_directory(const char *path);
int agent_write_private(const char *path, const char *text, size_t len);
int profile_path(const provider_t *p, char *out, size_t size);
int profile_read(const char *path, char **key, char **model);
int profile_store(const char *path, const char *key, const char *model);

typedef struct https_result {
  int status;
  char *body;
  size_t size;
} https_result_t;

int crypto_ready(void);
int https_request(const char *host, const char *method, const char *path,
                  const char *headers, const char *body, size_t size,
                  https_result_t *out);

int lan_start(void);
struct MHD_Daemon *server_for_tls(const char *origin);
int server_start(unsigned short port);
int server_needs_restart(void);
void server_stop(void);
void lan_resume(void);

const char *local_status(void);
const char *lan_status(void);
typedef struct lan_info {
  const char *mode;
  const char *status;
  char url[64];
} lan_info_t;
lan_info_t lan_info(void);
int lan_refresh(void);
const char *shortcut_status(void);
int startup_log_open(void);
void startup_log(const char *fmt, ...);
void platform_init(void);
void platform_boot_notice(const char *stage, int error);
void platform_notify(const char *fmt, ...);
enum { LAUNCHER_FAILED = -1, LAUNCHER_REGISTERED = 0, LAUNCHER_CACHED = 1 };
int launcher_install(const char *title, int (*initialize)(void), int (*install_title)(void));
int platform_install_launcher(void);

#endif
