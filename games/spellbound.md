# Spellbound (48K, Magic Knight 2: text adventure with moving figures in rooms)

## Next session
Stage: 2 analysis only, verdict HARD (no design yet; not blocked). Same game as the converted engine `spellbound_magic_knight` (its 128K edition) but a different build: its hook windows share no code with this snapshot, so this is a separate engine and record (never merged). Inputs: game.z80 and rec.rzx from the batch (102,132 frames). Start with: (1) find which callers of the table-driven XOR plotter 0x9938 draw the Knight, characters and objects versus window pictures (table at 0x632B, 8 bytes per entry; group callers by entry index); (2) run `tools/probes/pacing_census.py` from the main loop to get frames per update; (3) decide hook sites at the call sites of 0x9938 (XOR draws and erases the same pixels, so the overlay card `patch.xor-overlay-keep-ula` is the likely fit); (4) design the colour handling of the attribute painter 0x9CAF (see Observations).

## Identity
Proven from the game's own bytes: title screen "SPELLBOUND A TRUE GRAPHIC ADVENTURE BY DAVID JONES COPYRIGHT 1985"; text MAGIC KNIGHT, SPELLBOUND, COPYRIGHT, EMERGE SHORTLY IN KNIGHT-TYME, DEADLY KNIGHTSHADE GAS in RAM; in-game rooms (The Spare Ballroom, The Lift, The Wall), the command window (CAST A SPELL, EAT & DRINK), the strength bar and the carried-object icons. Equals the 128K edition's data and text (tables at 0x5E4C-0x65A5 match at shifts of -176, -45 and 0). Other games called Spellbound (Dizzy, other publishers) are not this one.
Code against the converted engine `spellbound_magic_knight`: none of its hook-site bytes (0x72E9, 0x94E4, 0x732D, 0xA63B, 0xAD0F plotter, 0x8E42 ball calls) occur in this snapshot at any address; only a 16-byte piece of its ball XOR plot (here at 0x98D9) and data tables match. The 128K build composes a masked clean box; this one XORs figures straight onto the screen.

## Snapshot and start (0b)
48K (BASIC `CLEAR 26060: LOAD ""CODE 16384: USR 23296: USR 26624`), PC 0xD645, IM 2 with I = 0x39 (vector table of equal bytes 0xFFFF), DI, SP 0x5FD7, border 0. The tape holds three blocks only (screen 6,940 bytes, game 39,470 bytes at 26064, a 94-byte loader): everything is loaded before the snapshot and nothing is read from tape afterwards. The "level-overlay" class in the list is therefore not true for this game: no overlay load exists in the snapshot or the recording (the recording needs no tape; ROM reads seen are screen/key code).

## Suitability and coverage (stage 0)
Moving figures: yes (Knight, characters, balls?). GATE line from the survey: 4 call sites in code that ran were never reached: 0x6A32 (the call that passes a figure to 0x9938), 0x72FB (0x6EB8), 0x8163 and 0x81F5 (0x81FE). 0x6A32 sits on the death/flash path (0x8225 JP Z,0x6A35), so that figure call is a path the recording missed: list as not covered. Recording: enters play (rooms drawn from frame about 12,000; the preview shows The Spare Ballroom, The Lift, The Wall, the spell windows and the menu); not reached: other rooms, death, most spells.

## Observations (basis; scope: this recording)
- observed: 0x9938 is a table-driven shifted XOR plotter (entry 0x632B + 8*A; pixel loop at 0x9B7A-0x9BA6: A XOR (IX+0) stored back), 61,476 calls, 8.1 M pixel bytes, median 33,238 T per call, 16 call sites. It also draws pictures in windows, so figure and window callers must be separated.
- observed: attribute RMW painter at 0x9CAF-0x9CB5 (107,603 read-modify-writes in 14,000 frames): loads the cell, merges the sprite colour through a mask (XOR E, AND D, XOR E), stores. A cell's mask bit 6 skips it. The value read is only merged back into the same cell; nothing branches on it. 0xD6C0 and 0x92E8/0x93DE read attributes for window highlights and a full attribute clear, not for figures. Whole-recording readers list (scan --writers on 0x5800-0x5AFF, 14,000 frames): 0x9CAF, 0xD6C0, 0x92E8, 0x93DE only. So this is NOT the attribute-shadow class on the evidence of the first 14,000 frames; the later 88,000 frames are not scanned for this.
- observed: 0x81FE is a whole-screen attribute flash with border OUTs (17 calls); 0x6EB8 draws room tiles (95,921 calls, 283,695 attribute writes); 0x8E7B prints text cells (286,372 calls); 0x95D4 and 0x9611 clear areas.
- observed: pacing: 102,093 interrupts accepted in 102,132 frames; IM 2 handler at 0xFFFF (a ROM-vector jump), also IM 1 at 0x0038 x992; whether the main loop waits on a HALT or flag is unmeasured. R reads unmeasured.
- inferred: figures are drawn and erased by XOR (survey fact xor yes, no back buffer), so incremental sprites per plot work as in `lesson.incremental-draw-engines`; the 33 kT median per call at 69,888 T a frame means few figures per frame at low update rate.
- unknown: figure counts per frame and the peak against 128 sprites; which table entries are the Knight, characters, objects and balls; frame pacing; the colour clash (the attribute painter gives figures the cell's paper with a chosen ink, so removing the paint on conversion is not a plain no-op: decide whether the sprite takes the painter's ink).

## Open
- Which 0x9938 callers draw figures versus windows; pacing; the later 88,000 frames for attribute readers; not covered: death path (0x6A32), other rooms.

## Patch plan (STANDARD 4-5)
- Chosen: none yet. Likely `patch.xor-overlay-keep-ula` after the callers are separated. Rejected: the sibling's masked-clean-box composer (that build's code is absent here).

## Lessons
- [kb lesson.shared-code-with-converted-game-prove-by-bytes: counter-case, same game but no shared code] failed: the survey's "same code" scores (0x8E7B vs 0xAB18 in the 128K sibling, 1.00) read as a shared plotter and the coordinator's note as one game with shared hook windows; a byte search for every hook-site and the 0xAD0F plotter from the sibling's engine found none of them in this snapshot (only data tables at shifts -176/-45/0 and a 16-byte ball fragment). Same game and title, different build. Cost: about 8 tool calls. Warning sign: the sibling's detector requires a non-48K snapshot and the sibling uses a clean-box composer while the survey here says xor yes, no back buffer.
- [kb lesson.prove-identity-from-own-bytes: Spellbound 48K] worked: the title screen and RAM strings (author, year, KNIGHT-TYME) in the recording's own preview plus the tape block list (three blocks, one load) settled "which Spellbound" and the "level-overlay" label in two calls; the label came from a name guess, the bytes said single load.
- [kb lesson.figure-colour-cells-read-back-as-map: counter-case, painter reads only its own cell] worked: reader scan of 0x5800-0x5AFF over 14,000 frames (python scan, about 15 minutes, memory hooks) gave 4 reader instructions; disassembling the busiest (0x9CAF) showed a masked merge into its own cell, not a collision map. Applies when the readers list is short; a full-recording scan with memory hooks was too slow to wait for (102,132 frames, started and not finished).
- [none: environment trap met by two games, noted in Friction for the coordinator to place] process: a scratch disassembly script named dis.py shadows the stdlib `dis` module and breaks `import skoolkit` (another game hit it: it is not local). Use a different name; the shared disassembler helper is nexclash.kb._disassembler (config object needed, plain Disassembler(mem, True) fails).

## Friction
- reuse: [none: no sibling hooks apply; kb survey matches pointed at the wrong build]
- retries: [none: no logged retries; one scratch-script name clash and one wrong Disassembler constructor call]
- environment: [none: no git or harness workaround; two long scans run in the background, the full one left unfinished and stopped]
- hand-rolled: [none: byte-shift comparison of two snapshots done by a scratch script (shingle shift histogram), worth a probe if a third build appears]
- scratch: [none: scratch scripts (zdis.py, cmp.py) dropped, not kept]

## Technique use
- patch.xor-overlay-keep-ula: helped: named as the likely card from the pure-XOR loop at 0x9B7A (not applied yet)

## Lesson use
- lesson.xor-overlay-needs-no-state: no help: not designed yet
- lesson.shared-code-with-converted-game-prove-by-bytes: used: it said to prove by bytes; the proof came out negative for code

## Stage log
- 2026-12-13 stage 2 (analysis and gate, no design): about 45 tool calls.
- 2026-12-13 stage 2 (analysis and gate, no design): about 1.5 h, about 50 tool calls.
