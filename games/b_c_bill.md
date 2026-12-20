# b_c_bill (48K, stone-age platform game with XOR figures drawn from an interrupt queue)

Techniques: `patch.xor-overlay-keep-ula`, `patch.virtual-read`

## Next session
Stage: B2 done (2026-12-21, pattern pool and palette offsets); default release Beta. Start with: the figure outline as an NXC option, on by default, from the shared outline module once it is on main (not on main at this stage); then the speed revisit below.

## B2 pattern pool and palette offsets (2026-12-21, Claude claude-opus-5-5)
- Patterns hold no colour: ink pixels nibble 1, the mask nibble 2, the rest transparent; a figure's ink and paper come from a sprite palette offset assigned on demand per colour (16 offsets, index offset x 16 + 1 ink, + 2 paper, written through NR 0x43 / 0x40 / 0x41 from a 16-byte colour table; reference counts free an offset when its last figure goes). The recording uses 12 colours, at most 10 at once.
- Pattern pool keyed by graphic and plotter entry (a pattern depends only on the graphic): 6 entries of 6 patterns (figures of 3 to 6 sprites) and 42 of 2 (patterns 0-119); a hit shows a figure with no upload; a miss takes the class's next entry with no figure on it (round robin). Over 1,500 frames 975 of 1,373 shows are pool hits (71 %); the recording has 176 graphics, at most 19 on screen at once. The split was chosen by replaying the whole recording's show / hide order against pool sizes: 6 + 42 uploads 12,700 patterns against 14,500 for 8 + 39.
- A toggle searches the depth list's x bytes (CPIR) before comparing a whole key; the figure's colour comes from one count pass; the painter's row term and the RLE decoder's divide by 14 use MUL (reciprocal).
- Hand-over poll: a countdown of cells and stores to the band before the frame interrupt (6 a line to the band's start, 255 at most) replaces a poll every 8 painter cells and every decoder store; the decoder's window tick runs with it. Interrupts taken over 1,500 frames: 1,285 (the original 1,358; the build before this stage 1,241).
- Pace (simulator, no keys / K:LEFT,K:FIRE): 0.84 / 0.85 at the start of this stage, 0.96 / 0.95 after (2,802 of 2,930 passes, 4,004 of 4,229). Busy T a pass with keys: original 14,939, build 16,240. Interrupt handler wall T a call 24,792 -> 21,786 (original 18,821); painter window 1,741 -> 1,208 a call (original 1,683).
- Verifier: the sprite palette is modelled (NR 0x40 / 0x41 / 0x43); each figure sprite's pixels are checked for the nibble AND the palette colour (ink, paper with the cell's bright); slot choice is the first free slot of its class; patterns 120-127 are foreign.
- Negative controls changed: "pattern pool: a miss not uploaded (stale patterns)" replaces the cache control; "mask removed" now drops the mask nibble in the pattern build.
- Tried and dropped: keeping the game's AF in AF' across the painter cell's poll count (the verifier compares AF' and failed it at frame 715).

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
- Speed revisit: 2026-12-21, pace 0.96 no keys / 0.95 (0.947) K:LEFT,K:FIRE (simulator), up from 0.84 / 0.85; the K:LEFT,K:FIRE run is under 0.95 by 14 passes of 4,229: the rest is the shared pace library's beam reads (hlib_line, hlib_since_c, hlib_now: about 380 T a pass) and the figure hook's 3.5 MHz entry

## Lessons
- [none: the first design measure (reader census over the whole recording) worked; nothing was tried that failed] failed: none
- [lesson.xor-slot-leak-count-parity-first] failed: B1 blamed other pixel writers for a full XOR figure table; a parity count on the original found no wipe over the whole recording; the causes were plots from interrupts inside another hook's span that the verifier skipped, a table below the peak of 24 open figures, and an entry with no shape
- [lesson.hook-must-keep-callers-return-for-popping-helper] failed: calling the game's address step 0xCA09 from a hook broke at the end of the colour file (its POP AF took the hook's return); pushing the game's own return address and jumping to the helper fixed it
- [kb lesson.hook-call-overhead-at-28mhz: a per-call switch on 40 T hooks] failed: a 28 MHz switch per call on B.C. Bill's painter (13 calls a pass, about 40 T of game code each) left 91 % of its time at 3.5 MHz, pace 0.81 -> 0.82
- [kb lesson.pattern-upload-cost: table plus per-slot cache] worked: a byte-to-pattern table and a per-slot cache cut the figure hook from 1,665 to 1,242 T a pass
- [kb lesson.alt-rom-space-finite: the virtual read's table room] failed: the virtual read table needed 398 bytes in its 208-byte reserve (19 ranges from one 0xFF source); moving the figure code to the page mapped only inside the hook cut it to 11 ranges
- [lesson.survey-frames-are-where-it-stopped] worked: the survey's 5 'unreached' painter sites are all reached over the whole recording (771, 810, 728, 104, 104 calls); a whole-recording replay with a read/write hook (about 8 min) answers the gate and the reader question together
- [kb lesson.pace-debt-capacity: the debt at its cap] failed: with every hook adding to the pace debt, the debt reached its cap and the windows never waited; the pace stayed at the raw cost (0.85); read the debt at the window's end before tuning pads
- [kb lesson.pace-window-overhead: a short routine's window] failed: the painter window's beam reads, target and pad cost about 800 of its 1,112 T a call at 28 MHz; the window pays only when the routine is long
- [lesson.im1-return-inside-a-span] worked: an IM 1 handler returns into a window's span: the verifier's jump-into-patch check now exempts recorded interrupt return addresses and the original's next instruction
- [lesson.handler-line-learned-from-isr] worked: the pace simulator's line 0 is the interrupt, so the hand-over band is learned from the handler's first start (V_PLO), not a fixed line
- [kb lesson.pattern-upload-cost: a pool keyed by graphic, colour by palette offset] worked: patterns without colour, a 16-offset palette per colour and a pool keyed by graphic made 71 % of shows uploads-free; pace 0.85 -> 0.95
- [kb lesson.poll-countdown-to-band: a poll count from the beam] worked: a count of cells to the band before the interrupt, set by each poll, replaced polling every 8 cells and every store
- [lesson.af-alternate-is-compared: AF' as a free register in a hook] failed: the verifier compares AF'; a hook that leaves the game's AF in AF' fails although the game never reads it there
- [lesson.sjasmplus-local-labels-in-low-room] worked: the figure helpers moved into the free room before the scratch key (0x003B-0x00FF) with a DS guard; the assembler warns, not fails, when a block runs backwards

## Friction
- B2 unpark (2026-12-21): the per-call 28 MHz switch gave little (0.81 -> 0.82): the pace report's plan names "28 MHz throughout" first for hooks whose cost is the switch itself
- reuse: [none: no other game's notes read]
- retries: [none: two A1 notes-format fails, not counted (role words limited to the list; evidence line must end with the instruction)]
- environment: [none: no workaround]
- B1 hand-rolled: a slot-leak probe (FigModel toggle log) in the run folder; the shared access scan answered the pixel writers
- B1 retries: 4 build fixes (start-up tail place, table room twice, RLE return address); attempt 1 of 2
- B2 hand-rolled: parity probe (non-XOR writes inside open figures, peak open keys and sprites), a trace of 0xD6B8, a key-read trace for the pace start keys; all in the run folder
- B2 stage check: attempt 1 failed in rom_paths (the start-up tail read at frame 16,278; fixed); the next check stopped with a crash in the pace dry run on the build: a hook still running when the warm-up ends finds its counter cleared (KeyError); not counted
- B2 retries: the first whole-recording verify failed on 2 walker reads below SP and 6 isolated events in the interrupt-accept window; both fixed, second run IDENTICAL
- hand-rolled: [local: no shared command] the whole-recording reader/painter-site census (no shared command classifies a walker's hits against painted cells and counts CALL sites over the whole recording): about 60 lines on simrun hooks, kept in the run folder only
- scratch: [local: the census script in the run folder, run twice (the first had the wrong SP register index)]
- B2 second unpark (2026-12-21): the unpark reset the counter text to "attempt 1 of 2" although one attempt was left
- B2 second unpark: a verify of an event that HALTs for the learning wait never ends (13 min); the unit pages now start learned
- B2 second unpark: 0x0100-0x0300 block ran backwards (warning only) when the helpers grew; moved to the low room

- retries: [none: one assembly fix, not a stage retry] the first assembly overflowed the code area (a 256-byte mask table): the mask is now the ink table x 2 and the table moved up
- hand-rolled: [local: no shared tool replays a show / hide order against pool sizes] pool sizes picked with a replay of the recorded show / hide order (a small script in the run folder)
- environment: [none: no workaround; the outline module is not on main yet] the figure outline option waits for the shared outline module, still in an open pull request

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
- 2026-12-21 stage B2 (pattern pool, palette offsets, poll countdown; pace 0.96 / 0.95; stage check; Beta).
