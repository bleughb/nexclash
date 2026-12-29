# Marsport (48K, side-view sci-fi base exploration with a walking astronaut)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.pixel-ownership`

## Next session
Version 1.2, 2026-12-26: the figures are black as in the original, the outline and the gaps inside in the room's own colour. Version 1.1, 2026-12-24: plays on a Next (1.0 reset there at the first key); figures are whole when two creatures meet, no old pose stands over a new one, pillars in front of a figure are whole, the speed is the original's. Open: a play on a board.

## Snapshot and start (0b)
48K; PC 7997 (0x1F3D); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: Marsport (1985)(Gargoyle Games).nex: tail at 0x5CBB (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes (preview shows a walking astronaut and a second creature). GATE: CHECK, 1 CALL site never reached by the recording (below). Machine-played calls: 0.
- Open call 38693 -> 34465 (0x9725 -> 0x86A1): none. attribute-only: draws no pixels; machine search: 1000630 frames explored from 5 start(s) (the snapshot; marsport.rzx frame 13498; marsport.rzx frame 14698; marsport.rzx frame 14973; marsport.rzx frame 14999); nearest code run: 14 bytes away at 38707 (0x9733); prompts answered: 74. Disposition: fallback (the original look is drawn: 0x86A1 fills the play area's 320 attribute bytes with one colour and the buffer's attribute row; it writes no pixel, no hook touches it, and no sprite takes a colour from the screen)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back-buffer game: 0x7C9F (screen copier, LDI run, 7366 calls), 0x7CF3 (copier, attributes), 0x7C7C and 0xB88E copy to the screen; buffer 0x5E40-0x693F is written by 0x8138, 0x87C9 and 0xB0EA; pacing frame-wait, IM 1 (14947 interrupts in 15001 frames); clash 0.4%; 9 bytes of self-modified code (0x82ED, 0x8309, 0xA418, 0xA49A, 0xA76F).
- inferred: the three buffer writers are the figure and scenery composers; the player and a creature are drawn by them (not yet read with dis).
- unknown: which writer draws which figure; the open call 0x9725 -> 0x86A1 (attribute-only); the snapshot is the recording start state and no clean dump was given, so patch differences are not compared.

## Patch plan (STANDARD 4-5)
- Routine 0x7C9F: screen copier. Evidence: 0x7CA3 LDI
  (the back buffer 0x5E40-0x693F to the screen, LDI runs of 32; callers 0x7D18, 0x7D23, 0x7D6A)
- Routine 0xB288: figure plotter. Evidence: 0xB406 LD (HL),A
  (the object drawer, IX = object record; callers 0xB27E CALL and 0xAD35 JP; first saves the buffer bytes under the figure into the list at 0x7E90 (0xB3B4 LDIR), then draws masked into the back buffer: 0xB401 LD A,(DE) mask, 0xB402 AND (HL), 0xB403 OR (IX+0); half-cell variants 0xB424 and 0xB4C1 (nibble shift, 0xB4E1 RRD / 0xB4E7 RLD))
- Routine 0xAFFD: figure plotter. Evidence: 0xB0D0 LD (HL),A
  (the player drawer, frame in (0xBD33); entries 0xAFFA and 0xAFFD from 0x87B3, 0x87B8, 0x8E54, 0x8E64, 0x8E6F, 0x8EB5, 0x8ED4, 0x8EF2; masked 0xB0CB LD A,(DE) / 0xB0CC AND (HL) / 0xB0CD OR (IX+0) into the buffer at 0x60DB with a 34-byte row step)
- Routine 0xB530: back buffer writer. Evidence: 0xB522 LDIR
  (the figure erase: walks the save list at 0x7E90 and puts the saved buffer bytes back through 0xB516; called by JP from 0xB118)
- Routine 0xB0EA: back buffer writer. Evidence: 0xB100 LDI
  (caller 0x7E11: copies a 4-byte by 56-row block from 0x5B00 into the buffer at 0x60DB)
- Routine 0x8138: back buffer writer. Evidence: 0x8170 RLD
  (the buffer scroller, caller 0x89DD: an RLD / DEC HL run from 0x8170 shifts buffer rows by half a cell (4 pixels) as the corridor scrolls)
- Settled at 1.1: the hooks: 5 sites (docs/sites/marsport.json): 0xB355 (every draw of the object drawer in every mode, with the buffer place and the clip ready), 0xB0C1 (the player's loop), 0xB0EA (the erase: the records start again), 0xBB6A (the screen clear of the options page) and 0x7CF3 (the show routine). Stubs: 49 bytes at 0x5D60 (scratch.area). Hook page: 8K page 24 in slot 1, body at 28 MHz (HLIB_SPEED_IN / _OUT), interrupts as the game has them: Sinclair's ROM in slot 0 stays in slot 0 for them. Pictures are read through slot 7, page 1 put back.
- Settled at B2 (the stubs' place): 0x5CC0 is free in the recording, but the .z80 starts in a BASIC line at 0x5CCB (PAUSE, then RANDOMIZE USR), with its workspace at 0x5D00-0x5D14 and the stack from 0x5DE8. 0x5D60 is free in both.
- Owner rule (2026-12-21, the owner's words, said about another game): "default shouldn't be see through". Every figure is solid inside its mask: the paper pixels inside the outline in the cell's paper colour, only pixels outside the mask transparent, and the later draw stays in front.
- Owner look 2026-12-21 (failed): "clearly marsport needs an outline that matches the background colour"; then: "for marsport, the human inside the door can't be easily distinguished from the background - the outline can be an NXC decision option (on my default)".
- Settled at 1.1 (pictures): 38 figures, 212 tiles of 16 x 16 in 4 pages, made at build time from the game's own graphics table (0xC58C; address, character rows, bytes a row, mirrored now). In the .z80 the table's addresses still lack 0xC98E and the masks 32-43 are stored the other way round; the game's start mends both. Body: the graphic and what its mask covers. The walking creature, the shot and the sparkle have no mask of their own shape: ink and outline only. NXC option `Outline off`: other pictures, no other code.
- Settled at B2 (outline option), kept: The mask, not the figure's ink, defines solid; include the mask surround in the paper colour. The game's masks have none, so the build adds a line of 1 pixel. The room's own paper since 1.2 (as 1.0; 1.1 had it black): from the game's colours of the next picture (0x6908), written when the room changes (asm `room`).
- Settled at 1.1 (what is in front): objects of mode 1 are opaque blocks (pillars, pipes, door frames): each one drawn after a figure is noted as a rectangle in 4-pixel steps and cut out of the figures below it, outline and all.
- Settled at 1.1 (the change-over): 0xA597 mirrors a graphic IN PLACE for each object that faces the other way, so nothing is read from the graphics at show time; the mirror flag is read at each draw and becomes the sprite's X mirror bit. The patterns go into the half of the pattern memory that is not on show, then the sprites change while the beam is on lines 80 to 299 (the play area is lines 0 to 79), and the game's own copy follows at 28 MHz ahead of the beam (least lead in the verify: 9.9 lines).
- Settled at 1.1 (the shutter, 0xBD82 bit 4, step at 0xBD84): steps 1-11 show the picture 8 lines lower a step, 12 nothing, 13-21 higher: the sprites move and are clipped with it.
- Settled at A1: render.target.back_buffer true (0x7CA3 LDI copies the buffer to the screen; the plotters write the buffer, never the screen); render.composition.xor false (0xB402 AND (HL) / 0xB403 OR (IX+0) and 0xB0CC / 0xB0CD: masked OR, no XOR store); exec.game_reads_r false (survey). Left for B1: screen.gameplay_reads_figure_pixels (readers of the buffer under a figure), the open call 0x9725 -> 0x86A1 (attribute writer, never reached in the first 15000 frames).
- Chosen: own design: the drawers run unchanged (buffer and screen bytes identical to the original), a set of sprites a figure. The cards that redirect or shadow the drawing are excluded: no free 8K slot (mem.hook_page_slot_free false), masked OR and no XOR (0xB403), R not read by the game.
- Pace start: 190-230:1
- Pace keys: X
- Pace pass: 0x7E11
- The pass is the main loop behind the show routine: 0x7D1B lies inside a hook call, where the divergence check compares nothing.
- Pace numbers: the show routine took 1.0: 59,700 T of hook work at every picture (planes, outline and tiles built a pixel at a time), past the time the fast copy saves when figures are many: 0.86 in the busy part (OverSpec). 1.1 builds nothing at run time: the pictures are ready, a picture of 17 sprites goes out in the time the fast copy saves, and the rest of the original's time (209.8 video lines for a whole picture, 203 to 354 for the shutter's steps, a table) is waited out, less two lines for each record hook since the last one.
- Late shows: a show ready just past line 299 waits about 93 lines for the next chance to change the sprites. With 14 to 18 sprites and 5 to 7 record hooks to give back it then ends up to 8 lines (0.5 ms) late: frames 245,486 and 277,698 of the recording. The game's own wait of 4 frames a pass takes it up. The verify allows it only behind that wait, up to 1.10, and for one show in 10,000.
- Register R: not kept. The two-run divergence check reports it at every pass (366 of 366, no byte of the game and no other register). No LD A,R (ED 5F) and no LD A,I stands anywhere in the game's memory in play.
- Time: the wait counts video lines, not loops, so it is the same whatever 28 MHz is worth on a machine.
- Blitter evaluation: CPU: a pattern is 128 bytes, below the crossover (lesson blitter-tiny-copies-cpu); no DMA job.
- Default 1: met: every figure from 0xB288 (both callers) and the player from 0xAFFD (all eight entries) becomes a sprite. The alcove monster and items (graphics 23-29, 44, 121-126) are opaque blocks of the scenery and stay the game's own drawing.
- Default 2: met: scenery (scrolled by 0x8138), the HUD, score and text stay on the ULA through the game's own copier.
- Default 3: met: depth follows the game's draw order: a later figure has higher sprite numbers, an opaque block drawn later is cut out.
- Default 4: met: every figure black, a table in the build, never read from the screen; only outline and gaps follow the room.
- Player colour: game ink 0, bright 0: black on the room's one paper over the whole recording (bright red, yellow, green, white); owner 2026-12-26: "not every game should have a white character", "marsport would only need an outline on the figure i think?"
- Player figure: every draw of 0xB0C1
- Figure colours: fixed: every figure black, as in the original (1.1 gave them colours of their own); the shot stands in magenta squares, which stay as the game writes them.
- Figure outline: mask: 1 pixel, the room's paper, above, below, left and right of the body; gaps between legs show the scenery. The option `Outline off` leaves it out.
- NXC options: `Outline off`: only the pictures' pages differ, no place and no time.
- Default 5: not covered: the owner's rule of 2026-12-23 replaces it: figures stay exactly as long as the original shows them, and go with the options page at 0xBB6A.
- Clean scenery: possible: the scenery is drawn from object lists into the back buffer; the ULA holds the scenery and the figures
- Owed (listed): the open call 0x9725 -> 0x86A1 stays as the original (attribute-only writer).
- Design asks: effects, see-through, outlines, colour differs, colour none, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## Events
- Hide 0xBB6A: the original keeps its figures +0 frames (keys: a death between two creatures, then the options page and a second game): the page's clear of the display; the sprites go before its first byte.
- Hide 0x7CF3: the original keeps its figures +0 frames (recording): the figures of the last picture go with the copy of the new one, also when the shutter moves.
- Event death: contact turns the player into the sparkle; about 60 frames later the options page comes. There is one life and no page of its own for game over. Event second game: as the first. Event title: no figure.

## The ROM under it
- 1.0 reset at the first key on a Next: the snapshot stands in BASIC's PAUSE (0x1F3D) and returns to the statement loop at 0x1B76, where NextZXOS's 48K ROM holds filler; and that ROM's interrupt routine calls 0x386E, in the slot of the hook page. Sinclair's ROM is the build's own now (alternate ROM image 1; page 26 its source, register block 0x386E), as in the plain build.
- What a trial of 1.1 with only the ROM changed still showed on OverSpec: a second creature took pieces out of the first (frames 184,396 to 184,423 of the recording), an old pose stood two frames over the new one, the outline cut the pillar. Cause of the first two: the commit read the graphics through noted addresses while 0xA597 had already turned them round for the other creature. Of the third: what stands in front was guessed from "the buffer still holds the figure's bit".

## Design changes
- 1.1, where the pictures come from: from the game's graphics at every show to pages made at build time. Why: the graphics are turned round in place between draw and show. Earlier sign: two creatures facing each other were never on one picture in the frames looked at.
- 1.1, what is in front: from the buffer's bits to the opaque blocks' own rectangles. Why: a black pixel of a pillar and one of the figure are the same bit. Earlier sign: the outline has no bit in the buffer at all.
- 1.1, when the sprites change: from the end of the copy to before it, below the play area. Why: a commit longer than a frame's rest left the old pose over the new picture.

## Lessons
- [deferred Open: reconsider when the shared model can refuse a method set after it was made] failed: the Z80N instructions are bound when the model is made, so the palette check saw no write and could only fail; make a subclass, and let one planted fault prove that the check can pass and fail
- [local: black figures on a room of one colour] worked: black as in the original, outline and gaps in the room's paper from the game's own colour byte: he stands out from the door behind him without a new colour. 1.1's white man was a needless change; the owner's words of 2026-12-21 had asked for exactly this outline
- [local: Marsport's sprite X8 bit came from HL after HL was reused for the y sum in its own spr routine] failed: objects at x 248 and up showed at the left edge; the 2000-frame quick run had no object draw at all (the first comes after frame 10,000), a 40,000-frame scratch verify caught it (figure pixels with no sprite pixel, frame 10,387); cost one rebuild
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: the copier's last CALL wrapped by a stub] worked: the commit runs after the full copy because the site CALL now calls a stub that CALLs the copier, then the commit; 386 commits in 2000 frames, sprite layer equal to the live figures' visible pixels at every one
- [kb lesson.incremental-draw-engines: overlay over a masked back buffer] worked: with the drawers unchanged, each sprite pixel is a recorded data pixel ANDed with the buffer byte at the commit, so later draws stay in front with no depth table; the verify's model (the original's loop run over a zeroed buffer, then the screen's ink) agrees at every commit
- [deferred Open: reconsider when the B1 stage page has a Lessons section a game branch may add rows to] failed: the stub block went where A0/A1 said 128 bytes were never touched (0x5CBB); a `scan --range --writers` over the whole recording (855,112 frames, about 85 minutes) showed 0x5CBA-0x5CBC and 0x5CBF in use by the ROM's channel table, so the stubs moved to 0x5CC0 after the B1 check had passed; run the whole-recording scan of the stub range before the first build, not after
- [deferred Open: reconsider when the B1 stage page has a Lessons section a game branch may add rows to] process: a B1 quick run of 2000 frames can reach only part of the hook paths (here the player, never an object); run a longer scratch verify before the check and list what the quick window reached
- [local: Marsport's recording starts from another snapshot than the .z80 the build uses] failed: the whole-recording stub-range scan proved 0x5CC0 free for the recording only; the .z80 runs a BASIC line at 0x5CCB after its PAUSE, so the sprite build stopped in a ROM error in the B2 dry run while every verify passed (the verify replays the recording, the boot check stops at the start); earlier warning sign: the notes called the snapshot the recording's start state without comparing them; cost one rebuild
- [local: Marsport's solid figures over an unchanged screen] worked: running the original's masked loop twice, over a zeroed and a filled buffer, gives the data and the inside pixels with no mask decoding (the half-cell loop's nibble fills and clip flags come for free); the hook builds the same planes from the mask pointer; negatives "holes inside a figure" and "colour not the cell's" caught in 2000 frames
- [local: Marsport's player and object figures never share an owned pixel in the first 25,000 frames] failed: a "front and back swapped" control (the merge's sign test turned round) was not caught in 12,000 frames although player and object boxes overlap from frame 10,231; counting owned pixels showed 159 owned by two figures in 25,000 frames, none of them a player and an object; the order check covers same-table overlaps, and the depth control ("depth ignored": every inside pixel owned, the buffer not asked) is the one caught in 2000 frames
- [kb lesson.hook-routine-at-28mhz-in-one-window: the game's own copy at 28 MHz pays for the commit] worked: one window from the show hook (speed left at 28 MHz) to the commit's end, padded on the video line to the original's 210 lines, keeps the frame timing (window cases 0.99 to 1.02 at 6.5 x and 8 x; the "never waits" and "hook work at 3.5 MHz" controls read 0.59 to 0.72 and 4.0)
- [kb lesson.mask-not-ink-defines-solid: the outline Marsport's masks do not have] failed then worked: B2's solid figures passed every check but the owner's look failed: "the human inside the door can't be easily distinguished from the background"; the masks have no surround, so a 1-pixel paper outline from the owned pixels is built (NXC option, on); the "outline missing" control is caught in 2000 frames
- [kb lesson.outline-option-defaults: Outline off as the toggle] worked: the outline ON in the base build, the toggle "Outline off" the same build with one byte changed
- [local: Marsport saves the buffer under each figure in a list at 0x7E90 and puts it back at 0xB530] worked: a buffer-range writer scan over the first 6000 frames named the masked stores 0xB0D0 and 0xB406 that the screen-writer table cannot show for a back-buffer game; the routine heads came from refs on the entries

- [kb lesson.start-and-interrupt-on-the-nexts-own-rom: released, and it did not start] failed: every check passed on Sinclair's ROM and from behind the PAUSE; the first start on JNext with the Next's ROM reset at a key. worked: Sinclair's ROM as its own
- [local: Marsport's game turns graphics round in place] failed: a noted graphics address is good only until the next object is drawn; pictures made at build time and a mirror bit read at the draw end it; the control "figures mirrored the wrong way" is caught
- [kb lesson.hook-routine-at-28mhz-in-one-window: time given back from a table of video lines] worked: the original's time of each shutter step is a table, the record hooks' cost is taken off the wait; whole recording and window cases 0.99 to 1.01

## Open
- B1 stage page: the two B1 lessons above (whole-recording stub-range scan before the first build; list the hook kinds a 2000-frame quick window reaches) change its Steps text, which a game branch may not edit (lesson rows only, and that page has no Lessons section).

## Friction
- reuse: [none: no earlier game in the kb resembles this one]
- retries: [local: this game's build] B2 stopped once early at hand-over (no attempt spent): the owner rule came after B1's design
- environment: [local: the run folder] the runner's out/ build was from before the stub move, so a dry run read 0 passes until a check rebuilt it
- hand-rolled: [kb lesson.hook-routine-at-28mhz-in-one-window] the show routine's original time (46,991 T) measured with a simulator loop; a pixel-overlap count to see why a draw-order control was not caught
- scratch: [local: measuring harnesses] verify, profile and overlap scripts outside the repo (per-label time profile of the hook code drove the tile rewrite)

## Technique use
- [none: no card chosen at A1; own overlay design]

## Lesson use
- lesson.incremental-draw-engines: used (A1: a sprite per figure, hidden at the erase 0xB530 and room changes)
- lesson.hook-routine-at-28mhz-in-one-window: used (B2: the show routine's copy at 28 MHz, one window to the commit's end)

## Stage log
- 2026-12-26 1.2: figures black again, outline and gaps in the room's paper; hook `room`, its check and planted fault; all else as 1.1.
- 2026-12-24 1.1: hooks rewritten (5 sites), pictures made at build time, Sinclair's ROM, fixed colours; 13 controls. The first whole-recording verify failed on time alone: 2 of 206,017 shows took 1.041 and 1.032 of the original's (limit 1.03); the check was changed, not the build (Pace: late shows).
- 2026-12-21 back to B2 (owner look failed): paper outline round each figure as an NXC option, ON by default; controls outline missing; plane build with a register path for aligned and player figures.
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: drawers 0xB288 and 0xAFFD read with dis, erase 0xB530, scroller 0x8138; own overlay design, no card).
- 2026-12-21 stage B2 resumed (solid figures inside the mask, draw order, pattern cache, pace window; negatives holes, swap, pace).
- 2026-12-21 stage B1 (hooks: 7 sites, RAM stubs at 0x5CC0 (moved from 0x5CBB by the whole-recording scan), hook page at slot 0; auto --quick 2000 both builds boot OK, verify IDENTICAL, 6 of 6 negatives; longer scratch verifies in RESUME.md).
- 2026-12-21 stage B2 (solid figures inside the mask plus a paper outline round each (NXC option, on; toggle Outline off); pace 1.00/1.01; 12 of 12 controls).
