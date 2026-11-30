# Batman (Ocean, 1986, 48K)

## Next session

The owner played 1.2 on his Next and reported good results. Batman 1.3 adds the approved painting for enemies, equipment, Batcraft parts and room fixtures. Open the 1.3 test NXC with Next compatibility on and press 4 for Enhanced colours. The next hardware check is the new painting in play.

## Intake and build target

- The Ocean archive snapshot starts at the joystick selection screen, PC 0xFFFF, SP 0xFFE8, IM 2, interrupts disabled. Its MD5 is `af9f1a6fb79c47bdf9a3ac15a5fef9c7`. On Sinclair hardware the ROM bytes at 0x39FF and 0x3A00 are FF, yielding vector 0xFFFF.
- `batman1.rzx` is the isometric game. Its 48K start has MD5 `9730b0dd1ac81ed2aa18545e921547cf`. All 109,603 frames replay. The recorded start and player target differ in 540 RAM bytes, BC' and R. Substituting the target under the archive inputs desynchronises at frame 34,729 with 9 unused port reads. Keep each recording paired with its own start.
- The 128K `batman.rzx` replays 50,443 frames and shows a side-scrolling game. The survey accepts its 128K start and analyses 401 frame boundaries. `BATMANPUAJ.RZX` replays 10,021 frames and identifies itself as the 1989 PUAJ Edition. Neither has the three Ocean routine signatures at the sampled addresses. A fresh 1,197-frame scripted recording from the Ocean target reached 154 redraws and 130 player updates.
- The 1.0 snapshot package took the Ocean archive snapshot directly. The Ocean TAP has six blocks with valid XOR checksums. Its 6,912-byte loading screen starts at offset 111, MD5 `8605b0815d9a3378997df5df8ba843e5`. SCR1 and `build_screen=nex` display it while patching. Pressing Enter adds no timed screen hold.

## Display decisions

Batman and the scenery use the same ink on black. In the first room that ink is white. Other rooms can choose another ink. Overlap within the room causes no attribute clash, so the default uses the original ULA drawing, including the HUD, black detail and foreground masks. The boot uses the toolkit's normal 50 Hz, 3.5 MHz start, DivMMC automap off and the sprite layer disabled. The game uses zero hardware sprites. Both cheats default off.

## Feasibility

The Head Over Heels original build keeps its original display. Its Enhanced engine produces a Layer 2 image. Its copy, edge and render-begin counterparts in Batman ran 67,200, 400 and 56,600 times. It supplies no per-object sprite owner or lifetime at the final copy.

Batman draws a dirty rectangle at 0x8D35. Five CALLs to 0x8D9D walk draw lists. A node at 0x8DAA supplies an object, and 0x8E1D dispatches a clipped fragment to one of twelve masked blitters. Alternate BC points into 0xA000, alternate DE to ink and alternate HL to mask. Rows advance six bytes with eight-bit wrap of the destination low byte. The width is one to five bytes. Each byte becomes `(old & mask) | ink`. The copier at 0x82EA has separate room and UI callers. The original game keeps every one of these writes.

- **Plotter coverage.** The full recording reaches all five list CALLs, all twelve inner loops and all three direct CALLs to 0x8D24. It tests 1,006,286 objects for intersection and dispatches 228,285 visible fragments. All 228,285 return checks pass, covering 10,558,519 destination bytes. The 2,001-boundary survey's nine warnings concern one attribute-fill caller and eight callers of the text/HUD routine. The full object census is separate from that short survey.
- **Depth.** Player links 0x8F1A and 0x8F2C account for 53,166 fragments, one to 24 rows high. Later draws cover 1,749,117 player pixel samples. Putting the uncut player in front gives 907,888 visibly wrong samples. Testing whether the final bitmap bit equals the player's bit falsely assigns 841,229 covered samples to Batman. Clipping the two player nodes on every later opaque write gives zero wrong ink bits in 9,594,321 visible player samples. Of those, 6,006,914 are opaque black. These counts include repeated redraws.
- **Object identity.** The full run uses 67 node addresses and 90 graphic IDs. One node draws 51 IDs over time. Comparing drawable nodes with the game's scheduled-update list at rectangle entry misses 2,334 player dispatches. Twelve non-player graphic IDs appear both inside and outside that list. Graphic ID 52 matches the pickup lookup and also has four drawings outside the update list. Membership alone cannot select every required figure.
- **Pace.** The game polls 0x6592 at 0x663E and reloads it with four. The short archive survey accepted 2,000 interrupts. In a 400-frame cut beginning at frame 1,500, 0x8DAE took 35.9% of measured time, with 3,455 calls, 597 T median, 23,246 T maximum and up to 57 calls per frame. One call was still running at the cut boundary. Most calls only test intersection. No measured budget yet covers pattern generation, transfer and commit for the busiest affected scene.
- **DMA.** The ink, opaque black and ownership operations above require per-bit work. Byte-copy DMA or DDMA can move completed patterns. Measure complete uploads, update order, interrupt and sound timing with the CPU fallback before selecting a core-gated DDMA route.

For Enhanced, maintain per-object visibility through later draws, identify each moving figure and retire stale sprites when nodes are reused. The checked player clipping rule gives a reference for the later colour and depth work.

## Plain reference and checks

`python -m nexclash.batman --plain SOURCE.z80 OUTPUT.nex` builds the original picture from either supported start. The normal converter refuses an automatic tail with SP in the top 16K. The reference reuses the toolkit's Sinclair alt-ROM bootstrap, restores the NEXLOAD printer buffer and puts all 53 temporary tail bytes at 0x7BFF back before PC 0xFFFF. DivMMC automap is off.

Batman reads ROM byte 2 at 0x96E8 and 0x96EB when the object link is zero. It holds 0x11 in the 48K ROM and 0x01 in the supplied Next ROM. With the Next ROM, the target replay first diverged at sample 663, with main RAM different at 110 samples and registers at 446. Restoring the Sinclair ROM and tail gives the results below.

| Start | Plain NEX MD5 | Input frames | Frame-boundary samples | RAM or register differences |
|---|---|---:|---:|---:|
| Ocean archive | `0d606cdd8fddf6d61e7bc5add1c6d0cf` | 1,197 | 1,198 | 0 |
| Archive replay | `63fe4b4ff42c761f94ac1913fb9e30a7` | 109,603 | 109,604 | 0 |

Both starts pass simulated boot with and without NEXLOAD workspace corruption. All 49,152 game RAM bytes compare, including the tail. R is 20 for the target and 105 for the archive replay. The frame check supplies the modeled post-boot memory and registers to 48K replay. It compares a digest of all game RAM and 27 register fields (including PC and R) at each boundary. Flipping one byte of the NEX's saved tail makes the boot check identify the incorrect byte at 0x7BFF. Native pace, audio and hardware behaviour remain open.

## Cheats and package

The Ocean POK contains 34 entries at 30 addresses. Each ran separately from the player target through the same 1,197-frame script. All 34 reached room drawing and the player update, and eight changed the final screen. Two had their advertised effects confirmed in a separate hazard test. The menu offers those two.

| Trainer | Instruction change | In-play result |
|---|---|---|
| Infinite lives | 36798, change the operand of `SUB 1` to 0 | Death still runs. The BCD count stays at ten instead of dropping to nine. |
| Immunity | 39908, change `RET NZ` to `RET` | The tested enemy contact leaves the death timer at zero. |

All four combinations ran from the same recorded collision for 200 frames each. Without Immunity, 122 frames had a nonzero death timer, peaking at 12. With Immunity the timer stayed zero throughout. Three captured death paths and three captured damage paths also confirmed the chosen instruction effects.

The second Infinite Lives entry at 36797 changes an opcode and consumes later instructions as an operand. The alternate immunity at 39915 still enters the sound path. Startup resets the proposed inventory, bonus counters and life count. Five display cheats change the picture. The remaining movement, bonus, interaction and sound entries need their own event tests. The pilot report lists all 34 dispositions.

The original snapshot NXC was 22,564 bytes, MD5 `fee8e3c65d2e5296dd86357616042f62`. The new tape NXC keeps the same 105,728-byte default NEX, MD5 `b09d9c7fa45c4a25df8102c73dbbc780`. The four trainer combinations change 0, 1, 1 or 2 bytes. The highest bank is 47.

### Tape test copy

The player supplies `Batman (1986)(Ocean)[48-128K].tap`, MD5 `371a3d3745f88359e7ac2d712837b591`. TAP1 has 1,382 copies taking 44,976 bytes from six blocks. The rest of the 49,152-byte game RAM starts as zero. There are zero TAP1 literal sites and zero NEX construction sites in game banks 5, 2 and 0. The loader displays bytes 111 through 7022 of the tape on Enter. The owner's 27,224-byte NXC has MD5 `09aa45e822f96c4d3de15aaa569559e7`. The packager varies its key and nonce on each run.

Build with the record's snapshot staged under the name `Batman.z80`. Use the pinned Python and ZX0 environment.

```sh
python nexclash.py auto Batman.z80 --tape "$TAPE" --no-record --no-nxc -o build
python -m nexclash.batman --tape-patch "$TAPE" Batman.z80 build/Batman_loading.nex build/Batman.nxc
```

### Enhanced renderer

The four source tables hold 90 whole graphics. The painter undoes their stored orientation, keeps mask holes clear and gives opaque black its own index. Batman's two draw nodes use the two halves of one painted frame. The 151 rooms have distinct sets of three material shades. The 336 by 348 painting sheet has 31 top-row swatches and 45,680 editable pixels. Reading back an untouched sheet reproduces the development NEX exactly. Changing one ink pixel changes two bytes in bank 21, one per orientation.

The hook expands a wall row before its first masked plot. At the final copy it expands any untouched row directly to Layer 2. It follows all five lists through the dispatch at 0x8E1D. The source row, crop, shift and mirror select paint from the atlas. LDIX skips holes and writes every opaque pixel in list order. Generated pillars use both live game planes. The final copy takes the rectangle to Layer 2. UI copies clear their rectangles to transparency. The bitmap clear also clears Layer 2. While MMU0 holds paint, the private IM 2 vector calls the original interrupt handler at 3.5 MHz. The hook restores the original vector and CPU speed on return.

The game toggles three bytes of boot graphic 0x17 at 0x67B3. A second painted frame accounts for those changes in both orientations. The hook reads the live boot byte at 0xCAC5 when it draws each fragment. On the archive recording, the rendering check covered 109,603 frames, 118 rooms, 191 room changes and all 90 graphics. The original masks and drawing order gave the expected paint on all 57,162,704 room pixels and 1,071,232 UI pixels checked. Using the resting boot throughout would give 2,538 wrong visible pixel writes. A continuous OverSpec run supplied each input on its recorded port read. All 23,115 native Layer 2 and ULA screens matched the expected bytes at update entry.

The stock bootstrap and title run before the first Enhanced room hook. This preserves the title keyboard-poll count and both RNG words. A hardware timer measures the drawing work. Each rectangle waits against the original game work and the ULA copy cost. The original four-tick counter at 0x6592 and its polling loop at 0x663E run at stock speed.

Round 3 reproduced all 50 earlier walk discrepancies. The original interrupt handler ran at 3.5 MHz. Both builds missed the same two video pulses and reached the four-tick poll with zero in the counter at all 50 discrepancies. They reached it at different points in the video frame. The updated renderer delays wall expansion, looks up room materials directly and measures private interrupt overhead separately from the game ISR. It executes most ULA transfers at stock speed. When paint runs late, it can use the original transfer time to complete both outputs.

The renderer installs the IM 2 vector before increasing CPU speed. The full-room sweep retains stock-speed ULA writes. The renderer identifies that sweep by its caller at 0x671F. Two runs from the player target had exactly the original 585 entry frames, 584 intervals and 585 positions. All 3,005 observed game interrupts ran at 3.5 MHz. The two absent pulses, video frames 2,356 and 2,358, were the same in all three traces.

The archive start exercises a different route. After update 494, the original and Enhanced reach the four-tick poll on opposite sides of an interrupt. On the next pass they reach it with counter values one and zero. The first different interval ends at update 496. Joystick read 102,254 at PC 0x688C arrives before the scheduled change in Enhanced and after it in the original. At update 1,440 the original position is (46, 11, 186), against (47, 11, 186) in Enhanced. With input supplied on each recorded port read, all 23,115 native screens still match. With deliberate waits bypassed, 1,054 of 63,620 drawing calls and four complete update workloads exceed the original rendering time. The largest workload excess is 388,572 master ticks. This elapsed-time test measured when a device change crossed a game poll. The release pace check compares like work with input keyed to updates.

The round 4 prototype runs the normal room wall at stock speed, fences the HUD copy and retries a timer read if a game interrupt ran between its samples. Build it with `python tools/prototypes/batman_pace.py SOURCE.z80 OUTPUT.nex`. The optional `--painted` and `--layout` arguments use the normal owner-art pipeline. The released profile and the default Enhanced build still use the round 3 hook.

For the elapsed-time test, the stock machine dates controller transitions at the midpoint between the last old sample and first new sample on each row. A second stock run and each candidate receive only these timed device changes. Accumulate the actual length of each completed video frame and timestamp each IN at its bus read. The initial video mode change makes multiplying the frame index by the current length skip 47,104 master ticks. Run through the final stock IN at 61,281,068,024 ticks. The stock control reproduces all 818,087 recorded controller samples and all 23,115 positions.

In the pacing prototype, the interrupt in frame 2,818 sees the old counter before the reload, as on stock. After update 949 the prototype reaches the poll 7,947 master ticks early. Both machines store four before the interrupt in frame 4,928. Stock takes it before entering update 950, the prototype afterwards. The first full keyboard-port difference is the EAR bit at sample 92,841. The first changed controller level is joystick sample 163,202 in room 0x1130. The first changed position is update 8,216. Every one of the 23,115 update-entry pictures still matches with recorded read order.

```sh
python tools/asm2profile.py batman
python -m nexclash.batman_layer2 Batman.z80 trial.nex --sheet artwork
python -m nexclash.batman_layer2 Batman.z80 corrected.nex --painted returned.png --layout artwork/Batman_PAINTING_SPRITES_layout.json
```

## Batman 1.2 release checks

The approved input patch is the 27,224-byte tape package above. The upgrade retains its target, trainer blocks, default NEX, loading screen and Next compatibility label. It adds one SET3 and sets INF1 version 1.2. The resulting Batman.nxc is 60,262 bytes, MD5 `c6733ce697a0374d9e78414c51f6f4b1`. The painted NEX is `fb765ffe9577b778cd31f20fa3f35c28`. With the loading screen it is `e93a7c2baec03d320e09d3447dfbfc7f`.

JNext 1.3.5, seed 1, docs/profiles/batman_play.json, 600 update intervals. The checkout renderer's pace penalty was -0.00114% overall, -0.00348% in the quiet third, +0.00006% in the busy third and +0.00061% in the worst 20-update window. All 601 room and XYZ samples matched. The maximum interrupt gap was 19.971 ms against 19.973 ms in the original. The pair with loading screens gave the same measurements. Both 600-update Kempston runs (seeds 1 and 2) also passed. No limiter change was needed.

A separate OverSpec replay supplied inputs in archive read order and summed the actual frame lengths. Across 23,115 matching positions, elapsed time differed by +0.00645%. Its largest 20-update window (9001 to 9020) took 1.77716 s against 1.73722 s, or +2.299%. Enhanced entered that window two video frames earlier and left it in the same video frame as the original. The documented release gate above uses input keyed to updates.

Three 15-minute Enhanced soaks completed without a freeze, loop or crash. The keyboard run reached play and the menus. The Kempston run sampled 1,307 distinct Enhanced pictures and 1,372 original pictures out of 1,801 each. With the loading screens and restart keys, seed 2 reached frame 45,000 in both looks (1,338 and 1,361 pictures). Enhanced was in play at the last minute sample. The original logged one repeated keyboard sequence and two in its four-tick wait during the restart test.

The 300-frame flicker run (1500-1799) found zero out-of-step frames, vanished figures, one-frame attribute changes or picture transients. Enhanced changed the picture 63 times in 75 updates, the original 66 times. Batman uses Layer 2 and the ULA. The full update-picture comparison covers the painted layer separately.

The two reference .pictures files contain one SHA-256 per update from the independent mask-and-draw-order painter. Each hash covers the enable flag, 32 palette entries (zero while disabled), 49,152 Layer 2 bytes and 6,912 ULA bytes. The verification runs the assembled NEX in the OverSpec core. It compares each recorded input port and PC, checks the room and XYZ position at update entry, and requires each reference picture to match. The short recording has 132,074 inputs and 130 pictures. The archive has 818,087 inputs and 23,115 pictures. Changing one Enhanced palette byte fails at the first player picture.

For full verification, compile the native probe against OverSpec's classic core, using a C compiler and OpenSSL's libcrypto. Put the resulting batman-replay executable on PATH. Stage the owner's painting and layout and the reference .pictures files named by the record beside the snapshot and corresponding recordings. A normal build reads the painting beside the snapshot. The menu package uses the approved NXC as its base.

```sh
cc -O3 -I"$OVERSPEC_CLASSIC" tools/probes/batman_replay.c -lcrypto -lm -o "$PROBE_BIN/batman-replay"
PATH="$PROBE_BIN:$PATH" python selftest.py --game batman --verify --stamp
python -m nexclash.batman --upgrade "$APPROVED_NXC" "$TAPE" Batman.z80 build/Batman_enhanced_loading.nex Batman.nxc
```

The assembled NXC loader on a simulated 1 MB Next produced the expected files for all 16 combinations of both trainers, Enhanced and Next compatibility. OverSpec opened the 1.2 NXC from its menu for all eight colour and trainer combinations with compatibility on. The Ocean loading picture and four rooms were captured in both looks.

## Batman 1.3 release checks

The cleaned sheet has SHA-256 `7def812f6c5142979157f6f1c308667d6feb60cc324b39d9f292d29ffc61099e`. The record stages it as `Batman_PAINTING_SPRITES.png` from `batman/1.3/doorways/`, which also holds both picture references. Use the build commands above, the 1.2 layout and the approved tape NXC.

In room 8A40, three limestone tones follow the faces and inner edges of arches 0A and 0B. Beam 5F uses the same stone. The cleanup covers 14 doorway pictures and 16 other room pieces. All 45,680 opaque pixels imported exactly. The 8,509 source pixels changed from the first 1.3 painting account for all 17,018 changed bytes in each Enhanced NEX, one per orientation.

| 1.3 doorway cleanup output | MD5 |
|---|---|
| Enhanced NEX | `3608b680e7dd95453e2734b2b3337377` |
| Enhanced NEX with loading picture | `3382e888d7047f2d31927cdf80e69256` |
| Batman.nxc, 64,156 bytes | `27f55b303691df7dffddb51564afbb25` |

All 16 loader selections rebuilt. Seven OverSpec rooms matched 27,566 opaque pixels on 48 complete placements. Equipment 32 in A740 and bench 59 in 5C60 showed all 33 owner edits. The registered play-test crop traced every changed pixel to the arches. Room 8940 showed both pieces in both orientations.

The independent painter found zero wrong or stale pixels across 118 archive rooms and all 90 graphics. Both recordings check pictures and positions at all 23,245 updates. The 300-frame flicker check found zero transients, vanished figures, attribute reversals or out-of-step frames.

## Hardware checklist and open work

On a physical Next, open the NXC with both cheats off. Check the loading picture and the switch to the keyboard menu. Walk behind scenery, pick up an item, change rooms and restart. Compare busy-room pace and beeper sound with the Spectrum game. Try a contact with each cheat alone and both together. Record the board, core and NextZXOS version with the results. Full-game completion, physical loader behaviour and native audio timing are open.

Techniques: `patch.whole-altrom-image`, `patch.loader-screen-from-game-file`, `detect.buffer-layout-producer`, `detect.tracked-unit`, `detect.drawing-parameters`. The build recipe is in `docs/records/batman.json`.

## Technique use

- patch.whole-altrom-image: used to supply the Sinclair ROM byte read through a null object link.
- patch.loader-screen-from-game-file: helped select the SCR1 route for the snapshot target.
- detect.buffer-layout-producer: helped trace the screen copy to the six-byte-stride rectangle and its writers.
- detect.tracked-unit: helped distinguish player fragments, object links and reused node addresses.
- verify.update-locked-pace: used to compare the time for the same 600 updates and the longest interrupt gap.
- verify.frame-layer-capture: used to check 300 consecutive video frames for transient changes.
- detect.drawing-parameters: helped verify register, mask, ink, width and row-wrap assumptions on actual returns.

## Lessons

- [local: Batman drawing order] A black pixel can belong to the player or to a later object. Colour equality lost the distinction 841,229 times.
- [local: Batman object lists] The two player links can be drawn when absent from the scheduled-update list. Room art and pickups also reuse graphic IDs.
- [local: Batman empty object link] A null link leads the geometry routine to byte 2 of the Sinclair ROM. Restoring all RAM at entry alone did not reproduce play.
- [local: Batman paint paging] IM 2 reads a pointer through 0x39FF. A JR at 0xFFFF then fetches its displacement from 0x0000. Both reads matter while paging artwork.
- [local: Batman moving boot] Routine 0x67B3 toggles three bitmap bytes starting at 0xCAC5. Recheck the live source after the start when painting animated graphics.

- [local: Batman pace] A timed joystick edge can move across a poll in a long replay. Use the update-locked gate for speed and the recorded port order for picture verification.

## Friction

- reuse: [local: Batman renderer] Reused the existing plain bootstrap and kept the masked-plot measurements in the Batman module.
- retries: [local: Batman menu state] Replaying archive input from the player's snapshot failed late. A separate scripted run covers that exact start.
- environment: [none: the supplied interpreter, emulator and private staging paths sufficed]
- hand-rolled: [local: Batman depth] A per-bit player owner model measures black-on-black occlusion independently of final ink.
- scratch: [local: Batman diagnostic evidence] Raw captures, trainer branches and work probes stay in the pilot directory. The reproducible plot check is in the repository.

## Stage log

- 2026-11-28, stages 0 and 1. Compared the Head Over Heels renderer and boot restoration and delivered the plain diagnostic.
- 2026-11-28, stages 2 and 3. Stamped the original-display 1.0 package after both recordings and the 371-second ROM audit passed. Delivered four captures.
- 2026-11-28, tape and Enhanced trials. Verified tape reconstruction, animated boot painting and all 584 walk intervals. Traced the archive timing differences with elapsed-time and recorded-read inputs.
- 2026-11-28, 1.2. Stamped the painted renderer after the pace, soak, flicker, full replay and ROM checks. Delivered the patch, tape, 12 captures, artwork and player instructions. The owner played this version on his Next and reported good results.
- 2026-11-29, 1.3. Verified and stamped all four outputs. Delivered the approved painting from the same tape package, with the menu, loading picture and six room captures for hardware review.
- 2026-11-29, 1.3 doorway cleanup. Repainted the starting-room arches and related room pieces after the owner’s OverSpec play test. Preserved all 33 edits to the equipment and bench.
