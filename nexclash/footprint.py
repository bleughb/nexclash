"""Footprint acceptance: another dump of a converted game, taken by that game's engine (docs/EDITIONS.md).

engines.find walks the detectors; when NONE accepts a snapshot it asks this module once. A snapshot is accepted by the
engine whose sites table (docs/sites/<engine>.json, else the derived docs/sites/derived/<engine>.json) matches it
byte for byte: right machine and every expected byte of every site (sitetable.Table.accepts). All the rules, so that
no game-specific rule is needed anywhere:
  - it runs only after every detector said no: it can never override a detector, nor choose between two engines;
  - an opt-in row (engines.py: a condition on the auto arguments) is never taken: it is a rework, not a dump's engine;
  - exactly ONE table must accept: two (sibling games that share derived bytes, docs/sites) accept nothing;
  - an engine without a table, a table too weak to identify anything (sitetable.MIN_TABLE_BYTES), a snapshot of
    another machine type or one the table cannot read: no.
The engine then runs its own build checks on the snapshot; footprint is only the way in. Reads data, writes nothing.
"""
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


def accepted(snapshot, rows):
    """-> the engine (row name of `rows`, engines.ENGINES) whose sites table accepts the snapshot, or None."""
    hit = []
    for name, _, cond in rows:
        t = _table(name, TABLES) if cond is None else None
        if t is None:
            continue
        try:
            ok = t.accepts(snapshot)
        except (KeyError, IndexError, AttributeError, ValueError, TypeError):
            ok = False                              # a snapshot or table this check cannot read accepts nothing
        if ok:
            hit.append(name)
    return hit[0] if len(hit) == 1 else None
