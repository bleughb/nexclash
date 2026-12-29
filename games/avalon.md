# avalon (48K, Legend of Avalon, Hewson 1984 3D adventure)

Techniques: `patch.pixel-ownership`, `patch.restore-speed`, `patch.pace-limiter`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. A1, B1 and B2 passed; whole recording verified; pictures looked at on JNext and OverSpec.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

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
- B1 (hooks, build; as built 2026-12-28): one hook at 0xDB98 and one at the play-area clear; the game's own stores keep running, so the ULA screen stays the original's apart from the two colour writes (Default 2). A graphic with a picture in the table and a figure caller (Maroc, title, rising Maroc; room objects, summoned thing, end object) becomes a sprite; anything else is scenery. 213 pictures, made at build time, 12 Next pages from page 32; 8 places of 16 patterns (the whole recording: at most 8 figures and 32 patterns at once); a figure beyond that fails the verify. The attribute cells read back by the game: only the recolour at 0xE610, which swaps two inks in place.
- unknown (A1, settled at B1 above): what the 4 plotter CALL sites the whole recording never ran draw (0xDA82, 0xE4A5, 0xE4DC; 0xDB98 via 0xE641 runs through 0xD4EE); whether gameplay reads figure pixels or figure colour cells back; no frame sync (hook time changes speed).

## Patch plan (STANDARD 4-5)
- Routine 0xDB98: figure plotter. Evidence: 0xDC4E LD (HL),A
- Routine 0xDDA1: figure plotter. Evidence: 0xDE1E LD (HL),A
- Routine 0xE220: attribute writer. Evidence: 0xE252 LD (HL),A
- Routine 0xE3FD: attribute writer. Evidence: 0xE45B LD (HL),A
- Routine 0xE2E0: character printer. Evidence: 0xE30E LD (HL),A
- Routine 0xE25B: rectangle filler. Evidence: 0xE269 LD (HL),0
- Routine 0xDD24: other. Evidence: 0xDD36 LD (DE),A
- Roles (census of every 0xDB98 and 0xDDA1 call over the whole recording, 256631 frames, 47271 game passes; lesson.every-path-to-the-plotter): 0xDB98 has 15 CALL sites (A0 counted 13), 12 reached, 1018842 calls, at most 33 a frame. 0xD476 draws Maroc (8 graphics 0x9950-0x9C64, 47271 calls, x always 116), 0xD45E erases him (16932); 0xD4BA draws his shadow 0xAD88 under him (47271, OR only); 0xD315 draws the room objects of the list at 0xEABC (591438; 0xD28F erases them, 285507); 0xE9DA / 0xE9C0 / 0xEA18 draw and erase the summoned thing through 0xEC94 (graphics 0xA0DC, 0xA0F0, 0xA105, 0xA128; 9211 calls from frame 8142); the demon (0xA6CF, 0xA748, 0xA7C6) is drawn from frame 251291 on; 0xC054 / 0xC070 draw and erase Maroc on the title (72 each); 0xD4EE / 0xD4F9 are the effect pair (Open call lines). 0xDDA1 (callers 0xD5B0 draw, 0xD58B erase; 99889 draws) draws byte-aligned furniture that moves with the camera only: not hooked, stays on the ULA. Not reached in the whole recording: 0xDA82, 0xE4A5 / 0xE4DC. 0xE220 paints Maroc's colour block (0xE24C), 0xE3FD a room object's cells (0xE458); 0xDD24 draws carried-object icons into the status panel, 0xE2E0 the panel text.
- Chosen: overlay with ready-made pictures: one hook at 0xDB98; the game's own stores keep running, so the ULA screen stays the original's; every picture (each graphic and its turned form) is made at build time with line, inside and outline as palette entries, 12 pages in the .nex; an upload happens only when an entry does not hold the picture. Rejected: drawing, widening and filling the figure at run time (the first build: about 26,000 T a new figure, 0.91 of the original on an emulator).
- Blitter evaluation: CPU: an upload is 2 to 14 patterns of 128 bytes by unrolled OUTI, only for a picture the entry does not hold; no DMA job (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark)
- Defaults for this game: 1 sprites: Maroc, the summoned thing, the demon and every graphic a room object draws in a colour of its own (creatures and things to take); 2 scenery stays on the ULA: room objects without a colour, the furniture of 0xDDA1 (it moves with the camera only), the hero's shadow (a dither on the floor, in the room's ink), panel, text; 3 depth: Maroc in front, the rest in the order of the room's list; 4 colours fixed; 5 the play-area clear takes every figure out
- Default 1: met: 0xDB98 from the callers above; a graphic without a record in the table is scenery; at most 8 figures and 32 patterns' worth of tiles at once in the whole recording (8 places of 16 patterns)
- Default 2: met: every screen byte is as the original writes it; two colour writes differ: 0xE24C (Maroc's 3 x 6 cells) and 0xE458 (a figure's cells) write the room's colour, so the scenery round a figure keeps its colour. Nothing in the game reads those cells back but the recolour at 0xE610, which swaps two inks in place.
- Default 3: met: an erase is held until the next plotter call; a draw then takes over the entry and its place in the order, so nothing else is repainted; new figures go in behind Maroc
- Default 4: met: Maroc bright white (his ink in all 47,271 passes); a room figure the ink of its object record (0xEAA8, the cycling ones cycle), never read from the screen; one without a colour takes the room's ink (0xEAA9). Summoned thing dark cyan and demon dark green (no colour of their own). Counted over the whole recording (the demon is not drawn in the first 30,000 frames): where the demon is drawn (344 calls) paper is red, ink white or black; where the summoned thing is drawn paper is black, blue or red and ink any of black, red, magenta, green, cyan, yellow, white. Dark green and dark cyan are no paper there; bright red (the old demon) was the rooms' own paper.
- Default 5: met: the play-area clear 0xE25B (hide_sprites: each room change, the title and the end screens) takes every figure out and hides its sprites; the game's messages print to the status panel (0xE2E0 from 0xE7D3), outside the play area the sprites are clipped to, so no window covers a sprite; Avalon has no pause window in the recording.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: the 0xD4EE / 0xD4F9 pair (an OR draw erased again at once at Maroc's place) and the border flash at 0xE493 stay as the original (standing answer item a).
- Figure outline: shape: black, 1 pixel up, down, left and right, round every figure (on by default, NXC option `No figure outlines`: the same patterns with the outline dots clear); reason: black sets the figures apart from walls in their own colours. Every picture keeps the 1-pixel margin.
- See-through: open gaps show the scenery; gaps the drawing encloses are solid (black); front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Speed: 1.0276 of the original in an emulator, slowest third 1.0061. DI game with no frame sync, so hook time is game time; hooks run at 28 MHz. R and the stack are the original's at every return.
- Painting: line, inside and outline are palette entries 1, 2 and 3; 12 entries (4-15) are free in each palette. Colour map docs/profiles/avalon_colours.json (no file: the colours above), keys KIND:graphic:line,byte with KIND maroc, object, summoned or demon; the turned picture follows mirrored; `recolour` on the finished .nex, and the "figures" section changes body, inside and outline.
- New feature: figures move as sprites, without colour squares
- New feature: paintable figures
- New feature: figure outlines can be switched off
- Figure plotters: 0xDB98-0xDC88, 0xDC89-0xDD23
- Look moment 1: Maroc in front of the open door: solid white with his black line; the door keeps its green, half of it is white in the original.
- Look moment 2: the same: frame, scroll and text as in the original.
- Look moment 3: the same place; no hole in the figure, no square round it.
- Look moment 4: the same: nothing left behind.
- Pace start: 79-83:1; 85-89:1; 119-125:ENTER; 183-187:ENTER; 1181-1199:K:FIRE
- Pace keys: K:LEFT,K:FIRE
- Pace pass: 0xD476
- Risk (A1): settled: the whole recording needs at most 8 figures and 32 patterns at once. The AND NOT erase also clears scenery pixels under a figure in the original; the ULA keeps that until the room redraw.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Those words accept the general list of standing answers only; this game's colour choices and the rebuilt engine have not been shown to the owner for approval.
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Open
- Page code SAVEBIN after a later ORG saved over 0xD000-0xD06F (lesson savebin-after-overlapping-org): reconsider as a shared lesson when another game meets it.
- R kept through a fast body: the build of 2026-12-22 did it; reconsider as a shared lesson when another game needs it.
- Not verified: no emulator picture or KS3 run of this build judged for the new colours; no run of the 0xD4EE effect or the demon beyond the data (the demon first appears at frame 251291); 0xDA82 never reached.
- The flaw the original has (its erase clears scenery under a figure) is left as it is.

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: all 213 pictures worked out with no dot of our own, 1.2 s at start-up; many are drawings and their mirror image, made on one canvas.
- [none: stage 0 only ran the survey, no approach failed] failed: none
- [deferred Open: reconsider when another game meets lesson savebin-after-overlapping-org] failed (B1): the page code SAVEBIN at the end of the source saved the setup's bytes over 0xD000-0xD06F; moved each SAVEBIN under its block.
- [none: nothing new beyond the toolkit's own survey] worked: none
- [kb lesson.pace-debt-fast-body] worked (B2): with no frame sync the hook time is game time; counting each hook's estimated time as a debt and running the game's own plotter body at 28 MHz while the debt is above 0 (a per-call, per-part, per-row fit of the body) took the simulator pace from 0.849 to 1.002 with no pattern cache.
- [kb lesson.hook-routine-at-28mhz-in-one-window: the return kept in never-run site bytes] failed then worked (B2): a fast body entered with its exit address PUSHed left SP 2 lower at the body's entry and the divergence check stopped it; swapping the caller's return for the exit (the real return in the clear site's never-run NOPs) kept the stack the original's.
- [deferred Open: reconsider when another game keeps R through a fast body] worked (B2, owner "yes, unpark avalon and keep R"): save reads R into the speed slot (29 M1s after the site), rest writes it back 15 M1s before the game code the tail jumps to, and the fast body's exit rewrites R 3 M1s before the caller's return; the verify now compares R (CMP_R) and 2 negatives (R not set, the exit leaves R) are caught.
- [kb lesson.cache-sizing-reuse: a hit-rate probe before building one] failed (B2): a probe over 20000 frames found 2770 distinct (graphic, shift, papers) keys for 6179 new figures; an LRU of 128 hit only 40%, so the cache alone could not reach the pace target and was set aside for the debt.
- [kb lesson.every-path-to-the-plotter] worked (A1): the whole-recording census of every plotter call (15 sites, 1018842 calls) found the 0xEC94 figure, the effect pair A0 had as unreached, and that most plotter records are scenery seen through a scrolling camera

- [local: at B2 design; cost 1 rebuild; pictures ready made instead of drawn at run time] worked: a picture depends on its graphic alone once its colour is fixed, so 213 pictures fit 12 pages; the hook only looks up and uploads
- [local: at B1 hook build; cost not measured; a table walk tested its "more" flag the wrong way round] failed then worked: every graphic behind the first of its low byte was scenery; the comparison with the model showed no sprite at all
- [local: at B1 design; cost not measured; an erase held until the next plotter call] worked: the game erases and draws a figure in two calls, so the draw takes the erased one's sprites over and no other figure is repainted

## Friction
- reuse: [none: new engine]
- retries: [local: at B2; cost 2 attempts and the park; hooks changed R and SP, and gaps in figures were filled as outline] the divergence and look check found our own faults; [repair: say all form faults of the A1 and B2 notes in one free run] seven of the 13 stops were one line of the notes each (role word, evidence, open call, Default, figure lines, a card's length)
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
- 2026-12-28 painting by data (colour map, recolour, paint_figures, scenery_map), demon dark green and summoned thing dark cyan, record made.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
