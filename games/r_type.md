# R-Type (128K) - intake

## Next session
Stage 6 (owner 2026-11-22: "get R-Type set up as a nexclash game"), branch add-r-type: the engine is in,
UNVERIFIED (owner decision: ship unverified first; the simulator proof is its own stage).
`nexclash.py auto r_type.z80` (no recording) writes r_type_sprites.nex aa2444ed and _loading 0d89f7d7 (automap off at start)
(the .nxc's builds; r_type_loading.scr beside the snapshot, MD5-checked side input: game data, never
here) and r_type_game.nex 9d5bab81. The .nxc toggle "Advanced intro screen" = r_type_intro.nex /
_loading (the intro in free banks of the same build; nxc toggles need the same length).
- Owner 2026-11-22: no high-resolution picture (RC1's showpiece): Patch(showpiece=False), the
  default, jumps over spec_hold's reveal call.
- Intro flow (owner 2026-11-22): the low-resolution spec screen still for 5 s, then the ships turn;
  any key or fire: fade out, game. Stick: fade to the 3D side ship, turned by the stick; key or
  fire: fade back to the still screen, 1 s, fade out, game. Keys are not read during the page check.
- Stick ship every 8 of 256 angles (INGAME_GSTEP; 289 pictures, 90 pages); code bank 8, pages
  PICTURE_PAGES. The option jumps from the stub to the intro, NOPs `call spec_hold`; the intro
  restores the stub bytes and starts the game.
- nexclash/r_type.py: hooks from docs/profiles/r_type.json (asm/r_type_hooks.asm), 18 sites, PACE,
  RAMFIX, NOTAPE, banks (colour, scenery masks, behind flags r_type_behind.json, glide, ship).
  Level graphics: the game's own unpacker (8F31..8F4E) run in the simulator on the
  player's snapshot, checked by SHA-256 of all ten images; the catalogue (profiles: r_type_catalogue.json.gz) =
  level / address / ink + geometry only (the figure corpus rebuilt exactly from it + the snapshot).
- r_type_colour / _figures / _scenery / _masks / _showpiece: the specnext intake modules, paths only
  changed (snapshot via r_type.set_source or $NEXCLASH_R_TYPE_Z80); registry r_type_figures.json.gz
  and arrangement r_type_sheets.json in docs/profiles. Sheets and recolour use r_type_game.nex.
- Intro: r_type_intro.py + r_type_r9.py (owner's model r_type_r9_model.json.gz, rendered at build
  time) + asm/r_type_intro.asm; title / logo / text from the snapshot's own screen (= the
  original specification screen, checked pixel-exact).
Cheats: 4 TipShop trainers in the .nxc (auto writes r_type.pok). Open: hardware test of the .nxc
builds; proof stage: Layer 2 / sprite model, verify. Unit (auto): site checks + negative control.
Display (specnext #93-#113, merged 2026-12-01; 2 MB Next): Layer 2 640x256 half-pixel scroll, scenery
in front, filled gliding sprites, 4 frames per update. Techniques: `patch.hybrid-display-replacement`, `patch.layer2-half-pixel-scroll`,
`patch.scenery-edge-masks`, `patch.figure-glide`, `optimise.flash-palette-offset`,
`patch.copper-palette-bands`, `patch.art-from-own-unpacker`, `patch.optional-front-end-in-free-banks`,
`patch.loading-screen-from-tape` (record without techniques yet).
Route (owner goal 2026-11-15: hardware scroll + sprites, hard to tell from the original; slowdown
dropped; equivalence "extremely close"): the original game runs unchanged as the logic; scenery is
drawn on Layer 2 and hardware-scrolled; figures are hardware sprites; HUD/stars stay on the ULA.
Sources: specnext reference r_type/intake (l2scroll.asm/.py, l2sprites*.asm, r_type_colour.py, r_type_figures.py);
sheets, registry, README: r_type/colours. Builds: `py -3 l2scroll.py --full` / `--sprites` (RZX frame 2000 test).
Mechanics, details in reference continuation/history-2026-11.md:
- Scroll: 8842 copier hook moves NR 0x16 one pixel per call (7A8E clear); 89C3 draws the staged
  column on Layer 2; 8734 (FEEB) converts the drawn level. Scenery black is opaque on Layer 2.
- Sprites: plotter entries 8CFD/8D65/8DD3/8E29 record plots; graphics converted once into 4bpp
  patterns, cached by address + ink with checksum; flips = mirror bits; 24 tiles converted per
  update; partly drawn figures published behind whole ones; 8886 skips the copier's copy of cells
  a sprite shows (8EA2/8EC2 hooks) and blanks them; overflow falls back to native cells.
- Sheets (owner 2026-11-16, deviates from docs/COLOURS.md for R-Type only): two per level,
  IDENTIFY (2x, IDs) and PAINTING (1:1, same arrangement, every figure; a graphic is bright and
  paintable the first time, faded and ignored after); no REFERENCE sheet. Related figures grouped
  (shared art, art stored back to back at similar size and colours, or alike shapes).
- Colours: per-level sheets in the game's colours; import via r_type_colour.py recolour (shared
  nexclash.recolour.run); colour pages banks 32..47 applied at conversion.
- Figure registry r_type_figures.json: stable IDs L<n>-<nnn>, families, name / layer / outline;
  outlines pre-rendered one pixel bigger (pages 88-95). Layers are stored, not yet used.
- Speed: 28MHz only from the level draw to the next Layer 2 off (title, scores, name entry and
  continue run at 3.5MHz: busy-loop timing); the native ISR (all beeper sound) always 3.5MHz.
- Full build: technical-spec screen held 5 s or a key; FE03 tape prompts patched out; level unpack
  return (8F4E) maps the hook page back (7FFD maps ROM over slot 1); Kempston enabled (7A8B cleared,
  NR 05 mode 001); high-score check (92E8) turns Layer 2 / sprites off.
Next: outline companion weapons / pickups (identification sheets); registry layers in publication.
Prototype tests (smoke.py, compare.py, gameover.py; emulator order CSpect then JNext;): specnext reference
r_type/intake/tools/README.md.
Tape route (branch r-type-tape, 2026-12-01): "Tape route" below; next the .nxc (nxc.py make, its 3 targets).

## New features
- New feature: Smooth scrolling, half a pixel at a time
- New feature: Animated intro screen before the game (option)

## Spec-screen intro (2026-11-20)
RC1's standalone front end (R-Type_SpecNext_V1.2.NEX, owner hardware PASS; owner's r9-wireframe
sources, its own loader reading the game from its file): reference continuation/history-2026-11.md.
Since 2026-11-22 the intro is built here (Next session; card patch.optional-front-end-in-free-banks).
## Tape route (2026-12-01, jattree/nxc #18)
Rtype.z80 is a conversion: 8F40 jumps to an unpacker in bank 1; the tapes hold the 8 level blocks raw (same
MD5s on Rtype.tap = TOSEC [a2].tap, MCM A+B, +D multiload; C4AE; = the conversion's output inside each
block). `auto Rtype.z80 --tape T...` also writes r_type_tape_*: start r_type_tape_start.z80 = Rtype.z80 with
banks 1/3/4/6 = levels 1-4, bank 7 zero; levels 5-8 in banks 58-61 (the only free ones: LEVEL_BANKS); 8F44
JP 5C5A, a 78-byte fetch (unused printer bytes) maps the level's pages to slots 0-1, LDIRs to IX, JP 8F4E.
Owner: the second level 1 reloads it whole; the tape build is its own patch.
Owner's layers: start + delivery = TAP1 (fix on and off), SIT1 / BNK1 / sets fix on only. Jump, fetch, NOTAPE: the
start; `delivery_tests` (auto, selftest): FE03's 9 loads from it alone reach no prompt code (C07F/C081/C2C5/BF87);
negatives: no jump fails, no NOTAPE stops at C07F. NOLOGO (FE16), Kempston: SIT1.
- Unit (tape_unit_tests): 9 simulator loads = block = conversion; 600D, carry, IFF, MMU; negatives: swapped table,
  changed level / site byte. JNext 1.4.26 (9 injected 8F1F calls, dump_mem): = conversion, a flipped bank-58 byte
  fails level 5; the tape .nex plays.
- NXC: `nxc.py make r_type_tape_sprites.nex T --start r_type_tape_start.z80 --tape-bank 58,59,60,61`; residual
  671 B / 14 sites (Rtype.tap, MCM), 1,267 / 14 (+D); every set the same banks. +D has no SCREEN$: SCR1.
- Fix off (JNext, start + banks 58-61 as a plain .nex): 9 injected FE19 loads return, no prompt (old start: REWIND
  SIDE 2, key wait); plays level 1 on key 0 (Sinclair fire), no prompt seen.
## Inputs
Rtype.z80 was extracted from the RZX (`nexclash.py rzx extract`). Game files stay in specnext.

| File | Bytes | MD5 |
|---|---|---|
| Rtype.tap | 132823 | 2d1e17efa08a303dc4bb783278f8cfd9 |
| Rtype.rzx | 320136 | fb4a142aa9fee684dfbfd7650d6b22bf |
| Rtype.z80 | 111966 | 5a2179b4006d7888a1f7f821a4316bf5 |

## Facts and evidence
- Observed: 128K snapshot, PC BE24, SP FFF6, IM 2, I=84, interrupts disabled;
  7FFD=10 (ROM 1, bank 0), technical-specification screen. No existing engine recognises it.
- Observed: one RZX segment, no autosave snapshots, 90,102 frames (30:02.04 at 50 Hz).
  Full C-simulator screen/caller replay completed without desync. Contact sheet samples
  frames 1, 500, 2000, 5000, 10000, 20000, 30000, 40000, 50000, 60000, 75000, 90000;
  later levels and a return to the level-1 loading sequence are visible.
- Observed in the first 2,001 frames: screen refresh 8842 copies/clears dirty cells from
  a buffer at screen address +2000 and shifts selected screen spans. 8979 calls it at entry.
  BE97 draws the stars; C084 prints text. FDEF clears memory, not a figure plotter.
- Observed in original frames 2000-2500: buffer scan flags 8D2F..8D4B and 8E06/8E0F;
  disassembly identifies four cell plotters, 8CFD / 8D65 / 8DD3 / 8E29, with flip variants.
  The shared 8EC2 path also performs collision-related cell checks; 8EA2 changes cell maps.
  Removing original plotter effects has NOT been proven safe.
- Observed: full caller census reaches 8979 18,202 times and 8842 18,576 times;
  C290 (the level-transition caller) eight times.
- Plain: Rtype.nex 657362a1 (tail 5B00..5B4E; intake/plain.py restores printer data in the stub);
  owner: JNext and real hardware PASS, 2026-11-10.
- Full access scan: 90,102 frames; ROM 1F00..3FFF never accessed; printer spans 5B00..5B63 and
  5C4C..5CAF never accessed. Tail 5B00..5B4E fits. Full ISR proof below.

## Coverage
Full C-simulator census: 90,102 frames, no desync, all 17 static CALL candidates to the
four figure plotters reached (caller coverage, not every branch).

| Plotter | Calls | Static caller candidates (all reached) |
|---|---|---|
| 8CFD | 328871 | 917A, 959A, 9A01, 9A9D, A540, C3A9, C443, F591, F6D9, FF52 |
| 8D65 | 17323 | 9183, 9A11 |
| 8DD3 | 30591 | 918C, 959F, 9A09 |
| 8E29 | 9147 | 9191, 9A19 |

921E / 9227 / 9230 call the memory clearer, not a figure plotter; none runs in the full RZX
(a later unit test; not missing figure coverage).

## Design approval (2026-11-10)
Approved together: every figure (ship, Force, enemies, bosses); scenery/HUD/text on ULA;
original depth and pace; original inks until painted; added graphics off for menus/pause.
Explicit answer: all effects as sprites, see-through figures, no outlines.
The original-recording contact sheet is the intake preview, not a simulation of a sprite build.

## Feasibility
Earlier feasibility work: reference continuation/history-2026-11.md. Cell recognition is parked:
no hardware scrolling and its per-update identity work cost about 93% of the CPU.

## Checks
- Full recordings replayed by both caller censuses: 90,102 frames each, no desync.
- Prototype vs same-speed ULA control, eight RZX snapshots: pacing equal (297-299 of 301 updates at
  3 frames), pictures differ by stars and see-through overlaps only. Full build: start, title, attract timing (title->scores 621 vs
  original 597 frames), game over, name entry same as the original. Colour import: recolour with
  {} gives the build back byte for byte; painted and outlined sprites shown in JNext.

## Hardware checklist
Plain: owner PASS (2026-11-10). Sprite build: pace, music, controls, level transitions, death/restart,
display: no hardware result claimed. Tape build: levels 5-8 (banks 58-61) untested in play.

## Technique use
- patch.hybrid-display-replacement: helped: the original runs the logic; Layer 2 + sprites own the display.
- optimise.pattern-cache: corrected: keyed by ink, flash colours filled it; see optimise.flash-palette-offset.
- patch.pace-limiter: no help: the owner dropped slowdown; PACE 4 instead.
- optimise.pattern-cache: no help: protected union exceeds128.
- patch.display-atomic-switch: helped: checks require complete old/new pictures.
- patch.preserve-r: used: copier M1 span repairs return R.
- detect.pacing-structure: used: preliminary census locates the three-interrupt wait and beeper writers.
- detect.routine-removal: helped: names the dependency experiment; the probe is 48K only.
- detect.buffer-layout-producer: helped: separated final copier, nonlinear source cells and non-pixel holes.
- patch.iff-safe-read: helped: HLIB_IFF_DI at the four ship sites.

## Lesson use
- [none: card only]

## Open
- .nxc loading screen: nexclash auto / nxcout to set INF1 build_screen=nex on a build with a loading
  screen, once jattree/nxc PR 9 is merged and nxc.py is re-vendored (card patch.loading-screen-from-tape).

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [card patch.layer2-half-pixel-scroll §Use / do not use] Scenery stepping 1 px per 4 frames judders on smooth
  sprites; Layer 2 640x256 scrolls only whole pixels, so two screens (one half a pixel on) halve it.
- [card patch.scenery-edge-masks §Failure lookup] Per-cell runtime floods were too slow; masks from a whole-level
  sky flood, keyed by cell content, with 1-2 px gaps as walls, cost one lookup per staged cell.
- [card patch.figure-glide §Contract] Port 303B selects both sprite and pattern-upload index: an ISR moving
  sprites garbled uploads; count skipped steps and make them up. Even update lengths are needed.
- [card optimise.flash-palette-offset §Measurements] Four flash colours x three graphics filled the cache; its
  restarts drew figures natively in 8x8. One conversion + palette offset per graphic fixed it.
- [card patch.copper-palette-bands §Failure lookup] CSpect: WAIT line n shows from row n + 32 of 320x256 Layer 2;
  the restart comes after the top border; 9-bit NR 0x44 pairs from the Copper failed.
- [doc docs/LEARNINGS.md §1.3 Spectrum Next: MMU, legacy paging, alt ROM, NextRegs] At the NEX setup call SP is near DFEE: mapping a page into
  slot 6 there (to copy data) crashed; keep data in an already mapped page or use slots 3/7.
- [tool tools/asm2profile.py] A SAVEBIN in an INCLUDEd file is not collected (names come from the
  top file): the build used an empty page. asm2profile now warns about uncollected .bin outputs.
- [card verify.scripted-event-reach §Failure lookup] The R-Type tests set a breakpoint at 0000 to catch a reset; a glide
  page entry at 0000 looked like a reset. Entry points start at 0100.
- [doc docs/LEARNINGS.md §2.6 Process / tokens (this sandbox)] compare rebuilds each level from the current files; a
  half-edited layout gave a false slowdown on levels 2-8, cleared by a worktree bisect.
- [card patch.hybrid-display-replacement §Use / do not use] The recording averages 4.35 frames per update (28% 3, 34% 4, 22% 5);
  the title alternates 2 and 3. At 28MHz every update took 3 (45% fast): PACE 4, title 4.
- [doc docs/CHECKS.md §Setup] Observed in JNext1.2.0: execute-triggered JNS requests save at a frame boundary. Exact hook ABI/RAM tests use execute-time logs/dump_mem instead.
- [tool nexclash.isrinfo] Expose data-read/write address sets in the API, retaining text output;
  this distinguishes safe pixel scratch from ISR-mutated attributes and shadow-slot variables.
- [tool nexclash.survey] Observed: a CALL as a routine's first instruction was never tracked;
  R-Type 8979 -> 8842 exposed the false coverage gap. Removed the early return and added a golden check.
- [doc docs/LEARNINGS.md §1.3 Spectrum Next: MMU, legacy paging, alt ROM, NextRegs] A reset after patching C027 was first put down to a "game load
  check" and noted as "never patch bank 0"; the real cause was the 7FFD remap below. Confirm a cause
  with a trace (PC and MMU at the reset) before writing it down.
- [doc docs/LEARNINGS.md §1.3 Spectrum Next: MMU, legacy paging, alt ROM, NextRegs] On the Next a 7FFD write maps ROM over slots 0-1, hiding a hook page
  in slot 1; the level unpack (8F40) did it and the next interrupt reset the machine. Return through
  game RAM that maps the hook page back before EI.
- [card patch.hybrid-display-replacement §Use / do not use] Title, attract and name entry time themselves with
  CPU loops; run 28MHz only during play.
- [local: CSpect fakes RST 08] The intro loader worked in CSpect and crashed on hardware three times.
  NextZXOS esxDOS calls need (NextZXOS_and_esxDOS_APIs.pdf): 48K BASIC ROM (1FFD=04, 7FFD=10, copied
  to BANK678 5B67 / BANKM 5B5C), MMU2-7 = 10,11,4,5,0,1, no DFFD paging, stack and buffers below
  BFE0, IY=5C3A, banks 5 and 7 untouched while the disk is in use (bank 7 is the disk system's).
  CSpect accepts calls that break all of these; a disk change is only proven on hardware.
- [local: read the rest of a NEX] Opening the NEX by name broke when the owner renamed it (red
  border). `savenex cfg <border>,<address>` keeps the file open and writes its handle there.
- [card patch.hybrid-display-replacement §Use / do not use] Replacing the picture (scroll on Layer 2, sprites keyed by the
  plotter call) cost less than recognising the original's cells every update, and gave hardware scroll.
- [card patch.art-from-own-unpacker §Use / do not use] The figure corpus held graphics bits; the engine
  stores level / address / ink only and rereads attribute + bits from the game's own unpacker run on the
  player's snapshot (exact: SHA-256 of the ten images, corpus equal). Check unpacker output first.
- [card patch.art-from-own-unpacker §Use / do not use] Rtype.z80's own screen is the specification
  screen, pixel for pixel: the intro's title / logo / text need no side input.
- [card patch.art-from-own-unpacker §Verification] Demonstrated: the prototype's asm moved unchanged
  (asm2profile output byte-identical) and r_type.py's build = RC1's (a52841b4): port first, then change.
- [card patch.optional-front-end-in-free-banks §Use / do not use] .nxc trainers poke banks the NEX
  header lists; RC1's intro read the game's banks from its own file, so no .nxc and no trainers. In
  free banks of the same build (code bank 8, 90 pages) it is a toggle and the 4 trainers apply.
- [card patch.optional-front-end-in-free-banks §Failure lookup] nxc toggles need builds of the same
  length: the intro's banks are in both builds, the option only changes the stub's start.
- [card patch.loading-screen-from-tape §Use / do not use] Observed: Rtype.z80 holds no loading screen
  (0 of 107 64-byte pieces); the tape's SCREEN$ (offset 247) is an MD5-checked side input. add-dump
  of Rtype.tap refused (79,829 bytes not on it): the conversion stores levels packed (now: Tape route).
- [doc docs/NXC_PATCHES.md §2. A tape target] A conversion that unpacks what the tape holds raw: put the raw
  blocks where the unpacker's banks were (the rest in free banks), a copy at the unpack call; the build's own
  images from tape and conversion compared equal first (corpus, masks, colours). 587 bytes carried, not 79,829.
- [doc docs/ENGINE_CONTRACT.md §Module names] The jump and fetch were in SIT1 first: the fix-off output (TAP1 only)
  ran into level 1 data; NOTAPE there kept the prompts. Both belong in the start (delivery_tests). Seymour 1.1
  (2026-12-01) has its feeder in the start too.
- [card patch.loading-screen-from-tape §Failure lookup] Owner's Next 2026-11-22: the new .nxc with the
  old /dot/NEXCLASH showed noise (`nex` read as offset 0); with both copied the screen and dots work.
- [deferred Open: reconsider when jattree/nxc PR 9 is merged] auto does not set build_screen=nex;
  the vendored nxc.py lacks the key until then (set by hand: nxc.py set ... build_screen nex).
- [local: owner removals by a jump] "No high-resolution picture": spec_hold's reveal call is jumped
  over (jr nz -> jr, found by its bytes), so the code stays and the change is one byte.
- [card detect.behind-scenery §Probe and stop] Hooking the owner-map test (8ED6) in an RZX replay
  listed 71 families hidden behind scenery; kept as an editable flag table behind a build switch.
- [card patch.mosaic-transition §Failure lookup] Original to upscaled picture: one shared palette
  keeps the mosaic in colour at the swap; drawing into the shown screen tears slightly.
- [card verify.scripted-event-reach §Use / do not use] The owner's recipe (POKE 37362,201, sweep the
  lower two-thirds firing) reached the power-up bug in CSpect when blind keys had not.
- [kb lesson.pace-window-overhead: timing credit includes its cost] Broad timer windows counted wrapper work as original producer time and regressed pace. Cell credit is checked against complete original/hook CPU costs; retain fractional units and remeasure natural play.
- [kb lesson.dma-zero-fill-empty-quadrants: empty pattern quadrants] Demonstrated: ordinary-DMA zero fill avoids per-cell blank writes; live23-sprite preparation47.687ms including native IRQs, down from66.915ms.105-sprite component also passes.
- [kb lesson.cpu-speed-state-in-setup-phases: R-Type level start] Observed: level start (start key to play) fell
  from 348 to 112 frames; 41 frames of cell drawing remain. The interrupt sets NextReg 7 from run_fast, so code
  that wants 28MHz across interrupts must set run_fast, not only NextReg 7.
- [local: exact per-cell hiding] Observed: masked pattern copies per update were exact but cost 15 ms an update
  in the level 2 scene (recording frame 20000, 19 partial plots, about 96 sprites), giving 15 slow updates in 300; removed.
- [local: Layer 2 figure overflow] Inferred: moving the level 3 battleship (about 184 bytes x 104 rows, roughly
  19 KB) by redrawing it on both half-pixel screens is about 77 KB per move, about one frame; a tilemap costs a few registers.
- [local: level 3 battleship tilemap] Observed: the ship is 46x13 cells, 333 non-empty, 326 distinct (326 x 32 bytes
  = 10.4 KB at 4 bits, 326 x 8 bytes = 2.6 KB at 1 bit). Drawn on the tilemap, ULA fallbacks went from 387 to 8
  (all at the start of a life), drops from 51 to 0, peak sprites from 119 to 69.
- [local: pattern cache slots] Observed: reserving only non-empty tiles (not a run sized for the whole outline) took
  big-graphic failures from 51 to 0; least-recently-used eviction took level 1 fallbacks from 294 to 0.
- [kb lesson.nex-header-loading-screen: R-Type] Observed: with a loading screen added, CSpect loaded every part of the
  program 512 bytes out of place and crashed, because sjasmplus does not mark a ULA screen as having no palette; the
  build's joining step now sets that flag in the header.
- [kb lesson.main-loop-28mhz-isr-3mhz: R-Type turbo timing] Observed: the same run took 10.516 s original,
  11.665 s with cached IDs (+10.93%) and 9.679 s turbo (-7.96%), faster than the original.
- [none: no new finding]

## Friction
- reuse: [none: existing survey, scan and preview tools]
- retries: [local: measurement boundaries] JNext can report an execute address again after IRQ; one-shot phase flags and nested-ledger negatives prevent double accounting. All101 clocks/380 bytes agree with uninstrumented controls. Earlier guard/stack and source-hole fixes retained in reference.
- environment: [local: remote continuation] SkoolKit10.1/Pillow13.0.0, official JNext1.2.0 and new owner SD restored read-only outside Git. Old peak/profile absent; new9cfed755 recipe is explicit, not an old-result reproduction. Main f92662e.
- hand-rolled: [none: sna2skool and the preview renderer]
- scratch: [local: per-game feasibility evidence] Game-specific experiments kept beside the inputs
  in specnext/reference/r_type/intake.

## Stage log
- 2026-12-01 Delivery into the start (jump, fetch; then NOTAPE): start e9642d1a; fix-on MD5s unchanged.
- 2026-12-01 Tape route (jattree/nxc #18): tape_sprites e93916e0 / _loading 16e4645e, start 28113403, the
  same from all 3 sets; unit tests + JNext load proof.
- 2026-12-01 Merged with main (480 commits); specnext #113 merged; auto runs unit tests (18 sites, 7 fixes,
  negative control: a changed site byte is refused). Outputs restamped for main's automap off (undo gives the
  old builds); recolour guard fixed (reference snapshot fallback, reveal-skipped hook code, sites()).
- 2026-11-22 Lessons pass: local lessons promoted to cards (detect.behind-scenery,
  patch.mosaic-transition, verify.scripted-event-reach, hybrid r2) and LEARNINGS 1.3 / 2.6.
- 2026-11-22 Catalogue: 3 candidate cards (unpacker art, front end in free banks, tape loading
  screen); RC1 intro section + 13 parked-route lessons to reference continuation/history-2026-11.md.
  Owner's Next: .nxc loading screen at ENTER (jattree/nxc PR 9) works.
- 2026-11-22 Stage 6 engine (branch add-r-type): r_type.py + intro build reproduce RC1 byte for byte
  from the snapshot and two side inputs; record unverified; cheats open (intro loader).
- 2026-11-20 Spec-screen intro in front of the game (R-Type_SpecNext_V1.2.NEX): 3D R-9 views,
  scrolling list, turning ships, joystick view, game loaded from the same file. Owner hardware PASS.
- 2026-11-10..17 Stages 0-1, cell-recognition route parked; Layer 2 scroll + sprite prototype (owner
  hardware OK 11-16), then own the display (glide, pace 4, masks). Entries: reference history-2026-11.md.
