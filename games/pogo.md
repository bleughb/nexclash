# Pogo (48K, Ocean platform game: hop a pogo-stick figure over cubes)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. Delete this comment. -->

Techniques: `patch.xor-overlay-keep-ula`, `patch.pace-limiter`, `patch.tail-restore`, `patch.restore-speed`

## Next session
Stage: B2 (the full verifier, bulk) 2026-12-22, beta 2 after the owner's hardware test; B3 (hardware and release) next. Inputs: pogo.z80 sha256 c91c14484ee6, pogo.rzx sha256 3bb8635c2e71 (53577 frames). Start with: Hardware, below; open: the speed revisit (a frame of several small draws rebuilds the whole 32 x 32 square for each).

## Snapshot and start (0b)
48K; PC 58 (0x003A); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 7. Plain: pogo.nex: tail at 0x5D10 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (2 bytes the game reads there, first 0x5B1D); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): loader snapshot: a BASIC program is running (PC in ROM; its program is in memory). Handled by: the loader snapshot sits in the ROM with its BASIC program (LOAD ""SCREEN$, RANDOMIZE USR 57064, USR 65464); A1 and the build start from the USR target, B1's dry run boots from the snapshot (the only check of that start path).

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 87% of 300 s analysed). GATE: OK - every CALL site to the top plot routines in code that ran was reached. Open calls: none (survey/open_calls.json has no sites). Machine-played calls: 0 (all by a recording).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: XOR plotter 0x9330 writes 68% of pixel bytes (13 CALL sites, some text); cube/tile plotter 0x6E38 (attribute writer 0x6E77) shares pixels with figures; 0xC300 unknown plotter; screen copier 0xE0C1. Interrupts mostly off (2215 of 15001 frames accepted): pacing is the game's own code run time. 6 self-modified instruction bytes (0x9438, 0x995B, 0xA630, 0xE1E8). Clash CLEAR.
- inferred: The pace pass routine and the exact set of moving figures follow from the plotters but are not measured.
- unknown: Pace pass address; UNPROVEN screen names at 0xC31B, 0xDAF3, 0xDB65, 0xDD11 never ran; the loader start path (USR 57064/65464) is not covered by the scan.

## Patch plan (STANDARD 4-5)
- Routine 0x9330: figure plotter. Evidence: 0x9339 LD (DE),A
- Routine 0x6E38: other. Evidence: 0x6E52 LD (HL),A
- Routine 0x6E77: attribute writer. Evidence: 0x6E7B LD (DE),A
- Routine 0xC865: attribute writer. Evidence: 0xC86A LD (HL),A
- Routine 0xA92A: attribute writer. Evidence: 0xA955 LD (DE),A
- Roles: 0x9330 XORs a pre-shifted graphic (DE) of B rows by C bytes onto the screen at H = x pixel, L = y line (address from 0x9500, 0x9338 XOR (HL) / 0x9339 LD (DE),A, row loop DJNZ back to 0x9330); no mask, no shift. A whole-recording census (53577 frames, 157306 calls, at most 11 a frame) finds only figures among its callers: the player at (0x5DB4) from 0x9348 (path walker, ret 0x937A, 22x3, 78 graphics, one call a frame), 0x9474 (ret 0x9490/0x94A5, 18x3 full poses at 0x6800-0x68C0, erase then draw), 0xA92A (ret 0xA946, 18x3; 0xA97E/0xA9AE/0xA9FD the same pose clipped at the top line), 0xA6B3 (21x3 at 112,52, the start pose); the enemy table 0x6C28 (7-byte records) from 0x9600 (ret 0x9630/0x9648, 12x3, 19 graphics, erase then draw); the object at (0x5DCB) from 0x9740 (ret 0x975D/0x978D, 21x3, 31 graphics; 0x986D/0x9879 its last frames); the list walked from 0xB120 through the clipping entry 0xC300 (ret 0xB151/0xB17A, 21x3, 58 graphics, from frame 5713). The game's moves are XOR DELTA images: 0x9348 draws one graphic a frame that is the old pose XOR the new one, so a figure is the XOR sum of every graphic its record has drawn since it appeared, never one graphic. 0x6E38 XORs 5+5 bytes of a cube-top diamond (28672 calls, table 0x6EC7, from 0x6EDC called by the main loop 0x95E0 and the level draw 0xAAE0/0xAB23) and colours it through 0x6E77 (cube colours, from the 0x5D00 page): scenery that changes when the player lands, stays on the ULA. 0xC865 writes cell colours (AND D / OR C) from 0xC7A8 and 0xC400. 0xA92A after its plot sets the ink of the player's cells to (0x5DB6), paper kept (0xA952 AND 56 / OR B). Main loop pass: 0x95D0 (CALL 0x028E keyboard, then 0x9348, 0xA7D8, 0xAAB8, 0x6EDC, 0x96D2, 0x9600, 0x9740): the `- Pace pass:` lead for B2.
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x9338 XOR (HL) / 0x9339 LD (DE),A for every figure, 0x6E51 XOR (HL) for the cube tops; design.figures_in_front true: standing answers item b, figures solid and in front). The game's XOR stores all stay, so the ULA screen stays byte for byte the original's and any screen read the game makes (0x99A0, 0xC8BF and others) is unchanged; each figure's sprite is the XOR layer of its own record's 0x9330 stores (the delta images summed), solid over every pixel the layer covers. Rejected: patch.xor-shadow, patch.attribute-shadow, patch.scratch-redirect, patch.runtime-colour-map (mem.hook_page_slot_free false), patch.pixel-ownership (the cube-top XOR 0x6E38 shares bytes with figures).
- Blitter evaluation: about 2.9 figure calls a frame of 36 to 66 bytes (under 200 pattern bytes a frame), made pixel by pixel from XOR layers: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none. Not used because the work is per-pixel layer sums, not block copies.
- Defaults for this game: 1 every figure a sprite: the player, the enemy table 0x6C28 entries, the 0x5DCB object and the 0xB120 list entries, every 0x9330 caller, each figure's own layer; 2 scenery (the cube tops 0x6E38 and their colours 0x6E77, 0xC865), the HUD, score and text stay on the ULA; 3 depth: the original's draw order, the later draw in front, the player over the others; 4 colour: one fixed colour a figure type, never read from the screen (owner, 2026-12-22): the player dark white, the balls dark white, the snake red, the creatures red (`CLASS_COL` in nexclash/pogo.py, `ccol` in the asm); 5 sprites off in menus, pause and windows: a sprite exists only while its figure's XOR layer is on the screen; a level draw or screen clear empties the layers (B1 finds the clear).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: none seen beyond the cube tops changing colour; any flash stays as the original (standing answer item a).
- Figure outline: shape: no figure has a mask (0x9338 XOR only); 1 pixel, up / down / left / right neighbours only, one fixed colour, black (asm `OUTLINE`), as the figures are single colour; the NXC option `No figure outlines` gives the build without it
- See-through effect: yes: every figure is XORed over the cubes (0x9338 XOR (HL)) and takes the colours of the cells it crosses: the cube tops show through the balls and the snake, and Pogo turns lighter where he crosses the BRIGHT face of a pillar (his ink over the cell's BRIGHT). The default is the standing design (fixed colours, solid bodies, outline); the NXC option `Original see-through` shows the original's own drawing with the 1-pixel outline round it: the sprites hold the outline only, and inside it the game's XOR pixels and cell colours on the ULA, which every build keeps byte for byte
- Attribute squares: kept: the player's cells: the game writes his ink into the cells he crosses and puts the cube's colours back itself (0xA92A, his ink byte 0x5DB6); every build keeps the game's own writes, so `Original see-through` shows them and no scenery cell can be left wrong. The default build's sprite covers them: of 31437 lit pixels in his ink round him in a free run (226 samples, two lives lost) none showed past the sprite; in the recording's first 3000 frames 111 of 75090 did, in 3 samples of 534
- Player colour: game ink 3, bright 0: the player's ink byte 0x5DB6 holds 3 (magenta) at every frame of the recording; the default build has him dark white
- Player figure: frame 5765, 144,40-159,59: the round figure with the legs that hops from cube to cube by the recording's keys; the plotter's caller 0x9348 draws him from (0x5DB4)
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Risk (A1): interrupts are mostly off (2215 of 15001 frames), so pace is the game's own code time: the hooks must give back their time (pace window, lesson.interrupts-taken-is-a-pace); the start is a loader snapshot (USR 57064, 65464), checked only by B1's boot; the printer buffer holds 2 bytes the game reads (0x5B1D), so the build needs keep_printer_buffer and a tail elsewhere.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-22, pace 0.9931 (simulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 2 figure(s) the original never shows in the same place and pose (frame 818 (build frame 958): 5 open pixel(s) at (123, 20)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 570, (124, 25): look there); h not judged: the gaps of 5 of 6 figure(s), never told from the scenery in the sprite's place and pose (first frame 818 (build frame 958) at (147, 154)); 4 moments, pace 0.99 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## B1 findings (build, 2026-12-21)
- Hooks: plotter.entry (JP e_pl): the hook does its layer work, then runs the plotter's own rows from a copy in the alt ROM (pl_go: the original's DJNZ loop would come back to the patched entry for every row, so the copy keeps its own loop and RETs to the caller); screen.clear (JP e_clr at the level start 0xA65C: every layer emptied, every sprite hidden). The XOR stores all stay: the ULA is the original's byte for byte (verify: memory and registers at every hook return).
- Figures: one XOR layer per figure, a window of 5 screen bytes x 40 lines in state page 25. A draw goes to its own figure's layer: the class (the caller's return address at (SP): 17 return sites in docs/sites/pogo.json, 4 classes: player, enemy, object, list) and, for enemies and list entries, the game's record of it (beta 2; beta 1 took the first layer of the class whose content box the draw touched: Hardware, below); else a new layer (window at column - 1, line - 9). A draw that does not fit moves the window (content kept; 0 bytes lost in the quick window). An empty layer ends its figure. This follows the XOR delta moves exactly: the layer is what the XOR leaves, whatever the graphics are.
- Sprites: 4 sprites (2 x 2, 4-bit) a layer: a 32 x 32 square 4 pixels left of the first content column (the content is byte-aligned, so a nibble shift puts it in the square) and 1 line above; index 1 the class's fixed colour, index 2 the 1-pixel outline (beta 2; v_opt picks the option builds). Each layer has two pattern sets used in turn: a shown sprite's pattern is never rewritten. Depth: the order layers started (a later layer in front); B2: the latest draw in front.
- Start-up tail: the converter finds no place (SP in the top 16K); 53 bytes at 0x5B00 put back from the alt ROM (card patch.tail-restore), printer buffer kept; both builds boot with and without NEXLOAD.

## Verify (B2)
- Default 2: met: the hooks only add sprites; the figure XOR stores, the cube-top plotter 0x6E38, the colour writers 0x6E77, 0xC865, 0xA92A, 0x99A0 and the ROM's text stay on the ULA: the verify compares all RAM (the screen included) and every register at each hook return with the original's, byte for byte.
- Default 3: met: the latest draw in front (a draw that leaves its layer non-empty moves it to the end of the order list); the verify checks the order list against the model after every hook; negative control `depth by start order` caught.
- Default 4: met: one fixed colour a figure type from the table ccol (player 7, ball 7, snake 2, creature 2); no hook reads an attribute or the player's ink byte; the verify checks every sprite pixel's palette offset and index against the model at every hook, and a build painted in four other colours the same way.
- Default 5: met: hook `sprites_off` at the five CALLs of the ROM's CL-LINE that start a menu or title screen (0xD211, 0xDAF0, 0xDB62, 0xDC1F, 0xDFAC), `sprites_off_de` at the screen-third copy 0xDD11, `sprites_off_hl` at the clear after a lost life (0xADA7), `e_clr` at the level start 0xA65C: every layer emptied and every sprite hidden before the screen is replaced. Sites the recording never runs have unit cases from a state with figures shown; the free run that loses lives runs 0xADA7; both have a negative control.
- Menu screens are cleared by the ROM's CL-LINE and copied in by LDIR, not by the plotter: the title screen at frame 211 (0xDC1F) replaced a screen with figures shown, and in B1 their sprites stayed until the level start (frame 338). 0x99B0 writes paper bits only.
- Speed: the scan reads only the rows of the old box and the draw, the image is built at stride 8 from page-aligned tables, clear pattern rows known clear are skipped, and a pace window (hlib_pace, LEAN) holds each plotter call to the original's time: B x (223 + 49 C) + 5 T at 3.5 MHz. Beta 2 took the per-cell outline tables and segments out.
- R kept: the divergence check compares R at every hook return. Every hook reads R at its entry (R_ENTRY), adds the original's M1s (r_fix, bits 6:0) and sets it at its exit (R_EXIT). The plot hook reads R either side of pl_go, whose count is not fixed; the constants (plot 83, level start 122, CL-LINE 123, 0xDD11 and 0xADA7 122) come from the verifier's `add N` message. Negative control neg_r caught. The game never reads R: R is kept only because the divergence check compares it (no LD A,R run in 53577 frames).
- Pace (simulator, quick 1500 frames, beta 2): plot 2438 calls, mean 499 T added a call at 3.5 MHz (worst 6732), 821 T a frame: pace 0.988 (beta 1: 0.955); worst frame 1176: 11990 T by 7 calls. The count of passes in a free run with held keys (0.90) compares two different plays: the build loses its lives at other moments.
- Unit cases: plot 48, level start 8, menu 16 in the recording (0xDC1F) and 4 each at 0xDAF0, 0xDB62, 0xDFAC and 0xDD11 from a state with figures shown (all speeds; every sprite hidden after each).
- Look moment 1: frame 518 (build 518): the same screen, level 1; Pogo starts his first hop in dark white with a thin black outline, the cube showing between his legs; cubes, discs and HUD as the original, nothing left behind.
- Look moment 2: frame 818 (build 958): the same pyramid, another moment of play (the build has 25 points and lost a life: held UP leaves the outcome to the timing); Pogo on the top cube in the same dark white, a ball behind his head, a ball near the bottom solid with a white rim; the top cube shows its new yellow round him; nothing of the lost life left on screen.
- Look moment 3: frame 1118 (build 1344): the original shows Pogo hit by a ball with his speech balloon, the build the start of a later life: Pogo on the top cube, one ball on the cube below, each in its one colour; no sprite of the lives before.
- Look moment 4: frame 1418 (build 1576): the original has just drawn the pyramid again with no figure yet; the build shows Pogo hit, dark white, the game's red speech balloon beside him, the snake red with a black outline, one ball; the balloon and the top cube's corner by it as the game draws them.
- Pace start: 210-217:2
- Pace keys: K:UP
- Pace pass: 0x95D5
- Pace pass why: 0x95D5 is the main loop after its keyboard read (0x95D0 CALL 0x028E / DEC E / RET Z, then the movers from 0x95D5; JP 0x95D0 from 0xADDA); the dry run (600 frames after the start, K:UP held): original 490 passes from frame 438. Held K:LEFT + K:FIRE leaves the loop after one pass (the RET Z), so the keys are K:UP, the recording's first move.

## Hardware
- 2026-12-22, owner, real Next, beta 1: "Pogo has issues with sprites staying and cells not changing colours, the original game has a clever transparency effect which should be maintained, for pogo, only an outline is really needed to improve play."; "the pogo nooutline nex works very well - better than the original, BUT, pogo character loses the clever transparency efect of the lighter colored pillars"; "The sprites build was broken." (shown_on hardware). On the design: "1 taste call - the standing design is the default, but the engine needs to detect any clever transparency or see through effects. ... 2 - make this an NXC option."
- Sprites staying, first cause (measured, simulator): a lost life. The game clears every pixel itself (0xADA7, after 0xACFC) and draws the pyramid again without the plotter; no hook was there, so every figure of the lost life kept its layer and its sprite, and Pogo's start pose XORed with what was left of him to nothing, so he had no sprite. The recording's player hardly loses a life early on, so the B2 verify and the look at beta 1 did not show it; the look's pictures of a play that stands still (keys K:UP) did. Beta 2 patches 0xADA7 (`sprites_off_hl`), and the verify has a check of its own (`wiped`: the scenery under a figure turned over between two hooks) and a free run that loses lives; without the hook both lost lives are caught.
- Sprites staying, second cause (measured, simulator): beta 1 gave a draw to the first layer of its class whose box it touched. When two enemies touched, one was taken off in the other's layer: both layers then held a figure the game had taken off. Both rules run side by side over the recording: the same until frame 15135 (level 7), then the box rule held more figures than the game after 39097 of the recording's 157306 draws, and on 17203 it had no free layer left. With the record rule: no draw without a layer, no figure in two layers, at most 8 figures. The verify passed because its model joined draws by the same rule as the hook. Beta 2 joins a draw to its figure's own record, which the caller has pushed (0x9615, 0xB135: the record's address + 1, 6 bytes above the plotter's return address, 8 when a list entry is put on), and the verify fails when two layers of a class hold one figure.
- Cells not changing, cause: beta 1 filled each figure's box and drew its outline in the paper colours of the cells at the last draw, solid. A figure that stood still, or stood on a cube as it changed, kept the old colours over the new ones (seen in the pictures: a blue block under Pogo on a cube already yellow). `No figure outlines` had neither, which is why it played well. Beta 2 has no colour from a cell.


## Lessons
- [none: survey and notes only, no approach was tried and failed this stage] failed: none
- [kb lesson.xor-overlay-needs-no-state] worked (B1): per-figure XOR layers (each draw XORed into its figure's own window, the sprite built from what is left) follow XOR delta moves exactly, where a toggle list keyed by graphic never sees a figure taken off; 9980 draws verified with no difference.
- [kb lesson.caller-return-address-identifies-figure] worked (B1): the return address at (SP) on the plotter's entry splits its draws into 4 classes.
- [local: plotter row loop re-enters the patched entry] worked (B1): the DJNZ goes back to the routine's own first byte, so the hook runs a copy of the whole routine in the alt ROM and RETs to the caller.
- [local: this game's first site names collided on a prefix] failed (B1): two check runs refused: a site name that is the start of another, and a value site named figure.colour.
- [local: Pogo draws moves as XOR delta images] worked (A1): a census of the plotter's entry over the whole recording, the most used graphics drawn as bits, showed one image a frame that is the old pose XOR the new one: a figure is the XOR sum of its record's draws, which a model keyed by graphic never sees erased.

- [kb lesson.screen-writers-beyond-the-recording] worked in part (B2): five CL-LINE calls and the screen-third copy hooked, with unit cases at the four the recording never runs; the game's own clear after a lost life was missed, a hardware fault (Hardware, above).
- [kb lesson.blitter-tiny-copies-cpu] worked (B2): page-aligned nibble tables took the pattern build from most of 70900 T to about 1050 T a draw; 128 bytes a draw stay on the CPU.
- [local: draw rows only, not the window] worked (B2): scanning only the rows of the old box and the new draw cut the scan about four times; pace 0.820 to 0.992.
- [kb lesson.ld-a-r-means-preserve-r] worked (B2): the hooks keep R even though Pogo never reads it: the divergence check compares it at every hook return; a hook that replaces a routine of varying length reads R either side of the replayed original instructions.
- [local: dry-run default keys leave the main loop] failed (B2): the dry run's default held keys (LEFT + FIRE) left Pogo's main loop after one pass at 0x95D0 (RET Z after the keyboard read); K:UP and the pass 0x95D5 gave 490 passes.

- [kb lesson.mask-surround-paper-census] worked on the look, then failed on a real Next: "a figure crossing cells of different paper needs the surround per cell" passed a - g and kept old cell colours on screen; beta 2 has one fixed outline colour.

- [kb lesson.caller-return-address-identifies-figure] failed then worked: the class was right, the figure inside it (from the touched box) was not; the verify passed because its model used the hook's own rule. A model must take identity from the game (here the record the caller pushed), and the result needs a check of its own.
- [kb lesson.cell-sampled-colours-flicker] failed then worked: the paper-coloured outline and fill of beta 1 kept a cube's old colour over its new one; one fixed outline colour and no colour from a cell ended it, and took the per-cell tables and segments out of the hook.
- [kb lesson.see-through-effect-detect-provisional] worked: with the game's XOR pixels kept on the ULA, `Original see-through` is one option byte: the sprites hold the outline alone.

## Friction
- reuse: [none: no known routine resembled this game in the kb]
- retries: [none: no attempts lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
- scratch: [local: draw rows only, not the window] (B2) a 60-line profiler of the hook by label; run once, local only
- retries: [local: this game's first site names collided on a prefix] (B1) 2 check runs refused on notes tests (site name prefixes, a value site with a field name), not counted; no attempt lost
- scratch: [local: whole-recording census of every plotter call] 40 lines on nexclash.sk.replay_hook; rzx_census.py samples only one hit a frame

## Technique use
- patch.xor-overlay-keep-ula: used (B1): the game's XOR stays on the ULA, solid sprites over each figure's XOR layer
- patch.pace-limiter: used (B2): hlib_pace LEAN window around each plotter call, waited out to the original's per-call time
- patch.restore-speed: used (B2): the caller's speed put back before the wait
- patch.tail-restore: used (B1): the start-up tail at 0x5B00 put back from the alt ROM, printer buffer kept

## Lesson use
- lesson.xor-overlay-needs-no-state: helped: the layer is the XOR of the draws, but per figure (the delta images need it)
- lesson.caller-return-address-identifies-figure: helped: classes from the return address
- lesson.ld-a-r-means-preserve-r: helped: R kept at every hook return (the check compares it whether or not the game reads R)


- lesson.mask-surround-paper-census: corrected: a colour per cell passed the look and failed the owner's hardware test (beta 2: one fixed outline colour)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 B1 (bulk): engine pogo: plotter hook (per-figure XOR layers, 4 classes by return address, a copy of the plotter's rows in the alt ROM) and the level-start hook; quick window 5765 frames verified, 6 of 6 negative controls caught; pace 0.820 (B2).
- 2026-12-21 B2 (bulk): depth by latest draw, menu-screen hooks (6 sites), table-driven pattern build and row-only scan, pace window: simulator pace 0.992 (worst frame 0.870); 9 of 9 negative controls caught.
- 2026-12-22 B2 (bulk, after the unpark): every hook keeps R (entry R + the plotter rows' own M1s read either side + a constant); verify compares R; neg_r caught (10 of 10).
- 2026-12-22 B2 (bulk): outline and fill per cell (paper of the cell under each 4 pixels, BRIGHT papers as palette indices 2 - 7), clear pattern rows skipped where known clear; simulator pace 0.955; 12 of 12 negative controls caught; local look a - g passed.
