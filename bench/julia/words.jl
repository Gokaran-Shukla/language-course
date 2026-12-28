function main(); c = Dict{String, Int}(); s = 42; for _ in 1:2000000; s = (s * 1103515245 + 12345) % 2147483648; w = "w$(s ÷ 65536 % 5000)"; c[w] = get(c, w, 0) + 1; end; println(length(c), " ", maximum(values(c))); end
main()
