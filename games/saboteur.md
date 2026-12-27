# saboteur (48K, ninja infiltrates a warehouse, platform action)

## Next session
Stage: A0 done, survey and open calls recorded. Inputs: saboteur.z80 (md5 6008d76f9205), saboteur.rzx (md5 8b9a55a53e0245b96705c4bd17451aab, 19589 frames analysed), aim.rzx (machine). A1: design written (cell-map compositor, figures from maps). B1: hooks + engine (nexclash/saboteur.py). Start with: stage B2.

## Snapshot and start (0b)
48K, PC 982 (ROM beeper wait, loader snapshot, BASIC running), IM 1, DI, SP 25167, border 1, RAMTOP 25200; BASIC USR target 63975 (0xF9E7). Plain .nex boot: tail at 0x5B00, simulated boot OK.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixels redrawn through 75% of 391 s). Clash NONE (0.2% of frames; survey warning only). GATE: CHECK - 4 CALL sites to the plotter at 44753 (0xAED1) never reached.
- Open call 44865 -> 44753 (0xAF41 -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback: the original look is drawn there - 0xAED1 (the text/HUD printer) is not patched and stays on the ULA (design default 2); the call is 0xAF3C LD HL,0xB0F2 / LD C,15 / CALL 0xAED1, text into the screen, no figure map involved
- Open call 44873 -> 44753 (0xAF49 -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback: the original look is drawn there - 0xAED1 is not patched (text stays on the ULA); 0xAF44 LD DE,0x408C / LD C,14 / CALL 0xAED1
- Open call 45133 -> 44753 (0xB04D -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; no machine search reached it. Disposition: fallback: the original look is drawn there - 0xAED1 is not patched (text stays on the ULA); 0xB04B LD C,1 / CALL 0xAED1 one character
- Open call 47047 -> 44753 (0xB7C7 -> 0xAED1): none. survey guesses plotter (lead only), 15696 pixel / 0 attribute bytes; machine search: 1005406 frames from 10 starts, nearest code run 19 bytes away at 47028 (0xB7B4), 27 prompts answered. Disposition: fallback: the original look is drawn there - 0xAED1 is not patched (text stays on the ULA); 0xB7C2 LD DE,0x50D6 / LD C,4 / CALL 0xAED1, the HUD digits
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 45384 (0xB148) writes 97% of pixel bytes (2288560 pixel / 286070 attr, 3605 calls), reads from 0x7200, 0xB100, 0xF700: copier from a buffer, survey says back buffer yes; called from top and 50408 (0xC4E8). 44753 (0xAED1) draws 15696 pixel bytes in 236 calls from 24 call sites (small tiles/text, x 8-239). 44234 (0xACCA) draws a full screen (3 calls, from 0xF913). 97 interrupts accepted in 19589 frames.
- inferred: 0xB148 composes the playfield from a buffer; figures are probably composed into that buffer, so sprite conversion must find who writes the buffer (scan --writers on 0x7200 range).
- unknown: pacing structure, whether figure cells are read back, hook page slot free, XOR use; the 4 unreached plotter call sites.

## Rendering (A1, proven: dis + `scan --writers` over saboteur.rzx, 44,397 frames)
- observed: the survey lead 0xB148 is right in role but not a buffer copier: it is a cell compositor. For each of 30x17 cells whose dirty flag (map 0x678E) is set it builds one cell in 0xB13E (8 pixel bytes + attribute) from five cell maps of 510 bytes, then writes 8 bytes to the screen (0xB29C, 5,436,776 of the screen writes) and the attribute (0xB2A5, 679,597). Layers in drawing order: 0x6590 background (graphics 0xF700, 9 bytes a cell), 0x698C masked (0xE700, 16 bytes; codes 200-243 set the ink), 0x6B8A masked (0xF0F0), 0x6D88 masked (0xE700, mirror swap 0xB30F), 0x6F86 masked (0xD600, 17 bytes with its own attribute). Mirroring through table 0x72BA (0xB2E8).
- observed: figures are cell codes in those maps, so every figure is grid-aligned (8-pixel steps). The player (6x7 cells) is written to 0x698C by 0xB8D0 (0xB914 normal, 0xB8F7 mirrored); a 6x7-cell enemy to 0x6D88 by 0xA6F2 (0xA738 normal, 0xA719 mirrored); a 4x3-cell figure to 0x6B8A by 0x9D34 (0x9D4A normal, 0x9D7B mirrored). Each map is cleared to 0xFF each update (LDIR 0xB808, 0xB8DE, 0xB92D) and the touched cells flagged dirty (0x9D6C, 0xA76C).
- observed: 0xAED1 is the text/HUD printer (font 0xC621, 0xAEE3 x9,392), e.g. the timer from 0xB7AC. Other screen writers (0xC0B1, 0x74B6, 0x74E8, 0xACFC full screen, 0xBFF1, 0xBC24) are screens, HUD and room drawing and stay on the ULA.
- inferred: the hidden picture is the set of cell maps, not a pixel buffer; the lesson lesson.grid-blocks-no-plot-hooks fits (no plot hooks, figures looked up from the maps).
- unknown: which layer holds thrown weapons and other effects; whether game logic reads the figure maps for collisions (0xA4A9 reads 0x6590 and 0x6F86 per cell: a reader to classify in B1).

## Build (B1)
- observed: the three figure layers' "empty cell" JR Z (0xB1A8, 0xB203, 0xB236) become JR: the compositor writes scenery only (memory equal to the original run with the three maps all 0xFF, checked at every hooked call).
- observed: both CALLs of the compositor (0xB74B, 0xBA41; `refs 0xB148`: no other caller) become CALL e_comp (alt ROM 0x386E): the compositor, then each 2 x 2 cell block of the maps 0x698C, 0x6B8A, 0x6D88 that holds a figure is one 16 x 16 4-bit sprite (graphics 0xE700 / 0xF0F0 / 0xE700, (data, mask) pairs, mirrored through 0x72BA when the layer's flag 0x7239 / 0x71CD / 0x7347 is set), sprite order = layer order; patterns first, then all 128 attributes in one run; two banks of 64 patterns alternate through NextReg 0x7F.
- colours (provisional, one per figure type): player white 0xFF, 4x3 figure yellow 0xFC, enemy magenta 0xE3; black where the mask clears a pixel.
- not covered: the player-ink codes 200-243 no longer colour the cell (the sprite has its own colour); foreground layer 0x6F86 is drawn on the ULA under the sprites (figures behind it now show over it); the 64-sprite bank cap (more blocks are left out); R is not kept (no LD A,R in the game).
- tail: below the snapshot's stack (auto), printer buffer kept (NEXLOAD).

## Patch plan (STANDARD 4-5)
- Routine 0xB148: screen copier. Evidence: 0xB29C LD (DE),A
  Cell compositor of the five cell maps; the figure layers are skipped there for sprite cells.
- Routine 0xB8D0: back buffer writer. Evidence: 0xB914 LD (HL),A
  Player, 6x7 cells into map 0x698C.
- Routine 0xA6F2: back buffer writer. Evidence: 0xA738 LD (HL),A
  6x7-cell enemy into map 0x6D88.
- Routine 0x9D34: back buffer writer. Evidence: 0x9D4A LD (HL),A
  4x3-cell figure into map 0x6B8A.
- Routine 0xAED1: character printer. Evidence: 0xAEE3 LD (DE),A
  Text, timer and HUD; stays on the ULA.
- Chosen: none: knowledge.py lists 0 eligible cards; the game has no figure plotter, figures are cell codes in layer maps drawn by one compositor (lesson.grid-blocks-no-plot-hooks). Plan: B1 hooks the compositor's layer passes for 0x698C, 0x6B8A, 0x6D88 so figure cells are not drawn into the ULA, and builds each figure's sprites (16x16, 8-pixel grid) from its map block and frame pointer (0x7186 player, 0xA70F enemy, 0x9D3C 4x3 figure) once per update after the compositor.
- Rejected: patch.xor-overlay-keep-ula (no XOR: masked AND/OR cell composition 0xB1EB/0xB1F2). Rejected: patch.scratch-redirect (no plotter call to redirect; the target is a cell map).
- Blitter evaluation: not used because the per-update transfers are small (a figure is at most 12 sprites of 16x16; pattern uploads only when an animation frame changes) and the compositor's own cell loop is the game's pace; DDMA (core 3.03.00) has no per-pixel blit to do here; the CPU path is the no-blitter fallback (docs/DDMA.md).
- Defaults: 1 every figure in the three figure maps a sprite; 2 scenery, HUD, score and text stay on the ULA; 3 depth follows the map order (0x698C under 0x6B8A under 0x6D88); 4 colour from the cell attributes the compositor writes; 5 sprites off on the title, pause and message screens.
- Design asks: effects, see-through
- Approved: not yet (stage 0)
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"

## Lessons
- [none: nothing failed at this stage] failed: none
- [card lesson.grid-blocks-no-plot-hooks] worked: the survey called 0xB148 a buffer copier; dis showed a cell compositor over five 510-byte layer maps and `scan --writers` on 0x6590-0x7183 found the figure writers (0xB914, 0xA738, 0x9D4A) in under 20 calls.
- [none: nothing new worked beyond the runner's standard path] worked: none
- [tool] failed: B1 first hook wrote each sprite's pattern then its attributes; hooklib.NextModel counts "upload into a shown pattern" per 256-byte slot, so the second 4-bit half of a slot whose first half was just shown was flagged (all 25 unit cases). Fixed: every pattern of the update first, then all attributes in one run (also lesson.back-buffer-copy-and-sprite-commit-timing). Cost 1 run; warning sign: 4-bit patterns share a slot two by two.
- [local: sites table rule for live data maps] failed: map and flag sites as kind data with a 00 mask fail `selftest --rules` (4 compared bytes a site); fixed as kind value, each proven by a code site that loads it (local.compose.maps, local.compose.map3, local.mirror.swap2/3). Cost 1 rules run.
- [local: sjasmplus scope trap for negative labels] failed: neg_* labels inside routines ended the local-label scope (ENGINE_TEMPLATES 7); renamed the locals after them to global names. Cost 1 assemble.
- [card lesson.grid-blocks-no-plot-hooks] worked: B1 hooks no plotter; sprites are looked up from the three figure maps after the compositor, verified against the original run with those maps emptied (registers, memory, sprites) at 339 calls of 2,000 frames, 7 of 7 negative controls caught.

## Friction
- reuse: [none: no reusable gap seen]
- retries: [none: no attempts lost]
- environment: [none: check exceeds the harness 180 s foreground limit and is moved to background; the runner resumes the running step on a repeat check]
- hand-rolled: [none: no missing command]
- scratch: [none: no scratch scripts]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-20 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (design: cell-map compositor, figure maps, no eligible card).
- 2026-12-20 stage B1 (hooks, engine, both .nex boot; auto --quick 2000 PASSED).
