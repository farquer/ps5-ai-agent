#ifndef PS5_AI_SKILL_STORE_H
#define PS5_AI_SKILL_STORE_H

#include "cJSON.h"

/* Called after the console API's origin, JSON, UTF-8 and embedded NUL checks. */
int skill_request(const char *action, const cJSON *in, cJSON *out, int local);
/* Caller owns the returned SKILL.md. Unknown, disabled and unsafe skills return NULL. */
char *skill_prompt(const char *id);

#endif
