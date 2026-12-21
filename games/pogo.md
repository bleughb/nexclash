# Pogo (48K, Ocean platform game: hop a pogo-stick figure over cubes)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: pogo.z80 sha256 c91c14484ee6, pogo.rzx sha256 3bb8635c2e71, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 58 (0x003A); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 7. Plain: pogo.nex: tail at 0x5D10 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (2 bytes the game reads there, first 0x5B1D); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: the loader snapshot sits in the ROM with its BASIC program (LOAD ""SCREEN$, RANDOMIZE USR 57064, USR 65464); A1 and the build start from the USR target, B1's dry run boots from the snapshot (the only check of that start path).

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 87% of 300 s analysed). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls: none (survey/open_calls.json has no sites). Machine-played calls: 0 (all by a recording).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: XOR plotter 0x9330 writes 68% of pixel bytes (13 CALL sites, some text); cube/tile plotter 0x6E38 (attribute writer 0x6E77) shares pixels with figures; 0xC300 unknown plotter; screen copier 0xE0C1. Interrupts mostly off (2215 of 15001 frames accepted): pacing is the game's own code run time. 6 self-modified instruction bytes (0x9438, 0x995B, 0xA630, 0xE1E8). Clash CLEAR.
- inferred: The pace pass routine and the exact set of moving figures follow from the plotters but are not measured.
- unknown: Pace pass address; UNPROVEN screen names at 0xC31B, 0xDAF3, 0xDB65, 0xDD11 never ran; the loader start path (USR 57064/65464) is not covered by the scan.

## Patch plan (STANDARD 4-5)
- Routine 0x9330: figure plotter. Evidence: 0x9339 LD (DE),A
- Routine 0x6E38: other. Evidence: 0x6E52 LD (HL),A
- Routine 0x6E77: attribute writer. Evidence: 0x6E7B LD (DE),A
- Routine 0xC865: attribute writer. Evidence: 0xC86A LD (HL),A
- Routine 0xA92A: attribute writer. Evidence: 0xA955 LD (DE),A
- Roles: 0x9330 XORs a pre-shifted graphic (DE) of B rows by C bytes onto the screen at H = x pixel, L = y line (address from 0x9500, 0x9338 XOR (HL) / 0x9339 LD (DE),A, row loop DJNZ back to 0x9330); no mask, no shift. A whole-recording census (53577 frames, 157306 calls, at most 11 a frame) finds only figures among its callers: the player at (0x5DB4) from 0x9348 (path walker, ret 0x937A, 22x3, 78 graphics, one call a frame), 0x9474 (ret 0x9490/0x94A5, 18x3 full poses at 0x6800-0x68C0, erase then draw), 0xA92A (ret 0xA946, 18x3; 0xA97E/0xA9AE/0xA9FD the same pose clipped at the top line), 0xA6B3 (21x3 at 112,52, the start pose); the enemy table 0x6C28 (7-byte records) from 0x9600 (ret 0x9630/0x9648, 12x3, 19 graphics, erase then draw); the object at (0x5DCB) from 0x9740 (ret 0x975D/0x978D, 21x3, 31 graphics; 0x986D/0x9879 its last frames); the list walked from 0xB120 through the clipping entry 0xC300 (ret 0xB151/0xB17A, 21x3, 58 graphics, from frame 5713). The game's moves are XOR DELTA images: 0x9348 draws one graphic a frame that is the old pose XOR the new one (0x7A98, 0x7006 read as two overlaid shapes), and 0xB3C0 reads the same way, so a figure is the XOR sum of every graphic its record has drawn since it appeared, never one graphic. 0x6E38 XORs 5+5 bytes of a cube-top diamond (28672 calls, table 0x6EC7, from 0x6EDC called by the main loop 0x95E0 and the level draw 0xAAE0/0xAB23) and colours it through 0x6E77 (cube colours, from the 0x5D00 page): scenery that changes when the player lands, stays on the ULA. 0xC865 writes cell colours (AND D / OR C) from 0xC7A8 and 0xC400. 0xA92A after its plot sets the ink of the player's cells to (0x5DB6), paper kept (0xA952 AND 56 / OR B). 0xE0C1 is the loader start (LD SP,HL, JP 0xD200), not a copier. Screen copies the recording never ran: 0xDAF3, 0xDB65, 0xDD11 (LDIR of 0xCA00 to 0x4000, 2048 bytes: a screen third, title or menu) and the clipped bottom path 0xC31B (JP 0x9330): B1 reads each (lesson.screen-writers-beyond-the-recording). Main loop pass: 0x95D0 (CALL 0x028E keyboard, then 0x9348, 0xA7D8, 0xAAB8, 0x6EDC, 0x96D2, 0x9600, 0x9740): the `- Pace pass:` lead for B2.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x9338 XOR (HL) / 0x9339 LD (DE),A for every figure, 0x6E51 XOR (HL) for the cube tops; design.figures_in_front true: standing answers item b, figures solid and in front). The game's XOR stores all stay, so the ULA screen stays byte for byte the original's and any screen read the game makes (0x99A0, 0xC8BF and others) is unchanged; each figure's sprite is the XOR layer of its own record's 0x9330 stores (the delta images summed), solid over every pixel the layer covers. Rejected: patch.xor-shadow, patch.attribute-shadow, patch.scratch-redirect, patch.runtime-colour-map (mem.hook_page_slot_free false: hook code in the alt ROM and Next pages, as sir_fred and avalon), patch.pixel-ownership (deferred: the cube-top XOR 0x6E38 shares bytes with figures; XOR keeps each layer exact, B1 classifies any non-XOR writer over a figure).
- Blitter evaluation: about 2.9 figure calls a frame of 36 to 66 bytes (under 200 pattern bytes a frame), made pixel by pixel from XOR layers: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none. Not used because the work is per-pixel layer sums, not block copies.
- Defaults for this game: 1 every figure a sprite: the player, the enemy table 0x6C28 entries, the 0x5DCB object and the 0xB120 list entries, every 0x9330 caller, each record's own layer; 2 scenery (the cube tops 0x6E38 and their colours 0x6E77, 0xC865), the HUD, score and text stay on the ULA; 3 depth: the original's draw order, the later draw in front; 4 colour: the player's ink (0x5DB6, written into his cells by 0xA92A); the others write no colour of their own, so the standing answer for no colour applies (the ink the original shows in their cells, the most common when they cross cells); 5 sprites off in menus, pause and windows: a sprite exists only while its record's XOR layer is on the screen; a level draw or screen clear empties the layers (B1 finds the clear).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: none seen beyond the cube tops changing colour; any flash stays as the original (standing answer item a).
- Figure outline: shape: no figure has a mask (0x9338 XOR only), so the paper-colour surround is the 1-pixel outline from the shape (nexclash/figoutline.outline), in the paper of the cell behind; on by default with the shared `No figure outlines` NXC option giving the build without it.
- See-through: no: the XOR shows the cube tops inside the figures and inverts them; standing answer item b makes each figure solid inside its shape, front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Risk (A1): interrupts are mostly off (2215 of 15001 frames), so pace is the game's own code time: the hooks must give back their time (pace window, lesson.interrupts-taken-is-a-pace); the start is a loader snapshot (USR 57064, 65464), checked only by B1's boot; the printer buffer holds 2 bytes the game reads (0x5B1D), so the build needs keep_printer_buffer and a tail elsewhere.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: survey and notes only, no approach was tried and failed this stage] failed: none
- [local: Pogo XOR delta moves] worked (A1): a whole-recording census of the plotter's entry (caller, graphic, rows, bytes, x, y per call) and drawing the most used graphics as bits showed that several callers draw one image a frame that is the old pose XOR the new pose; so a figure is the XOR sum of its record's draws, and a toggle model keyed by (place, image) would never see it erased. Read the graphics as bits before choosing a keyed model.

## Friction
- reuse: [none: no known routine resembled this game in the kb]
- retries: [none: no attempts lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: a 40-line census script on the toolkit's replay hook (nexclash.sk.replay_hook) recording registers and the return address at 0x9330 entry; rzx_census.py samples only one hit per frame, so it could not list every call.

## Technique use
- patch.xor-overlay-keep-ula: chosen (all figure stores are XOR; the ULA stays the original's).

## Lesson use
- [none: no shared lesson read beyond the survey list]

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
