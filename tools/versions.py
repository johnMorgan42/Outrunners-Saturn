"""Other versions of the three games, turned into the ones the converters know.

The arcade sets from the US and Japan differ from the World set in two ROMs, the first 256 KB of the program. Most of that is the same, moved a
little, with other addresses in it. data/versions.npz says from where on it is moved by how much, and at which places an address stands.
What comes out is the World program wherever the converters read it, but not a program that would run.
Of Virtua Racing Deluxe only a few models and colours are needed. They are looked for in the cartridge by check sums and put where the USA version
has them, so this also works for versions that nobody has tried, as long as those pieces are the same."""
import hashlib, os, struct
import numpy as np

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../data/versions.npz")
SIZE = 0x40000                                              # the two program ROMs that differ


def shifted(program, parts):
    """The program with its parts moved back. parts: rows of (from here on, this much further behind)"""
    at = np.arange(SIZE)
    for start, by in parts.tolist(): at[start:] = np.arange(start, SIZE) + by
    return np.frombuffer(program, "u1")[np.clip(at, 0, SIZE - 1)]


def places(parts):
    """For each address in this version the one in the World version"""
    out = np.arange(SIZE + 1); ends = [*(r[0] for r in parts.tolist()[1:]), SIZE]
    for (start, by), end in zip(parts.tolist(), ends): lo, hi = max(start + by, 0), min(end + by, SIZE); out[lo:hi] = np.arange(lo, hi) - by
    return out


def arcade(program, data, name):
    out = shifted(program, data[f"{name}:parts"]); back = places(data[f"{name}:parts"])
    for size in (4, 3):                                     # addresses, some of them with something else in their fourth byte
        at = data[f"{name}:{size}"]; at = np.cumsum(at) if size == 4 else at; at = at[:, None].astype(int) + np.arange(size)
        v = back[(out[at].astype(int) << 8 * np.arange(size)).sum(1)]; out[at] = v[:, None] >> 8 * np.arange(size) & 255
    return out.tobytes()


def keys(b):
    """A check sum of the 32 bytes at each even place"""
    w = np.frombuffer(b, ">u2").astype(np.uint32); n = len(w) - 15; k = np.zeros(n, np.uint32)
    for i in range(16): k = k * np.uint32(0x01000193) + w[i:n + i]
    return k


def racing(rom, data):
    """Virtua Racing Deluxe with what is needed where the USA version has it, or None if something is not in there"""
    out, all_keys, moved = bytearray(0x300000), keys(rom), []; sha = lambda b: hashlib.sha1(b).hexdigest()
    for (at, n, key), want in zip(data["vrdx:pieces"].tolist(), data["vrdx:sums"].tolist()):
        p = next((p for p in (2 * np.flatnonzero(all_keys == key)).tolist() if sha(rom[p:p + n]) == want), None)
        if p is None: return None
        moved.append((p, n, at)); out[at:at + n] = rom[p:p + n]

    def back(v):                                            # the highest byte is something else
        return next((v & 0xFF000000 | v - p + at & 0xFFFFFF for p, n, at in moved if p <= v & 0xFFFFFF < p + n), v)
    for (at, n, first), want in zip(data["vrdx:lists"].tolist(), data["vrdx:listsums"].tolist()):      # what lies on the ground: a table of addresses
        begin = next(p - m + first for p, size, m in moved if m <= first < m + size).to_bytes(3, "big"); p = rom.find(begin)
        while p >= 0:
            if p and p + n <= len(rom):
                b = struct.pack(f">{n // 4}I", *map(back, struct.unpack_from(f">{n // 4}I", rom, p - 1)))
                if sha(b) == want: out[at:at + n] = b; break
            p = rom.find(begin, p + 1)
        else: return None
    return bytes(out)
