"""Rastan's twelve levels, complete, from the tape: every cell of every part, also where no recording went.

    python nexclash/rastan_levels.py TAPE OUT [--part A ...] [--png] [--check RECORDING.rzx ...]

OUT/levelA.json to levelL.json: {"part", "castle", "wide", "high" (cells), "top", "rows": [[cell pointer, ...], ...],
"cells": {"pointer": [8 rows of dots, colour]}}. rows[0] is the level's row "top": 0 in a field, 64 in a castle (what stands above it is not level).
A pointer is what the game's own list of the view holds for the cell (0xE965 + 9 * tile). --png: OUT/levelA.png too, 8 dots a cell. --check: every view
of the recordings (rastan01.rzx is part A and so on, told by the game's own letter) against the map. The output is the game's: never into a repository.

A part is 13,568 bytes for 0xC300-0xF7FF. In it:
  0xE92E         0: a field, 256 by 16 blocks; else a castle, 64 by 64 blocks, its first 16 rows of blocks other data. A block is 4 by 4 cells
  0xD700         the block map: a byte a block, row by row, 256 or 64 bytes a row
  0xF244 + 16*n  block n: its 4 by 4 tiles, row by row
  0xE965 + 9*t   tile t's cell: 8 rows of dots and the colour. The game makes a table of these addresses at 0xF600 (low) and 0xF700 (high) when a part begins
The view's first cell: column 4 * (0x5B0B) + (0x5B0A), row 4 * (0x5B0D) + (0x5B0C); 32 by 16 cells."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nexclash import rastan  # noqa: E402

BASE = rastan.BASE
KIND, MAP, BLOCKS, CELLS = 0x262E, 0x1400, 0x2F44, 0x2665      # in a part: from its first byte, 0xC300


def level(part):
    """A part's 13,568 bytes -> (castle, cells wide, the first row, [[cell pointer]] from row 0, {pointer: 9 bytes} from the first row on)"""
    castle = part[KIND] != 0
    wide, high, top = (64, 64, 16) if castle else (256, 16, 0)
    rows, cells = [[0] * (4 * wide) for _ in range(4 * high)], {}
    for by in range(high):
        for bx in range(wide):
            block = BLOCKS + 16 * part[MAP + by * wide + bx]
            for i in range(16):
                at = CELLS + 9 * part[block + i] if block + i < len(part) else CELLS
                rows[4 * by + (i >> 2)][4 * bx + (i & 3)] = BASE + at
                if by >= top:
                    cells[BASE + at] = list(part[at:at + 9])
    return castle, 4 * wide, 4 * top, rows, cells


def png(rows, cells, path):
    from PIL import Image
    im = Image.new('RGB', (8 * len(rows[0]), 8 * len(rows)))
    made = {}
    for p, c in cells.items():
        lit = 255 if c[8] & 64 else 205
        ink, paper = (tuple(lit * (v >> b & 1) for b in (1, 2, 0)) for v in (c[8] & 7, c[8] >> 3 & 7))
        made[p] = t = Image.new('RGB', (8, 8))
        t.putdata([ink if c[y] >> (7 - x) & 1 else paper for y in range(8) for x in range(8)])
    for y, row in enumerate(rows):
        for x, p in enumerate(row):
            im.paste(made[p], (8 * x, 8 * y))
    im.save(path)


def check(rzx, levels):
    """Every view of a recording at the first drawing of its updates -> (part, views, cells looked at, places seen, {(column, row): {other pointers}}, cells above the first row)"""
    seen, other, n, views, part, above = set(), {}, 0, 0, None, 0
    _, states, _, _ = rastan.recorded(rzx)
    for _, m, _ in states:
        part = m[rastan.S('local.var.part')] - 0x41
        rows, at = levels[part][3], m[rastan.S('local.var.ring')] | m[rastan.S('local.var.ring') + 1] << 8
        vx, vy = (m[rastan.S(k)] + 4 * m[rastan.S(k) + 1] for k in ('local.var.view.x', 'local.var.view.y'))
        views += 1
        for i in range(512):
            a, x, y = rastan.S('local.ring') | at + 2 * i & 0x3FF, vx + (i & 31), vy + (i >> 5)
            p = m[a] | m[a + 1] << 8
            n += 1
            seen.add((x, y))
            above += y < levels[part][2]
            if p != rows[y][x]:
                other.setdefault((x, y), set()).add(p)
    return part, views, n, seen, other, above


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('tape')
    ap.add_argument('out')
    ap.add_argument('--part', nargs='+', default=list('ABCDEFGHIJKL'))
    ap.add_argument('--png', action='store_true')
    ap.add_argument('--check', nargs='+', default=[], metavar='RZX')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    levels = [level(p) for p in rastan.parts_of(a.tape)]
    for letter in a.part:
        castle, wide, top, rows, cells = levels[ord(letter) - 0x41]
        rows = rows[top:]
        at = os.path.join(a.out, 'level' + letter)
        with open(at + '.json', 'w') as f:
            json.dump(dict(part=letter, castle=castle, wide=wide, high=len(rows), top=top, rows=rows, cells=cells), f)
        if a.png:
            png(rows, cells, at + '.png')
        print('part %s: %s, %d by %d cells from row %d, %d different' % (letter, 'castle' if castle else 'field', wide, len(rows), top, len(cells)))
    bad = 0
    for path in a.check:
        part, views, n, seen, other, above = check(path, levels)
        own = {p for q in other.values() for p in q if BASE <= p}          # below that it is a copy the game made: a platform, a portcullis, a rope
        bad += len(own) + above
        print('%s: part %s, %d views, %d cells, %d places: %d places held another pointer at some time (%s)%s' % (
            os.path.basename(path), chr(0x41 + part), views, n, len(seen), len(other), ' '.join('%04X' % p for p in sorted({p for q in other.values() for p in q})[:24]) or 'none',
            ', NOT the map\'s' if own or above else ''), flush=True)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
