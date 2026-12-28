#include <stdio.h>
#include <stdlib.h>
static double **matrix(long n, double s) { double **m = malloc(n * sizeof *m); for (long i = 0; i < n; i++) { m[i] = malloc(n * sizeof **m); for (long j = 0; j < n; j++) m[i][j] = s * (double)(i - j) * (double)(i + j); } return m; }
int main(void) { long n = 500; double **a = matrix(n, 1.0 / n / n), **c = matrix(n, 0); for (long i = 0; i < n; i++) for (long k = 0; k < n; k++) { double x = a[i][k]; for (long j = 0; j < n; j++) c[i][j] += x * a[k][j]; } printf("%.17g\n", c[n / 2][n / 2]); }
