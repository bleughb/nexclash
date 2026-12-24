# Maintainers (Dean and sessions with push access to bleughb/nexclash)

Read this for: a maintainer's game session at stage 3 or 5, merging a contribution, a release, lesson consolidation.

## Repos and setup
- SkoolKit 10.2 only (requirements.txt): a stamp names it.
- Clone bleughb/nexclash and bleughb/specnext side by side; a cloud session attaches both with push access first
  (LEARNINGS 2.6). specnext is large: sparse-checkout `reference/<game>`.
- A Fuse RZX alone: its first snapshot is the .z80 (`nexclash.py rzx extract`).

## Commit, PR and the reference files
- Commit on a branch, push, open a PR (changes + verification). GitHub API: LEARNINGS 2.6.
- specnext/reference/<game>/ (public; reference/README.md lists it) gets the record's inputs as import_reference takes
  them: snapshot, colour sheets + _layout.json, a tape-set game's start state and tapes. No .rzx (local,
  $NEXCLASH_RECORDINGS/<game>/), no built .nex (old folders keep theirs).
- Merge rule: right before a merge merge main into the branch; merge only when that CI run
  is green. An older pass stays green; behind main is a merge-guard notice while GitHub's up-to-date setting is on
  (keep it). After an NXC release: `python -m nexclash.loopcheck parity --nxc DIR --write`.
- Before the merge: `selftest.py --affected --verify --stamp` in a separate worktree (LEARNINGS 2.6): rebuilds what the
  change reached, replays the canaries. Can be hours: `selftest.py --plan` first (games, why, minutes); a backlog of
  main's own changes is not the PR's (the PR: `--game` + `--dispatch-check`).
- `selftest.py --affected` and `--full` run `--dispatch-check` (~25 s) first when the reference folder is present; a
  problem ends them failed, nothing stamped: engine and `via` must be the stamps', no snapshot taken by two rows
  outside DISPATCH_OVERLAPS. `--adopt-dispatch` restamps `via`.

## Checks only maintainers run
- Canaries: records marked "canary" 1 / 2 (1 = Chuckie Egg rebuilt, MD5s, ~1 s; 2 = Midnight Resistance + a
  300-frame verify, ~2 min: TOOL CHAIN or Chuckie Egg at fault). Keep both current.
- Rainbow Islands (both engines) and Everyone's a Wally (frozen) are EXCLUDED from every automatic check (record
  "excluded"; Dean 2026-10: too slow, superseded): never re-verify unasked; `--game rainbow` runs one.
- `--affected` finds every game a change reaches (records keep each game's dependency hashes) and rebuilds those: same
  MD5s keep the stamp. Replays only per records.py (other outputs / recordings / verify recipe, VERIFIER_FAULTS,
  CANARIES); `--full` = all.
- Without push access selftest.py (`git push --dry-run`, once) refuses --affected / --full / release runs / --game on
  an existing game with exit 3 (NEXCLASH_MAINTAINER=1: maintainers offline): hours long.

## A contribution arrived
A zip is untrusted: use a throw-away clone, read `git diff` before running ANY python from the branch, run a new
engine first in a sandbox (that clone with no credentials: no git/gh token, SSH agent or cloud login; offline if you
can; delete it after). A changed baseline needs a PR.
1. `python tools/merge_contribution.py nexclash_contribution_<GAME>.zip [--branch NAME]`: checks all, then writes
   the files uncommitted on a new branch and prints these steps. Non-game files (tools/, .github/, shared code) are
   refused until read and named: `--allow-shared PATH`. Check against CLAUDE.md. A stopped game's text-only bundle:
   `tools/merge_knowledge.py BUNDLE.zip`, then `--apply`.
2. `python -m nexclash.records views` (the zip leaves the generated views out).
3. Second zip: `python tools/import_reference.py PACK_reference.zip --into <specnext>/reference --toolkit-zip FIRST.zip`,
   then `--apply` (.rzx go to $NEXCLASH_RECORDINGS; other types `--allow-type .EXT`).
4. `selftest.py --game <game> --verify --stamp` (no pack: not verified), then `--plan` (above).
5. Commit, push, PR; specnext PR for its files; merge. Same game also came as a PR: `git diff <pr-branch> -- <files>`,
   merge one, close the other with a link.
Two PRs adding records conflict in the views: never hand-merge; take either side, run step 2, commit.
Plain diffs, re-deriving MD5s: LEARNINGS 2.6 (last two).

## Release
Package binary exceptions are exact paths + SHA256 in tools/package_assets.json (documented owner artwork only);
changing one needs provenance review. Snapshots/builds stay rejected. Bump VERSION, merge, publish a release
with tag v<VERSION> in the GitHub UI: the release workflow checks VERSION against the tag, builds, smoke-tests and
attaches the zip. Missing zip: run the workflow with it. Old tags fail: use a new one. Speed: tools/speedtest.py. Before a release `python selftest.py --stamp` must PASS.
docs/unsupported_dumps.json: also `nxc.py reject`.

## Lesson consolidation (old notes; new lessons are dispositioned at once, docs/LEARNING.md)
Since 2026-10-27 each stage dispositions its own lessons (learncheck checks). Left for maintainers:
- Review card changes in each PR (a wrong card steers later work).
- Promote a candidate card to `active` only with scoped local evidence (a record `pass` result); count cross-game
  validation in DISTINCT games (`--usage` "games N"); a probe to a shared command when a second game uses it.
- `python tools/learncheck.py --usage`: cards that never help or keep being corrected: revise or deprecate.
- Old games with "## Lesson candidates": migrate when next touched (learncheck fails a changed file that has them). A
  lesson seen in 2+ games goes into LEARNINGS / BRIEFING, merged into the existing line on the same subject (grep
  first), never beside it.
- `python tools/knowledge.py recurring`: terms the [local] lessons of 3+ games share; sweep the real ones into
  docs/kb/lessons/ (`[kb lesson.<id>]`). Also `gate`, `promote`, `duplicates`, `stale` (its docstring).
- `python tools/knowledge.py coverage` / `eval` / `export`: data recorded (docs/risks.json), precedents vs cards used.
Then `python tools/doccheck.py` must pass.
