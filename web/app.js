// The page itself: finds the games among the chosen files, gives the jobs to a few workers and offers the disc.
import { JOBS } from "./jobs.js";
const $ = id => document.getElementById(id), here = new URL(".", import.meta.url);
const NAMES = { "orunners.zip": "arcade", "mega.bin": "mega", "racing.bin": "racing" };
const BLOBS = "https://raw.githubusercontent.com/yaul-org/libyaul/e509124d99ac36bda2ea4149b817cecd19068277/libyaul/ip/blobs";
const SUMS = { sys_sec: "316019692b31281100ff78848f43115768dc42b7", sys_arej: "7623666efbf7d361b4fabde9814259551f10a768", sys_aret: "1b36e8adb032618c608491904d4d1ec903125e80",
  sys_areu: "34a2b70e4dd7e5616f24ae8ef0fd70227c8b28c1", sys_aree: "f0a0951a32c83b0d9f2e7a5ae96c3bf97de637a7", sys_init: "385768e091339f55e120dff5f79e545d67b77321" };
const games = {}, kept = []; let first, busy = false;

class Helper {                                              // a worker that answers
  constructor() {
    this.waiting = new Map(); this.id = 0; this.worker = new Worker(new URL("worker.js", here));
    this.worker.onmessage = ({ data: { id, value, error } }) => { const [yes, no] = this.waiting.get(id); this.waiting.delete(id); error === undefined ? yes(value) : no(Error(error)); };
    this.worker.onerror = e => { this.waiting.forEach(([, no]) => no(Error(e.message || "a part of the page stopped, perhaps for lack of memory"))); this.waiting.clear(); };
    this.ready = this.ask("start"); this.ready.catch(() => {});
  }
  ask(action, args) { return new Promise((yes, no) => { this.waiting.set(++this.id, [yes, no]); this.worker.postMessage({ id: this.id, action, args }); }); }
}

function note(text, bad) { $("note").textContent = text; $("note").classList.toggle("bad", !!bad); }

// ---- the games
let adding = Promise.resolve();
function add(files) { const list = [...files]; adding = adding.then(() => look(list)).catch(e => note(`Something went wrong: ${e.message}`, true)); }
async function look(list) {
  if (!list.length || busy) return;
  note("Looking at your files…"); first ??= new Helper();
  try { await first.ready; } catch (e) { first = undefined; throw e; }
  const big = list.filter(f => f.size >= 64e6).map(f => `${f.name} is too big to be one of the games. Please choose the files of the three games themselves.`);
  for (const f of list) if (f.size < 64e6) kept.push([f.name, new Uint8Array(await f.arrayBuffer())]);
  const { which, wrong, keep, games: got } = await first.ask("have", { files: kept });
  Object.assign(games, got); kept.splice(0, Infinity, ...keep.map(i => kept[i]));
  for (const n of Object.keys(got)) { const row = document.querySelector(`[data-game=${NAMES[n]}]`); row.classList.add("found"); row.querySelector("small").textContent = `Found: ${which[NAMES[n]]} version`; }
  const missing = 3 - Object.keys(games).length; $("build").disabled = missing > 0;
  const next = !missing ? "All three games are here. You can build the disc now." : missing === 1 ? "One more to go." : missing === 2 ? "Two more to go." : "";
  note([...big, ...wrong, next].filter(Boolean).join("\n"), big.length + wrong.length > 0 && missing > 0);
}
$("files").onchange = e => { add(e.target.files); e.target.value = ""; };
addEventListener("dragover", e => { e.preventDefault(); $("drop").classList.add("over"); });
addEventListener("dragleave", e => { if (!e.relatedTarget) $("drop").classList.remove("over"); });
addEventListener("drop", e => { e.preventDefault(); $("drop").classList.remove("over"); add(e.dataTransfer.files); });
addEventListener("beforeunload", e => { if (busy) e.preventDefault(); });

// ---- the disc
async function bootPieces() {
  const out = {};
  await Promise.all(Object.entries(SUMS).map(async ([n, sum]) => {
    const r = await fetch(`${BLOBS}/${n}.bin`); if (!r.ok) throw Error("The boot header could not be loaded from GitHub. Please try again later.");
    const b = await r.arrayBuffer(), have = [...new Uint8Array(await crypto.subtle.digest("SHA-1", b))].map(x => x.toString(16).padStart(2, "0")).join("");
    if (have !== sum) throw Error("The boot header is not what was expected."); out[n + ".bin"] = new Uint8Array(b);
  }));
  return out;
}
const MEMORY = /memory|allocation|RangeError/i;
const expand = p => new RegExp("^" + p.replace(/\./g, "\\.").replace(/\?/g, ".") + "$");

async function makeFiles(progress, test) {
  const made = {}, todo = [...JOBS], total = JOBS.reduce((t, j) => t + j.weight, 0); let done = 0, failed; const doing = new Set(), finished = new Set();
  const blobs = await bootPieces(), memory = navigator.deviceMemory || 6, most = $("less").checked || memory < 4 ? 1 : memory < 6 ? 2 : memory < 8 ? 3 : 4;      // Firefox and Safari do not tell
  const many = Math.max(1, Math.min(most, navigator.hardwareConcurrency || 2));
  const makers = new Map(); for (const j of JOBS) for (const p of j.out.split(" ")) if (!j.replaces?.includes(p)) makers.set(p, j);
  const maker = f => makers.get(f) || [...makers].find(([p]) => expand(p).test(f))[1];
  const needs = new Map(JOBS.map(j => [j, new Set([...(j.after || []), ...(j.lengths || [])].map(maker))]));
  let wake = []; const changed = () => { wake.forEach(f => f()); wake = []; };
  const show = () => progress(done / total * .96, [...doing].map(j => j.name).join(", "));
  let lanes = many; const helpers = [];
  async function lane(helper) {                             // when memory runs out: its job goes back, and there is one at a time fewer. The last one gets two more tries
    for (let tries = 0; ; tries++) {
      helpers.push(helper);
      try { return await work(helper); } catch (e) {
        helper.worker.terminate(); console.warn(e); if (failed || !MEMORY.test(e.message) || lanes === 1 && tries > 1) throw e;
        if (lanes > 1) { lanes--; changed(); return; }
        helper = new Helper();
      }
    }
  }
  async function work(helper) {
    await helper.ready; await helper.ask("games", { games, blobs });
    while ((todo.length || doing.size) && !failed) {      // a job of another one may come back
      const i = todo.findIndex(j => [...needs.get(j)].every(n => finished.has(n))); if (i < 0) { await new Promise(f => wake.push(f)); continue; }
      const [j] = todo.splice(i, 1); doing.add(j); show();
      const files = Object.fromEntries((j.after || []).map(n => [n, made[n]])), sizes = j.lengths && Object.fromEntries(j.lengths.map(n => [n, made[n].size]));
      const { name, weight, after, lengths, replaces, ...args } = j;
      try { Object.assign(made, await helper.ask("job", { ...args, files, sizes, test })); } catch (e) { doing.delete(j); todo.unshift(j); changed(); e.message = `${name}: ${e.message}`; throw e; }
      doing.delete(j); finished.add(j); done += weight; show(); changed();
    }
  }
  const begin = [first, ...Array.from({ length: many - 1 }, () => new Helper())]; first = undefined;
  try { await Promise.all(begin.map(h => lane(h).catch(e => { failed ??= e; changed(); throw e; }))); } finally { helpers.forEach(h => h.worker.terminate()); }
  return made;
}

function makeDisc(made, name, progress) {
  return new Promise((yes, no) => {
    const w = new Worker(new URL("disc.js", here)); w.onerror = e => no(Error(e.message));
    w.onmessage = ({ data }) => { if (data.progress !== undefined) return progress(.96 + .04 * data.progress, "the disc"); w.terminate(); data.error ? no(Error(data.error)) : yes(data); };
    w.postMessage({ made, name });
  });
}

$("build").onclick = async () => {
  busy = true; $("build").hidden = $("lean").hidden = $("trial").hidden = true; $("working").hidden = false; $("ready").hidden = true; note(""); const began = Date.now(); first ??= new Helper(); let at = 0, text = "Getting ready";
  const show = () => { const s = Math.round((Date.now() - began) / 1000); $("bar").value = at; $("doing").textContent = `${Math.floor(at * 100)}% after ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}. ${text}`; };
  const clock = setInterval(show, 1000), progress = (a, t) => { at = a; if (t) text = `Making ${t}`; show(); }; show();
  const test = $("test").checked, name = test ? "Outrunners Link Test 2" : "Outrunners 1.3.1";
  try {
    const disc = await makeDisc(await makeFiles(progress, test), name, progress), link = (id, blob, name) => { $(id).href = URL.createObjectURL(blob); $(id).download = name; };
    link("zip", disc.zip, `${name}.zip`); link("bin", disc.bin, `${name}.bin`); link("cue", disc.cue, `${name}.cue`);
    $("cuename").textContent = $("cue").textContent = `${name}.cue`; $("bin").textContent = `${name}.bin`; $("tested").hidden = !test; $("ready").hidden = false; $("ready").scrollIntoView({ block: "nearest" });
  } catch (e) {
    console.error(e); $("build").hidden = $("lean").hidden = $("trial").hidden = false; const s = e.message;
    note((MEMORY.test(s) ? "Your browser ran out of memory. Close other tabs and programs, tick “Use less memory” and try again.\n" : "Sorry, the disc could not be built. You can try again, or report this on GitHub:\n") + (s.length > 700 ? s.slice(0, 200) + " … " + s.slice(-450) : s), true);
  } finally { clearInterval(clock); $("working").hidden = true; busy = false; }
};
