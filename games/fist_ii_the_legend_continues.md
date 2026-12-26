# Fist II (128K, scrolling martial-arts fighting and exploration game)

Techniques: `patch.scratch-redirect`, `patch.display-atomic-switch`, `optimise.pattern-cache`

## Next session
Stage: B2 passed on 2026-12-24 (beta); B3 is open. Inputs: fist_ii_the_legend_continues.z80 sha256 626d19803f5e, fist_ii_the_legend_continues.rzx sha256 e60ac5b0524d. Start with: `python tools/runner.py -d FOLDER next` (stage B3).

## Snapshot and start (0b)
128K; PC 62305 (0xF361); IM 1, DI, I = 0x00; up to 0 bytes below the interrupted SP; border 0. Plain: fist_ii_the_legend_continues.nex: tail at 0x5F16, put back before the game starts (restore_tail): the survey called these 128 bytes unused, but it had seen 15,001 frames; they are the opponents' moves, first run at frame 23,980; 0x5B00-0x5BFF kept (193 bytes the game reads there, first 0x5B00); simulated boot: the engine's own 128K boot check (boot_check).
- Recording proof: 153/161 chunks of Fist II - The Legend Continues (1986)(Melbourne House).z80 in the recording's start RAM (95%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png: the player fighter, enemy fighters and a panther over scrolling scenery). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls.

- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xC297 is the screen blit of the view: it sets SP from 0xC4F5, calls 0xC33C, 0xC378 (8 lines, stack copy with POP, 3084480 block-copy bytes), 0xC32A (attributes); no CALL or JP names 0xC297 (reached by a table or jump).
- observed: Interrupts mostly off (1091 accepted in 15001 frames): IM 2, I=0xFC, handler at 0xFFFF; not paced by the interrupt. LD A,R at 0x6BA8 and 0x6BCB (random).
- observed: 128K machine; no 7FFD bank switch during play (bank 5 shown).
- observed: Start keys: title, ENTER; menu PLAYER OPTIONS / PLAY, CAPS+6 (down), then ENTER starts play (ENTER at frame 60, CAPS+6 at 350, ENTER at 450; 12 frames each, shorter or earlier presses did not move the menu).
- observed (whole recording, 96,570 frames): every moving picture is drawn by ONE call, 0xB779 CALL 0xBC18: 51,188 pictures, 74,998 parts, one return address each. No other routine
  draws a figure. Objects: pointers at 0x7802 (0xFFFF ends), 23 bytes each: +0 flags (bit 0 mirrored, bit 7 upside down; bits 5 and 6, double size, never set), +1 picture (0 none),
  +2 X in 2-pixel units (84 = the view's left edge), +4 Y in lines (104 = the view's top line, screen line 24), +6 box now, +14 box before, +22 layer 0-2.
- observed: objects 0 / 1 the player's body and head, 2 / 3 the opponent's, 4 / 5 ground shadows, 6 / 7 the hit star (picture 109), 8 picture 120, 9-11 panthers and throwing stars
  (0xFFB8 on). Bodies share pictures 1-72 between player and opponents; heads 73-78 the hero, 79-84, 85-90, 91-96, 97-102 four opponent kinds; the LAST opponent has the
  hero's own heads. So a figure's colour goes by its object and kind (0xACE5), never by the picture.
- observed: picture table 0xC6AE (120 words, offsets from 0xC79E; a word 0 repeats picture 1): 95 pictures. All drawn with the game's own code over an empty and over a full buffer: each
  row is solid from its first to its last ink pixel, and one paper pixel more at each end inside the same screen bytes (mask tables 0xFD00, 0xFE00), black lines with paper inside, and nearly every figure has its own rim of one paper pixel.
- observed: figures are drawn after the scenery, by layer, into the buffer 0xF117, then the rectangle is copied. They write no attribute: a figure takes the paper of the cells it
  stands on, so his skin turns yellow, green, cyan in squares. Cells whose ink and paper are one colour hide him: blue pillars and black walls in the caves, white in the house
  (over 10,000 cells under figures in the recording). That is the game's depth and must stay.
- observed: nothing reads the figures' pixels. 20,000 frames replayed with every picture drawn into ROM (nowhere): no desync, R the same at all 39 points; only the
  buffer, the screen, dead stack and the drawer's own address word 0xB520 differ.
- observed: the main loop passes 0x69F4 once an update: 16,590 in the recording, 8.6 a second. A scroll step waits for one interrupt (0xC2C1 / 0xC573, HALT written there by 0xA5D7).
- observed: keys (default keyboard): Q W E A D Z X C move and strike; ENTER pauses (0x6624: waits for ENTER up, down, up; nothing is drawn, no clock runs); G and H together start again (0x6641)

## Patch plan (STANDARD 4-5)
- Routine 0xB235: figure plotter. Evidence: 0xB4AB LD (DE),A
- Routine 0xB8FD: back buffer writer. Evidence: 0xB95C LD (HL),A
- Routine 0xBE4F: screen copier. Evidence: 0xBF2B LDIR
- Routine 0xBDEF: screen copier. Evidence: 0xBDFE LDI
- Routine 0xC378: scroller. Evidence: 0xC397 PUSH AF
- Routine 0xC33C: character printer. Evidence: 0xC36B LD (HL),A
- Routine 0xB130: attribute writer. Evidence: 0xB179 LD (DE),A
- Routine 0xA534: erase. Evidence: 0xA53F LDIR
- What they do: 0xB8FD the scenery under a rectangle, from tile codes at 0xA90C; 0xBE4F one rectangle; 0xBDEF the lower view, 80 lines, after a scroll step; 0xC378 left, 8 lines a call; 0xC5F0 the same to the right; 0xC33C a new column of scenery cells; 0xB130 the whole view, column by column; 0xA534 all colours of the view to black: game over (0x69B8), the end of the quest (0x6C3D); an ordinary lost life does not come here.
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0xBF2B LDIR copies 0xF117 to the screen; plot.call_target_redirectable true: 0xB779 CALL 0xBC18 is the only call;
  screen.gameplay_reads_figure_pixels false: the replay above; mem.hook_page_slot_free true: pages are mapped only inside the hooks, over the ROM area and at 0x6000, with interrupts off, and given back).
- Chosen: optimise.pattern-cache (sprite.working_set_fits true: at most 12 patterns a body, measured: at most 27 sprites at once).
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: the sprites change at 0xB6AE, with the game's own copy).
- Rejected: patch.attribute-shadow (the figures write no attribute). Rejected: patch.xor-shadow (the plotter masks, 0xB490 OR (HL)). Rejected: patch.figure-glide (later, see Smooth redesign).
- Design asks: effects
- The two effects: the hit star (picture 109) and the throwing star (111) go through the same call; they become sprites of the same shape, at the same place, for the same time. 0xA534 ran once in the recording (frame 95910, the end of the quest).
- See-through effect: no: every row is drawn solid from its first to its last ink pixel (0xFD00, 0xFE00 masks); nothing shows through a figure.
- Player colour: dark white
- Player figure: frame 8071, 107,118-132,169: object 0 with head 73-78, the one the recorded keys move; he runs in place while the view scrolls; plain yellow ground behind him.
- Figure outline: shape: made anew from the drawing, 1 pixel, 4 neighbours, one colour for all fighters (the pictures' own rim is broken and has corners). Colour: the main one of the
  background where the player stands (owner, 2026-12-26: "for fist 2, the outline should be the primary colour of the background"): outside yellow, cliffs bright cyan; caves green, bright red or bright magenta where repainted;
  house yellow or bright white; dark white only in the black halls. From a table by place and map column made with the build from the game's maps (`grounds()`,
  the repaint list 0xA693), never from a cell; routine `ground`. Near a border (2 columns) it stays. Whole recording: the same as the main colour round him on the original's screen in 98.0 % of
  90,651 frames; 30 changes inside a place, the closest 112 frames apart, always with a sprite list below the view (199 frames in a row on JNext: one colour in each).
- Painting: every sprite holds 1 pixel round the drawing; palette entries 1 the black lines, 2 inside, 3 outline (the only one written in play), 4-15 (12) free for paint in each of the eight palettes
  (1.0 never set them); tried: a fighter in three colours, his outline cyan, and none. `No figure outlines` is the same build with the outline's pixels see-through. A paint file changes patterns only.
- Figure mask: hero_head frame 73 1,5-11,12 body: face and neck, bare skin: the game's own mask draws every row solid; seen in its picture
- Figure mask: hero_head_running frame 73 0,5-9,12 body: face and neck, bare skin: the game's own mask draws every row solid; seen in its picture
- Figure mask: hero_standing_body frame 2 1,0-15,10 body: shoulders and chest, bare skin: the game's own mask draws every row solid; seen in its picture
- Figure mask: hero_standing_with_head frame 2 1,4-21,20 body: face, shoulders and chest; the wedge between head and arm stays open, bare skin: the game's own mask draws every row solid; seen in its picture
- Figure mask: hero_running_body frame 44 7,0-19,14 body: back, chest and arm, bare skin: the game's own mask draws every row solid; seen in its picture
- Figure mask: hero_running_with_head frame 44 7,5-19,25 body: face, back, chest and arm, bare skin: the game's own mask draws every row solid; seen in its picture
- Figure colours: by type: bodies 1-72 are shared, each fighter keeps his one colour for the whole game. Player dark white; opponents by kind (0xACE5): 1 bright yellow, 2 bright cyan, 3 bright red, 4 bright
  blue, the last one (the hero's heads) bright white; panthers, throwing star, hit star, picture 120 bright white. All are colours the original's screen shows. The black lines and trousers stay
  black in every figure; ground shadows, and the shadow line in the pictures of standing fighters (`_shade()`), stay black, no outline. Checked on every ground: yellow, green, cyan, black, the
  house's wood and white, and the five places whose cave green the game repaints (0xA6EB): bright red in 35, 37, 38, 43, bright magenta in the last one, 62. The only fighter of a red place is kind 1:
  that is why kind 1 is yellow and kind 3 red.
- Blitter evaluation: used: pattern uploads by sprite DMA, 128 bytes a move, only when a pose is not in the cache: 9,295 in the whole recording, 0.6 a copy, worst 20 (2,560 bytes); the attributes go through the Copper.
- Checked over the whole recording (96,570 frames), default and Clean scenery build: 42,497 figures, 14,472 copies, 4,320 scroll steps, 74 places, 1 blackout; 3206 pictures equal to the pixel, 4,394 views of the option as the sheet; 18,866 sprite lists, at most 27 sprites; no difference in registers, R, memory or speed.
- Pace: 0xB779 a figure 529 T; 0xB6AE a copy 3,798 T with its list, worst 12,379; the composer pays them back (7,950 T a rectangle); a scroll step 8,100 T early, worst 64,826 late (its HALT); in all 1.1 % ahead on the simulator (no wait states), 0.6 % ahead on JNext, game state equal at 400 of 400 updates.
- Pace meter and chance: the game draws random numbers from R, and a HALT moves R by the time waited, so two runs part after a while: the unmodified game against itself, started one frame later, at update 82, and then 6.2 % apart. Only figures with equal game state count: 0.6 % ahead (A held, 400 updates), 1.4 to 1.7 % ahead (D held, 140 updates).
- Pace in long play (an independent tester, two emulators, counted from the game's key reads over the recorded stretches): most about 3 % faster than the original, the slowest about 1 % slower.
- Pace start: 300-303:CAPS+6; 350-355:ENTER
- Pace keys: D
- Pace pass: 0x69F4
- Held key: D, so that he is in the open at the look's four moments; with A he is behind the cave's black wall at two of them, as in the original (held by the verify's hiding-cell check and a film).
- Look moment 1: build df127b52: same place; the fighter at the right edge, dark white with a light edge, cut by the view as in the original; the panther black with the same edge, its body where the original has it; the yellow ground shows between its legs.
- Look moment 2: build df127b52: same place; he runs, whole and in one colour, trousers black; the ground shows between his legs down to the shadow; no square round him, bamboo and leaves as in the original.
- Look moment 3: build df127b52: same place; same pose and colour; his foot stands in front of the leaves, as the original draws it; nothing left behind him.
- Look moment 4: build df127b52: same place; his head is in front of the bamboo stems, whose lines go on beside it; same colour as in the other moments.
- Default 1: met: all 95 pictures, every object, go through the one call 0xB779 that the build hooks.
- Default 2: met: scenery, score and text stay on the ULA, no attribute is written (visible cells unlike the original: 0). The hiding cells (ink = paper) lie over the sprites as Layer 2 priority colours, black, bright blue, white, bright yellow, in a ring of 32 columns that scrolls with the game's own copy.
- Default 3: met: the game's own order, layer 0, 1, 2, then the table's order; every sprite pixel equals the figures composed in that order (3206 pictures); the hiding cells in front.
- Default 4: met: one fixed colour a figure, chosen by object and opponent's kind (the outline by the place), never read from the screen; the model check holds each figure's palette offset too.
- Default 5: met: figures leave the screen exactly when the original's do (table and Hide lines below).
- Clean scenery: possible: a map of tile columns that scrolls by whole cells, dark lines on coloured paper; Layer 2 ring (the same ring as the hiding cells), two 8K data pages of its own bank,
  hooks 0x69D5, 0xC201, 0xC23D, 0xC2C3, 0xC575, 0xC31D, 0xC5D3, 0xB6AE. All 11 maps have a colour sheet corrected by hand; the owner has seen it running: "ok, i had concerns - new one looks great"
  (2026-12-23). Off by default; the default loads none of its data.
- Kept for a later, smoother build (released as it is now): 1. the next line; 2. the scroll: whole cells, one step about every 8 frames, 0xC25B and 0xC50E; 3. the map: 0x7B22 on, column composer 0xAEC0; 4. writers
  of the play area: the copies 0xBE4F and 0xBDEF, the steps, 0xB130, 0xA534; no reader; 5. pages free: every bank not named here (no place in the game's own memory is proved free); used: 24, 25 (ROM image), 32, 33
  (state, hiding cells), 34, 35 (option), 36-41 (Layer 2), 42-49 (patterns); 6. interrupts are off 97 % of the time; the pace hangs on the drawing and on one HALT a scroll step.
- Smooth redesign: possible, later. Scrolls by whole cells (8 pixels), one step every 8 frames while he runs, about 6 a second. Moved by 0xC25B-0xC31D (left) and 0xC50E-0xC5D3 (right). Map: 63 areas at 0x7B22
  (13 bytes each), 11 different maps of up to 224 columns; a column is composed by 0xAEC0 from blocks (codes to 0xC492, colours to 0xC42F). Writers of the play area: the routines above and
  0xC175 (text); nothing reads it back. Step 2 (a layer that slides, figures gliding between updates) looks possible, because all drawing hangs on four copies.
- Options (NXC, all off): `No figure outlines`; `Clean scenery`.

### When each figure leaves the screen (the build must not be earlier or later)
| Event | Original | Build |
|---|---|---|
| an object ends (picture 0) | stays until the copy of its old box (0xB6AE) shows the scenery | its sprites go at that copy |
| a new place (areas, caves, doors) | 0xB130 paints 30 columns from left to right in 16 to 27 frames; the old figures stand until their column is painted | the sprites' left clip edge moves with the column |
| a scroll step | all figures are redrawn with the lower view (0xBDEF, or 0xBE4F when the box is the whole width) | the sprites change at that copy, not at the redraw |
| a lost life | 0x69B5: no blackout; play goes on at 0x69A8, a new place is painted as above | as above |
| game over, the end | 0xA534 turns all colours of the view black at once; the restart is then drawn unseen, black on black, until 0xB130 paints it | sprites off at 0xA534 and kept off until a place is painted |
| title and menu | no figure drawn | none |

Measured on the whole recording, from the address to the last frame that shows a pixel of the figure:
- Hide 0xB6AE: the original keeps its figures +1 frames (recording): the time of the copy itself; 680 ended figures, 469 of them +0.
- Hide 0xB19B: the original keeps its figures +1 frames (recording): the time a column takes to paint; 915 columns with a figure in them; the build cuts each column as its painting begins.
- Hide 0x69D5: the original keeps its figures +27 frames (recording): this address starts the painting of all 30 columns; nothing goes here, the last figure goes with its own column at 0xB19B.
- Hide 0xA534: the original keeps its figures +1 frames (recording): the time of the colours' own clearing loop.
- Left out on purpose: before 6 of the 74 new places the original's last scroll step wipes the ended player but for a scrap of his shadow for up to 14 frames; the build has none of it.

### How a figure ends, and what is drawn over one
- Ways a figure ends: picture 0, gone with the copy of its box (0xB6AE); a new place (0xB19B); game over and the end (0xA534); G and H (a new place). Each run beside the original; a lost life and game over from a recorded fight with 0xAC7B (player down) set, because the recording has neither.
- Drawn over a figure: nothing but the hiding cells. At each of the 60,309 frames of the recording outside the hooked routines the play area is what the last of them left, but for two: the end text (0xC190 from 0xA54B) on the black screen, with no figure on show.
- Keys: taps of 2 to 25 frames, standing, during and after a new place, after a pause and at the start of play: taken at the same frames as the original (2 frames about two in three, 4 always).
- Game memory the build changes: 16 places of 3 bytes and, until the game starts, the tail's 53 bytes at 0x5F16. Scanned over the whole recording: the 16 places are only run, never written and never jumped into the middle of; 0x5F16 to 0x5F95 is run from frame 23,980 on, with the game's own bytes put back.
- Long pause: 10,000 frames standing and 3,000 paused change nothing; the build has no clock.
- The one frame of the blackout: when the beam is in the view as 0xA534 wipes the colours, that frame is half wiped, in the original too. The build shows the fighter whole for this one frame: sprites change only below the view.
- Black screen after game over: 194 frames, the original 195 (the game's own delay loop 0x612E).

### For B1
- The body: solid pixels without the pixel at the rim. Gaps to leave open (between the legs down to the shadow, under an arm) cannot be told by a rule: GAPS in the engine, settled by eye once, one point a gap.
- 375 different 16 x 16 patterns, 48,000 bytes: three 16K banks, a fourth spare for a painted build. Mirrored and upside-down figures by the sprite's own flags. At most 27 at once, two sets fit in 128.
- Attributes change only while the beam is outside the figure's lines: the sprite list goes into the Copper, which writes it at line 184, below the view, or at once when a scroll step's copy
  runs below it already; the list's last move, a number in NR 0x7F, says that it was shown (card patch.display-atomic-switch; lesson.copper-sprite-list-without-interrupts). A beam wait instead cost 2.7 % pace.
- Time account: the hooks book their cost in turns of 26 T; the scenery composer 0xB8FD runs at 28 MHz, pays them and waits out the rest. Booked with 100 turns a list for the wait states of 28 MHz.
- Code in the ROM area (0x2800 on; the alternate ROM: code only, a write there is lost, every variable is in page 32 or 34), data pages through slot 0, Layer 2 and patterns through slot 3 (0x6000: only the game's own page, given back).
- Start-up tail 0x5F16, restored from the ROM image before the first instruction of the game (card patch.tail-restore, here on a 128K game); printer buffer kept.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Runs fast: 2026-12-23, ratio 1.0359 (emulator) is above 1.02: the game runs faster than the original (the overall timing rule); hold it to the original's time with a pace window round the code that got faster
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 388, (41, 129): look there); 4 moments, pace 1.04 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.04 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: a colour that follows the place, on a sprite list the Copper writes] worked: the palette entry goes with the sprite list and counts as shown only when the list was; a list replaced before its line loses nothing. 1,788 forced views, two broken builds caught.
- [local: a menu quirk of this game only] failed: the first down-key presses did not move the menu cursor; 12-frame holds well after the menu appeared did.
- [kb lesson.plot-off-screen-through-rom-rows: DE = 0 at the one call] worked: the picture routine draws into ROM instead of a scratch page: writes are lost, time and R stay exact. Evidence: 20,000 frames replayed, no desync.
- [local: the count is this game's own art] failed: the body as everything enclosed by ink: the neck is open (the head is another object) and the legs are closed by the shadow.
- [kb lesson.invisible-bitmap-ink-equals-paper: pillars and black walls] worked: cells with ink and paper of one colour hide a figure drawn in ink and paper: count them under the figures before a sprite goes in front. Over 10,000 here.
- [kb lesson.copper-sprite-list-without-interrupts: the list at line 184] worked: with interrupts off 97 % of the time the Copper switches all sprites below the view; a beam wait at each copy cost 2.7 %. Evidence: JNext pace and film.
- [kb lesson.hook-variables-in-the-alternate-rom-are-lost: R, speed and time account] failed: hook variables inside the alternate ROM: the simulator kept them, the machine loses the write; R, a speed and the time account were wrong and every check passed. Sign: the emulator's pace did not move when a time constant did. The verifier now fails on such a write.
- [kb lesson.compare-with-figures-from-the-games-objects: model_layer] worked: the picture check composes the figures from the game's own object table and pictures, not from what the hooks noted; every sprite pixel must equal it.
- [kb lesson.tail-place-needs-no-reader-either: 0x5F16] failed: the survey's "unused" 128 bytes after 15,001 frames were code of the later fights. Only a scan of the whole recording saw it. Restore the tail always; the 128K boot check then compares all RAM.
- [local: the restart is drawn unseen] failed: figures back at the first copy after the blackout: a fighter on the black end screen for a few frames. Evidence: frame 96300. Now a unit case.
- [local: this game's drawer masks whole screen bytes, so the rim moves with x] failed: comparing a figure's rim with the original pixel by pixel: the rim depends on the bit position inside the byte.

## Friction
- reuse: [none: the shared library had what was needed] the Layer 2 ring and its R and speed macros came from the shared library; Terramex the shape of the module.
- retries: [kb lesson.hook-variables-in-the-alternate-rom-are-lost: found last] the time account was tuned three times against JNext before its variables were found to be lost in the alternate ROM.
- environment: [local: a film of a held key in one emulator] a key pressed anew each frame loses presses; hold it.
- hand-rolled: [local: the first game here whose sprite list the Copper writes] a model of the Copper (line, list, NR 0x7F) inside the verifier.
- scratch: [local: a person's judgement of this game's drawings] one look at every body picture for the gaps (GAPS); no rule finds them.

## Technique use
- patch.scratch-redirect: used (the ROM is the scratch place)
- patch.display-atomic-switch: used (one burst, here by the Copper)
- optimise.pattern-cache: used (128 slots, two marks a slot)
- patch.tail-restore: used (own routine for a 128K game)
- detect.behind-scenery: used (ink = paper cells)

## Lesson use
- lesson.tail-place-needs-no-reader-either: no help: read only after the same fault was found here

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage B1: hooks, engine, two options, whole recording, pace level with the original on JNext.
- 2026-12-24 stage B2: passed on the first counted check, after an independent tester's pass on two emulators; mark beta.
- 2026-12-26 version 1.1: the outline in the main colour of the background; palette entries 4-15 set for painting.
