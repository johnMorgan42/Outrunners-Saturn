"""Finds the three games among any files: by what is in them, never by their names.

Zips are looked into, also one inside another. The arcade game's ROMs may be spread over several files, as MAME's split sets are. Cartridges may
also be in the formats of old copiers (.smd, 512 bytes in front, bytes swapped, padding behind)."""
import hashlib, io, os, re, zipfile, zlib
import numpy as np
import versions

TITLES = {"arcade": "OutRunners, arcade (orunners.zip)", "mega": "OutRunners, Mega Drive", "racing": "Virtua Racing Deluxe, 32X"}
COMMON = {0x0205D2ED: "epr-15550.ic31", 0x93958820: "mpr-15538.ic36", 0x219760FA: "mpr-15539.ic39", 0xA10D72B4: "mpr-15540.ic14", 0xA2003C2D: "mpr-15541.ic22",
          0x40952374: "mpr-15542.ic15", 0x933E8E7B: "mpr-15543.ic23", 0x39E3DF45: "mpr-15544.ic10", 0x53DD0235: "mpr-15545.ic18", 0xE3FCC12C: "mpr-15546.ic38",
          0xEDCB2A43: "mpr-15547.ic41", 0xB6470A66: "mpr-15548.ic3", 0x81D12520: "mpr-15549.ic11", 0x4894BC73: "mpr-15551.ic1", 0x1C4B5E73: "mpr-15552.ic2"}
# the two ROMs that differ, and MAME's name for each set
SETS = {"orunners": {0x84F5AD92: "epr-15620.ic37", 0xD98B765A: "epr-15621.ic40"}, "orunnersu": {0x25647F76: "epr-15618.ic37", 0x2A558F95: "epr-15619.ic40"},
        "orunnersj": {0xFB550545: "epr-15616.ic37", 0x6BB741E0: "epr-15617.ic40"}}
REGIONS = {"orunners": "World", "orunnersu": "US", "orunnersj": "Japan"}
ROMS = COMMON | {c: n for s in SETS.values() for c, n in s.items()}
MEGA = {"5d00ad7d9dccd9067c4bd716c2ab9c0a18930ae2": "USA", "4225162ed3cf51e16bfe800ae74a9b026f5dee56": "Japan"}      # in both the sound test is reached with the same buttons
RACING = "18dfdeb50780c2623e60a6587d7ed701a1cf81f1"       # the USA version
RACING_EUROPE = "bb26ddde26cd07191d872e8a76a170ca3326f781"
HALVES = 0x99E83BE0, 0xAA2F8743                             # Virtua Racing Deluxe from Europe, as MAME has it: two chips
MOST = 40 << 20


def unpack(name, b, deep=2):
    """[(name, contents)] and what went wrong"""
    if b[:4] in (b"7z\xbc\xaf", b"Rar!"): return [], [f"{name} is packed as {'7z' if b[:1] == b'7' else 'RAR'}, which cannot be opened here. Please unpack it and add the files in it, or a zip of them."]
    if b[:2] == b"\x1f\x8b": return [], [f"{name} is packed as gzip, which cannot be opened here. Please unpack it first."]
    if not deep or b[:2] != b"PK" or not zipfile.is_zipfile(io.BytesIO(b)): return [(name, b)], []
    files, wrong = [], []
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for i in z.infolist():
            if i.is_dir() or i.file_size > MOST: continue
            try: inside = z.read(i)
            except (RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error, EOFError):
                wrong.append(f"{i.filename} in {name} could not be unpacked: the zip is damaged, has a password or is packed in an unusual way."); continue
            f, w = unpack(os.path.basename(i.filename), inside, deep - 1); files += f; wrong += w
    return files, wrong


def forms(b):
    """The cartridge as it would be if the file were in each of the usual formats"""
    if len(b) < 0x8000 or len(b) > MOST: return
    for a in [b, b[512:]] if len(b) % 1024 == 512 else [b]:
        yield a
        n = len(a) & ~1; yield np.frombuffer(a[:n], "<u2").astype(">u2").tobytes()
        n = len(a) & ~0x3FFF
        if n: yield np.frombuffer(a[:n], "u1").reshape(-1, 2, 0x2000)[:, ::-1].swapaxes(1, 2).tobytes()        # .smd: the odd bytes of 16 KB, then the even ones


def is_part(name, b, found):
    """Whether the file holds something of a game that is not complete yet"""
    sums = {zlib.crc32(c) for _, c in unpack(name, b)[0]}
    return "arcade" not in found and not sums.isdisjoint(ROMS) or "racing" not in found and not sums.isdisjoint(HALVES)


def cartridge(b):
    """The first form that begins like a Mega Drive or 32X cartridge"""
    return next((a for a in forms(b) if a[0x100:0x104] == b"SEGA" or a[0x101:0x105] == b"SEGA"), None)


def describe(rom):
    text = lambda a, b: re.sub(r"\s+", " ", "".join(chr(c) if 32 < c < 127 else " " for c in rom[a:b])).strip()
    region = text(0x1F0, 0x200) or "?"; return f"\"{text(0x150, 0x180) or text(0x120, 0x150)}\", number {text(0x180, 0x18E) or '?'}, region {region}"


def write(path, b):
    with open(path, "wb") as f: f.write(b)
    return path


def arcade(parts, work):
    """{arcade: for the converters, under the names of the World set; set: as it was, for MAME}, or what is missing"""
    lacking = {s: [n for c, n in (own | COMMON).items() if c not in parts] for s, own in SETS.items()}; name = min(SETS, key=lambda s: len(lacking[s]))
    if lacking[name]: return None, lacking[name]

    def pack(path, files):
        with zipfile.ZipFile(path, "w") as z:
            for n, b in files.items(): z.writestr(zipfile.ZipInfo(n), b)
        return path
    own = {n: parts[c] for c, n in SETS[name].items()}; common = {n: parts[c] for c, n in COMMON.items()}; world = own
    os.makedirs(f"{work}/set", exist_ok=True); found = {"set": pack(f"{work}/set/{name}.zip", own | common)}
    if name != "orunners":
        a = np.stack([np.frombuffer(b, "u1").reshape(-1, 2) for b in own.values()], 1).tobytes()
        a = np.frombuffer(versions.arcade(a, np.load(versions.DATA), name), "u1").reshape(-1, 2, 2)
        world = {n: a[:, k].tobytes() for k, n in enumerate(SETS["orunners"].values())}
    return found | {"arcade": pack(f"{work}/orunners.zip", world | common)}, name


def find(files, work):
    """files: [(name, contents)]. Returns {arcade, set, mega, racing: path}, {the same: which version} and what is wrong, a sentence for each file"""
    found, which, wrong, parts, inside = {}, {}, [], {}, []
    for name, b in files:
        f, w = unpack(name, b); inside += [(name, n, c) for n, c in f]; wrong += w
    rest = []
    for outer, name, b in inside:
        c = zlib.crc32(b)
        if c in ROMS or c in HALVES: parts[c] = b
        else: rest.append((outer, name, b, c))
    if all(c in parts for c in HALVES): rest.append(("", "Virtua Racing Deluxe", parts[HALVES[0]] + parts[HALVES[1]], 0))
    known = []
    for outer, name, b, c in rest:
        label = name if name == outer or not outer else f"{name} in {outer}"; rom = cartridge(b)
        if rom is None: known.append((outer, name, c)); continue
        text = describe(rom); title = re.sub(r"[^A-Z]", "", (rom[0x120:0x150] + rom[0x150:0x180]).decode("latin1").upper()); is_32x = b"32X" in rom[0x100:0x110]
        if "OUTRUNNERS" in title and not is_32x:
            version = MEGA.get(hashlib.sha1(rom[:0x200000]).hexdigest())
            if version: found["mega"], which["mega"] = write(f"{work}/mega.bin", rom[:0x200000]), version
            else: wrong.append(f"{label} is OutRunners for the Mega Drive ({text}), but a changed or damaged copy. The USA and Japan versions work. Check sum of the file: {c:08X}.")
        elif "VRDX" in title or "VIRTUARACINGDELUXE" in title or is_32x and "VIRTUARACING" in title:
            if hashlib.sha1(rom[:0x300000]).hexdigest() == RACING: found["racing"], which["racing"] = write(f"{work}/racing.bin", rom[:0x300000]), "USA"
            elif "racing" not in found:
                other = versions.racing(rom, np.load(versions.DATA))
                if other: found["racing"], which["racing"] = write(f"{work}/racing.bin", other), "Europe" if hashlib.sha1(rom[:0x300000]).hexdigest() == RACING_EUROPE else "another"
                else: wrong.append(f"{label} is Virtua Racing Deluxe ({text}), but the car's data is not in it as expected. The USA and Europe versions work. Check sum of the file: {c:08X}.")
        elif "VIRTUARACING" in title: wrong.append(f"{label} is Virtua Racing for the Mega Drive. This needs Virtua Racing Deluxe for the 32X.")
        else: wrong.append(f"{label} is another game: {text}.")
    if any(c in ROMS for c in parts):
        got, more = arcade(parts, work)
        if got: found |= got; which["arcade"] = REGIONS[more]
        else:
            odd = [n for _, n, _ in known if any(n.lower().split(".")[0] == m.split(".")[0] for m in more)]
            wrong.append("OutRunners for the arcade is not complete. " + (f"Missing: {', '.join(more)}." if len(more) < 6 else f"{len(more)} of its 17 files are missing, such as {more[0]} and {more[-1]}.") + (f" There is a file called {odd[0]}, but its contents are different." if odd else "")
                         + (" MAME sets for the US or Japan often hold only two files: add orunners.zip as well." if len(more) > 5 else ""))
    elif known:
        for outer in dict.fromkeys(o for o, _, _ in known):
            mine = [(n, c) for o, n, c in known if o == outer]
            wrong.append(f"{outer} is not one of the games, or a version this does not know" + (f" (check sum {mine[0][1]:08X})." if len(mine) == 1 else f". In it: {', '.join(n for n, _ in mine[:4])}{' …' if len(mine) > 4 else ''}."))
    return found, which, wrong
