#!/usr/bin/env python3
"""The files of Virtua Formula, the ninth car. usage: convert_formula.py orunners.zip TOOLSDIR GENDIR "Virtua Racing Deluxe.bin"
Writes CAR8.BIN, HILL8.BIN, MATE8.BIN, PARTY8.BIN, THROW8.BIN, DUO8.BIN and HALF8.BIN in GENDIR. SHOW8.BIN: P.scene is replaced, so convert_show.show(ninth.KIND) does it, see below."""
import glob, os, struct, sys
cartridge = sys.argv.pop()
import convert_car as C, convert_party as P, ninth, pit
car, pose, picture_of = ninth.install(C, cartridge)
pit.install(C, P, cartridge, car, pose, picture_of)
import convert_two as T
import convert_show as S
import hills

if __name__ == "__main__":
    K = ninth.KIND
    C.convert(K, rivals=list(range(7)))
    P.party(K); P.throw(K); T.car(K); S.show(K)
    hills.mate(C, K)
    for f in glob.glob(f"{sys.argv[3]}/*{K}.BIN"): os.replace(f, f.replace(str(K), "8"))
