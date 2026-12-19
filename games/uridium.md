# Uridium (Hewson Consultants, 1985, 48K) - engine `uridium` (stage 4: the owner's 1.0 test copy)

Techniques: `detect.pacing-structure`, `detect.routine-removal`, `patch.pace-limiter`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.display-atomic-switch`, `verify.update-locked-pace`

## Next session
Stage: 4 (hardware + colour)   State: 1.0 test copy ~/nxc-test/Uridium 1.0 test (built 2026-12-01, emulation only)
Inputs: reference-local/uridium (record docs/records/uridium.json): uridium.z80 cf5a252f (= uridium-start.z80, the
archive recording's start), uridium.rzx 08a1c240 (70,511 frames, all fifteen dreadnoughts), uridium_gameover.rzx
3d79ce70 (3,332 frames, machine-played: six lives lost, two GAME OVERs), uridium.pok (the three cheats), the TOSEC
tape 25133fe6 (the .nxc's target)
Branch: add-uridium   Commit: the branch head   Checks: selftest --game uridium --verify --stamp; JNext pace; OverSpec
Pending user answers: the owner's play of the test copy and the colours (Decisions 5)
Start with: the owner's notes; a colour change is one table (nexclash/uridium.py COLOURS) and a rebuild + stamp
Read: "Build (as verified)", "Results", "Hardware checklist", "Open"
Open: under "Open"

## Inputs
- Target (owner's rule: original release, as downloaded): TOSEC `Uridium (1985)(Hewson Consultants).tap`
  MD5 25133fe6eb27ce5b11f3182720169389 (BASIC, SCREEN$, CODE 40,536 bytes at 25000, USR 64848). Same code as the
  TOSEC .tzx 64ccb88c and .z80 ae91dcef (intake: pilot/model-test/uridium/sonnet/INTAKE.md).
- Start state: uridium-start.z80 = the archive recording's embedded snapshot (in game, PC 0x8BDE).
- Loading screen: the TAP's SCREEN$ block (intake: loading_screen.scr d0d51052).
- Cheats: the intake's table (sonnet/INTAKE.md section 4), retested from the start state ("Cheats").

## Facts (observed: rzx.trace / Python replay probes, pilot/runs/uridium)
- 48K, IM 2 (I=0xFE, vector 0xFDFD). The update runs INSIDE the interrupt: the game arms 0xFDFD with JP 0x97F9 at
  0x97DD (saving SP into 0x97FF) and plays beeper sound in 0x9812-0x9857 until it fires; 0x97F9 DI, drops the sound
  context and resumes the update. Interrupts are off for the whole update (all render code below).
- Update order (0x957D logic, then 0x9567 render): 0x95BE builds the display list from the map; 0x9A59 stars;
  0xA112 mine-port cells; 0xA000 figures (shadow, Manta, objects); 0x9A7C row attributes; 0xA200 port flash; then
  0x96D8 arms the interrupt. After the next interrupt: beep, then the copier draws the playfield from the display list.
- Pacing (all 20,643 updates of uridium.rzx): 20,228 take 3 frames, 394 take 4, 4 take 5 (the 4-frame ones are
  mostly the 192 enemy-graphic rebuilds 0x9CFD / 0x9D3C). Arm point median 162,676 T after the interrupt
  (2.33 frames), p99 254,329 T: about 47K T spare in a normal update. Sound: beeper only, in the wait.
- Copier start: 34,561 or 34,563 T after the interrupt in every update; 15 row steps (0x9719) at 39,226 + 4,592 n T
  (one row about 2.2K T later where the 0x975B attribute block runs), last row done near 110K T.

## Rendering model
- Playfield 26 x 16 cells (screen columns 3-28, rows 5-20), redrawn whole every update by run-time built code at
  0x96F6-0x9775 from a display list at 0xD700 (16 rows x 96 bytes: screen address, then per cell pair routine word
  0x971F + two 8-byte tile pointers; row end 0x9756 (one attribute) + 0x9719; last row 0x9775). Tiles: map bytes
  (map at (0xD75A), 354 cells a row) in 2 scroll phases (page (0xD75E) 0xE5 / 0xED).
- Figures are composed into 8-byte DYNAMIC tiles (0xD390 up, pointer 0xD758) and the cell's pointer is replaced
  (PUSH DE): masked composer 0x9D74 ((bg AND m) XOR d per line, data pairs popped), its mirror-table twin 0x9E17
  (m, d through the bit-reversal table 0xD600), AND-only shadow composers 0x9ECC / 0x9F73. Callers: 0xA03E CALL
  0x9D63 (objects 0xFF70-0xFFD0, 7 slots), 0xA0B3 CALL 0x9DDA (the Manta 0xFF50, two columns: 0x9D74 then 0x9E17),
  0xA0A8 / 0xA0AC (shadow 0xFF60). Set-up 0x9C47 (position, frame, shift, clip); x is cell-aligned for the Manta,
  explosions and shadow (no pre-shift), pre-shifted 8 ways for the others.
- The Manta's shots: up to 12 nodes (count 0xD87D, free list 0xFD50) spliced into the display list by 0x7F4E;
  0x970F draws each during the copier as three screen bytes 0x00 / 0x7E / 0x00 (an 8-pixel dash with black above and
  below), cell-aligned in x, any line in y. 0 to 12 per update in uridium.rzx; removal at 0x7FD5.
- Figure kinds (59,093 composes in uridium.rzx): Manta 0x5BAA (frames 0-16, bit 7 = flipped), wave fighters 0x5B86
  (graphic rebuilt per wave into 0xB860), X fighters 0x5B98, small objects 0x5BA1 (probably the mines; rebuilt into 0xBCE0),
  explosions 0x5B8F (8 frames); shadow 0x5BB3 / 0x5BBC (AND only, black). At most 7 objects + Manta an update.
- Everything else: stars (one tile 0xFF08 per row, coloured by the row-end attribute), mine-port cells that flash
  (0xA112 / 0xA200 / 0x975B, scenery), status text 0x8EAC (ROM font), CLS 0x8FA7, title fade 0x8BC4. No other code
  writes the playfield: the copier is the only pixel writer in play (uridium.rzx, uridium_gameover.rzx).
- No fruit-machine bonus in this Spectrum game (no such text or screen; every landing in uridium.rzx goes from the
  runway straight to "Dreadnought's Defences Penetrated / Destruct Sequence Initiated" and the two bonus counts,
  text by CLS + 0x8EAC, then "Prepare" and the next dreadnought). All its screens are reached through CLS 0x8FA7,
  so one hide there covers them; the figure path (0xA000) has one caller, the in-game render 0x9567.

## Feasibility (PLAYBOOK 3d)
- Removal (detect.routine-removal): uridium.rzx and uridium_gameover.rzx replayed with only the figure part of the
  two figure composers removed (AND/XOR -> NOP, fetch count kept; the cell still gets its dynamic tile, holding
  the scenery) and the shot entry's three stores (0x9713 / 0x9715 / 0x9717 -> NOP): both in step to the end; game
  RAM (0x5B00-0xFFFF less the patched bytes and the dynamic tiles) equal at every update start ("Results"). Readers of the dynamic tiles: the copier
  and the composers only. Readers of the cell pointers: copier, composers, 0xA112 / 0xA200 (a mine port stops
  flashing while a figure covers it): kept exact by keeping the PUSH DE.
- Display model (modelcheck.py): figure pixels from the game's own composer run twice in a side simulator on 0x00
  and 0xFF scenery (opaque ink / opaque black / see-through per pixel); original screen == patched replay's screen
  with the figures applied in compose order and the shots (0x00 / 0x7E / 0x00, written after the cells) on top:
  0 bytes differ inside or outside figure cells on every update of both recordings ("Results").
- In step with the scrolling (owner's rule; Stormlord 1.1): the copier draws update N's display list after
  update N+1's interrupt; the beam leaves the playfield (line 167) at 51,968 T and re-enters (line 40) at 93,184 T
  of the next frame, and the copier stays ahead of the beam, so the new scenery shows whole from frame 2 of the
  update. A sprite commit at the copier's step into row 8 (71,370 T, at most +2.2K T) lands about 19K T inside
  that window at both ends: sprites change in the same frame as the scenery (the verifier checks every commit's
  time). No row-by-row showing needed.
- Budgets: composer cost 1,447 / 2,772 / 4,097 T for 1 / 2 / 3 columns (3 rows), Manta 4,199-4,611 T, shadow
  3,603-4,499 T; spare about 47K T in a 3-frame update. Hooks at 28 MHz cost far less than what they replace, so a
  pace limiter (patch.pace-limiter, target ORIGINAL) pads each hook to the original's time; busy updates that run
  to 4 frames must stay 4 frames.
- Sprite budget: Manta 2x3 cells, objects up to 3x3 cells (16 or 24 px wide, 24 lines with the sub-cell offset):
  at most 4 16x16 sprites a figure, 8 figures, plus 12 shots (one sprite each): 44 sprites and at most 44 4-bit
  patterns a set; double-buffered (two sets) 88 of 128 patterns.
- Patch persistence: the run-time code block 0x9375-0x9B8E is only written at its self-modified operands and the
  sound context (whole archive recording): sites there stay put.
- Decision: FEASIBLE, not the intake's way (lifting figures off the screen is impossible: they are merged into
  the cells). The figures are separable at the composers instead (below). Rejected: sprites from the object table
  (graphics rebuilt at run time, clipping and pre-shift rules would have to be re-derived), row-by-row showing
  (not needed, the copier never races the beam).

## Build (as verified; asm/uridium_hooks.asm header has the details)
Sites (original bytes checked; all inside the update, interrupts off; the clear's after its DI):
1. 0xA03E CALL 0x9D63 -> CALL e_obj (objects) and 0x9DE6 LD (0x9D7F),A -> JP e_man (the Manta, after the composer's
   set-up): state page in, 28 MHz, a pace window opened; the figure's 4-bit patterns made from the pairs the
   composer is about to pop (ink where d, black where neither m nor d, see-through where m only; the Manta's second
   column through the game's reversal table, swapped when flipped), at most four 16x16 sprites a figure in this
   render's pattern set, queued; then the composer itself at 28 MHz with its return address replaced: the
   continuation waits for the original composer's time (1,464 / 2,789 / 4,114 T by columns, Manta 3,440 T, less
   D_WIN) and returns to 0xA041 / 0xA0B6.
2. Data sites: the composers' AND B / XOR C -> NOP NOP (0x9D74's 8 lines) and AND (HL) / XOR (HL) -> CP (HL)
   (0x9E17's), the shot entry's three stores -> CP (HL): the same timing; the dynamic tile holds the scenery, the
   cell pointer, 0xD758 and the composers' own operands stay the original's.
3. 0x9719 EXX / ADD HL,BC / LD SP,HL -> JP e_row: the copier's row step; at the step into row 8 (HL' = 0xDA00) the
   commit on a private stack in the state page: the shots the display list holds queued (row-end slot chains of
   0x970F nodes), every queued attribute written in one OTIR run (port 0x57), the rest hidden, the sprite layer
   on, the next render's queue started in the other pattern set (patterns 0-31 / 32-63; the shot pattern 127).
4. 0x8FAA LD HL,0x5800 -> JP e_cls: the screen clear (every text screen) turns the sprite layer off (NR 0x15).
5. The shadow composers 0x9ECC / 0x9F73 unchanged: the shadow stays black on the ULA.
6. Memory: hooks at 0x386E in Sinclair's 48K ROM as alt ROM image 1; code, tables (T1 / T2, KIND) and state in
   the state page (page 21) at slot 3 inside the hooks only; tail 0x5B26 (the game's dead stack, written before
   read in both recordings); the printer buffer kept (the game's stack and figure descriptors live there).
7. Pace: windows per composer call (patch.pace-limiter); the commit and the fifteen row tests in the debt.
8. DMA (CLAUDE.md rule): the uploads run inside windows padded to the original's time; zxnDMA / DDMA would only
   add headroom (measured pace is already the original's); not used, no core gating needed.
Registers: compared after every hook but R (the game runs no LD A,R in play), F, A', F' after the composers
(the left-out AND/XOR's flags and last byte, rewritten before read: the removal replay keeps game RAM identical),
H, L after the continuations (loaded at 0xA041 / 0xA0B6 before any read), and at the row step A, F and the main
B, C, H, L (reloaded at 0x971D / 0x971F).

## Decisions (2026-12-01: the brief's standards answered the stage-1 defaults; the owner judges the test copy)
1. Every moving figure a sprite: the Manta (all roll and flip frames), wave fighters, X fighters, small objects,
   explosions, the Manta's shots.
2. The Manta's shadow stays on the ULA (black, as the original; a sprite would look the same).
3. Scenery, stars, flashing mine ports, status lines and text screens stay on the ULA.
4. Depth as the original: later composed figures over earlier ones, shots over everything (queue order).
5. Colours: the proposal (~/nxc-test/Uridium colours): Manta white, wave fighters magenta, X fighters red, small
   objects orange, explosions yellow, shots cyan, the game's black edges black. The owner picks.
6. Positions exactly the original's (the Manta, explosions and shots in 8 px columns, the others to the pixel).

## Results (2026-12-01)
- Builds: uridium.nex 1727abb8, uridium_sprites.nex 30d1a042 (automap off at start); boot OK with and without
  NEXLOAD; rom_paths pass on both recordings.
- auto --quick 2000, both recordings: IDENTICAL (uridium.rzx 592 updates, 1,153 figures / 239,081 pixels, 1,189
  shots, 592 commits all in the beam window; uridium_gameover.rzx 316 updates, 740 figures, 9 clears); unit cases
  (four CPU speeds, no pattern room, the queue full, an object of two rows, a spliced shot, the clear with every
  sprite shown, a commit after more sprites) all ok; 8 of 8 negative controls caught.
- The one full verification (selftest --game uridium --verify --stamp, stamped with NEXCLASH_ROM_PATHS_CACHE=off; pilot/runs/uridium/stamp3.log):
  uridium.rzx 70,511 frames, 20,643 updates, 38,450 figures (7,657,429 pixels), 31,733 shots, 20,643 commits all
  in the beam window, 47 clears, at most 34 sprites, none left out: IDENTICAL; uridium_gameover.rzx 3,332 frames,
  523 updates, 1,187 figures, 523 commits, 14 clears: IDENTICAL; 8 of 8 negatives; unit cases ok; rom_paths pass
  on every frame of both.
- Feasibility model (modelcheck.py, whole recordings): archive 20,642 updates, 261,684 figure cells, 0 bytes off
  inside or outside them; game RAM equal at 20,643 of 20,643 update starts; gameover 521 updates, 7,539 cells, 0 off.
- Pace (JNext, `python -m nexclash.pace`, lockstep, probe 0x97F9, 20-update windows; plain .nex control; builds
  a9e24cbf / 9fdc232f: the same hooks without the automap-off start; pilot/runs/uridium/pace):
  | start | updates | all | quiet third | busy third | worst 20-update window |
  |---|---|---|---|---|---|
  | title, seed 1 | 600 | +0.00% | +0.00% | -0.00% | +0.00% |
  | title, seed 2 | 600 | +0.04% | +0.17% | +0.00% | +1.67% (u421-440, one frame) |
  | busy scenes from snapshots 150 frames before 6-7 objects (11661, 22458, 37618, 49506, 58703) | 300 each | -0.01% to +0.00% | -0.04% to +0.00% | +0.00% | +0.00% |
  The first build (begin / end hooks, a slower conversion) measured +0.53%, quiet +4.67%, worst window +26.67%:
  the conversion cost more than the composer it rides on; the rewrite (pair loops on both register sets, see-through
  pairs at once, the commit's attributes in one OTIR run) made it +0.00%.
- OverSpec (72e9179 build at desktop/overspec, headless): the .nxc started from its menu (--patch-options ""), the
  title, play, Prepare with no sprites; each cheat from the menu: lives 3,2,1,0,3,2 without, 3 throughout with
  Infinite lives or Immunity, falling with Immune to ships and walls, 9,8,7,... with Start with 9 lives.
  Screenshots in the test folder.
- Preview reel: ~/.local/share/overspec/previews/5525 (ZXDB 5525) from uridium_gameover.rzx frames 222-1261.

## NXC
- `Uridium (1985)(Hewson Consultants).nxc` 09c5c95d (23,424 bytes; four trainers), made by pilot/runs/uridium/nxc/package.sh with
  nexclash-patch-arc12's nxc.py: the tape gives 42,557 bytes of the start, 2,130 carried in 119 sites (the run-time
  copier code 0x9375-0x9B8E is not on the tape); applied to the tape it gives uridium_sprites.nex exactly
  (30d1a042); build_screen 117 (the tape's SCREEN$, d0d51052); NFO by make_nfo.py.

## Cheats (tested from the start state, SPACE held from frame 10, 3,000 frames; then from the .nxc in OverSpec)
- Kept: Infinite lives (0x7A4B C9 00: DEC (IX+2) -> RET), Immunity (0xD87B = 0, 0xD87C = 255: the collision test
  returns at once; nothing hurts the Manta, from the start state too), Immune to ships and walls (0x8856 C9; the
  mines still kill: three lives lost in 3,000 frames).
- Dropped: Number of lives = 254 (0xDB7A: the game sets 3 at a game's start, so a start-state POKE does nothing),
  No enemies (0x7A63: not on the playing path, no effect), uridium_2.pok's middle-byte POKE (a stray store into ROM).
- New: Start with 9 lives (0x79CD 03 -> 09: the operand of LD (IX+2),3 at 0x79CA, the lives a game starts with;
  from the start state the lives run 9, 8, 7, ...; from the .nxc menu in OverSpec the same). Not in either archive
  .pok.

## Hardware checklist (PLAYBOOK 6b; BRIEFING A1)
- DivMMC automap: off at start (auto's Automap line). Sprites left by another program: the setup hides all 128 and
  sets NR 0x15. Interrupts inside hooks: none (every hook runs under the game's DI; the clear's site after its DI).
- Alt ROM: hooks 0x386E-0x3975, none at 0x3D00-0x3DFF; state page 21 mapped at slot 3 only inside the hooks.
- Raster: the commit's time is the emulator's (71.4K-73.6K T after the interrupt, inside 51,968-93,184 T); on a KS3,
  look for a figure a frame off the hull or a tear at the playfield's middle (row 8).
- Speed: every hook gives back the caller's NR 7 (unit cases at four speeds); 50 Hz forced by the build.
- Not run: MAME, CSpect, a board.

## Open
- The owner's play and colours; a colour per wave type is possible (the rebuild index 0xD938 at 0x9D03).
- Hardware: the commit window on a KS3 (see the checklist).
- High-score entry and two-player mode not reached by either recording (text screens: CLS + 0x8EAC, no figures).
- A recording with deaths AND shots (the machine run's SPACE does not fire): the shots' sprites are checked on the
  archive recording only, plus the spliced-shot unit case.
- More new cheats: a level select (the dreadnought number) or a landing as soon as LAND NOW shows: not looked into.

## Lessons
- [kb lesson.display-list-figure-composers: new] Figures composed into dynamic tiles of a display list look merged
  on the screen but separate at the composers: drop only the figure's AND/XOR there and the screen shows the
  scenery alone while every other byte of the game stays as the original's.
- [kb lesson.nop-stores-keep-timing: the tag counts the game] AND/XOR replaced by NOPs of the same fetch count kept
  both recordings in step to the end: a whole-recording removal experiment with no verifier written yet.
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: a copy that runs ahead of the beam] Uridium's copier never
  races the beam, so the commit goes inside the copy, at a row step that falls while the beam is outside the playfield.
- [kb lesson.added-hook-time-costs-whole-frames: evidence added] A conversion that cost more than the composer it
  rides on, plus two per-update hooks, gave +4.67% on quiet updates and +26.67% in the worst 20-update window; pair
  loops on both register sets, see-through pairs at once and one OTIR for the attributes gave +0.00%.
- [kb lesson.rebuild-without-recording-must-pass: evidence added] Two quick autos that failed (a negative control not
  reachable in the frames run) left builds without the automap-off start (MD5s a9e24cbf / 9fdc232f against the
  record's 30d1a042 / 1727abb8); the .nxc was made from a passing run's build.
- [kb lesson.stamp-reads-rom-paths-cache: evidence added] The second stamp (after the record's cheats changed) failed
  its input audit on ~/.cache/nexclash/rom_paths entries the first stamp had written; NEXCLASH_ROM_PATHS_CACHE=off.
- [local: this session's unit cases] Unit cases from captured states first restored the whole state page, the
  good build's code included, so a broken build passed them; restoring only the run-time ranges (RUNTIME) caught it
  (the CLAUDE.md rule, met again).
- [local: probe-script bug, this session only] The first NOP list overran by one instruction and blanked a store;
  the model check caught it as one byte per update.
- [none: notes edit only: the cheat file is named as the reference folder names it now, no new finding]

## Lesson use
- [none: notes edit only]

## Friction
- reuse: [local: figmodel.py and modelcheck.py stay in pilot/runs/uridium; the engine's verifier holds the same model] the side-simulator figure model (composer run on 0x00 and 0xFF scenery) is game-specific
- retries: [kb lesson.added-hook-time-costs-whole-frames: measure the hook's work with the pace targets at 0] one pace round on a slow build before the conversion rewrite
- retries: [kb lesson.stamp-reads-rom-paths-cache: stamp with the cache off] a second stamp failed its input audit on the cache the first had left
- environment: [local: rzx.trace has no memory hook] reader and writer censuses ran on the Python replay of clips cut with rzx.cut; spectrumcomputing.co.uk refused the fetch, the ZXDB id came from api.zxinfo.dk
- hand-rolled: [local: census.py, figs.py, shots.py, worktime.py in pilot/runs/uridium] per-update pacing, composer, shot and hook-time censuses keyed to this game's addresses
- scratch: [local: pilot/runs/uridium keeps the probes, builds, pace runs and the .nxc script; nothing in tools/probes]

## Technique use
- detect.pacing-structure: helped: the update runs in the interrupt, 3 frames, copier at a fixed 34,561 T, 47K T spare
- detect.routine-removal: helped: NOP removal of the figure AND/XOR and the shot stores, both recordings in step, game RAM identical
- detect.tracked-unit: helped: two composer entries, seven object slots and the Manta, plus the shot nodes
- patch.display-atomic-switch: used: two pattern sets, every attribute in one OTIR run at the copier's step into row 8
- patch.pace-limiter: corrected: the windows only work when the hook's own work fits the original's time; measured with the targets at 0
- patch.whole-altrom-image: used: hooks at 0x386E in Sinclair's 48K ROM image, the state page at slot 3
- patch.restore-speed: used: HLIB_SPEED_IN / OUT with the latch in the state page (the row hook's ABC form)
- verify.update-locked-pace: used: probe 0x97F9, the title start two seeds, five busy snapshots, 20-update windows
- verify.model-reconstruction: used: screen == patched screen + modelled figures, 0 bytes off on every update of both recordings

## Stage log
- 2026-12-01 stages 1-3 in one session (feasibility 3d, preview, colour proposal, engine, verifier, pace rounds,
  record and stamp, .nxc, cheats, OverSpec, reel, test copy): about 2.5 h, about 230 tool calls, 0 owner rounds.
