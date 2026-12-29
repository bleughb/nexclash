# Agent instructions - nexclash

NexClash works with any AI assistant that can read files and run commands. To convert a game, the path is the stage
runner below: you do not need to read [CLAUDE.md](CLAUDE.md) (the maintainer's reference; named for the first assistant
used, nothing in it is specific to one). `python tools/depcheck.py` lists what is installed (docs/DEPENDENCIES.md).

## First run in a checkout
Run `python tools/depcheck.py --for build` (a contributor who hands a game back needs the .nxc, so `build`, not `convert`;
`maintain` for a maintainer; `--all` also lists the optional rows). If items are missing, show the user each with name,
licence, source and the exact command it prints, and ask: "shall I install these, or will you?" Install only after an explicit
yes, only the listed items at the listed versions from the listed sources, never anything else, never with administrator
rights unless the user says so. If the user installs them, wait and rerun the check. Record nothing about the user.
On a managed system Python use a virtual environment (`python -m venv .venv`); `--break-system-packages` only if the user says so.
Unsure an assistant is up to a stage? `python tools/tiercheck.py task TIER` sets a known-answer task (`--help`).
Offer the optional items separately, each with what it buys. Never send, upload, fork or push for the user: you prepare, the user sends.

## Converting a game
Do not walk docs/PLAYBOOK.md by hand: the stage runner starts at the true beginning and prints the next step (stages A0 survey,
A1 design, B1 hooks, B2 verifier, B3 prove and hand in). Keep FOLDER outside the checkout; RESUME.md goes in FOLDER, never the checkout.
`python tools/runner.py -d FOLDER init --snapshot GAME.z80 --rzx R.rzx` (names come from the file name; `--name` or `name` renames the player's files) (`--path maintainer` only for a maintainer, who may
add `--start B1` when the analysis, notes and branch already exist). A recording is welcome, stronger evidence, not required:
without `--rzx` stage A0 lets the machine play the snapshot (a recording labelled played_by machine).
`python tools/runner.py -d FOLDER next` prints the current stage's page, its exit test and stop rule;
`python tools/runner.py -d FOLDER check [--timeout S]` runs that exit test (waits S seconds, default 90; exit 0 pass, 1 fail, 2 needs the
user, 3 parked, 6 not counted: the toolkit's or the engine's crash, 7 the stage is not started (`next` first), 124 still running or killed: run it again, nothing is counted; one long wait is
cheaper than several short ones, and the user can follow progress free with `python tools/runner.py -d FOLDER watch`). `unpark` needs the user's own words.
`python tools/runner.py -d FOLDER notes [STAGE]` (A1, B1, B2) lists every notes problem at once, free.
Details: docs/stages/README.md. A finished hand-back always includes the .nxc (B3 makes it with `patch`, then `contribute --report`; CONTRIBUTING.md);
B3 also makes the reference zip and journal, and prints what to send: the user sends.
