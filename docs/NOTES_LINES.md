# The lines of games/<slug>.md, with their forms

For whoever fills in a game's notes. Read only the section of your stage. The tools find a line by its words, so copy the form.

- One line each, from `- ` to its end, at the start of a line. `<...>` is for you to fill in; `|` parts a choice; `[...]` may be left out.
- Evidence is an address, a frame or a count another person can look up, and what is there. "Looks right" is none.
- Not known yet: `not yet (stage B1)` in the place of the words. A line with `<...>` left in it is not counted.
- The template (`tools/templates/game_notes.md`) has the lines of A0 and A1. The others are added when their stage needs them.
- `runner.py -d FOLDER notes [STAGE]` lists everything wrong with them at once, free. Trying costs nothing.

## A0: suitability
- `- Decision: suitable` | `not suitable: <why>` | `needs a recording: <what>`
  Any game may be suitable; "it has no clash" and "the GATE line is not OK" are no reasons against it.
- `- Open call <site> -> <target>: <level>. <what it draws>. Disposition: not yet (stage B1)`
  One for each call site nobody saw running; A0's check prints them, copy them. B1 fills the disposition: `entry`, `own-site` or `fallback`, with evidence.
- `- Machine-played calls: <count and recording>`
  Printed by the check when the machine played the game.
- `- Gameplay reached: yes` | `no` | `unknown, <what the picture shows>`
  Only when the machine played: does screens.png show the game itself, not its menu?
- `- Later parts: held` | `served: <how>` | `none: <evidence>` (below)
- `- Snapshot code: <what differs, keep or restore it>`
  The start carries code that the clean file does not have (a trainer, a POKE). `init` / `check --clean FILE` lists the bytes.
- `- File to process: <file>: <content reason>`
  The file the recording was made with is not there, and you take another.

**Later parts.** A start state can lack parts the game loads later from tape or disk. A .nex has no tape, so play ends there, and a
recording of the first part does not show it. `python -m nexclash.laterparts STATE --tape TAPE --rzx R` says `nothing loads later`,
`held in memory`, `NOT held: <blocks, bytes>` or `cannot tell: <why>`; A0's check runs it on the inputs given.
- NOT held, with a cure (the same tape loaded as a 128K machine holds them): A0 fails. Run the command it prints, `init` with that start.
- NOT held, no cure: the design serves them from memory (tapeset, diskset, sdsave.EngineTape): `- Later parts: served: <how>`. The
  precheck looks for those blocks in the finished build. A disk file that holds the started program too: `served: sectors 630-1637 <how>`, those are looked for.
- `cannot tell` is a warning: a tape beside the snapshot mostly settles it. A tape patch whose own banks go above 7 needs a 128K start
  for another reason: [kb lesson.tape-banks-need-128k-start].

**The recording's proof.** A person's recording is used only when it holds the file to process (`--clean`). `nexclash.recproof` finds the
file's 256-byte chunks in the recording's start RAM (64 of them, or half a small file's); a tape also as it loads; a recording also from a
later part, or once its game has unpacked. It is then used from there: "the whole recording" of B1 and B3 is that part, RUN.json `rzx_whole`
is the person's file, and the notes say what was left out. Not proved, or its code is another edition's (seen before the survey), or in
bulk mode any difference (bytes the game writes itself never count) with no `- Snapshot code:` line: A0 drops it (`- Recording dropped:`)
and names the file the recording does prove, to take first. None: the machine plays. Never a question. A tape's code is compared where its
blocks lie, elsewhere with its loaded state. A proof does not say that no other title fits better: `--all FOLDER RECORDING` lists every file.

## A1: the design (in the Patch plan)
- `- Routine 0xADDR: <role>. Evidence: 0xADDR <the instruction there that writes the screen>`
  One for each routine the design relies on; the roles stand in docs/stages/A1.md step 2. A CALL is no evidence.
- `- Chosen: <card id> (<facts>). Rejected: <card id> (<reason>).` | `- Chosen: none: <why>`
- `- Blitter evaluation: used because <..>` | `not used because <..>` (docs/DDMA.md). B2 puts its numbers into the same line.
- `- See-through effect: yes: <figures, kinds, evidence>` | `no: <evidence>`
  The survey prints it, sometimes with `unsure`: look, then write yes or no. docs/LOOK.md "See-through".
- `- See-through: yes: <evidence>`: the DEFAULT build shows the scenery through its figures, as the original does. No line: solid.
- `- Player colour: <one of the forms of docs/LOOK.md "The player's colour">`
- `- Player figure: frame N, X0,Y0-X1,Y1: <evidence that it is the player>` | `not told: <why>`
  `runner.py -d FOLDER player` prints it (docs/LOOK.md).
- `- Figure outline: mask: <evidence, its colour>` | `shape: <..>` | `none: <evidence>`
  Where its shape comes from: the game's own mask, or the figure's shape.
- `- Clean scenery: possible: <layer, pages, writers to hook>` | `not: <what decides it>` (card patch.clean-scenery)
- `- Figure mask: NAME frame N X0,Y0-X1,Y1 hole: <evidence>` | `... body: <evidence>` (`all` in place of `frame N`)
  One line for each gap you want to settle: see-through, or part of the figure.
- `- Default N: met: <evidence>` | `- Default N: not covered: <why, twelve characters or more>`
  N is the number in the design question; one line may name several (`- Default 1, 3, 5: not covered: ..`). 1, 3 and 5 `not covered` together is the route that converts no figure (a game with none, or smoothness only).
  B1 and B2 ask for one only where the build's own files do not show the default.
- `- Design check STEP: <an address 0x.... and what you saw there>`
  One line for each CANNOT SAY of the design check (docs/DESIGN_CHECK.md). An address and three words at least: "ok" is no answer
  (a run begun before 2027-01-03 is not asked for the address). A FAULT is mended, never answered here; a WARNING stops nothing.
- `- Ask 1 (...): no: <an address 0x.... and what you saw there>` | `yes: <the address 0x.... and what the design does about it>`, to `- Ask 6 (...): ...`
  The six questions no step can answer (docs/DESIGN_CHECK.md "Ask of every design"): 1 a borrowed picture; 2 a figure hidden by its paper
  colour, or drawn in the paper; 3 ROM bytes used as pictures or noise; 4 a second painter, or a second screen; 5 scenery that hides
  figures; 6 the view copied twice with nothing drawn between.
- `- Engine of: <other game>: <how you know the drawer is the same, with its addresses>`
  Only when the design takes over another game's engine.
- `- Approved: YYYY-MM-DD, <the user's own words>`
  Single mode. Never yours to write without their answer. Bulk mode has `- Design asks:` and `- Question:` (docs/BULK.md "A1 in bulk mode").

## B1: the hooks
- `- Figure plotters: 0xA-0xB[, 0xC-0xD]: <what each is>` | `none: <why, five words or more>`
  All code that draws or erases figures on the game's own screen. All ranges before the one colon. The window check counts what it draws.
- `- Drawn over figures: 0xA-0xB[, 0xC-0xD]: <what it is and how the build shows it, five words or more>`
  Code that paints over a figure on purpose: scenery in front, an explosion, a text.
- `- Windows seen: <frame or frames A-B, each window or panel, what you saw>` | `none: <why>` (five words or more): when the window gate judged nothing
- `- Replaced loop: 0xA-0xB: <why, five words or more>`
  The hook runs a whole loop of the game itself. First byte = the hook, last = the end of the closing jump (docs/DIVERGENCE.md).
- `- Register changed on purpose: 0xADDR HL[,DE]: <why nothing of the game reads it>`
- `- Registers tested by: <the test, the hooks by address, what it compared>` (five words or more): hooks the registers check could not reach
- `- Pace start:` and `- Pace pass:` (B2, below): `runner.py early` needs them before any long replay.

## B2: the pace (docs/PACE.md)
- `- Pace start: SPACE then ENTER` | `K:FIRE then 0` | `5-9:ENTER; 40-47:ENTER`
  The keys from the title into play: one after another, a Kempston press (`K:`), or frames with the key held in them.
- `- Pace keys: K:LEFT, K:FIRE`
  The keys held in play, commas between. `P/6:90` taps P: 6 frames down in every 90.
- `- Pace pass: 0xA432`
  An instruction that runs once in every game loop, and never in the menu.
- `- Pace state: 0x8496, 0x8497`
  Bytes that follow play (the player's or a chaser's place): a game with random numbers, or a pass that also runs before the first step.
- `- Pace constant: 0xAFFB: LD A,R: <what it feeds>` (above 0xC000 on a 128K: `bank N`)
  Random numbers from R or a clock: this read is held still in both copies.
- `- Pace original: plain: <why, five words or more, with the address it waits at>`
  A tape or disk game whose .z80 never plays: the plain build is the original.
- `- Play state: frame N: start 0xADDR: <why keys do not reach play, five words or more>`
  Play that no key reaches in reasonable time.
- `- Pace third: quiet 0.8707: drift: <update or frame, what differs there>` | `busy 0.8707: slow: <where>`
- `- Pace loop: 0xHALT: 0.9871 <how measured>` | `not measured: <why its pace cannot suffer>`
- `- Pace drift decided: YYYY-MM-DD, build 1a2b3c4d: <who>: <their words>`
  A maintainer's, when the two runs became different games.
- `- Interrupts not counted: 0xADDR <what the handler does there, and how you know no clock, music or wait hangs on it>`

## B2: the memory (docs/DIVERGENCE.md)
- `- Build's own bytes: 0xA-0xB: written by 0xC-0xD; read by 0xE-0xF: <why>`
- `- Figure buffer: 0xA-0xB[, N times 0xSTEP apart]: drawn by 0xC-0xD[, 0xE-0xF]; copied by 0xG-0xH: <what the build leaves out>`
- `- Picture made whole: 0xA-0xB, with the control "<name>": <what the hook puts back>`
- `- Screen compared: <why>`
- `- Load and save blocks: <why, four words or more>`
- `- Port 0xNN: <why a write of the original to this Next port does no harm>` (nexclash/nextports.py)

## B2: the look (docs/LOOK.md)
- `- Look moment K: <what it sees>` for K = 1 to 4, of this build's pictures, in bulk mode. `fault: <..>` is a fault.
- `- Look pictures: <why this game has no more to show>` (five words or more): a look with fewer than three different pictures with a figure
- `- Look frames: N: <why, with the address of the seed>` (200 or more)
- `- Figure colours: game: <figure>, <figure>: <evidence>` | `by type: <evidence>`
- `- Colours kept: #RRGGBB[, ...]: owner YYYY-MM-DD, "<their words>"`
- `- Attribute squares: kept: <reason and evidence>`
- `- Items: <what they are, drawn by what, sprites or scenery and why>`
- `- Not covered: <what the build leaves as the original draws it, and why>`. Items left on the ULA, said here or in `- Default N:`, are a
  fault of the look.
- `- Figure without outline: <colour> <what it is>: <evidence>`, one a figure, the colour as the look names it (`dark yellow`)
- `- Game mask: NAME: picture 0xADDR, mask 0xADDR|none, WxH, rows|rows to and fro|columns|cells, set|clear[, N pictures 0xSTEP apart][, bytes N apart][, bank N]: <evidence>`
- `- Room change: kept: <reason>`
- `- Front scenery: <figure, place: why it is right>`
- `- Look: YYYY-MM-DD, pass: <the person's words>` | `fail: <their words>`. Only a person's; the tool writes its own `agent-judged` one.
- `- New feature: <one phrase, 60 plain characters at most, no ; and no full stop>`
  One for each thing the build adds and the original has not. The player reads it in the .nxc.
- `- Player keys: SD save|SD load|mouse|switch|start: menu, 2, then ENTER`
  One a kind: keys seen working that the original lacks. The .nxc tells them.
- `- Default 5: met: kept as the original: frame N <what is seen>`

## Parts with a page of their own
| Line | Page |
|---|---|
| `- SD save:` | docs/SDSAVE.md |
| `- Joystick:`, `- Joystick build:`, `- Joystick sites:` | docs/JOYSTICK.md |
| `- Mouse:` | docs/MOUSE.md |
| `- Light gun:` | docs/LIGHTGUN.md |
| `- Smooth scrolling facts:` | docs/ENGINE_TEMPLATES.md |
| `- Next ports:`, `- Screen banks:` | printed by the survey, for you to copy |

## Written by the tools: leave them as they are
`- Recording proof:`, `- Recording dropped:`, `- Start-state warnings (survey):` (you add `Handled by: <how>`), `- Approved by standing
answers of DATE (...)`, `- Look: agent-judged ...`, `- Look owed:`, `- Divergence advisory:`, `- Speed revisit:`, `- Runs fast:`.
