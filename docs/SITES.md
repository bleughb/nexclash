# Sites tables: named sites for new engines (owner decision 2026-12-08)

Old engines pin their game by address literals spread over the engine module, the hook assembly and the verify
module, and a detector accepts a dump by ONE byte signature. A **sites table** names each place once, with the
bytes the unpatched game holds there, and every file reads that one table. New engines use it; existing engines are
not retrofitted (grandfathered, see below).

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
`kind`: `code` / `data` (default `code`: addr + expected bytes), `field` (`offset` within a record), `value` (`value`).
`bytes` = what the UNPATCHED game holds at `addr` (enough to identify the site); `mask` (hex, same length; `ff` compare,
`00` may vary, e.g. an absolute operand); `bank` (0-7) for a 128K site: addr & 0x3FFF is read from that RAM bank.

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
detector accepts by `sitetable.load('my_game').accepts(snap)` (all expected bytes match) from the start.
A table is a dependency of its game: records.deps adds docs/sites/<engine>.json and vocabulary.json by itself
(`records.sites_data`); sitetable.py and hwaddr.py arrive through the import closure.

Commands: `python -m nexclash.sites list GAME`; `check GAME SNAPSHOT` (exit 0 match, 3 differing sites listed, 1 usage);
`rules` (the enforcement check; `selftest.py --rules` runs it in CI). The command is development only (DEV_ONLY).

## The rule (enforced)
For a game with a table, nexclash/<engine>.py, <engine>_verify.py and asm/<engine>_hooks.asm (plus the table's `files`)
hold no integer 0x4000-0xFFFF (hex, $hex, hexh, decimal) nor a hwaddr value (ports, sizes from 0x100): take them from
`site()` / `SITE_*` / `hwaddr` / `HW_*`. 0xFFFF (a mask) is allowed. A name must be standard or `local.`. `site('x')`
and `SITE_X` must exist in the table.
**Exemption**: an entry in `docs/sites/exemptions.json` (`literals`: file + literal or pattern + why; `engines`: an
engine that cannot have a table + why). A missing reason or an entry matching nothing (stale) fails.
**Grandfathered**: the 156 engines that existed on 2026-12-08 are listed in `grandfathered.json`. The list only
shrinks: when an engine gets a table, remove it; adding a name fails against the merge base on origin/main.
**Sharing between games**: a routine hook is shared only on byte proof (byte-identical with addresses masked).
