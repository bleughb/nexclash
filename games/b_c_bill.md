# b_c_bill (48K, stone-age platform game with XOR figures drawn from an interrupt queue)

Techniques: `patch.xor-overlay-keep-ula`, `patch.virtual-read`

## Next session
Stage: B2 done (2026-12-21, pattern pool, palette offsets, speed round 2); Beta. Next: the figure outline as an NXC option, on by default, once the shared outline module is on main; then the speed revisit below.

## Snapshot and start (0b)
48K; PC 53307 (0xD03B); IM 1, DI, I = 0x3F; up to 32 bytes below the interrupted SP; border 0. Plain: game.nex: tail restore at 0x5B00 since B2 (B1 had it at 0x5EE4, which the walking read reads at frame 16,278); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
The snapshot stops in the weapon-choice key scan (PC 0xD03B, RAM). The game switches itself to IM 2 (I = 0xFE, vector 0xFEFF, entry 0xFDFD) when play starts. The printer buffer is read before the game writes it (first 0x5B13, by 0xD8FF): the build needs `keep_printer_buffer` and its tail cannot go at 0x5B00.

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 95% of the 300 s analysed; XOR plotters 0xD9B7, 0xD9B2, 0xD9A1, 0xD99B, all called from 0xDC59). GATE: CHECK - 5 CALL site(s) to 0xD91A (attribute painter), in code that ran, were never reached in the first 15,000 frames.
- Open call 50300 -> 55578 (0xC47C -> 0xD91A): none. attribute-only: draws no pixels; machine search (1,001,961 frames, 5 starts): nearest code run 7 bytes away at 50293 (0xC475). Disposition: entry 0xC477 LD A,50 / 0xC479 LD DE,0x2010 / 0xC47C CALL 0xD91A; covered by the hooked cell store 0xD95A (local.paint.cell); reached over the whole recording (A1 census)
- Open call 50877 -> 55578 (0xC6BD -> 0xD91A): none. attribute-only: draws no pixels; machine search (1,001,961 frames, 5 starts): nearest code run 3 bytes away at 50880 (0xC6C0). Disposition: entry 0xC6B8 LD DE,0x1010 / 0xC6BB LD A,48 / 0xC6BD CALL 0xD91A; covered by the hooked cell store 0xD95A (local.paint.cell); reached over the whole recording (A1 census)
- Open call 50902 -> 55578 (0xC6D6 -> 0xD91A): none. attribute-only: draws no pixels; machine search (1,001,961 frames, 5 starts): nearest code run 3 bytes away at 50905 (0xC6D9). Disposition: entry 0xC6D1 LD DE,0x1010 / 0xC6D4 LD A,48 / 0xC6D6 CALL 0xD91A; covered by the hooked cell store 0xD95A (local.paint.cell); reached over the whole recording (A1 census)
- Open call 50927 -> 55578 (0xC6EF -> 0xD91A): none. attribute-only: draws no pixels; machine search (1,001,961 frames, 5 starts): nearest code run 3 bytes away at 50930 (0xC6F2). Disposition: entry 0xC6EA LD DE,0x1010 / 0xC6ED LD A,48 / 0xC6EF CALL 0xD91A; covered by the hooked cell store 0xD95A (local.paint.cell); reached over the whole recording (A1 census)
- Open call 50950 -> 55578 (0xC706 -> 0xD91A): none. attribute-only: draws no pixels; machine search (1,001,961 frames, 5 starts): nearest code run 4 bytes away at 50954 (0xC70A). Disposition: entry 0xC701 LD DE,0x1010 / 0xC704 LD A,48 / 0xC706 CALL 0xD91A; covered by the hooked cell store 0xD95A (local.paint.cell); reached over the whole recording (A1 census)
- Machine-played calls: 0
- Decision: suitable

## Observations (basis; scope: this recording, first 15,000 frames of 45,288, survey)
- observed: XOR figure plotters 0xD9B7 (2,060,856 pixel writes), 0xD9B2 (1,179,792), 0xD9A1 (473,280), 0xD99B (111,424), each called only from 0xDC59; they read the screen byte before storing it (read-modify-write at 0xDA18-0xDA20, 0xDA66-0xDA6E, 0xDADD-0xDAE9, 0xDB40-0xDB4C).
- observed: attribute painter 0xD91A (789,592 attribute writes, 35,289 calls, 15 of 21 CALL sites reached) reads and rewrites each cell (0xD95B/0xD960 read, 0xD95E/0xD961 write); 0xBC8E writes 187,224 attribute bytes (blurred by the main loop's shadow stack, T max over 20 frames).
- observed: other screen writers: 0xC9EF (39,310), 0xD58E (22,928), 0xD581 (2,866), 0xC9D5 (2,930) writes.
- observed: a reader that is not a plotter: 0xD8FF read 177 screen bytes in 15,000 frames, and also the printer buffer and system-variable area (0x5B13, 0x5B90, 0x5BD9, 0x5C2F, ...) before any write: an address that walks through memory, not a screen reader.
- observed: pacing frame-wait; 12,422 interrupts accepted in 15,001 frames (IM 2 handler at 0xFDFD for 12,418), 3 handlers did not return before the next interrupt; the handler uses the alternate set, AF' and up to 32 bytes of stack; R is not read by the game (exec.game_reads_r false).
- observed: self-modifying code: 87 run bytes written in play (51 opcode, 36 operand), including the painter's 0xD956+1 / 0xD958+1 and the plotter's 0xD9F4+1, 0xD9F7+1/2.
- observed: clash measure 26.2% of frames show a cell repainted over another ink's pixels (worst 179 cells in a frame).
- inferred: 0xD8FF is the random routine's read: if it reads painted cells, dropping the paint changes the play.
- measured at A1 over the whole recording: the 5 open painter sites are reached (771, 810, 728, 104, 104 calls); the walking read sees painted attributes (20 of 57 attribute reads) and plotter-changed pixels (336 of 499 pixel reads).

## B1 build (2026-12-20, Claude claude-opus-5-5)
- Hooks (docs/sites/b_c_bill.json, asm/b_c_bill_hooks.asm): painter cell store 0xD95A (into the hidden copy only), walker read 0xD8FF (hidden copy for colour cells, hooklib.vread for patched bytes), the other colour writers 0xC9D5, 0xC9EF, 0xD581 (ULA and hidden copy), the queue's figure call 0xB7B7 (toggle a sprite slot), the whole-screen draw 0xC9BC (free every slot).
- Placement: hooks and the virtual read's table in alt ROM image 1 (0x386E-0x3CFF); hidden copy, figure table and the toggle code in Next page 25, mapped at slot 0 only inside a hook with interrupts off. Start-up tail at 0x5EE4 (no writer over the whole recording); printer buffer kept.
- The A1 "frame 19,836" was an address (0x4D7C); the first walker read of a painted cell is at frame 2,215, of a patched byte at frame 755.
- The decoder's address step 0xCA09 drops its caller's return (POP AF / RET) when DE reaches the end of the colour file and returns to the decoder's caller: the RLE hooks push the game's own return address and JP to it.
- B1 left figure toggles with no sprite (919 of 1,695 in 1,200 frames); B1's cause was wrong, see B2 earlier rounds.
- Not hooked (risk): 0xD6B8, a colour read in code the game writes at run time (2 reads over the whole recording).

## B2 earlier rounds (2026-12-20 / 21, Claude claude-opus-5-5)
- First full verifier (2026-12-20): whole recording IDENTICAL. Figure-slot leak causes, measured: plots by interrupts inside another hook's span skipped by the verifier (4,552), 20 slots below the peak of 24 open figures (3 need more than 2 sprites, 41 sprites at most), the 0xD9A7 entry with no shape. A parity count on the original finds no non-XOR writer inside an open figure: no writer hook frees slots. 0xDB41-0xDB4D is the 24 px plotter's own XOR store.
- Fixed then: table of 6 big slots (6 sprites) and 26 small (2 sprites), a small figure takes a small slot first; local.plot.e32x16 (0xD9A7, 32 x 16, two sprite columns, first at frame 38,476); the walker reads the live byte first (it read its own pushes below SP); isolated events run with the interrupt-accept window off; both builds use the tail restore (patch.tail-restore), as the walker reads the tail's old place 0x5EFE at frame 16,278.
- 0xD6B8 (ADD A,(HL) in font bytes, frames 43,766 and 44,437): its colour reads see the original's byte; not hooked.
- Hook speed rewrite (the owner said "Unpark, 28 MHz"): e_paint, e_vread and e_fig at 28 MHz (HLIB_SPEED_IN_SP / OUT_SP), the caller's speed written back with interrupts still off; a 1 KB byte-to-pattern table; pace 0.81 / 0.82 -> 0.84 / 0.86. A per-call switch on 40 T hooks costs more than it saves (lesson hook-call-overhead-at-28mhz).
- Pace window (the owner said "Unpark, pad it"): the painter 0xD91A (attr.writer JP w_paint), the RLE colour draw (local.rle.attrs JP w_rleat) and the whole-screen draw (local.screen.draw JP e_cls) each run whole at 28 MHz with interrupts off in one window, padded (wpad) to the original's 3.5 MHz time (painter: 466 + clips + rows x (57 + 62 x columns) T; decoder: elapsed x K_DEC) less the pace debt. An interrupt due inside a window is taken at a poll by a HALT at the game's speed (int_take); isr_in holds the window's time while the handler runs (verifier event iff28).
- Look failure (owner, 2026-12-21, on bulk_m2_flip): "the dinosaur seems to xor or somethign with a character. it doesn't look correct in the bulk_m2_flip gif . Here, the man is behind the dinosaur, the dinosaur should have the mask surrounding it". Then "same issue here" (a lone dinosaur, one crop solid, one broken), then "the bulk_m1_flip seems to be the most correct - the issue i think may be that the sprites are efaulting to see through, default shouldn't be see through". Fix: every figure sprite is opaque inside the figure's outline (each graphic row's span from its first to its last ink pixel): ink pixels nibble 1, the rest of the span nibble 2 + paper (the figure's majority colour cell), only pixels outside the span transparent; the front figure (the lower one on the screen) gets the higher sprite ids, so it hides the one behind; a cache hit only when the slot's patterns hold the same entry, graphic AND paper. m1 is the reference.
- Fix for that look: every figure sprite opaque inside its outline (each graphic row's span from its first to its last ink pixel), the front figure (lower on the screen) on the higher sprite ids; m1 is the reference. Verifier checks: ink, mask, paper, depth order by sprite id, the table against the model, interrupts on at 28 MHz; negatives mask removed, front and back swapped, figure broken up. Placement: a slot keeps its ids, a new slot goes into the depth order and only the slots after it move (compaction past id 127). Pace then 0.86 / 0.85, the debt at its cap.
- Pace start: 5-9:ENTER; 40-47:2; 80-87:Y
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0xB7E3
- Default 1: met: every XOR plot goes through the dispatcher 0xDC59 from the one caller local.fig.call; all eight plotter entries have a shape and every toggle of the recording gets its sprites
- Default 2: met: only the XOR figure plots become sprites; the decoder, fill, tile copy and text stay on the ULA bitmap and colours (patch.xor-overlay-keep-ula)
- Default 3: met: the game's XOR figures have no depth order among themselves and draw over the scenery; the sprites sit over the ULA (NR 0x15 sprites over the ULA)
- Default 4: met: each figure takes the painter's ink and bright for the cell under its top-left pixel (the game's own colour for that figure), read from the hidden copy when it appears
- Default 5: not covered: no separate sprites-off switch; a figure sprite exists only while the game's own XOR figure is drawn (the game's XOR erase hides it) and the whole-screen draw (local.screen.draw, e_cls) frees every slot, so menus and new screens start with no figure sprite; a message window drawn over a live figure was not looked for in the recording

## B2 pattern pool and palette offsets (2026-12-21, Claude claude-opus-5-5)
- Patterns hold no colour: ink pixels nibble 1, the mask nibble 2, the rest transparent; a figure's ink and paper come from a sprite palette offset assigned on demand per colour (16 offsets: offset x 16 + 1 ink, + 2 paper; freed with the last figure using it). The recording uses 12 colours, at most 10 at once.
- Pattern pool keyed by graphic and plotter entry (a pattern depends only on the graphic): 6 entries of 6 patterns (figures of 3 to 6 sprites) and 42 of 2 (patterns 0-119); a hit shows a figure with no upload; a miss takes the class's next entry with no figure on it (round robin). Over 1,500 frames 975 of 1,373 shows are pool hits (71 %); the recording has 176 graphics, at most 19 on screen at once. Split chosen by replaying the recorded show / hide order: 6 + 42 uploads 12,700 patterns, 8 + 39 14,500.
- Also: the toggle searches the depth list's x bytes (CPIR) first; one colour count pass; MUL for the painter's row term and the divide by 14.
- Hand-over poll: a countdown of cells and stores to the band before the frame interrupt (6 a line to the band's start, 255 at most) replaces a poll every 8 painter cells and every decoder store (interrupts taken over 1,500 frames: 1,285; original 1,358; before 1,241).
- Pace (simulator, no keys / K:LEFT,K:FIRE): 0.84 / 0.85 -> 0.96 / 0.947 (2,802 of 2,930, 4,004 of 4,229).
- Speed round 2 (2026-12-21): lost frame interrupts were the deficit: over 1,500 frames 249 against the original's 198, 80 of them in the plotter (0xDA00-0xDA70, original 35): the figure hook lengthens handlers that already end near the next frame. (figure work off: 0.98). Cut the hook's time in the handler: one line reading at each end for its debt (no hold can come in the handler), the colour count steps rows by 32, a 2-byte row's mask in one step. Pace 0.96 / 0.96 (2,810 of 2,930, 4,070 of 4,229).
- Verifier: the sprite palette modelled (NR 0x40 / 0x41 / 0x43), each pixel's nibble AND colour checked; negative "pattern pool: a miss not uploaded" replaces the cache one.
- Tried and dropped: keeping the game's AF in AF' across the painter cell's poll count (the verifier compares AF' and failed it at frame 715).
- Fixed (whole recording, frame 13,041): a placement that ran past id 127 part way through moving the later slots compacted the list but hid only up to the old highest id, so the ids the moves had just written (125, 126) stayed shown (9,694 checks failed). Fixed: the compaction first raises the highest id to the moves' end.
- Whole recording (45,289 frames, selftest --verify --stamp): IDENTICAL; 166,295 figure toggles (83,181 shown, 15,569,740 sprite pixels compared, ink, mask and palette colour), 123,415 painter, 1,624 mirror, 5,371 walker runs; visible colour 0 cells holding a figure colour (original 4,777,028); rom_paths pass; 14 of 14 negative controls caught. Sprite build cd6cf618, plain caa254b7.
- Pace negatives (simulator, no keys / K:LEFT,K:FIRE): speed switch dropped (every NR 7 = 3 removed, so no 28 MHz window) 0.00 / 0.00 (the game stalls): slow, caught. Pad removed (no wait at the windows' end) 0.98 / 0.96: not over 1.02, so not flagged fast: the figure hook, outside any window, costs more than the pad.

## Patch plan (STANDARD 4-5)
- Routine 0xD9B7: figure plotter. Evidence: 0xDA19 LD (HL),A
- Routine 0xD91A: attribute writer. Evidence: 0xD95E LD (HL),A
- Routine 0xD8E1: other. Evidence: 0xD8FC LD (0xD903),HL
- Routine 0xDC59: other. Evidence: 0xDC60 LD (0xDC70),DE
- Routine notes: 0xD9B7 and the entries 0xD99B, 0xD9A1, 0xD9B2 set the width and share the path via 0xDA7B (XOR read-modify-write at 0xDA18). 0xD91A clears the ink bits of each cell at 0xD95E and sets the new ink at 0xD961. 0xD8E1 is the random routine: its read at 0xD8FF walks an address through all memory (callers 0xBD7D, 0xC0BE, 0xC3A9). 0xDC59 is the figure dispatcher: it sets the operand of the CALL at 0xDC6F and is the only caller of the four plotters.
- Measured over the WHOLE recording (45,289 frames, replay, not the survey's first 15,000): all 21 CALL sites to 0xD91A and the JP at 0xBDAB are reached, including the five the survey left open (0xC47C x771, 0xC6BD x810, 0xC6D6 x728, 0xC6EF x104, 0xC706 x104). 0xD8FF reads 556 screen bytes: 499 in the pixel file (336 on bytes a plotter changed: no effect, the ULA bitmap stays the original under the chosen card) and 57 in the attribute file, 20 of them on cells the painter has repainted (first at frame 19,836). So the walker DOES read figure-changed bytes: the painted attributes must reach it as the original's value.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xDA18 XOR then 0xDA19 LD (HL),A, the four plotters all via 0xDC59; design.figures_in_front true by the default answer; the ULA bitmap is kept, so the 336 plotter-changed pixel reads see the original value). Chosen: patch.virtual-read (mem.reader_walks_changed_bytes true: 0xD8FF reads ROM, screen and RAM in one recording and 20 of its 57 attribute reads hit painted cells). Rejected: patch.xor-shadow (conflicts with the overlay; the ULA bitmap read by the walker would differ). Rejected: patch.attribute-shadow (the walker is the only reader of painted cells besides the painter's own read-modify-write, and patch.virtual-read covers it). Rejected: patch.preserve-r (excluded: the game never reads R).
- Blitter evaluation: CPU: the figure patterns are expanded from 1-bit graphics (no plain copy for a DMA); the colour fill moves at most 32 bytes a call, the walker one byte (docs/DDMA.md).
- Design asks: effects, see-through, outlines, colour none
- Pending to B1/B2 (unproven here): the hidden copy's address (never written by the game); the painter's callers' colour per figure type; 0xB73A, 0xBCC8, 0xBEEF also appear as return sites of 0xD91A (a call through another routine), to read at B1; no bullets or explosions were identified at A1.
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-21, pace 0.96 (simulator) is below 1.00 of the original: it passes the 0.95 minimum, but the hooks are to be made faster when next open; left: the figure hook's 3.5 MHz entry (about 150 T a call) and its sprite placement

## Lessons
- [none: the first design measure (reader census over the whole recording) worked; nothing was tried that failed] failed: none
- [kb lesson.xor-slot-leak-count-parity-first] failed: B1 blamed other pixel writers for a full XOR figure table; a parity count on the original found no wipe over the whole recording; the causes were plots from interrupts inside another hook's span that the verifier skipped, a table below the peak of 24 open figures, and an entry with no shape
- [kb lesson.hook-must-keep-callers-return-for-popping-helper] failed: calling the game's address step 0xCA09 from a hook broke at the end of the colour file (its POP AF took the hook's return); pushing the game's own return address and jumping to the helper fixed it
- [kb lesson.hook-call-overhead-at-28mhz: a per-call switch on 40 T hooks] failed: a 28 MHz switch per call on B.C. Bill's painter (13 calls a pass, about 40 T of game code each) left 91 % of its time at 3.5 MHz, pace 0.81 -> 0.82
- [kb lesson.pattern-upload-cost: table plus per-slot cache] worked: a byte-to-pattern table and a per-slot cache cut the figure hook from 1,665 to 1,242 T a pass
- [kb lesson.alt-rom-space-finite: the virtual read's table room] failed: the virtual read table needed 398 bytes in its 208-byte reserve (19 ranges from one 0xFF source); moving the figure code to the page mapped only inside the hook cut it to 11 ranges
- [local: lesson.survey-frames-are-where-it-stopped has its 6 evidence items] worked: the survey's 5 'unreached' painter sites are all reached over the whole recording (771, 810, 728, 104, 104 calls); a whole-recording replay with a read/write hook (about 8 min) answers the gate and the reader question together
- [kb lesson.pace-debt-capacity: the debt at its cap] failed: with every hook adding to the pace debt, the debt reached its cap and the windows never waited; the pace stayed at the raw cost (0.85); read the debt at the window's end before tuning pads
- [kb lesson.pace-window-overhead: a short routine's window] failed: the painter window's beam reads, target and pad cost about 800 of its 1,112 T a call at 28 MHz; the window pays only when the routine is long
- [local: lesson.im1-return-inside-a-span] worked: an IM 1 handler returns into a window's span: the verifier's jump-into-patch check now exempts recorded interrupt return addresses and the original's next instruction
- [local: lesson.handler-line-learned-from-isr] worked: the pace simulator's line 0 is the interrupt, so the hand-over band is learned from the handler's first start (V_PLO), not a fixed line
- [kb lesson.pattern-upload-cost: a pool keyed by graphic, colour by palette offset] worked: patterns without colour, a 16-offset palette per colour and a pool keyed by graphic made 71 % of shows uploads-free; pace 0.85 -> 0.95
- [kb lesson.poll-countdown-to-band: a poll count from the beam] worked: a count of cells to the band before the interrupt, set by each poll, replaced polling every 8 cells and every store
- [kb lesson.af-alternate-is-compared: AF' as a free register in a hook] failed: the verifier compares AF'; a hook that leaves the game's AF in AF' fails although the game never reads it there
- [local: lesson.sjasmplus-local-labels-in-low-room] worked: the figure helpers moved into the free room before the scratch key (0x003B-0x00FF) with a DS guard; the assembler warns, not fails, when a block runs backwards
- [kb lesson.frame-overrun-lost-interrupts] worked: where interrupts are lost (IFF off at a frame start), beside the pace: the figure hook in the handler, not the windows.

## Friction
- reuse: [none: no other game's notes read]
- retries: [none: two A1 notes-format fails, not counted (role words limited to the list; evidence line must end with the instruction)]
- retries: [none: B1, 4 build fixes (start-up tail place, table room twice, RLE return address); attempt 1 of 2]
- retries: [none: B2, the first stage check failed in rom_paths (the start-up tail read at frame 16,278; fixed); the next stopped with a crash in the pace dry run on the build (a hook still running when the warm-up ends finds its counter cleared, KeyError); not counted]
- retries: [none: B2, the first whole-recording verify failed on 2 walker reads below SP and 6 isolated events in the interrupt-accept window; both fixed, second run IDENTICAL]
- retries: [none: B2 pool stage, one assembly fix: the first assembly overflowed the code area (a 256-byte mask table); the mask is now the ink table x 2]
- retries: [local: cause verifier-mistake, the record's sprite MD5 left unstamped] B2 pool stage, a stage check counted as attempt 1 of 2 because the record's sprite MD5 was not updated and re-stamped before the check; then the whole recording failed at frame 13,041 (placement past id 127, fixed) before the stamp passed]
- environment: [none: no workaround; the per-call 28 MHz switch gave little (0.81 -> 0.82): the pace report's plan names "28 MHz throughout" first for hooks whose cost is the switch itself]
- environment: [none: B2 second unpark, the unpark reset the counter text to "attempt 1 of 2" although one attempt was left]
- environment: [none: a verify of an event that HALTs for the learning wait never ended; the unit pages start learned]
- environment: [none: the 0x0100-0x0300 block ran backwards (warning only) when the helpers grew; moved to the low room]
- environment: [none: the outline module is not on main yet; the figure outline option waits for it]
- environment: [none: the pace prints as 0.95 while the bulk look parks on 0.947]
- hand-rolled: [local: B1, a slot-leak probe (FigModel toggle log) in the run folder; the shared access scan answered the pixel writers]
- hand-rolled: [local: B2, parity probe (non-XOR writes inside open figures, peak open keys and sprites), a trace of 0xD6B8, a key-read trace for the pace start keys; all in the run folder]
- hand-rolled: [local: no shared command] the whole-recording reader/painter-site census: about 60 lines on simrun hooks, run folder only
- hand-rolled: [local: no shared tool replays a show / hide order against pool sizes] pool sizes picked with a replay of the recorded show / hide order
- scratch: [local: the census script in the run folder, run twice (the first had the wrong SP register index)]

## Technique use
- patch.xor-overlay-keep-ula: used (render.composition.xor read at 0xDA18/0xDA19)
- patch.virtual-read: used (the 0xD8FF walker read painted attributes 20 times)

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: used (named the reader check A1 must run before design)
- lesson.survey-frames-are-where-it-stopped: used (the unreached sites are first-15,000-frame counts only)

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (design: whole-recording census, cards chosen, standing answers).
- 2026-12-20 stage B1 (build: sites, hooks, engine, both .nex boot, quick verify IDENTICAL, 7 negative controls caught).
- 2026-12-20 stage B2 (full verifier: whole recording IDENTICAL, slot pool, 32 px entry, stack-safe virtual read, 9 negative controls).
- 2026-12-21 stage B2 rework (pace window, opaque masked figures with depth, look failure recorded; pace 0.85, check not run).
- 2026-12-21 stage B2 (pattern pool, palette offsets, poll countdown, placement fix; whole recording IDENTICAL; pace 0.96 / 0.947): 1 retry (verifier-mistake), survey skipped: B2 build stage; the survey entry was written at stage A1.
