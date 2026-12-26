# Engine contract

Start with tools/templates/verify_contract.py (CMP_R, measured coverage, stable case reruns).
Exact where cheap (exceptions: PLAYBOOK 6). Supplied-R replay also needs natural-play validation.

## Files (one game = one engine; CLAUDE.md "Keep changes additive")
nexclash/<engine>.py, asm/<engine>_hooks.asm, docs/profiles/<record>.json (hook hex + symbols, from
`tools/asm2profile.py <engine>`), docs/sites/<engine>.json (new engines: `"register": true`, no row or detector), games/<game>.md,
docs/records/<record>.json. No table possible: engines.py row + detectors.py, maintainer-merged.

## Module names
REQUIRED (doccheck):

| Name | Contract |
|---|---|
| `is_<engine>(snap)` | True only for this game: machine + the profile's `signature` bytes, or its sites table (SITES.md) |
| `load_profile()` | the profile json (`_profile_path()`) |
| `auto(a, z80, name, out, say)` | plain + sprite build with boot checks, autosaves stripped, verify each `a.rzx` (`a.quick` = frames), unit tests + negative control, `say()` lines `Plain`, `Sprites`, `Verify`, `Unit`, `Result : PASSED / FAILED`; True on PASS |
| `verify(patch, rzx_path, stop=None, collect=0, progress=None)` | differential test (PLAYBOOK 6) -> `(Counter, examples[, states])`; failure keys end in `!`; `collect=N`: N states per site kind for the unit tests. Free-run engines (no RZX) take `(patch, z80, rzx=None, frames, keys, ...)` |
| `unit_tests(patch, states, neg...)` | cases the RZX misses + the negative control -> Counter, failures end in `!` |
| `CMP` | default: all but T, MEMPTR (`hooklib.CMP_R`); exceptions as above |

REQUIRED, painting (owner; older: docs/paint_legacy.json; `NO_SPRITES = True`: `scenery_map` only; board-tested: BULK.md):

| Name | Contract |
|---|---|
| `RECOLOUR = {...}` + `recolour(nex_bytes, cmap)` | one colour + pattern table per figure type a paint file replaces (COLOURS.md) |
| `RECOLOUR['roles']`, `paint_figures(nex)` | figpaint.py: body, inside, outline: an entry each, a run-time colour only in its part's, the rest for paint; 1 pixel margin round EVERY figure, outlined or not (over 128 sprites / patterns, pace under 0.96: numbers to the owner); gives the outline on/off option |
| `COLOURS`, `colour_identity(peek)` (+ `nex_peek` 128K) | map path (`recolour.build_colours_path`); its meaning |
| `scenery_map(peek)` | attribute + tile map for a later Layer 2 paint (`= scenerypaint.ula_map`) |

OPTIONAL:

| Name | Contract |
|---|---|
| `load_colours()`, `sheets(...)` / `capture(...)` | sheet capture (COLOURS.md) |
| `playercolour.toggle(nex)` | builds before 2026-12-26: player in the game's colour as option |
| `negative_patch(patch)` / `negative_patches(...)` | broken builds for the negative controls |
| `boot_check(nex, z80, patch)` | 128K: its own boot check (nextboot.check: 48K only) |
| `DECISIONS` | build facts for `auto --decisions` |
| `INTERIORS`, `TAIL_ADDR`, `ROM_ORG`, `ALT_PAGE` | interiors (no jumps into them), tail and hook addresses |
| `delivery_tests(start, tapes)` | tape route (outputs.json `tape`): start + TAP1 alone loads every level, no prompt; negatives fail |

`auto` sets only unset publisher/colours_by/fix_label; NEX bytes stay as built.

Outputs (nxcout.manifest): `NAME_sprites[_loading].nex`, sets `NAME_SET[_loading].nex`,
`NAME.nex` plain; others, toggles: `NAME_outputs.json`. Tape sets: snapshot = start state, `a.tape` ->
nexclash/tapeset.py `load`, blocks by content; record `inputs.tapes`.

## The patch object (what z80tonex.convert and nextboot.check read)
`name`; `sites` = [(addr, original bytes, new bytes)]; `apply(snap)` refuses differing bytes; `stub_extra` + `setup_call` (setup code the stub runs), `hook_page_data`,
`extra_banks` {bank: bytes}, `uses_printer_buffer`, `tail_addr` (below 0xC000; no place: card patch.tail-restore); alt-ROM hooks:
`altrom = (lo, hi)` + `page` (8K image over Sinclair's ROM, z80tonex.altrom_whole); ROM bytes below 0x2000 (a JP into the hooks at a
ROM routine, Cauldron): `altrom_low = (RAM page, 8K image of 0x0000-0x1FFF)` - with `altrom =
(0x2000, 0x4000)` the whole image is the build's, not NextZXOS's ROM3 (BRIEFING C2 #5;
altrom_fill copies it, nextboot.check compares it); 128K ROM 0 read with alt ROM on: `altrom0 = (lo, hi)` (ROM 0 + those bytes, altrom0); older strategies `slot1`,
`keep_printer_buffer`, `max_tail`. New verifiers' alt ROM image: nextboot.alt_image.

For replaced loader prefixes, `nextboot.rom_paths(..., start_pc=ENTRY)` requires exact
boot register/R/RAM proof with and without NEXLOAD; it reports the first entry frame (missing: incomplete). Decoded recordings: full audit. Never waive loader addresses (`rom_paths_known`).

## Hook library (new engines; old ones keep theirs)
asm/lib/hlib_*.asm + nexclash/hooklib.py: HLIB_SPEED_IN/_OUT (alt ROM: _SP), HLIB_R_IN/_OUT
(default), HLIB_IFF_DI/_EI; pace: hlib_pace_wait; sprites: hlib_pc_upload, hlib_commit, hlib_draw16. unit_tests: `hooklib.every_site`, `hide_cases`. Record: `hooklib.FILES` in `shared_data`.
ENGINE_TEMPLATES.

## Verify loop (adapt chuckie.verify with tools/templates/verify_contract.py)
At each RZX hook site run original and patched code from a copy to return (`simpool.machine`),
compare CMP, memory, sprite pixels; keep 5 failures per key. Count site writes and jumps into
INTERIORS (1-byte first instruction: count the next bytes against the site's own count, SEQUELS). Z80N in hooks: verifiers use `z80n.install(sim, nextreg)`.
Fail if a hook writes the alternate ROM (lost)
A hook round a routine meets the original at its CALLER return; skip nested sites (`span`).
New games (order >= 440): `visiblecheck.report(checks, method, checked, figure, original)` - screen colour cells; no report, no verified stamp.
Shortcut (Nemesis): the full patched path for the first N calls, then trampoline + original.
`simpool.machine`: one simulator a slot, named.

## Record (docs/records/<record>.json)
Fields: nexclash/records.py; feasibility: docs/LEARNING.md 6. `records deps <record>`: dependencies.
