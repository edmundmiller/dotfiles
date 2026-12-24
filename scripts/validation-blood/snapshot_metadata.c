/* Regular-file metadata for the validation snapshot; decisions stay in Blood. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#if defined(__linux__)
#include <sys/xattr.h>

/* Match shutil._copyxattr's platform-specific ignored errors. */
static int ignore_list_error(int error) {
    return error == ENOTSUP || error == ENODATA || error == EINVAL;
}

static int copy_xattr(int src, int dst, const char *name) {
    ssize_t size = fgetxattr(src, name, NULL, 0);
    if (size < 0) return errno;
    if (size == 0) return fsetxattr(dst, name, "", 0, 0) < 0 ? errno : 0;
    void *value = malloc((size_t)size);
    if (value == NULL) return ENOMEM;
    ssize_t read_size = fgetxattr(src, name, value, (size_t)size);
    int status = 0;
    if (read_size < 0 || fsetxattr(dst, name, value, (size_t)read_size, 0) < 0)
        status = errno;
    free(value);
    return status;
}

static int copy_xattrs(int src, int dst) {
    ssize_t size = flistxattr(src, NULL, 0);
    if (size < 0) return ignore_list_error(errno) ? 0 : errno;
    if (size == 0) return 0;
    char *names = malloc((size_t)size);
    if (names == NULL) return ENOMEM;
    ssize_t listed = flistxattr(src, names, (size_t)size);
    int status = 0;
    if (listed < 0) status = ignore_list_error(errno) ? 0 : errno;
    for (ssize_t offset = 0; offset < listed;) {
        const char *name = names + offset;
        size_t len = strnlen(name, (size_t)(listed - offset));
        if (len == (size_t)(listed - offset)) { status = EIO; break; }
        status = copy_xattr(src, dst, name);
        if (status && status != EPERM && !ignore_list_error(status)) break;
        status = 0;
        offset += (ssize_t)len + 1;
    }
    free(names);
    return status;
}
#endif

static int valid_path(const char *name, size_t len) {
    return len > 1 && name[len - 1] == '\0' && memchr(name, '\0', len - 1) == NULL;
}

static int open_regular(const char *path, struct stat *st) {
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd == -1) return -1;
    int error = 0;
    if (fstat(fd, st) < 0) error = errno;
    else if (!S_ISREG(st->st_mode)) error = EINVAL;
    if (!error) return fd;
    close(fd);
    errno = error;
    return -1;
}

/* Paths are NUL-terminated Blood slices; symlinks are copied by Blood and
 * never pass through this regular-file shim. Return an errno, not -1. */
int32_t validation_copy_snapshot_metadata(const char *src, size_t src_len,
                                          const char *dst, size_t dst_len) {
    if (!valid_path(src, src_len) || !valid_path(dst, dst_len)) return EINVAL;
    struct stat original, copied;
    int source = open_regular(src, &original);
    if (source == -1) return errno;
    int target = open_regular(dst, &copied);
    if (target == -1) { int error = errno; close(source); return error; }
    int status = 0;
#if defined(__APPLE__)
    const struct timespec times[] = {original.st_atimespec, original.st_mtimespec};
#else
    const struct timespec times[] = {original.st_atim, original.st_mtim};
#endif
    /* The descriptor-bound form of utimensat cannot follow a replaced path. */
    if (futimens(target, times) < 0) status = errno;
#if defined(__linux__)
    if (!status) status = copy_xattrs(source, target);
#endif
    if (!status && fchmod(target, original.st_mode & 0777) < 0) status = errno;
#if defined(__APPLE__)
    if (!status && fchflags(target, original.st_flags) < 0 && errno != EOPNOTSUPP && errno != ENOTSUP)
        status = errno;
#endif
    close(target);
    close(source);
    return status;
}

/* Python TemporaryDirectory clears restrictive file flags on cleanup. Clear
 * only those flags on the disposable copy; never operate on the source. */
void validation_clear_snapshot_flags(const char *path, size_t len) {
#if defined(__APPLE__)
    if (!valid_path(path, len)) return;
    struct stat st;
    int fd = open_regular(path, &st);
    if (fd == -1) return;
    unsigned int mask = UF_IMMUTABLE | UF_APPEND | SF_IMMUTABLE | SF_APPEND;
    if (st.st_flags & mask) (void)fchflags(fd, st.st_flags & ~mask);
    close(fd);
#else
    (void)path;
    (void)len;
#endif
}
