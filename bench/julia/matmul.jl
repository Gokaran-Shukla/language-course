function mul(a, n); c = [zeros(n) for _ in 1:n]; for i in 1:n; ci = c[i]; for k in 1:n; x = a[i][k]; bk = a[k]; for j in 1:n; ci[j] += x * bk[j]; end; end; end; c; end
function main(); n = 500; s = 1.0 / n / n; a = [[s * (i - j) * (i + j) for j in 0:n-1] for i in 0:n-1]; println(mul(a, n)[n ÷ 2 + 1][n ÷ 2 + 1]); end
main()
