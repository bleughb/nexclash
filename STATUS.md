# Status

One page a letter (docs/status/), one row per game, generated from the game's evidence record (docs/records/<game>.json, field
"status"): edit the record, then `python -m nexclash.records views`. Details, decisions and
checklists: games/<game>.md (named like the game's folder in the reference repository; shared TID engine
facts: games/tid_engine.md). MD5s: the records; docs/checksums/ lists them (generated).

<!-- generated from docs/records by `python -m nexclash.records views`: do not edit by hand -->
417 records: 28 silver, 112 bronze, 271 beta, 6 no mark.

| Page | Records |
|---|---|
| [0-9](docs/status/0-9.md) | 1 |
| [A](docs/status/a.md) | 30 |
| [B](docs/status/b.md) | 37 |
| [C](docs/status/c.md) | 36 |
| [D](docs/status/d.md) | 19 |
| [E](docs/status/e.md) | 11 |
| [F](docs/status/f.md) | 15 |
| [G](docs/status/g.md) | 17 |
| [H](docs/status/h.md) | 25 |
| [I](docs/status/i.md) | 12 |
| [J](docs/status/j.md) | 7 |
| [K](docs/status/k.md) | 7 |
| [L](docs/status/l.md) | 10 |
| [M](docs/status/m.md) | 28 |
| [N](docs/status/n.md) | 12 |
| [O](docs/status/o.md) | 9 |
| [P](docs/status/p.md) | 22 |
| [Q](docs/status/q.md) | 3 |
| [R](docs/status/r.md) | 21 |
| [S](docs/status/s.md) | 42 |
| [T](docs/status/t.md) | 28 |
| [U](docs/status/u.md) | 6 |
| [V](docs/status/v.md) | 2 |
| [W](docs/status/w.md) | 11 |
| [X](docs/status/x.md) | 0 |
| [Y](docs/status/y.md) | 2 |
| [Z](docs/status/z.md) | 4 |
<!-- end generated -->

Platform on hardware: alt ROM ($8C) PASS 2026-09-27; plain 48K and 128K conversion run.

## Open work
Toolkit backlog: BRIEFING C2 (the one list). Target games: docs/TARGETS.md (docs/targets.csv). Release and maintainer state:
0. Release: v0.1.7 includes the workflow and contribution fixes; release notes: docs/releases/v0.1.7.md.
   Release procedure: docs/MAINTAIN.md; the notes state the validation scope for this maintenance release.
1. Stamps (2026-12-13): `python -m nexclash.records plan` says 8 reverify, 254 rebuild, 1 skip, 8 none. The 8
   reverify are canaries (chuckie_egg, darkman, dizzy6, fantasy_world_dizzy, gauntlet_tape, gunfright,
   midnight_resistance, road_runner): shared files changed since their verification (buildcore, nextboot, z80tonex; darkman,
   gauntlet_tape, road_runner also manualskip, nxcout). All 254 rebuilds changed buildcore.py (41 also sdsave.py): rebuild-only, no replay.
   Each game's own PR stamps it (PLAYBOOK 6); never `--affected --verify`.
2. Rainbow Islands is excluded from every automatic check (Dean 2026-10-13: too slow, being
   reworked). Going forward it is `rainbow_z80n` (2026-10-22, verified; works on hardware):
   `selftest.py --game rainbow_z80n --verify`. Only the latest build is live (user 2026-12-01): the
   old `rainbow` line is off the table above (record and `--engine rainbow` kept); develop from the
   sky DMA blitter build (games/rainbow_dma.md).
