# Batch review of `[local]` trouble lines (before a release; one reviewer for about 20 games)

A game's agent records facts; `[local]` is only its suggestion. You decide, from the sheet alone.

Maintainer: `python tools/knowledge.py review --games a,b | --since REF | --notes FILE ... -o SHEET`
(`--notes` takes notes not yet on main). It lists the trouble lines tagged local / none that name toolkit code
with a fault, repeat across games (`G1`, `G2`, ... in "why"), say something passed that should not have
(`passed-wrong`, any tag), or were sampled. A cut text names the notes and line that hold it whole.

Reviewer: fill the last column, verdict, of each row; leave the other columns as they are.

| Verdict | When |
|---|---|
| `local` | only this game can meet it: its data, rules or a slip in its own engine that no shared check or helper could have stopped or said sooner; or the refusal named its own cure |
| `repair: <what to fix>` | a tool misled, stopped late, passed a fault, refused a right thing or was missing; say what the toolkit should do, 4 words or more, no game name |
| `done in <tool or file>` | cured already: name the path or command (words after it are kept) |
| `being fixed` | under way elsewhere: the tag stays |
| `duplicate of <id>` | the same request as another row |

- Judge the trouble, not the game: "only this game has this room" is local; "the check could not say which room"
  is a repair. A script written by hand in 2+ games is a repair (a shared command), and so is a form stop many met.
- Unsure: `local`, unless the next game would pay the same cost.
- A sampled row that is a repair: say so in your reply (the sheet's rules miss a kind).
- A fault that could be in a RELEASED game: first line of your reply, `RELEASED GAMES AT RISK: <what>`.

Maintainer: `python tools/knowledge.py review --apply SHEET` (`--dry-run` first) changes the tags in the notes
it can reach and prints the rest; `python tools/knowledge.py repairs` lists them grouped, most games first.
