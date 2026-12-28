struct Tree; a::Union{Tree, Nothing}; b::Union{Tree, Nothing}; end
build(d) = d == 0 ? Tree(nothing, nothing) : Tree(build(d - 1), build(d - 1))
check(t::Nothing) = 0
check(t::Tree) = 1 + check(t.a) + check(t.b)
function main(); most = 17; long = build(most); for d in 4:4:most; r = 1 << (most - d + 4); s = 0; for _ in 1:r; s += check(build(d)); end; println(r, " trees of depth ", d, " check ", s); end; println("long lived tree ", check(long)); end
main()
