# <game> (<48K|128K>, <what the game is, 5-10 words>)
<!-- Copy to games/<game>.md at stage A0, replace every <...>, keep the section names and line forms (each explained: docs/NOTES_LINES.md).
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Lessons: tag first, then failed: / worked: / process: (docs/LEARNING_CAPTURE.md); retries logged with design-change or wrong-hook-site need a "## Design changes" section. A trouble line (retries, environment, hand-rolled, failed:) tagged local / repair gives facts: [local: at <tool or step>; cost <attempts, runs or minutes>; what went wrong] (LEARNING_CAPTURE 2b). Delete this comment. -->

## Next session
Stage: <stage done, what is open>. Inputs: <file names, sha256 first 12, recording frames>. Start with: <next step>.

## Snapshot and start (0b)
<machine, PC, IM, SP, border; plain-.nex boot line from the survey. Best start: where the tape finishes loading (`python -m nexclash.tape2snap`), of the version most files share, when every patched place holds the same bytes there: more players' files then fit; else say why not>

## Suitability and coverage (stage 0)
<moving figures yes / unclear / no; GATE line; copy the `- Open call` and `- Machine-played calls` lines the A0 check prints; the A0 check fills them>
- Open call <site> -> <target>: <level from the A0 check output>. <what it draws>. Disposition: <not yet (stage B1) | entry | own-site | fallback: evidence>
- Machine-played calls: <count and recording, as the A0 check prints it>
- Later parts: <held | served: how | none: evidence; the A0 check fills it where it can (python -m nexclash.laterparts)>
- Gameplay reached: <yes | no | unknown, what the survey's pictures show | a person's recording, not asked>
- Decision: <suitable | not suitable: why | needs a recording: what>

## Observations (basis; scope: this recording)
- observed: <routine addresses, what each writes, pacing, from the survey>
- inferred: <follows but not measured>
- unknown: <left open by the survey>

## Patch plan (STANDARD 4-5)
- Routine <0xADDR>: <one role of docs/stages/A1.md step 2: figure plotter | screen copier | erase | ...>. Evidence: <0xADDR> <the instruction there that writes the screen; one line per routine the design relies on>
- Chosen: <card id> (<predicate facts>). Rejected: <card id> (<reason>).
- See-through effect: <yes | no: what the original shows over scenery; start from the line the survey prints>
- Player colour: <game ink N, bright B: evidence | game by level: evidence | judged white, dark white, black or muted COLOUR: evidence that the original gives none | chosen ink N, bright B: who, YYYY-MM-DD, "their words" | none: why no player figure>
- Player figure: <frame N, X0,Y0-X1,Y1: evidence that it is the player (the box fits it; for the colour sheet) | not told: why>
- Figure outline: <mask | shape | none: evidence; its colour: the play area's main background colour>
- Clean scenery: <possible | not>: <kind of scenery; what decides it; possible: layer, pages, writers to hook (card patch.clean-scenery)>
- New feature: <none | what the build does and the original does not, option or not, up to 60 characters for the player; one line each, the .nxc shows it>
- Figure mask: <none | NAME frame N|all X0,Y0-X1,Y1 hole|body: evidence; one line per hole or part to settle>
- Blitter evaluation: <used | not used because ...> (docs/DDMA.md).
- Ask 1 (a borrowed picture: one kind drawn with another's, or one record's given to another): not yet (stage A1)
- Ask 2 (a figure hidden by its paper colour, or parts of it drawn in the paper): not yet (stage A1)
- Ask 3 (ROM bytes used as pictures or noise): not yet (stage A1)
- Ask 4 (a second painter of the screen, or of a second screen): not yet (stage A1)
- Ask 5 (scenery that hides figures): not yet (stage A1)
- Ask 6 (the view copied twice with nothing drawn between): not yet (stage A1)
<!-- A1 answers each Ask `no: <an address 0x.... and what you saw there>` or `yes: <the address and what the design does about it>`, and each CANNOT SAY of the design
check `- Design check STEP: <an address 0x.... and what you saw there>`. B1 and B2 add their lines here, each with its form in docs/NOTES_LINES.md: first `- Figure plotters: 0xA-0xB: ...` (all code that draws or erases figures on the game's own
screen) and `- Drawn over figures: 0xA-0xB: ...` for the window gate; then the pace (`- Pace start:`, `- Pace pass:`), the memory and the look. -->

## Lessons
- [none: <why no approach failed this stage>] failed: <or one line per failure: tried, how it failed, evidence, cost, earlier warning sign; tag card X §Did not work when>
- [none: <why nothing new worked>] worked: <or one line per success: what, evidence, when it applies and when not>

## Friction
- reuse: [none: <what could be reused>]
- retries: [none: <what stopped the run (python tools/stoplog.py RUNFOLDER): [local: why] the game's own, [repair: what the toolkit should fix] its own; --retries N --cause C at stage_close>]
- environment: [none: <git / harness / network workaround>]
- hand-rolled: [none: <missing command done by hand; disassembly recipe: docs/BRIEFING.md "SkoolKit Disassembler">]
- scratch: [none: <scratch scripts: kept in tools/probes/ or dropped>]

## Technique use
- [none: <no card or probe used this stage; or instead of this whole line `card.id: used | helped`; `no help: why` and `corrected: what` need a failed: lesson tagged with the card>]

## Lesson use
- [none: <no shared lesson read; or `lesson.<id>: used | helped | no help: why`>]

## Stage log
