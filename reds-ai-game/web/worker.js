// The game engine (engine.js: the rules and the general, compiled to WebAssembly) in a worker, so the
// page stays responsive while the general thinks. Messages: {id, op: 'data'} -> the map and counters;
// {id, op: 'step', req} -> the game played up to the next decision (see general/src/web.cpp).
importScripts('engine.js');
const ready = RedsEngine().then(M => ({
  step: M.cwrap('reds_step', 'string', ['string']),
  data: M.cwrap('reds_data', 'string', [])
}));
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
