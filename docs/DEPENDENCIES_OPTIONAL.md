# Optional tools

Nothing here is needed to convert or build a game. Each row is a tool that helps when it is installed: an emulator to
try a game or a build, a faster interpreter, an extra. Generated from `docs/dependencies.json`
(`python tools/depcheck.py --table optional`); `python tools/depcheck.py --all` shows which are installed. The main
list, the rules for installing and the attribution note are in `docs/DEPENDENCIES.md`. This page has no size limit of
its own: each row may take at most 700 characters, so a new tool is one more row.

<!-- deps:begin -->
| Name | For | convert / build / maintain | Version | Licence | Author | Source | Install |
|---|---|---|---|---|---|---|---|
| C compiler (cc, gcc or clang) | builds the bundled ZX0 once, which is what makes the .nxc patch file; also tools/probes/batman_replay.c (one game, maintainers). Without it a build keeps its .nex files. | optional / optional / optional | any | varies by compiler | varies by compiler | not verified (varies by compiler) (not verified) | Windows: gcc or clang on PATH (or skip it: download zx0.exe, next row); Macos: xcode-select --install; Linux: your distribution package build-essential (or gcc) |
| Fuse | records .rzx replays (docs/RECORDING_CHECKLIST.md) for proof of a build. | optional / optional / optional | any | GPL-2.0-or-later | Philip Kendall (project contact) | https://fuse-emulator.sourceforge.net/ | see https://fuse-emulator.sourceforge.net/ (Windows installer, macOS port, Flathub or distribution packages) |
| OverSpec | trying a .nex before hardware (run_overspec.bat, tools/playtest.py); plays the build in the alpha check; it has an MCP tool an assistant can drive. | optional / optional / optional | any | not verified (its page names none) | Jon Attree | https://github.com/jattree/overspec (not verified) | download a release from https://github.com/jattree/overspec (releases page: Windows, Linux, macOS) yourself; $NEXCLASH_OVERSPEC names the program |
| CSpect | trying a .nex before hardware (run_cspect.bat); it has an MCP tool an assistant can drive. | optional / optional / optional | any | proprietary freeware; its page says distribution is not permitted | Mike Dailly | https://mdf200.itch.io/cspect | download from https://mdf200.itch.io/cspect yourself (do not redistribute) |
| MAME | trying a .nex (tbblue). | optional / optional / optional | any | GPL-2.0 (most files BSD-3-Clause) | The MAME Development Team | https://www.mamedev.org/release.html | see https://www.mamedev.org/release.html |
| JNext | headless play-through checks of a build (docs/CHECKS.md); also $NEXCLASH_JNEXT. | - / optional / optional | 1.1.104+ (docs/CHECKS.md) | GPL-3.0 | Jorge Gonzalez Villalonga (ZXjogv) | https://github.com/jorgegv/jnext | download a release from https://github.com/jorgegv/jnext (releases page) |
| Ghostscript and GhostPCL | renders a printer job (PostScript/PCL) to a picture in the SD-save work (nexclash/sdsave.py). | - / optional / optional | any | GNU AGPLv3 or a commercial licence (Artifex: most of its products, Ghostscript among them; GhostPCL not named on that page) | Artifex Software, Inc. | https://ghostscript.com/licensing/index.html | see https://ghostscript.com/ ; $NEXCLASH_GS and $NEXCLASH_GPCL name the programs |
| PyPy | faster runs of the survey and the gate, which run under PyPy as well (docs/PLAYBOOK.md); same output. | - / optional / optional | any | MIT (bundled parts under their own licences) | The PyPy Team | https://www.pypy.org/download.html | download from https://www.pypy.org/download.html (Windows zip, macOS and Linux tar.gz; Homebrew formula on macOS) |
<!-- deps:end -->
