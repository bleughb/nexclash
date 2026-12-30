# Two ways to run the stages: single and bulk

The stage runner (`tools/runner.py`) runs each game in its own runner folder. The folder's mode decides who answers the two
design stops.

| | single (the default) | bulk |
|---|---|---|
| A1 design | the user's `- Approved: YYYY-MM-DD, <words>` line for this game | the owner's standing answers file; anything it does not cover parks the game |
| B2 pace | below the 0.96 minimum: the run makes the hooks faster itself (pace fix step); still below after two builds: parked | the same |
| B2 interrupts | the build takes the frame interrupts the original takes (emulator meter; below): a lost one is a counted fault | the same |
| B2 look | the user's `- Look: YYYY-MM-DD, pass: <words>` line; `fail: <words>` is a fix, and the new build is asked about again | judged by the agent (checklist a-h); a failing item is a counted fault the run fixes, never a park; a pass is `- Look: agent-judged ...` and "look owed" |
| B3 (hand-in or stamp) | as before | B3 waits (exit 5) for the owner's own `- Look:` line; `fail:` sends the run back to B2 |
| merge of the beta (after B2; it does not wait for B3 or a board) | the exact default build passes on at least two emulators (owner, 2026-12-23: "TESTS ON 2 or 3 emulators is good enough for merge") | the same |

A game's own `Approved:` or `Look:` line always wins, in either mode. A `Look:` answer with no `pass:` or `fail:` is not counted, and is no
pass: ask the user "pass or fail?" (also for praise with a complaint in it), never decide for them.

## Commands

    python tools/runner.py -d FOLDER mode bulk --answers ANSWERS.md     (after init; journaled with the file's sha256)
    python tools/runner.py -d FOLDER mode single                        (back to the default)
    python tools/runner.py batch-report FOLDER1 FOLDER2 ... -o OUTDIR    (or a folder holding runner folders)

`check` exits 4 when a bulk game parks on a question (not a fail, no attempt spent); the question is in FOLDER/QUESTIONS.md.
The owner answers it; then `unpark --reason ... --user-words "..."`, or a dated `Approved:` / `Look:` line in the notes.
A stage that passed wrongly (e.g. on a stale build) runs again after `back --to STAGE --reason "..."` (journaled; never
by editing RUN.json). B2 step 0 (merge origin/main) cannot run offline: skip it, say so in RESUME.md; B3 does it.

**Later parts.** A start state can lack parts the game loads later from tape or disk: a .nex has no tape, so play ends there, and a
recording of the first part does not show it. `python -m nexclash.laterparts STATE --tape TAPE --rzx R` says `nothing loads later`,
`held in memory`, `NOT held: <blocks, bytes>` or `cannot tell: <why>`; A0's check runs it on the inputs given. NOT held with a cure
(the same tape loaded as a 128K machine holds them) fails A0: run the command it prints, `init` with that start. Without a cure the
design serves them from memory (tapeset, diskset, sdsave.EngineTape): `- Later parts: served: <how>`; the precheck looks for those
blocks in the finished build (a disk file that holds the started program too: `served: sectors 630-1637 <how>`, those are looked for). `cannot tell` is a WARN: a tape beside the snapshot mostly settles it. A tape patch whose own banks go
above 7 needs a 128K start for another reason: [kb lesson.tape-banks-need-128k-start].

**Attempts.** Two counted failures at one stage, or one failing line twice, park the game; only the owner's words reset the count
(`unpark`). One exception (owner, 2026-12-23), once a game: a MERGED toolkit fix proves that the checker, not the game, failed a
counted check. `giveback --pr N --proof "<what was run, what it says now>"` gives that one check back; the runner refuses it
unless this checkout holds the merged fix and FOLDER/out the very build that failed, which now passes. Tell the owner each time.

## The standing answers file

Written by the owner, in their words, dated. The runner never writes or changes it; when it changes, run `mode bulk` again.

    - Standing answers: 2026-12-19, <words, read as an A1 answer: "defaults", or "defaults, change 4 to ...">
    - Effects: <bullets, explosions, beams: what to do>
    - See-through: <not read per game since 2026-12-21: solid is the default, see-through a per-game A1 setting, below>
    - Outlines: <yes, ...>                   (no line: the rule below, on for single-colour sprites; `no`: the owner wants none)
    - Colour differs: <a figure whose data names another colour than the original shows: which fixed colour it gets>
    - Colour none: <a figure with no colour in its data: how its fixed colour is chosen, never from the cell>
    - Player colour: <e.g. bright yellow>  (only where the original gives none; no line: judged: white, dark white or black as it was drawn; never parks)
    - Unconvertible: <what the hooks cannot convert>
    - Pace threshold: 0.96                  (the least converted / original pass ratio; 0.96 is the minimum and the default)
    - Controls: <e.g. the game's own keys>   (A0: no key the machine tried did anything; no question, its keys stand)
    - Conversion adds: <e.g. SD save, pause menu, speed option>   (A0: a "not suitable" Decision, no clash or no moving figure, is rewritten as a conversion)

A key with no line has no standing answer: a game that needs it parks (never for see-through, outlines or items: the rules below answer).

## What the game's notes need in bulk mode (A1)

The Patch plan names the "always ask" items of A1 step 3 this game has: `- Design asks: none`, or e.g.
`- Design asks: effects, see-through, other: <text>`. A1 parks when an item has no standing answer, for any `other:` text, for any
`- Question: <text>` line, when the Observations or the plan mention bullets, explosions or beams
that neither `Design asks` nor a standing answer covers (not a negated one: "no bullets"; nor a card id or a `Rejected:` part), and for a `- Default N: not covered` line
(not on the route with no sprites, Defaults 1, 3 and 5 together, with 4, when the answers have `Conversion adds`; one or two park; nor a line written after A1 passed, as B2 asks). A pass writes
`- Approved by standing answers of DATE (sha256 ...): <words>` at the end of the Patch plan (or in place of an `Approved: <...>` line); it is never an
`Approved:` line of the user.

### The design is a table that is replayed

A design is not finished when it reads well. Write it as a table a script can run (every screen, every figure: which picture numbers it
has, who draws it, in front of what, how it ends) and replay it against the game before the first hook:

1. **Every recording, whole**, not one and not its first minutes. Each frame the table must name every figure on the screen; what it cannot name is a line to add.
2. **Every key once in play, every timer run to its end** (time-out, pause, idle), with or without a recording: a recording shows only what that person did.
3. **An identity sheet**: every picture number beside the figure and colour the table gives it, looked at. Numbers alone let a figure pass as another kind.
4. **A figure of several parts** is one row with all its parts, and **every way it ends** (killed, off the edge, room change, game over) has its line.
5. **Early or late is computed**, from the frame the original shows a change to the frame the table does, never judged by eye.
6. **Planted faults**: take a row out, swap two kinds, end a figure a frame early. A replay that still passes checks nothing.
7. **Hook variables never live in the alternate ROM**: a simulator keeps the write, the machine loses it.

Without a recording, in this order: (1) read the game's tables; (2) set the level or room number and let the game run; (3) a machine player
that reads the tables; (4) compare the hidden picture with the screen, pixel by pixel; (5) step 2 above; (6) marker bytes for free memory,
read back at the end. It worked on three games that keep clean tables in memory; a game that draws by code without tables is not proven.
Weak: the names of figures (use the sheet), waiting times, real speed, the order of events on the screen. Where there is a recording it
stays the better judge of the final picture.

## Lost interrupts

A hook that holds interrupts off loses the frame interrupt that comes then, and the game's clock and music run behind, at a pace of 1.00 and past
the verify (IK+: 13 to 31 of 2,900). The emulator meter counts both its runs (FOLDER/pace/emulator.json `irq`, a line of RESULT.txt): the
interrupts accepted and the entries of the game's routine (so one a hook takes at its exit is not lost). Only stretches in which both runs show one
scene are compared (`- Pace state:` bytes and the screen samples that change at all; else it says "not compared"). When the build loses more
(or any where nothing can be compared), more than 2 come while a hook holds interrupts off, or the game's routine runs too often, too seldom or with
other pages mapped, both runs are played once more for the cause (nexclash/irqcause.py), which judges. A game that switches interrupts off itself
loses them by phase (an original delayed by 57 us: 3 % became 24 %), so:
- a fault: lost in a hook's own DI; lost because a hook made the game's own stretch longer than the original's; lost with interrupts on (a DMA
  copy); taken without a run of the game's routine, a run too many, or a run in a hook that met another page than the game's;
- no fault: lost in the game's own stretches, as long as the original's; NOT JUDGED (and said): a stretch the original's run gives no measure for.
Over 2 at fault: FAULT at B2 and in `precheck` from 0.5 % of the frames on, below it a warning; a released build: a warning; more than that not
judged: CANNOT SAY, a warning. Fix: no DI in a hook (an interrupt inside one goes to the game's routine, `hlib_r_isr`, asm/lib/hlib_r.asm), or take
the held-off one at the exit (asm/lib/hlib_late.asm). Only a game that does not count them may answer: `- Interrupts not counted: 0xADDR <what the
handler does there and how you know no clock, music or wait hangs on it>`. Without an emulator nothing is judged; PACE.txt's simulator count of
interrupts found off (48K) is the early warning. A build with interrupts of its own (more than one a frame) cannot be judged: WARN.

## The pace in the divergence check

The check runs twice. The first run gives the verdict; its clock has no ULA contention. The second has it (the 48K's pattern in the original, the
Next's rule in the build: 3.5 MHz only, pages 10 and 11, NextReg 8 bit 6 = 0) and gives only the pace, because a hook held to the real time of a
routine that copies the screen reads slow beside an original without waits. The report has both figures. When the second run lands in another
verdict it says so in a `WITH THE ULA'S WAITS` line: read it, it may be a fault other keys would show; it is not counted. When it measured too
little, the figure without the waits stays and the line says that. `the pace stands for N of M passes`: the rest had a hook call open.

## The build's own bytes (the divergence check)

B2's divergence check compares all game memory and every register at each pass. A build that blanks the figure graphics and lets
the game compose its cells keeps a few bytes different by design. They need a line of their own, one a range; with no line there
is no exception:

    - Build's own bytes: 0xDFB3-0xDFBA: written by 0xE05B-0xE441; read by 0xE05B-0xE441: the cell composer, figure graphics blanked

Not compared, they are watched at every instruction of both: a read or write
by code the line does not name is a counted fault with its address, and so is code run from them or the stack in them. A named
reader whose value then changes anything else fails too. At most 64 bytes a build, a named routine 2,048, never
the screen or system variables. A profile's hook binary at `scratch.area` needs none, watched against the original and game code. The line is in DIVERGENCE.txt, the stage report and what `marks.py release` says
the PR must name. `python -m nexclash.divergence ... --own 0xA-0xB` lists a range's readers and writers: read that code, write the line.

A hook that runs a whole loop of the game itself (a melt, a wipe) leaves the loop's closing jump pointing into the hook's own bytes. The hook
span test excuses a short loop by itself; a longer one needs its range, first byte = the hook, last = the closing jump's end:

    - Replaced loop: 0xA02D-0xA0A5: the hook runs all 8,192 pieces and leaves by the routine's own RET

The test then checks that nothing outside the range branches into it.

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

The ROM under the build. A build without an alternate ROM runs on the machine's own 48K ROM, NextZXOS's, which differs from Sinclair's in 6,423 bytes.
- The survey's plain conversion says when the start goes on through ROM code that is not there (BASIC's PAUSE, back into the statement loop). The plain build then brings Sinclair's ROM by itself;
  the sprite build must too (card patch.whole-altrom-image). The boot check and `rom_paths` refuse a build without it.
- "Only if the game itself returns to BASIC" is said, never a fault. Decide it when the game is new. Where a run shows the need, the record's `"plain_rom": "sinclair"` brings it.
- A build that starts in BASIC is also held against every ROM instruction the original runs on its way into the game: hooks that stand on BASIC's own code break it. Move them, or start the build further on. Any change of a plain build or its ROM: start the FINAL files from cold on an emulator with the Next's ROM, with a key; a first repair passed every check here and showed garbage there.
- A dump that cannot be built goes into docs/unsupported_dumps.json (reason, message, hint); the build and the gate refuse it by its MD5.
- NextZXOS's interrupt routine calls 0x386E, in slot 1. A hook page there with interrupts on, or an own ROM filled from the Next's with other bytes there, crashes on the machine: a FAULT of the look, the divergence check and hookdiff. Bring Sinclair's ROM; a page that stays in slot 1 goes with it (`ram_slot1_after_alt`).
- A write to port 0x7FFD puts the ROM back into slots 0 and 1. Where the game's interrupt handler makes one (music in another bank) and comes while a hook page is in slot 0 or 1, the hook goes on in the ROM: a FAULT of the look, the divergence check and hookdiff. Put a veneer in front of the handler that gives the slot its page back (card lesson.paging-write-hides-hook-code), or keep the hooks out of these slots.
- A 128K game that runs ROM 0 (its BASIC, the menu, a return to BASIC at the end) needs a build that brings the 128K's ROM 0 (`patch.altrom0`): NextZXOS has another program there. `rom_paths` says it, for a plain build too. `tailplace.bring_rom128(patch, page)` gives a build both of the 128K's ROMs, the record's `"plain_rom": "128"` the plain one. `rom_paths` compares such a build with the 128K's own ROM 1, keypad code included; one byte of that code wrong and it is compared with the 48K ROM, as before.

Free memory. The survey looks at the first 15,000 frames of a long recording, then for its start-up tail and every free span it lists in all of the rest
(`nexclash/wholescan.py`, about 10,000 frames a second): a tail that is used gets another place, a span says free or NOT FREE. Before a hook keeps something in the
game's memory: `python -m nexclash.wholescan REC.rzx 0xA-0xB [bankN:0xA-0xB]`. `rom_paths` looks for the tail to the recording's end on a `--quick` run too.
Once every byte of the tail has been written over, the two machines are the same and the scan ends there.

Very long recordings (`nexclash/longrec.py`, 500,000 frames or more). A scan plays them in ten parts side by side. A full `--verify` replays the first 20,000
frames and 24 random sections of 2,000, one in each equal stretch, and looks for the start-up tail over all of it. The places follow from the recording's and the builds' MD5s: nobody picks them,
and a changed build gets others. One faulty section fails the build. The run and the stamp (`replay`) say it was a sample, of how many frames; `--recording` replays every frame.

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

## The bulk look (B2)

`runner.py -d FOLDER static` (about a minute at most) runs every notes, record and source test of the stage's `check` alone. `notes [STAGE]`
(A1, B1, B2) lists every notes problem at once and names the steps it did not run (at A1 also every `- Routine` line against the code and a
site name that starts another: `python -m nexclash.sites unclash GAME` renames them). `spans` runs B1's hook span step alone on FOLDER/out.
`python tools/speedtest.py --steps KEYS LAST ADDR NEX ...` (the step meter) names the passes where a build loses frames. A `static` line is
FAIL (only another build cures it), STOP (`check` refuses it: a fix), TO WRITE (lines only the pictures give) or WARN;
the first three end `static` and `precheck` with exit 1. `md5s [--write]` holds the record's .nex MD5s to the full build
command (seconds to minutes); precheck does that first at B2. `early [--nex FILES]` starts the finished .nex files from their
title in JNext, plain beside sprites: play reached, not blank or frozen, sprites on (a step of B1 and, before the whole
recording, of B3). B2's `check` asks for the `- Look moment K:` and `- Pace loop:` lines before its verify.

Before B2's counted `check`, run `python tools/runner.py -d FOLDER precheck` (free: no attempt, mark, flag or notes line;
`--verify` first runs the 2000- and 20000-frame quick verifies, `--nex FILES` checks other files; `check` reuses a quick verify's pass, its own or `precheck --verify`'s, on the same build, inputs, package versions and `NEXCLASH_*` settings, notes edits aside: `REUSED`, `--rerun` runs it): one line per step for FOLDER/out's build: the
dry runs, the start-up (sprite patterns read past their page, a see-through hole in the screen's 32 colours), a short JNext reach probe of every .nex (passes of `Pace pass` after the notes' start keys; JNext unset: said, a fail
for 128K), the pace, the divergence check (48K; `check` takes its result) and the look's checklist, and with `--verify` the planted faults counted. Bulk `check` exits 6, NOT COUNTED, when no precheck passed on the record's .nex
MD5s with the same version of the checks, `Pace start` / `Pace keys` / `Pace pass` and the same look settings in the notes (`See-through`, `Figure colours`, `Figure outline`, `Figure mask`, `Player colour`, `Attribute squares`, a default not covered), when a 128K game's JNext is unset, when the look's moments reached no
figure (start keys needed), or on an exception in the toolkit or the engine with no FAIL verdict before it.

B2 runs these steps in order. A dry run (`python tools/runner.py -d FOLDER dryrun`, free) first: after the notes' `- Pace start:`
keys (`SPACE then ENTER`, `K:FIRE then 0` for Kempston fire, or `5-9:ENTER; 40-47:ENTER`) the `- Pace pass:` address (0xA432
or A432) must run often on the original, and later on the build. A missing line or a failed dry run is a FAIL with its reason
(fix the notes; no attempt, no park); a key the emulator meter cannot press is refused there too (one key table, `SYM` / `CAPS` included); `--start`, `--keys`, `--pass` try other values. `- Pace keys: K:LEFT, K:FIRE` are the held keys of every step, the emulator meter's too: it holds all of them until the first pass, then one at a time. `P/6:90` among them taps P (6 frames down in every 90, from the frame the held keys begin).
A game that loads from tape, whose `.z80` sits in the ROM's loader and never plays: `- Pace original: plain: <why, five words or
more, with the address it waits at>` makes FOLDER/out's plain build (NAME.nex: only the blocks' delivery added) the original of the
dry run, the reach probe, the emulator meter, the look and the speed test. Honoured only when the tool sees the `.z80` miss the
`Pace pass` and end in the loader (0x0556-0x05FF, or a loader of the game's own that looks for the tape's edges); else a FAIL. No sprite build is ever a look's "before".
The same line serves a disk game whose `.z80` has no disk (its build brings the disk from memory): name the TR-DOS entry it calls (0x3D00-0x3DFF, e.g.
0x3D13 or 0x3D2F). Honoured only when the tool sees the `.z80` call that entry before any `Pace pass`. The report lists the plain build's own changes in the game's memory (the disk routines): these are not judged against the original there, only by the engine's `verify`.
**Play that no key reaches in reasonable time** (thousands of frames of menus or pointer moves with random targets), on any kind of game:
`- Play state: frame N: start 0xADDR: <why keys do not reach play, five words or more>`. The state is the first `Pace pass` from frame N of the run's recording on; it is put into the plain and the sprite
build the same way (`nexclash/playstate.py`; files in FOLDER/state, never released), and reach, pace, interrupts, early look and look start there without start keys, the plain build with that state as the original.
The tool proves registers and the whole RAM equal in each build, names the places where the state's bytes stay (the recording's release differs there: not judged in play) and refuses a state in which a hook of the sprite build would be missing. The start-up is judged apart: from its own start, with
the `Pace start:` keys, each finished build must run 0xADDR (its first question or menu) as often as the original, in the simulator and in JNext. Choose a frame with many figures on show. The look holds the `Pace keys:` one after another, 24 passes each; where a scrolling view then stands a step apart on the two sides (NOT COMPARABLE), name keys that leave the view alone. The way from the menu to play is judged by nothing here: play it once
on an emulator and write it into the notes. Not with `Pace constant`.
**A game designed before `design.json` existed** cannot pass A1's design check, and A1 is not faked for it: a maintainer starts its run at B1 (`init SLUG --path maintainer --start B1 --adopt`, then `mode bulk --answers FILE`). RUN.json then shows no A1 pass, and none may
be claimed: the notes' Patch plan with its evidence and `Approved` line is the design's record. B2's look is then agent-judged as in any bulk run and the owner's look stays owed (single mode asks a person). A game that starts at A0 has no such way round: there the design file is asked for.
With a person's recording and a `Pace pass`, a missing `Pace start` / `Pace keys` comes from it (`nexclash/recorded.py`; the output says so; a press seen only by a read of several half-rows gives no start keys). The notes' lines win. The emulator meter then also plays the recording's keys at the same passes (busiest stretch included, while the original follows the recording) and the lower of the two figures counts; the look takes its moments along that route, else with the held keys, and says which. After the verify runs, FOLDER/out gets
their build (this checkout's, checked against the record's MD5s; a build made with `--nex` gives `*_sprites.nex`): the pace and
the look never use an older build. The plain build (or the original snapshot) and the sprite build run with the same keys
(the pace start and held keys, not the recording) in the toolkit's simulator (its pace window starts at the original's first hooked pass, at most 9,000 frames in); four moments are compared, the sprite build's taken when it has run the pass
address as often as the original had (game progress, not the frame: a slower build is not on another screen), then the
frame nearest the original's screen within frames/20 (attributes only; the sprites are judged as they are, through the build's clip window, NR 0x19). The pace ratio is the worse of the simulator's
and the emulator meter's, which runs whenever it is set up (128K snapshots and a build whose DMA the simulator does not run, docs/DDMA.md, have only it; `python -m nexclash.pace`,
headless JNext: `$NEXCLASH_JNEXT` or jnext on PATH, `$NEXCLASH_JNEXT_CARD`; docs/CHECKS.md) on the sprite build against the
original, keyed to the `Pace pass` probe (none: its detector), over the whole run (FOLDER/pace/emulator.json). A quiet or busy third
of it below 0.96 beside a good whole run may only mean that the two runs drifted into different games: B2 stops, not counted, until the
notes explain it, `- Pace third: quiet 0.8707: drift: <update or frame, what differs there>`, or `slow: <where>`: then it counts as the pace. Two runs
in different games (over the run or a third of it, over a frame an update more than the hooks take while the simulator gives 0.96 or more, or a beeper only one run plays) are no measurement, whatever the figure:
B2 stops, no attempt, no park and no pass, until a maintainer decides for that build (`- Pace drift decided:`); no words excuse a whole run that did not drift.
A game with random numbers, or a pass that also runs before the figure's first step: `- Pace state: 0x8496, 0x8497` names bytes that follow play (the player's or a
chaser's place). The meter then counts from their first change, compares only while they are equal in both runs and adds other keys' runs; too little of that is not measured.
With `- Pace constant: 0xAFFB: LD A,R: <what it feeds>` (random numbers from R or a clock) real files count only where `Pace state` holds one game, else copies with that read constant: `nexclash/pace.py`.
Passes of a title or menu before the last start key are never counted. The simulator's figure alone under 1.15 is no pass in bulk mode: the emulator must
measure. PACE.txt gives the figure with the read waits of 28 MHz (core 3.02, the emulator; it counts) and without (core 3.03). Another loop with its own HALT that the recording ran and that draws through a hook (a talking scene) is named and needs `- Pace loop: 0xHALT: 0.9871 <how>` or
`- Pace loop: 0xHALT: not measured: <why its pace cannot suffer>` (precheck asks for them too). `python -m nexclash.looppace GAME ORIGINAL.z80 RECORDING.rzx` works them all out from the recording and prints the lines, for an engine with `hook_times(checker)` (its --help; precheck calls it once; an engine it cannot hear is "not measured, because ...": measure that loop on an emulator; one that builds from a disk: `--disk FILE`). Give the passes with figures on show: an average hid a room fade at 0.89 (Oddi). A pad or pace window sized on the replay's clock is too short where the original draws with memory waits
(all 128K games, contended pages): 1,106 lines on the replay, 1,333 to 1,347 on the machine (Laser Squad): size it with
`python -m nexclash.pacerun ORIGINAL.z80 --time 0xROUTINE --start KEYS` (T with and without waits, 48K and 128K). The look and pace use the same start (`Pace start`, else the run's `--start-key`); the four
moments come after the start schedule ends (`20-700:1` holds 1 to frame 700: no moment falls on the menu).
Helpers that share one emulator set `$NEXCLASH_JNEXT_LOCK` to one lock file (for example `/srv/bulk/JNEXT.lock`): every JNext
launch takes it just before the emulator starts and gives it back when the emulator exits, so a verify that never starts the
emulator never waits. The lock is broken once its caller and that caller's emulator are both gone;
`$NEXCLASH_JNEXT_LOCK_WAIT` caps the wait in minutes. Never hold the lock by hand around a whole `runner check`.

Pace fix (before the look): the owner, 2026-12-22: "Change that pace, 0.96 should be the minimum, flat." Compared
unrounded (0.9599 fails; the one constant is `nexclash/common.py` PACE_MIN). A pace below it FAILs with the FOLDER/pace/PACE.txt correction plan (the hooks at
28 MHz, routine-level pace windows padded to the original's time, caches; the overall frame timing kept); not counted, no
question. The verify rebuilds and the pace is measured again. After two builds still short the game is parked: no slower build
goes on (an `unpark` with another way to make it faster gives it two more). Above 1.02 stays a `Runs fast` flag only.

The look's checklist (`bulkmode.LOOK_ITEMS`), measured at every moment; a failing item is a counted fault (the stage's attempts):
a it reached play; b the same room or area (figure cells left out); c every figure a sprite, solid inside its mask (no
transparent pixel enclosed by one figure's own sprites, `bulkmode.mask_holes`, counted only where the original draws its figure there, `bulkmode.original_figure_holes`: a gap between two touching figures is none, nor one the original's own mask blanks; an outline where the figure would merge into its surroundings, `bulkmode.missing_surround`:
a figure whose ink is the paper's own colour, or whose ink meets its own colour over more than a tenth of its edge (the
paper, or scenery ink or a sprite where the original shows another colour: the original's mask kept them apart), needs a
1-pixel outline in one fixed colour (what the build's clip window, NR 0x19, cuts off is not counted), in place of the game's own mask surround or from the shape (every outline: the rule below, `bulkmode.outline_problems`);
against a contrasting colour one is allowed, not required (on by default for single-colour sprites), and touching the same colour where the original does too is the original's
look; a game set `- See-through: yes: <evidence>` in its Patch plan instead has the pixels
through its figures show what the original shows), no outline where the answers say `Outlines: no`; d the front figure hides the back
one in the original's order (where two sprites overlap, the original's pixel says which is in front; only overlaps where
the original also shows a figure vote, never scenery, and an XOR-drawn original does not vote, `bulkmode.depth_votes`); e no sprite where the
original shows no ink (with `- See-through: yes` the pieces of one outline sprite are one figure; a figure over its own game's ink on the build's screen is no left-over: the moments are out of step
after a game-flow shift, so it is judged against the build's own screen and listed as a `LOOK NOTE`; a stale sprite has no
ink of its game under it and still fails), nor a sprite left on the first screen after play ends, when the run gets there (`bulkmode.left_on_menu`; else said as not judged); f sprite colours stand out from the paper behind them, one fixed colour per figure type, chosen from the colours the original shows
at some moment of its run (dark white is always allowed; any other colour fails; a colour it has not shown by the last moment: its run goes on to the build's limit, twice the frames, then the recording's play is searched (`recorded_colours`);
counted on the sprites and the aligned scenery only, leaving out cells whose attribute blinks in the original within 12 frames,
`bulkmode.compared_pixels`); g the HUD
and scenery unchanged (cells away from the figures; other scenery at a moment with no sprite is looked for in all of the original's run: there, the build is
only out of step, a `LOOK NOTE`; nowhere, not judged, with the shares), and no cell in a screen colour the build never wrote and the Next shows wrongly (`nexclash/setupcheck.py`). h no gap of a figure filled in (`bulkmode.filled_holes`): solid is the figure's
body (`nexclash/figmask.body_masks`: the game's mask, else its shape), so the space between legs, under an arm or inside a ring
shows the scenery (two figures that touch are judged each by itself; another figure standing in a gap, told by its sprites, fills nothing); a sprite covering it past a 1-pixel surround fails; a closed plain region (a shirt or a ring) is asked, not failed; and
a `- Figure mask:` line in the notes settles one either way (matched by its size and place in the figure, and said in a `LOOK NOTE`). A gap the
original's own mask blanks (its scenery ink is hidden there) may stay open or be filled in one fixed colour: neither c nor h
fails; a fill in the colours of the cells behind fails h. The figure is the original's ink against the build's own screen, or
where the build keeps its figures there, against another moment of the room or plain paper; none told in the sprite's place and pose at any moment: h is not judged. A route that converts no figure by design (the notes name Defaults 1, 3 and 5
`not covered`) has c-e not applicable, and a sprite shown then fails c (a Layer 2 line overlay is no sprite). Item a also fails when: the sprite build
never reaches a moment's game progress (twice the frames); neither the simulator nor
the emulator gave a pace; every moment shows the same still screen with no sprite (the look never reached play: a start schedule
is needed; no sprite or room fault is reported then); no sprite was ever shown (when the before side never ran the `Pace pass`, the reason names the start keys:
a notes fix). When the rooms or the scenery differ, the original runs again at other interrupt phases (timing-random games) first. Where item e would fail, it also runs with its R register turned: a control run whose figures stand where the build's do judges the moment; in a game whose figures go by its timing, a moment with the two pictures in different states is "not comparable" for e (never a pass), and a sprite that stands through two moments still fails.
Between the moments the look reads its two runs frame by frame, second screen and Layer 2 as shown. Item b also fails on a room change shown
wrong for two frames or more (one room's dots in the other's colours, a figure of the old room left in the new: `nexclash/roomshown.py`,
look/room_change.png; `- Room change: kept: <reason>`). The precheck's row `sprites left on or off` (nexclash/standcheck.py, docs/CHECKS.md) plays the
recording round every kind of clear, box, death and level change in both builds at every frame; a warning for now: look at look/stand. Item d is not judged while the original hides part of a figure behind scenery and our
sprite shows it (`nexclash/hiddendots.py`, look/front_scenery.png): cut it, or `- Front scenery: <figure, place: why it is right>`. Neither sees
a room the two runs do not both reach, or a screen that scrolls; a `LOOK NOTE` says so.
Each moment is aligned by game progress (the `Pace pass` count, then the nearest screen within a 20th of the frames; without
passes, the nearest screen either side of the frame) and a `LOOK ALIGN` line says how. A moment whose build picture still shows
another room is "not comparable" (only the build's own checks there); with no comparable moment the look is not comparable: not a
pass and not a counted fault (fix the `Pace pass` or the start keys).
Random numbers that go by the timing part the two sides after some seconds: `- Look frames: N: <why, with the address of the seed>`
takes the moments within the first N frames of play (200 or more), only when the usual ones show the figures in different places.
The emulator meter runs again for another build, start keys, held keys or `Pace pass`; a run without the emulator is not kept. When the checklist passes, the
agent looks at each moment's pictures and writes `- Look moment K: <what it sees>` (K = 1..4; "fault: ..." is a fault; the
lines of an earlier build do not count). A pass adds `- Look: agent-judged DATE, checklist a-h passed ...; defer-to-owner`
(below an owner's look, as a machine recording is below a human one; the owner may overturn it) and `- Look owed: DATE, ...`.

B3 (not the default next step: a beta release follows B2; B3 is the optional upgrade to the full-recording proof) waits for
the owner: `next` and `check` at B3 exit 5 ("waiting for the owner's look: <pictures>"; no park, no fail, no
attempt: move on to another game) until the notes hold the owner's `- Look: YYYY-MM-DD, pass: <their words>`; `fail: <their
words>` sends the run back to B2 with them as the reason. A pace below 1.00 (a pass at 0.96 included) also writes `- Speed revisit: DATE, pace ...`
to the notes and `speed_revisit` to RUN.json (listed by `status`): the hooks are to be made faster; 1.00 clears it, but the simulator's figure never clears the emulator's for the same build. A ratio
above 1.02 (faster than the original) breaks the overall timing rule but is not a fail: `- Runs fast: DATE, ratio ...` and
`runs_fast` are written the same way. The pictures (FOLDER/look/bulk_m*_before.png, _after.png, _flip.gif) wait for the owner's
batch look; `batch-report` writes `batch_report.md` (stage, result, reason, pace, cost from the journal and docs/kb/cost) and
`batch_gallery.html` (every pair).

In bulk mode every NEEDS HUMAN stop (exit 2, e.g. A0 asking for keys) is also written to FOLDER/QUESTIONS.md; the exit code is
unchanged.

## Figure colours, outlines and items (owner, 2026-12-22)

The owner's words, after testing on hardware: "preliminary monty plays well. rebelstar plays well (all versions), Sir Fred ,
main character changes colours, fix the rule that allowed this please AND the border is too thick."; "hudson hawk works,
BUT, i dislike the sprites changing colours. sprite should stay 1 colour only, for the main player, this should be the dark
white colour. for other items, a single colour only (unless the game provides varying colours)"; "Mikie - The outlines you
have chosen are overly thick and go counter to previous ''up down left right'' pixels only, no diagonals. Outlines should
always stay a single colour, lets try dark white here."; "and NO to outline rule....(outlines are tricky and aesthetic,
generally YES, when sprites are single colour)"; about Pogo: "the original game has a clever transparency effect which
should be maintained, for pogo, only an outline is really needed to improve play."; "Terramex Sprites has the same issue of
character changing colours. Also for this one, (and every other game) - all the other items shouldn't have attribute squares
....The colour can be contained within their outlines."

It replaces Default 4's colour as "the colour the original shows" (2026-12-19), which builds read from the screen cell
under each figure at run time, so figures flickered colour as they moved:

- Colour: one fixed colour per figure, chosen once, never sampled from the screen at run time. A main player with a
  colour of its own in the original, black included, keeps it (owner, 2026-12-26: "not every game should have a white character"):
  `- Player colour: game ink N, bright B: <evidence>`, or `game by level: <evidence>`. White, dark white or black, judged by what reads best, only where it takes
  each cell's colour: `dark white: <evidence>`. The person making it may pick another (`chosen ink N, bright B: <who>, YYYY-MM-DD, "<their words>"`). A1 shows them the choice as a picture. `python
  tools/runner.py -d FOLDER player` draws frames with their pixel scale, from the run's recording or, with none (or `--keys`), from
  the snapshot played with the start keys and moves; pick one where the figure the keys move stands clear of others and of
  detail, run it again with `FRAME X,Y` (a point on its middle) and copy the `- Player figure: frame N,
  X0,Y0-X1,Y1: <evidence>` line it prints (a player who stays put over a scrolling view too: a frame with a plain part behind
  him). `check` then makes `design/player_colours.png` in the run folder (never committed), the outline as the notes give it:
  look at it, the whole player and nothing else is in the new colour, or take another frame. `not told: <why>` only where the frames do not
  show who the player is, or there is no recording and the start keys are not known; the colour is then asked in words. In bulk the notes' own colour, else the answers' `Player colour:` key, else dark white, never a question. Two players: each its own fixed colour, player 1 the
  chosen one (the toolkit's default, not the owner's words). Each other figure type gets one colour. A figure follows varying colours only
  where the game itself writes that figure's own colours: `- Figure colours: game: <figure>, <figure>: <evidence>`: it covers those figures only (`by type: <evidence>` where
  two types share one shape in their own fixed colours). A colour the original never shows fails item f unless the owner
  kept it: `- Colours kept: #RRGGBB, ...: owner YYYY-MM-DD, "<their words>"`, words that exist, copied, never written for
  them; only those colours, and the checklist says so.
- Items (pickups, objects, enemies, anything drawn over the scenery) carry their colour inside their own shape and outline,
  as sprites with a fixed colour, never as attribute squares. One the hooks cannot convert: `- Attribute squares: kept:
  <reason and evidence>`.
- Outlines: on by default when the sprites are single colour, and wherever a figure merges into objects or other sprites;
  1 pixel, only the up / down / left / right neighbours of the figure (no diagonals), one fixed colour: the play area's main background colour in its exact shade (black on black, dark white on
  dark white: a clean gap, never a brighter ring); what the game's own picture already has round it IS its outline and stays as drawn: a dark line stays dark (never trimmed for ours), a ring of lit dots outside it takes the floor's colour, never the body's; no second ring; ours only where a lit body dot would touch the scenery; rooms of one colour each: that room's, from the game's room data; a mainly
  black figure the dark scenery swallows keeps a visible one, dark white; light figures on a bright field (white and yellow on bright green) take black. Where the original
  has its own see-through effect both looks are built: the standing design the default, the effect (outline only) an NXC option.

Enforced: A1 and B1 fail a `- Default 4:` line that reads the colour from the screen (`bulkmode.default4_problem`); the bulk
look fails item c on an outline pixel that touches its figure only diagonally, a second ring or a second outline colour, in one figure
or over the run, on a single-colour figure with no outline at any moment and no `- Figure outline: none: <evidence>`, and on a declared outline no figure shows (`outline_problems`; the outline is the ring reached from outside the figure, `nexclash/figsplit.py`, so the
graphic's own lines in that colour are none, nor is an edge line the original's picture shows itself (its mask's surround is no line; on plain ground its corner dots are not judged where the notes say `none`); two pixels deep with the original's lines unknown is not judged), item f on one figure in two body colours over the whole run (`figure_colour_faults`), and item g on a cell under a sprite whose attribute differs from its figure-free value at another moment of the same room, or a
square left behind (`attribute_squares`; only where the scenery round the figure stands the same at both moments: a room that scrolled is no evidence; left behind: only where the build's own colour changed since a figure came, `left_cells`: the original's trail is not the build's. Where a figure stands from the room's first frame on, who coloured the original's cell tells: its room drawer, then the build's other colour is a square left; the figure's own code, then a build with the room's colour is clean and any other is not judged). A hook's write that a ROM swallows (`pacerun.watch_rom`: hook variables beside alternate-ROM code never change on the machine) fails the look, the divergence check and hookdiff. The player's colour is no part of item f: the look cannot tell which figure is the
player, so the checklist line and bulk_look.json `player_colour` say how many figures shown have the chosen colour, `not confirmed`; the rule `player-colour` is met only by the owner's look at that build; items the notes keep on the ULA leave item g not judged. Not judged, with how many and where the first is: a figure whose outline (c) or gaps (h) were read at no moment in any pose, a black figure beside outlined ones (c), or whose colours were not read in most of its frames, or that only crossed cells of its own colour (f); d with no overlap in the four moments; a figure that is always on cells of another colour than those round it, as in the original (g).
The word list behind the `- Default 4:` test is an early warning only; item f judges what the build shows: `nexclash/figlog.py`
follows each figure through every frame of the look's run, whatever sprite or pattern slot it uses. A fault: one shape in two
colours in one figure or at different times, or a figure whose colour goes with its pose or place and back. A `LOOK NOTE`,
yours to judge from the pictures: two figures of one shape on screen together, each in its own colour; a figure that changes
once, or while it stands still, or part of one that is painted. `game:` covers as many changing figures as it names;
`by type:` still holds each figure on screen to one colour. What an item could not judge stands in the checklist (`f pass, but
not judged: ...`) and in FOLDER/look/bulk_look.json `not_judged` ({letter: why}); an item with a fault is never listed there (`unsure` keeps its open parts).
Item c holds two build rules: an outline fault marks only `outline-1px-4way`, a hole or lost surround only `sprites-solid-depth`.
Neither the notes' words nor an engine's `COLOURS` / `colour_identity` (what a paint file's keys mean) stand in for it.

## Check marks and the beta release

**Alpha**, below beta (owner, 2026-12-31): "It starts, it plays, and the main figures have their own colours. Nobody has checked it
properly." Made for a person with little to spend: `runner.py init --grade alpha`, three short stages, one command that checks it
(`python tools/alphacheck.py -d FOLDER`, about five minutes: its items are the list of what an alpha must do). Only that command gives
the mark. What an alpha is let off is one table, `nexclash/alpha.py` OPEN, and every check that lets it through prints it as "open for
beta". The player sees `[ALPHA]` before the title and "EXPERIMENTAL - LIKELY BUGGY" first in the description; its PR has the red label
`mark: alpha` (`marks.py release SLUG --alpha --pr N --apply` prints what it must say). It never replaces a beta or better. After six months
without a new version the lists say "looking for someone": anyone may take it on. `runner.py -d FOLDER grade beta` goes on to beta: every
check below, none left out; its B2 pass takes all of this away.

Each game shows one check mark (owner, 2026-12-21): **gold** a person played it 100% (who, date, machine); **silver** a
whole-recording replay passed, B3 (frames, how far the recording reaches; "no finish proof" when the record has none);
**bronze** a brief test by a person (who, date); **beta** briefly played by machine and automatically tested on more than one emulator of the Next's hardware, up to B2, not B3; no person yet. The record field `mark` keeps a version
history (version, date, build checksum, what changed, the mark that version earned and its evidence); the game shows the
highest mark any version earned, with that version ("bronze (earned on v1.0)"). A build is its .nex MD5: another build under
the same version number is a new entry that inherits nothing, and the shown mark says "an earlier build" until that one
earns it. A new release carries the mark forward and does not restart at beta. It drops only on a **proven regression**: a fault in a newer release than the marked one, shown by a
failing check or a dated owner or player report (`demote --proof`); then beta, with the proof, until a release with the fix
is rechecked (a B3 pass, or `set`). A human mark (bronze, gold) never drops; the fault is listed with it. The field is written by `tools/marks.py` (`set`, `derive`, `version`, `demote`,
`history`, `list`, `labels`) and by the runner (a B2 pass: that version earns beta; a B3 pass: silver), never by hand; it
changes no digest. STATUS.md (column Mark), `docs/profiles/verified.json`, the `mark:` labels and the INF1 `mark=` line of
the `.nxc` that `patch` writes show the shown mark. Gold comes only from the owner's own words, through `set`.

Since 2026-12-21 a game's default release is **beta**, after B2: the stage close with its lessons (docs/LEARNING.md 3),
the game PR on nexclash with its specnext files (before the push: main merged in, then `python tools/prepush.py`
must PASS; it runs every CI step), and the `mark: beta` label (`python tools/marks.py release SLUG --beta
--pr N --apply`; a B2 pass prints the line). B3 is optional: the upgrade to silver, gated on the owner's look, run later in
bulk. `python tools/marks.py labels [--apply]` puts each game's mark label on its merged PR (`add-SLUG` branches).

**Rule flags** (owner 2026-12-22: "this needs to scale for 100's of games, so, flags are needed"). A later default never
rebuilds a game by itself. `tools/build_rules.json` lists the defaults that change builds, one line each (id, date, text,
`shown_by`: the check that shows it): a new default is one new line. A B2 pass stamps `mark.rules` with the ids its run
showed met, the build MD5 and the date; the others in force carry a reason: `not_met` (a build from before the flat 0.96, a declared
exception), `na` (a route with no sprites) or `not_judged` (no check looked: never met). No stamp, or one for another build,
is built under no rules (`marks.py stamp SLUG --run FOLDER` stamps a build from its B2 run). `marks.py release SLUG --beta`
takes only a build that passed B2 (its stamp, the runner's own mark entry, or a board pass of it), writes only with `--apply`, and
prints what the PR and the release text must say: PACE BELOW MINIMUM, not met, not judged, what the look could not judge.
`marks.py board SLUG --board KS3 --result pass|fail` records a board result tied to the tested .nex MD5 (the default build;
`--output enhanced` a variant, `--build MD5` an earlier one). A pass earns bronze for the version that holds that MD5, else
nothing. Each board and output counts by itself: its latest result stands, and any fail shows BOARD FAIL beside the mark
until the same build passes on that board. `marks.py flags [--behind] [--rule ID] [--slow] [--board] [--limit N]` reads only
the records: RULES BEHIND (ids not shown met; bulk takes them in batches), PACE BELOW MINIMUM (`--slow`), HW PASS, NEEDS
BOARD TEST (rebuilt since: the owner's list), BOARD FAIL, HW UNTIED (a hardware note with no MD5). Flags only report.
doccheck accepts a game without the paint names, or whose `- Default 4:` line truly reads the screen, only while a board
pass tested exactly the recorded build from the present source (`built_from`, by mkrecord): another output or a changed game
file ends it (rebuilt to the same MD5s: record the result again); a later fail refuses a new game, and warns for one on main. It is listed as
RULES BEHIND.

## Speed tag

A game whose default build runs slower than the original says so (owner, 2026-12-24: "be sure to tag games that are <1.0 - there
may be many reasons, so they should NOT fail"). The record field `speed` holds the pace of one build (its .nex MD5), the worst
third, how and when it was measured, and the reason where known. The words are the same everywhere: "runs at 0.98 of the
original's speed" (never rounded up), "full speed" from 1.00, "speed not measured" for no figure or another MD5. They stand in STATUS.md
(column Speed), `docs/profiles/verified.json` (`speed`), the text after `patch`, and as the PR label `speed: below original`
(`marks.py labels`, `marks.py release`). `python tools/marks.py speed` lists the games, slowest first; `speed GAME --reason TEXT`
says why. A B2 pass writes the tag from its own pace step; `tools/speedtest.py` measures a released build. No figure is
taken from prose. The tag fails nothing; the 0.96 minimum for a new build is separate and unchanged.

## Start + speed test

`tools/speedtest.py` measures a released game, for a release or an untagged one: it takes the plain and the default build (`--builds DIR`, found by
the record's MD5s, else rebuilt), starts both in headless JNext (contended memory; set up as for the pace), presses the game's start keys, checks
that play goes on and the figures show, and counts the same game updates in both, with the same keys, over at least 1,000 frames of play.

    python tools/speedtest.py GAME [GAME ...] -j 2 --reference DIR --out DIR      (--all: every game; run again: goes on where it stopped)
    python tools/speedtest.py --pair PLAIN.nex SPRITES.nex --notes games/GAME.md --out DIR   (no record yet: minutes, before the long replays; exit 4: below 0.96)
    python tools/speedtest.py GAME --write                                        (puts the result into the record's `speed` field)
    python tools/playtest.py BUILD.nex --plain PLAIN.nex --start "150:space 220:1"  (starts and plays? OverSpec, $NEXCLASH_OVERSPEC; no JNext or CSpect needed)
    python tools/speedtest.py --report --out DIR                                  (the results so far, slowest first)

The keys come from the notes (`- Pace start:`, `- Pace keys:`, `- Pace pass:`), else the play profile, else a recording, else common Precheck presses each start key a few frames earlier and later and warns when play begins elsewhere (startshift.py).
ones. Only updates in which both runs show the same moment count, less the last stretch before they part; where a clock-driven random number
makes them drift apart, up to six runs with other keys are added together. The address counted must run once per game loop: one that comes in
bursts (once per figure) is changed for one that does not, or refused. A stretch in which the runs differ by more than the hooks can cost is another event,
not speed: it is left out and counted (`apart`). It never guesses: `NOT REACHED` (no play, or no figures) and `NOT MEASURED` (too little of the same play)
carry no figure, and `--write` leaves the record alone; the way out is a `- Pace start:` line in the notes, or `- Pace constant:`. Look at `OUT/GAME/try0/look1.png`:
plain and default build side by side. It measures one way of playing: a scrolling game whose player stands still reads too fast (one read
0.998 with 1 screen shown and 0.93 while it scrolled), so read "N % of the picture moved" and give such a game its keys in the notes.
After `--write`: `python -m nexclash.records views`.

## Limits, as built

- A snapshot that is the recording's own start state may carry its author's patch (a trainer or POKE): give a clean dump
  (`init`/`check --clean FILE`) and A0 lists the code bytes that differ; a `- Snapshot code:` notes line answers it.
- Recording proof: a person's recording is used only when it holds the file to process (`--clean`): `nexclash.recproof`
  finds the file's 256-byte chunks in the recording's start RAM (64, or half a small file's); a tape also as it loads, a
  recording also from a later part or once its game has unpacked (then used from there: "the whole recording" of B1 and B3 is that part,
RUN.json `rzx_whole` the person's file; the notes say what was left out). Not proved, or its
  code is another edition's (seen before the survey), or in bulk differs at all (bytes the game writes itself never count) with no `- Snapshot
  code:` line: A0 drops it (`- Recording dropped:`) and names the file the recording does prove, to take first; none: the
  machine plays. Never a question. A tape's code is compared where its blocks lie, elsewhere with its loaded state.
  A proof does not say no other title fits better: `--all FOLDER RECORDING` lists every file. A named file that is absent: `- File to process: <file>: <content reason>`.

- Keys: the pictures use the pace start and held keys, not the recording; a game that needs a route to show its figures parks or passes on what those keys reach.
- Sprites: the picture check draws anchor sprites, mirrored, turned and scaled (no relative sprites), over the ULA in the standard colours. A build that shows no sprite at a moment is judged on its Layer 2 (256 x 192 only, the first Layer 2 palette); the tilemap is drawn in its place among them as scenery (`nexclash/tilelayer.py`; its colours are not judged: look), and a layer that is on and not drawn is named beside item g; with `- Default 1: not covered:` (no figure plotter) that overlay is lines, so items c-f judge no mask, surround or figure colour on it.
- Moments: four moments over the pace frames (aligned by the `Pace pass` count and the nearest screen; without one, by the nearest screen within the window, so a drift longer than the window is not comparable); a figure that appears only between them is not checked (the owner's batch look is). After a game-flow shift (random numbers stirred by other timing) the build's moment is another game moment: item e then reads the build's own screen, which needs a build that still draws its figures on the ULA under the sprites.
- Depth (item d) needs two sprites over the same pixels at a moment, and the moments aligned closely enough that the original's figures are at the same place; holes (item c) are enclosed pixels per 4-connected figure, so a hole open to the figure's edge is not seen.
- No budget caps: the runner launches no agents and spends nothing; whoever drives it keeps its own limits.

The figure outline is an NXC option (`nexclash/figoutline`). Its default (owner, 2026-12-22, replacing the 2026-12-21
contrast rule): on when the sprites are single colour and wherever a figure merges into objects or other sprites; 1 pixel,
4-neighbour, one fixed colour (the rule above). The default build carries it and the menu line `No figure outlines`, a
display toggle that starts off, gives the build without it (`figoutline.toggle(<build without>)`); a game whose default has
none offers `Figure outlines`, off (`figoutline.toggle_on(<build with>)`). Where the look is a taste call (an outline or the
original's own see-through effect) both are built: the standing design is the default, the other an NXC option. The engine
adds the entry to NAME_outputs.json "toggles" and says it in the A1 notes: `- Figure outline: mask|shape|none: <evidence>`. One single-colour figure that needs none beside outlined ones:
`- Figure without outline: <colour> <what it is>: <evidence>`, a line each, the colour as the look names it (`dark yellow`); never the player's nor black.
Since 2026-12-26 (owner: "outlines are optional in NXC so should be togglable", "the safest is to always allow for it") every
figure's sprites keep a 1-pixel margin, outline or not, and the option is pattern data only: an engine with `RECOLOUR['roles']` and
`paint_figures` (`nexclash/figpaint`) needs no toggle code, its build gets the twin and the menu line from the patterns.

The original's own see-through effects are looked for, not guessed (`nexclash/seethrough`, a provisional rule): figures XORed
or ORed over scenery, figures wearing the colours of the cells they cross, a mask that leaves scenery showing. The survey prints
`- See-through effect: yes|no|unsure: <figures, kinds, evidence>` for A1 to copy into the Patch plan (`unsure`: look, then write
yes or no). The default build stays solid; a `yes` keeps the original's look as the NXC option `Original see-through`, off
(`seethrough.toggle(<build as the original>)`). A1 needs the answered line, `- Player colour:` and `- Figure outline:`; B2 fails
(no attempt) a `yes` without its option. A figure's holes can be settled in the notes:
`- Figure mask: NAME frame N|all X0,Y0-X1,Y1 hole|body: <evidence>`. A game that draws through a mask: name it, a line a picture or table,
`- Game mask: NAME: picture 0xADDR, mask 0xADDR|none, WxH, rows|rows to and fro|columns|cells, set|clear[, N pictures 0xSTEP apart][, bytes N apart][, bank N]: <evidence>`
(set / clear: which mask bit is the figure). The look reads the bytes from the start state and takes that mask as the body of a figure that is that picture. The line proves nothing by itself: item h fails when the mask does not hold the picture's ink, is a whole
box, is read by no code of the game in the run, or the original shows scenery inside it. The picture's own ink is never counted as the build's outline (item c), also
at a moment the original shows another pose, when the game draws the picture mirror-wise, and when the play area's edge cuts it (a third of its ink must show).
`rows to and fro`: every second row runs from right to left. A mask that has the ink's bits set too (AND it, then OR the picture) is refused as a body: give such a picture `mask none`; item c knows it by its ink.
An engine that puts its figures together at build time (tiles, several masks) names them itself: `look_pictures(snapshot)` -> [(name, ink, body,
line, mask)], sets of pixels, one a pose, all from the game's bytes: the original's ink, the body, the build's dots in the line's colour, the game's own mask.
The look believes a body only where the original's screen shows that picture and no scenery inside it (item h); the mask's corner dots are the game's, and a
figure that is such a picture dot for dot has no outline of the build's (item c); a second outline colour only where
scenery in front cuts a figure into strips (ring ropes) is its inside if such a picture says so, else not judged.
