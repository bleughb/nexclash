# <game> (<48K|128K>, <what the game is, 5-10 words>)
<!-- Copy to games/<game>.md at stage 0, replace every <...>, keep the section names and line forms.
`python tools/stage_close.py --dry-run <game>` lists what still breaks the format rules. Delete this comment. -->

## Next session
Stage: <stage done, what is open>. Inputs: <file names, sha256 first 12, recording frames>. Start with: <next step>.

## Snapshot and start (0b)
<machine, PC, IM, SP, border; plain-.nex boot line from the survey>

## Suitability and coverage (stage 0)
<moving figures yes / unclear / no; GATE line; unreached callers>

## Observations (basis; scope: this recording)
- observed: <routine addresses, what each writes, pacing, from the survey>
- inferred: <follows but not measured>
- unknown: <left open by the survey>

## Patch plan (STANDARD 4-5)
- Chosen: <card id> (<predicate facts>). Rejected: <card id> (<reason>).

## Lessons
- [none: <why this stage found nothing reusable; or one line per finding, each starting with its tag>]
- [local: <reason true of this game only>] <finding>; other tags: card, doc, tool, backlog, probe, kb, deferred (docs/LEARNING.md 3)

## Friction
- reuse: [none: <what could be reused>]
- retries: [none: <attempts lost to a toolkit mistake; then --retries N --cause C at stage_close>]
- environment: [none: <git / harness / network workaround>]
- hand-rolled: [none: <missing command done by hand; disassembly recipe: docs/BRIEFING.md "SkoolKit Disassembler">]
- scratch: [none: <scratch scripts: kept in tools/probes/ or dropped>]

## Technique use
- patch.scratch-redirect: no help: <why; or used | helped | corrected: what>

## Lesson use
- [none: <no shared lesson read; or `lesson.<id>: used | helped | no help: why`>]

## Stage log
