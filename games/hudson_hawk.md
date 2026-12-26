# Hudson Hawk (128K, Ocean 1991 flick-screen platform caper)

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2, beta 3 (figures go when the original's go at room changes, lost lives and messages). Inputs: hudson_hawk.z80 sha256 fcb7f971630a, hudson_hawk.rzx sha256 a01b87d5c83f, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B2).

## New features
- New feature: Joystick, Sinclair 1 (option)

## Snapshot and start (0b)
128K; PC 40583 (0x9E87, inside the IM 2 handler's call); IM 2, DI, I = 0x80; SP 0x5CF6; border 7; 7FFD 0x1F (bank 7 at C000, shadow screen on show; BANKM says bank 0: saved mid bank swap, name 0xC000+ addresses by bank). Plain: hudson_hawk.nex: tail at 0x5B01 (128 bytes no instruction read or wrote over the recording); simulated boot: not run: nextboot.check models 48K start-up only.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview: Hawk, guards, dogs and thrown items moving over one-colour scenery in a 192x128 play window). GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (person's recording, first 15000 of 99414 frames surveyed; no open call below machine-played)
- Decision: suitable
- Snapshot code: 23 code bytes differ from the clean dump (Hudson Hawk (1991)(Ocean)(128K).z80), all operands the game itself rewrites in play, no trainer: 0x89A2 (the wait loop's CALL target, stored at 0x8932) and 22 CP n operands at 0x8FF1-0x9049 (written by 0x8E22). Keep.

## Observations (basis; scope: this recording)
- observed: 0x9ED7 (LDI run of 24) copies 80% of the pixel bytes from the buffer 0x6000-0x6D7F to the screen not on show; DOUBLE BUFFER: the shown screen flips (7FFD bit 3, OUT at 0x9ED4) in 3154 frames. Buffer writers 0x9FFB, 0xA029 (under 0x9FC3), 0xA16E, 0xA050. Figure plotter leads: 0xA4A1 (3143 calls), 0xA797 (6130 calls, from 0xA77D). Other copiers 0x8A9E, 0x8A2A (32-223 x 0-127); 0xBD85 HUD writer. Pacing: IM 2 (I=0x80, vector -> 0x8181, handler calls 0x9E87), pace frame-wait. R: LD A,R at 0xA1D0, no LD R,A. Clash CLEAR (3.6% of frames, worst 56 cells).
- inferred: figures are drawn into the hidden screen after the buffer copy (0xA4A1 / 0xA797 run under the same callers as 0x9ED7), so sprites commit at the 7FFD flip (lesson 128k-screen-bank-double-buffer).
- unknown: levels past the recording.

## Patch plan (STANDARD 4-5)
- Routine 0x9ED7: screen copier. Evidence: 0x9F05 LDI
- Routine 0xA585: figure plotter. Evidence: 0xA650 LD (DE),A
- Routine 0xA4A1: figure plotter. Evidence: 0xA650 LD (DE),A
- Routine 0xA797: figure plotter. Evidence: 0xA6A0 LD (DE),A
- Routine 0xA6E7: other. Evidence: 0xA788 LD (HL),C
- Routine 0x9EBC: other. Evidence: 0x9EC1 LD (0x70D3),A
- Render model (read with dis): a double-buffered 128K screen. Each pass of the main loop (0x8C2C EI / HALT) 0x9EBC flips 7FFD bit 3 (0x9ED4) and 0x9ED7 copies the clean play-area buffer 0x6000-0x6D7F (192x128 pixels, columns 4-27) into the screen NOT on show; the figures are drawn on that copy: 0xA4A1 the hero (record 0x7107-0x710E, graphics in bank 6), 0xA6E7 walks 19 object records of 13 bytes at 0x6F00 and calls 0xA797 (graphics in bank 4 or 6, tables 0x765B / 0x783B), 0xA3C8 one more object (0x70F9-0x70FC, bank 4). All enter one plot core at 0xA585: it pre-shifts graphic and mask into 0x5E00 (width, rows, mask / graphic pairs), pages bank 7 back (0xA627) and stores (AND mask, OR graphic) into the hidden screen at 0xA650, or mirrored through the 0x5D00 byte-reverse table at 0xA6A0, clipped to columns 4-27. The plotters write no attributes: a figure takes the colour of the area it is in. HUD, lives and energy bar are drawn by other code and stay on the ULA.
- Chosen: none: no shared card fits as it stands; own design below. Rejected: patch.ink-rectangle-sprites (no attribute store), patch.xor-overlay-keep-ula (masked AND/OR, not XOR), patch.scratch-redirect, patch.attribute-shadow, patch.xor-shadow (mem.hook_page_slot_free false), patch.pixel-ownership (every pass redraws over a fresh copy; settled at B1 by the hookdiff).
- Engine design (since beta 2): one hook where the core has built its pair buffer (0xA62C, after the bank 7 page): the core's own pointer HL stands past the graphic it read, which with the rows names the image; that image's ready patterns (nexclash/hudson_hawk_art.py makes them once, at build time, from the graphics in banks 4 and 6, which no code writes over the whole recording: MD5s compared every 250 frames) go into the sprite half no one sees; D / E and the carry (mirror) give the place. The two screen stores (0xA650, 0xA6A0) are reads (lesson.nop-stores-keep-timing). Sprites commit at the 7FFD flip (0x9ED4, lesson 128k-screen-bank-double-buffer), stay on show and stretch with the picture at the wipes (## Wipes and messages), and the clip window is the play area (columns 4-27, rows 0-127).
- Sprite look (owner rules 2026-12-21, 2026-12-22): a body solid inside its shape, a 1-pixel outline (up, down, left, right) in one colour, everything else see-through to the scenery on the ULA.
- Depth (owner rule): figures drawn later are in front: sprite numbers in the core's call order each pass (hero 0xA4A1, objects 0xA6E7, item 0xA3C8 as they run).
- Speed (owner rule): the hooks run at 28 MHz, padded to the original's time where the game times itself (frame HALT at 0x8C2D); the patterns are ready-made, one OTIR a tile; overall timing stays the original's.
- Defaults (A1 step 3): 1 every figure a sprite, from every caller of the core 0xA585 (0xA4A1, 0xA797, 0xA3C8); 2 scenery, HUD, score, lives, energy bar and text stay on the ULA; 3 depth: draw order, later in front; 4 colour: one fixed colour per figure type, Hawk dark white (the core writes no attributes); 5 sprites off on the title, menus and screen changes.
- See-through effect: no: the plotter masks every figure (AND mask, OR graphic, 0xA650 / 0xA6A0), so no scenery ink shows through one; its body wears the paper of the cells it crosses, which is the colour clash the owner turned down for this game after the board test (## Hardware)
- Player colour: dark white
- Player figure: frame 2306, 121,48-140,67: Hawk in mid-jump, plotted by 0xA4A1 from the hero record 0x7107 the keys move (the recording's keys move this figure in every room)
- Figure outline: mask: the game's masks clear a surround round most figures (1 pixel, corners filled); figoutline.trim takes it off and every figure, those without a surround too, gets the 1-pixel up / down / left / right outline in dark white (asm COL_LINE); NXC option `No figure outlines`: pattern data alone (figpaint)
- Paintable: black lines 1, fill 2, outline 3; 4-15 free.
- Figure mask: money bag frame all 2,6-12,13 body: the bag itself (image 4:D1F4): the game's own mask covers it, so the original shows no scenery in it
- Joystick: sinclair1: the game reads no Kempston port; its menu line 2 (JOYSTICK) selects the key table 0xA21D, half-row EF: 7 right, 6 left, 9 up, 8 down, 0 fire, the Sinclair 1 keys, so the Next's Sinclair 1 mode plays it with no patch; NXC option `Joystick: Sinclair 1`, off by default
- Effects: anything drawn by other code than the core 0xA585 stays on the ULA as the original (standing answer).
- Blitter evaluation: not used in the first build: the figures become hardware sprites and the timing stays the original's; the 0x9ED7 copy (66.5k T a pass) is the one DMA candidate.
- Design asks: effects, colour none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

- Blitter evaluation: CPU: the plot hook (0.80 calls a frame mean, 6 at worst) sends 128 ready bytes a 16 x 16 tile with OTIR, 336 T a tile in 3.5 MHz time, about 4 tiles a plot; a DMA would save about 200 T a tile, but the hook already runs under the original's time and a DMA would need its own answer to the interrupt that pages slot 0 away. The other hooks write NextRegs and a few patterns. The game's own 0x9ED7 copy is the game's timing: kept on the CPU (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); no DMA job, so no core 3.03.00 DDMA gate.
- Default 1: met: every figure through the plot core 0xA585 (callers 0xA4A1 hero, 0xA797 objects from 0xA6E7, 0xA3C8 item) becomes sprites (16 x 16 tiles), 5,129 plots in 6400 frames, sprite pixels equal to the plotted figures (body and outline worked out from the core's own pair buffer, not from the build's tables) at every one of 1,081 flips.
- Default 2: met: scenery, HUD, score, lives and energy bar stay on the ULA: the core's two screen stores became reads, no other screen byte changes (verify: memory identical at every hook).
- Default 3: met: depth follows the core's call order each pass (sprite numbers in plot order, later in front).
- Default 4: met: one fixed colour per figure type, chosen once when the build is made (owner 2026-12-22, ## Hardware). The colour belongs to the image, so a figure keeps it in every pose and facing: nexclash/hudson_hawk_art.py `TYPES` (Hawk, the ball, things to take, dogs, steam, wheels, arrows, stars, hands and props dark white; birds, drips, cameras, shots, guards, cooks, robots and jumpers cyan; riders, throwers, gunmen, nuns and ropes yellow; bombs, porters, busts and mice bright white; the last guard bright cyan), each picked once from the original's papers in the whole recording (99,414 frames, 83,123 plots); black lines, dark white outline. The core writes no attributes, so no figure has colours of its own to follow, and no item leaves an attribute square. To change one after a board test: one word in `TYPES`; a paint file changes single pixels. Verify: 5,129 plots each its type's one colour; negatives "colour changes between moments" and "body colour off by one" caught.
- Default 5: met: no sprite on the title, the menus and the message screens (nothing is plotted there, and the clear of the hidden screen drops the sprites made for it). At a room change or a lost life the figures go when the original's go, no sooner: ## Wipes and messages (beta 3; beta 2 hid every sprite at the wipe's first step, two frames before the grey flash). Negatives "sprites hidden before the wipe" (beta 2's fault) and "sprites kept at a wipe" caught.
- Pace start: 395:3; 515:7; 535:6; 543:6; 617:9; 641:K; 654:I; 678:N; 742:N; 797:7; 819:6; 838:9; 855:8; 876:0; 924:Q; 933:A; 978:Y; 1160:5; 1274:0; 1350-1354:0
- Pace keys: 7,9
- Pace pass: 0x8C31
- Pace: hooks at 28 MHz. The core's store loop, whose stores are reads in this build, is skipped (e_skip / e_skipm at 0xA63F / 0xA681: they set what the loop leaves); a pad at the caller's speed (rows x the row's M1s / 8 turns of 34 T) brings a plot to 358 T under the original (whole recording; mean 214 T a frame under). The game paces itself by EI / HALT once a pass (about 4.4 frames in play).
- Look moment 1: beta 3, same street room: Hawk whole at the door, black with a dark white face and thin outline, scenery between his legs; money bag and ball dark white in their own shape, the ball's outline cut only by the play area's bottom edge; nothing left behind.
- Look moment 2: beta 3, same cafe room: Hawk stands over the dog's muzzle as in the original, both solid, one colour across wall and sky; bird cyan with a dark white outline; scenery and HUD the same.
- Look moment 3: beta 3, same rooftop room: Hawk in mid-jump all dark white (the original shows him cyan and yellow at once); dog solid on the left, money bag in its place; the two birds are further along the wire than in the original (22 frames apart).
- Look moment 4: beta 3, same fence room: Hawk clear in dark white on the yellow and black fence, the fence between his legs; ball outlined; nothing else changed, nothing left behind.
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1714, (224, 97): look there); h not judged: the gaps of 2 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 2255 (build frame 2233) at (132, 41)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)

## Build (B1)
- Hooks (asm/hudson_hawk_hooks.asm, alt ROM image 1 at 0x2800): e_plot at 0xA62C (JP over POP AF / LD HL,0x5E00, back at 0xA630): the image record (t_low / t_rec, filled by the build: end address, rows, pattern page and offset, the first tile's place to the figure's box, tiles, palette offset) is found by a CPIR on the end address; each tile's 128 bytes go from the page in slot 0 to the sprite half no one sees; x = E + dx (mirror: E - dx - 15, X mirror), y = D + dy, not shown. Pattern values: 0 transparent, 1 black lines, 2 body, 3 outline, 4-15 paint. The IM 2 handler's 7FFD write maps the ROM back over slot 0, so after each tile the page's first byte is read and the tile sent again when it is gone (unit cases with the interrupt after 1, 60, 127, 128 and 200 bytes; negative "page not checked after the copy" caught). e_commit at 0x9EBC (JP over LD A,(0x70D3), back at 0x9EBF): the sprites made since the last flip shown, the last flip's hidden, halves swapped (sprites 0-63 / 64-127 = patterns 0-63 / 64-127). Stores 0xA650 / 0xA6A0 LD (DE),A -> LD A,(DE) (7 T, same byte read; A reloaded before use).
- Hook RAM: 32 bytes at 0x5C00, zeroed by the build, and an 8K page of the hooks' own (page 52, bank 26, zeros in the build) that stands in slot 5 only inside a hook: the IM 2 handler and the music it calls never read, write or run 0xA000-0xBFFF (1,024 interrupts of the recording run twice, once with random bytes there: same result). Interrupts stay on in the hooks. Patterns: 16K banks 20-25 (178 images, 707 tiles). Setup: sprite palette (16 offsets = body paper + 8 x bright: transparent, black, body, outline, twelve paint colours), transparent index 0, clip window 32-223 x 0-127.
- Reader scan (whole recording, 99414 frames, 0x4000-0x57FF --writers): no game-logic reader of screen pixels. Readers are the core's own read-modify (0xA64C, 0xA68E) and screen-to-screen transition copies: 0x8A2A / 0x8A9E (wipe, LDIR 24-byte rows between banks), 0x89D7 (4-byte column copy), 0x81F9 (mirror through 0x5D00), 0x847A (clear). In the original those copies carry figure pixels; in the build they carry none, so the wipe hooks put the same rows of the figures on show as sprites (## Wipes and messages).
- Free RAM (same scan): 0x5B01-0x5CC7 never read, written or run (0x5B00 only written, 0x81D9); 0x7FFD-0x80FE untouched; lowest SP 0x5CC8.
- Not covered: the few column bytes the core wraps onto another character row at the screen edge (7 columns in 6400 frames; figures past column 31 or mirrored past column 0) are clipped by the sprites instead.

## Wipes and messages
Every place where figures leave the screen, beside the original (beta 3; checked in the simulator and picture by picture on an emulator):
- A room left (0x8A83) or entered (0x8A92): 0x89BE copies the frame round the play area and turns its colours grey (0x89FB); picture and figures stay. Then a step a HALT (0x8A9E): the hidden screen's rows, from the middle outwards, each on C rows of the shown one, pixels first (82,000 T), then colours (0x8AF5). C goes 1 to 23 leaving, 23 to 1 entering. The hidden screen holds the next pass's figures: whole at C = 1, else stretched.
- The build: the sprites on show stay through the grey (e_wipe). A step changes the middle 64 rows after its HALT (e_step1); its loop of 64 pairs of rows is cut in 40 and 24 (0x8AC3, e_step2), and the outer rows change at the cut, when the beam is below the play area (after all 64 they came a frame late). Whole sprites change with the half their middle row is in (rows 45-90 are written ahead of the beam). C = 1 shows the hidden screen's own sprites, every other step sprites of twice the height, one a figure tile and 32-row band, with the pattern rows the stretch puts there. The hooks cost 5,200 T a step; the step's colours, copied at 28 MHz (e_colours, 0x8B49), give 9,000 T back.
- A lost life (0x84ED): no leaving wipe; the new room is built in the hidden screen (0x8C04, e_room drops the old one's sprites), then the entering wipe goes over the old picture and its figures.
- Mission texts and game over: 0x8466 clears the hidden screen (e_drop drops its sprites) and the flip takes the old figures off. Beta 2 kept them: the last pass's figures stood on the empty game-over screen for 9 frames.
- The quit prompt (0x8D62) is printed on the shown screen over the figures; beta 2 showed figures over its text. e_quit sends the sprites that reach into its box (columns 11-20, rows 6-9) without what is under it.
- Nothing to do: the wipe that squeezes texts in and out (0x8A2A; no figure at any of its 29 runs), pause (nothing drawn), score and energy (outside the play area).
- Left: in a wipe the very top rows, or a figure's rows 32-45, can change one frame before the original's; at an odd C one line in two can be one picture row off.
- Verify: 83 wipes (23 with figures on show), 347 steps with figures, every clear and room build over 99,414 frames: the shown figures are the original's.

## Open
- After a board test: the fixed colours other than Hawk's are agent-chosen from the recording; the owner may change any of them (`TYPES`, one word each).
- Joystick option: the Next's Sinclair 1 mode (NR 0x05) comes from documentation, unproved on a board; it needs a hardware try: the menu's 2. JOYSTICK, then play.

## Hardware
- 2026-12-22, owner, real Next, beta 1 build (cell-sampled colours): "hudson hawk works, BUT, i dislike the sprites changing colours. sprite should stay 1 colour only, for the main player, this should be the dark white colour. for other items, a single colour only (unless the game provides varying colours)" (shown_on hardware). Fixed in beta 2 (Default 4). On the outline, 2026-12-22, owner: "YES to hudson hawk."

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.cell-sampled-colours-flicker: colours read from the cell under a figure] failed: the beta 1 build sampled the hidden screen's cell at each figure's middle at every plot, so on a real Next the sprites changed colour as they moved and the owner turned it down; cost: one owner hardware round and a B2 redo; earlier warning sign: a colour rule that reads the screen at run time can only be stable if the screen under the figure is.
- [kb lesson.fixed-colour-belongs-to-the-image: the colour table keyed by object set] failed then worked: the first fix gave each object set one colour, and since sets 2n and 2n + 1 are one figure facing right and left, five figure pairs would have changed colour as they turned (32 images had two colours); the per-type verify could not see it, a list of the images each set uses did; now the colour is in the image's record.
- [kb lesson.sprite-outline-ring-prerender: outline and body made at build time] worked: an outline round every pose cannot come from the game's masks (corners filled, some images with no surround, some that touch their box), and working it out at run time costs more than the plot saves; the 178 images fit six spare banks as ready tiles, and the plot hook got three times faster.
- [kb lesson.joystick-mode-before-patch: the menu's own JOYSTICK keys] worked: the menu's joystick line reads 7 6 9 8 0, the Sinclair 1 keys, so the Next's Sinclair 1 mode is the whole option; no keyboard read is patched and the game's play is untouched.
- [local: this game's masks have one-pixel holes] failed: B2 attempt 1 of beta 1 failed the look on item c; closing the holes at run time cost 1,844 T a plot (emulator pace 0.958 to 0.931), so a mask pixel with no graphic bit whose four neighbours are inside is made solid at build time (hudson_hawk_art.close); earlier warning sign: the masks were never scanned for holes.
- [kb lesson.skip-no-op-stage-leave-its-state: a store loop of reads skipped] worked: once the core's two screen stores were reads, its whole store loop changed nothing but registers, two stack words and R; hooks at the loop heads (0xA63F / 0xA681) set that end state (pointer + 2 x pairs x rows, the last row step run natively for DE / A / F, the stack words the last row pushed, the mirror loop's E' / L' from its last masked pair, R by 8 / 10 / 15 (mirror 29) M1s a pair by column and 10 (+4, +3) a row) and jump to its RET: plot extra +5,705 -> -983 T, verify identical over 6400 frames; earlier warning sign: a hook that leaves the original's slow loop running only as reads pays for both.
- [kb lesson.stream-4bit-patterns-no-buffer: mask and graphic nibble tables] worked (until beta 2, whose patterns are ready-made): the plot hook's per-pixel shift loop became four 256-byte tables, each byte OUT straight to 0x5B; extra time a plot 8,495 -> 3,861 T; earlier warning sign: a hook loop that calls a routine per pixel.
- [kb lesson.other-screen-writers-hide-figures: a wipe with no flip in a double-buffered game] failed, then worked: beta 2 hid every sprite at the wipe's first step, 2 frames before the flash; that step only turns the colours grey, and the original keeps its figures on show until the wipe has written over their rows. List what each step writes and compare frame by frame which figures are still there. Earlier warning sign: a negative control for figures that stay too long and none for figures that go too soon.
- [local: the pace start keys of this game's press-a-key screen] failed: the screen after the menu waits for every key released (0xA1FD), then a press (0xA206); keys held straight after the start keys kept it waiting. A gap and one press of 0 at 1350-1354 fixed it; cost three dry runs.
- [local: the engine's own tile loop, a register reused after a 16-bit load] failed: the tile loop took the pair index from E after LD DE,pairs had overwritten it, so tile columns past the first were wrong; cost one 3000-frame verify and three debug runs.
- [kb lesson.7ffd-write-maps-rom-over-slot-1: a read-only page in slot 0 with interrupts on] worked: the hook RAM stays in game RAM (24 bytes, 32 since beta 3, the whole-recording scan proves untouched) and only pattern pages are mapped, in slot 0; the IM 2 handler's 7FFD write maps the ROM back at any moment, so each tile's copy ends with a read of the page's first byte and starts again when it is not there. No interrupt is held off or lost.
- [kb lesson.128k-screen-bank-double-buffer: sprites flipped with the screen] worked: double-buffered sprites without an attribute table: the sprite number equals the 4-bit pattern number, the hidden half is written with attribute 3 bit 7 clear during the pass, and the flip only rewrites NextReg 0x38 (visible bit) for the new half and clears it for the old.
- [kb lesson.paint-stop-find-readers: transition copies are readers too] process: a whole-recording reader scan before NOP-ing screen stores separates game-logic readers from screen-to-screen transition copies; the copies become a B2 picture check, not a reason to keep the stores.
- [deferred Open: reconsider when the 128K slice fix for the survey lands (toolkit fault log)] failed: the A0 survey crashed after 15000 frames on this 128K recording (a slice of SkoolKit's paged memory); cost one 15-minute re-run.
- [none: stage 0 only ran the survey] worked: not yet (stage 0)
- [local: the outline option as a second build] worked: made from the patterns by figpaint it is byte for byte the engine's old second build.
- [local: a hook's mark byte in a pattern page] worked: figpaint counts it as a loose pattern; paint_figures names it a bare 'page mark', which no rule changes.

## Friction
- reuse: [none: nothing reused at stage 0]
- retries: [tool nexclash/survey.py] one survey re-run lost to the 128K slice crash (toolkit; not counted as an attempt)
- environment: [none: bulk batch_005, fresh clone of origin/main 9f53ef29]
- hand-rolled: [doc docs/BRIEFING.md §0. Environment (do not rediscover)] snapshot-code check by hand (SkoolKit Disassembler)
- scratch: [none: scratch scripts kept outside the repo, dropped]

## Technique use
- [none: no card or probe used this stage; the engine follows the model engine's structure]

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.rzx-embedded-snapshot-may-carry-patch: used

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage B1 (sites, hooks, engine, both builds booting, first verify).
- 2026-12-22 stage B2 (attempt 2: store-loop skip and pace pad, pace 0.9999, look a-g pass): about 1.1 h.
- 2026-12-22 stage B2 (beta 2 after the owner's board test: fixed colours, ready patterns, outline, paint, joystick option): about 2 h, 1 user round, survey skipped: same survey as beta 1.
- 2026-12-23 stage B2 (beta 3: figures stay through the wipes and stretch with them, dropped at clears, cut under the quit prompt; whole recording identical; B2 passed at the first counted check, pace 1.0022; survey skipped: same survey as beta 1).
- 2026-12-27: outline and colours are paint; default build as before.
