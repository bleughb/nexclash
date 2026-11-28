# Heartbroken (Atlantis Software, 1989, 48K)

## Next session

Stage 2. Both display replays and the matched archive interrupt budget pass. With normal OverSpec interrupts, four handlers exceed the native cost and all player intervals differ. The first wait in interval 302 is late even with both raster waits removed. The owner test copy is the round 2 border diagnostic.

## Inputs and start

- Original target `Heartbroken (1989)(Atlantis Software).tap`, 54,856 bytes, MD5 `7d3b5f6c8fefaa84eba29cfb6b1cc2b5`. All 10 TAP block checksums pass. `heartpic` supplies 6,912 bytes at file offset 383, MD5 `99169ef4e624a5fc13a890bce794e88a`. Use that offset for `build_screen`.
- The archive RZX has one start, 24,894 frames and zero desyncs. MD5 `f211b806481ce52d8acc31d99ea8fb2c`. Its embedded Z80 is 49,216 bytes, MD5 `eabd89a2fd007bccfd3dddb7aecf558b`. PC $0038, SP $61CC, IM 1, return $FE4E.
- The loader writes `heartmain` to $61E8, then overlays its first 6,912 bytes with `heartplus`. Of the 40,472 resulting bytes, 40,459 match the recording's start. Independently loading the TAP to $FE4E brings this to 40,467. The five differences are at $A478, $A47A, $EB15, $EB17 and $EB19. Both archive trainer sites and the extra firebolt site match the tape.
- The toolkit's standard TAP1 table uses 52 copies and 795 residual bytes across 41 sites. One site contains the 12-byte copier that BASIC assembled at $5B00. The private tape probe takes those 12 bytes individually from the actual BASIC DATA literals. The revised table has 64 copies, 40 sites, 783 residual bytes and a length of 1,686 bytes. TAP1 decoding and all 49,152 RAM bytes match the archive start. This is a tested table recipe. The ownership diagnostic uses this table.
- The supplied Stage 0 survey reports 15,001 frames, 14,244 accepted interrupts and a passing caller gate. The stack reached $61A4. The plain build also boots with its 79-byte tail at $5F00 through $5F4E and the printer buffer restored. With the supplied Next ROM, both normal and NEXLOAD boot checks returned zero differences. Whole-game tail safety remains open.

## Decisions

The default build must use hardware sprites for the player, enemies, projectiles, effects and pickups drawn as figures. Preserve the game's colours, black drawing lines, original overlap order, timing and screen reads. The scope excludes a white outline and Enhanced colours. Start with DivMMC automap off, clear all 128 sprite records, and leave the trainers off by default. Keep scenery, HUD and text on the ULA. No compromise to depth or update rate has been approved.

## Feasibility

$F8DD dispatches through HL. The masked figure renderer is $E700. It assembles the image and mask at $5B00, shifts them horizontally, reads a saved background byte, then writes the result to the live ULA. The two forms are 24 rows of four destination bytes and eight rows of two bytes. Their masks start 96 and 16 bytes after the corresponding image. A scan of a 400-frame gameplay slice found all 192 scratch bytes written before their first read. $E706 clears the scratch area, $E717 populates it and $E740 shifts it.

| Original archive check | Measured result |
|---|---:|
| Masked draws entered and returned | 9,333 each |
| Large / small form | 8,367 / 966 |
| Immediate callers $CCCB / $C71A / $C5D6 / $C86E | 8,277 / 966 / 60 / 30 |
| Destination bytes predicted from the mask, image and saved background | 818,688 of 818,688 |
| Distinct masked source addresses, including the blank at $FF58 | 24 |
| ROM firebolt prints traced through $CC33 | 773 prints, 6,184 rows |
| Full playfield saves / restores | 128 / 5 |

1. **One whole sprite per draw.** A later rectangle writes saved scenery even through transparent pixels. The full-replay probe found 388 partial overwrites of earlier masks, even discarding its history on other bitmap writers. At frame 3014 the firebolt eraser covers 40 of the 472 previously visible mask pixels of the figure from $8AB0. Keeping the whole figure shows the extra 40. Hiding it drops the other 432. See `draw-proof.json` and `partial-erase.png`.
2. **Clip earlier figures at each later rectangle and treat saved pixels as scenery.** The save at frame 23584 takes 408 masked figure pixels with it, following the one draw from the $E2E0 caller. Three later blits restore 387 figure bits in total through their transparent areas. The first is at frame 23777, destination $4827. That count includes repeated restores. The ROM firebolt uses the normal character printer, separately from $E700. See `backing-proof.json`.

The supplementary death recording independently reproduces both failures. Its 950 frames contain 605 completed comparable plots (58,080 destination bytes, zero mismatches) and 17 partial overwrites. All three saves captured figure bits. A total of 173 later plots restored 1,802 bits. The first save was at frame 382, and the first such plot followed at frame 384. A 606th plot entry is at the recording boundary, without a complete plot comparison.

**Stage 1 design requirements.** A renderer needs to retain figure identity and colour for both the live pixels and their saved copies at $9500. It must implement partial erases, restore surviving pixels in order and include figures drawn by the ROM printer. Classify the remaining printed pickups separately from scenery and HUD. The next host experiment must reproduce the two counterexamples and check ownership after each draw, save and restore across both recordings. Then measure a whole assembled update, including worst-case uploads, interrupts, freshness and sound.

**Timing.** In frames 3000 through 3399, 101 intervals between player draws at $C682 took 147,459 to 2,156,800 uncontended T-states, median 191,666. The idle probe found zero HALT or self-jump idle T-states. It also saw 4,050 even-port writes at $E806, 180 at $FF01 and 120 at ROM $03E1. That sample supplies no safe wait budget. A separate early probe at $AA36 measured only three long intervals and is unsuitable for measuring player draw cadence. DMA could upload prepared patterns. Neither ordinary DMA nor DDMA performs the mask and saved-owner calculation. CPU and core-gated DDMA costs remain unmeasured.

## Ownership diagnostic

Round 1, retained for comparison.

The adapter hooks the aligned mask and the ROM character printer. Player, indexed enemies, rescue, explosion, bolt and indexed printed objects have distinct owner IDs. Each native playfield sample stores its owner and its ink/paper bit. Mask holes take the label from the actual $9500 backup. A save copies live labels to the paired save plane. A restore copies them back. The game continues to read and write its original bitmap and attributes. Aligned 16 by 16 tiles pack the surviving samples of every owner into 4-bit hardware patterns. Transparent samples and opaque black use different indices. The startup hides all 128 slots. Empty tiles are hidden on update.

Build with `python -m nexclash.heartbroken heartbroken.z80 heartbroken-diagnostic.nex`. The 13 game sites and the replacement ROM entries are guarded. The work page is 30. The live, saved and packed pages are 32 through 35, 36 through 39 and 40 through 41. The diagnostic uses bright white from the game's empty tile plus opaque black. The masked routine supplies a stencil and image but no independent colour. The instruction gallery contains normal and bright white. Release colours for these figures remain open.

The archive model matched 818,688 destination bytes in 9,333 masked draws. It carried 408 figure bits into saves and 387 out through subsequent draws. The death model started after a matching 4,800-frame prefix. It matched 58,080 bytes in 605 completed draws and recovered 1,802 figure samples. OverSpec ran 55,163 paired native hook calls on archive states and 981 on death states. The last death call extends beyond the recording. All 55,163 archive and 980 completed death presentations matched the independent owner and sprite checks. The paired calls matched every address and value for 896,837 and 15,256 screen reads in order. All 24 compared CPU state fields agreed at each return. The refresh register was outside that comparison. Interrupts were excluded inside the isolated calls.

A separate 1,900-frame run used physical-frame interrupts and the same keys in each NEX. The original reached player drawing 352 times, the diagnostic 353. Median player intervals were 226,522 and 224,498 T. The third sampled sound routine ran 94 and 90 times respectively. The 28 MHz masked hook repays time by geometry and horizontal shift. The CPU uploads 128 bytes per dirty tile. DMA and core-gated DDMA upload costs remain unmeasured.

The interim check failed at $E750 before the first original bitmap store. The erase had already removed 40 enemy samples from native sprites. On the still-live ULA bitmap, 21 samples resolve to bright red instead of the diagnostic white. Holding the previous slots through the final store gives 26 wrong colours in a separate counterfactual. Exact scanout visibility needs a raster trace. A separate archive census found 20 pickup paints that changed cell ink or brightness in 1,240 writes. At those writes, all 721 unowned sample colours agreed. Their later appearance until repaint remains open. Animated characters inherited bright red or bright yellow on all 4,960 original prints. The bolt also inherited the cell ink. Pickups explicitly used bright white. The stage record excludes this renderer from release verification.

## Border and colour diagnostic

The game owns the logical screen in bank 5. Bank 7 supplies the displayed ULA screen. Masked writes, figure and scenery glyphs that touch a live tile, and full restores lock publication until their bitmap and ownership changes are complete. At IM 1 the next eligible border copies 6,912 bytes with ordinary DMA and uploads the dirty sprite patterns at 28 MHz. An interrupt during a locked draw retains the preceding picture. A clean frame reuses it. Title strips and direct colour fills request refresh across interrupts. The title code at $95F6 is overwritten by the first playfield save, as in the original. Slot paging, speed and the selected NextReg are restored on interrupt return. DDMA is unnecessary for this linear transfer.

The instruction gallery routine at $A332 prints the upper left four cells of a 24 by 24 pose in bright white and the remaining five in normal white. The hero, princess, warlock, demon, ogre and guard each have a gallery pose that matches a gameplay source bit for bit. The candidate applies this source-relative lighting to the other large poses, including explosions. These additional poses have no separately established brightness map. Masked paper keeps the game's black lines. ROM figure glyphs use the ink selected by PO-ATTR, with clear holes. Two extra pages, 42 and 43, retain packed colours across saves. A check from all 20 changed pickup paints through later bitmap and attribute writes found zero wrong colours in 66,297 unowned sample observations.

The 40-pixel erase passed before the first bitmap store and through the last. Forcing the two layers apart reintroduced 21 and 26 wrong colours. OverSpec decoded 55,163 archive and 980 death pictures at drawing boundaries. Sprite colours, live and saved owners and empty slots matched every time. The extended ROM check includes the attribute write. The paired calls agreed on 935,561 archive and 15,627 death screen reads. In a separate continuous run with interrupts at the original RZX instruction boundaries, 11,630 archive and 585 death border commits completed before active paper. The archive also reused 8,446 clean pictures and held 2,634 locked interrupts. The death counts were 178 and 161. The longest observed archive copy and sprite upload took 11,322.25 T.

Both NEX files followed all 24,894 archive frames, consumed the recorded port inputs in order and matched the logical screen at every frame boundary. The six sound sites made 2,558,126 port writes and 140,352 EAR transitions in the same sequence. Of 140,351 edge intervals, 2,810 differed. Over 5,439 player intervals, the original median was 195,251 T and the candidate median was 201,567.625 T. On the recorded instruction path, cumulative time between the first and last player entries increased by 5.72 percent. Charging glyph and border work to later masked waits improved the interval median from 223,338.875 T. In 1,900 uninterrupted frames under the same scripted keys the original reached 352 player entries and the candidate 361. These measures still fail the timing requirement.

The source is on branch `pixel-ownership`. The pinned profiles reproduce the round 1 diagnostic and this candidate separately. Candidate NEX MD5 `c78a54b6f3f86f2ad547165c7a3c377a`. The 17,058-byte diagnostic NXC targets the original Atlantis tape, displays its loading picture, and passed all eight trainer selections in both gameplay encounters. The all-off menu run, captures and tested package replaced the prior diagnostic in the owner test folder. The release verifier and sprite stamp remain open.

## 48K timing experiment

Build the experimental NEX with `python -m nexclash.heartbroken --timing heartbroken.z80 heartbroken-timing-test.nex`. MD5 `93c8a5b09e79fd33143f7938636441e0`. The opening runs the original Sinclair ROM and live ULA. The first figure producer or save selects the prepared ROM and shadow screen. Empty mask bytes copy the saved owners and packed colours. Fully covered bytes take the actor and image bits directly. Short queued cell lists copy the bitmap and attributes in the border. Long lists and direct screens use the full DMA path. Only queued hardware tiles are visited. Visible tiles use ordinary DMA to the pattern port. The two raster windows include the original masked draw and the 400-iteration compiled delay at $C89D. The speed returns passed at all four settings for nine foreground calls and two IRQ cases.

Archive and death display checks passed again with 55,163 and 980 decoded pictures. The archive made 11,027 sprite-mode commits. The death segment made 585. The earlier reference NEX used OverSpec's stand-in ROM and its matched-path runner kept the boot video geometry. Round 3 uses the Sinclair 48K ROM on both sides and 312 lines of 224 T. All 4,235 complete opening beeper gaps matched exactly. Across the archive, 1,799 of 140,351 gaps exceeded one line. All 5,439 player intervals differed. The medians were 194,987 T in the original and 175,177.125 T in the trial.

At frame 3017 both machines accepted IM 1 at $E809. The original handler took 882 T. The trial serviced 18 queued cells and one pattern and took 1,482.875 T. The EAR gap grew from 1,534 to 2,134.875 T. Disabling both raster waits produced the same gap, although it left at least 12,550.25 T spare in every full player interval. The present must fit before this edge. A later wait cannot correct it. With natural interrupts from frame 4800, both machines accepted 1,174 of 1,199 fully observed pulses. All 25 missed pulses in each landed with interrupts disabled in the original sound code. The 1,200-frame branch made 364 and 383 player entries. Physical Next testing and sprite release verification remain open.

## Round 4 timing

The timing candidate stages sprite bytes in unreferenced hardware patterns while the producer lock holds. Visible slots keep their bindings until the border. Short ULA and sprite-attribute changes can be prepared during the compiled delay or before the foreground tone. At frame 3017 only seven shadow bytes differ. The complete IM 1 body takes 882 T and the surrounding EAR gap takes 1,534 T, both exact. All 1,179 scheduled interrupts during this tone routine match the original handler duration. MD5 `ada2e0101fd3ba349d508dca3c93d601`.

The matched-path runner now applies the delayed contention-register transition after boot. On this clock the original archive median is 204,881 T. All 5,439 player intervals differ in the candidate, whose median is 180,923.625 T. Of 140,351 EAR gaps, 1,622 differ by more than 224 T. Independently, normal OverSpec frame interrupts reproduced all 5,440 archive update screens and all 2,558,126 even-port writes in order. That route took 24,894 fields originally and 23,738 in the candidate. All player intervals differ there and 3,919 EAR gaps exceed tolerance.

Both display checks passed with 55,163 archive and 980 completed death pictures. The archive and death runs matched 935,561 and 15,627 logical screen reads. In frame 2394 the store at $DE5A cleared attributes $5842 through $5846. The next border published those five bytes at frame 2395. The 6,912-byte DMA alone took 5,184.75 T against a total original handler budget of 882 T. At frame 5482, even the deduplicated list of 36 cells took the handler to 2,920.5 T. Capture the direct writes and prepare both transfer paths earlier. A separate DMA probe distinguished all 224 starting T offsets within a line. The runtime still needs native return times for the different plot, delay and interrupt paths.

## Round 5 timing

The experimental NEX has MD5 `e39285f76c0def75b3ccf0adc616b26d`. The hooks queue changed words and sprite bindings while the original writes proceed. An interrupt can publish the complete logical screen in bank 5. Before the next foreground screen store, the renderer updates hidden bank 7 and returns the ULA to it. An interrupted room clear or LDIR publishes the part already written. Both recordings had zero wrong pixels, zero stale slots and matching native screen reads.

All 22,710 completed archive interrupts took between 0 and 191.75 T less than the original, including acknowledge where present. Frame 2395 published five changed attributes in 749.625 T and frame 5482 published 236 changed bytes and 14 sprite bindings in 753.375 T. Both original handler bodies took 882 T. The frame 3017 beeper gap stayed at 1,534 T. OverSpec's free-running replay reproduced all 5,440 update screens and 2,558,126 even-port writes. Four of its 19,972 gameplay handlers exceeded the original 895 T including acknowledge. The longest took 1,023.375 T inside the room attribute LDIR.

All 5,439 player intervals differ on both clocks. Of 140,351 beeper gaps, 1,619 exceed 224 T on the archive schedule and 3,957 in free-running OverSpec. Disabling the two raster waits leaves every scheduled player interval early, yet 421 first wait arrivals are still late on the physical clock. At interval 302 the original reaches $C89D after 80,861 T and the no-wait build takes 91,225.75 T. Another 131 player intervals never call $C89D. The next timing change must address the foreground paths leading to these deadlines and the sound edges between them. The round 2 diagnostic remains in the test folder.

## Cheats

The game's archive POK file has two entries. The separate `heartbroken-checked.pok` records expected original bytes for all three candidates. Its MD5 is `a8ab6b29593c5079bd0cfd6620ad8a13`.

| Trainer | Code check | Result in play |
|---|---|---|
| Infinite lives | $D46D changes a store to a load of the lives word at $E64E. | Contact normally took 3 lives to 2. With infinite lives it stayed at 3 and play resumed. |
| Immunity | $CC9C returns from a successful contact test before the death handler. | Contact returned to the caller, lives stayed at 3 and player drawing resumed. Coverage is this damage path. |
| One-hit firebolt | At $C430 the four-byte subtraction becomes a load of signed stamina −1 followed by a NOP. The original store, threshold and defeat animation still run. | The same shot normally took stamina from 1 to 0 and the enemy survived. With the trainer it reached −1, played the defeat effect and returned to player drawing. |

All eight on/off combinations were tested from **before** contact and **before** the shot, 16 encounters in total, in the unconverted game with normal interrupts. Both scenarios used released keys after archive frames 4800 and 6050 respectively. The original recording reaches neither archive trainer site. The 950-frame supplementary recording replays without desync and reaches contact once, the death animation loop three times and the lives store once. Its MD5 is `3770ffc116a7d2a5a63e04277e2036cc`. Its own start's MD5 is `5f07db198d052f30a94915e96872125d`. No trainer was dropped. The firebolt trainer was derived here. Publication history is unknown. The diagnostic also passed the same 16 encounters using all eight applied NXC variants.

## Hardware checklist

For a future release build, check that selecting the original TAP displays its loading picture, the game starts with clean sprite slots, and the all-off run keeps its original pace and sound. Check the firebolt crossing an enemy, the death effect, pickups, room changes and the rescue scene. Look for missing black lines, stale pieces and visible sprite updates. Try the three trainers separately and together. The owner test folder contains the round 2 border diagnostic, the original tape and six menu-to-play captures. Physical hardware and release verification are pending.

## Lessons

- [local: beeper deadline] Match the Sinclair ROM and settled 48K timing first. Charge a dirty IM 1 to the two surrounding EAR transitions. A faster whole player interval can still contain a late transition.

- [card patch.pixel-ownership §Verification] Save identity and colour through partial plots. Compare hardware slots inside the draw as well as at its return.
- [local: masked ink] Gallery BRIGHT commands supply source-relative shading. The pose at $8720 exactly matches the gallery hero. The room attribute can change inside one figure.
- [local: sound coverage] Trace every even-port write at the latch. The three sites sampled in round 1 missed 2,436,240 writes in title music.
- [local: border and timing] An old complete picture survives an interrupted erase. Repaying a border copy at the next masked call still leaves measurable gaps between sound edges.

- [local: compiled USR dispatch] The $F8DD call count combines unrelated operations. Reconstructing the $E700 output predicted all 818,688 destination bytes.
- [local: rescue-scene save order] An empty $FF58 firebolt-erasure mask restores a whole rectangle. A saved screen can also contain the rescue figure.
- [local: Atlantis tape loader] The cassette stores the printer-buffer copier in BASIC DATA. Twelve tape-copy entries reproduce the machine instructions.
- [local: archive walkthrough route] The successful archive walkthrough misses both trainer sites. Releasing the keys after frame 4800 reaches a natural death.

## Technique use

- patch.pixel-ownership: used

- detect.buffer-layout-producer: used
- detect.tracked-unit: used
- detect.pacing-structure: used
- detect.routine-removal: helped
- patch.scratch-redirect: no help: the destination is the live ULA and the saved buffer can itself contain figures
- tools/probes/rzx_census.py: used
- tools/probes/pacing_census.py: used

## Friction

- reuse: [local: self-modified plot dimensions] The two geometry modes and BASIC literal positions are specific to this release.
- retries: [local: title precedes the plotter] Replaying a slice that begins during play exposed all 192 scratch bytes. The first 2,001 frames touched only two.
- environment: [none: the supplied interpreter, ROM and inputs worked]
- hand-rolled: [local: renderer-specific save and erase order] Per-pixel ownership probes identify the exact erase and restore cases for a design review.
- scratch: [local: the counterexamples use this game’s code] Retain the game-specific probes and their JSON results with the private pilot evidence.

## Stage log

2026-11-28. Intake confirmed and Stage 1 feasibility investigated, one session, about 10 minutes of machine wall time, roughly 60 tool calls, no user rounds. The maintainer owns Git writes. The review point is the pair of failed depth experiments above.

2026-11-28. Stage 2. Assembled the ownership diagnostic and measured archive, death, pace and trainer cases. The firebolt crossing is the release gate. Reproduce it with `crossing_check.py` in the pixel-ownership pilot run.

2026-11-28. Stage 2, round 2. Tested the bank 7 border present, gallery and ROM colours, whole-archive sound and pace, and the packaged trainer branches. Display checks pass. Original timing remains the release gate.

2026-11-28. Stage 2, round 3. Built the 48K timing trial and checked both displays, all archive intervals, interrupt acceptance and the no-wait control. The pending tone interrupt blocks release.

2026-11-28. Stage 2, round 4. The frame 3017 sound fix and both display replays passed. The scheduled and free-running timing gates failed. The round 2 test package remains installed.

2026-11-28. Stage 2, round 5. Dirty screen and sprite publication passed both recordings and the matched interrupt budget. The physical player, beeper and slower-handler measurements still block release.
