"""Karnov (48K) - engine 'karnov': every figure of the plot loop as 16 x 16 hardware sprites.
Facts and decisions: games/karnov.md; hooks: asm/karnov_hooks.asm; places: docs/sites/karnov.json.

The game composes a frame in a back buffer (19 rows of 32 cells, one 8-byte cell after another) and an attribute map (one
byte per cell); a copier writes both to the screen. Its figure plotter pops a COMPILED stream (one record per cell: a code
address as the opcode, then the cell's data words) and stores the cells into the buffer. The first part of this module is the
build-time decoder of that stream (proved against every plot of the recording); the second turns every known figure into
16 x 16 chunks (two 4-bit patterns per 256-byte row, uploaded through the shared content cache) and holds the replay that
verifies the hooks against the original game.
"""
import collections
import copy
import json
import os

from . import figoutline, hwaddr, runchecks, sitetable, startpics
from .detectors import is_karnov      # noqa: F401  (the registry's detector)

T = sitetable.load('karnov')
SITE = T.site
FRAME_TABLE, SCROLL_X, SCROLL_Y = SITE('local.sprite.frame.table'), SITE('local.scroll.x'), SITE('local.scroll.y')
BUF, BUF_END, AMAP = SITE('local.back.buffer'), SITE('local.back.buffer.end'), SITE('local.attr.map')
ENT_FIRST = SITE('local.entity.first')
SP_SAVE, HL_SAVE, FLASH = SITE('local.plot.sp'), SITE('local.plot.hl'), SITE('local.flash.cells')
BEGIN, NOTE, WAIT, THIRD = SITE('local.plot.begin'), SITE('local.plot.note'), SITE('local.frame.wait.halt'), SITE('local.copier.third')
CELLS, WIPE, HERO = SITE('local.copier.colours'), SITE('local.screen.wipe'), SITE('local.hero.record')
BOLTS, LAST_BOLT = SITE('local.hero.bolts'), SITE('local.hero.bolts.last')
LAST_THIRD = 0x50                       # not-address: high byte of the display's last third, in A at THIRD
PLOTTER = SITE('plotter.entry')
LOOKUP, TAIL_ADDR = SITE('local.sprite.frame.lookup'), SITE('local.tail.free')
T_END, T_ROW, T_SKIP, T_TAB, T_AND = (SITE('local.op.' + n) for n in ('end', 'row', 'skip', 'tab', 'and'))
ATTR_OPS = {SITE('local.op.attr_%02x' % v): v for v in (0x01, 0x41, 0x03, 0x43, 0x04, 0x44, 0x05, 0x45, 0x06, 0x46, 0x07, 0x47, 0x02, 0x42)}
R_STORE, R_MASKOR, R_MASK = (SITE('local.routine.' + n) for n in ('store', 'maskor', 'mask'))
NTYPES, NFRAMES, NSPR = 41, 4, 48       # not-address: figure types and frames the tables hold, list entries
ROM_ORG, PAGE_BASE = 0x2100, 0x2000     # not-address: the hooks' origin and the page's address (MMU slot 1)
SETUP_ORG = 0xD000                      # not-address: the loader stub's setup origin
REGBLOCK = 0x3A00                       # not-address: the 20-byte register block the stub writes (free in the page)
ALT_PAGE, DATA_PAGE0, NDATA = 24, 26, 6 # not-address: 8K page numbers of the hook page and the first data page, data pages
SLOT_OF, ROW_OF, ENTRIES = 0x3800, 0x3200, 0x2800     # not-address: tables in the page (the entries sit between the hooks and the key table)
PT_LO, PT_HI, PT_EN_LO, PT_EN_HI = 0x3300, 0x3400, 0x3500, 0x3600   # not-address: the pointer hash table (256 slots, one byte per table)
TY_INK, OAM = 0x3700, 0x3900            # not-address: a type's colour (256 bytes); the sprites of the next picture, 5 bytes each
SCAN_LO, SCAN_HI = 0x5B00, 0xFFF0       # not-address: where figure streams are looked for
PCACHE = 0x3100                         # not-address: the pattern cache's key table
V_INPASS, V_N, V_PREV, V_NEW, V_GEN = 0x2000, 0x2001, 0x2002, 0x2003, 0x2004   # not-address: hook state in the page
LIST = 0x2020                           # not-address: the list of sprites
WIN_X, WIN_Y0, WIN_Y1 = 256, 16, 168    # not-address: the play window on the screen
BLACK = 0
COLOURS = (0, 0x1F8, 0x1C0, 0x1C7, 0x038, 0x03F, 0x1F8, 0x1FF)      # 9-bit colours of the palette offsets: entry 1, a figure's own
MAIN, INSIDE, OUTLINE, TROUSERS, BOLT_CYAN, BOLT_WHITE = 1, 2, 3, 4, 5, 6       # the pattern values; 7-15 for painting
SHARED = (BLACK, BLACK, 0x1C0, 0x03F, 0x1FF, 0x005, 0x140, 0x145, 0x028, 0x168, 0x16D, 0x007, 0x038, 0x1F8)       # entries 2-15 of every offset
OWN = {6: MAIN, 2: TROUSERS, 5: BOLT_CYAN, 7: BOLT_WHITE}       # the player's streams: the ink their cells set -> the entry
DRAWN = (MAIN, TROUSERS, BOLT_CYAN, BOLT_WHITE)                 # the entries of drawn pixels
# Black in the pictures judged by eye, by stream (figure_picture): boxes of the figure's own black its drawing does not enclose (the two flasks,
# the crackle he appears in), a dot of every gap the drawing encloses (between legs, blade and body, neck and reins; the lightning)
KEPT = {'B5C4': ((6, 3, 5, 4), (4, 8, 7, 5)), 'B744': ((6, 2, 5, 5), (4, 8, 7, 5)), 'FCF6': ((1, 1, 22, 30),), 'FD7A': ((1, 1, 22, 30),)}
GAPS = {'EBEA': ((12, 24),), 'ECB4': ((12, 24),), 'ED7E': ((12, 32),), 'EE7E': ((12, 24),), 'E072': ((12, 28),), 'E184': ((12, 28),),
        'A854': ((23, 33),), 'F116': ((25, 9),), 'F250': ((23, 10),), 'DCF6': ((5, 6), (14, 16)), 'DEB0': ((7, 5), (16, 15), (23, 8), (26, 47)), 'E61C': ((10, 29),),
        'B6E4': ((7, 3), (7, 7)), 'B714': ((9, 8),), 'F8A4': ((7, 13), (15, 16)), 'F9A4': ((12, 10), (14, 38), (7, 43), (15, 46), (8, 57), (12, 63), (15, 70)),
        'FBD0': ((9, 12), (15, 16))}
INK_NAMES = {1: 'bright yellow and red (the player)', 2: 'red', 3: 'magenta', 4: 'green', 5: 'cyan', 6: 'yellow', 7: 'white'}
HERO_TYPES, HERO_INK = range(8), 1
# One colour for each figure type, whatever its frame: Karnov (types 0 to 7, record 0x5DA0 only) offset 1, bright yellow with
# bright red trousers, as the cells of his streams have it; every other type the colour
# most of its own pixels have in the original's streams
TYPE_INKS = {t: ink for ink, ts in {HERO_INK: HERO_TYPES, 2: (8, 9, 10, 23, 36, 37), 4: (22, 29, 30, 31, 38), 5: (13, 17, 20, 39),
                                      6: (11, 14, 16, 18, 24, 25, 27, 34, 35, 40), 7: (12, 15, 19, 21, 26, 28, 32, 33)}.items() for t in ts}
COLOUR_NOTE = ('one fixed colour a figure type: Karnov (types 0 to 7) bright yellow, his trousers bright red, by the game\'s own cells of each pose; every other type the colour most of its pixels '
               'have in the original; the inside black, a 1-pixel black outline')
COLOUR_MAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', 'karnov_colours.json')      # a painting read back; none yet
RECOLOUR = {'game': 'karnov', 'output': 'sprites', 'colours': 'docs/profiles/karnov_colours.json', 'clear': False,
            'roles': dict(banks=(13, 14, 15), body=MAIN, inside=INSIDE, outline=OUTLINE),
            'note': 'Karnov colour map (docs/COLOURS.md): key = byte of a figure stream (hex address, check = its value), bit = pixel; '
                    'entries 7-15 are for painting, 4 is his trousers'}
SITES = {BEGIN: (0xCD, 'h_begin', BEGIN + 4, 'begin', 4), NOTE: (0xC3, 'h_note', None, 'note', 3),
         WAIT: (0xCD, 'h_wait', WAIT + 1, 'wait', 3), THIRD: (0xC3, 'h_third', None, 'commit', 4),
         WIPE: (0xC3, 'h_clear', WIPE + 5, 'wipe', 5)}
# The original plotter's T for a figure on show, contended memory counted (fitted to 551 whole plots of the recording, standard
# deviation 252 T): cells by kind, rows, a constant; and what the hooks take (28 MHz as 6.5 times): a chunk, a figure with its share of the pass
PLOT_T, PLOT_ROW, PLOT_CONST = {'set': 289.5, 'tab': 476.9, 'skip': 93.1, 'and': 317.8}, -155.5, 765.8
HOOK_CHUNK, HOOK_FIGURE, WAIT_UNIT = 229, 720, 26
FAST = 6.5                              # what 28 MHz gains with its memory wait states


def load_profile():
    from . import enginekit
    return enginekit.load_profile('karnov')


# ---------------------------------------------------------------------------------------------
# The compiled figure stream
# ---------------------------------------------------------------------------------------------

def w16(mem, a):
    return mem[a] | mem[(a + 1) & 0xFFFF] << 8


def frame_ptr(mem, typ, frame):
    return w16(mem, FRAME_TABLE + typ * 15 + frame * 2)


def parse_stream(mem, p, limit=3000):
    """The figure stream at p -> dict(w, h, flag, offs, rows): rows = list of cell lists; a cell is
    ('skip',), ('set', attr, 8 bytes), ('and', 8 bytes), ('tab', table, [(E, D) x 8]). Raises ValueError on a word the
    plotter does not know."""
    flag, offs = mem[p - 2], mem[p - 1]
    w, hb = mem[p], mem[p + 1]
    a = p + 2
    rows = [[]]
    for _ in range(limit):
        t = w16(mem, a)
        a += 2
        if t == T_END:
            break
        if t == T_ROW:
            rows.append([])
        elif t == T_SKIP:
            rows[-1].append(('skip',))
        elif t in ATTR_OPS:
            d = bytes(mem[a + i] for i in range(8))
            a += 8
            rows[-1].append(('set', ATTR_OPS[t], d))
        elif t == T_AND:
            d = bytes(mem[a + i] for i in range(8))
            a += 8
            rows[-1].append(('and', d))
        elif t == T_TAB:
            tab = w16(mem, a)
            a += 2
            ed = [(mem[a + 2 * i], mem[a + 2 * i + 1]) for i in range(8)]
            a += 16
            rows[-1].append(('tab', tab, ed, bytes(mem[tab + i] for i in range(24))))
        else:
            raise ValueError('unknown stream word %04X at %04X' % (t, a - 2))
    else:
        raise ValueError('no end')
    if rows and not rows[-1]:
        rows.pop()
    return dict(at=p, w=w, h=(hb >> 3) & 0x1F, hb=hb, flag=flag, offs=offs, rows=rows, end=a)


def cell_ink(cell):
    """The 8 ink rows the cell's data holds (what a sprite shows): set cells their 8 bytes, table cells the D bytes."""
    if cell[0] == 'set':
        return cell[2]
    if cell[0] == 'tab':
        return bytes(d for _, d in cell[2])
    return bytes(8)


def plot_cell(cell, bg, attr):
    """What the plotter stores for one cell given the buffer's 8 bytes bg and the attribute byte there ->
    (new bytes, new attribute); the table cells pick their routine by the attribute's ink (table row = attr and 7)."""
    k = cell[0]
    if k == 'skip':
        return bg, attr
    if k == 'set':
        return cell[2], cell[1]
    if k == 'and':
        return bytes(b & m for b, m in zip(bg, cell[1])), attr
    tb = cell[3]
    ink = attr & 7
    new, routine = tb[3 * ink], tb[3 * ink + 1] | tb[3 * ink + 2] << 8
    ed = cell[2]
    if routine == R_STORE:
        out = bytes(d for _, d in ed)
    elif routine == R_MASKOR:
        out = bytes((b & e) | d for b, (e, d) in zip(bg, ed))
    elif routine == R_MASK:
        out = bytes(b & e for b, (e, _) in zip(bg, ed))
    else:
        raise ValueError('unknown table routine %04X' % routine)
    return out, new


# ---------------------------------------------------------------------------------------------
# The figures: 16 x 16 chunks built from the snapshot's streams
# ---------------------------------------------------------------------------------------------

def cell_colour(cell):
    """The ink a cell of a stream gives its pixels (1-7): its own colour; a table cell: the one it takes on black ground, its own."""
    return (cell[1] if cell[0] == 'set' else cell[3][0] if cell[0] == 'tab' else 0) & 7


def is_hero(mem, p):
    """Stream p is one of the player's: his types' own, or the lightning he comes with."""
    return p in {frame_ptr(mem, t, f) for t in HERO_TYPES for f in range(NFRAMES)} or BOLTS <= p <= LAST_BOLT


def drawing(S, hero=False):
    """[(first dot x, y, bytes across, address of the first, step from byte to byte, step from line to line, entry)] of a parsed stream:
    the drawn dots of its cells, neighbours of one kind and colour in one read."""
    out, a = [], S['at'] + 2
    for r, row in enumerate(S['rows']):
        for c, cell in enumerate(row):
            step, first, size = {'set': (1, 2, 10), 'tab': (2, 5, 20), 'and': (0, 0, 10)}.get(cell[0], (0, 0, 2))
            v = OWN.get(cell_colour(cell), MAIN) if hero else MAIN
            if step:
                last = out[-1] if out else None
                if last and last[1] == 8 * r and last[0] + 8 * last[2] == 8 * c and last[4:] == [size, step, v] and last[3] + size * last[2] == a + first:
                    last[2] += 1
                else:
                    out.append([8 * c, 8 * r, 1, a + first, size, step, v])
            a += size
        a += 2
    return out


def figure_picture(S, hero=False, outline=True, turned=False, gaps=None):
    """{(x, y): entry} of a parsed stream: the drawing (the player's by his cells' own colours); black beside every dot of it; what the
    black encloses black as well. By eye on the sheet of all pictures: KEPT (boxes of black the drawing does not enclose) and GAPS (places it
    encloses where the scenery shows). Black that touches the scenery is the 1-pixel outline, the rest the inside. turned: the stream
    lies the other way round than in the snapshot, which the two tables go by. startup_recipe() says the same in steps for the Next."""
    ink, wide, high = {}, 8 * S['w'], 8 * S['h']
    for r, row in enumerate(S['rows']):
        for c, cell in enumerate(row):
            v = OWN.get(cell_colour(cell), MAIN) if hero else MAIN
            for y, b in enumerate(cell_ink(cell)):
                ink.update({(8 * c + x, 8 * r + y): v for x in range(8) if b >> (7 - x) & 1})
    side = (lambda x: wide - 1 - x) if turned else (lambda x: x)
    near = lambda q: ((q[0] + 1, q[1]), (q[0] - 1, q[1]), (q[0], q[1] + 1), (q[0], q[1] - 1))     # noqa: E731
    dark = {n for q in ink for n in near(q)} | {(side(x), y) for x0, y0, w, h in KEPT.get('%04X' % S['at'], ()) for x in range(x0, x0 + w) for y in range(y0, y0 + h)}
    todo = [(-2, -2)] + [(side(x), y) for x, y in (GAPS if gaps is None else gaps).get('%04X' % S['at'], ())]
    clear = set()
    while todo:
        q = todo.pop()
        if q not in clear and q not in ink and q not in dark and -2 <= q[0] < wide + 2 and -2 <= q[1] < high + 2:
            clear.add(q)
            todo += near(q)
    out = {}
    for q in ((x, y) for y in range(-1, high + 1) for x in range(-1, wide + 1)):
        if q not in clear:
            v = ink.get(q) or (OUTLINE if any(n in clear for n in near(q)) else INSIDE)
            if v != OUTLINE or outline:
                out[q] = v
    return out


ANY, RED, CYAN, WHITE, DARK, OPEN, EDGE = 1, 2, 4, 8, 16, 32, 64       # a dot of the recipe's canvas: drawn, its colour, black, the scenery, black beside it


def startup_recipe(figs, starts, outline=True):
    """figure_picture()'s rule and the chunks as steps for the start-up (startpics.py): the pictures are made from the player's own copy"""
    r, made = startpics.Recipe(), 0
    r.dest(DATA_PAGE0 // 2)
    colour = {MAIN: ANY, TROUSERS: ANY | RED, BOLT_CYAN: ANY | CYAN, BOLT_WHITE: ANY | WHITE}
    table = {ink | more: v for v, ink in colour.items() for more in (0, DARK)}
    table.update({0: INSIDE, DARK: INSIDE, DARK | EDGE: OUTLINE if outline else 0, OPEN: 0})
    for p, f in figs.items():
        S, new = starts[p], []
        for x, y, n in f['chunks']:
            if n == made + len(new):                    # a chunk no figure before it has
                new.append((x, y))
        if not new:
            continue
        made += len(new)
        ox, oy = f['at']
        mx, my = max(2, ox), max(2, oy)                 # the figure's left top on the canvas: room for the chunks' beginning and the scenery round it
        r.mark()
        r.size(mx + 8 * S['w'] + 2, my + 8 * S['h'] + 2)
        for x, y, wide, a, byte, line, v in drawing(S, f['hero']):
            r.read(colour[v], a, wide, 8, byte, line, mx + x, my + y)
        for x, y, w, h in KEPT.get('%04X' % p, ()):
            r.box(mx + x, my + y, w, h, DARK)
        r.near(ANY, ANY | DARK, DARK)
        r.flood(ANY | DARK | OPEN, 0, OPEN)             # the scenery round it, then the gaps
        if '%04X' % p in GAPS:
            r.fill([(mx + x, my + y) for x, y in GAPS['%04X' % p]], ANY | DARK | OPEN, 0, OPEN)
        r.near(OPEN, ANY | OPEN, EDGE)
        r.map(table)
        r.cut([(mx - ox + x, my - oy + y) for x, y in new])
    return r


def pattern_bytes(px, outline=True):
    """{(x, y): entry} of one chunk -> the 128 bytes of a 4-bit sprite pattern."""
    out = bytearray(128)
    for (x, y), v in px.items():
        if v != OUTLINE or outline:
            out[y * 8 + x // 2] |= v << (0 if x & 1 else 4)
    return bytes(out)


def first_chunk(px):
    """(x, y) to the left of and above the figure (0 to 15 each) where its chunks begin so that they are fewest, the outline in them."""
    n = lambda o: len({((x + o[0]) >> 4, (y + o[1]) >> 4) for x, y in px})     # noqa: E731
    return min(((ox, oy) for ox in range(16) for oy in range(16)), key=n)


def stream_starts(mem):
    """Every address in the game's RAM where a complete figure stream starts: the frame table's own pointers, and the
    streams the game points the table at while it runs (found by their shape: width, height byte, a known first word,
    the whole stream parsing to w x h cells). -> {address: parsed stream}"""
    ops = set(ATTR_OPS) | {T_SKIP, T_TAB, T_AND, T_ROW}
    cand = {frame_ptr(mem, t, f) for t in range(NTYPES) for f in range(NFRAMES)}
    cand |= {a for a in range(SCAN_LO, SCAN_HI) if 1 <= mem[a] <= 8 and mem[a + 1] & 7 == 0 and 1 <= mem[a + 1] >> 3 <= 19
             and w16(mem, a + 2) in ops}
    out = {}
    for p in sorted(cand):
        try:
            S = parse_stream(mem, p)
        except (ValueError, IndexError):
            continue
        if 1 <= S['w'] <= 8 and 1 <= S['h'] <= 19 and len(S['rows']) == S['h'] and all(len(r) == S['w'] for r in S['rows']):
            out[p] = S
    return out


def figures(mem, starts=None):
    """-> ({stream address: dict(flag, w, h, hero, at, chunks [(dx, dy, chunk id)])}, [pixels of a chunk]) for every figure stream of
    the snapshot. A chunk is a non-empty 16 x 16 piece of the figure with its outline; equal pieces share an id."""
    figs, pats, ids = {}, [], {}
    for p, S in (stream_starts(mem) if starts is None else starts).items():
        parts, hero = collections.defaultdict(dict), is_hero(mem, p)
        px = figure_picture(S, hero)
        ox, oy = first_chunk(px)
        for (x, y), v in px.items():
            parts[(y + oy) & ~15, (x + ox) & ~15][(x + ox) & 15, (y + oy) & 15] = v
        ch = []
        for (cy, cx), px in sorted(parts.items()):
            key = frozenset(px.items())
            if key not in ids:
                ids[key] = len(pats)
                pats.append(px)
            ch.append((cx, cy, ids[key]))
        figs[p] = dict(flag=S['flag'] & 8, w=S['w'], h=S['h'], hero=hero, at=(ox, oy), chunks=ch, wait=wait_units(S, len(ch)))
    return figs, pats


def wait_units(S, n):
    """The time the note hook gives back for each of the figure's n chunks, in loops of WAIT_UNIT T."""
    t = PLOT_CONST + PLOT_ROW * S['h'] + sum(PLOT_T[c[0]] for row in S['rows'] for c in row) - HOOK_FIGURE - HOOK_CHUNK * n
    return max(1, min(255, round(t / (n or 1) / WAIT_UNIT)))


def entry_bytes(f):
    """The figure's entry: size, time, where its first chunk begins; a chunk's x with the half of its row in bit 0, its y, its row."""
    return bytes([f['flag'], f['w'], f['h'], len(f['chunks']), f['wait'], f['at'][0], 16 - f['at'][1]]) + b''.join(bytes((x | n & 1, y, n >> 1)) for x, y, n in f['chunks'])


def rom48():
    from .build import rom48 as r
    return r()


def hash_slot(ptr):
    return (ptr & 255) ^ ptr >> 8


def page_image(code, figs, rom, inks=None):
    """The 8K hook page: hooks at 0x2100, empty slot tables, the figure entries and the pointer hash table, the ROM font."""
    page = bytearray(8192)
    page[ROM_ORG - PAGE_BASE:ROM_ORG - PAGE_BASE + len(code)] = code
    page[SLOT_OF - PAGE_BASE:SLOT_OF - PAGE_BASE + 256] = b'\xff' * 256
    page[ROW_OF - PAGE_BASE:ROW_OF - PAGE_BASE + 64] = b'\xff' * 64
    a = ENTRIES
    for ptr, f in sorted(figs.items()):
        e = entry_bytes(f)
        page[a - PAGE_BASE:a - PAGE_BASE + len(e)] = e
        h = hash_slot(ptr)
        while page[PT_EN_HI - PAGE_BASE + h]:
            h = (h + 1) & 255
        for base, v in ((PT_LO, ptr & 255), (PT_HI, ptr >> 8), (PT_EN_LO, a & 255), (PT_EN_HI, a >> 8)):
            page[base - PAGE_BASE + h] = v
        a += len(e)
    if a > PCACHE or len(code) + ROM_ORG > ENTRIES:
        raise ValueError('figure entries (to %04X) or the hooks overlap the key table' % a)
    page[TY_INK - PAGE_BASE:TY_INK - PAGE_BASE + 256] = bytes((inks or TYPE_INKS).get(t, 7) << 4 for t in range(256))
    page[0x3D00 - PAGE_BASE:] = rom[0x3D00:hwaddr.SCREEN]
    return bytes(page)


def by_stream(S, p):
    """{(x, y): (address, bit)}: the byte of the game that holds each pixel of the stream at p: what a painting names it by."""
    out, a = {}, p + 2
    for r, row in enumerate(S['rows']):
        for c, cell in enumerate(row):
            a += 2
            step, first = {'set': (1, 0), 'and': (1, 0), 'tab': (2, 3)}.get(cell[0], (0, 0))
            for k in range(8 if step else 0):
                out.update({(8 * c + j, 8 * r + k): (a + first + step * k, j) for j in range(8)})
            a += {'set': 8, 'and': 8, 'tab': 18}.get(cell[0], 0)
        a += 2
    return out


def in_nex(nex):
    """The figures of a finished build, by its own table of streams -> (peek, figures, pictures)."""
    from . import recolour as rc
    banks, peek = rc.banks(nex), rc.nex_peek(nex)
    page = banks.get(ALT_PAGE // 2, b'')
    code = bytes.fromhex(load_profile()['hooks']['rom'])
    if page[ROM_ORG - PAGE_BASE:ROM_ORG - PAGE_BASE + len(code)] != code:
        raise ValueError('not a Karnov sprite build of this version')
    mem = Mem(peek)
    t = lambda base, h: page[base - PAGE_BASE + h]     # noqa: E731
    ptrs = sorted(t(PT_LO, h) | t(PT_HI, h) << 8 for h in range(256) if t(PT_EN_HI, h))
    return (peek,) + figures(mem, {p: parse_stream(mem, p) for p in ptrs})


def recolour(nex, cmap):
    """A build with a colour map: a painted pixel takes the palette entry given; the pictures' pages only -> (nex, info)."""
    from . import recolour as rc
    peek, figs, pats = in_nex(nex)
    mem, pats, done = Mem(peek), [dict(p) for p in pats], set()
    for ptr, f in figs.items():
        at = by_stream(parse_stream(mem, ptr), ptr)
        for cx, cy, n in f['chunks']:
            for (x, y), v in pats[n].items():
                a, bit = at.get((cx + x - f['at'][0], cy + y - f['at'][1]), (None, 0))
                e = cmap.get('%04X' % a) if a is not None and v != OUTLINE else None
                if e and e[0] == peek(a) and e[2][bit]:
                    done.add((n, x, y, e[2][bit]))
    for n, x, y, v in done:
        pats[n][x, y] = v
    new = [data_pages(pats, o) for o in (True, False)]
    old, plain = b''.join(rc.banks(nex)[DATA_PAGE0 // 2 + k] for k in range(NDATA // 2)), in_nex(nex)[2]
    data = new[0] if any(b >> 4 == OUTLINE or b & 15 == OUTLINE for b in old) or old == data_pages(plain) else new[1]
    size = hwaddr.BANK_SIZE
    out, changed = rc.splice(nex, {DATA_PAGE0 // 2 + k: data[k * size:(k + 1) * size] for k in range(NDATA // 2)})
    return out, {'banks changed': changed}


def paint_figures(nex):
    """{'player:<stream>' or 'figure:<stream>': (columns, its pattern numbers by rows)}: what body, inside and outline mean in a build."""
    out = {}
    for p, f in in_nex(nex)[1].items():
        at = {(x >> 4, y >> 4): n for x, y, n in f['chunks']}
        cols, rows = 1 + max(x for x, _ in at), 1 + max(y for _, y in at)
        out['%s:%04X' % ('player' if f['hero'] else 'figure', p)] = cols, [at.get((x, y)) for y in range(rows) for x in range(cols)]
    return out


def colour_identity(peek):
    """What a colour map is made for: every figure stream of the game."""
    import hashlib
    mem, h = Mem(peek), hashlib.md5()
    for t in range(NTYPES):
        for f in range(NFRAMES):
            p = frame_ptr(mem, t, f)
            try:
                S = parse_stream(mem, p)
            except ValueError:
                continue
            h.update(bytes(mem[a] for a in range(p, S['end'])))
    return {'schema': 1, 'game': 'karnov', 'engine': 'karnov', 'keys': 'karnov-stream-1: %04X stream byte, bit = pixel', 'inputs': h.hexdigest(),
            'geometry': None}


def data_pages(pats, outline=True):
    """The chunks as 256-byte rows (two 4-bit patterns each), 32 rows per 8K page. The outline changes no chunk's place."""
    out = bytearray(NDATA * 8192)
    if len(pats) > NDATA * 64:
        raise ValueError('%d chunks: %d data pages hold %d' % (len(pats), NDATA, NDATA * 64))
    for i, px in enumerate(pats):
        out[i * 128:i * 128 + 128] = pattern_bytes(px, outline)
    return bytes(out)


class Patch:
    name = 'Karnov figures -> hardware sprites (hooks, tables in a RAM page over slot 1, chunk rows in four data pages)'

    def __init__(self, prof=None, rom_code=None, outline=True):
        self.outline = outline
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.setup_code = bytes.fromhex(h['setup'])
        self.stub_extra = self.setup_code
        self.setup_call = SETUP_ORG
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True
        self.tail_addr = TAIL_ADDR
        self.max_tail = 428
        self.slot1 = (ALT_PAGE, REGBLOCK)
        # The page stays in slot 1 and the game waits for the ROM's interrupt: NextZXOS's routine calls into this slot (1.0 hung there on a
        # Next), and the game reads ROM bytes that differ there. So slot 0 is Sinclair's ROM, whatever the machine's own is
        self.altrom, self.ram_slot1_after_alt = (REGBLOCK, REGBLOCK), True
        self.extra_banks = {}
        self.figs, self.pats, self.mem, self.page, self.data = {}, [], b'', b'', b''
        self.sites = []
        self.ref = None

    def make(self, mem):
        self.mem = mem
        starts = stream_starts(mem)
        self.figs, self.pats = figures(mem, starts)
        self.start_pictures = startup_recipe(self.figs, starts, self.outline)       # no picture in the .nex: made on the Next from the game itself
        self.page = page_image(self.rom_code, self.figs, rom48())
        self.data = data_pages(self.pats, self.outline)
        self.sites = [(a, bytes([SITES[a][0]]) + self.syms[SITES[a][1]].to_bytes(2, 'little') + bytes([0] * (SITES[a][4] - 3)))
                      for a in SITES]
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}
        for k in range(NDATA // 2):
            self.extra_banks[DATA_PAGE0 // 2 + k] = self.data[k * hwaddr.BANK_SIZE:(k + 1) * hwaddr.BANK_SIZE]

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Karnov patch expects the 48K snapshot')
        if not is_karnov(snap):
            raise ValueError('Not the supported Karnov snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(0x4000) + bytes(ram)  # not-address: the 64K view with the ROM area empty
        self.make(mem)
        for a, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch, bad2 = Patch(), []
    for suffix, label, q in (('sprites', 'Sprites   ', patch), ('nooutline', 'No outline', Patch(outline=False))):
        spr = os.path.join(out, '%s_%s.nex' % (name, suffix))
        conv = zt.convert(z80, spr, None, True, quiet=True, patch=q, keep_printer_buffer=True)
        b = check(spr, z80, q, (conv[1], conv[1] + len(conv[2])))
        say('%s: %s  %s  boot %s' % (label, os.path.basename(spr), md5(spr), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
        same, told = startpics.line(spr)
        say(told)
        bad2 = bad2 or b or not same
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    say('Figures   : %d figure pictures (type, frame), %d distinct 16 x 16 chunks in %d rows of 2 (hardware pattern slots: 64 rows of 2 chunks)' % (
        len(patch.figs), len(patch.pats), (len(patch.pats) + 1) // 2))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The Next's side: registers, sprite attributes, patterns, palette, the data page in MMU slot 5
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, page=b'', data=b''):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.pal = {}
        self.ports = []
        self.clip = [0, 255, 0, 191]
        self.clip_i = 0
        self.page = bytearray(page)                      # the slot 1 RAM page: the hooks, their state, the tables
        self.data = bytes(data)                          # the four data pages (8K each), mapped over slot 5 by NR 0x55
        self.maps = 0                                    # times a data page was mapped
        self.slots = set()                               # pattern slots written
        self.sel = 0
        self.half = None                                 # the first of NR 0x44's two bytes
        self.watch = None                                # called with every register write

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x40:
            self.half = None
        elif reg == 0x44:
            if self.half is None:
                self.half = val
            else:
                self.pal[self.nr.get(0x40, 0)] = self.half << 1 | val & 1
                self.half = None
                if not self.nr.get(0x43, 0) & 0x80:
                    self.nr[0x40] = (self.nr.get(0x40, 0) + 1) & 255
        elif reg == 0x1C and val & 2:
            self.clip_i = 0
        elif reg == 0x19:
            self.clip[self.clip_i & 3] = val
            self.clip_i += 1
        elif reg == 0x55 and val != 5:                   # not-address: the 8K page the game has in slot 5
            self.maps += 1
        if self.watch:
            self.watch(reg, val)

    def slot5(self, a):
        """The byte the CPU reads at 0xA000-0xBFFF: the game's own (None) or the mapped data page."""
        pg = self.nr.get(0x55, 5)
        if pg == 5:
            return None
        k = (pg - DATA_PAGE0) * 8192 + (a & 0x1FFF)
        return self.data[k] if 0 <= k < len(self.data) else 0xFF

    def port(self, port, val):
        if port & 0xFF == 0x5B:                          # not-address: the sprite pattern port
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.slots.add(val & 0x3F)
        elif port == 0x243B:                             # not-address: the NextREG selection port
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def shown(self):
        return [i for i in range(128) if self.visible(i)]

    def pixels(self, i):
        """{(x, y): 9-bit colour} of a visible 4-bit sprite on the screen, inside the sprite clip window."""
        out = {}
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            return {'not a 4-bit sprite': 0}
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        x1, x2, y1, y2 = self.clip
        for u, v, n in nibbles(bytes(self.pat[base:base + 128])):
            xx = x + (15 - u if a2 & 8 else u)
            if x1 <= xx <= x2 and y1 <= y + v <= y2:
                out[xx, y + v] = self.pal.get((a2 & 0xF0) + n, -1)
        return out

    def copy(self):
        c = NextState(b'', self.data)
        c.nr, c.attr, c.pal = dict(self.nr), [list(a) for a in self.attr], dict(self.pal)
        c.pat, c.patp, c.page, c.clip, c.clip_i = bytearray(self.pat), self.patp, bytearray(self.page), list(self.clip), self.clip_i
        return c


def nibbles(pb, memo={}):                                # noqa: B006  (a cache on purpose)
    """[(x, y, value)] of the pixels of a 128-byte 4-bit pattern that are not transparent."""
    r = memo.get(pb)
    if r is None:
        r = memo[pb] = [(2 * k + n, j, v) for j in range(16) for k in range(8) for n, v in ((0, pb[j * 8 + k] >> 4), (1, pb[j * 8 + k] & 15)) if v]
    return r


def chunk_pixels(pb, x, y, mirror):
    """{(x, y): 1 ink, 2 black} of a 128-byte chunk pattern drawn at (x, y), mirrored or not, inside the play window."""
    out = {}
    for u, v, n in nibbles(pb):
        xx, yy = x + (15 - u if mirror else u), y + v
        if 0 <= xx < WIN_X and WIN_Y0 <= yy < WIN_Y1:
            out[xx, yy] = n
    return out


def list_entry(ref, pg, k):
    """Entry k of the page's list -> (ink, {(x, y): 1 ink, 2 black} of its chunk at its place, mirrored)."""
    e = pg[LIST - PAGE_BASE + 4 * k:LIST - PAGE_BASE + 4 * k + 4]
    n = 128 * (2 * e[3] + (e[1] >> 1 & 1))
    return e[1] >> 4, chunk_pixels(ref.data[n:n + 128], e[0] + (e[1] & 1) * 256 - 32, e[2] - 32, bool(e[1] & 8)), bool(e[1] & 8)


class Mem:
    """Read-only view of a get function with indexing (the stream parser's mem)."""

    def __init__(self, get):
        self.get = get

    def __getitem__(self, a):
        return self.get(a & 0xFFFF)


def entity_truth(get, R):
    """The ink pixels the game's plotter would store for the entity of IY on an empty buffer and attribute map, from the live
    stream and the decoder proved against every plot: (pixel set, vertical-visible, rec)."""
    iy = R[10] << 8 | R[11]
    rec = [get(iy + i) for i in range(0x13)]
    x, y, typ, frm = rec[1], rec[3], rec[0x0B], rec[0x0C]
    sx, sy = get(SCROLL_X), get(SCROLL_Y)
    m = Mem(get)
    S = parse_stream(m, frame_ptr(m, typ, frm))
    dy = ((y - sy + 128) & 255) - 128
    dx = ((x - sx + 128) & 255) - 128
    out = set()
    for r, row in enumerate(S['rows']):
        yy = dy + r
        if not 0 <= yy < 19:
            continue
        for c, cell in enumerate(row):
            xx = dx + c
            if not 0 <= xx < 32:
                continue
            nb, _ = plot_cell(cell, bytes(8), 0)
            for k in range(8):
                for j in range(8):
                    if nb[k] >> (7 - j) & 1:
                        out.add((8 * xx + j, 16 + 8 * yy + k))
    vis = dy + rec[5] > 0 and dy < 19 and -rec[4] < dx < 32          # wholly beside the window: the plotter leaves at once, nothing is there to outline
    return out, vis, rec, S


ATTR_OF = AMAP - (BUF >> 3)             # not-address: the plotter's own sum: a buffer address / 8 + this is the cell's colour


def _buffer(q, sx):
    """The back buffer's byte that holds the window pixel q."""
    x, y = q
    return BUF + ((y - 16) >> 3 << 8) + (((x >> 3) + sx & 31) << 3) + (y & 7)


def layer_pixels(ov, sx):
    out = set()
    for a, v in ov.items():
        if BUF <= a < BUF_END and v:
            r, b = (a - BUF) >> 8, a & 255
            col = ((b >> 3) - sx) & 31
            for j in range(8):
                if v >> (7 - j) & 1:
                    out.add((8 * col + j, 16 + 8 * r + (b & 7)))
    return out


# ---------------------------------------------------------------------------------------------
# One event: the original and the patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    def __init__(self, get):
        self.get = get
        self.ov = {}
        self.romw = 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _Zero(_Ov):
    """The game's own memory with the back buffer and the attribute map reading 0 (the truth run)."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if AMAP <= a < BUF_END:
            return 0
        return self.get(a)


class _OvP(_Ov):
    """The patched machine: ROM below the page, the slot 1 page (live, writable), the data page in slot 5, site bytes patched."""

    def __init__(self, get, ns, rom, psite):
        _Ov.__init__(self, get)
        self.ns, self.rom, self.psite = ns, rom, psite

    def __getitem__(self, a):
        if a < PAGE_BASE:
            return self.rom[a]
        if a < hwaddr.SCREEN:
            return self.ns.page[a - PAGE_BASE]
        v = self.psite.get(a)
        if v is not None:
            return v
        if 0xA000 <= a < 0xC000:                        # not-address: MMU slot 5
            d = self.ns.slot5(a)
            if d is not None:
                return d
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE_BASE:
            self.romw += 1
        elif a < hwaddr.SCREEN:
            self.ns.page[a - PAGE_BASE] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        return self.ns.nr.get(self.ns.sel, 0) if self.ns is not None and port == 0x253B else 0xFF     # not-address: the NextREG data port

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _psite(patch):
    return {a + k: v for a, new in patch.sites for k, v in enumerate(new)}


def _stopper(pc, get, R, patched=False, patch=None):
    """The resume point of an event: a fixed pc, or the plotter's return (the caller of the figure plotter)."""
    if pc == NOTE:
        sp0 = R[12]
        ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
        sp1 = (sp0 + 2) & 0xFFFF
        return lambda Rg: Rg[24] == ret and Rg[12] == sp1
    if pc == THIRD:
        fixed3 = CELLS if R[0] == LAST_THIRD else THIRD + 4
        return lambda Rg: Rg[24] == fixed3
    if pc == WAIT and patched:
        end = patch.syms['w_halt']
        return lambda Rg: Rg[24] == end
    fixed = SITES[pc][2]
    return lambda Rg: Rg[24] == fixed


CMP_ALL = list(range(0, 15)) + list(range(16, 25)) + [26, 27]     # every register but R, T, MEMPTR
CMP = CMP_ALL                                                     # the engine contract's name
CMP_KEEP = [8, 9, 10, 11, 12, 14, 26, 27]                          # IX IY SP I IFF IM
DEAD = 200                                                         # not-address: stack bytes below SP a hook may leave different
SCRATCH = (SP_SAVE, SP_SAVE + 1, HL_SAVE, HL_SAVE + 1, FLASH, FLASH + 1)


def figure_reason(ref, pg, get, R):
    """None when the hook must note the figure, else why the game's own plotter runs (the model's rules)."""
    if not pg[V_INPASS - PAGE_BASE]:
        return 'outside the draw phase'
    iy = R[10] << 8 | R[11]
    ptr = frame_ptr(Mem(get), get(iy + 0x0B), get(iy + 0x0C))
    f = ref.figs.get(ptr)
    if f is None:
        return 'figure the build does not know'
    if pg[V_N - PAGE_BASE] + len(f['chunks']) > NSPR:
        return 'list full'
    return None


def figure_truth(S, f, px0, py0, outline, memo):
    """{(x, y): entry} the build must show for the live stream S with its left top at (px0, py0), in the play window."""
    turned = bool(S['flag'] & 8 ^ f['flag'])
    key = (repr(S['rows']), S['at'], turned, outline)
    pic = memo.get(key)
    if pic is None:
        pic = memo[key] = figure_picture(S, f['hero'], outline, turned)
    return {(px0 + x, py0 + y): v for (x, y), v in pic.items() if 0 <= px0 + x < WIN_X and WIN_Y0 <= py0 + y < WIN_Y1}


def event(patch, pc, get, R, ns, rom, psite, memo, ref, sample=True, force_reason=None):
    """-> (failures, T difference at 3.5 MHz (patched minus original; None when the original was not run), info). The patched hook changes ns."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    kind = SITES[pc][3]
    fl, info = [], {'kind': kind}
    if kind == 'commit' and R[0] != LAST_THIRD:
        kind = info['kind'] = 'other third'
    pg0 = bytes(ns.page)
    hold = ns.shown()
    held = [ns.pixels(i) for i in hold] if kind == 'wait' else None
    reason = (force_reason or figure_reason(ref, ns.page, get, R)) if kind == 'note' else None
    run_orig = kind != 'note' or sample or reason is not None
    ports = []
    so = o = None
    if run_orig:
        o = _Ov(get)
        so = machine(Sim, o, list(R), 'o')
        so.set_tracer(_Ports(ports=ports))
        if not _run(so, _stopper(pc, get, R)):
            fl.append('original did not reach the resume point')
    p = _OvP(get, ns, rom, psite)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    ns.slots = set()
    sp0 = R[12]
    iy, ir = (R[10], R[11]), R[14]
    bad = []
    if kind == 'wipe':
        gone = {}

        def watch(reg, val):
            if reg == 0x38 and not val & 0x80:
                i = ns.nr.get(0x34, 0)
                if i not in gone:
                    gone[i] = (ns.attr[i][1] - 32 + 8, sum(1 for a in p.ov if hwaddr.SCREEN <= a < hwaddr.ATTR))
        ns.watch = watch
    stop = _stopper(pc, get, R, True, patch)
    ops, mem, Rg = sp.opcodes, sp.memory, sp.registers
    n = 0
    fast = 0
    try:
        while not stop(Rg):
            t0 = Rg[25]
            ops[mem[Rg[24]]]()
            if ns.nr.get(7) == 3:
                fast += Rg[25] - t0
            if ((Rg[10], Rg[11]) != iy and kind != 'begin') or Rg[14] != ir:
                bad.append('IY or I changed inside the hook')
            if PAGE_BASE <= Rg[24] < hwaddr.SCREEN and DEAD < (sp0 - Rg[12]) & 0xFFFF < 0x8000 and not PAGE_BASE <= Rg[12] <= ROM_ORG:  # not-address: a probe or test value
                bad.append('hook used more than %d bytes of stack' % DEAD)
            n += 1
            if n > 600000:
                fl.append('hook did not reach the resume point')
                return fl, None, info
    except Exception as x:                               # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, None, info
    finally:
        ns.watch = None
    fl += sorted(set(bad))
    if ns.nr.get(0x55, 5) != 5:
        fl.append('slot 5 left mapped')
    if ns.nr.get(7, 0) != 0:
        fl.append('the machine left at 28 MHz')
    if ns.ports[n0:]:
        fl.append('port writes: %s' % ns.ports[n0:][:3])
    if ns.slots and kind != 'wait':
        fl.append('pictures sent outside the wait')
    del ns.ports[n0:]
    if run_orig:
        if kind == 'note' and reason is None:
            cmp_ = CMP_KEEP
        elif kind == 'wait':
            cmp_ = [i for i in CMP_ALL if i not in (12, 24)]
        elif kind == 'wipe':
            cmp_ = [i for i in CMP_ALL if i not in (0, 1)]           # A and F: the original loads both next (XOR A)
        else:
            cmp_ = CMP_ALL if kind != 'note' else CMP_KEEP + [0, 1, 2, 3, 4, 5, 6, 7]
        for i in cmp_:
            if so.registers[i] != sp.registers[i]:
                fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
        if p.romw != o.romw:
            fl.append('hook wrote %d bytes below the screen, the original %d' % (p.romw, o.romw))
        top = sp.registers[12]
        for a in set(o.ov) | set(p.ov):
            if kind == 'note' and reason is None and (BUF <= a < BUF_END or AMAP <= a < BUF or a in SCRATCH):
                continue
            if kind == 'wait' and 0 < (sp0 - a) & 0xFFFF <= DEAD:
                continue
            if 0 < (top - a) & 0xFFFF <= DEAD:
                continue
            vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
            if vo != vp:
                fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
                break
    elif kind == 'note':
        iy_ = R[10] << 8 | R[11]
        if p.ov.get(iy_ + 9, get(iy_ + 9)) != get(iy_ + 3):
            fl.append('previous y not stored')
    # what the hook did against the rules
    pg = ns.page
    if kind == 'begin':
        if (pg[V_INPASS - PAGE_BASE], pg[V_N - PAGE_BASE]) != (1, 0):
            fl.append('begin: draw phase flag or list not set')
    elif kind == 'note':
        n_b, n_a = pg0[V_N - PAGE_BASE], pg[V_N - PAGE_BASE]
        info['reason'] = reason
        if reason is not None:
            if n_a != n_b:
                fl.append('noted %d chunk(s) where the original draws (%s)' % (n_a - n_b, reason))
        else:
            tr, vis, rec, S = entity_truth(get, R)
            got = {}
            inks = info['inks'] = set()
            mirror = False
            for k in range(n_b, n_a):
                ink, px, mirror = list_entry(ref, pg, k)
                inks.add(ink)
                got.update(px)
            typ, sx, sy = rec[0x0B], get(SCROLL_X), get(SCROLL_Y)
            want = {}
            if vis:
                f = ref.figs[S['at']]
                dx, dy = ((rec[1] - sx + 128) & 255) - 128, ((rec[3] - sy + 128) & 255) - 128
                want = figure_truth(S, f, 8 * dx, 16 + 8 * dy, ref.outline, memo)
            ink_got = {q for q, v in got.items() if v in DRAWN}
            if ink_got != tr and vis:
                fl.append('chunk pixels != plotter pixels')
                info['debug'] = (typ, rec[0x0C], rec[1], rec[3], S['w'], S['h'], sorted(tr - ink_got)[:3], sorted(ink_got - tr)[:3])
            elif got != want and vis:
                fl.append('body or outline differs from the figure\'s own mask')
            if not vis and got:
                fl.append('chunks noted for a figure off the window')
            hero = (R[10] << 8 | R[11]) == HERO
            if hero != (typ in HERO_TYPES):
                fl.append('a type of the player on another record, or the other way round')
            if inks and inks != {TYPE_INKS.get(typ, 7)}:
                fl.append('a figure in two colours: not the one of its type')
            if inks and hero != (inks == {HERO_INK}):
                fl.append('the player not in his own colours, or another figure so')
            info['noted'] = (n_a - n_b, len(ink_got), len(got)) if vis else None
            info['mirror'] = mirror
            if sample:
                z = _Zero(get)
                sz = machine(Sim, z, list(R), 'z')
                sz.set_tracer(_Ports(ports=[]))
                if not _run(sz, _stopper(pc, get, R), 100000):
                    fl.append('truth run did not finish')
                elif layer_pixels(z.ov, get(SCROLL_X)) != tr:
                    fl.append('decoder pixels != the plotter run on an empty buffer')
                elif vis and f['hero'] and any(v in DRAWN and v != OWN.get(z[ATTR_OF + (_buffer(q, sx) >> 3)] & 7) for q, v in got.items()):
                    fl.append('the player\'s colours are not those the plotter gives his cells')
                else:
                    info['truth run'] = 1
    elif kind == 'wait':
        if [ns.pixels(i) for i in hold] != held or ns.shown() != hold:
            fl.append('wait: the sprites on show changed')
        if pg[V_INPASS - PAGE_BASE]:
            fl.append('wait: the draw phase left open')
        if not pg0[V_INPASS - PAGE_BASE] and ns.slots:
            fl.append('wait: pictures sent with no plot loop before')
        if pg0[V_INPASS - PAGE_BASE] and pg[V_NEW - PAGE_BASE] != pg0[V_N - PAGE_BASE]:
            fl.append('wait: the table does not hold the pass\'s sprites')
        info['slots'] = len(ns.slots)
    elif kind == 'wipe':
        if ns.shown() or pg[V_PREV - PAGE_BASE] or pg[V_NEW - PAGE_BASE]:
            fl.append('wipe: sprites stay on show')
        for mid, wiped in gone.values():
            third = max(0, min(191, mid)) // 64
            if wiped != 0x400 * (2 * third + 1):                 # not-address: half a third of the display
                fl.append('wipe: a figure goes at another moment than its picture')
                break
        info['gone'] = len({i for i in hold})
    t = sp.registers[25] - R[25]
    info['patched_T'] = t - fast + fast / FAST
    info['draw_T'] = so.registers[25] - R[25] if so else None
    return fl, (info['patched_T'] - info['draw_T'] if so else None), info


# ---------------------------------------------------------------------------------------------
# Start-up: the stub's setup routine run on the simulator
# ---------------------------------------------------------------------------------------------

def run_setup(patch):
    """-> (NextState after the setup routine ran, failures)."""
    Sim = _rw()
    from .z80n import install
    ns = NextState(patch.page, patch.data)
    base = bytearray(65536)
    base[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    mem = _Ov(base.__getitem__)
    mem.ov[0xDF00] = 0xF0  # not-address: a probe return address
    mem.ov[0xDF01] = 0xDF  # not-address: a probe return address
    sim = Sim(mem, {})
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    R = sim.registers
    R[24], R[12] = SETUP_ORG, 0xDF00  # not-address: a probe stack
    fl = []
    if not _run(sim, lambda Rg: Rg[24] == 0xDFF0, 400000):  # not-address: the probe return
        fl.append('setup routine did not return')
    return ns, fl


def setup_failures(patch, ns):
    fl = []
    for i, c in enumerate(COLOURS):
        if i and tuple(ns.pal.get(i * 16 + k) for k in range(1, 16)) != (c,) + SHARED:
            fl.append('palette offset %d: %s, expected %03X' % (i, ns.pal.get(i * 16 + 1), c))
    if ns.nr.get(0x15) != 1 or ns.nr.get(0x4B) != 0:
        fl.append('sprite enable / transparency not set (NR 0x15 %s, NR 0x4B %s)' % (ns.nr.get(0x15), ns.nr.get(0x4B)))
    if ns.clip != [0, 255, WIN_Y0, WIN_Y1 - 1]:
        fl.append('sprite clip window %s, expected the play window' % ns.clip)
    if ns.shown():
        fl.append('sprites shown after the setup')
    return fl


def commit_failures(ns, exp):
    """After the third hook: sprite i shows entry i (every pixel in its colour), nothing else is shown."""
    fl = []
    for i, (ink, want, _m) in enumerate(exp):
        got = ns.pixels(i)
        if got != {q: ((COLOURS[ink],) + SHARED)[v - 1] for q, v in want.items()}:
            fl.append('sprite %s of its chunk wrong' % ('colours' if set(got) == set(want) else 'pixels'))
    for i in range(len(exp), 128):
        if ns.visible(i):
            fl.append('a sprite shown beyond the figures')
            break
    return fl


def list_entries(ref, pg, n0, n1):
    return [list_entry(ref, pg, k) for k in range(n0, n1)]


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, units=None):
    """Replay the RZX on the original game; an event at every site: the patched hook against the original's code
    (registers, memory) and the noted chunks against the plotter's own pixels. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    ref = getattr(patch, 'ref', None) or patch
    c = collections.Counter()
    ex = collections.defaultdict(list)
    rom = rom48()
    psite = _psite(patch)
    memo = {}
    states = []
    ns0, sfl = run_setup(patch)
    kept = collections.Counter()
    seen_ink = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = ns0
            h.exp, h.now = [], []
            h.pass_t = 0
            h.frame_t, h.wipe_left = 0, None
            h.drawn = {}
            h.shown_by = collections.defaultdict(set)

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.frame_t:
                c['frame hook T max'] = max(c['frame hook T max'], h.frame_t)
                h.frame_t = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def before(h, pc):
            if pc == WIPE:                               # LDIR comes back to its own address for every byte: one event a wipe
                left, h.wipe_left = h.wipe_left, h.R[2] << 8 | h.R[3]
                if left is not None and h.wipe_left == left - 1:
                    return
            if pc in SITES:
                h.event(pc)

        def event(h, pc):
            R, get, ns = h.R, h.get, h.ns
            kind = SITES[pc][3]
            if kind == 'commit' and R[0] != LAST_THIRD:
                kind = 'other third'
            c['events ' + kind] += 1
            n_pre = ns.page[V_N - PAGE_BASE]
            keep = kind in ('note', 'commit', 'wait', 'begin', 'wipe') and collect and kept[kind] < collect
            snap = (kind, list(R), bytes(get(a) for a in range(65536)), ns.copy()) if keep else None
            sample = c['events note'] % 8 == 0 or c['events note'] < 400
            fl, t, info = event(patch, pc, get, R, ns, rom, psite, memo, ref, sample)
            if info.get('debug') and len(ex['first differing figures']) < 5:
                ex['first differing figures'].append((h.frame,) + info['debug'])
            if t is None and info.get('patched_T') is not None:         # a figure whose original was not run: what the last one like it took
                t = info['patched_T'] - h.drawn.get(get((R[10] << 8 | R[11]) + 0x0B), 0)
            elif kind == 'note' and info.get('draw_T') is not None:
                h.drawn[get((R[10] << 8 | R[11]) + 0x0B)] = info['draw_T']
            if t is not None:
                c['hook T (3.5 MHz, patched minus original)'] += t
                h.frame_t += t
                h.pass_t += t
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith('memory') or k.startswith('register') else k))
            if kind == 'begin':
                if h.exp:
                    h.fail('begin: a pass began before the last one committed', (len(h.exp),))
                h.exp, h.now, h.pass_t = [], [], t or 0
                c['passes'] += 1
            elif kind == 'note':
                r = info.get('reason')
                n_post = ns.page[V_N - PAGE_BASE]
                if r:
                    c['original draw via note: %s' % r] += 1
                else:
                    if sample:
                        c['figures with the plotter truth run'] += 1
                    if info.get('noted'):
                        c['figures noted'] += 1
                        c['chunks noted'] += n_post - n_pre
                        c['chunk pixels compared'] += info['noted'][1]
                        c['black pixels compared'] += info['noted'][2] - info['noted'][1]
                    else:
                        c['figures not on screen'] += 1
                    for ink in info.get('inks', ()):
                        seen_ink[ink] += 1
                    h.exp += list_entries(ref, ns.page, n_pre, n_post)
                    typ = get((R[10] << 8 | R[11]) + 0x0B)
                    h.now.append(typ)
                    h.shown_by[typ] |= info.get('inks', set())
                    if typ in HERO_TYPES:
                        c['the player noted'] += 1
                    if len(h.shown_by[typ]) > 1:
                        h.fail('a figure in two colours', (typ, sorted(h.shown_by[typ])))
                    if info.get('mirror'):
                        c['figures mirrored'] += 1
                if info.get('draw_T') is not None:
                    c['draw T saved'] += info['draw_T']
            elif kind == 'commit':
                c['commits'] += 1
                if n_pre != len(h.exp):
                    h.fail('commit: the list holds another number than the figure events noted')
                for k in commit_failures(ns, h.exp):
                    h.fail('commit: ' + k)
                c['sprites shown max'] = max(c['sprites shown max'], len(h.exp))
                c['sprites shown total'] += len(h.exp)
                c['distinct chunks per pass max'] = max(c['distinct chunks per pass max'], len({(ns.page[LIST - PAGE_BASE + 4 * k + 3], ns.page[LIST - PAGE_BASE + 4 * k + 1] & 2) for k in range(n_pre)}))
                c['pass net T max'] = max(c['pass net T max'], h.pass_t)
                c['pass net T sum'] += h.pass_t
                c['slot-5 data page maps'] = ns.maps
                h.exp = []
            elif kind == 'wait':
                c['pattern rows sent'] += info.get('slots', 0)
            elif kind == 'wipe':
                c['sprites on show at a wipe'] += info.get('gone', 0)
            if snap is not None and not fl:
                if kind == 'note' and info.get('reason'):
                    return
                kept[kind] += 1
                states.append(snap)

    h = H()
    for k in sfl + setup_failures(patch, ns0):
        h.fail('setup: ' + k)
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for ink, n in seen_ink.items():
        c['ink %d' % ink] = n
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit cases: what the recording does not reach
# ---------------------------------------------------------------------------------------------

def _case(patch, rom, psite, memo, ref, st, pc, mod=None, page=None, force=None):
    """One synthetic event from a captured state: mod(m, R) edits memory and registers, page(pg) the hook page."""
    kind, R0, mem, ns0 = st
    m = bytearray(mem)
    R = list(R0)
    R[24] = pc
    ns = ns0.copy()
    ns.data = patch.data
    pg = bytearray(patch.page)                           # the hooks and tables of the patch under test, the state's variables
    pg[:0x100] = ns.page[:0x100]
    ns.page = pg
    if mod:
        mod(m, R)
    if page:
        page(ns.page)
    fl, _t, info = event(patch, pc, m.__getitem__, R, ns, rom, psite, memo, ref, True, force)
    return fl, ns, info, R


def _put_stream(m, ptr):
    """Make the entity's type 4 frame 1 point at ptr (a stream of the snapshot)."""
    k = FRAME_TABLE + 4 * 15 + 1 * 2                    # not-address: table entry of type 4, frame 1
    m[k], m[k + 1] = ptr & 255, ptr >> 8


def unit_tests(patch, states, neg=True, per=0):
    """Every known stream through the note hook at the window's edges; the fall-backs; the commit from many list states;
    the wait hook; the setup routine. -> Counter (keys ending 'FAIL!' are failures)."""
    P = getattr(patch, 'ref', None) or patch
    c = collections.Counter()
    rom = rom48()
    psite = _psite(patch)
    memo = {}
    by = collections.defaultdict(list)
    for st in states:
        by[st[0]].append(st)

    def note(name, fls):
        c[name + ' cases'] += 1
        if fls:
            c[name + ' FAIL!'] += 1
            if not c[name + ' FAIL!'] > 1:
                c['  first failure of %s: %s' % (name, str(fls[0])[:150])] = 0

    notes = by['note']
    if not notes:
        c['no captured note state FAIL!'] += 1
        return c
    st = notes[0]
    sx, sy = st[2][SCROLL_X], st[2][SCROLL_Y]
    ptrs = sorted(P.figs)
    if per:
        ptrs = ptrs[::max(1, len(ptrs) // per)]
    dxs, dys = (-9, -8, 'left', 'first', -1, 0, 17, 25, 31, 32, 33), (-11, -10, -9, -1, 0, 8, 16, 17, 18, 19, 20)
    if per:
        dxs, dys = (-9, 'left', 0, 31, 32), (-11, 0, 17, 19)
    for ptr in ptrs:
        for dx in sorted({{'left': -P.figs[ptr]['w'], 'first': 1 - P.figs[ptr]['w']}.get(d, d) for d in dxs}):        # just gone, one cell left
            for dy in dys:
                def mod(m, R, ptr=ptr, dx=dx, dy=dy):
                    _put_stream(m, ptr)
                    iy = HERO                           # type 4 is the player's
                    m[iy:iy + 0x13] = m[R[10] << 8 | R[11]:(R[10] << 8 | R[11]) + 0x13]
                    R[10], R[11] = iy >> 8, iy & 255
                    m[iy + 0x0B], m[iy + 0x0C] = 4, 1
                    m[iy + 1], m[iy + 3] = (sx + dx) & 255, (sy + dy) & 255
                    S0 = P.figs[ptr]
                    m[iy + 4], m[iy + 5] = S0['w'], S0['h']        # not-address: the entity's size cells, as the game keeps them
                    m[iy + 0x0A] = m[iy + 0x0A] & 0xD7 | m[ptr - 2] & 8     # not-address: no skip flag, not drawn; the live direction
                    R[24] = PLOTTER                     # the whole plotter: its prefix clips for the entity's new place
                fl, ns, info, R = _case(patch, rom, psite, memo, P, st, NOTE, mod)
                note('figure edges', fl)
                if fl and len(memo.setdefault('ex', [])) < 3:
                    memo['ex'].append((hex(ptr), dx, dy, fl[:2]))
    if memo.get('ex'):
        c['  example ' + str(memo['ex'])[:300]] = 0
    # fall-backs: outside the draw phase, a figure the table does not hold, the list nearly full
    def outside(pg):
        pg[V_INPASS - PAGE_BASE] = 0
    fl, ns, info, R = _case(patch, rom, psite, memo, P, st, NOTE, None, outside)
    note('outside the draw phase', fl + ([] if info.get('reason') == 'outside the draw phase' else ['reason']))

    def unknown(pg):
        for k in range(256):
            pg[PT_EN_HI - PAGE_BASE + k] = 0
    fl, ns, info, R = _case(patch, rom, psite, memo, P, st, NOTE, None, unknown, 'unknown stream (table emptied)')
    note('unknown stream', fl)

    def full(pg):
        pg[V_N - PAGE_BASE] = NSPR - 1
    for st2 in notes[:3]:
        fl, ns, info, R = _case(patch, rom, psite, memo, P, st2, NOTE, None, full)
        note('list nearly full', fl)
    # wait: with no plot loop before it, nothing changes
    for st2 in by['wait'][:3]:
        def idle(pg):
            pg[V_INPASS - PAGE_BASE] = 0
        fl, ns, info, R = _case(patch, rom, psite, memo, P, st2, WAIT, None, idle)
        note('wait with no plot loop', fl)
    # begin
    for st2 in by['begin'][:2]:
        fl, ns, info, R = _case(patch, rom, psite, memo, P, st2, BEGIN)
        note('begin hook', fl)
    # wait + third: random lists of chunks (repeats, all rows, 48 entries), several passes in a row (the slot allocator); then the wipe
    import random
    rng = random.Random(7)
    if by['wait'] and by['commit']:
        _k, Rw, mw, ns0 = by['wait'][0]
        _k, Rc, mc, _n = by['commit'][0]
        ns_ = ns0.copy()
        ns_.data = patch.data
        n_chunks = len(P.pats)
        for r in range(12 if per else 300):
            if not r % 8:
                sizes = rng.sample((0, 1, 2, 7, 20, 30, 47, 48), 8)
            n = sizes[r % 8]
            if r % 10 == 9:                                                       # a wipe follows: with sprites on show, whatever the luck
                n = max(n, 20)
            lst = [rng.randrange(n_chunks) for _ in range(n)]
            if r % 5 == 0 and n:
                lst = [lst[0]] * n
            pg = bytearray(patch.page)
            pg[:0x100] = ns_.page[:0x100]
            for a, m in ((ROW_OF, 0x100), (SLOT_OF, 0x100), (PCACHE, 0x80)):         # the allocator's tables go on
                pg[a - PAGE_BASE:a - PAGE_BASE + m] = ns_.page[a - PAGE_BASE:a - PAGE_BASE + m]
            if r == 3:
                pg[V_GEN - PAGE_BASE] = 254                                       # the generation wraps on the way
            for k, ch in enumerate(lst):
                x, y, ink = rng.randrange(0, 256), rng.randrange(0, 168), rng.randrange(1, 8)
                e = LIST - PAGE_BASE + 4 * k
                pg[e:e + 4] = bytes(((x + 32) & 255, ink << 4 | 8 * rng.randrange(2) | (ch & 1) << 1 | (x + 32) >> 8, (y + 32) & 255, ch >> 1))
            pg[V_N - PAGE_BASE] = n
            pg[V_INPASS - PAGE_BASE] = 1
            ns_.page = pg
            crowd = len({ch >> 1 for ch in lst}) + len({ns_.attr[i][3] & 63 for i in ns_.shown()}) > 64
            fl, _t, info = event(patch, WAIT, mw.__getitem__, list(Rw[:24]) + [WAIT] + list(Rw[25:]), ns_, rom, psite, memo, P)
            if crowd:                                                             # over 64 rows in two pictures: one on show gives way
                fl = [k for k in fl if 'on show changed' not in k]
                c['crowded passes'] += 1
            exp = list_entries(P, ns_.page, 0, n)
            R = list(Rc)
            R[24], R[0] = THIRD, LAST_THIRD
            f2, _t, info = event(patch, THIRD, mc.__getitem__, R, ns_, rom, psite, memo, P)
            note('wait and third, random lists', fl + f2 + commit_failures(ns_, exp))
            if r % 10 == 9:
                R = list(Rw)
                R[2:8] = [0x17, 0xFF, 0x40, 0x01, 0x40, 0x00]                     # not-address: BC, DE, HL as the wipe has them
                R[24] = WIPE
                note('wipe', event(patch, WIPE, mw.__getitem__, R, ns_, rom, psite, memo, P)[0])
        # one figure stands while others come and go: the slots go round past its pictures again and again
        ns_ = ns0.copy()
        ns_.data = patch.data
        rows = sorted({ch >> 1 for ch in range(n_chunks)})
        for r in range(12):
            pg = bytearray(patch.page)
            if r:
                pg[:] = ns_.page
            lst = rows[:4] + [rows[4 + (r * 20 + k) % (len(rows) - 4)] for k in range(20)]
            for k, row in enumerate(lst):
                e = LIST - PAGE_BASE + 4 * k
                pg[e:e + 4] = bytes((40 + 8 * k & 255, 0x20, 60 + 4 * k, row))
            pg[V_N - PAGE_BASE], pg[V_INPASS - PAGE_BASE] = len(lst), 1
            ns_.page = pg
            f1 = event(patch, WAIT, mw.__getitem__, list(Rw[:24]) + [WAIT] + list(Rw[25:]), ns_, rom, psite, memo, P)[0]
            exp, R = list_entries(P, ns_.page, 0, len(lst)), list(Rc)
            R[24], R[0] = THIRD, LAST_THIRD
            note('one stands, others change', f1 + event(patch, THIRD, mc.__getitem__, R, ns_, rom, psite, memo, P)[0] + commit_failures(ns_, exp))
    # setup
    ns0, sfl = run_setup(patch)
    note('setup routine', sfl + setup_failures(patch, ns0))
    # tables of the page
    pg = patch.page
    ok = True
    for ptr, f in P.figs.items():
        h = hash_slot(ptr)
        while pg[PT_EN_HI - PAGE_BASE + h] and (pg[PT_LO - PAGE_BASE + h], pg[PT_HI - PAGE_BASE + h]) != (ptr & 255, ptr >> 8):
            h = (h + 1) & 255
        a = pg[PT_EN_LO - PAGE_BASE + h] | pg[PT_EN_HI - PAGE_BASE + h] << 8
        ok = ok and bytes(pg[a - PAGE_BASE:a - PAGE_BASE + len(entry_bytes(f))]) == entry_bytes(f)
    note('page tables', [] if ok else ['table differs'])
    return c


def patch_mem(patch):
    return patch.mem


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_ORG + off
    code = bytearray(patch.rom_code)
    code[a:a + len(new)] = new
    q.rom_code = bytes(code)
    q.page = page_image(q.rom_code, patch.figs, rom48())
    return q


def negative_patches(patch):
    out = _negative_patches(patch)
    for _nm, q, _word in out:
        q.ref = patch
    return out


def _negative_patches(patch):
    """-> [(name, broken patch, words one of the failures must hold)]"""
    out = []
    for nm, site, word in (('begin site not applied (flag never set)', BEGIN, 'begin'), ('note site not applied (figures drawn by the game)', NOTE, 'note'),
                           ('third site not applied (sprites never shown)', THIRD, 'commit'), ('wipe site not applied (figures stay on the title)', WIPE, 'wipe')):
        q = copy.copy(patch)
        q.sites = [s for s in patch.sites if s[0] != site]
        out.append((nm, q, word))
    out.append(('sprites one pixel right', _broken(patch, 'neg_x', b'\x21', 1), 'chunk pixels'))
    out.append(('pattern half bit lost', _broken(patch, 'neg_half', b'\xe6\x00'), 'chunk pixels'))
    out.append(('mirror taken from the table only', _broken(patch, 'neg_mir', b'\xb0'), 'chunk pixels'))
    out.append(('a picture sent to a slot on show', _broken(patch, 'neg_slot', b'\x00'), 'on show changed'))
    out.append(('a figure stays at a wipe', _broken(patch, 'neg_wipe', b'\xed\x91\x7f\x00'), 'wipe'))
    out.append(('the room for the outline forgotten', _broken(patch, 'neg_room', b'\xaf\x00'), 'chunk pixels'))
    q = copy.copy(patch)
    q.data = data_pages([{k: MAIN if v == TROUSERS else v for k, v in p.items()} for p in patch.pats])
    out.append(('his trousers in the colour of his body', q, 'colours of its chunk'))
    q, pats = copy.copy(patch), [dict(px) for px in patch.pats]
    for a, f in patch.figs.items():
        if f['hero'] and '%04X' % a in GAPS:                   # black where the scenery must show
            S = parse_stream(patch.mem, a)
            for x, y in set(figure_picture(S, True, gaps={})) - set(figure_picture(S, True)):
                for cx, cy, n in f['chunks']:
                    u, v = x + f['at'][0] - cx, y + f['at'][1] - cy
                    if 0 <= u < 16 and 0 <= v < 16:
                        pats[n][u, v] = INSIDE
    q.data = data_pages(pats)
    out.append(('the gap between his legs filled', q, 'pixels of its chunk'))
    for nm, inks, word in (('the player in another offset in one pose', {1: 6}, 'a figure in two colours'), ('a figure in the player\'s colour', {29: 1, 32: 1}, 'another figure so')):
        q = copy.copy(patch)
        q.page = page_image(q.rom_code, patch.figs, rom48(), {**TYPE_INKS, **inks})
        out.append((nm, q, word))
    q = _broken(patch, 'neg_ink', b'\x0c', -3)                 # the colour looked up by the frame, not the type
    q.page = page_image(q.rom_code, patch.figs, rom48(), {0: 4, 1: 6, 2: 4, 3: 2})
    out.append(('every figure\'s colour goes by its pose', q, 'a figure in two colours!'))
    q = copy.copy(patch)
    q.figs = dict(patch.figs)
    for a in {frame_ptr(patch.mem, 29, f) for f in range(NFRAMES)} | {frame_ptr(patch.mem, 32, f) for f in range(NFRAMES)}:
        del q.figs[a]
    q.page = page_image(q.rom_code, q.figs, rom48())
    out.append(('streams missing from the table', q, 'chunk pixels'))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : karnov (every draw-phase figure as 16 x 16 hardware sprites through the pattern cache; hooks, tables in a RAM page over slot 1)')
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures noted'] or not c['chunk pixels compared'] or not c['commits']:
            fails['no figure noted and committed: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q, word in negs:                                 # caught for its own reason: the words of the failure
            if not any(word in k and k.endswith('!') for k in verify(q, r, stop=min(quick or 1500, 1500))[0]):
                u2 = unit_tests(q, states, per=6)
                if not (any(k.endswith('FAIL!') for k in u2) and any(word in k for k in u2 if k.startswith('  first'))):
                    missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q, _w in negs})
        runchecks.measured(runchecks.RUN, 'hook events compared with the original code and the plotter\'s own pixels',
                           sum(v for k, v in c.items() if k.startswith('events ')), sum(v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if k.endswith('cases')), len(negs) - len(missed), len(negs)))
        fr = max(c['frames'], 1)
        say('Pace      : MEASURED on the simulator, hooks minus the original draw code per frame: mean %.0f T, worst frame %d T at 3.5 MHz '
            '(negative = faster than the original); pass net mean %.0f T, worst %d T; frame 69888 T, the game ticks every 3-6 frames' % (
                c['hook T (3.5 MHz, patched minus original)'] / fr, c['frame hook T max'],
                c['pass net T sum'] / max(c['commits'], 1), c['pass net T max']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d note events (%d figures noted as %d chunks, %d mirrored, %d not on screen), '
            '%d ink and %d black pixels compared, the player %d times and always in his own two colours, %d wipes with %d sprites on show, %d sprites shown at most, %d distinct chunks per pass at most, %d slot-5 maps, %d commits -> %s' % (
                os.path.basename(str(r)), c['frames'], c['passes'], c['events note'], c['figures noted'], c['chunks noted'],
                c['figures mirrored'], c['figures not on screen'], c['chunk pixels compared'], c['black pixels compared'], c['the player noted'], c['events wipe'], c['sprites on show at a wipe'], c['sprites shown max'],
                c['distinct chunks per pass max'], c['slot-5 data page maps'], c['commits'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Colours   : sprites per ink %s' % ', '.join('%s %d' % (INK_NAMES.get(int(k.split()[1]), k), v) for k, v in sorted(c.items()) if k.startswith('ink ')))
        for k, v in sorted(c.items()):
            if k.startswith('original draw via'):
                say('            %s: %d' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
