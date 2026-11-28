# Metabolis (1985, Gremlin Graphics Software)

## Next session

Stage 2 has a private diagnostic with the original attribute shadow, a private hook stack and 28 MHz plot and wipe windows. The game reads stale interrupt-stack bytes as picture data. Independent clocks give different mask bytes even when both runs reach the same hook with the same SP.

Resume at the attract and pickup interrupt comparisons in Round 3. A fix must preserve the original interrupt's game-stack effects and timing during screen transitions. Keep the original TOSEC target and both trainers default off.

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

Three of the original four flags were figure calls. At D9DB the wizard is erased as he leaves the player's room. Nine initial continuations missed it. A closer start in room 55 and ordinary Q+O reached it in 76 frames. The pointed-hat figure can also be seen in room 40 at archive frame 3,167 (wizard-room-original.png).

Five new recordings in the Metabolis reference folder supplement the archive. No game state was poked to reach these paths. Each was independently replayed and its embedded start checked byte for byte. The attract recording starts from the original TOSEC file. The others start from the specified archive state.

| Recording | Start | Frames | New evidence |
|---|---|---:|---|
| metabolis-attract.rzx | Original title, no input | 2,089 | CBAA and CBBB each drew once. CBCE and CBDE each painted once. |
| metabolis-wizard-exit.rzx | Archive frame 4,063, Q+O | 76 | D9DB erased the visible wizard once. |
| metabolis-contact.rzx | Archive frame 16,870, no input | 125 | C7DA drew once after contact. |
| metabolis-rising.rzx | Archive frame 20,714, no input | 605 | F19F drew once with a modified row count. |
| metabolis-pickup.rzx | Archive frame 17,944, O for 184 frames then release | 429 | C9D9 drew 50 times and C9EF painted 50 times in room 60. CA0D, the refill on contact, had zero calls. |

Across 35,752 frames including shared prefixes and continuations, 25 of 29 literal CALLs to CFBB and all 14 literal CALLs to D79A ran. D2C4, D68B, E37D and E3BB had zero hits. D2C4 and E37D still trip the survey's proximity rule. D2C8 begins a different routine. E36B ends the attribute painter with RET. The four look like remnants of the active D265, F19F, DC55 and DC90 paths respectively. Following direct control flow from every observed upper-game instruction and all eight room-handler table entries visited 3,186 instructions and found no route to the four calls. This check uses the unmodified snapshot bytes. Round 1 left self-modified branches and computed returns open. The round 2 review below covers both.

## Design and verification boundary

Every moving figure, effect and pickup drawn as a figure goes on hardware sprites. Keep the game's colours, black lines, scenery, HUD and depth. Add no white outline. Keep the original update pace, interrupts and game reads. Start with DivMMC automap off and 128 sprite slots. Enhanced colours are deferred.

## Feasibility

CFBB alternates old and new drawing registers with EXX. E290 interleaves old and new scanlines or jumps to CFBB. E35F preserves bright cells and replaces ink elsewhere in a three-by-three attribute area. Two experiments tested whether a hardware overlay could use a single game-visible and player-visible attribute file.

1. Keep the original attribute paint. In 3,200 recorded frames the player painter made 20,173 stores and changed 1,295 attributes. Of those, 419 changed the ink of set pixels outside the player's 16-by-16 box. There were 5,459 such pixel changes counting repeated stores. A sprite confined to the player cannot hide those changes.
2. Suppress the figure paint. A shadow of cells tracked the value before E35F and discarded it on any other write. At D4F5, the original and clean values gave opposite answers to the exact test for 7 on 15 reads. The first was cell 5957 at frame 266, original 5, clean 7. At D0BA, 3,204 differing bytes left the bright-bit result intact. Over the full archive, 3,451 of 4,648 original D4F5 reads equalled 7 and 1,197 did not.

The missing component is a renderer that keeps the painted values for game logic while presenting clean scenery and hardware figures. A second attribute map or a separate display bank must account for tile writes, room wipes, attribute read-modify-write loops, partial XOR figures and their erasure. The probes above are counterexamples to the two simpler versions. Neither measures a finished split-display implementation. A diagnostic must return the original value for every gameplay read and show zero paint spill, then compare timing and sprite freshness at the player HALT at D3D1. The initial survey counted 15,000 interrupts. The room-60 pickup recording gave 104 complete DB04 updates. Of these, 103 took four interrupts and one took ten. From the first D3D1 wait in an update to the next interrupt, measured slack was 23,836 to 54,712 T-states (median 29,088). This budget applies to that wait in those updates. DDMA cannot expand one-bit figures or perform XOR. Any upload acceleration still needs an end-to-end timing comparison and a fallback.

Sprite integration and the release record are pending. On hardware, cold boot from the NXC menu, observe the loading picture, compare busy-room speed and sound, and watch the wizard cross a room boundary for a stale sprite. Check black detail on figures against bright and dark scenery.

## Round 2

### Attribute-shadow diagnostic

The 28 checked RAM sites in nexclash/metabolis.py enter 665 bytes of assembled hooks in the 48K alternate ROM. Page 27 at MMU slot 4 holds the 768 game-readable attributes at $9800. The hooks restore page 4 before rejoining. Figure paint at E35F and the two platform stores at D1F6 and D1F8 update the shadow only. HUD operations, room tiles, flashes and colour rotations update both files from their respective previous values. The plotters still XOR the original ULA bitmap. Sprite output is pending.

The graphics fetches and screen wipes can use attributes as source data. The wipes can also read the hook instructions as data. The page carries a sparse lookup of displaced game bytes and the original ROM fill. Frame-counter-indexed reads at D19F, D521 and F16A also use this lookup. The diagnostic boots from the checked original title wipe return. Its MD5 is `f14dc49208837c1a0d4e12f17dd0df94`. NEXLOAD simulation reported zero mismatches. The tail is 54 bytes at $4000. DivMMC automap starts off.

Each replay started from its paired snapshot. At each hooked instruction sequence, the verifier ran the assembled jump to its rejoin. It compared all 768 shadow bytes with the original and all 768 ULA colours with an independent scenery model at both boundaries. Every observed original attribute access was joined to a live hook span by PC, effective address, registers and frame. Four additional checks initialized the continuation scenery from its archive prefix. Wizard, contact, pickup and rising inherited 21, 84, 32 and 22 differing colours respectively.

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

D2C4, D68B, E37D and E3BB are unreachable through the original game's dispatch and returns. The analysis starts at the two BASIC USRs and the IM 2 handler. It follows both outcomes of conditional branches, calls and returns. It tracks pushed data separately from return words, follows the explicit SP reset at DF84 and treats Sinclair's IM 1 service as returning to its caller.

D740 indexes the handler table at C868. Every high-bit selector among all 256 byte-sized room indices names one of eight handlers. Collection sets bit 6 only on the separate item path. DB10 can be three NOPs or a CALL. DB4E copies the same target. D2C8 has three control-method targets and ECF6 has two interrupt targets. The six variable JR displacements stay in their plotter's shift or address-adjustment sequence. The plot calls supply D of 5, 6 or 7, including the sound wrapper at E6DA. The enclosure allows all values from 0 through 7. The other displacements use a masked two-bit index or an even offset from 0 through 12.

The check covered 3,218 instruction addresses, 158,316 instruction and stack states, 475 return edges and 21 dynamic call edges. It included every observed upper-game PC. No return consumed an opaque data word. Review covered 95 indirect store instructions, including 26 indexed actor stores. The room decoder has 184 strip selectors across all 256 room indices and emits at most 255 tiles per strip. Direct stores can modify 21 instruction bytes. Only the three bytes at DB10 can replace opcodes. Fifteen control-transfer bytes have direct writers and 13 changed in the recordings. A negative control inserted all four suspect addresses into dispatch and reached all four. The four exclusions apply to the original release's normal engine and ROM service.

### Continuous memory and pace

The room wipe at E024 reads the game's old stack as a bitmap mask. Earlier versions also read inserted jumps and overwrote a mask byte before fetching it. Restoring the original instruction bytes and fetching stack operands before a temporary push fixed the isolated events.

Keeping scratch bytes between events exposed a remaining error. In archive frame 266 the E345 graphics hook left $69 at $6010. In frame 715 E024 read it with SP at $602E. The original read $DB. The first masked pixel byte at $4B10 was zero in both runs. The first 1,500 frames produced ten wrong register returns at E024, with no changed masked output detected by that test. A release must preserve this game-readable stack history, including across interrupts.

With natural instruction timing, the pickup start and its 184-frame O hold produced 105 original updates and 74 diagnostic updates in 429 interrupts. The original intervals were 103 of four interrupts and one of ten. The diagnostic had four of four, 16 of five, 52 of six and one of thirteen. Starting at the title with key 1 held, the first update moved from frame 447 to 978. An optimistic model running hook instructions at eight times speed with zero switching cost recovered all 105 pickup updates and their sampled game state. It reached the first title update at frame 425 and diverged in sampled state on the 41st title update. This model has no assembled speed governor or interrupt-speed restoration.

All four diagnostic trainer builds booted, with byte differences of 0, 1, 1 and 2 from the default. At 600 frames after the first life update the gauges were 21, 31, 21 and 31. The heartbeat interval was 16 in all four of these runs. The stage 1 heartbeat and lethal-tick tests below distinguish the trainer. The loading SCR remains staged. The release engine, stamp, menu package, OverSpec capture and player test copy are pending.

## Round 3

### Private stack and interrupt timing

The 34 patch sites enter 1,119 bytes of ROM gateways. Page 26 contains the same gateways, 819 bytes of code and state, and the private stack at $2180. A gateway saves SP before any temporary call or push. It restores the original SP before executing displaced game stack operations. The wipe's PUSH DE belongs to the original game. Page 27 still holds the game-readable attributes. Page 28 supplies pristine high ROM when the game reads the active hook page as picture data. The two-byte jump at E8A7 preserves E8A9, the saved interrupt return in the TOSEC target. Simulated NEXLOAD passed for the 54-byte tail at $4000. Diagnostic MD5 `87a0441893a949a977562b72665ef693`.

The boundary test compares every ordinary RAM store and the stack from at least SP minus 256 through the game stack top. It counts interrupts inside displaced instructions separately. A balanced PUSH BC / POP BC at E345 failed at $601B in wizard exit.

Independent free-running clocks give a counterexample even at the same video frame, hook exit and SP. At attract exit 47 both runs had taken one interrupt and reached E8AE with SP $6038. The original interrupt landed at E8AA on the game stack. The diagnostic interrupt landed at $2283 with private SP $217E at 28 MHz. Five game-stack bytes differed, including $602E ($0A original, $73 diagnostic). In pickup frame 201 both interrupts ran at the caller's speed on the game stack. They landed at D113 and D134 respectively. Fourteen bytes differed at the same D118 rejoin with SP $6020. Moving only the interrupt handler to another stack would leave these two cases unresolved.

The title wipe read 138 bytes in $5FC0 through $6049. The two runs returned different masks on 21 reads. At $601C the original returned $DB and the diagnostic returned $07. Both masked zero at $4B1C. None of the 21 differing masks changed an output for the same input pixel byte.

### Pace and patterns

The standard speed macros latch and restore the programmed speed. The paired plotters and the 6,144-byte wipe passes keep 28 MHz across their original inner loops. The title mask processes a scanline per hook. The colour wheel processes a 640-cell sweep and spaces the updates across the original loop time. An initial per-cell version used about 307 original-clock T-states per CFF3 fetch and made 73 updates in 429 pickup interrupts. A complete-figure clock window brought this fetch down to about 85 T-states. In 16 pickup frames, 38 complete plot windows restored the caller's clock at each of the four incoming speeds.

In free play the original and revised diagnostic each completed 105 updates in pickup, 31 in contact, 150 in rising and 19 in wizard exit. The pickup room transition still took 12 interrupts against the original's 10. Attract made 768 E706 iterations and finished 13 wipes on each side in 2,089 frames. The original and patched first wipe finishes were frames 29 and 23. With key 1 held at the title, both completed 214 updates in 1,300 interrupts. The first update moved from frame 447 to 444. On the revised title test, 281 interrupts entered at 28 MHz. These measurements use a fractional-clock SkoolKit model, without ULA contention.

The six recorded-state runs checked 3,739,477 hook exits, 4,124,378 attribute accesses and 5,110 placement reads. There were zero attribute or placement mismatches. Temporary hook instructions left no scratch in game RAM. The wipe's original 258,048 pushes accounted for all 516,096 bytes written below entry SP. The original interrupt ran inside 867 reference spans. Omitting the interrupt in the isolated branch produced a different stack window on all 867. The 449-frame regression read $DB again at $6010. Both bytes of a graphics word were also checked at all 65,536 possible HL values, including the wrap at $FFFF.

The archive RZX executed 7,344 DB04 entries. Holding the last observed port values gave 4,097 original and 2,360 patched updates without ULA contention. With 48K contention at the base clock, the original matched all 7,344 update entries in the recording (7,341 distinct frames with updates), and the diagnostic reached 3,297 in 32,428 interrupts (55.11% difference). The same model gave 154 versus 212 updates from the held-key title, with first updates at frames 473 and 455. In attract mode both counts were 768 and both sides completed 12 wipes. At the same 47th exit, 14 game-stack bytes differed. The title wipe read different values on 19 of 138 stack-area mask reads. All four shorter gameplay clips retained their original update totals.

The offline pattern check traced 1,917,074 source rows. Packing the target snapshot's 378 observed row-address sequences produced 358 distinct four-bit tiles occupying 45,824 bytes. Ten keys differed from their target data and five showed multiple live images. The packed ink masks need a live fallback and a verified opacity mask for black detail.

All four private trainer NEX files booted. Default, life only, heartbeat only and both differed from default by 0, 1, 1 and 2 bytes. The life readings 600 frames after the first life update were 15, 31, 15 and 31. Heartbeat was 16 throughout this title check. At +300 frames from archive frame 1,000 the four diagnostic life/heart readings were 29/14, 30/14, 29/15 and 30/15. The loading picture is staged. Sprite output, composition proof, release record, stamp, NXC and test copy are pending.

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

- [local: interrupt-stack masks] Returning SP and matching update totals still allowed 21 wrong title wipe masks. Compare corresponding exits on independent clocks, including the actual interrupt return PC, stack and speed.

- [local: screen mask reads old stack] A graphics hook left $69 at $6010. The later wipe read it in place of $DB. Preserve scratch between events when checking this title.

- [tool nexclash.survey] A fixed-memory limit hid every proximity flag above BFFF in a 48K game. The full instruction map exposed three flagged figure calls.
- [local: title wipe] The wipe reads all potential low RAM tail locations. Advancing to its return preserved the whole game block and supplied 80 write-first bytes.
- [local: two independent health meters] The archive byte left life force at zero from the title. Blocking just the decrement path let it fill to 31. A separate death still ended all four mid-game runs.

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
