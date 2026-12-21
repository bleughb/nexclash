# Hudson Hawk (128K, Ocean 1991 flick-screen platform caper)

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 (verify, pace, look) in progress. Inputs: hudson_hawk.z80 sha256 fcb7f971630a, hudson_hawk.rzx sha256 a01b87d5c83f, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B2).

## Snapshot and start (0b)
128K; PC 40583 (0x9E87, inside the IM 2 handler's call); IM 2, DI, I = 0x80; SP 0x5CF6; border 7; 7FFD 0x1F (bank 7 at C000, shadow screen on show; BANKM says bank 0: saved mid bank swap, name 0xC000+ addresses by bank). Plain: hudson_hawk.nex: tail at 0x5B01 (128 bytes no instruction read or wrote over the recording); simulated boot: not run: nextboot.check models 48K start-up only.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: Hawk, guards, dogs and thrown items moving over one-colour scenery in a 192x128 play window). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 99414 frames surveyed; no open call below machine-played)
- Decision: suitable
- Snapshot code: 23 code bytes differ from the clean dump (Hudson Hawk (1991)(Ocean)(128K).z80): all are operands the game itself rewrites in play, not a trainer: 0x89A2 is the CALL target of 0x89A1 (the wait-for-key loop's callback slot), stored by `LD (0x89A2),HL` at 0x8932 (clean 0x893A, here 0x89B1 = a RET); 0x8FF1-0x9049 (22 bytes, every 4th) are the CP n operands of the CP n / RET C / INC B table, written by 0x8E22 during play (survey self-modifying list). Keep (the game rewrites them; no restore needed).

## Observations (basis; scope: this recording)
- observed: back buffer, block copy to the screen: 0x9ED7 (LDI run of 24) copies 80% of the pixel bytes from the buffer 0x6000-0x6D7F to the screen not on show; DOUBLE BUFFER: the shown screen flips (7FFD bit 3, OUT at 0x9ED4) in 3154 frames (bank 5 / 7 shown 7725 / 7276 frames). Buffer writers 0x9FFB, 0xA029 (under 0x9FC3), 0xA16E, 0xA050. Figure plotter leads: 0xA4A1 (XOR plotter, 3143 calls) and 0xA797 (masked / OR plotter, 6130 calls, from 0xA77D). Other copiers 0x8A9E, 0x8A2A (screen fills, 32-223 x 0-127); 0xBD85 attribute/HUD writer. Pacing: IM 2 (I=0x80, vector -> 0x8181, handler calls 0x9E87), 15000 interrupts in 15001 frames, pace frame-wait. R: LD A,R at 0xA1D0, no LD R,A. Clash CLEAR (3.6% of frames, worst 56 cells).
- inferred: figures are drawn into the hidden screen after the buffer copy (0xA4A1 / 0xA797 run under the same callers as 0x9ED7), so sprites commit at the 7FFD flip (lesson 128k-screen-bank-double-buffer).
- unknown: which plotter draws which figure, figure colours (the play area is one ink), whether the game reads back figure pixels, levels after mission 1 (recording: first 15000 frames surveyed). not yet (stage 1)

## Patch plan (STANDARD 4-5)
- Routine 0x9ED7: screen copier. Evidence: 0x9F05 LDI
- Routine 0xA585: figure plotter. Evidence: 0xA650 LD (DE),A
- Routine 0xA4A1: figure plotter. Evidence: 0xA650 LD (DE),A
- Routine 0xA797: figure plotter. Evidence: 0xA6A0 LD (DE),A
- Routine 0xA6E7: other. Evidence: 0xA788 LD (HL),C
- Routine 0x9EBC: other. Evidence: 0x9EC1 LD (0x70D3),A
- Render model (read with dis): a double-buffered 128K screen. Each pass of the main loop (0x8C2C EI / HALT, then 0x9EBC flips 7FFD bit 3 at 0x9ED4 and 0x9ED7 copies the clean play-area buffer 0x6000-0x6D7F with runs of 24 LDI into the screen NOT on show, 192x128 pixels at columns 4-27) is followed by the figures drawn on top of that copy: 0xA4A1 the hero (record 0x7107-0x710E, graphics in bank 6), 0xA6E7 walks 19 object records of 13 bytes at 0x6F00 (active flag, world x / y 16-bit, graphic) and calls 0xA797 (graphics in bank 4 or 6 by graphic number, tables 0x765B / 0x783B), 0xA3C8 one more object (0x70F9-0x70FC, bank 4). All enter one plot core at 0xA585: it pre-shifts the graphic and its mask into 0x5E00 (width, rows, then mask / graphic byte pairs; 0xA5D3 JR is the self-modified shift entry, operand written at 0xA5A8), pages bank 7 back (0xA627) and stores masked (AND mask, OR graphic) into the hidden screen at 0xA650, or mirrored through the 0x5D00 byte-reverse table at 0xA6A0; both loops clip to columns 4-27. The plotters write no attributes: the play area is one ink / paper per scene, so a figure takes the colour of the area it is in. 0xBD85 prints the score digits; HUD, lives hearts and energy bar are drawn by other code and stay on the ULA.
- Chosen: none: no shared card fits as it stands; own design below. Rejected: patch.ink-rectangle-sprites (render.paints_figure_attributes: the core writes pixels only, 0xA650 / 0xA6A0, no attribute store). Rejected: patch.xor-overlay-keep-ula (the core is masked AND/OR, not XOR; against the solid-sprite default). Rejected: patch.scratch-redirect, patch.attribute-shadow, patch.xor-shadow (excluded: mem.hook_page_slot_free false). Rejected: patch.pixel-ownership (the figures are redrawn every pass over a fresh buffer copy, nothing saves or overwrites figure bytes in between; settled at B1 by the hookdiff).
- Engine design (B1): one hardware sprite per plot-core call: a hook where the core has built 0x5E00 (0xA62C, after the bank 7 page) turns its mask / graphic pairs into a pattern (mask = transparent outside the figure; mirrored path through the same reverse table), its screen address DE gives x / y, and the clip to columns 4-27 becomes the sprite clip window over the play area. The two screen stores (0xA650, 0xA6A0) become same-length stores that leave the copied scenery byte (lesson.nop-stores-keep-timing), after B1 measures that no code reads figure pixels back (detect.gameplay-screen-readers); if a reader exists the ULA keeps the original pixels under the sprites. Sprites commit at the 7FFD flip (0x9ED4, lesson 128k-screen-bank-double-buffer): the set drawn into the hidden screen becomes visible with that screen. Banked graphics are read through the bank the core paged (bank 4 / 6), never by address alone. Sprites hide at the full-screen copiers 0x8A2A / 0x8A9E (screen changes, title) and outside play.
- Sprite look (owner rule 2026-12-21): every sprite solid inside its figure's mask, never see-through, no outlines; the ULA shows only outside the mask.
- Depth (owner rule): figures drawn later are in front: sprite numbers in the core's call order each pass (hero 0xA4A1, objects 0xA6E7, item 0xA3C8 as they run).
- Speed (owner rule): the hooks run at 28 MHz, padded to the original's time where the game times itself (frame HALT at 0x8C2D); patterns from a cache keyed by graphic number and mirror flag (graphics are fixed tables in banks 4 / 6); overall timing stays the original's.
- Defaults (A1 step 3): 1 every figure a sprite, from every caller of the core 0xA585 (0xA4A1, 0xA797, 0xA3C8); 2 scenery, HUD, score, lives, energy bar and text stay on the ULA; 3 depth: draw order, later in front; 4 colour: each figure's most common on-screen cell colour, one per figure type (the core writes no attributes); 5 sprites off on the title, menus and screen changes.
- Effects: anything drawn by other code than the core 0xA585 stays on the ULA as the original (standing answer).
- Blitter evaluation: not used in the first build because the figures become hardware sprites and the frame timing stays the original's; DDMA review (core 3.03.00): the 0x9ED7 buffer-to-hidden-screen copy (LDI runs, 66.5k T a pass) is the one DMA candidate if B2's pace needs it, with the LDI code as the no-blitter fallback.
- Design asks: effects, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

- Blitter evaluation: CPU: the plot hook (0.80 calls a frame mean over 6400 frames, 6 at worst; 11,671 T a call in 3.5 MHz time with the core's own remainder, 3,861 T over the original, run at 28 MHz) sends 128 pattern bytes a 16 x 16 tile to the pattern port, each byte computed from a mask and graphic nibble pair through four 256-byte tables, so there is no plain copy for a DMA (the blitter moves bytes, it does not expand bits); the flip hook (758 T) and the wipe hook (454 T) write NextRegs only, no block moves. The game's own 0x9ED7 buffer-to-screen copy (3,072 bytes a pass in 128 runs of 24 LDI, about 66.5k T) is the only block a DMA could move, but it is the game's own timing and a faster copy would run the game fast: kept on the CPU (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); no DMA job, so no core 3.03.00 DDMA gate.
- Default 1: met: every figure through the plot core 0xA585 (callers 0xA4A1 hero, 0xA797 objects from 0xA6E7, 0xA3C8 item) becomes sprites (16 x 16 tiles), 5,129 plots in 6400 frames, sprite pixels equal to the plotted figures at every one of 1,081 flips.
- Default 2: met: scenery, HUD, score, lives and energy bar stay on the ULA: the core's two screen stores became reads, no other screen byte changes (verify: memory identical at every hook).
- Default 3: met: depth follows the core's call order each pass (sprite numbers in plot order, later in front).
- Default 4: met: one colour a figure, the ink and paper of the hidden screen's cell at the figure's middle (the core writes no attributes; 17.6% of figure pixels sit in a cell of another colour, the figure's own colour is the cell it mostly stands in).
- Default 5: met: no sprite on the title and menus (no plots there), and at every wipe (0x89BE, room changes and deaths: the shown screen copied and wiped row by row for up to 55 frames with no flip) the shown sprites are hidden and the ones not shown yet dropped (hook e_hide; negative "sprites kept at a wipe" caught).
- Pace start: 395:3; 515:7; 535:6; 543:6; 617:9; 641:K; 654:I; 678:N; 742:N; 797:7; 819:6; 838:9; 855:8; 876:0; 924:Q; 933:A; 978:Y; 1160:5; 1274:0; 1350-1354:0
- Pace keys: 7,9
- Pace pass: 0x8C31
- Pace: hooks at 28 MHz. B2 made the plot hook faster: the per-pixel shift loop and the per-row multiply became a MUL once a tile and four 256-byte nibble tables in the alt ROM (two pattern bytes a nibble pair: ink where the graphic bit is set, the solid value where inside the mask), 8,495 -> 3,861 T over the original a plot (3.5 MHz time), worst frame 46,873 -> 20,628 T. The game paces itself by EI / HALT once a pass (about 4.4 frames a pass in play), so the extra time can cost a frame now and then.

## Build (B1)
- Hooks (asm/hudson_hawk_hooks.asm, alt ROM image 1 at 0x2800): e_plot at 0xA62C (JP over POP AF / LD HL,0x5E00, back at 0xA630): each 16 x 16 tile of the pair buffer becomes a 4-bit pattern in the sprite half no one sees (pixel 1 graphic bit, 2 + paper inside the mask, 0 outside), placed at x = (E / 8 + 2 tile) * 8 (mirror: (E / 8 - 1 - 2 tile) * 8 with X mirror), y = D + 16 tile row, not shown; palette offset = ink + 8 * bright of the hidden screen's cell at the figure's middle. e_commit at 0x9EBC (JP over LD A,(0x70D3), back at 0x9EBF): the sprites made since the last flip shown, the last flip's hidden, halves swapped (sprites 0-63 / 64-127 = patterns 0-63 / 64-127). Stores 0xA650 / 0xA6A0 LD (DE),A -> LD A,(DE) (7 T, same byte read; A reloaded before use).
- Hook RAM: 16 bytes at 0x5C00, zeroed by the build; no state page, so interrupts stay on in the hooks (the IM 2 handler's 7FFD write maps ROM over slots 0 / 1; the hooks are alt ROM and map nothing). Setup: sprite palette (16 offsets x ink + 8 papers), transparent index 0, clip window 32-223 x 0-127.
- Reader scan (whole recording, 99414 frames, 0x4000-0x57FF --writers): no game-logic reader of screen pixels. Readers are the core's own read-modify (0xA64C, 0xA68E) and screen-to-screen transition copies: 0x8A2A / 0x8A9E (wipe, LDIR 24-byte rows between banks), 0x89D7 (4-byte column copy), 0x81F9 (mirror through 0x5D00), 0x847A (clear). In the original those copies carry figure pixels; in the build they carry none while the last flip's sprites stay shown: a B2 picture check at room changes (hide at 0x8A2A / 0x8A9E if it looks wrong).
- Free RAM (same scan): 0x5B01-0x5CC7 never read, written or run (0x5B00 only written, 0x81D9); 0x7FFD-0x80FE untouched; lowest SP 0x5CC8.
- First verify (3000 frames): registers (R included), memory and speed identical at 1679 plots and 350 flips; sprite pixels and colours equal to the figures in the play area; unit cases at 4 speeds pass; negatives (sprites never shown, figures left on the screen, R not handed back, paper colour off by one, mirror ignored) caught.
- Not covered / for B2: 166 column bytes in 3000 frames that the core wraps onto another character row at the screen edge (figures 6+ bytes wide past column 31 or mirrored past column 0) are clipped by the sprites instead; 8% of figure pixels sit in a cell of another colour than the figure's middle cell (one colour a figure); hook cost 8495 T a plot over the original (worst frame +46873 T): pattern cache keyed by graphic for B2's pace.

## Open
- The survey's 128K slice crash (A0 lesson): the shared survey still needs its fix; this game ran it with a local preload only.
- B2: room-change wipes (0x8A2A / 0x8A9E) and the other screen copies show the last flip's sprites over figure-free copies; screen-edge wrap columns; one colour a figure; pace (pattern cache).

## Lessons
- [kb lesson.stream-4bit-patterns-no-buffer: mask and graphic nibble tables] worked: the plot hook's per-pixel shift loop and per-row multiply became a MUL once a tile and four 256-byte tables indexed by a mask nibble and a graphic nibble (two pattern bytes each: ink where the graphic bit is set, the solid value ANDed in where inside the mask), each byte OUT straight to 0x5B; extra time a plot 8,495 -> 3,861 T (3.5 MHz time), worst frame 46,873 -> 20,628 T, verify identical over 6400 frames; earlier warning sign: a hook loop that calls a routine per pixel.
- [kb lesson.other-screen-writers-hide-figures: a wipe with no flip in a double-buffered game] worked: the room-change and death wipes (0x89BE) copy the shown screen and wipe row by row for up to 55 frames without a flip, so the last flip's sprites stayed over the wiped screen and the next flip would have shown sprites made before the wipe; a hook at the wipe's first step hides the shown half and drops the unshown one; its negative control needs 6400 frames (the recording's first wipe with sprites shown is at frame 6251), so the engine runs that one negative longer than the others.
- [local: the pace start keys of this game's press-a-key screen] failed: the dry run never reached play with the recording's start keys and keys held straight after them: the screen after the menu waits for every key released (0xA1FD) and then a press (0xA206), and held keys from the end of the schedule kept it in the release loop; a release gap and one press of 0 at 1350-1354 before the held keys fixed it; cost three dry runs; earlier warning sign: the stuck PC in an IN A,(254) / CPL / AND 31 / JR NZ loop.
- [local: the engine's own tile loop, a register reused after a 16-bit load] failed: first verify showed sprite pixels missing and extra in tile columns past the first; the tile loop took the pair index from E after LD DE,pairs had overwritten it; evidence: a debug dump of the 0x303B selects and pattern bytes (pattern of a 2-pair figure all zero), cost one 3000-frame verify and three debug runs; earlier warning sign: a register reused across a 16-bit load in the same block.
- [kb lesson.7ffd-write-maps-rom-over-slot-1: hook RAM kept in game RAM instead] worked: no state page at slot 0 at all (16 bytes of hook RAM in game RAM the whole-recording scan proves untouched, sprites through NextReg 0x34-0x39 and ports 0x303B / 0x5B), so a 128K game whose IM 2 handler writes 7FFD keeps interrupts on in every hook with nothing to defer.
- [kb lesson.128k-screen-bank-double-buffer: sprites flipped with the screen] worked: double-buffered sprites without an attribute table: the sprite number equals the 4-bit pattern number, the hidden half is written with attribute 3 bit 7 clear during the pass, and the flip only rewrites NextReg 0x38 (visible bit) for the new half and clears it for the old.
- [kb lesson.paint-stop-find-readers: transition copies are readers too] process: a whole-recording reader scan before NOP-ing screen stores separates game-logic readers from screen-to-screen transition copies; the copies become a B2 picture check, not a reason to keep the stores.
- [deferred Open: reconsider when the 128K slice fix for the survey lands (toolkit fault log)] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (TypeError: slice on SkoolKit's paged Memory through simrun's wrapper, simrun.py:94); evidence run logs A0-a1-s1.log; cost one 15-minute survey re-run; earlier warning sign: any 128K snapshot (pagingtracer.Memory has no slices). Local uncommitted workaround in survey.py, logged as a toolkit fault.
- [none: stage 0 only ran the survey] worked: not yet (stage 0)

## Friction
- reuse: [none: nothing reused at stage 0]
- retries: [tool nexclash/survey.py] one survey re-run lost to the 128K slice crash (toolkit; not counted as an attempt)
- environment: [none: bulk batch_005, fresh clone of origin/main 9f53ef29]
- hand-rolled: [doc docs/BRIEFING.md §0. Environment (do not rediscover)] snapshot-code check by hand (SkoolKit Disassembler recipe, docs/BRIEFING.md) to read the 23 differing bytes
- scratch: [none: scratch scripts kept outside the repo, dropped]

## Technique use
- [none: no card or probe used this stage; the engine follows the model engine's structure]

## Lesson use
- lesson.rzx-embedded-snapshot-may-carry-patch: used

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage B1 (sites, hooks, engine, both builds booting, first verify).
