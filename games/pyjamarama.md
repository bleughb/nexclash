# Pyjamarama 1.3: the video games room (jattree/nxc#37), 2026-12-01

Report: "a video game room in which Wally plays sort of Space Invaders ... completely dark, no sprites are visible, until
you die". Reproduced in published 1.2 from its patch menu (OverSpec cab590e): dark, no sprite shown; the death animation
shows all 24 invaders, then dark again (run folder issue37/work/os/r12_*.png).

Cause: room 21's script runs action 19 (62715) at the VIDEO GAMES door: the invaders game, rooms 30-36, with its own loop
62635 (43900, 6 x 62380, 62934, 62679 exit, 62751 shot, 63041 bombs, its delay 62893, 48557). Its figures go through
43758, so the hook took them off the screen into the list, shown only at 44092, which this loop never calls; the death
animation does. p_s0, p_s21 and p_s24 played the room since 1.1 ("the walk into room 30") and passed: sprites were
compared only at 44092.

Fix: 62893 LD A,(62714) -> JP e_vgw: commit if dirty, the LD, on at 62896 (R -18). The verifier checks the list there as at
44092, and at every frame end fails when the sprites differ from the original's figures for 25 frames with no sprite
change. Negative control 'video games room never shown' (62893 dropped = 1.2): 414 failures on p_vg_lost; p_s21 124
frames behind.

Sweep (issue37/work/sweep_static.py: 111 of 111 plot calls decoded from the entry points, room scripts and room handlers;
loops that can pass 43758 without 44092): the room's loop is the only outer one. The rest are bounded inner loops of one
main-loop pass (room handlers 59440, 60204, 60644, 61302, 61433, 61636; 62267, 62934, 63041 inside the room), the lives
icons (ULA) and the title cycle (its demo calls 44092 at 63762; title, game-over and ending texts follow a whole clear,
no figures). Two more faults, that room only: (1) the start-up tail at 0x8110 lay in 0x8000-0x9BFF, which the explosion
noise 45035 reads 50 bytes a blast as DJNZ lengths, so R and the bombs left the original's (ROM paths check failed on
p_vg_lost; OverSpec: 1.2 ends 400 passes in another state than the plain build, 1.3 in the same): tail now 0x6000, in
zeros 0x5ECC-0x64FE that no recording touches (work/scan, 64) and no code names; (2) the room holds up to 36 figures (24
invaders, Wally 2, shot, 3 bombs, 6 explosions; recordings reach 30) and the list 32: NMAX 64 (lst is 256 bytes).

Build against 1.2 (work/nexdiff.py): bank 0 62893-62895; bank 10 six bytes (the tail address, start-up only); bank 12 one
byte (cp NMAX) and 1920-1999 (e_vgw, after the tables). Banks 2, 5, 13, 14, 47, header and screen equal.

Recordings (work/rec_vg.py; start room 21 in the snapshot): p_vg_won (Immunity, Infinite energy: all seven waves, out to
room 21; 31,489 frames), p_vg_lost (no cheat: every life, game over, the paces screen, the title; 3,232 frames).
Reel: issue37/work/reel/3949.rzx (p_vg_lost, 1,500 frames of play); not installed over OverSpec's archive reel 3949.
Stamp 2026-12-01 (selftest --verify --stamp, PASSED): 64 recordings, 221,407 frames, IDENTICAL both sets; the 62 of 1.1
unchanged (186,686 frames, 548,249 plots); 16,862 commits at 62893; most sprites 30 in the room, 9 elsewhere; sprites at
most 14 frames behind; unit 1,407 cases; 10/10 negatives; ROM paths pass (tail never read before written).
Build MD5: plain 44337797, sprites a1c61cf5, Enhanced 04dcb98c.

Pace (OverSpec 72e9179, frames for the same work, plain .nex control): room 21, 300 main-loop passes +0.66% (1.2 the
same); the room, 400 passes from one entry state (PC 62715 and R set at a breakpoint; end state equal to the plain
build's): +5.0% (plot hooks +4.0, the commit +1.0); 1.2 +5.3%. Over the 2% limit: at 24 invaders the loop has no
delay to absorb the hooks. Unblock: a window hook for the room's own plot calls (skip the dead plotter body, write its
two operand bytes, alternates and R, hlib_pace_wait for the original plot).

Test copy: ~/nxc-test/Pyjamarama 1.3 test/: .nxc 31,806 bytes MD5 b89b356803289e3cb748eb2934dbbfba (published tools,
recipe issue37/work/package13.py: rebuilt 1.2 gives 1.2's listing and outputs exactly), bare default fdf53593, Enhanced
460848d6; fix off = the game file (1ff27975), cheats only their four bytes; two TEST ONLY start-in-room-21 .nex files.

# Pyjamarama v1.1 handoff — 2026-11-05

Local package complete; ready for owner artwork review and subsequent release handling. No hardware test or card installation. Work is isolated in this folder; the other games and published builds were not changed.

## Owner artwork revision 1 — 2026-11-05

The owner edited graphics 85 and 100 (both coins: flat orange edging), 56 ink pixels; the 91 blended background pixels of
his upload were dropped in the imported copy only (`work/owner-import01/`, his PNG untouched). Only 56 pattern nibbles
changed: code, hooks, palette, header and screen identical, so the earlier timing stands. All 200 graphics passed the plot,
recycling, reset and setup cases; two recordings covering both coins passed 4,579 frames; the dot loader rebuilt both
outputs byte for byte in JNext (`jn/real-loader-owner01/`). Painting import merges only changed pixels onto the current
map, so an older sheet cannot revert newer art. Package: `out/pyjamarama_v1.1.nxc`, SHA256 cb17ba32..., Enhanced MD5
17f85305.

## Deliverables

- `out/pyjamarama_v1.1.nxc` — 30,886 bytes. SHA256 `cb17ba32fa801a334fbb6ea0f4ca74e91a003ccc5cf570f0fbda5d6f4905a9b5`.
- `out/pyjamarama_v1.1-default.nex` — MD5 `3d131076febb094be7e3613020363d3f`.
- `out/pyjamarama_v1.1-enhanced.nex` — MD5 `17f853050ea6f38a99d9937291ccd254`.
- `out/pyjamarama_editable_v1.1.zip` and folder of the same name — native-pixel PAINTING sheet, complete REFERENCE sheet, layout JSONs, original baselines and instructions.
- `out/catalog-curated01.png` — enlarged artwork catalogue; `out/pyjamarama_comparison.png` — original, previous solid build, Enhanced in native JNext captures.
- `work/painting_sheets.py` imports owner edits into a proposed map. It rejects altered silhouette, protected black detail, resized canvas, blended colours and contradictory shared-pose edits. No-op import reproduces the map; valid one-pixel edit and four rejection controls passed.

## Source and appearance

Source: archive `Pyjamarama (1984)(Mikro-Gen).z80`, MD5 `1ff279754d0730e503816199ac6976f3`, 48K. Refactor base `bd1528cfa50e598f9414ffc382c4bd0b123fbca0`; prior Pyjamarama engine `2847c0721dcdb289b1be5c15475e76293c5376ea`.

All 200 graphics are available as sprites below the HUD and in the sheet, joined into 163 complete poses/items. Enhanced has pink skin, blue pyjamas, red slippers, separately painted tool handles and blades, radio body/controls, bottle/label, food, insects and other objects. Flat colours follow original drawing details. Solid black inner detail is retained; no external outline or added silhouette pixels. Naturally single-material objects remain coherent. Scenery and HUD retain the game's original colouring; there is no new scenery painting route in this build. Enhanced is an opt-in menu set and starts OFF. The owner approved the general appearance; the two requested coin edits are included in artwork revision 1.

The enlarged catalogue and in-game comparison were visually inspected. Character and object parts read clearly without the previous outlined silhouette. The look checker reports 163 figures, 0 CUT, 0 RIM and 0 VANISH against black; that is not a guarantee against every scenery colour. Native captures confirm the palette and sprite alignment in play.

## Engine and pace

Pure screen XOR renderer at 43758, not Herbert's back-buffer engine. The family lessons reused are painting/export safeguards, sprite caching, speed restoration and R preservation. Patterns use four pages and a 128-slot cache. Hooks run at 28 MHz and restore the incoming speed; all other game code, beeper routines and counted delays remain unchanged. The original has interrupts disabled during gameplay and uses R-based randomness. There is no AY music in this release.

Player-update probe 43900; ten paired trials per scene, 180 requested updates. Start-room pokes are only in disposable measurement fixtures.

| Scene | Completed trials | Mean matched-update slowdown | Mean hook time/update |
|---|---:|---:|---:|
| Quiet room 0, no input | 10/10 | 1.6554% | 0.6151 ms |
| Busy room 3, walking | 10/10 | 1.2408% | 0.5137 ms |
| Sound room 14, walking/jumping | 9/10 | 1.6183% | 1.1005 ms |

Default and Enhanced timing is identical in every trial. Sound seed 2 diverges by one movement step at update 64 after a frame-sampled key release; its 63 matched updates are recorded but excluded from the full-trial mean. The other sound trials range from 0.8340% to 1.7795%; busy trials from 1.1492% to 1.3707%. Quiet repeats are deterministic repeats, not independent random seeds. This is a small residual slowdown, not a zero-penalty or faster-than-original claim. No limiter was inserted because the hook-only build remains slower than the original.

Beeper writes match by value and player update; intra-note timing has at most 48 master cycles (1.714 microseconds) of jitter. Audio is not claimed bit-identical. Evidence: `jn/pace-final05/`, `work/pace-final05.log`.

## Verification

- Final default and Enhanced: each 62 recordings, 186,686 frames IDENTICAL, 548,249 plots, 83,125 waits, 363 room wipes and 127 whole clears. All hook types executed. `work/full-proof05/` (124 result files).
- 192/200 graphics reached by those recordings; all 200 exercised in 1,000 plot/edge cases. Also 400 pattern-cache recycling cases, full-list, two reset and setup checks: PASS (`work/art-unit.json`, final rerun).
- 224 incoming-speed/R combinations: PASS. 11/11 deliberate negatives caught, including wrong R compensation and forced 3.5 MHz exit (`work/clock-matrix.json`, `work/negatives.json`).
- 220-frame flicker check: zero out-of-step, one-frame vanish, attribute or picture transients (`work/flicker05.log`).
- Fifteen emulated minutes each original/build: no freeze, loop or crash; final picture sheet inspected (`jn/soak05/sheet.png`, `work/soak05.log`).
- Full hidden Sinclair ROM with writable hook RAM slot verified using deliberately wrong system-ROM bytes. Shared builder canary passed with unchanged Chuckie outputs (`work/canary.log`).
- Ordinary `auto` reproducibly builds the same banks. Packaged NEX files additionally contain the clean archive loading screen; stripping that screen/header flag gives exact auto output (`work/repro-auto.log`).

Coverage includes menus, deaths, game over/restarts, natural play and injected room starts. The game has not been solved; later unvisited paths and the ending are not claimed covered. Eight unreached graphics have unit coverage only.

## Loading screen, trainers and actual loader

Loading screen: clean archive `Pyjamarama (1984)(Mikro-Gen).tap`, MD5 `ab438ccb91300179372e097cd7133e98`; checked tape block checksum, original 6912-byte screen (`files/loading.scr`, `work/loading.json`).

Archive POK contains addresses for other releases. Three trainers were retained after inspecting this source's code: Infinite Lives (48683, DEC (HL) -> NOP), Infinite Energy (33835, INC A -> NOP), Immunity (33904 and 33767 -> RET). Verified original bytes and all six trainer/set combinations. `files/Pyjamarama-verified.pok` is the exact package input; trainer semantics were code-audited, not exhaustively played. Invalid gun/bucket pokes were omitted.

Host NXC apply reconstructs both outputs byte for byte. Actual dot loader was also run in JNext from fresh private SD image copies: Default menu OFF and Enhanced menu ON, original loading screen, then gameplay. Both actual `/tmp/NEXCLASH.NEX` outputs were extracted and match the hashes above exactly. `jn/real-loader/{default,enhanced}/result.json` and screenshots are the evidence. The user's real card was not written.

Package credit: Jon Attree, with standard Dean credit retained. No publication, upload, push or network operation was performed.

## Reproduce / owner edits

Use `pilot/venv/bin/python -B`, `PYTHONDONTWRITEBYTECODE=1`, and TMPDIR within this run. Local clone is `nexclash/`. `work/build_art.py` builds both screen-bearing candidates; `work/package.py` packages them (a fresh nonce can change the NXC hash). `work/full_verify.py`, `work/clock_negative.py`, `work/pace_trials.py` and `work/real_loader.py` hold the verification recipes. Do not rerun one-off source mutation scripts.

Edit only `out/pyjamarama_editable_v1.1/PYJAMARAMA_PAINTING_SPRITES.png` at native size using exact swatches. Keep its layout JSON and originals folder. The README's import command stages the proposed colour map; review it, rebuild, compare geometry and replay, then create a new package. Do not overwrite the owner's edited PNG during regeneration.


---

# Historical 2026-11-03 build notes (superseded by v1.1 above)

# Pyjamarama (Mikro-Gen, 1984, 48K) - engine `pyjamarama` (batch game: unattended, no hardware)

## Next session
Stage: 4 (owner plays 1.3)    State: 1.3 test copy, OverSpec only; never run on a Next.
Start with: the owner's word on the video games room; then the room's pace (1.3 section above), hardware.
Read: the 1.3 section, then this file.

Techniques: `detect.gameplay-screen-readers` (recipe and results: docs/records/pyjamarama.json)

## Inputs
Snapshot: archive "Pyjamarama (1984)(Mikro-Gen).z80", md5 1ff279754d0730e503816199ac6976f3, no [t], [h], [c] or [a]. ZXDB 0003949 from pilot/eye-check-candidates.json; the filecheck lookup answered 502 this time, so not re-confirmed. 48K. No 128K release seen in the archive. One load: all rooms in the file.
It stands at the title ("press a key"), though `inspect` calls it a loader: PC at the ROM's IM 1 handler, stack into the game. Keys: any key, then ENTER at the menu. Defaults O left, P right, M jump or use. 1 and 2 pick joysticks, 3 defines keys; no menu option changes the drawing.
Recordings, no Fuse and no human: work/rec.py, random walks. Cheats change bytes in the RZX's own snapshot, never a build: 33904 + 33767 RET (immunity), 33835 NOP (energy), 45839 the first room.
| Recordings | Cheats | Reach |
|---|---|---|
| p_o1, p_o2 | none | rooms 1-3, deaths by enemies, game over, title, restart |
| p_r00-29 | immunity, energy, first room 0-29 | every room 0-29, 1,200 frames each |
| p_s0-29 | the same, other seeds | the same, 4,000 frames each; also the walk into room 30 |
Plot callers: 96 of 111 reached with a figure; 11 more ran on the ULA as items and icons. NOT reached: 60073, 60082, 60094, 60103 (graphics 115, 116, only with an item held). Graphics 136, 137, 139, 140 never drawn. The game was never solved: rooms walked at random, items picked up only by chance, rooms 31+ and the ending not reached.

## Clash
Kind A. work/census2.py at the end of each pass on 32 recordings: 24 % of plots of figures other than the player span several attribute values, so a figure's pixels change colour as it crosses scenery. The player paints a bright-yellow block over 2-3 x 4-5 cells (three LD (HL),70) wherever he stands: a yellow rectangle over walls, doors and floor. Others have no colour of their own: they take the cell's ink. Owner's eye: clash. Numbers agree.

## Rendering model
Pure XOR plotter to the screen. 43758: A graphic (16 x 16, 1 bit, at 37355 + 32A; 200 graphics), x at 43755, y at 43756, row table 36971, three byte writes per line. A second identical call rubs out. All game figures, items and icons go through it, 111 call sites. Main loop 45900 ends in the delay routine 44092 (BC = 3500), which all animation loops call. Interrupts off in play (the plotter's own DI; the title and menu run with IM 1, ROM below 0x2000). Logic reads no pixels; attributes only at 44900-44918 (saving the player's block) and 49317 (the cell under his feet, below his block): checked at every read. 57896 clears the play area on a room change, 44969 the whole screen. ROM 0x2000-0x3FFF never touched, on all recordings.

## Design (defaults, unattended)
| Site | Original | Now |
|---|---|---|
| 43758 | DI, PUSH AF, PUSH HL | JP e_plot: figure -> writes off, toggle (A, x, y) in the list; item or icon -> writes on |
| 43840, 43844, 43848 | LD (HL),A | run-time: 77 or NOP, set per plot by e_plot |
| 44092 | PUSH BC, PUSH AF, LD BC,nn | JP e_wait: the list as sprite attributes, if changed; then the same, nn read at run time |
| 57896, 44969 | start of the clears | JP e_wipe, e_clr: list emptied, sprites hidden |
| 44902, 44908, 44920 | LD (HL),70 | LD (HL),A + NOP: the block is saved as before, nothing painted |
Every register and byte of game memory stay as the original's, sites and the screen apart. Hooks in RAM page 24 at slot 1, whole game, own stack. 164 figure graphics exceed the 128 4-bit pattern slots, so patterns are uploaded when first needed from pages 26-28 (mapped at slot 3 only during the OTIR, interrupts off), round robin, never a slot on show. List 32 figures; the recordings reach 8. Tail at 0x8110, zeros, never touched.
Figures = graphics 0-75, 77, 78, 114-199. Stay on the ULA: 76, 79-113 (lives icon, items, lift arrows), and anything above line 40.
Speed: plot hook 817 T mean, 6,455 max with an upload; commit 1,097 T mean, 1,500 max, against about 147,000 T a pass with 6.6 plots: about 4 % slower by this count, not measured on hardware. At the game's own 3.5 MHz. No frame sync, as in the original: the delay is a counted loop.

## Differences from the original, by design
1. No yellow block round the player. 2. Figures keep one colour and do not cancel with scenery: over ink pixels the original inverted them, so they showed dark on bright; a sprite covers. 3. See-through: only the graphic's own pixels, as there is no mask. 4. A tile drawn over a live figure (rooms 0 and 28: 1,424 screen bytes, on cheat starts and the rare falls past the wall) cuts the figure in the original and leaves XOR garbage when it moves; the sprite stays whole and in front. The verifier computes this per byte, it is not a tolerance.

## Colours and what vanishes
Default per graphic: the ink of the cell the game most often draws it in; the player bright yellow (70). FLAGGED (run folder
png/vanish_*.png): the bright yellow bird (147-152) over the yellow cupboards of room 2 (98 % of its pixels) and room 17
(65 %); the player over the bath in room 19 (66 %) and furniture in room 14 (68 %); the insect (144-146) in room 19 (83 %).
The original inverted them to black there. Owner's call (later: the solid build, then 1.1 Enhanced).

## Results
Stamped by selftest.py --game pyjamarama --verify --stamp: SELFTEST PASSED, log in run folder work/stamp. Totals over 62 recordings, 186,686 frames, every recording IDENTICAL:
plots 548,249 (figures 546,098, ULA 2,151); figure draws 273,811, erases 272,287; waits with sprites, patterns, screen and attributes compared 83,125; wipes 363; clears 127; 35,548,737 sprite pixels; attribute reads checked 963,132; other screen writes modelled 2,906,923; most sprites 8.
Hooks that ran, on every recording: e_plot, e_wait, e_clr; e_wipe on all with a room change. 44902-20 ran 888,911 times. No hook never ran. Real patched plotter, to its RET, on every plot; real commit, wipe and clear on every event.
Unit: plot cases 1,000 (every graphic, 5 position edges, draw and rub out), full list, pattern recycling 328, clears 2, setup: PASS.
Negative controls on p_r03, all detected: figure writes on 672 failures; hook clobbers HL 12,566; x bit 8 lost 112; half slot dropped 1,694; old sprites stay 359; upload to the wrong half 3,446; list never removes 670; player paint stays 517; room change leaves sprites 462.
JNext 1.1.104 headless: plain 19c7f0ac and sprites 3b917bec reach play; jn/ shots viewed (p1, s1, s1s, s1b, s3, s3s, s4: game over back to the menu, no figures left); figures are the sprite layer's. Hardware: none.

## Defaults taken (a human would have decided)
1. Every moving figure a sprite, including static hazards and energy items drawn by the same plotter (graphics 114-199). 2. Items and icons stay on the ULA (they are static and never crossed scenery). 3. Depth: all figures over the scenery; no behind. 4. Colours as above. 5. See-through bodies, no outline. 6. Figures hidden during a room change, as the original wipes them.

## Lessons
- [card detect.pacing-structure §Recognise] 1.3: a second update loop with its own delay (the video games room, 62635 / 62893) never reached the commit at 44092, so its figures were never shown; three recordings had played it and passed, as sprites were compared only at the commit.
- [local: what the player sees, every frame] The verifier now fails when the sprites differ from the original's figures for 25 frames with no sprite change: it fails 1.2 on p_s21 without knowing the new hook.
- [local: the start-up tail in bytes a sound reads] The room's explosion noise reads 0x8000-0x9BFF as delay lengths, so the tail at 0x8110 changed R and the bombs; "never touched" held only until a recording blew something up. Tail at 0x6000.
- [local: owner-edited Pyjamarama coins] The owner requested flat orange edging on graphics 85 and 100; the accepted revision changes only 56 existing ink pixels. The supplied PNG and exact import comparison are retained under work/owner-import01.
- [local: a XOR plotter's own NOPped writes keep every register] The A and B the patched writes read differ, but both are POPped before the RET, so no emulation was needed: the plotter runs on.
- [local: tiles over live figures look like a failed check] Rooms 0 and 28 failed until the model tracked figure bits lost per byte.
- [local: 164 graphics in 128 slots] An upload-on-demand cache cost little: 6,455 T at worst, rare.
- [local: the .pok is for another release] Its Lives and Energy addresses do not fit this file's code; only those whose bytes make sense were imported.

- [local: a colour map can keep only the painting] the check byte per entry is null in the stored maps (pyjamarama_colours.json, pyjamarama_enhanced.json); the engine reads the image byte from the player's snapshot instead. Null them again after importing a repainted sheet.

## Friction

- reuse: [local: the first round's disassembly] work/all.dis and the start-room poke (45839) reached the room in the simulator and, by a memory write after the patch menu, in OverSpec.
- retries: [local: OverSpec breakpoint numbers] "remove N" takes the place in the list, not the number given at creation: a wrong N left the first breakpoint armed and a pace run stopped after one pass.
- environment: [local: a shared machine] other sessions' jobs ran beside this one; OverSpec was swapped to 72e9179 mid-round (runs after 15:34 name it).
- hand-rolled: [local: this issue] the loop sweep (recursive descent, then loops that can pass the plotter without the commit) and the OverSpec pace scenarios (frames for N passes from one entry state, R set) are in the run folder; no shared command gives either.
- scratch: [local: run folder issue37/work] rec_vg.py, sweep_static.py, nexdiff.py, package13.py, quickstart.py, pace/mkpace.py and os/*.json kept with their logs.

## Technique use
- detect.gameplay-screen-readers: helped: scan on all recordings shows no logic reads pixels.
- optimise.pattern-cache: helped: the round robin above.

## Hardware checklist
1. Loads to the title; any key, ENTER: the hall, Wally walks with O and P, jumps with M.
2. No yellow block round him; the door stays magenta when he stands at it; the ball stays yellow across the green rail.
3. Room changes: no stale sprites; items pick up with M; HUD icons fine.
4. Death: the ghost rises as sprites; game over, title, restart: no figures left over the screens.
5. Bird over the yellow cupboards in room 2: judge the vanish flagged above.
6. 1.3: the VIDEO GAMES door in room 21: invaders, Wally, shots, bombs and explosions shown; after a lost life too.

## Stage log
- 2026-12-01 1.3 (jattree/nxc#37, unattended): reproduction, cause, fix, sweep, two recordings, stamp, OverSpec test copy.
- 2026-11-03 stages 0-3 in one session (batch, unattended): about 40 min, about 45 tool calls, 0 user rounds.

## Open
- Owner artwork import follow-up: support screen-bearing NEX files directly if this private repaint workflow is promoted; current owner revision preserves the original screen by verified extraction/reinsertion.
- Hardware, CSpect: never run.
- Game never solved; the 4 unreached callers; rooms beyond 30.
- Bird vanish: owner's call.
- 1.3: the video games room runs +5.0% over the original (1.2: +5.3%); see the 1.3 section for what would fix it.

## Solid build (superseded by 1.1 Enhanced)
Never released: out/pyjamarama_sprites_solid.nex a8f02d1c, a recolour with filled insides and a black 1-pixel outline
(work/solid.py, paint/solid_colours.json); notes in the run folder.
