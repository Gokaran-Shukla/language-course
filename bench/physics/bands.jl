using LinearAlgebra
function main()
    n = 64; low = 0.0; edge = 0.0
    for s in 0:99
        k = 2pi * s / 100; h = zeros(ComplexF64, n, n)
        for i in 1:n-1; t = isodd(i) ? -1 - cis(-k) : complex(-1.0); h[i, i+1] = t; h[i+1, i] = conj(t); end
        e = eigen(Hermitian(h)); low += e.values[1]; edge += abs(e.values[n÷2+1])
    end
    println(floor(low * 10000 + 0.5) / 10000, " ", floor(edge * 10000 + 0.5) / 10000)
end
main()
