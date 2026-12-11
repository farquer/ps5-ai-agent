#include <fcntl.h>
#include <unistd.h>
#include <sys/types.h>

#if defined(__PROSPERO__) || defined(__FreeBSD__)
#include <sys/sysctl.h>
#endif

#include "mbedtls/entropy.h"

int mbedtls_hardware_poll(void *data, unsigned char *out, size_t len, size_t *olen);

static int
kernel_random(unsigned char *out, size_t len) {
#if defined(KERN_ARND)
  int mib[2] = {CTL_KERN, KERN_ARND};

  for(size_t off = 0; off < len;) {
    size_t n = len - off;
    if(sysctl(mib, 2, out + off, &n, NULL, 0) || !n) return -1;
    off += n;
  }
  return 0;
#else
  (void)out;
  (void)len;
  return -1;
#endif
}

static int
urandom(unsigned char *out, size_t len) {
  int fd = open("/dev/urandom", O_RDONLY);

  if(fd < 0) return -1;
  for(size_t off = 0; off < len;) {
    ssize_t n = read(fd, out + off, len - off);
    if(n <= 0) { close(fd); return -1; }
    off += (size_t)n;
  }
  close(fd);
  return 0;
}

int
mbedtls_hardware_poll(void *data, unsigned char *out, size_t len, size_t *olen) {
  (void)data;
  *olen = 0;
  if(kernel_random(out, len) && urandom(out, len)) return MBEDTLS_ERR_ENTROPY_SOURCE_FAILED;
  *olen = len;
  return 0;
}
