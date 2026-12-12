# sir_lancelot (48K, Sir Lancelot: platform game with climbing, items, 16x16 XOR figures)

Techniques: `patch.xor-overlay-keep-ula`, `detect.gameplay-screen-readers`, `patch.tail-restore`

## Next session
Stage: 3 done (engine, hooks, record, verify); PR open as draft until the verify and the checks pass.
Inputs: game.z80, rec.rzx (48,188 frames replayed by the verify); staged in the reference folder as sir_lancelot.
Start with: `python selftest.py --game sir_lancelot --verify --stamp`; then owner play of the build on hardware.
Open: attribute-shadow (the clash itself) is NOT done, see Decisions; not covered list below; pace is a model estimate, not a JNext measurement.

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

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: Lancelot, the guards and flying creatures (all 16x16 through 0x6096 via 0x6081/0x6089), seen in the preview in three room types.
2. Scenery, HUD, score and text stay on the ULA: the items-collected row, SCORE and TIME and the lives row (0x65FE/0x6607).
3. Depth: the game's own rule (XOR figures over scenery and ladders) or always in front: the overlap with ladders and walls to be shown.
4. Colours: the figure's own attribute colour (painted by 0x615D from 0x5BB1); ask whether guards, flyers and Lancelot should have one colour each.
5. Menus, pause and message windows over the play area: unknown, none seen in the recording (a game-over or new-game screen path is not reached).
Always ask: the pickups and the lives figures at the bottom (static or moving?), solid or see-through figures, how XOR-overlaid scenery colour should show, effects the hooks cannot convert.
Also: recording gaps: the clear at a new game (0x661B) and the HUD cell call 0x67B3 never ran; later rooms and any other creature types are unseen; ask for a recording through more rooms.
Attach: preview.png, game.nex (plain, hardware test).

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

## Pacing measurement
No frame sync, interrupts off: the game runs as fast as it can, so only added time matters. The verify counts the hook time: about 6,400 T at 28 MHz per figure hook (13,140 hooks in the first 6,001 frames; 113,094 in the 48,188 of the recording), about 3 % of the original's 419 M T at the 28 MHz factor 6.5 (a model estimate, no JNext pace run). The hooks only slow the game; no limiter is needed and none is built. Coverage: the one human recording (48,188 frames).

## Dependency investigation
Screen writers: the plotter (figures and scenery items, XOR), the room clear LDIR, cell printers. The game reads figure pixels (collision test 0x6112) and painted attribute cells (0x5F93, 0x6411, 0x5F54), so every ULA write stays and the painter stays (probe: a virtual attribute plane without painter writes changed 226 cells in 1,500 frames and the compare readers read them). Coverage: the 5,001-frame recording; reads past it inspected only in the disassembly.

## Lessons
- [local: XOR figures with a screen-reading collision test and attribute painting] The stage-1 analysis flagged xor yes and the disassembly of 0x6114 showed the collision test reads screen pixels, which rejects the shadow card.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost]
- environment: [none: no environment lesson]
- hand-rolled: [none: disassembly with sna2skool only]
- scratch: [none: no scratch scripts]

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
