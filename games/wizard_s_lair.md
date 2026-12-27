# wizard_s_lair (48K, Wizard's Lair, Bubble Bus 1985, arcade-style maze action)
## Next session
Stage: B2 to be re-run for the 2026-12-28 build (margin, outline, fixed colours, no attribute squares); A0, A1, B1 done, B2 passed 2026-12-22 for the first build. The recording is a machine playthrough, not a person's: it proves only the code it reached. Inputs: wizard_s_lair.z80 (snapshot, ad5be4c835c2 is the clean dump's MD5 prefix), wizard_s_lair.rzx (machine played, 70764 frames). Start with: B1 (engine unknown, stage 1 builds a new engine). A1 done: XOR figure plotter 0xDF70, overlay keeping the ULA, hooks at its 4 CALL sites.

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler, an interrupt just taken), IM 1, interrupts on (DI shown at entry), SP 0x5E01, border 0. Plain .nex boot: tail at 0x5D03, simulated boot OK.
- Handled by: not a loader snapshot. The top stack word is 0x0BDF, a return into the ROM print routine (0x0B24 area) reached from game code via a CALL, so the game itself was printing text when the interrupt hit.
- Snapshot code: 20 code bytes differ from the clean dump at 0xC747, 0xC74B, 0xC765, 0xC769, 0xC770, 0xC774, 0xC77B, 0xC77F: they are the keyboard-port operands and BIT masks of the game's own input reader (IN from ports 7FFE/F7FE/EFFE vs BFFE/DFFE/FDFE/FBFE, BIT 0/4/3 vs BIT 4/1/0). They are the control selection (key set) the recording author chose in the game's menu, not a trainer or POKE. Keep: the build restores nothing and converts what the recording shows.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixels redrawn through 92% of the analysed time; one copier 0xDF70 writes 86% of pixel bytes; confirm in preview.png at B1).
- GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- No open calls (GATE OK); Machine-played calls: see the check output, nothing open below machine-played.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xDF70 screen copier (576 pixel bytes a call, 10177 calls) called from 0xC739, 0xBD10, 0xBF6A; 0xBD1C screen copier (5280 bytes a call, 88 calls); 0xBC39 and 0xBD46 attribute writers; 0xEAC7 small cell plotter (8 pixel bytes a call, 20854 calls); ROM 0x0B24 prints text. Pace frame-wait, IM 1, 14434 interrupts in 15001 frames, XOR yes, clash CLEAR (35.3% of frames). Self-modifying code 14 bytes (0xC751, 0xDB0D-0xDC68 area).
- inferred: 0xDF70 copies a composed buffer (0x5B00 area, 0x5C80, 0xDF40) to the screen, so figures are composed elsewhere; scan the writers of those buffers at B1.
- unknown: 29 screen writers never ran in the first 15000 frames (UNPROVEN list in the survey); the rest of the recording (55764 frames) was not surveyed.

## Patch plan (STANDARD 4-5)
- Routine 0xDF70: figure plotter. Evidence: 0xE01F LD (HL),A
- Routine 0xBC39: attribute writer. Evidence: 0xBC7C LD (HL),A
- Routine 0xBD58: other. Evidence: 0xBD73 LD (HL),A
- Routine 0xBB69: other. Evidence: 0xBB6E LD (HL),0
- Routine 0xBD1C: erase. Evidence: 0xBD3D LD (DE),A
- Routine 0xBD46: attribute writer. Evidence: 0xBD50 LD (HL),B
- Routine 0x65CF: erase. Evidence: 0x65D6 LD (HL),A
- Routine 0xEAC7: other. Evidence: 0xEADB LD (BC),A
- Routine 0xDEA9: character printer. Evidence: 0xDEDA LD (BC),A
- Routine 0xCEDD: erase. Evidence: 0xCEE1 LD (HL),0
- Routine 0xCF3A: other. Evidence: 0xCF48 LD (HL),A
- Roles: 0xDF70 is the only figure plotter and draws straight to the screen (no back buffer: the survey's "copier" reading 0xDF40-0xDF7F is the blank graphic 0xDF3E it XORs for an empty slot). One call walks six 32-byte slot records at 0x5B00 (index in the self-modified LD A,n at 0xDF70): XOR off the old image (record +0/+1 row-table pointer, +2/+3 image, +4 byte column; loop 0xDF8F with SP on the row table 0xDCB4, 0xDF85 LD (0x5CB0),SP), then work out the new one from +5 x, +6 y, +7/+8 graphic base, image = base + (x AND 6) x 24 (four pre-shifts of 3 x 16 bytes), store it in +0..+4 (0xE00A-0xE012) and XOR it on (0xE01D XOR (HL) / 0xE01F LD (HL),A). 0xBC39 then sets each slot's ink (+9) in its 2-3 x 2-3 cells, keeping paper and bright (0xBC79 AND 248 / OR B), and cycles ink 1 cells of the table 0xA7F8 (0xBCFB). Every path to the plotter (lesson.every-path-to-the-plotter): refs finds 4 CALL sites, all ran: 0xC73C main loop (40019 calls in 70764 frames, after EI / HALT 0xC739), 0xBAB7 player death flash (90), 0xBB3D death burst (280), 0xBB50 last erase (4). Census of the whole recording (work probe through the C replay, every new draw: slot, caller, base, x, y, ink): slot 0 the wizard, 9 bases 0xE034-0xE5B4 (inks 1-7; 0xE034 reads code bytes, 166 draws); slots 1-4 the monsters, 24 bases 0x9584-0xA604 plus 0x9344/0x9404 (inks 2-6) and 0x94C4 (ink 7); slot 5 the thrown axe, 16 bases 0xE674-0xE944 at 48-byte steps (ink 7); 0xA6C4 (ink 7, slots 1-4) is the burst a monster or the wizard breaks into (0xBAFE sets it, also main loop 3871 draws); 0xDF3E (blank) is an empty slot, set by 0xBD58 (resets all six at room entry 0xB0F0, 0xB1D2, 0xB1F1) and 0xBB69 (slots 1-5, death 0xBA9E, 0xBAD7, 0xBB4C). At most 6 figures drawn in one pass (all six slots shown in 1153 frames), so at most 12 sprites of 16 x 16. Scenery and text, all on the ULA: room tiles 0xEA65 with the cell plotter 0xEAC7 (12 call sites, 11 ran; 0x6097 never), the 2 x 2 glyph printer 0xDEA9 (pickups and big text; XOR or overwrite by 0xDEA8), ROM text via 0xCE98 / 0xBD10, play-area clear 0xBD1C (callers 0xB180, 0xB360, 0xB46C, 0xB702), full clear 0x65CF, HUD 0xCEDD / 0xCF3A, the lift wireframe 0xDC33 OR (HL). Screen readers: no game code reads pixels (scan 0x4000-0x57FF over 15000 frames: only the writers' own XOR/OR/AND reads); attribute readers 0xAFCD AND (HL) / 0xAFD4 BIT 6,A, 0xC247 CP 64, 0xC2E6, 0xCC21 CP B read the cells around a figure for walls (lesson.figure-colour-cells-read-back-as-map), they test BRIGHT only (BIT 6, CP 64), never ink. LD A,R: none in the snapshot (no ED 5F byte pair 0x4000-0xFFFF); random numbers come from 0xDE44 (SEED 0x5C76).
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0xE01D XOR (HL) / 0xE01F LD (HL),A for every figure; design.figures_in_front true: standing answers item b) with a hook at each of the 4 CALL 0xDF70 sites (C3/CD rewrite at 0xC73C, 0xBAB7, 0xBB3D, 0xBB50): the plotter runs unchanged, then the hook shows one sprite set per slot from the record the plotter just wrote (+2/+3 image, +4 byte column, +0/+1 row) and hides a slot whose base is 0xDF3E; hides at 0xBD58, 0xBB69, 0xBD1C and 0x65CF; detect.pacing-structure (pace frame-wait: EI / HALT at 0xC739 once a pass, then the plotter; hook time goes into the pass, measured at B2). Rejected: patch.preserve-r (exec.game_reads_r false: no LD A,R in the snapshot), patch.xor-shadow (the ULA stays byte for byte: the XOR erase of an old image depends on what lies under it), patch.scratch-redirect (no back buffer: 0xDF70 writes the screen), patch.attribute-shadow (the game reads the attributes in a figure's cells for walls, 0xAFCD / 0xC247 / 0xCC21), optimise.pattern-cache (deferred to B1: about 52 graphics, each 1-2 patterns from the unshifted base image; B1 counts them against 128).
- Chosen (2026-12-28, no attribute squares): the nine cell writes LD (HL),A of 0xBC39 (0xBC7C to 0xBCCA) become LD A,(HL) (same T, R and flags; A is loaded again before use). Nothing restores a painted cell, so scenery kept each figure's ink. The cell readers test bright only; the ink cycling 0xBCD0 writes from its own table (unchanged). Proof: the recording played with and without the writes, memory outside the colour cells equal at every frame (first 20000); the verify runs this and, at every plot hook, the routine beside the original's. The burst 0xA6C4 is now a sprite: unpainted, its XOR would not show on the black floor.
- Blitter evaluation: CPU: a picture is 512 bytes (four 4-bit patterns) sent by OUTINB to port 0x5B from the library; below the crossover (lesson.blitter-tiny-copies-cpu); the CPU path is the only path (docs/DDMA.md).
- Defaults for this game: 1 every figure a sprite: the wizard (slot 0), the monsters (slots 1-4) the thrown axe (slot 5) and the burst, from all 4 plotter callers; 2 scenery, HUD, text stay on the ULA: room tiles 0xEA65/0xEAC7, pickups and glyphs 0xDEA9, ROM text, the HUD bars, the lift wireframe; 3 depth: the original's draw order, slot 5 in front; 4 colour: the slot's own ink (+9) bright, inside and outline black; 5 sprites off in menus and lift screens: every clear (0xBD1C, 0x65CF) hides them all and they come back only through the plotter.
- Default 2: met: the plotter, room tiles 0xEA65/0xEAC7, glyphs 0xDEA9, ROM text, the HUD bars and the lift wireframe all run unchanged and keep writing the ULA (patch.xor-overlay-keep-ula); the verify compares all game memory (screen included) with the original's at every hook exit and found 0 differences over the whole recording (70765 frames, 41150 hook calls).
- Default 3: met: the plotter draws slots 0-5 in order; sprite order is slot order (slot 0 the wizard at the back, slot 5 the axe in front), so a later-drawn figure hides an earlier one; the verify's sprite layer compare (16,476,231 sprite pixels, front sprite wins) matched the figures at every plot hook, and the bulk look item d passed at 4 moments.
- Default 4: met: body = the slot's ink (record +9, the colour 0xBC39 paints: the game's own value, the only one it has for a figure, so monsters keep their per-monster colours), BRIGHT fixed; inside and outline black; no screen byte is read for a colour. Figure draws over a cell that is not bright: counted by the verify (B2).
- Default 5: met: hide_all_sprites (sprite attribute 3 = 0 for all twelve sprites) runs at the slot reset's 3 calls (355 calls), the play-area clear 0xBD1C (385) and the screen clear 0x65CF (6) before menus and lift screens; hide15 hides slots 1-5 at 0xBB69 (11); sprites come back only through the plotter.
- Solid mask: per graphic, the ink pixels of the base image (body) plus every clear pixel not 4-connected through clear pixels to the 24 x 16 box edge (inside), and a 1-pixel outline round both; four 16 x 16 patterns a figure (32 x 32, drawing at 1,1), 32 cached images, 24 sprites.
- Removal paths (each hides the sprite): a slot set to the blank base 0xDF3E by game logic, 0xBB69 or 0xBD58 (the hook after 0xDF70 hides it, and 0xBB69 / 0xBD58 hide at once since the plotter may not run again before a clear); the clears 0xBD1C and 0x65CF (all six); the death sequence draws through the same 4 call sites. Overprints (0xDEA9 pickups, 0xEAC7 tiles, ROM text) never end a figure in the game's state: the slot record still holds it and the plotter redraws it the next pass, so the sprite follows the record, and with the ULA kept the screen under a sprite is the original's. A figure the plotter stops drawing goes at the next plotter return (at most one pass).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: the burst 0xA6C4 (deaths, monsters appearing) is a sprite in the slot's ink (white); the wizard's colour flash (0xBAA8 XOR 5 on 0x5B09) shows through the sprite colour; the ink cycling of 0xBCD0 and the lift wireframe stay as the original.
- See-through effect: no: every figure is XORed with no mask; the XOR over scenery and over each other is how the plotter draws (it garbles both), no designed see-through; standing answer item b makes them solid.
- Figure outline: shape: XOR graphics have no mask; on by default, black, 1 pixel up/down/left/right: the figures cross rock walls of every colour, white and green included, and each other; NXC option to remove it.
- Player colour: game ink 7, bright 1: the slot record +9 is 7 in 34,000 of 39,000 wizard draws of the census (inks 1-6 in the game's own flashes), shown as recorded; white bright as in the rooms' pictures.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d); the unrun tile call 0x6097 and any unrun 0xDEA9 caller are scenery and stay on the ULA.
- Risk: the plotter runs with SP on the row table (0xDF8B LD SP,HL): no hook inside 0xDF70, only after it returns (SP restored at 0xE065); an interrupt inside it would hit the table in the original too (the game calls it right after HALT).
- Risk: graphic 0xE034 reads code bytes (0xE034-0xE0F3) as its image: the sprite takes the bytes the plotter XORed (+2/+3), never a cached copy keyed only by base.
- Risk: pace: hook time adds to each pass; B1 keeps the hook at 28 MHz inside a pace window (card patch.pace-limiter).
- Joystick: none: the game reads Kempston itself (IN A,(C) at 0xC75A with BC = 31, when the control choice at 0xC751 is 1), so no joystick patch.
- Look moment 1: the title page, no figures: the same.
- Look moment 2: two cyan creatures by the door on the left, the skull, the hero beside the green plant: same places; the red stone of the door keeps its red, the plant its green.
- Look moment 3: the hero in front of the green stone of the right wall: solid white, the stone green all round him.
- Look moment 4: four green creatures below the door: same places, solid where two overlap.
- Pace start: 100-110:0
- Pace keys: K:RIGHT
- Pace pass: 0xC73C
- Pace pass why: 0xC73C is the main loop's CALL 0xDF70, once a pass after the frame HALT; dry run (0 at frames 100-110, Kempston right held): 695 passes in 1500 frames, the first at frame 692, 375 in the last quarter.
- Snapshot code: the 20 code bytes at 0xC747-0xC77F that differ from the clean dump are the recording author's key choice (A0); kept.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); g not judged: items the notes keep on the ULA ("the plotter, room tiles 0xEA65/0xEAC7, glyphs 0xDEA9, ROM text, the HUD bars and the lift wireframe all run unchanged an"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; 4 moments, pace 1.00 (simulator; emulator 1.0017); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator; emulator 1.0017); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## B2 (2026-12-22, first build d6f39396)
- Speed: the plotter's call takes a constant 25240 T at 3.5 MHz; h_plot runs it at 28 MHz and waits until 113 lines from its entry (card hook-routine-at-28mhz-in-one-window). Simulator pace 584 / 584 passes, divergence 0.

Techniques: `patch.xor-overlay-keep-ula`

## 2026-12-27 build (margin, outline, parts as data)
- Engine: four sprites a figure, 32 cached images. A library in pages 26-38 of the .nex holds the patterns of the 175 pictures the game's code can give the plotter (wizard 9 bases and 2 monster bases it can be given, 26 monster graphics, the burst, 16 axe bases, four shifts each), found by image address and kind, taken only when the 48 bytes are equal; else the hook builds it (at most one a call). A paint file rewrites the library's patterns and the nine KTAB bytes; entries 4-15 are free (12).
- No figure without its sprite: with run-time builds only, one a call, 414 slot passes in 8000 frames showed the plotter's see-through figure (three a call: pace 0.985). With the library: 0 in 8000 frames, 153 different pictures drawn, all held, 0 run-time builds; loop 0xC73A 0.9992 as before (6 late), plot call constant. The verify fails on any such pass.
- Build 6026f723 of 2026-12-28 (no attribute squares, burst as a sprite): short check (4000 frames) identical, 11 of 11 planted faults caught, every library entry equal to the hook's own build of it. The whole recording is owed with the stamp.
- Pace loop: 0xC73A: 0.9992 worked out over the recording's first 8000 frames: 5225 waits, 6 end a frame late.
- Pace loop: 0xBAB5: 1.0000 worked out over the same frames.
- Pace loop: 0xBB3C: 1.0000 worked out over the same frames.
- Pace loop: 0xBB4F: 1.0000 worked out over the same frames.
- Pace loop: 0xBB55: 1.0000 worked out over the same frames.

## Lessons
- [none: nothing failed at this stage] failed: the survey ran once, no retry
- [local: keyboard-port operand diffs between a recording start state and a clean dump are the player's key choice, not a patch] worked: reading the differing bytes as IN/BIT instructions showed key selection

- [kb lesson.survey-misses-plotters: Wizard's Lair XOR plotter read as a copier] failed: the survey's codescan role called 0xDF70 a "screen copier" (576 bytes a call) reading a buffer at 0xDF40-0xDF7F; disassembly shows a six-slot XOR figure plotter writing the screen (6 x 96 bytes: erase + draw of 3 x 16), the "buffer" being its blank graphic 0xDF3E and the SP-driven row table. Cost: one scan of the buffer range avoided by reading the code first; warning sign: a copier whose call size is a multiple of a figure's size and whose source is a POP loop. Minimal fix: a role signature for XOR (HL) / LD (HL),A pairs fed by POP HL (stack row table) = figure plotter.
- [local: the census probe was a one-off for this plotter's new-image store, not kept] worked: a whole-recording census through the C replay (hook at the plotter's new-image store 0xE013: slot, caller from the stack, base, x, y, ink) named every figure type in about 3 minutes for 70764 frames and showed the slot layout (0 wizard, 1-4 monsters, 5 axe) the first 15000 frames alone would have left partly unseen.
- [kb lesson.every-path-to-the-plotter: Wizard's Lair CALL sites] worked: hooking the CALL sites of a plotter that runs with SP on a table (LD SP,HL) instead of a site inside it keeps hooks off the borrowed stack.
- [kb lesson.displaced-loop-entries: Wizard's Lair slot reset] failed: a 4-byte JP over the slot reset's entry 0xBD58 (LD C,6 / LD H,0x5B) put its own loop target 0xBD5A (JR NZ at 0xBD7C) inside the patched bytes; the verify's "jump into a patched instruction" caught it at frame 656 of the first 800. Fix: the routine stays unpatched and its three CALL sites (0xB0F0, 0xB1D2, 0xB1F1) call h_reset, which hides and then jumps to it.
- [kb lesson.sp-as-data-pointer: Wizard's Lair plotter saves SP] failed: the plotter keeps the caller's SP in game memory (LD (0x5CB0),SP at 0xDF85) before it points SP at its row table, so a hook that called it from its own stack left a different word at 0x5CB0 (memory compare, every plot call). Fix: h_plot moves the caller's return into the state page, pushes h_after and jumps to the plotter at the caller's SP, then puts the return back.
- [kb lesson.cache-correctness: Wizard's Lair 48-byte compare] worked: the pattern cache is keyed by the image address (directory byte (img >> 4)) and compares the 48 image bytes on every hit; unit cases rewrite a shown image in place, and the control that skips the compare (neg_cmp) is caught.
- [kb lesson.rng-stirred-in-wait-loop-breaks-fixed-key-pace: Wizard's Lair menu tune] worked: the simulator pace run without keys read 0.75 while the hooks added 481 T a pass; a frame-by-frame compare showed game RAM first differing at frame 130 (the menu tune's self-modified 0xE9F5, a T-counted beeper loop) after h_cls added about 340 T at the menu, so the converted run met a different game; with keys held the ratio was 0.99.
- [local: the cache holds 64 images and empties when full] failed: over the whole recording 10457 entries were built and the cache emptied 163 times; fixed by evicting one entry not used this pass.
- [local: hookdiff ghost next to dense scenery] failed: hookdiff reported ghosts (first frame 688) for figures the original draws at the same place beside the rock walls (picture checked: the white figure is on the original's ULA under the sprite); the ring test counts the wall ink around the box. Not a build fault; reported as a toolkit snag.
- [kb lesson.added-hook-time-costs-whole-frames: Wizard's Lair pattern builds] failed: builds pushed 3 of 484 passes past the frame; the look moments then showed other figures at the same pass count (c, d) and the divergence check called the in-hook interrupt a hook side effect. Evidence: a probe counting the frame of each pass on the plain and sprite builds; with no builds no slip, a build without the hole fill still slipped pass 25. Cost: about 15 tool calls. Warning sign: B1's worst call 623466 T at 28 MHz.
- [kb lesson.hook-routine-at-28mhz-in-one-window: Wizard's Lair plotter window] worked: the plotter at 28 MHz with a 113-line beam window from h_plot's entry: 0 slips, divergence 0, strict pace 1.000.
- [local: the beam read in h_plot has no retry so its M1 count, and the R delta, stay fixed] process: a read across line 255/256 or the frame's end only shortens that window; the wait's own read retries (R is set after it).
- [local: the verify models the beam from the hook's frame T and jumps a line per repeated poll] process: without it a 2000-frame verify ran past 10 minutes.
- [local: look item c and overlapping XOR monsters, fixed in the toolkit's look (#730)] process: holes are judged per sprite figure, not by the union of overlapping figures.
- [local: a toolkit snag reported to the coordinator, shared code untouched here] failed: tools/bulkmode.py capture: with a control run (rooms differ) and a restart, `seen[2]` is the list `after` (reassigned by `after = side(...)`): TypeError '>' between int and list; a counted check would report "look fault (a: the picture checks could not run)". Minimal fix: name the shots list differently from the start-key frame `after`.
- [local: the outline rows first written one buffer row high] failed: the figure showed one row above its place; found by printing shown and expected figure as two text grids at the first failing hook (about 3 tool calls)
- [local: three builds a call overran the plotter's window, one a call left figures see-through for a pass] failed: 116 late passes in 8000 frames at three; at one, 414 slot passes without a sprite
- [local: pictures made at build time, the hook only uploads them] worked: 0 passes without a sprite and the same loop pace; the directory is keyed by image address >> 4 and the 48-byte compare stays as guard
- [local: the figures' ink stayed in the scenery's cells as squares] worked: a write turned into the read of the same address (LD (HL),A to LD A,(HL)) removes it with the same T, R and flags, no hook; playing the recording twice and comparing all memory but the colour cells proved no read-back in seconds

## Friction
- reuse: [none: no earlier game's code fits this engine]
- retries: [local: the B2 look stopped on item g (attribute squares, figure ink in scenery cells); cured by the paint patch] B1: two hook reworks (reset callers, plotter at the caller's SP), each found by the first 800-frame verify
- environment: [none: no workaround]
- hand-rolled: [none: bytes compared with a short inline script]
- scratch: [local: a figure census probe and a pixel/attribute reader scan kept outside the repo, results quoted in the plan] B1: a whole-recording verify script, a frame-by-frame RAM compare of the pace runs and a slot-record reader, outside the repo

## Technique use
- patch.xor-overlay-keep-ula: used: chosen at A1 (figures XORed straight to the screen, ULA kept byte for byte, sprites at the 4 CALL 0xDF70 sites)
- detect.pacing-structure: used: chosen at A1 (frame-wait HALT 0xC739, pass lead 0xC73C)
- patch.xor-overlay-keep-ula: used at B1: helped (70764 frames identical at every hook, ULA kept byte for byte, 0 figure cells left uncovered)

## Lesson use
- lesson.every-path-to-the-plotter: helped: refs + census found the 4 CALL 0xDF70 sites (death flash, burst, last erase besides the main loop)
- lesson.count-moving-figures-not-plotter-records: helped: slots counted, not plot calls (6 figures, 12 sprites)
- lesson.ld-a-r-means-preserve-r: helped: no LD A,R in the snapshot, preserve-r rejected with evidence
- lesson.figure-colour-cells-read-back-as-map: helped: the attribute readers around a figure ruled out patch.attribute-shadow
- lesson.blitter-tiny-copies-cpu: used: 48-byte images stay CPU
- lesson.hook-stack-below-sp: helped: ENTER pushes 4 words on the game stack before its own; the memory compare allows 10 bytes below SP and nothing else
- lesson.tail-place-needs-no-reader-either: helped: the tail at 0x6020 lies in 0x600F-0x62A8, which no instruction reads, writes or runs over the whole recording and the start path
- lesson.every-path-to-the-plotter: helped at B1: the hide hooks cover every writer of the blank graphic and both clears

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: XOR slot plotter 0xDF70, overlay keeping the ULA, whole-recording figure census, pace lead 0xC73C, start key 0).
- 2026-12-22 stage B2 (stopped before the counted check: plotter window, eviction, build cap; look c open).
- 2026-12-22 stage B1 (hooks: CALL h_plot at the 4 plotter calls, h_blank 0xBB69, h_reset at the 3 reset calls, h_clear 0xBD1C, h_cls 0x65CF; whole recording identical, 7 of 7 negative controls caught; mean pace 0.965 by hook time, worst call 623466 T at 28 MHz after a cache empty: speed revisit owed).
- Colours (agent choice): body = slot ink (+9) bright, inside and outline black.
- 2026-12-27 brought forward to today's rules (margin, outline, parts as data, no colour read from the screen); picture library; B2 check, look and emulator passes owed on this build.
- 2026-12-28 no attribute squares (0xBC39 writes read instead), burst a sprite; B2 check, look and emulator passes owed.
