def main():
    c = {}; s = 42
    for _ in range(2000000):
        s = (s * 1103515245 + 12345) % 2147483648; w = f"w{s // 65536 % 5000}"; c[w] = c.get(w, 0) + 1
    print(len(c), max(c.values()))
main()
