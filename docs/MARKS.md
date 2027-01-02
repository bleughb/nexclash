# Check marks, the beta release and the rule flags

For whoever releases a game or brings it to the next mark: after B2, after a test on a real machine, after a repair.

## The marks
Each game shows one check mark (owner, 2026-12-21):

| Mark | Earned by |
|---|---|
| **alpha** | `tools/alphacheck.py` alone: it starts, it plays, the main figures have their own colours (below) |
| **beta** | briefly played by machine and automatically tested on more than one emulator of the Next's hardware, up to B2, not B3; no person yet |
| **bronze** | a brief test by a person (who, date) |
| **silver** | a whole-recording replay passed, B3 (frames, how far the recording reaches; "no finish proof" when the record has none) |
| **gold** | a person played it 100% (who, date, machine); only from the owner's own words, through `set` |

The record field `mark` keeps a version
history (version, date, build checksum, what changed, the mark that version earned and its evidence); the game shows the
highest mark any version earned, with that version ("bronze (earned on v1.0)"). A build is its .nex MD5: another build under
the same version number is a new entry that inherits nothing, and the shown mark says "an earlier build" until that one
earns it. A new release carries the mark forward and does not restart at beta. It drops only on a **proven regression**: a fault in a newer release than the marked one, shown by a
failing check or a dated owner or player report (`demote --proof`); then beta, with the proof, until a release with the fix
is rechecked (a B3 pass, or `set`). A human mark (bronze, gold) never drops; the fault is listed with it. The field is written by `tools/marks.py` (`set`, `derive`, `version`, `demote`,
`history`, `list`, `labels`) and by the runner (a B2 pass: that version earns beta; a B3 pass: silver), never by hand; it
changes no digest. STATUS.md (column Mark), `docs/profiles/verified.json`, the `mark:` labels and the INF1 `mark=` line of
the `.nxc` that `patch` writes show the shown mark.

## The beta release
Since 2026-12-21 a game's default release is **beta**, after B2: the stage close with its lessons (docs/LEARNING.md 3),
the game PR on nexclash with its specnext files (before the push: main merged in, then `python tools/prepush.py`
must PASS; it runs every CI step), and the `mark: beta` label (`python tools/marks.py release SLUG --beta
--pr N --apply`; a B2 pass prints the line). B3 is optional: the upgrade to silver, gated on the owner's look, run later in
bulk. It merges when the exact default build passes on at least two emulators (owner, 2026-12-23: "TESTS ON 2 or 3 emulators is good enough
for merge"); it does not wait for B3 or a board. `python tools/marks.py labels [--apply]` puts each game's mark label on its merged PR (`add-SLUG` branches).

## Alpha
Below beta (owner, 2026-12-31): "It starts, it plays, and the main figures have their own colours. Nobody has checked it
properly." Made for a person with little to spend: `runner.py init --grade alpha`, three short stages, one command that checks it
(`python tools/alphacheck.py -d FOLDER`, a few minutes: its items are the list of what an alpha must do). Only that command gives
the mark. What an alpha is let off is one table, `nexclash/alpha.py` OPEN, and every check that lets it through prints it as "open for
beta". The player sees `[ALPHA]` before the title and "EXPERIMENTAL - LIKELY BUGGY" first in the description; its PR has the red label
`mark: alpha` (`marks.py release SLUG --alpha --pr N --apply` prints what it must say). It never replaces a beta or better. After six months
without a new version the lists say "looking for someone": anyone may take it on. `runner.py -d FOLDER grade beta` goes on to beta: every
check of B1 and B2, none left out; its B2 pass takes all of this away.

## Rule flags
Owner, 2026-12-22: "this needs to scale for 100's of games, so, flags are needed". A later default never
rebuilds a game by itself. `tools/build_rules.json` lists the defaults that change builds, one line each (id, date, text,
`shown_by`: the check that shows it): a new default is one new line. A B2 pass stamps `mark.rules` with the ids its run
showed met, the build MD5 and the date; the others in force carry a reason: `not_met` (a build from before the flat 0.96, a declared
exception), `na` (a route with no sprites) or `not_judged` (no check looked: never met). No stamp, or one for another build,
is built under no rules (`marks.py stamp SLUG --run FOLDER` stamps a build from its B2 run). `marks.py release SLUG --beta`
takes only a build that passed B2 (its stamp, the runner's own mark entry, or a board pass of it), writes only with `--apply`, and
prints what the PR and the release text must say: PACE BELOW MINIMUM, not met, not judged, what the look could not judge.
`marks.py board SLUG --board KS3 --result pass|fail` records a board result tied to the tested .nex MD5 (the default build;
`--output enhanced` a variant, `--build MD5` an earlier one). A pass earns bronze for the version that holds that MD5, else
nothing. Each board and output counts by itself: its latest result stands, and any fail shows BOARD FAIL beside the mark
until the same build passes on that board. `marks.py flags [--behind] [--rule ID] [--slow] [--board] [--limit N]` reads only
the records: RULES BEHIND (ids not shown met; bulk takes them in batches), PACE BELOW MINIMUM (`--slow`), HW PASS, NEEDS
BOARD TEST (rebuilt since: the owner's list), BOARD FAIL, HW UNTIED (a hardware note with no MD5). Flags only report.
doccheck accepts a game without the paint names, or whose `- Default 4:` line truly reads the screen, only while a board
pass tested exactly the recorded build from the present source (`built_from`, by mkrecord): another output or a changed game
file ends it (rebuilt to the same MD5s: record the result again); a later fail refuses a new game, and warns for one on main. It is listed as
RULES BEHIND.
