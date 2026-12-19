# Two ways to run the stages: single and bulk

The stage runner (`tools/runner.py`) runs each game in its own runner folder. The folder's mode decides who answers the two
design stops.

| | single (the default) | bulk |
|---|---|---|
| A1 design | the user's `- Approved: YYYY-MM-DD, <words>` line for this game | the owner's standing answers file; anything it does not cover parks the game |
| B2 look | the user's `- Look: YYYY-MM-DD, <words>` line | automatic picture checks; a pass is "look owed", a fail parks |
| hand-in (B3), merge | as before | refused while the look is owed |

A game's own `Approved:` or `Look:` line always wins, in either mode.

## Commands

    python tools/runner.py -d FOLDER mode bulk --answers ANSWERS.md     (after init; journaled with the file's sha256)
    python tools/runner.py -d FOLDER mode single                        (back to the default)
    python tools/runner.py batch-report FOLDER1 FOLDER2 ... -o OUTDIR    (or a folder holding runner folders)

`check` exits 4 when a bulk game parks on a question (not a fail, no attempt spent); the question is in FOLDER/QUESTIONS.md.
The owner answers it; then `unpark --reason ... --user-words "..."`, or a dated `Approved:` / `Look:` line in the notes.

## The standing answers file

Written by the owner, in their words, dated. The runner never writes or changes it; when it changes, run `mode bulk` again.

    - Standing answers: 2026-12-19, <words, read as an A1 answer: "defaults", or "defaults, change 4 to ...">
    - Effects: <bullets, explosions, beams: what to do>
    - See-through: <solid or see-through>
    - Outlines: <no | yes, ...>              (no line: no outline pixels allowed)
    - Colour differs: <a figure whose data colour differs from its on-screen colour>
    - Colour none: <a figure with no colour of its own>
    - Unconvertible: <what the hooks cannot convert>
    - Pace threshold: 0.90                  (the least converted / original pass ratio; default 0.90)

A key with no line has no standing answer: a game that needs it parks.

## What the game's notes need in bulk mode (A1)

The Patch plan names the "always ask" items of A1 step 3 this game has: `- Design asks: none`, or e.g.
`- Design asks: effects, see-through, other: <text>`. A1 parks when an item has no standing answer, for any `other:` text, for any
`- Question: <text>` line, when the Observations or the plan mention bullets, explosions, beams, outlines or see-through figures
that `Design asks` leaves out, and for a `- Default N: not covered` line. A pass writes
`- Approved by standing answers of DATE (sha256 ...): <words>` in place of the template's `Approved:` line; it is never an
`Approved:` line of the user.

## The bulk look (B2)

The plain build (or the original snapshot) and the sprite build run the same frames with the same keys (the pace report's
start and held keys, not the recording) in the toolkit's simulator; four moments are compared. It parks when: an after colour
is not a Spectrum colour the before picture of that moment shows; a figure has outline pixels the answers did not ask for; the
rooms differ or change at other moments; the pace ratio is below the threshold or was not measured; no sprite was ever shown.
A pass adds `- Look owed: DATE, ...` to the notes. The pictures (FOLDER/look/bulk_m*_before.png, _after.png, _flip.gif) wait
for the owner's batch look; `batch-report` writes `batch_report.md` (stage, result, reason, pace, cost from the journal and
docs/kb/cost) and `batch_gallery.html` (every pair). No budget caps; the runner launches no agents.
