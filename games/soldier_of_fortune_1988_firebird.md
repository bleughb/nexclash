# soldier_of_fortune_1988_firebird (48K, side-scrolling platform action, elemental quest)

Techniques: `patch.xor-overlay-keep-ula`, `patch.tail-restore`

## Next session
Stage: B3 (2026-12-20): owner's look given ("Look passes"), lessons promoted to their shared targets, full verify with stamp, finish proof, hand-in. Owed after the hand-in: in-emulator pace, the hardware check that the colour-fill stores into ROM are dropped, and rooms past the one recorded. Earlier: B2 (2026-12-20): colour fills dropped (OR operand into ROM), text cut hook, visible-colour proof, record written; the B2 check decides the stage. Earlier: B1 built (2026-12-20): hooks, engine, both .nex builds and `auto --quick 2000` pass on machine.rzx; the B1 check decides the stage. Inputs: Soldier of Fortune (1988)(Firebird)[a].z80 (md5 f9290117, a cracked snapshot; the owner approved using it on 2026-12-20 because the original is no longer on the owner's games database), machine.rzx + aim.rzx (machine played, 6,871 frames). Next: maintainer intake (game pull request, reference files), then the owed items above.

## Snapshot and start (0b)
48K, PC 0x0298 (ROM), IM 2 with interrupts off, I = 0x3F, SP 0xFFF8, border 0. The snapshot is taken before the game starts. The plain-.nex build fails: SP is in the paged top 16K, so no place for the start-up tail (survey asks for --tail on memory the game never reads before writing).

## Suitability and coverage (stage 0)
- Moving figures: unclear (49% of seconds redrawn); the preview shows a hero and a monster walking over a scrolling map, so figures move.
- Gameplay reached: yes, the preview shows the hero sprite and a monster inside the game window, HUD with score, lives, diamonds.
- GATE: OK, every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 10 (recording: machine.rzx + aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- Figure plotters: 0xCA2F-0xCEFF, 0xD431-0xDB8F: the plotters, and the scenery renderer that erases by redrawing
- observed: IM 2, handler JP at 0xFDFD (vector table 0xFE00-0xFF00 filled 0xFD) entered 1,819 times in 6,871 frames; pacing frame-wait; xor yes. Writers: 0xD431 (1.1 MB pixel bytes, 77% block-style stack writes), 0xC2F3 and 0xC280 (cell printers, 8 rows per call, text and HUD), 0xEAEC / 0xEAEE (clear screen), sprite writers around 0xCB16 and 0xCD4D..0xCDA2 (read, XOR, write).
- observed: machine controls: start Y, ENTER, SPACE; key 7 moves ink down; the code reads ports 0x7FFE, 0xDFFE, 0xEFFE; the machine found one room set only.
- inferred: 0xD431 draws the tile background by stack writes, the sprite writers XOR over it on screen (no separate back buffer).
- inferred: 0xCB18 XORs the screen byte with sprite data (read, XOR, write back); 0xCD4D writes the 4-wide sprites; 0xD3D5 PUSH DE fills tiles; 0xC304 prints 8 font rows; 0xEAEC clears pixels and attributes.
- unknown: which keys are left, right, jump, fire; the survey's "back buffer" guess at 0xC4C0-0xC4FF; the figure colour model.

## Patch plan (STANDARD 4-5)
- Routine 0xCB16: figure plotter. Evidence: 0xCB18 LD (DE),A
- Routine 0xCD4D: figure plotter. Evidence: 0xCD4D LD (DE),A
- Routine 0xC2F3: character printer. Evidence: 0xC304 LD (DE),A
- Routine 0xEAEC: other. Evidence: 0xEAF8 LDIR
- Chosen: none: 0 eligible, 20 deferred; design.no_figure_clash, routine.display_only_effects and screen.gameplay_reads_figure_pixels are not settled (the XOR plotter reads the screen it draws on, so patch.xor-overlay-keep-ula and patch.xor-shadow wait on a B1-style probe). Rejected: none ruled out.
- Blitter evaluation: CPU: 338 pattern bytes a frame on average (0.44 figures a frame, 768 bytes each in one block of 6 x 128 through the byte -> nibble table, worst frame 6,450 T for one figure end), 85 window bytes a frame saved and XORed in rows of 6, and 253 text cuts in 2,000 frames that send again only the cut sprites' 128-byte patterns (worst 3,890 T a call): below the crossover. The upload is a table expansion of each screen byte into four pattern bytes, not a copy, so neither DMA nor the blitter can do it, and the 6-byte window rows are tiny copies with an XOR (lesson.blitter-tiny-copies-cpu); scene-entry hides are NextReg writes (354 T a call). Measured by the B2 replay, machine.rzx 2,000 frames.
- Design asks: effects, see-through, outlines, colour differs
- Pace start: Y then ENTER then SPACE
- Pace pass: 0xA146
- Approved by standing answers of 2026-12-19 (sha256 0fdb1ef8e4a3320b4e92fe04cd83fa6c8f5aada9cea8b7fa62a7cc40a7c2ce03): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-20, pace 0.97 (simulator) is below 1.00 of the original: it passes the 0.95 minimum, but the hooks are to be made faster when next open
- Look owed: 2026-12-20, B2 passed on the bulk picture checks (4 moments, pace 0.97 (simulator); pictures in the run folder's look/); the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Look: 2026-12-20, "Look passes" - the owner's answer in chat, relayed by the coordinating session, to the question "Does the Soldier of Fortune look pass, so it can go on to the hand-in stage?"

## B1 probes (predicates settled; scope: machine.rzx 6,001 + aim.rzx 870 frames)
- render.composition.xor true for the figure pixels: 0xCB16 LD A,(DE) / XOR (HL) / LD (DE),A and 0xCD6D LD A,(DE) / XOR L / LD (DE),A; the same plotters overwrite attributes (render.paints_figure_attributes true: 0xCB02 and 0xCD4D..0xCD53 LD (DE),A with the entry's colour).
- screen.gameplay_reads_figure_pixels false: pixel readers are the plotters' own XOR, the scenery renderer's edge-join OR (HL) (0xD18A, 0xD19C, 0xD1CF, 0xD1E1, 0xD309, 0xD31F, 0xD353, 0xD369, 0xD210, 0xD222, 0xD397, 0xD3AD), the clear (0xEAF8 LDIR), a HUD cell copy (0xA690) and the screen packer 0xA887 (whole screen into the 0xEBFD work buffer, display only). Attribute readers: 0xC178/0xC180 (HUD cell 0x5A88), 0xEB04 (clear), the packer. Not reached: other levels.
- design.figures_in_front true: standing answer 3 (depth as the original) and the original draws figures last: the list dispatcher 0xC9FA runs inside the renderer after each tile row (0xCA05 CP E against the row key), XOR on top, no mask.
- One plot per scenery pass: 0xCA22 (JP (IX), one per figure) 1,589 times, 0xD431 1,568 times in 6,000 frames: no XOR erase pass; the next pass redraws the scenery over the figure. Clear 0xEAEC once.
- IM 2 handler 0xA223 returns with RET and no EI: interrupts are off everywhere but the frame wait 0xA25F (EI, spin); the renderer and plotters use SP as a data pointer, so a hook there must not push.
- design.no_figure_clash, routine.display_only_effects: not needed by the design; no_figure_clash goes to the B2 visible-colour gate.

## B1 build design (patch.xor-overlay-keep-ula: ULA bitmap unchanged)
- Chosen at B1: patch.xor-overlay-keep-ula (render.composition.xor true: 0xCB18 LD (DE),A; design.figures_in_front true: standing answer 3). Rejected: patch.xor-shadow (the renderer ORs onto the screen and packs it: every such writer would need a fold; overlay keeps them exact).
- Figure-cell colour kept as the original in this build (attributes untouched). The one-byte change (OR operand 0x58 at 0xCAF6 and 0xCD49 to 0x38, the fill stores go into ROM) stays a note: untested, needs a hardware round (Open below).
- Hooks as built (alt ROM image at 0x386E, hook page 26 mapped at slot 4 by NEXTREG 0x54 only, own stack in that page, the game's SP saved there, no push on the game's stack): 0xCA1E figure start (stores SP to the list pointer as the game does, saves the 6 bytes x 32 rows window at DE, then JP (IX)), 0xC9FA list-loop head = figure end (window XOR save = the figure's toggled pixels; 6 sprites of 16x16, 4-bit patterns, palette offset = the entry's ink + bright from 0xCC7C; up to 21 figures, the rest left to the ULA and counted), 0xD431 scene entry and 0xEAEE clear pixels (hide every figure sprite). 0xEAEC is not hooked: 0xEAEE is called directly (0xA8B6, 0xAD9A, 0xAFB3).
- Window measured (scratch measure, machine.rzx 2,000 frames): 861 passes, 882 plots (0xCD15 854, 0xCCA3 20, 0xCA2F 6, 0xCB6F 2), at most 2 figures a pass, writes within dy 0..23, dx 0..3 of DE; interrupts off at every dispatch.
- Verify: registers and memory equal to the original at every hook event; per plot the toggled pixel set since the last hide equals the shown sprite pixels (end/hide hooks and frame ends); other writes over a shown figure's pixels counted (0xC304 text printer: 235 in 2,000 frames, a B2 look item).
- Printer buffer: the game reads 169 bytes of 0x5B00-0x5BFF before writing them, so both builds keep it (keep_printer_buffer, boot checked with NEXLOAD); the start-up tail is put back from the alt ROM (card patch.tail-restore).

## Verify (B2)
Changes at B2 (2026-12-20): (1) the figure-cell colour fills are dropped: the OR operand 0x58 at 0xCAF6 (attr.writer + 7) and 0xCD49 (local.attr.writer4 + 7) is 0x18 in the sprite build, so every fill store (0xCB02, 0xCD4D/4F/51/53) lands at 0x18xx-0x1Bxx in ROM and is dropped; the cells keep the scenery's colour and the sprites carry the figure colour. (2) local.text.cell (0xC2FD, LD DE,(0xC32B)) is hooked: the printer writes all 8 rows of a cell (LD (DE),A at 0xC304), so in the original any figure pixels there are covered by the text; the hook zeroes those bytes in every shown figure's kept window and sends that figure's patterns again (the B1 "235 writes over shown figure pixels" item: real and visible, a message printed over the figures at frames 297-371, cells 14-16 of rows 5 and 7). (3) Pace (2026-12-20, after the owner unparked B2 on pace 0.94): the text and list loop hooks pick their path by a vector in the hook page (LD HL,(vec) / JP (HL), no flag changed): with no figure shown, or no plot pending, the hook is only the displaced load at the game clock; the busy paths switch to 28 MHz before any test. A text cut sends again only the patterns of the sprites that lost a pixel (bit mask per figure; a byte already empty is no cut), the plot's own upload is the same routine with all six. Game timing unchanged: no pace limiter, no wait added or removed.
- Visible colour: method: at every frame end, the colour cells under the shown figure sprite pixels, read in the modelled colour map of the build (fill stores sent to ROM dropped; every plot run whole with the colour operands to prove it) against the map with no figure fills. machine.rzx 2,000 frames: cells checked 11,076; cells still holding a figure colour 0; the original had 11,034 (most of the play area is colour 0x00, so the figures show only through the fill's 0x45).
- Colour-operand proof: all 882 plots run whole (dispatch to loop head) on the original and with the operands: pixels and all memory equal but 117 cells the original's fill changed; the clipped plotter leaves bit 6 of D' clear (6 plots), run in lockstep until D'/D agree again (about 300 instructions), nothing else differs. No game read of a colour cell the build has different (all colour-cell reads compared). No fill store past the colour cells.
- Text cut: 253 printer bytes over shown figure pixels cut from the sprites in 2,000 frames; verify truth removes the 8 pixels of every byte the printer writes from the figures shown, the sprites compared at every plot and frame end.
- Pace, per hook (machine.rzx 2,000 frames, the verify's estimate: 300 T a speed switch plus the 28 MHz work / 8, so it over-counts the fast paths that switch nothing): text cell 3.12 a frame, 401 T a call, worst 3,890 (was 499, worst 6,629). Before the pace fix: dispatch 0.44 a frame, 1,603 T a call; figure end 3.88 a frame, 1,003 T a call, worst 6,450; scene entry 0.43 a frame, 354 T; clear 2 calls, 312 T; mean 6,315 T a frame, worst frame 95,095 T.
- Pace, simulator (keys 9,8; Pace start and pass as below; 1,500 frames): 0.97 (original 661 passes, converted 640; busy T a pass 158,471 against 163,672); no keys 0.99 (652). Before the fix 0.94 (622) and 0.95 (625). By hook, keys 9,8: list loop 6,704 T a pass (91% at 28 MHz: the plot's XOR and upload), text cell 3,211 (63% at 3.5 MHz: the fast path's page map and vector), dispatch 1,529, scene 259.
- Emulator pace: owed. No emulator was set up for this run; the simulator pace report stands until a JNext or hardware pace run.
- Default 1: met: every figure the list dispatcher plots is a sprite, from all four plotter entries seen (0xCD15 854, 0xCCA3 20, 0xCA2F 6, 0xCB6F 2 of 882 plots); figures past the cap of 21 a pass stay on the ULA and are counted (0 in the recording).
- Default 2: met: scenery, HUD, score and text stay on the ULA: no pixel write of the game is changed, and the text printer's cells cover the figures as in the original (text cut).
- Default 3: met: the original draws figures after their tile row with XOR, on top of the scenery; the sprites are in front of the ULA; text printed later covers them as in the original.
- Default 4: met: each figure's sprites take the ink + bright of its list entry's colour byte (0xCC7C), the colour its fill gave the cells in the original (0x45 / 0x44 in the recording).
- Default 5: not covered: no menu, pause or message window with figures shown was reached in the machine recording (one room), so no hook turns the sprites off for one; the scene entry and screen clear hide every figure sprite, and the in-play message text covers figure pixels by the text cut (as the original), not by turning sprites off.

## Lessons
- [kb lesson.window-check-both-ways] worked: PASS on the 500 frames of finish-proof start 1.
- [card patch.xor-overlay-keep-ula §Probe and stop] process: count plots per scenery pass before choosing when a sprite ends: one dispatch per pass (0xCA22 1,589 times, 0xD431 1,568 times in 6,000 frames) means the next pass ends it, two means an XOR erase pass.
- [deferred Open: reconsider when a hardware round tests ROM writes under the alt ROM mapping] process: a figure-cell colour fill whose high byte comes from OR 0x58 can be sent into ROM (OR 0x18, slot 0: 0x38 would land on the hooks' own alt ROM span) instead of hooked; built at B2, proven by a whole-plot differential in the simulator, hardware untested.
- [local: the clipped plotter keeps the fill's row byte in D'] failed then fixed: changing the OR operand also changes D' after the clipped plotter (EXX after the fill); a whole-plot differential showed it, and a lockstep run showed it is overwritten after about 300 instructions without reaching anything else; verify now runs every plot whole and the lockstep on each such plot.
- [deferred Open: reconsider when another overlay game prints text over figures] process: an overlay that keeps the ULA must also take figure pixels away when a later opaque writer (here the text printer) covers them; count "other writes over shown figure pixels" by writer and hook any opaque one (here: keep each figure's window, zero the covered bytes, send its patterns again).
- [deferred Open: reconsider when the vocabulary is next revised] process: design.figures_in_front reads "false when figures keep the game's own depth rule", but an XOR game's own depth already puts figures in front (standing answer 3); the definition should say which.
- [doc docs/ENGINE_TEMPLATES.md §New engine checklist] failed: the detector by `T.accepts(snap)` refused the game inside the converter (a z80tonex snapshot has no .machine); the is128 + T.check form works.
- [card patch.restore-speed §Failure lookup] worked: a hook called many times a pass and idle in most (text cell 3.7 a pass, list loop 9 a pass) paid its stack switch and idle test at the game clock; a path vector in the hook page (LD HL,(vec) / JP (HL)), set where the state changes, made the idle path the displaced load only: simulator pace 0.94 to 0.97.
- [local: this game's text printer covers figures cell by cell] worked: sending only the sprites that lost a pixel (and no cut for a byte already empty) took the text hook's worst call from 6,629 to 3,890 T.
- [local: the alt ROM span ends at 0x3D00 with the tail restore after the hooks] failed then fixed: the faster hooks grew the code past the tail restore's free span (the build refused); folding the plot's full upload into the masked one (mask 0x3F) saved the bytes.
- [local: the renderer and plotters use SP as a data pointer] worked: hooks that never push on the game's stack: map the hook page at slot 4 by NEXTREG 0x54, save SP into it, run on an own stack there, put page 4 back before returning.

## Open
- 0xCAF6 / 0xCD49 OR 0x58 to 0x18 (figure-cell colour into ROM, built at B2): a hardware round must confirm the stores are dropped with the alt ROM on for reads (NEXTREG 0x8C = 0x80).
- Next speed saving (pace 0.97, simulator, keys 9,8): the next saving is the plot's upload in the list loop hook (91% of its time at 28 MHz: skip the table for empty bytes, or inline the byte -> pattern step), then the text hook's fast path page map.
- Recording machine-played, one room set: other levels, other plotters' paths and the fill past the colour cells are not reached.
- design.figures_in_front definition for XOR games: reconsider when the vocabulary is next revised.
- Owed at the hand-in (B3, 2026-12-20): in-emulator pace (only the simulator's 0.97 so far), the hardware ROM-write drops above, and further rooms (a person's recording).

## Friction
- reuse: [local: the overlay engine is this game's own; scaffolding from the template engines only] new engine, hooks and verifier written for this game.
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no workaround]
- hand-rolled: [none: no missing command]
- scratch: [local: measure_plots.py measured this game's plot window only] kept in the run folder, not a probe.

## Technique use
- patch.xor-overlay-keep-ula: used: the design (ULA bitmap unchanged, figures covered by sprites).
- patch.tail-restore: used: start-up tail put back from the alt ROM (SP in the paged top 16K).

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 B1 started (Claude Opus 5.5): probes, predicates, design, sites table; stopped early before the hooks.
- 2026-12-20 B1 build (Claude Opus 5.5): hooks, engine, both .nex builds, auto --quick 2000 passed on machine.rzx.
- 2026-12-20 B2 (Claude Opus 5.5): main merged (local origin/main, no fetch), colour sites, text cut hook, plot differential, visible-colour report, record.
- 2026-12-20 B2 unparked by the owner ("Unpark it", pace 0.94) (Claude Opus 5.5): path vectors in the text and list loop hooks, masked resend; pace 0.97.
- 2026-12-20 stage B3 (B3: owner's look, lessons to shared cards, full verify stamped, finish proof (1 state, 500 frames), hand-in).
