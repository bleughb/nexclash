# Turrican II - The Final Fight (Rainbow Arts, 1991, 48-128K)

## Next session
Stage: 4 (release rounds: 1.4)   State: NXC 1.4 test (Atari ST music on the menu, off by default) in the owner's folder; fix off with no tape (1.3, "Tape start", not on hardware); 1.2 played on the KS3 (good)
Inputs: NEXCLASH_REFERENCE/turrican_2/ (TZX, painted sheet + layout, start, 13 RZX, Turrican_2.sndh, turrican_2_st_trace.bin)    Branch: turrican2-st-music    Commit: 33820f2a + uncommitted (round 9)
Checks: "Round 9", "Tape start"
Pending user answers: none (the owner's listen to 1.4)
Start with: the owner's report on 1.4 (ST music)
Read: "Round 9", "Tape start"; asm/turrican_2_hooks.asm (mu_* blocks); nexclash/turrican_2_music.py; turrican_2.music_pokes
Open: "## Open" below

Evidence and probes: `NextTang-evidence/2026-11-02-nexclash/pilot/runs/turrican_2/to-test/` (tmp/r3 to tmp/r9). Owner's folders: `/home/jon/nxc-test/Turrican II <version> test/`.

## New features
- New feature: No tape loading, every level plays from memory
- New feature: Steady speed (option)
- New feature: Atari ST music, in every level too (option)

## Inputs

| Input | MD5 | Finding |
|---|---|---|
| Turrican II - The Final Fight (1991)(Rainbow Arts)[48-128K].tzx | fa0fc0af32703563f3038e9698d89bae | The patch target and the recordings' tape. A 50-byte loader, then 12 headerless blocks: flag 1 the main block (title, ending, name entry), flags 2 to 12 the levels 1.1 to 5.2. The ending reloads flag 1. |
| ...[48-128K].tap | c81f780a9db658084b40ea774199bf6e | A re-mastered tape. Not the target. |
| ...(48-128k).pok | 15161c77a16bc40c348002ff15441392 | 11 POKEs, one per level, all value 0 ("Cheats"). |
| recordings/Intro, 1.1 to 5.2, Ending (.rzx) | the record | 13 recordings, 186,538 frames, 128K, no desync. |
| turrican_2_start.z80 | 52d99942c924d1c88a61dd08037bee6e | The build's start: tap2sna's 128K `LOAD ""` of the TZX to the main block's unpacker (PC 0x5DC0; `make_start`). |

Neither tape holds a SCREEN$ block (no loading picture for build_screen).

## Tape and packaging

Every block loads with ROM LD-BYTES to 0x5DC0 through a stub at 0x4001 (the flag at 0x4000) and copies its unpacker to 0x4000, which unpacks it, restores the state bytes and jumps to its start. The main block's decoder stops on the ROM's first byte (0xF3) past 0xFFFF (`unpack` maps the ROM). The stub retries on NZ (after an over-long load: the checksum byte stored as data, NC with Z).

Every level block is a separate assembly (the locator finds its routines). Constant in all 11: the back buffer (bank 0: pixels 0xC000, attributes 0xD000), the state at 0x5DC0-0x5DDD; no level writes 7FFD.

A continue asks for the level's block again (REWIND TO START OF LEVEL), a game over for flag 1 (REWIND TO START OF TAPE). Packaging: blocks served by flag from NEX pages filled from the TZX, hooks installed at each unpacker's handover, no game code in the patch.

## Tape start
Owner, 2026-12-01: the fix off no longer reads the tape (docs/NXC_PATCHES.md, three layers): start and delivery are TAP1, fix on and off; no game code in a patch; ROM LD-BYTES ($0556-$05E2) never runs.
- Start (`tape_start`, `NAME_tape_start.z80`): `turrican_2_start.z80` plus bank 1 (never paged by the game): `f_tab` (each flag's page and length), `feed` ($C240, run at $0240) and `tape_init` ($C600, the PC), which arms the trainer choice and leaves through ROM tails to $5DC0 with the original registers (R less 85 fetches). Tape banks = the fix on's block pages.
- Chain (1.0's fix-off trainer chain, always on): at each handover plain_t writes the gate (`plain_t2`, $5B14) and points the stub's CALL $0556 at it. The feeder copies the block to IX and returns as an over-long LD-BYTES load (Lessons), via the ROM's own EI at $054F.
- Prompts (START TAPE, REWIND) are game code and stay with the fix off; nothing waits for a tape.
- `delivery_tests` (selftest `delivery_check`): the real tape against the start with no tape: main handover, each level, the ending's reload of flag 1, then 1.1 (14 handovers); registers and banks 0, 2-7 equal but for our bytes; trainer on too. Negatives (`negative_controls`): no gate waits for the tape; flag 3 a page on differs; flag 1 skipped at the ending changes 2,544 screen bytes.
- Artwork and text (only tape prompts may go): flags 2-12 (levels, start-screen text by level code) and flag 1 (title, ending text, name entry); no picture block. Every block is delivered whole. **Verdict: all kept, fix on and off.**
- JNext, plain .nex, no tape: 1.1 and 1.2 forced, handed over and in play; LD-BYTES never ran.
- The plain_* lockstep jobs are gone. Fix on byte-identical (sprites `c23c413f`, default `96724201`). `PATCH_VERSION` 1.4.

## Recordings and coverage

Each level recording starts after its block arrived and ends waiting in LD-BYTES for the next block. Intro: title to START TAPE; Ending: end text, name entry, title. Not recorded: a game over, CONTINUE YES NO, TIME OUT, a second game (the scripted route reaches them). Survey coverage gate passed in all 13.

## Engine (stage 1 observations, basis observed unless marked)
- Update loop (1.1 0x601F): `EI; HALT; DI`, a 360-loop delay, the copier; one interrupt an update (ROM IM 1, IY 0x5C3A).
- A tile pass redraws all 3,584 play-area bytes each update before any figure; an attribute pass rebuilds the attributes.
- Figures: masked plotters (`AND (HL); OR r; LD (HL),A`) for the player (24 x 32), the world 3 ship, 16 x 16 and 24-line
  figures and shots; opaque 16 x 16 objects. 16 x 16, 24 x 24 and large plotters write a colour byte per cell as ink.
- The buffer is read only by the plotters, the colour code's paper test and the copiers (after the HALT). Messages:
  the ROM font, a tail JP to the copier.

## Figure colours (the 2026-11-29 rule)
Census over the 11 level recordings (181,859 frames): attribute writes by a figure's own draw call are its colour.
Enemies, objects and bosses: 509,768 of 552,581 cells (92.3%) in their own colour; the player, world 3 ship and shots:
none. The player has no colour of its own: it takes the ink of the scenery cell under it. 9 inks in 70 captures. Hence Q1.

## Design (standing decisions applied; Q1 answered)
Every figure a sprite from every plotter's callers; scenery, HUD, score and messages on the ULA; the game's draw order; mask-cleared pixels opaque black, no outline; the figure's own colour per cell; sprites off for wipes; pace ORIGINAL, DivMMC automap off, the 128-sprite start. **Q1 answered 2026-11-29: option 2**: the player and the world 3 ship bright white with black detail, the player's shots and small round shots bright yellow, enemies, bosses and objects their own colours.

## Feasibility (stage 2 inputs)
- Pacing (1.1, `tools/probes/pacing_census.py`): one interrupt an update, median 329,063 T; slack before it median 38,290 T, p10 6,810.
- Renderer: the buffer is rebuilt every update: no pixel ownership; one present per update at the copier.
- Memory: banks 1, 3, 4, 6, 7 unused by the game but compared (1.4's ST music uses 1, 3, 4, 6); the hooks use page 21 and bank 42. DMA: zxnDMA for the attribute snapshot (CPU fallback); DDMA not needed.

Patch plan: patch.attribute-shadow, patch.display-atomic-switch, patch.pace-limiter, patch.preserve-r, patch.restore-speed, verify.frame-layer-capture. Rejected: patch.xor-overlay-keep-ula, patch.xor-shadow, patch.pixel-ownership, patch.ink-rectangle-sprites.

## Stage 2 and rounds 4 to 6: the clash fix to the release 1.0 (2026-11-29, BRIEF-2 to BRIEF-6)
Full text: run folder REPORT-rounds4-6.md. Alt ROM = 128-1.rom, LD-BYTES sent to `ld_bytes` (blocks by flag from NEX
banks 16-40); the handover to the `installer` (the flag's poke list). Hook page 21 in slot 1, mapped first by every
hook. The present builds patterns in the hidden half, runs the copier at 28 MHz and waits out the original's time
(`cop_time`; `lv_nohalt` in worlds 4-5). Every hook sets R as the original. Verifier: every frame, every present
against `RefModel`; hook code counts no time. The fix-off cheat: every unpack writes 0x507E-0xFFFF, so the routine
lives in bank 1 (`plain_bank1` in the fix-off start), armed by 24 TRN1 POKEs. Stamped 1.0: 180,710/180,710 frames
equal, 34,886,213 sprite pixels 0 wrong, route 9,800/9,800; fix-off trainer 57,200 frames in lockstep; JNext pace
-0.12% to +0.06%.

## Round 7: 1.1, no tape messages and Steady speed (2026-11-29, BRIEF-7)

Report: run folder REPORT-round7.md. `default` 96724201, `steady` 571f9199. No tape messages (`notape_sites`; the
STOP TAPE head keeps the flash timer it sets): `notape_check` 17 changes, the state after each 1.0's, then lockstep. Steady speed (`steady_changes`, st_* at 0x312A): 28 MHz,
no HALT in play, each present `STEADY_BEAT` lines after the last; `steady_check` 6,600 updates equal.

## Round 8: 1.2, Enhanced colours (2026-11-30, the owner's sheet)
Report: run folder REPORT-round8.md. `enhanced` dec66944, `enhanced_check` 197c9a8b (1.0's + Enhanced, verified on the
recordings). `enhanced_images`: 370 pictures from the sheet (`coloursheet.read`), 7 palette slices; the 25 direct
playfield graphics stay ULA. Runtime: the en_* block (507 bytes in colour index 0's unused tables) looks each figure up
in its level's hash index and maps its picture page in slot 7. Banks 41, 43-47 (1MB Next).

## Round 9: 1.4, Atari ST music (2026-11-30)
The ST map: turrican_2_music.TUNES. The Spectrum game has one AY tune (the front end's, 0x9ACE). The toggle plays the ST score (`turrican_2_music`: the SNDH's
psgplay trace, YM to the Next's AY at 1.75 MHz, 8 LZ streams a tune, 14 tunes, 71 KB; 20 drum samples) on AY 2, the
effects on AY 1 (muted in the main block). The game runs DI, so the tick is the CTC (50 Hz) polled by trampolines in the tile and scroll passes' row loops and after the limiter's
HALT, by the copier window's wait (`mu_wpoll`), Steady's wait (`mu_line`) and the main block's own tick (`mu_main`);
the player (page 12) runs at 28 MHz, puts R and the mappings back, adds its time to `v_x` (`MU_POLL16`). Drums: the Copper writes NR 0x2D 121 times a frame. Data in banks 1, 3,
4, 6 and the tape pages' tails (not compared); drum bytes = YM level x `DRUM_GAIN` (85), rest 0. Builds: `music`
def9bb37 (the default + music), `music_check` 1bfe0222 (1.0's + music). 11 recordings and the route in
lockstep with it on; every tick's AY 2 the converted frames; JNext pace -0.46% to +0.58%; music off = 1.3's bytes;
OverSpec: title 3.8, level 1.1 5.0 band dB against psgplay; 72% of level ticks reach AY 2 in their own frame.

## Cheats

Each archive POKE writes 0 over the `DEC A` (0x3D) of that level's digit-decrement routine (11/11 levels; for example 1.1 0xA4B7, 5.2 0x88AC). Its three callers count down the time (0x5DC5-0x5DC7), the lives (0x5DC1-0x5DC2) and the specials (0x5DC3-0x5DC4, reset to 03 at each death). Checked from frame 5,000 of each level, 1,500 frames with P held: with it the time and lives held in 11/11 (without: the time fell in 11), extra lives still counted and the specials still reset at a death. Not the energy bar: the player still dies, but keeps the life. One trainer, applied to each level's code as it loads (a POKE for one level hits other code in the others): fix on by the installer's list, fix off by the bank 1 routine ("Rounds 4 to 6"; since 1.3 in the tape start, "Tape start").

## Hardware checklist (NXC 1.4)
"Turrican II.nxc" from the NextZXOS browser, the TZX beside it: ENTER; the title at once, a new game straight into
1.1, each level end straight into the next (no tape messages), a continue and a game over; the player not flashing at
a level's start; figures in their colours, the player and ship white, shots yellow, no outline; TIME OUT, GAME OVER,
CONTINUE over the figures; AY and pace in a busy fight (2.2, 3.2, 5.2's boss); Steady speed: the quiet pace; the cheat
with the fix on and off (fix off: no tape, no wait); Enhanced colours: every figure painted. Atari ST music on: the title and each level's tune, effects with it, drums on the beat, no stutter, the end
fanfare; with Steady speed and Enhanced colours too; its pitch (OverSpec plays it 1.3% sharp).

## Open
- 1.3's fix off with no tape on a Spectrum Next (JNext to 1.2 and the model only); no level played to its end with it.
- ST music: the ST's boss and section tunes (turrican_2_music.TUNES) need Spectrum markers, not searched yet; game
  over and the high scores have no ST tune; drum level from OverSpec's mix only; 28% of level ticks a frame late.
- The 25 direct playfield graphics on the sheet (weapon streaks, 1.2's beam, 5.2's boss body) are not painted: ULA.
- Steady speed: 6 to 8 updates of 1,500 in 3.1 and 3.3 take a frame past the beat (an unread stretch over a frame).
- The nxc repo's Z80 loader harness (no `z80` package here): selections rebuilt with nxc.py, run in OverSpec.
- 0.2-3.4% of worlds 1-3's updates end a frame early or late; R after the HALT differs on hardware by the hooks' time.
- New cheats (infinite energy; time, lives and specials apart). The ROM path check's multiload limits (Lessons).

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [local: Turrican II levels] Each tape level is a separate assembly: 11 addresses for every site and the archive POKE; 19 plotter signatures cover every masked write (observed).
- [local: Turrican II recordings] Level recordings start after the block loaded and end waiting for the next one.
- [backlog C2 #42] The loader-snapshot warning fired on 10 of 13 starts with PC in the ROM IM 1 handler.
- [kb lesson.figure-own-colour-census: masked writes plus same-call attribute writes] Own colour came from a census of the draw calls, not from the screen.
- [kb lesson.back-buffer-128k-multiload-nex: limit] A multiload whose levels are separate assemblies cannot share one set of sites.
- [local: Turrican II pacing] Worlds 1-3 halt once per update; worlds 4-5 never halt in play: hook time there is slowdown.
- [doc docs/PLAYBOOK.md §3c. Preview and the design question] Design default 4 named the cell ink as the figure colour; the owner's 2026-11-29 rule replaces it.
- [local: Turrican II tape] Flag 1 is the main block, flags 2-12 the levels; the ending reloads flag 1. The main block's decoder stops on the ROM's 0xF3 past 0xFFFF (observed).
- [kb lesson.tape-block-loader-rewind-and-list: served by flag, checksum byte as data] The stub checks LD-BYTES's over-long-load result: IX past the checksum, NC with Z (demonstrated).
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the game's own 128K test] Every hook entry maps its slot 1 page first (demonstrated).
- [kb lesson.alt-rom-spare-area-read: IM 1's keypad scan at 0x386E; 1.2 and 3.2 read 0x3800-0x3DFF] The hook page keeps 0x3800-0x3FFF as the ROM's (observed).
- [kb lesson.nexload-printer-buffer: a 128K start keeps the ROM's state at 0x5B00] keep_printer_buffer; boot check passes with and without NEXLOAD (demonstrated).
- [kb lesson.lockstep-count-hook-instructions-out: tape service, installer, trampolines] Lockstep with R in all 11 levels (demonstrated).
- [local: Turrican II 1.2] 1.2 falls through a 14-byte table as code (0x94E8-0x94F5): A, E, H, F are dead there until DE reloads (observed).
- [kb lesson.added-hook-time-costs-whole-frames: count the hook time; take the passed interrupt at once] One HALT an update: about 1,300 T of hooks lost a frame where the original waited 484-1,764 T; 2.2 went from 103 late updates to 3 (JNext, demonstrated).
- [local: Turrican II snapshot] A CALL wrapper round the attribute pass moved its PUSH BC; the snapshot hooks the next CALL and tail-jumps.
- [local: Turrican II stubs] A stub reads its displaced operand from its own copy (the site holds the JP).
- [local: Turrican II copier] The copier run from the hook leaves its saved SP, source operand and HL' (stored form: its variable and HL) as this build's: put back; R from its M1 count.
- [local: Turrican II harness] RZX fetch frames: a JP for a JP counts its fetch; a frame ending in hook code is finished first.
- [local: Turrican II world 2] m24 and m24_wide are n24's layout at byte columns (observed: every call decoded).
- [local: Turrican II pacing] One interrupt an update: the longest interrupt gap is the longest update, so one late frame there shows as +20 ms (2.2).
- [local: Turrican II messages] The printer's opaque band over the figures tail-jumps to the copier: a snapshot in the message loop and a present at that JP, no sprites in the band (control caught).

- [card patch.pace-limiter §Failure lookup] A pattern build of up to 0.99 frames passed the window's start line with no tick: it read 55 lines for 366 and waited a frame more; a tick per figure (unit2 control caught).
- [card patch.pace-limiter §Use / do not use] The original copier's time depends on its start line (contended writes; 85,840-92,180 T in bank 5): a two-model fit (31-33 T rms) replaced a fixed time.
- [local: Turrican II HALT hook] Constant stub costs (413 T, JNext) beat a line reading per stub; a line interrupt armed two lines on was lost when read late in its line: three lines on (1.1: 33 late updates to 7).
- [local: Turrican II hook page] Code may grow to 0x3200: S lives in WORK_PAGE (slot 0 for the copy, slot 3 otherwise).
- [local: Turrican II 3.3] Its map copier runs past the map into the code and copies the snapshot site's CALL operand as data (60 frames; a documented exception, `site_pairs`).
- [kb lesson.fix-off-trainer-outlives-tape-loads: the routine in bank 1, 24 TRN1 POKEs arm it] The printer buffer looked free (survey) but every unpack writes it and the ROM's interrupt uses 0x5B66, 0x5B88-0x5B8A; in bank 1 the fix-off cheat ran in lockstep with the archive POKE over every load path (demonstrated).
- [deferred Open: reconsider when a second multiload engine needs the ROM path check] rom_paths counts the tape service's LD-BYTES at each recording's end and tail reads after an unpack as faults: `_rom_check` here.
- [doc docs/NXC_PATCHES.md §4. Cheats] Fix-off TRN1 POKEs go only in the start's banks and land in the fix-on build too (the set-up undoes the fix-off-only ones); a routine that must outlive loads goes in an unused bank of `make`'s start.
- [local: Turrican II handover] Every handover leaves A, F, BC, DE, HL = 0, 0x44, 0, 0x5DDE, 0x481E, SP 0x4A00 (all 12 blocks): a hook there may use them and set the constants back.
- [kb lesson.hide-tape-loader-prompts: keep what the prompt's code sets] The message routine sets the player's flash timer; a plain RET left him flashing at each level start (demonstrated).
- [kb lesson.pace-frames-per-update-distribution: a beat from the quiet third, the line read once a frame] World 3 lost a frame an update until read mid-update and per figure (JNext).
- [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] New default and toggle on a release: the old default rebuilt byte for byte, the toggle in free space.
- [local: Turrican II proof] Skipped frames: lockstep, compare at a sync point, align time state, lockstep again (`notape_check`).
- [local: Turrican II Enhanced] An option's code can live in table space no build uses (colour index 0's 512 bytes), mapped only while it runs; the harness then counts it as hook code (`en_code`).
- [local: Turrican II harness] A capture mid-copy shows the new sprites over the old screen (the copier is game time in the model): pick frames whose PC is outside the copier.

- [local: Turrican II music] The game runs with interrupts off but at the limiter's HALT: a 50 Hz tick needs the CTC as its clock and polls where the game runs long without a hook (tile and scroll row loops: 13-21 an update).
- [local: Turrican II music pace] The player run inside a hook's own timing (the HALT hook's line reading) lost frames (+2.5%); only in waits and counted into v_x (MU_POLL16 = 120): -0.65% to +0.49%.
- [local: Turrican II drums] DAC bytes start from the rest (0, the YM's level 0): a 0x80 pedestal stepped every drum (title 5.1 -> 4.0 dB).
- [local: Turrican II Steady] Steady's R follows its waits (steady_check copies R): hook time, music too, moves its random choices (JNext 1.1 parts at u229).
- [local: Turrican II music check] Match ticks through loops and the next tune, a range over equal frames (else 13 false fails).
- [local: Turrican II trampolines] Displace one instruction: a frame ending between two left R one short (the R fix is ahead of the final JP).
- [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] A toggle adds no bank: ST music's 80 KB live in banks the base lists and the game never pages.
- [local: Turrican II tape start] An over-long LD-BYTES load returns the same state every block (LoadTracer, no fast load): A 0, F 0x50, BC 0x007E, HL 1, AF' 0x7E6D, 8 stack bytes; a feeder can copy it exactly, R aside.
- [local: Turrican II tape start] A feeder run from slot 0 must leave through the ROM's own EI (0x054F): an EI before its last NEXTREG would let an IM 1 interrupt find bank 1 at 0x0038.
- [local: Turrican II JNext] A request forced with set PC needs a stack outside the block's range: with the game's SP mid-level, the block was copied over the feeder's return.

## Technique use
- detect.pacing-structure: helped (one interrupt an update, the slack; 1.4: DI between HALTs, so the CTC).
- patch.work-in-timed-gaps: helped (1.4: the player in the copier window's wait).
- detect.gameplay-screen-readers: helped (no game read of figure pixels).
- detect.buffer-layout-producer: helped (screen-layout buffer at 0xC000, attributes at 0xD000).
- patch.ink-rectangle-sprites: no help: each cell has its own colour byte.
- patch.whole-altrom-image: helped (ROM 1 has code at 0x386E: the image is 128-1.rom whole).
- patch.preserve-r: used (every hook sets R as the original; a delta one off is caught).
- patch.pace-limiter: used (the copier window keeps the original copier's time for its start line).
- patch.display-atomic-switch: used (hidden pattern half, the copy below the play area).
- patch.attribute-shadow: used in a form (the scenery's attributes kept for the copy).
- verify.frame-layer-capture: helped (nexclash.flicker clean in all 11).
- patch.pace-limiter: used for Steady speed's SLOWDOWN REMOVED target (its card at its size budget: the method is here).

## Lesson use
- [none: 1.3's tape start read no shared lesson; docs/NXC_PATCHES.md three layers]

## Friction
- reuse: [kb lesson.lockstep-count-hook-instructions-out: Next memory model, zero-cost hook code] The harness stays per engine; hlib_speed, hlib_pace, hlib_dma reused; the fix-off check reuses it with free routine code.
- retries: [kb lesson.ld-a-i-simulator-int-active: a simulator built without int_active 0 released HALT itself] Diverged at frame 26 until both used int_active 0.
- environment: [none: venv, tap2sna, JNext, OverSpec (it feeds the fix-off .z80 the TZX's blocks) and the card image worked; the title's SPACE lands at a different time per OverSpec run]
- hand-rolled: [backlog C2 #48] Writer attribution needed a hand-written replay (`tmp/probes/dyncheck.py`); late and early updates needed tmp/r5/updiff.py.
- hand-rolled: [deferred Open: reconsider when a second multiload engine needs it] The ROM path check needed a per-engine wrapper (`_rom_check`).
- scratch: [local: Turrican II run folder] Probes stay in the run folder (tmp/probes, tmp/r4-r7): they key on this game's sites.
- retries: [local: Turrican II probes] A snapshot kept from SkoolKit's get_state shares the live RAM: write it at once (snapat.py), or the state is a later frame's.
- environment: [local: Python 3.14] A process pool in a script needs the `__main__` guard (forkserver start).

- environment: [local: psgplay] The installed psgplay aborts on --trace and traces every subtune: 6f1c39f built with the trace limited to --track.
- environment: [local: OverSpec] It runs the Next 1.3% fast: a CTC-timed tune measures at 50.67 frames a second in its WAVs.

## Stage log
- 2026-11-29: stages 0 and 1 (about 2 hours, 120 tool calls), stopped for Q1; groundwork (1 hour).
- 2026-11-29: BRIEF-2 step 1 (block service, installer, locator, harness), about 4 hours, 150 tool calls. Whole-module reads: Double Dragon's module and asm.
- 2026-11-29: BRIEF-3 step 2 (world 1), about 4.5 hours, 330 tool calls. BRIEF-4 (NXC 0.9-test, world 2), about 3.5 hours, 190 tool calls.
- 2026-11-29: BRIEF-5 (the late update, worlds 3-5, NXC 0.95test), about 6 hours, 260 tool calls.
- 2026-11-29: BRIEF-6 (the fix-off cheat, recipes, stamp, soak, JNext, OverSpec, NXC 1.0), about 4 hours, 200 tool calls. Whole-module reads: none.
- 2026-11-29: BRIEF-7 (no tape messages, Steady speed, NXC 1.1; Enhanced colours planned), about 5 hours, 200 tool calls. Whole-module reads: none.
- 2026-11-30: round 8 (Enhanced colours, NXC 1.2 test), about 3 hours, 100 tool calls. Whole-module reads: none.
- 2026-11-30: round 9 (Atari ST music: the ST map from a longplay, converter, player, polls, drums, NXC 1.4 test), about 9 hours, 330 tool calls. Whole-module reads: none.
- 2026-12-01: tape start (1.3, the feeder in TAP1): delivery 2/2 (trainer off and on, 14 handovers) and three negatives; fix-on MD5s unchanged; JNext to 1.2 with no tape. Ported onto 1.4 on 2026-12-19.
