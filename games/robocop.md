# RoboCop (Ocean, 1988; 128K) - engine `robocop` (stage 3: the owner's approved painting; 1.0 test copy)

Techniques: `patch.scratch-redirect`, `patch.preserve-r`, `patch.restore-speed`, `patch.display-atomic-switch`, `patch.runtime-colour-map`, `detect.pacing-structure`, `detect.routine-removal`, `verify.update-locked-pace`

## Next session
Stage: 3 (delivered: the owner's approved painting, the 1.0 test copy)  State: the owner plays the test copy
Inputs: reference-local/robocop: robocop.z80 (TOSEC target, f983205b), robocop.rzx (08787ee5, 38,881 frames, the
        whole game), robocop-start.z80; ~/nxc-test/RoboCop Enhanced painting/ (the sheet 807fc5ac, layout, untouched copy)
Branch: add-robocop (pushed, no PR)   Commit: (this file's commit)
Checks: selftest --game robocop --verify --stamp (NEXCLASH_ROM_PATHS_CACHE=off, see Lessons); JNext pace from the
        title and at seven scene bookmarks (notes folder scripts/pace_all.sh)
Pending user answers: the owner's play test (and any repaint)
Start with: a repaint -> notes folder scripts/rebuild_testcopy.sh EDITED.png; as the build default: robocop_paint
        import (its docstring) into docs/profiles/robocop_colours.json, the record's outputs MD5, stamp
Read: "Painting", "Results", "NXC", "Open" below
Open: a hardware play test; the pickups (scenery tiles) unpainted

Notes folder (outside the repo, scripts and evidence):
/home/jon/Dev_Projects/NextTang-evidence/2026-11-02-nexclash/pilot/runs/robocop/ (scripts/: make_nxc.py, sheet.py,
removal.py, plotmodel.py, hookcost.py; capbytes.py, an_*.py: the painting analysis; make_testcopy.py,
rebuild_testcopy.sh: the test copy; pace_all.sh, flicker_soak.sh, cheats_both.py, dot_fixoff.py, mock_compare.py,
figures_report.py: the checks; pace*/ and pace_<scene>/: JNext pace; bookmarks/: the scene snapshots).
Intake: ../model-test/robocop/sonnet/INTAKE.md.

## Facts (observed unless marked)
- 128K. Start snapshot at the title, PC 0xAC7C, ROM 0 selected (7FFD = 0 in play too: the game never selects ROM 1),
  IM 2, I = 0x83, vector to 0xD7D7 (bank 0 at 0xC000). Main loop 0x84E5: EI / HALT at 0x84F6-0x84F7, then the
  calls; one game update every 3 frames (10,296 of 10,308 loops), interrupts off from the first DI of the update
  (a plot, the composer or the blit) until the next EI / HALT.
- Not a multiload on a 128K: the five level blocks (the 48K multiload) all load at the start into banks 1, 3, 4, 6,
  7, which never change in play (bank 3: music variables); each level is copied from them into bank 0 0xC000-0xEFFF
  and bank 2. No tape feeder, no prompt removal.
- Target: the TOSEC Games/Z80 entry `Robocop (1988)(Ocean)[128K].z80` (117,752 bytes, f983205b12d6617b068a227ce7800ad4),
  the original release's 128K dump at the title (as Cabal's). The Speedlock 7 tape was not used: its loader builds
  banks 0, 2 and 5, so a tape target would carry their residue (below).
- Tape (not the target): nxc.py reads every block; banks 1, 3, 4, 6, 7 are on it verbatim, banks 0, 2, 5 only partly
  (the loader builds them), so a tape-target patch would carry those banks' residue.
- Recording (by frame): level 1 street 700-5950; hostage scene 1 6225-7150; level 2 7250-12970; police and photofit
  13190-16400 (overlay code, no update loop); level 3 16600-24600 (cyan factory); level 4 24820-31960; level 5
  32150-37640 with ED-209; final hostage scene 37830-38600; ending text from 38793. Every level; no game over.

## Rendering model (scan of bank 0 0xF000-0xFFFF over all 38,881 frames, every writer and reader)
| Stage | Code | What |
|---|---|---|
| buffer | bank 0 0xF000-0xFFFF | 8 bands of 16 lines; line L, column C (bytes) at 0xF000 + (L & 15) * 256 + (L >> 4) * 32 + C |
| composer | 0x9362 | full redraw every update from 16x16 tiles (pre-shifted sets, bank 0 0xD800-0xEFFF), beeper inside |
| figures | 0x8B4F, writes 0x8C27-0x8C90 (as stored), 0x8E44-0x8EC6 (mirrored, table 0x8000), 0x8CC3-0x8D3C (dissolve) | masked parts (AND mask, OR data), serpentine rows |
| shots | 0x9AF2 (writes 0x9B49, 0x9B5F) | 18 slots at 0x843D, 2 bytes x 4-16 lines, masked |
| crosshair | 0x720E-0x7240 (hostage scenes only; level code, other bytes there elsewhere) | a vertical line (AND 0xC7 / OR 0x10 down a column) and horizontal lines, drawn after every figure |
| other buffer writes | 0x61E0 / 0x6501 fills (level start, scene end), 0x9BA6 glyphs, 0x9C57 level copy, police overlay code | |
| blit | 0x94B1-0x95C4 (stack blit, DI) | columns 1-27, lines 0-127 to screen x bytes 1-27, y 8-135 |
| reveal | 0x62E7 (0x6148, 0x650E) | buffer to screen line by line, even then odd lines, a beeper sweep: 186 frames |
- Readers of the buffer: plotters, blit, reveal, the fills, a level-data LDIR (0x66F8), the police overlay code; no
  game logic reads figure pixels (removal experiment below).
- Part record (HL at 0x8B4F): [y off][x off][graphic word]; graphic = [rows][width bytes] then rows x width
  (mask, data) byte pairs. D = y, E = x (bytes), carry = mirrored. Placement (plot model): top line = D - yoff;
  columns from E - xoff + 1 (as stored) or right to left from E + xoff + 1 (mirrored, bytes through the table at
  0x8000); even rows run in the stored direction, odd rows reversed; lines 0-127 and columns 1-27 kept.
- Dissolve: 0x9879 points the plotter's jumps 0x8C21 / 0x8E3C at 0x8CAD / 0x8D02: static in the silhouette.
- Callers of 0x8B4F: 0x891B / 0x8925 / 0x8943 (player), 0x8767 / 0x8781 (5 object slots at 0x8473 + 11 i), 0x744C
  and 0xAE82 (level code). ED-209 is drawn by the composer from tiles, not by the plotter.

## Feasibility (PLAYBOOK 3d; stage 1 record, condensed)
- Pacing (all 10,308 updates): a 3-frame update (212,724 T); busy median 160,133 T, max 210,713 T (composer 71.4K,
  blit 57.3K); slack median 52.6K T, min 2.0K T. AY music (0x6155, bank 3; the ISR); beeper in composer and reveal.
- isr: handler 0xD7D7 uses R, up to 22 stack bytes, writes 7FFD (resets MMU slots 6-7 on the Next), slots 3-6 only.
- Removal (scripts/removal.py): every figure and shot plot into a scratch copy, the buffer put back: all 38,881
  frames in step, 52,544 plots, bank 0 at every one, no nesting: nothing reads the figures' buffer pixels.
- Plot model (scripts/plotmodel.py): exact on all but 211 of 46,304 plots: parts clipped at the top by an odd
  number of rows (AND 254 at 0x8B67) and dissolving parts clipped at a side; left to the verifier.
- Budgets: at most 14 parts and 11 shots an update; widths 2-7 bytes, heights up to 53 lines; at most 54 16x16
  sprites an update; graphics all end at or below 0xD7D8 (never in MMU slot 7).
- Decision: the plots write a scratch page, the parts are logged, the commit at the blit builds 4-bit patterns at
  28 MHz with a cache. Rejected: the blit alone (figures merged), emulating the plots.

## Build (as verified)
- Memory: hooks in alt ROM image 0 (the game never reads the ROM), tables 0x2000-0x24FF, code from 0x2500; page H =
  page 26 at slot 2 while a hook runs (the ISR never touches slot 2); scratch = page 27 at slot 7 during a plot (DI,
  as the original). Start-up tail 0x8300-0x8335 (untouched by the recording; IM 2 vector 0x83FF / 0x8400 kept).
  Built from the TOSEC .z80; robocop-start.z80 has the same sites.
- Sites (asm/robocop_hooks.asm header lists them with their original bytes): part log 0x8B52 / 0x8D58 (the
  level code at 0x7451 / 0x7457 / 0x745F jumps to 0x8D58 directly, so the log is there and not at 0x8B4F); plot
  entries 0x8C0C / 0x8E25 and exit 0x8C9E; shots 0x9AF2 / 0x9B41 / 0x9B77; commit 0x94B1; the blit's returns
  0x857D / 0x61EF; hides 0x61E0 / 0x6501 / 0x620B; the reveal 0x62E7 (the logged figures shown, clip window empty)
  and 0x62F4 (each copied line: the clip window down to it); crosshair 0x720E / 0x7222 (level code: also patched
  in its stores, bank 4 0x18E8 and bank 7 0x35E8, which the game copies to 0x7200; banks 4 and 7 never change).
- Sprites: per part its 16x16 tiles (rows serpentine, mirrored through the game's table at 0x8000, a top clip
  rounded to an even row count as 0x8B67 does), 4-bit, in plot order (later on top), then the shots, then the
  crosshair; clip window x 8-223, y 8-135. Colour: the owner's approved painting ("Painting" below); the kind is
  the game's object type (IY+10) for the enemy slots, 0xF0 RoboCop, 0xF1 the level objects, 0xF2 the shots.
  Dissolving figures: the mask's silhouette in the image's colours with the hook's own static drawn black; where
  the game's dissolving variant draws nothing (0x8CB6 C >= 8, 0x8D06 C' - 1 >= 7) the part is not shown.
- Pattern cache: 128 four-bit patterns, keyed by (image place, tile, mirrored, dissolving) for a painted part
  (any kind showing the same image shares them), (graphic, tile, flags, head rows) otherwise; stamped with the
  update that used them; a pattern used by the last update (on screen) or this one is never overwritten; emptied
  at every hide hook (a level change puts other graphics at the same addresses).
- Pace: the commit opens a pace window at 28 MHz, the blit runs at 28 MHz, and the blit's return hook waits until
  the blit's own time (57,300 T = 4,021 sixteenths of a line, hlib_pace) has passed, less the 3.5 MHz time the small
  hooks took since the last window (a constant per hook, measured in the simulator: log 57, plot 32, shots 29, a
  shot 17, crosshair 21 sixteenths), then gives the caller's speed back.
- Not sprites: scenery, HUD, text, the police and photofit screens, ED-209 (the composer draws it from scenery
  tiles; it is part of the picture in the original too).

## Decisions (2026-12-01, for the owner's test copy)
- The hostage scenes' crosshair: sprites on top of the figures where the game draws its lines (checked pixel by
  pixel). ED-209: part of the scenery, as the game draws it. Dissolving enemies: static in the figure's colours.
- Colours: the owner's approved painting; the one-colour proposal is gone from the engine.

## Painting (2026-12-01): the owner's approved painting
- Owner (2026-12-01): two looks only, the painting or the original game with the cheats (menu: NXC below).
- Sheet (807fc5ac) on its own layout: 607 pictures (whole poses of one to four parts), 1,970 placements (drawing,
  x, y, mirrored, object type, caller, record, level, graphic, SHA-1 of its pairs), 58 RGB333 swatches; 342 pixels
  changed by the owner (the hostage scenes).
- Importer nexclash/robocop_paint.py: graphic bytes from the player's game file (by content; never stored); every
  placement must reproduce its picture's silhouette, paint outside a silhouette or a picture with no sprite stops
  the import (unless named in --not-sprites). Per (graphic, kind) a pixel takes the colour of every picture where
  it is the topmost part's: the owner's change over the untouched copies (--base), else the most used. 603 of 607
  pictures placed (F604-F607, the pickups, are scenery tiles: named); 264 graphics, 1,070 (graphic, kind) images,
  339 distinct; 13,382 pixels took the most used colour, 70 the owner's change, 5 changed two ways; 5,691 pixels no
  picture shows took their neighbours'.
- Coverage: all 2,310 (level, graphic, kind) draws of the recording are painted for their own kind; no stand-in
  (an unknown graphic: the kind's slice, 1 black, 2 and 3 its commonest colours; unit case).
- Colours: nine-bit palette (NR 0x44); 10 slices packed from the images' colour sets (1 black in each), slice 1 the
  crosshair. One slice per (graphic, kind) image, 15 colours a part (27 two-part figures show 16-18). Over: D25E
  (final captor's upper body, F159-F169): 16, one 109,109,109 pixel drawn 109,109,72. 4-bit, not 8-bit: 128
  patterns (two updates need up to 108) and half the upload; 8-bit has 64.
- Engine: a directory (pages 28-29, (graphic, kind) hashed, level 0xFF = any) and images (pages 30 up, 4 bytes a
  pair: a colour field over the graphic's box, clear pixels filled from neighbours, so no shape is carried);
  imgfind: a 256-entry memo, the kind's entry, the graphic's any-kind entry; a tile row = the image bytes ANDed
  with the game's own opaque pixels (TM0-TM3), mirrored through the game's table at 0x8000 (prows: prow / prowm).
- The look (figures_report.py, 644 figures as the build draws them): nothing outside an outline (the game's mask),
  no white on a rim, black inside the outline at most 1.81% (F473; 0% for most); hostage and captor apart.

## Results
- Stamp (`selftest.py REF --game robocop --verify --stamp`, NEXCLASH_ROM_PATHS_CACHE=off): plain a7e85f6c, sprites
  4e7d622e (the painting), boot OK (and as NEXLOAD loads it); robocop.rzx 38,881 frames, 42,244 figure plots (2,106
  dissolving), every one painted, 10,300 shot plots, 10,309 commits, 19 reveals (2,432 lines), 124,791 hook events,
  11,323,953 sprite pixels in the painting's colours: IDENTICAL (88 boxed dissolving parts, the game bug); unit cases PASS (log full;
  96 sprites; four hide hooks; four speeds; 60 crosshair positions; a graphic with no painting); negative controls 7
  of 7 (plot not redirected, mirror table skipped (prowm), R one short, hide hook hiding nothing, the reveal
  without its figures, kinds not told apart, painting ignored).
- Pace (JNext, probe 0x84F8, against the plain .nex; pace_paint8/): title 600 updates +1.48%, in lockstep all 600
  (pace_profile_lock.json; seeds 2 / 3: +0.74% / +1.30% up to their first difference at 365 / 187); scenes 300
  updates: level 2 +0.07%, the rest 0.00%. Painted builds: merge per pixel +5.86%, masked copy +3.00%, row pointer
  +2.43%, memo +1.75%, the reveal fix +2.02%, the painted row loop (prows) +1.48%.
- Flicker (flicker_paint3/, flicker_paint_h2c/, flicker_reveal_*/): level 1 play, the final hostage scene and the
  level-1 reveal: no frame out of step, no figure vanishing, no one-frame transients or attribute flashes; level 1
  1.14 picture changes an update (original 0.67; the one-colour build 1.12: warning only).
- Soak (15 emulated minutes, soak_paint4/, restart keys every 600 frames): no freeze, loop or crash; with them every
  3,000 frames (soak_paint3/) the build waited in the controls menu (PC 0xAC7C) for them: its play diverged.
- OverSpec (cab590e) from the patch menu (os_final/): level 1 (its start too), both hostage scenes, level 7.
  Mock-ups (mock_compare.py, at their frames): street 1 of 1,639 figure pixels differ, first hostage 101 of 2,453
  (her edges against the captor), later level 2 of 1,258.

## NXC
- Test copy ~/nxc-test/RoboCop 1.0 test (not for publishing): `Robocop (1988)(Ocean)[128K].nxc` 63,778 bytes,
  9784b18e88eb4a22947befc7d8354a91 (the one-line menu kept as "... before the menu change.nxc", ce285ee9), target
  the TOSEC .z80. scripts/make_testcopy2.py: base = the painted build (loading picture in its header) with every hook
  site back to the game's bytes (banks 0-7 = the game but the start-up tail); one colour set "Painted" = the build
  (9fee642b). Menu (owner 2026-12-01: both standard lines, never plain sprites): 9 Colour clash fix [ ON], 0
  Enhanced colours [OFF] (a set line always starts off; rules never touch the main line). Fix and Enhanced on: the
  painting; Enhanced off: the game with its hooks left out; fix off: the player's file; with the cheats chosen.
  dot_combos.py (the dot command on the Z80 harness): every combination, with and without a cheat: PASS. OverSpec
  (72e9179): the menu, key 0 and play painted; untouched, the original. rebuild_testcopy.sh EDITED.png: one command.
- Fix-off key: OverSpec's menu holds the main line [ ON] (the format); the dot command switches it.
## Cheats
- Kept, eight (TRAINERS_SHOWN): Infinite lives (0x653D 53->0), Immunity (0x9A74 248->201), No pause when shot
  (0x64C3 53->0), Infinite time (0x6350 61->0), Unlimited bullets (0x9632 255->0, LD B,-1 at 0x962E), Turbo speed
  (0x84F7 HALT->NOP), new: No damage from shots (0x9A65-0x9A67 the damage CALL -> NOPs; contact still costs) and
  Start at level 3 (0xAC32 0->4).
- Painted build (cheats_paint/, scripts/cheats_both.py, rules in the script): with the fix on (the .nxc's menu in
  OverSpec) and off (`nxc.py PATCH GAME --original --trainer N`, the original as the dot command writes it) the
  baseline and all eight cheats PASS, the same verdict both ways.
  Readings: lives (0x9CCC), energy (0x9CC0), ammunition (0x84D5, BCD: 50 -> 33 firing, 50 with the cheat), the
  clock (0x6049-0x604C), the level byte.
- Tested and left out: full weapons (all four weapons' ammunition 99 by the reset value 0x626E): the game crashed;
  No Enemies (jumps into data), the archive's first Infinite Time (a data byte), Number of lives (no effect).

## Hardware checklist (PLAYBOOK 6b; BRIEFING A1)
- DivMMC automap off at the start (z80tonex.automap_off; the stub clears 0x06 bit 4). NEXLOAD: the printer buffer
  (the game's font) put back, a boot as NEXLOAD loads checks it. The setup hides all 128 sprites, sets the clip
  window, transparency 0, the nine-bit palette (NR 0x44) and NR 0x15 = 0x01.
- Interrupts: the part log and hide hooks may run with them on (page H at slot 2, which the ISR never touches; the
  stack in it); plot and shot hooks map slot 7 only under the original's DI; 0x243B read only with them off.
- 28 MHz for the commit and the blit (DI); the speed found is given back at the blit's return (unit case, four
  speeds). Not yet on a Spectrum Next: pace in JNext, pictures in OverSpec.

## Open
- A hardware play test (pace in JNext, pictures in OverSpec only).
- The pickups (F604-F607) and ED-209 are scenery tiles: not painted (the scenery composer would need its own route).
- In OverSpec the fix cannot be switched off from the patch menu (format and emulator design, NXC above); the README
  says so.
- selftest's input audit and the rom_paths cache (Lessons): the stamp ran with NEXCLASH_ROM_PATHS_CACHE=off.
- The dissolving variant's side clipping (a game bug: it skips no graphic bytes per row, or draws nothing) is
  shown as the figure's own silhouette; such parts are compared only for "drawn or not" (count in Results).
- Pace measured with random play; the busiest updates of the recording (slack under 15K T in 17 of 10,308) are
  covered by the window's padding, not measured one by one.

## Lessons
- [local: RoboCop facts] The 128K tape is one load (banks 1, 3, 4, 6, 7 never change in play); "multiload" was
  the 48K behaviour.
- [local: game facts] Plotters that keep their own DI can plot into a scratch page at slot 7 with no timing change
  (removal experiment over the whole game, then the verifier on every plot; simulator only).
- [deferred Open: reconsider when another game needs the full routine-span list] `scan --writers` lists at most 20
  routine spans: three of RoboCop's 23 (overlay code) were hidden.
- [local: game facts] Log a part where every path into the plotter meets (0x8B52 / 0x8D58), not at its entry:
  level code jumps to 0x8D58 directly (0x7451, 0x7457, 0x745F).
- [local: game facts, the general rule is the pace-limiter card] A 3-frame update with little slack: the game's own
  blit at 28 MHz frees the commit's time; the window padded back to the blit's own time (JNext +0.87%, from +31%).
- [deferred Open: reconsider when another 4-bit engine fails it] hooklib.NextModel counts "upload into a shown
  pattern" per 256-byte slot (false hits for 4-bit patterns); the engine checks the 128-byte pattern instead.
- [local: game facts; the rule is ENGINE_TEMPLATES checklist item 5] The font lives at 0x5B00: the ROM-path
  check's printer-buffer warning caught the missing keep_printer_buffer; the boot check also boots as NEXLOAD does.
- [local: verifier facts] A dead-register probe must page memory as the game does: the plot's caller goes on into
  the music call (bank 3 at 0xC000); a flat 64K probe ran bank 0's bytes there and called A live.

- [local: engine facts] Level graphics share addresses across levels: the level goes in a painting's key only where
  a graphic's bytes differ (2 of 264 with the owner's sheet: AA58, C456).
- [local: verifier facts] The verifier's left column must wrap in 8 bits as the hooks do (x offset 255 on RoboCop's
  third part): only a painted check can see it.

- [kb lesson.painted-image-colour-field-and-mask: the card is at its size budget] The painted build's extra time was
  not more pattern builds (3.64 a commit against 3.87 unpainted, over 6,000 frames) but the merge per pixel and two
  directory probes per part: a colour field ANDed with the game's own opaque bits and a 256-entry lookup memo took
  the title pace from +5.86% to +1.75% (observed, JNext). The colour field over the whole box (clear pixels filled
  from their neighbours) also keeps the shapes out of the patch: the game's mask decides what is drawn.
- [local: the owner's sheet layout] Each placement's x, y is the drawn graphic's first opaque column and row
  (mirrored included); the drawing sources' crop_left holds only for the stored direction (978 placements fell
  outside their picture with it, none with the bounding box).
- [local: RoboCop's object types] One graphic is painted differently for different types (uniforms) and one person
  is drawn under several types (the first captor as 0, 2, 16, 254): key the painting by (graphic, kind) with an
  any-kind entry per graphic, the exact kind first.
- [doc docs/NXC_PATCHES.md §6. Checks before committing] OverSpec runs an .nxc as the .nex that carries its menu
  (main line fixed [ ON]): why the scripted "9" did nothing; fix off checked on the patch tools' Z80 harness.
- [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] Two looks only (painted or original): base = the
  build with its hooks left out, one colour set = the build; a set line cannot start [ ON] (no format field).
- [deferred Open: reconsider when another stamp reads the rom_paths cache] selftest's input audit failed the stamp
  for reading ~/.cache/nexclash/rom_paths (an entry an earlier run wrote): NEXCLASH_ROM_PATHS_CACHE=off for the
  stamp; the audit could allow the cache folder.

- [kb lesson.buffer-reveal-shows-figures-outside-commits: cross-game, no card has room] The level-start reveal
  (0x62E7) copies the buffer, figures included, for 186 frames (3.7 s) before the first commit: its hide hook left
  them missing, unseen by a verifier that compares at commits; an OverSpec pair, fix on and off, showed it.

- [local: RoboCop's pace profile] Without state addresses seeds 2 / 3 diverged (-13.7% / +19.4%);
  pace_profile_lock.json (lives, level, energy, clock) checks lockstep. The reveal's length shifts later phases.
- [none: no new finding]

## Technique use
- detect.pacing-structure: helped: the 3-frame update and its slack decided where new work may run.
- detect.routine-removal: helped: the scratch-page removal kept the whole recording in step.
- patch.scratch-redirect: used: the plots write page 27 at slot 7.
- patch.preserve-r: helped: every hook's R constant came from the verifier's R difference.
- patch.restore-speed: used: the commit latches the speed, the blit's return gives it back.
- patch.display-atomic-switch: used: cache stamps keep uploads out of shown patterns, attributes in one burst.
- verify.update-locked-pace: helped: every build's pace; state addresses made it a lockstep measure.
- patch.runtime-colour-map: used: (graphic, kind) images as colour fields ANDed with the game's own pixels, a
  directory and memo, in pages the game never maps, one slot during the commit (the first route merged
  per pixel at the upload).
- patch.iff-safe-read: helped: HLIB_IFF_DI at build entry.

## Lesson use
- [none: card only]

## Friction
- reuse: [local: the notes folder's scripts hold RoboCop's addresses]
- retries: [local: verifier] one pooled simulator slot shared by the original, patched and probe runs gave false
  "plot wrote the buffer" failures until each got its own slot ('o', 'p', 'c').
- environment: [doc docs/NXC_PATCHES.md §6. Checks before committing] the scripted "9" in OverSpec's patch menu
  (the main line fixed on there).
- environment: [deferred Open: reconsider when another stamp reads the rom_paths cache] the stamp's input audit and
  the rom_paths cache (Lessons).
- hand-rolled: [local: the owner's pose layout] the importer, the per-figure report and the mock-up comparison are
  RoboCop's (nexclash/robocop_paint.py, notes folder scripts).
- hand-rolled: [local: scene bookmarks for pace] snapshots cut with rzx.cut / rzx.extract.
- scratch: [local: kept in the notes folder's scripts]

## Stage log
- 2026-12-01 stage 1 (feasibility 3d): about 3.5 h, 70 calls. Stages 2-3 (engine, verification, pace, test
  copy, proposal): about 6 h, 170 calls, one coordinator round. Stage 3 (first painting route, cheats both
  ways, flicker, soak): about 3 h, 120 calls, three coordinator rounds.
- 2026-12-01 stage 3 (the owner's approved painting: importer, per-kind palettes, masked copy, memo, test copy,
  cheats both ways, flicker, soak, menu key, the reveal): about 3 h, about 260 calls, two coordinator notes
  (OverSpec builds).
