# The learning loop (every stage; CLAUDE.md "End of every stage")

**At each stage, incorporate or disposition reusable learning and keep the record consistent.**
`python tools/learncheck.py` (doccheck, PR CI) checks structure; the session checks substance.
Capture lessons and reusable scripts before the container disappears. Failures and successes, retries, the kb entry,
hand-overs, held games, batch findings: docs/LEARNING_CAPTURE.md (games after its cut-off).

## 1. Source refresh and verification freeze
Git: refresh before development or final verification, with a clean tree and no verification running.
Read Next session first; do not merge at every stage.
`git fetch origin main`; review incoming log, diff, changed cards and docs; `git merge origin/main`.
`python -m nexclash.records deps <game>` says what the game's stamp depends on: a merge that touches
none of those files (docs, cards) invalidates nothing. If the merge must wait, say in the Stage log line why and
which main commit the session's knowledge is from.
Freeze source and dependencies from the stamping run through delivery; record source commit, output
hashes and stamp in the handoff. A merge/fix changing them supersedes the proof: records plan, rerun
the affected verification. Package users keep the whole modified package and manifest; no Git commands.

## 2. Capture (as you go)
games/<game>.md "## Lessons": one bullet per finding - a new fact, a failed approach, a probe that
worked, a coverage limit - in one or two lines (observation, evidence, limit), starting with its
disposition tag. Mark observed / inferred / demonstrated. Only "- " bullets (continuation lines
indented) count; any other line in the section fails. A stage with
no reusable finding says so: `- [none: <why>]`. A script that answered another game's question goes to tools/probes/ (README) the same day.

## 2b. Friction sweep (stage end; learncheck)
games/<game>.md "## Friction": five bullets, each `- <key>: [tag] <answer>` (tags as below,
`[none: why]` allowed): `reuse` (written from scratch, reusable elsewhere?), `retries` (a
toolkit / verifier mistake costing more than one attempt; the count and `--cause` go to stage_close, `knowledge.py cost`), `environment` (a git / harness /
network workaround), `hand-rolled` (a missing command done by hand), `scratch` (scratchpad
scripts: each kept in tools/probes/ or dropped, why). Toolkit lessons count too.
A `[local]` lesson naming shared code (simpool, rzx, z80tonex, ...) fails: it is tool / doc / backlog / kb.

## 3. Dispositions (one or more per lesson, each must resolve)
| Tag | Meaning | learncheck checks |
|---|---|---|
| `[card <id> §<section>]` | incorporated into a technique card (amended, or a new candidate) | card id, section heading |
| `[doc BRIEFING A1]` / `[doc docs/<X>.md §Heading]` / `[doc CLAUDE.md §Heading]` | a platform / toolkit fact in a shared doc | section resolves |
| `[tool <ref>]` | implemented in shared code now | `nexclash.py <cmd>`, `nexclash.<module>`, `<module>.<function>` or a path resolves |
| `[backlog C2 #N]` | a shared capability requested, not built | BRIEFING C2 item exists |
| `[kb lesson.<id>: note]` | cross-game, no card / doc has room: docs/kb/lessons/ (tools/templates/lesson.json; a game more: `knowledge.py evidence`) | id exists |
| `[probe tools/probes/<x>.py]` | kept as a reproducible probe | file, README row, docstring fields |
| `[local: <reason>]` | true for this game only | a reason |
| `[deferred C2 #N\|Open: reconsider when <condition>]` | unresolved; evidence kept there | target exists, a condition |
| `[none: <why>]` | this stage found nothing reusable (stated, not skipped) | a reason |

Docs and cards change at once (nothing rebuilds). Executable changes keep their gates: a probe first,
tested in `selftest --tools`; a shared command when a second game uses it (tools/probes/README.md);
shared runtime code: `selftest --canary`, the maintainers' `--affected`.
`[local: ...]` is for what no other game can meet.

## 4. Cards (docs/techniques/STANDARD.md)
New/revised cards: schema 4; candidates need a source (`examples` or `sources`), `**Assumptions.**`
and `**Validation gap.**`. `active` needs a record's scoped `pass` result for its application.
Explain changes in the PR; regenerate with `python tools/techindex.py`.

## 5. Technique use
games/<game>.md "## Technique use": one line per card or probe consulted,
`- <card id | tools/probes/<x>.py>: used | helped | no help: <why> | corrected: <what>`; "## Lesson use":
the same per shared lesson read (`- lesson.<id>: ...` or `- [none: <why>]`; helped / no help rank it).
`python tools/learncheck.py --usage` counts distinct games apart from uses. Repeated use in one
game is not cross-game validation. Revise/deprecate cards that never help or need repeated correction.

## 6. Scope
Enforced on files with "## Lessons" and records' game notes changed against origin/main: require
Lessons + Technique use + Lesson use and a new/changed lesson (or `[none: <why>]`). Changed "## Lesson candidates"
must migrate; untouched old files stay as they are. Under CI a missing merge base fails.
New engine records need `feasibility`: copy tools/templates/feasibility.json as that field, replace
its examples. Pacing and dependency entries link repo-relative files or HTTP(S) evidence, with
coverage and results; either may instead be `{"not_applicable": "reason"}`. Include the decision
and next experiment's success criterion. learncheck checks structure and local files
only. Old records are exempt unless opted in; new records reusing a baseline
engine without new own_modules keep the fast path. In packages without Git, provide this manually.

## 7. Record reconciliation
The record's `techniques` lists every card the build applies (application, target, `owns`) and its
`results` what was proven (status, scope, evidence); the `Techniques:` line in games/<game>.md
names the same ids (techindex checks the match). Update both when the build changes.
