# RoboCop (Ocean, 1988; 128K) - engine `robocop` (stage 3: waiting for the approved painting)

Techniques: `patch.scratch-redirect`, `patch.preserve-r`, `patch.restore-speed`, `patch.display-atomic-switch`, `patch.runtime-colour-map`, `detect.pacing-structure`, `detect.routine-removal`, `verify.update-locked-pace`

## Next session
Stage: 3 (colour: the painting)  State: engine takes a painted sheet (build default or `recolour`); the owner's
        decision 2026-12-01: ONE look, the painting; 1.0 is not published with the one-colour proposal
Inputs: reference-local/robocop: robocop.z80 (the TOSEC target, f983205b12d6617b068a227ce7800ad4), robocop.rzx
        (08787ee5b4f6284aa52451036ab042d8, 38,881 frames, the whole game to the ending text), robocop-start.z80
Branch: add-robocop (pushed, no PR)   Commit: (this file's commit)
Checks: selftest --game robocop --verify --stamp; JNext pace from the title and at seven scene bookmarks
Pending user answers: the painting import (not done in this session, see "Painting")
Start with: a painting on this engine's sheet -> `python nexclash.py recolour robocop_sprites.nex PAINTED.png --game
        robocop` (a preview), then its _colours.json as docs/profiles/robocop_colours.json (add it to the record's
        data), rebuild, `selftest.py REF --game robocop --verify --stamp`, pace, make_nxc.py (notes folder)
Read: "Painting", "Build (as verified)", "NXC", "Open" below
Open: the painting; a hardware play test

Notes folder (outside the repo, scripts and evidence):
/home/jon/Dev_Projects/NextTang-evidence/2026-11-02-nexclash/pilot/runs/robocop/ (scripts/: make_nxc.py, sheet.py,
removal.py, plotmodel.py, hookcost.py; pace*/ and pace_<scene>/: JNext pace; bookmarks/: the scene snapshots;
sheet2/: the colour pictures). Intake: ../model-test/robocop/sonnet/INTAKE.md.

## Facts (observed unless marked)
- 128K. Start snapshot at the title, PC 0xAC7C, ROM 0 selected (7FFD = 0 in play too: the game never selects ROM 1),
  IM 2, I = 0x83, vector to 0xD7D7 (bank 0 at 0xC000). Main loop 0x84E5: EI / HALT at 0x84F6-0x84F7, then the
  calls; one game update every 3 frames (10,296 of 10,308 loops), interrupts off from the first DI of the update
  (a plot, the composer or the blit) until the next EI / HALT.
- Not a multiload on a 128K. The tape's five turbo level blocks (18,090 / 21,930 / 18,090 / 14,338 / 8,258 bytes,
  each after a TZX "stop the tape if in 48K mode" block) are the 48K multiload; in 128K mode they all load at
  the start into banks 1, 3, 4, 6, 7. Banks 1, 4, 6, 7 never change over the whole recording (bank 3: 76-81 music
  variable bytes); each level's code and graphics are copied from them into bank 0 0xC000-0xEFFF and bank 2.
  So the patch needs no tape feeder and no prompt removal.
- Target: the TOSEC Games/Z80 entry `Robocop (1988)(Ocean)[128K].z80` (117,752 bytes, f983205b12d6617b068a227ce7800ad4),
  the original release's 128K dump at the title (as Cabal's). The Speedlock 7 tape was not used: its loader builds
  banks 0, 2 and 5, so a tape target would carry their residue (below).
- Tape (not the target): every TZX block of the Ocean tape is one nxc.py reads (0x10, 0x11, 0x14 data; 0x12, 0x13, 0x21,
  0x22, 0x2A, 0x30, 0x32 skipped). Banks 1, 3, 4, 6, 7 are on the tape verbatim (59-64 of each bank's 60-64
  distinct 256-byte chunks found in the TZX); banks 0, 2, 5 only partly (27/48, 20/63, 24/53: the loader builds
  them), so a tape-target patch would carry roughly those three banks' residue plus the engine (not measured).
- Recording coverage (robocop.rzx, by frame): level 1 street 700-5950; hostage scene 1 (first-person, the woman
  held at gunpoint) 6225-7150; level 2 street 7250-12970; Detroit Police and photofit 13190-16400 (a separate
  program, no update loop, drawn to the screen by overlay code in bank 0 0xF9xx-0xFDxx); level 3
  16600-24600 (cyan factory); level 4 24820-31960 (white interiors); level 5 32150-37640 with ED-209; final hostage scene (the
  President) 37830-38600; ending text from 38793. No level is missing; no game over (the ending is reached).

## Rendering model (scan of bank 0 0xF000-0xFFFF over all 38,881 frames, every writer and reader)
| Stage | Code | What |
|---|---|---|
| buffer | bank 0 0xF000-0xFFFF | 8 bands of 16 lines; line L, column C (bytes) at 0xF000 + (L & 15) * 256 + (L >> 4) * 32 + C |
| composer | 0x9362 (writes 0x93CB-0x9418, 0x9434-0x9477) | full redraw every update from 16x16 tiles (four 2-pixel pre-shifted sets in bank 0 0xD800-0xEFFF), beeper OUT 254 inside |
| figures | 0x8B4F, writes 0x8C27-0x8C90 (as stored), 0x8E44-0x8EC6 (mirrored, table 0x8000), 0x8CC3-0x8D3C (dissolve) | masked parts (AND mask, OR data), serpentine rows |
| shots | 0x9AF2 (writes 0x9B49, 0x9B5F) | 18 slots at 0x843D, 2 bytes x 4-16 lines, masked |
| crosshair | 0x720E-0x7240 (hostage scenes only; level code, other bytes there elsewhere) | a vertical line (AND 0xC7 / OR 0x10 down a column) and horizontal lines, drawn after every figure |
| other buffer writes | 0x61E0 fill 0xFF (level start), 0x6501 fill 0xFF (scene end), 0x9BA6 glyphs (frames 25029-25194), 0x9C57 level copy, overlay code bytes 0xF9D1-0xFC3A (police screens) | |
| blit | 0x94B1-0x95C4 (stack blit, DI) | columns 1-27, lines 0-127 to screen x bytes 1-27, y 8-135 |
| reveal | 0x62E7 (reads 0x62F7) | buffer to screen row by row with a beeper sweep (level start and end) |
- Readers of the buffer: the plotters, the blit, the reveal, the fills' LDIR, a level-data LDIR (0x66F8) and the
  police-screen overlay code; no game logic reads figure pixels (removal experiment below).
- Part record (HL at 0x8B4F): [y off][x off][graphic word]; graphic = [rows][width bytes] then rows x width
  (mask, data) byte pairs. D = y, E = x (bytes), carry = mirrored. Placement (plot model): top line = D - yoff;
  columns from E - xoff + 1 (as stored) or right to left from E + xoff + 1 (mirrored, bytes through the table at
  0x8000); even rows run in the stored direction, odd rows reversed; lines 0-127 and columns 1-27 kept.
- Dissolve: 0x9879 patches the plotter's jumps 0x8C21 / 0x8E3C to 0x8CAD / 0x8D02: random static (~(R OR mask))
  in the silhouette.
- Callers of 0x8B4F: 0x891B / 0x8925 / 0x8943 (player, two or three parts), 0x8767 / 0x8781 (5 object slots at
  0x8473 + 11 i, two parts each), 0x744C and 0xAE82 (level code, levels 4-5). ED-209 is NOT a plotter figure:
  the composer draws it from tiles (it stays in the ULA picture in the removal experiment).

## Feasibility (PLAYBOOK 3d; stage 1 record, condensed)
- Pacing (all 10,308 updates): a 3-frame update (212,724 T); busy time median 160,133 T, max 210,713 T (composer
  71.4K, blit 57.3K); slack median 52.6K T, min 2.0K T, under 15K T in 17 updates. AY music from 0x6155 (bank 3)
  and the ISR; beeper effects inside the composer and the reveal.
- isr (8,000 frames): handler 0xD7D7 uses R (LD A,R / RLA; the main loop sets R bit 7 at 0x84E3), up to 22 stack
  bytes, writes 7FFD (resets MMU slots 6 and 7 on the Next); touches slots 3-6 only.
- Removal (scripts/removal.py): every figure and shot plot into a scratch copy, the buffer put back: all 38,881
  frames in step, 52,544 plots, bank 0 at every one, no nesting: nothing reads the figures' buffer pixels.
- Plot model (scripts/plotmodel.py): exact on all but 211 of 46,304 plots: parts clipped at the top by an odd
  number of rows (AND 254 at 0x8B67) and dissolving parts clipped at a side; left to the verifier.
- Budgets: at most 14 parts and 11 shots an update; widths 2-7 bytes, heights up to 53 lines; at most 54 16x16
  sprites an update; graphics all end at or below 0xD7D8 (never in MMU slot 7).
- Decision: feasible the usual way: the plots write a scratch page (the buffer keeps what every reader but the blit
  expects), the parts are logged, the commit at the blit builds 4-bit patterns at 28 MHz with a cache. Rejected:
  hooking the blit alone (figures already merged), emulating the plots (the scratch page keeps the game's own
  plot, timing and clipping).

## Build (as verified)
- Memory: hooks in alt ROM image 0 (the game runs with ROM 0 selected and never reads the ROM: scan of 0x0000-0x3FFF
  over the whole recording), tables 0x2000-0x24FF, code from 0x2500; page H = Next page 26 at MMU slot 2 while a hook
  runs (the ISR never touches slot 2), the screen page 10 back on the way out; scratch = page 27 at slot 7 during a
  plot (interrupts off there, as in the original). Start-up tail 0x8300-0x8335 (0x82F0-0x83FE untouched by the
  recording; the IM 2 vector bytes 0x83FF / 0x8400 kept). Built from the TOSEC .z80 (the target); the recording's own
  start (robocop-start.z80) checks with the same sites.
- Sites (asm/robocop_hooks.asm header lists them with their original bytes): part log 0x8B52 / 0x8D58 (the
  level code at 0x7451 / 0x7457 / 0x745F jumps to 0x8D58 directly, so the log is there and not at 0x8B4F); plot
  entries 0x8C0C / 0x8E25 and exit 0x8C9E; shots 0x9AF2 / 0x9B41 / 0x9B77; commit 0x94B1; the blit's returns
  0x857D / 0x61EF; hides 0x61E0 / 0x6501 / 0x620B / 0x62E7; crosshair 0x720E / 0x7222 (level code: also patched
  in its stores, bank 4 0x18E8 and bank 7 0x35E8, which the game copies to 0x7200; banks 4 and 7 never change).
- Sprites: per part its 16x16 tiles (rows serpentine, mirrored through the game's table at 0x8000, a top clip
  rounded to an even row count as 0x8B67 does), 4-bit, in plot order (later on top), then the shots, then the
  crosshair; clip window x 8-223, y 8-135. Colour: one palette slice per kind (1 ink black, 2 body, 3 skin); the
  enemy kind is the game's object type (IY+10); the top 8 rows of a person's upper part use the skin entry.
  Dissolving figures: the silhouette filled with the hook's own static; where the game's dissolving variant draws
  nothing (0x8CB6 C >= 8, 0x8D06 C' - 1 >= 7) the part is not shown.
- Pattern cache: 128 four-bit patterns, keyed by (graphic, tile, mirrored, head rows), stamped with the update
  that used them; a pattern used by the last update (on screen) or this one is never overwritten; emptied at
  every hide hook (a level change puts other graphics at the same addresses).
- Pace: the commit opens a pace window at 28 MHz, the blit runs at 28 MHz, and the blit's return hook waits until
  the blit's own time (57,300 T = 4,021 sixteenths of a line, hlib_pace) has passed, less the 3.5 MHz time the small
  hooks took since the last window (a constant per hook, measured in the simulator: log 57, plot 32, shots 29, a
  shot 17, crosshair 21 sixteenths), then gives the caller's speed back.
- Not sprites: scenery, HUD, text, the police and photofit screens, ED-209 (the composer draws it from scenery
  tiles; it is part of the picture in the original too).

## Decisions (2026-12-01, for the owner's test copy)
- The crosshair of the two hostage scenes: sprites drawn on top of the figures, exactly where the game draws its
  lines (checked pixel by pixel against the game's own lines).
- ED-209: stays part of the scenery picture, as the game draws it (README says so).
- Dissolving enemies: random static in the figure's colour.
- Colours: the proposal below, in the test copy; the owner approves or changes it (~/nxc-test/RoboCop colours).
  RoboCop steel blue-grey (0x97) with black lines and visor; object types 0/10 leather brown, 1/9 denim blue, 2/11
  red, 3/18 green, 4/19 purple, 5/23 orange, 6/255 khaki, 8 pink, 7 and types 12/14/15/20 and the level objects
  dark grey; the hostage scenes' figures (types 16, 17, 21, 22, 254) a light dress colour; heads and bare skin
  0xF6; shots yellow.

## Painting (2026-12-01)
- Owner (2026-12-01): RoboCop ships with one look, the painted figures, through the menu's "Colour clash fix" (on:
  the painted sprites; off: the original game with the cheats). No "Enhanced colours" line; the one-colour-per-kind
  proposal is not reachable in a published patch.
- Keys: one per graphics byte pair, `[L<n>:]G<graphic>:<pair address>`, bit = pixel. A graphic's bytes are the
  same in every level that draws it for 229 of 236 graphics (prefix ''), the 7 others get the first level with
  those bytes. Not per object type: the enemy types share most graphics (types 0-11 draw about 100 graphics each);
  a pixel left unpainted keeps its kind's colour, so the per-type colours stay where nobody paints.
- Image list docs/profiles/robocop_images.json (`python -m nexclash.robocop images RZX`): 422 (level, graphic)
  images, 236 paintable, with MD5s (no game bytes); its MD5 is the colour identity (page H 0x40C0 in a build).
- Palette: one for every painted figure, sprite palette slice 0: 1 ink, 2 skin, 3-15 the kinds' colours (slice n's
  colour at index n), so the sheet shows today's colours and an unpainted pixel maps to its kind by index.
- Engine: directory page 28 (1024 x 8, (level, graphic) hashed) and image pages 29-37 (4 bytes a pair, fixed
  places, so recolour rewrites in place) at slot 7 during the commit (DI). `imgfind` once a part; `pbp` merges per
  pixel (clear stays clear, paint wins, else ink 1 / skin 2 / body = the kind's slice); cache key = entry + slice.
  Dissolving parts are not painted.
- Checks: a synthetic painting (7,417 pairs in 357 images, random indices) built and verified over the whole
  recording: IDENTICAL (the verifier maps each opaque pixel back to its pair and bit); unit cases pass; negative
  controls 6 of 6 caught (new: "painting ignored"); recolour both ways equals the direct builds byte for byte;
  `recolour.build_identity` matches the sheet's. Pace (JNext, synthetic painting): scenes +0.22% to +0.38%, from
  the title +5.86% (over 2%: the per-pixel merge on cache misses and a key per kind; a copy path for images whose
  every opaque pixel is painted is the planned remedy, not built).
- Not done here: importing the delivered painting (own layout: 607 poses, 58 colours) and a painted test copy.

## Results
- `selftest.py REF --game robocop --verify --stamp` (auto on the TOSEC .z80): plain a7e85f6c and sprites 9dbabcd2 (no colour map yet),
  boot OK (and as NEXLOAD loads it: the printer buffer, where the game keeps its font, put back); Verify
  robocop.rzx 38,881 frames, 42,244 figure plots (2,106 dissolving), 10,300 shot plots, 10,309 commits, 122,359
  hook events, 11,315,258 sprite pixels compared: IDENTICAL; dead-probe passes for A at plot / shot returns;
  dissolving parts clipped at a side compared only for drawn or not (88); unit cases (log full; 96 sprites, none
  dropped; four hide hooks with every sprite shown; the speed at four clocks; 60 crosshair positions) PASS;
  negative controls 5 of 5 caught (plot not redirected, mirror table skipped, R one short, hide hook hiding nothing,
  faces in the clothes' colour); ROM paths: no ROM byte used, the tail never read before written.
  Stamped again 2026-12-01 after the painting route (record robocop, checked deps in docs/records/robocop.json).
- Pace (JNext, `nexclash.pace`, probe 0x84F8, against the plain .nex): play from the title, 600 updates: +0.87%
  (busy third +0.91%); scene bookmarks cut from the recording, 300 updates each: level 2 +0.15%, hostage scene 1
  0.00%, level 3 0.00%, level 4 0.00%, level 5 0.00%, ED-209 +0.08%, final hostage scene 0.00%. Earlier builds:
  +31.3% (per-byte conversion), +12.7% (table lookups), +2.6% (blit at 28 MHz, no debt): pace/ folders.
- OverSpec from the patch menu (os2/, os3/): the menu, the loading picture while patching, the title, play with
  sprites.
- Flicker (`nexclash.flicker`, 300 frames of level 1 play, flicker4/): no frame out of step, no figure vanishing, no
  one-frame transients, no attribute flashes; warning only: 1.12 picture changes a game update against the
  original's 0.67 (the attribute burst moved to the blit's return; 1.21 before). The final hostage scene
  (flicker3/): no flicker found.
- Soak (soak1/, the playbook's random play): no freeze, loop or crash; 1,687 distinct pictures (original 1,752).

## NXC
- Test copy ~/nxc-test/RoboCop 1.0 test (2026-12-01, the one-colour proposal; not for publishing):
  `Robocop (1988)(Ocean)[128K].nxc` 34,171 bytes, 3526cf52983b3b1128ab9ca119450022, target the TOSEC .z80 (117,752
  bytes); applied: the sprite build with the tape's loading picture in its header (shown while patching,
  build_screen=nex), checked with nxc.apply. Made by the notes folder's scripts/make_nxc.py (nxc.py make, import-pok
  robocop_cheats.pok with the game's bytes as guards, the INF1 fields of nxc_fields.json, PRF1 lines). The cheat
  test package nxc2/ (eight trainers) is not a test copy.

## Cheats
- Kept, eight (the menu shows up to eight trainers, nxc.py TRAINERS_SHOWN): Infinite lives (0x653D 53->0),
  Immunity (0x9A74 248->201), No pause when shot (0x64C3 53->0), Infinite time (0x6350 61->0), Unlimited bullets
  (0x9632 255->0: the ammunition step at 0x962E, LD B,-1), Turbo speed (0x84F7 HALT->NOP), and new: No damage from
  shots (0x9A65-0x9A67 CALL 0x9A71 -> NOPs: the shot hit's damage call; contact still costs a little energy, so it
  differs from Immunity) and Start at level 3 (0xAC32 0->4: the level the new game sets at 0xAC2B).
- Tested both ways in OverSpec (os7/: the .nxc's menu with the fix on; os8/: fix off = the original game with the
  trainer, made by `nxc.py PATCH GAME --original --trainer N`; the scripted "9" key did not switch the menu's main
  line, so the fix-off runs use the tool's own route): without cheats lives 3->2->1 and energy falls (both ways);
  Infinite lives 3 throughout 12 x 250 frames walking into enemies; Immunity energy 5A FF throughout; No damage from
  shots energy 5A FF standing in fire, one point lost walking into enemies and regained, lives 3; Unlimited bullets
  firing 16 times 50 stays 50 (without: 50 -> 40); Infinite time the clock at 4:00 after 2,870 frames (without:
  3:50); Start at level 3: level byte 04 and the cyan factory; No pause when shot and Turbo speed: the byte in place
  and the game running (their effects as in the intake). Every result the same with the fix on and off.
- Tested and left out: full weapons (all four weapons' ammunition 99 by the reset value 0x626E): the game crashed;
  No Enemies (jumps into data), the archive's first Infinite Time (a data byte), Number of lives (no effect).

## Hardware checklist (PLAYBOOK 6b; BRIEFING A1)
- DivMMC automap: the build starts with NextReg 0x0A bit 4 cleared (z80tonex.automap_off), the stub clears
  0x06 bit 4.
- NEXLOAD: the printer buffer holds the game's font; the stub puts it back (keep_printer_buffer), checked by a
  boot as NEXLOAD loads.
- Sprites left by a previous program: the setup hides all 128 and sets the clip window, transparency index 0,
  the palette and NR 0x15 = 0x01.
- Interrupts inside hooks: the part log and the hide hooks may run with interrupts on; they map page H at slot
  2 (the ISR touches slots 3-6 only, isr over 8,000 frames) and keep the stack in it; the plot and shot hooks map
  slot 7 only where the original has DI. NextReg 0x243B is read only with interrupts off (commit, pace).
- 28 MHz: the commit and the blit (interrupts off); the speed the commit found is given back at the blit's
  return (unit case at all four speeds).
- Not yet on a Spectrum Next: the pace in JNext and the pictures in OverSpec only.

## Open
- The painting (above): the approved sheet, then the build default, verify, stamp, the painted build's pace.
- The menu's main line by key in a scripted OverSpec run ("9" did not toggle it); fix-off tested through nxc.py.
- The dissolving variant's side clipping (a game bug: it skips no graphic bytes per row, or draws nothing) is
  shown as the figure's own silhouette; such parts are compared only for "drawn or not" (count in Results).
- Pace measured with random play; the busiest updates of the recording (slack under 15K T in 17 of 10,308) are
  covered by the window's padding, not measured one by one.

## Lessons
- [local: RoboCop facts] The 128K tape is one load (banks 1, 3, 4, 6, 7 never change in play); "multiload" was
  the 48K behaviour.
- [local: game facts] A back-buffer composer whose plotters keep the DI they already had can plot into a scratch
  page at MMU slot 7 with no timing change: removal experiment in step over the whole game, then the verifier on
  every plot (demonstrated in the simulator, not on hardware).
- [deferred Open: reconsider when another game needs the full routine-span list] `scan --writers` lists at most 20
  routine spans and then "...": three of RoboCop's 23 buffer writer spans (overlay code) were hidden; a hand-rolled
  writer census found them.
- [local: game facts] Log a part where every path into the plotter meets (0x8B52 / 0x8D58), not at the routine's
  entry: level code jumps to 0x8D58 directly (0x7451, 0x7457, 0x745F); a search for JP / CALL to every address in
  the plotter's first block found them.
- [local: game facts, the general rule is the pace-limiter card] A 3-frame update with little slack: running the
  game's own blit at 28 MHz frees the time the sprite commit needs; the window is padded back to the blit's own
  time and charged the small hooks' 3.5 MHz time, so the update keeps its length (JNext +0.87%, from +31%).
- [deferred Open: reconsider when another 4-bit engine fails it] hooklib.NextModel counts "upload into a shown
  pattern" per 256-byte slot and on any 0x303B write (false hits for 4-bit patterns and attribute bursts); the
  engine checks the 128-byte pattern at its first byte instead.
- [local: game facts; the rule is ENGINE_TEMPLATES checklist item 5] The game keeps its font at 0x5B00 (the glyph
  printer 0x9B90 reads it): the ROM-path check's printer-buffer warning caught the missing keep_printer_buffer
  after the first full run; the boot check now also boots as NEXLOAD loads and compares 0x5B00-0x5BFF.
- [local: verifier facts] A dead-register probe must page memory as the game does: the plot's caller goes on into
  the music call (bank 3 at 0xC000); a flat 64K probe ran bank 0's bytes there and called A live.

- [local: engine facts; the card is patch.runtime-colour-map] A 128K game whose level graphics share addresses
  across levels: key the colour map by graphic address and add the level only where the graphic's bytes differ
  (7 of 236 here, from the recording's MD5s), or every shared figure is painted once per level.
- [local: verifier facts] The verifier's left column must wrap in 8 bits as the hooks do (x offset 255 on RoboCop's
  third part): the painted check found it, the one-colour compare could not (same colour either way).

## Technique use
- detect.pacing-structure: helped: the 3-frame update and its slack decided where new work may run.
- detect.routine-removal: helped: the scratch-page removal kept the whole recording in step, so no consumer of the
  figure pixels.
- patch.scratch-redirect: used: the plots write page 27 at slot 7; the verifier checks the scratch gets the
  original's buffer writes and the buffer none.
- patch.preserve-r: helped: every hook's R constant came from the verifier's R difference.
- patch.restore-speed: used: the commit latches the speed, the blit's return gives it back.
- patch.display-atomic-switch: used: cache stamps keep uploads out of shown patterns, attributes in one burst.
- verify.update-locked-pace: helped: it measured +31% / +12.7% / +2.6% / +0.87% across four builds.
- patch.runtime-colour-map: used: per-image tables in pages the game never maps, one slot during the commit, merged
  per pixel at the upload; a synthetic painting verified over the whole recording.

## Friction
- reuse: [local: removal.py, plotmodel.py, sheet.py and make_nxc.py hold RoboCop's addresses; kept in the notes folder]
- retries: [local: verifier] one pooled simulator slot shared by the original, patched and probe runs gave false
  "plot wrote the buffer" failures until each got its own slot ('o', 'p', 'c').
- environment: [local: OverSpec scenario] the "9" key did not switch the patch menu's main line in a scripted
  run; the fix-off trials used nxc.py --original --trainer instead.
- retries: [deferred Open: reconsider when another engine's recolour is next touched] `recolour.pick` without --game
  stops on hysteria.recolour's KeyError for this .nex; `--game robocop` works.
- hand-rolled: [local: scene bookmarks for pace] snapshots cut from the recording with rzx.cut and rzx.extract,
  each built plain and with sprites.
- scratch: [local: scripts kept in the notes folder runs/robocop/scripts as the next round's starting point]

## Stage log
- 2026-12-01 stage 1 (feasibility 3d, no build): about 3.5 h, about 70 tool calls, no user rounds.
- 2026-12-01 stages 2-3 (engine, verification, pace, test copy, colour proposal): about 6 h, about 170 tool calls,
  one coordinator round (the four decisions).
- 2026-12-01 stage 3 (painting route, sheet, cheats both ways, flicker, soak): about 3 h, about 120 tool calls,
  three coordinator rounds (painting, one look, both ways).
