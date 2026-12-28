// Records sound for worker.js, from the arcade's sound board or in the Mega Drive game. It is a worker of its own because only ending one surely gives the memory back.
importScripts("lib/arcade.js", "lib/mega.js");
const locateFile = f => new URL("lib/" + f, location.href).href; let board, chips;

async function arcade({ program, samples, codes, gap, way, engine, both }) {
  if (!board) { board = await Arcade({ locateFile }); chips = [program, samples].map(b => { const p = board._malloc(b.length); board.HEAPU8.set(b, p); return p; }); }
  const n = board.lengthBytesUTF8(codes) + 1, text = board._malloc(n), length = board._malloc(4); board.stringToUTF8(codes, text, n);
  const p = board._record(...chips, text, gap, way, engine, both, length), size = new Int32Array(board.HEAPU8.buffer, length, 1)[0] * 4, sound = board.HEAPU8.slice(p, p + size);
  [p, text, length].forEach(x => board._free(x)); return sound;
}
async function mega({ rom, script }) {
  const m = await Mega({ locateFile, preRun: [M => { M.ENV.genesis_plus_gx_ym2612 = "mame (enhanced ym3438)"; }], print() {}, printErr() {} });
  m.FS.writeFile("rom.bin", rom); m.FS.writeFile("script.txt", script); m._go(); return m.FS.readFile("out.wav");
}
onmessage = async ({ data }) => {
  try { const sound = await (data.rom ? mega : arcade)(data); postMessage({ sound }, [sound.buffer]); } catch (e) { postMessage({ error: String(e && e.message || e) }); }
};
