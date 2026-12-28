# Virtua Formula, the ninth car (index 8)

Working notes from when the car was made. "The patch" is what is now in src/, OUTRUN43 to OUTRUN45 are discs, and the steps are run by build.py.
The two sounds are no longer kept as recordings: engine.py holds the engine's overtones as numbers, and record_mega.py records the jingle.

## New files, same formats as for the other cars
CAR8 180832 bytes, DUO8 59040, SHOW8 36928, THROW8 8968, PARTY8 134816, PORT8 72192, LOAD8 76524, ENG8 50152.
CAR8 holds rivals 0 to 6. If only one other car is loaded in future, use `C.convert(K, rivals=[...])` in convert_formula.py.

## Files that now know nine cars
| File | What changed |
|---|---|
| RING.BIN | 144 steps instead of 128, still 16 from car to car. Part 9 is new: 144 x u16, how far the sky is moved. 652444 bytes. The ninth car is a fifth larger than to scale, and seen from the same low height all round, not from about 17 degrees higher at the front as the arcade's cars are: its long nose would rise behind the driver who leans on its rear wing. |
| MENU.BIN | `car_pal[9][16]`, `sign[19]`; the ninth car is sign 18, so `10 + chosen` still works. |
| CLOSE0, CLOSE1 | part 6 has 9 x 3 views. |
| IDLE.BIN | pictures 101 to 103 are the three small views; the first records follow the pictures as before. |
| LOAD0 to LOAD8 | nine small cars behind the picture, 76524 bytes each. |
| lap.bin, number.bin, flag.bin | nine entries. In number.bin the cells start at u16 148, not 132. |
| NAME.BIN | made from OUTRUN44's converter: pictures 129 to 131 are the ninth crew (car, driver, mechanic), part 5 has 9 x 3 records, the passing cars start at 132. Pictures take 110624 bytes of 0x2D000. 213220 bytes. The program needs no change: `naming.by * 12` finds the ninth. |
| SAYB.BIN | a fourth line, the jingle (jingle.py). |

## Memory, as the patch has it
- TITLE_MEM moves from 0x2DB000 to 0x2E2000, because RING.BIN is larger. TITLE.BIN then ends at 0x2FFBC4: 1084 bytes are left.
- CLOSE_TEX moves from 0x53000 to 0x56260. The title's pictures then end exactly at the end of VDP1 memory, within 0 to 31 bytes.
- 1.BIN is full: two functions (still_name, demo_start) moved to 0.BIN. 1.BIN 49112 of 49152 bytes.
- stage_file in cd.c has 120 places; PARTY8 is 118 and SHOW8 is 119.

## Still open for whoever makes the disc
- There is no announcer or radio line for this car. The patch says nothing there.
- As a rival, or over the link cable, there is no picture of this car in the other cars' files. mate_of(8) shows car 0.
- `NINTH_TEST` in the patch is only for test builds: 1 alone, 2 in split screen, both with this car.

## Sound
- `sound/engine.wav`: the Formula car revving on the grid in the 32X game; engine.py makes ENG8 from it.
- `sound/jingle.wav`: sound 8 of the Mega Drive game, recorded with its music switched off. Code: Left Right Left Right B C A on the title.

The patch has not changed since it was first handed over. It was made against OUTRUN43, not OUTRUN44.

## Tested, in Mednafen, in a private disc without music
Car selection for one and two players, automatic or manual board, loading, driving, the small lap time car, big crash with only the driver, split screen
with two of these cars and their crashes, the finish as winner and as loser, also in split screen, the way over the map, the best times.
Not tested: a real console, the name entry with NAME.BIN (only looked at as a composed picture), the demo race with this car, records shown with it between the demos, the cable.
