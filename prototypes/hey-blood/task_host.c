#define _GNU_SOURCE
#include <errno.h>
#include <time.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>
#include <poll.h>
#include <pwd.h>
#include <sys/stat.h>
#include <signal.h>
#include <sys/file.h>
#ifdef __APPLE__
#include <mach/mach.h>
#include <sys/sysctl.h>
#else
#include <sys/sysinfo.h>
#endif
#include <sys/utsname.h>
#include "dispatch.h"
#include "paths.h"
#include "program-status.h"
#include "utf8-support.h"

static void *io_mem(void *p) {
  if (!p) { perror("hey: allocation"); hey_status_exit(126); }
  return p;
}
#include "process-support.h"

// Synchronous ABI: a result remains available until the next host operation.
// No pointer into Blood memory survives an FFI call.
static char *streams[2];
static size_t sizes[2];
static int task_argc;
static char **task_argv;

static void clear_streams(void) {
  for (int i = 0; i < 2; i++) {
    free(streams[i]);
    streams[i] = NULL;
    sizes[i] = 0;
  }
}

uint64_t hey_stream(unsigned char stream, unsigned char *dst, size_t capacity) {
  if (stream > 1) hey_status_exit(126);
  if (capacity && capacity == sizes[stream]) memcpy(dst, streams[stream], capacity);
  return sizes[stream];
}

static void set_text(const char *text) {
  if (!text) return;
  streams[0] = io_mem(strdup(text));
  sizes[0] = strlen(text);
}

static char *terminated(const uint8_t *data, size_t len) {
  if (len && memchr(data, 0, len)) { fputs("hey: invalid null byte\n", stderr); hey_status_exit(126); }
  char *s = io_mem(malloc(len + 1));
  if (len) memcpy(s, data, len);
  s[len] = 0;
  return s;
}

uint8_t hey_account_home(const uint8_t *name, size_t n) {
  clear_streams();
  char *user = terminated(name, n);
  struct passwd *record = n ? getpwnam(user) : NULL;
  free(user);
  const char *home = n ? (record ? record->pw_dir : NULL) : getenv("HOME");
  if (!home || !*home) return 1;
  if (!hey_valid_utf8(home)) return 2;
  set_text(home);
  return 0;
}

uint8_t hey_real_path(const uint8_t *path, size_t n) {
  clear_streams();
  char *input = terminated(path, n);
  char *resolved = realpath(input, NULL);
  int error = errno;
  free(input);
  if (!resolved) {
    if (error == ENOENT || error == ENOTDIR) return 1;
    set_text(strerror(error));
    return 2;
  }
  if (!hey_valid_utf8(resolved)) { free(resolved); return 3; }
  streams[0] = resolved;
  sizes[0] = strlen(resolved);
  return 0;
}

void hey_print(uint8_t err, const uint8_t *s, size_t n) {
  FILE *file = err ? stderr : stdout;
  if (n) fwrite(s, 1, n, file);
  fflush(file);
}

uint64_t hey_argc(void) { return task_argc - 1; }
void hey_argument(uint64_t i) {
  clear_streams();
  if (i >= hey_argc()) hey_status_exit(126);
  set_text(task_argv[i + 1]);
}

uint8_t hey_getenv(const uint8_t *name, size_t len) {
  clear_streams();
  char *key = terminated(name, len);
  const char *value = getenv(key);
  if (value && !hey_valid_utf8(value)) {
    // Return through Blood's Exit handler so owned resources are released.
    free(key);
    return 2;
  }
  set_text(value);
  free(key);
  return value != NULL;
}

uint8_t hey_chdir(const uint8_t *path, size_t n) {
  char *s = terminated(path, n);
  int rc = chdir(s);
  free(s);
  return rc != 0;
}

uint64_t hey_pid(void) { return getpid(); }
uint8_t hey_alive(uint64_t pid) { return !kill((pid_t)pid, 0) || errno == EPERM; }
uint8_t hey_tty(uint8_t fd) { return isatty(fd); }
void hey_rom(void) { clear_streams(); set_text(HEY_ROM); }

void hey_auth_status(uint8_t state) {
  if (!state) hey_status_report("working", "", hey_status_task);
  else hey_status_report("blocked", "auth", state == 1
    ? "sudo password needed in the hey: sudo pane"
    : state == 3 ? "sudo password needed in this terminal"
    : "sudo password needed while waiting for the evaluation lock");
}

void hey_memory(uint64_t *values, size_t n) {
  uint64_t total = 0, available = 0, swap_total = 0, swap_used = 0;
  unsigned pressure = 0;
#ifdef __APPLE__
  size_t size = sizeof(total);
  sysctlbyname("hw.memsize", &total, &size, NULL, 0);
  vm_size_t page_size = 0;
  vm_statistics64_data_t memory;
  mach_msg_type_number_t count = HOST_VM_INFO64_COUNT;
  host_t host = mach_host_self();
  if (host_page_size(host, &page_size) == KERN_SUCCESS &&
      host_statistics64(host, HOST_VM_INFO64, (host_info64_t)&memory, &count) == KERN_SUCCESS) {
    available = ((uint64_t)memory.free_count + memory.inactive_count) * page_size;
  }
  mach_port_deallocate(mach_task_self(), host);
  struct xsw_usage swap;
  size = sizeof(swap);
  if (!sysctlbyname("vm.swapusage", &swap, &size, NULL, 0)) {
    swap_total = swap.xsu_total;
    swap_used = swap.xsu_used;
  }
  size = sizeof(pressure);
  sysctlbyname("kern.memorystatus_vm_pressure_level", &pressure, &size, NULL, 0);
#else
  struct sysinfo memory;
  if (!sysinfo(&memory)) {
    total = (uint64_t)memory.totalram * memory.mem_unit;
    available = ((uint64_t)memory.freeram + memory.bufferram) * memory.mem_unit;
    swap_total = (uint64_t)memory.totalswap * memory.mem_unit;
    swap_used = (uint64_t)(memory.totalswap - memory.freeswap) * memory.mem_unit;
  }
  FILE *meminfo = fopen("/proc/meminfo", "r");
  if (meminfo) {
    char line[256];
    unsigned long long kib;
    while (fgets(line, sizeof(line), meminfo)) {
      if (sscanf(line, "MemAvailable: %llu kB", &kib) == 1) available = (uint64_t)kib * 1024;
    }
    fclose(meminfo);
  }
#endif

  if (n != 5) hey_status_exit(126);
  values[0] = total >> 20;
  values[1] = available >> 20;
  values[2] = swap_total >> 20;
  values[3] = swap_used >> 20;
  values[4] = pressure;
}

static int hey_stat_identity(const char *path, char identity[128]) {
  struct stat info;
  if (stat(path, &info)) return errno;
#ifdef __APPLE__
  struct timespec changed = info.st_ctimespec;
#else
  struct timespec changed = info.st_ctim;
#endif
  snprintf(identity, 128, "%llu:%llu:%lld:%ld", (unsigned long long)info.st_dev,
    (unsigned long long)info.st_ino, (long long)changed.tv_sec, changed.tv_nsec);
  return 0;
}

void hey_identity(const uint8_t *name, size_t len) {
  clear_streams();
  char *path = terminated(name, len);
  char identity[128] = "";
  int error = hey_stat_identity(path, identity);
  free(path);
  if (error && error != ENOENT) hey_status_exit(1);
  set_text(identity);
}

// Serialize compare-and-rename among stale waiters so a second waiter cannot
// reclaim the next owner's newly created directory.
uint8_t hey_reclaim(const uint8_t *name, size_t n, const uint8_t *dest, size_t d,
                    const uint8_t *token, size_t t) {
  char *path = terminated(name, n), *target = terminated(dest, d);
  char *coord = io_mem(malloc(n + 10));
  snprintf(coord, n + 10, "%s.reclaim", path);
  int fd = open(coord, O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
  if (fd < 0) hey_status_exit(1);
  while (flock(fd, LOCK_EX)) if (errno != EINTR) hey_status_exit(1);
  char identity[128] = "";
  int err = hey_stat_identity(path, identity);
  bool renamed = false;
  if (!err && t && strlen(identity) == t && !memcmp(token, identity, t)) {
    if (!rename(path, target)) renamed = true;
    else err = errno;
  }
  close(fd);
  free(path);
  free(target);
  free(coord);
  if (err && err != ENOENT) hey_status_exit(1);
  return renamed;
}

void hey_move_program(void) {
  clear_streams();
  set_text(HEY_MV);
}

void hey_platform(void) {
  clear_streams();
  struct utsname info;
  if (uname(&info)) hey_status_exit(1);
  set_text(info.sysname);
}

uint8_t hey_freshness_regular_file(const uint8_t *path, size_t n) {
  char *name = terminated(path, n);
  struct stat info;
  int result = stat(name, &info);
  free(name);
  return result == 0 && S_ISREG(info.st_mode);
}

uint64_t hey_freshness_current_system(uint8_t *dst, size_t capacity) {
#ifdef HEY_FRESHNESS_TEST
  const char *path = getenv("HEY_CURRENT_SYSTEM");
  if (!path || !*path) path = "/run/current-system";
#else
  const char *path = "/run/current-system";
#endif
  size_t size = strlen(path);
  if (size >= capacity) return 0;
  memcpy(dst, path, size);
  return size;
}

uint64_t hey_freshness_now_ms(void) {
  struct timespec now;
  if (clock_gettime(CLOCK_REALTIME, &now) != 0 || now.tv_sec < 0) return 0;
  return (uint64_t)now.tv_sec * 1000 + (uint64_t)now.tv_nsec / 1000000;
}

// Whole-file bytes go to Blood's RFC-compliant JSON decoder, never a prefix scanner.
uint64_t hey_freshness_file_size(const uint8_t *path, size_t n) {
  char *name = terminated(path, n);
  struct stat info;
  int result = stat(name, &info);
  free(name);
  if (result || !S_ISREG(info.st_mode) || info.st_size < 0) return 0;
  return (uint64_t)info.st_size + 1;
}

uint64_t hey_freshness_file_read(const uint8_t *path, size_t n, uint8_t *dst, size_t capacity) {
  char *name = terminated(path, n);
  int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
  free(name);
  if (fd < 0) return 0;
  struct stat info;
  if (fstat(fd, &info) || !S_ISREG(info.st_mode)) { close(fd); return 0; }
  size_t used = 0;
  while (used < capacity) {
    ssize_t got = read(fd, dst + used, capacity - used);
    if (got < 0 && errno == EINTR) continue;
    if (got < 0) { close(fd); return 0; }
    if (got == 0) break;
    used += (size_t)got;
  }
  uint8_t extra;
  ssize_t got;
  do { got = read(fd, &extra, 1); } while (got < 0 && errno == EINTR);
  close(fd);
  if (got != 0) return 0;
  return used;
}

// The advisory runs in a forked child. Blood's default timeout force-kills
// immediately, but Git needs a grace period to remove its ref locks.
static volatile sig_atomic_t fetch_cancelled;
static void cancel_fetch(int sig) { fetch_cancelled = sig; }

static int64_t monotonic_ms(void) {
  struct timespec now;
  clock_gettime(CLOCK_MONOTONIC, &now);
  return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

uint8_t hey_freshness_fetch(const uint8_t *words, size_t n) {
  if (!n || words[n - 1]) return 0;
  char **argv = io_mem(calloc(n + 2, sizeof(char *)));
  size_t count = 0;
  argv[count++] = "/usr/bin/env";
  for (size_t i = 0; i < n; i++)
    if (!i || !words[i - 1]) argv[count++] = (char *)words + i;

  struct sigaction handler = {.sa_handler = cancel_fetch}, old_int, old_term;
  sigemptyset(&handler.sa_mask);
  sigaction(SIGINT, NULL, &old_int);
  sigaction(SIGTERM, NULL, &old_term);
  if (old_int.sa_handler != SIG_IGN) sigaction(SIGINT, &handler, NULL);
  if (old_term.sa_handler != SIG_IGN) sigaction(SIGTERM, &handler, NULL);

  pid_t pid;
  posix_spawnattr_t attr;
  posix_spawn_file_actions_t actions;
  int error = posix_spawnattr_init(&attr);
  if (!error) {
    error = posix_spawn_file_actions_init(&actions);
    if (!error) {
      error = posix_spawnattr_setpgroup(&attr, 0);
      if (!error) error = posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETPGROUP);
      for (int fd = 0; !error && fd < 3; fd++)
        error = posix_spawn_file_actions_addopen(&actions, fd, "/dev/null", O_RDWR, 0);
      if (!error) error = posix_spawn(&pid, argv[0], &actions, &attr, argv, environ);
      posix_spawn_file_actions_destroy(&actions);
    }
    posix_spawnattr_destroy(&attr);
  }
  free(argv);
  int status = 0;
  if (!error) {
    int64_t deadline = monotonic_ms() + 1000;
    for (;;) {
      pid_t result = waitpid(pid, &status, WNOHANG);
      if (result == pid) break;
      if (result < 0 && errno != EINTR) { error = errno; break; }
      if (fetch_cancelled || monotonic_ms() >= deadline) {
        // Hold the group leader unreaped through escalation, even if Git
        // exits before its SSH/credential helper.
        kill(-pid, SIGTERM);
        struct timespec grace = {.tv_nsec = 200000000};
        while (nanosleep(&grace, &grace) < 0 && errno == EINTR) {}
        kill(-pid, SIGKILL);
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
        error = ETIMEDOUT;
        break;
      }
      poll(NULL, 0, 10);
    }
  }
  sigaction(SIGINT, &old_int, NULL);
  sigaction(SIGTERM, &old_term, NULL);
  if (fetch_cancelled) _exit(128 + fetch_cancelled);
  return !error && WIFEXITED(status) && WEXITSTATUS(status) == 0;
}

// A nonblocking shared-worktree lock protects the advisory fetch budget.
uint64_t hey_freshness_lock(const uint8_t *path, size_t n) {
  char *name = terminated(path, n);
  int fd = open(name, O_CREAT | O_RDWR | O_CLOEXEC, 0600);
  free(name);
  if (fd < 0) return 0;
  if (flock(fd, LOCK_EX | LOCK_NB)) { close(fd); return 0; }
  return (uint64_t)fd + 1;
}

uint64_t hey_freshness_cache_size(uint64_t token) {
  if (!token) return 0;
  struct stat info;
  int fd = (int)(token - 1);
  if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_size < 0) return 0;
  return (uint64_t)info.st_size + 1;
}

uint64_t hey_freshness_cache_read(uint64_t token, uint8_t *dst, size_t capacity) {
  if (!token) return 0;
  int fd = (int)(token - 1);
  struct stat info;
  if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_size < 0 ||
      (uint64_t)info.st_size != capacity) return 0;
  size_t used = 0;
  while (used < capacity) {
    ssize_t got = pread(fd, dst + used, capacity - used, (off_t)used);
    if (got < 0 && errno == EINTR) continue;
    if (got <= 0) return 0;
    used += (size_t)got;
  }
  uint8_t extra;
  ssize_t got;
  do { got = pread(fd, &extra, 1, (off_t)capacity); } while (got < 0 && errno == EINTR);
  return got == 0 ? used : 0;
}

void hey_freshness_unlock(uint64_t token) { if (token) close((int)(token - 1)); }

uint8_t hey_freshness_cache_write(uint64_t token, uint64_t attempt, uint8_t fresh) {
  if (!token) return 0;
  int fd = (int)(token - 1);
  if (ftruncate(fd, 0) || lseek(fd, 0, SEEK_SET) < 0) return 0;
  return dprintf(fd, "{\"attempt\":%llu.%03llu,\"fresh\":%s}",
    (unsigned long long)(attempt / 1000), (unsigned long long)(attempt % 1000),
    fresh ? "true" : "false") > 0;
}

uint8_t hey_executable(const uint8_t *path, size_t n) {
  char *s = terminated(path, n);
  struct stat info;
  int ok = !stat(s, &info) && S_ISREG(info.st_mode) && !access(s, X_OK);
  free(s);
  return ok;
}

uint8_t hey_read_line(void) {
  clear_streams();
  size_t cap = 0;
  ssize_t n = getline(&streams[0], &cap, stdin);
  if (n < 0 || !hey_valid_utf8_bytes(streams[0], n)) return 1;
  if (n && streams[0][n - 1] == '\n') n--;
  if (n && streams[0][n - 1] == '\r') n--;
  sizes[0] = n;
  return 0;
}

void hey_hostname(void) {
  clear_streams();
  char name[256] = {0};
  if (gethostname(name, sizeof(name) - 1)) hey_status_exit(1);
  name[strcspn(name, ".")] = 0;
  set_text(name);
}

uint8_t hey_cwd(void) {
  clear_streams();
  streams[0] = getcwd(NULL, 0);
  if (!streams[0]) return 1;
  if (!hey_valid_utf8(streams[0])) return 2;
  sizes[0] = strlen(streams[0]);
  return 0;
}

static void hey_process_append(char **data, size_t *length, const char *chunk, size_t size) {
  *data = io_mem(realloc(*data, *length + size + 1));
  memcpy(*data + *length, chunk, size);
  *length += size;
  (*data)[*length] = 0;
}


static uint8_t spawn_command(char **argv, char **environment, const char *source, int mode) {
  bool capture = mode != 0;
  bool live_stderr = mode == 2;
  int pipes[2][2] = {{-1, -1}, {-1, -1}};
  posix_spawn_file_actions_t actions;
  int error = posix_spawn_file_actions_init(&actions);
  bool initialized = error == 0;
  bool input_error = false;
  int input = -1;
  if (error == 0 && source) {
    input = open(source, O_RDONLY);
    if (input < 0) error = errno;
    if (error == 0 && input < 3) {
      int moved = fcntl(input, F_DUPFD, 3);
      if (moved < 0) error = errno;
      close(input);
      input = moved;
    }
    if (error == 0 && fcntl(input, F_SETFD, FD_CLOEXEC)) error = errno;
    if (error == 0) error = posix_spawn_file_actions_adddup2(&actions, input, STDIN_FILENO);
    if (error == 0) error = posix_spawn_file_actions_addclose(&actions, input);
    input_error = error != 0;
  }
  if (error == 0 && capture) {
    for (int i = 0; i < (live_stderr ? 1 : 2) && error == 0; i++) {
      if (pipe(pipes[i]) != 0) { error = errno; break; }
      for (int j = 0; j < 2 && error == 0; j++) {
        if (pipes[i][j] < 3) {
          int moved = fcntl(pipes[i][j], F_DUPFD, 3);
          if (moved < 0) { error = errno; break; }
          close(pipes[i][j]);
          pipes[i][j] = moved;
        }
        if (fcntl(pipes[i][j], F_SETFD, FD_CLOEXEC)) error = errno;
      }
      if (error) break;
      error = posix_spawn_file_actions_adddup2(&actions, pipes[i][1], i + 1);
      if (error == 0) error = posix_spawn_file_actions_addclose(&actions, pipes[i][0]);
      if (error == 0) error = posix_spawn_file_actions_addclose(&actions, pipes[i][1]);
    }
  }
  pid_t child = -1;
  if (error == 0) error = hey_spawn_literal(&child, argv, &actions, environment);
  if (initialized) posix_spawn_file_actions_destroy(&actions);
  if (input >= 0) close(input);
  for (int i = 0; i < 2; i++) {
    if (pipes[i][1] >= 0) close(pipes[i][1]);
  }
  char *out[2] = {NULL, NULL};
  size_t lengths[2] = {0, 0};
  if (error == 0 && capture) {
    struct pollfd watched[2] = {{pipes[0][0], POLLIN, 0}, {pipes[1][0], POLLIN, 0}};
    while (watched[0].fd >= 0 || watched[1].fd >= 0) {
      int ready = poll(watched, 2, -1);
      if (ready < 0 && errno == EINTR) continue;
      if (ready < 0) { error = errno; break; }
      for (int i = 0; i < 2; i++) {
        if (!watched[i].revents) continue;
        char buffer[8192];
        ssize_t size = read(watched[i].fd, buffer, sizeof(buffer));
        if (size > 0) hey_process_append(&out[i], &lengths[i], buffer, size);
        else if (size == 0 || errno != EINTR) {
          close(watched[i].fd);
          watched[i].fd = -1;
          pipes[i][0] = -1;
        }
      }
    }
  }
  for (int i = 0; i < 2; i++) if (pipes[i][0] >= 0) close(pipes[i][0]);
  int status = 0;
  if (child >= 0) {
    while (waitpid(child, &status, 0) < 0) {
      if (errno != EINTR) { error = errno; break; }
    }
  }
  unsigned code = error ? (error == ENOENT && !input_error ? 127 : 126)
    : WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
  if (error) {
    char message[1024];
    int length = input_error
      ? snprintf(message, sizeof(message), "hey: cannot read subprocess input: %s\n", strerror(error))
      : snprintf(message, sizeof(message), "hey: cannot run %s: %s\n", argv[0], strerror(error));
    if (capture) hey_process_append(&out[1], &lengths[1], message, length < (int)sizeof(message) ? length : sizeof(message) - 1);
    else fputs(message, stderr);
  }
  if (!hey_valid_utf8_bytes(out[0], lengths[0])) {
    const char *message = "hey: subprocess stdout is not valid UTF-8\n";
    hey_process_append(&out[1], &lengths[1], message, strlen(message));
    lengths[0] = 0;
    if (!code) code = 126;
  }

  for (int i = 0; i < 2; i++) { streams[i] = out[i]; sizes[i] = lengths[i]; }
  return code;
}

// argv is a list of NUL-terminated words. Override at most one variable in the
// child, never in the parent. mode: 0 inherit, 1 capture, 2 live stderr.
uint8_t hey_spawn(const uint8_t *words, size_t n, uint8_t mode,
                  const uint8_t *key, size_t k, const uint8_t *value, size_t v,
                  uint8_t unset, const uint8_t *input, size_t len) {
  clear_streams();
  if (!n || words[n-1] || mode > 2) hey_status_exit(126);
  size_t count = 0;
  for (size_t i = 0; i < n; i++) count += words[i] == 0;
  char **argv = io_mem(calloc(count + 1, sizeof(char *)));
  size_t next = 0;
  for (size_t i = 0; i < n; i++) if (!i || words[i-1] == 0) argv[next++] = (char *)words + i;
  char **env = environ;
  char *entry = NULL;
  if (k) {
    char *name = terminated(key, k);
    if (strchr(name, '=')) hey_status_exit(126);
    size_t total = 0;
    while (environ[total]) total++;
    env = io_mem(calloc(total + 2, sizeof(char *)));
    next = 0;
    for (size_t i = 0; i < total; i++) {
      if (strncmp(environ[i], name, k) || environ[i][k] != '=') env[next++] = environ[i];
    }
    if (!unset) {
      char *text = terminated(value, v);
      entry = io_mem(malloc(k + v + 2));
      snprintf(entry, k + v + 2, "%s=%s", name, text);
      free(text);
      env[next] = entry;
    }
    free(name);
  }
  char *source = len ? terminated(input, len) : NULL;
  uint8_t status = spawn_command(argv, env, source, mode);
  free(source);
  free(entry);
  if (k) free(env);
  free(argv);
  return status;
}

#ifndef HEY_NO_MAIN
int main(int argc, char **argv) {
  hey_status_start(argc, argv);
  for (int i = 1; i < argc; i++) {
    if (!hey_valid_utf8(argv[i])) {
      fprintf(stderr, "hey: task argument %d is not valid UTF-8\n", i);
      hey_status_exit(2);
    }
  }
  task_argc = argc;
  task_argv = argv;
  int result = hey_task((const uint8_t *)HEY_FAMILY, strlen(HEY_FAMILY));
  clear_streams();
  hey_status_exit(result ? result - 1 : 126);
}
#endif
