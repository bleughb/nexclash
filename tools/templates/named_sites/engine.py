"""TEMPLATE: the smallest engine that follows docs/SITES_PLAYBOOK.md. NOT a game: it lives in tools/templates, is no
engine module, has no record and is never built. Copy the three files (engine.py, sites.json, hooks.asm) to
nexclash/<game>.py, docs/sites/<game>.json and asm/<game>_hooks.asm, then replace the made-up bytes.
"""
from nexclash import hwaddr, sitetable

T = sitetable.load('my_game')         # docs/sites/my_game.json: every place in the game, named once

PLOTTER = T.site('plotter.entry')     # an address always comes from the table, never from a literal
SCORES = T.site('local.score.table')
SCREEN_END = hwaddr.SCREEN + hwaddr.SCREEN_SIZE      # hardware values come from hwaddr
ROW_COUNT = 0x1000                   # not-address: a size, not a place in the game


def is_my_game(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def sites(snap):
    """(address, old bytes, new bytes) per patch: old bytes come from the snapshot, never typed in."""
    return [(PLOTTER, sitetable.read(snap, PLOTTER, 3), b'\xc3\x00\x00')]   # JP hook; the target is filled in by the build
