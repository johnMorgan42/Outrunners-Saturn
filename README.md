# OutRunners for the Sega Saturn

A fan-made port of Sega's 1993 arcade game OutRunners to the Sega Saturn, which never had one.

<img src="box-art/usa-front.png" width="300" alt="Fan-made box art, USA"> <img src="box-art/jpn-front.png" width="360" alt="Fan-made box art, Japan">

**There are no game files here.** This repository holds the port's own program and a builder. The builder takes your own copies of three games and
makes the disc image from them.

## What is in it

- All 31 courses of the arcade game with their forks, or all of them in one drive
- The eight arcade cars, and Virtua Formula from Virtua Racing Deluxe as a ninth
- One player, split screen for two, and link cable play
- The arcade's songs, the Mega Radio Station with its presenter, and songs from the Mega Drive version
- The arcade's title, car selection, world map, endings, name entry and demo races

## What you need

**1. The three games.** Any file names will do: the builder looks at what is in the files.

| Game | What it is used for | Which one |
|---|---|---|
| OutRunners, arcade | nearly everything | MAME's set `orunners` (`orunners.zip`) |
| OutRunners, Mega Drive / Genesis | nine songs and a jingle | SHA-1 `5d00ad7d9dccd9067c4bd716c2ab9c0a18930ae2` |
| Virtua Racing Deluxe, 32X | the Virtua Formula car | SHA-1 `18dfdeb50780c2623e60a6587d7ed701a1cf81f1` |

Please do not ask for them here.

**2. Linux.** It was made on Ubuntu 24.04. On Windows, Ubuntu 24.04 in [WSL](https://learn.microsoft.com/windows/wsl/install) should do as well, but
nobody has tried that yet. Install what the builder uses:

```sh
sudo apt update
sudo apt install python3 python3-numpy python3-pil gcc make git gcc-sh-elf xorriso ffmpeg mame
```

**3. About 10 GB of free space, an internet connection and some patience.** The arcade's sounds are recorded from the game by playing it in MAME.
On a computer with four processor cores that takes about half an hour, and everything after it 10 to 15 minutes.

## Building the disc

```sh
git clone https://github.com/johnMorgan42/Outrunners-Saturn
cd Outrunners-Saturn
python3 build.py /path/to/orunners.zip "/path/to/OutRunners.bin" "/path/to/Virtua Racing Deluxe.bin"
```

The disc is then in `disc/`: `OUTRUN45.cue` and `OUTRUN45.bin`. Keep the two together and open the `.cue`.

If the build is interrupted, run the same command again. It goes on where it stopped. Once you are happy with the disc you can delete `work/`.

| Option | |
|---|---|
| `--jobs N` | how many things to do at once (as many as the computer has processors, unless you say so) |
| `--work DIR` | where to put what is made on the way (`work`) |
| `--out DIR` | where to put the disc (`disc`) |

## Playing

Start or A on the title screen, left and right to pick a car and a gearbox. The options have the course, the clock, the song, the players and a sound test.

| In a race | |
|---|---|
| Left, right | steer |
| A or C | accelerate |
| B | brake |
| Y, Z | gear down, gear up |
| L, R | change the song |
| X, Y and Z together | the car drives itself |
| Start | pause |

Keep left or right at a fork to choose the road.

## How well it is tested

- The discs were tried in Saturn emulators (Ymir, Yabause and Mednafen) and some earlier ones on a MiSTer. OUTRUN45, the version this builds, has
  not been tested thoroughly yet, and not on a real Saturn.
- Link play has only been tried with two emulators joined together, on an earlier disc. There the other player sees the yellow car in place of Virtua Formula.
- The builder was checked by making the whole disc from the three games and comparing it with the original OUTRUN45. The program and 225 other files of
  241 are the same to the byte. The rest are 13 sound files, recorded again and so never quite identical, and the world map, whose colours are numbered in another order.

## How it works

| Folder | |
|---|---|
| `src/` | the Saturn program, in C |
| `convert/` | turns the games' pictures, roads and sound into the Saturn's files |
| `record/` | plays the arcade game in MAME and the Mega Drive game in Genesis Plus GX to record their sound |
| `tools/` | reads the arcade's ROMs, and rebuilds what the converters need to know of the running game |
| `data/` | measurements: where in the ROMs colours and backgrounds are found, and where and when things were on the screen |
| `docs/` | working notes, with many addresses in the arcade's program |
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
