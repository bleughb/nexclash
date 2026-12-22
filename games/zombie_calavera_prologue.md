# zombie_calavera_prologue (48K, Churrera flick-screen platformer, zombie collects crosses)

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
- Hook 1, e_move, at 0xDC98 (CALL 0xDCA0): stores H, L, D, E for the sprite in IX (table of seven, keyed by the pointers at 0xC7C9, 0xC660, 0xC7CB), then the original 0xDCA0. Hook 2, e_show, at 0xDFAF (CALL 0xDFBC, then RET at 0xDFB2): after 0xDFBC, reads the shown frame of each figure (0xC7F3, 0xC66D + 16n) and writes the seven sprites' attributes in one burst; row 20 and up = hidden; an explosion frame = sprite off. x = column * 8 + D, y = row * 8 + E; clip window x 8-247, y 0-159 (the library's own clip at 0xC7D1: 0, 1, 20, 30).
- Chosen: none: no card is needed. The figures never reach the screen, the library's own time stays, 17 fixed patterns fit without a cache, and the seven attributes switch in one burst after the redraw. Rejected: optimise.pattern-cache (17 patterns, under 64); patch.xor-overlay-keep-ula (OR composition: 0xE39C OR (HL)); patch.preserve-r (exec.game_reads_r false); patch.pace-limiter (deferred: hook.faster_than_original is false while the library runs in full).
- Later option, off by default: `Smooth movement`: a pass takes 2.7 frames and figures step once a pass; skipping the library's sprite work (about 31,000 T of 0xDCA0 calls a pass and the figure cells' redraw) frees time to show in-between places, with the pass held to the original's length (patch.figure-glide with patch.pace-limiter). Only after the default build passes.
- Blitter evaluation: not used because nothing is copied in play: patterns are uploaded once at start, and 7 sprites x 5 bytes a pass is less than a transfer's set-up (docs/DDMA.md).
- See-through effect: no: 0xE39C OR (HL) puts black ink on black ink or blue paper; the figures are silhouettes, no scenery is meant to show through a body.
- Default 1: every figure a sprite, from all nine CALL sites of 0xDC95 through the one entry 0xDC98: player, 3 enemies, 3 bullets. Explosion frames stay on the ULA (effects).
- Default 2: scenery, the crosses to collect (black on the sky's own blue paper: no attribute square shows), HUD, text and title stay on the ULA (drawn by the same library as background tiles).
- Default 3: depth: all figures in front of the scenery; the original gives one plane to all (black over black shows no order): player in front, then bullets, enemies in slot order, the platform behind.
- Default 4: colour: one fixed colour per figure type, chosen once: player dark white, winged skeleton bright cyan, spider bright yellow, bat bright red, platform bright green, bullet bright white; all six are colours the original shows. The original draws them all black, so on black ground they vanish.
- Default 5: sprites off in the title, game over and level texts: the game itself parks its sprites off the screen (row 30 at 0xC5B5 and 0xC62C) before those redraws; before the first move after start all seven are off.
- Player colour: dark white (the default), other choices shown in the picture sheet.
- Player figure: frame 2640, 193,64-207,78: black figure that moves with the recorded P/O presses
- Figure outline: shape: 1 pixel, up/down/left/right only, black, on every figure: single-colour sprites, and it keeps the original's silhouette edge; made from the shape (the drawer reads no mask).
- Figure holes: gaps between legs, wings and the spider's legs stay open; closed one-pixel details inside a head or body (eyes, ribs) are filled with the outline black. B1 lists them with nexclash/figmask and adds a mask line only where the shape cannot tell.
- Paint names: zombie, skeleton, spider, bat, platform, bullet (one name per type, all frames of the type under it).
- Scenery hook: e_show also calls an empty stub after the redraw with the changed-room state, so painted scenery can be added later without a new patch site.
- Controls: the title menu has keyboard (1), Kempston (2: 0xDB80 IN A,(31)) and Sinclair (3): kept, nothing to add.
- Pace: same library work as the original; hooks add 7 stores and one burst a pass at 28 MHz (under 1 percent of a 190,000 T pass); target 1.00, floor 0.96.
- Design asks: effects, outlines, colour none
- Effects in this game: explosions stay as the original (ULA, black); bullets are small moving figures and become sprites.
- Risk: the game runs with interrupts off and never waits for the frame, so a sprite can move while the beam is on it, as in the original; the bank page for the hooks must be put back before returning.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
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
