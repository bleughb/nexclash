# Uridium (Hewson Consultants, 1985/86, 48K) - feasibility (stage 1, PLAYBOOK 3d): FEASIBLE, not built yet

Techniques: `detect.pacing-structure`, `detect.routine-removal`, `patch.pace-limiter`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.display-atomic-switch`, `verify.update-locked-pace`

## Next session
Stage: 2 (build)   State: feasibility done 2026-12-01, design below; owner's stage-1 answers pending (Questions)
Inputs: reference-local/uridium: uridium-start.z80 cf5a252f, uridium.rzx 08a1c240 (70,511 frames, archive),
uridium_gameover.rzx 3d79ce70 (3,332 frames, machine-played from uridium_gameover.script: 6 deaths, 2 game overs)
Branch: add-uridium   Commit: the branch head   Checks: probes in pilot/runs/uridium (figmodel.py, modelcheck.py)
Pending user answers: the questions below (defaults proposed)
Start with: the hook asm for the engine uridium (sites below), copying finders_keepers.py skeleton; the model check
(pilot/runs/uridium/modelcheck.py) is the verifier's display model
Read: "Rendering model", "Design", PLAYBOOK stage 2, docs/ENGINE_TEMPLATES.md checklist
Open: under "Open"

## Inputs
- Target (owner's rule: original release, as downloaded): TOSEC `Uridium (1985)(Hewson Consultants).tap`
  MD5 25133fe6eb27ce5b11f3182720169389 (BASIC, SCREEN$, CODE 40,536 bytes at 25000, USR 64848). Same code as the
  TOSEC .tzx 64ccb88c and .z80 ae91dcef (intake: pilot/model-test/uridium/sonnet/INTAKE.md).
- Start state: uridium-start.z80 = the archive recording's embedded snapshot (in game, PC 0x8BDE).
- Loading screen: the TAP's SCREEN$ block (intake: loading_screen.scr d0d51052).
- Cheats: the intake's table (sonnet/INTAKE.md section 4): keep 0x7A4B C9 00 (infinite lives), 0xD87B/0xD87C = 0/255
  (immunity, data), lives 0xDB7A; drop "No enemies" and the Uridium.pok middle-byte poke.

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
  update. A sprite commit at the copier's 7th row step (66,778 T, at most +2.2K T) lands 14.8K T inside that window
  at both ends: sprites change in the same frame as the scenery. No row-by-row showing needed.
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

## Design (proposed for stage 2; not built)
Sites (every one 3+ bytes, original bytes checked; all inside the update, interrupts off):
1. 0x9D74 composer and 0x9E17 table composer: replace the per-line AND/XOR with a hook path that copies the scenery
   byte (dynamic tile = scenery, PUSH DE kept) and writes the figure's pixels (ink / black / clear from m, d) into a
   4-bit pattern of the hidden set at 28 MHz. Entry hooks at 0x9D63 (objects) and 0x9DE6 (Manta) log position
   (row from DE, column C), kind (descriptor at IX, for the colour map) and size.
2. 0x7F4E / 0x7FD5 shot insert / remove: no change to the lists; 0x970F's three screen writes skipped (hook at
   0x970F: POP HL / LD SP,HL kept, the three stores dropped), shots read from the node list at the commit.
3. Commit: hook at 0x9719 (EXX / ADD HL,BC / LD SP,HL / EXX) on the 7th row step only (row test on HL'), no stack
   use (SP is the display list): the hidden set's attributes written, sets swapped (patch.display-atomic-switch).
4. Hide: CLS 0x8FA7 (9 callers: Prepare, game over, destruct text, title) and the title fade 0x8BC4: all sprites off.
5. Shadow composers 0x9ECC / 0x9F73 unchanged: the shadow is black on the ULA, as the original.
6. Pace limiter on each hook (the composer's measured time); speed and R kept (patch.restore-speed, preserve-r).
7. DMA (CLAUDE.md rule): pattern uploads are at most 44 x 128 bytes an update, written inside hooks padded to the
   original's time, so zxnDMA / DDMA (docs/DDMA.md) would only add headroom; evaluate and measure at stage 2.
Verifier: the model above per compose event (side simulator 0x00 / 0xFF), screen == model, memory equal outside
the dynamic tiles, sprite pixels == model, shots from the node list; negative controls: no copy (figure left in the
cell), wrong mirror, commit on the wrong row (verify.frame-layer-capture), no hide at CLS.

## Questions for the owner (stage 1; defaults proposed, build uses them unless he changes one)
1. Every moving figure a sprite: Manta (all roll and flip frames), wave fighters, X fighters, the small objects,
   explosions, the Manta's shots. Default: yes.
2. The Manta's shadow stays on the ULA (black, as the original). Default: yes (a sprite would look the same).
3. Scenery, stars, flashing mine ports, status lines and text screens stay on the ULA. Default: yes.
4. Depth: as the original (objects over the Manta, later objects over earlier ones, shots over everything).
5. Colours: the proposal in ~/nxc-test/Uridium colours/ (Manta white, wave fighters magenta, X fighters red,
   small objects orange, explosions yellow, shots cyan; black edges where the game's masks give them).
6. Positions exactly the original's (the Manta, explosions and shots move in 8 px columns, the others to the pixel);
   a glide between updates (patch.figure-glide) only if asked.

## Results (2026-12-01, feasibility probes; pilot/runs/uridium)
- modelcheck gameover: 521 updates, 7,539 figure cells, 0 / 0 bytes differ; RAM equal at 523 of 523 updates.
- modelcheck archive: see the run log modelcheck_arch.log (added at the end of this session if it finished).
- census.py: 20,643 updates (pacing above); figs.py: 59,093 composes; shots.py: 0-12 shots a copy.

## Open
- The owner's answers (Questions). A colour per wave type instead of one for all wave fighters is possible
  (the rebuild index 0xD938 at 0x9D03).
- High-score entry and two-player mode not reached by either recording (text screens: CLS + 0x8EAC, no figures).
- Recording with shots AND deaths: the machine run's SPACE does not fire; a scripted run with the fire key.
- Hardware: the commit window assumes the Next's 48K frame timing (interrupt to screen top as a 48K Spectrum);
  check the commit line in OverSpec and on the board.

## Lessons
- [kb lesson.display-list-figure-composers: new] Figures composed into dynamic tiles of a display list look merged
  on the screen but separate at the composers: drop only the figure's AND/XOR there and the screen shows the
  scenery alone while every other byte of the game stays as the original's.
- [kb lesson.nop-stores-keep-timing: the tag counts the game] AND/XOR replaced by NOPs of the same fetch count kept
  both recordings in step to the end: a whole-recording removal experiment with no verifier written yet.
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: a copy that runs ahead of the beam] Uridium's copier never
  races the beam, so the commit goes inside the copy, at a row step that falls while the beam is outside the playfield.
- [local: probe-script bug, this session only] My first NOP list overran by one instruction and blanked a store; the
  model check caught it as one byte per update. Check generated site lists against the disassembly.

## Friction
- reuse: [local: figmodel.py and modelcheck.py are the engine verifier's model, moved into the engine module at stage 2] the side-simulator model (composer run on 0x00 and 0xFF scenery) is game-specific until then
- retries: [local: probe-script bug, fixed the same hour] one model-check run repeated after the NOP list overran
- environment: [local: rzx.trace has no memory hook] reader and writer censuses ran on the Python replay of clips cut with rzx.cut
- hand-rolled: [local: census.py, figs.py, shots.py in pilot/runs/uridium] per-update pacing, composer and shot censuses keyed to this game's addresses
- scratch: [local: pilot/runs/uridium keeps the probes and logs; nothing in tools/probes until the engine exists]

## Technique use
- detect.pacing-structure: helped: the update runs in the interrupt, 3 frames, copier at a fixed 34,561 T, 47K T spare
- detect.routine-removal: helped: NOP removal of the figure AND/XOR, both recordings in step, game RAM identical
- detect.tracked-unit: helped: two composer entries, seven object slots and the Manta, plus the shot nodes
- patch.display-atomic-switch: used: planned commit of a hidden set at one copier row step
- verify.model-reconstruction: used: screen == patched screen + modelled figures, 0 bytes off on 521 updates

## Stage log
- 2026-12-01 stage 1 (feasibility 3d, design, preview, colour proposal): about 4 h, about 90 tool calls, 0 owner rounds.
