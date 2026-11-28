# Comando Tracer (Dinamic, 1989, Spanish)

## Next session

Stage 1 feasibility is open on branch `add-comando-tracer`, based on `e759250f`. The owner approved every moving figure, effect and pickup as a hardware sprite, with the game's colours, black lines, depth, pace and screen reads. Enhanced colours come later. There are no pending design choices.

Start with the original 48K TOSEC snapshot in `reference-local/comando_tracer`. Replay `target-play.rzx` for the boot and `comtracer.rzx` for all three planets. The work folder contains `figure_probe.py`, `ownership_cost.py`, `budget.py` and their logs. Prototype a sparse list of visible actor spans. Test the foreground at replay callback 1250 and the colour panel at 3667 and 3721. Measure the complete scene copy, figure processing and native attribute/pattern upload together. The plain trainer diagnostic is already playable.

## Intake and boot

The original dump has MD5 `61c124653c2c389fe483992517441933`. Its PC is $FDFD, SP $FFF3, IM 2, interrupts disabled. It is inside the intro with the game already resident. The archive start is 128K, bank 0 at $C000, PC $FDFD, SP $FFFB. Its MD5 is `2c5f5b7c991fe2fb6b8db3c652216153`. The archive replay ran all 71,287 frames and executed 5,623 distinct instruction addresses. The 8,001-callback survey reached all direct callers of its six leading screen writers. It counted 4,979 accepted interrupts.

Against the original, the archive start differs at 2,860 bytes in bank 5, two in bank 2 and 793 in bank 0. Of the other five banks, only bank 7 contains nonzero bytes (198). Above the tape's $5F88 load address, six initial differences fall in byte ranges decoded at executed PCs. They are the saved SP operand at $DDE8/$DDE9 and the self-written blit sizes at $DE50/$DE52/$DE69/$DE6B. All seven archive POKE sites match the original. The diagnostic boots the original dump directly. It uses the recording only for evidence.

The 79-byte tail occupies $BAB5 through $BB03. All 79 bytes were write-first on the independent 3,050-frame target recording. The archive scan found all 128 bytes of $BAB5 through $BB34 write-first in its first 2,001 callbacks. The independent recording reaches the planet map at zero-based frame 2000 and the drawing pass at 2250. Its final 49,152 RAM bytes match the input generator exactly.

The unmodified converter is a boot control. NEXLOAD changes 254 bytes in the printer buffer. At startup the diagnostic maps page 1 at $A000 and copies 256 bytes from $B397, the original dump's own $F397, to $5B00. It restores page 5 before return. Both modeled boot modes reach the saved PC with zero differences in the toolkit's checks, which exclude R and the tail itself. All 128 sprite slots start hidden. DivMMC automap starts off. The 48K game banks have zero patch sites when cheats are off. The only extra bank is the toolkit's startup bank 10.

The TOSEC TAP has six blocks. All six XOR checksums pass. The 6,912-byte loading screen begins at offset 409, MD5 `d9b47a59cff1eadc95a76034464bd8a3`. The NXC targets the snapshot, carries the screen as SCR1 and sets `build_screen=nex`. OverSpec showed the screen while patching.

## Feasibility

**Drawing order.** $C7F9 copies 1,040 upper scenery bytes, $C849 copies 130 attributes and $C7CD fills 1,040 lower scenery bytes. $CBD7 tests the attribute at $CBFE before adding a moving dot. $B755 then dispatches actors. Five CALL sites enter $B7A7 plus a fall-through for a sixth group. The game can skip a plot, and the $B828 path can advance a blink counter. Preserving the original plot keeps those effects and its read-modify-write results. Three more calls enter $B828 directly from the inventory/puzzle panel ($D5B5, $D5D6 and $D707). The complete recording executes all three. $CA51 then writes 480 foreground bytes. The bitmap and attribute copies do different jobs. A single end-of-frame copy loses their order.

**Owner and palette checks.** Over 6,501 callbacks, 567,656 masked stores claimed 2,720,614 pixels. The original stored `(old & keep) | ink`. Of the claimed pixels, 1,800,379 were opaque zero bits and 1,592,072 already had the required bit value. Inferring ownership from changed bitmap bits loses those pixels. The game's opaque paper and ink both matter.

The later foreground covered 96,416 claimed bits in 18,384 byte writes and changed 46,185 of them. The first captured example was callback 1250 at $5042. A sprite kept fully visible there would draw through the foreground. Six other attribute writer PCs changed the colours of 11,024 accumulated owned samples without redrawing those figure bytes in the same instruction. The panel draws the graphic at $839B entirely under attribute zero in this sample. Later work at $D4FD reveals some marked cells, and the stores at $D5F5/$D5F7/$D5FD/$D5FF can hide cells again. A colour captured only when the figure is drawn can therefore be wrong. The bitmap stays the game's source of truth. Preserve the original attributes for its reads, including the planet test at $D211. This diagnostic needs no separate attribute shadow.

**Timing.** The AY update writes registers at $E0F2 and waits at $E0F1. Its IM 2 path reads R. Over 307 successive early gameplay intervals, the replay accepted one interrupt per interval. At the $ABF2 update boundary the original took 117,434 to 137,424 uncontended T-states, median 136,402. The measured HALT slack ranged from 4,412 to 39,096 T-states, median 21,500. Preserve this wait, the sound update and the observed movement cadence.

**Shared renderer.** The pinned assembler built the 209-byte `owner_byte` from pixel-ownership commit `48711932`. At its native instruction clock, one eight-pixel invocation cost 602 T for transparent/unchanged, 722 T for a full clear onto blank, and 826 T for a clear onto occupied pixels or new opaque ink/paper. It can represent the masks. The literal adaptation feeding every scenery store through it costs at least 231,040 original-clock T per update for the 2,560 scenery bytes alone, even at ideal 8x speed. This exceeds all 307 whole original updates before any actor or upload.

A sparse alternative counting only nonempty actor masks still exceeds the available HALT slack in 100/307 updates at the optimistic minimum 602 T per byte. Accelerating the original actor pass at ideal 8x reduces that count to 1/307. Also accelerating scenery reduces it to 0/307 for this lower bound. That leaves a viable experiment. Page switches, actual port stalls, owner retirement, panel visibility, pattern uploads and scanout still need measuring. The shared primitive was bench-tested separately. It needs a game-specific sparse implementation for this release.

**Next design test.** Log the actor mask and source colour at draw time. Apply the observed foreground spans in copy order. Resolve deliberate panel reveals and hides when their attributes change. A separate cursor/panel display mode may keep the original ULA interface. Test repeated source images at different positions, transparent pixels, opaque black and switched-off actors. Keep bitmap reads and attribute reads identical. DMA can clear known ranges or transfer final patterns. Core-gated DDMA and a CPU/ordinary DMA route need whole-update measurements. Neither transfer engine computes the game's bitwise masks. A passing run must also show the update rate, accepted interrupts, pattern freshness and retirement, including the slowest frame.

## Trainers

| Diagnostic menu | Original to enabled | Observed effect |
|---|---|---|
| Infinite lives | $C5D9 3D to 00, $DBB0 F2 to 3A | Keeps the life counter and exits the end bonus life loop. |
| Ignore time limit | $C45B and $D727 CA to 3A | Both zero-time checks continue. The displayed clock can change. |
| Infinite energy | $C276 CD to 3A | Skips the in-play damage drain. The end bonus has its own call. |
| Keep used colours | $D789 36 to 22 | The indexed store changes into a word store to ROM $0100. The selected colour stays in inventory. |
| Use any colour | $D77E DD to FD | Compares the selected colour with itself. A wrong or empty slot can pass the puzzle check. |
| Hold to fire | $B586 CA to C3 | Holding Space can launch again after the game's cooldown, subject to its three shot slots. |

The first five are the TOSEC companion POKEs. All five are retained. The sixth was found in the weapon routine and enables the existing held-fire path without the pickup. The published list also contains the five archive groups. Prior publication of the sixth is unknown. [Hackers Anonymous](https://worldofspectrum.net/hackersanon/ha3/c01.htm)

The archive reached 406 damaging updates, 377 ready held-fire states, 72 matching colour selections, 24 mismatches, six sampled life losses (one or two lives at entry), and 144 positive-life end-bonus checks. The 64 option combinations passed nine branch tests each (576 total). Two zero-time cases and one empty-slot case were constructed from recorded states. The other six cases used captured inputs unchanged.

The package rebuilds all 64 selected bank sets byte for byte. Each was booted through modeled NEXLOAD and then played from the 48K target for 800 gameplay frames with physical keyboard inputs and normal interrupts. All 64 reached 401 frames containing the main draw call. Held Space produced one launch with stock fire and 94 with Hold to fire. The energy bar drained on 6 or 15 frames with the energy trainer off and on zero with it on. These are trainer tests on original graphics. The archive replay and these short runs do not establish full-game equivalence for converted graphics.

## Test copy and checks

The test copy is named **Comando Tracer - trainer diagnostic.nxc**. Its NEX MD5 is `1354e5bf1bd468eab9600610295b2b08`. Rebuild it with `python -m nexclash.comando_tracer ORIGINAL.z80 RELEASE.tap -o diagnostic.nxc`. The NXC uses a fresh package key on rebuild. The checked test copy and the module's rebuild produced identical NEX bytes for every selection. This module is available directly. Registering it as a supported clash fix would offer players an unfinished engine.

The 29,050-byte companion firmware assembled with pinned sjasmplus. All 64 hardware-loader menu selections in the Z80 harness emitted the exact host NEX. Selecting the original dispatched the snapshot and produced no NEX. A one-byte poked target was refused by packaging and application. A changed loading picture was refused by the builder.

OverSpec launched the NXC from its menu with six trainers off. Enter displayed the loading picture. The original intro ran, the planet selector accepted Alfard, and play was captured at scores 0, 20 and 40. Real Next hardware, sprite pixels, busy-scene flicker, room transitions, original-pace audio and a full sprite-build verification remain open.

Hardware checklist for this diagnostic and future fix

- Launch the diagnostic from the NXC menu and check the loading picture, music, fire cadence and the planet puzzle.
- For the sprite build, inspect black lines where actors cross the foreground. Confirm that the original colour panel hides and reveals used keys correctly.
- Compare movement, beeper/AY pace, bullets, death and return to the planet map. Check for stale sprites and raster tearing.

## Stage log

- 2026-11-28. Stage 0 intake and stage 1 feasibility. About 20 minutes, roughly 65 tool calls, no user rounds. Delivered a boot and trainer diagnostic. Sprite build and release verification pending.

## Lessons

- [local: the rolling foreground is emitted after the actors] A correct mask at the actor's return still leaves 46,185 changed foreground bits in this replay slice.
- [local: the colour puzzle uses attributes as visibility flags] Resolve the later cell paints before deciding whether panel marks should be visible.
- [local: this snapshot holds a second copy of the sound table] Copy it from the game bank at boot to repair the printer buffer without packaging game data.

## Friction

- reuse: [local: separate assembly benchmark] Used the pixel-ownership branch's byte routine and the pinned assembler for the timing measurement.
- retries: [local: loading in the original state] A boot comparison exposed the overwritten printer buffer. The diagnostic restores it from the player's dump.
- environment: [local: the menu stub lives in the companion checkout] The extra host menu-image check used the companion firmware. The desktop test launched the NXC directly.
- hand-rolled: [local: exact inventory and floor order] The private figure trace distinguishes actor writes, later foreground stores and cell repaints.
- scratch: [local: this game's replay inputs] The diagnostic traces, independent replay and UI scripts are in the work and game reference folders.

## Technique use

- detect.pacing-structure: used the AY wait to measure available time at the update boundary.
- pacing_census.py: helped distinguish accepted interrupts from total elapsed update time.
- patch.attribute-shadow: used its prerequisites to check which producer actually changes the attributes.
- patch.xor-overlay-keep-ula: no help as a complete renderer. The actor stores are masked and the later foreground can replace them.
