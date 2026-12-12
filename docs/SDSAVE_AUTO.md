# SD save in `auto` and the NXC (design, 2026-12-12)

The plan for making the SD module (docs/SDSAVE.md) part of the normal `auto` build and its .nxc, with
"Skip manual check" as a menu option. What was built and checked is in docs/SDSAVE.md "In auto and the NXC".

## Where SD goes in

- **Only the generic path, and only when it makes no sprite build.** `auto` hands a snapshot to a dedicated
  engine (`nexclash/engines.py`) when one recognises it; that path is not touched, so every engine's output stays
  as it is. The generic path (no engine: `buildcore._cmd_auto`) makes the plain conversion `NAME.nex` and, for a
  TID-style game, `NAME_sprites.nex`. Text adventures, utilities and most programs that save are "unknown engine":
  they get `NAME.nex` and, today, no .nxc at all ("NXC: not made - no sprite build").
- **Detection decides, not an option.** After the plain conversion, the new module `nexclash/sdauto.py` runs
  `sdsave.scan`. The SD build is made when the scan has a *sure* find the module *takes over* (a ROM tape call with
  its registers set, a program's own SA-BYTES copy, a changed channel P, COPY), or when `manualskip.find` finds a
  manual check (the option rides on the SD build). Nothing found: no SD build, the run is as before plus one
  report line.
- **Outputs.** `NAME_sd.nex` (plain conversion + SD module, `sdsave.build`'s own placement) and, when a manual
  check is found, `NAME_sd_skipmanual.nex` (the same build with the skip written). `NAME.nex` stays the plain
  conversion, byte for byte as before. The PRINTER.CFG template is left in the output folder (never over one).
- **A sprite build and SD together are not made yet.** When the generic path made `NAME_sprites.nex`, sdauto only
  reports what the scan found ("not added to the sprite build"); the sprite build is unchanged. Combining SdPatch
  with TidPatch (both own alt ROM image 1) is later work, and an owner decision for verified games.
- Both builds go through `finish_outputs` (automap off, boot from $0A, the NEXLOAD printer-buffer check) and the
  ROM path check like every other build in the folder.

## The NXC

- sdauto writes `NAME_outputs.json` (docs/ENGINE_CONTRACT.md "Outputs"): `default` = `NAME_sd.nex`, `plain` =
  `NAME.nex`, and, with a manual check, one toggle:
  `"Skip manual check": {"logic": true, "what": manualskip.WHAT, "default": "NAME_sd_skipmanual.nex"}`.
- `nxcout.package` then makes `NAME.nxc` from the SD build exactly as it does for a sprite build: the target is
  the .z80, the main line is the SD build, and the toggle is a logic toggle (kind 4) whose PRF1 `toggle_1` line
  nxcout writes. A toggle must be the same build with only its own bytes changed: the two builds differ only in
  the 2-byte A-code GOTO at each site, which sdauto checks before declaring it, and `nxcout.make` checks again
  (applied with the toggle the .nxc gives `NAME_sd_skipmanual.nex` exactly, without it `NAME_sd.nex`).
- The toggle starts off (every NXC toggle does), which is the owner's "off by default".
- The main line: the format fixes it and calls it "Colour clash fix" unless `fix_label` is set. An SD-only patch
  sets it to `SD Card Support` (owner, 2026-12-12; unless `--fix-label` is given): on = the SD build, off = the
  player's own file, which the Next loads as the plain conversion (tape saving). It is on by default: the format
  starts every main line `[ ON]` and has no other default to set. The packager checks the off side gives the
  player's file exactly (`nxcout.check_main_off`).

## "Skip manual check" on every build (owner, 2026-12-12)

- Every build whose snapshot has a manual check manualskip finds offers the toggle, off by default: dedicated
  engines and generic sprite builds as well as SD builds. SD builds keep their own (above).
- The others get it in `nxcout.package`, after the build is finished and before `make`
  (`nxcout.add_manual_skip`), so no engine code changes and no base output changes: each build the .nxc carries
  gets a twin `..._skipmanual.nex`, the finished file with manualskip's bytes written at the sites. The build's
  own banks are searched again with manualskip.find, and every snapshot site must be there unchanged (engines
  move and patch code); the engine's own toggle builds must hold them too. Otherwise the toggle is not offered.
- `nxcout.check_skip_toggle` then checks the .nxc: off = the base build, on = the twin, the difference exactly the
  sites' changed bytes. For the SD toggle too.
- Engines with their own `tape_packager` and the engines' release commands get it too (owner, 2026-12-13):
  `nxcout.nxc_make` / `nxcout.run_make` wrap their `nxc.make` / `nxc.py make`, and `nxcout.make` adds it when a
  `tape_packager` calls it; the start state (`--start`) is searched. Builds already at 4 toggles are left as they
  are. With `--no-nxc` (selftest's rebuilds) nothing is added.
- Released .nxc files are not re-made: a released game gains the option when it is rebuilt or reworked.
- Engine games' .nxc: `auto` / `patch` / `new` / `contribute` all end in `nxcout.package`, which calls `make` or
  the engine's `tape_packager`; some engines also have their own release commands (such as `python -m nexclash.cauldron_2 nxc`,
  tape targets), which offer it through `nxcout.nxc_make` / `run_make` (docs/SDSAVE.md "Skipping a manual check").

## Existing builds stay byte-identical

- Engine games: `_cmd_auto` returns from the engine branch before any SD code runs.
- Generic sprite games (TID): `NAME.nex` and `NAME_sprites.nex` are built by the same calls as before; sdauto
  writes no file for them and no `NAME_outputs.json` (which would change their manifest).
- Every record in docs/records is built by a dedicated engine; none goes through the unknown-engine branch.
- buildcore.py is in records.ALWAYS, so every game is "affected": the proof is `selftest.py --affected` (rebuilds,
  output MD5s against the records) with `NEXCLASH_REFERENCE` set, plus `--canary`, `--tools` and the sdsave
  module test.

## Tests

- `sdauto.selfcheck` (no game data; in `python -m nexclash.sdsave check`): a synthetic 48K snapshot that saves
  through the ROM, and one with a planted Level 9 question routine: the right outputs, outputs.json and the
  toggle's bytes; a snapshot that saves nothing gets no SD build. Negative control: a skip build with a byte
  beyond the sites changed must be refused as a toggle.
- Gnome Ranger Part 1 (128K, the D: database, read-only; copied to a work folder): `auto` makes `NAME.nxc` whose
  menu holds "Skip manual check", and `nxc.apply` gives both variants exactly
  (`python -m nexclash.sdauto nxccheck GAME.z80`: the user's own file, copied to a temporary folder).
