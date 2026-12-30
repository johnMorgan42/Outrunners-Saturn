// What has to be made, and from what. "after": files of other jobs, "out": what comes of it. The letters in "run" are explained in runner.py.
const STAGES = [...Array(31).keys()], two = n => String(n).padStart(2, "0");
const VOICES = "w1 w2 w3 w4 v5 v1 v2 v3 v4".split(" "), RADIO = "E1 E2 E3 E4 E5 E6 E7 E8 E9 EA EC ED EF F0 F1 F2 F3 F4".split(" ");
const SONGS = "01 02 03 04 05 06 07 08 0E 12 0D".split(" "), MEGA = [10, 34, 31, 33, 35, 37, 39, 40, 38];
const CARS = [...Array(8).keys()].map(k => `CAR${k}.BIN`);

export const JOBS = [
  { name: "the cars", weight: 5, run: ["convert_car A T GEN"], out: "CAR?.BIN HILL?.BIN MATE?.BIN" },
  // sound: the long ones first
  ...RADIO.map((c, i) => ({ name: `radio song ${i + 1}`, weight: 30, arcade: ["v4", "M" + c], run: [`convert_radio REC GEN ${c}`], out: `SONG${11 + i}.PCM` })),
  ...MEGA.map((n, i) => ({ name: `Mega Drive song ${i + 1}`, weight: 30, mega: [two(n)], run: [`convert_mega REC/mega GEN ${n}`], out: `SONG${30 + i}.PCM` })),
  { name: "sound effects and engines", weight: 40, arcade: ["eng0", "eng1", "eng2", "eng3", "eng4", "eng5", "eng6", "eng", "fx", "fx2", "fx3", "fx4", "fx5"], run: ["convert_sound REC GEN"], out: "SOUND.BIN ENG?.BIN" },
  { name: "voices", weight: 40, arcade: VOICES, run: ["convert_voices REC GEN"], out: "SAY?.BIN SAYC?.BIN say83.bin" },
  ...SONGS.map((c, i) => ({ name: `song ${i + 1}`, weight: 20, arcade: ["M" + c], run: [`convert_music REC GEN ${i}`, `convert_songs GEN ${i}`], out: `SONG${two(i)}.PCM` })),
  { name: "menu music", weight: 25, arcade: ["M0F", "M0A", "M0B"], run: ["convert_tunes REC GEN"], out: "TRACK1?.RAW" },
  { name: "radio jingle", weight: 5, arcade: ["MEE"], run: ["convert_radio REC GEN EE"], out: "SONG29.PCM" },
  { name: "goal music", weight: 20, arcade: ["M10"], run: ["convert_radio REC GEN 10"], out: "SONG39.PCM" },
  // pictures
  ...STAGES.map(k => ({ name: `course ${k + 1}`, weight: 16, after: CARS, run: [`convert A T REF GEN ${k}`], out: `STAGE${two(k)}.BIN STAGE${two(k)}.TEX` + (k ? "" : " sin.bin") })),
  { name: "the pit crews", weight: 10, after: [...CARS, ...CARS.map(c => c.replace("CAR", "HILL"))], run: ["convert_party A T GEN"], out: "PARTY?.BIN THROW?.BIN" },
  { name: "the title", weight: 6, run: ["convert_title A T GEN REF"], out: "TITLE.BIN TITLE2.BIN" },
  { name: "the demo", weight: 4, run: ["convert_demo A T GEN REF"], out: "DEMO.BIN" },
  { name: "the portraits", weight: 10, run: ["convert_idle A T GEN REF", "convert_load GEN", "convert_lap A T REF GEN", "portrait V GEN", "small V GEN"], out: "IDLE.BIN PORT?.BIN COURSE?.BIN LOAD?.BIN lap.bin" },
  { name: "the signs", weight: 6, run: ["hud", "ticker", "number", "arrow", "board", "pose"].map(n => `convert_${n} A T REF GEN`).concat("convert_sign A T GEN"), out: "HUD.BIN BOARD.BIN POSE.BIN ticker.bin number.bin flag.bin arrow.bin sign.bin" },
  { name: "the car selection", weight: 5, run: ["convert_ring A T REF GEN V"], out: "RING.BIN" },
  { name: "the world map", weight: 14, run: ["convert_map A T GEN REF V", "convert_close A T GEN REF V"], out: "MENU.BIN CLOSE?.BIN" },
  { name: "the name entry", weight: 6, run: ["crew V REF/menu/name8.npz", "convert_name A T GEN REF"], out: "NAME.BIN" },
  { name: "split-screen cars", weight: 8, after: CARS, run: ["convert_two A T GEN cars"], out: "DUO?.BIN HALF?.BIN" },
  { name: "Virtua Formula", weight: 15, after: CARS, run: ["convert_formula A T GEN V"], out: "CAR8.BIN HILL8.BIN MATE8.BIN PARTY8.BIN THROW8.BIN DUO8.BIN HALF8.BIN SHOW8.BIN" },
  { name: "the endings", weight: 10, after: [...CARS, ...CARS.map(c => c.replace("CAR", "DUO"))], run: ["convert_show A T GEN"], out: "SHOW?.BIN" },
  ...[0, 1, 2, 3].map(q => { const mine = STAGES.filter(k => k % 4 === q); return { name: `split-screen scenery ${q + 1}`, weight: 10,
    after: [...CARS, ...CARS.map(c => c.replace("CAR", "DUO")), ...mine.flatMap(k => [`STAGE${two(k)}.BIN`, `STAGE${two(k)}.TEX`])], run: [`convert_two A T GEN ${mine.join(" ")}`], out: "PAIR??.BIN" }; }),
  // what is added to files of the others
  { name: "Virtua Formula's engine and jingle", weight: 8, after: ["ENG0.BIN", "SAYB.BIN"], mega: ["jingle"], run: ["engine GEN", "jingle REC/mega/jingle.wav GEN"], out: "ENG8.BIN SAYB.BIN", replaces: ["SAYB.BIN"] },
  { name: "the presenter's pauses", weight: 1, lengths: RADIO.map((_, i) => `SONG${11 + i}.PCM`), out: "remarks.bin" },
  { name: "the program", weight: 1, after: "sin sign flag remarks say83 ticker number arrow lap".split(" ").map(n => n + ".bin"), program: true, out: "0.BIN 1.BIN IP" },
];
