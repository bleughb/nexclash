# Sir Fred (48K, platform adventure, knight in a castle)

Techniques: `patch.xor-overlay-keep-ula`, `optimise.pattern-cache`, `patch.pace-limiter`, `patch.tail-restore`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: beta 1.1 (2026-12-22), the fix for the owner's hardware result (Hardware, Colours below): one fixed colour a figure (hero dark white), 1-pixel lines black, wider gaps see-through, a 1-pixel black outline up/down/left/right only; paintable by figure type. Inputs: sir_fred.z80 (md5 91ae51b6), sir_fred.rzx (md5 09bb6d25, 21576 frames). Owed: the owner's hardware test of this build; B3 (optional); the end sequence's non-XOR writers (frames 21137+).

## Snapshot and start (0b)
48K, PC 0x003A (ROM IM 1 handler), IM 1, DI, SP 0xFFE9, border 0. The snapshot alone gives no start-up tail place (SP in the paged top 16K; the printer buffer 0x5B00 is read before written). `nexclash.py convert GAME.z80 --rzx RECORDING` finds one from the recording's access scan: tail at 0x6147 (128 bytes no instruction read or wrote over the 21576 frames), 0x5B00-0x5BFF kept (116 bytes the game reads there, first 0x5B0C); the plain .nex builds (A1, 2026-12-21). Risk: code the recording never ran could still touch 0x6147-0x61C6.

## Suitability and coverage (stage 0)
Moving figures likely (pixel memory redrawn through 97% of 300 s); GATE: CHECK (2 CALL sites not reached).
- Open call 29716 -> 27786: none. attribute-only: draws no pixels. Disposition: fallback: the call writes colour cells only (0x6C8A has no pixel store); the hooks leave it running as the original, and the sprites take their colour from the cells it writes when a figure appears
- Open call 47287 -> 27786: none. attribute-only: draws no pixels. Disposition: fallback: the same attribute-only writer (no pixel store), left running as the original
- Machine-played calls: 0 (a person's recording sir_fred.rzx; machine search of 765564 frames reached none of the 2)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure plotters 0x80C7 (398k pixel bytes, 142k calls) and 0x8083 (245k bytes), both xor; 0x6CF0 draws 78k bytes; 0x893E 39k bytes; 0x6C8A is an attribute-only writer (24k attr bytes, 6 of 9 call sites reached); ROM 0x0B24 prints text. Clash CLEAR (7.4% of frames). Known code resembles lunar_jetman plotter (0.58).
- inferred: unknown engine, stage 1 (a new engine); several routines draw directly, no back buffer seen.
- unknown: whether the game reads figure cells back as a map; the two unreached attribute calls; frames 15000-21576 of the recording.

## Patch plan (STANDARD 4-5)
- Routine 0x80C7: figure plotter. Evidence: 0x80E2 LD (HL),A
- Routine 0x8083: figure plotter. Evidence: 0x809E LD (HL),A
- Routine 0x8172: back buffer writer. Evidence: 0x8176 LD (HL),A
- Routine 0x84AA: back buffer writer. Evidence: 0x84B3 LDIR
- Routine 0x6CF0: character printer. Evidence: 0x6D05 LD (HL),A
- Routine 0x893E: pixel plotter. Evidence: 0x896A LD (HL),A
- Roles: 0x7FFF draws the hero (Sir Fred), called from 36 places: 0x84AA moves the last frame's 16x24 buffer 0x8436 to 0x8466 and clears 0x8436, 0x80F7 composes the new frame into 0x8436 by XOR from part tables 0xABE0 / 0xA7F8, then 0x8005-0x8055 XORs the new frame on (0x8083, 0x809D) and the old one off (0x80C7, 0x80E1), interleaved, 24 rows each. No mask. The hero is over set scenery pixels in 3878 of 21576 frames. 0x6CF0 prints the room's 8x8 tiles (scenery); 0x893E XORs the rope's points (2653 frames, stays as the original); 0x6C8A writes attributes only. Other users of the screen address routine 0x8056: read in B1 (below).
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x809D XOR (HL), 0x80E1 XOR (HL); design.figures_in_front true: standing answers item b, figures solid and in front). The game's own XOR stores stay, so the ULA screen stays byte for byte the original's (any screen read by the game is unchanged); the hero sprite is solid over every pixel the XOR touched, so the XOR image is never seen. Rejected: patch.xor-shadow (mem.hook_page_slot_free false), patch.attribute-shadow (mem.hook_page_slot_free false), patch.scratch-redirect (no back buffer to redirect: the plotters write the screen), patch.pixel-ownership (deferred: other writers over the hero's bytes, 13331 non-figure stores into hero bytes in the probe, are B1's to classify).
- Defaults for this game (stage 0 plan; B1/B2 widened 1 to every figure of the mover, 4 replaced on 2026-12-22, see Colours): 1 the hero a sprite; 2 scenery (0x6CF0), the 0x893E point line, the HUD, text and attributes stay on the ULA; 3 the figure over all scenery; 5 sprites only while the game's XOR figure is on screen, a room or screen clear hides them.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Player colour: dark white
- Effects in this game: the 0x893E point line (rope) and any flash stay as the original (standing answer item a).
- Figure outline: shape: the hero has no mask (0x809D and 0x80E1 XOR the graphic only), so the solid shape (the figure and the pixels it encloses) gets a 1-pixel outline: the pixels outside it directly above, below, left or right of it, never diagonal, in one fixed colour (black; Colours below; the 2026-12-21 build used every 8 neighbours and the paper of each cell, the owner's "too thick"); on by default with the shared `No figure outlines` NXC option (figoutline.toggle, main since #670) giving the build without it.
- See-through: no: the XOR shows scenery inside the hero's shape and inverts it (3878 frames), the XOR-broken look; the owner's recorded words on the XOR figures of B.C. Bill (2026-12-21, "default shouldnt be see through") and standing answer item b make the hero solid inside his shape, front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Risk (A1; B1 replaced the tail: see B1 findings): the start-up tail at 0x6147 is proven only by the recording; the hero's XOR stays on the ULA, so a sprite that is one frame late shows the XOR image for that frame (the verify compares the sprite position with the 0x8496 record at each 0x7FFF call).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-21 186 unknown of 433 divergence(s); first: divergence at pass 2, frame 108 not proven timing or fault: the game at 0x8055 read 0xFFFA: build 38, original 82 (last written by game code at 0x5F35: the chain goes back further) (after an interrupt was taken inside a hook call (hook 0x8017): the original gets it as many T after the site, at most 
- Look: agent-judged 2026-12-21, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-21, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Look moment 1: same room; the knight sits on the grass at the right after his fall, dark white all over (the original's is yellow, cyan and green by cell), his outline one black pixel, seen on the grass; nothing left behind
- Look moment 2: same room; the knight stands at the rock wall, dark white, whole, legs see-through, one black pixel under his feet; the snake on the grass a step further on; flowers, rope and moon as the original's
- Look moment 3: same room; the knight dark white and solid, no thick border; the flower behind him no longer lends him its colour; nothing left behind
- Look moment 4: same room; the knight dark white and solid against the rock, one-pixel outline; scenery and power bar as the original's

## B1 findings (build, 2026-12-21)
- The hero is not the only moving figure. The rows 0x8083/0x80C7 belong to a shared XOR mover at 0x8017 (local.mover.entry): 22 CALL sites (0x6287 ... 0xEDC0) and 0x7FFF falling into it. Over the whole recording it runs 12467 times, at most 5 a frame, about 20 graphics (the hero 0x8436 in 3913 calls). Main set: graphic DE at HL (L = x pixel, H = y line), C rows of 2 bytes; alternate set: DE', HL', C'. Either side may have 0 rows. With C' = 0 the same image drawn again erases it (callers 0x70DD, 0x7138).
- Toggle model (lesson.xor-overlay-needs-no-state): each side is keyed by (place, rows, image bytes). A side whose key is shown takes that figure out; any other side puts one in. Whole recording: 5873 erases of a shown key, 3258 redraws that cancel, 232 same image at the same place (no change), 9 erases of a key not shown (caller 0x9DA6: the XOR makes them appear).
- Room clear: 0x73F7 (LD HL,attributes, clears the play-area colours; called from the room setup 0x7236 and from 0x6603) comes before every room draw, and the room draw overwrites figures without the mover. Without a reset there, up to 46 shown keys built up; with the reset the most shown at once is 5. B1 hooks it (local.room.clear): every sprite hidden and the list emptied.
- The 13,331 non-figure stores on the hero's bytes found in A1: the mover's 2-byte path (0x8075/0x80B9 for shift 14, stores 0x8079/0x807D and 0x80BD/0x80C1), which the A1 probe missed; the room tiles 0x6CF0 (overwrite, after the clear); and the XOR writers 0x65E9 (8x8, 5532 stores), the rope 0x896A/0x8972 (5450) and 0x9C52/0x9C57 (16x8, 60). XOR keeps each figure's layer exact. Not XOR: 0x6759 (AND mask, 8x8 at 0x6757, 102 stores at frame 10570), the ROM PLOT/DRAW 0x2303 (365 stores from frame 21137) and ROM print 0x0BBC (16 stores at frame 21422, the end sequence). Where these overlap a shown figure, the sprite stays the figure's last image (listed for B2's whole run).
- The 15 other users of 0x8056: 0x65DE, 0xE7BF, 0xA04F, 0x9C3F are 8x8 / 16x8 XOR writers; 0x664A, 0x66A3, 0x66DF, 0x6789, 0x6C97, 0x9B82, 0xE653, 0xE7FF go on to the colour cells 0x9ACB; 0x762C only takes the address; 0x6A61 (map table), 0x9B9B (colour writer), 0x66F6 (random colours), 0x6736 (AND-mask tiles) read in B2, none draws a figure.
- Start-up tail: the build uses the alt ROM tail restore (card patch.tail-restore, 53 bytes at 0x5B00 put back before the game starts), so the 0x6147 risk is gone; no game RAM holds hook code or state (alt ROM image 1 and Next page 25).

## Verify (B2)
- Printer buffer (B2 fix): the game keeps code at 0x5B00-0x5BFF (CALL 0x5B1F); a NEXLOAD boot leaves the printer buffer (lesson.nexload-printer-buffer) and the build ran into the ROM's NEW within 2 frames. B2 builds with keep_printer_buffer and boot-checks every output both ways. B1's tail-only boot check (nexload=False) could not see it.
- Depth (B2 fix): the latest draw in front: a figure the mover draws again where it is (no pixel changes) moves to the end of the list and is repainted. Over 20000 frames: 228 such calls, 164 moved a figure. Verify: the hooks' list against the model's draw order after every hook; negative neg_front caught.
- R (B2 fix): B1 compared every register but R; the snapshot holds 8 LD A,R and R differed at the mover's return. save reads R, the hand-ons set it from that plus a constant per path; the verify compares R at every hook return; negative neg_r caught.
- Stack (B2 fix): B1 CALLed the mover body, so SP inside the body was 2 lower than the original's. B2 jumps to the body with mv_back in the caller's return slot (lesson.hook-body-on-game-stack) and puts the caller back there.
- Divergence check (1500 frames, held X, final build): 439 divergences, 243 timing (keyboard byte 0x5C02), 196 unknown (advisory, not gating): R after an interrupt taken inside the mover hook; strict-window pace 1.002. Tool fix: the check counted the state page's code (slot 6, 0xCC00 up) as game code (lesson.hook-page-code-is-hook-code; page 16 and above is hook code).
- Risk (hardware): an interrupt inside a hook runs the ROM handler between save's LD A,R and the hand-on's LD R,A, so R misses its M1s for that call: the game's next random numbers differ; no player-visible rule depends on the exact value.
- Owner (2026-12-21, unpark): "unpark sir fred, ensure speed is higher, 0.973 is too low". Both changes below; B2 check passed after them.
- Speed (B2, owner's words): the mover body (26 % of the busy time) ran at 3.5 MHz after the hook. Now e_mv reads the caller's speed, goes to 28 MHz, opens a pace window (LEAN) round the hook and the body; mv_back waits to the original's T for that call, then puts the speed back last. The target is a closed form of the two sides (rows, x shift, character-row crossings, shared rows), checked against the original's T on 20000 random sides and exact on 1477 of 1728 replayed calls; overruns go to the debt. Pace: 0.973 to 1.002 (strict windows); passes 1096 against 1094 (X held, 1500 frames).
- Verify of the window: the verify's line registers follow the hook's own time (a 28 MHz T counts 1/8): mean added 117 T at 28 MHz a call. Every hook leaves NextReg 7 selected (negative neg_sel caught).
- Non-XOR writers over figures: 0x6759 (AND mask, frame 10570): the sprite keeps the figure's last image until the mover takes it out; ROM PLOT/DRAW and print from frame 21137 (the end sequence, B3's window).
- Blitter evaluation: 12.6 pattern bytes and 26.8 attribute bytes a frame, made pixel by pixel: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none.
- Pace start: 60-90:0
- Pace keys: X
- Pace pass: 0x5E3C
- Pace pass why: 0x5E3C runs once each pass of the main loop (called at 0xEA0B; 3004 passes in 3000 frames with X held). The earlier pass 0x7FFF (the hero's draw) runs only while he moves, so the emulator meter, which presses its keys by the pass count, never started.
- Pace, emulator (this build, 900 passes, X in random play): whole run 0.28 % faster than the original, busy third 3 % faster, quiet third 7 % slower (new figure images built there); simulator over 3000 frames 1.003.
- Default 1: met: every figure the shared mover 0x8017 draws (22 CALL sites and 0x7FFF falling in) is a sprite set, keyed by place, rows and image; verify: the sprite layer against the toggle model after every mover call and room clear (cells with an uncovered figure pixel: 0).
- Default 2: met: only the mover entry and the room clear are hooked (docs/sites/sir_fred.json); the room tiles 0x6CF0, the rope 0x893E, the colour writer 0x6C8A, the HUD and ROM text are unpatched, and the verify compares RAM and ports at every hook: the ULA stays the original's byte for byte.
- Default 3: met: depth is the draw order: a later draw takes higher sprites (sprite 127 on top), and a figure drawn again where it is comes to the front (B2); verify: the hooks' list order against the model's draw order after every hook; negative neg_front caught.
- Default 4: met: one fixed colour a figure, never read from the screen (Colours): the hero dark white (palette offset 7), every other graphic the colour of nexclash/sir_fred.py GFX_COLOURS; the pixels a figure encloses in LINE_INK, the 1-pixel outline (up, down, left, right) in OUTL_INK (both black, asm/sir_fred_hooks.asm); verify: sprite colours and indexes against the model per pixel, the hooks' colour per graphic constant over the run and the hero's 7; negatives neg_col, neg_diag and neg_thick caught.
- Default 5: met: the room clear 0x73F7 (before every room and screen draw) hides every sprite (hook label hide_sprites: the paint of an empty list writes every shown sprite hidden) and empties the list; a sprite exists only while the game's XOR figure is on the screen, so menus and messages drawn after a clear show none, and a screen the game leaves standing (its XOR figures still drawn) keeps them as the original does; negative neg_clr caught.

## Hardware
- 2026-12-22, owner, after playing the beta on a real Next (shown_on hardware): "Sir Fred , main character changes colours, fix the rule that allowed this please AND the border is too thick." A hardware result, not a look line.
- Why: B1 took each figure's ink from the colour cell under its middle when it appeared, so the hero took the colour of the cell he stood in (3028 of his appearances bright yellow, the rest 8 other colours); the outline was every 8 neighbours (diagonals included) in each cell's paper.

## Colours (2026-12-22, owner's rule after the hardware test)
- Hero: body (his own pixels) dark white, palette offset 7 (not BRIGHT), both graphics (local.hero.frame, local.hero.old): nexclash/sir_fred.py HERO_COLOUR. Lines (a gap with his pixels on both sides, left-right or up-down) black: the asm's LINE_INK. Wider gaps (between the legs) see-through (owner: "The area between the legs should be see through! it's a person.").
- Other figures: one colour per graphic, its cells' most common colour over the whole recording: 9 (local.gfx.f02, f03), 10 (f04), 12 (f09, f10, f15, f19), 11 (f17, f21), 15 (f18, f22), 14 for the rest and any graphic not listed. The 0xB9xx / 0xF1xx graphics showed one colour each at 99-100 % (the game's own item colours); no routine writes a figure's colour while it moves. Set in nexclash/sir_fred.py GFX_COLOURS (sites local.gfx.f01-f22); the hooks read table COLT (fcol) by the graphic address the game hands the mover.
- Outline: black (OUTL_INK, asm/sir_fred_hooks.asm), contrast to the dark white hero over red rock and green grass; 1 pixel, only pixels directly above, below, left or right of the figure and its lines, so it also runs round the inside edge of a wide gap.
- Body and gaps: the opaque pixels of all 132 images the mover drew over the recording agree with the shared body mask (nexclash/figmask: no gap filled, no body pixel open).
- Painting: `python nexclash.py recolour` with a colours json gives a figure type another fixed colour (keys hero, other, f01-f22; one palette offset 1-15 a figure): it rewrites COLT only (Next bank 12), so the replay's proof holds. Not built: a pattern of several colours inside one figure (the patterns are made at run time from the game's images; the place for it is cget's cache miss). Scenery: the screen's colour cells (scenerypaint.ula_map).
- Verify: model index 1 body in the graphic's colour, 2 lines, 3 outline; the hooks' list (graphic address kept per entry) after every hook: one palette offset per graphic over the run, 7 for the hero. Negatives neg_col (colour from R), neg_diag (a diagonal outline pixel), neg_thick (a 2-pixel outline): caught.
- Attribute squares: the sprites carry every figure's colour; the ULA cells keep the game's attributes under them (the verify keeps the ULA byte for byte). At the look moments the cells around items hold no scenery pixels in another colour (black paper; checked on the pictures).

## Lessons
- [none: nothing failed at A0, survey and machine search ran once] failed: none
- [none: nothing new beyond the survey's shared lessons] worked: none
- [kb lesson.every-path-to-the-plotter] failed (A1): one figure assumed from one record: the plotter rows are a shared mover with 22 callers; census the callers and graphics before naming the figures
- [kb lesson.xor-toggle-reset-at-room-clear] worked (B1): a content-keyed toggle list (place, rows, image) follows every XOR draw, erase and cancel of a shared mover exactly, with a reset at the room clear
- [kb lesson.nexload-boot-check] failed (B1, found at B2): the build's boot check ran without NEXLOAD's printer buffer, so a game with code at 0x5B00-0x5BFF crashed only in the pace dry run; boot every output both ways and keep the printer buffer
- [kb lesson.unit-case-state-keeps-build-code] failed (B1, found at B2): unit cases started from a copy of the replay's hook page, which holds the hook code too, so a negative in that code was never run there; copy the state, then put the build's own code back
- [kb lesson.xor-redraw-in-place-to-front] worked (B2): a shared XOR mover that draws a figure again where it is (both sides the same) is still the latest draw: move it to the front of the list
- [kb lesson.ld-a-r-means-preserve-r] failed (B1, found at B2): B1 compared every register but R on the notes' word that the game never reads R; the snapshot holds 8 LD A,R: count them before leaving R out
- [kb lesson.hook-body-on-game-stack] worked (B2): CALLing the game's routine body from the hook left SP 2 lower inside it; the caller's return slot holding the hook's post-work address keeps SP the original's
- [kb lesson.hook-page-code-is-hook-code] failed (tool, B2): the divergence check treated the state page's code as game code, so interrupts there read as R faults; page 16 and above is now hook code
- [kb lesson.cell-sampled-colours-flicker] failed then worked (B2 redo, hardware): the colour of the cell under the figure made the hero change colour on a real Next; one colour per graphic from a table (the hero dark white) fixed it
- [kb lesson.outline-4-neighbour-of-solid-shape] failed then worked (B2 redo, hardware): the 8-neighbour ring, in each cell's paper, was too thick; the 4-neighbour ring of the figure and its 1-pixel lines gives no diagonal outline pixel and leaves gaps between the legs see-through
- [local: fixed on main by #730/#737, the branch takes main's bulkmode.py] failed (tool, B2): mask_holes took touching figures as one and read the gap they enclose together as a see-through hole; figures are now split by palette offset (main replaced it 2026-12-22 by per-sprite figures, #730/#737; the branch takes main's)
- [card patch.pace-limiter §Use / do not use] worked (B2): the game's own routine body inside the window at 28 MHz with a per-call exact target took the pace from 0.973 to 1.002; the card now says so (lesson.exact-time-waits evidence)
- [kb lesson.verify-pace-line-from-hook-time] failed then worked (B2): a verify that gives the line registers a fixed value or a step per reading runs the pace wait wrong; the line from the hook's own time at its clock works
- [kb lesson.savebin-after-each-block] failed (B2): the page code saved at the file's end held the setup's bytes where the two blocks share addresses

## Friction
- reuse: [none: only the alt-ROM stateless layout of an earlier XOR engine, no addresses or logic]
- retries: [kb lesson.savebin-after-each-block] no counted attempt lost to it (a probe found it); toolkit-gap: one counted attempt lost to the generated views left stale after the record was remade (mkrecord says so; run `python -m nexclash.records views` before `check`)
- environment: [kb lesson.nexload-boot-check] the engine's boot check (tailplace.boot_check, default without NEXLOAD's printer buffer) passed B1's build; only the pace dry run's NEXLOAD boot showed the crash; also [kb lesson.hook-page-code-is-hook-code] pacerun and the divergence check counted only code below 0x4000 as hook code (fixed in this change)
- hand-rolled: [none: a throwaway recording probe listed the mover's callers, sides and graphics; not kept]
- scratch: [none: probe scripts kept in the run folder, not in the repo]

## Technique use
- patch.xor-overlay-keep-ula: used (B1): the game's XOR stays on the ULA, solid sprites cover it
- patch.tail-restore: used (B1): the start-up tail at 0x5B00 put back from the alt ROM
- patch.pace-limiter: helped (B2): a LEAN window round the hook and the game's body, waited to the original's exact time a call
- patch.restore-speed: used (B2): the caller's speed read first and put back last; never a constant on exit

## Lesson use
- lesson.xor-overlay-needs-no-state: helped: the toggle model keyed by content
- lesson.screen-writers-beyond-the-recording: used: the 15 unrun users of 0x8056 read
- lesson.exact-time-waits: helped: the body's T per call from its parameters, not a K ratio
- lesson.mask-surround-paper-census: helped: the paper changes by cell under one figure

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (bulk, standing answers): checkout moved to current main, design rewritten to the solid-figure defaults, plain .nex built with the recording's tail place.
- 2026-12-21 B1 (bulk): engine sir_fred: mover hook 0x8017 (every XOR figure a sprite) and room-clear hook 0x73F7; outline option; quick window verified, 7 of 7 negative controls caught.
- 2026-12-21 B2 (bulk): printer buffer kept after NEXLOAD, draw-order depth, cheaper pattern build, unit cases run the build's page code, R put back, the mover body on the game's own stack, hook pages counted as hook code by the pace tools; quick windows 2000 and 20000 verified; parked on the look (item c: outline colour per cell) after 2 counted attempts.
- 2026-12-21 stage B2 (unparked by the owner: outline per colour cell, the mover body at 28 MHz in a pace window (0.973 to 1.002), mask_holes per figure colour): 2 user rounds, 1 retry (toolkit-gap), survey skipped: bulk beta; the look is agent-judged.
- 2026-12-22 B2 redone after the owner's hardware result: fixed colour per graphic, 4-neighbour outline, open gaps, painting by figure type; main (#758-#778) merged.
