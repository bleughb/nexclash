# eugene_lord_of_the_bathroom (128K snapshot of a 48K game: a Manic Miner hack, "Eugene - Lord of the Bathroom")

Techniques: `detect.buffer-layout-producer`, `detect.gameplay-screen-readers`, `detect.pacing-structure`

## Next session
Stage: 2 design decided (analysis only, no engine yet). Inputs: game.z80 (128K snapshot), rec.rzx (human, 53,415 frames, all 16 caverns). Start with: build `nexclash/eugene_lord_of_the_bathroom.py`, `asm/eugene_lord_of_the_bathroom_hooks.asm`, its own verify, registry row and detector (the sites table docs/sites/eugene_lord_of_the_bathroom.json is committed); the design and every trap are in "Design" below.
Open: hook build, verify, record, colour sheets; "Not covered" list below.

## Snapshot and start (0b)
128K snapshot, 7FFD = 0x10 (ROM 1 = the 48K BASIC ROM, bank 0 at 0xC000, normal screen). PC 0x8753 in RAM (inside the main loop, not a loader), IM 1, DI, SP 0x9CFE, border 0.
128K answer (measured, whole recording): the game is a 48K game snapshotted on a 128K machine. Port 0x7FFD is never written after the start (7FFD stays 0x10 in all 53,415 frames), no AY port is used (no 0xFFFD / 0xBFFD access, no 0x7FFD or AY port load in the game code), no ROM code runs, and the only port outs are 0xFE (border / beeper); input is keyboard half-row reads only (no floating-bus read, no HALT, no EI). Bank 0 at 0xC000-0xFFFF is used as plain extra RAM (room data from cavern 5 up, graphics, a room-6 picture): every byte of it is touched in the recording. Banks 1, 3, 4, 6 are empty, bank 7 holds 198 stale bytes. So the 128K-snapshot rule applies: the engine brings its own verify module.
Identity (measured): the title scroll text in the snapshot reads "MINER TECH PRESENTS EUGENE LORD OF THE BATHROOM! GAME ENGINE BY MATTHEW SMITH. GFX ... AND ADDITIONAL CODING BY ERIX1": agrees with the title. Cavern 0 is "The Runaway Turds"; the last, "And finally... The Lab" (room 15), prints a victory text.

## Suitability and coverage (stage 0, updated)
Moving figures: yes. Survey of the whole recording (53,415 frames): pixel memory redrawn through 98% of the time, back buffer composer, 12,612 loop passes (median 4 frames each, 2 to 147). The recording plays all 16 caverns (0-15), reaches the end sequence (all six end-figure plots at 0x9046-0x9073 ran once) and the game-over path. Not reached: 0x873C (HUD icon when variable 0x845D = 7, drawn at the lives row, a static HUD figure, stays on the ULA), 0x91D7 (falling Kong: Kong's standing plot at 0x9206 is a bare RET in this game, the code runs 521 times in cavern 7 with no figure), and the title screen with its scroller.

## Observations (basis; scope: this recording)
- measured: this is the Manic Miner engine. Same-address byte runs of 16 or more cover 3,436 of the 4,096 bytes 0x8400-0x93FF; the plotter 0x8FF4, text printer 0x92CB, air bar 0x8A3C, Willy 0x923A/0x927F, guardian loop 0x8DAA, the composer 0x873F-0x87D3 are byte-identical, and 14 of the 15 hook-site windows of the Manic Miner engine (cavern load call, 4 guardian-type plots, falling Kong, item, portal, Willy, both blits, title, game-over, end) match at the same addresses. The one difference among them: Kong standing (0x9206) is a RET here. The Manic Miner table lists the end-sequence window 0x9040 by its first bytes only; the end figures differ (end HL).
- measured: the hack's additions (the differing spans, read from the code): per-cavern extras at the end of the cavern load (0x8AA9-0x8AAF: room 6 clean-pixel picture from bank 0 0xF000 into 0x7000; unconditional copy of the 256 Willy frame bytes to 0x8200 from 0x93DC, room 8 from 0x94DC; self-patches at 0x859E); the guardian frame select (0x8DD2: rooms 7 and up except 9 and 15 force bit 7 of E, so frames 4-7); room 15 attribute animation routine 0x8D73 (replaces Manic Miner's Solar Power beam); extra rooms' graphics and tables in bank 0.
- measured: drawing. Plotter 0x8FF4 (16 rows of 2 bytes, DE graphic, HL buffer, C bit 0 = collision AND then OR). Buffers: 0x7000 clean pixels (top two thirds) and 0x5E00 clean attributes are loaded by the cavern draw; each pass LDIRs them to 0x6000 / 0x5C00, figures plot into 0x6000 and paint 0x5C00, then 0x87AB LDIR 0x6000 -> 0x4000 and 0x87D1 LDIR 0x5C00 -> 0x5800. Callers by figure: horizontal guardians 0x8DEB, Eugene 0x8E39 (cavern 4), Skylabs 0x8EC9 (cavern 13), vertical guardians 0x8F3B (caverns 8, 10-12, 14), items 0x8FAB (8 rows, overwrite), portal 0x8FEF (C = 0, overwrite), Willy own OR loop from 0x927F. Direct-to-ULA plotters (HUD, not moved): lives 0x8727 (2,436 calls), title, game over, end figures.
- measured: attribute / pixel reads (whole recording). The ULA is never read by logic: pixel reads are the screen-clear LDIRs (0x86BB, 0x90A2, 0x86E9) and Willy's OR at 0x92AB/0x92B0 four times (the direct-to-screen game-over/end draws); the only attribute read is the end-sequence fill (0x9C4A, 511). Logic reads the buffers: 0x5C00 by Willy's cell tests (0x9262/0x9273/0x927A, 75,671 each), items, crumbling floor, conveyors (0x8B21..0x8B48, 0x8BEE, 0x8F7B, 0x8E65, 0x8AD4, 0x8CE2); 0x6000 by the plotter collision (0x8FFB-0x900A) and Willy (0x92AB/0x92B0); 0x7000 by the cavern effects (0x8BC2, 0x9114-0x9152). Same as Manic Miner: an attribute shadow is NOT needed; the buffers stay exactly as the game leaves them.
- measured: pacing: 0 interrupts accepted, no HALT, no EI, no floating-bus read; speed is set by the loop's own work, so hook time slows the game (same as Manic Miner). Pass work: two LDIRs and the figure plots; no frame sync to design around.
- measured: sprites per pass (every pass, by caller): Willy 1, horizontal guardians up to 7, vertical up to 5, Skylabs 4, items up to 5, portal 1, Eugene 1; the peak per pass is 18 (cavern 12: 6 + 5 + 5 + 1 + 1), 17 in caverns 11 and 13. The Manic Miner engine's 16 slots are too few.
- measured: free memory: printer buffer 0x5B00-0x5BFE untouched, but 0x5BFF is READ once (a Willy cell test at the top-left corner, CP (HL), PC 0x8CBF): the Manic Miner counter byte at 0x5BFF is not usable. Bank 0 has no free byte. 0x9D01-0xB3FF is untouched in this recording but holds the title scroller text and data; do not take hook state from it.
- inferred: guardians take the game's own paint colour (IY+0)&0x7F, Willy ink 7 on background cells, items cycle, portal paint 0x808F, Eugene white / cycling: as in Manic Miner (games/manic_miner.md table); the figures DO have colours of their own, set by the game.

## Patch plan (STANDARD 4-5)
- Chosen: detect.buffer-layout-producer (0x7000 / 0x5E00 clean layers behind the copy), detect.gameplay-screen-readers (measured: nothing reads the ULA), detect.pacing-structure (no interrupts; hook time is slowdown). No card covers "change the blit source"; the design is the Manic Miner engine's (games/manic_miner.md), with the three changes below.
- Rejected: patch.attribute-shadow (nothing reads the ULA attributes), patch.preserve-r (R not read), patch.xor-shadow and patch.xor-overlay-keep-ula (drawing is OR / AND), patch.scratch-redirect (the game's own buffer already is the scratch). optimise.pattern-cache: not needed (22 patterns).
- DDMA: not used; the per-pass cost is a few thousand T (docs/DDMA.md: no blitter case here; the two LDIRs stay).

## Design
Same as Manic Miner: change only the sources of the two screen LDIRs (0x87A2 HL = 0x7000, 0x87C8 HL = 0x5E00), so the ULA shows the clean scenery and every figure comes from a hardware sprite placed at its plot call. The LDIR lengths are unchanged, so timing moves only by the hook time. Colour: the visible clash goes because the ULA attribute cells are the clean cavern attributes (0x5E00): the figure paint in 0x5C00 (the cells under and beside a guardian, Willy, item, portal) never reaches the screen; each sprite carries its own ink (the game's painted ink) on its own palette entry.
Changes against Manic Miner (all proven by the diff above):
1. Cavern load hook runs the load FIRST (`call` the load, then build patterns / palette, keep every register), because this game copies the Willy frames to 0x8200 inside the load. Manic Miner builds before the load (jp); here the Willy patterns would be one room stale, room 8's variant wrong.
2. Room 15 attribute animation: 0x8D73 copies one of four attribute sets (phase 1 0x95DC, 2 0x97DC, 3 0x99DC, 4 0x97DC; phase 0x9218, counter 0x9219) into the dirty 0x5C00 after all figure paint, so the original shows pure set colours. The attr blit hook in room 15 must take the set as the source, not 0x5E00: after the animation call the phase has advanced when the counter reads 1, so shown phase = phase - 1 (4 if phase = 1) in that case (measured: at all 1,099 room-15 attribute blits the dirty buffer equals that set except exactly the 4 portal cells; the raw phase is wrong in 275 of them). The portal is painted after the animation (0x8FE2), so the 4 portal cells show the set under the portal sprite. The extra-life fill case (HL = 0x5DFF on arrival) stays as in Manic Miner. Manic Miner's Solar Power beam (cavern 18 and the 0x77 cells) does not exist here; drop that case.
3. NSPR 24 (peak 18). Counter byte at 0x5BFE, not 0x5BFF. No Kong standing site (RET), keep the falling-Kong site (unit case only).
Not hooked (stay on the ULA): lives icons (HUD), title, game over, end figures, the 0x873C HUD icon, air bar, score, text.
Depth: the game's own order (plot order = slot order, higher on top; portal last). Colour proposal: the game's own ink per figure type, as Manic Miner (Willy white, each guardian its record's paint, items cycling, portal its attribute, Eugene white / cycling); the owner's one-colour-per-type default is not needed because the game paints its figures; a fixed colour table is the fallback if asked.
Sprites off: title, game over, end sequence (the three hide hooks). No menu or pause screens exist.

## Not covered (the recording does not show; unit cases only)
Falling Kong (0x91D7), the 0x873C HUD icon (variable 0x845D = 7), the title screen and its scroller, rooms beyond 15 (a room-35 Kong test at 0x8792 has no room data). The extra-life fill (0x87C6) did run in the recording.

## Lessons
- [local: Eugene hack of the Manic Miner engine] observed: a hack that adds code to the cavern load moves the graphics the hook reads (Willy frames written at the end of the load); a hook that ran before the call builds stale patterns, so diff the hack against the solved engine's snapshot and check each differing span against what the old hooks read.
- [local: room 15 animation] observed: the original overwrote the whole dirty attribute buffer after the figure paint, so the clean layer is not the display for that room; check every writer of the dirty buffer (scan --writers) against the clean layer, not only the readers.
- [local: state byte 0x5BFF] observed: a free-looking printer-buffer byte can be read once by the game (a cell test at a map corner); take hook state from the bytes the scan proves untouched, not from the end of the page.

## Friction
- reuse: [none: the Manic Miner engine notes, hook asm and the survey were reused; no tool reuse beyond them]
- retries: [none: no attempts lost]
- environment: [local: scratch probes named dis.py shadow the standard library when run from their folder; renamed]
- hand-rolled: [none: disassembly with the shared simrun disassembler; probes in a scratch folder, dropped]
- scratch: [none: scratch probes (ports, sites, readers, pass counts) dropped, results are in this file]

## Technique use
- detect.buffer-layout-producer: helped: named the clean layers 0x7000 / 0x5E00 and their writers
- detect.gameplay-screen-readers: helped: the reader list proved no ULA read, and found the room-15 attribute writers
- detect.pacing-structure: no help: confirmed no sync; nothing to design around

## Lesson use
- lesson.recorder-128k-not-in-toolkit: used: the 128K snapshot needs the engine's own verify module
- lesson.paging-write-hides-hook-code: no help: the game never writes 7FFD

## Stage log
- 2026-12-13 stage 2 (analysis and design: Manic Miner engine variant proven by bytes, sites table, 4 traps, no engine yet): about 0.5 h, about 75 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
