// One of the page's workers: Python with the converters, and the two sound recorders. It does one job at a time.
importScripts("pyodide/pyodide.js", "lib/arcade.js", "lib/mega.js");
let py, runner, arcade, chips, remarks;
const locateFile = f => new URL("lib/" + f, location.href).href;
const PYTHON = {
  "": ["build"], convert: ["convert", "boot", "crew", "engine", "formula", "jingle", "ninth", "pit", "portrait", "small",
    ..."arrow board car close demo formula hud idle lap load map mega music name number party radio ring show sign songs sound ticker title tunes two voices".split(" ").map(n => "convert_" + n)],
  tools: ["extract_orunners", "from_rom", "games", "make_ref", "render_world", "versions"], record: ["record", "record_mega"],
};
const bytes = async url => { const r = await fetch(url); if (!r.ok) throw Error(`${url} could not be loaded (${r.status})`); return new Uint8Array(await r.arrayBuffer()); };

async function start() {
  py = await loadPyodide({ indexURL: new URL("pyodide/", location.href).href });
  await py.loadPackage(["numpy", "pillow"]);
  const FS = py.FS, put = async (url, path) => FS.writeFile(path, await bytes(url));
  for (const d of ["/repo", "/repo/data", "/program", "/blobs", "/work", "/work/gen", "/work/rec"]) FS.mkdirTree(d);
  const all = [];
  for (const [dir, names] of Object.entries(PYTHON)) { FS.mkdirTree("/repo/" + dir); for (const n of names) all.push(put(`../${dir ? dir + "/" : ""}${n}.py`, `/repo/${dir}/${n}.py`)); }
  for (const n of ["arcade.npz", "measured.npz", "sway.json", "versions.npz"]) all.push(put("../data/" + n, "/repo/data/" + n));
  for (const n of ["0.BIN", "1.BIN", "places.json"]) all.push(put("program/" + n, "/program/" + n));
  all.push(put("runner.py", "/repo/runner.py")); await Promise.all(all);
  runner = py.runPython("import sys; sys.path.insert(0, '/repo'); import runner; runner");
}

// ---- sound
async function recordArcade(name) {
  if (!chips) {
    arcade = await Arcade({ locateFile }); runner.board();
    const put = b => { const p = arcade._malloc(b.length); arcade.HEAPU8.set(b, p); return p; };
    chips = [put(py.FS.readFile("/work/program.rom")), put(py.FS.readFile("/work/samples.rom"))];
  }
  const [codes, gap, way, engine, both] = JSON.parse(runner.sound(name));
  if (name === "v4" && remarks) return py.FS.writeFile("/work/rec/v4.f32", remarks);       // every radio song needs this one
  const n = arcade.lengthBytesUTF8(codes) + 1, text = arcade._malloc(n), length = arcade._malloc(4); arcade.stringToUTF8(codes, text, n);
  const p = arcade._record(...chips, text, gap, way, engine, both, length), size = new Int32Array(arcade.HEAPU8.buffer, length, 1)[0] * 4;
  py.FS.writeFile(`/work/rec/${name}${both ? ".middle" : ""}.f32`, arcade.HEAPU8.subarray(p, p + size)); if (name === "v4") remarks = arcade.HEAPU8.slice(p, p + size); [p, text, length].forEach(x => arcade._free(x));
}

async function recordMega(name) {
  const m = await Mega({ locateFile, preRun: [M => { M.ENV.genesis_plus_gx_ym2612 = "mame (enhanced ym3438)"; }], print() {}, printErr() {} });
  m.FS.writeFile("rom.bin", py.FS.readFile("/work/mega.bin")); m.FS.writeFile("script.txt", runner.mega_script(name));
  m._go(); py.FS.writeFile("/out.wav", m.FS.readFile("out.wav")); runner.mega_done(name);
}

// ---- jobs
const actions = {
  start,
  have({ files }) {                                         // which games these are
    const paths = files.map(([name, data], i) => { const p = `/work/in${i}`; py.FS.mkdirTree(p); py.FS.writeFile(`${p}/${name.replace(/\//g, "_")}`, data); return `${p}/${name.replace(/\//g, "_")}`; });
    const { which, wrong, keep } = JSON.parse(runner.have(py.toPy(paths))); paths.forEach(p => py.FS.unlink(p));
    const games = {}; for (const [k, n] of [["arcade", "orunners.zip"], ["mega", "mega.bin"], ["racing", "racing.bin"]]) if (which[k]) games[n] = py.FS.readFile("/work/" + n);
    return { which, wrong, keep, games };
  },
  games({ games, blobs }) {
    for (const [n, b] of Object.entries(games)) py.FS.writeFile("/work/" + n, b);
    for (const [n, b] of Object.entries(blobs)) py.FS.writeFile("/blobs/" + n, b);
    runner.run("make_ref A REF");
  },
  async job({ files, arcade: a = [], mega = [], run = [], sizes, program, out }) {
    runner.clear();
    for (const [n, b] of Object.entries(files)) py.FS.writeFile("/work/gen/" + n, b);
    for (const n of a) await recordArcade(n);
    for (const n of mega) await recordMega(n);
    for (const line of run) runner.run(line);
    if (sizes) runner.remarks(JSON.stringify(sizes));
    if (program) runner.program();
    const made = {}; for (const n of runner.collect(out).toJs()) made[n] = py.FS.readFile("/work/gen/" + n);
    runner.clear(); return made;
  },
};
let queue = Promise.resolve();
onmessage = ({ data: { id, action, args } }) => {
  queue = queue.then(async () => {
    try { const value = (await actions[action](args || {})) ?? null; postMessage({ id, value }); }
    catch (e) { postMessage({ id, error: String(e && e.message || e) }); }
  });
};
