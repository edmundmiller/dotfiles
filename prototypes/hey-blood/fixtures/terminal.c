// Test-only adapter: attach a real PTY to all streams or stderr alone.
// Forward the terminal bytes without line decoding and preserve child status.
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __APPLE__
#include <util.h>
#else
#include <pty.h>
#endif

int main(int argc, char **argv) {
  if (argc < 3) return 125;
  int first = !strcmp(argv[1], "stderr") ? 2 : 0;
  int master, slave;
  if (openpty(&master, &slave, NULL, NULL, NULL)) {
    perror("openpty");
    return 125;
  }
  pid_t pid = fork();
  if (pid < 0) return 125;
  if (!pid) {
    close(master);
    for (int fd = first; fd <= 2; ++fd)
      if (dup2(slave, fd) < 0) _exit(125);
    close(slave);
    execv(argv[2], argv + 2);
    _exit(127);
  }
  close(slave);
  char data[4096];
  for (;;) {
    ssize_t n = read(master, data, sizeof(data));
    if (n < 0 && errno == EINTR) continue;
    if (!n || (n < 0 && errno == EIO)) break;
    if (n < 0 || fwrite(data, 1, n, stderr) != (size_t)n) return 125;
  }
  close(master);
  int status;
  while (waitpid(pid, &status, 0) < 0)
    if (errno != EINTR) return 125;
  return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
