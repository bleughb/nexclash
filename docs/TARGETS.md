# Target list: which games are next (500 titles)

Data: `docs/targets.csv`, one row per game of the target list (500 titles, ZXDB ids). Titles and ids are leads;
a game counts as converted only when its bytes were proved equal to an existing record's inputs.
The same 500 in rating order, with the published patches and the file to process for each: [TOP500.md](TOP500.md).

| Column | Meaning |
|---|---|
| title, zxdb_id, machine | the game (machine blank where not yet known) |
| status | `converted` (byte-proved match to a game in games/, 85), `ready, human recording` (316), `ready, machine recording` (84), `blocked` (15) |
| status_note | machine rows: first-round recording, below a human playthrough (a human recording may be needed); blocked rows: the reason; three rows are editions of a converted game and stay ready |
| multiload_class | tape structure: single-load, level-overlay, independent-parts, no-tape, unknown (blank = not classified) |
| difficulty | stage-2 difficulty 1-5 (PLAYBOOK stage 1); blank = no design notes yet |
| worth | worth converting: yes, unsure, no; worth_reason says why |
| drawing_model, risks | how the original draws, and the main open risks, in a few words |

Notes exist for about 370 games (stage 0/1 intake and design only; nothing converted). A game with worth `no`
(text, menus, cell-level colour, no moving figures) is a candidate to skip, not a ruling. Difficulty 5 = no technique
card fits or the owner would likely skip it. Counts above are as of 2026-12-12; edit the CSV.
