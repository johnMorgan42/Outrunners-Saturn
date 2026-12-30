"""Runs the converters inside the web page (Pyodide), one after the other, as if each were a program of its own."""
import contextlib, glob, io, json, os, runpy, struct, subprocess, sys, traceback, types
import concurrent.futures

ROOT = "/repo"; T, C, W = f"{ROOT}/tools", f"{ROOT}/convert", "/work"; REF, GEN, REC = f"{W}/ref", f"{W}/gen", f"{W}/rec"
A, M, V = f"{W}/orunners.zip", f"{W}/mega.bin", f"{W}/racing.bin"
sys.path[:0] = [ROOT, C, T, f"{ROOT}/record"]
os.environ["VIRTUA_RACING"] = V


class Inline:                                               # there are no processes here: one after the other
    def __init__(self, *_): pass
    def __enter__(self): return self
    def __exit__(self, *_): pass
    map = staticmethod(map)


concurrent.futures.ProcessPoolExecutor = Inline


def call(cmd, env=None, **_):
    """In place of subprocess.run([python, SCRIPT, ...])"""
    before, argv, out = dict(os.environ), sys.argv, io.StringIO(); code, err = 0, ""; os.environ.update(env or {})
    ours = {n: m for n, m in sys.modules.items() if (getattr(m, "__file__", None) or "").startswith(ROOT)}
    for n in ours: del sys.modules[n]                       # they read sys.argv when they are loaded
    try:
        with contextlib.redirect_stdout(out): sys.argv = list(cmd[1:]); runpy.run_path(cmd[1], run_name="__main__")
    except SystemExit as e: code = e.code or 0
    except BaseException: code, err = 1, traceback.format_exc()
    finally:
        sys.argv = argv; os.environ.clear(); os.environ.update(before)
        for n in [n for n, m in sys.modules.items() if (getattr(m, "__file__", None) or "").startswith(ROOT)]: del sys.modules[n]
    return types.SimpleNamespace(returncode=code, stdout=out.getvalue(), stderr=err)


subprocess.run = call


def version(test):
    """What the converters make: the files of Outrunners 1.3.1, or those of the experimental link play test"""
    os.environ.pop("OUTRUNNERS_131", 0) if test else os.environ.update(OUTRUNNERS_131="1")


def run(line):
    """SCRIPT ARGUMENTS, with A M V for the games, T REF GEN REC for the folders and _ for a space"""
    name, *args = line.split(); names = {"A": A, "M": M, "V": V, "T": T, "REF": REF, "GEN": GEN, "REC": REC}
    r = call([sys.executable, f"{T if name == 'make_ref' else C}/{name}.py", *(names.get(a, a.replace("REF/", REF + "/").replace("REC/", REC + "/")) for a in args)])
    if r.returncode: raise RuntimeError(f"{line}\n{r.stdout[-600:]}\n{r.stderr[-2500:]}")
    return r.stdout


def have(paths):
    """Which of the games are among the files, which version of them, what is wrong with the others, and which files are parts of a game that is not complete yet"""
    import games
    files = [(os.path.basename(p), open(p, "rb").read()) for p in paths]; found, which, wrong = games.find(files, W)
    keep = [k for k, (n, b) in enumerate(files) if games.is_part(n, b, found)]
    return json.dumps({"which": which, "wrong": wrong, "keep": keep})


def sound(name):
    """What to record: codes, fields between them, way, engine, both sides in one; and the log that the converters read"""
    import record
    script, codes, gap, *more = record.JOBS[name]; way = ("codes", "jingle", "engine").index(script); log = ""
    for i, c in enumerate(codes.split()):
        at = 15 + i * 2.5 if way == 2 else 15 + ((i // 2 + i % 2) * gap - i % 2 * 60) / 60
        log += f"{round(at * 60)} {at:.3f} {c if way == 2 else c.lower()} idx 0\n"
    os.makedirs(REC, exist_ok=True); open(f"{REC}/{name}.log", "w").write(log)
    return json.dumps([codes, gap, way, int(more[0]["ENGINE"]) if more else 5, int(name in ("M0F", "M0A", "M0B"))])


def board():
    """The two chips' ROMs of the sound board: the program, the samples"""
    import zipfile
    with zipfile.ZipFile(A) as z: open(f"{W}/program.rom", "wb").write(z.read("epr-15550.ic31")); open(f"{W}/samples.rom", "wb").write(z.read("mpr-15551.ic1") + z.read("mpr-15552.ic2"))


def mega_script(name):
    import record_mega as R
    right = ["run 5 R", "run 10"]
    if name == "jingle": more = ["run 5 D", "run 30", *right * R.EFFECT, "run 40", "wav out.wav", "run 5 C", "run 100", "endwav"]
    else: more = [*right * int(name), "run 40", "wav out.wav", "run 5 C", f"run {R.SECONDS * 60}", "endwav"]
    return "\n".join(R.MENU[:-1] + more) + "\n"


def mega_done(name):
    import record_mega as R
    os.makedirs(f"{REC}/mega", exist_ok=True)
    if name == "jingle": R.cut_jingle("/out.wav", f"{REC}/mega/jingle.wav")
    else: os.replace("/out.wav", f"{REC}/mega/{name}.wav")


def remarks(sizes):
    """convert_radio times, which only wants to know how long the songs are"""
    real = os.path.getsize; table = json.loads(sizes)
    os.path.getsize = lambda p: table.get(os.path.basename(p)) or real(p)
    try: run("convert_radio REC GEN times")
    finally: os.path.getsize = real


def program(folder="/program"):
    """0.BIN and 1.BIN: the port's own program, compiled beforehand, with what it holds from the games put in; and the boot header"""
    import build
    from boot import boot_header
    where = json.load(open(f"{folder}/places.json")); os.makedirs(GEN, exist_ok=True)
    for name, places in where.items():
        b = bytearray(open(f"{folder}/{name}", "rb").read())
        for piece, (at, size) in places.items():
            d = open(f"{GEN}/{piece}.bin", "rb").read()
            if piece == "say83" and len(d) > size:          # one line, recorded a few samples longer
                count, at0, n, level = struct.unpack(">4I", d[:16]); d = struct.pack(">4I", count, at0, 2 * (size - at0) & ~7, level) + d[16:size]
            if piece == "say83": d = d.ljust(size, b"\0")
            assert len(d) == size, (piece, len(d), size); b[at:at + size] = d
        open(f"{GEN}/{name}", "wb").write(b)
    open(f"{GEN}/IP", "wb").write(boot_header(os.path.getsize(f"{GEN}/0.BIN"), "/blobs", build.PRODUCT))


def collect(patterns): return sorted(os.path.basename(f) for p in patterns.split() for f in glob.glob(f"{GEN}/{p}"))


def clear():
    for d in (GEN, REC, f"{REC}/mega"):
        for f in glob.glob(f"{d}/*"):
            if os.path.isfile(f): os.remove(f)
    os.makedirs(GEN, exist_ok=True); os.makedirs(REC, exist_ok=True)
