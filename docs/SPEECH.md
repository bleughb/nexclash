# Speech (SP0256 allophones): engine and the Currah uSpeech direct front-end

Milestone M1 of the speech work. The engine speaks SP0256-AL2 allophone codes from a PCM bank (SPB1). The first
front-end lets programs that drive a Currah uSpeech directly speak on a Next. Speech builds are opt-in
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
  - Bit 6 of the code is ignored: the pitch stays as the last 3000h / 3001h write left it.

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
