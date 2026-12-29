# Trantor - The Last Stormtrooper (Go!, 1987)

## Next session

Stage 3 complete. Trantor 1.0 is installed in the owner's test folder. The original Go! snapshot is its patch target. The next stage is a physical Spectrum Next play and sound check. The maintainer inputs are under `reference-local/trantor`. Run `python selftest.py --game trantor --verify --stamp` to reproduce the software verification.

## Results

Techniques: `patch.pace-limiter`, `verify.update-locked-pace`, `verify.frame-layer-capture`

The game keeps its own bitmap and panel. The shadow playfield is prepared while hidden. An atlas supplies common player strips directly from the owner's snapshot. The live packer handles overlaps, shield and particles. Gameplay and scroll hooks work at 28 MHz and return the caller's clock. The opening ship, player, enemies and effects retain their original colours and black pixels.

Trantor scrolls an image of its address space during the ending. Its own stack and the ROM font can become visible pixels. The sprite build maps a clean Sinclair ROM for the font and the ending. The renderer and interrupt timing helpers use private stacks. The original interrupt handler runs on the interrupted stack with its native clock. The bootstrap tail at 0x5C08 is written before the original game reads it. Interrupt handler changes take effect atomically.

Full verification uses the three staged RZX files. The paired comparisons restore game RAM at each routine boundary and retain the private display state. A separate continuous packed-start replay supplies the recorded inputs, the two refresh-register reads and the original interrupt boundaries. It compares all 20,480 ending strips as the game writes them. Reproducing this check needs a C compiler and the recorded fixture `overspec-classic-00f286f.zip` beside the RZX files. The fixture contains the C compiler dependencies from OverSpec revision `00f286f` and its generated ROM headers. Players only need the NXC and the Go! snapshot.

The three recordings exercise 3,206 playfield pictures and 105,054,208 pixel samples. The live HUD passes 536,969,216 samples across both FLASH phases. A deliberately stale HUD fails on 609,612 samples. The opening ship matches all 226 archive poses and 3,471,360 sprite-pixel samples. The physical beam probe also checks transitions between publications. In continuous play the 702,972 ordered screen reads match the independent 48K trace. The game consumes 522,400 port inputs, takes 23,126 recorded interrupts and matches all 2,570 copier CRCs. All 430,080 bytes displayed by the ending match.

The release sprite NEX is `c012477004ecd176dd3f8e3616e0dfa6`. With `docs/profiles/trantor_pace.json`, seed 1 and the plain Go! control `5a595a3c7a952cf255cec0dbc04e3eaa`, JNext measured 600 updates in lockstep at 0xEA39. RESULT: penalty -1.40% over 600 updates. Quiet -1.39%, busy -1.02%, slowest relative 20-update window +0.96%. The fastest 20-update window was -4.65%. Maximum interrupt gaps were 79.869 ms in the original and 79.872 ms with sprites. The profile selects PLAY at different physical frames so both games naturally obtain the same initial refresh value. At 0xEA36 JNext had counted one update twice around an interrupt.

Flicker RESULT: no flicker found in 300 gameplay fields. All 73 frame-edge differences completed before the beam reached the figures. The beam check saw 528 publications in 3,000 physical fields and zero wrong samples. OverSpec produced 1,823 EAR edges per build. All 1,367 within-tone intervals and the sequence and edge counts of all 23 effect requests matched. Fourteen gaps differed by more than a scanline, including three single-field rests within sweeps and eleven pauses between sweeps. Exact interval timing and a hardware listening comparison remain outside the measured result.

Soak RESULT: no freeze, loop or crash in the build. Both sides ran 45,000 physical fields. The release produced 1,437 distinct samples out of 1,801. The comparison used the round 4 plain Go! control, which also gave the same four pace results as the rebuilt original. Each of the 64 possible menu selections reached play over 3,350 fields and applied exactly the selected POKEs. The OverSpec desktop run captured the trainer menu, tape picture, opening ship, PLAY and two gameplay views. The delivered 1.0 NXC has MD5 `e56d648dd28ffaf68dd51a92c6ea2d7d`.

## Round 4 atlas, shadow screen and physical timing

The diagnostic builds 36 banks of validated player strips from the player's Go! dump. Each of the 18 poses has two facings. Six strips per facing cover byte alignment, and vertical padding permits a 16-row window across either end. An exact comparison of 256 owner samples guards each lookup. Mixed tiles use the live packer. Both paths retain the original black mask. Actor, particle and shield hooks write ownership in batches. The native object mirror and shifts run at the calling clock. All 32 phase/clock trials preserved the caller clock and IRQ vector. The native HUD routine from DI to EI retained its original cost and R value in all 32 tests.

The game keeps its original bank 5 bitmap, backing stores and stack. Copper selects bank 7 after the HUD and selects bank 5 again after the playfield. During this inactive period interruptible LDI instructions prepare the next bank 7 playfield. The sprite upload uses the same hidden interval. In 3,000 physical fields the detector saw no screen DMA and no bad publication windows. Across 514 completed publications, 30,192,808 during-publication samples and 67,763,174 stable samples passed. The archive, idle and contact recordings passed 2,570, 517 and 119 paired playfield checks. All 226 opening poses passed, and the panel retained its original colours in both FLASH phases.

The normal gameplay loop runs freely. Its HALTs occur in special sequences. Matching the number of updates leaves the timing open. The original and diagnostic median intervals were 411,837 and 419,143.75 T. Both produced 1,823 beeper edges. Including the first edge, 21 gaps exceeded a 224 T scanline. The largest error was 1,327,863 T. Even with instant raster scheduling, 492 of 2,442 ordinary archive composers returned late, by up to 60,007.250 T. The worst case was archive frame 10637. Any pacing scheme must first fit these over-budget paths.

In round 3 a premature timeout at update 853 changed the order of screen reads. Round 4 matched 615,276 consecutive reads on the free-running clock. Replaying the 23,126 accepted archive interrupts at their native boundaries reproduced all 702,972 reads and 2,570 copier CRCs. Round 5 also checks the ending's separate direct screen writes.

All six trainers start off. The original Go! tape supplies the patching picture. The game-specific reference inputs, individual trainer effects and on-board checklist appear below. The round 4 diagnostic package MD5 is 84d04ccbcc20816f40a3db85d6beb6c9. Hardware remains untested.

## Inputs and boot

The patch target is Trantor - The Last Stormtrooper (1987)(Go!).z80, MD5 50c665e674e5831125889f5e89ff2eec. Entry PC 0x700D, SP 0x75EF, IM 2, interrupts enabled. The archive RZX starts at PC 0xFBFA, SP 0xFA19, IM 1, interrupts disabled. Its packed start differs from the target in 46,471 of 49,152 RAM bytes. After 1,000 recorded frames all 14,848 bytes at 0xC000-0xF9FF match the target, including all five archive trainer sites. This comparison covers that address range only.

- Archive trantor.rzx, 24,840 frames, with trantor_start.z80. The full trace stayed in sync.
- trantor_idle.rzx, 2,700 frames, with trantor_idle_start.z80. Release the controls at the frame-6000 checkpoint for an ordinary death. All eight death-path entries checked in record_death.py were reached.
- trantor_contact.rzx, 456 frames, with trantor_contact_start.z80. Release the controls at the frame-9540 checkpoint. Class 14 hits Trantor within 56 frames. Both continuations replay to their declared lengths.
- The tape has six blocks with valid XOR checksums. The CODE block at offset 166 loads 6,942 bytes at 0x4000. The first 6,912 payload bytes start at offset 169. The extracted trantor.scr has MD5 3bf7fd570e1270535951ae6c4b43dc3b.

The archive start fits a 79-byte tail at 0x5C7B-0x5CC9. All 80 bytes in the scanned range through 0x5CCA were written first. The TOSEC start fits an 80-byte tail at 0x758F-0x75DE. In 3,000 idle frames all 80 bytes were untouched. Both plain diagnostics passed normal and NEXLOAD boot simulation with printer-buffer restoration and DivMMC automap off.

The TOSEC diagnostic patch uses the plain build with no embedded printer-buffer copy. Its boot bank otherwise duplicates 256 bytes including original loader code. With the ordinary converter, NEXLOAD left 333 initial RAM differences including the tail. A paired run through intro, menu and play had equal registers and equal RAM outside those two areas at all 4,500 frame boundaries. By the end, zero printer-buffer bytes differed. The trainer diagnostic uses zero game-bank patch sites and takes all three game RAM banks from the player's snapshot.

## Feasibility

The original copies 4,096 playfield bytes from 0x6400 and 512 attribute bytes from 0x6100. The destination is screen rows 64-191. The 0xCEB0 fingerprint is the unrolled LDI transfer used in Everyone's a Wally and Three Weeks in Paradise. Their figure code has a different layout.

The player has a 40 by 64 masked image, with two facings and a 320-byte save area at 0x7401. Five 14-byte object records start at 0xFBB8. Ordinary objects use XOR at 0xEC1A. Their ink save/write and restore paths use 0xEC2C and 0xEC71. Frames 28-31 use the larger masked plot instead. The recording reached that special dispatcher 37 times, with 26 direct-facing and 11 mirrored draws. Single-pixel particles use another XOR at 0xDE1B. The collected shield ORs noise into the player rectangle at 0xEB11. The opening ship also uses a direct-screen plotter in the low-memory intro overlay.

| Clean-background test | Result |
|---|---|
| Restore the player's saved rectangle and compare the full playfield with the pre-object image at 0xEA36 | 2,362 of 2,432 in-range ordinary copies still contained differences. Total 535,903 pixels, worst 1,125. Ten further player rectangles extended beyond the tested buffer bounds. |
| Capture scenery at 0xEA36 and reuse it across every copy to the ULA | All 49 ordinary-death particle backgrounds matched. The 12 title particle copies preceded the first capture. Scenery outside the player rectangle was wrong in 68 of 116 ending-wipe copies, totalling 289,818 pixel differences, worst 4,735. |
| Give each distinct particle position a hardware sprite | 15 of 49 death copies exceeded 128 slots. Peak 172 distinct positions. Binning by aligned 16-pixel squares would need at most 57 occupied tiles in this trace. Pixel overlap, appearance, upload cost and pace still need proof. |

These measurements are host comparisons of original gameplay. The zero-error criterion for a reusable clean background failed twice. The next experiment needs separate background updates for the title, normal play and the ending dissolve, plus grouped particles. Compare against the original at each of the five copy sites, including clipping at the playfield boundary. Keep the original game buffers available to its readers.

The original took 23,126 interrupts in 24,840 frames. The IM 2 handler updates the timer and drives the beeper. In a 501-frame gameplay slice the player draw returned 84 times, median 41,220 T. The screen copier returned 84 times at 84,467 T each, excluding interrupt work. These are original costs. The 24.13 ms copier spans more than one 50 Hz frame. A DMA transfer spanning the copy must account for interrupt and sound timing. For grouped sprite uploads, benchmark the CPU fallback against a core-gated DDMA implementation including setup, bank selection and waits. An available upload budget has yet to be measured.

## Playfield ownership and border diagnostic

The renderer keeps game reads and writes in their original banks. It records a separate owner and bitmap bit for each painted sample. The gates cover the masked player in both facings, five object records, the larger masked poses, the shield OR and particle XOR. A second XOR by the same painter recovers the previous owner. The player and large-object save areas preserve ownership along with the bitmap. The ending wipe clears both. Ten player draws start above the playfield, six at 0x620E and four at 0x630E. Their writes still affect the original addresses. Publication clips to the visible playfield.

The player uses bright white, the most frequent original ink on blank scenery in every one of its 16 poses. Black mask pixels stay opaque and no outline is added. Object inks come from the game, including byte five of the pose entry for frames 28 through 31. Particles use the result of the original XOR and the current ink or paper. Each occupied 16 by 16 square gets one 4-bit sprite pattern. The fixed grid has exactly 128 squares. The idle death peaked at 57 occupied squares, the contact death at 54 and the archive title effect at 55. No scanline in these traces used more than 13 slots.

The host replay compared each original bitmap store with an independently maintained owner plane. The archive restored 28,437 figure bits through saves and ran 20,128 wipe stores. The assembled hooks ran separately in OverSpec on matched recording states. The checks decoded all 128 physical slots, their pattern RAM and bank 7's bitmap and scenery attributes. The archive passed at 2,570 copier returns (2,442 normal, 116 ending and 12 title). The idle and contact continuations passed at 517 and 119 respectively. The idle recording ends inside its next copy. Both continuations first replay their archive prefix, through frame 6,000 or 9,540.

These are comparisons at routine returns. Game RAM and CPU state are supplied again at segment entry while the native renderer's state persists. The trace compares ordered screen reads and register results with interrupts excluded inside each pair. It does not establish continuous CPU, collision or screen-read equivalence.

The immediate publisher sometimes exposed new sprites over the old bitmap. In a 600-physical-frame test the first such pixel was white at (60,121), between black and red endpoint pictures. The border path prepares patterns first, then waits for line 192, transfers the 6,912 screen bytes by ordinary DMA, restores scenery attributes and publishes prepared sprite changes. On the same start the DMA trial had zero impossible colours in 82 publication windows. The CPU-copy fallback passed 80 windows. The native sprite-port writes use the CPU. A core-gated DDMA pattern-upload comparison is still open.

Two round 2 release checks failed. At archive frame 4,121 the game had changed HUD byte 0x408E from 0 to 15 since the last copy to bank 7. Of 16,387 eligible frame ends with the copier idle and bank 7 selected, 5,183 had a different HUD from the last publication. Those differences affect at least 609,612 pixel observations in either FLASH phase. A separate 3,000-frame free run of the actual build found wrong HUD colours at 558 of 2,992 bank-7 frame ends. The low-memory opening ship also still uses the ULA plotter.

In the early border diagnostic, a 3,000-field free run produced 408 player updates and 1,535 EAR changes. The original produced 468 and 1,823. Median player interval grew from 411,837 to 509,478.25 T. The scalar owner loop and immediate publisher also missed pace.

The diagnostic uses a 54-byte tail at 0x758F and starts with DivMMC automap off. Its 180 address/length runs reconstruct the 256 printer-buffer bytes from the player's original game RAM. Normal and NEXLOAD boot passed. Rebuild with `python -m nexclash.trantor SNAPSHOT OUTPUT.nex`. The bare diagnostic has MD5 84dc617ed8b3aeb557ed6e7887bca544. The private NXC adds the original tape loading picture and the six options below. Its MD5 is f18cdb004d3110c8280a865a06eb7c9e.

## Panel, ship and timing

The Copper selects bank 5 for rows 0 through 63, where Trantor writes its panel. It selects the shadow playfield after the last HUD pixel. In both FLASH phases the installed list gave zero wrong colours on all 16,387 eligible archive frame ends. Deliberately breaking its HUD switch reproduced 609,612 bad pixel samples across the 5,183 stale inputs. A separate 3,000-field run checked 49,152,000 live HUD colours with zero differences from the game's current ULA bank.

During the opening, 60 reserved sprite positions cover the ship window over a clipped black Layer 2. Up to 48 positions were occupied. The original plot, flame, XOR and erase routines still update the game's logical bitmap. The ULA takes priority while those writes and the tile upload run. All 226 completed poses matched the archive bitmap CRC. The sprite audit checked 3,471,360 pixels, and a beam comparison checked 32,609,280 ship-window pixels with zero errors. The control completed the opening in 1,987 physical fields and the diagnostic in 2,123. Off-screen erase reads can sample the Sinclair ROM before deciding whether to advance the random sequence. Initialization preserves those ROM bytes in a separate read-only image.

Five-byte pose rows and batched ownership saves reduce preparation time. IM 2 enters the original game handler directly at game speed outside turbo windows. Inside one it first restores the game's clock through a RAM thunk. The transfer starts on line 257. Over 3,000 physical fields the original made 468 player updates and the candidate made 420. All 419 common gaps differed. Both produced 1,823 EAR edges. Of 1,822 common gaps, 450 differed and 25 exceeded 224 T of error. The original entered IM 2 2,978 times and the candidate 2,939 times.

North Star uses a delay after the beeper to absorb new work. Trantor normally takes only 149 T from its handler entry to the final RET instruction. A separate 512-byte DMA raster probe resolved all 155 observed entry offsets and cost 327.375 T by itself. The display DMA holds the CPU for 4,321.25 T. In 57 original copies every available line-257 transfer would overlap an original sound edge. Copy 3 already has edges 434 and 2,679 T after line 257 in field 15, and 340 and 2,489 T after it in field 16. Median candidate tile preparation took 135,215.5 T. The entire original copy took a median 103,420 T. Transfer scheduling and preparation both need changes.

The continuous comparison started from the packed archive snapshot. It supplied recorded port values and the two recorded refresh inputs, with no later state reload. The plain OverSpec control consumed all 522,400 inputs and matched 2,518 of 2,570 original screen CRCs. The candidate diverged at input index 426,828. Its first 564,807 ordered screen reads matched the control. The next read was PC 0xDD01 at 0x4048 in the control and PC 0xD78D at 0x4800 in the candidate. Even the plain control needs closer alignment for an archive-exact continuous proof.

## Trainers

All six options start off. The first five are from the archive. Two menu labels describe their measured scope. The sixth came from tracing the shield pickup and countdown.

| Menu option | Original instruction and change | Measured effect |
|---|---|---|
| Infinite energy | 0xDD14, INC A to NOP | Used-energy count changed from 1 to 2 without the cheat and stayed at 1 with it. |
| Infinite time | 0xDD87, DEC A to NOP | The timer changed from 90 to 89 without the cheat and stayed at 90 with it. |
| Infinite ammo | 0xD3DC, INC A to NOP | Used ammunition changed from 1 to 2 without the cheat and stayed at 1 with it. |
| Stop enemy respawns (archive name No Enemies) | 0xCD22, DEC A to NOP | Over 800 frames the spawn routine ran in 48 frames off and one frame on. A zero initial cooldown still permits the first spawn. |
| Block lethal contact (archive name Immunity) | 0xEE50, LD A,(0xFB6B) to RET at the first byte | Over 456 frames, one class-14 contact reached game over with the cheat off. With it on, 30 contact frames returned and none reached game over. Ordinary damage has a separate path. |
| Keep collected shield | 0xEAF1, DEC A to NOP, decimal POKE 60145,0 | After a real pickup, shield status was nonzero for 826 of 2,400 control frames and all 2,400 cheat frames. Final counter 0 off and 128 on. The timer can still end the game. |

In the stage 1 plain diagnostic, all 64 selections rebuilt every expected NEX bank and preserved the loading screen. Each ran for 350 frames from the same gameplay checkpoint, reached the gameplay loop and used the same input schedule. These runs cover 22,400 diagnostic frames. Separate paired tests above check effects that do not occur in a short combination run. No archive POKE was dropped. Priority for the shield discovery beyond the supplied archive is unknown.

The round 2 border NXC passed all 64 byte-for-byte applications and cold boots into play, 3,350 physical frames each. On the packaged candidate the three counter checks gave the same values as above. In 1,000 frames the spawn routine ran 45 times off and once on. In 520 contact frames the control died after one contact, while the trainer survived 16 contacts. After a pickup the shield stayed active for 1,064 of 2,400 frames off and all 2,400 on. The installed NXC ran through the OverSpec trainer menu, displayed the tape picture while applying and reached play.

## Release design and hardware checklist

The owner's design keeps original colours and black lines, includes moving actors, pickups and effects, and adds no white outline. HUD and menus keep their original display. Enhanced colours are deferred. DivMMC automap is off. The intended sprite setup is 128 slots. Gameplay memory, original pace, interrupts and sound are acceptance criteria.

On a physical Next, check the intro, both facings, enemies crossing the player, shield pickup, firing, death particles, terminal, menu and ending wipe. Check input, sound, game time and the bank 5 to bank 7 raster split on a Next with the atlas banks available.

## Lessons

- [none: the 2026-12-29 interrupt repair applies a card, no new finding]
- [local: Trantor ending] Scenery dissolves outside the player rectangle at 0xD604. A clean background captured in the normal actor loop becomes stale.
- [local: Trantor particles] Distinct death particle positions peak at 172. A grouped pattern needs an overlap and clipping test before slot usage alone can justify it.

## Lesson use

- [none: card patch.iff-safe-read only, 2026-12-29]

## Technique use

- patch.iff-safe-read: used 2026-12-29 where a turbo window closes and where the pace wait changes the interrupt mode (one read each before).
- patch.pace-limiter: used: the composer and scrolling windows repay work at the caller's speed. Interrupt service time is excluded.

- detect.buffer-layout-producer: helped: identified the separate pixel and attribute writers behind the repeated LDI.
- detect.routine-removal: helped: informed the save-under and background-latch comparisons.
- detect.pacing-structure: helped: identified the interrupt-driven timer and beeper alongside an update lasting several frames.

- patch.pixel-ownership: used: the shared owner plane, grouped tiles, saved samples and masked assembly stores carry paint through overlapping draws and the ending wipe.

## Friction

- reuse: [local: the final LDI sequence matches the published games]
- retries: [local: a second background capture test exposed ending scenery changes]
- environment: [local: OverSpec UI time includes the full opening sequence]
- hand-rolled: [local: paired continuations isolated a lethal contact absent from the archive]
- scratch: [local: diagnostic scripts and measurements retained in the pilot evidence folder]

## Stage log

2026-11-28. Stage 0 survey reviewed. Stage 1 boot, trainer and rendering feasibility measured. Two natural-input continuations and a trainer diagnostic retained. One session, about 15 minutes, zero user rounds.

2026-11-28. Stage 2. Assembled the renderer, compared three recording routes, measured three publication and clock variants, tested the trainer package and reproduced the HUD and timing blockers. Physical Next testing is outstanding.

2026-11-28. Round 3, stage 2. Captured the live HUD, opening ship and both display routes. A full-screen DMA crosses original beeper edges, and the uninterrupted run diverges. The six-trainer package remains a diagnostic.

2026-11-28. Round 4, stage 2. Prepared the player atlas, replaced the display DMA, measured the remaining over-budget updates, and reproduced all archive reads under recorded interrupts. Installed the six-trainer diagnostic and checked the plain recipe.

2026-11-28. Round 5, stage 3. Passed the documented pace, IRQ, soak and flicker checks. The stamped verifier compares the continuous ending, native screen and hardware sprites. Delivered all six trainers with the Go! loading picture. Physical Next testing remains open.
