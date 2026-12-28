#include <stdio.h>
#include <stdlib.h>
int main(void) { long n = 20000000, count = 0; long *p = malloc((n + 1) * sizeof *p); for (long i = 0; i <= n; i++) p[i] = 1;
  for (long i = 2; i <= n; i++) if (p[i]) { count++; for (long j = i * i; j <= n; j += i) p[j] = 0; } printf("%ld\n", count); }
