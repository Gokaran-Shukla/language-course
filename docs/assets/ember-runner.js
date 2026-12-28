/* Runs a compiled program beside the page, so that the page stays usable and a program without an end can be stopped. MIT License. */
importScripts("ember-host.js");
onmessage = async (m) => {
  self.EmberFiles = m.data.files; let buf = [], last = performance.now(), n = 0; const flush = () => { if (buf.length) postMessage({ out: buf }); buf = []; last = performance.now(); };
  try { const x = await self.EmberHost.run(m.data.bytes, (s) => { if (n++ < 5000) { buf.push(s); if (performance.now() - last > 200) flush(); } }); flush(); postMessage({ end: x }); }
  catch (e) { flush(); postMessage({ error: e.message || String(e), line: e.line || 0 }); }
};
