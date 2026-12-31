# barbarian_the_ultimate_warrior (48K, two-fighter sword-fighting game with back-buffer scenery)

Techniques: `patch.scratch-redirect`, `patch.pace-limiter`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.tail-restore`, `detect.gameplay-screen-readers`

## Next session
Stage: 3, version 1.0 built with four lines (clash fix at the original's pace, Enhanced colours, Painted scenery, Atari ST music) and five cheats; the first patch of this game. Edition: the "1 Player" tape. Results and checks: "Version 1.0" below.
Start with: the owner's play of the package on a real Next (the hardware checklist), then what he reports.
Open: the "2 Players" tape (another program: demo, one player, two players, no sorcerer; same source, other addresses: a second sites table and profile); never played on hardware.

## Version 1.0 (2026-12-30)
**The tape.** Two tapes were sold together, with a program each. This engine is for "1 Player" (the start state is its loader's jump, 0x89A8: `python -m nexclash.tapestart TAPE -o START.z80 --at 0x89A8`). The dumps that hold it: Palace's "Tape 2 of 2", Kixx's "Tape 2 of 2", a .tap named "2 Players [a]" although it holds the other one, and Erbe's side A twice (557 other bytes, all in the BASIC loader's leftovers at 0x5B00 to 0x649F, which the game never reads).

**The lines**, all off at the start; ENTER alone gives the original.
| Line | Files | What |
|---|---|---|
| Colour clash fix | `asm/..._hooks.asm` | the two scratch planes as before; new: the pace. Until now the fights ran about 20 % too fast: the copier's 48,700 T were done at 28 MHz and nobody waited. `asm/lib/hlib_pace.asm` now gives every hook the original's time |
| Enhanced colours | `asm/..._figures.asm`, `nexclash/barbarian_painted.py` | the paintings of all figures as sprites over the game's own scenery. The plotter is the game's own again and draws into its buffer as ever; the copier shows the clean scenery instead of the buffer |
| Painted scenery | `asm/..._painted.asm`, `asm/..._pack.asm` | opening picture, menu pages, throne room, arena, score line, life marks and serpents on Layer 2, from the .nxb (docs/formats/NXB.md). Goes with Enhanced colours, which it switches on |
| Atari ST music | `asm/..._music.asm`, `nexclash/barbarian_music.py`, `asm/lib/ymplay.asm` | two tunes on the second AY |

The paintings and the tunes are not in the repository: `$NEXCLASH_PAINTINGS`, `$NEXCLASH_MUSIC`; without them the engine builds the clash fix alone.

**Pages in use**: 20 and 21 the start-up's, then the streams of the music; 22, 23 the player and its tunes; 24 at slot 1 for the whole game; 25 at slot 0 while a hook of the figures runs; 26 the pack's reader; 27 the painting's hooks; 28 to 35 the figures, packed; 36 to 43 the reader's buffer, free behind the start; 44, 45 letters, marks, serpents; 46, 47 the copy of the ROM, at slot 0 for the whole game; 48 to 63 the figures' tiles; 64 to 69 Layer 2; 70 to 93 four places; 94, 95 the G+H menu. Nothing above 95, so a Next with 1 MB is enough.

**Who covers whom**: the order the game draws in (0x9A36: whoever strikes last lies on top, then the third actor, then the flying piece, then the splash). The sprites go into the list in that order.

**Sprites and picture change** in the copier's hook, at the top of the frame: the list, the patterns (two sets a figure, one on show), then the scenery's lines. In a change of the scenery the figures' window begins below the line that has just changed.

**The way of the pack**: the start-up reads all six entries once, checks each and unpacks it and closes the file; nothing is read in play. Until the painted opening is up (62 frames) the game's own stays on show, with the border black from the first moment (the tape's is white; the game's first instructions make it black): looked at frame by frame, no empty picture. One damaged entry, and there is no painting at all: the game goes on as with Enhanced colours.

**R** is read once, 0x8BD9, as a random number: the hooks do not keep it, it stays random.

**The ROM read as data.** The game reads: 0x0000 at 0x84F3/0x84F5/0x84F7 (a wait in the beeper's tune) and 0x8A82 (before the first splash; nothing comes of either), and through 0x9528, called at 0x8BCB, 0x051A 0x051E 0x0522 0x0528 0x052A 0x0608 0x060D 0x0804 0x0806 0x080B 0x1414 0x1416 to 0x141A: the computer's fighter chooses its answer from a table that has words for the pictures 0 to 89 only; for a body dragged out (90 to 109) it runs over the end and the addresses come out of the ROM's range. Possible at all: 0x0100-0x0114, 0x0516-0x052A, 0x0601-0x061A, 0x0804-0x0818, 0x0D0D-0x0D21, 0x120C-0x1226, 0x1412-0x1428. The Next's own ROM has others there (0x060D: 0x5C for 0x01), so every build, the plain one too, has Sinclair's at slot 0, page 46. The G+H menu's way in (0x0EAC to 0x0F01) is not among them. The check compares each such byte as it is read; planted fault: the Next's own ROM. The toolkit's own ROM check looks at the start-up tail's jump, before the page is in place, and names 0x0608, 0x060D, 0x0804, 0x0806 and 0x080B: `rom_paths_known` in the record says why.

**The ST's tunes.** Tune 1 (3:35, goes round) in every fight, not begun again between them; tune 3 (0:48) on the menu's pages and at the end. The Spectrum has one beeper tune, on the first menu page and at the end picture, which is silent with the line on; its effects stay, on the MIC bit, a quarter as loud as on the EAR bit. A third, very short tune (the file's second) is not used. Tune 3 ends on the ST; that it begins again is our choice, because the Spectrum's does. The game has its interrupts off nearly all the time, so the steps are counted by a CTC timer, 100 a second, and the player is called from the waits: the pace's, the HALT, the delay, the keys, the effects.

**Pace**: `HLIB_V_PACE`; each hook owes the original's own time, the copier's hook waits it out. The player's time is a debt like any other. A turn of the main loop ends in a HALT: a picture a few hundred T late comes a whole frame late, one a few hundred T early costs nothing. So the wait before the copier is shortened by what comes after it, `YPART` with the painted scenery and `ZPART` with the tunes. Before that 18 of 317 turns came a frame late with every line on (worst second 0.914 of the original's). Now, over 3,000 frames of the demo (652 turns, the package's own builds beside the original with R held): fix, fix and music, figures, painted: none late, worst second 0.999 to 1.000; every line on: one late, worst second 0.969; the whole run 1.001 to 1.004.

**Cheats**, found in the code; each tried beside the original (`Infinite energy`: 2,600 frames under blows at 12, without it 0; `No beheading`: forced blows to the neck, a head lost without it, energy with it).
| Cheat | Bytes |
|---|---|
| Infinite energy (the player's; the sorcerer's fire too) | 8D5E 32>3A, 8F6B 3C>41, 9319 3C>41, 9B35 3E19>1880; in play 9940 00>C8 besides, because the menu's "1" has written it |
| No beheading (both) | B4F1 08>0D, B4F2 40>42, B4F4 08>0D, B4F5 40>42: a blow to the neck counts as one to the body |
| Start at level 6 | 89B4 FF>05: an even level, or the last fight would be in the throne room, whose windows it has not |
| Harder: best opponents | 8BDE 3AFCB9>3E0700: every opponent answers as the eighth |
| Harder: hits cost double (both) | 9945 0F>0E |

**The check** (`nexclash/barbarian_check.py`, `_music_check.py`, `_scenes.py`; `auto` runs all of it): the original plays the recording; at every place of a hook its own code and the build's run from the same state. Compared: memory, every register (or shown to be written before it is read), the slots, the speed found and given back, the time; behind every change of the picture all 49,152 dots of the Next's picture against one laid from the paintings by the original's own steps, which knows none of the build's numbers; every step of the tunes on the second AY and when it comes. Then scenes no recording has, with some of the game's variables set: every menu page, pause, way out; every move of both fighters at every place; heads off and bodies dragged away; the last fight lost and won, the princess, the end; the pack missing, of the wrong length, with one byte wrong in its head, its index, each picture; the hooks entered at 7, 14 and 28 MHz: the same results, the speed given back, no hook longer than the original at 3.5 MHz (they work at 28 MHz at the most, so at 28 MHz the game gains less than the original would). 41 planted faults, each found. The flat shadow on the floor (lines 171 to 175) is left out of the paintings on purpose and counted apart; elsewhere at most 60 dots of the original's figure may lie beside its painting (most measured: 22).

**Results (2026-12-30)**, all six builds from the tape's start state: the whole recording (28,340 frames) with the fix, the figures, the painted scenery, and that with the music: 0 faults; five scenes with each of the six: 0 faults; the starts and the other speeds as above: 0 faults. Worst second over the recording: fix 0.5 % slower than the original, painted 0.5 %, painted with music 1.1 %. The finished files' MD5s from the tape's start state: `_sprites` 91fee2fa, `_enhanced` dae9a344, `_painted` fbd745c9, `_music` 8b07d31d, picture pack 79c73fbf (70,347 bytes); from the reference snapshot (the record): plain 21e032e0, `_sprites` d827ea75.

**In OverSpec, from the Next's Browser** (the finished patch): 14 combinations of the lines in more than one order; every line off is the original; all five dumps; three loaders (before 26.12.30 the fix line starts on, for every patch); no pack; 1 MB; all eight fights, the sorcerer, the princess, the end; G+H; the start and a change of the scenery frame by frame. The speed set to 28, 14, 7 and 3.5 MHz in a fight: it stays, and every fiftieth of a second the second AY has the fight tune's own step, at most two steps late. Loudness on the separate tracks in a fight: the tune 795 while an effect sounds, the effect 402 (RMS), which it does in 1.5 % of the time.

## Snapshot and start (0b)
48K snapshot, PC 0x84BB in RAM (game, not a loader). IM 2, DI, I 0xBF, vector 0xBFFF -> 0xF0F0 -> handler 0x95D9. SP 0xFFFA, border 0. Plain game.nex: FAILED, SP in the paged top 16K, no automatic place for the tail; needs --tail ADDR (or the tail-restore card). The printer buffer 0x5B00-0x5BFF is read by the game (253 bytes), so it is not free.

## Suitability and coverage (stage 0)
Moving figures: yes. Basis: pixels redrawn in 99% of the 100 s analysed, and the preview shows two large fighters (player and opponent) on multicoloured arena scenery; recording is human-played (not machine-made). GATE: CHECK, 4 unreached CALL sites: 0x8C69, 0x8C81, 0x8CBE call 0x8CA1 (a text/score character printer: note only) and 0x8A3D calls 0x98CF (draws 0 pixel bytes in the survey, not a figure plotter as far as seen; to verify in stage 2). No desync WARNING. Exit met: yes (only non-figure sites unreached, no desync).

## Observations (basis; scope: this recording)
- observed: back-buffer model. Copier 0x9581 (called from main loop 0x8A03 after EI/HALT) copies the buffer at about 0x5E82 to the screen with SP-table LDI blocks, 49% of pixel bytes, 1113 calls, about 39.7k T each.
- observed: pixels are composed into the buffer (0x5C00-0x7FFF writers: 0x9076/0x907C x58006 masked AND/OR byte writer; 0x9616-0x9624 and 0x9624-0x964C block writers; 0x903D, 0x90D9 and 0x915E) and the 0x8CA1 character printer (0x8CB3) writes the HUD directly to the screen top rows.
- observed: 0x979C copies 28-byte rows (attribute or row data) at x16-239; attribute area 0x5800-0x5AFF written by 0x96EC, 0x966F, 0x977D, 0x8A85 and others, so attributes are painted by game code per row.
- observed: pace: main loop does EI; HALT before the copier (frame-wait); ISR counts to 9 at 0xB9A8 (music/timer); 1261 interrupts in 5001 frames.
- inferred: the masked byte writer at 0x9074-0x907C is the edge-clipping tail of the figure plotter; figures and scenery share the buffer, so figure pixels are overwritten into scenery bytes.
- unknown: callers and entry of the figure plotters, whether gameplay reads figure pixels (collision), R reads, hook page slot free, whether figures paint their own attributes.

## Patch plan (STANDARD 4-5)
- Chosen: patch.scratch-redirect (render.target.back_buffer true; plot.call_target_redirectable, mem.hook_page_slot_free to probe in stage 2).
- Chosen: patch.pixel-ownership (the plotters share bytes with scenery; other_writers_change_figure_bits to probe in stage 2).
- Chosen: patch.ink-rectangle-sprites (attributes painted per cell: render.paints_figure_attributes to probe in stage 2).
- Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (the 0x9074 writer is mask AND/OR, not XOR; XOR predicate still unknown, untested further).
- Rejected: patch.attribute-shadow (deferred; attributes not tracked, tested only by survey, untested).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing is frame-locked (HALT in the main loop); the copier costs about 39.7k T per frame, so added work must fit around it. Measured: copier, ISR, writers. Not measured: figure plotter cost, caller structure, collision reads. Stage 2 must probe first: figure plotter entries and callers, hook slot, R reads. Difficulty 3: unknown engine with one composer/copier and several masked plotters, pacing unmeasured.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: the two fighters (player and opponent), plus any extra characters, weapons and the severed head or items the preview shows at frames 625-5000.
2. Scenery, HUD, score and text stay on the ULA: arena walls and floor, title banner, the score and energy panel at the top, health and lives icons.
3. Depth: the game's own rule: fighters in front of the arena, no exception known.
4. Colours: the figure's own; the figures have no colour of their own (they take the cell ink): ask one colour, one per fighter, or a sheet.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: none known; unknown until a pause or messages are recorded.
Always ask: do you want death and blood effects or flying parts converted; solid or see-through figures; outlines; the stone-wall and background arena variants.
Also: recording gaps: only some arenas reached (preview shows several), no weapon variants, no sorcerer scene, no bonus screens; keyboard controls unknown.
Attach: preview.png, game.nex (plain, hardware test; the plain build failed, so a tailed build is needed first).

## Lessons
- [local: stage-1 design drafted from this game only] Fighter figures are masked-composited into the same back buffer as scenery, so the question hinges on pixel ownership.
- [local: one plotter, three callers, buffer restored from a clean scenery page each frame] two plot runs onto 0x00 and 0xFF planes give ink and opacity without any per-pixel owner tracking.
- [none: no finding beyond the survey tables for the 0x8CA1 text printer being reached from three unseen sites]
- [local: two sites of this engine; the rule is lesson.displaced-loop-entries, read too late] demonstrated (1.0): two JPs of three bytes at the start of a routine lay over the target of the routine's own loop (PUSH HL / PUSH BC, and the loop goes back to the third byte). Every picture looked right; only the comparison of registers and memory found it. The CALL is patched instead, and `barbarian_scenes.ways()` looks through code and tables for every way into a patched place, in every build.
- [local: this engine's first build gave the copier's time away] demonstrated (1.0): a fix that runs the game's own copier at 28 MHz and does not wait makes the game a fifth too fast. A comparison of memory and dots alone passes; the time of every hook has to be compared too, by the second of play.
- [local: the ROM as data, only in some moments of this game] demonstrated (1.0): a table read past its end (the picture of a body dragged out) takes its address from the ROM, so the opponent's answer hangs on Sinclair's bytes. Found by listing every data read below 0x4000 over the whole recording, with the reading instruction.
- [local: a check that runs the game's own code between hooks] demonstrated (1.0): a site left out of the build was not seen, because where there is no hook the original's writes count as the build's own. The check now says which places a line has to have, and where a figure's dots have to be.
- [local: a loop that ends in HALT] demonstrated (1.0): waits that are right to a few hundred T on average still lose a whole frame whenever the sum is late. The comparison hook by hook passes; count the turns of the main loop that take a frame more than the original's, over a run of the finished package.
- [local: the check's own bookkeeping stood in the hook's event] demonstrated (1.0): the plotter left without its hook was not found, because the original's ink was only noted where the build had a hook. What a check compares with has to come from the original alone, hook or no hook; the planted fault "a site left out" shows it.
- [local: what only forced scenes showed] demonstrated (1.0): four pictures of a body dragged to the right had no painting, and the tune stood still for a second under the rising sound at the sorcerer's end. 28,340 frames of recording have neither.

## Friction
- reuse: [local: the three painted games before this one were the models] the pack's reader, the pace and the player of tunes came from `asm/lib`; what a painting's export, a check by the original's own steps and a package need was taken over from their files by hand
- retries: [local: at the first whole recording; two runs of about 40 minutes] four pictures without a painting and the tune's standstill, both seen only in forced scenes; the scenes run first now
- environment: [none: nothing had to be worked round]
- hand-rolled: [local: this game's variables and keys] the forced scenes (`nexclash/barbarian_scenes.py`): its keys wait for places in the program, not for frames
- scratch: [none: what proves the result is in the engine's own check; the rest dropped]

## Technique use
- patch.scratch-redirect: used (the clash fix)
- patch.pace-limiter: used, and missing in the first build: the fights ran a fifth too fast
- patch.whole-altrom-image: used in another way: the copy of the ROM is a RAM page of the build at slot 0, because hooks and the menu's way in lie beside it
- patch.pixel-ownership: no help: the figures of the painted build are drawn from the game's own list, no owner is asked for
- patch.ink-rectangle-sprites: no help: the figures are paintings, not the ink of the game's

## Lesson use
- lesson.displaced-loop-entries: corrected: nothing to correct in it; it says exactly what happened at two sites, and was read only after the check had found it
- lesson.identical-picture-does-not-prove-speed: helped

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 18 tool calls.
- 2026-12-12 stage 2 (analysis from whole-recording survey, sites table, design; build not started (context budget)): usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 2 (build, record, full verify stamped): about 3 h, about 150 tool calls, 4 retries (verifier-mistake).

## Stage 2 analysis (whole-recording survey, 28,340 frames, plus targeted disassembly)
- observed: frame loop 0x8A00: EI/HALT, copier 0x9581 (shows the PREVIOUS frame's buffer), logic, then at 0x89F1: restore 0x9608 (clean scenery -> buffer 0x5E02, 94 rows x 28 bytes, rows 32 apart), 0x9A36 (draws fighters through 0x91F5 for the records at 0xB559 and 0xB562, then the third actor at 0xB56B), 0x93E2 (object table at 0xB70F), 0x98CF and 0x9C6B (HUD and effects), back to the HALT.
- observed: ONE piece plotter, entry 0x8FB5 (DE = graphics bytes, HL = buffer address). Callers: CALL at 0x91E2 (every piece of an actor: 4 block rows x 3 pieces from 0x91D0), JP at 0x946B (object piece through 0x944C, also reached from 0x93EE/0x93F1 and 0x9512) and JP at 0x9480 (the floor/shadow piece at H=0x65 from 0x946E). The plotter has several RET exits (0x8FDB, 0x9012, 0x90E8, 0x910C, 0x9116, 0x9126, 0x9136); it uses the three scratch bytes 0xB995-0xB997 (written before read inside it).
- observed: pixel model: raw bytes with bit 7 clear replace the buffer byte (opaque paper); bytes 0xFF are transparent; bytes with leading 1-bits are edge-masked (AND mask / OR data); the 0x90AE variant reads the buffer's 3 bytes first. So a plot onto an all-0x00 plane gives the figure's ink, onto an all-0xFF plane gives ink plus the transparent bits: opaque = ink OR NOT transparent.
- observed: figures never write attributes: attribute writers are scenery rows (0x96E1/0x9701 clears, 0x9665/0x967D fade steps used at room changes, 0x8A7F one cell). So the clash is the figure's ink taking the scenery cell colours; removal = sprites for the ink, ULA shows scenery only.
- observed: no gameplay read of buffer pixels: buffer readers are the plotter (masked edges), the copier 0x9581 and 0x979E; hit tests (0x99A1) work on animation-frame tables, not pixels. Not proved for every code path: the verify checks buffer readers on the recording.
- observed: ROM: the game executes the ROM keyboard scan (0x028E-0x02B2) and reads 0x0000 and 0x0608; 0x2000-0x3FFF (slot 1) is never touched, so a Next page there is free for scratch planes. Free hook RAM below 0xC000 is only small spans (0x87A4-0x89BA, 0x856E-0x876F, 0x8D4F-0x8E7F): not enough for planes.
- observed: the ISR (0x95D9 via 0xF0F0, IM 2) never touches slots 0-3; the game DI around its work, the HALT is the frame wait.

## Stage 2 design (decided, not built)
- patch.scratch-redirect with two planes: the plotter hook at 0x8FB5 (JP, 4 bytes displaced: LD A,(DE) / INC E / BIT 7,A, replayed by the hook, then JP 0x8FB9) pops the caller's return address, maps scratch page P at slot 1 (0x2000-0x3FFF), runs the original plot twice on shifted addresses (H - 0x3C: plane 0 pre-filled 0x00, plane 1 pre-filled 0xFF; the two planes are 0xC00 apart so both fit 8K), restores H and returns through a trampoline to the caller. The live buffer therefore holds scenery only and the ULA shows scenery with no figure pixels (clash gone); figure paper (opaque non-ink pixels) is cleared on the ULA at commit by AND with plane 1 AND NOT plane 0.
- Commit at the copier entry 0x9581 (after the buffer is final, before the copy): tile plane 0 into 16 x 16 sprites (4-bit, one colour per figure type), clear the planes, hide unused sprites; the displaced first instruction of the copier is replayed. Interrupts stay as the game has them (DI in the loop); speed 28 MHz inside hooks, caller's speed restored.
- Colour per figure type (owner default 4; listed in the PR): to be chosen from the arena palette once the build runs; one sprite colour per actor record (player, opponent, third actor, objects).
- Menus/pause: sprites off while the game is in them; the recording shows none (not covered).
- Verify plan: at every plotter call compare registers (H mapped back) and memory (buffer excluded, 0xB995-0xB997 excluded as dead temp, scratch planes compared with a pure-Python model of the three plot modes); the sprite layer at each commit against the model of the original frame (original buffer minus ink = ULA; sprites = ink); negative controls: no map-back of H, no plane 1 clear, sprite colour wrong.

## Not covered
With the plain clash fix a tile has one colour, and the opponent's head and weapon are drawn as an object: the upper half is white, the legs magenta. As in the first build; Enhanced colours is the answer to it.
The "2 Players" tape. On a real Next: everything (see the checklist). The pictures 39 and 42 and the move 0x15 for the opponent, which no code of the game asks for.

## Hardware checklist (1.0, not yet played)
1. From the Browser, ENTER alone: the original, clash and all, at its pace.
2. Colour clash fix: fighters without clash; speed as with the line off (a stopwatch over one demo fight).
3. Enhanced colours, then Painted scenery besides (it switches Enhanced colours on): opening picture, menu, a page of keys, throne room, arena, life marks on both sides, the splash of a blow, a head off and the goblin.
4. Atari ST music with each of them: menu tune, fight tune; blows to be heard under it; pause, and G+H, silent; then it goes on where it was.
5. All lines and Infinite energy on; the last fight, the princess, the end picture.
6. A change of the scenery: no flash, no empty picture.
7. F8 in a fight (another speed): the game goes on, the speed stays the one chosen.
8. Without the .nxb: Painted scenery cannot be chosen.

## Stage 2 build (2026-12-12)
- built: asm/barbarian_the_ultimate_warrior_hooks.asm + nexclash/barbarian_the_ultimate_warrior.py, record docs/records/barbarian_the_ultimate_warrior.json. Design as decided, with one refinement: the scratch planes live in a permanent slot-1 page (as Jack the Nipper's), not a page mapped in the hook, so the hook CALLs the game's own plotter body twice (H - 0x3E for plane 0, H - 0x32 for plane 1) with the full register frame restored between runs, and no trampoline is needed. Start-up tail at the printer buffer, bytes put back from the page.
- built: owner map (84 tiles): the plot hook writes the figure type (from the return address 0x91E5 and the record IY: player, opponent, third actor, else objects) into the tiles the piece reaches; the copier hook gives each sprite the palette bank of its tile's owner. Colours (RGB332, one a figure type): player bright yellow 0xFC, opponent magenta 0xE3, third actor bright cyan 0x1F, objects white 0xFF. Chosen from the arena palette to stay apart from it; not yet checked on the real hardware.
- decision: R. The game reads R once (0x8BD9, AND 0x1F, a random source). The hooks do not preserve R: the plotter's M1 count depends on the data and the value is only a random number. The verify compares registers without R (hooklib.CMP) and replays with the recorded values; natural gameplay is the evidence, as for the other games with a random-only R.
- decision: registers at the plotter's return. A, F and one more register can differ from the original (they depend on the memory the plotter reads last). The verify runs the original on from the return point in lockstep with and without the differing registers and requires every register and memory to agree again with the same path (proved dead at the caller), on a sample of every call site.
- observed: copier row table words for buffer rows 84-92 are not real screen rows in the snapshot (the table holds other data there); the figures in the recording never reach below row 83, the unit cases keep to rows 4-83.
- measured (verify): hook time per frame about 103k T at 28 MHz (about 12.9k T at 3.5 MHz) a frame over the whole recording, worst frame about 469k T at 28 MHz (about 59k T at 3.5 MHz) against a 69,888 T frame; the frame is HALT-locked so the loss is the slack of the frame.
- known: effects and the HUD drawn after the figures (0x98CF, 0x9C6B) land on the ULA under the sprites (depth differs from the original where they overlap a figure); the sprite patterns are not double-buffered.

## Dependency investigation
No gameplay reads figure pixels: the buffer's readers are the plotter's edge/AND modes, the copier and one row copier. R is read once as a random number. Recording: 28,340 frames, one human-played fight sequence.

## Pacing measurement
Frame-locked (EI/HALT before the copier); the verify measures the hooks' extra time per frame (whole recording: about 103k T at 28 MHz mean a frame, worst frame about 469k T).

## Verify result
Full recording, 28,340 frames: 67,377 plots (14,335 checked in full), 6,568 copier calls, 5,998,399 sprite pixels compared, IDENTICAL; 24 copier and 96 plot unit cases; 15 of 15 negative controls caught; the ULA plus the ink equals the original buffer in all 16.4 M compared bytes.
