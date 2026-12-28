// Full Disk Access is granted to this signed launcher, and macOS attributes
// its child processes to it. So it spawns PROGRAM and waits; exec would hand
// the process to PROGRAM's own, ungranted identity.
#include <errno.h>
#include <spawn.h>
#include <stdio.h>
#include <sys/wait.h>

extern char **environ;

int main(int argc, char **argv) {
  (void)argc;
  argv[0] = PROGRAM;
  pid_t pid;
  int rc = posix_spawn(&pid, PROGRAM, NULL, NULL, argv, environ);
  if (rc != 0) {
    errno = rc;
    perror(PROGRAM);
    return 127;
  }
  int status;
  while (waitpid(pid, &status, 0) < 0) {
    if (errno != EINTR) {
      perror("waitpid");
      return 1;
    }
  }
  return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
