def build(d): return (None, None) if d == 0 else (build(d - 1), build(d - 1))
def check(t): return 0 if t is None else 1 + check(t[0]) + check(t[1])
most = 17; long = build(most)
for d in range(4, most + 1, 4):
    r = 1 << (most - d + 4); s = 0
    for _ in range(r): s += check(build(d))
    print(r, "trees of depth", d, "check", s)
print("long lived tree", check(long))
