# zombie_calavera_prologue (48K, Churrera flick-screen platformer, zombie collects crosses)

Techniques: `patch.restore-speed`

## Next session
Stage: A1 (design) closes with this check; B1 (the build) is open. Inputs: zombie_calavera_prologue.szx sha256 76e00b2c6d68, zombie_calavera_prologue.rzx sha256 6e5475d2def6, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 59658 (0xE90A); IM 1, DI, I = 0x3F; up to 0 bytes below the interrupted SP; border 0. Plain: zombie_calavera_prologue.nex: FAILED: 48K block is too short (19223 bytes); simulated boot: not run. The user tests it on the Next with the stage-1 question.
- Recording proof: 110/133 chunks of Zombie Calavera Prologue (2010)(Ubhres Productions)(ES)(en).tzx in the recording's start RAM (83%; needs 64): proved, the recording holds the file to process
- Pace start: 1 then SPACE then SPACE then SPACE
- Pace keys: P,Q
- Pace pass: 0xDFBC
- Start keys tested (toolkit simulator, screens seen): title menu `1` (keyboard), SPACE through the intro, then P right (player moves), Q with it in the dry run; the recording uses SPACE, O, P, Q.
- Snapshot format: the recording's start state is SZX (MFCE block warning); the plain conversion fails on it ("48K block is too short"): convert to .z80 with SkoolKit before A1/B1 (known toolkit fault, ROM path check reads .szx as .z80).

## Suitability and coverage (stage 0)
Moving figures: yes (player, winged skeleton enemies, spider; 4 seen at once on the first screen). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls: none.
Clash: none measured (0.2% of frames): black silhouettes on blue paper; gain is colour and smoothness (the smoothness route applies too).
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
- Routine 0xE05B: screen copier. Evidence: 0xE1F8 LD (DE),A
- Figures, seven sprites: player (sprite address in 0xC7C9), 3 enemies (0xC660 + 2n, records 0xC66B + 16n), 3 bullets (0xC7CB + 2n, records 0xC654 + 4n, run in the recording: 628 moves in 5,000 frames). The graphic pointer is the frame number: player 0x8437 0x8438 0x84C7 0x84C8 0x8557 0x8558 0x85E7 0x85E8 (0xC7F3 holds the shown one), enemies 0x8677/78 winged skeleton, 0x8707/08 spider, 0x8797/98 bat, 0x8827/28 moving platform (0xC66D + 16n), 0x88B7/B8 explosion, bullet 0x8947 (8 x 8). Two frames share each block: even and odd bytes, 3 columns of 24 rows, picture 16 x 16 in the first two columns (0xE392 reads one byte, 0xE3A0 0xE3A1 step two).
- Design: the graphics themselves are blanked in the file, the library is left whole. Bytes 0x8437-0x88B6 and 0x8947-0x8986 become 0 (only the cell drawer 0xE38C-0xE441 reads them: 5,000 frames, no other reader), so the library does the same work in the same time and stores pure scenery; the engine takes the pictures from the user's file into 17 fixed sprite patterns. Explosion bytes 0x88B7-0x8946 stay: the explosion shows on the ULA as in the original.
- Hooks (B1): e_show, CALL at 0xDFAF: calls the redraw 0xDFBC itself, then reads the seven library records (row +0, column +1, x pixel +4, y pixel +5, first cell pointer +6/+7 high byte first; the cell's graphic pointer +7/+8 plus 2 x the y pixel = the shown frame) and sets the sprites: x = column * 8 + x pixel, y = row * 8 + y pixel; rows and columns 254 and 255 are -2 and -1 (a figure coming in over the edge, frame 4137), other rows from 20 and columns from 32 = off, explosion = off. e_wipe (JP at 0x8EA0, the screen wipe) and e_picture (JP at 0x6C6A, a full picture) turn every sprite off; 0x91D8 (between wipe and ending picture) calls 0xDFBC directly. No RAM of their own: alt ROM image 1 at 0x386E.
- Sprites: 18 x 18 (16 x 16 and the outline), so four hardware sprites a figure, one for a shot: 19 in use, 65 patterns of 4 bits, uploaded once. Clip window x 8-247, y 0-159 (the library's own clip at 0xC7D1: 0, 1, 20, 30).
- Beam: before a figure's sprites change, the hook waits while the beam is on its lines (NR 0x1E / 0x1F, 4 lines above to 19 below its top, at most 768 looks): a figure is never torn, which the original's cell by cell redraw does not promise.
- Chosen: none: no card is needed. The figures never reach the screen, the library's own time stays, 17 fixed patterns fit without a cache, and the seven attributes switch in one burst after the redraw. Rejected: optimise.pattern-cache (17 patterns, under 64); patch.xor-overlay-keep-ula (OR composition: 0xE39C OR (HL)); patch.preserve-r (exec.game_reads_r false); patch.pace-limiter (deferred: hook.faster_than_original is false while the library runs in full).
- Later option (not built), off by default: `Smooth movement`: a pass takes 2.7 frames and figures step once a pass; skipping the library's sprite work (about 31,000 T of 0xDCA0 calls a pass and the figure cells' redraw) frees time to show in-between places, with the pass held to the original's length (patch.figure-glide with patch.pace-limiter). Only after the default build passes.
- Blitter evaluation: not used because nothing is copied in play: patterns are uploaded once at start, and 7 sprites x 5 bytes a pass is less than a transfer's set-up (docs/DDMA.md).
- See-through effect: no: 0xE39C OR (HL) puts black ink on black ink or blue paper; the figures are silhouettes, no scenery is meant to show through a body.
- Default 1: every figure a sprite, from all nine CALL sites of 0xDC95 through the one entry 0xDC98: player, 3 enemies, 3 bullets. Explosion frames stay on the ULA (effects).
- Default 2: scenery, the crosses to collect (black on the sky's own blue paper: no attribute square shows), HUD, text and title stay on the ULA (drawn by the same library as background tiles).
- Default 3: depth: all figures in front of the scenery; the original gives one plane to all (black over black shows no order): player in front, then bullets, enemies in slot order, the platform behind.
- Default 4: colour: one fixed colour per figure type, chosen once: player dark white, winged skeleton bright cyan, spider bright yellow, bat bright red, platform bright green, bullet bright white; all six are colours the original shows. The original draws them all black, so on black ground they vanish.
- Default 5: sprites off in the title, game over and level texts: the game parks its sprites (row 30 at 0xC5B5 and 0xC62C) before the game over text, but not before the wipe 0xC583 and the ending picture (recording frames 52099-52660): the hide hooks at 0x8EA0 and 0x6C6A do it there.
- Player colour: dark white (the default), other choices shown in the picture sheet.
- Player figure: frame 2640, 193,64-207,78: black figure that moves with the recorded P/O presses
- Figure outline: shape: 1 pixel, up/down/left/right only, black, on every figure: single-colour sprites, and it keeps the original's silhouette edge; made from the shape (the drawer reads no mask).
- Figure holes: gaps between legs, wings and the spider's legs stay open; closed one-pixel details inside a head or body (eyes, ribs) are filled with the outline black. B1 lists them with nexclash/figmask and adds a mask line only where the shape cannot tell.
- Paint names: zombie, skeleton, spider, bat, platform, bullet (one name per type, all frames of the type under it).
- Scenery hook: e_show also calls an empty stub (scenery) after the redraw, so painted scenery can be added later without a new patch site.
- Controls: the title menu has keyboard (1), Kempston (2: 0xDB80 IN A,(31)) and Sinclair (3): kept, nothing to add.
- Pace: same library work as the original; hooks add 7 stores and one burst a pass at 28 MHz (under 1 percent of a 190,000 T pass); target 1.00, floor 0.96.
- Design asks: effects, outlines, colour none
- Effects in this game: explosions stay as the original (ULA, black); bullets are small moving figures and become sprites.
- Risk: the game never waits for the frame: the beam wait above answers it in the emulator's and the model's line counter; not yet seen on a real Next.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Build (B1)
- Blanked graphics alone (first test, 354 passes from frame 1810): registers and memory equal to the original, the time equal to the T-state (63,934,444 T each).
- Verify: the build's machine runs in step with the original on the original's port reads; after every redraw all registers (R apart: never read), all memory (blanked graphics and the redraw's own cell work bytes 0xDFB3-0xDFBA apart) and every screen pixel agree, the missing ink exactly the sprites' figure pixels.
- Hook cost over 9,000 frames: 2,190 T a redraw at 3.5 MHz (worst 11,125), most of it waiting for the beam; a pass is 179,000 T: 1.2 percent.
- Untouched areas, whole recording (53,148 frames): 0x5B00-0x61F7 (start-up tail at 0x5B00, 53 bytes) and ROM 0x3800-0x3D00 (hooks 0x386E-0x3A0A).

## Design changes
- 2026-12-22 B1: one show hook instead of a move hook with a table: the library's own records hold place and frame, so nothing has to be stored.
- 2026-12-22 B1: hide hooks at 0x8EA0 and 0x6C6A added: the design took the game's parking for enough, the recording shows the wipe with the figures still in place.
- 2026-12-22 B1: four sprites a figure instead of one: the outline makes 16 x 16 figures 18 x 18.

## Lessons
- [local: only the Sprite Pack 2 library keeps such records, noted here for the next game on it] worked: reading place and frame from the library's own sprite record replaced a planned move hook and its state; checked against the game's own frame variable at every redraw of 53,148 frames
- [local: this game's end sequence only, the check that finds it is in this engine's verify] failed: the design said the game parks its sprites before every other screen; the whole recording showed a wipe at frame 52099 with them in place, warning sign: the survey covered 15,000 frames only
- [local: a design detail that the outline rule makes true for every 16 x 16 figure, already in the outline rule] failed: the design counted one sprite a figure, the 1-pixel outline needs 18 x 18, so four; cost none, seen before the first build
- [local: the library's signed cell places, a trap for the next game on it] failed: the first hook took every column from 32 up as parked, a bat entering at column 255 (-1) lost its visible part at frame 4137; found by the full-screen comparison, one rebuild; warning sign: the probe's largest x was 2046
- [local: the line counter's two halves are read one after the other, any beam wait near line 0 meets this] failed: a wait that took every line from 256 up as safe changed a figure at the top on line 311, just before the beam reached it, and the high half read on 311 with the low half on 0 looked safe too (10 of 19,886 redraws); worked: lines 256-311 count as -56 to -1, a high bit with a low half under 4 is read again; one B1 run
- [local: verify method of this engine, reusable for a game with interrupts off] worked: running the build in step with the original, fed with the original's port reads, compared all memory and every screen pixel after each redraw; it found the redraw's own 8-byte work buffer (0xDFB3) at once
- [none: the survey ran at the first try with the recording proved] failed: nothing to retry
- [local: applies only to games on this sprite library, so no shared card is changed at the design stage] worked: following the CALL to the redraw back to the loop led to one move entry with position and frame in registers; blanking the figure graphics keeps the library's time

## Friction
- reuse: [none: survey only, nothing built]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [none: no git or harness workaround]
- hand-rolled: [none: toolkit commands only]
- scratch: [none: local screen and key probes, not kept in the repo]

## Technique use
- [none: no card or probe used in the survey stage]

## Lesson use
- [none: no shared lesson applied at survey; the ranked list in survey.md is for A1]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 (design: read the sprite library, blank-graphics design).
