# sir_lancelot (48K, Sir Lancelot: platform game with climbing, items, 16x16 XOR figures)

Techniques: `patch.xor-overlay-keep-ula`, `detect.gameplay-screen-readers`, `patch.tail-restore`

## Next session
Version 1.1 (2026-12-25): the original's speed, see "1.1"; owed: a board test.
Round 2 built (2026-12-13, builder): the attribute shadow is in the engine; full verify over the whole recording (48,188 frames) PASSED, see "Round 2 build result". Draft PR 522 stays a draft; the owner decides about merge.
Built from the design in "Round 2: attribute shadow (design)": hidden colour map at 0xD800 (visible map | 0x8000), one cell-address hook at 0x60B7 (A and flags kept), seven dual-store hooks plus the unreached death flash (0x5CC9), one copy at start-up. The visible map holds scenery colours only; the painter's figure colours go to the hidden map.
Stage: 3 done on the draft branch (engine, hooks, record, verify over 48,188 frames, 113,094 figure hooks, 363,191 cell-address calls); stamped on the branch only.
Inputs: game snapshot (md5 1432a6fb752b) and one human recording of 48,188 frames, staged in the reference folder as sir_lancelot.
Open: the not-covered list below; the first owner play on hardware.

## Snapshot and start (0b)
48K. PC 0x03D6 is in the ROM beeper routine (game sound call), not a BASIC loader: the game is running, loader_snapshot false. IM 1, DI, I 0x3F, SP 0x5BF3 (printer buffer), border 0. Plain game.nex boots in simulation OK; WARNING stack in the printer buffer, and 26 bytes of 0x5B00-0x5BFF are read before the game writes them: the build needs keep_printer_buffer and a tail elsewhere.

## Suitability and coverage (stage 0)
Moving figures yes: pixel memory redrawn through 93% of the 100 seconds analysed (preview: Lancelot, guards, flying creatures, ladders, items collected). Human recording. GATE: CHECK with 2 unreached CALL sites: 0x67B3 (calls 0x65FE, an 8-byte cell store used for the item and HUD row, y 136-159: a text/HUD printer, note only) and 0x661B (calls 0x606D, the screen clear at a new game: not a figure plotter). No desync WARNING. Exit met: yes (only non-figure sites unreached, no desync).

## Observations (basis; scope: this recording)
- observed: the one plotter 0x6096 writes 93% of the pixel bytes: XOR of a 2-byte row of the figure data into the screen (LD A,(DE); XOR (HL); LD (DE),A, next byte, then next pixel row with the Spectrum line-step logic). Entries 0x6081 (one 16-row sprite XOR, CALL sites 0x6083) and 0x6089 (two sprites, EXX, sites 0x608B, 0x608F) are 16 rows by 2 bytes; sprite data read from 0x6940-0x697F, 0x69C0-0x6AFF, 0x6B80-0x6BBF (read-only, no writer in the first 1500 frames).
- observed: 0x6114 compares screen bytes with sprite bytes (AND (HL); CP (HL); RET NZ) 16 rows: a pixel-overlap test of the screen against a sprite, so gameplay reads figure pixels.
- observed: 0x615D paints attribute cells under a figure (4 cells, 6 when the lower bits of IX+4 are set) with colour from 0x5BB1, skipping attributes 0x46 and ones whose low six bits are 0x96; it reads each attribute before writing. Callers 0x6143-0x6159 and 0x612A/0x6136.
- observed: 0x65FE stores 8 bytes (copy, not XOR) with 0x6611 setting the cell attribute: 10865 calls in y 136-159 (HUD rows), 0x6607 is a XOR 8-byte store (0x65B3). 0x606D clears screen and sets attributes.
- observed: interrupts off, none accepted; nothing syncs the game to the frame.
- inferred: the figures are XOR-drawn and erased in place, with the player and guards through 0x6083/0x608B; background tiles are drawn once per room by 0x65FE/0x6607.
- unknown: render.paints_figure_attributes, gameplay reads figure attributes, game reads R, hook page slot free, back buffer (none seen), second-plotter callers past the recording.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor measured yes from the survey; design.figures_in_front to be settled by the question; the collision test reads figure pixels, so the ULA writes stay).
- Chosen: patch.pace-limiter (no frame sync, hook time changes speed; hook.faster_than_original to probe in stage 2).
- Chosen: detect.pacing-structure (interrupts off, nothing syncs the game; to probe in stage 2 which loop sets the speed).
- Rejected: patch.xor-shadow (the collision routine 0x6114 reads screen pixels: screen.gameplay_reads_figure_pixels is observed in the code, to confirm by probe).
- Rejected: patch.scratch-redirect (no back buffer seen; the plotter writes the screen directly).
- Rejected: patch.ink-rectangle-sprites and patch.attribute-shadow (deferred: paints_figure_attributes and gameplay reads attributes to probe in stage 2; 0x615D reads attributes so both look doubtful).
- Blitter evaluation: not evaluated in this conversion (the notes record no blitter costing; hook cost is a CPU-side model) (docs/DDMA.md).

## Feasibility (3d, summary)
Pacing: interrupts off, nothing syncs the game, so any hook time slows the game: pace limiter with the speed line measured; the pacing loop is not found yet. Measured: plotter 0x6096 at 88 T median per row, about 758k row calls in 5001 frames (about 150 per frame, many figures). Not measured: R reads, free hook memory (0x5B00 buffer is in use; 0x7E3D-0xBFFF and 0xC000 up are untouched in the recording), collision test dependence. Stage 2 must probe first: the collision routine's effect on gameplay (virtual read), the attribute painter 0x615D, and the pace source. Difficulty 3: unknown engine with one XOR plotter, pacing unmeasured, attribute painting unknown, 48K printer buffer in use.

## Design question (stage 1)
Drafted, not sent; the owner's Defaults of 2026-12-10 answered it (see Decisions). Open from it: pickups and lives figures, menus and message windows, later rooms.

## Decisions (stage 2-3)
- Design answers used: the owner's "Defaults" of 2026-12-10: every moving figure a sprite (Lancelot, four guard records, the lives row), scenery, HUD, score and text on the ULA, depth the game's own (sprites over the XOR pixels the game keeps), one colour per figure type, sprites off after a screen clear.
- Colours: each figure takes the colour the game's own painter just used (record byte 6 / the player's 7): Lancelot white (7), guards their record colours (2 red, 6 yellow), lives row yellow (6); BRIGHT carried. The game keeps painting the attribute cells (readable against the scenery as in the original).
- The attribute painter (0x615D) is KEPT. The game reads painted cells back (figure against figure compare in 0x5F93 against colour 0x5BB1, bit tests in 0x6411, the room-clear LDIR), so skipping it changes gameplay; a real clash removal needs patch.attribute-shadow over about 12 reader and 14 writer sites. Not built: the sprites sit exactly on the game's own figures, with the game's own attribute halo.
- Stateless hooks in alt ROM image 1: at the mover's commit (SET 0,(IY+10) displaced) a sprite per figure (id from the record IX; lives from the loop counter on the stack), at the room clear all sprites hidden. 28 MHz inside, the caller's speed back; stack use 16 bytes below SP (limit 24, measured).
- Tail: the game reads 0x5BB5 and more below the stack before writing them (found by the ROM-path check, frame 249), so the converter's place below SP is wrong; the tail goes to 0x5B00 and is put back from the alt ROM before the game starts (patch.tail-restore, printer buffer kept by the stub).
- R: the game reads R once (0x5DAE, a random value), the hooks change R, so the game's random numbers differ from the original's; nothing else reads R.

## Not covered (checked on the first 5,001 frames of the recording; the verify checks mover calls only)
- Player death / blast sequence (callers 0x5CDC, 0x5D2C of the plotter, SET 7,(IY+0)): figures drawn there stay on the ULA only.
- Title and end screens (callers 0x66D1, 0x66DA of the plotter: figures at 0x50C4 / 0x50DB), the new-game screen clear (0x661B), the HUD cell printer 0x67B3.
- Colour map: the death flash (0x5CC9, 0x5CCB) was never reached by the recording; its dual store is proved by unit cases only (every cell). A path that reads a cell through a literal 0x5800 address would see the visible map: the static scan found none and 6,046 propagation episodes saw none, but only paths run by the recording are proved. Five episodes ended without a verdict (four read R, one still had a cell pointer after 8 returns). The shadow is stale during the title effect (frames up to 244, 243 frames not compared) until the first room clear; the game does not read it there.
- Menus, pause and message windows: none seen; sprites are hidden only at the room clear, so a window drawn over the play area without one is NOT handled.
- Rooms and creature types past the recording; more than three screen clears; hardware (JNext or board) play.

## Round 2: attribute shadow (design)
Owner decision 2026-12-13: build patch.attribute-shadow. Analyst round: measured over the whole recording (48,188 frames, one pass of the Python simulator with read/write hooks, about 6 min); not built. Method of the general card: patch.attribute-shadow (revision 1, not edited: its Probe and stop steps were enough, so no card rebuild question arose).

### Measured site set (every PC that touched 0x5800-0x5AFF, whole recording)
| Class | PCs (count of accesses) | Address comes from | Redirect |
|---|---|---|---|
| logic read (map) | 5DFB (14,250) 5DFF (3,473) BIT 6; 5F54 5F58 CP vs 5B65; 5FA0 5FA3 5FB1 CP vs 5BB1 (16,070); 6421 6425 6429 642D BIT 7 | CALL 60B1 | none per site: the rebase of 60B1 |
| figure painter | 615D read (457,834), 6169 write (446,153, values 2-7 only) | 613C CALL 60B1 | same rebase; the painter then writes the shadow only |
| room clear | 6077 607C 607E (fill 7, 19,175) | own HL 0x5800 | dual: JP at 6079 |
| wipe | 5D96 (12,288, value 0, rows 0-15) | own HL | dual: JP at 5D96 loop |
| room features | 5FDC 5FDE (value 0x46, 360) | own HL (5FC9-5FD6) | dual: JP at 5FDC loop |
| scenery tile colour | 6618 (149,704; 6611 uses 5BB1) | 60B1 | dual: JP at 6618 |
| flashing marker | 6457 6459 (value 0x96, 2,217) | 60B1 | dual: JP at 6457 |
| item colour cycle | 6494 (49,072, values 0-7) | 60B1 | dual: JP at 6494 |
| title effect | 67E7 67F5 67F9 (frames <= 244 only) | own HL | none: V only (S stale until the first clear, painter first runs at frame 250) |
| death flash (UNREACHED) | 5CC9 5CCB (0x57) | 60B1 | dual: JP at 5CC9 |
Totals: 15 colour reader PCs (11 logic, 1 painter read, clear, 2 title), 12 writer PCs observed (+2 unreached). Class "erase/restore": none exists, the game never gives painted cells back (only the room clear resets them). Copy/scroll: only the title fill (LDIR 67F9) and the clear LDIR. Static scan (CALL 60B1, LD rr,58xx-5Axx, OR $58, LD H,2 + shifts) found the same set plus the unreached 5CC4 and no other attribute address builder; 60B1's `OR $58` (byte 0x60B8) is the only place the attribute high byte is made from a pixel address.
Pixels (no change): readers 6096 609B (plotter read-modify-write), 6114 611A (collision: AND/CP of screen against the new image, 1.72 M reads: this IS the figure-pixel read), 6609 (tile XOR store), 6077 (clear); writers 6098 609D (plotter, 7.3 M), 6601 (tile copy), 660B (tile XOR), 6076/6077 (clear). The figure pixels STAY in the visible bitmap: the collision test needs them there, and the round-1 check already proves each sprite pixel covers every pixel the plotter XORed for that figure (9,043,221 pixels). A figure pixel the original showed is therefore covered by an opaque sprite pixel; where the figure bit is 0 the bitmap shows scenery in its scenery colour. Not drawn to the visible screen: nothing changes there.

### Design
- Shadow S = 0xD800-0xDAFF (= visible map | 0x8000, so V to S is `SET 7,H`). Free: 0x8000-0xFBFF is zero in the snapshot and NEVER read, written or fetched in all 48,188 frames (touched-map pass); the start-up stub is under 0x100 bytes at 0xD000. No Next page, no MMU, no extra cost per access.
- Readers and the painter: 60B1 builds the attribute address from a pixel address and all nine callers use it; built as a hook at 0x60B7 (OR $58 / LD D,A / SET 7,D / RET): A and flags stay the original's, only bit 7 of D is set (the planned one-byte operand patch changed A and flags; see Design changes).
- Scenery writers (dual write, hooks in alt ROM image 1 at the game's speed, no 28 MHz switch): 5D96 loop, 5FDC loop, clear tail 6079 (the 8 bytes LD BC / LD (HL),7 / LDIR / RET: hook fills V then S), 6457 pair, 6494 (with the displaced BIT 1,(IY+10)), 6618 (S via DE, then RES 7,D for V), unreached 5CC9. The displaced bytes are listed in the planned-sites table below.
- Start-up: the setup stub copies V to S once (768 bytes, LDIR) before the game runs. Room clear: both planes filled with 7. Title: V only (see table). Death/blast, later rooms: dual writers cover them if they use the same stores; listed as risks.
- Visible map = what the scenery writers wrote (the original attribute file with every 6169 write dropped). Nothing writes it afterwards, and the game never restores cells behind figures, so no restore case exists.
- Sprite hooks (mover commit 0x610E, clear 0x606D) are untouched: they take the figure colour from the record, not from cells. Start-up tail (0x5B00) untouched. R: the dual-write stubs run extra instructions, so R-derived randomness (read once at 5DAE) differs further; same class as round 1.
- Cost: see Pacing measurement (a model estimate).

### Risks (unchanged by the build; see Not covered)
- Not reached by the recording: death flash (unit tested only), later rooms, other creature types. R-derived randomness differs; pace is a model estimate.

## Round 2 build result
- Colours (one per figure type, the game's own colours, no change by the conversion): Lancelot white (7), guards red (2) and yellow (6) by the record's colour, lives row yellow (6); the visible map no longer carries them.
- Proof 1 (game logic unchanged): shadow == original map at every logic read (578,322 colour reads by the logic and the painter, no mismatch) and at every frame after the first clear (47,855 frames compared; 243 title frames and 90 frames ending inside a hook not compared); the hooks' registers, flags, memory and stack equal the original's at each of 363,191 + 149,704 + 49,072 + 2,217 + 54 + 25 + 768 hook events; game state stays in lockstep because the oracle replays the original's own frames (the patched game is not replayed whole, see Lessons).
- Proof 2 (clash removed): visible cells under a figure holding a figure colour: 0 of 445,469 (the original showed a figure colour in 359,752); visible map == scenery-only map in 48,098 of the frames compared; the scenery-only map is built independently from the original's writes by PC (every write except the painter's store at 0x6169; 446,153 painter stores). The count of visible cells differing from scenery-only in the converted run is 0.
- Proof 3 (unreached writers): static scan found eight writers (seven in the recording; the death flash at 0x5CC9/0x5CCB not, unit tested for every cell, 767 cases); the title effect writes the visible map only (see Not covered).
- Proof 4: selftest --verify --stamp over 48,188 frames, 28 of 28 negative controls caught.

## Pacing measurement
No frame sync, interrupts off: the game runs as fast as it can, so only added time matters. The verify counts the hook time: about 6,400 T at 28 MHz per figure hook (13,140 hooks in the first 6,001 frames; 113,094 in the 48,188 of the recording), about 3 % of the original's 419 M T at the 28 MHz factor 6.5 (a model estimate, no JNext pace run). The hooks only slow the game; no limiter is needed and none is built. Round 2 (colour map hooks): the verify counts 13,234,760 T extra at game speed over the recording (363,191 cell-address hooks about 18 T each, 149,704 tile, 49,072 cycle, 768 wipe, 25 map clears), about 0.4 % of the original's 3.37 G T (48,188 frames of 69,888 T); a model estimate from the simulator, not a JNext pace run. Coverage: the one human recording (48,188 frames).

## Dependency investigation
Screen writers: the plotter (figures and scenery items, XOR), the room clear LDIR, cell printers. The game reads figure pixels (collision test 0x6112) and painted attribute cells (0x5F93, 0x6411, 0x5F54), so every ULA write stays and the painter stays (probe: a virtual attribute plane without painter writes changed 226 cells in 1,500 frames and the compare readers read them). Coverage: the 5,001-frame recording; reads past it inspected only in the disassembly.

## 1.1 (2026-12-25): the original's speed
1.0 ran at 0.960. Nothing syncs the game, so all hook time counted. Now the game's collision test after the plot runs at 28 MHz inside the hook and pays for the sprite upload (0x6112, up to 2,100 T; the hook returns for it). That gave 1.031, so 640 T of waiting follow at the game's speed: JNext 1.009, worst third 1.009.

## Lessons
- [kb lesson.pace-repay-places] worked: the game's collision test after the plot runs at 28 MHz inside the hook and pays for the sprite upload.
- [kb lesson.figure-colour-cells-read-back-as-map: Sir Lancelot reads painted attribute cells as a ladder/wall/figure map] failed: skipping the painter (clash removal) cannot work: probes showed 0x5F93, 0x6411 and 0x5F54 read painted cells and a plane without the painter differed in 226 cells within 1,500 frames. Cost: only the overlay with the painter was built in round 1. Warning sign: 0x615D reads each cell before writing it, and the stage-1 plan already called the shadow doubtful.
- [kb lesson.figure-colour-cells-read-back-as-map: round 1 verified the wrong thing] failed: the overlay-only build passed a full 48,188-frame verify and 8/8 negatives yet kept the clash, because every check compared sprite pixels with what the plotter XORed and none looked at cell colours. Warning sign: a goal (no clash) with no check that can fail on it. Cost: a second round.
- [card patch.tail-restore §Failure lookup] worked: the ROM-path check (frame 249) found the game reading 0x5BB5 and more below the stack before writing them; moving the tail to 0x5B00 and putting it back from the alt ROM before the game starts fixed it. Applies when the snapshot's SP is in the printer buffer.
- [local: stateless hooks at the mover's commit point] worked: one hook at the mover commit (0x610E, displaced SET 0,(IY+10)) sees every figure (sprite id from the record IX, lives from the loop counter on the stack), 16 bytes of stack below SP, and a room clear hides all sprites; the verify compared 9,043,221 sprite pixels with what each mover call XORed in.
- [local: the game reads R once, at 0x5DAE, for a random value] failed: a limit of the hooks, not a fixed fault: they change R, so the game's random numbers differ from the original's; nothing else reads R.
- [doc docs/LEARNING_CAPTURE.md §5. Blocked or held games] process: the draft PR held the notes with the engine; the blocker and lessons of a held game reach main as a documentation-only PR, so the next session does not start from the branch.
- [card patch.attribute-shadow §Use / do not use] worked: the full-recording access census by PC (python simulator, read and write hooks on the colour map, about 6 min) plus a static scan for CALL, LD rr,58xx and OR $58 showed all 11 logic readers and the painter take their cell from one routine (60B1), so one rebase covers them and only 7 scenery writers need a dual store. Applies when a game has a pixel-to-attribute address routine; not when readers compute addresses inline (the estimate of 12 readers and 14 writers assumed per-site work).
- [card patch.attribute-shadow §Did not work when] failed: the one-operand rebase of the cell-address builder is not equivalent: the planned patch of the OR $58 operand (0x58 to 0xD8) changes A and the S and P/V flags the callers see on return (0x5FAE OR H, A out of 0x5DF3 and 0x6411), caught by reading the callers before building. Fix: a 3-byte hook at 0x60B7 keeping A and F and setting only bit 7 of D, about 18 T per call. Warning sign: the plan proved the address, not the registers the routine returns. Cost: one design change before any run.
- [local: the oracle replays the original and runs each hook at its site] worked: the patched game cannot be replayed whole (extra instructions desynchronise the RZX frame count), so each hook site runs the original and the patched machine from the same state to the same resume point and compares registers, memory and writes to both maps; three models (S the hooks' writes, M the visible map, SC the scenery-only map built from the original's writes by PC) checked each frame; 28 negative controls all caught.
- [local: pointer-as-data consumers of the rebased address] worked: bit 7 of D/H reaches later code as data (OR H at 0x5FAE), so 6,046 sampled episodes run the real patched code against the original from a builder call until the routine returns (up to 8 levels, 20,000 instructions); 5 ended without a verdict (4 read R). Not exhaustive: a consumer on a path never run is not proved.
- [local: the title effect writes the visible map only] failed: it stores through its own HL (frames up to 244), so the shadow is stale until the first room clear; 243 frames cannot be compared with the original map and are counted as not compared. Sign: the first quick run flagged 51 frames until the pending clear was modelled.
- [local: sjasmplus -D substitutes text, so a name that is a prefix of another breaks] process: HW_ATTR inside HW_ATTR_SIZE became 0x5800_SIZE; sizes and the shadow address come from site values, never a literal.
- [local: unit cases must model the original's walk] process: random feature-loop cases ran off the map because INC L wraps inside its page; 14 'failures' were cases the game never builds. Compute the cells the original stores and skip those outside the map.

## Design changes
- The stage-1 plan listed patch.attribute-shadow as deferred and doubtful; the stage-2 probes confirmed that the painted cells are read, so the build is the overlay with the painter kept and the clash is not removed. The tail place also changed (below SP to 0x5B00 with a restore) after the first verify.
- Round 2 (2026-12-13): the owner chose to build patch.attribute-shadow; the measured set is smaller than the 12 readers and 14 writers estimated (one rebase patch plus 7 dual-store sites, 15 reader and 12 writer PCs observed). Warning sign that the overlay-only plan was partial: Decisions already said the halo stays.
- Round 2 build: the builder rebase became a hook, not an operand byte (A and the flags S, P/V changed after the builder returned; callers consume them). The sites table gained eight code sites and value sites (shadow, count, readers); the proof gained the propagation episodes for pointer consumers that the design's plan did not list. Warning sign: the plan's equivalence claim covered the address, not the registers the routine returns.

## Friction
- reuse: [local: round 2 did not start from tools/probes/cell_writers.py] the first census was hand-written, then found to repeat it except read counting by PC; check tools/probes first next time
- retries: [local: round 2: one retry of cause design-change (builder rebase became a hook) and one of verifier-mistake (unit cases outside the map); stage 3: one verifier-mistake] an earlier full verify run was stopped and started again after literal fixes; the first verify also found the start-up tail read before write (below SP), fixed by the tail restore
- environment: [none: no environment lesson]
- hand-rolled: [none: disassembly with sna2skool only]
- scratch: [local: round 2 wrote throwaway census scripts (access by PC, touched map) and verify drivers in the scratch folder] not kept as probes: tools/probes/cell_writers.py and rzx_census.py already cover the writer and PC questions; the read-by-PC and touched-map parts are about 25 lines each and are described in the Lessons

## Technique use
- patch.xor-overlay-keep-ula: helped: every ULA write kept, sprites over it, per-figure XOR truth from the plotter's own writes
- detect.gameplay-screen-readers: helped: showed the game reads figure pixels and painted cells, so the painter stays
- patch.attribute-shadow: helped: one cell-address hook rebases 9 callers (11 logic readers and the painter), 7 dual-store writer hooks, one start-up copy; the visible map keeps scenery only (0 cells under a figure with a figure colour; the original showed one in 359,752 of 445,469 cases); see the Lessons for what did not work (operand rebase) and the proof model
- patch.tail-restore: helped: the converter's place below SP is read before it is written (frame 249); the restore fixed it

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 18 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 20 tool calls.
- 2026-12-12 stage 3 (engine, hooks, record, verify): about 3 h, about 120 tool calls, 1 retry (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage round 2 (attribute shadow built: hidden colour map, cell-address hook, 7 dual-store hooks, oracle with 28 negatives; full verify 48,188 frames passed and stamped): about 6 h, about 150 tool calls, 2 retries (design-change, verifier-mistake), survey skipped: kb entry updated with kb add on the original survey folder (outcome converted).
