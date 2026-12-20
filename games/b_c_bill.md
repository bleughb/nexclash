# b_c_bill (48K, stone-age platform game with XOR figures drawn from an interrupt queue)

## Next session
Stage: A0 survey done (suitable; GATE CHECK: 5 painter call sites not reached in the first 15,000 frames). Inputs: game.z80 (sha256 5ff413f47792), rec.rzx (sha256 f3be3d634e01, human, 45,288 frames). Start with: A1 design (`runner next`): measure the readers over the WHOLE recording first (the random routine 0xD8E1 / read at 0xD8FF reads a walking address in all memory, screen included).

## Snapshot and start (0b)
48K; PC 53307 (0xD03B); IM 1, DI, I = 0x3F; up to 32 bytes below the interrupted SP; border 0. Plain: game.nex: tail at 0x5EE4 (128 bytes no instruction read or wrote over the recording); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
The snapshot stops in the weapon-choice key scan (PC 0xD03B, RAM). The game switches itself to IM 2 (I = 0xFE, vector 0xFEFF, entry 0xFDFD) when play starts. The printer buffer is read before the game writes it (first 0x5B13, by 0xD8FF): the build needs `keep_printer_buffer` and its tail cannot go at 0x5B00.

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 95% of the 300 s analysed; XOR plotters 0xD9B7, 0xD9B2, 0xD9A1, 0xD99B, all called from 0xDC59). GATE: CHECK - 5 CALL site(s) to 0xD91A (attribute painter), in code that ran, were never reached in the first 15,000 frames.
- Open call 50300 -> 55578 (0xC47C -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 7 bytes away at 50293 (0xC475); prompts answered: 156. Disposition: not yet (stage B1)
- Open call 50877 -> 55578 (0xC6BD -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 3 bytes away at 50880 (0xC6C0); prompts answered: 156. Disposition: not yet (stage B1)
- Open call 50902 -> 55578 (0xC6D6 -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 3 bytes away at 50905 (0xC6D9); prompts answered: 156. Disposition: not yet (stage B1)
- Open call 50927 -> 55578 (0xC6EF -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 3 bytes away at 50930 (0xC6F2); prompts answered: 156. Disposition: not yet (stage B1)
- Open call 50950 -> 55578 (0xC706 -> 0xD91A): none. attribute-only: draws no pixels; machine search: 1001961 frames explored from 5 start(s) (the snapshot; rec.rzx frame 13499; rec.rzx frame 14699; rec.rzx frame 14974; rec.rzx frame 14999); nearest code run: 4 bytes away at 50954 (0xC70A); prompts answered: 156. Disposition: not yet (stage B1)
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

## Patch plan (STANDARD 4-5)
- Routine 0xD9B7: figure plotter. Evidence: 0xDA19 LD (HL),A
- Routine 0xD91A: attribute writer. Evidence: 0xD95E LD (HL),A
- Routine 0xD8E1: other. Evidence: 0xD8FC LD (0xD903),HL
- Routine 0xDC59: other. Evidence: 0xDC60 LD (0xDC70),DE
- Routine notes: 0xD9B7 and the entries 0xD99B, 0xD9A1, 0xD9B2 set the width and share the path via 0xDA7B (XOR read-modify-write at 0xDA18). 0xD91A clears the ink bits of each cell at 0xD95E and sets the new ink at 0xD961. 0xD8E1 is the random routine: its read at 0xD8FF walks an address through all memory (callers 0xBD7D, 0xC0BE, 0xC3A9). 0xDC59 is the figure dispatcher: it sets the operand of the CALL at 0xDC6F and is the only caller of the four plotters.
- Measured over the WHOLE recording (45,289 frames, replay, not the survey's first 15,000): all 21 CALL sites to 0xD91A and the JP at 0xBDAB are reached, including the five the survey left open (0xC47C x771, 0xC6BD x810, 0xC6D6 x728, 0xC6EF x104, 0xC706 x104). 0xD8FF reads 556 screen bytes: 499 in the pixel file (336 on bytes a plotter changed: no effect, the ULA bitmap stays the original under the chosen card) and 57 in the attribute file, 20 of them on cells the painter has repainted (first at frame 19,836). So the walker DOES read figure-changed bytes: the painted attributes must reach it as the original's value.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xDA18 XOR then 0xDA19 LD (HL),A, the four plotters all via 0xDC59; design.figures_in_front true by the default answer; the ULA bitmap is kept, so the 336 plotter-changed pixel reads see the original value). Chosen: patch.virtual-read (mem.reader_walks_changed_bytes true: 0xD8FF reads ROM, screen and RAM in one recording and 20 of its 57 attribute reads hit painted cells). The painter 0xD91A writes a hidden attribute copy instead of the screen; the virtual read at 0xD8FF returns it for painted cells, the original byte for patched bytes and the live byte elsewhere; keep_printer_buffer, no tail at 0x5B00. Rejected: patch.xor-shadow (conflicts with the overlay; the ULA bitmap read by the walker would differ). Rejected: patch.attribute-shadow (the walker is the only reader of painted cells besides the painter's own read-modify-write, and patch.virtual-read covers it). Rejected: patch.preserve-r (excluded: the game never reads R).
- Blitter evaluation: not used because the figures are drawn by CPU XOR into the ULA and become sprites: there is no block copy to move, and the walker's single byte read cannot use a DMA (docs/DDMA.md).
- Design asks: effects, see-through, outlines, colour none
- Pending to B1/B2 (unproven here): the hidden copy's address (never written by the game); the painter's callers' colour per figure type; 0xB73A, 0xBCC8, 0xBEEF also appear as return sites of 0xD91A (a call through another routine), to read at B1; no bullets or explosions were identified at A1.
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"

## Lessons
- [none: the first design measure (reader census over the whole recording) worked; nothing was tried that failed] failed: none
- [lesson.survey-frames-are-where-it-stopped] worked: the survey's 5 'unreached' painter sites are all reached over the whole recording (771, 810, 728, 104, 104 calls); a whole-recording replay with a read/write hook (about 8 min) answers the gate and the reader question together

## Friction
- reuse: [none: no other game's notes read]
- retries: [none: two A1 notes-format fails, not counted (role words limited to the list; evidence line must end with the instruction)]
- environment: [none: no workaround]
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
