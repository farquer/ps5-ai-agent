/* SDK v0.50 samples/hello_world/main.c notification ABI.
 * No HTTP, model, credential, process-management or installer code. */
#include "boot.h"
typedef struct {
  char reserved[45];
  char message[3075];
} probe_notice;
_Static_assert(sizeof(probe_notice) == 3120, "notification ABI");
int sceKernelSendNotificationRequest(int, probe_notice *, size_t, int);

int main(void) {
  const char *stage;
  int error = boot_record(AGENT_DATA_DIR "/probe.log", "probe", &stage);
  probe_notice notice = {0};
  snprintf(notice.message, sizeof(notice.message),
           AGENT_NAME " " VERSION_TAG " PROBE\nprobe.log %s (errno %d)", stage, error);
  int result = sceKernelSendNotificationRequest(0, &notice, sizeof(notice), 0);
  return error ? error : result;
}
