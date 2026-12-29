# harrier_attack (48K, 16K Durell Harrier flight shoot-em-up, 1983)

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.1 (pictures made at start-up). Next: a test on a board. A1, B1 and B2 passed; whole recording verified; pictures looked at on JNext and OverSpec.

## Snapshot and start (0b)
16K game run on a 48K machine; loader snapshot: PC 0x003A (ROM IM 1 handler, a BASIC loader running), IM 1, DI, SP 0x5FE2, border 0; BASIC line CLEAR 24575 then LOAD "" CODE and RANDOMIZE USR 30036 (0x7554). Plain-.nex boot: no proven-safe tail location, converter default used; simulated boot OK.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 82% of the analysed seconds). GATE: CHECK, 1 CALL site never reached by any player or machine; 4 more reached only by the machine recording.
- Open call 28778 -> 28112 (0x706A -> 0x6DD0): none. attribute-only: draws no pixels; machine search: 1003073 frames explored from 8 start(s); nearest code run: 2 bytes away at 28776 (0x7068); prompts answered: 265. Disposition: fallback - the build patches neither 0x706A nor 0x6DD0 (sites local.open.call and frame.wait), so the call runs the original frame wait and takes back the Harrier's and the rocket's attributes; no pixel is drawn, and the sprites follow the variables it reads (0x5B20, 0x5B01), as after the two calls from the scroll (0x6027, 0x604A)
- Machine-played calls: 4 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x6007 writes 94% of the pixel bytes, all by block copy (9828253 bytes copied, back buffer 0x5B00-0x5B3F is only the survey's read lead), called from 0x6000; back-buffer writer leads 0x6D09, 0x60B6, 0x6BE7; 0x6109 draws 395344 pixel bytes in 49418 calls; 0x6538 draws 87476 bytes in 38 calls; pacing: IM 1, 16459 interrupts in 16545 frames; clash CLEAR (18.6% of frames, worst 21 cells).
- inferred: back-buffer render model with block copy to the screen; the colour clash is real in 18.6% of frames, so conversion is worthwhile; engine unknown (no detector).
- unknown: which routines compose each figure into the buffer, figure counts and colour cells; the one never-reached attribute-only call 0x706A. The recording is a 16K game on a loader snapshot. Proof of the recording: see Recording.

## Recording
- Proof by bytes: the recording belongs to this tape. The start state holds the tape's BASIC program (155 of 155 bytes at 0x5CCB) and its whole code block (6,385 of 6,385 bytes at 0x6000), nothing else is loaded but the title picture; that differs in 215 bytes, all in the lines the loader and the game write over (pixel rows 3 and 13, attribute rows 3 and 21). The "33 of 46 chunks" of stage 0 counted 256-byte pieces cut across the block's start and the picture: no doubt of the game.
- It holds five flights, each to a landing; nobody crashes, no rocket meets the pilot. The crash and the pilot's fall are proven by unit cases and the machine recording only.

## Patch plan (STANDARD 4-5)
- Routine 0x6114: figure plotter. Evidence: 0x611F LD (DE),A. Every picture is one whole 8x8 cell: A = code, C = attribute, H = row, L = column; it leaves a cell of attribute 47 (cloud) alone, else writes the attribute and copies the 8 bytes of character 0x6580 + 8*A (0x6109, overwrite).
- Routine 0x6007: scroller. Evidence: 0x603E LDIR: the play area one cell left in place, rows 0-7 and 8-15 apart, the Harrier (0x6D09) drawn between them or behind them by bit 3 of his row.
- Routine 0x6538: scroller. Evidence: 0x654C LDDR: the ship before the start, one cell right; no figure on the screen.
- Routine 0x6DD0: attribute writer. Evidence: 0x6DF5 LD (DE),A: takes the Harrier and his rocket off by attribute 45 (their ink stays as ink 5 on paper 5).
- Routine 0x6BE7: attribute writer. Evidence: 0x6C2A LD (HL),A: the gauges of the panel.
- Routine 0x739D: XORs the crash pieces into a cell and turns its attribute by 5.
- Figure plotters: none: one printer (0x60D6-0x612B) puts every whole cell, scenery and figures alike, and the scroll moves both; no box or window is ever drawn over the play area
- The attributes are the collision map (0x6118, 0x6DA1, 0x6E9C, 0x6B4C compare them with 45 sky, 47, 43, 42, 41, 40, 36): they stay the original's byte for byte. Nothing reads the pixels of the play area but the scrolls and the XOR of the pieces, so the figures' pixels can be left out.
- What moves (code/attribute): Harrier 102, 103/40, landing 47, 48/40; enemy plane 88, 89/42, his wreck 77, 78/43; missile 90-92/41; rocket 93/41; bomb 94, 95/41; flak 96, 97/43; explosion 98 over 100/43; pilot 79-82/40; crash pieces 72-78. The same codes with another attribute are scenery (47, 48/42: a plane parked on the ship). Guns, tanks, houses, clouds and ground only scroll: scenery.
- Route: every figure stands on paper 5, the sky. The sky's colour (ink 5 and paper 5 of the screen's palette) is see-through, the order is screen, sprites, sky (fallback colour): the screen's ink hides the figures dot by dot, so a plane goes behind a cloud and is seen through its gaps. Most at once in the recording: see Verify; far below the 110 places of the map and 100 a line. 29 patterns of 16 colours, all in sprite memory from the start.
- Screen colours: the start-up writes all 32 entries of the screen palette (inks, bright inks, papers, bright papers) with the Next's own ZX colours; only ink 5 and paper 5 are see-through. Left unwritten, paper of bright black showed the sky (JNext: the row ENTER SKILL LEVEL under the high-score table, attribute 71). Checked for all 256 attribute bytes; planted fault "bright black paper left see-through". The game uses 0 5 7 27 28 32 36 40-48 50 54 66 69-71 80 82 87 121 176 215 (the whole recording).
- Map: 16 rows of 32 codes, a ring in each row, filled by the printer's hook, scrolled with the screen. A figure leaves it when its cell's attribute is no longer its own. The Harrier, his rocket and the pieces come from the game's variables, so they do not flicker with the scroll.
- Rejected: one sprite a cell made from the screen's bytes at run time (the first engine): not paintable, and ground targets were taken for figures. Layer 2 scenery: not needed.
- Painting: the ground, clouds and targets stay the game's 8x8 cells (`scenery_map`).
- Smooth scrolling (not worked on): the ground is drawn cell by cell from codes in column 31 and moves one whole cell a pass, 3 to 9 frames a pass. A later version could keep the scenery on Layer 2 or the tile map and move it by its scroll register between passes, with the figures of the map moved by the same dots; the game's rules would stay in cells.
- Blitter evaluation: not used: the hooks set sprite attributes and copy 8 bytes; the big copy is the game's own scroll, whose timing stays. The 8 bytes a cell are copied at 28 MHz, which pays for the hooks.
- Default 1: met: Harrier, enemy plane, missile, rocket, bomb, flak, explosion, wreck, pilot and crash pieces are sprites; whole recording (simulator): 106,500 sprites compared, 0 figures for a pass without their sprite
- Default 2: met: ground, clouds, targets and panel stay the game's own cells; the screen without the figures' pixels is equal to the original's at every patched place
- Default 3: met: the screen's ink lies over the sprites, so scenery hides a figure dot by dot; one picture a cell, as the game's printer draws it
- Default 4: met: one fixed colour a kind, the original's own ink; no hook writes a colour
- Default 5: met: h_hide switches every sprite off at the play's end (0x7643) and clears the map; planted fault "the map keeps its figures after play" caught (15 of 15)
- Design asks: effects, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9819 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline's shape: no figure shows it clearly (every figure is too thin); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 0.98 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 0.98 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B2)
- Hooks (asm/harrier_attack_hooks.asm, map, tables, code and variables in the free RAM 0x9000-0x9EFF): local.print.body 0x6118 (the rest of the printer), local.scrollstart 0x6022 (map scrolls), local.scrolldone 0x6068 and local.frame.tail 0x6003 (sprites placed), local.crash.done 0x7609, local.land.drawn 0x74FE, three CALLs of the pilot's step (0x7441, 0x7464, 0x762C), local.play.exit 0x7643 (all hidden); 0x73BC LD (HL),A of the pieces' XOR loop is a NOP. R, all registers and the speed as the original leaves them.
- Sinclair's 48K ROM as the alternate ROM in both builds: the clouds' routine at 0x6D06 reads ROM bytes as chance, and the Next's ROM holds others.
- An interrupt inside a hook is taken through IM 2 (irq at 0x9C9C, table 0x9D00): the ROM's routine runs as in IM 1 and its fetches are added to the hook's R; the hook's own LD R,A would drop them. Left: an interrupt between LD A,R and its store, or between the working out of R and LD R,A (a few instructions) still loses them.
- Player colour: game ink 0, bright 0: the Harrier is black (0x6D62 LD C,40: ink 0 on paper 5) and stays black.
- Colours: one a kind, the original's own ink: enemy plane red, missile, rocket and bomb blue, flak, wreck and explosion magenta, pilot and crash pieces black (canopy filled dark white). Backgrounds counted over the recording: all figure cells (some 53,000) have paper 5; beside them stand sky, white clouds, green ground, black targets and, by explosions and bombs, some yellow and red ones.
- Figure outline: none: black, red, blue and magenta all read on the one cyan sky, and the figures are 6 to 8 dots high. Room for one is in every picture; the option draws it (white round black figures, black round the others). Flak and explosions are loose dots and get none.
- Paint: body 1, inside 2, outline 3, 4-15 free, a palette row a kind; no hook writes a colour.
- Fixed flaws of the original: a plane at a cloud lost whole cells, also in the cloud's gaps; the Harrier flickered with the scroll; a hit plane lost half its picture, and the Harrier was gone, for a pass before the wreck came; the crash pieces ran on into other pictures (parachute, tanks, windows; codes 79 and up), now they turn among their own.
- Left as the original: a crash piece turns the attribute of the cell it passes (a cloud goes red for a pass): the collision map must hold it.
- New feature: Planes pass behind the clouds and show through gaps
- New feature: The Harrier no longer flickers as the land scrolls
- New feature: Crash pieces keep their own pictures as they fall
- Controls: 7 up, 6 down, 5 slower, 8 faster, 0 rocket, 9 bomb, SPACE eject
- Pace start: 287-296:1; 478-490:6
- Comparison moments: nobody steers in this flight and the foes come by chance; after a climb the build's plane was shot down before pass 154 in some runs and the original's in others (15 starts tried), after a short dive both fly on past the last moment
- Pace third: quiet 0.9276: drift: updates 1 to 147 take the same frames in both; at 148 the original loses its plane to a chance hit (7 frames an update), the build still flies (9): two different flights.
- Joystick: cursor: the game reads row 0xEFFE and 0xF7FE keys 7 up, 6 down, 5 slower, 8 faster, 0 rocket: the cursor layout; it reads no joystick itself (9 bomb and SPACE eject stay on the keyboard)
- Look moment 1: the black Harrier at the top left, one cloud, sea, score and four gauges: the same places and colours in both; no block round the plane.
- Look moment 2: the plane over the edge of a cloud, a second cloud coming in: same dots, no colour block in the cloud.
- Look moment 3: the red ship on the sea, the blue rocket in flight, two clouds: all at the same dots.
- Look moment 4: plane and cloud after the ship has gone: the same, the fuel gauge equal; nothing left behind.
- Pace keys: 7
- Pace pass: 0x6003
- Tail: 79 bytes at 0xB000 (free RAM, set by the engine). ROM: Sinclair's, untouched.

## Verify (B2)
- 2026-12-28, simulator, the whole recording (42,760 frames, 7,690 passes): registers with R, memory, the screen without the figures' pixels and the speed equal at every patched place (184,999 prints, 7,690 scrolls, 51 landing steps, 5 play ends); 106,500 sprites compared, at most 25 at once; 0 figures for a pass without their sprite, 0 old copies.
- Against the original's own screen: 53,398 figure cells, all with their sprite but 4: a rocket that has hit stays in the original for one more pass (frames 5645, 14101, 23167, 35092); in the build it goes at once.
- The recording holds no crash and no pilot: the original was played on by itself from a flight state, once diving into the sea, once with the pilot thrown out (468 and 275 frames, 118 piece loops, 19 pilot cells): no difference. The pilot over a landing: unit cases only.
- The whole-recording replay above was made before the two cures of the pre-check (ROM, interrupt); the changed build has the 4,000-frame quick verify.
- Unit cases 586, with the interrupt inside the hooks, at four speeds and at every edge; 19 planted faults (one for the screen colours; three new: an interrupt's fetches lost in a hook, the ROM not brought, I given back before IM 1).
- Pace: 0.9985 as the hooks' T over the whole recording; at the game's frame wait 0x6DD4, 4,000 frames: 990 waits, 0 end a frame late, 1.0003.

## Lessons
- [none: stage 0 only ran the survey, no approach failed] failed: not yet (stage 0)
- [none: stage 0 only ran the survey] worked: not yet (stage 0)
- [kb lesson.ld-a-r-means-preserve-r] failed: R_TAIL first set from the M1 count by hand (123) was 3 off (verify register 15 in every frame call); cost one quick probe; warning sign: the hook's own JP and CALL before HLIB_R_IN were not in the count. Worked: hooklib.r_check's difference applied (120).
- [kb lesson.inc-flags-after-or-test-loop] failed: a pixel test `OR (HL) / INC H / DJNZ / JR Z` tests INC H's flags, not the OR: an empty figure cell got a sprite (unit case 'empty figure cell'); cost one unit run; fix `OR A` before the jump.
- [kb lesson.wrap-the-routines-last-call] worked: a wrapping hook placed on a routine's LAST call (JP hook, the hook makes the CALL, then its RET is the routine's) keeps the call depth, so the game's stack bytes stay the original's except one word the hook re-writes (push/pop of the original return address); the verify needs no stack slack.
- [local: own-ROM bytes and an interrupt in a hook, both found only by the pace check's run of the built .nex] worked: unit cases that read the ROM through the build's own view and take the game's interrupt at places inside each hook; the simulator's verify (original's ROM, interrupts off) saw neither.
- [local: 16K game, the upper 32K is free RAM] worked: hooks, variables and their own stack in RAM above a 16K game (proved untouched with nexclash.py scan --range 0x8000-0xFFFF --writers) keep the alt ROM free for a game that calls ROM routines.
- [kb lesson.sprites-behind-one-paper-colour] worked: make that colour see-through and put the sprites under the screen: what stands in front hides them dot by dot with no mask, no copy and no cutting; the figures' own pixels must then be left out of the screen, or their ink covers the sprite
- [local: see-through screen colour] failed: writing only the see-through entries of the screen palette; the other entries keep the machine's own values, one of which (paper of bright black) was see-through; write all 32 and check every attribute byte
- [local: a ring map of printed codes] worked: a game that prints figures as whole cells and scrolls the screen itself needs no tracking of each figure: note code and place at the printer, move the ring's start at the scroll, drop a cell when its attribute has changed
- [local: a proof by 256-byte chunks] failed: 33 of 46 chunks looked weak for a 16K game; comparing the tape's blocks at their load addresses showed every byte of the program and code equal
- [local: the variable's value, not a flag] failed: the rocket's state is 2 when fired, the hook tested bit 0 and never showed it; the check of the list against the original's own screen found it (90 cells in 9,700 frames)
- [local: the recipe of the start-up pictures] worked: a cell of a wide figure needs the whole figure's outline first, then the neighbour wiped.

## Friction
- reuse: [local: shape copied from one 16K engine] the deathchase_1983_micromega_16k Patch / verify / negatives shape; asm/lib/hlib_r.asm, hlib_speed.asm; hooklib.NextModel
- retries: [local: notes and evidence] A0 stopped on template text; A1 on a cited `CALL 24852` at 0x6D66 that touches no memory; B1 dry run on start keys that never reached 0x6003 in 600 frames
- environment: [none: bulk batch_003, local clone of v1.3.0 + origin/main 0f30cdfd, no network]
- hand-rolled: [none: no command done by hand]
- scratch: [local: session scratch only, nothing kept] two probe scripts in the session scratch folder (verify window, unit cases + negatives), not kept: auto runs the same

## Technique use
- patch.preserve-r: used: the game reads R for its chances; R equal at every return
- patch.restore-speed: used: the caller's speed back last at every hook exit

## Lesson use
- lesson.ld-a-r-means-preserve-r: used: every hook sets R

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-22 B1 (Claude Opus 5.5): sites, hooks, engine, both builds boot; quick verify identical, 26 unit cases, negatives caught.
- 2026-12-28 B2: engine rebuilt on main: ready-made paintable pictures behind the screen's ink, fixed colours, crash pieces and pilot; no counted check run.
- 2026-12-28: screen palette written whole (bright black paper showed the sky in the high-score screen). Builds: plain 6d4c6f4e, sprites 38c33d57, outline 0dc115f0.
- 2026-12-28 pre-check fault cured: Sinclair's ROM brought; R kept across an interrupt inside a hook.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-29: the pictures are made at start-up from the game's own banks (nexclash/startpics.py), in 0.11 s; the same picture bytes as before; bytes carried of the game: 3,712 to 0.
