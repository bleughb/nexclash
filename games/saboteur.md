# saboteur (48K, ninja infiltrates a warehouse, platform action)

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, whole verify passed. Next: a test on a board. Speed 1.016; the timing for core 3.03 (8.25 times) is untried on a board.

1.1: the sprite pictures are made from the game at start-up. Start: the pictures take 2.9 s before the game appears. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

Techniques: none (A1: no eligible card; the compositor leaves the figure layers out)

## Snapshot and start (0b)
48K, PC 982 (ROM beeper wait, loader snapshot, BASIC running), IM 1, DI, SP 25167, border 1, RAMTOP 25200; BASIC USR target 63975 (0xF9E7). The snapshot stands inside the ROM's BEEPER, which NextZXOS's own ROM continues elsewhere: every build brings Sinclair's ROM (record: plain_rom).

## Suitability and coverage (stage 0)
- Moving figures: likely (pixels redrawn through 75% of 391 s). Clash NONE (0.2% of frames; survey warning only). GATE: CHECK - 4 CALL sites to the plotter at 44753 (0xAED1) never reached.
- Open call 44865 -> 44753 (0xAF41 -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback: the original look is drawn there - 0xAED1 (the text/HUD printer) is not patched and stays on the ULA (design default 2); the call is 0xAF3C LD HL,0xB0F2 / LD C,15 / CALL 0xAED1, text into the screen, no figure map involved
- Open call 44873 -> 44753 (0xAF49 -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback: the original look is drawn there - 0xAED1 is not patched (text stays on the ULA); 0xAF44 LD DE,0x408C / LD C,14 / CALL 0xAED1
- Open call 45133 -> 44753 (0xB04D -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback: the original look is drawn there - 0xAED1 is not patched (text stays on the ULA); 0xB04B LD C,1 / CALL 0xAED1 one character
- Open call 47047 -> 44753 (0xB7C7 -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; machine search: 1005406 frames from 10 starts, nearest code run 19 bytes away at 47028 (0xB7B4), 27 prompts answered. Disposition: fallback: the original look is drawn there - 0xAED1 is not patched (text stays on the ULA); 0xB7C2 LD DE,0x50D6 / LD C,4 / CALL 0xAED1, the HUD digits
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 45384 (0xB148) writes 97% of pixel bytes (2288560 pixel / 286070 attr, 3605 calls), reads from 0x7200, 0xB100, 0xF700: copier from a buffer, survey says back buffer yes; called from top and 50408 (0xC4E8). 44753 (0xAED1) draws 15696 pixel bytes in 236 calls from 24 call sites (small tiles/text, x 8-239). 44234 (0xACCA) draws a full screen (3 calls, from 0xF913). 97 interrupts accepted in 19589 frames.
- inferred: 0xB148 composes the playfield from a buffer; figures are probably composed into that buffer, so sprite conversion must find who writes the buffer (scan --writers on 0x7200 range).
- unknown: pacing structure, whether figure cells are read back, hook page slot free, XOR use; the 4 unreached plotter call sites.

## Rendering (A1, proven: dis + `scan --writers` over saboteur.rzx, 44,397 frames)
- observed: the survey lead 0xB148 is right in role but not a buffer copier: it is a cell compositor. For each of 30x17 cells whose dirty flag (map 0x678E) is set it builds one cell in 0xB13E (8 pixel bytes + attribute) from five cell maps of 510 bytes, then writes 8 bytes to the screen (0xB29C, 5,436,776 of the screen writes) and the attribute (0xB2A5, 679,597). Layers in drawing order: 0x6590 background (graphics 0xF700, 9 bytes a cell), 0x698C masked (0xE700, 16 bytes; codes 200-243 set the ink), 0x6B8A masked (0xF0F0), 0x6D88 masked (0xE700, mirror swap 0xB30F), 0x6F86 masked (0xD600, 17 bytes with its own attribute). Mirroring through table 0x72BA (0xB2E8).
- observed: figures are cell codes in those maps, so every figure is grid-aligned (8-pixel steps). The player (6x7 cells) is written to 0x698C by 0xB8D0 (0xB914 normal, 0xB8F7 mirrored); a 6x7-cell enemy to 0x6D88 by 0xA6F2 (0xA738 normal, 0xA719 mirrored); a 4x3-cell figure to 0x6B8A by 0x9D34 (0x9D4A normal, 0x9D7B mirrored). Each map is cleared to 0xFF each update (LDIR 0xB808, 0xB8DE, 0xB92D) and the touched cells flagged dirty (0x9D6C, 0xA76C).
- observed: 0xAED1 is the text/HUD printer (font 0xC621, 0xAEE3 x9,392), e.g. the timer from 0xB7AC. Other screen writers (0xC0B1, 0x74B6, 0x74E8, 0xACFC full screen, 0xBFF1, 0xBC24) are screens, HUD and room drawing and stay on the ULA.
- inferred: the hidden picture is the set of cell maps, not a pixel buffer; the lesson lesson.grid-blocks-no-plot-hooks fits (no plot hooks, figures looked up from the maps).
- unknown: which layer holds thrown weapons and other effects; whether game logic reads the figure maps for collisions (0xA4A9 reads 0x6590 and 0x6F86 per cell: a reader to classify in B1).

## Build (rebuilt 2026-12-27)
- The B1 build of 2026-12-20 was given up: it made sprites from the maps' 2 x 2 blocks at run time (nothing to paint, no room for an outline), showed the player over the foreground, and turned the picture round when the flag is NOT 0, while the game's mirror (0xB2E8) turns it when the flag IS 0. Its checks compared the sprites with a model holding the same mistake.
- Pictures: 14 of the ninja (13 at 0xD3DE, 42 bytes apart, the standing one 0xD486 in two looks: 0xBC7E changes three of its cells now and then), 15 of the guard (the same through the cell table 0xA787, and dead at 0xA0B5), 5 of the dog (0x71F2, 12 bytes apart; dead at 0x9C9C), 20 thrown cells (codes 200-219). Cut at build time into 538 4-bit tiles, both ways round, in pages of the .nex; 54 pictures; the game's code and tables hold no other address for the three pointers (searched 0x5B00-0xFFFF).
- Places: ninja 0x9C42 (picture 0x7186), dog 0x71CB (0x9D3C), guard 0x71C3 (0xA70F), three thrown things of 7 bytes at 0xA39F. The ninja's pair is kept at the end of his stamp (0xB922): the room 0x7C9C changes it between stamp and compositor.
- Room: description pointer 0x7184 (its first word: the room's own code; exits at +4 and +6), room change 0xB66A, drawn by 0x7348 on into the background map 0x6590.
- Hooks: 0xB74B (room change: sprites off, compositor), 0xBA41 (each pass: compositor, figures), 0xB922, 0xBC13 and 0xBFE6 (menu, last page: sprites off), 0xBEDA (the end's text), and the three figure layers' JR Z -> JR. Entries: 117 bytes in the ROM's free range 0x386E (alt ROM image); the rest in a page of its own at slot 0 with its own stack, tile pages at slot 1. The game's RAM holds nothing else.
- Interrupts are off at every pass of the recording (8,281) and at every room change; only the menu's clear is reached with them on: one that comes in those 30 instructions is answered with EI / RET.
- What is in front: the foreground map 0x6F86 cuts every figure cell by cell with its own mask; where the background's code is 0xFF the original leaves the ninja's layer out, and so does the build; on a room's first pass the original leaves dog and guard out (operand 0xB1FA), and so does the build. The end's two lines of text cut the figures as in the original.
- A covered part takes its outline and inside with it: a dot of 2 or 3 beside a covered dot of the figure shows only when it touches a body dot that is on show (8 neighbours). The covered dots that count: the body's, and those beside an outline dot that touches no body dot. Before, 3,186 of 8,526 passes (16,736 frames, 95 of 135 rooms) showed such dots: the ninja's hidden feet left two dashes on the sea bed. The hook trims a tile only where scenery stands before the figure's cells, from two planes a tile with one dot more on every side (128 bytes a tile, pages 38-47: 72 KB more); the lists moved to page 27.
- Tiles go to the half of the pattern memory that is not on show; the 64 sprites change in one run, below the play area when the time allows. At most 26 at once in the recording, 41 possible.
- Time: the compositor runs at 28 MHz behind the pass's hook (170 or more marked cells: at the game's clock, it would take over a frame). The hook counts its video lines, takes them 6.75 times (108 sixteenths, measured on the emulator; a core that reads at 28 MHz without a wait, told by a timing loop at the first pass: 8.25 times, not yet tried on such a core), adds the figures' cells (2,030 to 3,053 T each, in the picture's list) and waits that out. Work that outlasts it is taken from later waits (at most 3 frames). Over the recording 1.006 of the original's time.
- Speed before this: emulator ratio 0.945. The simulator's 0.98 and 1.018 were long averages; the start is the covered part (boat, pier), where trimming outlasted the figures' time on every pass, at 28 MHz with its read waits (about 1.8 times the simulator's T). The emulator speed test now: 1.016, worst third 1.014. Builds: sprites 046408a85fab6fee416ac3954009067a, plain be0b62dda550078acc2964c89dc4838f.
- The guard's shot (0xA4BE: a line XORed on the screen) stays on the ULA; it is behind the sprites where it touches one.

## Look
- Look moment 1: yellow boat: the ninja black with a light grey outline where the original has plain black; water, panel and colours the same
- Look moment 2: lying at the pier under the bridge: same pose and place, black with the light grey outline; scenery and panel the same
- Look moment 3: as moment 2, TIME 76 in both: nothing else differs
- Look moment 4: as moment 2, TIME 75 in both: nothing else differs
- Player colour: game ink 0, bright 0: black: 99.5% of 10,710 of the ninja's cells hold ink 0, the rest ink 1 (every ninth pass of the recording); the ink is the walls', and it is black in every room
- New feature: Outline round each figure, can be switched off
- Figure colours: fixed: ninja, guard and dog black (the guard's and the dog's cells: ink 0 in all of 2,920); lines and outline dark white for the ninja, yellow for guard and dog (the paper of most walls, 9,014 of 13,630 cells); thrown things white, cyan or red by their code as in the compositor (0xB1AB-0xB1D2), black lines. On light walls the original makes the white ones blue; one colour stands here
- Figure outline: mask: 1 pixel; the drawing's own edge (in the original the wall's paper), and above, below, left and right of the body wherever the drawing stops without one. It is needed: a black ninja cannot be made out on blue walls and black ground. NXC option `No figure outlines`, off
- See-through effect: no: mask and ink; solid. Gaps the drawing leaves open show the scenery
- Attribute squares: none left: only thrown things coloured cells in the original, here nothing does
- Paint names: ninja, guard, dog, thrown_white, thrown_cyan, thrown_red, a palette row each: body 1, inside 2, outline 3, entries 4-15 free (12). Pixels: KIND:picture:line,byte; the turned picture follows
- Visible colour cells: method: each cell a figure stands in, its dots or colour in the screen memory: build 0, original 16,909 of 17,112 (one pass in eight)

## Pace
- Pace start: 286-300:P; 338-352:S; 409-423:8
- Pace keys: 8,0
- Pace pass: BA44
- The main loop has no HALT: it runs as fast as the compositor lets it; the hook's time above is its pace.
- The pass counted is 0xBA44, the return from the compositor's call: 0xB148 is called from inside the hook now, where nothing can be compared.

## Patch plan (STANDARD 4-5)
- Routine 0xB148: figure plotter. Evidence: 0xB29C LD (DE),A
  Cell compositor of the five cell maps; the figure layers are skipped there for sprite cells.
- Routine 0xB8D0: back buffer writer. Evidence: 0xB914 LD (HL),A
  Player, 6x7 cells into map 0x698C.
- Routine 0xA6F2: back buffer writer. Evidence: 0xA738 LD (HL),A
  6x7-cell enemy into map 0x6D88.
- Routine 0x9D34: back buffer writer. Evidence: 0x9D4A LD (HL),A
  4x3-cell figure into map 0x6B8A.
- Routine 0xAED1: character printer. Evidence: 0xAEE3 LD (DE),A
  Text, timer and HUD; stays on the ULA.
- Chosen: none: knowledge.py lists 0 eligible cards; the game has no figure plotter, figures are cell codes in layer maps drawn by one compositor (lesson.grid-blocks-no-plot-hooks). The compositor leaves the figure layers out; the figures are ready-made pictures looked up by the address of each picture.
- Rejected: patch.xor-overlay-keep-ula (no XOR: masked AND/OR cell composition 0xB1EB/0xB1F2). Rejected: patch.scratch-redirect (no plotter call to redirect; the target is a cell map).
- Blitter evaluation: not used: a pass uploads at most 41 tiles of 128 bytes by OUTINB inside the time given back; nothing larger is moved.
- Defaults: 1 every figure in the three figure maps a sprite; 2 scenery, HUD, score and text stay on the ULA; 3 depth follows the map order, the foreground in front; 4 one fixed colour a kind; 5 sprites off on the title, menu and last page.
- Default 1: met: ninja, guard, dog and thrown things; a pass with a figure in the maps and no sprite is counted and fails the verify: 0.
- Default 2: met: the play area's memory is the bare scenery, all other memory the original's at every hook.
- Default 3: met: ninja, thrown things, dog, guard, then the foreground's mask, dot for dot against the original's own screen.
- Default 4: met: one fixed colour a kind, set at build time (ninja, guard and dog black, thrown things by their code); none is read from screen cells while the game runs (see Look)
- Default 5: met: room change, menu and last page switch the sprites off; at the frames' ends no figure stands where the original no longer shows it.
- Design asks: effects, see-through
- Approved: not yet (stage 0)
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 645, (24, 76): look there); 4 moments, pace 1.01 (simulator; emulator 1.0158); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.01 (simulator; emulator 1.0158); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: all 108 pictures worked out, 8 dots of our own, 2.9 s at start-up (just under the 3 allowed); mask cells without a drawn dot are found by the dots that must be inside.
- [none: nothing failed at this stage] failed: none
- [card lesson.grid-blocks-no-plot-hooks] worked: the survey called 0xB148 a buffer copier; dis showed a cell compositor over five 510-byte layer maps and `scan --writers` on 0x6590-0x7183 found the figure writers (0xB914, 0xA738, 0x9D4A) in under 20 calls.
- [none: nothing new worked beyond the runner's standard path] worked: none
- [local: replaced by the double half of 64 patterns] failed: B1 first hook wrote each sprite's pattern then its attributes; hooklib.NextModel counts "upload into a shown pattern" per 256-byte slot, so the second 4-bit half of a slot whose first half was just shown was flagged (all 25 unit cases). Fixed: every pattern of the update first, then all attributes in one run (also lesson.back-buffer-copy-and-sprite-commit-timing). Cost 1 run; warning sign: 4-bit patterns share a slot two by two.
- [local: sites table rule for live data maps] failed: map and flag sites as kind data with a 00 mask fail the rules check (4 compared bytes a site); fixed as kind value, each proven by a code site that loads it (local.compose.maps, local.compose.map3, local.mirror.swap2/3). Cost 1 rules run.
- [local: sjasmplus scope trap for negative labels] failed: neg_* labels inside routines ended the local-label scope (ENGINE_TEMPLATES 7); renamed the locals after them to global names. Cost 1 assemble.
- [card lesson.grid-blocks-no-plot-hooks] worked: B1 hooks no plotter; sprites are looked up from the three figure maps after the compositor, verified against the original run with those maps emptied (registers, memory, sprites) at 339 calls of 2,000 frames, 7 of 7 negative controls caught.

- [local: an old check that shared the engine's mistake] failed: B1 turned the pictures the wrong way round and passed 7 of 7 planted faults, because model and hook read the mirror flag alike. The new verify lays the model's figures on the bare scenery and wants the original's own screen; that found the mirror's sense, the hidden layer (background 0xFF), the first pass without dog and guard, and the standing picture's second look within four short runs.
- [kb lesson.fast-draw-must-pad-to-original-time] worked: leaving the figures out makes the compositor faster by 2,030 to 3,053 T a cell (13 cells for the standing ninja); each picture's list holds the time its cells took and the hook waits for the rest.
- [local: buffers behind the hook page's end] failed: the copy of the foreground map ran 126 bytes past the page at slot 0 into slot 1, where the ROM swallows writes. The page check of the model found it; an ASSERT holds it now.

- [local: cut by front scenery took the body only] failed: the outline is baked into the pictures, so a dot-for-dot cut left the outline of covered parts standing; model and hook cut alike and agreed. The verify now asks the rule itself (a dot beside a covered body dot needs a body dot on show), with its own planted fault.

- [local: hook work behind a sprite build that has no HALT] failed: the figures' own time was all the hook had; cutting covered figures outlasted it at the start (emulator 0.945, simulator average 1.018). worked: run the displaced compositor at 28 MHz and give back its time by counted video lines: room to spare, no per-cell model of it.
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

## Friction
- reuse: [none: no reusable gap seen]
- retries: [local: form of the notes] the A0 check stopped twice on template text still standing (once `<machine, PC, IM, SP, ...>`, once `Routine <none yet>`); no attempt lost to the toolkit after that
- environment: [none: check exceeds the harness 180 s foreground limit and is moved to background; the runner resumes the running step on a repeat check]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (design: cell-map compositor, figure maps, no eligible card).
- 2026-12-20 stage B1 (hooks, engine, both .nex boot; auto --quick 2000 PASSED).
- 2026-12-27 rebuilt on the current rules: ready-made paintable pictures, foreground cut, outline as data, time given back; 16 planted faults.
- 2026-12-28 outline and inside of covered parts off (look fault at the start, in the water); 17 planted faults.
- 2026-12-28 speed: compositor at 28 MHz with its time counted by video lines, overrun carried; 18 planted faults.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
