# The pace: start keys, meters, interrupts, the speed tag and the speed test

For the agent in B1 and B2 whose build is measured, and for whoever releases it. The forms of the notes lines stand in docs/NOTES_LINES.md.

**The rule.** The least converted / original pass ratio is 0.96 (owner, 2026-12-22: "Change that pace, 0.96 should be the minimum, flat."). Compared
unrounded: 0.9599 fails; the one constant is `nexclash/common.py` PACE_MIN. From 0.96 to below 1.00 it passes with the notes line
`- Speed revisit: DATE, pace ...` and `speed_revisit` in RUN.json (listed by `status`): the hooks are to be made faster; 1.00 clears it, but the simulator's figure never
clears the emulator's for the same build. Above 1.02 (faster than the original) breaks the overall timing rule but is not a fail: `- Runs fast: DATE, ratio ...`, `runs_fast`.

## 1. The dry run: do the keys reach play?
`python tools/runner.py -d FOLDER dryrun` is free. After the notes' `- Pace start:` keys (`SPACE then ENTER`; `K:FIRE then 0` for Kempston fire;
`5-9:ENTER; 40-47:ENTER`) the `- Pace pass:` address (0xA432 or A432) must run often on the original, and later on the build. A missing line or a failed dry run
is a FAIL with its reason: fix the notes; no attempt, no park. A key the emulator meter cannot press is refused there too (one key table, `SYM` / `CAPS`
included); `--start`, `--keys`, `--pass` try other values.
- `- Pace keys: K:LEFT, K:FIRE` are the held keys of every step, the emulator meter's too: it holds all of them until the first pass, then one at a
  time. `P/6:90` among them taps P (6 frames down in every 90, from the frame the held keys begin).
- With a person's recording and a `Pace pass`, a missing `Pace start` / `Pace keys` comes from it (`nexclash/recorded.py`; the output says so; a press seen
  only by a read of several half-rows gives no start keys). The notes' lines win. The emulator meter then also plays the recording's keys at the same passes (busiest
  stretch included, while the original follows the recording) and the lower of the two figures counts; the look takes its moments along that route, else with the held keys, and says which.

### A tape or disk game whose .z80 never plays
A `.z80` that sits in the ROM's loader never reaches play: `- Pace original: plain: <why, five words or more, with the address it waits at>` makes FOLDER/out's plain
build (NAME.nex: only the blocks' delivery added) the original of the dry run, the reach probe, the emulator meter, the look and the speed test. Honoured only
when the tool sees the `.z80` miss the `Pace pass` and end in the loader (0x0556-0x05FF, or a loader of the game's own that looks for the tape's edges); else a FAIL. No
sprite build is ever a look's "before".
The same line serves a disk game whose `.z80` has no disk (its build brings the disk from memory): name the TR-DOS entry it calls (0x3D00-0x3DFF, e.g.
0x3D13 or 0x3D2F). Honoured only when the tool sees the `.z80` call that entry before any `Pace pass`. The report lists the plain build's own changes in the game's memory (the
disk routines): these are not judged against the original there, only by the engine's `verify`.

### Play that no key reaches in reasonable time
Thousands of frames of menus, or pointer moves with random targets, on any kind of game: `- Play state: frame N: start 0xADDR: <why keys do not reach play, five words or more>`.
The state is the first `Pace pass` from frame N of the run's recording on. It is put into the plain and the sprite build the same way (`nexclash/playstate.py`; files in
FOLDER/state, never released), and reach, pace, interrupts, early look and look start there without start keys, the plain build with that state as the original.
- The tool proves registers and the whole RAM equal in each build, names the places where the state's bytes stay (the recording's release differs there: not
  judged in play) and refuses a state in which a hook of the sprite build would be missing.
- The start-up is judged apart: from its own start, with the `Pace start:` keys, each finished build must run 0xADDR (its first question or menu) as often as the original, in the simulator and in JNext.
- Choose a frame with many figures on show. The look holds the `Pace keys:` one after another, 24 passes each; where a scrolling view then stands a
  step apart on the two sides (NOT COMPARABLE), name keys that leave the view alone.
- The way from the menu to play is judged by nothing here: play it once on an emulator and write it into the notes. Not with `Pace constant`.

## 2. The two meters
- **The simulator's**: the plain build (or the original snapshot) and the sprite build with the same keys. Its window starts at the original's first
  hooked pass, at most 9,000 frames in. Its figure alone under 1.15 is no pass in bulk mode: the emulator must measure.
- **The emulator's** (`python -m nexclash.pace`, headless JNext: `$NEXCLASH_JNEXT` or jnext on PATH, `$NEXCLASH_JNEXT_CARD`; docs/CHECKS.md) runs whenever it is set up: the
  sprite build against the original, keyed to the `Pace pass` probe (none: its detector), over the whole run (FOLDER/pace/emulator.json). 128K
  snapshots and a build whose DMA the simulator does not run (docs/DDMA.md) have only this one. It runs again for another build, start keys, held keys or `Pace pass`; a run without the emulator is not kept.
- The pace is the worse of the two. Both and the look use the same start (`Pace start`, else the run's `--start-key`). Passes of a title or menu before the last start key are never counted.
- PACE.txt gives the figure with the read waits of 28 MHz (core 3.02, the emulator; it counts) and without (core 3.03).

### Two runs that part
- A quiet or busy third of the emulator run below 0.96 beside a good whole run may only mean that the two runs drifted into different games. B2 stops, not counted, until the notes
  explain it: `- Pace third: quiet 0.8707: drift: <update or frame, what differs there>`, or `slow: <where>`: then it counts as the pace.
- Two runs in different games (over the run or a third of it, over a frame an update more than the hooks take while the simulator gives 0.96 or more, or a beeper only one
  run plays) are no measurement, whatever the figure. B2 stops, no attempt, no park and no pass, until a maintainer decides for that build (`- Pace drift decided:`). No words excuse a whole run that did not drift.
- A game with random numbers, or a pass that also runs before the figure's first step: `- Pace state: 0x8496, 0x8497` names bytes that follow play (the player's
  or a chaser's place). The meter then counts from their first change, compares only while they are equal in both runs and adds other keys' runs; too little of that is not measured.
- `- Pace constant: 0xAFFB: LD A,R: <what it feeds>` (random numbers from R or a clock): real files count only where `Pace state` holds one game, else copies with that read constant (`nexclash/pace.py`).

### Another waiting loop
A loop with its own HALT that the recording ran and that draws through a hook (a talking scene) is named and needs `- Pace loop: 0xHALT: 0.9871 <how>` or
`- Pace loop: 0xHALT: not measured: <why its pace cannot suffer>` (the precheck asks for them too). `python -m nexclash.looppace GAME ORIGINAL.z80 RECORDING.rzx` works them
all out from the recording and prints the lines, for an engine with `hook_times(checker)` (its --help; the precheck calls it once; an engine it cannot hear is "not measured, because
...": measure that loop on an emulator; one that builds from a disk: `--disk FILE`). Give the passes with figures on show: an average hides a slow room change.

### The size of a pad
A pad or pace window sized on the replay's clock is too short where the original draws with memory waits (all 128K games, contended pages): 1,106 lines on the
replay were 1,333 to 1,347 on the machine. Size it with `python -m nexclash.pacerun ORIGINAL.z80 --time 0xROUTINE --start KEYS` (T with and without waits, 48K and 128K).

## 3. Below 0.96: the pace fix
Both modes, before the look. The check FAILs with the FOLDER/pace/PACE.txt correction plan: the hooks at 28 MHz, routine-level pace windows padded to the original's time, caches; the
overall frame timing kept. Not counted, and never a question. The verify rebuilds and the pace is measured again. After two builds still short the game
is parked: no slower build goes on. An `unpark` with another way to make it faster gives it two more.

## Lost interrupts
A hook that holds interrupts off loses the frame interrupt that comes then, and the game's clock and music run behind, at a pace of 1.00 and past
the verify (one game: 13 to 31 of 2,900). The emulator meter counts both its runs (FOLDER/pace/emulator.json `irq`, a line of RESULT.txt): the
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
    python tools/speedtest.py --steps KEYS LAST ADDR NEX ...                      (the step meter: the passes where a build loses frames)
    python tools/speedtest.py GAME --write                                        (puts the result into the record's `speed` field)
    python tools/playtest.py BUILD.nex --plain PLAIN.nex --start "150:space 220:1"  (starts and plays? OverSpec, $NEXCLASH_OVERSPEC; no JNext or CSpect needed)
    python tools/speedtest.py --report --out DIR                                  (the results so far, slowest first)

- **Keys** come from the notes (`- Pace start:`, `- Pace keys:`, `- Pace pass:`), else the play profile, else a recording, else common ones. The precheck
  presses each start key a few frames earlier and later and warns when play begins elsewhere (`nexclash/startshift.py`).
- **What counts**: only updates in which both runs show the same moment, less the last stretch before they part. Where a clock-driven random number makes
  them drift apart, up to six runs with other keys are added together. The address counted must run once per game loop: one that comes in
  bursts (once per figure) is changed for one that does not, or refused. A stretch in which the runs differ by more than the hooks can cost is another event, not speed: it is left out and counted (`apart`).
- **It never guesses**: `NOT REACHED` (no play, or no figures) and `NOT MEASURED` (too little of the same play) carry no figure, and `--write` leaves the record
  alone. The way out is a `- Pace start:` line in the notes, or `- Pace constant:`. Look at `OUT/GAME/try0/look1.png`: plain and default build side by side.
- It measures one way of playing. A scrolling game whose player stands still reads too fast (0.998 with one screen shown, 0.93 while it scrolled): read
  "N % of the picture moved" and give such a game its keys in the notes.

After `--write`: `python -m nexclash.records views`.

## Several helpers, one emulator
Set `$NEXCLASH_JNEXT_LOCK` to one lock file (for example `/srv/bulk/JNEXT.lock`): every JNext launch takes it just before the emulator starts and gives it back when the
emulator exits, so a verify that never starts the emulator never waits. The lock is broken once its caller and that caller's emulator are both gone;
`$NEXCLASH_JNEXT_LOCK_WAIT` caps the wait in minutes. Never hold the lock by hand around a whole `runner check`.
