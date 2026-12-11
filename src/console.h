#ifndef PS5_AI_CONSOLE_H
#define PS5_AI_CONSOLE_H
#include <stddef.h>
#include "cJSON.h"

void console_telemetry(cJSON *result);
int console_request(const char *action, const cJSON *in, const char *raw, size_t size, cJSON **result);
#endif
