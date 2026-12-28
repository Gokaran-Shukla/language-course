#include <stdio.h>
int main(void) { long n = 800, inside = 0; for (long y = 0; y < n; y++) for (long x = 0; x < n; x++) { double cr = 2.0 * x / n - 1.5, ci = 2.0 * y / n - 1.0, zr = 0, zi = 0; long i = 0; while (i < 100 && zr * zr + zi * zi <= 4.0) { double t = zr * zr - zi * zi + cr; zi = 2.0 * zr * zi + ci; zr = t; i++; } if (i == 100) inside++; } printf("%ld\n", inside); }
