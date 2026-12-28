#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define L 200
#define n (L * L)
static int64_t seed = 7; static double rnd() { seed = (seed * 1103515245 + 12345) & 2147483647; return seed / 2147483648.0; }
static void apply(const double *w, const double *v, const double *old, double *out, double f, double g) {
  for (int y = 0; y < L; y++) { int up = (y + 1) % L * L, down = (y + L - 1) % L * L, at = y * L; for (int x = 0; x < L; x++) { int i = at + x, e = x + 1 == L ? at : i + 1, q = x ? i - 1 : at + L - 1; out[i] = f * 0.2 * (w[i] * v[i] - v[e] - v[q] - v[up + x] - v[down + x]) - g * old[i]; } } }
static double dot(const double *a, const double *b) { double s = 0; for (int i = 0; i < n; i++) s += a[i] * b[i]; return s; }
int main() { double *w = malloc(8 * n), *r = malloc(8 * n), *a = malloc(8 * n), *b = calloc(n, 8), *c = calloc(n, 8), mu[512]; for (int i = 0; i < n; i++) w[i] = rnd() - 0.5; for (int i = 0; i < n; i++) a[i] = r[i] = rnd() < 0.5 ? -1 : 1;
  apply(w, a, b, b, 1, 0); mu[0] = dot(r, a); mu[1] = dot(r, b); for (int k = 2; k < 512; k++) { apply(w, b, a, c, 2, 1); mu[k] = dot(r, c); double *t = a; a = b; b = c; c = t; } printf("%.1f %.3f %.3f\n", floor(mu[0]), floor(mu[2] * 1000) / 1000, floor(mu[511] * 1000) / 1000); }
