# mercenary (48K, Mercenary: Escape from Targ, Novagen 1987: wireframe 3D flight and walking)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: B2 PASS again (2026-12-23), beta. The build that passed first showed some changes of view half made for one frame (Results, "A change of view"); the copy and the swap now keep off the beam. Inputs: mercenary.z80 sha256 b92e4408d791, mercenary.rzx sha256 c6b4314da6ef. Next: a board test of the default build and of its two options (never run on a board); SD save (parked, Build).

## New features
- New feature: Full speed, no wait for the original pace (option)

## Snapshot and start (0b)
48K; PC 45030 (0xAFE6); IM 2, EI, I = 0x98; up to 24 bytes below the interrupted SP; border 0. Plain: mercenary.nex: tail at 0x5CF8 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (25 bytes the game reads there, first 0x5B02); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes, as a wireframe view: the whole 208 x 112 view is redrawn into a back buffer each pass and copied to the screen (survey: pixel memory redrawn through 98% of 305 s; 0xCA1D copies 66% of the pixel bytes). No sprites: the figures are lines (buildings, craft, the ground grid).
- GATE: OK - every CALL site to the top plot routines in code that ran was reached
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable (route: the lines on a Layer 2 overlay, the game's own code and pace kept; no clash measured, so the gain is solid, coloured lines and speed, the route of games/castle_master.md)

## Observations (basis; scope: this recording)
- observed: snapshot PC 0xAFE6 is the control-choice wait of the start code (0xAFBB: DI, LD SP,0xB9B0, relocation LDIR 0x6060 -> 0x5B02, IM 2 set-up at 0xB20C, menu text), so the start state is before play. Back buffer 0xA880-0xB3FF (26 bytes a row, row y at 0xB3E6 - 26y, 112 rows) written by 0xCCA6 / 0xCAD8 (the horizon fill) and 0xCD7D (the line routine, 1,098,600 bytes in 15,000 frames); 0xCA1D's copy (0xC455) moves it to the screen, flipped, from 0x4043. IM 2 handler 0xC5F5 (vector 0xFAFA) runs the message scroller. R read at 0xC73E (random numbers). Pacing: busy (12,065 busy frames, no HALT wait); 14,942 interrupts in 15,000 frames.
- observed (own replay, 40,000 frames): 8,264 view passes (about 4.8 frames each), lines 13.6% of all T (about 44,600 T a pass), the copy 55,491 T a pass; at most 63 lines a pass; drawers entered 95,271 times over 8 quadrant routines
- inferred: the 8 quadrant routines (0xBD80, 0xC201, 0xC246, 0xC287, 0xC2CE, 0xC30B, 0xC34C, 0xC38D) are reached only by PUSH DE / RET from the dispatcher at 0xCF7F, so a CALL scan cannot see them (stage A1 reads them)
- unknown: the save / load path (custom tape code at 0xDCB0) is not in the recording

## Patch plan (STANDARD 4-5)
- Routine 0xBD80: back buffer writer. Evidence: 0xBDA2 LD (HL),A
- Routine 0xC201: back buffer writer. Evidence: 0xC225 LD (HL),A
- Routine 0xC246: back buffer writer. Evidence: 0xC269 LD (HL),A
- Routine 0xC287: back buffer writer. Evidence: 0xC2AD LD (HL),A
- Routine 0xC2CE: back buffer writer. Evidence: 0xC2EF LD (HL),A
- Routine 0xC30B: back buffer writer. Evidence: 0xC32F LD (HL),A
- Routine 0xC34C: back buffer writer. Evidence: 0xC370 LD (HL),A
- Routine 0xC38D: back buffer writer. Evidence: 0xC3AC LD (HL),A
- Routine 0xC455: screen copier. Evidence: 0xC45F LDI
- Routine 0xCC7E: back buffer writer. Evidence: 0xCC7E PUSH DE
- Routine 0xC4DE: other. Evidence: 0xC4E4 LD A,(0x435D)
- Routine roles in full: 0xBD80 line quadrant 1: y+1 each step, x-1 on the fraction's carry, stops left of x 0; 0xC201 quadrant 2: x+1, y+1 on carry, stops below row 111; 0xC246 quadrant 3: y+1, x+1 on carry, stops right of x 207; 0xC287 quadrant 4: x-1, y+1 on carry, stops below row 111; 0xC2CE quadrant 5: x-1, y-1 on carry, stops above row 0; 0xC30B quadrant 6: y-1, x-1 on carry, stops left of x 0; 0xC34C quadrant 7: y-1, x+1 on carry, stops right of x 207; 0xC38D quadrant 8: x+1, y-1 on carry, stops above row 0; 0xC455 the back buffer to the screen, 112 rows of 26 bytes, flipped: row y at 0xB3E6 - 26y to 0x4043 down; 0xCC7E the horizon / underground fill under 0xCAD8, PUSH DE runs from 0xB400 down; 0xC4DE the main loop: CALL 0xF72A first, then underground at 0xC4EB or outdoors at 0xC544 / 0xC559
- Entry facts (own bytes): every quadrant routine starts with a 3-byte LD A,(0x4360) or LD A,(0x435F) (the end y or x), is entered by PUSH DE / RET from 0xCF7F with E = x, L = y, E' = the slope, and RETs to the line routine's caller; D' = 0x80 and B' = count + 1 come from 0xC3C8. Draw mode: 0xC4AD (solid: every pixel cleared) and 0xC4C4 (dotted: cleared and set in turn) rewrite 3 bytes at 8 places (table 0xBAA8); the byte at 0xBDA4 says which (0x10 solid, 0x05 dotted). Underground flag 0x435D, room colour 0x462D (its PAPER is the line colour the original shows), lift 0xDD7A, effect count 0x40DF.
- Plan: the game's code all runs as before (the ULA keeps the horizon and its own lines, the R reads and the timing). Hooks: (1) each quadrant entry: JP to a hook that, at 28 MHz, plots the same pixels (the same stepping, carries and stops) into the back Layer 2 buffer (256 x 192, clip window 24-231 x 16-127 over the 208 x 112 view, transparent 0xE3 elsewhere), notes the line, then does the displaced LD A,(nn) and goes on; (2) the copy 0xC455: the game's own copy at 28 MHz, the Layer 2 buffers swapped with it (NR 0x12), both timed to the video beam so that a frame shows one whole view (Build), a pace window padding to the copy's original 55,491 T less the hooks' debt; (3) 0xCAD8: the noted lines of the back buffer drawn again in 0xE3 (the clear; a full clear if the note list overflowed); (4) the main loop's CALL 0xF72A: Layer 2 hidden while the lift moves (0xDD7A), so the original shows; (since 2026-12-23) at a crash hidden only when the effect count (0x40DF, set to 2 at 0xE2AB) reaches its end, in the clear hook, just before the game fills the view: before, the last view stood 5 frames in the original's line colours. Every hook keeps R (patch.preserve-r) and the caller's speed.
- Colours (an NXC toggle, on by default, owner 2026-12-21: "Keep the greys"): outdoors dotted lines grey 0x6D, solid lines dark white 0xB6 (since 2026-12-22; bright white 0xFF before: a colour the original never shows here, and the owner's words name the greys only); underground the room's PAPER (0x462D), so a dark room stays dark. The toggle's other build shows no Layer 2: the original look.
- Speed: an NXC toggle without the pace window (the copy and the hooks at 28 MHz); the default keeps the original pace (pace minimum 0.96).
- SD save: the default (docs/SDSAVE.md); the game's tape code at 0xDCB0 (save 0xDCB5, load 0xDCF0) is its own, not the ROM's: B1 decides hook or park with evidence.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xC73E LD A,R), patch.pace-limiter (hook.faster_than_original true: the copy 0xC455 runs at 28 MHz, 55,491 T original), patch.display-atomic-switch (hook.updates_visible_image true: the Layer 2 front / back swap with the copy 0xC455, both off the beam). Rejected: patch.xor-overlay-keep-ula (the lines AND and OR, no XOR: 0xBDA1 AND E), patch.scratch-redirect (the ULA view needs the same buffer for its horizon).
- Blitter evaluation: CPU: the game's own copy moves 2,912 bytes a pass (112 rows of 26 LDI, at 28 MHz in the hook), about 610 bytes a frame in blocks of 26, below the crossover (lesson.blitter-tiny-copies-cpu); the lines are single bytes and the clear redraws the noted lines (about 1,500 bytes a pass, no rectangle); the full Layer 2 clear (4 x 8,192 bytes, LDIR) runs only when a note list fills (300 lines; at most 63 a pass seen). No DMA job (lesson.dma-copy-loses-interrupt), so no core gating is needed.
- Colours kept: #6D6D6D: owner 2026-12-21, "Keep the greys"
- Paint: `NO_SPRITES` with `scenery_map` = the ULA colour cells (the lines are Layer 2, the view has no tile map).
- Design asks: none
- See-through: no: lines only, no sprites
- Approved by standing answers of 2026-12-19 (sha256 2c9089dc49a157f6a6733b2b432f4d1a3cb0521113a9e20f52757c13df10fce4): 2026-12-19, the owner's own words: "your list is good" (accepting the list below as written, unchanged)
- Speed revisit: 2026-12-23, pace 0.9875 (simulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, f, g, h); c, d, e not applicable (a route with no sprites); 4 moments, pace 0.99 (simulator); defer-to-owner (the owner may overturn it)

## Build (B1)
- Sites (docs/sites/mercenary.json, register true): the 8 quadrant entries (3-byte LD A,(end) -> JP veneer), the copy at its second instruction 0xC457 (LD HL,0xB3E6), the clear at its second instruction 0xCADA (LD (0xCC72),A), the main loop's CALL 0xF72A at 0xC4DE. One instruction a site: the first replay hit 0xC457 and 0xCADA from an interrupt that came between the two instructions of the 5-byte sites first tried, so each site is now one instruction and their first instruction runs as before.
- Code page 24 at slot 1 while a hook runs (veneers in the ROM's free 0x386E-0x3937, the same bytes in the page); Layer 2 buffers banks 16 and 19, mapped at slot 0 only while a line is plotted. Slot 0 is safe here: IM 2 with I = 0x98, the handler at 0xC5F5 in RAM, and the whole-recording scan names every reader of 0x0000-0x3FFF (below).
- R kept (the game reads R at 0xC73E): deltas measured by the verify (line 114, copy 75, clear 116, main 117).
- Pace: the copy hook's window pads the copy (55,109 T from 0xC457) to the original, less the debt the line, clear and main hooks ran up; window cases 1.000 x at 6.5 x and 8 x (target 3,843 sixteenths of a line, the hook's own 1,300 T outside the wait taken off). Over 20,000 frames the debt was repaid in full at the copies (0.0% added).
- First differential check: 20,000 frames IDENTICAL (40,832 lines, 1,751,125 line pixels against the original's own stepping, 3,217 clears, 3,189 layer checks); 76 unit cases (every site at 4 clocks, every quadrant from the view's corners and edges); 7 of 7 negative controls caught.
- Printer buffer kept (keep_printer_buffer): the game reads 30 bytes at 0x5B02 before writing them (its start code put them there).
- A change of view and the beam (2026-12-23): the view is shown twice, the ULA's lines (the copy: 31 lines of the beam at 8 x, 38 at 6.5 x) under the Layer 2 lines (one register write), so both must change while no part of them can be seen half made. The copy hook reads the video line (NR 0x1E / 0x1F, 0 = the first pixel row; the view is rows 16-127): from 128 to 12 it swaps first and copies ahead of the beam; from 102 to 127 it copies behind the beam (the frame still shows the old view) and swaps once the beam is past row 127; from 13 to 101 it waits for 102, at most 89 lines, inside the pace window, so the pad gives the time back. The two hidings of Layer 2 (lift, crash) wait for the beam to leave the view as well. The same in the two options.
- SD save: parked at B2 with evidence (no attempt spent on a build): the toolkit's SD module takes only ROM tape calls and their copies, and adds itself only on auto's generic path, never to a dedicated engine (docs/SDSAVE.md, "Dedicated engines are not touched"). This game's tape code is its own: save 0xDCB5 writes 0x0670 bytes from 0xA95F, the first 64 bytes 0xFF and a 0 (its leader inside the data), load 0xDCF0 reads 0x062C bytes to 0xA99F; success returns with carry set, break or error with carry clear. A hook here needs an esxDOS call from a build that maps its code page at slot 1 and turns automap off: a ROM-paging trampoline that stays mapped, automap on for the call (lesson.sd-save-needs-automap-on), 4 slots, errors to the game's own carry-clear return. The save and load are not in the recording, so no verify reaches them. Next: an SD module entry for a dedicated engine's own tape routine.

## Approved defaults
- Default 1: not covered: the game has no figure plotter. Every object (buildings, craft, the city grid, the rooms) is wireframe lines drawn by the 8 quadrant routines 0xBD80-0xC38D into the one view buffer; there are no masked figures to make into sprites. The lines themselves go to the Layer 2 overlay instead (Results: 1,751,125 line pixels matched).
- Default 2: met: the horizon (ground and sky), the panel, the scroller, the messages and all text stay the game's own ULA output, byte for byte (the memory compare at every hook covers the back buffer, the screen and the attributes).
- Default 3: not covered: no figure is a sprite, so there is no sprite depth. The original's draw order holds for the lines: Layer 2 lines are plotted in the order the game draws them, one colour per pixel, the last line drawn wins as in the game's own buffer; the overlay sits over the ULA as the game's lines sit over its horizon.
- Default 4: met: one colour a line type (outdoors dotted lines grey 0x6D, solid lines dark white 0xB6, the panel's white; underground the room's PAPER, a value the game sets), the grey by the owner's words of 2026-12-21: "Keep the greys" (over the original-16-colours default for this game); the Coloured lines toggle off gives the original look.
- Default 5: not covered: no sprite is ever shown, so none needs turning off. The overlay has the same care: Layer 2 is off while the lift moves (the main-loop hook) and for the game's fill of the view after a crash (the clear hook) and until the setup is done; the game has no pause or message window over the view.

## Pacing measurement
- Pace start: 87-95:3; 2500-2501:SYM
- Pace note: SYM is known to every pace path since the shared key table (2026-12-22); the emulator meter reaches play with it (151 passes).
- Pace pass: 0xC457
- Pace keys: K:LEFT,K:FIRE
- Screen compared: the game keeps variables in the screen's memory (frame counter 0x4280, flags 0x427D, 0x429E), and the build leaves the ULA screen as the original's
- The pace start's second key is a harmless late press (SYM, which the intro ignores) that only moves the dry run's 600-frame window past the game's own intro: the first view pass comes at frame 2651 with or without it (dry run of 3,200 frames after the first key: the first pass at 2651).
- Model (20,000 frames of the recording): a view pass every 4.8 frames (3,189 copies, 40,832 lines). Original T a pass: lines 49,300 (3,853 a line), the copy 55,109, the clear 13. The hooks add 1,259 T a line, 7,690 T a clear (the wipe) and 388 T a main-loop pass at 3.5 MHz; the copy at 28 MHz frees about 46,000 T a pass, and the window pads to the original less that debt: repaid in full (5,829 T left over 20,000 frames, 0.0% added). Window cases: 1.000 x the original at 6.5 x and 8 x.

## Dependency investigation
- Nothing the game reads changes: the build writes only the 11 site instructions (no writer of any site byte in the whole recording, scan --writers); the back buffer, screen, attributes and variables stay the original's (the memory compare at every hook).
- The ROM: 4 instructions read 0x0000-0x1C42 (the sound noise routine 0xEEC3 and its callers 0xB2C9, 0xCB0B, 0xDB9B, as noise bytes; it wraps at 0x2000), so nothing reads 0x2000-0x3FFF, where the code page sits during a hook. Slot 0 holds a Layer 2 page only inside the plot: an interrupt there could at worst read Layer 2 bytes as noise.
- IM 2: I = 0x98, the vector bytes 0x98FF / 0x9900 are the game's (never written by the build).

## Results
- Verify (B1 differential check, 20,000 frames): IDENTICAL: 40,832 lines and 1,751,125 line pixels against the original's own stepping, 3,217 clears, 3,189 layer checks (1,633,644 layer pixels), the lift hidden in 53 main-loop passes; 76 unit cases; 7 of 7 negative controls caught.
- A change of view (2026-12-23), pictures of every frame while the player turns on the ground, counted by one rule: a picture that stays one frame between two views (a pass lasts 3 frames or more) is half made. The plain build and the original do it too: they copy the view for 0.8 of a frame, so about 4 changes in 10 are seen half made. The first beta (6042c1bd) showed 32 of 108 on one emulator and 35 of 105 on another, worse to look at than the original's: old and new lines together, and the original's green and blue lines bare where only one layer had changed. The build now, 1,500 frames each: 0 of 272 and 0 of 266 (the Full speed option 0 of 295 and 0 of 287); the first beta over the same frames 71 of 270 and 79 of 265, the plain build 112 of 267 and 116 of 264. On the second emulator one frame of the 1,500 has one pixel wrong: the pixel written by the last instruction of the frame, which that emulator shows although the beam had passed its row 200 lines earlier. A distant point (one pixel, no line) keeps the original's colour. The engine's own check (beam_cases: the copy entered with the beam at 35 places of the frame at 6.5 x and 8 x, every write timed against the row the beam is on) fails on the first beta in 23 of 70 cases and passes now in all 70.
- Visible colour: method: the view's 14 x 26 colour cells after every copy, the build's against the original's; cells checked: 14 x 26 a copy; cells holding a line colour: 0; the original had 0 (the lines have no colour cell of their own: no line routine writes an attribute).

- Look moment 1: the city far below at 19,502: the same small square of streets in the same place, dark white where the original's is blue; the distant point beside it stays blue as in the original; panel and numbers the same.
- Look moment 2: the street grid at 2,002: every street in the original's place, dark white on the green ground, one whole view with no doubled or left-over line; the one distant point stays blue; the compass a step further on, panel and message the same.
- Look moment 3: on the ground: the craft and the pole, dotted green and blue in the original, are solid grey in the same places, the road dark white; the point in the sky stays green as in the original; horizon, panel and message the same.
- Look moment 4: turned away: the road dark white and the craft's edge grey in the same places, nothing left of the last view; the message line is further on than in the original (it shows STATUS REPORT, the original's is still empty).

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [local: lesson.publication-raster-phase already says it; nothing new for the shared lesson] failed: the lesson was there and no test asked for its phase sweep (now beam_cases): a hook that changes two layers, a 28 MHz ULA copy and a Layer 2 swap, was called atomic because the swap is one register; the frame between them showed half of each. Memory compares, layer compares at the end of the hook and pictures taken by pass cannot see it: only the time of each write against the beam can.
- [local: one more way to do what lesson.publication-raster-phase asks, for a view shown on two layers] worked: no waiting for the frame's edge: swap first and copy ahead of the beam, or copy behind the beam and swap below the view; only 89 of 312 lines need a wait, and the pace window takes it off its pad (pace unchanged).
- [none: the survey ran as designed; three checks timed out waiting (540 s each) while the second survey ran, no attempt counted] failed: none
- [none: the survey's own steps only] worked: none new
- [local: the tool side is on main already (#787)] failed (B2): a hook that borrows the game's own copy, interrupts inside hooks and variables in the screen's memory were called hook faults; the check follows all three now. A game with variables under 0x5B00 needs the `- Screen compared:` line.
- [kb lesson.one-instruction-hook-site] failed: the copy (LD A,14 / LD HL,0xB3E6) and the clear (LD A,2 / LD (0xCC72),A) first hooked as 5-byte sites; the replay entered each once at its second instruction (an interrupt return between them). Now one instruction a site.
- [kb lesson.line-truth-from-original-writes] worked: the line truth is the original's own buffer writes with the mask in E (set, clear or dotted alike): 1,751,125 line pixels over 20,000 frames.
- [kb lesson.line-colour-follows-room-paper] worked: underground the line colour is the room's PAPER (0x462D), so a dark room stays dark; bright magenta maps to 0xE7.
- [kb lesson.line-colour-follows-room-paper: evidence extended] failed (B2, 2026-12-22): the solid outdoor lines were bright white, which the original shows nowhere in play; the look's item f caught it. Dark white, the panel's white, replaces it; the grey stays by the owner's own words, which cover that grey only.
- [kb lesson.tape-header-in-data-block] process: the game's own save holds its 64-byte leader in the data; an SD save keeps the game's own counts.
- [kb lesson.find-save-by-stopping-mid-save] process: the way to find a save routine the bytes do not show (here the bytes did: 0xDCB0).
- [kb lesson.esxdos-call-rom-paging-trampoline] process: what an SD save in this build needs (parked).
- [local: a check of this game's numbers against lesson.k-window-target-saturates, nothing new for the shared lesson] worked: the copy's pace target is 3,843 sixteenths, far under 0xFFFF.

## Friction
- reuse: [none: the stage runner did every step]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a sna2skool range disassembly to read the start code, as docs/BRIEFING.md says]
- scratch: [none: one replay counter script (lines a pass, copy T), dropped after its numbers went into Observations]

## Technique use
- patch.display-atomic-switch: used: the two Layer 2 buffers swap at the game's own copy (NR 0x12 and port 0x123B in one place).
- patch.pace-limiter: used: the copy at 28 MHz padded to the original's time; the hooks' debt repaid there.
- patch.preserve-r: used: every hook leaves R as the original (hlib_r; deltas measured per hook).

## Lesson use
- lesson.blitter-tiny-copies-cpu: used: the copy stays on the CPU (26-byte rows).
- lesson.sd-save-needs-automap-on: helped: why the SD save needs its own trampoline here.
- lesson.alt-rom-patch-location: used: the veneers sit in 0x386E-0x3937 only.

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (design), B1 (build: 20,000 frames identical), B2 (pace inputs, record, lessons promoted, SD save parked); B2 parked at the bulk look after 2 attempts (pace unmeasured, no hardware sprite to judge).
- 2026-12-22 B2 again on current main: Defaults 3 and 5 named not covered (no sprite is ever shown), the paint names, solid outdoor lines dark white 0xB6 (new .nex files).
- 2026-12-23 B2 counted check: FAILED (1 of 2) at the divergence check only: 138 of 241 passes called a hook side effect; in 137 the replay ends equal but for R (cause not proved; interrupts inside the long copy hook are the lead), in one also 0xDD78 differs (unexplained).
- 2026-12-23 the cause: the check, not the build. It took the copy hook's jump into the game's own copy for the hook's end; it counted the fetches of an interrupt inside a hook in R, which the hook gives back without them; and it left out the game's variables in the screen's memory. With all three followed: 241 passes, 206 differences, every one timing, 0xDD78 included (same .nex files).
- 2026-12-23 B2 PASS (the second counted check): 241 passes, every difference timing; pace 0.99 (simulator), 1.00 (JNext); look a, b, f, g, h pass, c-e do not apply (no sprites).
- 2026-12-23 back to B2: the build that passed tears when the view changes (seen on two emulators, not by any check). The copy and the swap timed to the beam, two more negative controls (9), beam_cases in the verify; a crash no longer shows the last view in the original's colours for 5 frames. 20,000 frames identical, 9 of 9 controls caught; pace 0.98 (simulator), 1.00 (emulator).
- 2026-12-23 B2 PASS (the first counted check of the rebuilt version): 241 passes compared, 204 differences, every one timing; 9 of 9 negative controls; pace 0.99 (simulator), 1.00 (emulator); look a, b, f, g, h pass.
