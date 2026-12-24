# Pogo (48K, Ocean platform game: hop a pogo-stick figure over cubes)

Techniques: `patch.xor-overlay-keep-ula`, `patch.pace-limiter`, `patch.tail-restore`, `patch.restore-speed`

## Next session
Stage: B2 (bulk) 2026-12-24, version 1.1 (the speech bubble solid, the pace debt repaid): the game's own see-through look with an outline is the default (the owner's choice), solid figures an option. Inputs: pogo.z80 sha256 c91c14484ee6, pogo.rzx sha256 3bb8635c2e71 (53577 frames). Start with: hardware (a lost life). Open: whether the owner wants the original's own marks on the goal cube taken out (Hardware, 2026-12-24).

## Snapshot and start (0b)
48K; PC 58 (0x003A); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 7. Plain: pogo.nex: tail at 0x5D10 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (2 bytes the game reads there, first 0x5B1D); simulated boot: OK (registers, RAM, ROM view, paging). 
- Start-state warnings (survey): loader snapshot: a BASIC program is running (LOAD ""SCREEN$, RANDOMIZE USR 57064, USR 65464). Handled by: A1 and the build start from the USR target; B1's dry run boots from the snapshot.

## Suitability and coverage (stage 0)
Moving figures: likely (pixel memory redrawn through 87% of 300 s analysed). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: XOR plotter 0x9330 writes 68% of pixel bytes (13 CALL sites, some text); cube plotter 0x6E38 (attribute writer 0x6E77) shares pixels with figures. Interrupts mostly off: pacing is the game's own code run time. 6 self-modified instruction bytes. Clash CLEAR.
- unknown: screen names at 0xC31B, 0xDAF3, 0xDB65, 0xDD11 never ran; the loader start path (USR 57064/65464) is not covered by the scan.

## Patch plan (STANDARD 4-5)
- Routine 0x9330: figure plotter. Evidence: 0x9339 LD (DE),A
- Routine 0x6E38: other. Evidence: 0x6E52 LD (HL),A
- Routine 0x6E77: attribute writer. Evidence: 0x6E7B LD (DE),A
- Routine 0xC865: attribute writer. Evidence: 0xC86A LD (HL),A
- Routine 0xA92A: attribute writer. Evidence: 0xA955 LD (DE),A
- Roles: 0x9330 XORs a pre-shifted graphic (DE) of B rows by C bytes at H = x pixel, L = y line (address from 0x9500, 0x9338 XOR (HL) / 0x9339 LD (DE),A, row loop DJNZ back to 0x9330); no mask, no shift. A whole-recording census (157306 calls, at most 11 a frame) finds only figures: the player at (0x5DB4) from 0x9348 (path walker, ret 0x937A, 22x3), 0x9474 (ret 0x9490/0x94A5, 18x3 full poses, erase then draw), 0xA92A (ret 0xA946, 18x3; 0xA97E/0xA9AE/0xA9FD clipped at the top line), 0xA6B3 (the start pose); the enemy table 0x6C28 from 0x9600 (ret 0x9630/0x9648, 12x3, erase then draw); the object at (0x5DCB) from 0x9740 (ret 0x975D/0x978D, 21x3; 0x986D/0x9879 its last frames); the list from 0xB120 through the clipping entry 0xC300 (ret 0xB151/0xB17A, 21x3, from frame 5713). The player's moves are XOR DELTA images (old pose XOR new one): a figure is the XOR sum of every graphic its record has drawn, never one graphic. 0x6E38 XORs a cube-top diamond (from 0x6EDC and 0xAAE0/0xAB23) and colours it through 0x6E77: scenery, stays on the ULA. 0xC865 writes cell colours from 0xC7A8 and 0xC400. 0xA92A after its plot sets the ink of the player's cells to (0x5DB6), paper kept. Main loop pass: 0x95D0 (CALL 0x028E keyboard, then 0x9348, 0xA7D8, 0xAAB8, 0x6EDC, 0x96D2, 0x9600, 0x9740).
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x9338 XOR (HL) / 0x9339 LD (DE),A for every figure, 0x6E51 XOR (HL) for the cube tops; design.figures_in_front true). The game's XOR stores all stay, so the ULA screen and every screen read (0x99A0, 0xC8BF and others) are the original's; each figure's sprite comes from the XOR layer of its own record's 0x9330 stores. Rejected: patch.xor-shadow, patch.attribute-shadow, patch.scratch-redirect, patch.runtime-colour-map (mem.hook_page_slot_free false), patch.pixel-ownership (the cube-top XOR 0x6E38 shares bytes with figures).
- Blitter evaluation: under 200 pattern bytes a frame, made pixel by pixel from XOR layers: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none.
- Defaults for this game: 1 every figure a sprite: the player, the enemy table 0x6C28 entries, the 0x5DCB object and the 0xB120 list entries, every 0x9330 caller, each figure's own layer; the speech bubble of a lost life (0xACA7) six sprites of its own, solid in every build; 2 scenery (the cube tops 0x6E38 and their colours 0x6E77, 0xC865), the HUD, score and text stay on the ULA; 3 depth: the later draw in front, the player over the others; 4 colour (changed for this game by the owner, 2026-12-23): the game's own see-through drawing inside a black outline; the option `Solid figures` has one fixed colour a figure type, never read from the screen (`CLASS_COL` in nexclash/pogo.py, `ccol` in the asm); 5 sprites off in menus, pause and windows: a sprite exists only while its figure's XOR layer is on the screen; a level draw or screen clear empties the layers (B1 finds the clear).
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: none seen beyond the cube tops changing colour; any flash stays as the original (standing answer item a).
- Figure outline: shape: no figure has a mask (0x9338 XOR only); 1 pixel, up / down / left / right neighbours only, one fixed colour, black (asm `OUTLINE`); the NXC option `No figure outlines` gives the build without it (alone: the original's own picture)
- See-through: yes: every figure is XORed over the cubes with no mask (0x9338 XOR (HL)) and shows in the ink and BRIGHT bit of the cells it crosses: Pogo turns lighter on the BRIGHT face of a pillar, the cube tops show through the balls and the snake. The default since 2026-12-23 (the owner's choice, Hardware): the sprites hold only the outline, inside it the game's XOR pixels and cell colours show from the ULA. The solid design is the NXC option `Solid figures`. The toolkit's line for an `Original see-through` option is left out: that look is the default here
- Attribute squares: kept: the game writes the player's ink (0x5DB6) into the cells he crosses and puts the cube's colours back itself (0xA92A), and that ink at the cells' own brightness is the effect the owner chose; every build keeps those writes. Under `Solid figures` the sprite covers them
- Player colour: chosen ink 3, bright 0: owner, 2026-12-23, "Yes, make see-through Pogo's standard" (more in Hardware; the default shows him in the game's own ink: 0x5DB6 holds 3, magenta, at every frame of the recording, dark or bright as the cells under him; `Solid figures` has him dark white, `Solid, Pogo magenta` in ink 3)
- Player figure: frame 5765, 144,40-159,59: the round figure with the legs that hops from cube to cube by the recording's keys; the plotter's caller 0x9348 draws him from (0x5DB4)
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Risk (A1): interrupts are mostly off (2215 of 15001 frames): pace is the game's own code time, so the hooks give back theirs (pace window); the printer buffer holds 2 bytes the game reads (0x5B1D), so the build needs keep_printer_buffer and a tail elsewhere.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisited: 2026-12-24, 1.1: SPEED
- Speed revisit (1.0): 2026-12-23, pace 0.9942 (simulator; emulator 1.1329) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator; emulator 1.1329); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g); h not applicable (the game is set see-through); c not judged: the outline's shape: no figure shows it clearly (every figure is too thin); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 570, (124, 25): look there); 4 moments, pace 0.99 (simulator; emulator 1.1329); defer-to-owner (the owner may overturn it)

## B1 findings (build, 2026-12-21)
- Hooks: plotter.entry (JP e_pl): the hook does its layer work and runs the plotter's rows from a copy in the alt ROM (pl_go: the original's DJNZ loop would come back to the patched entry); the screen clears and menu screens (Default 5); the two ends of a list entry (0xB15D, 0xC326). The ULA is the original's byte for byte.
- Figures: one XOR layer per figure, a window of 5 screen bytes x 40 lines in state page 25. A draw goes to its own figure's layer: the class (the caller's return address at (SP): 17 return sites, 4 classes) and, for enemies and list entries, the game's record of it; else a new layer. A draw that does not fit moves the window (content kept). An empty layer ends its figure.
- Sprites: 4 sprites (2 x 2, 4-bit) a layer: a 32 x 32 square 4 pixels left of the first content column and 1 line above; index 2 the outline, index 1 (solid figures only) the class's fixed colour. Three option bytes, v_sol, v_nol and v_mag, one a menu line. Two pattern sets a layer, used in turn: a shown pattern is never rewritten. Depth: the latest draw in front, the player over all.
- Start-up tail: the converter finds no place (SP in the top 16K); 53 bytes at 0x5B00 put back from the alt ROM (card patch.tail-restore), printer buffer kept; both builds boot with and without NEXLOAD.

## Verify (B2)
- Default 2: met: the hooks only add sprites; the figure XOR stores, the cube-top plotter 0x6E38, the colour writers 0x6E77, 0xC865, 0xA92A, 0x99A0 and the ROM's text stay on the ULA: the verify compares all RAM (the screen included) and every register at each hook return with the original's, byte for byte.
- Default 3: met: the latest draw in front (a draw that leaves its layer non-empty moves it to the end of the order list); the verify checks the order list against the model after every hook; negative control `depth by start order` caught.
- Default 4: not covered: the owner chose the game's own look as this game's default (2026-12-23, Hardware): each figure shows in the cells' colours, as the original draws it, inside an outline of one fixed colour. The option `Solid figures` meets it: one fixed colour a type from the table ccol (player 7, ball 7, snake 2, creature 2). The verify checks every sprite pixel's palette offset and index against the model at every hook, in the default, the option builds and a painted build. No hook reads an attribute or the player's ink byte.
- Default 5: met: no figure goes before the original takes it off. `sprites_off` at the five CALLs of the ROM's CL-LINE that start a menu or title screen (0xD211, 0xDAF0, 0xDB62, 0xDC1F, 0xDFAC) runs the ROM routine first, then hides every sprite; `e_clr` at the level start 0xA65C and `sprites_off_hl` at the clear after a lost life (0xADA7) run the game's clearing loop themselves in the same time (they go on after it, so that the registers at the hook's end are the game's) and hide each figure when the screen third that holds its lowest line is clear; `sprites_off_de` stands at the screen-third copy 0xDD11, which only runs after 0xDFAC. Unit cases for the sites the recording never runs, a free run that loses lives, and a check that fails when a sprite goes while its figure's pixels are still lit, with a negative control.
- Menu screens are cleared by the ROM's CL-LINE and copied in by LDIR, not by the plotter: the title screen at frame 211 (0xDC1F) replaced a screen with figures shown, and in B1 their sprites stayed until the level start (frame 338). 0x99B0 writes paper bits only.
- Speed: only the rows of the old box and the draw are scanned, the image is built from page-aligned tables, pattern rows known clear are skipped, and a pace window (hlib_pace, LEAN) holds each plotter call to the original's B x (223 + 49 C) + 5 T at 3.5 MHz. At the first of a move's two draws nothing is built or painted, and its rows run last in its window; in the default the second draw's rows run first: a figure is off the screen for 654 T in the hooks and some 350 T of the game's own code (about 5 lines), where the original leaves 4588 to 8012 T (20 to 36 lines).
- The speech bubble (1.1): the game stores (no XOR) 24 rows of 5 bytes from 0xAD00 at Pogo's place + 16, - 16 (0xACA7, CALL 0xAF00), then gives 5 x 4 cells red ink with their own paper, so the holes of the picture (its signs) show the scenery. `e_bub` makes six sprites from the game's own picture just before that: its pixels red, its holes black (the clear pixels no path joins to the outside, `bubtab`), in front of every figure, in every option build. Nothing is written over it but GAME OVER (0xDD8C, row 11, columns 11 to 19): `e_over` leaves those cells out of the sprites. It goes with the screen third under it at 0xADA7; at the menu's clear (0xDFAC, the ROM's CL-LINE, line 0 of every row first) the hook clears the lines itself in the ROM's order and hides the bubble after five of eight passes, as the ROM's loop has no place for a hook and left the bubble alone on a black screen for a frame.
- The debt repaid from the game's own delay (1.1): the figure walk runs a plain countdown (0xA633, HL steps of 26 T: DEC HL / LD A,H / OR L / JR NZ, no port, nothing stirred) for each empty place, about half of the game's time. `e_dly` makes it shorter by the debt of the plotter windows, never by more. The time a hook spends outside its window (some 360 T a call, `T_OUT` 256 before, now 606) had never entered the debt, so no later window could repay it: measured first, then charged. The bubble's time (some 11,000 T) goes to the same debt. hlib_pace's `hlib_debt_repay` is left out of a lean library, so the hook has its own copy (`dl_repay`).
- Goal cube (0x5882 to 0x58C4, under the score): the game paints it again 12 times a second (0xC7F8, then 0x6DB0); from 0xC814 to 0x6DD9 (about 300 T) the two lower corners of its lid have black ink. When the beam is there (lines 40 to 47) one frame shows two short black marks. The original does it as often as every build; no hook runs in that code, none writes its cells (the verify compares all RAM; negative control `a hook changes the goal cube's colours`).
- R kept: the divergence check compares R at every hook return. Every hook reads R at its entry (R_ENTRY), adds the original's M1s (r_fix, bits 6:0) and sets it at its exit (R_EXIT). R is read either side of the plotter's rows and the clearing loops; the constants come from the verifier's `add N` message. The game never reads R: R is kept only because the divergence check compares it (no LD A,R run in 53577 frames).
- Pace (simulator, quick 1500 frames, beta 3): plot 2438 calls, mean 411 T added a call at 3.5 MHz (worst 7134), 678 T a frame: pace 0.990 (beta 2: 0.988, beta 1: 0.955); solid figures 0.990. Over the recording's first 20000 frames (levels 1 to 8, 46595 calls): 928 T a frame, pace 0.987, worst frame 18225: 12001 T by 9 calls (0.853).
- Divergence check (free, 1500 frames, 1431 passes): PASS, every difference is timing (the frame counter 0x5C78); pace over windows started from equal state 0.994.
- Pace in an emulator (JNext, both builds made from the recording's state at a level start, 600 game updates of random hops, the game state equal at every update): level 1, 1.26 percent slower than the original (ratio 0.987), solid figures 1.65 percent (0.984); from level 4 the two plays part at update 43, no figure. A run from the menu gives no figure: the game's random state depends on how long the menu ran, so original and build play two different games.
- Unit cases: plot 48, level start 8, menu 16 in the recording (0xDC1F) and 4 each at 0xDAF0, 0xDB62, 0xDFAC, 0xDD11 and 0xADA7 from a state with figures shown (all speeds; every sprite hidden after each).
- Look moment 1: frame 518 (build 518): the same screen, level 1; Pogo waits on the third row in the game's magenta, bright on the bright face and dark on the dark one as in the original, his eyes and mouth black, a thin black line round him.
- Look moment 2: frame 818 (build 956): the same pyramid, another moment of play (held UP leaves the outcome to the timing); Pogo on the top cube with a ball on his head, both the game's own pixels mixed as the original mixes them, no outline of the ball cut into him; a ball below, a clear black ring with the cube's colours in it.
- Look moment 3: frame 1118 (build 1307): the original shows Pogo hit with his balloon, the build the start of a later life: Pogo on the top cube, two balls with their black lines; nothing left of the life before.
- Look moment 4: frame 1418 (build 1389): the original has just drawn the pyramid again with no figure yet; the build shows Pogo on the top cube and one ball, each in its line.
- Pace third: quiet 0.5446: drift: at update 135 the first ball starts in the build and not yet in the original (0x6C29 to 0x6C2E differ, equal up to 133); then two plays: the original loses lives at updates 207 and 519, the build at 588, so the build's 2.4 s balloon and redraw pause (window 581 to 600: 2710 ms against 304) falls into the quiet third
- Pace start: 210-217:2
- Pace keys: K:UP
- Pace pass: 0x95D5
- Pace pass why: 0x95D5 is the main loop after its keyboard read (0x95D0 CALL 0x028E / DEC E / RET Z). Held K:LEFT + K:FIRE leaves the loop after one pass (the RET Z), so the keys are K:UP, the recording's first move.

## Hardware
- 2026-12-22, owner, real Next, beta 1: "Pogo has issues with sprites staying and cells not changing colours, the original game has a clever transparency effect which should be maintained, for pogo, only an outline is really needed to improve play."; "the pogo nooutline nex works very well - better than the original, BUT, pogo character loses the clever transparency efect of the lighter colored pillars"; "The sprites build was broken." (shown_on hardware). On the design: "1 taste call - the standing design is the default, but the engine needs to detect any clever transparency or see through effects. ... 2 - make this an NXC option."
- Sprites staying, first cause (measured, simulator): a lost life. The game clears every pixel itself (0xADA7) and draws the pyramid again without the plotter; no hook was there, so every figure of the lost life kept its layer and its sprite. The recording loses no life there, so the verify did not show it. Beta 2 patches 0xADA7, and the verify has a check of its own (`wiped`: the scenery under a figure turned over between two hooks) and a free run that loses lives.
- Sprites staying, second cause (measured, simulator): beta 1 gave a draw to the first layer of its class whose box it touched. When two enemies touched, one was taken off in the other's layer: from frame 15135 (level 7) on, after 39097 of the recording's 157306 draws. The verify passed because its model used the hook's own rule. Beta 2 joins a draw to its figure's own record, which the caller has pushed (0x9615, 0xB135).
- Cells not changing, cause: beta 1 filled each figure's box and drew its outline in the paper colours of the cells at the last draw; a figure on a cube as it changed kept the old colours over the new ones. Beta 2 has no colour from a cell.

- 2026-12-23, owner, on pictures of beta 2 beside the original: "the three images you showd, pogo doesn't have the transparency effect of the original"; "jump character down some steps and you can see"; and, offered see-through as the default: "Yes, make see-through Pogo's standard, BUT, how? - you have showed translucent - some way of detecting the background and passing that through a coloured sprite is needed....the original changes the brightness / adopts the brightness". Beta 3: nothing is detected or mixed. The original's effect is the Spectrum's own: a figure's pixels take the ink and the BRIGHT bit of the cell they lie in, so the default leaves them on the ULA and the sprites add only the outline.
- Beta 3 against the original (an emulator, both from the recording's state at the starts of levels 1, 4 and 7, its joystick fed to both, 900 consecutive frames each; a disc ride, a level change, all lives lost): Pogo is dark magenta on a dark face and bright on a BRIGHT one, as in the original, with the outline round him. As in the original, and hidden by `Solid figures`: a figure that crosses a cube-top edge shows the edge in its body for a few frames; the balls are rings in the colours behind them; a creature's cells turn blue, green or grey where the game does not repaint them; two figures that meet mix. A moving figure still loses its body for a frame now and then, less often than in the original; with solid figures it does not.
- Found on an emulator on beta 2, mended in beta 3 in every build: 1. a lost life: the sprites went at the start of the game's clearing loop, which first runs through the ROM's 16K for seven frames with the old picture up: Pogo turned from solid white into the game's magenta drawing. They now go with the pixels. 2. a figure cut, or in the game's own colours, for one picture: a move is two draws, and between them the sprites were off or held both poses. The old sprites now stay until the second draw.
- 2026-12-24, owner, on 1.0 (beta 3) on a real Next (KS3): "Pogo plays well...he goes dark and bright with the pillars, feels fast, BUT there seems to be some minor issues. The Speech bubble that happens when he dies, should NOT be see-through. and the hexagon just below the score / level 1 seems to have some glitches on occasion. This is a pass, but with a flag for a fix."
- The bubble: mended in 1.1 (B1 findings). Looked at on two emulators, a picture every frame, beside the original: BUBBLES
- The hexagon: the goal cube. HEXAGON Left as it is; every other odd frame of it is the original's own clear and redraw at a lost life.
- Counted over 760 frames each from the starts of levels 1, 4 and 7, frames in which red pixels (snake, creatures, but also the turning discs) drop by more than 40 and come back: original 16, 48, 27; beta 2 solid 14, 49, 51; beta 3 solid 1, 0, 1; beta 3 default 11, 19, 19, most of them the discs.
- Mended in beta 3's design: the outline of a ball behind Pogo cut lines through him, as his body is no sprite now. A figure whose box meets the box of one in front of it goes without its outline until they part (`vis`).

## Lessons
- [kb lesson.xor-overlay-needs-no-state] worked (B1): per-figure XOR layers (each draw XORed into its figure's own window, the sprite built from what is left) follow XOR delta moves exactly, where a toggle list keyed by graphic never sees a figure taken off.
- [kb lesson.caller-return-address-identifies-figure] worked (B1): the return address at (SP) on the plotter's entry splits its draws into 4 classes.
- [local: Pogo draws moves as XOR delta images] worked (A1): a census of the plotter's entry over the whole recording showed one image a frame that is the old pose XOR the new one.

- [kb lesson.screen-writers-beyond-the-recording] worked in part (B2): five CL-LINE calls and the screen-third copy hooked, with unit cases at the four the recording never runs; the game's own clear after a lost life was missed, a hardware fault (Hardware, above).
- [kb lesson.blitter-tiny-copies-cpu] worked (B2): page-aligned nibble tables took the pattern build from most of 70900 T to about 1050 T a draw; 128 bytes a draw stay on the CPU.
- [kb lesson.ld-a-r-means-preserve-r] worked (B2): the hooks keep R even though Pogo never reads it: the divergence check compares it at every hook return.

- [kb lesson.mask-surround-paper-census] worked on the look, then failed on a real Next: "a figure crossing cells of different paper needs the surround per cell" passed a - g and kept old cell colours on screen; beta 2 has one fixed outline colour.

- [kb lesson.caller-return-address-identifies-figure] failed then worked: the class was right, the figure inside it (from the touched box) was not; the verify passed because its model used the hook's own rule. A model must take identity from the game (here the record the caller pushed).
- [kb lesson.cell-sampled-colours-flicker] failed then worked: the paper-coloured outline and fill of beta 1 kept a cube's old colour over its new one; one fixed outline colour ended it.
- [kb lesson.see-through-effect-detect-provisional] failed then worked (beta 3): with outlines alone, the outline of a figure behind cuts through the body of the one in front, which is no sprite any more; hiding the outline of the figure behind while their boxes meet ended it. Seen only at a lost life, at no moment of the look.

- [kb lesson.screen-writers-beyond-the-recording] failed then worked (beta 3): a clear was hooked at its first instruction and hid the figures there, seven frames before the loop reached the screen; hiding each figure when its part of the screen is clear, and a check that no sprite goes while its pixels are lit, ended it.
- [kb lesson.xor-overlay-needs-no-state] worked (beta 3): the sprites of the old pose stay up until the second draw, and with see-through bodies the first draw's rows run last and the second's first: the figures blink less than in the original.

- [kb lesson.pace-repay-own-delay-loop] worked (1.1): charging the time outside the window alone changed nothing in busy play, as no window had time left; the game's own delay took the debt.
- [kb lesson.see-through-effect-detect-provisional] failed then worked (1.1): "every figure see-through" was read for the speech bubble too, which is no figure: a picture stored over the scenery, whose signs have to be read.
- [kb lesson.flicker-vanish-check-original] worked (1.1): the owner's "glitches" on the goal cube were caught at the same rate in the original, before anything was changed.

## Friction
- reuse: [none: no known routine resembled this game in the kb]
- retries: [none: no attempts lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: no command done by hand]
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

- lesson.pace-window-overhead: helped (1.1): the leak was the window's own time
- lesson.mask-surround-paper-census: corrected: a colour per cell passed the look and failed the owner's hardware test (beta 2: one fixed outline colour)

## Design changes
- 2026-12-23: the default is the game's own see-through drawing inside an outline, solid figures an NXC option (the owner's words: Hardware); three option bytes in place of one, so the options can be on together.

- 2026-12-24 (1.1): the speech bubble of a lost life is solid in every build, the default included (the owner's words: Hardware); the pace debt is repaid from the game's own delay.

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 B1 (bulk): engine pogo, plotter and level-start hooks; 5765 frames verified, 6 of 6 negative controls caught; pace 0.820.
- 2026-12-21 B2 (bulk): menu-screen hooks, table-driven pattern build, row-only scan, pace window: pace 0.992; R kept (2026-12-22); outline and fill per cell: pace 0.955, passed.
- 2026-12-22 stage B2 (beta 2 after the owner's hardware test: sprites off when a life is lost, layers keyed by the game's records, fixed colours, 1-pixel outline, two new options; strict-window pace 0.993; look a-h pass): survey skipped: redo, no new survey.
- 2026-12-23 B2 (bulk), beta 3, passed at the first counted check: the see-through look the default, solid figures and Pogo in magenta options; figures go with the picture; no gap between a move's two draws.
- 2026-12-24 repair 1.1 after the owner's hardware pass: bubble hook, GAME OVER cut, menu clear; the speed trial taken in (T_OUT 606, delay hook); the goal cube found to be the original's own.
