# Two ways to run the stages: single and bulk

For whoever runs many games in a row with the owner's answers written down beforehand. One game at a time needs nothing of this page: single is the
default. What both modes share stands in docs/NOTES_LINES.md (the notes lines), docs/LOOK.md, docs/PACE.md, docs/DIVERGENCE.md and docs/MARKS.md.

The stage runner (`tools/runner.py`) runs each game in its own runner folder. The folder's mode decides who answers the two design stops:

| | single (the default) | bulk |
|---|---|---|
| A1 design | the user's `- Approved: YYYY-MM-DD, <words>` line for this game | the owner's standing answers file; anything it does not cover parks the game |
| B2 look | the user's `- Look: YYYY-MM-DD, pass: <words>` line; `fail: <words>` is a fix, and the new build is asked about again | judged by the agent (the checklist a-h of docs/LOOK.md); a failing item is a counted fault the run fixes, never a park; a pass is `- Look: agent-judged ...` and "look owed" |
| B3 (hand-in or stamp) | as its page says | B3 waits (exit 5) for the owner's own `- Look:` line; `fail:` sends the run back to B2 |

The same in both: the pace (0.96 at least, else the run makes the hooks faster itself, docs/PACE.md), the frame interrupts, and the merge of the beta
(docs/MARKS.md).

A game's own `Approved:` or `Look:` line always wins, in either mode. A `Look:` answer with no `pass:` or `fail:` is not counted, and is no
pass: ask the user "pass or fail?" (also for praise with a complaint in it), never decide for them.

## Commands

    python tools/runner.py -d FOLDER mode bulk --answers ANSWERS.md     (after init; journaled with the file's sha256)
    python tools/runner.py -d FOLDER mode single                        (back to the default)
    python tools/runner.py batch-report FOLDER1 FOLDER2 ... -o OUTDIR    (or a folder holding runner folders)

`check` exits 4 when a bulk game parks on a question (not a fail, no attempt spent); the question is in FOLDER/QUESTIONS.md.
The owner answers it; then `unpark --reason ... --user-words "..."`, or a dated `Approved:` / `Look:` line in the notes. Every NEEDS HUMAN stop
(exit 2, e.g. A0 asking for keys) is written there too; its exit code is unchanged.
A stage that passed wrongly (e.g. on a stale build) runs again after `back --to STAGE --reason "..."` (journaled; never
by editing RUN.json). B2 step 0 (merge origin/main) cannot run offline: skip it, say so in RESUME.md; B3 does it.
The runner launches no agents and spends nothing, so it has no budget caps: whoever drives it keeps its own limits.

**Attempts** (both modes). Two counted failures at one stage, or one failing line twice, park the game; only the owner's words reset the count
(`unpark`). One exception (owner, 2026-12-23), once a game: a MERGED toolkit fix proves that the checker, not the game, failed a
counted check. `giveback --pr N --proof "<what was run, what it says now>"` gives that one check back; the runner refuses it
unless this checkout holds the merged fix and FOLDER/out the very build that failed, which now passes. Tell the owner each time.

**A game designed before `design.json` existed** cannot pass A1's design check, and A1 is not faked for it: a maintainer starts its run at B1
(`init SLUG --path maintainer --start B1 --adopt`, then `mode bulk --answers FILE`). RUN.json then shows no A1 pass, and none may be claimed: the notes'
Patch plan with its evidence and `Approved` line is the design's record. B2's look is then agent-judged as in any bulk run and the owner's look stays owed
(single mode asks a person). A game that starts at A0 has no such way round: there the design file is asked for.

## The standing answers file

Written by the owner, in their words, dated. The runner never writes or changes it; when it changes, run `mode bulk` again.

    - Standing answers: 2026-12-19, <words, read as an A1 answer: "defaults", or "defaults, change 4 to ...">
    - Effects: <bullets, explosions, beams: what to do>
    - Outlines: <yes, ...>                   (no line: the rule of docs/LOOK.md; `no`: the owner wants none)
    - Colour differs: <a figure whose data names another colour than the original shows: which fixed colour it gets>
    - Colour none: <a figure with no colour in its data: how its fixed colour is chosen, never from the cell>
    - Player colour: <e.g. bright yellow>  (only where the original gives none; no line: judged for the game, docs/LOOK.md; never parks)
    - Unconvertible: <what the hooks cannot convert>
    - Pace threshold: 0.96                  (the least converted / original pass ratio; 0.96 is the minimum and the default)
    - Controls: <e.g. the game's own keys>   (A0: no key the machine tried did anything; no question, its keys stand)
    - Conversion adds: <e.g. SD save, pause menu, speed option>   (A0: a "not suitable" Decision, no clash or no moving figure, is rewritten as a conversion)

A `See-through:` key is not read any more (since 2026-12-21: solid is the default, see-through a line of the game's own A1 notes). A key with no line has no
standing answer: a game that needs it parks (never for see-through, outlines or items: docs/LOOK.md answers).

## A1 in bulk mode

The Patch plan names the "always ask" items of A1 step 3 this game has: `- Design asks: none`, or e.g.
`- Design asks: effects, see-through, other: <text>`. A1 parks when
- an item has no standing answer, or there is any `other:` text or any `- Question: <text>` line;
- the Observations or the plan mention bullets, explosions or beams that neither `Design asks` nor a standing answer covers (not a negated one: "no
  bullets"; nor a card id or a `Rejected:` part);
- there is a `- Default N: not covered` line. Not on the route with no sprites (Defaults 1, 3 and 5 together, with 4) when the answers have `Conversion
  adds`; one or two of them park; nor a line written after A1 passed, as B2 asks.

A pass writes `- Approved by standing answers of DATE (sha256 ...): <words>` at the end of the Patch plan (or in place of an `Approved: <...>` line);
it is never an `Approved:` line of the user.

## The bulk look (B2)

The agent judges it, never the owner at that moment: docs/LOOK.md "In this order". The pace before it: docs/PACE.md. What no agent may decide waits as
"look owed" for the owner's batch look (`batch-report`).
