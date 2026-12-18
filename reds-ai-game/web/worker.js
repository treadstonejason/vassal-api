// The game engine (engine.js: the rules and the general, compiled to WebAssembly) in a worker, so the
// page stays responsive while the general thinks. Messages: {id, op: 'data'} -> the map and counters;
// {id, op: 'step', req} -> the game played up to the next decision (see general/src/web.cpp).
// The look-ahead's judge (plans/judge.txt: general/lab/judge.bin in base64) is handed to the engine once.
importScripts('engine.js');
const ready = RedsEngine().then(async M => {
  try {
    const r = await fetch('plans/judge.txt');
    if (r.ok) {
      const bin = atob((await r.text()).trim());
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const f = new Float32Array(bytes.buffer);
      const p = M._malloc(f.length * 4);
      M.HEAPF32.set(f, p >> 2);
      M._reds_set_judge(p, f.length);
      M._free(p);
    }
  } catch (e) { /* no judge: the look-ahead plays its copies to the end */ }
  return { step: M.cwrap('reds_step', 'string', ['string']), data: M.cwrap('reds_data', 'string', []) };
});
onmessage = async e => {
  const { id, op, req } = e.data;
  let out;
  try {
    const E = await ready;
    out = op === 'data' ? E.data() : E.step(req);
  } catch (err) {
    out = JSON.stringify({ fatal: 'The engine stopped: ' + err });
  }
  postMessage({ id, out });
};
