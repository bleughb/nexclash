# Engine contract

Start: tools/templates/verify_contract.py.
Exceptions: PLAYBOOK 6; supplied R needs natural play.
## Files
nexclash/<engine>.py, asm/<engine>_hooks.asm, docs/profiles/<record>.json (hook hex + symbols, from
`tools/asm2profile.py <engine>`), docs/sites/<engine>.json (new engines: `"register": true`, no row or detector), games/<game>.md,
docs/records/<record>.json. No table: engines.py row + detectors.py, maintainer-merged.
## Module names
REQUIRED (doccheck):
| Name | Contract |
|---|---|
| `is_<engine>(snap)` | True only for this game: machine + the profile's `signature` bytes, or its sites table (SITES.md) |
| `load_profile()` | profile json |
| `auto(a, z80, name, out, say)` | plain + sprite build, boot checks, autosaves stripped, verify each `a.rzx` (`a.quick` = frames), unit tests + negative control, `say()` lines `Plain`, `Sprites`, `Verify`, `Unit`, `Result : PASSED / FAILED`; True = PASS |
| `verify(patch, rzx_path, stop=None, collect=0, progress=None)` | `(Counter, examples[, states])`; failure keys end in `!`; `collect=N`: N states a site kind for unit tests. Free-run (no RZX): `(patch, z80, rzx=None, frames, keys, ...)` |
| `unit_tests(patch, states, neg...)` | cases the RZX misses, negative control -> Counter |
| `CMP` | `hooklib.CMP_R` (all but T, MEMPTR); exceptions above |

REQUIRED, painting (older: paint_legacy.json; `NO_SPRITES = True`: only `scenery_map`):

| Name | Contract |
|---|---|
| `RECOLOUR = {...}` + `recolour(nex_bytes, cmap)` | one colour + pattern table per figure type a paint file replaces (COLOURS.md) |
| `RECOLOUR['roles']`, `paint_figures(nex)` | figpaint.py: body, inside, outline: an entry each, run-time colours only there; 1 px margin round EVERY figure, outlined or not (over 128 sprites / patterns, pace under 0.96: ask the owner); gives the outline option |
| `COLOURS`, `colour_identity(peek)` (+ `nex_peek` 128K) | map (`recolour.build_colours_path`) |
| `scenery_map(peek)` | attribute + tile map for a Layer 2 paint (`= scenerypaint.ula_map`) |

OPTIONAL:

| Name | Contract |
|---|---|
| `load_colours()`, `sheets(...)` / `capture(...)` | COLOURS.md |
| `figure_blocks(nex)` | {picture or kind: its 16-colour block}, if not the first (nxcrassets.py) |
| `playercolour.toggle(nex)` | old option |
| `negative_patch(patch)` / `negative_patches(...)` | negative controls |
| `boot_check(nex, z80, patch)` | 128K's own |
| `DECISIONS` | for `auto --decisions` |
| `hook_times(checker)` | hooks' T (original, build): looppace.py |
| `INTERIORS`, `TAIL_ADDR`, `ROM_ORG`, `ALT_PAGE` | addresses |
| `delivery_tests(start, tapes)` | tape route (outputs.json `tape`): TAP1 loads every level, no prompt; negatives fail |

`auto` sets only unset publisher/colours_by/fix_label.

Outputs: `NAME_sprites[_loading].nex`, sets `NAME_SET[_loading].nex`, `NAME.nex` plain; others, toggles: `NAME_outputs.json`. Tape sets: snapshot = start state, `a.tape` ->
nexclash/tapeset.py `load`, blocks by content; record `inputs.tapes`.

## The patch object
`name`, `sites` [(addr, original, new)], `apply(snap)`; the rest and replaced loader prefixes: ENGINE_TEMPLATES "The patch object".
Pictures made at start-up (new builds): `start_pictures` = `startauto.auto(...)` (worked out by itself), or a `startpics.Recipe` that gives the engine's pictures byte for byte from the
player's copy; no .nex or patch carries them (`python -m nexclash.derived`).

## Traps
- A view may be copied twice with nothing drawn between: the second copy shows the same list; only a write between fails.
- No DI in a hook: it loses frame interrupts (BULK.md, `hlib_late`).
- A hook page at 0x0000-0x3FFF: ROM back round every CALL of a game routine that writes there
  (`python -m nexclash.hookpage ENGINE --rzx R`).
- Every fixed list: maximum measured over the whole recording; overflow fails by name.
- Layer 2 write-mapped, interrupts on: what an interrupt writes (stack, variables) is at 0x4000 or above.
- `HLIB_R_ISR`: the address the interrupt vector gives, not a routine inside it.
- A mask's own light rim is outline entries, not body.
- Stack bytes below the END SP are dead: never compared.
- Lines given back by a fixed cut: less the hook's own entry lines.

## Hook library (new engines; old ones keep theirs)
asm/lib/hlib_*.asm + nexclash/hooklib.py: HLIB_SPEED_IN/_OUT (alt ROM: _SP), HLIB_R_IN/_OUT
(interrupts on: HLIB_R_ISR), HLIB_IFF_DI/_EI; pace: hlib_pace_wait, seconds: hlib_long_wait; sprites: write NextReg 0x4B, hlib_commit. unit_tests: `hooklib.every_site` (`windows=`), `hide_cases`. Record: `hooklib.FILES` in `shared_data`.
ENGINE_TEMPLATES.

## Verify loop
At each site run original and patched code from a copy to return (`simpool.machine`),
compare memory, sprite pixels; 5 failures a key. At EVERY hook exit compare `hooklib.CMP_R`; a register left out: the notes
name the address that overwrites it (tools/deadcheck.py). Count site writes and jumps into
INTERIORS (1-byte first instruction: count the next bytes against its count, SEQUELS). Z80N: verifiers use `z80n.install(sim, nextreg)`.
Fail if a hook writes the alternate ROM
A hook round a routine meets the original at its CALLER return; skip nested sites (`span`).
New games: `visiblecheck.report(checks, method, checked, figure, original)` (`Settled`, `held_cells`); none, no stamp.
Several recordings: judge each `runchecks.RUN[mine:]`.
Shortcut: patched N calls, then trampoline + original.

## Look checks
| Call | Fails on |
|---|---|
| `figoutline.Hidden` / `report` | outline or inside dots alone beside a covered part (patch.covered-outline); limit: count + reason, printed |
| `lookcheck.Own` / `own` | body dots unlike the ORIGINAL's screen or picture (`lit`); new: say `source=` |
| `lookcheck.Ways` / `ways` | a kind a sprite in some passes only, undeclared |
| `spritecheck.Passes` / `report` | a shown figure with no sprite |

A "none" is never the empty dot; outside a window check what was WRITTEN (`lookcheck.written_outside`).

## Record (docs/records/<record>.json)
nexclash/records.py.
