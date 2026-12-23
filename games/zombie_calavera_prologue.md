# zombie_calavera_prologue (48K, Churrera flick-screen platformer, zombie collects crosses)

Techniques: `patch.restore-speed`

## Next session
Stage: B2 passed again 2026-12-23 (one counted check, beta): the default build shows the figures black as the original (the owner's decision), the coloured looks are the NXC option `Coloured figures`. Next: a board test, then the speed revisit (about 0.98) and B3 (the full replay stamp, the owner's look). Inputs: zombie_calavera_prologue.z80 md5 57e45ce7 (the recording's SZX start state saved as .z80, RAM and registers equal), zombie_calavera_prologue.rzx sha256 6e5475d2def6, 53,148 frames. Start with: `python tools/marks.py flags zombie_calavera_prologue`.

## Snapshot and start (0b)
48K; PC 59658 (0xE90A); IM 1, DI, I = 0x3F; up to 0 bytes below the interrupted SP; border 0. Plain: zombie_calavera_prologue.nex: FAILED: 48K block is too short (19223 bytes); simulated boot: not run. The user tests it on the Next with the stage-1 question.
- Recording proof: 110/133 chunks of Zombie Calavera Prologue (2010)(Ubhres Productions)(ES)(en).tzx in the recording's start RAM (83%; needs 64): proved, the recording holds the file to process
- Pace start: 5-64:1
- Pace keys: P,Q
- Pace pass: 0xBE66
- Start keys tested (toolkit simulator, screens seen): title menu `1` (keyboard), SPACE through the intro, then P right (player moves), Q with it in the dry run; the recording uses SPACE, O, P, Q.
- Snapshot format: the recording's start state is SZX (MFCE block warning); the plain conversion fails on it ("48K block is too short"): convert to .z80 with SkoolKit before A1/B1 (known toolkit fault, ROM path check reads .szx as .z80).

## Suitability and coverage (stage 0)
Moving figures: yes (player, winged skeleton enemies, spider; 4 seen at once on the first screen). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls: none.
Clash: none measured (0.2% of frames): black silhouettes on blue paper; the gain is whole figures (the original shows them half drawn, below) and, as an option, colour.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: BASIC loader is named CHURRERALOADER (Mojon Twins' engine). Every screen write of play is 0xE05B (cell compositor), called 8 ways from 0xDFBC (dirty bitmap 0xCD19-0xCD78, one bit per cell; 0xCD79 upwards holds per-cell records); 0xDFBC is called only from 0xDFAF, which has 5 CALL sites (0x91D8, 0x9360, 0xB89F, 0xBE1B, 0xC257).
- observed: IM 1 with interrupts off throughout: no frame sync, no interrupt accepted in 15,001 frames; dry run 225 passes of 0xDFBC in 600 frames (about 2.7 frames a pass). Attribute writes come from 0xE05B too; game does not read R.
- observed: compositor sources 0xDF80-0xDFBF, 0x7D00-0x7D7F, 0xECC0-0xED7F; map-like reads 0xD040-0xD37F and 0xD480-0xD77F (writers 0xDCA0, 0xDF67). Self-modified operand at 0xBB43+1 (writer 0xBB3B). Stack 0xF181-0xF1A2.
- observed: recording is 53,148 frames (17 minutes); only the first 15,000 are surveyed. 48K; no paging.
- inferred: the library is z88dk SP1 (8-row draw over a 32-column dirty map); figures are SP1 sprite cells merged with background tiles, so figures must be taken at the sprite layer (move/graphic pointer calls), not at 0xE05B. Player is the small black running man with a hat; up to 3 enemies a screen.
- observed (A1): 0x8EA0 clears the attribute colour bits and shifts the picture (a wipe after game over, 0xC583), 0x6C6A unpacks a full picture to the screen (0x6C7D CALL 0x623C): neither draws a figure.
- unknown: free hook memory beyond the first 15,000 frames (0x5B00-0x61F7; 0x623C-0x725C is NOT free: the unpacker and packed pictures).

## Patch plan (STANDARD 4-5)
- Roles (read at A1): the game is C on the Sprite Pack 2 library. Main loop 0xBE66-0xC648. Every figure is a library sprite moved by one entry, 0xDC95: 0xDF0C takes the stack arguments (IX = sprite, BC = graphic step, H = row, L = column, D = x pixel 0-7, E = y pixel 0-7, IY = clip), 0xDC98 CALLs 0xDCA0, which re-links the 3 x 3 cells and marks them for redraw. 0xDFAF (CALL 0xDFBC) then draws every marked cell through 0xE05B: background tile, OR each figure's cell, store to the screen. Nine CALL sites of 0xDC95: 0xC047 and 0xB867 enemies, 0xC11D player, 0xC148 player hidden (blink), 0xC219 bullets, 0xC24A bullets hidden, 0xA239 0xC5B5 0xC62C off the screen.
- Routine 0xDCA0: other. Evidence: 0xDCCC LD (IX+0),H
- Routine 0xDFBC: other. Evidence: 0xE028 LD (BC),A
- Routine 0xE38C: figure plotter. Evidence: 0xE39D LD (HL),A
- Routine 0xE05B: screen copier. Evidence: 0xE1F8 LD (DE),A
- Figures, seven sprites: player (sprite address in 0xC7C9), 3 enemies (0xC660 + 2n, records 0xC66B + 16n), 3 bullets (0xC7CB + 2n, records 0xC654 + 4n, run in the recording: 628 moves in 5,000 frames). The graphic pointer is the frame number: player 0x8437 0x8438 0x84C7 0x84C8 0x8557 0x8558 0x85E7 0x85E8 (0xC7F3 holds the shown one), enemies 0x8677/78 winged skeleton, 0x8707/08 spider, 0x8797/98 bat, 0x8827/28 moving platform (0xC66D + 16n), 0x88B7/B8 explosion, bullet 0x8947 (8 x 8). Two frames share each block: even and odd bytes, 3 columns of 24 rows, picture 16 x 16 in the first two columns (0xE392 reads one byte, 0xE3A0 0xE3A1 step two).
- Design: the graphics themselves are blanked in the file, the library is left whole. Bytes 0x8437-0x88B6 and 0x8947-0x8986 become 0 (only the cell drawer 0xE38C-0xE441 reads them: 5,000 frames, no other reader), so the library does the same work in the same time and stores pure scenery; the engine takes the pictures from the user's file into 17 fixed sprite patterns. Explosion bytes 0x88B7-0x8946 stay: the explosion shows on the ULA as in the original.
- Hooks: e_loop, e_room, e_text, a CALL in place of the LD HL,nn right after the three redraw calls of play (0xC25A after 0xC257, 0xB8A2 after 0xB89F, 0x9363 after 0x9360): the displaced load, then the seven library records (row +0, column +1, x pixel +4, y pixel +5, first cell pointer +6/+7 high byte first; the cell's graphic pointer +7/+8 plus 2 x the y pixel = the shown frame) set the sprites: x = column * 8 + x pixel, y = row * 8 + y pixel; row 254 and column 255 are -2 and -1 (a figure coming in over the edge, frame 4137), other rows from 20 and columns from 32 to 254 = off, explosion = off. e_picture (JP at 0x6C6A) turns every sprite off. The redraw calls at 0x91D8 (between wipe and ending picture) and 0xBE1B (before the title picture) set no sprite. The entries lie in alt ROM image 1 at 0x386E, their work and 50 bytes of state in Next page 27, mapped into memory slot 0 while a hook runs (interrupts are off for good), with a stack of their own; every register, the flags and R as the original.
- Hooks while the picture is rebuilt: the library draws a new room in four or five frames, 8 cells at a time from the top, old figures going and new ones coming with their cells. e_start (JP at 0xDFBC, the redraw's first instruction) looks whether the room is new (rows 5, 10 and 15 wholly marked: 187 redraws of the recording, all others under 250 cells) or a figure goes or comes; if so it puts JP e_step on 0xDFEC, which the redraw runs before every marked group of 8 cells, and the hook after the redraw takes it back. e_step takes an old figure off, and puts a new one on, once the group with the figure's middle is drawn and the beam is off its lines. A new room's figures use a second set of 20 sprites, as old and new are on show together. The wipe (0x8EA0) blackens the colours in three parts of 255 cells: e_part (JP at 0x8EA5) makes them 24 of 32 and takes the figures of the cells already black, e_black (JP at 0x8EB5) the rest; its end state, R included, is the original's.
- Sprites: 18 x 18 (16 x 16 and room for the coloured look's outline), so four hardware sprites a figure, one for a shot: 19 in a set, two sets, 65 patterns of 4 bits, uploaded once. Clip window x 8-247, y 0-159 (the library's own clip at 0xC7D1: 0, 1, 20, 30).
- Beam: a figure's sprites do not change while the beam is on its lines (NR 0x1E / 0x1F, 4 lines above to 19 below its top): the hook sets the other figures first and comes back, at most 256 rounds. The original's cell by cell redraw does not promise that.
- Chosen: none: no card is needed. The figures never reach the screen, the library's own time stays, 17 fixed patterns fit without a cache, and the seven attributes switch in one burst after the redraw. Rejected: optimise.pattern-cache (17 patterns, under 64); patch.xor-overlay-keep-ula (OR composition: 0xE39C OR (HL)); patch.preserve-r (exec.game_reads_r false); patch.pace-limiter (deferred: hook.faster_than_original is false while the library runs in full).
- Later option (not built), off by default: `Smooth movement`: a pass takes 2.7 frames and figures step once a pass; skipping the library's sprite work (about 31,000 T of 0xDCA0 calls a pass and the figure cells' redraw) frees time to show in-between places, with the pass held to the original's length (patch.figure-glide with patch.pace-limiter). Only after the default build passes.
- Blitter evaluation: not used because nothing is copied in play: patterns are uploaded once at start, and 7 sprites x 5 bytes a pass is less than a transfer's set-up (docs/DDMA.md).
- See-through effect: no: 0xE39C OR (HL) puts black ink on black ink or blue paper; the figures are silhouettes, no scenery is meant to show through a body.
- Default 1: every figure a sprite, from all nine CALL sites of 0xDC95 through their one record each: player, 3 enemies, 3 bullets; the plotter 0xE38C draws zeros for them. Explosion frames stay on the ULA (effects).
- Default 2: met: scenery, the crosses to collect (black on the sky's own blue paper: no attribute square shows), HUD, text and title stay on the ULA, drawn by the same library as background tiles; the verify finds every attribute byte and every screen pixel that is no figure equal to the original after each of 19,886 redraws.
- Default 3: met: all figures in front of the scenery (higher sprite number in front: enemies and platform 0-11 by slot, bullets 12-14, player 16-19); the original ORs black on black, so it shows no order of its own.
- Default 4: met: one fixed colour per figure, set once at start-up (0xD000 setup, 6 x 16 palette entries): the default has every figure black, the only colour the original gives them, so a figure on black ground stays hidden as in the original (the owner's decision, `- Player colour:` below). The NXC option `Coloured figures` gives each type its own fixed colour: player dark white, winged skeleton bright cyan, spider bright yellow, bat bright red, platform bright green, bullet bright white. No hook reads the screen or an attribute.
- Default 5: sprites off in the title, game over and level texts: the game parks its sprites (row 30 at 0xC5B5 and 0xC62C) before the game over text, and the redraw that prints the box takes them off cell by cell; the wipe 0xC583 before the ending picture (recording frames 52099-52660) finds them in place: e_part and e_black take them as it blackens them, e_picture makes sure.
- Player colour: chosen ink 0, bright 0: owner, 2026-12-23, "Yes to all seven" (the point about this game: the original's black silhouettes as the default, the coloured version as an option)
- Player figure: frame 2640, 193,64-207,78: black figure that moves with the recorded P/O presses
- Figure outline: none: every figure is black as in the original, and a line round it would show the figures the original hides on black ground; the NXC option `Coloured figures` has a 1-pixel black outline, up/down/left/right only, made from the shape (`Black edges`), or none (`No edges`)
- Figure holes: the default shows the original's ink and nothing else, so gaps between legs and wings and the one-pixel details inside a head or body (eyes, ribs) stay open. In the coloured look the gaps stay open and the closed one-pixel details are filled with the outline's black.
- Paint names: zombie, skeleton, spider, bat, platform, bullet (one name per type, all frames of the type under it).
- Scenery hook: e_show also calls an empty stub (scenery) after the redraw, so painted scenery can be added later without a new patch site.
- Controls: the title menu has keyboard (1), Kempston (2: 0xDB80 IN A,(31)) and Sinclair (3): kept, nothing to add.
- Pace: the library's work in the original's time; the hooks add 1 to 3 percent a pass; floor 0.96.
- Design asks: effects, outlines, colour none
- Effects in this game: explosions stay as the original (ULA, black); bullets are small moving figures and become sprites.
- Risk: the game never waits for the frame: the beam wait above answers it in the emulator's and the model's line counter; not yet seen on a real Next.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9844 (simulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open

## Build (B1)
- Blanked graphics alone (first test, 354 passes from frame 1810): registers and memory equal to the original, the time equal to the T-state (63,934,444 T each).
- Verify: the build's machine runs in step with the original on the original's port reads; after every redraw of play all registers (R included), all memory (blanked graphics and the redraw's own cell work bytes 0xDFB3-0xDFBA apart) and every screen pixel agree, the missing ink exactly the sprites' figure pixels. Since 2026-12-23 also while the picture is rebuilt: at every group of 8 cells of a redraw that changes who is on show, and at every part of a wipe, a figure may not go or come before the original reaches its first cell, nor more than half a frame after its last (measured: 14,867 T, 0.21 of a frame, at most).
- Rebuilt pictures (whole recording): 187 new rooms, 2 wipes. 1,091 figures go and 1,066 come while the picture is drawn, none before the original's place is reached. Frame by frame on an emulator beside the original, three looks: the room change in both directions, the game over box and the ending's wipe at six moments each: the figures go and come with the picture; where a frame catches it half drawn, so are they.
- What the black default still improves over the plain conversion (whole recording):
  - Half-drawn figures: yes. The original redraws a figure cell by cell while the beam shows it: counted cell by cell, 7,170 of about 51,000 frames of play (14 percent, in 6,580 of 19,886 redraws) show a figure or a changed place half old, half new. In the build a figure changes only while the beam is off it: none. The slip is small, as a figure moves a few pixels a step, and lasts 1/50 s. Emulator, 300 frames: 1.56 pictures a game update in the original, 1.29 in the build (each figure whole, not all of them in the same frame), no flicker in either.
  - Clash: next to nothing to gain. 7,003 of 5,154,350 figure pixels (0.14 percent) lie in cells whose ink is white or cyan, where the original's figure takes that colour; in the build it stays black.
  - Everything else is the original's picture, pixel for pixel: figures on black ground stay hidden, 27 percent of their pixels lie on black scenery.
  - Price: about 1.5 percent slower.
- Callers over the whole recording (53,148 frames): redraw 0xDFAF from 0xC257 19,853 times, 0xB89F 33, 0x91D8 1, 0xBE1B 1, 0x9360 never (the game over text: its hook runs in the unit cases, and in an emulator with the energy counter 0xC7FE set to 1 by hand: no figure on the text, the wipe or the title, in the default and in the coloured build); wipe 0x8EA0 2, picture 0x6C6A 2; the game runs no LD A,R and no LD R,A.
- Pace: about 0.98 on all three meters, slower than the original and above the 0.96 minimum (Speed revisit). The black default: simulator 0.9851, divergence check's strict windows 0.9844, emulator 0.984 over 140 updates. The same hooks in the coloured build before it: 0.9855, 0.986 and 0.983 (100 updates with the game state equal; past update 112 the two runs play different games and the meter says nothing). Whole recording: the hooks take 50.1 of 3,568.6 million T, 1.4 percent, the worst one 7,189 T.
- Divergence (621 passes): every difference that is not timing is in 0xDFB3-0xDFBA, the eight bytes the redraw composes one cell in; it writes all eight (0xE098-0xE0A7) before it reads them (0xE1D0-0xE1EC), and nothing else reads them. They hold figure pixels in the original and none in the build, by design.
- Start keys: the title tune is played by the processor and polls the keys between notes, so a 5-frame press of 1 is missed on the emulator; 60 frames reach play. The key 1 alone starts play: later SPACE presses fall in play at frames that meet the two builds in other passes (look item e, a falling player a few lines apart), so none are sent.
- Untouched areas, whole recording (53,148 frames): 0x5B00-0x61F7 (start-up tail at 0x5B00, 53 bytes) and ROM 0x3800-0x3D00 (hooks 0x386E-0x397C); the hooks' work and state lie in Next page 27, outside game memory.
- Build's own bytes: 0xDFB3-0xDFBA: written by 0xE098-0xE0A7, 0xE38C-0xE441; read by 0xE1D0-0xE1EC, 0xE38C-0xE441: the library's cell composer, figure graphics blanked, so no figure pixels in them; all eight are written for each cell before they are read and go to the screen only
- Look moment 1: same room, the same black figures: skeleton on the cliff, spider by the moon, platform, the zombie at the foot of the cliff a step further on (moments eight frames apart); each whole, leg gaps open, no line round any; scenery and panel equal.
- Look moment 2: the zombie against the black cliff, hardly to be seen, as in the original; spider and platform within a step of the original's places, black and whole; nothing left behind.
- Look moment 3: the spider with open legs, skeleton, platform and zombie as in the original, a few pixels apart at most; no edge, no square; scenery and panel equal.
- Look moment 4: the two pictures are the same, pixel for pixel.

## Design changes
- 2026-12-22 B1: one show hook instead of a move hook with a table: the library's own records hold place and frame, so nothing has to be stored.
- 2026-12-22 B1: hide hooks at 0x8EA0 and 0x6C6A added: the design took the game's parking for enough, the recording shows the wipe with the figures still in place.
- 2026-12-22 B1: four sprites a figure instead of one: the outline makes 16 x 16 figures 18 x 18.
- 2026-12-23, third build: figures followed the finished redraw only. In a frame-by-frame run beside the original the old room's figures stood on the new room for four or five frames, and on the game over box for one; the redraw now calls a step while it draws. The hide hook at the start of the wipe (up to half a frame early) became two that follow it. The first try kept the hooks' work in memory slot 3: the divergence check takes code above 0x4000 for the game's, so it moved to slot 0.
- 2026-12-23: the default look changed from coloured figures with an outline to the original's black, without an outline; the coloured looks became the NXC line `Coloured figures` (off, `Black edges`, `No edges`: the menu shows 12 letters of a name). The hooks are the same bytes; only the patterns and six palette entries differ. One menu line with two choices, not two toggles: the edge has no meaning without the colours, and two toggles that change the same patterns cannot be on together.
- 2026-12-23 B2: the show hook moved from the redraw's CALL to the instruction after it, R and flags given back: the redraw then meets the original's stack. A hook that ran the player's move at 28 MHz to give time back was built and taken out again (too fast, and deeper on the stack).

## Lessons
- [kb lesson.figures-follow-a-slow-redraw] failed: sprites set after the finished redraw passed every check and B2 twice, though a new room takes four or five frames to draw and the old figures stood on it; the verify compared at finished redraws only; warning sign: a redraw of 600 cells at 1,200 T each is longer than a frame; found by a frame-by-frame run of both; cost: one build and one more B2
- [kb lesson.figures-follow-a-slow-redraw] worked: a jump put into the redraw's own loop only for the redraws that need it, and a second set of sprites, as old and new figures are on show together
- [local: the edge rule of this library's records, held by the game's own verify] failed: a figure one pixel past the window's edge counted as shown, so its coming was a move, set after the redraw: 146 of 2,149 in the whole recording, none in the first 3,500 frames; warning sign: a quick run covered two of 187 rooms
- [local: the divergence check knows hook code below 0x4000 only; reported as a toolkit fault] failed: hook work in memory slot 3 read as game code, a false side effect at pass 20; the same bytes in slot 0 pass
- [local: lesson.pace-lockstep-fixture says it already and holds its six games, no room for a seventh] failed: an emulator pace of 0.954 in the quiet third led to a hook that gave time back; the two runs had left step at update 114 and played different games, in step the build without it is 1.7 percent slower; warning sign: windows from -12 to +31 percent; one build thrown away
- [kb lesson.black-silhouettes-default] failed: the design gave every figure a colour and an outline by the standing defaults, though the original draws all of them black and so hides some; the owner chose the original's black as the default after B2 had passed; warning sign: the notes' own words "on black ground they vanish"; cost one more build and B2
- [kb lesson.nxc-looks-on-one-line] worked: the coloured looks as two sets on one menu line instead of two toggles that change the same bytes
- [kb lesson.sprite-pack-2-record-layout] failed: a hook on the CALL inside the redraw's wrapper put the redraw two bytes deeper on the stack and left R changed (610 of 610 passes in the divergence check); the instruction after the call has neither
- [kb lesson.beam-wait-across-line-zero] worked: figures off the beam first, the others in a second round: the worst wait fell from 37,000 T to 7,000 T, as one figure's wait no longer carries the beam onto the next
- [kb lesson.menu-key-pulses-missed] failed: start keys held for 5 frames reached play in the simulator and never on the emulator; the title tune polls the keys between its notes; holds of 40-60 frames work on both; one precheck
- [kb lesson.sprite-pack-2-record-layout] worked: reading place and frame from the library's own sprite record replaced a planned move hook and its state; checked against the game's own frame variable at every redraw of 53,148 frames
- [local: lesson.disable-layers-on-nonplay-screens says it already and holds its six games, no room for a seventh] failed: the design said the game parks its sprites before every other screen; the whole recording showed a wipe at frame 52099 with them in place, warning sign: the survey covered 15,000 frames only
- [local: a design detail that the outline rule makes true for every 16 x 16 figure, already in the outline rule] failed: the design counted one sprite a figure, the 1-pixel outline needs 18 x 18, so four; cost none, seen before the first build
- [kb lesson.sprite-pack-2-record-layout] failed: the first hook took every column from 32 up as parked, a bat entering at column 255 (-1) lost its visible part at frame 4137; found by the full-screen comparison, one rebuild; warning sign: the probe's largest x was 2046
- [kb lesson.beam-wait-across-line-zero] failed: a wait that took every line from 256 up as safe changed a figure at the top on line 311, just before the beam reached it, and the high half read on 311 with the low half on 0 looked safe too (10 of 19,886 redraws); worked: lines 256-311 count as -56 to -1, a high bit with a low half under 4 is read again; one B1 run
- [local: verify method of this engine, reusable for a game with interrupts off] worked: running the build in step with the original, fed with the original's port reads, compared all memory and every screen pixel after each redraw; it found the redraw's own 8-byte work buffer (0xDFB3) at once
- [none: the survey ran at the first try with the recording proved] failed: nothing to retry
- [kb lesson.blank-figure-graphics-keep-the-time] worked: following the CALL to the redraw back to the loop led to one move entry with position and frame in registers; blanking the figure graphics keeps the library's time

## Friction
- reuse: [none: Nebulus' Patch, build and auto taken as the model (48K, alt ROM hooks), hooklib.NextModel for the Next's side]
- retries: [local: B1 took three long runs: one stopped by hand to fix the left-edge fault, one failed on the beam wait, one passed]
- environment: [none: the snapshot had to be a .z80, a known toolkit fault with SZX]
- hand-rolled: [local: a two-machine pass timer and a picture maker, both on the engine's own Twin class]
- scratch: [none: probes for the library records and the pass time stay outside the repo]

## Technique use
- patch.restore-speed: used (28 MHz in every hook, the caller's speed back)

## Lesson use
- lesson.menu-key-pulses-missed: helped: longer start keys, not the build, were the fix when the emulator did not reach play

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 (design: read the sprite library, blank-graphics design).
- 2026-12-22 stage B1 (hooks, engine, whole recording in step).
- 2026-12-23 stage B2 (hooks after the redraw call, R given back, record).
- 2026-12-23 stage B2 (counted check passed at attempt 1; divergence with the build's own bytes named).
- 2026-12-23 stage B2 again (black default, coloured looks as the option; every look's patterns and palette tested; counted check passed at the first attempt; the whole recording in step once more).
- 2026-12-23 stage B2 again (figures go and come with the rebuilt picture; verify and unit cases hold them to it).
