# Sir Fred (48K, platform adventure, knight in a castle)

Techniques: `patch.xor-overlay-keep-ula`, `optimise.pattern-cache`, `patch.pace-limiter`, `patch.tail-restore`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: beta 1.4 (2026-12-23): a figure's move is one switch with the beam off it (One switch a figure); figures end when the original's do (Ends). Inputs: sir_fred.z80 (md5 91ae51b6), sir_fred.rzx (md5 09bb6d25, 21576 frames). B2 passed on this build (04974062). Owed: the owner's hardware test; B3 (optional).

## Snapshot and start (0b)
48K, PC 0x003A (ROM IM 1 handler), IM 1, DI, SP 0xFFE9, border 0. The snapshot alone gives no start-up tail place (SP in the paged top 16K; the printer buffer 0x5B00 is read before written); the build puts the tail there and back (B1 findings).

## Suitability and coverage (stage 0)
Moving figures likely (pixel memory redrawn through 97% of 300 s); GATE: CHECK (2 CALL sites not reached).
- Open call 29716 -> 27786: none. attribute-only: draws no pixels. Disposition: fallback: the call writes colour cells only (0x6C8A has no pixel store); the hooks leave it running as the original
- Open call 47287 -> 27786: none. attribute-only: draws no pixels. Disposition: fallback: the same attribute-only writer (no pixel store), left running as the original
- Machine-played calls: 0 (a person's recording sir_fred.rzx; machine search of 765564 frames reached none of the 2)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure plotters 0x80C7 (398k pixel bytes, 142k calls) and 0x8083 (245k bytes), both xor; 0x6CF0 draws 78k bytes; 0x893E 39k bytes; 0x6C8A is an attribute-only writer; ROM 0x0B24 prints text. Clash CLEAR (7.4% of frames).

## Patch plan (STANDARD 4-5)
- Routine 0x80C7: figure plotter. Evidence: 0x80E2 LD (HL),A
- Routine 0x8083: figure plotter. Evidence: 0x809E LD (HL),A
- Routine 0x8172: back buffer writer. Evidence: 0x8176 LD (HL),A
- Routine 0x84AA: back buffer writer. Evidence: 0x84B3 LDIR
- Routine 0x6CF0: character printer. Evidence: 0x6D05 LD (HL),A
- Routine 0x893E: pixel plotter. Evidence: 0x896A LD (HL),A
- Roles: 0x7FFF draws the hero (Sir Fred), called from 36 places: 0x84AA moves the last frame's 16x24 buffer 0x8436 to 0x8466 and clears 0x8436, 0x80F7 composes the new frame into 0x8436 by XOR from part tables, then 0x8005-0x8055 XORs the new frame on (0x8083, 0x809D) and the old one off (0x80C7, 0x80E1), interleaved, 24 rows each. No mask. 0x6CF0 prints the room's 8x8 tiles; 0x893E XORs the rope's points; 0x6C8A writes attributes only.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x809D XOR (HL), 0x80E1 XOR (HL); design.figures_in_front true: standing answers item b, figures solid and in front). The game's own XOR stores stay, so the ULA screen stays byte for byte the original's (any screen read by the game is unchanged); the hero sprite is solid over every pixel the XOR touched, so the XOR image is never seen. Rejected: patch.xor-shadow and patch.attribute-shadow (mem.hook_page_slot_free false), patch.scratch-redirect (no back buffer), patch.pixel-ownership (other writers over the hero's bytes).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Player colour: dark white
- Effects in this game: the 0x893E point line (rope) and any flash stay as the original (standing answer item a).
- Figure outline: shape: the hero has no mask (0x809D and 0x80E1 XOR the graphic only), so the solid shape (the figure and the pixels it encloses) gets a 1-pixel outline directly above, below, left or right of it, never diagonal, in one fixed colour (black); on by default, the NXC option `No figure outlines` (figoutline.toggle) gives the build without it.
- See-through: no: the XOR shows scenery inside the hero's shape and inverts it (3878 frames), the XOR-broken look; standing answer item b: solid inside his shape, front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look moment 1: same room (1.4's own pictures): he sits against the rock after his fall, whole, dark white from hat to boots where the original has him yellow, cyan and green; black lines at belly and arm, a black row under him; one cyan petal pixel of the flower behind shows in the open notch between hat and nose
- Look moment 2: same room; he stands at the rock wall, whole, black round the belt buckle, scenery black between his legs, a black row under his boots; the flower's cyan and the grass's green no longer on him; the rope hangs askew as in the original
- Look moment 3: same room; the same pose, solid, dark white; the flower's leaves stand whole at his left; creeper, pink flowers, moon and the shorter power bar as in the original; nothing of an older pose
- Look moment 4: same room; the knight unmoved and whole, his foot clear of the red rock; the snake at another place in the grass than in moment 3, as in the original; no square or trail behind it
- Speed revisit: 2026-12-23, pace 0.9968 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 254, (137, 143): look there); h not judged: no figure of the original could be told from its scenery at any moment (8 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## B1 findings (build, 2026-12-21)
- The hero is not the only moving figure: 0x8083/0x80C7 belong to a shared XOR mover at 0x8017 (local.mover.entry): 22 CALL sites (0x6287 ... 0xEDC0) and 0x7FFF falling into it; 12467 runs in the recording, at most 5 a frame, about 20 graphics. Main set: graphic DE at HL (L = x pixel, H = y line), C rows of 2 bytes; alternate set: DE', HL', C'. Either side may have 0 rows.
- Toggle model (lesson.xor-overlay-needs-no-state): each side is keyed by (place, rows, image bytes). A side whose key is shown takes that figure out; any other side puts one in. Whole recording: 5873 erases of a shown key, 3258 redraws that cancel, 232 same image at the same place (no change), 9 erases of a key not shown (caller 0x9DA6: the XOR makes them appear).
- Room clear: 0x73F7 comes before every room draw, which overwrites figures without the mover. Without a reset there, up to 46 shown keys built up; hooked (local.room.clear), the most shown at once is 5.
- Start-up tail: the alt ROM tail restore (card patch.tail-restore, 53 bytes at 0x5B00 put back before the game starts); no game RAM holds hook code or state (alt ROM image 1 and Next page 25).
- ROM bytes: the game's idle read at 0x93D0 (BC never used) meets 7 bytes of the alt ROM that hold hooks: harmless, proof in the record (rom_paths_known).

## Verify (B2)
- Printer buffer (B2 fix): the game keeps code at 0x5B00-0x5BFF (CALL 0x5B1F); a NEXLOAD boot leaves the printer buffer (lesson.nexload-printer-buffer) and the build ran into the ROM's NEW within 2 frames. B2 builds with keep_printer_buffer and boot-checks every output both ways. B1's tail-only boot check (nexload=False) could not see it.
- Depth (B2 fix): the latest draw in front: a figure the mover draws again where it is (no pixel changes) moves to the end of the list and is repainted. Over 20000 frames: 228 such calls, 164 moved a figure. Verify: the hooks' list against the model's draw order after every hook; negative neg_front caught.
- R (B2 fix): the snapshot holds 8 LD A,R and R differed at the mover's return. save reads R, the hand-ons set it from that plus a constant per path; the verify compares R at every hook return; negative neg_r caught.
- Stack (B2 fix): B1 CALLed the mover body, so SP inside the body was 2 lower than the original's. B2 jumps to the body with mv_back in the caller's return slot (lesson.hook-body-on-game-stack) and puts the caller back there.
- Divergence check (1500 frames, held X, main at #808): PASS, 512 of 512 timing only; strict-window pace 1.002. Tool fix: the check counted the state page's code (slot 6, 0xCC00 up) as game code.
- Speed (B2): the mover body runs at 28 MHz inside a pace window (LEAN) round the hook and the body; mv_back waits to the original's T for that call: a closed form of the two sides, checked against the original's T on 20000 random sides and exact on 1477 of 1728 replayed calls; overruns go to the debt.
- Blitter evaluation: 12.6 pattern bytes and 26.8 attribute bytes a frame, made pixel by pixel: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none.
- Pace start: 60-90:0
- Pace keys: X
- Pace pass: 0x5E3C
- Pace pass why: 0x5E3C runs once each pass of the main loop (called at 0xEA0B; 3004 passes in 3000 frames with X held). The earlier pass 0x7FFF (the hero's draw) runs only while he moves, so the emulator meter, which presses its keys by the pass count, never started.
- Pace, emulator (updates counted from the hero's first step in each run, the same key held, his path equal), whole run / quiet third / busy third: 1.4: X 1.003 / 0.990 / 1.003 and K with X 1.002 / 0.997 / 1.002 over 570 updates; in the water (1.3, 484 updates from the room's state at frame 2008) 0.998 / 1.002 / 1.001. The plain build, with no hook: 0.996 / 0.993 / 1.011, water 0.995 / 0.996 / 0.995.
- Pace third: quiet 0.9384: drift: his first step is update 26 in the original and 29 in the build, so the keys come at other moments; in step (Pace, emulator) the third is 0.990.
- Pace, emulator, what misleads: the meter counts updates from the first pass, and 26 to 30 passes run before his first step, another number in each run: the plain build got 0.56 to 0.85 in the quiet third. Compare with the plain build first.
- Default 1: met: every figure the shared mover 0x8017 draws (22 CALL sites and 0x7FFF falling in) is a sprite set, keyed by place, rows and image; verify: the sprite layer against the toggle model after every hook.
- Default 2: met: only the mover entry, the two clears, a blast's end and the curtain's line are hooked (docs/sites/sir_fred.json); tiles, rope, colour writer, HUD and ROM text are unpatched; the ULA is the original's byte for byte, but for a move that goes on.
- Default 3: met: depth is the draw order: a later draw takes higher sprites, a figure drawn again where it is comes to the front (B2); verify: the hooks' list order against the model's; negative neg_front caught.
- Default 4: met: one fixed colour a figure, never read from the screen (Colours): the hero dark white (palette offset 7) in every state, the second person bright yellow, every other graphic the colour of nexclash/sir_fred.py GFX_COLOURS; lines and outline black; verify: colours and indexes against the model per pixel, a made-up case a state; negatives neg_col, neg_rows, neg_seam, neg_diag, neg_thick and the 1.1 colour table caught.
- Default 5: met: figures stay as long as the original shows them, and no longer (Ends); hook label hide_sprites; negatives neg_clr, neg_blast and neg_curt caught.

## One switch a figure (beta 1.3, 2026-12-23)
- Fault in 1.0 to 1.2: each mover call changed its own sprites at once. The swimmer is two calls (0x9F37, 0x9F54): with the beam between them his halves stood at two places, a black line between; in one call the beam met the change inside the head.
- Now: a call whose move goes on in the next one is kept (HOLDC in the asm, by return address): a copy of the game's body in the state page (mkcopy) runs on 48 empty bytes, so registers, R, time and variables are the original's, and the screen and the sprites keep the old figure. The last call waits until the beam is off the rows that change (bwait), runs the body on the kept sides and its own, then sets the sprites. The swimmer's right half has no outline pixel over the left one (seam).
- Moves of more than one call: the swimmer (2), the dive (0x9FB7 and 2), leaving the water (2 and 0x7E41), a creature (off 0x70DA, on 0x7135), the fish (0x6C2E twice), the bow's arrow (0xA03F twice), a fighter and his blade (0x7ADB or 0x7CBE, then 0x7B54 twice).
- The wait lies inside the pace window (a hero's is about 56 lines, his rows and the switch about 40): over the whole recording 6072 lines more in 21576 frames (0.09 %).
- Sprites are written lowest first, each hidden while its bytes change; a pattern is only written while no shown sprite uses it. The room clear waits for the beam too (at most 124 lines, once a room).
- Verify: the verify's line registers follow the hook's own time and the frame's T at its start; a fault when what the sprites show on the beam's line or the next changes, when figure pixels seen there change, or when a shown sprite's pattern is written: 0 in the whole recording. Unit cases: each move above from 13 places of the beam, the sprites change once, in its last call. Negatives neg_hold and neg_beam; build 09f9f5f3 fails.
- Emulators, one paused frame at a time in the water, every frame's hero compared with his whole poses: 0 of 600 broken on one emulator and 0 of 100 on another (build 09f9f5f3: 5 of 200 and 1 of 100); on land 0 of 200 (3 of 200); the sword fight, 300 frames: man and blade whole in each.

## Ends (2026-12-23): how a figure leaves the screen
- Fault up to build ef9f4de0: figures ended only by a mover call or a clear. A blast's end wipes its cells with AND (0x6759): bomb and sparks stood until the room was left (350 frames). The final curtain is drawn by the ROM (DRAW, 0x93DE, 0x93F3): the hero and the princess stood before it and THE END. As a blast ended the hero was missing for a frame (0x9432 takes him off, 0x67A0 puts him on).
- Why the verify passed: the model ended figures as the hooks did, by the mover's XOR alone, and nothing asked the original's own screen. Now it does (`lost`, `stays`): a pixel overwritten without XOR, or a colour cell set by the ROM, ends that part of the figure; a sprite that still shows it after 8 frames is a fault. Made-up blast and curtain cases run in every window; ef9f4de0 fails them and the replay (blasts at frames 10570, 12445, 15353; curtain from 21137).
- By the mover: off for good 0x68E5 (star), 0x7230 and 0x7784 (archer, falling items), 0x9DA3 (arrow), 0xEDC0, 0x6287 (cloud): the sprites go in the same call. Off and on again: One switch a figure; new there: 0x943E (the lift 0x638D, a blast's end): the pixels go at once, the sprites stay to the second call. The original blinks him on the lift; here not.
- Not reached in the recording: 0x719D / 0x71AB (archer turned), 0xE68F (gravestone), 0xBAA0, 0x7B54 (blades): each of the ten calls that only take off, made up in the simulator: pixels and sprites both gone in the call. The item wipe 0x9C31 and the lift's tiles met no figure. Text over the play area: only THE END.
- Seen on two emulators: a blast (every frame), the curtain to THE END, a sword fight.
- Hide 0x6799: the original keeps its figures +0 frames (recording): a figure with no pixel left on the screen goes, with the hero's redraw 100 T later
- Hide 0x93FC: the original keeps its figures +281 frames (recording): the curtain takes them colour cell by colour cell, the sprites are cut the same way before each line
- Hide 0x73F7: the original keeps its figures +0 frames (recording)
- Hide 0xE6FD: not reached: the recording has no game over; its LDIR takes 2 frames, the sprites go at its start (seen on an emulator)

## Hardware
- 2026-12-22, owner, after playing the beta on a real Next (shown_on hardware): "Sir Fred , main character changes colours, fix the rule that allowed this please AND the border is too thick."
- Why: the colour cell under his middle gave his colour (3028 times yellow); the outline was every 8 neighbours in each cell's paper.

## Colours (2026-12-22, owner's rule after the hardware test)
- Beta 1.1's fault: the hero turned bright blue the moment he swam: one table entry a graphic address, and the game draws him in the water from another buffer (local.hero.swim); its addresses got the colour their cells showed most. The model read the same table; the look never reached the water.
- Every graphic of the hero: local.hero.frame / old (24 rows: walk, jump, duck, climb, rope, fight, fall, bow) and local.hero.swim / swimright, swimold / swimoldright (16 rows). At his place but not him, in the table's default yellow: the gravestone (local.grave) and both fighters' blades (0x7B54, parts at 0xA7F8).
- The second person (local.person.draw: the sword fight's opponent and the princess) is composed in the swimmer's bytes, 24 rows; fcol tells them apart by the rows. Bright yellow (14), as the original shows at all 11 draws of the recording.
- No other figure has a second colour in another state.
- Hero: dark white, palette offset 7 (not BRIGHT), HERO_COLOUR. Lines (a gap with his pixels on both sides, left-right or up-down) black: the asm's LINE_INK. Wider gaps see-through (owner: "The area between the legs should be see through! it's a person.").
- Other figures: one colour per graphic, its cells' most common colour over the whole recording: 10 (f04), 12 (f09, f10, f15, f19), 11 (f17, f21), 15 (f18, f22), 14 for the rest and any graphic not listed. Set in nexclash/sir_fred.py GFX_COLOURS (sites local.gfx.f01-f22); the hooks read table COLT (fcol) by the graphic address the game hands the mover.
- Outline: black (OUTL_INK, asm/sir_fred_hooks.asm), contrast to the dark white hero over red rock and green grass; 1 pixel, only pixels directly above, below, left or right of the figure and its lines, so it also runs round the inside edge of a wide gap.
- Body and gaps: all 132 images of the recording agree with nexclash/figmask.
- Painting: `python nexclash.py recolour` with a colours json gives a figure type another fixed colour (keys hero, person, other, f01-f22; one palette offset 1-15 a figure): it rewrites COLT only. Several colours inside one figure: not built (the place for it is cget's cache miss). Scenery: the screen's colour cells (scenerypaint.ula_map).

## Lessons
- [kb lesson.figure-ends-without-its-drawer] failed then worked (B2 redo, 2026-12-23): the sprites followed the draws, and a wipe and a curtain ended figures without one; let the original's screen say when a figure is over
- [kb lesson.one-move-several-draws-one-switch] failed then worked (B2 redo, 2026-12-23): sprites set at every mover call showed the swimmer's halves apart when the beam came between the calls; keep the sides until the move's last call, then switch off the beam's rows
- [kb lesson.colour-by-character-not-graphic] failed then worked (B2 redo, 2026-12-23): one colour a graphic address made the hero blue when he swam, as his swimming frames come from another buffer; list every state's graphics by character (who is at the player's place), and test each state by a made-up case
- [none: nothing failed at A0, survey and machine search ran once] failed: none
- [none: nothing new beyond the survey's shared lessons] worked: none
- [kb lesson.every-path-to-the-plotter] failed (A1): one figure assumed from one record: the plotter rows are a shared mover with 22 callers; census the callers and graphics before naming the figures
- [kb lesson.xor-toggle-reset-at-room-clear] worked (B1): a content-keyed toggle list (place, rows, image) follows every XOR draw, erase and cancel of a shared mover exactly, with a reset at the room clear
- [kb lesson.nexload-boot-check] failed (B1, found at B2): the build's boot check ran without NEXLOAD's printer buffer, so a game with code at 0x5B00-0x5BFF crashed only in the pace dry run; boot every output both ways and keep the printer buffer
- [kb lesson.savebin-after-each-block] failed (B2): the page code saved at the file's end held the setup's bytes where the two blocks share addresses
- [kb lesson.unit-case-state-keeps-build-code] failed (B1, found at B2): unit cases started from a copy of the replay's hook page, which holds the hook code too, so a negative in that code was never run there; copy the state, then put the build's own code back
- [kb lesson.xor-redraw-in-place-to-front] worked (B2): a shared XOR mover that draws a figure again where it is (both sides the same) is still the latest draw: move it to the front of the list
- [kb lesson.ld-a-r-means-preserve-r] failed (B1, found at B2): B1 compared every register but R on the notes' word that the game never reads R; the snapshot holds 8 LD A,R: count them before leaving R out
- [kb lesson.hook-body-on-game-stack] worked (B2): CALLing the game's routine body from the hook left SP 2 lower inside it; the caller's return slot holding the hook's post-work address keeps SP the original's
- [kb lesson.hook-page-code-is-hook-code] failed (tool, B2): the divergence check treated the state page's code as game code, so interrupts there read as R faults; page 16 and above is now hook code
- [kb lesson.outline-4-neighbour-of-solid-shape] failed then worked (B2 redo, hardware): the 8-neighbour ring was too thick; the 4-neighbour ring of the figure and its 1-pixel lines gives no diagonal pixel and leaves gaps between the legs see-through
- [kb lesson.pace-pass-runs-without-input] failed then worked (B2 redo): the probe pressed its keys by the pass count, and the pass (the hero's draw) needs a key: 0 passes; the main loop 0x5E3C as the pass measured it
- [card patch.pace-limiter §Use / do not use] worked (B2): the game's own routine body inside the window at 28 MHz with a per-call exact target took the pace from 0.973 to 1.002; the card now says so (lesson.exact-time-waits evidence)
- [kb lesson.verify-pace-line-from-hook-time] failed then worked (B2): a verify that gives the line registers a fixed value or a step per reading runs the pace wait wrong; the line from the hook's own time at its clock works

## Friction
- reuse: [none: only the alt-ROM stateless layout of an earlier XOR engine, no addresses or logic]
- retries: [kb lesson.savebin-after-each-block] no counted attempt lost to it; toolkit-gap: one counted attempt lost to generated views left stale after the record was remade (run `python -m nexclash.records views` before `check`)
- environment: [kb lesson.nexload-boot-check] the boot check without NEXLOAD's printer buffer passed B1's build; only the pace dry run showed the crash
- hand-rolled: [none: throwaway probes only]
- scratch: [none: kept in the run folder]

## Technique use
- patch.xor-overlay-keep-ula: used (B1): the game's XOR stays on the ULA, solid sprites cover it
- patch.tail-restore: used (B1): the start-up tail at 0x5B00 put back from the alt ROM
- patch.pace-limiter: helped (B2): a LEAN window round the hook and the game's body, waited to the original's exact time a call
- patch.restore-speed: used (B2): the caller's speed read first and put back last; never a constant on exit

## Lesson use
- lesson.cell-sampled-colours-flicker: helped: on hardware the hero changed colour with the cell under him; a table of fixed colours ended it
- lesson.xor-overlay-needs-no-state: helped: the toggle model keyed by content
- lesson.screen-writers-beyond-the-recording: used: the 15 unrun users of 0x8056 read
- lesson.exact-time-waits: helped: the body's T per call from its parameters, not a K ratio
- lesson.mask-surround-paper-census: helped: the paper changes by cell under one figure

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (bulk, standing answers): checkout moved to current main, design rewritten to the solid-figure defaults, plain .nex built with the recording's tail place.
- 2026-12-21 B1 (bulk): engine sir_fred: mover hook 0x8017 (every XOR figure a sprite) and room-clear hook 0x73F7; outline option; quick window verified, 7 of 7 negative controls caught.
- 2026-12-21 B2 (bulk): printer buffer, draw-order depth, R, the game's own stack, hook pages as hook code; parked on the look after 2 counted attempts.
- 2026-12-21 stage B2 (unparked by the owner: outline per colour cell, the mover body at 28 MHz in a pace window (0.973 to 1.002), mask_holes per figure colour): 2 user rounds, 1 retry (toolkit-gap), survey skipped: bulk beta; the look is agent-judged.
- 2026-12-22 stage B2 (hardware result fixed: fixed colours, 1-pixel outline, gaps see-through; paintable; beta 1.1): 1 user round, survey skipped: redo after a hardware test; the A0 survey stands.
- 2026-12-23 stage B2 (dark white in the water too, swimmer's seam; beta 1.2): 1 user round, survey skipped: redo of a fault; the A0 survey stands.
- 2026-12-23 stage B2 (a move is one switch off the beam, clean menu; beta 1.3): 1 user round, survey skipped: redo of a fault; the A0 survey stands.
