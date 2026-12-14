# Dependencies

Everything outside this repository that nexclash uses, with maker, licence and source. Game files are not dependencies:
the toolkit never downloads them (your game: README.md; reference files: docs/MAINTAIN.md).
Check what is installed: `python tools/depcheck.py --for convert|build|maintain` (`--json` for scripts and agents; also
`nexclash.py deps`). It only looks; it never downloads, builds or installs anything.
convert = patch a game with an existing engine; build = a new game through the stages and `contribute`; maintain = CI,
releases, pull requests. Cells: required, optional or `-` (not used).

## First run in a checkout (agent: do this; people: the same by hand)
1. Run `python tools/depcheck.py --for convert` (or build, maintain).
2. If items are missing, show the user each with name, licence, source and the exact install command it prints.
3. Ask: "shall I install these, or will you?"
4. Install only after an explicit yes: only the listed items, at the listed versions, from the listed sources; nothing else;
   no administrator rights unless the user says so. Manual downloads are the user's. A managed system Python needs `--break-system-packages` on pip.
5. If the user installs them, wait and rerun the check. Record nothing about the user.
6. Offer optional items separately, with what each buys.

## Table
Generated from `docs/dependencies.json` (`python tools/depcheck.py --table`); `python selftest.py --tools-ci` fails when
they differ. Python packages take their version from `requirements.txt` (SkoolKit 10.2 only), sjasmplus and ZX0 from their
pin.json. Bundled = in this repository, not a download. "not verified" = licence, author or source could not be checked.

<!-- deps:begin -->
| Name | For | convert / build / maintain | Version | Licence | Author | Source | Install |
|---|---|---|---|---|---|---|---|
| Python | runs everything. | required / required / required | >=3.10 (CI: 3.12) | PSF-2.0 (Python Software Foundation licence) | Python Software Foundation | https://www.python.org/downloads/ | Windows: download the installer from https://www.python.org/downloads/; Macos: download the installer from https://www.python.org/downloads/; Linux: your distribution package python3 with venv and pip |
| SkoolKit | snapshots, ROM, emulation (every command); 10.2 only. | required / required / required | >=10.2,<10.3 | GPL-3.0-or-later | Richard Dymond | https://skoolkit.ca | python -m pip install -r requirements.txt |
| Pillow | colour sheets, recolour, previews. | required / required / required | >=9 | MIT-CMU | Jeffrey 'Alex' Clark and contributors | https://github.com/python-pillow/Pillow | python -m pip install -r requirements.txt |
| NumPy | a handful of engines' builds and checks. | required / required / required | >=1.26 | BSD-3-Clause (plus 0BSD, MIT, Zlib, CC0-1.0 parts) | NumPy Developers | https://github.com/numpy/numpy | python -m pip install -r requirements.txt |
| jsonschema | validates the contributor recipe (.nxcr) every patch writes. | required / required / required | >=4.18 | MIT | Julian Berman | https://github.com/python-jsonschema/jsonschema | python -m pip install -r requirements.txt |
| filelock | one writer at a time for the .nxcr/knowledge files. | required / required / required | >=3.12 | MIT | Bernat Gabor (tox-dev) | https://github.com/tox-dev/filelock | python -m pip install -r requirements.txt |
| git | checkout, contribution flow, doccheck/learncheck diffs. | - / required / required | any | GPL-2.0-only | The Git project | https://git-scm.com/downloads | Windows: download the installer from https://git-scm.com/download/win; Macos: xcode-select --install (or https://git-scm.com/download/mac); Linux: your distribution package git |
| GitHub CLI (gh) | opening pull requests and watching their checks; not needed to contribute through `nexclash.py contribute`. | - / optional / required | any | MIT | GitHub (cli/cli) | https://cli.github.com/ | see https://github.com/cli/cli#installation (official installers and packages) |
| ruff | the lint step of CI (run it before you push). | - / optional / required | ==0.16.8 | MIT | Astral Software Inc. | https://github.com/astral-sh/ruff | python -m pip install ruff==0.16.8 |
| sjasmplus | assembling hook sources (asm/); builds read stored hex, so convert and build never need it. Bundled: bundled static Linux x86-64 binary in tools/sjasmplus/. | - / optional / required | 1.24.0 (tools/sjasmplus/pin.json) | BSD-3-Clause (tools/sjasmplus/LICENSE-sjasmplus.md) | z00m128 (licence file names aprisobal) | https://github.com/z00m128/sjasmplus | Linux x86-64: bundled, nothing to install. Elsewhere: python tools/sjasmplus/sjasm.py --build (clones the pinned tag; needs git, make, a C++ compiler) |
| C compiler (cc, gcc or clang) | builds the bundled ZX0 once, which is what makes the .nxc patch file; also tools/probes/batman_replay.c (one game, maintainers). Without it a build keeps its .nex files. | optional / optional / optional | any | varies by compiler | varies by compiler | not verified (varies by compiler) (not verified) | Windows: gcc or clang on PATH (or skip it: download zx0.exe, next row); Macos: xcode-select --install; Linux: your distribution package build-essential (or gcc) |
| ZX0 compressor | compresses blocks for the .nxc patch file; a hand-back holds it, so build needs it; applying or listing a .nxc never needs it. Bundled: C sources in tools/zx0/. | optional / required / optional | commit ecde3a2 (tools/zx0/pin.json) | BSD-3-Clause (tools/zx0/LICENSE-zx0) | Einar Saukas | https://github.com/einar-saukas/ZX0 | sources are bundled in tools/zx0/ and built on first use by the C compiler above; Windows without a compiler: tools/zx0/README.md (download upstream zx0.exe, SHA-256 in pin.json) |
| Fuse | records .rzx replays (docs/RECORDING_CHECKLIST.md) for proof of a build. | optional / optional / optional | any | GPL-2.0-or-later | Philip Kendall (project contact) | https://fuse-emulator.sourceforge.net/ | see https://fuse-emulator.sourceforge.net/ (Windows installer, macOS port, Flathub or distribution packages) |
| CSpect | trying a .nex before hardware (run_cspect.bat). | optional / optional / optional | any | proprietary freeware; its page says distribution is not permitted | Mike Dailly | https://mdf200.itch.io/cspect | download from https://mdf200.itch.io/cspect yourself (do not redistribute) |
| MAME | trying a .nex (tbblue). | optional / optional / optional | any | GPL-2.0 (most files BSD-3-Clause) | The MAME Development Team | https://www.mamedev.org/release.html | see https://www.mamedev.org/release.html |
| JNext | headless play-through checks of a build (docs/CHECKS.md); also $NEXCLASH_JNEXT. | - / optional / optional | 1.1.104+ (docs/CHECKS.md) | GPL-3.0 | Jorge Gonzalez Villalonga (ZXjogv) | https://github.com/jorgegv/jnext | download a release from https://github.com/jorgegv/jnext (releases page) |
| Ghostscript and GhostPCL | renders a printer job (PostScript/PCL) to a picture in the SD-save work (nexclash/sdsave.py). | - / optional / optional | any | GNU AGPLv3 or a commercial licence (Artifex: most of its products, Ghostscript among them; GhostPCL not named on that page) | Artifex Software, Inc. | https://ghostscript.com/licensing/index.html | see https://ghostscript.com/ ; $NEXCLASH_GS and $NEXCLASH_GPCL name the programs |
| PyPy | faster runs of the survey and the gate, which run under PyPy as well (docs/PLAYBOOK.md); same output. | - / optional / optional | any | MIT (bundled parts under their own licences) | The PyPy Team | https://www.pypy.org/download.html | download from https://www.pypy.org/download.html (Windows zip, macOS and Linux tar.gz; Homebrew formula on macOS) |
<!-- deps:end -->

## Attribution
nexclash is GPL-3.0-or-later (LICENSE) and bundles only the items in THIRD-PARTY-NOTICES. Every other row is the work of
its authors under its own licence, installed from its official source by the user (or by the agent at the user's yes); nexclash
does not redistribute them. Licences and authors were read from the installed package metadata or licence files where the
item was installed, otherwise from the project's official page.
