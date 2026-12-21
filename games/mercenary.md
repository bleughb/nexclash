# mercenary (48K, Mercenary: Escape from Targ, Novagen 1987: wireframe 3D flight and walking)

## Next session
Stage: B1 (hooks and a booting build) closes with this check; B2 is open. Inputs: mercenary.z80 sha256 b92e4408d791, mercenary.rzx sha256 c6b4314da6ef, 15287 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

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
- Plan: the game's code all runs as before (the ULA keeps the horizon and its own lines, the R reads and the timing). Hooks: (1) each quadrant entry: JP to a hook that, at 28 MHz, plots the same pixels (the same stepping, carries and stops) into the back Layer 2 buffer (256 x 192, clip window 24-231 x 16-127 over the 208 x 112 view, transparent 0xE3 elsewhere), notes the line, then does the displaced LD A,(nn) and goes on; (2) the copy 0xC455: the game's own copy at 28 MHz, the Layer 2 buffers swapped after it (NR 0x12), a pace window padding to the copy's original 55,491 T less the hooks' debt; (3) 0xCAD8: the noted lines of the back buffer drawn again in 0xE3 (the clear; a full clear if the note list overflowed); (4) the main loop's CALL 0xF72A: Layer 2 hidden while the lift moves (0xDD7A) or the effect count (0x40DF) runs, so the original shows. Every hook keeps R (patch.preserve-r) and the caller's speed.
- Colours (an NXC toggle, on by default, coordinator-relayed owner direction 2026-12-21): outdoors dotted lines grey 0x6D, solid lines white 0xFF; underground the room's PAPER (0x462D), so a dark room stays dark. The toggle's other build shows no Layer 2: the original look.
- Speed: an NXC toggle without the pace window (the copy and the hooks at 28 MHz); the default keeps the original pace (pace minimum 0.95).
- SD save: the default (docs/SDSAVE.md); the game's tape code at 0xDCB0 (save 0xDCB5, load 0xDCF0) is its own, not the ROM's: B1 decides hook or park with evidence.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xC73E LD A,R), patch.pace-limiter (hook.faster_than_original true: the copy 0xC455 runs at 28 MHz, 55,491 T original), patch.display-atomic-switch (hook.updates_visible_image true: the Layer 2 front / back swap after the copy 0xC455). Rejected: patch.xor-overlay-keep-ula (the lines AND and OR, no XOR: 0xBDA1 AND E), patch.scratch-redirect (the ULA view needs the same buffer for its horizon).
- Blitter evaluation: not used because the work is lines (one byte a pixel, no rectangle) and the clear redraws the noted lines; no DMA job, so no core gating is needed (docs/DDMA.md).
- Design asks: none
- See-through: no: lines only, no sprites
- Approved by standing answers of 2026-12-19 (sha256 2c9089dc49a157f6a6733b2b432f4d1a3cb0521113a9e20f52757c13df10fce4): 2026-12-19, the owner's own words: "your list is good" (accepting the list below as written, unchanged)

## Build (B1)
- Sites (docs/sites/mercenary.json, register true): the 8 quadrant entries (3-byte LD A,(end) -> JP veneer), the copy at its second instruction 0xC457 (LD HL,0xB3E6), the clear at its second instruction 0xCADA (LD (0xCC72),A), the main loop's CALL 0xF72A at 0xC4DE. One instruction a site: the first replay hit 0xC457 and 0xCADA from an interrupt that came between the two instructions of the 5-byte sites first tried, so each site is now one instruction and their first instruction runs as before.
- Code page 24 at slot 1 while a hook runs (veneers in the ROM's free 0x386E-0x3937, the same bytes in the page); Layer 2 buffers banks 16 and 19, mapped at slot 0 only while a line is plotted. Slot 0 is safe here: IM 2 with I = 0x98, the handler at 0xC5F5 in RAM, and the whole-recording scan names every reader of 0x0000-0x3FFF (below).
- R kept (the game reads R at 0xC73E): deltas measured by the verify (line 114, copy 75, clear 116, main 117).
- Pace: the copy hook's window pads the copy (55,109 T from 0xC457) to the original, less the debt the line, clear and main hooks ran up; window cases 1.000 x at 6.5 x and 8 x (target 3,843 sixteenths of a line, the hook's own 1,300 T outside the wait taken off). Over 20,000 frames the debt was repaid in full at the copies (0.0% added).
- First differential check: 20,000 frames IDENTICAL (40,832 lines, 1,751,125 line pixels against the original's own stepping, 3,217 clears, 3,189 layer checks); 76 unit cases (every site at 4 clocks, every quadrant from the view's corners and edges); 7 of 7 negative controls caught.
- Printer buffer kept (keep_printer_buffer): the game reads 30 bytes at 0x5B02 before writing them (its start code put them there).
- SD save: not built at B1 (the game's own tape code, not the ROM's; B2 decides).

## Lessons
- [none: the survey ran as designed; three checks timed out waiting (540 s each) while the second survey ran, no attempt counted] failed: none
- [none: the survey's own steps only] worked: none new

## Friction
- reuse: [none: the stage runner did every step]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a sna2skool range disassembly to read the start code, as docs/BRIEFING.md says]
- scratch: [none: one replay counter script (lines a pass, copy T), dropped after its numbers went into Observations]

## Technique use
- [none: no card used at A0]

## Lesson use
- [none: lessons are read at A1]

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
