#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <unistd.h>

int main(int argc, char **argv) {
  if (argc != 3) return 2;
  int fd = open(argv[1], O_CREAT | O_RDWR, 0600);
  if (fd < 0 || flock(fd, LOCK_EX) != 0) return 1;
  FILE *ready = fopen(argv[2], "w");
  if (!ready) { close(fd); return 1; }
  fprintf(ready, "%ld\n", (long)getpid());
  fclose(ready);
  sleep(10);
  close(fd);
  return 0;
}
