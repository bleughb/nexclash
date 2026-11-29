# Equinox (Mikro-Gen, 1986, 48K)

## Next session

The room 38 exhaust passes on the installed sprite renderer. Full-route publication and per-call timing fail. Equinox 1.0 is blocked at the renderer feasibility review.

Use branch `add-equinox`. Inputs are under `NEXCLASH_REFERENCE/equinox/`. The evidence is in `NextTang-evidence/2026-11-02-nexclash/pilot/runs/equinox/to-test/`. From that folder source `env.sh`. Run `"$PY" clip_hardware.py` for the 33 draw boundaries and nine fields and `bash run_route.sh` for the full-route differential. A nonzero exit from the latter reproduces the failed display comparison. The isolated clip is `room38-thrust.rzx`, MD5 `6e5ba16fcdb1fef7914a7a56cc618392`. Frame numbers are zero-based RZX indices.

The first failing original field is 106. During the draw from caller 8388, tile (208,64) contains a third shape. It differs from the entry by one pixel and the exit by seven. An independent stock-only test found 24,434 such tiles in 13,869 fields. The recording ends during a plot, so the last two sampled cuts have no subsequent exit to compare. Review that witness before changing timing. A new design needs publication during native mutations and enough original T-states to reach every publication deadline. Preserve the room 38 checks.

## Inputs and boot

| Input | MD5 | Finding |
|---|---|---|
| Equinox (1986)(Mikro-Gen).z80 | f50d0f3d9bfa743710824b0e4da1c5a4 | Original TOSEC main dump. 48K, PC 8464, SP FFFC, IM 1, DI. The loading picture is on screen and the input loop can return to the title. |
| equinox.rzx | e6317e62bd4578ad084d5869f116d553 | One embedded snapshot, one uninterrupted 69,365-frame replay. |
| equinox.z80 | 752917ec6feb88f2b4bf023bb76ac952 | Byte-identical to the embedded snapshot. The 128K loader starts at 5B8D with bank 0 at C000. |
| Equinox (1986)(Mikro-Gen).tzx | a77fcb8b27f9647b77418637a296081a | Boots to 7800 on a simulated 48K machine. Its 6,912-byte loading picture exactly matches the main dump. |
| Equinox (1986)(Mikro-Gen).tap | f6a5343f6710d20291b536161fb4522c | Six blocks. The picture is packed. The screen after its decompressor returns differs from the TZX picture at 26 bytes. |
| equinox.scr | a3b1824f9ce79d1d6bccc265d8e18655 | Staged from the TZX. The diagnostic NXC shows this screen at ENTER. |
| Equinox (1986)(Mikro-Gen).pok | 75e3b95f216321caebc952471a29648f | Five archive options. Checked against decoded bytes and captured play. |

The recording's loader has different bytes at all five archive addresses. At frame 1,000 the decoded bytes match the main dump at all five. The paired plot loop CC26 through CC64 matches in 63/63 bytes, the cell writer CEB2 through CEF4 in 67/67, and the clear 9F26 through 9F54 in 47/47. The main dump already holds decoded game code and is a direct patch target.

The plain conversion uses a 79-byte startup tail at 7200 through 724E. From the main dump a 350-frame key run wrote all 79 bytes before reading them. The playfield clear seeds the first byte and propagates it with LDIR. Normal boot and simulated NEXLOAD each reported zero differences in the toolkit boot check. The 33-byte setup restores all 256 printer-buffer bytes from the player’s existing copy at FB9A via MMU slot 4. The build checks the two copies match before conversion. Boot tracing confirmed every slot from 0 to 127 was hidden and DivMMC automap was off. Plain NEX MD5 is `861abb90fbddb638cfc91ed3b556bc7a`.

## Coverage

The full replay completed without a port desync. IFF was clear and 7FFD was 10 hex at all 69,365 frame boundaries. The recording reached the eighth canister and the completion screen. The room byte took 126 distinct values from 0 through 127 after the plot code appeared. It skipped 90 and 110. This measures room IDs, including transitions.

| Site | Full replay | Role or controlled check |
|---|---:|---|
| 7BF1 CALL 9F26 | 0 | Controlled room-selector run from 7BEA advanced room 1 to 2 and returned at 7BF4. It cleared 4,608 playfield bitmap bytes, 576 attributes and 768 map bytes. The 1,536 HUD bitmap bytes and 192 HUD attributes stayed intact. |
| BD12 CALL 9F26 | 1 | Completion clear at frame 68,690. |
| 99F4 CALL CEB2 | 6,751 | Vertical strip, first at 22,692. |
| 9A32 CALL CEB2 | 1,422 | Second column of a two-cell strip, first at 36,358. The first column at 9A2D also ran 1,422 times. |
| 997C JP CEB2 | 309 | Paired cell draw, first at 27,478. |
| 9DAA JP CEB2 | 835 | Status glyph, first at 1,140. |

All 42 direct CALL sites to the outer figure plotter CAB3 ran. There were 336,753 entries and 336,752 entries to the inner plot CC26 before recording end. CAB3 positions a new image from E710 + 32 times the graphic number and an old image via HL. CC26 XORs the two shifted images into their respective positions. The heights were 8 rows on 16,089 entries, 16 on 320,423, and 32 on 241. Every sampled source byte of both images matched the original dump throughout. This supports building the source atlas ahead of play. The independent cell plotter CEB2 ran 376,373 times. The cold 7FDB and CAAC sites use text and decimal characters.

## Feasibility

The display and collision checks need different observations. The laser reads the bitmap at 9C73 and 9D59 and branches on zero. Its own draw and erase XOR at 9D79 and 9DC6. CD48 copies all 768 ULA attributes to 7200, which the game's paint routines consult. Retain the game's logical bitmap and attributes. The owner wants all moving figures, including pickups and effects, as hardware sprites with original colours, black lines and no white outline. The release calls for the normal 128-sprite startup, trainers off, and Enhanced colours later.

A trace of fully on-screen playfield figures found 69 opaque cell writes intersecting live XOR ink. All were partial intersections. They covered 172 ink pixels in total. At frame 25,000, tile (15,20) removed three of six live thrust pixels. The next tile removed a fourth. The following thrust update XORed the old image against the freshly drawn strip.

Two candidate models were tested against actual game writes. The control ran the same nine recorded frames with only the thrust draw's six XOR reads changed to same-cost loads. Both replays consumed the same input. All register values and event arguments matched at 33 sampled tile and move boundaries. The test compared the real differential bitmap over a 32 by 32 pixel region.

| Exhaust model | Boundaries with wrong pixels | Mismatched bit observations |
|---|---:|---:|
| Show the current atlas pattern at its recorded coordinates | 11 / 33 | 40 |
| Clear covered labels with the shared OwnerPlane, erase the surviving old figure and draw the new one | 6 / 33 | 18 |

The shared plane correctly removed labels at the first tile overwrite. On the next move it missed four bits. The old-image XOR can toggle those bits again even after the tile has removed their labels. The masked store and copy operations on branch `pixel-ownership` (2c75d4e6) do not directly express that transition. The comparison used that branch's actual host implementation. No shared branch was merged. This result is specific to the tested adapter.

Both stage 1 approaches failed the same pixel check. The retained clip, `compositor_check.py`, `compositor.log`, `clip_witness.py` and `witness.log` contain the input, the two experiments and the individual byte transitions. Round 2 retained this pair as a negative control for the XOR-aware renderer.

## Round 2 renderer

The retail sprite probe uses alternate-ROM gates at six native sites. CAB3 runs the original paired draw. CEB2 runs opaque cells and text using the genuine ROM font and the live clipping branch at CEC2. The other four gates cover the two clears and both laser stores. The original ULA bitmap and attributes stay in place. A shifted source atlas and packed XOR transition tables preserve or toggle each covered pixel using ink or paper. Pen zero is transparent and pen eight is opaque black. The 16 sprite colours match the startup ULA palette, including its bright-magenta entry.

The host model matched every geometry bit over 69,365 original fields, 336,753 figure entries and 4,494 laser writes. The maximum was 52 live 16 by 16 tiles and 15 in one band. Room 38 used five thrust draws and 175 genuine cell calls. Both the DMA upload and the CPU fallback were exact at the native clock at 33 boundaries and nine fields. The installed probe returned the original 6,912 screen bytes at each of the 180 exits. A separate 48K contention run found unequal elapsed time on all 180 calls.

The installed renderer accumulates the display tile after the native routine returns. It stages alternate pattern halves and revisits unsafe slots at later hooks. That preserves completed geometry, but leaves the previous pattern visible during a native draw. The first failing field occurs with zero slots awaiting a raster retry. Adding a wait at return cannot display a partial result that was already visible to the original. The evidence folder contains `frame-106.png`, `native-endpoints.log` and the integrated measurements in `REPORT.md`.

## Timing

The original runs without an interrupt-driven presentation interval. Its sound routines write port FE. Accelerating or delaying the game globally would also change their timing. Three actual CC26 entries were rerun in 48K contention mode across 8,736 entry phases apiece, spaced eight T-states apart. These costs cover the inner draw from entry through RET.

| Original drawn rows | Uncontended T | Minimum / median / maximum contended T |
|---:|---:|---:|
| 8 | 2,900 | 2,900 / 2,942 / 2,967 |
| 16 | 5,386 | 5,386 / 5,470 / 5,502 |
| 32 | 10,339 | 10,339 / 10,503.5 / 10,567 |

The 28 MHz probe uses the target-time limiter with 201 native path and shift groups and 39 raster bins. Each table value comes from a contended 48K execution at a representative position and phase. It restores the caller's clock. Against 600 matched, moving game updates, the unpaced packed-pixel variant took 7.25% longer than stock. The shifted atlas plus phase-priced limiter took 13.46% longer. The original took 15.33 s, the latter probe 17.39 s. Its quiet and busy thirds were 14.99% and 10.23% slow. The worst toolkit window was 31.49% slow at updates 541 through 560. Neither run took an interrupt. See the evidence report for the exact call costs and the separate display checks.

## Trainers

| Option | Original and replacement | Result on an actual update, off / on |
|---|---|---|
| Infinite lives | Archive A3BD B7 to 34. Selected implementation uses the game's own NOP for A3BB and changes its reset value at 7811 from 35 to 00. | From 3 lives, 2 / 3 after a death. |
| Enemy contact immunity | 7891 CD to 3A bypasses the contact routine. | Contact counter 2 / 0 from 0. Fuel and time hazards have their own options. |
| Infinite time | 84CC C0 to C9. | Timer 11,999 / 12,000 from 12,000. |
| Infinite fuel | C668 C0 to C9. | From gauge 27 and divider 1, the ordinary update reached 26 and 35. Both stayed at 27 and 1 with the option on. |
| Infinite laser | C639 C0 to C9. | Charge 26 / 27 from 27. |
| Hold fire | 9C0B C0 to 00 bypasses the release latch. | With fire held, 1 / 2 active shots from 1. Found in game code and absent from the supplied archive. Prior publication is unknown. |

The raw archive lives byte increments the counter after the loss. With the built-in lives cheat active, it produced 1 to 2 and 3 to 4. The two-byte replacement held at 1 and 3 in both modes and survived reset. All five archive effects were retained. The raw lives byte was dropped. The candidate file is `Equinox checked trainers.pok` in the evidence folder.

For each lives implementation, all 64 option combinations passed six paired effect checks (384 checks) and 500 fresh-input play intervals each (32,000 intervals). Each run moved the droid through 159 to 334 distinct positions and reached the laser allocation path. These runs used original game logic with the selected POKEs and a fixed joystick schedule.

## Packaging and hardware

The 5,318-byte trainer diagnostic in `tmp/menu-test/` targets the original main dump. Default reconstruction equals the plain loading NEX (MD5 `7fb9775897676367d396e589a7b95272`). Only startup bank 10 is supplied by the diagnostic's default patch. All 64 trainer selections reproduced their expected NEX byte for byte. Original mode returned the exact input snapshot. OverSpec's NXC menu showed six trainers off, displayed the TZX picture while patching, and reached live play. A second launch selected all six options from the menu and reached play. Captures are `diagnostic-menu.png`, `diagnostic-load.png`, `diagnostic-play.png`, `diagnostic-all.png` and `diagnostic-all-play.png`.

The private round 2 NXC is a test of patch reconstruction and menu startup. The owner's test folder contains the original trainer diagnostic. A release needs exact full-route sprite output, contended hook timing and a passing integrated pace run. The full release verification, stamp and physical board checks remain open. On the board check exhaust and laser overlap, moving strips, clears, input response and beeper cadence.

## Lessons

- [local: original plot cut] Observed a 16 by 16 tile during a native draw that matched neither endpoint. The stock-only first witness is frame 106, tile (208,64).
- [local: room 38 parity] Demonstrated the partial overwrite and next erase across all 33 boundaries, including five opaque-paper observations.

- [local: room 38 thrust] A tile can clear only part of an exhaust image. The next erase XORs its full old pattern into that tile.
- [local: hidden lives switch] The game can remove its own lives decrement. Reuse its switch to avoid increasing lives on death.
- [local: original tape picture] The TZX picture matches the main snapshot. The TAP decompressor produces a 26-byte variation.

## Technique use

- patch.xor-overlay-keep-ula: used for the paired figures and separate laser stores.
- detect.routine-removal: used a same-duration control on the six thrust XOR reads.
- patch.pace-limiter: used for the six installed gates. The measured target approximation misses the original costs.

## Friction

- reuse: [local: room 38] The nine-frame clip permits both display hypotheses to be checked against the same original pixel writes.
- retries: [local: loading art] Comparing the TAP and TZX identified which picture matches the original snapshot.
- environment: [none: analysis and emulator inputs were available locally]
- hand-rolled: [local: coupled draw] The paired experiment isolated the exhaust while retaining register and input equivalence at each observation.
- scratch: [local: owner evidence] The address-specific tests and logs stay in the evidence folder for review.

## Stage log

- 2026-11-28, intake and stage 1 feasibility. One session, approximately 23 minutes, zero design questions. Review remains open.

- 2026-11-28, round 2. Room 38 proven. Full-route display and pace failed. Renderer design remains in feasibility review.
