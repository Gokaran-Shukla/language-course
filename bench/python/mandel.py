def main(n):
    inside = 0
    for y in range(n):
        for x in range(n):
            cr, ci = 2.0 * x / n - 1.5, 2.0 * y / n - 1.0; zr = zi = 0.0; i = 0
            while i < 100 and zr * zr + zi * zi <= 4.0: zr, zi = zr * zr - zi * zi + cr, 2.0 * zr * zi + ci; i += 1
            if i == 100: inside += 1
    return inside
print(main(800))
