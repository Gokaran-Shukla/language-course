let n = 800, inside = 0; function point(cr, ci) { let zr = 0, zi = 0, i = 0; while (i < 100 && zr * zr + zi * zi <= 4) { const t = zr * zr - zi * zi + cr; zi = 2 * zr * zi + ci; zr = t; i++; } return i; }
for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (point((2 * x) / n - 1.5, (2 * y) / n - 1) === 100) inside++; console.log(inside);
