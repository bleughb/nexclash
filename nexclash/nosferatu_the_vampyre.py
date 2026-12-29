"""Nosferatu the Vampyre (Piranha, 1986) - engine 'nosferatu_the_vampyre': people, beasts and things as hardware sprites over the
game's own isometric rooms. Facts and design: games/nosferatu_the_vampyre.md; hooks: asm/nosferatu_the_vampyre_hooks.asm; sites:
docs/sites/nosferatu_the_vampyre.json (cards patch.scenery-edge-masks, patch.preserve-r, patch.pace-limiter).

The game composes every box of a room anew in a buffer, all pictures back to front. The build empties the pictures of the
moving figures and of the things in the game's memory, so it draws the room without them, with the same instructions. At the
end of each box the figures in it are made as sprites: ready patterns, less the pixels of the scenery the game draws after them
(masks made here, at build time, from the game's own pictures). One fixed colour a figure kind (KINDS), never read from the
screen: 1 the lit pixels, 2 the picture's own black (outline, hair, folds), 3 the outline where the picture has none.
Both parts of the game have the same code and pictures; the second one is loaded from tape by the game itself
(0x5B00-0x75EF only), so one build plays both.
The engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'nosferatu_the_vampyre'
T = sitetable.load(ENGINE)
S = T.site
COPY, IRQ, PAGE, BLACK, COLOUR = S('local.box.copy'), S('irq.handler'), S('screen.clear'), S('local.room.black'), S('attr.writer')
ROW = S('local.colour.row')
ICONS = (S('local.icon.left'), S('local.icon.right'))
COPIER, PLOTTER, COLOURS_AT, NODES = S('copier.entry'), S('plotter.entry'), S('local.colours'), S('local.box.nodes')
TURN_WAIT, DRAW = S('local.turn.wait'), S('local.box.draw')
LISTS = (S('local.list.behind.left'), S('local.list.behind.right'), S('local.list.room'), S('local.list.front'))
DRIVEN, BOX, BUFFER = S('local.driven'), S('local.area'), S('buffer.base')
P_LOW, P_HIGH, P_LINES, P_WIDTH = S('local.picture.low'), S('local.picture.high'), S('local.picture.lines'), S('local.picture.width')
TAIL = S('start.tail')
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
DATA_PAGE = 40                          # not-address: first Next page of pictures and masks (asm ICONPG: the things' own bytes)
WIN = 0xC000                            # not-address: MMU slot 6
MARK = 0x5A                             # not-address: byte 0 of the state page (asm MARK)
V_FRONT = 0x58                          # not-address: as in the asm
V_BAD, V_ORD, V_NL, V_SHOWN, V_BLD, V_ON, V_PEND, V_N = 0x26, 0x27, 0x3C, 0x22, 0x1B, 0x1A, 0x18, 0x21   # not-address: state page offsets (as in the asm)
COST, LISTT, CLASS, MBW, PWU, PHH = 0x60, 0x70, 0x100, 0x180, 0x200, 0x280      # not-address: state page offsets (as in the asm)
MPG, MLO, MHI, SIZL, SIZH, MASKT, TAB, ORD0, REC, FT = 0x300, 0x400, 0x500, 0x600, 0x680, 0x780, 0x800, 0xB80, 0xE00, 0x1600    # not-address: as in the asm
PICTURES, PICTURES_N = S('gfx.table'), 0x437C          # not-address: all pictures, up to the buffer's own margin (0xF8FC)
FIG0, FIG1 = 0x1A, 0x63                 # not-address: the first and the last figure picture
NOTVIEW = 0xA1                          # not-address: x of a node that is not in view
BANK_N = hwaddr.BANK_SIZE
PAGE_N = 0x2000                         # not-address: 8K page size
COPY_T = (173.5, 282.5, 391.5, 500.5, 588.5)    # not-address: T a line of the copier, by width / 8 pixels
COPY_BASE = 40                          # not-address: ... and once a box: 266 less what the hook does at the game's speed (measured on an emulator)
CONTENTION = 0.9                        # not-address: T more a screen byte written, on average, on a machine with contended memory

# The figure kinds: (name, paint key, picture numbers, RRRGGGBB). One fixed colour a kind, the palette row is its place here; the
# same bytes as asm figpal. Change both after a board test (agent-chosen but the player's, provisional).
_r = lambda a, b: tuple(range(a, b + 1))
KINDS = (('the person the player drives', 'player', (), 0xB6), ('other men', 'man', _r(0x30, 0x3F), 0x14),
         ('other women', 'woman', _r(0x40, 0x47), 0xA2), ('Nosferatu', 'nosferatu', _r(0x48, 0x53), 0xA0),
         ('dog', 'dog', _r(0x54, 0x5A), 0x8C), ('rat', 'rat', _r(0x28, 0x2B), 0x92), ('bat', 'bat', _r(0x5C, 0x5F), 0x6F),
         ('spider', 'spider', _r(0x2C, 0x2F), 0x12), ('things', 'thing', _r(0x1A, 0x1F) + _r(0x21, 0x27) + _r(0x60, 0x63), 0xB4))
THINGS = 8                              # not-address: the things' place in KINDS
KIND_OF = {p: i for i, k in enumerate(KINDS) for p in k[2]}
BLACK_RGB = 0x00                        # not-address: outline and folds
_row = lambda c: bytes([0, c, BLACK_RGB, BLACK_RGB, c]) + bytes(11)
FIGPAL = b''.join(_row(k[3]) for k in KINDS) + bytes(16 * (16 - len(KINDS)))


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def picture(m, k):
    """Picture k of memory m -> (bytes a line, lines, address, mirrored?)."""
    return m[P_WIDTH + k] & 127, m[P_LINES + k] & 127, m[P_LOW + k] | m[P_HIGH + k] << 8, bool(m[P_WIDTH + k] & 128)


_MIR = [int('{:04b}'.format(b & 15)[::-1], 2) | int('{:04b}'.format(b >> 4)[::-1], 2) << 4 for b in range(256)]


def lines_of(m, k):
    """Picture k lying plain, from its top line down: rows of bytes (4 pixels each: high half XOR low half = lit, both = black)."""
    w, h, a, mir = picture(m, k)
    rows = [bytes(m[a + w * j:a + w * j + w]) for j in range(h)][::-1]
    return mirrored(rows) if mir else rows


TURNED = (4, 6, 8, 10, 12)              # not-address: bytes a line the game's turning routine (0xAD34) knows; any other picture never turns


def mirrored(rows):
    if rows and len(rows[0]) not in TURNED:
        return rows
    return [bytes(_MIR[b] for b in r[::-1]) for r in rows]


def pixels(rows):
    """-> ({lit}, {black}) pixels (x, y from the top)."""
    lit, blk = set(), set()
    for y, r in enumerate(rows):
        for i, b in enumerate(r):
            for j in range(4):
                h, l = b >> 7 - j & 1, b >> 3 - j & 1
                if h | l:
                    (lit if h ^ l else blk).add((4 * i + j, y))
    return lit, blk


CUT = _r(0x31, 0x31) + tuple(range(0x33, 0x54, 2))      # not-address: the upper or lower half of a person: no outline at the cut


def figure(rows, k=None, outline=True):
    """{(x, y): 1 lit, 2 the picture's own black, 3 outline added} of a figure picture. outline False: without the black round it.
    The one picture that is all black (0x1D, the key, black on the floor) gets the things' colour: 4, the same as 1 on the screen."""
    lit, blk = pixels(rows)
    if not lit:
        return dict([(q, 3) for q in figoutline.outline(blk)] * bool(outline) + [(q, 4) for q in blk])
    d = dict.fromkeys(blk, 2)
    d.update(dict.fromkeys(lit, 1))
    if outline:
        h = len(rows)
        d.update((q, 3) for q in figoutline.outline(lit) if q not in d and not (k in CUT and not 0 <= q[1] < h))
        return d
    body, edge = figoutline.trim(lit, blk)
    return {q: v for q, v in d.items() if q in body or q not in edge}


def _pattern(d, tx, ty):
    return bytes(d.get((tx + 2 * k, ty + j), 0) << 4 | d.get((tx + 2 * k + 1, ty + j), 0) for j in range(16) for k in range(8))


def tiles(d, box=None):
    """{(x, y): value} -> (x0 even, y0, columns, rows, [(column, row, pattern)]); box: the pixels that set the place."""
    box = box or d
    x0, y0 = min(x for x, y in box) & ~1, min(y for x, y in box)
    nc, nr = (max(x for x, y in box) - x0) // 16 + 1, (max(y for x, y in box) - y0) // 16 + 1
    out = [(c, r, _pattern(d, x0 + 16 * c, y0 + 16 * r)) for r in range(nr) for c in range(nc)]
    return x0, y0, nc, nr, [t for t in out if any(t[2])]


def mask_rows(rows, shift):
    """A scenery picture's solid pixels, a bit a pixel, moved right by 2 x shift, one byte wider."""
    n = len(rows[0])
    w = (n + 1) // 2 + 1
    out = []
    for r in rows:
        v = 0
        for b in r:
            v = v << 4 | (b >> 4 | b & 15)
        v <<= 8 * w - 4 * n
        out.append((v >> 2 * shift).to_bytes(w, 'big'))
    return out


class _Pages:
    def __init__(self, first):
        self.first, self.pages = first, [bytearray()]

    def put(self, data):
        if len(self.pages[-1]) + len(data) > PAGE_N:
            self.pages.append(bytearray())
        at = len(self.pages[-1])
        self.pages[-1] += data
        return self.first + len(self.pages) - 1, WIN + at


def build_tables(m, t_line, nl, contended, outline=True, shape=None):
    """m: 64K with the game's pictures. -> (state page, {bank: pages})."""
    shape = shape or figure
    page = bytearray(PAGE_N)
    page[0], page[1] = MARK, 0xAF                       # not-address: the ROM's own byte 1, which the game reads through a zero pointer
    icon = bytearray(PAGE_N)
    at = 0x200                                          # not-address: after 128 x 2 words
    store = _Pages(DATA_PAGE + 1)
    for k in range(128):
        w, h, a, _mir = picture(m, k)
        if not w or not h or w & 1:
            continue
        rows = lines_of(m, k)
        ways = (rows, mirrored(rows))
        page[PWU + k], page[PHH + k] = 2 * w, h
        if k in KIND_OF:
            page[CLASS + k] = KIND_OF[k] << 4 | 1
            for i, q in enumerate(ways):
                e = FT + 16 * (2 * (k - FIG0) + i)
                whole = shape(q, k)
                x0, y0, nc, nr, ts = tiles(shape(q, k, outline), whole)
                if nc > 3 or nr > 3 or len(ts) > 6:
                    raise ValueError('picture %02X: %d x %d tiles' % (k, nc, nr))
                pg, ad = store.put(b''.join(t[2] for t in ts))
                page[e:e + 8 + len(ts)] = bytes([len(ts), pg, ad & 255, ad >> 8, x0 // 2 & 255, y0 & 255, 16 * nr, 2 * nc]
                                                + [r << 4 | c for c, r, p in ts])
                if KIND_OF[k] == THINGS:                # its own bytes, feet up, for the panel
                    raw = b''.join(q[::-1])
                    icon[4 * k + 2 * i:4 * k + 2 * i + 2] = (WIN + at).to_bytes(2, 'little')
                    icon[at:at + len(raw)] = raw
                    at += len(raw)
        else:
            n = (w + 1) // 2 + 1
            page[MBW + k] = n
            page[SIZL + k], page[SIZH + k] = n * h & 255, n * h >> 8
            for i, q in enumerate(ways):
                pg, ad = store.put(b''.join(b''.join(mask_rows(q, s)) for s in range(4)))
                page[MPG + 128 * i + k], page[MLO + 128 * i + k], page[MHI + 128 * i + k] = pg, ad & 255, ad >> 8
    for n in range(16):
        keep = lambda b: 0 if b else 15
        page[MASKT + 2 * n] = keep(n & 8) << 4 | keep(n & 4)
        page[MASKT + 2 * n + 1] = keep(n & 2) << 4 | keep(n & 1)
    for i, a in enumerate(LISTS):
        page[LISTT + 2 * i:LISTT + 2 * i + 2] = a.to_bytes(2, 'little')
    for i, t in enumerate(COPY_T):
        page[COST + 2 * i + 2:COST + 2 * i + 4] = round((t + (CONTENTION * (i + 1) if contended else 0)) / t_line * 256).to_bytes(2, 'little')
    page[COST + 12:COST + 14] = round(COPY_BASE / t_line * 256).to_bytes(2, 'little')
    page[V_NL:V_NL + 2] = nl.to_bytes(2, 'little')
    page[V_ORD] = ORD0 & 255
    page[ORD0:ORD0 + 64] = b'\xFF' * 64
    pages = [bytes(icon)] + [bytes(p) + bytes(PAGE_N - len(p)) for p in store.pages]
    if len(pages) & 1:
        pages.append(bytes(PAGE_N))
    return bytes(page), {DATA_PAGE // 2 + i: pages[2 * i] + pages[2 * i + 1] for i in range(len(pages) // 2)}


def emptied(m):
    """[(address, bytes)] of the figures' pictures, joined: what the build sets to zero."""
    on = set()
    for k in KIND_OF:
        w, h, a, _mir = picture(m, k)
        on.update(range(a, a + w * h))
    out = []
    for a in sorted(on):
        if out and out[-1][1] == a:
            out[-1][1] = a + 1
        else:
            out.append([a, a + 1])
    return [(a, bytes(m[a:b])) for a, b in out]


# ---- the build -------------------------------------------------------------------------------------------------------------

class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field; a 48K file of the game is the same
    code, the table's machine is the recording's)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * BANK_N:(i + 1) * BANK_N])


def flat_of(snap):
    """The RAM from 0x4000 of the converter's snapshot or of a SkoolKit one."""
    if hasattr(snap, 'banks') and isinstance(snap.banks, dict):
        return b''.join(bytes(snap.banks[b]) for b in (5, 2, 0))
    r = enginekit.peek(snap)
    return bytes(r(a) for a in range(hwaddr.SCREEN, 0x10000))


def is_nosferatu_the_vampyre(snap):
    """Either part, a 48K or a 128K snapshot (the game never pages): the code is the same."""
    try:
        if (getattr(snap, 'port7ffd', None) or getattr(snap, 'out7ffd', 0) or 0) & 7:
            return False
        return T.accepts(_View(flat_of(snap)))
    except (KeyError, IndexError, TypeError):
        return False


def load_profile():
    return enginekit.load_profile(ENGINE)


COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
FIG_KINDS = tuple(k[1] for k in KINDS if k[2])        # the kinds with pictures of their own: the player is drawn with a man's or a woman's
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='patterns lie off the 128-byte grid, between scenery masks', body=1, inside=2, outline=3, kinds=FIG_KINDS),
            'note': 'one colour a figure kind (eight equal RRRGGGBB; eight that differ also fill its free palette entries 8-15): %s; '
                    'figure parts by kind or kind:picture (hex), not for the player' % ', '.join(k[1] for k in KINDS)}
PAINT_KEYS = {k[1]: 16 * i + 1 for i, k in enumerate(KINDS)}        # not-address: places in FIGPAL
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
scenery_map = scenerypaint.ula_map      # the rooms stay on the screen as the game draws them: its cells are its map


def figpal(cmap=None):
    """FIGPAL with a colour map's figure kinds changed."""
    pal = bytearray(FIGPAL)
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure kind %r (kinds: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = list(e[2])
        if len(c) != 8 or not all(0 <= v <= 255 for v in c):
            raise ValueError('%s: eight colours (0-255), got %s' % (k, c))
        row = PAINT_KEYS[k] - 1
        if c[0]:                        # 0: the default
            pal[row + 1] = pal[row + 4] = c[0]
        if len(set(c)) > 1:             # painting: entries 8-15 of the kind's row, free until a figure part is given one
            pal[row + 8:row + 16] = bytes(c)
    return bytes(pal)


def _figure_patterns(nex):
    """The figure patterns of a sprite .nex, found through the tables of its state page: (banks, [(way, name, picture rows,
    top of the first tile against the picture's, [(x, y, bank, offset)])])."""
    b = rc.banks(nex)
    state = b.get(STUB_BANK, b'')[(STATE & 1) * PAGE_N:]
    if len(state) < PAGE_N or state[0] != MARK:
        raise ValueError('not a Nosferatu the Vampyre sprite build (no state page)')
    out = []
    for k in sorted(KIND_OF):
        if not state[CLASS + k] & 1:
            continue
        for way in (0, 1):
            e = FT + 16 * (2 * (k - FIG0) + way)
            n, pg, lo, hi, top = state[e], state[e + 1], state[e + 2], state[e + 3], state[e + 5]
            at = (pg & 1) * PAGE_N + (lo | hi << 8) - WIN
            out.append((way, '%s:%02X' % (KINDS[KIND_OF[k]][1], k), state[PHH + k], top - 256 if top > 127 else top,
                        [(16 * (t & 15), 16 * (t >> 4), pg // 2, at + 128 * j) for j, t in enumerate(state[e + 8:e + 8 + n])]))
    return b, out


def dress_figures(nex, rules):
    """A sprite build with a paint file's "figures" rules (nexclash/figpaint.py) on its patterns. A colour for the outline
    goes to what the build adds where a lit pixel has no black of the picture's own, and to the edge of that black (the pixels
    the option "No figure outlines" takes away); the other black is the inside. outline 0 takes away what the build adds and
    leaves the picture's own black, so it goes and comes again exactly; the whole outline off is the option."""
    from . import figpaint
    figpaint.check_rules(rules)
    b, figs = _figure_patterns(nex)
    banks = {x: bytearray(b[x]) for f in figs for _a, _b, x, _o in f[4]}
    parts = RECOLOUR['roles']
    line, lit = parts['outline'], (parts['body'], 4)         # not-address: 4 is the all-black key's own entry
    known = {'*'} | {f[1] for f in figs} | {f[1].split(':')[0] for f in figs}
    if set(rules) - known:
        raise ValueError('figures: this game has no %s (kinds %s; the player is a man or a woman)' % (
            ', '.join(sorted(set(rules) - known)), ', '.join(FIG_KINDS)))
    for _way, name, h, top, tiles_ in figs:
        data = bytearray(b''.join(banks[x][o:o + 128] for _x, _y, x, o in tiles_))
        fig = ('at', [(x, y, j) for j, (x, y, _b, _o) in enumerate(tiles_)])
        rule = figpaint.rule_for(rules, name)
        px = figpaint.pixels(bytes(data), fig)
        if rule.get('outline'):
            body, edge = figoutline.trim({q for q, v in px.items() if v in lit}, {q for q, v in px.items() if v == parts['inside']})
            own = {q for q in edge - body if px.get(q) == parts['inside']} if rule['outline'] != line else set()
            cut = int(name.split(':')[1], 16) in CUT
            want = set()
            if line not in px.values():
                want = {q for q in figoutline.outline({q: v for q, v in px.items() if v in lit})
                        if q not in px and not (cut and not 0 <= q[1] + top < h)}
            for j, (x, y, _b, _o) in enumerate(tiles_):
                for q in own | want:
                    u, v = q[0] - x, q[1] - y
                    if 0 <= u < 16 and 0 <= v < 16:
                        k, sh = 128 * j + 8 * v + u // 2, 0 if u & 1 else 4    # not-address: two dots a byte
                        data[k] = data[k] & ~(15 << sh) | line << sh
            if not own and not want and line not in px.values():
                rule.pop('outline')                             # nothing to colour and nothing to add
        new = figpaint.apply(bytes(data), {name: fig}, parts, {name: rule})
        for j, (_x, _y, x, o) in enumerate(tiles_):
            banks[x][o:o + 128] = new[128 * j:128 * j + 128]
    return rc.splice(nex, {x: bytes(v) for x, v in banks.items() if v != b[x]})[0]


def load_colours():
    """The build's colour map ({} = FIGPAL)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_identity(peek):
    """What a paint file's keys mean: the figure kinds of the pictures whose unpatched code and tables these bytes are."""
    d = hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and S(k) not in PATCHED:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure kind, one RRRGGGBB colour (1)',
            'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build with the figure kinds' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    setup = bytes.fromhex(prof['setup'])
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    if STUB_BANK not in b or DATA_PAGE // 2 not in b:
        raise ValueError('not a Nosferatu the Vampyre sprite build (banks %d and %d)' % (STUB_BANK, DATA_PAGE // 2))
    new = bytearray(b[STUB_BANK])
    have = bytearray(new[SETUP_AT:SETUP_AT + len(setup)])
    have[k:k + len(FIGPAL)] = FIGPAL
    if bytes(have) != setup:
        raise ValueError('not this version\'s Nosferatu the Vampyre sprite build (its start-up code differs)')
    new[SETUP_AT + k:SETUP_AT + k + len(FIGPAL)] = figpal(cmap)
    out, changed = rc.splice(nex, {STUB_BANK: bytes(new)})
    return out, {'banks changed': changed}


HOOKS = [(COPY, 'e_box', 0xCD), (IRQ, 'e_irq', 0xC3), (PAGE, 'e_wipe', 0xCD), (ROW, 'e_row', 0xCD), (BLACK, 'e_black', 0xCD), (COLOUR, 'e_colour', 0xCD),
         (ICONS[0], 'e_icon', 0xCD), (ICONS[1], 'e_icon', 0xCD)]
PATCHED = {h[0] for h in HOOKS}
INTERIORS = {a + k: a for a in PATCHED - {COLOUR, PAGE} for k in (1, 2)}    # these two: an LDIR that comes round to itself
TIMING = {False: (224, 312), True: (228, 311)}          # not-address: 128K? -> T a line, lines a frame


class Patch:
    name = 'Nosferatu the Vampyre: people, beasts and things -> hardware sprites behind the game\'s own scenery (alt ROM hooks)'

    def __init__(self, hooks=True, rom_code=None, outline=True, cmap=None, leave=(), break_page=None, keep_pictures=False, shape=None):
        self.shape, self.twisted = shape or figure, None
        self.hooks, self.outline, self.leave, self.break_page, self.keep_pictures = hooks, outline, leave, break_page, keep_pictures   # with shape and rom_code: negative controls only
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.pal = FIGPAL
        if hooks:
            self.pal = figpal(load_colours() if cmap is None else cmap)
            o = self.syms['figpal'] - self.syms['setup']
            if self.stub_extra[o:o + len(FIGPAL)] != FIGPAL:
                raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
            self.stub_extra = self.stub_extra[:o] + self.pal + self.stub_extra[o + len(FIGPAL):]
            if ROM_ORG + len(self.rom_code) > 0x3D00:           # not-address: the ROM's font, which the game prints with
                raise ValueError('ROM hooks too long')
        self.hook_page_data = b''               # apply() makes it from the snapshot's own pictures
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game keeps its variables at 0x5B00-0x5BFF
        self.tail_addr = TAIL
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        self.rom = open(ROM128[1], 'rb').read()
        self.altrom_low = (ALT_PAGE + 1, self.rom[:8192])
        self.slot1 = (ALT_PAGE, ROM_ORG + max(1, len(self.rom_code)))
        page = bytearray(self.rom[0x2000:0x4000])       # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites, self.extra_banks, self.is128 = [], {}, True

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Nosferatu the Vampyre must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Nosferatu the Vampyre code: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.is128 = bool(snap.is128)
        if self.hooks:
            m = bytes(BANK_N) + bytes(ram)
            self.lines = {k: lines_of(m, k) for k in range(128)}
            self.gfx = m[P_WIDTH:P_WIDTH + 128], m[PICTURES:PICTURES + PICTURES_N]
            data, banks = build_tables(m, *TIMING[self.is128], True, self.outline, self.shape)
            if self.break_page:
                data = self.break_page(bytearray(data))
            self.hook_page_data = bytes(data)
            self.extra_banks.update(banks)
            self.sites = [(a, m[a:a + 3 + (a == PAGE)], bytes([op]) + self.syms[n].to_bytes(2, 'little') + bytes(a == PAGE)) for a, n, op in HOOKS
                          if n not in self.leave]
            if not self.keep_pictures:
                self.sites += [(a, d, bytes(len(d))) for a, d in emptied(m)]
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
        snap.banks[5] = bytes(ram[:BANK_N])
        snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
        snap.banks[0] = bytes(ram[2 * BANK_N:])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Nosferatu the Vampyre plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one event ------------------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    return bytearray(patch.altrom_low[1]) + bytearray(patch.page)


class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextRegs, the state page, and the screen of the
    converted game (the room without its figures) beside the original's."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: sprite pattern RAM
        self.nr = {7: 0, 0x15: 0}
        self.state = bytearray(patch.hook_page_data)
        self.screen = self.seen = None
        self.last = {}                          # node -> (picture, x, bottom line) when it was last drawn whole
        self.torn = {}                          # figures a box of the original has cut: node -> their place, till it draws them whole

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.screen, q.seen, q.torn, q.last = self.screen and bytearray(self.screen), self.seen, dict(self.torn), dict(self.last)
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus the pages: NextReg 0x50 = the state page or 0xFF, the alt ROM; 0x56 = a data page or the game's own (0)."""

    def __init__(self, sim, ns, alt, patch, **kw):
        self.ns, self.alt, self.patch, self.at, self.over, self.bad, self.palw, self.own = ns, alt, patch, 0xFF, 0, 0, 0, None
        hooklib.NextModel.__init__(self, sim, **kw)
        self.attrs, self.pattern, self.nr = ns.attrs, ns.pattern, ns.nr
        self.clip = [0, 255, 0, 191]

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg in (0x40, 0x41, 0x43, 0x44):
            self.palw += 1                      # the colours are set once at start-up (setup), never while playing
        if reg == 0x50 and v != self.at:
            if v not in (STATE, 0xFF):
                self.bad += 1
            else:
                if self.at == STATE:
                    self.ns.state[:] = m[0:PAGE_N]
                m[0:PAGE_N], self.at = self.ns.state if v == STATE else self.alt[:PAGE_N], v
        elif reg == 0x56 and v != self.over:
            b = self.patch.extra_banks.get(v // 2) if v >= DATA_PAGE else None
            if v and b is None:
                self.bad += 1
            else:
                if self.over == 0:
                    self.own = bytes(m[WIN:WIN + PAGE_N])
                elif bytes(m[WIN:WIN + PAGE_N]) != self.data(self.over):
                    self.bad += 1               # a data page was written
                m[WIN:WIN + PAGE_N], self.over = self.own if v == 0 else self.data(v), v
        if reg == 0x1C and v & 2:
            self.ci = 0
        elif reg == 0x19:
            self.clip[self.ci & 3] = v
            self.ci += 1
        hooklib.NextModel.nextreg(self, reg, v)
    ci = 0

    def _attr(self, n, k, v):
        if self.nr.get(0x15, 0) & 1 and self.attrs[n][k] != v and self.line() < 192:
            self.torn += 1                      # a sprite on show changed while the beam draws the picture
        hooklib.NextModel._attr(self, n, k, v)
    torn, int_at = 0, None

    def data(self, v):
        return self.patch.extra_banks[v // 2][(v & 1) * PAGE_N:][:PAGE_N]

    keys = None

    def read_port(self, regs, port):
        if self.keys and not port & 1:
            return self.keys.read_port(regs, port)
        return hooklib.NextModel.read_port(self, regs, port)


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots; a 48K one is flat)."""
    try:
        return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))
    except AttributeError:
        return bytearray(M[0:0x10000])


class _Ports:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(sim, stop, limit=400000):              # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---- what the player sees --------------------------------------------------------------------------------------------------
# A picture line is one int of 256 bits, the leftmost pixel the highest bit.

_LINE = [hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)]
FULL = (1 << 256) - 1


def screen_lines(m, base=0):
    """The 192 lines of a screen: m[address - base]."""
    return [int.from_bytes(m[a - base:a - base + 32], 'big') for a in _LINE]


class Pictures:
    """16 x 16 patterns -> 16 x (solid, lit, added outline, the key's own) of 16 bits, kept by their bytes."""

    def __init__(self):
        self.d = {}

    def get(self, b):
        r = self.d.get(b)
        if r is None:
            r = []
            for j in range(16):
                v = [q for x in b[8 * j:8 * j + 8] for q in (x >> 4, x & 15)]
                bit = lambda f: sum(1 << 15 - i for i in range(16) if f(v[i]))
                r.append((bit(lambda q: q), bit(lambda q: q in (1, 4)), bit(lambda q: q == 3), bit(lambda q: q == 4)))
                if any(q > 4 for q in v):
                    r[-1] = None
            self.d[b] = r
        return r


def sprite_lines(attrs, pattern, pics):
    """attrs: [(5 bytes)] in sprite order -> ([solid], [lit], [added], [key], [(palette row, solid)] a sprite) of 192 lines, the
    higher sprite in front; None for a sprite that is not a plain visible 4-bit one."""
    solid, lit, add, key = ([0] * 192 for _ in range(4))
    for a in attrs:
        if a[3] & 0xC0 != 0xC0 or a[4] & 0xAE != 0x80 or a[2] & 0x0E:
            return None
        x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        x, y = (x - 512 if x > 400 else x) - 32, (y - 512 if y > 400 else y) - 32
        n = (a[3] & 63) << 1 | a[4] >> 6 & 1
        sh = 240 - x
        for j, r in enumerate(pics.get(bytes(pattern[n * 128:n * 128 + 128]))):
            if r is None:
                return None
            if 0 <= y + j < 192 and r[0]:
                s, l, o, k = ((v << sh if sh >= 0 else v >> -sh) & FULL for v in r)
                i = y + j
                solid[i] |= s
                lit[i], add[i], key[i] = lit[i] & ~s | l, add[i] & ~s | o, key[i] & ~s | k
    return solid, lit, add, key


def nodes(m):
    """The game's nodes in drawing order: [(node, list)]."""
    out = []
    for i, h in enumerate(LISTS):
        a = m[h] | m[h + 1] << 8
        while a >> 8 and len(out) < 200:        # not-address: a guard
            out.append((a, i))
            a = m[a] | m[a + 1] << 8
    return out


def signed(v, top):
    return v - 256 if v >= top else v


def kind_row(m, a):
    """The palette row a node's figure must have: by its picture number; the driven person his own. None: scenery."""
    k = KIND_OF.get(m[a + 4] & 127)
    return 0 if k is not None and a == m[DRIVEN] | m[DRIVEN + 1] << 8 else k


def table_of(ns):
    """The sprite table the next switch shows."""
    st = ns.state
    return [list(st[TAB + 5 * i:TAB + 5 * i + 5]) for i in range(st[V_N])]


# ---- the events --------------------------------------------------------------------------------------------------------------
CMP = hooklib.CMP_R
INT_LINE = 248                          # not-address: video line of the frame interrupt, both machines
MAX_CLEARANCE = 80                      # not-address: stack bytes below SP a hook may leave different
BUFFER_LOW = BUFFER - 0x104             # not-address: a picture cut at the box's foot is drawn from below the buffer
BUFFER_N = 0x200                        # not-address: the buffer and what lies behind it
T_MOST = 700                            # not-address: a box may be this many T longer or shorter than the original's


def patched_mem(patch, mem, alt, ns):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    if ns.screen is not None:
        p[hwaddr.SCREEN:hwaddr.ATTR_END + 1] = ns.screen
    return p


def follow(ns, mem):
    """What the game wrote on the screen since the last event is on the converted game's screen too."""
    cur = bytes(mem[hwaddr.SCREEN:hwaddr.ATTR_END + 1])
    if ns.screen is None:
        ns.screen, ns.seen = bytearray(cur), cur
        return
    if cur != ns.seen:
        for b in range(0, len(cur), 256):
            if cur[b:b + 256] != ns.seen[b:b + 256]:
                for i in range(b, min(b + 256, len(cur))):
                    if cur[i] != ns.seen[i]:
                        ns.screen[i] = cur[i]
        ns.seen = cur


def _diffs(x, y, lo, step=256):
    """Addresses lo..0xFFFF where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, 0x10000, step):
        if x[b:b + step] != y[b:b + step]:
            out += [a for a in range(b, b + step) if x[a] != y[a]]
    return out


def own_bytes(patch):
    """Addresses the converted game keeps other bytes at: the patched places and the empty pictures."""
    if getattr(patch, '_own', None) is None:
        patch._own = {a + i for a, old, new in patch.sites for i in range(len(new))}
    return patch._own


def twin(patch, mem, R, ns, alt, stop, speed=0, irq=None, line=None):
    """The original and the patched game from one state to stop(registers). irq: the frame interrupt comes after so many
    instructions of each, at the same place of the game's time as near as may be. -> (original, patched, model, problem, T each)"""
    from .simpool import machine
    tl, nl = TIMING[patch.is128]
    so = machine(_rw(), mem, list(R), 'o', copy=True)
    so.set_tracer(_Ports())
    sp = machine(_rw(), patched_mem(patch, mem, alt, ns), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, alt, patch, speed=speed, t_line=tl, lines=nl, line=(INT_LINE + R[25] // tl if line is None else line) % nl)
    t0, t = nm.now(), R[25]
    try:
        for sim, at in ((so, irq and irq[0]), (sp, irq and irq[1])):
            if irq:
                left = [at]

                def there(q):
                    left[0] -= 1
                    return left[0] < 0 and q[26] or stop(q)
                if not _run(sim, there):
                    return so, sp, nm, 'no place for the interrupt', 0, 0
                if stop(sim.registers):
                    return so, sp, nm, 'late', 0, 0
                if sim is sp:
                    nm.int_at = sim.registers[24]
                sim.accept_interrupt(sim.registers, sim.memory, 0)
            if not _run(sim, stop):
                return so, sp, nm, 'the %s did not reach the end' % ('original' if sim is so else 'patched game'), 0, 0
    except Exception as e:                      # a model failure is a failure of the case
        return so, sp, nm, 'the code raised %s' % str(e)[:80], 0, 0
    if irq:
        nm.torn = 0                             # the case puts the interrupt anywhere, the beam is not where it comes in truth
    return so, sp, nm, None, so.registers[25] - t, nm.now() - t0


def common(patch, f, so, sp, nm, ns, speed, sp0, dead=()):
    """Checks every hook shares: registers (R too), pages and speed given back, no colour written, the game's memory equal."""
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP + [24] if ro[k] != rp[k] and k not in dead]
    if diff == [15] and nm.int_at is not None and patch.syms['box_back'] <= nm.int_at < patch.syms['box_out']:
        diff = []                               # the known limit: R alone, for an interrupt in the hook's last few instructions
        nm.c['R alone, an interrupt as the hook hands back'] += 1
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if nm.at != 0xFF or nm.over or nm.bad:
        f.append(('a page left mapped, written or a stray MMU write', nm.at, nm.over, nm.bad))
    if nm.at == 0xFF and bytes(sp.memory[0:hwaddr.SCREEN]) != bytes(nm.alt):
        f.append('a hook wrote into the alternate ROM: lost on the machine')
    if nm.palw:
        f.append('a sprite colour changed in play')
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.torn:
        f.append(('a sprite on show changed while the beam was in the picture', nm.torn))
    if nm.c['upload into a shown pattern!']:
        f.append('a pattern sent into one on show')
    if ns.state[V_BAD]:
        f.append(('no room for a figure or a tile', ns.state[V_BAD]))
        ns.state[V_BAD] = 0
    own = own_bytes(patch)
    md = [a for a in _diffs(bytes(so.memory), bytes(sp.memory), hwaddr.ATTR_END + 1) if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE
          and a not in own and not BUFFER_LOW <= a < BUFFER + BUFFER_N]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:6]]))


def keep(ns, so, sp):
    """The screens of both games after an event."""
    ns.screen = bytearray(sp.memory[hwaddr.SCREEN:hwaddr.ATTR_END + 1])
    ns.seen = bytes(so.memory[hwaddr.SCREEN:hwaddr.ATTR_END + 1])


def unsure(patch, m, ns, info):
    """The places where the original's own picture is a mixture for the moment: the top lines of a picture that is taller than its
    node (its boxes never draw them again), and a figure that has moved in memory while the box of another one cuts through it
    (its own box follows in the same turn; the converted game shows it whole); a picture that shares its bytes with another number and
    was turned round under that one's mark (the chairs 2 and 4: the game then draws it the wrong way round). -> 192 lines of bits not compared"""
    skip = [0] * 192
    bx, by, bw, bh = m[BOX:BOX + 4]

    def lay(x, y, w, h):
        a, b = max(0, 2 * x), min(256, 2 * (x + w))
        if a < b:
            v = (1 << b - a) - 1 << 256 - b
            for i in range(max(0, 192 - y - h), min(192, 192 - y)):
                skip[i] |= v
    alive = set()
    if patch.twisted is None:
        same = collections.defaultdict(list)
        for k in range(128):
            if picture(m, k)[0] in TURNED:
                same[picture(m, k)[2]].append(k)
        patch.twisted = [k for v in same.values() if len(v) > 1 for k in v]
    lies = {}
    for k in patch.twisted:                     # the bytes themselves tell which way the picture lies, its own mark may be wrong
        w, h, at, mark = picture(m, k)
        first = patch.lines[k]
        now = [bytes(m[at + w * j:at + w * j + w]) for j in range(h)][::-1]
        lies[k] = now != first and mark == (now != mirrored(first)) or now == first and mark
    for a, _l in nodes(m):
        k = m[a + 4] & 127
        if lies.get(k) and m[a + 5] != NOTVIEW:
            info['pictures the original shows the wrong way round'] += 1
            lay(signed(m[a + 5], 0xA0), signed(m[a + 7], 224), m[a + 6], m[a + 8])
        if k not in KIND_OF or m[a + 5] == NOTVIEW:
            continue
        alive.add(a)
        x, y, w, h, n = signed(m[a + 5], 0xA0), signed(m[a + 7], 224), m[a + 6], m[a + 8], m[P_LINES + k] & 127
        if n > h:
            lay(x, y + h, w, n - h)
        now = m[a + 4], x, y
        whole = bx <= max(x, 0) and min(x + w, 128) <= bx + bw and by <= max(y, 0) and min(y + h, 192) <= by + bh
        if whole or a not in ns.last:
            ns.last[a] = now
            ns.torn.pop(a, None)
        elif x < bx + bw and bx < x + w and y < by + bh and by < y + h and now != ns.last[a]:
            info['figures a box cuts'] += 1
            ns.torn[a] = [(x - 1, y - 1, w + 2, h + 2), (ns.last[a][1] - 1, ns.last[a][2] - 1, w + 2, h + 2)]
        for q in ns.torn.get(a, ()):
            lay(*q)
    for a in set(ns.last) - alive:
        del ns.last[a]
        ns.torn.pop(a, None)
    return skip


def seen_equal(patch, m, ns, pics, attrs, f, info):
    """The converted game's screen under its sprites against the original's screen m, pixel by pixel; the figures' colours."""
    r = sprite_lines(attrs, ns.pattern, pics)
    if r is None:
        f.append('a sprite that is not a plain 4-bit one')
        return
    solid, lit, add, key = r
    o, b = screen_lines(m, 0), screen_lines(ns.screen, hwaddr.SCREEN)
    skip = unsure(patch, m, ns, info)
    bad, first = 0, None
    for y in range(192):
        no = add[y] | key[y] | skip[y]
        want = o[y] & ~no & FULL
        got = (b[y] & ~solid[y] | lit[y]) & ~no & FULL
        if want != got:
            d = want ^ got
            bad += bin(d).count('1')
            first = first or (y, 256 - d.bit_length())
        info['pixels'] += bin(solid[y]).count('1')
    if bad:
        f.append(('the picture differs from the original\'s', bad, first))
    info['cells'] = sum(1 for i in range(hwaddr.ATTR_SIZE) if ns.screen[hwaddr.ATTR - hwaddr.SCREEN + i] != m[hwaddr.ATTR + i])


def colours_right(m, ns, f):
    """Every record's palette row is its node's kind's."""
    st = ns.state
    alive = dict(nodes(m))
    for i in range(32):
        e = REC + 64 * i
        a = st[e] | st[e + 1] << 8
        if a >> 8 and a in alive:
            for k in range(st[e + 3]):
                if st[e + 8 + 5 * k + 2] >> 4 != kind_row(m, a):
                    f.append(('a figure not in its kind\'s colour', '%04X' % a, m[a + 4]))
                    return


def box_event(patch, mem, R, ns, alt, pics, speed=0, irq=None, line=None):
    """One box from its nodes to its copy (0xA05B .. 0xA093), the original and the converted game. -> (failures, measures)"""
    f, info = [], collections.Counter()
    follow(ns, mem)
    sp0 = R[12]
    so, sp, nm, why, t_old, t_new = twin(patch, mem, R, ns, alt, lambda r: r[24] == COPY + 3 and r[12] == sp0, speed, irq, line)
    if why:
        return [why], info
    info['t'] = t_new - t_old / (1.0, 2.0, 4.0, nm.fast)[speed]
    info['t_old'] = t_old
    dead = ()
    pixel = [k for k in (0, 1, 3, 16, 17) if so.registers[k] != sp.registers[k]]
    if pixel:                                   # registers that hold the last byte of the picture: the original without its figures
        m0 = bytearray(mem)
        for a, old, new in patch.sites:
            if len(new) > 3:
                m0[a:a + len(new)] = new
        from .simpool import machine
        s3 = machine(_rw(), m0, list(R), 'c', copy=True)
        _run(s3, lambda r: r[24] == COPY + 3 and r[12] == sp0)
        dead = [k for k in pixel if s3.registers[k] == sp.registers[k]]
        info['last picture byte without the figure'] = 1
    common(patch, f, so, sp, nm, ns, speed, sp0, dead)
    keep(ns, so, sp)
    m = bytes(so.memory)
    info['uploads'] = nm.c['pattern bytes'] // 128
    info['R alone, an interrupt as the hook hands back'] = nm.c['R alone, an interrupt as the hook hands back']
    if not ns.state[V_BLD]:
        seen_equal(patch, m, ns, pics, table_of(ns), f, info)
        colours_right(m, ns, f)
    info['sprites'] = ns.state[V_N]
    return f, info


def small_event(patch, mem, R, ns, alt, pc, pics, speed=0):
    """The colour, black, page, icon and interrupt hooks: from the site to the instruction after it (the interrupt's: to where the
    handler goes on). -> failures"""
    f, info = [], collections.Counter()
    follow(ns, mem)
    sp0 = R[12]
    end = COLOURS_AT if pc == BLACK else pc + 3 + (pc == PAGE)
    if pc == PAGE:
        end = PAGE + 4                          # not-address: past the OUT
    so, sp, nm, why, _a, _b = twin(patch, mem, R, ns, alt, lambda r: r[24] == end, speed)
    if why:
        return [why]
    common(patch, f, so, sp, nm, ns, speed, sp0, (0, 1) if pc == IRQ else (1,) if pc in (BLACK, PAGE, COLOUR) else ())
    keep(ns, so, sp)
    m = bytes(so.memory)
    on = ns.nr[0x15] & 1
    vis = [a for a in ns.attrs if a[3] & 0x80]
    if pc == COLOUR:
        a = R[0]
        want = a & 7 != a >> 3 & 7
        if bool(ns.state[V_ON]) != want or bool(on) != want and not ns.state[V_FRONT]:
            f.append('sprites on in the dark or off in a lit room')
        if want and len(vis) != ns.state[V_N] and not ns.state[V_PEND]:
            f.append('the room is lit and its figures are not there')
        if want:
            seen_equal(patch, m, ns, pics, table_of(ns), f, info)
            colours_right(m, ns, f)
    elif pc == PAGE and (on or vis):
        f.append('sprites left on')
    elif pc in ICONS:
        if ns.screen[:hwaddr.ATTR - hwaddr.SCREEN] and bytes(so.memory[BUFFER:BUFFER + BUFFER_N]) != bytes(sp.memory[BUFFER:BUFFER + BUFFER_N]):
            f.append('the panel\'s picture is another one')
    return f


# ---- figures and light, line by line of the beam ----------------------------------------------------------------------------
WIPE = PAGE                             # the text page's clear
LIGHT_FRAMES = 3                        # not-address: frames watched after a room's colours or a page clear begin to change


def _beam(sim, now, tl, nl, line0, look, frames=LIGHT_FRAMES):
    """Run sim on with the frame interrupts, look(k, line) as the beam comes to each picture line (the k-th since the start)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    t0, k = now(), 1
    while k < frames * nl:
        ops[mem[R[24]]]()
        while now() - t0 >= k * tl:
            y = (line0 + k) % nl
            if y < 192:
                look(k, y)
            elif y == INT_LINE and R[26]:
                sim.accept_interrupt(R, mem, 0)
            k += 1


def _cells(attrs, pattern, pics, y, base=None):
    """The cells (bit 31 the left one) in which the sprites have a pixel on line y."""
    out = 0
    for a in attrs:
        if a[3] & 0x80:
            x, b = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
            x, b = (x - 512 if x > 400 else x) - 32, (b - 512 if b > 400 else b) - 32
            if b <= y < b + 16:
                n = (a[3] & 63) << 1 | a[4] >> 6 & 1
                s = pics.get(bytes(pattern[n * 128:n * 128 + 128]))[y - b]
                for i in range(16):
                    if s and s[0] >> 15 - i & 1 and 0 <= x + i < 256:
                        out |= 1 << 31 - (x + i >> 3)
    return out


# A known limit (games/<game>.md, not repaired: both repairs took more figures off too early): e_black clears its tables before the
# colours turn black. A black that starts at these video lines leaves a figure in the top rows on show for one picture more than
# the original's light. Measured: a sweep of 18,582 starts, 1,389 with such a figure, at most 33 cell-lines. Only that is let by.
BLACK_LINES = (0, 16), (242, 247), (304, 310)   # not-address: video lines of the black's start, both ends in
BLACK_CELLS = 33                        # not-address: the most cell-lines of one start
BLACK_LOW = 22                          # not-address: the lowest line of the picture it reaches
FULL32 = 0xFFFFFFFF                     # not-address: the 32 cells of a line


def black_limit(pc, line0, nl, over, own):
    """over = [(k, line, cells)]: figure cells over the original's dark, k lines after the start; own = the lines k where one stands
    over the build's own dark cells. -> what does not fit the known limit (an empty set: all of it does)."""
    out = set()
    if pc != BLACK:
        out.add('not a black')
    if not any(a <= line0 <= b for a, b in BLACK_LINES):
        out.add('start line')
    if any(y > BLACK_LOW for _k, y, _n in over):
        out.add('row')
    if sum(n for _k, _y, n in over) > BLACK_CELLS:
        out.add('cells')
    if len({(line0 + k) // nl for k, _y, _n in over}) > 1:
        out.add('second picture')
    if len(own) > 1:
        out.add('own dark')
    return out


def dark_fault(dark, why, real):
    """Whether dark cell-lines of one start fail: always at a start of a recording (real), elsewhere outside the known limit."""
    return bool(dark) and (real or why != set())


def light_event(patch, mem, R, ns, alt, pics, line0=None, plant=None):
    """From the place where the colours of a room or a text page's clear begin (BLACK, COLOUR, PAGE) the original and the converted
    game run on by their own clocks. As the beam comes to each line: a figure's cell the original shows dark (ink = paper, or wiped)
    must show no sprite; one it shows lit should. -> (cells of figures over the dark, cells of figures missing in the light,
    figures at all?, None or what of the dark does not fit black_limit()). plant = {picture after the start (0 the
    first): cell-lines}: a planted fault in place of the sprites, that many dark cell-lines from line 0 down in each."""
    from .simpool import machine
    tl, nl = TIMING[patch.is128]
    line0 = (INT_LINE + R[25] // tl) % nl if line0 is None else line0
    follow(ns, mem)
    lit = {}

    def light(m, y):
        c, a, out = y >> 3, hwaddr.ATTR + (y >> 3) * 32, 0
        for x in range(32):
            v = m[a + x]
            if v & 7 != v >> 3 & 7:
                if so.registers[24] != WIPE or (so.registers[4] << 8 | so.registers[5]) <= hwaddr.SCREEN + 0x700 + ((c & 24) << 8) + ((c & 7) << 5) + x:
                    out |= 1 << 31 - x          # a wiped cell: the clear (LDIR, DE) is past the last of its eight lines
        return out
    so = machine(_rw(), bytearray(mem), list(R), 'o', copy=True)
    so.set_tracer(_Ports())
    _beam(so, lambda: so.registers[25], tl, nl, line0, lambda k, y: lit.__setitem__(k, light(so.memory, y)))
    ns.nr[7] = 0
    sp = machine(_rw(), patched_mem(patch, mem, alt, ns), list(R), 'p', copy=True)
    nm = _Nm(sp, ns, alt, patch, speed=0, t_line=tl, lines=nl, line=line0)
    goes = R[24] in (BLACK, PAGE)
    first = [list(a) for a in ns.attrs], bytes(ns.pattern)
    seen, old, own = {}, {}, {}
    left = dict(plant or {})

    def look(k, y):
        clip = getattr(nm, 'clip', (0, 255, 0, 191))
        v = _cells(ns.attrs, ns.pattern, pics, y) if ns.nr.get(0x15, 0) & 1 and clip[2] <= y <= clip[3] else 0
        if plant:
            v, pic = 0, (line0 + k) // nl
            if k in lit and y <= BLACK_LOW and left.get(pic):
                free = FULL32 & ~lit[k]
                for _i in range(min(2, left[pic])):
                    v |= free & -free
                    free &= free - 1
                left[pic] -= bin(v).count('1')
        seen[k] = y, v
        a = hwaddr.ATTR + (y >> 3) * 32
        own[k] = 0 if plant else v & sum(1 << 31 - x for x in range(32) if sp.memory[a + x] & 7 == sp.memory[a + x] >> 3 & 7)
        if goes:
            old[y] = old.get(y) or _cells(*first, pics, y)
    on = ns.nr.get(0x15, 0) & 1
    _beam(sp, nm.now, tl, nl, line0, look)
    last = {y: (old.get(y, 0) if on else 0) if goes else _cells(ns.attrs, ns.pattern, pics, y) if ns.nr.get(0x15, 0) & 1 else 0 for y in range(192)}
    dark = sum(bin(v & ~lit[k]).count('1') for k, (y, v) in seen.items() if k in lit)
    miss = sum(bin(last[y] & lit[k] & ~v).count('1') for k, (y, v) in seen.items() if k in lit)
    over = [(k, y, bin(v & ~lit[k]).count('1')) for k, (y, v) in seen.items() if k in lit and v & ~lit[k]]
    return dark, miss, any(last.values()), black_limit(R[24], line0, nl, over, [k for k in own if own[k]]) if over else None


PCS = {NODES, IRQ, PAGE, BLACK, COLOUR, ROW} | set(ICONS) | set(INTERIORS)
NAMES = {NODES: 'box', IRQ: 'interrupt', PAGE: 'page', BLACK: 'black', COLOUR: 'colour', ROW: 'colour row', ICONS[0]: 'icon', ICONS[1]: 'icon'}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook run the original and the converted game from the same state: registers, R,
    memory equal; after every box the converted game's screen with its sprites must be the original's picture, pixel by pixel.
    -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt, ns, pics = alt_of(patch), Ns(patch), Pictures()
    states, hits = [], collections.Counter()
    st = {'frame': 0, 't': 0.0, 'old': 0.0, 'lo': 1e9, 'hi': -1e9}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        name = NAMES[pc]
        R = list(sim.registers)
        if pc == PAGE and (R[2] << 8 | R[3]) != 0x1AFF:       # not-address: the clear's length: LDIR comes round to itself
            return
        mem = flat64(sim.memory)
        c[name] += 1
        before = None
        if collect and c['kept ' + name] < 400:
            before = ns.copy()
        if pc == NODES:
            fl, info = box_event(patch, mem, R, ns, alt, pics)
            if 't' in info:
                st['t'] += info['t']
                st['old'] += info['t_old']
                st['lo'], st['hi'] = min(st['lo'], info['t']), max(st['hi'], info['t'])
                c['patterns sent'] += info['uploads']
                c['sprite pixels compared'] += info['pixels']
                c['most sprites'] = max(c['most sprites'], info['sprites'])
                c['most patterns in use'] = max(c['most patterns in use'], sum(1 for v in ns.state[0x700:0x780] if v))      # not-address: asm PST
                c['figures a box cuts'] += info['figures a box cuts']
                c['nodes the original shows the wrong way round'] += info['pictures the original shows the wrong way round']
                c['visible colour cells checked'] += hwaddr.ATTR_SIZE if info['pixels'] else 0
                c['visible colour cells holding a figure colour'] += info['cells']
            rich = (info['uploads'], info['sprites'] // 4)
            if before and c['kept %s' % (rich,)] < collect and not ns.state[V_BLD]:
                c['kept %s' % (rich,)] += 1
                states.append((name, R, bytes(mem), before, pc))
        else:
            dark = 0
            why = None
            if pc in (BLACK, COLOUR, PAGE):
                dark, late, any_, why = light_event(patch, bytearray(mem), list(R), ns.copy(), alt, pics)
                c['room colours and wipes with figures, watched line by line'] += any_
                c['... figure cells over the dark'] += dark
                c['... with figures one picture late'] += bool(late)
                c['... the known limit of a black used'] += why == set()       # in a replay a failure like any other
            fl = small_event(patch, mem, R, ns, alt, pc, pics)
            if dark_fault(dark, why, True):
                fl = fl + [('figures over cells the original shows dark', dark)]
            if before and c['kept ' + name] < collect * (3 if pc == COLOUR else 1):
                c['kept ' + name] += 1
                states.append((name, R, bytes(mem), before, pc))
        for k in fl:
            fail('%s: %s' % (name, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] and b in PCS:
            c['jump into a patched instruction (%X)!' % b] += 1
    c['frames'] = fc
    if c['box']:
        c['box T over the original: mean'] = int(st['t'] / c['box'])
        c['box T over the original: least'] = int(st['lo'])
        c['box T over the original: most'] = int(st['hi'])
        c['box T of the original: mean'] = int(st['old'] / c['box'])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def _name(k):
    return k[0] if isinstance(k, tuple) else k


def draw_box(patch, mem, R, ns, alt, pics, box, speed=0):
    """The game's own box routine (0x9FEB) called for box = (x, width, bottom line, lines), original and converted. The box runs up to
    its nodes first (the same in both), then as in the replay. -> (failures, measures, the original's memory after it) or None when
    the game draws nothing there."""
    from .simpool import machine
    r = list(R)
    r[4], r[5], r[6], r[7] = box[0] & 255, box[1], box[2] & 255, box[3]
    r[24] = DRAW
    m = bytearray(mem)
    sp = r[12]
    m[sp:sp + 2] = TURN_WAIT.to_bytes(2, 'little')
    sim = machine(_rw(), m, r, 'x', copy=True)
    if not _run(sim, lambda q: q[24] in (NODES, TURN_WAIT)):
        return ['the box routine does not get to its nodes'], collections.Counter(), m
    if sim.registers[24] == TURN_WAIT:
        return None
    m, r = bytearray(sim.memory), list(sim.registers)
    fl, info = box_event(patch, m, r, ns, alt, pics, speed)
    m2 = bytearray(m)                           # the original's own end state
    so = machine(_rw(), m, r, 'c', copy=True)
    _run(so, lambda q: q[24] == COPY + 3)
    m2[:] = so.memory
    return fl, info, m2


def picture_cases(patch, state, every=1):
    """Every figure picture both ways round as the driven person's node, over the state's room, at places all over it and across the
    screen's edges, drawn by the game itself beside the converted game."""
    c = collections.Counter()
    _k, R, mem, ns0, _pc = state
    alt, pics = alt_of(patch), Pictures()
    a = mem[DRIVEN] | mem[DRIVEN + 1] << 8
    n = 0
    for p in sorted(KIND_OF):
        for way in (0, 128):
            n += 1
            if n % every:
                continue
            mem2, ns = bytearray(mem), ns0.copy()
            # pictures that share their bytes (0x30 / 0x31 ...) each keep their own mark of the way they lie: all plain again
            mem2[P_WIDTH:P_WIDTH + 128], mem2[PICTURES:PICTURES + PICTURES_N] = patch.gfx
            w, h, _a, _m = picture(mem, p)
            r = draw_box(patch, mem2, R, ns, alt, pics, (mem2[BOX], mem2[BOX + 2], mem2[BOX + 1], mem2[BOX + 3]))
            if r:                               # the box the state was about to draw: the old place of what has moved
                mem2 = r[2]
            x0, y0, w0, h0 = signed(mem2[a + 5], 0xA0), signed(mem2[a + 7], 224), mem2[a + 6], mem2[a + 8]
            mem2[a + 5] = NOTVIEW
            r = draw_box(patch, mem2, R, ns, alt, pics, (max(0, x0), w0 + min(0, x0), max(0, y0), h0 + min(0, y0)))
            if r:
                for k in r[0]:
                    c['taken out of the room: %s!' % _name(k)] += 1
                mem2 = r[2]
            # the boxes above drew the person's own picture and may have turned it round: all plain again
            mem2 = bytearray(mem2)
            mem2[P_WIDTH:P_WIDTH + 128], mem2[PICTURES:PICTURES + PICTURES_N] = patch.gfx
            span = lambda k: set(range(picture(mem2, k)[2], picture(mem2, k)[2] + picture(mem2, k)[0] * picture(mem2, k)[1]))
            if any(q != a and mem2[q + 4] & 127 != p and span(mem2[q + 4] & 127) & span(p) for q, _l in nodes(mem2)):
                c['pictures left out: another one in the room has the same bytes and turns them round'] += 1
                continue
            for i, (x, y) in enumerate(((24 + 5 * n % 60, 40 + 7 * n % 70), (-5, 60), (120, 90), (60, 185), (50, 0))):
                mem2[a + 4], mem2[a + 5], mem2[a + 6], mem2[a + 7], mem2[a + 8] = p | way, x & 255, 2 * w, y & 255, h
                ns1 = ns.copy()
                r = draw_box(patch, mem2, R, ns1, alt, pics, (max(0, x), 2 * w + min(0, x), max(0, y), h), 0 if i else n % 4)
                c['picture cases'] += 1
                if r is None:
                    c['picture cases with nothing to draw'] += 1
                    continue
                c['picture case pixels'] += r[1]['pixels']
                for k in r[0]:
                    c['picture %02X: %s!' % (p | way, _name(k))] += 1
    return c


def interrupt_cases(patch, states):
    """The frame interrupt inside the hook, at places spread over its whole length: the game's handler runs once, R and all
    memory come out as when it comes inside the original's copier."""
    c = collections.Counter()
    alt, pics = alt_of(patch), Pictures()
    from .simpool import machine
    for _k, R, mem, ns0, _pc in states:
        sim = machine(_rw(), bytearray(mem), list(R), 'x', copy=True)
        sim.set_tracer(_Ports())
        n0 = 0
        while sim.registers[24] != COPY:
            sim.opcodes[sim.memory[sim.registers[24]]]()
            n0 += 1
        for k in (3, 9, 14, 20, 40, 200, 700, 1500, 2600, 3600, 4400, 5200, 6000, 7000, 8000, 9500):
            for line in (100, 247):             # not-address: video lines
                ns = ns0.copy()
                fl, info = box_event(patch, bytearray(mem), list(R), ns, alt, pics, 0, (n0 + 30, n0 + k), line)
                if fl in (['late'], ['no place for the interrupt']):
                    c['interrupt cases past the hook'] += 1
                    continue
                c['interrupt cases'] += 1
                c['... as the hook hands back: R alone differs'] += info['R alone, an interrupt as the hook hands back']
                for f in fl:
                    c['interrupt inside the hook: %s!' % _name(f)] += 1
                if not -T_MOST - 300 <= info['t'] <= 9000 and info['t']:
                    c['interrupt inside the hook: the time is not the original\'s!'] += 1
    return c


def dark_cases(patch, state):
    """The colours of a dark room, then a lamp: figures off, then the same ones on; a text page and a new room with figures on show."""
    c = collections.Counter()
    alt, pics = alt_of(patch), Pictures()
    _k, R, mem, ns0, _pc = state
    ns = ns0.copy()
    m = bytearray(mem)
    follow(ns, m)
    was = table_of(ns)
    for a, on in ((0x46, True), (0x00, False), (0x1B, False), (0x42, True), (0x09, False), (0x44, True)):      # not-address: attributes
        r = list(R)
        r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[24] = a, 1, 0xDF, 0x58, 1, 0x58, 0, COLOUR      # not-address: as 0x815E sets them
        fl = small_event(patch, m, r, ns, alt, COLOUR, pics, c['colour cases'] % 4)
        c['colour cases'] += 1
        m[hwaddr.ATTR:hwaddr.ATTR + 0x1E0] = bytes([a]) * 0x1E0         # not-address: 15 rows
        for k in fl:
            c['colour %02X: %s!' % (a, _name(k))] += 1
        # the switch itself may still wait for the colours to pass the beam or for the picture's end (V_FRONT): light_event() watches it
        if bool(ns.state[V_ON]) != on or bool(ns.nr[0x15] & 1) != on and not ns.state[V_FRONT] or table_of(ns) != was:
            c['colour %02X: figures wrong!' % a] += 1
    others = [a for a, _l in nodes(mem) if KIND_OF.get(mem[a + 4] & 127) in (1, 2)]
    for a in others + [S('local.second.person')]:        # the player goes over to another person (keys 1, 2, 3 in part 2), nothing else happens
        q, m = ns.copy(), bytearray(mem)
        m[DRIVEN:DRIVEN + 2] = a.to_bytes(2, 'little')
        c['driven cases'] += 1
        for k in box_event(patch, m, list(R), q, alt, pics)[0]:
            c['another person driven: %s!' % _name(k)] += 1
    for pc in (PAGE, BLACK):
        for speed in hooklib.CLOCKS:
            q, r = ns.copy(), list(R)
            r[24], r[0] = pc, 0
            m = bytearray(mem)
            if pc == PAGE:                      # not-address: the registers the page clear sets before it
                r[2:8] = [0x1A, 0xFF, 0x40, 0x01, 0x40, 0x00]
                m[hwaddr.SCREEN] = 0
            c['hide cases'] += 1
            for k in small_event(patch, m, r, q, alt, pc, pics, speed):
                c['%s: %s!' % (NAMES[pc], _name(k))] += 1
    # a room going dark and a page (somebody is killed) out of this room, the beam all over the picture
    for pc in (PAGE, BLACK):
        for line in sorted({*range(0, 311, 45), *((5, 10, 16, 241, 242, 243, 246, 247, 248, 303, 304, 305, 308, 310) if pc == BLACK else ())}):     # not-address: video lines
            m, r = bytearray(mem), list(R)
            r[24], r[0], r[26] = pc, 0, int(pc == BLACK)
            r[12] -= 2
            m[r[12]:r[12] + 2] = TURN_WAIT.to_bytes(2, 'little')
            if pc == PAGE:                      # not-address: the registers the page clear sets before it
                r[2:8] = [0x1A, 0xFF, 0x40, 0x01, 0x40, 0x00]
                m[hwaddr.SCREEN] = 0
            c['light cases'] += 1
            dark, _late, _any, why = light_event(patch, m, r, ns.copy(), alt, pics, line)
            if dark_fault(dark, why, False):
                c['%s: figures over cells the original shows dark (%s)!' % (NAMES[pc], ', '.join(sorted(why)))] += 1
            c['... a black in the known limit'] += why == set()
    # the limit is no wider than it says: planted cell-lines, once as the limit has them, then past each of its ends
    for line, plant, real, fails in ((308, {1: BLACK_CELLS}, False, False), (100, {1: BLACK_CELLS}, False, True), (308, {1: BLACK_CELLS - 2, 2: 2}, False, True),
                                     (308, {1: BLACK_CELLS + 1}, False, True), (308, {1: BLACK_CELLS}, True, True)):      # not-address: video lines
        m, r = bytearray(mem), list(R)
        r[24], r[0], r[26] = BLACK, 0, 1
        r[12] -= 2
        m[r[12]:r[12] + 2] = TURN_WAIT.to_bytes(2, 'little')
        dark, _late, _any, why = light_event(patch, m, r, ns.copy(), alt, pics, line, plant)
        c['planted over the dark'] += 1
        if dark != sum(plant.values()) or dark_fault(dark, why, real) != fails:
            c['planted over the dark at %d, %s, real %s: %d cell-lines judged %s!' % (line, plant, real, dark, sorted(why or ()))] += 1
    for p in KINDS[THINGS][2]:
        for way in (0, 128):
            q, r = ns.copy(), list(R)
            r[24], r[0], r[2], r[3] = ICONS[0], p | way, 0, 0
            r[12] -= 0
            mm = bytearray(mem)
            mm[BOX + 2:BOX + 4] = bytes([12, 24])
            mm[BUFFER:BUFFER + BUFFER_N] = bytes(BUFFER_N)
            c['panel cases'] += 1
            for k in small_event(patch, mm, r, q, alt, ICONS[0], pics, c['panel cases'] % 4):
                c['panel %02X: %s!' % (p | way, _name(k))] += 1
    return c


def setup_case(patch):
    """The start-up code run once: the palette, all sprites hidden and off. -> failures."""
    from .simpool import machine
    code, org = patch.stub_extra, patch.syms['setup']
    m = bytearray(65536)
    m[org:org + len(code)] = code
    pal, last, f = [], {}, []
    sim = machine(_rw(), m, None, 'x', copy=True)
    nm = hooklib.NextModel(sim)
    base = nm.nextreg

    def nextreg(reg, v):
        if reg == 0x41:
            pal.append(v)
        last[reg] = v
        base(reg, v)
    from . import z80n
    z80n.install(sim, nextreg)
    nm.attrs = [[0, 0, 0, 0xC0, 0] for _ in range(128)]
    r = sim.registers
    r[12], r[24] = 0xBFF0, org                              # not-address: a stack for the case
    if not _run(sim, lambda q: q[24] == 0, 2000000):        # not-address: instruction budget
        return ['the start-up code does not return']
    if bytes(pal) != patch.pal:
        f.append('the sprite palette is not the build\'s')
    if last.get(0x15) != 0 or last.get(0x4B) != 0 or any(a[3] & 0x80 for a in nm.attrs):
        f.append('sprite switch or hidden sprites wrong')
    return f


def _boxes(states):
    """The collected boxes, the busiest first."""
    return sorted((s for s in states if s[0] == 'box' and s[3].state[V_ON] and s[3].state[V_SHOWN]), key=lambda s: -s[3].state[V_SHOWN])


def unit_tests(patch, states, neg=None, every=1):
    """The collected events again at the four speeds, the interrupt inside the hook, dark rooms, every figure picture both ways."""
    c = collections.Counter()
    alt, pics = alt_of(patch), Pictures()
    for kind, R, mem, ns0, pc in states:
        for speed in hooklib.CLOCKS:
            c['cases'] += 1
            ns = ns0.copy()
            fl = (box_event(patch, bytearray(mem), list(R), ns, alt, pics, speed)[0] if pc == NODES
                  else small_event(patch, bytearray(mem), list(R), ns, alt, pc, pics, speed))
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, _name(k))] += 1
    for kind, R, mem, ns0, pc in states:        # a new room lit, the beam all over the picture
        if _lights((kind, R, mem, ns0, pc)):
            for line in range(0, 311, 31):      # not-address: video lines
                c['room lighting cases'] += 1
                if light_event(patch, bytearray(mem), list(R), ns0.copy(), alt, pics, line)[0]:
                    c['a room lit: figures over cells the original shows dark!'] += 1
    b = _boxes(states)
    if b:
        c.update(interrupt_cases(patch, b[:1] if every > 1 else b[:1] + b[len(b) // 2:len(b) // 2 + 1]))
        c.update(dark_cases(patch, b[0]))
        c.update(picture_cases(patch, b[-1], every))
    for k in setup_case(patch):
        c[k + '!'] += 1
    return c


def _lights(s):
    """Is this collected event the lighting of a new room?"""
    return s[4] == COLOUR and s[3].state[V_BLD] == 1 and s[1][0] & 7 != s[1][0] >> 3 & 7


def negative_states(states):
    """A few of the collected events: the four busiest boxes, a room being lit, the first of every other kind."""
    out, seen = [], set()
    for s in _boxes(states)[:4] + [q for q in states if _lights(q)][:2] + states:
        if s[0] != 'box' and s[0] in seen and not (_lights(s) and s not in out and sum(1 for q in out if _lights(q)) < 2):
            continue
        if s[0] == 'box' and len([q for q in out if q[0] == 'box']) >= 4:
            continue
        seen.add(s[0])
        out.append(s)
    return out


def _other_colour(data):
    for k in KIND_OF:
        data[CLASS + k] ^= 0x10                             # not-address: the next kind's palette row
    return data


def _not_mirrored(data):
    for k in range(FIG1 - FIG0 + 1):
        e = FT + 32 * k
        data[e + 16:e + 32] = data[e:e + 16]
    return data


def _diagonal(rows, k=None, outline=True):
    d = figure(rows, k, outline)
    for x, y in [q for q, v in d.items() if v in (1, 4)]:
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            d.setdefault((x + dx, y + dy), 2)
    return d


def _holes_filled(rows, k=None, outline=True):
    d = figure(rows, k, outline)
    for y in {b for _a, b in d}:
        row = [a for a, b in d if b == y]
        for x in range(min(row), max(row)):
            d.setdefault((x, y), 2)
    return d


NEGATIVES = ('figure in another kind\'s colour', 'mirrored picture not mirrored', 'scenery in front does not cut the figure', 'figures left in the game\'s pictures',
             'the copier\'s time not given back', 'speed left at 28 MHz', 'R not handed back', 'figures left on when the room turns black',
             'figures left on over a text page', 'figures shown in a dark room', 'the thing in a hand missing on the panel',
             'new picture sent into one on show', 'diagonal outline pixel', 'gap in a figure filled',
             'figures switched before their cells have the light')


def negative_patches(patch):
    rom_ = bytes.fromhex(patch.prof['hooks']['rom'])
    s = patch.syms

    def rom(at, old, new, code=rom_):
        k = code.index(old, at - ROM_ORG)
        return code[:k] + new + code[k + len(old):]
    make = {NEGATIVES[0]: lambda: Patch(break_page=_other_colour), NEGATIVES[1]: lambda: Patch(break_page=_not_mirrored),
            NEGATIVES[2]: lambda: Patch(rom_code=rom(s['make'], b'\xCD' + s['cover'].to_bytes(2, 'little'), b'\x00\x00\x00')), NEGATIVES[3]: lambda: Patch(keep_pictures=True),
            NEGATIVES[4]: lambda: Patch(rom_code=rom(s['pad'], rom_[s['pad'] - ROM_ORG:][:1], b'\xC9')),
            NEGATIVES[5]: lambda: Patch(rom_code=rom(s['e_box'], b'\x32\x11\x00\xED\x92\x07', b'\x32\x11\x00\x00\x00\x00')),
            NEGATIVES[6]: lambda: Patch(rom_code=rom(s['e_box'], b'\xED\x4F', b'\x00\x00')),
            NEGATIVES[7]: lambda: Patch(leave=('e_black',)), NEGATIVES[8]: lambda: Patch(leave=('e_wipe',)),
            NEGATIVES[9]: lambda: Patch(rom_code=rom(s['e_colour'], b'\xAD\xE6\x07\x28', b'\xAD\xF6\x07\x28')),
            NEGATIVES[10]: lambda: Patch(leave=('e_icon',)),
            NEGATIVES[11]: lambda: Patch(rom_code=rom(s['make'], b'\x32\x23\x00', b'\x3A\x23\x00', rom(s['update'], b'\x3E\x03\x12', b'\x3E\x00\x12'))),
            NEGATIVES[12]: lambda: Patch(shape=_diagonal), NEGATIVES[13]: lambda: Patch(shape=_holes_filled),
            NEGATIVES[14]: lambda: Patch(rom_code=rom(s['passed'], b'\xBD\x30', b'\xBF\x38'))}
    return [(n, make[n]()) for n in NEGATIVES]


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and the tail, with and without NEXLOAD: at the snapshot's PC every register and every RAM byte
    0x4000-0xFFFF is the snapshot's own (patched sites, the empty pictures and the start-up tail's place aside, which the game never
    reads)."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + TAIL_SIZE
                 and not s.sp - 8 <= a < s.sp]                                  # not-address: below the stack
        if diffs:
            bad.append((nexload, 'RAM differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        if p.hooks:
            if any(st['pages'].get(2 * b + k, b'') != d[k * PAGE_N:(k + 1) * PAGE_N] for b, d in p.extra_banks.items() if b >= DATA_PAGE // 2 for k in (0, 1)):
                bad.append((nexload, 'a data bank is not in place'))
            if bytes(st['pages'][STATE][:len(p.hook_page_data)]) != p.hook_page_data:
                bad.append((nexload, 'the state page is not in place'))
    return bad


TAIL_SIZE = 0x100                       # not-address: the start-up tail's place: zeros nothing reads or writes


def rom_paths(a, out, name, runtime, say):
    """The generic check of every ROM byte the game uses in the recordings, and of the start-up tail (nextboot.rom_paths). -> passed"""
    import glob
    from . import nextboot
    nexes = sorted(glob.glob(os.path.join(glob.escape(out), glob.escape(name) + '*.nex')))
    res = nextboot.rom_paths(nexes, list(a.rzx), stop=getattr(a, 'quick', None), z80=runtime)
    status, why, cov = runchecks.rom_paths(res, list(a.rzx), nexes)
    runchecks.add(runchecks.RUN, 'rom_paths', status, why, coverage=cov)
    say('ROM paths : ROM model %s: %s' % (nextboot.rom_model(), status))
    for n in nexes:
        for x in res[n][1]:
            say('            ' + x)
    return status == 'pass'


VIS_METHOD = ('at every box of the replay: the colour cells of the converted game\'s screen against the original\'s, all 768 (any difference would '
              'be a figure\'s colour on the screen)')
VIS_ZERO = 'the game writes a room\'s colours once and none for a figure: every figure has the room\'s one ink'


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (people, beasts and things -> 4-bit sprites in one fixed colour a kind, cut by the scenery the game draws in front of them; '
        'rooms, panel and texts on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    toggles, options = {}, []
    for mod, suffix, kw in ((figoutline, 'nooutline', {'outline': False}),):
        f = os.path.join(out, '%s_%s.nex' % (name, suffix))
        p = Patch(**kw)
        zt.convert(z80, f, TAIL, True, quiet=True, patch=p)
        bad3 = boot_check(f, z80, p)
        same = os.path.getsize(f) == os.path.getsize(spr)
        ok = ok and not bad3 and same
        say('Toggle    : "%s"  %s  %s  boot %s' % (mod.MENU, os.path.basename(f), md5(f), 'OK' if not bad3 and same else 'MISMATCH %s' % str(bad3[:3])[:200]))
        toggles.update(mod.toggle(os.path.basename(f)))
        options.append((mod.MENU, p))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles=toggles, other=[]), f, indent=1)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['box'] > 0
        say('Verify    : %s  %d frames; boxes %d, room colours %d, rooms built %d, pages %d, things on the panel %d, interrupts %d; %d sprite pixels compared '
            'with the original\'s picture; patterns sent %d; most sprites %d, patterns %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['box'], cc['colour'], cc['black'], cc['page'], cc['icon'], cc['interrupt'], cc['sprite pixels compared'],
                cc['patterns sent'], cc['most sprites'], cc['most patterns in use'], 'IDENTICAL' if not fails and cc['box'] else 'FAILED %s' % (fails or 'no box reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        say('            figures and light: %d room colours and wipes watched line by line of the beam, %d figure cells over the dark, %d with figures one picture '
            'late; the known limit of a black used %d times (must be 0 here)' % (cc['room colours and wipes with figures, watched line by line'], cc['... figure cells over the dark'], cc['... with figures one picture late'], cc['... the known limit of a black used']))
        say('            box time over the original: mean %d T of %d, least %d, most %d; boxes that cut a figure on the move %d' % (
                cc['box T over the original: mean'], cc['box T of the original: mean'], cc['box T over the original: least'], cc['box T over the original: most'],
                cc['figures a box cuts']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells holding a figure colour'], 0)
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected events x 4 speeds), %d interrupts inside the hook (%d as it hands back: R alone differs, a known limit), %d colour cases, %d hide cases, %d panel cases, %d lightings and wipes '
            'under the beam (%d in the known limit of a black, %d planted ones judged), %d picture cases (every figure picture, both ways) -> %s' % (u['cases'], u['interrupt cases'], u['... as the hook hands back: R alone differs'], u['colour cases'], u['hide cases'], u['panel cases'], u['light cases'] + u['room lighting cases'], u['... a black in the known limit'], u['planted over the dark'],
                                                              u['picture cases'], 'PASS' if not uf else 'FAIL %s' % str(uf)[:600]))
        for menu, p in options:
            co, _ = verify(_applied(p, z80), r, stop=min(quick or 2500, 2500))
            cf = {k: v for k, v in co.items() if k.endswith('!') and 'the picture differs' not in k}       # it has no black edge: the picture is another one
            ok = ok and not cf and co['box'] > 0
            say('Option    : %s: %d frames, %d boxes, %d sprite pixels -> %s' % (
                menu, co['frames'], co['box'], co['sprite pixels compared'], 'OK' if not cf else 'FAILED %s' % cf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 2000, 2000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            k += sum(v for kk, v in unit_tests(p, negative_states(states), every=7).items() if kk.endswith('!'))
            if n == NEGATIVES[4]:
                k += abs(nc['box T over the original: mean']) > T_MOST
            got = bool(k) if nc['box'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = rom_paths(a, out, name, z80, say) and ok
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
