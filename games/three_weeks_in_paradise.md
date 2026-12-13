# three_weeks_in_paradise (48K, Mikro-Gen jungle platformer, same code family as three_weeks)

Techniques: `optimise.pattern-cache`, `patch.pace-limiter`, `patch.tail-restore`

## Next session
Stage: 2 analysis done (gate). Verdict: STRAIGHTFORWARD as a DIFFERENCES-ONLY port of engine `three_weeks` (same game, 48K edition); not built.
Same game as the 128K release, proven by bytes: the five plotters (prologue FD E5 D9) at 0xE1D3 OR16, 0xE25B M24, 0xE269 Wally, 0xE34E OR24, 0xE3FD M16 match the 128K B82C, B8B4, B8C2, B9B0, BA5F as number-masked instruction streams (OR24 and M16 100 %, the others 97-98 %).
Start with: a separate engine `three_weeks_48` (own module, hooks asm, record; never merged with `three_weeks`) from docs/sites/three_weeks_in_paradise.json; tail at 0x6000 via patch.tail-restore.
Not mapped yet: 48K addresses of the 128K start-up wrapper, h_find/h_front hash entries need re-keying to the 48K plot variables, the go-behind item tables (room list 39900 etc. moved), Wally graphics base 0xE71C and figure base (0xE409) differ.

## Gate (2026-12-13, whole recording 75,688 frames, C-free Python probe with memory hooks)
1 Identity: BASIC REM "3 Week's in Paradise" "By David Perry" "Mikro-Gen 1985" in the snapshot; the plotter bytes above. The listed title is right.
2 Machine: 48K, no paging; ROM never fetched in 75,688 frames (0 ROM instruction fetches), no interrupts accepted.
3 Colour: figure colours are cell attributes; Wally's paint is a read-modify-write of the FA-page paint buffer by 0xC25C/0xC261 only (AND 120, OR 70). Readers of attribute memory outside copiers: 0xA495 (405 reads, the text printer merging paper at the panel). Whole-recording readers of the attribute buffers 0xF700-0xFAFF besides the copiers: 0xC25C (Wally paint RMW), 0xD563/0xD56F (blit side copy), 0xD091 (room 21 effect), 0xA495 (text), 0xA8A8/0xBA44/0xA4E9 (bulk 256/224/189 reads), and sound code in page 0xF8; none tests figure cells.  Not the attribute-shadow class.
4 Figures: plot entries over the recording OR16 32,514, MASK16 23,844, WALLY 17,040, MASK24 1,489, OR24 1,490; peak 10 distinct figure plots in one frame (frame 31,798), far below 128; callers: Wally 0xBBD8 (16,755), creatures 0xE4F1, 0xDA10/DA22, DB92, DB0F/DB1C, E0AC ...
5 Pacing: DI loop, no frame sync (as the 128K); the 8-byte LDI copier 0xA68A is byte-identical to 128K 0x70D4. Hook time repaid with patch.pace-limiter, as the 128K build does.
6 Recording: 75,688 frames (25.2 min), opens on the title, enters play. Nothing loads after the snapshot: the tape port is only read for the keyboard (edge_frames 0, rom_edge_runs 0, no ROM fetch); multiload class level-overlay does not apply (no overlay). Code/data pages differ at the end only by game variables and the sound routine page.

## Sites (48K, proved on this snapshot)
Back buffer 0x5B00-0x6AFF (32 bytes a row), save-under list at 0xFB00 with pointer (0xB94F), count (0xF6C7); restore list 0xE17E (128K B7D7); blit 0xD50F (line table 0xA2BD, buffer -> screen, then attributes 0xF900 -> 0x5800; 128K A8ED); room 21 test at 0xD4BE (room byte 0xF6CD); tile print 0xE13A; attr set 0xD527; front 0xCE9E; wipe 0xD5DA; effect 0xD08B. Positions: 16x16 plots at 0xF6F7/8, 24x32 at 0xF6B4/5, Wally at 0xF6AB.. (check against the 128K map when building). Tail 0x6000: first access 96 of 96 bytes are writes (first at frame 1193, 0xD54C LDIR), no read in 3,000 frames: write-first as in the 128K.
Design (differences from engine `three_weeks`): drop all bank paging (Wally graphics fixed at 0xE71C, figures at 0xE409+), hook page and stubs in a free page as the 128K (mem.hook_page_slot_free true, no interrupts), fixed ink per figure family by graphics address (Wally yellow), go-behind scenery tables rebuilt for the 48K addresses, Layer 2 front cells as in the 128K. Colours are proposals only: reuse docs/profiles/three_weeks_figs.json mapped by graphics address.
Risks: SP 0xFFF0 (tail restore card); game reads R at 0xD996 (2,208 times) so hooks change random choices (keep patch.preserve-r or accept as the 128K did); the graphics table addresses differ so FIGS keys need re-deriving; room list/hut door/dark room 21 not seen in this recording.
Unknowns: which rooms the recording visits (survey 'frames 75,688' only); items table; dark effect rooms.

## Snapshot and start (0b)
48K, PC 0xA791 in RAM (game, not a loader; a BASIC program sits in memory with USR targets 0x5C4B and 0xFF30 but is not running). IM 1, DI, I 0x3F, SP 0xFFF0, border 0. The recording opens on the title screen (preview frame 625). Plain game.nex: FAILED, snapshot with SP=0xFFF0 in the paged top 16K and no automatic tail place; an engine build with an alt ROM can use the tail restore card; the owner tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
Moving figures: yes. Survey basis: pixel memory redrawn through 80% of the 100 seconds; the preview shows Wally, bats, an elephant, a crocodile and other creatures moving over jungle scenery with a panel and message line below. GATE: OK, every CALL site to the top plot routines in code that ran was reached (4/4, 1/1, 1/1, 10/10, 2/2). No desync WARNING. Human recording. Exit met: yes.

## Observations (basis; scope: this recording)
- observed: several routines draw to the screen directly; back buffer at 0x5B00-0x6AFF (rows 0-127), written by 0xE163 LDI (tile copy from 0x3C00 + A*8, 10424 writes) and by masked plotters near 0xE2D2-0xE2F4 (AND with mask, save-under bytes stored through IY); the readers of that buffer are the copier at 0xD4F2/0xD51F (54559, 3.67M block-copy writes to the screen).
- observed: 0x6C00 is only a vector (JP 0xA795, rewritten at 0xA616 via LD (0x6C01),HL); 0xA795 is a character/tile printer to attributes 0x5800 and the pixel cells (rows 128-191 panel, messages, y 136-191), not the figure plotter.
- observed: 0xA68A / 0xA68E is the 8-byte LDI screen copier with attribute copy (29248 calls, 522 T per call), identical bytes to 0x70D4 / 0x70D8 of the 128K game in docs/kb/games/three_weeks.json (1.00).
- observed: pacing: no interrupt accepted in 5001 frames, game runs DI, nothing syncs it to the frame; hook time changes speed.
- inferred: same engine family as the 128K release (games/three_weeks.md: back buffer, save-under list, masked 16x16 / 24x32 plotters, Wally, creatures, items), with every address moved; its 48K pilot method (fixed ink per figure family, Layer 2 front cells) is the likely template.
- inferred: figure colour is cell-attribute based (no own colours), so a bat of two plots can clash across cells as the 128K owner found.
- unknown: exec.game_reads_r, mem.hook_page_slot_free, render.paints_figure_attributes, render.composition.xor (survey predicates), the figure plotter entries and callers, room count and dark/effect rooms of this release.

## Patch plan (STANDARD 4-5)
- Chosen: optimise.pattern-cache (back-buffer figures with repeated graphics; sprite.working_set_fits to probe in stage 2 with cost --at on the plotters).
- Chosen: patch.pace-limiter (no frame sync, game runs DI, so hook time is slowdown; hook.faster_than_original to probe in stage 2).
- Chosen: patch.tail-restore (plain conversion failed on SP 0xFFF0; tail place needed, to probe in stage 2).
- Rejected: patch.xor-shadow and patch.xor-overlay-keep-ula (the figure writers are masked AND/OR with save-under, XOR measured as unknown, not shown by the writers seen; to probe in stage 2 before final).
- Rejected: patch.preserve-r (exec.game_reads_r unknown here; the 128K release read R at one site, so to probe in stage 2).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: DI loop with no sync, each update 1,190-1,530 lines in the 128K release (not measured here); the screen copier alone is large (522 T per call, 29248 calls), so added work must run inside a pace window like the 128K build. Measured: writers and callers coverage, copier cost per call. Not measured: figure plotter cost, hook free memory, R. Stage 2 must probe first: locate the figure plotters (writers of 0x5B00-0x6AFF at 0xE2xx) and the save-under list, map the 128K engine's hooks to this 48K image, and place the tail. Difficulty 3: the code family is known and an engine for the 128K exists, but this tree has no 48K detector or address map, the plain boot fails on the tail, and the plotter callers are not yet located.

## Design question (stage 1; drafted, not sent)
1. Every figure a sprite, from every caller of each plotter: Wally, the bats, the elephant, the crocodile, the creatures and the items; callers still to be listed from the code, not only those the recording shows.
2. Scenery, HUD, score and text stay on the ULA: the panel and message line (y >= 128, printed by 0xA795) and the room scenery tiles.
3. Depth: the game's own rule: the 128K owner asked for go-behind scenery (palms, trunks, flowers); ask whether the same is wanted here.
4. Colours: the figure's own; one with none: ask (one colour, one per type, or a sheet): the game gives no figure colours of its own beyond the cell ink, so ask one fixed ink per creature family, and Wally yellow as the game paints him.
5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up: the title and key help screen and the pause (key 4) are known; any others unknown.
Always ask: bats (two-part figures, no seam), sparks and bullets, solid or see-through figures, outlines, the dark room effect if this release has it, pace (original, the game runs slow and the tune lags).
Also: recording gaps: only the early rooms were reached in 5001 frames; ask for a recording through more rooms, deaths, the game over, the hut door and the dark room; keys are P / O, Z jump, A down, 3 colour, 4 pause, 5 tune as in the 128K release (to confirm).
Attach: preview.png, game.nex (plain, hardware test; it failed to build, so say so and send the engine build instead after stage 2).

## Lessons
- [kb lesson.shared-code-with-converted-game-prove-by-bytes] worked: the five plotters were found at once by scanning the snapshot for the prologue FD E5 D9 and compared with the converted 128K engine as number-masked instruction streams (difflib ratio 0.97-1.00): proves same game and shared drawing code in minutes, 4 tool calls.
- [kb lesson.prove-identity-from-own-bytes] worked: the title/BASIC REM text and the matched plotters agree; neither alone would have shown the 128K sibling.
- [local: register indices of the replay simulator, met only by hand-written probes] failed: first probe read the stack pointer as regs[22]<<8|regs[23] (wrong, SP is regs[12], PC regs[24]) and logged garbage return addresses; cost one 10 minute run (stopped by pid, rerun); the warning sign was callers like 0x0003 and 0x0000.
- [local: stage-0 notes named one plotter from the buffer writers, five exist (E1D3, E25B, E269, E34E, E3FD); the top row was a rewritable vector 0x6C00] failed: lead taken from the writers of the buffer missed four of five plotters; prologue scan found all.
- [local: analysis only, nothing built or measured on hardware this session] process: the gate took about 40 tool calls and two 10-minute full-recording probes

## Friction
- reuse: [local: the 128K engine map made the 48K sites findable by stream match in a few calls]
- retries: [none: one probe run was stopped and rerun for a register-index mistake, no logged stage retry]
- environment: [none: no environment lesson]
- hand-rolled: [local: probe scripts kept in the scratch folder, not tools/probes: they only count reads/writes by pc]
- scratch: [local: probes and skool dumps in the scratch folder only]

## Technique use
- optimise.pattern-cache: used: chosen for the build; no change to the 128K method expected
- patch.pace-limiter: used: DI loop with no frame sync confirmed over 75,688 frames
- patch.tail-restore: used: tail address 0x6000 shown write-first over 3,000 frames

## Lesson use
- [none: read the survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 18 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 19 tool calls.
- 2026-12-13 stage 2 (gate analysis: same game as 128K three_weeks, identity and sites proven by bytes): about 1.5 h, about 60 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
