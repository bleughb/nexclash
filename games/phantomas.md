# phantomas (48K, flip-screen XOR platform explorer, Dinamic 1986)

## Next session
Stage: A0 done; A1 (design) open. Inputs: Phantomas (1986)(Dinamic)(ES)(en).z80 (file to process, MD5 0d8fdbddccbaaee55f6301bb98e2ed6e); recording start snapshot rec_snapshot.z80; recording rec.rzx (sha256 3e92d3d8d582, 102678 frames). Start with: the XOR plotter 0xD0C1 and its 14 callers (Patch plan).

## Snapshot and start (0b)
48K, PC 0xC7F8 (title tune), IM 1, DI, SP 0x5F92, border 0; plain .nex boots in simulation, tail at 0x5CC0, printer buffer 0x5B00-0x5BFF holds the plotter parameters (keep_printer_buffer).
- Recording proof: 145/159 chunks of Phantomas (1986)(Dinamic)(ES)(en).z80 in the recording's start RAM (91%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures yes (player and up to 5 moving objects, XOR, 16x16). GATE: CHECK - 5 CALL sites never reached; frames 1-15000 of 102678 analysed.
- Open call 53829 -> 53876 (0xD245 -> 0xD274): none. attribute-only: draws no pixels; machine search: 83983 frames explored from 8 start(s); nearest code run: none within reach; the search saw it run, the replay of the written file did not. Disposition: not yet (stage B1)
- Open call 64449 -> 53876 (0xFBC1 -> 0xD274): none. attribute-only: draws no pixels; machine search: 551913 frames explored from 8 start(s); nearest code run: 23 bytes away at 64472 (0xFBD8). Disposition: not yet (stage B1)
- Open call 64531 -> 55378 (0xFC13 -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 83983 frames explored from 8 start(s); nearest code run: none within reach; the search saw it run, the replay of the written file did not. Disposition: not yet (stage B1)
- Open call 64582 -> 55378 (0xFC46 -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 551913 frames explored from 8 start(s); nearest code run: 1 bytes away at 64581 (0xFC45). Disposition: not yet (stage B1)
- Open call 64653 -> 55378 (0xFC8D -> 0xD852): none. the survey reads character printer from a code signature (read the code), 23792 pixel / 2974 attribute bytes; machine search: 551913 frames explored from 8 start(s); nearest code run: 1 bytes away at 64652 (0xFC8C). Disposition: not yet (stage B1)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xD0C1 is the one XOR plotter (94% of pixel bytes), parameters in 0x5B04 (graphic), 0x5B06 (x, y in ROM coordinates, y up: screen row = 175 - y), 0x5B08/09 (size in cells), 0x5B12 (flags), 0x5B13 (attribute); DI at entry, EI at exit. It paints attributes through 0xD1AC and draws scenery too (callers 0x70D6, 0x70FB, 0x7132, 0x7152).
- observed: player: 0xCC7B (XOR, graphics from 0xABB8 by frame 0xCD8D/0xCD8E, position 0xCD8B x,y; CALL 0xD0C1 at 0xCCBE). At frame 1876 x=168, y=147. 0xD201 handles the player's cells.
- observed: moving objects: table at 0x5B7D, count 0x5B7C is 0 or 2-5 (census over 15000 frames), 16 bytes each, drawn and moved by 0xCEBC (XOR at 0xCEBE, again at 0xCF6C / 0xCFDE); called from 0xAE9E. Static items drawn once by 0xCD6C; pickups by 0xCE2C (XOR loop at 0xCE12); life bar by 0xD094.
- observed: main loop 0xAE88 (1645 passes in frames 161-4999, about 3 frames a pass). Timing is its own code: a busy wait at 0xAEB6-0xAEC0 with a per-room value from the table at 0xFF80 (index 0x5B86), interrupts mostly off. Beam-chase wait 0x6E7C then copy at 0x7111.
- observed: controls table 0xD63D: O, P (sideways, order not checked), Caps Shift, Z, ENTER (-> 0xB02D), Symbol Shift (aborts to 0xAE13). Menu at 0xD394: 6/7 change the control option (0xD63C, 1 keyboard), ENTER starts. CEBC uses the ROM calculator (RST 40): keep IY.
- observed: XOR see-through: figures show scenery inverted inside them (84 of 112 draws over foreign ink).
- inferred: clash measure is low (3.1% of frames), so the gain is Next sprites with own colour plus the smoothness route.
- unknown: the five unreached CALL sites (two attribute, three text); behaviour past frame 15000; whether collision reads screen pixels.

## Patch plan (STANDARD 4-5)
- Routine 0xD0C1: figure plotter. Evidence: 0xD0FD XOR (HL) then 0xD0FE LD (HL),A.
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: yes: the original XORs figures over scenery (survey line, candidate 0xCE1E); keep as an NXC option, default solid.
- Player colour: not yet (stage 1)
- Player figure: frame 1876, 168,28-183,43: drawn from 0xCD8B by 0xCC7B, the routine the control keys reach
- Figure outline: none: not yet judged (stage 1)
- Figure mask: none
- Pace start: 40-46:ENTER; 100-104:ENTER
- Pace keys: Q,P
- Pace pass: 0xAE88
- Blitter evaluation: not used because no design yet (stage 1) (docs/DDMA.md).

## Lessons
- [none: nothing was tried and failed beyond the counted steps; A0 is survey and reading only] failed: none
- [none: the standard survey steps were enough at stage 0] worked: none

## Friction
- reuse: [none: only the toolkit commands were used]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: nothing done by hand]
- scratch: [none: throwaway replay counting scripts, not kept]

## Technique use
- [none: no card or probe changed a decision at stage 0]

## Lesson use
- [none: the survey's shared lessons were listed but none was relied on at stage 0]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
