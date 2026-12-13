#ifndef PS5_AGENT_QUICK_H
#define PS5_AGENT_QUICK_H
#include "cJSON.h"
int quick_request(const char *tool, const cJSON *in, cJSON *out, int local);
void quick_start(void);
void quick_reset(void);
#endif
