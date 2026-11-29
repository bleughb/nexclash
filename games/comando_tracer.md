# Comando Tracer (Dinamic, 1989, Spanish)

## Next session

1.0 is published and was played on the KS3 (good). 1.1 adds the English option (below); it is in the owner's test folder, software-checked, not yet played on a Next. Play it with English chosen on menu line 8: intro, briefing, key labels (menu option 5), the ZONE 1 card, a life lost; then Spanish and the cheats, against 1.0. Then: maintainer commit, publish 1.1. The game-over screen needs its own fix round (Open below). Enhanced colours are deferred.

## Results

The default converts the game's masked actors, shots and effects, its moving stars, and the inventory/puzzle figures to hardware sprites. The five original blitters define 105 source poses. The builder trims margins, deduplicates 114 resident actor patterns, adds one star and splits two puzzle poses into twelve independently coloured cells. It loads patterns on first use. The original routines, bitmap and attributes still drive gameplay. One moving figure takes the native ink and brightness at its playfield anchor, preserving opaque black. The puzzle takes both ink and paper from each live cell after its native reveal or hide.

The foreground at $CA51 writes 480 bytes. Its fixed spans compose to a visible window at x=16..223 and y=64..143. Whole tiles inside use their resident pattern. Tiles outside retire. A crossing tile uses precomputed occupied columns for its retained rows, then the hardware clip window. The full archive had 13,496,640 foreground bytes, 13,240,178 box rejects and 256,462 hits. Of those, 191,093 covered occupied pixels, clipping 961,091 bits. The host model matched 87,160,450 original owner, ink and paper samples. No visible gameplay pixels survived outside the window. The original HUD and displays use the live ULA. A Copper split displays bank 7 across the playfield. On the 15,000-field physical-clock route all 10,848,960 shadow writes landed outside its active raster lines.

The scenery and stars before $AC33 retain their native timing. Four archive interrupts arrived with the stack pointing into the bitmap. Moving the turbo hook after the game's DI preserved those screen reads. The shared pace window uses the measured cost of each of the five plot paths. The first bank-7 copy can start immediately while that bank is hidden. The CPU copies the fixed spans and uses ordinary pattern port writes. DDMA is unnecessary for the measured budget. No new core or DDMA requirement applies.

**ROM dependency.** The HUD routine at $C3AC uses a pseudo-random pointer into ROM. It copies three bytes at a time into the bitmap at $C41B and later reads them back. At $0B54 the 48K original gives $30, the archive's 128K ROM 1 gives $3B, and OverSpec's default Next ROM gives $3A. The release installs the Sinclair 48K ROM as read-only alternate ROM. It uses a 53-byte startup tail at $BAB5. The original trainer diagnostic retains its historical boot configuration.

| Check | Result |
|---|---|
| Native archive checkpoints | All 71,287 frames. 28,865 completed calls and 7,301,983 ordered native reads. 28,118 gameplay pictures and 195 panel publications. 29,641,822 owned hardware samples. Zero wrong masks, colours, ghosts, empty enabled slots, shadow range or register differences. |
| Retail checkpoints | All 3,050 frames. 400 completed game pictures, 405,522 owned samples and 92,216 original screen reads. The recording ends inside the next draw. |
| Continuous original versus NEX | Seed game RAM once. Feed the original port values and accepted interrupt locations. On the retail ROM the archive exercised 43,168 IRQs, 619,458 inputs, 28,118 complete gameplay pictures and 8,574,625 matching screen reads. The retail route exercised 2,646 IRQs, 311,775 inputs, 400 pictures and 1,345,093 matching screen reads. Each native ROM access matched its PC, address and byte, 1,957,551 on the archive route and 41,405 on the retail route. A separate archive-ROM twin also matched the authentic 128K recording for the full run. |
| Physical-clock play | With normal interrupts and keys, all 2,313,269 ordered screen reads in 15,000 fields matched. All 3,767 game updates returned in the same field with identical screen CRCs. 3,805,876 visible samples, zero wrong or stale pixels and zero empty slots. The original made 22,755 speaker writes, the build 22,739. The built waveform is not cycle-identical. |
| JNext pace | Beeper and AY each stayed in lockstep for 600 updates. Whole-run and all chronological and workload-sorted thirds rounded to 0.00%. Both ran at 25.00 updates/s, 25.00 IRQs/s and 39.9 ms maximum IRQ gap. AY 350 writes/s on both machines. Beeper 155 original, 154 build per second. |
| JNext flicker | 300 fields per sound mode, 150 game updates on each side. No vanished figures, out-of-step frames, attribute flashes or one-frame transients. Beeper 170/182 changed pictures, AY 185/194, build/original. |
| JNext soak | 45,000 fields (15 minutes) per machine and sound mode. Of 1,801 sampled pictures per run, beeper had 1,768/1,742 distinct pictures and AY had 1,742/1,744 (build/original). No freezes, loops or crashes. The minute-by-minute sheets show later differences in scores and menu timing under frame-timed random input. |
| Final trainer matrix | All 64 settings matched the host in the assembled 29,050-byte NXC firmware. All 64 reached Alfard in the native Next core, with 400 draw-loop fields in 800 gameplay fields each. Held fire made 1 or 94 launches and energy drained 11 or 0 times as the relevant option changed. |
| Loading and menu | The 24,358-byte NXC (MD5 `d53f3e3b71faf21573a4d36a2be3b8c6`) opened in desktop OverSpec with six trainers off. It displayed the 6,912-byte SCR1 while patching. Eight captures cover the menu, map, phase title and gameplay at scores 0 and 20. |
| Negative control | Mutating the 16 guarded sites individually was rejected. Blanking the actual resident pattern bank produced 215,715 wrong pixels in the first 1,600 archive frames. |

Techniques: `patch.pixel-ownership`, `patch.pace-limiter`, `verify.update-locked-pace`, `verify.frame-layer-capture` (docs/records/comando_tracer.json)

The independent checkpoint oracle uses original CPU mask and ink registers before each store. Its comparison includes native CPU return registers, the bitmap and attributes, the sprite slots and palettes and the shadow field. R and the undocumented MEMPTR are outside the register comparison. The uninterrupted check compares the native ROM and screen-read stream across render calls as well as gameplay pictures. Timed JNext and ordinary-interrupt OverSpec trials are separate from recording-scheduled interrupts.

Rebuild with `nexclash.py auto ORIGINAL.z80 --tape RELEASE.tap --no-record --nex -o OUT`. The snapshot is the patch target. The tape supplies the 6,912-byte SCR1 loading picture. The plain NEX MD5 is `ef30f4332766ee0f515b8cf6ad171587`, sprites `e78bdce797540da80132e2237637f38c`, and sprites with the loading picture `551208fe3ac53ddf0c33dafde4bbb5b0`. Reproduce the full software check with `selftest.py --game comando_tracer --verify --stamp` and the staged reference files. The two JNext input profiles are beside the hook profile.

## Intake and boot

The original dump has MD5 `61c124653c2c389fe483992517441933`. Its PC is $FDFD, SP $FFF3, IM 2, interrupts disabled. It is inside the intro with the game already resident. The archive start is 128K, bank 0 at $C000, PC $FDFD, SP $FFFB. Its MD5 is `2c5f5b7c991fe2fb6b8db3c652216153`. The archive replay ran all 71,287 frames and executed 5,623 distinct instruction addresses. The 8,001-callback survey reached all direct callers of its six leading screen writers. It counted 4,979 accepted interrupts.

Against the original, the archive start differs at 2,860 bytes in bank 5, two in bank 2 and 793 in bank 0. Of the other five banks, only bank 7 contains nonzero bytes (198). Above the tape's $5F88 load address, six initial differences fall in byte ranges decoded at executed PCs. They are the saved SP operand at $DDE8/$DDE9 and the self-written blit sizes at $DE50/$DE52/$DE69/$DE6B. All seven archive POKE sites match the original. The diagnostic boots the original dump directly. It uses the recording only for evidence.

The 79-byte tail occupies $BAB5 through $BB03. All 79 bytes were write-first on the independent 3,050-frame target recording. The archive scan found all 128 bytes of $BAB5 through $BB34 write-first in its first 2,001 callbacks. The independent recording reaches the planet map at zero-based frame 2000 and the drawing pass at 2250. Its final 49,152 RAM bytes match the input generator exactly.

The unmodified converter is a boot control. NEXLOAD changes 254 bytes in the printer buffer. At startup the diagnostic maps page 1 at $A000 and copies 256 bytes from $B397, the original dump's own $F397, to $5B00. It restores page 5 before return. Both modeled boot modes reach the saved PC with zero differences in the toolkit's checks, which exclude R and the tail itself. All 128 sprite slots start hidden. DivMMC automap starts off. The 48K game banks have zero patch sites when cheats are off. The only extra bank is the toolkit's startup bank 10.

The TOSEC TAP has six blocks. All six XOR checksums pass. The 6,912-byte loading screen begins at offset 409, MD5 `d9b47a59cff1eadc95a76034464bd8a3`. The NXC targets the snapshot, carries the screen as SCR1 and sets `build_screen=nex`. OverSpec showed the screen while patching.

## Stage 1 feasibility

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

## Stage 1 diagnostic test copy and checks

The test copy is named **Comando Tracer - trainer diagnostic.nxc**. Its NEX MD5 is `1354e5bf1bd468eab9600610295b2b08`. Rebuild it with `python -m nexclash.comando_tracer ORIGINAL.z80 RELEASE.tap -o diagnostic.nxc`. The NXC uses a fresh package key on rebuild. The checked test copy and the module's rebuild produced identical NEX bytes for every selection. This module is available directly. Registering it as a supported clash fix would offer players an unfinished engine.

The 29,050-byte companion firmware assembled with pinned sjasmplus. All 64 hardware-loader menu selections in the Z80 harness emitted the exact host NEX. Selecting the original dispatched the snapshot and produced no NEX. A one-byte poked target was refused by packaging and application. A changed loading picture was refused by the builder.

OverSpec launched the NXC from its menu with six trainers off. Enter displayed the loading picture. The original intro ran, the planet selector accepted Alfard, and play was captured at scores 0, 20 and 40. Real Next hardware, sprite pixels, busy-scene flicker, room transitions, original-pace audio and a full sprite-build verification remain open.

Hardware checklist for this diagnostic and future fix

- Launch the diagnostic from the NXC menu and check the loading picture, music, fire cadence and the planet puzzle.
- For the sprite build, inspect black lines where actors cross the foreground. Confirm that the original colour panel hides and reveals used keys correctly.
- Compare movement, beeper/AY pace, bullets, death and return to the planet map. Check for stale sprites and raster tearing.

## English language option (1.1)

The TOSEC English release (The Last Commando, Summit Software, 1992, `.tzx`) was sim-loaded and compared with the Spanish tape. Loader code, loading picture, fonts, code and graphics are identical. Only the BASIC loader and 526 bytes of the main block differ, all text and the same length as the Spanish, in 14 ranges: menu words and key labels ($CEA8-$CF6C), the phase title word ($D423, FASE becomes ZONE), the closing message ($DAFB, CONTINUARA becomes WE SEE YOU), intro title and credits ($E2F0, $E31F), the briefing ($E603-$E7C0). GAME OVER and the planet names are English in both. None of the text is on the snapshot's first screen, so nothing is redrawn.

The set replaces the bytes in place: no relocation, no hook site touched (bank 0 only), logic unchanged. The profile holds ranges and hashes, not text; `nexclash/comando_tracer_english.py` reads the staged English tape, refuses one that differs outside the ranges, and `package()` makes the `.nxc` (Spanish stays the default). The release text is kept, typos included (THROUGHT, YOURSDELF); correcting it is the owner's call.

| Check | Result |
|---|---|
| English off | The 1.1 patch with English off gives the 1.0 sprites and loading NEX (MD5 `551208fe3ac53ddf0c33dafde4bbb5b0`) byte for byte. |
| Rebuild | 2 languages x 64 cheat settings, 128 builds, each exact. English differs from Spanish in the same 526 bank 0 bytes for every setting. The nxc loader's Z80 harness was not run (no z80 package here). |
| RAM lockstep | Spanish and English builds, one OverSpec core each, same keys, 3,050 frames, 48K compared every frame: map, title card and play (1,050 frames) differ only in the 526 text bytes and the title card's screen; in the intro (frames 505 to 1699) the text printers' own variables and stack residue (44 bytes) differ. |
| JNext pace | 600 updates per sound mode, English build against the 1.0 build: state equal at every update, 0.00% whole run and every third, 25.00 updates/s, longest IRQ gap 39.9 ms on both; beeper 154 and AY 350 writes/s on both. |
| Sprites, text on both sides | Route recorded from the Spanish dump with the English text (3,050 frames; map 2000, play 2250, as Spanish). 400 pictures, 405,522 sprite samples, 92,216 native screen reads: zero wrong masks, colours, ghosts, empty slots or register differences. Continuous replay: 2,646 IRQs, 374,924 inputs, 1,339,780 screen reads, 41,405 ROM reads, zero errors. |
| OverSpec | Menu line 8 English: intro title and credits, briefing, game menu, key labels, ZONE 1 card and play in English (test copy captures 01-11). Game over: see Open. |

Rebuild: `python -m nexclash.comando_tracer_english SNAPSHOT SPANISH.tzx ENGLISH.tzx BASE.nex -o ENGLISH.nex` (base = the 1.0 sprites build). The checks are in the run folder, `en/`. The set is outside the record's build stamp: the clash fix is unchanged.

Open: a Next play of 1.1; the closing message needs the game finished, so it was shown in a constructed state only; the typos. 1.0 problem found here, text-independent: at game over the original draws the GAME OVER box, then the high-score table, inside the playfield window; the Copper split shows the bank 7 scenery there, so OverSpec shows the old scenery with only the table's header and last line, in Spanish too (captures 12, 13, 16). Needs its own fix round.

## Stage log

- 2026-11-29. 1.1 English option: tapes compared, text set in place, 128 settings rebuilt, JNext pace and the replays checked with English on both sides, OverSpec captures. Test copy delivered; Next play pending.

- 2026-11-28. Stage 2 and 3. Sparse rendering, 48K ROM correction, independent native pixels and continuous screen reads, both sound modes, packager and menu checks. Physical Next test pending.

- 2026-11-28. Stage 0 intake and stage 1 feasibility. About 20 minutes, roughly 65 tool calls, no user rounds. Delivered a boot and trainer diagnostic. Sprite build and release verification pending.

## Lessons

- [local: a language release may differ only in text] Diff the tapes' main blocks and sim-loaded memory before planning relocation: here 526 same-length text bytes, so the option is a byte replacement.
- [local: prove a text option against an original that has the text] Record the route from the Spanish dump with the English text set and run the unchanged verifiers on that pair.
- [local: text printers keep their own scratch] A whole-RAM lockstep between languages differs in the intro printer's variables and stack residue; compare by phase (map, title card, play).
- [local: ROM bytes are game graphics] The pseudo-random HUD source can expose a ROM change before the first actor is drawn. Compare the first mismatching screen read through to the store and its ROM source.
- [local: the renderer starts after DI] An interrupt can push its return address into the native bitmap while SP is borrowed. Leave the interruptible scenery path at native speed.

- [local: the rolling foreground is emitted after the actors] A correct mask at the actor's return still leaves 46,185 changed foreground bits in this replay slice.
- [local: the colour puzzle uses attributes as visibility flags] Resolve the later cell paints before deciding whether panel marks should be visible.
- [local: this snapshot holds a second copy of the sound table] Copy it from the game bank at boot to repair the printer buffer without packaging game data.

## Friction

- environment: [local: the nxc loader harness needs the z80 package] It was missing here, so the 128 settings were rebuilt on the host and the loader was exercised in OverSpec.
- scratch: [local: the English checks] They are in the run folder, en/.
- retries: [local: beeper timing] Identical movement rates can hide an audible timing difference. Counting the native speaker writes exposed it.

- reuse: [local: separate assembly benchmark] Used the pixel-ownership branch's byte routine and the pinned assembler for the timing measurement.
- retries: [local: loading in the original state] A boot comparison exposed the overwritten printer buffer. The diagnostic restores it from the player's dump.
- environment: [local: the menu stub lives in the companion checkout] The extra host menu-image check used the companion firmware. The desktop test launched the NXC directly.
- hand-rolled: [local: exact inventory and floor order] The private figure trace distinguishes actor writes, later foreground stores and cell repaints.
- scratch: [local: this game's replay inputs] The diagnostic traces, independent replay and UI scripts are in the work and game reference folders.

## Technique use

- verify.update-locked-pace: used for the English build against 1.0, both sound modes, 600 updates.
- patch.pace-limiter: used the shared assembly to hold the five plot classes to their measured native costs.
- verify.update-locked-pace: used both sound modes in JNext.
- verify.frame-layer-capture: used 300 video fields per sound mode.

- detect.pacing-structure: used the AY wait to measure available time at the update boundary.
- pacing_census.py: helped distinguish accepted interrupts from total elapsed update time.
- patch.attribute-shadow: used its prerequisites to check which producer actually changes the attributes.
- patch.xor-overlay-keep-ula: no help as a complete renderer. The actor stores are masked and the later foreground can replace them.
