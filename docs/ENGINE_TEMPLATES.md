# Engine templates: the nearest engine to copy (PLAYBOOK 5; STATUS.md lists every engine)

| Engine | Template for |
|---|---|
| build.py TidPatch | Codemasters TID engine (generic builder) |
| any finished engine, unchanged | the same program with other levels: notes `- Engine of: <game>: <evidence>`; its files count as this game's, a change in them proves both |
| chuckie.py | the simplest: 48K, stateless alt-ROM hooks (no RAM page), interrupts on |
| jetpac.py | 16K game, run-time graphics buffers, no RZX (free runs with a key schedule) |
| loderunner.py | XOR plotter, hooks in RAM (the game reads the alt ROM), figures printed as tiles |
| dizzy1.py | pure XOR to the screen: 1-bit shadow screen + Layer 2, outlines, plots at 28 MHz |
| wally2.py | back-buffer composer, interrupts off, every figure on a double-buffered Layer 2 |
| midres.py | interrupts on, all RAM used: hook page at slot 5, CALL-target redirect into a scratch buffer, pattern-slot cache, per-pixel colour map |
| smashtv.py | the game's own plotters into a scratch buffer at slot 7, no frame sync, see-through outline |
| commando.py | 128K BASIC loader, front end, depth from walk boxes, cached solid sprites |
| renegade.py | alt ROM images 0 + 1, loading-screen front end |
| rainbow_z80n.py | full redraw / tile composer, 128K, frame limiter (excluded from the automatic checks: slow) |
| finders_keepers.py | stateless alt-ROM hooks over an XOR plotter, the 2026-11-22 checklist below applied (speed kept on the stack, auto runs units + negatives + desync, hide-hook unit cases) |

Graphics read from the game each frame: `hlib_draw16` (asm/lib/hlib_draw.asm) sends a 16 x 16 1-bit image through a ready table,
30 to 42 T a pattern byte; shifting pixel by pixel costs 90 to 190. Its macros serve other strides. Find a free sprite
with `hlib_slot_free`, and stop at the highest one used.

Smooth scrolling between a game's coarse steps: `asm/lib/glide.asm` (macros: `glide_setup.asm`), checked by `nexclash/glidecheck.py`.
One Copper list holds the sprites and every frame of the glide, so it runs with interrupts on or off.
- Give it: where a step begins (`gl_step`, C = pixels, + = the picture goes left) and where its new figures become a list (`gl_begin`
  ... `gl_tail`); each event with another picture and no step (`gl_cut`); the view's lines, the frames of a step (measured), the pixels
  the edge can hide; whose figure is the hero and where he stands. The head of the file lists every value and macro.
  Smallest user: `asm/lib/glide_selftest.asm`; a game: `asm/fist_ii_smooth.asm`.
- First: every moving picture a sprite, and proof that the columns beside the view are neither shown nor read.
- Check it: the engine's screen model derives from `glidecheck.Copper`, a `glidecheck.View` holds the game's facts, `Reckoner` and
  `follow` compare every frame shown; plant `glidecheck.FAULTS` with `with_fault`. Test left and right: a wrong sign can be right one way.
- The player's option for the old steps is the byte `gl_on` = 0. Record: both asm files in `shared_data`.
- Options, assembled only if defined: `GL_HALF` (offsets in half pixels: 4 in 5 frames), `GL_OWN` (figures that walk glide by their own
  way, `gl_own`; about 30 lines more a list at 28 MHz). Plant `OPTION_FAULTS` too. Steps in 2 to 11 frames. Only across: not up or down.
- The design notes state, so that `python -m nexclash.glidecheck --fits "LINE"` can say fits, fits with an option, or needs own work:
  `- Smooth scrolling facts: axis across; step 4; frames 5; bands 1; edge hidden; figures sprites; ways own; walkers 8; sprites 30; room yes`
  (words: `FACTS` there; `?` = not known).

The game saves to tape: `sdengine.install(self, 'GAME.TAP')`, last in `__init__` (docs/SDSAVE.md "A game with an engine of its own"); else selftest fails.

## New engine checklist (2026-11-22: the six faults one review round found in six engines)
1. New-engine source rules (doccheck, `hooklib.new_engine_problems`): IFF by `HLIB_IFF_DI`, never one `LD A,I`; no
   fixed speed; `HLIB_R_IN` needs `DEFINE HLIB_R_ISR <the game's ISR>` (jump to `hlib_r_isr` for interrupts inside a hook)
   or `; R: interrupts off: <why>` or `; R: own interrupt routine: <what adds the counts>`; sprites need NextReg 0x4B written. A hold of seconds: `hlib_long.asm` (hlib_pace
   holds 13 frames). A hook that must hold interrupts off takes the frame interrupt it held off at its exit: `hlib_late.asm`. Speed: hooks keep the caller's NR 7. Alt-ROM hooks (no RAM) use `HLIB_SPEED_IN_SP` / `HLIB_SPEED_OUT_SP`
   (asm/lib/hlib_speed.asm, included BEFORE its first use: it holds macros; the libraries with code go to the end); never write a constant to NR 7 on the way out. `hooklib.speed_audit` (selftest
   --tools) refuses one; the verifier enters unit cases at all four speeds, a negative control leaves 28 MHz.
   The game's own test model answers the latch's ports with `hooklib.SpeedPorts` (a stray 0x243B / 0x253B fails a sound build).
   Offenders that came in before CI ran the audits are listed in `docs/audit_open.json` (real defects, shrink-only:
   `selftest.py --rules` and `--tools` fail a new file, a higher count or a stale pin).
2. auto(): runs `unit_tests` and the negative controls itself, fails a run with no coverage, and a replay that loses
   sync fails (`on_desync`). doccheck checks the calls (AUTO_LEGACY lists the older engines). It counts the
   negatives with `runchecks.negatives(runchecks.RUN, {control: caught True / missed False / None never reached})`:
   a control whose data never reached the broken path leaves the run incomplete, not passed (doccheck; NEG_LEGACY
   lists the older engines).
3. Hide-type hooks (room set-up, clear screen, window): unit cases from captured states with every sprite shown,
   `hooklib.hide_cases`, so their negative controls never depend on a recording reaching them.
4. A port re-derives every pin: MD5s of screens, snapshots and tables, addresses, sizes. doccheck refuses one MD5 in
   two engines (SHARED_MD5 for real sharing, with why).
5. NEXLOAD: a snapshot with its stack, code or live data in 0x5B00-0x5BFF needs `keep_printer_buffer` (48K and 128K)
   or the game's own set-up putting it back; boot with `nextboot.boot(..., nexload=True)` to see it. The converter
   finds no place for the start-up tail (alt ROM builds, 48K): `tailplace.place(patch, snap)` last in `apply()`
   (card patch.tail-restore), then `tailplace.boot_check`.
6. Review (Codex or a person) the first engine commit, before the record and the patch exist: fixes are cheaper then.
7. Assembler traps (tools/sjasmplus/README.md "New engine convention"): a new label needs `asm2profile --add-sym`
   once; a plain label ends the local-label scope; alt-ROM code ends below 0x3D00, so share code between hooks as
   subroutines; a routine whose first instruction the game rewrites is hooked at its CALL sites.
8. Working loop: `--quick N`, then `python selftest.py --game <record> --verify --quick N` (add `--work DIR` to read
   the run folder and the failed commands' logs from the workspace; default: the system temp folder, named on the
   last line). The full replay runs once, for the stamp (PLAYBOOK 6a); edits after it make the stamp stale.
9. Named sites (2026-12-08, docs/SITES.md): a new engine writes `docs/sites/<engine>.json` first (name, address, bank,
   expected bytes + mask of the unpatched game) and names every site from docs/sites/vocabulary.json (or `local.<x>`).
   The module reads `sitetable.load('<engine>').site(...)`, the hook asm reads `SITE_*` / `HW_*` (profile `hooks.sites`),
   the verify module reads the same table; hardware values come from nexclash/hwaddr.py. `selftest.py --rules` fails
   a game-address literal; an exemption needs a written reason in docs/sites/exemptions.json. Share a routine hook
   with another game only on byte proof (identical with addresses masked); a shared name is a role, not an interface.
   Playbook and skeleton: docs/SITES_PLAYBOOK.md, tools/templates/named_sites/.
   The new engine's detector accepts by `T.accepts(snap)` (old detectors keep their signature). `T.accepts` needs a
   SkoolKit snapshot's `.machine`; the converter hands `apply()` a z80tonex snapshot with only `.is128`, where it
   refuses every dump: take the is128 + `T.check` form of the detectors in nexclash/detectors.py (Soldier of Fortune). Footprint of another dump: `python -m nexclash.sites check <engine> X.z80`.
Record: `python tools/mkrecord.py SPEC.json REFERENCE_DIR --stamp` writes it whole (its docstring has the spec; PLAYBOOK 7).

## A game on a TR-DOS disk, and hooks that page

- The disk is an input known by the sectors the build uses: `"disks"` in the engine's sites table (nexclash/diskset.py; `python -m
  nexclash.diskset FILE FIRST-COUNT` prints the entry). In `auto`: `diskset.load(a.disk, T.data['disks'])`. A record names the file in a set
  of `inputs.tapes`. With `"start"` (machine, keys, pc) `auto GAME.trd` makes the start state from the disk by itself.
- What the game reads while it is played: `diskset.reader` in the place of its sector routine; the proof beside the game's own routine is
  `betadisk.run` on a `betadisk.Drive`. What it saves: `sdengine.install(..., tape=False)`.
- More sectors than the memory of an unexpanded Next holds (pages up to 95), or saves written sector by sector: nexclash/diskcard.py. The
  player's disk image lies on the card beside the .nex, the saves go into a second file; `stub` goes over the game's sector routines.
- Patched code runs on `nexclash.sk.rw_simulator()`: SkoolKit's own Simulator drops every write below 0x4000. With `z80n.install` (or
  `hooklib.NextModel`) on that one, a hook page in slot 0 or 1 that writes to such a page stops with LowWriteError. Not seen: a hook in
  RAM (0x4000 up) that writes there, and a simulator without `z80n.install`. A drop that is right: `sim.low_drop = '<why>'`. Older engines (`sk.LOW_LEGACY`) get one WARN.
- A hook that stands in slot 0 or 1, or calls a routine of the game that pages: `bankednext.BankedNext`, not the flat `hooklib.NextModel`.
  An unlocked write to 0x7FFD puts the ROM back in slots 0 and 1: such a call goes on in the ROM, and the flat model does not show it.

## Colour map
(Moved from PLAYBOOK 5-6, 2026-11-08.)
Colour map (every game, docs/COLOURS.md): the sprite builder applies `<record>_colours.json` per pixel -
key = the graphics byte the pixel comes from, a non-zero nibble replaces the default colour of an
opaque pixel - and, in an engine with outlines (paint_clear), makes a PAPER pixel opaque in that
colour (Dizzy 1: fill_mask; its verify model and negative controls must cover it) - and a check of
the graphics bytes stored with the entry (other graphics at that
address in a later level -> defaults). Store it where the build can read it at sprite-build time
(midres: Next pages 28.. at slot 4 during the commit, page tables in the hook page, MidresPatch
store_pages / asm `ovl`). A build with no colours file = today's defaults.
Colour map: the expected sprite layer uses the map too (midres.expected_layer / map_colour); unit
cases with a synthetic map per figure, a wrong check byte (must be ignored) and a negative control
(the map left out of the build, informative cases only); once the user's colours file exists, the
full RZX run uses it.

## The patch object (z80tonex.convert, nextboot.check; the contract: ENGINE_CONTRACT.md)
`name`; `sites` = [(addr, original bytes, new bytes)]; `apply(snap)` refuses differing bytes; `stub_extra` + `setup_call` (stub setup), `hook_page_data`,
`extra_banks` {bank: bytes}, `start_pictures` (a `startpics.Recipe`: these pictures are made at start-up, not carried), `uses_printer_buffer`, `tail_addr` (below 0xC000; else patch.tail-restore); alt-ROM hooks:

Start-up pictures: one call, `self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'], keep=__name__.split('.')[-1])` (figures as
`paint_figures()` gives them; `rects=` for pictures of 8 bits a dot). The build then finds each picture's drawing in the game by content
(startfind.py: lines from above or below, columns, cells, a mask beside, turned, mirrored, shifted), the rule for the other dots (startrule.py:
known ones first, then a search), writes the steps, and compares every byte as for a recipe by hand (halls_of_the_things, batty: still by hand).
build() ends each file with `good = startpics.told(path, patch, say) and good`: dots of our own (at most 6, or one in 24 drawn dots, a picture) and the pictures NOT SOLVED, which
stay in the file as before: name them in the notes. Working a recipe out takes 1 to 100 s, and a better search later would write other steps, so
a finished game's recipe is KEPT in docs/profiles/NAME_pictures.json (steps and addresses, no byte of the game): build once with
NEXCLASH_KEEP_PICTURES=1 after any change to the pictures; other pictures or another game never use it (its key), they are worked out anew.
Paint files, colour maps and the "No figure outlines" twin need nothing: `recolour.splice` puts what differs behind the recipe, as colours
(`startpics.restate`), never as pictures; an engine with a recipe by hand calls `startpics.no_outline`. A long recipe takes a second bank.
Pictures the game keeps packed, as run lengths or behind tables of its own: `startauto.auto(..., runs=[fn])`, fn(recipe) -> `recipe.run(address, work=,
keep=, view=, put=, hl=...)`: the maker runs a Z80 routine there, the game's own or a small one the engine brings, on copies of the game's pages, and the
drawings are looked for in what it leaves (pages, stack, time, what is refused: the docstring of `Recipe.run`). Steps go dot by dot: many or large
pictures over the 3 s want a routine on planes of bits (8 dots a byte, neighbours by shifts, tables for the patterns) and `copy()`: 2.5 to 4 times as fast.
`altrom = (lo, hi)` + `page` (8K image over Sinclair's ROM, z80tonex.altrom_whole; `rom128 = True`: over the 128K's ROM 1, for a 128K game that reads ROM bytes as numbers; `rom_bytes = {address: bytes}`: a second part's code in it, where the game reads and runs no ROM); ROM bytes below 0x2000 (a JP into the hooks at a
ROM routine): `altrom_low = (RAM page, 8K image of 0x0000-0x1FFF)` - with `altrom =
(0x2000, 0x4000)` the whole image is the build's, not NextZXOS's ROM3 (BRIEFING C2 #5;
altrom_fill copies it, nextboot.check compares it); 128K ROM 0 read with alt ROM on: `altrom0 = (lo, hi)` (ROM 0 + those bytes, altrom0); older strategies `slot1`,
`keep_printer_buffer`, `max_tail`. Verifier alt ROM: nextboot.alt_image.

Loader prefixes replaced: `nextboot.rom_paths(..., start_pc=ENTRY)` needs exact
boot register/R/RAM proof with and without NEXLOAD; it reports the first entry frame (missing: incomplete). Decoded: full audit. Never waive loader addresses (`rom_paths_known`).
