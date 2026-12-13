# b_c_bill (48K, B.C. Bill: stone-age platform game with 16/24/32-pixel XOR figures drawn from an interrupt queue)

Techniques: `detect.gameplay-screen-readers`, `patch.attribute-shadow`, `patch.xor-overlay-keep-ula`, `patch.preserve-r`

## Next session
Stage: analysis (stage 0-1) over the WHOLE recording; no engine, no record, no sites table. HELD at the gate, attribute-shadow class (brief rule: stop after documenting the readers and writers; do not design).
BLOCKER: the game's random-number routine (entry 0xD8E1, the read at 0xD8FF) reads one byte at a walking address that falls anywhere in memory, including the pixel file and the attribute file; its value feeds the logic. Over all 45,289 frames it read 57 attribute bytes (8 of them in cells the figure painter 0xD91A had changed) and 499 pixel bytes (39 of them holding figure bits). So the figure colour paint is read back by logic, as an entropy source and not as a collision map. No other instruction reads the attribute file for logic, and no instruction other than the XOR plotters' own read-modify-write and this routine reads the pixel file.
Open decision for the coordinator: this is the narrowest form of the class (one reader site). Candidate design, not built: `patch.xor-overlay-keep-ula` for the pixels (the ULA stays exact, so the 39 pixel hits cost nothing) plus a virtual attribute read at 0xD8FF (the painter 0xD91A writes a hidden attribute copy, every other attribute writer writes both), with `patch.preserve-r`; difficulty 3. If the owner accepts a different random sequence the painter can simply be skipped (the sequence then differs from the original at the first hit, 2,215 frames in, and the recording cannot be matched state for state).
Inputs: b_c_bill.z80 (48K snapshot taken in the weapon-choice menu, PC 0xD03B), b_c_bill.rzx (human, 45,289 frames).

## Identity
In-game text found in the snapshot: the status row "SCORE FOOD YEAR WOMEN KIDS" (0xBC3F), the game-over line "NO WOMEN OR KIDS BYE" (0xBA5D), the weapon-choice menu "PICK YOUR WEAPON" with the controller list (Kempston, AGF/Protek, Sinclair, Fuller, keyboard; 0xE0DB-0xE0FF), a high-score list ("ERIC THE BRAVE IS ACE", 0xD3B3). The title is not in memory. Publisher and year are NOT in the bytes (no copyright text in the 48 KB); the listed title and the gameplay (cave man with club, dinosaurs, volcanoes, women and kids to rescue) agree, nothing more is proven.

## Snapshot and start (0b)
48K, PC 0xD03B (inside the weapon-choice key scan, RAM), IM 1 with interrupts off, SP 0xFFF3, border 0. The game installs IM 2 itself at 0xB860-0xB87A when play starts (vector table 0xFE00-0xFF00 of 0xFD, `JP 0xB797` at 0xFDFD). The plain conversion's tail at 0x5B00 is accepted by the survey's simulated boot.

## Suitability and coverage (stage 0)
Moving figures: yes, all drawn by XOR through one queue. Whole-recording survey: 45,289 frames (the 5,001-frame survey is where it stopped). Coverage: all 21 call sites of the attribute painter and all 40 call sites of the draw-queue entry (0xB7E3) that the code contains are reached across the whole recording; the 10 painter sites the first 5,000 frames missed (gate note) are all reached later. The recording enters play at once and runs through many scene changes (83 scene-draw bursts by 0xC9EF), so it reaches more than the first screen.

## Observations (basis; scope: this recording, 45,289 frames, C simulator not used: Python simulator hooks on every read and write)
- observed: figure pipeline. Game logic enqueues a figure with `CALL 0xB7E3` (BC = x:y as H:L, A = frame, DE = descriptor); the IM 2 handler 0xB797 drains the queue (count 0xF313, pointer 0xF314, entries at 0xE013, five bytes each) and calls 0xDC59 (the only call, at 0xB7B7). The descriptor's first word is the plot entry (0xD99B 24x16, 0xD9A1 24x40, 0xD9A7 32x16, 0xD9AD 16x8, 0xD9B2 16x16, 0xD9B7 16x24, 0xD9BC 16x32, 0xD995 24x28 pixels), then eight frame pointers indexed by A and 7. Plot = XOR of 3-5 shifted bytes per row straight into the ULA, rows from the table at 0xDCF0; erase is the same entry queued again with the old position (the player: erase at 0xBCB0, draw at 0xBD50).
- observed: attribute painter 0xD91A (A = colour, written to 0xD959; HL cell, DE pixel size): over the figure's cell rectangle `(cell & 0xF8) | colour` where colour = 0x30 | ink 0-4 (48 black, 49 blue, 50 red, 51 magenta, 52 green by call site), so the ink is the figure's and the paper bits are OR-ed with 6 (paper stays white over the white field). Its read at 0xD95B/0xD960 is its own merge (1,403,836 reads, 1,403,836 writes at 0xD95E/0xD961).
- observed: screen reads over the whole recording. Pixel file: only the plotters' read-modify-write (0xDA18-0xDA20, 0xDA66-0xDA6E, 0xDADD-0xDAE9, 0xDB40-0xDB4C, 0xDBC6-0xDBD6, 0xDC37-0xDC47) and the random routine 0xD8FF (499). Attribute file: 0xD95B/0xD960 (painter merge), 0xD8FF (57), 0xD6B8 (2, frame 43,766: data bytes executed as code, see Not covered). No collision, landing or map reader.
- observed: screen writers that are not XOR: 0xC9EF (scene draw: 42,655 pixel and 68,344 attribute writes, in bursts about every 500 frames), 0xD58E / 0xD581 (status row and text blits: 58,960 pixel, 7,370 attribute writes), 0xC9D5 (6,497 / 8). They overwrite figure pixels without an erase.
- observed: random routine 0xD8E1 (callers 0xBD7D score/food counter, 0xC0BE timer, 0xC3A9 enemy placement with a 80..149 range test): a 16-bit state at 0xD903 steps by subtraction and the byte at the resulting address is returned. Regions hit over the recording: ROM 1,311, pixels 499, attributes 57, other RAM 3,507. A model that keeps, per pixel byte, the XOR bits the plotters put there and, per attribute cell, whether the painter changed it, finds 39 pixel reads on figure bits and 8 attribute reads on painted cells (first at frames 2,215 and 3,747).
- observed: pace. The main loop 0xB73A-0xB74D runs the logic once, then `HALT` at 0xB74C; the interrupt handler does the plots and counts ticks for the periodic scene step. Whole recording: 23,002 updates in 45,289 frames; 18,061 updates took 1 frame, 2,467 took 2, 1,645 took 3, the rest 4 or more (including the hung tail); median update 94,443 T including the handler, slack before the next interrupt median 32,164 T. Frames 1,500-2,500: handler 31.2 M T against main 38.5 M T, 860 interrupts accepted in 1,000 frames, 135 handlers longer than a frame (longest 138,512 T). So the original already loses interrupts when many figures are queued; removing the plots would make it run faster than the original unless the pace is held (`patch.pace-limiter`, `verify.update-locked-pace`).
- observed: the end of the recording. Normal play (main loop running) stops at about frame 43,350; frames 43,350-43,750 run only the handler and the queue (about 12-15 queue entries per 50 frames); at frame 43,765 the routine at 0xD606 (five text prints) is entered, falls off its end into the zero fill 0xD633-0xD6B3 and then executes data from 0xD6B4 (the attribute read at 0xD6B8); after frame 43,766 no handler and no main loop runs again (hung or crashed) until frame 45,289. The recording header names an Interface 1 and the replay warns "Unsupported hardware (IF1)": whether this crash is the game's or a difference of the replay is unknown.
- observed: figures per update. The queue carries 1-26 entries per interrupt (drain sizes 2 and 4 most common). A toggle model of the queue (an entry present once, absent the second time) leaks: its count climbs from 9 to 55 over the recording, so the peak of 56 figures / 85 sprite tiles it gives is NOT a count of figures on screen (scene redraws overwrite figures without queueing their erase). The true peak is unmeasured.
- inferred: figure types by descriptor: 57 descriptors, the ones drawn most are a 16x24 family (0x83C9, 0x83DB, 0x83ED, 0x83FF; 0x8A19-0x8A3D), 16x16 families at 0x9011-0x911F and 0xB205, a fixed one at y = 16 (0xCA4A, x 112-176: volcano or sky animation).
- unknown: whether other parts of the code read the screen in a path the recording never takes (the recording reaches every call site that is static code, but not every branch).

## Patch plan (STANDARD 4-5)
- Chosen (not built): `patch.xor-overlay-keep-ula` (figures in front, plotters unchanged; the ULA stays exact for the 39 pixel hits) with `patch.attribute-shadow` reduced to the single reader 0xD8FF; `patch.preserve-r` is the default for a new engine.
- Rejected: `patch.xor-shadow` (its gate rejects a game whose logic reads figure pixels: the random routine does, 39 times), skipping the painter outright (changes the random sequence, 8 attribute reads in 57 differ).

## Lessons
- [kb lesson.r-address-random-reads-all-memory: a memory-walking random routine, not an R address] failed: the gate rated this game "no logic read-back" because the 3,000-frame survey's screen-reader list showed only plot reads; the whole-recording read count found the random routine 0xD8FF reading 57 attribute and 499 pixel bytes, 8 and 39 of them figure-changed, so the paint cannot just be dropped. Cost: the verdict moved from CONVERT to held at the gate; warning sign: a read at an instruction whose address register is not a screen address (the reader list had it as one of "17+7", unclassified).
- [kb lesson.figure-colour-cells-read-back-as-map: classify a reader by what feeds its address] worked: a model that tracks, per cell, "changed by the figure plot or painter and not overwritten since" (XOR bits per pixel byte, painted flag per attribute cell) separated the readers in one replay: 1.4 M painter merges are the painter's own, 0 map readers, 8 of 57 and 39 of 499 random-routine reads see figure state. Use it before design whenever a reader list contains a non-plot reader; it does not tell whether the value matters (the callers do: score counter, timer, enemy placement).
- [kb lesson.survey-frames-are-where-it-stopped: whole-recording counts settle "unreached" notes] worked: the gate listed 10 attribute-painter call sites not reached in 5,000 frames; a 45,289-frame pass reached all 21 painter and all 40 queue call sites, so "unreached" was a survey artefact, not a missing level. Applies to any survey that stops early; does not prove untaken branches.
- [kb lesson.count-moving-figures-not-plotter-records: a toggle model of an XOR queue leaks when other writers overwrite figures] failed: counting figures by toggling queue entries (same position, frame and descriptor = erase) gave 9 alive at 2,000 frames and 55 at 44,000; a draw that is not erased by its own entry (scene redraw 0xC9EF, 83 bursts) accumulates. Cost: the peak figure and sprite count is unmeasured; the signal was the count never returning to a small steady value. A builder must reset the model at every scene draw (and compare with the screen, `lesson.count-moving-figures-not-plotter-records`).
- [kb lesson.survey-frames-are-where-it-stopped: the batch folder had no whole-recording survey for this id] process: the input folder had only the 5,000-frame survey; the whole-recording survey (about 40 min, Python simulator) had to be run by the analyst; a batch that promises one should ship it.

## Design changes
None: no design was made. The gate verdict (CONVERT, difficulty 3) is withdrawn at the whole-recording gate for the reason in the first Lessons bullet.

## Friction
- reuse: [none: nothing from another game's engine was needed at the gate]
- retries: [none: no failed build or verify; two probe variants (the toggle model, the data-execution probe) were rewritten once each]
- environment: [none: no workaround]
- hand-rolled: [none: all counts came from replay hooks written in a scratch folder; none is kept because a kept probe needs a smoke test in selftest.py (backlog: a screen-read census by program counter and frame bucket, and the figure-changed-state model)]
- scratch: [none: scratch scripts (screen read/write census, queue probe, painter probe, random-routine model, pace split) stay out of the repo; reason above]

## Technique use
- detect.gameplay-screen-readers: helped (found the one non-plot reader and showed it sees figure state)
- patch.attribute-shadow: used: read to name the candidate design for the single reader (not applied at this gate)

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: helped (the check that found the reader)
- lesson.survey-frames-are-where-it-stopped: helped (whole-recording pass)
- lesson.r-address-random-reads-all-memory: helped (named the random-routine pitfall)

## Not covered (whole recording, 45,289 frames)
- Frames 43,350-45,289: end sequence, then a hang (see Observations); play proper is frames 0-43,350 only. Nothing after the end sequence (restart, high-score entry, return to the menu) is covered, and the figure sprites would have to be hidden at the end.
- Whether the end sequence is the game's own crash or an Interface 1 / replay difference.
- The figure peak (see Observations) and the per-line sprite load.

## Stage log
