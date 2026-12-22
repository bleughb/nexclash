# dustin (48K, prison escape action adventure through side-view rooms)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: dustin.z80 sha256 c4114b021794, dustin.rzx sha256 463d92371298, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 56 (0x0038); IM 1, DI, I = 0x3F; up to 16 bytes below the interrupted SP; border 0. Plain: dustin.nex: tail at 0x5F8C (below the stack, checked safe); 0x5B00-0x5BFF kept (54 bytes the game reads there, first 0x5B00); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 154/157 chunks of Dustin (1987)(Dinamic)(ES)(en).z80 in the recording's start RAM (98%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes: the player and others walk the rooms (preview.png). GATE: CHECK - 2 CALL sites never reached (open calls below; neither draws figures by the survey's reading).
- Coverage: first 15000 recording frames surveyed; 23 screen writers/callers never ran. Clash CLEAR (20.1% of frames): colour sprites worthwhile.
- Open call 52334 -> 55710 (0xCC6E -> 0xD99E): none. attribute-only: draws no pixels; machine search: 997306 frames explored from 8 start(s) (the snapshot; dustin.rzx frame 13496; dustin.rzx frame 13498; dustin.rzx frame 14696; dustin.rzx frame 14698; dustin.rzx frame 14971; dustin.rzx frame 14973; dustin.rzx frame 14999); nearest code run: 10 bytes away at 52324 (0xCC64); prompts answered: 87. Disposition: not yet (stage B1)
- Open call 53737 -> 34978 (0xD1E9 -> 0x88A2): none. the survey reads screen copier from a code signature (read the code), 12245656 pixel / 0 attribute bytes; machine search: 997306 frames explored from 8 start(s) (the snapshot; dustin.rzx frame 13496; dustin.rzx frame 13498; dustin.rzx frame 14696; dustin.rzx frame 14698; dustin.rzx frame 14971; dustin.rzx frame 14973; dustin.rzx frame 14999); nearest code run: 16 bytes away at 53753 (0xD1F9); prompts answered: 87. Disposition: not yet (stage B1)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: play draws into a back buffer 0xE380-0xFCFF; copiers 0x88A2 (via jump 0x894C, callers 0xCCB9, 0xCE75, 0xD1E9; 94% of pixel bytes) and 0xDDE4 (caller 0xCC41) put it on screen. Main sequencing at 0xF563 up (buffer 0xE500 copied to 0x5CE9 at 0xF566).
- observed: 0xDC3C is a shifted two-source (graphic and mask) composer into the buffer, DI, self-modified opcode by 0xCCC5; callers 0x8D2D, 0xC142 (JP), 0xD42B and address loads at 0xCC06, 0xCC1D, 0xCCC2. 0xC12A wraps it (graphic numbers 11/12 special-cased through 0xD98F), called 0xD315, address load 0xCC10. 0xDCC3 (from 0x88FB) and 0xDCE7 (from 0x891B) are plain rectangle copies into buffers; 0xDDD6 clears 0xE500.
- observed: 0xF3F8 and 0xF456 write the screen with RR / RL along rows (callers 0xF39F, 0xF3AE, 0xF37C, 0xF387): the menu's sliding-text intro, 27 and 14 calls, not a play-time bypass.
- observed: pacing: interrupts mostly off (501 in 15001 frames); no frame sync in play; R not read.
- observed: keys tested in the simulator from the recording's start snapshot (the menu intro): once the menu is up (about frame 500), `0` starts play (600-610:0 reached the first cell by frame 700). The recording first redefines the keys (D, then Q A O P Z SPACE ENTER T) and starts with 0 at 860; play then uses those.
- observed: the recording's start RAM holds 154/157 chunks of the file; differences are system variables, stack and 0x5CF9-0x5FFB work area: no patched code seen.
- inferred: figures are composed by 0xDC3C (masked) over tile copies, so the plotter is the hook point; figures take the room's ink (red on black in the recording's rooms).
- unknown: which 0xDC3C callers draw figures and which draw objects or panel; the pass address (`- Pace pass:`); whether logic reads buffer pixels; other levels (outdoor scenes).

## Patch plan (STANDARD 4-5)
- Routine 0xDC3C: figure plotter. Evidence: 0xDC3C DI then shifted graphic and mask stores into the 0xE500 buffer (survey back buffer writers, 0xDC3C run)
- Routine 0x88A2: screen copier. Evidence: 0x894C block copy, all 100% by block copy
- Chosen: not yet (stage 1)
- See-through effect: yes: the survey candidate 0xF4A0 is under the intro scroller 0xF456, not a figure; figures through 0xDC3C use a mask (A1 to confirm solid)
- Player colour: dark white
- Player figure: not told: Dustin, the walking man in the cell and rooms; box not taken
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not yet (stage 1)

## Lessons
- [none: survey only, no approach tried] failed: nothing
- [doc docs/stages/A0.md §Steps] worked: the two direct screen writers named by the earlier survey are the menu intro scroller (call counts and RR/RL code)

## Friction
- reuse: [none: nothing at survey]
- retries: [none: nothing at survey]
- environment: [none: nothing at survey]
- hand-rolled: [none: nothing at survey]
- scratch: [none: nothing at survey]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
