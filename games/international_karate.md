# international_karate (48K, karate fighting, two fighters over a scenery backdrop)

Identity (proved by the snapshot's own bytes, 2026-12-13): this is International Karate (System 3, 1985), not IK+ (1987, three fighters). The hi-score screen text is plain ASCII at 0xD588 (TODAYS HISCORES) and 0xD5D8 ('(c) 1985 SYSTEM THREE Software ltd'); no '1987' and no 'IK+' string exists in RAM; every bout, in the recording and in the survey preview, has exactly two fighters. The game never prints its own title, so the name rests on publisher, year and two-fighter karate play. The dump formerly filed as IK+ (ZXDB 2503) was this game (ZXDB 2502), so IK+ still needs its own snapshot and recording.

Techniques: `patch.scratch-redirect`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.tail-restore`, `optimise.pattern-cache`, `detect.gameplay-screen-readers`


## 1.1: the bonus round (2026-12-31)
The flying thing passed through the fighter and the round never ended. Its hit test (0x73D1-0x73D7) adds the two screen bytes where its top line
goes: not 0 = hit. In the original the fighters stand in the screen; ours are sprites. Site 0x73D3 (AND A / INC HL / ADD A,(HL)) CALLs e_hit: the
ink of the fighters on show at those two bytes, from their work areas (0x5B01, 0x5D43: the picture just shown, the test comes right after the frame
routine), is ORed in and the same sum and flags come back. The notes below that call 0x73D8 a transition effect and 0x73D2 a dead read were wrong.
Check: every hit test of the recording against the original's own result, 240 or so made-up places in, round and off the fighters, four broken
builds (1.0 is one). JNext from the start of the first bonus round: the round ends as in the original.

## Next session
Stage: 3 done: full verify PASSED and stamped (21,173 frames, 1,747 composer runs and commits, 77 clears (4 with sprites on show), 1,838,212 sprite pixels compared against the game's own composer, 19 of 19 negative controls caught). Pace: about 65K T per commit at 28 MHz (about 1.8 percent of a 464K T figure frame). Draft PR open; the owner plays the build.
Not covered by the recording: bonus rounds with a third figure, other fighter graphics the picker 0xD8EE/0xD8F6 may select, two-player modes beyond what was played, any scene never reached, pause/menu windows other than the banners seen.
Inferred, not proven: the glyph drawer (0x73D8) is a transition effect; with sprites it shows behind a fighter where it crosses.

## Snapshot and start (0b)
48K, PC 0xD705 in RAM (game code, not a loader snapshot; the BASIC loader already ran). IM 1, DI, I 0x3F, SP 0xFFFB, border 0. PC is the DJNZ ending the title screen's text loop. Plain game.nex boots in simulation; survey warns no proven-safe tail location: 0x7F00-0x7FFF is zero and never touched in all 21,172 frames (candidate).

## Suitability and coverage (stage 0)
Moving figures: yes. Whole-recording survey: GATE OK, every CALL site to the top plot routines reached, no desync. The frame routine 0x6315 has 10 CALL sites, all reached.

## Observations (basis; scope: this recording)
- observed: one figure path. Frame routine 0x6315 (1,747 calls, 7-9 video frames apart, about 464K T each): clears work areas, copies the scenery template 0x9300/0xA400 to the back buffer 0x8000-0x8FFF (screen lines 64-191) and attribute buffer 0x9100, decompresses both fighter images (0x65AC) into work areas 0x5B01 / 0x5D43 (12 bytes x 48 rows, 1 bit per pixel, no mask, byte-aligned), composes them (0x61E1), then LDIRs the buffers to 0x4800 / 0x5900 (0x636A, 0x6375) and runs 0x65D5. All 10 callers (return addresses 0x6CB6 1091, 0x6E0F 456, 0x72E4 53, 0x7850 67, 0x7473/0x7482/0x748F 23 each, 0x78E7 5, 0x73EE 3, 0x73F1 3) pass through this one composer.
- observed: composition is OR without mask (0x6246-0x6247), no XOR. Each non-zero image byte also rewrites the cell attribute in the BUFFER 0x9100 to (old AND 0x78) + [0x61D7] (0x6269-0x626D); [0x61D7] is 0 in all 488,978 uses, so a figure cell becomes black ink on the scenery paper (paper 6 under 67,034 of 67,111 cell events). No second figure colour exists.
- observed: placement. 0x61FE / 0x621C run with HL = top-left byte of the image in the back buffer (screen address + 0x3800): lines 96-136, byte columns 4-20 (all 8-pixel aligned, image 12 bytes wide, so 4+12 <= 32 and 96+48 <= 192 always), 3,327 placements = 1,580 calls with both fighters (flags [0x61E0] = 3) + 167 with fighter 2 only (flags 2). Draw order [0x61D6]: 0 fighter 1 then 2, nonzero 2 then 1. Both are OR-composed with the same ink, so depth cannot show.
- observed: gameplay reads. Screen attribute reads 0x5900-0x5AFF of cells the figures recoloured: 0 in 21,172 frames (readers: copies 0xD3F6 0xD430 0xD71C 0x6F6D 0x6F83, clear 0x6BA4, HUD recolour 0x76A1 0x770A, all on cells figures never touched at that moment). Reads of figure pixels: 3 of 96 (0x73D2 / 0x73D5 in the glyph drawer below: the loaded value is dead, B is restored by 0x691D). Template capture 0x6F5E (4 calls) saw no figure pixels. The attribute shadow is NOT needed.
- observed: a moving glyph, inferred a transition effect (0x73D8 / 0x73DC through 0x691D: 16x8 px, 24 calls, lines 128-144, frames 5460-5700 and 16023-16160) draws straight onto the ULA after the buffer copy; it stays on the ULA and shows behind a sprite (visible difference where it crosses a fighter).
- observed: HUD/text 0x691D (via 0x6BA7, ROM font from 0x3D00) draws straight to the screen; banners (RED WINS THIS ROUND, BONUS ...) are drawn while no composer call runs, so the fighters stay as last drawn. Clears: 0x6B92, 0xD3ED (LDDR fill, 66 calls), 0xD41E (inside 0xD3F9), 0xD70A.
- observed: no interrupt accepted in 21,172 frames; the game runs DI and is CPU paced (the frame is 7-9 video frames; hook time is slowdown). No ED 5F in game code (0x951E is template data).
- observed: work areas 0x5B01-0x5F82 overlap the system variables 0x5C00-0x5CB5 (the key reads at 0xDA05 use them), so the images are valid only from the composer until the next frame's clear 0x62E0.
- unknown: other fighter graphics beyond the poses played; the exact tail location (0x7F00 is only proven untouched); pause/menu windows other than banners.

## Patch plan (STANDARD 4-5)
- Chosen (changed): no scratch redirect and no attribute shadow are needed. The composer already builds each figure alone in its work area, so the two stores are made harmless (OR store, attribute store become CP (HL), same time) and a commit hook reads the work areas. patch.pace-limiter: hooks only add time; keep them below 2 percent of 464K T.
- Rejected: patch.attribute-shadow (zero reads of figure-recoloured attributes, measured). patch.scratch-redirect (the plotter is not shared and the image is already isolated). patch.xor-shadow / xor-overlay (composition is OR into a buffer). patch.pixel-ownership (no reads of figure pixels).
- Colours: both fighters black (palette index of ink 0), as the original; one colour per figure type, so the draw order cannot show.
- DDMA/DMA: the pattern upload is a 1 bit to 4 bit expansion, not a copy: use OTIR to port 0x5B from the converter at 28 MHz; no blitter needed (builder measures with `cost`).

## Lessons
- [local: the figure image is already alone in a work area] International Karate composes both fighters from two private 12x48 byte work areas, so the sprite hook reads them at the frame commit and no plotter redirect is needed.
- [local: a figure attribute write need not mean an attribute reader] The cell recolour goes to a buffer that only the frame copy reads; measure the reads on the screen attribute file before choosing a shadow.
- [kb lesson.follow-a-screen-read-to-its-use] failed (demonstrated): 0x73D2 reads screen pixels and was noted as discarded; the sum goes to B and ends the bonus round (0x72E7)

## Friction
- reuse: [none: the standard survey and probes covered it]
- retries: [none: no attempts lost to a toolkit mistake]
- environment: [none: skoolkit disassembly through a helper script outside the repo (a script named dis.py shadows the standard module)]
- hand-rolled: [none: replay probes written ad hoc for the read and placement census]
- scratch: [none: probe scripts dropped, results in this file]

## Technique use
- patch.scratch-redirect: used: the figure is already alone in a work area, so the composer's two stores became CP (HL) and the sprites read the work areas
- patch.attribute-shadow: corrected: not needed, no reads of figure attributes in the whole recording
- patch.pace-limiter: no help: hooks only add time (about 1.9 percent of a figure frame), nothing to pace
- patch.whole-altrom-image: helped: hooks and the expansion tables fit in the alt ROM free block and scratch RAM
- patch.restore-speed: helped: 28 MHz inside each hook, the caller's speed kept
- optimise.pattern-cache: helped: patterns rebuilt only when a fighter's image pointer or mirror flag changes
- patch.tail-restore: no help: the tail sits at 0x7F00 (start.tail), proven untouched, and the plain build takes it as the tail too

## Lesson use
- lesson.back-buffer-displayed-frame: helped: commit sprites after the visible copy (commit hook at the CALL after the second LDIR)

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.2 h, about 22 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.2 h, about 24 tool calls.
- 2026-12-12 stage 2 (analyst: drawing model, whole-recording read census (no attribute shadow needed), sites table, hook plan): about 1.2 h, about 62 tool calls, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-12 stage 2 (builder: asm hooks, engine with own verify, unit cases, 19 negative controls, detector, profile, record; quick 2000 frames clean): about 2.5 h, about 75 tool calls.
- 2026-12-12 stage 3 (full verify PASSED and stamped, 21,173 frames): about 0.6 h, about 12 tool calls.
