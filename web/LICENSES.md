# Software that the web page uses

Each part keeps its own licence. The rest of this repository is not covered by them.

| Part | Where | What it does here | Licence |
|---|---|---|---|
| [Pyodide](https://github.com/pyodide/pyodide) 0.27.7 | `web/pyodide/` | runs the converters, with CPython 3.12 | [MPL 2.0](https://github.com/pyodide/pyodide/blob/0.27.7/LICENSE), CPython: [PSF](https://docs.python.org/3.12/license.html) |
| [NumPy](https://github.com/numpy/numpy) 2.0.2 | `web/pyodide/` | arithmetic | [BSD](https://github.com/numpy/numpy/blob/v2.0.2/LICENSE.txt) (also inside the package) |
| [Pillow](https://github.com/python-pillow/Pillow) 10.2.0 | `web/pyodide/` | pictures | [HPND](https://github.com/python-pillow/Pillow/blob/10.2.0/LICENSE) (also inside the package) |
| [ymfm](https://github.com/aaronsgiles/ymfm) by Aaron Giles | `web/src/ymfm/`, in `web/lib/arcade.wasm` | the arcade's YM3438 | [BSD](src/ymfm/LICENSE) |
| `gew.cpp`, `multipcm.cpp` by Miguel Angel Horna, from [MAME](https://github.com/mamedev/mame) 0.264 | `web/src/gew/`, in `web/lib/arcade.wasm` | the arcade's sample player | [BSD](https://opensource.org/license/bsd-3-clause) |
| [z80](https://github.com/superzazu/z80) by Nicolas Allemand | `web/src/z80.c`, in `web/lib/arcade.wasm` | the arcade's sound processor | [MIT](src/z80-LICENSE) |
| [Genesis Plus GX](https://github.com/libretro/Genesis-Plus-GX), commit 5d0164b, unchanged | `web/lib/mega.wasm` | the Mega Drive | [its own, not for commercial use](lib/mega-LICENSE.txt) |

`web/src/build.py` makes `web/lib/` and `web/program/` from their sources.

While it builds a disc the page also loads the standard boot header of Saturn discs from [libyaul](https://github.com/yaul-org/libyaul) on GitHub.
