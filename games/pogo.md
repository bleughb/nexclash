# Pogo (48K, Ocean platform game: hop a pogo-stick figure over cubes)

Techniques: `patch.xor-overlay-keep-ula`, `patch.pace-limiter`, `patch.tail-restore`, `patch.restore-speed`

## Next session
Stage: B2 (bulk) 2026-12-24, version 1.2 (a lost life: Pogo whole in front of the figure on him, nothing cut or inked round the solid bubble): the game's own see-through look with an outline is the default (the owner's choice), solid figures an option. Inputs: pogo.z80 sha256 c91c14484ee6, pogo.rzx sha256 3bb8635c2e71 (53577 frames). Start with: hardware (a lost life, the goal cube).

## Snapshot and start (0b)
48K; PC 58 (0x003A); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 7. Plain: pogo.nex: tail at 0x5D10; 0x5B00-0x5BFF kept (2 bytes the game reads there, first 0x5B1D); simulated boot: OK (registers, RAM, ROM view, paging). 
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
- Roles: 0x9330 XORs a pre-shifted graphic (DE) of B rows by C bytes at H = x pixel, L = y line (address from 0x9500, 0x9338 XOR (HL) / 0x9339 LD (DE),A, row loop DJNZ back to 0x9330); no mask, no shift. A whole-recording census (157306 calls, at most 11 a frame) finds only figures: the player at (0x5DB4) from 0x9348 (ret 0x937A, 22x3), 0x9474 (ret 0x9490/0x94A5, 18x3 full poses, erase then draw), 0xA92A (ret 0xA946, 18x3), 0xA6B3 (the start pose); the enemy table 0x6C28 from 0x9600 (ret 0x9630/0x9648, 12x3, erase then draw); the object at (0x5DCB) from 0x9740 (ret 0x975D/0x978D, 21x3); the list from 0xB120 through the clipping entry 0xC300 (ret 0xB151/0xB17A, 21x3, from frame 5713). The player's moves are XOR DELTA images (old pose XOR new one): a figure is the XOR sum of every graphic its record has drawn, never one graphic. 0x6E38 XORs a cube-top diamond (from 0x6EDC and 0xAAE0/0xAB23) and colours it through 0x6E77: scenery, stays on the ULA. 0xC865 writes cell colours from 0xC7A8 and 0xC400. 0xA92A then sets the ink of the player's cells to (0x5DB6). Main loop: 0x95D0.
- Chosen: patch.xor-overlay-keep-ula. The game's XOR stores all stay, so the ULA screen and every screen read (0x99A0, 0xC8BF and others) are the original's; each figure's sprite comes from the XOR layer of its own record's 0x9330 stores. Rejected: patch.xor-shadow, patch.attribute-shadow, patch.scratch-redirect, patch.runtime-colour-map, patch.pixel-ownership (0x6E38 shares bytes with figures).
- Blitter evaluation: under 200 pattern bytes a frame, made pixel by pixel from XOR layers: below the crossover (lesson.blitter-tiny-copies-cpu); candidate: none.
- Defaults for this game: 1 every figure a sprite: the player, the enemy table 0x6C28 entries, the 0x5DCB object and the 0xB120 list entries, every 0x9330 caller, each figure's own layer; the speech bubble of a lost life (0xACA7) six sprites of its own, solid in every build; 2 scenery (the cube tops 0x6E38 and their colours 0x6E77, 0xC865), the HUD, score and text stay on the ULA; 3 depth: the later draw in front, the player over the others; 4 colour (changed for this game by the owner, 2026-12-23): the game's own see-through drawing inside a black outline; the option `Solid figures` has one fixed colour a figure type, never read from the screen (`CLASS_COL` in nexclash/pogo.py, `ccol` in the asm); 5 sprites off in menus, pause and windows: a sprite exists only while its figure's XOR layer is on the screen.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: none seen beyond the cube tops changing colour; any flash stays as the original (standing answer item a).
- Figure outline: shape: no figure has a mask; 1 pixel, up / down / left / right neighbours only, one fixed colour, black (asm `OUTLINE`); the NXC option `No figure outlines` gives the build without it (alone: the original's own picture)
- See-through: yes: every figure is XORed over the cubes with no mask and shows in the ink and BRIGHT bit of the cells it crosses: Pogo turns lighter on the BRIGHT face of a pillar, the cube tops show through the balls and the snake. The default since 2026-12-23 (the owner's choice, Hardware): the sprites hold only the outline, inside it the game's XOR pixels and cell colours show from the ULA. The solid design is the NXC option `Solid figures`; no `Original see-through` option: it is the default
- Attribute squares: kept: the game writes the player's ink (0x5DB6) into the cells he crosses and puts the cube's colours back itself (0xA92A), and that ink at the cells' own brightness is the effect the owner chose; every build keeps those writes. Not kept (1.2): the red ink round the speech bubble, and in the default the snake's red in Pogo's cells while the bubble is up.
- Player colour: chosen ink 3, bright 0: owner, 2026-12-23, "Yes, make see-through Pogo's standard" (more in Hardware; the default shows him in the game's own ink: 0x5DB6 holds 3, magenta, at every frame of the recording, dark or bright as the cells under him; `Solid figures` has him dark white, `Solid, Pogo magenta` in ink 3)
- New feature: Lost life: a solid speech bubble, Pogo whole
- New feature: The goal cube no longer flashes black marks
- Player figure: frame 5765, 144,40-159,59: the round figure with the legs that hops from cube to cube by the recording's keys; the plotter's caller 0x9348 draws him from (0x5DB4)
- Unconvertible: stays as the original and is listed (standing answer item d).
- Risk (A1): interrupts are mostly off (2215 of 15001 frames): pace is the game's own code time, so the hooks give back theirs (pace window); the printer buffer holds 2 bytes the game reads (0x5B1D), so the build needs keep_printer_buffer and a tail elsewhere.
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisited: 2026-12-24, 1.1: JNext beside the plain build, slow memory counted, the same keys by game update: 1.000, 0.999 and 1.000 over 600 updates from three level starts, game state equal at every update, lost lives and their bubbles included (1.0: 0.988, 0.987, 0.991). The solid build: 0.999. 1.2 (2026-12-26, same way): 0.999 over 600 updates and 1.004 over 40, as 1.1 from the same states; the check, 4,000 frames: 0.999.
- Known difference: the one pixel the original leaves where Pogo falls off the bottom gets an outline.
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator; emulator 1.1329)); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g); h not applicable (see-through); c not judged (every figure is too thin); d not judged (two first meet at frame 570, (124, 25): look there); 4 moments, pace 0.99 (simulator; emulator 1.1329); defer-to-owner (the owner may overturn it)

## B1 findings (build, 2026-12-21)
- Hooks: plotter.entry (JP e_pl): the hook does its layer work and runs the plotter's rows from a copy in the alt ROM (pl_go: the original's DJNZ loop would come back to the patched entry); the two ends of a list entry (0xB15D, 0xC326).
- Figures: one XOR layer per figure, a window of 5 screen bytes x 40 lines in state page 25. A draw goes to its own figure's layer: the class (the caller's return address at (SP): 17 return sites, 4 classes) and, for enemies and list entries, the game's record of it; else a new layer. A draw that does not fit moves the window (content kept). An empty layer ends its figure.
- Sprites: 4 sprites (2 x 2, 4-bit) a layer: a 32 x 32 square 4 pixels left of the first content column and 1 line above; index 2 the outline, index 1 (solid figures only) the class's fixed colour. Option bytes v_sol, v_nol, v_mag. Two pattern sets a layer, used in turn. Depth: the latest draw in front, the player over all.
- Start-up tail: the converter finds no place (SP in the top 16K); 53 bytes at 0x5B00 put back from the alt ROM (card patch.tail-restore), printer buffer kept; both builds boot with and without NEXLOAD.

## Verify (B2)
- Default 2: met: the hooks only add sprites; the game's own stores all stay on the ULA: the verify compares all RAM and every register at each hook return with the original's.
- Default 3: met: the latest draw in front; the verify checks the order list after every hook (negative control `depth by start order`).
- Default 4: not covered: the owner chose the game's own look as this game's default (2026-12-23, Hardware): each figure shows in the cells' colours, as the original draws it, inside an outline of one fixed colour. The option `Solid figures` meets it: one fixed colour a type from the table ccol (player 7, ball 7, snake 2, creature 2). The verify checks every sprite pixel's colour.
- Default 5: met: no figure goes before the original takes it off. `sprites_off` at the five CALLs of the ROM's CL-LINE that start a menu or title screen (0xD211, 0xDAF0, 0xDB62, 0xDC1F, 0xDFAC) runs the ROM routine first, then hides every sprite; `e_clr` at the level start 0xA65C and `sprites_off_hl` at the clear after a lost life (0xADA7) run the game's clearing loop themselves in the same time and hide each figure when the screen third that holds its lowest line is clear; `sprites_off_de` stands at the screen-third copy 0xDD11, which only runs after 0xDFAC. Checked: no sprite goes while its figure's pixels are lit.
- Menu screens are cleared by the ROM's CL-LINE and copied in by LDIR, not by the plotter: the title screen at frame 211 (0xDC1F) replaced a screen with figures shown, and in B1 their sprites stayed until the level start (frame 338).
- Speed: a pace window (hlib_pace, LEAN) holds each plotter call to the original's B x (223 + 49 C) + 5 T at 3.5 MHz. At the first of a move's two draws nothing is built or painted, and its rows run last in its window; in the default the second draw's rows run first: a figure is off the screen for 654 T in the hooks and some 350 T of the game's own code (about 5 lines), where the original leaves 4588 to 8012 T (20 to 36 lines).
- The speech bubble: the game stores (no XOR) 24 rows of 5 bytes from 0xAD00 at Pogo's place + 16, - 16 (0xACA7), a box cut out of the scenery and of Pogo's nose, and gives 5 x 4 cells red ink, scenery round the bubble too. `e_bub` stores nothing (it goes on at 0xACB1) and the ink (0xACBE) is AND 0xFF / OR 0: six sprites are the whole bubble, red, its holes black (the clear pixels no path joins to the outside, `bubtab`), in front of every figure, in every build. GAME OVER (0xDD8C, row 11) is printed over it: `e_over` cuts those cells out. It goes with the screen third under it (0xADA7, `bubhid`); at the menu's clear (0xDFAC, the ROM's CL-LINE, which has no place for a hook) the hook clears the lines itself in the ROM's order and hides it after five of eight passes.
- Pogo at a lost life (1.2, the default): the game stands still for two seconds with the figure that caught him XORed through him and his cells in the snake's red. `tidy` takes every figure that shares a cell with him (three at most) off the screen with one more XOR and shows it as six sprites behind him: its pixels in its type's one colour (`ccol`), the outline, nothing inside his shape. He stays the game's own pixels, see-through on the pillars; a cell with ink 2 gets his ink (0x5DB6), or, where it holds the cube's edge, the ink of the cube's other side. All of it, bubble too, is made first and shown at once below the lowest line it touches (`beam`), so no frame has half of it. The verify has its own model of the screen, cells and sprites and checks the video line of every change. It takes 20,000 to 45,000 T more than the game's store; the next delay repays up to the cap. The solid builds need no `tidy`.
- The debt repaid from the game's own delay: the figure walk runs a plain countdown (0xA633, 26 T a step, no port) for each empty place, about half of the game's time. `e_dly` shortens it by the plotter windows' debt, never by more. The time a hook spends outside its window (`T_OUT`, now 606) had not entered the debt: charged first. `dl_repay`: `hlib_debt_repay`, which a lean hlib_pace leaves out.
- Goal cube (0x5882 to 0x58C4): a wanted difference. The game paints it 12 times a second (0xC7F8, then 0x6DB0) and gives the lid's two lower cells black ink 300 T before the lid's ink: the beam there shows two black marks. `e_cube` (0xC814) writes the second value at once; memory, registers and time at the painter's RET are the original's. The verify checks every value the two cells hold on the way.
- R kept: the divergence check compares R at every hook return. Every hook reads R at its entry (R_ENTRY), adds the original's M1s (r_fix, bits 6:0) and sets it at its exit (R_EXIT). The constants come from the verifier's `add N` message. The game never reads R: R is kept only because the divergence check compares it (no LD A,R run in 53577 frames).
- Pace (simulator, whole replay): 1.1 0.998, worst frame 52241 (0.845) (1.0: 0.987).
- Divergence check (free, 1500 frames), 1.1: advisory: 35 of 61 differences timing, 26 an interrupt while the delay hook or its loop runs, placed only roughly. Windows from equal state: 1.001.
- Unit cases: plot 48, level start 8, menu 16 (0xDC1F) and 4 each at the sites the recording does not reach; the delay's debt 308, bubble 40, GAME OVER 40, bubble at the clears 24, a life lost with 0 to 4 figures on Pogo 24. The recording loses no life: only these and the free run see the bubble.
- Look moment 1: frame 518 (build 518): the same screen; Pogo on the third row, bright on the bright face and dark on the dark one as in the original, a thin black line round him.
- Look moment 2: frame 818 (build 948): the build at the start of a later life: Pogo on the top cube in his line; a ball caught inside its hook, half of its line up.
- Look moment 3: frame 1118 (build 1302): the original shows Pogo hit with his balloon, the build a later life, nothing left of the life before.
- Look moment 4: frame 1418 (build 1378): the original has just drawn the pyramid again; the build shows Pogo on the top cube and one ball.
- Pace third: busy 0.7539: drift (the game's random state depends on how long the menu ran): equal speed to update 300 (0.998), then two plays, the build's with one life lost more (a 2.4 s stop)
- Pace start: 210-217:2
- Pace keys: K:UP
- Pace pass: 0x95D5
- Pace pass why: 0x95D5 is the main loop after its keyboard read (0x95D0 CALL 0x028E / DEC E / RET Z). K:LEFT + K:FIRE leaves it after one pass, so the keys are K:UP.

## Hardware
- 2026-12-22, owner, real Next, beta 1: "Pogo has issues with sprites staying and cells not changing colours, the original game has a clever transparency effect which should be maintained, for pogo, only an outline is really needed to improve play."; "the pogo nooutline nex works very well - better than the original, BUT, pogo character loses the clever transparency efect of the lighter colored pillars"; "The sprites build was broken." (shown_on hardware). On the design: "1 taste call - the standing design is the default, but the engine needs to detect any clever transparency or see through effects. ... 2 - make this an NXC option."
- Sprites staying, first cause: a lost life. The game clears every pixel itself (0xADA7) and draws the pyramid again without the plotter; no hook was there, so every figure of the lost life kept its layer and its sprite. Beta 2 patches it, with a check (`wiped`).
- Second cause: beta 1 gave a draw to the first layer of its class whose box it touched; two enemies that met mixed layers (after 39097 draws). Beta 2 joins a draw to the figure's own record, which the caller has pushed (0x9615, 0xB135).
- Cells not changing: beta 1 filled each figure's box and drew its outline in the paper colours of the cells at the last draw. Beta 2 has no colour from a cell.

- 2026-12-23, owner, on pictures of beta 2 beside the original: "the three images you showd, pogo doesn't have the transparency effect of the original"; "jump character down some steps and you can see"; and, offered see-through as the default: "Yes, make see-through Pogo's standard, BUT, how? - you have showed translucent - some way of detecting the background and passing that through a coloured sprite is needed....the original changes the brightness / adopts the brightness". Beta 3: the effect is the Spectrum's own (a figure's pixels take the ink and BRIGHT bit of their cell), so the default leaves them on the ULA and the sprites add only the outline.
- Beta 3 beside the original: Pogo dark magenta on a dark face, bright on a BRIGHT one, outlined. As in the original: the cube-top edge shows in a body, balls are rings in the colours behind, two figures that meet mix.
- Beta 3 also mended: at a lost life the sprites went seven frames before the pixels; between a move's two draws the old sprites stay up.
- 2026-12-24, owner, on 1.0 (beta 3) on a real Next (KS3): "Pogo plays well...he goes dark and bright with the pillars, feels fast, BUT there seems to be some minor issues. The Speech bubble that happens when he dies, should NOT be see-through. and the hexagon just below the score / level 1 seems to have some glitches on occasion. This is a pass, but with a flag for a fix."
- The bubble: solid since 1.1. The hexagon is the goal cube; its marks are the original's own (108 of 19,428 frames, two emulators), gone since 1.1: none in 19,407 frames of the same runs; 1.2: none in 13,693 (JNext 9,733, OverSpec 3,960). When the screen is cleared after a lost life the cube is a cross for 3 or 4 frames, colours without pixels, as in the original.
- 2026-12-24, owner, on pictures of 1.1 at a lost life: "the speech bubble is disconnected , and pogo appears corrupted....- this could be a screen grab between frames, flag but pass". Not between frames: it stood for the bubble's 114 frames, in the original too (B1 findings: the red ink round it, the box over Pogo's nose, the snake through him). Mended in 1.2.
- Pogo cut within one frame in play (his magenta pixels under 3/4 of the frames about it, JNext, a picture every frame, the same keys): the original 16 of 5,451 frames, 1.1 16 of 5,463, 1.2 18 of 5,471: the beam between a move's two draws, one frame each; left.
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

- [local: a figure on the hero when the game stands still] worked (1.2): XOR mixing passes unseen in play, but a stop of two seconds shows it: there the layers split it again, the other figure a sprite behind.
- [kb lesson.pace-repay-own-delay-loop] worked (1.1): charging the time outside the window alone changed nothing in busy play, as no window had time left; the game's own delay took the debt.
- [kb lesson.see-through-effect-detect-provisional] failed then worked (1.1): "every figure see-through" was read for the speech bubble too, which is no figure: a picture stored over the scenery, whose signs have to be read.
- [kb lesson.flicker-vanish-check-original] worked (1.1): the owner's "glitches" on the goal cube were caught at the same rate in the original, before anything was changed; the cure: the final value stored at once.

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
- 2026-12-23: the default is the game's own see-through drawing in an outline, solid figures an NXC option (the owner's words: Hardware).

- 2026-12-24 (1.1): the speech bubble is solid in every build; the original's black marks on the goal cube are gone.
- 2026-12-26 (1.2): a lost life: nothing cut or inked round the bubble; in the default Pogo whole in front of the figure on him.

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 B1 (bulk): engine pogo, plotter and level-start hooks; 5765 frames verified, 6 of 6 negative controls caught; pace 0.820.
- 2026-12-21 B2 (bulk): menu-screen hooks, table-driven pattern build, row-only scan, pace window: pace 0.992; R kept (2026-12-22); outline and fill per cell: pace 0.955, passed.
- 2026-12-22 stage B2 (beta 2 after the owner's hardware test): pace 0.993; look a-h pass; no new survey.
- 2026-12-23 B2 (bulk), beta 3, passed at the first counted check.
- 2026-12-24 repair 1.1 after the owner's hardware pass.
- 2026-12-26 repair 1.2 after the owner's look at 1.1.
