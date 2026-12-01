# Kosmos (Atlantis Software, 1989)

## Next session

Kosmos 1.2 (2026-11-30). A player (Nuno, on a KS2) saw 1.1 show aliens over and outside the blue frame round the play area, one sometimes left frozen there after being killed (jattree/nxc#16). The original hides whatever it draws in a cell whose ink and paper match (the frame's sides, the margins, a room being repainted); 1.2's sprites leave such cells out too (see "Release 1.2"). Same targets as 1.1, sprite build `7542545a`. Next: the owner plays `nxc-test/Kosmos 1.2 test` on the KS3 (the frame edge, a kill at the edge, a room change), then publishes. Maintainer: add `tosec/` (eight TOSEC files), `kosmos-pace.json` and `kosmos-soak.json` to specnext. Open: 19 of 634 changed plots end a frame off, all within 1.79 ms of a frame edge in the original (1.1: 11).

The private evidence directory is `2026-11-02-nexclash/pilot/runs/kosmos/to-test`. The inputs, the TOSEC files (`tosec/`, named as TOSEC 2025-03-13 names them; the build finds them by MD5), pace and soak profiles are under `NEXCLASH_REFERENCE/kosmos`. Rebuild with the staged start and the pinned assembler; packaging needs the zx0 compressor (`NXC_ZX0_DIR`).

```sh
python tools/asm2profile.py kosmos --check
python -m nexclash.kosmos "$NEXCLASH_REFERENCE/kosmos/Kosmos (1989)(Atlantis Software).z80" kosmos-title.nex --reference "$NEXCLASH_REFERENCE/kosmos" --package "Kosmos.nxc"
```

The toolkit package is 69,047 bytes; with the published text fields (1.1's, the 1.2 changes line, build, nexclash and nex_md5 set, `nxc.py set`) the release is 71,565 bytes, MD5 `f114390565fa891a6f9484d5130b21ea`. Each reconstructs the title build with the tape screen, MD5 `7542545a4ea6bfe4c9b0ca9ea9bd0cfc` (1.1: `10bf37df`). A newly encrypted package has a new nonce.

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

Two releases. The `[a].tzx`, `[a3].tap` and `[a].tap` are the original Atlantis tape: K$ unpacks the picture, Kc (at 24500) copies its unpacker to $5B8C and unpacks the game backwards to $FFFF (a run is $B7, a count, a byte), Kp runs USR 41154 (title tune) then USR 42496; the `[a].tap` lacks Kp. The `.tzx` and `.tap` are a re-save of the loaded game. Both TOSEC .z80s were taken from the re-save at the title tune, 1.0's snapshot from the original tape. Against it the .z80s differ in 373 and 371 bytes, none game code or executed in any run: the loaders' printer-buffer routines (64), system variables and BASIC (197), stack and leftovers at $5FB4-$6097 (102), the title tune's position at $9E18-$9E20 (5), $A5F7-$A5F8 (one file) and three runtime pointers at $EB13/$EB15/$EB19. SIT1 writes 1.0's values there, so every file gives the 1.0 start.

The standard tape table (runs of 16 or more) leaves 8,307 bytes of the packed tape's start, over the 8,192 limit and carrying code. `kosmos.packed_table` models the unpacker: all 34,571 literal bytes come from where it reads them; the one-byte runs from $9E00 up (code) from runs of that byte on the tape. Carried: one-byte runs in $6098-$9DFF (graphics, never executed, 2,660), the screen as drawn (1,410), variables, BASIC and stack (272; 302 without Kp), tune and state (10). Table 19,430 bytes, 1,157 copies. The re-save's standard tables carry the screen (841), variables, BASIC, stack and its screen copy (232 to 252) and state (19).

## Inputs and stage log

- Stage 0. The build's start, `Kosmos (1989)(Atlantis Software).z80`, MD5 `6a31ea3298d9bd29b14220e631e60811`, is a snapshot of the original tape at the title tune; no TOSEC set holds it (see "Accepted files"). The recording starts with `1f0cfabc02d5dbc6d6be1a79c54ca442`; $A600-$E2FF agree. The tape's loader makes the picture shown while patching, MD5 `308453ff92b8636d8dd02730d8f364b0`.
- Stage 1. The archive (55,747 input frames) reached 17 of the 19 calls to $F8DD (dispatch through HL). Directed starts: keyboard control reached $BD76 13 times in 50 frames, the flash event $BD24 twice in 500 (each pass inverts 6,144 bitmap bytes, keeps the attributes; the pair restores the screen).
- Stage 2 and rounds 2 to 4: sprite trials (immediate, border DMA, synchronous store hook at 28 MHz), five state bytes equal at 240 keyed updates; the shared pixel-ownership assembly (2c75d4e6) with Heartbroken's integration. Round 5 (WIP 2bb8e75c): the per-shift native clock and the OverSpec differential verifier; round 6 finished both.
- Round 6. The owner saw clash on the round 4 copy (2026-11-29) and chose bright white figures. Release 1.0 verified, stamped and delivered.
- Release 1.1 (2026-11-30). No TOSEC set held 1.0's target (jattree/nxc issue 16): the patch accepts the newest TOSEC set's eight files and 1.0's snapshot; the build unchanged.
- Release 1.2 (2026-11-30). The same player saw aliens over and outside the blue frame on a KS2 (jattree/nxc#16). Sprites leave out every cell whose ink and paper match, as the original shows it; the verifier expects only the pixels the original shows.

## Feasibility

The colour clash is visible: of 18,478 draws with visible ink, 8,462 crossed more than one native ink. The masked plot at $E700 (19,340 calls) was predicted store for store (1,796,800 stores: 18,592 plots of 24 rows by four bytes, 748 of eight by two); uncovered pixels come from a saved bitmap (the live screen would change 204,379 stores). The middle third $4800-$4FFF, saved at $9E00-$A5FF, can hold figures: 49,315 masked stores consulted saved figure pixels, so ownership follows both copies.

ROM printing makes scenery, text, shots and glyphs. The 748 shot prints from $B04D ask for attribute $47 and changed 110 cells; suppressing only the shot's colour changed 12 of the 58,086 ATTR reads, so logical attributes stay native and the display copy keeps clean scenery colours (round 2 shadows the logical values). Blank OVER glyphs carry room colour (320,958 prints).

## Timing and display

50,148 interrupts; no HALTs or frame-counter reads outside the ISR. The 5,783 main-loop intervals have a median of five frames (one to 1,330 with menus); the median masked draw takes 39,971 T-states. Sound: the ROM BEEPER and port-FE loops. Pace: JNext, input keyed to updates, seed 1, five state bytes checked each update, probe $A7F3 (rearm $A7F6). The original takes 21.518 s for 240 updates (quiet 5.948, middle 7.108, busy 8.462 s); longest IRQ gap 39.9 ms.

## Earlier rounds

Each round's private report and logs are in the evidence folder (REPORT.md, REPORT-round2.md to REPORT-round4.md).

| Round | Renderer | Pace all / thirds | Plots on the original frame | Display |
|---|---|---|---:|---|
| 1 | Immediate sprites; then border DMA from a bank 7 mirror | -2.92%; then -0.04% (+0.86 / -4.00 / +2.65%) | not measured | One refresh waited 516.5 ms |
| 2 | Synchronous store hook at 28 MHz, shared pace limiter, bright white atlas | +0.38% (-0.05 / -0.08 / +1.08%) | 414 of 634 | Two one-frame losses in 300 |
| 3 | Each figure in its destination cell's ink; launch stars as sprites | +0.22% (-0.05 / -0.01 / +0.62%) | 601 | Two scenery-first frames |
| 4 | Displayed bank 7 held until the sprite tile is up; partial tile uploads | -0.19% (-0.68 / -0.49 / +0.41%) | 621 | Zero; 10 of 80 scanout crops differ |
| 5 (WIP) | Per-shift native clock for the commits | -0.52% (-0.88 / busy +0.05%) | 622 | Zero; 0 of 80 crops differ |

Sites: the blitter, save and restore, four direct producers, the shot and eight item callers, guarded; the ROM wrapper takes glyph overwrites; startup turns DivMMC automap off and hides all 128 slots. Live and saved packed pixels follow the game's bitmap copies, ROM overwrites and the ending scroll's 32-byte wrap buffer; the shot shadow follows the eight room-save writers. The starfield calls at $CDAC and $CE6C became sprites. The ULA keeps the HUD bars, the captions at $CB21/$CB3D, room and ship construction, wipes, scroll and flash, and the 131 startup prints from 20 sites below $A600 via $F073 (the panel texts, digits, the play area's frame and the emblem; `round4-glyph-sites.json`). Round 4 traced both caller groups of the 24-row blitter at $BB36 ($AD50 and $B47F to $BD3F) for the frame misses. Every round from 2 on passed the archive replay, both directed starts, the 15-minute soak and all 16 menu boots.

## Release 1.0

The owner played the round 4 copy on 2026-11-29: "kosmos has colour clash? what am i meant to see". Round 3 had given each figure the ink of the cell under it, which copies the clash. The owner chose bright white with the opaque black detail: `cell_info` and `compose_fragment` take the bright tables for ink 7. Round 5's per-shift native clock (`docs/profiles/kosmos_clock.zlib`, banks 27 to 34) regenerates exactly from `keyboard.z80` (`kosmos_verify.clock_table`, checked on every verify); its OverSpec verifier models bright white figures.

| Check on the 1.0 build | Result |
|---|---|
| Archive replay | 55,747 fields: zero wrong sprite samples, stale slots, logical screen, 288 state bytes or 2,048 saved bitmap bytes; all 58,086 ATTR reads agree; all 303 clean scenery differences predicted. |
| Directed starts, colour control | Keyboard 50 and flash 500 fields pass. The cell-ink build fails with 3,959 wrong samples in 49 of 50 keyboard fields, cyan tables with 5,870 in 49. |
| Pace, 240 keyed updates | -0.53% (quiet -0.94%, middle -0.87%, busy +0.03%, worst window +0.91%), longest IRQ gap 39.9 ms on both. |
| Flicker, soak | Frames 80 to 679 clean. 15 minutes, seed 1: no freeze, loop or crash; 1,457 distinct pictures of 1,801 (original 1,444). |
| Frame agreement | 623 of 634 changed plots on the original frame; the 11 others end within 0.65 ms before or 1.76 ms after a frame edge. |
| Figure colour | 1,751 figure samples in 600 frames, 629 over two or more cell inks: every masked figure pixel bright white or black. |
| Guards and interrupts | 33 changed game sites and 6 ROM sites refused. IM 1 at 109 boundaries of a changed store: zero errors. |

## Release 1.1

1.1 changed only the package (`kosmos.make_package`, `packed_table`, `add_tapes`) and the record's inputs. Every accepted file with each of the 16 cheat choices gave 1.0's .nex (128 builds); `.NEXCLASH` on the nxc repo's Z80 test machine: 30 runs byte for byte, the `[a2].tap` refused; OverSpec from the .nxc menu: the same pictures from all eight files; verify and stamp passed; `auto` checks the unpacker table (79 changed loader bytes refused, a moved copy fails the checksum).

## Release 1.2

A player (Nuno) played 1.1 on a Spectrum Next KS2 (jattree/nxc#16): "in the original unpatched game, all enemy action stays strictly inside the blue frame/border that delimits the play area. With the patch applied, aliens can cross outside that blue frame and sometimes remain frozen there permanently after being killed instead of disappearing."

Cause: the original hides figures by attribute. The masked plot at $E700 writes wherever the figure is; the frame's sides (columns 3 and 28, rows 6 to 17, $49: blue on blue) and the margins beyond (columns 0 to 2 and 29 to 31, $40) show none of it, and a room change first fills the play area's attributes ($E42A). A killed alien there is never erased. 1.0 and 1.1 made sprites from every figure pixel in the bitmap: 8,840 of the archive's 55,747 fields had figure pixels in such cells (over the frame's sides, in the margins, over a room being repainted; fields 13,840 to 14,838 a killed alien left in the left margin). The verifier modelled the same bitmap, so it agreed (kb lesson.invisible-bitmap-ink-equals-paper).

Fix: a tile's sprite leaves out every cell whose ink and paper are one colour. `tile_cells` reads the four cells under a 16x16 tile at each publication: all hidden, the sprite is off; some, `upload_masked` sends the tile with those cells transparent; none, as before (the cells kept in the tile's `dirty` byte, bits 4 to 7). After a row fill, attribute reset or restore (a countdown in page 46) the next two interrupts check every shown tile again outside the plot (`tile_pass`, from `irq_work`, which keeps slot 5). The grid is fixed (16 by 8 tiles over the top 128 lines) and the frame's inside edges fall on tile edges (x 32 and 224, y 48): the cut is exact. No sprite clip window (NextReg $19): the HUD's sprites lie outside the play area, and no Kosmos sprite can reach the border. The verifier expects figure pixels only in cells whose ink and paper differ (`kosmos_verify.shown`) and fails on any sprite pixel below the HUD outside x 32 to 223, y 48 to 143. Limit: a cell the ROM printer or ROM CLS hides or shows under a still figure is followed when that tile is next drawn; none in the recordings (all 149 fields that hid or showed a figure's cells followed a row fill). Targets as 1.1.

| Check on the 1.2 build | Result |
|---|---|
| Archive replay | 55,747 fields: every sprite pixel equals a figure pixel the original shows; zero wrong samples, stale slots, sprite pixels outside the frame, logical screen, 288 state bytes or 2,048 saved bitmap bytes. All 58,086 ATTR reads agree; all 303 clean scenery differences predicted. 5 min 46 s. |
| Directed starts | Keyboard 50 fields (192 ATTR reads) and flash 500 fields pass. |
| Frame control | The hidden-cell test removed (every cell shown, as 1.1): the first 620 archive fields fail with 1,245 sprite pixels outside the frame in 19 fields (an alien over the frame's right side from field 550) and 8,202 wrong samples in 44 (`kosmos.frame_control`, run by `auto`). The whole archive: wrong samples in exactly the 8,840 fields where 1.1 showed hidden figure pixels (2,089,221 samples), sprite pixels outside the frame in 7,218, the killed alien's stretch among them. |
| OverSpec pictures | The pinned core replaying the archive, its own picture two frames on, fields 550 and 612 (an alien at the right and left side), 13,900 (the killed alien), 576 (a room repainted): 1.2 as the original; 1.1 shows the alien over the frame, the remains outside it, figures over the blank room. |
| Pace, 240 keyed updates (JNext) | -0.27% (1.1 the same session: -0.53%). Quiet -0.72%, middle -0.62%, busy +0.36%, worst window +1.19%. Interrupts off 0.3% of the time and the longest IRQ gap 39.9 ms, as 1.1. Five state bytes equal at every update. |
| Frame agreement | 615 of 634 changed plots on the original frame, 6 early and 13 late (1.1 in the same harness: 623). All 19 end within 0.74 ms before or 1.79 ms after a frame edge in the original: the knife-edge class 1.0 left open, whose count moves with any change of hook time. |
| Flicker, frames 80 to 679 | Zero out-of-step frames, vanished figures, one-frame attribute changes or picture transients; 3.17 picture changes per update against 3.12. |
| Rebuild | Every accepted file with each of the 16 cheat choices gives one .nex per choice, no cheats the title build; each differs from 1.1's only in the 2,207 engine bytes, so the cheats land as before; fix off hands over what 1.1 does. |
| OverSpec menu | Headless from the .nxc menu, one fresh library and data folder per accepted file: the same menu (v1.2), picture while patching and title from all eight; play reached. |
| Verify | `selftest.py --game kosmos --verify --stamp`: 4 PASSED, boot OK, stamped (9 min 7 s): archive, keyboard and flash, clock regenerated, cyan and frame controls refused, ROM paths as recorded. |


## Cheats and package

| Menu choice | POKE | Encounter with option off / on |
|---|---:|---|
| Infinite oxygen | 53711,42 | Oxygen 72 to 71 / stays 72 |
| Infinite ammo | 46954,42 | Ammo 72 to 71 / stays 72 |
| Start with 1000 Kredit | 54553,100 | New balance 0 / 1,000 displayed |
| Keep purchase money | 50137,42 | With 1,300 displayed, a 650 purchase leaves 650 / 1,300. The purchased inventory slot changes from 0 to 13 either way. |

The archive patches replace a three-byte store with a same-length, same-time load (reached 157 and 176 times). Starting money sets the native balance to 100 (the HUD appends a zero); the purchase change keeps the affordability check. All four default off. The [Hackers Anonymous Kosmos list](https://worldofspectrum.net/hackersanon/ha3/k01.htm) lists oxygen and ammo; the money cheats come from the code, first publication unconfirmed. 1.0's package checks: all 16 selections reconstructed and booted through the OverSpec menu, 64 trainer encounters run in the assembled renderer.

## Hardware checklist

On a physical Next, open `Kosmos.nxc` from the nxc menu with the original file beside it. Check the helmet picture while patching, the title tune, keyboard selection and the first room. Walk a figure across the cyan ship and the blue columns: it should stay bright white with black detail. Fire on coloured scenery, pick up an item, return after a room transition and buy in the shop. Record visible delays, stale tiles, beeper changes and trainer balances. Check the first launch from NextZXOS with DivMMC enabled on the machine. Listen for keyboard and beeper timing during redraw and check the room scroll for tearing. 1.2: walk to the frame's left and right sides and let an alien drift into them: it is cut at the frame's inside edge, nothing shows on the blue or beyond it; kill an alien at the edge: nothing stays outside the frame; change room: no figure shows over the blank play area while the room repaints. Physical Next coverage of 1.2 is zero.

Techniques: `detect.pacing-structure`, `patch.whole-altrom-image`, `patch.pace-limiter`, `patch.attribute-shadow`, `patch.pixel-ownership`, `verify.update-locked-pace`, `verify.frame-layer-capture`. See the Kosmos record.

## Technique use

- detect.pacing-structure: used: traced the main loop, frame counter reads and port FE sound.
- patch.attribute-shadow: used: paired clean scenery attributes with the original shot values seen by gameplay.
- patch.pixel-ownership: used: shared byte ownership for ROM overwrites, with packed live and saved masked texels.
- verify.frame-layer-capture: used: found two one-frame disappearances in the synchronous trial; in 1.0 its kept frames gave the figure colour count over coloured cells; 1.2: frames 80 to 679 clean.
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
- [kb lesson.invisible-bitmap-ink-equals-paper: attributes hide figures at the frame] Demonstrated (a player on a KS2, jattree/nxc#16; the OverSpec replay): the original hides figures by attribute (the frame's sides $49, the margins $40, a room repaint), so sprites made from the bitmap showed aliens over and beyond the frame and a killed alien left in the margin; the verifier modelled the same bitmap and agreed. Expected sprites are now the figure pixels the original shows; card patch.pixel-ownership r5 has the failure row.
- [local: Kosmos tile visibility] Demonstrated: a check of every shown tile at every interrupt cost +2.2% in the worst pace window (interrupts off 2.0% of the time); checking only after the game writes attributes costs nothing measurable, and the archive's 149 fields that hide or show a figure's cells all follow a row fill ($E42A).
- [local: Kosmos clip without a clip window] Observed: the sprite grid is fixed over the top 128 lines and the frame's inside edges fall on tile edges, so hidden tiles and masked uploads cut exactly; a NextReg $19 window to the play area would also cut the HUD's sprites, and no Kosmos sprite can reach the border.
- [local: Kosmos frame edge, 1.2] Observed: 1.2 puts 615 of 634 changed plots on the original frame (1.1 in the same harness 623); all 19 others end within 0.74 ms before or 1.79 ms after a frame edge. The count moves both ways with any hook-time change (a cached-cells variant gave 615, a first version 620).

## Friction

- reuse: [tool nexclash.kosmos_verify] The native clock generator now runs inside the Kosmos verifier and checks the shipped table on every verify.
- retries: [local: Kosmos verifier] A new `patch` argument shadowed `unittest.mock.patch` inside the replay; renamed to `hooks`.
- environment: [none: staged media, JNext, OverSpec and the pinned tools were available]
- hand-rolled: [local: Kosmos figure colour] The colour count over coloured cells used the kept flicker frames and `jnext.Frame`; no shared command measures figure colour by cell ink.
- scratch: [local: Kosmos round 6] The colour, timing-miss and menu scripts stay with the private evidence; the clock generator moved into `kosmos_verify`.
- environment: [local: Kosmos 1.1] The TOSEC DAT pack (tosecdev.org, 2025-03-13) and files (archive.org, TOSEC September 2023) were fetched; the loader harness's `z80` package went into a scratch venv.
- hand-rolled: [local: Kosmos 1.1] The rebuild, loader-harness and OverSpec scripts are in the evidence folder (`round7`); `kosmos.tape_unit_tests` keeps the table checks in `auto`.
- hand-rolled: [local: Kosmos 1.2] OverSpec pictures of a replay: the harness steps instructions without OverSpec's line renderer, so its picture stays black; two `nx_frame()` calls after the last field give OverSpec's own picture. The capture, probe and rebuild scripts are in the evidence folder (`round8`).
- environment: [local: Kosmos 1.2] Pace, flicker and the frame-agreement harness run in JNext only; none has an OverSpec backend (an OverSpec gap).
- retries: [local: Kosmos 1.2] The per-interrupt tile check first ran inside `flush_queue`, which an interrupt inside `plot_start` could reach with slot 5 left on a sprite page; it moved to `irq_work`, which restores slot 5.
