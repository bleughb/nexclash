"""Footprint acceptance: another dump of a converted game, taken by that game's engine (docs/EDITIONS.md).

engines.find walks the detectors; when NONE accepts a snapshot it asks this module once. A snapshot is accepted by the
engine whose sites table (docs/sites/<engine>.json, else the derived docs/sites/derived/<engine>.json) matches it
byte for byte: right machine and every expected byte of every site (sitetable.Table.accepts). All the rules, so that
no game-specific rule is needed anywhere:
  - it runs only after every detector said no: it can never override a detector, nor choose between two engines;
  - an opt-in row (engines.py: a condition on the auto arguments) is never taken: it is a rework, not a dump's engine;
  - exactly ONE table must accept: two (sibling games that share derived bytes, docs/sites) accept nothing;
  - a NEW engine needs no row: its docs/sites/<engine>.json with "register": true is considered after every row's table
    (a registered table is never asked while any row's table accepts; two registered tables accepting = nothing);
  - the machine header '+2' reads as 128K (the snapshot of a +2 is a 128K one);
  - an engine without a table, a table too weak to identify anything (sitetable.MIN_TABLE_BYTES), a snapshot of
    another machine type or one the table cannot read: no.
The engine then runs its own build checks on the snapshot; footprint is only the way in. Reads data, writes nothing.
"""
import glob
import json
import os

from . import sitetable as ST

TABLES = ST.DIR                   # where the tables are (a self-check points it at a made-up folder)
_CACHE = {}


def _table(name, directory):
    key = (directory, name)
    if key not in _CACHE:
        path = next((p for p in (os.path.join(directory, name + '.json'), os.path.join(directory, 'derived', name + '.json'))
                     if name not in ST.RESERVED and os.path.isfile(p)), None)
        _CACHE[key] = None
        if path:
            with open(path, encoding='utf-8') as f:
                _CACHE[key] = ST.Table(json.load(f), directory)
    return _CACHE[key]


def registered(rows, directory=None):
    """-> the engines (sorted) that register by their sites table: docs/sites/<engine>.json with "register": true and no
    row in `rows` (engines.ENGINES). The derived tables never register."""
    directory = TABLES if directory is None else directory
    key = (directory, '*registered*')
    if key not in _CACHE:
        found = []
        for p in sorted(glob.glob(os.path.join(directory, '*.json'))):
            name = os.path.basename(p)[:-5]
            if name in ST.RESERVED:
                continue
            try:
                with open(p, encoding='utf-8') as f:
                    if json.load(f).get('register') is True:
                        found.append(name)
            except (OSError, ValueError, AttributeError):
                continue
        _CACHE[key] = found
    legacy = {r[0] for r in rows}
    return [n for n in _CACHE[key] if n not in legacy]


def _accepts(t, snapshot):
    try:
        bad = t.check(snapshot)
        if bad and t.machine == '128K' and getattr(snapshot, 'machine', None) == '+2':
            bad = [m for m in bad if m[0] != 'machine']
        return not bad
    except (KeyError, IndexError, AttributeError, ValueError, TypeError):
        return False                                # a snapshot or table this check cannot read accepts nothing


def accepted(snapshot, rows):
    """-> the engine (row name of `rows`, engines.ENGINES, or a registered engine) whose sites table accepts the snapshot,
    or None. The rows' tables first; only when none of them accepts, the registered ones. Exactly one in a tier."""
    for tier in ([name for name, _, cond in rows if cond is None], registered(rows)):
        hit = [name for name in tier if _table(name, TABLES) is not None and _accepts(_table(name, TABLES), snapshot)]
        if hit:
            return hit[0] if len(hit) == 1 else None
    return None
