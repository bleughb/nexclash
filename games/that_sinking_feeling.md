# That Sinking Feeling (Sunteam, 2017, 48K-128K, Arcade Game Designer)

## Next session
NXC 1.3 (2026-12-16, "1.3"): a candidate and a test build in test/That Sinking Feeling 1.3 nxb, not played on a
Next; the stamp is owed. The backdrops now come from the .nxb (see "1.3"). Checks: selftest --game
that_sinking_feeling, doccheck.
Stage: 3 done for default and Enhanced; published as .nxc 1.0 (nxc 05d3127, 2026-11-08) and registered on main: `auto`, engines.py, record docs/records/that_sinking_feeling.json. Hardware: untested. Not yet played by the owner.
Inputs: That Sinking Feeling (2017-08-02)(Sunteam)(48K-128K).tap, MD5 5123adf2c0e828a380b9e260942def4a, the published patch's target (TAP1). Start state `that_sinking_feeling.z80` (MD5 ff400566): that tape loaded by SkoolKit's tap2sna on a 128K machine to USR 25511; derived game data, never in this repo. Review run: runs/that_sinking_feeling/release-20261108.
Build: `python nexclash.py auto that_sinking_feeling.z80` writes that_sinking_feeling_sprites.nex and, with `that_sinking_feeling_loading.scr` (the tape's screen) beside the start state, that_sinking_feeling_sprites_loading.nex = the published default bare build (7a34cae8). The default's sprite patterns come from the game's own masks, so it needs no set. With `that_sinking_feeling.256` (the Spec256 set) and `that_sinking_feeling.B00` to `.B06` (the seven backdrops of the set's source folder, "That Sink Filling") beside it, all never in this repo (MD5s in the record), it also writes that_sinking_feeling_enhanced.nex and that_sinking_feeling_enhanced_loading.nex = the published Enhanced bare build (8c9469e3). Every build boot-checked; with the record's 29 recordings both modes' replays, the ABI cases and the broken builds. Since 1.3 it also writes Painted scenery's builds (`_painted`, `_enhanced_painted`) and that_sinking_feeling.nxb, and the record's outputs are 1.3's (see "1.3"); `NEXCLASH_PACK_PATH` makes a test build, `NEXCLASH_ASSETS_FROM` rebuilds from a recipe's export.
Pending: owner's play; hardware checklist below.

## 1.3: the backdrops from the .nxb (2026-12-16)
Jon, 2026-12-16: the set's painted backdrops go in a .nxb behind Painted scenery, which needs Enhanced colours (as
Game Over and Army Moves); Enhanced colours keeps the blocks, figures and objects. Without the pack, or with the line
off, Enhanced plays on black. Credits as 1.2's .nfo gives them (Patch: Jon Attree; Enhanced colours: Ynicky
(Spec256)): the backdrops are the set's own, from its source folder.
- The seven backdrops' pages (38-79, banks 19-39) are zeros in every build, and so are Layer 2's (banks 16-18) and,
  in the default, bank 40 (Enhanced's glyphs and blocks): every build lists Enhanced's banks, so Enhanced is a colour
  set over them, not a SET3, and the rule "Painted scenery needs Enhanced" may name it (a rule may not name a SET3
  option). The candidate .nxc is 53,953 bytes (1.2: 188,570).
- Bank 42's lower page (page 84) holds the shared reader (`asm/lib/nxb_reader.asm`, unchanged, NXB_MAXE 8) and the
  job (pk_on, nxb_job, pk_entry, pk_check, pk_unpack, pk_clear). Enhanced's set-up (`setup_enh`) maps it at slot 7,
  calls `nxb_run` once and maps the stub's page 21 back, before the title. With Painted scenery on and the pack
  there, each entry (kind 0, numbers 0-6) is read into pages 16-19 (32K at most; an entry over that refused), its
  CRC-32 and its six strip lengths checked (their sum plus 12 is the entry), and each zx0 strip unpacked into its
  backdrop's page at slot 2, exactly 8K with the stream ending where its length says. A failed entry leaves its six
  pages empty: that backdrop is black. Slots 2 and 3 are given back. Nothing is read in play.
- INF1 `nxb=that-sinking-feeling-2017 that-sinking-feeling.backdrops.1 1 42:1024`; `NEXCLASH_PACK_PATH` makes a test
  build. Codec nxc.layer2-256x192-zx0@1 (as Gauntlet 1.7; its encoder `l2_256x192_encode` added to recipe_codecs).
  Pack: 141,363 bytes, entries 16,999 to 24,565 bytes.
- Menu: 1.2 `1 Infinite lives | 2 Colour clash fix | 3 Enhanced colours`; 1.3 adds `4 Painted scenery`, which
  turns Enhanced on ("Also on: Enhanced colours").
- The recipe: Enhanced's palette, both sprite pattern sets (with the bytes the set-up uploads), Enhanced's glyphs and
  blocks, the loading screen and the cheat in the .nxcr; the seven backdrops as pending assets in the pack's codec.
  `NEXCLASH_ASSETS_FROM` rebuilds from an export.
- Results (evidence/2026-12-16-nxb-that-sinking-feeling/README.md): the default on 3 recordings, Enhanced and
  Enhanced with the backdrops read on all 29: IDENTICAL (61 replays, 102,027 frames, 26m47s); 17 and 24 broken builds
  caught; 22 model-card cases, 10 of 10 broken readers caught; the read 82.1 frames at 28 MHz on the model, 91 in
  OverSpec, before the title; none in play; the pages equal the pack's pictures; the round trip identical.
- Builds: default 2f55bcb6 (loading 98cf0e01), Enhanced b75fd9a8 (bff591ca), Enhanced with Painted scenery fe912f97
  (f65562d5). Painted scenery alone (cfdb1b6f, acbe73d9) is built for the .nxc's toggle; the rule never lets a menu
  choose it.

## Facts
- Authorship: Sunteam, 2017, music by Grigoriy Klimenko (the tape's BASIC); a homebrew release, an Arcade Game Designer game. Nothing of the authors' is in this repo; the patch carries only what patches normally carry (the loading screen and the start state's bytes not on the tape). Enhanced colours: Ynicky (Spec256), as the published .nxc credits them (the set's CRD1 block; the review build said "Spec256 team").
- The release exists only on tape. Its 128K path pages the AY tune (DMS player, Klimenko) into bank 4 and plays it from an IM 2 ISR at 6060; on a 48K machine the tune and IM 2 are skipped. So the start state is a 128K load.
- The ISR pages by port 7FFD. On a Next (JNext at least) that resets slot 1 to the ROM, and the ISR calls the ROM's IM 1. A hook in slot 1 with interrupts on is therefore unsafe unless the ISR puts slot 1 back: NR 0x7F holds the page from its entry to its second OUT, and hooks use the game's stack, as the ROM comes back under a stack in slot 1.
- NEXLOAD overwrites the printer buffer and the game reads 5B5C (its 7FFD copy). `keep_printer_buffer` is 48K only, so setup restores it.
- RNG at 82D0: LD A,R and XOR (HL) over bytes of the ROM's first page, which differ between 128K ROM 1 and Sinclair's (004A), so the build's random spawns are not the original's. A fixture makes it constant for lockstep.
- At start the game turns on ULA+ with its own palette (7FBA). The original look here on a Next: purple water, brown walls. Kept.
- Figures: AGD XOR plots at 8C84, two groups a frame, locked to FRAMES (7F5D). 12 figure records, 15 bytes apart from 8F2E; 24 frames, 128 bytes each (4 shifts of 32). 10 objects at D0B1, 38 bytes each, XORed by 87DB. Blocks and characters: 876D, 8 rows, attribute by 8755. Dots: 81B0.

## Decision
- Default: the ULA stays the original's, every byte; figures and objects are hardware sprites over it, in the pale yellow they have in open water under the game's ULA+ palette; plots run at 28 MHz. A figure in a plant no longer turns green. The game keeps its records in y order by swapping them (8B23): the sprites swap with them. AGD's dots (81B0) would stay on the ULA; no recording reached them.
- Enhanced: the set's colours on the same sprites (8-bit patterns); the game's ULA+ stays off (7FC4), as the set is painted for the Spectrum's colours; Layer 2 under them holds the set's backdrop, chosen by the set's own rules on room number 7D1B (sticky), with every block and character drawn from a table of the set's pixels; a dot toggles a pixel on Layer 2. Room drawing runs at 28 MHz, empty blocks skipped.
- The .256 holds only 4 of the source set's 7 backdrops (rules 0C, 10 and 15 show none there); the source's B03-B05 are used, as its CFG says.

## Evidence
In the review run, NOTES.md: runs/that_sinking_feeling/release-20261108. Emulator and simulator only.
ROM paths: every byte the game runs is as recorded but 0x3882 in image 1, where the hooks' entries sit in the 128K ROM 1's keypad code: the recording's IM 1 runs it on the 128K, the Next's never does. The record lists it in `rom_paths_known`, as the review run explained it; moving the entries would change the published bytes.

## Hardware checklist
Nothing has run on a Next. To check: slot 1 after the ISR's 7FFD (does the core reset it as JNext does; the code is right either way); ULA+ on the real palette; the AY tune from the tape's 128K path; sprites over Layer 2; 1MB Next.

## Technique use
- patch.preserve-r: used: R compared at every hook and in the ABI cases; the game reads R (82D6, 7F72).
- patch.restore-speed: used: the caller's clock restored after every hook; a negative catches it.
- patch.whole-altrom-image: used: Sinclair's 48K ROM as the whole alt ROM.
- patch.xor-shadow: no help: a figure's XOR plot needs no shadow when the figure is a sprite.
- verify.update-locked-pace: used: lockstep pace runs on a fixture.

## Lessons
- [local: registration] `art()` needed the set even for the default, whose patterns come only from the game's masks; with no set it now returns the default's patterns alone, so `auto` builds the published default without private inputs, same bytes.
- [kb lesson.7ffd-write-maps-rom-over-slot-1: 7FFD and slot 1] An ISR that writes port 7FFD puts the ROM back in slot 1 (JNext): a hook there and a hook stack there both die. Found by the Enhanced build hanging in the backdrop copy: the replay, which runs no interrupt inside a hook, passed.
- [tool nexclash/z80tonex.py] (printer buffer) A 128K game that reads BANKM (5B5C) needs the printer buffer back after NEXLOAD, and z80tonex refuses keep_printer_buffer for 128K: setup restores it here.
- [tool nextboot.rom_paths] (ROM calls) This game's ROM calls run the calculator at 2Dxx, where the usual hook area sits: nextboot.rom_paths found it, and the entries moved to the free space at 3880 (rom2 block).
- [kb lesson.pace-lockstep-fixture: ROM-read RNG] A random source that reads ROM bytes separates a game on the 128K ROM from the build on Sinclair's: lockstep ended at a spawn although frames were equal. Constant in the fixture.
- [local: backdrop count] The .256's BGX1 holds 4 backdrops and the source 7: read the source's CFG, not the block.

- [kb lesson.graphic-keys-collide-or-move: entries move] Keying a sprite to a figure entry's address fails when the game swaps its entries to sort them: one figure vanished and another doubled for a frame, a few times in 300 frames. The flicker tool found it; the replay's sprite check did not, as it only looked at the record plotted.
- [tool nextboot.check] (pattern pages) 34 patterns are 8,704 bytes: the upload ran off an 8K page and the last two objects were noise, in both modes. Every test had passed, since the sprite checks compare x, y and pattern number, not the pattern; the side-by-side with the set found it. The upload now has its own check against the art. nextboot.check had in fact listed reads of ROM at 2000 on, in a long message read past: read that list when it is non-empty. What it still reports, alt image 0 differing, is only the register block at 3CE0-3CF4 inside the 2800-3D00 range it compares.
- [kb lesson.shifted-copies-differ: colours by shift] A set can paint a frame's pre-shifts differently: the jellyfish's tentacles are yellow at even shifts, red at odd. Count colours per shift, not rows that differ.
- [local: 1.3 rule and SET3] nxc make refused the rule "Painted scenery needs Enhanced" ("the option rules block is
  damaged") while Enhanced had banks the default lacked, which made it a SET3: a rule may not name a SET3 option.
  Every build now lists Enhanced's banks, zeros where it does not use them, as Game Over's reserve does.
- [local: 1.3 negatives] A broken reader must be one a case can show: no backdrop's entry passes 24K, so a job that
  never maps the fourth buffer page passed every case; a busy entry between 24K and 32K (a noise strip) now shows it,
  with the model stub's free code area filled with 0xA5 so a stray read is not a run of zeros.
- [local: 1.3 recipe patterns] nxc main's nxcr_check_release reads a pattern asset's `hardware_slots` and `sha256`:
  without them it stops with a KeyError. The recipe gives both, from the bytes each view's bank 41 holds.
- [local: report MD5s] auto's report gives each build's MD5 before finish_outputs turns DivMMC automap off; the
  record's outputs are the files' MD5s after it.

## Lesson use
- [none: 1.3 read no shared lesson; the pack job follows docs/formats/NXB.md, Gauntlet 1.7 and Game Over 1.4]

## Friction
- reuse: [none: Page Pharaoh's engine shape carried over]
- retries: [kb lesson.sites-found-by-bytes: hook site addresses] The AGD build's addresses differ between games: found by the routine's bytes.
- environment: [none: the pilot venv and references were enough]
- hand-rolled: [local: review scripts] Pace, soak and loader runs were driven by scripts in the review run.
- scratch: [local: review run] Its work folder stays in private evidence.

## Stage log
- 2026-11-08 Review build: sprites for figures in the default look, Enhanced from the Spec256 set, proofs in the review run.
- 2026-11-09 Upstream: `auto`, engines.py line, record 252 (views rebuilt); main rebuilds the published .nxc 1.0 bare builds, default 7a34cae8 and Enhanced 8c9469e3.
- 2026-12-16: NXC 1.3, the backdrops from the .nxb; a model card; OverSpec under NextZXOS. Read setup_enh, the
  backdrop copy and the module's Patch, art and auto to move the backdrops out of the banks.
