# Terramex (128K, flick-screen arcade adventure with an explorer team)

Techniques: `patch.scratch-redirect`, `patch.preserve-r`

## Next session
Beta 3 (2026-12-23) keeps the figures through a room change (Default 5). Inputs: terramex.z80 sha256 03499608235f, terramex.rzx sha256 cbe8563ad21d. Start with: the hardware round (Look owed).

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
- Default 1: every figure a sprite: the five 0x5B04 slots (0x9C7E, one caller chain 0x9B52 -> 0x9C6A) and the three item slots (0x9DF8 from 0x9DED and 0x9DF4), shown at the commit after the copier (0x9BD5): the body (the graphic's own pixels) solid in one fixed colour, a 1-pixel outline, the rest of the box transparent (gaps between limbs show the scenery). Every figure and item is a sprite that carries its colour inside its own shape and outline, and no attribute cell is written (owner, hardware test 2026-12-22).
- Default 2: scenery, HUD (score, inventory 0x9EBD / 0x9EE3), text stay on the ULA.
- Default 3: depth: the original's draw order: slot 0 (the explorer) first, slots 1-4, then items; later on top.
- Default 4: colour: one fixed colour a figure type (owner, hardware test 2026-12-22). The game writes no figure colour of its own (the plotters write pixels only), so: the explorer (figure slot 0, every pose) dark white (Spectrum white, not bright); every other creature group and item graphic one colour chosen once: the one the original showed it in most often over the recording (51148 frames), one an animation group. Where it is set: nexclash/terramex.py `PLAYER_COL`, `FIG_GROUPS`, `ITEM_COL`; the hooks have them in the state page tables FCOL / ICOL; asm `PLAYER_COL` must match `PLAYER_COL`.
- Default 5: figures stay as long as the original shows them (Where the sprites go off, below).
- Not covered: 0x9A09 / 0x9A2F redraws a foreground tile block over the explorer (11 loops in 51148 frames): the sprite stays in front there; listed as unconvertible.
- See-through effect: no: the original masks every figure (0x9CB9 AND E clears a 1-pixel surround, 0x9CBA OR H puts the ink in): no scenery shows inside a figure. A figure takes the ink of the cells it crosses only because the plotters write no colour; that is the changing colour the owner turned down (Hardware, below), not kept as an option.
- Player colour: dark white
- Player figure: frame 1153, 181,24-197,47: the character with the hat; the recording's keys move him, he is figure slot 0 (0x5B04) at every pass
- Figure outline: shape: 1 pixel, only the up / down / left / right neighbours of a body pixel (never a diagonal), one fixed colour, black, as the figures are single colour; it replaces the game's own 8-neighbour surround. Set in asm/terramex_hooks.asm `OUTLINE` and the state page tables H1 / V1 (nexclash/terramex.py `outline_tables`); the NXC option `No figure outlines` gives the build without it (the state page's pixel table).
- Design asks: effects, outlines, unconvertible, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9933 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 507 (build frame 510): 1 open pixel(s) at (151, 94)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 227, (103, 95): look there); h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)

## B1 build (hooks and a booting build)
- Hooks: the plotter stores 0x9CBB / 0x9CC0 / 0x9CEA (figures) and 0x9E41 / 0x9E46 (items) become LD A,(BC) / LD A,(DE) (same length and time), so the back buffer and the screen keep the scenery. e_commit (JP at copier.exit 0x9BD5, after the dirty-box copy) turns the five 0x5B04 slots and the three item slots into 16x16 4-bit sprites (4 a figure, 24 x 24 pixels in a 32 x 32 box), hides the last commit's unused sprites, runs the displaced LD HL,0x5B44 and goes on at 0x9BD8. e_draw / e_cell (room drawer 0x99A4, before the first tile and after each) and e_clear (the menu's clear 0x93AF) take the last picture's figures off as it is drawn over.
- Patterns: built from the game's own graphic (beta 2: the mask table 0xFF00 no longer used), mirror through the game's 0xFE00 table (exact bit reversal: measured), put 1 pixel right and down into a 32 x 32 image so the outline fits on every side; body pixel index 1, outline index 2 (up / down / left / right neighbours of the body, through the tables H1 / V1), outside 0 (transparent); a 32-entry cache keyed by (graphic, flags), oldest of age 2 or more replaced; 0 misses on show over the check windows. Sprite X = 31 + x, Y = 31 + y.
- Placement: figure pixel x0 = slot x, line = slot y (play area at screen line 0, no wrap: x 0-230, y 0-104 over the whole recording); items at x & 0xF8. Clip window 0-255 x 0-127 (the play area). Sprite order = draw order: slot 0 first, items last, higher sprite number on top (NextReg 0x15 = 1).
- Machine facts (read, B1): the IM 2 routine 0x9491 writes 7FFD each frame (music in bank 6 at 0xC000), which maps the ROM over slots 0-1 on the Next: the hooks' state page sits at slot 5 (NextReg 0x55, 0xA000-0xBFFF, restored to page 5), and a replay of 3000 music calls showed the interrupt path touches slots 2, 4 and 6 only, so interrupts stay on inside the hooks. LD A,R at 0x91FB and 0x93A6: R is handed back (HLIB_R_IN/OUT; every DELTA measured: commit 118, a whole room drawn 66, the menu's clear 106).
- Hooks: alt ROM image 1 at 0x2800 (1268 bytes), set-up 94 bytes at 0xD000 in the state page; tail at 0x5C8E (ROM paths: never read before written); 0x5B00-0x5BFF kept by the stub (keep_printer_buffer: the figure table 0x5B04 is game data the game reads first).
- Differential check (step 6), 3000 frames: registers incl. R, memory (screen bitmap compared as the composite: ULA plus sprites against the original's screen, pixel by pixel inside the play area), sprite pixels against the figures rebuilt from the slots: no mismatch; 1031 passes, 2086 figures, 589541 sprite pixels. Extra time over the original: 1649 T a pass; mean 569 T a frame, worst 24144 (a pattern build burst).
- Composite exceptions (reasoned, counted): an item slot holding 254 (erase) puts the tiles back over a figure for one frame in the original (4 passes in 3000 frames): the sprite stays shown there; the foreground block 0x9A2F over the explorer is Not covered (0 passes in the window).
- Whole recording (51148 frames, scratch driver over the engine's verify): 17787 passes, 42933 figures, 10575280 sprite pixels, no mismatch; 86 room hides; item erase boxes 22 passes; foreground block over the explorer 11 passes (Not covered); extra 1611 T a pass, mean 561 T a frame, worst 32538. Leaving play ran once (frame 50733), compared to the menu's cleared screen: equal, R too.
- Where the sprites go off (beta 3; beta 2 hid them all at 0x9880 and 0x906D, before the original's picture went):
  (1) every room change (0x9880 -> drawer 0x99A4, 512 tiles, about 5 frames): walking out, falling, a lost life (0x9090), the last life and time up (0x9372, room 40), room 18 after it. The figures stand until the drawer reaches their row: the clip window's top line goes down a row at a time; all off after the last tile (0x99EB).
  (2) leaving play (0x906D: game over, CAPS SHIFT + Q): the figures stay until the menu clears the screen in address order (0x93AF): each third's figures go as its clear starts. The character choice comes after it: no sprite is on.
  (3) in play, a slot the game has emptied: off at the pass that puts the tiles back, as the original.
  (4) nothing is hidden at the inverted colours (0x916A), messages (0x94F9 writes text, no room) or the pause key (0x9062).
  Known difference: the 8 lines of a row go when the row starts, up to a third of a frame before the original's own cell; a third of the menu's clear likewise (at most 0.6 frame).
  Checked at every room change of the recording (86) and leaving play: at 1,465 moments the sprite layer is what stood before, below the drawn rows, and nothing above; the beta 2 hooks fail it. Cost 8,667 T a room, 0.12 frame. Clean scenery changes the room in one frame instead.
- Negative controls (3000 frames): sprites never shown, figures left in the buffer, R not handed back, sprites left on at room set-up, stale pattern cache, figures gone before the room or the menu, figures a row too long: all caught.

## B2 (verify, colours, pace)
- Pace start: 87-89:2; 105:0; 144-150:K:UP; 200-206:K:FIRE
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0x9BD5
- Dry run (600 frames after the start keys, held LEFT + FIRE): pass 0x9BD5 225 times on the original, 224 on the build (first at frame 226).
- Start screens: the menu (1 keyboard, 2 Kempston, 3 Sinclair, 0 start), then a character choice: UP moves the hand onto a character and FIRE picks him; without the FIRE press the game waits on the choice screen. The emulator meter (headless JNext) passed 0x9BD5 251 times in 900 frames with these keys (Kempston on joystick 1 works; keyboard 1, 0, O then SPACE reaches play the same way). The keyboard controls (0xB8FE): Z left, X right, O up, K down, SPACE fire.
- Visible colour (verify counters, visiblecheck.report): method attribute bytes each figure pass and hide writes, original and build, at every event; still a figure colour 0; original 0 (no figure routine writes an attribute). Beta 2 adds: every attribute cell under a figure or item after each pass equals the original's (the scenery's own cell): no coloured square is left behind an item.
- Default 2: met: no hook touches the scenery, HUD or text writers (room build 0x99A4, tile put-back 0x9D48, HUD 0x9EBD / 0x9EE3, front end 0xC37F); the only patched stores are the figure and item plotter stores (sites table), and the verify compares the ULA screen outside the figures pixel by pixel with the original over the whole recording.
- Default 3: met: sprites are numbered in the draw order (slot 0 first, slots 1-4, then the three items), NextReg 0x15 = 1 puts the higher number in front, and the verify builds the composite from the sprites in that order against the original's screen (10575280 sprite pixels, no mismatch).
- Default 4: met: beta 2 gives every figure and item type its one colour from the tables above; the verify checks each sprite's colour at every pass and fails when a type changes colour between moments (negative control: colours that change are caught). Beta 1 had the colour follow the scenery: refused by the owner on a real Next (Hardware, below).
- Hook diff (advisory) ghosts and left overs: the tester re-syncs the back buffer 0xE000-0xEFFF, which the redirected plotter stores leave without figures by design, so the original's figure ink reaches the build's screen under the sprites. Not in the build: the whole-recording verify (no re-sync) has no such mismatch.
- Look moment 1: frame 507 (build 510): the same room, the rock wall and the cactus as the original; the explorer in mid jump at the same place and pose, one dark white body with thin black lines, no colour of the sand in him but one open pixel between arm and body; no coloured square round him, nothing left behind, HUD unchanged.
- Look moment 2: frame 807 (build 811): the same room; the explorer higher in his jump, the same dark white, a thin black outline, clear of the sand; nothing left behind.
- Look moment 3: frame 1107 (build 1112): the same room; the explorer standing by the rock wall, the same dark white, the sand showing between his feet; nothing left behind.
- Look moment 4: frame 1407 (build 1414): the same room; the explorer in mid jump, the same dark white as at the other three moments; scenery and HUD as the original.
- Blitter evaluation: CPU: e_commit runs once a figure pass (0.35 calls a frame over 51148 frames, worst 1), 1611 T a call over the original (hook time at 28 MHz), block moves a call: a pattern upload of 512 bytes (OTIR to 0x5B, 4 runs of 128) only on a cache miss (0 misses on show, a burst at a room change: worst frame 32538 T extra), 5 attribute bytes a sprite (at most 32 sprites, 160 bytes); the dirty-box copier 0x9BEB runs unchanged (boxes of 4 x 24 bytes by LDI/LDD). Under 1 KB a frame in blocks of 128 or less: below the crossover (lesson.blitter-tiny-copies-cpu).

## Hardware
- 2026-12-22, owner, real Next, beta 1 build (cell-sampled colours, game surround in black): "Terramex Sprites has the same issue of character changing colours. Also for this one, (and every other game) - all the other items shouldn't have attribute squares ....The colour can be contained within their outlines." (shown_on hardware). Fixed in beta 2 (Default 1, 4, See-through).
- Items on attribute squares, measured (17787 passes): items were sprites in beta 1 too, the item plotter writes no attribute and every cell under an item holds its tile's colour: 0 squares of their own. Inferred: the squares seen were sprites in the ink of the cell under them.

- The character choice (0xC134-0xC172) copies one of five sets of graphics 0-63 (bank 4 at 0, 0x1200, 0x2400; bank 3 at 0, 0x1200) over the graphic table at 0x6000. Beta 1 keyed its pattern cache by the graphic number, so a second game with another character could show images of the first until they were replaced (read from the code; the recording plays one character). The leave-play hook empties the cache; the verify runs it on every collected state and catches a build that keeps the images.
- Paint (docs/COLOURS.md): `python -m nexclash.terramex sheet BUILD.nex STEM` writes the painting sheet (five characters, creatures, items); a painted graphic gets a ready 26 x 26 image in banks 13-15 that the hooks send in place of the one they build (144 graphics at most). Checked on made-up paint, 30 cases (five characters, plain and mirrored). No .nex has been painted by a person yet.

## Open
Toolkit: the A0 survey crashes on 128K recordings in survey.tile_layer_maps (slice of the paging Memory); fix belongs in a toolkit PR.

## Lessons
- [kb lesson.pace-inputs-dry-run-first] failed: the emulator pace meter's Pace start stopped on the character choice screen (0 passes in 60000 JNext frames); the simulator dry run had passed only because its default held keys press FIRE; worked: FIRE in the Pace start and a Pace keys line, proven by an uncounted JNext probe (251 passes in 900 frames); earlier sign: a start screen the start keys never leave without the held keys.
- [deferred Open: reconsider when the 128K survey slice fix lands in a toolkit PR] failed: the A0 survey crashed in survey.tile_layer_maps on this 128K recording (slice of the paging Memory); a slice-capable Memory outside the checkout passed.
- [local: the shared card lesson.7ffd-write-maps-rom-over-slot-1 already says it, six games] worked: B1 put the hooks' state page at MMU slot 5 instead of slot 0 after a replay showed the music interrupt never touches slots 3 and 5, so hooks run with interrupts on and no interrupt is lost; earlier sign: an IM 2 routine with OUT (0x7FFD) every frame.
- [local: item erase slots in Terramex] failed: the first composite check failed at frames 347 and 1284: an item slot holding 254 makes the original put tiles back over a figure for one frame; worked: count those boxes apart (4 passes in 3000 frames); cost one verify run.
- [local: Terramex figures take their cell's ink] failed: a colour table from the recording looked wrong beside the original at every look moment, so beta 1 sampled the cell under the figure; the owner turned that down on a real Next (visible-colour-per-figure-type, below).
- [deferred Open: reconsider when the bulk B2 brief sets the emulator variables] failed: the first B2 check ran without NEXCLASH_JNEXT / NEXCLASH_JNEXT_CARD: emulator pace "not measured" (attempt 1 of 2 spent); worked: set both for the check.
- [deferred Open: reconsider when the auto line names keep_printer_buffer in its boot MISMATCH] process: a 128K game whose data starts in the printer buffer (figure table 0x5B04) fails the boot check with "RAM at the game start differs" until the Patch sets keep_printer_buffer; the auto line names it only in the ROM paths warning.
- [kb lesson.visible-colour-per-figure-type: one fixed colour a type, never sampled at run time] failed then worked: beta 1 took each sprite's colour from the cell under it, so on a real Next the explorer changed colour as he moved (turned down, 2026-12-22); beta 2 sets one colour a type once and the verify checks it at every pass.
- [kb lesson.outline-only-where-no-contrast: single-colour sprites outlined by default, 1-pixel up / down / left / right] worked: single-colour sprites get an outline by default, built from the body bits in a 32 x 32 image 1 pixel in from the box; the verify compares the sprite layer with that model, and builds with diagonal or 2-pixel outlines are caught.
- [kb lesson.room-drawer-takes-figures-row-by-row: the figures stand until the drawer reaches their row] failed: Default 5 hid every sprite at the room set-up, and the verify asked for exactly that; seen on an emulator, one paused frame at a time. Warning sign: a hide hook where the game has drawn nothing yet.

## Friction
- reuse: [none: intake only]
- retries: [none: the survey crash was not counted as an attempt]
- environment: [local: 128K survey crash worked around outside the checkout] a preload that gives SkoolKit's paging Memory a slice path, no toolkit file changed.
- hand-rolled: [none: intake only]
- scratch: [local: B1 position, interrupt and verify probes kept out of the repo] B1 measured the figure range and the interrupt's slots with two replay probes and drove the verify from a scratch script.
- retries: [deferred Open: reconsider when sitetable reads banks from any 64K view] B1: a 128K site at 0xC000+ needs its bank, and the engine's own 64K view had none: the banked check read nothing until the view carried banks 5, 2 and 0.
- retries: [kb lesson.pace-inputs-dry-run-first] B2 lost two attempts: 1 environment (no emulator variables), 2 toolkit-gap (the dry run passed start keys that rely on its default held keys).

## Technique use
- [none: no card or probe used this stage]
- patch.scratch-redirect: used: applied in B1 (plotter stores to loads, commit hook after the copier); verify IDENTICAL over 3000 frames.

## Lesson use
- [none: no shared lesson read at intake]
- lesson.7ffd-write-maps-rom-over-slot-1: used: read at B1, applied (state page at slot 5, interrupts on).

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage B2 (B2 passed after unpark: the pace start now picks the character (FIRE); emulator pace 0.9927 (speed revisit); look a-g pass; hook diff ghosts explained as the tester's back-buffer re-sync): 2 retries (environment, toolkit-gap).
- 2026-12-22 stage B2 redo (owner hardware test: one fixed colour a figure type, explorer dark white; 1-pixel up / down / left / right outline; no attribute squares).
- 2026-12-22 stage B2 (beta 2 after the owner's hardware test: one fixed colour a figure type, 1-pixel outline with its option, paintable, images forgotten on leaving play; emulator pace 0.988; look a-h pass): survey skipped: redo of a fix, no new survey.
- 2026-12-23 stage B2 (beta 3: the figures stay until the game draws over them; first counted check passed; emulator pace 0.993; look a-h pass): survey skipped: redo of a fix, no new survey.
