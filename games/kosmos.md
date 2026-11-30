# Kosmos (Atlantis Software, 1989)

## Next session

Kosmos 1.1 (2026-11-30). The build is 1.0's, unchanged: masked figures bright white with their opaque black detail (owner, 2026-11-29), sprite build `10bf37df`. Only the patch changed: 1.0 accepted one snapshot that no TOSEC set holds (jattree/nxc issue 16); 1.1 accepts the eight files under "Accepted files" and rebuilds exactly the 1.0 game from each. Next: the owner publishes 1.1 from `nxc-test/Kosmos 1.1 test`, then loads the original tape on a Next (the patch makes the game from 1,157 tape copies there; the time on a real card is not measured). Maintainer: add `tosec/` (eight TOSEC files), `kosmos-pace.json` and `kosmos-soak.json` to specnext. Open from 1.0: 11 of 634 changed plots end a frame off, within 1.76 ms of a frame edge.

The private evidence directory is `2026-11-02-nexclash/pilot/runs/kosmos/to-test`. The inputs, the TOSEC files (`tosec/`, named as TOSEC 2025-03-13 names them; the build finds them by MD5), pace and soak profiles are under `NEXCLASH_REFERENCE/kosmos`. Rebuild with the staged start and the pinned assembler; packaging needs the zx0 compressor (`NXC_ZX0_DIR`).

```sh
python tools/asm2profile.py kosmos --check
python -m nexclash.kosmos "$NEXCLASH_REFERENCE/kosmos/Kosmos (1989)(Atlantis Software).z80" kosmos-title.nex --reference "$NEXCLASH_REFERENCE/kosmos" --package "Kosmos.nxc"
```

The toolkit package is 68,827 bytes; with the published text fields (1.0's, 1.1's checks added, `nxc.py set`) the release is 70,954 bytes, MD5 `742455805a4f2c426e9e12daa1c14b18`. Each reconstructs the title build with the tape screen, MD5 `10bf37df556fbdd53a92240681f75833`. A newly encrypted package has a new nonce.

## Accepted files

| TOSEC 2025-03-13 name | MD5 | TOSEC 2012 name | How the patch makes the start |
|---|---|---|---|
| `Kosmos (1989)(Atlantis).z80` (target 0) | `4065615456fa92b7f5eb0372828cfa00` | `(Atlantis Software).z80` | SIT1 |
| `Kosmos (1989)(Atlantis)[a].z80` | `fc23e88a05b8df159941a062ed3e6530` | `(Atlantis Software)[a].z80` | SIT1 |
| `Kosmos (1989)(Atlantis Software).z80` | `6a31ea3298d9bd29b14220e631e60811` | not in TOSEC: 1.0's target, the build's start | as it is |
| `Kosmos (1989)(Atlantis)[a].tzx` | `7a0d70c3f3800685944e4ba1fab0603c` | `(Atlantis Software).tzx` | unpacker table |
| `Kosmos (1989)(Atlantis)[a3].tap` | `233daab99713289f0edd132c36a74481` | `(Atlantis Software)[a].tap` | the same table |
| `Kosmos (1989)(Atlantis)[a].tap` | `07d6f420979a917f291f0b83dbd794fe` | not in 2012 | its own unpacker table (no last BASIC block) |
| `Kosmos (1989)(Atlantis).tzx` | `259d90d83b30a590f4c2e969f988e232` | `(Atlantis Software)[a].tzx` | standard table; ZXDB 2760's TZX |
| `Kosmos (1989)(Atlantis).tap` | `0659cf9de38630962d0cb45fb3db77ab` | not in 2012 | standard table; ZXDB 2760's TAP |

Not accepted: `[a2].tap`, `01d3ad2f919fd78a0b6b53740c4c66a3` (2012: the main .tap), the `[a3].tap` with 257 zero bytes after it, 128 empty blocks and a stray byte, which NXC-FORMAT refuses as a damaged tape. TOSEC 2023 numbers the three .taps differently; the loader finds a file under any name by length and MD5.

Two releases. The `[a].tzx`, `[a3].tap` and `[a].tap` are the original Atlantis tape: K$ unpacks the picture, Kc (at 24500) copies its unpacker to $5B8C and unpacks the game backwards to $FFFF (a run is $B7, a count, a byte), and Kp runs USR 41154 (title tune) then USR 42496; the `[a].tap` lacks Kp. The `.tzx` and `.tap` are a re-save of the loaded game: the picture plain at $61E8 and $6098-$FFFF in one block. Both TOSEC .z80s were taken from the re-save at the title tune; 1.0's snapshot from the original tape, also at the title tune. Against 1.0's snapshot the .z80s differ in 373 and 371 bytes, none of them game code and none executed in any run (archive, directed starts, title runs): each loader's routine in the printer buffer (64: the re-save's 12-byte screen copy, the original's 55-byte unpacker, which 1.0's stub bank already carried), system variables and each loader's BASIC with its variables (197), stack and loader leftovers at $5FB4-$6097 (102), the title tune's position at $9E18-$9E20 (5), $A5F7-$A5F8 (stack, one file), and three pointers at $EB13/$EB15/$EB19 that the game's runtime keeps into its workspace in the BASIC area. The screen and $A600-$FFFF are otherwise equal. SIT1 now writes 1.0's values for those 373 bytes, so every file gives the 1.0 start and the same build.

The standard tape table (runs of 16 or more) leaves 8,307 bytes of the packed tape's start, 6,474 of them unpacked game, over the 8,192 limit and carrying code. `kosmos.packed_table` models the unpacker instead: all 34,571 literal bytes come from where it reads them (920 runs); the unpacked runs of one byte from $9E00 up (code, 30 of their bytes executed, such as OR A, whose byte is the marker) come from runs of that byte on the tape. Carried: 2,660 bytes of one-byte runs in $6098-$9DFF (graphics and tables: no byte there executes in any run), the screen as drawn (1,410), system variables, BASIC and stack (272; 302 without Kp), the title tune and runtime state (10). Table 19,430 bytes, 1,157 copies. The re-save's standard tables carry the screen as drawn (841), system variables, BASIC, stack and its 12-byte screen copy (232 to 252) and state (19).

## Inputs and stage log

- Stage 0. The build's start, `Kosmos (1989)(Atlantis Software).z80`, MD5 `6a31ea3298d9bd29b14220e631e60811`, is a snapshot of the original tape at the title tune; no TOSEC set holds it (it was wrongly called the main TOSEC snapshot until 1.1; see "Accepted files"). The recording starts with `1f0cfabc02d5dbc6d6be1a79c54ca442`. All 15,616 bytes from $A600 through $E2FF agree. A RAM comparison found 371 differing bytes, including five title-music bytes and three pointers above $6100. The start already has the game loaded. Build directly from it. The archive recording and directed starts are test inputs.
- Stage 0. The tape loads and expands its picture. Executing its loader produced 6,912 bytes, MD5 `308453ff92b8636d8dd02730d8f364b0`. The trial carries this picture with build_screen=nex. OverSpec showed the helmet while patching. The standard tape start table would require 8,324 residual bytes against an 8,192-byte limit.
- Stage 1. The original recording had 55,747 input frames and 55,748 survey boundaries. It reached 17 of the 19 calls to $F8DD. The original program dispatches through HL there. A directed start from captured play with keyboard control selected exercised $BD76 13 times in 50 frames. A second with the flash event selected reached $BD24 twice in 500 frames. Each pass inverted 6,144 bitmap bytes, kept all 768 attributes, and the pair restored the full screen.
- Stage 2. Built an immediate-presentation sprite trial, then a border-DMA trial. The latter was the first owner copy. Both matched the five watched game-state bytes at each of 240 keyed updates. The complete register set, RAM and display still require differential verification.
- Round 2 passed pace with a synchronous store hook, checked the four cheats again and replaced the owner copy. Stage 3 release verification and hardware sign-off remain open. The first trial used checkout base dfa67b63. Used the shared pixel-ownership assembly from 2c75d4e6 unchanged and adapted Heartbroken's integration at source level. Git operations that modify the checkout were outside the brief.
- Round 5 (unfinished, committed as WIP 2bb8e75c) added the per-shift native plot clock, the OverSpec differential verifier and release recipes. Round 6 reviewed it: kept all three, finished the verifier (bright white model, unit tests, colour control, clock regeneration) and set aside only the round 5 timing variants, which stayed in the evidence folder.
- Round 6. The owner saw clash on the round 4 copy (2026-11-29) and chose bright white figures. Release 1.0 verified, stamped and delivered.
- Release 1.1 (2026-11-30). A player found no TOSEC set with 1.0's target (jattree/nxc issue 16). The patch now accepts the newest TOSEC set's eight files and 1.0's snapshot; the build is unchanged.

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

## Release 1.1

Round 6 delivered 1.0 (verify and stamp 4 PASSED in 7 min 53 s; round 5's clock and verifier kept). 1.1 changes only the package (`kosmos.make_package`, `packed_table`, `add_tapes`) and the record's inputs. Checks, 2026-11-30:

| Check | Result |
|---|---|
| Rebuild | Every accepted file with each of the 16 cheat choices gives 1.0's .nex for that choice byte for byte (128 builds). Fix off: a .z80 hands over itself; the original tape writes 1.0's start, the re-save the TOSEC .z80's (memory and registers). |
| Real loader | `.NEXCLASH` on the nxc repo's Z80 test machine (`tests/nexclash_harness.py`): each file under its name, the original tape under another, the main .z80 under its 2012 name; ENTER, all four cheats, fix off: 30 runs byte for byte, the picture up while patching. The `[a2].tap` is refused, nothing written. The original tape takes 5.9 emulated seconds, a .z80 3.8. |
| OverSpec | Headless from the .nxc menu, one fresh library per file: menu, picture while patching, title and play are the same pictures from all eight and from 1.0 on its own file (bar the menu's version). The launch stars after the keyboard choice vary from run to run with when the keys land. |
| Verify | `selftest.py --game kosmos --verify --stamp`: 4 PASSED, boot OK, stamped: archive 55,747 fields and 58,086 ATTR reads, keyboard 50, flash 500, clock regenerated, cyan control refused. |
| Unit (`auto`) | The unpacker table from the original tape rebuilds the start; 79 changed loader bytes refused; one copy moved a byte fails the reader's checksum. |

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
- [doc docs/NXC_PATCHES.md §2. A tape target] Observed: 1.0's only target was a snapshot made from the tape and called TOSEC; no TOSEC set holds it (jattree/nxc issue 16). The targets rule now says: check MD5s against the newest TOSEC DAT pack, name targets as it does.
- [doc docs/NXC_PATCHES.md §2. A tape target] Demonstrated: modelling the packed tape's unpacker kept 1.0's start and carried 4,352 bytes, no code; the 16-byte search left 8,307.
- [local: Kosmos TOSEC names] Observed: TOSEC renamed the Kosmos files between 2012 and 2025 and renumbered the .taps between 2023 and 2025.

## Friction

- reuse: [tool nexclash.kosmos_verify] The native clock generator now runs inside the Kosmos verifier and checks the shipped table on every verify.
- retries: [local: Kosmos verifier] A new `patch` argument shadowed `unittest.mock.patch` inside the replay; renamed to `hooks`.
- environment: [none: staged media, JNext, OverSpec and the pinned tools were available]
- hand-rolled: [local: Kosmos figure colour] The colour count over coloured cells used the kept flicker frames and `jnext.Frame`; no shared command measures figure colour by cell ink.
- scratch: [local: Kosmos round 6] The colour, timing-miss and menu scripts stay with the private evidence; the clock generator moved into `kosmos_verify`.
- environment: [local: Kosmos 1.1] The TOSEC DAT pack (tosecdev.org, 2025-03-13) and files (archive.org, TOSEC September 2023) were fetched; the loader harness's `z80` package went into a scratch venv.
- hand-rolled: [local: Kosmos 1.1] The rebuild, loader-harness and OverSpec scripts are in the evidence folder (`round7`); `kosmos.tape_unit_tests` keeps the table checks in `auto`.
