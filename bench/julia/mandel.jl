function main(n); inside = 0; for y in 0:n-1, x in 0:n-1; cr, ci = 2.0x / n - 1.5, 2.0y / n - 1.0; zr = zi = 0.0; i = 0; while i < 100 && zr * zr + zi * zi <= 4.0; zr, zi = zr * zr - zi * zi + cr, 2.0 * zr * zi + ci; i += 1; end; inside += i == 100; end; inside; end
println(main(800))
