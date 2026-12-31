// Keep the signed parent alive so macOS attributes the SQLite read to it.
// Never pass caller-supplied paths, BASH_ENV or CLI test overrides to Bash.
#include <errno.h>
#include <spawn.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>

int main(int argc, char **argv) {
  char *args[] = {PROGRAM, BACKUP_ARGS, NULL};
  char *env[] = {"HOME=" USER_HOME, "USER=" USER_NAME, "PATH=/usr/bin:/bin", NULL};
  if (argc != (int)(sizeof(args) / sizeof(*args)) - 1) return 64;
  for (int i = 1; i < argc; ++i) {
    if (strcmp(argv[i], args[i]) != 0) return 64;
  }

  pid_t pid;
  int rc = posix_spawn(&pid, PROGRAM, NULL, NULL, args, env);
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
