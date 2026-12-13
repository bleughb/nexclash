# snare (real 128K game, single-screen maze/collect, 16x16 figures from one record-driven plotter)

Techniques: `patch.pixel-ownership`, `optimise.pattern-cache`

## Next session
Stage: 3 build (the finisher closes the notes). Built: asm/snare_hooks.asm, nexclash/snare.py, detector and registry row, profile, record (order 418). The PR stays DRAFT until the owner tests on hardware.
Start with: python selftest.py --game snare --verify (30 min), then the hardware round: the swarm level (frames 41300-41900 of the recording), the skull dissolve, colours of the three sprite types.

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
- Sprites: the three types that move (0, 2, 4), slot = record index (all below 128). Palette index per type: 1 type 0 (bright green), 2 type 2 (bright red), 3 type 4 (bright white); types are guessed from shapes. Paper is transparent.
- Screen types (the game's own plotter, bit for bit): 1, 3 explosions, 6, 7 bricks, 8, 9, 10, 11, 12 gems; also a mover-type record with index 128 or more (none seen as a mover).
- Type 8 test (frames 41300-41900 and the whole run): all 22,719 type-8 draws are cell aligned (x and y steps 0) and the only overlaps (1,893) are type-8 records at identical positions with the same ink, none with another figure's or scenery's pixels: option A, type 8 stays on the screen. So the 133-peak vs 128 problem is gone: the sprite peak is 88 (type 2 77, type 0 10, type 4 1), 17 per line against 105.
- A shown sprite is hidden when its record is next drawn on the screen (a death turns into the type 3 explosion). A record last drawn on the screen that becomes a sprite first has its footprint blanked by the game's plotter (blank graphic): not seen in the recording except after the dissolve.
- Skull dissolve (0xF8DB, called once per skull death, 11 times by frame 45379): the effect reads its picture from the screen, so the hook draws the skull on the screen at the source position with the game's plotter and hides its sprite; the particles then appear as in the original. Checked: the screen bytes written equal the game's plotter on the hook's own screen at every dissolve.
- Hook areas (survey: untouched over the whole recording): code at 0x6168 (744 bytes), data at 0x6768 (404 bytes), start-up tail at 0x653B.
- Hook entries: plotter entry replaced by JP (the original first instruction replayed on the screen path), loop begin and loop end by JP with the replaced bytes replayed from the snapshot, the dissolve entry by JP. R is not compared (documented exception); the plotter's own scratch words at 0xCC8F and 0xCC9B are private.

## Type classification and sprite budget (measured over the whole recording, 80,220 frames, build step 1)
- Per record instance (one level run): moved = x/y changed between draws, animated = graphic changed. Types that move: 0 (129 of 136 records), 2 (99 of 517), 4 (42 of 42). Types that animate in place and never move: 3 explosion (887 of 1374), 8 (255 of 256), 12 gems (188 of 242). Static once drawn (never moved, never changed graphic): 1, 6, 7 bricks, 9, 10, 11. Every record that dies turns into type 3 at the same position (0, 1, 2, 6, 7, 8, 10, 11, 12 to 3); no other type change was seen. Types are guessed from shapes.
- Peak live sprite-drawn records (a record is live from its first non-blank draw until its blank draw or loop exit): moving types {0,2,4} 88 (type 2 77, type 0 10, type 4 1); plus 3 and 12: 88; plus type 8 (all six types): 133 at frame 41401, of which type 8 is 130 (one level, frames 41300-41900, 24 of these records have index 128 to 151). Hardware: 128 sprites, 105 unscaled 16x16 per scan line (docs/LEARNINGS.md, N-Go 3.03.00); per scan line peak 17 in every set.
- So moving-or-animating types together exceed 128 by 5 in one level; the type 8 swarm (stationary, animated, killable) is the cause. Decided by the coordinator after the type 8 test below: (A) type 8 on the ULA as animated scenery, (B) type 8 sprites for records with index below 128 and the original ULA plot for index 128 to 151 (up to 24 figures with clash in that level), (C) other.
- No window is drawn over the play area inside the level loop: the text blitter is called only for the HUD rows 0 and 23 there; menus, passwords and fades are outside 0xB6D4..0xB88C where sprites are off.

## Not covered
- Anything beyond the recording (other levels, record types never drawn: 5 and 13 point into the ROM), the password menu (text only), the screen type 8 swarm on hardware (a figure and a sprite never overlap in the recording, so the draw order between the two layers there is unchecked), a mover with record index 128 or more (drawn by the game on the screen).
- The verification compares windows of 400 frames from each level start every 4000 frames plus every dissolve; the rest of the recording runs through the original only. The hook's own memory carries from event to event inside a window.
- Colours: types are guessed from shapes; the attribute cells the original painted under figures stay as the scenery left them (126,000 cells counted in 3000 frames of one window).

## Design changes
- Type 8 (22,719 draws) moved from the analyst's sprite set to the screen: the analyst put all six moving or animating types on sprites; the measured peak 133 live against 128 slots (frame 41401) and the cell-aligned, no-shared-cell result showed it unnecessary (warning sign: record indices up to 151 against 128 slots).
- Hook area moved from the analyst's 0x6168-0x6543 (zero by the notes) to 0x5D71 / 0x61DA, then back to 0x6168 / 0x6768 once the read probe showed the game reads the zero run 0x5D71-0x6167 (849 addresses in 20,000 frames) and the survey's untouched list was the safe set. Warning sign: a "zero in the snapshot" run was chosen without an access scan.
- Start-up tail moved from 0x6544 to 0x653B (79 bytes, not 70, over live stack bytes at the initial SP).
- Skull dissolve: the figure is drawn on the screen with the game's plotter at the dissolve and its sprite hidden (coordinator's choice over hiding it).

## Open
- Keep a record-classification probe (static / animating / moving, peak live, cell alignment) in tools/probes when a second game with one record-driven plotter is converted; it needs a reference game for its smoke test.
- Hardware: the draw order between the screen type 8 swarm and sprites (no overlap in the recording), and the three sprite colours.

## Lessons
- [kb lesson.classify-plotter-records-against-sprite-limit] [kb lesson.sprite-vs-pattern-limit: 133 live figures against 128 slots became 88 movers] worked: classifying every plotter record instance of the whole recording as static, animating in place or moving (probe: hook the plotter's entry, key by level epoch and record index, compare x/y and graphic with the last draw) turned "133 live figures against 128 slots" into 88 for the movers; type 8 (130 live, one level) is cell aligned with no shared cell, so it stays on the screen. A static or in-place animated figure on the screen cannot clash with anything that does not share its cell.
- [kb lesson.classify-plotter-records-against-sprite-limit] failed: it put all six moving or animating types on sprites; the measured peak (133 at frame 41401, 24 records with index 128-151) exceeded the slots, and the first handback stopped on the brief's rule. Signal that would have warned earlier: record indices reach 151 while sprite slots are 128.
- [kb lesson.prove-free-memory-by-access-scan: a 1,015-byte zero run was game variables] failed: a zero run in the snapshot is not free: 0x5D71-0x6167 is 1,015 zero bytes and the game reads 849 distinct addresses in it within 20,000 frames (variables written at level start, e.g. a store at 0xB6DE to 0x5F32). Only the survey's "untouched" runs (0x6168-0x6543, 0x6768-0x6977) were safe; the analyst's note that they are zero was wrong too (91 nonzero leftover bytes at 0x6176), so the hook area is not required to be zero.
- [kb lesson.prove-free-memory-by-access-scan: the survey's 70-byte tail was 79 and hit the stack] failed: the survey's tail at 0x6544 is 79 bytes in the build, not 70, so it overwrote 7 live stack bytes at the initial SP; the boot check showed it only once its compare stopped excluding the tail. Moved to 0x653B (end at SP). Signal: a tail address from the survey must be checked against the built tail's length and the snapshot's SP.
- [kb lesson.window-differential-carried-hook-state] worked: a full-recording differential is too slow for a hook that runs on every plot (about 2.5 million events), so the verify runs windows of 400 frames from each level start every 4,000 frames plus every dissolve. The hook's own memory (its state table, sprite attributes, the screen as the sprites leave it) carries from event to event inside a window; each event compares the original and the hook from the same state. Limit: state a window starts without (sprites shown earlier) is rebuilt as "none".
- [kb lesson.window-differential-carried-hook-state] failed: the first windows were fixed at frame % 4000 and never reached a plot (the first level starts at frame 901): "plots 0" in a 4,500-frame run; windows count from the loop start now. Signal: a verify line reading 0 events must fail, not pass.
- [kb lesson.hook-verify-harness-128k-pitfalls] failed: (1) the hook's memory image lacked its own code, so the hook run started in nothing; (2) a hook that clobbers DE at the level start differed only in registers D/E; (3) SkoolKit's 128K paged memory cannot be sliced (a TypeError in the replay's frame hook); (4) a Python text-mode write turned an LF file into CRLF (engines.py, a 417-line diff), and the opposite for the CRLF sites table; (5) the register vector has SP in one slot (12), IY in 10-11, I at 14 and R at 15, no separate SP bytes.
- [kb lesson.hook-verify-harness-128k-pitfalls] failed: the unit-case corner (column 31, row 23, steps 3) makes the game's own plotter write attribute bytes past 0x5AFF into 0x5B00, which the hook rightly does not; cases keep to the play area. A mover type was also found at record index 128 or more (drawn on the screen by design), which crashed the sprite model until the check allowed it.
- [local: this plotter's two private scratch words at 0xCC8F and 0xCC9B] worked: the plotter keeps two private scratch words (0xCC8F, 0xCC9B), rewritten at the start of every plot and referenced only inside it; a hook that skips the original body leaves them stale, so the memory compare excludes them (static search of the whole 64K for other references found none).
- [local: the skull dissolve effect (0xF8DB) of this game only] worked: the effect copies its picture from the screen, so the hook draws the figure there at the source position with the game's own plotter and hides the sprite; the coordinator rejected "hide it" as a first choice. The check computes the expected bytes by running the plotter on the hook's own screen: the field derivation (y:x of DE into row, column and steps) is checked against the assembler's, not copied.
- [local: R read at two places in this game's code] process: the game reads R at two places (a border effect and AND 7 as random); R is not compared (documented exception, accepted by the coordinator).
- [local: attribute cells under figures in this game's maze] process: the original paints attribute cells under a moving figure and leaves old cells behind; with sprites the cells keep the scenery colours, so the screen check counts the cells outside the sprite boxes (126,000 in 3,000 frames) and compares pixels strictly.
- [deferred Open: reconsider when a second game with one record-driven plotter is converted] process: the classification probes (scratch probeJ classification, probeP peaks, probeQ cell alignment) are not kept in tools/probes: the repo rule needs a registered smoke test on a reference game, and no reference game here has such a plotter and record list; the method is in the lesson above.
- [local: probe length in this game] process: A 1500-frame probe saw three attribute readers; the whole recording found a fourth cluster (the skull dissolve effect at 0xF8DB). Readers of the screen need the full run, in background jobs.
- [local: record flag in this game] process: The record flag is a redraw counter (drawn when nonzero, decremented after the draw), so a record not redrawn is not dead; a figure ends by turning into the type-3 explosion whose last animation frame is blank.
- [local: machine string in this game] process: The snapshot says +2 and the table says 128K; the detector compares by hand and drops the machine entry.

## Friction
- reuse: [kb lesson.window-differential-carried-hook-state: the windowed differential with carried hook memory is reusable by any per-plot hook; written here from renegade128's shape]
- retries: [kb lesson.hook-verify-harness-128k-pitfalls: five harness faults and a wrong free-memory choice cost five verify attempts and two probe runs of 20 minutes each]
- environment: [kb lesson.hook-verify-harness-128k-pitfalls: Python text-mode writes changed line endings of engines.py and the sites table; background jobs moved by the 180 s tool limit]
- hand-rolled: [none: the record, profile and boot check all use the shared commands]
- scratch: [deferred Open: reconsider when a second game with one record-driven plotter is converted] the record-classification scripts stay in the scratch folder (see Open)

## Technique use
- detect.tracked-unit: helped: one plotter with a record table gave the figure source of position, type and graphic
- detect.gameplay-screen-readers: helped: the full-run reader census found no logic reader
- patch.attribute-shadow: no help: not needed because no logic reads attributes
- patch.pixel-ownership: helped: the sprite owns a record until its next screen draw; the hook hides the sprite when a death turns the record into the type 3 explosion
- optimise.pattern-cache: helped: about 70 distinct graphics fit the 128 pattern slots, so uploads happen once per graphic

## Lesson use
- [none: lesson list not consulted beyond the cards]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 16 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-13 stage 2 (analysis and design, no build): about 2.5 h, about 120 tool calls.
- 2026-12-13 stage 2 (analysis and design: 128K answer, drawing model, hook sites, no build): usage not found (no Claude Code transcript for this folder: --usage TEXT).
