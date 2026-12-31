# Chase H.Q. (Ocean, 1989, 128K)

## Next session
Stage: 3 (2.1, painted: built and checked in the emulator), then 4 (hardware). Hardware: the published 1.8 and the test copy 2.0 have run on a Next; 2.1 has not ("Hardware checklist"). The owner on 2.0: looks good, not smooth enough, Enhanced speed not noticed.
2.1: `nexclash/chase_hq_painted.py` makes the base build and one build for each of the five lines; the picture pack comes from the paintings, the tunes' file and the phrases ("Inputs"). None of them is in this repository, so no MD5 of a painted build is
pinned here; the package's are in "Results of 2.1". Enhanced colours of 1.8 (`nexclash/chase_hq.py`) are not in 2.1 any more.
1.x builds: `nexclash.py auto` writes `chase_hq.nex` (default), `chase_hq_speed.nex` (Enhanced [Speed]) and `chase_hq_orig_pace.nex` (Enhanced [Orig. pace]), each equal to `nxc.py PATCH GAME --bare [--colours NAME]` of the 1.3 review patch byte for byte,
and boot-checks each. Beside the snapshot (Chase H.Q. (1989)(Ocean)(128K).z80, MD5 cedb31d5860815ef7e871ee249744de5), staged by the record, never in this repo: `chase_hq_loading.scr` (MD5 aed0ca7e) and `chase_hq_art.bin` (MD5 83797b5c; "Inputs"). Without them it builds nothing and says so.
Checks: `selftest.py --game chase_hq` rebuilds and compares the three MD5s (stamp: checked). 2.1's own: `python -m nexclash.chase_hq_checks` (keys, pad, ROM bytes, 15 planted faults); the run over the whole recording was made with an emulator beside the original, not with the toolkit's simulator.
Open: 48 or 25 views a second (`EVERY`, asm/chase_hq_work.asm), the owner's eye on the Next decides; the hardware checklist; an RZX verifier in the engine; compiling the art pages from an in-repo colour map.

## New features
- New feature: Faster road and scenery, original pace as an option
- New feature: Painted scenery: road, sky, cars, panel and every page in 256 colours
- New feature: Enhanced movement: up to 50 views a second at the original's pace
- New feature: Tunes in the race, and voices, each with a line of its own
- New feature: A pad works from the title on, beside the keys

## Facts
- Main loop 8444, player update B063; road geometry B9F4 (called at 846B), road pixels C452 (8471), roadside and traffic 8F5F (849B), screen copy BC3E (84BC). Back buffer F000-FFFF: 128 rows of 32 bytes for screen rows 64-191.
- The game disables interrupts in play and draws with SP. The road renderer reads the printer buffer 5B00-5BFF and writes to ROM while clipping (MMU0 must be the ROM's again before original code runs).
- The tunnel mouth's walls use a self-modified JR at C236 whose offset (C237) is 16 - (A >> 1): a zero-width row lands on C248. A hook site starting at C247 put a JP operand there (1.1 crash fix: the site starts at C248).
- Stage graphics change at 5C00-76F0 per stage; roadside tables at 5CF8 and 5CFE; 21 depth slots sorted at 8F5F.
- The game has no LD A,R or LD R,A (every bank of the plain build scanned; the one hit is the .nex start stub's).

## Design
- Speed: the four drawing routines run at 28 MHz and return at the incoming clock; registers with R and the original SP restored at every wrapper. The render window opens at 8447 and closes at 84BF; its target is the original's quiet-scene time (Speed: 21,120 sixteenths, 85.99 ms), no debt carried. The ten calls to the sound maintenance 83B8 run at the game's clock, each held to the original's quiet-scene offset, so the siren keeps its spacing.
- Start-up: the tail transfers to boot_resume in the hidden ROM, on a private stack, which restores the whole printer buffer (the tail included), R and the registers, then jumps to the snapshot's PC.
- Enhanced colours: a parallel Layer 2 colour buffer follows every original plot in the original order (row hooks installed by colour_init once the game has unpacked its plotters), with a sprite dashboard, Copper horizon split, coloured radio portraits and message pane. Behind one byte, enh_enable: 0 in the default, where colour never initialises (no Layer 2, sprites, Copper, display offsets or row hooks) and the game draws its original pictures through the speed engine.
- Three sets from one source (asm/chase_hq_hooks.asm, CHQ_SET): the default (enh_enable 0); "Speed" (Enhanced at the Speed targets); "Orig. pace" (Enhanced; the final pace target is worked out for each update: 11/16 x the update's own time without limiter waits + 9.96 x road geometry's time + 0.8 x road pixels' time + 12.8 ms, fitted against the original in JNext). They differ only in bank 12 (the hidden-ROM page).
- Banks: alt ROM sources at 45/44 (z80tonex ROM48_BANK / ROM128_0_BANK for this build only), so the default lists banks 0-45 and fits a 1MB Next; the colour sets list 0-109 (header byte 8 = 1792K, a 2MB Next), leaving 110-111 for the menu .nex.
- DMA: Enhanced fills and copies use the zxnDMA from one template (E_DMA, both sources), interrupts already off in play; no core 3.03.00 DDMA or blitter path was evaluated for this engine (the pilot predates that rule); the default (Speed) uses no DMA.

## Version 2.1: painted (asm/chase_hq_painted.asm and what it includes, nexclash/chase_hq_painted.py)
The base build is the plain game: every line of the menu off, the start-up hands over the snapshot's memory, registers and speed; a pad is all that is added. Five
lines beside it: Painted scenery, Enhanced movement (needs the first), Atari ST music, Enhanced speed, Arcade speech.
- Start: the pack is read in two parts. The first has what the title needs, and the painted title is up a second after the game's start; a bar grows on it while the rest is read. ENTER or the pad's button meanwhile is kept for the
  title. The loader shows the game's screen before the game runs, so its colours are black in the build with the first line and are put back by the start (asm/chase_hq_start.asm, `dark`).
- Doors: the main loop at 8444 has a CALL for each part of an update; with a line on, those CALLs go to 30-byte doors in the hook page (alternate ROM, 0x2000; asm/chase_hq_hook.asm), which hand over to
  the code of asm/chase_hq_run.asm. The game's own drawing still runs into its back buffer, at 28 MHz: its memory is the original's after every update, so nothing it reads can differ.
- The picture is Layer 2, 320 x 256, written once: panel, sky, and the road seen straight on in 114 widths, a line each. The Copper chooses for each line of the view the row, the scroll and the band's
  colours. The tunnel's mouth is a second picture. Everything that stands on the road is sprites: the nearest first, so that sprite 0 is on top and where there are more than 128 it is the farthest that go.
- State: at 849B a door reads what the game has just worked out (position, place, bends, hills, cars, posts) into S1 (asm/chase_hq_state.asm). A view lies a part of the way from the last state to this one
  (asm/chase_hq_view.asm); with Enhanced movement off there is one view an update, at its end.
- Rest: a view must not take back what the last one did. Row, edge and size are reckoned in fractions and rounded once, at the end (asm/chase_hq_view.asm); a thing stands on the row that its size is right for, so that place and size step
  together. The lane lines stand right to half a dot, their two ends in half the colour (`road_line`, nexclash/chase_hq_art.py). Things grow in steps of 7 %; finer ones were not worth 27 pages: what is left is spread over all sizes.
- Enhanced speed: an update takes 5/6 of the original's time and never more than 86 ms. 86 ms alone, as in 1.8, was a tenth at the start of stage 1, where the original needs 95, and up to two fifths later.
- Pace: each door knows how long the original takes for its part (`parts`, asm/chase_hq_run.asm: a constant and a share of what is drawn, from the original's own T states). The game's code runs at 28 MHz and the next
  update waits until the original would have begun it. The clock is a CTC channel, one tick 228 T, 307 lines are 1/50 s.
- Depth: the row a thing stands on decides, and in a row the part of the way: posts of a row stand behind every car nearer than it. The player's car is always the nearest.
- Tunnels: the mouth and the end cut what is beyond them (clip window for Layer 2, tiles for the sprites). With no end in view the game cuts the road where one of its edges turns back, rows 4 to 8, or at row 9 (C0E1); so does
  `bend` in asm/chase_hq_road.asm.
- The game reads the ROM as data in one place only, 0x0000 to 0x0020: `LD A,(DE) / AND (HL) / INC L / OR (HL) / LD (DE),A` at C65C, C6A5, CA85, CAC8, CAE7 and CB29 while the road is clipped. What is read goes back to
  the ROM and nothing comes of it. The build still leaves Sinclair's bytes there in both copies; own code lies at 0EAC-0F09 (the ROM 0 copy) and 2000-2C76.
- In play the game has ROM 0 selected, not the 48K ROM: a menu in play needs its way in in that copy as well.
- Noises: the game makes them with timed loops on the beeper, and everything stands still meanwhile. With Enhanced movement they go to the DAC by DMA while views go on (`NZ_LEVEL`, asm/chase_hq_sound.asm); with music or
  speech on too, the picture then stands as in the original. An update still ends when the original's would have.
- Speech: phrases of 4 bits a sample in pages 172 to 219, played by the DMA; read from the card once, at the start. The game's own samples are left out while it is on.
- Pages of memory: 16 to 223 with 2 MB (asm/chase_hq_shared.asm); bank 23 is left for the menu in play. With 1 MB the painting and the speech do nothing, the other lines work.
- Own test means: nexclash/chase_hq_checks.py (`NEXCLASH_TMP=<folder> python -m nexclash.chase_hq_checks chase_hq.z80`): all 256 combinations of the game's keys with port 0x1F at 0x00 and 0xFF, all 254 pad values, the ROM's
  bytes, in two builds; 15 planted faults, each found.

## Inputs
- 2.0: `NEXCLASH_PAINTINGS`, `NEXCLASH_MUSIC` and `NEXCLASH_SPEECH`: folders with the paintings, the tunes' file and the phrases. They are never in this repository; without them those lines do nothing.
- `chase_hq_art.bin`, 1,343,488 bytes: banks 9, 11, 15, 29-43 and 46-109 in that order, 16K each, the non-code pages of the published builds: painted portraits, lookup pages, steering atlas, figure and roadside colour records and their stage-1 caches, the dashboard pattern atlas and horizon strips. Jon Attree's painting compiled over the game's own graphics as captured from the running game by the pilot run's release builder (runs/chase_hq: build_release.py with its build_assets.py and build_polish.py), so it is game-derived and stays local. The default carries these pages too, as published, and never reads them. Every other bank is code from this repo or computed by the engine (lookup tables, bit patterns, the 128K ROM 0 page).
- `chase_hq_loading.scr`: the 6,912-byte screen block of the archive tape (runs/chase_hq files/loading-source.tap, MD5 051b42a3).
- Arcade reference material from the pilot run is not an input and is not in this repo or the art pages (the run's originality check: no 8x8 block of the 526 painted cells matches the 12 arcade frames).

## Cheats
In the .nxc, off by default, from the archive POK: Infinite credits 9C3E = 166, Infinite time 9C01 = 0 (bank 2); 1Hit to capture and Infinite turbos at their bank 3 source copies 350F = 62 and 30A5 = 0, which the game copies to B50F and B0A5 at its intro.

## Known issues
- Pace, JNext, stage 1, against the original with the same input (negative = faster): Speed whole runs -8.0 to -18.8%; Enhanced [Speed] -6.4 to -14.1%; Enhanced [Orig. pace] whole -3.0 to +0.3%, quiet third -3.1 to +1.2%, busy third -5.0 to -0.3%, but 20-update stretches reach +13.4% in the heaviest scenes: there the Enhanced drawing alone takes longer than the original, which no limiter can pay back.
- The original's synchronous sound effects still stall play for up to about 0.8 s.
- Enhanced road motion is approximate and frames can tear.

## Evidence (1.x: pilot run runs/chase_hq, JNext 1.1.104 headless; emulator and simulator only; the full text with the pace table is in this file at commit f11e2b5c0)
- 1.0 speed pass (the Speed hooks then, not these bytes): paired-hook RZX replay over 6 recordings, 37,500 frames, about 4,800 paired executions of each of 16 CALL sites, registers with R, writes and sound I/O. 3,300 native updates and 48 completed screens equal.
- 1.1: native lockstep against the original, 4 driving scenes x 3 input trials: 57 player-state bytes and every AY and beeper write identical at every update; briefing and demo: registers with R, 384 game bytes and sound identical; six tunnel routes, stages 2, 4 and 5, capture and time-out: state identical. Tunnel crash: on 5 of 6 routes before the fix, 0 after.
- 1.2 Orig. pace: 90 game addresses equal at every update in 6 runs, 6,200 updates. Whole runs -3.04 to +0.33 % (negative = faster), slowest stretch of 20 updates +1.2 to +13.4 %. Negatives read on the pace figure: limiter never waiting -18.64 %, road windows read as zero -8.60 %.
- 1.3: the same in all three modes, 4 x 800 updates; Orig. pace within 0.04 points of 1.2, the others within 0.02. iff_off right in all 12 cases with an interrupt during the first read.
- Real .NEXCLASH loader on private card copies (1.1, 1.2, 1.3; NextZXOS 26.11 and v2.09): output equal to nxc.py, menu, briefing and driving reached. 15-minute soak of Orig. pace: no freeze, loop or crash.
- This repo: `auto` boot-checks each build as the converter's loader and as NEXLOAD leaves the machine: every register with R and all 48K RAM at the game's PC, no tail exemption.

## Results of 2.0
Package .nxc MD5 @NXC@, .nxb MD5 0511a41413f2fbbdda178caac1601c3d, .nxcr MD5 @NXCR@; each of the 19 releases it accepts gives the same build, and the recipe is checked against every one. Emulator only (OverSpec, cores 3.03.03 and 3.02.05).
- Whole recording (9,440 updates, five stages) beside the original: memory equal at each of 159 looks, 60 updates apart, with the painting alone, with movement, music and speech, and with all five lines. Loaded sprite patterns looked at: 6,000, none wrong; 126 sprites in the
  fullest view, nothing left out; longest Copper list 1,896 bytes.
- Pace, from the time of every key reading over the same recording (20,573 intervals of play): original 1,120.3 s, painted alone 1,119.2 s (0.1 % faster), with movement, music and speech 1,125.2 s (0.4 % slower), the slowest run of 100 readings 1.5 % slower. Enhanced speed: 933.4 s.
- Views: 90 single frames from each of 158 places in the run: none goes back, none out of order, panel and road always there but for the game's own fade at the very end; 46 to 48 new views a second. Planted fault: 180 of 180 found.
- The same where the recording does not go: a stage again, the next stage, time up, the question, a credit used, GAME OVER, Q in play, a new game.
- Behind the original: the picture of an update stands 0 to 3 frames after the original's (10 updates looked at frame by frame).
- Places, from the pictures alone (a thing is taken off the game's list and the difference looked at): cars at the original's row (median 0 lines) and 3 dots beside it, 55 places; near ones 28 of 28 there, median 0 lines; @LIGHT@
  Beside the road 538 places, 19 flagged, each looked at: none has a part missing. Far away the painted signs stand up to 11 dots nearer to the road: they keep a true distance from its edge, the original a nearly fixed one.
- Who hides whom: 16 places with cars, barriers and signs one over the other, looked at beside the original: the same order in all. Thrown barriers stand upright (the game's lie upside down), a crate is 24 dots wide, not 16.
- Panel: 22,696 cells of letters and digits at 158 moments; a digit that changes during a long update follows a few frames later. Three planted faults, three found.
- Sound: over the whole run the second AY plays the tunes of the table (likeness 0.95 to 0.99), 86 phrases on the DAC where they belong; engine and siren 0.28 of the tune's level.
- ENTER alone: @ENT@
- Menu in play: each cheat on and off in the race, with no line, all five, and Enhanced colours; not on the title, the options or the briefing (Lessons). No .nxb, or a damaged one: the original's pictures. 1 MB: the two lines that need 2 MB do nothing, the others work.
- DivMMC addresses: `automap_check` finds none in 12 builds (none, both colour sets, each line, all five, each cheat).

## Hardware checklist
2.0, nothing of it has run on a Next:
1. ENTER alone: the original, its pace, sound and colours; the pad beside the keys; G and H together in play.
2. The road: a line's row, scroll and colours are written by the Copper in the middle of that line; no line torn, bent or a frame late, at the sides either.
3. Sky and panel: the Copper changes NextREG 0x12 between panel, sky and road, in every frame.
4. Things on the road: 5-byte sprites with 4-bit patterns, 126 in the fullest view of the recording; the farthest go first where there are more than 128.
5. An even pace: a CTC channel is the clock. If the road stands still or races, that is where to look.
6. Noises and voices: DMA bursts to the DACs with a prescaler and auto restart, its counter read at 28 MHz.
7. The panel's colours (the second ULA palette) and the lamps by night.
8. How loud tune, engine, noises and voices are beside each other: worked out from the core's mixer, not measured on a Next.
9. A Next with 1 MB: the two lines that need 2 MB do nothing, everything else works.
1.x: start-up and the briefing; the 28 MHz windows and the siren spacing; Enhanced Layer 2, Copper split and dashboard sprites at both paces; the tunnel mouth; the default on a 1MB Next (top bank 45) and the colour sets on a 2MB Next.

## Technique use
- patch.pace-limiter: used: the render window's target, fixed (Speed) or per update (Orig. pace).
- patch.preserve-r: used: R kept at every hook; the boot check compares it.
- patch.restore-speed: used: the incoming clock restored at every wrapper exit.
- patch.whole-altrom-image: used: Sinclair's 48K ROM and the 128K ROM 0 as whole alt ROM images, sources at banks 45/44.

## Open
- Hardware: everything in the checklist.
- Verification in this repo: an RZX verifier and unit tests for the current 67 sites (the pilot's 1.0 replay covered the Speed hooks of that version only); until then the record has no verify recipe and is stamped "checked" (rebuild), not "verified".
- Art pages: an in-repo colour map of the painting and an engine-side compiler, so `chase_hq_art.bin` is no longer an input.
- DDMA: the review the contribution rules ask for (docs/DDMA.md); Enhanced uses the plain zxnDMA.
- Pace: stages 2-5, briefing and attract targets not re-measured since 1.1.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [deferred Open: reconsider when the Enhanced painting next changes (an in-repo colour map and compiler then)] The Enhanced pages are compiled from the painting over stage graphics captured from the running game, so main cannot make them from the snapshot; they are a local input (`chase_hq_art.bin`). An in-repo colour map and an engine-side compiler (as Gunfright's) would remove it.
- [kb lesson.asm2profile-savebin: one source, three sets] The three published hidden-ROM pages differ only in their pace edits, so one source with CHQ_SET covers them; the two set sources carry their own SAVEBIN lines because asm2profile reads SAVEBIN names from the top-level file only, and the shared source's SAVEBINs are guarded off for them.
- [local: separate assemblies in one source] Five units assembled separately in the pilot (steering, row plotter, dashboard, motion, HUD) assemble to the same bytes as one source with a MODULE each, each SAVEBIN before the next unit reuses its addresses.
- [local: published layout] The published builds put the alt ROM sources at banks 45/44 instead of the converter's default 47/46; the engine sets them for its own convert only and restores them.
- [deferred Open: reconsider when Chase H.Q. Enhanced next changes or a hardware round reports its hook cost] [kb lesson.ddma-core-version-gating] The contribution rules ask every new game for a DMA and core 3.03.00 DDMA review with a no-blitter fallback; the pilot built Enhanced on the plain zxnDMA before that rule and this upstreaming changes no bytes, so the review is open (docs/DDMA.md).
- [kb lesson.ld-a-i-read-twice: single LD A,I in 1.2] 1.2's Enhanced read I once in two places (sound_tick, pace_wait_e) to pick the clock for a check; main's IFF audit (the --tools run) forbids that, and the pilot had no such audit. 1.3 calls iff_off at both (CALL + JR C, the same 5 bytes), which reads twice; iff_off sits at the end of the page so no other label moves. Default bytes change too (the code is shared) though it never runs there; pace equal to 1.2 in every mode.
- [none: pace lessons] The Orig. pace fit and menu-bank lessons are in the pilot run's notes; nothing here changes them.

- [kb lesson.road-place-counter-wraps] failed: a car's place is its segment and a part; ahead of the camera was "no carry after the subtraction". The game counts segments in a byte, so near its end everything ahead was dropped (296 of 9,440 updates). Now only the difference counts.
- [kb lesson.dropped-view-undo-its-uploads] failed: views prepared and never shown left their patterns marked as loaded.
- [kb lesson.fresh-state-hides-carried-fault] failed: the monitor's car set `v_pack` to 0 and left `q_head`: from the second briefing on the views of stages 2 to 5 were shown one to three places out of order, in every build up to 30 December, 18:44. Both are set now.
- [local: this game plays with ROM 0 selected, most 128K games with the 48K ROM] failed: the G+H menu's way in lay in the 48K ROM's copy only, and the game never came past it. The printer routine's place in both copies has it now.
- [local: this game's own samples are timed loops at 0x8136, called from more than one place] failed: they were played while the engine had the machine at 28 MHz, eight times too fast. The door puts them at the game's own speed wherever the call is, and leaves them out while Arcade speech is on.
- [local: in this game a tunnel without an end in view has no wall of its own] worked: the row where the road ends in a tunnel is where one of its edges turns back (C0E1); with it 161 of 206 updates have the game's row exactly, most others the next one. The lamps of that row still stand in front of the wall.
- [local: this game's table of the wanted car counts it from row 1, wherever it is] worked: in the first row a car is drawn wherever it stands, beside the player's too; the place across decides.
- [local: this game's test mode at 0x8000, in play key 1 the stage again, 2 the next, 3 the end, 4 a credit] worked: with it every briefing, stage and the ending can be looked at without a recording of them.
- [local: this game's questions and briefings run loops of their own] process: the briefing, the question and GAME OVER are not in the main loop: each needs its own door, and each of them was looked at with the queue's numbers beside the picture.
- [kb lesson.menu-reads-what-lies-there-now] failed: the menu in play showed Infinite turbos ON on the title. While the title, the options and the tables are up, the game keeps its code of B000-BFFF in bank 3 (81AA swaps it) and other bytes lie there; a cheat's place then holds what it likes, here the
  cheat's own value. The way in had been put at the key routine (A0D6), which those pages call too. It is in the race's own loop now (84C2). A check presses G and H on every page and compares each line with what was chosen; the build before is its planted fault.
- [kb lesson.menu-reads-what-lies-there-now] failed: cheats 3 and 4 were switched in bank 3, where the build has them; in the race the code is in bank 2 and bank 3 holds other bytes. The menu needs the place in play (`--live`).
- [local: G_TEXT 3 copies the colours of column 1 over the view so that a text goes] failed: it was taken for full darkness, and the view was black for one update twice at every stage's end. Found by looking at single frames, not at the picture of an update.
- [kb lesson.state-brings-its-core] process: a saved state brings the core it was made with: a check "on the older core" from states of the newer one repeats the first. The older core needs a run from its start.
- [local: the test's own moment] process: where a check takes its picture 2 frames after the next update, the painted view may not be up yet; two rounds of wrong "differences" came of it. Follow both pictures frame by frame first, then choose the moment.
- [kb lesson.numbers-rounded-on-the-way-tremble] failed: rows, edges and sizes were each rounded for themselves, and a thing's place moved every view while its size stood for several: tops of trees and lane lines went a dot to and fro: in 2.0 296 to 1,213 dots a view at seven places (mean 736), now 75 to 839 (429).
  The owner saw it at once on the Next; no check had asked for it. The count of dots that change and are back one view later is a check now.
- [local: tried, no gain] tried: rounding the road by its middle line instead of its edges: that line rests, the kerbs and the two beside it do not. A view more in the queue: no evener. Bands in one
  colour at the far end: a few dots at most. Small sizes averaged over a wider part of the painting, no dot alone: as many dots there and back as before, and the windows of the houses gone.
- [kb lesson.evenness-from-the-pictures] process: views looked uneven (1, 2, 3 frames) by the engine's own counter, read once a frame; the pictures themselves stood one frame each. The counter was read in the middle of its change.
- [local: a number that is always set is no signal] failed: the start kept "ENTER" from the pack's reader, whose number says 1 for "let go"; bit 1 is the press. And with 1 MB, where nothing is read, the place held what lay there: it is cleared first now.

## Friction
- reuse: [none: z80tonex, nextboot and asm2profile did the conversion, boot check and profiles unchanged]
- retries: [none: the first rebuild matched]
- environment: [none: the pilot venv and references were enough]
- hand-rolled: [local: pilot scripts] Lockstep, pace, coverage and loader runs were the pilot run's scripts, not the toolkit.
- scratch: [local: pilot run] Its work folder and the extraction scripts stay in private evidence.

## Stage log
- 2026-11-06 Stage 3: 1.0 speed pass; 1.1 Enhanced colours and tunnel fix; owner played 1.1.
- 2026-11-08 1.2 Orig. pace follows the original per update; .nxc 1.2 published (nxc 238e98a).
- 2026-11-08 Upstream: engine, `auto`, registration and record; the 1.2 bytes rebuilt exactly; the --tools IFF audit failed on two single LD A,I reads.
- 2026-11-08 1.3: both reads made interrupt-safe (iff_off); new MD5s in all three modes, pace unchanged; review .nxc built, not yet published.

## Lesson use
- [none: only "New feature" lines were added]
