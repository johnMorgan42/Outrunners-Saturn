# Working notes

These are the notes kept while the port was made, newest disc first. They were written for the working folder of that time: names such as capture/, ref/,
gen/, formula/, build.sh, teststub/, ymir/, record/*.sh and the pictures and films they mention are not all in this repository. What build.py does now is in the README.
Places such as 0x9DCC are addresses in the arcade's program.

# One clock for both players in link play, and both cars at the checkpoints (not released, tested in Mednafen only)

- **The arcade**, from the twin cabinet in MAME: one clock for both. The first car over a checkpoint adds the time and EXTEND TIME stands on both screens, the second adds nothing. At 0 both stop, then WINNER 1st and LOSER 2nd (sprites 4036, 9330 and
  4037, 9331), no GAME OVER. Cabinets joined by a cable could not be run. A tester with two real Saturns had asked why link play differs from split screen, where the clock was shared already.
- **Link play**: each console counts the clock itself and adds the time for whichever car crosses first. The second player's console takes over the first one's clock when they are more than 3 ticks apart, and the first player's setting (Easy, Medium, Arcade)
  counts for both. The race ends when both cars stand. If the cable is lost, each goes on alone with the clock it has, and it ends with GAME OVER. The packet is 36 bytes and the version 4, so both Saturns need the same disc.
- **Checkpoints**, as in the arcade: the first car with its time and 16 lines below the second with how far BEHIND it was (sprite 9783), in link play and in each half of a split screen. They leave after 122 ticks, or 138 for the second car. One player: as before.
- **Memory**: YOU'RE IN CAR NUMBER, WINNER and LOSER are in WORDS.BIN, read into VDP2 memory at 0x78000 before a race, no longer in the program. The BEHIND plate lies behind the sprite list, which is 12 commands shorter with two players
  (174 in split screen). The most used in a split screen race of six stages was 159.
- Tested with two linked emulators, 50 Hz and 60 Hz: one player left standing, both out of time, both at the goal, the line cut during the race, an Easy clock on one console only. The two clocks were never more than 4 ticks apart except for the moment a
  checkpoint's time travels over the cable. A disc from the web page raced on two linked emulators, too, with a pause.
  Not tested: two real Saturns.

# Songs skipped on the loading screen after a race, on a real Saturn with a Saroo (for 1.5; gone on that Saturn with Test 4)

- **What two films of Test 2 show**, their sound compared with the song files: after the goal (Dream Flying) and after Game Over (the race's song) the last 0.37 s, which is the whole ring in sound memory, came again, twice within half a second,
  while the screen was black and just after. Nothing had been written to the ring for about 0.7 s.
- **Cause**: read_beside() gave the song its turn only when a read was not finished at the first look, once per field. Looking files up takes some thirty reads of one sector. A Saroo has each one there by then, so the song got no turn at all.
  An ordinary drive, and Mednafen, are late with nearly every one. stream_room() missed it too: a ring that has been round once more looks like a full one.
- **Now** the song is fed after everything that is taken from the drive, and before a read begins. menu() feeds it between its long copies. stream_room() remembers how much room there was: if there is less without anything written, it has been
  round, and the song stops until there is more instead of saying the same again.
- **For slow drives**: while only files are read, the song is read on when 40 sectors (1.8 s) are left, not 24. With 64, a very slow drive did nothing but go back and forth. In a race it is still 24.
- **Mednafen with another drive**: in cdb.cpp the sectors a second (150), the time to seek and the 256000 in SeekStart2() were made variable. 4000 sectors a second and 1% of the seek time load the menu in 2 s as the Saroo does, and Test 3 skips
  there twice, as in the films. Now it does not. Longest time without feeding, of the 22 fields the ring holds: 33 before, 8 now.
- Tested like that: the goal, Game Over, split screen, 50 Hz, stage changes and the pause at 4000 a second; the goal, Game Over and stage changes at 150; the goal and Game Over at 75 a second with seeks 2 to 3 times as long, where Test 3 was late, too.
  Loading at the usual speed takes no longer. Not tested: a real Saturn, link play.

# The crowd at the goal cheers for as long as the arcade's (for 1.5; tested in Mednafen only)

- **The arcade** (sound 0x24, logged at the goals of eight other routes and both ends in Kenya, the same at each): once before the line, once on it, and twice, two fields apart, about 6 s after the car stops. One cheer comes in 0.5 to 1 s after
  its code, holds until 6.6 s and fades by 26 dB a second. Two at once add up. One is 0.8 dB louder than Dream Flying there, two 3.8 dB, and it is loudest where the tune is, 700 to 4,000 Hz.
- **Before**, the cheer was played at the same moments but was a recording of 2.8 s, so it was over soon after the line.
- **Now** it is a come-in of 1.1 s and 1.34 s that go round, 36,622 bytes for 42,000. Sound slots 27 and 28 hold it for 390 fields, then the chip fades it. cheer_step() counts; sound_quiet() (pause, leaving the race) fades it at once.
- **Quieter than the arcade on purpose**: about 3 dB below the song, as before, and about as loud as it when two sound together. At the arcade's level it hides Dream Flying.
- SOUND.BIN has to be made again, or the program would take the old recording for the new kind: its loop field is where it goes round from.

# A flicker near checkpoints, seen on a real Saturn (for 1.5; gone on that Saturn with Test 2)

- **What a film of 1.3 shows** (Japanese Saturn, one player, San Francisco to Ocean Bridge): dark dots in regular rows across the whole width, about 20 lines high, just above the middle, in one picture or two, right before the old
  background fades. Emulators do not show it.
- **Cause, most likely**: turn_start() read 752 colours back from colour memory while the picture was being shown. In Mednafen that takes 21 lines, the height of the band, and comes at the same moment. The chip cannot fetch the
  picture's colours while the processor uses that memory. Reading disturbs it as writing does (see the name entry).
- **Now** turn_show() reads them in the blanking, in two halves of 12 lines, so the fade begins four fields later. Nothing else in main.c reads colour memory.
- **Also**, from before the film: the new background's colours were all written in one step, done 8 lines before the picture (Mednafen). They come in parts of 256 now, done 19 lines before. While a stage changes over, a swap that comes
  late has 12 lines of the blanking, not 28 (swap_fast). The film shows no fault at that step.
- Tested in Mednafen with shortened stages, one player and split screen, on the program before the car's heights. With them it is only compiled. Not tested: a real Saturn, 50 Hz, link play. web/program is not built anew.

# Outrunners 1.5, all of it together

- Dream Flying, the speeds of the crowds, no hits from unseen cars (EASY and MEDIUM only), the way into the car selection, the turning clock and link play before the car selection, in one program.
- **Room** in Test 2: 1148 bytes left in 0.BIN with its variables, 412 in 1.BIN, about 1000 in FAR. For the counts below the program was built with -DCOUNTS, but without ring_mate() and the lines on the pause screen.
- Tested in Mednafen with the disc's own program: whole races that drive themselves, at 60 Hz (Kenya) and 50 Hz (Ocean Tunnel), split screen (Ocean Tunnel), one that ran out of time, the name entry and a second race after it.
  DREAM FLYING was compared with SONG39.PCM from the goal to the title: no gap.
- Pictures late in a whole race, by a program that counts them (pace in main.c): one player none of 15142, split screen 22 of 15425 (1.3.1: none, and 80 of 15168 on another road).
- Test 2 adds the arcade's pull-away, the car's height on hills, the steeper view at forks and the colours read in the blanking. Again whole races in Mednafen: one player at 60 Hz (2 pictures of 15062 late) and 50 Hz, split screen
  (22 of 15823 late), and two joined consoles, 50 and 60 Hz, that both reached the goal, first and second. Not tested: a real Saturn.
- Test 3 adds the longer cheer at the goal. Whole races in Mednafen again: one player at 60 Hz (2 pictures of 15063 late) and 50 Hz, split screen (22 of 15823 late), and link play with both consoles at the goal.
- Test 4 adds the songs that no longer skip while loading. Whole races in Mednafen again: one player at 60 Hz and 50 Hz, split screen, link play. With a disc as fast as the Saroo, a whole race on Test 3 repeats the song's buffer twice on the loading screen after the goal; Test 4 repeats nothing, with one player and in split screen.
- Test 4 runs well on a Japanese Saturn with a Saroo, and Dream Flying no longer skips there. Not tested: link play on two real Saturns, a real 50 Hz Saturn.
- **The web page** makes 1.5 now: web/program is that of Test 4 to the byte. The tick box for Link Test 3, its program and the converters' OUTRUNNERS_131 are gone. A disc built on it in Chromium (5:10) is Test 4's in 267 of 271 files. The others: the name in the boot header, SONG39.PCM and the cheer in SOUND.BIN, recorded anew and as loud, and TRACKS.BIN. Whole races on it at 60 Hz, 50 Hz and in split screen. 1.5 sends the same packets as Link Test 3 (version 3), without the figures on the screen (-DLINK_TEST in build.py's flags still compiles them).

# The view at forks, as steep as in the arcade (for 1.5)

- Logged in MAME (0x20910A, 0x209108): around a fork the camera tilts by 248 of 4096 to the circle, 3 every 1/60 s, so in 42 ticks. The port had 138 in 36 ticks. How far it goes back was right already (19 / 128 of ten segments).
  With it the road, the car's place and the sky's height (189 * tan + 34, also above 340 now) are those of the arcade, and the car's height needs nothing of its own there.
- The opening stage's sign for west and east comes up and goes down a line every 1/60 s, as logged. At 60 pictures a second it was twice as fast, and stood over the car.
- Tested in Mednafen: one player at 60 and 50 Hz through all forks of a route, split screen. Not tested with it: link play.

# The car seen from higher or lower on hills (for 1.5)

- **The arcade's rule** (0x78D3): each car has six pictures of every turn, from low behind to high above. Which one: (how far the camera looks down - 176 - the slope of the road under the car) / 48, from 0 to 5, 4096 to the circle.
  So more of the car's top is seen just over a crest and where the view goes up at a fork, and least on the way down. On a level road it is 1, 1, 2, 2, 2, 1, 4, 3 for the eight cars. The port always showed 0, the lowest, on level roads too.
- Rule against 22,004 frames logged in MAME: 21,890 the same. The Saturn's own choice against the arcade's (yellow car, opening stage and San Francisco): 98 % the same, the rest one step beside it, for a moment.
- **Memory**: six heights of a car are too much for picture memory. HILLn.BIN (one player) and HALFn.BIN (split screen) hold them packed in work memory (convert/hills.py, squeeze()), where the car file's pictures lay after they went to picture memory.
  hill() in main.c unpacks the one that is shown into one of two places in picture memory. At 60 pictures a second the car is unpacked in one picture and the crew in the next: both at once made one picture in 6000 late with the pink car.
- **Virtua Formula** has six new heights, drawn from its model 3 degrees apart.
- **Link play**: MATEn.BIN has the other player's car from six heights and three turns; it takes the place of CAR9.BIN and of twin_pictures(). The largest cars have no room for the highest ones, so the next one below stands for them.
- Not done: the cars driven by the console are always seen as on a level road (no room in picture memory).
- **Files**: CARn, DUOn, PARTYn, THROWn, SHOWn (0 to 8) and CLOSEn change; HILLn, HALFn, MATEn are new; CAR9 is gone. STAGEnn and PAIRnn stay. 1.BIN is loaded to 0x060DE800 now (HIGH_MEM in main.c, saturn.ld, web/src/build.py).
- **The web page**: these files do not go with the program of 1.3.1 or of Link Test 3, so web/program has to change to 1.5 together with them.
- **Room**: about 1.2 KB left in 0.BIN with its variables, 400 bytes in 1.BIN, 1.1 KB in FAR.
- Tested in Mednafen: one player with all nine cars, crashes with four of them, shortened races to the goal with four, split screen, link play with two emulators, 50 and 60 Hz. One player: no picture late in 6000. Not tested: a real Saturn.

# Pulling away, as fast as in the arcade (for 1.5)

- Compared tick by tick, from GO, in MAME and Mednafen: all eight cars, automatic, accelerator held before GO. The first second was already the same in seven of them, but car 6 was
  3 % slower off the line, car 3 lost its grip again at half speed (5 % slower after 7 seconds, 10 % after 8), and all were about 8 units a tick short on the way up. Now every car is within 0.4 % of the arcade at each of the first 9 seconds.
- **The arcade's sum** (0xA163 to 0xA863, decoded): (pull * pedal >> 6) + sin(slope) / 2 - speed^2 / 65536 - 6144, all / 64. That is compared with the car's limits for spinning wheels, replaced by the car's own number while they spin, and
  half of it, and one more, goes on the speed. net_force() and gain() do just that; before, drag and slope were fitted to recordings. The slope is that of the road under the car, not vpitch, which looks 12 segments ahead.
- The revs follow the wheels by a third a tick, and by a tenth while the wheels spin (0xA9B2), so the engine sings for longer at the start. With the accelerator held before GO they stand at 0xFF00.
- The car moved a tick after GO appeared (player 2 did not wait: a tick ahead of player 1). Now both move with GO.
- **The clock** is counter / 30 rounded down (0xC701), so it leaves 40 just after GO, and shows 0 for the last second. Ours was rounded up and stood on 40 for a second. GO stays for 29 ticks, not 45.
- Virtua Formula keeps the speeds it had: ninth.py works its pull out again for the new sum. **CAR8.BIN and DUO8.BIN change**, no other file.

# The way into the car selection, and the clock that turns (for 1.5)

- **The way in**: in the arcade the camera stands close to the crowd under WELCOME!, and pulls straight back to the player's car. Logged in MAME: 62 fields still, then 24 back, the letters gone 3 fields before the end.
  Everything stands on flat ground with the horizon at line 96.5, so how far down a thing's foot is says how far away it is. That is all ring_item() needs to draw the recorded ring from closer (ring.near, 24 to 0), for
  every car, the ninth too. The sky stands still, as in the arcade. It fits the arcade's sprites to a few percent. The picture changes every other field here, every field in the arcade.
- WELCOME! (sprites 5628 to 5652, words 0x100 to 0x140) is part 11 of RING.BIN: a letter every 4 fields, five sets of colours that run along them. It lies at HELLO_TEX, behind the flag for link play.
- It comes after the title's boards, after two consoles have joined, and for player 2 of a split screen, as each player has it in the arcade. A button cuts it short and does nothing else.
- **The clock**: a digit that changes turns round: 18, 12 and 6 dots wide, gone, 6, 12, 18 and 24, two fields each, and only the digits that change. The arcade does so at the car selection, in the race and from the first
  picture on. Below 10 it has no zero in front and does not flash, as ours did. hud_clock() keeps this for two clocks (dial). The narrow digits are 540 more tiles behind the others in video memory (0x73680 to 0x77A00).
- The car selection still has no countdown. The arcade's has 20 seconds.
- **Room**: 16 bytes more in 0.BIN with its variables and 16 in 1.BIN, as some functions of the menus are compiled for size now and three variables lie in FAR. Together with "no hits from cars that are not on the screen" and the
  arcade's Dream Flying, 48 and 96 bytes are left.
- Tested in Mednafen: one player, split screen, two joined consoles, 50 Hz, cutting it short; the clock from 40 to 0, over checkpoints, in split screen, at the name entry (with a test program) and beside FINAL STAGE (only
  at 40, with a test program). Not tested: a real Saturn, a disc built on the web page.

# Link play before the car selection (for 1.5; in Link Test 3)

- The cable comes first (CALLING), then both go through the menus while they are joined (net_menu, once per field): the top line says which car the other player looks at, has PICKED, or that they are READY. The race
  begins when both are done (WAITING). If the other one goes back or the cable is pulled, the menus go back to WAITING FOR CHALLENGERS! after a second. The packets have another version (3), so Link Test 2 does not join it.
- From the arcade: the flag with the other's number on the car they took, 12 of 64 fields on, 4 off, 12 on (ring_mate), and JUST A MOMENT PLEASE (sprites 9290 and 9292, part 10 of RING.BIN). Both can take the same
  car, as in the arcade: a car file has the seven others as rivals, not its own, so its pictures come from a file of their own, MATEn.BIN (see the hills above).
- cable_open() took the console's interrupts off and cable_close() put them on again. The next cable_open() then found one waiting, and with a BIOS that does not take it the game stood still. They stay off now until the CD player.
- Little room is left: about 700 bytes in 0.BIN and 130 in 1.BIN, before Dream Flying.
- Tested with two Mednafens joined, 50 with 60 Hz: choosing, the same car twice, Virtua Formula twice, both ready and the race, going back and in again, the other one gone. Not tested: real consoles.

# Link play on real consoles (test, not released)

- The web page made it with a tick box, "Outrunners Link Test 3", until 1.5.

- **Report**: two real Saturns (PAL and NTSC-J, one with a Saroo, one with a CD-R) with Sega's own cable stay at CALLING THE OTHER ONE, most likely with 1.1. The code for the cable was the same up to 1.3.1.
- **The cause, measured with Link Test 1 on a real Japanese Saturn**: 32 bytes take 2405 steps of the timer (4.8 us) by interrupts, and by DMA asked by edge, but 1194 by DMA asked by level, which is what the game used. That is
  15 byte times for 32 bytes: each request carried two bytes, and the first was lost. The channel still finished, so the old check for a DMA that stands still never changed to edge. Mednafen, made to behave like that,
  stays at CALLING THE OTHER ONE with 1.3.1.
- **The port runs at 26240 bits a second, not 105000**: its clock is the processor's / 4, so the rate is clock / 128 / (BRR + 1). A packet takes 12.2 ms, which fits in a field. Left so, as this is the speed that was measured.
- Jo Engine's jo_engine/serial.c, tested on real consoles, uses the same port and reads and writes each byte itself.
- **Now each byte makes an interrupt** (on_byte in src/cable.c), level 15, vectors 0x60 to 0x62 in a table of our own. All interrupts of the SCU are masked while the port is open, because the blanking has level 15 too.
  The status register is written once in it: with a second write after one read, a byte to go was lost when another came at the same time (seen in Mednafen with Link Test 1).
  cable_close() puts back the table, the mask and the priority. The packets are the same as before.
- **-DLINK_TEST** shows figures in the lobby and in a race: OUT and IN bytes, OK whole packets, E bytes lost / bytes that made no sense, the last 8 bytes, P the standby register as it was found. OLD and NEW are how long
  32 bytes take to go, in steps of 4.8 us: by DMA (level, edge) and by interrupts. About 2400 is right. That part needs neither a cable nor a second console.
- Tested with two Mednafens joined, 50 with 60 Hz: finding each other, a race, back to the options and in again, the cable pulled in a race. Mednafen needed the serial port's interrupts and its real speed for this. Not tested: real consoles.

# Speeds of the crowds and animals (for 1.5, not released)

- **Whatever steps through the pictures of a model ran too fast**, at all ten goals and in the races. 0xF30D counts the model's first byte down once in each step of the arcade's game, 1/30 s; here it was taken for 1/60 s, and halves were
  rounded down. Read from the arcade's memory in MAME (object + 0x40 is the picture) at the end of a whole race to each goal, in screen refreshes at 60 Hz for one picture:

  | At the goals | Arcade and now | 1.3.1 |
  |---|---|---|
  | Crowds at every checkpoint and goal (0xA8), beside the road (0x72), China (0x182, 0x184), Kenya (0x256), part of Russia (0x241) | 8 | 4 |
  | Japan (0x192), Switzerland (0x178) | 6 | 2 |
  | The rest of Russia (0x242) | 16 | 8 |
  | What crosses behind: Australia (0x230), Ocean Tunnel (0x3A2) | 6 | 3 |
  | Hong Kong (0x3A3) | 12 | 6 |
  | Northern Europe (0x3A0), Spain (0x3A4, 0x3A5) | 8 | 4 |

- How: waving_model() in convert.py gives an object the arcade's count itself (one of 8 is stored as each picture twice with 4), and draw_mover() no longer doubles the time. Things that run in the traffic lists have their count in the last byte
  of VView: cyclists 8 refreshes (they had 4), the other animal in Kenya (0x71) 6 (4), elephants, camels and reindeer 4 as before. Animals that cross or walk along the road (0x12BAE, 0x12CAA, 0x12DB7, 0x12EA2) were twice too fast too.
- How far they walk in a step (22) was right. So are the lights that change colour, one step for each entry.
- STAGEnn.BIN and PAIRnn.BIN are different. An older program can use them, but needs the new src/main.c for what crosses and for the cyclists. web/program has not been built anew.
- Room: 0.BIN, 1.BIN, .bss and .far are as long as before.
- Tested in Mednafen: the crowds at all ten goals at 60 and 50 Hz (30 steps a second in both), Russia and Kenya in split screen, by comparing each picture with the one before. The cyclists were seen, but they and what crosses were not timed there.
  Not tested: a real Saturn, link play.

# After 1.3.1, not released

- **DREAM FLYING from the goal on.** The arcade plays its music code 0x10 when the car crosses the goal, shows the name, and lets it play through the finish scene, the map and the name entry; code 0x1E ends it as
  the best times come (logged in MAME, two finished races; 0x0B, MEANING OF THE LIGHT, is only for the map after GAME OVER). Here the race's song went on to the end of the scene, and the map and the name entry always had 0x0B.
  Now it is SONG39.PCM (T_GOAL; M10 in record.py, convert_radio.py: a round of 23.700 s, six of them) and line 20 of ticker.bin. In split screen it starts with the first car at the goal. L and R change nothing after that.
  The sound test calls it DREAM FLYING, ARCADE. The Mega Drive's DREAM FLYING is still choice 14.
- **GAME OVER** no longer stops the song, as in the arcade; it plays until the map's music begins.
- **A song plays on while menu() loads** (song_stays): read_beside() in cd.c lets files and the song take turns, as in a race. cd_sectors() remembers where the files of its list are, so cd_load() does not look through the folder for
  each one. From the end of the scene to the map: 16 s in Mednafen, 21 s in 1.3.1.
- **A new song while the one before was still being read** got up to two sectors of the old one, and skipped as many of its own seven seconds later (90 ms). song_from() disconnects the drive first.
- Tested in Mednafen, with the sound recorded and compared with the song files by program: one player and split screen from just before the goal to the best times, no clock left on the first stage, TITLE SCREEN in the pause after the goal,
  the Mega Radio Station before the goal, quick song changes at the start, the sound test. The web page's jobs for SONG39.PCM and ticker.bin ran in Chromium. A whole race that drove itself to Kenya, and one that ran out of time in Hong Kong, too.
  Not tested: a real Saturn, MiSTer, link play, 50 Hz.
- Left: 1368 bytes in 0.BIN and 424 in 1.BIN.

# Outrunners 1.3

- **Room**: 1.BIN is loaded to 0x060DF000 now (HIGH_MEM in main.c, saturn.ld, web/src/build.py), 4 KB lower, in what was free behind the sprite lists. Some functions of the menus moved there from 0.BIN. Left: 1884 bytes in 0.BIN
  and 516 in 1.BIN.
- **A, B, C and Start** (new in 1.3.1): Sega's soft reset. pad_take() sees them go down on one pad (reset_asked). In a race, also paused, the title comes next, as with TITLE SCREEN in the
  pause; anywhere in menu() cd_player() leaves for the console's CD player through the address at 0x0600026C (SYS_EXECDMP). A Saroo's firmware (game_load.c, read_1st) puts its my_cdplayer there
  when it starts a game, which hooks the CD player so that Start leads to its own menu. It has no documented way straight to that menu. If the address is 0 the console is reset by the SMPC (0x0D).
  Presses while something loads are not seen. Options changed since the last race are not saved, and a name being entered is lost.
  Tested in Mednafen with a stand-in for the CD player: title, race, pause, split screen from pad 2, demo race, a drive that had reached San Francisco, and a new race afterwards. A test disc with it works on a real Saturn with a Saroo.
- **Pads at 50 Hz**: when the next picture has a step of the game too, the pads are asked at the end of this one. Before, the program waited 5 ms for them, and split screen lost 6% of its pictures in Kenya. Now none.
- **Braking with a pedal** locks the wheels only when the car slows by more than 448 a tick, and they grip again below 576 (0xA87A, 0xA9D3). The brake button of a pad always locks them.
- All of it together was tried in Mednafen: the same race at 50 and 60 Hz, the same movements of a 3D pad at both, a wheel with manual gears, a pad and a wheel in split screen, the finish scenes, and the web page's disc, whose files
  are those of 1.2 but for 0.BIN, 1.BIN, BOARD.BIN, POSE.BIN, TRACKS.BIN and STAGE09, STAGE16 and STAGE27.BIN.
- **The close-up map after a race** that ended on the fifth stage before the goal scrolled past the edge of its picture, up to 30 pixels, and the other side of the world showed there (1.2 too).
  The view was held only after a finish. In the arcade it is held either way: MAME gives x 175 going west and 832 going east as its last middle, and 842 on the top road east, which begins there.
  Tested in Mednafen: Kenya and Russia before and after, Northern Europe and Australia; every route, finished or not, by running close_walk() on a PC.
- **Grass in Switzerland and Germany**: sand-coloured slabs lay on the grass in both Switzerlands (stages 9 and 27) and in Germany after the first of them (stage 16). Every other strip of
  the road has two rows of colours of its own for the grass (0x1130 and 0x1140 in the arcade's palette memory), and data/arcade.npz still has the opening stage's sand there for these three. In the
  arcade they are green on the way in from either side (logged in MAME), the same as in the other Germany (stage 17). make_ref.py now takes them from there. Only the colours in STAGE09, STAGE16 and STAGE27.BIN change.
  In the other 28 stages the two kinds of strips were compared by program and match. Tested in Mednafen: the three stages, the way from Niagara Falls into Switzerland, and Switzerland in split screen.
  Not tested: a real Saturn.
- **50 Hz consoles (PAL)**. 1.2 took every field for 1/60 s, so on a 50 Hz Saturn the driving, the race clock, the lap times and the menus ran at 83% of their speed (measured in Mednafen: 0.832).
  Only the music and the voices were right, because the sound chip has a clock of its own. Bit 0 of the VDP2's TVSTAT says which kind of console it is; video_init() reads it into `pal`.
  - The race counts in 1/300 s now: a field is 5 of them at 60 Hz and 6 at 50 Hz, a step of the game is 10 (`due`, STEP, UNITS). At 50 Hz there are 3 steps for 5 pictures, so each picture is
    another part of the way between two steps: halfway() works with tenths of a step (`behind`), and at 60 Hz that is always 0 or 5, as before.
  - 30, LOCKED (and link play) is 25 pictures a second at 50 Hz, also drawn between the steps. The options say 50 and 25, LOCKED there.
  - The menus, the map, the name entry and the records count one more field after every fifth (menu_more). The title's cars, sky and road move by 6/5 of a step for each picture.
  - swap_fast() has more time: a blanking is 89 lines, not 39. thin_out() allows a fifth more dots. The timer runs at 208496 Hz there, not 209955 (say_step).
  - The picture keeps its 224 lines, so there is a border above and below it on a 50 Hz television.
  - Tested in Mednafen set to Europe and North America: a race that drives itself gets to the same segment with the same time left after 71.3 s on both, and every stage of a whole race takes as long
    to about 0.1 s where the car does not crash in only one of them. Also split screen, 30 locked, the finish, the map, the name entry, the records, two demo races, the song's speed, and link play between
    one console of 50 Hz and one of 60. The 60 Hz pictures are those of 1.2, but for a single line in 4 of 983, where text or colours change while the line is drawn. Not tested: a real 50 Hz Saturn.

## 3D Control Pad and Arcade Racer

- **What they send** (Sega's STN-38 and STN-43). Arcade Racer: kind 13h, two bytes of buttons and the wheel, 0 left, 127 middle, 255 right. Its paddles are Up (left) and Down (right), left and right are pressed from 15 degrees on, it
  has no L or R, and no pedals. 3D Control Pad with the switch at the circle: kind 16h, two bytes of buttons, stick across and down (128 in the middle), right trigger, left trigger (0 to 255). Its triggers press L and R as well, so
  those must not change the song. With the switch at the cross it says it is an ordinary pad (02h). Before this, the wheel's paddles were accelerator and brake.
- **What the arcade does with its own** (0xA0A0, then 0xA1A3 to 0xA264): the wheel goes through a table of 32 steps for each car, first pointer in the lists at 0xADCC, with no delay. The accelerator goes through 0xABCB: -32 (engine
  braking) up to 127, 0 at a quarter of the way. The brake goes through 0xACCB, the same without the part below 0, times the car's own strength (0x1C in its list), and while it is down the accelerator counts as 0.
  Tyres slide when speed times turn passes 0x20 in the list. All this is in main.c now (wheel_want, pedal, sliding, drive_force), for these two controllers only.
- **PLAYER 1 and PLAYER 2 in the options**: for an ordinary pad, gears on Y, Z and song on L, R as before, or the other way round (swapped[], in pad_race; bits 2 and 3 of save.pad). PLAYER 2 is only there with a split screen. With one of
  the two controllers above the line says its name and cannot be changed. The best time of Saturn Mode moved from row 20 to 22 to make room. On the wheel X is the next song and A the one before.
- **An ordinary pad drives exactly as before**: the same presses gave the same speed, place and turn in 1019 pictures of 1.2 and of this. Its brake button is stronger than the arcade's pedal (900 a tick; the
  arcade's yellow car has 400, the pink one 200, the most is 990). The triggers, the 3D pad's B and the wheel's Z and Y have the arcade's strength.
- pad_race() turns the buttons of both into those of a pad, for races only. In the menus pad_take() makes a cross of the stick. The words beside the start lights name the buttons of the controller that is plugged in.
- Compared by playing the same movements into MAME and Mednafen (blue car, automatic): 44163 in the arcade and 43810 here after 8 seconds, 20622 and 19908 after a long brake, and the same swings from side to side.
  Mednafen's 3dpad.cpp and wheel.cpp were given a list of positions for each picture for this. Tested there: menus, one player, split screen with one of each, manual gears with the paddles, pause, songs.
  Not tested: a real one of either, a wheel or stick with a worn middle (play: 11 of 128 for the stick, 8 for the wheel, which is the arcade's), link play.
- The boot header names the two controllers as well (E and S).

## Driver poses at the car selection

- When automatic or manual is chosen, both boards slide 160 dots aside in 20 fields, as in the arcade, and the two people of the chosen car stand beside it. The man in the red shirt leans on the car with a hand
  on his hip (automatic), or holds his cheeks while his cap jumps off his head, a new picture every 8 fields (manual). Recorded from the arcade for all eight cars and both gearboxes.
- Nothing covers it for 63 fields, a little over a second: the slide, three jumps of the cap, and a quarter of a second more (POSE_TIME in src/main.c). Then the options come over it, and the scene stays behind them.
  Start, A or C skips the wait and B goes back to the boards. The lettering at the top goes away, as in the arcade. The arcade's WAITING FOR CHALLENGERS is left out.
- POSE.BIN is new (convert_pose.py): two pictures for each car, the arcade's own in their own colours. BOARD.BIN has the three new pictures of the man.
- Virtua Formula has a driver with his helmet under his arm and a mechanic with a checked flag. The arcade has nobody for this car, so they are modelled in poses.py, in the colours the two have on the name entry's
  certificate.
- Memory: POSE.BIN lies at STAGE_MEM + 0x63800, right behind the best times' pictures (STILL_FILE, moved closer together) and up to SAYB.BIN. It is 42516 bytes, and 43008 is all there is.
- Player 2 has the gear boards and the pose too, after picking a car, with the second pad and in the yellow shirt; then the race loads. Until now player 2 got player 1's gears. In the arcade each player chooses as
  well, on a screen of their own. In a race `gear` says it for each car: 0 is automatic. The choice is kept in bit 7 of save.pad, which older discs leave alone.
- The announcer's line about Sega (SAY_GEARS, 2.64 s) is no longer cut off by the loading screen. menu() waits for say_step() to say that nobody speaks (`leaving`), with the scene moving and uncovered; Start, A
  or C once more skips it, and B still goes back. In split screen it is said once, when player 2 has chosen the gears, and the race follows about a second after the pose. The arcade also says it once, after the
  choices, and lets it run until the race comes. In one player it still comes after the car's name; 1.2 cut it there too if the race was started quickly. Virtua Formula has no name line, so its Sega line comes
  at once. Link play waits for it too, in the lobby: each console says in its packets whether its announcer still speaks (F_TALK), and both leave when both are silent, 15 fields later, so within
  about 0.3 s of each other as before. Start, A or C cuts one's own short. A console that hears nothing for 60 fields goes back to calling, as the other player may have gone back to the options.
  Tested with two Mednafens joined: 60 with 60 Hz, 50 with 60 Hz, cut short, and back to the options and in again. Not tested: a real cable.
- The page's list of files and converters (web/jobs.js, web/worker.js) knows POSE.BIN.

Tested in Mednafen: all nine cars with both gearboxes; back from the pose and from the options; split screen with all four mixes of gears, with changing up in the race and going back from every step; after the records between the demos and after a race, whose files lie next to POSE.BIN in memory.
Where the red-shirted man does not cover them, the sixteen arcade people match MAME's picture to the dot. Not tested: a real Saturn.

# Outrunners 1.2

The 60 pictures a second and OUTRUN48's billboards (both below) in one program.

- **Who plays is asked first**: Start on the title opens SINGLE PLAYER, SPLIT SCREEN and LINK PLAY, then comes the car selection. PLAYERS is gone from the options. The last choice is
  marked, and kept in the save file as before (save.two). B goes back one screen, from the first car to this choice and from there to the title. With split screen player 2 still picks a
  car after the options, and the link cable still has the courses with forks and 30 pictures a second only.
  The boards lie over the moving title (mode_draw), so no register of the VDP2 is set differently. Their letters and the two cars come from IDLE.BIN, which is read
  with the menu for this and copied to 0x1800 in VDP1 memory, between the lists of the menus (192 commands at most) and the pictures of the car selection.
  Tested in Mednafen: all three choices, going back from everywhere, one race start each in one player and split screen, the call for the other console, the demo race, and the title after a
  race and after a name entry. Not tested: a real Saturn, a real link cable.
- **CLOCK has MEDIUM between EASY and ARCADE**: the clock runs at half speed on the roads between stages. The time for each stage is the same in all three. Those roads take 9 to 12 seconds
  each, so ARCADE loses that, MEDIUM 4.5 to 6 seconds and EASY nothing. In the save file (save.easy) 0 is still ARCADE and 1 EASY, and MEDIUM is 2.
  With the link cable each console keeps its own clock and its own setting, as before.
  Tested in Mednafen: the choice both ways round, and a race that drives itself on each of the three with the clock logged at both ends of every linking road; MEDIUM in split screen over the
  first one. A real Saturn keeps the setting in its backup memory. Not tested: a real link cable.
- **Name entry: colours change in the blanking**. The evening's next colours (three times a second) were written after the pads had been read, which takes the whole blanking, so
  they reached colour memory in lines 9 to 11 of the picture (measured in Mednafen). A real Saturn most likely shows stray dots then (no source found for it), which would be the flickering line seen on one; emulators do not
  show it. menu_press() now writes them while the pads answer, in lines 224 and 225. On a real Saturn the line is gone with this. The map after a race still changes colours inside the picture (map_light).
- The pause screen no longer shows the figures. `python3 build.py --counts ...` (or -DCOUNTS) brings them back for tests.
- The second build of the 60 pictures a second ran on a real Saturn (Japanese, from a Saroo; the whole Saturn Mode, driving itself): 78209 of 78983 in time, 99.0%. The first had 96.7%.
  The processor was late 105 times, the sprite chip 669 times, most in South America (158), Switzerland (115), the Grand Canyon (77) and Northern Europe (66).
- Mednafen comes close to that with 240/256 more time for each dot and time for the dots that are skipped when a sprite is made smaller. thin_out counts those dots and the lines of a sprite now, and BUDGET is
  170000. With that setting there are 229 late pictures instead of 308 of 11925, on 8 stages with many.
- The small TURN THE IGNITION KEY of the records and the car portrait stayed on the title and the player choice if Start came while it was lit. It is wiped now (row 22, in menu).
- **thin_out also works in split screen**, for 90 pictures after the sprite chip was late: the processor has no time to look at every picture there. Saturn Mode with two cars driving
  themselves up to the sixth stage, same setting: 12617 of 12889 in time, 97.9%, instead of 12521 (processor late 113 times instead of 40, sprite chip 159 instead of 328).
- Link play in two Mednafens joined together: the choice in the menu, the connection, a race into the second stage until the time ran out, pause and carrying on from either side, and
  what is shown when the other player leaves. FPS shows 30, LOCKED there. This was with the build before the change for split screen.
- Player 2's auto-drive in the second Ocean Tunnel (see OUTRUN48): the car runs into other traffic, as player 1's does there and in other courses. Both drive on afterwards.

# 60 pictures a second (test, on a branch of its own)

Second build, after the first one ran on a real Saturn (Japanese, from a Saroo; all 31 stages of the Saturn Mode, driving itself): 79065 of 81771 pictures were in time, 96.7%.
The sprite chip was late 2512 times, the processor 253 times. Mednafen alone had promised 99.95%: a real VDP1 needs about 1.5 times as long for its dots. Two settings in a patched
Mednafen lie on both sides of the console: 180/256 more time for each dot (2.9% late with the first build), or 150/256 more and time for the dots that are skipped when
a sprite is made smaller (3.9%).

- **FPS in the options**: 60, or 30 LOCKED, which draws as OUTRUN47 does. Kept with the other options (bit 1 of save.pad). Link play is always at 30.
- **The swap may come late** (swap_fast): the buffers swap at the end of the blanking, so the sprite chip has until shortly before that, about 2 ms more. The next list (send_picture) and
  the tables for the lines wait in places of their own in video memory, so nothing has to be copied in the blanking.
- **The blanking clears** the upper 160 lines of the buffer if the sprite chip is done before it. The list then clears only the rest.
- **thin_out**: if a picture has more dots than the chip can do in time (BUDGET), every other one of a row of cliffs or trees is left out, but only where the one before and the one
  behind cover nearly all of it. Only at 60, and not in split screen.
- **Pause counts the whole race** now and no longer starts again at each pause. Under the totals are the four stages with the most late pictures.
- What lies behind the sprite lists (.far) begins at 0x060D8000 now, 16 KB more.

| Late pictures in Mednafen | first build | second build |
|---|---|---|
| Harsher setting, start of each of the 31 stages | 3.9% (3600 fields each) | 0.19% (3000 fields each) |
| Milder setting, Saturn Mode up to stage 29 | not tried | 55 of 75074, 16 of them from a mistake at the start that is gone now |
| Milder setting, split screen, up to the third stage | not tried | 17 of 9039 |

Not tried: this build on a real Saturn, link play.

## The first build

New since OUTRUN47:

- **60 pictures a second in a race**, in one player, in split screen and in the demo races. Link play stays at 30: it could not be tried here.
- **The game itself still counts 30 steps a second**, so speeds, clock, traffic and every timing measured from the arcade stay as they were. Every other picture shows the cars,
  traffic, moving figures and the view halfway between the last two steps (keep_places, halfway in src/main.c). `due` in game() counts the fields that the game is behind. If a picture
  is late, the next one catches up, so the game does not run slower. Animations, sprite colours and the text on the screen still change 30 times a second.
- **Where the time came from**: the pads are asked in one field and read in the next (pad_ask, pad_take: 2.3 ms of waiting saved), and the music is copied in the fields without a step.
  The second SH-2 and extra memory are not used.
- **Pause shows how it went** since the last pause (the whole race in the second build): pictures shown of those there was time for, then how often the processor (CPU) or the sprite chip (VDP1) was late.
- game_step and what it calls are compiled for size, to make room (no longer in the second build).

Measured in Mednafen 1.29 with its full cache emulation: the car driving itself among seven rivals, about 35 seconds from the start of each of the 31 stages. The numbers are the lowest and highest stage.

| | OUTRUN47 | this |
|---|---|---|
| Time for one picture | 33.4 ms | 16.7 ms |
| Processor, middle | 9.3 to 12.0 ms | 6.6 to 9.5 ms |
| Processor, 95 in 100 are below | 14.2 to 17.1 ms | 10.0 to 13.0 ms |
| Sprite chip, 95 in 100 are below | 5.2 to 11.5 ms | 5.1 to 11.5 ms |
| Late pictures | none | 32 of 64871 |

- 21 of the 32 are the sprite chip's, in Japan (stages 11 and 23). A whole race in split screen had 58 late pictures of about 15600, most of them in the opening stage and Ocean Tunnel.
- The car's place on the road was compared with OUTRUN47 field by field on all 31 stages: no drift.
- Also tried in Mednafen: a whole race in one player and one in split screen, big crashes, the goal and its party, pause, menus, a demo race. Not tested: a real Saturn, MiSTer, link play.
  The emulator's times are only close to a real console's.

# OUTRUN48

New since OUTRUN47:

- **The billboards before a checkpoint in Saturn Mode** show the course that comes next, the same picture on both sides. Until now they were left out there, except in Ocean Tunnel, whose
  boards stand further from the road and still showed the arcade's two courses. The ten last courses have no billboards in the arcade. In Saturn Mode nine of them now do; Kenya, the last of all, has none.
- Five-stage races keep the arcade's two different billboards. Their part of the course files is the same to the byte.
- How: convert.py puts the next course's picture (AFTER, the same order as course[].after) behind the course's other pictures, and writes a list of places in the course file and what to put there (section
  "tour"). The program goes through that list when it loads a course in Saturn Mode (next_boards() in main.c). convert_two.py does the same for the split-screen pictures. Objects with both 0x10 and
  0x20 in their flags stand there in Saturn Mode only.
- Course 19 has little room left, so its billboard is drawn from the half-size picture.
- 1.BIN has 108 bytes left before its limit (0xC000), and the program 120 before the stage's memory.

Tested in Mednafen: all 30 changes of course in one player and in split screen, with a test program that jumps to the end of each course; one five-stage route beside OUTRUN47; the whole disc started from the menu
in Saturn Mode, in one player and in split screen. In two of the long split-screen runs player 2's auto-drive crashed in the second Ocean Tunnel, and not when started from there, with this disc or OUTRUN47. The cause was not found.
Not tested: a real Saturn, MiSTer, link play, a disc built on the web page.

# OUTRUN47, given out as Outrunners 1.1

New since OUTRUN46:

- **The clock's black edge**: the arcade's digits are 17 dots wide and stand 18 apart. Ours were cut to 16 to fit two cells of the text layer, which took the black edge off the left side
  of all but the 1. They now have three cells each, at the arcade's places (143 and 161 across, 8 down). Their 180 tiles lie behind the coloured letters in video memory (CLOCK_CHR) and are
  numbered in order, so HUD.BIN needs no cells for them: the part of it that stays in memory must not pass 0xBC0 bytes (map_under is behind it).
- The last E of FINAL STAGE shares its cell with the edge of the clock's first digit. It has tiles of its own for each tens digit (E_CHR).
- Nothing else is different from OUTRUN46. The STAGE and LAP signs, the lap time's digits, the speedometer and AUTO were compared with the arcade in MAME and already matched.

Tested in Mednafen: the clock in one player and split screen, over a checkpoint, flashing below 10 and at 00. All ten digits match the arcade's to the dot. FINAL STAGE was looked at in a test program
that shows it in the opening stage. Not tested: a real Saturn, link play, the clock of the name entry, a disc built on the web page.

# OUTRUN46

New since OUTRUN45:

- **The picture on a real Saturn**: regular stripes over everything and a torn background, on every screen (issue 1). The cause was the table of who may read the VDP2's
  video memory in each of the eight steps of a cycle (registers 0x10 to 0x1E). A step for the processor has to be one in both halves of bank A or B, and the step before its first one
  has to be free in both (VDP2 manual, 3.3). In bank B the processor had steps in which the other half was read for the background's map or for the text, and nowhere was the step
  before free. The emulators we use do not show this. Changed in video_init, loading_open and menu in src/main.c.
- Nothing else is different from OUTRUN45.

Tested in Mednafen: title, best times, car selection, options, loading screen, and driving through the opening stage into the first stage, in one player and in split screen. On a Japanese Saturn with a Saroo a race runs well
and the garbling is gone. Not tested: the course map, link play, MiSTer.

# OUTRUN45

New since OUTRUN44:

- **Virtua Formula, the ninth car** (see virtua-formula.md). Selectable from the start: one press left from the first car. Own engine, portrait, crash, pit crew ending (PARTY8 and SHOW8 as of 21:54, the crew faces the car), map, name entry and small car. On the title screen Left, Right, Left, Right, B, C, A plays the Mega Drive game's jingle and nothing else. No announcer or radio line for this car. No picture of it as a computer rival or over the link cable.
- **One player always gets the winning ending**: without rivals the place still started at 8 (game_reset in src/main.c).
- **Santa** at Northern Europe's finish: a crossing figure can have several pictures (moving_parts in convert.py, Mover.leady is how far each is to the side). The same for the bullfighter's cape in Spain, where the bull now runs behind the bullfighter. Not done: the arcade's sound code 0x49 during the sleigh's flight.
- build.sh takes a third argument, the 32X game's ROM, only needed to make the ninth car's files again.

Tested in Ymir: whole five-stage races with Virtua Formula in one player, and split screen with Speed Buster, on the easy clock (before the last changes to Spain's finish and the pit crew's pictures, which were tested by themselves); this car's ending in one player and split screen; a demo race with it; the jingle; the finishes in Northern Europe (one player, split screen) and Spain (one player). Not tested: link play, MiSTer, a real Saturn.

# OUTRUN44

New since OUTRUN43:

- **Name entry as in the arcade** (convert_name.py, NAME.BIN, name_* in src/main.c). After the map: the certificate by the road, day turning to sunset, the crew of your car, cars passing, and the circle of letters that comes down and tilts. Left/right turn it, A, C or Start takes a letter, B or the left arrow takes one back, ED ends. 20 seconds, as in the arcade. Timing, places and colours measured from MAME, field by field.
  - It appears if the time is among the best eight or is a course record. Not after auto drive, and not after Saturn Mode.
  - Split screen: player 1, then player 2 (PLAYER 1/2 is ours, the arcade has a cabinet each). Either pad works.
  - Then the BEST TIMES table for 8 seconds with the new rows marked, or until a button is pressed.
  - The arcade's sound for the first letter is not on the disc (no room in SOUND.BIN): the horn of the second is used.
- **Race text like the arcade**: PRE-STAGE yellow, stages 1 to 4 an orange number, FINAL STAGE red, lap time white while running and yellow after a checkpoint and the finish, TOTAL TIME yellow; level with the STAGE and LAP signs.
- **Split screen, end of a race**: if one player had finished and the other ran out of time, the race ended 4 seconds later, in the middle of (or before) the celebration. It now waits for it (out_of_time in src/main.c).

Tested in Ymir: name entry in one player and after a split-screen finish (two names); a split-screen finish with either player out of time; whole five-stage races on the easy clock in one player and split screen. Saving: Yabause ("TIMES SAVED"). Not tested: link play on this disc, MiSTer, a real Saturn.

# OutRunners Saturn test: endings compared with the arcade

`OUTRUN43.cue` + `OUTRUN43.bin` is the disc (both are inside OUTRUN43.zip). Keep them together and open the .cue in a Saturn emulator.

Title screen: Start or A. Car selection: left/right, then Start or A; B goes back. Then the two boards: left automatic,
right manual, Start or A. Options: up/down picks a line, left/right changes it (course, clock, song, players), A on SOUND TEST opens the sound test, Start begins the race. With split screen, player 2 picks a car next, with the second pad.
With the link cable, pick "2, LINK CABLE" and start on both consoles: they find each other and load the race.

In the race: left/right steer, A or C accelerate, B brake, Z/Y change gear up and down, L/R change song at any time, X, Y and Z held together auto-drive,
Start pauses (up/down picks CARRY ON or TITLE SCREEN, then A; Start carries on).

New in OUTRUN43
- Endings: endings-won.mp4 (first place) and endings-lost.mp4 (second place) show all eight cars, the arcade on the left and this disc on the right. All 16 scenes were also
  compared by program: the same pictures and colours. Changes: the car is shown as it stops (PARKED, parked_picture() in convert_party.py), Bad Boy drives on to
  the road block (script event 4, DRIVE, rolling()), and each part of a figure takes its own colours (green and beige cloths were wrong).
- TOTAL TIME is shown with Congratulations!. Kangaroos and other animals cross behind the finish in stages 21, 22, 26, 28 and 29 (PACES). They never appeared before.
- Australia's sunset has 14 more colour steps, up to the finish (ref/scene21.npz).
- Ocean Tunnel: the fish overhead were read from the wrong picture window near the end of the stage (shoal, convert.py).
- Northern Europe: the aurora, and the lights on the Christmas trees (LIGHTS in convert.py, draw_lights()).
- The song freezes on the pause screen and carries on from the same place (music_pause(), stream_pause()).
- Checked in Ymir: whole five-stage races with two cars, a pause, a split-screen race to the third stage and a split-screen ending. Not checked: link play, MiSTer.

New in OUTRUN42
- COURSE in the options: FIVE STAGES, or ALL 31 IN ONE DRIVE (ARCADE MODE and SATURN MODE since OUTRUN43), for one player and split screen (not for the link cable, whose messages only know forks). The order is
  the opening stage, the 15 courses eastbound, then the 15 westbound, each side by its depth (course[].after and .at in main.c; tour, TOUR, ENDS()).
- Both sides of a fork lead to the same course. The picture signs before it are left out (until OUTRUN48) and the screen says what comes next. The goals of the ten last stages are
  driven through: their crowd and party end 240 segments past the goal and the linking road takes over there. Only Kenya, the last of all, has its finish.
- The clock works as always: every course adds the arcade's own time for it and what is left is carried over.
- The best time is kept in the save file (Save.tour, one for both clocks) and stands below the options. Old save files still load. No map and no table after it.
- Test flags: HOP=n hops from the start of every course to n segments before its end, HELPED_OK=1 lets auto-drive set times.

New in OUTRUN41
- While the race loads, the portrait of the chosen car is shown with LOADING at the bottom right, and its small picture drives along the bottom over the word as the
  loading goes on (two in split screen). convert_load.py, loading_open() and the functions after it.
- Every ending ran at twice its speed: the arcade's scripts count thirtieths of a second, not sixtieths. A figure that waits is also no longer taken away (event 2
  of the scripts), which had removed the Smooth Operator's legs. All eight cars, first place and other places, were compared with the arcade picture by picture (times
  and pictures match); all ten final stages were watched to the end.
- Snow, crowds and hair went by the race clock, which stops at the finish. They have a clock of their own now (beat).
- A car that starts from a standstill sways with spinning wheels, as recorded in the arcade for each car (ref/start/sway.json, sway() in convert_car.py,
  swaying() in main.c; capture/brs.lua). It ends when the accelerator is let go. The orange car never does it and the pink one only shakes, as in the arcade.
- Split screen: 1st and 2nd at the bottom left as in the arcade. When the lead changes the sign comes three times at twice its size and then shrinks (draw_place(),
  timed from capture/tw2.lua). Link play still shows POS in text.
- Player 2 picks a car with the second pad, and the driver beside it stands on the other side in a yellow shirt (ring_driver()).
- What the tyres throw up can be drawn turned over in the arcade (bit 6 of the picture's command); that was ignored, so the water in Hawaii was the wrong way round.
- Elephants (Kenya) and cyclists (China) were twice the arcade's size (its byte 0x44 is 0 for them).
- Animals that belong together set off together, so that a reindeer no longer ends up in the sleigh behind it when you arrive slowly.

New in OUTRUN40
- A cloud comes from under any car that gains more than 160 units of speed in a 30th of a second without spinning its wheels (0x7979 sets it, 0x9A19
  draws model 68). It belongs to speeding up, not to turns, and to all eight cars. squat_step(), draw_puff(). Its last picture is off the screen here and left
  out. Split screen has no room for its pictures and shows the wheels' smoke at the same places.
- The car leans back when it speeds up like that: the horizon sinks (0x7938) and the view stays behind for a moment, so the car gets smaller, 67 dots wide instead of 79 (0xA667). After braking the wheels go on slipping first (0xA89E). Hard braking does the opposite.
- Smoke in a slide is the arcade's smaller cloud (model 60: the same pictures at three quarters of the size). The arcade shows the tyre of only one side
  for the car of index 6, which goes round bends on two wheels. That is not copied.
- Every car has its own view: the camera looks down by 232, 240, 272, 272, 272, 256, 400 and 320 of 4096 (0x208018, logged). It was 272 for all.
- The background scrolls as logged in the arcade on steep roads, and its empty rows at the bottom are filled with the rows above, upside down. They showed as a
  thin black strip at the opening stage's first dip.
- The car of index 6 makes no smoke at the start, because it never spins its wheels there.
- smoke-and-dust.png: all eight cars, arcade above, this disc below.

New in OUTRUN39
- The high beeps in crashes: effects 12 to 15 lie almost wholly in sound memory 0x30000 to 0x3FFFF, and no other effect does. The likely cause is that
  the console's start-up jingle leaves the sound chip's effect processor (DSP) running, and it keeps writing its echo there. sound_init() now clears
  that processor's program. An imitation of the fault (build with -DECHO, and -DNO_ECHO_FIX to leave out the fix) gave steady beeps, and none with the fix.
  There is no real console BIOS here, so it is not proven on one. The skid is back at its full volume: it was not the cause.
- Voice 12 is the announcer's welcome at the car selection. The arcade plays its voices from the sample bank of the music loaded last, and the recording
  was made with the wrong one. Four of the radio presenter's lines and the second half of his lines about the cars had the same mistake. All were recorded
  again (rec w1 to w4 in record/voices.sh). The 28 single-shot effects were compared with new recordings made after a race song, and are right,
  but for three (see the next line).
- Sounds 30, 32 and 36 of the sound test (arcade 0x44, 0x45 and 0x48, one each in the finish scenes of Mad Power, Smooth Operator and Bad Boy) had that mistake too. Their samples
  0xB8, 0xB9 and 0xBC lie in the bank that music sets. At the finish the arcade plays music 0x10 first, which sets bank 4; a race song leaves 2, 3 or 5. Job fx5 in record.py plays 0x10 before them.
- The Road Monster's smoke and dust are 7 lines lower (3 in split screen).

New in OUTRUN38
- Eight songs from the Mega Drive version, after MEGA RADIO STATION in the song choice and with L/R in a race: MEGA DRIVER, TRAVEL SEAWARD,
  DREAM FLYING, MEGA DRIVE TITLE, CAR SELECT, MODE SELECT, FINISH and STAFF ROLL. Files SONG30.PCM to SONG37.PCM.
- The sound test has them too, with BEGINNER START (SONG38.PCM, 13 seconds, plays once), and shows the names of the music.
- They were recorded from the Mega Drive game's sound test with record/mega.sh and packed by convert_mega.py. The songs themselves are in
  ../../saturn-mega-drive-music/songs, not in this folder. The original stereo is mixed to one channel, like the port's other songs.

New in OUTRUN37
- Sound test, in the options after the car selection. Up/down picks EFFECT, VOICE or MUSIC, left/right the number, A plays, C stops, B goes back.
  Crash sounds: 10 bounce, 11 light, 12 hard, 13 skid after a hard hit, 14 big crash, 15 skid after a big crash. Tyres: 03 and 04.
- The three high beeps heard in crashes on a MiSTer: cause NOT proven. The arcade plays the same sounds at the same moments (capture/crash3.lua), and
  a simulation of the MiSTer's sound chip (scsp_sim/, needs that core's source) played them all correctly. Best guess: the skid after a hard hit
  (arcade sound 0x26), with three loud peaks near 1,250 Hz. It is half as loud now.
- The engine went on after a race because nothing switched it off before the map. sound_quiet() does now.
- Title: sprite flag 0x40 (mirrored) was dropped by convert_title.py, so all cars drove backwards.
- Split screen and link play: the next stage is joined ahead of the leader, and the player behind had to drive the whole gap on plain road.
  That player is now brought up to 48 road segments behind once the stage is loaded. So the gap shrinks to under about two seconds at each new stage.

New in OUTRUN36
- The dividers before a checkpoint and the red arrows behind it no longer crash the car. The arcade gives them hit type 3 (handler 0x12ACF, test
  0x122E3, reaction 0x7D38): 15 fields of driving as if off the road. So the car slows and rumbles. The loss of speed was measured in the arcade
  (capture/bump.lua). The barrier on the closed side and the post under the checkpoint sign are ordinary obstacles there, and still crash the car.
- The tyre squeal was a loop of 0.8 seconds, cut where its note stands still, so it was one shrill tone. It is 2.1 seconds now, which is
  how long the arcade's takes to come round, and a little quieter. It is heard when the wheels spin, often after a crash.
- Gaps in pictures: sprites drawn with flag 0x100 use colour 15 as a colour, not as see-through. The endings, the crew thrown out in a crash and
  the turned ignition key were read without that flag. All other pictures were compared with the flags in the arcade's program and recordings.

New in OUTRUN35
- MiSTer: OUTRUN34 could take minutes to load a stage and leave songs silent or skipping. The CD block's selector commands (0x30, 0x40 to 0x48)
  work on after they have answered, and the next one is turned away (status 0x80) until the ESEL flag is up. The song reader did not wait or
  ask again, so the sectors went nowhere. It does now. If a file still gets nothing for about six seconds, the song waits and the file goes first.
  Confirmed on a MiSTer. It was reproduced in Ymir with a changed disc drive (source/ymir): commands turned away for 0.7 ms and 7 ms, slow seeks.
- The announcer's crackle: the next piece of speech was written over the last 44 samples still being played. The margin is 700 samples now.
- The title shows the arcade's TURN THE IGNITION KEY and its START sign. The rivals option is gone. Auto-drive needs X, Y and Z together.
- Endings: the arcade draws the lowest depth first, the newest first at one depth, and nothing beyond 415. This was the wrong way round here.
- Landmarks that grow (Spain, China, Japan, Germany, Russia) began at the size for the old stage's position on the linking road.
- South America, Niagara Falls, Ocean Tunnel, France and Mediterranean keep their scenery up to the rocky tunnel mouth past the fork.

Clock: ARCADE is the arcade's own time, and it keeps counting on the road between stages, so a few crashes can end the race.
EASY stops the clock on those linking roads. MEDIUM (since 1.2) runs it at half speed there. With these two, cars that are not on your screen cannot hit you.

Each race is the opening stage and five more (the arcade counts those as stages 1 to 5), with a fork at the end of all
but the last. Keep left or right there to choose the road. The screen names both.

    Opening    left San Francisco     right Grand Canyon
    1  San Francisco          left Ocean Bridge      right Hawaii
       Grand Canyon           left Niagara Falls     right South America
    2  South America          left Ocean Tunnel      right Spain
       Niagara Falls          left Switzerland       right Ocean Tunnel
       Hawaii                 left Japan             right China
       Ocean Bridge           left Hong Kong         right Japan
    3  Spain                  left Mediterranean     right Egypt
       Ocean Tunnel           left France            right Mediterranean
       Switzerland            left Germany           right France
       China                  left France            right Germany
       Japan                  left Mediterranean     right France
       Hong Kong              left Egypt             right Mediterranean
    4  Egypt (from Spain)             left Hong Kong       right Australia
       Mediterranean (from Spain, Tunnel)   left Japan     right Hong Kong
       France (from Tunnel, Switzerland)    left China     right Japan
       Germany (from Switzerland)     left Russia          right China
       Germany (from China)           left Switzerland     right Northern Europe
       France (from China, Japan)     left Ocean Tunnel    right Switzerland
       Mediterranean (from Japan, Hong Kong)  left Spain   right Ocean Tunnel
       Egypt (from Hong Kong)         left Kenya           right Spain
    5  Australia, Hong Kong, Japan, China, Russia, Northern Europe, Switzerland, Ocean Tunnel, Spain, Kenya

Auto-drive goes to the side you last pressed at each fork, and takes a different route after each finished race.

After the last goal a time that is good enough goes into the best times: up/down changes the letter, A goes on, B goes back.
The table also appears when the title screen is left alone for 15 seconds. 10 seconds later come the best times to three of the goals,
the portrait of a car, and that car's demo race.
Any button goes back to the title. A race with any auto-drive in it does not count.

After a race, finished or not, the map shows the way you took: first close up, with your car driving past the landmarks, then the
whole world. Any button skips it.

## New in 1.5: no hits from cars that are not on the screen
- Traffic drives on at 33000 to 45000 (the player's top speed is 62000), so after a stop or a crash the vehicles you have passed come from behind. They reach the car within a
  tick or two of coming into view, and hit it. The arcade does the same: 0x138EB tests a vehicle against the car (0x1262A) from 8 segments behind it on, seen or not.
- With the ARCADE clock it stays that way, for rivals and the other player too. What follows is for the EASY and MEDIUM clocks. all_seen is the switch.
- Over the cable each console tells the other whether its clock is one of these (F_KIND), and both spare their player if either is. Discs before this one do not tell.
- Now a vehicle only hits a player if it was in that player's last picture, and was first seen clear of the car (Vehicle.seen, crash_check). One that comes from behind passes
  through and is solid again once it is clear of the car.
- Rivals, the other player in split screen and the one over the cable: each player only feels a car that is in their own picture. A player who drives into the back of another
  is slowed, the one in front feels nothing unless they see it.
- Those cars used to vanish as soon as they were an eighth larger than the player's own, 21 units behind it. They now stay until 64 behind, like traffic (0x1800 in draw_rival, draw_foe).
- To make room, some variables moved from the main program's memory to FAR.
- Checked in Mednafen, and in two joined ones for the cable, not on a real Saturn. No picture came later than before.

## New in 1.3: car view, CHECKPOINT call and traffic
- Until 1.2 the car rose at full size when it sped up hard and hid the road ahead. Now it gets smaller, as in the arcade. view_back(), drive_force().
- The CHECKPOINT call (arcade sound code 0x3f) comes on the line. It used to wait until the next stage was loaded, about 10 seconds later. The crowd starts 96
  segments before the line and the other call (code 0x53) comes 62 before.
- Traffic, rivals and animals are placed exactly by spot(). They used to be left out for single pictures when the road point behind them came too close to the view.
- Up to 32 cars at once (MAXVEH), as in the arcade (0x13840), and 16 in split screen, where 40 made Kenya drop pictures.
- Checked in Mednafen only, not on a real Saturn.

## New since saturn-lap-times
- While the view flies up to your car before the start, a flag with your number stands on it, in the colour the arcade gives that car (0x33A32), and the big number in
  YOU'RE IN CAR NUMBER has that colour too. Made by convert_number.py.
- The view itself now starts from as high up and as far away as in the arcade, and moves as it does there (view_back and view_tilt in src/main.c, measured from the size and place
  of the arcade's car).
- The car waits two road pieces further on, so the START gate is as close as in the arcade. The man with the starting flag and the signs on the gate's posts were drawn far beside
  the road, where nobody saw them. They now stand where the arcade has them (0xEE75 counts from the middle of the road).
- The radio presenter talks about the car you drive, from the first fork on and not in the last stage (0x1966C lists his scripts). SAYC0.BIN to SAYC7.BIN hold two lines for each car.
  They are said in the pauses his other remarks leave, so not at chance places. For short pauses one line is said alone, which the arcade does not do.
  In split screen he talks about the car that led at the first fork.

## New since saturn-radio-station
- After each checkpoint a small picture of your car, with your number on it, carries the lap time through the sky. It comes in from the right, stands and flashes for nine
  seconds and leaves to the left, timed as in the arcade. Split screen has one for each player. Made by convert_lap.py, drawn by lap_draw in src/main.c.
- The LAP clock starts again at every checkpoint, as in the arcade, after showing the finished lap for six seconds. It used to count the whole race. The best times still count
  the whole race.
- A hit that does not throw the crew out shows OUCH! below the car, or CRASH if it is harder, for one second (0x9AAD in the arcade program; byte 5 of the crash row decides).
  Made by convert_sign.py from the third of the arcade's four sizes, and drawn larger and smaller. It is left out while a song's name slides past, because the two share their place in memory.
- Fixed: in split screen a small N stood in YOU'RE IN CAR NUMBER.

## New since saturn-announcer
- MEGA RADIO STATION, the arcade's twelfth choice of music, with 18 songs of its own. Pick it in the options or with L/R in a race. Every stage has its own song, from the arcade's
  list at 0x19458. As in the arcade (0x190F0), the song fades over two seconds when the view pulls back before a checkpoint, then comes a six-second jingle. If the next stage is not
  there by then a filler plays, and fades over four seconds once it is. A presenter greets you, says a few words when a stage begins, and other words in the last stage.
- His general remarks are mixed into the songs at chance places, about as often as in the arcade, so they come at the same places each time a song is played. His remarks about
  the cars came later, see above.
- Recorded with record/radio.sh, packed by convert_radio.py: SONG11.PCM to SONG28.PCM are the songs, SONG29.PCM the jingle. Each song is cut after whole rounds, at more than
  two minutes, and starts again there. SAYL.BIN is the presenter's line for the last stage, and is read on the way to it.
- Link play: each console plays its own choice of music.

## New since saturn-nonstop-music
- The announcer. He welcomes you at the car selection, says the car's name when it is picked, talks at the gear boards, says "you're in car number one" and READY at the
  start line, and speaks at the finish, when time runs out and on the map. The welcome only plays in full if you wait before picking a car. Recorded with record/voices.sh, packed by convert_voices.py
  (8000 Hz, 4 bits a sample) into SAYM.BIN, SAYB.BIN and SAYR.BIN. say_line in src/sound.c unpacks them into a small ring in sound memory. Which of the two "game over" lines
  and which finish line belongs where is my reading of the arcade program.
- The start. The view flies up to the car with YOU'RE IN CAR NUMBER 1 (or 2) on the screen, timed as in the arcade: 2 seconds to the car, READY after 4, GO after 5. The line-up
  music starts when the view has arrived. The lettering is made by convert_number.py.
- Forks. From well before every checkpoint until a little behind it the view is pulled back and up, and after the checkpoint an arrow below the car shows which
  way was taken (convert_arrow.py). Distances are the arcade's; how far the view goes back was matched to pictures by eye.
- The song's name slides past at the bottom when a song starts, in changing colours, as in the arcade (convert_ticker.py).
- The program is in two files now: 0.BIN, and 1.BIN with everything that need not be fast (at 0x060E0000). SAYM.BIN and SAYR.BIN load at 0x060EC000, SAYB.BIN at 0x06086000.
- Split screen draws 72 pieces of road ahead instead of 96. Kenya had many late frames in a test race; the whole race now has six.
- Link play: both consoles need this disc. It does not count down in step with older ones.

## New since saturn-seamless-stages
- The song plays on through every stage change, in one player, split screen and link play. A Saturn cannot play an audio track while it reads files, so
  the eleven songs are now files (SONG00.PCM to SONG10.PCM, 44.1 kHz, one channel as in the recording, 8 bits a sample with a shift for each 64 samples,
  noise about 44 dB below the music). Up to 160 sectors, over seven seconds, wait in the disc drive's own memory while a stage loads.
  The program unpacks them into a 32 KB ring in sound memory that one voice plays round and round (song_step in src/cd.c, stream_sector in src/sound.c).
  If a load takes longer than that, the reader goes back for more of the song in between.
- The car selection, line-up and map music are still audio tracks. The disc is less than half as large.
- Eight sound effects are stored at a slightly lower rate to make room for the ring.
- Fixed: a landmark of the next stage (China's palace, Spain's cathedral) showed as a black shape while the old background faded.
- Fixed: a white strip could flash on the horizon after Germany, from reading past the end of its scenery list.
- All 42 stage changes were filmed and looked at in OUTRUN29, and the ones with faults again after the fixes.
- Link play: both consoles need the same disc. This one does talk to OUTRUN29.

## New since saturn-link-play
- No black screen between stages. The next stage's road is joined to the end of the linking road, far enough away to be out of sight.
  Land and road colours blend, the old background fades into a plain sky, and the new one comes out of it. The arcade scrolls from one background to
  the other, but it has both in memory, and the Saturn has room for one.
- Automatic or manual is chosen on the arcade's two boards after the car. Player 2 gets the same gears as player 1, as before.
- The arcade's own music: code 0x0F at the car selection, 0x0A at the line-up, the chosen song from GO, 0x0B on the map. The title and the demo
  have no music, as in the arcade. Three more tracks on the disc (convert_tunes.py).
- L and R change the song from the line-up on, also on the linking road, and the screen says so.
- There are no computer rivals any more, and no option for them: the arcade has none when one plays.
- Tyre smoke and spray are 3 lines lower, where the arcade has them on the screen (measured in 30 recorded pictures: foot of the smoke
  at line 222 on average with the car straight).
- Stage 28 (Ocean Tunnel at the end) starts five lanes wide and tapers to four, so that it fits the linking road.
- Two linked consoles need the same disc: this one does not talk to OUTRUN28.

## New since saturn-traffic-views
- Link play: two consoles, each with this disc, joined by the link cable (the Japanese "Taisen Cable", HSS-0107). Each player has the whole
  screen and picks a car on their own console. If both pick the same car, one of them gets the next one.
- Whoever reaches a fork first chooses the road for both, and if both get there at once one console's word counts. First and second place go by the
  times at the goal. Start on either console pauses both.
- With the cable out for about 3 seconds the screen says THE LINK IS LOST, and both go on alone. The same goes for a player who leaves.
- Each console works out its own race and tells the other where its car is, 30 times a second. So traffic is not exactly the same on both, a crash of
  the other car is not shown as a tumble, and each player has a clock of their own. There are no computer rivals, as in the arcade.
- Tested only with two emulators joined together: Mednafen 1.29.0 with a link port added (teststub/link/ has its three changed source files from src/ss, link1.sh and link2.sh).
  It has never run on two real consoles. The serial port settings follow code by others that did (the link cable code for Jo Engine), but
  carrying the bytes by DMA is my own reading of how the chip works. MiSTer's Saturn core has no link port.

## New since saturn-car-portraits
- Traffic is seen from as high up as in the arcade: level road shows the second of its three views (0x13A37), the discs before showed the first.
  10 stages have two or three views, for uphill and downhill. The others have the level one, because memory is short.
- Vehicles of one kind share their pictures between colours. That leaves room for sharper scenery in 15 stages.
- The arcade's traffic has no brake lights, so it has none here either.

## New since saturn-demo-races
- "OutRunner of OutRunners": the best time to each of the ten goals, three each time, over the arcade's own moving pictures. They start with
  the arcade's names, cars and times (5'00"00). A faster time takes its place, also when it is too slow for the table of eight.
- The arcade's eight car portraits, with the name flying in. The portrait of the next demo's car stays up while its road loads.
  The name does not flicker as in the arcade, and leaves with the picture.
- The small car turns round in six steps. PRESS START takes the place of INSERT COINS.
- Start pauses the race and the music, on either pad. Before, it went straight back to the title.
- An OUTRUNNERS1 file of an older disc is read as it is and saved again in the new, slightly longer form. An older disc cannot read that.

## New since saturn-moving-title
- Demo races, as in the arcade: each of the eight cars in turn on its own road, with the arcade's three hints and their timing (two player
  racing, who chooses the next stage, and the radio with the hand). The car drives itself.
  Each begins at the start of its stage. I have not checked where the arcade begins each one. They do not touch the best times or your options.

## New since saturn-close-up-map
- The title moves as in the arcade: sky, road and palms slide past, the logo comes together and glints, birds circle, and the eight
  cars drive by, large ones on the road and small ones through the logo. It runs at 30 frames per second. PRESS START takes the place of
  INSERT COINS.
- Loading the menu takes about a second longer for it.

## New since saturn-car-selection
- After a race the map zooms in, your car (or both) drives the way you took past 35 landmarks, most of them moving, and the map
  zooms out to the world with your roads lit. There is one close-up for each way round the world, with the arcade's own speeds and view.
- When a race ends early the car stops half way along the road of its last stage. That is my own choice.
- With two players the second car follows 14 fields behind the first, which is also my own choice.

## New since saturn-tyre-spray
- The car selection moves as in the arcade: the eight cars stand in a ring that turns, the driver steps aside and leans on the next car,
  the crowd dances, and the wheel and pedal signs move. It takes less room than the eight still pictures did.

## New since saturn-split-screen-lights
- Beside the road the tyres throw up what the arcade's do: dust, green and brown leaves, petals in Japan, mud, water and snow.
  Each stage has its own list of what lies where, for both sides of the road.
- The WEST BOUND and EAST BOUND sign comes up before the first fork.
- Split screen has the arcade's clock, STAGE plate, READY and GO in both halves.

## New since saturn-split-screen-crashes
- Split screen has brake lights, turning wheels, hair that moves, and the crew's celebration when a player takes the lead.
- Birds are heard in the jungle of South America (0x1322D, code 0x51, on five pieces of the road), and there is a call at the start
  of Kenya (0x13288, code 0x23).

## New since saturn-split-screen-finish
- In split screen the crew are thrown out in a big crash too, under the CRASH sign, each in their own half.
- The helicopter's rotor turns, and birds, camels, kangaroos and elephants move their wings and legs.
- The finish scenes play all of the arcade's own sounds. Seven were missing or had stand-ins.

## New since saturn-world-map
- Split screen has the finish scenes: each player sees their own car's scene for winning or losing in their half.
- Split screen also has tyre smoke and the arcade's speedometer.
- Fixed: in split screen player 1's car vanished while a tall landmark stood in player 2's half (seen in Russia and Spain).
- The rev counter drops to nothing once the car is parked at the finish.

## New since saturn-crashes-and-crowds
- The arcade's world map, one for each way round the world. Your roads light up one by one, with turning checkpoint signs, a small
  picture of your car (or both cars), FINISH, and the east bound or west bound sign.
- How a race that ends early looks on the map is my own choice, because I have not recorded one.

## New since saturn-crew-and-lights
- In a big crash the crew are thrown out and get back in, each of the 16 in their own way, under the arcade's CRASH sign.
- When you gain a place the crew celebrate.
- Brake lights on your car and the rivals, and wheels that turn on your car.
- Crowds wave, windmills turn, the carousel goes round and the waterfall spray moves.
- One player only, except for the crowds and other scenery.

## New since saturn-songs-and-times
- Every car's own scene at the finish, one for first place and one for any other place, 16 in all, and the arcade's
  Congratulations picture. With one player only. The time each scene stays is taken from one recording of the blue car.
- The crew sit in the cars, with hair that moves in the player's car.
- READY and GO, the start lights, tyre smoke, and the arcade's own lettering, clock, rev counter, speed and gear plates.
  The clock starts at GO.

## New since saturn-split-screen
- All eleven songs of the arcade game at full length, under the names in its own list (0x1942C: the top byte of each pointer is
  the song's code). MAGICAL SOUND SHOWER, PASSING BREEZE, SPLASH WAVE, PICTURE THE RIVERS, BLOW YOUR COOL, LOOKING FOR THE RAINBOW,
  SPEED KING (the old RACE THEME), ADVENTURE, SONIC CONTROL, LAST WAVE, JINGLE BELL. The disc is three times as large for it.
- Eight best times with names, and the options, kept in the console's backup memory as OUTRUNNERS1 (src/best.c). It uses the
  backup routines in the console's BIOS. Tested with Yabause's own version of them, not yet with a real BIOS. Without them, or
  with full memory, the screen says CANNOT SAVE HERE and the game carries on.
- The two nearest rivals are heard, each with its own engine from the arcade, on the side they are on.

## New since saturn-forks-and-cars
- Two players on a split screen, one pad each. There are no computer rivals then, but traffic stays.
- The clock is shared. Memory holds one stage, so whoever is in front at the checkpoint chooses the road for both.
- The next stage starts once both are past the fork. The gap between the players carries over, up to 200 segments. Somebody who is
  much too far behind is brought up to the fork after five seconds.
- Reading the pads takes far less time: they were asked to answer as late in the frame as possible (SMPC IREG1 bit 1).
  With one player the processor now has more than half of every frame to spare.
- In split screen both cars use player 1's engine sound, to the left and right.

## New since saturn-changing-skies (there was no separate OUTRUN11)
- The road really splits. After the checkpoint come the arrows, the barrier and the gate, then the arcade's linking road, and the
  next stage loads while you drive. There is no loading screen after the opening stage has started.
- After the last goal the car drives itself to the crowd at the end of the road, and the total time and position are shown.
- Title screen and car selection, using pictures taken from the arcade game, and an options screen of my own.
- All eight cars can be driven, each with the arcade's own gears, engine pull, grip, crash table and engine sound. The other seven are the rivals.

## Found in the arcade program (V60 addresses)
- Road path 0xFD78 (scripts at 0x3CC00), projection 0x10062, camera 0xA632 and 0xAABC.
- Road script flag: 1 toggles the left edge drop, 2 the right, 3 both. The nearest road segment decides it for the whole
  view (0x16D57), and lanes change only once the road has its new width (0xFEB5).
- Road script flag 5 (stages 10, 21 and 24 only) starts a change of scenery: all tile colours fade and the background is
  swapped, numbered 0x2A + stage (0x1768B, forced by 203[R25]).
  Until it is done the background turns four times as fast, so that each half can be swapped out of sight.
- The arcade changes stage number at the fork. The new stage's own road (and scenery list) starts 417 segments later.
- Moving sea and light: background pages 49, 59, 69, 79 in turn (0x1789C every 2 ticks, 0x1791C every 3, without 79).
- Tyre spray: 0xB52F, called from 0xA17E. Two lists per stage at 0xB78C (right edge, left edge): up to which segment, two distances past
  the road's edge, and a kind for each. Kinds lead to models (0x9F2C), colours (0x9F0C) and picture counts (0x9F6C).
- The WEST BOUND and EAST BOUND sign is 0x13296. The object at 0x12A20 in Northern Europe is the aurora, drawn every other frame.
- Landmarks: per-stage lists at 0x181B8, drawn by 0x17D70, 0x17E1B, 0x17EF2 and 0x180CB. 0x17BFB cycles colours (start, stop, list, period) and
  0x17CAA fades them (time, list of from, to, place, copies, speed). Both count 1/30 s from when the background loads, on the linking
  road, taken here as 167 before the stage starts.
- Linking road, counted from the checkpoint: 88 segments straight, the fork, 64 straight, 68 bending 10 one way, 82 straight, 68 bending
  back, 48 straight. Going left bends left first. Arrows stand every 8 segments. The last entry of a scenery list holds the pointers to
  the right and left lists that follow it.
- Goal: speed is held to 44544, and the car stops 398 segments after the last checkpoint, 6 before the crowd.
- Background tile banks: table at 0x17B7F, by background number (2 x parent stage + side).
- Next stages: 0 left 2, right 1; 1 left 4, right 3; 2 left 6, right 5 (checked by driving there in MAME).
- Handler 0x12906 is scenery with cycling colours: its entry holds a pointer to a list of palette sets, one for each tick, with a
  negative number at the end to jump back by.
- Things that move: 0x12DB7 (birds: appears at a distance, then a speed each way), 0x12EA2 (the same after a drop), 0x12BAE (camels,
  elephants: waits, then changes model and walks), 0x12CAA (kangaroos, as fast as the player), 0x131A5 (start balloons).
- Road page table 0x17148: pages 41/42 over 51/52, 61/62 or 71/72 for 3, 4 or 5 lanes; 45/46, 55/56 and so on
  are the versions with no ground beside the road.
- Scenery with mip levels: 0xF5C8 and 0xF916, tables 0x159AFC and 0x1598CC (four versions).
  Scenery without: 0xEAE4, mode 9 at 0xEE75.
- Mirrored pairs: 0x129AB and 0x12B84. Checkpoint and start marshals: 0x1307E and 0x13104.
- Traffic: spawner 0x1376C, lists at 0x2E1F0, vehicles 0x138EB, 0x13AF9, 0x13BA3, drawn by 0xED82. A list entry has
  a difficulty level; this disc uses every entry, so there is more traffic than at the arcade's easy settings.
- Hit areas: four numbers after each scenery entry (z max, z min, x min, x max), tested at 0x122E8 and 0x123AF.
  The player's area is 160 long and 40 each side (0x126BC).
- Time: counter at 0x209012 in 1/30 s, set at 0xC687 (1200) and extended at 0xC6F0. Recorded extensions: 960 on
  entering either stage 1, 1020 on entering stage 2,
  930 stage 3 and 1200 stages 4 and 5 (counted as in the table above).
- Gears: ratio lists at 0xB08C (pointers 0xB04C), engine pull by speed at 0xB100 (pointers 0xB0C0), per car, automatic then
  manual. Gear at 0x209062, revs at 0x209070, speed at 0x209074. Drag and slope: see net_force() in main.c.
  Wheelspin limits are per car (pointers 0xADCC).
- Crashes: state 5 at 0x7D1B, table pointers per car at 0x804A, 32 rows of 16 bytes chosen by the force of the hit.
- Cars: index 0 to 7 at 0x209060. Rear-view pictures at 0x926C, colours at 0x9510 (both per car). Linked racers are
  listed at 0x208308 and drawn from 0x974C.
- Sound: codes go through a queue at 0x208801 (routine 0x11EB8). Engine and tyres go straight to 0x700710 to 0x700718:
  rev counter at 710, engine kind at 713 (per car, table 0x12026), tyre sound at 718 (1 braking, 3 sliding, 2 taken as off-road).
- Song codes: names and codes at 0x1942C. The codes at 0x19458 are other, short versions (F3, EC, F1 ...) for the song choice.
- Crash sounds: last bytes of each crash row (32, 31, 33+26, 34+27, the second 10 fields later). Traffic: bytes 4 and 5
  of the vehicle type (passing, and horn).
- Finish scenes: started by 0x14694, scripts listed at 0x14A20 (two for each car: first place, other places), one for each figure, run by
  0x14846. A step is a word whose bits say what follows: wait, repeat the last step, next picture, start at picture, move x, set x,
  move y, set y, change size, set size, change depth, set depth, set model, set colours, sound, and special (0 scene over, 1 remove,
  2 hide, 3 turn round). Animation lists end with 0 stop, -1 again, -2 and another model.
- Crew: models at 0x9DEC and 0x9DFC, colours at 0x9E1C and 0x9E2C, places for each picture of the car at 0x18D25C, drawn from 0x974C.
- Thrown crew: 0x14108, models at 0x1440E and 0x1441E, colours at 0x1442E and 0x1443E, one frame for each 1/30 s, placed 34 above the
  foot of the car. The CRASH sign is model 47. Gesture when a place is gained: 0x141F4, models at 0x1444E and 0x1445E, moved by
  0x14360 and 0x14380.
- Car colours: five sets for each car from the one at 0x9510: as it is, wheels turned, brake lights, both. The wheels change every
  fourth field (measured from a recording).
- Waving scenery: 0x12AF4, 0x12B84, 0x129AB and 0x1351E step through the frames of their model; the model's first byte is the time for each.
- Start lights: 0x12FBC, one step every 30 ticks before GO. Congratulations is sprite 4035.
- Sprite parts store y before x. render_world.py in rom-map reads them as x, y.
- rom.palette in render_world.py misses some sprite colours (green palms); convert.py takes those from the capture.

## Simplified or missing
- In stages 13 to 20, 25 and 26 some of the largest close-up pictures are stored at half size, so they look blockier up close.
- For Bad Boy and Wild Chaser many pictures of the thrown crew are stored at half size. In a few tumbling pictures the crew are
  also still in the car.
- In split screen the hair has two pictures instead of four. The big fire in Bad Boy's winning scene is blocky.
- Sound effects with no high notes are stored at 4 to 11 kHz to make room for those of the finish.
- The car selection has no countdown.
- For Road Monster some of the largest tumbling pictures are stored at half size.
- Rivals use three pictures each. Braking and coasting are approximate.
  When the crowd, checkpoint and stage sounds play is my reading of a recorded race. Not every stage has
  the uphill and downhill views of vehicles. Tumbling and traffic pictures use 14 colours each.
  Off-road drag is approximate.
- The water spray uses 4 of its 18 pictures, dust on the opening stage 3 of 5, and Switzerland has dust in place of brown leaves and mud.
- Backgrounds and their colours are copied from the arcade's video memory running in MAME (ref/). capture/ has the scripts:
  capt3.lua with runs3.sh records a stage's colours and background as it is driven, and scene.py packs that into ref/scene*.npz.
  jump.sh N goes to stage N straight after the opening stage (paths inside are from the test machine).

## Stage files
Things that move have one byte with their scale (bits 0-1), pictures less one (2-4) and 1/30 s for each picture (5-7).
RING.BIN (car selection, made by convert_ring.py) loads at 0x00240000 behind MENU.BIN. ref/menu/ring.npz is the recording it is made from:
every sprite of a full turn each way, by capture/cap_sel4.lua with pk.py and mkring.py.
BOARD.BIN (the two gear boards, made by convert_board.py from ref/menu/board.npz, recorded with capture/tm.lua and mkboard.py) loads at 0x0022B000.
CLOSE0.BIN (east) and CLOSE1.BIN (west), the close-up maps, are made by convert_close.py from ref/map/close.npz. They load at 0x06018000
after a race, in the place of the stage. The recording was made with capture/capm.lua, runsm.sh, lm.py and mkclose.py.
DEMO.BIN (the hints, at 0x002ED000 during a demo race) is made by convert_demo.py from ref/menu/demo.npz, recorded with capture/capd.lua
and mkdemo.py.
IDLE.BIN (letters, small cars, banner), COURSE0.BIN to COURSE9.BIN (goals, in the order of the list above) and PORT0.BIN to PORT7.BIN (cars) are
made by convert_idle.py from ref/menu/idle.npz, recorded with capture/capi.lua and mkidle.py. They load at 0x06018000 while the title is left alone.
MENU.BIN (two world maps, 256 colours each, then the map's signs, made by convert_map.py) loads at 0x00200000 while the menu is up.
TITLE.BIN (sky and road, at 0x002DB000) and TITLE2.BIN (everything that moves over them, at 0x06094000, where the car goes later) are the
title, made by convert_title.py from ref/menu/title.npz. The recording was made with capture/capb.lua and mktitle.py.
DUO0.BIN to DUO7.BIN (split screen: car files at half size, without rivals, all with room for the same bytes of pictures) load at 0x06094000 and 0x060A4000.
PAIRnn.BIN (split screen, made by convert_two.py) takes the place of STAGEnn.TEX. It holds all pictures of a stage, the largest at half
size, and they all stay in VDP1 memory, because the players may be anywhere.
CAR0.BIN to CAR7.BIN (the player's car in a crash, the seven rivals and the crash table): the chosen one loads at 0x06094000, and HILLn.BIN (the car driving) where its pictures were.
SHOW0.BIN to SHOW7.BIN (finish scenes for split screen, half size, made by convert_show.py) load at 0x002CE800 and 0x002E6800.
PARTY0.BIN to PARTY7.BIN (finish scenes, made by convert_party.py) load at 0x002CE800 with the last stage. Their pictures replace those of
tumbling and of the rivals after the finish.
THROW0.BIN to THROW7.BIN (thrown crew and gestures, also by convert_party.py) load at 0x002F5000 with the car. Their pictures borrow the
place of the spins and of the rivals turning hard, which are copied back afterwards.
HUD.BIN (lettering and dials, made by convert_hud.py) loads at the start.
SOUND.BIN loads into sound memory, and ENG0.BIN to ENG7.BIN replace its engine samples by those of the chosen car. SONG00.PCM to SONG10.PCM are the songs, made by convert_songs.py, SONG11.PCM to SONG29.PCM the radio station's. TRACKS.BIN lists where each song and track starts and ends on the disc.
STAGEnn.BIN (road, scenery lists, tiles, colours) loads at 0x06018000, STAGEnn.TEX (sprites) at 0x00200000.
convert.py plans which sprite sizes to copy into VDP1 memory at which point of the road.

## Building
record/record.sh, record/songs.sh, record/tunes.sh, record/voices.sh and record/radio.sh record the sounds, songs and other music in MAME into rec/, then `sh build.sh orunners.zip ../../rom-map`. Needs gcc-sh-elf, xorriso, ffmpeg, python3 with numpy and Pillow.
gen/SOUND.BIN and gen/ENG?.BIN are included; delete SOUND.BIN to make it and the song tracks again from rec/ (needed once, the tracks are not in
this folder).
blobs/ is boot header code from libyaul. teststub/ holds a stand-in boot ROM and the scripts used to run the
disc in Mednafen without a Sega BIOS (paths inside are from the test machine).
