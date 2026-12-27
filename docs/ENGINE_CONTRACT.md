# Engine contract

Start with tools/templates/verify_contract.py.
Exceptions: PLAYBOOK 6; supplied-R replay also needs natural play.

## Files (one game = one engine)
nexclash/<engine>.py, asm/<engine>_hooks.asm, docs/profiles/<record>.json (hook hex + symbols, from
`tools/asm2profile.py <engine>`), docs/sites/<engine>.json (new engines: `"register": true`, no row or detector), games/<game>.md,
docs/records/<record>.json. No table possible: engines.py row + detectors.py, maintainer-merged.

## Module names
REQUIRED (doccheck):
| Name | Contract |
|---|---|
| `is_<engine>(snap)` | True only for this game: machine + the profile's `signature` bytes, or its sites table (SITES.md) |
| `load_profile()` | profile json |
| `auto(a, z80, name, out, say)` | plain + sprite build with boot checks, autosaves stripped, verify each `a.rzx` (`a.quick` = frames), unit tests + negative control, `say()` lines `Plain`, `Sprites`, `Verify`, `Unit`, `Result : PASSED / FAILED`; True on PASS |
| `verify(patch, rzx_path, stop=None, collect=0, progress=None)` | differential test -> `(Counter, examples[, states])`; failure keys end in `!`; `collect=N`: N states a site kind for unit tests. Free-run engines (no RZX) take `(patch, z80, rzx=None, frames, keys, ...)` |
| `unit_tests(patch, states, neg...)` | cases the RZX misses + negative control -> Counter, failures end in `!` |
| `CMP` | default: all but T, MEMPTR (`hooklib.CMP_R`); exceptions as above |

REQUIRED, painting (older: paint_legacy.json; `NO_SPRITES = True`: `scenery_map` only):

| Name | Contract |
|---|---|
| `RECOLOUR = {...}` + `recolour(nex_bytes, cmap)` | one colour + pattern table per figure type a paint file replaces (COLOURS.md) |
| `RECOLOUR['roles']`, `paint_figures(nex)` | figpaint.py: body, inside, outline: an entry each, run-time colours only there; 1 px margin round EVERY figure, outlined or not (over 128 sprites / patterns, pace under 0.96: ask the owner); gives the outline option |
| `COLOURS`, `colour_identity(peek)` (+ `nex_peek` 128K) | map path (`recolour.build_colours_path`); its meaning |
| `scenery_map(peek)` | attribute + tile map for a Layer 2 paint (`= scenerypaint.ula_map`) |

The recipe's pictures (`nexclash/nxcrassets.py`) come from these two; an engine whose figures use other 16-colour blocks than
the first also gives `figure_blocks(nex) -> {picture name or kind: block 0-15}`.

OPTIONAL:

| Name | Contract |
|---|---|
| `load_colours()`, `sheets(...)` / `capture(...)` | COLOURS.md |
| `playercolour.toggle(nex)` | old player option |
| `negative_patch(patch)` / `negative_patches(...)` | broken builds: negative controls |
| `boot_check(nex, z80, patch)` | 128K: own boot check (nextboot.check: 48K) |
| `DECISIONS` | build facts for `auto --decisions` |
| `hook_times(checker)` | hooks' total T (original, build): looppace.py |
| `INTERIORS`, `TAIL_ADDR`, `ROM_ORG`, `ALT_PAGE` | addresses |
| `delivery_tests(start, tapes)` | tape route (outputs.json `tape`): TAP1 loads every level, no prompt; negatives fail |

`auto` sets only unset publisher/colours_by/fix_label.

Outputs: `NAME_sprites[_loading].nex`, sets `NAME_SET[_loading].nex`,
`NAME.nex` plain; others, toggles: `NAME_outputs.json`. Tape sets: snapshot = start state, `a.tape` ->
nexclash/tapeset.py `load`, blocks by content; record `inputs.tapes`.

## The patch object (what z80tonex.convert and nextboot.check read)
`name`; `sites` = [(addr, original bytes, new bytes)]; `apply(snap)` refuses differing bytes; `stub_extra` + `setup_call` (stub setup), `hook_page_data`,
`extra_banks` {bank: bytes}, `uses_printer_buffer`, `tail_addr` (below 0xC000; else patch.tail-restore); alt-ROM hooks:
`altrom = (lo, hi)` + `page` (8K image over Sinclair's ROM, z80tonex.altrom_whole); ROM bytes below 0x2000 (a JP into the hooks at a
ROM routine): `altrom_low = (RAM page, 8K image of 0x0000-0x1FFF)` - with `altrom =
(0x2000, 0x4000)` the whole image is the build's, not NextZXOS's ROM3 (BRIEFING C2 #5;
altrom_fill copies it, nextboot.check compares it); 128K ROM 0 read with alt ROM on: `altrom0 = (lo, hi)` (ROM 0 + those bytes, altrom0); older strategies `slot1`,
`keep_printer_buffer`, `max_tail`. Verifier alt ROM: nextboot.alt_image.

Loader prefixes replaced: `nextboot.rom_paths(..., start_pc=ENTRY)` needs exact
boot register/R/RAM proof with and without NEXLOAD; it reports the first entry frame (missing: incomplete). Decoded: full audit. Never waive loader addresses (`rom_paths_known`).

## Hook library (new engines; old ones keep theirs)
asm/lib/hlib_*.asm + nexclash/hooklib.py: HLIB_SPEED_IN/_OUT (alt ROM: _SP), HLIB_R_IN/_OUT
(default), HLIB_IFF_DI/_EI; pace: hlib_pace_wait; sprites: hlib_pc_upload, hlib_commit, hlib_draw16. unit_tests: `hooklib.every_site` (`windows=`), `hide_cases`. Record: `hooklib.FILES` in `shared_data`.
ENGINE_TEMPLATES.

## Verify loop (as chuckie)
At each hook site run original and patched code from a copy to return (`simpool.machine`),
compare CMP, memory, sprite pixels; keep 5 failures per key. Count site writes and jumps into
INTERIORS (1-byte first instruction: count the next bytes against the site's own count, SEQUELS). Z80N in hooks: verifiers use `z80n.install(sim, nextreg)`.
Fail if a hook writes the alternate ROM (lost)
A hook round a routine meets the original at its CALLER return; skip nested sites (`span`).
New games: `visiblecheck.report(checks, method, checked, figure, original)` (`Settled`, `held_cells`); none, no stamp.
Shortcut: full patched path for N calls, then trampoline + original.


## Look checks (new engines; the build's picture maker cannot judge it)
| Call | Fails on |
|---|---|
| `figoutline.Hidden` / `report` | outline or inside dots alone beside a covered part (patch.covered-outline); a limit: count + reason, printed |
| `lookcheck.Own` / `own` | body dots unlike the ORIGINAL's screen or picture data (`lit`) |
| `lookcheck.Ways` / `ways` | a kind a sprite in some passes only, undeclared |
| `spritecheck.Passes` / `report` | a shown figure without a sprite |

A "none" value is never the empty dot; outside a window check what was WRITTEN (`lookcheck.written_outside`).

## Record (docs/records/<record>.json)
Fields: nexclash/records.py.
