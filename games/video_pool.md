# Video Pool (48K, top-down pool game with numbered balls)

## Next session
Stage: A1 (design) closes with this check; B1 (the hooks) is open. Inputs: Video Pool (1985)(Oxford Computer Publishing)[aka Billardo].z80 sha256 9f0b74882d51, rec.rzx sha256 51520ed4555e, 16400 frames surveyed (rec plus aim.rzx). Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 0x0038 (interrupt handler, returns to 0xB91C); IM 1, DI in the handler, I = 0x3F; SP 0xCFF8; border 0.
Tested in the simulator from the snapshot: the intro runs by itself; key 0 goes to the options menu; B begins the standard game (table with six numbered balls and the cue ball). Menu text: left = M, right = SYMBOL SHIFT, fire = SPACE (M then SPACE moved the cue ball). Keys K keyboard, I Interface 2, J Kempston, C cursor.
Plain .nex: tail at 0x5B00 (converter default), simulated boot OK.
- Recording proof: 58/93 chunks of Video Pool (1985)(Oxford Computer Publishing)[aka Billardo].z80 in the recording's start RAM (62%; needs 47): proved, the recording holds the file to process
- Recording against file: 2122 bytes differ, data tables, variables and text; 0x9AAD holds 0x78 in the file and 0x2A in the recording (a character operand). No cheat seen.

## Suitability and coverage (stage 0)
Moving figures: yes (six numbered balls, the cue ball and the aim cross move over the table). Clash measured NONE (0.2% of frames): balls take the table colours.
GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x959F is a 3-byte-wide XOR sprite plotter (LD A,(DE) : XOR (HL) : LD (HL),A, B rows), DE = graphics (0xD000-0xDA7F region), 71% of screen pixel bytes; reached under 0x9548, 0x8297, 0x93FF.
- observed: 0x93B3 is an XOR horizontal-span / line filler (0x93DF-0x93FC), 36 of 51 CALL sites reached: table edges, gauge and panel.
- observed: 0x9E7C prints characters (scores, pocket labels); 0x94EB fills rectangles (the table).
- observed: 0x8297 tests object flags (IX+13), stores the position to 0x95D8 and calls 0x9548 (ball redraw).
- observed: no back buffer, XOR straight to the screen; the survey reads pace as frame-wait; LD A,R runs at 0x85D4 and 0xA026.
- inferred: figures are the seven balls and the aim cross; the player is the cue ball with the cross.
- settled at A1: no rule reads the screen (the readers are the XOR plotters' own reads, the clears and one LDIR at start-up; ball meetings are worked out from the records at 0x8A88); 0x9371 draws the aim cross.
- observed (A1): the game runs inside its interrupt: 0x80F0 calls 0x9155, a list of up to 25 tasks at 0x91DF (address, period, count). During a shot the ball mover 0x86C1 and the ball drawer 0x827E run every interrupt, 50 times a second. 0x80DE runs a routine outside the interrupt with the handler cut to EI / RET.
- observed (A1): whole recording, 48,042 frames, 93,094 ball draws: kept as a list that a draw switches on or off by (ball, x, y), the list never held more than 10 balls and was empty at the end, so every ball drawn is taken off by the same draw or by one of the clears below.

## Patch plan (STANDARD 4-5)
- Structure (read at A1): every ball on the table, every potted ball and spare cue ball in the panel and the balls of the rack go through 0x9548 (A = ball, 0 the cue ball, 1-6 numbered; (0x95D8) = x, (0x95D9) = y; graphics 0xD000 + 48 x ball + 336 x (x AND 7), 16 rows of 3 bytes, already shifted), which XORs them on the screen. The aim cross goes through 0x9371 (place at 0x86BA / 0x86BB), five short XOR lines. Drawing again takes away. No attribute is written by either.
- Routine 0x9548: figure plotter. Evidence: 0x95A2 LD (HL),A
- Routine 0x959F: figure plotter. Evidence: 0x95A7 LD (HL),A
- Routine 0x9371: figure plotter. Evidence: 0x93E1 LD (HL),A
- Routine 0x93B3: rectangle filler. Evidence: 0x93EF LD (HL),A
- Routine 0x94EB: rectangle filler. Evidence: 0x950E LD (HL),0
- Routine 0x947D: rectangle filler. Evidence: 0x94D9 LD (HL),0
- Routine 0x9E7C: character printer. Evidence: 0x9ED5 LD (HL),A
- Settled at A1: render.composition.xor true (0x95A1 XOR (HL)); render.target.back_buffer false (0x95A2 LD (HL),A on the screen); render.paints_figure_attributes false (0x9548 and 0x9371 store pixels only); screen.gameplay_reads_figure_pixels false (no reader of 0x4000-0x57FF but 0x95A1, 0x95A6, 0x95AB, 0x93DF, 0x93EC, 0x93FA and block clears over 16,400 frames); exec.game_reads_r true (0x85D4 LD A,R places the aim cross, 0xA026 LD A,R the cue ball's part pixel); mem.hook_page_slot_free true (the handler never touches slot 3; free RAM is there anyway).
- Design: 0x9548 stores nothing any more. The hook there switches the entry (ball, x, y) on or off in a list, as the XOR did, and shows each entry as one 16 x 16 sprite. The cross does the same with one entry at 0x9371. The table, cushions, gauge, panel and text stay on the ULA and are drawn as before; with no ball in the pixels, nothing under a ball can be left damaged.
- Hooks: 0x9548 (LD D,0 / LD B,D, three bytes; at its start D, B, C, H, L are all loaded new) draw switch, sprites set before the return; 0x82AD, 0x9FF7 and 0xC281 (CALL 0x9548, the first half of a move) go to a second entry that switches off without showing it, so a moved ball never blinks; 0x9371 (LD DE,(0x86BA), four bytes) cross switch, 0x85F0 its first half. Clears: 0x94EB (panel rows 2-4: drop entries with y under 40), 0x94C5 (table rows 8-20: drop the rest), 0x95DA, 0xACEF, 0xB22E (whole screen: drop all).
- Pictures: 7 balls and 1 cross, one pattern each, 8 patterns in all, made at the build from the unshifted graphics 0xD000-0xD14F; the hardware places them to the pixel. At most 10 ball entries and the cross at a time in the whole recording; the list has room for 16.
- Hook memory: 0x6000-0x7FFF. The machine code loads above 32767 (CLEAR 32767) and 0x5D98-0x8039 was never touched in the whole recording (48,042 frames); the interrupt's stack (0xD000 down, 60 bytes deep) takes the hooks' few pushes. Start-up tail 0x5B00.
- Interrupts: the hooks run mostly inside the handler with interrupts off, sometimes after the ROM beeper has turned them on (0x9786 with the handler cut to EI / RET, which touches no hook state). The list is updated with interrupts held off and the state found is given back (patch.iff-safe-read).
- Timing: the game counts interrupts. One ball draw takes about 2,450 T, a busy frame has 14 of them (34,000 T) and the handler then takes 60,000-69,000 T, close to losing an interrupt. The hook takes about 200-300 T of 3.5 MHz time at 28 MHz, so every frame gets shorter and none can be lost that the original kept. A shot may keep an interrupt the original loses in its busiest frames; if the pace check shows more than 1.02 there, the saved time is burned on frames with 10 or more draws. Expected pace 1.00.
- Smoothness: the balls already move 50 times a second to the pixel; what goes is the blink of the XOR erase and redraw in view of the beam.
- Chosen: patch.preserve-r (exec.game_reads_r true: 0x85D4 LD A,R; the drawer's instruction count depends only on y AND 7: 16 rows when 0, else 15); patch.restore-speed (hooks at 28 MHz, the caller's speed given back); patch.iff-safe-read (hooks run with interrupts on or off). Rejected: patch.xor-overlay-keep-ula (its pixels are read by nobody, and an overlay would leave the black balls round a gap in the digits); patch.xor-shadow (each figure is a sprite already, no shadow screen is needed); patch.figure-glide and patch.inbetween-views (already 50 steps a second); patch.pace-limiter (paced by the interrupt, 0x80F0 DI).
- Nearest finished game: Cauldron (a list of figures that a second XOR draw switches off), with That Sinking Feeling for the plotter that draws nothing any more. Differences: one plotter, 8 pictures, no screen reader, no colour cells; the game lives in the interrupt.
- Blitter evaluation: not used: 8 patterns loaded once at the start, a few sprite attributes a frame.
- Default 1: every ball (table, rack, panel) and the aim cross are sprites, solid, from every caller of 0x9548 and 0x9371.
- Default 2: table, cushions, pockets, power gauge, scores and text stay on the ULA.
- Default 3: later drawn in front: the game sorts the balls by height on the table (0x8304) before it draws them; the cross is in front of the cushions and never meets a ball.
- Default 4: one fixed colour per figure type, from a table in the build: cue ball dark white, balls 1, 3, 5 blue, balls 2, 4, 6 red, aim cross red; black edge round all. All are colours the game shows (panel balls blue, scores red); provisional. A ball keeps its colour when it is potted and shown in the panel.
- Default 5: no sprites on the title, the menu and the intro: their screens start with a whole-screen clear (0xB22E, 0xACEF), which empties the list.
- See-through effect: no: the balls are full discs; the XOR shows only where two balls' boxes touch or at a cushion's edge, for a frame, and is no intended effect (the survey's candidate 0x93E1-0x93FC is the line filler of the gauge and cushions)
- Player colour: dark white
- Player figure: frame 1153, 209,135-223,149: the cue ball, the one ball with no number (graphic 0xD000), moved by the player's shot
- Figure outline: shape: 1 pixel, up / down / left / right, black, on every ball and the cross; the digit is a gap in the ball's ink and stays open, so the table shows through it as in the original, with no line inside it. NXC option `No figure outlines`, off
- Attribute squares: none: neither plotter writes colours
- Paint names from the start: RECOLOUR (cue ball, ball 1 to ball 6, cross), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the table is drawn by 0x9243 and coloured by 0x9607 LD (HL),96, the hook for a later table paint).
- Controls: the game's own menu stays: keyboard, Interface 2, Kempston and cursor.
- Pace start: 5-9:0; 40-44:B; 700-760:M; 800-860:SPACE
- Pace keys: M
- Pace pass: 0x9155
- Not covered: the trick-shot and two-player screens in 0xA702-0xC5FF ran in part only; they draw balls through the same 0x9548 (0xC281, 0xC2F1), so the hooks take them, but no replay proves them.
- Design asks: see-through, outlines, colour differs, colour none
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: stage A0 only, no design approach was tried yet] failed: none this stage.
- [local: simulator key probe, specific to this snapshot] worked: key 0 skips the intro to the menu, B begins.
- [local: every ball draw is a switch] worked: replaying the whole recording with a list that each draw switches, cleared where the game clears, ended empty; that proves the list design before any hook exists
- [local: a design by the numbers of a shorter run] failed: the survey stopped at 16,400 of 48,042 frames, so its free memory was proven for those only; cost: one more scan (12 minutes), which confirmed it

## Friction
- reuse: [none: no code written]
- retries: [none: no attempt was lost to a toolkit mistake]
- environment: [none: no git or harness workaround was needed]
- hand-rolled: [none: a scratch free-run key probe on nexclash.simrun, dropped]
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: balls and aim cross as sprites from a switched list; nothing drawn on the ULA for them).
