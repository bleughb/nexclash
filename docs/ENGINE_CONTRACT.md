# Engine contract

Start with tools/templates/verify_contract.py (CMP_R, measured coverage, stable case reruns).
Exact where cheap; PLAYBOOK 6 permits evidenced exceptions. Supplied-R replay also needs natural-play validation. doccheck checks REQUIRED names only.

## Files (one game = one engine; CLAUDE.md "Keep changes additive")
nexclash/<engine>.py, asm/<engine>_hooks.asm, docs/profiles/<record>.json (hook hex + symbols, from
`tools/asm2profile.py <engine>`), docs/sites/<engine>.json (new engines: `"register": true`, no row or detector), games/<game>.md,
docs/records/<record>.json. No table possible: engines.py row + detectors.py, maintainer-merged.

## Module names
REQUIRED (doccheck):

| Name | Contract |
|---|---|
| `is_<engine>(snap)` | True only for this game: machine + the profile's `signature` bytes at their address, or its sites table (SITES.md) |
| `load_profile()` | the profile json (path from `_profile_path()`) |
| `auto(a, z80, name, out, say)` | the whole run: plain + sprite build with boot checks, autosaves stripped, verify each `a.rzx` (`a.quick` = frames), unit tests + negative control, `say()` report lines `Plain`, `Sprites`, `Verify`, `Unit`, `Result : PASSED / FAILED`; returns True on PASS |
| `verify(patch, rzx_path, stop=None, collect=0, progress=None)` | differential test (PLAYBOOK 6) -> `(Counter, examples[, states])`; failure keys end in `!`; `collect=N` keeps N machine states per site kind for the unit tests. Free-run engines (no RZX: jetpac, loderunner) take `(patch, z80, rzx=None, frames, keys, ...)` |
| `unit_tests(patch, states, neg...)` | cases the RZX does not reach + the negative control (CLAUDE.md rule) -> Counter, failures end in `!` |
| `CMP` | default: all but T, MEMPTR (`hooklib.CMP_R`); exceptions as above |

OPTIONAL for legacy engines; new engines must provide colour sheets and recolour (PLAYBOOK 5):

| Name | Contract |
|---|---|
| `RECOLOUR = {...}` + `recolour(nex_bytes, cmap)` | both or neither (doccheck); docs/COLOURS.md RECOLOUR |
| `COLOURS`, `load_colours()`, `sheets(...)` / `capture(...)` | colour map path (`recolour.build_colours_path`), sheet capture (docs/COLOURS.md) |
| `colour_identity(peek)` (+ `nex_peek(nex)` for 128K) | what a map / sheet means for this build; stored in sheet layouts, compared by recolour (COLOURS.md "Identity") |
| `negative_patch(patch)` / `negative_patches(...)` | the broken builds the negative controls run |
| `boot_check(nex, z80, patch)` | 128K builds: the engine's own boot check (nextboot.check is 48K only) |
| `DECISIONS` | stored build facts for `auto --decisions` (record `rebuild.decisions`) |
| `INTERIORS`, `TAIL_ADDR`, `ROM_ORG`, `ALT_PAGE` | patched-instruction interiors (no jumps into them), tail and hook addresses |
| `delivery_tests(start, tapes)` | a tape route (outputs.json `tape`): start + TAP1 alone (no SIT1) loads every level, no tape prompt; negatives fail; selftest |

`auto` sets only unset publisher/colours_by/fix_label; metadata leaves NEX bytes as built.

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
asm/lib/hlib_*.asm + nexclash/hooklib.py. Hooks: HLIB_SPEED_IN/_OUT (alt ROM: _SP), HLIB_R_IN/_OUT
(default), HLIB_IFF_DI/_EI; pace: hlib_pace_wait; sprites: hlib_pc_upload +
hlib_commit. unit_tests: `hooklib.every_site`, `hide_cases`. Record: `hooklib.FILES` in `shared_data`.
See ENGINE_TEMPLATES.
Displaced CALL to a game helper: if the helper can drop its caller's return (POP AF / RET to leave the caller),
PUSH the original's return address and JP to the helper, never CALL it from the hook
(`lesson.hook-must-keep-callers-return-for-popping-helper`); the verifier ends such an event when SP rises above its entry.

## Verify loop (the part every engine repeats; adapt chuckie.verify with tools/templates/verify_contract.py)
At each RZX hook site, copy state, run original and patched code to return (`simpool.machine`),
compare CMP, memory and sprite pixels; keep 5 failures per key. Count site writes and jumps into
INTERIORS (1-byte first instruction: count the next bytes against the site's own count, SEQUELS). Z80N in hooks: verifiers use `z80n.install(sim, nextreg)`.
A hook wrapping a routine meets the original at its CALLER return (Cauldron 0x6357);
skip nested sites until then (`span`) or they apply twice.
New games (order >= 440): `visiblecheck.report(checks, method, checked, figure, original)` - screen colour cells; no report, no verified stamp.
Return shortcut (Nemesis): push a trampoline, run the original; verify the full patched path
for the first N calls, then the trampoline from the original RET state.
`simpool.machine` keeps one simulator per slot: name concurrent ones apart.

## Record (docs/records/<record>.json)
Fields: nexclash/records.py; new-engine feasibility: docs/LEARNING.md 6. `records deps <record>` lists its dependencies.
