# OutRunners for the Sega Saturn

A fan-made port of Sega's 1993 arcade game OutRunners to the Sega Saturn, which never had one.

<img src="box-art/usa-front.png" width="300" alt="Fan-made box art, USA"> <img src="box-art/jpn-front.png" width="360" alt="Fan-made box art, Japan">

**There are no game files here.** This repository holds the port's own program and a builder, which makes the disc from your own copies of
three games.

## What is in it

- All 31 courses of the arcade game with their forks, or all of them in one drive
- The eight arcade cars, and Virtua Formula from Virtua Racing Deluxe as a ninth
- One player, split screen for two, and link cable play
- The arcade's songs, the Mega Radio Station with its presenter, and songs from the Mega Drive version
- The arcade's title, car selection, world map, endings, name entry and demo races

## Get the disc

**[Open the disc builder](https://johnmorgan42.github.io/Outrunners-Saturn/)**, choose your three game files, and download the disc a few minutes later. Everything happens
inside your browser. Your files are not uploaded anywhere.

It needs a computer with an up-to-date browser and about 8 GB of memory. If the browser runs out of memory, close other tabs and programs, tick "Use less memory" and build again:
it then makes one thing at a time, which takes about 25 minutes instead of 5 to 7. The download is a zip with `Outrunners 1.5.1.cue` and `Outrunners 1.5.1.bin`. Unpack them into a folder of their own and
open the `.cue` in an emulator, or copy the folder to a MiSTer.

For a Saroo, copy the folder into `SAROO/ISO`. The two files must be directly in it: `SAROO/ISO/Outrunners 1.5.1/Outrunners 1.5.1.cue`. A Saroo does not look in folders inside it.

## What you need

Your own copies of three games. File names do not matter: the builder looks at what is in the files, and they may be in zips.

| Game | What it is used for | Which one |
|---|---|---|
| OutRunners, arcade | nearly everything | World, US or Japan: MAME's sets `orunners`, `orunnersu`, `orunnersj` |
| OutRunners, Mega Drive / Genesis | nine songs and a jingle | USA, SHA-1 `5d00ad7d9dccd9067c4bd716c2ab9c0a18930ae2`, or Japan, SHA-1 `4225162ed3cf51e16bfe800ae74a9b026f5dee56` |
| Virtua Racing Deluxe, 32X | the Virtua Formula car | USA, SHA-1 `18dfdeb50780c2623e60a6587d7ed701a1cf81f1`, or Europe, SHA-1 `bb26ddde26cd07191d872e8a76a170ca3326f781`. The Japan version works if the car's data is the same in it, which has not been tried |

A split MAME set for the US or Japan holds only two files: add `orunners.zip` as well. Cartridges may also be `.smd` files, byte-swapped or padded. 7z and RAR files have to be unpacked first.

If a file is not accepted, the builder says what it found in it. Please copy that text into an issue. Please do not ask for the games here.

## Playing

Start or A on the title screen, up and down to choose Single Player, Split Screen or Link Play, then left and right to pick a car and a gearbox (in split screen player 2 does the same after the options). The options after that have the course, the clock (Easy, Medium or Arcade), the song, 60 or 30 pictures a second (50 or 25 on a 50Hz PAL console, where the game is just as fast) and a sound test.

| In a race | |
|---|---|
| Left, right | steer |
| A or C | accelerate |
| B | brake |
| Y, Z | gear down, gear up |
| L, R | change the song |
| X, Y and Z together | the car drives itself |
| Start | pause |

PLAYER 1 in the options (and PLAYER 2 with a split screen) puts the gears on L and R and the song on Y and Z instead. Then hold X first and add Y and Z for the car to drive itself. A 3D Control Pad and an Arcade Racer keep
the buttons below.

With a **3D Control Pad** (switch at the circle) or an **Arcade Racer** wheel, steering is analog. Both turn the car as far as the arcade's wheel does, car by car, and the triggers are the arcade's
pedals: half way down is half the power, and no trigger at all lets the engine slow the car.

| In a race | 3D Control Pad, circle | Arcade Racer |
|---|---|---|
| Steer | stick, or left and right | wheel |
| Accelerate | right trigger, or A or C | B or C |
| Brake | left trigger, or B | Z, and Y for a gentle brake |
| Gear down, gear up | Y, Z | left paddle, right paddle |
| Change the song | up, down | X, A |
| The car drives itself | X, Y and Z together | X, Y and Z together |

In the menus the stick and the wheel choose left and right, and the stick, the cross or the paddles go up and down. The right trigger is A there. The Arcade Racer has no pedals and no L or R. With its switch
at the cross, the 3D Control Pad works like an ordinary pad.

Keep left or right at a fork to choose the road.

**A, B, C and Start together** on one controller go from a race back to the title screen, and from the title screen and the menus to the console's own CD player.
With a Saroo (firmware 0.5 or later), Start in the CD player then goes to the Saroo's menu.

## How well it is tested

- The discs were tried in Saturn emulators (Ymir, Yabause and Mednafen) and some earlier ones on a MiSTer. OUTRUN45 had garbled graphics on a real Saturn.
  OUTRUN46 corrects the video memory timing that caused it: a race has run well on a Japanese Saturn with a Saroo. More testing there is under way.
- Outrunners 1.5.1, the version this builds: link play has one clock for both players, and both cars are shown at the checkpoints. It was tried in Mednafen only, in one player, split screen and link play, not yet on a real Saturn.
- Outrunners 1.5: the last test disc runs well on a Japanese Saturn with a Saroo. The flicker near checkpoints is gone there, and Dream Flying plays through the loading screen. In Mednafen, whole races reached the goal at 60Hz and 50Hz, in split screen and with two emulators joined for link play. Not tried: a real 50Hz Saturn.
- Outrunners 1.3.1 adds the reset with A, B, C and Start. It works on a real Saturn with a Saroo, up to the Saroo's menu. Going from a race to the title, split screen and the demo race were also tried in Mednafen.
- Outrunners 1.3: the right speed on 50Hz consoles, analog controllers, gear buttons to choose, the poses at the car selection, and corrections to the view when speeding up, the traffic,
  the CHECKPOINT call and the grass in Switzerland and Germany. A test disc made on the web page
  runs well on a Japanese Saturn with a Saroo. Two later corrections, to the world map after an unfinished fifth stage and to the announcer in link play, were tried in Mednafen only, and so was 50Hz.
- Outrunners 1.2 shows 60 pictures a second (30 in the options and in link play) and has billboards for the next course in Saturn Mode. It runs well on a Japanese Saturn with a Saroo, from a disc made on the web page.
- Outrunners 1.1 (OUTRUN47 while it was being made) gives the clock's digits back the black edge on their left side. It was tried in Mednafen, and a disc from the web page starts on a real Saturn with a Saroo.
- Analog steering and pedals were tried in Mednafen only, not yet with a real 3D Control Pad or Arcade Racer. The same movements played into the arcade game in MAME gave the same speeds to about 5% from the fifth second on. From 1.5 the engines follow the arcade's own sum: with a pedal held from the start all eight cars keep within 0.4% of it over the first 9 seconds.
- Link play works on two real Saturns joined with a Taisen cable, a PAL one and a Japanese one, one with a Saroo and one with a CD-R. 1.3.1 and older do not connect there. Both Saturns need the same version.
- The US and Japan arcade sets give the same pictures, courses and cars as the World set, to the byte, and record the same sounds. A disc made on the web page from the Japan set started in Yabause.
- The Japan Mega Drive version plays the same songs as the USA one. All nine come out equally long.
  A disc made on the web page from the Japan arcade set, the Japan Mega Drive version and the Europe 32X version started in Yabause, with the same pictures, courses and cars as from the World and USA versions.
- The web page has built the whole OUTRUN45 disc in Chromium on Linux. That took 5 to 7 minutes with four processor cores. Firefox, Safari and Edge have not been tried.
- While it builds, Chromium takes up to about 4 GB of memory for four things at once. With "Use less memory" ticked it takes up to about 1.7 GB and 22 minutes. Both discs were the same to the byte as one from the page before that, which took about 6 GB.
- Its disc was compared with the original OUTRUN45. The program, courses and cars are the same to the byte. The sound is recorded afresh on a slightly different copy
  of the arcade's sound board: the songs have the same length to a tenth of a second and the same loudness to about half a decibel, but are not identical. A few colours of the world map
  are numbered in another order. The disc started in Yabause and ran through the title and the demo race.

## Building it on Linux instead

`build.py` makes the disc from the command line, and compiles the Saturn program from `src/` as well, so this is the way to try changes. It was made on Ubuntu 24.04. It plays the
arcade game in MAME to record its sound, which takes about half an hour with four processor cores, and 10 to 15 minutes more for the rest. It needs about 10 GB of free space.

```sh
sudo apt install python3 python3-numpy python3-pil gcc make git gcc-sh-elf xorriso ffmpeg mame
git clone https://github.com/johnMorgan42/Outrunners-Saturn
cd Outrunners-Saturn
python3 build.py /path/to/orunners.zip "/path/to/OutRunners.bin" "/path/to/Virtua Racing Deluxe.bin"
```

The disc is then in `disc/`. If the build is interrupted, the same command goes on where it stopped. `python3 build.py --help` lists the options.

## How it works

| Folder | |
|---|---|
| `src/` | the Saturn program, in C |
| `convert/` | turns the games' pictures, roads and sound into the Saturn's files |
| `record/` | plays the arcade game in MAME and the Mega Drive game in Genesis Plus GX to record their sound |
| `tools/` | reads the arcade's ROMs, and rebuilds what the converters need to know of the running game |
| `data/` | measurements: where in the ROMs colours and backgrounds are found, and where and when things were on the screen |
| `docs/` | working notes, with many addresses in the arcade's program |
| `index.html`, `web/` | the disc builder as a web page: the same converters running in the browser, and the arcade's sound board on its own in place of MAME |
| `box-art/` | fan-made covers, a spine card and their pictures |

`data/arcade.npz` lists places and lengths in the arcade's ROMs, not what is there. The builder follows that list to put the colours and backgrounds together
from your ROMs.

The builder downloads two things: the source of the emulator core [Genesis Plus GX](https://github.com/libretro/Genesis-Plus-GX), and the standard
boot header from [libyaul](https://github.com/yaul-org/libyaul). Both are fixed versions.

## Thanks

To the people behind [MAME](https://www.mamedev.org/), [Genesis Plus GX](https://github.com/ekeeke/Genesis-Plus-GX), [libyaul](https://github.com/yaul-org/libyaul),
[Ymir](https://github.com/StrikerX3/Ymir), Yabause and Mednafen.

## Legal

This is an unofficial fan project, not made, endorsed or licensed by Sega. OutRunners, Virtua Racing, Sega Saturn and Mega Drive are trademarks of Sega. The box art is
fan-made too and shows screens of the port. The program and data taken from the games belong to their owners and are not included.
