# way_of_the_tiger_1986_kixx (48K, martial arts fighting game, figures over backdrop)

Techniques: `patch.scratch-redirect`, `patch.tail-restore`

## Next session
Stage: B3 done, merged as a contribution (first round). Verified only against a machine-played recording (6001 frames, a fight from about frame 253): the record labels it machine-played and is deferred to a person. The recording (way_of_the_tiger_1986_kixx.rzx, MD5 3241f3dbd7d5d307d6f2956c6cf3f16a) is held privately by the owner, not in the public reference set (owner 2026-12-19: recordings are not public); a check without it cannot replay. Owed: (1) a person's playthrough recording, then re-verify; (2) pace: the build measured about 20% slower than the original in play (copier hook 1,005,717 T a call against 50,540; no pace limiter; candidates: hoist the per-byte mode test out of the cut loop, DDMA constant fills for the plane clear and refill); (3) hardware test on a Next; (4) colours provisional. Start with: python tools/runner.py -d FOLDER next.

## Snapshot and start (0b)
48K, PC 0x5FA6, IM 1, DI, SP 0x5FFE, border 0; plain .nex boot: no proven-safe tail location, converter default used, simulated boot MISMATCH (BC, DE, HL), the user tests it on the Next at the A1 question.

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 95% of the 120 s analysed). GATE: CHECK, 4 CALL sites to 24299 (0x5EEB) never reached. Clash: NONE measured in 6001 machine-played frames (a warning only; the machine reached menu screens, not a fight).
- Open call 23715 -> 24299: none. plotter, 3840 pixel / 480 attribute bytes; machine search found nothing. Disposition: entry. Evidence: the hook sits at the routine entry 0x5EEB (site local.window.draw); the caller at 0x5CA3 is `CD EB 5E CALL 0x5EEB` and passes no register: the routine's own first lines `0x5EEB LD HL,0x4021 / 0x5EEE LD DE,0x0700 / 0x5EF1 CALL 0x5EF9` set everything, so the hook sees the same state as at the two reached callers (0x5D46, 0x5FAD). The routine only clears pixel rows to 0 and sets attribute 71 (a window), no figure: the hook hides the sprites (default 5).
- Open call 23860 -> 24299: none. plotter, 3840 pixel / 480 attribute bytes; machine search found nothing. Disposition: entry. Evidence: the hook sits at the routine entry 0x5EEB (site local.window.draw); the caller at 0x5D34 is `CD EB 5E CALL 0x5EEB` and passes no register: the routine's own first lines `0x5EEB LD HL,0x4021 / 0x5EEE LD DE,0x0700 / 0x5EF1 CALL 0x5EF9` set everything, so the hook sees the same state as at the two reached callers (0x5D46, 0x5FAD). The routine only clears pixel rows to 0 and sets attribute 71 (a window), no figure: the hook hides the sprites (default 5).
- Open call 24363 -> 24299: none. plotter, 3840 pixel / 480 attribute bytes; machine search found nothing. Disposition: entry. Evidence: the hook sits at the routine entry 0x5EEB (site local.window.draw); the caller at 0x5F2B is `CD EB 5E CALL 0x5EEB` and passes no register: the routine's own first lines `0x5EEB LD HL,0x4021 / 0x5EEE LD DE,0x0700 / 0x5EF1 CALL 0x5EF9` set everything, so the hook sees the same state as at the two reached callers (0x5D46, 0x5FAD). The routine only clears pixel rows to 0 and sets attribute 71 (a window), no figure: the hook hides the sprites (default 5).
- Open call 24513 -> 24299: none. plotter, 3840 pixel / 480 attribute bytes; machine search found nothing. Disposition: entry. Evidence: the hook sits at the routine entry 0x5EEB (site local.window.draw); the caller at 0x5FC1 is `CD EB 5E CALL 0x5EEB` and passes no register: the routine's own first lines `0x5EEB LD HL,0x4021 / 0x5EEE LD DE,0x0700 / 0x5EF1 CALL 0x5EF9` set everything, so the hook sees the same state as at the two reached callers (0x5D46, 0x5FAD). The routine only clears pixel rows to 0 and sets attribute 71 (a window), no figure: the hook hides the sprites (default 5).
- Machine-played calls: 13 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer block copy: 40475 (0x9E1B) writes 66% of pixel bytes by block copy, 40451 (0x9E03) copies too; 24299 (0x5EEB) and 24313 (0x5EF9) are plotters (panel areas); 40483 (0x9E23) draws 2048 pixel bytes at y 0-63; 40707 (0x9F03) draws 825 bytes at y 164-187. No interrupt accepted in 6001 frames (interrupts off, CPU paced).
- inferred: 0x9E1B and 0x9E03 copy a back buffer in 0xE000-0xEAFF to the screen.
- observed (B1 probe, frames 1-2000): the recording DOES fight: frames ~253-1998 run the main loop 0x9CDF (242 passes) with the player (0xA0AC) part plots from 259 and opponent part plots from 573; scenery parts 2646. The A0 line "menus only / not a fight" was wrong.
- observed (disassembly): main loop 0x9CDF: CALL 0x9E49 (buffer rows y 32-63 from y 0-31, clears y 64-127), 0xA3B0, 0xA526, 0xA2D3 (three 5-byte object lists at 0xFAE0, 0xFB44, 0xFC0C; the middle list calls the opponent 0xA412; then the player logic 0xAAF2), CALL 0x9E03 (copies buffer rows y 32-127, bytes 1-30, to the screen; the third band falls into 0x9E1B).
- observed: ONE part plotter 0xA0D6 (5 columns x 6 cells, shift + optional flip) draws scenery and both fighters; 0xA0AC is the player's entry (gfx 0xD790); the scenery call is 0xA3A3 (return 0xA3A6); any other caller is the opponent. 0xA18F is a store inside run-time shift code, not an entry.
- observed: the game prints its text with the ROM font (data reads 0x3E19-0x3FCF): a page at MMU slot 1 must carry ROM 0x3D00-0x3FFF.
- unknown: what 0x5EEB draws at the four unreached sites; fights beyond frame 2000; a second opponent type.

## Patch plan (STANDARD 4-5)
- Routine 0xA0D6: part plotter (scenery and fighters). Evidence: body 0xA0D6-0xA14D, column routine 0xA295 stores at 0xA192 LD (BC),A. Hook h_part.
- Routine 0xA0AC: the player's part entry. Evidence: 0xA0AC LD HL,0xD790 / LD (0xA0E3),HL. Hook h_player (marks type 1, rejoins at 0xA0AF).
- Routine 0x9E03: screen copier (buffer rows y 32-127). Evidence: 0x9E1B LD (0xA1C4),SP, LDI chain 0x9D76. Hook h_copy.
- Routine 0x5EEB: window clear. Evidence: 0x5EFF LD (HL),E. Hook h_window (hides the sprites).
- Routine 0x9F03: HUD plot. Evidence: 0x9F38 LD (HL),A. Not hooked (HUD stays, default 2).
- Chosen: two plane pages (24 = plane 0 ink, 25 = plane 1 mask) at MMU slot 1 0x2000-0x2FFF, the buffer's mirror (buffer - 0xC000); a fighter's part runs the plotter body on each plane; a scenery part drawn after a fighter also goes to the planes (the game's own depth: front pillars stay in front). The copier hook cuts the buffer (AND plane 1), shows plane 0 AND NOT (cut buffer) as 16 x 16 4-bit sprites (40 max, one colour per type by an owner map per tile), clears the planes. Colours (provisional): player blue 0x03, opponent red 0xE0.
- Blitter evaluation: candidate: the plane 0 clear (3072 bytes a copier call: 8 rows of 128 at stride 256 plus 2048 contiguous, a constant fill 0) and the plane 1 refill with 0xFF (same shape) as core 3.03 DDMA constant fills, estimated saving about 83,000 T each (3072 bytes x 27 T of ld (hl),0 / inc l / djnz) of 1,005,717 T a copier call (8 % each), CPU fallback kept (owed, not built here); the other loops cannot use it: the cut (buffer AND plane 1, 6144 byte visits, about 90 T a byte) is AND compositing, the pattern upload is 128 OUT (0x5B) writes a sprite (9 sprites a call, 1232 writes) through the nibble table, the attribute upload is an OTIR of 5 bytes a sprite (48 bytes a call); measured over 6001 frames: plots 9931 (1.65 a frame, worst 5), patched 57,258 T a call against 31,665 original; copier 808 calls (0.13 a frame, worst 1), 1,005,717 T against 50,540; window 2 calls; worst frame 1,237,248 T (a frame is 559,104 T at 28 MHz): the copier alone is about 1.8 frames of 28 MHz time, no pace limiter yet (an owed item: its cut loop tests the mode per byte, about 184,000 T could go by hoisting the test).
- Approved: 2026-12-15, "Defaults" (the user's answer to the design question, defaults 1 to 5)

## Lessons
- [local: scenery drawn after a fighter must reach the planes] failed: a figure plane taken only from the fighters' own parts put scenery drawn later (front pillars) behind the sprites; the verify's buffer algebra caught it at the first fight frame (frame 261, 69 bytes). Fix: once a fighter is drawn in a frame, later scenery parts are drawn into the planes too, and sprites show only plane 0 AND NOT the cut buffer.
- [kb lesson.a-page-over-the-rom-hides-its-font: slot-1 page hides ROM font] failed: a page at MMU slot 1 hid the ROM font the game prints with (rom_paths: 102 data reads 0x3E19-0x3FCF differ). Fix: both pages carry ROM 0x3D00-0x3FFF; hook state, tail restore and register block moved below 0x3D00.
- [local: differential verify at every event] worked: replaying the original and running the hook from the same state at every plot, copier call and window (registers, memory, buffer = (buffer AND plane 1) OR plane 0, screen = ULA OR sprite pixels) found both faults in under 30 s.
- [local: visible colour cell count] worked: the cells with figure ink (8 x 8, play area) were read in the original's and the patched machine's ULA bitmap at every copier call: 20971 cells checked, 0 still holding a figure colour, the original held 20971 (so the check can fail).
- [local: unit cases from kept states] worked: cases from the recording's own states for what it never reaches: a fighter at y >= 128 (original path, planes untouched), all 90 tiles inked (40 sprites shown, 50 counted), and a clock matrix (each hook entered at NR 7 = 0..3 exits at that clock, same state). A player-entry state cannot take a y mutation: the code between 0xA0AC and 0xA0D6 sets y itself; use the part entry.
- [local: the hook runs the original routine inside, so T includes it] process: T a call is the whole routine to its return (hook plus the original routine it runs), so also take the original's T from the same event; the hook overhead is the difference.

## Friction
- reuse: [local: hlib_speed, hlib_commit, hlib_pace, hooklib.NextModel and every_site, simrun.play_rzx, simpool, restore_tail pattern of the Barbarian engine]
- retries: [local: sjasmplus define-prefix substitution turned a site name into 0xA0AC_GFX; renamed the site local.player.gfx]
- environment: [none: no workaround needed]
- hand-rolled: [local: disassembly by a sna2skool wrapper; rom_paths re-run in scratch to list the 102 ROM reads]
- scratch: [local: probe scripts and run_auto.py in the run's scratch folder, not the checkout]

## Technique use
- patch.scratch-redirect: used: the one part plotter run twice on two plane pages; verify IDENTICAL over 6001 frames
- patch.tail-restore: used: start-up tail put back, boot checks OK

## Lesson use
- [none: no shared lesson read beyond the survey list]

## Stage log
- 2026-12-15 stage 0 (intake: survey, gate, notes).
- 2026-12-15 B1: sites final (registered), hooks asm + profile, engine with verify; plain + sprite .nex boot OK; verify IDENTICAL over 2000 frames (241 player, 192 opponent, 2646 scenery plots, 241 copier calls).
- 2026-12-15 B2: record written (mkrecord), visiblecheck report, pace and blitter numbers, unit cases and a clock matrix, 4 negative controls caught; verify IDENTICAL over 6001 frames (808 copier calls).
- 2026-12-15 stage B3 (full verify stamped, notes checked, hand-in zips).
- 2026-12-19 merged into the toolkit (1.2.0): detector moved to the registry, recording labelled machine-played + deferred to a person, slot-1 ROM-font lesson tagged to its kb card; rebuild re-checked against the reference.
