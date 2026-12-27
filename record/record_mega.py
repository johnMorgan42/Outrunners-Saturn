#!/usr/bin/env python3
"""Record nine songs and the jingle of the Mega Drive OutRunners from its sound test. usage: record_mega.py OutRunners.bin RECDIR WORKDIR [JOBS]
Needs git, make and gcc: it fetches and builds the emulator core Genesis Plus GX, which mega.c then drives without a window.
Writes NN.wav for convert_mega.py, NN counting the sound test's list from 00 SPEED KING, and jingle.wav for jingle.py."""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CORE, VERSION = "https://github.com/libretro/Genesis-Plus-GX", "5d0164bc3f6795c84bc1f0035554743d14604acc"
SONGS, SECONDS = (10, 31, 33, 34, 35, 37, 38, 39, 40), 360
EFFECT, ONSET, LENGTH = 7, 3118, 41895                      # the jingle in the list S.E.; its silence before and its whole length, in samples
# to the options, unlock the hidden songs (0xFF807E), SOUND, up to the line BGM
MENU = ["run 2400", "run 5 S", "run 85", "run 5 S", "run 85", "run 5 D", "run 20", "run 5 D", "run 20", "run 5 C", "run 150", "poke8 807e 1", "poke8 807f 1",
        "run 5 D", "run 25", "run 5 D", "run 25", "run 5 C", "run 150", "run 5 D", "run 30", "save bgm"]


def run(*cmd, **more):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", **more)
    if r.returncode: raise RuntimeError(f"{' '.join(cmd)}\n{r.stdout[-3000:]}")


def player(work):
    fe, core = f"{work}/mega", f"{work}/gpgx"
    if not os.path.exists(f"{core}/genesis_plus_gx_libretro.so"):
        os.makedirs(core, exist_ok=True); run("git", "init", "-q", core)
        run("git", "-C", core, "fetch", "-q", "--depth", "1", CORE, VERSION); run("git", "-C", core, "checkout", "-q", "--force", "FETCH_HEAD")
        run("make", "-C", core, "-f", "Makefile.libretro", f"-j{os.cpu_count() or 2}")
    run("gcc", "-O2", f"-I{core}/libretro/libretro-common/include", f"{HERE}/mega.c", "-o", fe, f"{core}/genesis_plus_gx_libretro.so", f"-Wl,-rpath,{core}")
    return fe


def cut_jingle(source, target):
    """So long, and beginning so late, that it fits the converter"""
    with wave.open(source) as w: head = w.getparams(); x = np.frombuffer(w.readframes(-1), "<i2").reshape(-1, 2)
    at = int(np.argmax(np.abs(x.astype(int)).max(1) > 200)); x = np.pad(x, ((ONSET, LENGTH), (0, 0)))[at:at + LENGTH]
    with wave.open(target, "wb") as w: w.setparams(head); w.writeframes(x.tobytes())


def main(rom, out, work, jobs):
    os.makedirs(out, exist_ok=True); os.makedirs(work, exist_ok=True); rom, out, work = map(os.path.abspath, (rom, out, work))
    names = [n for n in [*(f"{i:02d}" for i in SONGS), "jingle"] if not os.path.exists(f"{out}/{n}.wav")]
    if not names: return
    fe = player(work); env = os.environ | {"genesis_plus_gx_ym2612": "mame (enhanced ym3438)"}

    def play(name, lines):
        open(f"{work}/{name}.txt", "w").write("\n".join(lines) + "\n"); run(fe, rom, f"{name}.txt", cwd=work, env=env)

    def record(name):
        part = f"{name}.part"; right = ["run 5 R", "run 10"]
        if name != "jingle": play(name, ["load bgm", *right * int(name), "run 40", f"wav {part}", "run 5 C", f"run {SECONDS * 60}", "endwav"])
        else:
            play(name, ["load bgm", "run 5 D", "run 30", *right * EFFECT, "run 40", f"wav {part}", "run 5 C", "run 100", "endwav"])
            cut_jingle(f"{work}/{part}", f"{work}/{part}")
        os.replace(f"{work}/{part}", f"{out}/{name}.wav"); return name

    play("menu", MENU)
    with ThreadPoolExecutor(jobs) as ex:
        for k, n in enumerate(ex.map(record, names), 1): print(f"  recorded {n} ({k} of {len(names)})", flush=True)


if __name__ == "__main__": main(*sys.argv[1:4], int(sys.argv[4]) if sys.argv[4:] else os.cpu_count() or 2)
