def sort(x, less):
    n = len(x)
    if n < 2: return x[:]
    a, b, o, i, j = sort(x[:n // 2], less), sort(x[n // 2:], less), [], 0, 0
    while i < len(a) and j < len(b):
        if less(b[j], a[i]): o.append(b[j]); j += 1
        else: o.append(a[i]); i += 1
    return o + a[i:] + b[j:]
x, xs = 12345, []
for _ in range(500000): x = (x * 1103515245 + 12345) % 2147483648; xs.append(x)
y = sort(xs, lambda a, b: a < b)
print("true" if all(y[i - 1] <= y[i] for i in range(1, len(y))) else "false", y[0], y[-1])
