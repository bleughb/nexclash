# RESUME T004 el_misterio_del_nilo (written by the coordinator from the first agent's hand-back, 2026-12-12)

First agent ran out of context during analysis (it read too much disassembly at once). Nothing committed or pushed, no PR, no verify.
Do NOT read all.skool whole: grep / read only the address ranges named below.

## State on disk
- Clone: this folder, branch add-el_misterio_del_nilo from origin/main d8f5bab2. games/el_misterio_del_nilo.md = stage-0/1 notes, unchanged.
- Scratch: ../ag_conv_el_misterio_del_nilo_scratch: game.z80, all.skool (disassembly 0x5D00-0xFFFF), probes p1.py, p2.py.
- p2.py = whole-recording census at 0x6850, 0x67C0, 0x682C (C simulator), started in background 18:46, output p2.log (prints only at the end).
  Not confirmed alive. Check the log / process before anything else; do not start a second copy while one runs.

## Facts found (measured unless marked)
- Real recording length: 77,715 frames (NOT 5,001). Write 77,715 into notes and record from the start.
- Composer = dirty-rectangle window renderer. Window params 0x6A61-0x6A64: x0 (cells), y0 (pixels), w (cells), h (pixels). Buffer 0xF900-0xFAFF (max 512 bytes).
- Tile map 0xFB00, 32 columns of 2 bytes, row stride 0x40. Map entry bit 7 set = foreground tile, drawn in a second pass.
- Object table from 0x6990, 13-byte records. Window loop 0x66D8-0x676C builds the window as a union of object rectangles.
- Figure list = stack of record pointers popped from SP, from 0x6795/0x682C. Per record: IX+1 x (cells), IX+2 y (pixels), IX+5 columns, IX+6 rows,
  IX+7/8 -> mask/graphic byte pairs, mask first (pair order from code, NOT yet checked against output).
- Screen position x*8, y. Copier 0x68AD-0x68EE copies the window to the screen.
- Depth: a figure drawn while (0x698F)==0 sits behind foreground tiles; the game sets (0x698F)=1 after the foreground pass (0x6A84-0x68AA).
- 0x9377 is a self-timing delay loop: hook time slows the game, pace correction will be needed.

## Design chosen (closest reference: uridium_plus; reference only, never copy wholesale)
- Composer store at 0x6896: LD (HL),A -> CP (HL) (same timing), so the buffer holds scenery only.
- Capture each record: replace the CALL at 0x6850 with a hook that calls 0x6A84 then reads IX.
- Patterns from the mask/graphic pairs (ink only, or ink + black silhouette).
- Mask out sprite cells under foreground tiles when the figure is behind them.
- Sprites persist per object: remove sprites overlapping the redrawn window that were not redrawn; clear all on room redraw (0x61B9 caller) and screen clear.
- Note: the stage-1 notes name scratch-redirect and pace-limiter cards; this design is NOT scratch-redirect.

## Still to do
p2.log results (window sizes, figure counts, record fields, do figures stay inside the window); sites table + detector; hooks asm; engine + verify module;
record; stage inputs under ref2/reference/el_misterio_del_nilo; stage_close per stage; short-range verify, then ONE full verify in background;
merge origin/main; checks; PR.

## Progress (agent 2, 2026-12-12)
- p2 census done (p2.log). Figures: records at 0x6990+13k (slots 0-7 small 4-16 lines; 8-10 explorers 24-32 lines, 2-3 cols; 11-15 others 16-32 lines). Max 3 cols x 32 lines, max 8 figures/frame, window max 14 cells x 96 px.
- docs/sites/el_misterio_del_nilo.json written (generator in scratch mk_sites.py). Design now: sites figure.call 0x6850, composer.store 0x6896, window.start 0x67C0, copier.exit 0x68EE, room.call1/2 (0x5D08/0xBEAD).
- Layout: alt ROM entries at 0x386E, state page (8K page 21) mapped at SLOT 0 (nextreg 0x50; this game uses 0x6000-0x7FFF), per-sprite owner/figure table, pattern idx = sprite idx, commit at copier exit.
- RULE CHANGE (coordinator): do NOT merge origin/main, do NOT run `selftest.py --affected`, do NOT commit other games' stamps. Finish = full verify PASSED+stamped for own game, pre-PR checks on own files, branch pushed, DRAFT PR open, report.
- engine+asm+sites+profile+detector+registry done; quick verify 300 frames PASSES (q.py in scratch). Next: record via tools/mkrecord.py, stage_close stages, selftest quick, full verify in background.
- record written (order 413), q.py quick passes; running nexclash auto --quick 2000 (scratch/auto.log) to check units+negatives; then selftest quick, stage_close, full verify background
- tail: converter's default tail is read before written (rom_paths MISMATCH). Running scan.log (full rec) on untouched spans 0x7C1E-0x8180 etc; pick a zero span untouched whole recording -> set Patch.tail_addr, drop restore code in engine (revert to plain tail_addr).
- tail site start.tail 0x75B8 (zero span) pending scan.log confirm; sites table value-kinds fixed; unit room-case fixed
- STATE at hand-back: engine, asm, sites, profile, detector, registry row, record (order 413) all in place. Quick verify 300 and 2000 frames: figure/window/commit events pass; room unit cases fixed (re-run needed). OPEN: start-up tail. Converter default tail fails rom_paths (game reads 0x5C8F.. before writing). Chosen candidate start.tail 0x75B8 (1353 zero bytes, untouched first 5000 frames); full-recording scan in scratch/scan.log (finished when it has a line 'done') must confirm untouched, else pick another span. Then: rerun `python nexclash.py auto --no-nxc ... --quick 2000` (scratch/auto.log method), regenerate record (tools/mkrecord.py with scratch/spec.json), stage_close stages, selftest --verify --stamp full in background, pre-PR checks, push, DRAFT PR. Measured hook overhead about 5 percent of game time. NOT merged with main, no --affected (coordinator rule).
