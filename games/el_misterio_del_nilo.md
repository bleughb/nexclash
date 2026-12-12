# el_misterio_del_nilo (48K, Zigurat arcade adventure, explorers walking through Egyptian rooms)

Techniques: `detect.tracked-unit`, `detect.routine-removal`, `patch.whole-altrom-image`, `patch.restore-speed`

## Next session
Stage: 1 done except the owner's answer (design question drafted, not sent).
Inputs: game.z80 (sha256 3b92174c3a3b), rec.rzx (5001 frames, no autosaves); survey in top500s01/inputs/T004/out (not re-run).
Start with: send the stage-1 question (below) with preview.png + game.nex; stage 2 only after the answer.
Open: sprite composer entry near 0x6840 not pinned (the cost tool saw no entry there); caller of 0x61B9 at 0xBEB0 is reached, a second CALL site is not; R reads and free hook page slot unprobed; no frame sync so hook time changes game speed.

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
- Chosen: patch.scratch-redirect (render.target.back_buffer is observed as above; plot.call_target_redirectable and mem.hook_page_slot_free to be probed in stage 2, and screen.gameplay_reads_figure_pixels must be shown false).
- Chosen: patch.pace-limiter (no frame sync, so a hook that is faster or slower changes game speed; hook.faster_than_original to measure).
- Rejected: patch.ink-rectangle-sprites (the figure code writes no attributes, render.paints_figure_attributes looks false: untested beyond the scan); patch.attribute-shadow (same predicate); patch.xor-overlay-keep-ula and patch.xor-shadow (the composer overwrites with stores, not XOR: untested); patch.pixel-ownership (untested, needed only if scenery writers change figure bits).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing is unmeasured: the loop is free-running with interrupts off, so added hook time slows the game; stage 2 must first measure T per frame of the composer and copier (cost at the real composer entry) and keep the hooks under it. First probes: the composer entry and callers, whether the logic reads figure pixels back from the buffer, the free page slot. Difficulty 3: unknown engine with one composer and one copier, pacing unmeasured; clash is real (the explorers on coloured rooms).

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the explorers (player and companion) and the other moving figures in the rooms, from the sprite composer at 0x6840.
2. Scenery, HUD, score and text stay on the ULA: room tiles, ladders, the status panel and SCORE (0xB647) stay.
3. Depth: the game's own rule: figures drawn into the buffer after the tiles, so in front of the tiles; anything the buffer draws after them stays in front.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): the game gives figures no colour of their own, so each takes its cell: ask for one colour per figure type or a sheet.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: unknown; the recording shows none.
Always ask: whether objects carried or thrown, shots, doors and pickups count as figures; solid or see-through; outlines.
Also: recording gaps: only the first rooms reached; other rooms and enemies need a longer recording; keyboard controls unknown.
Attach: preview.png, game.nex (plain, hardware test).

## Lessons
- [local: findings of this game only] The figures reach the screen only through a 3-byte LDIR copier from a back buffer at 0xF900, and no figure code writes attributes, so the clash is purely cell-colour.

## Friction
- reuse: [none: existing survey reused, nothing else to reuse]
- retries: [none: no attempts lost; one cost query found no entry at 0x6840]
- environment: [none: no environment lesson]
- hand-rolled: [none: nothing hand-rolled; disassembly with sna2skool]
- scratch: [none: no scratch scripts]

## Technique use
- patch.scratch-redirect: no help: chosen from the survey, not exercised before stage 2
- patch.pace-limiter: no help: chosen from the survey, not exercised before stage 2

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 12 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 8 tool calls.
