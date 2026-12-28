using LinearAlgebra
function main()
    n = 24; h = zeros(ComplexF64, n, n); t = zeros(ComplexF64, n, n)
    for i in 1:n; t[i, i] = -1; if i < n; h[i, i+1] = -1; h[i+1, i] = -1; end; end
    s = 0.0; one_ = Matrix{ComplexF64}(I, n, n)
    for q in 0:59
        z = complex(-4 + 8q / 59, 0.01) * one_; a = t; b = collect(t'); es = h; e = h
        for _ in 1:12; g = inv(z - e); ag = a * g; bg = b * g; agb = ag * b; es = es + agb; e = e + agb + bg * a; a = ag * a; b = bg * b; end
        s -= imag(tr(inv(z - es))) / pi
    end
    println(floor(s * 10000 + 0.5) / 10000)
end
main()
