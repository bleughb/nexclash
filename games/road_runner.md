# Road Runner and Wile E. Coyote

## Next session

The 128K build uses the original Hi-Tec full-game tape and the start of `roadrunner.rzx`. Test on a physical Next from the NXC menu. Try a scenery boundary, an overlap, a capture, the end-of-scene film and a restart. Compare music and movement with the untrained 128K original. A native 48K edition requires its own tape start, build and recording. The 48K loader skips the bank 3 music block and sets the sound flag differently.

Branch `add-road-runner`. Reference files are under `road_runner/`. The private test evidence is under `pilot/runs/road_runner/to-test/`. Build with `nexclash.py auto rzx-start-128.z80 --tape FULL.tzx --no-record`. The engine verifies the tape checksum. Its package contains four independently selectable trainers and reads the loading screen at offset 430.

Techniques: `detect.buffer-layout-producer`, `detect.pacing-structure`, `patch.display-atomic-switch`, `patch.preserve-r`, `patch.restore-speed`.

## Version 1.1 test

The patch menu opens with Colour clash fix on and Enhanced colours off. Press 6 to select the painted set. The default NEX is the published 1.0 image, MD5 `41946de3d125e1ebc1f817383a1a1565`. The Enhanced NEX is `f95a28a825ccabc9ce5894781f7c1065`. The full [48-128K] tape still supplies the game and loading picture.

The layout keys each pose by mask address, byte width and height. The colour reader validates the source words and geometry against the layout. Its wide swatch indices resolve to eight 4bpp palettes. Pen zero is transparent and pen one is opaque black. Each tile stores one nibble per opaque paper pixel in tape decode order. At startup the original mask and ink determine where the decoder consumes those nibbles. The 137 poses expand into 62,208 bytes. The same lookup supplies the palette for normal, mirrored and film draws. A miss in the fast directory retries the full pose list for the live decoder. An unlisted geometry uses black ink and white paper.

Only private banks 12 and 13 change between the two NEX files. Those banks hold the hook overlay, directory, palettes and packed paper colours. The player can repaint paper with the toolkit command below. Run it from the checkout with the painting layout beside the PNG.

```
python nexclash.py recolour rzx-start-128_sprites.nex Road_Runner_PAINTING_SPRITES_painted.png --game road_runner
```

The menu-rebuilt Enhanced atlas matched every sheet pixel and all tile padding. The full eight-scene replay passed at 10,644 presentations, with 16,519,478 opaque pixels and a longest commit of 49 video lines. All 48 menu outputs rebuilt. OverSpec also booted all 32 sprite-menu combinations. Both modes shared with 1.0, with all 16 trainer combinations each, matched the published patch byte for byte. In JNext, Enhanced matched the original game state over 120 updates and measured -0.05% elapsed time. A 160-frame gameplay sample had no single-frame disappearance or separation between sprites and scenery. The 15-minute soak reached play and found no freeze, loop or crash. OverSpec captures from the menu include both facings, trucks, Acme equipment and the end-of-scene film. The owner's physical Next check applies to version 1.0.

## Stage 0. Identify the release

| Player file | MD5 | Observation |
|---|---|---|
| Staged unsuffixed .z80 | `d20bb6338a7d18fef2f557e4176cdd0b` | 32,844 bytes, 48K, PC F064. CCDB compares the next scene with 2. The ending at C76E names the demo. |
| Unsuffixed .tzx | `fb929444dfbf773b6b253102f636f505` | Contains the same demo. Thirteen of 38,824 loaded bytes at 5B00..F2A7 differ from the running demo snapshot. |
| [48-128K].tzx | `06239d172b509dce5c78598a7c63ccd6` | 49,953 bytes. D703 compares the next scene with 8. Loads 45,736 bytes at 4000, then 3,774 bytes for bank 3 on a 128K machine. |
| roadrunner.rzx | `1bf2616b97949464c54be40a989b929c` | Replays 37,413 frames, all eight scenes. The embedded 128K start is staged as `rzx-start-128.z80`, MD5 `bda2300cc779e088be051c2f51f63500`. |
| Same-name .z80 in the owner's 2011 Spectrum collection | `ace3ce66a09afc721cde841ef9debfdf` | 39,836 bytes, 48K, PC 029B in ROM. All 38,824 loaded bytes above the screen match the full tape. The 128K sound bank is absent. This is a separate snapshot candidate. |

The original 128K survey covered 15,001 frames and 5,187 accepted interrupts. Replacing its start with the staged demo left one port reading unused at frame 173. Retiming the recorded keys on the demo initially missed gameplay. Handling the keyboard-release prompt reached 1,312 updates in scene 1 and nine normal life losses. A separate 15,000-frame native run supplied 1,501 frames for the demo survey. It counted 293 accepted interrupts, reached the top plot callers in executed code and passed simulated plain boot. The converter warned that its tail had no proven-safe location.

Holding H, E, L and P at the demo title set the game's own flag at 5B36. From the unmodified demo snapshot, the assisted native run completed three two-scene games in 37,413 frames. Its first ending is visible at frame 9,610 in `demo-ending.png`. The full recording's ending is visible at frame 36,594 in `full-ending.png`. In the full recording the main loop ran in 10,336 frames across scene indices 0 through 7. In the assisted demo it ran in 7,775 frames across indices 0 and 1.

## Packaging

Turning the named .z80 into the supplied plain 128K NEX would replace 27,866 bytes in their three common banks. The 1,413 changed runs need a 34,933-byte site table. The loader limit is 24,576 bytes. This also leaves the 128K music to supply. The demo tape against the 128K start leaves 12,513 residual bytes, above the 8,192-byte tape limit. An undifferentiated patch would carry game content.

The player supplies 43,739 bytes in 20 tape-copy runs. The remaining 1,944 bytes in 113 runs reproduce the recording's start. Bank 5 contributes 1,519 bytes of screen, flag and stack state. Bank 7 contributes 206 bytes of residual RAM. Bank 0 contributes 219 bytes of modified operands and high RAM, including the gameplay backbuffer. Fourteen original instruction bytes between modified operands at EA2A and EA39 come from the main tape block. All eight reconstructed banks match. Startup expands the 117 pose descriptions into 55,680 bytes of private sprite patterns from the player's own game.

The tape's 6,912-byte loading screen begins at offset 430. Its MD5 is `6550bfb1c1ff3974f350224c04abd375`. The demo has the same screen at offset 347.

## Stage 1. Feasibility

The 128K update calls DF80 to rebuild scenery, dispatches masked figures through E53B, waits at E37B (EI / HALT / DI), then copies the playfield at E3D2. The copy uses SP first for source POPs and then for display PUSHes. In two 22-frame clips starting at frames 1,875 and 7,500, 14 complete updates each wrote 3,584 distinct display bytes. The source predicted 50,176 of 50,176 bytes. Swapping each source pair caused 30,610 mismatches. A separate scene-ending routine writes figures directly to display memory at E1C4 and E1D1. Both sites ran in 124 frames of the original recording. The main blit alone would miss them.

## Design

The original authors drew each figure as a mask and ink pair. The hardware sprite preserves the mask holes, the ink strokes and the opaque paper. One sample from the figure's centre supplies its original ink and paper for the whole figure. In this recording the four centre attributes were 38, 68, 70 and 78 hex. All four have black ink. Mirrored figures retain the game's byte wrap on both axes. Pattern data uses the inactive half of sprite memory until the display is ready.

DF80 rebuilds the scenery. D629 saves that scenery before actors enter the logical backbuffer. Under DI, E3D2 performs the original copy into a private bitmap. The visible ULA receives 28 clean bytes on each of 128 rows once the beam clears row 135. The new sprite attributes are installed in that same interval. At the three exits to the sound and fade code, the previous composite is restored for game reads. The film uses a separate 80 by 80 panel and has both tile and picture backdrops. The last iteration exits through E19E and needs its own presentation.

A paired replay with only the original actor stores disabled found 14,265 residual scenery bytes in 871 updates. Every one was in the blacked-out right border. The model reconstructed all 37,015,552 gameplay bytes and 1,916,928 end-scene bytes on the original recording. An initial flat clipping model missed 1,432 visible pixels on 18 updates. The 8-bit wrap fixed them. Collision code uses object bounds.

Each upload uses 128 bytes of packed pixels. OTIR writes to the existing sprite port. The original blit changes source and destination stacks, and the visible copy has one source and destination per row. CPU copies fit the measured beam interval and work on cores without a blitter. DMA and DDMA transfer timings were not benchmarked.

## Trainer checks

The archive contains three labels and five writes. All five raw addresses belong to the full edition. Their current bytes in archive order are 03, 3D, 3D, C2, C8 in the full start and 40, 73, 2C, 73, ED in the demo. Every relocated demo site below was checked against the original instruction. The package exposes four switches, all off by default.

| Candidate | Full / demo sites (hex) | Result |
|---|---|---|
| Start with 254 lives | D437 / CA0F | Changes initial lives from 3 to 254. A normal death leaves 253. |
| Infinite lives | D746, D78A / CD1E, CD62 | Keep the first OR A. Drop the archive's second NOP. The preceding sound routine leaves Z set, and NOP sends a player with remaining lives to game over on capture. OR A at the second site fixes the flags. |
| Survive empty energy | D737, DEE1 / CD0F, D4B9 | The archive's “Infinite energy” lets energy reach zero, bypasses the death branch and keeps the scene clock running. Retain the effect under an accurate label. |
| Start with full energy | D43C / CA14 | New candidate from the starting-energy instruction and the game's 47-point cap. Starts at 47 instead of 8. Damage still drains the meter. It is absent from the supplied archive. Publication history is unproven. |

All 16 combinations of the four candidates passed from each title with scripted input. The demo ran 4,000 frames per combination and the full edition ran 6,500, for 168,000 simulated frames. The checks covered starting lives and energy, loss of energy, clock movement at zero, and remaining lives. In the full edition the untrained run spent 5,552 frames at zero on the death screen. With survival enabled the clock changed 82 times while energy was zero.

The normal death and capture branches were run from their sound calls with 1, 3 and 254 lives, on both editions. Over 36 branch tests the archive NOP took game over in all six capture cases. OR A preserved lives in all six. The unmodified code took game over only at one life. The scripted input used for combinations reaches the normal death branch. The capture branch check is an isolated execution of game code.

## Verification and hardware

The differential checker executes the assembled hooks at the recorded inputs. For gameplay it executes the entire piecewise blit. For film updates it follows the backdrop, nested figure draws and return or exit. The checker compares registers including R, changed game memory, the logical bitmap, the physical scenery and the pixels decoded from sprite patterns, palette and attributes. Four synthetic caller speeds cover directory hits, live decoding and deliberately damaged patterns. Cold and NEXLOAD starts compare all eight banks and the boot-generated pattern atlas. The generic ROM audit checks execution and data access, including reads of the startup tail.

The software replay checked all 37,413 frames and 10,644 presentations. It matched 37,268,352 clean scenery bytes and 16,519,478 opaque pixels. The longest commit occupied 46 video lines. The 124 original visits to E1BC followed the displaced one-byte `LD SP,HL` at E1BB with the expected six T-states, stack and refresh count. No unexpected jump into an overwritten instruction was found.

The real OverSpec menu showed four trainers off and the colour fix on. The original picture appeared while patching, followed by the title and gameplay. Captures are in the owner's test folder. JNext confirmed positional movement and measured −0.05% time over 120 gameplay updates. Both builds produced 550 AY writes per second. All 16 packaged trainer combinations reached their expected life-loss or zero-energy outcome. Another 96 isolated cases checked the normal and capture branches on the package. Physical hardware and the native 48K edition remain untested.

## Lessons

- [local: this engine's colour path] 1.1 was written before the engine-kit change and called a profile-path helper
  that change removed; carried onto main, auto stopped at the Enhanced build until the colour file's path was named
  directly. Rebuild a carried-over commit before stamping it.
- [local: the Road Runner media have two distinct endings] Identical title and loading art occur on both releases. The scene-limit instruction and ending distinguish them.
- [local: the capture branch uses this game's sound flags] Replacing the second decrement with NOP leaves the zero flag from the sound routine live at JR Z.

- [local: the blit spans a frame boundary] Keeping the old sprites visible over the original progressive copy briefly exposes parts of two updates. Saving the logical screen and presenting clean scenery with the new sprite list removes this gap.

## Technique use

- detect.buffer-layout-producer: helped distinguish the scenery rebuild, masked actors and final stack copy.
- detect.pacing-structure: helped identify the gameplay HALT separately from the title and three-HALT ending loop.

- patch.display-atomic-switch: used the inactive pattern half and published its attributes after the clean screen copy.
- patch.preserve-r: used the original continuation registers to calibrate the displaced refresh count.
- patch.restore-speed: used a private stack to preserve the caller clock around each hook.

## Friction

- reuse: [local: two editions expose the same end-of-scene test] The game's own ending settled the identity of each file.
- retries: [local: the demo waits for every key to be released] Replaying only single-row keyboard reads stalled at an input prompt.
- environment: [local: the local collections contain conflicting filenames] Keep the MD5 with the filename.
- hand-rolled: [local: the archive trainer clobbers the capture branch outcome] A small branch check exercises the original sound call before reading the flags.
- scratch: [local: private replay evidence belongs with this run] Keep the input checker, original-game experiments and captures in the private run directory.

## Stage log

- 2026-11-28. Stages 0 and 1, intake and feasibility. Compared two editions, played both endings and exercised original trainer code. About 20 minutes, roughly 90 tool calls, one target decision requested.

- 2026-11-28. Stage 2. Built and assembled the new engine. Compared logical and visible displays, tested the real tape package, and drove OverSpec from its menu.

- 2026-11-28. Stage 3. The maintainer selftest rebuilt both NEX files, replayed all 37,413 frames and wrote the verification stamp. The ROM audit found 256 ROM bytes in use. Neither startup tail was read before being written. The owner test kit includes the full tape, NXC, controls, six OverSpec captures and the pose reference sheet.
