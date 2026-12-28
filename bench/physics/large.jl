using LinearAlgebra
function main()
    w = 24; l = 25; n = w * l; h = zeros(ComplexF64, n, n); x = 42
    for a in 0:w-1, b in 0:l-1
        i = a * l + b + 1; x = (x * 1103515245 + 12345) % 2147483648; h[i, i] = x / 2147483648 - 0.5
        if a + 1 < w; h[i, i+l] = -1; h[i+l, i] = -1; end
        if b + 1 < l; t = -cis(2pi * a / 8); h[i, i+1] = t; h[i+1, i] = conj(t); end
    end
    e = eigen(Hermitian(h)); p = sum(abs2.(e.vectors[:, 1]) .^ 2)
    println(join([floor(v * 10000 + 0.5) / 10000 for v in (e.values[1], e.values[n÷2+1], p)], " "))
end
main()
