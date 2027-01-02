# The build's memory against the original's (the divergence check), the ROM, free memory

For the agent in B1 and B2 whose build differs somewhere, and for the designer who takes memory. The notes lines' forms: docs/NOTES_LINES.md.

B2's divergence check (`nexclash/divergence.py`) compares all game memory and every register at each `Pace pass`. A difference by design needs a line of its
own in the notes; with no line there is no exception. FOLDER/pace/DIVERGENCE.txt has the result; docs/PACE.md says what it gives for the pace.

| The build | Line |
|---|---|
| keeps a few bytes different (figure graphics blanked, the game composes its cells) | `- Build's own bytes:` |
| runs a whole loop of the game in a hook | `- Replaced loop:` |
| leaves its figures out of the buffer the game composes its picture in | `- Figure buffer:` |
| puts the figures back for a routine that decides by the picture | `- Picture made whole:` |
| leaves the ULA screen as the original's, and the game keeps variables in it | `- Screen compared:` |

## The build's own bytes
One line a range:

    - Build's own bytes: 0xDFB3-0xDFBA: written by 0xE05B-0xE441; read by 0xE05B-0xE441: the cell composer, figure graphics blanked

Not compared, they are watched at every instruction of both: a read or write
by code the line does not name is a counted fault with its address, and so is code run from them or the stack in them. A named
reader whose value then changes anything else fails too. At most 64 bytes a build, a named routine 2,048, never
the screen or system variables. A profile's hook binary at `scratch.area` needs none, watched against the original and game code. The line is in DIVERGENCE.txt, the stage report and what `marks.py release` says
the PR must name. `python -m nexclash.divergence ... --own 0xA-0xB` lists a range's readers and writers: read that code, write the line.

## A replaced loop
A hook that runs a whole loop of the game itself (a melt, a wipe) leaves the loop's closing jump pointing into the hook's own bytes. The hook
span test excuses a short loop by itself; a longer one needs its range, first byte = the hook, last = the closing jump's end:

    - Replaced loop: 0xA02D-0xA0A5: the hook runs all 8,192 pieces and leaves by the routine's own RET

The test then checks that nothing outside the range branches into it.

## A figure buffer
A build that leaves its figures out of the buffer the game composes its picture in differs all over that buffer. It has a line of its own, of any size,
one a buffer:

    - Figure buffer: 0xEA00-0xFA83: drawn by 0x828A-0x8473, 0x84E9-0x88C0; copied by 0x8160-0x8281: the figures are sprites, not drawn into it
    - Figure buffer: 0xFB22-0xFB69, 13 times 0x60 apart: drawn by 0xF5A2-0xF70F; copied by 0xF5A2-0xF70F: what lay under each figure

The line proves nothing. The check does, on the original, over its own run and over the recording (100,000 frames at most; replayed once, kept in
`FOLDER/pace/figure_buffer_reads.json`): every read of the bytes comes from the routines named, and what they read goes only onto the screen or
back into the buffers. A jump, a loop count, an address, a port or a store made from it is a counted fault with its address, in a named routine too,
and also when the game reads its picture back from the screen (`nexclash/valueflow.py`). All other memory is compared as before.
- A routine that decides by the picture (a death that eats the man on the screen until no dot of him is left) passes when a hook at its first
  instruction draws the figures back into the picture: `- Picture made whole: 0xA-0xB, with the control "<name>": <what the hook puts back>`. The name is that of
  the engine's own negative control for it (the build that does not put it back, caught over the recording). Only jumps in that routine go through.
- A save area (what lay under a figure) and a work area (a graphic shifted into place) need a line too when they differ. A width, a count or an address between
  the pixels is no picture: leave it out (`N times 0xSTEP apart`).
- One range a line: a store's pixels and its colours are two lines. The build is compared only in the passes the run reaches with the pace keys (the report's COVERED line): a build that
  leaves other bytes different in a later room passes until a run gets there, and is a fault then. Compare all memory over the whole recording in the engine's own verify, and declare every range it finds.
- In the build the named routines and its hooks may touch the buffer, nothing else. A routine at most 2,048 bytes, all together at most 4,096.
- The registers a plotter that did not run would have left are no fault when the original, run on with the build's values in them, overwrites them before it reads them; the report counts them.
- Try a line by hand: `python -m nexclash.divergence ORIGINAL BUILD --at 0xPASS --figure "0xA-0xB: drawn by ...; copied by ...: <what>" --rzx REC`.

## The screen, R and interrupts
The screen's memory (0x4000-0x5AFF) is not compared, because most builds draw there differently. A game that keeps variables in it, with a build
that leaves the ULA screen as the original's, says so: `- Screen compared: <why>`. The check then compares it like all other memory.

Hooks keep R (patch.preserve-r), and the check compares it. Only when the survey replayed every recording whole and found no read of R
is a difference in R alone advisory: DIVERGENCE.txt counts it, and one LD A,R by the game brings the comparison back. A survey cut short
proves nothing. A pass inside a hook call is compared at the next pass outside it. A window too long to trace whole keeps its first 20 million
reads: a difference with no cause among them is unknown ("NOT MEASURED beyond"), never a pass.
An interrupt routine that reads R for a noise, and comes while a hook runs, reads the hook's R: a noise by chance as much as the original's own. It is no fault only when the routine,
run with the original's R, with the build's and with every bit of it turned over, leaves the same memory and registers; one that stores what it read, or sets R, stays a fault. The report counts them;
how the noise sounds is not compared.
An address of hook code that the game's own set-up writes into a jump is lost at the first re-sync: the report says A HOOK SWITCHED OFF and gives the `- Build's own bytes:` line that keeps
it, with the jump as the reader.

## The ROM under the build
A build without an alternate ROM runs on the machine's own 48K ROM, NextZXOS's, which differs from Sinclair's in 6,423 bytes.
- The survey's plain conversion says when the start goes on through ROM code that is not there (BASIC's PAUSE, back into the statement loop). The plain build then brings Sinclair's ROM by itself;
  the sprite build must too (card patch.whole-altrom-image). The boot check and `rom_paths` refuse a build without it.
- "Only if the game itself returns to BASIC" is said, never a fault. Decide it when the game is new. Where a run shows the need, the record's `"plain_rom": "sinclair"` brings it.
- A build that starts in BASIC is also held against every ROM instruction the original runs on its way into the game: hooks that stand on BASIC's own code break it. Move them, or start the build further on. Any change of a plain build or its ROM: start the FINAL files from cold on an emulator with the Next's ROM, with a key; a first repair passed every check here and showed garbage there.
- A dump that cannot be built goes into docs/unsupported_dumps.json (reason, message, hint); the build and the gate refuse it by its MD5.
- NextZXOS's interrupt routine calls 0x386E, in slot 1. A hook page there with interrupts on, or an own ROM filled from the Next's with other bytes there, crashes on the machine: a FAULT of the look, the divergence check and hookdiff. Bring Sinclair's ROM; a page that stays in slot 1 goes with it (`ram_slot1_after_alt`).
- A write to port 0x7FFD puts the ROM back into slots 0 and 1. Where the game's interrupt handler makes one (music in another bank) and comes while a hook page is in slot 0 or 1, the hook goes on in the ROM: a FAULT of the look, the divergence check and hookdiff. Put a veneer in front of the handler that gives the slot its page back (card lesson.paging-write-hides-hook-code), or keep the hooks out of these slots.
- A 128K game that runs ROM 0 (its BASIC, the menu, a return to BASIC at the end) needs a build that brings the 128K's ROM 0 (`patch.altrom0`): NextZXOS has another program there. `rom_paths` says it, for a plain build too. `tailplace.bring_rom128(patch, page)` gives a build both of the 128K's ROMs, the record's `"plain_rom": "128"` the plain one. `rom_paths` compares such a build with the 128K's own ROM 1, keypad code included; one byte of that code wrong and it is compared with the 48K ROM, as before.

## Free memory
The survey looks at the first 15,000 frames of a long recording, then for its start-up tail and every free span it lists in all of the rest
(`nexclash/wholescan.py`, about 10,000 frames a second): a tail that is used gets another place, a span says free or NOT FREE. Before a hook keeps something in the
game's memory: `python -m nexclash.wholescan REC.rzx 0xA-0xB [bankN:0xA-0xB]`. `rom_paths` looks for the tail to the recording's end on a `--quick` run too.
Once every byte of the tail has been written over, the two machines are the same and the scan ends there.

## Very long recordings
500,000 frames or more (`nexclash/longrec.py`). A scan plays them in ten parts side by side. A full `--verify` replays the first 20,000
frames and 24 random sections of 2,000, one in each equal stretch, and looks for the start-up tail over all of it. The places follow from the recording's and the builds' MD5s: nobody picks them,
and a changed build gets others. One faulty section fails the build. The run and the stamp (`replay`) say it was a sample, of how many frames; `--recording` replays every frame.
