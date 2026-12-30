#!/usr/bin/env python3
"""Builds what the web page has ready-made: web/lib and web/program. Only needed after changes to src/, web/src/ or record/mega.c.
usage: python3 web/src/build.py [program | test | arcade | mega]        needs sh-elf-gcc, or emscripten (tried with 3.1.6), and for mega also git and make
test: the program of the page's experimental link play test, in web/program/link-test. web/program itself is still Outrunners 1.3.1 (commit ef08084)"""
import glob, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); WEB = os.path.dirname(HERE); ROOT = os.path.dirname(WEB); LIB = f"{WEB}/lib"
sys.path[:0] = [ROOT, f"{ROOT}/record"]
run = lambda *c, **k: subprocess.run(c, check=True, **k)
what = sys.argv[1:] or ["program", "arcade", "mega"]
EM = ["-s", "MODULARIZE=1", "-s", "ALLOW_MEMORY_GROWTH=1", "-s", "ENVIRONMENT=web,worker,node"]

for kind in [k for k in ("program", "test") if k in what]:                                       # the port's own program, with zeros where pieces of the games go (src/crt0.s)
    import build; to, flags = {"program": (f"{WEB}/program", []), "test": (f"{WEB}/program/link-test", ["-DLINK_TEST"])}[kind]
    SIZES = {"0.BIN": {"sin": 10240, "sign": 3264, "flag": 1888, "remarks": 576, "say83": 6968}, "1.BIN": {"ticker": 2892, "number": 5720, "arrow": 1536, "lap": 2960}}
    SYMBOL = {"remarks": "remark_times"}
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(f"{d}/gen"); os.makedirs(to, exist_ok=True)
        for pieces in SIZES.values():
            for n, size in pieces.items(): open(f"{d}/gen/{n}.bin", "wb").write(bytes(size))
        build.compile_program(d, *flags); nm = next(f"{p}-nm" for p in ("sh-elf", "sh2eb-elf") if shutil.which(f"{p}-nm"))
        at = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run([nm, f"{d}/build/stage.elf"], check=True, capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3}
        base = {"0.BIN": 0x06004000, "1.BIN": 0x060DF000}
        json.dump({f: {n: [at["_" + SYMBOL.get(n, n + "_data")] - base[f], size] for n, size in p.items()} for f, p in SIZES.items()}, open(f"{to}/places.json", "w"), indent=1)
        for f in SIZES: shutil.copyfile(f"{d}/build/{f}", f"{to}/{f}")

if "arcade" in what:                                        # the arcade's sound board
    os.makedirs(LIB, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        run("emcc", "-O3", "-c", f"{HERE}/z80.c", "-o", f"{d}/z80.o")
        run("em++", "-O3", "-std=c++17", f"-I{HERE}/gew", f"-I{HERE}", "-include", "cstring", *(f"{HERE}/{f}" for f in ("arcade.cpp", "gew/gew.cpp", "gew/multipcm.cpp", "ymfm/ymfm_opn.cpp", "ymfm/ymfm_adpcm.cpp", "ymfm/ymfm_ssg.cpp")),
            f"{d}/z80.o", "-o", f"{LIB}/arcade.js", *EM, "-s", "EXPORT_NAME=Arcade", "-s", "EXPORTED_FUNCTIONS=_record,_malloc,_free", "-s", "EXPORTED_RUNTIME_METHODS=stringToUTF8,lengthBytesUTF8")

if "mega" in what:                                          # Genesis Plus GX with record/mega.c
    from record_mega import CORE, VERSION
    LEFT_OUT = "compat/compat_posix_string compat/compat_snprintf compat/compat_strcasestr compat/compat_strl encodings/encoding_utf file/file_path file/retro_dirent lists/dir_list " \
               "lists/string_list memmap/memalign streams/file_stream streams/file_stream_transforms string/stdstring vfs/vfs_implementation".split()
    os.makedirs(LIB, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        run("git", "init", "-q", d); run("git", "-C", d, "fetch", "-q", "--depth", "1", CORE, VERSION); run("git", "-C", d, "checkout", "-q", "FETCH_HEAD")
        run("emmake", "make", "-C", d, "-f", "Makefile.libretro", "platform=emscripten", f"-j{os.cpu_count()}", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.copy(f"{d}/genesis_plus_gx_libretro_emscripten.bc", f"{d}/core.a"); common = f"{d}/libretro/libretro-common"
        for i, f in enumerate(LEFT_OUT): run("emcc", "-O2", f"-I{common}/include", "-c", f"{common}/{f}.c", "-o", f"{d}/left{i}.o")
        run("emcc", "-O3", "-Dmain=play", f"-I{common}/include", f"{ROOT}/record/mega.c", f"{HERE}/go.c", *glob.glob(f"{d}/left*.o"), f"{d}/core.a", "-lstdc++", "-o", f"{LIB}/mega.js",
            "--no-entry", *EM, "-s", "INITIAL_MEMORY=67108864", "-s", "EXPORT_NAME=Mega", "-s", "EXPORTED_FUNCTIONS=_go", "-s", "EXPORTED_RUNTIME_METHODS=FS,ENV", "-s", "FORCE_FILESYSTEM=1")
        shutil.copy(f"{d}/LICENSE.txt", f"{LIB}/mega-LICENSE.txt")
