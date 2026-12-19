# three_weeks_in_paradise (48K, Mikro-Gen jungle platformer, same code family as three_weeks)

Techniques: `optimise.pattern-cache`, `patch.pace-limiter`, `patch.tail-restore`

## Next session
Stage 3 (build and verify) done: three_weeks_in_paradise_sprites.nex built, whole recording replayed and stamped; draft PR. Open: owner play on the Next (hardware: none yet), colours are proposals (see Colours), the floating-bus-free pace window is modelled not measured, and the cases under Not covered.
The 48K edition is a separate engine (`three_weeks_in_paradise`) from the 128K release (`three_weeks`): same game and drawing code, every address moved, no banks. Never merged with the 128K engine; its files are untouched.

## Gate (2026-12-13, whole recording 75,688 frames)
1 Identity: BASIC REM "3 Week's in Paradise" "By David Perry" "Mikro-Gen 1985" in the snapshot; the five plotters (prologue FD E5 D9) at 0xE1D3 OR16, 0xE25B M24, 0xE269 Wally, 0xE34E OR24, 0xE3FD M16 match the 128K B82C, B8B4, B8C2, B9B0, BA5F as number-masked instruction streams (97-100 %).
2 Machine: 48K, no paging; ROM never fetched in 75,688 frames, no interrupt accepted.
3 Colour: figure colours are cell attributes in the original; Wally's paint is a read-modify-write of the FA-page paint buffer by 0xC25C/0xC261. No code outside the copiers tests figure cells (readers of 0xF700-0xFAFF: 0xC25C, 0xD563/0xD56F blit side copy, 0xD091 room 21 effect, 0xA495 text, bulk reads 0xA8A8/0xBA44/0xA4E9). Not the attribute-shadow class.
4 Figures: plot entries OR16 32,514, MASK16 23,844, WALLY 17,040, MASK24 1,489, OR24 1,490; peak 10 distinct figure plots in one frame (frame 31,798) by the gate, 11 plots and 48 sprites in one commit by the verify (sprite budget 128, 119 distinct graphics); callers: Wally 0xBBD8, creatures 0xE4F1, 0xDA10/DA22, DB92, DB0F/DB1C, E0AC.
5 Pacing: DI loop, no frame sync (as the 128K); the 8-byte LDI copier 0xA68A is byte-identical to 128K 0x70D4.
6 Recording: 75,688 frames (25.2 min), opens on the title, enters play, visits 29 rooms (0-8 and 11-30; rooms 9 and 10 and above 30 never). Nothing loads after the snapshot.

## Sites (48K, proved on this snapshot; docs/sites/three_weeks_in_paradise.json, 36 sites)
Back buffer 0x5B00-0x6AFF (32 bytes a row), save-under list at 0xFB00 (pointer 0xB94F, count 0xF6C7), restore 0xE17E (128K B7D7), blit 0xD50F (line table 0xA2BD, buffer to screen, then attributes 0xF900 to 0x5800), room byte 0xF6CD, tile print 0xE13A (no wrapper, unlike the 128K), attr set 0xD527, front 0xCE9E/0xCE83, wipe 0xD4BE, room built 0xD5DA, effect 0xD08B, clear 0xA4C9. Game variables are the 128K addresses + 0x89F5. Tail 0x6000-0x61FF: 512 first-writes, 0 first-reads over the whole recording.
Start: 48K, PC 0xA791 in RAM, IM 1, DI, SP 0xFFF0, border 0; plain game.nex fails (SP in the paged top) so the tail-restore place is used.

## Design (differences from engine `three_weeks`)
No banks (Wally graphics fixed at 0xE71C, figures at 0xE409+), hook page and stubs in a free page as the 128K, fixed ink per figure family by graphics address (Wally bright yellow), Layer 2 front cells as the 128K, the pace window of the blit. Dropped: go-behind scenery, the colour store, Enhanced mode (see Design changes and Not covered). Default outline: none (modes off / black as the 128K).
Blitter evaluation: not evaluated in this conversion (the notes record no blitter costing; pace is modelled on the CPU side) (docs/DDMA.md).
Colours: Wally bright yellow, the others by the table in docs/profiles/three_weeks_in_paradise_figs.json (bright white, red, cyan, green, blue, yellow by graphics range, carried over from the 128K table by byte identity).

## Verification (stage 3, measured; the engine's own replay, nexclash/three_weeks_in_paradise.py)
Whole recording 75,688 frames replayed on the ORIGINAL game; at every hook site (14 kinds, 409,643 pairs) the original code and the hook run from the same state and are compared: all registers, all memory outside the screen and two dead-stack bytes, MMU and speed restored, no port access, interrupts off. 17,040 commits (+151 after wipes): the sprite layer against an independent plot model (16,334,557 sprite pixels), the ULA play area against the original's clean buffer, Layer 2 against the front tiles, 17,191 restores equal to the game's own, at most 48 sprites and 11 plots in one frame. Unit: 160 edge cases, 2 full-log, 12 pressure commits, guard and effect cases.
Result: IDENTICAL, PASSED and stamped (run 2 of the finisher, 1,056 s; run 1 failed, see Lessons). Boot OK for all four builds; ROM paths: every byte the game runs is as recorded, 75,688 frames each.

## Negatives (counted with runchecks.negatives: 16 of 16 DETECTED, 0 missed, 0 unreached)
14 broken builds replay on the recording and are all DETECTED (the first 3,000 frames suffice for 13 of them); the room 21 effect one needs the whole recording (the recording reaches room 21 at frame 37,208 and the effect runs 74 times; DETECTED there by the ULA play area check, 19 cells in the first 37,300 frames). One control, "plots survive the restore", is NOT reached on the recording: a probe over all 75,688 frames counted 17,619 restores and none with a plot pending, so it is carried by its unit case (guard: plots survive the restore!, DETECTED) and counted caught through the unit case, as Fred does. The 128K engine reaches that case only on its t128_pend recording.

## Pace (modelled, not measured on JNext or hardware)
The blit's pace window (lib/hlib_pace.asm) repays hook time: from e_bl to the end of the attributes the machine stays at 28 MHz and the wait leaves the original blit's time. Figures from the verify's own per-blit timing (simulator T, uncontended, hooks counted at the 3.5 MHz T rate): the original blit 98,872 T, the hook path adds 117,600-119,700 T at 8 plots (a first blit after a wipe 1.73 M); hook time per game frame 163,914 T. At 28 MHz that is one eighth in real time: about 20,500 T of 3.5 MHz time per game frame against 98,872 T of the original blit alone, so the window has room and the game keeps the original's pace. Not checked: the window's constants are the 128K's (frame 311 lines, blit target 538.6 lines measured on JNext in 128K timing); this edition runs in 48K timing (312 lines of 224 T), so a small drift (about 2 percent at worst, unmeasured) is possible. `python -m nexclash.pace` was not run (no update-keyed key schedule for this snapshot). Next: measure on JNext with a probe at 0xD50F.

## Colours
Wally bright yellow; the other figures by graphics range (docs/profiles/three_weeks_in_paradise_figs.json, 24 ranges): bright white, red, cyan, green, blue, yellow; the nibble per range is in that file. Carried over from the 128K table by byte identity: every figure frame the recording draws (119 distinct graphics) is byte-identical to one 128K frame. Visible colour was checked in three places at every commit: (1) the 512 play-area attribute cells (16 x 32) of attribute memory against the clean attribute copy (the painted copy while room 21's effect is up): 8,724,480 (17,040 commits x 512) cells compared; the figures deliberately leave the room colour under them, so no cell carries a figure colour; (2) the colour of each sprite pixel (palette nibble plus line) against the plot model with the fixed colours: 16,334,557 pixels; (3) Layer 2 front cells against ink and paper of their clean attribute (the count is not printed by the report). The palette line is not tested (all figures use line 0).

## Not covered (recording scope)
- Go-behind scenery depth (palms, trunks, flowers hiding figures) from the game's own front cells only; no go-behind item tables, so a figure never goes behind a scenery item the front routine does not print.
- Enhanced mode and the colour store (the 128K's painted figures); not built here.
- About 132 figure-table blocks the recording never draws stay in the room colour (no entry in the figure colour table).
- The palette line (a second sprite palette line) is untested; all figures use line 0.
- Not reached: the hut door, game over, rooms 9, 10 and above 30, any restore with plots pending (unit case only).
- Hardware: none; pace modelled (see Pace).

## Lessons
- [kb lesson.shared-code-with-converted-game-prove-by-bytes] worked: the builder's `twfind.py` (a number-masked instruction-stream search of a 128K address in the 48K disassembly) mapped 10 hook sites and 4 tables in one call each, and the game variables as one shift (+0x89F5). Applies to any edition pair sharing code; not to a re-assembled game.
- [doc docs/SITES_PLAYBOOK.md §1. Start with the table (first commit)] failed: the analyst's site names (plot.or16 and the like) broke the vocabulary rule, so the sites check refused the table; the builder renamed them to standard or local.* names (one rework, not a logged retry). Warning sign: names carried over from the 128K notes instead of docs/sites/vocabulary.json.
- [local: the blit-range constant of this engine's own verifier, met in its first quick run] failed: SCREEN, the range the verify treats as "screen written by a hook", covered the pixel area only, so the blit's attribute copy to 0x5800 gave 424 false differences in the first 3,000 frames; it now runs from the pixels to the printer buffer (pixels and attributes).
- [local: this engine's replay hands hooks a plain list for memory, met only by its own simulator wrapper] failed: the plain-list replay memory needed a wrapper object before the hook views worked (builder's note; cost not logged).
- [kb lesson.shared-graphics-colour-identity] worked: figure colours were proved, not guessed: every figure frame seen in the 48K recording (119 graphics) is byte-identical to one frame of the 128K figure table, so the 128K fixed-colour families (24 ranges plus Wally) carry over keyed on the match, never on the 128K address. It does not colour the about 132 table blocks the recording never draws (room colour).
- [kb lesson.prove-free-memory-by-access-scan] worked: the tail 0x6000-0x61FF was proved free over the WHOLE recording (75,688 frames): 512 first-writes, 0 first-reads; the analyst's 3,000-frame proof alone would not have covered the later rooms.
- [local: 48K tile print entry 0xE13A, met only by this port] failed: the 128K tile routine sits behind a bank wrapper (0xB787); the 48K entry 0xE13A has none and its first instruction is LD HL,E13A, so the 128K hook could not be copied and was re-derived from the 48K bytes.
- [kb lesson.negative-control-must-reach-path] failed: the builder set the plan of two controls to [] after the first 3,000 frames never reached them, and wrote "room 21 not reached" for the whole recording; doccheck then failed the engine contract (negatives must be counted with runchecks.negatives; an unreached one is not a pass). A probe over all 75,688 frames showed the recording DOES reach room 21 (from frame 37,208, 74 effect runs), so that control now runs on the recording (DETECTED); the restore guard stays on its unit case (17,619 restores, none with a plot pending). Warning sign: a plan of [] reads as "not applicable" in the log.
- [kb lesson.negative-control-must-reach-path] failed: the finisher's first reach probe counted plot calls since the last blit and showed 6 pending plots at a restore at frame 1219; the engine had none: the room build (0xD5DA) also drops the log. One negative run on that frame stayed NOT DETECTED before the cause was found. Take the reach count from the engine's own state or reset at every hook that drops the log. The verify's report does not print its own reach counters (plots pending at the restore, effect runs per room): only the debug run did.
- [probe tools/probes/rzx_census.py] worked: a pure-Python replay of the ORIGINAL with before-hooks over the whole recording took about 4 minutes against about 18 for the paired verify, which is the cheap way to find the frames a negative control needs; the existing rzx_census.py does the frame part on the C simulator (not used here, found late). The state counter was game-specific and stays in the scratch folder.
- [kb lesson.front-layer-check-against-clean-buffer] failed: run 1 of the full verify failed at frames 11,408 and 25,252 with 4 Layer 2 pixels wrong: the front-cell check read the ORIGINAL buffer, where Wally's mask edge sat over a front tree cell (pixels x=23 and x=32 of rows 37-38), while Layer 2 shows the tile in front of the sprites by design; the hook's restored clean buffer matched Layer 2. Five debug prints in about 20 minutes found it; the check now compares with the clean buffer. The 128K verifier has the same line (not touched; no recording there tripped it). Warning sign: 4 pixels at a figure's plot edge only.
- [kb lesson.windows-crlf-doc-budget] failed: `sed -i` in Git Bash stripped the CRs of two CRLF files (a profile, the engine module), turning a one-line change into a whole-file diff; rewritten with Python in binary mode. Check `git diff --stat` after an in-place edit of a CRLF file. The record json came out LF from the stamp writer although its index copy is CRLF.
- [local: this profile's signature field is read by no detector, found by the finisher] failed: the profile carried the 128K signature bytes (ed7303a9) at 0xD50F; the 48K game holds ed7325d5 there. The detector tests the sites table, so nothing noticed; corrected from the snapshot.
- [kb lesson.analyst-builder-split-and-batch-integration] process: the stamp pins the hashes of the files read when a run starts, so edits made while a run is in flight cannot be stamped; the finisher made every engine, profile and record edit first and launched the stamping run last (run 2). The first full run (1,477 s, run by the builder's launch) failed on the front-cell check, the second passed in 1,056 s.
- [local: this engine's colour check compares the ULA to a model, not to the original's attributes] process: the original's figure cells carry the figure colour; the build shows the room colour under a sprite, so attribute memory is compared with the clean copy and the sprite colours with the fixed-colour model (see Colours).

## Design changes
- Go-behind removed: the 128K engine hides figures behind scenery through item tables, a colour store and the Enhanced mode, all in banked memory. The analyst's plan was to rebuild the go-behind tables for the 48K addresses; the builder dropped it (Layer 2 front cells only, from the game's own front routine) because the tables moved and one recording gives no proof (the 128K proof rests on 16). The earlier hook asm still carried go-behind references.
- The asm2profile step was retried once from stale V_GBD and h_gb references left in the hooks after the removal (cause design-change).

## Friction
- reuse: [kb lesson.shared-code-with-converted-game-prove-by-bytes: the 128K engine's hook asm, stubs and pace library were the base; every address re-derived by stream match]
- retries: [local: two retries, design-change (asm2profile rerun from stale V_GBD and h_gb references after the go-behind removal) and verifier-mistake (full run 1 failed on the front-cell check reading the original buffer); both are failed bullets above]
- environment: [kb lesson.windows-crlf-doc-budget: Git Bash sed -i strips CRs from CRLF files; use Python binary rewrites]
- hand-rolled: [none: the stream matcher and the reach probe are probes for this game pair, kept in the scratch folder]
- scratch: [local: twfind.py and twalign.py (128K to 48K stream matchers) answer the 128K-48K pair only; the reach probe is covered by rzx_census.py for the frame part]

## Technique use
- optimise.pattern-cache: used: 119 distinct graphics, at most 48 sprites in a commit, far below the 128-sprite budget, so no pressure on the pattern cache
- patch.pace-limiter: helped: the blit's pace window (lib/hlib_pace.asm) repays the hook time; the figure is modelled (see Pace)
- patch.tail-restore: helped: tail 0x6000, proved write-first over the whole recording
- tools/probes/rzx_census.py: no help: found late, after a pure-Python probe was written (see the probe bullet)

## Lesson use
- lesson.shared-graphics-colour-identity: helped: it named the check that made the colours provable
- lesson.negative-control-must-reach-path: helped: it is the rule the unreached controls were measured against

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 18 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 19 tool calls.
- 2026-12-13 stage 2 (gate analysis: same game as 128K three_weeks, identity and sites proven by bytes): about 1.5 h, about 60 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 3 (build, hooks asm and engine by the builder; finisher: negatives counted with runchecks.negatives, room 21 effect negative on the recording, front-cell check fixed, whole-recording verify stamped, notes (hours and calls are the finisher's session only)): about 2.5 h, about 130 tool calls, 2 retries (design-change, verifier-mistake).
