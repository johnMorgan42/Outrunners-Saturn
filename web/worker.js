// One of the page's workers: Python with the converters, and sound.js to record with. It does one job at a time.
importScripts("pyodide/pyodide.js");
let py, runner, chips, remarks;
const PYTHON = {
  "": ["build"], convert: ["convert", "boot", "crew", "engine", "formula", "hills", "jingle", "ninth", "pack", "pit", "portrait", "poses", "small",
    ..."arrow board car close demo formula hud idle lap load map mega music name number party pose radio ring show sign songs sound ticker title tunes two voices".split(" ").map(n => "convert_" + n)],
  tools: ["extract_orunners", "from_rom", "games", "make_ref", "render_world", "versions"], record: ["record", "record_mega"],
};
const bytes = async url => { const r = await fetch(url); if (!r.ok) throw Error(`${url} could not be loaded (${r.status})`); return new Uint8Array(await r.arrayBuffer()); };

async function start() {
  py = await loadPyodide({ indexURL: new URL("pyodide/", location.href).href });
  await py.loadPackage(["numpy", "pillow"]);
  const FS = py.FS, put = async (url, path) => FS.writeFile(path, await bytes(url));
  for (const d of ["/repo", "/repo/data", "/program/link-test", "/blobs", "/work", "/work/gen", "/work/rec"]) FS.mkdirTree(d);
  const all = [];
  for (const [dir, names] of Object.entries(PYTHON)) { FS.mkdirTree("/repo/" + dir); for (const n of names) all.push(put(`../${dir ? dir + "/" : ""}${n}.py`, `/repo/${dir}/${n}.py`)); }
  for (const n of ["arcade.npz", "measured.npz", "sway.json", "versions.npz"]) all.push(put("../data/" + n, "/repo/data/" + n));
  for (const d of ["", "link-test/"]) for (const n of ["0.BIN", "1.BIN", "places.json"].map(n => d + n)) all.push(put("program/" + n, "/program/" + n));
  all.push(put("runner.py", "/repo/runner.py")); await Promise.all(all);
  runner = py.runPython("import sys; sys.path.insert(0, '/repo'); import runner; runner");
}

// ---- sound
let recorder;                                               // sound.js, for as long as a job needs it
function record(what) {
  recorder ??= new Worker("sound.js");
  return new Promise((yes, no) => { recorder.onmessage = ({ data }) => data.error === undefined ? yes(data.sound) : no(Error(data.error)); recorder.onerror = e => no(Error(e.message || "a part of the page stopped, perhaps for lack of memory")); recorder.postMessage(what); });
}
function recorded() { recorder?.terminate(); recorder = undefined; }

async function recordArcade(name) {
  if (!chips) { runner.board(); chips = { program: py.FS.readFile("/work/program.rom"), samples: py.FS.readFile("/work/samples.rom") }; }
  const [codes, gap, way, engine, both] = JSON.parse(runner.sound(name));
  if (name === "v4" && remarks) return py.FS.writeFile("/work/rec/v4.f32", remarks);       // every radio song needs this one
  const sound = await record({ ...chips, codes, gap, way, engine, both });
  py.FS.writeFile(`/work/rec/${name}${both ? ".middle" : ""}.f32`, sound); if (name === "v4") remarks = sound;
}

async function recordMega(name) { py.FS.writeFile("/out.wav", await record({ rom: py.FS.readFile("/work/mega.bin"), script: runner.mega_script(name) })); runner.mega_done(name); recorded(); }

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
  async job({ files, arcade: a = [], mega = [], run = [], sizes, program, test, out }) {
    runner.clear(); runner.version(!!test);
    for (const [n, b] of Object.entries(files)) py.FS.writeFile("/work/gen/" + n, b);
    for (const n of a) await recordArcade(n);
    recorded();
    for (const n of mega) await recordMega(n);
    for (const line of run) runner.run(line);
    if (sizes) runner.remarks(JSON.stringify(sizes));
    if (program) runner.program(test ? "/program/link-test" : "/program");
    const made = {}; for (const n of runner.collect(out).toJs()) { const b = py.FS.readFile("/work/gen/" + n); made[n] = /\.(PCM|RAW)$/.test(n) ? new Blob([b]) : b; }       // the browser can put a Blob on the disk
    runner.clear(); return made;
  },
};
let queue = Promise.resolve();
onmessage = ({ data: { id, action, args } }) => {
  queue = queue.then(async () => {
    try { const value = (await actions[action](args || {})) ?? null; postMessage({ id, value }); }
    catch (e) { recorded(); postMessage({ id, error: String(e && e.message || e) }); }
  });
};
