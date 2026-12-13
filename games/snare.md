# snare (real 128K game, single-screen maze/collect, 16x16 figures from one record-driven plotter)

Techniques: `detect.tracked-unit`, `detect.gameplay-screen-readers`, `patch.attribute-shadow`

## Next session
Stage: 2 done (analysis and design, no build). The builder writes the hooks, the engine module and its verify from RESUME.md (kept untracked).
Inputs: game.z80, rec.rzx (80,219 frames, whole-recording survey out_full), docs/sites/snare.json (7 sites, matches the snapshot except the machine string).
Start with: register the engine, detector with T.check(snap) minus the machine entry, hook asm, then plain + sprite build and verify.
Open: type-7 bricks and the 128-slot limit (see Risks), the F8DB skull dissolve effect, altrom viability (ROM scan did not finish), the type 5 / 13 graphics (pointer 0, never drawn).

## 128K answer (measured, port probe over all 80,220 frames)
- Real 128K game, not a 48K game on a 128K snapshot. Two 7FFD writes only: 0x14 at frame 121 (PC 0xB3EF) and 0x10 at frame 724 (PC 0xB3F9), bank 4 at 0xC000 under DI around `CALL 0xEA60` in the title/menu code (0xB3EA-0xB3F9), ROM 1 stays selected, paging unlocked.
- AY music all through play (about 154.5K writes per register, first at frame 121), driven from the game loop (`CALL 0xEE50`, sfx 0xEC5C), not from the ISR. Game code at 0xC000+ is bank 0 in play.
- So the engine brings its own verify module (as cybernoid_ii_the_revenge). Not a blocker.

## Identity
- The snapshot's own text: `SNARE!` in the title screen text (0xF3BC, bank 0), `SAVE "snare!"` in the BASIC leftover, best-scores table (HOLBURN SOFTWARE), end screen "WELL DONE! YOU'VE BEATEN THE ALIEN SCUM BAGS ...". Agrees with the title Snare. No mismatch.

## Snapshot and start (0b)
- Machine "+2" in the file header, sitetable compares the machine string strictly (+2 vs 128K), so the detector uses T.check and drops its own machine entry; no shared change needed.
- IM 2, I 0xFE (vector 0xFEFF -> 0xFDFD -> JP 0xC4DD), DI at the snapshot, SP 0x658A, border 0. Compact tail at 0x6544 (dead stack, write-first 0x6544-0x6589) per the survey.

## Drawing model (read from code, probes over the whole recording)
- One figure plotter 0xCA06, one call site (0xC92E in the draw pass 0xC8B5). 0xC8B5 callers: 0xB747 (level build), 0xB79C (main loop), 0xB7C4 (death loop), 0xC3CB. Pass resets the cell map 0xAE24 then walks 16-byte records at 0x94C7 (0xFF ends); a record is drawn only when byte 0 is nonzero, then decremented.
- Record: +0 flag, +1 row, +2 col, +3 y step, +4 x step (steps are 2 px), +5 type, +6 frame, +7 anim. Position x = col*8 + 2*xstep, y = row*8 + 2*ystep. Graphic: pointer table 0xB078 (4 words per type, index type*8 + frame*2), graphic = pointer + 33*anim = attribute byte + 16 rows x 2 bytes.
- Frame 0/1: masked, sub-cell shifted path (0xCB32 / 0xCC7E, 3-byte strips); frame 2/3: opaque 16x16 copy path. Direct to the screen, no back buffer, no scrolling, play area x16-239, y16-175.
- Erase: no erase routine. Figures overwrite their own old pixels through blank margins; a figure is removed by drawing a blank graphic (type 3 explosion anim 7, 1364 blank draws, the only blank source measured) or by a level rebuild or screen clear. Killing a record sets its type to 3 (0xBF17).
- Depth: draw order is record index order (higher index on top); two figures of the same cell are rare (overlap pairs measured in the recording, mostly (8,8) at identical position).
- Pacing: software wait 0xB846 on ISR counter 0xB06B >= 2 (about 25 Hz). No floating-bus wait. HALTs only in the title loop, fades and the death flash.
- Draw pass load: 1 to 28 plotter calls per frame (median 4, 28 at level build). Original plotter cost about 1664 T median, 10602 T max.
- Max record index seen 151, max simultaneously live figures 142 (probe E, includes 65 to 86 type-7 bricks per level).

## Screen and attribute readers (measured, whole recording)
- Readers of the 0x4000-0x5AFF area by PC: 0xCC83 / 0xCC8C (the plotter's own edge read, disappears with the hook); 0xF6E7 / 0xF751 (screen fade out / in, attribute and pixel); 0xF985 (3584 reads), 0xFAF2, 0xFB0A, 0xFC21, 0xFC39, 0xFC85 (the skull dissolve effect 0xF8DB: 14 events, type 4 records, reads a 16x16 screen image at the old cell, 80K reads each in the effect rows); the ISR flash at 0xC548.
- None feeds game logic: collisions and occupancy use the cell map 0xAE24 and the records. Attribute shadow is NOT needed for logic. The F8DB dissolve reads figure pixels: with sprites the ULA cell is blank, so the effect would show nothing; cosmetic, 14 events, the sprite stays correct (builder option in RESUME.md).
- Type 9 handler 0xC1B0 cycles four attribute cells per pass (the colour-cycling balls); with sprites one colour per type.

## How the design removes the visible clash
Figures are hardware sprites (16x16, own palette index per type), so they no longer write ULA pixels or the attribute cells that gave the colour clash; the ULA keeps scenery, HUD, text and the black-paper cells. The plotter 0xCA06 is replaced by a hook that writes the sprite slot (pattern, x, y, palette) instead of the screen.

## Design
- Hook plotter.entry (0xCA06) as a full replacement ending in RET (slot from record address, stack holds it).
- Hook local.loop.begin (0xB6D4) to clear and enable sprites; local.loop.exit (0xB88C) to clear them (fades run ULA only).
- Static type-7 bricks (cell aligned, own attribute, never redrawn) stay on the ULA when the 128-slot budget is exceeded; the builder measures this first.
- No DDMA needed. Pattern upload by OTIR on cache miss (about 70 distinct patterns).

## Type classification and sprite budget (measured over the whole recording, 80,220 frames, build step 1)
- Per record instance (one level run): moved = x/y changed between draws, animated = graphic changed. Types that move: 0 (129 of 136 records), 2 (99 of 517), 4 (42 of 42). Types that animate in place and never move: 3 explosion (887 of 1374), 8 (255 of 256), 12 gems (188 of 242). Static once drawn (never moved, never changed graphic): 1, 6, 7 bricks, 9, 10, 11. Every record that dies turns into type 3 at the same position (0, 1, 2, 6, 7, 8, 10, 11, 12 to 3); no other type change was seen. Types are guessed from shapes.
- Peak live sprite-drawn records (a record is live from its first non-blank draw until its blank draw or loop exit): moving types {0,2,4} 88 (type 2 77, type 0 10, type 4 1); plus 3 and 12: 88; plus type 8 (all six types): 133 at frame 41401, of which type 8 is 130 (one level, frames 41300-41900, 24 of these records have index 128 to 151). Hardware: 128 sprites, 105 unscaled 16x16 per scan line (docs/LEARNINGS.md, N-Go 3.03.00); per scan line peak 17 in every set.
- So moving-or-animating types together exceed 128 by 5 in one level; the type 8 swarm (stationary, animated, killable) is the cause. Open decision for the owner: (A) type 8 on the ULA as animated scenery, (B) type 8 sprites for records with index below 128 and the original ULA plot for index 128 to 151 (up to 24 figures with clash in that level), (C) other.
- No window is drawn over the play area inside the level loop: the text blitter is called only for the HUD rows 0 and 23 there; menus, passwords and fades are outside 0xB6D4..0xB88C where sprites are off.

## Not covered
- Anything beyond the recording (other levels, record types never drawn: 5 and 13 point into the ROM), the password-entry menu (text only), the death animation if not reached, 48K-ROM behaviour outside the recording.

## Lessons
- [local: probe length in this game] A 1500-frame probe saw three attribute readers; the whole recording found a fourth cluster (the skull dissolve effect at 0xF8DB). Readers of the screen need the full run, in background jobs.
- [local: record flag in this game] The record flag is a redraw counter (drawn when nonzero, decremented after the draw), so a record not redrawn is not dead; a figure ends by turning into the type-3 explosion whose last animation frame is blank.
- [local: machine string in this game] The snapshot says +2 and the table says 128K; the detector compares by hand and drops the machine entry.

## Friction
- reuse: [none: survey and cards reused as written]
- retries: [none: no attempts lost]
- environment: [none: a script named like a stdlib module shadowed it once, renamed]
- hand-rolled: [none: ad hoc probes only in the scratch folder]
- scratch: [none: scratch kept outside the repository]

## Technique use
- detect.tracked-unit: helped: one plotter with a record table gave the figure source of position, type and graphic
- detect.gameplay-screen-readers: helped: the full-run reader census found no logic reader
- patch.attribute-shadow: no help: not needed because no logic reads attributes

## Lesson use
- [none: lesson list not consulted beyond the cards]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-13 stage 2 (analysis and design, no build): about 2.5 h, about 120 tool calls.
- 2026-12-13 stage 2 (analysis and design: 128K answer, drawing model, hook sites, no build): usage not found (no Claude Code transcript for this folder: --usage TEXT).
