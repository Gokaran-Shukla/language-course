"""Turns the lines that plot and heatmap print into SVG pictures. The same drawing, for web pages, is in assets/bloch-draw.js. MIT License."""
import math

COLORS = ["#b4431b", "#2563a8", "#2e8540", "#8a4fbf", "#c98a00", "#007c89"]


def ticks(a, b, n=5):
    if not b > a: return [a]
    s = 10 ** math.floor(math.log10((b - a) / n)); s *= next(k for k in (1, 2, 5, 10) if (b - a) / (s * k) <= n + 0.5)
    return [round(k * s, 12) for k in range(math.ceil(a / s - 1e-9), math.floor(b / s + 1e-9) + 1)]


def svg(line: str) -> str:
    kind, _, rest = line.rstrip("\n").partition(" "); title, *rows = rest.split("\t"); data = [[float(x) for x in r.split()] for r in rows]; W, H, L, R, T, B = 640, 420, 64, 16, 40, 44
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="14"><rect width="{W}" height="{H}" fill="#fff"/>', f'<text x="{W / 2}" y="24" text-anchor="middle" font-size="16" font-weight="600">{title.replace("&", "&amp;").replace("<", "&lt;")}</text>']
    if kind == "@map":
        n, m = len(data), len(data[0]); lo = min(map(min, data)); hi = max(map(max, data)); w, h = (W - 40) / m, (H - 60) / n
        for i, r in enumerate(data):
            for j, v in enumerate(r):
                t = (v - lo) / ((hi - lo) or 1); o.append(f'<rect x="{20 + j * w:.2f}" y="{T + (n - 1 - i) * h:.2f}" width="{w + .5:.2f}" height="{h + .5:.2f}" fill="rgb({int(255 * min(1, 1.6 * t))},{int(40 + 180 * t * t)},{int(90 + 120 * (1 - t) * t * 2)})"/>')
        return "".join(o) + f'<text x="20" y="{H - 6}">{lo:.4g} (dark) to {hi:.4g} (bright)</text></svg>'
    x, ys = data[0], data[1:]; ok = [v for y in ys for v in y if v == v and abs(v) < 1e300]; a, b, c, d = min(x), max(x), min(ok), max(ok); d += (d == c); pad = 0.05 * (d - c); c -= pad; d += pad
    X = lambda v: L + (v - a) / ((b - a) or 1) * (W - L - R); Y = lambda v: H - B - (v - c) / (d - c) * (H - T - B)
    for t in ticks(a, b, 6): o.append(f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{T}" y2="{H - B}" stroke="#ddd"/><text x="{X(t):.1f}" y="{H - B + 20}" text-anchor="middle">{t:g}</text>')
    for t in ticks(c, d): o.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="#ddd"/><text x="{L - 8}" y="{Y(t) + 5:.1f}" text-anchor="end">{t:g}</text>')
    o.append(f'<rect x="{L}" y="{T}" width="{W - L - R}" height="{H - T - B}" fill="none" stroke="#555"/>')
    for i, y in enumerate(ys): o.append(f'<polyline fill="none" stroke="{COLORS[i % 6] if len(ys) < 7 else COLORS[1]}" stroke-width="{2 if len(ys) < 7 else 1.2}" points="' + " ".join(f"{X(p):.1f},{Y(q):.1f}" for p, q in zip(x, y) if q == q) + '"/>')
    return "".join(o) + "</svg>"
