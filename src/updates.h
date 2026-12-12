#ifndef PS5_AI_UPDATES_H
#define PS5_AI_UPDATES_H

#include "agent.h"
#include "cJSON.h"

#define UPDATE_META_MAX (256U << 10)
#define UPDATE_ELF_MAX (4U << 20)

/* NULL path reads the fixed GitHub API endpoint. Release paths are generated
 * only from a verified stable version. No client supplies a remote URL. */
int https_update_get(const char *path, size_t expected, https_result_t *out);
int updates_request(const char *action, const cJSON *in, cJSON *out, int local);

#endif
