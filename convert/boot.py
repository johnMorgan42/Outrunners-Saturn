"""The boot header, the first 32 KB of a Saturn disc. BLOBS holds its pieces from libyaul (libyaul/ip/blobs)."""
import struct


def boot_header(size, blobs, product):
    """SIZE: that of 0.BIN, the program"""
    f = lambda s, n: s.encode().ljust(n)[:n]
    ip = (f("SEGA SEGASATURN ", 16) + f("SEGA TP HOMEBREW", 16) + f(product, 10) + f("V1.310", 6) + f("20261229", 8)
          + f("CD-1/1", 8) + f("JTUBKAEL", 10) + f("", 6) + f("JES", 16) + f("OUTRUNNERS 1.3.1", 112) + bytes(16))
    assert len(ip) == 0xE0
    blob = b"".join(open(f"{blobs}/{n}.bin", "rb").read() for n in ("sys_sec", "sys_arej", "sys_aret", "sys_areu", "sys_aree", "sys_init"))
    # last instruction block: fetch the load address from the header and jump there
    code = struct.pack(">HHHHI", 0xD101, 0x6112, 0x412B, 0x0009, 0x060020F0)
    pad = (-(0x100 + len(blob))) % 4
    total = (0x100 + len(blob) + pad + len(code) + 256 + 0x7FF) & ~0x7FF
    ip += struct.pack(">IIIIIIII", total, 0x06100000, 0, 0x06001000, 0x06004000, size, 0, 0)
    ip += blob + bytes(pad) + code
    return ip.ljust(0x8000, b"\0")
