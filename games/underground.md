# Under Ground (48K, flick-screen adventure of flying figures over coloured scenery)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: Under Ground (1988)(System 4)(ES).z80 sha256 d4d7fca6da2e, no recording (the machine played), 8082 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 982 (0x03D6); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: Under Ground (1988)(System 4)(ES).nex: tail at 0x5CC0 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (11 bytes the game reads there, first 0x5B04); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.

## Suitability and coverage (stage 0)
- Moving figures: yes (preview and player frames: white player figure and several creatures over coloured scenery in a 256x128 play area). GATE: CHECK - 3 CALL site(s) to screen writers never reached (the open calls below; a report, not a stop).
- Gameplay reached: yes, the machine's run shows the play screen with moving figures, score panel, the high score table and the menu (player frames 461-5532).
- Open call 53116 -> 55652 (0xCF7C -> 0xD964): none. the survey reads figure plotter from a code signature (read the code), 424656 pixel / 52820 attribute bytes; no machine search reached it. Disposition: not yet (stage B1)
- Open call 53285 -> 55652 (0xD025 -> 0xD964): none. the survey reads figure plotter from a code signature (read the code), 424656 pixel / 52820 attribute bytes; machine search: 125618 frames explored from 8 start(s) (the snapshot; machine.rzx frame 4366; machine.rzx frame 4461; machine.rzx frame 5566; machine.rzx frame 5661; machine.rzx frame 5841; machine.rzx frame 5936; machine.rzx frame 5999); nearest code run: none within reach; prompts answered: 102; the search saw it run, the replay of the written file did not. Disposition: not yet (stage B1)
- Open call 57511 -> 58278 (0xE0A7 -> 0xE3A6): none. the survey reads main loop (attribution blurred) from a code signature (read the code), 835584 pixel / 0 attribute bytes; machine search: 664137 frames explored from 8 start(s) (the snapshot; machine.rzx frame 4366; machine.rzx frame 4461; machine.rzx frame 5566; machine.rzx frame 5661; machine.rzx frame 5841; machine.rzx frame 5936; machine.rzx frame 5999); nearest code run: 16 bytes away at 57495 (0xE097); prompts answered: 102. Disposition: not yet (stage B1)
- Machine-played calls: 17 (recording: machine.rzx + aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: XOR figure plotters 0xD964 (pixel stores 0xD9B7/0xD9BB/0xD9BF, attribute store 0xD987; 13 CALL sites, main object loop from 0xD95D) and 0xEA93 (stores 0xEAE6/0xEAEA/0xEAEE, attribute store 0xEAB6; callers 0xEA6D/0xE646); copiers 0xFB2C (back buffer 0x8000-0x823F to screen), 0xE3FD/0xE419 (title block copy), 0xE3A6 (stores 0xE3B0/0xE3B4, full 256x192 draws from 0xE15D/0xE204).
- observed: IM 2, I=0xFE, vector 0xFEFF -> 0xEEEE (table not uniform), 7596 interrupts in 8082 frames, stack up to 26 bytes below SP; the survey reads the pace as frame-wait. LD A,R at 0xCD94, 0xCE6F, 0xE97A, 0xEB65, 0xEBC2. 36 operand bytes self-modified, no opcode.
- observed: Printer buffer 0x5B00-0x5BFF is read before written (0x5B68-0x5B87 from PC 0xEACC): the build needs keep_printer_buffer and a tail elsewhere. Unused in these runs: 0x6520-0x72DA, 0x9174-0x9A3D, 0xB724-0xCBE7, 0xEF88-0xF6C1.
- observed: Controls seen by the machine: Q up, P right, M down (ink moved); start key 0 (menu 0 JUGAR, 1 TECLADO) tested in the simulator.
- inferred: the white skull-headed figure is the player (it moves with the held keys; other creatures take cell colours); the two XOR plotters split the moving objects between them; each writes its own attribute cells.
- unknown: the left key; which plotter draws the player; whether collision reads pixels or cells the figures write; what 0xE3A6 draws.

## Patch plan (STANDARD 4-5)
- Routine 0xD964: figure plotter. Evidence: 0xD9B7 (pixel store, 141552 bytes in the writer scan)
- Routine 0xEA93: figure plotter. Evidence: 0xEAE6 (pixel store, 155680 bytes in the writer scan)
- Routine 0xFB2C: screen copier. Evidence: not yet (stage 1)
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: not yet (stage 1) (the survey reports XOR draws toggling scenery ink off inside figures at 0xD9BB, 0xD9BF, 0xEAEE: see survey.md)
- Pace start: 0
- Pace keys: P
- Pace pass: 0xD964
- Player colour: not yet (stage 1)
- Player figure: not yet (stage 1)
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1) (docs/DDMA.md).

## Lessons
- [none: intake only, the printed steps ran as written] failed: none
- [none: intake only, nothing new was tried at this stage] worked: none

## Friction
- reuse: [none: intake only]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: intake only]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read at intake]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
