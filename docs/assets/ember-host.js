/* The host for Ember programs in WebAssembly: texts, maps, output. Works in browsers and in Node.js. MIT License.
   Here is also the garbage collector: it finds the pointers of the program on the shadow stack (see ember/wasm.py), marks what can be reached from
   there, and gives the rest back. Memory is cut into blocks of 64 KB with cells of one size each, as in the native runtime. */
(function (root) {
  "use strict";
  class Panic extends Error {}
  async function run(bytes, out, limitMB, collectKB) {
    let mem, dv, u8, ex; const dec = new TextDecoder("utf-8"), enc = new TextEncoder(), N = Number, B = BigInt, maps = new Map(); let mapId = 0;
    const fresh = () => { if (u8.buffer !== mem.buffer) { u8 = new Uint8Array(mem.buffer); dv = new DataView(mem.buffer); } };
    const len = (p) => N(dv.getBigInt64(N(p), true)), bytesOf = (p) => { fresh(); const a = N(p) + 8; return u8.subarray(a, a + len(p)); }, str = (p) => dec.decode(bytesOf(p));
    const put = (b) => { const p = ex.leaf(B(b.length + 9)); fresh(); dv.setBigInt64(N(p), B(b.length), true); u8.set(b, N(p) + 8); return p; }, text = (s) => { const n = s.length; let p = 0; if (n < 64) { p = ex.leaf(B(n + 9)); fresh(); const q = N(p) + 8; let i = 0; for (; i < n; i++) { const c = s.charCodeAt(i); if (c > 127) break; u8[q + i] = c; } if (i === n) { dv.setBigInt64(q - 8, B(n), true); return p; } } return put(enc.encode(s)); };
    const panic = (msg, line) => { const e = new Panic(msg); e.line = N(line || 0); throw e; };
    const f2s = (x) => { if (x !== x) return "nan"; if (!isFinite(x)) return x > 0 ? "inf" : "-inf"; if (x === 0) return Object.is(x, -0) ? "-0.0" : "0.0"; let [m, e] = x.toExponential().split("e"); e = +e; let s = ""; if (m[0] === "-") { s = "-"; m = m.slice(1); } const d = m.replace(".", ""); if (e < -4 || e >= 16) return s + m + "e" + (e < 0 ? "-" : "+") + String(Math.abs(e)).padStart(2, "0"); if (e < 0) return s + "0." + "0".repeat(-e - 1) + d; return s + d.slice(0, e + 1).padEnd(e + 1, "0") + "." + (d.slice(e + 1) || "0"); };
    const quote = (s) => '"' + s.replace(/\\/g, "\\\\").replace(/"/g, '\\"').replace(/\n/g, "\\n").replace(/\t/g, "\\t") + '"', at = (s, i, line) => { const n = len(s); if (i < 0n || i >= B(n)) panic(`index ${i} is outside of a text with length ${n}`, line); return bytesOf(s)[N(i)]; };
    const latin = (b) => { let s = ""; for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]); return s; }, key = (m, k) => (m.text ? latin(bytesOf(k)) : k), M = (m) => maps.get(dv.getUint32(N(m), true));
    const host = {
      concat: (a, b) => { const x = len(a), y = len(b); if (!x) return b; if (!y) return a; const p = ex.leaf(B(x + y + 9)); fresh(); const q = N(p); dv.setBigInt64(q, B(x + y), true); u8.copyWithin(q + 8, N(a) + 8, N(a) + 8 + x); u8.copyWithin(q + 8 + x, N(b) + 8, N(b) + 8 + y); return p; },
      streq: (a, b) => { fresh(); const n = len(a); if (n !== len(b)) return 0n; for (let i = 8; i < n + 8; i++) if (u8[N(a) + i] !== u8[N(b) + i]) return 0n; return 1n; },
      strcmp: (a, b) => { const x = bytesOf(a), y = bytesOf(b), n = Math.min(x.length, y.length); for (let i = 0; i < n; i++) if (x[i] !== y[i]) return x[i] < y[i] ? -1n : 1n; return B(Math.sign(x.length - y.length)); },
      str_i: (a) => text(String(a)), str_f: (a) => text(f2s(a)), str_b: (a) => text(a ? "true" : "false"), quote: (a) => put(Uint8Array.from([34, ...bytesOf(a)].flatMap((c, i) => (i === 0 ? [34] : c === 92 || c === 34 ? [92, c] : c === 10 ? [92, 110] : c === 9 ? [92, 116] : [c])).concat(34))),
      slen: (a) => { fresh(); return B(len(a)); }, byte: (s, i, l) => { fresh(); return B(at(s, i, l)); }, stridx: (s, i, l) => { fresh(); return put([at(s, i, l)]); },
      slice: (s, a, b, l) => { fresh(); const n = B(len(s)); if (a < 0n || b < a || b > n) panic(`slice ${a}..${b} of a text with length ${n}`, l); return put(bytesOf(s).slice(N(a), N(b))); },
      chr: (n) => text(n < 0n || n > 0x10ffffn || (n >= 0xd800n && n < 0xe000n) ? "\ufffd" : String.fromCodePoint(N(n))), chars: (s) => list([...str(s)].map(text)),
      pop: (l, line) => { fresh(); const p = N(l), n = len(l); if (!n) panic("pop from an empty list", line); dv.setBigInt64(p, B(n - 1), true); return dv.getBigInt64(N(dv.getBigInt64(p + 16, true)) + 8 * (n - 1), true); },
      fill: (v, n) => { n = n < 0n ? 0n : n; const l = list([]), d = ex.alloc(n * 8n); fresh(); const p = N(l); dv.setBigInt64(p, n, true); dv.setBigInt64(p + 8, n, true); dv.setBigInt64(p + 16, d, true); new BigInt64Array(mem.buffer, N(d), N(n)).fill(v); return l; },
      map_new: (t) => { const m = new Map(); m.text = !!t; const p = gc.map(); dv.setBigInt64(N(p), 0n, true); dv.setUint32(N(p), ++mapId, true); maps.set(mapId, m); return p; }, map_set: (m, k, v) => { m = M(m); const q = key(m, k), o = m.get(q); m.set(q, [o ? o[0] : k, v]); }, map_get: (m, k, l) => { m = M(m); const e = m.get(key(m, k)); if (!e) panic(`the key ${m.text ? quote(str(k)) : k} isn't in the map`, l); return e[1]; },
      map_has: (m, k) => { m = M(m); return m.has(key(m, k)) ? 1n : 0n; }, map_del: (m, k) => { m = M(m); m.delete(key(m, k)); }, map_len: (m) => B(M(m).size), map_keys: (m) => list([...M(m).values()].map((e) => e[0])),
      pow: Math.pow, atan2: Math.atan2, clock: () => performance.now() / 1000, sin: Math.sin, cos: Math.cos, exp: Math.exp, log: Math.log, read_line: () => text((root.prompt && root.prompt("Input:")) || ""), read_file: (p, l) => { const name = str(p).split("/").pop(), f = (root.EmberFiles || {})[name]; if (f === undefined) panic(`there's no file "${name}" here. On the Bloch page, the button "Add a file" makes one available`, l); return put(enc.encode(f)); },
      s2f: (s, l) => { const t = str(s).trim(), x = Number(t); if (!t || x !== x) panic(quote(str(s)) + " isn't a number", l); return x; }, panic: (s, l) => panic(str(s), l), print: (s) => out(str(s) + "\n"),
      refill: (c) => gc.refill(N(c)), big: (n) => gc.big(N(n)), collect: () => gc.collect(), deep: () => { const p = new Panic("too many nested calls"); p.line = 0; throw p; },
      _thread_start: () => -1n, _thread_join: () => {}, cores: () => 1n, _lapack: () => 0n, _mon_new: () => 0n, _mon_enter: () => {}, _mon_leave: () => {}, _mon_wait: () => 0n, _mon_wake: () => {},
      bounds: (i, n, l) => panic(`index ${i} is outside of a list with length ${n}`, l), divzero: (l) => panic("division by zero", l),
    };
    /* ---- the collector. Cells: classes 1..128 are 16, 32 ... 2048 bytes with pointers, 130..257 the same without (texts), 0 is for maps */
    const gc = (() => {
      const BL = 65536, CELLS = 4096, FREE = 0, LARGE = -1, REST = -2, first = new Map(); let base = 0, n = 0, size = [], cls = [], span = [], marks = new Uint8Array(CELLS * 64), pool = [], since = 0, live = 0, count = 0, grey = [], u32;
      const floor = (collectKB === undefined ? 65536 : collectKB) * 1024; let limit = floor;
      const MID = [4096, 8192, 16384, 32768], mid = [0, 0, 0, 0];             // classes 258..261: longer lists, several in one block
      const bytesOfClass = (c) => (c >= 258 ? MID[c - 258] : c % 129 === 0 ? 16 : (c % 129) * 16);
      const add = (k) => { const b = n; if ((base + (n + k) * BL) > (limitMB || 1024) * 1048576) panic("out of memory", 0); const need = base + (n + k) * BL - mem.buffer.byteLength; if (need > 0) mem.grow(Math.ceil(Math.max(need, Math.min(16 * BL, mem.buffer.byteLength)) / BL)); fresh(); n += k; if (marks.length < n * CELLS) { const m = new Uint8Array(2 * n * CELLS); m.set(marks); marks = m; } return b; };
      const ask = () => { if (since > limit) dv.setUint32(8, 1, true); };
      return {
        init() { base = ex.base.value; }, stats: () => ({ collections: count, live }),
        refill(c) {                                                          /* chain the free cells of one block, and return the first */
          const s = bytesOfClass(c), m = Math.floor(BL / s), todo = first.get(c); if (!todo) first.set(c, []);
          for (;;) {
            let b = todo && todo.length ? todo.pop() : -1; const old = b >= 0; if (b < 0) { b = pool.length ? pool.pop() : add(1); size[b] = s; cls[b] = c; marks.fill(0, b * CELLS, b * CELLS + m); }
            fresh(); const at = base + b * BL; let head = 0, free = 0;
            for (let i = m - 1; i >= 0; i--) if (!marks[b * CELLS + i]) { const p = at + i * s; dv.setUint32(p, head, true); dv.setUint32(p + 4, 0, true); head = p; free++; }
            if (!head) continue; since += free * s; ask(); return B(head);
          }
        },
        map() { fresh(); const p = dv.getUint32(16, true) || N(this.refill(0)); dv.setUint32(16, dv.getUint32(p, true), true); return B(p); },
        big(bytes) {
          for (let i = 0; i < 4; i++) if (bytes <= MID[i]) { fresh(); const p = mid[i] || N(this.refill(258 + i)); fresh(); mid[i] = dv.getUint32(p, true); return B(p); }
          const k = Math.ceil(bytes / BL); let b = -1; if (k === 1 && pool.length) b = pool.pop(); else if (pool.length >= k) { pool.sort((x, y) => x - y); for (let i = 0, r = 0; i < pool.length; i++) { r = i && pool[i] === pool[i - 1] + 1 ? r + 1 : 1; if (r === k) { b = pool[i - k + 1]; pool.splice(i - k + 1, k); break; } } }
          if (b < 0) b = add(k); size[b] = LARGE; span[b] = k; for (let i = 1; i < k; i++) { size[b + i] = REST; span[b + i] = b; } since += k * BL; ask(); return B(base + b * BL);
        },
        collect() {
          fresh(); count++; live = 0; dv.setUint32(8, 0, true); u32 = new Uint32Array(mem.buffer); marks.fill(0, 0, n * CELLS); const end = base + n * BL;
          const look = (lo, hi) => {
            if (hi !== 0 || lo < base || lo >= end) return; let o = lo - base, b = Math.floor(o / BL), s = size[b]; if (s === FREE || s === undefined) return; if (s === REST) { b = span[b]; s = LARGE; }
            const i = s === LARGE ? 0 : Math.floor((o % BL) / s); if (marks[b * CELLS + i]) return; marks[b * CELLS + i] = 1; const len = s === LARGE ? span[b] * BL : s; live += len; if (cls[b] > 129 && cls[b] < 258 && s !== LARGE) return; grey.push(base + b * BL + i * (s === LARGE ? 0 : s), s === LARGE || cls[b] ? len : -1);
          };
          const big = (v) => { if (v >= 0n && v < 4294967296n) look(N(v), 0); };
          for (let p = 2080 >> 2, e = ex.sp.value >> 2; p < e; p += 2) look(u32[p], u32[p + 1]);
          for (const k in ex) if (k.startsWith("root")) big(ex[k].value);
          while (grey.length) { const len = grey.pop(), p = grey.pop(); if (len < 0) { const m = maps.get(u32[p >> 2]); if (m) for (const e of m.values()) { if (m.text) big(e[0]); big(e[1]); } } else for (let q = p >> 2, e = (p + len) >> 2; q < e; q += 2) look(u32[q], u32[q + 1]); }
          first.clear(); pool = [];
          for (let b = 0; b < n; b++) {                                      /* empty blocks go back; the others wait until somebody needs a cell of their size */
            const s = size[b];
            if (s > 0) { const m = Math.floor(BL / s), part = marks.subarray(b * CELLS, b * CELLS + m); if (cls[b] === 0) for (let i = 0; i < m; i++) if (!part[i]) { const p = (base + b * BL + i * s) >> 2; if (u32[p + 1] === 0 && maps.has(u32[p])) maps.delete(u32[p]); }
              if (part.includes(1)) { if (!first.has(cls[b])) first.set(cls[b], []); first.get(cls[b]).push(b); } else { size[b] = FREE; pool.push(b); } }
            else if (s === LARGE) { if (!marks[b * CELLS]) { for (let i = 0; i < span[b]; i++) { size[b + i] = FREE; pool.push(b + i); } b += span[b] - 1; } }
            else if (s !== REST) pool.push(b);
          }
          for (let c = 0; c < 258; c++) { dv.setUint32(16 + 8 * c, 0, true); dv.setUint32(20 + 8 * c, 0, true); }
          mid.fill(0); since = 0; limit = Math.max(floor, live);
        },
      };
    })();
    const list = (vs) => { const p = ex.alloc(24n); fresh(); for (let i = 0; i < 24; i += 8) dv.setBigInt64(N(p) + i, 0n, true); for (const v of vs) ex.push(p, v); return p; };
    const { instance } = await WebAssembly.instantiate(bytes, { host }); ex = instance.exports; mem = ex.memory; u8 = new Uint8Array(mem.buffer); dv = new DataView(mem.buffer); gc.init(); const t0 = performance.now();
    try { ex.main(); } catch (e) { if (e instanceof RangeError) { const p = new Panic("too many nested calls"); p.line = 0; throw p; } throw e; }
    return { ms: performance.now() - t0, memory: mem.buffer.byteLength, ...gc.stats() };
  }
  const api = { run, Panic }; if (typeof module !== "undefined" && module.exports) module.exports = api; else root.EmberHost = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
