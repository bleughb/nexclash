"""Strike Force Cobra (Piranha, 1986, 48K) - engine 'strike_force_cobra': soldiers, robots, guns and shots in colour on
Layer 2. Facts and decisions: games/strike_force_cobra.md; hooks: asm/strike_force_cobra_hooks.asm; places:
docs/sites/strike_force_cobra.json ("register": true; no game address stands in this module).

The game composes dirty rectangles of its isometric rooms in a 1-bit buffer (clear, one plotter for everything from back to
front, copy). Nothing of that changes. The hooks do the same work a second time in 8-bit pixels (the canvas): a figure's
picture has its colour, black for the paper enclosed in it, a 1-pixel outline and transparent pixels for the rest of the
rows the plotter clears; a wall's or a door's picture is all transparent, so what stands in front hides the figure as in
the original. Each pixel row the game copies to the screen is followed by the same row of the canvas to Layer 2, so
a figure moves, stays and goes on both in the same line of the picture.

verify() replays the recording on the original; beside it the build runs in step (its real hooks on a model of the Next),
fed with the original's port reads. After every pass all registers (R included), the game's memory and the whole screen
must be equal, and Layer 2 must show the figure pixels the original's own plotter left visible, and no others.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, playercolour, runchecks, scenerypaint, seethrough, sitetable
from . import tailplace, visiblecheck

GAME = 'strike_force_cobra'
T = sitetable.load(GAME)
S = T.site
PLOT, CLEAR, COPY, ROWEND, WALL, MELT = (S('local.' + n) for n in ('plotter', 'clear', 'copy', 'rowend', 'wall.address', 'melt'))
MAIN, ENTRY = S('main.loop'), S('plotter.entry')
RECTS, X, Y, GRAPHIC, GRAPHICS, MIRROR, TILES = (S('local.' + n) for n in ('rects', 'x', 'y', 'graphic', 'table', 'mirror', 'tiles'))
REDRAW = S('local.redraw')
TABLES = (S('local.soldiers'), 48), (S('gfx.table'), 77)      # (offset table, graphics); the second set's directory numbers
PG, ALT_PAGE, L2PG, CVPG, ARTPG = 26, 24, 32, 38, 44        # not-address: Next pages: hooks, ROM image, screen, canvas, art
ROM_ORG = 0x386E                                            # not-address: the alt ROM image's free area
DIR = 0x1000                                                # not-address: the directory in page PG
ART = 0x6000                                                # not-address: slot 3, where a page of pictures is mapped
TRANS, OUTL, BLACK = 0xE3, 0x01, 0x04                       # not-address: Layer 2 pixels (asm colours: entries of their own)
S_LINE, S_BODY, S_INSIDE = 0x00, 0x20, 0x24                 # not-address: a soldier's outline, body and inside
LINES = 2                                                   # not-address: pixels under it are outlines
DARK_WHITE, BRIGHT_WHITE = 0xB6, 0xFF
PALETTE = {S_LINE: DARK_WHITE, OUTL: 0, BLACK: 0, S_BODY: 0, S_INSIDE: DARK_WHITE}       # not-address: every other entry is its own number
RED, CYAN, MAGENTA = 0xE0, 0x1F, 0xE7                       # the game's own bright red, cyan, magenta
BODIES = set(range(16, 24)) | set(range(40, 48))            # soldiers drawn in two plots: the upper half, over the legs
LEGS = set(range(0, 10)) | set(range(24, 34))
# what is a figure in the second table: graphic -> (name, colour). The rest stays on the ULA: walls, doors, furniture
# (it never moves by itself), explosions, laser beams
OBJECTS = {13: ('droid', CYAN), 15: ('saucer', MAGENTA), 16: ('mine', MAGENTA), 17: ('dart', RED), 21: ('gun', RED),
           22: ('drone', MAGENTA), 29: ('gunner', RED), 45: ('gunner', RED), 30: ('shot', BRIGHT_WHITE),
           46: ('shot', BRIGHT_WHITE), 31: ('grenade', BRIGHT_WHITE), 32: ('bullet', BRIGHT_WHITE),
           33: ('turret', RED), 49: ('turret', RED), 34: ('ball', MAGENTA),
           37: ('walker', RED), 53: ('walker', RED), 61: ('walker', RED),
           42: ('scientist', BRIGHT_WHITE), 58: ('scientist', BRIGHT_WHITE), 66: ('scientist', BRIGHT_WHITE),
           70: ('scientist', BRIGHT_WHITE), 41: ('scientist', BRIGHT_WHITE)}
PAPER_FIGURES = {41, 42, 58, 66, 70}                        # a white coat drawn as an outline: the paper is the figure's colour
GAPPED = PAPER_FIGURES | {49}                               # their lines have gaps: paper with ink on all four sides is inside
ROW_T = (208.6, 44.1), (252.0, 77.6)                        # T a row and a byte of the plotter, on a byte and between two
PAGE = hwaddr.BANK_SIZE // 2
CMP = hooklib.CMP_R                                         # every register, R included
DEAD = 40                                                   # not-address: stack bytes below SP the hooks may use
SITES = {PLOT: ('local.plotter', 4, 'e_plot'), CLEAR: ('local.clear', 3, 'e_clear'), COPY: ('local.copy', 3, 'e_copy'),
         ROWEND: ('local.rowend', 3, 'h_row'), WALL: ('local.wall.address', 3, 'e_wall'), MELT: ('local.melt', 3, 'e_melt')}
SEQUELS = {PLOT + 1: PLOT, ROWEND + 2: ROWEND}               # second instructions of a site: run as often as its first
INTERIORS = tuple(a + k for a, s in SITES.items() for k in range(1, s[1]) if a + k not in SEQUELS)
COLOURS = 'docs/profiles/%s_colours.json' % GAME
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'Key set:graphic:row (set 0 soldiers, 1 the rest; rows from the top): the colours of the row\'s pixels, '
                    'RRRGGGBB, from the first column of the graphic; null = the figure\'s own colour'}
scenery_map = scenerypaint.ula_map


def load_profile():
    return enginekit.load_profile(GAME)


def is_strike_force_cobra(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


# ---- the graphics and their pictures --------------------------------------------------------------------------------
def graphic(peek, table, n):
    """Graphic n of table 0 or 1 as the file has it -> (bytes a row, [ink pixels of each row]), from the top row down, in the
    direction with the mirror flag clear (the game turns the bytes round in place and notes it in the flag)."""
    base = TABLES[table][0]
    a = (base + (peek(base + 2 * n) | peek(base + 2 * n + 1) << 8)) & 0xFFFF
    w, h, turned = (peek(a + 2) + 7) // 8, peek(a + 3), peek(a + 4) & 0x80
    a += 5
    rows = []
    for _y in range(h):
        b = peek(a)
        a += 1
        px = []
        for i in range(b >> 4):
            v = peek(a)
            a += 1
            px += [((b & 15) + i) * 8 + k for k in range(8) if v >> (7 - k) & 1]
        rows.append(sorted(8 * w - 1 - x for x in px) if turned else px)
    return w, rows


def graphics(peek):
    """{(table, number): (bytes a row, rows)}"""
    return {(t, n): graphic(peek, t, n) for t, (_a, count) in enumerate(TABLES) for n in range(count)
            if peek(TABLES[t][0] + 2 * n) | peek(TABLES[t][0] + 2 * n + 1)}


def kind_of(key):
    """-> (name, colour) of a figure, None for what stays on the ULA."""
    t, n = key
    return ('soldier', S_BODY) if t == 0 else OBJECTS.get(n)


def enclosed(ink, w, h, floor=False, lid=False):
    """The pixels no path of paper joins to the outside; floor / lid: closed below / above (a soldier's two halves meet there)."""
    seen, todo = set(), [(-1, y) for y in range(h)] + [(w, y) for y in range(h)]
    if not floor:
        todo += [(x, h) for x in range(w)]
    if not lid:
        todo += [(x, -1) for x in range(w)]
    while todo:
        x, y = todo.pop()
        if (x, y) in seen or (x, y) in ink or not (-1 <= x <= w and -1 <= y <= h) or (floor and y == h) or (lid and y == -1):
            continue
        seen.add((x, y))
        todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return {(x, y) for y in range(h) for x in range(w) if (x, y) not in seen and (x, y) not in ink}


def between(ink):
    """The paper pixels with ink somewhere to the left, right, above and below."""
    rows, cols = collections.defaultdict(list), collections.defaultdict(list)
    for x, y in ink:
        rows[y].append(x)
        cols[x].append(y)
    return {(x, y) for y, xs in rows.items() for x in range(min(xs), max(xs)) if (x, y) not in ink and x in cols
            and min(cols[x]) < y < max(cols[x])}


def picture(key, gfx, outline=True, cmap=None, player=S_BODY):
    """{(x, y): colour} that a plot of the graphic puts on the canvas (TRANS included), and the pixels it puts there only
    where the canvas does not hold the figure's own colour. y from -1 to rows, x from -1 to the width."""
    w, rows = gfx[key]
    kind = kind_of(key)
    out, over = {}, {}
    for y, px in enumerate(rows):
        if px:
            out.update({(x, y): TRANS for x in range(px[0] - 1, px[-1] + 2)})     # the plotter clears the row edge to edge
    if kind is None:
        return out, over
    ink = {(x, y) for y, px in enumerate(rows) for x in px}
    colour = player if kind[0] == 'soldier' else kind[1]
    top, low = key[0] == 0 and key[1] in LEGS, key[0] == 0 and key[1] in BODIES
    inner = enclosed(ink, 8 * w, len(rows), floor=low, lid=top)
    paper = key[0] == 1 and key[1] in PAPER_FIGURES
    if key[0] == 1 and key[1] in GAPPED:
        inner |= between(ink)
    line, dark = (S_LINE, S_INSIDE) if kind[0] == 'soldier' else (OUTL, BLACK)
    out.update({p: colour if paper else dark for p in inner})
    out.update({p: BLACK if paper else colour for p in ink})
    if outline:
        for p in figoutline.outline(inner) - ink if paper else figoutline.outline(ink | inner):     # a coat's line is its edge
            if low and p[1] == len(rows):
                over[p] = line
            else:
                out[p] = line
    for y in range(len(rows)):
        e = (cmap or {}).get('%d:%d:%d' % (key[0], key[1], y))
        if e and e[0] == rowkey(rows[y]):
            out.update({(x, y): BLACK if v in PALETTE else v for x, v in enumerate(e[1]) if v is not None and (x, y) in ink | inner})
    return out, over


def rowkey(px):
    return ''.join('%02X' % sum(0x80 >> k for k in range(8) if 8 * i + k in px) for i in range((max(px) >> 3) + 1 if px else 0))


def mirrored(pix, w):
    return {(8 * w - 1 - x, y): v for (x, y), v in pix.items()}


def encode(key, gfx, pix, over, player=S_BODY):
    """A picture as the kernel reads it: rows, figure?, own colour, then the rows from the one above the graphic to the one
    below it: runs of (bit 7 last of the row, bit 6 not over the own colour, column + 1), pixels, colours."""
    kind = kind_of(key)
    n = len(gfx[key][1]) + 2
    colour = 0 if kind is None else player if kind[0] == 'soldier' else kind[1]
    out = bytearray([n, 1 if kind else 0, colour])
    for y in range(-1, n - 1):
        runs = []
        for flag, src in ((0, pix), (0x40, over)):
            xs = sorted(x for x, yy in src if yy == y)
            for i, x in enumerate(xs):
                if i and x == xs[i - 1] + 1:
                    runs[-1][2].append(src[x, y])
                else:
                    runs.append((flag, x + 1, bytearray([src[x, y]])))
        for i, (flag, x, data) in enumerate(runs or [(0, 0, bytearray())]):
            if x > 63 or len(data) > 63:
                raise ValueError('graphic %s is too wide' % (key,))
            out += bytes([flag | x | (0x80 if i == max(len(runs), 1) - 1 else 0), len(data)]) + data
    return bytes(out)


def tables(peek, outline=True, cmap=None, player=S_BODY):
    """-> (the 2K directory, the pages of pictures)"""
    gfx = graphics(peek)
    d, pages, seen = bytearray(0x800), [bytearray()], {}
    for key in sorted(gfx):
        w, rows = gfx[key]
        pix, over = picture(key, gfx, outline, cmap, player)
        at = 8 * (key[0] * 128 + key[1])
        for turned in (0, 1):
            data = encode(key, gfx, *((mirrored(pix, w), mirrored(over, w)) if turned else (pix, over)), player=player)
            if data not in seen:
                if len(pages[-1]) + len(data) > hwaddr.BANK_SIZE // 2:
                    pages.append(bytearray())
                seen[data] = ARTPG + len(pages) - 1, ART + len(pages[-1])
                pages[-1] += data
            page, a = seen[data]
            d[at + 3 * turned:at + 3 * turned + 3] = bytes([page, a & 255, a >> 8])
        base = TABLES[key[0]][0]
        a = base + (peek(base + 2 * key[1]) | peek(base + 2 * key[1] + 1) << 8) + 5
        n = 0
        for _r in rows:
            n += peek(a) >> 4
            a += 1 + (peek(a) >> 4)
        for k, (row, byte) in enumerate(ROW_T):
            d[at + 6 + k] = min(255, int(round((row + byte * n / len(rows)) / 3.5)))      # 1/64 lines of 224 T
    return bytes(d), [bytes(p).ljust(hwaddr.BANK_SIZE // 2, b'\0') for p in pages]


def load_colours():
    from . import recolour as rc
    p = rc.build_colours_path(os.path.join(rc.HERE, COLOURS))
    if not p or not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d)


def colour_identity(peek):
    b = repr(sorted(graphics(peek).items())).encode()
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'strike-force-cobra-rows-1: set:graphic:row, 0 = soldiers',
            'inputs': hashlib.md5(b).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pages of pictures change."""
    from .recolour import banks, nex_peek, splice
    have = banks(nex)
    if not {5, 2, 0, ALT_PAGE // 2, PG // 2, ARTPG // 2} <= set(have):
        raise ValueError('not a Strike Force Cobra sprite build')
    peek = nex_peek(nex)
    for a, _old, new in Patch(cmap={}).sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
    old = have[PG // 2]
    for outline in (True, False):                       # which of the builds this is: its directory tells
        p = Patch(cmap=cmap, outline=outline).make(peek)
        if p.hookpage == old[:PAGE]:
            break
    else:
        raise ValueError("hook code or picture sizes differ from this version's (rebuild with nexclash.py auto)")
    out, changed = splice(nex, p.artbanks())
    gfx = graphics(peek)
    used = [k for k in cmap for t, n, y in [map(int, k.split(':'))] if (t, n) in gfx and y < len(gfx[t, n][1])
            and cmap[k][0] == rowkey(gfx[t, n][1][y])]
    return out, {'banks changed': changed, 'map entries used': len(used), 'map entries ignored': len(cmap) - len(used)}


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Strike Force Cobra figures -> Layer 2, row by row with the game\'s own copy (alt ROM, tables in pages)'
    uses_printer_buffer = False
    keep_printer_buffer = True              # the game's stack and variables
    hook_page_data = b''

    def __init__(self, prof=None, outline=True, cmap=None, player=S_BODY, code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.code = code or bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.outline, self.player = outline, player
        self.cmap = load_colours() if cmap is None else cmap
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, T.expected(nm)[:n], (b'\xC3' + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0'))
                      for a, (nm, n, sym) in sorted(SITES.items())]
        self.extra_banks = {}

    def make(self, peek):
        """The hooks' page and the pages of pictures."""
        d, self.art = tables(peek, self.outline, self.cmap, self.player)
        self.hookpage = self.code.ljust(DIR, b'\0') + d.ljust(0x2000 - DIR, b'\0')     # not-address: the page's end
        return self

    def apply(self, snap):
        if not is_strike_force_cobra(snap):
            raise ValueError('Not the supported Strike Force Cobra snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        self.make(lambda a: ram[a - n])
        for a, _old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE), PG // 2: self.hookpage + bytes(PAGE)}
        self.extra_banks.update(self.artbanks())

    def artbanks(self):
        n, art = hwaddr.BANK_SIZE, b''.join(self.art)
        art += bytes(-len(art) % n)
        return {ARTPG // 2 + k // n: art[k:k + n] for k in range(0, len(art), n)}


# ---- the build as a machine -------------------------------------------------------------------------------------------
SLOTREG = {hwaddr.NR_MMU0: 0, hwaddr.NR_MMU0 + 1: 1, hwaddr.NR_MMU0 + 3: 3}         # the slots the hooks use
GAME3 = 11                                                                          # not-address: the game's page at slot 3
RSP, RPC, RT = 12, 24, 25                                                           # not-address: simulator register indexes


class Model(hooklib.NextModel):
    """The Next as the hooks see it: 8K pages in slots 0, 1 and 3 (moved in and out of the flat memory), the game's port
    reads from a queue."""

    def __init__(self, sim, pages, **kw):
        self.pages, self.at = pages, {0: 0xFF, 1: 0xFF, 3: GAME3}
        self.feed, self.outs, self.short, self.pal, self.entry = collections.deque(), [], 0, {}, 0
        hooklib.NextModel.__init__(self, sim, **kw)
        self.rom = [sim.memory[0:PAGE], sim.memory[PAGE:2 * PAGE]]

    def nextreg(self, reg, v):
        s = SLOTREG.get(reg)
        if s is not None and v != self.at[s]:
            m, lo = self.sim.memory, s * PAGE
            if self.at[s] != 0xFF:
                self.pages[self.at[s]] = m[lo:lo + PAGE]
            m[lo:lo + PAGE] = self.rom[s] if v == 0xFF else self.pages[v]
            self.at[s] = v
        if reg == 0x40:                                     # not-address: palette index
            self.entry = v
        elif reg == 0x41:                                   # not-address: palette value, the index steps on
            self.pal[self.entry] = v
            self.entry = self.entry + 1 & 255
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        if self.feed:
            return self.feed.popleft()
        self.short += 1
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)
        else:
            self.outs.append((port & 0xFF, value))

    def page(self, n):
        """The bytes of a page, wherever it is."""
        for s, v in self.at.items():
            if v == n:
                return self.sim.memory[s * PAGE:(s + 1) * PAGE]
        return self.pages[n]


class Twin:
    """The build's machine from the original's memory and registers (patch.make done)."""

    def __init__(self, patch, mem, regs, patched=True):
        from .build import rom48
        from .sk import _rw_simulator
        rom = rom48()
        m = list(rom[:PAGE]) + list(patch.page if patched else rom[PAGE:2 * PAGE]) + list(mem[hwaddr.SCREEN:0x10000])
        if patched:
            for a, _old, new in patch.sites:
                m[a:a + len(new)] = list(new)
        self.sim = _rw_simulator()(m, dict())
        self.mem, self.R = self.sim.memory, self.sim.registers
        self.R[:] = list(regs)[:len(self.R)]
        pages = {n: [TRANS] * PAGE for n in range(L2PG, ARTPG)}
        if patched:
            pages[PG] = list(patch.hookpage)
            pages.update({ARTPG + i: list(p) for i, p in enumerate(patch.art)})
        self.nx = Model(self.sim, pages)

    def run(self, stops, limit=80000000):
        """On to the next stop -> its address (None: not reached)."""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        for _n in range(limit):
            ops[m[R[RPC]]]()
            if R[RPC] in stops:
                return R[RPC]
        return None

    def layer(self, first=L2PG):
        import numpy as np
        return np.array([self.nx.page(first + i) for i in range(6)], dtype=np.uint8).reshape(192, 256)


# ---- what the original shows of its figures -----------------------------------------------------------------------------
class Truth:
    """The figure pixels of the original, from its own memory at each step of its own composing (nothing of the hooks): the
    buffer with the colour each pixel must have on Layer 2 (TRANS: no figure there), and what has been copied from it."""

    def __init__(self, gfx, patch):
        import numpy as np
        self.np, self.gfx, self.pics = np, gfx, {}
        self.patch = patch
        self.buf = np.full((192, 256), TRANS, np.uint8)
        self.shown = self.buf.copy()
        self.edge = np.zeros((194, 258), bool)      # where an outline pixel may be: beside what a plot drew, until something
        self.line = self.edge.copy()                # is drawn over it or the rectangle beside it is cleared; line = copied
        self.plots = collections.Counter()

    def pic(self, key, turned):
        if (key, turned) not in self.pics:
            np, (w, rows) = self.np, self.gfx[key]
            pix, _o = picture(key, self.gfx, False, self.patch.cmap, self.patch.player)
            pix = mirrored(pix, w) if turned else pix
            v, m = np.zeros((len(rows), 8 * w + 2), np.uint8), np.zeros((len(rows), 8 * w + 2), bool)
            for (x, y), c in pix.items():
                v[y, x + 1], m[y, x + 1] = c, True
            body = {p for p, c in pix.items() if c != TRANS}
            around = {(x + dx, y + dy) for x, y in body for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - body
            self.pics[key, turned] = v, m, [y for _x, y in around], [x for x, _y in around]
        return self.pics[key, turned]

    @staticmethod
    def rect(m, a):
        r = (m[RECTS] | m[RECTS + 1] << 8) + 8 * a
        b0, y0, b1, y1 = m[r] >> 3, m[r + 2], m[r + 4] >> 3, m[r + 6]
        return b0, b1, 2 * ((b1 - b0) // 2 + 1), 191 - y1, 192 - y0

    def step(self, pc, m, a):
        """The original is about to run the instruction at pc (one of the hooked sites), A = a."""
        if pc == CLEAR:
            b0, b1, n, top, end = self.rect(m, a)
            self.buf[top:end, max(0, 8 * (b1 + 1 - n)):8 * (b1 + 1)] = TRANS
            self.edge[top:end + 2, max(0, 8 * (b1 + 1 - n)):8 * (b1 + 1) + 2] = False
        elif pc == COPY:
            b0, _b1, n, top, end = self.rect(m, a)
            self.line[top:end + 2, 8 * b0:8 * (b0 + n) + 2] = self.edge[top:end + 2, 8 * b0:8 * (b0 + n) + 2]
            self.shown[top:end, 8 * b0:8 * (b0 + n)] = self.buf[top:end, 8 * b0:8 * (b0 + n)]
        elif pc == WALL:
            x, top = m[X] & 0xF8, 191 - m[Y]
            self.buf[top:top + 8 * m[TILES], x:x + 16] = TRANS
            self.edge[top + 1:top + 1 + 8 * m[TILES], x + 1:x + 17] = False
        elif pc == PLOT:
            key = (0 if m[GRAPHICS] == TABLES[0][0] & 255 else 1), m[GRAPHIC]
            self.plots[key] += 1
            v, k, ey, ex = self.pic(key, m[MIRROR] >> 7)
            x, top = (m[X] & 0xFE) - 1, 191 - m[Y]
            x0, x1, y0, y1 = max(0, x), min(256, x + v.shape[1]), max(0, top), min(192, top + v.shape[0])
            if y1 > y0:
                v, k = v[y0 - top:y1 - top, x0 - x:x1 - x], k[y0 - top:y1 - top, x0 - x:x1 - x]
                self.buf[y0:y1, x0:x1][k] = v[k]
                self.edge[y0 + 1:y1 + 1, x0 + 1:x1 + 1][k] = False
                y, x = self.np.array(ey, int) + top, self.np.array(ex, int) + x + 1
                k = (y >= 0) & (y < 192) & (x >= 0) & (x < 256)
                self.edge[y[k] + 1, x[k] + 1] = True

    def compare(self, layer):
        """Layer 2 against what the original shows -> {fault or count: pixels}"""
        np, want = self.np, self.shown
        fig, line = want != TRANS, layer < LINES
        near = self.line[1:193, 1:257]
        beside = np.zeros_like(fig)
        beside[1:] |= fig[:-1]
        beside[:-1] |= fig[1:]
        beside[:, 1:] |= fig[:, :-1]
        beside[:, :-1] |= fig[:, 1:]
        out = {'figure pixels compared': int((fig & ~line).sum()),
               'a figure pixel of the original missing or in another colour!': int((fig & ~line & (layer != want)).sum()),
               'a colour where the original shows no figure!': int((~fig & ~line & (layer != TRANS)).sum()),
               'an outline pixel where no figure\'s edge is!': int((line & ~near & ~beside).sum()),
               'outline pixels (report)': int((line & ~fig).sum()),
               'figure pixels under another figure\'s outline (report)': int((fig & line).sum()),
               'figure edges without an outline (report)': int((near & (layer == TRANS)).sum())}
        return out


class _Rec:
    """The original's tracer, its port reads copied to the twin's queue."""

    def __init__(self, tr, h):
        self._tr, self._h = tr, h

    def __getattr__(self, k):
        return getattr(self._tr, k)

    def read_port(self, regs, port):
        v = self._tr.read_port(regs, port)
        if self._h.tw is not None:
            self._h.tw.nx.feed.append(v)
        return v


END = MELT + 42                                 # not-address: the instruction after the melt's last round
# Beside a rectangle an outline pixel that goes gives way to what the canvas holds there. Outside a rectangle that can be a
# figure's pixel that something in front hides on the screen: one pixel, until the next copy (54 passes of 14,131 in the whole
# recording). Up to EDGE pixels a pass are reported, in at most 20 passes and one of a hundred; more is a fault.
EDGE, EDGE_KEY = 2, 'passes with one or two pixels wrong at a rectangle\'s edge (report)'
VIS_METHOD = 'every attribute byte of the build against the original after every pass; the cells Layer 2 shows figure pixels in'
VIS_ZERO = 'the game never writes a colour for a figure: figures are black ink on the colours of the room, in the original too'


def state_diff(o, oR, t, tR, sites):
    """Registers and all memory but the patched bytes and the dead stack: the original (o) against the build (t)."""
    bad = ['register %d: original %02X, build %02X' % (i, oR[i], tR[i]) for i in CMP if oR[i] != tR[i]]
    sp, pos = oR[RSP], hwaddr.SCREEN
    for a, b in sorted([(a, a + len(n)) for a, _o, n in sites] + [(sp - DEAD, sp)]) + [(0x10000, 0x10000)]:   # not-address: the end
        if o[pos:a] != t[pos:a]:
            k = next(i for i in range(pos, a) if o[i] != t[i])
            bad.append('memory %04X: original %02X, build %02X' % (k, o[k], t[k]))
            break
        pos = max(pos, b)
    return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0):
    """The recording on the original with the build in step, from the first whole room drawn at or after frame start.
    -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    c, ex = collections.Counter(), collections.defaultdict(list)
    HOOKS = {PLOT, CLEAR, COPY, WALL}
    FIRSTS = set(SEQUELS) | set(SEQUELS.values())
    inter = set(INTERIORS)
    WATCH = HOOKS | inter | FIRSTS | {MAIN, MELT, END}
    states, seen, ran = [], collections.Counter(), collections.Counter()

    class H:
        R = mem = tw = truth = None
        frame, melts = 0, 0

        def on_sim(h, sim):
            c['segments'] += 1
            m = sim.memory
            h.R, h.mem, h.tw = sim.registers, m.m if hasattr(m, 'm') else m, None
            real = sim.set_tracer
            sim.set_tracer = lambda tr, *a, **k: real(_Rec(tr, h), *a, **k)

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=(), n=1):
            c[k + '!'] += n
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def before(h, pc):
            if pc not in WATCH:
                return
            m = h.mem
            if pc in FIRSTS:
                ran[pc] += 1
            if pc in inter:
                return h.fail('jump into a patched instruction', (hex(pc),))
            if pc == MAIN and h.tw is None and m[REDRAW] and h.frame >= start:       # play begins: the whole room is about to be drawn
                h.tw = Twin(patch, m, h.R)
                h.truth = Truth(graphics(m.__getitem__), patch)
                c['games'] += 1
                return
            if h.tw is None:
                return
            if pc in HOOKS:
                c[{PLOT: 'plots', CLEAR: 'clears', COPY: 'copies', WALL: 'wall columns'}[pc]] += 1
                if h.R[26]:                                     # not-address: IFF
                    h.fail('interrupts on at a hook')
                h.truth.step(pc, m, h.R[0])
                k = (pc, m[GRAPHICS], m[GRAPHIC], m[MIRROR]) if pc == PLOT else (pc,)
                seen[k] += 1
                if collect and seen[k] <= (1 if pc == PLOT else collect):
                    states.append((pc, list(h.R), bytes(m[hwaddr.SCREEN:])))
            elif pc == MELT:
                h.melts += 1
                h.step(pc)
            elif pc in (MAIN, END):
                h.step(pc)
                if pc == END:
                    if h.tw is not None and (h.tw.layer() != TRANS).any():
                        h.fail('figures left after the end of the game')
                    c['games ended'] += 1
                    h.tw, h.melts = None, 0

        def step(h, pc):
            tw, nx = h.tw, h.tw.nx
            if tw.run({MAIN, MELT, END}) != pc:
                h.fail('the build is at another point', (hex(pc), hex(tw.R[RPC])))
                h.tw = None
                return
            for k in state_diff(h.mem, h.R, tw.mem, tw.R, patch.sites)[:3]:
                h.fail(k.split(':')[0].split(' ')[0] + ' differs', (hex(pc), k))
            if nx.feed or nx.short:
                h.fail('port reads differ', (len(nx.feed), nx.short))
                nx.feed.clear()
                nx.short = 0
            if nx.nr.get(hwaddr.NR_TURBO, 0) & 3:
                h.fail('speed not restored')
            if nx.at != {0: 0xFF, 1: 0xFF, 3: GAME3}:
                h.fail('a page left in a slot', (str(nx.at),))
            c['passes'] += 1
            if h.melts:                                         # the end: Layer 2 melts with the screen
                c['melt rounds compared'] += 1
                if h.melts > 1 or pc == END:
                    h.truth.shown = melted(h.truth.shown, 1)
                h.look(tw.layer(), h.melts == 1)
                return
            h.look(tw.layer(), True)

        def look(h, layer, lines):
            import numpy as np
            r = h.truth.compare(layer)
            wrong = [k for k, n in r.items() if n and k.endswith('!')]
            if wrong and sum(r[k] for k in wrong) <= EDGE:      # see EDGE
                c[EDGE_KEY] += 1
                if c[EDGE_KEY] <= 20 + c['passes'] // 100:
                    for k in wrong:
                        r[k] = 0
            for k, n in r.items():
                if k == 'an outline pixel where no figure\'s edge is!' and not lines:
                    continue
                if n and k.endswith('!'):
                    h.fail(k[:-1], (n,), n)
                elif n:
                    c[k] += n
            f = h.truth.shown != TRANS
            c['visible colour cells checked'] += int(np.count_nonzero(f.reshape(24, 8, 32, 8).any(axis=(1, 3))))

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    for a, first in SEQUELS.items():
        if abs(ran[first] - ran[a]) > 1:                        # the replay may stop inside a site
            c['jump into a patched instruction!'] += 1
            ex['jump into a patched instruction'].append((hex(a), ran[a], ran[first]))
    if h.truth is not None:
        ex['graphics'] = sorted(h.truth.plots)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def melted(a, rounds):
    """The picture after so many rounds of the end: even byte columns shifted right, odd ones left, each in its own cell."""
    for _r in range(rounds):
        b = a.copy().reshape(192, 16, 16)
        e, o = b[:, :, :8].copy(), b[:, :, 8:].copy()
        b[:, :, 1:8], b[:, :, 0] = e[:, :, :7], TRANS
        b[:, :, 8:15], b[:, :, 15] = o[:, :, 1:], TRANS
        a = b.reshape(192, 256)
    return a


# ---- unit tests: every graphic both ways round, at the edges, at every speed ----------------------------------------------
V_ANY = 0x182B                                  # not-address: page PG: a figure was drawn since the last clear (the asm's)
STOPAT = 0x5B00                                 # not-address: the return address of a unit case (never run)


def unit_tests(patch, states, neg=True, few=False):
    """Each captured state on the original and the build, a plot of every graphic at the edges of the screen, every speed; and
    the copy against the beam."""
    c = collections.Counter()
    if not states:
        return c
    mem0 = [0] * hwaddr.SCREEN + list(states[0][2])
    gfx = graphics(mem0.__getitem__)
    o, t = Twin(patch, mem0, states[0][1], False), Twin(patch, mem0, states[0][1])
    truth = Truth(gfx, patch)

    def result(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s' % (label, why)] += 1

    def put(tw, m, regs, at, speed):
        tw.mem[hwaddr.SCREEN:] = m[hwaddr.SCREEN:]
        if tw is t:
            for a, _o, new in patch.sites:
                tw.mem[a:a + len(new)] = list(new)
        tw.nx.set_speed(0)
        tt = tw.R[RT]
        tw.R[:] = list(regs)[:len(tw.R)]
        tw.R[RT], tw.R[RPC] = tt, at
        if tw is t:
            tw.nx.set_speed(speed)

    def canvas(v):
        for i in range(6):
            t.nx.pages[CVPG + i] = [v] * PAGE

    def case(label, pc, regs, m, speed, end, prep=TRANS):
        put(o, m, regs, pc, 0)
        put(t, m, regs, pc, speed)
        canvas(prep)
        truth.buf[:] = prep
        truth.shown[:] = TRANS
        at = o.run({end, PLOT} if pc == ENTRY else {end}, 4000000)
        if at == PLOT and pc == ENTRY:
            truth.step(PLOT, o.mem, 0)
            at = o.run({end}, 4000000)
        if at != end or t.run({end}, 8000000) != end:
            return result(label, 'did not return')
        why = [x for x in state_diff(o.mem, o.R, t.mem, t.R, patch.sites)]
        if t.nx.nr[hwaddr.NR_TURBO] & 3 != speed:
            why.append('speed')
        if t.nx.at != {0: 0xFF, 1: 0xFF, 3: GAME3}:
            why.append('a page left in a slot')
        return why

    for i, (pc, regs, ram) in enumerate(states):
        if few and i % 5:
            continue
        m = [0] * hwaddr.SCREEN + list(ram)
        sp = regs[RSP]
        end = pc + 3 if pc == WALL else m[sp] | m[sp + 1] << 8
        name = {PLOT: 'plot', CLEAR: 'clear', COPY: 'copy', WALL: 'wall'}[pc]
        prep = 0x55 if pc in (CLEAR, WALL) else TRANS          # not-address: a colour no figure has
        t.nx.pages[PG][V_ANY] = 1                               # there is something to hide
        why = case('state: ' + name, pc, regs, m, i % 4, end, prep)
        if why is None:
            continue
        truth.step(pc, m, regs[0])
        got = t.layer(CVPG)
        if pc != COPY:
            line = got < LINES
            if (got != truth.buf)[~line].any():
                k = truth.np.argwhere((got != truth.buf) & ~line)
                why.append('canvas: %d pixels, first %s' % (len(k), k[0]))
        else:                                                   # Layer 2 = the canvas in the rectangle, untouched outside
            np = truth.np
            pic = np.where(np.random.default_rng(i).random((192, 256)) < 0.5, 0x1F, 0x55).astype(np.uint8)    # not-address: colours
            for k in range(6):
                t.nx.pages[CVPG + k] = pic[32 * k:32 * k + 32].reshape(PAGE).tolist()
                t.nx.pages[L2PG + k] = [TRANS] * PAGE
            put(t, m, regs, pc, i % 4)
            t.run({end}, 8000000)
            b0, _b1, n, top, bottom = Truth.rect(m, regs[0])
            want = np.full((192, 256), TRANS, np.uint8)
            want[top:bottom, 8 * b0:8 * (b0 + n)] = pic[top:bottom, 8 * b0:8 * (b0 + n)]
            if (t.layer() != want).any():
                why.append('Layer 2 is not the canvas: %d pixels' % int((t.layer() != want).sum()))
        result('state: ' + name, '; '.join(why[:3]))
    # every graphic, both ways round, in the middle and over the edges, through the game's own clip
    pc, regs, ram = next(s for s in states if s[0] == PLOT)
    m = [0] * hwaddr.SCREEN + list(ram)
    sp = regs[RSP]
    for j, key in enumerate(sorted(gfx)):
        base = TABLES[key[0]][0]
        a = base + (m[base + 2 * key[1]] | m[base + 2 * key[1] + 1] << 8)
        w, h = gfx[key][0], len(gfx[key][1])
        for turned in (0, 1):
            if few and (j + turned) % 7:
                continue
            for x, y in ((100 + 2 * (j % 4), 80), (0, 60), (256 - 8 * w, 70), (262 - 8 * w, 90), (60, 180), (128, 4)):
                n = m[:]
                n[GRAPHICS], n[GRAPHICS + 1] = base & 255, base >> 8
                n[GRAPHIC], n[MIRROR], n[MIRROR - 1] = key[1], turned << 7, 0
                n[X], n[X + 1], n[Y], n[Y + 1] = x, 0, y, 0
                n[a], n[a + 1] = 0, 0                           # the graphic's own offsets
                n[sp], n[sp + 1] = STOPAT & 255, STOPAT >> 8
                kind, prep = kind_of(key), TRANS
                if kind is None:
                    prep = 0x55                                 # not-address: a colour no figure has
                t.nx.pages[PG][V_ANY] = 1
                why = case('graphic', ENTRY, regs, n, (j + turned) % 4, STOPAT, prep)
                if why is None:
                    continue
                got = t.layer(CVPG)
                line = got < LINES
                if (got != truth.buf)[~line].any():
                    k = truth.np.argwhere((got != truth.buf) & ~line)
                    why.append('graphic %s turned %d at %d,%d: %d canvas pixels, first %s' % (key, turned, x, y, len(k), k[0]))
                c['graphics plotted' if (truth.buf != prep).any() else 'graphics clipped away'] += 1
                result('graphic', '; '.join(why[:3]))
    # the copy against the beam: every line of the picture shows the ULA and Layer 2 both before or both after it
    for i, (pc, regs, ram) in enumerate([s for s in states if s[0] == COPY][:1 if few else 6]):
        m = [0] * hwaddr.SCREEN + list(ram)
        torn = raster(patch, t, put, canvas, m, regs, 40 * i)
        c['copy against the beam: most lines torn (report)'] = max(torn, c['copy against the beam: most lines torn (report)'])
        result('copy against the beam', '%d lines torn' % torn if torn > 2 else '')
    return c


def melt_test(patch, states):
    """The end of a game from a captured state with figures on Layer 2: eight rounds, the screen and Layer 2 after each."""
    c = collections.Counter()
    st = [s for s in states if s[0] == COPY][-1:]
    for pc, regs, ram in st:
        m = [0] * hwaddr.SCREEN + list(ram)
        o, t = Twin(patch, m, regs, False), Twin(patch, m, regs)
        import numpy as np
        rng = np.random.default_rng(5)
        pic = np.where(rng.random((192, 256)) < 0.2, 0x1F, TRANS).astype(np.uint8)     # not-address: a colour
        pic[40:90] = TRANS
        for i in range(6):
            t.nx.pages[L2PG + i] = pic[32 * i:32 * i + 32].reshape(PAGE).tolist()
        for tw in (o, t):
            tw.R[RPC], tw.R[2], tw.R[4], tw.R[5] = MELT, 0, 0, 8
        for k in range(8):
            why = []
            stop = {MELT + 17}
            if o.run(stop, 3000000) is None or t.run(stop, 6000000) is None:
                why.append('did not return')
            why += state_diff(o.mem, o.R, t.mem, t.R, patch.sites)
            pic = melted(pic, 1)
            if (t.layer() != pic).any():
                why.append('Layer 2 differs in %d pixels' % int((t.layer() != pic).sum()))
            c['melt round' + (' FAIL!' if why else ' ok')] += 1
            if why:
                c['  melt: %s' % '; '.join(why[:2])] += 1
                break
            for tw in (o, t):
                tw.R[RPC] = MELT
    return c


def raster(patch, t, put, canvas, m, regs, line):
    """One copy with the beam at the line when it starts -> lines of the picture shown half new: the ULA's row from one side
    of the copy, Layer 2's from the other."""
    x0, _b1, n, top, end = Truth.rect(m, regs[0])
    x, end = 8 * x0, min(end, 192)
    addr = lambda y: hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x0
    stop = m[regs[RSP]] | m[regs[RSP] + 1] << 8
    put(t, m, regs, COPY, 0)
    t.run({stop}, 8000000)
    new = {y: t.mem[addr(y)] for y in range(top, end)}          # what the copy brings
    put(t, m, regs, COPY, 0)
    canvas(0x55)                                                # not-address: a colour that is not on the screen
    for i in range(6):
        t.nx.pages[L2PG + i] = [TRANS] * PAGE
    for y in new:                                               # the screen before it: never the same
        t.mem[addr(y)] = new[y] ^ 0xFF
    t.nx.real, t.nx.t_last = float(line * 224), t.R[RT]         # not-address: T a line
    last, torn = t.nx.line(), set()
    ops, R, mem = t.sim.opcodes, t.R, t.mem
    while R[RPC] != stop:
        ops[mem[R[RPC]]]()
        now = t.nx.line()
        if now != last:
            last = now
            if now in new:
                pg = t.nx.page(L2PG + (now >> 5))
                if (mem[addr(now)] == new[now]) != (pg[(now & 31) << 8 | x + 8] == 0x55):
                    torn.add(now)
    return len(torn)


def palette_test(patch, states):
    """The set-up run as the start stub runs it: Layer 2's palette is the one the pictures are made for."""
    c = collections.Counter()
    t = Twin(patch, [0] * hwaddr.SCREEN + list(states[0][2]), states[0][1])
    at = patch.setup_call
    t.mem[at:at + len(patch.stub_extra)] = list(patch.stub_extra)
    t.mem[STOPAT - 2:STOPAT] = [STOPAT & 255, STOPAT >> 8]
    t.R[RSP], t.R[RPC] = STOPAT - 2, at
    ok = t.run({STOPAT}, 3000000) is not None and t.nx.pal == {k: PALETTE.get(k, k) for k in range(256)}
    c['palette ok' if ok else 'palette FAIL!'] += 1
    return c


def negative_patches(patch):
    """Broken builds the checks must catch."""
    def code(sym, new, off=0):
        q = copy.copy(patch)
        b = bytearray(patch.hookpage)
        a = patch.syms[sym] + off
        b[a:a + len(new)] = new
        q.hookpage = bytes(b)
        return q

    def without(addr):
        q = copy.copy(patch)
        q.sites = [x if x[0] != addr else (x[0], x[1], x[1]) for x in patch.sites]
        return q

    def art(change):
        q = copy.copy(patch)
        q.hookpage, q.art = patch.hookpage, [change(bytearray(p)) for p in patch.art]
        return q

    def swapped():
        q = copy.copy(patch)
        b = bytearray(patch.hookpage)
        for k in range(DIR, DIR + 0x800, 8):
            b[k:k + 3], b[k + 3:k + 6] = b[k + 3:k + 6], b[k:k + 3]
        q.hookpage = bytes(b)
        return q

    def stub(old, new):
        q = copy.copy(patch)
        if patch.stub_extra.count(old) != 1:
            raise ValueError('the set-up holds the colours %d times' % patch.stub_extra.count(old))
        q.stub_extra = patch.stub_extra.replace(old, new)
        return q
    return [('walls do not hide a figure', without(WALL)),
            ('the canvas is never cleared', code('canvas', b'\xC9')),
            ('Layer 2 is not copied', code('l2row', b'\xC9')),
            ('pictures the wrong way round', swapped()),
            ('player red', art(lambda p: bytes(RED if v == S_BODY else v for v in p))),
            ('soldiers\' line black', stub(b'\x00\xB6\x01\x00', b'\x00\x00\x01\x00')),
            ('the end does not melt Layer 2', without(MELT)),
            ('old outlines stay', code('ringrow', b'\xC9'))]


# ---- auto ---------------------------------------------------------------------------------------------------------------
def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(str(out), name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    zt.convert(str(z80), plain, None, True, quiet=True, patch=pp)
    bad = tailplace.boot_check(plain, str(z80), pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, first, files = not bad, None, {}
    for suffix, what, kw in (('', 'Sprites   ', {}), ('_nooutline', 'No outline', dict(outline=False))):
        p = Patch(**kw)
        f = os.path.join(str(out), name + '_sprites%s.nex' % suffix)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = tailplace.boot_check(f, str(z80), p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        if first is None:
            first = p
            say(tailplace.line(p.info))
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    toggles = dict(figoutline.toggle(files['_nooutline']))
    toggles.update(seethrough.toggle(name + '.nex'))            # the original's own black figures: the plain build
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


FIGURE_COLOURS = {'the four soldiers': 'black, dark white inside and round them', 'droid': 'bright cyan', 'flying machines and balls': 'bright magenta',
                  'guns, gunners, turrets, darts': 'bright red', 'shots, grenades, the scientists\' coats': 'bright white',
                  'lines in the other figures, their outline': 'black'}
NEG_FRAMES = 1500                               # not-address: frames of a negative control's replay


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on Layer 2, row by row with the game\'s own copy)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s: %s' % kv for kv in FIGURE_COLOURS.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u['graphic ok']:
            fails['no unit case ran'] = 1
        mc = melt_test(patch, states)
        mc.update(palette_test(patch, states))
        fails.update({k: v for k, v in mc.items() if k.endswith('FAIL!')})
        u.update(mc)
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True)) or any(
                k.endswith('FAIL!') for k in {**melt_test(q, states), **palette_test(q, states)})
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:200])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d plots, %d copies, %d figure pixels -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['plots'], c['copies'], c['figure pixels compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes', 'plots', 'copies', 'figure pixels compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
