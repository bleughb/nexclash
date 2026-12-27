# Hydrofool (128K, isometric underwater adventure, single load)

Techniques: `patch.scratch-redirect`, `patch.scenery-edge-masks`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: B1: engine, unit cases, broken builds done; the free pre-check stops at look item f only (see Results). Next: settle that, the counted check, then a test on a board. Inputs: hydrofool.z80, hydrofool.rzx (MD5 e2a775c6, e956e2f1). Hooks: asm/hydrofool_hooks.asm; verifier in nexclash/hydrofool.py.

## Snapshot and start (0b)
- 128K, PC 0xFC50 (RAM), 7FFD 0x10 (ROM 1, bank 0 at 0xC000, screen 5), IM 1 in the snapshot with DI; IM 2 (I=0xE2, handler entry 0x5D5D) during play, SP 0x5D3E, border 0.
- plain .nex: tail at 0x5D61 (128 bytes unused over the recording), 0x5B00-0x5BFF kept (game reads it); boot not simulated (48K model only).
- Start keys (tested in a free run from this snapshot): `100-112:3; 300-330:C` (3 = Sinclair, A-D start the game); play keys 6 7 8 9 (read from the recording).
- Snapshot code: keep: the 8 differing bytes (0x6AF9, 0x7E4C, 0x7E4E, 0x834D, 0x8351, 0x9195-6, 0x9ABB) are written by the game itself (stores at 0x6AE8, 0x7E69/0x7E70, 0x833A/0x833E, 0x90BC/0x9110, 0x9BF9; scan --writers over the recording), self-modified operands and variables, not a patch
- Recording proof: 96/156 chunks of Hydrofool (1987)(Faster Than Light)(128K).z80 in the recording's start RAM (62%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes: the player (a diver in a bubble) and several sea creatures move over an isometric room; preview.png.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached (with the machine-aimed pass). Survey coverage is the first 15000 of 359967 frames.
- Clash: NONE measured (0.3% of frames); whole view is one ink colour, so the gain is figure colour and smoothness, not clash removal.
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0x9C35 copies the whole view from the back buffer 0xE380-0xFB7F (also reads 0x6180-0x61BF, 0x5C40-0x5C7F) to the screen by block copy; called from 0x850E and 0x6AFB. Buffer composers: 0x8128, 0x809D, 0x8315, 0x63D0. 0x6653 writes attributes only. Bank 5 shown throughout; banks 0 and 1 paged at 0xC000. LD A,R at 0x8FE0 (random). 35 code bytes self-modified in play (operands of 0x6499, 0x64CD, 0x6A19-0x6A22, 0x6AF8; opcode switches 0x6AFB, 0x7D12).
- inferred: one composer routine family draws scenery and many object kinds, so the figure/scenery split is the main design work.
- inferred: interrupts are mostly off (8963 accepted in 16645 frames), so the game is paced by its own run time and hook time slows it directly.
- unknown: which composer draws which object; pacing structure (pass address); free hook page slot (mem.hook_page_slot_free false); 128K paging at 0xC000 while the buffer lives above 0xE000; frames after 15000 not surveyed.

## Patch plan (STANDARD 4-5)
- First questions: clash: no squares, yes as one shared colour: each room's view has one ink, so diver, creatures and things have the colour of rocks, weeds and shells; finding them is the gain. BASIC: no. Edition: 128K, one load. In play: yes. Relative: none in code; nearest by build: inside_outing and oddi_the_viking (all composed in a buffer, one copy to the screen).
- Seen: the whole recording from the menu to the ending (100 percent, four plugs pulled), 202 rooms; compared after every copy to the screen and at every interrupt between. The file has 359,967 records, 2,586 of them hold no instruction; the other 357,381 all replay: nothing is missing at the end. Most TV frames are two records, a short one (10 or 25 T) and a long one.
- Structure (read at A1): a pass from 0x6B80: waits until three interrupts have been counted (0x5C78), 0x9C35 copies the changed rectangle of the view buffer 0xE390 (192 lines of 32 bytes, bank 0) to the screen, 0x835E puts back what the moving objects covered, last first, 0x9808 runs every object's handler and sorts the visible ones (0x60EC), 0x9900 plots them back to front (0x97BA).
- Objects: linked list from 0x610E, IX: +2 room, +3 and +4 handler, +5 +6 +7 place, +8 picture, bit 7 mirrored, +0x0D flags, +0x17 lift. Current room 0x6126, its ink 0x6175.
- The one plotter 0x8128: A mode, C picture, B mask picture, DE place. Mode 1 a moving object (0x97E3): the background is kept at 0x9D3C (0x81F2), then plotted; 0x9745 then plots the fixed scenery in front of it again in mode 0, clipped to its box; 0x8107 puts back the two bytes left and right of the box. Mode 0 fixed scenery, 5 panel and icons, 2 and 3 plain blocks.
- Pictures: 4 bytes at 0xA5DC + 4 x number: address, rows / 8, bytes wide with bit 7 = stands mirrored now (turned in place by 0x7E4F); mask picture number at 0x6C06 + number.
- Kinds by picture number (mode 1): diver 1-5, 7, 8, 10, 21-25, 30; his air 90-93; things 54, 56, 58, 60, 62, 64, 66, 68, 110, 112, 114, 116, 118, 120, 122; plug 72; jellyfish 17-19; fish 31-34; slug 35-38; seahorse 39, 40; whale 41-44; ball 94-96, 98-103; cloud 15, 16, 20, 26-29. On the ULA, though they move: shadow 11-14, whirlpool 76, 77, anemone 78, 80 (also fixed scenery), sand 104, 105.
- Routine 0x8128: figure plotter. Evidence: 0x8267 LD (HL),A
- Routine 0x9C35: screen copier. Evidence: 0x9CF4 LDI
- Routine 0x835E: erase. Evidence: 0x834E LDIR
- Routine 0x69AC: attribute writer. Evidence: 0x6A19 LD (HL),64
- Routine 0x7CEC: character printer. Evidence: 0x7D13 LD (HL),A
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0x9CF4 LDI copies the buffer 0xE390; plot.call_target_redirectable true: every figure passes 0x825D LD ($826F),A; screen.gameplay_reads_figure_pixels false: the trial below); patch.scenery-edge-masks (what is plotted after a figure cuts it); patch.pace-limiter (hook.faster_than_original true: the copier runs at 28 MHz, what is left of its time is waited out); patch.preserve-r (exec.game_reads_r true: 0x8FE0 LD A,R). Rejected: patch.xor-shadow (mask and ink, no XOR); optimise.pattern-cache (at most 62 squares of 16 x 16 on show).
- Design, hook 1 (0x825D, 32 6F 82): HL buffer place, DE mask, IX ink, B bytes wide, C rows, already shifted and clipped; mode in (0x7FBD), picture from C as passed to 0x8128, still on the game's stack. The hook takes the place of the whole loop 0x8260-0x8273. A figure (mode 1, a kind's picture) goes into planes of its own and never into the view buffer; everything else is plotted as before and cuts the figures plotted earlier.
- Design, put back: 0x81F2 keeps the background, 0x8315 puts it back, both of the clean room: they stay as they are. The figures' planes are emptied after each copy. The side bytes of 0x8107: figures are cut at the box 0x610A-0x610D.
- Design, hook 2 (0x9CC2, F5 3E 09, where the loop goes round: at the copy's first arrival there the hook does the whole copy, back at 0x9D27): the copy at 28 MHz, half of its rows, then the new sprites, then the other half; the original's time is waited out. 0x9C35 is used by the menu too (0x8681).
- Design, room change (0x69BB and 0x6A2F): ink 0: all sprites off when the view goes dark; other ink: on again at 0x6A2F, when the colours are written. The full copy in between runs in the dark.
- Order: the game's own order in every pass; the hook sees it as it happens; no sort is needed.
- replay proof: 38387 pictures (copies to the screen; 352822 interrupts between them), 137553 figures, 0 unexplained; changes 37089 (sprites change half way through the copy), early 0, late 0 by more than one frame (1706 with lines one frame early, 7524 one frame late); scenes forced: 41 runs of real play from 41 places (204,375 frames between 39,146 copies, 0 differ): 23 deaths by rust, 22 returns to the menu, second game, pause and go on, quit, 83 room changes; not reached: the menu's music switch; not understood: none
- Trial of the route: the whole recording with 137,553 figures given the empty pair: every record replays, the screen equals the design's clean room at all 17,654 moments compared; memory equal at 238 moments but for the view buffer, the kept backgrounds, the side bytes and stack bytes (0x5D00-0x5D3E).
- Beam 0x9CC2: the copy takes 8,064 to 122,692 T, 25,597 in the middle. Sprites changed half way: 1,706 of 37,089 changes have lines one frame early, 7,524 one frame late, none more. (Changed at its end: 23,760 one late, 396 more than one: not taken.) Counted without memory waits, stretched by 1.055 to a full frame.
- Beam 0x69BB: the colours take 35,355 T from T 441-8,728 after the interrupt, before the first line: off at the start, on at the end: at most one frame from the original's lines.
- Interrupts: IM 2, 0x5D5D, 0x6AAA: saves AF, BC, DE, HL, IX, IY; pages bank 1 to 0xC000 for the sound (0xF427) and bank 0 back. That write to port 7FFD puts the ROM back over the hooks' pages, so inside a hook the vector leads to a routine that puts them on again. The byte 0x6AFB is written in play (NOP or RET): the main loop returns through the interrupt (0x6AE7).
- R: read at 0x8FE0 (direction of a new creature): the hook hands R back as the original leaves it.
- Sprite memory: at most 8 pictures at once, 62 squares of 16 x 16.
- Time: 72 percent of the passes work longer than the three interrupts, 3.58 frames in the middle: the game runs flat out and hook time is felt at once. The copy at 28 MHz gives back seven eighths of its time: 179,000 T of 28 MHz in the middle. The hook needs 240 T a byte: 102,000 T in the middle (424 bytes a pass), 446,000 at most (1,858 bytes); in the busiest passes (783 bytes in the middle, 1,216 at most: up to 292,000 T) also the plotter's own loop 0x8260-0x8273 runs at 28 MHz. Paper count.
- Pace: the 100 busiest passes of play with memory waits: 7.76 frames against 7.41 counted without. Expected 1.00.
- Memory scan: free over the whole recording and in forced play with menu and second game: zeros 0xA01A-0xA3FF (998 bytes, bank 2) and 0x5D60-0x5E23 (196). The empty pair takes 160 bytes at 0xA01A; the start-up tail goes to 0x5D61 as the survey found.
- Start: PC 0xFC50 in the game's own code, not in the ROM; own letters; ROM code runs only early in the recording (from 0x0038, IM 1), not later: the ROM comes with the build.
- Reads its own picture: no: see the trial of the route.
- Hooked places: 0x825D-0x825F, 0x9CC2-0x9CC4, 0x69BB-0x69BF, 0x6A2F-0x6A31; no other code reads them. The game writes operands and opcodes at 0x6499, 0x64CD, 0x6A19-0x6A22, 0x6AF8, 0x6AFB, 0x7D12, 0x7E4C, 0x7E4E, 0x8224, 0x823B, 0x8240, 0x826F, 0x829D, 0x82CE, 0x834D, 0x8351, 0x97E2, 0x99D1, 0x9CBB, 0x9CBE, 0x9CC1, 0x9D0A, 0x9D14.
- Default 1: met: diver, creatures and things are sprites, solid, cut by what stands in front.
- Default 2: met: rocks, weeds, shells, panel, texts stay on the ULA; so do shadow, whirlpool, anemone and sand, which belong to the room.
- Default 3: met: the game's own order and masks.
- Default 4: met: one fixed colour a kind, chosen by the inks of the rooms each kind is seen in: diver dark white; air and fish bright cyan; things bright yellow; plug, ball and cloud bright white; jellyfish bright magenta; slug bright red; seahorse and whale bright green. All but the diver's are colours the game shows. Provisional. Weak spot: each kind meets some rooms of its own colour (things in 14 yellow rooms), there only the black edge parts them.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Player colour: dark white: the original gives him no colour of his own: he is drawn in the one ink of the room he is in, so it changes from room to room
- Figure plotters: 0x8260-0x8273: the one loop that puts a picture into the view buffer
- Figure buffer: 0xE390-0xFB8F: drawn by 0x8260-0x8273; copied by 0x9CC0-0x9D26: the view buffer holds the room without its figures, they are sprites
- Player figure: frame 13421, 176,102-198,133: the diver, pictures 1-5, 7, 8, 10, 21-25, 30
- Figure outline: mask: the pictures carry their own black edge; where a lit pixel has none (up to 26 pixels a picture; the ball everywhere, 46 to 112) the build adds it, 1 pixel, up, down, left and right. NXC option `No figure outlines`, off
- Holes: mask 0, ink 0: open (between arms and legs, key, horseshoe)
- See-through effect: yes: the ball (pictures 94-103) has no mask, its dots are laid over the room; the default build fills it solid black between its dots; kept as an NXC option (`Original see-through`, off)
- Attribute squares: none left: the game colours no cell for a figure
- Figure colours: fixed by picture number
- Items: what can be taken is bright yellow, also the chest. The same shapes on the cubes of the plug rooms are signs, fixed scenery, and stay in the room's colour; icons on the panel stay
- Paint names from the start: RECOLOUR (diver, air, thing, plug, jelly, fish, slug, seahorse, whale, ball, cloud), COLOURS, colour_identity, scenery_map (pictures 56-126 in mode 0, 186 cube, 187 and 199 portholes).
- Cells that hide a figure: none in play; the whole view is black on black during a room change (0x69AC with ink 0)
- Controls: menu 1 keyboard, 2 Kempston, 3 Sinclair, 4 cursor, 5 music or effects, A-D one of four starts; with Sinclair 6, 7, 8, 9 swim and 0; SYMBOL SHIFT with 0 pauses and goes on, with 1 gives up. Read from the code and tried in the simulator; no person confirmed them.
- Hide 0x69BB: the original keeps its figures +0 frames (recording): the view goes dark and they with it.
- Hide 0x835E: the original keeps its figures +0 frames (recording): the buffer only; the screen keeps them until the next copy.
- Rooms: 202 seen in the recording, to its 100 percent.
- Clean scenery: possible: with the figures' plots empty the ULA holds the room without them all the time
- Smooth redesign: rooms do not scroll. Figures move once in three to six frames; a glide is possible as a later option.
- Blitter evaluation: CPU: 424 bytes a pass through masks; the copy of the view is a plain block and could go by DMA, the sprites' pixels not
- Draws 0x9CC8-0x9D06: buffer to screen, stays, clean room.
- Draws 0x6A19, 0x6A20, 0x6A38-0x6A79, 0x6A8A-0x6AA5: colours of view, panel and menu, stays.
- Draws 0x63D9, 0x63DB: buffer cleared for a new room, erases.
- Draws 0x8267: objects into the buffer: figures: sprite; scenery, icons: stays.
- Draws 0x82FF: plain blocks into the buffer, stays.
- Draws 0x834E, 0x8116, 0x8118: background put back, stays, clean room.
- Draws 0x7D13, 0x7E15, 0x7E34: letters into the buffer, stays; none was ever written over a figure, in the recording or in the forced menu, so no hook.
- Event first start: the menu (room 2): diver, air, shadow and whirlpool under the texts, figures on show.
- Event first menu: not met: the start state already holds the diver, drawn into screen and buffer, and the menu plots nothing: until a game is started he shows in the room's magenta, the same dots as the original. From the first pass on, and in every later menu, he is a sprite.
- Event menu: as in the original the diver stands still; keys 1-5 only print the lines anew.
- Event room change: 0x97FC: dark, room built, one full copy in the dark, colours on.
- Event lost life: none: one rust meter.
- Event game over: 0x6532: meter full: the diver's end is played (0x8C48), then the menu through the dark.
- Event second game: as the first start (forced).
- Event pause: 0x6BD4: the picture stands, figures stay, no text.
- Event box: none.
- Event pick-up: the thing leaves the object list; its icon on the panel stays on the ULA.
- Event level end: a plug pulled (plug's handlers 0x94F4, 0x950E): play goes on; the fourth leads to the ending.
- Event ending: room 1: score table over a black view, diver, ball and fixed scenery on show; figures stay.
- Not understood: none. Not reached: the menu's music switch (key 5).
- Biggest risk: time: the game has no spare time in 72 percent of its passes, and the hook's work is counted on paper.
- Look moment 1: the same cave, sign, oil can and meter; the baby whale solid green in front of the ledge, the diver white at the top right, both whole, nothing left behind (the whale swims by chance: turned the other way).
- Look moment 2: the same cave; whale green, diver white, the ball on the floor white with its own dots, all where the original has them, scenery untouched around them.
- Look moment 3: the same cave; the whale green on the left where the original has it at the right (its path is chance, the original has just touched the diver: other sign and score), diver white, no trace of either behind.
- Look moment 4: the same cave; the whale green in front of the white ball and of two shells, solid, no shell shows through; the diver white at the right as in the original.
- Design asks: effects, outlines, colour differs, items
- Pace start: 250-262:3; 450-480:C
- Pace keys: 6, 7, 8, 9
- Pace pass: 0x835E
- Standing answers used: defaults of 2026-12-19
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 2 of 9 figure(s), never read at any moment (first frame 781 (build frame 792) at (232, 0)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 481, (88, 110): look there); f not judged: 2 figure(s) only crossed cells whose ink is their colour (first at frame 776 (232, -1)): one read from the cell would look the same; h not judged: the gaps of 5 of 10 figure(s), never told from the scenery in the sprite's place and pose (first frame 781 (build frame 792) at (192, 72)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## New features
- New feature: Every creature and thing in a colour of its own
- New feature: Black outline round every figure (option)
- New feature: The dotted ball is solid (option to see through)

## Results
- demonstrated (simulator): the whole recording, 359,967 frames, 1,112 times into and out of the dark: 38,387 copies compared (screen, sprite layer), 241,517 hooked places run (registers, memory), 767 whole memories, 39,357,180 figure dots, all 11 kinds, at most 9 figures and 28 tiles: no difference. The hooks take 1.022 of the time of the code they replace; the slowest 50 passes in a row, from frame 246829, run at 0.975 of the original.
- demonstrated (simulator): 673 unit cases (with states taken from the recording) for the build, for the one without outlines and for the see-through ball: the game's own code with every picture, both places of a byte, room pieces over figures, copies, the dark and interrupts: all pass. 26 broken builds, times too fast and too slow among them: all caught by these cases.
- demonstrated (JNext): boots, menu and play reached, colours and order as designed.
- Look item f: bright green (whale, seahorse) is a colour the original shows: first in the recording at frame 2925, later in the green rooms (frame 4532). The look's own short run does not reach it.
- demonstrated (JNext and OverSpec, this build): menu, start C and play beside the plain build: diver, whale and ball solid, one colour each, room clean.
- not shown: the diver as a sprite in the very first menu (see Event first menu); a run on a board; the menu's music switch.

## Engine (as built)
- Every figure of a pass gets a block of its own in the planes' page: body, inside and outline as bit planes, already shifted. The game shifts by half a byte only, so x moves in steps of 4 dots. A piece of the room plotted later clears its mask from the blocks it meets.
- At the copy the blocks become 4-bit sprite tiles, two sets of 64 pattern places used in turn; the switch comes when half the rows are copied. Room for 10 figures and 64 tiles; at most 9 and 28 in the recording.
- Two RAM pages: tables, code and own stack in one (over the ROM's upper half), the figures' planes in the other (over its lower half, inside a hook only). The planes' page carries a jump at 0x0038 for the interrupt before the game sets its own vector.
- Interrupts stay on in the hooks: with them off at the edges some were lost (49.25 a second in place of 50).
- Time account: each hook takes the time of the code it replaces, from tables by width, rows and shift with the memory waits, less its own; what is left is waited out exactly.
- Paint: body, inside and outline of the 11 kinds are palette entries of the finished file; the builds without outlines and with the see-through ball equal the painted default build byte for byte.

## Pacing measurement
- JNext, this build, same keys, plain conversion against the sprite build, 720 updates from 3 runs: -0.17 percent (quiet third -0.27, busy third +0.62, slowest 20 updates in a row +5.7); 50.00 interrupts a second both; longest gap 20.3 ms both. Free pre-check: 1.0059, 600 updates; its busy third ran 3.7 percent faster than the original's, with random keys and no check that both played the same.
- Simulator, whole recording: the slowest 50 passes in a row run at 0.975 of the original; the hooks take 1.022 of the time of the code they replace.

## Dependency investigation
The design's trial: the whole recording with 137,553 figures left out: every record replays, so the game never reads its figures back.

## Lessons
- [local: count a recording's records before calling it short] worked: 2,586 records without an instruction explain the whole difference between the file and the replay; no play is missing.
- [local: sprites change half way through a long copy] worked: at the copy's end 396 changes came more than one frame late, half way none, early or late.
- [local: choose a kind's colour from the rooms it is seen in] worked: slugs were green in the first pictures and vanished in green rooms; red meets the fewest of their rooms.
- [local: a shape on a cube of a plug room is a sign, not a thing to take] failed: six takeable shapes also came as fixed scenery; the pictures showed signs on cubes. Warning: look at the place before calling a picture an item. Cost: 5 minutes.

- [local: a write to port 7FFD inside an interrupt puts the ROM back] worked: the hooks' pages in slots 0 and 1 were gone after the game's own interrupt routine; the vector now leads through a small routine in low RAM of the stub that sets them again.
- [local: interrupts off round the page switches] failed: a hook called hundreds of times a second lost one interrupt in 70. Warning: count interrupts a second in the speed test, not only its total. Cost: one rewrite of the hooks' edges.
- [local: the design's third hook to learn the picture number] worked: not needed, the number is still on the game's stack at the loop.
- [local: a site over a table the game changes] failed: the first build knew only one start state, because a picture's turned-over bit was in the bytes compared. Warning: try every known start state against the sites. Cost: 10 minutes.

## Friction
- reuse: [local: the replay core of the inside_outing design]
- retries: [repair: search the recording for a figure colour before calling it a fault] two free pre-checks stopped at bright green, which the original shows from frame 2925 on; the build's own scratch bytes and MD5s from another build command were ours
- environment: [none: no workaround]
- hand-rolled: [local: proof, forced play, route trial (named in RESUME.md)]
- scratch: [none: nothing kept]

## Technique use
- patch.scratch-redirect: used
- patch.scenery-edge-masks: used
- patch.pace-limiter: used
- patch.preserve-r: used

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (engine, unit cases, broken builds; free pre-check open at look item f; no counted check yet).
