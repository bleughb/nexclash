# RoboCop (Ocean, 1988; 128K) - stage 1 (design): feasibility done, build not started

Techniques: `patch.scratch-redirect`, `patch.preserve-r`, `patch.restore-speed`, `patch.display-atomic-switch`, `detect.pacing-structure`, `detect.routine-removal`, `verify.update-locked-pace`

## Next session
Stage: 2 (build)            State: feasibility (PLAYBOOK 3d) done 2026-12-01, verdict: feasible with the design below
Inputs: reference-local/robocop: robocop-start.z80 (20693fdfd76e78dedbdfb90c9e3944cb), robocop.rzx
        (08787ee5b4f6284aa52451036ab042d8, 38,881 frames, whole game to the ending); target tape
        `Robocop (1988)(Ocean)[48-128K].tzx` (70638bdef12135982b8e5d3718f36df5)
Branch: add-robocop         Commit: (this file's commit)
Checks: removal experiment (whole RZX in sync), plot model (46,093 of 46,304 plots exact), buffer writer
        and reader census, isr (8,000 frames), timing per loop; scripts in the notes folder (below)
Pending user answers: the owner questions below (the owner's standards answer the defaults)
Start with: copy nexclash/renegade.py + asm/renegade_hooks.asm (Target Renegade: same plotter family) and
        write the sites below; first milestone the early integrated diagnostic (PLAYBOOK 6)
Read: games/target_renegade.md (Build), PLAYBOOK stage 2, docs/ENGINE_TEMPLATES.md checklist
Open: the clipped-edge plot cases (Feasibility, plot model); crosshair depth; ED-209 is scenery

Notes folder (outside the repo, scripts and evidence):
/home/jon/Dev_Projects/NextTang-evidence/2026-11-02-nexclash/pilot/runs/robocop/ (scripts/, tmp/,
robocop_sprites_preview.png). Intake: ../model-test/robocop/sonnet/INTAKE.md (cheats, loading screen, target).

## Facts (observed unless marked)
- 128K. Start snapshot at the title, PC 0xAC7C, ROM 0 selected (7FFD = 0 in play too: the game never selects ROM 1),
  IM 2, I = 0x83, vector to 0xD7D7 (bank 0 at 0xC000). Main loop 0x84E5: EI / HALT at 0x84F6-0x84F7, then the
  calls; one game update every 3 frames (10,296 of 10,308 loops), interrupts off from the first DI of the update
  (a plot, the composer or the blit) until the next EI / HALT.
- Not a multiload on a 128K. The tape's five turbo level blocks (18,090 / 21,930 / 18,090 / 14,338 / 8,258 bytes,
  each after a TZX "stop the tape if in 48K mode" block) are the 48K multiload; in 128K mode they all load at
  the start into banks 1, 3, 4, 6, 7. Banks 1, 4, 6, 7 never change over the whole recording (bank 3: 76-81 music
  variable bytes); each level's code and graphics are copied from them into bank 0 0xC000-0xEFFF and bank 2.
  So the patch needs no tape feeder and no prompt removal.
- Tape target: every TZX block of the Ocean tape is one nxc.py reads (0x10, 0x11, 0x14 data; 0x12, 0x13, 0x21,
  0x22, 0x2A, 0x30, 0x32 skipped). Banks 1, 3, 4, 6, 7 are on the tape verbatim (59-64 of each bank's 60-64
  distinct 256-byte chunks found in the TZX); banks 0, 2, 5 only partly (27/48, 20/63, 24/53: the loader builds
  them), so a tape-target patch would carry roughly those three banks' residue plus the engine (not measured).
- Recording coverage (robocop.rzx, by frame): level 1 street 700-5950; hostage scene 1 (first-person, the woman
  held at gunpoint) 6225-7150; level 2 street 7250-12970; Detroit Police and photofit 13190-16400 (a separate
  program, no update loop, drawn to the screen by overlay code in bank 0 0xF9xx-0xFDxx); level 3
  16600-24600 (cyan factory); level 4 24820-31960 (white interiors); level 5 32150-37640 with ED-209; final hostage scene (the
  President) 37830-38600; ending text from 38793. No level is missing; no game over (the ending is reached).

## Rendering model (scan of bank 0 0xF000-0xFFFF over all 38,881 frames, every writer and reader)
| Stage | Code | What |
|---|---|---|
| buffer | bank 0 0xF000-0xFFFF | 8 bands of 16 lines; line L, column C (bytes) at 0xF000 + (L & 15) * 256 + (L >> 4) * 32 + C |
| composer | 0x9362 (writes 0x93CB-0x9418, 0x9434-0x9477) | full redraw every update from 16x16 tiles (four 2-pixel pre-shifted sets in bank 0 0xD800-0xEFFF), beeper OUT 254 inside |
| figures | 0x8B4F, writes 0x8C27-0x8C90 (as stored), 0x8E44-0x8EC6 (mirrored, table 0x8000), 0x8CC3-0x8D3C (dissolve) | masked parts (AND mask, OR data), serpentine rows |
| shots | 0x9AF2 (writes 0x9B49, 0x9B5F) | 18 slots at 0x843D, 2 bytes x 4-16 lines, masked |
| crosshair | 0x720E-0x7240 (hostage scenes only; level code, other bytes there elsewhere) | a vertical line (AND 0xC7 / OR 0x10 down a column) and horizontal lines, drawn after every figure |
| other buffer writes | 0x61E0 fill 0xFF (level start), 0x6501 fill 0xFF (scene end), 0x9BA6 glyphs (frames 25029-25194), 0x9C57 level copy, overlay code bytes 0xF9D1-0xFC3A (police screens) | |
| blit | 0x94B1-0x95C4 (stack blit, DI) | columns 1-27, lines 0-127 to screen x bytes 1-27, y 8-135; checked: screen = buffer on all 206 sampled blits (every 50th, removal run) |
| reveal | 0x62E7 (reads 0x62F7) | buffer to screen row by row with a beeper sweep (level start and end) |
- Readers of the buffer: the plotters (masking), the blit, the reveal, the fills' LDIR, 0x66F8 (an LDIR of 0xD800-0xF0FF
  to 0x6700 at frame 13197, level data) and the police-screen overlay code reading its own bytes. No game logic
  reads figure pixels (confirmed by the removal experiment below).
- Part record (HL at 0x8B4F): [y off][x off][graphic word]; graphic = [rows][width bytes] then rows x width
  (mask, data) byte pairs. D = y, E = x (bytes), carry = mirrored. Placement (plot model): top line = D - yoff;
  columns from E - xoff + 1 (as stored) or right to left from E + xoff + 1 (mirrored, bytes through the table at
  0x8000); even rows run in the stored direction, odd rows reversed; lines 0-127 and columns 1-27 kept.
- Dissolve: an object's state handler (0x9879) patches the plotter's jumps 0x8C21 / 0x8E3C to 0x8CAD / 0x8D02; that
  variant fills the mask hole with ~(R OR mask): random static in the silhouette, the data ignored.
- Callers of 0x8B4F: 0x891B / 0x8925 / 0x8943 (player, two or three parts), 0x8767 / 0x8781 (5 object slots at
  0x8473 + 11 i, two parts each), 0x744C and 0xAE82 (level code, levels 4-5). ED-209 is NOT a plotter figure:
  the composer draws it from tiles (it stays in the ULA picture in the removal experiment).

## Feasibility (PLAYBOOK 3d)
- Pacing (card detect.pacing-structure, measured over all 10,308 updates): update period 3 frames (212,724 T).
  Busy time from the wake to the end of the blit: median 160,133 T, max 210,713 T; composer 71.4K T, blit 57.3K T
  (medians); composer end to the music call (figures, shots, logic) median 23.3K T, max 69.1K T. Slack to the
  3-frame period: median 52.6K T, min 2.0K T; under 5K T in 2 updates, under 10K in 5, under 15K in 17, under 30K
  in 202. Added hook time beyond an update's slack turns that update into 4 frames (a slowdown the original does
  not have). Sound: AY music from 0x6155 (bank 3, twice per update) and the ISR; beeper effects inside the composer
  and the reveal: both keep their own timing only if the hooks keep the original instructions in place.
- isr (8,000 frames, 2,589 interrupts): handler 0xD7D7 uses R (LD A,R / RLA: R bit 7 is a flag the main loop sets
  with LD R,A at 0x84E3), up to 22 stack bytes, writes 7FFD (music paging; on the Next that resets MMU slots 6
  and 7); slots touched 3, 4, 5, 6; never 0, 1, 2, 7.
- Removal experiment (card detect.routine-removal; scripts/removal.py): every figure plot (0x8C0C / 0x8E25 to
  0x8C9E) and every shot plot (0x9AF2 to 0x9B77) writes a scratch copy; the buffer is put back at each exit. Result:
  all 38,881 frames replay in step (no desync), 52,544 plots, 7FFD = bank 0 at every one, no nesting; the blit then
  shows only scenery (tmp/removal.png). So nothing in the game consumes the figures' buffer pixels.
- Plot model (scripts/plotmodel.py, every byte of the buffer per plot): 46,304 plots; exact on all 12,496 mirrored,
  31,271 of 31,440 as stored, 1,070 of 1,098 mirrored dissolve and 1,256 of 1,270 dissolve (mask-hole bytes
  only). The 211 others are clipped edges: a part clipped at the top by an odd number of rows (the game rounds the
  skip with AND 254 at 0x8B67, so its row parity and start line differ from the plain model) and dissolve parts
  clipped on the left (drawn one column to the right). Both are deterministic functions of the logged values:
  stage 2 models them from the code at 0x8B67-0x8BEE / 0x8D6A-0x8E24, or the verifier finds them.
- Budgets (measured): at most 14 parts and 11 shots in one update; part width 2-7 bytes, height up to 53 lines;
  387 distinct (graphic, mirrored) parts over the game; at most 54 16x16 sprites in one update (mean 17.1):
  within 128 sprites, and 54 four-bit patterns (6.9K) twice over fit the 16K pattern memory. Graphics all end
  at or below 0xD7D8 (never in MMU slot 7), shots' graphics below 0xAE28.
- Constraints: (a) the buffer stays what the game computes for every reader except the blit: met by plotting into a
  scratch page (only the buffer differs, and only by the figures, which nothing reads); (b) the original plot
  timing kept: the plotter still runs, only its target page changes, so the cost is the page switch and the log;
  (c) the new work (pattern build, upload, attributes) has to fit the slack: run at 28 MHz at the blit with a
  pattern cache per (graphic, mirrored); a miss costs about 330 T (3.5 MHz terms) per 16x16 pattern from nibble
  tables (inferred, not measured), a hit only the upload.
- Decision: feasible "the usual way" (sprites over the game's picture), design below. Rejected: hooking the blit
  alone (the figures are already merged into the buffer there, and a buffer difference loses which paper pixels
  belong to a figure); emulating the plots in the hook (the scratch page keeps the game's own plot, timing and
  clipping for free).
- Next experiment (stage 2 entry gate): the early integrated diagnostic: a real NEX with the plot / shot hooks and
  the commit, run on the recording; success = replay in step, the sprite layer equal to the plot model on every
  update (the 211 edge cases explained or modelled), and JNext pace within the toolkit's limit (docs/CHECKS.md).

## Design (proposed, not built)
- Memory: hooks in the alt ROM image the game selects: ROM 0 (Target Renegade's altrom0 route); one Next page as
  scratch + hook state at MMU slot 7 only while interrupts are off (plots, shots, the commit); the 0x8B4F log runs
  with interrupts as found, so its state page goes in slot 2 (the ISR never touches it), slot 2 = page 10 back
  before returning.
- Sites (original bytes at the start and at frames 2000 / 20000 / 30000 / 35000):

  | Site | Original | Hook |
  |---|---|---|
  | 0x8B4F | DA 58 8D (JP C,0x8D58) | log the part: record, D, E, carry, dissolve flag; then the JP C |
  | 0x8C0C / 0x8E25 | F3 ED 73 9F 8C (DI / LD (0x8C9F),SP) | DI, save SP in the hook page, slot 7 = scratch page |
  | 0x8C9E | 31 nn nn (LD SP,nn; nn rewritten every plot) | slot 7 back, SP from the hook page, RET (no game write lands here once the entries are hooked) |
  | 0x9AF2 / 0x9B77 | F3 ED 73 78 9B / 31 55 AA | the same pair for the shots; log each shot at 0x9B41 or from the slot table |
  | 0x94B1 | F3 21 2F 40 (DI / LD HL,0x402F) | commit: log to sprites (cache, upload, attributes, hide the rest), then the blit |
  | 0x61E0, 0x6501, 0x62E7, 0x620B | 21 FF EF / 21 00 F0 / 0E 00 16 01 / 21 00 40 | hide every sprite (level start, scene end, reveal, screen clear: the police screens and the ending have no update loop) |
- Sprites: every part and shot, in plot order (the game's depth: later on top), 4-bit, mask-clear pixels opaque,
  clip window x 8-223, y 8-135 (screen columns 1-27, rows 1-16). Dissolving parts: the silhouette filled with
  random static in the figure's colour (R at the commit), as the game does.
- DMA / DDMA (docs/DDMA.md): the design copies no buffer (the scratch page replaces a copy), so the DMA work is
  the pattern upload (at most 54 x 128 bytes an update) by zxnDMA to port 0x5B, OTIR as the no-DMA route; DDMA
  has nothing to do here. Measure both routes in stage 2 (docs/DDMA_IMPLEMENTATION.md).
- Kept on the ULA: scenery, HUD, text, the police and photofit screens, ED-209 (tiles), the crosshair lines.
- Cheats: the intake's set (Infinite Lives, No Pause When Shot, Immunity, Infinite Time (2), Unlimited Bullets with
  its guard 255, Turbo Speed); dropped: No Enemies, Infinite Time, Number of lives. No new cheat searched yet.

## Questions for the owner (with the design)
1. Crosshair in the two hostage scenes: the game draws it over the figures; as ULA lines it would pass behind the
   figure sprites. Proposed: the crosshair lines become sprites too (about 22 thin sprites), on top.
2. ED-209 is drawn as scenery tiles: keep it in the ULA picture (no clash fix for it), or a later special case.
3. Dissolving enemies: random static inside the silhouette, in the figure's colour (proposed), or plain fade.
4. Colours, proposed (to judge in play): RoboCop steel blue-grey body, black visor and lines; street punks in
   their own colours per kind (leather brown, denim blue, red); hostages pale skin and a light dress; shots yellow;
   the owner's painting decides.

## Open
- The 211 clipped-edge plots: model them from the code, not by exception.
- The shot model (2 bytes x C lines, serpentine) is from reading 0x9B27-0x9B76 and the preview, not yet byte-checked.
- Patch and built game size: not built. Plain conversion (survey): 147,968 bytes .nex.
- First start: the tape target carries banks 0, 2, 5 residue; measure once the start state exists.

## Lessons
- [local: RoboCop facts; the method is the existing cards] The 128K tape is one load: the 48K multiload's level
  blocks all load into banks 1, 3, 4, 6, 7, which never change in play (observed over 38,881 frames); a launch note
  calling it a multiload was the 48K behaviour.
- [local: game facts] A back-buffer composer whose plotters keep the DI they already had can plot into a scratch
  page at MMU slot 7 with no timing change: removal experiment in step over the whole game (demonstrated in the
  simulator, not on hardware).
- [deferred Open: reconsider when another game needs the full routine-span list] `scan --writers` lists at most 20
  routine spans and then "...": three of RoboCop's 23 buffer writer spans (overlay code) were hidden; a hand-rolled
  writer census found them.
- [local: game facts] Same plotter family as Target Renegade (part entries [y off][x off][graphic], serpentine
  (mask, data) rows, a mirror table): its engine is the template.

## Technique use
- detect.pacing-structure: helped: the 3-frame update and its slack decided where new work may run.
- detect.routine-removal: helped: the scratch-page removal kept the whole recording in step, so no consumer of the
  figure pixels.

## Friction
- reuse: [local: removal.py and plotmodel.py hold RoboCop's addresses; the build's verifier starts from them]
- retries: [none: no toolkit retry; one trace was rerun without the HALT address (HALT repeats its own PC)]
- environment: [none: no workaround needed]
- hand-rolled: [deferred Open: reconsider when another game needs the full routine-span list] the full buffer writer
  list (scan --writers stops at 20 spans).
- scratch: [local: scripts kept in the notes folder runs/robocop/scripts as the build's starting point]

## Stage log
- 2026-12-01 stage 1 (feasibility 3d, no build): about 3.5 h, about 70 tool calls, no user rounds.
