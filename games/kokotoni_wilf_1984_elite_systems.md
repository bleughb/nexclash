# kokotoni_wilf_1984_elite_systems (48K, side-view flip-screen platform collecting game)

## Next session
Stage: B2 passed 2026-12-19 (owner look: colours fine); B3 (full verify, hand-in) in progress: see RESUME.md in the runner folder. Inputs: Kokotoni Wilf (1984)(Elite Systems).z80 (48K), Kokotoni Wilf (1984)(Elite Systems Ltd)[RZX].rzx (114120 frames, no autosave snapshots).
Techniques: `patch.pixel-ownership`

## Snapshot and start (0b)
48K, PC 56 (0x0038, ROM IM 1 handler), IM 1, DI, SP 24061 (0x5DFD), border 0. Plain .nex: tail at 0x5B00, simulated boot OK. The RZX's own start snapshot differs from the .z80 in 418 of 49152 RAM bytes (PC 57 vs 56, R 7 vs 18; screen, BASIC variables, stack, a few data bytes; no game code), i.e. same game and same loader moment, captured a few instructions apart.

## Suitability and coverage (stage 0)
Moving figures: yes (pixels redrawn through 100% of 300 s). GATE: OK - every CALL site to the top plot routines in code that ran was reached (person-played recording, 15001 frames). No open calls.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: plotters 0x6E4B (42% of pixel bytes, direct writes), 0x7147, 0x705A (pixel writers), 0x720F (attribute writer); 0x5FDC full-screen draw (49152 bytes, 12 calls); 0x0E9E ROM-style text print; pacing frame-wait, 15000 interrupts in 15001 frames; XOR composition seen; clash 27% of frames
- inferred: the game is a flip-screen platformer (preview shows rooms, a status panel with Wilfs/Items/Time); several routines draw directly, so a back buffer is unlikely
- unknown: mem.hook_page_slot_free, render.paints_figure_attributes, render.composition.xor, render.target.back_buffer unmeasured; frames 15000-114120 of the recording not surveyed; engine unknown (stage 1 design)

## Patch plan (STANDARD 4-5)
- Routine 0x6E4B: figure plotter. Evidence: 0x6EBD LD (HL),A
- Routine 0x7147: figure plotter. Evidence: 0x7156 LD (HL),A
- Routine 0x705A: figure plotter. Evidence: 0x7075 LD (HL),A
- Routine 0x720F: attribute writer. Evidence: 0x7239 LD (HL),A
- Routine 0x70E5: other. Evidence: 0x70F0 LD A,(HL)
- Chosen: patch.xor-overlay-keep-ula (XOR composition true: 0x6EA1 XOR E then LD (HL),A; figures in front waits for the user's answer), patch.attribute-shadow (the plotter paints figure attributes: 0x7239; play reads them: 0x70F0; hook page slot not yet settled, B1, 0xC000-0xDC63 untouched in 15001 frames; no figure clash waits for the user's answer). Rejected: patch.xor-shadow (conflicts with the overlay card; 0x706B shows play reads figure pixels).
Blitter evaluation: CPU: 768 bytes a room draw in one LDIR (3 room draws in the first 2000 frames, 24,439 T a call, below the crossover), 0 bytes in block operations in the other hooks (the original's plotters write 2 bytes a row, no block copy in play); candidate: the sprite pattern and attribute upload of the figure hook (16,533 T a call mean, 0.73 calls a frame, worst frame 73,956 T over 22 hook calls, which exceeds a 69,888 T frame), estimated saving unknown until its out-loops are split from its image work (an owed item), left on the CPU for now.
- Default 2: met: the build hooks only the figure plotters and colour stores; verify compares memory at every hook with the original, so scenery, panel, score and text pixels stay on the ULA (2001 frames, 1466 figure hooks identical).
- Default 3: not covered: sprite order follows the figure's table index; the game's own XOR draw order is not reproduced and sprite priority (NR 0x15) is untested on hardware.
- Default 4: met: every figure takes the colour the original shows it in, normal brightness, no outline (owner change 2026-12-19). Records 1-5 hold inks 3, 4, 5, 6 only (census of the whole recording, 114,118 frames sampled every 25) and the cells under them in the original hold that ink with BRIGHT off (e.g. figure 1, ink 5 cyan: 17,527 cell samples, the most common by far). Wilf's record holds ink 0 in all 4,559 samples and he never paints; the original shows him in the cell's ink: the cells under him (2 x 3 cells from his position) are ink 7 with BRIGHT off in 24,025 cell samples, far ahead of the next (ink 1: 562; ink 2: 503; no BRIGHT cell in the top 12), so he is white at normal brightness (palette offset 7, 0xB6). Verify (2000 frames) checks each colour sprite's palette offset and that no outline sprite is shown: identical.
- Default 5: not covered: no pause, menu or message-window code was found or reached in the recording, so no hook turns the sprites off; a window over a figure is unproven.
- Approved: 2026-12-16, "every figure as a sprite and keep the rooms own colours. A - See-through, B Outlines yes, C - if discovered, best guess."
- Owner change: 2026-12-19, owner's words (relayed by the coordinator): "why the bright white? - remove the masking and revert to original cyan / dark white, for ALL the sprites". It replaces the agent's bright-white default for Wilf and the "B Outlines yes" part of the answer above: no outline on any sprite, every sprite in its original colour at normal brightness.

## Build (B1)
- Design as approved: every figure a sprite, the room's own colours on the ULA. A "see-through": a sprite holds the figure's
  ink pixels only (paper transparent; my reading, the A1 question's wording of "solid" described the same thing: the user
  should confirm on hardware). B "outlines yes" was built as a black 1-pixel 4-neighbour outline, then
  removed by the owner's change of 2026-12-19 (the block's first four sprites stay hidden). C "if discovered, best guess": no bullets or effects found in the object loop.
- Hooks (alt ROM image 1 at 0x386E, no RAM of their own, 28 MHz inside, caller's speed back):
  e_obj at local.objloop.after (one hook for every figure: the workspace holds the processed record, its address is on
  the stack); e_paint at local.attr.store and e_read at local.attr.read (the attribute shadow, Next page 25 at slot 6
  while mapped: slot 6 is never touched by the ROM IM 1 handler, so no DI); e_room at local.room.call_a / call_b (hide
  every sprite, the game's room draw, the shadow copied from the new room). Stub setup: palette, sprites off, shadow = attributes.
- Sprites: figure n (records 0-5) owns sprites 1+20n..20+20n (up to 4 blocks of 16 x 16, 5 sprites a block) and 4-bit
  patterns 4n..4n+3; images seen: 2 x 8, 2 x 16 bytes x lines in play, 4 x 8 and 8 x 8 (other screens).
- Colour per figure type: each figure in its own ink at normal brightness (workspace figure.colour: monsters 5 cyan,
  6 yellow, ...), no outline. Wilf's record holds ink 0 (he never paints cells): he shows white, normal brightness.
- Wilf's colour: white, normal brightness ("dark white"; ink 0 -> palette offset 7, DEFINK in the hooks asm and engine),
  the cell ink the original shows under him (see Default 4), per the owner's change of 2026-12-19. It replaces the
  agent's bright-white default of the same day. To change it: DEFINK (asm EQU and engine constant) and rebuild.
- Open calls: none (survey open_calls.json lists no site), so no Disposition lines are needed.
- Colour writers in play (census, 15,000 frames, reads and writes of 0x5800-0x5AFF by PC): the painter 0x7239, the room
  draw (0x5FE2, 0x6145), item BRIGHT set 0xA6A5 / cleared 0xABFA (Wilf's read sees BRIGHT: items), the effect's
  LD (HL),15 at 0xA7AC/0xA7BA (from frame 8837) and 0xA7C6/0xA7D0 (from 920), ROM PLOT from 0xFB3A (1184 writes).
  Each is hooked (local.item.*, local.fx.*): the store as the game, then the shadow cell = the stored value with the
  painted ink kept where the game kept the cell's own ink (mark/unmark: all ink bits; PO-ATTR: MASK_T's; constants:
  none). The painter only changes ink bits, so the shadow and the ULA differ in ink bits only.
- Not covered: ROM prints into the status panel (rows 16-23, 0x0C08 from 0xAD68-0xAE45) reach the ULA only; the
  painter never paints there and no hook reads there; the verify marks such cells stale and fails a hook reading one.
- B1 result (`auto --quick 2000 --nex`): plain and sprite .nex boot OK; 1466 figure hooks, 9514 paint, 13 read,
  3 room, 171 store, 348 plot events identical; 108,278 sprite pixels as the images; units 168 cases at four speeds;
  negative controls 7 of 7 caught.

## Results (B3, full verify of the final tree, 2026-12-19)
- Results: `selftest --game kokotoni_wilf_1984_elite_systems --verify --stamp` PASSED, stamped (verified). Recording 114,118 frames, 1 segment: 86,367 figure hooks, 541,127 paint, 9,069 read, 135 room, 727 store, 1,184 plot; 86,367 figure checks, 85,856 figures shown, 6,140,750 sprite pixels, all IDENTICAL to the original; units figure 48, paint 24, plot 24, read 24, store 24; negative controls 7 of 7 caught; ROM paths: every byte the game runs is as recorded (1,576 ROM bytes). MD5 plain 7f1e0f5f319972f98a120f0a5b82561e, sprites 80563a617772d0076a164c5dbf925609 (as the report prints them, before the DivMMC automap step).
- Visible colour (4 numbers): 541,127 visible colour cells checked, 0 still holding a figure colour, the original painted 271,650 cells other than the room colour; frames checked: shadow equals original colours in 111,749 of 114,118 frames; cells with the clash removed 2,163,349.
- Colours: each figure its own ink at normal brightness, Wilf white normal brightness, no outline (owner changes 2026-12-19; owner look: colours fine).
- Machine-played calls: 0 (the recording is person-played; no machine recording used).
- Hardware risks: nothing run on a real Next. Sprite order follows the figure table (NR 0x15 priority untested); the hook runs inside the game's frame (pace below); title music unchanged is unproven on hardware; a window over a figure is unproven (Default 5).
- Owed: pace deficit 9% (ratio 0.91, pace/PACE.txt in the run folder): the hooks run at 3.5 MHz while the plan says 28 MHz entry, so the figure hook (15,215 T a call mean, worst frame 66,744 T of 69,888 T) is the candidate to trim; a report, not a failure. The figure hook's out-loop split for the Blitter evaluation is also owed.
- Not covered: see the Not covered line above; sprite hardware behaviour, pause or menu overlays.

## Lessons
- [local: hook bug found by the first differential run] failed: e_room kept the slot's old page in D across an LDIR,
  which moves DE, so slot 6 stayed mapped to page 219 after the room draw (the game's code at 0xC000 gone on hardware);
  caught by the first 300-frame verify (slot 6 check); cost one rebuild; warning sign: a register held across a block op.
- [local: the A0 count of attribute reads used the first 6000 frames only] failed: the Patch plan named one attribute reader
  (0x70F0); the 2000-frame verify failed Wilf's read (BRIGHT differs) because 0xA6A5 / 0xABFA (items) and an effect
  also write colours; a census of 15,000 frames found six more writers; cost two rebuilds; warning sign: a
  "reads in play" line taken from a short window.
- [card patch.attribute-shadow §Verification] worked: unit cases with every ULA cell different from the shadow made the read-site
  negative control reachable (the recording's reads hit unpainted cells only).

## Friction
- reuse: [none: no earlier engine matches]
- retries: [none: no attempts lost]
- environment: [none: the recording file name differs from the snapshot's, so both were passed to init by path]
- hand-rolled: [none: compared the RZX start snapshot with the .z80 by a throwaway script, not kept]
- scratch: [none: throwaway comparison script dropped; rzx_start.z80 left in the run folder]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read beyond the stage page titles]

## Stage log
- 2026-12-16 stage 0 (intake: survey, gate, notes).
- 2026-12-16 A1 approved (user's answer recorded); B1 sites table, hooks, engine, first builds (Claude, claude-opus-5-5).
- 2026-12-19 B2: Wilf's default colour (bright white), rebuilt, record MD5 of the sprite build updated (Claude, claude-opus-5-5).
- 2026-12-19 B2: owner change: no outline, original colours (Wilf white, normal brightness), rebuilt, record MD5 updated (Claude, claude-opus-5-5).
- Look: 2026-12-19, colours fine
- 2026-12-19 stage B3 (B3: full verify of the final tree passed and stamped; results, colours, owed pace deficit in the notes; hand-in zips).
