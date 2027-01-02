# Software list

Everything you need, or may want, to use NexClash and NexNhance.

**Minimum:** Python 3.10 or newer, the Python packages in `requirements.txt`, ZX0, and your own copy of the game.
**Best setup:** the minimum, plus a Spectrum Next with the NXC loader, OverSpec or CSpect to try games on your computer, Fuse to
record your play and, to add games, git, sjasmplus, JNext and an AI assistant.

No emulator is needed to patch a game. Check your computer with `python tools/depcheck.py` (to add games: `--for build`;
`--all` shows the optional rows too). It only looks; it installs nothing. Licences, authors and install commands:
[DEPENDENCIES.md](DEPENDENCIES.md) and [DEPENDENCIES_OPTIONAL.md](DEPENDENCIES_OPTIONAL.md).

## To patch a game
| Software | What for | Needed? | Version | Where to get it |
|---|---|---|---|---|
| Python | runs everything | must | 3.10 or newer | https://www.python.org/downloads/ |
| SkoolKit | reads the snapshot, runs the game for the checks | must | 10.2 only | `python -m pip install -r requirements.txt` (https://skoolkit.ca) |
| Pillow | pictures and colour sheets | must | 9 or newer | the same command (https://github.com/python-pillow/Pillow) |
| NumPy | some games' builds and checks | must | 1.26 or newer | the same command (https://github.com/numpy/numpy) |
| jsonschema | checks the recipe file written with each patch | must | 4.18 or newer | the same command (https://github.com/python-jsonschema/jsonschema) |
| filelock | keeps two runs from writing one file | must | 3.12 or newer | the same command (https://github.com/tox-dev/filelock) |
| ZX0 compressor | makes the `.nxc` patch file; without it you only get `.nex` files | recommended (must to get a `.nxc`) | commit ecde3a2 | the source is included and a C compiler builds it by itself. Windows: download `zx0.exe` as `tools/zx0/README.md` says (https://github.com/einar-saukas/ZX0) |
| C compiler (cc, gcc or clang) | builds ZX0 once | recommended on macOS and Linux; Windows can use `zx0.exe` | any | macOS: `xcode-select --install`; Linux: your distribution's `build-essential` or `gcc` |
| Next ROM file `enNextZX.rom` | a few games' builds check against it; the message says so | optional | the file `nexclash/common.py` names by MD5 | copy it from your own Next's SD card, `/MACHINES/NEXT/` |

## To try it without a Next
Build with `--nex` to get a file these can open. One of them is enough.

| Software | What for | Needed? | Version | Where to get it |
|---|---|---|---|---|
| OverSpec | opens a build (`run_overspec.bat`, Windows); plays it by itself as a test (`tools/playtest.py`, the alpha check) | recommended | any | https://github.com/jattree/overspec (Windows, Linux, macOS) |
| CSpect | opens a build (`run_cspect.bat`, Windows, which needs the Next ROMs `enNextZX.rom` and `enNxtmmc.rom` in its folder); runs the hardware test suite (`tools/hwtests/`) | recommended | any | https://mdf200.itch.io/cspect |
| MAME | another way to run a build; recipe: docs/LEARNINGS.md 2.7 | optional | any; the recipe was tried with 0.289 | https://www.mamedev.org/release.html |

## To play on the Next
| Software | What for | Needed? | Version | Where to get it |
|---|---|---|---|---|
| NextZXOS | the Next's own system | must | 2.09 or later (the NXC loader asks for it) | on your Next's SD card |
| NXC loader | plays a `.nxc` beside your own copy of the game; its installer also brings ready-made patches | must for a `.nxc`; a `.nex` runs without it | latest release | `nxc-install.zip` at https://github.com/jattree/nxc |
| NXC Card Builder | finds your games on your computer and copies each one beside its patch on the SD card | optional | 0.1.1 | https://github.com/jattree/nxc |
| SD card reader | copies files to the card | must, unless you have another way to copy to the card | any | - |

## To add or check games
You also need everything under "To patch a game"; here ZX0 is a must.

| Software | What for | Needed? | Version | Where to get it |
|---|---|---|---|---|
| git | fetches the code, tracks your changes | must | any | https://git-scm.com/downloads |
| sjasmplus | assembles the new game code | must | 1.24.0 exactly | included for Linux x86-64; Windows: `python tools/sjasmplus/sjasm.py --fetch`; macOS and ARM: `--build` (https://github.com/z00m128/sjasmplus) |
| AI assistant | does the stages with you; it must read files and run commands on your computer | recommended | any that passes `python tools/tiercheck.py` | your choice |
| Fuse | records your play (`.rzx`), the best proof of a build | recommended | any | https://fuse-emulator.sourceforge.net/ |
| JNext | speed test (`tools/speedtest.py`; the only one for a 128K game) and frame checks (`python -m nexclash.pace`, `python -m nexclash.flicker`); needs a NextZXOS SD card image | recommended | 1.1.104 or newer; 1.5.46 is current on 2026-12-25 | https://github.com/jorgegv/jnext |
| GitHub CLI (gh) | opens pull requests; you can send your work without it | optional (must for maintainers) | any | https://cli.github.com/ |
| ruff | the code check of the repository's tests | optional (must for maintainers) | 0.16.8 exactly | `python -m pip install ruff==0.16.8` (https://github.com/astral-sh/ruff) |
| PyPy | makes the survey and the checks faster | optional | any | https://www.pypy.org/download.html |
| Ghostscript and GhostPCL | shows printer output as a picture, for work on saving to SD | optional | any | https://ghostscript.com/licensing/index.html |
| NXC Workbench | opens a patch's `.nxcr` recipe to look at or edit its pictures | optional | 0.1.0 | https://github.com/jattree/nxc |

## NexNhance
NexNhance is the front door: your AI assistant follows its files and fetches one NexClash release for you.

| Software | What for | Needed? | Version | Where to get it |
|---|---|---|---|---|
| NexNhance | the instructions and the safe download | optional; NexClash works without it | current | https://github.com/bleughb/NexNhance |
| Python for NexNhance | runs `bootstrap.py`; no packages needed for this step | must | 3.10 or newer | as above |
| AI assistant for NexNhance | follows `AGENTS.md`; you can also run the two commands yourself | recommended | see its `QUALIFY.md` | your choice |

After the download, the needs are those of the tables above.

`python tools/depcheck.py --selfcheck` compares this page with `docs/dependencies.json`: a missing tool, another version,
another link or another "must" fails the repository's tests.
