# Scuba Dive (48K, Durell 1983 underwater treasure-diving action game)

Techniques: `patch.xor-overlay-keep-ula`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, whole verify passed. Next: a test on a board. Inputs: scuba_dive.z80 (reference repository) and its recording.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
48K; PC 57 (0x0039); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 1. Plain: scuba_dive.nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (33 bytes the game reads there, first 0x5B05); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: A1 and the build start from the game entry reached by running the loader (or the recording start state), not from the ROM PAUSE state

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 99% of 300 s, 4+ frames a second). GATE: CHECK, 3 CALL sites to screen writers never reached (below). Engine: unknown (no detector), so a new engine at stage 1. Machine-played calls: 0. Recording: first 15001 frames of 135497 (first-look survey only).
- Open call 48301 -> 46192 (0xBCAD -> 0xB470): none. the survey reads figure plotter from a code signature (read the code), 544424 pixel / 0 attribute bytes; machine search: 1002431 frames explored from 10 start(s) (the snapshot; scuba_dive.rzx frame 1; scuba_dive.rzx frame 257; scuba_dive.rzx frame 13498; scuba_dive.rzx frame 13499; scuba_dive.rzx frame 14698; scuba_dive.rzx frame 14699; scuba_dive.rzx frame 14973; scuba_dive.rzx frame 14974; scuba_dive.rzx frame 14999); nearest code run: 12 bytes away at 48289 (0xBCA1); prompts answered: 196. Disposition: entry. Evidence: the hook sits inside 0xB470 at its draw-or-erase choice 0xB499, which every call reaches (0xB470 BIT 0,(IX+13) / 0xB474 JR Z,0xB479 / 0xB479-0xB47C LD D,E from the record / 0xB483 JR NZ,0xB496 / 0xB496 LD HL,(0xB7B9) / 0xB499); same arguments as the reached callers 0xB773/0xB7F1 (IX record set by the caller, IY from the record, 0xB5E0 called first: 0xBC9A CALL 0xB5E0 / 0xBC9D BIT 0,(IX+13) / 0xBCA9 RES 0,(IX+13) / 0xBCAD CALL 0xB470). This caller clears bit 0 of (IX+13) first, so its call is an erase: the hook hides the record's sprites.
- Open call 48455 -> 46192 (0xBD47 -> 0xB470): none. the survey reads figure plotter from a code signature (read the code), 544424 pixel / 0 attribute bytes; machine search: 1002431 frames explored from 10 start(s) (the snapshot; scuba_dive.rzx frame 1; scuba_dive.rzx frame 257; scuba_dive.rzx frame 13498; scuba_dive.rzx frame 13499; scuba_dive.rzx frame 14698; scuba_dive.rzx frame 14699; scuba_dive.rzx frame 14973; scuba_dive.rzx frame 14974; scuba_dive.rzx frame 14999); nearest code run: 6 bytes away at 48449 (0xBD41); prompts answered: 196. Disposition: entry. Evidence: the hook sits inside 0xB470 at its draw-or-erase choice 0xB499, which every call reaches (0xB470 BIT 0,(IX+13) / 0xB474 JR Z,0xB479 / 0xB479-0xB47C LD D,E from the record / 0xB483 JR NZ,0xB496 / 0xB496 LD HL,(0xB7B9) / 0xB499); same arguments as the reached callers 0xB773/0xB7F1 (IX record set by the caller, IY from the record, 0xB5E0 called first: 0xBD3A CALL 0xB5E0 / 0xBD3D BIT 0,(IX+13) / 0xBD41 RET Z / 0xBD47 CALL 0xB470). Bit 0 is set here (0xBD41 RET Z), so it draws: the hook shows the record's sprites.
- Open call 61115 -> 55865 (0xEEBB -> 0xDA39): none. the survey reads screen copier from a code signature (read the code), 6144 pixel / 768 attribute bytes; machine search: 1002431 frames explored from 10 start(s) (the snapshot; scuba_dive.rzx frame 1; scuba_dive.rzx frame 257; scuba_dive.rzx frame 13498; scuba_dive.rzx frame 13499; scuba_dive.rzx frame 14698; scuba_dive.rzx frame 14699; scuba_dive.rzx frame 14973; scuba_dive.rzx frame 14974; scuba_dive.rzx frame 14999); nearest code run: 8 bytes away at 61107 (0xEEB3); prompts answered: 196. Disposition: entry. Evidence: the hook is at 0xDA39 itself (0xDA39 LD (0x5B4A),A / 0xDA3C LD HL,0x4000 / 0xDA3F LD BC,0x1800 / 0xDA42 LD (HL),0), the routine's first instruction, so this caller (0xEEB9 LD A,13 / 0xEEBB CALL 0xDA39, A the same argument as the reached caller 0xDAAF) gets the same hide hook (every sprite off, then the store).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure plotters 0xB470 (544424 pixel bytes, XOR, direct to screen) and 0xDFD5 (311544, XOR); 0x9C56 and 0xDA39 big screen copiers/drawers; 0xB70F attribute writer (5333); back buffer copy by 0x0E44. Interrupts mostly off (271 accepted in 15001 frames), so the game paces itself: pace pass not yet (stage B2). Clash 1.2%.
- inferred: XOR plotters follow the overlay route; 0xBCAD/0xBD47 are further callers of 0xB470 and 0xEEBB of the screen copier 0xDA39.
- observed (A1, `scan --writers` over frames 0-15000 and `dis`): 0xB470 plots char-aligned (0xA164 row/column to screen address) from a pre-shifted image (0xB7B9 buffer, swapped by 0xDFD5) with a save-under: 0xB501 XOR (HL) recovers the background from the saved added-bits, 0xB510 stores image OR background, 0xB509 keeps the added bits; with image 0xA41B (record bit 0 of +13 clear) the same call erases. Its figure colour: 0xB730 XORs record byte +4 into cells equal to 6 (0xB837), so draw and erase toggle the cell colour.
- observed: the diver-side plotter is the loop 0xE21C-0xE244 inside 0xDFD5: 0xE234 XOR (HL) removes the old frame, 0xE236 AND (IY+0) tests the new frame against the screen and 0xE23B SET 1,(IX+16) records a hit, 0xE243 stores new XOR rest. So gameplay reads figure pixels (collision), and attribute cells are read by game logic too (0xB8D2 CP 6, 0xE3B9).
- observed: other screen writers: 0x9CC0 (scene drawer 0x9C56, 45 calls, 24 columns), 0xDA42 (full clear 0xDA39), ROM 0x0E5C/0x0BBC (clear, print), text 0xDEC8/0xDA8A/0xA17C (ROM font), small XOR plots 0xB37B (6x4-cell item drawn by 0xB35D at the scene's tile code 28) and 0xB2D5/0xB2E2 (one cell). R is read at 8 sites (0xB32B LD A,R first) as a random source.
- unknown: the 3 open calls, the rest of the recording (only first 15000 of 135497 frames), figure counts per type, and whether the start snapshot carries a patch (no clean-dump comparison made at A0).

## Patch plan (STANDARD 4-5)
- Routine 0xB470: figure plotter. Evidence: 0xB510 LD (HL),A
- Routine 0xDFD5: figure plotter. Evidence: 0xE243 LD (HL),A
- Routine 0xB35D: figure plotter. Evidence: 0xB37B LD (HL),A
- Routine 0xB70F: attribute writer. Evidence: 0xB730 LD (HL),A
- Routine 0x9C56: other. Evidence: 0x9CC0 LD (DE),A
- Routine 0xDA39: erase. Evidence: 0xDA42 LD (HL),0
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true for 0xDFD5: 0xE234 XOR (HL) / 0xE243 LD (HL),A; for 0xB470 an XOR save-under then OR, 0xB501 XOR (HL) / 0xB50D OR (IY+7), applied as the card's masked validations; screen.gameplay_reads_figure_pixels true: 0xE236 AND (IY+0) then 0xE23B SET 1,(IX+16); design.figures_in_front from the standing answers): every ULA pixel and attribute write stays as the original; hooks at the plot sites only add the record's ready-made picture as sprites (shown at a draw call, hidden at an erase call and at 0x9C56, 0xDA39 and the ROM clears). patch.preserve-r (exec.game_reads_r true: 0xB32B LD A,R, 8 sites): hooks restore R so random numbers match the original. Rejected: patch.xor-shadow (gameplay reads figure pixels, 0xE234), patch.attribute-shadow (cell colours stay as the original: logic reads them, 0xB8D2 CP 6, and removal is not needed for this design).
- Hook rule: hook effects on game-visible state (RAM, registers incl. F and R, ROM reads) equal the original's; no store is removed, so no dead save-under data (0xB509 LD (DE),A keeps writing).
- Defaults (standing answers): 1 each figure a sprite, solid in its shape, all plotter callers (CALL sites 0xB773, 0xB7F1 for 0xB470 and 0xE2C9, 0xE94F, 0xE99B for 0xDFD5; 0xBCAD/0xBD47 run inside the hooked routine); 2 scenery, score and text stay on the ULA; 3 depth; 4 colour; 5 sprites off in menus and scene draws: see Defaults.
- Design asks: effects, see-through, outlines, unconvertible
- Blitter evaluation: not used because figures become hardware sprites over an unchanged ULA, so no figure bytes are copied; the only bulk copies are the scene drawer 0x9C56 (per-cell tile lookups, 4608 bytes a call, 45 calls in 15000 frames) and the clear 0xDA39, both kept as the original because faster scene draws would change game speed (an NXC option at most). No DMA job, so no core 3.03.00 DDMA gating; the no-blitter build is this design (docs/DDMA.md).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 61, (67, 48): look there); h not judged: the gaps of 3 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 321 (build frame 310) at (67, 59)); 4 moments, pace 1.01 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.01 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (rebuilt 2026-12-28)
- The first B2 build (2026-12-22) was given up: it made each figure's shape at run time (nothing to paint, no room for an outline), its fill closed the gaps between the legs, its colour came from the screen's cells, and the figure drawn last came to the front, so two that touch changed places.
- Pictures: the game shifts fixed 1-bit pictures by 0-8 dots across and down into the buffer it plots: every one of the 75,000 draws of the whole recording is such a picture (0 are not). They are all in the build: 199 of the creatures (0x6000-0x8D72, 39 runs, 10 kinds), the boat with 0-3 divers on its deck (0x8C9A; the game writes its deck bytes 0x8CD6 from 0xE652), 5 of the octopus (0x8D74, 6 x 4 cells), 76 of the diver (0x92CC): 284 pictures, 817 tiles of 16 x 16.
- Hooks: 0xB499 (creatures) and 0xE211 (diver) at the draw-or-erase choice, 0xB35D (octopus, DE = its picture, place 0x9C51), hide hooks at 0x9C56 (scene), 0xDA39 (clear) and the three CALL 0x0D6B sites (0xEAFE, 0xEC90, 0xEE49). The picture is the one that ends at (IX+11/12); its place is column and row x 8 plus the shift (IX+2), (IX+3) (0 there means 8 when bit 4 of (IX+13) and bit 7 of (IX+17), or bit 3 and bit 7 of (IX+18), differ). No screen, attribute or game byte is written by a hook.
- Places: at most 13 figures at once in the recording (the diver included) and 54 sprites; the game itself has 16 save-under places. Sprites 0-11 octopus, 12-83 nine large places of 8, 84-123 ten small ones of 4, 124-127 the diver; patterns have the sprites' numbers, uploaded only when a figure's picture changes.
- R: every exit sets R = (R read) - E, E = M1s from the site to LD A,R + M1s after LD R,A - the original's to the meeting point.
- Speed: the plot (0xB499 to the plotter's return) and the diver's XOR loop run at 28 MHz, each in one pace window padded to the original's time (K = 104 sixteenths, fixed part 128 and 120 sixteenths of a line); the other hooks' time goes to the pace debt.
- Blitter evaluation: CPU: up to 1,536 bytes a picture change (the octopus; most are 128-512) with OUTI through port 0x5B at 28 MHz, inside windows padded to the original's time: a DMA saving would not show.
- Not sprites: the shells and treasures on the ground open and close in place (one and two cells, 0xB2D5 / 0xB2E2), in colours of their own cells: scenery, on the ULA.
- New feature: Diver and creatures are solid, each in one colour
- New feature: The octopus stands in front of the rock

## Look
- Player colour: game ink 6, bright 0: yellow: 0xB72D and the water's cells (6) show him yellow; in the sky's cells he was blue for a moment (one colour kept: yellow, his outline makes him read there)
- Figure colours: fixed: each creature keeps the colour byte of its own record (6 XOR (IX+4): green, magenta, bright yellow, white, green, cyan, red or magenta; constant in all 88 records seen), read from the record, never from a cell; octopus yellow; boat blue above the water line (its first 15 lines; it always lies at line 49) and magenta below, as the original shows it. Backgrounds they stand on in 21,000 frames looked at (body dots): black water 434,000, the sky's cyan 2,300, red rock about 1,000 besides the red creatures' own cells
- Figure outline: shape: added: 1 pixel up, down, left and right, black: on the black water it cannot be seen, on the sky, the rock and other figures it sets the figure off. NXC option `No figure outlines`, off; a dot of it on an edge of the play area shows only beside a body dot inside the area (`trim` sends that tile again without it)
- See-through effect: no: solid; slits up to 2 dots in the sharks (gills, mouth) and closed gaps under 3 dots belong to the figure; larger closed gaps of boat, octopus, diver, squid, eel and worm and every open gap show what is behind
- Attribute squares: kept: the game reads a figure's colour back from its cells and acts on it (0xB8D2 and 0xB9C2 `CP 6`): over the whole recording 118 of its 3,746 such reads found a figure colour and would take the other branch without it, so the store 0xB730 stays. None of that colour shows: the sprite covers every set dot of those cells (the verify checks it)
- Paint names: small squid, shark, great shark, shoal, worm, pike, eel, puffer, squid, jellyfish, boat, octopus, diver: body 1, inside 2, outline 3, entries 4-15 free (12; the boat's blue is 4). Pixels: KIND:picture:line,byte. Palette rows: ink + 8 x bright of the record's colour; rows 0, 1, 2, 5, 7, 8 and 9 are not used (a picture's row byte names one of its own)
- Visible colour cells: method: every 25 frames, each play-area cell still holding a colour 0xB72D set: its set dots under a sprite or not: build 0, original 14,070 of 22,303 in the parts replayed

## Defaults
- Default 1: met: diver, creatures, boat and octopus are sprites; a figure for a pass without its picture is counted and fails the verify: 0.
- Default 2: met: scenery (0x9C56), shells and treasures, score and text keep their ULA writes; the sprite clip window is the play area (columns and rows 0-23).
- Default 3: met: fixed order: octopus, large creatures, small creatures, diver in front; the original has no order (it mixes the dots by XOR and OR), and no scenery is drawn over a figure.
- Default 4: met: see Look; the row comes from the record's byte.
- Default 5: met: `hide_sprites` (hide_all) turns every sprite off at the scene drawer 0x9C56, the full clear 0xDA39 and the three ROM CLS calls; the game has no pause or message window over play.

## Pace
- Pace start: 300-310:1
- Pace keys: X
- Pace pass: 0xE211
- Joystick: none: the title offers skill 1 to 4, K (choose the four keys), L and S; the game reads the keyboard only, and the player may put any keys, so a joystick set to keys works
- Look moment 1: boat, sky, reef and panel the same; the squid under the boat's stern is whole and green where the original shows it in the hull's magenta; the man on board yellow, once.
- Look moment 2: the squid clear of the boat, whole in both; no dots left at the hull.
- Look moment 3: a white fish in the open water, same place, whole.
- Look moment 4: the fish passes over the reef's top, nothing left behind; shell, gauges and numbers the same.
- The main loop has no HALT and the interrupts are mostly off: the hooks' time is the pace: worked out 0.9989 over the 12,000 busiest frames (simulator, 28 MHz as 6.5 x 3.5).

## Lessons
- [local: the start-up finder cannot solve a picture with a few bytes of another written into it] worked: 1.2: `_boats` writes the two crewed boats' steps by hand (read, `keep`, read, `places`, `near`, `box`, `map`).
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: 282 of 284 pictures worked out, 91 dots of our own, 1.7 s at start-up. Not solved: two of the boats (their second colour follows no known rule).
- [local: a shifted buffer hides fixed art] worked: rebuild 2026-12-28: the plotted image changes nearly every draw because the game shifts it, but shifting each record's source picture back matched every draw of the whole recording: the pictures are fixed, so they can be finished tiles in the .nex, placed to the dot; the hook then uploads only when the picture changes. Ask where a buffer comes from before calling it run-time art.
- [local: this game keeps two picture pointers in a record, the start of the run and the running one] failed: rebuild: the record's (IX+9/10) is the first picture of its run, not the current one; the draw follows (IX+11/12), the address behind it.
- [local: a pace window's own code counts as the game's] failed: rebuild: with K alone each window came out 1,800 T too long (hook code inside the window is scaled by K, the ends run at 3.5 MHz); a fixed part added to the debt, measured by the verifier's clock, brought it to 12-92 T.
- [none: the survey and machine search ran without a failed approach] failed: none at A0.
- [none: nothing new beyond the standard A0 run] worked: none beyond the standard A0 run.
- [local: survey role labels named caller routines, not the code that stores] process: the survey's "innermost CALL" put the diver's screen store under 0xDFD5, a 600K-T object updater; `scan --range 0x4000-0x57FF --writers` gave the real store 0xE243 and its collision read 0xE236 in one 3-minute run, and the A1 Routine lines cite those. Read the writer PCs before a role, not the routine name.
- [local: card patch.xor-overlay-keep-ula is at its 600-word budget; the B1 evidence went to lesson.incremental-draw-engines] worked: a save-under plotter (0xB470: background = save XOR screen, then image OR background) fits the keep-the-ULA overlay as well as pure XOR, because no screen or save-buffer store is touched; this is also the design least likely to fail B2's divergence step (no hook side effects on game RAM).
- [kb lesson.incremental-draw-engines: a save-under plotter fits too] worked: B1 scuba_dive: one sprite entry per record shown at the plotter's draw-or-erase choice and hidden at its erase and at every scene draw, clear and ROM CLS call; the verify matched the shown layer on every event of the first 400 frames with no staging or commit.
- [kb lesson.unreached-branch-unit-case: hide cases per kind for ROM calls] failed: B1 scuba_dive: hide-hook unit cases run from any captured hide state hung the first quick auto run for 15 minutes: a ROM CLS call site entered from a scene state loops in the ROM on that state's system variables. Each hide hook now takes its own kind's states (1 s for all cases). Warning sign: builds done in 1 minute, then no output.
- [kb lesson.ld-a-r-means-preserve-r: the M1 count for the correction] worked: B1 scuba_dive: the R correction counted as M1s (site to LD A,R, plus after LD R,A, less the original's to the meeting point), with one more on the path where the original runs one instruction fewer, matched R on every hook first time.
- [local: R-register random source makes hook length game-visible] process: 8 LD A,R sites (0xB32B first) mean any hook that runs extra instructions changes the game's random numbers; patch.preserve-r goes with every hook here.
- [kb lesson.hook-routine-at-28mhz-in-one-window: a save-under plotter with three exits] worked: B2 scuba_dive: the plotter 0xB470 returns by RET Z 0xB546, RET NZ 0xB569 or RET 0xB5C0 at one depth, so swapping its return slot (SP+18 at the hook) for an end hook closed one pace window on every path; the diver's loop closed at its single join 0xE287.
- [kb lesson.frame-edge-snapshot-mid-upload: frame ends inside a slow plotter] failed: B2 scuba_dive: the visible colour check first found 40 cells: frames ending inside the plotter's draw loop, where the hook (at the choice 0xB499) already shows the new frame but the ULA still holds the old one; a debris pass (screen XOR save-under) changed nothing and was removed; the check now leaves out frames inside 0xB499-0xB53A.
- [kb lesson.cache-sizing-reuse: rebuilt image buffers] failed: B2 scuba_dive: pattern caching was measured before building: the plot image is rebuilt in one buffer each draw and the diver frames change, only 5% of 16 x 16 blocks repeat, so speed came from 28 MHz windows instead.
- [local: a look fault, not a build fault; logged as a toolkit fault] failed: B2 scuba_dive: the look's item c counted 3 pixels at x 124, rows 64-66 (frame 621) as a hole inside one figure's mask; they are the gap between two touching figures (the boat behind, a jellyfish in front), each figure alone has no hole, and the original shows the same background there. Check the hole against each figure alone before changing the fill.
- [local: the margin of a sprite crosses the clip window before its figure does] worked: figures waiting just right of the play window showed their margin dot in its last column; at the four edges only, the hook now takes such dots off the tile it uploads and reloads the picture at the next draw. A unit case one dot past an edge (x 192) is needed to catch it.
- [local: the game reads the figure colour it wrote] failed: taking the colour store away (the cure that works where the game never reads its cells) changes this game: count the reads that find a figure colour, over the whole recording, before trying it.
- [local: this game's own collision test reads the screen, so a shadow screen is out here] failed: B2 scuba_dive: the diver's collision test 0xE236 AND (IY+0) reads the figure pixels on the screen, so moving the figures to a shadow screen would change the game; the keep-ULA overlay was used.

## Friction
- reuse: [none: no earlier game code applies; new engine]
- retries: [local: two looks lost by the older engine of this game, and the outline line of the notes] two failed looks at B2 before the rebuild, one stop of the free pre-check
- environment: [none: no workaround needed at this stage]
- hand-rolled: [none: every step used a toolkit command]
- scratch: [local: two throwaway probes, the toolkit has no record-size listing] record sizes at 0xB470 over 15000 frames, and verify + unit cases over 400 frames; not kept

## Technique use
- patch.xor-overlay-keep-ula: used: keeps every ULA write; gameplay reads figure pixels at 0xE236.
- patch.preserve-r: used: exec.game_reads_r true at 0xB32B; the R compare passed on every hook at B1.

## Lesson use
- lesson.xor-overlay-needs-no-state: helped: the 0xDFD5 loop is old XOR new, so a sprite follows each call with no place list.
- lesson.figure-colour-cells-read-back-as-map: helped: confirmed here (0xB8D2 CP 6 reads cell colours), so attribute painting stays.
- lesson.nop-stores-keep-timing: no help: no store is removed in this design.

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: keep-ULA sprite overlay + preserve R, on the standing answers).
- 2026-12-22 stage B1 (hooks, engine, sites table, booting builds).
- 2026-12-22 stage B2 (first build; two failed checks).
- 2026-12-28 stage B2 (engine rebuilt: ready-made paintable pictures, octopus a sprite, fixed colours and order).
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-31 1.2: the last two pictures (boats with one and two divers) are made at start-up: no picture carried.
