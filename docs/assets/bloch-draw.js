/* Draws the lines that plot and heatmap print in Bloch (see ember/bloch/draw.py for the same in Python). MIT License. */
(function () {
  "use strict";
  const C = ["#b4431b", "#2563a8", "#2e8540", "#8a4fbf", "#c98a00", "#007c89"], esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const ticks = (a, b, n) => { if (!(b > a)) return [a]; let s = 10 ** Math.floor(Math.log10((b - a) / n)); s *= [1, 2, 5, 10].find((k) => (b - a) / (s * k) <= n + 0.5); const o = []; for (let k = Math.ceil(a / s - 1e-9); k <= Math.floor(b / s + 1e-9); k++) o.push(+(k * s).toPrecision(12)); return o; };
  function svg(line) {
    const at = line.indexOf(" "), kind = line.slice(0, at), [title, ...rows] = line.slice(at + 1).trimEnd().split("\t"), D = rows.map((r) => r.split(" ").map(Number)), W = 640, H = 420, L = 64, R = 16, T = 40, B = 44;
    let o = `<svg xmlns="http://www.w3.org/2000/svg" class="bl-pic" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(title)}" font-family="sans-serif" font-size="14"><rect width="${W}" height="${H}" fill="#fff"/><text x="${W / 2}" y="24" text-anchor="middle" font-size="16" font-weight="600" fill="#222">${esc(title)}</text>`;
    if (kind === "@map") {
      const n = D.length, m = D[0].length; let lo = Infinity, hi = -Infinity; D.forEach((r) => r.forEach((v) => { lo = Math.min(lo, v); hi = Math.max(hi, v); })); const w = (W - 40) / m, h = (H - 60) / n;
      D.forEach((r, i) => r.forEach((v, j) => { const t = (v - lo) / (hi - lo || 1); o += `<rect x="${(20 + j * w).toFixed(2)}" y="${(T + (n - 1 - i) * h).toFixed(2)}" width="${(w + 0.5).toFixed(2)}" height="${(h + 0.5).toFixed(2)}" shape-rendering="crispEdges" fill="rgb(${Math.min(255, 408 * t) | 0},${(40 + 180 * t * t) | 0},${(90 + 240 * (1 - t) * t) | 0})"/>`; }));
      return o + `<text x="20" y="${H - 6}" fill="#222">${+lo.toPrecision(4)} (dark) to ${+hi.toPrecision(4)} (bright)</text></svg>`;
    }
    const x = D[0], ys = D.slice(1); let c = Infinity, d = -Infinity; ys.forEach((y) => y.forEach((v) => { if (isFinite(v)) { c = Math.min(c, v); d = Math.max(d, v); } })); const a = Math.min(...x), b = Math.max(...x); if (c === d) d++; const pad = 0.05 * (d - c); c -= pad; d += pad;
    const X = (v) => L + ((v - a) / (b - a || 1)) * (W - L - R), Y = (v) => H - B - ((v - c) / (d - c)) * (H - T - B);
    ticks(a, b, 6).forEach((t) => { o += `<line x1="${X(t)}" x2="${X(t)}" y1="${T}" y2="${H - B}" stroke="#ddd"/><text x="${X(t)}" y="${H - B + 20}" text-anchor="middle" fill="#222">${t}</text>`; });
    ticks(c, d, 5).forEach((t) => { o += `<line x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}" stroke="#ddd"/><text x="${L - 8}" y="${Y(t) + 5}" text-anchor="end" fill="#222">${t}</text>`; });
    o += `<rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="none" stroke="#555"/>`;
    ys.forEach((y, i) => { o += `<polyline fill="none" stroke="${ys.length < 7 ? C[i] : C[1]}" stroke-width="${ys.length < 7 ? 2 : 1.2}" points="${y.map((q, k) => (isFinite(q) ? X(x[k]).toFixed(1) + "," + Y(q).toFixed(1) : "")).join(" ")}"/>`; });
    return o + "</svg>";
  }
  /* output of a program as HTML: text in a console, pictures in between */
  function html(text) {
    let o = "", buf = []; const flush = () => { if (buf.length) o += `<pre class="sd-con">${esc(buf.join("\n"))}</pre>`; buf = []; };
    text.replace(/\n$/, "").split("\n").forEach((l) => { if (/^@(plot|map) /.test(l)) { flush(); try { o += svg(l); } catch (e) { buf.push("(a picture that can't be drawn)"); } } else buf.push(l); }); flush(); return o || `<pre class="sd-con"></pre>`;
  }
  window.BlochDraw = { svg, html };
})();
