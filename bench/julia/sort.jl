function msort(x, less); n = length(x); n < 2 && return copy(x); h = n ÷ 2; a = msort(x[1:h], less); b = msort(x[h+1:end], less); o = Int[]; i = j = 1; while i <= length(a) && j <= length(b); if less(b[j], a[i]); push!(o, b[j]); j += 1; else push!(o, a[i]); i += 1; end; end; append!(o, a[i:end]); append!(o, b[j:end]); o; end
function main(); x = 12345; xs = Int[]; for _ in 1:500000; x = (x * 1103515245 + 12345) % 2147483648; push!(xs, x); end; y = msort(xs, (a, b) -> a < b); println(issorted(y), " ", y[1], " ", y[end]); end
main()
