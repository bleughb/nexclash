# Marsport (48K, side-view sci-fi base exploration with a walking astronaut)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.pixel-ownership`

## Next session
Stage: B2 stopped early 2026-12-21 (no attempt spent): stubs moved to 0x5D60 (the build now boots to play), record written, X8 negative added; owed: the owner rule (solid figures inside the mask), pace (hooks add ~17%), whole-recording verify, the look. Inputs: Marsport (1985)(Gargoyle Games).z80 (md5 deb0b6d9c8ef), recording of 855120 frames from its own start snapshot. Start with: the runner folder's RESUME.md hand-over.

## Snapshot and start (0b)
48K; PC 7997 (0x1F3D); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: Marsport (1985)(Gargoyle Games).nex: tail at 0x5CBB (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes (preview shows a walking astronaut and a second creature). GATE: CHECK, 1 CALL site never reached by the recording (below). Machine-played calls: 0.
- Open call 38693 -> 34465 (0x9725 -> 0x86A1): none. attribute-only: draws no pixels; machine search: 1000630 frames explored from 5 start(s) (the snapshot; marsport.rzx frame 13498; marsport.rzx frame 14698; marsport.rzx frame 14973; marsport.rzx frame 14999); nearest code run: 14 bytes away at 38707 (0x9733); prompts answered: 74. Disposition: fallback (the original look is drawn: 0x86A1 `LD HL,0x5800` / `LD DE,0x5801` / `LD A,(0xBD67)` / `LD (HL),A` / `LD BC,0x013F` / `LDIR` fills the play area's 320 attribute bytes with one colour, then `LDDR` copies 32 bytes into the buffer's attribute row; it writes no pixel, the hooks neither NOP nor redirect it, and the sprites take each pixel's colour from the screen cells at the next commit, so the fill shows as in the original; a sprite already shown keeps its earlier cell colour until that commit, at most one show cycle)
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
- Settled at B1: the hooks: 7 sites (docs/sites/marsport.json): the two object loops 0xB3F2 / 0xB424 and the player loop 0xB0C1 record (objects only when the mode byte 0xB287 is 0, the mode whose figures sit in the save list 0x7E90), the erase 0xB530 and the player restore 0xB0EA drop, 0x7CF3 hides on the wipe path (0xBD82 bit 4), and the copier's second CALL 0x7D23 becomes a CALL to a stub that runs the copier, then the commit (lesson back-buffer-copy-and-sprite-commit-timing). Stubs: 68 bytes at 0x5CC0 (scratch.area; see the design change below); the start-up tail stays where the converter puts it (80 bytes at 0x5DBE below the stack, never read before written: ROM paths check). Hook page: 8K page 24 at slot 0, mapped by the stub with interrupts off (HLIB_IFF_DI / HLIB_IFF_EI give the caller's IFF back), body at 28 MHz (HLIB_SPEED_IN / _OUT).
- Settled at B1 (design change from A1's memory plan): the stubs moved from 0x5CBB to 0x5CC0. `scan --range 0x5CB6-0x5E1F --writers` over the whole recording (855,112 frames) found 0x5CBA-0x5CBC read and written and 0x5CBF read (the channel table after CHANS 0x5CB6; first read by the ROM at 0x1620), and 0x5CC0-0x5DEC (301 bytes) untouched; the stub block (68 bytes, the assembler allows 72) is 0x5CC0-0x5D07. The earlier warning sign: the A1 plan relied on the A0 tail check, which looked at a shorter window.
- Settled at B2 (design change): the stubs moved again, from 0x5CC0 to 0x5D60 (0x5D60-0x5DA3). The recording starts from its own snapshot (PC 0x003A; 5,804 RAM bytes differ from the .z80 the builds are made from), so the whole-recording scan never saw the .z80's start: a BASIC line at PROG 0x5CCB-0x5CF4 (PAUSE, then RANDOMIZE USR VAL "26980") that the ROM interprets after the PAUSE, with its workspace and calculator stack at 0x5D00-0x5D14 and the machine stack from 0x5DE8. With the stubs at 0x5CC0 the sprite build stopped in a ROM error report in the simulator (the plain build played); at 0x5D60 the original changes no byte there before the USR (frame-end diffs, keys 190-230:1), the recording never reads or writes it, and the build reaches play.
- Owner rule (2026-12-21, the owner's words, said about another game): "default shouldn't be see through". Every figure is solid inside its mask: the paper pixels inside the outline in the cell's paper colour, only pixels outside the mask transparent, and the later draw stays in front. NOT YET BUILT: this build shows only the data pixels ANDed with the buffer (see-through inside). B2 owes it (hand-over in the runner folder).
- Settled at B1: depth: each sprite pixel is a data pixel of a recorded figure that the buffer still shows as ink at the commit (the hook ANDs with the buffer byte), so whatever the game draws later stays in front, as in the original (the first 2000-frame run without it showed 24 commits with player pixels over paper: scenery drawn over the player's legs).
- Settled at B1: screen.gameplay_reads_figure_pixels is not needed by this design: the drawers and every buffer and screen byte stay the original's (the verify compares all memory but the stub block at every hook).
- Settled at A1: render.target.back_buffer true (0x7CA3 LDI copies the buffer to the screen; the plotters write the buffer, never the screen); render.composition.xor false (0xB402 AND (HL) / 0xB403 OR (IX+0) and 0xB0CC / 0xB0CD: masked OR, no XOR store); exec.game_reads_r false (survey). Left for B1: screen.gameplay_reads_figure_pixels (readers of the buffer under a figure), the open call 0x9725 -> 0x86A1 (attribute writer, never reached in the first 15000 frames).
- Chosen: none: every eligible-looking card is excluded or waits on a predicate this round does not need: patch.attribute-shadow, patch.runtime-colour-map, patch.scratch-redirect, patch.xor-shadow are excluded (mem.hook_page_slot_free false); patch.preserve-r is excluded (exec.game_reads_r false); patch.xor-overlay-keep-ula needs XOR composition (0xB403 OR, no XOR). Own design: the drawers run unchanged (buffer and screen bytes identical to the original); a sprite per figure is set when the copier 0x7C9F shows the buffer (the figure's position and frame recorded at 0xB288 / 0xAFFD), and hidden at the erase 0xB530 and at every room change (lesson incremental-draw-engines, staged to the copy so a sprite never runs ahead of the screen). Rejected: patch.figure-glide and patch.inbetween-views for this round (clash NONE, 0.4%, makes smoothness the later route, "original pace, smooth view", but hook.faster_than_original is not measured yet).
- Hook sites: 0xB288 and 0xAFFD entries (record object, frame, position), 0x7C9F (show the recorded figures with the copy), 0xB530 (hide), the room-change clear found at B1. Not on 0x82ED, 0x8309, 0xA418, 0xA49A, 0xA76F (self-modified by 0x8283-0x828C and 0xA7A4).
- Memory plan: stubs in the 128 bytes at 0x5CBB the plain build already uses as its tail (never read or written in the recording); the printer buffer 0x5B00-0x5BFF is game data (0xB0EA reads it) and stays; hook bodies and the figure table in a Next bank paged in by the stub and paged back (no free 8K slot: mem.hook_page_slot_free false); IM 1, so a stub that pages slot 0 runs with DI.
- Pace start: 190-230:1
- Pace keys: X
- Pace pass: 0x7D1B
- Blitter evaluation: not used because the patterns come from 1-bit masked graphics the CPU expands (the blitter does not expand packed ZX bitmaps) and each figure is a few hundred bytes (lesson blitter-tiny-copies-cpu); the buffer copy 0x7C9F stays the game's own LDI run; no DMA job, so no core 3.03.00 DDMA gate this round.
- Default 1: met: every figure from 0xB288 (both callers) and the player from 0xAFFD (all eight entries) becomes a sprite.
- Default 2: met: scenery (scrolled by 0x8138), the HUD, score and text stay on the ULA through the game's own copier.
- Default 3: met: depth follows the game's draw order (later draw in front).
- Default 4: met: colour is what the original shows on the figure's cells (standing answer, colour differs / colour none).
- Default 5: met: sprites hidden at room changes, the menus and message windows (sites at B1).
- Owed (listed): the open call 0x9725 -> 0x86A1 stays as the original (attribute-only writer).
- Design asks: effects, see-through, outlines, colour differs, colour none, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## Lessons
- [local: Marsport's sprite X8 bit came from HL after HL was reused for the y sum in its own spr routine] failed: objects at x 248 and up showed at the left edge; the 2000-frame quick run had no object draw at all (the first comes after frame 10,000), a 40,000-frame scratch verify caught it (figure pixels with no sprite pixel, frame 10,387); cost one rebuild
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: the copier's last CALL wrapped by a stub] worked: the commit runs after the full copy because the site CALL now calls a stub that CALLs the copier, then the commit; 386 commits in 2000 frames, sprite layer equal to the live figures' visible pixels at every one
- [kb lesson.incremental-draw-engines: overlay over a masked back buffer] worked: with the drawers unchanged, each sprite pixel is a recorded data pixel ANDed with the buffer byte at the commit, so later draws stay in front with no depth table; the verify's model (the original's loop run over a zeroed buffer, then the screen's ink) agrees at every commit
- [deferred Open: reconsider when the B1 stage page has a Lessons section a game branch may add rows to] failed: the stub block went where A0/A1 said 128 bytes were never touched (0x5CBB); a `scan --range --writers` over the whole recording (855,112 frames, about 85 minutes) showed 0x5CBA-0x5CBC and 0x5CBF in use by the ROM's channel table, so the stubs moved to 0x5CC0 after the B1 check had passed; run the whole-recording scan of the stub range before the first build, not after
- [deferred Open: reconsider when the B1 stage page has a Lessons section a game branch may add rows to] process: a B1 quick run of 2000 frames can reach only part of the hook paths (here the player, never an object); run a longer scratch verify before the check and list what the quick window reached
- [local: Marsport's recording starts from another snapshot than the .z80 the build uses] failed: the whole-recording stub-range scan proved 0x5CC0 free for the recording only; the .z80 runs a BASIC line at 0x5CCB after its PAUSE, so the sprite build stopped in a ROM error in the B2 dry run while every verify passed (the verify replays the recording, the boot check stops at the start); earlier warning sign: the notes called the snapshot the recording's start state without comparing them; cost one rebuild
- [local: Marsport saves the buffer under each figure in a list at 0x7E90 and puts it back at 0xB530] worked: a buffer-range writer scan over the first 6000 frames named the masked stores 0xB0D0 and 0xB406 that the screen-writer table cannot show for a back-buffer game; the routine heads came from refs on the entries

## Open
- B1 stage page: the two B1 lessons above (whole-recording stub-range scan before the first build; list the hook kinds a 2000-frame quick window reaches) change its Steps text, which a game branch may not edit (lesson rows only, and that page has no Lessons section).

## Friction
- reuse: [none: no earlier game in the kb resembles this one]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: nothing done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card chosen at A1; own overlay design]

## Lesson use
- lesson.incremental-draw-engines: used (A1: a sprite per figure, hidden at the erase 0xB530 and room changes)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: drawers 0xB288 and 0xAFFD read with dis, erase 0xB530, scroller 0x8138; own overlay design, no card).
- 2026-12-21 stage B1 (hooks: 7 sites, RAM stubs at 0x5CC0 (moved from 0x5CBB by the whole-recording scan), hook page at slot 0; auto --quick 2000 both builds boot OK, verify IDENTICAL, 6 of 6 negatives; longer scratch verifies in RESUME.md).
