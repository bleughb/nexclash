"""Every engine the toolkit knows, for the tools that read the registry (doccheck, poolcheck, sites, gen_sites).

Two ways in: a row in nexclash/engines.py (a detector in nexclash/detectors.py), or a registered engine: its
docs/sites/<engine>.json says "register": true and no row names it (nexclash/footprint.py takes a snapshot for it
when no row's table does). engines.py is read as text, not imported, so this module runs no detector code.
Not a build dependency: nothing in a build imports it.
"""
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ROW = re.compile(r"^\s*\('(\w+)',\s*'(is_\w+)'", re.M)


def legacy_rows(root=ROOT):
    """-> [(module, detector)] of nexclash/engines.py, in table order."""
    with open(os.path.join(root, 'nexclash', 'engines.py'), encoding='utf-8') as f:
        return _ROW.findall(f.read())


def registered(root=ROOT):
    """-> sorted engines of docs/sites/*.json with "register": true that have no row."""
    legacy = {m for m, _ in legacy_rows(root)}
    out = []
    for p in sorted(glob.glob(os.path.join(root, 'docs', 'sites', '*.json'))):
        name = os.path.basename(p)[:-5]
        if name in legacy or name in ('vocabulary', 'exemptions', 'grandfathered'):
            continue
        with open(p, encoding='utf-8') as f:
            if json.load(f).get('register') is True:
                out.append(name)
    return out


def all_rows(root=ROOT):
    """-> [(module, detector or None)]: the rows, then the registered engines (no detector)."""
    return legacy_rows(root) + [(m, None) for m in registered(root)]


def names(root=ROOT):
    return sorted({m for m, _ in all_rows(root)})
