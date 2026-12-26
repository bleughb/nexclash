"""H.A.T.E. (Gremlin, 1989, 48K) - engine 'h_a_t_e_1989_gremlin_graphics': every vehicle, enemy, cell, shot and explosion is a
hardware sprite in its own fixed colour. Facts and decisions: games/h_a_t_e_1989_gremlin_graphics.md; hooks:
asm/h_a_t_e_1989_gremlin_graphics_hooks.asm; places: docs/sites/h_a_t_e_1989_gremlin_graphics.json ("register": true; no game
address stands in this module).

The game makes its picture in a sheared ring, black lines on the one colour of the level, and copies it to the screen. The
build notes every figure where the game would put it into its list, so the ring holds ground and shadows only; at the copy the
figures' patterns are sent, sprites and ring change in one border, and the rest of the original's time is waited out.

Painting: a pattern dot is 1 the body, 2 a line of the drawing, 3 the outline, 4-15 a painted dot; every kind of figure has a
palette row of its own, and every picture's sprites leave room for one dot of outline on all sides. Colours and outline are data
(recolour()): no hook knows them.

verify() replays the recording on the original. For every pass the build runs from the same state on a model of the Next:
registers and memory must be the original's, its screen the ground and shadows, its sprites the figures, worked out from the
original's own list and pictures; and both together must be the original's picture, dot for dot.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

GAME = 'h_a_t_e_1989_gremlin_graphics'
T = sitetable.load(GAME)
S = T.site
LISTS, PASSEND = S('local.pass.lists'), S('local.pass.end')
NOTE, PLOT, DRAW, COPY, COPIED = (S(n) for n in ('local.figure.note', 'plotter.entry', 'local.figure.draw', 'copier.entry', 'copier.exit'))
LETTER, LETBODY, LETAT = S('local.letter.draw'), S('local.letter.body'), S('local.letter.place')
RINGCOL, RINGHALF, RING = S('local.ring.column'), S('local.ring.half'), S('buffer.base')
FIGLIST, FIGEND, OTHERS = S('local.list.figures'), S('local.list.figures.end'), S('local.records.other')
PICS, PICEND = S('local.pictures'), S('local.pictures.end')
TAIL, MAX_TAIL = S('start.tail'), 128           # not-address: the tail's length
PG, DIRPG, WINPG, PATPG, GFXPG = 24, 25, 26, 27, 28       # not-address: Next pages
ORG = 0x2000                                    # not-address: slot 1, where page PG stands
SLOT3 = 0x6000                                  # not-address: where a borrowed page is mapped
OPS, PTAB, KROW, PIECES, PEND = 0x3000, 0x3500, 0x3580, 0x3600, 0x4000        # not-address: tables in page PG
PALETTE = 0x1000                                # not-address: place of the sprite palette in page DIRPG
PAGE = hwaddr.BANK_SIZE // 2
BODY, LINE, OUTLINE, FREE = 1, 2, 3, 4          # not-address: pattern dots; FREE and up are for painting
# (kind, body colour RRRGGGBB, name of the colour); the order is the palette rows'
# the original gives no figure a colour of its own (black lines, the level's ink): dark white; his shots bright white
KINDS = tuple((k, 0xFF, 'bright white') if k == 'own_shot' else (k, 0xB6, 'dark white')                  # not-address: colours
              for k in ('plane', 'tank', 'own_shot', 'bomb', 'enemy_shot', 'cell', 'jet', 'small_jet', 'mine', 'dome', 'cube',
                        'saucer', 'mushroom', 'explosion'))
ROWOF = {k[0]: i for i, k in enumerate(KINDS)}
BLACK = 0x00
# the game's pictures: (kind, address of the first from local.pictures, rows, columns of each of the poses that follow)
POSES = (('plane', 0x0000, 21, (4, 4, 4, 3)), ('tank', 0x0276, 21, (4, 4, 4, 3)), ('jet', 0x04EC, 21, (4, 4, 4, 3)),
         ('dome', 0x0762, 21, (4, 4, 4, 3)), ('cube', 0x0D20, 17, (3, 3, 3, 2)), ('mine', 0x0E96, 17, (3, 3, 3, 2)),
         ('saucer', 0x100C, 17, (3, 3, 3, 2)), ('mushroom', 0x1182, 17, (3, 3, 3, 2)), ('small_jet', 0x12F8, 17, (3, 3, 3, 2)),
         ('cell', 0x146E, 13, (2, 2, 2, 1)), ('own_shot', 0x1524, 13, (2, 2, 2, 1)), ('enemy_shot', 0x1524, 13, (2, 2, 2, 1)),
         ('bomb', 0x15DA, 13, (2, 2, 2, 1)), ('explosion', 0x1690, 21, (4,) * 6))          # not-address: places in the pictures
ROWS_OF = lambda t: 21 if t < 4 else 17 if t < 11 else 13                          # not-address: a record's type -> rows
COLS, LINES = 32, 128
RINGSIZE = COLS << 9                            # not-address: a page of 256 for each of two places a column
CMP = tuple(hooklib.CMP)                        # every register behind a pass; not R (the game never reads it: survey exec.game_reads_r)
DEAD = 48                                       # not-address: stack bytes below SP that calls leave behind
SITES = {NOTE: ('local.figure.note', 'h_fig'), DRAW: ('local.figure.draw', 'h_draw'), COPY: ('copier.entry', 'h_copy'), LETTER: ('local.letter.draw', 'h_let')}
COLOURS = 'docs/profiles/%s_colours.json' % GAME
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'Keys: "colour:KIND" = [body, line, outline], RRRGGGBB, null = as it is; an outline of false: none, a 4th value "full": all '
                    'round the figure. "KIND:ADDR" (the mask byte of a pair of the pictures, hex) = [mask byte, ink byte, 8 colours of '
                    'its dots, null = as it is]. 12 painted colours a kind; kinds: %s' % ', '.join(k[0] for k in KINDS),
            'roles': dict(banks=(GFXPG // 2, GFXPG // 2 + 1), body=BODY, inside=LINE, outline=OUTLINE)}     # the drawing's lines: "inside"
scenery_map = scenerypaint.ula_map


def load_profile():
    return enginekit.load_profile(GAME)


def is_h_a_t_e_1989_gremlin_graphics(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


# ---- the window ---------------------------------------------------------------------------------------------------------
def scraddr(x, y):
    """The screen address of byte column x, line y."""
    return hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x      # not-address: masks


def runs(peek):
    """The game's own copy table -> for each ring column [(first line, lines, screen address of the first)], what is not
    shown left out. A pair of columns: 4, 15 x 8, 4 lines, then 16 x 8."""
    at, out = S('local.copy.table'), []
    for c in range(COLS):
        e, col = 0, []
        for n in ([8] * 16 if c & 1 else [4] + [8] * 15 + [4]):
            a = peek(at) | peek(at + 1) << 8
            at += 2
            if a >= hwaddr.SCREEN:
                col.append((e, n, a))
            e += n
        out.append(col)
    return out


def window(peek):
    """{(column, line of the ring): (byte column, line of the screen)} of the shown places."""
    out = {}
    for c, col in enumerate(runs(peek)):
        for e, n, a in col:
            o = a - hwaddr.SCREEN
            y = (o >> 5 & 0xC0) | (o >> 8 & 7) | (o >> 2 & 0x38)                   # not-address: a screen address's parts
            for k in range(n):
                out[c, e + k] = o & 31, y - k
    return out


def op_table(peek):
    """The copy's runs as the hook reads them."""
    out = bytearray()
    for c, col in enumerate(runs(peek)):
        i = 0
        while i < len(col):                                     # a stretch of the column without a gap
            j = i
            while j + 1 < len(col) and col[j + 1][0] == col[j][0] + col[j][1]:
                j += 1
            out += bytes([2 * c + 1, col[i][0]])
            while i <= j:
                k = i
                while k < j and col[k + 1][1] == col[i][1]:
                    k += 1
                out.append(k - i + 1 | (0x80 if col[i][1] == 4 else 0))
                for r in col[i:k + 1]:
                    out += r[2].to_bytes(2, 'little')
                i = k + 1
            out.append(0)
    return bytes(out) + b'\0'


def cover(peek):
    """Page WINPG: 64 x 64 places of 8 dots by 4 lines from (-32, -32) on: may a sprite be seen there (beside the display it
    does no harm), and for a sprite that starts there: 0 whole, 1 to be cut, 2 nothing of it to be seen."""
    shown = {(x, y >> 2) for x, y in window(peek).values()}
    mask = [[1 if (x - 4, y - 8) in shown else 2 if not (4 <= x < 36 and 8 <= y < 56) else 0 for x in range(64)] for y in range(64)]
    out = bytearray(PAGE)
    for y in range(64):
        for x in range(64):
            out[64 * y + x] = 255 if mask[y][x] else 0
            v = [mask[b][a] for b in range(y, min(y + 5, 64)) for a in range(x, min(x + 3, 64))]
            out[PAGE // 2 + 64 * y + x] = 2 if 1 not in v else 1 if 0 in v else 0
    return bytes(out)


# ---- the pictures -------------------------------------------------------------------------------------------------------
def pictures():
    """[(kind, address, rows, columns)], the number a place in the list."""
    out = []
    for kind, at, h, cols in POSES:
        a = PICS + at
        for w in cols:
            out.append((kind, a, h, w))
            a += 2 * h * w
    return out


def dots(peek, a, h, w):
    """{(x, y): (BODY or LINE, address of the mask byte, bit)} of a picture: set ink is the level's colour, no mask is black."""
    out = {}
    for c in range(w):
        for e in range(h):
            q = a + 2 * (c * h + e)
            mask, ink = peek(q), peek(q + 1)
            for b in range(8):
                v = BODY if ink & 0x80 >> b else 0 if mask & 0x80 >> b else LINE
                if v:
                    out[8 * c + b, h - 1 - e] = v, q, b
    return out


NEAR = ((0, -1), (0, 1), (-1, 0), (1, 0))


def nearest(v, have):
    f = lambda c: (c >> 5, c >> 2 & 7, (c & 3) * 7 / 3)         # not-address: RRRGGGBB
    return min(have, key=lambda q: sum((a - b) ** 2 for a, b in zip(f(v), f(have[q]))))


class Art:
    """The patterns, each picture's pieces and the palette, from the game's pictures and a paint file."""

    def __init__(self, peek, cmap=None):
        cmap = cmap or {}
        self.pal = [[0, k[1], BLACK, BLACK] + [0] * 12 for k in KINDS] + [[0] * 16] * (16 - len(KINDS))
        self.ring = {}
        for k in ROWOF:
            e = list(cmap.get('colour:' + k) or []) + [None] * 4
            row = self.pal[ROWOF[k]]
            for i in (0, 1, 2):
                if e[i] is not None and e[i] is not False:
                    row[i + 1] = int(e[i]) & 255
            self.ring[k] = '' if e[2] is False else 'full' if e[3] == 'full' else 'open'
        extra = collections.defaultdict(dict)                   # painted colours of each kind -> dot
        self.used = 0
        pages, self.pieces, self.dots = [bytearray()], [], []
        for kind, a, h, w in pictures():
            pic, z, have = dots(peek, a, h, w), {}, extra[kind]
            for p, (v, q, b) in pic.items():
                e = cmap.get('%s:%04X' % (kind, q))
                if e and e[0] == peek(q) and e[1] == peek(q + 1) and e[2][b] is not None:
                    c = int(e[2][b]) & 255
                    if c not in have and len(have) < 16 - FREE:
                        have[c] = FREE + len(have)
                        self.pal[ROWOF[kind]][have[c]] = c
                    v = have[c] if c in have else nearest(c, {n: x for x, n in have.items()})
                    self.used += 1
                z[p] = v
            room = set(pic)
            for x, y in pic:
                for dx, dy in NEAR:
                    p = x + dx, y + dy
                    room.add(p)
                    if p not in pic and (self.ring[kind] == 'full' or self.ring[kind] and pic[x, y][0] == BODY):
                        z[p] = OUTLINE
            self.dots.append(z)
            x0, y0 = min(p[0] for p in room), min(p[1] for p in room)
            cells = {}
            for x, y in room:                                   # room for the outline whether it is there or not
                t = cells.setdefault(((y - y0) >> 4, (x - x0) >> 4), bytearray(128))
                i, j = (x - x0) & 15, (y - y0) & 15
                t[8 * j + i // 2] |= z.get((x, y), 0) << (0 if i & 1 else 4)
            got = []
            for (j, i), t in sorted(cells.items()):
                if len(pages[-1]) == PAGE:
                    pages.append(bytearray())
                got.append((x0 + 16 * i + 1, y0 + 16 * j + 1, GFXPG + len(pages) - 1, SLOT3 + len(pages[-1])))
                pages[-1] += t
            self.pieces.append(got)
        self.pages = [bytes(p).ljust(PAGE, b'\0') for p in pages]

    def palette(self):
        return bytes(v for row in self.pal for v in row)


def directory():
    """Page DIRPG, first part: (place in the pictures) / 2 -> columns cut off at the left (bits 7, 6) and picture; 0xFF: none."""
    out = bytearray(b'\xff' * ((PICEND - PICS) // 2))
    for n, (kind, a, h, w) in enumerate(pictures()):
        if kind != 'enemy_shot':                                # the same pictures as his shots: the hook goes on to theirs
            for c in range(w):
                out[(a + 2 * h * c - PICS) // 2] = c << 6 | n
    return bytes(out)


def load_colours():
    from . import recolour as rc
    p = rc.build_colours_path(os.path.join(rc.HERE, COLOURS))
    if not p or not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d)


def colour_identity(peek):
    b = bytes(peek(a) for a in range(PICS, PICEND))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'hate-pairs-1: colour:KIND, KIND:ADDR',
            'inputs': hashlib.md5(b).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the patterns and the palette change: no code, no
    place, no number of sprites."""
    from .recolour import banks, nex_peek, splice
    have = banks(nex)
    if not {5, 2, 0, PG // 2, WINPG // 2, GFXPG // 2} <= set(have):
        raise ValueError('not a H.A.T.E. sprite build')
    peek = nex_peek(nex)
    for a, _old, new in Patch(cmap={}).sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
    base, art = Art(peek), Art(peek, cmap)
    if base.pieces != art.pieces:
        raise ValueError('a painted figure needs other sprites')                  # cannot be: the room is always there
    hook = bytearray(have[PG // 2])
    at = PAGE * (DIRPG & 1) + PALETTE
    hook[at:at + 256] = art.palette()
    out, changed = splice(nex, {PG // 2: bytes(hook), **artbanks(art)})
    return out, {'banks changed': changed, 'dots painted': art.used}


ORIGINAL_MENU = 'Original look'
ORIGINAL_WHAT = "the figures drawn by the game itself, in the ground's colour; off by default"
OUTLINE_MENU = 'Figure outlines'                # the NXC option (off: the drawings bring their own black edge)
OUTLINE_WHAT = 'a 1-pixel dark white line all round each figure, outside its black one; off by default'
OUTLINES = {'colour:' + k[0]: [None, None, 0xB6, 'full'] for k in KINDS}          # not-address: dark white, no landscape has it


def original_look(nex):
    """The sprite build with the game's own bytes at the four hooks: the figures as the original draws them."""
    from .recolour import banks, splice
    have, new = banks(nex), {}
    for a, old, _new in Patch(cmap={}).sites:
        b = {1: 5, 2: 2, 3: 0}[a >> 14]
        d = new.setdefault(b, bytearray(have[b]))
        d[a & hwaddr.BANK_SIZE - 1:(a & hwaddr.BANK_SIZE - 1) + len(old)] = bytes(old)
    return splice(nex, {b: bytes(d) for b, d in new.items()})[0]


def artbanks(art):
    n, a = hwaddr.BANK_SIZE, b''.join(art.pages)
    a += bytes(-len(a) % n)
    return {GFXPG // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


def paint_figures(nex):
    """Every picture's patterns for a paint file's "figures" part, read from the .nex's own tables: {'kind:picture': (columns,
    [pattern numbers by rows, None = no sprite there])}."""
    from .recolour import banks
    page, out = banks(nex)[PG // 2][:PAGE], {}
    word = lambda a: page[a - ORG] | page[a - ORG + 1] << 8
    for n in range(len(pictures())):
        at = word(PTAB + 2 * n) - ORG
        got = {}
        for k in range(page[at]):
            x, y, pg, lo, hi = page[at + 1 + 5 * k:at + 6 + 5 * k]
            got[x, y] = (pg - GFXPG) * (PAGE // 128) + ((lo | hi << 8) - SLOT3) // 128
        x0, y0 = min(x for x, _y in got), min(y for _x, y in got)
        cols, rows = (max(x for x, _y in got) - x0) // 16 + 1, (max(y for _x, y in got) - y0) // 16 + 1
        out['%s:%d' % (KINDS[page[KROW - ORG + n]][0], n)] = cols, [got.get((x0 + 16 * c, y0 + 16 * r))
                                                                    for r in range(rows) for c in range(cols)]
    return out


# ---- the patch ----------------------------------------------------------------------------------------------------------
class Patch:
    name = 'H.A.T.E. figures -> hardware sprites, ground and sprites changed in one border (hooks in a slot-1 RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True              # the game reads data there
    hook_page_data = b''
    tail_addr, max_tail = TAIL, MAX_TAIL
    altrom = (0x2000, 0x2000)               # not-address: Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    def __init__(self, prof=None, cmap=None, code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = code or bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.cmap = load_colours() if cmap is None else cmap
        self.slot1 = (PG, self.syms['regs'])
        self.sites = [(a + 0, T.expected(nm)[:3], b'\xc3' + self.syms[sym].to_bytes(2, 'little'))
                      for a, (nm, sym) in sorted(SITES.items())]
        self.extra_banks = {}

    def make(self, peek):
        """The hooks' page with its tables, the directory with the palette, the window, the patterns."""
        self.art = Art(peek, self.cmap)
        page = bytearray(PAGE)
        page[:len(self.code)] = self.code

        def put(at, b, end):
            if at + len(b) > end:
                raise ValueError('a table does not fit at %04X: %d bytes' % (at, len(b)))
            page[at - ORG:at - ORG + len(b)] = b
        put(OPS, op_table(peek), PTAB)
        blob = bytearray()
        for n, got in enumerate(self.art.pieces):
            put(PTAB + 2 * n, (PIECES + len(blob)).to_bytes(2, 'little'), KROW)
            put(KROW + n, bytes([ROWOF[pictures()[n][0]]]), PIECES)
            blob.append(len(got))
            for x, y, pg, a in got:
                blob += bytes([x, y, pg]) + a.to_bytes(2, 'little')
        put(PIECES, blob, PEND)
        self.page = bytes(page)
        d = bytearray(PAGE)
        b = directory()
        d[:len(b)] = b
        d[PALETTE:PALETTE + 256] = self.art.palette()
        self.dir, self.win = bytes(d), cover(peek)
        return self

    def apply(self, snap):
        if not is_h_a_t_e_1989_gremlin_graphics(snap):
            raise ValueError('Not the supported H.A.T.E. snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        self.make((bytes(n) + bytes(ram)).__getitem__)
        for a, _old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.extra_banks = {PG // 2: self.page + self.dir, WINPG // 2: self.win + bytes(PAGE)}
        self.extra_banks.update(artbanks(self.art))


# ---- the build as a machine ---------------------------------------------------------------------------------------------
GAME3 = 11                                      # not-address: the game's page at slot 3
RA, RF, RB, RC, RD, RE, RH, RL, RSP, RPC, RT = 0, 1, 2, 3, 4, 5, 6, 7, 12, 24, 25                 # not-address: registers
RIXH, RIXL = 8, 9                               # not-address: registers


class Model(hooklib.NextModel):
    """The Next as the hooks see it: slot 1 is plain memory here (page PG), slot 3 borrowed pages.
    skip: lines the beam jumps at each reading of its position (a replay does not wait in real time)."""

    def __init__(self, sim, pages, skip=0, **kw):
        self.pages, self.at, self.skip = pages, GAME3, skip
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        if reg == hwaddr.NR_MMU0 + 3 and v != self.at:
            m = self.sim.memory
            self.pages[self.at] = m[SLOT3:SLOT3 + PAGE]
            m[SLOT3:SLOT3 + PAGE] = self.pages[v]
            self.at = v
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if self.skip and port == hwaddr.PORT_NEXT_REG_DATA and self.sel == 0x1E:
            self.real += self.skip * self.t_line
        return hooklib.NextModel.read_port(self, regs, port)


def np_():
    import numpy
    return numpy


class Twin:
    """The build's machine from the original's memory and registers (patch.make done), or the original itself."""

    def __init__(self, patch, mem, regs, patched=True, skip=0, fast=8.0):
        from .build import rom48
        from .sk import _rw_simulator
        rom = rom48()
        m = list(rom[:PAGE]) + list(patch.page if patched else rom[PAGE:2 * PAGE]) + list(mem[hwaddr.SCREEN:0x10000])   # not-address
        self.sites = patch.sites if patched else []
        self.sim = _rw_simulator()(m, dict())
        self.sim.low_writes = True              # slot 1 is RAM
        self.mem, self.R = self.sim.memory, self.sim.registers
        self.R[:] = list(regs)[:len(self.R)]
        pages = {}
        if patched:
            pages = {DIRPG: list(patch.dir), WINPG: list(patch.win), PATPG: [0] * PAGE}
            pages.update({GFXPG + i: list(p) for i, p in enumerate(patch.art.pages)})
        self.nx = Model(self.sim, pages, skip, fast=fast)
        self.syms = patch.syms
        self.put_sites()

    def put_sites(self):
        for a, _old, new in self.sites:
            self.mem[a:a + 3] = new

    def load(self, mem, regs):
        """The original's memory and registers; the build keeps its own screen."""
        self.mem[hwaddr.ATTR:] = mem[hwaddr.ATTR:0x10000]       # not-address: the end of memory
        self.put_sites()
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t

    def run(self, pc, sp, limit=1500000, marks=()):
        """On to pc with this stack pointer -> reached? marks: {address: line and time each time it is passed}"""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        self.marks = []
        for _n in range(limit):
            ops[m[R[RPC]]]()
            p = R[RPC]
            if p in marks:
                self.marks.append((p, self.nx.line(), self.nx.now()))
            if p == pc and R[RSP] == sp:
                return True
        return False

    def sprites(self):
        """The sprite layer over the display -> 192 x 256 palette places (16 x row + dot), 0 nothing."""
        np = np_()
        out = np.zeros((256 + 32, 512), np.uint8)               # not-address: room beside the display
        for a in self.nx.attrs:
            if not a[3] & 0x80:
                continue
            x, y = a[0] | (a[2] & 1) << 8, a[1]
            at = (a[3] & 63) * 256 + (a[4] >> 6 & 1) * 128
            p = np.frombuffer(bytes(self.nx.pattern[at:at + 128]), np.uint8)
            z = np.stack([p >> 4, p & 15], 1).reshape(16, 16)
            w = out[y:y + 16, x:x + 16]
            w[z > 0] = (z + (a[2] & 0xF0))[z > 0]
        return out[32:224, 32:288]


# ---- what the original draws --------------------------------------------------------------------------------------------
class Truth:
    """The picture as it must look, from the original's own ring, list and pictures (nothing of the hooks or their tables)."""

    def __init__(self, peek, art):
        np = np_()
        self.art = art
        self.shown = window(peek)
        self.key = np.array([[c, e] for c, e in self.shown])
        self.scr = np.array([scraddr(x, y) for x, y in self.shown.values()])
        self.open = np.zeros((192, 256), bool)
        for x, y in self.shown.values():
            self.open[y, 8 * x:8 * x + 8] = True
        self.ula = None                                         # the window's bytes, ground and shadows
        self.fig = np.zeros((192, 256), np.uint8)               # palette places
        self.pics = {a: n for n, (k, a, h, w) in enumerate(pictures()) if k != 'enemy_shot'}
        self.foe = {a: n for n, (k, a, h, w) in enumerate(pictures()) if k == 'enemy_shot'}
        self.seen, self.recs = collections.Counter(), []

    def ring(self, m):
        """The window's bytes in the game's ring."""
        np = np_()
        c, e = self.key[:, 0], self.key[:, 1]
        a = RING + (((m[RINGCOL] + 2 * c) & 0x3F) << 8) + (m[RINGHALF] & 0x80) + e
        return np.array(m, dtype=np.uint8)[a] if not isinstance(m, np.ndarray) else m[a]

    def note(self, ix):
        self.recs.append(ix)

    def figures(self, m):
        """At the plotter: the ring without figures, and its list with the records they came from -> the sprite layer."""
        np = np_()
        self.ula = self.ring(m)
        out = np.zeros((192 + 128, 256 + 128), np.uint8)        # not-address: room beside the display
        p, n, half = FIGLIST, 0, m[RINGHALF] & 0x80
        while m[p] != 255:
            kind, cols, de, a = m[p], m[p + 1], m[p + 2] | m[p + 3] << 8, m[p + 4] | m[p + 5] << 8
            c = (((de >> 8) - m[RINGCOL]) & 0x3F) // 2
            low = (de & 255) - half
            if low >= 0xE0:                                     # not-address: it hangs over the ring's foot
                low -= 256
            h, ix = ROWS_OF(kind), self.recs[n]
            num, cut = next((self.pics[b], k) for k in range(4) for b in (a - 2 * h * k,)
                            if b in self.pics and k < pictures()[self.pics[b]][3])
            if a in self.foe or a - 2 * h * cut in self.foe:
                if ix >= OTHERS:
                    num = self.foe[a - 2 * h * cut]
            k = pictures()[num]
            self.seen[k[0], k[1], ix] += 1
            y0, x0 = 227 - 4 * c - low - (h - 1) + 64, 8 * (c - cut) + 64      # not-address: the shear; the room
            row = ROWOF[k[0]] << 4
            for (x, y), v in self.art.dots[num].items():
                if 0 <= y0 + y < out.shape[0] and 0 <= x0 + x < out.shape[1]:
                    out[y0 + y, x0 + x] = row | v
            p, n = p + 6, n + 1
        out = out[64:256, 64:320].copy()
        out[~self.open] = 0
        self.next, self.count, self.recs = out, n, []

    def commit(self):
        self.fig, self.now = self.next, self.ula

    def letter(self, a):
        o = a - hwaddr.SCREEN
        y, x = (o >> 5 & 0xC0) | (o >> 2 & 0x38), 8 * (o & 31)                     # not-address: a screen address's parts
        n = int((self.fig[y:y + 8, x:x + 8] > 0).sum())
        self.fig = self.fig.copy()
        self.fig[y:y + 8, x:x + 8] = 0
        return n

    def whole(self, ula):
        """Ground bytes + the figures as the original shows them, as dots: set or not; the added outline left open (2)."""
        np = np_()
        z = np.full((192, 256), 3, np.uint8)
        b = np.unpackbits(np.asarray(ula, np.uint8)[:, None], axis=1)
        for i, (x, y) in enumerate(self.shown.values()):
            z[y, 8 * x:8 * x + 8] = b[i]
        d = self.fig & 15
        z[d == BODY] = 1
        z[d == LINE] = 0
        z[d >= OUTLINE] = 2                                     # and a painted dot
        return z


VIS_METHOD = ('every dot of the sprite layer against the original\'s figures after every pass; the 8 x 8 cells it shows a figure in '
              'keep the level\'s colour')
VIS_ZERO = 'the game never writes a colour for a figure: figures are drawn in the colour of the level, in the original too'


def state_diff(o, oR, t, tR, sites):
    """Registers and all memory but the picture, the patched bytes and the dead stack: original (o) against build (t)."""
    bad = ['register %d: original %02X, build %02X' % (i, oR[i], tR[i]) for i in CMP if oR[i] != tR[i]]
    sp, pos = oR[RSP], hwaddr.ATTR
    for a, b in sorted([(a, a + 3) for a, _o, _n in sites] + [(sp - DEAD, sp), (0x10000, 0x10000)]):       # not-address: the end of memory
        if a > pos and o[pos:a] != t[pos:a]:
            k = next(i for i in range(pos, a) if o[i] != t[i])
            bad.append('memory %04X: original %02X, build %02X' % (k, o[k], t[k]))
            break
        pos = max(pos, b)
    return bad


def foot(o, t):
    """Ring bytes that differ because a figure of the original's list hangs over the ring's last line: its last lines come
    out at the first lines of the other half (not on show) and the put-back leaves a byte of them there. The build draws no
    figure into the ring, so it has none. Only places such a figure reaches."""
    p, out = FIGLIST, set()
    while o[p] != 255:
        low, page = o[p + 2] + ROWS_OF(o[p]) - 256, o[p + 3]
        out |= {a for k in range(o[p + 1]) for y in range(low) for a in (RING + (((page + 2 * k) & 0x3F) << 8) + y,) if o[a] != t[a]}    # not-address: the ring's columns
        p += 6
    return out


def picture_diff(tw, truth):
    """-> what is wrong in the build's picture: the ground on the screen, the sprites."""
    np = np_()
    bad = []
    if (np.array(tw.mem, dtype=np.uint8)[truth.scr] != truth.now).any():
        bad.append('the screen does not hold ground and shadows')
    s = tw.sprites()
    if (s != truth.fig).any():
        k = np.argwhere(s != truth.fig)
        y, x = k[0]
        bad.append('the sprites are not the figures (%d dots, first %d,%d: %02X, want %02X)' % (len(k), x, y, s[y, x], truth.fig[y, x]))
    return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording on the original; every pass runs on the build too, from the same state. -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    np = np_()
    c, ex = collections.Counter(), collections.defaultdict(list)
    FIRST = {a for a, _o, _n in patch.sites}
    inter = {a + k: a for a in FIRST for k in (1, 2)}
    WATCH = {LISTS, PASSEND, NOTE, PLOT, COPIED, LETTER} | set(inter)
    states, seen = [], collections.Counter()

    class H:
        R = mem = tw = truth = span = None
        frame, last = 0, 0

        def on_sim(h, sim):
            c['segments'] += 1
            m = sim.memory
            h.R, h.mem, h.tw, h.span = sim.registers, m.m if hasattr(m, 'm') else m, None, None

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def why(h, kind, bad):
            for w in bad[:4]:
                h.fail('%s: %s' % (kind, w.split(':')[0] if w.startswith(('register', 'memory')) else w.split(' (')[0]), (w,))

        def before(h, pc):
            prev, h.last = h.last, pc
            if pc not in WATCH:
                return
            m, R = h.mem, h.R
            if pc in inter:
                if not inter[pc] <= prev < pc:
                    h.fail('jump into a patched instruction', (hex(prev), hex(pc)))
                return
            if pc == LISTS:
                h.start(m, R)
            elif h.tw is None:
                return
            elif pc == NOTE:
                h.truth.note(R[RIXH] << 8 | R[RIXL])
            elif pc == PLOT:
                h.truth.figures(m)
            elif pc == COPIED:
                h.truth.commit()
                c['figures compared'] += h.truth.count
                c['most figures in a picture'] = max(c['most figures in a picture'], h.truth.count)
                now = np.array(m[hwaddr.SCREEN:hwaddr.ATTR], dtype=np.uint8)
                z, w = np.unpackbits(now[h.truth.scr - hwaddr.SCREEN][:, None], axis=1), h.truth.whole(h.truth.now)
                k = np.zeros((192, 256), np.uint8)
                for i, (x, y) in enumerate(h.truth.shown.values()):
                    k[y, 8 * x:8 * x + 8] = z[i]
                if ((w < 2) & (w != k)).any():
                    h.fail('ground and figures together are not the original\'s picture', (int(((w < 2) & (w != k)).sum()),))
            elif pc == PASSEND:
                h.end(m, R)
            elif pc == LETTER and h.span is None:
                h.letter(m, R)

        def start(h, m, R):
            if h.tw is None:
                patch.make(m.__getitem__)
                h.tw = Twin(patch, m, R, skip=6)
                h.truth = Truth(m.__getitem__, Art(m.__getitem__, patch.cmap))
                h.tw.mem[hwaddr.SCREEN:hwaddr.ATTR] = m[hwaddr.SCREEN:hwaddr.ATTR]
            tw = h.tw
            tw.load(m, R)
            h.other(m)
            if m[RINGHALF] not in (0, 0x80):
                h.fail('the ring\'s half is not 0 or 0x80', (m[RINGHALF],))
            seen['pass'] += 1
            if collect and (seen['pass'] <= collect or seen['pass'] % 97 == 0 and seen['pass'] < 97 * 20 * collect):   # not-address
                states.append((R[RPC], list(R), bytes(m[hwaddr.SCREEN:]), 'pass'))
            h.truth.recs = []
            if not tw.run(PASSEND, R[RSP] + 2):
                h.fail('the build does not come back', (hex(tw.R[RPC]),))
                h.tw = None
                return
            h.span = True

        def other(h, m):
            """What the game itself wrote outside the window since the last pass (score, panel): on the build too."""
            mine = np.array(h.tw.mem[hwaddr.SCREEN:hwaddr.ATTR], dtype=np.uint8)
            now = np.array(m[hwaddr.SCREEN:hwaddr.ATTR], dtype=np.uint8)
            keep = mine[h.truth.scr - hwaddr.SCREEN]
            now[h.truth.scr - hwaddr.SCREEN] = keep
            h.tw.mem[hwaddr.SCREEN:hwaddr.ATTR] = now.tolist()

        def end(h, m, R):
            if h.span is None:
                return
            h.span, tw = None, h.tw
            c['passes compared'] += 1
            spare = foot(m, tw.mem)
            c['bytes the original leaves past the ring\'s foot'] += len(spare)
            for a in spare:
                tw.mem[a] = m[a]                                # explained: the rest of the memory must still agree
            bad = state_diff(m, R, tw.mem, tw.R, patch.sites) + picture_diff(tw, h.truth)
            if tw.nx.nr[hwaddr.NR_TURBO] & 3:
                bad.append('speed not restored')
            if tw.nx.at != GAME3:
                bad.append('a page left in slot 3')
            if tw.nx.c['upload into a shown pattern!']:
                bad.append('a pattern on show is written')
                tw.nx.c.clear()
            tw.nx.events.clear()
            k = h.truth.fig > 0
            c['figure dots compared'] += int(k.sum())
            c['visible colour cells checked'] += int(k.reshape(24, 8, 32, 8).any(axis=(1, 3)).sum())
            c['most sprites'] = max(c['most sprites'], tw.mem[tw.syms['v_show']])
            c['pieces cut'] += sum(tw.mem[tw.syms['v_pl'] + 8 * i + 3] == 1 for i in range(tw.mem[tw.syms['v_show']]))
            h.why('pass', bad)
            for a in range(hwaddr.ATTR, hwaddr.ATTR + 0x300):   # not-address: the colours
                if m[a] != tw.mem[a]:
                    h.fail('a colour differs', (hex(a),))
                    break

        def letter(h, m, R):
            tw, truth = h.tw, h.truth
            a = m[LETAT] | m[LETAT + 1] << 8
            seen['letter'] += 1
            tw.load(m, R)
            h.other(m)
            if not tw.run(LETBODY, R[RSP]):
                h.fail('the build does not come back', (hex(tw.R[RPC]), 'letter'))
                h.tw = None
                return
            n = truth.letter(a)
            c['letters compared'] += 1
            c['letters over a figure'] += n > 0
            if collect and n and seen['letters kept'] < 4 * collect:
                seen['letters kept'] += 1
            bad = []
            if [tw.R[i] for i in (RB, RC, RH, RL, 10, 11, 12)] != [R[i] for i in (RB, RC, RH, RL, 10, 11, 12)]:
                bad.append('register lost')
            if (tw.R[RD] << 8 | tw.R[RE]) != a:
                bad.append('register DE is not the letter\'s place')
            if n:
                s = tw.sprites()
                if (s != truth.fig).any():
                    bad.append('the letter does not stand in front of the figures')
            if tw.nx.nr[hwaddr.NR_TURBO] & 3:
                bad.append('speed not restored')
            tw.nx.c.clear()                                     # a pattern on show is changed here on purpose
            h.why('letter', bad)
            i = np.flatnonzero(truth.scr == a)                  # the letter itself, in the window: on both
            for y in range(8):
                k = np.flatnonzero(truth.scr == a + 256 * y)
                g = (R[RH] << 8 | R[RL]) + y
                if len(k):
                    truth.now = truth.now.copy()
                    truth.now[k[0]] = m[g]
                tw.mem[a + 256 * y] = m[g]

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.truth is not None:
        c['pictures seen'] = len({k[:2] for k in h.truth.seen})
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit tests ---------------------------------------------------------------------------------------------------------
WAITS = 1950 - 2280                             # not-address: T the video memory's waits add to the original's copy, less 10 lines of video memory waits in the hooks
#                                                 and the game's drawing, neither simulated here: set so that the emulator's pace is 1.00
STOPAT, MARKER = 0x5B80, 0x5B90                 # not-address: a return address and a list's end mark of a unit case


def place(tw, fig, first=False):
    """Give a machine one figure as the game's list maker does: (IX, D, E, rows, columns, picture)."""
    ix, d, e, h, w, a = fig
    m, R = tw.mem, tw.R
    sp = 0xFFF0                                 # not-address: inside the game's stack
    m[MARKER] = 0x40                            # not-address: the end mark of the records' list
    m[sp:sp + 4] = [MARKER & 255, MARKER >> 8, STOPAT & 255, STOPAT >> 8]
    R[RSP], R[RPC], R[RIXH], R[RIXL] = sp, NOTE, ix >> 8, ix & 255
    R[RA], R[RB], R[RD], R[RE], R[RH], R[RL] = h, w, d, e, a >> 8, a & 255
    R[16] = 0 if h == 21 else 4 if h == 17 else 11                                 # not-address: A' = the record's type
    return tw.run(STOPAT, sp + 4)


def show(tw, marks=(), end=COPIED):
    tw.R[RSP], tw.R[RPC] = 0xFFF0, COPY         # not-address: inside the game's stack
    return tw.run(end, 0xFFF0, marks=marks)      # not-address: a stack place of a unit case


def plot(tw):
    """The game draws the figures of its list (the build: only those with a picture it does not know)."""
    tw.R[RSP], tw.R[RPC] = 0xFFEE, PLOT         # not-address: inside the game's stack
    tw.mem[0xFFEE:0xFFF0] = [STOPAT & 255, STOPAT >> 8]     # not-address: a stack place of a unit case
    return tw.run(STOPAT, 0xFFF0)               # not-address: a stack place of a unit case


def start_lists(tw):
    """What the head of a pass does: both lists empty."""
    m = tw.mem
    p = S('local.list.pointers')
    for k, v in ((0, S('local.list.shadows')), (2, FIGLIST), (4, S('local.saved.ground'))):
        m[p + k], m[p + k + 1] = v & 255, v >> 8
    m[FIGLIST] = m[S('local.list.shadows')] = 255


def scene(patch, mem, regs, figs, speed=0, line=0, fast=8.0, before=None, marks=()):
    """The same figures on the original (its own plotter draws them) and on the build -> (what is wrong, original's T, build's T)."""
    np = np_()
    o, t = Twin(patch, mem, regs, False), before or Twin(patch, mem, regs, fast=fast)
    t.nx.set_speed(speed)
    t.nx.real += ((line - t.nx.line()) % t.nx.lines) * t.nx.t_line
    truth = Truth(o.mem.__getitem__, patch.art if not patch.cmap else Art(o.mem.__getitem__, patch.cmap))
    start_lists(o)
    start_lists(t)
    t0, u0 = t.nx.now(), o.R[RT]
    for f in figs:
        truth.note(f[0])
        if not place(o, f) or not place(t, f):
            return ['a figure does not come back'], 0, 0
    truth.figures(o.mem)
    if not plot(o) or not plot(t) or not show(o, end=COPIED + 3) or not show(t, marks, COPIED + 3):
        return ['the copy does not come back'], 0, 0
    truth.commit()
    bad = picture_diff(t, truth)
    w = truth.whole(truth.now)
    z = np.unpackbits(np.array(o.mem, dtype=np.uint8)[truth.scr][:, None], axis=1)
    for i, (x, y) in enumerate(truth.shown.values()):
        s = w[y, 8 * x:8 * x + 8]
        if ((s < 2) & (s != z[i])).any():
            bad.append('the model of the figures is not what the original draws (%d,%d)' % (x, y))
            break
    if t.nx.c['upload into a shown pattern!']:
        bad.append('a pattern on show is written')
    if t.nx.nr[hwaddr.NR_TURBO] & 3 != speed:
        bad.append('speed not restored')
    return bad, o.R[RT] - u0, t.nx.now() - t0


def cases():
    """Every picture, whole and cut at both sides, at places all over and round the window: (IX, D, E, rows, columns, picture)."""
    import random
    r = random.Random(7)
    out = []
    for kind, a, h, w in pictures():
        ix = OTHERS + 0x170 if kind == 'enemy_shot' else OTHERS - 0x90             # not-address: a record of either side
        for left in range(w):
            for _k in range(3):
                n = w - left
                c = 0 if left else r.randrange(0, 33 - w if _k else COLS)
                n = min(n, COLS - c)
                out.append((ix, c + 4, r.choice((r.randrange(0, 128), r.randrange(0, 100), 255 - r.randrange(0, h - 1))), h, n, a + 2 * h * left))
    r.shuffle(out)
    return out


def unit_tests(patch, states, neg=True, few=False):
    """Every picture at places all over the window against the game's own plotter, at the four speeds; letters over figures; the
    copy against the beam from every tenth line; the time of a pass; a figure list that is too long."""
    c = collections.Counter()
    if not states:
        return c

    def result(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 6:
            c['  example'] += 1
            c['  %s: %s' % (label, '; '.join(why[:3]))] += 1
    mems = [[0] * hwaddr.SCREEN + list(st[2]) for st in states]
    patch.make(mems[0].__getitem__)
    todo = cases()
    half = lambda m, f: f[:2] + ((f[2] + (m[RINGHALF] & 0x80)) & 255,) + f[3:]
    tw, n = None, 0
    for i in range(0, len(todo), 5):
        if few and i % 25:
            continue
        m = mems[n % len(mems)]
        if n % 4 == 0:
            tw = None                                           # else the pictures follow one another on one machine
        elif tw is not None:
            tw.load(m, states[n % len(states)][1])
        figs = [half(m, f) for f in todo[i:i + 5]]
        tw = tw or Twin(patch, m, states[n % len(states)][1])
        keep = tw
        bad, _o, _t = scene(patch, m, states[n % len(states)][1], figs, speed=n // 4 % 4, line=37 * n % 312, before=keep)      # not-address
        result('pictures', bad)
        n += 1
        # letters over what stands there
        if n % 3 == 0:
            tr = Truth(m.__getitem__, patch.art)
            tr.fig = keep.sprites()
            hit = np_().argwhere(tr.fig > 0)
            why = []
            for y, x in hit[::max(1, len(hit) // 6)]:
                a = scraddr(int(x) >> 3, int(y) & 0xF8)
                keep.mem[LETAT], keep.mem[LETAT + 1] = a & 255, a >> 8
                keep.R[RSP], keep.R[RPC], keep.R[RH], keep.R[RL], keep.R[RB] = 0xFFF0, LETTER, 0x63, 8, 8      # not-address: a stack place of a unit case
                if not keep.run(LETBODY, 0xFFF0):      # not-address: a stack place of a unit case
                    why.append('does not come back')
                    break
                tr.letter(a)
            if (keep.sprites() != tr.fig).any():
                why.append('a letter does not stand in front of the figures')
            keep.nx.c.clear()
            result('letters', why)
    # beam and time
    go, done = (patch.syms[k] for k in ('beam_go', 'beam_done'))
    m, regs = mems[0], states[0][1]
    for line in range(3, 312, 60 if few else 10):               # not-address: lines
        for fast in (8.0,) if few else (8.0, 6.4):
            figs = [half(m, f) for f in todo[line % 7:line % 7 + (line % 5) * 5]]
            bad, o, t = scene(patch, m, regs, figs, line=line, fast=fast, marks=(go, done))
            o += WAITS
            result('time', bad + ([] if abs(t - o) < 0.012 * o else ['original %d T, build %d T' % (o, t)]))
    for line in range(3, 312, 60 if few else 10):               # not-address: lines
        for fast in (8.0,) if few else (8.0, 6.4):
            t = Twin(patch, m, regs, fast=fast)
            t.nx.real += line * t.nx.t_line
            start_lists(t)
            why = [] if all(place(t, half(m, f)) for f in todo[:20]) and show(t, (go, done)) else ['does not come back']
            for p, at, _n in t.marks:
                if not 192 <= at < 312:                         # not-address: the border
                    why.append('the copy %s at line %d' % ('starts' if p == go else 'ends', at))
            result('beam', why)
    # more figures than there is room for: the rest is left out, nothing else happens
    t = Twin(patch, m, regs)
    start_lists(t)
    ok = True
    for k in range(80):                                                             # not-address: a number
        if k % 16 == 0:
            start_lists(t)                                                          # the game's own lists hold less
        ok = place(t, half(m, todo[k % len(todo)])) and ok
    ok = ok and show(t)
    result('too many figures', [] if ok and t.mem[t.syms['v_show']] <= 64 and t.nx.at == GAME3 else ['%s' % t.mem[t.syms['v_show']]])
    # a picture the build does not know is left to the game, one it knows is not drawn
    for label, pic, noted in (('unknown picture', PICS + 2, 0), ('known picture', pictures()[0][1], 1)):
        o, t = Twin(patch, m, regs, False), Twin(patch, m, regs)
        start_lists(o)
        start_lists(t)
        ring = list(t.mem[RING:RING + RINGSIZE])
        fig = (OTHERS, 10, m[RINGHALF] & 0x80 | 40, 13, 1, pic)                    # not-address: a place, a line
        ok = all(place(x, fig) and plot(x) for x in (o, t))
        want = ring if noted else list(o.mem[RING:RING + RINGSIZE])
        ok = ok and list(t.mem[RING:RING + RINGSIZE]) == want and t.mem[t.syms['v_nf']] == noted
        result(label, [] if ok and list(o.mem[RING:RING + RINGSIZE]) != ring else ['the ring is not as it should be'])   # not-address
    return c


def painted(patch, states):
    """The paint file's promise: several colours in a figure, the outline in another colour, all round, or none: the same code, places
    and number of sprites, the same checks."""
    m = [0] * hwaddr.SCREEN + list(states[0][2])
    kind, a, h, w = pictures()[0]
    cmap = {'colour:plane': [0x1F, None, 0xFC, 'full'], 'colour:tank': [None, None, False], 'colour:dome': [None, 0x03, 0xE0]}      # not-address
    for i in range(h * w):
        q = a + 2 * i
        cmap['%s:%04X' % (kind, q)] = [m[q], m[q + 1], [0xE0 + 4 * (i % 8) if b & 1 else None for b in range(8)]]
    q = copy.copy(patch)
    q.cmap = cmap
    base = Art(m.__getitem__, {})
    art = Art(m.__getitem__, cmap)
    bad = [] if base.pieces == art.pieces and art.used else ['other sprites, or nothing painted']
    if any(v == OUTLINE for z, k in zip(art.dots, pictures()) if k[0] == 'tank' for v in z.values()):
        bad.append('an outline is left')
    u = unit_tests(q, states, few=True)
    return bad + [k for k in u if k.endswith('FAIL!')]


def negative_patches(patch):
    """Broken builds the checks must catch."""
    def code(sym, new, off=0):
        q = copy.copy(patch)
        b = bytearray(patch.code)
        a = patch.syms[sym] - ORG + off
        b[a:a + len(new)] = new
        q.code = bytes(b)
        return q

    def data(change):
        q = copy.copy(patch)

        def make(peek):
            Patch.make(q, peek)
            change(q)
            return q
        q.make = make
        return q

    def hole(q):
        p = bytearray(q.page)
        p[OPS - ORG + 3] ^= 0x20                                # not-address: the first run one line of cells off
        q.page = bytes(p)

    def other(q):
        d = bytearray(q.dir)
        n = [k for k, p in enumerate(pictures()) if p[0] == 'saucer'][0]
        for i, v in enumerate(d[:PALETTE]):
            if v != 255 and v & 63 == n:
                d[i] = v + 4                                    # a saucer is taken for a mushroom
        q.dir = bytes(d)
    return [('figures drawn into the ground as well', code('h_draw.neg_draw', b'\xC3' + (patch.syms['h_draw.neg_draw'] + 4).to_bytes(2, 'little'))),
            ('sprites not cut at the window', code('piece.neg_cut', b'\xAF')),
            ('enemies\' shots like his own', code('figure.neg_foe', b'\0', 1)),
            ('figures in front of the letters', code('h_let.neg_let', b'\xC3')),
            ('sprites of the last picture stay', code('beam_go.neg_hide', b'\xAF')),
            ('patterns sent to the half on show', code('h_copy.neg_half', b'\0', 1)),
            ('a run of the copy at a wrong place', data(hole)),
            ('one kind taken for another', data(other)),
            ('time not given back', code('beam_done.neg_pace', bytes(3)))]


# ---- auto ---------------------------------------------------------------------------------------------------------------
def build(z80, out, name, say=print):
    from . import nextboot
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    tail = (TAIL, TAIL + MAX_TAIL)
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = nextboot.check(plain, str(z80), None, tail)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, p = not bad, Patch()
    f = os.path.join(str(out), name + '_sprites.nex')
    zt.convert(str(z80), f, None, True, quiet=True, patch=p)
    bad = nextboot.check(f, str(z80), p, tail)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    data, togs = open(f, 'rb').read(), {}
    for menu, what, end in ((ORIGINAL_MENU, ORIGINAL_WHAT, '_original'), (OUTLINE_MENU, OUTLINE_WHAT, '_outline')):
        togs[menu] = {'logic': False, 'what': what, 'default': name + end + '.nex', 'loading': None, 'colours': {}}
    for end, what, made in (('_original', ORIGINAL_MENU, original_look(data)), ('_outline', OUTLINE_MENU, recolour(data, OUTLINES)[0])):
        with open(os.path.join(str(out), name + end + '.nex'), 'wb') as g:
            g.write(made)
        say('Option    : %s%s.nex  %s  %s' % (name, end, hashlib.md5(made).hexdigest(), what))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as g:
        json.dump({'default': os.path.basename(f), 'plain': name + '.nex', 'toggles': togs}, g, indent=1)
    return ok and not bad, p


NEG_FRAMES = 700                                # not-address: frames of a negative control's replay
COLLECT = 6                                     # not-address: states for the unit tests


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures as sprites, changed with the game\'s own copy of its picture)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s %s' % (k[0], k[2]) for k in KINDS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=COLLECT)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u['pictures ok']:
            fails['no unit case ran'] = 1
        if states:
            bad = painted(patch, states)
            say('Painting  : a figure in several colours, outline in another colour, all round and none: %s' % ('OK' if not bad else bad))
            if bad:
                fails['painting'] = len(bad)
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
            if not hit and states:
                hit = any(k.endswith('FAIL!') for k in unit_tests(q, states))
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:240])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d figures, %d letters, %d figure dots -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes compared'], c['figures compared'], c['letters compared'],
            c['figure dots compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes compared', 'figures compared', 'letters compared', 'figure dots compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
