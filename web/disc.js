// Puts the files on a Saturn disc: a worker that gets them all and gives back .bin and .cue, also together in a .zip
const TRACKS = ["TRACK13.RAW", "TRACK14.RAW", "TRACK15.RAW"], NAME = "Outrunners 1.3.1", FIRST = 37, GAP = 150, SECTOR = 2352, PART = 4096;

// ---- checks and corrections of a raw sector
const edc = new Uint32Array(256), up = new Uint8Array(256), down = new Uint8Array(256), crcs = new Uint32Array(256);
for (let i = 0; i < 256; i++) {
  let e = i, c = i; for (let k = 0; k < 8; k++) { e = e >>> 1 ^ (e & 1 ? 0xD8018001 : 0); c = c >>> 1 ^ (c & 1 ? 0xEDB88320 : 0); }
  edc[i] = e; crcs[i] = c; const j = i << 1 ^ (i & 128 ? 0x11D : 0); up[i] = j; down[i ^ j & 255] = i;
}
function ecc(s, o, major, minor, mult, inc, at) {
  const size = major * minor;
  for (let j = 0; j < major; j++) {
    let k = (j >> 1) * mult + (j & 1), a = 0, b = 0;
    for (let i = 0; i < minor; i++) { const v = s[o + 12 + k]; k += inc; if (k >= size) k -= size; a = up[a ^ v]; b ^= v; }
    a = down[up[a] ^ b]; s[o + at + j] = a; s[o + at + major + j] = a ^ b;
  }
}
const bcd = v => (v / 10 | 0) * 16 + v % 10;
function seal(s, o, lba) {                                  // the 2048 bytes are in place
  const f = lba + 150; s[o] = 0; s.fill(255, o + 1, o + 11); s[o + 11] = 0;
  s[o + 12] = bcd(f / 4500 | 0); s[o + 13] = bcd((f / 75 | 0) % 60); s[o + 14] = bcd(f % 75); s[o + 15] = 1;
  let e = 0; for (let i = o; i < o + 2064; i++) e = e >>> 8 ^ edc[(e ^ s[i]) & 255];
  for (let i = 0; i < 4; i++) s[o + 2064 + i] = e >>> 8 * i;
  ecc(s, o, 86, 24, 2, 86, 2076); ecc(s, o, 52, 43, 86, 88, 2248);
}
function crc(c, b) { for (let i = 0; i < b.length; i++) c = c >>> 8 ^ crcs[(c ^ b[i]) & 255]; return c; }

// ---- the file system, ISO 9660
const text = s => new TextEncoder().encode(s), sectors = n => Math.ceil(n / 2048);
const both = (v, at, n, x) => { if (n === 4) { v.setUint32(at, x, true); v.setUint32(at + 4, x); } else { v.setUint16(at, x, true); v.setUint16(at + 2, x); } };
function record(name, lba, size, folder) {
  const b = new Uint8Array(33 + name.length + (name.length + 1 & 1)), v = new DataView(b.buffer);
  b[0] = b.length; both(v, 2, 4, lba); both(v, 10, 4, size); b.set([126, 12, 24, 0, 0, 0, 0], 18); b[25] = folder ? 2 : 0; both(v, 28, 2, 1); b[32] = name.length; b.set(name, 33); return b;
}
function start(ip, files, end) {                            // sectors 0 to 36
  const s = new Uint8Array(FIRST * 2048); s.set(ip); const list = [record([0], 18, 0, 1), record([1], 18, 0, 1), ...files.map(f => record(text(f.name + ";1"), f.lba, count(f.data)))];
  let at = 0; for (const r of list) { if (at % 2048 + r.length > 2048) at = sectors(at) * 2048; s.set(r, 18 * 2048 + at); at += r.length; }
  const size = sectors(at) * 2048, root = record([0], 18, size, 1); if (size > 14 * 2048) throw Error("too many files"); s.set(root, 18 * 2048); s.set(record([1], 18, size, 1), 18 * 2048 + root.length);
  const d = s.subarray(16 * 2048, 17 * 2048), v = new DataView(d.buffer, d.byteOffset); d.fill(32, 8, 72); d.set([1, ...text("CD001"), 1, 0]);
  d.set(text("SEGA SEGASATURN"), 8); d.set(text("ORSTAGE"), 40); both(v, 80, 4, end); both(v, 120, 2, 1); both(v, 124, 2, 1); both(v, 128, 2, 2048); both(v, 132, 4, 10);
  v.setUint32(140, 34, true); v.setUint32(148, 35); d.set(root, 156); d.fill(32, 190, 813);
  for (const p of [813, 830, 847, 864]) { d.fill(48, p, p + 16); } d.set(text("2026122900000000"), 813); d.set(text("2026122900000000"), 830); d[881] = 1;
  s.set([255, ...text("CD001"), 1], 17 * 2048);
  const path = new DataView(s.buffer); s[34 * 2048] = s[35 * 2048] = 1; path.setUint32(34 * 2048 + 2, 18, true); path.setUint16(34 * 2048 + 6, 1, true); path.setUint32(35 * 2048 + 2, 18); path.setUint16(35 * 2048 + 6, 1);
  return s;
}

function zip(entries) {                                     // nothing is packed, it would hardly get smaller. No folder inside: Windows makes one when it unpacks, and a Saroo only looks in the first
  const parts = [], index = []; let at = 0;
  for (const { name, blob, sum } of entries) {
    const n = text(name), h = new DataView(new ArrayBuffer(30)), c = new DataView(new ArrayBuffer(46)), day = (2026 - 1980) << 9 | 12 << 5 | 29;
    h.setUint32(0, 0x504B0304); h.setUint16(4, 10, true); h.setUint16(12, day, true); h.setUint32(14, sum, true); h.setUint32(18, blob.size, true); h.setUint32(22, blob.size, true); h.setUint16(26, n.length, true);
    c.setUint32(0, 0x504B0102); c.setUint16(4, 10, true); c.setUint16(6, 10, true); c.setUint16(14, day, true); c.setUint32(16, sum, true); c.setUint32(20, blob.size, true); c.setUint32(24, blob.size, true); c.setUint16(28, n.length, true); c.setUint32(42, at, true);
    parts.push(h.buffer, n, blob); index.push(c.buffer, n); at += 30 + n.length + blob.size;
  }
  const size = index.reduce((t, b) => t + b.byteLength, 0), e = new DataView(new ArrayBuffer(22));
  e.setUint32(0, 0x504B0506); e.setUint16(8, entries.length, true); e.setUint16(10, entries.length, true); e.setUint32(12, size, true); e.setUint32(16, at, true);
  return new Blob([...parts, ...index, e.buffer], { type: "application/zip" });
}

const count = d => d.size ?? d.length, read = async d => d instanceof Blob ? new Uint8Array(await d.arrayBuffer()) : d;      // the long ones are Blobs, and read one at a time

onmessage = async ({ data: made }) => {
  try {
    const tracks = TRACKS.map(n => made[n]), names = Object.keys(made).filter(n => /\.(BIN|PCM|TEX)$/.test(n)).concat("TRACKS.BIN").sort();
    made["TRACKS.BIN"] = new Uint8Array(2048); let lba = FIRST;
    const files = names.map(name => { const f = { name, data: made[name], lba }; lba += sectors(count(f.data)); return f; }), end = lba + 150;
    const songs = files.filter(f => f.name.startsWith("SONG")), v = new DataView(made["TRACKS.BIN"].buffer); let p = 4; v.setUint32(0, songs.length + tracks.length);   // where each piece starts and ends
    const row = (a, b) => { v.setUint32(p, a); v.setUint32(p + 4, b); p += 8; };
    for (const f of songs) row(150 + f.lba, 150 + f.lba + (count(f.data) >> 11));
    let at = end; const msf = f => [f / 4500 | 0, (f / 75 | 0) % 60, f % 75].map(n => String(n).padStart(2, "0")).join(":");
    let cue = `FILE "${NAME}.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n`;
    tracks.forEach((t, i) => { const n = count(t) / SECTOR; row(at + 300, at + 300 + n); cue += `  TRACK ${String(i + 2).padStart(2, "0")} AUDIO\n    INDEX 00 ${msf(at)}\n    INDEX 01 ${msf(at + GAP)}\n`; at += GAP + n; });

    const parts = []; let sum = 0xFFFFFFFF; const add = b => { sum = crc(sum, b); parts.push(new Blob([b])); };
    const pieces = [{ lba: 0, data: start(made.IP, files, end) }, ...files]; let part = new Uint8Array(PART * SECTOR), n = 0, done = 0;
    const sector = (data, from) => {
      part.set(data.subarray(from, from + 2048), n * SECTOR + 16); seal(part, n * SECTOR, done++);
      if (++n === PART) { add(part); part = new Uint8Array(PART * SECTOR); n = 0; postMessage({ progress: done / at }); }
    };
    for (const f of pieces) { const data = await read(f.data); for (let o = 0; o < data.length; o += 2048) sector(data, o); }
    const none = new Uint8Array(0); while (done < end) sector(none, 0);
    if (n) add(part.subarray(0, n * SECTOR));
    for (const t of tracks) { add(new Uint8Array(GAP * SECTOR)); add(await read(t)); }
    const bin = new Blob(parts, { type: "application/octet-stream" }), cueBytes = text(cue), cueBlob = new Blob([cueBytes]);
    postMessage({ bin, cue: cueBlob, zip: zip([{ name: `${NAME}.bin`, blob: bin, sum: ~sum >>> 0 }, { name: `${NAME}.cue`, blob: cueBlob, sum: ~crc(0xFFFFFFFF, cueBytes) >>> 0 }]) });
  } catch (e) { postMessage({ error: String(e && e.message || e) }); }
};
