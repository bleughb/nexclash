# Speech (SP0256 allophones): engine and the Currah uSpeech front-ends

Milestones M1 and M2 of the speech work. The engine speaks SP0256-AL2 allophone codes from a PCM bank (SPB1).
M1's front-end lets programs that drive a Currah uSpeech directly speak on a Next. M2 adds the Currah ROM path:
programs that speak through the unit's own ROM (its buffer at 0xFF51 and BASIC `s$`). Speech builds are opt-in
(`python -m nexclash.speech build ...`). No existing build changes.

## What a speech build is

- The SD save build (nexclash/sdsave.py `SdPatch`) plus speech (`nexclash/speech.py` `SpeechPatch`). 48K snapshots only.
- **Stubs** live in alt ROM image 1 at 0x3B00-0x3B7F (all 0xFF in the 48K ROM; the SD save stubs end below 0x3B00).
  - Each stub keeps the program's registers and flags. A read returns its byte in A.
  - It turns interrupts off, maps the module page at slot 0 and calls it. Then it puts the ROM back and turns
    interrupts on again if they were on.
- **The module** (`asm/speech.asm`, profile `docs/profiles/speech.json`) is in page 84 (bank 42). Page 85 is free.
  - It runs at 28 MHz on its own stack, then gives back the program's speed.
  - Its config block (`cfg_*` symbols) is filled in by `speech.module_page`.
- **The bank** is an SPB1 file in pages 64 on (banks 32-41, 20 pages at most).
  - An entry's page is mapped at slot 1 only while its samples are read.
  - The module checks the bank once: magic, 64 codes, one pitch, 8 bits and the voice tag the build expects.
  - Any other bank turns the engine off (the wrong-bank control).
- **Sound** goes through the copper, which writes NextReg 0x2D (DAC A+D) once per raster line.
  - The list has 311 slots (WAIT line k, MOVE 0x2D,sample) and restarts each frame, giving about 15.6 kHz.
  - The list is a ring. Each engine call writes the slots the beam has passed since the last call, and those play
    one frame later. So the engine needs a call at least once a frame: the game's speech calls, its busy polls, or a
    **tick site** in its interrupt routine.
  - Why not the zxnDMA: its source must be in the 64K map, and the bank cannot stay mapped while the game runs.
  - 50 Hz only: a 60 Hz frame has fewer lines than the ring.
- **Pitch** is set by the step through the samples (8.8): 160/256 normal, 171/256 for the 7% higher 3001h. The
  change is instant; on the chip it glides. This departs from STAGE2's "pitch via prescaler", for the copper.
- **Chip model**:
  - A one-deep latch: a write while one already waits replaces it.
  - Busy (bit 0) = speaking or latch full.
  - The last allophone's final frame repeats (SPB1 loop) until the next code. A pause ends in silence.
  - Direct path: bit 6 of the code is ignored; the pitch stays as the last 3000h / 3001h write left it.
  - ROM path: bit 6 of a buffer code gives its pitch (set high), as on the unit.

## The Currah direct front-end

- **Sites.** `speech.GAMES` lists each game's uSpeech accesses. Each becomes CALL stub, the same length, and is
  proved by its original bytes first.
- **Accesses replaced:**
  - LD (1000),A: speak
  - LD A,(1000): busy
  - LD (3000),A / LD (3001),A: pitch
  - LD (0038),A / LD A,(0038): page the unit in or out
  - LD A,(0039): the unit's ROM byte, 0xF1 when paged
- **Paging.** The module tracks the paging state. Unpaged reads give the Sinclair ROM's bytes, as on a Spectrum
  with no unit. The engine off gives the same: no sound, and busy reads 0x6D.
- **New titles.** `python -m nexclash.speech scan GAME.z80` lists the access instructions. They are leads; prove
  each site before adding it to GAMES.
- **Games**
  - **Terrahawks** (CRL, 1984): IM 2 routine 0xB911, tick 0xAE0F. The pitch comes from bit 6 (0xB941, replaces
    LD (DE),A / LD (1000),A).
    - Its BASIC turns speech on only when PEEK 65367 <> 62. On a machine with the unit, RAMTOP has moved.
    - 0x944B LD A,(FF03) becomes LD A,1.
    - The BASIC menus speak through the uSpeech ROM's own s$ feature, which is not in M1.
  - **All or Nothing** (Abbex, 1984): routine 0xA400, tick 0xAAAC. Its no-unit test (CP 6D at 0x766E) works as on
    the real unit.
- **Programs written for the engine** (`--direct`) call the stubs themselves: the uSpeech test suite port.

## Checks (M1, OverSpec headless)

- Each allophone's capture (DAC wav) is compared with the bank's entry by normalised correlation.
- **Terrahawks** says "Terrahawks" at game start: 8 allophones, median 0.96.
- **All or Nothing**: 126 allophones, median 0.98.
- **The uSpeech test suite port**, all allophones 5-63: median 0.98, min 0.73 (fricatives lowest).
- **Pitch**: 3001h measures 1.066 x 3000h.
- **Busy time** tracks the entry length (AA / JH 252 / 265 counts for 68.2 / 71.7 ms).
- **Negative controls:**
  - Engine off: silent, the copper never started, busy reads 0x6D, and the suite reports no unit.
  - Wrong bank: the same.
  - Comparing against a different bank gives correlations of about 0.1.

## The Currah ROM path (M2)

Our own clean-room model of what the uSpeech ROM does each interrupt. It is written from the Currah manual, the
published workspace notes and black-box tests of the unit, never from a disassembly of its ROM (Sources below).

- **Hook.** The 48K ROM's IM 1 routine has CALL KEYBOARD at 0x004A. In the alt ROM's low image (the SD save build
  already supplies it) it becomes CALL 0x3B68, a trampoline: CALL st_irq / JP 0x02BF. IM 1 games only.
- **Workspace** (the unit's, at the top of RAM):
  - 0xFF51 is the buffer head. 0xFF54/55 is the pointer: the next free byte, one below the last code. The buffer
    runs down from 0xFF51 to pointer + 1. Empty: pointer = 0xFF51.
  - 0xFF57 is the flag byte: bit 1 = key voice on, bits 7 and 2 are cleared each interrupt.
  - The build sets the workspace up in the snapshot (as the unit does at power-on; `init` in GAMES). Not at the
    first interrupt: Lunar Jetman [a2] runs with interrupts off until its first feed, so its first phrase was lost.
- **Each interrupt** (`fn_irq`):
  - A pointer above 0xFF51, or at / below RAMTOP, is reset to empty. An error report (ERR_NR not 0xFF) empties the
    buffer.
  - With `basic` (GAMES): the flag byte's bit 1 follows the BASIC variable `keys` (non-zero = on). At run time
    (FLAGS bit 7), a new `s$` (first character not `*` or `?`) is parsed. Accepted: its codes go into the buffer,
    but only when they all fit (n <= pointer - RAMTOP - 2; else `s$` waits), and `s$(1)` becomes `*`. Refused:
    `s$(1)` and the character after the faulty one become `?`.
  - When the engine's latch is free, the head code is taken, the rest moves up one, and the pointer goes up one.
    The code starts now when idle, else waits in the latch with its own pitch.
  - An empty buffer ends a sustained final frame with PA1, as the unit does.
- **The s$ parser** (`nexclash/currah_text.py`, and the same rules in asm; `asm/speech_text.inc` is generated by
  `currah_text.make_inc()`):
  - Letters a-z (not q or x) are single allophones. Groups in brackets, such as `(ee)`, `(ch)`, `(aer)`, come from
    the manual's table, longest first. A capital gives high pitch; for `(aer)` and `(ear)` the middle letter decides.
  - Pauses: `'` PA2, space PA4, `,` PA5 (all high pitch); `.` PA5 low then PA5 high; an empty `()` PA4.
  - Three entries differ from the manual's printed table, by black-box test: `(gg)` 41 (printed 61), `(ll)` 62,
    `(zh)` 38 (printed 33).
  - Known differences from the unit: it also accepts `(sss)`, `(hhh)` and `(on)` (collisions in its lookup); ours
    refuses them.
- **Not yet:** the key voice (the unit speaks each key while bit 1 is on). The flag is kept; nothing is spoken.
- **Games**
  - **Lunar Jetman** (Ultimate, 1983) [a] and [a2]: the feed routine at 0xB9C0 / 0xB9BC is the proof. Menu choices
    and game events speak.
  - **Lunar Rescue** (Lyversoft, 1983): feed routines at 0xD6D8 on. Speaks "chocks away" at take-off.
  - **Terrahawks**: the title and menus now speak through `s$` (`basic`), as well as the M1 direct game speech.
  - `--direct --rompath` gives a program written for the engine the ROM path too.

## Checks (M2)

- **Parser vs the real unit:** 308 black-box vectors (the real ROM run in a simulator, kept outside the repo):
  305 match exactly (codes, pitch and `s$` after) = 99.0%. Accepted 269/272, refused 36/36. The 3 differences
  are the collisions above. A changed table entry (negative control) drops it to 93.8%.
- **Asm vs Python:** `python tools/speech_parser_check.py` runs the module's parser in SkoolKit's simulator on 50
  phrases and 4 capacity cases: no differences (and on all 308 vectors locally).
- **OverSpec, every build loaded through real NextZXOS (`.nexload`):**
  - Lunar Jetman: the codes equal the real-ROM run's ("cursor joystick", "kempston joystick"); 104 allophones,
    median 0.96.
  - Terrahawks: title, copyright and menu `s$` speech plus "Terrahawks" at game start; 75 allophones, median 0.97.
  - Lunar Rescue: 8 allophones, median 0.95.
- **M1 regression** with the M2 module: All or Nothing median 0.98, the suite 0.97.
- **Negative controls:** engine off and wrong bank are silent (DAC peak 0) for Lunar Jetman and Terrahawks;
  comparing Lunar Jetman's capture with another bank finds no match.

## Sources (the ROM path)

- The Currah uSpeech manual (allophone table, s$ and keys rules) and a published feature on the unit's workspace
  (0xFF51 buffer, pointer, flag byte). Both are named in CREDITS.md.
- Black-box tests of the unit's ROM, run (never read) in a simulator; the vectors stay outside the repo.
- Nothing from a disassembly of the Currah ROM. No ROM or ROM-derived data is in this repository.
