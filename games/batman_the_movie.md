# batman_the_movie (128K, Ocean 1989 flip-screen and driving action game)

Techniques: `patch.display-atomic-switch`, `patch.preserve-r`, `optimise.pattern-cache`

## Next session
Stage: B2 (verify, look) done, beta; the whole-recording verify with stamp (B3) and a board are open. Inputs: batman_the_movie.z80 (the recording's start state) sha256 45516e4c4281, batman_the_movie.rzx sha256 b63ea83e03e1 (50443 frames, all replayed), file to process md5 74d842ce22966e2ed66084c99c65ab51. Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
128K; recording start PC 0x5F9F, IM 2, DI, I = 0xEE, SP 0xEFEA, border 0, 7FFD = 0x00 (ROM 0, bank 0). The file to process is a menu-time snapshot. Plain: batman_the_movie.nex, tail 0x6271 (128 bytes untouched over the replay); 0x5B00-0x5BFF kept (112 bytes read there); boot not simulated (128K).
- Keys (tested in the simulator and OverSpec): ENTER (title), 1 (keyboard), then ENTER once the level card stands whole (frame 250; at 140 an emulator with 128K timing misses it).
- In play (tested; the recording's start state has O, P, Q, A, SPACE defined, the file to process K, L, A, SPACE): K and L change the player's X word 0xD899, A changes the player's part frames, SPACE adds sprite draws (fire). Up/jump key not identified.
- Start-state warnings (survey): ROM 0 (128K editor) selected: the Next has no ROM 0 image for the patched build (alt ROM image 0 is not filled) - run to a point where the game selects ROM 1. Handled by: the build fills alt ROM image 0; the game reads no ROM byte over the whole recording.
- Recording proof: 139/163 chunks of Batman - The Movie (1989)(Ocean)(128K).z80 in the recording's start RAM (85%; needs 64): proved, the recording holds the file to process
- Snapshot code: keep. The 131 bytes that differ from the file to process are the game's own run-time state in a recording that starts in mid play (self-modified operands: saved SP, LD HL/A operands, JP and CALL targets; object records at 0xCB1B up, blank in the menu-time dump), no trainer or POKE: nothing to restore.

## Suitability and coverage (stage 0)
Moving figures: yes (Batman, gunmen, level 2 cars and Batmobile in preview.png). GATE: OK - every CALL site to the top plot routines in code that ran was reached. UNPROVEN 24 screen writers/callers never ran.
- Open calls: none.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main level loop around 0xCE1D-0xCE5B (CALL 0xD362, 0xD0CC, 0xDBA8, 0x60DE, 0xD838, 0xCE9D, 0xCF82, 0xD9B6, 0xD8EB, 0xDA4C ...); 0xCE37 ran 100 times in 300 frames of play in the simulator (about 3 frames a pass; candidate `Pace pass`, simulator timing is 48K).
- observed: back buffer 0xF000-0xFFFF in bank 0, copied to the screen by SP copiers 0xDE70 (78% of pixel bytes), 0xDDF4, 0xCEB3, 0xCE25-area; bank 5 shown throughout.
- observed: player draw 0xD838: up to three layered sprites (frame numbers 0xD8A1, 0xD8A0, 0xD89F; table page 0x67; position DE = (0xD8A2)) through CALL 0xDECF at 0xD857 and 0xD86B and JP 0xDECF at 0xD87F.
- observed: object draw from records at 0xCB10 (routine around 0xCFB6-0xD073, IY) through CALL 0xDECF at 0xD04E and 0xD06F; 0xD04E ran most often. 0xDECF is the shared sprite plotter (buffer writer 0xDED2).
- observed: background composer 0xDBA8 writes most of the buffer; 0xCF63 also writes it; 0xC9B7, 0xC4D6, 0xD207, 0xD26E write 0x8580-0xBBFF (work area read by 0xCFB6).
- observed: interrupts off most of the time (5384 accepted in 15001 frames); IM 2 with two tables (I = 0xEE and 0xDE), handlers 0xEFEF / 0xDFDF page 7FFD; banks 0, 1, 3, 6, 7 paged; 71 addresses run different code per bank. Self-modified code 96 bytes (saved SP and operands).
- observed: clash 2.2% of frames; figures are drawn with OR into the buffer and take the zone's cell colour (preview).
- inferred: 0xD838 is the player (Batman): position shared by the three parts, frames change with keys A, K, L.
- unknown: the second level (driving) plotters and the other levels' engines; which keys jump / swing; whether logic reads figure pixels; R register use.
- observed (A1): the same engine family as games/robocop.md: buffer bank 0 0xF000-0xFFFF in 8 bands of 16 lines, masked part records [y offset][x offset][graphic word], serpentine rows of (mask, data) pairs, stack copier to screen lines 8-135, bytes 2-28 (0xDD95 LD HL,0x4030 is the right end), projectile list of 10 records at 0xCB1A, 7FFD bit 4 never set.
- observed (A1): pace is 3 frames a pass at every one of 1,528 passes in frames 1-5000 (0xCE1F EI / HALT / DEC B, then the pass; interrupts off from 0xDBA8's or the plotter's DI to the next EI). 3 to 14 plots a pass (parts and projectiles together).
- observed (A1): buffer readers over frames 1-5000: the copier 0xDDA3-0xDE74, the reveal 0x5FDE, the plotters' own read-modify-writes (0xDA9B, 0xDFB5-0xE012, 0xE1DB-0xE24D), the rope 0xDB70, the fills. No game logic reads figure pixels there.
- observed (A1): levels. Frames 1-12500: level 1 (chemical works) at the snapshot's addresses. From 13836 to 28000 (Batmobile, then Batwing): another level block, part plotter 0xD7C8 (callers 0xD108, 0xD236, 0xD29A, 0xD2A5, 0xD2BD, 0xD320), wide parts through 0xD7EA JP NC,0xD32F, EI / HALT at 0xD071 and 0xD15E, copiers 0xCDD1 and 0xDD9B, projectiles at 0xDFA4. From 34000 (cathedral): level 1's engine moved, plotter 0xE3CC, main loop 0xD314, copier 0xE29D, projectiles 0xDF97.
- observed (A1): the level blocks lie uncompressed in the file to process: the cathedral's plotter in bank 1 at 0xED3F, the driving one in bank 6 at 0xD43B (wide 0xCFA2). In the recording's start state the same blocks sit in other banks and offsets (the game rotates blocks through the banks when a level is brought in): bytes patched in the stored blocks travel with them.

## Patch plan (STANDARD 4-5)
- Routine 0xDED2: figure plotter. Evidence: 0xDFAD LD (DE),A
- Routine 0xE0DE: figure plotter. Evidence: 0xE1E1 LD (DE),A
- Routine 0xDA4C: figure plotter. Evidence: 0xDA9E LD (DE),A
- Routine 0xDB23: pixel plotter. Evidence: 0xDB72 LD (HL),A
- Routine 0xDD8A: screen copier. Evidence: 0xDDAD PUSH BC
- Routine 0x5F6F: screen copier. Evidence: 0x5FE1 LD (HL),A
- Routine 0x60CA: rectangle filler. Evidence: 0x60D6 LDIR
- Routine 0x60A1: attribute writer. Evidence: 0x60AB LD (HL),A
- Routine notes:
  - 0xDED2 draws a part as stored, 0xE0DE mirrored (bytes through a table); 0xDECF JP C,0xE0DE only chooses. Callers of 0xDECF: 0xD857, 0xD86B, 0xD87F (JP; the player's three layers), 0xD04E, 0xD06F (object slots). Callers of 0xDED2 past the choice: 0xE81C, 0xE830 (JP C), 0xE874, 0xE8AF (JP): level objects, not run in frames 1-5000. So the hooks go at the two bodies (0xDED2 and 0xE0DE, both `7A 87 96`), never at 0xDECF.
  - At entry: D = y (2-line steps: top line = 2 * D - (HL)), E = x in 4-pixel steps (its low bit chooses the next table page, the graphic already shifted by 4), HL = part record (pages 0x67 / 0x68 player, 0x7C / 0x7D objects): [y offset][x offset][graphic word]; graphic = [rows][width] then (mask, data) pairs, even rows left to right, odd rows right to left. Clip: lines 0-127, columns 0-26; a top clip is rounded to an even row count (0xDEED AND 254).
  - Callers keep nothing from the plotter: each reloads or pops DE and HL after it; IY (the slot) must stay. It is DI from 0xDF92 and nothing enables interrupts before 0xCE1F.
  - 0xDA4C: 10 records of 4 bytes at 0xCB1A (first two the player's batarangs, eight enemy shots), 2 bytes wide, rows from the graphic at the table 0xDA96 points to; a record value 0xFE goes to 0xDA2F, a spark drawn as a part through 0xD044.
  - 0xDB23: the grapple rope, single pixels ORed into the buffer before the player is drawn.
- Design (as built): levels 1 and 5, the two platform levels; levels 2, 3 and 4 run exactly as in the original. The stores of the three drawers (part as stored, part mirrored, shot) are NOPs: the drawers run on with their own R and registers, the back buffer keeps the scenery. Hooks at the drawers' entries turn each part and shot into 16x16 4-bit pieces, made at build time from the snapshot's own pictures (black drawing, light inside in the kind's one fixed colour, 1-pixel outline), in draw order, later in front; a 128-slot pattern cache never touches a slot on show. The view builder and the copier stay at the game's speed: they are also the noise generator.
- Hooks (as built), level 1; level 5 the same 0x4FD higher (its stored block, found by content, carries them; the game's own level routine 0x620B swaps the blocks byte for byte): parts 0xDED2, 0xE0DE; the drawers' common end 0xE024; shots 0xDA82; the copy 0xDD8A, and 0xDE9B only while a finished list waits for the beam. In every level: the reveal 0x5F6F, its piece loop 0x5FD7 (only while sprites are on show), its end 0x5FFB; the clearing of the cells 0x6089.
- Beam: a pass's sprites change in one burst while the beam is outside lines 8-135: at the copy's start, or at one of its eight bands; the verify counts every sprite write inside those lines as a fault (none in 9,422 passes).
- Drawing places (every writer of the screen or buffer over frames 1-12700 and 33500-50443): 0xDA9E-0xDAB4 shots: sprite. 0xDFAD-0xE016 parts as stored: sprite. 0xE1D1-0xE253 parts mirrored: sprite. 0xDB72 the rope: stays. 0xDC9C-0xDD45 view builder: stays. 0xDDAD-0xDE7C copier: stays. 0x5FDD-0x5FE1 reveal: stays, sprites follow it. 0x6096, 0x60D2 buffer fills: stay. 0x60AB cells of the play area: stays. 0xCE76 and 0xD36B text into the buffer: stay. 0x5E40, 0x5EFD, 0x5F26, 0x6140 panel: stay. The variant 0xE033-0xE0DD (a figure melting in noise) is called by nothing in either level.
- Event menu, level card: no figure. Event first view: Batman alone, drawn by 0xD838 from 0xCE08, comes with the reveal's pieces. Event lost life, game over, level end: figures stay to the reveal and go with its pieces. Event pause: figures stay (0x6061 waits for a key, nothing is drawn). Event ending: as a level end, then text only.
- Hide 0x5F6F: the original keeps its figures +64 frames (random keys): they go here piece by piece with the view, and so do the sprites: a Layer 2 cover takes each 4 x 4 piece in the same turn of the loop
- Hide 0x5FFB: the original keeps its figures +0 frames (random keys)
- Hide 0x6089: the original keeps its figures +0 frames (keys I, K, M, C together: the game's own level skip, the only way here with figures on show)
- First picture of a level: 0xCE08 (level 5: 0xD2FD) draws Batman and 0x5F6F reveals the view in random 4 x 4 pieces. His sprites are on show from the reveal's start behind a Layer 2 copy of what the screen shows there (the level card); each piece the game copies takes its piece of that cover away.
- Pace: 3 frames a pass, held by HALT. The silent drawers run at 28 MHz; the time won (a table by width, fitted to 2,070 simulated drawings) less the hooks' own time is spent before the copy, so the copy begins when the original's does: 144 T later on average over 9,422 passes (least -2,659, most 5,336); no pass takes a frame more. A reveal: at most 1 frame out of step in 64.
- Memory: 7FFD keeps ROM 0 selected in play and the game runs no ROM: hook code in alt ROM image 0 (0x2800-0x34D2; pages 24-25), state page 21 at MMU slot 2 inside a hook with interrupts off, picture lists 26-27, patterns 28-43, Layer 2 cover 44-49. Start-up tail 0x6271 (a loader's code that never runs; read or written by nothing in the whole recording). SP of a drawer is kept at 0xE040, inside the uncalled variant.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xE877 LD A,R, right after a figure plot at 0xE874); patch.display-atomic-switch (hook.updates_visible_image true: one screen bank, the commit at 0xDD8A sets the shown sprites in one burst, patterns first); optimise.pattern-cache (working set: 3 to 14 plots a pass, Robocop's 128-pattern cache held its 14). Rejected: patch.scratch-redirect (the plotter's code is in the slot of its buffer); patch.timed-side-effect-replay (the copier keeps its own sound); patch.xor-overlay-keep-ula (composition is AND mask, OR data: 0xDFAB AND L, 0xDFAC OR H).
- Blitter evaluation: CPU: 11 bytes a frame on average (2,432 pieces over 28,266 frames of play), at most 1,536 a pass of 3 frames, in blocks of 128 (one 16x16 piece, 2,700 T at 28 MHz), plus at most 150 attribute bytes in one burst: below the crossover. The one large fill, 40 KB of Layer 2 after a view has gone (0.4 frame, no figure on show, the next view not begun), happens once a level: a DMA fill would save 0.3 frame there, not worth a second path.
- Visible-colour proof: method: at every pass the colour cells of the build after the pass against the original run without its figures; cells checked 243,177; cells still holding a figure colour 0; cells the original shows a figure in 243,177 (its drawers write no colour cell: every figure is black on the view's one paper).
- See-through effect: no: the survey's candidate 0x5FE1 is the random reveal of a finished picture (0x5F6F), not a figure; every figure is masked (0xDFAB AND L, 0xDFAC OR H)
- Player colour: dark white
- Figure mask: gunman frame all 13,20-24,34 body: his front trouser leg; the game's own mask (0xDFAB AND L over the part record 0x7C04) clears every pixel of it, and it lies inside his drawn lines
- Player figure: not told: Batman stays near the middle while the view scrolls under him, so the frames never show him against known scenery (eight frames tried); he is the figure of the three layers drawn by 0xD838, the Batmobile and Batwing in the driving block
- Figure outline: mask: the game's own mask clears a surround of paper round every part; trimmed to 1 pixel, up, down, left and right only, one fixed colour, dark white; at a joint of two parts the light stays the figure's own
- Colours: the drawing is black in the game and stays black; the light inside a figure gets its kind's one fixed colour: Batman dark white; gunmen as Batman (black drawing, dark white inside; black in the original); shots, bombs, gas bright white; stones and the rope ladder yellow; the Joker bright magenta; acid bright green; rats bright red. The outline is dark white for all. The kind goes by the picture's record number (KIND1, KIND5, KINDS in the engine), never by the screen. All but Batman's and the gunmen's are agent-chosen, provisional.
- Items: drops, splashes, stones, the ladder and shots are sprites with their own fixed colour; no figure routine writes a colour cell, so there are no attribute squares to remove
- Paint: `RECOLOUR`, `COLOURS`, `colour_identity`, `scenery_map` from the first build; `scenery_map` reads the tile map the composer 0xDBA8 uses.
- NXC options: `No figure outlines`; `Player in game colour` (bright cyan, the view's paper).
- Controls: the game's own menu keeps keyboard, Sinclair, Kempston (0x6051 IN A,(31)) and redefined keys; nothing to add.
- Default 1: met: every part and shot in levels 1 and 5 is a sprite, solid inside its mask (60,824 drawings, every pixel compared); levels 2-4 are the original's.
- Default 2: met: scenery, frame, score, time, portrait and text stay on the ULA: buffer and screen equal the original's without its figures at every pass.
- Default 3: met: the game's draw order (player, objects, shots), later in front: the verify lays the figures in that order and compares every sprite pixel.
- Default 4: met: one fixed colour per figure type from the engine's table (KINDS), player dark white; never read from the screen; the drawing itself black as in the game.
- Default 5: met: figures stay as long as the original shows them: they go piece by piece with the reveal at 0x5F6F (off at 0x5FFB), and at 0x6089.
- Design asks: effects, outlines, colour none, unconvertible, items
- Unconvertible: the grapple rope (0xDB23) stays on the ULA in the scenery's colour, behind the figures as drawn. Levels 2 and 4 (Batmobile, Batwing): cars, lamp posts and opaque pieces of buildings go through one depth-sorted list, which needs its own design; left whole as the original. Level 3 (the puzzle) draws no moving figure.
- Clean scenery: not: the play area has one paper and one ink, so no cell shows another colour
- Smooth redesign: hard: the view is built whole every pass from a tile map, 4 pixels a step sideways, 3 frames a pass; the builder doubles as the noise generator
- Scroll: 0xDBA8 (level 5 0xE0A5) builds 27 x 16 cells from 16 x 16 pre-shifted tiles, position words 0xD899 / 0xD89B (0xDD96 / 0xDD98), map rows 48 wide from 0x96E0 (level 5: 22 wide from 0x9580), one update in 3 frames; sound and timing hang on it (OUT 254 by the count table at 0x6118) and on HALT. Writers into the play area and readers: the drawing places above; nothing reads the picture back. Free: Next pages from 50 up; hooks use 21, 24-49.
- Pace start: 20-26:ENTER; 60-66:1; 250-258:ENTER
- Pace keys: P
- Pace pass: 0xCE37
- Look moment 1: (build 00f5f9dd) the same place as the original; Batman stands before the brick wall, black with dark white lines all round, clearer on the striped door than in the original; the gunman under the ladder yellow and solid, some steps left of the original's (the game moves him by chance); scenery, score and portrait as the original's
- Look moment 2: (build 00f5f9dd) the same place, Batman alone in the same pose, whole, nothing left where the gunman was
- Look moment 3: (build 00f5f9dd) as moment 2; the gunman comes in at the left edge, cut there as in the original, yellow with a dark white line round him
- Look moment 4: (build 00f5f9dd) as moment 3; the gunman turned to the left, solid beside the ladder, his gun in his own colour; Batman unchanged, scenery and panel the original's
- Look, held key K (build 00f5f9dd): item c fails, "2 outline colours", frame 1459, first pixel (199, 132): the gunman before the striped door, his legs (0xABC6) and his chest with the gun (0xAFD0), both mirrored; key P: passes. In level 5 (skip keys, pass 0xD32C) P passes; O fails item c at two moments: a gunman's legs (0xA95C) and chest (0xB038).
- That finding is false: the second colour is the black drawing of the game itself (its edge at the joints of two parts, the muzzle, the trousers' own line). All 102 black pixels at K and all 115 at O are ink of these four graphics, pixel for pixel, and in all 337 pictures of both levels no black pixel is anything but the game's ink.
- The added line has one colour, dark white, in every picture. With the game's own ink known to the look, K passes and so do the legs at O; the chest at O is cut by the right edge of the play area, which that comparison cannot match: its ink was compared by hand.
- Open, small (build 00f5f9dd): three acid pictures (0xA24C, 0xA3A6, 0xA492) keep 6 corner pixels of the line at their side edge, and one picture of a gunman (0xB4E0) one more, with two line pixels in body colour. Found by comparing all pictures; no look moment shows them.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 2 of 10 figure(s), never read at any moment (first frame 559 (build frame 558) at (32, 128): the edge's colour also goes on inside at 75 % of the places); the outline of 1 black figure(s) beside outlined ones (first frame 559 (build frame 558) at (108, 50)): a black outline would look the same: look; d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 259, (114, 100): look there); h not judged: the gaps of 2 of 4 figure(s), never told from the scenery in the sprite's place and pose (first frame 559 (build frame 558) at (32, 103)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [local: a colour chosen to tell enemies apart] failed: the gunmen got a yellow body; they are black in the original and are now drawn as Batman is.
- [local: recording-start state of a multiload 128K game, one title only] worked: the 131 executed bytes differing from the menu-time dump were operands the game writes itself; reading each run against the self-modified list showed no trainer, so the recording was kept with a `- Snapshot code:` line.
- [local: one title's recording dropped by the runner, reported to the toolkit's fault list] failed: bulk mode drops a person's recording for any executed byte that differs from the file to process, including the game's own self-modified operands when the dump and the recording start at different moments; cost one dropped survey and about 40 minutes.
- [local: how this game was matched to a finished one; no shared file lists engines by shape] worked: the buffer address, the band layout and the part record were compared with the notes of finished back-buffer games; Robocop has all three, which gave the build plan without a feasibility study.
- [local: this game's drawer has two entries 3 bytes apart] failed: the survey named one figure plotter entry (0xDECF) but four more calls enter 3 bytes later (0xDED2); a hook at the first entry would have left level objects on the ULA. Sign: the entry is a conditional jump and nothing else.
- [kb lesson.buffer-reveal-shows-figures-outside-commits] failed: the design switched the sprites off at the reveal 0x5F6F, where the original's figures go piece by piece over 64 frames; the build takes sprites off only when the last piece has gone. Found before the first hook by standing still until a life was lost.
- [local: the shared lesson on NOP stores is at its evidence limit] worked: 32 stores of three drawers are NOPs in both level blocks; no R model, no scratch page and no time model for the drawers was needed.
- [local: one more case of the lesson on fast drawing and lost time; its card already holds its six cases] failed: with the hooks' time simply added the copy began about 5,000 T late, and in single emulator frames the lower scenery was torn in 11 of 701; now the drawers run at 28 MHz and the time won is spent before the copy.
- [local: parts of this game end at a joint, its outlines too] failed: the look (precheck, twice) found two outline colours round a gun and outline pixels in a belt: light at a part's own top line belongs to the outline when its run ends outside the figure, to the body when it lies between two pieces of the drawing; the pictures of single parts had looked right.
- [local: one byte of this game's mirror table] worked: checking the decoded pictures against the game's own drawer showed one wrong byte in its mirror table (0x3A gives 0x4C, not 0x5C): one pixel missing in some mirrored figures of the original; the sprites have it.

## Friction
- reuse: [none: nothing built this stage]
- retries: [none: no counted attempt was lost]
- environment: [none: the toolkit runs under its own virtual environment, no workaround]
- hand-rolled: [local: one-off probe of this game's menu keys] start-key and control tests done with a small script over nexclash.pacerun; no runner command tries keys from a menu snapshot.
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.preserve-r: used (each hook sets R to the original's; equal in every pass)
- patch.display-atomic-switch: used (one burst outside the play area's lines)
- optimise.pattern-cache: used (2,432 pieces sent for 60,824 drawings, at most 12 a pass)

## Lesson use
- lesson.back-buffer-128k-multiload-nex: used, the three level blocks were compared
- lesson.back-buffer-displayed-frame: used, sprites are committed at the copy, not at the plot

## Stage log
- 2026-12-26 1.1: the Joker's men black, as in the original.
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (plotters, level blocks, pace and buffer readers read; nothing built).
- 2026-12-23 stage B1 (hooks, engine, sites; levels 1 and 5): see Patch plan.
- 2026-12-23 stage B2, passed at the first counted check (build 00f5f9dd); before it, the free look found a gap line and outline pixels in a body colour.
