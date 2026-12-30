#!/usr/bin/env python3
"""Record the arcade game's sounds, voices and music from the ROMs, by playing its own sound codes in MAME.
usage: record.py orunners.zip (or orunnersu.zip, orunnersj.zip) RECDIR [JOBS]        (about 3 hours of sound, recorded some three times faster than it plays, JOBS at a time)
Writes NAME.wav and NAME.log (when each code was played) for convert_sound, convert_voices, convert_radio and convert_tunes. What is already
there is not recorded again."""
import os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
stops = lambda codes: " ".join(f"{c} 1F" for c in codes.split())           # each code, then the one for silence
REVS = "10=08,12=20 12=20 10=20,12=20 12=20 10=40,12=20 12=20 10=50,12=20 12=20 10=60,12=20 12=20 10=80,12=20 12=20 10=A0,12=20 12=20 " \
       "10=B0,12=20 12=20 10=C0,12=20 12=20 10=E0,12=20 12=20 10=F8,12=20 12=20 10=FF,12=20 12=20"

# name: script, codes, fields from one code to the next, other settings
JOBS = {
    # the car selection, the line-up and the map
    "M0F": ("codes", "0F 1F", 18000), "M0B": ("codes", "0B 1F", 9000), "M0A": ("codes", "0A 1F", 6000),
    # from the goal to the end of the name entry: DREAM FLYING
    "M10": ("codes", "10 1F", 10800),
    # the Mega Radio Station: five minutes each, to find where a song comes round, and its jingle
    **{f"M{c}": ("codes", f"{c} 1F", 18000) for c in "E1 E2 E3 E4 E5 E6 E7 E8 E9 EA EC ED EF F0 F1 F2 F3 F4".split()},
    "MEE": ("jingle", "E0 EE", 420),
    # the arcade's eleven songs
    **{f"M{c}": ("codes", f"{c} 1F", 18000) for c in "01 02 03 04 05 06 07 08 0D 0E 12".split()},
    # the seven engines, then the tyres
    **{f"eng{e}": ("engine", REVS, 1, {"ENGINE": str(e)}) for e in range(7)},
    "eng": ("engine", "10=30,12=20 12=20 10=50 12=20 10=B0 12=20 10=0,18=1 18=1 18=0 18=3 18=3 18=0 18=2 18=2 18=0", 1),
    # effects; fx3 and fx4: the finish scenes, South America and Kenya. fx5: three of the finish scenes use the samples of the music there, which is 10
    "fx": ("codes", stops("3D 3E 90 24 53 3F 31 32 33 26 34 27 54 55 56 57 58 59 5A 2D 21 2E 4F"), 330),
    "fx2": ("codes", stops("52 35 36 37 39 2C 2D"), 330), "fx3": ("codes", stops("44 3C 45 2E 59 5A 48 53 33"), 330), "fx4": ("codes", stops("51 23"), 330),
    "fx5": ("codes", stops("10 44 45 48"), 330),
    # the announcer and the radio presenter. Their codes use the samples of the music loaded last: the welcome needs 0F, the presenter a radio song
    "v1": ("codes", stops("60 61 62 63 64 65 66 67 4E 21 0F 3D 40 41 42 43 58 5E 5F 72 B0 B1"), 360),
    "v2": ("codes", stops("90 91 92 93 94 95 96 97 74 75 76 77 78 79 7A 7B"), 360),
    "v3": ("codes", stops("98 99 9A 9B 9C 9D 9E 9F A0 A1 A2 A3 A4 A5 A6 A7"), 360),
    "v4": ("codes", stops("A8 A9 AA AB AC AD AE AF 82 83 86 88 8A 8B 8C 8D E0 EE"), 420),
    "v5": ("codes", stops("B1 B0 82 8B E0 EE"), 900),
    "w1": ("codes", stops("0F B1"), 840), "w2": ("codes", stops("E1 82 8B 8D 83"), 540),
    "w3": ("codes", stops("E1 A0 A1 A2 A3 A4 A5 A6 A7"), 480), "w4": ("codes", stops("E1 A8 A9 AA AB AC AD AE AF"), 480),
}


# how much further back the sound code of the main program is in each of MAME's sets
BACK = {"orunners": 0, "orunnersu": 260, "orunnersj": 620}


def mame():
    exe = os.environ.get("MAME") or shutil.which("mame") or shutil.which("mame", path="/usr/games:/opt/homebrew/bin:/usr/local/bin")
    if not exe: sys.exit("MAME was not found. Install it, or put its path in the environment variable MAME.")
    return exe


def record(exe, game, roms, out, name):
    script, codes, gap, *more = JOBS[name]
    with tempfile.TemporaryDirectory() as d:                                # a folder of its own: default volumes, no saved state
        env = os.environ | {"CODES": codes, "GAP": str(gap), "BACK": str(BACK[game]), "SDL_AUDIODRIVER": "dummy", "SDL_VIDEODRIVER": "dummy"} | (more[0] if more else {})
        r = subprocess.run([exe, game, "-rompath", roms, "-video", "none", "-nothrottle", "-skip_gameinfo", "-samplerate", "44100",
                            "-wavwrite", f"{d}/a.wav", "-autoboot_script", f"{HERE}/{script}.lua", "-autoboot_delay", "0",
                            "-cfg_directory", d, "-nvram_directory", d], cwd=d, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode or " idx " not in r.stdout: raise RuntimeError(f"MAME could not record {name}:\n{r.stdout[-2000:]}")
        open(f"{out}/{name}.log", "w").write(r.stdout); shutil.copy(f"{d}/a.wav", f"{out}/{name}.part"); os.replace(f"{out}/{name}.part", f"{out}/{name}.wav")
    return name


def main(rom, out, jobs):
    os.makedirs(out, exist_ok=True); out = os.path.abspath(out); exe = mame()
    todo = [n for n in JOBS if not os.path.exists(f"{out}/{n}.wav")]
    if not todo: return
    with tempfile.TemporaryDirectory() as roms, ThreadPoolExecutor(jobs) as ex:
        game = os.path.basename(rom)[:-4]; shutil.copy(rom, f"{roms}/{game}.zip")
        futures = [ex.submit(record, exe, game, roms, out, n) for n in todo]
        try:
            for k, f in enumerate(as_completed(futures), 1): print(f"  recorded {f.result()} ({k} of {len(todo)})", flush=True)
        except BaseException:
            ex.shutdown(cancel_futures=True); raise


if __name__ == "__main__": main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if sys.argv[3:] else os.cpu_count() or 2)
