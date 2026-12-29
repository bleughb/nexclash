# Sites tables: named sites for new engines (owner decision 2026-12-08)

Old engines pin their game by address literals spread over the engine module, the hook assembly and the verify
module, and a detector accepts a dump by ONE byte signature. A **sites table** names each place once, with the
bytes the unpatched game holds there, and every file reads that one table. New engines use it; existing engines are
not retrofitted (grandfathered, see below).

How to start a new engine: docs/SITES_PLAYBOOK.md (skeleton in tools/templates/named_sites/).

## Files
- `docs/sites/<engine>.json` - the game's table (data; a dependency of the game: put it in the record's `data`).
- `docs/sites/vocabulary.json` - the common vocabulary: standard names with a one-line meaning (shared data). A name
  states a ROLE, never an interface. Add a name by a pull request; games add local ones as `local.<name>`.
- `docs/sites/exemptions.json`, `docs/sites/grandfathered.json` - the visible exemption and grandfather lists.
- `nexclash/sitetable.py` (runtime API an engine imports), `nexclash/hwaddr.py` (named hardware addresses, ports,
  Next registers), `nexclash/sites.py` (command, enforcement check, planted-fault selfcheck; development only).

## Table format
```
{"game": "...", "machine": "48K"|"128K", "edition_of": null,      # edition_of / address_map: reserved, unused yet
 "sites": [{"name": "plotter.entry", "addr": "0x8000", "bytes": "f3c5d5e5", "mask": "ffffffff", "note": "..."}]}
```
`machine` is required. `kind`: `code` / `data` (default `code`: addr + expected bytes), `field` (`offset` within a record),
`value` (`value`); each standard name allows only the kinds listed in vocabulary.json. `bytes` = what the UNPATCHED game holds
at `addr`; `mask` (hex, same length; `ff` compare, `00` may vary, e.g. an absolute operand). A site needs at least 4
compared bytes, a table 16: otherwise it identifies nothing and `accepts` refuses it. `bank` (0-7): addr & 0x3FFF is read
from that RAM bank; required for a 128K site at 0xC000+, not allowed in a 48K table. Elsewhere (profiles, notes, tools) such an address is written `bank3:0xF000` (nexclash/bank128.py; B1 checks both).

## Use
```
from nexclash import sitetable, hwaddr
T = sitetable.load('my_game')
T.site('plotter.entry')          # address; hwaddr.SCREEN for the screen
T.check(snap)                    # [(name, expected, found)]: the footprint test; T.accepts(snap): all match
```
Hook assembly: set `"sites": "my_game"` in the profile's `hooks` section; `tools/asm2profile.py` then passes
`SITE_PLOTTER_ENTRY` (name upper-cased, dots to `_`, `_BANK` for a banked site) and `HW_SCREEN` ... as -D values.
`python -m nexclash.sites equ my_game` prints the same as an include. Existing detectors keep their one signature; a NEW engine's
detector accepts by `sitetable.load('my_game').accepts(snap)` (all expected bytes match) from the start. The table's
machine check reads `snap.machine`, as engines.find's SkoolKit snapshot has it; add no `snap.is128` test (that snapshot
has none, so `auto` never finds the engine: Where Time Stood Still, 2026-12-08); a z80tonex snapshot has only `.is128`.
A table is a dependency of its game: records.deps adds docs/sites/<engine>.json and vocabulary.json by itself
(`records.sites_data`); sitetable.py and hwaddr.py arrive through the import closure.

Commands: `python -m nexclash.sites list GAME`; `check GAME SNAPSHOT` (exit 0 match, 3 differing sites listed, 1 usage);
`rules` (the enforcement check; `selftest.py --rules` runs it in CI). The command is development only (DEV_ONLY).
A new engine runs `selftest.py --rules` before its full verification: it also holds the IFF audit (hooklib.iff_audit),
and a fix it asks for changes the hook bytes (Where Time Stood Still: a single LD A,I and 42 literals, found after the
full run had started).

`python -m nexclash.pokecheck GAME.z80 --rzx PLAY.rzx --sites GAME` replays and names each code site that is not the first byte of an
instruction that ran (exit 1: inside one; `never ran` and a JP / CALL target are listed, not failed). A report, not a gate.

## The rule (enforced)
For a game with a table, nexclash/<engine>.py, <engine>_verify.py and asm/<engine>_hooks.asm (plus the table's `files`)
hold no integer 0x4000-0xFFFF (hex, binary, octal, decimal) nor a hwaddr value (ports, sizes from 0x100): take them from
`site()` / `SITE_*` / `hwaddr` / `HW_*`. 0xFFFF (a mask) is allowed. Files scanned: nexclash/<e>.py, <e>_*.py, the modules
and asm of the game's records, asm/<e>*.asm. A size or mask in range that is no address: tag the line `# not-address: reason`
(asm `; not-address: reason`, two words at least); `sites rules` counts and lists the tags.
Not detected (reviewers must look): addresses built by arithmetic or parsed from strings, constants imported from shared
modules, addresses in the profile json. A name must be standard or `local.`. `site('x')`
and `SITE_X` must exist in the table.
**Exemption**: an entry in `docs/sites/exemptions.json` (`literals`: file + literal or pattern + why; `engines`: an
engine that cannot have a table + the `files` exempt + why). A reason needs 3 real words; a pattern must name its literal
(`.*`, or one matching every literal of the file, fails); a stale entry fails.
**Grandfathered**: the 156 engines that existed on 2026-12-08 are listed in `grandfathered.json`. The list only
shrinks: when an engine gets a table, remove it; adding a name fails against the merge base on origin/main (CI also fails
when that base cannot be read; locally a loud warning).
**Derived tables (existing engines)**: `tools/gen_sites.py --reference DIR` writes `docs/sites/derived/<engine>.json` from the
profile signature, the kb entry and the game's snapshot: "proven" = the bytes reproduce the kb's instruction-shape fingerprint at
that address (not a proof of identity); windows are at most 32 bytes, operands masked. A table needs 32 compared bytes, 16 of them
found in no table outside its sibling group (generation, with the folder: twins = same snapshot or profile game id; siblings = tables sharing >= 8 non-generic compared bytes and >= 15% of each table's, an existing group kept down to 10%; a run found in 4+ games is generic and counts as neither). The groups are committed as `siblings` and are authoritative: the CI selfcheck never regroups, it checks each stored group (symmetric, held together by shared bytes) and that no two tables of different groups collide (each keeps >= 16 compared bytes the other cannot supply, same run anywhere or same byte at the same address), so a new table fails itself or the one it collides with, naming both; a table new or changed against the merge base (CI fails if it cannot be read; locally `--changed ENGINE...`) must also keep 16 bytes outside all tables of other groups together, and links at 15% on non-generic bytes. Twins are linked by record data (same profile game id or snapshot md5) without byte evidence. `gen_sites.py --regroup` rewrites only the lists. `sites check` says a match means this game or a sibling in the group. Reference data for `sites list|check|equ` (`equ` can emit
equates from one): not in `records.deps`, the engine stays grandfathered. Never edit by hand. Without `--reference` the generator
writes nothing; `--check` needs the folder, `--selfcheck` (run by `selftest.py --tools`) works without it (masks, kb fingerprints,
groups, collisions) and also regenerates with it. Tables whose snapshot the folder lacks (an old checkout) are represented by
their committed file, and each check says how many it could compare: before release, use a current reference folder.
**Sharing between games**: a routine hook is shared only on byte proof (byte-identical with addresses masked).
