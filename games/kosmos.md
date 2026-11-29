# Kosmos (Atlantis Software, 1989)

## Next session

Stage 2 diagnostic. The owner has a playable test copy. Release registration and verification are pending. Two rendering approaches missed the pace gate. Review the results below before another implementation. First examine the wait from a completed drawing request to the next eligible interrupt and DMA commit. Measure fresh pictures independently of game-update speed.

The private evidence directory is `2026-11-02-nexclash/pilot/runs/kosmos/to-test`. It holds the raw replay counts, the probes, both pace runs and the images. The inputs named in the record are in `NEXCLASH_REFERENCE/kosmos`. Rebuild the trial from this checkout with the pinned assembler and the staged main dump.

```sh
python tools/asm2profile.py kosmos --check
python -m nexclash.kosmos "$NEXCLASH_REFERENCE/kosmos/Kosmos (1989)(Atlantis Software).z80" kosmos-trial.nex --reference "$NEXCLASH_REFERENCE/kosmos" --package "Kosmos sprite trial.nxc"
```

The NEX with the tape screen has MD5 `6eb6d6a3feac33e73a5013870feac638`. The delivered NXC is 16,959 bytes. Its nonce changes on a fresh build. Full trainer and OverSpec checks used the distributed file.

## Inputs and stage log

- Stage 0. The main TOSEC 48K snapshot has MD5 `6a31ea3298d9bd29b14220e631e60811`. The recording starts with `1f0cfabc02d5dbc6d6be1a79c54ca442`. All 15,616 bytes from $A600 through $E2FF agree. A RAM comparison found 371 differing bytes, including five title-music bytes and three pointers above $6100. The main dump already has the game loaded. Build directly from it and require it to open the patch. The archive recording and directed starts are test inputs.
- Stage 0. The tape loads and expands its picture. Executing its loader produced 6,912 bytes, MD5 `308453ff92b8636d8dd02730d8f364b0`. The trial carries this picture with build_screen=nex. OverSpec showed the helmet while patching. The standard tape start table would require 8,324 residual bytes against an 8,192-byte limit.
- Stage 1. The original recording had 55,747 input frames and 55,748 survey boundaries. It reached 17 of the 19 calls to $F8DD. The original program dispatches through HL there. A directed start from captured play with keyboard control selected exercised $BD76 13 times in 50 frames. A second with the flash event selected reached $BD24 twice in 500 frames. Each pass inverted 6,144 bitmap bytes, kept all 768 attributes, and the pair restored the full screen.
- Stage 2. Built an immediate-presentation sprite trial, then a border-DMA trial. The latter is the owner copy. Both matched the five watched game-state bytes at each of 240 keyed updates. The complete register set, RAM and display still require differential verification.
- Stages 3 through 7 remain open. No release or hardware stamp. Checkout base dfa67b63. Used the shared pixel-ownership assembly from 2c75d4e6 unchanged and adapted Heartbroken's integration at source level. Git operations that modify the checkout were outside the brief.

## Feasibility

The colour clash is visible. Of 18,478 draws with visible ink, 8,462 crossed more than one native ink colour. The masked figure plot at $E700 accounts for 19,340 calls. The independent model predicted all 1,796,800 byte stores, comprising 18,592 large plots of 24 rows by four bytes and 748 small plots of eight rows by two bytes. Nineteen sources had visible ink. Uncovered pixels come from a saved bitmap. Using the live screen there would change 204,379 stores.

The middle third of the bitmap at $4800..$4FFF, backed by $9E00..$A5FF, can itself contain figures. The ownership model saw 1,762 eight-pixel rows copied into the save with figure pixels, 49,315 masked stores that consulted saved figure pixels, and 2,034 restored rows carrying figure pixels. ROM replacement prints erased owned pixels in 24,365 rows. The trial retains the real bitmap operations and carries pixel ownership through both copies.

ROM printing accounts for scenery, text, shots and other glyphs. Of 748 playfield shot prints from $B04D, 392 used $9810 and 356 used $9818. All requested attribute $47. The shot changed 110 cells, including 65 yellow, 28 cyan, 12 red and five green cells. The game made 58,086 ATTR reads. Suppressing only shot colour in a parallel attribute model changed 12 readings, first at frame 5,111, address $59D7 ($47 to $45). Keep native logical attributes and implement clean scenery colours in the display copy. The current DMA still copies painted shot attributes. Blank OVER glyphs also carry deliberate room colour. Two callers issued 320,958 such prints.

## Timing and display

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

The 17 guarded game sites cover the blitter, save and restore, four direct producers, the shot and eight candidate item callers. The ROM wrapper handles ordinary glyph overwrites. Masked figures use the bright white observed on neutral playfield cells and keep opaque black mask pixels. ROM figures use the colour requested by the native printer. There is no outline pass. The game reads bank 5. DMA presents its mirror in bank 7 and updates dirty hardware sprite tiles during a border interrupt. Startup disables DivMMC automap and hides all 128 slots. The title and directed start each passed both normal boot and NEXLOAD boot checks. Changing any one of the 17 required instructions made the builder reject the input before any bank was changed. The NXC also rejected the recording start. The pinned assembler reproduced three blocks and 16 symbols. The two Chuckie Egg canary outputs rebuilt.

The OverSpec play capture shows the white astronaut over the cyan ship. It does not establish the palette for every masked figure. The unmodified flash has been tested, but the resulting intermediate display frames in the trial still need comparison. Other moving glyphs, pickups, effects, restored ownership and shooter colours need an independent display oracle through long play. A full replay differential, per-hook ABI and negative controls, a long soak, flicker testing and physical hardware remain open. The diagnostic builder is directly invokable. Release auto-dispatch would send players to an engine without those checks.

## Cheats and package

| Menu choice | POKE | Encounter with option off / on |
|---|---:|---|
| Infinite oxygen | 53711,42 | Oxygen 72 to 71 / stays 72 |
| Infinite ammo | 46954,42 | Ammo 72 to 71 / stays 72 |
| Start with 1000 Kredit | 54553,100 | New balance 0 / 1,000 displayed |
| Keep purchase money | 50137,42 | With 1,300 displayed, a 650 purchase leaves 650 / 1,300. The purchased inventory slot changes from 0 to 13 either way. |

The two archive patches replace a three-byte store with a same-length, same-time load. The original replay reached oxygen 157 times and ammo 176 times. The starting-money change sets the native starting balance to 100. The HUD appends one zero. The purchase change preserves the affordability check. All four default off. No archive cheat was dropped. The two money cheats were derived from this code. The [Hackers Anonymous Kosmos list](https://worldofspectrum.net/hackersanon/ha3/k01.htm) lists oxygen and ammo. First publication of the money cheats is unconfirmed.

For all 16 selections, NXC reconstruction matched all expected banks and the loading screen. Bytes taken from each reconstruction ran at four original-game encounters for 120 further frames each, totalling 64 cases and 7,680 frames. Also booted all 16 selections through the real OverSpec patch menu. Checked all 64 visible switch states, the first room in every run, and the HUD's 1,000/zero split of eight each. The shop purchase was checked at a captured native encounter.

## Hardware checklist

On a physical Next, open the trial with its named original file. Check the helmet picture, title tune, keyboard selection and first room. Walk across the cyan ship, fire on coloured scenery and return after a room transition. Compare a pickup, object erase, flash, death and shop purchase against the original. Record visible delays, stale tiles, beeper changes and trainer balances. Hardware coverage is zero.

Techniques: `detect.pacing-structure`, `patch.whole-altrom-image`, `patch.pace-limiter`, `verify.update-locked-pace`.

## Technique use

- detect.pacing-structure: used: traced the main loop, frame counter reads and port FE sound.
- patch.attribute-shadow: helped: shot suppression changes values read by gameplay.
- patch.xor-overlay-keep-ula: helped: preserved the logical screen while modelling the saved background.
- patch.pace-limiter: used: measured the blitter window with the shared timing code.
- verify.update-locked-pace: used: measured the two builds with input keyed to game updates.
- patch.whole-altrom-image: used: installed guarded printer and interrupt hooks in the Sinclair image.

## Lessons

- [local: Kosmos masked figures] Verified all 1,796,800 original stores against a saved-background model. Using live pixels changed 204,379.
- [local: Kosmos shot paint] Suppressing the shot's original attribute write changed 12 game reads in the archive run.
- [local: Kosmos timed mirror] The border trial differed by only 0.04% on average. Its middle and busy thirds both failed, and one pending refresh waited over half a second.

## Friction

- reuse: [tool asm/lib/hlib_pixel_ownership.asm] Imported the shared routine unchanged from the pixel-ownership worktree.
- retries: [local: Kosmos keyed update] A paged instruction and a repeated interrupt-boundary probe required the guarded fixture.
- environment: [none: staged media and the pinned tools were available]
- hand-rolled: [local: Kosmos directed states] The keyboard choice and flash event each needed one original state variable set.
- scratch: [local: Kosmos trace addresses] The game-specific replay, trainer and display probes remain with the private evidence.
