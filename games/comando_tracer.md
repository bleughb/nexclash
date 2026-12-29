# Comando Tracer (Dinamic, 1989, Spanish)

## Next session

1.0 is published and was played on the KS3 (good). 1.1 = 1.0 + the English option + the game-over and planet-end screens (sections below); it is in the owner's test folder, software-checked, not yet played on a Next. Play it with English chosen on menu line 8: intro, briefing, key labels (menu option 5), the ZONE 1 card; lose the last life and watch the GAME OVER box (30 s), the score table (30 s), the menu and a second game; finish a planet if you can (fade, bonus, starburst, map); then Spanish and the cheats, against 1.0. Then: maintainer commit (with the new reference recording `gameover-play.rzx` into specnext), publish 1.1. Enhanced colours are deferred.

## Results

The default converts the game's masked actors, shots and effects, its moving stars, and the inventory/puzzle figures to hardware sprites. The five original blitters define 105 source poses. The builder trims margins, deduplicates 114 resident actor patterns, adds one star and splits two puzzle poses into twelve independently coloured cells. It loads patterns on first use. The original routines, bitmap and attributes still drive gameplay. One moving figure takes the native ink and brightness at its playfield anchor, preserving opaque black. The puzzle takes both ink and paper from each live cell after its native reveal or hide.

The foreground at $CA51 writes 480 bytes. Its fixed spans compose to a visible window at x=16..223 and y=64..143. Whole tiles inside use their resident pattern. Tiles outside retire. A crossing tile uses precomputed occupied columns for its retained rows, then the hardware clip window. The full archive had 13,496,640 foreground bytes, 13,240,178 box rejects and 256,462 hits. Of those, 191,093 covered occupied pixels, clipping 961,091 bits. The host model matched 87,160,450 original owner, ink and paper samples. No visible gameplay pixels survived outside the window. The original HUD and displays use the live ULA. A Copper split displays bank 7 across the playfield. On the 15,000-field physical-clock route all 10,848,960 shadow writes landed outside its active raster lines.

The scenery and stars before $AC33 keep their native timing (four archive interrupts arrived with the stack in the bitmap; the turbo hook starts after the game's DI). The pace window uses the measured cost of each of the five plot paths. The first bank-7 copy can start at once while that bank is hidden. The CPU copies the spans and writes patterns through the port; DDMA is not needed, no new core requirement.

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

The checkpoint oracle takes the original CPU's mask and ink registers before each store and compares return registers (not R or MEMPTR), bitmap, attributes, sprite slots, palettes and the shadow field. The uninterrupted check compares the ROM and screen-read stream across render calls and, since 1.1, the shown picture outside the gameplay draw.

Rebuild with `nexclash.py auto ORIGINAL.z80 --tape RELEASE.tap --no-record --nex -o OUT`. The snapshot is the patch target. The tape supplies the 6,912-byte SCR1 loading picture. The plain NEX MD5 is `ef30f4332766ee0f515b8cf6ad171587`, sprites `a70ebf33d22b2f2d7708c130a0cea65b`, and sprites with the loading picture `6b8d30a7c56e602c18098876e97b9a6a` (1.1; 1.0: `e78bdce7...`, `551208fe...`; the table is 1.0's, repeated on 1.1 with the same counts). Full check: `selftest.py --game comando_tracer --verify --stamp` with the staged reference files. The JNext input profiles are beside the hook profile.

## Intake and boot

The original dump has MD5 `61c124653c2c389fe483992517441933`. Its PC is $FDFD, SP $FFF3, IM 2, interrupts disabled. It is inside the intro with the game already resident. The archive start is 128K, bank 0 at $C000, PC $FDFD, SP $FFFB. Its MD5 is `2c5f5b7c991fe2fb6b8db3c652216153`. The archive replay ran all 71,287 frames and executed 5,623 distinct instruction addresses. The 8,001-callback survey reached all direct callers of its six leading screen writers. It counted 4,979 accepted interrupts.

Against the original, the archive start differs at 2,860 bytes in bank 5, two in bank 2 and 793 in bank 0. Of the other five banks, only bank 7 contains nonzero bytes (198). Above the tape's $5F88 load address, six initial differences fall in byte ranges decoded at executed PCs. They are the saved SP operand at $DDE8/$DDE9 and the self-written blit sizes at $DE50/$DE52/$DE69/$DE6B. All seven archive POKE sites match the original. The diagnostic boots the original dump directly. It uses the recording only for evidence.

The 79-byte tail occupies $BAB5 through $BB03. All 79 bytes were write-first on the independent 3,050-frame target recording. The archive scan found all 128 bytes of $BAB5 through $BB34 write-first in its first 2,001 callbacks. The independent recording reaches the planet map at zero-based frame 2000 and the drawing pass at 2250. Its final 49,152 RAM bytes match the input generator exactly.

The unmodified converter is a boot control. NEXLOAD changes 254 bytes in the printer buffer. At startup the diagnostic maps page 1 at $A000 and copies 256 bytes from $B397, the original dump's own $F397, to $5B00. It restores page 5 before return. Both modeled boot modes reach the saved PC with zero differences in the toolkit's checks, which exclude R and the tail itself. All 128 sprite slots start hidden. DivMMC automap starts off. The 48K game banks have zero patch sites when cheats are off. The only extra bank is the toolkit's startup bank 10.

The TOSEC TAP has six blocks. All six XOR checksums pass. The 6,912-byte loading screen begins at offset 409, MD5 `d9b47a59cff1eadc95a76034464bd8a3`. The NXC targets the snapshot, carries the screen as SCR1 and sets `build_screen=nex`. OverSpec showed the screen while patching.

## Stage 1 feasibility (summary; the full notes are in git history before 1.1)

Drawing order per update: $C7F9 upper scenery (1,040 bytes), $C849 attributes (130), $C7CD lower scenery (1,040), $CBD7 moving dots (it tests the attribute at $CBFE), $B755 actors (five CALL sites into $B7A7 and a fall-through; $B828 is also called from the panel at $D5B5, $D5D6 and $D707), then the $CA51 foreground (480 bytes, after the actors). Masked stores are `(old & keep) | ink`: of 2,720,614 claimed pixels in 6,501 callbacks, 1,800,379 were opaque zeros and 1,592,072 already had their value, so ownership comes from the masks, not from changed bits. The foreground changed 46,185 owned bits; six attribute writers recolour owned samples; the panel draws under attribute zero and reveals or hides cells later ($D4FD, $D5F5-$D5FF). The bitmap and attributes stay the game's source of truth (the planet test at $D211 reads them). Timing: one interrupt per update, 117,434 to 137,424 T per update, HALT slack 4,412 to 39,096 T (median 21,500). The shared `owner_byte` (602 to 826 T a byte) is too slow for the scenery, hence the game-specific sparse renderer.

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

## Stage 1 diagnostic and hardware checklist

The trainer diagnostic (original graphics, NEX `1354e5bf1bd468eab9600610295b2b08`) rebuilds with `python -m nexclash.comando_tracer ORIGINAL.z80 RELEASE.tap -o diagnostic.nxc`; it is not registered as a clash fix. Its 64 loader selections matched the host NEX in the companion firmware's Z80 harness; a poked target and a changed picture are refused.

Hardware checklist: loading picture, music, fire cadence, the planet puzzle (the panel hides and reveals used colours), black lines where actors cross the foreground, movement and both sound modes against 1.0, bullets, death and the return to the map, no stale sprites or tearing; game over (GAME OVER box, score table, menu, a second game) and a finished planet (fade, bonus, starburst, map).

## English language option (1.1)

The TOSEC English release (The Last Commando, Summit Software, 1992, `.tzx`) differs from the Spanish tape only in the BASIC loader and 526 bytes of text in the main block, each the same length, in 14 ranges: menu words and key labels ($CEA8-$CF6C), the phase title ($D423, FASE becomes ZONE), the closing message ($DAFB, CONTINUARA becomes WE SEE YOU), intro title and credits ($E2F0, $E31F), the briefing ($E603-$E7C0). GAME OVER and the planet names are English in both. The set writes the bytes in place in bank 0 (no hook site, no relocation); the profile holds ranges and hashes, not text; `nexclash/comando_tracer_english.py` reads the staged tape and refuses one that differs outside the ranges; `package()` makes the `.nxc` with Spanish the default. The release's typos are kept (THROUGHT, YOURSDELF): the owner's call.

| Check | Result |
|---|---|
| English off | The patch gives the base sprites and loading NEX byte for byte (1.0 and 1.1). |
| Rebuild | 2 languages x 64 cheat settings, 128 builds, each exact; English differs from Spanish in the same 526 bank 0 bytes (repeated on 1.1). The nxc loader's Z80 harness was not run (no z80 package here). |
| RAM lockstep | Both languages, same keys, 3,050 frames: map, title card and play differ only in the text bytes and the title card's screen; in the intro 44 bytes of the printers' variables and stack residue. |
| JNext pace | English against 1.0, 600 updates per sound mode: state equal at every update, 0.00%, 39.9 ms, beeper 154 and AY 350 writes/s on both. |
| Sprites, text on both sides | Route from the Spanish dump with the English text, 3,050 frames: 400 pictures, 405,522 samples, 92,216 screen reads, zero errors; continuous 2,646 IRQs, 1,339,780 screen reads, 41,405 ROM reads, zero errors. |
| OverSpec | Menu line 8 English: intro, briefing, game menu, key labels, ZONE 1 card, play and game over in English (test copy captures). |

Rebuild: `python -m nexclash.comando_tracer_english SNAPSHOT SPANISH.tzx ENGLISH.tzx BASE.nex -o ENGLISH.nex` (base = the sprites build; on 1.1: English sprites `3326cf2368f84557c3dfee49c792741a`, with the loading picture `20738256bb7cf01cd9a22945a889a336`). Checks: run folder `en/`. Open: a Next play; the closing message was shown in a constructed state only; the typos.

## Game over and planet end (1.1)

**Cause.** `show` copies the finished playfield to bank 7, runs a Copper split that shows bank 7 on lines 64 to 143 and publishes the sprites. Only `g_hide` turned that off, when the game clears the whole screen through $DEAE from $D4AD or $DD82 (menu, map, puzzle). Two exits from the draw loop draw over the playfield without such a clear: game over ($AC92 `JP $C5F9`: the GAME OVER box for 1,500 frames, the wipe $D39B and $D3BE, the score table $D89B for 1,500 frames, then the menu's clear) and a finished planet ($B0B1 `JP P,$DA96`: the ink fade $DB5B, the bonus, the starburst $DBEE, a second fade, then the map or the closing message). The Next kept the last playfield and its sprites in the window. No recording reached game over; no check compared the shown picture.

**Fix.** Gates `g_over` at $AC92 and `g_level` at $B0B1 (the jump when taken) call `native_screen` (sprites off, Copper stopped, NR $69 = 0, the first-copy flag $E4FF set, AF kept) and go on to $C5F9 or $DA96; the next `show` restarts the split, as after any clear. The build differs from 1.0 in 4 bytes of bank 2 ($AC93-$AC94, $B0B2-$B0B3) and 29 bytes of the gate tail ($E585-$E5A4).

| Check | Result |
|---|---|
| Recording | `gameover-play.rzx` (MD5 `c63f4a4319ac091ce0a7a4102dfae454`): the dump, the target route's menu and map keys, idle play. Game over 23,270, table 24,807, menu 26,309, second game 26,639 to 27,240. |
| Shown picture (new, continuous replay) | At each accepted interrupt after the original stored into the window (x 16-223, y 64-143, pixels or attributes) outside its draw ($AC24 to $AC49): the Next's picture (bank 5 or 7 per line from the Copper list, visible sprite pixels in the clip) against the original screen, every pixel in Next ULA colours. |
| 1.0 build (negative) | Game-over route 3,040 of 5,609 checks wrong (from frame 23,271); archive 6,106 of 13,570, three runs from 19,207, 42,883 and 68,413, each at the planet-end fade. |
| 1.1, `selftest.py --game comando_tracer --verify --stamp` | PASSED, stamped. Shown picture: 13,570, 2,246 and 5,609 checks, zero wrong. Checkpoints: game-over route 10,813 entries, 8,373,169 samples, the second game included; archive 28,868 entries, 29,641,822 samples; zero differences. Continuous: game-over route 16,424 IRQs, 3,467,020 screen reads, 919,626 ROM reads, zero errors. 18 changed sites rejected; blank patterns give 215,715 wrong pixels. |
| JNext game-over path | Plain NEX control, idle input. Game over at the same update and frame (beeper 13,337 and 29,744, AY 12,076 and 27,222); box 1,502 or 1,501 frames, wipe 34, table 1,503, menu to second game 671, equal on both; interrupts, port $FE and AY writes equal per span; longest interrupt gap 20.0 ms in the game-over spans, 39.9 ms at the second game, both; 13,638 and 12,377 updates in lockstep, +0.00%. |
| JNext pace | 600 updates: beeper +0.00%, AY -0.00%, 39.9 ms, as 1.0. |
| JNext flicker | GAME OVER box and score table, 300 frames each, both sound modes: no out-of-step, vanished, attribute or transient frames; 150 picture changes on both sides. Beeper: all 606 JNext pictures identical to the plain control's. |
| OverSpec | The 1.1 `.nxc` from its menu, both languages, idle: the GAME OVER box for about 30 s, the score table for about 30 s, then the menu, as in the original (test copy captures 11 to 15). |

Not in JNext: the planet end (the archive replay covers it three times; the gate costs about 120 T once). Record: `representative: true` (the sole record of its engine; `records selfcheck` wanted it). Test copy: the 1.1 `.nxc`, 26,582 bytes, MD5 `ee67109b09614429aea6fb62a31fcb2b`, README and 16 captures in the owner's folder. Open: a Next play; `gameover-play.rzx` into specnext.

## Stage log

- 2026-11-29. 1.1 game over and planet end: two gates, a game-over recording, the shown-picture check (fails on 1.0), verify and stamp, JNext checks, repackaged.

- 2026-11-29. 1.1 English option: tapes compared, text set in place, 128 settings rebuilt, JNext pace and the replays checked with English on both sides, OverSpec captures. Test copy delivered; Next play pending.

- 2026-11-28. Stage 2 and 3. Sparse rendering, 48K ROM correction, independent native pixels and continuous screen reads, both sound modes, packager and menu checks. Physical Next test pending.

- 2026-11-28. Stage 0 intake and stage 1 feasibility. About 20 minutes, roughly 65 tool calls, no user rounds. Delivered a boot and trainer diagnostic. Sprite build and release verification pending.

## Lessons

- [none: the 2026-12-29 interrupt repair applies a card, no new finding]
- [card patch.pixel-ownership §Contract] A presentation the show turns on (bank 7 behind a Copper split, sprites) must go off at every exit from the draw loop that draws over the field, not only at full-screen clears: game over and planet end kept the last playfield in 1.0.
- [local: the verifiers compared state at hook points only] Nothing compared what the Next shows when the game draws outside the hooks. The continuous replay now compares the shown picture with the original screen whenever the original writes the playfield outside its draw.
- [local: recordings stopped in play] docs/RECORDING_CHECKLIST.md already asks for game over; none of the earlier routes reached it. The new route idles to game over (about 7 minutes of play) and starts a second game.
- [local: a halted CPU re-runs its HALT in JNext] An `on execute` rule on a HALT address fires every cycle; key event rules to the instruction after the HALT.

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
- scratch: [local: the 1.1 checks] In the run folder: `en/` (English), `go/` (game-over route, drivers, JNext timing, package).
- retries: [local: beeper timing] Identical movement rates can hide an audible timing difference. Counting the native speaker writes exposed it.

- reuse: [local: separate assembly benchmark] Used the pixel-ownership branch's byte routine and the pinned assembler for the timing measurement.
- retries: [local: loading in the original state] A boot comparison exposed the overwritten printer buffer. The diagnostic restores it from the player's dump.
- environment: [local: the menu stub lives in the companion checkout] The extra host menu-image check used the companion firmware. The desktop test launched the NXC directly.
- hand-rolled: [local: exact inventory and floor order] The private figure trace distinguishes actor writes, later foreground stores and cell repaints.
- scratch: [local: this game's replay inputs] The diagnostic traces, independent replay and UI scripts are in the work and game reference folders.

## Lesson use

- [none: card patch.iff-safe-read only, 2026-12-29]

## Technique use

- patch.iff-safe-read: used 2026-12-29 in `publish_panel`: one LD A,I was trusted; an interrupt at its end left interrupts off.
- patch.pixel-ownership: corrected: r2 turns the presentation off at every exit from the draw loop.
- verify.update-locked-pace: used both sound modes in JNext for 1.0, the English build and 1.1; the game-over path (no updates) was timed with frame events.
- verify.frame-layer-capture: used 300 video fields per sound mode in play, and over the GAME OVER box and the score table.
- patch.pace-limiter: used the shared assembly to hold the five plot classes to their measured native costs.

- detect.pacing-structure: used the AY wait to measure available time at the update boundary.
- pacing_census.py: helped distinguish accepted interrupts from total elapsed update time.
- patch.attribute-shadow: used its prerequisites to check which producer actually changes the attributes.
- patch.xor-overlay-keep-ula: no help as a complete renderer. The actor stores are masked and the later foreground can replace them.
