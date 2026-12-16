# kokotoni_wilf_1984_elite_systems (48K, side-view flip-screen platform collecting game)

## Next session
Stage: A0 done; A1 design question open (user must answer). Inputs: Kokotoni Wilf (1984)(Elite Systems).z80 (48K), Kokotoni Wilf (1984)(Elite Systems Ltd)[RZX].rzx (114120 frames, first 15000 surveyed, no autosave snapshots). Start with: A1.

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
- Blitter evaluation: not used because the plotters write 2 bytes per row with a read-modify-write XOR and no block copy runs in play (only the 12 full-screen draws at 0x5FDC), so DMA has nothing to gain; not yet measured (docs/DDMA.md).
- Approved: 2026-12-16, "every figure as a sprite and keep the rooms own colours. A - See-through, B Outlines yes, C - if discovered, best guess."

## Lessons
- [none: nothing failed in this stage; survey and aim ran as printed] failed: none
- [none: nothing new beyond the runner's steps] worked: none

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
