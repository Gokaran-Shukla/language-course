const N = 1000; const t2 = 0.1
function lower(k1, k2, m)
    h = 1 + cis(-k1) + cis(-k2); d = m + 2t2 * (sin(k1) - sin(k2) - sin(k1 - k2)); e = sqrt(d^2 + abs2(h)); c = d - e; s = 1 / sqrt(c^2 + abs2(h)); (complex(c * s), s * conj(h))
end
link(a, b) = conj(a[1]) * b[1] + conj(a[2]) * b[2]
function chern(m)
    q = 2pi / N; s = 0.0; r = [lower(0.0, q * j, m) for j in 0:N]
    for i in 1:N
        n = [lower(q * i, q * j, m) for j in 0:N]
        for j in 1:N; s += angle(link(r[j], n[j]) * link(n[j], n[j+1]) * link(n[j+1], r[j+1]) * link(r[j+1], r[j])); end
        r = n
    end
    floor(s / 2pi * 1000 + 0.5) / 1000 + 0.0
end
main() = println(chern(0.0), " ", chern(1.0))
main()
