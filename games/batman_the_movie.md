# batman_the_movie (128K, Ocean 1989 flip-screen and driving action game)

## Next session
Stage: A1 (design) done; B1 (build) open. Inputs: batman_the_movie.z80 (the recording's start state) sha256 45516e4c4281, batman_the_movie.rzx sha256 b63ea83e03e1 (50443 frames; the first 15000 surveyed), file to process md5 74d842ce22966e2ed66084c99c65ab51. Start with: `python tools/runner.py -d FOLDER next` (stage B1), then `grep -n '^def ' nexclash/robocop.py` (the nearest engine) and the Design lines of the Patch plan.

## Snapshot and start (0b)
128K; recording start PC 0x5F9F, IM 2, DI, I = 0xEE, SP 0xEFEA, border 0, 7FFD = 0x00 (ROM 0, bank 0). The file to process is a menu-time snapshot. Plain: batman_the_movie.nex, tail 0x6271 (128 bytes untouched over the replay); 0x5B00-0x5BFF kept (112 bytes read there); boot not simulated (128K).
- Keys from the file to process (tested, SkoolKit simulator, 7FFD paged, 48K frame timing): ENTER (title), 1 (keyboard), then ENTER at the level card; first game pass about 70 frames later. Without the second ENTER no game pass by frame 900.
- In play (tested): K and L change the player's X word 0xD899, A changes the player's part frames, SPACE adds sprite draws (fire). Up/jump key not identified.
- Start-state warnings (survey): ROM 0 (128K editor) selected: the Next has no ROM 0 image for the patched build (alt ROM image 0 is not filled) - run to a point where the game selects ROM 1. Handled by: not yet (stage 1): boot from a point where the game has ROM 1 paged, or prove it never reads ROM.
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
- Design: Robocop's build moved onto this game's sites. Each part and shot is logged (graphic, place, mirrored, slot kind) and its draw into the buffer is left out; the commit at the copier's entry (0xCE52 CALL 0xDD8A) turns the log into 16x16 4-bit sprites from a 128-pattern cache, in plot order, later in front; clip window x 16-231, y 8-135. The composer 0xDBA8 redraws the whole buffer each pass, so nothing has to be erased. What differs from Robocop: no scratch page (the plotter's code and the stack share MMU slot 7 with the buffer, so the draw is skipped, not redirected); two plotter bodies in three level blocks at different addresses; sound comes from the copier (0xDE8F OUT (254) and 0xDE0F), which therefore stays as it is.
- Hooks (for B1), level 1 / driving and Batwing / cathedral: part log 0xDED2, 0xE0DE / 0xD7C8 and wide 0xD32F / 0xE3CF, 0xE5DB; shots 0xDA82 (Y in A, E = column, table operand at 0xDA96) / 0xDFA4 area / 0xDF7F; commit 0xDD8A / 0xCDD1 and 0xDD9B / 0xE287; hide all sprites at 0x60C7, 0x60CA and 0x5F6F (low memory, one copy for every level). Every level-block site is patched in the stored block too (bank 1, bank 6), found by content, original bytes checked.
- First picture of a level: 0xCE08 CALL 0xD838 draws the player into the buffer and 0x5F6F reveals it in random 4x4 pieces. That one call sets a flag that lets the original plotter run, so the reveal looks as before; the first commit replaces it with sprites.
- Pace: 3 frames a pass, held by HALT. Work saved by not drawing would let some passes finish in 2 frames, so each log hook runs at 28 MHz and then waits until the original draw's time (rows * width model, measured in the simulator) has passed; the commit does its work inside the copier's own time (copier at 28 MHz, padded to its original time as Robocop's blit, its OUT (254) spacing kept: else the copier stays at 3.5 MHz and the commit takes its time out of the draws' credit). Target 1.00, minimum 0.96.
- Memory: 7FFD keeps ROM 0 selected in play and the game's code never runs ROM, so hook code goes into alt ROM image 0 as in Robocop (this also settles the start-state warning); hook data page at MMU slot 2 while a hook runs (interrupts are off there; the handler itself reads slot 2); start-up tail 0x6271-0x6379 (265 bytes untouched in frames 1-15000; recheck over the whole recording). Stack: SP near 0xEFE8, at least 20 bytes below it are used by the game itself.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0xE877 LD A,R, right after a figure plot at 0xE874); patch.display-atomic-switch (hook.updates_visible_image true: one screen bank, the commit at 0xDD8A sets the shown sprites in one burst, patterns first); optimise.pattern-cache (working set: 3 to 14 plots a pass, Robocop's 128-pattern cache held its 14). Rejected: patch.scratch-redirect (the plotter's code is in the slot of its buffer); patch.timed-side-effect-replay (the copier keeps its own sound); patch.xor-overlay-keep-ula (composition is AND mask, OR data: 0xDFAB AND L, 0xDFAC OR H).
- Blitter evaluation: not used because no large block moves: patterns are at most 128 bytes each and only on a cache miss, the screen copy stays the game's own stack copier; plain CPU output is within the budget as in Robocop, so no DDMA and no fallback path. B1 measures it again if uploads in the driving level exceed 40 patterns a pass.
- See-through effect: no: the survey's candidate 0x5FE1 is the random reveal of a finished picture (0x5F6F), not a figure; every figure is masked (0xDFAB AND L, 0xDFAC OR H)
- Player colour: dark white
- Player figure: not told: Batman stays near the middle while the view scrolls under him, so the frames never show him against known scenery (eight frames tried); he is the figure of the three layers drawn by 0xD838, the Batmobile and Batwing in the driving block
- Figure outline: mask: the game's own mask clears a surround of paper round every part; trimmed to 1 pixel, up, down, left and right only, one fixed colour, dark white
- Colours: the graphics are drawn in black ink on the zone's light paper in the works and the cathedral, in light ink on black in the driving levels. Dark pixels stay black; the light pixels of a figure's body get its fixed colour: Batman, his vehicles and batarangs dark white; gunmen and other walking enemies bright yellow; shots, bombs and sparks bright white; other level objects yellow; street vehicles and balloons bright cyan. All are colours the original shows. The table goes by plotter caller and the slot's kind byte (IY+0), one entry each, in one place of the hooks for painting.
- Items: shots, sparks and objects are sprites with their own fixed colour; no figure routine writes an attribute, so there are no attribute squares to remove
- Paint: `RECOLOUR`, `COLOURS`, `colour_identity`, `scenery_map` from the first build; `scenery_map` reads the tile map the composer 0xDBA8 uses.
- NXC options: `No figure outlines`; `Player in game colour`.
- Controls: the game's own menu keeps keyboard, Sinclair, Kempston (0x6051 IN A,(31)) and redefined keys; nothing to add.
- Default 1: planned: every part and shot from all plotter bodies in the three level blocks becomes a sprite, solid inside its mask.
- Default 2: planned: scenery, frame, score, time, portrait and text stay on the ULA.
- Default 3: planned: the game's draw order (player, objects, shots), later in front.
- Default 4: planned: one fixed colour per figure type from the hooks' table, player dark white; dark pixels black.
- Default 5: planned: sprites off at every fill and reveal (0x60C7, 0x60CA, 0x5F6F), so in menus, level cards and the end of a life.
- Design asks: effects, outlines, colour none, unconvertible, items
- Unconvertible: the grapple rope (0xDB23) stays on the ULA in the scenery's colour, behind the player as drawn; the cave puzzle between the driving levels draws no figure and stays as it is; the four 0xDED2 callers of level objects and the cathedral's boss are hooked but not proven until the recording reaches them.
- Pace start: 20-26:ENTER; 60-66:1; 140-146:ENTER
- Pace keys: K
- Pace pass: 0xCE37
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: recording-start state of a multiload 128K game, one title only] worked: the 131 executed bytes differing from the menu-time dump were operands the game writes itself; reading each run against the self-modified list showed no trainer, so the recording was kept with a `- Snapshot code:` line.
- [tool tools/runner.py] failed: bulk mode drops a person's recording for any executed byte that differs from the file to process, including the game's own self-modified operands when the dump and the recording start at different moments; cost one dropped survey and about 40 minutes.
- [local: how this game was matched to a finished one; no shared file lists engines by shape] worked: the buffer address, the band layout and the part record were compared with the notes of finished back-buffer games; Robocop has all three, which gave the build plan without a feasibility study. The survey's code fingerprint said "no routine resembles a game".
- [kb] failed: the survey named one figure plotter entry (0xDECF) but four more calls enter 3 bytes later (0xDED2); a hook at the first entry would have left level objects on the ULA. Sign: the entry is a conditional jump and nothing else.

## Friction
- reuse: [none: nothing built this stage]
- retries: [none: no counted attempt was lost]
- environment: [none: the toolkit runs under its own virtual environment, no workaround]
- hand-rolled: [local: one-off probe of this game's menu keys] start-key and control tests done with a small script over nexclash.pacerun; no runner command tries keys from a menu snapshot.
- scratch: [none: scratch scripts dropped]

## Technique use
- patch.preserve-r: planned (R read at 0xE877)
- patch.display-atomic-switch: planned (one screen bank)
- optimise.pattern-cache: planned (3 to 14 plots a pass)

## Lesson use
- lesson.back-buffer-128k-multiload-nex: used, the three level blocks were compared
- lesson.back-buffer-displayed-frame: used, sprites are committed at the copy, not at the plot

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (plotters, level blocks, pace and buffer readers read; nothing built).
