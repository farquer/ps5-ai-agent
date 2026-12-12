#ifndef PS5_AI_POLICIES_H
#define PS5_AI_POLICIES_H
#include "cJSON.h"
int policy_permits(const char *scope, const char *path, int write);
void policy_written(void);
void policy_revoke_temporary(void);
int policy_ai(void);
int policy_request(const char *action, const cJSON *in, cJSON *out, int local);
int memory_request(const char *action, const cJSON *in, cJSON *out);
cJSON *agent_parse_object(const char *bytes, size_t len);
#endif
