#include <errno.h>
#include "dispatch.h"
#include "paths.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

// Keep the advisory isolated: it must not change the parent's signal state.
static void check_freshness(void) {
    pid_t child = fork();
    if (child == 0) {
        (void)hey_freshness((const uint8_t *)"freshness", sizeof("freshness") - 1);
        _exit(0);
    }
    if (child > 0) {
        while (waitpid(child, NULL, 0) < 0 && errno == EINTR) {}
    }
}

int main(int argc, char **argv) {
    // The catalog holds original pointers, never decoded copies of filenames.
    size_t n = argc > 1 ? (size_t)argc - 1 : 0;
    uint64_t *order = calloc(n + 1, sizeof(*order));
    char **args = calloc(n + 3, sizeof(*args));
    if (!order || !args) {
        perror("hey: allocating argv");
        return 126;
    }
    const char *first = n ? argv[1] : "";
    size_t count = hey_dispatch((const uint8_t *)first, strlen(first), order, n + 1, n, n + 1, n + 2);
    if (!count || count > n + 1) {
        fputs("hey: Blood dispatch failed\n", stderr);
        return 126;
    }
    char *literals[] = {"tasks", "run", "--help"};
    args[0] = HEY_MISE;
    for (size_t i = 0; i < count; i++) {
        size_t j = order[i];
        if (j >= n + 3) return 126;
        args[i + 1] = j < n ? argv[j + 1] : literals[j - n];
    }
    free(order);
    check_freshness();
    execv(HEY_MISE, args);
    int error = errno;
    fprintf(stderr, "hey: cannot execute %s: %s\n", args[0], strerror(error));
    return error == ENOENT ? 127 : 126;
}
