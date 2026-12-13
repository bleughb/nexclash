# Maintainers (Dean and sessions with push access to bleughb/nexclash)

Read this for: a maintainer's game session at stage 3 or 5, merging a contribution, a release, lesson consolidation.

## Repos and setup
- SkoolKit 10.2 only (requirements.txt): a stamp names it.
- Clone bleughb/nexclash and bleughb/specnext side by side; a cloud session attaches both with push access first
  (LEARNINGS 2.6). specnext is large: sparse-checkout `reference/<game>`.
- New game inputs: the attached .z80 + .rzx -> specnext/reference/<game>/; no .z80 but a Fuse RZX ->
  its first snapshot is the .z80 (`nexclash.py rzx extract`; LEARNINGS 2.4).

## Commit, PR and the reference files
- Commit on a branch, push, open a PR (what changed + verification). GitHub API details: LEARNINGS 2.6.
- A new game's files go in specnext/reference/<game>/ (snapshot, recordings, the built <game>.nex +
  <game>_sprites.nex, both colour sheets + the painting sheet's _layout.json; painted colours json: the record's data
  list; a tape-set game: its start state and every tape in inputs.tapes), listed in reference/README.md (grep for the
  game's heading). specnext is public (checked 2026-11-05).
- Every PR runs .github/workflows/checks.yml (lint, learncheck, doccheck, DMA, workflow checks, `records views --check`; no
  game data); keep "checks / doccheck" a required status check on main.
- Before the merge: `selftest.py --affected --verify --stamp` in a separate worktree (LEARNINGS 2.6): rebuilds what the
  change reached, replays the canaries. Maintainers only.
- `selftest.py --affected` and `--full` run `--dispatch-check` (~25 s) first when the reference folder is present, and
  end failed, nothing stamped, on a problem: engine and `via` must be the stamps', no snapshot taken by two rows
  outside DISPATCH_OVERLAPS. `--adopt-dispatch` restamps `via`.

## Checks only maintainers run
- Canaries: records marked "canary": 1 / 2 (1 = Chuckie Egg rebuilt, MD5s, ~1 s; 2 = Midnight Resistance + a
  300-frame verify, ~2 min: TOOL CHAIN or Chuckie Egg at fault). Keep both current.
- Rainbow Islands (both engines) and Everyone's a Wally (frozen) are EXCLUDED from every automatic check (record
  "excluded"; Dean 2026-10: too slow, reworked / superseded): never re-verify them unless asked; `--game rainbow` runs one.
- `--affected` finds every game a change reaches (docs/records keep each game's dependency hashes) and rebuilds
  those: same MD5s keep the stamp. Replays only as records.py says (other outputs / recordings / verify recipe,
  VERIFIER_FAULTS, CANARIES); `--full` = all.
- Without push access selftest.py probes `git push --dry-run` once and refuses --affected / --full / release runs /
  --game on an existing game with exit 3 (NEXCLASH_MAINTAINER=1 only for maintainers offline): those take hours.

## A contribution arrived
Intake order, from a clean checkout/worktree (hashes and baselines are checked before a branch is made; a changed
baseline needs a PR; legacy replacement archives must be regenerated):
1. `python tools/merge_knowledge.py BUNDLE.zip` (stopped game, text only) or
   `python tools/merge_contribution.py nexclash_contribution_<GAME>.zip` (branch + file list; "Needs a maintainer
   decision" names shared files, as `runner.py ownfiles --slug G --base REF` does). Review against CLAUDE.md.
2. `python tools/import_reference.py PACK_reference.zip --into <specnext>/reference`, then `--apply` (the private
   second zip, checked against the record; never commits: commit it in specnext).
3. Per game: `selftest.py --game <game> --verify --stamp`, then `--affected --verify --stamp`; PR; merge. No pack,
   not verified. Failed command logs: the path selftest prints.
Two PRs that add records conflict in the generated views: never hand-merge one; take either side, run
`python -m nexclash.records views`, commit (no bot).
Plain-diff contributions and re-deriving their MD5s: LEARNINGS 2.6 (last two items).

## Release
Package binary exceptions are exact paths + SHA256 in tools/package_assets.json (documented owner artwork only);
changing one needs provenance review. Snapshots/builds remain rejected. Bump VERSION, merge, then publish a release
with tag v<VERSION> in the GitHub UI: the release workflow checks VERSION against the tag, builds and smoke-tests the
zip, and attaches it. Missing zip: Actions -> release -> Run workflow with the tag. Old tags (v0.1.5) fail the strict
check; keep their assets, publish fixes under a new tag. Before a release `python selftest.py --stamp` (every game
rebuilt + the re-verifications due) must PASS.

## Lesson consolidation (old notes; new lessons are dispositioned at once, docs/LEARNING.md)
Since 2026-10-27 every stage dispositions its own lessons (card / doc / tool / backlog / probe / local / deferred;
learncheck checks them). Left for maintainers:
- Review card changes in each PR: an incorrect card steers future implementations.
- Promote a candidate card to `active` only with scoped local evidence (a record `pass` result) and count
  cross-game validation in DISTINCT games (`--usage` "games N"); a probe to a shared command when a second game uses it.
- `python tools/learncheck.py --usage`: cards that never help or keep being corrected -> revise or deprecate.
- Old games still with "## Lesson candidates": migrated when the game is next touched (learncheck fails a changed
  file that still has them). A lesson seen in 2+ games goes into LEARNINGS / BRIEFING, merged into the existing
  line on the same subject (grep first), never beside it.
- `python tools/knowledge.py recurring`: terms the [local] lessons of 3+ games share; sweep the real ones into
  docs/kb/lessons/ (`[kb lesson.<id>]`). Also `gate`, `promote`, `duplicates`, `stale` (its docstring).
- `python tools/knowledge.py coverage` / `eval`: what is recorded as data (docs/risks.json) and whether precedents
  predict the cards used; `export` writes JSON lines.
Then `python tools/doccheck.py` must report every file within its budget.
