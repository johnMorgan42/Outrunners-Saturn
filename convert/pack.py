"""What the converters of the long songs share. It goes through a song in pieces, because on the web page memory is short: a browser may stop a page that takes too much."""
import numpy as np
PART = 1984 * 512                                   # samples in a piece: whole sectors


def sounding(x, level=.004):
    """The first and the last sample louder than LEVEL"""
    at = [i + np.flatnonzero(np.abs(x[i:i + PART]) > level)[[0, -1]] for i in range(0, len(x), PART) if (np.abs(x[i:i + PART]) > level).any()]
    return at[0][0], at[-1][1]


def level(x):
    """Makes it about as loud as the others, in place"""
    x *= min(.17 / x.std(), 1.1 / np.percentile(np.abs(x), 99.99, overwrite_input=True)); return x


def sectors(s):
    """Whole numbers to sectors of 31 blocks of 64 samples: a shift for each block, then the samples as signed bytes, to be shifted up by it"""
    b = s.reshape(-1, 31, 64); peak = np.abs(b).max(2); shift = np.zeros_like(peak)
    for q in range(1, 9): shift[peak > (127 << q - 1)] = q
    y = np.clip((b + (1 << shift >> 1)[..., None]) >> shift[..., None], -128, 127)
    head = np.zeros((len(b), 64), "u1"); head[:, :31] = shift
    return np.concatenate([head, y.astype("i1").view("u1").reshape(len(b), -1)], 1)


def pack(x, path):
    """Writes a song that goes round, stretched to whole sectors, or it would stumble there. Returns its samples and the loudest"""
    n = -(-len(x) // 1984) * 1984; step = len(x) / n; top = 0
    with open(path, "wb") as f:
        for i in range(0, n, PART):
            at = np.arange(i, min(i + PART, n)) * step; a, b = int(at[0]), min(int(at[-1]) + 3, len(x))
            s = np.clip(np.round(np.interp(at, np.arange(a, b), x[a:b]) * 32767), -32768, 32767).astype(np.int32)
            top = max(top, int(np.abs(s).max())); f.write(sectors(s).tobytes())
    return n, top
