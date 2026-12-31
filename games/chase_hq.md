# Chase H.Q. (Ocean, 1989, 128K)

## Next session
Stage: 3 (2.1, painted: built and checked in the emulator), then 4 (hardware). Hardware: 1.8, the test copy 2.0 and two later ones have run on a Next; 2.1, in nxc since 2026-12-31, has not ("Hardware checklist").
2.1: `nexclash/chase_hq_painted.py` makes the base build and one build for each of the five lines; the picture pack comes from the paintings, the tunes' file and the phrases ("Inputs"). None of them is in this repository, so no MD5 of a painted build is
pinned here; the package's are in "Results of 2.1". Enhanced colours of 1.8 (`nexclash/chase_hq.py`) are not in 2.1 any more.
1.x builds: `nexclash.py auto` writes `chase_hq.nex` (default), `chase_hq_speed.nex` (Enhanced [Speed]) and `chase_hq_orig_pace.nex` (Enhanced [Orig. pace]), each equal to `nxc.py PATCH GAME --bare [--colours NAME]` of the 1.3 review patch byte for byte,
and boot-checks each. Beside the snapshot (Chase H.Q. (1989)(Ocean)(128K).z80, MD5 cedb31d5860815ef7e871ee249744de5), staged by the record, never in this repo: `chase_hq_loading.scr` (MD5 aed0ca7e) and `chase_hq_art.bin` (MD5 83797b5c; "Inputs"). Without them it builds nothing and says so.
Checks: `selftest.py --game chase_hq` rebuilds and compares the three MD5s (stamp: checked). 2.1's own: `python -m nexclash.chase_hq_checks` (keys, pad, ROM bytes, 15 planted faults); the run over the whole recording was made with an emulator beside the original, not with the toolkit's simulator.
Open: ENTER sooner on the title ("Open"); the hardware checklist; an RZX verifier in the engine; compiling the art pages from an in-repo colour map.

## New features
- New feature: Enhanced speed: the race a fifth faster, as an option
- New feature: Painted scenery: road, sky, cars, panel and every page
- New feature: Enhanced movement: up to 50 views a second, the same pace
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
- Enhanced colours: a parallel Layer 2 colour buffer follows every original plot in the original order (row hooks installed by colour_init once the game has unpacked its plotters), with a sprite dashboard, Copper horizon split, coloured radio portraits and message pane. One byte, enh_enable, is 0 in the default: colour never initialises and the game draws its original pictures through the speed engine.
- Three sets from one source (asm/chase_hq_hooks.asm, CHQ_SET): the default (enh_enable 0); "Speed" (Enhanced at the Speed targets); "Orig. pace" (Enhanced; the target is worked out for each update from its own times, fitted against the original in JNext). They differ only in bank 12 (the hidden-ROM page).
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
- 2.1: `NEXCLASH_PAINTINGS`, `NEXCLASH_MUSIC` and `NEXCLASH_SPEECH`: folders with the paintings, the tunes' file and the phrases. They are never in this repository; without them those lines do nothing.
- `chase_hq_art.bin`, 1,343,488 bytes: banks 9, 11, 15, 29-43 and 46-109 in that order, 16K each, the non-code pages of the published builds (portraits, lookup pages, colour records, patterns, horizon strips). Jon Attree's painting compiled over the game's own graphics as captured from the running game by the pilot run's release builder, so it is game-derived and stays local. The default carries these pages too, as published, and never reads them. Every other bank is code from this repo or computed by the engine (lookup tables, bit patterns, the 128K ROM 0 page).
- `chase_hq_loading.scr`: the 6,912-byte screen block of the archive tape (runs/chase_hq files/loading-source.tap, MD5 051b42a3).
- Reference material from the pilot run is not an input and is not in this repo or the art pages (the run's originality check: no 8x8 block of the 526 painted cells matches the 12 arcade frames).

## Cheats
In the .nxc, off by default, from the archive POK: Infinite credits 9C3E = 166, Infinite time 9C01 = 0 (bank 2); 1Hit to capture and Infinite turbos at their bank 3 source copies 350F = 62 and 30A5 = 0, which the game copies to B50F and B0A5 at its intro.

## Known issues
- 1.x, Enhanced [Orig. pace]: stretches of 20 updates up to +13.4 % in the heaviest scenes; Enhanced road motion is approximate and frames can tear.
- The original's synchronous sound effects still stall play for up to about 0.8 s.

## Evidence (1.x: pilot run, emulator and simulator only; the full text with the pace table is in this file at commit f11e2b5c0)
- 1.0 to 1.3: replay over 6 recordings (37,500 frames), native lockstep beside the original in 4 scenes x 3 trials, six tunnel routes: state, registers with R and sound equal; tunnel crash on 5 of 6 routes before the fix, 0 after. Orig. pace: whole runs -3.04 to +0.33 %, slowest 20 updates +1.2 to +13.4 %.
- This repo: `auto` boot-checks each build as the converter's loader and as NEXLOAD leaves the machine: every register with R and all 48K RAM at the game's PC, no tail exemption.

## Results of 2.1
Package .nxc MD5 5d177608c71ce7841c1213f759759c7a, .nxb MD5 974df76fab4520d492162d0821c46e33, .nxcr MD5 1b1c14e0abedd50b0b97fb76445eccbf; each of the 19 releases it accepts gives the same build. Emulator only (OverSpec).
- Whole recording (9,440 updates, five stages) beside the original: memory equal at each of 159 looks, 60 updates apart, with no line, 5, 5 6 7 9, and all five. Sprite patterns looked at: 18,105, none wrong. Fullest view 126 sprites; longest Copper list 1,878 bytes.
- Pace, from the time of every key reading (20,573 intervals of play): the unpatched .z80, started by the Next's own snapshot loader, 1,120.3 s; no line 1,120.9 (the menu in play asks for its keys); 5 alone 1,120.1; 5 6 7 9 1,125.9 (0.5 % slower, the slowest 100 readings 1.8 %); all five 914.2.
- Views (5 6 7 9): 14,220 single frames from 158 places, core 3.03.03 (stage changes on 3.02.05 too): none goes back, panel and road always there but for the game's own black page change at the end; 42 to 48 new views a second. The same with a stage again, the next stage, time up, a credit used, GAME OVER, Q, a new game.
- At rest: dots that change and are back one view later, seven places: 313, 80, 362, 468, 932, 437, 496 a view (2.0: 558, 296, 514, 809, 1,213, 933, 829). From the Browser, all lines: 60 frames, 60 pictures.
- Places, from the pictures alone (a thing is taken off the game's list and the difference looked at): cars beside the player's 3 dots off in the middle of 28 places, other cars 4.5 of 56, things beside the road 1 to 3 of about 600, foot 0 to 2 lines. Two planted faults (8 dots aside, 4 lines up) are found.
- Panel: 22,682 cells of letters and digits at 158 moments, 24 caught in between; a digit follows the game's by 0 to 9 frames, up to 33 while an update is long (measured one build earlier). Three planted faults, three found.
- Sound: every line off, all 898,035 writes to the sound chip are the unpatched game's, in order. All five: 83 phrases where they belong; engine and siren 0.28 of the tune's level.
- ENTER alone: the snapshot's memory and registers but for the pad's and the menu's 19 bytes, and no page of the pack in memory.
- Menu in play: each cheat on and off in the race. No .nxb, a damaged, cut or headless one, and 1 MB: the original's title, 0 dots different. Loaders 26.12.29, 26.12.30, 26.12.31. The pad from the title to the names, with no line, 5, 5 to 7, and all.
- DivMMC addresses: `nextboot.automap_check` finds nothing in 12 builds (no line, each line, all, each cheat, everything).

## Hardware checklist
2.0 and two test copies (48 and 24 views a second) were played on a KS3 on 2026-12-31: "both are great"; 48 stays. 2.1 has not run on a Next. New in it: the painted title with its bar (how long is it there with a real card?), the lane lines in half dots, Enhanced speed's pace.
1. ENTER alone: the original, its pace, sound and colours; the pad beside the keys; G and H together in play.
2. An even pace: a CTC channel is the clock. TIME from 55 to 35 with the throttle held: 29 to 30 s, 24 to 25 with Enhanced speed.
3. Noises and voices: DMA bursts to the DACs with a prescaler and auto restart; how loud tune, engine, noises and voices are beside each other.
4. A Next with 1 MB: the lines that need 2 MB do nothing, everything else works.

## Technique use
- patch.pace-limiter: used: the render window's target, fixed (Speed) or per update (Orig. pace).
- patch.preserve-r: used: R kept at every hook; the boot check compares it.
- patch.restore-speed: used: the incoming clock restored at every wrapper exit.
- patch.whole-altrom-image: used: Sinclair's 48K ROM and the 128K ROM 0 as whole alt ROM images, sources at banks 45/44.

## Open
- ENTER sooner on the painted title (owner: about 10 s of waiting on the Next with the 2.0 start). Read before the title: 39 KB; behind it 625 KB: 232 KB of painting (1.0 MB unpacked) and 393 KB of voices. In the emulator, all lines on, 6.5 s: checksums 2.7, unpacking and
  copying 2.4, the card 1.1 (a real card adds to that). The title, the options and the controls need the first 39 KB only. What it takes: the reader in steps from the title's and the options' loops; buffers that are not the Copper's page and the last tiles; a page of
  its own that the noises do not take over; the way back to the original's pictures when a later part is damaged; `start` in two halves. First step: the voices alone behind the title, read straight into their pages; if they fail, only they are missing.
- Hardware: everything in the checklist.
- At a fork the tip of grass between the two roads has small steps (2.0: larger ones).
- Verification in this repo: an RZX verifier and unit tests for the current 67 sites (the pilot's 1.0 replay covered the Speed hooks of that version only); until then the record has no verify recipe and is stamped "checked" (rebuild), not "verified".
- Art pages: an in-repo colour map of the painting and an engine-side compiler, so `chase_hq_art.bin` is no longer an input.
- DDMA: the review the contribution rules ask for (docs/DDMA.md); Enhanced uses the plain zxnDMA.

## Lessons
- [deferred Open: reconsider when the Enhanced painting next changes (an in-repo colour map and compiler then)] The Enhanced pages are compiled from the painting over stage graphics captured from the running game, so main cannot make them from the snapshot; they are a local input (`chase_hq_art.bin`). An in-repo colour map and an engine-side compiler (as Gunfright's) would remove it.
- [kb lesson.asm2profile-savebin: one source, three sets] The three published hidden-ROM pages differ only in their pace edits, so one source with CHQ_SET covers them; the two set sources carry their own SAVEBIN lines because asm2profile reads SAVEBIN names from the top-level file only, and the shared source's SAVEBINs are guarded off for them.
- [local: published layout] The published builds put the alt ROM sources at banks 45/44 instead of the converter's default 47/46; the engine sets them for its own convert only and restores them.
- [deferred Open: reconsider when a hardware round reports its hook cost] [kb lesson.ddma-core-version-gating] The rules ask every new game for a DMA and core 3.03.00 DDMA review with a no-blitter fallback; Enhanced and the painted engine use the plain zxnDMA, so the review is open (docs/DDMA.md).
- [kb lesson.ld-a-i-read-twice: single LD A,I in 1.2] 1.2's Enhanced read I once in two places (sound_tick, pace_wait_e) to pick the clock; an audit forbids that. 1.3 calls iff_off at both, which reads twice; pace equal to 1.2 in every mode.

- [kb lesson.road-place-counter-wraps] failed: a car's place is its segment and a part; ahead of the camera was "no carry after the subtraction". The game counts segments in a byte, so near its end everything ahead was dropped (296 of 9,440 updates). Now only the difference counts.
- [kb lesson.dropped-view-undo-its-uploads] failed: views prepared and never shown left their patterns marked as loaded.
- [kb lesson.fresh-state-hides-carried-fault] failed: the monitor's car set `v_pack` to 0 and left `q_head`: from the second briefing on the views of stages 2 to 5 were shown one to three places out of order, in every build up to 30 December, 18:44. Both are set now.
- [local: this game plays with ROM 0 selected, most 128K games with the 48K ROM] failed: the G+H menu's way in lay in the 48K ROM's copy only, and the game never came past it. The printer routine's place in both copies has it now.
- [local: this game's own samples are timed loops at 0x8136, called from more than one place] failed: they were played while the engine had the machine at 28 MHz, eight times too fast. The door puts them at the game's own speed wherever the call is, and leaves them out while Arcade speech is on.
- [local: in this game a tunnel without an end in view has no wall of its own] worked: the row where the road ends in a tunnel is where one of its edges turns back (C0E1); with it 161 of 206 updates have the game's row exactly, most others the next one. The lamps of that row still stand in front of the wall.
- [local: this game's table of the wanted car counts it from row 1, wherever it is] worked: in the first row a car is drawn wherever it stands, beside the player's too; the place across decides.
- [local: this game's test mode at 0x8000, in play key 1 the stage again, 2 the next, 3 the end, 4 a credit] worked: with it every briefing, stage and the ending can be looked at without a recording of them.
- [local: this game's questions and briefings run loops of their own] process: the briefing, the question and GAME OVER are not in the main loop: each needs its own door.
- [kb lesson.menu-reads-what-lies-there-now] failed: the menu in play showed Infinite turbos ON on the title. While the title, the options and the tables are up, the game keeps its code of B000-BFFF in bank 3 (81AA swaps it) and other bytes lie there; a cheat's place then holds what it likes, here the
  cheat's own value. The way in is in the race's own loop now (84C2), not at the key routine those pages call too (A0D6). A check presses G and H on every page and compares each line with what was chosen; the build before is its planted fault.
- [kb lesson.menu-reads-what-lies-there-now] failed: cheats 3 and 4 were switched in bank 3, where the build has them; in the race the code is in bank 2 and bank 3 holds other bytes. The menu needs the place in play (`--live`).
- [local: G_TEXT 3 copies the colours of column 1 over the view so that a text goes] failed: it was taken for full darkness, and the view was black for one update twice at every stage's end.
- [kb lesson.state-brings-its-core] process: a saved state brings the core it was made with: a check "on the older core" from states of the newer one repeats the first. The older core needs a run from its start.
- [local: the test's own moment] process: where a check takes its picture 2 frames after the next update, the painted view may not be up yet: four rounds of wrong "differences". 2.1 shows its views 3 frames earlier than 2.0, but at a fork later. Follow both pictures frame by frame first.
- [kb lesson.numbers-rounded-on-the-way-tremble] failed: rows, edges and sizes were each rounded for themselves, and a thing's place moved every view while its size stood for several: tops of trees and lane lines went a dot to and fro: in 2.0 296 to 1,213 dots a view at seven places (mean 736), now 80 to 932 (441).
  The owner saw it at once on the Next. Counting them is a check now.
- [local: tried, no gain] tried: rounding the road by its middle line; a view more in the queue; bands in one colour at the far end; small sizes averaged over a wider part of the painting: as many dots there and back as before.
- [local: a place worked out from the right end needs the width the picture really has] failed: since a thing's size and row belong together, a car left of the road's way is placed by its right end. The nearest cars already have the largest picture, but the width was
  worked out as if it still grew: they stood 9 to 14 dots too far right, in two test copies. Measured in every round now.
- [local: the reference must be the unpatched file] process: "the original" of the pace runs was the patch with every line off. The unpatched .z80 was timed at the end: 0.24 ms apart in 1,120 s, so the figures stood, by luck.
- [kb lesson.evenness-from-the-pictures] process: views looked uneven (1, 2, 3 frames) by the engine's own counter, read once a frame; the pictures themselves stood one frame each. The counter was read in the middle of its change.
- [local: a number that is always set is no signal] failed: the start kept "ENTER" from the pack's reader, whose number says 1 for "let go"; bit 1 is the press. And with 1 MB, where nothing is read, the place held what lay there: it is cleared first now.

## Friction
- reuse: [none: z80tonex, nextboot and asm2profile did the conversion, boot check and profiles unchanged]
- retries: [none: the first rebuild matched]
- environment: [none: the pilot venv and references were enough]
- hand-rolled: [local: pilot scripts] Lockstep, pace, coverage and loader runs of 1.x, and 2.1's runs in the emulator, were scripts of their own, not the toolkit's.
- scratch: [local: pilot run] Its work folder and the extraction scripts stay in private evidence.

## Stage log
- 2026-11-06 Stage 3: 1.0 speed pass; 1.1 Enhanced colours and tunnel fix; owner played 1.1.
- 2026-11-08 1.2 Orig. pace follows the original per update; .nxc 1.2 published (nxc 238e98a).
- 2026-11-08 Upstream: engine, `auto`, registration and record; the 1.2 bytes rebuilt exactly; the --tools IFF audit failed on two single LD A,I reads.
- 2026-11-08 1.3: both reads made interrupt-safe (iff_off); new MD5s in all three modes, pace unchanged; review .nxc built, not yet published.
- 2026-12-31 stage 3 (2.1 painted: five lines, all off at the start; whole recording four times beside the original; near cars' place and the IFF read put right): 4 retries (verifier-mistake), survey skipped: no new survey: the 1.x one stands.

## Lesson use
- [none: only "New feature" lines were added]
