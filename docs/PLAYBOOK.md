# Playbook: one game, in stages

| Stage | Who | Ends with (the gate) |
|---|---|---|
| 0 Intake | tools: `python -m nexclash.survey` | the recording reaches every plotter's callers, or the user records more |
| 1 Design | design | recorded user answers and approved design in games/<game>.md |
| 2 Build | build | early integrated diagnostic; then intended functionality integrated, quick checks PASS, evidence record written, committed |
| 3 Prove + deliver | proof boundary | the one full verification stamped; sprite build + colour sheets to the user |
| 4 Hardware + colour | one collected round | the user's checklist and painted sheet handled (recolour: seconds, no rebuild) |
| 5 Close | the session that finishes | status, lessons as candidates, contribution / PR |

Tools do mechanical work; the agent judges. Cheap checks first. Collect recording, design and hardware/painting feedback in batches.
Read: this intro, Sessions, then ONLY your stage; survey.md before any other doc (it lists the lessons that fit). Stage 2 adds ENGINE_CONTRACT, the ENGINE_TEMPLATES checklist, at most 3 cards. Grep the rest.

Known games (`auto` PASS): a few tool runs and a short report; disassemble only what the tools flag.
An unknown engine is hours: survey (minutes), design + question, build (most of it: hooks, verifier,
unit tests, quick runs), one full replay (10-40 min). Done = the beta after B2 (BULK.md); silver = stage 3's stamp.
Stop earlier only for what only the user has (design answer, recording) or an unsuitable game - never because
it "will not fit the session": save the Next session block.

Write decisions and open questions to games/<game>.md as they happen, so a new session can pick up
any stage - in stage 2 the build's DESIGN too (sites, memory used, how each figure becomes a
sprite, what the verify checks), before the first quick run.
Rounds on a long game (stage 4): collect the user's whole list, fix all of it, check in ONE new pass; never restart the emulator unasked (Trueno).

("The user" = whoever runs the session: Dean, or the contributor.)

## Sessions
One current handover per game: older continuation notes say so and point to it.
Use a new session at a meaningful boundary when context is large or the environment must change;
preserve the handoff. - A session may cover one or more stages or hardware rounds. A game the tools already convert
  (`auto` PASS) may need only one session.
- A stage ends with the "Next session" block right under the title line of games/<game>.md; in
  Git, commit it (and push if the next session needs remote access):
  ```
  ## Next session
  Stage: 2 (build)            State: design approved 2026-10-26 (Decisions below)
  Inputs: <local paths>    Branch: <branch>    Commit: <commit>
  Checks: <completed checks>  Pending user answers: <answers or none>
  Start with: <the first command>       Read: PLAYBOOK stage 2, nexclash/<template>.py <functions>
  Open: <anything not settled>
  ```
  and the reply gives the user the prompt for it. In a fresh checkout, check out the recorded branch and commit first.
- Stage log: one line per finished session under "## Stage log" in games/<game>.md (date, stage, wall time, tool calls, user rounds).
- Mid-stage: a completed design, passing quick run or delivered build is a handoff boundary; when context is large, save the block and give the continuation prompt.
- The block replaces any older one; its facts stay in their sections of games/<game>.md.
- Git source refresh and proof freeze: docs/LEARNING.md 1; end: the learning
  loop (dispositioned "## Lessons", "## Technique use", probes kept).

# Stage 0 - Intake (tools, before any design work)

## Survey (one command)
`python -m nexclash.survey GAME.z80 --rzx R [--rzx R2]` (~1 min per 3,000 frames; over 20,000 frames: the first 15,000, all with `--whole-recording`; mass: `--no-plain --no-preview`) runs
the snapshot check (0b), the plain conversion with its boot check (1; 48K only), engine identification (2) and one analysis pass (3: screen writers, callers, T per call,
ISR, free memory), a preview pass; also under PyPy; writes `<game>_survey/`: survey.md (one page + lessons, ~3K tokens), survey.json, preview.png, the plain .nex.
After a part of a recording the start-up tail and every free span it lists are looked for in all of the rest (`nexclash/wholescan.py`, about 10,000 frames a second): a tail that is used gets another place, a span
says free or NOT FREE. By hand: `python -m nexclash.wholescan REC.rzx 0xA-0xB [bankN:0xA-0xB]`; run it for every place a hook keeps something. rom_paths does it for the tail on a `--quick` run.
A KNOWN engine: recognition-only report; use `auto`, no stage 1-2.
`survey --full` analyses a known game; recognition is not verification. Read survey.md first; single commands below
only for what it leaves open. Its routine attribution is a shadow call stack (BRIEFING C4): a game
that drops return addresses or blits with SP can blur it: check a surprising row with `cost --at`.
Coverage gate (survey.md GATE line): CALL sites near executed code; JP sites are listed but not
tracked; unseen code can have further callers. An unreached CALL is REPORTED (an `Open call` line in the notes;
B1 gives its disposition), not a stop; a recording that reaches it is stronger evidence.
Suitability: survey.md "Moving figures" WARNING / unclear -> look at the preview and the game; no figure moves
in play (text adventure, stills) -> no sprites; the smoothness route (any game is improved).
survey.md "Clash:" NONE never drops a game: name the smoothness route (original pace, smooth view).
First filter, seconds: `python -m nexclash.gate GAME.z80 --rzx R` (first 5000 frames: the survey's GATE line decides).
Exit check: GATE line, open calls named, `python tools/stage_close.py GAME --stage 0 --note ".." --survey DIR` PASS (`--dry-run GAME` first).

## 0. Inputs (ask once, up front)
- `.z80` snapshot, 48K or 128K, at the title or in game, keyboard controls (not joystick mode:
  Fantasy World Dizzy's Kempston byte caused phantom input). A loader snapshot needs extra steps (0b).
- RZX recording made per RECORDING_CHECKLIST.md, from that same snapshot.
- A tape multiload: the start state after loading + every tape file (`auto --tape`).
- Menus and windows: ask whether the game opens a pause, menus or message windows over the play
  area (and screens without play: end of a part, codes). They are drawn in the ULA, so Layer 2
  and the sprites cover them (step 4). Else offer to find them in the code:
  PC and stack while one is up, the key poll leading there (Trueno's pause menu).
- A test cheat: offer to find one now (immortality: the store of the reduced energy -> NOP),
  marked TEMPORARY in games/<game>.md; remove it before delivery and check the game over (rounds reach far into the game only with it).

## 0b. Snapshot check (before anything else, ~10 min)
`python nexclash.py inspect GAME.z80` answers most of it (and lists a loader's BASIC + USR targets).
In-game, the title screen, or a LOADER (BASIC program running, PC in ROM)? 48K or 128K?
Which ROM is selected, which interrupt mode, where is the stack? A 128K BASIC loader pages
ROM 0, which the Next does not have (Commando's first builds crashed on the first key). Record
the answers in games/<game>.md.

## 1. Plain conversion
`python nexclash.py convert GAME.z80 [--rzx R]` (survey does it). The user tests it with the design question.
(128K recordings work too.)
Check where the tail went (the converter prints it). It must be in memory the
game never touches (step 3 proves this: `scan`); override with `--tail ADDR`.

# Stage 1 - Design

## 2. Identify the engine (fast path) or the patch plan
`python nexclash.py identify GAME.z80` covers the TID and Dizzy 1 engines (docs/profiles/
signatures.json); the dedicated engines are recognised by their own checks in `auto`
(is_<engine> in detectors.py, profile `signature`; table: engines.py), so `identify` says unknown
for them (BRIEFING C2 #18). Search the snapshot for their byte signatures. A new engine adds a
table line + is_<engine>.
A known engine matches: align and locate by pattern (games/tid_engine.md "Locating sites"); verify every site's original bytes.

Unknown engine: survey.md Findings name the model, copier source, pacing and
known code (docs/kb: `python -m nexclash.kb find WORD`; `kb hw WORD` = ports, ROM, system
variables), then `scan --range BUF --writers`, `preview --plot ENTRY`; classify the
inner loop (masked AND/XOR/OR, pure XOR, LDIR/stack blit, attribute-cell), continue from step 3.
The RENDERING MODEL picks the hook pattern (BRIEFING A3, decision table 4): XOR to screen, masked +
undo buffer, back-buffer composer, full redraw / tilemap, differential OR, cell map + diff copier
(games/trap_door.md: no pixel clash - ask first).
Patch plan (docs/techniques/STANDARD.md 4-5): per routine / figure class, write the observations
(each with basis observed / inferred / unknown, and scope) in games/<game>.md, then pick cards from
`python tools/knowledge.py eligible --values GAME_survey/survey.json` (eligible: all `requires` true, all `rejects` false; deferred = unknown: run the probe it prints). Record the chosen applications (target, phases) and rejected
cards with reasons, then the design question (3c). No card fits: say so, design from table 4; a
reusable new method is a Lesson candidate for a card.

## 3. One analysis pass over the RZX
Shared commands first: `isr GAME.z80 --rzx R` (what hooks must keep intact for the interrupt
handler: IY/IX reads, stack, paging), `scan GAME.z80 --rzx R --range LO-HI` (free memory for hook
state; also `--frames N --keys K --after ENTRY` for the start-up path no recording covers).
Then, per engine, track "player drawn" from the plotter's/eraser's own screen writes. Report:
- plot/erase/wipe/box/ISR counts, split by drawn/not drawn (double draws? erase
  while not drawn?)
- every non-player routine that READS or WRITES bytes containing the player's
  pixels while drawn, by PC
- for each writer: XOR (safe), nibble-replace, or overwrite (disassemble only these)
- pixel/collision tests: does the result change if the player is removed?
  Needs an exact "patched screen" model: player writes skipped; XOR writers
  apply their delta; overwriters/nibble-replacers apply their rule; any
  UNCLASSIFIED write to a byte where the screens differ must be reported
- memory never read or written, ROM use, stack low-water mark
- writes to any intended patch site (self-modifying code) - and to the bytes AROUND it that a hook
  would emulate or jump back into: list every LD (nn),A / LD (nn),HL into the routine's code first
  (Dizzy 1: 58079, 58709)

## 3b. Colour sheets and recolour: docs/COLOURS.md

## 3c. Preview and the design question (design approval BEFORE building)
- `preview GAME.z80 --rzx R --at F,F,... --plot ENTRY ... [--buffer A:S:L] -o sheet.png` shows
  (with --rzx, `--every N` needs `--stop` too: without it the run ends after 500 frames)
  what each plot routine draws per caller (the figure kinds to ask about); `scan --range BUF
  --writers` lists every routine that draws into the screen / buffer first.
- Render still frames (ULA + planned sprites) from the RZX at several points and, where the
  recording does not reach them, from later levels: figures against every kind of scenery they
  overlap. Use the frames to settle with the user in ONE round: which figures, colours,
  and the overlap (depth) rule - the game's own rule, always in front, or another.
- Design defaults (the stage-1 question is these + this game's exceptions).
  Ask in ONE message, numbered, each line the default and what this game shows, so the user can
  answer "defaults" or "change 3":
  1. Every figure a sprite, from every caller of each plotter.
  2. Scenery, HUD, score, text: ULA (option: card patch.clean-scenery).
  3. Depth: the game's own rule (behind what the original draws in front).
  4. Colours: one fixed colour per figure type, never read from the screen; player dark white; items
     in their own shape, no attribute squares; outline 1 px, 4-neighbour, one colour (BULK.md).
  5. Menus, pause and message windows over the play area: Layer 2 and sprites off while up (step 4).
  ALWAYS ASK, no default yet (list what the preview shows): bullets, explosions, particles, beams and other
  effects (the PR lists what was done with each); anything the hooks cannot convert.
  A new standing answer from the user -> add it here with the date.
  Attach the preview frames and the plain .nex (for its hardware test) to the same message.
- List every caller of each plotter from the code, not only those the RZX shows, and convert them all.
  The sheet still shows only what the recording drew: ask for a recording that reaches every
  level, weapon and collectable the user can, before the sheet goes out.
- Speed: pace target ORIGINAL by default (its slowdowns kept; SLOWDOWN REMOVED / TURBO only when the
  owner names it). `cost GAME.z80 --rzx R --at PLOTTER --group IX`: the original's T
  per draw, draws per frame and per object; design the hooks to it (content cache, fewer uploads:
  Commando's first hooks cost ~18x the draw). Evaluate DMA/DDMA and compatibility for each new
  design using docs/DDMA.md; include setup, stalls and fallback, not just transfer rate. Patch plan needs
  `Blitter evaluation: used / not used because ...` before the design closes. Default
  preference is blitter with capability gating; expose no-blitter and record both routes
  (docs/DDMA_IMPLEMENTATION.md). Code at NEXTREG
  $07=3 runs about 6x faster, not 8x (LEARNINGS 2.1f). New engines use the hook library (ENGINE_CONTRACT
  "Hook library"): caller speed and R kept by default (exceptions: section 6); a faster hook waits for
  its time (card patch.pace-limiter). Measure: `python -m nexclash.pace` (docs/CHECKS.md).

## 3d. Feasibility (unknown engine or substantial rework; a known engine skips this)
Before building, record decision-changing evidence in games/<game>.md "## Feasibility":
- Pacing (card detect.pacing-structure): what sets the pace, where added work can run and when it must finish, what a
  late finish does, usable gap sizes (not just total spare), who makes the sound.
- Removal experiment (card detect.routine-removal) for routines the design touches: name consumers of RAM, R, screen
  and sound effects. Inspect unexercised branches; a replay pass alone does not establish no consumer.
- Budgets: measured from the original, or a user requirement. An assumed amount of spare time is no budget and no gate.
- Constraints: requirement or implementation choice ("preserve collisions" / "run the copier unchanged"): what observes
  it, what changes if relaxed. Weigh replacing or accelerating original work, not only adding; rejections say measured
  or untested.
- Experiment: constraint -> evidence -> success criterion (number or assertion) -> change -> result.
- Reassess: two attempts (hypothesis + measured result; not bug fixes) fail one constraint, or evidence invalidates
  the approach -> pause, recheck assumptions, get independent review of compact evidence; record it in the handover.
Link measurements, coverage, decision and next experiment from the record (docs/LEARNING.md 6).
Before analysis and hook code: docs/LEARNING_CAPTURE.md 7 (gate, whole-recording checks, prior art).

## 4. Decide the design (decision table)
| Finding | Action |
|---|---|
| Logic reads player pixels (result changes) | virtual read: screen XOR undo buffer (masked) or XOR graphic (XOR engine) |
| Logic reads XOR-drawn figure pixels and the figures go in front | overlay instead: keep every ULA write, sprites exactly on the figure's ink pixels; check each plot's screen change = old ^ new image of the model (LEARNINGS 2.1d, Fireman) |
| No dependency | NO virtual read (it becomes wrong after an overwriter covers the player) |
| Boxes/panels overwrite the player while drawn | hide sprite at box entry; reappears at next plot |
| Double draws (XOR engine) | parity model: each XOR draw/erase toggles visibility |
| Erase + redraw in same frame | deferred hide at end of the in-game ISR (TID engine) |
| Title ISR plays beeper music | never hook it |
| Patch memory (default) | `altrom`: hooks in alt ROM image 1 (BRIEFING A3; no RAM page, survives 7FFD); hook state in RAM the scan proves untouched (and zero, or explained) |
| Game reads the ROM bytes the hooks need | older strategies (BRIEFING A3 choice rule): printer buffer free (access scan) -> trampolines at 0x5B00; else game never reads ROM -> RAM page at MMU slot 1 (0x386E-0x3CFF), flag in NextReg $7F, compact tail in dead stack |
| Hooks page memory in slot 0 | DI around paging; read IFF with LD A,I twice (NMOS quirk) |
| Interrupts on at the hook sites | hooks never write IX/IY/I or IFF and keep SP on a stack with room, at EVERY instruction (the game's ISR may read them: Commando IY+7) |
| Figure moves (redraw) | never hide at entry and show at exit (flicker): build the new image in other pattern memory, switch the attributes last |
| Menu, pause or message window drawn in the ULA over the play area | wrap its routine: Layer 2 and sprites off (NEXTREG $69 / $15) while it is up, on at its return; NEXTREG keeps every register and flag (Trueno e_mnu). Switching them off also hides whatever the hooks removed from the ULA: plan what the user sees there |
| A screen shown without the normal screen build (end of a part, a special or clear mode) | clear or hide Layer 2 and the sprites on that path, or the old screen's layers stay over it (Trueno: access code screen, the dragon's screen) |
| Code reaches the plotter past the hooked entry | search every CALL/JP to every plotter address: such figures bypass the hook and keep the original drawing path (Trueno: the dragon's energy bar via 0x82E4, its colours lost with the clean-attribute copy) |
| Snapshot taken with the title or menu already on screen | a patch to drawing code does not show the first time: patch the snapshot's screen memory too (Trueno: a menu item removed) |
| Scenery clash: the original cut the scenery along cell edges (black cells), or an object painted the wall around it in its colour | fix cells: those cells redrawn in Layer 2 WITHOUT the palette priority bit (figures stay in front), per screen, from a sheet the user draws; the ULA stays original; mark them so a screen change clears them |
| Per-screen Layer 2 tables | count the pages: one 8K page per screen adds up (Trueno: pages 60-83); check the highest page against an unexpanded Next (1024K = 8K pages 0-95; LEARNINGS 1.3), pack screens per page when many |
| Hook code in the alt ROM / slot-1 page | never at 0x3D00-0x3DFF (Commando crashed with code there; probable cause DivMMC automap on fetch - BRIEFING A1); data there was fine |
| Hook state needs RAM, interrupts on, game uses all RAM | a Next page in a slot the ISR never touches (2-5; isr slot scan), mapped only while a hook runs (Midnight Resistance slot 5) |
| Back-buffer composer, plotters share an address helper | replace the CALL target; plot into a scratch copy of the buffer; patch loop exits to map back (LEARNINGS 2.1) |
| Pure XOR to the screen, many figure kinds / partial draws / thin pieces (Dizzy 1) | 1-bit shadow screen: converted writes XOR the shadow, ULA ^ shadow = original; figures on Layer 2; non-XOR writers put the change into shadow or ULA; effects fold the shadow back (LEARNINGS 2.1) |
| Game has no frame sync (no HALT, FRAMES unread) | hook time = slowdown: run whole plots at 28 MHz (entry hook + return-address trampoline), measure the Speed line |
| The game rewrites bytes in or next to a site | move the site off them; read the rewritten instruction at run time in the hook; a routine whose first instruction is rewritten: hook its CALL sites |

Stage 1 ends after the user answers and decisions are recorded. If the answer is pending, the
next session must resume the design question; do not start stage 2.

# Stage 2 - Build

## 5. Build
Hooks: asm/<engine>_hooks.asm (+ asm/lib, ENGINE_CONTRACT) with `SAVEBIN "<prefix>_<key>.bin"` per block and
`"hooks": {"source": "asm/<engine>_hooks.asm", ...}` in the profile; after every edit
`python tools/asm2profile.py <engine>` (pinned sjasmplus -> profile hex + symbols).
Contract: docs/ENGINE_CONTRACT.md (doccheck-checked). Cards' example functions first; then the nearest engine
(docs/ENGINE_TEMPLATES.md), one function at a time. Every site keeps its original-byte check.
New engines: every address a named site (docs/SITES.md; exemptions there).
Stage briefs: docs/stages/README.md (builds use `--nex`).
Colour map (every game): build it and its verify as docs/ENGINE_TEMPLATES.md "Colour map".
Also build the sheet capture and `recolour` now (docs/COLOURS.md): stage 3 sends the sheets.

## 6. Verify (differential test)
At every patched routine in the real recording: copy the machine state, run the
original and the patched routine to their return, compare all registers
(default: except T/MEMPTR; R and AF' included), all memory outside never-read draw buffers (patch area
and sites excluded; dead stack only where a documented convergence check applies - a hook that
returns into the game's own loop must leave it identical), the patched screen against the model of the screen, not of
the buffer it copies from (Knight Lore), and the sprite pixels against the original plot (masked figures: run the plot
on a 0x00 and a 0xFF buffer for ink / paper / transparent, midres.truth). With interrupts on at the hooks,
also check interrupt safety after every hook instruction (IX, IY, I, IFF, stack room; Commando,
midres) with a negative control. Every mismatch must be explained or fixed. A sprite-pixel-only verify does not prove clash removal: state in the
notes how the visible colour cells were checked.
Equivalence (owner, 2026-11-10): extremely close gameplay, not 1:1. Exact where cheap; document exceptions with consumer
evidence, replay treatment and limits. Recorded R may replace costly restoration when only randomness depends on it
(patch.preserve-r). This proves supplied-R behaviour; validate natural gameplay too.
Also simulate the start-up tail: registers restored, no game memory touched.

Iterate fast (BRIEFING C3b, two levels): the working loop is `auto --quick N` and the unit tests on 1-2
captured states (minutes) - the full replay is for 6a only. N must reach the first call of every hook the unit
tests capture states from, or the run FAILS for lack of a state (Lode Runner at 300 frames; Commando): start at 2000. A
verifier at ~10K frames/min ends stage 2 with a 20000-frame run (Nemesis: 2000 missed two rare cases), and a late cut
(`rzxplay.py --stop N IN OUT`: La Abadia). One quick run per change; read its counters before any other change. Record written: `selftest.py --game <record> --verify
--quick N` rehearses the stamping run in minutes (all but the stamp); `--work DIR`
keeps its run folder and logs.
Unreached paths: unit cases run the game's own routine (fields poked); index values from its
writers, not its name (Jetpac rocket, fuel).
Unit cases: cross only the inputs that interact. Every graphic x every position edge is one
product; independent inputs (colours, slots) need each value once, on a few graphics (Jetpac).
Failed cases first, then a sample, then the full gate once per change set: `nexclash/caseselect.py` (stable ids; a case's
phases and injections do not depend on the selection). Empty evidence is not success: `runchecks.measured` (no rows,
states or cases = not measured: no claim, no stamp; not applicable needs a reason).
Early integrated diagnostic (unknown engines, stage 2's first milestone, not its exit): a real NEX through the intended
converter, stub, hooks and memory, one visible feature from live data, full per-update work for all actors. Report pace
and freshness apart (publication rate, longest miss run, maximum display age). Hardware test early, after boot, hook and
headless JNext checks (nexclash/jnext.py, set up at intake); waiting blocks nothing else. A visible compromise
(dropped updates) needs the user's agreement once demonstrated.
Report status.evidence: functional / integration / timing / display at host, assembled, integrated or
hardware; hardware (the play test) at not played, played in emulator or played on hardware; with artifact, inputs and
environment; absent = not assessed.
Stage 2 ends: intended functionality integrated, quick runs PASS (counters in games/<game>.md), the evidence record written
(step 7), committed; the Next session block (stage 3). Component tests alone do not end it for an unknown engine.

# Stage 3 - Prove and deliver

## 6a. The one full verification
The full verification runs ONCE, on the build that goes to the user, and it is the stamping run:
refresh source before this boundary (docs/LEARNING.md 1), write the record (step 7), commit, then
`python selftest.py --game <record> --verify --stamp`. Preserve this source/dependency state through
delivery; record the source commit and output hashes. The stamp follows the OUTPUT bytes: after any later
change `python selftest.py --game <record> --stamp` (rebuild, seconds); the same MD5s keep it. Never a separate full `auto`
as well; the quick rehearsal (6) passes first.
Other MD5s, or a changed recording / verify recipe / expected output need
the full run again. doccheck fails a new game's record whose rebuild check is stale.
Read a record's MD5s from the files: the build's last pass (automap off) can rewrite one already printed.
Long runs (survey, verify): `python tools/run_logged.py --log L -- CMD` in the background, then ONE blocking
`python tools/run_logged.py --wait L`; never sleep-and-tail (a poll costs a turn).

## 6b. Hardware risk review (before every build the user tests)
Go through BRIEFING A1 "Simulator blind spots" item by item for what changed since the last
hardware round (DivMMC trap, interrupts inside hooks, raster/tearing, speed, emulator
differences); each item must be covered by a toolkit check or named in the hardware checklist.
Then the play checks on that build (docs/CHECKS.md): pace and flicker against the original, a look sheet
of each colour set, soak before the release; explain or fix each warning (games/<game>.md).
Ask the user to try CSpect first if a build changes memory layout or start-up.

## 7. Deliver
`<game>.nxc` + the `--nex` builds, builder, asm; a short results
table; a hardware checklist. Add the new profile (and signature if a new
engine) to docs/profiles/, games/<game>.md, and the evidence record docs/records/<game>.json
(`tools/mkrecord.py` writes it; spec and fields: its docstring; docs/techniques/STANDARD.md 3), then
`python -m nexclash.records views`. `python -m nexclash.records deps <game>` lists its dependencies;
the one full verification (6a) stamps it. Canary: CLAUDE.md (docs do not trigger it).
A recording's `"played_by"`: machine / unconfirmed (absent = a person; records.py grade). Machine-played is
first-round evidence; on complications `python -m nexclash.records defer <game> --reason ..`. Pokes: memory
changed from outside (trainer, lives byte); cheats: the game's own, used in play.
No .nxc from `auto`, or options on the loader's menu: docs/NXC_PATCHES.md.
Send with the sprite build: the colour sheets (docs/COLOURS.md "What to send") and the hardware
checklist, so the user tests and paints in the same pass.

# Stage 4 - Hardware and colour rounds
- Collect the user's whole list per round (above); 6b before every build the user tests.
- Enhanced set: the painter first (docs/COLOURS.md PAINTER), blocks only if asked. A painted sheet:
  `recolour` (seconds, no rebuild); as the build default: rebuild + verify + stamp (COLOURS.md).
- A fix: stage 2 rules (quick runs), then the full verification again as in 6a.
- A figure or screen the first recording never showed: its own question to the user (CLAUDE.md).

# Stage 5 - Close (the session that finishes the game, or a round)
CLAUDE.md "End of every stage" (games/<game>.md, the record + `records views`, the learning loop,
doccheck; then `contribute`, or the maintainers' PR).
