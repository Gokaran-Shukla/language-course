const L = 200; const n = L * L; const scale = 0.2; seed = 7
rnd() = (global seed = (seed * 1103515245 + 12345) & 2147483647; seed / 2147483648.0)
function apply!(w, v, old, out, f, g)
    for y in 0:L-1
        up = mod(y + 1, L) * L; down = mod(y - 1, L) * L; at = y * L
        for x in 0:L-1
            i = at + x; e = x + 1 == L ? at : i + 1; q = x == 0 ? at + L - 1 : i - 1
            out[i+1] = f * scale * (w[i+1] * v[i+1] - v[e+1] - v[q+1] - v[up+x+1] - v[down+x+1]) - g * old[i+1]
        end
    end
end
dot(a, b) = (s = 0.0; for i in eachindex(a); s += a[i] * b[i]; end; s)
function main()
    w = [rnd() - 0.5 for _ in 1:n]; r = [rnd() < 0.5 ? -1.0 : 1.0 for _ in 1:n]; a = copy(r); b = zeros(n); c = zeros(n); mu = zeros(512)
    apply!(w, a, b, b, 1.0, 0.0); mu[1] = dot(r, a); mu[2] = dot(r, b)
    for k in 3:512; apply!(w, b, a, c, 2.0, 1.0); mu[k] = dot(r, c); a, b, c = b, c, a; end
    println(floor(mu[1]), " ", floor(mu[3] * 1000) / 1000, " ", floor(mu[512] * 1000) / 1000)
end
main()
