# sir_lancelot (48K, Sir Lancelot: platform game with climbing, items, 16x16 XOR figures)

Techniques: `patch.xor-overlay-keep-ula`, `detect.gameplay-screen-readers`, `patch.tail-restore`

## Next session
HELD (2026-12-13): the engine, hooks and record of draft PR 522 are not merged; this file, the sites table and the cost sidecar land alone so the analysis is kept.
BLOCKER: the game reads back the attribute cells its own figure painter writes, as a map. Reads: the figure-against-figure compare in 0x5F93 (against colour 0x5BB1), the bit tests in 0x6411 (ladders, walls, bright), 0x5F54, and the room-clear LDIR; about 12 reader and 14 writer sites in all. Measured: a virtual attribute plane that does not take the painter's writes (painter 0x615D skipped) differed from the real one in 226 cells within 1,500 frames, and the compare readers read those cells; the other probes (ladder, wall and bright tests) read painted cells too. Pixel reads are separate: the collision test 0x6114 compares screen pixels with sprite bytes, so every pixel write must stay as well. Why it blocks: skipping the painter changes play, so the plain overlay design can only keep the painter, and then the attribute clash stays (the sprites sit on the game's own coloured halo); an XOR shadow and a back buffer do not fit either (no back buffer, pixels are read).
Candidate design: patch.attribute-shadow, a hidden copy of the colour map: suppress the painter's stores, keep the painted colours in hook state, and hook every attribute reader so it sees the painted value (about 12 reader and 14 writer sites); the sprites are already built and verified on the draft PR.
Owner decision (2026-12-13): build the attribute shadow (patch.attribute-shadow); the overlay-only engine of PR 522 is the verified base. Round 2 (analyst): measured site set and design in "## Round 2: attribute shadow (design)"; the builder implements it.
Round 2 (design, 2026-12-13): done, see "Round 2: attribute shadow (design)"; the builder implements it from the planned-sites table and proof plan.
Stage: 3 done on the draft branch (engine, hooks, record, verify passed on 48,188 frames, 113,094 figure hooks); not stamped in main.
Inputs: game snapshot (md5 1432a6fb752b) and one human recording of 48,188 frames, staged in the reference folder as sir_lancelot.
Open: owner decision above; the not-covered list below; the pace is a model estimate, not a measured run.

## Snapshot and start (0b)
48K. PC 0x03D6 is in the ROM beeper routine (game sound call), not a BASIC loader: the game is running, loader_snapshot false. IM 1, DI, I 0x3F, SP 0x5BF3 (printer buffer), border 0. Plain game.nex boots in simulation OK; WARNING stack in the printer buffer, and 26 bytes of 0x5B00-0x5BFF are read before the game writes them: the build needs keep_printer_buffer and a tail elsewhere.

## Suitability and coverage (stage 0)
Moving figures yes: pixel memory redrawn through 93% of the 100 seconds analysed (preview: Lancelot, guards, flying creatures, ladders, items collected). Human recording. GATE: CHECK with 2 unreached CALL sites: 0x67B3 (calls 0x65FE, an 8-byte cell store used for the item and HUD row, y 136-159: a text/HUD printer, note only) and 0x661B (calls 0x606D, the screen clear at a new game: not a figure plotter). No desync WARNING. Exit met: yes (only non-figure sites unreached, no desync).

## Observations (basis; scope: this recording)
- observed: the one plotter 0x6096 writes 93% of the pixel bytes: XOR of a 2-byte row of the figure data into the screen (LD A,(DE); XOR (HL); LD (DE),A, next byte, then next pixel row with the Spectrum line-step logic). Entries 0x6081 (one 16-row sprite XOR, CALL sites 0x6083) and 0x6089 (two sprites, EXX, sites 0x608B, 0x608F) are 16 rows by 2 bytes; sprite data read from 0x6940-0x697F, 0x69C0-0x6AFF, 0x6B80-0x6BBF (read-only, no writer in the first 1500 frames). Median 88 T per row call.
- observed: 0x6114 compares screen bytes with sprite bytes (AND (HL); CP (HL); RET NZ) 16 rows: a pixel-overlap test of the screen against a sprite, so gameplay reads figure pixels.
- observed: 0x615D paints attribute cells under a figure (4 cells, 6 when the lower bits of IX+4 are set) with colour from 0x5BB1, skipping attributes 0x46 and ones whose low six bits are 0x96; it reads each attribute before writing. Callers 0x6143-0x6159 and 0x612A/0x6136.
- observed: 0x65FE stores 8 bytes (copy, not XOR) with 0x6611 setting the cell attribute: 10865 calls in y 136-159 (HUD rows), 0x6607 is a XOR 8-byte store (0x65B3). 0x606D clears screen and sets attributes.
- observed: interrupts off, no interrupt accepted in 5001 frames; nothing syncs the game to the frame; the beeper makes sound through ROM 0x03D6.
- inferred: the figures are XOR-drawn and erased in place, with the player and guards through 0x6083/0x608B; background tiles are drawn once per room by 0x65FE/0x6607.
- unknown: render.paints_figure_attributes, gameplay reads figure attributes, game reads R, hook page slot free, back buffer (none seen), second-plotter callers past the recording.

## Patch plan (STANDARD 4-5)
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor measured yes from the survey; design.figures_in_front to be settled by the question; the collision test reads figure pixels, so the ULA writes stay).
- Chosen: patch.pace-limiter (no frame sync, hook time changes speed; hook.faster_than_original to probe in stage 2).
- Chosen: detect.pacing-structure (interrupts off, nothing syncs the game; to probe in stage 2 which loop sets the speed).
- Rejected: patch.xor-shadow (the collision routine 0x6114 reads screen pixels: screen.gameplay_reads_figure_pixels is observed in the code, to confirm by probe).
- Rejected: patch.scratch-redirect (no back buffer seen; the plotter writes the screen directly).
- Rejected: patch.ink-rectangle-sprites and patch.attribute-shadow (deferred: paints_figure_attributes and gameplay reads attributes to probe in stage 2; 0x615D reads attributes so both look doubtful).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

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
- Readers and the painter: patch the operand byte at 0x60B8 from 0x58 to 0xD8 (60B1 builds the attribute address from a pixel address): every reader and the painter write go to S with no per-site change and no extra T-states. S plane reads past row 23 (the original could read 0x5B00+) were not seen (maximum 0x5AFF); the unit tests cover it.
- Scenery writers (dual write, hooks in alt ROM image 1 at the game's speed, no 28 MHz switch): 5D96 loop, 5FDC loop, clear tail 6079 (the 8 bytes LD BC / LD (HL),7 / LDIR / RET: hook fills V then S), 6457 pair, 6494 (with the displaced BIT 1,(IY+10)), 6618 (S via DE, then RES 7,D for V), unreached 5CC9. The displaced bytes are listed in the planned-sites table below.
- Start-up: the setup stub copies V to S once (768 bytes, LDIR) before the game runs. Room clear: both planes filled with 7. Title: V only (see table). Death/blast, later rooms: dual writers cover them if they use the same stores; listed as risks.
- Visible map = what the scenery writers wrote (the original attribute file with every 6169 write dropped). Nothing writes it afterwards, and the game never restores cells behind figures, so no restore case exists.
- Sprite hooks (mover commit 0x610E, clear 0x606D) are untouched: they take the figure colour from the record, not from cells. Start-up tail (0x5B00) untouched. R: the dual-write stubs run extra instructions, so R-derived randomness (read once at 5DAE) differs further; same class as round 1.
- Cost at game speed (3.5 MHz equivalent): tile +25 T x 149,704, cycle +43 x 49,072, wipe +30 x 12,288, rest small, start-up copy 16 KT once: about 7 MT over 48,188 frames of 3.37 GT = 0.2 %, on top of the 3 % of the sprite hooks. The game has no frame sync and only slows: no repayment needed (same stance as round 1; a model estimate, not a JNext measurement).

### Planned sites (not in docs/sites/sir_lancelot.json: that table is checked against the dump and belongs to the stamp, so it is left alone; the builder adds these)
| name | addr | bytes | patch |
|---|---|---|---|
| local.attr.base | 0x60B7 | f65857 | operand 0x58 -> 0xD8 |
| local.attr.wipe | 0x5D96 | 771910fc | JP hook; hook runs the loop writing V and S |
| local.attr.feature | 0x5FDC | 772c771910fa | JP hook + 3 NOP; hook runs the loop dual |
| local.attr.clear | 0x6079 | 01ff023607edb0c9 | JP hook (fill V then S, RET) |
| local.attr.marker | 0x6457 | 121c12c9 | JP hook + NOP; both cells dual |
| local.attr.cycle | 0x6494 | 12fdcb0a4e | JP hook + 2 NOP; dual store, BIT 1,(IY+10), JP 6499 |
| local.attr.tile | 0x6618 | 12d1c9 | JP hook: LD (DE),A / RES 7,D / LD (DE),A / POP DE / RET |
| local.attr.blast | 0x5CC9 | 121312 | planned, UNREACHED: JP hook, dual store of both cells, JP 5CCC |
| setup | 0xD000 stub | - | add LDIR 0x5800 -> 0xD800 (768) |

### Proof plan for the builder
1. Oracle: replay the 48,188 frames keeping the original's attribute file A from the original build's own writes. (a) At each of the 15 reader PCs the value the patched game reads (S) equals A at the matching cell; after every frame S == A over all 768 cells; register and RAM equivalence of the game outside S and V and the hooks' scratch.
2. (b) Visible map: V == M every frame, M = A built from every write except PC 6169; no write to 0x5800-0x5AFF from the painter's PC (and none of the values 2-7 from 6169 anywhere in V where M differs). Cells where A != M are counted (expect many) to show the check bites.
3. (c) Existing per-figure check kept (sprite pixels cover what the plotter XORed, in the figure's record colour) plus: every V cell under a figure holds the scenery value M, not the figure colour.
4. (d) Negative controls: operand 0x60B8 left at 0x58 (reader sees V); each dual writer reduced to V only (S differs) and to S only (V differs); painter store forced to V; start-up copy removed; one reader PC given a V address; S base overlapping a game area; wrong RES/SET 7. Each must fail (a) or (b).
5. Unit cases: every V != S cell pattern at each hook; reads at S top (0xDAFF + 1).

### Risks and unknowns
- Not reached by the recording: death/blast (5CC4-5CCB dual write planned from the disassembly only), later rooms, other creature types, title-screen painter use (assumed none: painter first runs at frame 250), title figures (0x66D1/66DA) drawn without sprites in V colours.
- If an unreached routine builds an attribute address without 60B1 or reads cells through 0x5800 literally, it would see V: the static scan found none, but only the recording proves reads.
- Pixel-side residual: none designed; the figure bitmap stays visible under opaque sprite pixels, so a missed or late sprite shows the figure in the scenery colour, not a clash.
- Pace is a model estimate. R-derived randomness differs from the original's.

## Pacing measurement
No frame sync, interrupts off: the game runs as fast as it can, so only added time matters. The verify counts the hook time: about 6,400 T at 28 MHz per figure hook (13,140 hooks in the first 6,001 frames; 113,094 in the 48,188 of the recording), about 3 % of the original's 419 M T at the 28 MHz factor 6.5 (a model estimate, no JNext pace run). The hooks only slow the game; no limiter is needed and none is built. Coverage: the one human recording (48,188 frames).

## Dependency investigation
Screen writers: the plotter (figures and scenery items, XOR), the room clear LDIR, cell printers. The game reads figure pixels (collision test 0x6112) and painted attribute cells (0x5F93, 0x6411, 0x5F54), so every ULA write stays and the painter stays (probe: a virtual attribute plane without painter writes changed 226 cells in 1,500 frames and the compare readers read them). Coverage: the 5,001-frame recording; reads past it inspected only in the disassembly.

## Lessons
- [kb lesson.figure-colour-cells-read-back-as-map: Sir Lancelot reads painted attribute cells as a ladder/wall/figure map] failed: the clash removal asked for (sprites without the attribute halo) cannot be had by skipping the painter: the stage-2 probes showed 0x5F93, 0x6411 and 0x5F54 read painted cells and the virtual attribute plane without the painter differed in 226 cells within 1,500 frames. Cost: only the overlay with the painter kept was built. Warning sign: 0x615D reads each attribute before writing it (stage-0 observation), and the stage-1 patch plan already called attribute-shadow doubtful.
- [kb lesson.figure-colour-cells-read-back-as-map: overlay on a game that reads cells stays partial] failed: on a game that reads figure pixels (0x6114) and painted cells, the overlay keeps both, so the attribute clash stays; it is only a partial conversion there. Sign: the game's own painter halo is visible around the sprites.
- [card patch.tail-restore §Failure lookup] worked: the ROM-path check (frame 249) found the game reading 0x5BB5 and more below the stack before writing them, so the converter's tail place below SP was wrong; moving the tail to 0x5B00 and putting it back from the alt ROM before the game starts fixed it. Applies when the snapshot's SP is in the printer buffer; the plain build needs the same stub.
- [local: stateless hooks at the mover's commit point] worked: one hook at the mover commit (0x610E, displaced SET 0,(IY+10)) sees every figure (sprite id from the record IX, lives from the loop counter on the stack), 16 bytes of stack below SP (limit 24, measured), and a room clear hides all sprites; the verify compared 9,043,221 sprite pixels with what each mover call XORed in and caught 8 of 8 negative controls.
- [local: the game reads R once, at 0x5DAE, for a random value] failed: a limit of the hooks, not a fixed fault: the hooks change R, so the game's random numbers differ from the original's; nothing else reads R.
- [doc docs/LEARNING_CAPTURE.md §5. Blocked or held games] process: the draft PR held the notes together with the engine; the blocker and lessons of a held game reach main as a documentation-only PR without the engine, so the next session does not start from the branch.
- [kb lesson.figure-colour-cells-read-back-as-map: round 1 verified the wrong thing] failed: the overlay-only build passed a full 48,188-frame verify and 8/8 negatives yet does not remove the clash, because every check compared sprite pixels with what the plotter XORed; none looked at the colour of the visible cells under a figure. The limit was written in Decisions (the game's own halo stays) but the PR title and the green verify read as a finished conversion. Warning sign: a conversion goal (no clash) with no check that can fail on it. Cost: a second round.
- [kb lesson.figure-colour-cells-read-back-as-map: one address builder] worked: the full-recording access census by PC (python simulator, read and write hooks on 0x5800-0x5AFF and 0x4000-0x57FF, about 6 min) plus a static scan for CALL, LD rr,58xx and OR $58 showed that all 11 logic readers and the painter take their cell address from one routine (60B1, one OR $58 byte), so one operand patch rebases them all; only 7 scenery writers need a dual store. Applies when a game has a pixel-to-attribute address routine; it would not when readers compute addresses inline (the estimate of 12 readers and 14 writers assumed per-site work).
- [local: the game never restores painted cells and its 0x96 skip is dead code] worked: the writer census found no erase or restore class, and the painter's skip test (AND $3F then CP $96) can never match; the shadow must keep that behaviour, so it copies the original's stores exactly and the visible map is simply the scenery stores.
- [doc docs/LEARNING_CAPTURE.md §4. Capture as you go] worked: a free-memory claim from a touched-map pass over the whole recording plus a zero-fill check of the snapshot (0x8000-0xFBFF) is stronger than the survey's first-1,500-frames statement; the first Python hook version crashed by reading the watched memory inside its own read hook (recursion), so keep a private mirror of the cells instead.

- [card patch.attribute-shadow §Did not work when] failed: the planned one-byte rebase of the cell-address builder (operand 0x58 -> 0xD8 at 0x60B8) changes A and the S and P/V flags the callers see after the builder returns (A is not the original's); 0x5F93 returns A = H from an OR H and 0x5DF3 and 0x6411 use A afterwards, so the operand patch was not equivalent. Warning sign: the design said "one byte" but the routine's tail ends in OR $58 / LD D,A, whose output is the flags. Fix: a 3-byte hook at 0x60B7 that keeps A and F and sets only bit 7 of D (about 18 T per call). Cost: one design change before any run.
- [card patch.attribute-shadow §Use] worked: shadow = visible map | 0x8000 (an address one bit away), the builder hook rebases all 11 logic readers and the painter, 7 scenery writers dual-store through hooks (loops keep their own register state), the start-up stub copies once. Proof model: S (the hooks' real writes), M (the visible map the run built) and SC (the scenery-only map built independently from the original's writes by PC, every write except the painter's PC); S == original map at every logic read and, after the first room clear, every frame; M == SC every frame; cells the painter wrote in the converted run hold the scenery value.
- [local: the oracle replays the original and runs the hooks at their sites] worked: the patched game cannot be replayed whole (extra instructions desynchronise the RZX frame count), so each hook site runs the original and the patched machine from the same state to the same resume point and compares registers, memory and the writes to both maps; 28 negative controls (hooks and maps broken one at a time) must all be caught.
- [local: pointer-as-data consumers of a rebased address] worked: a hook that sets bit 7 of D/H puts a shifted pointer into registers that later code may use as data (OR H at 0x5FAE); sampled propagation episodes run the real patched code against the original from a builder call until the calling routine has returned (up to 8 return levels, 20,000 instructions) and compare registers except bit 7 of the cell pointers and the A/F bits it makes; 122 episodes in 600 frames all ended equal. Not exhaustive: a pointer consumer on a path never run is not proved.
- [local: the title effect writes only the visible map] failed: the title screen effect (frames <= 244) stores colours through its own HL, not the builder, so the shadow is stale until the first room clear copies a fresh map; the verify cannot compare S with the original map before that and counts those frames as not compared (243 of the first 244). Sign: the first quick run flagged S != original in 51 frames at frame 251-255 until the pending clear was modelled.
- [doc docs/SITES.md] process: sjasmplus -D defines substitute text, so HW_ATTR (0x5800) inside HW_ATTR_SIZE becomes 0x5800_SIZE; a name that is a prefix of another breaks the asm. Use site values (SITE_LOCAL_ATTR_COUNT / SHADOW) for sizes and shadow addresses in the asm, and keep every 0x4000-0xFFFF number in the python module out of it (rules check refuses them).
- [process] process: a unit generator that builds random cases must model the original's walk exactly (INC L wraps inside its page, so a feature loop near a row end leaves the map); the first run called 14 cases failures that were cases the game never builds. Compute the cells the original would store and skip cases outside the map.
- [process] process: a scratch script named dis.py shadows the standard library module; renamed disasm_r2.py before it was imported by anything.

## Design changes
The stage-1 plan listed patch.attribute-shadow as deferred and doubtful; the stage-2 probes confirmed that the painted cells are read, so the build is the overlay with the painter kept and the clash is not removed. The tail place also changed (below SP to 0x5B00 with a restore) after the first verify.
Round 2 (2026-12-13): the owner chose to build patch.attribute-shadow; the measured set is smaller than the 12 readers and 14 writers estimated (one rebase patch plus 7 dual-store sites, 15 reader and 12 writer PCs observed). Warning sign that the overlay-only plan was partial: Decisions already said the halo stays.
Round 2 build: the builder rebase became a hook, not an operand byte (A and the flags S, P/V changed after the builder returned; callers consume them). The sites table gained eight code sites and value sites (shadow, count, readers); the proof gained the propagation episodes for pointer consumers that the design's plan did not list. Warning sign: the plan's equivalence claim covered the address, not the registers the routine returns.

## Friction
- reuse: [local: round 2 did not start from tools/probes/cell_writers.py] the first census was hand-written, then found to repeat it except read counting by PC; check tools/probes first next time
- retries: [local: one retry of cause verifier-mistake in stage 3] an earlier full verify run was stopped and started again after literal fixes; the first verify also found the start-up tail read before write (below SP), fixed by the tail restore
- environment: [none: no environment lesson]
- hand-rolled: [none: disassembly with sna2skool only]
- scratch: [local: round 2 wrote two throwaway census scripts (access by PC, touched map) in the scratch folder] not kept as probes: tools/probes/cell_writers.py and rzx_census.py already cover the writer and PC questions; the read-by-PC and touched-map parts are about 25 lines each and are described in the Lessons

## Technique use
- patch.xor-overlay-keep-ula: helped: every ULA write kept, sprites over it, per-figure XOR truth from the plotter's own writes
- detect.gameplay-screen-readers: helped: showed the game reads figure pixels and painted cells, so the painter stays
- patch.tail-restore: helped: the converter's place below SP is read before it is written (frame 249); the restore fixed it

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 18 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 20 tool calls.
- 2026-12-12 stage 3 (engine, hooks, record, verify): about 3 h, about 120 tool calls, 1 retry (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
