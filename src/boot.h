#ifndef PS5_AGENT_BOOT_H
#define PS5_AGENT_BOOT_H

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
#include "agent.h"

/* Fixed locations only. Use ordinary filesystem calls, independent of the
 * service's descriptor-relative file APIs, stdio streams and environment. */
#ifndef AGENT_BOOT_PARENT
#define AGENT_BOOT_PARENT "/data"
#endif
static int
boot_dir(const char *path, mode_t mode) {
  struct stat st;
  if(mkdir(path, mode) == 0) return 0;
  if(errno != EEXIST || lstat(path, &st)) return -1;
  if(S_ISDIR(st.st_mode)) return 0;
  errno = ENOTDIR;
  return -1;
}

static int
boot_record(const char *file, const char *kind, const char **stage) {
  char tmp[256], line[160];
  *stage = "data";
  struct stat parent;
  if(lstat(AGENT_BOOT_PARENT,&parent)) return errno;
  if(!S_ISDIR(parent.st_mode)) return ENOTDIR;
  *stage = "project";
  if(boot_dir(AGENT_DATA_DIR, 0700)) return errno;
  *stage = "open";
  long pid = (long)getpid();
  int n = snprintf(tmp, sizeof(tmp), "%s.%ld.tmp", file, pid);
  if(n < 0 || (size_t)n >= sizeof(tmp)) return ENAMETOOLONG;
  int len = snprintf(line, sizeof(line), AGENT_NAME " " VERSION_TAG " %s entered main (PID %ld)\n", kind, pid);
  if(len < 0 || (size_t)len >= sizeof(line)) return EINVAL;
  int fd = open(tmp, O_CREAT | O_EXCL | O_NOFOLLOW | O_WRONLY, 0600);
  if(fd < 0) return errno;
  *stage = "write";
  ssize_t written = write(fd, line, (size_t)len);
  int error = written < 0 ? errno : written == len ? 0 : EIO;
  if(!error) (void)fsync(fd);
  if(close(fd) && !error) error = errno;
  if(!error) {
    *stage = "rename";
    if(!rename(tmp, file)) {
      *stage = "saved";
      return 0;
    }
    error = errno;
  }
  unlink(tmp);
  return error;
}
#endif
