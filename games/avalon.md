# avalon (48K, Legend of Avalon, Hewson 1984 3D adventure)

Techniques: `patch.pixel-ownership`, `patch.restore-speed`, `patch.pace-limiter`

## Next session
Stage: engine built again with ready-made pictures (2026-12-28); the counted check is next. Inputs: avalon.z80 md5 3996f676 (snapshot), avalon.rzx md5 56fb69e9 (256631 frames, person's play; A0 analysed the first 15355, the A1 census all of them), source file md5 0f7b546e. Start with: B1 findings below the Patch plan (none yet); the census numbers are in the Patch plan's Roles line.

## Snapshot and start (0b)
48K, PC 0x80BB (RAM), IM 1, DI, SP 0xFF50, border 0, RAMTOP 0xFF57; plain .nex boot: tail at 0x5B00, simulated boot OK.

## Suitability and coverage (stage 0)
Moving figures likely (pixels redrawn in 92% of 307 s). GATE: CHECK, 3 CALL sites to screen writers never reached (report, not a stop).
- Open call 54510 -> 56216 (0xD4EE -> 0xDB98): none in the first 15355 frames. figure plotter (A1: not a copier). Disposition: entry: the call runs into the hook at the 0xDB98 entry with the same arguments (0xD4EE CALL 0xDB98; hook: 0xDB98 JP e_db, then the displaced LD E,(HL) / INC HL / LD D,(HL) and JP 0xDB9B); its caller class is 0 (the effect), so no sprite is made and the original draw runs alone. Reached later in the whole recording (frames 55201-237221, 5836 calls): an OR draw of 0xAA23/0xA9EC at the hero's place erased again at once by 0xD4F9 (an effect, stays as the original)
- Open call 54521 -> 56216 (0xD4F9 -> 0xDB98): none in the first 15355 frames. figure plotter (A1: not a copier). Disposition: entry: as 0xD4EE (0xD4F9 CALL 0xDB98 into the same entry hook, caller class 0, the original erase runs alone): the erase half of the 0xD4EE effect pair (same frames), stays as the original
- Open call 59347 -> 58080 (0xE7D3 -> 0xE2E0): none. plotter guess, 55624 pixel / 0 attribute bytes. Disposition: fallback: 0xE2E0 is the character printer (0xE30E LD (HL),A writes one 8-pixel row of a glyph per byte, 0xE7D3 prints the status-panel text); text is no figure, so it is not hooked and the original look is drawn by the game's own code, unchanged (no NOP, no redirect)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xDB98 writes 91% of pixel bytes (78 bytes/call); 0xE25B writes 175616 pixel bytes; 0xE641 calls 0xDB98; no attribute writes by these. Interrupts never accepted in 15355 frames (runs DI). Clash CLEAR-ish: 9.5% of frames repaint a cell over another ink. Engine unknown (stage 1, new engine).
- observed (A1, read and the whole recording): 0xDB98 is not a copier: it draws one graphic of 1-7 parts (part = x offset, y step, rows of one byte each, shifted into two) at (0xEAD3 x word, 0xEAD2 y) straight onto the screen, OR when 0xEACF = 1 (0xDC4D OR (HL)), AND NOT otherwise (0xDC42 CPL, 0xDC43 AND (HL)): the erase also clears scenery pixels under it. It clips to the play area (y < 128) and sets 0xEAD5 when anything showed. 0xDDA1 is a second, byte-aligned plotter for moving room things (overwrite 0xDE1E, erase to 0 at 0xDE02). The play view scrolls with the hero: he stays at x 116, and every room object is redrawn each game pass at the camera's shift.
- inferred: the figures are composed on the screen itself (no back buffer); the room objects 0xD315 redraws every pass are mostly scenery seen through a moving camera, not figures.
- B1 (hooks, build): settled. Figures: every caller of 0xDB98 except the scenery room objects and the effect pair; 0xE4A5 / 0xE4DC erase and redraw Maroc rising 4 px a step with frames from the table at 0xEB6A (disassembly 0xE48A-0xE4E0), so they are figure calls; 0xDA82 draws the end object at 112,64 then JP 0xC0A3, a figure only when its graphic is in the list. 0xDDA1 graphics: the whole-recording census again with the camera taken from 0xDB98 objects only and a sub-byte allowance (|shift - camera| <= 7, same y) for 0xDDA1 things: 119 graphics move by themselves more often than with the camera (the profile's figure list), 0x8053 (40113 camera, 17104 own) and 89 others are scenery. Attribute read-back: the build leaves every attribute write as the original (the ULA is byte for byte the game's), so nothing the game reads back changes. Budget: 8 figures of up to 64 x 64 (16 sprites, 16 4-bit patterns each, 128 in all); the census has up to 13 own movers in a pass (0-6 in 89% of passes), more are counted (`figures beyond the sprite set`) and stay on the ULA. Depth: draw order inside a pass, a figure drawn again at its place comes to the front. Pace: see the Verify lines of the build log (pace_lines); a figure that moves rebuilds its patterns (no pattern cache yet, B2).
- unknown (A1, settled at B1 above): what the 4 plotter CALL sites the whole recording never ran draw (0xDA82, 0xE4A5, 0xE4DC; 0xDB98 via 0xE641 runs through 0xD4EE); whether gameplay reads figure pixels or figure colour cells back; no frame sync (hook time changes speed).

## Patch plan (STANDARD 4-5)
- Routine 0xDB98: figure plotter. Evidence: 0xDC4E LD (HL),A
- Routine 0xDDA1: figure plotter. Evidence: 0xDE1E LD (HL),A
- Routine 0xE220: attribute writer. Evidence: 0xE252 LD (HL),A
- Routine 0xE3FD: attribute writer. Evidence: 0xE45B LD (HL),A
- Routine 0xE2E0: character printer. Evidence: 0xE30E LD (HL),A
- Routine 0xE25B: rectangle filler. Evidence: 0xE269 LD (HL),0
- Routine 0xDD24: other. Evidence: 0xDD36 LD (DE),A
- Roles (census of every 0xDB98 and 0xDDA1 call over the whole recording, 256631 frames, 47271 game passes; lesson.every-path-to-the-plotter): 0xDB98 has 15 CALL sites (A0 counted 13), 12 reached, 1018842 calls, at most 33 a frame. 0xD476 draws the hero, Maroc (8 graphics 0x9950-0x9C64, 47271 calls, x always 116), 0xD45E erases him (16932); 0xD4BA draws his shadow 0xAD88 at y 95 under him (47271, OR only: the room redraw wipes it); 0xD315 draws the room objects of the list at 0xEABC (591438; 0xD28F erases them, 285507); 0xE9DA / 0xE9C0 / 0xEA18 draw and erase one more thing through 0xEC94 (4 graphics 0xA0DC, 0xA0F0, 0xA105, 0xA128; 9211 calls from frame 8142); 0xC054 / 0xC070 draw and erase Maroc 0x9950 on the title (72 each); 0xD4EE / 0xD4F9 are the effect pair (Open call lines). 0xDDA1 (callers 0xD5B0 draw, 0xD58B erase; 99889 draws) draws the byte-aligned room things through 0xEABE. Not reached in the whole recording: 0xDA82 (one object at 112,64, then JP 0xC0A3), 0xE4A5 / 0xE4DC (erase and redraw through 0xEACD around a border flash at 0xE493). Classification (lesson.count-moving-figures-not-plotter-records): per game pass the common shift of the room objects is the camera; an object drawn at another shift moved in the room. 120 graphics move by themselves (creatures and moving things: room records of type 03, 05, 08, 0E and the 0xDDA1 things), 89 move only with the camera (scenery: doors, pillars, walls, record types 01, 02, 07; e.g. 0x9F44 72512 draws, 4 off the camera). At most 13 own movers in one pass (0 in 14701 passes, 1-6 in 27547). 0xDDA1 positions are byte-aligned, so some of its camera moves count as own: B1 settles each 0xDDA1 graphic from its record (0xEABE) with a sub-byte camera allowance. 0xE220 paints Maroc's colour block (3 x 7 cells: room colour 0xEAA9 OR 0xEAA7); 0xE3FD paints a room object's cells from the pattern at 0xEBD6 / 0xEBE6 with 0xEAA8 (the object's ink, BRIGHT, on the room's paper) when drawn and 0xEAA9 when erased. 0xDD24 draws carried-object icons into the status panel (DE = 0x5092 etc.), 0xE2E0 the panel text.
- Chosen: overlay with ready-made pictures: one hook at 0xDB98; the game's own stores keep running, so the ULA screen stays the original's; every picture (each graphic and its turned form) is made at build time with line, inside and outline as palette entries, 12 pages in the .nex; an upload happens only when an entry does not hold the picture. Rejected: drawing, widening and filling the figure at run time (the first build: about 26,000 T a new figure, 0.91 of the original on an emulator).
- Blitter evaluation: CPU: an upload is 2 to 14 patterns of 128 bytes by unrolled OUTI, only for a picture the entry does not hold; no DMA job (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark)
- Defaults for this game: 1 sprites: Maroc, the summoned thing, the demon and every graphic a room object draws in a colour of its own (creatures and things to take); 2 scenery stays on the ULA: room objects without a colour, the furniture of 0xDDA1 (it moves with the camera only), the hero's shadow (a dither on the floor, in the room's ink), panel, text; 3 depth: Maroc in front, the rest in the order of the room's list; 4 colours fixed; 5 the play-area clear takes every figure out
- Default 1: met: 0xDB98 from the callers above; a graphic without a record in the table is scenery; at most 8 figures and 32 patterns' worth of tiles at once in the whole recording (8 places of 16 patterns)
- Default 2: met: every screen byte is as the original writes it; two colour writes differ: 0xE24C (Maroc's 3 x 6 cells) and 0xE458 (a figure's cells) write the room's colour, so the scenery round a figure keeps its colour. Nothing in the game reads those cells back but the recolour at 0xE610, which swaps two inks in place.
- Default 3: met: an erase is held until the next plotter call; a draw then takes over the entry and its place in the order, so nothing else is repainted; new figures go in behind Maroc
- Default 4: met: Maroc bright white (his ink in all 47,271 passes); a room figure the ink of its object record (0xEAA8, the cycling ones cycle), never read from the screen; one without a colour takes the room's ink (0xEAA9); summoned thing bright cyan, demon bright red (no colour of their own; not a paper of any room: papers are black, blue and red, the demon's outline is black)
- Default 5: met: the play-area clear 0xE25B (hide_sprites: each room change, the title and the end screens) takes every figure out and hides its sprites; the game's messages print to the status panel (0xE2E0 from 0xE7D3), outside the play area the sprites are clipped to, so no window covers a sprite; Avalon has no pause window in the recording.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: the 0xD4EE / 0xD4F9 pair (an OR draw erased again at once at Maroc's place) and the border flash at 0xE493 stay as the original (standing answer item a).
- Figure outline: black, 1 pixel up, down, left and right, round every figure (on by default, NXC option `No figure outlines`: the same patterns with the outline dots clear). Every picture keeps the 1-pixel margin. Entries 4-15 of each palette are free for painting.
- See-through: open gaps show the scenery; gaps the drawing encloses are solid (black); front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Speed: DI game with no frame sync, so hook time is game time. The hooks run at 28 MHz; their estimated time (memory waits counted) is a debt, paid by running the plotter's own body at 28 MHz while it is above 0. R and the stack are the original's at every return.
- Figure plotters: 0xDB98-0xDC88, 0xDC89-0xDD23
- Pace start: 79-83:1; 85-89:1; 119-125:ENTER; 183-187:ENTER; 1181-1199:K:FIRE
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0xD476
- Risk (A1): sprite and pattern budget: up to 13 own movers in a pass, graphics up to 5 parts (40 pixels) wide; B1 measures the worst pass (sprite.working_set_fits, optimise.pattern-cache). The AND NOT erase also clears scenery pixels under a figure in the original; the ULA keeps that (as the original), so the look matches the original's scenery holes until the room redraw.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: stage 0 only ran the survey, no approach failed] failed: none
- [deferred Open: reconsider when another game meets lesson savebin-after-overlapping-org] failed (B1): the page code SAVEBIN at the end of the source saved the setup's bytes over 0xD000-0xD06F; moved each SAVEBIN under its block.
- [none: nothing new beyond the toolkit's own survey] worked: none
- [kb lesson.pace-debt-fast-body] worked (B2): with no frame sync the hook time is game time; counting each hook's estimated time as a debt and running the game's own plotter body at 28 MHz while the debt is above 0 (a per-call, per-part, per-row fit of the body) took the simulator pace from 0.849 to 1.002 with no pattern cache.
- [kb lesson.hook-routine-at-28mhz-in-one-window: the return kept in never-run site bytes] failed then worked (B2): a fast body entered with its exit address PUSHed left SP 2 lower at the body's entry and the divergence check stopped it; swapping the caller's return for the exit (the real return in the clear site's never-run NOPs) kept the stack the original's.
- [deferred Open: reconsider when another game keeps R through a fast body] worked (B2, owner "yes, unpark avalon and keep R"): save reads R into the speed slot (29 M1s after the site), rest writes it back 15 M1s before the game code the tail jumps to, and the fast body's exit rewrites R 3 M1s before the caller's return; the verify now compares R (CMP_R) and 2 negatives (R not set, the exit leaves R) are caught.
- [kb lesson.cache-sizing-reuse: a hit-rate probe before building one] failed (B2): a probe over 20000 frames found 2770 distinct (graphic, shift, papers) keys for 6179 new figures; an LRU of 128 hit only 40%, so the cache alone could not reach the pace target and was set aside for the debt.
- [kb lesson.every-path-to-the-plotter] worked (A1): the whole-recording census of every plotter call (15 sites, 1018842 calls) found the 0xEC94 figure, the effect pair A0 had as unreached, and that most plotter records are scenery seen through a scrolling camera

- [local: Avalon's pictures ready made instead of drawn at run time] worked: a picture depends on its graphic alone once its colour is fixed, so 213 pictures fit 12 pages; the hook only looks up and uploads
- [local: a table walk whose "more" flag was tested the wrong way round] failed then worked: every graphic behind the first of its low byte was scenery; the comparison with the model showed no sprite at all
- [local: an erase held until the next plotter call] worked: the game erases and draws a figure in two calls, so the draw takes the erased one's sprites over and no other figure is repainted

## Friction
- reuse: [none: new engine]
- retries: [none: no attempt lost]
- environment: [none: survey and aim re-ran once after a long first discover pass]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts at A1]; B1: two probes in the run folder (a camera census with a sub-byte allowance for the byte-aligned plotter, a one-call hook trace)

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.bound-check-partial-plots-and-hook-site-writes: used (B1): whole-recording write scan over the hook spans 0xDB98-0xE25F
- lesson.hook-overwrites-neighbouring-entry: used (B1): no CALL/JP/JR target inside 0xDB99-0xDB9A, 0xDDA2-0xDDA5, 0xE25C-0xE25F
- lesson.every-path-to-the-plotter: used: census of every 0xDB98 / 0xDDA1 call over the whole recording before the design
- lesson.count-moving-figures-not-plotter-records: used: own movers against the camera shift split figures from scenery
- lesson.figure-colour-cells-read-back-as-map: used: B1 checks cell readers before taking the figure-cell painting out

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (bulk, standing answers): checkout moved to current main, whole-recording plotter census, design to the solid-figure defaults.
- 2026-12-22 B2: look item c fixed by the hole table (gaps inside figures filled as outline); look item d by the shadow drawn with no outline and kept last in the order (the hero is drawn again after it each pass, and his outline covered the dither the original ORs him over).
- 2026-12-22 B2 unparked (owner: "yes, unpark avalon and keep R"): every hook keeps R, the fast body's exit by return swap (stack as the original's); divergence PASS (1 timing-only difference, byte 0xEAA1 with the build 2 frames ahead).
- 2026-12-21 B2 (bulk, parked after 2 attempts: attempt 1 the record not remade after the hook change, attempt 2 the divergence check: R differs at every plot return, SP 2 lower at the fast body's entry): pace debt with fast plotter bodies, push row clear, BSRL render, ctab order, papers of the box only; engine time at the NR 7 speed of each instruction.
- 2026-12-21 B1 (bulk): sites table, alt ROM hooks at the two plotters and the play-area clear, state page 25, engine avalon.py, plain + sprite + no-outline builds with boot checks.
- 2026-12-28 engine rebuilt: ready-made pictures, fixed colours, 4-neighbour outline, one hook less (0xDDA1), the figures' colour cells left in the room's colour.
