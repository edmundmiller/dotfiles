// Program Status Protocol (OSC 7501) reports for native hey tasks:
// https://www.superlogical.com/rex/docs/build/program-status
// The id=hey child record leaves the terminal's root record to its program,
// such as an agent that runs hey.
#ifndef HEY_PROGRAM_STATUS_H
#define HEY_PROGRAM_STATUS_H
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int hey_status_fd = -1;
static char hey_status_task[64] = "hey";

// message must be printable ASCII; callers pass literals or checked text.
static void hey_status_report(const char *state, const char *kind, const char *message) {
  if (hey_status_fd < 0) return;
  static const char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  const unsigned char *text = (const unsigned char *)message;
  size_t length = strnlen(message, 192);
  char encoded[260];
  size_t used = 0;
  for (size_t i = 0; i < length; i += 3) {
    unsigned value = text[i] << 16 | (i + 1 < length ? text[i + 1] << 8 : 0) | (i + 2 < length ? text[i + 2] : 0);
    encoded[used++] = digits[value >> 18 & 63];
    encoded[used++] = digits[value >> 12 & 63];
    encoded[used++] = i + 1 < length ? digits[value >> 6 & 63] : '=';
    encoded[used++] = i + 2 < length ? digits[value & 63] : '=';
  }
  encoded[used] = 0;
  dprintf(hey_status_fd, "\033]7501;state=%s:id=hey:app=hey%s%s:msg=%s\033\\",
    state, kind[0] ? ":kind=" : "", kind, encoded);
}

// Agent tools run tasks without a terminal. Like config/rex/hooks/agent-status.sh,
// report to the nearest ancestor's tty instead.
static int hey_status_ancestor_tty(void) {
  long pid = (long)getppid();
  for (int depth = 0; depth < 32 && pid > 1; depth++) {
    char command[64], tty[64] = "";
    long parent = 0;
    snprintf(command, sizeof command, "ps -o ppid=,tty= -p %ld 2>/dev/null", pid);
    FILE *ps = popen(command, "r");
    if (!ps) return -1;
    int fields = fscanf(ps, "%ld %63s", &parent, tty);
    pclose(ps);
    if (fields < 1) return -1;
    if (fields == 2 && strcmp(tty, "?") && strcmp(tty, "??")) {
      char path[80];
      snprintf(path, sizeof path, "/dev/%s", tty);
      return open(path, O_WRONLY | O_NOCTTY | O_CLOEXEC);
    }
    pid = parent;
  }
  return -1;
}

static void hey_status_start(int argc, char **argv) {
  const char *setting = getenv("HEY_PROGRAM_STATUS");
  if (setting && !strcmp(setting, "0")) return;
  if (isatty(STDERR_FILENO)) hey_status_fd = STDERR_FILENO;
  else if (getenv("REX_BLOCK") || getenv("HC_TERMINAL_ID")) hey_status_fd = hey_status_ancestor_tty();
  if (hey_status_fd < 0) return;
  // Nested hey tasks leave the record to the outermost task.
  setenv("HEY_PROGRAM_STATUS", "0", 1);
  const char *name = argc > 1 ? argv[1] : "";
  size_t length = strlen(name);
  bool valid = length > 0 && length <= 48;
  for (size_t i = 0; valid && i < length; i++) valid = strchr("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:_.-", name[i]) != NULL;
  if (valid) snprintf(hey_status_task, sizeof hey_status_task, "hey %s", name);
  hey_status_report("working", "", hey_status_task);
}

// Every task exit, including IO.die and finish_task, goes through exit().
static void hey_status_exit(int status) {
  if (hey_status_fd >= 0) {
    char message[96];
    if (status) snprintf(message, sizeof message, "%s failed with exit %d", hey_status_task, status);
    else snprintf(message, sizeof message, "%s finished", hey_status_task);
    hey_status_report(status ? "error" : "done", "", message);
    hey_status_fd = -1;
  }
  exit(status);
}
#endif
