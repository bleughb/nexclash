# Bounty Bob Strikes Back! (48K, platform miner game with moving figures)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. Inputs: bounty_bob_strikes_back.z80 (reference repository) and its recording.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
48K; PC 982 (0x03D6); IM 1, DI, I = 0x3F; up to 14 bytes below the interrupted SP; border 0. Plain: bounty_bob_strikes_back.nex: tail at 0x622C (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (30 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: not a loader: PC 0x03D6 is inside the ROM BEEPER that the game's own sound routine calls (0x8A86 LD IY,0x5C3A; 0x8A8A CALL 0x03B5; the top stack word is its return 0x8A8D), and the BASIC lines are the loader's leftovers (USR targets: none); the game is running, so the build starts from this snapshot as it is

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 98% of 300 s analysed). GATE: CHECK - 6 CALL sites to screen writers in code that ran were never reached; 0 machine-played, 6 open calls below (levels: none).
- Machine-played calls: 0
- Open call 38469 -> 36235 (0x9645 -> 0x8D8B): none. attribute-only: draws no pixels. Disposition: fallback: 0x8D8B is attribute-only (0x8D9A LD (HL),A into the attribute area, no pixel store); it is not hooked, so the original draws its colour blocks exactly (0x9640 LD A,7 / 0x9642 LD (0x85AA),A / 0x9645 CALL 0x8D8B) and the sprites read their ink from those cells
- Open call 41988 -> 35614 (0xA404 -> 0x8B1E): none. the survey reads figure plotter from a code signature (read the code), 1529466 pixel / 0 attribute bytes. Disposition: entry: 0xA3FE LD HL,0x8CD9 / 0xA401 LD (0x8B9B),HL / 0xA404 CALL 0x8B1E: the XOR body reached through 0x8B9A JP 0x8CD9, hooked at its entry (local.xor.body) with the same plot variables (0x8591 place, 0x8593 graphic, 0x8594 data); mutants 28-32 (census, frames 132435-138601)
- Open call 43643 -> 42101 (0xAA7B -> 0xA475): none. role unknown (read the code), 446391 pixel / 0 attribute bytes. Disposition: fallback: 0xAA76 LD A,117 / 0xAA78 LD (0x8593),A / 0xAA7B CALL 0xA475; 0xA475 CALL 0x8901 / LD (0x8591),HL / JP 0x8B1E with the OR body 0x8C9A planted (census: mode 0x8C9A, graphic 117, 10 calls): level scenery, drawn by the original on the ULA (approved design item 2), no hook
- Open call 47137 -> 35614 (0xB821 -> 0x8B1E): none. the survey reads figure plotter from a code signature (read the code), 1529466 pixel / 0 attribute bytes. Disposition: entry: 0xB815 LD A,(0xA5E9) / 0xB818 LD (0x8593),A / 0xB81B LD HL,0x8CD9 / 0xB81E LD (0x8B9B),HL / 0xB821 CALL 0x8B1E: the XOR body, hooked at its entry 0x8CD9 with the same plot variables; its return address is not one of the skipped scenery calls, so it toggles a sprite like every XOR figure (never ran in the recording; the unit cases run the same hook)
- Open call 47976 -> 42101 (0xBB68 -> 0xA475): none. role unknown (read the code), 446391 pixel / 0 attribute bytes. Disposition: entry: 0xBB60 LD A,(IX+1) / 0xBB63 SUB 4 / 0xBB65 LD (0x8587),A / 0xBB68 CALL 0xA475; 0xA475 CALL 0x8901 / LD (0x8591),HL / JP 0x8B1E with the XOR body planted (census: mode 0x8CD9, graphic 121, 41270 calls): hooked at 0x8CD9 with the same plot variables
- Open call 48192 -> 35614 (0xBC40 -> 0x8B1E): none. the survey reads figure plotter from a code signature (read the code), 1529466 pixel / 0 attribute bytes. Disposition: entry: 0xBC35 LD HL,0x8CD9 / 0xBC38 LD (0x8B9B),HL / 0xBC3B LD A,74 / 0xBC3D LD (0x8593),A / 0xBC40 CALL 0x8B1E: the XOR body, hooked at its entry 0x8CD9 with the same plot variables (lift graphic 74)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure plotter 0x8B1E draws 50% of pixel bytes directly; screen copier 0x903C copies back buffer 0x8480-0x85BF; plotters 0xB418, 0xA475 (unknown role), attribute writer 0x8D8B; interrupts mostly off (3 in 15001 frames), so pace is the game's own code time; XOR composition; self-modifying operands at 0x8B9A and 0x8D3D.
- inferred: 0x8B1E may compose from a tile map at 0x6A80-0x6B7F; Pace pass site not yet named (B2 measures).
- observed (A1, whole recording, 149018 frames, local census of every 0x8B1E call: caller, draw mode, graphic, size): the open calls 0xA404 (16260 calls, frames 132435-138601), 0xBC40 (40998 calls from frame 42622), 0xAA7B (10 calls at frame 125328) and 0xBB68 (41270 calls, frames 125329-132078) all run after the first 15000 frames; only 0xB821 (0x8B1E) and 0x9645 (0x8D8B, attributes only) never ran.
- observed (A1): the snapshot is the running game inside its own sound call, not a loader (Snapshot and start).
- unknown: the 6 open calls (0xA404, 0xB821, 0xBC40 to 0x8B1E; 0xAA7B, 0xBB68 to 0xA475; 0x9645 to 0x8D8B); 41 more unproven screen callers; only first 15000 frames of 149018 surveyed.

## Patch plan (STANDARD 4-5)
- Routine 0x8CD9: figure plotter. Evidence: 0x8CEB LD (DE),A
- Routine 0x8C18: figure plotter. Evidence: 0x8C3B LD (DE),A
- Routine 0x8B9E: figure plotter. Evidence: 0x8BC2 LD (DE),A
- Routine 0xDA00: figure plotter. Evidence: 0xDA19 LD (DE),A
- Routine 0x8BE3: erase. Evidence: 0x8C07 LD (HL),A
- Routine 0x8C5C: erase. Evidence: 0x8C6D LD (DE),A
- Routine 0x8C7B: other. Evidence: 0x8C8C LD (DE),A
- Routine 0x8CBA: other. Evidence: 0x8CCB LD (DE),A
- Routine 0x8C9A: other. Evidence: 0x8CAC LD (DE),A
- Routine 0x903C: scroller. Evidence: 0x9071 LDIR
- Routine 0x8F97: scroller. Evidence: 0x8FA5 LD (HL),C
- Routine 0xB418: pixel plotter. Evidence: 0xB472 LD (HL),A
- Routine 0x8D8B: attribute writer. Evidence: 0x8D9A LD (HL),A
- Roles: 0x8B1E is one shared graphic routine with about 60 callers: it reads graphic (0x8593) from the table at 0x60E0 (width bytes 0x859E, rows 0x859F, data pointer 0x8594), pre-shifts it to the pixel x (0x8E3A / 0x8E58), then jumps through 0x8B9A JP nn, whose operand each caller plants first (LD HL,body; LD (0x8B9B),HL, 59 sites). Bodies: 0x8CD9 XOR (29 sites, 0x8CEA XOR (HL)), 0x8C18 masked draw over the saved background (0x8C30 save byte from (IY), mask (IX), graphic (HL)), 0x8B9E masked draw that saves the screen first, 0xDA00 OR that saves first, 0x8BE3 masked put-back of the saved bytes, 0x8C5C put-back of the save, 0x8C7B save of the screen into 0x8598, 0x8CBA overwrite, 0x8C9A OR, 0x8B9D (RET: shift only, no draw). Census over the whole recording (caller, body, graphic, size): Bob is drawn by 0xB4F9 (0x8C18, 4x24 bytes, graphics 0-4, 16-18, 23, 24: 43729 calls, at most 2 a frame) after 0xB4CE shifts him (0x8B9D), first drawn by 0xB623, saved/put back by 0xB3EA/0x9CFF (0x8C7B/0x8C5C: 58 each, Bob leaves the screen), and in two states by XOR (0xB292, graphics 0/16; 0xA011/0xA038, graphics 115/16, one level); the dying/teleport frames 35-39 by 0xB53D/0xB56C (0x8BE3). Mutants by XOR pairs, old place off then new on, 3x12 bytes, graphics 28-33: 0x9896/0x994A (85553 each), 0xBE33/0xB7A0, 0xB8E9, 0x96BC, 0xA3B6/0xA404. Lifts and level machinery by XOR: graphic 74 (3x3) from 0xBD43, 0xBC40, 0x97D2, graphics 116/117 from 0xBD43, graphic 121 (4x2) from 0xBB68, the hoist cage 63 (4x29) and hook 64 (3x3) from 0xB435/0xB44A (0xB418 then XORs the hoist rope down one byte column, 0xB470 XOR C / 0xB472 LD (HL),A). Prizes (teapot, candelabra and the rest, about 40 graphics 7-13, 59-112) by XOR on and off from 0xBF6A/0xB7E2 and 0xB9C3. Scenery by overwrite or OR: floor sections 1x8 graphics 44-53 (0x8F44, 49303 calls, the floor Bob claims; 0x8EB9, 0x914B at level build), and their XOR flash 0xBFC6 (same graphics 44-53, 51870 calls); level build 0x92ED (ladders, OR), 0x9200/0x9270 (OR, overwrite), 0xAA7B (OR, graphic 117), 0xAFA7 (XOR 1x7/1x4); bonus digits 2x7 graphics 124-170 by XOR from 0xC82F and 0xA071. 0x903C scrolls the whole screen up a pixel line at a time through the 32-byte line buffer 0x8485 (111 calls, level change). 0x8F97 rolls one 7-line digit column of the score (0x8FA3 LD C,(HL) / 0x8FA5 LD (HL),C). 0x8D8B fills 3-cell-wide attribute blocks (0xAA colour at 0x85AA) for the figures' cells (callers 0x9658, 0x9802, 0xB879). Pace: interrupts are off nearly always (3 taken in 15001 frames) and the sound is the ROM BEEPER called from 0x8A8A, so hook time slows the game directly.
- Chosen (2026-12-28, in place of the XOR overlay of B1): bare scenery. Nothing in the game reads the figures' dots or colours back: the whole recording (149,018 frames, all 24 levels it plays) was replayed with the figures left out of the screen and their colour cells unwritten, and no byte outside the screen (and Bob's kept background, taken from it) differed. So the draw bodies run on with CP for XOR / OR (same T, fetches, registers): Bob's masked draw stores the kept scenery (local.bob.composite), figures' XOR draws run a copy of the body with CP (HL) in the hook ROM, and the figures' colour store is CP (HL) (local.attr.store). No clash, no halo of the mask, no old copy on the screen.
- Pictures: made at build time from the game's own graphics (count at local.plot.table), 23 of them in 71 patterns, all in sprite memory from the start; 1 body, 2 closed gaps up to 24 dots, 3 outline, 4-15 free (12 entries). One dot of room round each. No uploads in play but one: Bob cut (he sinks four lines a step, 0xB570; he rises line by line out of the cannon, 0xA041): his four patterns again with the other lines empty (patterns 124-127 and 120-123 by turns, so the set on show is never written).
- Figures (kind: graphics): bob 0-4, 16-18, 23, 24; mutant 30, 33; mutant_yellow 28, 29, 31, 32; lift 74, 116, 117, 121, 64 (the hoist's hook); cage 63; cannon 115. Everything else a draw body gets (digits, arrows, floor flash, prizes) has no entry and keeps the game's body.
- XOR draws: the same call draws and erases, so a picture comes in when it is not at its address and shift, and is marked wiped when it is (it stays on show); a later draw from the same record (IX) and colour row takes over its sprites; list of 40 places (most in the recording: 26), cage and cannon one each, Bob his own. No place: the game's own XOR body draws it, and erases it.
- The cannon is drawn once by overwrite in the level build (0x9200) before the game XORs it: that call goes through e_build (sprite in, draw body RET for the call).
- A new level is built with black colours and then rises into view, a character row a call of 0x903C (24 calls, the pixels turn round once): its lifts are drawn before that, so after the level build's clear (0xA87B) figures stand 24 rows lower and rise with it.
- Teleport dots (0x8BE3, graphics 35-39, white dots in a booth's black window) stay the original's on the screen, Bob off: an effect inside the scenery, no colour cell crossed. Rope, poles and hoist line (0xB418, 0xBB52, 0xBC2A, 0x97E7): one-dot white lines XORed by the game, on the screen as in the original.
- Prizes stay scenery: the level build draws each once in its own cells and none moves; Bob and the mutants pass in front of them and no longer take or leave a colour there (the original leaves white cells behind a mutant).
- Player colour: game ink 7, bright 0: Bob is drawn white in the scenery's white cells (0x8D8B is never called for him); dark white, with a black outline because he walks over white pillars, girders and booths on most levels.
- Joystick: none: the game reads Kempston itself (0x89F0 and 0x8A04 IN A,(C) with BC=0x001F, AND 31; 0x89F8 marks it absent when a read gives 31)
- Colours: mutants green (graphics 30, 33: ink 4 in 50,700 of 51,445 draws) and yellow (28, 29, 31, 32: ink 6 with BRIGHT on and off by turns, bright yellow taken); black outline (white scenery under both). Lifts, cage and hook white, cannon green: no outline (never over a like colour that matters), room for one kept.
- Figure colours: game: mutant: the game writes their ink itself (0x8D9A LD (HL),A, colour at 0x85AA): green for graphics 30, 33 (ink 4 in 50,700 of 51,445 draws), yellow for 28, 29, 31, 32 (ink 6, BRIGHT by turns)
- Depth: Bob in front of all; the original draws him over the scenery too and nothing after him but XORed figures, whose overlap inverts dots.
- Blitter evaluation: not used: pictures stay in sprite memory and a draw writes only sprite attributes (Bob cut writes 4 patterns by the CPU); pace 0.983 to 1.004 of the original with the slower core's memory waits (simulator)
- Default 1: not covered: 0xDA00 (OR draw that saves first) draws the objects of the table at 0xC52C (code 0xC844, graphics from 160); no run of the survey or the recording executed it, so they stay the game's own drawing; every figure the recording draws is a sprite
- Default 2: met: scenery, HUD, score, digits, floor flash and prizes keep the game's own draw bodies on the screen
- Default 3: met: Bob in front of all, as the original draws nothing over him but XORed figures
- Default 4: met: one fixed colour a kind, chosen at build time; none is read from screen cells while the game runs
- Default 5: met: e_clr takes every sprite off at the screen clear (0x88F3); planted faults "sprites never switched off" and "Bob never hidden" caught
- New feature: Figures rise into view with a new level
- New feature: figures no longer flicker: mutants, lifts and Bob stay
- No flicker: the game wipes a figure and draws it anew later (mutants at once, lifts and Bob up to a whole pass later). Once a pass (local.pass, the main loop's first CALL 0xB6F7) what has been wiped for two pass marks and not drawn again leaves: at most about two passes after its wipe. A screen clear and the teleport dots take it off at once.
- Never in the recording: the level after 24 (local level byte 0x85CD = 25); callers 0xB821 (graphic from 0xA5E9) and 0x9645 (a mutant's erase): both reach the same XOR body, covered by unit cases of every picture at every shift. The high-score screen (code from 0xC000: birds, wheels, levers, a lift) is left as the original: the hook passes its callers through.
- Pace pass: 0xB71E
- Pace pass why: 0xB71E is the Bob draw call in each game pass; the dry run (Kempston right held after ENTER): 133 passes, the first at frame 490, 57 in the last quarter.
- Pace start: 260-300:ENTER
- Look moment 1: every mutant whole and green, where the original's take white from ledges and ladders; Bob white at the foot of the ladder; ledges, prizes, doors and panel the same; the points beside him blink (the game's own digits, off at this frame of the build).
- Look moment 2: mutants yellow and whole on ledges and ladders, Bob on the ladder; the rest the same.
- Look moment 3: as moment 2, mutants further on; nothing left behind them.
- Look moment 4: as moment 2; the ladder's rungs whole beside the figures.
- Pace keys: K:RIGHT
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 546, (193, 177): look there); 4 moments, pace 1.01 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.01 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Verify (B2)
- Method: at every patched place the original and the build from the same state to the same point (XOR and Bob: the caller's return): registers with R, all RAM, the screen (a figure: unchanged; Bob: the kept scenery), CPU speed, slots, stack; then the sprite layer dot for dot against pictures made from the bytes the original's plotter was given. A figure for a pass without its sprite, and a figure left where the original's screen no longer shows it, are failures.
- 2026-12-28, from the start 1,200 frames and 330 to 450 frames from each of the 27 screen clears (every level the recording plays): no failure; most figures 22, most sprites 46 in these; pace 0.983 (level 21, twenty small lifts) to 1.004 (mean about 1.001) with the slower core's memory waits.
- 2026-12-28, flicker cure: the model lets a wiped figure stand until drawn again or the second pass mark, and requires it until then; 4,000 frames, 700 frames from each of 26 screen clears and 100 from the last: no failure; unit cases 447 (with a killed figure, a draw in the next pass, two records, a full list): pass; planted faults 17 of 17 caught (new: a killed figure that stays; hidden at the wipe).
- JNext, 24 frames in a row, 17 mutants: the same yellow dot count in every frame (before: 1 mutant missing or cut in some).
- Whole recording: owed.

## Lessons
- [none: 1.1 uses the start-up picture maker with a recipe by hand; nothing new beyond Batty's lesson and the shared card] worked: none
- [none: no approach failed at A0] failed: none
- [none: nothing new at A0] worked: none
- [kb lesson.every-path-to-the-plotter] worked (A1): a whole-recording census of the shared routine's calls by (caller, planted body, graphic, size) named every figure type and showed four of the six open calls run after the survey's first 15000 frames
- [local: the toggle list empties at a clear, as the shared xor lessons say] worked (B1): the clear 0x88F3 and the level scroll 0x903C empty the toggle list; the verify's model mirrors it and the negative control (clear leaves the list) is caught once clear states are captured even with nothing shown
- [kb lesson.ld-a-r-means-preserve-r] worked (B1): one R delta for every hook (the displaced instruction replays the original's own M1s, so delta = -E - N = -55) matched the original's R at every return on the first run
- [local: the game's stack has 19 free bytes below its lowest SP] failed (B1, avoided before the first build): a scan of 0x6040-0x60C7 over 20000 frames showed 0x60AB-0x60AF and 0x6040-0x6082 hold data the game reads, lowest SP 0x60C3; the sir_fred-style frame (about 30 bytes on the game's stack) would have overwritten them; the hooks keep AF, BC there and switch to their own stack in the state page; warning sign: SP 0x60D5 a few bytes under the graphic table 0x60E0
- [deferred Open: reconsider when a toolkit PR touches nexclash/tailplace.py] failed (B1): the converter put the start-up tail at 0x6090 "below the stack pointer", where the game reads 0x60AC before writing it (rom_paths MISMATCH, one auto run, about 6 min); fix used: patch.tail_addr = the survey's untouched 0x622C on both builds; minimal tool fix: choose_tail_addr should skip bytes the survey saw read
- [local: a hook state layout fault, found by the list check] failed (B1): the pattern-block bitmap overlapped the first list entry (BUSY at state offset 0x30, 20 bytes, LIVE at 0x40): the 17th figure changed entry 0's key; found by the verify's list-order check at frame 564 and a ring-buffer probe of the last events (2 runs, about 5 min)
- [local: plots half above the screen top need a rule] failed (B1): Bob's plot address 0x3FE9 (half above the screen top) decoded to y 255 in the model and y -1 on the sprite; plots off 0x4000-0x57FF now get no sprite in hook and model alike (1 run)
- [deferred Open: reconsider when a toolkit PR touches nexclash/survey.py] failed (A0, found at A1): the start-state check called the snapshot a loader because PC was in ROM; the game was inside its own ROM BEEPER call (0x8A8A CALL 0x03B5); read the top stack word before treating PC in ROM as a loader

- [kb lesson.shifted-copies-differ] worked (B2): a plotter that pre-shifts a graphic in place: prove the record is the shift-0 image shifted (unshift and compare over the recording), then cache by graphic only and put the shift in the sprite's x; 8192 pattern bytes in 2000 frames instead of a build per plot
- [kb lesson.hook-routine-at-28mhz-in-one-window] worked (B2): the shared body jumped to after the hook (no CALL) runs at 28 MHz with the caller's return slot planted, the target a closed form of the body's own loop (rows, width, character-row crossings); verify compares at the caller's return; pace estimate 0.958 to 0.994
- [local: pack the list before the pattern lookup] failed (B2): packing the slots (a repaint) after the cache lookup overwrote the new entry's pattern base: another graphic's patterns on the sprite; the layer check found it at frame 31 (1 run)
- [kb lesson.cache-correctness] failed (B2, attempt 1): a cache keyed by graphic, size and record address passed quick 2000 and failed quick 20000: the game rewrites images in place (Bob's graphics; prize 87 at frame 19490, one pixel); worked: every hit compares the unshifted image (Bob: and mask) with a copy in an image pool page mapped at slot 7 only for the compare, 64 bytes a pattern; 20000 frames clean, 64000 pattern bytes
- [kb lesson.every-path-to-the-plotter] failed (B2): 0xB595 calls the XOR body directly (a figure sinking 4 rows a step), so the plotter's shift pointer is the last plot's, another graphic's (frame 9084); worked: keep each graphic's pointer from its plotter draws (the byte before the data) and use it when they disagree, in hook and model alike
- [kb lesson.z80n-opcode-swaps-and-skips] worked (B2): BSLA DE,B on a byte and the next unshifts a row in place (8 T a pair at 28 MHz), Bob's hook 54140 to 41260 T a call
- [local: a game's own ROM writes are not a hook fault] failed (B2): the floor flash plots at 0x39E6 (frame 11668); the verify counted every ROM write of the build; it now fails only on an address the original does not write (1 run)
- [local: read a mask's polarity from the AND/OR order] failed (B1, found at B2): Bob's mask bit 1 is inside his shape; the inverted reading drew a black box round him; the model shared the same reading so the verify could not see it; found by dumping graphic and mask side by side

- [local: nothing reads the figures back] worked (B2): before keeping a game's own figure pixels under sprites, replay the whole recording with the stores turned into compares (same T and fetches): no byte outside the screen differed, so the overlay, its hole filling, colour picking and pattern cache (1,400 lines) were not needed
- [local: levels drawn unseen, then scrolled in] failed (B2): lifts XORed during the level build were lost at the scroll, their next erase brought them in, and they stood inverted for the whole level; a check from the first clear of each level that asks whether the original still shows a figure found it
- [local: a draw body used once by overwrite, then XORed] worked (B2): the cannon comes in at the level build's own call, so the first erase takes it out
- [local: this game's own screen address sum wraps into ROM above the top] failed (B2): the screen address sum gives a figure above the top (y 0xC0-0xFF) an address in 0x3800-0x3FFF; the game keeps what it reads there (0x9535, 0x95B5, 0x95E8) and XORs it (0x8CE9), all written back only to ROM. Hooks at 0x386E changed those bytes; the lockstep verify plays over Sinclair's ROM and passed, rom_paths failed. They now stand at 0x2800.
- [local: a level built by the attract demo has no scroll-in] failed then worked: its figures waited 192 lines low for a scroll that never came, seen only on an emulator (the recording never plays the demo); the clear hook reads who built the level

- [local: an XOR game's wipe and redraw are not the same moment] worked (B2): keeping the sprite at the wipe and moving it at the next draw of the same record (IX) ends the flicker; a fixed flush point fails here (lifts are wiped late in one pass and drawn early in the next), so the flush waits for the second pass mark

## Friction
- reuse: [local: B1 took the hook entry/exit shape, NextState, the verify loop and the negative-control frame from the sir_fred engine (shared scaffolding, own game logic)]
- retries: [local: B2 attempt 1 failed quick 20000 (tail 0x622C read at frame 17290; images rewritten in place under the cache); check stops on a rules line, on Default lines and on a look fault] fixed before attempt 2
- environment: [none: no workaround]
- hand-rolled: [none: no hand-rolled steps]
- scratch: [local: A1's census probe and B1's quick-verify and event ring-buffer probes live in the run folder, not in the repo]

## Technique use
- patch.preserve-r: used: the game reads R for random numbers; R equal at every return
- patch.pace-limiter: used: the XOR body at 28 MHz in a window a plot, the other hooks in debt windows
- patch.restore-speed: used: the caller's speed back last at every hook exit

## Lesson use
- lesson.every-path-to-the-plotter: helped: the caller census over the whole recording
- lesson.xor-overlay-needs-no-state: used: toggle on every XOR plot
- lesson.ld-a-r-means-preserve-r: used: LD A,R counted (4 random sites) before the design
- lesson.count-moving-figures-not-plotter-records: used: figures split from floor/level scenery by caller
- lesson.shifted-copies-differ: helped: proved first that the shifts here are one image (unshift proof), so the cache keys by graphic
- lesson.hook-routine-at-28mhz-in-one-window: used: the XOR body after the hook, window per plot
- lesson.cache-correctness: helped: a full-byte compare on every hit fixed the in-place rewrites
- lesson.z80n-opcode-swaps-and-skips: helped: BSLA for the unshift

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 B1: sites table, hooks (alt ROM + state page), engine, verify with model, units at four speeds, 8 negative controls.
- 2026-12-21 B2: pattern cache by graphic, Bob mask fix, list slots, pace window round the XOR body, record.
- 2026-12-22 B2: image pool compare on every cache hit, Bob cached by graphic, lossy records at the byte column, per-graphic shift pointer, barrel-shift unshift, tail at 0x5D00, ROM-write check by address.
- 2026-12-28 B2: engine rebuilt on main: bare scenery, ready-made paintable pictures, fixed colours, level rise, cannon at the build; no counted check run.
- 2026-12-28 B2: hooks moved below the ROM the game reads (0x2800); the verify refuses a build that changes 0x3800-0x3FFF.
- 2026-12-28 attract demo figures cured; 4,000 frames identical, 15 of 15 planted faults caught, speed 1.012 (emulator, equal moments).
- 2026-12-28 flicker cured (wiped figures keep their sprites); 17 of 17 planted faults, speed 1.011.

## Open
- nexclash/tailplace.py: the converter's tail choice below the stack ignores bytes the survey saw read (this game: 0x6090, read at 0x60AC); fixed here by the engine's tail address.
- nexclash/survey.py: the A0 finding in Lessons, for a toolkit PR.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
