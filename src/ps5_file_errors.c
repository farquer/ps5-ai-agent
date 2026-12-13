/* PS5 Payload SDK v0.50 libc/syscalls.c returns from these six file
 * functions with the FreeBSD amd64 error flag intact. Adapt ONLY those
 * SDK symbols to POSIX errno, before C treats e.g. ENOENT as descriptor 2.
 * See FreeBSD releng/12.4 lib/libc/amd64/SYS.h (RSYSCALL). No changes to
 * file permissions, arguments or kernel calls. Check again on SDK upgrades. */
#ifdef __PROSPERO__
#include <errno.h>

__attribute__((used,visibility("hidden"))) int
agent_file_error(int code) {
  errno = code > 0 ? code : EIO;
  return -1;
}

/* A push aligns the stack for the SDK call. Pop preserves the carry flag.
 * All six functions have at most four arguments, all passed in registers. */
#define FILE_RESULT(name) \
  __asm__(".text\n.hidden __wrap_" #name "\n.globl __wrap_" #name "\n" \
          "__wrap_" #name ":\n" \
          "pushq %rbp\ncall __real_" #name "\npopq %rbp\n" \
          "jnc 1f\nmovl %eax,%edi\njmp agent_file_error\n1: ret\n")

FILE_RESULT(openat);
FILE_RESULT(fstatat);
FILE_RESULT(mkdirat);
FILE_RESULT(renameat);
FILE_RESULT(unlinkat);
FILE_RESULT(faccessat);
#endif
