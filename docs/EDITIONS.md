# Editions: other dumps of a converted game

The same game exists as several dumps (re-releases, other crackers). Many have the converted ("primary") dump's routines at
the same addresses, so the primary's engine can build them. An edition is its own record; nothing is merged.

## The record
`docs/records/<name>.json` with `"edition": "<primary record>"`: its own inputs, recordings, outputs, build, stamps and
verification. It carries the primary's `engine`, `modules`, `data`, `shared_data`, `pin`, `checks` and rebuild `args`
(copied, kept equal by `editions.problems`, run by `selftest.py --rules`), no `own_modules`, rework, repro or canary.
A repair of the engine has to reach them all: when the primary has a newer version and its asm, profile or module stamps differ from the
edition's, `editions.problems` fails (`editions.behind`; no build made; known ones: `docs/audit_open.json` "editions_behind", shrink-only).
Rebuild recipes that read the primary's recordings or stored decisions, tape sets and assets are not supported yet.
STATUS.md, VERIFICATION.md and `verified.json` list an edition right after its primary (`edition_of` / `editions`
in `verified.json`); games without editions are unchanged.

Without a `verify` recipe an edition is built, NOT verified (its status says so; `editions.problems` requires it). Its
verification needs its own recording. A machine-made recording is allowed for a first round: the entry states
`played_by: machine` (never defaulted: an edition's recording without `played_by` fails) and shows as machine-played.

## Attach
`python -m nexclash.records attach PRIMARY SNAPSHOT [--name NAME] [--label TEXT] [--work DIR]
[--rzx FILE ... --played-by human|machine|unconfirmed [--machine-tool TEXT]]` makes the record from the snapshot, builds it
as `selftest.py` rebuilds a record (the engine's own build checks and boot), fills the outputs' MD5s and saves it only when
the build passed. Then put the snapshot at the record's `inputs.snapshot.path` in the reference folder, run
`python selftest.py --game NAME --stamp` and `python -m nexclash.records views`.

## Footprint acceptance (`nexclash/footprint.py`)
`engines.find` asks it only after every detector said no. The snapshot goes to the engine whose sites table
(`docs/sites/<engine>.json`, else `docs/sites/derived/<engine>.json`) matches it: right machine type and every expected
byte of every site. It never overrides a detector, never takes an opt-in row (one with a condition), and accepts nothing
when two tables match (sibling games) or the table is too weak (`sitetable.MIN_TABLE_BYTES`). It reads the table of the
engine's own sites, so there is no game-specific code. A 48K snapshot of a 128K game is not accepted (machine type must match).
The stamp of an edition, and of any game no row accepts, covers every row of the engine table, `footprint.py` and
every sites table, real and derived (the dispatch digest, `records.py`): a new or changed table makes those games due
for a rebuild check, and no others. A snapshot no detector accepts (generic path) can in principle be taken by a table: the engine's own build checks
then refuse it, as they did for a second Hysteria mix.
