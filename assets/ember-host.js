/* The host for Ember programs in WebAssembly: texts, maps, output. Works in browsers and in Node.js. MIT License.
   Memory is only handed out, never collected: fine for programs that run for seconds. */
(function (root) {
  "use strict";
  class Panic extends Error {}
  async function run(bytes, out, limitMB) {
    let mem, dv, u8, ex; const dec = new TextDecoder("utf-8"), enc = new TextEncoder(), N = Number, B = BigInt, maps = [];
    const fresh = () => { if (u8.buffer !== mem.buffer) { u8 = new Uint8Array(mem.buffer); dv = new DataView(mem.buffer); } };
    const len = (p) => N(dv.getBigInt64(N(p), true)), bytesOf = (p) => { fresh(); const a = N(p) + 8; return u8.subarray(a, a + len(p)); }, str = (p) => dec.decode(bytesOf(p));
    const put = (b) => { const p = ex.alloc(B(b.length + 9)); fresh(); dv.setBigInt64(N(p), B(b.length), true); u8.set(b, N(p) + 8); return p; }, text = (s) => { const n = s.length; let p = 0; if (n < 64) { p = ex.alloc(B(n + 9)); fresh(); const q = N(p) + 8; let i = 0; for (; i < n; i++) { const c = s.charCodeAt(i); if (c > 127) break; u8[q + i] = c; } if (i === n) { dv.setBigInt64(q - 8, B(n), true); return p; } } return put(enc.encode(s)); };
    const panic = (msg, line) => { const e = new Panic(msg); e.line = N(line || 0); throw e; };
    const f2s = (x) => { if (x !== x) return "nan"; if (!isFinite(x)) return x > 0 ? "inf" : "-inf"; if (x === 0) return Object.is(x, -0) ? "-0.0" : "0.0"; let [m, e] = x.toExponential().split("e"); e = +e; let s = ""; if (m[0] === "-") { s = "-"; m = m.slice(1); } const d = m.replace(".", ""); if (e < -4 || e >= 16) return s + m + "e" + (e < 0 ? "-" : "+") + String(Math.abs(e)).padStart(2, "0"); if (e < 0) return s + "0." + "0".repeat(-e - 1) + d; return s + d.slice(0, e + 1).padEnd(e + 1, "0") + "." + (d.slice(e + 1) || "0"); };
    const quote = (s) => '"' + s.replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\n/g, "\\n").replace(/\t/g, "\\t") + '"', at = (s, i, line) => { const n = len(s); if (i < 0n || i >= B(n)) panic(`index ${i} is outside of a text with length ${n}`, line); return bytesOf(s)[N(i)]; };
    const latin = (b) => { let s = ""; for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]); return s; }, key = (m, k) => (m.text ? latin(bytesOf(k)) : k), M = (m) => maps[N(m)];
    const host = {
      concat: (a, b) => { const x = len(a), y = len(b); if (!x) return b; if (!y) return a; const p = ex.alloc(B(x + y + 9)); fresh(); const q = N(p); dv.setBigInt64(q, B(x + y), true); u8.copyWithin(q + 8, N(a) + 8, N(a) + 8 + x); u8.copyWithin(q + 8 + x, N(b) + 8, N(b) + 8 + y); return p; },
      streq: (a, b) => { fresh(); const n = len(a); if (n !== len(b)) return 0n; for (let i = 8; i < n + 8; i++) if (u8[N(a) + i] !== u8[N(b) + i]) return 0n; return 1n; },
      strcmp: (a, b) => { const x = bytesOf(a), y = bytesOf(b), n = Math.min(x.length, y.length); for (let i = 0; i < n; i++) if (x[i] !== y[i]) return x[i] < y[i] ? -1n : 1n; return B(Math.sign(x.length - y.length)); },
      str_i: (a) => text(String(a)), str_f: (a) => text(f2s(a)), str_b: (a) => text(a ? "true" : "false"), quote: (a) => put(Uint8Array.from([34, ...bytesOf(a)].flatMap((c, i) => (i === 0 ? [34] : c === 92 || c === 34 ? [92, c] : c === 10 ? [92, 110] : c === 9 ? [92, 116] : [c])).concat(34))),
      slen: (a) => { fresh(); return B(len(a)); }, byte: (s, i, l) => { fresh(); return B(at(s, i, l)); }, stridx: (s, i, l) => { fresh(); return put([at(s, i, l)]); },
      slice: (s, a, b, l) => { fresh(); const n = B(len(s)); if (a < 0n || b < a || b > n) panic(`slice ${a}..${b} of a text with length ${n}`, l); return put(bytesOf(s).slice(N(a), N(b))); },
      chr: (n) => text(n < 0n || n > 0x10ffffn || (n >= 0xd800n && n < 0xe000n) ? "\ufffd" : String.fromCodePoint(N(n))), chars: (s) => list([...str(s)].map(text)),
      pop: (l, line) => { fresh(); const p = N(l), n = len(l); if (!n) panic("pop from an empty list", line); dv.setBigInt64(p, B(n - 1), true); return dv.getBigInt64(N(dv.getBigInt64(p + 16, true)) + 8 * (n - 1), true); },
      fill: (v, n) => { n = n < 0n ? 0n : n; const l = list([]), d = ex.alloc(n * 8n); fresh(); const p = N(l); dv.setBigInt64(p, n, true); dv.setBigInt64(p + 8, n, true); dv.setBigInt64(p + 16, d, true); if (v) new BigInt64Array(mem.buffer, N(d), N(n)).fill(v); return l; },
      map_new: (t) => { const m = new Map(); m.text = !!t; maps.push(m); return B(maps.length - 1); }, map_set: (m, k, v) => { m = M(m); const q = key(m, k), o = m.get(q); m.set(q, [o ? o[0] : k, v]); }, map_get: (m, k, l) => { m = M(m); const e = m.get(key(m, k)); if (!e) panic(`the key ${m.text ? quote(str(k)) : k} isn't in the map`, l); return e[1]; },
      map_has: (m, k) => { m = M(m); return m.has(key(m, k)) ? 1n : 0n; }, map_del: (m, k) => { m = M(m); m.delete(key(m, k)); }, map_len: (m) => B(M(m).size), map_keys: (m) => list([...M(m).values()].map((e) => e[0])),
      pow: Math.pow, clock: () => performance.now() / 1000, sin: Math.sin, cos: Math.cos, exp: Math.exp, log: Math.log, read_line: () => text((root.prompt && root.prompt("Input:")) || ""), read_file: (p, l) => panic("files can't be read in the browser", l),
      s2f: (s, l) => { const t = str(s).trim(), x = Number(t); if (!t || x !== x) panic(quote(str(s)) + " isn't a number", l); return x; }, panic: (s, l) => panic(str(s), l), print: (s) => out(str(s) + "\n"),
      grow: (h) => { const need = Math.ceil((N(h) - mem.buffer.byteLength) / 65536), more = Math.max(need, Math.min(1024, mem.buffer.byteLength / 65536)); if (N(h) > (limitMB || 1024) * 1048576) panic("out of memory (the version in the browser never frees memory)"); mem.grow(more); fresh(); },
      bounds: (i, n, l) => panic(`index ${i} is outside of a list with length ${n}`, l), divzero: (l) => panic("division by zero", l),
    };
    const list = (vs) => { const p = ex.alloc(24n); fresh(); for (const v of vs) ex.push(p, v); return p; };
    const { instance } = await WebAssembly.instantiate(bytes, { host }); ex = instance.exports; mem = ex.memory; u8 = new Uint8Array(mem.buffer); dv = new DataView(mem.buffer); const t0 = performance.now();
    try { ex.main(); } catch (e) { if (e instanceof RangeError) { const p = new Panic("too many nested calls"); p.line = 0; throw p; } throw e; }
    return { ms: performance.now() - t0, memory: mem.buffer.byteLength };
  }
  const api = { run, Panic }; if (typeof module !== "undefined" && module.exports) module.exports = api; else root.EmberHost = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
