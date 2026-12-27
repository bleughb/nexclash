# International Match Day (128K, Ocean 1986 football, Match Day sequel)

Techniques: `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 (pace, look) built and verified (EXIT selftest quick 2000 and 20000 passed 2026-12-22); the counted check is not run yet: the bulk look's depth vote and the emulator pace step stop it (see Open). Inputs: international_match_day.z80 sha256 fac7a96a5395, international_match_day.rzx sha256 48eef358a1a9. Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
128K; PC 46002 (0xB3B2); IM 2, DI, I = 0xC3; up to 32 bytes below the interrupted SP; border 0. Plain: international_match_day.nex: tail at 0x62E1 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (142 bytes the game reads there, first 0x5B00); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: two teams of footballers, ball and keeper moving over the pitch; the players' ink paints dark-blue / red colour cells through the green pitch, heavy visible clash). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 143729 frames surveyed; no open call below machine-played)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: direct drawing, no screen flip (bank 5 on show throughout; banks 0, 1, 3, 6 paged at 0xC000). 0x8ECC (38179 calls, 3484197 pixel / 292475 attr bytes) draws the pitch view in strips into the screen; 0x934C attribute writer (27037 calls, called by 0x8ECC and 0x8B43); 0x99DD attribute writer; 0xEC2E figure plotter (masked / OR, 7828 calls, x 0-255, y 16-183); 0xFD69 full-screen block copy (72 calls, menus / crowd scene). Code resemblance at 1.00: 0x8ECC = match_day 0x8ECE (screen copier), 0xEC2E = match_day 0xEC2E (plotter) in docs/kb/games/match_day.json. Pacing: IM 2 (I=0xC3, vector -> 0xFFFF -> 0x8A56), 11705 interrupts in 15001 frames; the ISR writes 7FFD (OUT at 0x8A5F/0x8A69, 0xB1CC/0xB1DC), switches stacks, uses EXX and AF'. R: LD A,R at 0x8466 (random, AND n follows). Survey play fact: xor yes. Self-modifying code: 96 bytes (39 opcode, 57 operand). 0x5B00 page read before written (keep_printer_buffer). Clash CLEAR by the measure (38.7% of frames, worst 251 cells), clearly visible in the preview.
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
- Engine design (B1): one hardware sprite per player, the ball and the ball shadow. A hook at the image build (0x8DEA) records which graphics row and shift each player's buffer holds; a hook at the draw (0x8B5A CALL 0x8ECC) turns the shown buffer into a 4-bit pattern and places the sprite at the player's new screen address; the XOR screen stores in 0x8EF0-0x9165 and the ball loop 0xA062 become same-length no-ops so the ULA keeps only the scenery (lesson.nop-stores-keep-timing), and the cell paints in 0x934C stop painting player cells. A frame hook on the match loop shows the sprites in depth order. Hooks run with interrupts off while the state page is mapped (the ISR reads slots 0 / 1 and pages slot 6); R kept (LD A,R at 0x8466, card patch.preserve-r method).
- Sprite look (owner rule 2026-12-21): every sprite solid inside its figure's mask, never see-through; the pitch shows only around the figure.
- Depth (owner rule): lower on the screen = nearer = in front; the ball by its shadow position; the shadow under every player.
- Colour: each player takes its strip colour (IX+0x0E) and socks colour (IX+0x0F) live from the game, so the menu team colours and the controlled-player socks indicator keep working; ball and shadow white / black.
- Speed (owner rule): hooks at 28 MHz; overall timing stays the original's (the match loop waits on the interrupt).
- Defaults (A1 step 3): 1 every player, keeper, ball and shadow a sprite from every caller of 0x8ECC and 0x9FEB; 2 pitch, lines, goals, crowd, clock, score and menus stay on the ULA; 3 depth: nearer (lower) in front; 4 colour: the team strip / socks colours from the game; 5 sprites off in menus, the walk-on scene and between halves.
- Effects: none drawn apart from the players and ball (standing answer: anything else stays on the ULA as the original).
- Blitter evaluation: CPU: about 900 pattern bytes a frame (match play: about 3.5 figure draws a frame, half of them cache hits that upload nothing; a miss sends 512 bytes in blocks of 128 to the pattern port, each byte built by the CPU from a 2-bit nibble table per image byte and colour); ball and shadow 256 bytes each a pass; the cache rewrite is one LDIR of up to 99 bytes. The blitter copies and fills bytes but does not expand bits, so the uploads are below the crossover (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); no DMA job, so no core 3.03.00 DDMA gate; the CPU path is the only path. Hook time per call at 28 MHz (in 3.5 MHz T, first 6000 frames): draw 7,142 (455 over the original's draw, the pace window included), ball 2,539, commit 2,695 (the debt repaid by the next draws' windows), scene 345.
- Default 1: met: every call of the XOR draw at 0x8B5A and the ball draw at 0x9D34 shows its figure as a sprite (draws 70,000+, balls 11,000+ over the recording).
- Default 2: met: the 42 XOR and cell stores become no-ops; pitch, lines, goals, crowd, clock, score and menus stay the original's screen bytes (verify: every screen byte outside the figures equal).
- Default 3: met: e_commit sorts the shown figures by bottom row, lower in front; the ball by its shadow; the shadow under every player.
- Default 4: met: strip colour (IX+0x0E) and socks colour (IX+0x0F) live from the game; ball white, shadow black (colours provisional).
- Default 5: met: no sprite is shown until the first match commit (menus, team choice, walk-on); the full-screen scenes (goal, half time) entered at 0x813F without the loop's exit turn the sprites off at local.scene.start (4 scenes in the recording, frames 8905, 13029, 17329, 20204) and the next commit shows them again; the loop's exit at 0x81BB turns them off at the match end.
- Visible colour: method: at every commit, each colour cell under a shown figure pixel: the top sprite pixel there or the ULA ink. Visible colour cells checked 161,573 (first 9300 frames); cells still holding a figure colour 0; the original draw wrote 21,401 colour cells (0x934C paints each player's cells).
- Pace start: 903-909:SYM; 936-942:SYM; 957-963:SYM; 1005-1010:ENTER; 1175-1182:SYM; 1211-1219:SYM; 1307-1313:SYM; 1400-1406:SYM; 1481-1489:CAPS; 1522-1529:SYM; 1548-1554:SYM; 1567-1573:SYM; 1588-1591:SYM; 1654:ENTER; 2062:S; 2284:CAPS; 2579:SYM; 2598:SYM; 2615:ENTER; 2708:ENTER; 2801:CAPS; 2901:ENTER
- Pace pass: 0x81A0
- Pace: hooks at 28 MHz. The match loop 0x819D-0x81B9 is not frame-locked (about 87,500 T a pass, about 4.3 draws a pass), so every hook T shows in the pace. Simulator: 424 / 427 passes of 0x81A0 in 600 frames after the start keys (0.9930). Emulator meter (JNext): 36.73 / 37.29 game updates a second (0.98498), interrupts taken 50.00 / 50.00, hook time 39.56% (JNext's 28 MHz runs at about 6.5x, not 8x). Without the pace windows the cache made the simulator run faster than the original (1.095); the windows wait (polled at 28 MHz) to the original draw's time by dispatch and colour-clear bit, and the commit's time is a debt the windows repay.
- Design asks: effects, outlines, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Build (B1, 2026-12-21)
- Sites: docs/sites/international_match_day.json (22 named; every patched byte checked). The 42 stores (32 XOR loop, 6 cell paint, 4 ball) are found by instruction inside three named ranges, never typed in; counts asserted.
- Geometry proved by probe (13,000+ draws, first 7000 frames): at local.draw.call the new image is the record's buffer +20 (bit 5 of +0 clear) or +22 (set), read from its last byte backwards, 3 bytes a row, rows = (local.draw.rows) AND 127; IX+8/9 = the bottom row's right byte; screen change = old image XOR new image at their places. Not matched: the bottom-edge path (+0 bit 6) and cut columns (+2 < 3), left for B2.
- Records 0xB3A9 + 27k are not in depth order (2308 of 2376 passes unsorted) and the draw loop alternates direction: e_commit sorts by bottom row.
- Hook RAM: Next page 26 at MMU3 while a hook runs, interrupts on. Evidence: the IM 2 handler read and wrote slots 0, 2, 4 and 6 only over 5000 frames (never 0x6000-0x7FFF); the hooks read game data at 0x8000 and up only. ROM 1 is read only below 0x22CB (15000 frames): hooks at 0x2300.
- Pattern sets: 31 sets of four 4-bit patterns (figure 24 x 32 = 2 x 2 tiles), a set is taken only when no entry holds it and the last commit did not show it (no upload into a shown pattern); ball 124 / 126, shadow 125 / 127 alternate.
- Look as built (provisional colours): pixel 1 + ink (strip colour above the bottom 8 rows, socks there), 9 = bright pitch green inside each row's span (solid), 0 transparent; ball white, shadow black; palette bright (pitch attribute 0x67 at frame 3400).
- Verify (first 3260 frames): 269 draws, 125 balls, 124 commits, registers incl. R and memory identical, 15318 sprite pixels and colours as the design's model; extra T per draw 13.5k (3.5 MHz T), worst frame 61k: a B2 pace item.

## Build (B2, 2026-12-22)
- Geometry over the whole recording (25,267 frames): bit 6 records (the bottom-edge path 0x8C67, IX+7 >= 152) rebuild the image into 0x9402..0x9455 and leave HL at its last byte at the draw: the model reads the image from HL there (1,403 of 1,407 draws match the screen change); cut columns (+2 < 3) were already right (5,741 of 5,761); normal draws 64,127 of 64,243. The rest are 12-24 extra pixels or an old image left near the recording's end.
- ISR slot evidence over the whole recording (26,000 frames): reads slots 0, 2, 4, 6, writes slot 2 only; 0x6000-0x7FFF never touched. Its stack 0x5E4B-0x5E8F overlaps the start-up tail (0x5E57, 60 bytes) only after start-up, which runs with interrupts off.
- Draw hook ([kb lesson.cache-correctness: every image byte compared on a hit]): the 4-bit patterns come from nibble tables (two pixels a lookup by colour), and a per-figure image cache skips the upload when rows, colours and image bytes equal the figure's last upload and the figure stayed shown (49% of draws repeat).
- Pace windows (patch.pace-limiter): the draw and ball hooks wait, polled at 28 MHz, to the original's mean time for that draw kind; the commit opens a debt the next windows repay.
- Full-screen scenes: new site local.scene.start (0x8143): XOR A / OUT (254),A after LD SP,0x89F7 becomes CALL e_scene (NR 0x15 sprites off, then the same two instructions; R kept).
- Verify (first 9300 frames, through the first goal scene): draws 20,320, balls 3,527, commits 3,526, scenes 1; registers incl. R and memory identical; 3,654,373 sprite pixels and colours as the model. Negatives detected: sprites never shown; figures left on the screen; R not handed back; socks colour ignored.

## Lessons
- [local: this game's menu path ran the survey's unread tail span] failed: the A0 survey's tail span 0x62E1 (128 bytes no instruction read or wrote in the recording) is game code on a menu path the recording did not take; the build froze there in the emulator; moved to 0x5E57 (60 bytes, inside the ISR stack's unused depth before interrupts start); cost one debug round.
- [local: this game's 24 x 32 figures need a fast 4-bit pattern build] failed: a per-pixel pattern build (shift, test, output a pixel) gave pace 0.68; nibble tables (two pixels a lookup, one table page per colour) brought it to 0.91 before the cache.
- [local: lesson.pace-window-overhead holds its six items; this draw window's wait had to poll at 28 MHz] failed: a pace window polled at 3.5 MHz cost about 1,200 T a call and never waited; polled at 28 MHz with the speed restored after the wait, it holds the draw to the original's time.
- [local: this hook file has figure fall into fhalf, an ordering trap] failed: a routine inserted between a routine and the routine it falls into dropped the second half of every figure (rows 16-31); the verify caught it as sprite pixel differences; keep fall-through pairs adjacent.
- [kb lesson.cache-sizing-reuse: a per-figure cache after a repeat-rate probe] worked: a per-figure cache of the last uploaded image (rows, colours, image bytes) skips half the pattern uploads in a football game where most players stand or repeat a frame.
- [local: bottom-edge image from HL] worked: when the game rebuilds a clipped image into another buffer, read the register the draw uses (HL at 0x8B5A) rather than modelling the rebuild.
- [local: full-screen scene without the exit] worked: tracing where the match loop stops without its exit found the scene entry (0x813F) that needed its own sprites-off site.
- [deferred Open: reconsider when the survey 128K slice fix lands] failed: the A0 survey crashed after 15000 frames in survey.tile_layer_maps on this 128K recording (TypeError: slice on SkoolKit's paged Memory through simrun's wrapper, simrun.py:94); evidence run logs A0-a1-s1.log; cost one 15-minute survey re-run; earlier warning sign: any 128K snapshot (pagingtracer.Memory has no slices). Local uncommitted workaround in survey.py, logged as a toolkit fault.
- [none: stage 0 only ran the survey] worked: not yet (stage 0)
- [local: geometry by replay probe before any hook code] worked: one probe comparing the screen change at the draw with old XOR new image placements proved buffer, rows and address on 13,000+ draws before writing asm; the first verify passed with no failures; cost 3 probe runs (~10 min)
- [local: ISR slot scan picks the hook RAM slot] worked: tracing the IM 2 handler's reads and writes by slot showed 0x6000-0x7FFF untouched, so the hook RAM page sits at MMU3 with interrupts on (the A1 plan said interrupts off, which would drop frame interrupts on a long hook)
- [deferred Open: reconsider when the survey 128K slice fix lands] process: a 128K survey or scan needs the slice workaround (PYTHONPATH preload); logged as a toolkit fault by H5

## Open
- Pace 0.99 (simulator 0.9930, emulator 0.98498): under 1.00; the draw hook's remaining cost is the pattern build on a cache miss.
- The bulk look's item d (depth) fails at moment 4 (kick-off, frame 4102): the ball sprite (in front of the centre player by its shadow, default 3) covers the white halfway line, where the original's XOR ball cancels against the line; the depth vote reads those 4 line pixels as a reversed order (2 agree). The vote counts ULA ink under the figures as depth evidence.
- The emulator pace step cannot give this game a ratio: its key profile sends SYM / CAPS as names the meter rejects; measured by hand with matrix keys: 0.958 (worst third), 0.98498 overall.
- Reconsider when the survey 128K slice fix lands: drop the PYTHONPATH preload workaround from this game's runs.

## Friction
- reuse: [none: survey Known code lines name match_day for A1] match_day kb code resemblance (survey Known code lines) names the earlier game to read at A1
- retries: [tool nexclash/survey.py] one survey re-run lost to the 128K slice crash (toolkit; not counted as an attempt)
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
- lesson.blitter-tiny-copies-cpu: helped: the uploads are CPU-built bytes, no blitter gain

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 B1: sites, hooks, engine, both builds boot.
- 2026-12-22 B2: merged origin/main; bottom-edge model, cut columns proven, ISR evidence over the whole recording, nibble tables, image cache, pace windows, full-screen scene sprites off; record; check not run (two toolkit stops, Open).
