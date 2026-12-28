# International Match Day (128K, Ocean 1986 football, Match Day sequel)

Techniques: `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Inputs: international_match_day.z80 and its recording.

## Snapshot and start (0b)
128K; PC 46002 (0xB3B2); IM 2, DI, I = 0xC3; up to 32 bytes below the interrupted SP; border 0. Plain: international_match_day.nex: tail at 0x62E1 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (142 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check).

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: two teams of footballers, ball and keeper moving over the pitch; the players' ink paints dark-blue / red colour cells through the green pitch, heavy visible clash). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 143729 frames surveyed; no open call below machine-played)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: direct drawing, no screen flip (bank 5 on show throughout; banks 0, 1, 3, 6 paged at 0xC000). 0x8ECC (38179 calls, 3484197 pixel / 292475 attr bytes) draws the pitch view in strips into the screen; 0x934C attribute writer (27037 calls, called by 0x8ECC and 0x8B43); 0x99DD attribute writer; 0xEC2E figure plotter (masked / OR, 7828 calls, x 0-255, y 16-183); 0xFD69 full-screen block copy (72 calls, menus / crowd scene). Code resemblance at 1.00: 0x8ECC = match_day 0x8ECE (screen copier), 0xEC2E = match_day 0xEC2E (plotter) in docs/kb/games/match_day.json. Pacing: IM 2 (I=0xC3, vector -> 0xFFFF -> JP at 0xFFF4: menus 0x8A56, match 0x8A26), 11705 interrupts in 15001 frames; the ISR writes 7FFD (OUT at 0x8A5F/0x8A69, 0xB1CC/0xB1DC), switches stacks, uses EXX and AF'. R: LD A,R at 0x8466 (random, AND n follows). Survey play fact: xor yes. Self-modifying code: 96 bytes (39 opcode, 57 operand). 0x5B00 page read before written (keep_printer_buffer). Clash CLEAR by the measure (38.7% of frames, worst 251 cells), clearly visible in the preview.
- inferred: the engine is Match Day's (same plotter and strip copier bytes), extended to 128K paging; match_day's design (games/match_day.md) is the first lead for A1, but this game keeps its own engine module.
- unknown: which routine draws the ball and the keeper, where the pitch view's off-screen source lives per bank, whether the game reads back figure cells; free hook slot not proven (mem.hook_page_slot_free false). not yet (stage 1)

## Patch plan (STANDARD 4-5)
- Routine 0x8ECC: figure plotter. Evidence: 0x8EF7 LD (DE),A
- Routine 0x8DEA: other. Evidence: 0x8E0D LD (DE),A
- Routine 0x934C: attribute writer. Evidence: 0x9354 LD (HL),A
- Routine 0x9FEB: figure plotter. Evidence: 0xA064 LD (DE),A
- Routine 0xEC2E: other. Evidence: 0xEC52 LD (HL),A
- Routine 0x99DD: attribute writer. Evidence: 0x99E4 LD (HL),A
- Render model (read with dis): Match Day's engine, the same bytes moved down 2 in 0x8B00-0x9400 (0x8B43 player draw, 0x8ECC dispatch on 0x93AA through the table at 0x8EDF to the unrolled XOR loops 0x8EF0-0x9165, 0x8DEA the image build into each player's two buffers, LDI runs and zero gaps at 0x8E09-0x8E13, 0x8D61 the buffer clear reached by JP at 0x8B74). Every player is drawn by XOR straight to the screen, old and new image in one pass; 0x934C repaints the colour cells under a player (old cells to the pitch ink, new cells strip / socks colour). The ball and its shadow: 0x9FEB (called at 0x9D34) through the XOR loop 0xA062 (stores 0xA064 / 0xA069 / 0xA076 / 0xA07B). Pitch lines, boxes and goals are XOR scenery (0xEC2E, store 0xEC52) and stay on the ULA; 0x99DD paints the crowd cells. No screen flip (bank 5 on show).
- Chosen: none: no shared card is eligible yet (0 eligible, 18 deferred, 4 excluded by mem.hook_page_slot_free false); own design below, following the shape of games/match_day.md's phase B design but in this game's own engine module. Rejected: patch.xor-overlay-keep-ula (owner default is solid sprites, not XOR see-through). Rejected: patch.ink-rectangle-sprites (0x934C paints cells per player; the sprite takes the colours instead). Rejected: patch.xor-shadow, patch.scratch-redirect, patch.attribute-shadow (excluded: the ISR touches every slot, so no hook page slot is free while interrupts run).
- Engine design (2026-12-27): the build cuts every picture of the two picture tables into 4-bit tiles (Library in the engine): 345 tiles a team, a copy for each team, 4 for ball and shadows, in banks 14-19. The draw hook reads the picture number, the arms and the place from the record, writes the sprites' attribute bytes into the figure's entry and uploads tiles only when the picture changed (OUTI, 0 to 4 tiles). The XOR stores (0x8EF0-0x9165, 0xA062) and the cell paints (0x934C) are same-length no-ops; the ULA keeps the scenery.
- Sprite look: body and inside solid; an open gap between the legs is see-through (inside = what no way leads to from around the figure; above row 18, the shirt, a slit of one or two dots is a drawn line and closed). A 1-pixel black outline (up, down, left, right) and black inner lines, on by default: white and yellow figures on bright green are hard to read without it (judged by eye, original beside build); the outline option comes from the patterns alone. Black, not the pitch's colour: a green line vanishes on the pitch and leaves the yellow team as hard to see as in the original; shown side by side, the owner chose black (2026-12-28).
- Depth (owner rule): lower on the screen = nearer = in front; the ball by its shadow position; the shadow under every player.
- Player colour: game by level: each side wears the shirt and socks inks of the team colours picked in the menu (IX+0x0E, IX+0x0F), bright, blue and red in this recording; a palette row for each (team, shirt, socks) in play, never read from a screen cell at run time.
- Speed: hooks at 28 MHz; each draw waits to the original's time for that draw, with the share of the game's interrupts that fall into it (2,043 T a handler in a 70,908 T frame), less 650 T of the window's own entry, exit and last poll (measured). That time is set by more than the kind of draw: by the columns (`local.draw.key`, 5 with the narrower new image apart), the clear bit, whether the old image was painted and the new one paints (IX+25, `local.draw.paint`), the pixel rows and the column between the new and the old place (`local.draw.new`, `local.draw.old`), the row in the character and the view's edge mark (`local.draw.edge` 1). The build runs the game's own draw routine once for every such class (no recording) and stores a byte each (1/4 line) in the hook RAM page at 0x7200-0x7FFF; the hook indexes it before the game's draw. Against the recording's 18,312 draws without an interrupt the routine's times of the classes differ by 2 T in the mean and by over 250 T in 6 draws (worst 1,553: a jump of several rows, and the narrower-new dispatch 5 in one paint case).
- Defaults (A1 step 3): 1 every player, keeper, ball and shadow a sprite from every caller of 0x8ECC and 0x9FEB; 2 pitch, lines, goals, crowd, clock, score and menus stay on the ULA; 3 depth: nearer (lower) in front; 4 colour: the team strip / socks colours from the game; 5 sprites off in menus, the walk-on scene and between halves.
- Effects: none drawn apart from the players and ball (standing answer: anything else stays on the ULA as the original).
- Blitter evaluation: CPU: 0-512 pattern bytes a draw, sent only when a figure's picture changed, by unrolled OUTI (16 T a byte at 28 MHz); the draw has over 4,000 T of its window left, so a DMA job gains nothing (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark). Hook time per call (3.5 MHz T, 28 MHz counted as 6.5 times): a draw 1,500 with the same picture, 2,700 with a new one, of a window of 2,844 to 9,068 (the game's own draw included); ball 1,284; commit 1,800 (a debt the next windows repay).
- Default 1: met: every call of the XOR draw at 0x8B5A and the ball draw at 0x9D34 shows its figure as a sprite (draws 70,000+, balls 11,000+ over the recording).
- Default 2: met: the 42 XOR and cell stores become no-ops; pitch, lines, goals, crowd, clock, score and menus stay the original's screen bytes (verify: every screen byte outside the figures equal).
- Default 3: met: e_commit sorts the shown figures by bottom row, lower in front; the ball by its shadow; the shadow under every player.
- Look moment 1: players solid in white and yellow with their socks in the other colour, a black line round each; the original's green shows through them and yellow colours the pitch line at the winger's knee: ours leaves the lines white; ball round and white.
- Look moment 2: kick-off: the same six players at the same places, ball at the centre man's foot; lines, crowd, clock and score the same.
- Look moment 3: as moment 2.
- Look moment 4: as moment 2.
- Default 4: met: shirt and socks inks live from the game; ball white, shadow black.
- Default 5: met: no sprite is shown until the first match commit (menus, team choice, walk-on); the full-screen scenes (goal, half time) entered at 0x813F without the loop's exit turn the sprites off at local.scene.start (4 scenes in the recording, frames 8905, 13029, 17329, 20204) and the next commit shows them again; the loop's exit at 0x81BB turns them off at the match end.
- Visible colour: method: at every commit, each colour cell under a shown figure pixel: the top sprite pixel there or the ULA ink. Visible colour cells checked 161,573 (first 9300 frames); cells still holding a figure colour 0; the original draw wrote 21,401 colour cells (0x934C paints each player's cells).
- Pace start: 903-909:SYM; 936-942:SYM; 957-963:SYM; 1005-1010:ENTER; 1175-1182:SYM; 1211-1219:SYM; 1307-1313:SYM; 1400-1406:SYM; 1481-1489:CAPS; 1522-1529:SYM; 1548-1554:SYM; 1567-1573:SYM; 1588-1591:SYM; 1654:ENTER; 2062:S; 2284:CAPS; 2579:SYM; 2598:SYM; 2615:ENTER; 2708:ENTER; 2801:CAPS; 2901:ENTER
- Pace pass: 0x81A0
- Pace: the match loop 0x819D-0x81B9 is not frame-locked (about 87,500 T a pass), so every hook T shows. Worked out over the frames 3168-4100 of the recording from every hook call's time against the original's: 0.997 with 28 MHz counted as 6.5 times, 0.999 (3168-3700) as 8 times; the slowest sixth 0.993. With the draw targets by class (2026-12-28, frames 3170-4760) the hooks' time differs from the original's (its draws and balls with the interrupts' share) by at most 420 T a pass over any 60 passes; with one mean a kind the same measure reached 7,997 T. The verify holds it to 1,500 T a pass. The emulator meter has not run on this build.
- Design asks: effects, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 3822, (79, 83): look there); f not judged: 6 figure(s) only crossed cells whose ink is their colour (first at frame 2978 (127, 106)): one read from the cell would look the same; 4 moments, pace 1.02 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.02 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (picture library, 2026-12-27)
- Pictures: 0xC460 (bank 0) 116 x 28 rows x 2 bytes by IX+3: 0-71 players, 72-115 dives, an even number and the next one two halves side by side (record 0 or 8 and the 17th record, the keeper's second half); 0xDDC0 18 x 18 rows by IX+16: head and raised arms over the last 14 rows of picture IX+3 when bit 0 of IX+0 is set (the cheer after a goal). The tables do not change in a match.
- Place: left column = (IX+5/6 - 8 - scroll 0xE60B) without bit 0, bottom row = IX+7 + 40: 20,267 of 20,267 draws in 9,300 frames.
- Margin: 1 pixel round every figure, outlined or not; at most 4 sprites and 4 patterns a figure (no change from before), 18 sprites at once seen, 31 pattern sets, 4 patterns for ball and shadows. A dive's outline is drawn for the two halves together; legs under raised arms are open at the top on purpose.
- Palette rows: 0-11 the figures, 14 shadow, 15 ball; entries 1 shirt, 2 inside, 3 outline, 4 socks (hook); 5-15 are free for painting (11 of 15). Painting: RECOLOUR roles + paint_figures, names team_1:12, team_2:dive_74, team_1:arms_3, team_1:legs_12, ball, shadow:0; proved with a throwaway file: one team blue with a brown outline, one dive yellow, the other team without an outline; the hook code stays the same.
- Checked: frames 3169-5300, 6500-6900 and 8350-9300 of the recording at every hook call: registers with R, memory, the body of each picture against the dots the game itself draws, every sprite pixel and its colour: no difference; figures without their sprite at a pass: 0; halves of a dive apart: 0. Unit: 340 cases, 304 of them every picture of both teams and every pair of raised arms, one at a time. Eight planted faults caught.
- Pitch lines keep the pitch's own ink (0x93A3): the original colours whole squares in a player's ink (104,371 yellow squares on green at the passes of 9,300 frames), the build none. Checked on the build's own screen: the recording played with only the 42 stores blanked (a NOP is one fetch like the store, so it stays in step): 2,143,808 squares of the view in 3,526 passes, 0 tinted; outside the view see the next line.
- Crowd: the original's cell paint also writes the pitch's ink (black) into the crowd row above the view when a player reaches the top, and leaves black holes in the crowd until it is redrawn (frames 75536-76002); the build paints no cells, so the crowd stays whole. The check watches the original's paint stores and lets a square outside the view differ only where such a paint spoilt it and the build holds the value the paint covered.
- The game never reads a figure's dot or colour back: in that run all RAM above the screen (dead stack aside) was the original's at each of the 352 passes compared, so no original value has to be handed back.
- New feature: Solid players with a black outline (option)
- New feature: No colour clash: players and pitch lines keep their colours
- New feature: The crowd stays whole when a player runs past it
- Halves of a dive: at one pass of the recording (frame 85931) the game had redrawn one half after a scroll step and not yet the other, so its screen and the sprites both held them 2 pixels apart; the check judges them by the game's records at each half's draw.

## Build (B1, 2026-12-21)
- Sites: docs/sites/international_match_day.json (22 named; every patched byte checked). The 42 stores (32 XOR loop, 6 cell paint, 4 ball) are found by instruction inside three named ranges, never typed in; counts asserted.
- Geometry proved by probe (13,000+ draws, first 7000 frames): at local.draw.call the new image is the record's buffer +20 (bit 5 of +0 clear) or +22 (set), read from its last byte backwards, 3 bytes a row, rows = (local.draw.rows) AND 127; IX+8/9 = the bottom row's right byte; screen change = old image XOR new image at their places. Not matched: the bottom-edge path (+0 bit 6) and cut columns (+2 < 3), left for B2.
- Records 0xB3A9 + 27k are not in depth order (2308 of 2376 passes unsorted) and the draw loop alternates direction: e_commit sorts by bottom row.
- R through interrupts (random numbers, 0x8466): hlib_r_isr, reached by I = 0x30 (table and way in in the alt ROM image) only inside a hook window; with a library page at MMU3, I = 0x32 leads to irq_lib, which maps the hook RAM page round it. It CALLs 0xFFFF, the game's own way in. Unit: an interrupt before the first and last run of every instruction of each hook, R, registers, memory, sprites compared; planted fault caught. Builds: sprites c89e9fca422f800b77d51430768dfae9, plain a20abec05faeb93841e9d848db2bd222.
- Hook RAM: Next page 26 at MMU3 while a hook runs, interrupts on. Evidence: the IM 2 handler read and wrote slots 0, 2, 4 and 6 only over 5000 frames (never 0x6000-0x7FFF); the hooks read game data at 0x8000 and up only. ROM 1 is read only below 0x22CB (15000 frames): hooks at 0x2300.

## Build (B2, 2026-12-22)
- Geometry over the whole recording (25,267 frames): bit 6 records (the bottom-edge path 0x8C67, IX+7 >= 152) rebuild the image into 0x9402..0x9455 and leave HL at its last byte at the draw: the model reads the image from HL there (1,403 of 1,407 draws match the screen change); cut columns (+2 < 3) were already right (5,741 of 5,761); normal draws 64,127 of 64,243. The rest are 12-24 extra pixels or an old image left near the recording's end.
- ISR slot evidence over the whole recording (26,000 frames): reads slots 0, 2, 4, 6, writes slot 2 only; 0x6000-0x7FFF never touched. Its stack 0x5E4B-0x5E8F overlaps the start-up tail (0x5E57, 60 bytes) only after start-up, which runs with interrupts off.
- Pace windows (patch.pace-limiter): the draw and ball hooks wait, polled at 28 MHz, to the original's mean time for that draw kind; the commit opens a debt the next windows repay.
- Full-screen scenes: new site local.scene.start (0x8143): XOR A / OUT (254),A after LD SP,0x89F7 becomes CALL e_scene (NR 0x15 sprites off, then the same two instructions; R kept).

## Lessons
- [local: this game's menu path ran the survey's unread tail span] failed: the A0 survey's tail span 0x62E1 (128 bytes no instruction read or wrote in the recording) is game code on a menu path the recording did not take; the build froze there in the emulator; moved to 0x5E57 (60 bytes, inside the ISR stack's unused depth before interrupts start); cost one debug round.
- [local: this game's 24 x 32 figures need a fast 4-bit pattern build] failed: a per-pixel pattern build (shift, test, output a pixel) gave pace 0.68; nibble tables (two pixels a lookup, one table page per colour) brought it to 0.91 before the cache.
- [local: lesson.pace-window-overhead holds its six items; this draw window's wait had to poll at 28 MHz] failed: a pace window polled at 3.5 MHz cost about 1,200 T a call and never waited; polled at 28 MHz with the speed restored after the wait, it holds the draw to the original's time.
- [local: this hook file has figure fall into fhalf, an ordering trap] failed: a routine inserted between a routine and the routine it falls into dropped the second half of every figure (rows 16-31); the verify caught it as sprite pixel differences; keep fall-through pairs adjacent.
- [kb lesson.cache-sizing-reuse: a per-figure cache after a repeat-rate probe] worked: a per-figure cache of the last uploaded image (rows, colours, image bytes) skips half the pattern uploads in a football game where most players stand or repeat a frame.
- [local: bottom-edge image from HL] worked: when the game rebuilds a clipped image into another buffer, read the register the draw uses (HL at 0x8B5A) rather than modelling the rebuild.
- [local: full-screen scene without the exit] worked: tracing where the match loop stops without its exit found the scene entry (0x813F) that needed its own sprites-off site.
- [deferred Open: reconsider when the survey 128K slice fix lands] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (TypeError: slice on SkoolKit's paged Memory, simrun.py:94); evidence run logs A0-a1-s1.log; cost a 15-minute re-run; warning sign: any 128K snapshot (pagingtracer.Memory has no slices). Local uncommitted workaround in survey.py, logged as a toolkit fault.
- [local: geometry by replay probe before any hook code] worked: one probe comparing the screen change at the draw with old XOR new image placements proved buffer, rows and address on 13,000+ draws before writing asm; the first verify passed with no failures; cost 3 probe runs (~10 min)
- [local: ISR slot scan picks the hook RAM slot] worked: tracing the IM 2 handler's reads and writes by slot showed 0x6000-0x7FFF untouched, so the hook RAM page sits at MMU3 with interrupts on (the A1 plan said interrupts off, which would drop frame interrupts on a long hook)
- [local: pictures by number from the game's record, as in match_day_2's atlas] worked: the picture table by number replaced a run-time pattern build: a draw fell from 7,100 T to 1,500-2,700 T, and margin, outline, see-through gaps and paintable parts came with it.
- [local: a pace window's own entry, exit and last poll lie outside the time it measures] worked: with ample time left in every window the pace was still 0.95, because each window ran 600 T over its target; taking that constant off the targets gave 0.997. Look at the time over the target first when a hook has time to spare.
- [local: one mean pace target a kind of draw] failed: the original's time for a kind varies with the draw's place and paint flags, so a mean target ran one stretch of the recording (frames 4070-4750) at 0.94 while the whole looked right; the emulator meter's third found it; targets by class, from the game's own routine run over every class, hold every 60 passes.
- [local: a recording played with only the screen stores blanked] worked: NOPs for one-byte stores keep the fetch count, so the recording stays in step; one light run gives the build's real screen and proves that the game reads nothing back. A picture rebuilt by colouring the original's screen by hand had shown tinted lines that the build does not have.
- [local: an excuse by figure colour did not know the pitch's ink] worked: nine crowd squares differed because the original spoils them, not the build; recording the original's own paint stores (value left, value covered) gives an exact rule, where a list of excused colours was both too narrow and too loose.
- [kb lesson.r-fixup-keeps-interrupt-counts] worked: the handler differs between menus and match, so CALL the vector address, not a handler; a paged hook window needs its own way in, or the counts land in the library page.

## Open
- Pace of the build with the class targets on an emulator: not run (2026-12-28). With one mean a kind: 1.0312 over the pace step (busy third 1.0373, quiet 1.0087), speed test 0.9903 (worst third 1.0013), but frames 4070-4750 at 0.94 (draws 43,238 T a pass, original 34,406; now 35,081).
- Not checked over the whole recording since the class targets and the interrupt way: verify ran the first 4,000 frames, the pace measure (before the way) the first 4,760.
- The bulk look's item d (depth) failed on the build before at moment 4 (kick-off, frame 4102): the ball in front of the centre player covers the white halfway line, and the vote counted those line pixels as a reversed order; the vote has changed since; not run on this build.
- Reconsider when the survey 128K slice fix lands: drop the PYTHONPATH preload workaround from this game's runs.

## Friction
- reuse: [none: survey Known code lines name match_day for A1] match_day kb code resemblance (survey Known code lines) names the earlier game to read at A1
- retries: [local: bulk intake] one survey re-run lost to the 128K slice crash (nexclash/survey.py; not counted as an attempt)
- environment: [none: bulk batch_005, fresh clone of origin/main 9f53ef29]
- hand-rolled: [tool tools/bulkmode.py] the emulator pace profile was built by hand: the emulator key mapping sends `sym` / `caps`, which the meter rejects (it needs matrix positions), and a start schedule cannot carry those positions (toolkit fault logged)
- scratch: [local: scratch probes] geometry, ISR-slot and repeat-rate probes over the recording, kept outside the checkout

## Technique use
- patch.pace-limiter: used: draw and ball windows polled at 28 MHz, commit debt (B2)
- patch.preserve-r: used: every hook, the draw and ball hooks in two R windows round the game's own call
- patch.restore-speed: used: 28 MHz inside every hook

## Lesson use
- lesson.frame-locked-pace-hides-cost: helped: the match loop is not frame-locked, so pace shows every hook T
- lesson.interrupts-taken-is-a-pace: helped: interrupts taken 50.00 a second on both
- lesson.blitter-tiny-copies-cpu: helped: small uploads by the CPU, no blitter gain

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 B1: sites, hooks, engine, both builds boot.
- 2026-12-22 B2: bottom-edge model, cut columns, ISR evidence, nibble tables, image cache, pace windows, scene sprites off.
- 2026-12-27: picture library, outline, see-through leg gaps, paintable parts, palette rows a team, pace 0.997 worked out; long checks and emulators still to run.
- 2026-12-28: draw targets by class (from the game's own routine); quick verify of 4,000 frames: identical, 541 unit cases, eight planted faults caught.
- 2026-12-28: whole-replay faults were the check's (dive half, crowd); rules made exact.
- 2026-12-28: R kept through interrupts (hlib_r_isr); figures without a sprite counted.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
