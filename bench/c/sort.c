#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int less(long a, long b) { return a < b; }
static long *sort(const long *x, long n, int (*lt)(long, long)) { long *o = malloc((n ? n : 1) * sizeof *o); if (n < 2) { memcpy(o, x, n * sizeof *o); return o; } long h = n / 2, i = 0, j = 0, k = 0, m = n - h, *a = sort(x, h, lt), *b = sort(x + h, m, lt); while (i < h && j < m) o[k++] = lt(b[j], a[i]) ? b[j++] : a[i++]; while (i < h) o[k++] = a[i++]; while (j < m) o[k++] = b[j++]; free(a); free(b); return o; }
int main(void) { long n = 500000, x = 12345, *xs = malloc(n * sizeof *xs); for (long i = 0; i < n; i++) xs[i] = x = (x * 1103515245 + 12345) % 2147483648; long *y = sort(xs, n, less); int ok = 1; for (long i = 1; i < n; i++) ok &= y[i - 1] <= y[i]; printf("%s %ld %ld\n", ok ? "true" : "false", y[0], y[n - 1]); }
