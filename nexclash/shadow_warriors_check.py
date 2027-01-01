"""The proof of nexclash/shadow_warriors.py: beside the replay of the original the hooks run on a model of the Next, at every figure and every copy.
Every picture the build shows (the scenery without figures + the sprite layer) must be, dot for dot, the scenery alone outside the figures' silhouettes and the
original's inside them; the silhouettes are worked out here a second time, on whole graphics (silhouette()). Nothing of the game's memory may change."""
import collections
import random

from . import figpaint, hooklib, hwaddr, lookcheck, rzx, shadow_warriors as G, spritecheck
from .sk import rw_simulator

PC, SP, TT = 24, 12, 25
S, PAGE = G.S, G.PAGE
END = S('local.pool.end')
PLOT, COPY, MAP, LOAD, ROW = S('plotter.entry'), S('copier.entry'), S('map.cells'), S('local.round.load'), S('local.copy.row')
KEYS, FADE, PAUSE = S('keys.read'), S('local.view.fade'), S('local.pause.call')
UNPACK, UNPACKED, UNPACKER = S('local.round.unpack'), S('local.round.unpack') + 3, S('local.unpacker')
MAPPED = MAP + 0x41                     # not-address: the RET of the map routine: the table is made, no figure in it
VIEW_W, VIEW_H = 27, 14                 # cells
HOME = {0: 0xFF, 1: 0xFF, 5: 5}         # not-address: the slots the hooks change and what the game has there
STOP = 0x0038                           # not-address: where a hook's end is caught
INKS = [0, 5, 0x140, 0x145, 0x28, 0x2D, 0x168, 0x16D, 0, 7, 0x1C0, 0x1CF, 0x38, 0x3F, 0x1F8, 0x1FF]           # not-address: 9-bit colours


MASKS = (G.MASK_PAGE, G.MASK_PAGE + 1, G.RING_PAGE, G.RING_PAGE + 1)
FRAME = 70908                           # not-address: T a frame of a 128K
TABLES = (0x8172, 0x829E, 0x84C8, 0x85CA, 0x88D2, 0x8AE4, 0x8CC8, 0x8EB6)       # not-address: where a round's tables of graphics may be
AS_THEY_ARE = (0x84C8, 0x8CC8)          # not-address: the tables of things: their black is their own shade, smoke and shadow
HAND = {S('local.graphic.fire'): (11, lambda x, y: x >= 8 or x == 7 and y >= 3), S('local.graphic.fire.second'): (11, lambda x, y: x >= 8 or x == 7 and y >= 3),       # the smoke of the flame
        S('local.graphic.platform'): (20, lambda x, y: True)}        # the platform on chains; graphic: its height, the cells whose black stays
UNPACK_T = {0: 12357535, 1: 11395730, 2: 11638913, 3: 12385536, 4: 12620436, 5: 12315945, 0x80: 5635184, 0x81: 5951038, 0x82: 5938016,
            0x83: 5635246, 0x84: 5951110, 0x85: 6188793}        # not-address: T of the game's unpacker without the 128K's memory waits, by round
COPY_LEFT, COPY_END = 0xF7F0, 0xF7F6     # not-address: in the copier: an operand it writes, the rows left; behind its last row
ROW5 = 320                              # not-address: the copy's step behind row 5, in video lines from the interrupt it waits for (OverSpec, 0.5 and 0.6 alike)
REST = 231                              # not-address: and the original's time from there to the copy's end
SHOWN = 77                              # not-address: sixteenths of a line: what the hooks take of an update beside it (the engine's SHOWN)
UNPACK_LINES = {1: 61142, 5: 66119, 0x80: 30324}                # not-address: and with them, in video lines, as the recording shows it


def _np():
    import numpy
    return numpy


def cells(mem, g):
    """A graphic's stream -> (width, height, {(column, row): stream address}), None if there is none at g. mem: 64K"""
    w, h, p, out = mem[g], mem[g + 1], mem[g + 2] | mem[g + 3] << 8, {}
    if not (0 < w <= 17 and 0 < h <= 21 and 0x81 <= p >> 8 <= 0x90):
        return None
    for y in range(h):
        x = 0
        while x < w:
            e = mem[p] | mem[p + 1] << 8
            x += e & 7
            if x < w and e >> 8:
                out[x, y] = p
            p, x = p + 2, x + 1
            if x > w or e >> 15:
                break
    return w, h, out


def tables(mem):
    """{graphic: its table} of a round: a table ends where its first stream begins"""
    out = {}
    for b in TABLES:
        n = (mem[b + 2] | mem[b + 3] << 8) - b
        if 0 < n <= 96 and n % 4 == 0:
            out.update({g: b for g in range(b, b + n, 4)})
    return out


def grown(a, edge):
    """The dots of a and their eight neighbours; edge: what lies beyond the picture"""
    np = _np()
    q = np.pad(a, 1, constant_values=edge)
    out = np.zeros_like(a)
    for dy in range(3):
        for dx in range(3):
            out |= q[dy:dy + a.shape[0], dx:dx + a.shape[1]]
    return out


def sea(wall):
    """The dots without a wall that steps up, down, left and right reach from beyond the picture"""
    np = _np()
    free, at = np.pad(~wall, 1, constant_values=True), None
    now = np.zeros_like(free)
    now[0] = True
    while at is None or (now != at).any():
        at = now.copy()
        now[1:] |= at[:-1]
        now[:-1] |= at[1:]
        now[:, 1:] |= at[:, :-1]
        now[:, :-1] |= at[:, 1:]
        now &= free
    return now[1:-1, 1:-1]


def silhouette(mem, g, table, thin=False):
    """A graphic -> five pictures of its dots: ink, the black that stays, all black of the original, the cells' colour bytes, the outline (part of the
    black that stays); None if there is none"""
    np, c = _np(), cells(mem, g)
    if c is None:
        return None
    w, h, c = c
    ink, black, own = np.zeros((h * 8, w * 8), bool), np.zeros((h * 8, w * 8), bool), np.zeros((h * 8, w * 8), np.uint8)
    by_hand = np.zeros((h * 8, w * 8), bool)
    for (x, y), p in c.items():
        q = (mem[p] | mem[p + 1] << 8) & 0x7FF8              # not-address: a mask, the cell's first byte
        at = mem[S('local.cell.attrs') + (q - S('local.cell.pictures')) // 8]
        d = np.unpackbits(np.frombuffer(bytes(mem[q:q + 8]), np.uint8).reshape(8, 1), axis=1) == 1
        part = np.s_[y * 8:y * 8 + 8, x * 8:x * 8 + 8]
        black[part], own[part] = ~d, at
        if at != 0x40:
            ink[part] = d
        by_hand[part] = table in AS_THEY_ARE or g in HAND and HAND[g][0] == h and HAND[g][1](x, y)
    out = sea(grown(ink, False))
    ring = grown(out, True) & black & ~out & ~by_hand
    return ink, black & (~out | by_hand) & ~(ring & thin), black, own, ring & (not thin)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0, 1 and 5, the sprites' palette and the patterns by halves"""

    def __init__(self, sim, patch, rom, **k):
        self.lib = {2 * b + i: bytearray(d[PAGE * i:PAGE * (i + 1)]) for b, d in patch.extra_banks.items() for i in (0, 1)}
        self.rom, self.slots = rom, dict(HOME)
        self.lib[HOME[5]] = bytearray(PAGE)
        self.colour, self.at, self.half = [0] * 256, 0, None
        self.interrupt = None                   # when the frame's interrupt came (line 248), if the beam's place is known: behind row 5 of the copy
        self.watch = False                      # writes to what is on show are looked at
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = mem[at:at + PAGE]
        if s == 5 and old == HOME[5]:
            self.lib[old][:] = now
        elif old != 0xFF:
            self.lib[old][:] = now
        elif bytes(now) != self.rom[at:at + PAGE]:
            self.c['the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51, 0x55):
            self.slot_to(reg - 0x50, v)
        elif reg == 0x40:
            self.at, self.half = v, None
        elif reg == 0x44:
            if self.half is None:
                self.half = v
            else:
                if self.nr.get(0x43, 0) & 0x70 == 0x20:
                    self.colour[self.at] = self.half << 1 | v & 1
                self.at, self.half = self.at + 1 & 255, None

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.pidx % 128 == 0:
                self.c['patterns'] += 1
                if self.watch and self.pidx >> 7 in self.on_show():
                    self.c['a pattern of the picture on show is changed!' if self.in_view() else 'patterns of the picture before, changed behind the view'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF
        else:
            if port & 255 == 0x57 and self.watch and self.nr.get(0x15, 0) & 1 and self.in_view():
                self.c['a sprite is changed while the beam is in the view!'] += 1
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def in_view(self):
        """Is the beam in lines 80 to 191, or can it be? It is known behind row 5 of the copy only"""
        return self.interrupt is None or 80 <= (248 + (self.now() - self.interrupt) / 228) % 311 < 192          # not-address

    def read_port(self, regs, port):
        keys = getattr(self, 'keys', None)
        if keys and port & 1 == 0:                      # one state of the keyboard a read: {half-row address: bits down}; the last stays
            now = keys[0] if len(keys) == 1 else keys.pop(0)
            return 0xFF & ~sum(v for row, v in now.items() if not port >> 8 & (row ^ 0xFF))
        return getattr(self, 'pad', 0) if port & 255 == 0x1F else hooklib.NextModel.read_port(self, regs, port)

    def on_show(self):
        """The halves of the patterns that the sprites have which are seen now"""
        return {(a[3] & 63) * 2 + (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80} if self.nr.get(0x15, 0) & 1 else set()

    def layer(self):
        """The view's 112 x 216 dots: 9-bit colours of the sprites, -1 where none is"""
        return self.area()[112:224, 48:264]

    def area(self):
        """The same of the whole 256 x 320 that sprites reach"""
        np = _np()
        area = np.full((192 + 64, 320 + 32), -1, np.int32)
        if not self.nr.get(0x15, 0) & 1:
            return area[:, :320]
        pal, clear = np.array(self.colour), self.nr.get(0x4B, 0xE3) & 15
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x06:
                raise ValueError('a sprite of another kind: %s' % a)
            n, x, y = (a[3] & 63) * 2 + (a[4] >> 6 & 1), a[0] + 256 * (a[2] & 1), a[1]
            b = np.frombuffer(bytes(self.pattern[128 * n:128 * n + 128]), np.uint8).reshape(16, 8)
            d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
            if a[2] & 8:
                d = d[:, ::-1]
            part = area[y:y + 16, x:x + 16]
            d = d[:part.shape[0], :part.shape[1]]
            part[:] = np.where(d == clear, part, pal[(a[2] & 0xF0) + d])
        return area[:, :320]


def view(mem):
    """The picture the copier makes of the table: 112 x 216 dots of 9-bit colours"""
    np = _np()
    inks, m = np.array(INKS), np.frombuffer(bytes(mem), np.uint8)
    cells = S('local.view.cells') + np.arange(VIEW_H)[:, None] * 74 + np.arange(VIEW_W) * 2
    at = m[S('local.view.attrs') + np.arange(VIEW_H)[:, None] * 42 + np.arange(VIEW_W)]
    ptr = m[cells].astype(np.int32) | m[cells + 1].astype(np.int32) << 8
    dots = np.unpackbits(m[ptr[:, :, None] + np.arange(8)], axis=2).reshape(VIEW_H, VIEW_W, 8, 8)
    ink, paper = inks[(at & 7) + (at >> 3 & 8)], inks[(at >> 3 & 7) + (at >> 3 & 8)]
    return np.where(dots == 1, ink[:, :, None, None], paper[:, :, None, None]).transpose(0, 2, 1, 3).reshape(112, 216)


def figure(ram, r):
    """The figure the plotter is called for: graphic, column, row, colour byte. ram: from 0x4000 on"""
    ix, y = (r[8] << 8 | r[9]) - hwaddr.SCREEN, ram[(r[8] << 8 | r[9]) + 7 - hwaddr.SCREEN]
    return r[10] << 8 | r[11], ram[ix + 6], y - 256 if y & 0x80 else y, ram[ix + 3]


def wraps(ram, r):
    """The view's cells a figure drawn past the table's right end reaches in the next row (37 cells a row, the view from the tenth on)"""
    x, w = ram[(r[8] << 8 | r[9]) + 6 - hwaddr.SCREEN], ram[(r[10] << 8 | r[11]) - hwaddr.SCREEN]
    return {(col - 47, row + 1) for col in range(47, x + w) for row in range(r[2], min(r[2] + r[3], VIEW_H - 1))}


class Checker:
    def __init__(self, patch, collect=0, thin=False, rules=None):
        """thin, rules: what the picture is to look like (nothing is asked of the patch): no outlines; a paint file's figures"""
        self.thin, self.rules, self.painted = thin, rules or {}, bool(rules)
        self.patch, self.c, self.ex, self.collect, self.states = patch, collections.Counter(), {}, collect, []
        self.rom = patch.altrom_low[1] + patch.page
        self.sim = rw_simulator()(bytearray(self.rom + bytes(0xC000)), {}, config={'int_active': 0})      # not-address: the size of the RAM
        self.mem = self.sim.memory
        self.next = Next(self.sim, patch, self.rom, t_line=228, lines=311)
        self.wait = patch.syms['hlib_pace_wait']
        self.clean, self.most = None, collections.Counter()
        self.shapes, self.where, self.drawn = {}, None, []
        self.seen, self.own_dots = spritecheck.Passes(), lookcheck.Own()
        self.skip_wait, self.waits, self.wrapped = True, [], set()
        self.next.watch, self.owes, self.margin, self.longest = type(self) is Checker, 0, [], 0
        self.times = []                                 # each figure's own time and the time asked for, in sixteenths of a line

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if self.c[k + '!'] <= 5:
            self.ex.setdefault(k, []).append(info)

    def shape(self, mem, g):
        """silhouette() of a round's graphic, made once a round. mem: 64K"""
        if self.where is None:
            self.where = tables(mem)
        if g not in self.shapes:
            self.shapes[g] = silhouette(mem, g, self.where.get(g), self.thin)
        return self.shapes[g]

    def judge(self, got, clean, want, plots, wrapped, mem, *info):
        """got: the build's picture, clean: the scenery alone, want: the original's, plots: (graphic, column, row, colour byte) of the figures in their order"""
        np, c = _np(), self.c
        pic, inks, m = clean.copy(), np.array(INKS), mem
        mine, its = np.full(clean.shape, -1), np.full(clean.shape, -1)          # which figure a dot is of: by the silhouettes, by the original's cells
        for n, (g, x, y, col) in enumerate(plots):
            f = self.shape(m, g)
            if f is None:
                self.fail('a figure that is no graphic', hex(g))
                continue
            ink, black, old, own, ring = f if not col & 15 else tuple(a[:, ::-1] for a in f)
            t = np.array([m[S('local.ink.table') + (col >> 4 & 7) * 8 + i] & 7 if i else 0 for i in range(8)])
            entry = np.array([t[i & 7] + (8 if i & 8 and t[i & 7] else 0) for i in range(16)])          # palette entry -> colour of the ULA
            t, dark = entry[(own & 7) + np.where((own & 0x40 != 0) & (own & 7 != 0), 8, 0)], np.zeros(ink.shape, np.int32)
            if self.painted:
                look = figpaint.rule_for(self.rules, next(k for a, k in G.TABLES if g < a))
                if look.get('body', 7) != 7:
                    t = np.full(ink.shape, entry[look['body']])
                if look.get('inside', 8) != 8:
                    dark[:] = inks[entry[look['inside']]]
                line = look.get('outline', 1)
                dark[ring] = 0 if line < 2 else inks[entry[line]]
                black = black & ~(ring & (line == 0))
            top, left = y * 8, (x - 10) * 8
            a = np.s_[max(top, 0):max(min(top + ink.shape[0], 112), 0), max(left, 0):max(min(left + ink.shape[1], 216), 0)]
            b = np.s_[a[0].start - top:a[0].stop - top, a[1].start - left:a[1].stop - left]
            if a[0].stop <= a[0].start or a[1].stop <= a[1].start:
                continue
            pic[a] = np.where(ink[b], inks[t[b]], np.where(black[b], dark[b], pic[a]))
            mine[a] = np.where(ink[b] | black[b], n, mine[a])
            its[a] = np.where(ink[b] | old[b], n, its[a])
        for col, row in wrapped:                        # what the original draws of a figure past a row's end, at the other side of the next
            its[row * 8:row * 8 + 8, col * 8:col * 8 + 8] = 999
        c['pictures compared'] += 1
        c['dots compared'] += got.size
        in_cells = lambda q: q.reshape(VIEW_H, 8, VIEW_W, 8).any((1, 3))     # noqa: E731
        beside = mine < 0
        shared = in_cells(beside) & in_cells(~beside)
        c['cells a figure shares with the scenery'] += int(shared.sum())
        c['of them, scenery dots changed: build'] += int((shared & in_cells(beside & (got != clean) & (its < 999))).sum())
        c['of them, scenery dots changed: original'] += int((shared & in_cells(beside & (want != clean) & (its < 999))).sum())
        c['dots of figures'] += int((mine >= 0).sum())
        c['dots of scenery the original has black'] += int(((mine < 0) & (its >= 0) & (its < 999)).sum())
        c['dots of a figure under another one\'s black'] += int(((mine >= 0) & (its > mine) & (its < 999)).sum())
        for k, bad in (('a picture differs from the silhouettes\'', got != pic),
                       ('a figure\'s dot is not the original\'s', (mine >= 0) & (its == mine) & (got != want)),
                       ('scenery without a figure is not the original\'s', (its < 0) & (got != want)),
                       ('scenery beside a figure is not the scenery', (mine < 0) & (got != clean))):
            if bad.any() and not (self.painted and 'original' in k):
                ys, xs = np.nonzero(bad)
                self.fail(k, *info, int(bad.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), len(plots))
        return mine, its

    def unpack(self, regs, mem, turns=None):
        """The round load's CALL of the unpacker, mem: the memory behind it (0x4000 on). What the patch has at the site runs; the game's own unpacker is
        stepped over: its time at the speed the hook has set, its registers thrown away. -> the time of it all in T of 3.5 MHz"""
        at = dict((a, new) for a, _old, new in self.patch.sites).get(UNPACK)
        self.where, self.shapes = None, {}
        if at is None:
            return None
        a, ram, sp = regs[0], bytearray(mem), regs[SP] - 2
        ram[sp - hwaddr.SCREEN:sp - 0x3FFE] = UNPACKED.to_bytes(2, 'little')
        self.skip = (UNPACKER, UNPACK_T.get(a, 6000000) if turns is None else turns)
        t = self.next.now()
        R = self.run(at[1] | at[2] << 8, [sp if i == SP else v for i, v in enumerate(regs)], ram, {UNPACKED}, 30000000)
        self.skip, took = None, self.next.now() - t
        want = bytearray(ram)
        src, n = S('local.round.source') - hwaddr.SCREEN, 200          # the game's next instructions put these back, too
        want[src:src + n] = ram[S('local.tile.pool') - hwaddr.SCREEN:S('local.tile.pool') - hwaddr.SCREEN + n]
        self.same('unpack', want, sp + 2)
        if R[SP] != sp + 2 or list(R[8:12]) != [0x5A] * 4 or list(R[16:24]) != [0xA5] * 8:
            self.fail('unpack: registers', hex(R[SP]), list(R[8:12]), list(R[16:24]))
        self.left = list(R)
        self.c['unpack'] += 1
        return took

    def run(self, pc, regs, mem, stops, limit=4000000):
        """The build's code from pc on the game's memory -> its registers and where it stopped"""
        m, sim, R = self.mem, self.sim, self.sim.registers
        self.next.real = begun = self.next.now()
        m[hwaddr.SCREEN:] = mem
        for i in range(min(len(regs), 28)):             # with IFF and IM
            R[i] = regs[i]
        R[PC] = pc
        ops, n, wait, skip = sim.opcodes, 0, self.wait, getattr(self, 'skip', None)
        self.next.t_last = R[TT]
        while True:
            p = R[PC]
            if p == wait and self.skip_wait and self.next.slots[0] == G.HOOK_PAGE:         # the wait itself: noted and left out
                self.waits.append(R[6] << 8 | R[7])
                self.times.append(((self.next.now() - begun) / 228 * 16, R[6] << 8 | R[7]))
                R[PC] = m[R[SP]] | m[R[SP] + 1] << 8
                R[SP] += 2
                continue
            if skip and p == skip[0]:
                R[TT] += skip[1]
                for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
                    R[i] = 0x5A
                for i in range(16, 24):
                    R[i] = 0xA5
                R[PC] = m[R[SP]] | m[R[SP] + 1] << 8
                R[SP] += 2
                continue
            if p in stops and n:
                break
            ops[m[p]]()
            n += 1
            if n > limit:
                self.fail('a hook does not end', hex(pc), hex(R[PC]))
                break
        return R

    def same(self, what, mem, sp):
        """Nothing of the game's memory is changed but the stack's dead bytes"""
        if self.next.slots != HOME:
            self.fail(what + ': a page is left in a slot', dict(self.next.slots))
        if self.next.nr[7]:
            self.fail(what + ': the speed is not given back', self.next.nr[7])
        now = self.mem[hwaddr.SCREEN:]
        if now != mem:
            bad = [a + hwaddr.SCREEN for a in range(len(mem)) if now[a] != mem[a] and not sp - 8 <= a + hwaddr.SCREEN < sp]
            if bad:
                self.fail(what + ': the game\'s memory changed', [hex(a) for a in bad[:6]])

    def show(self, regs, ram, stops, *info):
        """The copy's step behind row 5 -> the registers. The two bytes it writes into the copier are looked at and taken back in self.mem"""
        debt, at = self.patch.syms['v_pace'] + 4, S('local.copy.row') + 1                                   # lib/hlib_pace.asm: + 4 is the debt; the runs leave the waits out
        self.next.lib[G.HOOK_PAGE][debt:debt + 2] = bytes(2)
        self.next.interrupt = self.next.now() - ROW5 * 228
        R = self.run(self.patch.syms['t_row'], regs, ram, stops)
        self.next.interrupt = None
        if self.mem[at:at + 2] != self.patch.syms['t_fast'].to_bytes(2, 'little'):
            self.fail('the rows behind row 5 do not go to the hook', *info)
        self.mem[at:at + 2] = ram[at - hwaddr.SCREEN:at - 0x3FFE]
        self.speed = self.next.nr[7]                                                                        # rest() goes on with it
        self.next.set_speed(0)
        return R

    def rest(self, regs, ram, sp, begun, *info):
        """The copy from its step behind row 5 to its end, the build's and the original's own code on the same table: the beam does not come to a row before
        it is there, the end is when the original's is, memory and registers are the original's"""
        site, end = S('local.copy.row'), COPY_END
        its, regs = bytearray(ram), list(regs)
        regs[SP], regs[22], regs[23], regs[20], regs[21] = sp, *(S('local.view.attrs') - 12 + 6 * 42).to_bytes(2, 'big'), *(hwaddr.ATTR + 16 * 32).to_bytes(2, 'big')
        its[COPY_LEFT - hwaddr.SCREEN:COPY_LEFT - 0x3FFE] = b'\0\x09'
        mine = bytearray(its)
        new = dict((a, n) for a, _old, n in self.patch.sites)[site]
        mine[site - hwaddr.SCREEN:site - hwaddr.SCREEN + len(new)] = new
        want = bytearray(mine)
        mine[site - 0x3FFF:site - 0x3FFD] = self.patch.syms['t_fast'].to_bytes(2, 'little')
        waits, self.skip_wait, pc, R, left = self.skip_wait, False, site + 3, regs, []
        self.next.set_speed(self.speed)
        for row in range(6, 15):
            R = self.run(pc, list(R), mine, {site, end})
            mine, pc = bytes(self.mem[hwaddr.SCREEN:]), R[PC]
            if row < 14:
                left.append(311 - 248 + 80 + 311 + 8 * row - ROW5 - (self.next.now() - begun) / 228)          # not-address: the beam at the row's first line
        self.skip_wait, took = waits, (self.next.now() - begun) / 228
        self.margin.append((min(left), took, *info))
        if pc != end or R[SP] != sp + 8 * 74:
            self.fail('the copy does not come to its end', *info, hex(pc), hex(R[SP]))
        if min(left) < 20:
            self.fail('the beam overtakes the copy', *info, [round(v) for v in left])
        if not REST - 4 < took < REST + 1:              # a little sooner: what the hooks take beside the copy (SHOWN) goes off its time
            self.fail('the copy ends at another time than the original\'s', *info, '%.1f lines' % (took - REST))
        self.same('the copy\'s end', mine, 0)                   # the speed and the pages
        self.run(site, regs, its, {end})
        got = bytearray(self.mem[hwaddr.SCREEN:])
        got[site - hwaddr.SCREEN:site - hwaddr.SCREEN + len(new)] = want[site - hwaddr.SCREEN:site - hwaddr.SCREEN + len(new)]
        bad = [a + hwaddr.SCREEN for a in range(len(got)) if got[a] != mine[a] and not sp - 8 <= a + hwaddr.SCREEN < sp + 8 * 74]
        if bad:
            self.fail('the copy\'s end is not the original\'s', *info, [hex(a) for a in bad[:6]], len(bad))
        self.c['copies followed to their end'] += 1


def verify(patch, rzx_path, stop=None, collect=0, progress=None, first=0, thin=False):
    """first: the frame from which pictures are compared (the hooks run from the round's load before it on)"""
    k = Checker(patch, collect, thin)
    y, c = patch.syms, k.c
    fr = [0]
    k.moments = collections.defaultdict(list)           # for exits()
    sig = {ROW: G.T.expected('local.copy.row')[:3], KEYS: G.T.expected('keys.read')[:3], FADE: G.T.expected('local.view.fade')[:3], PAUSE: G.T.expected('local.pause.call')[:3],
           PLOT: G.T.expected('plotter.entry')[:3], COPY: G.T.expected('copier.entry')[:3], MAPPED: b'\xc9\xe5\xc5', LOAD: G.T.expected('local.round.load')[:3],
           UNPACK: G.T.expected('local.round.unpack')[:3], UNPACKED: G.T.expected('local.round.unpack')[3:5] + b'\xed'}
    call = [None]
    np = _np()
    rev = S('local.mirror.table') + 0x90
    k.on, k.late, k.rows = first == 0, [], []

    def on(pc, sim):
        m, r = sim.memory, sim.registers
        if bytes(m[pc + i] for i in range(3)) != sig[pc]:
            return
        if m[rev] == 0x33:                              # the original's wrong byte put right: then its picture is the build's
            m[rev] = 0x09
        moment(k.moments, pc, m, r, fr[0])
        if pc in (ROW, KEYS, FADE, PAUSE):
            return
        if pc == LOAD:
            k.on = k.on or fr[0] >= first - 3000
            if k.on:
                ram = bytearray(m[a] for a in range(hwaddr.SCREEN, 0x10000))
                regs = list(r)
                R = k.run(y['t_load'], regs, ram, {G.S('local.round.load') + 3, m[r[SP]] | m[r[SP] + 1] << 8})
                k.same('load', ram, r[SP])
                same = (0, 1, 8, 9, 10, 11, *range(16, 24))     # A = the round, + 0x80 its second part; HL, DE and BC are the site's own next loads
                if [R[i] for i in same] != [r[i] for i in same] or R[6] << 8 | R[7] != S('local.round.source') or R[SP] != r[SP] + 2:
                    k.fail('load: registers', fr[0], [hex(v) for v in R[:13]], [hex(v) for v in r[:13]])
                c['load'] += 1
            return
        if pc == UNPACK:
            call[0] = list(r), fr[0] * FRAME + r[TT]
            return
        if not k.on:
            return
        if pc == UNPACKED:
            ram = bytes(m[a] for a in range(hwaddr.SCREEN, 0x10000))
            took = k.unpack(call[0][0], bytearray(ram))
            k.moments[pc].append((ram, list(r), k.left))
            if took is not None:
                late = (took - (fr[0] * FRAME + r[TT] - call[0][1])) / 228
                k.late.append(late)
                if abs(late) > 200:                     # less than a frame in two to four seconds
                    k.fail('a round\'s load takes another time', fr[0], '%.0f lines' % late)
            return
        if not c['load'] and not c['load at the start']:        # a recording that begins behind the load: the build has been through it
            ram = bytearray(m[a] for a in range(hwaddr.SCREEN, 0x10000))
            ram[r[SP] - 2 - hwaddr.SCREEN:r[SP] - hwaddr.SCREEN] = STOP.to_bytes(2, 'little')
            k.run(y['t_load'], [v if i != SP else r[SP] - 2 for i, v in enumerate(r)], ram, {STOP})
            c['load at the start'] += 1
        if pc == MAPPED:
            k.clean = view(bytes(m[a] for a in range(0x10000)))
            k.drawn, k.wrapped = [], set()
            return
        ram = bytearray(m[a] for a in range(hwaddr.SCREEN, 0x10000))
        if pc == PLOT:
            k.drawn.append(figure(ram, r))
            k.wrapped |= wraps(ram, r)
            ret = m[r[SP]] | m[r[SP] + 1] << 8
            R = k.run(y['t_plot'], r, ram, {ret, PLOT + 4})
            if R[PC] == PLOT + 4:
                k.fail('a figure the hooks cannot take', fr[0], [hex(v) for v in r[2:12]])
            elif R[SP] != r[SP] + 2:
                k.fail('plot: the stack', fr[0], hex(R[SP]), hex(r[SP]))
            k.same('plot', ram, r[SP])
            c['plot'] += 1
            if len(k.states) < collect and c['plot'] % 97 == 5:
                k.states.append((bytes(ram), list(r)))
        else:
            regs = list(r)
            sp = 0xC4BA + 5 * 74                        # not-address: SP behind row 5 of the table, less the CALL's two bytes
            regs[SP], regs[8], regs[9] = sp - 2, 0xC8, 0xE2 + 10
            at = sp - 2 - hwaddr.SCREEN
            ram[at:at + 2] = STOP.to_bytes(2, 'little')
            n = k.next.lib[G.HOOK_PAGE][y['v_n']]
            before, t0 = k.next.c['patterns'], k.next.now()
            R = k.show(regs, ram, {STOP}, fr[0])
            new, took = k.next.c['patterns'] - before, (k.next.now() - t0) / 228
            spare = sum(b - a for a, b in k.times) / 16     # of the figures' time
            for own, asked in k.times:                      # a wait is shorter by what is owed
                k.owes = max(k.owes + own - asked, 0)
            k.rows.append((took, n, new, k.owes / 16, spare, fr[0]))
            k.owes, k.times = max(k.owes + (took + 8 * 4.6 - REST) * 16 + SHOWN, 0), []
            k.most['sprites'], k.most['patterns'] = max(k.most['sprites'], n), max(k.most['patterns'], new)
            if R[SP] != sp or R[8] << 8 | R[9] != END or R[4] << 8 | R[5] != (m[END] | m[END + 1] << 8) or list(R[16:24]) != list(regs[16:24]):
                k.fail('copy: registers', fr[0])
            k.same('copy', ram, sp)
            if c['copy'] % 16 == 3 or took > k.longest:
                k.longest = max(k.longest, took)
                k.rest(R, ram, sp, t0, fr[0])
            c['copy'] += 1
            if k.clean is not None and fr[0] >= first:
                lay = k.next.layer()
                c['pictures where the original wraps a figure round'] += bool(k.wrapped)
                c['sprite dots'] += int((lay >= 0).sum())
                now = bytes(m[a] for a in range(0x10000))
                got, want = np.where(lay >= 0, lay, k.clean), view(now)
                mine, its = k.judge(got, k.clean, want, k.drawn, k.wrapped, now, fr[0])
                k.seen.add(fr[0], np.unique(mine[mine >= 0]).tolist(), np.unique(mine[(mine >= 0) & (lay >= 0)]).tolist())
                if c['pictures compared'] % 8 == 1:             # dot by dot once more as lists, an eighth of the pictures: ink as the original's screen shows it
                    for n, f in enumerate(k.drawn):
                        at = (mine == n) & (its == n)
                        k.own_dots.add(fr[0], next(name for a, name in G.TABLES if f[0] < a), np.flatnonzero(at & (got > 0)).tolist(), np.flatnonzero(at & (want > 0)).tolist())

    def frame(_s):
        fr[0] += 1
        if progress and fr[0] % 5000 == 0:
            progress(fr[0])
    n, err = rzx.trace(rzx_path, sig, on, stop=stop, on_frame_end=frame)
    c['frames'] = n
    if err:
        c['the replay lost its place!'] += 1
        k.ex['replay'] = err
    for a, v in k.next.c.items():
        if a.endswith('!') and 'shown pattern' not in a:
            c[a] += v
    c['most sprites'], c['most new patterns'] = k.most['sprites'], k.most['patterns']
    if k.margin:
        c['lines the copy is ahead of the beam, at least'] = round(min(k.margin)[0])
    if k.late:
        k.ex['loads: lines later than the original'] = [round(v) for v in k.late]
    verify.last = k
    return (c, k.ex, k.states) if collect else (c, k.ex)


# ---------------------------------------------------------------------------------------------- the registers behind the hooks

NAMES = dict(zip([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16, 17, 18, 19, 20, 21, 22, 23, 26, 27], "A F B C D E H L IXH IXL IYH IYL SP I A' F' B' C' D' E' H' L' IFF IM".split()))
HOOKS = {PLOT: 'plot', ROW: 'row', LOAD: 'load', UNPACKED: 'unpack', FADE: 'fade', KEYS: 'keys', PAUSE: 'pause'}
MUSIC = 0x5B8D                          # not-address: 0: a 48K, no music (its code is in another bank)


def moment(have, pc, m, r, frame):
    """Moments at which a hook runs, for exits(): each caller of the keys' reading, each step of the fade, each row of the copy, every load; in several parts of the game"""
    key = {KEYS: lambda: m[r[SP] + 6] | m[r[SP] + 7] << 8, FADE: lambda: r[2], ROW: lambda: r[9], LOAD: lambda: frame}.get(pc, lambda: 0)()
    if pc not in HOOKS or pc == UNPACKED or have['last', pc, key] and frame - have['last', pc, key][0] < 9000 or len(have['last', pc, key]) > 5:
        return False
    have['last', pc, key].insert(0, frame)
    have[pc].append((bytes(m[a] for a in range(hwaddr.SCREEN, 0x10000)), list(r)))
    return True


def _game(ram, regs, pc):
    s = rw_simulator()(bytearray(hwaddr.SCREEN) + bytearray(ram), {}, config={'int_active': 0})
    s.memory[MUSIC] = 0
    s.registers[:len(regs)] = regs
    s.registers[PC], s.registers[TT] = pc, 0
    return s


def _step(s):
    R = s.registers
    if s.memory[R[PC]] == 0x76:                         # HALT: over it, the frame's interrupt keeps every register
        R[PC] += 1
    else:
        s.opcodes[s.memory[R[PC]]]()


def to(ram, regs, pc, stops, limit=400000):
    """The game's own code from pc to one of the stops -> its registers there, the memory"""
    s, n = _game(ram, regs, pc), 0
    while s.registers[PC] not in stops or not n:
        _step(s)
        n += 1
        if n > limit:
            raise ValueError('the game\'s code does not come to %s' % [hex(a) for a in stops])
    return list(s.registers), bytes(s.memory[hwaddr.SCREEN:])


def meet(ram, its, ours, pc, limit=600000):
    """The game's own code from pc on with the registers it has there and with those a hook leaves, instruction by instruction. The registers that differ are
    dead if the two runs take the same way, become the same in every register and leave the same memory -> (they do, the names of those that differ still)"""
    a, b = _game(ram, its, pc), _game(ram, ours, pc)
    b.registers[15] = a.registers[15]                   # R: its use is the game's dice (games/shadow_warriors.md)
    A, B = a.registers, b.registers
    B[TT] = A[TT]
    for _n in range(limit):
        if A[:TT] == B[:TT]:
            break
        _step(a)
        _step(b)
        if A[PC] != B[PC]:
            return False, 'another way at %s' % hex(A[PC])
    left = [NAMES[i] for i in NAMES if A[i] != B[i]]
    sp = A[SP]
    bad = [q for q in range(hwaddr.SCREEN, 0x10000) if a.memory[q] != b.memory[q] and not sp - 64 <= q < sp]
    return not left and not bad, left or [hex(q) for q in bad[:4]]


def all_loads(patch, moments):
    """For exits(): of the twelve loads (six rounds, + 0x80 their second parts) those that the recording does not show, as the start of a game calls them"""
    have = {r[0] for _ram, r, *_ in moments[LOAD]}
    some = [q for pc in (LOAD, FADE, ROW) for q in moments[pc]]
    if not some:
        return
    ram, regs = bytearray(some[0][0]), list(some[0][1])
    ram[regs[SP] - hwaddr.SCREEN:regs[SP] - 0x3FFE] = S('local.round.caller').to_bytes(2, 'little')
    for a in sorted({n | part for n in range(6) for part in (0, 0x80)} - have):
        r = [a, *regs[1:]]
        moments[LOAD].append((bytes(ram), r))
        its, mem = to(ram, r, LOAD, {UNPACK})
        k = Checker(patch)
        k.unpack(its, bytearray(mem))
        moments[UNPACKED].append((mem, its, k.left))


def look(c, name, ram, its, ours, go):
    """The registers a hook leaves (ours) against those of the game's own code (its), ram: the memory there; go: where the game goes on"""
    c[name + ': exits'] += 1
    odd = [NAMES[i] for i in NAMES if its[i] != ours[i]]
    for n in odd:
        c['%s: another %s' % (name, n)] += 1
    if {'SP', 'I', 'IFF', 'IM'} & set(odd):
        c['%s: SP, I or the interrupts are not as they were!' % name] += 1
        exits.ex = name, hex(go), odd
    elif odd:
        ok, left = meet(ram, its, [ours[i] if i in NAMES else v for i, v in enumerate(its)], go)
        c['%s: differing registers proved dead' % name if ok else '%s: a register the game goes on with is lost!' % name] += 1
        if not ok:
            exits.ex = name, hex(go), odd, left


def exits(patch, moments, enough=None, make=None, hooks=None):
    """Behind every hook: registers, flags, the interrupts' state and the stack against the game's own code from the same moment -> Counter; keys that end in ! are
    faults. make: a checker of another kind; hooks: only these"""
    c, y, k = collections.Counter(), patch.syms, (make or Checker)(patch)
    at = {a: new[1] | new[2] << 8 for a, _old, new in patch.sites}
    word = lambda m, a: m[a - hwaddr.SCREEN] | m[a - 0x3FFF] << 8     # noqa: E731
    hooks = hooks or HOOKS
    for pc, name in hooks.items():
        for ram, regs, *left in moments[pc]:
            if enough and any(a.endswith('!') for a in c):
                return c
            if name == 'unpack':                                # the recording's own registers behind the unpacker; the hook's with IX, IY and the other set kept
                look(c, name, ram, regs, left[0][:8] + regs[8:], pc)
                continue
            if pc not in at:                                    # a site left alone
                continue
            m, r, sp, call = bytearray(ram), list(regs), regs[SP], name in ('row', 'load', 'fade', 'pause')
            if call:
                r[SP] = sp - 2
                m[r[SP] - hwaddr.SCREEN:r[SP] - 0x3FFE] = (pc + 3).to_bytes(2, 'little')
            go = {'plot': word(m, sp), 'row': ROW + 6, 'keys': word(m, sp + 6)}.get(name, pc + 3)       # the row's CALL has NOPs behind it
            q = begin(patch, ram, regs) if name in ('plot', 'row') else k
            q.next.pad, q.next.keys = 0, None
            if name == 'pause':
                H, both = {0xBF: 16}, {0xBF: 16, 0xFD: 16}
                for keys, end in (([both] * 5 + [{}], go), ([H] * 5 + [{}], S('local.pause.wait'))):       # G and H: no pause; H alone: the pause goes on behind H's letting go
                    q.next.keys = list(keys)
                    ours, its = list(q.run(at[pc], r, bytearray(m), {go, end})), list(regs)
                    its[SP] -= 2 * (end != go)
                    if ours[PC] != end:
                        c['pause: the wrong way out!'] += 1
                    look(c, name, m, its, ours, end)
                q.next.keys = None
                continue
            ours = list(q.run(at[pc], r, m, {pc + 3 if call else go, PLOT + 4}))
            if ours[PC] == PLOT + 4:                            # refused: unit_tests() has those
                continue
            its, ram = to(ram, regs, pc, {go})
            look(c, name, ram, its, ours, go)
    for name in hooks.values():
        if not c[name + ': exits']:
            c['%s: never looked at!' % name] += 1
    return c


# ---------------------------------------------------------------------------------------------- what no recording reaches

ENTRY = PLOT - 0x8E                     # not-address: the plotter's first instruction: place and cut from the record


def cleaned(ram, regs):
    """The same moment with a table of scenery alone: the game's own map routine"""
    s = rw_simulator()(bytearray(hwaddr.SCREEN) + bytearray(ram), {}, config={'int_active': 0})
    for i in range(26):
        s.registers[i] = regs[i]
    s.registers[PC], s.registers[TT] = MAP, 0
    while s.registers[PC] != MAPPED:
        s.opcodes[s.memory[s.registers[PC]]]()
    pool = S('local.tile.pool')
    at = S('local.pool.next')
    s.memory[at], s.memory[at + 1] = pool & 255, pool >> 8
    return s.memory[hwaddr.SCREEN:]


def original(ram, regs):
    """The game's own plotter from its first instruction on -> memory, and the figure it drew: [] when nothing of it is in the view"""
    s = rw_simulator()(bytearray(hwaddr.SCREEN) + bytearray(ram), {}, config={'int_active': 0})
    for i in range(26):
        s.registers[i] = regs[i]
    s.registers[TT] = 0
    ret = s.memory[regs[SP]] | s.memory[regs[SP] + 1] << 8
    s.registers[PC], n, drew = ENTRY, 0, []
    while s.registers[PC] != ret and n < 400000:
        if s.registers[PC] == PLOT:
            drew = [figure(s.memory[hwaddr.SCREEN:], s.registers)]
        s.opcodes[s.memory[s.registers[PC]]]()
        n += 1
    return s.memory[hwaddr.SCREEN:], drew


def to_end(ram, regs, pc, ret):
    """The game's own plotter from pc to its end -> (memory, registers without the clock)"""
    s = rw_simulator()(bytearray(hwaddr.SCREEN) + bytearray(ram), {}, config={'int_active': 0})
    for i in range(24):
        s.registers[i] = regs[i]
    s.registers[PC], s.registers[TT], s.registers[SP], n = pc, 0, regs[SP], 0
    while s.registers[PC] != ret:
        s.opcodes[s.memory[s.registers[PC]]]()
        n += 1
        if n > 400000:
            raise ValueError('the game\'s plotter does not end')
    return bytes(s.memory[hwaddr.SCREEN:]), [v for i, v in enumerate(s.registers[:24]) if i not in (14, 15)]


def begin(patch, ram, regs, **look):
    """A checker behind a round's load. The silhouettes of one round's graphics are worked out by the hooks once and then handed on"""
    k = Checker(patch, **look)
    key = bytes(ram[0x5CE0 - 0x4000:0x9100 - 0x4000])           # not-address: the round's cells, colours, tables and streams
    known = patch.__dict__.setdefault('known_masks', {})
    if key in known:
        for n, d in zip(MASKS, known[key]):
            k.next.lib[n][:] = d
        k.next.lib[G.HOOK_PAGE][patch.syms['v_ready']] = 1
    sp = regs[SP] - 2
    m = bytearray(ram)
    m[sp - hwaddr.SCREEN:sp - 0x3FFE] = STOP.to_bytes(2, 'little')
    k.run(patch.syms['t_load'], [sp if i == SP else v for i, v in enumerate(regs)], m, {STOP})
    if key not in known:
        k.run(patch.syms['t_plot'], regs, bytearray(ram), {ram[regs[SP] - hwaddr.SCREEN] | ram[regs[SP] + 1 - hwaddr.SCREEN] << 8, PLOT + 4})
        known[key] = [bytes(k.next.lib[n]) for n in MASKS]
        copy(k, ram, regs)
        k.run(patch.syms['t_load'], [sp if i == SP else v for i, v in enumerate(regs)], m, {STOP})
    return k


def made_up(ram, seed):
    """ram with other graphics in every table: random pictures, sizes up to the largest, rows with gaps and empty rows; 8182 is 11 cells high, as the one
    with cells kept by hand"""
    rnd, m = random.Random(seed), bytearray(hwaddr.SCREEN) + bytearray(ram)
    pictures, attrs = S('local.cell.pictures'), S('local.cell.attrs')
    for i in range(1, 0x410):                           # not-address: the number of cell pictures
        kind = rnd.randrange(5)
        d = [rnd.randrange(256) if kind < 2 else 0 if kind == 2 else rnd.randrange(256) & rnd.randrange(256) & rnd.randrange(256) if kind == 3 else 0xFF << rnd.randrange(8) & 255 for _ in range(8)]
        m[pictures + i * 8:pictures + i * 8 + 8] = bytes(d)
        m[attrs + i] = 0x40 if rnd.randrange(3) == 0 else rnd.randrange(1, 8) | rnd.choice((0, 0x40))
    ends = TABLES[1:] + (S('local.graphics.end'),)
    for b, end in zip(TABLES, ends):
        sizes = [(1, 1)] * 4 + [(13, 11)] if b == TABLES[0] else [(rnd.randrange(1, 18), rnd.randrange(1, 22)) for _ in range(rnd.randrange(2, 8))]
        p, full = b + 4 * len(sizes), []
        for w, h in sizes:
            words = []
            left = (end - p) // 2 // (len(sizes) - len(full)) - 3 * h
            for _row in range(h):
                x, row = 0, []
                while x < w and left > 0:
                    skip = min(rnd.choice((0, 0, 0, 0, 1, 2, 7)), w - 1 - x)
                    row.append(skip | rnd.randrange(1, 0x400) * 8 + pictures)
                    x, left = x + skip + 1, left - 1
                    if rnd.randrange(9) == 0:
                        break
                if row and x < w:
                    row[-1] |= 0x8000                   # not-address: the row's last cell
                while x < w and not row or row and x < w and not row[-1] & 0x8000:            # not-address: a flag of the word
                    row.append(7)                       # an empty cell behind seven more: past the row's end or on to the next
                    x += 8
                words += row
            if p + 2 * len(words) > end:
                w, h, words = 1, 1, [pictures + 8]
            full.append((w, h, p))
            m[p:p + 2 * len(words)] = b''.join(v.to_bytes(2, 'little') for v in words)
            p += 2 * len(words)
        for i, (w, h, q) in enumerate(full):
            m[b + 4 * i:b + 4 * i + 4] = bytes((w, h, q & 255, q >> 8))
    return m[hwaddr.SCREEN:]


def shape_cases(patch, ram, regs, c, done):
    """The silhouettes the hooks make at a round's load against silhouette(): the round of the state, then graphics that no round has; each load's time"""
    np = _np()
    k = begin(patch, ram, regs)
    for turn, a in enumerate((1, 0x80, 5, 5)):
        real = turn < 2
        mem = bytearray(ram) if real else made_up(ram, turn)
        src, pool = S('local.round.source') - hwaddr.SCREEN, S('local.tile.pool') - hwaddr.SCREEN
        mem[pool:pool + 200] = mem[src:src + 200]       # as at this place in the game: the bytes under the packed graphics are at the pool
        mem[src:src + 200] = b'\x55' * 200
        rg = list(regs)
        rg[0] = a
        took = k.unpack(rg, mem)
        mem[src:src + 200] = mem[pool:pool + 200]
        c['loads'] += 1
        late = 0 if took is None else took / 228 - UNPACK_LINES[a]
        if late < -200 or real and late > 200:          # the made-up pictures are harder than any the game has: they may take longer
            c['a load takes another time!'] += 1
        m, masks = bytes(hwaddr.SCREEN) + bytes(mem), bytes(k.next.lib[G.MASK_PAGE] + k.next.lib[G.MASK_PAGE + 1])
        for g, b in tables(m).items():
            if cells(m, g) is None:
                continue
            ink, black, old, _own, _ring = silhouette(m, g, b)
            c['silhouettes'] += 1
            for (x, y), p in cells(m, g)[2].items():
                part, o = np.s_[y * 8:y * 8 + 8, x * 8:x * 8 + 8], (p - 0x8100) * 4                     # not-address: the first mask is this address's
                got = np.unpackbits(np.frombuffer(masks[o:o + 8], np.uint8).reshape(8, 1), axis=1) == 1
                if (got & ink[part]).any() or ((got & old[part]) != (old[part] & ~black[part])).any():
                    c['a silhouette!'] += 1
                    shape_cases.ex = (turn, hex(g), x, y)
        if done():
            break
    for a, v in list(k.c.items()) + list(k.next.c.items()):
        if a.endswith('!') and 'shown pattern' not in a:
            c[a] += v


def copy(k, ram, regs, end=False):
    sp, m, t0 = S('local.play.stack') + 5 * 74, bytearray(ram), k.next.now()
    m[sp - 2 - hwaddr.SCREEN:sp - hwaddr.SCREEN] = STOP.to_bytes(2, 'little')
    r = list(regs)
    r[SP], r[8], r[9] = sp - 2, 0xC8, 0xEC
    R = k.show(r, m, {STOP}, 'a made-up update')
    if end:
        k.rest(R, m, sp, t0, 'a made-up update')


def pick(states, n=10):
    """n of the states: both directions in turn, every graphic once before any comes twice"""
    way, seen = ([], []), set()
    for ram, regs in states:
        key = regs[10] << 8 | regs[11], bool(ram[(regs[8] << 8 | regs[9]) + 3 - hwaddr.SCREEN] & 15)
        if key not in seen:
            seen.add(key)
            way[key[1]].append((ram, regs))
    return [s for pair in zip(*way) for s in pair][:n]


def cut_figures(patch, states, c, done, places=None, used=None, **look):
    """Figures at every edge, both ways round, against the game's own plotter. used: a checker with a past of its own, at the start of an update"""
    np = _np()
    for n, (ram, regs) in enumerate(states):
        base = cleaned(ram, regs)
        base[S('local.mirror.table') + 0x90 - hwaddr.SCREEN] = 9
        scene, ix = view(bytes(hwaddr.SCREEN) + bytes(base)), regs[8] << 8 | regs[9]
        w, h = ram[(regs[10] << 8 | regs[11]) - hwaddr.SCREEN], ram[(regs[10] << 8 | regs[11]) + 1 - hwaddr.SCREEN]
        k = used or begin(patch, ram, regs, **look)             # one for all places: a pattern made for the whole figure is met again by the cut one
        for x, yy in places or ((9, 2), (10 - w // 2, 3), (11 - w, 0), (10 - w, 5), (36 - w // 2, 4), (35, 1), (20, -1), (20, -2), (21, 1 - h), (20, -h), (22, 13), (23, 14 - h // 2), (12, 13 - h)):
            if x < 0 or x + w > 47:
                continue
            m = bytearray(base)
            at = ix - hwaddr.SCREEN
            m[at], m[at + 1] = x & 255, yy & 255
            tab = m[at + 3] & 15
            if tab:                                     # a mirrored one's place comes from a table: its own offset taken off again
                m[at], m[at + 1] = (x - ram[at + 6] + ram[at]) & 255, (yy - ram[at + 7] + ram[at + 1]) & 255
            its, drew = original(m, regs)
            want = view(bytes(hwaddr.SCREEN) + bytes(its))
            ret = m[regs[SP] - hwaddr.SCREEN] | m[regs[SP] + 1 - hwaddr.SCREEN] << 8
            for a, old, new in patch.sites:
                if a == PLOT:
                    m[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
            R = k.run(ENTRY, regs, m, {ret, PLOT + 4})
            if R[PC] != ret:
                c['a cut figure is refused!'] += 1
            copy(k, m, regs)
            c['figures at the edges'] += 1
            c['mirrored ones of them'] += bool(tab)
            before = sum(v for a, v in k.c.items() if a.endswith('!'))
            k.judge(np.where(k.next.layer() >= 0, k.next.layer(), scene), scene, want, drew, (), bytes(hwaddr.SCREEN) + bytes(m), n, x, yy)
            if sum(v for a, v in k.c.items() if a.endswith('!')) > before:
                c['a cut figure differs from the game\'s!'] += 1
                cut_figures.ex = (n, x, yy, w, h, bool(tab), k.ex)
            if done():
                return
        for a, v in list(k.c.items()) + list(k.next.c.items()):
            if a.endswith('!') and 'shown pattern' not in a:
                c[a] += v


def look_tests(states):
    """The build without outlines, and painted ones: each kind in colours of its own -> Counter"""
    c = collections.Counter()
    rules = {'ninja': {'body': 12, 'inside': 9, 'outline': 14}, 'fighter': {'outline': 0}, 'heavy': {'outline': 10}, 'boss': {'inside': 5}, 'thing': {'body': 13, 'inside': 3}}
    for name, p, look in (('no outlines', G.Patch(thin=True), dict(thin=True)), ('no outlines, as painted', G.Patch(rules={'*': {'outline': 0}}), dict(thin=True)),
                          ('painted', G.Patch(rules=rules), dict(rules=rules))):
        n = c['figures at the edges']
        cut_figures(p, states, c, lambda: False, ((10, 2), (20, -1), (35, 4)), **look)
        if c['figures at the edges'] == n:
            c['no figure looked at: %s!' % name] += 1
    return c


def kept_patterns(patch, states, c, done):
    """The new patterns run full in the middle of a figure: it is refused, but the patterns made for it by then are whole, known and sent with the
    others. So the next update has to show that figure as the game draws it (with the count taken back, it would show what the slot held before)"""
    y = patch.syms
    for first in range(len(states)):
        k = begin(patch, *states[first])
        lib = k.next.lib[G.HOOK_PAGE]
        for turn in range(first, first + 90):
            ram, regs = states[turn % len(states)]
            n, new = lib[y['v_n']], lib[y['v_new']]
            R = k.run(y['t_plot'], regs, bytearray(ram), {ram[regs[SP] - hwaddr.SCREEN] | ram[regs[SP] + 1 - hwaddr.SCREEN] << 8, PLOT + 4})
            if R[PC] == PLOT + 4 or any(a.endswith('!') for a in k.c):
                break
        faults = {a: v for a, v in k.c.items() if a.endswith('!')}
        if faults:
            c.update(faults)
            return
        if R[PC] == PLOT + 4 and lib[y['v_n']] != n:            # a list of 128 may be full to the last place in one order of the figures, not in all
            c['a refused figure leaves something behind!'] += 1
        elif R[PC] == PLOT + 4 and lib[y['v_new']] != new:
            c['refused with patterns made'] += 1
            copy(k, ram, regs)
            cut_figures(patch, [(ram, regs)], c, done, ((9, 2), (20, -1)), used=k)
        if done():
            return


def unit_tests(patch, states, places=None, enough=None):
    """-> Counter; keys that end in ! are faults"""
    c, y = collections.Counter(), patch.syms
    done = lambda: enough and sum(v for a, v in c.items() if a.endswith('!')) >= enough     # noqa: E731
    shape_cases(patch, *states[0], c, done)
    if done():
        return c
    cut_figures(patch, states, c, done, places)
    if done():
        return c
    if not c['mirrored ones of them'] or c['mirrored ones of them'] == c['figures at the edges']:
        c['the states hold figures of one direction only!'] += 1
    # the same figures again and again: the list and the new patterns run full, the game draws the rest itself, nothing is half done
    ram, regs = states[0]
    k = begin(patch, ram, regs)
    lib = k.next.lib[G.HOOK_PAGE]
    refused, taken, place = 0, 0, lib[y['v_rr']]
    for turn in range(90):
        ram, regs = states[turn % len(states)]
        n, new = lib[y['v_n']], lib[y['v_new']]
        ret = ram[regs[SP] - hwaddr.SCREEN] | ram[regs[SP] + 1 - hwaddr.SCREEN] << 8
        R = k.run(y['t_plot'], regs, bytearray(ram), {ret, PLOT + 4})
        if R[PC] == PLOT + 4:
            refused += 1
            if lib[y['v_n']] != n or R[SP] != regs[SP]:         # patterns made before the room ran out may stay: kept_patterns()
                c['a refused figure leaves something behind!'] += 1
            if to_end(ram, R, PLOT + 4, ret) != to_end(ram, regs, PLOT, ret):   # F, D and E come back changed: the game must not mind
                c['the game draws a refused figure otherwise!'] += 1
        else:
            taken += 1
        k.same('full list', bytearray(ram), regs[SP])
        if lib[y['v_n']] > 128 or lib[y['v_new']] > 64 or lib[y['v_new']] < new:
            c['a list runs over!'] += 1
        faults = {a: v for a, v in k.c.items() if a.endswith('!')}
        if enough and faults:                                   # a hook that does not end takes long, every time
            c.update(faults)
            return c
    c['figures taken'], c['figures handed to the game'] = taken, refused
    if not refused:
        c['the list never ran full!'] += 1
    if not done():
        kept_patterns(patch, states, c, done)
    n, new = lib[y['v_n']], lib[y['v_new']]
    copy(k, *states[0], end=True)                               # the most that can wait behind row 5
    c['made-up update: sprites'], c['made-up update: new patterns'] = n, new
    # and once more, into the very patterns that are on show: nothing in play does that so far, but it may
    lib[y['SLOTOF']:y['KEYLO']], lib[y['KEYHI']:y['KEYHI'] + 128], lib[y['v_rr']] = b'\xff' * (y['KEYLO'] - y['SLOTOF']), bytes(128), place
    for turn in range(90):
        ram, regs = states[turn % len(states)]
        if k.run(y['t_plot'], regs, bytearray(ram), {ram[regs[SP] - hwaddr.SCREEN] | ram[regs[SP] + 1 - hwaddr.SCREEN] << 8, PLOT + 4})[PC] == PLOT + 4:
            break
    copy(k, *states[0], end=True)
    if k.next.c['patterns of the picture before, changed behind the view'] + k.next.c['a pattern of the picture on show is changed!'] < 16:
        c['no pattern on show was changed: this looks at nothing!'] += 1
    if sum(1 for a in k.next.attrs if a[3] & 0x80) != k.next.lib[G.HOOK_PAGE][y['v_was']]:
        c['sprites on show: not as many as listed!'] += 1
    copy(k, *states[0])
    if any(a[3] & 0x80 for a in k.next.attrs):
        c['a pass without figures leaves sprites!'] += 1
    # the load forgets every pattern and shows no sprite
    m, r = bytearray(states[0][0]), list(states[0][1])
    r[SP] -= 2
    m[r[SP] - hwaddr.SCREEN:r[SP] - 0x3FFE] = STOP.to_bytes(2, 'little')
    k.run(y['t_load'], r, m, {STOP})
    lib = k.next.lib[G.HOOK_PAGE]
    if set(lib[y['SLOTOF']:y['KEYLO']]) != {255} or any(lib[y['KEYHI']:y['KEYHI'] + 128]) or k.next.nr[0x15] & 1:
        c['the load leaves something known or shown!'] += 1
    own = list(k.next.colour)
    # the eight steps of the fade
    for b in range(8, 0, -1):
        k.next.nr[0x15] = 1
        r[2], sp = b, r[SP]
        R = k.run(y['t_fade'], r, m, {S('local.view.fade') + 3})
        if R[SP] != sp or k.mem[sp] | k.mem[sp + 1] << 8 != (b << 8 | r[3]) or R[5] != b - 1 or R[6:8] != r[6:8]:
            c['fade: the site\'s own instructions!'] += 1
        seen = {k.next.colour[i] for i in range(128) if i & 7}
        if b > 1 and (seen != {INKS[b - 1]} or any(k.next.colour[i * 16] for i in range(8)) or not k.next.nr[0x15] & 1):
            c['fade: a colour!'] += 1
        if b == 1 and (k.next.nr[0x15] & 1 or k.next.colour != own):
            c['fade: the end!'] += 1
        c['fade steps'] += 1
    # the pad with every key pressed or not
    m, sp = bytearray(states[0][0]), 0xBFF0                     # not-address: a stack for the test
    m[sp - hwaddr.SCREEN:sp - 0x3FF8] = bytes((1, 2, 3, 4, 5, 6)) + STOP.to_bytes(2, 'little')
    for pad in range(128):
        for keys in (0, 1, 8, 21, 31):
            k.next.pad, r[SP], r[3] = pad, sp, keys
            R = k.run(y['t_pad'], r, m, {STOP})
            odd = pad & 3 == 3 or pad & 12 == 12
            want = keys | (0 if odd else (pad & 0x70 != 0) | (pad & 1) << 3 | (pad & 2) << 3 | (pad & 4) >> 1 | (pad & 8) >> 1)
            c['pad cases'] += 1
            if R[0] != want or list(R[2:8]) != [2, 1, 4, 3, 6, 5] or R[SP] != sp + 8:
                c['pad!'] += 1
    # H pauses, H and G do not, whichever comes first; what each state of the keys lasts is in looks at them
    H, both, G_, no = {0xBF: 16}, {0xBF: 16, 0xFD: 16}, {0xFD: 16}, {}
    for name, keys, pauses in (('H alone', [H] * 9 + [no], True), ('G joins', [H] * 7 + [both] * 9 + [no], False), ('G first', [both] * 9 + [H] * 5 + [no], False),
                               ('H let go first', [H] * 4 + [both] * 4 + [G_] * 5 + [no], False), ('a short tap', [H, no], True)):
        k.next.keys, r[SP] = list(keys), sp
        m[sp - hwaddr.SCREEN:sp - 0x3FFE] = STOP.to_bytes(2, 'little')
        R = k.run(y['t_pause'], r, m, {STOP, S('local.pause.wait')})
        c['pause cases'] += 1
        if (R[PC] != STOP) != pauses or R[SP] != sp + (0 if pauses else 2) or list(R[2:8]) != list(r[2:8]):
            c['pause: %s!' % name] += 1
    k.next.keys = None
    for a, v in list(k.c.items()) + list(k.next.c.items()):
        if a.endswith('!') and 'shown pattern' not in a:
            c[a] += v
    return c


def negative_patches():
    """Planted faults, each to be caught: name -> patch"""
    p = G.Patch()
    page = p.hook_page

    def poke(find, new, at=0):
        i = page.index(find)
        if page.count(find) != 1:
            raise ValueError('a planted fault has %d places: %s' % (page.count(find), find.hex()))
        return G.Patch(poke={('v_sp', i + at - p.syms['v_sp']): new})
    rom, shp = p.rom_code, p.shapes

    def shapes(find, new, at=0):
        i = shp.index(find)
        if shp.count(find) != 1:
            raise ValueError('a planted fault has %d places: %s' % (shp.count(find), find.hex()))
        return G.Patch(shape_poke={('s_sp', i + at): new})
    return {'the figures have no outline': G.Patch(thin=True),
            'the silhouettes stay those of the round before': G.Patch(unhook=('local.round.unpack',)),
            'the smoke kept by hand is cut off': G.Patch(shape_poke={('hand', 0): b'\0\0'}),
            'the sea goes round one corner only': shapes(bytes.fromhex('c8cd'), b'\xc9'),
            'the sea does not come in at the right edge': shapes(bytes.fromhex('28390601'), b'\0', 3),
            'the round\'s load is over too soon': G.Patch(shape_poke={('s_times', 0): bytes(32)}),
            'the edge cells are drawn solid': poke(bytes.fromhex('3e88ed5b'), b'\x00', 1),
            'a mirrored figure one cell off': poke(bytes.fromhex('3d3d814f'), b'\x00'),
            'the odd first row is not seen': poke(bytes.fromhex('cb4128'), b'\x18', 2),
            'a list of 128 is taken for a longer one': poke(bytes.fromhex('fe80d2'), b'\xff', 1),
            'old sprites are not hidden': poke(bytes.fromhex('0e57afed79'), b'\x18', -5),
            'a refused figure stays in the list': poke(b'\x32' + p.syms['v_n'].to_bytes(2, 'little') + b'\x21\0\0', b'\0\0\0'),
            'the sprites go up at 3.5 MHz': G.Patch(poke={('hk_show', page.index(b'\xED\x91\x07\x03', p.syms['hk_show']) + 3 - p.syms['hk_show']): b'\0'}),
            'the rows behind row 5 take longer': poke(bytes.fromhex('21d001'), b'\x02', 2),
            'the last row leaves the hook in the copier': poke(b'\x21' + p.syms['t_row'].to_bytes(2, 'little'), p.syms['t_fast'].to_bytes(2, 'little'), 1),
            'the load loses the round': G.Patch(poke={('t_load', 4): b'\x00', ('t_fade', -2): b'\x00'}),      # 0.2: every load unpacked round 1; only exits() sees it
            'the load forgets nothing': poke(bytes.fromhex('36ff1c10'), b'\x00\x00'),
            'pad: left is right': G.Patch(poke={('ROM_ORG', rom.index(bytes.fromhex('cbd9cb1b'))): b'\xcb\xe1'}),
            'G and H pause the game': G.Patch(poke={('t_pause', 12): b'\x00'})}
