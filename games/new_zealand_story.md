# The New Zealand Story (Ocean, 1989, 128K) - colour v1.4, built from its tapes (engine new_zealand_story)

## Next session
Stage: 5. State: 1.6 published; 1.7 (2026-12-16, branch nxb-new-zealand-story, stacked on nxb-packs): "Painted scenery"
(1.2 to 1.6 "Backdrops") from the .nxb picture pack, the replay proof in the engine. Release candidate and test build:
test/The New Zealand Story 1.7 nxb/ in the project folder; evidence/2026-12-16-nxb-new-zealand-story (README first).
Not stamped. Not played on a Next.
Start with: the owner's play of the 1.7 test build (Hardware checklist), then publish with the loader that knows packs.

## New features
- New feature: Smooth scrolling (option)

## Inputs (the first tape-set game)
- Start state = the record's snapshot: the 128K game loaded from Side A in an emulator, world 1 in memory, 500 frames
  into the title (port 7FFD bank 0, SP 0xFFFC); md5 737d576c. It is what `auto` detects (profile signature) and what
  the stub starts. The worlds the game loads later are not in it.
- Tapes = `inputs.tapes`, two alternative sets, each in order: Side A .tap (d5f47d90) or Side A .tzx (b0711e0d), then
  Side B .tzx (f1c1ee16; world block 37, 'M@', is on Side B only). The same releases the published .nxc accepts.
- Build: `python nexclash.py auto new_zealand_story.z80 --no-record --tape SIDE_A.tap --tape SIDE_B.tzx`. The engine
  checks the tapes against the profile's tape_sets (wrong order, unknown file, none given: refused with what it wants)
  and finds the 37 world blocks by content (header flag 0xAA + sequence, the data block after it), so the .tap and
  the .tzx (different block numbers) give the same bytes.

## Design (the published build, folded into one engine)
- Stage 1, multiload from RAM: the 37 raw world blocks in banks 12-22 (largest first, none across an 8K page),
  headers + directory + loader (asm/new_zealand_story_loader.asm) in bank 11; a 12-byte stub over the game's LD-BYTES
  entry (bank 1 0x11EA, copied to 0x43AF) maps the loader page and returns as a good load would.
- Colour (nexclash/new_zealand_story_paint.py): each level's tilemap from its own map and char set, coloured by
  collision type per world; every figure a painted 4-bit sprite program (rules: body / second colour / ink / outline,
  items solid, mouths filled); hooks in alt ROM image 1 0x2000-0x3FFF (asm/new_zealand_story_hooks.asm) with the 1.1
  speed pass (drawing at 28 MHz; before the player update a wait for the original's time, capped: Pace). Toggle "Smooth scrolling".
- Painted scenery (1.2 to 1.6 "Backdrops"; nexclash/new_zealand_story_backdrops.py, asm/new_zealand_story_backdrop.asm at
  alt ROM 0x34C0): Layer 2 320x256 in banks 42-46 behind the sky, one tile set per world varied per stage; tiles in
  assets/new_zealand_story/backdrops (original art by Jon Attree; colour data and tile maps only). 1.7: from the pack, below.
- Nothing of the game is stored: graphics, maps and frames come from the tapes and the start state at build time.
- Kept as published: alt ROM image 1 filled as v1.2 did (NextZXOS's ROM3 + hooks) + v1.3's v2.10 fix-ups: the 11-byte
  ROM3 copy at 0x902C becomes JP 0x9D3B + 8 zero bytes; at 0x9D3B (stub page offset 0x1D3B, its free tail below the
  stub's stack) the copy + z80tonex.rom3_fixup_code (all 11 sites) + JP 0x9037, 197 bytes (_altrom_fill_v210: the
  v2.10 fix's patch_nex layout, so every other stub byte stays at its v1.2 address); the start-up tail in the dead stack below SP in bank 0
  (setup maps page 1 at MMU7 for the copy; the tail writes 7FFD before 1FFD). Both local to the engine; the z80tonex
  functions it wraps are restored after its convert().
- Hooks are assembled at build time (pinned sjasmplus; SETOF / DIR / layout tables come from the tapes), so no hook
  hex in the profile and no asm2profile check (as herbert).

## Results (2026-11-07, emulator and simulator only)
- Rebuild, both tape sets (selftest --game new_zealand_story): sprites 342c8397e811e7e1732db1a469d6e5c5, smooth
  cf5cadc53cbcb22b7e0994e767da0e10, backdrops 679d8c14c0d046b435e581e8cea6bf4a, smooth_backdrops
  f74c3b34a4a1a036c0619815fbc0b389 = the published v1.3 bare builds (nxc.py --bare: default, Smooth scrolling,
  Backdrops, both; 2026-11-07). They differ from v1.2's (70174ecb / 7d9898e8 / d6ccac8f / 891397ef) only in bank 10:
  the 196 stub bytes of the v2.10 fix-up.
- Against the published .nxc with its nxc.py: all 4 toggle combinations x 16 trainer subsets x both targets (128
  outputs) identical between the published patch and one repacked from these four builds with the v1.2 pack steps; the
  four bare builds equal the engine's; the menu .nex with Backdrops on is 805e17c8716897796dec0988c47f8f4e from both.
- Inherited evidence (the run folder, same bytes): v1.1 52 normalized replays / 141,000 frames IDENTICAL, 467 figure
  cases per option, negatives detected; v1.2 34 lockstep runs / 51,000 frames, game state identical, Layer 2 equal to
  the model at 28,780 interrupts, negatives (scroll +1, wrong level, opaque sky) detected; JNext pace, flicker,
  15-minute soak. Hardware: none for 1.1 / 1.2 (1.0 played by Dean Woodyatt).

## Pace (2026-11-08; v1.4, published in the .nxc, nxc 4e872ad)
- Rebuild, both tape sets (selftest --game new_zealand_story): sprites 922d2b7fe6b3344e8ffdc1663aeffc6a, smooth
  1100411a82e75d47b353ba750873cfb0, backdrops 0f0eaa0c43c1944e79dd42462485eac6, smooth_backdrops
  5b8ac753e6ccb246ed399050ba8cca88 = the published v1.4 bare builds (nxc.py --bare: default, Smooth scrolling,
  Backdrops, both), from either tape set.
- Audit (pace-audit-20261108/REPORT-2.md): the engine's cap held nearly every update at 80-82 ms. The original varies, 63 light, 76 median, 114 busy, so
  the build was slow in light scenes (+29.4% on one update) and 15-26% faster in busy ones.
- The wait before the player now lasts until the original's time for this update has passed, and never past the old cap (1,244 lines, 81.04 ms) since the last
  wait. The original's time is read from the drawing routines' own time at 28 MHz. hlib_pace (full form, unchanged): windows around scroll, scenery and
  figures, the interrupt handler held out; target = 5.6 x their lines + a constant. Least squares in JNext over 3 runs of 800 updates: residual 0.4 ms an
  update on 70. The screen copy's window adds nothing: its game work hardly varies, so it is in the constant. Smooth has its own constant: its work in the
  interrupt lengthens the update by about 3 ms. Past the cap no debt is carried: the speed-up is the point.
- Found on the way, in published 1.3: an interrupt between ENTER's or draw_enter's OUT 0x243B and IN 0x253B left NR 0x53 selected, its page numbers read as the
  speed (bits 1:0 = 3), and the game's logic ran at 28 MHz from then on. In 4 runs of 800 updates it happened once (seed 4, update 177, RESTORE guard). The cap hid it.
  Now: the reads try again when bit 3 is set (NR 7 has none, pages 11 and 15 have it), and the handler always leaves NR 0x53 selected. Backdrops' entry had the same read
  (it also took Backdrops seed 1 to 28 MHz at update 115): bit 6 there (page 81), and MMU0 read until two readings agree.
- The interrupt's hold is in h_irq, so backdrops' BD_SMOOTH_K is 63 (was 49). Backdrop code moved to 0x34C0 for the library's room, and must end by 0x3D00 (no code at 0x3D00-0x3DFF).

## Painted scenery from the picture pack (1.7, 2026-12-16)
- Pack (docs/formats/NXB.md): game_id the-new-zealand-story-1989, fits new-zealand-story.backdrops.1, codec
  nxc.nzs-backdrop-zx0@1 (nexclash/recipe_codecs.py; jattree/nxc tools/nxcr_codecs.py). Five entries, kind 0, number = the
  world: its four stages' colours, its levels' floors, its tile set as its page holds it, one ZX0 stream. 9,360 bytes,
  SHA-256 8c64805f...cc09e5. INF1 nxb=... 2 40:1024.
- Read once, at start-up, in the set-up of the builds with the line on: asm/new_zealand_story_pack.asm at page 80 (a page no
  build used; every build lists bank 40) runs lib/nxb_reader.asm with its buffer in Layer 2's own pages (84-91, empty until
  the first level is drawn), unpacks each world into the page it always had (45, 67, 81, 83), fills page 81's tables, and makes
  the background paper of that world's levels see-through in pages 46-66 (colours 1 and 3 to 0, ink 2 kept; 1.2 to 1.6 carried
  a second copy of those tiles in the toggle). About 190 ms, before the game runs; nothing is read during play.
- A world whose entry is missing, damaged or refused keeps zeros in page 81's level table: level_init finds no world, so no
  backdrop, and its tiles stay opaque: the default build's look. No pack, another game's, or another fits: all five so.
- Pages 14-79 and 82 (every hook, the drawing code) are 1.6's byte for byte in the default and Smooth builds, and page 82 in
  all four: the pace is 1.4's. The .nxc: 58,410 bytes (1.6: 69,509).
- With the clash fix off the game still gets the .z80, as 1.6 (nxc NXC-FORMAT "Clash fix off" names this game: its start
  leaves the plain .nex's tail no place); nxc.make refuses that for a new game, so make_release.py passes over that one check.
- Recipe: 51 assets, all both ways: the figures and their colours, 21 levels' tiles and colours, the five worlds, the loading
  screen, the cheats. NEXCLASH_ASSETS_FROM=<an export> builds from them.

## The replay proof (nexclash/new_zealand_story_verify.py, 2026-12-16)
- No recording exists. The proof kept with the 1.1-1.6 builds is now the engine's: `auto` runs it when the 17 start states
  (specnext reference new_zealand_story/nzs_*.sna: the record's verify files) are beside the snapshot. On the 1.6 builds it
  gave the published figures exactly: 70 runs, 147,000 frames, 21,274 screen copies, 28,780 Layer 2 checks, 15 of 15 faults.
- What it adds: pages from the finished .nex, with Painted scenery as its own start-up code leaves them on a simulated card; the
  two looks without a pack; 59 start-up read checks on each Painted scenery build with 4 faults; 467 figure cases on each
  plain build.

## Hardware checklist
Menu .nex: Painted scenery on and off reach play; worlds 1-5 backdrops line up with the scenery while scrolling (Smooth on
and off); a new life redraws the backdrop; title music and sound unchanged. 1.7: with the .nxb renamed away, the plain sky.

## Open
- Colour sheets / recolour: not provided yet (the recipe's export edits every figure and tile).
- Start state from the tapes: only its MD5 is checked; a check that the tapes' bytes sit where it has them is open.
- .nxc from `auto`: not made for tape sets yet (BRIEFING C2 #46); the published one was made with nxc.py make --also.
- Reference files: the start state and both tape sets go in specnext/reference/new_zealand_story/ (record paths).

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.original-time-by-running-it: this game's windows] Fit the original's update against the drawing routines' own time before writing a limiter: residual 0.4 ms of 70 here, so a simple
  K + constant follows the game; a fixed cap can only be right on average.
- [kb lesson.nextreg-select-shared-state: this game's speed reads] An interrupt handler that selects NextREGs breaks any main-line OUT 0x243B / IN 0x253B: it latched NR 0x53's page as the speed, and the
  game ran at 28 MHz until reset. Look for it when logic time drops mid-run: split an update's time into windows, wait and the rest.
- [kb lesson.jnext-execute-probe-fires-twice: this game's probe] The probe at 0xA385 has interrupts on: an execute rule fires twice when an interrupt lands on it, a false update parts lockstep. Guarded in the pace profile.
- [doc docs/ENGINE_CONTRACT.md §Module names] A game whose build reads its tapes: snapshot = the emulator start
  state, tapes = inputs.tapes alternative sets in order; `auto --tape`; every set must rebuild the same outputs.
- [tool nexclash.tapeset] Tape reading (.tap / .tzx data blocks as the .nxc format counts them) and set matching are
  shared; an engine finds its blocks by content: the .tap and .tzx of one side number their blocks differently.
- [backlog C2 #46] `auto` makes no .nxc for a tape-set build (nxcout skips it); nxc.py make --also does it by hand.
- [local: new_zealand_story_verify.py] A replay proof must take what it primes from the build, not from its model: primed from the
  model's tiles, the port missed the fault that leaves the sky opaque; from the build's own level page it is caught.
- [local: the pack's design] Where a game's pictures already fit in RAM, read them all at start-up: the play code stays byte
  for byte the one already proven and paced.
- [local: the see-through tiles] What an option derives from the build's own data can be made at start-up instead of carried:
  the toggle lost 21 pages of second copies.
- [doc docs/LEARNINGS.md §2.4 Recordings (Fuse / RZX)] Importing a build made on an older main: rebuild on main first
  (a shared stub piece had moved: 436 bytes); the engine's wrapper of the start-up tail takes *args and is restored.
- [local: this game's own stub layout] v1.3's v2.10 fix-up was first made by the v2.10 fix's patch_nex on the four v1.2 builds; the engine now
  emits the same layout (_altrom_fill_v210), so the published bytes come from main's build, not a post-build patch.
- [deferred Open: reconsider when a second tape game is imported] Nothing checks the start state came from the tapes
  (the .nxc TAP1 rule: every 16+-byte run the tapes hold, in place); one more game makes it a shared check.

## Lesson use
- [none: the harness and the run folder's notes were enough; no lesson was read]

## Technique use
- patch.whole-altrom-image: no help: the published builds keep the ROM3 fill (+ v1.3's v2.10 fix-ups, local layout)

## Friction
- reuse: [tool nexclash.tapeset] the tape reader and set matcher are shared, written once for every tape game
- retries: [doc docs/LEARNINGS.md §2.4 Recordings (Fuse / RZX)] one TypeError: the run's tail wrapper on main's build_tail
- environment: [none: no workaround needed]
- hand-rolled: [backlog C2 #46] the published-.nxc comparison ran the host nxc.py by hand (repack + 128 combinations)
- scratch: [none: the comparison script needs the host nxc.py and the .pok outside the repo; dropped, result above]
