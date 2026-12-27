# saboteur_ii (48K, ninja infiltrates base, scrolling rooms, fights guards)

## Next session
Stage: B1 hooks and booting build (bulk). Inputs: saboteur_ii.z80 (md5 3df89106), saboteur_ii.rzx (md5 2622bf0c, 95724 frames). Start with: stage B2 (look and longer verify; the render hook at 0x9BD3 makes the figure sprites, RESUME.md in the runner folder has the open points).


## Snapshot and start (0b)
48K, PC 0x0039 (ROM IM 1 handler, BASIC loader running), IM 1, DI, SP 25052 (0x61DC), border 0. BASIC `RANDOMIZE USR 25100`; plain-.nex boot: converter default tail, simulated boot OK. Input tape is a 128K TZX; the recording is the 48K build (BASIC line 5 SAVE "SAB2 48K"): machine by content, 48K.


## Suitability and coverage (stage 0)
- Moving figures: likely (pixels redrawn through 97% of analysed time). GATE: CHECK, 13 CALL sites to screen writers never reached by the first 15000 frames.
- Open call 29702 -> 39830 (0x7406 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 3 bytes away at 29705 (0x7409); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, no site of the build patches or redirects it, so its characters reach the ULA exactly as in the original (design Default 2)
- Open call 30437 -> 39830 (0x76E5 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 3 bytes away at 30440 (0x76E8); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, no site of the build patches or redirects it, so its characters reach the ULA exactly as in the original (design Default 2)
- Open call 34754 -> 39830 (0x87C2 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 11 bytes away at 34765 (0x87CD); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, no site of the build patches or redirects it, so its characters reach the ULA exactly as in the original (design Default 2)
- Open call 37073 -> 61340 (0x90D1 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 3 bytes away at 37076 (0x90D4); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C is the cell flash effect (XORs screen cells in place, store 0xEFB4 LD (HL),A), kept on the ULA by the design (Effects); no site of the build patches or redirects it
- Open call 37154 -> 39830 (0x9122 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 16 bytes away at 37170 (0x9132); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, no site of the build patches or redirects it, so its characters reach the ULA exactly as in the original (design Default 2)
- Open call 40232 -> 61340 (0x9D28 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 5 bytes away at 40227 (0x9D23); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C is the cell flash effect (XORs screen cells in place, store 0xEFB4 LD (HL),A), kept on the ULA by the design (Effects); no site of the build patches or redirects it
- Open call 43975 -> 61340 (0xABC7 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 16 bytes away at 43959 (0xABB7); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C is the cell flash effect (XORs screen cells in place, store 0xEFB4 LD (HL),A), kept on the ULA by the design (Effects); no site of the build patches or redirects it
- Open call 44096 -> 61340 (0xAC40 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 5 bytes away at 44091 (0xAC3B); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C is the cell flash effect (XORs screen cells in place, store 0xEFB4 LD (HL),A), kept on the ULA by the design (Effects); no site of the build patches or redirects it
- Open call 44383 -> 39830 (0xAD5F -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 18 bytes away at 44401 (0xAD71); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, no site of the build patches or redirects it, so its characters reach the ULA exactly as in the original (design Default 2)
- Open call 60756 -> 60780 (0xED54 -> 0xED6C): none. attribute-only: draws no pixels; no machine search reached it. Disposition: fallback: the original look is drawn there: 0xED6C writes attributes only (no pixels) and no site of the build patches or redirects it, so the colours it sets reach the ULA as in the original
- Machine-played calls: 4 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable


## Observations (basis; scope: this recording)
- observed: 39891 (0x9BD3) writes 96% of pixel bytes (573 B/call, no block copy), reads 0x9E00-0x9E7F and 0xDB80-0xDBBF; 39830 (0x9B96) is the small-cell plot called from 36 sites; 61340 (0xEF9C), 61344 (0xEFA0), 58531 (0xE4A3) are further writers. Back buffer yes; clash NONE (0.1%); 15000 interrupts in 15001 frames, IM 1.
- inferred: 0x9BD3 may be a copier or renderer, not a figure plotter (lead only, unproven).
- unknown: engine (no detector, stage 1); whether the game waits for interrupts; what the 14 open calls draw; the rest of the recording after frame 15000.


## Patch plan (STANDARD 4-5)
Proven at A1 (disassembly + `scan --writers` over frames 0-6000 of the recording, layers 0x644C-0x6F8B): the survey
lead "0x9BD3 copier" is wrong and "0x9B96 small-cell plot" is wrong. The game keeps the 18x32-cell play area as tile
layers of 576 bytes and one renderer composes each flagged cell; figures are 6x7-cell blocks of tile numbers (48x56
pixels) placed on the cell grid, never at pixel positions.
- Routine 0x9BD3: other. Evidence: 0x9DA7 LD (HL),A
- Routine 0xAB13: back buffer writer. Evidence: 0xAB51 LD (HL),A
- Routine 0xB734: back buffer writer. Evidence: 0xB76A LD (HL),A
- Routine 0xA7BC: rectangle filler. Evidence: 0xA7C5 LD (HL),255
- Routine 0x9B96: character printer. Evidence: 0x9BA8 LD (DE),A
- Routine 0xEF9C: other. Evidence: 0xEFB4 LD (HL),A
- 0x9BD3 role: play-area renderer; per cell flagged in 0x620C it builds 8 pixel bytes + 1 attribute in 0x9E44 from scenery 0x644C (tiles 0xDB8E, 9 bytes), guard layers 0x6B0C and 0x6D4C (tiles 0xD39D, generated mask via 0x700C, mirror via table 0x5B80 in 0x9E24), player layer 0x68CC (tiles 0xF361) and foreground layer 0x668C (mask+data tiles at 0x9E4E, drawn last), then writes the cell to 0x4000 and the attribute at 0x9DAF LD (DE),A. Figure ink goes into the scenery attribute (AND 248 then OR colour; guards 0 unless tiles 164-166 take the flash colour 0x9B5C, player colour from 0x9D34).
- 0xAB13 role: figure block writer, 6 wide x 7 high tile numbers into a layer at cell offset (0x96D5); a cell is skipped where the scenery tile is 199 or above (the game's depth rule). Callers: player 0x970C (layer 0x68CC), guards 0x8D5A (IX table, layer 0x6B0C or 0x6D4C by IX+9 bit 7). 0xB734 is the same writer mirrored (facing left, entered from 0xAB1D).
- 0xA7BC role: clears the figure layers 0x68CC-0x6F8B to 0xFF before figures are written again. 0x9B96 role: text/HUD printer (font 0xF089; the score at 0xE4A3 prints through it). 0xEF9C role: cell flash effect, XORs two screen cells in place (called from the renderer at 0x9D28).
- Design: hook the renderer at its layer steps. Figure layers 0x6B0C, 0x6D4C and 0x68CC stop painting into the ULA cell; each figure (one 6x7 block written by 0xAB13/0xB734) becomes hardware sprites at its cell position (3x4 sprites of 16x16), patterns built from the same tile bytes, mask and mirror tables the renderer uses. Scenery, foreground, HUD, score and text stay on the ULA. Depth follows the game: cells the game skips (scenery tile 199+) stay empty in the sprite, and foreground cells (layer 0x668C) clear the sprite pixels under their mask, so the foreground still covers figures.
- Default 1: every figure from both callers of 0xAB13 above (player, guards) is a sprite; 0x9A65/0x9A8F (layer 0x668C and 0x620C, room changes) are scenery and stay on the ULA.
- Default 2: scenery, foreground layer, HUD, score and text (0x9B96) stay on the ULA.
- Default 3: depth from the game's own rule (scenery tile 199+ hides a figure cell, foreground layer drawn last).
- Default 4: colour as the original shows it: guards ink 0 (black), player ink from 0x9D34, flash colour 0x9B5C on guard tiles 164-166; one colour per figure type: guard black, player as 0x9D34 shows most of the time.
- Default 5: sprites off while menus, pause or message windows are up (text through 0x9B96 over the play area).
- Effects: the cell flash 0xEF9C and the flash colour stay as the original (ULA).
- Budget: 12 sprites per figure; patterns built at runtime each update (sprite.patterns_built_at_runtime true: 0x9E24 mirrors tile bytes through 0x5B80 per cell). Count figures per room in the worst scene at B1 against 128 sprites and the pattern memory.
- Design asks: effects, see-through, colour differs, unconvertible
- Chosen: none: knowledge.py eligible lists 0 eligible cards (16 deferred, 4 excluded: mem.hook_page_slot_free false); the game is a cell-layer renderer with grid-aligned figures, so the design is a game-specific renderer hook (lesson.grid-blocks-no-plot-hooks: no pixel plot hooks needed). Rejected: patch.xor-overlay-keep-ula (render.composition.xor false: figures are masked AND/OR into the cell at 0x9D60/0x9D66, not XORed), patch.attribute-shadow and patch.xor-shadow (excluded, no free hook page slot).
- Blitter evaluation: not used because the renderer writes single cells byte by byte (0x9DA7, 0x9DAF), there is no rectangular block copy to replace; sprite pattern uploads may use plain zxnDMA to port 0x5B with an OUT loop as the no-blitter fallback, decided at B1 (docs/DDMA.md).
- Approved: not yet (stage 0)
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"

## Lessons
- [none: nothing failed at the survey stage] failed: none
- [none: no new technique this stage] worked: none
- [local: the sprite blocks follow the game's own cell grid] worked: figures are tile numbers on an 18 x 32 cell grid, so the build cuts each figure layer into fixed 2 x 2 cell blocks (one 16 x 16 sprite per non-empty block) after the renderer runs; no per-figure tracking, no hook in 0xAB13/0xB734; the first auto passed (184 renders, 831040 pixels, 4 of 4 negatives); warning sign that it fits: figures never at pixel positions
- [local: per-cell figure stores turned into NOPs] worked: six stores (pixel byte and cell ink, per figure layer) became NOPs, the model run (original with those NOPs) matches the patched memory exactly, and the sprite layer over the patched screen equals the original pixels in every composed cell
- [local: SkoolKit models the LD A,I interrupt window but the verifier runs no interrupts] failed: a 30000-frame scratch verify had 3 of 3524 renders end with IFF off (register 26) after the hook: both HLIB_IFF_DI reads fell in SkoolKit's interrupt window, where hardware would have taken the interrupt before the second read; fixed in the verifier (patched machine int_active = 0), hook unchanged; cost 2 runs; warning sign: a register 26 mismatch only, on rare frames
- [kb] process: A1 read the survey's top screen writer 0x9BD3 and found a cell-layer renderer, not a copier, and 0x9B96 a text printer, not a figure plot; `scan --writers` over the five 576-byte layers named the player (0x68CC), guard (0x6B0C/0x6D4C) and foreground (0x668C) layers in one run; cost 1 scan (6000 frames); warning sign: one writer with 96% of pixel bytes and no block copy

## Friction
- reuse: [none: nothing reusable seen]
- retries: [none: no attempts lost]
- environment: [none: survey and aim run slow when many games share the machine; the first check hit its 540 s limit twice (exit 124, no attempt counted)]
- hand-rolled: [none: notes filled by hand as the stage says]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.grid-blocks-no-plot-hooks: applied; figures are 6x7-cell tile blocks on the grid, so the design hooks the renderer's layer steps, no pixel plot hooks

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (design, bulk): renderer 0x9BD3 and block writer 0xAB13/0xB734 proven; Chosen none (0 eligible cards).
- 2026-12-20 stage B1 (bulk): sites table, render hook (alt ROM + state page), six figure stores NOPed; plain and sprite .nex boot OK; auto --quick 2000 PASSED.
