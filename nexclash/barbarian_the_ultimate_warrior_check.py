"""Barbarian: The Ultimate Warrior: the check of its builds. games/barbarian_the_ultimate_warrior.md; engine: barbarian_the_ultimate_warrior.py.

A recording, or keys, are played on the original. Wherever a build has a hook, the original's code and the build's run from the same state, each
to the place where they meet again: registers, memory, speed, pages and the time they took are compared, and the build's Next goes on
as the hook has left it. What must be on show is never taken from the hooks' tables or lists. It comes from the original alone:
  - the clash fix: every dot of the screen, sprites and picture together, is the original's; the colours are those of the figures drawn there;
  - "Enhanced colours": the paintings themselves, laid over each other in the order in which the original draws its pictures, at the
    places it draws them; what the original's figures change on its screen lies under them; the picture below is the scenery without figures;
  - "Painted scenery": which scene each line of the original's screen shows is read from its dots, the score line, the marks and the text of the pages
    from its characters, and Layer 2 has to be that painting, colour by colour.
"""
import collections
import os

from . import barbarian_the_ultimate_warrior_painted as bp
from . import hooklib, hwaddr, sitetable
from .hooklib import CMP, A, B, C, D, E, F, H, IFF, L, PC, SP, T

SITES = sitetable.load(bp.NAME)
S = SITES.site
PLOT, COPY, PICTURE, PIECES, OBJECT, STAR = (S(n) for n in (
    'plotter.entry', 'copier.entry', 'local.actor.picture', 'local.actor.pieces', 'local.object.draw', 'local.star.print'))
LINE, SHORT, ROW, CELLS, CELLS22, TEXT, FADE_IN, FADE_OUT, WINDOWS, SERPENT = (S('local.' + n) for n in (
    'clear.line', 'clear.short', 'scene.colours', 'clear.cells', 'clear.cells22', 'text.print', 'fade.in', 'fade.out', 'windows', 'serpent.picture'))
RESTORE = S('local.buffer.restore')
SPLASH, WAIT = S('local.splash.back'), S('local.tune.wait')
NO_MATTER = {0: (SPLASH, WAIT, WAIT + 2, WAIT + 4)}    # not-address: the ROM's first byte: who reads it makes nothing of it
RECS, RECSZ, ACTOR_CALL = S('local.actor.records'), S('local.actor.record_size'), S('local.actor.plot_call')
BUF, BUFSIZE, ROWTAB, SCRATCH = S('buffer.base'), 0xC00, S('local.copier.row_table'), S('local.plot.scratch')       # not-address: 96 rows of 32
POINTER, ROOM, STARCELL = S('local.scenery.pointer'), S('local.scenery.room'), S('local.star.cell')
FONT = 0x5CA8                                       # not-address: the game's letters, from '0' on, as its start has copied them
SCREEN, ATTR, SCREEN_END = hwaddr.SCREEN, hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE
PAGE = 8192
ROM = 255
ROMCOPY = 46                                        # not-address: the page with the ROM's first half
HOME = [ROMCOPY, 24, 10, 11, 4, 5, 0, 1]            # not-address: the pages of the game
START = [ROM, ROM, 10, 11, 4, 5, 20, 21]            # not-address: and of the start-up stub
STACK = 200                                         # not-address: bytes below SP that nobody reads
IX, IY = (8, 9), (10, 11)                           # not-address: registers' numbers
COPY_T = 48706                                      # not-address: T of the original's copier with the waits for its screen writes, measured in OverSpec
FRAME_T = 69888
LINES = range(56, 176)                              # not-address: the window of the scenery
FIRST, SHOWN = 96, 80                               # not-address: the copier's lines
FLOOR = range(171, 176)                             # not-address: lines where the game draws its figures' flat shadow
KEYCOL = 0xE3                                       # not-address: the colour Layer 2 shows as see-through
word = lambda m, a: m[a] | m[a + 1 & 0xFFFF] << 8
pair = lambda r, k: r[k[0]] << 8 | r[k[1]]


def line_at(y):
    return SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2)


def line_of(a):
    return (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)


# ---------------------------------------------------------------------------------------------
# The Next
# ---------------------------------------------------------------------------------------------

class Next(hooklib.NextModel):
    """Pages at all slots, sprites, palettes, Layer 2, the sprites' window. SKIP: T that a look at the line counter takes besides: waiting costs
    the check nothing worth knowing"""
    SKIP = 20                                       # not-address: T at 3.5 MHz, under a tenth of a line

    def __init__(self, sim, banks, card=None):
        self.pages = {}
        for k, b in banks.items():
            b = bytes(b).ljust(2 * PAGE, b'\0')
            self.pages[2 * k], self.pages[2 * k + 1] = bytearray(b[:PAGE]), bytearray(b[PAGE:])
        self.held, self.home, self.map, self.bad, self.rom = {}, START, list(START), [], bytes(PAGE)
        self.pals, self.palx, self.half9 = collections.defaultdict(lambda: [None] * 256), 0, None
        self.palv, self.window, self.l2on, self.card, self.l2win = 0, [0, 255, 0, 191], False, card, []
        hooklib.NextModel.__init__(self, sim, t_line=224, lines=312)
        for k, v in enumerate(self.map):
            self.nr[hwaddr.NR_MMU0 + k] = v

    def go_home(self, home):
        """Another set of pages is the usual one from here on: the stub's, then the game's"""
        for k, v in enumerate(home):
            self.slot(k, v)
        self.home, self.held = home, {}

    def page(self, v):
        """A page's bytes, wherever they are"""
        if v in self.map:
            k = self.map.index(v)
            return bytes(self.sim.memory[k * PAGE:(k + 1) * PAGE])
        return bytes(self.pages.get(v, bytes(PAGE)))

    def sync(self, v):
        """A page at two slots is one memory: what was written through either is in both"""
        m, at = self.sim.memory, [k for k, p in enumerate(self.map) if p == v != ROM]
        was = bytes(self.pages.get(v, b''))
        new = [q for q in (bytes(m[k * PAGE:(k + 1) * PAGE]) for k in at) if q != was]
        if new:
            self.pages[v] = bytearray(new[0])
            for k in at:
                m[k * PAGE:(k + 1) * PAGE] = new[0]

    def slot(self, k, v):
        was, m = self.map[k], self.sim.memory
        self.nr[hwaddr.NR_MMU0 + k] = v
        for p in {was, v}:
            self.sync(p)
        if was == v:
            return
        if was == ROM and bytes(m[k * PAGE:(k + 1) * PAGE]) != self.rom:
            self.bad.append('a write into the ROM at slot %d is lost' % k)
        self.map[k] = v
        m[k * PAGE:(k + 1) * PAGE] = self.rom if v == ROM else self.pages.setdefault(v, bytearray(b'\x55' * PAGE))     # not-address: what lies there

    def away(self):
        return ['slot %d has page %d' % (k, v) for k, v in enumerate(self.map) if v != self.home[k]]

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA and self.sel == 0x1F:      # not-address: the line counter
            self.real += self.SKIP
        return hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.l2on = bool(value & 2)
            if value & 5:
                self.bad.append('Layer 2 is mapped')
            return
        if port & 1 == 0:
            self.bad.append('the border or the speaker is written')
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def colour(self, v, low):
        self.pals[self.nr.get(0x43, 0) >> 4 & 7][self.palx] = v << 1 | low
        self.palv += 1
        if not self.nr.get(0x43, 0) & 0x80:
            self.palx = self.palx + 1 & 255

    def nextreg(self, reg, v):
        if hwaddr.NR_MMU0 <= reg <= hwaddr.NR_MMU0 + 7:
            self.slot(reg - hwaddr.NR_MMU0, v)
        elif reg == 0x40:
            self.palx, self.half9 = v, None
        elif reg == 0x41:
            self.colour(v, int(v & 3 != 0))
        elif reg == 0x44:
            if self.half9 is None:
                self.half9 = v
            else:
                self.colour(self.half9, v & 1)
                self.half9 = None
        elif reg == 0x1C:
            if v & 2:
                self.window = []
            if v & 1:
                self.l2win = []
        elif reg == 0x19:
            self.window.append(v)
        elif reg == 0x18:
            self.l2win.append(v)
        hooklib.NextModel.nextreg(self, reg, v)

    def shown_halves(self):
        if self._shown is None:
            self._shown = hooklib.NextModel.shown_halves(self)
        return self._shown


# ---------------------------------------------------------------------------------------------
# Pictures as lines of dots: a number a line, 8 bits a dot, 0 = nothing there
# ---------------------------------------------------------------------------------------------

MARGIN = 64                                         # not-address: dots left and right of the screen a figure may reach
WIDE = 256 + 2 * MARGIN
_INK = bytes([48]) + bytes([49]) * 255              # not-address: '0' for nothing, '1' for a dot
INSIDE = int.from_bytes(bytes(16) + b'\xFF' * 224 + bytes(16), 'big')               # not-address: the copier's 28 columns
INNER = int.from_bytes(bytes(2) + b'\xFF' * 28 + bytes(2), 'big')                   # the same, a bit a dot


def dots(v):
    """A line of the screen -> its dots, a bit each"""
    return int(v.to_bytes(256, 'big').translate(_INK), 2)


class Codes:
    """The colours in use, a number from 1 on each: a line of dots holds these"""

    def __init__(self):
        self.of, self.rows, self.v = {None: 255}, {}, 0

    def __call__(self, c):
        if c not in self.of:
            self.of[c] = len(self.of)
            if len(self.of) > 254:
                raise ValueError('too many colours')
        return self.of[c]


CODES = Codes()


def _pattern_row(b, flip, pal, table):
    px = [n for q in b for n in (q >> 4, q & 15)]
    if flip:
        px.reverse()
    return (int.from_bytes(bytes(CODES(table[pal << 4 | n]) if n else 0 for n in px), 'big'),
            int.from_bytes(bytes(255 if n else 0 for n in px), 'big'))


def sprites(nx):
    """The sprites on show -> 192 lines"""
    if CODES.v != nx.palv:
        CODES.rows, CODES.v = {}, nx.palv
    out, w, table, cache = [0] * 192, nx.window, nx.pals[2], CODES.rows
    if len(w) != 4 or nx.nr.get(0x15, 0) & 0x41 != 1:
        return ['the sprites\' window is %s, register 0x15 %02X' % (w, nx.nr.get(0x15, 0))]
    top, end = w[2], min(191, w[3])
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        if not (a[3] & 0x40 and a[4] & 0x80) or a[4] & 0x3F:
            return ['a sprite of another kind']
        x, y = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32
        if x >= 256:
            continue
        s, k = 8 * (WIDE - 16 - MARGIN - x), (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        for r in range(max(0, top - y), min(16, end + 1 - y)):
            q = bytes(nx.pattern[k + 8 * r:k + 8 * r + 8]), a[2] & 0xF8
            if q not in cache:
                cache[q] = _pattern_row(q[0], a[2] & 8, a[2] >> 4, table)
            v, m = cache[q]
            if m:
                out[y + r] = out[y + r] & ~(m << s) | v << s
    keep = sum(255 << 8 * (255 - x) for x in range(w[0], w[1] + 1))
    return [(v >> 8 * MARGIN) & keep for v in out]


def screen_lines(scr):
    """The game's screen -> 192 lines, a bit a dot"""
    return [int.from_bytes(scr[line_at(y) - SCREEN:line_at(y) - SCREEN + 32], 'big') for y in range(192)]


# ---------------------------------------------------------------------------------------------
# The paintings, from their files
# ---------------------------------------------------------------------------------------------

nine = lambda rgb: sum((v * 7 + 127) // 255 << s for v, s in zip(rgb, (6, 3, 0)))      # a colour as the Next has it, 9 bits


class Paintings:
    """figures.json and the pictures of the scenery. peek: the game's memory, for the places the recording does not have"""

    def __init__(self, folder, peek):
        self.d, self.at, self.lines = bp.load(folder), {}, {}
        who = {'hero': 0, 'foe': 1, 'cast': 2}
        frames = sorted({n for f in self.d['figures'].values() if f['who'] != 'cast' for n in f['frames']})
        self.boxes = bp.boxes(peek, frames)
        for f in self.d['figures'].values():
            for n in f['frames']:
                for turned in (0, 1):
                    seen = f['place'].get(str(n), {})
                    if str(turned) in seen:
                        x, y = seen[str(turned)][0]
                    elif f['who'] != 'cast':
                        x, y = self.boxes[n, turned][:2]
                    else:
                        x, y = seen[str(1 - turned)][0]
                        x = 72 - x - f['w']         # not-address: a picture and the same turned round lie in one field of 9 cells
                    self.at[who[f['who']], n, turned] = f, x, y
        for n, (whole, dx) in bp.CUT.items():
            for k in (0, 1):
                for turned in (0, 1):
                    f, x, y = self.at[k, whole, turned]
                    self.at[k, n, turned] = f, x - dx if turned else x + dx, y
        self.heads = {h['piece']: h for h in self.d['heads']}
        self.look = None
        if os.path.exists(os.path.join(folder, 'scenes.json')):
            self.look = bp.Scenery(folder)

    def rows(self, key, f, turned, x):
        """A painting's rows at x of the screen -> [(value, mask)]"""
        k = key, turned, x
        if k not in self.lines:
            cols = [0] + [CODES(nine(c)) for c in self.d['sets'][f['set']]]
            out = []
            for r in f['rows']:
                px = bytes(cols[0 if c == '.' else int(c, 16)] for c in (reversed(r) if turned else r))
                s = 8 * (WIDE - MARGIN - x - len(px))
                out.append(tuple(int.from_bytes(q, 'big') << s if s >= 0 else int.from_bytes(q, 'big') >> -s
                                 for q in (px, bytes(255 if v else 0 for v in px))))
            self.lines[k] = out
        return self.lines[k]

    def lay(self, figs):
        """[(kind, number, turned, x, y)] in the order they are drawn -> 192 lines"""
        out = [0] * 192
        for kind, n, turned, x, y in figs:
            f = self.at[kind, n, turned][0] if isinstance(kind, int) else self.heads[n] if kind == 'piece' else self.d['splash']
            for k, (v, m) in enumerate(self.rows((kind, n), f, turned, x)):
                if m and 0 <= y + k < 192:
                    out[y + k] = out[y + k] & ~m | v
        return [v >> 8 * MARGIN & (1 << 2048) - 1 for v in out]      # not-address: bits of a line


# ---------------------------------------------------------------------------------------------
# What must be on show
# ---------------------------------------------------------------------------------------------

class Wanted:
    """The original's picture as each build has to show it. event(): before the original runs the instruction at pc."""

    def __init__(self, paint, scenery, base_colours):
        self.paint, self.scenery, self.colours = paint, scenery, [CODES(c) for c in base_colours]
        self.figs, self.shown, self.wiped, self.star, self.clean = [], [], 95, None, None      # not-address: the line above the copier's
        self.ink, self.inked = [[0] * 192 for _ in range(4)], None
        self.layer, self.page = [0] * 192, 'opening'
        self.marks, self.heads, self.step, self.text = {}, ['quiet', 'quiet'], 0, False
        self.score, self.codes = set(), {}          # the score line's cells printed since the check began; the pages' characters
        self.memo = {}

    def restore(self, m):
        """The original lays the scenery into its buffer: a new picture begins"""
        self.figs, self.clean = [], None
        self.ink = [[0] * 192 for _ in range(4)]

    def before_figure(self, m):
        if self.clean is None:
            self.clean = bytes(m[BUF:BUF + BUFSIZE])

    def picture(self, m, R):
        self.before_figure(m)
        iy, n = pair(R, IY), R[A]
        who, turned = (iy - RECS) // RECSZ, m[iy + 2] & 1
        if self.paint and (who, n, turned) in self.paint.at:
            _f, x, y = self.paint.at[who, n, turned]
            self.figs.append((who, n, turned, 8 * m[iy + 3] + x, bp.ROW0 + y))
        return who, n, turned

    def object(self, m, R):
        self.before_figure(m)
        ix = pair(R, IX)
        if not self.paint or ix != S('local.object.record'):
            return
        h = self.paint.heads.get(m[word(m, ix + 2)])
        if h:
            a, turned = word(m, ix + 6) - BUF, m[ix] & 1
            x, y = h['at']
            self.figs.append(('piece', h['piece'], turned, (a & 31) * 8 + (24 - x - h['w'] if turned else x), (a >> 5) + FIRST - 4 + y))     # not-address: 3 cells; 4 rows

    def copied(self):
        self.shown, self.wiped, self.star = list(self.figs), FIRST - 1, None
        self.inked = self.ink

    def wipe(self, y):
        if y >= FIRST:
            self.wiped = max(self.wiped, y)

    def figures(self):
        """The painted figures inside their window -> 192 lines"""
        k = tuple(self.shown), self.star, self.wiped
        if self.memo.get('k') != k:
            v = self.paint.lay(self.shown + ([('star', 0, 0, *self.star)] if self.star else []))
            self.memo = {'k': k, 'v': [q & INSIDE if max(FIRST, self.wiped + 1) <= y < FIRST + SHOWN else 0 for y, q in enumerate(v)]}
        return self.memo['v']


class Scenes:
    """The original's lines and characters, to be read from its dots; the paintings they stand for"""

    def __init__(self, m, look):
        self.look, self.names = look, ('room', 'arena', 'arena_empty')
        room, arena = ({y: bytes(m[a + (y - 56) * 28:a + (y - 55) * 28]) for y in LINES} for a in (ROOM, self.arena(m)))     # not-address: 28 bytes a line
        empty = dict(arena)
        for y in range(72, 96):                     # not-address: the windows: two of four cells, 24 lines
            b = bytearray(arena[y])
            for x in (10, 18):                      # not-address: their columns
                b[x - 2:x + 2] = bytes(4)
            empty[y] = bytes(b)
        self.line = dict(zip(self.names, (room, arena, empty)))
        self.bg = {n: [look.screens[n][y * 256:(y + 1) * 256] for y in range(192)] for n in ('menu', 'opening') + self.names}
        self.table = [bytes(nine(c) >> 1 for c in look.palette).ljust(256, b'\0'), bytes(nine(c) & 1 for c in look.palette).ljust(256, b'\0')]
        self.glyph = {}
        for c in range(0x30, 0x5E):
            self.glyph.setdefault(bytes(m[FONT + 8 * (c - 0x30):FONT + 8 * (c - 0x2F)]), c)

    @staticmethod
    def arena(m):
        return 0x75A0                               # not-address: the scenery's place, as local.scenery.pointer holds it


# ---------------------------------------------------------------------------------------------
# The two machines
# ---------------------------------------------------------------------------------------------

RET = 'ret'
END = {PLOT: RET, COPY: RET, LINE: 3, SHORT: 3, ROW: 3, CELLS: 3, CELLS22: 3, TEXT: 3, FADE_IN: 3, FADE_OUT: 3, WINDOWS: 3, SERPENT: 3, PICTURE: 6, PIECES: 3, OBJECT: 3, STAR: 3}
NAMES = {PLOT: 'plotter', COPY: 'copier', LINE: 'line cleared', SHORT: 'line cleared', ROW: 'scenery row', CELLS: 'cells cleared', CELLS22: 'cells cleared', TEXT: 'character',
         FADE_IN: 'step up', FADE_OUT: 'step down', WINDOWS: 'windows', SERPENT: 'serpent', PICTURE: 'actor', PIECES: 'actor drawn', OBJECT: 'piece', STAR: 'star'}


class Machines:
    """The original's code and the build's at a hook, from one state"""

    END, NAMES, NEXT = END, NAMES, Next

    def __init__(self, patch, card=None, rom=None):
        from .sk import rw_simulator
        self.patch, sim = patch, rw_simulator()
        self.o, self.b = sim(bytearray(65536), {}), sim(bytearray(65536), {})
        self.o.set_tracer(self)
        self.nx = self.NEXT(self.b, patch.extra_banks, card)
        self.new = {a + k: v for a, _old, new in patch.sites for k, v in enumerate(new)}
        self.sites = {a: len(new) for a, _old, new in patch.sites}
        self.events = set(self.sites)               # where both are run
        self.screen, self.buffer = None, None       # the build's own; the buffer only where it is not the original's
        self.dead, self.t = collections.Counter(), collections.Counter()

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass

    def start(self, snap):
        """The loader's stub calls the build's start -> faults"""
        nx, p = self.nx, self.patch
        m, R = self.b.memory, self.b.registers
        for k, b in ((2, 5), (4, 2)):
            m[k * PAGE:(k + 2) * PAGE] = snap.banks[b]
        at, stop = p.setup_call, 0xDFF0             # not-address: a place no code of the stub has
        m[at:at + len(p.stub_extra)] = p.stub_extra
        R[SP], R[PC], R[IFF] = 0xDFE0, at, 0        # not-address: the stub's stack
        m[0xDFE0], m[0xDFE1] = stop & 255, stop >> 8        # not-address: the same
        n = 0
        while R[PC] != stop:
            self.step(R, m)
            n += 1
            if n > 60000000:                        # not-address: instructions at most
                return ['the start does not come back']
        out = nx.away() + nx.bad + (['the card: %s' % (q,) for q in nx.card.bad] + ['a file is left open'] * bool(nx.card.open) if nx.card else [])
        nx.bad = []
        self.screen = bytearray(m[SCREEN:SCREEN_END])
        nx.go_home(HOME)
        return out

    def step(self, R, m):
        if R[PC] == 8 and self.nx.card and self.nx.nr.get(0x0A, 0) & 0x10:      # not-address: RST 8 with the card's ROM paged in on it
            self.nx.card.rst8(R, m, self.nx.nr)
        else:
            self.b.opcodes[m[R[PC]]]()

    def own(self, a, v):
        """The original has written a byte outside the hooks: so has the build"""
        if self.screen is not None and a < SCREEN_END:
            self.screen[a - SCREEN] = v
        elif self.buffer is not None and BUF <= a < BUF + BUFSIZE:
            self.buffer[a - BUF] = v

    def run_original(self, pc, end, want):
        """From pc to end (want: SP there). -> did it get there?"""
        ro, om, ops, n = self.o.registers, self.o.memory, self.o.opcodes, 0
        while True:
            ops[om[ro[PC]]]()
            n += 1
            if ro[PC] == end and (want is None or ro[SP] == want):
                return True
            if n > 400000:                          # not-address: instructions at most
                return False

    def run_build(self, pc, end, stop):
        rb, m, ops, n = self.b.registers, self.b.memory, self.b.opcodes, 0
        while True:
            ops[m[rb[PC]]]()
            n += 1
            if rb[PC] == end and rb[SP] == stop:
                return True
            if n > 3000000:                         # not-address: instructions at most
                return False

    def told(self, pc, t):
        """The original's time for it; t: what its code has just taken"""
        return COPY_T if pc == COPY else t

    def hook(self, pc, mem, R0, speed=0):
        """-> (faults, T at 3.5 MHz the build took more, the original's memory behind it)"""
        END, NAMES = self.END, self.NAMES
        o, b, nx, f = self.o, self.b, self.nx, []
        sp = R0[SP]
        end = word(mem, sp) if END[pc] == RET else pc + END[pc]
        o.memory[:] = mem
        m = b.memory
        m[SCREEN:] = mem[SCREEN:]
        m[SCREEN:SCREEN_END] = self.screen
        if self.buffer is not None:
            m[BUF:BUF + BUFSIZE] = self.buffer
        for a, v in self.new.items():
            m[a] = v
        ro, rb = o.registers, b.registers
        for r in (ro, rb):
            t = r[T]
            r[:len(R0)] = R0
            r[T] = t
        to, om = ro[T], o.memory
        if not self.run_original(pc, end, (sp + 2) & 0xFFFF if END[pc] == RET else None):
            return ['the original does not come back'], 0, om
        nx.t_last = rb[T]
        nx.set_speed(speed)
        t0, stop = nx.now(), ro[SP]
        if not self.run_build(pc, end, stop):
            return ['the build does not come back'], 0, om
        t = nx.now() - t0
        if nx.nr[7] & 3 != speed:
            f.append('the speed is not given back')
            nx.set_speed(speed)
        if nx.bad or nx.away():
            f += ['pages: ' + q for q in (nx.bad + nx.away())[:2]]
            nx.bad = []
            for k, v in enumerate(HOME):
                nx.slot(k, v)
        diff = [i for i in CMP if ro[i] != rb[i]]
        if pc == COPY and diff == [F] and not (ro[F] ^ rb[F]) & 0xD7:         # not-address: all but the two bits that come from the last byte copied
            diff = []
            self.dead['F bits 3 and 5 behind the copier (report)'] += 1
        if diff:
            self.dead['%s: %s' % (NAMES[pc], diff)] += 1
            k = self.dead['%s: %s' % (NAMES[pc], diff)]
            if (k < 12 or k % 200 == 0) and not self.unread(ro, rb, om, diff):       # not-address: how many of a kind are proved
                f.append('registers %s differ and are read' % ['%d: %02X/%02X' % (i, ro[i], rb[i]) for i in diff][:5])
        self.screen[:] = m[SCREEN:SCREEN_END]
        if self.buffer is not None:
            self.buffer[:] = m[BUF:BUF + BUFSIZE]
            m[BUF:BUF + BUFSIZE] = om[BUF:BUF + BUFSIZE]
        m[SCREEN:SCREEN_END] = om[SCREEN:SCREEN_END]
        for a, v in self.new.items():
            if m[a] != v:
                f.append('a patched instruction is written at %04X' % a)
            m[a] = om[a]
        lo = max(SCREEN, stop - STACK)
        if stop < STACK:                            # the stack lies at the top of memory: SP = 0
            m[0x10000 - STACK + stop:] = om[0x10000 - STACK + stop:]
        m[lo:max(lo, stop)] = om[lo:max(lo, stop)]
        m[SCRATCH:SCRATCH + 3] = om[SCRATCH:SCRATCH + 3]
        if m[SCREEN:] != om[SCREEN:]:
            f.append('memory: %s' % ' '.join('%04X' % a for a in range(SCREEN, 65536) if m[a] != om[a])[:50])
        told = self.told(pc, ro[T] - to)            # at another speed too: the hooks work at 28 MHz at the most, so what holds is that a game set faster is never slower than before
        self.t[NAMES[pc]] += int(t - told)
        return f, t - told, om

    def unread(self, ro, rb, om, diff):
        """The registers in diff are written before they are read: the original goes on with either, and they meet"""
        from skoolkit.simulator import Simulator
        sims = []
        for regs in (ro, [rb[i] if i in diff else v for i, v in enumerate(ro)]):
            s = Simulator(bytearray(om), {})
            s.registers[:] = regs
            sims.append(s)
        x, y = sims
        rx, ry = x.registers, y.registers
        for _ in range(4000000):                    # not-address: instructions at most: a page is cleared, with its waits, before the menu takes them
            x.opcodes[x.memory[rx[PC]]]()
            y.opcodes[y.memory[ry[PC]]]()
            if rx[PC] != ry[PC]:
                return False
            if all(rx[i] == ry[i] for i in CMP):
                sp = rx[SP]
                return x.memory == y.memory or all(0 < (sp - a) & 0xFFFF <= 256 for a in range(65536) if x.memory[a] != y.memory[a])
        return False


# ---------------------------------------------------------------------------------------------
# A play of the original, the build beside it
# ---------------------------------------------------------------------------------------------

class Done(Exception):
    """The next part of the recording begins here"""


class Enough(Exception):
    """So many faults are enough"""


WATCH = {RESTORE, PLOT, COPY, PICTURE, OBJECT, STAR, LINE, SHORT, ROW, CELLS, CELLS22, TEXT, FADE_IN, FADE_OUT, WINDOWS, SERPENT, PIECES}
LOOKS = {COPY, STAR, LINE, SHORT, ROW, WINDOWS}     # behind these the whole picture is compared
STEP_UP, STEP_DOWN = 0x5945, 0x58E3                 # not-address: the cells the first call of a step has: only then all of the text is at one step
MARKS = (0, 1, 2, 29, 30, 31)                       # not-address: their columns
SCORE = range(9, 23)                                # not-address: columns of the score line, cell row 5
WARMROW, WARMCOL = 12, 21                           # not-address: of a page's text the first option and the keys are warm
LOOPS = 12                                          # not-address: pictures, about a second


class Check:
    """The hooks interface of simrun: play_rzx, free_run"""
    MACHINES = Machines

    def __init__(self, patch, snap, folder=None, card=None, most=1, speed=0, begin=0, end=0):
        self.patch, self.c, self.ex, self.most, self.speed = patch, collections.Counter(), [], most, speed
        ram = bytearray(bytes(SCREEN) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0]))
        for a, old, _new in patch.sites:            # the original's
            ram[a:a + len(old)] = old
        self.two = self.MACHINES(patch, card)
        paint = Paintings(folder, lambda a: ram[a]) if patch.figures else None
        self.w = Wanted(paint, None, [(v << 1) | int(v & 3 != 0) for v in (0xFC, 0xE3, 0x1F, 0xFF)])       # not-address: the clash fix's colours
        self.scenes, self.ram = None, ram
        self.until, self.pending, self.frame, self.pace, self.extra, self.last = None, None, 0, [], 0, 0
        self.l2 = self.lines = None
        self.write_filter = set(range(SCREEN, SCREEN_END)) | (set() if patch.figures else set(range(BUF, BUF + BUFSIZE)))
        self.inside = {a + k for a, _o, new in patch.sites for k in range(1, len(new))}
        self.watch = WATCH | self.two.events | self.inside
        self.started = self.two.start(snap)
        for q in self.started:
            self.fail('start: ' + q)
        self.begin, self.end, self.asleep = begin, end, begin > 0
        self.own_dots, self.own_colour = [0] * 4, [0] * 4
        self.rom = {}                               # the ROM's bytes that the game reads as data, and who does

    # the replay's side
    def on_sim(self, sim):
        self.sim, self.R = sim, sim.registers
        m = getattr(sim.memory, 'm', sim.memory)
        self.m = m
        if self.two.buffer is None and not self.patch.figures:
            self.two.buffer = bytearray(m[BUF:BUF + BUFSIZE])
        self.two.screen = bytearray(m[SCREEN:SCREEN_END])
        self.c['parts of the recording'] += 1

    def on_frame(self, n):
        self.frame = n

    def on_desync(self, n, why):
        self.fail('the recording does not replay', why[:80])

    def on_write(self, a, v, pc, m):
        if self.until is None and not self.asleep:
            self.two.own(a, v)

    read_filter = (SCREEN, ())

    def on_read(self, a, pc, m):
        """The game reads below the screen what is no instruction of its own: the build has to have Sinclair's byte there"""
        if 0 <= a - pc < 4 or pc in self.rom.get(a, ()):
            return
        self.rom.setdefault(a, set()).add(pc)
        mine = self.two.nx.page(HOME[a // PAGE])[a % PAGE]
        if mine != self.m[a] and pc not in NO_MATTER.get(a, ()):
            self.fail('another byte where the game reads the ROM', '%04X, read at %04X: %02X, Sinclair\'s %02X' % (a, pc, mine, self.m[a]))

    def fail(self, why, *info):
        self.c[why.split(': ')[0] + '!'] += 1
        if len(self.ex) < 12:
            self.ex.append((self.frame, why) + info)
        if self.most and len(self.ex) >= self.most:
            raise Enough

    def before(self, pc):
        if self.asleep:                             # a part of the recording: from the first change of the scenery behind frame `begin` on
            if self.frame < self.begin or pc not in (ROW, SHORT):
                return
            self.asleep, m = False, self.m
            self.two.screen[:] = m[SCREEN:SCREEN_END]
            if self.two.buffer is not None:
                self.two.buffer[:] = m[BUF:BUF + BUFSIZE]
            self.c['parts begun at a change of the scenery'] += 1
        if self.until is not None:
            end, sp = self.until
            if pc != end or sp is not None and self.R[SP] != sp:
                if pc in WATCH:
                    self.wanted(pc, self.m, self.R)
                return
            self.until = None
            if self.pending in (COPY, STAR, ROW):   # the original is done as the hook ends; a line is cleared behind it
                k, self.pending = self.pending, None
                self.look(k)
        if pc not in self.watch:
            return
        if self.end and self.frame >= self.end and pc in (ROW, SHORT):
            raise Done
        m, R = self.m, self.R
        if self.pending is not None:
            k, self.pending = self.pending, None
            self.look(k)
        if pc in self.inside:
            return self.fail('a jump into a patched instruction', '%04X' % pc)
        if pc in (FADE_IN, FADE_OUT) and self.patch.painted and pair(R, (H, L)) == (STEP_UP if pc == FADE_IN else STEP_DOWN):
            self.page_look()
        if pc in (LINE, SHORT) and self.patch.painted and self.w.text:         # the text has gone, its lines are to follow
            self.page_look()
            self.w.text = False
        if pc in self.two.events:
            self.event(pc, m, R)
        if pc == PLOT and not self.patch.figures:   # whether the build has a hook there or not
            self.ink(bytes(m), list(R))
        self.wanted(pc, m, R)
        if pc in LOOKS:
            self.pending = pc

    def event(self, pc, m, R):
        c, END, NAMES = self.c, self.two.END, self.two.NAMES
        c['hook: ' + NAMES[pc]] += 1
        mem = bytes(m)
        faults, more, _om = self.two.hook(pc, mem, list(R), self.speed)
        self.extra += more
        for q in faults:
            self.fail('%s: %s' % (NAMES[pc], q))
        self.until = (word(mem, R[SP]), (R[SP] + 2) & 0xFFFF) if END[pc] == RET else (pc + END[pc], None)

    def wanted(self, pc, m, R):
        w = self.w
        if pc == RESTORE:
            w.restore(m)
        elif pc == PICTURE:
            who, n, turned = w.picture(m, R)
            self.c['actors drawn'] += 1
            if w.paint and (who, n, turned) not in w.paint.at:
                self.fail('a picture without a painting', who, n)
        elif pc == OBJECT:
            w.object(m, R)
        elif pc == STAR:
            a = pair(R, (H, L))
            w.star = (a & 31) * 8 - 4, line_of(a) - 4
        elif pc == TEXT:
            a = pair(R, (H, L))
            if a < SCREEN + 0x800:                  # not-address: the top third
                if a & 0xFF in MARKS:
                    w.marks[a & 31] = R[A]
                if a & 0xE0 == 0xA0:                # not-address: the score line's cell row
                    w.score.add(a & 31)
            else:
                w.text = True
                w.codes[line_of(a) >> 3, a & 31] = R[A]
        elif pc in (LINE, SHORT):
            w.wipe(line_of(pair(R, (H, L))))
            w.step, w.page = 0, 'menu'
        elif pc == ROW:
            w.wipe((line_of(pair(R, (H, L))) - 1 & 0xF8) + 7)
        elif pc == SERPENT:
            w.heads[pair(R, IY) != RECS] = 'hissing' if 4 <= R[A] < 10 else 'quiet'      # not-address: states of a serpent with its mouth open
        elif pc == COPY:
            w.copied()
            self.loop()
        elif pc == FADE_IN and pair(R, (H, L)) == STEP_UP:
            w.step = min(7, w.step + 1)
        elif pc == FADE_OUT and pair(R, (H, L)) == STEP_DOWN:
            w.step = max(0, w.step - 1)

    def loop(self):
        if self.last:
            self.pace.append((self.frame, self.frame - self.last, self.extra))
        self.last, self.extra = self.frame, 0
        self.c['pictures of the figures'] += 1

    def ink(self, mem, R):
        """The dots the original's plotter sets, by the figure they are of (the clash fix's colours)"""
        o, sp = self.two.o, R[SP]
        end, m = word(mem, sp), o.memory
        m[:] = mem
        m[BUF:BUF + BUFSIZE] = bytes(BUFSIZE)
        t = o.registers[T]
        o.registers[:len(R)] = R
        o.registers[T] = t
        while not (o.registers[PC] == end and o.registers[SP] == (sp + 2) & 0xFFFF):
            o.opcodes[m[o.registers[PC]]]()
        k, r = divmod(pair(R, IY) - RECS, RECSZ)
        who = k if end == ACTOR_CALL + 3 and r == 0 and 0 <= k < 3 else 3
        rows = self.w.ink[who]
        for y in range(SHOWN):
            a = BUF + (y + 4) * 32                  # not-address: the copier begins with row 4
            v = int.from_bytes(m[a:a + 32], 'big')
            if v:
                rows[FIRST + y] |= v

    # what is on show
    def look(self, k):
        c, w, m, nx = self.c, self.w, self.m, self.two.nx
        now, own = bytes(m[SCREEN:SCREEN_END]), bytes(self.two.screen)
        layer = sprites(nx)
        if isinstance(layer[0], str):
            return self.fail('sprites: ' + layer[0])
        c['pictures compared'] += 1
        org, mine = screen_lines(now), screen_lines(own)
        if own[ATTR - SCREEN:] != now[ATTR - SCREEN:]:
            bad = [a for a in range(ATTR, SCREEN_END) if own[a - SCREEN] != now[a - SCREEN]]
            if not self.patch.figures or bad != [word(m, STARCELL)]:
                self.fail('colour cells differ', ['%04X' % a for a in bad[:4]])
        if self.patch.figures:
            self.painted_figures(k, layer, org, mine)
        else:
            self.plain_figures(layer, org, mine)
        if self.patch.painted:
            self.painted_scenery(k, now)

    def plain_figures(self, layer, org, mine):
        c, w = self.c, self.w
        for y in range(192):
            on = dots(layer[y]) if layer[y] else 0
            if on | mine[y] != org[y]:
                x = 256 - (on | mine[y] ^ org[y]).bit_length()
                return self.fail('a dot is not the original\'s', 'line %d, column %d' % (y, x), 'sprites %d, picture %d, original %d' % tuple(
                    v >> 255 - x & 1 for v in (on, mine[y], org[y])))
            c['dots of figures compared'] += on.bit_count()
        if not w.inked:
            return
        for y in range(max(FIRST, w.wiped + 1), FIRST + SHOWN):
            left = org[y] & (w.inked[0][y] | w.inked[1][y] | w.inked[2][y] | w.inked[3][y]) & INNER & ~(dots(layer[y]) if layer[y] else 0)
            if left:
                return self.fail('a figure\'s dot is in the picture below, not on a sprite', 'line %d, column %d' % (y, 256 - left.bit_length()))
        for band in range(FIRST, FIRST + SHOWN, 16):            # a tile has one colour: that of a figure with ink in it
            for t, code in enumerate(w.colours):
                u = mask = 0
                for y in range(band, band + 16):
                    u |= w.inked[t][y]
                for x in range(16, 240, 16):
                    q = 0xFFFF << 240 - x           # not-address: a tile's dots
                    if u & q:
                        mask |= q
                table = bytes(49 if v == code else 48 for v in range(256))       # not-address: '1' and '0'
                for y in range(band, band + 16):
                    if layer[y]:
                        on = int(layer[y].to_bytes(256, 'big').translate(table), 2)
                        if on & ~mask:
                            c['dots in the colour of a figure without ink in the tile (report)'] += (on & ~mask).bit_count()
                        c['dots by their figure\'s colour'] += (on & w.inked[t][y]).bit_count()
                        self.own_colour[t] += (on & w.inked[t][y]).bit_count()
                    if layer[y] and w.inked[t][y]:
                        self.own_dots[t] += (dots(layer[y]) & w.inked[t][y]).bit_count()
                        c['dots in a neighbour\'s colour, one tile (report)'] += (on & ~w.inked[t][y]).bit_count()

    def painted_figures(self, k, layer, org, mine):
        c, w = self.c, self.w
        want = w.figures()
        if want != layer:
            y = next(y for y in range(192) if want[y] != layer[y])
            x = 256 - ((want[y] ^ layer[y]).bit_length() + 7) // 8
            one = lambda v: v >> 8 * (255 - x) & 255
            self.fail('a dot is not the painting\'s', 'behind %s, line %d, column %d: %d, wanted %d' % (NAMES[k], y, x, one(layer[y]), one(want[y])), w.shown[:4])
        side = (1 << 256) - 1 ^ int.from_bytes(bytes(2) + b'\xFF' * 28 + bytes(2), 'big')
        if k == COPY:
            clean = w.clean or bytes(self.m[BUF:BUF + BUFSIZE])
            self.under = [int.from_bytes(clean[(y + 4) * 32:(y + 5) * 32], 'big') & ~side for y in range(SHOWN)]
            c['figures shown'] += len(w.shown)
        on = [dots(v) if v else 0 for v in layer]
        for y in range(192):
            v = org[y]
            if max(FIRST, w.wiped + 1) <= y < FIRST + SHOWN and hasattr(self, 'under'):
                v = v & side | self.under[y - FIRST]
            if v != mine[y]:
                return self.fail('the picture below is not the clean scenery', 'behind %s, line %d, column %d' % (NAMES[k], y, 256 - (v ^ mine[y]).bit_length()))
            c['dots of the painting compared'] += on[y].bit_count()
        if k == COPY and w.shown:                   # what the original's figures have changed on its screen lies under the paintings, a dot aside;
            out = total = floor = 0                 # but for the flat shadow on the floor, which the paintings leave out on purpose
            wide = [v | v << 1 | v >> 1 for v in on]
            for y in range(FIRST, FIRST + SHOWN):
                d = (org[y] ^ self.under[y - FIRST]) & ~side
                total += d.bit_count()
                n = (d & ~(wide[y - 1] | wide[y] | (wide[y + 1] if y < 191 else 0))).bit_count()
                if y in FLOOR:
                    floor += n
                else:
                    out += n
            c['dots of the original\'s figures'] += total
            c['of these the shadow on the floor (report)'] += floor
            c['of these beside the painting (report)'] += out
            c['worst picture, dots beside (most)'] = max(c['worst picture, dots beside (most)'], out)
            if out > 60:                            # not-address: dots
                self.fail('a painting does not lie on its figure', '%d of %d dots' % (out, total), w.shown[:4])

    # "Painted scenery"
    def layer2(self):
        """Layer 2 as shown: 256 x 192 colours, in two halves of their nine bits; and its numbers"""
        nx = self.two.nx
        if not nx.l2on:
            return None
        if nx.nr.get(0x14) != KEYCOL or nx.nr.get(0x70, 0) or nx.l2win != [0, 255, 0, 191] or nx.nr.get(0x16, 0) or nx.nr.get(0x17, 0):
            self.fail('Layer 2 is set up another way')
        px = b''.join(nx.page(2 * nx.nr[0x12] + k) for k in range(6))
        hi, lo = (bytes((v or 0) >> 1 for v in nx.pals[1]), bytes((v or 0) & 1 for v in nx.pals[1]))
        return px.translate(hi), px.translate(lo)

    def sides(self, rows):
        """The parts that every scene has, over the lines of one: serpents, marks, score line"""
        look, w, m = self.scenes.look, self.w, self.m
        for k, x in enumerate((0, 232)):            # not-address: columns of dots
            for y, r in enumerate(look.heads[('left', 'right')[k], w.heads[k]], 11):       # not-address: a serpent's first line
                rows[y][x:x + 24] = r               # not-address: dots across
        put = lambda cell, row, col: [rows[row * 8 + j].__setitem__(col * 8 + i, cell[8 * j + i]) for j in range(8) for i in range(8) if cell[8 * j + i]]
        for col, ch in w.marks.items():
            glyph = bytes(m[SCREEN + (y << 8) + col] for y in range(8))
            if self.scenes.glyph.get(glyph, 0) != ch and glyph != bytes(m[FONT + 8 * (ch - 0x30):FONT + 8 * (ch - 0x2F)]):
                self.fail('a mark on the original\'s screen is not the one printed', col, ch)
            n = {0x3A: 2, 0x3B: 1, 0x3C: 0}[ch]     # none, half, whole
            out = {0: 1, 31: 30, 30: 29}.get(col)
            alone = (w.marks.get(1), w.marks.get(2)) == (0x3A, 0x3A) if col == 0 else (w.marks.get(30), w.marks.get(31)) == (0x3A, 0x3A) if col == 29 else False
            del out
            put(look.marks[3 if alone and n == 0 else n], 0, col)
            self.c['life marks compared'] += 1
        for col in SCORE:
            glyph = bytes(m[SCREEN + (y << 8) + 5 * 32 + col] for y in range(8))
            ch = self.scenes.glyph.get(glyph)
            if self.begin and col not in w.score:       # a part of the recording: printed before it, and not yet again
                continue
            if ch is not None and 0x30 <= ch < 0x3A:
                put(look.letters[ch - 0x30], 5, col)
                self.c['digits compared'] += 1

    def compare(self, rows, more, what):
        """rows: palette numbers; more: [(place, colour)] over them. -> the same as Layer 2?"""
        want = b''.join(rows)
        hi, lo = (bytearray(want.translate(t)) for t in self.scenes.table)
        for at, v in more:
            hi[at], lo[at] = v >> 1, v & 1
        got = self.layer2()
        if got is None:
            return self.fail('Layer 2 is off')
        if KEYCOL in got[0]:
            self.fail('Layer 2 has a hole')
        if (hi, lo) != got:
            k = next(k for k in range(len(hi)) if hi[k] != got[0][k] or lo[k] != got[1][k])
            return self.fail('the painted picture is another', what, 'line %d, column %d: %02X.%d, wanted %02X.%d' % (k // 256, k % 256, got[0][k], got[1][k], hi[k], lo[k]))
        self.c['dots of Layer 2 compared'] += len(hi)

    def ready(self):
        if self.scenes is None:
            self.scenes = Scenes(self.m, self.w.paint.look)
        return self.scenes

    def painted_scenery(self, k, now):
        q = self.ready()
        line = lambda y: now[line_at(y) - SCREEN + 2:line_at(y) - SCREEN + 30]
        blank = lambda b: not any(b[1:-1])          # the first two rows keep a cell of the frame at either end
        if k in (COPY, STAR):
            clean = self.w.clean or bytes(self.m[BUF:BUF + BUFSIZE])
            seen = {y: line(y) if y < FIRST else clean[(y - FIRST + 4) * 32 + 2:(y - FIRST + 4) * 32 + 30] for y in LINES}
            found = [n for n in q.names if all(seen[y] == q.line[n][y] for y in LINES)]
            if len(found) != 1:
                return self.fail('the original shows a scenery that is not known', found)
            self.c['scene: ' + found[0]] += 1
            rows = [bytearray(r) for r in q.bg[found[0]]]
            self.sides(rows)
            self.compare(rows, (), found[0])
        got = self.layer2()
        if got is None:
            return
        mine = [got[0][y * 256 + 16:y * 256 + 240] + got[1][y * 256 + 16:y * 256 + 240] for y in LINES]      # not-address: the window's dots
        lines = [line(y) for y in LINES]
        if k not in (COPY, STAR, None) and self.lines:
            for y in LINES:
                i = y - LINES[0]
                if lines[i] == self.lines[i] and k != WINDOWS:
                    ok = mine[i] == self.l2[i] or blank(lines[i])
                else:
                    ok = False
                if not ok:
                    names = [n for n in q.names if lines[i] == q.line[n][y]] + ['menu'] * blank(lines[i])
                    ok = any(self.window(q.bg[n][y]) == mine[i] for n in names)
                if not ok:
                    self.fail('a line of the painted scenery is not the one the original has now', NAMES[k], 'line %d' % y)
            self.c['lines of a change compared'] += len(lines)
        self.l2, self.lines = mine, lines

    def window(self, row):
        hi, lo = self.scenes.table
        return bytes(row[16:240]).translate(hi) + bytes(row[16:240]).translate(lo)

    def page_look(self):
        """A page of text, all of it at one step"""
        q, w, m = self.ready(), self.w, self.m
        rows, more = [bytearray(r) for r in q.bg[w.page]], []
        self.sides(rows)
        if w.page == 'opening':                     # the original takes its colours away in steps; the painting stays until its lines are cleared
            return self.compare(rows, more, 'the opening picture')
        for row in range(7, 22):                    # not-address: cell rows of the window
            for col in range(3, 29):
                a = SCREEN + (row >> 3 << 11) + (row & 7) * 32 + col
                g = bytes(m[a + (y << 8)] for y in range(8))
                if not any(g):
                    continue
                ch = w.codes.get((row, col))        # the game's 0 and O have the same dots: its own code says which
                if ch is None or bytes(m[FONT + 8 * (ch - 0x30):FONT + 8 * (ch - 0x2F)]) != g:
                    ch = q.glyph.get(g)
                if ch is None:
                    return self.fail('a character that is not known', row, col, g.hex())
                ink = m[ATTR + row * 32 + col] & 7
                if w.step in (0, 7) and bool(ink) != bool(w.step):      # not-address: between them a row of a darker colour goes sooner than the others
                    self.fail('the original\'s text is not at step %d' % w.step, row, col, ink)
                if not w.step:
                    continue
                n = ch - 0x30 if ch < 0x3A else ch - 0x41 + 10 if 0x41 <= ch < 0x5B else {0x3F: 42, 0x5B: 48, 0x40: 48}.get(ch)     # not-address: the font's order
                if n is None:
                    return self.fail('a character without a painting', '%02X' % ch)
                warm = row == WARMROW or col >= WARMCOL
                cell = q.look.letters[n + bp.LETTERS * warm]
                for k, v in enumerate(cell):
                    if v:
                        rgb = tuple((x * (7 - w.step) + z * w.step) // 7 for x, z in zip(q.look.dark, q.look.palette[v]))
                        more.append(((row * 8 + k // 8) * 256 + col * 8 + k % 8, nine(rgb)))
                self.c['characters of pages compared'] += 1
        self.c['steps of pages compared'] += 1
        self.compare(rows, more, 'a page at step %d' % w.step)
        self.painted_scenery(None, bytes(m[SCREEN:SCREEN_END]))          # what the next change of a line begins with

    def ending(self):
        """What the whole play says"""
        c, worst, best = self.c, 0, 0
        c['bytes of the ROM read as data (report)'] = len(self.rom)
        for k in range(len(self.pace) - LOOPS):
            part = self.pace[k:k + LOOPS]
            r = sum(p[2] for p in part) / (FRAME_T * max(1, sum(p[1] for p in part)))
            worst, best = max(worst, r), min(best, r)
        c['worst second, per mille slower (report)'], c['fastest second, per mille faster (report)'] = round(1000 * worst), round(-1000 * best)
        for t, n in enumerate(self.own_dots):       # the clash fix: a tile two figures share has the colour of one of them
            if n > 3000:                            # not-address: dots: enough to say so
                c['of 1000 dots in their own colour, figure %d (report)' % t] = 1000 * self.own_colour[t] // n
                if self.own_colour[t] * 2 < n:
                    self.fail('a figure is not in its colour', '%d: %d of %d dots' % (t, self.own_colour[t], n))
        if worst > 0.03 or best < -0.03 and not self.speed:
            self.fail('the pace is another', '%.3f to %.3f' % (best, worst))


def play(check, rzx=None, stop=None, z80=None, frames=0, keys=None):
    """-> (Counter, examples). The recording, or the snapshot with keys"""
    from . import simrun
    try:
        if rzx:
            check.c['frames'] = simrun.play_rzx(str(rzx), check, stop=stop, keep_snapshots=True)
        else:
            check.c['frames'] = simrun.free_run(str(z80), frames, check, keys=keys)[0]
        check.ending()
    except Done:
        check.c['frames'] = check.frame
        check.ending()
    except Enough:
        check.c['frames'] = check.frame
    for k, v in check.two.dead.items():
        check.c['registers that nobody reads, %s (report)' % k] = v
    for k, v in check.two.t.items():
        check.c['T more, all: %s (report)' % k] = v
    return check.c, check.ex
