# dragontorc (48K, Hewson's Dragontorc: top-down wizard adventure, scenery and figures drawn by one plotter)

Techniques: `patch.pixel-ownership`, `patch.scratch-redirect`, `patch.restore-speed`

## Next session
Stage: 5 (converted and verified on the recording; PR open). Engine `dragontorc`, hooks asm/dragontorc_hooks.asm, sites docs/sites/dragontorc.json.
Owed: hardware test; colour sheet and recolour; canary replays; everything under "Not covered".
Start with: a recording that reaches the special screen (D614), the rising object (E4A3) and the soul's end (E9A5).

## Snapshot and start (0b)
48K, PC 0xE58B in RAM (game running, not a loader snapshot), IM 1 with DI, I 0x3F, SP 0x613E, border 0. BASIC remnants only (USR 24900/24925 loader lines). Plain game.nex: simulated boot OK, tail at 0x5B00 (survey). loader_snapshot false.

## Suitability and coverage (stage 0)
Moving figures: yes (pixel memory redrawn through 95% of the analysed time; preview shows a wizard, servants and objects over forest scenery). Recording is a human recording. GATE: CHECK, 3 unreached CALL sites in code that ran: 0xD675 (a caller of 0xDC0B, a panel/HUD-area plotter at y 144-187), 0xD5E2 (a caller of 0xE17A, the full play-area plot at y 16-127: possibly a figure or scene plotter), 0xC280 (caller of 0xE2CF, a small HUD plotter). No desync WARNING. Exit met: yes by the brief's rule only if the unreached sites are non-figure; 0xD5E2 feeds a play-area plotter, so treat as not proven and ask for a recording reaching it; stage0_exit_met recorded false.

## Observations (basis; scope: this recording)
- observed: 0xD896 writes 90% of pixel bytes (1.55M of 1.72M), median 22998 T per call, 65% of all frame time at 1501 frames; busiest frame 11 calls.
- observed: 0xD896 is a list-driven masked plotter: mode byte at 0xEAA8 (1 = OR the shape into the screen at 0xD945/0xD949, 0 = erase with CPL-AND at 0xD93A/0xD93F). Called from 0xCE22 and 0xCE6D (erase then draw per object), 0xD7A3, 0xD06B. Reads shape data from 0xEA80-0xEABF and 0xF200-0xF23F.
- observed: attribute writer 0xE3F6 (cell colour, 20541 bytes, 1841 calls) is called right after each draw at 0xCE2C and 0xCEAA; no pixels. Colour is set per 8x8 cell, so the game has cell colour clash.
- observed: interrupts never accepted in 5001 frames (DI throughout); no frame sync, hook time slows the game. Game does not read R.
- observed: other plotters 0xE17A (full 224x112 area, 9 calls, 28224 bytes, a scene wipe or room draw), 0xDC0B (panel, 14 calls), 0xE2CF (HUD bits), 0xDA9C (2063 calls into y 100-127, text/scroll window).
- inferred: the erase mode clears the shape bits only, so the scenery under a figure is lost until a redraw; the scene is rebuilt by a painter-order object list, scenery trees and figures alike through 0xD896.
- unknown: which objects in the list are figures vs scenery; whether gameplay reads screen pixels; XOR, back buffer and attribute-painting predicates; free hook memory slot.

## Patch plan (STANDARD 4-5)
- Chosen: `patch.pixel-ownership` (deferred: needs scan of non-plotter writers on 0x4000-0x57FF; design.no_figure_clash to ask; to probe in stage 2).
- Chosen: `patch.ink-rectangle-sprites` (deferred: render.paints_figure_attributes, sprite.working_set_fits to probe in stage 2; the game colours by cell, which fits only if the owner accepts cell colour).
- Chosen: `patch.scratch-redirect` (deferred: back-buffer predicate unknown, entry redirectable unknown; the single plotter 0xD896 makes a call-target redirect plausible, to probe).
- Rejected: `patch.preserve-r` (excluded by the survey: game does not read R).
- Rejected: `patch.xor-shadow`, `patch.xor-overlay-keep-ula` (untested; drawing is OR/erase, not XOR, observed in the disassembly).
- DDMA: evaluate per docs/DDMA.md at stage 2 hook costing (blitter preferred, no-blitter option).

## Feasibility (3d, summary)
Pacing: no interrupts, no sync, so the pace is the CPU loop; the draw is 65% of frame time, which leaves little room: a hook must cost less than the original draw or the game slows (card detect.pacing-structure; not yet measured beyond the cost row). Scenery and figures share one plotter, so separating figures needs per-object classification from the list at 0xEA80 / 0xF200: unknown. Stage 2 must probe first: callers of 0xD896 and what the object records identify, pixel readers, free memory. Difficulty 4: one plotter but heavy shared scenery, no frame sync, several other plotters, unreached caller. Owner may skip it if cell-level colour is the only clash.

## Design question (stage 1)
Answered by the owner (2026-12-10): every moving figure a sprite from every caller; scenery, HUD, score, text stay ULA;
depth by the game's own rule; one colour per figure type, listed in the PR; layers off under menus and windows.

## Facts (stage 2, proven on this recording)
- Plotter `plotter.entry`: HL = a slot holding a graphic address; graphic = parts; part = dx (signed), dy, rows, row bytes
  (8 px, shifted into two columns). x = (local.var.x) word + dx, part skipped if high byte not 0 or low >= 232;
  columns written only 2..29; y = (local.var.y) + dy, >= 112 clipped from the top; stops at row 128. Mode 1 ORs, 0 ANDs NOT.
- Its registers and variables never depend on the screen; the game reads screen pixels only in its read-modify-write.
- Object list: types 1, 2, 6, 7 are trees (slots below 0x97D0); types 3, 4 are figures (slots 0x97D9-0x98FF). Every
  figure slot is at or above `local.slots.figures` (0x97D0), every tree slot below: one test at the call sites.
- 16 CALLs of the plotter. Hooked (12, may plot a figure): objects erase/draw, Maroc erase/draw, disc, bolt draw/erase,
  rise erase/draw, soul erase/draw/end. Left alone: the drips (`local.call.drips`, top-edge scenery) and three
  copies at D614/D624/D62F (a special screen after D78B, not reached).
- Cell painter `attr.writer`: only for figure types; its two stores skipped by JPs (figures carry their own colour).
- `screen.clear` clears the play area on a room change (callers C1C4, C1DD reached; D5E2 not).
- Snapshot at the title tune with no figures shown, so the plane and Layer 2 start empty and transparent.

## Design (stage 2)
- Figure plots run the game's own plotter with MMU slot 2 paged to a 1-bit figure plane (ULA layout), then the
  changed bits (plane vs a shown copy) go to Layer 2 at 28 MHz: colour or transparent. Overlaps between figures
  and erases follow the game exactly; the ULA keeps only scenery. Hooks in the alt ROM, stateless.
- Depth: the original ORs everything (no occlusion). Layer 2 is above the ULA and transparent off figure pixels:
  trees show through a figure's gaps, a figure pixel is in front of a tree pixel. Differences: a figure's erase
  no longer cuts holes in trees, a tree's erase no longer cuts a figure; figure cells keep the scenery's colour.
- Colours (one per kind, Layer 2 RRRGGGBB): Maroc white FF; projected soul, disc, bolt bright cyan 1F; orb and
  servant (archer) bright magenta E7; question mark, shield, goblin bright green 1C; fire bright red E0; sparks
  bright yellow FC; any other figure slot white.
- Pace: a figure plot costs the original's time plus the conversion at 28 MHz (measured in the verify line).
- DDMA: the conversion writes scattered pixels (no run to copy) and the clear is one LDIR per page: not used.

## Not covered (not in the recording)
- the special screen plots D614/D624/D62F (left on the ULA, unchecked); the play-area clear's caller D5E2; panel
  caller D675 and HUD caller C280 (ULA, untouched); game over, pause, message windows over the play area.
- reached only in the full recording's later part: the rising object (E4A3/E4CE, 144 each) and the soul's end
  (E9A5, 398); verified there and by unit cases.

## Results
- Replay IDENTICAL, one human recording, 505,602 frames: 3,721,598 hook events (578,301 figure plots, 1,317,176
  scenery plots, 1,160 clears, 1,824,961 skipped cell-colour stores), 40,949,935 pixels to Layer 2.
- Unit cases: 2,304 plot cases (every CALL site, slot boundary, clipping edges, both modes, four speeds) and 4
  clear cases ok. Negatives: 8 of 8 broken builds caught.
- Pace: hooks add 2,389,563,917 T at 3.5 MHz over the recording (34,191 frames on 505,602: about 6.8% slower,
  no frame sync to absorb it). Not limited; owed: a pace check on hardware.
- Full verify takes about 3 hours (one core).

## Lessons
- [local: shared plotter draws scenery and figures with a mode byte, game specific] One list-driven plotter draws trees and figures alike, with an erase/draw mode byte; the slot address (HL) tells them apart.
- [local: interrupts off throughout this recording] No interrupt in 5001 frames; hook time becomes game time.
- [local: fits this plotter only so far; a card would need a second game] Paging MMU slot 2 to a 1-bit plane lets the game's own plotter draw figures off screen; diffing against a shown copy gives the Layer 2 pixels, with erases and overlaps exact.
- [local: verifier detail of this engine; the template already lists negatives per site] The first verifier stopped only at applied sites, so a dropped site passed the replay.

## Friction
- reuse: [local: alt ROM page, patch apply and replay hooks follow the finders_keepers engine's pattern]
- retries: [local: 1 verifier-mistake: the replay stopped only at applied sites and missed two negatives]
- environment: [local: a failed scripted write truncated the notes file once; recopied]
- hand-rolled: [local: memory and NextReg models for the plane and Layer 2 (hooklib has no Layer 2 or MMU model)]
- scratch: [local: probe scripts for plotter calls, graphics and screen readers outside the repo]

## Technique use
- patch.pixel-ownership: used: figure pixels owned by Layer 2, decided by slot address
- patch.ink-rectangle-sprites: no help: the figures went to Layer 2 (pixel-exact overlaps and erases), not hardware sprites
- patch.scratch-redirect: used: the game's own plotter redirected by MMU slot 2 into a figure plane

## Lesson use
- [none: read the card list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 18 tool calls.
- 2026-12-10 stage 2 (sites, detector, hooks, engine, quick verify + negatives): 1 retry (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-11 stage 3 (record, affected rebuild stamps, static checks): about 0.5 h, about 30 tool calls.
- 2026-12-11 stage 4 (full verify 505,602 frames PASSED, stamped): about 3 h, about 15 tool calls.
