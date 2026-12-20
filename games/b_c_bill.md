# b_c_bill (48K, stone-age platform game with XOR figures drawn from an interrupt queue)

Techniques: `patch.xor-overlay-keep-ula`, `patch.virtual-read`

## Next session
Stage: B2 full verifier (whole recording, 45,289 frames, IDENTICAL; 9 negative controls caught; visible colour cells pass; quick 20,000 selftest passes). Start with: the B2 stage check (`runner check`): it stopped in the pace dry run on the build (a toolkit fault, not this game's), then the pace report and the look.

## Snapshot and start (0b)
48K; PC 53307 (0xD03B); IM 1, DI, I = 0x3F; up to 32 bytes below the interrupted SP; border 0. Plain: game.nex: tail restore at 0x5B00 since B2 (B1 had it at 0x5EE4, which the walking read reads at frame 16,278); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
The snapshot stops in the weapon-choice key scan (PC 0xD03B, RAM). The game switches itself to IM 2 (I = 0xFE, vector 0xFEFF, entry 0xFDFD) when play starts. The printer buffer is read before the game writes it (first 0x5B13, by 0xD8FF): the build needs `keep_printer_buffer` and its tail cannot go at 0x5B00.

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 95% of the 300 s analysed; XOR plotters 0xD9B7, 0xD9B2, 0xD9A1, 0xD99B, all called from 0xDC59). GATE: CHECK - 5 CALL site(s) to 0xD91A (attribute painter), in code that ran, were never reached in the first 15,000 frames.
- Open call 50300 -> 55578 (0xC47C -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 7 bytes away at 50293 (0xC475); prompts answered: 156. Disposition: entry: 0xC477 LD A,50 / 0xC479 LD DE,0x2010 / 0xC47C CALL 0xD91A, the same A = ink and DE = size arguments as the other painter calls; every cell store of 0xD91A goes through 0xD95A EX AF,AF' / LD A,(HL) / AND 248, which is hooked (local.paint.cell), so this call is covered; reached over the whole recording (A1 census)
- Open call 50877 -> 55578 (0xC6BD -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 3 bytes away at 50880 (0xC6C0); prompts answered: 156. Disposition: entry: 0xC6B8 LD DE,0x1010 / 0xC6BB LD A,48 / 0xC6BD CALL 0xD91A, the same A = ink and DE = size arguments as the other painter calls; every cell store of 0xD91A goes through 0xD95A EX AF,AF' / LD A,(HL) / AND 248, which is hooked (local.paint.cell), so this call is covered; reached over the whole recording (A1 census)
- Open call 50902 -> 55578 (0xC6D6 -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 3 bytes away at 50905 (0xC6D9); prompts answered: 156. Disposition: entry: 0xC6D1 LD DE,0x1010 / 0xC6D4 LD A,48 / 0xC6D6 CALL 0xD91A, the same A = ink and DE = size arguments as the other painter calls; every cell store of 0xD91A goes through 0xD95A EX AF,AF' / LD A,(HL) / AND 248, which is hooked (local.paint.cell), so this call is covered; reached over the whole recording (A1 census)
- Open call 50927 -> 55578 (0xC6EF -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 3 bytes away at 50930 (0xC6F2); prompts answered: 156. Disposition: entry: 0xC6EA LD DE,0x1010 / 0xC6ED LD A,48 / 0xC6EF CALL 0xD91A, the same A = ink and DE = size arguments as the other painter calls; every cell store of 0xD91A goes through 0xD95A EX AF,AF' / LD A,(HL) / AND 248, which is hooked (local.paint.cell), so this call is covered; reached over the whole recording (A1 census)
- Open call 50950 -> 55578 (0xC706 -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 4 bytes away at 50954 (0xC70A); prompts answered: 156. Disposition: entry: 0xC701 LD DE,0x1010 / 0xC704 LD A,48 / 0xC706 CALL 0xD91A, the same A = ink and DE = size arguments as the other painter calls; every cell store of 0xD91A goes through 0xD95A EX AF,AF' / LD A,(HL) / AND 248, which is hooked (local.paint.cell), so this call is covered; reached over the whole recording (A1 census)
- Machine-played calls: 0
- Decision: suitable

## Observations (basis; scope: this recording, first 15,000 frames of 45,288, survey)
- observed: XOR figure plotters 0xD9B7 (2,060,856 pixel writes), 0xD9B2 (1,179,792), 0xD9A1 (473,280), 0xD99B (111,424), each called only from 0xDC59; they read the screen byte before storing it (read-modify-write at 0xDA18-0xDA20, 0xDA66-0xDA6E, 0xDADD-0xDAE9, 0xDB40-0xDB4C).
- observed: attribute painter 0xD91A (789,592 attribute writes, 35,289 calls, 15 of 21 CALL sites reached) reads and rewrites each cell (0xD95B/0xD960 read, 0xD95E/0xD961 write); 0xBC8E writes 187,224 attribute bytes (blurred by the main loop's shadow stack, T max over 20 frames).
- observed: other screen writers: 0xC9EF (39,310), 0xD58E (22,928), 0xD581 (2,866), 0xC9D5 (2,930) writes.
- observed: a reader that is not a plotter: 0xD8FF read 177 screen bytes in 15,000 frames, and also the printer buffer and system-variable area (0x5B13, 0x5B90, 0x5BD9, 0x5C2F, ...) before any write: an address that walks through memory, not a screen reader.
- observed: pacing frame-wait; 12,422 interrupts accepted in 15,001 frames (IM 2 handler at 0xFDFD for 12,418), 3 handlers did not return before the next interrupt; the handler uses the alternate set, AF' and up to 32 bytes of stack; R is not read by the game (exec.game_reads_r false).
- observed: self-modifying code: 87 bytes of run instructions written during play (51 opcode, 36 operand), including 0xD956+1 and 0xD958+1 in the painter (set by 0xD94C, 0xD91F) and 0xD9F4+1, 0xD9F7+1/2 in the plotter path.
- observed: clash measure 26.2% of frames show a cell repainted over another ink's pixels (worst 179 cells in a frame).
- inferred: 0xD8FF is the random routine's read (a lead from earlier analysis, not re-measured here): if it reads figure pixels or painted cells, dropping the paint changes the random numbers and so the play.
- measured at A1 over the whole recording: the 5 open painter sites are reached (771, 810, 728, 104, 104 calls); the walking read sees painted attributes (20 of 57 attribute reads) and plotter-changed pixels (336 of 499 pixel reads).
- unknown: what the 5 formerly unreached painter sites draw; the figure peak.

## B1 build (2026-12-20, Claude claude-opus-5-5)
- Hooks (docs/sites/b_c_bill.json, asm/b_c_bill_hooks.asm): painter cell store 0xD95A (into the hidden copy only), walker read 0xD8FF (hidden copy for colour cells, hooklib.vread for patched bytes), the other colour writers 0xC9D5, 0xC9EF, 0xD581 (ULA and hidden copy), the queue's figure call 0xB7B7 (toggle a sprite slot), the whole-screen draw 0xC9BC (free every slot).
- Placement: hooks and the virtual read's table in alt ROM image 1 (0x386E-0x3CFF); hidden copy, figure table and the toggle code in Next page 25, mapped at slot 0 only inside a hook with interrupts off. Start-up tail at 0x5EE4 (no writer over the whole recording); printer buffer kept.
- The A1 note "the first at frame 19,836" was a misreading: 19,836 (0x4D7C) is the ADDRESS of the first changed read at frame 826. Measured here: the first walker read of a painted colour cell is at frame 2,215, the first walker read of a patched byte at frame 755; the virtual-read-removed control fails at frame 755.
- The decoder's address step 0xCA09 drops its caller's return (POP AF / RET) when DE reaches the end of the colour file and returns to the decoder's caller: the RLE hooks push the game's own return address and JP to it.
- Remaining mismatches (not failures): figure toggles with no sprite, 919 of 1,695 in the first 1,200 frames. Cause: figures wiped by writers with no XOR erase (the decoder 0xC9D5/0xC9EF, a fill at 0xD58E, a second plotter 0xDB41-0xDB4D) leave their keys in the 20 slots, which then stay full; those figures keep the cell's background colour (their pixels are still the game's XOR pixels).
- Not hooked (risk): 0xD6B8, a colour read in code the game writes at run time (2 reads over the whole recording).

## B2 full verifier (2026-12-20, Claude claude-opus-5-5)
- Whole recording (45,289 frames, one segment): IDENTICAL. 166,295 figure toggles, every one shown or hidden on its sprites (83,181 shown, 11,175,269 sprite pixels compared); 1,403,836 painter, 119,128 mirror, 5,371 walker and 8 whole-screen hook runs compared (registers, memory, colour writes, interrupt state, speed, slot 0); the hidden copy equals the original's colours in all 41,651 frames that end outside a patched span.
- Figure-slot leak (B1: 919 of 1,695 toggles with no sprite in frames 0-1,200), measured causes: (1) the verifier skipped plots made by interrupts that came inside another hook's span (4,552 over the recording; 304 in the first 9,219): its toggle model lost parity and the keys piled up; (2) 20 slots of 6 sprites were below the recording's peak of 24 open figures (3 of them need more than 2 sprites, 41 sprites at most); (3) the 0xD9A7 entry had no shape. B1's cause was wrong: a parity count on the original (a key set toggled at each plot, cleared at the whole-screen draw) finds no write by the decoder (0xC9D5/0xC9EF), the tile copy (0xD58E) or any other non-XOR writer inside an open figure over the whole recording, and 0xDB41-0xDB4D is the 24 px plotter's own XOR store (right-shift path of 0xDA7B, reached through the dispatcher), not another writer. So no writer hook frees slots: there is nothing to free, and a negative control that drops freeing would never be reached.
- Fixed: the verifier checks a figure toggle that comes inside another hook's span on its own (the build's hooks run with interrupts on too); the table has 6 big slots (6 sprites) and 26 small slots (2 sprites), 88 sprites, a figure needing at most 2 sprites takes a small slot first; local.plot.e32x16 (0xD9A7: PUSH AF / LD A,16 / JP 0xDB5D, four graphic bytes a row, INC DE x4, five screen bytes XORed) is 32 x 16, two sprite columns (bytes 0-1, 2-3); first plotted at frame 38,476, 1,549 plots. A 16 px figure's sprites stack in one column.
- Fixed: the walker reads the stack below SP (stale bytes; frames 5,886 and 8,813: 0xEFA0, 7 bytes below SP): e_vread pushed before reading, so it read its own pushes. It now reads the live byte first; at or above VHI (0xE000, no patched byte there, the engine checks) that byte is the answer.
- Fixed (verifier): an isolated event ran LD A,I inside the interrupt-accept window (T near the frame end), where the simulator gives P/V = 0 twice because no handler runs between the hook's two reads; the event machines now run with that window off (as other engines' isolated events do).
- Fixed (start-up tail): the walker reads the tail's place too (0x5EFE at frame 16,278, the stage check's rom_paths over 20,000 frames: B1's quick 2,000 frames never got there), so a tail left at 0x5EE4 changed the random numbers in both builds. Both builds now use the tail restore (card patch.tail-restore): temporary at 0x5B00, put back from the alt ROM before the game's first instruction, so every RAM byte is the snapshot's at the start; the virtual read's 0xFF source moves past the restore code and the table no longer lists the tail.
- 0xD6B8 (an ADD A,(HL) in font bytes, reached when the game runs from zeroed bytes at 0xD690 into the font, frames 43,766 and 44,437, HL = 0x5959): harmless over the recording: both colour reads outside the hooks see the build's ULA byte equal to the original's (the verifier fails any read that differs). Not hooked; a risk only where a painted cell is read there.
- Visible colour (visiblecheck.report): method every frame, each ULA colour cell against the background (the original's colours without the painter's writes); 31,987,968 cells checked; 0 cells still holding a figure colour; the original had 4,964,052 (the painter's figure colours over room cells).
- Negative controls (9, each caught): painter store skipped (frame 715), walker reads the ULA cell (2,215), attribute writer not mirrored (424), erase leaves sprites (747), left pixel lost (716), whole-screen draw leaves sprites (units), small slots never used (716), 32 px figures lose their fourth byte (units: a 32 px plot built from a captured state, as the recording reaches it only at frame 38,476), virtual read removed (755).
- Pace (replay, simulator T; the figure hook runs at 28 MHz, the others at the game's speed): figure 3.67 calls a frame (worst 16), 15,330 T a call (worst 85,051), 113 pattern bytes a call (worst 768); painter 31.0 a frame (worst 276), 221 T; mirror 2.63 a frame (worst 820), 220 T (worst 8,916); walker 0.12 a frame (worst 50), 2,660 T; whole-screen draw 8 calls, 14,476 T; worst frame 22,682: 235,300 T by 14 hook calls, 1,792 block bytes.
- Pace start: 5-9:ENTER; 40-47:2; 80-87:Y
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0xB7E3
- Default 1: met: every XOR plot goes through the dispatcher 0xDC59 from the one caller local.fig.call; all eight plotter entries have a shape and every toggle of the recording gets its sprites
- Default 2: met: only the XOR figure plots become sprites; the decoder, fill, tile copy and text stay on the ULA bitmap and colours (patch.xor-overlay-keep-ula)
- Default 3: met: the game's XOR figures have no depth order among themselves and draw over the scenery; the sprites sit over the ULA (NR 0x15 sprites over the ULA)
- Default 4: met: each figure takes the painter's ink and bright for the cell under its top-left pixel (the game's own colour for that figure), read from the hidden copy when it appears

## Patch plan (STANDARD 4-5)
- Routine 0xD9B7: figure plotter. Evidence: 0xDA19 LD (HL),A
- Routine 0xD91A: attribute writer. Evidence: 0xD95E LD (HL),A
- Routine 0xD8E1: other. Evidence: 0xD8FC LD (0xD903),HL
- Routine 0xDC59: other. Evidence: 0xDC60 LD (0xDC70),DE
- Routine notes: 0xD9B7 and the entries 0xD99B, 0xD9A1, 0xD9B2 set the width and share the path via 0xDA7B (XOR read-modify-write at 0xDA18). 0xD91A clears the ink bits of each cell at 0xD95E and sets the new ink at 0xD961. 0xD8E1 is the random routine: its read at 0xD8FF walks an address through all memory (callers 0xBD7D, 0xC0BE, 0xC3A9). 0xDC59 is the figure dispatcher: it sets the operand of the CALL at 0xDC6F and is the only caller of the four plotters.
- Measured over the WHOLE recording (45,289 frames, replay, not the survey's first 15,000): all 21 CALL sites to 0xD91A and the JP at 0xBDAB are reached, including the five the survey left open (0xC47C x771, 0xC6BD x810, 0xC6D6 x728, 0xC6EF x104, 0xC706 x104). 0xD8FF reads 556 screen bytes: 499 in the pixel file (336 on bytes a plotter changed: no effect, the ULA bitmap stays the original under the chosen card) and 57 in the attribute file, 20 of them on cells the painter has repainted (first at frame 19,836). So the walker DOES read figure-changed bytes: the painted attributes must reach it as the original's value.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xDA18 XOR then 0xDA19 LD (HL),A, the four plotters all via 0xDC59; design.figures_in_front true by the default answer; the ULA bitmap is kept, so the 336 plotter-changed pixel reads see the original value). Chosen: patch.virtual-read (mem.reader_walks_changed_bytes true: 0xD8FF reads ROM, screen and RAM in one recording and 20 of its 57 attribute reads hit painted cells). The painter 0xD91A writes a hidden attribute copy instead of the screen; the virtual read at 0xD8FF returns it for painted cells, the original byte for patched bytes and the live byte elsewhere; keep_printer_buffer, no tail at 0x5B00. Rejected: patch.xor-shadow (conflicts with the overlay; the ULA bitmap read by the walker would differ). Rejected: patch.attribute-shadow (the walker is the only reader of painted cells besides the painter's own read-modify-write, and patch.virtual-read covers it). Rejected: patch.preserve-r (excluded: the game never reads R).
- Blitter evaluation: CPU: 416 bytes a frame (figure hook 3.67 calls a frame x 113 pattern bytes a call; worst frame 1,792) in blocks of 128 (one 4-bit sprite pattern), below the crossover: each byte is expanded from the 1-bit graphic by the CPU (two pixels a byte), not a copy, so a DMA has nothing to move; the colour fill moves at most 32 bytes a call and the walker one byte (docs/DDMA.md).
- Design asks: effects, see-through, outlines, colour none
- Pending to B1/B2 (unproven here): the hidden copy's address (never written by the game); the painter's callers' colour per figure type; 0xB73A, 0xBCC8, 0xBEEF also appear as return sites of 0xD91A (a call through another routine), to read at B1; no bullets or explosions were identified at A1.
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-20, pace 0.81 (simulator) is below the 0.95 minimum: the B2 check parked on it (bulk look); painter, RLE and figure hooks run mostly at 3.5 MHz and are owed a rewrite at 28 MHz throughout

## Lessons
- [none: the first design measure (reader census over the whole recording) worked; nothing was tried that failed] failed: none
- [lesson.xor-slot-leak-count-parity-first] failed: B1 blamed other pixel writers for a full XOR figure table; a parity count on the original found no wipe over the whole recording; the causes were plots from interrupts inside another hook's span that the verifier skipped, a table below the peak of 24 open figures, and an entry with no shape
- [lesson.hook-must-keep-callers-return-for-popping-helper] failed: calling the game's address step 0xCA09 from a hook broke at the end of the colour file (its POP AF took the hook's return); pushing the game's own return address and jumping to the helper fixed it
- [lesson.survey-frames-are-where-it-stopped] worked: the survey's 5 'unreached' painter sites are all reached over the whole recording (771, 810, 728, 104, 104 calls); a whole-recording replay with a read/write hook (about 8 min) answers the gate and the reader question together

## Friction
- reuse: [none: no other game's notes read]
- retries: [none: two A1 notes-format fails, not counted (role words limited to the list; evidence line must end with the instruction)]
- environment: [none: no workaround]
- B1 hand-rolled: a slot-leak probe (FigModel toggle log) in the run folder; the shared access scan answered the pixel writers
- B1 retries: 4 build fixes (start-up tail place, table room twice, RLE return address); attempt 1 of 2
- B2 hand-rolled: parity probe (non-XOR writes inside open figures, peak open keys and sprites), a trace of 0xD6B8, a key-read trace for the pace start keys; all in the run folder
- B2 stage check: attempt 1 failed in rom_paths (the start-up tail read at frame 16,278; fixed); the next check stopped with a crash in the pace dry run on the build: a hook still running when the warm-up ends finds its counter cleared (KeyError); not counted
- B2 retries: the first whole-recording verify failed on 2 walker reads below SP and 6 isolated events in the interrupt-accept window; both fixed, second run IDENTICAL
- hand-rolled: the whole-recording reader/painter-site census (no shared command classifies a walker's hits against painted cells and counts CALL sites over the whole recording): about 60 lines on simrun hooks, kept in the run folder only
- scratch: [local: the census script in the run folder, run twice (the first had the wrong SP register index)]

## Technique use
- patch.xor-overlay-keep-ula: chosen (render.composition.xor read at 0xDA18/0xDA19)
- patch.virtual-read: chosen (the 0xD8FF walker read painted attributes 20 times)

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: used (named the reader check A1 must run before design)
- lesson.survey-frames-are-where-it-stopped: used (the unreached sites are first-15,000-frame counts only)

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (design: whole-recording census, cards chosen, standing answers).
- 2026-12-20 stage B1 (build: sites, hooks, engine, both .nex boot, quick verify IDENTICAL, 7 negative controls caught).
- 2026-12-20 stage B2 (full verifier: whole recording IDENTICAL, slot pool, 32 px entry, stack-safe virtual read, 9 negative controls).
