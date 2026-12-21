# Ms. Pac-Man (128K, maze chase arcade port, Atarisoft)

## Next session
Stage: A1 (the design) written 2026-12-22 (bulk, standing answers); B1 (the build) is next. Inputs: ms_pac_man.z80 sha256 8fff4b5ff51c, ms_pac_man.rzx sha256 c08287373038, 16519 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
128K; PC 56940 (0xDE6C); IM 1, DI, I = 0x3F; up to 48 bytes below the interrupted SP; border 0. Plain: ms_pac_man.nex: tail at 0x5B00 (printer buffer never used by the game); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes (survey: pixel memory redrawn through 92% of the frames analysed; figure plotters 0xBC79/0xBC41/0xBC3B). GATE: CHECK - 2 CALL sites to screen writers never reached by the person's recording; 1 reached by the machine search (aim.rzx), 1 open below. The recording is a person's play (33812 frames, first 15000 surveyed).
- Open call 47084 -> 46992 (0xB7EC -> 0xB790): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 184320 pixel / 22080 attribute bytes; machine search: 1001674 frames explored from 5 start(s) (the snapshot; ms_pac_man.rzx frame 13398; ms_pac_man.rzx frame 14598; ms_pac_man.rzx frame 14873; ms_pac_man.rzx frame 14999); nearest code run: 4 bytes away at 47088 (0xB7F0); prompts answered: 23. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xBC79 figure plotter (masked/OR, 64300 calls, 566036 pixel bytes, called from the ISR path) calling 0xBC41 (OR plotter, 1 byte per call) and 0xBC3B; 0xDE58 attribute writer (6 callers, attributes only); 0xC67F cell/glyph printer (7 pixel bytes a call, 2 callers); 0xB790 main loop / block copy of 12288 bytes to the screen (full-screen redraw). Drawing is direct to screen bank 5 (7FFD bit 3 never set, no banks paged at 0xC000, paging locked). IM 1, DI, I=0x3F; 12561 interrupts in 15001 frames. LD A,R ran at 0xBAC7, 0xBACF, 0xBADC, 0xBAE9, 0xBAF2 (random numbers); LD R,A nowhere. Stack unwinding loop at 0xB806 (return addresses dropped: hooks inside must jump in and out). Clash CLEAR (19.2% of frames). Clean-dump compare: no difference reported by the check.
- inferred: The R reads are used as a random source (not measured against logic); the 0xB790 block copy is a screen clear/refresh between screens, not a per-frame back buffer.
- unknown: Calls at 0xB7E5/0xB7EC and 15 unreached screen writers (caller sites of 0xB790 and attribute names near 0xDD03-0xDD15) not run by the recording or the machine search; frames beyond 15000 of the recording; whether any code self-modifies (not measured).

## Patch plan (STANDARD 4-5)
- Routine 0xBC79: figure plotter. Evidence: 0xBD4A LD (HL),A
- Routine 0xBC41: figure plotter. Evidence: 0xBC52 LD (HL),A
- Routine 0xDE58: attribute writer. Evidence: 0xDE6B LD (HL),A
- Routine 0xC67F: character printer. Evidence: 0xC691 LD (HL),A
- Routine 0xB790: screen copier. Evidence: 0xB7D1 LDIR
- Routine notes:
  - Play runs inside an IM 2 handler: 0xB614 sets I=0xB4 and IM 2 (callers 0xC270, 0xE0B4); the `isr` report over the whole recording (33813 frames) enters 0xB5B5 28858 times, never re-entered; the handler holds DI (0xB5B5 DI ... 0xB612 EI; RET) and runs the whole game frame: the figure draw loop, the figure moves (with all LD A,R reads), sound and HUD. The A0 snapshot is at the title in IM 1.
  - Figure records: 6 records of 32 bytes at 0xB3A0 down to 0xB300 (0xB5CC LD IX,0xB3A0; 0xB5E1 SUB 32), active when (IX+6) is not 0. Fields read by the plotter: (IX+7/8) new graphic, (IX+10/11) old graphic, (IX+18/19) new screen address, (IX+14/15) old screen address, (IX+20/21) attribute address (into IY), (IX+9) the figure's colour attribute, (IX+23) flags, (IX+28) pixel shift. The move code 0xB61B copies new to old (0xB61E LD (IX+10),A, 0xB636 LD (IX+14),A) after the draw.
  - 0xBC79 is the one figure plotter (single caller 0xB5D8 CALL NZ,0xBC79 in the handler's draw loop 0xB5D2-0xB5E6); it dispatches on the shift and flags to several unrolled paths (0xBD77, 0xBE08, 0xBF04, 0xC1C6) whose stores include 0xBD4A LD (HL),A (OR (HL) of the new graphic) and, through the helpers 0xBC3B (sets B, falls into 0xBC41) and 0xBC41 (callers 0xC1E0, 0xBD34, 0xBDA9), 0xBC52 LD (HL),A. Composition at 0xBC43-0xBC52: old graphic CPL, AND (HL) (reads the screen byte), OR the maze background at screen+0x2500 (0xBC4A OR (HL), the copy at 0x6500), OR the new graphic (0xBC4E OR (HL) via DE'): erase-and-redraw by OR, no mask. The plotter also paints the figure's cells with its colour: 0xBC62 LD (IY+32),A and 0xC1DB LD (IY+0),A from (IX+9).
  - 0xB790 builds a maze into the background copy at 0x6500 from tiles at 0x9E00 (0xB7AA LD (HL),A, 0xB7C3 LDIR of 0x300 attribute bytes) and then copies all of it to the screen (0xB7CB LD DE,0x4000; 0xB7D1 LDIR, 0x1AE0 bytes): once per maze, not per frame. Its four entries 0xB7D4/0xB7DB/0xB7E2/0xB7E9 pass maze maps 0x8000/0x8600/0x8C00/0x9200; the open call 0xB7EC is the fourth maze, not reached by the recording (B1 decides it; same routine, no new drawing path). 0xB806 is POP HL inside the maze-attribute loop 0xB7FE-0xB81D, a plain push/pop pair, no hook goes there.
  - 0xC67F prints 8x8 tiles from 0x9E00 (text, score, maze dots); 0xDE58 fills 19 attribute cells with 0x60 or 0x44 (HUD bars). Both stay on the ULA.
- Design: every figure record is one hardware sprite (Ms. Pac-Man, the ghosts, the fruit: up to 6, one per record). The game keeps drawing every figure on the ULA exactly as the original (no store removed: 0xBC45 reads the screen back and 0xBC4A the background copy, so the screen must stay the original's); the sprites lie on the figures' own pixels. Commit point: one hook replacing 0xB5E6 DJNZ 0xB5D2 and 0xB5E8 LD B,6 (JP in, 4 bytes, no jump target inside; 0xB5E5 POP BC and 0xB5EA PUSH BC stay), which loops back to 0xB5D2 while B is not 0 and, after the last figure, sets all 6 sprites in one burst from the records' new fields (graphic IX+7/8, screen address IX+18/19, shift IX+28, colour IX+9; hidden when IX+6 is 0), then does LD B,6 and JP 0xB5EA. No per-plot hook. Sprites are hidden at every maze build (0xB790) and outside play (title, attract, pause, between-level screens).
- R and timing: all R reads (0xBAC7, 0xBACF, 0xBADC, 0xBAE9, 0xBAF2, the ghosts' random turns) run in the move loop 0xB5E8-0xB5F9 that comes AFTER the commit hook in the same handler, so every M1 the hook adds shifts R before those reads: the hook must leave R as the original (patch.preserve-r: HLIB_R_IN first, HLIB_R_OUT last, R restored as if 0xB5E6 DJNZ and 0xB5E8 LD B,6 had run). The handler runs with DI and the recording takes 12561 interrupts in 15001 frames (some frames overrun): the hook's added time (at 28 MHz) can change which interrupts are lost and so the game flow (the Terra Cresta lesson); B1/B2 compare interrupts taken against the original.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xBAC7 LD A,R, also 0xBACF, 0xBADC, 0xBAE9, 0xBAF2, all in the IM 2 handler after the commit hook; LD R,A nowhere); patch.display-atomic-switch (hook.updates_visible_image true: no double buffer, screen bank 5 always shown, the commit at 0xB5E6 sets the shown sprites directly, so each sprite's new pattern is complete before its attribute switches, all 6 in one burst after the frame's drawing). Rejected: patch.xor-overlay-keep-ula (composition is CPL/AND/OR, not XOR: 0xBC44 CPL, 0xBC45 AND (HL), 0xBC4E OR (HL)); patch.isr-deferral (the handler is the game's whole frame, nothing to defer out of it); patch.pixel-ownership (no store is removed, the ULA keeps every figure pixel); patch.attribute-shadow, patch.xor-shadow, patch.scratch-redirect, patch.runtime-colour-map (excluded: mem.hook_page_slot_free false); patch.ink-rectangle-sprites, patch.figure-glide, patch.pace-limiter (deferred on unsettled predicates; B1 may revisit with pace numbers).
- Blitter evaluation: not used because the figures move to hardware sprites and the ULA drawing stays the original's; the only block copy, 0xB7D1 LDIR (0x1AE0 bytes), runs once per maze, not per frame, so neither zxnDMA nor the core 3.03.00 DDMA gains pace; the no-blitter path is the default build (docs/DDMA.md).
- Colours: each sprite takes its figure's own colour attribute (IX+9), the ink the plotter paints into the figure's cells (0xBC62 LD (IY+32),A, 0xC1DB LD (IY+0),A): what the original shows on screen at that moment (a ghost's frightened colour included); where a figure type changes colour, its most common on-screen colour (standing answer). The 16 original colours only.
- Defaults for this game: 1 every figure a sprite, solid inside its shape, from the one plotter 0xBC79 and its only caller 0xB5D8; 2 the maze (0xB790), dots, text, score and HUD (0xC67F, 0xDE58) stay on the ULA; 3 depth: the draw order of the loop (record 0xB3A0 first, 0xB300 last), later on top; 4 colour as above; 5 sprites off in the title, attract, pause and between-level screens.
- Figure outline: none: no mask exists (OR plotter, 0xBC4E OR (HL)); the bulk look measures contrast.
- Design asks: colour differs, unconvertible
- Unconvertible: the fourth maze (open call 0xB7EC) is unproven by the recording; anything the hooks cannot convert stays as the original and is listed (standing answer).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: no approach failed in this stage] failed: the survey, machine search and notes all ran once without retry.
- [local: the snapshot's IM 1 hides an IM 2 game frame] worked: (A1) the A0 snapshot sits at the title in IM 1 with I=0x3F, but the toolkit's isr report over the whole recording shows play in an IM 2 handler at 0xB5B5 (I=0xB4, set by 0xB614) that runs the whole frame with DI, draw loop before the R-reading moves; the commit hook site and the R risk come from that order. Warning sign: a survey plotter called from the ISR path while the snapshot says IM 1.
- [none: nothing new worked beyond the standard flow] worked: the standard survey plus machine aim ran through; the recording was a person's first 15000 frames.

## Friction
- reuse: [none: no earlier work reused beyond the toolkit commands]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts written]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read beyond the survey list]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: one commit hook at 0xB5E6 after the draw loop, sprites from the 6 figure records, ULA kept, preserve R).
