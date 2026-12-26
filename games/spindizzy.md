# Spindizzy (48K, isometric exploration game steering a spinning craft)

Techniques: `patch.restore-speed`, `patch.pace-limiter`

## Next session
Stage: B1 and B2 done. Inputs: Spindizzy (1986)(Electric Dreams).z80 sha256 14094e9fb091, spindizzy.rzx sha256 bf5ca085af47, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 7998 (0x1F3E); IM 1, EI, I = 0x3F; up to 2 bytes below the interrupted SP; border 0. Plain: Spindizzy (1986)(Electric Dreams).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its statement return 0x1B76 is on the stack). Handled by: in both builds PAUSE returns (stack word at 0x60FA) to a few bytes at 0x5E00 that leave what BASIC leaves at the USR call (variables, stack, HL', R) and go on to 0xB200 (JP 0xB2FE), not into the BASIC line: through NextZXOS's ROM that way ends in a reset, the plain conversion too.
- Recording proof: 116/137 chunks of Spindizzy (1986)(Electric Dreams).z80 in the recording's start RAM (85%; needs 64): proved, the recording holds the file to process

- Start keys (tested, original free run): frames 30-34 SPACE (ends PAUSE, title appears), 500-520 J (the game's own fire key: play starts; Kempston fire does too, but not in the emulator the pace is measured on). Title menu: FIRE play, R redefine, H help. In play: Q A I O move, J faster, C the other form, 1-4 turn the view, M map, S result box, P pause.

## Suitability and coverage (stage 0)
Moving figures: yes (preview: the player's craft and moving objects on an isometric tiled room; SLIGHT clash, 0.8 % of frames). GATE: CHECK - 1 CALL site to a top plot routine never reached. COVERAGE: 3 screen writers or callers never ran.
- Machine-played calls: 0
- Open call 55652 -> 46536 (0xD964 -> 0xB5C8): none. the survey reads rectangle filler from a code signature; machine search: 554373 frames explored from 5 start(s); prompts answered: 35. Disposition: entry: the call enters 0xB5C8 (0xB5C8 LD HL,16384), hooked at its first instruction; the call is the game's own dead end (0xD967 JR 0xD964)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: cell composer and copier: 0xC4CD builds from a buffer at 0xEB00 (called from 0xB5C3, 0xBFE9, 0xC631, 0xC874); 0xB863 writes 89 % of the pixel bytes (86,538 calls, 15 bytes each, from 0xEB00-0xEBBF and 0xB380-0xB3BF).
- observed: clear / fill 0xB5C8 (rectangle filler, 8 calls); attribute writer 0xB96A (55 calls, room colour); HUD digits 0xB53E from 0xD062; ROM print 0x0B24.
- observed: IM 2, I = 0xE9, handler at 0xEAEA of 4 instructions (not in the snapshot yet: the code at 0xEAEA is written at run time); no frame-wait was identified by the survey.
- observed: self-modified operands at 0xB916, 0xB91C, 0xBA82.
- settled at A1: objects, player and timing (Patch plan); collision reads the height map (0xCAF8 LD A,(HL)), never the cell buffer.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): the room is kept as a map of 16 x 24 cells (each 16 x 8 pixels) at 0xED00, four tile layers a cell with a depth each. A moving thing is not plotted: it is cut into pieces, one per cell it touches, and the pieces go into a list of 8-byte nodes at 0xB206 (+0 next, +1/+2 cell, +3 depth, +4/+5 picture, +6 offset in the cell, +7 lines) sorted by cell and depth. 0xC4CD then builds each touched cell in the buffer at 0xEB00, tile layers and pieces in depth order, each with its own mask, and 0xB863 copies the finished cells to the screen. So the original hides a thing behind scenery exactly, pixel by pixel.
- Routine 0xC3C1: back buffer writer. Evidence: 0xC3D2 LD (DE),A
- Routine 0xB850: back buffer writer. Evidence: 0xB85B LD (DE),A
- Routine 0xB863: screen copier. Evidence: 0xB86A LD (HL),A
- Routine 0xB5C8: rectangle filler. Evidence: 0xB5D4 LD (HL),0
- Routine 0xB96A: attribute writer. Evidence: 0xB985 LD (HL),A
- Routine 0xB76A: figure plotter. Evidence: 0xB77C LD (HL),A
- The survey's see-through leads are the MAP screen, not play: 0xB3DD, 0xB3ED, 0xB404, 0xB40C draw its squares and 0xB76A blinks the "you are here" mark (0xB709 loop until two keys are pressed). They stay as they are.
- Pieces by picture page: 0xA100-0xA4FF the craft (about 6 an update), 0x9B00 jewels, 0x9D00-0x9FFF lifts, 0xA500-0xACFF moving enemies (two kinds, in the two forms the craft is not wearing), 0xFC00 the empty column that flashes over a taken jewel.
- The craft: 24 x 16 with its ink 16 wide, three forms (pyramid, star, ball). One form is 8 pictures, 1 pixel apart, in 0xA100 / 0xA300 with masks in 0xA200 / 0xA400; with an odd picture address (one byte before) the figure stands 8 pixels further right, so there are 16 places a cell. A form change (0xDD83) rolls the whole block 0xA100-0xACFF by 1,024 bytes, so the enemies' forms roll too; the second byte of a block (0xC0, 0x80, 0) names its form. Vertical places are to the pixel. The enemies use the same routine from 0xC64A (called at 0xDA5D) with their own page.
- Callers of the piece maker: 0xC86E the craft in play, 0xDA5D enemies, 0xD838 / 0xD848 jewels (two pieces), 0xD653 / 0xD658 lifts, 0xC5FA / 0xC60B / 0xC61C / 0xC62E the craft breaking into four copies (0xC5D8), 0xC080 the two figures of the title page.
- Open call of the survey, 0xD964 -> 0xB5C8: a trap in 0xD93D, reached only if a cell coordinate is 9 or more, that clears the screen for ever (0xD967 JR 0xD964). No figure and no path of a working game: nothing to convert.
- Settled at A1: render.target.back_buffer true (0xC3D2 LD (DE),A into the cell buffer, 0xB86A copies it); render.composition.xor false in play (0xC3CF AND (HL), 0xC3D1 OR (HL)); render.paints_figure_attributes false (one ink a room, 0xB985); mem.hook_page_slot_free true (interrupt handler 0xB436: DI / EI / RET); sprite.patterns_built_at_runtime true (the scenery in front cuts the picture); exec.game_reads_r: 0xC8FF and 0xDAA9 LD A,R choose border colours only.
- Design (as built): the game's own compositor decides what is seen. The whole of 0xC4CD runs at 28 MHz with the hook pages in. The game's own cell buffer (0xEB00) stays the game's, figures and all; beside it the hooks build clean cells in their page, and those go to the screen (CALL at 0xC52A). Before the piece writer (CALLs at 0xC56D and 0xC583): a piece of the craft, an enemy or a jewel is not put into the clean cell; the part of its ready picture that lies in this cell goes into that figure's canvas, and the figure is open in this cell. The tile layer (CALL at 0xC577), its edge lines and every other piece: the original work, and what they cover is taken out of every figure open in the cell. 0xC540 starts a cell with none open. After the last cell: the outline pixels that lie in cells no piece touches, the canvases to patterns no sprite shows, and each figure's four sprites in one burst while the beam is not on its lines. The scenery on the ULA is then whole, and each sprite shows exactly the part of the figure the original shows, in front of and behind tiles and other figures alike.
- Lifts stay in the cells: they are moving floor tiles in the room's ink and cut a figure behind them as tiles do. The flash over a taken jewel stays as the original. The craft's break-up (0xC5D8) shows its four copies as sprites in the craft's colour (changed at B1), and so are the two figures of the title page.
- Figure identity: from the node alone (changed at B1: no owner table): the picture page tells craft (0xA1, 0xA3), enemy (0xA5-0xAC) and jewel (0x9B); picture address, cell and offset give the figure's first pixel, so the pieces of one figure find the same canvas. A figure keeps its sprites from call to call by kind and nearness.
- Sprites: a canvas is 32 x 18 pixels, 4 bits each, 2 x 2 patterns, its first pixel 2 left of and 1 above the figure's, so no shifting. 8 figures at most (the 30 nodes give 7), 32 sprites, two pattern sets in turn (64 of 128), so the old picture stays until the new one is complete.
- Hook memory: hook code, tables and canvases in the state page at slot 0, the 28 ready pictures in a page at slot 1, only while a hook runs, interrupts off (the handler only returns, IM 2 at every hook of the recording); the entries at 0xB180-0xB1FF, 128 zero bytes untouched in the whole recording. 0xAF69-0xB17F is NOT free, though untouched: it is not blank, the rooms' data go on there (corrected at B1). 0xBC59-0xBED0 is not free either.
- Timing: no frame lock; the processor sets the speed: a drawn update every 1.6 frames, 0xC4CD 17,000-210,000 T (mean 62,600). The build runs it at 28 MHz and waits on the video line before the cells are copied until the original's own time has passed: 178 T + 4,022 a cell (1,500 less for one outside the room) + 1,591 a tile layer + 426 an edge line + 443 a piece + 138 a piece line (fitted over 1,282 calls, off by 156 T rms). What the copy and the sprites take is left out of the wait; time over goes to the next call.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xB86A LD (HL),A writes the shown screen; each figure's sprites switch in one burst after the last cell, off the beam); patch.pace-limiter (hook.faster_than_original true: 0xC4CD at 28 MHz; no HALT in the play loop 0xC808-0xC8D7); patch.restore-speed. Rejected: patch.scenery-edge-masks (the game's own tile masks serve); patch.xor-overlay-keep-ula, patch.xor-shadow (masked, no XOR); patch.pixel-ownership (cells are rebuilt without the figure); patch.attribute-shadow and patch.ink-rectangle-sprites; patch.figure-glide (the cut behind scenery is exact only at the drawn place).
- Nearest finished game: the cut-by-mask idea is Ranarama's and Commando's (scenery hides the sprite by its own mask), but no finished game builds cells from a depth-sorted list; the compositor hooks are new.
- Blitter evaluation: CPU: 288 bytes a figure a call in blocks of 8 (OUTI), below the crossover; canvas clear 288 bytes a figure (LDIR) at 28 MHz, inside a call that then waits; DDMA is not needed.
- Default 1: craft, enemies and jewels are solid sprites, from every play caller listed above.
- Default 2: met: room, lifts, arrows, switches, panel, compass, text, map screen and title text stay on the ULA: no hook writes the screen but through the game's own copier (0xB863), and the verify compares every pixel and colour cell after every call.
- Default 3: met: depth is the original's, by the pixel: the compositor's own order and masks cut each sprite; the crowd cases put figures behind and in front of each other at random depths and compare the pictures.
- Default 4: met: one fixed colour per figure type, set in the build's patterns (kinds table): craft dark white, enemies red, jewels magenta; black body and a 1-pixel outline, up, down, left, right. All are colours the game's own panel and compass show; provisional.
- Default 5: met: figures stay as long as the original shows them. At a room redraw (0xB927) the original changes the colours at once and paints the new room over the old one, 24 rows of cells from the top, about 16 frames; the old figures stand until their row is painted: at 0xB966 (C = rows left) the clip window's top (NR 0x19) goes to 8 x (25 - C); after the last row they are off and the window whole. Off at once at a screen clear (0xB5C8: menu, map, game over).
- Hide 0xB966: the original keeps its figures +11 frames (recording): here only the cutting starts; row by row as painted
- Hide 0xB5C8: the original keeps its figures +1 frames (recording)
- Hide 0xC4CD: the original keeps its figures +0 frames (recording): a figure the game does not draw in a call goes only when one of its cells is built anew in it; else it stays, as the original's does (a jewel taken: the game empties its list, the other figures stand for one call)
- Boxes and prompts are printed over the room through 0xB7EB (RST 16): the result box (0xBD3E, key S, rows 4-8 and 10, columns 7-24), "Press a key to go on", "Mission aborted" (0xBD11). The original keeps the figures beside them. After each printed character the hook clears its 8 x 8 cell in every figure it touches and sends that figure again. After a box the game redraws the room (0xC8E8).
- See-through effect: no: play figures are masked (0xC3CF AND (HL)); the see-through draws of the survey belong to the map screen
- Player colour: dark white
- Player figure: frame 8613, 125,142-142,156: the craft in its pyramid form, the only figure drawn from 0xC86E, moved by the keys at 0xC818-0xC82E
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all; cut by the scenery in front as the figure is. NXC option `No figure outlines`, off: pattern data alone (figpaint)
- Paintable: forms, jewels: ink 1, inside 2, outline 3; 4-15 paint.
- Paint names from the start: RECOLOUR (three craft forms, enemies, jewels), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the cell map at 0xED00 names every tile, for a later painted room).
- Controls: the game's own keys, redefinition (R) and Kempston (0xD0C9 IN A,(31)) stay.
- In play: yes. Clash: hardly (one ink a room); the gain is figures in their own colours. BASIC: no. Edition: 48K, one.
- Draws 0xB3DD-0xB3ED, 0xB404-0xB40C: the squares of the map screen, stays.
- Draws 0xB540: digits of the panel, stays.
- Draws 0xB5D4-0xB5E2: whole screen cleared, erases.
- Draws 0xB77C: the blinking mark on the map, stays.
- Draws 0xB86A-0xB86E: finished cells to the screen, stays.
- Draws 0xB985-0xB9E4: the room's colours, stays.
- Draws 0xBD63-0xBD65: the box rows made white before the room is drawn again, erases.
- Draws 0xD09B-0xD09D: small pictures of the panel (only in the recording, 43,136 times), stays.
- Draws 0xC3D2: a piece into the cell buffer: craft (its break-up too), enemies, jewels, title figures: sprite; lifts, flash: stays.
- Draws 0xDD95: the craft's form rolled in memory (not a picture on the screen), stays.
- Draws 0xB84A-0xB85B, 0xB87D-0xB88D: a cell emptied, tile layers and edge lines into the buffer, stays.
- The ROM draws for 0xB7EB: all texts and boxes, 0xB438 (small characters), stays.
- Event first start: figures none; the title page's two figures are sprites in the enemies' colour.
- Event menu: title page after 0xB5C8.
- Event room change: figures cut row by row, 0xB927.
- Event lost life: the craft falls or breaks (0xC5D8: four sprites that fly apart), then comes back; others stay.
- Event game over: "Mission aborted" or time out: figures stay under the prompt (0xBD11), then 0xB5C8.
- Event second game: from the title page.
- Event pause: border colours only (0xC8FF); figures stay.
- Event box: figures stay, cut by the box (0xB7EB), result box 0xBD3E.
- Event pick-up: the jewel's pieces stop; flash 0xFC00 stays as the original.
- Event level end: none; one map.
- Event ending: not reached.
- Reads its own picture: no (no-trace trial of the piece writer over 30,000 recorded frames).
- Not understood: none. LD A,R: 0xC8FF, 0xDAA9 (border colours).
- Pictures looked at on one sheet: tiles 0x9400-0x9AFF, jewels 0x9B00, lifts 0x9C00-0xA0FF, craft and enemies 0xA100-0xACFF, each with its masks 256 bytes on.
- Pace start: 30-34:SPACE; 500-520:J
- Pace keys: O, J
- Pace pass: 0xC877
- Pace third: quiet 0.9518: drift: from update 16 on the craft's place differs by a fraction of a step (a key read one part-step apart); at updates 288-318, which make the third, it rests at 5.9 cells in the original (31 ms an update) and at 6.3 in the build (37 ms, more cells): two places, not the same work slower. In windows from equal state the pace is 0.998 to 1.000.
- The list holds 30 nodes. When it is full (three figures and what they leave, a break-up) the game drops the last pieces and their cells keep the old picture; there the build shows the figure's new picture whole (counted in the verify).
- Not covered: any other picture page is a tile piece to the hook and stays on the ULA.
- Clean scenery: possible (the room is a map of tiles, 0xED00)
- Design asks: effects, outlines, colour differs, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9878 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 676, (134, 115): look there); g not judged: items the notes keep on the ULA ("room, lifts, arrows, switches, panel, compass, text, map screen and title text stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results (B1, B2)
- Verify: at every call of the compositor, of the screen clearing, of the room's painter and of the character printer both run side by side from the same state: registers (R too), memory, speed, nothing written under the beam, then the pictures pixel by pixel. Allowed and counted: scenery the outline covers or the game's wider mask clears at corners, ink left behind when the list is emptied, cells the full list has no piece for.
- Own bytes over the whole recording (433,588 frames): the tail (0x5B00-0x5B4F), the start's bytes (0x5E00-0x5E63), PAUSE's stack word (0x60FA) and the hooks' entries (0xB180-0xB1FF) are never read, written or run by the game.
- How the figures end and what is drawn over them: a jewel taken (0xD797, the list emptied, the flash), a room painted over them (0xB927), the screen cleared (0xB5C8: map, title, game over), a box or prompt (0xB7EB), the craft's break-up (0xC5D8), another room (0xB927). Box opened and closed, map and back, pause, shapes, room changes and a fall off the edge also seen in play on an emulator beside the original.
- Unit cases: hides at four speeds, 69 rows of a room painted over figures, characters over figures, the result box, the break-up picture by picture, crowds at random depths, every form at each of its 128 places, the list emptied with figures shown, interrupts inside the hooks. 14 broken builds, each caught.
- Pace (simulator): 71,505 T a compositor call against 71,557 in play; 0.997 over the strict windows of the divergence check, which finds only timing.
- Pattern uploads 288 bytes a figure a call; at most 5 figures in the recording, 32 sprites and 64 of 128 patterns set aside for 8.
- Whole recording (433,588 frames, 294,187 compositor calls, 1,218 rooms painted, 87 screens cleared, 104,950 characters, 400,442 pictures compared, 47.7 million figure pixels): no fault; 58,194 T a call against 58,061.
- Look moment 1: same room (white ink), same clock and jewel count; the craft at the same place left of the oval, whole, dark white and a shade darker than the room's lines, its thin black outline sets it off the grid; oval, blocks, arrows, panel and compass as in the original.
- Look moment 2: the craft has come to rest against the block, partly over the oval and the arrow below it; the same shape and place on both sides, the oval's rest and the arrow drawn as in the original.
- Look moment 3: the same resting place, the clock one lower on both sides; nothing left behind of the craft's way, no colour square.
- Look moment 4: two seconds later; alike but for the craft's shade and outline.
- Known and not met: speed 0.998 over all, 0.972 to 0.980 in rooms with a solid coloured floor. A taken jewel blanks the craft for 3 or 4 frames (the original 3; in one case of 12 the original kept half the craft). In white rooms the craft has the floor's colour, only its edge sets it off. When the map is opened the craft and the jewels go one frame before the picture is wiped (5 of 6 openings; in the original with the wipe). The end of the whole game was not reached. (Independent tester, two emulators, 35,000 frames.)
- Next version, the wipe (read, not built): s_hide at 0xB5C8 switches the sprites off before the clear's first byte; 145,000 T (2 frames) by thirds. Callers: 0xB6B0 map opened, 0xB734 closed, 0xB554, 0xBF52, 0xC7AA, 0xD14D, 0xD1E6 menus and tables. Way: clear in parts, clip top to 64, 128, off.
- Dependencies: the cell buffer keeps its figures, collision reads the height map; nothing reads the screen back.

## Lessons
- [local: see-through leads that belong to a map screen] failed: the survey's see-through and XOR leads were taken for play figures; reading the callers showed the map screen (a loop that waits for keys to leave). Cost: none, read before the design. Warning sign: a "figure" draw with one caller inside a loop on two keys
- [local: a compositor that sorts pieces by cell and depth] worked: to tell the figures apart, count the pieces by picture page at the node insert, not the plot calls: one replay gave craft, jewels, lifts and enemies
- [local: an open call that is a trap] worked: a call the machine search never reaches may be the game's own dead end; the two bytes after it (JR back to the CALL) settled it at once

- [local: colours that change before the picture] failed: the first look said that the figures go at once at a room redraw, because the colours change there; the pixels stay 11 frames more and are painted over from the top; found by looking at the strip of pictures, not at the number
- [local: memory untouched in the first 15,000 frames] failed: 0xBC59-0xBED0 is run and read later in the same recording; the whole recording has to be asked

- [local: a picture address that may be odd] failed: the design read the 8 stored places as 2 pixels apart; they are 1 pixel apart, and an odd address (one byte before) gives 8 more; found by the first picture comparison (figures 8 pixels off, twice in the list). Warning sign: a NEG and a RES 0 in the address sum
- [local: a list of pieces with a fixed length] worked: compare the pictures after every compositor call, not at the pass only: it showed the call in which the game empties its list (figures must stand) and the calls in which the list is full (pieces dropped)
- [local: a 16-byte cell that ends its page] failed: the clean cell's top line went 256 bytes astray for the 16th cell of a call (IXL wraps); 20,000 frames never built 16 cells with such a line; found at frame 30,900 of the whole recording. Warning sign: an offset below a pointer that was moved with INC IXL
- [kb lesson.jnext-basic-wait-stalls] failed: the first builds started in the ROM's PAUSE like the snapshot; two emulators with Sinclair's ROM played them, the one with NextZXOS's ROM reset, the plain build too. Cost: one precheck. Warning sign: a snapshot whose PC is in the ROM and a design that says `run it to the game entry`
- [kb lesson.scratch-area-zero-run-not-sysvars] failed: 0xAF69-0xB17F was never touched in 433,588 frames and yet holds data of rooms not visited; look at the bytes before calling it free
- [local: time counted, not measured] worked: the original's time of a compositor call is a sum of cells, layers and pieces (off by 156 T of 62,600), so the whole routine can run at 28 MHz and wait once
- [local: ready pictures that are no patterns] worked: canvases go to figpaint as four patterns; the outline option is the old second build, byte for byte.

## Friction
- reuse: [none: nothing further to reuse at stage 0]
- retries: [none: no attempt was lost to the toolkit]
- environment: [none: no git, harness or network workaround]
- hand-rolled: [none: no missing command was done by hand]
- scratch: [none: a throwaway start-key probe, not kept]

## Technique use
- [none: no technique card or probe was used in the survey stage]

## Lesson use
- lesson.outline-is-paint-not-code: used
- [none: no shared lesson was opened beyond the list the survey printed]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: the game's own compositor cuts the sprites).
- 2026-12-23 stage B1 (hooks, engine, verifier; first build).
- 2026-12-24 stage B2, first counted check failed: a 2,000-frame window asked 1.5 % of a time estimated to 2 % (limit 4 % there); two unit checks added.
- 2026-12-23 A1 corrected from the game's own file and the whole recording: figures cut by the room's painter and by boxes.
- 2026-12-24 stage B2 (verifier, whole recording, tester's pass, beta): survey skipped: the survey was filed at stage 0.
- 2026-12-27: outline and colours are paint; default build as before.
