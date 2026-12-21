# Sir Fred (48K, platform adventure, knight in a castle)

Techniques: `patch.xor-overlay-keep-ula`, `optimise.pattern-cache`, `patch.pace-limiter`, `patch.tail-restore`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 (verifier, bulk) passed 2026-12-21 after the owner unparked it: the outline in the paper of each colour cell under it, the mover body at 28 MHz inside a pace window (strict-window pace 1.002), depth the latest draw in front, the printer buffer put back after NEXLOAD, R put back, the mover body on the game's own stack; B3 (whole recording, optional) next, gated on the owner's look. Inputs: sir_fred.z80 (md5 91ae51b6), sir_fred.rzx (md5 09bb6d25, 21576 frames, first 15000 surveyed), TZX 53a61596. Start with: the Verify (B2) section; owed: the owner's look (B2's look is agent-judged), the non-XOR writers of the end sequence (frames 21137+, B3's window).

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
- Roles: 0x7FFF draws the hero (Sir Fred) and is called from 36 places (0x5BE8 ... 0xF110, one JP at 0x8E8D): 0x84AA moves the last frame's 16x24 graphic buffer 0x8436 to 0x8466 (0x84B3 LDIR, 48 bytes) and clears 0x8436, 0x80F7 composes the new frame into 0x8436 from part tables 0xABE0 (index 0x849D) and 0xA7F8 (index 0x84A0) by XOR (0x8172: 0x8175 XOR (HL) / 0x8176 LD (HL),A), then 0x8005-0x8055 walks both frames row by row: the new graphic at (0x8496) through 0x8083 (one row, 2 bytes shifted into 3 by self-modified ADD HL,HL count at 0x808C; 0x809D XOR (HL) / 0x809E LD (HL),A) and the old one at (0x8498) through 0x80C7 (shift at 0x80D0; 0x80E1 XOR (HL) / 0x80E2 LD (HL),A): the new frame is XORed on and the old one XORed off, interleaved, 24 rows each (C = 24). No mask: the hero's empty pixels show the screen behind. A probe over the whole recording (a hero XOR layer kept from these six stores) finds the hero over set scenery pixels in 3878 of 21576 frames (91432 pixels inverted by the XOR). 0x6CF0 prints 8x8 tiles by overwrite (0x6D05, optional mirror 0x6D11) from the room builder (0x6A42): 742 frames of the recording, 100-180 bytes a frame (room drawing); scenery. 0x893E XORs two single pixels per point (0x8967 SET n,A self-modified, 0x8969 XOR (HL)) along a list from the record at IX (0x8747, 0x88F5; callers 0x8712, 0x8900, 0x8912): a line of points, 2653 frames, at most 48 bytes a frame: the rope/line effect, stays as the original. 0x6C8A writes attributes only. Other users of the screen address routine 0x8056 the recording never ran as screen writers (0x65DE, 0x664A, 0x66A3, 0x66DF, 0x6789, 0x6A61, 0x6C97, 0x762C, 0x9B82, 0x9B9B, 0x9C3F, 0xA04F, 0xE653, 0xE7BF, 0xE7FF): B1 reads each (lesson.screen-writers-beyond-the-recording).
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x809D XOR (HL), 0x80E1 XOR (HL); design.figures_in_front true: standing answers item b, figures solid and in front). The game's own XOR stores stay, so the ULA screen stays byte for byte the original's (any screen read by the game is unchanged); the hero sprite is solid over every pixel the XOR touched, so the XOR image is never seen. Rejected: patch.xor-shadow (mem.hook_page_slot_free false), patch.attribute-shadow (mem.hook_page_slot_free false), patch.scratch-redirect (no back buffer to redirect: the plotters write the screen), patch.pixel-ownership (deferred: other writers over the hero's bytes, 13331 non-figure stores into hero bytes in the probe, are B1's to classify).
- Blitter evaluation: 12.6 pattern bytes and 26.8 attribute bytes a frame, made pixel by pixel: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none.
- Defaults for this game: 1 every figure a sprite: the hero, every frame 0x7FFF draws (all 36 callers), one sprite set at (0x8496) from the 0x8436 graphic, hidden when 0x7FFF XORs it off without a new frame; B1 checks whether 0x7FFF ever draws another figure from the same record; 2 scenery (0x6CF0 room tiles), the 0x893E point line, the HUD, text (ROM 0x0B24) and attributes (0x6C8A) stay on the ULA; 3 depth: one figure, over all scenery (the original draws him last over the room: XOR on top); 4 colour: the hero writes no attributes, so the standing answer for no colour applies: the ink the original shows in the hero's cells, its most common colour when he crosses cells; 5 sprites off in menus, pause and message windows: the sprite exists only while the game's XOR hero is on the screen, and a room or screen clear hides it.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: the 0x893E point line (rope) and any flash stay as the original (standing answer item a).
- Figure outline: shape: the hero has no mask (0x809D and 0x80E1 XOR the graphic only), so the paper-colour surround is the 1-pixel outline from the shape (nexclash/figoutline.outline), in the paper of the cell behind; on by default with the shared `No figure outlines` NXC option (figoutline.toggle, main since #670) giving the build without it.
- See-through: no: the XOR shows scenery inside the hero's shape and inverts it (3878 frames), the XOR-broken look; the owner's recorded words on the XOR figures of B.C. Bill (2026-12-21, "default shouldnt be see through") and standing answer item b make the hero solid inside his shape, front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Risk (A1; B1 replaced the tail: see B1 findings): the start-up tail at 0x6147 is proven only by the recording; the hero's XOR stays on the ULA, so a sprite that is one frame late shows the XOR image for that frame (the verify compares the sprite position with the 0x8496 record at each 0x7FFF call).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-21 196 unknown of 439 divergence(s); first: divergence at pass 6, frame 123 not proven timing or fault: registers R differ at the return of hook 0x8017 (at 0x801B): build R=5D, original R=7B (after an interrupt was taken inside a hook call (hook 0x8017): the original gets it as many T after the site, at most at the return); evidence {'byte': 
- Look: agent-judged 2026-12-21, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-21, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it

## B1 findings (build, 2026-12-21)
- The hero is not the only moving figure. The rows 0x8083/0x80C7 belong to a shared XOR mover at 0x8017 (local.mover.entry): 22 CALL sites (0x6287 ... 0xEDC0) and 0x7FFF falling into it. Over the whole recording it runs 12467 times, at most 5 times a frame, with about 20 graphics (0x8436 the hero 3913 calls; enemies and objects at 0xB9B2, 0xF13B, 0xADC0, 0x9900 and others). Main set: graphic DE at HL (L = x pixel, H = y line), C rows of 2 bytes; alternate set: DE', HL', C'. Either side may have 0 rows. With C' = 0 the same image drawn again erases it (callers 0x70DD, 0x7138).
- Toggle model (lesson.xor-overlay-needs-no-state): each side is keyed by (place, rows, image bytes). A side whose key is shown takes that figure out; any other side puts one in. Whole recording: 5873 erases of a shown key, 3258 redraws that cancel, 232 same image at the same place (no change), 9 erases of a key not shown (caller 0x9DA6: the XOR makes them appear).
- Room clear: 0x73F7 (LD HL,attributes, clears the play-area colours; called from the room setup 0x7236 and from 0x6603) comes before every room draw, and the room draw overwrites figures without the mover. Without a reset there, up to 46 shown keys built up; with the reset the most shown at once is 5. B1 hooks it (local.room.clear): every sprite hidden and the list emptied.
- The 13,331 non-figure stores on the hero's bytes found in A1: the mover's 2-byte path (0x8075/0x80B9 for shift 14, stores 0x8079/0x807D and 0x80BD/0x80C1), which the A1 probe missed; the room tiles 0x6CF0 (overwrite, after the clear); and the XOR writers 0x65E9 (8x8, 5532 stores), the rope 0x896A/0x8972 (5450) and 0x9C52/0x9C57 (16x8, 60). XOR keeps each figure's layer exact. Not XOR: 0x6759 (AND mask, 8x8 at 0x6757, 102 stores at frame 10570), the ROM PLOT/DRAW 0x2303 (365 stores from frame 21137) and ROM print 0x0BBC (16 stores at frame 21422, the end sequence). Where these overlap a shown figure, the sprite stays the figure's last image (listed for B2's whole run).
- The 15 users of 0x8056 the recording never ran as screen writers, read: 0x65DE and 0xE7BF (8x8 XOR through 0x65E5), 0xA04F (8x8 XOR), 0x9C3F (16x8 XOR 0x9C4E); 0x664A, 0x66A3, 0x66DF, 0x6789, 0x6C97, 0x9B82, 0xE653, 0xE7FF go on to 0x9ACB (colour cells; 0xE653 and 0xE7FF store colours); 0x762C is a JP to 0x8056 (the address only); 0x6A61, 0x9B9B and the routines 0x66F6/0x6736 were not followed further (B2: watch for a figure-sized store).
- Colour: ink of the colour cell under the figure's middle (x + 8, y + rows / 2) when it appears, BRIGHT kept; outline in that cell's paper (agent choice, provisional).
- Start-up tail: the build uses the alt ROM tail restore (card patch.tail-restore, 53 bytes at 0x5B00 put back before the game starts), so the 0x6147 risk is gone; no game RAM holds hook code or state (alt ROM image 1 and Next page 25).

## Verify (B2)
- Printer buffer (B2 fix): the game keeps code at 0x5B00-0x5BFF (CALL 0x5B1F); a NEXLOAD boot leaves the printer buffer (lesson.nexload-printer-buffer) and the build ran into the ROM's NEW within 2 frames. B2 builds with keep_printer_buffer and boot-checks every output both ways. B1's tail-only boot check (nexload=False) could not see it.
- Depth (B2 fix): the latest draw in front: a figure the mover draws again where it is (no pixel changes) moves to the end of the list and is repainted. Over 20000 frames: 228 such calls, 164 moved a figure. Verify: the hooks' list against the model's draw order after every hook; negative neg_front caught.
- R (B2 fix): B1 compared every register but R; the snapshot holds 8 LD A,R and R differed at the mover's return. save reads R, the hand-ons set it from that plus a constant per path; the verify compares R at every hook return; negative neg_r caught.
- Stack (B2 fix): B1 CALLed the mover body, so SP inside the body was 2 lower than the original's. B2 jumps to the body with mv_back in the caller's return slot (lesson.hook-body-on-game-stack) and puts the caller back there.
- Divergence check (1500 frames, held X, final build): 439 divergences, 243 timing (keyboard byte 0x5C02), 196 unknown (advisory, not gating): R after an interrupt taken inside the mover hook; strict-window pace 1.002. Tool fix: the check counted the state page's code (slot 6, 0xCC00 up) as game code (lesson.hook-page-code-is-hook-code; page 16 and above is hook code).
- Risk (hardware): an interrupt inside a hook runs the ROM handler between save's LD A,R and the hand-on's LD R,A, so R misses its M1s for that call: the game's next random numbers differ; no player-visible rule depends on the exact value.
- Look (first B2 check, parked): item c failed at all 4 moments: the outline took the paper of the one cell under the figure's middle; fixed below.
- Owner (2026-12-21, unpark): "unpark sir fred, ensure speed is higher, 0.973 is too low". Both changes below; B2 check passed after them.
- Outline per cell (B2 fix of look item c): the outline nibble of each pattern pixel is 8 + the paper of the 8 x 8 colour cell it lies in. gkey reads the papers of the 5 x 4 cells the square can reach; they key the pattern cache with the image (made equal where one paper covers all, each row or each column). Masks per colour row from KTAB. Negative neg_key caught.
- See-through at frame 972 (tool fix): a gap enclosed by two touching figures (item and hero), not a hole in either mask. bulkmode.mask_holes now splits figures by palette offset; selfcheck case added.
- Speed (B2, owner's words): the mover body (26 % of the busy time) ran at 3.5 MHz after the hook. Now e_mv reads the caller's speed, goes to 28 MHz, opens a pace window (LEAN) round the hook and the body; mv_back waits to the original's T for that call, then puts the speed back last. The target is a closed form of the two sides (rows, x shift, character-row crossings, shared rows), checked against the original's T on 20000 random sides and exact on 1477 of 1728 replayed calls; overruns go to the debt. Pace: 0.973 to 1.002 (strict windows); passes 1096 against 1094 (X held, 1500 frames).
- Verify of the window: the verify's line registers follow the hook's own time (a 28 MHz T counts 1/8): mean added 117 T at 28 MHz a call. Every hook leaves NextReg 7 selected (negative neg_sel caught).
- Build (B2): the setup at 0xD000 shares addresses with the page's code; the page block is saved right after its code (lesson.savebin-after-each-block).
- Unit cases from the replay's state now run this build's page code and tables.
- Speed (B2): pattern bytes from 4 x 256 tables in the state page (T1 ink nibbles, TF outline), unrolled; images read with one LDIR when no byte is in slot 6.
- Unfollowed users of 0x8056 (B1's list), read: 0x6A61 (map table), 0x9B9B (colour writer), 0x66F6 (random colours), 0x6736 (AND-mask tiles 0x6759): none draws a figure.
- Non-XOR writers over figures: 0x6759 (AND mask, frame 10570): the sprite keeps the figure's last image until the mover takes it out; ROM PLOT/DRAW and print from frame 21137 (the end sequence, B3's window).
- Verify (20000 frames, before the unpark): 12069 mover calls, 23 room clears, 5486867 sprite pixels compared: no failure. Final build, 1500 frames: 1417 mover calls, 505667 sprite pixels, 0 uncovered, 11 negatives caught.
- Visible colour: at every hook exit, the cells under each shown figure's pixels: 143471 checked, 0 with a figure pixel not covered.
- Cost (before the unpark): mover 0.603 calls a frame, 14067 T at 28 MHz a call; now the mover's time is waited to the original's (pace window above).
- Blitter evaluation: 12.6 pattern bytes and 26.8 attribute bytes a frame, made pixel by pixel: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none.
- Look moment 1: same room (the cave under the tree); the hero solid in one ink with the black outline and red at his feet where the cells are red; the flower he stands on is behind him; nothing left behind.
- Look moment 2: same room; the hero solid in yellow, outline black over the night and red over the red cells at his feet; the worm in the grass solid; nothing left behind.
- Look moment 3: same room; the hero and the item next to him both solid, the hero in front; colours clear; no see-through pixels between them.
- Look moment 4: same room; the hero solid, the worm moved on in the grass, no trace left where it was; colours clear.
- Pace start: 68-71:0
- Pace keys: X
- Pace pass: 0x7FFF
- Pace pass why: 0x7FFF draws the hero once each game pass (it falls into the mover; 36 callers); the dry run (600 frames after the start, held X): original 336 passes from frame 100, build the same rule.
- Default 1: met: every figure the shared mover 0x8017 draws (22 CALL sites and 0x7FFF falling in) is a sprite set, keyed by place, rows and image; verify: the sprite layer against the toggle model after every mover call and room clear (cells with an uncovered figure pixel: 0).
- Default 2: met: only the mover entry and the room clear are hooked (docs/sites/sir_fred.json); the room tiles 0x6CF0, the rope 0x893E, the colour writer 0x6C8A, the HUD and ROM text are unpatched, and the verify compares RAM and ports at every hook: the ULA stays the original's byte for byte.
- Default 3: met: depth is the draw order: a later draw takes higher sprites (sprite 127 on top), and a figure drawn again where it is comes to the front (B2); verify: the hooks' list order against the model's draw order after every hook; negative neg_front caught.
- Default 4: met: ink of the colour cell under the figure's middle when it appears, BRIGHT kept (the game writes no colour for the figures); outline in the paper of each colour cell under it; verify: sprite colours against the model per pixel; negatives neg_ink and neg_key caught.
- Default 5: met: the room clear 0x73F7 (before every room and screen draw) hides every sprite (hook label hide_sprites: the paint of an empty list writes every shown sprite hidden) and empties the list; a sprite exists only while the game's XOR figure is on the screen, so menus and messages drawn after a clear show none, and a screen the game leaves standing (its XOR figures still drawn) keeps them as the original does; negative neg_clr caught.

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
- [kb lesson.outline-paper-per-cell] failed then worked (B2): one paper for a figure's whole outline failed the look over cells of other papers; the outline nibble per colour cell, those papers in the cache key, passed
- [tool tools/bulkmode.py] failed (tool, B2): mask_holes took touching figures as one and read the gap they enclose together as a see-through hole; figures are now split by palette offset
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
