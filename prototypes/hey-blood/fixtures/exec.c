// Configure POSIX state before exec or report what reached the pinned target.
// All expected values and pass/fail decisions live in the Blood tests.
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>

static int setup(const char *mode) {
  sigset_t mask;
  sigemptyset(&mask);
  if (strstr(mode, "pending")) sigaddset(&mask, SIGPIPE);
  if (sigprocmask(SIG_SETMASK, &mask, NULL)) return 125;
  void (*fault)(int) = strstr(mode, "ignore") ? SIG_IGN : SIG_DFL;
  if (signal(SIGBUS, fault) == SIG_ERR || signal(SIGSEGV, fault) == SIG_ERR ||
      signal(SIGPIPE, !strcmp(mode, "ignore-pipe") ? SIG_IGN : SIG_DFL) == SIG_ERR)
    return 125;
  if (strstr(mode, "pending") && raise(SIGPIPE)) return 125;
  if (!strcmp(mode, "fds") && dup2(1, 17) < 0) return 125;
  if (!strcmp(mode, "limit")) {
    struct rlimit limit = {4, 4};
    if (setrlimit(RLIMIT_NOFILE, &limit)) return 125;
  }
#ifdef __linux__
  if (!strcmp(mode, "memory")) {
    struct rlimit limit = {1UL << 30, 1UL << 30};
    if (setrlimit(RLIMIT_AS, &limit)) return 125;
  }
#endif
  return 0;
}

int main(int argc, char **argv) {
  if (argc < 3) return 125;
  if (strcmp(argv[1], "run")) {
    if (setup(argv[1])) return 125;
    execv(argv[2], argv + 2);
    return 125;
  }
  const char *op = argv[2];
  if (!strcmp(op, "advisory")) {
    for (int i = 1; i < argc; ++i) printf("[%s]", argv[i]);
  } else if (!strcmp(op, "startup")) {
    printf("%s\n%s\n", getenv("PYTHONINSPECT"), getenv("PYTHONPATH"));
  } else if (!strcmp(op, "fds")) {
    for (int fd = 3; fd < 256; fd++)
      if (fcntl(fd, F_GETFD) >= 0) printf("%d\n", fd);
  } else if (!strcmp(op, "pipe")) {
    raise(SIGPIPE);
  } else if (!strcmp(op, "tty")) {
    printf("%d %d %d\n", isatty(0), isatty(1), isatty(2));
  } else if (!strcmp(op, "live")) {
    printf("%ld\n", (long)getpid());
    fflush(stdout);
    char line[128];
    while (fgets(line, sizeof(line), stdin)) {
      fputs(line, stdout);
      fflush(stdout);
    }
  } else {
    struct sigaction bus, segv;
    sigset_t pending, blocked;
    if (sigaction(SIGBUS, NULL, &bus) || sigaction(SIGSEGV, NULL, &segv) ||
        sigpending(&pending) || sigprocmask(SIG_BLOCK, NULL, &blocked)) return 125;
    printf("%d %d %d %d\n", bus.sa_handler == SIG_IGN, segv.sa_handler == SIG_IGN,
           sigismember(&blocked, SIGPIPE), sigismember(&pending, SIGPIPE));
  }
  return 23;
}
