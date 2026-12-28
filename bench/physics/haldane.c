#include <complex.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#define N 1000
typedef double complex C; typedef struct { C a, b; } V; static const double t2 = 0.1;
static V lower(double k1, double k2, double m) { C h = 1 + cexp(-I * k1) + cexp(-I * k2); double d = m + 2 * t2 * (sin(k1) - sin(k2) - sin(k1 - k2)), h2 = creal(h) * creal(h) + cimag(h) * cimag(h), e = sqrt(d * d + h2), c = d - e, s = 1 / sqrt(c * c + h2); return (V){c * s, s * conj(h)}; }
static C link_(V x, V y) { return conj(x.a) * y.a + conj(x.b) * y.b; }
static double chern(double m) { double q = 2 * M_PI / N, s = 0; V *r = malloc((N + 1) * sizeof(V)), *n = malloc((N + 1) * sizeof(V)), *t; for (int j = 0; j <= N; j++) r[j] = lower(0, q * j, m);
  for (int i = 1; i <= N; i++) { for (int j = 0; j <= N; j++) n[j] = lower(q * i, q * j, m); for (int j = 0; j < N; j++) s += carg(link_(r[j], n[j]) * link_(n[j], n[j + 1]) * link_(n[j + 1], r[j + 1]) * link_(r[j + 1], r[j])); t = r; r = n; n = t; } return floor(s / (2 * M_PI) * 1000 + .5) / 1000 + 0.0; }
int main() { printf("%.1f %.1f\n", chern(0), chern(1)); }
