# el_misterio_del_nilo (48K, Zigurat arcade adventure, explorers walking through Egyptian rooms)

Techniques: `detect.tracked-unit`, `detect.routine-removal`

## Next session
Stage: 3 done (verified): full replay of the one recording (77,715 frames) IDENTICAL, 6 of 6 negative controls caught.
Inputs: game.z80 and the recording (77,715 frames; the survey stopped at 5,001), staged under the record name.
Start with: owner play of el_misterio_del_nilo_sprites.nex (figure colours, speed), then rooms the recording does not reach.
Open: not covered: rooms, enemies, menus and pause screens the recording does not reach; no pace limiter (1.1 runs at 0.998 in JNext). 1.1 on a board.

## Snapshot and start (0b)
48K, PC 0x9378 in RAM (the game, not a loader), IM 1, DI, SP 0x5CEE, border 0. BASIC line 10 CLEAR 65535 only, no USR target. Plain game.nex: boots in the simulated check; warning: no proven-safe tail location, converter default used; the printer buffer 0x5B00-0x5BFF is read before it is written, so the build needs keep_printer_buffer.

## Suitability and coverage (stage 0)
Moving figures: yes (survey: pixels redrawn through 100% of the 100 seconds; preview.png shows explorers walking and climbing ladders among arches and rooms). GATE: CHECK, 2 CALL sites unreached: 0x9290 and 0xBEDA, both calls to 0xC0D9, which writes 640 attribute bytes (a block fill), so a screen/attribute printer and not a figure plotter: note only. Also 0x61B9 has 1 of 2 CALL sites reached (it is the full-screen copy of 15360 bytes, 3 calls: a room draw, not a figure). No desync WARNING. Exit met: yes. Recording is human.

## Observations (basis; scope: this recording)
- observed: back-buffer composer. Tile map builder at 0x67CB copies 8-byte tile rows from the tile set at 0xD900 into the buffer at 0xF900 (store 0x67F9, 70952 writes in 1500 frames). Sprite figures are composed into the same buffer with SP loaded from the sprite record (0x687D-0x6881, store 0x6896, 60226 writes; IX = figure record, fields +1/+2 position, +5/+6 size, +7/+8 data pointer). The copier at 0x68AD-0x68EE LDIRs 3-byte runs (LD BC,3 at 0x68E0, LDIR 0x68E3) from 0xF900 into the screen by cell row (about 70k bytes in 1500 frames), so figures reach the screen only through this copier.
- observed: attributes are not written by the figure code: the attribute writers are room fills (0xB563 block copy 3840 bytes, 0xC0D9 640 bytes) and the HUD, none at the composer addresses. So the figures take the attribute of whatever room cell they stand in: classic clash against room colour.
- observed: interrupts off the whole recording (0 accepted); the game has no frame sync (its loop at 0x5D54 calls the main routine and runs free).
- observed: the HUD / score is drawn at screen y 179-181 by 0xB647 (1352 calls, small), a text printer, stays ULA.
- inferred: the buffer 0xF900-0xFFFF is the whole play window; hooking the composer's buffer address (0xF900, loaded at 0x67D3, 0x6872, 0x68CD) can give a scratch copy for the figures.
- unknown: R reads (exec.game_reads_r), free hook page slot, whether gameplay reads figure pixels from the buffer (collision), render.composition.xor, number of figure types and their callers; the sprite composer's exact entry.

## Patch plan (STANDARD 4-5)
- Built: the composer store (0x6896) becomes CP (HL), same timing, so the buffer holds scenery only; each figure record is captured at its call (0x6850) into a hardware sprite (colour per class: small figures yellow, explorers white, other large figures magenta); sprites behind foreground tiles are masked; sprites commit at the copier exit (0x68EE); the room caller clears them. Not scratch-redirect, no pace limiter (about 5 percent slower, measured).
- Start-up tail at 0x75B8 (zero span, untouched through all 77,715 frames).

## Feasibility (3d, summary)
Pacing (measured in stage 2: about 5 percent of game time added): the loop is free-running with interrupts off, so added hook time slows the game; stage 2 must first measure T per frame of the composer and copier (cost at the real composer entry) and keep the hooks under it. First probes: the composer entry and callers, whether the logic reads figure pixels back from the buffer, the free page slot. Difficulty 3: unknown engine with one composer and one copier, pacing unmeasured; clash is real (the explorers on coloured rooms).

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the explorers (player and companion) and the other moving figures in the rooms, from the sprite composer at 0x6840.
2. Scenery, HUD, score and text stay on the ULA: room tiles, ladders, the status panel and SCORE (0xB647) stay.
3. Depth: the game's own rule: figures drawn into the buffer after the tiles, so in front of the tiles; anything the buffer draws after them stays in front.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): the game gives figures no colour of their own, so each takes its cell: ask for one colour per figure type or a sheet.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: unknown; the recording shows none.
Always ask: whether objects carried or thrown, shots, doors and pickups count as figures; solid or see-through; outlines.
Also: recording gaps: only the first rooms reached; other rooms and enemies need a longer recording; keyboard controls unknown.
Attach: preview.png, game.nex (plain, hardware test).

## 1.1 (2026-12-25): the original's speed
1.0 ran at 0.943: on 1,500 frames of the recording the hooks added 9.2 % of the time, now 2.4 % (T a call at 3.5 MHz: figure 12,000 to 4,570,
commit 1,610 to 575, window 700 to 370). JNext 0.998. The pictures are the same byte for byte. In order of gain: the picture builder asks for the
foreground tile once a tile, not once a line, and jumps over hidden pieces; the game's own figure set-up runs at 28 MHz too; the picture buffer
is cleared by pushes and sent by OUTIs; the loops over 128 sprites and 32 figures stop at the last one in use.
Left: the composer still works on figures nobody sees (its store is CP (HL)).

## Lessons
- [kb lesson.optimise-hooks-after-finding-the-pace: count the hooks' T on the same frames] worked (1.1): two JNext runs drift apart in this game
  and swing by 2 %; the replay's own T counts put each change in order.
- [local: findings of this game only] The figures reach the screen only through a 3-byte LDIR copier from a back buffer at 0xF900, and no figure code writes attributes, so the clash is purely cell-colour.

## Friction
- reuse: [none: existing survey; the uridium_plus engine read as reference only]
- retries: [local: first agent ran out of context reading the disassembly; the converter default tail failed rom_paths (tail moved to a scanned zero span); one negative control (composer still draws the figures) needed an explicit site check]
- environment: [none: no environment lesson]
- hand-rolled: [local: whole-recording scans of the tail span and the figure census; the engine and its own verify, per the new-engine route]
- scratch: [none: scan and census scripts kept outside the repo]

## Technique use
- detect.tracked-unit: helped: sites located by bytes
- detect.routine-removal: helped: composer store replaced with identical timing
- patch.scratch-redirect: no help: replaced by the store removal, not used
- patch.pace-limiter: no help: not needed, slowdown about 5 percent

## Lesson use
- lesson.optimise-hooks-after-finding-the-pace: used (1.1)
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
- 2026-12-12 stage 2 (engine, hooks, sites, record built by earlier agents (estimate)): about 4 h, about 150 tool calls, 2 retries (toolkit-gap, verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 3 (tail scan, quick run, record, full verify (estimate)): about 1.5 h, about 45 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
