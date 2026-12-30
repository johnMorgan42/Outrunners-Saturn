#!/usr/bin/env python3
"""The files of Virtua Formula, the ninth car. usage: convert_formula.py orunners.zip TOOLSDIR GENDIR "Virtua Racing Deluxe.bin"
Writes CAR8.BIN, PARTY8.BIN, THROW8.BIN and DUO8.BIN in GENDIR, and CAR9.BIN: how it looks to the other player in link play. SHOW8.BIN: P.scene is replaced, so convert_show.show(ninth.KIND) does it, see below."""
import glob, os, struct, sys
cartridge = sys.argv.pop()
import convert_car as C, convert_party as P, ninth, pit
car, pose, picture_of = ninth.install(C, cartridge)
pit.install(C, P, cartridge, car, pose, picture_of)
import convert_two as T
import convert_show as S

def seen(kind):
    """A car file with nothing but its three pictures as a rival, made as in convert_car.convert(): straight, turning, turning hard"""
    tex, info, views = bytearray(), b"", b""
    for turn, view in enumerate((4, 2, 0)):
        f = C.frames(C.rom.u16(0x926C + 2 * kind))[view]; assert not f[1]
        p, pal, lit = C.reduce_lit(*(C.with_crew(kind, f[0], C.pixels(f[0], C.palette_word(kind, look))) for look in (0, 2)))
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(C.be16(pal + lit)); info += struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0])
        views += struct.pack(">BBbb", turn, 0, f[2], f[3]); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    return struct.pack(">12I", len(tex), 48, 0, 0, 0, 0, 0, 0, 84, 0, 0, 96) + info + views + bytes(tex)

if __name__ == "__main__":
    K = ninth.KIND
    C.convert(K, rivals=list(range(7)))
    P.party(K); P.throw(K); T.car(K); S.show(K)
    for f in glob.glob(f"{sys.argv[3]}/*{K}.BIN"): os.replace(f, f.replace(str(K), "8"))
    if "OUTRUNNERS_131" in os.environ: sys.exit()           # the web page still makes that disc, which has no such file
    b = seen(K); open(f"{sys.argv[3]}/CAR9.BIN", "wb").write(b); print("CAR9", len(b))
