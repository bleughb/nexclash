# rec_snapshot (128K, isometric gyroscope rolling down scrolling slopes)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: rec_snapshot.z80 sha256 536fc3af0527, rec.rzx sha256 704e5a4b1803, 15322 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1). Figures have no own colour: the standing colour rules apply (player dark white by default), do not ask. The ROM scroll (0x0E00) moves the whole screen: any sprite must be re-placed or hidden across it.

## Snapshot and start (0b)
128K; PC 50453 (0xC515); IM 1, DI, I = 0x00; up to 26 bytes below the interrupted SP; border 0. Plain: rec_snapshot.nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (3 bytes the game reads there, first 0x5B66); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Recording proof: 158/161 chunks of Gyroscope (1985)(Melbourne House).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes. GATE: OK - every CALL site to the top plot routines in code that ran was reached. Seen: the player's gyroscope (16x16, black on the landscape) and up to two other moving things (swirl / fragment creatures, record list at 0xE973); coloured isometric scenery that scrolls.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xE36E: figure plotter. A = frame number, graphic at 0xEA8A + A*64 (IX+0/1 data, IX+32/33 mask), shifted 0..7 by 0xE408 into 3 bytes (scratch 0xE4F9), stores at 0xE3D3 0xE3DC 0xE3E4 to the screen address at (0xE4FC), looked up from tables 0xFE00/0xFF00 (0xE3F4). 48 bytes a call = 3 x 16.
- observed: 0xE474: saves the scenery under a figure (writes into the per-figure buffer at 0xF46A + A*48); 0xE427: copies it back to the screen (the erase). Callers 0xD0A4 (player) and 0xE882 (others).
- observed: Player path: 0xD0A8: CALL 0xD1A7, 0xE474 (save), CALL 0xD1A7, frame counter 0xD7D7 mod 6, CALL 0xE36E at 0xD0BF. Others: loop at 0xE862 over 2 records at 0xE973 (IX+0 frame, +1 x, +2 y, +3/+4 old position, +5..+7 animation): restore 0xE882, save 0xE892, draw 0xE8B4. Further plot calls 0xD741 0xD75C.
- observed: The landscape is scrolled by the ROM routine 0x0E00 (71 percent of pixel bytes, 432 calls, about 141000 T each) from 0xE81D and 0xE768; new rows are printed by 0xE7C5.
- observed: Pacing: frame-wait (survey play fact). 13084 interrupts in 15322 frames; IM 2 (I=0x3A, vector at 0x3AFF, handler at 0xFFFF) and IM 1 both seen; OUT (C) writes to 7FFD at 0x3888-0x389C in the handler; no bank other than 0 paged at 0xC000, screen bank 5 only.
- observed: Start key (simulator, from the run's snapshot, which is at the menu): 0 (keyboard). In play Q and A, O and P move the gyroscope.
- inferred: Figures are drawn straight on the screen with save and restore, so the clean scenery is already on the screen once a figure is removed.
- inferred: The survey's see-through candidate is the figures wearing the scenery's colours: they have no colour of their own.
- observed (A1): no game logic reads screen pixels: boxes (0xD45D) and a RAM floor map (0xE4C3).
- observed (A1): 0xE768 scrolls 20 rows, one ROM scroll and one HALT each (0xE77C, 0xE77F); the player is erased before it, the others scroll away with the picture.
- observed (A1): 0xD741 draws the falling player (frames 20-22), 0xD75C the crash burst (frame 23).

## Patch plan (STANDARD 4-5)
- Roles (read at A1): the play loop is 0xCEF0-0xCF14: 0xD000 player (keys 0xD01B, HALT and a fixed wait at 0xD059, erase 0xD0A4, physics 0xD0C9, save 0xD0AD, draw 0xD0BF), 0xE862 the two others (records of 9 bytes at 0xE973: +0 slot / active, +1 y, +2 x, +3 +4 old place, +5 first frame, +6 end frame, +7 frame, +8 direction), 0xD36C bonus text while 0xD7E4 = 1, 0xD4B4 timer. Collisions are boxes (0xD45D) and the floor is a RAM map (0xE4C3 into (0xE500)): no game code reads the screen's pixels.
- Routine 0xE36E: figure plotter. Evidence: 0xE3D3 LD (IX+0),A
- Routine 0xE427: screen copier. Evidence: 0xE462 LDIR
- Routine 0xE474: other. Evidence: 0xE4B0 LDIR
- Routine 0xE7C5: character printer. Evidence: 0xE7CC LD (DE),A
- Routine 0xE7FA: attribute writer. Evidence: 0xE803 LDIR
- Figures: one plotter, four CALL sites: 0xD0BF player (frames 0-5), 0xE8B4 others (IX = record), 0xD741 player falling (frames 20-22), 0xD75C crash burst (frame 23). In: A = frame, D = x 0-255, C = y; tables 0xFE00 / 0xFF00 are plain screen line addresses (all 192 lines checked). Graphics 0xEA8A + 64 * frame: 32 bytes ink, 32 bytes mask, 16 x 16. Frames 6-9 spinning top, 10-15 ball, 16-19 sparks (level records at 0xE989, two per screen).
- Design: the graphics of frames 0-22 are blanked in the file (ink 0, mask 255: 0xEA8A-0xF049), so save, plot and restore run in full, take the original's time and put back exactly the scenery they read; the engine takes the 23 pictures from the user's file into fixed sprite patterns. Frame 23 (the burst, a full block) keeps its bytes and shows on the ULA as in the original.
- Hook e_player at 0xD0BF, e_other at 0xE8B4: keep D, C, A for figure 0 / the record's slot, then the original 0xE36E. Hook e_show at 0xD059 (its first 3 bytes, HALT and LD B,10, become CALL e_show; e_show runs the HALT itself, at the game's own speed, and returns B = 10; 0xD05C is a loop target, 0xD062 DJNZ, and stays): writes the three sprites' attributes in one burst in the border, so no figure is shown half moved. The original erases and redraws in view; that flicker goes.
- Hook e_fall at 0xD741: shows the falling frame at once. Hook e_burst at 0xD75C: player sprite off, then the original draw. Hook e_clear at 0xD71F (CALL Z,0xD6F7): others off.
- Hook e_scroll at 0xE77C (CALL 0x0E00, B = 21, one character row up a call): player sprite off (0xD0A4 has erased it before every scroll), the others move up 8 lines a call, as their pixels did in the original; at 0xD3FE (new screen) the others go off until 0xE8B4 draws them again. Clip window y 16-191 keeps them out of the HUD.
- Chosen: none: no card is needed: 23 fixed patterns, 3 sprites, one burst after HALT; the original's plot time stays, so no limiter. Rejected: optimise.pattern-cache (23 patterns, under 64); patch.xor-overlay-keep-ula (masked plot: 0xE3D0 AND (HL), 0xE3D1 OR E); patch.scratch-redirect (not needed: the blank graphic leaves the screen as it was); patch.pixel-ownership (nothing keeps figure pixels).
- Later option, off by default: `Smooth movement`: a pass is two frames and positions are 8.8 fixed point (0xD7CF, 0xD7D1), so an in-between place can be shown on the second frame (patch.figure-glide). Only after the default build passes.
- Blitter evaluation: not used because nothing is copied by the hooks in play: patterns are uploaded once at start, 3 sprites x 5 bytes a pass (docs/DDMA.md). The ROM scroll between screens stays as it is.
- See-through effect: no: the plotter clears the body first (0xE3D0 AND (HL), mask 0 inside the figure); the survey's candidate is only that the figures wear the colours of the cells they cross, which is the clash to remove.
- Default 1: every figure a sprite, all four CALL sites of 0xE36E handled: player, others, falling frames; the burst frame stays on the ULA (effects).
- Default 2: scenery, HUD, timer, text and title stay on the ULA.
- Default 3: depth: all figures in front of the scenery, as drawn; the others over the player (0xE862 draws after 0xD0A8).
- Default 4: colour: one fixed colour per figure type, chosen once: the figure's body (mask 0, ink 0) carries it, its own ink lines stay black: player dark white, spinning top bright magenta, ball bright cyan, sparks bright red. The original shows each of these colours in its scenery.
- Default 5: sprites off in the menu, title, level scroll (player), game over (0xD5E7) and congratulations (0xD620) texts; while the bonus box is up (0xD7E4 = 1, text cells x 80-167, y 80-119) a figure that touches the box is off, because the original prints the box over it.
- Player colour: dark white (the default), other choices shown in the picture sheet.
- Player figure: frame 4612, 171,22-182,35: the figure drawn by 0xD0BF, whose place 0xD7CF / 0xD7D1 the direction keys change
- Figure outline: shape: black, 1 pixel, up/down/left/right only: the graphics carry their own closed black edge almost everywhere (looked at all 24 frames); B1 adds black only where a body pixel touches the outside directly, and never a second ring.
- Figure holes: none in the player, top and ball frames; the gaps between the sparks (frames 16-19) are mask 255 and stay open.
- Paint names: gyroscope, top, ball, sparks (falling frames belong to gyroscope).
- Scenery hook: an empty stub at the end of e_scroll and at 0xD3FE (a new screen is complete), for painted scenery later.
- Controls: the menu's own choices stay: keys 0 and others, and a Kempston choice (0xE6B4 sets the flag 0xD015, 0xD324 IN A,(31)); nothing to add.
- Pace start: 30-40:0
- Pace keys: Q
- Pace pass: 0xD000
- Pace: same plot work and the same HALT; hooks add a few hundred T a pass at 28 MHz; dry run on the original 722 passes in 1500 frames (two frames a pass); target 1.00, floor 0.96.
- Design asks: effects, see-through, outlines, colour none
- Effects in this game: the crash burst (frame 23) stays as the original.
- Risk: the interrupt handler writes 7FFD and uses the ROM (slots 0-2, 6, 7), so the hook page goes in slot 3, 4 or 5 only; the figures' screen edges: x runs to 255 and the plotter writes a third byte beyond column 31 (wraps to the next line), a sprite is clipped there instead.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [none: no approach failed this stage] failed: none
- [local: a design idea not yet proved by a build, so no shared card is changed here] worked: with save, plot and restore on the screen, a blank graphic (ink 0, mask 255) keeps the plotter's time and needs no store patches

## Friction
- reuse: [none: nothing at intake]
- retries: [none: nothing at intake]
- environment: [none: nothing at intake]
- hand-rolled: [none: nothing at intake]
- scratch: [none: nothing at intake]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 (design: blanked graphics, sprites shown after the HALT).
