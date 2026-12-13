# the_sacred_armour_of_antiriad (48K, Palace platform adventure: hero, sprites and scanner panel)

Techniques: `patch.pixel-ownership`, `patch.attribute-shadow`, `detect.tracked-unit`, `patch.tail-restore`

## Next session
STAGE B1 (2026-12-14): the attribute shadow is built and boots; sprites are not added yet (stage B2). Sites table docs/sites/the_sacred_armour_of_antiriad.json (23 patched sites), hooks in the alt ROM image, shadow in Next page 26. `auto --quick 2000`: plain and shadow builds boot OK, per-hook differential IDENTICAL (anim 546, paint 1,717, unpaint 1,703, readers C31A 1,286 / C3A9 20 / C3B3 20 / C60F 794 / C61A 794 / C624 2,221, room copy 6, tile 1,474). `--quick 3500`: IDENTICAL on 20 of 23 hooks (adds convert 6,656, HUD writers 1,296 / 648 / 162 / 212 / 4 / 4, rect 15, block fill 2). Not reached in 3,500 frames: the C310 reader (first frame 13,415), table store (27,050), plane fill (27,817).
Next: sprites (draw sites below, pattern cache), then the B2 verifier (unit cases for the unreached hooks, negative controls, the visible-map model M against SC3).
Inputs: game snapshot (sha256 3d5a1179cd02), one human recording of 28,453 frames. Owner's "Defaults" answer (2026-12-10) applies.

## Snapshot and start (0b)
48K, PC 0xAC2E in RAM (game running), IM 2 (vector 0xFEFF -> 0xFDFD -> 0xD2C1), DI, SP 0xFFE2, border 0. Plain game.nex: no proven-safe tail location (converter default), simulated boot OK. Recording is human-played.

## Suitability and coverage (stage 0)
Moving figures: yes (hero, flying and ground enemies, effects, scanner panel). GATE: CHECK, 1 unreached CALL site 0xD77E to 0xD436 (the HUD scanner window copy, not a figure plotter). Exit met: yes.

## Observations (basis; scope: this recording)
- observed: update at 0xB4D6: erase 0xBD85 (XOR 0xBE1A with the saved delta), draw 0xBCFD (masked: new = (old AND mask[0x6300+g]) OR g, undo delta new^old at DE+256) or 0xBD2C (OR), then 0xBDF3 restores attributes (0xBCDF) and 0xBCC0 paints them. The sprite is exactly the graphic bits g, contiguous at DE; the ULA keeps every write.
- observed: frame-wait pace, one HALT site 0xB4E6 (mode byte 0xE473 = 8); 28,237 interrupts accepted in 28,453 frames; the ISR (0xD2C1) uses AF', up to 22 bytes of stack below SP, touches slots 0, 5, 6, 7 only.
- inferred: attribute colour is cell-level, figures clash with scenery colour (teal blocks).

## Round 2: attribute shadow (design) - scope: whole recording, 28,453 frames
Method: simulated replay with a per-PC census of every access to 0x5800-0x5AFF, a per-address read/write/fetch count of all 64K, the model checks below, plus a static scan of the whole image for address constructors and fills.

**Builder.** One shared builder, 0xCACA (LD A,H; RRCA x3; AND 3; OR 0x58; LD H,A; RET: keeps L, destroys A and flags), 11 call sites: B581 painter setup 26,481; C2B4 443; C30D 85; C317 6,856; C38B 3,251; C3AF 959; C445 3; C606 4,578; C617 4,578; CAE0 tile 49,141; DB06 9. The painter has no builder of its own: its HL comes from B581 and is stored in the IX record (+37/38, +39/40). But the Lancelot rebase (move the builder so every pointer lands in a shadow) is IMPOSSIBLE: every byte 0x5B00-0xFFFF is read at least once in the recording (checked per page, no untouched run), so no CPU address range exists for a shadow, and rebased pointers would also be read as data by the cosmetic readers. Other builders: 0xCAAC (size arithmetic only), 0xD073/D085 rect fill (D762, 27 calls), 0xBBF0 buffer 0x5B00, the 6 attribute addresses at 0xDFD7. Of 143 words in data with high byte 58-5A, 118 are coincidences; the rest are the sites listed here.

**Readers (logic, all rows 0-16, max 0x5A1D).** C313 85; C31A 6,856; C3A9 959; C3B3 959; C60F 4,578; C61A 4,578; routine C622..C634 reads (HL) at C624 and C627, 15,131 calls from C2BA, C31F, C391, C44B, C60C; painter compare BCC6 334,633; CPIR D7FF 8,704 (bg changer D78B, 5 calls); animation DB4A reads DB5D/DB5E/DB81 (pointer from DB09, cells 0x590E-0x59D2). Cosmetic readers: E001 (death dissolve, frames 27,646-27,815, reads memory as noise into screen pixels) and the D452 copy (172,512 calls, 1,232 reads in the attribute range, noise). Both differ between M and S only on painted cells, so they are visual only and are not hooked.

**Writers (whole recording).** Painter BCCC 317,254 and BCEB 316,143 (values only 3 or 6); CAE6 tile 49,141; BC09 LDIR 512 bytes from the 0x5B00 buffer 30,720 (60 room redraws; the buffer is also sprite-shift scratch at C68E and BB98 fills it with bg); HUD D5D2 62,808 (0x5A37-0x5A79), D6FD 31,404, D60F 7,851, D8EE 7,901, D90A and D913 4 each; D08E 405 (rect fill); D0A7/D0A8 fill block (callers D09B 10, D889 1); D06C/D06D whole-plane fill via D060 (1 call, A=3, frame 27,816); DFC5 1,734 (72 calls, table); D803 6,573 (CPIR convert from D7FF, callers D79F 5, D94A 24); DB5D 26,294, DB71 16,450, DB81 10,052 (animation read-modify-write). UNREACHED but present: CC4A/CC52 (HL=5A46 BC=5 A=64), D249 (HL=5ACB BC=11), D2B9 (HL=5A00 BC=256 E=1 A=3), DBC2 (whole plane A=5), BBEA (HL=5800 BC=512, value 0), D169, D172. Painted cells hit by a non-painter write: BC09 2,797; CAE6 472; D803 129; DB5D 904; DB71 567; D06D 37.

**Painter range.** Stores reach 0x5A91 (row 20): 311,215 in rows 0-15, 6,039 in rows 17+ (a 3x3 block, frame ~11,978). Logic readers only ever read rows 0-16, so a reduced S (rows 0-16, HUD writers not dual-stored, 11 fewer sites) is an option; the design below keeps the full 768-byte plane for exactness.

**Design (chosen).** S = a 768-byte plane in a Next RAM page mapped at MMU slot 4 (0x8000-0x9FFF) only while a hook runs, then restored; interrupts stay on. Proof it survives: the ISR never touches slots 1-4 and unlocked 7FFD writes reset only slots 0, 1, 6, 7 (survey). The game's own plane at 0x5800 becomes M (the visible map, scenery only, so the ULA keeps scenery colours); pointers stay 0x58xx, so no pointer-as-data leak. The painter writes only S; the figure colour D is a sprite colour. Prior art: Cauldron (page swapped at slot 4, `games/cauldron.md`). Hook code lives in the alt ROM image. About 23 hook sites:
- 7 reader sites with S reads: C313, C31A, C3A9, C3B3, C60F, C61A, the C622 routine (displaced whole instructions, e.g. C31A displaces `7E 08 01 B7 FA`).
- D7FF CPIR replaced by a hook running the original semantics on S and, independently, on M (callers restore registers, exit state need not match); the animation routine DB4A likewise (independent chains).
- Painter: BCC0 and BCDF hooked wholesale on S (IX+0 flag buffer pointer from D3C1, IX advance kept).
- About 12 dual-store writer sites (M store kept, an S store added): CAE6, BC09 (second LDIR into S), D5D2, D6FD, D60F, D8EE, D90A, D913, D08E, D0A7/D0A8 (fill routine with an attribute-range check), D06C/D06D, DFC5, plus conditional D803 and DB5D/DB71/DB81 replicated on S.
Register/flag effects: every site is a JP to a stub that executes the displaced instructions and returns with registers and flags as the original (stub stack 4 bytes); readers keep A and flags as the original CP/LD would leave them; CACA callers need nothing because the pointers stay 0x58xx; the page map is saved in a hook byte and restored (about 100 T per entry).
Tail: no free memory; use `patch.tail-restore` (tail at 0x5B00, backup in the alt ROM, restore before the game starts; 0x5B00 is a play-time scratch buffer so the restore must precede it). To be confirmed at build time.

**Proof plan.** S: the hooks' writes to the shadow must equal the original's plane at every logic read (replay compare at each reader PC). M: the visible plane must equal the original with the painter's writes removed (scenery only). SC3 (not strict SC): the scenery-only map evaluated by the conditional and RMW writers (D803, DB5D/DB71/DB81) on their own map, painter ignored. Strict SC (original writes except the painter) is the WRONG model here: bg 0x6598 is written only 5 times and CPIR skips painted cells, so strict SC leaves stale old-bg cells (16,451 restores wrote 3 where SC=6; 599 wrote 6 where SC=3; traced at frame 2,747-2,751). Negative controls: drop one dual store (e.g. CAE6) and the S compare must fail; drop the D803 replica and SC3 must fail. Reader and hit counts above are the coverage numbers.

**Cost.** Estimate, not a pace run: about 70M T extra against about 2G T over 28,453 frames, about 3.5 percent (painter about 32k calls x about 100 T; about 33k logic reads x about 150 T; about 110k HUD dual stores; BC09 60 x about 10.7k T). Pace frame-wait, so the budget is the idle time, but a pace run must confirm it.

**Figures.** Draw sites 0xB53E (masked, CALL BCFD), 0xB543 (OR, CALL BD2C), 0xB5E3 (XOR, CALL BE1A, return B5E6; BE1A is also called by erases BDC7/BDEE and C957). Counts: masked 8,606; OR 7,863; XOR 10,012; erase BD85 24,072, BDCF 7,142. 13 object records; hero 4x42 masked. Work buffers are page aligned (0x6100/0x6200). Sprite peak (approximate, from the draw log) 37 tile-sprites live at once, 10 live figures (frame 8,499), the hero 2x3 tiles. Per-frame draw peak 12 distinct tiles (frame 13,782). 16x16 patterns: keyed on the SHIFTED draw buffer there are 47,427 distinct (far over the 128 limit); keyed on the unshifted source graphic there are 4,840 distinct (XOR 449, MASK 2,578, OR 1,842; 65 draw shapes), still over 128, peak 35 live. So the 128 pattern limit is the biggest cost risk: needs the pattern cache (`optimise.pattern-cache`, `asm/lib/hlib_pcache.asm`, lesson sprite-vs-pattern-limit) with per-frame uploads of at most 12 new patterns; measured by a replay, not yet by a hardware run. Pacing: frame-wait. Start-up tail: `patch.tail-restore` above. DDMA / blitter (docs/DDMA.md): not used for the hook work; the pattern is built from 1-bit rows (CPU), and the S plane is 768 bytes, which a CPU LDIR copes with inside the frame; a blitter would only help the 60 BC09 room redraws (about 10.7k T each), not worth a DMA state.

**Verdict.** BUILDABLE, difficulty 4 of 5: no rebase shortcut and no free CPU memory, about 23 explicit hook sites including unreached HUD writers, a page-swapped shadow, a pattern cache for the shifted figures, and an SC3 proof model of its own.

**Risks.** (1) Unreached writers (CC52, D249, D2B9, DBC2, BBEA) are dual-stored from the static scan only, never exercised. (2) The 128 pattern limit (above). (3) Page mapping inside a hook if an interrupt arrives mid-stub (proof from the survey only, to be checked with the interrupt-landing probe). (4) The tail on 0x5B00.
**Not covered by the recording.** Later rooms and levels, bosses, armour pickup, pause, menus, death beyond the first dissolve, other values of the animation and bg changer.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter. 2. Scenery, HUD, score and text stay on the ULA. 3. Depth: the figure is in front of scenery (foliage unknown). 4. Colours: the figure has none beyond the cell colour; ask the owner (one colour, one per type, or a sheet). 5. Menus, pause and messages: none in the recording. Always ask: laser bolts, effects, solid or see-through, scenery clash cells. Attach: preview.png, game.nex (plain, hardware test).

## Design changes
- Shadow mapped at slot 2 (not slot 4 as designed) for readers, writers, the convert and the animation: no address change and no saved MMU value (slot 2 is always page 10 in this 48K game); the painter, its restore and the room copy use slot 4 (page 4 restored), because their flag buffer or source lies in slot 2. See the Lessons failed: bullet.

## Lessons
- [card patch.attribute-shadow] worked: a per-hook differential with a paged memory model (NEXTREG 0x52 / 0x54 swap 8K pages in a flat simulator) checks registers, memory outside the map and shadow = original map at every hook; 3,500 frames identical on 20 hooks before any sprite work; applies to any paged-shadow build.
- [card patch.attribute-shadow] failed: B1 first ran the painter and its restore whole with the shadow page mapped at slot 2; the replay compare failed at once (frames 273-297: memory 0x5BAA-0x5DDA differ, unpaint register A and shadow wrong) because the painter's per-cell flag buffer (IX) lies in 0x5B00-0x5FFF, inside slot 2; cost one build and a 300-frame run; warning sign: the design named the IX buffer but not its address. Fixed by running copies of the two painter loops on the shadow through slot 4 (pointer + 0x4000).
- [card patch.attribute-shadow] worked: the paged shadow mapped at slot 2 itself (pointers stay 0x58xx, NEXTREG changes no register or flag) makes every reader hook the displaced instructions between two NEXTREGs, and a conditional writer (convert, animation) simply runs twice, shadow first; 300 frames IDENTICAL on every hook; applies when the hooked instructions touch nothing else in 0x4000-0x5FFF.
- [kb lesson.figure-colour-cells-read-back-as-map: Antiriad gameplay reads the cells the figure painter writes] failed: the stage-0/1 plan treated the readers as unknown; the stage-2 scan found 6 reader routines hitting painted cells thousands of times (0xC624 5,452, 0xC61A 4,172, 0xC31A 2,260), so the paint cannot be dropped, and the build stopped. Warning sign: the survey's unknown list already named the gameplay attribute readers.
- [kb lesson.figure-colour-cells-read-back-as-map: a cheap shadow must replace every reader] worked: replaying the whole recording with a count of reads that hit a painted cell per reader separated readers that matter (0xC3B3 911 of 959) from near-misses (0xD06D 25 of 511); applies when the recording exercises the readers.
- [kb lesson.figure-colour-cells-read-back-as-map: the whole-recording census plus static scan found the complete site set] worked: a per-PC census of every access to 0x5800-0x5AFF plus a scan of the image for constructors found the one shared builder 0xCACA, all 11 call sites, the 20 writer and reader PCs and 7 unreached writers, so the site count (about 23) is a measured figure rather than a guess; applies to any game whose attributes are read back.
- [kb lesson.figure-colour-cells-read-back-as-map: check the touched-memory map before copying the rebase] failed: the first design copied Sir Lancelot's rebase (shadow at visible OR 0x8000) on the assumption that high memory was free; a per-address read count of the 64K showed every byte 0x5B00-0xFFFF is read (including the 0xE500-0xF3FF data), so the rebase was impossible and the design became a page-swapped shadow; cost: a day of design work. Sign: the survey's free-memory line had been read as a rebase precondition.
- [kb lesson.figure-colour-cells-read-back-as-map: strict SC is the wrong scenery model when readers skip painted cells] failed: the first SC model (original writes by PC excluding the painter) left stale old-bg cells because bg 0x6598 changes only through CPIR (D7FF/D803), which skips painted cells; 16,451 restores disagreed until SC3 evaluated the conditional writers on its own map; applies to any game with conditional or read-modify-write attribute writers.
- [doc docs/LEARNING_CAPTURE.md §5. Blocked or held games] process: the earlier round had committed RESUME.md; it was untracked (git rm --cached) and kept local, so a held game's resume note never reaches the shared branch.
- [local: unshifted source tiles, not drawn buffers] worked: the first pattern count keyed on the drawn (pre-shifted) buffer gave 47,427 and looked impossible; keying on the source graphic gave 4,840 with a live peak of 35, which is the number the cache is sized on.
- [local: mixed XOR erase, masked draw and cell colours] worked: erase by an XOR delta kept in an undo buffer and whole-cell recolouring mean the sprite is exactly g and the overlay keeps every ULA write; neither pure XOR nor back-buffer cards fit as they are.
- [local: unreached call belongs to the HUD copier] worked: the one unreached CALL site 0xD77E is the scanner panel copy, so the stage 0 exit holds.

## Friction
- reuse: [none: existing survey and the Sir Lancelot design reused as the model]
- retries: [local: two designs replaced after a measurement] the first rebase design and the strict SC model were each dropped once a measurement contradicted them
- environment: [none: no environment lesson]
- hand-rolled: [local: census and tile-count scripts] written for this game, not committed
- scratch: [none: scratch scripts kept out of the repo]

## Technique use
- patch.pixel-ownership: used: draw and erase paths read, nothing built
- patch.attribute-shadow: corrected: the rebase form does not fit (no free CPU memory), the page-swapped form (Cauldron) is designed; Lancelot's census method helped
- patch.tail-restore: used: chosen for the start-up tail, not built
- detect.tracked-unit: used: the 13 object records walked from 0xB4D6

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: helped: the shared lesson named the reader scan that this round extended to the whole site set
- lesson.sprite-vs-pattern-limit: helped: sizing the pattern cache on unshifted source tiles

## Stage log
- 2026-12-08 stage 0 and stage 1 (intake, design question drafted): about 0.2 h.
- 2026-12-12 stage 2 probe (readers found; held).
- 2026-12-13 round 2 (design only): census, builder analysis, shadow memory proof, SC3 model, pattern count; no engine.
