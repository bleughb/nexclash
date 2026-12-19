# Nodes of Yesod v1.5 — final owner artwork pass

Owner release status (2026-11-05): **shipped, same as Pyjamarama**, as reported by the owner. The intermittent death-only sprite breakup remains an unresolved follow-up; it does not hold this release. Existing packages and artwork are unchanged.

Imported all 456 edited pixels across 12 mole/enemy-spaceman graphics from the owner's latest sheet. Every edit uses an exact palette colour and stays inside the existing silhouette. The red enemy visors, white suit/boot cleanup, yellow equipment and revised mole details are included exactly as painted. The separate HUD portrait is unchanged. Patch and colours: Jon Attree. NexClash: Dean Woodyatt. The local build and loader evidence below remains unchanged; hardware is unverified.

## 1.8: Painted scenery read from the picture pack (branch nxb-nodes-of-yesod, 2026-12-16)
Menu as 1.7's (1-7 cheats, 8 clash fix, 9 Enhanced, 0 the planes' line, ENTER plays); line 0 is renamed Backdrops ->
Painted scenery, off by default, its help as 1.7's. The sky and the cavern walls left the .nxc for the two entries of
the .nxb beside it (codec nxc.nodes-of-yesod-backdrop-zx0@1: 16 colours, six pages, ZX0 streams; 3,446 bytes), read
once by s_pack at the start of setup through the shared reader in bank 24: about 125 ms (6.3 frames), never in play.
Unless both entries pass, backdrop_enabled is 0 and the game plays as the default build (black backgrounds). Every
build differs from 1.7's in bank 10 (setup) alone, less banks 18-23, plus bank 24. Software checks (no Next yet):
`auto`, 143 min: 48 recordings, 243,719 frames IDENTICAL in six looks (default, Enhanced, Painted scenery, both, the
last two with no pack); with the pack Layer 2 at all 148,683 player updates (sky 6,319, cavern walls 142,364), never
without, hidden at all 667 redraws; unit PASS; negatives 26/26 + 3 Layer 2 + 6 pack read; 44 start-up read checks on
a simulated card; ROM paths pass; pace IDENTICAL. OverSpec under NextZXOS: pack, both, missing, damaged, another
game's pack, off and the release with nxc main's loader all play. Round trip: 11 assets back unchanged, .nxc, .nxb and
.nfo rebuilt byte for byte, an edit reaches the build; nxcr_check_release (nxc main and PR #78): no warning, 0 pending.
Release candidate and test build: test/Nodes of Yesod 1.8 nxb; not stamped. The rest:
evidence/2026-12-16-nxb-nodes-of-yesod/README.md.

## Art and builds in this repo (2026-11-06)
- The Backdrops option's sky and cavern planes and the Enhanced HUD portrait are original art by Jon Attree / NextTang:
  assets/nodes_of_yesod/ (indexed planes, RGB333 palettes, the PNGs they were encoded from, the HUD tile map). From 1.8
  the planes are the .nxb's two entries (`auto` writes it beside the builds), not banks of the .nex.
- `auto` builds all four .nxc variants: sprites (default), enhanced (the painted map + palette + HUD), backdrops and
  enhanced_backdrops. Each is byte for byte the published .nxc 1.5 --bare apart from the NEX loading-screen block
  (header flag bit 1 + the tape's 6,912-byte picture) that the packager adds. 1.8's (below) are not 1.7's: no planes,
  the pack's reader in bank 24.
- 1.6: with nodes_of_yesod_loading.scr beside the snapshot (the 128K .tap's screen, MD5 3afc5168, game data, local only)
  auto also writes the four sets' _loading.nex = the published .nxc 1.6 --bare: default 71a5351b, Enhanced 59d95f3a,
  Backdrops 6a2597ef, Enhanced + Backdrops b9928a6e. Art banks (patterns, palettes, HUD, backdrops) as 1.5.
- recolour() now also sets the HUD flag (on with a map), so the selftest recolour guard holds for the Enhanced build.
- The Enhanced map keeps only the painting: its check values are null (the image bytes come from the player's
  snapshot); a repainted sheet's import writes them back, so null them before committing.

## Death-animation follow-up (2026-11-05)

Owner reports intermittent player breakup into scattered/scrambled sprite pieces during death, worse than the comparison captures, clearing on respawn. **Unresolved; no fix or new release claimed.** The v1.5 NEX/NXC and owner artwork remain unchanged.

Captured eight native deaths: two ordinary seeded runs and six reached deaths from nine room-start test fixtures. Inspected 1,898 native frame snapshots, including 1,226 with the death flag set. Pattern/grid checks found no persistent corruption after a hook completed. A few snapshots catch an upload or tile-position change in progress; these are intermediate states, not proof of the owner's visible fault. The two ordinary runs also pass the read-only flicker checker. Sampled death strips show the collapse animation, not the severe breakup reported. Headless results do not establish what the owner saw in the GUI.

The unchanged original was run from a real RZX death checkpoint. `out/NODES_DEATH_ORIGINAL_COMPARISON.png` compares matching player graphic IDs in different scenes; it is an illustrative pose comparison, not a synchronized whole-scene differential proof. The owner explicitly said the fault is worse than this picture.

Evidence: `jn/death-frames01/`, `jn/death-frames02/`, `jn/death-rooms03/`, `work/death01/`, `work/death02/`. Reproduction/audit scripts: `work/death_scan.py`, `death_pattern_audit.py`, `death_rooms.py`, `death_rooms_audit.py`. `work/death_capture.py` starts the unchanged v1.5 review build with native input recording and automatic PNG/JNS captures for its first six deaths and 64 recovery frames. Alt+8 marks an observed fault. Close JNext normally to flush `owner-input.jds`; the latest session path is in `jn/latest-owner-review.json`. Next action: inspect an owner-marked occurrence, reproduce it, then change only the confirmed cause and rerun the applicable proof.

## Files

- `out/nodes_of_yesod_v1.5.nxc`: 51,497 bytes, SHA256 `52efb19bda8dd25cca48226dd01293ce08cd2c7dfc1c986cb58efeb329d6f523`.
- `out/nodes_of_yesod_v1.5-enhanced-backdrops.nex`: review build, MD5 `3bd11552098628d7f7c9fe7902b854ff`.
- Default `f3f35d4c6e810004022b2c22b55ce56d`; Enhanced `84e1f3c5cb73cc27f8bcefc08b66ae90`; Backdrops only `fbc02effd60ac153995e10f79ec6dc2d`. Corresponding NEX files and `nodes_of_yesod_v1.5-menu.nex` are under `out/`.
- `out/NODES_OWNER03_CHANGED_FRAMES.png`: enlarged previous/current view of all 12 changed frames. `out/NODES_OWNER03_ART_REVIEW.png`: full-sheet comparison.
- `out/nodes_editable_owner03/` and ZIP: current native-size painting sheets, originals and layout files. The user's edited `out/nodes_editable_owner02/NODES_PAINTING_SPRITES.png` remains untouched, SHA256 `9e85753e721236196b238e92fe1cb050de6aff4ce48d999ff2ee9ec6c4dc103b`.
- v1.4 and earlier packages remain intact. `HANDOFF-V1.4.md` records the unchanged engine, HUD and backdrop implementation and its full proof.

Enhanced and Backdrops remain independent and OFF by default. The menu has seven archive trainers OFF and clash fix ON; keys 8/9/0 control clash fix, Enhanced and Backdrops. ENTER plays. In game: 1 keyboard, Z/X move, Q jump, A mole.

## What changed and current checks

Only Enhanced sprite pattern banks changed. Recolouring v1.4 produces the rebuilt v1.5 byte for byte; restoring the previous map reproduces v1.4 exactly. Headers, executable bytes, palettes, graphic tables, HUD, loading screen and both backdrops are unchanged. Default and Backdrops-only NEX files are byte-identical to v1.4. Every sprite transparency mask is unchanged.

All **33,679 opaque sheet pixels** were independently compared with the actual NEX pattern banks. The freshly exported sheet matches the edited source pixels exactly and imports back with zero changes. No edits were rejected or approximated in this round: 455 original-ink pixels and one interior-fill pixel changed.

Current differential replay: **w1.rzx and r22.rzx, 6,194 frames**, no failure counters. These cover seven of the twelve changed graphic IDs. The remaining five poses (D3AF, D3F5, D43B, D45E, D481) were absent from the available recording coverage and are checked by the current all-graphic unit matrix: **136 graphics, 2,992 positions, seven interrupted uploads, the unknown-graphic case and all 16 object indices**. This explicitly separates recorded coverage from injected cases.

Current JNext quiet regression against v1.4: **301 player-update records match exactly**, including state, master cycles, hook time and IRQ counters. All **2,037 AY writes match including their cycles**. There is no measured timing or music change in this regression. The three-trial comparison to the unchanged original remains v1.4 baseline evidence; no new whole-game speed claim is made.

All four host and **actual dot-loader combinations rebuild byte for byte** with the original 6,912-byte loading screen. Seven imported trainers pass 28 combination checks. Native loader runs use private card-image copies, not a physical card. Current loader SHA256: `d7ea19ec1fd65a6a73b16fd896014a922794489a95b515f1eb24074196c8db61`; older loaders can omit the tenth menu option.

## Pace, v1.6 (pace audit of 2026-11-08; published .nxc 1.6, jattree/nxc 238e98a)
Audit (pilot runs/pace-audit-20261108/REPORT-2.md): 1.5 whole -2.54 to -1.65%, busy -3.84 to -2.72%, stretches of 20 updates -13.1 to +13.9%, too fast and too slow, against the rule (Jon, 2026-11-07: within 2% where the original runs steadily, faster fine where it lags, never slower). Cause: one floor on the time of a player update (332 lines), which knew nothing of what the update had displaced.
- The floor is gone. Each displaced job is a window: the copy (36680 to 36843), whose LDIR no longer runs, and the attribute walk (36851 to 36902), which runs at 28 MHz. win_open at the start; at the end win_wait waits at the caller's clock until the original's time for that size has passed, interrupts left out (ISRLINES 43, the handler's mean), and carries what is over or under in V_PD (1/16 line).
- Targets, fitted on the plain build in JNext: copy 21 T r c + 140 T r (r rows, c columns; the fits by seed run 19.9 to 23.0 r c, 132 to 139 r: screen contention); walk 155 T D E + 39 T D + 45 T. e_player takes A_PLAYER, 130/16 lines, off V_PD for the hooks' own 3.5 MHz parts (tuned).
- hlib_pace does not fit: LEAN needs 420 bytes and the alt ROM's low 8K holes hold about 300 after pace_player goes; the game's ROM reads pin the rest. hlib_speed stays as it was. pace_now's frame count and line wrap are not in step (the IRQ's phase differs by part of a frame), so windows, all under a frame, use the line wrap alone and the serial only to say an interrupt came.
- Picture: pattern and table banks byte for byte as 1.5, default, Enhanced and Backdrops; only hook bytes differ (bank 12 + the JP targets in bank 2, bank 10's call of them). Jon's painting is untouched.
- R: compared at every hook, as before (the windows sit inside the ny_r span).
- Verifier: the state grows to 0xB422; a copy or the walk's last row must have taken its target less the carry; two new negatives, on the real recording: the copy's wait gone, its target too short.
- Lockstep trap for the next audit: the state list without object records missed that the spawner at 0x5FBD reads the interrupt's seconds byte 0x5B17 before R, so an object started at different updates and R's fixture sequence moved with it (object 14 parted at updates 130 to 634, in 1.5 too). A fixture now holds that read to the update count, and the 16 object records are in the state list: 208 addresses (pilot runs/nodes_of_yesod/pacefix-20261108/nodes3).
- Verifier, second pass: the replay's line clock counts T at whatever speed ran, so a wait at 28 MHz looked 8 times longer and the "never waits" negative passed unseen. The clock can now count T at the CPU's speed (NextState.scaled, _run_scaled): the pace negatives replay on it, and auto replays the first recording on it once more (Pace line). On b1, 2,000 frames: IDENTICAL; both pace negatives detected.
- selftest --verify reports FAILED on Negative 22 of 26 detected (item paint, game over, teleport, clip window). Those four are missed the same way by the 1.5 engine (c086e2b) on the same recording and frames: the record says it, "the generic auto negative runner assumes every control reaches its target in the first recording", and no stamp was claimed for 1.5. Not a change by this work.
- 2026-12-13, the two still missed (24 of 26 by then) are now reached; verifier only, the builds' bytes unchanged. Game over: no recording reaches it in 2,000 frames (first at frame 22,132 of n1, 17,435 of n2), so negative_any replays a LATE_TARGETS control to the first recording's event frame + 50 when the 2,000-frame pass misses it. Clip window: the surface clip (line 143) differs from the initial 167, but the screen compare sees a stale bottom only when a figure crosses line 143; each blit now checks the sprite clip window's bottom against the game's (BOTTOM 88 -> 167, 112 -> 143). b1, 2,000 frames: 1,680 surface + 16 cavern checks, clean; the control fails all 1,680.
- Limits: surface rooms only by script, no cavern; JNext's timing; contention figures are JNext's. Results, before / after: NOTES.md there.

## Unchanged engine evidence and limits

The v1.4 engine proof is inherited, not claimed as newly rerun: 48 valid RZX files / 243,719 frames, 59 paired surface/cavern fixtures, exact HUD/bank-7 checks, 240 speed/R cases, 60 IRQ injections and 28 negative-control types. No executable, palette, HUD or backdrop change was made in this colour round.

Source snapshot MD5: `4dd5e967592f0eabd20f113cb64f740e`. Known original left-edge clipping and room-79 collision-loop limitations remain. The original first-eight-pixel clipping comparison exception remains explicit; malformed injected t1 stays excluded. Ending and hardware are untested. No fresh long soak is claimed; see v1.2/v1.4 handoffs for the earlier soak warning and its limits.

## Reproduction and scope

Stage the untouched owner02 kit in `work/owner-import03/input/`; `work/painting_sheets.py import` stages the exact map. The previous map and palette are in `work/owner-import03/before/`. Import the staged map intentionally to the live work/profile files, then use `owner03_build.py`, `owner03_sheet.py`, `owner03_verify.py`, `owner03_binary_art.py` and `native_owner03.py`. `owner03_package.py`, `owner03_real_loader.py`, `owner03_finalize.py` and `owner03_owner_launch.py` complete packaging and review. All scripts are in `work/`; evidence is in `work/owner-import03/` and `jn/owner-import03/`, `jn/owner03-real-loader/`. The pilot venv and `PYTHONDONTWRITEBYTECODE=1` are required. Use a fresh output directory for a future import; existing paintings are protected from overwrite.

All writes stay in this Nodes run and its private clone. Other games, shared engines/format, real cards and the main NextTang repository are untouched. No network, push or publication. Baseline clone `8403e891fcd9e96fc6814c511dae46bc11ad4575`, refactor `bd1528cf`; changes remain local and uncommitted.

Techniques: detect.gameplay-screen-readers

## Open
- 1.8: not yet played on a Next or by the owner. nxc main's loader (18018c5) gives the game no path and shows the line
  `[ ON]` without the pack, so the release candidate shows black backgrounds until the new loader is out.
- The two window lessons below, for card patch.pace-limiter when it has room under its 600-word budget.
- Seed 3 of the pace runs parts at update 1197 on object 10; not traced. Stretch +3.7 at u601 of seed 4; not traced.

## Lessons

- [kb lesson.frame-edge-snapshot-mid-upload: frame-edge snapshots can catch a correct hook halfway through an upload] Diagnose persistence and inspect rendered frames before calling a temporary pattern/grid mismatch visible corruption; death-specific owner reproduction remains open.

- [local: a colour-only revision can inherit engine proof when its binary scope is demonstrated] Forward/reverse recolouring and unchanged non-pattern banks establish the boundary; current sheet, all-graphic and targeted replay checks validate the new pixels.
- [local: some edited animation poses are absent from available recordings] Report the five unit-only poses explicitly instead of presenting all twelve as recorded coverage.

- [local: an Enhanced set that also switches a HUD needs recolour to switch it too] the guard found the one byte (hud_enabled) recolour left as built.

- [deferred Open: reconsider when card patch.pace-limiter has room under its 600-word budget] [kb lesson.pace-windows-by-displaced-work] (v1.6, 2026-11-08) A single floor per update cannot hold a game whose displaced work varies by figure: it reads slow where the original is light and fast where it is busy, and its whole-run figure hides both. Windows on what was displaced, sized from the plain build, held nearly every stretch within 2%.
- [deferred Open: reconsider when card patch.pace-limiter has room under its 600-word budget] [kb lesson.pace-window-wrap-line-only] A window that reads line + frame serial needs the two in step at the wrap; a window under a frame needs only the wrap. The mismatch here read as 164 lines of false time per interrupt and drove the account to its floor.
- [kb lesson.pace-fixture-and-control: pace audit state lists] Before trusting lockstep on a figure-heavy game, put the objects' own bytes in the state list and read every source of chance: a time-dependent read in front of a fixed random sequence moves the sequence. The audit's list, picked from addresses that agreed, could not see it.
- [local: R span entry count] Code added to e_blit before ny_r_begin moves the count original_m1 subtracts (59 -> 84): the replay's R compare caught it at every copy, and JNext's lockstep with R fixed per site could not.
- [kb lesson.original-time-by-running-it: fit by size] Screen contention moves a copy's cost 5% by scene; a fit by rows and columns is unbiased over a stretch, and the carry takes up the rest.
- [local: a page mapped at two slots is one page] 1.8's start-up read test machine (a copy per slot) lost the cavern
  entry when a stale slot-5 copy of page 50 overwrote the reader's write through slot 6; SetupMachine.sync merges
  every aliased slot's changes (observed). Its unlisted pages start as a junk pattern, not zeros: a plane never
  written must not look like one left untouched (observed).
- [local: a negative control must be run to the frame where its target happens] A control whose event first comes late in a long recording (game over at frame 22,132) looks undetectable under a fixed 2,000-frame budget; and a state the screen compare cannot see (a clip bottom with no figure below it) needs a direct check of that state, not a longer replay.

## Lesson use
- [none: no lesson was read for this verifier fix; the cause came from the run's own report]
- [none: 1.8 followed 3D Stock Car 1.2 (docs/formats/NXB.md, asm/lib/nxb_reader.asm), not a lesson]

## Friction

- reuse: [local: existing exact-palette importer accepted this complete pass] No importer or engine change was needed.
- retries: [local: complete changed-pose coverage was unavailable in recordings] Selected the shortest recordings covering every available changed pose and retained all-graphic injected checks for the rest.
- environment: [local: native JNext quiet comparison is deterministic for this pair] Player and AY event cycles match exactly.
- hand-rolled: [local: direct NEX/sheet checks guard the import boundary] Reused the independent pixel-address checker and transparency-mask comparison.
- scratch: [local: reproduction scripts belong with this owner revision] Kept owner03 scripts, staged source and evidence inside the owned run.
- hand-rolled: [local: 1.8's start-up read test machine] SetupMachine (slots 4-7, the stub's pages) is the game's own,
  on nexclash/nxbreader.py's card model; the release scripts stay in evidence/2026-12-16-nxb-nodes-of-yesod.

## Technique use

- verify.frame-layer-capture: helped: captured the native frames between completed hook checks.
- patch.display-atomic-switch: helped: isolated in-progress uploads and position changes from persistent corruption; no engine change was justified by the captured cases.
- detect.drawing-parameters: helped: checked runtime death-piece width and height against their graphic headers.

- detect.gameplay-screen-readers: helped preserve the existing screen/random-read contract by restricting this revision to sprite patterns; the code and palette remain byte-identical.

## Stage log and next review

2026-11-05: imported final owner sprite pass, checked exact pixels and binary scope, ran targeted proof/unit/native regression and four-way loader rebuild, packaged v1.5 and exported owner03 sheets. Owner now lists Nodes as shipped alongside Pyjamarama. Death-only breakup is a follow-up; no fix is claimed. Hardware remains unverified.

2026-12-16: 1.8 (branch nxb-nodes-of-yesod): the painted planes moved to the .nxb, read at start-up; the line renamed Painted scenery; the full verify, the OverSpec cases and the recipe round trip; release candidate and test build in test/Nodes of Yesod 1.8 nxb. Not stamped; hardware untested.
