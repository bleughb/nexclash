# Metabolis (1985, Gremlin Graphics Software)

## Next session

Stage 2, owner test copy. Round 10 composes overlaps from the live bitmap as the original's XOR plot shows them. The owner menu patch comes from `python -m nexclash.metabolis GAME.z80 -o Metabolis.nxc` (the tape picture `metabolis.scr` beside the game). Open: one platform crossing (archive cut 22,438) shows 4 wrong composed samples in 2 of 31 frames; the release record, registry entry, full verify and stamp.

## Inputs and plain boot

The patch target is `Metabolis (1985)(Gremlin Graphics Software).z80`, MD5 `3ed7616a0f06647a0a97e0027291d897`. Its IM 1 stack returns to the title wipe at E8A9. The archive RZX, MD5 `cf63bd37e8b6e3e3eeac42ed31528849`, starts in the BASIC loader. Its embedded snapshot is `metabolis-rzx-start.z80`, MD5 `2e60d9c35a83857a4d6c0781522954e5`. It played all 32,428 frames with zero desyncs.

The tape's 40,886-byte game block begins at 604A. The target and RZX starts differ in 47 bytes of this range. Of these, 15 are below FF78, in shift operands, a patched CALL, counters and a scroll pointer. The remaining 32 are in the game's variables. The trainer instructions agree. The original tape has six blocks, all with valid XOR checksums. The 6,912-byte screen starts at file offset 180. Its extracted `metabolis.scr` has MD5 `2aa792ea0cd7ab9e16cd47402caf48db`. For a snapshot-target patch use this picture as SCR1 and select `build_screen nex`.

The target's first 700 frames touched all 32,768 bytes from 4000 to BFFF. Its longest reported write-first span was 16 bytes. The plain tail needs 79. The private diagnostic resumes that target after its current wipe at E75C. Its 40,886 game bytes match the target exactly (MD5 `38d32cc930f59793f5f6656db63eef66`). This is `metabolis-title-start.z80`, MD5 `84dc18c09112b2b5ea0b0c41d9b91800`. The 1,400-frame scan there found 4,224 write-first bytes from 4000. The 80-byte tail at 4000 to 404F produced zero simulated boot mismatches. Injecting the actual boot tail into the title state gave identical RAM and registers by frame 1 and at frame 1,400. This tests the game-side tail effect. Display during the first frame is unmeasured. Private plain NEX MD5 `648c05ad51429e62645919f13570e354`.

## Recording coverage

The staged 15,001-frame analysis reported zero coverage gaps because its proximity check ignored the upper 16K. Rechecking the instruction map at 15,000 and 32,428 recorded frames found four nearby calls missing in both. The full replay executed 3,526 distinct PCs.

| Routine | Direct CALL sites hit | Full replay observations |
|---|---:|---|
| CFBB, paired XOR plot | 19 of 29 | 47,325 entries including jumps. The first survey hit 16 direct sites. |
| E290, vertically overlapping plot | 2 of 2 | 22,493 entries. E307 processed 272,128 rows. |
| D79A, attribute paint | 11 of 14 | 57,290 entries including jumps. |
| D10E, tile writer | 2 of 2 | 148,482 entries. |
| E086, screen transition | 2 of 3 | The proximity flag at E143 concerns a transition. |

Nine initial continuations missed wizard erase at D9DB. Room 55 with Q+O reached it in 76 frames. The wizard is visible in room 40 at archive frame 3,167. Each supplemental recording below replayed from its own checked start without pokes.

| Recording | Start | Frames | New evidence |
|---|---|---:|---|
| metabolis-attract.rzx | Original title, no input | 2,089 | CBAA and CBBB each drew once. CBCE and CBDE each painted once. |
| metabolis-wizard-exit.rzx | Archive frame 4,063, Q+O | 76 | D9DB erased the visible wizard once. |
| metabolis-contact.rzx | Archive frame 16,870, no input | 125 | C7DA drew once after contact. |
| metabolis-rising.rzx | Archive frame 20,714, no input | 605 | F19F drew once with a modified row count. |
| metabolis-pickup.rzx | Archive frame 17,944, O for 184 frames then release | 429 | C9D9 drew 50 times and C9EF painted 50 times in room 60. CA0D, the refill on contact, had zero calls. |

Across 35,752 frames, 25 of 29 literal CFBB calls and all 14 D79A calls ran. D2C4, D68B, E37D and E3BB had zero hits. Two still trigger proximity warnings. Round 2 checked computed branches and returns for all four.

## Design and verification boundary

Every moving figure, effect and pickup drawn as a figure goes on hardware sprites. Keep the game's colours, black lines, scenery, HUD and depth. Add no white outline. Keep the original update pace, interrupts and game reads. Start with DivMMC automap off and 128 sprite slots. Enhanced colours are deferred.

## Feasibility

CFBB alternates old and new drawing registers with EXX. E290 interleaves old and new scanlines or jumps to CFBB. E35F preserves bright cells and replaces ink elsewhere in a three-by-three attribute area. Two experiments tested whether a hardware overlay could use a single game-visible and player-visible attribute file.

1. Keep the original attribute paint. In 3,200 recorded frames the player painter made 20,173 stores and changed 1,295 attributes. Of those, 419 changed the ink of set pixels outside the player's 16-by-16 box. There were 5,459 such pixel changes counting repeated stores. A sprite confined to the player cannot hide those changes.
2. Suppress the figure paint. A shadow of cells tracked the value before E35F and discarded it on any other write. At D4F5, the original and clean values gave opposite answers to the exact test for 7 on 15 reads. The first was cell 5957 at frame 266, original 5, clean 7. At D0BA, 3,204 differing bytes left the bright-bit result intact. Over the full archive, 3,451 of 4,648 original D4F5 reads equalled 7 and 1,197 did not.

The game needs its painted attributes for logic and clean scenery for display. At the D3D1 wait in 104 complete pickup updates, the next interrupt was 23,836 to 54,712 T-states away (median 29,088). DDMA cannot expand one-bit figures or perform XOR. Measure any accelerated upload end to end and retain a fallback.

On hardware check NXC menu boot, the loading picture, busy-room pace and sound, wizard erasure at a room boundary, and black detail against bright and dark scenery.

## Round 2

### Attribute-shadow diagnostic

Round 2 used 28 RAM sites and 665 alternate-ROM hook bytes. Page 27 at $9800 holds 768 logical attributes. Hooks restore page 4 on return. E35F, D1F6 and D1F8 paint the shadow only. HUD, tiles, flashes and rotations update the two files separately. Native XOR remains.

Wipes and graphics fetches read attributes, ROM and patched code as data. D19F, D521 and F16A use the same sparse lookup. Round 2 resumed at the title-wipe return. Its 54-byte tail at $4000 passed NEXLOAD with automap off. MD5 `f14dc49208837c1a0d4e12f17dd0df94`.

Each replay used its own start. At both hook boundaries the verifier compared all 768 logical bytes with the original and all visible colours with a scenery model. It matched accesses by PC, address, registers and frame. Wizard, contact, pickup and rising inherited 21, 84, 32 and 22 differing scenery colours from their archive prefixes.

| Recording | Frames | Completed hook spans | Attribute reads and writes | Placement reads |
|---|---:|---:|---:|---:|
| Archive | 32,428 | 3,705,403 | 3,930,430 | 4,648 |
| Attract | 2,089 | 638,104 | 87,807 | 356 |
| Contact | 125 | 13,775 | 12,332 | 0 |
| Pickup | 429 | 45,636 | 39,891 | 20 |
| Rising | 605 | 48,295 | 46,899 | 86 |
| Wizard exit | 76 | 7,954 | 7,019 | 0 |
| Total | 35,752 | 4,459,167 | 4,124,378 | 5,110 |

Zero shadow or visible-attribute mismatches. Zero escaped accesses across 2,515,900 reads and 1,608,478 writes. All 5,110 placement reads returned the original byte. Reading the visible colour would reverse 204 predicates, including all 15 identified in the first 3,200 archive frames. Frame 266 still returns 5 from $5957 while the visible ULA holds 7. There were 54 directed edge cases, two detected assembly mutations and three detected model mutations. The boundary verifier supplies recorded game state, including R and the interrupt schedule. Its scratch-stack exclusion is tested separately below.

### Four figure calls

D2C4, D68B, E37D and E3BB are unreachable from either BASIC USR and the IM 2 handler. The analysis follows both conditional branches, separates pushed data from return words, models the DF84 stack reset and the Sinclair IM 1 service return.

D740 indexes the handler table at C868. Every high-bit selector among all 256 byte-sized room indices names one of eight handlers. Collection sets bit 6 only on the separate item path. DB10 can be three NOPs or a CALL. DB4E copies the same target. D2C8 has three control-method targets and ECF6 has two interrupt targets. The six variable JR displacements stay in their plotter's shift or address-adjustment sequence. The plot calls supply D of 5, 6 or 7, including the sound wrapper at E6DA. The enclosure allows all values from 0 through 7. The other displacements use a masked two-bit index or an even offset from 0 through 12.

The check covered 3,218 instruction addresses, 158,316 instruction and stack states, 475 return edges and 21 dynamic call edges. It included every observed upper-game PC. No return consumed an opaque data word. Review covered 95 indirect store instructions, including 26 indexed actor stores. The room decoder has 184 strip selectors across all 256 room indices and emits at most 255 tiles per strip. Direct stores can modify 21 instruction bytes. Only the three bytes at DB10 can replace opcodes. Fifteen control-transfer bytes have direct writers and 13 changed in the recordings. A negative control inserted all four suspect addresses into dispatch and reached all four. The four exclusions apply to the original release's normal engine and ROM service.

### Continuous memory and pace

E024 reads game code and old stack as picture data. Read-through and fetching before a temporary push fixed isolated events. Keeping old stack writes between events exposed E345 leaving $69 at $6010 in frame 266. At frame 715 the original read $DB there with SP $602E. Both masked a zero at $4B10. Ten E024 returns differed over 1,500 frames.

With natural clocks, pickup completed 74 against 105 original updates in 429 interrupts. From the held-key title the first update moved from frame 447 to 978. An ideal eight-times hook clock recovered all 105 pickup updates, reached the first title update at frame 425 and diverged at title update 41. Four trainer combinations booted with 0, 1, 1 and 2 differing bytes. At +600 title frames life read 21/31/21/31, heartbeat 16 throughout.

## Round 3

### Private stack and interrupt timing

Round 3 used 34 sites, 1,119 ROM bytes and 819 bytes of page-26 code and state, with a private stack at $2180. Gateways save SP before temporary pushes and restore it for game instructions such as the wipe’s PUSH DE. Page 27 holds attributes. Page 28 supplies high ROM for image reads. The E8A7 jump preserves the TOSEC return to E8A9. The 54-byte tail at $4000 passed NEXLOAD. MD5 `87a0441893a949a977562b72665ef693`.

The store check spans SP minus 256 to the game stack top and counts interrupted spans separately. A balanced E345 PUSH/POP failed at $601B in wizard exit.

At attract exit 47, both runs reached E8AE after one interrupt with SP $6038. The interrupt hit native E8AA and patched $2283, the latter with private SP $217E at 28 MHz. Five stack bytes differed, including $0A versus $73 at $602E. At pickup frame 201 the interrupt hit D113 versus D134 at the caller’s speed on the game stack. At D118, SP $6020, 14 bytes differed.

The title wipe read 138 bytes in $5FC0 through $6049. The two runs returned different masks on 21 reads. At $601C the original returned $DB and the diagnostic returned $07. Both masked zero at $4B1C. None of the 21 differing masks changed an output for the same input pixel byte.

### Pace and patterns

Batching the plotter reduced a CFF3 fetch from 307 to 85 baseline T-states. All 38 plot windows restored each of four caller clocks. Without ULA contention, pickup/contact/rising/wizard exit had 105/31/150/19 updates on both sides. The pickup transition took 12 against 10 interrupts. Both attract runs made 768 iterations and 13 wipes. Their first wipe ended at frame 29 original, 23 diagnostic. Both title runs made 214 updates, starting at frame 447 original, 444 diagnostic. The diagnostic entered 281 interrupts at 28 MHz.

The six recorded-state runs checked 3,739,477 hook exits, 4,124,378 attribute accesses and 5,110 placement reads. There were zero attribute or placement mismatches. Temporary hook instructions left no scratch in game RAM. The wipe's original 258,048 pushes accounted for all 516,096 bytes written below entry SP. The original interrupt ran inside 867 reference spans. Omitting the interrupt in the isolated branch produced a different stack window on all 867. The 449-frame regression read $DB again at $6010. Both bytes of a graphics word were also checked at all 65,536 possible HL values, including the wrap at $FFFF.

The archive RZX executed 7,344 DB04 entries. Holding the last observed port values gave 4,097 original and 2,360 patched updates without ULA contention. With 48K contention at the base clock, the original matched all 7,344 update entries in the recording (7,341 distinct frames with updates), and the diagnostic reached 3,297 in 32,428 interrupts (55.11% difference). The same model gave 154 versus 212 updates from the held-key title, with first updates at frames 473 and 455. In attract mode both counts were 768 and both sides completed 12 wipes. At the same 47th exit, 14 game-stack bytes differed. The title wipe read different values on 19 of 138 stack-area mask reads. All four shorter gameplay clips retained their original update totals.

The offline pattern check traced 1,917,074 source rows. Packing the target snapshot's 378 observed row-address sequences produced 358 distinct four-bit tiles occupying 45,824 bytes. Ten keys differed from their target data and five showed multiple live images. The packed ink masks need a live fallback and a verified opacity mask for black detail.

Round 3 trainer NEX files booted with 0, 1, 1 and 2 option bytes changed. At +600 title frames life was 15/31/15/31, heart 16. At +300 from archive frame 1,000 life/heart was 29/14, 30/14, 29/15 and 30/15.

## Round 4

At E010 in frame 97 the original fill took 18 T-states per cell and the round 3 hook took 293.375. Enabling the hooks there gave 17 updates in 1,050 frames and an end screen at 803. Waiting for the original fill gave 73 updates. The original gave 69. An interrupt was missed at EC38 during IM2 setup.

DD2C and F20C updated both colour files by sweep. E00A used the original fill and a guarded native mask loop. Page 28 supplied pristine ROM. The wheel kept its original 256 rotations. D142 committed the drawn room before the next consumer. The TOSEC boot probe restored PC, SP, R and high ROM. The private playable start was E75C.

Round 4 reached 4,175 of 7,344 archive updates. All 32,428 interrupts arrived. The first cumulative deficit was frame 3,477. Ten gaps of at least 1,000 frames consumed 13,969 frames. The cold opening matched 1,192 rows and 30 interrupts. Later attract wipes differed on 110 of 1,656 stack reads. The title differed on six of 138. Pickup first differed by 12 stack bytes at D6DB in frame 206. Contact, rising and wizard exit matched every measured stack window. All four trainer NEX files passed simulated NEXLOAD.

## Round 5

E00A restores the checked instructions before its mask reads the game, ROM and stack. Four passes run in place. The fifth reads its own loop and executes on page 26. Nine more use pristine high ROM. The room, wheel and title fills prepare 106, 32 and 80 cells at turbo. A snapshot already inside the room wipe uses a guarded reader.

E794 leaves the original printer and placement reader active for the eight title strings. D6DB commits all 93 caption cells with the room. Gameplay starts on the original frame 759 with the original game clock.

Ordinary graphics sources return to the original clock after one row and a further 48.25 baseline T-states. Other sources retain guarded reads. Five-cell heartbeat rows update visible and logical colours separately. These changes move the first timing difference to update 2,095, frame 9,629 versus 9,628. The original reached HALT 509 T-states before interrupt 9,625.

The held-key title reproduces 138 of 138 stack masks. The cold attract run reproduces 1,601 of 1,656. Its first wrong mask is C0 versus DB at 602E in frame 190. Moving only the fractional time at E89D in a simulator control reproduces all 1,656 reads. A separate physically assembled raster-register delay left 94 wrong masks.

## Round 6

The game reads brightness directly from the shadow. All 1,232 collision cases pass. Twelve reads at archive frame 9,624 cost 168 T-states, down from 1,572. The next update reaches frame 9,628. The cold title borrows physical page 11 for native contention. All 1,656 independent-clock masks match. JNext gives eight wrong operands in 1,794 reads, with equal resulting pixels. The end-screen sweep runs at its entry clock. The worst 20-update pace window differs by +0.01%, and both maximum IRQ gaps are 39.9 ms.

## Round 7

The title uses the native stack and read-only Sinclair ROM. The first room wipe restores displaced high-memory bytes before reading them as masks. JNext matched all 1,794 cold and 138 held stack operands. The independent PAL clock matched all 1,656 cold and 138 held rows. Twelve cold wipe returns matched in all pixels and attributes.

The player and both IX actors use hardware sprites with the source colours and enclosed black lines. The independent title and gameplay image probes matched 605 and 900 visible slot samples. The 600-update pace gate passed in every measured window, the 15-minute soak reached play, and the 300-frame flicker check found zero transients. All four trainer combinations passed from the title and a mid-game continuation.

The diagnostic matched the first 2,064 update frames. It reached update 2,065 at frame 9,502 versus 9,501 and completed 5,495 of 7,344 original updates. Both screens matched at the held wipe return. At the next video sample, the room draws differed by 60 pixels and 15 attributes. At frame 2,540 the platform draws two source rows. By 2,568 its accumulated XOR changes cover a 15 by 17 area and cross a solid scenery row. In the attract recording the native title player paint changed ink outside the player on 467 stores. The two short sprite-layer comparisons do not establish a clean composed title or whole-recording erasure.

## Round 10

The player and IX actors take each overlap pixel from the live bitmap: set bits show the figure ink, enclosed clear bits stay opaque black, as the original's XOR plot shows them. Builds from the TOSEC dump and the held title: MD5 `f120facd7d0b2f40f9a58765a0dba0e0` and `7be580c4ac38e07b19c9c54e17dc1641`.

| Check | Result |
|---|---|
| Overlaps | Cold title 2,134 pixels in 61 of 300 frames, player/actor 236, player/item 3, archive cuts 11,816 and 19,608: zero wrong. Archive renderer replay: 194,520 overlap samples, zero wrong. |
| Platform crossing, archive cut 22,438 | 4 wrong composed samples in frames 30 and 31 of 31 (black where the original shows cyan, both bitmaps equal). Open. |
| Wipes | Cold 514,373 reads and 514,316 stores, held 86,016 and 86,016: zero differences. |
| Boot, first room | 53 restored tail bytes, original CPU, stack and ROM; 14 room samples equal. |
| Pace | 600 update-locked updates: -0.01% overall, -0.05% quiet third, +0.02% busy third, worst window +0.21%; state equal at every update; longest interrupt gap 39.9 ms both. |
| Flicker | 300 frames: no transients, no out-of-step frames. |
| Soak | 15 emulated minutes: no freeze, loop or crash; 1,615 distinct pictures of 1,801 (original 1,610); both reached play every minute. |
| Trainers | No life-force loss (D7D9 2A to C9) and Steady heartbeat (D5C0 3D to B7): all four builds boot, 0/1/1/2 changed bytes, play from frame 983, life/heart 27/14, 30/14, 27/15, 30/15. |
| Owner patch | Metabolis.nxc from the TOSEC dump: all four selections rebuild the expected banks and the tape picture; OverSpec showed the picture while patching and reached play with both cheats off and both on. |

## Trainers

There is one archive POKE. Its original-byte field is 0. The original TOSEC and RZX code at 55202 (D7A2) is C0, RET NZ. Replacing it with C9, RET, bypasses periodic life-force updates. The archive calls it Immunity. In mid-game it held life force at 30. Enabled before starting from the original TOSEC title, it also suppressed the initial fill. At 600 frames after the first D7A2 hit, the gauge was 0, against 14 in the control. Drop this POKE.

Keep No life-force loss. D7D9 changes from 2A (load the HUD graphic pointer) to C9 (return before removing a gauge segment). The fill and refill paths still run. All four option combinations reached the game at frame 477 from the TOSEC target. At +600 frames, each run with this replacement had filled to 31. Both runs with it off read 14.

The additional candidate, Steady heartbeat, changes D5C0 from 3D, DEC A, to B7, OR A. The game keeps ticking, but the shortening branch keeps a positive interval. Its recovery branch stays intact. This candidate was found in the code. Prior publication is unknown.

Free play from archive frame 1,000 started with life force 30 and heartbeat interval 15. Each row uses the same input and machine state. Both trainer bytes were checked against the original before play.

| Options | Life force at +300 frames | Heart interval at +300 frames |
|---|---:|---:|
| Both off | 27 | 14 |
| No life-force loss | 30 | 14 |
| Steady heartbeat | 27 | 15 |
| Both on | 30 | 15 |

All four reached death flag 3 at +354 frames by another route. Eight directed last-tick checks from cloned gameplay state covered two lethal events across the four combinations. In all eight the corresponding option alone determined whether death flag 3 was set. These are controlled states. In six natural follow-up runs from heartbeat intervals 3, 4 and 5, no heart-death instruction ran. Retain the two narrower options, default off. Their prior publication and behaviour on an integrated sprite build are unverified.

## Technique use

- tools/probes/rzx_census.py: used: counted the real figure callers and both outcomes of the attribute test across the full recording.
- detect.gameplay-screen-readers: helped: identified the exact-value placement test and the bright-bit reader.
- tools/probes/pacing_census.py: used: measured 104 complete game updates in room 60.
- detect.pacing-structure: helped: separated the observed HALT before the player plot from the unmeasured hook budget.
- patch.attribute-shadow: used: both attribute files checked at every hook boundary in all six recordings.
- patch.xor-overlay-keep-ula: used: original bitmap operations retained. Figure publication, erasure and pace still need proof.
- detect.routine-removal: helped: the attribute painter has gameplay consumers to investigate before removing writes.

## Lessons

- [local: whole-recording timing] Enabling the same hooks on either side of the first 768-cell fill changed whether the game died. Compare gameplay decisions and the first cumulative shortfall before assigning lost time to an end-screen effect.

- [local: interrupt-stack masks] Returning SP and matching update totals still allowed 21 wrong title wipe masks. Compare corresponding exits on independent clocks, including the actual interrupt return PC, stack and speed.

- [local: screen mask reads old stack] A graphics hook left $69 at $6010. The later wipe read it in place of $DB. Preserve scratch between events when checking this title.

- [tool nexclash.survey] A fixed-memory limit hid every proximity flag above BFFF in a 48K game. The full instruction map exposed three flagged figure calls.
- [local: title wipe] The wipe reads all potential low RAM tail locations. Advancing to its return preserved the whole game block and supplied 80 write-first bytes.
- [local: two independent health meters] The archive byte left life force at zero from the title. Blocking just the decrement path let it fill to 31. A separate death still ended all four mid-game runs.

- [local: attract timing] The same wipe-entry frame can give different masks. Matching the fractional frame at E89D reproduced all 1,656 operands.

## Friction

- reuse: [tool nexclash.survey] The coverage fix and cache revision apply to other 48K surveys.
- retries: [local: different title states] Both starts touch the printer buffer. The title-wipe return supplies a measured display-memory tail.
- environment: [none: the pilot interpreter, Next ROM and local reference files were available]
- hand-rolled: [tool nexclash.survey] The independent PC map diagnoses the earlier gate. Subsequent 48K surveys use the corrected limit.
- scratch: [local: private game fixtures] Input comparison, coverage replay, tail and trainer experiments depend on this title's addresses and stay in the pilot folder.

## Stage log

- 2026-11-28. Intake rechecked on base e759250. Original-release comparison, full caller census, two trainer controls and plain boot completed. Five supplemental recordings, two failed rendering experiments, one user brief. Coverage and stage 1 feasibility remain open.

- 2026-11-28. Round 2 on c8223230. Attribute boundary checks and dispatch review complete. The private NEX failed continuous stack and natural pace checks. No release stamp.

- 2026-11-28. Round 3 on 4dd6f601. Private hook stack and banked speed windows tested. Independent interrupts still leave different game-readable bytes. Sprite integration and the player release are blocked.

- 2026-11-28. Round 4. A controlled execution split identified the first pace regression. Native room and wipe paths repaired the opening stack trace. Later title and pickup stack counterexamples still block sprite integration.

- 2026-11-28. Round 5. Stage 2 timing round parked. The pilot report accounts for the archive update deficit and the remaining attract stack reads.
- 2026-11-28. Round 6. The update-locked pace check passes. Eight JNext cold-attract stack operands still differ. The release remains at stage 2.
- 2026-11-28. Round 7. Both wipe checks pass and three moving figures publish on the Next. Full-recording timing and composed pixels still block release.

- 2026-11-28. Round 8. First room and effects checked. Composed figure overlaps block release.
- 2026-11-28. Round 9. Source XOR checked. Archive overlaps and timing block release.
