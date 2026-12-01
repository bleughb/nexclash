# Bubble Bobble (Firebird, 1987, 48K / 128K) - engine `bubble_bobble` (stage 2: every path built, both looks verified)

Techniques: `patch.xor-overlay-keep-ula`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`, `optimise.pattern-cache`, `patch.runtime-colour-map`, `detect.gameplay-screen-readers`, `verify.update-locked-pace`
Planned for the rest: `detect.pacing-structure`

## Next session
Stage: 2 (build)   State: 2026-11-30 round 3: every moving figure is a sprite (paths A, A', D in the handler; B, C, E
in the main loop), in two looks: one colour a kind (the default build) and Enhanced colours (the owner's painting).
Both looks verified in lockstep on all three recordings, unit cases, 12 negative controls, recolour both ways, OverSpec
pace and 15-minute soak. No .nxc yet: the Bleepload feeder is next. Record written; selftest --verify PASSED and stamped (verified).
Inputs (private, nexclash-upstream/reference-local/bubble_bobble): bubble_bobble.z80, bubble.rzx, bubblelevel80.rzx,
bubble_2p_gameover.rzx, bubble_bobble_loading.scr, the painting (Bubble_Bobble_PAINTING_SPRITES_layout.json,
_painted.png, the guide .png), the archive .pok; the TOSEC TZX in overspec/testing/tosec/files/Games/[TZX]/
Branch: add-bubble-bobble (b2061c91)   Commit: none (the owner commits)
Start with: the .nxc ("NXC" below): ldr_entry start, the feeder at 52596 and its copy at 0xFA00, the installer after
the controls menu, the loader check; then NXC 1.0, cheats, menu combinations, the test copy.
Read: "NXC", "Cheats", "Open" below; nexclash/seymour.py (the feeder template); docs/NXC_PATCHES.md 2-6.
Scratch (this round): /tmp/claude-1000/-home-jon-Dev-Projects/803dad54-703d-43b5-83b8-436dac4bcc10/scratchpad/bb (nxc/:
ldr_entry.z80, full.z80, the loader traces; cap/: round captures; b2/: builds, pace and soak)
Open: the .nxc and everything after it; Enhanced on by default (needs a loader change: "NXC"); the high-score entry
recording; the flicker check beyond the frame-end lockstep.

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

## Rendering model (census of both recordings, pilot runs/bubble_bobble/stage1/census.py; counts over bubble.rzx)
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
Builds: plain 0361edf3, one-colour sprites 0f4dcf22 (_loading 79d5b6cb), Enhanced a01ec8fe (_loading 63ed4c10). The
lockstep and unit rows ran on the builds before the tail moved (070bb31d / 87cacaa5: the same bytes but the boot tail).
| Check | Result |
|---|---|
| Lockstep, bubble.rzx, each look | 145,152 frames IDENTICAL (registers after every hook, RAM and registers at every frame end): draws A 245,339, A' 133,885, D 36,912, B 229,227, C 14,028, E 1,168; erases 295,868 + 10,414 main loop; 5 giant items collected; 83 hide-alls; one-colour: 61,247,099 + 26,678,611 sprite pixels against the original draws, 85,993,565 at frame ends; Enhanced: 416,136 painted draws, 0 without a painted image, 73,613,629 + 32,704,314 pixels, 103,850,389 at frame ends; 484,143 dead-register probes |
| Lockstep, bubblelevel80.rzx, each look | 5,889 frames IDENTICAL: A 3,905, A' 6,955, B 21,501, C 3,017, E 688 (the boss); Enhanced 10,860 painted draws; 49,949 probes |
| Lockstep, bubble_2p_gameover.rzx, each look | 3,903 frames IDENTICAL: A 5,881 (Bob's included), A' 5,120, D 75, B 1,736, C 175; Enhanced 11,076 painted draws, all |
| Painted images | path A: the sprite's opaque pixels are exactly the original's (mask kept); other paths: every original ink pixel opaque |
| Unit cases, each look | 56 hook-speed cases; Bob; unknown struct; 120 draws past a full cache; rewritten copy; hide-all with 22 figures; requests; 111 main-loop images (every B entry, every C graphic on every struct, every E image); 218 painted images (every A / A' / D record, the Baron's poses by bytes, an unknown pose falls back); 2 probe cases (a live register refused): PASS |
| Negative controls | 12 of 12 caught: erase leaves the sprite, draw R one short, black / transparent swapped, no mutable ranges, hide-all ignored, speed left at 28 MHz, B / C erase leaves the sprite, main-loop R one short, B images one entry off, E checksums wrong, Enhanced records one image off, the Baron's poses not told apart |
| Recolour | recolour(Enhanced, its map) = itself; recolour(one-colour build, map) = the Enhanced build; empty map both ways (guard PASS); `nexclash.py recolour` with the unchanged sheet and with the owner's painted PNG: the build itself each time; identity validated |
| Boot | every build, with and without NEXLOAD: OK |
| Pace, OverSpec | interrupts taken a frame, 2 seeds of random play (about 6,000 frames each): 1.0000 against 1.0000 in both looks (+0.00%). Main-loop hook time at 3.5 MHz: 1,310 T a frame on average over bubble.rzx (1.8%), 4,230 in the boss round (6%; the E checksum 5,336 T a draw) |
| Soak, OverSpec | 15 emulated minutes each look (45,777 frames, seeded play, a new game every 900 frames): every frame ran, no still stretch, 169 / 170 distinct screens of 180 |
| Captures, OverSpec | rounds 1, 4, 22, 40 from bubble.rzx states, original / one-colour / Enhanced (scratch cap/): the painting shows as approved |
| Selftest | `selftest.py --game bubble_bobble --verify --stamp` on the final builds: rebuild MD5s, the recolour guard, the verify above, ROM paths on all three recordings (the tail never read before written): PASSED, stamped |
| Hook T (mean) | at 28 MHz, bubble.rzx one-colour / Enhanced: draw 5,711 / 4,217, wide 11,909 / 5,306, OR 3,822 / 3,224; pattern bytes 15.2M / 3.2M |

## NXC (not built: the Bleepload feeder is next)
- `nxc.py make` refuses the TZX: the blocks are encoded, so the game's bytes are on no block.
- Tape: BASIC (USR 52480), the loader (512 bytes at 0xCD00), then 191 blocks read by its routine 52596 (0xCD74, standard
  pulses, short pilots) into 0xFE00 (265 + (65301) bytes); checked (0x64, block number), 256 bytes copied to (0xFF02),
  then the block's own code runs (JP (HL) at 52574) and returns to 52513. The loader moves to 0xFA00 on the way. After
  the last block: 23455 copies the screen, KEY-SCAN, JP 62908: the controls menu (keys 1-4 at 63076), then the game's
  set-up (IM 2 at 38457). tap2sna's end-of-tape state is still in the loader (PC 64297).
- Plan (NXC_PATCHES 2, Seymour): start at ldr_entry (tap2sna --start 52480); the 191 raw blocks as tape banks (a 512-byte
  slot each); a feeder at 52596 and at its copy (block k to 0xFE00, the routine's registers as the real load leaves
  them); an installer after the menu, before the set-up code runs, writing the 14 sites after checking them; the loader
  check (every RAM byte as the real load's run, FRAMES and dead stack excepted).
- Dean's note (2026-11-30): he is moving multiload handling for NXC into shared code (inter-level loading and "press
  play" screens skipped by default unless they add to the game). Keep the feeder self-contained in this engine (no
  edits to shared delivery or multiload code) and write here exactly what it does and where (sites, banks, slots), so
  it can move onto his mechanism when it lands. Bubble Bobble loads in one pass: no inter-level screens to skip; the
  game's own loading picture stays shown while patching (SCR1).
- Enhanced on by default: the format cannot. Every set's menu line starts [OFF] (NXC-FORMAT "The menu"); a menu .nex
  starts where its writer's choices put it. Needed: an INF1 key (say `colours_default=Enhanced`) read by
  firmware/menu.asm and nexclash.asm to start the colours line on that set, nxc.py writing and listing it, the spec and
  its tests. The other way, with no loader change: the painted look as the base and the one-colour look as the set,
  renamed by `colours_label`; the owner's decision.

## Cheats (archive .pok; original bytes checked in both recordings)
| Cheat | Writes | Verdict |
|---|---|---|
| Infinite Lives | 43873 = 195 (JP P -> JP) | keep |
| Immunity | 43835 = 150 (BIT 2 -> RES 2,(IY+90)) | keep |
| Fast Bubbles / Long Bubbles | 43933 = 3 / 43929 = 16 | keep (from the first death on) |
| Immunity after death | 44002-44004 = C3 F4 AB | keep |
| PAUSE for next level | 36854-36858 = FF FF C3 07 8D | keep as the clean C3 09 8D |
| Always Get Heart | 35397-35398 = 3E 0A | unsure (type 10 is the heart in the painting's table: check) |
| Start on level N | 34313 = N + 1 | drop (cleared at game start) |
- New: "Continue on the same round": 38650-38653 AF 32 09 86 -> 21 09 86 35 (DEC (34313)); needs 34313 = 1 at the start
  and a check of the title's demo. With the tape start, cheats are logic toggles the installer writes (NXC_PATCHES 4).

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
- The .nxc ("NXC"): feeder, installer, loader check; NXC 1.0 with SCR1, the build / nexclash / nex_md5 fields, the
  Enhanced SET2, the cheats (off by default), every menu combination rebuilt, notes in plain words; the test copy in
  ~/nxc-test/Bubble Bobble 1.0 test/ with OverSpec captures from the nxc menu in both looks.
- Enhanced on by default (a loader change, "NXC"); the high-score entry recording; flicker beyond the frame-end check
  (JNext's flicker command; OverSpec has no per-frame sprite-layer capture).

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
- scratch: [none: the scratch scripts stay in the session folder, none belongs in the repo]

## Stage log
- 2026-11-30, stages 0-1 (analysis and design), about 3 h, ~70 tool calls, 1 owner round (colours: the arcade's).
- 2026-11-30, stage 2 round 2 (paths A, A', D, verify, unit, negatives, pace, soak, record), about 7 h, ~200 tool calls.
- 2026-11-30, stage 2 round 3 (paths B, C, E; Enhanced colours; recolour and sheets; both looks verified; a two-player
  recording; OverSpec pace, soak, captures; the loader studied), about 6 h, ~200 tool calls, 0 owner rounds; whole
  reads: bubble_bobble.py and its asm.
