#!/usr/bin/env python3
"""Builds the OutRunners disc for the Sega Saturn from your own copies of three games.

usage: python3 build.py orunners.zip "OutRunners.bin" "Virtua Racing Deluxe.bin" [--work DIR] [--out DIR] [--jobs N]

orunners.zip                 the arcade game, MAME's set "orunners", "orunnersu" or "orunnersj"
OutRunners.bin               the Mega Drive / Genesis version (extra songs and a jingle)
Virtua Racing Deluxe.bin     the 32X game (the Virtua Formula car)

The files are told apart by what is in them, so their order and names do not matter. The disc is written to OUT/Outrunners 1.5.1.bin and .cue. What was
made on the way stays in WORK: if the build is stopped, the same command goes on where it was. See README.md for the programs it needs."""
import argparse, glob, hashlib, os, shutil, subprocess, sys, time, urllib.request
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

HERE = os.path.dirname(os.path.abspath(__file__)); C, T = f"{HERE}/convert", f"{HERE}/tools"
NAME, PRODUCT = "Outrunners 1.5.1", "T-00001G"
sys.path[:0] = [f"{HERE}/record", T]
import games

# pieces of the boot header, which every Saturn disc needs
BLOBS = "https://raw.githubusercontent.com/yaul-org/libyaul/e509124d99ac36bda2ea4149b817cecd19068277/libyaul/ip/blobs"
BLOB_SUMS = {"sys_sec": "316019692b31281100ff78848f43115768dc42b7", "sys_arej": "7623666efbf7d361b4fabde9814259551f10a768",
             "sys_aret": "1b36e8adb032618c608491904d4d1ec903125e80", "sys_areu": "34a2b70e4dd7e5616f24ae8ef0fd70227c8b28c1",
             "sys_aree": "f0a0951a32c83b0d9f2e7a5ae96c3bf97de637a7", "sys_init": "385768e091339f55e120dff5f79e545d67b77321"}


def stop(text): sys.exit(f"\n{text}")


def find_games(paths, work):
    """{arcade, mega, racing: path; set: the arcade game as it was}"""
    files = []
    for path in paths:
        if not os.path.isfile(path): stop(f"There is no file {path}")
        with open(path, "rb") as f: files.append((os.path.basename(path), f.read()))
    found, which, wrong = games.find(files, work); missing = [t for k, t in games.TITLES.items() if k not in found]
    if missing: stop("\n".join([*wrong, "Still needed: " + "; ".join(missing) + ".", "The README lists the versions that work."]))
    print("  " + ", ".join(f"{games.TITLES[k].split(' (')[0]}: {v}" for k, v in which.items())); return found


def find_programs():
    need = {"xorriso": "xorriso", "ffmpeg": "ffmpeg", "git": "git", "make": "make", "gcc": "gcc"}
    missing = [p for p in need if not shutil.which(p)]
    if not any(shutil.which(f"{p}-gcc") for p in ("sh-elf", "sh2eb-elf")): missing.append("sh-elf-gcc")
    if missing: stop("These programs are missing: " + ", ".join(missing) + ". The README says how to install them.")
    import record
    record.mame()


def find_blobs(work):
    os.makedirs(f"{work}/blobs", exist_ok=True)
    for name, sha in BLOB_SUMS.items():
        path = f"{work}/blobs/{name}.bin"
        if os.path.exists(path) and hashlib.sha1(open(path, "rb").read()).hexdigest() == sha: continue
        try: b = urllib.request.urlopen(f"{BLOBS}/{name}.bin", timeout=60).read()
        except OSError as e: stop(f"The boot header could not be fetched from {BLOBS}: {e}")
        if hashlib.sha1(b).hexdigest() != sha: stop(f"{name}.bin of the boot header is not what was expected")
        with open(path, "wb") as f: f.write(b)


def steps(g, w):
    """{name: (steps that come first, command)}. A command is a list of arguments, or several of them"""
    A, M, V = g["arcade"], g["mega"], g["racing"]; ref, gen, rec, eight = f"{w}/ref", f"{w}/gen", f"{w}/rec", f"{w}/eight"
    py = lambda name, *a: [sys.executable, f"{C}/{name}.py", *map(str, a)]
    s = {"ref": ([], [sys.executable, f"{T}/make_ref.py", A, ref])}
    s["cars"] = ["ref"], py("convert_car", A, T, gen)
    s["party"] = ["cars"], py("convert_party", A, T, gen)
    for n in ("title", "demo", "idle"): s[n] = ["ref"], py(f"convert_{n}", A, T, gen, ref)
    for n in ("hud", "ticker", "number", "lap", "arrow", "board"): s[n] = ["ref"], py(f"convert_{n}", A, T, ref, gen)
    s["sign"] = [], py("convert_sign", A, T, gen)
    s["pose"] = ["ref"], py("convert_pose", A, T, ref, gen)
    s["ring"] = ["ref"], py("convert_ring", A, T, ref, gen, V)
    for n in ("map", "close"): s[n] = ["ref"], py(f"convert_{n}", A, T, gen, ref, V)
    s["crew"] = ["ref"], py("crew", V, f"{ref}/menu/name8.npz")
    s["name"] = ["crew"], py("convert_name", A, T, gen, ref)
    s["loading"] = ["idle"], py("convert_load", gen)
    for k in range(31): s[f"stage {k}"] = ["cars", "ref"], py("convert", A, T, ref, gen, k)
    s["split screen"] = ["cars", *(f"stage {k}" for k in range(31))], py("convert_two", A, T, gen)
    s["finish"] = ["split screen", "party"], py("convert_show", A, T, gen)
    # the ninth car. small.py adds to files of the others, so those are kept as they were
    keep = lambda *files: [sys.executable, "-c", "import os, shutil, sys\nfor f in sys.argv[3:]:\n    a, b = f'{sys.argv[1]}/{f}', f'{sys.argv[2]}/{f}'\n"
                           "    if os.path.exists(b): shutil.copy(b, a)\n    else: shutil.copy(a, b + '.part'); os.replace(b + '.part', b)", gen, eight, *files]
    s["ninth car"] = ["ref", "cars"], py("convert_formula", A, T, gen, V)
    s["ninth portrait"] = ["idle"], py("portrait", V, gen)
    s["ninth, small"] = ["ninth portrait", "loading", "lap"], [keep("IDLE.BIN", "lap.bin", *(f"LOAD{k}.BIN" for k in range(8))), py("small", V, gen)]
    # sound
    s["effects"] = [], py("convert_sound", rec, gen)
    s["voices"] = [], [py("convert_voices", rec, gen), py("convert_voices", rec, gen, "cars")]
    s["songs"] = [], [py("convert_music", rec, gen), py("convert_songs", gen)]
    s["radio"] = [], [py("convert_radio", rec, gen), py("convert_radio", rec, gen, "times")]
    s["mega songs"] = [], py("convert_mega", f"{rec}/mega", gen)
    s["menu tunes"] = [], py("convert_tunes", rec, gen)
    s["ninth engine"] = ["effects"], py("engine", gen)
    s["jingle"] = ["voices"], [keep("SAYB.BIN"), py("jingle", f"{rec}/mega/jingle.wav", gen)]
    return s


def convert(g, w, jobs):
    """Runs every step whose files are not there yet, several at a time"""
    h = hashlib.sha1()
    for f in sorted(p for d in ("convert", "tools", "data") for p in glob.glob(f"{HERE}/{d}/*.*")): h.update(open(f, "rb").read())
    stamp = f"{w}/made/{h.hexdigest()[:12]}"                 # other converters: all of it once more
    if not os.path.isdir(stamp):
        for d in ("made", "gen", "eight"): shutil.rmtree(f"{w}/{d}", ignore_errors=True)
    for d in (stamp, f"{w}/gen", f"{w}/eight", f"{w}/log"): os.makedirs(d, exist_ok=True)
    todo = steps(g, w); total = len(todo); env = os.environ | {"VIRTUA_RACING": g["racing"], "PYTHONPATH": T, "PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    done = {n for n in todo if os.path.exists(f"{stamp}/{n}")}; busy = {}; failed = None

    def run(name):
        cmds = todo[name][1]; cmds = cmds if isinstance(cmds[0], list) else [cmds]
        with open(f"{w}/log/{name}.txt", "w") as log:
            for c in cmds: subprocess.run(c, check=True, env=env, cwd=w, stdout=log, stderr=log)
        open(f"{stamp}/{name}", "w").close()

    with ThreadPoolExecutor(jobs) as ex:
        while len(done) < total and not failed or busy:
            if not failed:
                for n, (first, _) in todo.items():
                    if n not in done and n not in busy.values() and done.issuperset(first): busy[ex.submit(run, n)] = n
            for f in wait(busy, return_when=FIRST_COMPLETED).done:
                n = busy.pop(f)
                if f.cancelled(): continue
                if f.exception():
                    failed = failed or n
                    for other in busy: other.cancel()
                else: done.add(n); print(f"  {n} ({len(done)} of {total})", flush=True)
    if failed: stop(f"The step \"{failed}\" went wrong:\n" + open(f"{w}/log/{failed}.txt").read()[-2500:])


def compile_program(w, *flags):
    gcc = next(p for p in ("sh-elf", "sh2eb-elf") if shutil.which(f"{p}-gcc")); s = f"{HERE}/src"; b = f"{w}/build"; os.makedirs(b, exist_ok=True)
    subprocess.run([f"{gcc}-gcc", "-m2", "-O2", "-Wall", "-ffreestanding", "-fno-tree-loop-distribute-patterns", "-nostdlib", "-I.", *flags, "-T", f"{s}/saturn.ld", "-o", f"{b}/stage.elf",
                    *(f"{s}/{f}" for f in ("crt0.s", "main.c", "cd.c", "sound.c", "best.c", "cable.c")), "-lgcc"], check=True, cwd=w)
    subprocess.run([f"{gcc}-objcopy", "-O", "binary", "-R", ".high", f"{b}/stage.elf", f"{b}/0.BIN"], check=True)
    subprocess.run([f"{gcc}-objcopy", "-O", "binary", "-j", ".high", f"{b}/stage.elf", f"{b}/1.BIN"], check=True)


FILES = "CAR? HILL? HALF? MATE? PARTY? THROW? DUO? SHOW? PAIR?? MENU BOARD POSE DEMO IDLE NAME LOAD? PORT? COURSE? TITLE TITLE2 RING CLOSE? HUD WORDS ENG? SAY? SAYC? SOUND STAGE??".split()


def make_disc(w, out):
    b = f"{w}/build"; shutil.rmtree(f"{b}/cd", ignore_errors=True); os.makedirs(out, exist_ok=True)
    files = [f"{b}/1.BIN", *(f for p in [*(f"{n}.BIN" for n in FILES), "SONG??.PCM", "STAGE??.TEX"] for f in sorted(glob.glob(f"{w}/gen/{p}"))),
             *(f"{w}/gen/TRACK{n}.RAW" for n in (13, 14, 15))]
    subprocess.run([sys.executable, f"{C}/mkdisc.py", f"{b}/0.BIN", f"{w}/blobs", b, NAME, PRODUCT, *files], check=True)
    for e in ("bin", "cue"): shutil.move(f"{b}/{NAME}.{e}", f"{out}/{NAME}.{e}")
    if os.path.exists(f"{b}/{NAME}.iso"): os.remove(f"{b}/{NAME}.iso")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("games", nargs="+"); p.add_argument("--work", default="work"); p.add_argument("--out", default="disc"); p.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    p.add_argument("--counts", action="store_true", help="the pause screen also says how many pictures were late, for tests")
    a = p.parse_args(); w, out = os.path.abspath(a.work), os.path.abspath(a.out); os.makedirs(w, exist_ok=True); began = time.time()
    say = lambda text: print(f"[{int(time.time() - began) // 60:3d} min] {text}", flush=True)
    say("Looking at your games"); find_programs(); g = find_games(a.games, w); find_blobs(w)
    import record, record_mega
    try:
        say("Recording the arcade game's music, voices and effects. This is by far the longest part"); record.main(g["set"], f"{w}/rec", a.jobs)
        say("Recording the Mega Drive songs"); record_mega.main(g["mega"], f"{w}/rec/mega", f"{w}/mega", a.jobs)
    except RuntimeError as e: stop(str(e))
    say("Converting pictures, roads and sound"); convert(g, w, a.jobs)
    say("Building the program and the disc"); compile_program(w, *["-DCOUNTS"] * a.counts); make_disc(w, out)
    say(f"Done: {out}/{NAME}.cue")


if __name__ == "__main__": main()
