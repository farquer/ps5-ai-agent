#ifndef PS5_AI_DIAGNOSTICS_H
#define PS5_AI_DIAGNOSTICS_H

#include "cJSON.h"

enum startup_stage { BOOT_LOG, BOOT_PLATFORM, BOOT_LOCAL, BOOT_SHORTCUT, BOOT_LAN, BOOT_COUNT };
enum { LAUNCHER_UNSUPPORTED = -2 };
void diagnostics_begin(void);
void diagnostics_stage(enum startup_stage stage, int code);
int diagnostics_shortcut(void);
int diagnostics_request(const char *action, const cJSON *in, cJSON *out, int local);

void notify_localized(const char *english, const char *chinese, ...);
const char *notification_language(void);
int notification_error(void);
int platform_init_error(void);
int lan_error_code(void);
int launcher_error(void);
void launcher_assets(cJSON *out);
int launcher_install_mode(const char *title, int (*initialize)(void), int (*install_title)(void), int force);
int platform_retry_launcher(void);

#endif
