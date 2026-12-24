/* POSIX durability primitives only: all claims, identities and writes are decided in Blood. */
#define _DARWIN_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int path_arg(const uint8_t *s, size_t len, char out[PATH_MAX]) {
    if (!len || len >= PATH_MAX || memchr(s, 0, len)) return -1;
    memcpy(out, s, len);
    out[len] = 0;
    return 0;
}
int32_t nuc_realpath(const uint8_t *s, size_t n, uint8_t *out, size_t cap) {
    char path[PATH_MAX], resolved[PATH_MAX];
    if (path_arg(s,n,path) || !realpath(path,resolved) || strlen(resolved) > cap) return -1;
    memcpy(out,resolved,strlen(resolved));
    return (int32_t)strlen(resolved);
}
int32_t nuc_private_directory(const uint8_t *s, size_t n) {
    char path[PATH_MAX]; struct stat st;
    return !(path_arg(s,n,path) || stat(path,&st) || !S_ISDIR(st.st_mode) || st.st_uid != getuid() || (st.st_mode & 077));
}
int32_t nuc_lock_file(const uint8_t *s, size_t n) {
    char path[PATH_MAX];
    if (path_arg(s,n,path)) return -1;
    int fd = open(path,O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);
    if (fd < 0) return -1;
    int rc;
    do { rc = flock(fd,LOCK_EX); } while (rc && errno == EINTR);
    if (!rc) return fd;
    close(fd);
    return -1;
}
void nuc_unlock_file(int32_t fd) { close(fd); }
static int write_all(int fd, const uint8_t *data, size_t len) {
    while (len) {
        ssize_t n = write(fd,data,len);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        data += n; len -= (size_t)n;
    }
    return 0;
}
int32_t nuc_sync_replace(const uint8_t *p, size_t pn, const uint8_t *data, size_t len) {
    char path[PATH_MAX], temporary[PATH_MAX], parent[PATH_MAX];
    if (path_arg(p,pn,path) || pn + sizeof(".XXXXXX") > sizeof(temporary)) return -1;
    memcpy(parent,path,pn+1);
    char *slash = strrchr(parent,'/');
    if (!slash) return -1;
    if (slash == parent) slash[1] = 0; else *slash = 0;
    int dir = open(parent,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
    if (dir < 0) return -1;
    snprintf(temporary,sizeof(temporary),"%s.XXXXXX",path);
    int fd = mkstemp(temporary);
    if (fd < 0) { close(dir); return -1; }
    int rc = write_all(fd,data,len);
#ifdef __APPLE__
    if (!rc) rc = fcntl(fd,F_FULLFSYNC,0);
#else
    if (!rc) rc = fsync(fd);
#endif
    if (close(fd) && !rc) rc = -1;
    if (!rc) rc = rename(temporary,path);
    if (!rc) rc = fsync(dir);
    else unlink(temporary);
    close(dir);
    return rc ? -1 : 0;
}
int32_t nuc_append_workflow(const uint8_t *p, size_t pn, const uint8_t *data, size_t len) {
    char path[PATH_MAX];
    if (path_arg(p,pn,path)) return -1;
    int fd = open(path,O_APPEND|O_WRONLY|O_CREAT|O_CLOEXEC,0600);
    if (fd < 0) return -1;
    int rc = write_all(fd,data,len);
    return close(fd) || rc ? -1 : 0;
}
void nuc_test_exit(void) { _exit(72); }
uint64_t nuc_epoch_seconds(void) { time_t now = time(NULL); return now < 0 ? 0 : (uint64_t)now; }
int32_t nuc_utc_time(uint8_t *out, size_t cap) {
    time_t now = time(NULL); struct tm parts;
    if (now < 0 || !gmtime_r(&now,&parts)) return -1;
    size_t n = strftime((char*)out,cap,"%Y-%m-%dT%H:%M:%SZ",&parts);
    return n == 20 ? 20 : -1;
}
