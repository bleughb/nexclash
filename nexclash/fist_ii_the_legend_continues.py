"""Fist II - The Legend Continues (Melbourne House, 1986, 128K), engine 'fist_ii_the_legend_continues': the fighters, their
heads, shadows, hit stars, throwing stars and animals as hardware sprites. Facts and design:
games/fist_ii_the_legend_continues.md; hooks: asm/fist_ii_the_legend_continues_hooks.asm; sites: docs/sites/.

The game draws every figure with one call into a picture buffer and copies the changed rectangle to the screen. The build
lets that routine draw into ROM (nowhere: time, registers and R stay the original's) and, at the game's own copy, makes a
sprite list the Copper switches below the view. Cells whose ink and paper are one colour, which hide figures in the
original, lie over the sprites as Layer 2 priority colours on a ring of 32 map columns; the option Clean scenery is data on
the same ring. Between the game's own 8-pixel scroll steps the view glides a pixel a frame, timed by the Copper
(asm/fist_ii_smooth.asm); the option Original scroll steps is one byte. This module: the pictures as patterns, the maps, the pages, the patch, the verifier (engine-specific: 128K).
"""
import collections
import copy
import hashlib
import json
import os

from . import cleanscenery, enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'fist_ii_the_legend_continues'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game takes random numbers from R
N = hwaddr.BANK_SIZE
FIGURE, COMPOSE, RECT, PLACE, DARK = (S('local.figure.call'), S('local.compose.call'), S('local.copy.rect'), S('local.place.draw'),
                                      S('local.view.black'))
STEP_R, STEP_L = S('local.step.right.column'), S('local.step.left.column')
KIND = {FIGURE: 'figure', COMPOSE: 'compose', RECT: 'copy', STEP_R: 'step', STEP_L: 'step', PLACE: 'place', DARK: 'black'}
CALLS = {'local.figure.call': 'h_pic', 'local.compose.row': 'h_row', 'local.copy.rect': 'h_rect', 'local.step.right.rect': 'h_rects',
         'local.step.left.rect': 'h_rects', 'local.step.right.low': 'h_low', 'local.step.left.low': 'h_low', 'local.place.draw': 'e_full',
         'local.place.column': 'h_col', 'local.view.black': 'h_dark', 'local.step.right.column': 'e_prepr', 'local.step.left.column': 'e_prepl'}
JUMPS = {'local.step.right.delay': 'e_stepr', 'local.step.left.delay': 'e_stepl', 'local.step.right.end': 'e_endr', 'local.step.left.end': 'e_endl'}
HOOKS = {S(n): (b'\xCD', e) for n, e in CALLS.items()}
HOOKS.update((S(n), (b'\xC3', e)) for n, e in JUMPS.items())
STEP_WATCH = (FIGURE, S('local.step.right.end'), S('local.step.left.end'))
INTERIORS = {a + k: a for a in HOOKS for k in (1, 2)}
VIEW, AREA, CODES, BUF = S('local.view.left'), S('room.state'), S('map.cells'), S('buffer.base')
OBJECTS, OBJ0, OBJX, MAPS_AT = S('figure.table'), S('local.object.first'), S('local.object.extra'), S('local.place.table')
OBJ_SIZE = 23                           # not-address: bytes of an object: +0 flags, +1 picture, +2 X, +4 Y, +22 layer
WORDS, PICS_AT, GFX_AT = S('local.picture.words'), S('local.picture.data'), S('local.gfx.base')
SCROLLING, OPPONENT, CELLS_WIDE = S('local.scroll.flag'), S('local.kind'), S('local.cells.wide')
PICTURE_AT, REPAINT = S('local.picture.at'), S('local.repaint.list')
TAIL = S('start.tail')
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their bank
PG_ENG, PG_HID, PG_OPT, PG_L2, PG_PAT = 32, 33, 34, 36, 42      # not-address: 8K pages, as in the asm
PAT_PAGES, PER_PAGE = 8, 64             # not-address: pages of patterns, patterns in one
P8 = 0x2000                             # not-address: 8K
SLOT3 = 0x6000                          # not-address: the slot the hooks borrow
PICS_IN = 0x800                         # not-address: page PG_ENG: the pictures' records (asm PICS)
E_GND = 29                              # not-address: page PG_ENG: the outline's colour, three bytes (asm E_GND, E_GSHW, E_GPND)
NPIC, NAREA = 120, 63                   # not-address: words of the picture table, places
SHADOWS = range(103, 109)               # pictures: ground shadows, the line only
HEADS = range(73, 103)                  # pictures: heads, six a kind
# Pictures without a shadow of their own: in the air, lying, heads, stars, animals. In the others the outline leaves the shadow out:
# lines in the lowest LOW rows, at most THIN high, more than FOOT pixels from the white of a foot.
FLAT = {6, 7, 17, 18, 20, 28, 57, 62, *range(67, 110), *range(111, 118), 120}
LOW, THIN, FOOT = 10, 6, 3              # not-address: pixels
HIDE = {0: 16, 9: 17, 15: 18, 14: 19}   # ink = paper: colour (ink + 8 * bright) -> Layer 2 index with the priority bit
FRAME, LINE, LINES, HALT_LINE = 70908, 228, 311, 248      # not-address: a 128K frame, its lines
STALL = 8000                            # not-address: T a hook event may take over the original's own time

STEP, GLIDE, COUNTED, EDGE = 8, 8, 12, 9        # pixels a step, frames of a glide, frames counted after a step, the most a step may ask
HERO = (0, 1, 4)                        # places in the object table: body, head, their shadow
TOP = 24                                # the view's first line
STEPS_MENU = 'Original scroll steps'    # the NXC option: Patch(smooth=False), the byte `glide` 0
STEPS_WHAT = 'the view jumps 8 pixels at a time, as in the original; the default build scrolls it smoothly'

# Colours: one a figure, by its place in the object table and the opponent's kind, never read from the screen (owner, 2026-12-22).
# Palette offset -> body (ink + 8 * bright). The outline is one for all: the main colour of the background there (grounds()).
BODY = {'player': (0, 7), 'the last opponent': (1, 15), 'kind 1': (2, 14), 'kind 2': (3, 13), 'kind 3': (4, 10), 'kind 4': (5, 9),
        'ground shadow': (6, 0), 'stars and animals': (7, 15)}
COLOURS = 'docs/profiles/fist_ii_the_legend_continues_colours.json'
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'Fist II: picture byte -> 8 colour indexes (0 = the default); indexes 4-15 as on the sheet',
            'roles': dict(banks=(21, 22, 23, 24), body=1, inside=2, outline=3,      # not-address: the pattern banks; the drawing's parts
                          bare={'shadow': 'a shadow on the ground, no figure'})}
PAINT_COLS = (2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14)      # the colours (ink + 8 * bright) of indexes 4-15 (asm paints)
NEXT8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)

# Gaps: areas inside a picture's solid rows that are background, not body (between the legs down to the shadow, under an arm).
# The drawing cannot tell; looked at once, picture by picture. (picture: one (row, column) of each gap)
GAPS = {1: ((31, 25), (33, 9), (37, 15)), 3: ((34, 9), (39, 12)), 4: ((36, 10),), 7: ((19, 16), (7, 17), (9, 15)), 8: ((5, 29),
        (25, 7)), 10: ((20, 27),), 11: ((45, 9), (45, 22), (49, 15)), 12: ((16, 23), (12, 10), (19, 10)), 13: ((9, 12), (18,
        21), (19, 31), (9, 24)), 15: ((8, 16),), 16: ((35, 12),), 20: ((2, 10), (3, 15)), 22: ((31, 15),), 23: ((34, 9), (34,
        24), (38, 15)), 27: ((38, 17),), 28: ((2, 10), (3, 15)), 29: ((34, 10), (34, 24), (38, 15)), 31: ((32, 9),), 32: ((35, 8),),
        33: ((31,
        13),), 34: ((23, 9),), 36: ((9, 12), (18, 21), (19, 31), (9, 24)), 44: ((28, 17), (31, 5)), 46: ((27, 17),), 47: ((6,
        17),), 52: ((44, 29),), 112: ((5, 13), (3, 5)), 113: ((6, 15),), 114: ((8, 15),), 115: ((7, 16), (12, 9))}


# The outline's colour (owner, 2026-12-26: "the outline should be the primary colour of the background"): by place and map column.
GROUND_AT, GROUND_PAL = 0x1200, 0x1F00  # not-address: page PG_HID: the table, its 16 colours (asm GROUND, GPAL)
BAND, SIDE = (8, 16), 3                 # not-address: rows of the view a figure stands in; columns to each side that count
DARK_SHARE = 0.85                       # black counts only where it is nearly all there is; then the outline stays dark white
ZONE, NEAR = 13, 2                      # not-address: the narrowest zone, in columns; columns next to a border where the colour stays
OUT_FIRST = 0xB6                        # dark white, RRRGGGBB: until the first place, and in the dark


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)
        self.banks = {5: bytes(flat[:N]), 2: bytes(flat[N:2 * N]), 0: bytes(flat[2 * N:])}


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_fist_ii_the_legend_continues(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if snap.port7ffd & 7:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


def nex_peek(nex):
    """The colour identity's and the sheet's view of a .nex (nexclash/recolour.py)."""
    from . import recolour as rc
    b = rc.banks(nex)
    flat = bytes(hwaddr.SCREEN) + b[5] + b[2] + b[0]
    return lambda a: flat[a]


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def picture(peek, p):
    """Picture p (1-120) as the game draws it (0xBC18, 0xB235): -> (H x W of 0 clear, 1 line, 2 paper), its width and height
    by the table (mirroring turns about them), {(y, x): (byte address, bit)}. Every row is solid from one pixel before its
    first line pixel to one after its last, inside the same screen bytes (the game's mask; here for x = 0); a
    later part covers an earlier one."""
    import numpy as np
    a = PICS_AT + _w(peek, WORDS + 2 * (p - 1))
    parts, wide, high = peek(a), 2 * peek(a + 1), peek(a + 2)
    a += 3
    g, src = np.zeros((128, 128), np.uint8), {}
    for _ in range(parts):
        dx, dy, rows = 2 * peek(a), peek(a + 1), peek(a + 3)
        a += 4
        for y in range(rows):
            h = peek(a)
            if not h & 0x80:
                raise ValueError('picture %d: a row without its head byte' % p)
            n, skip = h & 7, h >> 3 & 7
            on = [k for k in range(8 * n) if peek(a + 1 + k // 8) & (0x80 >> (k & 7))]
            x0 = dx + 8 * skip
            for x in range(max(x0 + on[0] - 1, x0 + on[0] & ~7), min(x0 + on[-1] + 1, x0 + on[-1] | 7) + 1) if on else ():
                k = x - x0
                bit = 0 <= k < 8 * n and peek(a + 1 + k // 8) >> (7 - (k & 7)) & 1
                g[dy + y, x] = 1 if bit else 2
                src.pop((dy + y, x), None)
                if 0 <= k < 8 * n:
                    src[dy + y, x] = a + 1 + k // 8, k & 7
            a += 1 + n
    ys, xs = np.nonzero(g)
    return g[:ys.max() + 1, :xs.max() + 1], wide, high, src


def _rim(s):
    """The pixels up, down, left and right of s that are not in it."""
    import numpy as np
    e = np.zeros(s.shape, bool)
    e[1:] |= s[:-1]
    e[:-1] |= s[1:]
    e[:, 1:] |= s[:, :-1]
    e[:, :-1] |= s[:, 1:]
    return e & ~s


def _areas(z):
    """The joined areas (4 neighbours) of a mask: lists of (y, x)."""
    import numpy as np
    seen = np.zeros(z.shape, bool)
    for y0, x0 in np.argwhere(z).tolist():
        if seen[y0, x0]:
            continue
        st, pts = [(y0, x0)], []
        seen[y0, x0] = True
        while st:
            y, x = st.pop()
            pts.append((y, x))
            for q in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= q[0] < z.shape[0] and 0 <= q[1] < z.shape[1] and z[q] and not seen[q]:
                    seen[q] = True
                    st.append(q)
        yield pts


def _shade(line, body):
    """The part of a standing figure's line that is its shadow on the ground: in the lowest rows, thin, away from a foot's white."""
    import numpy as np
    solid, foot, out = line | body, body, np.zeros(line.shape, bool)
    for _ in range(FOOT):                               # the foot's own line: this near to its white
        foot = foot | _rim(foot)
    for x in range(line.shape[1]):
        y, end = 0, line.shape[0]
        while y < end:
            n = y
            while n < end and solid[n, x]:
                n += 1
            if y < n <= y + THIN and y >= end - LOW:
                out[y:n, x] = True
            y = n + 1
    return out & line & ~foot


def image(peek, p, outline=True, paint=None):
    """Picture p with a border of one pixel: 0 clear, 1 line, 2 body, 3 outline (1 pixel, 4 neighbours; none along the shadow under
    a standing figure). The body: the solid rows without the pixel at their edge (the game's own rim), gaps open.
    paint: {(byte address, bit): index 4-15}."""
    import numpy as np
    g, _, _, src = picture(peek, p)
    g = np.pad(g, 1)
    line, out = g == 1, np.zeros(g.shape, np.uint8)
    if p not in SHADOWS:
        core, body, gaps = (g == 2) & ~_rim(g == 0), np.zeros(g.shape, bool), [(y + 1, x + 1) for y, x in GAPS.get(p, ())]
        for pts in _areas(core):
            if not any(q in gaps for q in pts):
                for q in pts:
                    body[q] = True
        if outline:
            own = line | body
            out[_rim(own) & _rim(own & ~_shade(line, body) if p not in FLAT else own)] = 3
        out[body] = 2
    out[line] = 1
    for (y, x), at in src.items() if paint else ():
        if at in paint and out[y + 1, x + 1] in (1, 2):
            out[y + 1, x + 1] = paint[at]
    return out


def _cells(g):
    """The fewest 16 x 16 cells that hold every pixel: [(dy, dx, cell)], from the picture's own corner (border of one)."""
    import numpy as np
    best = None
    for oy in range(16):
        for ox in range(16):
            a = np.pad(g, ((oy, 31), (ox, 31)))
            c = [(y - oy - 1, x - ox - 1, a[y:y + 16, x:x + 16]) for y in range(0, g.shape[0] + oy, 16) for x in range(0, g.shape[1] + ox, 16)]
            c = [q for q in c if q[2].any()]
            if best is None or len(c) < len(best):
                best = c
    return best


_PCACHE = {}


def patterns(peek, outline=True, cmap=None):
    """-> (the picture table and records for page PG_ENG from PICS_IN, [pattern of 128 bytes], pictures painted)."""
    import numpy as np
    if not outline:                                 # data only: the same sprites, their outline's pixels see-through
        table, pats, painted = patterns(peek, True, cmap)
        clear = bytes((b if b >> 4 != 3 else b & 15) & (0xFF if b & 15 != 3 else 0xF0) for b in range(256))
        return table, [q.translate(clear) for q in pats], painted
    key = hashlib.md5(bytes(peek(a) for a in range(WORDS, BUF))).hexdigest(), json.dumps(cmap or {}, sort_keys=True)
    if key in _PCACHE:
        return _PCACHE[key]
    paint = {}
    for k, e in (cmap or {}).items():
        a = int(k, 16)
        if peek(a) != e[0]:
            raise ValueError('paint entry %s was made for byte %02X, the game has %02X' % (k, e[0], peek(a)))
        paint.update(((a, b), v) for b, v in enumerate(e[2]) if v)
    if any(not 4 <= v <= 15 for v in paint.values()):
        raise ValueError('a paint index outside 4-15')
    pats, rec, ptr, done, painted, known = {}, bytearray(), [], {}, 0, set()
    for p in range(1, NPIC + 1):
        g, wide, high, src = picture(peek, p)
        known.update(src.values())
        marks = tuple(sorted((q, paint[v]) for q, v in src.items() if v in paint))
        at = g.shape, g.tobytes(), wide, high, p in SHADOWS, marks       # a picture the game holds twice is made once
        if at not in done:
            painted += bool(marks)
            c = _cells(image(peek, p, True, paint))
            done[at] = PICS_IN + 2 * NPIC + len(rec)
            rec += bytes([len(c), (wide - 16) & 255, (high - 16) & 255])
            for y, x, a in c:
                n = pats.setdefault(bytes((a[:, 0::2] << 4 | a[:, 1::2]).astype(np.uint8).ravel()), len(pats))
                rec += bytes([x & 255, y & 255, n & 255, n >> 8])
        ptr.append(done[at])
    stray = [k for k in paint if k not in known]
    if stray:
        raise ValueError('%d paint pixels belong to no picture (first %04X bit %d)' % ((len(stray),) + stray[0]))
    table = b''.join(v.to_bytes(2, 'little') for v in ptr) + bytes(rec)
    if len(table) > P8 - PICS_IN or len(pats) > PAT_PAGES * PER_PAGE:
        raise ValueError('%d bytes of records, %d patterns: too many' % (len(table), len(pats)))
    _PCACHE[key] = table, list(pats), painted
    return _PCACHE[key]


# ---- the maps --------------------------------------------------------------------------------------------------------------

def _columns(peek, place):
    """Place 0-62 as the game composes it (0xB0AB, 0xAEC0): {(row, column): code}, the colour table, the graphics, the
    colours of the empty rows. Rows are screen rows."""
    h = MAPS_AT + 13 * place                    # not-address: 13 bytes a place
    f = [MAPS_AT + _w(peek, h + 2 * k) for k in range(5)]
    colours, gfx, groups, blocks, objs = f[0] + 1, f[0] + 1 + peek(f[0]), f[1], f[2], f[3]
    top, rows, rest = peek(h + 10), peek(h + 11), peek(h + 12)
    empty = [top] * (rows + 1) + [rest] * 23 if rows else [rest] * 24
    st = {}

    def put(x, y, k):
        p = MAPS_AT + _w(peek, blocks + 2 * k)
        wide, high = peek(p) & 15, peek(p) >> 4
        for c in range(wide):
            for r in range(high):
                if x + c < 256 and y + r < 24:
                    st[y + r, x + c] = peek(p + 1 + c * high + r)
    for i in range(_w(peek, objs)):
        x, y, k = (peek(objs + 2 + 3 * i + n) for n in range(3))
        if k & 0x80:
            q = MAPS_AT + _w(peek, groups + 2 * (k & 0x7F))
            for j in range(peek(q)):
                a, b = peek(q + 1 + 2 * j), peek(q + 2 + 2 * j)
                put(x + (a >> 3), y + ((a & 7) << 2 | b >> 6), b & 63)
        else:
            put(x, y, k)
    return st, colours, gfx, empty[:24]


def maps(peek):
    """-> ({map: rows 3-22 x columns of tile numbers}, place -> map, [(attribute, 8 bytes)] per tile, tile -> the game's code):
    the numbers the Clean scenery sheet uses."""
    import numpy as np
    ids, cells, code, out, of, seen = {}, [], [], {}, {}, {}
    for a in range(NAREA):
        st, colours, gfx, empty = _columns(peek, a)
        full = tuple((st.get((y, x), 0), peek(colours + st[y, x]) if (y, x) in st else empty[y]) for y in range(24) for x in range(256))
        if full not in seen:
            last = max([x for (y, x), c in st.items() if 3 <= y < 23 and c] or [0])
            m = np.zeros((20, max(last + 2, 30)), int)
            for y in range(20):
                for x in range(m.shape[1]):
                    c, at = full[(y + 3) * 256 + x]
                    k = c, at, gfx
                    if k not in ids:
                        ids[k] = len(cells)
                        cells.append((at, bytes(peek((gfx + 8 * c + n) & 0xFFFF) for n in range(8))))
                        code.append(c)
                    m[y, x] = ids[k]
            seen[full] = len(out)
            out[len(out)] = m
        of[a] = seen[full]
    return out, of, cells, code


def hiding(peek, found=None):
    """Page PG_HID: a word a place -> its columns (their number, a word each) -> runs: count, then screen row, rows, colour."""
    ms, of, cells, _ = found or maps(peek)
    solid = {t: HIDE[i] for t, (a, _) in enumerate(cells) for i, p in [cleanscenery.cell_colours(a)] if i == p}
    at, tab, body, lists, words = 2 * NAREA, {}, bytearray(), {}, bytearray()
    for r, m in ms.items():
        tab[r] = at
        at += 1 + 2 * m.shape[1]
    for r, m in ms.items():
        words.append(m.shape[1])
        for x in range(m.shape[1]):
            run = []
            for y, t in enumerate(m[:, x].tolist()):
                if t in solid:
                    if run and run[-1][2] == solid[t] and run[-1][0] + run[-1][1] == y + 3:
                        run[-1][1] += 1
                    else:
                        run.append([y + 3, 1, solid[t]])
            b = bytes([len(run)]) + bytes(v for q in run for v in q)
            if run and b not in lists:
                lists[b] = at + len(body)
                body += b
            words += (lists[b] if run else 0).to_bytes(2, 'little')
    page = b''.join(tab[of[a]].to_bytes(2, 'little') for a in range(NAREA)) + bytes(words) + bytes(body)
    if len(page) > GROUND_AT:
        raise ValueError('the hiding cells take %d bytes' % len(page))
    return page.ljust(P8, b'\0')


def repaints(peek):
    """The game's own list at 0xA693: {place: (paper bits it replaces, the new ones)}."""
    a, out = REPAINT, {}
    while peek(a) != 0xFF:
        out[peek(a)] = peek(a + 1), peek(a + 2)
        a += 3
    return out


def main_colour(n):
    """Pixels of each of the 16 colours -> the one most of the background has; 0 (black) only where it is nearly all."""
    dark = n[0] + n[8]
    return 0 if dark >= DARK_SHARE * sum(n) else max((i for i in range(16) if i & 7), key=lambda i: n[i])


def grounds(peek, found=None):
    """{place: a byte a map column}: the main colour (ink + 8 * bright) of the background there, + 0x80 next to a border of two."""
    import numpy as np
    ms, of, cells, _ = found or maps(peek)
    new, done, out = repaints(peek), {}, {}
    for a in range(NAREA):
        key = of[a], new.get(a)
        if key not in done:
            m = ms[of[a]][slice(*BAND)]
            per = np.zeros((m.shape[1], 16), int)
            for (_, x), t in np.ndenumerate(m):
                at, bits = cells[t]
                if a in new and at & 0xF8 == new[a][0]:
                    at = at & 7 | new[a][1]
                lit = sum(b.bit_count() for b in bits)
                i, p = cleanscenery.cell_colours(at)
                per[x, i] += lit
                per[x, p] += 64 - lit
            v = [main_colour(per[max(0, x - SIDE):x + SIDE + 1].sum(0).tolist()) for x in range(len(per))]
            while True:                             # the shortest zone goes into its longer neighbour until all are wide enough
                edge = [0] + [x for x in range(1, len(v)) if v[x] != v[x - 1]] + [len(v)]
                size, k = min((edge[k + 1] - edge[k], k) for k in range(len(edge) - 1))
                if size >= ZONE or len(edge) == 2:
                    break
                n = max((j for j in (k - 1, k + 1) if 0 <= j < len(edge) - 1), key=lambda j: edge[j + 1] - edge[j])
                v[edge[k]:edge[k + 1]] = [v[edge[n]]] * size
            done[key] = bytes(c | 0x80 * (len(set(v[max(0, x - NEAR):x + NEAR + 1])) > 1) for x, c in enumerate(v))
        out[a] = done[key]
    return out


def hide_page(peek, found=None, hide=None, ground=None):
    """Page PG_HID whole: the hiding cells, from GROUND_AT the outline's table, from GROUND_PAL its colours."""
    g = ground or grounds(peek, found)
    at, tab, body, seen = GROUND_AT + 2 * NAREA, bytearray(), bytearray(), {}
    for a in range(NAREA):
        if g[a] not in seen:
            seen[g[a]] = at + len(body)
            body += bytes([len(g[a])]) + g[a]
        tab += seen[g[a]].to_bytes(2, 'little')
    if at + len(body) > GROUND_PAL:
        raise ValueError('the outline\'s table takes %d bytes' % len(body))
    page = bytearray(hide or hiding(peek, found))
    page[GROUND_AT:at + len(body)] = tab + body
    page[GROUND_PAL:GROUND_PAL + 16] = bytes(outline_colour(c) for c in range(16))
    return bytes(page)


def outline_colour(c):
    return NEXT8[c] if c & 7 else OUT_FIRST


def load_sheet():
    """The Clean scenery sheet: the profile's "clean_scenery"."""
    return load_profile()['clean_scenery']


def option_pages(peek, sheet, found=None):
    """The option's bank: the sheet as asm/lib/clean_scenery_ring.asm reads it."""
    _, of, cells, code = found or maps(peek)
    bad = cleanscenery.check_sheet(sheet, cells)
    if bad:
        raise ValueError('the Clean scenery sheet: %s' % '; '.join(bad[:3]))
    return b''.join((bytes(16) + b).ljust(P8, b'\0') for b in
                    cleanscenery.pack_columns(sheet, [of[a] for a in range(NAREA)], cells, 16, P8 - 16, lambda t: code[t]))


def option_picture(peek, path, sheet=None):
    """The sheet for a person to look at: every map, the game left, the sheet right (cleanscenery.picture)."""
    from . import cleanedges
    ms, _, cells, _ = maps(peek)
    cleanscenery.picture(cleanedges.view(ms, cells), sheet or load_sheet(), path)


# ---- colours ----------------------------------------------------------------------------------------------------------------

def load_colours():
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = build_colours_path(COLOURS)
    if not os.path.isabs(p):
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *p.split('/'))
    from . import coloursheet
    return coloursheet.load(p) if os.path.exists(p) else {}


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity)."""
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'picture-byte-1',
            'inputs': hashlib.md5(bytes(peek(a) for a in range(WORDS, BUF))).hexdigest(), 'geometry': None}


scenery_map = scenerypaint.ula_map       # the scenery stays on the ULA, read through the screen's own colour cells


def _engine_page(peek, outline, cmap):
    table, pats, painted = patterns(peek, outline, cmap)
    page = bytearray(P8)
    page[0x200:0x280] = b'\xFF' * 0x80          # the slots' patterns, none yet (asm SPATH, PATS)
    page[0x300:0x500] = b'\xFF' * 0x200          # not-address: state page offset
    page[E_GND:E_GND + 3] = bytes([OUT_FIRST]) * 3       # the outline's colour, the one on show, the one that waits
    page[PICS_IN:PICS_IN + len(table)] = table
    return bytes(page), b''.join(pats).ljust(PAT_PAGES * P8, b'\0'), painted


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info). Only the pattern banks and the pictures' records change."""
    from . import recolour as rc
    banks, peek = rc.banks(nex), nex_peek(nex)
    prof = load_profile()['hooks']
    rom = bytes.fromhex(prof['rom'])
    at = ROM_ORG - P8                           # the hooks' place in the alt ROM page
    k = int(prof['syms']['glide'], 16) - ROM_ORG                # the scroll option's byte: either
    have = banks.get(ALT_BANK, b'')[at:at + len(rom)]
    if have[:k] + rom[k:k + 1] + have[k + 1:] != rom or PG_ENG // 2 not in banks:
        raise ValueError('not a Fist II sprite build of this version')
    was = b''.join(banks[PG_PAT // 2 + k] for k in range(PAT_PAGES // 2))
    page, pats, painted = _engine_page(peek, any(b >> 4 == 3 or b & 15 == 3 for b in set(was)), cmap)
    if banks[PG_ENG // 2][:PICS_IN] != page[:PICS_IN]:
        raise ValueError('not a Fist II sprite build of this version: its state page is another')
    new = {PG_ENG // 2: page + banks[PG_ENG // 2][P8:]}
    new.update((PG_PAT // 2 + k, pats[k * N:(k + 1) * N]) for k in range(PAT_PAGES // 2))
    out, changed = rc.splice(nex, new)
    return out, {'banks changed': changed, 'pictures painted': painted}


def paint_figures(nex):
    """Every picture's patterns for a paint file's "figures" part: {'kind:picture': (columns, [pattern numbers by rows, None = no
    sprite there])}. Kinds: body, head, shadow, star (hit star, throwing star, animals)."""
    from . import recolour as rc
    page, out, seen = rc.banks(nex)[PG_ENG // 2], {}, set()
    for p in range(1, NPIC + 1):
        at = page[PICS_IN + 2 * p - 2] | page[PICS_IN + 2 * p - 1] << 8
        if at in seen:
            continue
        seen.add(at)
        s8 = lambda b: b - 256 if b > 127 else b
        c = {(s8(page[k + 1]), s8(page[k])): page[k + 2] | page[k + 3] << 8 for k in range(at + 3, at + 3 + 4 * page[at], 4)}
        if c:
            y0, x0 = min(y for y, _ in c), min(x for _, x in c)
            rows, cols = (max(y for y, _ in c) - y0) // 16 + 1, (max(x for _, x in c) - x0) // 16 + 1
            kind = 'body' if p < 73 else 'head' if p in HEADS else 'shadow' if p in SHADOWS else 'star'
            out['%s:%d' % (kind, p)] = cols, [c.get((y0 + 16 * r, x0 + 16 * q)) for r in range(rows) for q in range(cols)]
    return out


def sheets(peek, stem, colours=None):
    """The painting sheet: every picture once, in the player's colours. STEM_PAINTING_SPRITES.png and its layout. -> pictures."""
    from . import coloursheet
    rgb = coloursheet.palette_rgb([0, 0, NEXT8[7], NEXT8[7]] + [NEXT8[c] for c in PAINT_COLS])
    comps, seen = [], set()
    for p in range(1, NPIC + 1):
        at = _w(peek, WORDS + 2 * (p - 1))
        if at in seen:
            continue
        seen.add(at)
        g, _, _, src = picture(peek, p)
        im = image(peek, p)
        px = [(x, y, '%04X' % a, b, int(g[y, x] == 1), int(im[y + 1, x + 1])) for (y, x), (a, b) in sorted(src.items())]
        group = 'bodies' if p < 73 else 'heads' if p in HEADS else 'shadows' if p in SHADOWS else 'stars and animals'
        if any(q[4] for q in px):
            comps.append({'group': group, 'count': 1, 'parts': [
                {'id': 'picture-%d' % p, 'size': 16, 'w': g.shape[1], 'h': g.shape[0], 'dx': 0, 'dy': 0, 'dmir': 0, 'pixels': px,
                 'entries': {'%04X' % b: [peek(b), 0] for b in sorted({v[0] for v in src.values()})}}]})
    return coloursheet.write(comps, stem + '_PAINTING_SPRITES.png', stem + '_PAINTING_SPRITES_layout.json', rgb,
                             colours=colours, unique=True, paint_clear=True, identity=colour_identity(peek))


def restore_tail(p, s):
    """The start-up tail lies in the game's own code (0x5F16: the opponents' moves, first run at frame 23,980 of the recording).
    It jumps to a routine behind the register block of the ROM image, which copies the game's bytes back, sets the registers
    again and starts the game: no game memory is taken (card patch.tail-restore; its own range check is for 48K games)."""
    from . import z80tonex as zt
    tail, _, regs, _ = zt.build_tail(s, p.tail_addr, p.slot1, True)
    backup = p.slot1[1] + 20                    # behind the register block
    entry = backup + len(tail)
    code = (b'\xF3\x21' + zt.w16(backup) + b'\x11' + zt.w16(p.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0' + tail[regs:])
    end = entry + len(code)
    if end > 0x3D00:
        raise ValueError('no room for the tail\'s bytes in the ROM image')
    page = bytearray(p.page)
    page[backup - P8:entry - P8] = bytes(s.read(p.tail_addr + i) for i in range(len(tail)))
    page[entry - P8:end - P8] = code
    p.page = bytes(page)
    p.original_pc, s.pc = s.pc, entry


# ---- the patch --------------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Fist II: every figure -> hardware sprites, the view glides (alt ROM hooks, lists by the Copper, hiding cells on Layer 2)'

    def __init__(self, hooks=True, clean=False, outline=True, cmap=None, sheet=None, skip=(), rom_code=None, hide=None, ground=None, restore=True,
                 smooth=True):
        """clean: the option Clean scenery (sheet: another sheet); outline False: `No figure outlines`; smooth False: `Original scroll steps`; skip (sites left as they
        are), rom_code, hide, ground, restore: the negatives' broken builds."""
        self.restore, self.smooth = restore, smooth
        self.hooks, self.clean, self.outline, self.skip, self.hide, self.ground = hooks, clean, outline, set(skip), hide, ground
        part = load_profile()['hooks']
        self.rom_code = (rom_code or bytes.fromhex(part['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in part['syms'].items()}
        if hooks and not smooth:
            k = self.syms['glide'] - ROM_ORG
            self.rom_code = self.rom_code[:k] + b'\0' + self.rom_code[k + 1:]
        self.stub_extra = bytes.fromhex(part['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True
        self.cmap = load_colours() if cmap is None and hooks else cmap or {}
        self.sheet = (sheet or load_sheet()) if clean else None
        self.tail_addr = TAIL
        self.max_tail = 0x80                    # not-address: the free bytes at start.tail
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (P8, 2 * P8)
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[P8:2 * P8])
        page[ROM_ORG - P8:ROM_ORG - P8 + len(self.rom_code)] = self.rom_code
        self.rom_page = self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:P8])
        self.sites, self.extra_banks = [], {}

    def hook_sites(self, ram):
        """[(address, the game's bytes, JP or CALL to the hook)]"""
        lo = hwaddr.SCREEN
        return [(a, bytes(ram[a - lo:a - lo + 3]), op + self.syms[e].to_bytes(2, 'little')) for a, (op, e) in sorted(HOOKS.items())
                if a not in self.skip]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('the Fist II entry must have bank 0 paged at the top')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Fist II dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.page = self.rom_page
        if self.hooks:
            self._hooks(snap, ram)
        if self.restore:
            restore_tail(self, snap)
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]

    def _hooks(self, snap, ram):
        flat = bytes(hwaddr.SCREEN) + bytes(ram)
        peek = lambda a: flat[a]
        found = maps(peek)
        page, pats, _ = _engine_page(peek, self.outline, self.cmap)
        self.extra_banks[PG_ENG // 2] = page + hide_page(peek, found, self.hide, self.ground)
        self.extra_banks[PG_OPT // 2] = option_pages(peek, self.sheet, found) if self.clean else bytes(N)
        for k in range(PAT_PAGES // 2):
            self.extra_banks[PG_PAT // 2 + k] = pats[k * N:(k + 1) * N]
        self.sites = self.hook_sites(ram)
        for a, _, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + 3] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:N]), bytes(ram[N:2 * N]), bytes(ram[2 * N:])


# ---- the verifier -------------------------------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def flat64(m):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(m.memory[i]) for i in range(4)))


def s8(v):
    return v - 256 if v > 127 else v


class Screen:
    """What stays between events: the pages the hooks map, sprites and patterns, the registers read, and a Copper that runs on,
    instruction by instruction, over as many frames as its list has. samples: what each frame shows from the view's first line on
    (only while a Reckoner, rk, follows)."""

    def __init__(self, patch):
        self.pages = {k: bytearray(P8) for k in range(PG_L2, PG_PAT)}
        for b, d in patch.extra_banks.items():
            if b != ALT_BANK:
                self.pages.update({2 * b + k: bytearray(d[k * P8:(k + 1) * P8]) for k in (0, 1)})
        self.alt = bytearray(patch.altrom_low[1] + patch.page)
        self.attrs, self.pattern = [[0] * 5 for _ in range(128)], bytearray(16384)       # not-address: 128 slots of 128 bytes
        self.cop, self.cadr, self.mode, self.done = bytearray(2048), 0, 0, 0
        self.pc, self.t, self.halted, self.spr, self.ula, self.l2 = 0, 0.0, True, 0, 0, 0
        self.samples, self.sampled, self.moved, self.lists, self.applied, self.number, self.rk = [], None, [], 0, 0, {}, None
        self.layer, self.clip, self.clip_n = 0, [8, 247, 24, 183], 0
        self.pal = {16 * k + 3: OUT_FIRST for k in range(8)}     # the outline's entries, as the setup leaves them
        self.sel, self.place, self.new, self.ground = 0, None, True, 0       # the rule's side: the place on show, just painted, its colour
        self.dark = False                       # the view is black until a place is painted: nothing may show
        self.noted, self.figs = {}, {}          # the figures the game drew since the last copy, those on show (note)
        self.c = collections.Counter()

    def copied(self, m):
        """The game's copy: what it drew is on show; an object that has ended goes."""
        if self.dark:
            return
        for a in list(self.figs):
            if a not in self.noted and m[a] & 2 and not m[a + 1]:
                del self.figs[a]
        self.figs.update(self.noted)
        self.noted.clear()

    def _end(self):
        """This screen with the list at its end, when all is at rest: what the comparisons with the original see."""
        e = copy.copy(self)
        e.attrs, e.clip, e.pal, e.c = [list(a) for a in self.attrs], list(self.clip), dict(self.pal), collections.Counter()
        while e.mode == 1 and not e.halted:
            e._do()
        if e.ula:
            self.c['the view does not come to rest!'] += 1
        return e

    @property
    def scroll(self):
        return self._end().l2

    def _do(self):
        r, v = self.cop[self.pc], self.cop[self.pc + 1]
        if (r, v) == (255, 255):
            self.halted = True
            return
        self.pc += 2
        if r & 0x80:
            return
        if r == 0x34:
            self.spr = v
        elif 0x35 <= r <= 0x39:
            self.attrs[self.spr][r - 0x35] = v
        elif 0x75 <= r <= 0x79:
            self.attrs[self.spr][r - 0x75] = v
            self.spr = (self.spr + 1) & 127
        elif r == 0x7F:
            self.done = v
            self.applied = self.number.get(v, self.applied)
        elif r == 0x40:
            self.sel = v
        elif r == 0x41:
            self.pal[self.sel] = v
        elif r == 0x1C:
            self.clip_n = 0 if v & 2 else self.clip_n
        elif r == 0x19:
            self.clip[self.clip_n] = v
            self.clip_n = (self.clip_n + 1) & 3
        elif r == 0x26:
            self.ula = v
        elif r == 0x16:
            self.l2 = v
        elif r:
            self.c['the Copper moves to NextReg %02X!' % r] += 1

    def _due(self):
        """When the next instruction runs: WAIT line, place / 8."""
        r, v = self.cop[self.pc], self.cop[self.pc + 1]
        if not r & 0x80 or (r, v) == (255, 255):
            return self.t
        line, h = (r & 1) << 8 | v, (r >> 1 & 63) * 4       # not-address: 4 T are 8 pixels
        frame = self.t // FRAME * FRAME
        first, last = frame + line * LINE + h, frame + (line + 1) * LINE
        return self.t if first <= self.t < last else first if self.t < first else first + FRAME

    def _look(self, until):
        """The frames that began to show the view up to a time."""
        n = (until - TOP * LINE) // FRAME
        while self.sampled is not None and self.sampled < n:
            self.sampled += 1
            if self.rk:
                self.samples.append(dict(t=self.sampled * FRAME + TOP * LINE, ula=s8(-self.ula & 255), l2=self.l2, attrs=[list(a) for a in self.attrs],
                                         clip=list(self.clip), pal=dict(self.pal), applied=self.applied,
                                         ring=ring(self) if self.layer and self.ula and self.sampled % self.rk.every == 0 else None))
        if self.sampled is None:
            self.sampled = n

    def run(self, now):
        """The Copper up to now."""
        while self.mode == 1 and not self.halted:
            due = self._due()
            if due > now:
                break
            self._look(due)
            self.t = max(self.t, due)
            self._do()
        self._look(now)
        self.t = max(self.t, now)

    def start(self, now):
        """The CPU starts the Copper at the list's first word."""
        self.pc, self.t, self.halted = 0, now, False
        k = [q for q in range(0, 2046, 2) if self.cop[q] == 0x7F][:1]
        self.lists += bool(k and any(self.cop[q] == 0x34 for q in range(0, k[0], 2)))      # a list with the sprites in it
        if k:
            self.number[self.cop[k[0] + 1]] = self.lists
        self.c['lists shown'] += 1

    def outline(self):
        """The palette as the last list sets it."""
        return self._end().pal

    def rule(self, m, table):
        """The outline's colour as it must be now: the place and the map column under the player's middle, from grounds()."""
        body = self.figs.get(OBJ0)
        if self.dark or not body or self.place is None or m[AREA] != self.place:
            return
        t = table[self.place]
        c = t[min(max((body[2] + 16 >> 3) - 1 + m[VIEW], 0), len(t) - 1)]        # not-address: 16 pixels to his middle, column 1 is the view's first
        if self.new or not c & 0x80:
            self.ground, self.new = c & 15, False

    def shown(self):
        """The sprites as the last list sets them: (attributes, clip window)."""
        e = self._end()
        return e.attrs, e.clip


class _Nm(hooklib.NextModel):
    def __init__(self, sim, scr, **k):
        self.scr, self.map, self.own, self.real, self.wrong = scr, {0: None, 3: None}, {}, 0.0, []
        self.own[0] = bytes(sim.memory[0:P8])
        super().__init__(sim, **k)
        self.pattern, self.attrs = scr.pattern, scr.attrs

    def nextreg(self, reg, v):
        m, s = self.sim.memory, self.scr
        slot = {0x50: 0, 0x53: 3}.get(reg)
        if slot is not None:
            lo = slot * P8
            if self.map[slot] is not None:
                s.pages[self.map[slot]][:] = m[lo:lo + P8]
            elif slot == 3:
                self.own[3] = bytes(m[lo:lo + P8])
            self.map[slot] = v if v in s.pages else None
            if self.map[slot] is None and v != {0: 255, 3: 11}[slot]:
                self.wrong.append((reg, v))
            m[lo:lo + P8] = self.own[slot] if self.map[slot] is None else s.pages[v]
        elif reg == 0x61:
            s.cadr = s.cadr & 0x700 | v
        elif reg == 0x62:
            s.run(self.now())
            was, s.mode, s.cadr = s.mode, v >> 6, s.cadr & 0xFF | (v & 7) << 8
            if s.mode == 1 and was != 1:
                s.start(self.now())
            elif s.mode not in (0, 1):
                s.c['the Copper in another mode!'] += 1
        elif reg == 0x63:
            s.run(self.now())
            s.cop[s.cadr] = v
            s.cadr = (s.cadr + 1) & 2047
        elif reg == 0x69:
            s.layer = v & 0x80
        elif reg == 0x16:
            s.run(self.now())
            s.l2 = v
            s.moved.append((self.now(), v))
        elif reg == 0x26:
            s.run(self.now())
            s.ula = v
        elif reg == 0x1C:
            s.clip_n = 0 if v & 2 else s.clip_n
        elif reg == 0x19:
            s.clip[s.clip_n] = v
            s.clip_n = (s.clip_n + 1) & 3
        super().nextreg(reg, v)

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA and self.sel == 0x7F:
            self.scr.run(self.now())
            return self.scr.done
        return super().read_port(regs, port)


def _run(sim, ret, sp, start, nm=None, watch=None, limit=6000000):     # not-address: instruction budget
    """Run to ret -> (lowest SP, T at 3.5 MHz) or None. HALT waits for the frame's interrupt line on both sides."""
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    low, extra, t0 = R[12], 0.0, R[25]
    for _ in range(limit):
        pc = R[24]
        if pc == ret and R[12] == sp:
            return low, (nm.now() - start if nm else R[25] - t0 + extra)
        if watch and pc in watch[0]:
            watch[1](sim)
        if m[pc] == 0x76:
            t = nm.now() if nm else start + R[25] - t0 + extra
            wait = (HALT_LINE * LINE - t) % FRAME
            if nm:
                nm.real += wait
            else:
                extra += wait
            R[24], R[15] = pc + 1, R[15] & 0x80 | (R[15] + 1) & 0x7F
        else:
            ops[m[pc]]()
        low = min(low, R[12])
    return None


def sprite_layer(attrs, pattern, clip):
    """192 x 256: palette offset * 16 + index of every sprite pixel inside the window (later sprites on top)."""
    import numpy as np
    o = np.zeros((192, 256), np.uint8)
    for a in attrs:
        if not a[3] & 0x80:
            continue
        s = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
        p = np.frombuffer(bytes(pattern[s:s + 128]), np.uint8).reshape(16, 8)
        g = np.zeros((16, 16), np.uint8)
        g[:, 0::2], g[:, 1::2] = p >> 4, p & 15
        g = g[:, ::-1] if a[2] & 8 else g
        g = g[::-1] if a[2] & 4 else g
        x, y = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32
        y0, y1, x0, x1 = max(clip[2], y), min(clip[3] + 1, y + 16), max(clip[0], x), min(clip[1] + 1, x + 16)
        if y0 < y1 and x0 < x1:
            q = g[y0 - y:y1 - y, x0 - x:x1 - x]
            w = o[y0:y1, x0:x1]
            w[q > 0] = q[q > 0] | a[2] & 0xF0
    return o


def _bits(b, shape):
    import numpy as np
    return np.unpackbits(np.frombuffer(bytes(b), np.uint8)).reshape(shape) == 1


def screen_ink(m):
    import numpy as np
    o = np.zeros((192, 256), bool)
    for y in range(24, 184):
        a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        o[y, 8:248] = _bits(m[a + 1:a + 31], (240,))
    return o


def scenery_ink(m):
    """The scenery alone, from the game's own codes of the cells on the screen."""
    import numpy as np
    base, o = m[GFX_AT] | m[GFX_AT + 1] << 8, np.zeros((192, 256), bool)
    for r in range(3, 23):
        for c in range(1, 31):
            t = (base + 8 * m[CODES + 32 * r + c]) & 0xFFFF
            o[8 * r:8 * r + 8, 8 * c:8 * c + 8] = _bits(m[t:t + 8], (8, 8))
    return o


def ring(scr):
    """Layer 2's own bytes."""
    return b''.join(bytes(scr.pages[PG_L2 + k]) for k in range(6))


def ring_view(data, scroll):
    """192 x 256: what Layer 2 shows of its bytes in the view."""
    import numpy as np
    o = np.zeros((192, 256), np.uint8)
    o[24:184, 8:248] = np.roll(np.frombuffer(data, np.uint8).reshape(192, 256), -scroll, 1)[24:184, 8:248]
    return o


def layer2(scr):
    """192 x 256: what Layer 2 shows of the ring in the view, at rest."""
    import numpy as np
    return ring_view(ring(scr), scr.scroll) if scr.layer else np.zeros((192, 256), np.uint8)


def hiding_layer(m):
    """The cells whose ink and paper are one colour, from the screen's own attributes, as Layer 2 must show them."""
    import numpy as np
    o = np.zeros((192, 256), np.uint8)
    for r in range(3, 23):
        for c in range(1, 31):
            i, p = cleanscenery.cell_colours(m[hwaddr.ATTR + 32 * r + c])
            if i == p:
                o[8 * r:8 * r + 8, 8 * c:8 * c + 8] = HIDE[i]
    return o


_OPT = {}


def option_layer(place, view, sheet, found, hidden):
    """What the option's sheet asks of the view from a map column on: 192 x 256 colours, 0 = none; nothing over a hiding cell."""
    import numpy as np
    ms, of, cells, _ = found
    r = of[place]
    if r not in _OPT:                       # one picture a map: 160 lines, 8 pixels a column
        _OPT[r] = np.zeros((160, 8 * ms[r].shape[1]), np.uint8)
        for (x, y), v in cleanscenery.expected(sheet, r, ms[r].ravel().tolist()).items():
            _OPT[r][y, x] = v
    o = np.zeros((192, 256), np.uint8)
    q = _OPT[r][:, 8 * view:8 * view + 240]
    o[24:184, 8:8 + q.shape[1]] = q
    o[hidden > 0] = 0
    return o


_GROUND = {}


def ground_table(m):
    """grounds() of the game in this memory, made once."""
    if not _GROUND:
        _GROUND.update(grounds(lambda a: m[a]))
    return _GROUND


def background(m, body, peek):
    """The main colour round the player on the original's screen (its colour cells and tiles, no figure), a cell to each side."""
    p, _, x, y = body[:4]
    _, wide, high, _ = picture(peek, p)
    base, n = m[GFX_AT] | m[GFX_AT + 1] << 8, [0] * 16
    for r in range(max(3, y - 16 >> 3), min(23, (y + high + 7 >> 3))):
        for c in range(max(1, x - 8 >> 3), min(31, (x + wide + 8 >> 3) + 1)):
            t = (base + 8 * m[CODES + 32 * r + c]) & 0xFFFF
            lit = sum(b.bit_count() for b in m[t:t + 8])
            i, q = cleanscenery.cell_colours(m[hwaddr.ATTR + 32 * r + c])
            n[i] += lit
            n[q] += 64 - lit
    return main_colour(n)


def note(m, R, noted):
    """At the game's one CALL of its drawer: the object it is about to draw, as {its address: (picture, flags, x, y, layer, palette
    offset)}. The word on the stack points just behind the object's word in the table."""
    w = lambda a: m[a] | m[a + 1] << 8
    at, table = w(w(R[12]) - 2), []
    while w(OBJECTS + 2 * len(table)) != 0xFFFF:
        table.append(w(OBJECTS + 2 * len(table)))
    k = table.index(at)
    own = {OBJX: 7}.get(at)
    if own is None:
        n = (at - OBJ0) // OBJ_SIZE
        own = 0 if n < 2 else 1 + m[OPPONENT] if n < 4 else 6 if n < 6 else 7
    noted[at] = (m[at + 1], m[at] & 0x81, 2 * w(at + 2) - 160, m[at + 4] - 80, m[at + 22], own, k)     # 23-byte objects, see OBJ_SIZE


def model_layer(peek, figs, outline=True, cmap=None):
    """192 x 256: the figures as the rule draws them, straight from the game's objects and pictures (no pattern, no sprite):
    palette offset * 16 + index, nearer ones on top. The independent side of the picture check."""
    import numpy as np
    o, paint = np.zeros((192, 256), np.uint8), None
    if cmap:
        paint = {(int(k, 16), b): v for k, e in cmap.items() for b, v in enumerate(e[2]) if v}
    for p, fl, x, y, layer, own, k in sorted(figs.values(), key=lambda f: (f[4], f[6])):
        key = 'image', p, outline, bool(cmap)
        if key not in _PCACHE or paint:
            _PCACHE[key] = image(peek, p, outline, paint), picture(peek, p)[1:3]
        g, (wide, high) = _PCACHE[key]
        ys, xs = np.nonzero(g)
        v = g[ys, xs] | own << 4
        ys, xs = ys - 1, xs - 1                 # the border of one
        xs = (wide - 1 - xs if fl & 1 else xs) + x
        ys = (high - 1 - ys if fl & 0x80 else ys) + y
        on = (ys >= 24) & (ys < 184) & (xs >= 8) & (xs < 248)
        o[ys[on], xs[on]] = v[on]
    return o


# Bytes a hook may leave unlike the original: the drawer's own scratch (every call sets it before it reads it), and, except at the
# composer, the picture buffer (it no longer holds the figures; the next rectangle is composed whole before it is copied).
SCRATCH = ((PICTURE_AT, PICTURE_AT + 2),)
SCRAP = 16                              # not-address: pixels: before a new place the original's last step wipes the ended ground shadow but for two lines
BUF_END = 0xFB00                        # not-address: past the picture buffer


def _diffs(x, y, lo, hi=0x10000, step=256):
    """Addresses lo..hi-1 where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, hi, step):
        if x[b:b + step] != y[b:b + step]:
            out += [a for a in range(b, b + step) if x[a] != y[a]]
    return out


def compare_event(patch, pc, mem, R, scr, now, Sim, speed=0, look=True, found=None):
    """One site, original and patched, from the same state to the instruction after the site's CALL. -> (failures, info)"""
    import numpy as np
    from .simpool import machine
    name, sp0, ret, sites = KIND[pc], R[12], pc + 3, {a for s, _, new in patch.sites for a in range(s, s + 3)}
    info = collections.Counter()
    o = machine(Sim, bytearray(mem), list(R), 'o', copy=True)
    def drawn(sim):
        if sim.registers[24] == FIGURE:
            note(sim.memory, sim.registers, scr.noted)
        else:
            scr.copied(sim.memory)
    if name == 'figure':
        note(mem, R, scr.noted)
    elif name == 'copy' and not mem[SCROLLING]:
        scr.copied(mem)
    before = sum(a[3] >> 7 for a in scr.shown()[0])
    done = _run(o, ret, sp0, now, watch=(STEP_WATCH if name in ('step', 'place') else (), drawn))
    if name in ('place', 'black'):
        scr.noted.clear()
        scr.figs.clear()
        scr.dark = name == 'black'
    if name == 'place':
        scr.place, scr.new = o.memory[AREA], True
    if name in ('copy', 'step') and not (name == 'copy' and mem[SCROLLING]):
        scr.rule(o.memory, ground_table(mem))
    if done is None:
        return [('the original did not return',)], info
    pb = bytearray(mem)
    pb[0:hwaddr.SCREEN] = scr.alt
    for a, _, new in patch.sites:
        pb[a:a + 3] = new
    p = machine(Sim, pb, list(R), 'p', copy=True)
    nm = _Nm(p, scr, speed=speed, t_line=LINE, lines=LINES, line=0)
    nm.real = float(now)
    seen = []
    watch = ((S('local.place.column') + 3,), lambda sim: seen.append((sim.memory[S('local.column.x')], scr.shown()[1][0]))) if name == 'place' else None
    got = _run(p, ret, sp0, now, nm, watch)
    if got is None:
        return [('the hook did not return',)], info
    ro, rp, bad = o.registers, p.registers, []
    # the composer's AF and the drawer's DE (the buffer address, sent to the ROM): loaded again before the game reads them
    free = {'compose': (0, 1), 'figure': (4, 5)}.get(name, ())
    d = [i for i in CMP if i not in free and ro[i] != rp[i]]
    if d:
        bad.append(('registers', d, [ro[i] for i in d], [rp[i] for i in d]))
    if any(v is not None for v in nm.map.values()) or nm.wrong:
        bad.append(('a page left mapped', nm.wrong))
    if nm.nr[7] & 3 != speed:
        bad.append(('the speed is not given back', nm.nr[7]))
    if name == 'step' and kept(o.memory, p.memory, mem, pc == STEP_R):
        bad.append(('the leaving column is not kept',))
    oa, pa = bytes(o.memory), bytes(p.memory)
    lost = _diffs(bytes(scr.alt), pa, P8, 2 * P8)           # the alternate ROM: on the machine these writes are lost
    if lost:
        bad.append(('a hook writes into the ROM area', len(lost), ['%04X' % a for a in lost[:5]]))
    low = min(done[0], got[0])
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN) if not low - 4 <= a < sp0 and a not in sites and not any(lo <= a < hi for lo, hi in SCRATCH)
          and not (name != 'compose' and BUF <= a < BUF_END)]
    if md:
        bad.append(('memory', len(md), ['%04X' % a for a in md[:5]]))
    bad += [(k,) for k in nm.c if k.endswith('!')] + [(k,) for k in scr.c if k.endswith('!')]
    eng = scr.pages[PG_ENG]
    if eng[19]:                                 # asm E_BAD: figures left out
        bad.append(('figures left out', eng[19]))
        eng[19] = 0
    info['patterns loaded'], eng[20] = eng[20], 0           # asm E_UP
    info['extra T'] = int(got[1] - done[1])
    if info['extra T'] > 2 * FRAME:
        bad.append(('more than two frames late', info['extra T']))
    A = hwaddr.ATTR
    info['colour cells the original wrote'] = 0 if name in ('step', 'place', 'black') else sum(oa[A + k] != mem[A + k] for k in range(hwaddr.ATTR_SIZE))
    info['colour cells unlike the original'] = sum(oa[A + k] != pa[A + k] for k in range(hwaddr.ATTR_SIZE))
    if name in ('figure', 'compose'):
        return bad, info
    attrs, clip = scr.shown()
    info['sprites'] = sum(a[3] >> 7 for a in attrs)
    if name == 'black':
        if info['sprites']:
            bad.append(('figures left on when the view goes black', info['sprites']))
        if scr.layer:
            bad.append(('Layer 2 left on when the view goes black',))
        return bad, info
    pal, want = scr.outline(), outline_colour(scr.ground)
    if pal != {16 * k + 3: want for k in range(8)}:
        bad.append(('the outline has not the colour of the place', '%02X' % want, {k: '%02X' % v for k, v in pal.items() if v != want}))
    if clip != [8, 247, 24, 183]:
        bad.append(('the sprite window is not the view', clip))
    if name == 'place':
        late = [(x, c) for x, c in seen if before and c != 8 * x + 8]
        info['columns of a new place under old figures'] = len(seen) * bool(before)
        if info['sprites']:
            bad.append(('old figures left on in a new place', info['sprites']))
        if late:
            bad.append(('the old figures do not go with the painted columns', late[:4]))
    if look:
        spr = sprite_layer(attrs, scr.pattern, clip)
        ink, back, v = screen_ink(oa), scenery_ink(oa), spr & 15
        miss, extra = ink & ~back & (v != 1) & (hiding_layer(oa) == 0), (v == 1) & ~ink       # ink on its own colour shows nothing
        info['pictures compared'], info['line pixels'] = 1, int((v == 1).sum())
        info['cells under figures'] = int(spr[24:184, 8:248].reshape(20, 8, 30, 8).any(axis=(1, 3)).sum())
        info['line pixels under a nearer outline'], info['line pixels in a gap of a nearer one'] = int(miss.sum()), int(extra.sum())
        entered = name == 'copy' and scr.pages[PG_OPT][5] != oa[AREA]
        if entered:                             # through a door: the game's last copy already reads the new place's tile pictures,
            info['copies after a door, scenery not readable'] = 1       # so scenery_ink cannot tell; model_layer below still can
        elif (miss & (v == 0)).any():
            ys, xs = np.nonzero(miss & (v == 0))
            if name == 'step' and not scr.figs and len(ys) <= SCRAP and ys.max() - ys.min() < 2:
                info['pixels of an ended shadow the original leaves behind'] = len(ys)
            else:
                bad.append(('a figure of the original is missing', len(ys), (int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max()))))
        if not entered and not scr.dark and OBJ0 in scr.figs and oa[AREA] == scr.place:
            info['pictures with the background\'s colour measured'] = 1
            info['pictures with the outline in it'] = int(background(oa, scr.figs[OBJ0], lambda a: mem[a]) == scr.ground)
        model = model_layer(lambda a: mem[a], scr.figs, patch.outline, patch.cmap)
        if (spr != model).any():
            bad.append(('the sprites are not the figures the game drew', int((spr != model).sum()), [f[:4] for f in scr.figs.values()]))
    l2, hid = layer2(scr), hiding_layer(oa)
    if scr.layer and ((l2 >= 16) * l2 != hid).any() or not scr.layer and hid.any() and info['sprites']:
        bad.append(('a hiding cell is not over the figures', int(((l2 >= 16) * l2 != hid).sum()), oa[AREA], oa[VIEW]))
    info['hiding pixels'] = int((hid > 0).sum())
    if scr.layer:
        want = None
        if patch.clean and name != 'copy':
            place, view = scr.pages[PG_OPT][5], scr.pages[PG_OPT][4]        # asm V_AREA, CR_COL: the ring's own
            want = option_layer(place, view, patch.sheet, found, hid)
            if place != oa[AREA]:               # the last step before a new place: its first column, unpainted until the place is
                info['steps into a new place'] = 1
                want[:, slice(240, 248) if pc == STEP_R else slice(8, 16)] = 0
            elif view != oa[VIEW]:
                bad.append(('the ring is not at the game\'s column', view, oa[VIEW]))
        low16 = (l2 < 16) * l2
        if want is not None:
            info['views of the option'], info['pixels of the option'] = 1, int((want > 0).sum())
            if (low16 != want).any():
                bad.append(('the view is not the Clean scenery sheet\'s', int((low16 != want).sum()), oa[AREA], oa[VIEW]))
        elif not patch.clean and low16.any():
            bad.append(('the default build repaints scenery', int((low16 > 0).sum())))
    return bad, info


def kept(o, p, before, right):
    """The column that leaves is in column 0 or 31, colours too; then the two columns are given back to the comparison."""
    bad = 0
    for r in range(3, 23):
        for a in [hwaddr.SCREEN | (r & 24) << 8 | k << 8 | (r & 7) << 5 for k in range(8)] + [hwaddr.ATTR + 32 * r]:
            bad += p[a + (0 if right else 31)] != before[a + (1 if right else 30)]
            p[a], p[a + 31] = o[a], o[a + 31]
    return bad


class Reckoner:
    """Where the view and the player must be, frame by frame, from the steps and the figures the game drew; smooth False (the option):
    always at rest. back: Layer 2 at rest with the column that left beside it."""

    def __init__(self, smooth=True, every=6):
        self.smooth, self.every, self.grounds, self.back = smooth, every, {}, None
        self.view = self.hero = self.was_v = self.was_h = 0
        self.n, self.k, self.figs, self.steps, self.rest, self.made, self.n_glide = GLIDE, COUNTED, {0: {}}, [], 0, 0, 0

    def way(self, old, new, peek):
        """What the middle of the player's body and head moved on the screen; None: a jump of another kind."""
        def mid(figs):
            f = [next((q for q in figs.values() if q[6] == k), None) for k in (0, 1)]
            return None if None in f else sum(q[2] + (picture(peek, q[0])[1] - 16) // 2 for q in f)
        a, b = mid(old), mid(new)
        if a is None or b is None or abs(a - b) > 24:
            return None
        s = (a - b) // 2
        return 0 if -2 <= s <= 2 else s

    def step(self, to, old, new, peek):
        slow = GLIDE < self.k < COUNTED
        self.n, self.k = self.k if slow else GLIDE, 0
        self.view = max(-EDGE, min(EDGE, to + self.was_v))
        w = self.way(old, new, peek)
        self.hero = self.view if w is None else w + self.was_h
        if not self.smooth:
            self.view = self.hero = 0

    def cut(self):
        self.view = self.hero = self.was_v = self.was_h = 0
        self.k = COUNTED

    def frame(self):
        """The next frame: (view, player), exact."""
        self.k = min(self.k + 1, COUNTED)
        left = max(self.n - self.k, 0) / self.n
        v, h = self.view * left, self.hero * left
        near = lambda q: int(abs(q) + 0.5) * (1 if q > 0 else -1)
        self.was_v, self.was_h = near(v), near(h)
        return v, h


def beside(old, new, right):
    """Layer 2 at rest after a step, 192 x 256, the column that left the view at x 0-7 or 248-255."""
    o = new.copy()
    o[:, 0:8] = old[:, 8:16] if right else 0
    o[:, 248:256] = 0 if right else old[:, 240:248]
    return o


def follow(scr, mem, patch, cutting, info):
    """The frames shown since the last event against the reckoning. -> failures"""
    import numpy as np
    bad, rk = [], scr.rk
    for s in scr.samples:
        while rk.steps and rk.steps[0][0] <= s['t']:
            rk.rest, rk.made, rk.back = rk.steps[0][1:4]
            rk.step(*rk.steps.pop(0)[4:])
        v, h = rk.frame()
        ula, l2, applied, clip = s['ula'], s['l2'], s['applied'], s['clip']
        info['frames shown'] += 1
        info['frames of a glide'] += bool(v or h)
        if abs(ula - v) > 0.51:                 # not-address: whole pixels
            bad.append(('shown: the view is not in its place', ula, round(v, 2)))
        if scr.layer and not cutting:
            if s8((rk.rest - l2) & 255) != ula:
                bad.append(('shown: Layer 2 is not with the view', s8((rk.rest - l2) & 255), ula))
            if s['ring'] and rk.back is not None:
                want = np.zeros((192, 256), np.uint8)
                want[24:184, 8:248] = np.roll(rk.back, ula, 1)[24:184, 8:248]
                got = ring_view(s['ring'], l2)
                info['gliding views of Layer 2 compared'] += 1
                info['colour pixels in them'] += int((want > 0).sum())
                if (got != want).any():
                    bad.append(('shown: the gliding Layer 2 is another picture', int((got != want).sum()), (rk.k, ula)))
        if applied in rk.grounds:
            info['frames with the outline\'s colour checked'] += 1
            if s['pal'] != {16 * k + 3: rk.grounds[applied] for k in range(8)}:
                bad.append(('shown: the outline has another colour', '%02X' % rk.grounds[applied]))
        if applied < rk.made and rk.k == 1:
            info['figures a frame after the view'] += 1
        elif (v or h) and not scr.dark and clip == [8, 247, 24, 183] and applied in rk.figs:
            rk.n_glide += 1
            if rk.n_glide % rk.every == 0:
                at = {a: f[:2] + (f[2] + (rk.was_h if f[6] in HERO else ula),) + f[3:] for a, f in rk.figs[applied].items()}
                want = model_layer(lambda a: mem[a], at, patch.outline, patch.cmap)
                got = sprite_layer(s['attrs'], scr.pattern, clip)
                info['gliding pictures compared'] += 1
                if (got != want).any():
                    bad.append(('shown: the gliding figures are not in their places', int((got != want).sum()), (rk.k, rk.was_v, rk.was_h)))
    scr.samples.clear()
    return bad


def hook_event(patch, pc, mem, R, scr, now, Sim, **k):
    """compare_event, and (scr.rk) every frame shown before and in it against the Reckoner. -> (failures, info)"""
    name, rk, more, seen = KIND[pc], scr.rk, [], collections.Counter()
    scr.moved.clear()
    scr.run(now)
    if rk:
        old, n, was = dict(scr.figs), scr.lists, layer2(scr) if name == 'step' and scr.layer else None
        more += follow(scr, mem, patch, False, seen)
    bad, info = compare_event(patch, pc, mem, R, scr, now, Sim, **k)
    if rk:
        if scr.lists != n:
            for d, v in ((rk.figs, dict(scr.figs)), (rk.grounds, outline_colour(scr.ground))):
                for a in [a for a in d if a <= scr.lists - 4]:
                    del d[a]
                d[scr.lists] = v
        if name == 'step' and scr.moved:
            right = pc == STEP_R
            rk.steps.append(scr.moved[0] + (scr.lists, None if was is None else beside(was, layer2(scr), right), STEP if right else -STEP,
                                            old, dict(scr.figs), lambda a: mem[a]))
        more += follow(scr, mem, patch, name in ('place', 'black'), seen)
        if name in ('place', 'black'):
            rk.cut()
            rk.rest, rk.back = scr.scroll, None
        info.update(seen)
    return more + bad, info


SHOWN = ('frames shown', 'frames of a glide', 'gliding pictures compared', 'gliding views of Layer 2 compared', 'colour pixels in them',
         'frames with the outline\'s colour checked', 'figures a frame after the view')
NEG_FRAMES = 6000                       # not-address: frames; the first pillar and opponent come after 2,000, whatever the run's own window


class _Caught(Exception):
    pass


def verify(patch, rzx_path, stop=None, collect=0, progress=None, pixels=12, first=False):
    """Replay the original; at every figure, composed rectangle, copy, scroll step, new place and blackout run original and
    patched from the same state and compare registers (R included), memory, speed and the picture the player sees (every
    pixels-th copy or step, every place). first: stop at the first failure (the broken builds). -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    Sim, scr, st = _rw(), Screen(patch), {'frame': 0, 'skip': None, 'n': 0}
    flat = [None]
    scr.rk = Reckoner(patch.smooth, 1 if first else 6)
    vis = [0, 0, 0]
    hits = collections.Counter()

    def on_pc(pc, sim):
        hits[pc] += 1
        r = sim.registers
        if st['skip']:
            if (pc, r[12]) == st['skip']:
                st['skip'] = None
            return
        if pc not in KIND:
            return
        name, R, mem = KIND[pc], list(r), flat64(sim.memory)
        if flat[0] is None and patch.clean:
            flat[0] = maps(lambda a: mem[a])
        if name in ('step', 'place'):
            st['skip'] = (pc + 3, R[12])
        now = st['frame'] * FRAME + R[25] % FRAME
        if collect and name != 'compose' and c['collected ' + name] < collect and (st['frame'] > 200 or name == 'place'):
            c['collected ' + name] += 1
            rk, scr.rk = scr.rk, None
            states.append((pc, R, bytes(mem), copy.deepcopy(scr), now))
            scr.rk = rk
        st['n'] += name in ('copy', 'step')
        was = scr.ground
        bad, info = hook_event(patch, pc, mem, R, scr, now, Sim, look=name == 'place' or st['n'] % pixels == 0, found=flat[0])
        c['changes of the outline'] += scr.ground != was
        c[name] += 1
        c['extra T ' + name] += info['extra T']
        c['worst extra T ' + name] = max(c['worst extra T ' + name], info['extra T'])
        c['most sprites'] = max(c['most sprites'], info['sprites'])
        vis[0] += info['cells under figures']
        vis[1] += info['colour cells unlike the original']
        vis[2] += info['colour cells the original wrote']
        for k in ('patterns loaded', 'pictures compared', 'line pixels', 'line pixels under a nearer outline', 'hiding pixels',
                  'views of the option', 'steps into a new place', 'pixels of the option', 'columns of a new place under old figures', 'line pixels in a gap of a nearer one', 'pixels of an ended shadow the original leaves behind',
                  'copies after a door, scenery not readable', 'pictures with the background\'s colour measured', 'pictures with the outline in it', *SHOWN):
            c[k] += info[k]
        for b in bad:
            k = '%s: %s!' % (name, str(b[0]).rstrip('!'))
            c[k] += 1
            if len(ex[k]) < 5:
                ex[k].append((st['frame'],) + tuple(b[1:]))
            if first:
                raise _Caught

    def frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)
    try:
        fc, err = RZ.trace(rzx_path, set(KIND) | {a + 3 for a in KIND} | set(INTERIORS) | set(HOOKS), on_pc, stop=stop, on_frame_end=frame_end)
    except _Caught:
        return c, dict(ex)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b]:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['hooks never run'] = sum(not hits[a] for a in HOOKS)
    c['lists shown'] = scr.c['lists shown']
    c['visible cells under figures'], c['visible cells unlike the original'], c['visible cells the original wrote'] = vis
    c['extra T in all'] = sum(v for k, v in c.items() if k.startswith('extra T ') and k != 'extra T in all')
    return (c, dict(ex), states) if collect else (c, dict(ex))


def unit_tests(patch, states):
    """Every collected state again at the four speeds; then a blackout and a new place from each state with figures on show (the
    recording has few): every sprite off, the old figures gone column by column."""
    c, Sim = collections.Counter(), _rw()
    for pc, R, mem, scr, now in states:
        found = maps(lambda a: mem[a]) if patch.clean else None
        kinds = [pc] + ([DARK, PLACE] if KIND[pc] in ('copy', 'step') else [])
        for at in kinds:
            for speed in range(4):
                s = copy.deepcopy(scr)
                fresh = Screen(patch)
                s.alt = fresh.alt                       # the hooks of this patch (a broken build's, for the negatives)
                r = list(R)
                r[24] = at
                bad, info = hook_event(patch, at, mem, r, s, now, Sim, speed=speed, found=found)
                c['cases' if at == pc else 'hide cases'] += 1
                if at == DARK and scr.figs:             # the game draws on, black on black: nothing may show
                    eng, was = s.pages[PG_ENG], scr.pages[PG_ENG]
                    for k in range(0, 96, 8):           # asm STATE -> NEWF: the figures on show before, noted again
                        eng[0xA0 + k:0xA8 + k] = was[0x40 + k:0x48 + k]
                        eng[0xA5 + k] = int(was[0x40 + k] > 0)
                    s.noted.update(scr.figs)
                    black = bytearray(mem)
                    black[hwaddr.ATTR + 96:hwaddr.ATTR + 736] = bytes(640)
                    r[24] = RECT
                    more, _ = hook_event(patch, RECT, black, r, s, now + FRAME, Sim, speed=speed, found=found)
                    bad += more
                    c['black screen cases'] += 1
                for b in bad:
                    c['%s: %s!' % (KIND[at], str(b[0]).rstrip('!'))] += 1
    return c


def ground_cases(patch, states):
    """The outline's colour in every place, the recording's and the others: a copy with the player in a place's first view and at
    both sides of every border, walked over it and back; the palette the list writes against the table. -> Counter"""
    c, Sim = collections.Counter(), _rw()
    at = next(((R, mem, scr, now) for pc, R, mem, scr, now in states
               if pc == RECT and not mem[SCROLLING] and not scr.dark and OBJ0 in scr.figs), None)
    if at is None:
        return c
    R, mem, scr0, now = at
    table, seen = ground_table(mem), set()
    from .simpool import machine
    for a in range(NAREA):
        t = table[a]
        if t in seen:
            continue
        seen.add(t)
        s = copy.deepcopy(scr0)
        eng = s.pages[PG_ENG]
        s.alt = Screen(patch).alt
        s.pages[PG_HID][:] = patch.extra_banks[PG_ENG // 2][P8:]
        eng[32], eng[33] = a, 1                              # not-address: asm E_AREA, E_NEW
        s.place, s.new, last = a, True, len(t) - 30          # not-address: the view's columns
        walk = list(range(0, last + 1, 2))
        for step, view in enumerate(walk + walk[::-1]):
            m = bytearray(mem)
            m[0:hwaddr.SCREEN] = s.alt
            for q, _, new in patch.sites:
                m[q:q + 3] = new
            m[AREA], m[VIEW] = a, view
            eng[0xA5] = 1                                    # not-address: asm NEWF: the player's body noted again
            eng[0xA0:0xA5], eng[0xA6:0xA8] = eng[0x40:0x45], eng[0x46:0x48]        # not-address: asm STATE
            s.run(now)
            r = list(R)
            r[24] = RECT
            p = machine(Sim, m, r, 'p', copy=True)
            nm = _Nm(p, s, speed=0, t_line=LINE, lines=LINES, line=0)
            nm.real = float(now)
            if _run(p, RECT + 3, R[12], now, nm) is None:
                c['ground: the hook did not return!'] += 1
                break
            was = s.ground
            s.rule(m, table)
            want = outline_colour(s.ground)
            c['forced places'] += 1
            c['forced crossings'] += step > 0 and was != s.ground
            c['colour %02X' % want] += 1
            c['ground: the outline has not the colour of the place!'] += s.outline() != {16 * k + 3: want for k in range(8)}
            now += FRAME if step % 5 else 4000               # not-address: T: now and then a list is replaced before its line
    return +c


def _rom_with(patch, old, new, at=0):
    code = bytearray(patch.rom_code)
    i = code.find(old, at)
    if i < 0:
        raise ValueError('negative control: bytes %s not in the hooks' % old.hex())
    code[i:i + len(old)] = new
    return bytes(code)


def negative_patches(patch):
    """[(name, broken build)]: each must fail."""
    q, code = S, patch.rom_code
    at = code.index(b'\xCD' + patch.syms['hlib_r_set'].to_bytes(2, 'little'), patch.syms['h_pic'] - ROM_ORG)
    r = bytearray(code)
    r[at - 1] = (r[at - 1] + 1) & 0x7F            # h_pic's correction of R, one too many
    kind = b'\x3A' + OPPONENT.to_bytes(2, 'little')
    out = [('sprites never shown', dict(skip=[RECT, q('local.step.right.rect'), q('local.step.right.low'), q('local.step.left.rect'),
                                              q('local.step.left.low'), PLACE, q('local.place.column')])),
           ('figures left in the buffer', dict(skip=[FIGURE])),
           ('figures left on in the black', dict(skip=[DARK])),
           ('figures on the black screen', dict(rom_code=_rom_with(patch, b'\x3A\x1C\x00\xB7\xC0', b'\x3A\x1C\x00\xB7\x00'))),
           ('old figures stay over a new place', dict(skip=[q('local.place.column')])),
           ('pillars behind the figures', dict(hide=bytes(P8))),
           ('the place\'s colour not followed', dict(rom_code=_rom_with(patch, b'\x3A\x40\x00\xB7\xC8', b'\x3A\x40\x00\xB7\xC9'))),
           ('the outline changes to and fro at a border', dict(rom_code=_rom_with(patch, b'\xCB\x79\xC0', b'\xCB\x79\x00'))),
           ('the opponent in another colour', dict(rom_code=_rom_with(patch, kind, b'\x3E\x07\x00'))),
           ('R not handed back', dict(rom_code=bytes(r)))]
    return [(n, Patch(**k)) for n, k in out]


# The glide's planted faults: symbol, the bytes near it, what replaces them. Only the replay sees them.
GLIDE_FAULTS = {
    'the view on the wrong side': ('sm_band', b'\xED\x44', b'\0\0'),                   # NEG
    'Layer 2 left behind': ('sm_band', b'\x84\xDD', b'\0\xDD'),                       # ADD A,H
    'the player goes with the view': ('sm_whose', b'\x48', b'\0'),                    # LD C,B
    'the leaving column not kept': ('sm_step', b'\x2D\x77', b'\x2D\0'),
    'one frame, then rest': ('sm_tail', b'\xFE\x0C\x30', b'\xFE\x0C\x18'),
    'bit 8 of X left out': ('sm_sprites', b'\xE6\1\xB6', b'\xE6\0\xB6'),
    'what was left forgotten': ('sm_step', b'\x3A\x2E\0\x81', b'\x3A\x2E\0\x79')}


def glide_fault(name, **k):
    sym, old, new = GLIDE_FAULTS[name]
    p = Patch(**k)
    return name, Patch(rom_code=_rom_with(p, old, new, p.syms[sym] - ROM_ORG), **k)


def _unlike(told, **k):
    """A build whose data are not what it is checked as."""
    p = Patch(**k)
    for a, v in told.items():
        setattr(p, a, v)
    return p


def option_negatives(patch):
    """The broken builds of a set of options, for the replay alone: the glide with the option Clean scenery, no outline, the game's own steps."""
    k = dict(clean=patch.clean, outline=patch.outline, smooth=patch.smooth)
    say = ', '.join(n for n, on in ((cleanscenery.MENU, patch.clean), (figoutline.MENU, not patch.outline), (STEPS_MENU, not patch.smooth)) if on)
    out = [glide_fault(n, **k) for n in (GLIDE_FAULTS if not say else ('Layer 2 left behind', 'one frame, then rest') if patch.smooth else ())]
    if not patch.outline:
        out.append(('an outline all the same', _unlike(dict(outline=False), **dict(k, outline=True))))
    if not patch.smooth:
        out.append(('the view still glides', _unlike(dict(smooth=False), **dict(k, smooth=True))))
    if patch.clean and not patch.outline:
        out.append(('the scenery not clean', _unlike(dict(clean=True, sheet=patch.sheet), **dict(k, clean=False))))
    return [(n + (' (%s)' % say if say else ''), p) for n, p in out]


def clean_negatives(patch):
    sheet = json.loads(json.dumps(patch.sheet))
    sheet['rooms'] = {k: v[::2] for k, v in sheet['rooms'].items()}
    return [('clean: half of the sheet\'s cells left out', Patch(clean=True, sheet=sheet))]


def paint_unit(z80, nex):
    """A painted build differs from the plain one in the pattern banks and the records only; no paint gives the same file."""
    c = collections.Counter()
    data = open(nex, 'rb').read()
    peek = nex_peek(data)
    _, _, _, src = picture(peek, 1)
    cmap = {}
    for a, b in sorted(src.values())[:200]:
        e = cmap.setdefault('%04X' % a, [peek(a), 0, [0] * 8])
        e[2][b] = 9
    same, _ = recolour(data, load_colours())
    new, info = recolour(data, cmap)
    c['paint cases'] = 3
    figs = paint_figures(data)
    c['a pattern belongs to no picture!'] += {n for _, q in figs.values() for n in q if n is not None} != set(range(len(patterns(peek)[1])))
    c['no paint changes the build!'] += same != data
    c['paint changes nothing!'] += new == data
    c['paint changes other banks!'] += not set(info['banks changed']) <= {PG_ENG // 2} | {PG_PAT // 2 + k for k in range(PAT_PAGES // 2)}
    return +c


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch):
    """Boot the .nex with and without NEXLOAD to the snapshot's own PC: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (its sites patched), the start-up tail's place too."""
    return [(k,) + tuple(b) for k in (False, True) for b in enginekit.restored_boot_check(nex, z80, patch, nexload=k)]


VIS_METHOD = ('colour cells of the view after every event of the replay, original against hook build; cells checked = the cells '
              'under the figures of the pictures compared')
VIS_ZERO = 'the one drawer 0xBC18 and the copiers write pixels only: a figure takes the ink of the cell it is in, no cell ever holds a figure colour'


BUILDS = {'plain': ('', dict(hooks=False)), 'sprites': ('_sprites', {}), 'noout': ('_nooutline', dict(outline=False)), 'clean': ('_clean', dict(clean=True)),
          'cleannoout': ('_clean_nooutline', dict(clean=True, outline=False)), 'steps': ('_steps', dict(smooth=False)),
          'cleansteps': ('_clean_steps', dict(clean=True, smooth=False)), 'stepsnoout': ('_steps_nooutline', dict(outline=False, smooth=False)),
          'all': ('_clean_steps_nooutline', dict(clean=True, outline=False, smooth=False))}


def options_apart(made):
    """Each build of several options is the default with each option's own bytes, and no two options touch the same byte: so a player
    may switch them in any combination. -> problems"""
    import numpy as np
    b = {k: np.frombuffer(open(f, 'rb').read(), np.uint8) for k, f in made.items() if k != 'plain'}
    if len({len(v) for v in b.values()}) > 1:
        return ['the builds are not of one length']
    own = {k: b[k] != b['sprites'] for k in ('noout', 'clean', 'steps')}
    bad = ['%s and %s change the same bytes' % (x, y) for x, y in (('noout', 'clean'), ('noout', 'steps'), ('clean', 'steps')) if (own[x] & own[y]).any()]
    bad += ['%s changes nothing' % k for k, v in own.items() if not v.any()]
    for k, parts in (('cleannoout', ('clean', 'noout')), ('cleansteps', ('clean', 'steps')), ('stepsnoout', ('steps', 'noout')), ('all', tuple(own))):
        want = b['sprites'].copy()
        for x in parts:
            want[own[x]] = b[x][own[x]]
        if (want != b[k]).any():
            bad.append('%s is not its options together' % k)
    return bad


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (every figure -> sprites; lists by the Copper; hiding cells on Layer 2)' % ENGINE)
    ok, made = True, {}
    for key, (tag, kw) in BUILDS.items():
        made[key] = os.path.join(out, name + tag + '.nex')
        zt.convert(z80, made[key], TAIL, True, quiet=True, patch=Patch(**kw))
        bad = boot_check(made[key], z80, Patch(**kw))
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % ({'plain': 'Plain', 'sprites': 'Sprites'}.get(key, 'Option'), os.path.basename(made[key]),
                                        hashlib.md5(open(made[key], 'rb').read()).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    lost = os.path.join(out, name + '_negative.nex')    # a broken build: the tail left in the game's code
    zt.convert(z80, lost, TAIL, True, quiet=True, patch=Patch(restore=False))
    tail_seen = bool(boot_check(lost, z80, Patch(restore=False)))
    os.remove(lost)
    say('Negative  : the start-up tail left in the game: %s' % ('caught' if tail_seen else 'MISSED'))
    apart = options_apart(made)
    ok = ok and not apart
    say('Options   : %s, %s, %s: no byte in common, every combination is its parts together -> %s' % (
        figoutline.MENU, cleanscenery.MENU, STEPS_MENU, 'PASS' if not apart else 'FAIL %s' % apart))
    f = {k: os.path.basename(v) for k, v in made.items()}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as h:
        json.dump(dict(default=f['sprites'], plain=f['plain'], colours=cleanscenery.outputs(f['clean']),
                       toggles=dict(figoutline.toggle(f['noout'], colours=cleanscenery.outputs(f['cleannoout'])), **{STEPS_MENU: {
                           'logic': False, 'what': STEPS_WHAT, 'default': f['steps'], 'loading': None, 'colours': cleanscenery.outputs(f['cleansteps'])}}),
                       other=[f['stepsnoout'], f['all']]), h, indent=1)
    quick, outcomes, hides = getattr(a, 'quick', None), {'the start-up tail left in the game': tail_seen}, 0
    fails = lambda c: {k: v for k, v in c.items() if k.endswith('!') and v}
    for r in list(a.rzx or []):
        for title, kw, stop in (('Verify', {}, quick), (cleanscenery.MENU, dict(clean=True), quick), (figoutline.MENU, dict(outline=False), min(quick or 3000, 3000)),
                                (STEPS_MENU, dict(smooth=False), min(quick or 3000, 3000)),
                                (cleanscenery.MENU + ' + ' + figoutline.MENU, dict(clean=True, outline=False), min(quick or 3000, 3000)),
                                ('all three', dict(clean=True, outline=False, smooth=False), min(quick or 3000, 3000))):
            patch = _applied(Patch(**kw), z80)
            _OPT.clear()
            c, ex, states = verify(patch, r, stop=stop, collect=2, progress=getattr(a, 'progress', None))
            bad = fails(c)
            ok = ok and not bad and c['figure'] > 0 and (not patch.clean or c['views of the option'] > 0)
            say('%-10s: %s%d frames; %s; pictures compared %d (line pixels %d, under a nearer outline %d, in a gap of a nearer one %d); most sprites %d -> %s' % (
                'Verify' if title == 'Verify' else 'Option', '' if title == 'Verify' else title + ': ', c['frames'],
                ', '.join('%s %d' % (k, c[k]) for k in sorted(set(KIND.values()))), c['pictures compared'], c['line pixels'],
                c['line pixels under a nearer outline'], c['line pixels in a gap of a nearer one'], c['most sprites'], 'IDENTICAL' if not bad else 'FAILED %s' % bad))
            moves = c['frames of a glide'] > 0 and c['gliding pictures compared'] > 0 and c['gliding views of Layer 2 compared'] > 0
            still = not c['frames of a glide'] and c['frames shown'] > 0 and c['step'] > 0
            ok = ok and (moves if patch.smooth else still) and c['frames with the outline\'s colour checked'] > 0
            say('            shown: %d frames, %d of a glide; gliding pictures compared %d, gliding views of Layer 2 %d (%d colour pixels), frames with the outline\'s colour %d; '
                'the figures a frame after the view at %d of %d steps' % (
                    c['frames shown'], c['frames of a glide'], c['gliding pictures compared'], c['gliding views of Layer 2 compared'], c['colour pixels in them'],
                    c['frames with the outline\'s colour checked'], c['figures a frame after the view'], c['step']))
            for k, v in ex.items():
                say('            %s: %s' % (k, str(v)[:200]))
            say('            extra T: %s; in all %d (%.3f %% of the frames)%s' % (
                ', '.join('%s %d (worst %d)' % (k, c['extra T ' + k] / max(c[k], 1), c['worst extra T ' + k]) for k in sorted(set(KIND.values()))),
                c['extra T in all'], 100 * c['extra T in all'] / FRAME / max(c['frames'], 1),
                '; views of the option %d' % c['views of the option'] if patch.clean else ''))
            if title == 'Verify':
                vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells under figures'], c['visible cells unlike the original'],
                                         c['visible cells the original wrote'], '' if c['visible cells the original wrote'] else VIS_ZERO)
                ok = ok and vc.get('status') != 'fail'
                say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
                    VIS_METHOD, c['visible cells under figures'], c['visible cells unlike the original'], c['visible cells the original wrote'], VIS_ZERO))
            if patch.outline:
                u = unit_tests(patch, states)
                ok = ok and not fails(u) and u['hide cases'] > 0 and u['black screen cases'] > 0
                hides += u['hide cases']
                say('Unit      : %d cases, %d hide cases, %d on the black screen (four speeds) -> %s' % (u['cases'], u['hide cases'], u['black screen cases'], 'PASS' if not fails(u) else 'FAIL %s' % fails(u)))
                g = ground_cases(patch, states)
                reached = {k[7:] for k in g if k.startswith('colour ')}
                ok = ok and not fails(g) and reached == {'%02X' % outline_colour(v & 15) for t in _GROUND.values() for v in t}
                say('Outline   : %d forced places and views, %d crossings, colours %s -> %s; in the replay %d changes; the main colour round the player on the original\'s screen: '
                    'the same in %d of %d pictures' % (g['forced places'], g['forced crossings'], ' '.join(sorted(reached)), 'PASS' if not fails(g) else 'FAIL %s' % fails(g),
                                                       c['changes of the outline'], c['pictures with the outline in it'], c['pictures with the background\'s colour measured']))
                ok = ok and c['pictures with the outline in it'] >= 0.9 * c['pictures with the background\'s colour measured'] > 0
                for n, p in clean_negatives(patch) if patch.clean else negative_patches(patch) if patch.smooth else ():
                    _applied(p, z80)
                    _OPT.clear()
                    k = (sum(fails(unit_tests(p, states)).values()) or sum(fails(ground_cases(p, states)).values()) or
                         sum(fails(verify(p, r, stop=NEG_FRAMES, first=True, pixels=4)[0]).values()))
                    outcomes[n] = outcomes.get(n) or bool(k)
                    say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED'))
            for n, p in option_negatives(patch):
                _applied(p, z80)
                _OPT.clear()
                k = fails(verify(p, r, stop=NEG_FRAMES, first=True, pixels=1)[0])
                outcomes[n] = bool(k)
                say('Negative  : %s: %s -> %s' % (n, str(k)[:160], 'caught' if k else 'MISSED'))
        pu = paint_unit(z80, made['sprites'])
        ok = ok and not fails(pu)
        say('Paint     : %d cases -> %s' % (pu['paint cases'], 'PASS' if not fails(pu) else 'FAIL %s' % fails(pu)))
    if a.rzx:
        ok = ok and hides > 0
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv):
    """python -m nexclash.fist_ii_the_legend_continues sheet SPRITE_BUILD.nex STEM: the painting sheet of the build's own memory;
    option SPRITE_BUILD.nex PICTURE.png: the Clean scenery sheet, every map, the game left, the sheet right."""
    if len(argv) != 3 or argv[0] not in ('sheet', 'option'):
        raise SystemExit(_main.__doc__)
    peek = nex_peek(open(argv[1], 'rb').read())
    print('%d pictures' % sheets(peek, argv[2]) if argv[0] == 'sheet' else option_picture(peek, argv[2]))


if __name__ == '__main__':
    import sys
    _main(sys.argv[1:])
