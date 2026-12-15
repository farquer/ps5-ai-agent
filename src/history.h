#ifndef PS5_AI_HISTORY_H
#define PS5_AI_HISTORY_H

#include <sys/stat.h>
#include <time.h>
#include "cJSON.h"

#define VERSION_LIMIT 5
#define TEXT_LIMIT (1U << 20)

struct document {
  struct stat st;
  char revision[65];
  char *text;
};

struct revision {
  const char *revision;
  const char *text;
  time_t timestamp;
};

/* Views point into the original .bak document or the private archive buffer. */
struct history {
  struct document storage;
  struct revision items[VERSION_LIMIT];
  size_t count;
};

/* The console service owns the file mutex, directory pins and private IO. */
int digest_hex(const char *data, size_t len, char out[65]);
int private_read(const char *name, size_t limit, struct document *doc);
int private_replace(const char *name, const char *text, const struct document *old);
int audit_visible(const char *scope, const char *path, int agent);

int history_load(const char *name, const struct document *backup, struct history *history);
int history_push(const char *name, const char *revision, const struct history *history);
int history_list(const struct history *history, const char *revision, cJSON *out);
void audit_record(const char *operation, const char *scope, const char *path, int status, cJSON *out, int agent);
int audit_list(cJSON *out, int agent);

#endif
