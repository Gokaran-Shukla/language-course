def sieve(n):
    p = [True] * (n + 1); c = 0
    for i in range(2, n + 1):
        if p[i]:
            c += 1; j = i * i
            while j <= n: p[j] = False; j += i
    return c
print(sieve(20000000))
