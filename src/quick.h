#ifndef PS5_AGENT_QUICK_H
#define PS5_AGENT_QUICK_H
#include "cJSON.h"
#include <stdint.h>
uint64_t quick_capture_session(int32_t *user);
int quick_capture_status(uint64_t session);
int quick_request(const char *tool, const cJSON *in, cJSON *out, int local);
void quick_start(void);
void quick_reset(void);
#endif
