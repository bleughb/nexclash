# SD save

Decision (2026-12-10): a build saves to the SD card by default, with no option to turn it on. The hard part is
working out what in a program saves, and how. The module takes over whatever the scan proves it can handle;
everything else is reported.

```
python -m nexclash.sdsave scan GAME.z80              what saves, loads or prints, and whether the module takes it over
python -m nexclash.sdsave build GAME.z80 OUT.nex     plain conversion with SD save (48K or 128K)
python -m nexclash.sdsave check                      the module test (with sdauto's, below)
python -m nexclash.sdauto nxccheck GAME.z80          auto + its .nxc on a game with a manual check: both variants
```

`nexclash.py auto` makes the SD build by itself for a program no dedicated engine takes (below, "In auto and the
NXC").

## What it does now (stage 1: ROM tape)

- **SAVE** through the ROM (SA-BYTES, entered at 0x04C2 or 0x04C6) adds the block to `<snapshot name>.TAP`
  in the program's folder, in the normal tape-image layout, so any emulator can open the file.
- **The name the player types** is kept as well. When a header block is saved (flag 0, 17 to 32 bytes, all ten
  name bytes printable), the module also writes `<NAME>.TAP`, holding that header and the one data block after
  it: one whole SAVE as its own tape file. A second save under the same name replaces the file.
  - The name is made 8.3: the first 8 characters, upper case, with anything other than a letter or digit
    becoming `_` (`my game!` becomes `MY_GAME_.TAP`).
  - A blank name, or one that comes out as the program's own file name, makes no named file.
  - The program's own file still holds every save, so a named file can be copied or deleted freely. Castle
    Master (a 19-byte header of type 30) was checked on the model against a file saved on hardware.
- **LOAD by name.** When BASIC's `LOAD "name"` (also `LOAD "name"CODE`, `VERIFY`, ...) looks for its header, the
  module first reads `<NAME>.TAP` (the name made 8.3 as above), so a named file copied onto the card loads even
  if the program's own file does not have it. It is the ROM's own search: the module sees the call come from
  0x0771 (after `CALL LD-BYTES` at 0x076E) and reads the wanted name 17 bytes below IX.
  - **Case is ignored (decided 2026-12-11).** When the header found has the wanted name in other upper / lower
    case (`LOAD "letter"` finding a header saved as `LETTER`), the module writes the wanted name over the header's
    name as it is loaded, so the ROM's own name test passes. Only letters fold; any other difference still fails.
    It applies to the ROM's LOAD only (from 0x0771), and to headers from the program's own file as well as from
    `<NAME>.TAP`; a program's own loader and VERIFY see the header as saved.
    - Why: the Spectrum's tape and microdrive ROMs compare the 10 name bytes exactly, so `LOAD "GAME"` skips a
      header saved as `game` on a real tape. The card's systems do not: NextZXOS and esxDOS (FAT) and +3DOS all
      match file names whatever their case. A save on the card is a file, so it follows the card's rule.
  - The data block after that header comes from the same file.
  - When the named file is missing, or its header is not the one wanted (another type, say), the search goes on
    in the program's file from its newest block, as before.
  - The program's own name, and a program's own loader (any other caller), read the program's file only.
- **LOAD "" picks the file on one line.** When the ROM's LOAD asks for any name (a name byte of 0xFF, as `LOAD ""`
  or a program's "press ENTER for the first file") and the folder holds other `.TAP` files, screen line 23 shows
  ` LOAD SDTEST.TAP     ↑7 v6 ENTER` in the ROM's characters, bright white on blue. No list is drawn.
  - The first file shown is the program's own; the others follow in the folder's order (8.3 names, no folders,
    up to 37). 7, Q or cursor up and 6, A or cursor down step through them, round from the ends.
  - ENTER loads the one shown, as `LOAD "NAME"` would (its header, then its data, then the program's file if it
    has no header that fits). SPACE loads from the program's file.
  - Keys are read from port 0xFE once a frame (NextReg 0x1F, raster line 192); a key down when the line appears
    (the ENTER that started the load) counts only once let go. The line goes back as it was, and the module waits
    until every key is let go, so SPACE is not read as BREAK by SA/LD-RET and ENTER does not reach the program.
  - No other `.TAP` file in the folder: no line, as before.
  - Directory calls: F_OPENDIR (0xA3) on "." with B = 0, F_READDIR (0xA4) into BOUNCE, F_CLOSE, as NXC's
    firmware reads folders. CSpect lists the folder (the line works there) but refuses F_CLOSE on the folder's
    handle and then every F_OPEN, so the load itself is checked on hardware.
- **LOAD** through the ROM (LD-BYTES, entered at 0x0556 or 0x0562) reads blocks from that file, newest first:
  - A header search gets the newest header of the length asked for. Each repeated search gets the next older one,
    and the program's own name test decides, as with a real tape.
  - A data load after a header gets the block that follows that header.
  - A headerless load gets the newest block with that flag and length.
  - VERIFY compares the block instead of loading it.
- A load the file cannot answer carries on with the real tape routine (the Next's EAR input), as if the card
  were not there.

### The program's own copies of the tape routines

Many programs carry their own copy of SA-BYTES and LD-BYTES, moved elsewhere in RAM and often retimed. Level 9
and Mosaic adventures, Rainbird, Mandarin and many others save positions this way. The user agreed (2026-12-11)
that the build may write a jump into the program's code for these. The jump goes in the `.nex`; the `.z80` is
never changed.

- **A SA-BYTES copy** is found by the ROM's own opening (`LD HL,1F80 / BIT 7,A / JR Z,+3 / LD HL,0C98 /
  EX AF,AF' / INC DE / DEC IX`, with or without the DI after it). Its `LD HL,1F80` becomes `JP 04C6`, the hooked
  ROM entry, so the save goes to the card as any ROM save does. A copy that pushes its own SA/LD-RET first keeps
  that push, so its own ending still runs.
- **A LD-BYTES copy** is found by the ROM's first edge test (`IN A,(FE) / RRA / AND 20 / OR n / LD C,A / CP A /
  RET NZ / CALL`) with `INC D / EX AF,AF' / DEC D` within 48 bytes before it. The `IN` becomes `JP 0562`. A load
  the card cannot answer goes on to the ROM's tape loader at the ROM's speed, not the copy's, so a retimed copy
  cannot read its own tapes after that.
- **Carry (2027-01-02).** At the ROM's entry carry clear means VERIFY: the memory stays as it was and the load still
  says OK. Many copies have no verify in their byte loop (after `EX AF,AF' / JR NZ` the ROM's `JR NC` is missing, or
  goes to the next instruction), so they always load and their callers leave carry clear (Nosferatu the Vampyre).
  `sdsave.loader_carry` reads the loop. No verify: the jump is `EX AF,AF' / SCF / EX AF,AF' / JP 0562` (6 bytes). The
  ROM's verify is there: `JP 0562`, and carry is the caller's. Any other loop is not known to load: every SD build
  prints a warning with the address, `scan` says `NOT KNOWN TO LOAD`, and `sdengine.install(copies=True)` refuses it.
  Level 9's 128K loaders are such a loop: they store the block's flag byte as the first byte of the data (IX is one
  less and DE one more than at the save), which the card's load does not do. Their saves go to the card; a RESTORE
  from it cannot find the block, by the code (not run).
- **Only programs that save** have their copies taken over (a SA-BYTES copy, or a call to the ROM's SA-BYTES). A
  program that only loads with its own copy is left as it is.
- **128K:** only when the snapshot has ROM 1 paged. A jump to 04C6 with ROM 0 paged would land in the 128K editor
  ROM.
- **The 2026-12-11 survey** of 13,521 snapshots found copies taken over in 534 snapshots (270 titles).
- **Proof:**
  - `copies_check` in the model test covers a copy with its own return, one without, and a loader in Level 9's
    form. A build without the jumps must fail it.
  - Under real NextZXOS in OverSpec (a local scenario script), five programs were each stopped mid-game,
    saved 256 bytes through their own SA copy and loaded them back through their own LD copy. All five returned
    with carry and gave the bytes back, and each card file was the block saved. The five were Monty on the Run
    (48K) and Tetris, Gnome Ranger, Knight Orc and Light Corridor (128K).
  - Gnome Ranger's own SAVE, typed in the game (`gnome1.py`), wrote `GNOME.TAP` with Level 9's 3-byte header and
    the 2,048-byte position. Its RESTORE first asks for a word from the printed manual, so the in-game load was
    not run.
  - On hardware (the owner's N-Go, 2026-12-12), the same `GNOME.nex` saved from the game and `GNOME.TAP` appeared
    on the card.

#### Copies found by their body (2026-12-12)

Many copies have an opening of their own (a different register set-up, a pushed return, the flag from elsewhere),
so the ROM's opening is not there. These are now found by the body that follows it.
- **The rule.** The body of SA-BYTES (from 04D5 `LD A,02` on) or LD-BYTES (0562 `IN A,(FE)` to its `RET`) is
  proven instruction by instruction (`SA_RX`, `LD_RX`). Only what changes the tape's timing, the border and MIC
  colours, or BREAK may differ:
  - NOPs between instructions;
  - `LD A,n / OR A` for `XOR A / INC A`;
  - another BREAK key, no BREAK test, or `RET M` for `RET NC` (S is 0 there, from the `RL L` that ended the byte);
  - no closing pause.
  Every relative jump must land on its own instruction, and every absolute jump must agree on one run address:
  here, where the copy is moved before use, or the ROM itself. Such a body sends the ROM's block from the
  registers it starts with, whatever its opening did. These copies do not count:
  - one whose checksum starts from 0 instead of the flag (Kenny Dalglish Soccer Match jumps one byte early);
  - one that saves backwards (Great Fire of London);
  - one with `BIT 7,A` for `BIT 7,B` (Holiday in Sumaria);
  - one with another byte encoding or no parity (Skool Daze, Back to Skool).
- **SA-BYTES.** The jump goes over the `EX AF,AF'` before `INC DE / DEC IX (/ DI)`. There A is the flag, IX the
  start and DE the length, as at 04C6, so it is `JP 04C6`. A body that goes on to code of its own after the block
  (Ocean's Tai-Pan, Scrabble DeLuxe, Mikro-Gen's Laserwarp, Domark's Empire Strikes Back, and others) gets
  `CALL 04C6`, then its own BREAK ending (`RET NC` or `JP NC,n`, on the module's carry), then `JP` to that code.
  - **An ending `JP NC,0` (BREAK resets the machine) becomes `RET NC` (owner, 2026-12-13).** A failed card save
    must not reset the game. It returns to the caller with carry clear, as the ROM's SA-BYTES does on BREAK.
    The one case in the survey is Witch's Cauldron at 89A3 (both dumps). That copy belongs to a whole-memory saver
    at 8965 (screen, then 0x604A-0xFFFF, then `JP 0`), and nothing in the game calls it. The game's own save is the
    copy at FE86, which ends in the ROM's way.
  - Proof in OverSpec (a local scenario script): a folder with the save file's name was made on
    the card first, so the module could not write the file. Witch's Cauldron was then called at 89A3 and at FE86
    mid-game. Both returned to the caller with carry clear, and the game ran on. `body_rule_check` builds such an
    ending: `JP NC,1234` must be kept and `JP NC,0` must become `RET NC`.
- **The module after a save** now leaves IX past the block and DE = FFFF, as SA-BYTES does, so that code sees
  what the copy would have left. This changes every SD build's module; plain conversions are not touched.
- **LD-BYTES.** `JP 0562` over the `IN`, when `INC D / EX AF,AF' / DEC D` comes within 48 bytes before the body,
  or before every jump or call to it. One level of jump table is followed: CRL's 3D Game Maker library is reached
  so, and the games made with it use the same loader.
- **Not taken over:**
  - a jump or call from outside the body into the bytes the jump covers;
  - an LD body not reached from that opening (Evaristo el Punky, one Carlos Michelis 3 part, Priest & Vampire);
  - **a body-only SA copy in a program with nothing that can read the card back** (no LD-BYTES copy taken over,
    no call to the ROM's LD-BYTES). A save to the card that the program's own tape loader then looks for on the
    tape would be worse than the tape. The ones left are leftover whole-memory savers that nothing calls:
    Laserwarp, The Untouchables, Future Knight [a].
- **Two speeds (owner, 2026-12-13: Ficheiro Astor).** Before its own copy, a copy may test `DEC B / JP Z` and go
  on in the ROM's own body at the same instruction:
  - SA: `EX AF,AF' / DEC B / JP Z,04D1 / INC DE / DEC IX (/ DI)`;
  - LD: `LD C,A / DEC B / JP Z,056B / CP A`.
  Either way the block is the ROM's, from the same registers, so the usual jump goes over the `EX AF,AF'` or the
  `IN`, and both speeds go to the card. A `JP Z` anywhere else is not this. The copy's own speed may also read
  its data with an edge routine of its own, next to the ROM's for the leader. Each such routine must then be
  LD-EDGE-1 (or LD-EDGE-2 calling it) apart from the delay and the border colour (`_edge`).
  - Ficheiro Astor: F9FC (save) and FA77 (load).
- **A loader that starts on the leader at once (owner, 2026-12-13: Compact Editor).** It has no wait for the
  first edges and no BREAK test before the leader. A leader edge that comes too soon, or too few of them, start
  the leader again. Its border colour may be set its own way, and its edge routines may have no delay. The data
  part is LD-BYTES' own (`LD_RX2`), and its edge routines are always proven. It opens with
  `LD A,flag / OR A / SCF / EX AF,AF'` (flag not 0: NZ, LOAD).
  - **Taken only as half of a pair:** an SA copy that is taken over must have `LD A,` the same flag within 12
    bytes before its site. A loader alone could be a game's level loader, and it stays on the tape.
  - Compact Editor: save B3FC and load B482, flag 0x56.
  - The same save/load library, with the same pairing, is in four more snapshots, which are now taken over too:
    Addams Family x3 (flag 0x88; the two with ROM 0 paged are not patched), Altered Beast, Dominator (flag
    0x56) and Out of This World (0x88). Soundtracker Song Compiler has the loader alone, so it is left.
- **Survey** (the snapshots of a local survey list): 60 more are taken over by these rules.
  - 34 have an SA copy taken (8 of them with an LD copy as well).
  - 26 have an LD copy only (the 3D Game Maker family).
  - Two of the 60 are the Addams Family dumps with ROM 0 paged, which are not patched.
  - 11 are left for the reasons above.
- **Proof:**
  - `copies_check` in the model now also has a body-only SA copy with an opening and an ending of its own (the
    save reaches the card, its ending runs, IX and DE are as SA-BYTES leaves them), and a loader that reaches the
    LD-BYTES body through a jump table. These copies are made here from the ROM's bytes.
  - `body_rule_check` makes copies that must not be taken over: the checksum from 0, `BIT 7,A`, a jump into the
    covered bytes, and an LD body without its opening. The same copies unchanged must be taken.
  - Under real NextZXOS in OverSpec (a local scenario script), 13 builds were each stopped mid-game.
    Each saved 256 bytes from 0xC000 through its own SA copy and loaded them back through its own LD copy (or
    the ROM's). All 13 returned, gave the bytes back, left IX = C100 and DE = FFFF, and each card file was the
    block saved. The 13: Hunchback the Adventure 1, NeverEnding Story (48K part 1 and 128K), Bored of the
    Rings 2, Tai-Pan, Scrabble DeLuxe, Witch's Cauldron, Wriggler, Hollywood Poker, 3D Game Maker, A Day in the
    Life of Arnold, Empire Strikes Back and Stir Crazy.
  - In-game (`ingame.py`), Hunchback the Adventure part 1 saved with its own `SAVE` (one 185-byte block, flag 09,
    and the game's own verify said OK). The player then walked west, and `LOAD` brought them back to where they
    saved. The keys for every build are in that folder's `TESTS.txt`.
  - Ficheiro Astor (at F9FC and FA77) and Compact Editor (through its own entries B3EC and B470, flag 0x56) saved
    256 bytes and loaded them back, the same way, in OverSpec. Each card file holds blocks of the right flag
    with good checksums.
  - `body_rule_check` covers the two-speed and leader-at-once copies, with controls that must not be taken:
    - `JP Z,04D2` or `JP Z,056C` instead of 04D1 or 056B;
    - an own edge routine with `AND 40`;
    - a leader jump that misses its label;
    - no opening;
    - no SA copy with the same flag, or one with another flag.

Parts:
- `asm/sdsave.asm`: the module. It is assembled into `docs/profiles/sdsave.json` with
  `python tools/asm2profile.py sdsave`.
- `nexclash/sdsave.py`: the build patch (SdPatch), the scan and the test.

How it is placed:
- **Alt ROM image 1** is the build's copy of Sinclair's 48K ROM. In it, 0x04C6 and 0x0562 become `JP`s to small
  stubs written into SA-BYTES's own body, which is no longer used. A program that calls into the middle of either
  routine does not reach the stubs; the scan reports it as `rom tape inside`.
- **The module** sits in bank 45. The stubs map its first page (90) at slot 7 while it runs. It never uses the
  program's stack. Printing has a page of its own (below, "Pages").
  - Each card call puts slot 6 back as it was before the call (`c_call`), because the cell's 7FFD write pages a
    bank there. A negative control drops that and must fail.
- **Pages** (2026-12-13). Saving and printing are in separate pages, each with room to grow:

  | page | bank | slot while it runs | holds |
  |---|---|---|---|
  | 90 (`MP`) | 45 | 7 (0xE000), mapped by the ROM stubs | save / load: tape, +D / G+DOS, PAW +3, TR-DOS, the games' own +3DOS calls, LOAD "" picker; the card calls, the cell, the variables; the print entries `sd_pr` / `sd_cp` |
  | 91 (`MP2`) | 45 | 6, through a `far` like the print page's | free, for the save / load side to grow into |
  | 88 (`PP`) | 44 | 6 (0xC000), through `far` | every printing routine: LPRINT / LLIST text to NAME.TXT, COPY (PBM, BMP, PCL, PCLMONO, PS, PSMONO, ESCP), PRINTER.CFG, the network printer; its 1K COPY buffer at 0xDC00 |
  | 89 | 44 | | free, for printing to grow into |

  - The call between them: the ROM's print and COPY stubs reach `sd_pr` / `sd_cp` in page 90, which keep the
    program's SP and registers (and, for COPY, `ctx_in` / `ctx_out` around the call) and call `far` with
    `p_char` / `p_copy`. `far` maps page 88 at slot 6, calls, and puts the program's page back. A text line's
    card write (`pr_flush`, in page 88) makes its own `ctx_in` / `ctx_out` there, which keep and put back page 88.
  - Code in a slot-6 page must not read or write the program's memory above 0xBFFF: `peek` / `poke` / `mem_at`
    map the program's slot-7 page at slot 6 for that. The print code reads only the screen at 0x4000, so it
    moved whole; the disk hooks use `peek` / `poke`, so they stay in page 90.
  - Why bank 44 is free: an SD build is a plain conversion (`sdsave.SdPatch`, the only user of the module). Its
    banks are the snapshot's (0-7), the stub's (10, `z80tonex.STUB_BANK`), the alt ROM images (12 / 13,
    `ALT_HI_PAGE` / `ALT_LO_PAGE`), the module (45) and the 128K editor ROM source (46, `ROM128_0_BANK`, 128K
    only); bank 47 (`ROM48_BANK`) is taken only by builds that fill the alt ROM whole, which SD builds do not
    (SDTEST.nex lists banks 0, 2, 5, 10, 12, 13, 44, 45; a 128K build adds 1, 3, 4, 6, 7, 46). Nothing else in `z80tonex.convert` / `write_nex` adds a bank, and
    `extra_banks` from the patch is the only other source. Bank 44 is inside a 768K Next, as 45-47 are. Builds
    without the SD option never take the module or the print page and are byte for byte as before.
  - Room left (2026-12-13, with +D / PAW +3 / TR-DOS / +3DOS and COPY=ESCP all in): page 90 3886 of 4608 bytes
    (722 free below its variables at 0xF200), page 88 4005 of 7168 (3163 free below the COPY buffer), pages 91
    and 89 empty.
- **The call cell.** For each disk call the module:
  1. keeps the program's 0x5B00-0x5FFF in its own page;
  2. puts back the system's 0x5B00-0x5CFF (copied at boot, after NEXLOAD and before the game);
  3. makes the call from a cell at 0x5D00 in the layout NextZXOS needs.
- **That layout** is the one R-Type's loader proved on hardware (`games/r_type.md`):
  - 48K BASIC ROM: 1FFD = 04 and 7FFD = 10, with BANK678 and BANKM set to match;
  - MMU 2-7 = 10, 11, 4, 5, 0, 1; ROM in slots 0 and 1; alt ROM off;
  - stack and buffers below 0xBFE0; IY = 0x5C3A;
  - DivMMC automap on only for the call.
- **Interrupts.** The program's interrupt mode is never changed. IM 2 reaches an `EI / RETI` through the cell's
  own table.
- **The start-up tail in the alt ROM (2026-12-12).** z80tonex normally copies its start-up tail (about 50 bytes
  that set the paging and the registers, then jump to the game) into the game's RAM: the printer buffer, or just
  below SP. An SD build keeps the printer buffer for NextZXOS. So a snapshot with SP in the top 16K (Mosaic's
  Adrian Mole and Erik the Viking, Virgin's Growing Pains, Level 9's Price of Magik, Rainbird's Silicon Dreams)
  had no place for it.
  - Such a build now puts the tail at 0x3C80 in alt ROM image 1, just below the register block. Those bytes are
    0xFF in the 48K ROM, and nothing is written to the game's memory.
  - The stub ends `LD E,A / NEXTREG $8C,$80 / JP 3C80`. The tail's paging writes select ROM3 again, so image 1
    stays under the PC. The tail takes the $08 value from E, in the same order as before.
  - For 128K builds, image 0 is filled first, so ROM3 is the one selected when the stub jumps.
  - **Only when RAM has no place, and only when the tail ends with ROM3 paged** (`z80tonex.rom3_at_start`: every
    48K snapshot, and 128K ones with 7FFD bit 4). Builds that already had a place in RAM are unchanged, byte for
    byte.
  - **128K with ROM 0 paged (2026-12-12).** The 128K editor ROM has no run of free bytes for the tail. Its longest
    run of one value is 32 zero bytes at 0x2EEF, and the tail is 55. So the tail cannot sit in image 0, but it does
    not need to.
    - The tail runs in image 1 as above, with its paging writes keeping ROM3, and ends at 0x3C62, where ROM 0 has
      a `RET`. Its last instructions are `LD SP,SP-2 / EI / NEXTREG $8E,0`. NextReg $8E with bit 3 clear changes
      only the ROM, whatever the lock ("Writes always change the ROM / allRAM mapping", Next manual). So the next
      fetch is ROM 0's `RET` at 0x3C62.
    - That `RET` takes the game's PC from the two bytes below its SP, which the build writes in the `.nex`.
    - **Owner decision, accepted 2026-12-13:** the build writes the game's PC into those two bytes below SP.
      **Hardware: passed** on the owner's KS3 (2026-12-13): BATMAN0, STRIDER0, OBLITER0 and DUNDEE0 (in
      the owner's local test folder) load and start. LOCK0 (synthetic, paging lock set, no picture of its own)
      showed its uninitialised screen of coloured blocks and stayed there, as in OverSpec and CSpect, where it
      idles in ROM 0.
    - **This is done only with interrupts on** (`z80tonex.rom0_tail_ok`). An interrupt may come at any
      instruction and would write those same two bytes, so a program running with interrupts on cannot rely on
      them. With interrupts off the build still needs `--tail`. The `EI` comes just before the `NEXTREG`, so the
      first interrupt comes with ROM 0 already paged.
    - The boot model (`nextboot`) now follows NextReg $8E. `tail_rom_check` builds ROM-0 snapshots, unlocked and
      locked, and both boot exactly apart from those two bytes, which must hold the PC. The same snapshot with
      interrupts off must be refused, and a build without the option must fail.
    - Of the 90 snapshots in the landscape survey with ROM 0 paged, 68 built before this and 81 build now. The 13
      new ones all pass `nextboot.check`. The 9 left are all snapshots with interrupts off and SP in the top
      16K. All 245 snapshots of the local 128K survey list now build.
    - Under real NextZXOS in OverSpec (`own_boot.py`), Batman the Movie [a], Strider [a], Obliterator [a] and
      Dundee's European Challenge started to their menus. The synthetic locked test reached ROM 0 too.
  - **Proof:**
    - `tail_rom_check` in the model test: synthetic snapshots with SP at 0xFFF0 build with the tail at 0x3C80 and
      boot exactly (48K, and 128K with ROM 1 and bank 1 at 0xC000); 128K with ROM 0 is still refused; a build
      without the option must fail.
    - Selftest `--affected` against the references: every rebuilt game build byte-identical (Target Renegade's
      v12 engine puts in its own 7-argument altrom_fill, so the new argument is passed only when used).
    - Model: 143 snapshots from the copies survey that could not be built before now build, and
      `nextboot.check` passes on every one (registers, all of RAM, the ROM view, paging, MMU, $8C). The boot check
      now also compares 0xC000 with the snapshot's own paged bank on 128K, not always bank 0.
    - OverSpec, under real NextZXOS (a local scenario script): Secret Diary of Adrian Mole Part 1, Erik the
      Viking and Growing Pains Part 1 each started, then saved and loaded 256 bytes through their own tape-routine
      copies, and each card file was the block saved.
    - On the N-Go (2026-12-12): Adrian Mole Part 1, Erik the Viking, Growing Pains Part 1 and Knight Orc (Part 2,
      which asks for Part 1's position at its start, as on tape) all start and run.
    - Open: The Light Corridor (128K, FR/en dump). Joystick 1 does nothing with KEMPSTON chosen; the same happens
      in a plain conversion with no SD module (OverSpec: no read of port 0x1F or 0x37 in either). Parked
      (2026-12-12), not an SD module fault.

The test (`check`) builds a synthetic 48K snapshot (no game data) and runs the module on a Next model with a
fake esxDOS. Every disk call is checked against that layout:
- slots, alt ROM, automap, paging and its shadow variables, IY, stack, buffers, `HL = IX`;
- whether the system's 0x5B00-0x5CFF is the system's;
- whether an IM 2 interrupt would land safely.

It covers:
- the saves, compared byte for byte with a tape image built in Python;
- the loads described above;
- blocks crossing 0x5B00, 0x6000 and 0xE000 and running up to 0xFFFF;
- a card that refuses writes (SAVE returns NC, as BREAK does on a tape);
- state put back afterwards (slots, 7FFD lock, IY, I, the alternate registers);
- the build booted to the game (nextboot.check with NEXLOAD's printer buffer, automap_check);
- three broken builds, which must fail: 7FFD not relocked, alt ROM left on during the call, the system's area not
  kept.

**Hardware: passed.** The hardware test below passed all 9 steps on the owner's N-Go on 2026-12-10, so the call
layout works on a real Next and not only in the model. (CSpect accepts calls that hardware rejects: R-Type's
loader crashed on hardware three times while working in CSpect.) No real game has been run with it on hardware
yet.

## Printing (stage 2)

- **Text.** Anything printed to the printer channel (LPRINT, LLIST, `PRINT #3`, a program's RST 16 after opening
  stream 3, as Tasword does) is caught at PRINT-OUT (0x09F4) when FLAGS bit 1 says the printer is in use. It goes to
  `<program>.TXT` as UTF-8 text:
  - keywords spelt out with the ROM's own spaces (checked on the model against PO-TOKENS for all 91);
  - 0x60 as `£`, 0x7F as `©`, the block graphics 0x80-0x8F as the Unicode quadrants, UDGs as `?`;
  - ENTER as CR LF; comma, AT and TAB as spaces (a column to the left starts a new line); colour codes dropped.
  Characters wait in the module page and go to the card at each ENTER (or every 255 bytes), so a printout costs
  one file write per line, not per character.
- **A program's own printer driver.** Many programs point channel P at their own driver for a Centronics or RS232
  interface (Tasword Two installs one at 0xFD87 when printing starts; it waits on port 0xBF, which on the Next
  would be for ever). PRINT-A-2 (0x15F2, the ROM's RST 16) is patched: when the current channel is P and its output
  is not 0x09F4, the character goes to the card as above and the driver is never run. The text is what the program
  meant to print, before the driver turns it into printer codes; line feeds (10) are dropped, as CR already ends the
  line. A driver called directly, not through RST 16, is not caught.
- **COPY** (0x0EAC) adds the top 176 screen lines to `<program>.PBM`, a black-and-white "P4" image 256 wide
  that grows like the printer's paper: each COPY adds its lines and the height in the header is rewritten.
- **COPY in colour (a screen dump).** Each COPY also writes the whole screen to a new BMP file. The name is the
  program's name cut to 5 letters plus a number from 001 (`SDTEST` gives `SDTES001.BMP`, `SDTES002.BMP`, ...).
  - The file is opened "new file only", so a BMP already on the card is never overwritten; its number is skipped.
    After 999, no more are written in that run.
  - The image is 256 x 192 at 4 bits a pixel, 24,694 bytes, lossless, and opens in any viewer; convert it to PNG
    on the PC if you want.
  - Ink, paper and BRIGHT come from the attributes. FLASH is shown not swapped.
  - The palette is the Spectrum's 16 colours: 0xD7 for normal, 0xFF for BRIGHT, and black for both blacks.
  - Like the PBM, it reads the screen at 0x4000: a 128K program showing its shadow screen (bank 7) is not dumped
    from there yet.
  - Checked on the model (`bmp_check`): the files are compared with `screen_bmp`, which builds the image
    independently in Python, and a number already on the card is skipped. A negative control drops BRIGHT.
  - `hwtest` writes `SDTEST_expected.bmp`; the first run on hardware should leave `SDTES001.BMP` equal to it.
  - On hardware (2026-12-12): the N-Go wrote the BMP and it showed the test screen.
- A card that refuses the write drops the text or picture; the program carries on.
- **A network printer (Wi-Fi).** If the card has a `PRINTER.CFG` (in the program's folder first, then at the card's
  root), each text line that goes to `<program>.TXT` also goes to that printer as raw TCP. The usual printer port is
  9100, the JetDirect/AppSocket kind. Each COPY goes there too, as a picture (below). The setting is the file's
  first line that is not blank or a comment (`#`, `;` or `/` first), and it must start within the file's first 127
  bytes: `ADDRESS [PORT] [CHARACTERS] [COPY=TYPE]`. ADDRESS is a name or an address, PORT is 9100 if none is given
  (`ADDRESS:PORT` works too), and CHARACTERS and `COPY=` are described below. For example: `192.168.1.40`.
  - **The template.** `sdsave build` leaves a `PRINTER.CFG` beside the `.nex`, unless one is there already (it is
    never overwritten). Its first line is `192.168.1.xxx 9100 PC8 COPY=PCL`, then comment lines saying what each
    part means, the character choices and the COPY choices. An address with `xxx` in it means no printer, so the template as written sends
    nothing; the user replaces `xxx` and copies the file to the card with the `.nex`.
  - It goes through the Next's Wi-Fi chip (the ESP, AT firmware), which NextZXOS must already have joined to the
    network. The UART is set to 115200 for the video timing in use, as jattree/nxc's NET part does it. The commands
    are AT, ATE0, AT+CIPCLOSE, AT+CIPMUX=0, then AT+CIPSTART="TCP","HOST",PORT and AT+CIPSEND for each line.
  - The connection stays open from line to line, so a printout is one job; the printer ends the job when it has
    been idle. If the printer has closed it, the line is sent once more on a new connection.
  - No `PRINTER.CFG`: the chip is never touched. No chip, or no connection: nothing more is tried until the program
    is started again (a wait of up to 2 s for the chip, 6 s for a connection), and `<program>.TXT` is still
    written.
  - Waits are timed by the raster (NextReg 0x1F), as interrupts are off while printing.
  - **Characters.** `NAME.TXT` is UTF-8. What the printer gets is chosen by an optional word after the address and
    port in `PRINTER.CFG` (`192.168.1.40 PC8`, `192.168.1.40 9100 UTF8`, `printer.lan:9101 ascii`):
    - `PC8`, the default: code page 437, which most printers read raw text as (HP's PCL default). `£` is 0x9C, `©`
      (not in PC-8) is `c`, and the block graphics are PC-8's halves, full block and shades.
    - `UTF8`: the file's bytes as they are, for a printer that takes UTF-8.
    - `ASCII`: as PC-8, then any byte above 0x7F is `#`, for a printer with any other character set.
    - Only the first letter counts, in either case. A printer that only takes PostScript prints none of these.
    - The characters are the first word after the port that is not a `COPY=` word, so a line written before COPY
      was sent reads as it did.
  - On hardware (2026-12-12), before the PC-8 change: an HP Color LaserJet MFP M278-M281 printed SDTEST's lines,
    with `£`, `©` and the block graphics as PC-8 read UTF-8 (`┬ú`, `Γû…`). That printout is why PC-8 is the default.
    With PC-8 (6abeaca7) the same printer printed the line as expected: `£`, `c` for `©`, and `▀█▌▐` as PC-8's
    half and full blocks.
  - **COPY on the network printer (2026-12-12).** Each COPY also goes to the printer, after the `.PBM` and the BMP
    are written. The owner's rule is that a printer feature must work on every printer or have a switch, so the
    picture's language and colour are chosen by a `COPY=` word on the setting line, in either case and anywhere
    after the port:
    - `COPY=PCL`, the default (no `COPY=` word): PCL 5c raster in colour. HP's colour printers and most other colour
      lasers take it.
    - `COPY=PCLMONO`: PCL 5 raster in black and white, for a printer without colour. HP's printers and most other
      laser printers (Brother, Kyocera, Lexmark, Ricoh, Xerox, ...) take it. A mono printer given `COPY=PCL` may
      print greys or nothing, which is why this stays.
    - `COPY=PS`: PostScript in colour, for a printer that takes PostScript but not PCL (PostScript level 1 is
      enough).
    - `COPY=PSMONO`: PostScript in black and white.
    - `COPY=ESCP` (2026-12-13, never the default): Epson ESC/P bit image in black, for Epson dot-matrix printers
      (FX / LX / LQ / DFX with a network card or print server on port 9100) and others that emulate ESC/P. Laser
      printers and most current inkjets (Epson's own consumer inkjets take only the host-based ESC/P-R raster) do
      not take it: they would print odd characters, so it is an option only. See **ESC/P** below.
    - `COPY=OFF`: COPY is not sent. Any other word after `COPY=` is taken as off, so a mistyped type never prints
      pages of odd characters. The word must be one of the six whole (`COPY=PCLX`, `COPY=ESC`, `COPY=EPSON` are
      off). Printers that take
      neither PCL nor PostScript (many inkjets, host-based lasers) need `COPY=OFF`; their text still prints.
    - A `PRINTER.CFG` written before colour (`COPY=PCL`, `COPY=PS` or none) now gets colour; for a mono printer
      change the word to `COPY=PCLMONO` or `COPY=PSMONO`.
    - **The size.** One printer dot a pixel at 75 dpi: 256 x 192 dots, 3.4 x 2.6 inches (8.7 x 6.5 cm), half an inch
      in from the top left corner of the printable area. PostScript prints the same size (0.96 point a pixel), its
      top left corner 40 points in and 48 below the top of a Letter page (A4: 98 below). Until 2026-12-12 the
      picture was twice this size and in black and white only.
    - **The colours.** As the BMP on the card: ink, paper and BRIGHT from the attributes, FLASH not swapped, the
      Spectrum's 16 colours at 0xD7 a primary and 0xFF for BRIGHT, black for both blacks; but plain white (colour
      7, not BRIGHT) prints as the page's own white (255, 255, 255), as BRIGHT white does (owner, 2026-12-13: white
      paper prints white). Only the printer gets this: the BMP keeps 0xD7, as the screen looks, and the black and
      white kinds are unchanged. Until 2026-12-13 plain white paper printed as a light grey (215 of 255).
      `print_rgb` is the model's palette; PCL's palette entry 7 and PostScript's `col` carry it.
    - **PCL.** Both kinds start with PJL's universal exit and `ESC E` and end with `ESC E` (the page comes out) and
      the universal exit again; 75 dpi, 256 dots a row, the raster at the cursor, each row packed (TIFF PackBits,
      compression mode 2: a run of 3 or more equal bytes as two bytes, anything else as it is). Colour: Configure
      Image Data (`ESC*v6W`: RGB, indexed by pixel, 4 bits a pixel), the 16 colours as palette entries
      (`ESC*v<r>a<g>b<b>c<n>I`), then the same 128 bytes a line as the BMP's (two pixels to a byte, the colour's
      number: BRIGHT 8, green 4, red 2, blue 1). Black and white: 32 bytes a line, a 1 for ink (black).
    - **PostScript.** Colour: the 192 pixel lines in hex, then the 768 attributes in hex, then a short program that
      paints each 8 x 8 cell's paper and then its pixels in its ink (`imagemask`). Black and white: one `imagemask`
      of the pixels in black.
    - **ESC/P.** `ESC @` (reset), `ESC U 1` (print in one direction, so the columns of each band line up), `ESC 3 24`
      (line spacing 24/216 inch on 9-pin printers, 24/180 on 24-pin ones: in both exactly the height of 8 graphics
      dots, 1/72 and 1/60 inch, so the bands touch with no gap or overlap), then for each of the 24 bands of 8 lines
      `ESC * 0` with 256 columns (8-dot single density, 60 dpi across, the top dot the high bit of each column byte)
      and CR LF; at the end a form feed (the page comes out) and `ESC @`. Ink black, paper not printed, as the ZX
      Printer's COPY; 6,323 bytes for any screen. `ESC * 0` (the same as `ESC K`) is the one bit-image mode every
      Epson-compatible printer since the MX-80 takes, which is why it is used. On a 9-pin printer the picture is 4.3
      x 2.7 inches (10.8 x 6.8 cm), on a 24-pin one 4.3 x 3.2: the dots are not square (60 across, 72 or 60 down), as
      with the 1980s screen dumps that used the same mode. The text job is unchanged: plain text with CR LF, which
      ESC/P printers print as it is (PC8 = code page 437, the ESC/P2 default table).
    - **The bytes sent.** They go through the ESP's AT+CIPSEND, so they are kept down. Packed PCL depends on the
      screen: the hardware test's screen is 10,812 bytes in colour and 4,182 in black and white (the old picture
      was 26,928); a screen of busy detail in every cell, as `copy_net_check`'s top third, comes to about 21K in
      colour (at most 26,410: 192 rows of 129 bytes, the palette and the commands). PostScript is not packed:
      14,750 bytes in colour (14,714 before white paper printed white) and 12,696 in black and white for any
      screen.
    - **Its own job.** A text job still open is ended first (AT+CIPCLOSE), the picture goes on a new connection,
      and the connection is closed after it, which ends the job. So text before and after prints on pages of its
      own, and a PostScript picture is never read as part of a text job.
    - It goes in chunks of up to 1,024 bytes (one AT+CIPSEND each), a few seconds at 115200 baud, with the program
      held meanwhile. A chunk that is not sent (the printer hung up) drops the rest of the picture; the next text
      line makes a new connection as usual.
    - No `PRINTER.CFG`, the template's `xxx`, or `COPY=OFF`: the chip is not touched by COPY.
    - Checked in OverSpec under real NextZXOS (2026-12-12, black and white at twice the size, before colour), with
      `--esp-wifi-local` and a listener on this computer: `SDTEST.nex` sent its text as one job (68 bytes in PC-8),
      then step 11's COPY as a second job, byte-identical to the expected PCL (26,928 bytes). With `COPY=PS` the
      second job was the expected PostScript (12,687 bytes); with `COPY=OFF` there was no second job.
    - Colour and the half size checked in OverSpec under real NextZXOS (2026-12-12), the same way: `SDTEST.nex`
      with no `COPY=` word and with `COPY=PCL` sent the text (68 bytes), then a second job byte-identical to
      `SDTEST_expected_copy.pcl` (10,812 bytes); `COPY=PS` gave `SDTEST_expected_copy.ps` (14,714), `COPY=PCLMONO`
      `SDTEST_expected_copy_mono.pcl` (4,182), `COPY=PSMONO` `SDTEST_expected_copy_mono.ps` (12,696), `COPY=OFF` no
      second job; `SDTEST128.nex` with `COPY=PCL` the same as `SDTEST.nex`. The card's PBM and BMP equal the
      expected ones in every run.
    - White paper printed white checked the same way (2026-12-13): see the
      local copy-test results file; every word's jobs byte-identical to the new expected files, and each COPY job
      as received rendered by Ghostscript / GhostPCL equal, dot for dot, to the screen as it should print.
    - Rendered by real interpreters since 2026-12-13 (the render check below): Ghostscript 10.08.1 for PostScript
      and GhostPCL 10.08.1 for PCL. Before that the PCL was only read back by `pcl_decode`, and the PostScript run
      through a small interpreter written for the check.
    - On hardware (2026-12-13): the owner's N-Go ran the local copy-test files and the HP Color LaserJet
      printed the colour COPY correctly (plain white paper white, every colour and BRIGHT as expected), at the top
      left of an A4 sheet in portrait. The owner was happy with that placement. The folder also holds the expected
      bytes for each word, pictures of the expected pages and a README.
  - Checked on the model with a fake ESP and printer (`net_check`):
    - the text, the order in which `PRINTER.CFG` is looked for, and the port forms;
    - the printer hanging up, no chip, no connection, an empty `PRINTER.CFG`;
    - comment and blank lines before the setting, the template (`xxx`: no printer), a file of comments only, and a
      name with an `x` in it (still a printer);
    - negative controls: lengths sent with a leading 0 (the chip refuses them), the pound as UTF-8, `xxx` taken as
      an address, `#` lines read as the setting.
  - COPY checked on the model (`copy_net_check`): for a known screen in all colours (mixed bytes, runs of every
    length, runs of two), the bytes the printer gets equal `copy_print`, a Python encoder written apart from the
    module, for `COPY=PCL`, the default, `COPY=PS`, `COPY=PCLMONO` and `COPY=PSMONO` (with the words in either
    order and case, and a tab, and the characters word still read). Each PCL picture is also read back by
    `pcl_decode`, a small PCL reader of its own: the colour one must give the 16 colours and every pixel's colour
    from the screen and its attributes, the black and white one the pixels. Also: the chunks; the job closed after;
    text, picture, text as three jobs; `COPY=OFF` and other words (`XYZ`, `PCLX`, `PC`, `MONO`, none) send nothing
    (the text still prints); no `PRINTER.CFG`, the template and no chip leave the chip alone; a printer that hangs
    up mid-picture. The BMP and PBM are still written. Negative controls: `COPY=OFF` not honoured, the picture sent
    in the open text job, chunk lengths with a leading 0, colour PCL without the attributes (all ink black on white
    paper), colour PostScript without the attributes, plain white printed grey (the PCL palette entry, the
    PostScript colour), `COPY=PCLMONO` sent in colour, rows not packed, row lengths with a leading 0. `COPY=ESCP`
    (and `Copy=EscP` after a port and characters word) sends `copy_print`'s ESC/P job, printed back dot for dot as the
    screen's pixels by `escp_decode`; `COPY=ESC`, `COPY=ESCPX` and `COPY=EPSON` send nothing. Its negative controls:
    `COPY=ESCP` sent as PCL, the column bits upside down, line spacing 18 (bands overlap), no form feed.
  - COPY=ESCP printed (`escp_check`, 2026-12-13): `escp_decode`, an ESC/P reader of its own (not the encoder),
    places every dot as a 9-pin and as a 24-pin printer would (`ESC 3` in 216ths or 180ths, a graphics dot 1/72 or
    1/60 inch down, 60 dpi across) and the page must be the screen's pixels exactly, each dot on the grid, 192 dots
    fed and a form feed at the end. No tool is needed. Negative controls on the job: the column bits upside down,
    line spacing 18/216, the form feed dropped. `hwtest` writes the expected job as `SDTEST_expected_copy.prn` and
    the page it prints as `SDTEST_expected_copy_prn.png`.
  - COPY rendered (`render_check`, 2026-12-13): each kind's job for the same screen goes through a real
    interpreter, Ghostscript for PostScript and GhostPCL for PCL, at 150 dpi (two dots a pixel), one page each.
    The picture is looked for within 8 dots of where its language puts it (PostScript: 40 points in, 744 up on A4;
    PCL: half an inch in from the printable area, which GhostPCL's Letter page puts 0.75 inch in and 1 inch down)
    and every dot of it must be the colour the screen should print (`print_screen`: `print_rgb`, or ink black and
    paper white). Negative controls: plain white printed grey in the PCL palette and in the PostScript, and one
    PCL row changed, must each fail. The tools are not needed to run the check: it looks for `NEXCLASH_GS` and
    `NEXCLASH_GPCL`, then `gswin64c` / `gs` and `gpcl6win64` / `gpcl6` on the PATH, then `tools\ghostscript`
    beside the checkout (`bin\gswin64c.exe`, `pcl\ghostpcl-*\gpcl6win64.exe`), and without them it prints
    `render check: SKIPPED` with what is missing and passes. One job by hand:
    `python -m nexclash.sdsave render JOB.pcl SCREEN.png [PAGE.png]` (the screen 256 x 192 as it should print).

  - Checked in OverSpec under real NextZXOS (2026-12-11): OverSpec emulates the ESP, started with
    `--esp-wifi-local`, with a listener on this computer's port 9100. `SDTEST.nex` sent its 78-byte printout over
    one connection, byte-identical to its `SDTEST.TXT`.
- **Which machine.** Printing differs on each Spectrum, and each needs its own catch:
  - 48K (built here): channel P is the 48K ROM's PRINT-OUT and the ZX Printer; this build runs 48K programs on
    the build's copy of that ROM, so the catch above covers them.
  - 128K / +2: channel P points at 0x5B34, a stub that pages in ROM 0, whose LPRINT goes out of the RS232 port
    (AY register 14), not to the ZX Printer.
  - +2A / +3: ROM 0's channel P goes to the Centronics port (0x0FFD with the strobe on 0x1FFD) by default.
  - Next (NextZXOS): its own printing, not looked at yet.
  A 128K program's LPRINT through channel P is caught (see 128K programs below); ROM 0's own printing is not.
- Not caught yet: programs that drive a printer port themselves without channel P (the ZX Printer's 0xFB,
  Centronics or RS232 interfaces), and the ZX Printer buffer copied by COPY-BUFF from a program's own code.

## 128K programs

A 128K snapshot gets the same saving, loading and printing, with these differences:
- **Where the hooks are.** The alt ROM stays on. Image 1 (seen while ROM 1, the 48K BASIC ROM, is paged) is the
  hooked 48K ROM, as in a 48K build. Image 0 (seen while ROM 0 is paged) is Sinclair's 128K editor ROM, unchanged,
  the same way z80tonex fills it for other 128K builds. So the module is only ever entered with ROM 1 paged, which
  is how 128K programs call the tape routines: 157 of the 159 128K snapshots on D: that call SAVE have ROM 1 paged.
- **The program's 7FFD.** On entry the module works out the program's paging from the Next itself: the bank from
  the page in slot 7 (the stubs pass it), the shadow screen from NextReg 0x69 bit 6, ROM 1 because it was entered
  from image 1. The paging lock comes from the snapshot, written into the module page by the build (`cfg_7f`).
  During the disk call 7FFD is 0x10 with the program's screen bit, so the picture stays put; afterwards the
  program's whole 7FFD value goes back.
- **Printing.** A 128K program's channel P points at 0x5B34, ROM 0's RS232 LPRINT. RST 16 lands in image 1's
  PRINT-A-2, where any channel P output other than 0x09F4 goes to the card, so 128K LPRINT and LLIST reach
  `<program>.TXT` without ever reaching the RS232 code. LPRINT typed in the 128K editor, which prints from ROM 0
  directly, is not caught.

The test (`check`) runs a synthetic 128K snapshot three times, with 7FFD 0x18 (bank 0, screen 7), 0x13 (bank 3)
and 0x36 (bank 6, locked). Each run saves a block placed in the paged bank, loads it back into a cleared copy,
prints through channel P 0x5B34, and checks the paging, NextReg 0x69 and the lock after each call. Three broken
modules must fail: the bank lost, the screen bit lost, the lock taken from a 48K build.

Limits:
- A program that locks the paging only after the snapshot was taken is left unlocked after a call.
- A program that calls the tape routines with ROM 0 paged (Mithos is the one found) is not caught.
- The +2A/+3 all-RAM mode cannot be built.
- Some 128K snapshots cannot be built at all, with or without SD saving: their stack is in the paged top 16K, or
  there is no room for the start-up code. Of the 245 128K snapshots on D: that save or load through the ROM, 206
  build and 39 fail this way. (Counted before the start-up tail could go in the alt ROM, above. All 245 now build;
  only ROM-0 snapshots with interrupts off and SP in the top 16K still fail.)
- CSpect: Buggy Boy called SAVE by hand with 7FFD 0x1B returned with bank 3 and the shadow screen as they were.
  CSpect writes no file.

**Checked under real NextZXOS and on hardware.**
- The owner's N-Go ran `SDTEST128.nex` and `SDTEST.nex` on 2026-12-11: all steps passed for both.
- OverSpec, booting NextZXOS from a card image (so NextZXOS's own code writes the files), 2026-12-11:
  - `SDTEST.nex` and `SDTEST128.nex`: 11 of 11, and `SDTEST.TAP`, `.TXT` and `.PBM` equal the expected files.
  - Buggy Boy, Treasure Island Dizzy, Kenny Dalglish Soccer Manager, Advanced Pinball Simulator and A View to a
    Chip, each stopped while running: SA-BYTES saved 256 bytes from 0xC000 and LD-BYTES loaded them back into the
    cleared range. The file held the same bytes, the paging (MMU 6/7, NextReg 0x69) was the same after each call,
    and the game ran on. Buggy Boy and Kenny Dalglish were run again with bank 3 and screen 7 paged (7FFD 0x1B).
  - Tasword Two (48K): `LOAD "LETTER"` read `LETTER.TAP`; LOAD "" showed the one-line picker, stepped both ways
    and loaded the file picked; printing wrote `TASWORD2.TXT`; a save named NOTE wrote `TASWORD2.TAP` and
    `NOTE.TAP`. `LOAD "letter"` loads the header saved as `LETTER` (case is ignored, above); before that change
    the ROM's own name test refused it, as a tape would.
    On the N-Go (2026-12-12) it typed normally: the sluggish keys reported on 2026-12-10 did not come back.

## Hardware test

```
python -m nexclash.sdsave hwtest DIR
```

This writes `SDTEST.nex` (with its `SDTEST.z80`), `SDTEST128.nex` (with its `SDTEST128.z80`),
`SDTEST_expected.tap`, `SDTEST_expected.txt`, `SDTEST_expected.pbm`, `SDTEST_expected.bmp`,
`SDTEST_expected_copy.pcl` / `.ps` (colour), `SDTEST_expected_copy_mono.pcl` / `.ps`, a picture of each PCL page
(`SDTEST_expected_copy.png`, `SDTEST_expected_copy_mono.png`, read back from the PCL by `pcl_decode`), the screen as
COPY should print it (`SDTEST_expected_copy_screen.png`, `SDTEST_expected_copy_mono_screen.png`, 256 x 192) and the
`PRINTER.CFG` template into DIR. With Ghostscript and GhostPCL (the render check above) it also renders each job,
`SDTEST_expected_copy_pcl_gs.png`, `_ps_gs.png`, `_mono_pcl_gs.png`, `_mono_ps_gs.png` (the whole page at 150 dpi),
and each must print as the screen, dot for dot.
With an address in `PRINTER.CFG`, a run prints the text lines of step 10 as one job
and step 11's COPY as a picture of the test screen (as its `COPY=` word says); the model run with a fake printer must
send exactly the text and the `SDTEST_expected_copy` bytes for each of the four kinds.
Since 2026-12-12 step 11 first draws three rows of colour (row 18 a title; row 19 the eight papers, normal then
BRIGHT; row 20 the eight inks on white paper, then on black, BRIGHT in every other group of eight) so that COPY
shows colours and BRIGHT. That changes the screen COPY sees, so `SDTEST_expected.pbm` and `SDTEST_expected.bmp`
changed with it; the steps and `SDTEST.TAP` / `SDTEST.TXT` did not. The earlier hardware passes (2026-12-10 the
steps, 2026-12-12 the BMP and the printed text) stay valid for those steps; only the new PBM, BMP and picture are
still to be seen on hardware.
`SDTEST128.nex` is the same test as a 128K program with bank 3 paged at 0xC000; it must give the same files, so
delete `SDTEST.TAP`, `SDTEST.TXT`, `SDTEST.PBM` and `SDTES001.BMP` between the two runs (a second run writes
`SDTES002.BMP`, equal to the first). Steps 10 (print through stream 3) and 11 (COPY) pass by returning; their files are
compared with the expected ones on the PC. The program is made up in
`asm/sdsave_hwtest.asm`, so it holds no game data. Before writing the files, the command runs the whole test on
the Next model:
- an empty folder, then a second run that adds to the file;
- a run with a fake network printer, once with PCL and once with PostScript;
- a control with a card that refuses writes, which must show step 1 FAIL.

To run it on the Next:
1. Copy `SDTEST.nex` to a folder on the card and start it from the browser.
2. Don't press any keys while it runs: the ROM checks BREAK (SPACE) after each tape call.

It runs nine steps and shows one row for each:

| step | what it does |
| --- | --- |
| 1 | SAVE header 1 |
| 2 | SAVE data 1: 0xD000-0xEFFF, 8K, crossing into slot 7 |
| 3 | SAVE header 2 and data 2: 0x5B00, 256 bytes, the area the module swaps |
| 4 | LOAD header search: gets header 2, the newest |
| 5 | LOAD header search again: gets header 1, the older one |
| 6 | LOAD data 1 back into cleared memory |
| 7 | VERIFY data 2, which matches |
| 8 | VERIFY data 2 with one byte changed, which must fail |
| 9 | IM 2 on: SAVE, clear, LOAD back |

How to read the screen:
- A row shows RUN while its step runs, then PASS or FAIL.
- A row left on RUN is where the program stopped. If that row is a load, the load has fallen through to the real
  tape and is waiting for it.
- At the end the border is green if every step passed, red if any failed.
- `SDTEST.TAP` is left in the folder. On a first run it should equal `SDTEST_expected.tap` byte for byte. A
  second run adds five more blocks and still passes.

The command also checks two things about saving:
- A save the card refuses returns NC to the program, the same result as BREAK on a tape save, so the program
  never reports a lost save as saved.
- A load that finds nothing goes on to the real tape.

## The scan

`scan` lists every way the snapshot reaches tape, microdrive, disk or printer:
- calls to the ROM tape routines (taken over);
- calls into the middle of them;
- copies of the ROM tape code in RAM, and the program's own moved copies of SA-BYTES / LD-BYTES (taken over,
  above);
- the program's own tape saver (an OUT (FE) next to a MIC flip, a bit shift and a `DJNZ $` timing loop, the shape
  of SA-BYTES) or loader (EAR reads). The older saver rule ("a MIC bit change, then OUT (FE)") matched 1,357
  snapshots in the 2026-12-11 survey. 1,299 of those were loaders' border writes and 26 were beeper sounds; none
  of the matches checked was a saver;
- Interface 1 hook codes (RST 8 + code), its variables and channels;
- the ports of Interface 1, +D / DISCiPLE, Beta and the +3 disk and printer;
- a changed channel P.

A find is **sure** when the code around it looks like a real call: the registers are set just before it, or
Interface 1 is present. The other finds are listed as leads, because code bytes can also be data. Neither kind is
proven until a recording or a scripted run reaches it.

## Skipping a manual check (option)

`build ... --skip-manual-check` writes a change that makes the game's manual check always pass, for a player
without the printed material. It is off by default, so the default build is unchanged, and it changes the .nex
only. nexclash/manualskip.py finds each kind of check by its code, never by the game's name, and checks the bytes
on both sides of the change before writing. A snapshot with no known check fails the option rather than building
without it.

Kinds known (2026-12-12, updated 2026-12-13):
- **Level 9 RESTORE question** (Gnome Ranger, all three 128K parts). RESTORE asks for "page P, line L, word W" of
  The Gnettlefield Journal. The option writes one 2-byte A-code GOTO at the start of that routine, to the
  routine's own success tail, so the restore goes on without the question.
  - Checked in OverSpec: in Parts 1 and 2 the plain build asks and the option build goes straight to the restore.
  - The Part 3 snapshot starts by asking for a Part 2 save, so its site is proven by its bytes only.
  - Checked in OverSpec (2026-12-12) on the 128K snapshots of Knight Orc Part 1, Lancelot Parts 1-3, Silicon Dreams
    (Snowball, Return to Eden) and Ingrid's Back Parts 1-3: the plain build asks, the option build does not
    (Lancelot Part 2 starts at its end-of-game prompt, so no saved position was restored there).
- **Jet Set Willy colour-code card** (`jsw_grid`). The game asks for the colours at a grid location twice, then
  starts. The option turns the first code CALL into a JP to the start. For a snapshot taken at the question, the
  key routine also returns "right" at once.
  - Checked in OverSpec on the original release and on "As Manufacturer Intended": the plain build asks, and the
    option build goes to the title, then the game.
  - Many JSW hacks still hold the routine, but their loaders start past it. The option then changes code that never
    runs.
- **Digital Integration SECURITY CODE** (`di_security`: ATF, Bobsleigh). The loader asks for a three-digit code
  from the sheet. The option turns the key loop's CALL into a JP to the routine's own success tail, which starts
  the game exactly as a right answer does.
  - Checked in OverSpec on both games: the plain build stays on "SECURITY CODE", and the option build reaches the
    game's menu.
- **Digital Integration's older SECURITY CODE routine** (`di_softlock`: Night Gunner, also inside the 4 Crash
  Smashes compilation). It asks "SECURITY CODE = nnn =" for a code from the sheet, three tries, then clears the
  machine with the ROM's NEW. The option turns the key loop's CALL into a relative JR to the instruction after that
  NEW jump, the path a right answer takes.
  - Checked in OverSpec on both tapes (48K snapshots made at the prompt, 2026-12-13): the plain build stays on
    "SECURITY CODE", and the option build reaches "PRESS ANY KEY TO START", then the game selection screen.
- **Page / paragraph / word from the manual** (`padlock_ppw`: Carrier Command, also on the Challengers and Air-Sea
  Supremacy compilations). A 128K-bank routine asks for the word at "PAGE n, PARA n, WORD n", two tries, then wipes
  memory. The option turns the key loop's CALL into XOR A / RET, so the routine returns as after a right answer;
  for a snapshot taken while the key routine waits, that routine's wait loop is also turned into NOPs.
  - Checked in OverSpec (128K snapshot made from the tape at the question, 2026-12-13): the plain build keeps
    asking, and the option build reaches the title, then the game.
  - The two Carrier Command .z80 files on the database do not run the question (one is taken after it, the other
    no longer calls it), so the option changes code that never runs there.
- **Lenslok** (`lenslok_input`: ACE). The game calls the Lenslok routine and starts only when it returns the
  right-code result (C = 3), else resets. The option turns that CALL into LD C,3, so the game starts with no Lenslok.
  For a snapshot taken inside the Lenslok, the code entry's key loop also returns "right" at once (the lens size and
  "OK" screens before it still want ENTER and SPACE).
  - Checked in OverSpec (48K snapshots made from the Lenslok tape, 2026-12-13): from the title, the plain build
    goes to the Lenslok and the option build to the game's menu; from the lens size screen, the plain build asks
    "ENTER CODE:" and the option build reaches the menu.
  - The other Lenslok titles on the list use other code (not found by this shape; Tomahawk, TT Racer and Elite
    have the two kinds below). Of the database's ACE .z80
    files, three call something else (cracked) and are left alone, two have no Lenslok, and one holds it but is
    taken after it (its builds look the same with and without the option).
  - The [Lenslok] .tzx (the second tape layout) has the same shape once loaded (2026-12-13): from its "Press space"
    screen the plain build goes to the Lenslok and "ENTER CODE:", the option build to PLAYER OPTIONS.
- **Lenslok, Digital Integration** (`lenslok_di`: Tomahawk). Here the Lenslok writes the game's start address into
  its caller's jump while it runs, so the option turns the CALL into a jump to that address (read from the Lenslok's
  own code) and the game starts with no Lenslok; for a snapshot taken inside it, the code entry returns "right".
  - Checked in OverSpec (48K snapshots made from the Lenslok tape, 2026-12-13): from the title, the plain build goes
    to the Lenslok and the option build to TOMAHAWK OPTIONS and then flight; from the lens size screen, the plain
    build asks "ENTER CODE" and the option build reaches the options.
  - The Tomahawk Lenslok tapes hold this code only once loaded (it is coded on the tape), so the find works on
    snapshots, not the tape files; the .z80 files on the database are cracked and do not have it.
  - The same code is in TT Racer (Digital Integration, 2026-12-13), also only once loaded from the tape. Checked in
    OverSpec (48K snapshots made from the tape): from the title, the plain build goes to the Lenslok and the option
    build to TT RACER GAME SELECTION; from the lens size screen, the plain build asks "ENTER CODE" (WRONG-CODE for
    a wrong one) and the option build reaches the game selection. TT Racer's one .z80 on the database is cracked.
- **Lenslok, Firebird** (`lenslok_fb`: Elite). The loader calls the Lenslok subroutine once; it returns for a right
  code and resets the machine after the last wrong try. The option turns that one CALL into three NOPs, so the game
  starts with no Lenslok; for a snapshot taken inside it, the code entry returns "right" (the lens size screen still
  wants ENTER).
  - Checked in OverSpec (2026-12-13) on a 48K snapshot made from the Elite [Lenslok] tape at the lens size screen:
    the plain build asks "ENTER CODE:" and stays there, the option build reaches "Load New Commander (Y/N)?" and
    "Press Space, Commander". The same snapshot set to the loader's CALL (PC D07C, the routine's return addresses
    taken off the stack) shows the caller's change: plain goes into the Lenslok, the option build to the game.
  - On the database, "Lenslock Protection (19xx)(-).z80" in the Elite folder holds the same code at the lens size
    screen and is checked the same way (plain asks, the option build reaches the game). The other Elite .z80 files
    are cracked or taken after the Lenslok (not this shape).
- **IFF code from the manual** (`iff_code`: F-16 Combat Pilot). "PLEASE ENTER IFF CODE AT PAGE n, PARAGRAPH n,
  WORD n": a typed-word loop, then a compare against a table entry; right goes on, wrong asks again. The option
  turns the loop's first key CALL into a jump past the second, and the code there into the right-answer path, so
  the question goes on with nothing typed.
  - Checked in OverSpec (2026-12-13) on a 128K snapshot made from the [passworded] tape at the question: the plain
    build keeps asking (also after a wrong word), the option build reaches the credits screen and the mission menu
    with no key pressed.
  - The code is in the screen memory once loaded from the tape (coded on tape), so the find works on snapshots.
    The Action Sixteen and System 4 re-release tapes hold the same code and are checked the same way; the other
    F-16 tapes on the database are cracked.
- **Word from the novella** (`novella_word`: Starglider, +3 disk). "Please enter the word at PAGE n PARAGRAPH n
  WORD n", three goes. The option turns the typed-word loop's key CALL (and the ENTER test after it) into a jump to
  the right-answer path, which sets the game's interrupt jump and returns.
  - Checked in OverSpec (2026-12-13) on a snapshot of the +3 disk at the question: the plain build asks again
    after a wrong word, the option build reaches the Starglider menu and title. Both builds show a garbled screen
    for the first seconds (the snapshot's display before the game redraws it).
  - Only the +3 disk asks; the tapes on the database have no question.
- **Part-two access code** (`access_code`: Army Moves). "4-PLAY 2ND" asks "ACCESS CODE ?" (the code shown at the
  end of part one). The option turns the number input into a load of the code itself, so the compare passes.
  - Checked in OverSpec (2026-12-13) on the 128K re-release .z80 ([a]): the plain build asks and goes back to the
    menu after a wrong number, the option build goes straight to the part-two menu (FIRE-2).
  - The 48K Part 1 .z80 files hold the same check; there part two then loads from tape, so it is found by its
    bytes only.

`python -m nexclash.sdsave check` tests each kind on a made-up routine of its shape. It also tests that a broken
routine, another kind's routine and plain filler find nothing.

The same shape is also found in Knight Orc Part 1, Loosed Orc (bank 1 0x3F43; run 2026-12-12). It is not found in
the Knight Orc Part 2 and 3 snapshots, Worm in Paradise or the 48K-128K files of Lancelot and Ingrid's Back, so the
option refuses those. Knight Orc Part 2 refuses a save made in the middle of Part 1: it needs an end-of-part save.

In `auto` and its .nxc the option is the menu toggle "Skip manual check", off by default, on every build whose
snapshot has a check manualskip finds (owner, 2026-12-12):
- **SD builds** (generic path, no sprite build): the skip goes in with the module (next section).
- **Every other build packaged against a .z80** (dedicated engines, generic sprite builds): `nxcout.package` adds
  it after the build is finished (`nxcout.add_manual_skip`). For each build the .nxc carries (the main one and each
  colour set) it writes a twin `..._skipmanual.nex`: the finished file with the same bytes written at the same
  sites. Engines move and patch code, so manualskip.find is run again on the build's own banks first, and every
  site must be there as the snapshot has it (same kind, bank, offset, original bytes, the routine's shape around
  it). The engine's own toggles' builds must hold the sites too. If any does not, no toggle is offered and the
  report says why. The base builds are never touched, so verified builds stay byte-identical with the option off.
- **Checked by the packager** (`nxcout.check_skip_toggle`, after `make`): the .nxc applied with the option off gives
  the base build, with it on gives the base build with the sites written, and the two differ in exactly the sites'
  changed bytes. This runs for the SD path's toggle as well.
- **Engines that make the .nxc themselves** (owner, 2026-12-13): tape packagers (`tape_packager`, tape targets
  with a start state) and the engines' release commands (such as `python -m nexclash.cauldron_2 nxc`) get it the
  same way, from the state the build starts from (the tape target's `--start`, else the snapshot):
  `nxcout.nxc_make` where an engine calls `nxc.make`, `nxcout.run_make` where it runs `nxc.py make`, and
  `nxcout.make` itself when a `tape_packager` calls it. Each writes the twin of the base build in a temporary
  folder, adds it as the logic toggle with its PRF1 `toggle_N` line, and checks the written .nxc: off = the base
  build, on = the twin, only the sites' bytes differ (each colour set too). No site: the call is the engine's own,
  unchanged (the same bytes for the same nonce and key). `sdauto.tape_skip_selfcheck` (in `sdsave check`) tests all
  three on a tape made from the planted snapshot, with controls.
- **Not covered:** tape-set builds with no engine packager (`auto --tape`: no .nxc is made), .nxc files made outside
  this repository (jattree/nxc's tools, R-Type's; Stormlord's `--tool` run as a separate process), sub-makes whose blocks are merged into
  another patch (Batman 1.3's colour set: the main make has the toggle) and diagnostics, builds that already offer
  the most toggles a .nxc holds (4), and released .nxc files in the releases folder, which stay as released (the
  option comes with a new build or a rework).
- No engine game has a site today (2026-12-12, all 13,521 .z80 files of the de-duplicated database scanned). The
  17 Jet Set Willy snapshots with the card question are taken at the question, and the `jsw` engine refuses them
  (it builds from a later state and bypasses the card itself, jsw.START_SITES). Every other snapshot with a site
  (Level 9, Digital Integration) goes through the SD path.
- The `jsw` engine keeps its own bypass always on, with no toggle: owner's decision 2026-12-13. Making it the toggle
  (off = the card asks) would change the verified and released default build. 8 bytes would differ: 0x8791 `C3 4F 87 00` back to `DD CB 21 FE`, and
  the four code cells 0x5950/53/56/59 `08 10 20 10` back to `87 07 07 07`; the Attic fix (0xE9FD) stays. Seen in
  OverSpec 2026-12-13 (scratch builds): without the bypass the build waits at "Enter Code at grid location", with
  it at "Press ENTER to Start". manualskip's jsw_grid does not find the reference snapshot (another shape).

## In auto and the NXC

Design: docs/SDSAVE_AUTO.md. Built 2026-12-12 (nexclash/sdauto.py, called from buildcore's generic path).

- **Which builds.** SD: only `auto`'s generic path, for a program no dedicated engine takes and for which it makes no
  sprite build (text adventures, utilities, ...). Dedicated engines are not touched by auto (an engine adds SD itself:
  "A game with an engine of its own" below). A generic sprite build gets a
  report line only (`SD : ...; not added to the sprite build`): SD with sprites is not built yet.
- **Detection decides.** No option turns SD on. The scan's sure finds that the module takes over (ROM tape calls,
  the program's own tape-routine copies, a changed channel P, COPY), or a manual check manualskip finds, make the
  SD build. Nothing found: `SD : nothing found ...`, and the run is as before.
- **Outputs.**
  - `NAME.nex`: the plain conversion, unchanged.
  - `NAME_sd.nex`: the plain conversion with the SD module, exactly what `sdsave build` makes.
  - `NAME_sd_skipmanual.nex`: the same with the manual check skipped, only when manualskip finds one. sdauto
    checks it differs from `NAME_sd.nex` only in the sites' bytes.
  - `NAME_outputs.json`: default `NAME_sd.nex`, plain `NAME.nex`, and the toggle.
  - `PRINTER.CFG`: the template, unless one is there.
  - Each SD build is booted on the model with NEXLOAD's printer buffer (`boot OK`), then goes through
    `finish_outputs` and the ROM path check as every build does. The check accepts the module's own jumps in alt
    ROM image 1 (SA-BYTES, LD-BYTES, PRINT-OUT, COPY, PRINT-A-2) as known: they are proven by the module test,
    not by a replay of the original.
- **The .nxc.** `nxcout.package` makes `NAME.nxc` from `NAME_sd.nex`:
  - Its main line is called `SD Card Support` (unless `--fix-label` is given), and it is on by default: the format
    starts every menu's main line `[ ON]` (NXC-FORMAT "The menu"), so no key is needed. On: the SD build. Off:
    the player's own game file exactly (`nxc.original_with_pokes`, checked by the packager and by `nxccheck`),
    which the Next loads as the plain conversion, saving to tape.
  - "Skip manual check" is a logic toggle (kind 4), off until the player turns it on. Its PRF1 `toggle_1` line is
    manualskip.WHAT. nxcout checks that the .nxc applied without it gives `NAME_sd.nex` and with it
    `NAME_sd_skipmanual.nex`, byte for byte, and that the two differ only in the sites' bytes.
  - The .TAP name the module writes is the build-time snapshot name made 8.3 (`GNOMERAN.TAP` for the TOSEC
    name), whatever the player calls the file.
- **Checked (2026-12-12).**
  - `sdauto.selfcheck` (in `sdsave check`), no game data: a snapshot that saves gets the SD default and no toggle;
    one with a planted Level 9 question routine also gets the toggle; one that saves nothing gets nothing. A
    negative control (one more byte changed in the skip build) is refused.
  - `python -m nexclash.sdauto nxccheck` on all five Gnome Ranger 128K snapshots on D: (Parts 1-3, Parts 1-2
    [a]): each .nxc offers the toggle, gives both builds exactly, the two differ only at the site, and
    `NAME_sd.nex` equals `sdsave build`.
  - Full `auto` with its own recording: Gnome Ranger Part 1 (6,655 frames) and Tasword Two (6,529 frames), ROM
    path check passed for every build. Neither recording ran through a hooked ROM entry, so the known-hooks list
    has not been exercised by a replay yet. Ant Attack (nothing found): no SD build, no .nxc, as before.
  - Not yet run on hardware from the .nxc (through the NXC loader).
  - 2026-12-12 (branch sd-nxc-all): `nxccheck` on Gnome Ranger Part 1 again: main line `SD Card Support`, off
    gives the player's file, toggle off/on exact. `sdauto any_build_selfcheck` (in `sdsave check`): the skip on
    a non-SD build of a planted snapshot, with a negative control (a build whose site is not the original gets
    no toggle). The same on the real Knight Orc (Loosed Orc) plain conversion, made as a stand-in sprite build
    outside the repo: the .nxc's two variants differ in the 2 site bytes only.

## Disk saving (stage 4, 2026-12-13)

Programs written for a disk system save to the card too. The plan and the survey behind it are in the
owner's local disk plan (no repo files). Decisions taken from the plan's recommendations
(owner, 2026-12-13: drive prefixes in BASIC and Interface 1 syntax are deferred; saves always go to the card):
- **The card file is a tape file.** A disk save is written as `<NAME>.TAP` (a tape header block and the data block)
  and added to `<program>.TAP`, exactly as a ROM `SAVE "NAME" CODE` makes them. Why: LOAD by name, the LOAD ""
  picker and every emulator read it, a file saved by the disk path loads through the tape path and the other way
  round, and nothing new has to be documented for the player. The disk header's fields go into the tape header (type,
  name, length, start; for BASIC the autostart line as parameter 1 and the BASIC length as parameter 2).
- **Sector access** (G+DOS WSAD / RSAD / HRSAD / HWSAD, raw TR-DOS sectors, +3 DD_*) is left out: no program saves that
  way; only disk loaders use it.
- Disk-image-only titles (no `.z80`) are out of scope for this path.

### +D / DISCiPLE (G+DOS)

- **Found by its code.** `gdos_sites`: `RST 8` + HOFLE (0x35) or HGFLE (0x3B), with `LD IX,nn` (the UFIA) within 32
  bytes before and its block hook (HSVBK, or LBYT / HLDBK) within 96 bytes after, and every hook of that routine one the
  module takes. The scan lists it as `+d disk`. Only such a build gets the RST 8 jump; every other build's alt ROM is
  as before.
- **Where it is caught.** Alt ROM image 1, 0x0008 (`LD HL,(CH_ADD)`) becomes `JP g_stub`. The stub is at 0x3910, in
  the 48K ROM's spare 0xFF bytes but clear of 0x38FF/0x3900 and 0x39FF/0x3A00, which an IM 2 vector could read. It
  reads the code after the RST: 0x21 (select drive) and 0x33-0x47 go to the module (`sd_gd`, page 90); any other code
  runs the ROM's instruction and goes on to its error report, as before. A 128K program reaches it only with ROM 1
  paged, as for tape.
- **What each hook does.**

| hook | on the card |
| --- | --- |
| HOFLE 0x35 | the UFIA (IX) made into a tape header and saved as one (`<program>.TAP`, and `<NAME>.TAP` made new) |
| HSVBK 0x37 | DE = start, BC = length: saved as the data block after it |
| CFSM 0x38, REST 0x40, select drive 0x21 | done (each block is on the card already) |
| HGFLE 0x3B | opens `<NAME>.TAP` (the UFIA's name made 8.3): it must start with a header block and a data block |
| LBYT 0x3C | the 9-byte +D file header first (type, length, start, BASIC length, autostart), then the data bytes |
| HLDBK 0x3D | DE = start, BC = length, from the data |
| HERAZ 0x41 | deletes `<NAME>.TAP` (F_UNLINK); none there is not an error, as on a +D |
| PATCH 0x47 | HL = 1 (a +D) |
| any other 0x33-0x47 | A = 6, carry set: the program reports it, nothing is written |

  Success returns A = 0 with Z and NC; a failure carry with A = 6. The programs found test the carry only. BC and HL
  are as the hook leaves them (HL = 1 after PATCH, else the program's); DE, IX and the interrupt state are kept.
- **Not handled.** SBYT (0x36, byte by byte), PCAT (catalogue), PNTP / COPS (printer), sector hooks, HXFER / OFSM
  on their own. No program found saves with them.
- **The PAW +D runtime is not reached in the database's snapshots.** The survey found the PAW +D file routine (0x71F4)
  in 13 adventure titles, but in every snapshot PAW's device switch at 0x71D5 is `JR` to the tape path (`18 00` or
  `18 0A`), or the bytes before the routine are other code. They are tape releases: their SAVE already goes to the card
  through the ROM's SAVE-ETC (stage 1), as The Axe of Kolt did in OverSpec ("Start tape, then press any key").
- **Proof.**
  - Model (`gdos_check`, in `sdsave check`): a program made here with a UFIA saves through HERAZ / HOFLE / HSVBK /
    CFSM a block that crosses into slot 7, with IM 1 and IM 2; `<program>.TAP` and `<NAME>.TAP` must be the tape
    image built in Python; it loads back through HGFLE / 9 x LBYT / HLDBK (the bytes and the 9-byte header); a second
    save replaces `<NAME>.TAP`; a missing name fails with carry; HERAZ of a missing file is no error; PATCH, SBYT
    (carry, A = 6), select drive; another RST 8 code reaches the ROM's 0x000B with HL = CH_ADD and the stack as it
    was. A program without G+DOS calls gets no jump. Negative controls: a build without the RST 8 jump, and a module
    that saves the header from the game's memory, must fail.
  - OverSpec under real NextZXOS (a local scenario script, tag `cyr5`): **Cyrus II** (128K, Alligata), whose
    only save is its +D "game record". Two moves (1 d2-d4 Ng8-f6), Record, Save, name `game1`: `GAME1.TAP` (and
    `CYRUS2.TAP`) on the card, a 19-byte header block (`game1`, CODE, 1,023 bytes at 0x8000) and the data block, both
    checksums good. New game (empty record), then Record, Load, `game1`: the moves and the board came back. Cyrus
    looks for the file first (HGFLE) and deletes it before saving (HERAZ), so both paths ran.

### +3DOS (the PAW +3 runtime)

- **The experiment first (DISK_PLAN.md route 1): NextZXOS does not answer a program's own +3DOS calls.** Aunt Velma
  (PAW +3, 48K snapshot) in OverSpec under real NextZXOS: as built (7FFD locked, 48K), its CALL 0x0106 reaches the 48K
  ROM ("Out of memory"); with the lock bit cleared by hand, ROM 2 is NextZXOS's and answers, but with "Disc Error 1"
  for `A:` and for `C:` alike (the program's own 0x5B00 code sits where NextZXOS keeps its paging routines). So route 2.
- **Route 2: the call site is patched (family pattern, `p3paw_sites`).** The PAW +3 save / load entry is
  `CALL name builder / LD L,(IX+0B) / LD H,(IX+0C) / LD C,(IX+0D) / LD B,(IX+0E) / CALL its +3DOS routine / DI / LD
  BC,7FFD`, the routine calling OPEN (0x0106), WRITE (0x0115) and READ (0x0112) within 0x100 bytes. The build makes its
  first five bytes `CALL p3_tape / JR` to the DI (in the .nex only). `p3_tape` (alt ROM image 1, 0x3A10, only in such
  builds) saves the position as a tape SAVE "NAME" CODE (SA-CONTR without the "Start tape" wait and its pause) and
  loads it with the ROM's own LOAD ... CODE (0x0708): so `<NAME>.TAP` on the card, as a tape version of the game makes
  it, and the name builder (which pages ROM 2) is not run. Scan kind `+3 disk`. 128K: only with ROM 1 paged.
- **Found:** 21 snapshots of the database's +3DOS savers (Zenobi, Delbert the Hamster, The Spud, Essential Myth, ...).
  Not covered here: Echelon, Chuck Yeager's AFT, 3D Construction Kit (own +3DOS code; its DISK menu choice is
  handled by DISK_TO_TAPE below), the +3 disk loaders.
- **Proof.** Model (`p3paw_check`, in `sdsave check`): a program made here with the entry shape saves with T_ADDR 0
  (IM 1 and IM 2) to `<program>.TAP` and `P3SAVE.TAP`, each the tape image built in Python, IX kept; loads back with
  T_ADDR 1; a program without it gets no patch. Negative control: a build without the patch must not save.
  OverSpec under real NextZXOS (a local scenario script): **Aunt Velma Is Coming to Tea** (48K, tag
  vel6/vel7): GET TROUSERS, SAVE `pos1` (header block `POS1     #` CODE and a 546-byte block, checksums good), DROP
  TROUSERS, LOAD `pos1`: the trousers are carried again. **Microfair Madness** (128K, tag mic2): SAVE `pos2`, N to the
  corridor, LOAD `pos2`: back in the control room. (The Final Chorus 128K snapshot stops with "Out of memory" after
  its intro in the plain build too: not this patch.)

### +3DOS in a game's own code

Games that call +3DOS from their own code are patched one by one (`OWN_P3` in nexclash/sdsave.py, matched by the
routine's bytes in any bank). The save and load routines become `LD HL,block / LD DE,length / LD C,1Eh or 1Fh /
CALL t_stub / RET`, answered by `o_save` / `o_load` in the module on the same plain `.TAP` files (the block holds the 8
name characters and the start). The game's own tape-or-disk test is made a jump to the disk routine, so saves go to the
card.

- **Echelon** (128K): its game save is 0x5B00-0x5D5F ("ECHELDATA.BIN", card file ECHELDAT.TAP). Its tape path is its
  own loader, so before this patch a save never reached the card. In OverSpec under NextZXOS (X, 2, 2: the
  LOAD/SAVE/RESTART menu), SAVE A GAME wrote ECHELDAT.TAP (633 bytes, checksums good). LOAD A GAME read an edited copy
  (one value changed from 900 to 777), and a save straight after it wrote that copy back byte for byte.
- **Chuck Yeager's Advanced Flight Trainer**: its +3DOS code writes the program itself to disk (AFTCODE0 / AFTCODE1)
  and then hangs. It is an installer, not a save, so nothing is done.
- **3D Construction Kit** (Editor): its +3DOS calls are a boot loader and a copy utility (load from one disk, save to
  another, then RST 0). It also has its own disk-controller driver (ports 2FFD / 3FFD), which counts as sector access
  (left out, as above). Its world files go through its tape routines; see the next section for its DISK choice.

### A DISK choice made the TAPE one (DISK_TO_TAPE)

- **3D Construction Kit, 128K editor (2026-12-13).** FILE > SAVE / LOAD asks TAPE, DISK or ABORT, then a file number
  0-9; the world is saved as a CODE file `KITDATAn-K` (0x5E00, its length at 0x5E04).
  - **TAPE already reaches the card, with no patch.** The editor's own tape wrapper (and the same one in the 48K
    snapshots and the 3D Compiler) is `LD HL,ret / PUSH HL / INC D / EX AF,AF' / DEC D / DI / OUT (FE) / JP 0562` to
    load and `LD HL,ret / PUSH HL / JP 04C6` to save: straight into the hooked ROM entries. The scan counts the two
    JPs only as leads (no register set-up just before them), which is why the earlier disk survey thought they were
    the editor's own tape code. Card files: `<program>.TAP` and `KITDATAn.TAP` (the header's 8.3 name). The editor's
    loader reads the program's file, newest header first, and its own name test picks the number.
  - **DISK drove the +3 disk controller itself**: on a Next (OverSpec under NextZXOS) it stops with "attempted to
    access the +3 FDC hardware". `DISK_TO_TAPE` in nexclash/sdsave.py matches the TAPE menu routine with the DISK one
    right after it, by their bytes (the same registers in, the same A = 0 / error code out), and makes the DISK
    routine's first `CALL` a `JP` to the TAPE routine (C754 -> C739 save, C6AC -> C691 load in the snapshot): 6 bytes,
    in the .nex only, and only when ROM 1 is paged. Scan kind `disk menu`. No module change; no other build changes.
  - Not matched in the 48K snapshots or the 3D Compiler: they have no such menu pair (the Compiler asks D/T with its
    own key test, and its disk output uses +3DOS from ROM 2). The five 48K snapshots in the database folder carry the
    same file routines, but nothing in them calls the save or load: they do not save.
- **Proof.** Model: `disk2tape_check` in `sdsave check` (the two routines' shapes made here, their calls pointed at
  stubs): the DISK save writes the block, the DISK load puts it back, IM 1 and IM 2; negative control: without the
  patch the DISK save writes nothing. OverSpec under real NextZXOS (local scenario scripts, one for DISK and
  two for TAPE): CREATE > CUBE (FREE 13489 -> 13477), FILE > SAVE > DISK > 5 wrote `KITDATA5.TAP` (373 bytes:
  header `KITDATA5-K` CODE 348 bytes at 0x5E00, both checksums good); FILE > NEW > OK (cube gone, FREE 13489); FILE >
  LOAD > DISK > 5: the cube is back, FREE 13477. The same with TAPE and file 3 (`KITDATA3.TAP`, same data bytes).
- **Left:** the 3D Compiler loads a world through its own loader, which reads only its own program file, so a world
  saved by the editor (`KITDATAn.TAP`) is not seen by it unless copied over the Compiler's `.TAP` name.

`ownp3_check` in `python -m nexclash.sdsave check` covers it, with a negative control.

### TR-DOS

A program that calls the TR-DOS entry (`CALL` / `JP 3D13h` with `LD C,n` just before) and saves with it (function 06
or 0B somewhere) has those calls pointed at `t_stub` in the alt ROM, which joins the +D dispatcher with code 60h + C.
The file name comes from the descriptor at 5CDDh. Handled functions:

- 13h / 14h: copy the 16-byte descriptor in / out. 0Ah: find the file on the card (C = 0 found, FFh not).
- 08h: read the descriptor (type 'C', start, length, sectors; first sector 0, track 1).
- 05h: read sectors of a found file. 06h: write sectors: only from the file's first sector and the whole file, so it
  is saved again whole.
- 0Bh: save CODE. 12h: delete. 00h, 01h, 07h, 18h answer OK.

The card file is the same plain `.TAP` (header and data) as the +D path. The length is rounded up to whole 256-byte
sectors, as TR-DOS writes them: a program that reads a sector back checks every byte of it.

Covered: of the 5 code-saving titles, Sex Tetris v1.2 saves its high-score file "sex hisc" (found, written over, read
back with a checksum). It was saved in OverSpec under NextZXOS (SEX_HISC.TAP, 281 bytes) and loaded back (an edited
name shows in the table). The game reads the file only when it starts, so the load test used a work build that starts at
the game's own start. Batman Demo Music, the Doom demo and Time Cop (demo) are patched but only read their own disk
data, which is not there: nothing to save. Best Demo Music Part 4 has no call that this finds. `trdos_check` in
`python -m nexclash.sdsave check` covers it, with a negative control.

## A game with an engine of its own (2026-12-30, A227)

One call at the end of the engine's `Patch.__init__` (`nexclash/sdengine.py`, `asm/sdengine.asm`):

```
sdengine.install(self, 'GAME.TAP')                                  the game calls the ROM's tape routines
sdengine.install(self, 'GAME.TAP', copies=True)                     ... through its own copies of them (found as for every SD build)
sdengine.install(self, 'GAME.TAP', entries=[...], tape=False)       its tape code is its own: one EngineTape per save and load
```
Then the module does what it does in every SD build (above): the program's file, `<NAME>.TAP` for a named header, loads newest first, and
on to the tape when the card cannot answer. Prompts ("start the tape") stay the game's; no tape sound; a level tape the engine serves itself
never gets here. Nothing shared knows a game or an address.
- **ROM calls** need no entry: the jumps go over the ROM's own tape code in the low half of the engine's alternate ROM image, its own low half
  included (`tailplace.bring_rom128`); the rest of the image stays the engine's. An engine without an alternate ROM gets Sinclair's as one.
- **SPACE still down** (the plain SD builds too, 2027-01-02). A card is quicker than a finger: the key that answers "press any key" is still down
  when the save is done, and the ROM's SA/LD-RET (0x053F) takes a SPACE still down for BREAK: an error report after a good save, in a game a reset or
  only the header saved. A tape's leader was long enough to let go. So the way back (`sp_sa`, `sp_ld` in `asm/sdsave.asm`, behind the module) waits
  until SPACE is up, 2 seconds at most, interrupts off as during a tape; then a return address 0x053F becomes 0x0051 (`EI / RET` in the ROM) and the
  border is set there: no look at SPACE, so a SPACE held longer, or a joystick set to SPACE, loses nothing. A load the card cannot answer goes on to
  the tape with SA/LD-RET as it was. Limit: a game's own copy with its own look at SPACE behind it still sees one held over 2 seconds.
  The G+DOS, TR-DOS and disk routes (`asm/diskcard.asm`) do not come back through SA/LD-RET and had no such fault; the +3 PAW and DISK-menu routes did.
  `sdsave.space_check`, and `sdengine.proof`, which runs a game's own routines with SPACE down (`space=10` frames; `float('inf')`: never let go).
- **Sprites** are off during the card call and as they were after it. **BC** comes back as the tape routines leave it (0x000E, 0xB001):
  Dragonia pages with an OUT (C),A right after a save, which a tape has always sent to another port. The CPU speed stays the caller's.
- **Banks**: the module in page 90, the ROM's low half in page 26 if the engine has none: `page`, `low_page` choose others. A bank the engine
  pages at run time and does not carry in `extra_banks` cannot be seen: the engine says so with these two.
- **Proof, for the engine's unit tests**: `sdengine.proof(nex, z80, patch, save, load)`: the game's own two routines in the finished build, IM 1
  and 2, every card call against the hardware layout; each saved byte changed, loaded, the whole memory as before; a load of nothing. It
  fails when a saved block holds the build's own code: such a game needs the engine to put its bytes back for the save (as Tir Na Nog's tape hook).
  `poke={address: value}` types the key a routine asks for: before the save, and again before the load of nothing, which runs on a fresh machine
  (a load that stops at its question never reaches the tape and looks like a fault). A site without its old bytes is held against the start state's; `sdengine._sites` reads every form engines keep their sites in.
- **The check**: `selftest.py --game` fails an engine whose start state holds a save routine (a ROM call, a copy, a saver's shape) and that neither
  installs this nor has `- SD save: not added: <why>` in its notes. Engines from before: docs/audit_open.json "sd", shrink-only;
  a new version of one (`tools/marks.py version`, CI) is refused until it does either.
- Per game: the call, `proof` in the unit tests, a `- New feature:` line, `asm/sdengine.asm`, `asm/sdsave.asm` and both profiles in the record's `shared_data`.

**Tape code of its own**: `EngineTape(kind, site, start, length, orig, flag, ei, then, name, buf)`, the engine's facts, in its own file.
- **The entry.** At `site`, over the game's own bytes `orig` (checked in the snapshot): `LD IX,start / LD DE,length /
  LD A,flag` (a load: `SCF / EX AF,AF'`), `CALL 04C6` or `CALL 0562`, then RET (or `JP then`, EI first with `ei`).
  Those are the module's entries after the ROM's pushes, so no SA/LD-RET runs: no border from BORDCR, no BREAK
  report inside the game. Carry set: saved / loaded; clear: the card refused. A load the card cannot answer goes on to
  the ROM's tape loader (SPACE gives up), as every SD build's does; a tape format of the game's own is not the ROM's: `tape=False`, and
  the game shows its own error.
- **The block** is what the game's load reads, where it reads it: the save writes exactly those bytes, so the
  headerless load (newest block of that flag and length) finds it. A tape save that sends more (a leader inside its
  data) keeps its own set-up in game memory: put the save entry after it.
- **`name`** (address, 1-10 bytes): for a game that names saves with bytes of its own (a key) and retries its load
  until they match. The save writes a CODE header with those bytes, then the block; the load reads headers newest
  first (each search the next older) until the name matches, then the block after it. Without it such a retry would
  get the same newest block for ever. `buf`: the 17-byte header buffer, inside any entry's `orig` bytes.
- **The paging.** The module's call cell is the trampoline (ROM in slots 0 / 1, alt ROM off, automap on for the call only, then the
  game's NR 0x0A / 0x8C / MMU 0, 1, 7 back). The module's boot copy runs, then the engine's own setup.
- **A disk game** (nothing behind the card to load from): `sdengine.install(..., tape=False)`. A load the card cannot answer
  then comes back with carry clear instead of waiting for a tape. Its saves are entries as above, put where the game has the
  whole record ready; the sectors it reads while it is played come from Next pages (`nexclash/diskset.py` `reader`), in
  the place of its own sector routine, whether that called 0x3D13 or went through 0x3D2F (`scan` names both).
- **Raw sectors, or a disk that does not fit** (`nexclash/diskcard.py`, `asm/diskcard.asm`): the module page with one entry more, 435
  bytes behind the module. The game's sector routines become a stub of 42 bytes; levels are read from the player's disk image on the card,
  saves are written to a second file laid out as a disk is (made at the first save). No alternate ROM entry is needed, so the ROM image
  stays the game's own. `python -m nexclash.diskcard` holds every card call against the same model; not yet on a board.
  Lesson from a run under NextZXOS: a first save cut off while a big file of zeros was being made left a file too short, and a seek behind the end of
  a file gives no error: the next save landed at the start. So a write measures the file (F_FSTAT) and lengthens it itself, only as far as it needs,
  and saves that are not there yet read as zeros. The model answers such a seek with an error; the system does not.
- **Refused, with the reason:** a page of the engine's in slot 1 without an alternate ROM, an alternate ROM that changes the tape code itself, a
  bank both want, pictures made from the printer buffer at start-up, ROM 0 paged at the start, +3 all-RAM paging; for entries: one longer than
  its `orig`, a block over an entry or buffer, entries over each other or over the engine's sites, a load no save answers (another length
  or name), other bytes at a site.
- **Not told apart:** two blocks of one flag and length in one save without headers (a load gets the newer one twice; `proof` fails).
- **Proof.** `python -m nexclash.sdengine` (made-up engines of four kinds, 48K and 128K, seven planted faults) and `engine_check` in `sdsave check`.
  Two real games, 2026-12-30, each on the model and under NextZXOS in an emulator booting from a card: Dragonia (128K, ROM calls, IM 2, its own
  alternate ROM, one block after a paging write) and Mercenary (tape code of its own, four numbered saves): saved at the game's own prompt, moved
  on, loaded: the place saved is back, and the file's blocks equal the memory. A number never saved: "TAPE ERROR". Not yet on a board.
- Slots 2-6 must be the game's standard ones when its tape code runs (the cell restores slot 7 and 0 / 1 only).

## Art programs

`python -m nexclash.mouse build PROGRAM.z80 OUT.nex "..."` (docs/MOUSE.md) makes a mouse build that saves as any SD build does: every save in
`<OUT>.TAP`, and each named one in `<NAME>.TAP`. Put the .nex in a folder of its own: its pictures go beside it.

OCP Art Studio (48K) and Advanced Art Studio (128K) share their file code. `nexclash/artfiles.py` finds it by its shape and adds, in unused bytes of the
build's ROM copy (0x3A10), what the module gives only to the ROM's own LOAD. The module itself is unchanged.

- **Load / Verify / Merge file ...** read `<NAME>.TAP` when it is there (case ignored), else the program's file.
- **Load / Verify / Merge next file** shows the folder's tape files on line 23 (up 7, down 6, ENTER). The program's own file gives its newest picture.
- **A file not on the card:** "Not on card: play tape or SPACE". It listens to a real tape, as before; SPACE goes back.
- **A damaged file:** a bad header falls back to the copy in the program's file; bad picture data gives the program's "Load error".
- **A save the card refuses** says "Save error". The program itself never looked, so a full card would have lost the picture without a word.
- How: the wanted header goes 17 bytes below the one loaded, on the program's stack, and the call seems to come from 0x0771, which holds a RET in
  this build. So BASIC's own LOAD does not work in it; these programs never use it.

Seen in an emulator, both under real NextZXOS and with the .nex loaded directly: two pictures saved, each loaded back by name, picked, verified and
merged. The data loaded equals the data saved (48K compared byte for byte, 128K on the picture). A lone `<NAME>.TAP` loads. A missing file and a
refused save were seen with direct loading only. AMX Art's SAVE PAGE and LOAD PAGE work with the module alone, also direct only.

Not done: Microdrive ("M-Drive") and printing are as they were, and no board has run this. A name keeps 8 letters or digits on the card, so two long
names with the same start share a file; the program's own file keeps both.

## Stages still to come

Stage 1, print to the card and 128K programs (above) are built. Castle Master saved and loaded on hardware (2026-12-10). The
later stages are planned in this order:
1. A real application on hardware for printing: Tasword (48K) runs on the N-Go; Wi-Fi printing reached an HP
   network printer and printed the PC-8 characters correctly (2026-12-12). COPY to that printer (PCL) is built and
   waits for its hardware run.
3. Interface 1 microdrive: the real IF1 ROM, with its hardware routines redirected to `.mdr` images.
4. Disk systems (DISK_PLAN.md order): +D / DISCiPLE file hooks are built (above); the PAW +3 runtime is built
   (above); TR-DOS function calls are built (above). Opus has no machine-code users; its
   BASIC syntax is Interface 1's (deferred).

Verified builds stay byte-identical (docs/REFACTOR.md). They gain SD saving only when they are reworked and
verified again: no dedicated engine reaches sdauto (checked with `selftest.py --affected`, docs/SDSAVE_AUTO.md).
