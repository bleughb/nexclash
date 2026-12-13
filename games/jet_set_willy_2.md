# jet_set_willy_2 (48K, Jet Set Willy II: The Final Frontier; room platformer, 16x16 XOR figures into a back buffer)

Techniques: `patch.xor-overlay-keep-ula`, `optimise.pattern-cache`

## Next session
Stage: B1 done (sites table final, hooks, engine, registry, quick-2000 build boots, main-hook check IDENTICAL); B2 next (full verifier, units, negatives, visible-colour proof, blitter line). Verdict: HARD, difficulty 3 (gate said 4): a NEW engine (never merged with `jsw`), a clear design exists, nothing blocks it.
Inputs: snapshot 9d75a77254f9 (embedded in the RZX, 39,031 bytes as .z80), recording baa7f27f7337 (201,521 frames, the whole of it measured here, not 5,001).
Start with: build the engine from the sites table docs/sites/jet_set_willy_2.json.planned (rename it when the engine is registered); read "## Design" and "## Visible-colour check" first. Re-prove every address by bytes (docs/LEARNING_CAPTURE.md 7).
Open decisions for the builder: the start-up tail location (pending the free-memory list below), one palette per figure type (proposals under "## Colours"), whether to repay hook time (it cannot be repaid: free-running game, see "## Pacing").

## Snapshot and start (0b)
- 48K, PC 0xFF0B (RAM), IM 1 with DI, I 0x3F, SP 0x5FFD (stack 0x5FE9-0x5FFF touched), border 0. No interrupt is accepted in the whole recording (0 of 201,521 frames): the game runs with interrupts off.
- No 7FFD / 128K evidence: over the whole recording the only OUT port is 254 (border/beeper) and the only INs are the keyboard half-rows and the ROM's BREAK test; no paging code. A 48K game.
- Plain conversion boot check (survey, 5,001 frames): simulated boot OK, "no proven-safe tail location; converter default used": the tail must be placed from the free-memory scan below.

## Identity
- Own bytes: `1985 SOFTWARE PROJECTS  .  .  .  JET SET WILLY - The Final Frontier  .  .  .  Control keys are :` at 0x70B5 (title scroller text, repeated at 0x73A9); room names in the text area (e.g. "Macaroni" at 0xC81C). Agrees with the listed title Jet Set Willy II (ZXDB 2595). Not Jet Set Willy 1: that game's engine `jsw` does not detect it, and the code shares almost nothing (common runs of 6+ bytes cover 53 of 3,840 bytes of 0x7500-0x83FF against the main jet_set_willy snapshot and 46 against manic_miner, none of 12+; re-measured here, same as the gate).
- Engine check against current main: survey says "Unknown: no detector in nexclash/engines.py" (re-run on origin/main 8a150981). New engine, never merged with `jsw` (docs: each game keeps its own engine).

## Suitability and coverage (stage 0)
- Moving figures: yes (guardians, arrows and Willy), real colour clash: yes (see Drawing model). Whole recording measured (201,521 frames, 61,801 logic updates, 306 room loads, 167 distinct room pictures), no desync.
- Survey GATE line (5,001 frames): 2 CALL sites near executed code never reached (0x79F9 and 0x74DD: the second copier call and a tile plot). The whole-recording census does not execute 0x79F9 or 0x7A5D (the other copier call sites) nor the pause loop 0x759F: not covered.

## Observations (basis; scope: whole recording, 201,521 frames, C simulator trace, probe scratch jsw2_census.py)
- observed: main loop 0x7559: CALL 0x7641 (logic: Willy move, guardians 0x7BA5), CALL 0x75E4 (copier: 128 rows x 32 bytes from the back buffer 0x6000 to the screen through the row table 0x5E00, 4,096-byte LDIR in 32-byte pieces, about 86,000 T), HUD routines, key reads; the loop has no frame wait. 61,801 updates in 201,521 frames: 3.26 frames per update (2 frames 1,610 times, 3 frames 45,049, 4 frames 14,631, 5-11 frames 505; two 374-frame gaps, both the same length, a game-timed sequence).
- observed: the XOR plotter 0x7CBD draws 16 rows x 2 bytes (16x16) into the buffer through the row table: IX = 0x5E00 + 2*y (y 0-127, so one row table entry per pixel row), column = byte 0x5286, graphic = DE (32 bytes, pre-shifted images, 16 rows x 2 bytes), colour byte = 0x528D. It writes the attribute cells only when bit 6 of the colour byte is set (stores 0x7CEF, 0x7CF1 for the two cells of a row group, 0x7D0E, 0x7D10 for the last row's cells); colour bytes 0x44 / 0x45 / 0x46 paint, 0x07 and 0x00 do not (the figure then takes the cell's own colour).
- observed: three calls reach 0x7CBD: 0x7CB2 = DRAW of a guardian or arrow at its new place (201,273 calls; after the old image was erased), 0x7C97 = ERASE of its old image (CALL Z at 0x7C94; 200,271), 0x7950 = ERASE of Willy's old image (60,672; colour byte 7). The draw is always the same plotter: one plotter, one table (guardian records at 0x7001, 17 bytes each, count = (0x519D) & 15, at most 8; bit 3 of record byte 8 = arrow).
- observed: Willy's DRAW is its own inline plot 0x7DD6 (60,672 calls, 16 images in the whole recording): XOR into the buffer with a collision test `AND (HL)` / `CALL NZ,0x7D65` on both bytes of every row (any set pixel already in the buffer under Willy's image: guardians and scenery alike). Willy's cells are painted by 0x7D1F (colour 0x47 on empty cells, 252,454 stores); his tile restore is 0x7D3E -> 0x82A5 (8x8 XOR tile, 41,092 calls from 0x7D60 plus 156 from the room code 0x827C, 0x8532, 0x853B).
- observed: room build 0x8029: the room is drawn on the ULA (tile plots 0x8188 / 0x81B4) then `LDIR 0x4000 -> 0x6000` (0x8032) copies the clean scenery into the buffer, then the guardians are drawn once without erase. 306 room loads, 167 distinct pictures.
- unknown: arrows versus other guardians by sprite (all in one record table: not told apart), the pause loop (0x759F is never reached in the recording), game over and the code-sheet path.

## Drawing model (read from code, probes over the whole recording)
| Figure | Plotter | Paint | Notes |
|---|---|---|---|
| guardians, arrows | 0x7CBD from 0x7CAF (draw) after 0x7C94 (erase) | 0x44, 0x45, 0x46, or none (0x07 / 0x00) | up to 8 records (IY = 0x7001 + 17*i); draws per update 0-8 (28 updates with 10-16 draws, every one within 8 frames of a room load: the room-build pass plus the first pass), y 0-120, column 0-31 |
| Willy | erase 0x7CBD from 0x794D, draw 0x7DD6 | 0x47 on empty cells (0x7D1F) | 60,672 draws; 1,129 updates without a draw in 80 runs (six runs of 151 updates, one of 150, 73 single: his death sequences and room changes; inferred, not traced) |
| tile restore | 0x82A5 from 0x7D60 | none | scenery tiles XORed off before and on after Willy's plot; scenery, not a figure |
| HUD, text, tiles | 0x8188, 0x81B4, 0x830E, 0x7641 text | tile colours | rows 128-191 and the room build; ULA, not figures |
Figures are never plotted on the ULA directly: everything goes through the buffer 0x6000 and the copier.

## Screen and attribute readers (the stop question; whole recording)
- Colour cells (0x5800-0x5AFF): not read back by figure logic; one probe reads 34 cells (next bullet but one). Proof by difference, not only by reader list: replaying the whole recording with the five attribute stores (0x7CEF, 0x7CF1, 0x7D0E, 0x7D10, 0x7D1F) replaced by NOP (same length, same instruction count, no desync) leaves the game state identical at every copier call: an MD5 over the RAM 0x5000-0x57FF, the cell map and buffer 0x5B00-0x70FF, the code page 0x7400-0x74FF and all registers, compared at 61,743 copier calls in both runs: 61,743 equal, 0 different. Probe scratch jsw2_nop.py (original run 0, patched run 1). The scan-based reader list is in the next bullet.
- Figure pixels: READ BACK, in the back buffer only: Willy's plot ANDs the buffer bytes before XORing (0x7DE9, 0x7DF3: collision with whatever is already in the buffer, guardians' pixels included). The buffer is not the screen (the copier only reads it). So the original's pixel collision stays exact when the plotters keep writing the buffer (card patch.xor-overlay-keep-ula: keep the game's own drawing, add sprites over it); it would break only if the buffer writes were removed. This is NOT the attribute-shadow class.
- ULA and cell reads, scans over the whole recording: attributes 0x5800-0x5AFF have 4 readers: the scroll/clear copies (0x86FE, 0x760D), 0x7529 (title) and ONE logic read at 0x8BC9 (34 times, frames 6276-189049, values 0x42 and 0x47): a probe routine at 0x8B04 (IY walks the row table, 48,942 probes of the buffer at 0x8BBC, 34 hits go on to test the cell's colour for 7 and 6). The NOP digest (above) is identical, so those 34 results do not depend on figure paint here; but 0x47 is also Willy's paint colour: the builder may leave the Willy store 0x7D1F un-NOPed to keep that read exact (cost: Willy's cell stays white as in the original). ULA pixels 0x4000-0x4FFF have 4 readers only: the room copy ULA to buffer (0x8032), the clear (0x760D) and one plotter call (0x7CD1/0x7CD6, once): game logic never reads the ULA pixels.

## Patch plan (STANDARD 4-5)
- Chosen: `patch.xor-overlay-keep-ula` (figures XOR into a buffer that is copied to the ULA; sprites cover each figure's ink; the buffer, the copier and the collision test stay the game's own). Also `optimise.pattern-cache` (292 distinct 16x16 images against 128 patterns, see Pattern budget). Considered and rejected: `patch.attribute-shadow` (no reader of the figure-painted cells), `patch.xor-shadow` (conflicts with the overlay card; needs a clean buffer copy that the game does not keep), `patch.pixel-ownership` (the picture is the original's own pixels under the sprite, nothing to own).
- Blitter evaluation: not used for the copier (the 4,096-byte LDIR is the game's own pace: replacing it with a DMA transfer would cut about 86,000 of about 228,000 T per update, make the game about 1.6 times faster than the original). Used for the pattern uploads only, through the existing hook library path (docs/DDMA.md: memory-to-I/O upload, zxnDMA with CPU fallback, cache hits 244,626 of 245,368 draws). No XOR on a blitter: it transfers bytes only.

## Design
- Sprites (one per figure): hardware sprites 16x16 from the game's 32-byte image. Slot = record index (IY - 0x7001) / 17 for records 0-7 (IY census over all 201,273 draws: the eight aligned addresses 0x7001-0x7078 plus ONE off-grid address, IY = 0x706C, 809 draws in 5 rooms with (0x519D) = 0x51, always with only one other record: give it slot 8; Willy slot 9). No record swap or depth sort exists (draw order is ascending index in 51,507 of 56,756 updates, the rest are the room-build updates with two passes).
- Shadow table: the hooks write position, pattern key and palette into a small table; one commit per update at the copier's end writes the sprite registers. Hide at the erase call (0x7C94 for a record, 0x794D for Willy) and show at the draw call (0x7CAF, 0x7DD6) with a non-blank image, so the picture matches the buffer the copier shows. A guardian whose image is the blank 0x5780 is hidden. Room load (0x802C) and the screen clear 0x7602 hide everything.
- Commit point: the copier's end (0x75FF DJNZ + RET: replace the 3 bytes by a JP to a hook that replays the DJNZ, commits and returns), so the sprites appear after the pixels they cover (lesson back-buffer-copy-and-sprite-commit-timing).
- ULA left as the original (keep-ula): the plotters keep XORing the buffer, the copier keeps copying; the five attribute stores become inert (NOP, same length). The sprite covers the 1-bits of the image: XOR holes where the image crosses scenery ink are covered by sprite ink.
- Clip window and wrap-around (whole recording): sprites clipped to rows 0-127, columns 0-255. 372 non-blank guardian draws at y 113-120 (14 at y 120) run past row 127: the plotter steps the row table with 8-bit `INC IXl`, so rows 128-135 wrap to table entries 0-7 (the scan shows 0x5F00-0x5FE6 never read) and the lower rows land at screen rows 0-7. Keep-ula leaves those rows on the ULA; a second sprite for the wrapped part would make it exact (builder's choice, 0.18% of draws). 174 non-blank draws at column 31 push the right byte into the next cell row (kept on the ULA); the sprite is clipped at x = 255.
- Colours (proposals, one per figure type, bright, readable on the black paper): guardians that paint keep their own ink (0x44 green, 0x45 cyan, 0x46 yellow, all bright); guardians with colour byte 0x07 or 0x00 (24% of draws) and Willy: bright white (the empty-cell colour 0x47 they take in the original); a guardian over a coloured scenery tile takes that tile's colour in the original (that is the clash that goes away).
- Hook entries: call sites (0x7CAF, 0x7C94, 0x794D) replaced by CALL hook, the hook jumps on to 0x7CBD (the return address stays); the Willy plot entry 0x7DD6 by JP with the replaced bytes replayed. R IS read: the LD A,R at 0x860E, 0x8611, 0x8724, 0x875F execute in the recording (random numbers), so hooks must keep R as the original leaves it.

## Pattern budget (whole recording, scratch an2.py / an3.py)
- Distinct 16x16 images drawn: 285 guardian contents (one is the blank 0x5780, so 284) + 16 Willy images, 8 of them equal to guardian images: 292 distinct non-blank by content (287 non-blank guardian addresses + 16 Willy addresses). 292 > 128: a pattern cache is needed (card optimise.pattern-cache, helper asm/lib/hlib_pcache.asm, lesson sprite-vs-pattern-limit).
- Per-frame peak: 11 distinct images in one update (update 10768, a room build), 9 in steady play (8 guardians + Willy). The working set per room visit (306 visits) peaks at 36 addresses, mean 14.7: it fits 128 with large margin.
- The images are immutable: every graphic address has one content for the whole recording (the one address with six contents, 0x5680, is only Willy's erase of a not-yet-drawn old image, 6 times, never a draw). Key = graphic address.
- LRU model (analyst's estimate, address key, draws only): 128 slots 742 misses in 245,368 draws, at most 5 uploads in one update.
- Sprite peak: 9 in steady play (1,437 updates have 8 records + Willy; distinct figures per update: 5 at most 15,959 times, 9 at most 1,437 times), 15 draws in one room-build update (the build pass and the first pass both counted, 28 such updates); 128 sprites and 105 per line are never in question (per-line peak not measured, at most 15).

## Pacing
- Free-running, DI, no frame wait: 3.26 frames per update (2.6% at 2 frames, 73% at 3, 24% at 4). Added hook time slows the game directly and cannot be repaid by a limiter (no frame sync to wait for; card patch.pace-limiter needs a clock). Estimate: the original update is about 228,000 T (3.26 frames of 69,888 T); about 9 draw hooks of about 150 T and one commit of about 2,500 T add about 1-2%, a game 1-2% slower. To measure: `python -m nexclash.pace`. Not hardware-timed: the beeper OUT loops (0xFF80 46.6 million OUTs, 0xFF9B and 0xFFA2 4.0 million each over the recording) are the game's own timing and must not be disturbed.

## Visible-colour check (how a builder proves the colour cells)
Method: the clash goes away only if no figure paint reaches a cell that shows ULA ink the sprite does not cover. Three checks over the whole recording, all built from the probes kept in the notes:
1. Replay the original with the five paint stores NOPed and compare game state per copier call with the unpatched run (done here: identical at all 61,743, so nothing reads the attribute file for logic; a builder repeats it on the final hook set because hooks change the code around the stores).
2. At every copier call compare the hooked build's play-area attribute map (0x5800-0x59FF) with the same map from run 1 (paint stores NOPed, no hooks): equal in every cell. Reference: run 1 deviates from the room-load clean map in 34,629 of 61,743 copies, 540,370 cells (flashing items, other writers); the original deviates in 58,052 copies, 3,695,922 cells, so about 3.16 million cell-copies are figure paint (trails of green/cyan/yellow cells that are invisible only where the cell is empty).
3. For every cell where the ULA bitmap has an ink pixel that no sprite covers, assert attribute == the run-1 value. This is the visible-colour test itself; the first two only prove its inputs.
A verify that only compares sprite pixels does not prove clash removal (docs/LEARNING_CAPTURE.md 7).

## Memory (whole recording; scan 0x4000-0xFFFF, 201,521 frames, run to the end)
- Lowest SP 0x5FE7 (stack 0x5FE7-0x5FFE, the snapshot SP is 0x5FFD). The cell map 0x5B00-0x5D14 is written and read; 0x5D2A-0x5D2B is read; 0x5E00-0x5EFF (row table) is read only; the buffer 0x6000-0x6FFF is written first and read (collision); a 10-draw stray write reaches 0x7000 (column 31, last row: the right byte of the plot runs one past the buffer, first at frame 51,433; the byte is game data at 0x7000, kept as the original does).
- Placed (B1): hook code 0x70AD-0x7376 (title text span), tables 0xFD00-0xFED4; start-up tail 0x5F9E-0x5FEC (the 231 untouched bytes below the stack). Other untouched spans: 0x79EF-0x7ADD, 0x9BA6-0x9C5E, 0x5D2C-0x5DFF. Prove with a whole-recording scan of the built game (only the hooks may write the spans).
- ISR: none (DI, no interrupt accepted in 201,521 frames).

## Design changes
- Pattern cache is the engine's own (no `hlib_pcache`): that library needs a 256-byte staging buffer and the DMA code, which do not fit the 800 + 637 free bytes; images are converted straight to the pattern port on a miss, 128 four-bit patterns, 16-slot probe window, a slot used by the current commit is never evicted. Hooks sit in the title-text span (code, 713 of 800 bytes) and 0xFC84-0xFEFF (tables), the commit is a CALL at the main loop's copier call (0x755C), not a replaced DJNZ at the copier's end (that DJNZ runs 128 times a copy).
- Difficulty lowered from the gate's 4 to 3 on the whole-recording numbers (9 sprites at most, one commit point, no attribute shadow needed).

## Not covered
- Everything the recording does not reach: the pause loop (0x759F-0x75D7: never executed), the second and third copier call sites (0x79F9, 0x7A5D), the unreached tile plot at 0x74DD, game over / code-sheet paths, rooms not among the 167 pictures visited (the game has more).
- Which guardian records are arrows (record byte 8 bit 3) was not told apart: one sprite type for both.
- The clash-free colours of figures that take the cell colour (0x07 and 0x00 draws) are a proposal: no human has chosen them.

## Open
- Reconsider when the coordinator places batch findings: the whole-recording process lesson below (survey replays twice in the Python simulator; the C simulator probes answer plotter questions in minutes).

## Lessons
- [local: the commit point is the copier's call site, not its last instruction] failed: the analyst's plan replaced the copier's final DJNZ/RET (0x75FF), but that DJNZ runs once per row (128 times a copy), so a JP there enters the hook 128 times; wrapping the CALL at 0x755C does one commit per copy. Cost: one design step before coding. Warning sign: a loop-end instruction named as the hook point.
- [local: a hook that jumps on to the original routine is one M1 short of a CALL] worked: R_ deltas 122 for the CALL-wrapping and JP-replay hooks, 123 for the three CALL-then-JP-plotter hooks; the verifier's "add 1" message gave the value in one run (1476 draws, 2046 erases all R-exact after). Applies to any hook ending in a JP to the routine the call site named.
- [local: a notes table of free memory is not a placement: measure the hook size first] worked: 713 code bytes + 469 table bytes fit the two never-touched spans; the check was the assembler's size, done before the engine.
- [kb lesson.sprite-slot-follows-figure-not-record-index: take the slot from the live IY, not from the table layout] worked: capturing IY at the draw call over the whole recording found a ninth record address 0x706C (809 draws, 0.4%) that a table of eight 17-byte records at 0x7001 would have missed; slot = (IY - 0x7001) / 17 would have given 6.29. Applies to any plotter fed from a record pointer register; the capture costs one extra register read at the hook.
- [kb lesson.figure-colour-cells-read-back-as-map: the write-only proof is a state digest, not only a reader list] worked: replaying the whole recording with all five attribute stores replaced by NOP and hashing RAM plus registers at every copier call showed 61,743 of 61,743 calls identical to the original (probe jsw2_nop.py, 7 minutes per run in the C simulator at about 500 frames per second). A reader list shows only that a read exists; the digest shows no logic depends on the value. Applies to any XOR-into-buffer game whose paint stores are enumerable; does not cover state kept only in the attribute file (hash it separately if a game does that).
- [kb lesson.survey-frames-are-where-it-stopped: the 5,001-frame survey said Willy plots at 0x7DD6 and guardians at 0x7CBD; the whole recording says more] failed: the gate sized the figures from 5,001 of 201,521 frames ("about 5-9 moving figures at peak, not measured per class"); the whole recording gives 9 in steady play and 15 in the room-build update, 292 distinct images (the first 3,000 frames saw 37), per-room working set 36. The 128 pattern limit is exceeded 2.3 times only over the whole recording. Warning sign: a distinct-image count taken over a prefix; count it per room visit and in total over the whole recording.
- [kb lesson.count-moving-figures-not-plotter-records: three callers of one plotter are one draw and two erases] worked: the plotter 0x7CBD has three callers and 522,888 calls in the recording, but only the 0x7CB2 caller (201,273 calls) is a figure appearing; 0x7C97 and 0x7950 erase old images. Keyed by return address on the stack at the plotter entry: draws per update 0-8 for guardians (plus Willy), peak 9 steady. Counting plotter calls would have given 17.
- [local: Willy's erase uses the guardians' plotter and his draw its own inline copy] failed: the gate noted "Willy by own XOR+collision plot 0x7DD6, arrows/other by 0x82A9" and "up to 14 plot calls"; 0x82A9 is the 8x8 tile XOR (scenery restore), not arrows (arrows are guardian table entries, bit 3 of byte 8; inferred from the code, not traced), and the 14 includes Willy's erase (caller 0x7950) and room-build double passes. The gate's own caveat ("not measured per class") was right.
- [kb lesson.bound-check-partial-plots-and-hook-site-writes] worked: capture y and column of every plot over the whole recording: 372 draws at y 113-120 wrap inside the row table (rows 128-135 land on screen rows 0-7) and 174 at column 31 wrap into the next cell row; both need the clip window set to the play area, the wrapped rows stay on the ULA (keep-ula). A first reading (stray bytes after the table) was wrong; the scan's untouched list refuted it.
- [local: python hash() is randomised per process] failed: the first digest comparison of two runs reported all 898 copier calls different because the hash was Python's hash() over bytes; replaced by hashlib.md5. Cost one run of 6 minutes. Warning sign: a digest that differs at the very first sample.
- [deferred Open: reconsider when the coordinator places batch findings] process: the survey replays the 201,521 frames twice in the Python simulator (about 67 minutes each, longer on a loaded machine); the C simulator's trace hook (skoolkit rzxplay, probes jsw2_*.py) replays them at about 500 frames per second, 7 minutes, and reads registers and memory at any PC, so plotter censuses were all answered that way while the survey ran in the background. Writers and readers of memory still need the Python scan.
- [none: no kept probe] worked: -

## Friction
- reuse: [none: census probes need memory reads at the hook]
- retries: [none: one lost run (hash randomisation), a probe mistake not a toolkit mistake]
- environment: [none: no git or harness workaround needed]
- hand-rolled: [none: disassembly with sna2skool through a scratch wrapper (jdis.py, not named after a standard-library module)]
- scratch: [local: census scripts are specific to this game's plotter addresses] jsw2_*.py, an2.py, an3.py (not kept)

## Technique use
- patch.xor-overlay-keep-ula: used as the design (rev 3); no build yet, so no help/no help yet
- optimise.pattern-cache: used as the design for 292 images; not built yet

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: helped: measured before design (digest and reader list)
- lesson.count-moving-figures-not-plotter-records: helped: draws separated from erases by caller
- lesson.sprite-vs-pattern-limit: helped: 292 distinct images counted before design
- lesson.bound-check-partial-plots-and-hook-site-writes: helped: clip window and row-table overrun found by whole-recording y and column
- lesson.back-buffer-copy-and-sprite-commit-timing: used: commit at the copier's end
- lesson.sprite-slot-follows-figure-not-record-index: helped: the IY census showed the records are not swapped but one figure sits off the 17-byte grid (0x706C)

## Stage log
- 2026-12-14 stage analysis (whole-recording analysis, notes, planned sites): about 3.5 h, 1 round, survey skipped (two 67-minute passes, still running; census and scans used instead).
