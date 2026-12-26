# Cobra (Ocean, 1986; 48K) - engine `cobra` (pilot game: unattended, emulator only)

## Next session
Stage: 4 (hardware + colour)    State: 1.5 (2026-12-16, branch nxb-cobra): Enhanced colours (the figures and the panel)
and Painted scenery (the three stages, read from cobra.nxb) are two toggles over the base, built by `auto`
(nexclash/cobra_enhanced.py); the default build played on a KS3 2026-11-26, the options emulator only. Inputs:
specnext/reference/cobra/ (cobra.z80 md5 0268fb4d = TOSEC "Cobra (1986)(Ocean).z80"; cobra_colour_lives,
cobra_colour_all, cobra_mono_all, cobra_colour_nocheat; the painted set, "Enhanced colours" below).
Verify with NEXCLASH_NEXT_ROM = enNextZX.rom from the card.
Start with: the stamp (`selftest.py --game cobra --verify --stamp`, a maintainer); the 1.5 hardware checklist below.

Techniques: `detect.gameplay-screen-readers`, `detect.tracked-unit`, `patch.runtime-colour-map`, `patch.restore-speed`,
`patch.whole-altrom-image`, `patch.pace-limiter`, `optimise.pattern-cache` (recipe and results: docs/records/cobra.json)

## 1.5: Painted scenery from the .nxb picture pack, Enhanced colours split off (2026-12-16)
Jon, 2026-12-15: Enhanced colours is the figures and items, never the blanket picture; painted backdrops go in a
picture pack beside the patch. 1.4's switch is now two independent toggles, off by default: **Enhanced colours**
(figures, bullets, items, panel) and **Painted scenery** (stages and ground). Model: 3D Stock Car 1.2. Layout:
cobra_enhanced.py's docstring. Painted by Jon Attree (the credit and colours_by).
- The base is the sprite build listing the options' banks (21, 22, 30, 31), so a toggle is bytes over it. Each option
  has its own code page (42, 43), half of bank 2's free run and sites; each reads the other's state byte (e_cfg, s_scen).
- A stage (RoundNumber 0-2, kind 0) is its six 8K stage pages (46-51: map, ground, Layer 2 tiles), one entry, codec
  `nxc.cobra-stage-zx0@1` (this game's: n streams 2-6, a zero byte, six 16-bit lengths, n ZX0 streams of one page;
  asm/cobra_nxb.asm checks every field first). The shared reader is page 44, its buffer pages 52-59. s_round (0x8DF9,
  SetupRound's call, interrupts off) reads a stage only when the pages hold another: never mid-play. Any failure: the
  game's own scenery; a failed entry is not read again. Game over and a new level turn Layer 2 off (s_over, s_level).
- Path: INF1 `nxb=cobra-1986 cobra.stages.1 2 22:1024`; `NEXCLASH_PACK_PATH` makes a test build. The game checks
  game_id, fits and codec itself.
- Recipe: the loading screen, cheats and both palettes editable; the 91 painted poses preview only; the three stages
  pending_assets (2048 x 144 RGB, `export_stage` / `stage_import`). `NEXCLASH_ASSETS_FROM` builds from an export.
- Verification: `verify_options` replays each recording on the base and each option at every site reached (registers
  with R, memory but the option's bytes, the stack's last 64 bytes, slots and speed; card on nxbreader's model);
  `unit_options`: the pack's paths and each stage's picture; 5 negative controls.

Results, 2026-12-16 (evidence/2026-12-16-nxb-cobra): base 9b10ddf0, Enhanced 7ba35483, scenery 7de8ff39, both
28a48ea1, boot OK; options IDENTICAL to the base on the 4 recordings (37,054 frames, 54,648 site events); unit 110,
negatives 5/5; a read adds 2.1-5.8 frames at a round start; OverSpec: pack, missing, damaged, another game's, nxc
main's loader as designed; round trip byte for byte. `auto`: base IDENTICAL, ROM paths clean on all five, PASSED.

## Enhanced colours (1.4, 2026-12-02): the painted set (split in 1.5, above)
Published as Cobra 1.4 in jattree/nxc (cd81df5) by a side script over the 1.2 sprite build; carried into the toolkit
2026-12-02 with the same bytes. Look: Joffa's Cobra kept (headbutt, burgers, SKORE, duck meter), painted by material.
- Inputs (specnext reference/cobra/, record inputs with a role): each stage's 2048 x 144 painting and 48 x 16 ground
  (cobra_<stage>_painted.png, cobra_<stage>_ground_painted.png), 92 painted sprite frames (90 and the two bullets,
  cobra_sprite_<address>_<name>_<phase>_painted.png), their layout (cobra_sprites_painted_layout.json) and palette
  (cobra_sprites_palette.json). In specnext, not read: the tiles and skies the stages were painted from and the sprite
  brief. Four images keep the default: 0xCDD0, 0xCE90, 0xD670 and the duck 0xD610 (why: Code map).
- The panel: nexclash/cobra_enhanced_hud.py draws it from the game's font, weapon pictures and duck. Factory's code-0
  cells come from the game's map (0x63DE).
- 1.4's proof (2026-12-02): Enhanced 28e74b63 = published cdae3ff2, sprites d5096a93 = 507914af, each less its loading
  screen. OverSpec: both play; stages, panel, weapon cards, duck; Factory stress (7 top-clipped figures) 362 video
  frames an update window (543 on 1.3), its 1,022 clipped cases equal to the source pixels.

## Import (2026-11-05)
Ported from Jon Attree's .nxc work (pilot base 1d2faa4, head 625e759; look approved in JNext, befe11d9): a new build
with the new defaults and hook timing, same picture.
Whole alt ROM image (patch.whole-altrom-image) in both builds; the plain build carries Sinclair's ROM too. Own BASIC
start; caller's speed restored at every exit; Pace ORIGINAL by the limiter and prepared patterns. R: the game reads only bit 7; hooks never write R; the verifier compares bit 7. .nxc v1.0, TOSEC .z80.

## Inputs
Snapshot: the TOSEC "Cobra (1986)(Ocean).z80", md5 0268fb4d76200708849269c9747b65ff (the pilot's tap2sna of TOSEC
[a3][a3].tzx was not used). Loader state: BASIC line 5 PAUSE 0 on the loading screen, game in memory, line 6 RANDOMIZE
USR 44816. The tape's screen (.tap block 3) = the snapshot's 0x4000-0x5AFF: the build shows it from bank 5.
Correction (2026-12-02): the published .nxc's loading picture (2026-11-29, "from the TOSEC tape") has row 17, columns
28-30 = 0x00 where the snapshot has 0x46; the toolkit's outputs carry no loading screen, the published ones add it.
No Fuse and no human: recordings by work/cobra_rec.py (pilot run folder), biased random keys; cheats only in the RZX
snapshots.
| Recording | Mode | Cheats | Reaches |
|---|---|---|---|
| cobra_colour_lives | COLOUR | lives | round 1: the whole scrolling map, wrapped several times |
| cobra_colour_all | COLOUR | lives, weapons, round end | rounds 1-7, all 3 level types, weapons 1-3, bullets |
| cobra_mono_all | MONO | lives, weapons, round end | rounds 1-6, weapons, bullets |
| cobra_colour_nocheat | COLOUR | none | 3 games to game over, high score entry, menu, restart |

## Start-up
2026-11-02: on NextZXOS's ROM3 the stacked 0x1B76 slid into other code, so the first build used a key-wait stub
(cobra.py START_STUB, now False, unit case kept). Since 2026-11-05 alt ROM image 1 is Sinclair's, so BASIC goes on as on
a 48K (PAUSE 0, USR 44816): both builds start from the snapshot. Proof: the ROM path check (4 recordings) and JNext 1.1.104.

## Rendering model (PLAYBOOK 2): full redraw, direct to screen
Ink is 0 (or the sky colour); blank = 0xFF, so a figure's LIGHT pixels are PAPER: mask 0 + gfx 0 clears the bit and the cell's paper shows. That is the clash.
Main loop 36396: wait for interrupt (40852: R bit 7, set by the ISR's LD R,255, is the frame flag; beeper there; the RNG
0xA507 is also called from that wait, 41022, so the game's randomness follows its timing), DI, ground 0x9D10, logic, 38398
raster wait on the floating bus, 40074 scenery (compiled PUSH blit), 41037 stars, 39651 figures (bullets 0x9ED1 inside it),
ground 0x9D10 again, EI at 0x8E75. Code map below.
| Figure | Plot | Notes |
|---|---|---|
| player, carried weapon, 7 enemies / burgers and other pickups / explosion pieces | 39819, 39812, 39744 (top clip) -> loop 39865 | rows in pairs, 3 columns, preshifted by 2 pixels |
| bullets (3) | 40714, 40716, 40733, 40735 | 8 x 4, overwrites its bytes |
Death loop 36596: 20 x CALL 39651 with NO redraw, interrupts on.
Readers (`scan --writers`): the ULA is read only by the plotter's own AND, the stars (41075, 41080) and 42107 (a wipe).
No recording writes any byte of the 91 listed images (work2/gfxwrites.py, all 4 recordings).

## Code map (2026-12-20: snapshot disassembly + traced replays; known, not hooked unless said)
- Ground 0x9D10 runs twice a step (0x8E30, 0x8E4E; all 2,824 steps, colour_all + nocheat): the only 50 Hz part.
- Pace: a step is 2 frames (1,685 of 1,705, colour_all): 25 a second. Phase 0x89FE moves 1 a step; the blit takes phase
  AND 3 as one of 4 pre-shifts, bit 2 as one byte more (0x9C98-0x9CB8): 2 px a step (the picture's best fit in 919 of
  1,034 steps). A map column change sets 0x9DAB = 4 (0x9788); 0x9E18 then builds 2 scroll-code columns (0x9E24) a step,
  so 4 steps in a row of every 8 run ~4,000 T longer (median 95,464 vs 91,462 T DI to EI), still 2 frames. Not every 4th.
- IM 2 (0xA64F): I = 0xFD, 0xFD00-0xFE00 = 0xFF, 12 bytes from 0xA670 to 0xFFF4: JP 0xA67C ... 0x18 (JR) at 0xFFFF,
  whose offset is ROM byte 0: 0xF3 in Sinclair's 48K ROM = -13 -> 0xFFF4. Another ROM 0 byte sends every interrupt
  elsewhere: ROM 0 must be Sinclair's. Handler: EI, R = 0xFF (frame flag), RETI. Replay: I = 0xFD, 0xFFFF and 0xFFF4
  2,252 times each in 3,000 frames; tune code (0xF384-0xF4CC) re-points the JP.
- Attribute scroller 0xA725 (0x8E39): colour only (0xFCD9 set = mono: RET), LDI rows via 0x8A20; an attribute writer
  the kb omits: 259 of 1,705 steps changed attributes (to 128 bytes), mono none.
- Game reset 0xA955 (0x8E29): clears 0xFCB0-0xFCD7, builds the scroll code, draws scenery, ground, figures: 0xAA04 (43524,
  hooked) is the third caller of 0x9AE3, with 0x8E4B and 0x8EF7.
- Laser sight 0x9860 (0x9622, weapon 0xFCBF = 3): 12 bytes via 0xA52E at x 8 or 144, inverted each call; a direct ULA
  write, not hooked, before the blit, which rewrote all 12 in 249 of 384 draws (colour_all, poison test); else 1-2 at
  x 8-23 stay, in black-on-black cells. Mono: 2 of 294 left 6 bytes at x 144-191 for a step.
- Lives 0xFCD8 (IY+0x28, IY = 0xFCB0): 3 per new game (0xAA7C), +1 at 0xA195, -1 at 0x8EA0-0x8EA4 (a poke to it is
  reset). 34925 (0x886D): low byte of image 0x16's graphics (0xBD50) in the image table 0x882B. No nexclash file pokes it.
  The recordings' lives cheat POKE 36515,183 (0x8EA3 DEC A -> OR A): colour_all 5 deaths, lives unchanged; colour_nocheat 12 deaths, one less each.
- Four default images: table-walk frames (0x9B9D-0x9BB0) no pose draws: image 2 phase 3 = 0xCDD0, image 4 phase 3 =
  0xCE90 (in Girlfriend frames), images 0x0A/0x0B phases 1-3 = 0xD610 (panel duck, 0xA234 from 0xA1C9), 0xD670. No
  replay plots them: no pose to paint.
- Boss 0xAABB (43707): from 0xAB2F if 0xFCD2 is set and stage type 0xFCDD = 2; a free slot gets image 0x18 / 0x19
  (0xB8D0 / 0xBB10, night slasher, listed), weapon 0. No new draw path (0x9AE3). No recording reaches it.
- Round end 0x8F2F (0x8E81): bonus loop 0x8F4D, 0x50 score steps, 0xA0 when 0xFCDD wraps 2 -> 0. colour_all runs it 6
  times (640 steps): its cheat feeds the game's test at 0x8E79.
- Death loop 0x8EF4: each pass ends by 36,452 T after its interrupt (340 passes, 2 replays): no interrupt with SP in
  graphics; the build keeps figure phases within 2 %, so graphics stay as loaded.
- Not in docs/sites (grandfathered; derived table generated) nor the profile (a stamped dependency).

## Clash census (pilot work/cobra_census.py)
COLOUR: 49-57 % of plots span more than one paper; MONO 1.0 %. The engine targets COLOUR (the default).

## Build design
Sites and hook behaviour: top of asm/cobra_hooks.asm. ROM hooks 0x386E-0x3CBE in alt ROM image 1 (+ 20 register block);
state, stack, tables and the page code in Next page 26, mapped at slot 2 only inside a hook; the pattern store in pages
36-41 (banks 18-20), mapped at slot 6 only for its OTIR. Tail at 0xAE00 (zero, never touched). Plot index n owns sprites
and 4-bit patterns 4n..4n+3; a plot uploads only when (graphics address, rows) differ from that index's last.
- Upload: a listed image (91, profile colour_images) copies its prepared patterns (cobra.image_patterns, from the
  snapshot's bytes) with one OTIR a band; a painted, clipped or unlisted image builds them pixel by pixel.
- Pace: at each plot window's end pace_plot waits on the video line (NR 0x1E/0x1F) for the original's time: 252 T a
  row pair less 5, 32 T more a character row, less the hook's 3.5 MHz parts (T_FIX16). e_frame, hide_rest and e_bul
  pay into the debt (DBT_*), repaid by the next windows; e_frame prepays hide_rest's quick path. Measured on the model.
- Clip x 24-239, y 0-143: the original's black-on-black cells hide figures there.
Colour map (docs/COLOURS.md; patch.runtime-colour-map) unchanged from the pilot: sheets, recolour, nothing painted.

## Defaults taken (a human would have decided these; PLAYBOOK 3c)
1. Every figure a sprite: player, weapon, enemies, burgers and pickups, explosion pieces, bullets.
2. Scenery, stars, panel, text stay on the ULA and keep their clash.
3. Depth: plot order, all figures in front of scenery.
4. Colours: COLOUR mode bright white body, black dark pixels; MONO the play area's paper. No outline (owner's look).
5. Explosion pieces above the frozen figures, without the original's accumulating trail.

## Verify (what it checks)
Per plot, bullet and frame site: every register but R / T / MEMPTR, and R bit 7; no game memory written but dead stack;
each screen byte the original writes = (old AND mask) OR gfx at the modelled address; at the frame's end ULA + sprites =
the original's pixels, bit for bit. Each hook entered at the game's clock must leave it, slots 2 and 6 restored. Time
model (NextState): 28 MHz = 8 x 3.5, no wait states, NR 0x1E/0x1F from the frame T + skew; each figure phase within 2 %
of the original's. Unit: geometry, guard, cache, bullets, hide, palette, colour map, every-site matrix (NR 7 = 0-3).

## Results (stamped run 2026-11-05, `selftest.py --game cobra --verify --stamp`; simulation only)
Builds: cobra.nex 2ec883ba2f88ef4fcda0623c2b985777, cobra_sprites.nex 00ead70a486598fb9b908feb675680ee; boot OK.
| Recording | Frames | plot / top clip | bullet | frame | round / text | Verify | Picture pixels | Uploads |
|---|---|---|---|---|---|---|---|---|
| cobra_colour_lives | 14024 | 17850 / 6 | 0 | 4781 | 1 / 1+0 | IDENTICAL | 9115792 | 11325 |
| cobra_colour_all | 9016 | 11014 / 1 | 837 | 1817 | 7 / 1+0 | IDENTICAL | 4640704 | 7009 |
| cobra_mono_all | 7005 | 8230 / 0 | 407 | 1411 | 6 / 1+0 | IDENTICAL | 3631392 | 5182 |
| cobra_colour_nocheat | 7009 | 5098 / 0 | 0 | 1371 | 4 / 4+3 | IDENTICAL | 2609440 | 3181 |
Every hook ran. Unit PASS: plot geometry 210, bullets 12, palette 4, colour map 36 (+12 controls), every-site clock matrix
340 cases over 9 sites. ROM paths: both builds, all 4 recordings, every ROM byte the game runs as recorded; the tail
never read before written.
Negatives, full replays of cobra_colour_all, 12 of 12 DETECTED: plot / bullet hook never runs, no sprites, one row low,
pixel classes swapped, a register lost, cache key ignores graphics, leftovers not hidden, slot 2 left mapped, forced
3.5 MHz exit (at 7 MHz), limiter never waits (-39.0 %), store points at other images. Good build at 7 MHz: clean. Time model, cobra_colour_all: figure phases -0.89 % of the original's, worst +998 / -763 T.
JNext 1.1.104 (pilot runs/cobra/jn2): both builds reach play; pace 30 trials (quiet, busy, sound, in lockstep): +0.00 %
each, beeper writes as the original's; flicker clean (plain .nex control); 15-minute soak clean.
Re-verified 2026-12-02 with 1.4 added: 4 recordings IDENTICAL, unit PASS, ROM paths pass (sprite build replayed).

## Hardware checklist (the default build: played by the owner on a KS3 2026-11-26, good)
1. Boot the .nex: the loading screen waits for a key (PAUSE 0; a held Enter may skip it). Any key, credits; any key,
   menu; 5 swaps COLOUR / MONO; 1 starts.
2. COLOUR: Cobretti and enemies stay white and black crossing cyan brick, yellow blocks, white blocks.
3. Floating bus: the game must not hang at round start.
4. Speed and sound against the plain .nex: walk, fire; beeper notes as long as the original's.
5. Figures cut off cleanly at x 24 and x 239, and at y 143.
6. Weapons, bullets, pickups; death: explosion over frozen figures, a clean restart with no stray sprites.
7. Round end, ROUND screen, game over, high score, menu: no stray sprites. Pause (N). The speed key F8 mid-game.
Hardware risk review: DivMMC: hooks 0x386E-0x3CD2, not in 0x3D00-0x3DFF. IM 2 needs ROM byte 0x0000 = 0xF3, Sinclair's (alt
image; Code map). The limiter needs NR 0x1E/0x1F (core 3.0+); without them it gives up after 65,536 polls.

## Hardware checklist for 1.5 (5 Enhanced colours, 6 Painted scenery: the new loader, or the test build)
1. Each of the four choices starts on a 1 MB Next; without the .nxb, or an older loader, 6 shows the game's scenery.
2. Painted scenery: the three stages scroll with the game, the ground with it, no seams or stale columns; City's stars
   show through; Factory's ribs turn; a round on a new stage type pauses briefly before it starts, a round on the same
   stage does not.
3. Round start, ROUND, text screens, game over, high score: Layer 2 and the tilemap off, nothing painted left behind.
4. Enhanced colours: the panel (jade cobra, 0-4 gloves, live SKORE, four weapon cards, duck dissolving); figures in
   their colours in every pose, top-clipped ones whole and fast, bullets; alone, over the game's own scenery.
5. All three cheats with both options on; the speed and sound against the default build.

## Open
- The default build played on a KS3 2026-11-26 (owner, System/Next 26.11a); 1.4 and 1.5's options never on a Next.
- 1.5's replay check proves each option leaves the game as the base runs it, the pack's paths by unit tests; the panel
  and painted poses on screen only by their build and OverSpec, not a display model at every event.
- The toolkit's outputs carry no loading screen: the tape's picture is not a reference file, and it differs from the
  snapshot's screen in 3 attribute bytes (Inputs). The published builds add it.
- The unpainted extracts the painting started from came from a disassembly's symbols outside the toolkit; a repaint
  starts from the painted files in specnext.
- A human's answers to "Defaults taken". The owner's painting: sheets and recolour are ready.
- The flicker check reads a .z80 control's screen from bank 5's VRAM file, where a 48K JNext run does not keep it.

## Lessons
- [kb lesson.hlib-pace-library-changes: hlib_pace.asm's header already says only hlib_line keeps DE] The current library's hlib_pace_open / hlib_debt_open lose DE (V1's kept it): an
  engine moving off HLIB_PACE_V1 saves DE around them.
- [kb lesson.whole-alt-rom-image: this game's start] observed: the whole alt ROM image made the key-wait stub unnecessary: Sinclair's ROM runs the snapshot's own BASIC return, and the ROM path check proves it on the recordings.
- [kb lesson.pace-lockstep-fixture: this game's RNG] observed: the RNG runs in the wait-for-interrupt sound loop, so any timing change gives other enemies; pace trials ran on a fixture (that call and the lives decrement removed, in the original and the build alike), in lockstep for every update.
- [kb lesson.frame-locked-pace-hides-cost: this game's sound] [kb lesson.sound-comparison] demonstrated: frame-locked pace hid a slower figure phase: updates equal, but the beeper plays only while waiting for the interrupt, so port FE writes fell 8 % in busy scenes. Limiter and prepared patterns restored them (510.4 / 509.6 a second).
- [deferred Open: reconsider when the flicker check's .z80 reader is fixed upstream] [kb lesson.flicker-check-z80-control] observed: with a .z80 control the original's attribute transients read 0 (its screen is not in that run's bank 5 VRAM file); the original flashes the same cells (JNext mem[] log, work2/attrwatch.py). The plain .nex is the control.
- [kb lesson.archive-poke-translation: the archive's trainer] observed: the TOSEC .pok's Infinite Lives also pokes 34925, which is not lives but a graphics pointer (read by the plotter's frame lookup at 39837); the single-poke trainer is used (2026-12-20: proven on two replays, Code map).
- [kb lesson.report-md5-before-automap: every engine's report] observed 2026-12-02: auto's report gives each .nex's MD5 before
  finish_outputs turns DivMMC automap off (82b05daf reported, d5096a93 on disk); an output made from another inside auto
  may start from the unfinished file and equals the finished one's (f3c447f2 both ways).
- [local: this game's published picture] observed 2026-12-02: the published NEX files are the toolkit's plus a picture
  3 attribute bytes off the snapshot's (Inputs); the proof strips it (header byte 10, 6,912 bytes).
- [local: these four sources] observed 2026-12-02: the 1.4 sources were first assembled with sjasmplus 1.23.1 outside
  the toolkit; the pinned 1.24.0 gives the same bytes for all four outputs (display, bridge, clipped, plane).
- [none: no new finding; the one-site IFF fix followed the card]
- [local: cobra_enhanced.OptMachine] observed 2026-12-16: the stage unpacker maps one page in two slots in turn (slot 6,
  then 5); a paging model copying a page out on a slot change must take the live window, or the second slot is stale.
- [local: nxc toggles] observed 2026-12-16: two toggles over one base must not change the same byte, so the base
  lists every option's banks and each option has its own code page, bridge half and sites; the Enhanced build's
  alternate ROM upload (bank 12) is part of what its boot check must expect.
- [local: the start page] failed: 0x5B00-0x5BFF was left as the loader leaves it and the printed NEXLOAD warning went
  unread; three other dumps use that page.

## Friction
- reuse: [local: the floating-bus Machine of the pilot's recorder is repeated in work2/cheats.py, outside the repo] 2026-12-02: the Enhanced build is the 1.4 side script ported whole, its packaging left to nxcout.
- retries: [kb lesson.pace-lockstep-fixture: the first pace runs left the RNG in, and diverged at update 3; the fixture fixed it] 2026-12-02: none, the first toolkit build gave f3c447f2.
- environment: [local: NEXCLASH_NEXT_ROM (enNextZX.rom) and NEXCLASH_JNEXT_CARD point into other pilot runs, read only]
  2026-12-02: [kb lesson.stamp-reads-rom-paths-cache: the re-stamp after merging main] the second stamping run read the
  first's replay cache, failed its input audit; NEXCLASH_ROM_PATHS_CACHE=off stamped it.
- hand-rolled: [local: the time model in NextState repeats hooklib.NextModel's clock arithmetic for this verifier's events]
- scratch: [none: scratch scripts stay in the pilot run folder, none added to the repo]

## Technique use
- patch.whole-altrom-image: helped: also removed the start stub.
- patch.restore-speed: helped: the every-site matrix caught the forced exit at clocks 1-3.
- patch.pace-limiter: helped: equal pace, equal beeper writes; the debt took the outside hooks.
- optimise.pattern-cache: helped: build-time patterns cut an upload to one OTIR a band.
- detect.gameplay-screen-readers: helped: `scan --writers` over the ULA gave the proof (2026-11-02).
- detect.tracked-unit: helped: named the question; the disassembly answered it (2026-11-02).
- optimise.pattern-cache: used (Enhanced, 2026-12-02): the painted store and the top-clipped lookup follow cobra.store_layout.
- patch.iff-safe-read: helped: HLIB_IFF_DI in hud_safe, the bridge stays inside its 0xAE36-0xAE60 slot.

## Lesson use
- [none: no shared lesson read for this one-site fix; the card was enough]

## Stage log
- 2026-11-02 stages 0-3 (pilot, unattended); start-up fix after JNext; colour route.
- 2026-11-05 import (pilot runs/cobra/nexclash2 on refactor-final dab40cb): new defaults, start without the stub, speed
  latch, limiter, prepared patterns, every-site matrix, 12 negatives, pace / flicker / soak in JNext, .nxc v1.0.
- 2026-11-07: off HLIB_PACE_V1 to lib/hlib_pace.asm (dbt_open keeps DE); sprites 82b05daf, replay IDENTICAL, pace +0.00 %.
- 2026-12-02 maintenance: Enhanced colours (1.4) from jattree/nxc's side script: cobra_enhanced.py + four .asm, the
  painted set to specnext, byte-for-byte proof against published 1.4.
- 2026-12-10: hud_safe reads the interrupt state twice (HLIB_IFF_DI, patch.iff-safe-read); the display code's clock exit marked as the caller's speed. Enhanced MD5 changed, replay re-run.
- 2026-12-16: 1.5: the stages to the .nxb (asm/cobra_nxb.asm, asm/cobra_scenery_display.asm), verify_options and
  unit_options.
- 2026-12-16 stage 4 (1.5: Enhanced colours and Painted scenery split; stages read from cobra.nxb): survey skipped: maintenance of a converted game; no new intake.
- 2026-12-20 maintenance: Code map from the snapshot's bytes and traced replays; no build change; 2 Open items closed.
- 2026-12-26: 1.1 of the three other dumps: the start page is put back after loading; their builds change, this one's do not.
