#ifndef PS5_AI_DEVICE_H
#define PS5_AI_DEVICE_H
#include "cJSON.h"
#include <time.h>
int device_fresh_image(struct timespec start, cJSON *out);
int device_request(const char *tool, const cJSON *request, cJSON *out, int local);
int device_vision(const char *provider, const char *model);
int device_image_valid(const char *url);
#endif
