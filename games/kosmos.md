# Kosmos (Atlantis Software, 1989)

## Next session

Kosmos 1.0. The masked figures are bright white with their opaque black detail over every scenery colour (owner, 2026-11-29). ROM-printed figures, shots and launch stars keep the colour their printer requests. `selftest.py --game kosmos --verify --stamp` passed and stamped the record. Physical Spectrum Next testing is the next step (hardware checklist below). Open: 11 of 634 changed plots finish one frame off the original; each ends within 1.76 ms of a frame edge in the original.

The private evidence directory is `2026-11-02-nexclash/pilot/runs/kosmos/to-test` (the round 6 logs and captures; the round 6 report is below). The inputs, pace and soak profiles are under `NEXCLASH_REFERENCE/kosmos`. Rebuild with the staged original and the pinned assembler.

```sh
python tools/asm2profile.py kosmos --check
python -m nexclash.kosmos "$NEXCLASH_REFERENCE/kosmos/Kosmos (1989)(Atlantis Software).z80" kosmos-title.nex --reference "$NEXCLASH_REFERENCE/kosmos" --package "Kosmos.nxc"
```

The release package `Kosmos.nxc` is 46,866 bytes, MD5 `c9f511a9b37108469fb5a2039f1d09ae`. It reconstructs the title build with the tape screen, MD5 `10bf37df556fbdd53a92240681f75833`. A newly encrypted package has a new nonce.

## Inputs and stage log

- Stage 0. The main TOSEC 48K snapshot has MD5 `6a31ea3298d9bd29b14220e631e60811`. The recording starts with `1f0cfabc02d5dbc6d6be1a79c54ca442`. All 15,616 bytes from $A600 through $E2FF agree. A RAM comparison found 371 differing bytes, including five title-music bytes and three pointers above $6100. The main dump already has the game loaded. Build directly from it and require it to open the patch. The archive recording and directed starts are test inputs.
- Stage 0. The tape loads and expands its picture. Executing its loader produced 6,912 bytes, MD5 `308453ff92b8636d8dd02730d8f364b0`. The trial carries this picture with build_screen=nex. OverSpec showed the helmet while patching. The standard tape start table would require 8,324 residual bytes against an 8,192-byte limit.
- Stage 1. The original recording had 55,747 input frames and 55,748 survey boundaries. It reached 17 of the 19 calls to $F8DD. The original program dispatches through HL there. A directed start from captured play with keyboard control selected exercised $BD76 13 times in 50 frames. A second with the flash event selected reached $BD24 twice in 500 frames. Each pass inverted 6,144 bitmap bytes, kept all 768 attributes, and the pair restored the full screen.
- Stage 2. Built an immediate-presentation sprite trial, then a border-DMA trial. The latter was the first owner copy. Both matched the five watched game-state bytes at each of 240 keyed updates. The complete register set, RAM and display still require differential verification.
- Round 2 passed pace with a synchronous store hook, checked the four cheats again and replaced the owner copy. Stage 3 release verification and hardware sign-off remain open. The first trial used checkout base dfa67b63. Used the shared pixel-ownership assembly from 2c75d4e6 unchanged and adapted Heartbroken's integration at source level. Git operations that modify the checkout were outside the brief.
- Round 5 (unfinished, committed as WIP 2bb8e75c) added the per-shift native plot clock, the OverSpec differential verifier and release recipes. Round 6 reviewed it: kept all three, finished the verifier (bright white model, unit tests, colour control, clock regeneration) and set aside only the round 5 timing variants, which stayed in the evidence folder.
- Round 6. The owner saw clash on the round 4 copy (2026-11-29) and chose bright white figures. Release 1.0 verified, stamped and delivered.

## Feasibility

The colour clash is visible. Of 18,478 draws with visible ink, 8,462 crossed more than one native ink colour. The masked figure plot at $E700 accounts for 19,340 calls. The independent model predicted all 1,796,800 byte stores, comprising 18,592 large plots of 24 rows by four bytes and 748 small plots of eight rows by two bytes. Nineteen sources had visible ink. Uncovered pixels come from a saved bitmap. Using the live screen there would change 204,379 stores.

The middle third of the bitmap at $4800..$4FFF, backed by $9E00..$A5FF, can itself contain figures. The ownership model saw 1,762 eight-pixel rows copied into the save with figure pixels, 49,315 masked stores that consulted saved figure pixels, and 2,034 restored rows carrying figure pixels. ROM replacement prints erased owned pixels in 24,365 rows. The trial retains the real bitmap operations and carries pixel ownership through both copies.

ROM printing accounts for scenery, text, shots and other glyphs. Of 748 playfield shot prints from $B04D, 392 used $9810 and 356 used $9818. All requested attribute $47. The shot changed 110 cells, including 65 yellow, 28 cyan, 12 red and five green cells. The game made 58,086 ATTR reads. Suppressing only shot colour in a parallel attribute model changed 12 readings, first at frame 5,111, address $59D7 ($47 to $45). Keep native logical attributes and implement clean scenery colours in the display copy. The first trial copied painted shot attributes. Round 2 shadows the logical values. Blank OVER glyphs also carry deliberate room colour. Two callers issued 320,958 such prints.

## Timing and display

The game accepted 50,148 interrupts. There were no HALTs, self-jumps or direct frame-counter reads outside the ISR. The 5,783 main-loop intervals had a median of five recorded frames (306,549 T-states), from one to 1,330 frames with menus and waits. The median masked draw took 39,971 T-states. The ROM BEEPER and the game's port-FE loops make the sound. No fixed per-frame work budget was found.

Pace is measured in JNext with input keyed to updates, seed 1, and five game-state bytes checked on every update. A rearm at $A7F6 and an opcode check at $A7F3 keep the probe from double hits around interrupts and paged code. Thirds group 20-update windows by the original's speed; the middle third is the remainder. The original takes 21.518 s for 240 updates (quiet 5.948 s, middle 7.108 s, busy 8.462 s); its longest IRQ gap is 39.9 ms.

## Earlier rounds

Each round's private report and logs are in the evidence folder (REPORT.md, REPORT-round2.md to REPORT-round4.md).

| Round | Renderer | Pace all / thirds | Plots on the original frame | Display |
|---|---|---|---:|---|
| 1 | Immediate sprites; then border DMA from a bank 7 mirror | -2.92%; then -0.04% (+0.86 / -4.00 / +2.65%) | not measured | One refresh waited 516.5 ms |
| 2 | Synchronous store hook at 28 MHz, shared pace limiter, bright white atlas | +0.38% (-0.05 / -0.08 / +1.08%) | 414 of 634 | Two one-frame losses in 300 |
| 3 | Each figure in its destination cell's ink; launch stars as sprites | +0.22% (-0.05 / -0.01 / +0.62%) | 601 | Two scenery-first frames |
| 4 | Displayed bank 7 held until the sprite tile is up; partial tile uploads | -0.19% (-0.68 / -0.49 / +0.41%) | 621 | Zero; 10 of 80 scanout crops differ |
| 5 (WIP) | Per-shift native clock for the commits | -0.52% (-0.88 / busy +0.05%) | 622 | Zero; 0 of 80 crops differ |

Round 1 used 17 guarded game sites: the blitter, save and restore, four direct producers, the shot and eight candidate item callers. The ROM wrapper handles ordinary glyph overwrites. The game reads bank 5; startup disables DivMMC automap and hides all 128 slots. Both boots (normal and NEXLOAD) passed.

Round 2 kept the bitmap in bank 5 and shadowed shot attributes. The live and saved packed pixels follow the game's bitmap copies and ROM overwrites; the shot shadow follows all eight room-save writers; the ending scroll carries pixels through the game's 32-byte wrap buffer. A batched trial passed aggregate pace but let 5,526 tile requests cross a frame boundary. The synchronous build finished all 35,940 measured tile requests (median 0.072 ms, maximum 0.577 ms). The original changed pixels in 15,333 of 19,340 archive plots, 3,636 of them over more than one frame.

Round 3 traced the native ink of visible figure bits: only $9B90 (1,170 samples) was one colour, and even $8E40 showed 142 bright white and 55 bright red samples. It gave each figure the destination cell's ink from a generated 16 KiB table in bank 25, which the owner later rejected as clash. The starfield calls at $CDAC and $CE6C (2,720 points each per launch) became sprites. The ULA keeps the 1,332 HUD bar plots, the captions at $CB21/$CB3D, room and ship construction, wipes, scroll and flash.

Round 4 found both late and early caller groups use the four-byte, 24-row blitter at $BB36: the $AD50 path (eight early, six late in round 3) and the $B47F to $BD3F path (six early, 13 late). It corrected 28 of the 33 misses and introduced eight. The 131 formerly unidentified ROM prints all ran at startup (frames 170 to 178) from 20 sites below $A600 calling $F073: nameplate corners, SKWIBBLES, AMMO, OXYGEN:, KREDIT:, the counter digits, the playfield borders and the six-by-two Kosmos emblem. They stay on the ULA. The private `round4-glyph-sites.json` lists every print.

Every round from 2 on passed the full archive replay (55,747 fields, all 58,086 ATTR reads), both directed starts, the 15-minute soak and all 16 patch-menu boots. The directed starts cover what the archive never reached: a keyboard start reaches $BD76 13 times in 50 frames and a flash start reaches $BD24 twice in 500 frames.

## Release 1.0

The owner played the round 4 copy on his Next on 2026-11-29: "kosmos has colour clash? what am i meant to see". Round 3 had given each masked figure the ink of the cell under it, which copies the original screen and its clash. The owner chose bright white with the opaque black detail, as rounds 1 and 2 had it. The two colour lookups in the plot preparation (`cell_info`, `compose_fragment`) now take the bright tables for ink 7 instead of the cell's attribute. Timing, the plot commit points, the scenery and the ROM-printed figures are unchanged.

Round 5 left a WIP commit. Its per-shift native clock (`docs/profiles/kosmos_clock.zlib`, banks 27 to 34) holds up: it regenerates exactly from `keyboard.z80` in 6 seconds, and with it 623 of 634 changed plots finish on the original frame (round 4: 621). Its OverSpec verifier holds up and now models bright white figures. The generator moved from `tools/probes` into `kosmos_verify.clock_table`, and every verify checks that the shipped table still matches.

| Check on the 1.0 build | Result |
|---|---|
| Archive replay at the recorded IRQ boundaries | 55,747 fields. Zero wrong sprite samples, stale slots, logical screen, 288 state bytes or 2,048 saved bitmap bytes. All 58,086 ATTR reads agree; all 303 clean scenery differences predicted. 2 min 59 s. |
| Directed starts | Keyboard 50 fields (192 ATTR reads) and flash 500 fields pass. |
| Colour control | The round 4 cell-ink build fails the bright white model with 3,959 wrong samples in 49 of 50 keyboard fields. Cyan tables in place of the white ones fail with 5,870 in 49. |
| Pace, 240 keyed updates | Original 21.518 s, build 21.403 s, -0.53%. Quiet -0.94%, middle -0.87%, busy +0.03%, worst window +0.91%. Longest IRQ gap 39.9 ms on both. Five state bytes equal at every update. |
| Flicker | Frames 80 to 379 and 80 to 679: zero out-of-step frames, vanished figures, one-frame attribute changes or picture transients. Advisory 4.35 picture changes per update against 4.16. |
| Soak, 15 minutes, seed 1 | No freeze, loop or crash. 1,457 distinct pictures of 1,801, original 1,444. The sheet shows rooms, launches and the menu. |
| Frame agreement | 623 of 634 changed plots on the original frame, 4 early, 7 late. 0 of 80 paired scanout crops differ. |
| Figure colour | 600 captured frames, 1,751 figure samples, 629 over two or more cell inks (bright blue, cyan, white). Every masked figure pixel is bright white or black. The only other sprite colour is the ROM-printed yellow light. |
| Guards and interrupts | 33 changed game sites and 6 changed ROM sites refused. IM 1 injected at 109 boundaries of a changed store: zero register, mapping or post-plot errors. Four flash pairs at four speeds. |

The 11 plots off by a frame all end close to a frame edge in the original: plots 165, 513 and 521 within 0.022 ms before the edge, the others within 0.65 ms before or 1.76 ms after it. The build lands 0.17 to 2.32 ms away. A player sees that figure step one 50 Hz frame early or late at those 11 moments; the sprite and the screen under it still change together.

## Round 6 report

Stage 3: Kosmos 1.0 verified and stamped (`selftest.py --game kosmos --verify --stamp`: 4 PASSED, ROM paths pass, 7 min 53 s) and delivered to the owner's test folder (`Kosmos 1.0 test`: `Kosmos.nxc`, the original `.z80`, README.txt and four pictures: patch menu, loading screen while patching, first room, a figure over coloured scenery with the original above).

- Round 5 review. Kept the per-shift native clock (regenerates exactly; 623 of 634 against round 4's 621; 0 of 80 scanout crops differ against 10). Kept and finished the OverSpec verifier: bright white model, `CMP`, `verify`, `unit_tests`, the cyan colour negative control, the clock check, Unit and Result lines in `auto`. The generator left `tools/probes` (it failed the probe rules) for `kosmos_verify.clock_table`. Set aside the round 5 timing variants (evidence folder only; none reached 634).
- Changed: `asm/kosmos_hooks.asm` (`FIGURE_INK`, `cell_info`, `compose_fragment`), the profile, `nexclash/kosmos.py` (contract functions, fix label "Colour clash fix", version 1.0, `build(patch=)`), `nexclash/kosmos_verify.py` (white model, `clock_table`, `check_clock`, `hooks=`), the record (release block, no longer excluded), this file, PLAYBOOK design default 4, the three generated views (CRLF, `views --check` clean). Removed the old clock probe script.
- Reference folder: `kosmos-pace.json` and `kosmos-soak.json` added; the maintainer adds them to the reference set.
- Package checks: all 16 trainer combinations reconstruct the expected banks and picture; 64 encounters on the reconstructed bytes and 64 on the assembled renderer (7,680 frames each); all 16 OverSpec menu boots reach the first room, 64 switch states, eight wallets 0 and eight 1,000. Guards: 33 game and 6 ROM sites refused; the NXC refuses the archive start. IM 1 at 109 boundaries: zero errors. Canary passed; the Heartbroken rebuild after the round 5 registry line is unchanged.
- Unproven: physical Next, the 11 knife-edge plots, first publication of the two money cheats.

## Cheats and package

| Menu choice | POKE | Encounter with option off / on |
|---|---:|---|
| Infinite oxygen | 53711,42 | Oxygen 72 to 71 / stays 72 |
| Infinite ammo | 46954,42 | Ammo 72 to 71 / stays 72 |
| Start with 1000 Kredit | 54553,100 | New balance 0 / 1,000 displayed |
| Keep purchase money | 50137,42 | With 1,300 displayed, a 650 purchase leaves 650 / 1,300. The purchased inventory slot changes from 0 to 13 either way. |

The two archive patches replace a three-byte store with a same-length, same-time load. The original replay reached oxygen 157 times and ammo 176 times. The starting-money change sets the native starting balance to 100. The HUD appends one zero. The purchase change preserves the affordability check. All four default off. No archive cheat was dropped. The two money cheats were derived from this code. The [Hackers Anonymous Kosmos list](https://worldofspectrum.net/hackersanon/ha3/k01.htm) lists oxygen and ammo. First publication of the money cheats is unconfirmed.

Release 1.0: `Kosmos.nxc`, 46,866 bytes, fix label "Colour clash fix", version 1.0. For all 16 selections, NXC reconstruction matched all expected banks and the loading screen. Bytes taken from each reconstruction ran at four original-game encounters for 120 further frames each, totalling 64 cases and 7,680 frames. Also booted all 16 selections through the real OverSpec patch menu. Checked all 64 visible switch states, the first room in every run, and the HUD's 1,000/zero split of eight each. The sixteen choices also ran at the four captured encounters in the actual assembled Next renderer. After 7,680 free-running OverSpec frames, all sixteen purchases had put item 13 into the empty inventory slot.

## Hardware checklist

On a physical Next, open `Kosmos.nxc` from the nxc menu with the original file beside it. Check the helmet picture while patching, the title tune, keyboard selection and the first room. Walk a figure across the cyan ship and the blue columns: it should stay bright white with black detail. Fire on coloured scenery, pick up an item, return after a room transition and buy in the shop. Record visible delays, stale tiles, beeper changes and trainer balances. Check the first launch from NextZXOS with DivMMC enabled on the machine. Listen for keyboard and beeper timing during redraw and check the room scroll for tearing. Physical Next coverage is zero.

Techniques: `detect.pacing-structure`, `patch.whole-altrom-image`, `patch.pace-limiter`, `patch.attribute-shadow`, `patch.pixel-ownership`, `verify.update-locked-pace`, `verify.frame-layer-capture`. See the Kosmos record.

## Technique use

- detect.pacing-structure: used: traced the main loop, frame counter reads and port FE sound.
- patch.attribute-shadow: used: paired clean scenery attributes with the original shot values seen by gameplay.
- patch.pixel-ownership: used: shared byte ownership for ROM overwrites, with packed live and saved masked texels.
- verify.frame-layer-capture: used: found two one-frame disappearances in the synchronous trial; in 1.0 its kept frames gave the figure colour count over coloured cells.
- patch.xor-overlay-keep-ula: helped: preserved the logical screen while modelling the saved background.
- patch.pace-limiter: used: measured the blitter window with the shared timing code.
- verify.update-locked-pace: used: measured the two builds with input keyed to game updates.
- patch.whole-altrom-image: used: installed guarded printer and interrupt hooks in the Sinclair image.

## Lessons

- [local: Kosmos masked figures] Verified all 1,796,800 original stores against a saved-background model. Using live pixels changed 204,379.
- [local: Kosmos shot paint] Suppressing the shot's original attribute write changed 12 game reads in the archive run.
- [local: Kosmos timed mirror] The border trial differed by only 0.04% on average. Its middle and busy thirds both failed, and one pending refresh waited over half a second.
- [doc docs/PLAYBOOK.md §3c. Preview and the design question (design approval BEFORE building)] Demonstrated: giving each masked figure its destination cell's ink reproduced the clash (owner on hardware, 2026-11-29). A figure that takes the scenery's ink keeps its plain-ground colour; default 4 now says so.
- [local: Kosmos frame edge] Observed: the 11 plots still a frame off all end within 1.76 ms of a frame edge in the original, three within 0.022 ms. Matching them needs sub-scanline commit timing; the round 5 clock already gives 623 of 634.
- [local: Kosmos frame deadlines] The synchronous trial met the ±2% pace gate and finished each measured tile in under 0.58 ms. Its last drawing write still missed the original frame on 220 of 634 visibly changed plots.

## Friction

- reuse: [tool nexclash.kosmos_verify] The native clock generator now runs inside the Kosmos verifier and checks the shipped table on every verify.
- retries: [local: Kosmos verifier] A new `patch` argument shadowed `unittest.mock.patch` inside the replay; renamed to `hooks`.
- environment: [none: staged media, JNext, OverSpec and the pinned tools were available]
- hand-rolled: [local: Kosmos figure colour] The colour count over coloured cells used the kept flicker frames and `jnext.Frame`; no shared command measures figure colour by cell ink.
- scratch: [local: Kosmos round 6] The colour, timing-miss and menu scripts stay with the private evidence; the clock generator moved into `kosmos_verify`.
