# Bubble Bobble (Firebird, 1987, 48K / 128K) - engine `bubble_bobble` (stage 2: every path built, both looks verified)

Techniques: `patch.xor-overlay-keep-ula`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`, `optimise.pattern-cache`, `patch.runtime-colour-map`, `detect.gameplay-screen-readers`, `verify.update-locked-pace`
Planned for the rest: `detect.pacing-structure`

## Next session
Stage: 3 (delivered)   State: 2026-11-30 round 4: NXC 1.0 on the TOSEC tape (05d19da3): the Bleepload loader fed from
the tape, the installer after the controls menu, Enhanced (the owner's painting) by default with One colour as the
option, seven cheats as trainers (off). Every path a sprite in both looks, verified in lockstep on three recordings;
selftest --verify PASSED and stamped. Test copy: ~/nxc-test/Bubble Bobble 1.0 test/. Not on hardware yet.
Inputs (private, nexclash-upstream/reference-local/bubble_bobble): as the record lists them (the snapshot, three
recordings, the loading picture, the painting, the TZX, the tape start and loaded states, the archive .pok).
Branch: add-bubble-bobble (pushed; no PR)
Start with: the owner's hardware report on the test copy; then Open below.
Read: "NXC", "Cheats", "Open" below; nexclash/bubble_bobble_tape.py (make_nxc, loader_check, installer_case).
Scratch (this round): the session scratch folder bb/ (nx/:
.nxc builds; e2e/: OverSpec runs; cont/: cheat tests; nxcrepo/tests/bb_harness_check.py)

## Inputs
| File | Bytes | MD5 |
|---|---:|---|
| Bubble Bobble (1987)(Firebird Software)[48-128K].tzx (TOSEC; the patch target) | 55,592 | 05d19da37f3af12f91b1aa8f7a069809 |
| Bubble Bobble (1987)(Firebird Software).pok (archive cheats, 15 entries) | 642 | f8385027c602d190ed25086eb1c28d69 |
| bubble.rzx: 128K, 145,152 frames, rounds 1 to 80, start MD5 8107eef492f0d906c833c8254be340a0 | 505,428 | 3199418469fe2e94b7b0c372479b9a30 |
| bubblelevel80.rzx: 128K, 5,889 frames, round 80 (the boss), then 81 | 45,434 | 870daeea8f4b38b181e446d0c0f71674 |
| bubble_2p_gameover.rzx: 3,903 frames from bubble_bobble.z80, two players to game over (OverSpec, seeded play) | 44,986 | ee84ddce7f539b7b09ab201962774dc3 |
| Bubble_Bobble_PAINTING_SPRITES_layout.json (the owner's painting, 268 boxes) | 2,554,705 | 47df884822b57bf8cc3d1a7fc00e6e61 |
| Bubble_Bobble_PAINTING_SPRITES_painted.png (approved 2026-11-30) | 30,974 | 07c9faa2a26e5b25c0adfcac0afd012e |

The loading picture is unpacked by the loader to bank 0 at 0xCF00 (bubble_bobble_loading.scr, MD5
1c0871df3bdcbd2bb013b29c3803b73e); the TZX holds it packed, so the .nxc carries it as SCR1 (the _loading variants).

## Facts
- 128K, 7FFD 0x10. IM 2, I = 0xFC, vector 0xFFFF -> JR -> 36210. The handler saves every register; odd interrupts run
  the figure engine (41901, 43616), even ones the game logic (46636); every third pages bank 1 for the AY player (53120).
- The main loop (36108-36208) runs flat out with interrupts ON; its tasks wait for the handler's counter (36278). It
  draws objects, OR figures and the 32 x 32 items; the figure engine draws inside the handler (IFF 0).
- Round 34313 (82 wraps; 20 shows as 81), P1 struct 0xFD80, P2 0xFD8A. Background copy: pixels 0xE000-0xF7FF,
  attributes 0xF800-0xFAFF. Keys: 1 / 2 start one or two players; the recordings use Sinclair 6 7 8 9 0.

## Rendering model (census of both recordings: pilot runs/bubble_bobble/stage1/census.py)
| Path | Code | What | Erase |
|---|---|---|---|
| A | 42496: masked, aligned 16 px or the pre-shifted copy (+64 / +160 / +256, 24 px) | Bub, Bob, enemies, the Baron (37456) | 42081 (background copy) |
| A' | 47591 wide plotter (rows of 3, odd rows stored right to left) | bubbles, letter bubbles (0xFED8 + 10j) | 42081 |
| B | 34409 loop over 38403 (32 entries) -> 41666 STORE -> 41685 | objects 16 x 16 cell aligned, 0x5D00-0x5FA0 (229,227 draws) | 41748 (34478 / 34807 frames) |
| C | JP 41685 (OR) from 40000-40720 and 49219 | rocks, fireballs, bottles, beams 0x6000-0x6160; pop lettering 0xCA80 / 0xCAA0; lightning 0xA37D | 41748 |
| D | 41583 OR over an enemy struct | defeated enemies 0xC700 / 0xD340 / 0xD360 | its last image |
| E | 43201 LDI blit + 4 x 4 attributes, source at 43202 (self-modified) | the giant item (0x5B00, 0xC080; main loop) and the round-80 boss (0xFE02) | 43482 (4-row restore), collected at 43441 |
| F | 38403 round change, 38891 clear, text and score | scenery | - |
- Pre-shifted copies are not exact shifts (11 of 15 graphics differ): the sprite shows the copy the game draws.
- Every figure has a mask (path A); black lines inside a figure are mask 0 + data 0.

## Screen readers
Every pixel reader is a drawer's own read-modify-write; attributes are read by 37785 (water / fire under a figure),
34661 (the B paint), 38768. The ULA keeps every original write, so nothing the game reads changes.

## Design (owner's answers, 2026-11-30)
Every moving figure a hardware sprite over the unchanged ULA (scenery, text and the round change stay on it); depth:
path A figures over E over B and C; no white outline; colours: "Colours" below.

## Colours
- One look a build: V_MODE in the hook page. The one-colour look (the default; never called "arcade colours"): each kind
  one colour, the most frequent colour other than black of its figures in the owner's painting (the owner's rule: the
  arcade figure's main colour): KINDS for paths A, A', D (enemies now named: Mighta, Monsta, Pulpul, Banebou, Hidegons,
  Drunk, Invader), PLAIN for the main-loop groups (the pop lettering and burst ring, black lines only: white).
- Enhanced colours: the owner's painting (/home/jon/nxc-test/Bubble Bobble Enhanced painting/; 268 boxes, 63 kinds),
  read back into docs/profiles/bubble_bobble_colours.json (8,880 keys).

## Enhanced colours (nexclash/bubble_bobble_art.py)
- Box table: the painting's 268 boxes (path, graphic, copy, shift, variant, size, group, ink default, the copy's bytes),
  stored in the build (pages 37-39). check_layout recomputes all 97,792 layout pixels' key, bit, role and default;
  image() reproduces every box pixel of the painted PNG (0 differ).
- Palette: the 63 kinds' palettes packed into 15 banks (a seeded search; greedy needed 18); bank 15 is the fallback
  (1 black, 2 white). The banks follow from the layout, so a repaint never moves them.
- Paths A, A', D: enh_pick looks a draw up in the hook page's directory (256 heads by copy >> 4; 217 records: copy, mode,
  variant (A Bub 0 / Bob 1; A' the round's selector 32270), store place, bank, check bytes for the Baron's three poses);
  the cache keys by record; a miss copies the painted patterns from the store (pages 30-36 at MMU slot 2: the ULA reads
  bank 5 directly). No record: converted in bank 15 (none in the recordings).
- Paths B, C, E: every image resident in both looks (slots 26-63, uploaded by the set-up from pages 28-29); alt ROM
  tables BTAB / CGTAB / ETAB give pattern and bank (the same in both looks).
- The Enhanced build = the one-colour build with banks 13-18 rewritten: a SET2 for the .nxc.
- Recolour: RECOLOUR (output 'enhanced'); recolour(nex, cmap) rewrites the hook page and the store banks from the build's
  own box table; colour_identity from the box table (keys bubble_bobble-1); sheets(BUILD, DIR) writes the painting's
  layout with the identity converted (the painting carried a schema of its own). Sheet pixels that cannot work: none.

## Main-loop paths (B, C, E; interrupts on)
- No page, no stack, no speed change: code and tables in the alt ROM, output through NEXTREG 0x34 (its own sprite index;
  the handler uses port 0x303B) and 0x35-0x39 / 0x75-0x79. Sprites: B 0-31 by the object's index (entry 38403 + 2i, from
  the object loop's frame: (SP) 34478 -> (SP+4), the collection's (SP) 34807 -> (SP+6)); C 32-36 by struct (0x5B00,
  0x5B0A, 49246, 0xFDEE, 0xFDF8); E 37-40 (2 x 2).
- Registers: each hook uses registers its routine sets before reading them: 41670 B D E H L (A, F as 41666's XOR A left
  them), 41685 F B D E H L, 41748 F B C D E H L, 43204 F B C H L (DE, the source, kept), 43482 F B C D E H L. R is taken
  3 M1s in and set at the exit. An interrupt inside such a routine saves and restores them (dead stack differs only).
- 41670 (not 41666): one displaced instruction; at 41666 a frame boundary between XOR A and LD (nn),A made the lockstep
  take the recorded interrupt late (two chunks desynced). 43204 (not 43201): 43202 is self-modified. 43474 hides the
  giant item when collected (interrupts off; NEXTREG and a pad). 32539 / 38891 hide sprites 0-40 themselves.

## Build
Hooks: asm/bubble_bobble_hooks.asm, alt ROM image 1 from 0x2000 (the game runs no ROM code; the font stays). Each site
is a JP over whole instructions; the hook replays them.
| Site | Original | Hook | IFF | What |
|---|---|---|---|---|
| 42496 | LD A,(IY+5) | e_draw | 0 | path A draw (1 or 2 sprites) |
| 42081 | LD A,(IY+2) | e_erase | 0 | its sprites hidden |
| 47591 | LD IX,0 | e_wide | 0 | path A' |
| 41583 | LD A,(IY+6) | e_dvar | 0 | path D; its last image hidden at the next interrupt |
| 37235 | LD IY,37456 | e_baron | 0 | the Baron removed |
| 36210 | DI / PUSH AF / PUSH BC | e_isr | 0 | a hide-all request (NextReg 0x7F), the landed figures |
| 32539, 38891 | LD HL,nn | e_round, e_cls | 1 | the request; sprites 0-40 hidden; a pad keeps R |
| 41670 | LD (41740),A | e_bdraw | 1 | path B |
| 41685 | LD A,(IY+6) | e_cdraw | 1 | path C (the STORE call is B's) |
| 41748 | LD A,(IY+5) | e_xerase | 1 (0: Baron) | a B or C sprite hidden |
| 43204 | LD A,(43065) | e_edraw | 1 | path E: image by source and a checksum of its 128 bytes |
| 43482 | LD A,(43065) | e_eerase | 1 | path E removed |
| 43474 | LD (43065),A | e_ecoll | 0 | the giant item collected |
- Memory: hook page (page 26) at slot 0 only in the handler's hooks: state, kind tables, palette, conversion table,
  cache, Enhanced directory, stack at 0x1F00. Store: banks 14-19. No game RAM written. Start-up tail at 0x9644 (the
  stack space below its low-water mark: untouched or write-first in all three recordings, `scan`); round 2's 0x6200
  held round 3's level data, read at frame 2,710 (the selftest's ROM-paths check found it): the earlier builds were
  wrong there.
- Figures: 22 path A figures, sprites 64 + 2f and 65 + 2f; clip window y 16-191.
- Patterns: cache of 26 entries (slots 0-25), keyed by copy and mode (Enhanced: by record); a miss fills the oldest
  entry no figure shows. Resident: B 52-79, C 80-94, E 96-127.
- Speed: handler hooks at 28 MHz (hlib_speed); main-loop hooks at the game's speed. DMA / DDMA: not used (the work is a
  table conversion or a 128 / 256-byte copy, OTIR from the store).

## Results (2026-11-30)
Builds: plain 0361edf3, one-colour sprites a0d4e90d (_loading 27884352), Enhanced 10756ff4 (_loading ce436856): the
hooks at 0x2300 since round 4 (the loader's prints need the ROM at 0x2211); every row ran again on them.
| Check | Result |
|---|---|
| Lockstep, bubble.rzx, each look | 145,152 frames IDENTICAL (registers after every hook; RAM and registers at every frame end): draws A 245,339, A' 133,885, D 36,912, B 229,227, C 14,028, E 1,168; sprite pixels against the original draws: one colour 87.9M, Enhanced 106.3M (416,136 painted draws, none unpainted); 484,143 dead-register probes |
| Lockstep, bubblelevel80.rzx / bubble_2p_gameover.rzx, each look | 5,889 frames (the boss: E 688) / 3,903 frames (Bob, two players to game over): IDENTICAL |
| Painted images | path A: opaque pixels exactly the original's (mask kept); other paths: every original ink pixel opaque |
| Unit cases, each look | 56 hook-speed cases, Bob, an unknown struct, a full cache, hide-all, requests, 111 main-loop images, 218 painted images, 2 probe cases: PASS |
| Negative controls | 12 of 12 caught (erase, R, black / transparent, ranges, hide-all, speed, B / C / E tables, Enhanced records, the Baron's poses) |
| Recolour | Enhanced with its map = itself; one colour + map = Enhanced; empty map both ways; the painted PNG through `nexclash.py recolour`: the build itself |
| Boot | every build, with and without NEXLOAD: OK |
| Pace, OverSpec | interrupts a frame, 2 seeds of about 6,000 frames: +0.00% in both looks; main-loop hooks 1,310 T a frame at 3.5 MHz (1.8%), 4,230 in the boss round |
| Soak, OverSpec | 15 emulated minutes each look (45,777 frames, a new game every 900): every frame ran, no still stretch, 169 / 170 distinct screens of 180 |
| Selftest | `--game bubble_bobble --verify --stamp`: rebuild MD5s, the recolour guard, the verify above, ROM paths on all three recordings: PASSED, stamped |
| NXC 1.0 | 1df2338e1506d8db468efab6eb03aa4a, 50,965 bytes: the Enhanced tape build, One colour (SET2, `colours_label`), 7 trainers, SCR1, build_screen nex, nexclash / nex_md5 / notes / proof fields |
| Loader check | the fed loader to the controls menu against the real tape's run: 114,688 bytes equal, with and without NEXLOAD |
| Installer | from the real menu state: no cheat, two, Continue, all seven; the fix on and off: PASS |
| Combinations | `make_nxc`: 256 rebuilt by nxc.apply; the loader's Z80 harness (jattree/nxc main): 384 of 384 equal to nxc.py, the fix off's 128 plain .nex included |
| Menu tests (jattree/nxc) | RealLoaderMenuNex PASS; RealPatches fails by one stack byte (bank 10, 0xDFFD), as it does on Cabal 1.1 and Renegade III 1.1: the test's, not this patch's |
| OverSpec from the .nxc menu | a fresh data dir each: the default, One colour, Infinite lives: round 1 play; Pause skip and Continue: 3 skips to round 4, game over, the next game on round 4; the fix off (OverSpec's menu keeps the fix on): the plain .nex run directly, with and without cheats, to round 1 in the original look |

## NXC (1.0: nexclash/bubble_bobble_tape.py, `make_nxc`)
- Why a feeder: the TZX's blocks are encoded (`nxc.py make` finds no game bytes on them). Tape: BASIC (USR 52480), the
  loader (0xCD00), 191 blocks read by its routine 52596 into 0xFE00 (265 + (65301) bytes); its second part, decrypted
  to 0xFA00 (key from 0xCD00-0xCEFF), reads the rest with 64144 and ends at 64106 (twice); then the controls menu
  (62908) and the game's entry 36035 (DI / LD SP,38621 / CALL 38387 / EI).
- Start (TAP1, the fix on and off): tap2sna --start 52480 (bubble_bobble_tape_start.z80) with DI / NEXTREG 0x50,8 /
  JP 0 at 52596, the feeder page in 128K bank 4 (Next page 8, `bb_feed.bin`) and 0x5B00-0x5B57 zeroed (below).
- Tape banks: the 191 blocks (the tape's 5 to 195, raw) in 512-byte slots, 16 a page: banks 20-25 (pages 40-51),
  `--tape-bank`; block k at page 40 + k / 16, offset 512 (k mod 16).
- Feeder page (page 8 at MMU slot 0 only while it runs; entries at 0, 3, 6, 9):
  | Entry | From | Does |
  |---|---|---|
  | fp_feed1 | 52596 | block k to 0xFE00 (its page at slot 1), BC DE HL kept, A 0 / F 0x44; k = 44: the plant XORed in (53 bytes, checksum balanced by dead byte 64204); k = 47: 52596's bytes back (the stage-2 key reads them); out through ROM 0x03F6 (EI / RET) |
  | fp_feed2 | 64144, planted (port I/O maps page 8, CALL 3) | the same for stage 2 (DE 265, IX 0xFF09, interrupts off) |
  | fp_end2 | 64106, planted (JP 64168: CALL 6, then the replaced LD A,2 / LD (23659),A, JP 64111) | 36035 checked (FP_OLD2), DI / NEXTREG 0x50,8 / JP 9 written there |
  | fp_inst | 36035, after the controls menu | the cheats whose flags are set (FP_CHEATS: flag, address, n, old, new; old checked); with the fix on (the alt ROM's first 4 bytes at 0x2300 = FP_SIG) the game's sites from STAB, all checked first; 36035 back; out through ROM 0x04C1 (RET), registers kept |
- Hooks at 0x2300 (ORG): the loader's prints call the ROM's colour routines at 0x2211-0x2272.
- Fix off: the loader writes the plain .nex (start, tape banks, stub) only if the start leaves its tail a place; SP
  0xC339 does not and 0x5B00 held the 128K ROM's routines, so it got a .z80 without the tape banks. The start zeroes
  0x5B00-0x5B57 (never called; the loader's code covers all 88 bytes by the menu: the loader check).
- Cheats: trainers (TRN1), each POKEs 1 to its writes' flags (bank 4 offsets 43, 49, 55, 61, 67, 77, and 97 + 109 for
  Continue; FP_CHEATS 96 bytes): the same with the fix on and off; no four-toggle limit.
- Enhanced by default with no loader change (the owner's choice): the Enhanced tape build the base, the one-colour build
  the set, its line named "One colour" (`colours_label`).
- Checks: `loader_check` (booted with and without NEXLOAD to the menu: every RAM byte as the real tape's run, but FRAMES,
  dead stack, stage 2's dead stack 0x60C0-0x60FC and the trampoline); `installer_case`; `make_nxc` rebuilds 2 looks x
  128 cheat sets.
- Dean's note (2026-11-30): all of it lives in this engine (the tape module, the .asm's feeder block); no shared delivery
  or multiload code changed. One pass, no inter-level screens; the loading picture shows while patching (SCR1).

## Cheats (archive .pok; original bytes checked in both recordings; on the .nxc as trainers, off by default)
| Cheat | Writes | Verdict |
|---|---|---|
| Infinite Lives | 43873 = 195 (JP P -> JP) | on the menu |
| Immunity | 43835 = 150 (BIT 2 -> RES 2,(IY+90)) | on the menu |
| Fast Bubbles / Long Bubbles | 43933 = 3 / 43929 = 16 | on the menu (from the first death on) |
| Immunity after death | 44002-44004 = C3 F4 AB | on the menu |
| PAUSE for next level | 36854-36858 = FF FF C3 07 8D | replaced: 36854-36861 = F1 CD 0A 8E E1 C3 09 8D (below) |
| Always Get Heart | 35397-35398 = 3E 0A | unsure (type 10 is the heart in the painting's table: check) |
| Start on level N | 34313 = N + 1 | drop (cleared at game start) |
- Pause skips the round: a jump to 36105 from the pause wait leaves the wait's PUSH AF and its caller's return on the
  stack, 4 bytes a pause; after three the game crashed at game over (the simulator, from bubble_bobble.z80, also
  without Continue; OverSpec: the machine reset). The form used: POP AF, CALL 36362 (the tune back), POP HL (the
  return dropped), JP 36105; three skips then four game overs with SP back to 38613 at each round.
- Continue on same round (new): 38650-38653 AF 32 09 86 -> 21 09 86 35 (DEC (34313) in the set-up 38623, which runs
  at the start and after each game over; A is already 0 from 43593 for the two stores after it) and 34313 = 1 at the
  entry (0 there in the real load). Each round's start adds one, so the next game starts where the last ended. The
  title has no attract demo (2 minutes idle in OverSpec, the simulator's flags still): nothing else runs the set-up.

## Notes for the Complete mod (Stuart Campbell, ZXDB 46469; file awaited)
- Rounds: CP 82 at 38912 / 38926, wraps at 38915 / 38929: hook sites stay off 38904-38940 and the level tables. Every
  site above is; look each up in the mod's file first. New screens are scenery: hide the sprites on their entry. The
  mod's AY effects (bank 1, 53120) are untouched.

## Gates and recordings
- bubble_2p_gameover.rzx: OverSpec `overspec GAME --headless --record-rzx OUT --scenario S` (the game on the command
  line); two players from bubble_bobble.z80, seeded play, game over, back to the title.
- High-score entry: one high score (200,000) and no name entry at game over with 1,180 points; open (a score above it).
- OverSpec attract clip: ZXDB 722 already has an archive reel (722.rzx from bubble.rzx): not overwritten.

## Open
- Hardware: the test copy on the Next (the fix on and off, a cheat, Continue).
- The high-score entry recording; flicker beyond the frame-end check (OverSpec has no per-frame sprite-layer capture).
- The continued round is drawn in round 1's red and white (the game's first round of a game); the rounds after it
  have their own colours. Cosmetic; the owner's call.
- jattree/nxc: make_nfo says "Default (the game's own)" for a patch whose default is a painted look (`colours_label`):
  the test copy's .nfo has the line corrected by hand.

## Lessons
- [local: check which recording an analysis file covers] A whole-recording census of every draw path answered coverage.
- [deferred Open: reconsider when the engine converts the shifted copies (a line for patch.xor-overlay-keep-ula)]
  Pre-shifted copies are not always shifts of the aligned image: convert the copy the game draws.
- [local: the census key] Read struct addresses at the entry before writing a figure table (0xFED8 + 10j).
- [local: BRIEFING already names it (dizzy6._rw_simulator); read before writing a verifier] A hook page at slot 0 needs
  dizzy6._rw_simulator in the verifier.
- [local: a figure removed without its erase] The Baron, a defeated enemy turning into an item, and (round 3) the giant
  item collected at 43441 have no erase call; the "not shown for 50 frames" check found each.
- [local: Bleepload] The TOSEC tape's blocks are encoded: the .nxc needs the loader feeder (NXC_PATCHES 2).
- [local: OverSpec for pace] OverSpec has no execution counter; interrupts taken a frame is its pace measure here.
- [doc docs/LEARNINGS.md §2.5 Verification method] A JP over two displaced instructions in interrupts-on code let a frame
  boundary fall between them; the lockstep took the interrupt late. The B hook moved to the one-instruction 41670.
- [doc docs/LEARNINGS.md §2.1b Hook design and safety] Registers the routine sets before reading are free, but an
  interrupt moves them into the stack and the alternates: prove deadness per call (dead_probe) and sync.
- [local: model what the set-up uploads] The verifier's Next model needs the resident patterns the set-up uploads.
- [local: the painting layout's own identity] sheets() converts the painting's identity to the engine's.
- [local: BRIEFING A2 already says auto proves new builds' tails; round 2 never ran it] The tail at 0x6200 sat on
  level data read at round 3; the ROM-paths check caught it; `scan` over every recording placed it.
- [local: OverSpec recording] Its replay recorder takes the game named on the command line, not one a scenario loads;
  an unknown flag (`--list-tools`) opened the windowed program (stopped at once): only documented flags.

- [doc docs/NXC_PATCHES.md §4. Cheats] The archive PAUSE skip left 4 stack bytes a pause: a crash at game over.
- [doc docs/NXC_PATCHES.md §4. Cheats] Tape banks with the fix off need the plain .nex, so a place for its tail.
- [doc docs/NXC_PATCHES.md §4. Cheats] Seven cheats: trainers POKE flags in the feeder page (no toggle limit).
- [deferred Open: reconsider when jattree/nxc is next changed] make_nfo calls a renamed set's default "the game's
  own"; RealPatches compares a stack byte (bank 10, 0xDFFD) on every patch.
- [local: Bleepload] Stage 2's key is read from the loader's code page: the stage-1 trampoline goes first.

## Technique use
- detect.gameplay-screen-readers: helped (the ULA kept whole); detect.pacing-structure: helped (hooks in the handler)
- patch.xor-overlay-keep-ula: helped (all RAM compared, no screen model); patch.whole-altrom-image: helped (hooks and
  the main-loop tables from 0x2000)
- patch.restore-speed: helped (handler hooks); patch.preserve-r: helped (hlib_r; main-loop hooks: R taken 3 M1s in)
- optimise.pattern-cache: helped (Enhanced keys by record: half the pattern bytes of the one-colour look)
- patch.runtime-colour-map: helped (painted images copied on a miss; colour banks the game never reads: recolour)
- verify.update-locked-pace: helped in round 2 (JNext); round 3: OverSpec interrupts a frame
- patch.display-atomic-switch: no help (the hooks run where the original draws)

## Friction
- reuse: [tool nexclash.rzx] trace / cut / extract for the census, the IFF check, round frames and captures;
  coloursheet.read / changes / redraw and recolour.run unchanged for the painting
- retries: [local: the two-instruction B site; dead registers and interrupts; the resident patterns in the model]
- environment: [local: the full verify needs 8 workers side by side, about 6 minutes a look for bubble.rzx]
- hand-rolled: [local: OverSpec pace (reset-robust counter), soak, captures and the recording scenario: scratch scripts]
- hand-rolled: [local: the loader harness's every-combination run (bb_harness_check.py) and OverSpec runs from the menu]
- scratch: [none: the scratch scripts stay in the session folder, none belongs in the repo]

## Stage log
- 2026-11-30, stages 0-1 (analysis and design), about 3 h, ~70 tool calls, 1 owner round (colours: the arcade's).
- 2026-11-30, stage 2 round 2 (paths A, A', D, verify, unit, negatives, pace, soak, record), about 7 h, ~200 tool calls.
- 2026-11-30, stage 2 round 3 (paths B, C, E; Enhanced colours; recolour and sheets; both looks verified; a two-player
  recording; OverSpec pace, soak, captures; the loader studied), about 6 h, ~200 tool calls, 0 owner rounds; whole
  reads: bubble_bobble.py and its asm.
- 2026-11-30, round 4 (NXC 1.0: feeder, installer, trainers, fix-off plain .nex, checks, test copy), about 7 h,
  ~250 tool calls, 0 owner rounds; whole reads: none new.
