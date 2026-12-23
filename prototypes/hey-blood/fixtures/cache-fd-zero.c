#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

uint64_t hey_freshness_lock(const uint8_t *path, size_t n);
uint64_t hey_freshness_cache_size(uint64_t token);
uint64_t hey_freshness_cache_read(uint64_t token, uint8_t *dst, size_t capacity);
void hey_freshness_unlock(uint64_t token);
uint8_t hey_freshness_cache_write(uint64_t token, uint64_t attempt, uint8_t fresh);

static int mark(const char *path) {
  int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
  if (fd < 0) return 1;
  return close(fd) != 0;
}

static int slow_task(void) {
  const char *started = getenv("HEY_SLOW_STARTED");
  const char *late = getenv("HEY_SLOW_LATE");
  if (!started || !late) return 90;
  pid_t child = fork();
  if (child < 0) return 91;
  if (child == 0) {
    if (mark(started)) _exit(92);
    sleep(5);
    _exit(mark(late) ? 93 : 0);
  }
  int status = 0;
  while (waitpid(child, &status, 0) < 0) {
    if (errno != EINTR) return 94;
  }
  return 23;
}

int main(int argc, char **argv) {
  if (getenv("HEY_SLOW_STARTED")) return slow_task();
  if (argc != 2 || close(STDIN_FILENO) != 0) return 2;
  const uint8_t *path = (const uint8_t *)argv[1];
  uint64_t token = hey_freshness_lock(path, strlen(argv[1]));
  if (token != 1) return 1;
  if (!hey_freshness_cache_write(token, 1700000000123ULL, 1)) {
    hey_freshness_unlock(token);
    return 3;
  }
  uint8_t bytes[128];
  const char *expected = "{\"attempt\":1700000000.123,\"fresh\":true}";
  uint64_t size_token = hey_freshness_cache_size(token);
  uint64_t size = size_token ? size_token - 1 : 0;
  if (size != strlen(expected) || size > sizeof(bytes) ||
      hey_freshness_cache_read(token, bytes, (size_t)size) != size ||
      memcmp(bytes, expected, (size_t)size) != 0) {
    hey_freshness_unlock(token);
    return 4;
  }
  hey_freshness_unlock(token);
  errno = 0;
  return fcntl(STDIN_FILENO, F_GETFD) == -1 && errno == EBADF ? 0 : 5;
}
