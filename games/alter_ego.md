# Alter Ego (128K, puzzle platformer: a walker and his mirrored alter ego)

Techniques: `patch.figure-glide`, `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: B2 (full verifier) passed 2026-12-23, beta; next a board test and the owner's look, then B3. Inputs: alter_ego.z80 sha256 06e1ecce7778, alter_ego.rzx sha256 024e53c6ff91 (38392 frames, every room), 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next`; engine nexclash/alter_ego.py, hooks asm/alter_ego_hooks.asm.

## New features
- New feature: Smooth walking, one pixel a frame
- New feature: Joystick, Sinclair 1 (option)

## Snapshot and start (0b)
128K; PC 65535 (0xFFFF); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: alter_ego.nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (3 bytes the game reads there, first 0x5B66); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 143/146 chunks of Alter Ego (2011)(RetroSouls)(RU)(en).tzx in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (player, alter ego, skulls, items, stars; preview.png). Clash: SLIGHT, 0.5% of 15001 frames; see-through: the survey reads yes (figures OR'd into the buffer, scenery ink inside them).
GATE: OK - every CALL site to the top plot routines in code that ran was reached. COVERAGE: 11705 bytes executed, 313 statically reached instructions never ran; 0x91D2 and 0x91D6 (CALL 0x9192) never ran. Recording 38392 frames; only the first 15000 surveyed.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: game frame routine 0xA2E6: HALT, CALL 0xA30D (buffer to screen), erase old positions (0x9A08, 0x9A0F, 0x9A33, 0x9C1B), HALT, then draw into the buffer (0x9A7B, 0x9AEB, 0x9C36, 0x9CB9, 0x9BD6, 0x9BA3, 0x9AAD); two frame waits a pass, so 25 passes a second when a pass fits.
- observed: 0xA30D is the only large screen writer: DI, SP = 0xEA60 (the buffer), POP and store to fixed screen addresses (view x 16-239, y 64-175, 28 bytes a row); its instructions are self-modified (writers at 0xA074-0xA07E). The survey's plot groups 0x9117 / 0x9192 draw the bottom text line and the XOR stars outside the view.
- observed (read from the code, not traced): erase 0x99C7 / 0x99A9 at positions 0xEA42, 0xEA48 and two tables of 5 records (6 bytes each) at 0xCBDC and 0xCBFA; draw 0x9BD6 (table 0xCBDC, graphics 0xC3DC / 0xC7DC, through 0xA0DD), 0x9BA3 (table 0xCBFA, graphic 0xC33C, through 0x9B44); 0x9AEB (16 records at 0xCE94); stars 0x9A7B / 0x9AAD (30 records at 0xCC78); single figures 0x9C36 (position 0xEA5C, 16 rows OR, graphic 0xC3AC, stride 28) and 0x9CB9 (state 0xEA5E / 0xEA40).
- observed: interrupts are IM 1 for 14890 accepts and IM 2 (vector 0xFEFF, handler 0xD34E, uses EXX) for 110; the IM 1 path writes 7FFD at ROM addresses 0x3888-0x3896; no game bank was paged (0x7FFD = 0x10, bank 0).
- observed: start keys, tested in the simulator from the file: SPACE twice reaches the first room ('Hit fire to start'); P walks right; a later SPACE changed which of the two walkers is solid (swap).
- inferred: the player and the alter ego are the two single composers 0x9C36 and 0x9CB9 (which is which not proved); the 5-record tables are skulls and collectables.
- unknown: which table holds which creature; keys other than SPACE and P not tested (title says Sinclair or keyboard); rooms past frame 15000 not surveyed. 0x5B00-0x5BFF: 3 bytes read (keep_printer_buffer); plain build tail at 0x5CC0.
- observed (A1): 0x9CB9 is the player (solid walker, place 0xEA5A), 0x9C36 the alter ego (drawn line only, mirrored place, blinking by 0xEA5D); table 0xCBDC = big skulls moving sideways, 0xCBFA = small skulls moving up and down (places read over the whole recording at B1; A1 had the two the other way round), 0xCE94 = items.
- observed (A1): keys 6, 7, 8, 9, 0 (row 0xEFFE), O and P (0xDFFE), Q or W row (0xFBFE), A (0xFDFE), SPACE, 0 or M (0x7FFE) to swap; SPACE with M (0x9268, 0x926C) gives the room up.

## Patch plan (STANDARD 4-5)
- Routine 0xA30D: screen copier. Evidence: 0xA316 LD (0x4802),HL
- Routine 0xA160: figure plotter. Evidence: 0xA1B8 LD (HL),A
- Routine 0xA0DD: figure plotter. Evidence: 0xA140 LD (HL),A
- Routine 0x9C36: figure plotter. Evidence: 0x9C7E LD (HL),A
- Routine 0x9B44: figure plotter. Evidence: 0x9B7C LD (HL),A
- Routine 0x9AEB: figure plotter. Evidence: 0x9B1C LD (HL),A
- Routine 0x9A7B: erase. Evidence: 0x9A9A LD (HL),A
- Routine 0x99C7: erase. Evidence: 0x99E1 LD (HL),A
- Routine 0x9AAD: pixel plotter. Evidence: 0x9AE0 LD (HL),A
- Routine notes (the view's top left is screen x 16, y 64; buffer 0xEA60, 28 bytes a line, clean copy of the room at 0xDDEE):
  - Frame routine 0xA2E6: HALT, copy 0xA30D (40,843 T, interrupts off), erase the old places, HALT, erase the stars, then items 0x9AEB, alter ego 0x9C36, player 0x9CB9, big skulls 0x9BD6, small skulls 0x9BA3, stars 0x9AAD, RET. What is drawn in one pass is copied in the next.
  - Player: 0xEA5A = x, 0xEA5B = y, 8 x 16. The picture number counts only while 0xEA5E is not 0 (0xA186), else the first picture. Graphic by 0xEA5F, or by 0xEA41 when that is neither 1 to 4: 1 = 0xC2BC, 2 = 0xC1FC, 3 and 4 = 0xC27C (ladder), else 0xC2BC / 0xC1FC; four pictures of 16 bytes, number at 0xEA5C.
  - Alter ego: 0xEA51 = 0: x = 224 - player's x, same y; 1: same x, y = 96 - player's y; picture 0xC3AC, one only, cut to 8-pixel columns (0x9C63). It is drawn when 0xEA5D is not 1, so it blinks every other pass: the author's ghost effect.
  - Big skulls: 5 records of 6 bytes at 0xCBDC [y][x][old address][kind 1 or 2][255 = none], 16 x 16 with 11 lines used, graphics 0xC3DC and 0xC7DC (tables 0xC3BC, 0xC3CC by x bits 0-2; four pictures of 32 bytes, left column first). They move sideways by 1 pixel a pass on a fixed line (212 places x, 10 lines y in the recording).
  - Small skulls: 5 records at 0xCBFA, 8 x 8, graphic 0xC33C, four pictures, records [y][x] as above; 2 pixels a pass up or down in a fixed 8-pixel column (every x in the recording is a multiple of 8, so the column cut at 0x9B5C loses nothing).
  - Items: 16 records of 8 bytes at 0xCE94 [y][x][buffer address][attribute address][255 = taken][kind 0 or 1], 8 x 8, graphics 0xC2FC and 0xC31C, four pictures, drawn 8 lines below the record's y (the builder counts the row from 1, 0x9DDE). The room builder sets the item's cell to 67 (kind 0, 0x9DDB) or 7 (kind 1, 0x9E45), and 0x9400 puts 71 back when it is taken.
- Checked: over the whole recording (38,392 frames, all rooms to the end card, every second frame sampled) at most 25 figures and items at once. Over frames 1-9,000: a pass is 2 frames at 4,146 of 4,153 passes, the others are room changes; buffer readers are the plotters' own read-modify-writes and two clears (0x9D4C, 0xBBD3), so no logic reads figure pixels; no game code reads attributes in play.
- Design: every figure and item is a sprite from the game's own variables, no log needed. The figures' graphics in the file are blanked, so the game's plotters run at their full time and draw nothing (OR of zero; the items' plain store writes zero on empty cells). Patterns are made once from the graphics taken from the file when the build is made: 40 pictures or fewer, no cache. A hook at the end of the draw list copies the variables to a waiting table; the hook at the copier's CALL shows them, so sprites and scenery change in the same frame as in the original.
- Smooth steps: the player, his alter ego and the small skulls move 2 pixels every 2 frames. The waiting table is shown half way at 0xA2E7 and at its place at 0xA2F7, which gives 1 pixel a frame; a step over 8 pixels (a new room) is not divided, a swap's 8-pixel steps are shown as two of 4. The big skulls move 1 pixel a pass and cannot be divided. The alter ego gets its true x (the original cuts it to 8-pixel columns). Display only; game places and collisions stay.
- Hooks (built): 0xA309 (`CD AD 9A`: take the variables, then the stars), 0xA2E7 (`CD 0D A3`: show, then the copy), 0xA2F7 (`CD 7B 9A`: second half of the step), 0xBBD6 (`CD 0D A3`: sprites off, then the copy of the emptied buffer; the end card at 0x91B5 and the title at 0x9091 both come after it, so they need no hook), 0x9226 (`CD 41 9D`: the waiting places emptied before a room is built, also after a lost life, which does not pass 0xBBC2).
- Blanked graphics: 0xC1FC-0xC23B, 0xC27C-0xC2FB, 0xC2FC-0xC35B, 0xC3AC-0xC3BB, 0xC3DC-0xCBDB. The panel draws its icons from two of them (0x931E LD DE,0xC1FC and 0x9352 LD DE,0xC3AC, through 0x938B): both operands are pointed at a copy of the two pictures in free memory. 0xC35C-0xC3AB are the panel's figures and 0xC23C-0xC27B a set nothing refers to: both stay.
- Blitter evaluation: CPU: 0 pattern bytes in play; 140 sprite attribute bytes at the copy and 60 at the second frame, by OTIR at 28 MHz, far below the crossover. In 3.5 MHz T a call: e_show 664, e_full 312, e_take 2,321 (each once a pass, 0.34-0.5 a frame), hide_sprites 2,845 and e_clear 4,224 only at a room change; worst frame 2,985 T of 70,908, a pass 3,297 of 141,816. The screen copy is the game's own and stays inside its frame.
- Pace: two HALTs a pass; the work of a pass is unchanged in time because the plotters still run, the hooks add at most 25 sprites x 5 bytes twice a pass at 28 MHz (planned under 1,500 T of 3.5 MHz time; built 3,297 T a pass). Tightest place: copy to the second HALT, 40,843 + 24,884 T of 70,908 at most, so about 5,000 T free there and more in the second frame. Target 1.00, minimum 0.96.
- Memory: IM 1 with the ROM handler and, in 110 of 15,000 accepts, IM 2 (vector 0xFEFF, handler 0xD34E with EXX); the handler writes 7FFD (ROM code 0x3888), which maps slots 0, 1, 6 and 7 anew: hook page only in slot 3 (0x6000-0x7FFF), never used by the handler; hooks run with interrupts off or keep to that slot. Built without a page: hooks 0x5CD0-0x5ED3 (516 bytes, the two icon copies in them), start-up tail and then the hooks' tables 0x5F38-0x5FFF. 0x5CB6-0x5CCA stays: the ROM's channel table, which 0x0DAF (called at 0x9094, 0x91B5, 0x91F8, 0xA2E2) reads. Not behind the buffer: 0xF6BF there changes late in the recording (frame 30,250). The survey's untouched 0x7822-0x908A is not free: it is the data of the later rooms (room n at 0x645A + n x 0x1A6, 25 rooms, to 0x8F35), printer buffer kept (0x5B66 read). Stack near 0xFF3C; the copier uses SP as a data pointer with interrupts off, no hook inside it.
- R: not kept by the hooks. No LD A,R (ED 5F) is anywhere in the game's memory and the ROM routines it calls read none, so nothing can see it. The strict two-run divergence check refuses 128K snapshots; the replay of the emptied game and the hook-by-hook compare stand in for it.
- Hook callers over the whole recording: the frame routine has 6 callers and runs 18,516 times; its three sites run exactly as often; 0xBBD6 29 times, 0x9226 25 times.
- Whole recording (18,516 passes, 38,392 frames, every room): memory of the two games the same at every pass, 25 figures at most, 353,725 figure cells and no figure pixel left on the build's own screen. Two places where the original shows more than the build: a taken item's picture stays a few passes until the walker's erase goes over it (the sprite goes at once), and a big skull at the right edge of the view comes out as 3 pixels at the left edge, one line down (the buffer has no edge; the sprite is cut at the view).
- Look moment 1: same room and scene; the walker falls at the right edge, one pixel higher (half step), solid dark white with black eyes; the skull keeps its white in front of the plant that shows through it in the original; three magenta items whole; nothing left behind.
- Look moment 2: same room; the skull crosses an item: in the original it turns magenta there, in the build it stays white and hides the item behind it, whose corner shows beside it; the walker solid at the right edge.
- Look moment 3: same room, last life; walker, skull and three items at the same places on both sides, solid, in their own colours; panel icons, stars, room name and water unchanged.
- Look moment 4: same room, the walker 4 pixels right of the original's place at the top of the ladder: one swap fewer on the panel, so this fits the half step of a swap's 8-pixel move (not proved for this very frame); he stays dark white where the ladder turns the original's yellow; skull and items as the original.
- Look, more than the four moments: they show no alter ego and no small skull. Seen instead in composed pictures of four other rooms of the recording: the alter ego a cyan line with a black inside, small skulls green, both kinds of item (magenta, dark white), all on the original's places.
- 0x9B44 (small skulls) did not run in the 15,000 surveyed frames; it does later in the recording, and the whole-recording replay above covers it.
- Free memory, proved: 0x5CD0-0x5FFF, 816 of 816 bytes neither read nor written over the whole recording from the snapshot's own start (scan, 38,393 frames); 0x5CB6-0x5CBF is read and written by the ROM (0x0DA0, 0x0DCF, 0x1620).
- Chosen: patch.figure-glide (design.figures_in_front true: every figure is drawn over the room, 0xA2FA to 0xA306 after the room's clean copy); patch.display-atomic-switch (hook.updates_visible_image true: one screen, all sprites replaced in one burst at 0xA2E7). Rejected: optimise.pattern-cache (40 pictures at most, all fit in the 128 patterns at once); patch.attribute-shadow (no figure writes an attribute in play); patch.scratch-redirect (blanked graphics keep the time and need no second buffer).
- Blitter evaluation: not used because no pattern is uploaded in play and the screen copy is the game's own unrolled stack copy, already inside its frame.
- See-through effect: yes: the figures (0xA1B8, 0xA140, 0x9C7E, 0x9B7C) are ORed into the scenery and take its inks. kept as an NXC option (`Original see-through`, off on every menu); the default build stays solid
- Player colour: game ink 7, bright 1: the walker takes the ink of the cells he is in; in the empty space of the rooms that is bright white (seen in rooms all through the recording), on a ladder the ladder's colour. One fixed colour, bright white
- Player figure: frame 6600, 176,85-182,95: the solid walker; his place is 0xEA5A / 0xEA5B (164, 16 there), which the direction keys change
- Figure outline: shape: no mask exists (0xA1B7 OR (HL)); 1 pixel is added outside each figure's body, up, down, left and right neighbours only, one fixed colour, black
- Colours: player and alter ego bright white, as the original (they differ by shape); big skulls bright white; small skulls bright green; items keep the two colours the game itself gives them, bright magenta (kind 0) and dark white (kind 1). One table by figure type, for painting. All are colours the game shows in its rooms.
- Figure colours: game: items: 0x9DDB LD (HL),67 for kind 0 and 0x9E45 LD (HL),7 for kind 1
- Figure mask: EGO frame 0 2,6-5,12 body: the game draws the alter ego as a closed line (0xC3AC); its inside is his body, black, as the plan's Body and holes line says
- Body and holes: eyes and the inside of the alter ego's drawn line are closed in and count as body (black, solid); the gap between the legs is open and shows the room.
- Items: the 16 items become sprites, so a skull or a walker crossing one no longer turns magenta; the item's cell holds no other pixels than a passing star.
- Paint: `RECOLOUR`, `COLOURS`, `colour_identity` (figure type), `paint_figures`: 33 pictures, room for the outline round every one; ink, inside, outline = entries 1 to 3, 4 to 15 (12) free; `scenery_map` from the first build: rooms are 28 x 14 cells of tile numbers from 0x645A, 0x1A6 bytes a room, colours by tile at 0xC1C0.
- NXC options: `Original see-through` (the game's own drawing, the plain build); `No figure outlines` (pattern data alone, made by figpaint); `Original steps` (no smooth steps); joystick as below. `Steady alter ego` (no blinking) was planned and is left out: a patch holds at most 4 options. No `Player in game colour`: the game has none, the walker takes the ink of the cells he is in.
- Joystick: sinclair1: the game reads row 0xEFFE (0x941E): 6 left, 7 right, 8 down, 9 up, 0 swaps; it has no Kempston read
- Default 1: player, alter ego, both kinds of skull and all items become sprites, solid inside their shape.
- Default 2: room, stars, panel, room name, title and end card stay on the ULA.
- Default 3: the game's order: items, alter ego, player, big skulls, small skulls, later in front.
- Default 4: one fixed colour per figure type from the hooks' table, player bright white; items the two colours the game sets by kind.
- Default 5: sprites off on the title, at room changes and on the end card; the game has no pause window.
- Default 1: met: no plotter is patched; each runs on emptied graphics and its figures come from the game's tables. All five (0x9AEB, 0x9C36, 0xA160, 0xA0DD, 0x9B44) are named in the sites table; the replay finds no figure pixel left on the build's screen and every one in the sprite layer.
- Default 2: met: the replay finds the memory of the two games the same at every pass outside the buffer and the view, and no pixel in the build's own view that the original's screen does not show (look() in nexclash/alter_ego.py).
- Default 5: met: hide_sprites (0xBBD6) turns every sprite off after each room and before the title and the end card; the game has no pause or message window. The control without it is caught.
- Default 3: met: sprites 0-15 items, 16 alter ego, 17 player, 18-22 big skulls, 23-27 small skulls, a higher number in front; the negative control with the order reversed is caught.
- Default 4: met: INKS in nexclash/alter_ego.py, one entry a figure type, never read from the screen: player 0xFF, alter ego 0xFF, big skulls 0xFF, small skulls 0x1C, items 0xE7 and 0xB6; checked against the shown palette at every pass.
- Design asks: effects, see-through, outlines, items
- Effects: the alter ego's blinking and the swap's border sound stay as in the original.
- Not covered: nothing seen in the recording is left out; it plays every room to the end card.
- Pace start: SPACE then SPACE
- Pace keys: P
- Pace pass: 0xA2E7
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); h not judged: the gaps of 1 of 4 figure(s), never told from the scenery in the sprite's place and pose (first frame 345 (build frame 344) at (231, 146)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: other data behind the patterns in one bank] failed: the figure check took the copy of the game's graphics for patterns of no figure; the declaration now says how many patterns there are.
- [local: dark white taken for the walker without looking at the empty-cell colour] failed: the original shows him bright white. Read the colour of the cells the figure is mostly in.
- [local: this game keeps every figure in plain tables, one title only] worked: the pictures, places and counts of all rooms came from sampling those tables through the whole recording with the fast (C) simulator in seconds; the traced census was needed only for buffer readers and pass times.
- [local: panel icons of this game only] worked: checking who else refers to a figure graphic before blanking it (`refs`) showed the panel drawing two of them, which blanking alone would have erased.

- [kb lesson.record-axes-from-the-plotter-and-ranges] failed: A1 wrote the figure records as [x][y] from the table alone; they are [y][x] (0x9BB7 loads B, the row, from +0), so the design had the two kinds of skull moving the wrong way, and missed that items are drawn 8 lines below their y (0x9DDE) and that the picture number counts only while 0xEA5E is not 0 (0xA186). Cost: three wrong pictures in the first replay, one hour. Earlier sign: the ranges over the recording (one axis only multiples of 8).
- [local: one hook offset of this game] failed: the tall figures' pattern offset had the wrong sign (rows cut off above a figure are added to the sprite's y, not taken from it): every tall figure 6 lines high; the replay's model caught it at once.
- [kb lesson.empty-the-graphics-replay-the-recording] worked: a build that only empties graphics adds no instruction, so the recording's input still fits: the whole recording plays on the emptied game, and its memory must equal the original's at every pass. That proves in one run that nothing reads figure pixels, better than a census of readers.
- [local: menu options of this game's patch] process: a patch holds 4 menu options at most; the design planned 5 and one was dropped after the build.
- [none: smooth walking and the joystick are only named here for the player] process: the notes gained a list of new features.

## Friction
- reuse: [none: nothing to reuse from a survey of an unknown engine]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no environment workaround was needed]
- hand-rolled: [none: a scratch key-schedule screen render outside the checkout]
- scratch: [none: scratch scripts stayed outside the checkout and are dropped]

## Technique use
- patch.figure-glide: used (2 pixels every 2 frames becomes 1 a frame; a half step computed once a pass, no interrupt hook needed)
- patch.display-atomic-switch: used (one burst at 0xA2E7)
- patch.restore-speed: used (the speed macros as they are, checked at all four clocks)

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.back-buffer-displayed-frame: used, places are taken at the draw and shown at the next copy
- lesson.nop-stores-keep-timing: used in another form, blanked graphics keep the plotters' time
- lesson.figure-colour-cells-read-back-as-map: used, no code reads attributes or figure pixels in play

## Stage log
- 2026-12-26: outline and colours are paint: parts declared, the outline option made from the patterns; default build as before.
- 2026-12-23 stage B2 (whole recording replayed on the emptied game, look, record; first counted check passed).
- 2026-12-22 stage B1 (hooks from 0x5CD0, 33 pictures made at build time, half step).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (plotters, tables, timing, buffer readers and the whole recording's counts read; nothing built).
- 2026-12-26 1.1: the walker and the alter ego bright white.
