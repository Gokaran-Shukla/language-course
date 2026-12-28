function sieve(n); p = ones(Int, n + 1); c = 0; for i in 2:n; if p[i + 1] != 0; c += 1; j = i * i; while j <= n; p[j + 1] = 0; j += i; end; end; end; c; end
println(sieve(20000000))
