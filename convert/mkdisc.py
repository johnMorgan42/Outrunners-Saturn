#!/usr/bin/env python3
"""Make the boot header and disc image. usage: mkdisc.py 0.BIN BLOBS OUTDIR NAME PRODUCT FILES... TRACKn.RAW...
.RAW files (44.1 kHz stereo, 16-bit little-endian) become audio tracks after the data track.
BLOBS holds the boot-header pieces from libyaul (libyaul/ip/blobs)."""
import os, shutil, struct, subprocess, sys
import numpy as np
prog, blobs, out, name, product = sys.argv[1:6]
size = os.path.getsize(prog)
f = lambda s, n: s.encode().ljust(n)[:n]
ip = (f("SEGA SEGASATURN ", 16) + f("SEGA TP HOMEBREW", 16) + f(product, 10) + f("V0.001", 6) + f("20261224", 8)
      + f("CD-1/1", 8) + f("JTUBKAEL", 10) + f("", 6) + f("J", 16) + f("OUTRUNNERS TEST", 112) + bytes(16))
assert len(ip) == 0xE0
blob = b"".join(open(f"{blobs}/{n}.bin", "rb").read() for n in ("sys_sec", "sys_arej", "sys_aret", "sys_areu", "sys_aree", "sys_init"))
# last instruction block: fetch the load address from the header and jump there
code = struct.pack(">HHHHI", 0xD101, 0x6112, 0x412B, 0x0009, 0x060020F0)
pad = (-(0x100 + len(blob))) % 4
total = (0x100 + len(blob) + pad + len(code) + 256 + 0x7FF) & ~0x7FF
ip += struct.pack(">IIIIIIII", total, 0x06100000, 0, 0x06001000, 0x06004000, size, 0, 0)
ip += blob + bytes(pad) + code
ip = ip.ljust(0x8000, b"\0")
os.makedirs(f"{out}/cd", exist_ok=True)
open(f"{out}/cd/0.BIN", "wb").write(open(prog, "rb").read())
tracks = [f for f in sys.argv[6:] if f.endswith(".RAW")]
for extra in (f for f in sys.argv[6:] if f not in tracks): shutil.copy(extra, f"{out}/cd/")
open(f"{out}/ip.bin", "wb").write(ip)

def make_iso():
    subprocess.run(["xorriso", "-as", "mkisofs", "-quiet", "-iso-level", "1", "-sysid", "SEGA SEGASATURN", "-volid", "ORSTAGE",
                "-G", f"{out}/ip.bin", "-o", f"{out}/{name}.iso", f"{out}/cd"], check=True)


if tracks:                                          # where each piece starts and ends, for the program to read: songs in files, then tracks
    songs = sorted(os.path.basename(f) for f in sys.argv[6:] if os.path.basename(f).startswith("SONG"))
    open(f"{out}/cd/TRACKS.BIN", "wb").write(bytes(2048)); make_iso()
    iso = np.memmap(f"{out}/{name}.iso", "u1", "r"); at, table = 150 + len(iso) // 2048, struct.pack(">I", len(songs) + len(tracks))
    be = lambda k: int.from_bytes(bytes(iso[k:k + 4]), "big")
    root = bytes(iso[be(16 * 2048 + 162) * 2048:][:be(16 * 2048 + 170)])
    for f in songs:
        k = root.index(f.encode()) - 33; lba, size = struct.unpack_from(">I4xI", root, k + 6)
        table += struct.pack(">II", 150 + lba, 150 + lba + size // 2048)
    del iso
    for t in tracks:
        n = os.path.getsize(t) // 2352; table += struct.pack(">II", at + 150, at + 150 + n); at += 150 + n
    open(f"{out}/cd/TRACKS.BIN", "wb").write(table.ljust(2048, b"\0"))
make_iso()



def raw_sectors(iso):
    """2048-byte sectors to full 2352-byte ones: sync, address, data, checksum and error correction."""
    d = np.fromfile(iso, "u1").reshape(-1, 2048); n = len(d)
    s = np.zeros((n, 2352), "u1"); s[:, 1:11] = 255; s[:, 16:2064] = d
    f = np.arange(n) + 150; bcd = lambda v: v // 10 * 16 + v % 10
    s[:, 12] = bcd(f // 4500); s[:, 13] = bcd(f // 75 % 60); s[:, 14] = bcd(f % 75); s[:, 15] = 1
    t = np.arange(256, dtype="u4")
    for _ in range(8): t = (t >> 1) ^ np.where(t & 1, 0xD8018001, 0).astype("u4")
    e = np.zeros(n, "u4")
    for i in range(2064): e = (e >> 8) ^ t[(e ^ s[:, i]) & 255]
    for i in range(4): s[:, 2064 + i] = e >> 8 * i
    x = np.arange(256); fwd = (x << 1) ^ np.where(x & 128, 0x11D, 0); back = np.zeros(256, int); back[x ^ fwd] = x

    def ecc(major, minor, mult, inc, at):
        size = major * minor
        for j in range(major):
            k = (j >> 1) * mult + (j & 1); a = np.zeros(n, int); b = np.zeros(n, int)
            for _ in range(minor):
                v = s[:, 12 + k]; k += inc
                if k >= size: k -= size
                a ^= v; b ^= v; a = fwd[a]
            a = back[fwd[a] ^ b]; s[:, at + j] = a; s[:, at + major + j] = a ^ b
    ecc(86, 24, 2, 86, 2076); ecc(52, 43, 86, 88, 2248)
    return s


msf = lambda f: "%02d:%02d:%02d" % (f // 4500, f // 75 % 60, f % 75)
if not tracks:
    open(f"{out}/{name}.cue", "w").write(f'FILE "{name}.iso" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n')
else:
    s = raw_sectors(f"{out}/{name}.iso"); at = len(s)
    cue = f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n'
    with open(f"{out}/{name}.bin", "wb") as b:
        s.tofile(b)
        for i, t in enumerate(tracks):
            cue += f"  TRACK {i + 2:02d} AUDIO\n    INDEX 00 {msf(at)}\n    INDEX 01 {msf(at + 150)}\n"
            b.write(bytes(150 * 2352)); b.write(open(t, "rb").read()); at += 150 + os.path.getsize(t) // 2352
    open(f"{out}/{name}.cue", "w").write(cue)
    os.remove(f"{out}/{name}.iso")
print("header", total, "program", size, "tracks", 1 + len(tracks), "disc", os.path.getsize(f"{out}/{name}." + ("bin" if tracks else "iso")))
