# The Simpsons: Bart vs. the Space Mutants (Ocean, 1991; 128K only)

## Next session
Version 1.2 is the five-level local test copy. Enhanced uses the owner's reviewed sprite sheet.
The illustrated intros and game-over scenes use the complete Ocean tiles in both colour modes.
One NEX starts in Springfield and serves all subsequent loads from RAM. The next test is to
finish all four endings on a physical Next and check that score, lives, movement and music carry through.

The single build needs the Ocean 128K TAP (MD5 `8e08c32c3265f6c4a65cf7e5f72b9913`), the level 1 start
snapshot and `simpsons_colours_1_2.json`. Put these and the five RZX recordings in `REFERENCE/simpsons`.
Run `python selftest.py REFERENCE --game simpsons_single --verify --stamp`. The five published
per-level records use their original `simpsons_colours.json`.
NXC 1.3 (2026-12-01): the fix off plays every level with no tape ("Fix off with no tape"); the owner's test is pending.

## Fix off with no tape (NXC 1.3, 2026-12-01)
- The owner's three layers: TAP1 (applied with the fix on and off) holds the start, SIT1 (fix on only) the build.
  The builds serve LD-BYTES at $82D6 from the alternate ROM; with the fix off there is none, so `tape_start()` gives
  simpsons_l1.z80 the same reader (multi_read, to multi_begin) and its 30-record directory at bank 0 0x3200/0x3400.
  No load and no play uses bank 0 (zero in all five level snapshots; the loader pages 1, 3, 4, 6, 7). A 17-byte stub
  at $8101 (above the IM2 table, below the deepest stack the snapshots show, $8168) maps page 1 into slot 1, puts the
  $21 back at $8208 (as multi_begin does), calls the reader and gives slot 1 back to the ROM. $82D6 is JP $8101.
- TAP1 copies the tape banks only in runs of 16 bytes, so level 3's one-byte sixth file is missing with the fix off.
  The start keeps it after the directory and its record points there (page 1, which the reader maps like any).
- `delivery_tests()`: from $8190 to $8236, levels 2-5, a restart into level 1 and level 2 again, each with $8208
  spoilt: the six payloads where the tape puts them, registers (but R), MMU and RAM banks 1-7 as the build's own
  loads (only the starts' own differences and dead stack below $8180 differ). Six negatives. Run in auto and in
  `make_nxc()`, which also checks the .nxc's real fix-off pages.
- The between-level pictures come from the loaded files. Each level's second file ($8520) holds its intro picture
  and text. Blanking any other file leaves the intro screen as it was. `intro_screen()` runs the game 250 frames
  after the fix off's load (IM 2 every 69,888 T, ROM writes dropped as on the machine; the game writes $0000 at
  $9E81). For levels 2-5 the screen has settled by frame 200 and must equal INTRO_MD5. A negative per level blanks
  that file's spans in the tape banks, and the screen must change (by 4,515-5,347 bytes). The level 1 restart's screen
  keeps animating, so it is not pinned.
- JNext, fix off (plain .nex from `nxc.py --original`): attract mode, keys, level 1 played; a forced level end (the
  handler's JP turned to $AC28, the game's own goals-done path, at frame 5000) loaded level 2's six files through the
  stub at frame 5001 (12 reader calls, no ROM loader); the mall intro and play followed.
- NXC 1.3 is built from 1.2's own builds (rebuilt from it): both byte for byte 1.2's. No new hardware claim.

## Result (2026-11-18)
Techniques: `patch.xor-overlay-keep-ula`, `patch.runtime-colour-map`, `patch.display-atomic-switch`, `patch.preserve-r`,
`patch.restore-speed`, `patch.pace-limiter`, `patch.whole-altrom-image`

One recording a level (the rzxarchive's, 102,687 frames in all), each from its own snapshot; both builds of every level.

| | |
|---|---|
| Builds | level 1: simpsons_l1_sprites.nex fa3a5f41, _enhanced a7ab6c76; level 2: a634bef1, 647240a6; level 3: 0530f110, f47b2a8f; level 4: 866dd924, 09610b67; level 5: bbe3b9b8, a9e3b97e ; plain: 706e2084, 3ec33dfe, 3e348c60, 5421d05c, 8d894a9c |
| Verify | IDENTICAL on all five, both builds: 89,375 draw passes, 368,703 draws, 331,486 figures, 91,073 flips; every register with R and all game memory after every pass and flip; 51,315,968 sprite pixels against a model of the width loops; every frame's shown sprites against the visible screen (91,353 frames) |
| Painted | 51,603,165 painted sprite pixels equal to the painted map; all but 288 of the figures are painted (the rest: shapes drawn from the middle of their rows by the game's own top clip) |
| Unit | PASS on all five, both builds: 15 cases plain, 18 or 19 painted (flips with nothing to do, the sprite list and the pattern set full, a pass with no objects, a shape the map does not know) |
| Negative | 10 or 11 broken builds a level, all detected on all five |
| Pace | the hooks take 0.12% to 0.24% of a recording's time less than the draw passes they stand for; 2% to 4% of passes land more than 3 video lines from the original's time (the wait ends on whole lines and carries the rest) |
| Known differences | level 5: 11 figures in 9 frames where the game redraws scenery over a figure it has just drawn: the build shows the figure. Bytes past the right edge and rows past a clipped shape's end stay the game's own drawing in the scenery's colours (as the original). The plain build's figures are black and white everywhere; in the original they take the cell's colours |
| Emulator | all five start from their .nxc menu in OverSpec with Enhanced on and play past the level intro (scripted keys, 2026-11-19) |
| Published | 2026-11-19: five .nxc patches for the Ocean tape, each from the tape with the level's snapshot as its start state (6 to 10 KB of the start state is not on the tape and is carried); each rebuilds its two builds byte for byte |

## Feasibility (PLAYBOOK 3d, 2026-11-18; disassembly of level 1 in play, addresses are level 1's)
- 128K only, ROM 0 selected in play. IM 2 (vector 0x80FF -> 0x8181 -> 0xA2B5): the whole game runs in the interrupt
  handler, 50 times a second (DI at each state handler's start, EI before RETI); the main thread is `JP $`.
- Two screens (bank 5 and bank 7), flipped every frame: 0xA38B toggles its own operand (0xA38C), sets the row tables and
  the save lists of the new back screen; the 7FFD OUT follows in the music call's wrapper.
- A frame of play (0x9CA2): flip, input, erase the figures drawn two frames ago on the back screen (0xB492, from a save
  list), draw every object (0xB170: three fixed records - Bart is a head and a body - and nine of 0x1C bytes).
- The draw routine (0xB1C3, IX = the object): the pre-shifted shape for x AND 7, clipped to the view (160 lines, the
  view's x), then one of eight width loops (1-4 bytes a row, plain or mirrored through a bit-reverse table): the screen
  byte saved, then (screen AND mask) OR graphic from byte pairs taken off the stack pointer. The graphic's pixels take
  the cell's ink, the mask's cleared pixels its paper: a figure wears the scenery's colours.
- The same routines sit at other addresses in each of the tape's five loads; three of them differ a little (the draw
  pass begins with a counter in levels 1, 2, 5). The sites are found by their bytes (`find_sites`).
- Bart's body shapes are rewritten in place as he moves: a shape is known by its bytes, not its address.
- The game reads 128K ROM 0 bytes as data (0x0562-0x0570, 0x05E7-0x05F9, through the stack pointer) and keeps data in
  the printer buffer (0x5B00-): alt ROM image 0 = that ROM, and the setup puts the printer buffer back after NEXLOAD.
- The R register is read by the handler (music bank), so every hook leaves R as the original does.

## Build (stage 2, 2026-11-18; asm/simpsons_hooks.asm, nexclash/simpsons.py)
The game's memory and both screens stay the original's; sprites lie on the figures' own pixels.
- `e_all` (the draw pass, at its `LD HL,(nn)`): 28 MHz for the pass, the routine's return taken through the hook, then
  the pass's own time waited out on the video line: the loop's, plus a time for each draw by width code and rows, the
  object's pre-shift kind, clipped or not (`TIMES`, `ROW_T`, fitted from the recordings by `fit_times`).
- `e_shape` (`POP HL / POP DE / LD SP,HL`): the shape's address and size, no stack (SP is the data pointer).
- `e_note` (`LD (nn),HL`, the width loop chosen): the figure is clipped; its 16 x 16 patterns go straight to the pattern
  port (4 bit: 1 graphic, 2 cleared, from two nibble tables), its sprites are listed. Bytes past the right edge wrap in
  the original (an 8-bit address); they stay the game's own drawing, the sprites are clipped there.
- `e_flip` (`LD (nn),A` of the flip): the listed attributes in one run, the sprites of the last list beyond them off,
  the other pattern set (64 patterns each) for the next frame.
- Code and tables in both alt ROM images from 0x2000; the state page at slot 0 inside a hook; a colour page at slot 2
  while its bytes are sent. Interrupts are off wherever the hooks run (the game's own DI): the verifier checks it.
- R: `e_shape` and `e_note` leave R as the instruction they replace; `e_all` hands the routine the original's R and
  takes it back after; the constants are in the source.

## Enhanced (2026-11-18, first pass; owner: "Colourize the sprites, using the carton show as a reference")
- Sheet: every picture the five recordings draw (237, cropped shapes), painted from a brief with the
  cartoon's colours (33 colours); files in the owner's painting folder (`nexclash-simpsons`), `sheet2colours.py` makes
  `simpsons_colours.json`, kept beside the snapshots: it holds the figures' outlines, so it is not in this repository.
- In the build: a shape's bytes give three keys (their sum and a 16-bit hash) and its size; the index page maps them to
  the picture's strips (each 16-pixel column's 8 bytes a line), as stored and mirrored, with its palette line and x
  offset. A level's pictures share at most 15 palette lines of 15 colours (3 to 5 used).
- A shape the map does not know is drawn in the plain colours. Rows the original draws past a shape's end (clipped at
  the top it goes one row into the next shape) stay its own drawing on the screen.

## Five-level test copy

Ocean's loader at $8190 increments its level number. A set carry restarts level 1. The
original loader requests six named CODE files per level. The single build redirects its
LD-BYTES jump at $82D6 to a reader in both alternate ROMs. It serves 30 original payloads
(328,967 bytes) from 16K banks 25 through 45. The first destination is $5B15, above the
score and lives. The jump at $8236 installs the four sprite hooks, the illustrated-screen hook, the palette and
colour pages, clears the sprite list and continues to the game's entry at $8520.
Infinite lives follows the menu selection across loads.

### Owner sheet and test results, version 1.2

The review sheet has 244 visible pictures and one empty frame. The owner's first edit
changed 587 pixels in 16 pictures. The follow-up sheet changed six light-blue eye
pixels to white and copied the more fully edited facing to its partner on Bart 000,
mall walker 089 and Homer 233 through 236. Those six copies changed 151 pixels.
All 822 level-specific keys use the final map. Every facing is its partner's reflection.

Bart's head ends on row 155 and his body starts on row 156 in the Springfield
captures, counting from the top of the emulator picture at 1x. Ocean draws a mix of
ink and paper at that join. The first painted sheet put an outline on the bottom of
the head and another on the top of the body. Extending the collar across those two
rows took 372 pixels across three heads, 40 bodies and both facings. In 84,437
recorded draws with both pieces visible, the edges touched with at least one
continuous shirt-colour column. The two pieces never overlapped.

The four Homer poses retain the white shirt and have yellow hands and forearms
traced from the tape. Pose 233 has a low hand and poses 234 through 236 have
a raised hand. The edit changed 600 pixels across the eight views. All eight
matched the corresponding OverSpec capture at every painted pixel.

The later OverSpec play test showed a patch of yellow across Bart's shirt.
The standing window pose uses head 085 mirrored and body 033 stored. The
doorway stride uses head 084 mirrored and body 017 stored. Ocean's stored
heads face left and its stored bodies face right. All 84,437 recorded pairs
used opposite mirror flags, with 63,342 facing right and 21,095 facing left.
Body 025 appeared only facing right in those recordings.

Both facings of all 40 bodies were repainted from the tape graphics. On the
two reported poses, the four yellow hand pixels meet the upright spray can.
The shirt and short sleeve are orange. The full sheet review changed 5,984
body pixels and 968 pixels on 22 other pictures. The tumbling clown's side
poses now carry the cap, face and boots through the same quarter turn as
the Ocean graphic. All 587 coordinates from the owner's first edit retain
their colour from the preceding test copy.

The table below counts 8 KiB pages, including each level's lookup index.

| Level | Keys | Enhanced pages |
|---|---:|---:|
| Springfield | 242 | 6 |
| Shopping mall | 202 | 6 |
| Fun fair | 130 | 5 |
| Museum | 157 | 6 |
| Power plant | 91 | 3 |

Springfield saves its sixth page to page 95 for restart. The fair uses page 91, the spare half
of the last tape bank. For the six pictures seen starting halfway through a row, the encoder
joins the second byte pair of one row to the first of the next before mirroring. This covers
5 Springfield draws, 1 at the fair and 175 at the power plant. Pixels beyond the stored
image stay on the game's screen.

The corrected plain fix has MD5 `87610d5d4efdf50a309c864a2a5f8b60`.
Enhanced has MD5 `7bfed266ccafdc1296cd3508445c2bd5`. Both files are 786,944 bytes.
Two OverSpec menu runs each played five levels and restarted Springfield. The first exit
used the game's completion counters and later exits were scripted. Across the baseline and
inventory routes the installed Enhanced hooks logged 22,100 and 22,561 lookups with zero misses.
All six loader selections rebuilt byte for byte, including Infinite lives, the plain fix and
fix off. With the fix on, the loader displays the tape's 6,912-byte picture from offset 1081.

In JNext, the Springfield walking profile (seed 1, probe `$B178`) compared Enhanced with the
original level 1 NEX `706e2084`. Both completed 600 updates in 12.17 seconds and the position
bytes agreed at every update. The measured difference was -0.003%. During video frames 720
through 1019, each changed the picture 171 times. No out-of-step, vanished or transient frames
were found. The plain fix also stayed in lockstep for 600 updates and passed the same flicker check.

On 2026-11-29 the single-record selftest verified and stamped both builds over 102,687 frames
each. All 51,623,358 Enhanced painted pixels matched. All 53 broken graphics controls and both
loader controls were detected. Reinstating the original tile copy also failed the scene check. The two builds passed all 120 block returns and the ROM checks.

### Illustrated screens

On the owner's KS3, coloured blocks appeared under the right-hand lamps on the Springfield
intro. In OverSpec, the old plain and Enhanced builds matched the unmodified Ocean 128K
tape there, down to the same 6,912 ULA bytes. All 128 hardware sprites were hidden.

Ocean stages nine bytes per tile at `$4000` and copies them to both upper banks.
Springfield copies `$0666` bytes to `$FA20`. The other levels copy `$066F` to `$FA00`.
The final 134 or 111 bytes wrap into ROM. This loses bitmap rows and colour attributes.
The single build maps the spare prefix of its work page at address zero during each copy
and each tile draw. Its first work variable is at `$0100`. Every `$7FFD` write restores
the ROM mapping, so the hook renews the mapping for each pass and restores ROM on return.
The loader hides the sprite layer at entry and enables it after clearing all 128 slots.

The verifier compares all 640 cells in each ULA buffer with the staged artwork before text
is drawn. It covers the title, five intros, five game overs and Springfield after restart.
The old instruction fails on Springfield tile 167 at column 23, row 12. Menu captures in
both colour modes also matched a classic 128K control with its scene buffer moved below the
wrap. The final Bart J Simpson picture matched the unmodified tape.

## Hardware checklist
In Enhanced, walk Bart both ways and check his white eyes and continuous collar. At the
power plant, check Homer's hands as he moves. On the Springfield intro, check the walkway under the third lamp. Check it again after a loss
and on returning to Springfield. Each level: starts from the menu; Bart and the other figures visible and animating, in step with the scenery as it
scrolls; no figure left behind after a screen change; music unchanged; Enhanced: the same with the painted colours.

## Open
1. Play the single build through the four endings without a skip and check it on a physical Next.
2. The painted map holds the figures' shapes: where it lives for a public patch (the .nxc carries the colour pages
   anyway; the map itself is the question).
3. The museum sprite at $F9C4 overlaps writable screen data. Other in-play byte patterns may still have an unknown key.
4. Level 5: nine frames where the game redraws scenery over a figure it has just drawn; the build shows the figure.
5. hlib's shared sprite model still lets NextReg 0x34 select the attribute port
   (this engine's own model refuses it, as Heartland's).
6. JNext timing and flicker checks cover Springfield. Physical Next timing is still open.
7. The five published patches still need a separate launch for each level. The test copy handles the reloads.

## Decisions
- 2026-11-23 (owner): build one test copy for the whole tape and retain the five published patches.
- 2026-11-18 (owner): Enhanced from the cartoon's colours. The plain sprite build's look (graphic black, cleared white)
  was not asked: it is what the game shows on its white pavement.
- 2026-11-19 (owner): "Publish it": a patch a level for the Ocean tape now, one program from the five loads later.
- 2026-11-18: the figures stay in the bitmap under their sprites (as Heartland): nothing of the game changes.

## Lessons
- [local: this game's loader] After play in level 3, $8208 held $82 where the loader needs the $21
  opcode for its fourth filename. Scripted advances from level entry missed this. Restore the
  opcode at loader entry and exercise that value in the transition check.
- [kb lesson.hook-call-overhead-at-28mhz: this game's hooks] A wait per figure cost about 1,600 T of 3.5 MHz time each (the limiter's own polls and the
  speed changes), more than the 28 MHz saved on a small figure: the first build was slower than the original with no
  wait at all. One window around the whole draw pass, with each figure adding its time to the target, fixed it.
- [local: this game's hooks] The game's stack pointer is its data pointer inside the draw routine: a hook there has no
  stack until it sets its own, and a register that looks dead (C at the shape) is live on the early exits.
- [local: this game's verifier] A Next model made new for every hook run forgets where the pattern and attribute ports
  stood: a build that never selected the attribute port's sprite passed until the model carried both between hooks.
- [local: this game's colours] The original's top clip steps 6 bytes a row whatever the shape's width and draws one row
  past a clipped shape's end: a painted strip there would be the wrong rows. Those figures and rows are left as the
  game draws them. Found only by whole recordings (3 of 5 levels), never in the first 1,500 frames.
- [kb lesson.graphic-keys-collide-or-move: this game's colours] Three 8-bit keys (sum, sum of sums, rotate and XOR) gave two of level 2's striped poles
  the same keys; a sum and a 16-bit hash (x 3 + byte + 1) with the size has no clash in 1,239 shapes.
- [kb lesson.byte-pattern-regex-escape: this game's verifier] Byte patterns for site search go through re.escape: 0x2A, 0x28 and 0x5B are regex
  syntax, and a bare pattern failed only on the levels whose code differs.
- [backlog C2 #15] `nexclash.py new` stopped on this 128K snapshot ('Machine' object has no attribute 'ay': the 48K-only
  analysis); the work went on with scan, isr, preview and a trace script.
- [local: this game's loader] Each of the five loads selects its own graphics sites and timing constants.
  The single build switches both together before the new level starts.
- [local: this game's tape start] TAP1 drops tape bytes in runs under 16, a whole file when the file is that short:
  level 3's one-byte sixth file. Check the fix off's tape banks against every payload, not only the long ones.
- [local: this game's tape start] Equal loads do not prove the screens between levels: run the game past each load
  (IM 2 per frame, ROM writes dropped as the machine does) and pin the settled intro screen, with the file blanked as negative.

## Lesson use
- [none: the intro-screen checks read no shared lesson]

## Friction
- reuse: [local: this game's module] Heartland's hook runner, model and report shape (that branch is not merged).
- retries: [local: this game's hooks] the per-figure wait, dropped for one window a pass; three painted rules found by
  whole-recording runs.
- hand-rolled: [local: this game's module] a 128K memory view, a per-frame check at the interrupt's entry.
- environment: [kb lesson.long-job-background-no-limit: this machine] five full runs in parallel take about 25 minutes; `auto` prints nothing until it ends.
- scratch: [local: private run folder] NOTES.md with the session's facts; the trace and fit scripts were session scratch.

## Technique use
- patch.xor-overlay-keep-ula: helped: the whole design; the game's memory compared equal from the first run.
- patch.pace-limiter: helped once used as one window a pass; its per-window cost is the lesson above.
- patch.preserve-r: helped: the library for the two wrapping hooks, an inline form where there is no stack.
- patch.runtime-colour-map: helped: the idea (per-image tables applied at the upload); the strips are sent whole
  instead of a mask pass, keyed by content because shapes are rewritten in place.
- patch.display-atomic-switch: helped: two pattern sets, attributes in one run at the game's own flip.
- patch.whole-altrom-image: helped (with `patch.altrom0`): the ROM 0 bytes the game reads needed nothing in the engine.

## Stage log
- 2026-11-18: stages 0-2 in one session (five recordings found and replayed, the routine read, hooks, verifier, painted
  path, the first painted sheet), about 6 h, about 150 tool calls, 2 user rounds.
- 2026-11-19: stage 3: five records, each level's full verify and stamp (builds unchanged after merging main), five
  tape patches made and run in OverSpec, published at the owner's word; about 1.5 h, about 40 tool calls, 1 user round.
- 2026-11-28: built the five-level test copy. Compared four advances and a restart with the
  original ROM loading the tape. Played all five levels in one OverSpec menu launch.
- 2026-11-29: prepared version 1.2 from the owner-reviewed sheet. Added mirrored-facing overrides,
  half-row strips and two colour pages. Checked the package menu and captures in OverSpec.
- 2026-11-29: reproduced the KS3 intro blocks, repaired the wrapped tiles on all five levels
  and captured the intros, game overs, restart and final picture.
- 2026-11-29: imported the final eye and facing edits, traced Bart's neck against the classic
  display and restored Homer's arms in all four poses. Both facings are in the test captures.
- 2026-11-29: traced all 40 Bart bodies and reviewed all 245 sheet entries against Ocean's
  graphics. Reproduced the two reported poses in OverSpec and verified their facings.
- 2026-12-01: NXC 1.3: the reader in the tape start's bank 0, so the fix off plays with no tape; delivery tests and
  a JNext run to level 2.
