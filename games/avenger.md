# Avenger (48K, top-down ninja maze with a scrolling tile view)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: avenger.z80 sha256 8a6149bc4f71, avenger.rzx sha256 00d68650ae98, 15000 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 41805 (0xA34D); IM 1, DI, I = 0x3F; up to 0 bytes below the interrupted SP; border 0. Plain: avenger.nex: tail at 0x5C00 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (168 bytes the game reads there, first 0x5B01); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 142/188 chunks of Avenger (1986)(Gremlin Graphics)(128K)[aka Way of the Tiger 2].z80 in the recording's start RAM (76%; needs 81): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview.png: the ninja in the middle of the play window and other figures over scrolling scenery; a
free run from avenger.z80 moves them). GATE: OK, every CALL site to the top plot routines in code that ran was reached; no
open call site (open_calls.json sites empty). Screen writers that never ran (31, survey.md "UNPROVEN") are not covered.
- Colour clash: low (2.0% of frames show a repaint in another ink). A figure's cells keep the scenery tile's attribute, so
  the figure takes the background colour: the gain is a fixed figure colour and a smoother view (original pace).
- File to process: the listed .z80 is a 128K-mode snapshot (hardware mode 3, PC 0xA493); the recording starts in 48K mode
  and proves it (142/188 chunks). One differing code byte (0xA3C0) is written by the game itself (operand at 0xA3BF).
- Controls (tested in a free run of the recording's snapshot, contact sheet): menu 3 = cursor joystick, then 0 = start;
  in play 5 6 7 8 move, 0 fires (read from the recording; 6 and 7 seen moving the view). Menu also offers 1 keyboard,
  2 Kempston, 4 Interface II (not tried).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main loop 0xA0D4-0xA15D, interrupts off (DI, none accepted in 15000 frames). 0xA140 CALL 0xA4BB draws a pass:
  0xA4C1 CALL 0xCA51; 0xA4C4 walks a pointer table at (0xCACD), 7 records; each with (IX+16) non-zero goes to 0xA4F2;
  0xA4E3 CALL 0xA7AE (screen render, then restore); 0xA4E9 CALL 0xB8CD (message bar at y128-135, x32-231).
- observed: 0xA4F2 (object compositor): cell address = 0xDE00 + (x>>3) + 96*y from IX+0..3, kept in IX+4/5; IX+12/13 give
  height and width in cells, IX+15 the first private tile code. For each covered cell it saves the map byte to the buffer
  at 0xA8C7 (IX+20/21), writes the private code into the map, copies the tile's attribute (table 0xDC00) and its 8 bytes
  (bank 0xF000+code*8) into the private tile (0xA54F-0xA57C). Then the figure is composed into those private tiles by the
  SP-fed code from 0xA5A7 (0xA935 keeps SP; CALL 0xADF8 finds the graphic; OR/XOR with a mask table).
- observed: 0xB27A/0xB2A8 renders 14 rows by 23 columns: map byte (BC') -> attribute from 0xDC00+code to IY (0x5825..),
  8 pixel bytes popped from 0xF000+code*8 (LD SP,HL; POP DE) to the screen from 0x4025; map row step 96 (0xB2FA). View
  origin word at 0xB275. Writes 92% of pixel bytes (5268 calls in 15000 frames: about 2.85 frames a pass, inferred 17 a
  second). 0xA7AE-0xA7F0 restores the 7 records' map bytes from the save buffer.
- observed: 0xD24C is a second renderer of the same window (called from 0xB29E when (0xD2A6) is not 0): own map walk,
  writes 0x4000 rows; not analysed.
- observed: LD A,R used as a random number (0xD2FA, 0xD3A7, 0xDA25); 7 self-modified operand bytes (0xA3BF, 0xC8AA,
  0xC973, 0xC981). Stack SP 0xDBEE, low water 0xCABD (SP also used as a data pointer). Code and stack are in the top 16K.
- observed: the plain .nex needs tail care: 191 bytes of 0x5B00-0x5BFF are read before written (keep_printer_buffer).
- inferred: figures are pixel-smooth sprites composed over the scenery in character slots (not whole tiles, unlike the
  earlier survey's lead). A hardware-sprite design would take each record's x, y, graphic at 0xA4F2 and skip the compose,
  leaving the map unchanged; the game pass would then be shorter, so a pace hold is needed.
- inferred: the player is the figure in the middle of the window.
- unknown: which of the 7 records is the player; the record fields beyond those above; figure kinds and their count;
  shuriken and effects drawing; whether collision reads the private tiles; the second renderer's purpose.

## Patch plan (STANDARD 4-5)
- Routine 0xA4F2: figure compositor (into character slots). Evidence: 0xA551 LD (HL),C (private code into the map);
  0xA56B LDI (tile bytes into the private tile)
- Routine 0xB2A8: screen copier (tile renderer). Evidence: 0xB2BF LD (IY+0),A; 0xB2D0 LD (HL),E
- Chosen: not yet (stage 1). Rejected: not yet (stage 1).
- See-through effect: no: 8 figure plotter(s) measured, none draws the scenery through its figures; the default (solid) stands
- Player colour: dark white
- Player figure: not told: the record that holds the player is not identified
- Figure outline: not yet (stage 1)
- Figure mask: not yet (stage 1)
- Blitter evaluation: not used because no design yet (stage 1) (docs/DDMA.md).

## Lessons
- [local: the earlier survey's model is specific to this game's renderer] worked: reading the two CALLs of the draw pass
  (0xA4F2, 0xB2A8) showed figures composed into private tile codes, which the pixel tools show only as one screen copier.
- [local: nothing failed at this stage, the first check run passed the survey] failed: nothing to record.

## Friction
- reuse: [none: nothing hand-made]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: runner dis and refs were enough]
- scratch: [none: nothing kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
