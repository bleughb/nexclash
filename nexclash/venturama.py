"""Venturama (Your Sinclair, 1992, 48K) - engine 'venturama': the player, the creatures and the raft as hardware sprites that
glide from cell to cell. Facts and design: games/venturama.md; hooks: asm/venturama_hooks.asm; the game's places:
docs/sites/venturama.json (no address stands here).

The game (compiled BASIC) prints its figures as characters, a whole cell a step. In the build the ROM prints the same characters
from a font of zeros: the same time, the same colours (the game reads them back), empty cells. A sprite shows each figure; once a
frame, above the picture, the interrupt moves it on towards the place the game gave it last. Where a cell's colour hides the
player in the original, the same cell is cut out of his sprite.

verify() runs two whole games in step (Duo): the original on the recording, and the build with its real hooks on a model of the
Next, fed with the original's port reads and interrupts. At every hook all registers and all memory are compared, once a pass the
whole screen (it may differ only in cells that hold a figure in the original and nothing in the build), and after every
interrupt every sprite on show: its way, its pixels, its colour, and at rest the original's own pixels.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

NAME = 'venturama'
T = sitetable.load(NAME)
S = T.site
L = lambda n: S('local.' + n)
PRINTS = tuple(L('%s.cell.%s' % (w, n)) for w in ('player', 'piece') for n in ('one', 'two', 'three', 'four'))
PIECE_ONE, PIECE_FOUR = PRINTS[4], PRINTS[7]
DONE, RAFTS = L('player.done'), (L('raft.one'), L('raft.two'))
RIDES, DARK, FADE = (L('lift.ride'), L('balloon.ride')), L('room.dark'), L('fade.step')
PAGES = tuple(L('page.' + n) for n in ('over', 'time', 'won', 'title', 'play'))
TAMED = (L('plant.tamed'), L('beast.tamed'))
PASS, WINDOW, SCROLL = S('main.loop'), L('window.entry'), L('scroll.entry')
PICTURE, ROW, COLUMN, PIECE, RAFT_COLUMN = L('picture'), L('player.row'), L('player.column'), L('piece.number'), L('raft.column')
FONTS = (L('font.player'), L('font.one'), L('font.two'))
SCREEN, ATTR = hwaddr.SCREEN, hwaddr.ATTR
SCREEN_END = ATTR + hwaddr.ATTR_SIZE
CHARS, DF_CC, ATTR_T = hwaddr.CHARS, L('sys.place'), hwaddr.ATTR_T
ISR, ISR_ON = 0x0038, 0x003D                         # not-address: the ROM's interrupt handler, and past its patched bytes
ROM_ORG, PAGE = 0x386E, 0x2000                       # not-address: the alt ROM image's free area, an 8K page
ALT_PAGE, HOOK_PAGE, PAT_PAGE, LOW_PAGE = 24, 25, 26, 27     # not-address: Next pages: alt ROM image, hooks, patterns, the ROM's lower half
SLOT3, HOME3 = 0x6000, 11                            # not-address: memory slot 3 and the game's own page there
FIRST = 0x20                                         # not-address: a set's first character
COUNTS = (17, 16, 16)                                # pictures of a set: the player's, two of the creatures
RAFT_ROW, RAFT_FIRST = 13, 0x78                      # not-address: its row and first character
RAFT_CELLS = ((0, 1, 1, 2, 3), (4, 5, 5, 6, 7))      # its five cells, two pictures
NPIC = sum(COUNTS)                                   # the raft's six patterns follow
GFX_MD5 = 'b3087797d15788aa7e75fb81ad3e02ef'                                 # graphics()
LINES = 128                                          # not-address: the room's lines; the sprites are clipped to them
PIECES, RAFT, PLAYER, NENT = 5, 5, 6, 7              # the hooks' records
SPRITE = {**{i: (3 + i, 1) for i in range(5)}, RAFT: (0, 3), PLAYER: (8, 1)}      # record -> first sprite, how many
WAIT = 3                                             # interrupts the first half of a creature waits for the second
GLIDE = 7                                            # frames a step takes
ISR_T = 60 * 224                                     # not-address: T from the interrupt to the picture's first line, less a reserve
CMP = hooklib.CMP_R                                  # every register, R, A' and F' too
STORE = (0x5BE0, 0x5BE4)                             # not-address: the scroller keeps the line that leaves the shaft there and never puts it back
DEAD = 96                                            # not-address: dead stack below SP at the compare points
KINDS = ('player', 'raft', 'creature')
VIS_METHOD = ('once a pass: every cell of the build\'s screen that differs from the original\'s, its pixels (0 left in the cells the '
              'original prints a figure in)')
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True,
                note='Key picture:row, two nibble bytes a row: pictures 0-16 the player, 17-32 the creatures of the first set '
                     '(0-2 the snake\'s tail, body and head, 3-7 the plants, 8-11 the two halves of a creature no recording shows, '
                     '12-15 the butterfly), 33-48 the second set (33-40 the spider\'s halves, 41-48 the crab\'s), 49-54 the raft\'s six '
                     'tiles. Nibbles index the 16 colours.')
scenery_map = scenerypaint.ula_map


def is_venturama(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------------------------

def graphics(peek):
    """The 49 pictures of 16 x 16 and the raft's six tiles (the third half empty): [16 rows of 16 bits]."""
    out = []
    for font, n in zip(FONTS, COUNTS):
        for p in range(n):
            c = font + 8 * (FIRST + 4 * p)
            out.append(tuple(peek(c + 16 * (y >> 3) + (y & 7)) << 8 | peek(c + 16 * (y >> 3) + 8 + (y & 7)) for y in range(16)))
    c = L('font.raft') + 8 * RAFT_FIRST
    for cells in RAFT_CELLS:
        rows = [sum(peek(c + 8 * k + y) << 40 - 8 * i for i, k in enumerate(cells)) for y in range(8)] + [0] * 8
        out += [tuple(r >> 32 - 16 * t & 0xFFFF for r in rows) for t in range(3)]
    return out


def _digest(pics):
    return hashlib.md5(repr([tuple(p) for p in pics]).encode()).hexdigest()


def _checked(peek):
    pics = graphics(peek)
    if _digest(pics) != GFX_MD5:
        raise ValueError('the figures\' pictures are not the expected ones: %s' % _digest(pics))
    return pics


def _set(rows, w=16):
    return {(x, y) for y, v in enumerate(rows) for x in range(w) if v >> (w - 1 - x) & 1}


def _black(ink, w, h, outline):
    """What is black: paper the ink closes in, and the outline of 1 pixel, up / down / left / right. Both inside the figure's own
    cells: the original leaves the scenery beside them whole."""
    out, todo = set(), [(-1, -1)]
    while todo:
        p = todo.pop()
        if p in out or p in ink or not (-1 <= p[0] <= w and -1 <= p[1] <= h):
            continue
        out.add(p)
        todo += [(p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)]
    inside = {(x, y) for x in range(w) for y in range(h)} - out - ink
    ring = {p for p in figoutline.outline(ink | inside) if 0 <= p[0] < w and 0 <= p[1] < h} if outline else set()
    return inside | ring


def art(pics, outline=True):
    """[(ink pixels, black pixels)] of the 55 patterns."""
    out = [(_set(p), _black(_set(p), 16, 16, outline)) for p in pics[:NPIC]]
    for k in range(NPIC, len(pics), 3):
        ink = {(x + 16 * t, y) for t in range(3) for x, y in _set(pics[k + t])}
        black = _black(ink, 40, 8, outline)                  # not-address: five cells
        out += [tuple({(x - 16 * t, y) for x, y in q if x >> 4 == t} for q in (ink, black)) for t in range(3)]
    return out


def pattern_data(pics, outline=True, cmap=None):
    """55 patterns of 4 bits a pixel: 1 = the figure's colour, 2 = black."""
    ent, out = rc.entries(cmap or {}), bytearray()
    for i, (ink, black) in enumerate(art(pics, outline)):
        val = {p: 2 for p in black}
        for x, y in ink:
            v, e = 1, ent.get('%d:%d:%d' % (i, y, x >> 3))
            if e and e[0] == (pics[i][y] >> 8 - 8 * (x >> 3) & 255):
                v = e[2][x & 7] or 1
                if len(e) > 3 and e[3] & (0x80 >> (x & 7)):
                    v = 0
            val[(x, y)] = v
        for y in range(16):
            for x in range(0, 16, 2):
                out.append(val.get((x, y), 0) << 4 | val.get((x + 1, y), 0))
    return bytes(out)


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Venturama figures -> hardware sprites that glide (alt ROM stubs, one hook page)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, outline=True, glide=True, cmap=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.outline, self.glide = outline, glide
        self.cmap = cmap if cmap is not None else _load_map(rc.build_colours_path(COLOURS))
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (ROM_ORG, self.regblock + 20)
        page, low = bytearray(rom48()[PAGE:hwaddr.BANK_SIZE]), bytearray(rom48()[:PAGE])
        font, end = self.syms['FONT0'] - PAGE, 0x3D00 - PAGE         # not-address: the ROM's free bytes end there
        if any(b != 0xFF for b in page[ROM_ORG - PAGE:end]):
            raise ValueError('the alt ROM hook range is not free ($FF) in the 48K ROM')
        page[ROM_ORG - PAGE:self.regblock - PAGE] = self.rom_code
        page[font:end] = bytes(end - font)
        old = bytes(low[ISR:ISR_ON])
        if old != b'\xF5\xE5\x2A\x78\x5C':                           # PUSH AF / PUSH HL / LD HL,(FRAMES)
            raise ValueError('not Sinclair\'s 48K ROM')
        low[ISR:ISR + 3] = b'\xC3' + self.syms['e_isr'].to_bytes(2, 'little')
        self.page, self.altrom_low = bytes(page), (LOW_PAGE, bytes(low))
        code = bytearray(bytes.fromhex(h['page']))
        code[self.syms['v_glide'] - SLOT3] = int(glide)
        self.hook_page = bytes(code)
        to = lambda e: b'\xCD' + self.syms[e].to_bytes(2, 'little')
        names = {**{a: 'e_print' for a in PRINTS}, PIECE_ONE: 'e_mon', DONE: 'e_ply', DARK: 'e_clear', FADE: 'e_fade',
                 **{a: 'e_raft' for a in RAFTS}, **{a: 'e_gone' for a in TAMED}, **{a: 'e_page' for a in PAGES}, **{a: 'e_lift' for a in RIDES}}
        by = {T.site(s['name']): s['name'] for s in T.data['sites'] if s.get('kind', 'code') == 'code'}
        self.sites = [(a, T.expected(by[a])[:3], to(e)) for a, e in sorted(names.items())]
        self.extra_banks = {}

    def patterns(self, pics):
        return pattern_data(pics, self.outline, self.cmap)

    def hooks_with(self, pats):
        """The hooks' page: code, then the player's patterns once more, to cut cells out of."""
        at = self.syms['plpat'] - SLOT3
        return (self.hook_page.ljust(at, b'\0') + pats[:COUNTS[0] * 128]).ljust(PAGE, b'\0')

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Venturama patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Venturama dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        pats = self.patterns(_checked(View.memory.__getitem__))
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place, self.altrom = None, (ROM_ORG, self.regblock + 20)
        tailplace.place(self, snap, keep_printer_buffer=True)        # the scroller reads 0x5B41 and 0x5B42 before it writes them
        if self.altrom[1] > self.syms['FONT0']:
            raise ValueError('the start-up tail\'s copy reaches the empty characters')
        self.altrom = (ROM_ORG, 0x3D00)              # not-address: the empty characters too
        self.extra_banks = {ALT_PAGE // 2: self.page + self.hooks_with(pats),
                            PAT_PAGE // 2: pats.ljust(PAGE, b'\0') + self.altrom_low[1]}


def _load_map(path):
    from . import coloursheet as cs
    return cs.load(path) if os.path.exists(path) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which graphics they belong to."""
    return dict(schema=1, game=NAME, engine=NAME, keys='picture:row:byte v1', geometry=None, inputs={'graphics': _digest(graphics(peek))})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the patterns change (the game keeps its own pictures)."""
    banks = rc.banks(nex)
    k, h, p = PAT_PAGE // 2, ALT_PAGE // 2, Patch(cmap={})
    at = ROM_ORG - PAGE
    if k not in banks or banks.get(h, b'')[at:at + len(p.rom_code)] != p.rom_code:
        raise ValueError('not a Venturama sprite build')
    pics = _checked(rc.nex_peek(nex))
    ring = lambda d: sum((b & 15 == 2) + (b >> 4 == 2) for b in d)
    n = len(pattern_data(pics))
    pats = pattern_data(pics, ring(banks[k][:n]) == ring(pattern_data(pics, True)), cmap)
    pl = PAGE + p.syms['plpat'] - SLOT3
    m = COUNTS[0] * 128
    out, changed = rc.splice(nex, {k: pats + banks[k][n:], h: banks[h][:pl] + pats[:m] + banks[h][pl + m:]})
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# The two machines
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it: pages in slot 3 as swaps, sprites, the clock."""

    def __init__(self, sim, pages, **kw):
        self.pages, self.at, self.home, self.pal = pages, HOME3, None, {}
        self.clip = [0, 255, 0, 191]
        hooklib.NextModel.__init__(self, sim, **kw)
        self.nr[0x53] = HOME3

    def nextreg(self, reg, v):
        if reg == 0x53 and v != self.at:
            m = self.sim.memory
            if self.at == HOME3:
                self.home = bytes(m[SLOT3:SLOT3 + PAGE])
            else:
                self.pages[self.at] = bytes(m[SLOT3:SLOT3 + PAGE])
            m[SLOT3:SLOT3 + PAGE] = self.home if v == HOME3 else self.pages[v]
            self.at = v
        elif reg == 0x19:
            self.clip = (self.clip + [v])[-4:]       # the build writes all four, from index 0
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        hooklib.NextModel.nextreg(self, reg, v)

    def _attr(self, n, k, v):
        was, old = self.attrs[n][3] & 0x80, self.attrs[n][k]
        hooklib.NextModel._attr(self, n, k, v)
        on = self.attrs[n][3] & 0x80
        if was and v != old and on:
            self.c['changed on show'] += 1
        if was != on:
            self.flip(n, bool(on))

    def flip(self, n, on):
        pass

    def write_port(self, regs, port, value, *x):
        if port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def record(self, k):
        """The hooks' record k while the game's own page is in: (on, x, y, goal x, goal y, frames left, age, pattern, palette)."""
        p = self.pages[HOOK_PAGE][16 * k:16 * k + 9]
        return tuple(p)

    def sprite(self, n):
        """{(x, y): (palette offset, value)} of hardware sprite n on the 256 x 192 screen."""
        a, out = self.attrs[n], {}
        if not a[3] & 0x80:
            return out
        if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 0x0E or a[4] & 0x3F:
            raise ValueError('not a plain 4-bit sprite: %s' % a)
        x0, y0, base = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        for y in range(16):
            row = self.pattern[base + 8 * y:base + 8 * y + 8]
            if any(row):
                for x in range(16):
                    v = row[x >> 1] & 15 if x & 1 else row[x >> 1] >> 4
                    px, py = x0 + x, y0 + y
                    if v and self.clip[0] <= px <= self.clip[1] and self.clip[2] <= py <= self.clip[3]:
                        out[(px, py)] = (a[2] >> 4, v)
        return out

    def figure(self, k):
        out, (first, n) = {}, SPRITE[k]
        for i in range(first, first + n):
            out.update(self.sprite(i))
        return out


class Stop(Exception):
    pass


class Tape:
    """Port reads of one game, from a queue."""

    def __init__(self, log=None):
        self.queue, self.log, self.short, self.held = collections.deque(), log, 0, None

    def read_port(self, regs, port):
        if self.held is not None:                            # a scene's keys
            v = 0xFF
            if port & 1 == 0:
                from .simrun import ROWS
                for hi, keys in ROWS.items():
                    if (port >> 8) & (hi ^ 0xFF) == 0:
                        for i, k in enumerate(keys):
                            if k in self.held:
                                v &= ~(1 << i)
        elif self.queue:
            v = self.queue.popleft()
        else:
            self.short += 1
            v = 0xFF
        if self.log is not None:
            self.log.append(v)
        return v

    def write_port(self, *a):
        pass


# a hook's section: from its site to where the original's displaced instructions are done
SECTION = {**{a: 'player cells' for a in PRINTS[:4]}, **{a: 'creature cells' for a in PRINTS[4:]}, DONE: 'player shown',
           **{a: 'raft shown' for a in RAFTS}, **{a: 'lines of a ride' for a in RIDES}, DARK: 'rooms cleared', FADE: 'steps of a fade',
           **{a: 'creatures tamed' for a in TAMED}, **{a: 'pages cleared' for a in PAGES},
           ISR: 'interrupts'}
EXITS = {a: ISR_ON if a == ISR else a + 3 for a in SECTION}          # not-address: a CALL or LD HL,nn is 3 bytes
MARKS = frozenset(EXITS) | {PASS}
PC, SP, TS, IFF = 24, 12, 25, 26                     # not-address: indices into a simulator's registers


def _line(y):
    return SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


SLOW = 6                                             # frames in a row a cell may show something else: the game's own wiping and printing
DIM = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)          # not-address: the Spectrum's colours, RRRGGGBB, dark and bright
BRIGHT = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: the same


def hue(ink, bright):
    return (BRIGHT if bright else DIM)[ink]


def hides(a):
    """A cell of this colour is not printed with the player in it (the original's own test)."""
    return a >= 64 and a != 71                       # not-address: colours


def hiding(x, y, attrs):
    """The cells under the player's sprite that hide him."""
    return {(cx, cy) for cx in range(x >> 3, (x + 23) >> 3) for cy in range(max(0, y >> 3), (y + 23) >> 3)
            if cx < 32 and cy < LINES >> 3 and hides(attrs[32 * cy + cx])}


def shown_player(pic, x, y, cut):
    """{pixel: value} of the player's sprite at x, y: his picture less the cells that hide him."""
    out = {}
    for v, s in zip((1, 2), pic):
        for u, w in s:
            px, py = x + u, y + w
            if 0 <= px < 256 and 0 <= py < LINES and (px >> 3, py >> 3) not in cut:
                out[(px, py)] = v
    return out


class Duo:
    """The original and the build in step. The original runs a frame of a recording (fetches and port reads); the build runs the
    same fetches with the same reads and interrupts between the hooks, and its real hook code at each site. An interrupt the
    original takes inside a displaced piece comes to the build at that piece's end."""

    def __init__(self, patch, mem, regs, pics, c=None, ex=None):
        from skoolkit import CSimulator
        from .build import rom48
        from .sk import rw_simulator
        if CSimulator is None:
            raise RuntimeError('SkoolKit\'s compiled simulator is needed for this verify')
        self.patch = patch
        self.c = collections.Counter() if c is None else c
        self.ex = collections.defaultdict(list) if ex is None else ex
        self.art, self.pics = art(pics, patch.outline), pics
        rom, ram = rom48(), bytes(mem[SCREEN:0x10000])
        self.o = CSimulator(bytearray(rom) + ram, config={'int_active': 0})
        self.b = CSimulator(bytearray(patch.altrom_low[1] + patch.page) + ram, config={'int_active': 0})
        self.om, self.bm, self.oR, self.bR = self.o.memory, self.b.memory, self.o.registers, self.b.registers
        for a, _old, new in patch.sites:
            self.bm[a:a + len(new)] = new
        for i, v in enumerate(regs):
            self.oR[i] = self.bR[i] = v
        self.reads = []
        self.ot, self.bt = Tape(self.reads), Tape()
        self.o.set_tracer(self.ot)
        self.b.set_tracer(self.bt)
        self.py = rw_simulator()(self.bm, {}, config={'int_active': 0})
        pats = patch.patterns(pics)
        self.nx = Model(self.py, {HOOK_PAGE: patch.hooks_with(pats), PAT_PAGE: pats.ljust(PAGE, b'\0')})
        self.skip = sorted([(SCREEN, SCREEN_END), STORE] + [(a, a + len(n)) for a, _o, n in patch.sites])
        self.frame, self.site, self.late, self.lost, self.n = 0, None, 0, False, 0
        self.wait, self.half, self.memo, self.late_cells, self.force = 0, None, {}, {}, None
        self.watch, self.hands, self.over, self.clock, self.clock_was, self.seen_t, self.flipping = True, True, {}, 0, 0, self.bR[TS], None
        self.nx.flip = self.flip
        self.keep, self.speeds = None, False                 # verify(collect=...): states at the player's last cell
        self.figs, self.cells, self.hold, self.ride, self.was = {}, 0, None, False, {}
        self.setup()

    def setup(self):
        """The build's own start-up code, on the model."""
        from . import z80n
        p, R, m, nx = self.patch, self.py.registers, self.bm, self.nx
        keep, at, top = bytes(m), p.setup_call, 0xE000               # not-address: memory slot 7

        def nextreg(reg, v):
            if reg == 0x57 and v in nx.pages:
                m[top:] = nx.pages[v]
            nx.nextreg(reg, v)
        z80n.install(self.py, nextreg)
        m[at:at + len(p.stub_extra)] = p.stub_extra
        R[SP], R[PC] = 0xBFF0, at                    # not-address: a stack outside the code
        m[0xBFF0:0xBFF2] = b'\0\0'                   # not-address: the return address, 0
        self.go(0)
        z80n.install(self.py, nx.nextreg)
        m[:] = keep

    # ---- running
    def go(self, stop, limit=3000000):
        R, ops, m, n = self.py.registers, self.py.opcodes, self.bm, 0
        while True:
            ops[m[R[PC]]]()
            if R[PC] == stop:
                return True
            n += 1
            if n > limit:
                return False

    def fail(self, key, *info):
        self.c[key + '!'] += 1
        if len(self.ex[key]) < 4:
            self.ex[key].append((self.frame,) + info)

    def run_frame(self, fetch, reads=()):
        R = self.oR
        self.ot.queue.extend(reads)
        left, state, stops = fetch, [fetch], MARKS

        def cb(fc, _pc, _t):
            state[0] = fc
            if fc > 0 and R[PC] in stops:
                raise Stop
        while left > 0:
            pc = R[PC]
            if self.site is not None and pc == EXITS[self.site]:
                self.leave()
            if self.site is None and not self.lost:
                if pc in EXITS:
                    self.enter(pc)
                elif pc == PASS:
                    self.round()
                    if self.force:                           # a scene: both games go on somewhere else
                        at, values, sp = self.force
                        self.force = None
                        for q in (self.o, self.b):
                            q.registers[PC], q.registers[SP] = at, sp
                            for a, v in values.items():
                                q.memory[a], q.memory[a + 1] = v & 255, v >> 8
                        self.c['scenes begun'] += 1
                        continue
            stops = (EXITS[self.site],) if self.site is not None else MARKS
            done = True
            try:
                self.o.exec_frame(left, None, cb)
            except Stop:
                done = False
            if self.site is None and not self.lost:
                self.follow(left if done else left - state[0])
            left = 0 if done else state[0]
        if self.ot.queue:
            self.c['port reads left at a frame\'s end (the recording)!'] += 1
            self.ot.queue.clear()
        self.frame += 1
        if R[IFF]:
            if self.site is None:
                self.span(None)
                self.clock = self.clock_was = 0
            halted = self.om[R[PC]] == 0x76
            for sim, reg, mem, on in ((self.o, R, self.om, True), (self.b, self.bR, self.bm, self.site is None and not self.lost)):
                if on:
                    if halted:
                        reg[PC] = reg[PC] + 1 & 0xFFFF
                    sim.accept_interrupt(reg, mem, 0)
            if self.site is not None:
                self.late += 1

    def follow(self, n):
        self.bt.queue.extend(self.reads)
        self.reads.clear()
        self.b.exec_frame(n, None, None)
        if self.bR[PC] != self.oR[PC] or self.bt.queue or self.bt.short:
            self.fail('the build is at another place', hex(self.oR[PC]), hex(self.bR[PC]), len(self.bt.queue), self.bt.short)
            self.lost = True

    def same(self, where):
        """Registers, memory and colours of both games."""
        o, b, R = self.om, self.bm, self.oR
        bad = [i for i in CMP if R[i] != self.bR[i]]
        if where == 'interrupts' and o[R[SP] + 1] << 8 < SCREEN:
            bad = []                                         # the ROM's print was interrupted: it holds bytes of the screen
        if bad:
            self.fail('registers differ', where, [(i, R[i], self.bR[i]) for i in bad])
        pos, sp = SCREEN, R[SP]
        for a, e in sorted(self.skip + [(sp - DEAD, sp)]) + [(0x10000, 0x10000)]:      # not-address: the end
            if pos < a and o[pos:a] != b[pos:a]:
                k = next(k for k in range(pos, a) if o[k] != b[k])
                self.fail('memory differs', where, hex(k), o[k], b[k])
                break
            pos = max(pos, e)
        if o[ATTR:SCREEN_END] != b[ATTR:SCREEN_END]:
            self.fail('colours differ', where)
        self.c['states compared'] += 1

    # ---- a hook's section
    def enter(self, pc):
        if pc != ISR or self.n % 8 == 0:
            self.same(SECTION[pc])
        if pc == PRINTS[3] and self.keep is not None and len(self.keep) < 6 and self.c['passes'] % 300 == 40:
            if not self.keep or self.keep[-1][3] != self.c['passes']:
                self.keep.append((bytes(self.om), bytes(self.bm), list(self.oR), self.c['passes']))
        self.site, self.late = pc, 0
        self.n += 1
        o, w = self.om, lambda a: self.om[a] | self.om[a + 1] << 8
        if pc in PRINTS:
            a = w(DF_CC)
            self.now = (a & 31, a >> 8 & 0x18 | a >> 5 & 7, self.oR[0], w(CHARS))
            k = PRINTS.index(pc)
            if k < 4:
                self.cells |= 1 << k
            if pc == PIECE_ONE:
                f = FONTS.index(self.now[3])
                p = sum(COUNTS[:f]) + (w(PICTURE) - FIRST) // 4
                new = (o[PIECE] - 1, 8 * self.now[0], 8 * self.now[1], p, 15, (o[ATTR_T] >> 3 & 8) + (o[ATTR_T] & 7))
                if f == 2 and new[0] == 0 and 0 in self.figs:            # two halves: the first waits for the second
                    self.half, self.wait = new, WAIT
                else:
                    if f == 2 and self.wait:
                        self.show(*self.half)
                        self.wait = 0
                    self.show(*new)
        elif pc == DONE:
            self.show(PLAYER, 8 * o[COLUMN], 8 * o[ROW], (w(PICTURE) - FIRST) // 4, self.cells, 7)
            self.cells, self.ride, self.hold = 0, False, None
            self.figs[PLAYER]['new'] = True
        elif pc in RAFTS:
            self.show(RAFT, 8 * o[RAFT_COLUMN], 8 * RAFT_ROW, NPIC + 3 * RAFTS.index(pc), 31, 3)
        elif pc in RIDES:
            f = self.figs.get(PLAYER)
            if f and 14 * 8 <= f['x'] <= 16 * 8:             # not-address: the shaft's columns
                f['y'] -= 1
                f['from'] = (f['x'], f['y'])                 # set at his place when it begins
                self.ride = True
        elif pc == ISR:
            if self.wait == 1:                               # the second half has not come
                self.show(*self.half)
            self.wait = max(0, self.wait - 1)
        elif pc in TAMED:
            self.wait = 0
            for k in ((o[PIECE] - 1,) if pc == TAMED[0] else (0, 1)):
                if k in self.figs and self.hands:
                    self.hand_over(k, self.figs[k], False)
                self.figs.pop(k, None)
                self.was.pop(k, None)
        elif pc == DARK or pc in PAGES:
            self.figs, self.wait = {}, 0
        elif pc == FADE:
            for f in self.figs.values():                     # ink 0 too: black on black, and back with the next fade
                f['colour'] = 8 + (o[WINDOW + 1] & 7)
            self.hold = self.hold or bytes(o[ATTR:ATTR + 512])     # his cut stays: he is not printed again in a fade

    def show(self, k, x, y, pat, cells, colour):
        old = self.figs.get(k)
        if not old and self.hands:
            self.hand_over(k, dict(x=x, y=y, pat=pat, cells=cells, colour=colour), True)
        if old and (x, y) != (old['x'], old['y']):
            self.c['steps: %s' % ('of a cell' if max(abs(x - old['x']), abs(y - old['y'])) <= 8 else 'set at once')] += 1
        jump = not old or max(abs(x - old['x']), abs(y - old['y'])) > 8 or not self.patch.glide
        self.figs[k] = dict(x=x, y=y, pat=pat, cells=cells, colour=colour, since=self.c['interrupts (hook)'] if not old or (x, y) != (old['x'], old['y']) else old['since'],
                            **{'from': (x, y) if jump else old['from']})

    def leave(self):
        """The original has done the displaced piece: the build's hook, then the interrupts it missed."""
        pc, R = self.site, self.bR
        if not self.hook(pc):
            self.lost, self.site = True, None
            return
        self.site = None
        self.bt.queue.extend(self.reads)
        self.reads.clear()
        self.done(pc)
        for _ in range(self.late):
            sp = R[SP]
            self.span(None)
            self.clock = self.clock_was = 0
            self.b.accept_interrupt(R, self.bm, 0)
            if not self.hook(ISR):
                self.lost = True
                return
            self.done(ISR)

            def back(_f, _p, _t):
                if R[SP] == sp:
                    raise Stop
            try:
                self.b.exec_frame(1 << 20, None, back)
            except Stop:
                pass

    def hook(self, pc):
        R, p, nx = self.bR, self.py.registers, self.nx
        for i in range(len(R)):
            if i != TS:
                p[i] = R[i]
        nx.set_speed(self.n % 4 if self.speeds else 0)
        speed = nx.nr[7] & 3
        nx.real, nx.t_last, nx.events[:] = 0.0, p[TS], []
        nx.c.clear()
        self.flipping = pc
        self.span(None)
        nx.sel = 0x15 if pc == ISR else nx.sel               # not-address: a register the interrupted code had selected
        if not self.go(EXITS[pc]):
            self.fail('a hook does not return', SECTION[pc])
            return False
        if nx.nr[7] & 3 != speed:
            self.fail('the speed is not given back', SECTION[pc])
        if nx.at != HOME3:
            self.fail('a page of the build is left in', SECTION[pc])
        if pc == ISR and nx.sel != 0x15:                     # not-address: as above
            self.fail('the selected register is not given back')
        if pc == ISR and nx.now() > ISR_T:
            self.fail('the interrupt\'s work reaches into the picture', int(nx.now()))
        if pc == ISR:
            self.c['  longest interrupt work, T'] = max(self.c['  longest interrupt work, T'], int(nx.now()))
        elif pc not in (FADE,) + RIDES and (nx.c['changed on show'] or nx.c['upload into a shown pattern!']):
            self.fail('a sprite is written under the beam', SECTION[pc])
        if pc == ISR and all(k in self.figs and self.figs[k]['pat'] >= COUNTS[0] + COUNTS[1] for k in (0, 1)):
            a, b = nx.record(0), nx.record(1)
            self.c['frames of a creature in two halves'] += 1
            if a[2] != b[2] or a[1] + 16 != b[1]:
                self.fail('the two halves apart', a[1:3], b[1:3])
        if pc != ISR:
            self.c['  T of the other hooks beside the print'] += int(nx.now()) if pc in (DONE, DARK, FADE) + RIDES + PAGES else 0
        for i in range(len(R)):
            if i != TS:
                R[i] = p[i]
        self.span(nx.now())
        return True

    # ---- hand-overs: the game's own picture of a figure goes and its sprite comes, or the other way round
    def lit(self, cx, cy, sprites=True):
        """(the original, the build) shows something in this cell now; sprites False: the build's own screen alone."""
        at, aa = [_line(8 * cy + i) | cx for i in range(8)], ATTR + 32 * cy + cx
        o, b = self.om, self.bm
        see = lambda m: m[aa] & 7 != m[aa] >> 3 & 7 and any(m[a] for a in at)
        return see(o), see(b) or sprites and any((x >> 3, y >> 3) == (cx, cy) and v[1] != 2 for n in range(9) if self.nx.attrs[n][3] & 0x80
                                     for (x, y), v in self.nx.sprite(n).items())

    def hand_over(self, k, f, came):
        self.c['hand-overs %s' % ('to a sprite' if came else 'to the scenery')] += 1
        for cx, y in self.glyphs(k, f):
            c = (cx, y >> 3)
            if c not in self.over:
                q = self.lit(*c)
                self.over[c] = [4, q[1], q, k]                  # frames to follow it, lit when the beam was there last, as the last piece left it

    def span(self, t):
        """The build has run t real T (None: up to a hook; the time is the game's own). Where the beam was meanwhile, a cell of a hand-over
        that showed something the frame before and does so in the original must not be empty: neither before nor after the piece."""
        if t is None:
            self.clock, self.seen_t = self.clock + self.bR[TS] - self.seen_t, self.bR[TS]
        else:
            self.clock += t
        a, b = self.clock_was, self.clock
        self.clock_was = b
        for c, s in list(self.over.items()):
            now = self.lit(*c)
            first = (64 + 8 * c[1]) * 224                    # not-address: T from the interrupt to the cell's first line
            for frame in (0, 69888):                         # not-address: T a frame; an interrupt may have been missed
                if a < first + frame + 1792 and b >= first + frame:      # not-address: eight lines
                    if s[1] and (True, False) in (now, s[2]):
                        self.fail('an empty place at a hand-over', c)
                    s[1] = now[1]
            s[2] = now

    def flip(self, n, on):
        """A sprite comes or goes inside a hook: at that moment the game's own picture still stands, or stands already."""
        if self.flipping in (DARK,) + PAGES or not self.over:
            return
        for (cx, cy), s in self.over.items():
            first, many = SPRITE[s[3]]
            if not first <= n < first + many:
                continue
            if not on and self.lit(cx, cy)[0] and not self.lit(cx, cy)[1]:
                self.fail('the sprite goes before the scenery stands', cx, cy)
            elif on and s[2][1] and not self.lit(cx, cy, False)[1]:
                self.fail('the scenery goes before the sprite stands', cx, cy)

    def done(self, pc):
        nx = self.nx
        self.c[SECTION[pc] + ' (hook)'] += 1
        if pc != ISR and not self.late:                      # an interrupt to come still: compared at the next hook
            self.same(SECTION[pc] + ', after')
        if pc == DARK or pc in PAGES:
            if nx.visible():
                self.fail('sprites left on show', SECTION[pc])
            self.was = {}
        elif pc == FADE or pc == ISR:
            self.look()
            if pc == ISR:
                self.over = {c: [s[0] - 1] + s[1:] for c, s in self.over.items() if s[0] > 1}
            if pc == ISR and self.watch:
                self.picture()

    # ---- pictures
    def look(self):
        """After an interrupt: every sprite as it has to be."""
        nx, attrs = self.nx, self.hold or bytes(self.om[ATTR:ATTR + 512])
        for k in range(NENT):
            f, spr, r = self.figs.get(k), None, nx.record(k)
            if not f:
                if r[0] or any(nx.attrs[n][3] & 0x80 for n in range(SPRITE[k][0], sum(SPRITE[k]))):
                    self.fail('a sprite for no figure', k)
                continue
            y8 = lambda v: v - 256 if v > 200 else v         # not-address: lines above the screen
            x, y, gx, gy = r[1], y8(r[2]), r[3], y8(r[4])
            if (gx, gy) != (f['x'], f['y']):
                self.fail('a figure\'s place', k, gx, gy, f['x'], f['y'])
            a0, b0 = f['from']
            f['from'] = (x, y)
            if not (min(a0, gx) <= x <= max(a0, gx) and min(b0, gy) <= y <= max(b0, gy)) or max(abs(x - a0), abs(y - b0)) > 9:
                self.fail('a figure off its way', k, (a0, b0), (x, y), (gx, gy))
            rest = (x, y) == (gx, gy)
            if not rest and self.c['interrupts (hook)'] - f['since'] > GLIDE:
                self.fail('a figure not at its place in time', k, self.c['interrupts (hook)'] - f['since'])
            self.c['frames a figure glides' if not rest else 'frames a figure stands'] += 1
            cut = None
            if k == PLAYER:                                  # cut anew at a print or on the way; while he stands cells are only added
                cut = hiding(x, y, attrs) | (set() if f.pop('new', False) or f.get('left', 0) else f.get('cut', set()))
                f['cut'], f['left'] = cut, r[5]
                cut = frozenset(cut)
            key = (x, y, f['pat'], f['colour'], cut)
            if self.was.get(k) == key:
                continue
            spr = nx.figure(k)
            if k == PLAYER:
                want = shown_player(self.art[f['pat']], x, y, cut) if not self.ride else None
            else:
                want = {}
                for t in range(SPRITE[k][1]):
                    want.update({(x + 16 * t + u, y + v): c for c, s in zip((1, 2), self.art[f['pat'] + t]) for u, v in s
                                 if 0 <= x + 16 * t + u < 256 and 0 <= y + v < LINES})
            if want is not None and {p: v[1] for p, v in spr.items()} != want:
                self.fail('a figure\'s pixels', k, f['pat'], x, y, len(spr), len(want))
            if {v[0] for v in spr.values()} - {f['colour']}:
                self.fail('a figure\'s colour', k, f['colour'])
            self.c['figure pixels compared'] += len(spr)
            self.c['frames he is cut by a cell'] += k == PLAYER and want is not None and len(want) < sum(map(len, self.art[f['pat']]))
            if rest:                                         # the original's own pixels of the cells it printed
                ink = {p for p, v in spr.items() if v[1] == 1}
                bits = {q: v for q, v in self.glyphs(k, f).items() if k != PLAYER or self.ride or (q[0], q[1] >> 3) not in cut}
                if ink != {(8 * cx + i, ly) for (cx, ly), v in bits.items() for i in range(8) if v >> (7 - i) & 1}:
                    self.fail('at rest: not the original\'s pixels', k, f['pat'], x, y)
                self.c['pictures at rest compared'] += 1
            self.was[k] = key

    def picture(self):
        """After every interrupt, whatever the game draws or not: what a player sees of the room, both screens with their colours, the
        build's with its sprites. Cells on the way of a gliding figure are left out; another may differ while the game prints, no longer than SLOW frames. (The
        rest of this class asks whether a sprite is where the model says; this asks whether the picture is right.)"""
        o, b, nx = self.om, self.bm, self.nx
        cells = {}
        for y in range(LINES):
            a = _line(y)
            if o[a:a + 32] != b[a:a + 32]:
                for cx in range(32):
                    if o[a + cx] != b[a + cx]:
                        cells[(cx, y >> 3)] = None
        shown, mine = {}, set()
        for n, a in enumerate(nx.attrs[:9]):
            if a[3] & 0x80:
                q = nx.sprite(n)
                shown.update(q)
                if n == SPRITE[PLAYER][0]:
                    mine = set(q)
        for x, y in shown:
            cells[(x >> 3, y >> 3)] = None
        for k in range(NENT):
            on, x, y, gx, gy = nx.record(k)[:5]
            if on and (x, y) != (gx, gy):                    # under way
                y, gy = (v - 256 if v > 200 else v for v in (y, gy))      # not-address: lines above the screen
                for cx in range(min(x, gx) >> 3, (max(x, gx) + 16 * SPRITE[k][1] + 7) >> 3):
                    for cy in range(min(y, gy) >> 3, (max(y, gy) + 23) >> 3):
                        cells.pop((cx, cy), None)
        late = {}
        for cx, cy in cells:
            at, aa = [_line(8 * cy + i) | cx for i in range(8)], ATTR + 32 * cy + cx
            key = (bytes(o[a] for a in at), bytes(b[a] for a in at), o[aa], b[aa],
                   tuple(shown.get((8 * cx + i, 8 * cy + j)) for j in range(8) for i in range(8)), any(p[0] >> 3 == cx and p[1] >> 3 == cy for p in mine) and not self.hold)
            if key not in self.memo:
                self.memo[key] = self.cell(*key)
            if not self.memo[key]:
                late[(cx, cy)] = self.late_cells.get((cx, cy), 0) + 1
                if late[(cx, cy)] == SLOW:
                    self.fail('the picture is another one for %d frames' % SLOW, cx, cy)
        self.late_cells = late
        self.c['frames whose picture was compared'] += 1
        self.c['frames of a fade with figures'] += bool(self.hold and self.figs and not self.ride)

    def cell(self, ob, bb, oa, ba, sprites, him):
        """Do the two cells look the same? him: the player's sprite, dark white whatever the cell's ink; in a fade the inks must agree."""
        colour = lambda a, on: hue(a & 7 if on else a >> 3 & 7, a & 64)
        for i in range(64):
            bit = 128 >> (i & 7)
            want = colour(oa, ob[i >> 3] & bit)
            q = sprites[i]
            have = colour(ba, bb[i >> 3] & bit) if q is None else self.nx.pal[16 * q[0] + q[1]]
            if want != have and not (him and q is not None and bool(want) == bool(have)):
                return False
        return True

    def glyphs(self, k, f):
        """{(column, line): byte} the original printed for a figure (moved with the shaft since, if it rides)."""
        out = {}
        if k == RAFT:
            for i in range(5):
                for y in range(8):
                    out[(f['x'] // 8 + i, f['y'] + y)] = self.pics[f['pat'] + i // 2][y] >> (0 if i & 1 else 8) & 255
        else:
            for q in range(4):
                if f['cells'] >> q & 1:
                    for y in range(8):
                        out[(f['x'] // 8 + (q & 1), f['y'] + 8 * (q >> 1) + y)] = self.pics[f['pat']][8 * (q >> 1) + y] >> (0 if q & 1 else 8) & 255
        return {(cx, ly): v for (cx, ly), v in out.items() if cx < 32 and 0 <= ly < LINES}

    def round(self):
        """Once a pass: the build's screen is the original's without the figures."""
        o, b = self.om, self.bm
        self.same('a pass')
        self.c['passes'] += 1
        mine, bad = {}, 0
        for k, f in self.figs.items():
            for at, v in self.glyphs(k, f).items():
                mine.setdefault(at, set()).add(v)
        for y in range(192):
            a = _line(y)
            if o[a:a + 32] != b[a:a + 32]:
                for cx in range(32):
                    ink = o[ATTR + 32 * (y >> 3) + cx]
                    if o[a + cx] != b[a + cx] and ink >> 3 & 7 != ink & 7 and (b[a + cx] or o[a + cx] not in mine.get((cx, y), ())):
                        bad += 1
                        if bad == 1:
                            self.fail('the screens differ away from the figures', cx, y, o[a + cx], b[a + cx])
        for k, f in self.figs.items():                       # nothing of the original's own drawing under a sprite at rest
            for q in range(4 if k != RAFT else 0):
                cx, cy = f['x'] // 8 + (q & 1), f['y'] // 8 + (q >> 1)
                if f['cells'] >> q & 1 and cx < 32 and cy >= 0 and not (k == PLAYER and hides(b[ATTR + 32 * cy + cx])) and not self.ride:
                    if any(b[_line(8 * cy + i) | cx] for i in range(8)):
                        self.fail('something under a figure', cx, cy, f)
        cells = {(cx, y >> 3) for cx, y in mine}
        self.c['visible colour cells checked'] += len(cells)
        self.c['cells the original prints a figure in'] += len(cells)
        self.c['figures on show at a pass'] += len(self.figs)


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, pics=None):
    """The recording on the original with the build in step. -> (Counter, examples[, states])."""
    from . import rzx
    from skoolkit.simutils import from_snapshot
    from skoolkit.simulator import Simulator
    c, ex, states, total = collections.Counter(), collections.defaultdict(list), [], 0
    for snap, rec, _raw_block in rzx.read_segments(str(rzx_path)):
        sim = from_snapshot(Simulator, snap)
        duo = Duo(patch, sim.memory, list(sim.registers), pics or _checked(sim.memory.__getitem__), c, ex)
        duo.keep = states if collect else None
        c['segments'] += 1
        for f in rec.frames:
            if stop and total >= stop or duo.lost:
                break
            total += 1
            if f.fetch_counter:
                duo.run_frame(f.fetch_counter, rec.data[f.start:f.end])
                if duo.ot.short:
                    duo.fail('replay desynchronised (the recording)', duo.ot.short)
                    break
            if progress and total % 1000 == 0:
                progress(total, c)
    c['frames'] = total
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: every picture, all over the room and over its edges, every way out, all speeds
# ---------------------------------------------------------------------------------------------

LOOP = hwaddr.PRINTER_BUFFER + 16                    # where a case's routine returns to: a byte the game never uses
HUES = (7, 71, 7, 71, 0x44, 0x46, 0x42, 3, 5, 0x45, 0x47, 0x68)      # not-address: colours of cells


class Bench:
    """A Duo whose state is put back before each case, with an empty room in random colours."""

    def __init__(self, patch, state, pics):
        import random
        self.d = Duo(patch, state[0], state[2], pics)
        self.d.speeds, self.d.watch, self.d.hands = True, False, False            # nothing wipes the original's old prints here: no picture to compare
        self.blank = (bytes(self.d.nx.pattern), [list(a) for a in self.d.nx.attrs])
        self.state, self.patch, self.rnd = state, patch, random.Random(1992)

    def reset(self):
        d, (o, b, regs, _p) = self.d, self.state
        d.om[SCREEN:], d.bm[SCREEN:] = o[SCREEN:], b[SCREEN:]
        room = bytes(self.rnd.choice(HUES) for _ in range(512))
        for m in (d.om, d.bm):
            m[SCREEN:SCREEN + 0x1000] = bytes(0x1000)        # not-address: the room's two thirds
            m[ATTR:ATTR + 512] = room
        for a, _o, new in self.patch.sites:
            d.bm[a:a + len(new)] = new
        d.nx.pages[HOOK_PAGE] = self.patch.hooks_with(self.patch.patterns(d.pics))
        d.nx.pattern[:] = self.blank[0]
        d.nx.attrs[:] = [list(a) for a in self.blank[1]]
        d.nx._shown = None
        d.figs, d.was, d.cells, d.site, d.lost, d.late, d.hold, d.ride, d.wait, d.late_cells, d.over, d.hands = {}, {}, 0, None, False, 0, None, False, 0, {}, {}, False
        self.size = 701                                      # not-address: instructions a frame; short, for speed
        d.c.clear()
        d.ex.clear()
        for q in (d.bt.queue, d.ot.queue, d.reads):
            q.clear()
        d.bt.short = 0
        self.poke(LOOP, 0x18, 0xFE)                          # not-address: JR to itself

    def poke(self, a, *v):
        for m in (self.d.om, self.d.bm):
            m[a:a + len(v)] = bytes(v)

    def word(self, a, v):
        self.poke(a, v & 255, v >> 8)

    def call(self, at, until, more=1, most=80):
        """Both games from `at` until the counter `until` has moved on by `more`, then to LOOP. -> True when it came."""
        d, sp, font = self.d, self.state[2][SP] - 6, bytes(self.d.om[CHARS:CHARS + 2])
        self.poke(hwaddr.SYSVARS, *self.state[0][hwaddr.SYSVARS:hwaddr.SYSVARS + 256])      # the last case may have been left in mid print
        self.poke(CHARS, *font)
        for i in range(3):
            self.word(sp + 2 * i, LOOP)
        for R in (d.oR, d.bR):
            for i, v in enumerate(self.state[2]):
                R[i] = v
            R[SP], R[PC], R[IFF] = sp, at, 1
        was = d.c[until]
        for _ in range(most):
            d.run_frame(self.size)
            if d.c[until] >= was + more or d.lost:
                break
        else:
            return False
        if d.site is None:
            for R in (d.oR, d.bR):
                R[PC], R[SP], R[IFF] = LOOP, sp, 1            # an interrupt just taken is dropped in both
        return not d.lost

    def wait(self, n):
        """n frames; the interrupt at the end of one runs in the next."""
        for _ in range(n):
            if not self.d.lost:
                self.d.run_frame(self.size)

    def fails(self, bare=True):
        """What went wrong; bare: nothing but figures was printed, so the build's room is empty."""
        out = [k for k in self.d.c if k.endswith('!')]
        return out + ['a figure on the build\'s own screen'] if bare and any(self.d.bm[SCREEN:SCREEN + 0x1000]) else out      # not-address: the room


ROOMS = (153, 128, 39, 117, 26, 129, 112, 113, 135)          # spider, dragon, butterfly, beast; 112: a creature no recording shows


def unit_tests(patch, states, neg=False, pics=None):
    """-> Counter: '<group> ok' / '<group> FAIL!'. neg: stop at the first failure."""
    c = collections.Counter()
    if not states:
        return c
    pics = pics or _checked(states[0][0].__getitem__)
    q = Bench(patch, states[0], pics)
    d, rnd = q.d, q.rnd

    def note(group, why):
        c[group + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s %s' % (group, ', '.join(why)[:120], str(dict(d.ex))[:200])] += 1
        return bool(why) and neg

    def player(pic, row, col):
        q.word(PICTURE, FIRST + 4 * pic)
        q.word(ROW, row)
        q.word(COLUMN, col)
        q.word(CHARS, FONTS[0])
        return [] if q.call(L('player.draw'), 'player shown (hook)') else ['the player never shown']

    def piece(i, p, ink, row, col):
        f = 1 + (p >= COUNTS[1])
        q.word(CHARS, FONTS[f])
        q.word(PICTURE, FIRST + 4 * (p - COUNTS[1] * (f - 1)))
        q.word(PIECE, i)
        q.word(L('piece.ink'), ink)
        for name, v in (('piece.rows', row), ('piece.columns', col)):
            q.word((d.om[L(name)] | d.om[L(name) + 1] << 8) + 2 * i, v)
        return [] if q.call(L('piece.draw'), 'creature cells (hook)', more=4) else ['a piece never shown']

    def raft(turn, col):
        q.word(L('raft.turn'), turn)
        q.word(RAFT_COLUMN, col)
        q.word(CHARS, L('font.raft'))
        return [] if q.call(L('raft.draw'), 'raft shown (hook)') else ['the raft never shown']

    def walk(draw, row, col, rows, cols, steps, wait):
        """Shown, then on by a cell at a time, and once across the room."""
        why = draw(0, row, col)
        q.wait(1 + wait)
        for k in range(steps):
            row, col = min(rows - 1, max(0, row + rnd.choice((-1, 0, 1)))), min(cols - 1, max(0, col + rnd.choice((-1, 0, 1))))
            why = why or draw(k + 1, row, col)
            q.wait((k * 5 + wait) % 11)
        why = why or draw(steps, (row + 7) % rows, (col + 9) % cols)
        q.wait(GLIDE + 2)
        return why or q.fails()

    for i in range(3 * COUNTS[0]):
        q.reset()
        if note('player', walk(lambda k, r, w: player((i + k) % COUNTS[0], r, w), (i * 4) % 15, (i * 7) % 31, 15, 31, 4, i % 9)):
            return c
    n = COUNTS[1] + COUNTS[2]
    for i in range(n * 2):
        q.reset()
        first, both = i % n < COUNTS[1], i % n >= COUNTS[1]

        def draw(k, r, w):
            p = (i + (k & 1)) % COUNTS[1] + (COUNTS[1] if both else 0)
            return piece(1 + i % PIECES, p, 1 + i % 7, r, w) if first else piece(1, p, 1 + i % 7, r, w) or piece(2, p, 1 + i % 7, r, w + 2)
        if note('creatures', walk(draw, (i * 5) % 15, (i * 11) % 29, 15, 31 if first else 29, 2, i % 9)):
            return c
    for i in range(1, 27):
        q.reset()
        why = raft(i % 6, i)
        q.wait(i % 5)
        why = why or raft((i + 3) % 6, min(26, i + 1))
        q.wait(10)
        if note('raft', why or q.fails()):
            return c
    for i in range(6):                                       # a ride: he goes out at the top
        q.reset()
        why = player(i * 3, 11 + i % 2, 14 + i % 3)
        q.wait(i * 2)
        for k in range(112):                                 # not-address: lines of a ride
            why = why or ([] if q.call(RIDES[i % 2], 'lines of a ride (hook)') else ['no ride'])
            q.wait(2 * (k % 8 == i))
        q.wait(2)
        if note('rides', why or q.fails()):
            return c
    for i in range(24):                                      # hand-overs, at different places of the beam: scenery there, the sprite comes; a tamed one goes
        q.reset()
        d.hands, col = True, 3 + i % 20
        for m in (d.om, d.bm):
            for y in range(8 * RAFT_ROW - 16 * (i & 1), 8 * RAFT_ROW + 8):
                m[_line(y) | col:(_line(y) | col) + 5] = b'\x3C' * 5
            for cy in (RAFT_ROW - 2, RAFT_ROW - 1, RAFT_ROW):
                m[ATTR + 32 * cy + col:ATTR + 32 * cy + col + 5] = b'\x03' * 5
        q.size, d.clock, d.clock_was = 14000, 2900 * i, 2900 * i         # not-address: whole frames, another place of the beam each time
        why = piece(1, 17 + i % 14, 4, RAFT_ROW - 2, col) or piece(2, 18 + i % 14, 4, RAFT_ROW - 2, col + 2) if i & 1 else raft(i % 6, col)
        q.wait(5)
        if i & 1:
            for name, v in (('piece.rows', RAFT_ROW - 2), ('piece.columns', col)):
                q.word((d.om[L(name)] | d.om[L(name) + 1] << 8) + 2, v)
            why = why or ([] if q.call(L('beast.tame'), 'creatures tamed (hook)') else ['never tamed'])
            q.wait(3)
        if note('hand-overs', why or q.fails(False)):
            return c
    for i in range(16):
        q.reset()
        why = player(i, 5, 3 * (i % 8)) or piece(1, i % 16, 3, 3, 8) or piece(2, (i + 7) % 16, 3, 3, 10) or raft(i % 6, 2 + i)
        q.wait(i % 4)
        if i % 4 == 0:
            q.word(L('piece.rows'), d.om[L('piece.rows')] | d.om[L('piece.rows') + 1] << 8)
            name, why = 'creatures tamed', why or ([] if q.call(L('beast.tame'), 'creatures tamed (hook)') else ['never tamed'])
        elif i % 4 == 1:
            name = 'creatures tamed'
            for k in (1, 2):
                q.word(PIECE, k)
                why = why or ([] if q.call(L('plant.tame'), 'creatures tamed (hook)') else ['never tamed'])
        elif i % 4 == 2:
            name, why = 'rooms cleared', why or ([] if q.call(L('room.black'), 'rooms cleared (hook)') else ['never cleared'])
        else:
            name = 'fades'
            for k in range(24):                              # three in a row, as at the last life's end: they come back each time
                q.word(PIECE, k % 8)
                why = why or ([] if q.call(L('darken'), 'steps of a fade (hook)') else ['no fade'])
                q.wait(2)
            why = why or ([] if len(d.figs) == 4 else ['the figures are gone in the fade'])
            why = why or ([] if q.call(PAGES[(i >> 2) % 5], 'pages cleared (hook)') else ['no page'])
        q.wait(3)
        if name in ('rooms cleared', 'fades') and not why and any(a[3] & 0x80 for a in d.nx.attrs):
            why = ['sprites left on show']
        if note(name, why or q.fails(False)):
            return c
    return c


# ---------------------------------------------------------------------------------------------
# Broken builds that the checks must catch
# ---------------------------------------------------------------------------------------------

def scenes(patch, states, pics=None, frames=90, rooms=ROOMS, only=None):
    """What the recording does not show, both games in step with made-up keys as in verify(): rooms entered by number (every kind of
    creature), and in each a lost life, then the last one with its three fades and GAME OVER; the last life lost without fades;
    the page after a long wait and the won game's. -> (Counter, examples)."""
    import random
    c, ex = collections.Counter(), collections.defaultdict(list)
    mem, _b, regs, _n = states[0]
    pics = pics or _checked(mem.__getitem__)
    lost, sp = L('life.lost'), regs[SP] + 2                  # the state lies in the routine that prints the player
    ends = {'last life': [(lost, {L('lives'): 3}, frames + 40), (lost, {L('lives'): 1}, 90)],
            'last life, no fade': [(lost, {L('lives'): 1, L('room.kind'): 45}, 30)],
            'time out': [(L('time.out'), {}, 60)], 'won': [(L('won'), {}, 60)]}
    jobs = [(r, 'last life') for r in rooms] + [(r, e) for r, e in zip(rooms, ('last life, no fade', 'time out', 'won'))]
    for i, (room, end) in enumerate(jobs):
        if only is not None and i not in only:
            continue
        m = bytearray(mem)
        for a, v in {L('room.number'): room, ROW: 5, COLUMN: 3 + 2 * i}.items():
            m[a], m[a + 1] = v & 255, v >> 8
        R = list(regs)
        R[PC], R[SP], R[IFF] = L('room.enter'), sp, 1
        duo = Duo(patch, m, R, pics, c, ex)
        rnd, before = random.Random(i), c['pages cleared (hook)']
        for at, values, n in [(None, {}, frames)] + ends[end]:
            if at:
                duo.force = (at, values, sp)
            c['creatures on show when it ends'] += any(k < PIECES for k in duo.figs) if at else 0
            for f in range(n + 200):
                if f % 10 == 0:
                    duo.ot.held = {k for k in ('1', '2', '4', '5') if rnd.random() < 0.3}
                duo.run_frame(15000)                         # not-address: instructions, about a frame
                if duo.lost or f >= n and not duo.force:
                    break
        if c['pages cleared (hook)'] == before and not duo.lost:
            duo.fail('the scene never came to its page', room, end)
        c['scenes'] += 1
    return c, dict(ex)


def _hooks(patch, sym, old, new):
    q = copy.copy(patch)
    page = bytearray(patch.hook_page)
    at = page.index(old, patch.syms[sym] - SLOT3)
    page[at:at + len(old)] = new
    q.hook_page = bytes(page)
    return q


def _rom(patch, sym, old, new):
    q = copy.copy(patch)
    page = bytearray(patch.page)
    at = page.index(old, patch.syms[sym] - PAGE)
    page[at:at + len(old)] = new
    q.page = bytes(page)
    return q


def _without(patch, *addrs):
    q = copy.copy(patch)
    q.sites = [s if s[0] not in addrs else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def negative_patches(patch):
    shifted = copy.copy(patch)
    shifted.patterns = lambda pics: bytes(128) + patch.patterns(pics)[:-128]
    return [('the ROM still prints a cell of the player', _without(patch, PRINTS[1])),
            ('the ROM still prints a cell of a creature', _without(patch, PRINTS[5])),
            ('the raft still printed', _without(patch, *RAFTS)),
            ('the lift leaves him behind', _without(patch, *RIDES)),
            ('sprites left when the room goes', _without(patch, DARK)),
            ('the fade leaves the figures their colours', _without(patch, FADE)),
            ('sprites left when the screen is cleared', _without(patch, *PAGES)),
            ('the fade stops before its last step', _hooks(patch, 'p_fade', b'\xE6\x07\xF6\x08', b'\xE6\x07\xC8\x00')),
            ('a tamed creature\'s sprite left', _without(patch, *TAMED)),
            ('the cells that hide him not cut out', _hooks(patch, 'cover', b'\xFE\x40', b'\xFE\xFF')),
            ('the last pixel of a step missing', _hooks(patch, 'steps', b'\x01', b'\x00')),
            ('every pattern one place on', shifted),
            ('the font not given back', _rom(patch, 'e_print', b'\xE1\x22\x36\x5C', b'\xE1\x22\x34\x5C')),
            ('the interrupt gives back another page', _rom(patch, 'e_isr', b'\xED\x92\x53', b'\xED\x92\x52')),
            ('28 MHz left on', _rom(patch, 'e_ply', b'\xED\x92\x07', b'\xED\x92\x02')),
            ('a new sprite comes with the next interrupt', _hooks(patch, 'place', b'\xB7\xCC' + patch.syms['show'].to_bytes(2, 'little'), b'\xB7\0\0\0')),
            ('a tamed creature\'s sprite goes before its picture stands', _rom(
                patch, 'e_gone', b'\xCD' + L('string.print').to_bytes(2, 'little') + b'\xCD' + patch.syms['h_gone'].to_bytes(2, 'little'),
                b'\xCD' + patch.syms['h_gone'].to_bytes(2, 'little') + b'\xCD' + L('string.print').to_bytes(2, 'little'))),
            ('R not handed back', _rom(patch, 'e_isr', b'\xC6\x70', b'\xC6\x71')),
            ('the selected register lost', _rom(patch, 'e_isr', b'\x01\x3B\x24\xED\x79\xD1', b'\x01\x3B\x24\x00\x00\xD1'))]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch, toggles)"""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    state = {'ok': True}

    def one(label, end, patch):
        zt.convert(str(z80), path(end), None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        b = tailplace.boot_check(path(end), str(z80), patch)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path(end)), md5(path(end)), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
        state['ok'] = state['ok'] and not b
        return patch
    bare = tailplace.PlainAltrom(keep_printer_buffer=True)       # with Sinclair's ROM: the game calls ROM places all the time
    bare.uses_printer_buffer = True                              # the scroller reads 0x5B41 and 0x5B42 before it writes them
    one('Plain', '.nex', bare)
    first = one('Sprites', '_sprites.nex', Patch())
    say(tailplace.line(first.tail_place))
    one('No outline', '_nooutline.nex', Patch(outline=False))
    one('Whole steps', '_steps.nex', Patch(glide=False))
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    toggles['Original steps'] = {'logic': False, 'what': 'figures jump from cell to cell as in the original, no gliding',
                                 'default': name + '_steps.nex', 'loading': None, 'colours': {}}
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return state['ok'], first, toggles


NEG_FRAMES = 1200                                    # not-address: frames of a negative control's replay


def auto(a, z80, name, out, say):
    from skoolkit.snapshot import Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (the ROM prints the figures from an empty font; sprites that glide from cell to cell show them)' % NAME)
    ok, patch, _toggles = build(z80, out, name, say)
    say('Colours   : player 0xB6, raft 0xA2, creatures the ink the game gives them, bright; outline black, inside a figure\'s own cells')
    start = [0] * SCREEN + list(Snapshot.get(str(z80)).ram(-1))
    pics = _checked(start.__getitem__)
    kept = []
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6, pics=pics)
        kept = kept or states
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['passes'] or not c['pictures at rest compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, kept, pics=pics)
        s = unit_tests(Patch(glide=False), kept, pics=pics)
        if not u or not s:
            fails['no unit case ran'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        fails.update({'whole steps: ' + k: v for k, v in s.items() if k.endswith('FAIL!')})
        if kept:
            n, nex = scenes(patch, kept, pics=pics)
            fails.update({'scenes: ' + k: v for k, v in n.items() if k.endswith('!')})
            if n['creatures on show when it ends'] < 10 or n['frames of a fade with figures'] < 200:
                fails['the scenes show no figure in a fade'] = 1
            say('Hand-overs: %d from scenery or nothing to a sprite, %d back, in the recording; %d and %d in the scenes; no place empty for a frame' % tuple(
                q['hand-overs %s' % t] for q in (c, n) for t in ('to a sprite', 'to the scenery')))
            say('Scenes    : %d scenes, %d ends forced, %d pages, %d frames of a fade with figures, %d frames of pictures compared' % (
                n['scenes'], n['scenes begun'], n['pages cleared (hook)'], n['frames of a fade with figures'], n['frames whose picture was compared']))
            for k, v in nex.items():
                say('            %s: %s' % (k, str(v)[:300]))
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(q, kept, neg=True, pics=pics))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES), pics=pics)[0])
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u) + sorted(s):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:300])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, c['cells the original prints a figure in'])
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original %d' % (
            VIS_METHOD, c['visible colour cells checked'], c['cells the original prints a figure in']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d figure pixels, %d pictures at rest -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['figure pixels compared'], c['pictures at rest compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes', 'figure pixels compared', 'pictures at rest compared'):
                say('            %s: %d' % (k.strip(), c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
