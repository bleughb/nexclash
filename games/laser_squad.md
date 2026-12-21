# laser_squad (128K, turn-based squad strategy, isometric-style tile map)
Techniques: `patch.preserve-r`, `patch.pace-limiter`, `patch.restore-speed`

## Next session
Stage: B2 in progress 2026-12-21 (record, pace inputs, blitter and visible numbers done; the bulk look does not reach play yet: the start keys stop at the options screen after deployment); next B2 again. Inputs: laser_squad.z80 md5 23b44bbc, laser_squad.rzx md5 a55ba851 (15330 frames analysed, first 15000 plus machine aim.rzx), tape md5 b7816966. Start with: `python tools/runner.py -d FOLDER next` (stage B2).

## Snapshot and start (0b)
128K, PC 0x028E (ROM), IM 1 DI, SP 0x5E33, border 0, 7FFD 0x10 (ROM 1, bank 0). Plain-.nex boot: laser_squad.nex converter default tail (no proven-safe tail location); 128K boot not simulated, owner tests it at stage 1.

## Suitability and coverage (stage 0)
Moving figures: yes (soldiers and shots move square by square on a scrolling tile map; turn-based, so figures are still between moves), but they are tiles of one cell-map renderer, not separate sprites: unclear whether a figure layer can be separated. GATE: CHECK (6 unreached CALL sites, report not a stop). Clash CLEAR 22.9%; no interrupts accepted (interrupts off).
- Open call 32144 -> 24620 (0x7D90 -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 15 bytes away at 32159 (0x7D9F). Disposition: entry - 0x602C XOR A falls into the hooked fill entry 0x602D (screen.clear), hooked by v_clr (hide every sprite, then the displaced LD HL,0x5AFF with A kept, on at 0x6030); 0xB182 / 0x8497 call 0x602D itself; the verifier compares it at every call; disassembly: 0x7D90 CALL 0x602C, the site 0x602C XOR A / 0x602D LD HL,0x5AFF (the hook takes no register in, the call passes none)
- Open call 33628 -> 24690 (0x835C -> 0x6072): none. the survey guesses plotter (read the code), 299432 pixel / 37429 attribute bytes; nearest code run: 1 bytes away at 33627 (0x835B). Disposition: entry - 0x6072 (local.char.print) is hooked at its entry by v_prt (hide the sprite of the view cell printed into, then the original from 0x6075 with HL, DE, AF as pushed); the verifier compares it at every call; disassembly: 0x8356 JR Z,0x835C / 0x835C CALL 0x6072 (A = the character, the cell at 0x5CFE as set by the caller; the hook pushes HL, DE, AF as 0x6072 PUSH HL / PUSH DE / PUSH AF does and runs on from 0x6075)
- Open call 35156 -> 33868 (0x8954 -> 0x844C): none. the survey guesses plotter (read the code), 64262 pixel / 0 attribute bytes; nearest code run: 11 bytes away at 35167 (0x895F). Disposition: fallback - 0x844C is the line-of-fire XOR pixel plotter (an effect, 64262 pixel and no attribute bytes): left on the ULA in the original's look; it is not hooked, NOPped or moved, and a trace pixel under a shown figure sprite is hidden while the sprite shows (games notes: effects)
- Open call 42201 -> 24620 (0xA4D9 -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 1 bytes away at 42200 (0xA4D8). Disposition: entry - 0x602C XOR A falls into the hooked fill entry 0x602D (screen.clear), hooked by v_clr (hide every sprite, then the displaced LD HL,0x5AFF with A kept, on at 0x6030); 0xB182 / 0x8497 call 0x602D itself; the verifier compares it at every call; disassembly: 0xA4D9 CALL 0x602C, the site 0x602C XOR A / 0x602D LD HL,0x5AFF (the hook takes no register in, the call passes none)
- Open call 45229 -> 24620 (0xB0AD -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 27 bytes away at 45256 (0xB0C8). Disposition: entry - 0x602C XOR A falls into the hooked fill entry 0x602D (screen.clear), hooked by v_clr (hide every sprite, then the displaced LD HL,0x5AFF with A kept, on at 0x6030); 0xB182 / 0x8497 call 0x602D itself; the verifier compares it at every call; disassembly: 0xB0AD CALL 0x602C, the site 0x602C XOR A / 0x602D LD HL,0x5AFF (the hook takes no register in, the call passes none)
- Open call 45598 -> 24620 (0xB21E -> 0x602C): none. the survey guesses plotter (read the code), 165888 pixel / 20736 attribute bytes; nearest code run: 196 bytes away at 45402 (0xB15A). Disposition: entry - 0x602C XOR A falls into the hooked fill entry 0x602D (screen.clear), hooked by v_clr (hide every sprite, then the displaced LD HL,0x5AFF with A kept, on at 0x6030); 0xB182 / 0x8497 call 0x602D itself; the verifier compares it at every call; disassembly: 0xB21E CALL 0x602C, the site 0x602C XOR A / 0x602D LD HL,0x5AFF (the hook takes no register in, the call passes none)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: cell copier 0x6107 (writes 77% of pixel bytes, reads cell data 0xED00-0xEDBF, 0xE8C0-0xE93F, 0xEC40-0xEC7F) called by 0x60AF (attribute/cell loop, 12 callers); 0x64F7 draws 407136 pixel bytes plus attributes; 0x6072 and 0x602C copy larger blocks; 0x844C draws 64262 bytes. Interrupts off the whole run; pixel memory redrawn 93% of 306 s. Preview shows deploy screen, map views and unit menus in a 3-D-ish tile style.
- inferred: figures are composed into the cell buffer with terrain (XOR yes) then copied; separating soldiers from scenery will need the compositor, not the copier.
- unknown: whether figure cells carry a distinct tile/id range; figure colours (cells are multicoloured); the 7 open call sites; speed headroom with interrupts off.

## Patch plan (STANDARD 4-5)
- Routine 0x60AF: figure plotter. Evidence: 0x60FB LD (HL),A
- Routine 0x6107: other. Evidence: 0x610B LD (HL),A
- Routine 0x616E: other. Evidence: 0x6178 LD (0x5D00),A
- Routine 0x6181: other. Evidence: 0x618F LD (0x5CFF),A
- Routine 0x612A: other. Evidence: 0x612B LD (0xB715),A
- Routine 0x844C: pixel plotter. Evidence: 0x8493 LD (HL),A
- Routine 0x64F7: character printer. Evidence: 0x652E LD (DE),A
- Routine 0x6072: character printer. Evidence: 0x6098 LD (DE),A
- Routine 0x602C: rectangle filler. Evidence: 0x6036 LD (HL),A
- What the routines do: 0x60AF the 16x16 tile drawer: tile index A -> graphic 0xE8DF+32A, four 0x6107 cell copies at view cell (0x5CFE), then one attribute (0x5D00) on all four cells; every map cell, every unit, the cursor (0x6446, tile 175 attr 0x47) and the panel icons are drawn by it (12 callers). 0x6107 copies 8 bytes from DE to one screen cell. 0x616E the element lookup: map byte A -> (attribute, tile) pair from the table at (0xB716) (0xE65F at deploy, 0xE79F in the battle view; 0x8770 swaps it), then 0x60AF. 0x6181 the 11x11 view redraw in column order (map row stride 80 at 0xD6BF, address by 0x6112) and 0x612A its row-order twin; 0x646C / 0x64B0 redraw view edges (jump table 0x6421-0x6433). 0x844C the line-of-fire pixel plotter (set / reset / XOR, no attribute), an effect. 0x64F7 / 0x6072 the 8x16 and 8x8 text printers (font 0xB139). 0x602C the full-screen clear (LDDR). 0x80B1 the random number routine (0x80B7 LD A,R, then a table at (0x5D9D)); 0x8F5C and 0x94E0 LD A,R feed beeper noise (AND 16, OUT (254),A).
- Measured (machine recording, 15000 frames, reads at 0x617C): map elements 1-75 and 110-127 keep a fixed tile each (terrain, walls, doors, furniture); elements 140-155 have their table entry rewritten at run time (tiles 100-108, 128-139, 160-164, 180 at deploy; 169 in the battle view when not seen): these are the units, one element id per unit, the graphic changing with facing and state.
- Settled from the code: exec.game_reads_r true (0x80B7 LD A,R in the random routine 0x80B1, 10 callers; no LD R,A anywhere); render.composition.xor false for figures (0x610B LD (HL),A plain store; the only XOR writer is the line-of-fire plotter 0x8493, an effect); render.target.back_buffer false (0x6107 writes the screen rows directly); interrupts off (no interrupt accepted in 15330 frames), so the game's own code time sets its pace; design.no_figure_clash true (one attribute per 16x16 tile, 0x60FB-0x6105).
- Chosen: patch.preserve-r (exec.game_reads_r true: 0x80B7 LD A,R; every hook and padded window sets R back to the original count before it returns, so random outcomes stay the original's); patch.pace-limiter (hook.faster_than_original true by design: the view redraws 0x6181 / 0x612A and the edge redraws run at 28 MHz, then the window is padded on the video line count to the original's time; interrupts are off, so FRAMES gives no frame count). Rejected: patch.attribute-shadow and patch.ink-rectangle-sprites (design.no_figure_clash true: one attribute per tile), patch.xor-overlay-keep-ula and patch.xor-shadow (render.composition.xor false for figures; the XOR line trace is an effect kept as the original), patch.scratch-redirect (render.target.back_buffer false), patch.figure-glide (a later round: units step one cell at a time; the sprites made now are what a glide needs).
- Design, default build (original pace, original 16 colours; owner 2026-12-20 smoothness route): the game runs unchanged; every unit tile becomes a hardware sprite on top of its own unchanged ULA tile. Hook 0x616E notes the element id (a unit when its id is in the unit range found above, settled at B1 from the unit count (0xB639) and the roster at (0xB72A)); hook 0x60AF shows sprite k (k = view cell 11 row + column, 121 slots) with the tile's 16x16 graphic in the tile's own ink when the element was a unit, and hides sprite k for any other tile drawn at that cell (terrain, the cursor, fire-mode tiles). Patterns: built from the game's tile graphics at 0xE8DF when a unit's table entry changes (the graphics themselves have no writer). The view redraws 0x6181 / 0x612A and the edge redraws run at 28 MHz with the beeper sound kept at 3.5 MHz, padded to the original's time and R set to the original's count: the same pace, the new view appears at once instead of a visible wipe.
- Design, NXC option `Faster computer turns` (off by default; owner 2026-12-20: "incorporate those types of speedups into an option in the NXC"): during the computer side's turn only, its moves and redraws run at 28 MHz with R advanced as the original (game results identical, only quicker); B1 finds the computer-turn flag and entry by reading the turn loop. The human turn and every menu keep the original timing.
- Figure outline: none needed: the unit tile is opaque in the original (ink on its paper over the whole 16x16 cell), so the sprite carries the whole tile; it looks the same as the original with the shared `No figure outlines` option.
- Sprite look: solid inside the figure, front hides back; units never overlap (one per map cell).
- Default 1: met: every unit (element ids of the unit range through 0x616E, every caller of 0x60AF that draws them) becomes a sprite at its view cell.
- Default 2: met: the map, the panel, the text and the menus stay the game's own ULA output; the build changes no screen byte.
- Default 3: met: units sit one per cell and do not overlap; a later tile at a cell replaces the sprite there (draw order kept).
- Default 4: met: each unit's colour is its tile's own attribute ink from the table (0x6177 LD A,(HL)), the colour the original shows.
- Default 5: met: the unit, object and message screens are drawn by the text printers and the screen clear 0x602C: the clear hides every sprite, and a print into a view cell hides that cell's sprite.
- Owed (listed): unit glide between cells (patch.figure-glide) and in-between views are a later round; the line-of-fire trace 0x844C stays on the ULA as the original (an effect, item a); the computer turn's time split is not measured yet (B1).
- Verify (machine recording, interrupts off): a replay with the memory compare at every hook, plus unit tests from captured states: 0x6181 / 0x612A at several view origins: screen and memory identical, R identical, time within the pace window; 0x60AF for a unit id, a floor id, the cursor: the sprite slot shown or hidden with the right pattern, position and colour; option off: the build is byte-identical in time to the original.
- Pace start: 5-9:4; 45-49:1; 85-89:7; 125-129:SPACE; 165-169:SPACE; 205-209:SPACE; 245-249:SPACE; 285-289:SPACE; 325-329:SPACE; 365-369:SPACE; 405-409:SPACE; 445-449:SPACE; 485-489:SPACE; 525-529:SPACE; 565-569:SPACE; 605-609:SPACE; 645-649:SPACE; 685-689:SPACE; 725-729:SPACE; 765-769:SPACE; 805-809:SPACE; 845-849:SPACE; 885-889:SPACE
- Pace keys: P
- Pace pass: 0x6436
- Blitter evaluation: CPU: no block copy, fill or upload in any hook per call; over the recording's first 6001 frames: tile hook 0x60AF 51,478 draws (8.6 a frame; 1,384 outside the padded redraws, the rest inside them at 28 MHz), one 5-byte sprite attribute write or up to four 1-byte hides a call, 1,069 T of hook time a call outside the redraws (1,478,812 T over the original's); print hooks 0x6072 / 0x64F7 18,640 calls (3.1 a frame), one 1-byte hide at most, 225 T a call over the original (4,192,650 T); clear 0x602D 17 calls, 121 one-byte hides (6,667 T a call); the four view redraws 414 calls at 28 MHz padded to 1,106 lines (real / original 1.0011); worst frame: one view redraw (121 tile draws, up to 121 attribute writes, inside the pad). The 66 figure patterns (8,448 bytes) go up once at start by the setup, not per frame. Below the crossover (lesson.blitter-tiny-copies-cpu): every per-call write is 1-5 bytes; no DMA job, so no core 3.03.00 DDMA gate; the CPU path is the only path.
- Visible colour proof: method: after each view redraw every shown figure sprite against the original's screen cells under it (all 64 pixels opaque, ink where the screen has ink, the cell's attribute colour); over 6001 frames: 1,064 visible cells checked, 0 still figure-coloured (the ULA showing through or a pixel that differs), 1,064 figure-coloured in the original.
- Pace (simulator, the recording's first 6001 frames): hook time over the original 5,900,687 T = 983 T a frame (1.39% of a 70,908 T frame) outside the padded redraws, most of it the print hooks' view test at 3.5 MHz; the 128K pace itself comes from the emulator meter.
- Design asks: effects, outlines, see-through, colour differs, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: survey ran as printed, nothing failed this stage] failed: none
- [none: nothing new beyond the printed steps] worked: none
- [none: the A1 redesign rests on byte-checked facts (R read 0x80B7, element table rewrite for units)] failed: none (A1).
- [none: Rebelstar's design (same author) gave the shape: units as sprites over unchanged tiles, padded 28 MHz redraws, R kept; techniques only, no shared code] worked: reading a sibling game's notes first cut the A1 reading to one routine family.
- [kb lesson.hook-overwrites-neighbouring-entry] failed: the clear hook at 0x602C (XOR A / LD HL) covered 0x602D, a fill-with-A entry called from 0xB182 and 0x8497 that the recording never reaches; B1's hook-span check caught it; moved to 0x602D (0x602C's XOR A falls into it).
- [kb lesson.prove-free-memory-by-access-scan] failed: the converter's 128K tail just below SP (0x5DEE) held 2 bytes read first (ROM-path check); worked: a read-before-write scan over the whole recording gave the deep stack 0x5DA3 (patch.tail_addr), and showed 0x4000-0x5D02 written first.
- [kb lesson.fast-draw-must-pad-to-original-time] worked: the view redraws' original time spreads 251,794-253,609 T with the view's contents; one fixed pad of 1,106 lines sits inside it, and the verifier's pace window allows that spread (PAD_LOW).
- [none: R deltas came straight from the verifier's "R: add N" lines in one run] worked: hook R deltas measured by one replay (tile 116, prints 122, clear 120, redraw 11 from the R read before the pad).
- [none: unit cases only] failed: unit positions at char row 23 made the original itself read past its row table (into a patched site) - cases the game never draws; removed from the cases.
- [kb lesson.scripted-keys-must-reach-game] failed: the dry run's pass (cursor draw 0x6436) runs on the deployment screen, so the dry run passed while the look saw a still screen with no figure; the person's key list replayed in the simulator drifts (no frame lock).
- [local: the line-of-fire trace is this game's own XOR effect] process: the line-of-fire trace (XOR pixels at 0x844C) stays on the ULA; where it crosses a shown figure the sprite hides it while it shows.

## Friction
- reuse: [none: no earlier game with a similar cell copier in the kb]
- environment: [none: no workaround needed]
- hand-rolled: [none: no missing command]
- scratch: [tool nexclash/tailplace.py] one read-before-write scan over the full recording (simrun on_read/on_write) to choose the tail; no toolkit step offers it for 128K.
- retries: [tool tools/runner.py] the B1 open-call `entry` disposition wants Z80 disassembly words in the evidence; a prose description failed the notes test once.

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage A1 (design: units as sprites over unchanged tiles, padded 28 MHz view redraws with R kept, NXC option Faster computer turns off by default; bulk, standing answers).
- 2026-12-21 stage B1 (engine laser_squad: tile/print/clear hooks + padded redraws in the alt ROM, 66 patterns, tail 0x5DA3; verify IDENTICAL 2603 frames, unit cases pass, 7 of 7 negatives caught; hook time 742 T a frame outside the padded redraws).
