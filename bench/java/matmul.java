class matmul { static double[][] matrix(int n, double s) { double[][] m = new double[n][n]; for (int i = 0; i < n; i++) for (int j = 0; j < n; j++) m[i][j] = s * (i - j) * (i + j); return m; }
  static double[][] mul(double[][] a, int n) { double[][] c = new double[n][n]; for (int i = 0; i < n; i++) for (int k = 0; k < n; k++) { double x = a[i][k]; double[] ci = c[i], bk = a[k]; for (int j = 0; j < n; j++) ci[j] += x * bk[j]; } return c; }
  public static void main(String[] q) { int n = 500; System.out.println(mul(matrix(n, 1.0 / n / n), n)[n / 2][n / 2]); } }
