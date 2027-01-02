# Contributing a game

First time in a checkout: `python tools/depcheck.py --for build` lists what is missing with its licence, source and install command
(docs/DEPENDENCIES.md). Install only what it lists, and only with your say-so.

1. Record an RZX (docs/RECORDING_CHECKLIST.md), then start the stage runner (the same lines as AGENTS.md; FOLDER outside the checkout):
   `python tools/runner.py -d FOLDER init SLUG --snapshot MyGame.z80 --rzx MyGame.rzx`, then `next` and `check` for each stage
   (a maintainer with analysis done adds `--path maintainer --start B1`). Little time or few tokens? Add `--grade alpha`: three short
   stages, shown to players as EXPERIMENTAL, and anyone can take it on to a beta later (docs/MARKS.md). Do not walk docs/PLAYBOOK.md by hand.
   Per-stage briefs: `docs/stages/README.md` (a contributor ends at `contribute`, not a stamp).
   Many games at once: bulk mode (`runner.py -d FOLDER mode bulk --answers FILE`, standing answers instead of per-game stops; docs/BULK.md).
   Coming back to a game already begun: the same FOLDER, from the same toolkit folder (`next` says where that is; `move` takes the run to another).
   `python nexclash.py new MyGame.z80` only writes a first-look folder (plain `.nex`, what was found, a checklist); it is not the path.
   Another file type (a tape: `.tap` `.tzx` `.pzx` `.csw`; `.sp`, `.slt`, a `.zip`, a disk or cartridge image, a recording only, or a snapshot made on a +2A / +3 / Pentagon)? `init` takes it, and
   `python nexclash.py load FILE -o MyGame.z80` does the same step alone: it writes the start state and `MyGame.load.json` (exit 0 use it,
   3 look at it first, 1 refused with the reason, 2 name one game of an archive with `--member`). A state from another machine is taken
   only when a run shows it is a plain 128K one (`nexclash/foreign.py`); its timing was not the 128K's, and the text says so. The `.nxc`
   then fits the start state `load` wrote (the same file always gives the same one), not the file it came from.
   Disks (`.trd` `.scl` Hobeta `.fdi` `.udi` `.dsk` `.mgt` `.img` `.opd` `.mdr`): a snapshot saved on the disk, else the disk's own BASIC loader runs and
   gets its files by name; `--program` picks one of several. No disk ROM is needed. Refused by name: copy-protected layouts, a disk that
   starts from its own boot sector, +3DOS calls, a game's own sector code. A game that reads the disk as it is played ends with exit 3.
   Refused? Save a snapshot at its menu in an emulator; `load` that.
   A tape's or disk's state is first-round input only (`python -m nexclash.tape2snap`, its states and warnings are in the module's own help).
   `python -m nexclash.tapeclass TAPE [--machine 48|128]` reads the tape's blocks only (no emulation) and prints JSON plus one line:
   class single-load, level-overlay, independent-parts or unknown, with the reasons (data against RAM, CODE loads reusing one address
   range, BASIC programs). A lead for whether one snapshot can stand for the whole tape; never proof.
2. The last stage makes what you hand in: B3 (an alpha: AL) writes `MyGame.nxc` to `FOLDER/nxc/` and runs `contribute`, which puts the zips in
   FOLDER. Before B3 there is nothing to send. Without the runner, after `patch`:
   `python nexclash.py contribute MyGame --report MyGame_nexclash/MyGame_report.txt` (the report `patch` wrote, beside the snapshot).
   The zip holds only files the session added or changed in the toolkit (code, .asm, profile,
   docs), the nexclash report, and the matching `MyGame.nxc` and `MyGame.nxcr` from the report's folder. The .nxc is always part of a finished hand-back, and making it needs a C compiler or a zx0 binary
   (`python tools/depcheck.py --for build`). The playable patch
   needs the player's own copy of the game (loader and card setup: https://github.com/jattree/nxc).
   Game data (.z80/.rzx/.tap/... and the other snapshot, tape, disk, audio, archive and executable types) and the .nex files are refused,
   and so is any packed text file that holds embedded binary (a long run of hex, base64 or DB data, NUL bytes, text far larger than its
   kind; the file and offset are printed). Exclude it with `--exclude`, or name it in `NEXCLASH_ALLOW_CONTENT` (comma list of paths)
   when it really is toolkit text. `contribute` also refuses while git tracks or has staged a game file, and writes its zips
   outside the checkout (a folder beside it, printed; `-o` inside the checkout is refused). Notes and reports are scrubbed of
   private paths, e-mail addresses and tokens in the zip copy only; the run prints what it changed. Add files to git by name, never
   `git add -A` (game files are git-ignored, but do not rely on it).
   Changed anything outside your own engine (shared modules, shared
   docs)? Say so in the note. Without push access the only check of other games you run is the
   single canary, `python selftest.py --canary` (Chuckie Egg, if you have its reference files);
   selftest.py refuses `--affected`, `--full` and release runs for you (exit 3). The maintainers
   run those, which rebuild and re-verify every game a change reaches, before merging.
   **Knowledge:** every zip starts with `KNOWLEDGE.md`, one page made from your own files (what was converted and
   not covered, each lesson tagged failed / worked / process, retries and cost). `contribute` refuses a game whose
   `games/<game>.md` has no "## Lessons" bullet (nothing new: `- [none: why] failed: -`); it does not judge the text.
   Any game is welcome, one without colour clash too: it can gain colours, outlines or smoother movement. A game you stopped or got
   blocked on is still worth sending: add the Lessons and one line
   `Stopped: <why>` to the notes and run `python nexclash.py contribute MyGame --knowledge-only` (text files only, no
   engine needed; game data is refused).
3. Send `nexclash_contribution_MyGame.zip` (zip 1). Sending is YOUR action: an AI assistant prepares the zips and never uploads them.
   - **No GitHub account:** https://www.dropbox.com/request/7zanmicpbn5oafod24qs - anyone can
     upload there, no sign-in. Put credit in `--note`, not in the file name.
   - **GitHub users:** open a pull request with the toolkit files `contribute` listed (not the zip, the .nxc/.nxcr or any game file).

## What you send / what happens next
- **Zip 1** (`contribute MyGame`): your toolkit files, `KNOWLEDGE.md` and, when you have one, the run journal
  (`--journal FILE`, or the `journal.jsonl` beside your runner's `RUN.json`; scrubbed again, counted on the page). No game data.
- **Zip 2** (`contribute MyGame --reference`): the game files your record names (snapshot, recordings, tapes, assets) with a
  manifest of their MD5s, written beside zip 1 as `..._reference.zip`. It holds your game files: **never attach it to a
  pull request or issue**; the upload link above takes it. An AI assistant asks for your consent before it is uploaded.
  Zip 2 is yours to send, or not.
- **A stopped game**: the knowledge-only zip above. No zip 2.
- **Then**: with your agreement the maintainer imports zip 2 into the reference repo and re-verifies every contributed game against those
  files before it is listed as verified. A game with no reference files cannot be listed.
- Your pull request changes only your own game's files and new lesson files (`python tools/ownfiles.py` lists the rest; CI is
  red on them). A shared-file change needs a maintainer decision: the label `shared-files`, or a pull request of its own.
- Leave the generated views (STATUS.md and the others) as main has them: they are written when the games are merged.

## What happens next (maintainers)
Maintainers follow one checklist, docs/MAINTAIN.md "A contribution arrived". In short: `tools/merge_contribution.py` checks
the zip (clean checkout, archive and original-file hashes; conflicts with newer files are refused, use a PR for them; legacy
zips without original hashes can add files but not replace them) and writes the files on a branch; the maintainers review
against CLAUDE.md's rules, keep your game files with their reference files (the record, docs/records/<game>.json, names
them), re-verify the game and merge. The game is in the next release. A stopped game's knowledge-only zip goes through
`tools/merge_knowledge.py`.

By contributing you agree your contribution is licensed GPL-3.0-or-later.

## Git and release packages
In a Git checkout, start a branch from current main and record the starting commit.
`contribute` compares against the merge base with origin/main, including committed and uncommitted
changes. After merging newer main, keep the default merge base: the original starting commit
would include unrelated upstream changes. `--base COMMIT` is a reviewed ancestor override for
a deliberately narrower comparison (or when origin/main is unavailable); stale pre-refresh
bases are refused. The chosen commit is recorded in the archive. Deletions and renames need a PR.
Review the printed file list before uploading.

Shared toolkit configuration, dependencies, workflows and skills are included. Unsupported or
oversized source changes stop export before writing a zip; required unsupported files need a PR.
For an unrelated scratch file, use repeatable `--exclude PATH` (exact repository-relative paths);
these explicit omissions are recorded in the metadata. Game inputs outside toolkit folders are
excluded with one summary. Environments, caches and generated session/output folders are pruned
before discovery; original tracked/manifest files remain checked even when ignored.

An unpacked release has no Git history: preserve the entire modified package between sessions;
its manifest identifies changed files and their originals. Do not run Git refresh or commit commands in it.
Contribution metadata records the source baseline and original hashes; retain them for safe import.

For your new game, place the snapshot in a local reference directory outside the checkout, at the
record's `inputs.snapshot.path`, and the recordings in a local recordings directory at each
`inputs.recordings[].path` (`NEXCLASH_RECORDINGS`; recordings never go in a repository).
Run `python selftest.py /path/to/reference --game <record> --verify --stamp` (or set
`NEXCLASH_REFERENCE` to that directory). Missing files are not verification passes.

## Migrating an older branch
For an engine branch started before early December 2026. Merge or rebase onto current main, then:
1. **Detectors.** `is_<engine>` no longer lives in the engine module: move it to `nexclash/detectors.py` (one block per
   engine, same order as the table) and keep one row `(module, 'is_<engine>', None)` in `nexclash/engines.py`. The engine module imports
   its helpers from `detectors` and holds build code only. Nothing goes into `buildcore.py`.
2. **Vendored `nexclash/nxc.py`** changed its public API on 6 Dec 2026 (e3396162): `tape_index`, `tape_copies` and `tape_table`
   (and their maps) take new arguments, `tape_views` is new, and `original_with_pokes` returns a plain .nex, not a .z80, for a
   128K start with banks above 7. Pinned signatures: `docs/nxc_api.json`. Do not edit nxc.py. Pattern (PR #491: Kosmos, Double Dragon,
   Impossamole, Turrican 2): call the tape functions the new way; where you compare against the start .z80, rebuild it from
   the plain .nex (`nxc.nex_banks`, `nxc.start_snapshot`; see `_fix_off_z80` in `double_dragon.py`). The .nex bytes must still equal the record's hash.
3. **Rules.** `python tools/rulecheck.py` fails on: a forked process pool (use spawn where there is no fork), `sjasm.bundled()` (use
   `sjasm.find()`), `NamedTemporaryFile` without `delete=False`, an import or call that does not match the nexclash module it
   names, and a call that differs from the pinned nxc signature. Its KNOWN list only shrinks. `python selftest.py --rules` audits
   hook assembly (`docs/audit_open.json`, shrink-only, never add a line): read IFF twice through `asm/lib/hlib_iff.asm`, and
   never write a fixed speed to NEXTREG 7 in a hook.
4. **Records.** Every file a build reads must be declared in the record (an audited rebuild fails on an undeclared read; art files
   go under `inputs.assets`). Re-stamp each changed game: `python selftest.py --game NAME --stamp`, and with `--verify` when
   its bytes changed. Leave the generated lists alone (above).
5. **Before every push**: merge current origin/main, then run `python tools/prepush.py` (every CI step of
   `.github/workflows/checks.yml` here, merge guard included; `--fix-views` rewrites stale views first). Push only on PASS;
   INCOMPLETE names the checks this machine could not make (a tool not here, or not the pinned version): get the tool, or let CI judge those.

## New engines
A new engine names every game place in a sites table, not in address literals: docs/SITES_PLAYBOOK.md (skeleton: tools/templates/named_sites/).
It registers by that table: `"register": true` in docs/sites/<engine>.json, no row in `nexclash/engines.py`, no detector (footprint.py takes a
snapshot when exactly one table accepts it and no row does). A detector that cannot be a table keeps the row path, maintainer-merged.
