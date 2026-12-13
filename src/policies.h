#ifndef PS5_AI_POLICIES_H
#define PS5_AI_POLICIES_H
#include "cJSON.h"
int policy_permits(const char *scope, const char *path, int write);
void policy_written(void);
void policy_revoke_temporary(void);
int policy_ai_status(void);
int policy_quick_revision(void);
cJSON *quick_load_settings(void);
int quick_store_settings(const cJSON *prefs);
/* -1 stale revision, 0 disabled, 1 inspect, 2 edit. */
int policy_agent_access(const cJSON *request);
int policy_request(const char *action, const cJSON *in, cJSON *out, int local);
int memory_request(const char *action, const cJSON *in, cJSON *out);
cJSON *agent_parse_object(const char *bytes, size_t len);
#endif
