# thunderbirds (128K, Thunderbirds rescue platformer, back-buffer copy to screen)

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`

## Next session
Version 1.1, 2026-12-24: 1.0 crashed on a Next ("The page under the interrupt" below); the first 1.1 doubled the walking figure and ran too fast in play, too slow in the menu ("The copy and the beam").
Stage: 3 (build proved, emulator looks done). The stage-1 colour question is closed: owner's standard 2026-12-22, below.
Inputs: game.z80, rec.rzx (54,814 frames, whole of Mission 1), survey out_full; facts and sites in docs/sites/thunderbirds.json.
Start with: "The copy and the beam", then asm/thunderbirds_hooks.asm.
Open: a run on a real Next; the colours; animated scenery (rope, lifts) stays on the ULA; later missions.

## Snapshot and start (0b)
128K, 7FFD 0x10 (ROM 1, bank 0 at 0xC000, normal screen). PC 0x9304 in RAM (the game, not a loader snapshot; the BASIC lines are the tape loader's leftovers, USR 3 / 7 / 5). IM 2 vector 0xFCFF -> 0xFDFD -> 0x9303, DI at the snapshot, SP 0x606C, border 0. The ISR pages bank 6 into 0xC000 (OUT 7FFD 0x16) to call music at 0xC00C, then back to 0x10. Plain game.nex: no proven-safe tail location, converter default used, 128K boot not simulated (hardware test by the owner). Printer buffer 0x5B00 is read before written (2 bytes), so keep_printer_buffer and another tail place are needed.

## Suitability and coverage (stage 0)
Moving figures: yes. Pixel memory redrawn through 100% of the 100 s analysed; preview.png shows the play window (y 88-183) with a walking character, ladders, lifts and coloured scenery cells, over a red HUD panel. GATE: OK (every CALL site to the top plot routines in code that ran was reached; 0xFD91 shows 3/4 CALL sites in its row but the GATE line is OK). No desync warning. Exit met: yes. Recording is a human recording, 5001 frames, first rooms only.

## Observations (basis; scope: this recording)
- observed: back buffer with block copy: 0xFD91 copies 3072 bytes from 0xE000 (96 rows of 32) to the screen from 0x4860 with LDI, 90% of all pixel writes, 1765 calls, about 61k T each; called once per frame from the main loop at 0xD999 (also via 0xAF07, 0x9F96).
- observed: 0xB000 is a masked 16-pixel plotter (AND/OR through a second buffer 0x1000 above, IX = graphic record, 288 T median) writing into the buffer at 0xB034 / 0xB042 / 0xB062; 0xB067 / 0xB097 are 6-row 4-byte-wide block copiers into 0x5C91.
- observed: the main frame at 0xD990 calls 0xEC00, 0xFD91, 0xA166, 0xDB32, 0xDBB7, 0x9356, 0xDB16, 0xC935, 0x97F8, 0xDAD5, 0xAEFE, 0xAD7F, 0xA20F, 0xA2B0, 0xA521; the ISR calls 0xAE53 each frame (4987 interrupts in 5001 frames).
- observed: 0xAEA2 (tiny 16x8 draws at y 56-63) and 0xA220 / 0xA521 (HUD windows at y 16-55) are HUD pieces on the ULA; 0xE38D is the ROM-font style text printer (8x8, from 0x3C00) and 0xE35F writes text attributes; it also draws in y 96-183 (message screens).
- observed: play-area colour is per cell: attributes are written by 0xDBE9 / 0xECB0 (a few thousand writes, room redraws) not by the figure plotters; the real-colour preview shows cyan/yellow/green scenery on black, the character carries the cell's ink (clash).
- inferred: the scenery is drawn to the buffer by 0xB000 from a tile/cell map and figures are composed over it with the same masked plotter, then 0xFD91 copies the whole window (no pixel-ownership separation yet).
- unknown: exec.game_reads_r, render.paints_figure_attributes, render.composition.xor, sprite working set, who reads the buffer (collision), where figures are composed (which of the 0xB000 callers 0xAF33 / 0xAF6A / 0xAF72 / 0xAF7C / 0xAFBC / 0xAFC2 are figures).

## Patch plan (STANDARD 4-5)
- Routine 0xB000: figure plotter. Evidence: 0xB034 LD (HL),A (as at 0xB042 and 0xB062: the figure goes into the buffer)
- Routine 0xFD91: screen copier. Evidence: 0xFD9E LDI
- Chosen: detect.buffer-layout-producer (render.target.back_buffer true; find the producer of 0xE000 before the copy), patch.ink-rectangle-sprites (figure over cell-coloured scenery; deferred predicates render.paints_figure_attributes, design.no_figure_clash to probe in stage 2), patch.pixel-ownership (scenery and figures share one buffer; deferred screen.other_writers_change_figure_bits to probe in stage 2).
- Rejected: patch.scratch-redirect, patch.xor-shadow, patch.attribute-shadow, patch.runtime-colour-map (mem.hook_page_slot_free is false, measured by the survey); patch.xor-overlay-keep-ula (no XOR composition: the plotter ANDs/ORs, untested for unlisted callers).
- Blitter evaluation: not evaluated in this conversion (the notes record no blitter costing; hook cost is a CPU-side model) (docs/DDMA.md).

## Feasibility (3d, summary)
Difficulty 3 (unknown engine, one composer and copier, 128K paging). Worth converting: clear moving figures over per-cell colour. Processor bound; the pass's cost is in "The copy and the beam".

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the Thunderbirds characters seen walking, climbing ladders and riding lifts; other callers of the masked plotter 0xB000 still to be separated from scenery tiles.
2. Scenery, HUD, score and text stay on the ULA: the red HUD panel, the screen windows (0xAEA2, 0xA220, 0xA521) and the text printer (0xE38D) messages.
3. Depth: the game's own rule: none known.
4. Colours: the figure's own; one with none: ask: the character appears to take the cell's ink, so ask whether one colour, one per character or a sheet for recolour.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: text message screens drawn by 0xE38D at y 96-183 (e.g. BRAINS, ARE GO!, THIS LIFT APPEARS) and the first-frame map screen.
Also: the recording covers only the first rooms; ask for a recording through every room, each rescue character, and the message screens; keyboard controls.

## Design (stage 2)
128K answer (measured): a real 128K game, but only for AY music. The handler pages bank 6 at 0xC000 (OUT 0x7FFD 0x16, back to 0x10) every frame, 54,737 times; the ROM stays ROM 1 and there is no other paging write, so no 128K ROM code runs and the boot check needs no Next ROM reference. Mission 1 only (Grandslam 1989, Gerry Anderson 1989); later missions load separately and are not analysed.
- observed: figure pass 0xAEFE (main loop 0xD9C8, 20,734 calls; equipment menu 0xC659, 0xC6CA): save-under 0xB067, plot six records 0xAF0B, window copy 0xFD91, restore 0xB097. Records at 0xB10D, 4 bytes (x, y, id with flip bit 7, type): type 0 = 24x24 body (0xB125 + id*72), else 16x16 head or item (0xBF35 + id*32). Slots 0+1 and 2+3 are character body + head, 4+5 objects.
- observed: the plot stores ink already ANDed with the game's own depth map (0xF000 plane), so figures hide behind foreground scenery by the game's rule. Stores at 0xB034, 0xB042, 0xB062 (every figure store of the recording, about 2.0M, 2.0M, 0.58M).
- observed: figures never write attributes (play-window attributes come only from room redraws and the water routine). Readers of the buffer and depth map are the plotter, copier, save/restore and scenery blitters; none reads figure pixels back as a collision test. Blocker: no. No attribute shadow needed.
- observed: pacing is CPU bound (no HALT, no floating-bus read in play); about 2.6 frames per main-loop pass. Hook time becomes slowdown unless a pace limiter is used.
- design (1.1 changed the order, see "The copy and the beam"): leave the original plot running (the ULA keeps the cell-coloured figure ink); the three store hooks note each store into a per-slot ink plane; after the window copy the pass hook publishes 16x16 sprites over exactly those ink pixels in one colour per figure type; the visible clash goes because the sprite covers the figure's ink pixels and the cell colours under and beside it are untouched. Sprites off in the equipment menu (return address test), at room rebuild 0xEC00 and at the non-pass copier callers.
- peak: bodies 4 sprites each, heads and items 1; at most 6 slots per pass, about 14 to 16 sprites at the worst case (18 by 24x24 boxes) against 128 sprites and 105 per line (docs/LEARNINGS.md); a pattern cache is needed (64 8-bit patterns).
- inferred: collision is table based (no reader of figure pixels found in the recording); not formally excluded for paths the recording never ran.
- Colours: characters bright cyan, the original's (to 1.1: white), objects (ids 43-49 and small items) bright yellow.
- Animated scenery (rope column 0xCD2B, lift and door tiles 0xCB8A) stays on the ULA; flag to the owner.

## Not covered
Later missions (separate loads, password RECOVERY), pause, game-over, password screens beyond the recording, the AY detect routine at 0xF03E (never ran), right-edge wrap pixels of figures at x near 248, a real Next run of the start-up tail.

## The page under the interrupt (1.1, 2026-12-24)
- 1.0, seen on JNext, default build: it crashes in play; the plain build plays. Traced: an interrupt comes at 0x2302, in the hook page (24 in slot 1). The game's handler writes port 0x7FFD at 0x9312 (its music lies in bank 6), and on the Next that write puts the ROM back into slots 0 and 1. The handler returns to 0x2305: the ROM there, not the hook. The Next model of the checks did not do this to the slots, so the whole replay passed.
- 1.1: the interrupt vector's JP goes to a veneer (v_int). It reads slot 1's page and the selected NextReg number, calls the game's handler, and puts both back. No interrupt is lost or late: about 230 T more on each. The other hooks are as before; their data moved up by 128 bytes to make room.
- Checked by a unit case (an interrupt with the hook page in slot 1 and with the ROM there; the handler leaves the ROM in slot 1, as the machine does) and a negative control (the page not put back). The page gate of the free run names 1.0 and is silent on 1.1. Full verify of 1.1: 54,814 frames, passed.
- JNext from a cold start with keys, about 5,900 frames: 1.0 drops into BASIC, 1.1 plays like the plain build.
- Pace: see the next section.

## The copy and the beam (1.1, 2026-12-24)
- Seen by a tester in the first 1.1 (build 704c232e), on both emulators: the walking man stands twice for single frames, his white sprite at one place, the Spectrum's own pixels in the cell colours beside it. Measured on the build: the window copy takes 31 lines, and the sprites changed 62 lines apart from it (the planes and patterns were made in between). When the beam passed the figure in that time the frame was wrong: the times named all 85 faulty frames of 770.
- Now the copier's hook does it in this order: patterns into the set not shown; with the beam on lines 72 to 183 wait for line 184; attributes; copy, at 28 MHz, ahead of the beam's next pass. Every caller of the copier goes this way, so a room change takes the sprites off with the old picture.
- Pace: the pass's window no longer scales its own clock by K = 6.5. The copy gains 9.8 (its LDIs lose the contended memory's waits), so a K window ran the pass short: 1.16 in play. The time is counted instead from what the pass did: the copy 60,080 T, the fixed part 5,900, a body 12,940, a head or item 9,590, a shifted store 427 less 23 for each pixel of its shift, an unshifted store 171 (least squares over the 20,884 passes of the recording, interrupts left out, 2,600 T of spread a pass). The number is the same on every machine, whatever 28 MHz is worth there.
- The interrupt's handler (4,500 to 11,700 T with music and message) runs at the game's own speed inside a window and is left out of it.
- The equipment menu's passes and the copies outside a pass take the same window. Before, the menu's store hooks ran at 3.5 MHz: 0.80.
- The checks' clock lost a whole frame when a copy with the handler in it lasted longer than one, so the model's -0.1% was no proof. It counts the recording's frames now.
- The veneers grew from 165 to 184 bytes (0x386E-0x3925): the noise of the sound routine at 0xD880, which plays the ROM's bytes, differs in those bytes as before. The record's accepted span follows; a first full verify named the 19 new bytes.
- Pace on JNext at equal passes against the plain build: play 1.002 (3,160 passes; the hundreds between 0.999 and 1.009), the menu's first 500 passes 0.98 to 1.005; before 1.16 and 0.79 to 0.81. The emulator meter: 1.004 over 600 updates, busy third 1.005.
- Seen frame by frame on two emulators, the figures' colours marked in the palette and the same run without sprites beside it (a sprite pixel over a dark screen pixel, or a figure pixel without a sprite, is a fault): 1,001 frames of a walking man 0 faulty, the first 1.1 had 112; about 8,400 more on one emulator (rooms, both agents, pause, quit, a lost game, menu, second game) 0. On JNext 2 of 2,950 frames show 1 and 4 pixels of one row a frame off; the plain build shows them there as well (4 of 1,000).

## Lessons
- [local: Thunderbirds figures take the cell's bright cyan] failed: 1.0 drew the characters dark white; the original has them bright cyan. 1.2: cyan.
- [kb lesson.back-buffer-copy-and-sprite-commit-timing: how to measure it] failed: patterns made between the copy and the attributes put the two 62 lines apart; every check compared finished passes and passed. The verify now times each screen row's first write and the attribute writes against the beam (`exposed`), with a build without the wait as its control.
- [kb lesson.pace-windows-by-displaced-work: counted, not scaled] worked: the pass's original time counted from its stores and figures (fitted over the whole recording) holds the pace on two emulators and the model at once; one K for a contended copy and a plot cannot.
- [local: the clock of this verifier] failed: it took a frame for passed only when the T count fell, and a copy of 60,000 T with a handler of 9,000 outlasts a frame. Use the replay's own frame count.
- [local: the 0xE000 range holds both the copy source and text-printer code in this snapshot] failed: a range scan of the buffer address range mixed the buffer with code in the same span; fixed by naming the bank in the scan and deferring the producer check. Sign: a scan hit with code-looking bytes.
- [local: a 128K figure game whose ink is stored through three plotter store sites] worked: hooking the store, not the plotter entry, catches every caller and keeps the depth rule; the original plot runs unchanged so every screen byte stays the original's (the verify proves screen == buffer after each copy).
- [deferred Open: reconsider when another store-site game is converted] failed: a speed-switching hook per store costs about 26% pace; one 28 MHz window for the pass with K scaling the hooks' own time read +84% on the first replay. Since 1.1 the window's length is counted instead ("The copy and the beam"). Warning sign: any code inside a K window that is not the original's.
- [deferred Open: reconsider when a game has a store site and a cheaper capture point] worked: the capture point is the store itself (the depth-masked ink exists only in a register at B034/B042/B062, not in the buffer afterwards), logged as (buffer address, ink, record) per store and laid out in per-slot planes after the copy.
- [local: the Thunderbirds start-up tail] worked: a whole-recording access scan (scratch p5.py, now tools/probes) found a 1605-byte span the 54,814-frame recording never reads, writes or runs; the tail went to 0x8A32. The default tail address overwrites live game bytes, and 0x5B00 is read before it is written.
- [deferred Open: reconsider when the pace-meter docs are next edited] failed: 0 updates: two JNext runs shared ONE card image.
- [deferred Open: reconsider when the survey is next refreshed] worked: one write to port 0x303B selects the sprite index (bits 6:0) and the pattern slot (bits 5:0, bit 7 = half) together, so an index select after a pattern select is a plain index; the survey was silent on this and the model's pattern-upload check depends on it.
- [deferred Open: reconsider when a second game needs a free-span scan] worked: the free-span scan (nexclash.memscan.Scanner over the whole recording, run through simrun) answers "is this span ever touched" for any game with a recording; the 14-line driver script was dropped (hard-coded spans and input paths), the scanner is the reusable part.
- [doc docs/NEXT_REGISTERS.md §NextRegs (write with NEXTREG; read by selecting via 0x243B, then reading 0x253B)] worked: 4-bit sprite transparency with palette offset 1 (index 0x10 for a clear pixel) relies on NextReg 0x4B comparing the low nibble only; this is documented in docs/LEARNINGS.md and NEXT_REGISTERS.md, so no new lesson; hardware run still owed.
- [deferred Open: reconsider when a figure game with overlapping figures is verified] failed: the first verify found two real faults the design review missed: attribute writes interleaved with pattern uploads (678 cases: the burst rule) and a later figure's silhouette clearing an earlier figure's ink, leaving stray sprite pixels (13 cases). Fixes: stage the attributes and write them in one burst; AND each logged ink with the final buffer byte; cut slots last-drawn-first so later figures are in front. Warning sign: an independent expected-pixel set from the original's own stores was the only thing that showed it.
- [deferred Open: reconsider when another game reports ink outside its buffer] worked: wrapped head ink (address >= EC00, a head with y=254) is counted not failed: the game's save/restore undoes it and it is outside the window, which the sprite layer clips.

- [deferred Open: reconsider when a game with a per-pass log is converted] failed: the log was sized at 255 entries (a byte counter) from the first 14,000 frames; the whole recording has 560 of 20,884 passes with 256-301 ink stores, and the first full replay died with a byte overflow in the verifier's own model. Fix: 320 entries, the pointer's high byte as the full test, the entry count derived from the pointer. Warning sign: the builder's note "384 stores max" counted all stores, not noted ones, and no whole-recording histogram was taken before sizing. Take the per-pass maximum over the WHOLE recording before fixing a buffer size.
- [deferred Open: reconsider when a figure plotter writes across a row end] failed: 2 passes in 20,734 (frames 37190 and 37317) had figure bytes wrapped past the right edge into column 0 of the next row (the original game draws them there too). The box-based plane drops them, so those pixels stay in the cell colour, never white or yellow; the screen itself is the original's. Not fixed: a wrapped byte needs a second plane at the left edge with its own colour. The verify now classes them (a byte whose column is left of the figure's first column) and counts them (about 400 pixels in the recording); a synthetic case reaches the path. Hardware risk: a 1-row column of 8 pixels at the left edge in the wrong colour for one pass.
- [deferred Open: reconsider when the rom_paths check is next edited] failed: the first full verify passed the replay but the ROM paths check flagged the hook veneers at 0x386E: the 128K ROM 1 keypad code lives there and a sound routine at 0xD880 reads ROM bytes as a noise waveform. A veneer span in the "free" 48K ROM area is only free for a game that never reads 0x386E-0x3CFF as data. Fix: the alt ROM image keeps the real ROM 1 bytes there except the 133 veneer bytes; those are accepted in the record's rom_paths_known (inferred from the loop's shape: read as a waveform, no value tested). Probe the recording's ROM data reads first.
- [deferred Open: reconsider when a verify's expected set is written] worked: an expected-pixel set derived only from the original's own stores (ink, address, record), compared with the sprite layer from the model's attribute and pattern writes at every pass, found four real faults the unit cases and the review missed (burst, later-figure clear, log overflow, right-edge wrap) over 3.9 million figure pixels.
- [deferred Open: reconsider when the batch brief is next edited] process: three faults showed only at the full verify's end; take per-pass maxima and a ROM-read listing over the whole recording first.

## Design changes
- Store hooks first costed per store; changed to hooks inside one 28 MHz window after the first replay showed +84% pace. The attribute write moved from per-tile to one staged burst, and slots are cut last-drawn-first. 1.1: sprites and copy together, the window's length counted.

## Emulator checks (their settings)
- Pace start: 115-167:0; 180-200:Y; 330-337:X; 378-407:ENTER; 558-565:X; 606-635:ENTER; 786-793:X; 834-863:ENTER; 1014-1021:X; 1062-1091:ENTER
- Pace keys: X,Z
- Pace pass: 0xD9C8
- See-through effect: no: the plot clears a body's outline out of the scenery and ORs the ink in, both cut by the depth map (0xB02A to 0xB034)
- Figure colours: fixed: characters (body numbers 0-42, heads; both agents) bright cyan; objects (body numbers 43-49: the waiting miner, vehicles, crate, stalactite) yellow; the miner's: agent choice, change later
- Player colour: game ink 5, bright 1: the play window's blank cells are bright cyan in every room (108 of 110 screens, 2026-12-26) and he takes the cell's ink; one fixed colour, the black surround kept
- Figure outline: none: the plot's own mask leaves the outline black on the screen under the sprites
- Figure mask: none
- Default 1: met: all three stores of the plotter are hooked (every caller in play); the verify finds every figure pixel under a sprite
- Default 2: met: the hooks write no screen byte and no colour cell; the verify compares all RAM
- Default 3: met: the last figure drawn has the lowest sprite numbers; the ink is cut by the game's depth map
- Default 4: met: one fixed colour a figure in every pose, the characters bright cyan
- Default 5: not covered: the equipment menu shows no sprite (hide_all); in the pause the figures stay, as in the original

## Results
- Full replay of the recording (54,814 frames, 20,884 passes, 20,734 main): registers, 13.0 billion RAM bytes, MMU, ports and the attribute-burst rule identical to the original at every hook run; 3,892,851 figure pixels in the sprite layer equal the pixels the original's own stores drew, in the figure's colour (white characters, yellow objects); no colour cell written by a figure pass; the screen equals the buffer after every copy. Most sprites on show: 19.
- Pace (model, contention and interrupts of the replay counted): +1.23% over 20,734 passes of play, +0.87% over 150 of the menu, against the 2% limit. No screen row shows new pixels under old sprites at any of the 20,879 sprite changes.
- Unit cases: every store and copy hook at four clocks, menu hides, the window at four speeds, eight synthetic passes (no ink, right edge, object colour, later figure clears, two overlaps, wrap, 24 sprites), a full log, the copy with the beam at 12 places of the frame, an interrupt with and without a window. 14 negative controls, all caught.
- Not covered: later missions; wrapped right-edge pixels keep the cell colour; hardware colours and pace.

## Open
- Hardware: a run on a board, the colours, the wrapped right-edge pixels.

## Friction
- reuse: [none: survey reused]
- retries: [local: causes verifier-mistake (log sized from a short range, killed the first full run), design-change (K-window debt and attribute burst, see Design changes), environment (the builder's 0-updates was one shared card image, a pace-meter set-up fault); five full-verify runs in all, each failure is in a failed lesson]
- environment: [none: nothing new]
- hand-rolled: [none: disassembly with sna2skool]
- scratch: [local: probes p5.py, prof.py, prof2.py (free-span driver, two stack/time profilers) were dropped: hard-coded input paths and spans, their answers are in the Lessons and the verify's own counters]

## Technique use
- patch.pixel-ownership: used: the figure pixels are known from the original's own stores (ink and buffer address), not from an owner map; the verify's independent expected-pixel set is this card's check
- patch.pace-limiter: helped: the K window with debt accounting brought the pace penalty from +84% to under 0.1% in the model (see Lessons)

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 24 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 26 tool calls.
- 2026-12-13 stage 2 (analysis, design and sites table (no build)): about 2 h, about 90 tool calls, 1 user round, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 3 (build, verify, record, lessons and PR (finisher)): about 6 h, about 400 tool calls, 4 retries (design-change, environment, verifier-mistake).
- 2026-12-26 1.2: the characters bright cyan, as in the original.
