# Named sites: playbook for a new engine (rule and checks: docs/SITES.md)

A new engine names every place it touches in the game once, in a table. The module, the hook assembly and the verify
module read that table; none holds a game address. Another dump of the game then needs another address map, and a routine
that two games share can be recognised by its bytes. Existing engines are not retrofitted (grandfathered).
Skeleton to copy: `tools/templates/named_sites/` (engine.py, sites.json, hooks.asm; not a game, never built or registered).

## 1. Start with the table (first commit)
`docs/sites/<engine>.json`, written before the engine. Per site:
- `name`: a standard name from `docs/sites/vocabulary.json` when its meaning fits (a role, not an interface), else
  `local.<what>` (dotted, lower case: `local.plot16.entry2`). Add a standard name only by a pull request. Name by role
  (`plotter.entry`, `copier.exit`), never by address; one name, one place.
- `addr` (hex), `bytes` = what the UNPATCHED game holds there, `mask` (`ff` compared, `00` varies: absolute operands,
  stack addresses), `note` = the role in a line and what the patch does there. At least 4 compared bytes per site, 16 per
  table; windows long enough to identify the site, not so long that a harmless difference rejects a dump.
- `machine` (`48K`/`128K`) is required; a 128K site at 0xC000+ needs `bank` (0-7).

## 2. Not routines
- Variables, tables, buffers: `kind: "data"` (addr + bytes of the initial or fixed content, masked where it changes).
- A field of a record: `kind: "field"` with `offset`. A constant the game defines in one place: `kind: "value"`.
- An operand that a hook rewrites (a LD B,n count): a code site on the instruction, mask the operand, name the operand's
  role in the note (`local.plot16.rows`).
- Sizes and masks that are no address: keep them out of the table, tag the line `# not-address: reason` (asm `;`).
  Hardware values (ports, screen, Next registers) are never sites: `nexclash/hwaddr.py` / `HW_*`.

## 3. Read it everywhere
- Engine: `T = sitetable.load('<engine>')`, then `T.site('plotter.entry')`; old bytes come from the snapshot
  (`sitetable.read`), never typed in. Detector: `T.accepts(snap)` (test `snap.machine`, not `snap.is128`).
- Hooks: profile `hooks.sites: "<engine>"`; asm uses `SITE_PLOTTER_ENTRY`, `HW_SCREEN` (see `python -m nexclash.sites equ <engine>`).
- Verify module: the same table. The record lists the table in its `data` (records.deps adds it itself).

## 4. Another dump of the game
Not supported yet: `edition_of` and `address_map` are reserved and ignored, a table describes one dump. Keep names stable
and the notes exact, so a second map is a second address list for the same names; do not invent a second table file or a
parallel name scheme meanwhile. `python -m nexclash.sites check <engine> X.z80` shows which sites a different dump misses.
Share a routine hook with another game only on byte proof (identical with addresses masked).

## 5. Checks (before the first full verification, not after)
`python selftest.py --rules` (literals, vocabulary, names, the grandfather list, IFF audit), `python selftest.py --tools-ci`,
`python -m nexclash.sites rules`, `python tools/doccheck.py`. The guard is already in place: an engine module with no table
and no entry in `docs/sites/exemptions.json` fails `--rules`, and `docs/sites/grandfathered.json` (the 156 engines of
2026-12-08) is shrink-only against the merge base. An exemption needs a written reason.

## 6. Cost logging
Existing mechanism, nothing new: `python tools/stage_close.py GAME --stage N --note ..` at the end of each stage writes
`docs/kb/cost/<game>.json`; a stage with retries adds `--retries N --cause C` (causes: `docs/kb/cost-causes.json`; read with
`python tools/knowledge.py cost`). For a new engine close at least: the sites table + detector, the hooks first build,
the first verified run, the full verify + stamp (CLAUDE.md "End of every stage").
