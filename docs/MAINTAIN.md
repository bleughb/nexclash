# Maintainers (Dean and sessions with push access to bleughb/nexclash)

Read this for: a maintainer's game session at stage 3 or 5 (PR, specnext files), merging a
contribution, a release, lesson consolidation. Contributors never need it.

## Repos and setup
- SkoolKit 10.2 only (requirements.txt): a stamp names it.
- Clone bleughb/nexclash and bleughb/specnext side by side; a cloud session attaches both with push
  access first (LEARNINGS 2.6). specnext is large: sparse-checkout `reference/<game>`.
- New game inputs: the attached .z80 + .rzx -> specnext/reference/<game>/; no .z80 but a Fuse RZX ->
  its first snapshot is the .z80 (`nexclash.py rzx extract`; LEARNINGS 2.4).

## Commit, PR and the reference files
- Commit on a branch, push, open a PR (message = what changed + verification). GitHub API details
  (no GraphQL, stacked PRs): LEARNINGS 2.6.
- A new game's files go in specnext/reference/<game>/ (snapshot, recordings, the
  built <game>.nex + <game>_sprites.nex, both colour sheets + the painting sheet's _layout.json; the
  colours json, once painted, goes in the record's data list; a tape-set game: its start state and every tape of
  every set in the record's inputs.tapes), listed in its reference/README.md
  (edit by grepping for the game's heading). specnext is public (checked 2026-11-05).
- Every PR runs .github/workflows/checks.yml (lint, learncheck, doccheck, DMA and workflow checks, `records views --check`; no game data); keep
  "checks / doccheck" a required status check on main (Settings -> Branches).
- Before the merge: `selftest.py --affected --verify --stamp` in a separate worktree (LEARNINGS 2.6) -
  rebuilds what the change reached, replays the canaries. Maintainers only.
- Before merging a game that adds an engine row, detector or sites table: `selftest.py --dispatch-check` (~25 s,
  reference folder): engine and `via` must be the stamps', no snapshot taken by two rows outside DISPATCH_OVERLAPS.
  Green = no dispatch rebuild of other games; `--adopt-dispatch` restamps `via`.

## Checks only maintainers run
- Canaries: the records marked "canary": 1 / 2 (stage 1 = Chuckie Egg rebuilt, MD5s, ~1 s; stage 2 =
  Midnight Resistance + a 300-frame verify, ~2 min: TOOL CHAIN or Chuckie Egg at fault). Keep both current.
- Rainbow Islands (both engines) and Everyone's a Wally (frozen) are EXCLUDED from every automatic
  check (record "excluded"; Dean, 2026-10-13 / 14: too slow, being reworked / superseded): never
  re-verify them unless asked; `--game rainbow` runs one explicitly.
- `--affected` finds every game a change reaches (docs/records keep the hashes of each game's
  dependencies) and rebuilds those: same MD5s keep the stamp. Replays only as records.py
  says: other outputs / recordings / verify recipe, VERIFIER_FAULTS, CANARIES; `--full` = all.
- Without push access (other people's sessions; Dean 2026-10-21) selftest.py probes `git push
  --dry-run` once and refuses --affected / --full / release runs / --game on an existing game with
  exit 3 (NEXCLASH_MAINTAINER=1 only for maintainers working offline). Why: they rebuild and
  re-verify every game a change reaches (hours): the maintainers' job.

## A contribution arrived
Start from a clean checkout/worktree. The importer checks every payload hash and original-file
baseline before creating a branch; changed baselines need a PR. Legacy replacement archives must
be regenerated. Failed command logs: the path selftest prints.
`python tools/merge_contribution.py nexclash_contribution_<GAME>.zip` (branch + file list), review
against CLAUDE.md's rules, put a copy of the game in specnext/reference/, then `selftest.py --game
<game> --verify --stamp` and `--affected --verify --stamp`; PR; merge. Plain-diff contributions and
re-deriving their MD5s: LEARNINGS 2.6 (last two items).

## Release
Package binary exceptions are exact paths + SHA256 in tools/package_assets.json (documented owner
artwork only); changing an exception needs provenance review. Snapshots/builds remain rejected.
Bump VERSION, merge, then publish a release with tag v<VERSION> in the GitHub UI: the release
workflow checks the committed VERSION against the tag, builds and smoke-tests the zip, and attaches it. Missing zip:
Actions -> release -> Run workflow with the tag. Old tags (v0.1.5) used a packaging-time
VERSION override and fail the strict check; keep their assets, publish fixes under a new tag. Before a release: `python selftest.py --stamp`
(every game rebuilt + the re-verifications due) must PASS.

## Lesson consolidation (old notes; new lessons are dispositioned at once, docs/LEARNING.md)
Since 2026-10-27 every stage dispositions its own lessons (card / doc / tool / backlog / probe /
local / deferred; learncheck checks them). What is left for maintainers:
- Review card changes in each PR: an incorrect card steers future implementations.
- Promote a candidate card to `active` only with scoped local evidence (a record `pass` result)
  and count cross-game validation in DISTINCT games (`--usage` "games N"), not in uses; a probe to a
  shared command when a second game uses it (tools/probes/README.md).
- `python tools/learncheck.py --usage`: cards that never help or keep being corrected -> revise or
  deprecate.
- Old games still with "## Lesson candidates": migrated when the game is next touched (learncheck
  fails a changed file that still has them). A lesson seen in two or more games goes into LEARNINGS
  / BRIEFING, merged into the existing line on the same subject (grep first), never beside it.
- `python tools/knowledge.py recurring`: terms the [local] lessons of 3+ games share; sweep the real ones into
  docs/kb/lessons/ (`[kb lesson.<id>]`). Also `gate`, `promote`, `duplicates`, `stale` (its docstring).
- `python tools/knowledge.py coverage` / `eval`: what is recorded as data (docs/risks.json) and whether
  precedents predict the cards used; `export` writes it as JSON lines.
Then `python tools/doccheck.py` must report every file within its budget.
