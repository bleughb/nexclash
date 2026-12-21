# Rebelstar - 1 Player (48K, turn-based squad combat, tile map)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

## Next session
Stage: A1 (the design) closes with this check: units become sprites over their unchanged tiles, the view redraw at 28 MHz padded to the original pace, and the NXC option `Faster computer turns` (off by default); B1 (hooks) is next. Inputs: Rebelstar - 1 Player (1986)(Firebird).z80 sha256 8d69b76d3423, no recording (the machine played), 6001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 7997 (0x1F3D); IM 1, EI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: Rebelstar - 1 Player (1986)(Firebird).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: A1 starts the build from the USR 24900 round entry reached by running the loader (BASIC line 5 calls it every round, then GO TO 5); the survey and machine play start from this snapshot and reach the game (preview shows it).

## Suitability and coverage (stage 0)
Moving figures: likely (survey: pixel memory redrawn in 73% of the seconds analysed). GATE: CHECK, 2 open CALL sites (both to the rectangle filler 30102, a full-screen clear that ran once). Gameplay reached: yes, the preview shows the map view with units, the info panel and the unit screens (MAP/OBJECT/UNIT menu, an info panel with morale, stamina, action points, a fire-mode view).
- Open call 30047 -> 30102 (0x755F -> 0x7596): none. the survey reads rectangle filler from a code signature (read the code), 6144 pixel / 768 attribute bytes; machine search: 1000990 frames explored from 5 start(s) (the snapshot; machine.rzx frame 4046; machine.rzx frame 5246; machine.rzx frame 5521; machine.rzx frame 5999); nearest code run: 2 bytes away at 30045 (0x755D); prompts answered: 149. Disposition: not yet (stage B1)
- Open call 30078 -> 30102 (0x757E -> 0x7596): none. the survey reads rectangle filler from a code signature (read the code), 6144 pixel / 768 attribute bytes; machine search: 1000990 frames explored from 5 start(s) (the snapshot; machine.rzx frame 4046; machine.rzx frame 5246; machine.rzx frame 5521; machine.rzx frame 5999); nearest code run: 1 bytes away at 30077 (0x757D); prompts answered: 149. Disposition: not yet (stage B1)
- Machine-played calls: 21 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Gameplay reached: yes, the preview shows the map view with units, the info panel and unit screens (not a title screen).
- Decision: suitable (no recording: the owner said there would be none; the machine played 6001 frames, 29 rooms seen)

## Observations (basis; scope: this recording)
- observed: 33522 (0x82F2) is the one character printer: it takes the cell from (0x82BC) and the character in A, reads the font pointer at 0x5C36, writes 8 pixel bytes (the survey: 99% of pixel bytes) and one attribute. 33782 (0x83F6) draws a 16x16 tile as four 33522 calls in a 2x2 order (its call sites 0x8407/0x8410 ran 20024 times each in 6001 frames); 33648 (0x8370) draws the frame border with it. Rendering is a cell copier, no back buffer, no XOR, clash 0.0%. Interrupts are mostly off (313 accepted in 6001 frames), so the game's own code time sets its speed.
- observed: a delay routine at 34183 (0x8587): PUSH BC, LD B,255, DJNZ, POP BC, RET (no other state touched); 44 CALL sites to it (refs), many in runs of four (0x9178..0x9181, 0x921D..0x9226, 0x9396..0x939F and the like) and one at 0x6267..0x6270.
- observed: LD A,R at 31310 (0x7A4E) and 31316 (0x7A54), inside a random-number routine at 0x7A47 that also adds in the FRAMES bytes (0x5C78) and a byte from a table: the game reads R, so any change to the R count (removing delay loops, hooks) changes random outcomes; faster-computer-turns needs the R advance kept. LD R,A: no site.
- observed: the machine found keys N, C, Z move the cursor; I, J, 0 and others change screens; the code reads all eight keyboard half-rows.
- inferred: units sit inside a map array and the view is redrawn tile by tile around the cursor after each step (consistent with the tile drawer counts; not measured). The computer turn is the phase with no key reads and the long redraw/delay time: not measured, no recording and no phase split yet (A1/B2 job; a person-played turn is needed to be sure).
- unknown: the computer turn was not reached by the machine as far as can be told from the preview; which of the 21 machine-played calls are figure paths; the pace-pass address; whether the sound routine keeps its pitch under a hook.

## Patch plan (STANDARD 4-5)
- Routine 0x82F2: character printer. Evidence: 0x8319 LD (DE),A
- Routine 0x83F6: figure plotter. Evidence: 0x83FF LD (0x82BC),HL
- Routine 0x779C: other. Evidence: 0x77AE LD (0x82BF),A
- Routine 0x843C: other. Evidence: 0x8466 LD (0x82BA),HL
- Routine 0x7596: rectangle filler. Evidence: 0x759F LD (HL),0
- Routine 0x6415: other. Evidence: 0x6418 LD (0x6413),HL
- What the routines do (0x8587, 0x7A48 and 0xA70F write no screen byte, so they have no Routine line): 0x82F2 8 pixel bytes from the graphic pointer 0x5C36, then the one attribute from 0x82BF; 0x83F6 the 16x16 tile drawer: four 0x82F2 chars at view cell (0x82BA) x2+1; every unit and every map cell is drawn by it; callers 0x77B1, 0x7851, 0x7C6C, 0x7C7B, 0x8283, 0x8714, 0x9A68, 0x9D52, 0x9D61; 0x779C tile lookup: element id in A -> graphic and attribute from the table at (0x779A), 0xD2F0 normal or 0xD5F0 fire mode; ids 200-254 are the units, every unit tile has paper 0 and its own ink 4, 5 or 6; 0x843C the 11x11 view redraw, 121 tile draws in row order; 0x847A is the column-order twin; 0x8D1C centres the view and ends in it; 0x7596 the full-screen clear, pixels and attributes; 0x8587 the pause: PUSH BC / LD B,255 / DJNZ / POP BC / RET, 3365 T, 260 M1 fetches, no register or flag changed; 45 CALL sites, 10 of them 4-call groups inside a 255-loop = about 1 s each; 0x7A48 random number: R twice, a ROM byte, the seed table 0x7A30 and FRAMES 0x5C78; 0x6415 the computer's turn: walks the map 0xC350-0xD2EF for units of team (0x8C5D); returns at 0x6497; called from 0x628D when (0x8C5D) is not 0, the human turn 0x77B6 when it is 0; 0xA70F the beeper sound player; pitch from a counted delay, so it must keep 3.5 MHz.
- Settled from the code: exec.game_reads_r true (0x7A4E LD A,R and 0x7A54 LD A,R, no LD R,A anywhere); render.composition.xor false (0x8319 LD (DE),A plain store, the tile replaces the whole cell); render.target.back_buffer false (0x82F2 writes the screen rows from the row table 0x82C2); interrupts off for the whole round (DI 0x6144, EI 0x617A, no other DI/EI in 0x6144-0xA800), so the game's own code time sets the pace and FRAMES does not move in a round; no figure clash (one attribute per 16x16 tile, all unit tiles paper 0, clash 0.0% in the survey).
- Chosen: patch.preserve-r (exec.game_reads_r true: 0x7A4E LD A,R / 0x7A54 LD A,R; every pause is 260 M1, so every shortened wait or padded window sets R back to the original count before it returns); patch.pace-limiter (hook.faster_than_original true by design: the view redraw 0x843C / 0x847A and the sprite hooks run at 28 MHz, then the window is padded on the scanline count to the original's time; B2's pace measures it). Rejected: patch.attribute-shadow (design.no_figure_clash true: one attribute per tile, unit tiles paper 0), patch.xor-overlay-keep-ula and patch.xor-shadow (render.composition.xor false), patch.figure-glide (a later round: units step one cell at a time; the sprites made now are what a glide needs), patch.display-atomic-switch (the 28 MHz redraw shows the new view in well under a frame with no second screen).
- Design, default build (original pace, original 16 colours): the game runs unchanged; every unit tile becomes a hardware sprite on top of its own unchanged ULA tile. Hook 0x779C notes the element id (unit when A >= 200); hook 0x83F6 shows sprite k (k = view cell 11*row + column, 121 slots, stateless) with the tile's 16x16 graphic in the tile's own ink when the id was a unit, and hides sprite k for any other tile at that cell (map cells, the cursor 0x8714, the menu and fire-mode tiles). Patterns: the unit graphics (6 normal, 5 fire-mode) are fixed tables in RAM, built once at start (4-bit, palette offset = the ink). The view redraws 0x843C / 0x847A run at 28 MHz with the sound 0xA70F kept at 3.5 MHz, padded to the original's time (pace window) and R set to the original's M1 count: the same pace, the new view appears at once instead of a visible wipe (the smoothness route).
- Design, NXC option `Faster computer turns` (off by default; owner 2026-12-20: "incorporate those types of speedups into an option in the NXC"): only while (0x8C5D) is not 0 (the computer's turn, CALL 0x6415 and the waits after its shots), the pause 0x8587 returns at once with R advanced by 260 M1 (BC, A and flags kept), and 0x6415 runs at 28 MHz with 3.5 MHz islands at 0xA70F. The human turn, the turn-start wait 0x6265 of the human side and every human menu keep the original timing. Game results are the same as the original's (R kept), only quicker.
- Figure outline: none needed: the unit tile is opaque in the original (ink on paper 0 over the whole 16x16 cell), so the sprite carries the whole tile, ink pixels in the ink and the rest in the paper colour 0, on black ULA paper; the shared `No figure outlines` option leaves the paper pixels clear, which looks the same.
- Sprite look: solid inside the figure, front hides back; units never overlap (one per map cell).
- Default 1: met: every unit (element ids 200-254 through 0x779C, both tile tables, every caller of 0x83F6 that draws them) becomes a sprite at its view cell; ids 187-193 share unit graphics (0xF04F-0xF10F) and stay on the ULA unless B1 finds they are figures (B1 reads their writers).
- Default 2: met: the map, the panel, the text and the menus stay the game's own ULA output; the build changes no screen byte (verify: memory compare at every hook).
- Default 3: met: units sit one per cell and do not overlap; a later tile at a cell replaces the sprite there (draw order kept).
- Default 4: met: each unit's colour is its tile's own ink from the table (ink 4, 5 or 6 per unit type, 0x77A9 LD A,(HL)), the colour the original shows.
- Default 5: met: the screen clear 0x7596 hides all sprites; a char print 0x82F2 from any caller other than 0x83F6 into a view cell (unit, object and message screens) hides that cell's sprite; B1 searches every screen writer into the view area (LD HL/DE,0x4000-0x5AFF, the row table 0x82C2) and hides there too.
- Owed (listed): unit glide between cells (patch.figure-glide) and any in-between views are a later round; the computer turn's time split (redraw / line traces / waits / sound) is not measured (no recording); which unit screens draw over the view is read at B1.
- Verify (no recording, as jetpac): a free run from the start (difficulty key, then the machine's keys N, C, Z, I, J, 0) with the memory compare at every hook, plus unit tests on the game's own routines from captured states: (1) 0x843C / 0x847A at several view origins and both tile tables: screen and memory identical, R identical, time within the pace window; (2) 0x83F6 for each unit id, a floor id, the cursor: the sprite slot shown or hidden with the right pattern, position and colour; (3) 0x8587 option hook: BC, A, flags and R identical to the original for R entry values 0-255; (4) CALL 0x6415 from a captured computer-turn state (0x8C5D = 1, units deployed), original against the option build: memory 0x5B00-0xFFFF and R identical at 0x6497; option off: the build is byte-identical in time to the original.
- Blitter evaluation: not used because the per-tile work is one sprite attribute write (4-5 bytes, below the crossover, lesson.blitter-tiny-copies-cpu) and the 11 unit patterns are uploaded once at start; no DMA job, so nothing to gate by core version (no-blitter path is the only path).
- Design asks: effects, outlines, see-through, colour differs, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: nothing failed at A0: the machine reached gameplay on the first attempt, no key was needed from the owner] failed: none.
- [none: no new technique this stage] worked: none.
- [none: nothing failed at A1: the design rests on byte-checked facts (computer-turn flag 0x8C5D, pause 0x8587, RNG R reads)] failed: none (A1).
- [none: the chosen cards are used as written] worked: none new at A1.

## Friction
- reuse: [none: no known engine fits; the tile drawer and char printer shape is like other cell-copier games but each keeps its own engine]
- retries: [none: no attempts lost; one counted attempt]
- environment: [none: the machine record and survey took about 10 minutes, then the check ran past the 600 s tool limit and was moved to the background]
- hand-rolled: [none: runner dis and refs only; at A1 two short read-only Python looks at the tile tables 0xD2F0 / 0xD5F0 through simrun.addr_view]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: the shared lesson list was shown but none was used at A0]

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: units as sprites over unchanged tiles, padded 28 MHz view redraw, NXC option Faster computer turns off by default; bulk, standing answers).
