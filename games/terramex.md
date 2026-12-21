# Terramex (128K, flick-screen arcade adventure with an explorer team)

Techniques: `patch.scratch-redirect`, `patch.preserve-r`

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: terramex.z80 sha256 03499608235f, terramex.rzx sha256 cbe8563ad21d, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 24415 (0x5F5F); IM 2, DI, I = 0x8E; up to 28 bytes below the interrupted SP; border 0. Plain: terramex.nex: tail at 0x5C8E (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (142 bytes the game reads there, first 0x5B04); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: the explorer and creatures move over coloured scenery in the 256x128 play area; pixel memory redrawn through 99% of the analysed seconds). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 51148 frames; survey/open_calls.json lists no open site)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer at 0xE000-0xEFFF (256x128 play area, 4096 bytes) copied to the screen by 0x9BEB (93% of pixel bytes, 75% by block copy; called from 0x9BCE and 0x9BD5); back-buffer writers 0x9C7E and 0x9D48 (about 2.9M and 2.4M bytes into 0xE000-0xEFFF) and 0x99A4 (room build, 4096 bytes a call, 36 calls from 0x9911); 0x9DF8 masked/OR plotter (from 0x9DED and 0x9BC7) reading tile data 0x8400-0x883F and two code maps 0xE2C0-0xE57F / 0xE7C0-0xEB7F; HUD panel plotters 0x9EBD / 0x9EE3 (y 136-183, inventory icons); 0xC37F full-screen draw (title/loading screens, bank code at 0xC000). Pacing: IM 2 (I=0x8E, vector 0x8EFF -> 0x5F5F -> 0x9491), 15000 interrupts in 15001 frames; the ISR pages 7FFD (banks 0, 1, 4, 6 at 0xC000) and plays music. Screen bank 5 only. LD A,R at 0x91FB (random, AND n follows) and 0x93A6. 25 self-modified instruction bytes at 0x5FE6-0x5FEE written by 0xC0DB. Clash CLEAR (2.2% of frames, worst 32 cells).
- inferred: figures are composed into the back buffer (0x9C7E / 0x9D48 lead) and the play-area colours are per-cell attributes the copier does not touch; hooks must name banks for any site at 0xC000+.
- unknown: which of 0x9C7E / 0x9D48 draws the explorer and creatures vs scenery; figure colour source; whether the game reads figure pixels back from 0xE000 (collision). Snapshot code: not yet (stage 0) compared beyond the A0 check's clean-dump step.

## Patch plan (STANDARD 4-5)
- Roles (read, A1): main loop 0x9018 (no HALT: CPU-paced; 0x9040 CALL 0x9B22 once a loop); 0x9B22 draws the five figure slots of the table 0x5B04 (4 bytes each: x, y, graphic, flags bit 7 = mirrored; graphic 127 = empty slot) into the back buffer 0xE000-0xEFFF (screen layout, 128 lines) by the masked plotter 0x9C7E (graphic 0x6000 + 72 * n, 3 columns x 24 rows; mask from the game's table 0xFF00 over the row above, the row and the row below: a 1-pixel paper surround), then the item plotter 0x9DF8 (slots 0x5C0E, 0x5C13, 0x5B99: graphic 0x8400 + 72 * n, x on a cell column) writes the back buffer and the screen, then the dirty-box copier 0x9BEB copies the old (0x5AE4 table) and new boxes (0x5B04 table) to the screen, then 0x9D3C (0x9D48) puts the room tiles (map 0xF800, tile data from (0x5B72)) back under every figure. 0x9880 sets up a room (0x99A4 builds the whole buffer, screen and attributes); 0x906D leaves play (game over / quit to the front end). The game reads no figure pixel back: every back-buffer read is the plotters' own read-modify-write (0x9CB8, 0x9CBD, 0x9CE7, 0x9E3E) or the copier (scan over 6000 frames); collisions use the tile map 0xF800.
- Routine 0x9C7E: figure plotter. Evidence: 0x9CBB LD (BC),A
- Routine 0x9DF8: figure plotter. Evidence: 0x9E41 LD (DE),A
- Routine 0x9BEB: screen copier. Evidence: 0x9BFF LDI
- Routine 0x9D48: erase. Evidence: 0x9D7E LD (HL),A
- Routine 0x99A4: back buffer writer. Evidence: 0x99DF LD (BC),A
- Chosen: patch.scratch-redirect (call target redirectable true: the plotter stores 0x9CBB, 0x9CC0, 0x9CEA and 0x9E41, 0x9E46 are single LD (BC),A / LD (DE),A that become LD A,(BC) / LD A,(DE), same length and time, A reloaded after each; hook page slot free true for a hook with interrupts held off (the ISR 0x5F5F -> 0x9491 writes 7FFD, which maps the ROM over slots 0-1, so hooks run DI and give IFF back); gameplay reads figure pixels false: buffer readers above). Rejected: patch.xor-shadow (composition is masked AND/OR into a back buffer, not XOR: 0x9CB9 AND E / 0x9CBA OR H); patch.attribute-shadow (no figure routine writes an attribute: 0x5800-0x5AFF writers are the room build 0x99BC, the HUD 0x9528 / 0x9464 / 0x8F9C and the front end 0xC38C / 0xC399 / 0xC1D2).
- Blitter evaluation: not used in the first build because the copier 0x9BEB runs unchanged (dirty boxes of 4 x 24 bytes, zig-zag LDI/LDD: short rows a DMA set-up would not repay) and the figures leave the ULA; candidate for later: none measured (docs/DDMA.md).
- Default 1: every figure a sprite: the five 0x5B04 slots (0x9C7E, one caller chain 0x9B52 -> 0x9C6A) and the three item slots (0x9DF8 from 0x9DED and 0x9DF4), shown at the commit after the copier (0x9BD5), solid inside the game's own mask with the mask surround in the paper colour (black: the play area's paper is black or bright black at every figure, measured).
- Default 2: scenery, HUD (score, inventory 0x9EBD / 0x9EE3), text stay on the ULA.
- Default 3: depth: the original's draw order: slot 0 (the explorer) first, slots 1-4, then items; later on top.
- Default 4: colour: figures write no attribute and take the cell's ink, so (standing answer, Colour none) each figure type's most common on-screen ink, measured over 15000 frames: the explorer (graphics 0-35) white; creatures 81-84 white, 88-91 bright white, 92-95 white, 96-99 bright magenta, 100-103 white, 36 / 44 / 153 / 154 yellow; items: their own most common ink (bright magenta, white or yellow).
- Default 5: sprites off at room set-up (0x9880) and on leaving play (0x906D); the next commit shows them again.
- Not covered: 0x9A09 / 0x9A2F redraws a foreground tile block over the explorer (11 loops in 51148 frames): the sprite stays in front there; listed as unconvertible.
- See-through: no (the plotter masks: 0x9CB9 AND E).
- Design asks: effects, outlines, unconvertible, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-21, pace 0.99 (emulator) is below 1.00 of the original: it passes the 0.95 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-21, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-21, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it

## B1 build (hooks and a booting build)
- Hooks: the plotter stores 0x9CBB / 0x9CC0 / 0x9CEA (figures) and 0x9E41 / 0x9E46 (items) become LD A,(BC) / LD A,(DE) (same length and time), so the back buffer and the screen keep the scenery. e_commit (JP at copier.exit 0x9BD5, after the dirty-box copy) turns the five 0x5B04 slots and the three item slots into 16x16 4-bit sprites (4 a figure, 24 x 24 pixels in a 32 x 32 box), hides the last commit's unused sprites, runs the displaced LD HL,0x5B44 and goes on at 0x9BD8. e_hider (room set-up 0x9880) and e_hidel (leave play 0x906D) hide sprites 0-63 and run the displaced bytes.
- Patterns: built from the game's own graphic and mask table 0xFF00 (mask = prev | cur | next row), mirror through the game's 0xFE00 table (exact bit reversal: measured), ink pixel index 1, mask surround index 2 (black), outside 0 (transparent); a 32-entry cache keyed by (graphic, flags), oldest of age 2 or more replaced; 0 misses on show over the check windows.
- Placement: figure pixel x0 = slot x, line = slot y (play area at screen line 0, no wrap: x 0-230, y 0-104 over the whole recording); items at x & 0xF8. Clip window 0-255 x 0-127 (the play area). Sprite order = draw order: slot 0 first, items last, higher sprite number on top (NextReg 0x15 = 1).
- Machine facts (read, B1): the IM 2 routine 0x9491 writes 7FFD each frame (music in bank 6 at 0xC000), which maps the ROM over slots 0-1 on the Next: the hooks' state page sits at slot 5 (NextReg 0x55, 0xA000-0xBFFF, restored to page 5), and a replay of 3000 music calls showed the interrupt path touches slots 2, 4 and 6 only, so interrupts stay on inside the hooks. LD A,R at 0x91FB and 0x93A6: R is handed back (HLIB_R_IN/OUT; DELTA 118 for the commit and the room hide measured, 116 for the leave hide by its instruction count).
- Hooks: alt ROM image 1 at 0x2800 (904 bytes), set-up 94 bytes at 0xD000 in the state page; tail at 0x5C8E (ROM paths: never read before written); 0x5B00-0x5BFF kept by the stub (keep_printer_buffer: the figure table 0x5B04 is game data the game reads first).
- Differential check (step 6), 3000 frames: registers incl. R, memory (screen bitmap compared as the composite: ULA plus sprites against the original's screen, pixel by pixel inside the play area), sprite pixels against the figures rebuilt from the slots: no mismatch; 1031 passes, 2086 figures, 589541 sprite pixels. Extra time over the original: 1649 T a pass, 846 T a room hide; mean 569 T a frame, worst 24144 (a pattern build burst).
- Composite exceptions (reasoned, counted): an item slot holding 254 (erase) puts the tiles back over a figure for one frame in the original (4 passes in 3000 frames): the sprite stays shown there; the foreground block 0x9A2F over the explorer is Not covered (0 passes in the window).
- Whole recording (51148 frames, scratch driver over the engine's verify): 17787 passes, 42933 figures, 10575280 sprite pixels, no mismatch; 86 room hides; item erase boxes 22 passes; foreground block over the explorer 11 passes (Not covered); extra 1611 T a pass, mean 561 T a frame, worst 32538. The leave hide ran once (frame 50733) but the original does not return from the front end before the recording ends, so its compare (and DELTA_L 116) is unproven: B2 or a recording that quits to the menu and starts again.
- Colour (B1): the Default 4 table, extended with each graphic's most common ink over the whole recording; replaced in B2 by the cell ink under the figure (Default 4 line below).
- Negative controls (3000 frames): sprites never shown, figures left in the buffer, R not handed back, sprites left on at room set-up, stale pattern cache: all caught.

## B2 (verify, colours, pace)
- Pace start: 87-89:2; 105:0; 144-150:K:UP; 200-206:K:FIRE
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0x9BD5
- Dry run (600 frames after the start keys, held LEFT + FIRE): pass 0x9BD5 225 times on the original, 224 on the build (first at frame 226).
- Start screens: the menu (1 keyboard, 2 Kempston, 3 Sinclair, 0 start), then a character choice: UP moves the hand onto a character and FIRE picks him; without the FIRE press the game waits on the choice screen. The emulator meter (headless JNext) passed 0x9BD5 251 times in 900 frames with these keys (Kempston on joystick 1 works; keyboard 1, 0, O then SPACE reaches play the same way). The keyboard controls (0xB8FE): Z left, X right, O up, K down, SPACE fire.
- Visible colour (verify counters, visiblecheck.report): method attribute bytes each figure pass and hide writes, original and build, at every event; cells checked 64; still a figure colour 0; original 0 (no figure routine writes an attribute: a figure takes its cell's ink, so no cell ever holds a figure colour).
- Default 2: met: no hook touches the scenery, HUD or text writers (room build 0x99A4, tile put-back 0x9D48, HUD 0x9EBD / 0x9EE3, front end 0xC37F); the only patched stores are the figure and item plotter stores (sites table), and the verify compares the ULA screen outside the figures pixel by pixel with the original over the whole recording.
- Default 3: met: sprites are numbered in the draw order (slot 0 first, slots 1-4, then the three items), NextReg 0x15 = 1 puts the higher number in front, and the verify builds the composite from the sprites in that order against the original's screen (10575280 sprite pixels, no mismatch).
- Default 4: met: B2 changed the rule from the per-type table to what the screen shows: each figure takes the ink and bright of the attribute cell under its box's middle at the commit (the original draws a figure in its cell's ink, so a fixed white explorer showed grey where the original shows him yellow: the bulk look item f found it at all four moments); the verify checks every figure's sprite colour against that cell at every pass (2086 in 3000 frames), visible colour cells 64 checked, 0 left holding a figure colour.
- Hook diff (advisory) ghosts and left overs, explained: with start keys that reach play (600 frames) it reports ghosts that follow the explorer and other figures, and 1-2 frame left over items. The difference panel is empty under every ghost: the build's ULA holds the same figure ink as the original's. The tester re-syncs the game RAM the build left unlike the original at each frame point (632 addresses, all in the back buffer 0xE000-0xEFFF that the redirected plotter stores leave without figures by design), so the original's figure pixels are copied into the build's buffer and the unchanged copier 0x9BEB puts them on the screen under the sprite. A left over is the same copy one frame after the original's item erase box cleared the item. Neither is in the build itself: the whole-recording verify (no re-sync, ULA plus sprites against the original) has no mismatch.
- Look moment 1: same room (the rock wall west of the start, frame 507), the explorer is one solid figure in his cell's yellow-on-olive ink at the same place and pose, no other figure on screen, nothing left behind, HUD and scenery unchanged.
- Look moment 2: same room (the rock wall west of the start, frame 807), the explorer is one solid figure in his cell's yellow-on-olive ink at the same place and pose, no other figure on screen, nothing left behind, HUD and scenery unchanged.
- Look moment 3: same room (the rock wall west of the start, frame 1107), the explorer is one solid figure in his cell's yellow-on-olive ink at the same place and pose, no other figure on screen, nothing left behind, HUD and scenery unchanged.
- Look moment 4: same room (the rock wall west of the start, frame 1407), the explorer is one solid figure in his cell's yellow-on-olive ink at the same place and pose (the build's moment is 6 frames later: one animation step apart), no other figure on screen, nothing left behind, HUD and scenery unchanged.
- Blitter evaluation: CPU: e_commit runs once a figure pass (0.35 calls a frame over 51148 frames, worst 1), 1611 T a call over the original (hook time at 28 MHz), block moves a call: a pattern upload of 512 bytes (OTIR to 0x5B, 4 runs of 128) only on a cache miss (0 misses on show, a burst at a room change: worst frame 32538 T extra), 5 attribute bytes a sprite (at most 32 sprites, 160 bytes); the dirty-box copier 0x9BEB runs unchanged (boxes of 4 x 24 bytes by LDI/LDD). Under 1 KB a frame in blocks of 128 or less: below the crossover (lesson.blitter-tiny-copies-cpu).

## Open
Toolkit: the A0 survey crashes on 128K recordings in survey.tile_layer_maps (slice of the paging Memory); fix belongs in a toolkit PR.

## Lessons
- [kb lesson.pace-inputs-dry-run-first] failed: B2 attempt 2 ran the emulator pace meter with a Pace start that stopped on the character choice screen (0 passes of 0x9BD5 in 60000 JNext frames); the simulator dry run had passed only because its default held keys press FIRE, which picks a character; worked: the FIRE added to the Pace start (200-206:K:FIRE) and a Pace keys line, proven by an uncounted JNext probe (251 passes in 900 frames, Kempston and keyboard alike); earlier sign: a start screen after the menu that the start keys never leave without the held keys.
- [deferred Open: reconsider when the 128K survey slice fix lands in a toolkit PR] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (slice of SkoolKit's paging Memory through simrun.W, TypeError), about 15 minutes lost, not counted; rerun with a slice-capable Memory outside the checkout passed. Warning sign: any 128K snapshot.
- [none: intake only, nothing new worked] worked: none
- [kb lesson.7ffd-write-maps-rom-over-slot-1] worked: B1 put the hooks' state page at MMU slot 5 instead of slot 0 after a replay showed the music interrupt never touches slots 3 and 5, so hooks run with interrupts on and no interrupt is lost; earlier sign: an IM 2 routine with OUT (0x7FFD) every frame.
- [local: item erase slots in Terramex] failed: the first composite check failed at frames 347 and 1284: an item slot holding 254 makes the original put tiles back over a figure for one frame; worked: count those boxes apart (4 passes in 3000 frames); cost one verify run.
- [local: Terramex figures take their cell's ink] failed: the A1 colour table (each figure type's most common ink over the recording: the explorer white) showed a grey explorer where the original shows him yellow, at every look moment (item f, colour not in the original's palette); worked: the ink of the cell under the box's middle at the commit; earlier sign: the A1 census note "a figure takes the ink of the cell it is in".
- [deferred Open: reconsider when the bulk B2 brief sets the emulator variables] failed: the first B2 check ran without NEXCLASH_JNEXT / NEXCLASH_JNEXT_CARD, so the emulator pace was "not measured" and look item a failed (attempt 1 of 2 spent); worked: run check with both variables set for that one command.
- [deferred Open: reconsider when the auto line names keep_printer_buffer in its boot MISMATCH] process: a 128K game whose data starts in the printer buffer (figure table 0x5B04) fails the boot check with "RAM at the game start differs" until the Patch sets keep_printer_buffer; the auto line names it only in the ROM paths warning.

## Friction
- reuse: [none: intake only]
- retries: [none: the survey crash was not counted as an attempt]
- environment: [local: 128K survey crash worked around outside the checkout] a preload that gives SkoolKit's paging Memory a slice path, no toolkit file changed.
- hand-rolled: [none: intake only]
- scratch: [local: B1 position, interrupt and verify probes kept out of the repo] B1 measured the figure range and the interrupt's slots with two replay probes and drove the verify from a scratch script.
- retries: [deferred Open: reconsider when sitetable reads banks from any 64K view] B1: a 128K site at 0xC000+ needs its bank, and the engine's own 64K view had none: the banked check read nothing until the view carried banks 5, 2 and 0.
- retries: [kb lesson.pace-inputs-dry-run-first] B2 lost two attempts: 1 environment (the check ran without the emulator variables, a set-up fault in the brief), 2 toolkit-gap (the dry run passed start keys that rely on its default held keys; the emulator meter has none and never reached play).

## Technique use
- [none: no card or probe used this stage]
- patch.scratch-redirect: used: applied in B1 (plotter stores to loads, commit hook after the copier); verify IDENTICAL over 3000 frames.

## Lesson use
- [none: no shared lesson read at intake]
- lesson.7ffd-write-maps-rom-over-slot-1: used: read at B1, applied (state page at slot 5, interrupts on).

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage B2 (B2 passed after unpark: the pace start now picks the character (FIRE); emulator pace 0.9927 (speed revisit); look a-g pass; hook diff ghosts explained as the tester's back-buffer re-sync): 2 retries (environment, toolkit-gap).
