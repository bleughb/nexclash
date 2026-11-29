# Kosmos (Atlantis Software, 1989)

## Next session

Stage 2 renderer trial. The delivered build meets the pace gate but misses the original display frame. During 240 keyed updates, 220 of 634 changed masked plots finished on a different video frame within their update. The first mismatch is at update 1, x=160. After also aligning the starting beam phase of every update, 152 plots still missed. At update 3, x=148, the last original change came 28.300 ms into the update and the last sprite write came at 22.852 ms. The original often draws across a frame boundary. A wait at the end of the plot cannot reproduce that intermediate picture.

The private evidence directory is `2026-11-02-nexclash/pilot/runs/kosmos/to-test`. It contains the two free-running JNext timelines, original RZX oracle, captures, probes and REPORT.md. The inputs are under `NEXCLASH_REFERENCE/kosmos`. Rebuild the trial with the staged original and the pinned assembler.

```sh
python tools/asm2profile.py kosmos --check
python -m nexclash.kosmos "$NEXCLASH_REFERENCE/kosmos/Kosmos (1989)(Atlantis Software).z80" kosmos-trial.nex --reference "$NEXCLASH_REFERENCE/kosmos" --package "Kosmos.nxc"
```

The delivered Kosmos.nxc is 17,625 bytes. Its SHA-256 is `ed839985c217b16e6dcaeeb3e8d9c00fd9fd14b3951fe825f30abed5b8a941d6`. It reconstructs the TOSEC title build with the tape screen, MD5 `aa43ab97a238bd4afd48e590549b7923`. A fresh NXC has a new nonce. The menu calls the option “Sprite renderer trial”.

## Inputs and stage log

- Stage 0. The main TOSEC 48K snapshot has MD5 `6a31ea3298d9bd29b14220e631e60811`. The recording starts with `1f0cfabc02d5dbc6d6be1a79c54ca442`. All 15,616 bytes from $A600 through $E2FF agree. A RAM comparison found 371 differing bytes, including five title-music bytes and three pointers above $6100. The main dump already has the game loaded. Build directly from it and require it to open the patch. The archive recording and directed starts are test inputs.
- Stage 0. The tape loads and expands its picture. Executing its loader produced 6,912 bytes, MD5 `308453ff92b8636d8dd02730d8f364b0`. The trial carries this picture with build_screen=nex. OverSpec showed the helmet while patching. The standard tape start table would require 8,324 residual bytes against an 8,192-byte limit.
- Stage 1. The original recording had 55,747 input frames and 55,748 survey boundaries. It reached 17 of the 19 calls to $F8DD. The original program dispatches through HL there. A directed start from captured play with keyboard control selected exercised $BD76 13 times in 50 frames. A second with the flash event selected reached $BD24 twice in 500 frames. Each pass inverted 6,144 bitmap bytes, kept all 768 attributes, and the pair restored the full screen.
- Stage 2. Built an immediate-presentation sprite trial, then a border-DMA trial. The latter was the first owner copy. Both matched the five watched game-state bytes at each of 240 keyed updates. The complete register set, RAM and display still require differential verification.
- Round 2 passed pace with a synchronous store hook, checked the four cheats again and replaced the owner copy. Stage 3 release verification and hardware sign-off remain open. The first trial used checkout base dfa67b63. Used the shared pixel-ownership assembly from 2c75d4e6 unchanged and adapted Heartbroken's integration at source level. Git operations that modify the checkout were outside the brief.

## Feasibility

The colour clash is visible. Of 18,478 draws with visible ink, 8,462 crossed more than one native ink colour. The masked figure plot at $E700 accounts for 19,340 calls. The independent model predicted all 1,796,800 byte stores, comprising 18,592 large plots of 24 rows by four bytes and 748 small plots of eight rows by two bytes. Nineteen sources had visible ink. Uncovered pixels come from a saved bitmap. Using the live screen there would change 204,379 stores.

The middle third of the bitmap at $4800..$4FFF, backed by $9E00..$A5FF, can itself contain figures. The ownership model saw 1,762 eight-pixel rows copied into the save with figure pixels, 49,315 masked stores that consulted saved figure pixels, and 2,034 restored rows carrying figure pixels. ROM replacement prints erased owned pixels in 24,365 rows. The trial retains the real bitmap operations and carries pixel ownership through both copies.

ROM printing accounts for scenery, text, shots and other glyphs. Of 748 playfield shot prints from $B04D, 392 used $9810 and 356 used $9818. All requested attribute $47. The shot changed 110 cells, including 65 yellow, 28 cyan, 12 red and five green cells. The game made 58,086 ATTR reads. Suppressing only shot colour in a parallel attribute model changed 12 readings, first at frame 5,111, address $59D7 ($47 to $45). Keep native logical attributes and implement clean scenery colours in the display copy. The first trial copied painted shot attributes. Round 2 shadows the logical values. Blank OVER glyphs also carry deliberate room colour. Two callers issued 320,958 such prints.

## Timing and display

The measurements in this section describe the first trial.

The game accepted 50,148 interrupts. There were no HALTs, self-jumps or direct frame-counter reads outside the ISR in the original trace. The 5,783 main-loop intervals had a median of five recorded frames or 306,549 T-states. The range was one to 1,330 frames, including menus and waits. The median masked draw took 39,971 T-states. The ROM BEEPER and the game's port-FE loops generate sound. No fixed per-frame work budget was demonstrated.

JNext used identical input keyed to actual updates, seed 1, and checked five game-state bytes on every update. A rearm at $A7F6 and opcode check at $A7F3 protect the probe from duplicate hits around interrupts and other paged code. The guarded pace tool came from the pixel-ownership checkout. Thirds group 20-update windows by the original's speed. The middle third is calculated from the remaining elapsed times.

| Change from original | All 240 | Quiet 80 | Middle 80 | Busy 80 | Longest IRQ gap |
|---|---:|---:|---:|---:|---:|
| Immediate sprites | −2.92% | −3.45% | −3.77% | −1.84% | 20.0 ms |
| Border DMA and sprites | −0.04% | +0.86% | −4.00% | +2.65% | 39.9 ms |
| Original | 21.518 s | 5.948 s | 7.108 s | 8.462 s | 39.9 ms |

The border build's slowest relative 20-update window was +5.05%. The allowed change is ±2% for the run and each third. Both trials met the limit of 5 ms extra IRQ gap on this run. The owner build spent 65.89% of play in turbo and sampled interrupts disabled 3.4% of the time, against 0.1% in the original. The gross update rates both rounded to 11.10/second.

A separate run on the owner renderer logged all four ROM refresh-request stores and completed presentation at $CDCE. Across 1,078 video frames there were 1,474 requests and 366 commits (16.98 commits/s). All 240 game updates requested display work. Seventy-six had no commit before the next update. The longest run was five such updates. The longest wait from the first outstanding request to a completed commit was 516.5 ms. A publication may combine several producers. This measures freshness at commit completion, independent of how long a game update takes. See owner-pace.log, freshness.json and their JNext logs in the private evidence directory.

## Renderer and remaining proof

The first trial used 17 guarded game sites covering the blitter, save and restore, four direct producers, the shot and eight candidate item callers. The ROM wrapper handles ordinary glyph overwrites. Masked figures use the bright white observed on neutral playfield cells and keep opaque black mask pixels. ROM figures use the colour requested by the native printer. There is no outline pass. The game reads bank 5. DMA presents its mirror in bank 7 and updates dirty hardware sprite tiles during a border interrupt. Startup disables DivMMC automap and hides all 128 slots. The title and directed start each passed both normal boot and NEXLOAD boot checks. Changing any one of the 17 required instructions made the builder reject the input before any bank was changed. The NXC also rejected the recording start. The pinned assembler reproduced three blocks and 16 symbols. The two Chuckie Egg canary outputs rebuilt.

## Round 2 renderer and checks

The new build keeps the game bitmap in bank 5, with a sparse shadow for the logical shot attributes. ROM figure glyphs take their requested ink. The masked art has one ink plane and one mask. Its 256-entry atlas uses the actual shifted image and mask nibbles as keys. The same address, size and shift can select different pictures in RAM at $FF58. The masked colour choice is bright white on neutral cells, with opaque black mask pixels and no outline. Eighteen of the 19 visible sources were drawn at least once entirely in bright-white cells. Source $8E40 appeared just once across bright red and white. Its intended ink remains unresolved.

Drawing runs at 28 MHz, returns the incoming speed and pays back time with the shared pace limiter. The live and saved packed pixels follow the game's bitmap copies and ROM overwrites. The shot shadow follows all eight guarded room-save writers. The ending scroll carries pixels through the game's 32-byte wrap buffer. Each changed tile uploads or hides as part of its producer. Thirty mutation checks on game instructions and five on the ROM rejected changed inputs. The assembler reproduced three blocks and 31 symbols.

| JNext phase | Keyed updates | Original seconds | Trial seconds | Difference |
|---|---:|---:|---:|---:|
| Whole run | 240 | 21.518 | 21.600 | +0.38% |
| Quiet third | 80 | 5.948 | 5.944 | −0.05% |
| Middle third | 80 | 7.108 | 7.103 | −0.08% |
| Busy third | 80 | 8.462 | 8.553 | +1.08% |

Five state bytes matched at all 240 updates. The worst 20-update window was +1.89%. The maximum interrupt gap was 39.9 ms on both sides. A batched trial passed aggregate pace but let 5,526 tile requests cross a frame boundary. The synchronous build completed all 35,940 measured tile requests, with a median wait of 0.072 ms and a maximum of 0.577 ms. There were 196 submissions whose start and finish straddled a frame counter change. The native bitmap store follows the tile update.

The original changed pixels in 15,333 of 19,340 archive plots. Of these, 3,636 changed bitmap bytes on more than one recorded frame. In free-running JNext, 892 masked plots matched by update, order and x coordinate. Both machines changed 634 of them. Relative to the start of the same update, 414 final changes fell on the original frame, 179 early and 41 late. Using the original frame edges and equalizing each update’s starting beam phase still leaves 138 plots early and 14 late. The original frame clock reconstructed all 634 measured native events. The flicker check on video frames 80 through 379 flagged two one-frame losses from the sprite layer (143 and 285), zero out-of-step frames, zero single-frame attribute changes and zero picture transients. The trial had 277 picture changes over 58 game updates, against 241 in the original.

The continuous archive differential checked all 55,747 RZX fields. All 6,912 logical screen bytes per field matched, as did all 58,086 observed game ATTR results. The clean scenery attributes differed from the native shot-painted attributes on 303 cell observations, all predicted. Across all 128 decoded hardware slots per field, the known-producer model recorded zero wrong sprite samples or stale slots. A second complete replay also matched all 288 bytes at $E300 through $E41F and all 2,048 saved bitmap bytes at every boundary. This replay imposes the native interrupt boundaries. The free-running display test above still fails.

The 50-frame keyboard and 500-frame flash replay starts had zero logical screen, display attribute, sprite-colour or stale-slot errors. All 192 keyboard ATTR results agreed. A separately seeded live tile exercised transparent, black, bright white and yellow through two inversions at all four incoming speeds. Each pass checked all 6,144 bitmap bytes, 768 attributes, 256 hardware pattern nibbles and the returned MMU and speed.

A negative control changed the atlas’s opaque white to black. The original logical screen still matched, but the hardware pattern comparison detected 5,870 wrong samples in 49 of 50 frames. On one changed masked store at $48B5, an IM 1 interrupt injected at each of 568 instruction boundaries preserved the register results, mapped pages, speed, packed pixels, hardware patterns and slots.

Both 15-minute runs reached 45,000 frames. The trial had 1,419 distinct pictures in 1,801 samples, the original 1,444. JNext found no freeze, loop or crash. The sheet shows room play, game over and restart. The evidence is in `round2-soak-sync.log` and `tmp/round2/soak-sync/sheet.png`.

The PLAYBOOK §3d review point applies. Batching and synchronous publication both miss the original frame despite their short upload times. The compact evidence is in `round2-trace.json`, `round2-pace-sync.log`, `round2-visible.json`, `round2-phase-align.json` and `round2-flicker-sync.log`. The directly invokable builder remains diagnostic. Release dispatch and the verification stamp are pending.

## Cheats and package

| Menu choice | POKE | Encounter with option off / on |
|---|---:|---|
| Infinite oxygen | 53711,42 | Oxygen 72 to 71 / stays 72 |
| Infinite ammo | 46954,42 | Ammo 72 to 71 / stays 72 |
| Start with 1000 Kredit | 54553,100 | New balance 0 / 1,000 displayed |
| Keep purchase money | 50137,42 | With 1,300 displayed, a 650 purchase leaves 650 / 1,300. The purchased inventory slot changes from 0 to 13 either way. |

The two archive patches replace a three-byte store with a same-length, same-time load. The original replay reached oxygen 157 times and ammo 176 times. The starting-money change sets the native starting balance to 100. The HUD appends one zero. The purchase change preserves the affordability check. All four default off. No archive cheat was dropped. The two money cheats were derived from this code. The [Hackers Anonymous Kosmos list](https://worldofspectrum.net/hackersanon/ha3/k01.htm) lists oxygen and ammo. First publication of the money cheats is unconfirmed.

For all 16 selections, NXC reconstruction matched all expected banks and the loading screen. Bytes taken from each reconstruction ran at four original-game encounters for 120 further frames each, totalling 64 cases and 7,680 frames. Also booted all 16 selections through the real OverSpec patch menu. Checked all 64 visible switch states, the first room in every run, and the HUD's 1,000/zero split of eight each. The sixteen choices also ran at the four captured encounters in the actual assembled Next renderer. After 7,680 free-running OverSpec frames, all sixteen purchases had put item 13 into the empty inventory slot.

## Hardware checklist

On a physical Next, open the trial with its named original file. Check the helmet picture, title tune, keyboard selection and first room. Walk across the cyan ship, fire on coloured scenery and return after a room transition. Compare a pickup, object erase, flash, death and shop purchase against the original. Record visible delays, stale tiles, beeper changes and trainer balances. Check the first launch from NextZXOS with DivMMC enabled on the machine, then confirm the game reaches IM 1 with automap off. Listen for keyboard and beeper timing during redraw and check the room scroll for tearing. Physical Next coverage is zero.

Techniques: `detect.pacing-structure`, `patch.whole-altrom-image`, `patch.pace-limiter`, `patch.attribute-shadow`, `patch.pixel-ownership`, `verify.update-locked-pace`, `verify.frame-layer-capture`. See the Kosmos record.

## Technique use

- detect.pacing-structure: used: traced the main loop, frame counter reads and port FE sound.
- patch.attribute-shadow: used: paired clean scenery attributes with the original shot values seen by gameplay.
- patch.pixel-ownership: used: shared byte ownership for ROM overwrites, with packed live and saved masked texels.
- verify.frame-layer-capture: used: found two one-frame disappearances in the synchronous trial.
- patch.xor-overlay-keep-ula: helped: preserved the logical screen while modelling the saved background.
- patch.pace-limiter: used: measured the blitter window with the shared timing code.
- verify.update-locked-pace: used: measured the two builds with input keyed to game updates.
- patch.whole-altrom-image: used: installed guarded printer and interrupt hooks in the Sinclair image.

## Lessons

- [local: Kosmos masked figures] Verified all 1,796,800 original stores against a saved-background model. Using live pixels changed 204,379.
- [local: Kosmos shot paint] Suppressing the shot's original attribute write changed 12 game reads in the archive run.
- [local: Kosmos timed mirror] The border trial differed by only 0.04% on average. Its middle and busy thirds both failed, and one pending refresh waited over half a second.
- [local: Kosmos frame deadlines] The synchronous trial met the ±2% pace gate and finished each measured tile in under 0.58 ms. Its last drawing write still missed the original frame on 220 of 634 visibly changed plots.

## Friction

- reuse: [tool asm/lib/hlib_pixel_ownership.asm] Imported the shared routine unchanged from the pixel-ownership worktree.
- retries: [local: Kosmos keyed update] A paged instruction and a repeated interrupt-boundary probe required the guarded fixture.
- environment: [none: staged media and the pinned tools were available]
- hand-rolled: [local: Kosmos directed states] The keyboard choice and flash event each needed one original state variable set.
- scratch: [local: Kosmos trace addresses] The game-specific replay, trainer and display probes remain with the private evidence.
