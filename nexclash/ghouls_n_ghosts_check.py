"""Ghouls'n'Ghosts: the verify, the unit cases and the planted faults of nexclash/ghouls_n_ghosts.py.

The recording runs on the original. At every patched place the original's code and the build's real code (hook page, alt ROM image,
patterns, sprites on a model of the Next) run from the recording's own state to where the game goes on; memory and every register are
compared, R with them. At the end of every list, and after every letter written over it, the sprite layer must be, dot for dot and colour
for colour, what the game's own list, order and picture bytes make of it, worked out here without the hooks' lists; its body dots must be
lit on the original's screen and its inside dots dark.
"""
import collections

from . import ghouls_n_ghosts as G, hooklib, hwaddr, lookcheck, runchecks, spritecheck, visiblecheck
from .ghouls_n_ghosts import PAGE, RAM, S, _np

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
FRAME_T, LINE_T = 70908, 228    # not-address: the 128K's
A, F, B, C, D, E, HH, L, IXH, IXL, IYH, IYL, SP, _, I, R, XA, XF, XB, XC, XD, XE, XH, XL, PC, TT, IFF = range(27)
ALL = tuple(i for i in range(24) if i != 13) + (IFF,)
CALL, WIDE, NARR, NEW, CARD, LETTER = (S(n) for n in ('local.list.call', 'local.blit.wide', 'local.blit.narrow', 'local.screen.new',
                                                    'local.card.call', 'local.text.put'))
LEVEL = S('local.level')
LIST, PASS, FX, FY, TALL = (S(n) for n in ('local.figure.list', 'local.pass', 'local.figure.x', 'local.figure.y', 'local.tall'))
FIRST, AGAIN, LAST = LIST + 0x0C, LIST + 0x1D, LIST + 0x22        # not-address: behind the first figure, behind each other one, the list's RET
LOGIC, AFTER = S('local.logic'), S('local.after.logic')           # the routine behind the list, and where the pass goes on
OVER = S('local.list.call') + 3 + 0x1C          # not-address: the pass's own RET
# what a left-out blit leaves in the registers and nothing reads: the list loads A, BC, DE and HL afresh, and the interrupt routine
# takes IX and the alternate set back from the stack (tried with other values at every 40th figure: unread())
FIG_FREE = (A, F, B, C, D, E, HH, L, IXH, IXL, IYH, IYL, XB, XC, XD, XE, XH, XL, XA, XF)
SITE = {S(n): n.replace('local.', '') for n in G.SITES}
SIZE = {S(n): size for n, (_l, size) in G.SITES.items()}
PASS_IN = 200                   # not-address: T from the interrupt to the pass's routine
OWN = S('local.shown'), S('local.shown') + 1       # the build's own byte in the game's memory
WINDOW = (16, 232, 0, 160)      # not-address: the picture
# the blitters' own operands, bytes from the wide one's place: they write them before they read them, every time (unread() fills them with junk)
OPERANDS = tuple((WIDE + a, WIDE + a + n) for a, n in (
    (0x63, 1), (0x7E, 2), (0x8A, 1), (0x8F, 1), (0xD2, 1), (0x104, 1), (0x174, 2), (0x1A6, 1), (0x23D, 2), (0x271, 1), (0x2A5, 1), (0x345, 2),
    (0x379, 1), (0x444, 2), (0x477, 1), (0x4AA, 1), (0x57A, 2), (0x5AD, 1), (0x6A9, 2), (0x6E3, 1), (0x714, 1), (0x814, 2), (0x878, 1),
    (0x886, 1), (0x892, 1), (0x898, 1), (0x8A6, 2), (0x8E3, 2), (0x925, 2)))


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0, 1, 4 and 5, the sprites' palette and the pattern port"""

    def __init__(self, sim, patch, rom, **k):
        self.rom = rom
        self.pages = {2 * b + i: bytearray(d[PAGE * i:PAGE * (i + 1)]) for b, d in patch.extra_banks.items() for i in (0, 1)}
        self.slots, self.colour, self.at, self.half, self.loads = {0: 0xFF, 1: 0xFF, 4: 4, 5: 5}, [0] * 256, 0, None, 0
        self.clip = []
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == 0xFF:
            if now != self.rom[at:at + PAGE]:
                self.c['the ROM was written!'] += 1
        else:
            self.pages[old] = now
        if v in self.slots.values() and v != 0xFF:
            self.c['one page in two places!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.pages.get(v) or bytes(PAGE)
        self.slots[s] = v

    def home(self):
        return self.slots == {0: 0xFF, 1: 0xFF, 4: 4, 5: 5}

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51, 0x54, 0x55):     # not-address: the slots used
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x19:                       # not-address: NextReg number: the sprites' window
            self.clip = (self.clip + [v])[-4:]
        elif reg == 0x40:                       # not-address: NextReg number
            self.at, self.half = v, None
        elif reg == 0x44:                       # not-address: NextReg number
            if self.half is None:
                self.half = v
                return
            if self.nr.get(0x43, 0) & 0x70 == 0x20:             # not-address: the sprites' first palette
                self.colour[self.at] = self.half << 1 | v & 1
            self.at, self.half = self.at + 1 & 255, None

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.pidx % 128 == 0:            # not-address: a pattern's bytes
                self.loads += 1
                if self.pidx // 128 in {s[2] for s in self.sprites()}:      # not-address
                    self.c['upload into a shown pattern!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern, sixteen)] of those on show, later in front"""
        out = []
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBE != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                y = a[1] + 256 * (a[4] & 1)
                out.append((a[0] + 256 * (a[2] & 1) - 32, (y - 512 if y > 400 else y) - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] >> 4))      # not-address: 9 bits
        return out

    def layer(self):
        """The sprite layer inside its window: 192 x 256 dots, sixteen * 16 + entry; 0 where nothing is"""
        np = _np()
        area = np.zeros((192, 256), np.uint8)
        for x, y, n, k in self.sprites():
            b = np.frombuffer(bytes(self.pattern[128 * n:128 * n + 128]), np.uint8).reshape(16, 8)          # not-address
            lay(area, np.stack((b >> 4, b & 15), 2).reshape(16, 16), x, y, k)
        return clipped(area, tuple(self.clip[:2]) + tuple(self.clip[2:]) if len(self.clip) == 4 else None)


def clipped(area, clip=None):
    x0, x1, y0, y1 = (clip[0], clip[1] + 1, clip[2], clip[3] + 1) if clip else WINDOW
    out = _np().zeros_like(area)
    out[y0:y1, x0:x1] = area[y0:y1, x0:x1]
    return out


def lay(area, pic, x, y, k):
    """The picture's dots that are not 0 into the area, + 16 x k"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(area.shape[0], y + h), max(0, x), min(area.shape[1], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0] + 16 * k


def pasted(pic, x, y):
    a = _np().zeros((192, 256), _np().uint8)
    lay(a, (pic != 0).astype(_np().uint8), x, y, 0)
    return a != 0


def bits_of(screen):
    np = _np()
    y = np.arange(192)
    row = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2       # not-address: the screen's lines
    return np.unpackbits(np.frombuffer(bytes(screen), np.uint8)[row[:, None] + np.arange(32)[None, :]], axis=1)


class Truth:
    """What the sprite layer has to be, from the game's records, order and picture bytes"""

    def __init__(self, patch):
        self.patch, self.made, self.maker = patch, {}, {}
        self.items, self.shown = [], self.empty()

    @staticmethod
    def empty():
        return _np().zeros((192, 256), _np().uint8)

    def picture(self, data, n, h, k):
        key = data, n, h, self.patch.outline
        if key not in self.made:
            ink, covered = G.planes(data, n, h)
            self.made[key] = G.look(data, n, h, self.patch.outline), ink | covered
        return self.made[key]

    def record(self, m, iy):
        """A figure of the list -> True when it is a sprite"""
        t, w, h, a = m[iy], m[iy + 4], m[iy + 5], m[iy + 10] | m[iy + 11] << 8
        x, y, n = m[FX] & 0xF8, m[FY], w // 8
        y = y & 0xFE if n >= 5 else y
        y = y - 256 if y > 200 else y            # not-address: above the screen
        data = bytes(m[a:a + 2 * n * h])
        kind = -1 if t in G.PLATFORMS else G.NAMES.index(G.kind_at(t, m[LEVEL]))
        if kind >= 0:                           # a picture keeps the kind it was first drawn for when its figure is hit
            first = self.maker.setdefault((a, n, h, data), kind)
            kind = first if t == G.HIT else kind
        self.items.append((kind, x, y, n, h, data, t))
        return kind >= 0

    def draw(self):
        np, area = _np(), self.empty()
        self.veil = np.zeros((192, 256), bool)   # where a figure's open part lies over an earlier one: black in the original, see-through here
        for kind, x, y, n, h, data, _t in self.items:
            pic, solid = self.picture(data, n, h, kind)
            y0, y1, x0, x1 = max(0, y), min(192, y + h), max(0, x), min(256, x + 8 * n)
            if y0 < y1 and x0 < x1:
                self.veil[y0:y1, x0:x1] |= solid[y0 - y:y1 - y, x0 - x:x1 - x]
            if kind >= 0:
                self.veil[pasted(pic, x - 1, y - 1)] = False
                for x0, x1, k in G.parts(kind, n):
                    lay(area, pic[:, x0:x1], x - 1 + x0, y - 1, k)
            else:
                self.cut(area, solid, x, y)
        return area

    @staticmethod
    def cut(area, solid, x, y):
        h, w = solid.shape
        y0, y1, x0, x1 = max(0, y), min(192, y + h), max(0, x), min(256, x + w)
        if y0 < y1 and x0 < x1:
            area[y0:y1, x0:x1][solid[y0 - y:y1 - y, x0 - x:x1 - x]] = 0


class Checker:
    """Original and build from one state at every patched place"""

    def __init__(self, patch, speed=0, collect=0):
        from .sk import _rw_simulator
        self.patch, self.speed, self.collect = patch, speed, collect
        self.rom = patch.altrom_low[1] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.sim.memory[OWN[0]] = 0
        self.nx = Next(self.sim, patch, self.rom, speed=speed, t_line=LINE_T, lines=311, fast=FAST)         # not-address: lines
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.truth, self.frame, self.passes = Truth(patch), 0, []
        self.costs, self.seen, self.own_dots, self.sink = collections.defaultdict(list), spritecheck.Passes(), lookcheck.Own(), None
        self.extra, self.time, self.t0, self.pending, self.began = 0.0, 0.0, None, None, None
        self.left, self.kinds, self.took, self.stack, self.letters = set(), collections.Counter(), False, 0, 0
        self.drawn, self.crossed = [], False
        self.text, self.before, self.ahead, self.trial = [], [], False, None
        self.fast, self.logic, self.paid, self.store, self.earned = None, 0, False, 0, 0
        self.moved, self.state = False, 0
        self.start()

    def start(self):
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[SP], r[PC] = sp, at
        while r[PC] != back:
            self.sim.opcodes[m[r[PC]]]()
        self.nx.set_speed(self.speed)

    def var(self, name, n=1):
        at = self.patch.syms[name]
        b = self.nx.pages[G.HOOK_PAGE] if self.nx.slots[0] != G.HOOK_PAGE else self.sim.memory
        return int.from_bytes(bytes(b[at:at + n]), 'little')

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + info)

    # ---- one place
    def original(self, pc, regs, mem, stop):
        from skoolkit import CSimulator
        s = CSimulator(bytearray(mem), config={'int_active': 0})
        for i in range(27):
            s.registers[i] = regs[i]
        s.registers[TT] = 0
        s.run(pc, stop)
        return s.memory, list(s.registers)

    def patched(self, pc, regs, mem, stop):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        own = m[OWN[0]]
        m[RAM:] = mem[RAM:]
        m[OWN[0]] = own
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        before = nx.now()
        r[:27] = regs[:27]
        nx.t_last = r[TT]
        r[PC] = pc
        self.took = False
        n, t_wait, low = 0, self.patch.syms['t_wait'], regs[SP]
        v = regs[I] << 8 | 255
        vector = mem[v] | mem[v + 1 & 0xFFFF] << 8
        while n < 700000:                       # not-address: instruction budget
            p = r[PC]
            if p == stop and nx.slots[0] == 0xFF:
                break
            if p == t_wait:                     # the wait: its time and fetches, without running it
                w = r[HH] << 8 | r[L]
                if w > 1:
                    r[TT] += 32 * (w - 1)       # not-address: T a round
                    r[R] = r[R] & 128 | r[R] + 6 * (w - 1) & 127
                    r[HH], r[L] = 0, 1
            if p == vector and nx.slots[0] == 0xFF:     # an interrupt that came in the hook is handed to the game: not run here
                self.c['late interrupts'] += 1
                self.took = True
                r[PC], r[SP], r[IFF] = m[r[SP]] | m[r[SP] + 1] << 8, r[SP] + 2, 1
                r[R] = r[R] & 128 | r[R] - 1 & 127      # its own acknowledge
                continue
            ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[SP])
        else:
            return None, 0, 0
        self.stack = regs[SP] - low
        if not nx.home():
            self.fail('a page is left in its slot', dict(nx.slots))
        return bytes(m[:]), list(r), nx.now() - before

    def both(self, pc, regs, mem, stop, free=(), may=(), start=None, name=None, box=None, clock=None):
        """-> (the build's T, the original's memory) or None"""
        np, name = _np(), name or SITE[pc]
        self.c[name] += 1
        self.nx.real, self.nx.t_last = clock or max(self.nx.now(), self.time - 63 * LINE_T), self.nx.R[TT]      # not-address: lines from the interrupt to the picture
        om, o = (mem, list(regs)) if pc == stop else self.original(pc, regs, mem, stop)
        bregs = list(regs)
        if start is not None and pc != stop:                   # the build stands in its own code here, the RET done
            bregs[SP] = regs[SP] + 2
            bregs[R] = regs[R] & 128 | regs[R] + 1 & 127
        bm, b, spent = self.patched(pc if start is None else start, bregs, mem, stop)
        if bm is None:
            self.fail('%s: the build does not come back' % name, hex(regs[PC]))
            if self.c['%s: the build does not come back!' % name] > 2:
                raise RuntimeError('the build does not come back: %s' % self.ex)
            self.nx.slots, self.sim.memory[:RAM] = {0: 0xFF, 1: 0xFF, 4: 4, 5: 5}, self.rom
            return None
        if self.nx.nr[7] & 3 != (3 if pc == LAST and self.var('v_fast') else self.speed):
            self.fail('%s: the processor\'s speed' % name, self.nx.nr[7])
            self.nx.set_speed(self.speed)
        if self.crossed and not self.took:
            self.fail('an interrupt inside a hook is lost', self.crossed)
        bad = [i for i in ALL if i not in free and o[i] != b[i]]
        if bad:
            self.fail('%s: registers' % name, [(i, o[i], b[i]) for i in bad[:6]])
        om, bm = np.frombuffer(bytes(om), np.uint8), np.frombuffer(bm, np.uint8)
        d = om != bm
        for a, _old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[:RAM] = False
        d[regs[SP] - 64:regs[SP] + (2 if start is not None else 0)] = False       # not-address: dead stack
        for lo, hi in may + (OWN,):
            d[lo:hi] = False
        if box:                                 # the left-out figure's own dots
            n, x, y, w, h = _np().arange(6144), box[0] >> 3, box[1], box[2], box[3]         # not-address: bytes of dots
            line = n >> 5 & 0xC0 | n >> 2 & 0x38 | n >> 8 & 7                               # not-address: the screen's lines
            d[RAM:RAM + hwaddr.SCREEN_SIZE][((n & 31) >= x) & ((n & 31) < x + w) & (line >= y) & (line < y + h)] = False                   # not-address
        if d.any():
            self.fail('%s: memory' % name, [hex(int(x)) for x in np.nonzero(d)[0][:6]])
        if self.stack > 40:                     # not-address: bytes of the game's stack a hook may take
            self.fail('%s: the stack' % name, self.stack)
        return spent, om, o

    def charge(self, name, spent, was):
        self.costs[name].append((was, spent))
        if name == 'letter':                    # its own drawing runs at 28 MHz
            self.earned += max(0, was - spent)
        self.extra += spent - was
        self.c['T original'] += round(was)
        self.c['T build'] += round(spent)

    def step(self, pc, regs, mem):
        t = self.truth
        if pc == PASS:
            self.began = self.time
        elif pc == BANKS:                       # the trial's memory is flat: it cannot follow another bank
            self.c['register trials dropped, the pass changes banks'] += self.trial is not None
            self.trial = None
        elif pc == CALL:
            t.items, self.extra, self.letters, self.drawn, self.trial, self.fast, self.paid, self.earned = [], 0.0, 0, [], None, None, False, 0
            if len(self.states) < self.collect and self.c['list.call'] % 37 == 5:
                self.states.append((list(regs), bytes(mem)))
            got = self.both(pc, regs, mem, LIST, may=((regs[SP] - 2, regs[SP]),))
            page = self.var('v_spage')
            if page < self.store:               # the store began afresh
                t.maker = {}
            self.store = page
            if got:
                self.charge('begin', got[0], 17)            # not-address: T: CALL
        elif pc in (WIDE, NARR):
            iy = regs[IYH] << 8 | regs[IYL]
            sprite = t.record(mem, iy)
            self.kinds[mem[iy], mem[iy + 4], mem[iy + 5]] += 1
            back = mem[regs[SP]] | mem[regs[SP] + 1] << 8
            it = t.items[-1]
            if sprite:
                got = self.both(pc, regs, mem, back, FIG_FREE, OPERANDS, box=it[1:5])
                self.drawn.append((it[0], it[1], it[2]))
                if got:
                    self.pending = self.time, 'figure %dx%d' % (8 * it[3], it[4]), got[0]
                    if self.c[SITE[pc]] % 40 == 0:
                        self.trial = back, got[2], got[1]       # tried when the pass has come to its end: not every one does
            else:
                got = self.both(pc, regs, mem, pc + (3 if pc == WIDE else 4), name=SITE[pc] + ' (platform)')
                if got:
                    self.charge('platform', got[0], 12 if pc == WIDE else 20)           # not-address: T
        elif pc in (FIRST, AGAIN):
            if self.pending:
                t0, name, spent = self.pending
                self.charge(name, spent, self.time - t0)
                self.pending = None
        elif pc == LAST:
            # to the first instruction of the next routine, whoever calls it: the game or the hook, at 28 MHz
            got = self.both(pc, regs, mem, LOGIC, start=self.patch.syms['t_back'], name='list.end', may=((regs[SP], regs[SP] + 2),))
            self.fast = self.nx.now() if self.var('v_fast') else None
            if got:
                self.charge('end', got[0], 27)              # not-address: T: RET, CALL
                self.logic = self.time + 27                 # not-address: T
            t.shown = t.draw()
            self.text = []
            state = mem[S('local.state')]       # the screen's state changed: the hook does not count on the old text for one pass
            self.moved, self.state = state != self.state, state
            self.ahead = self.var('v_owe', 2) > 0           # letters of the last pass are cut out already: compared when they are written
            if self.ahead:
                self.c['passes with letters cut out ahead'] += 1
                self.drawn = None
            self.layer('list.end', mem, only=self.ahead)
        elif pc == AFTER:
            if self.fast is not None:           # the logic ran at 28 MHz: its time, then the hook's
                span = self.time - self.logic
                self.c['passes with fast logic'] += 1
                self.paid = True
                got = self.both(pc, regs, mem, pc, start=self.patch.syms['t_logic'], name='logic.end', clock=self.fast + span / FAST)
                if got:
                    self.charge('logic', span / FAST + got[0], span)
                self.fast = None
        elif pc in (NEW, CARD):
            t.items, t.shown = [], t.empty()
            got = self.both(pc, regs, mem, S('local.screen.clear') if pc == NEW else pc + 3, may=((regs[SP] - 2, regs[SP]),))
            self.layer(SITE[pc], None)
        elif pc == LETTER:
            de = regs[D] << 8 | regs[E]
            row = (de >> 8 & 0x18) + (de >> 5 & 7)
            self.letters += 1
            if row >= 20:                       # the panel: every 50th
                self.c['letters below'] += 1
                self.extra += 100               # not-address: T the short way takes
                if self.c['letters below'] % 50:
                    return
            got = self.both(pc, regs, mem, pc + 3)
            if row < 20 and got:
                self.charge('letter' if not regs[IFF] else 'letter, outside of a pass', got[0], got[2][TT])
                np, tall = _np(), mem[TALL] != 0
                t.cut(t.shown, np.ones((16 if tall else 8, 8), bool), 8 * (de & 31), 8 * row)
                if regs[IFF]:
                    self.layer('text.put', None)
                else:
                    self.text.append((de, tall))
        elif pc == OVER and self.began is not None:
            if self.trial:
                self.unread(*self.trial)
                self.trial = None
            if self.text or self.ahead:
                same = (nx := self.nx).layer()
                if (same != clipped(t.shown)).any():
                    if self.text != self.before or self.moved:
                        self.c['passes a new text waits for'] += 1
                    else:
                        self.fail('dots of the sprite layer behind the letters', int((same != clipped(t.shown)).sum()), len(nx.sprites()))
            if self.extra < (-4000 if self.paid else -1500) - self.earned:       # not-address: T: the time of the left-out blits is waited; a letter earns a little
                self.fail('a pass is shorter than the original\'s', round(self.extra))
            self.before = self.text
            self.passes.append((self.frame, self.began, self.time, self.extra, self.letters))
            self.began = None

    def unread(self, back, o, om):
        """The registers a left-out blit would have changed, filled with junk: the game's own code from there to the end of the interrupt
        routine does the same with them"""
        end, junk = PASS - 0x11, list(o)        # not-address: behind CALL in the interrupt routine
        for i in FIG_FREE:
            junk[i] = o[i] ^ 0x5A               # not-address: any other value
        other = bytearray(om)
        for lo, hi in OPERANDS:
            for a in range(lo, hi):
                other[a] ^= 0x5A                # not-address: any other value
        m1, r1 = self.original(back, o, om, end)
        m2, r2 = self.original(back, junk, other, end)
        self.c['left-out registers tried'] += 1
        np = _np()
        d = np.frombuffer(bytes(m1), np.uint8) != np.frombuffer(bytes(m2), np.uint8)
        d[r1[SP] - 80:r1[SP]] = False           # not-address: dead stack
        for lo, hi in OPERANDS:
            d[lo:hi] = False
        if d.any() or r1[SP] != r2[SP] or r1[R] != r2[R]:
            self.fail('the game reads a register that is not kept', [hex(int(x)) for x in np.nonzero(d)[0][:6]])
        self.left |= {i for i in FIG_FREE if r1[i] != r2[i]}

    def layer(self, name, mem, only=False):
        """only: the letters to come are missing already"""
        np, t, nx = _np(), self.truth, self.nx
        want, got = clipped(t.shown), nx.layer()
        if only:
            want = np.where(got == 0, 0, want)
        self.c['layers compared'] += 1
        if (got != want).any():
            ys, xs = np.nonzero(got != want)
            self.fail('%s: dots of the sprite layer' % name, len(xs), (int(xs[0]), int(ys[0])), len(t.items))
        if mem is None:
            return
        figs = [q for q in t.items if q[0] >= 0]
        self.c['figures shown'] += len(figs)
        self.c['most figures'] = max(self.c['most figures'], len(figs))
        self.c['most sprites'] = max(self.c['most sprites'], len(nx.sprites()))
        lit = bits_of(mem[RAM:RAM + 6912])      # not-address: the screen
        part = got & 15
        self.c['body dots'] += int((part == G.BODY).sum())
        dark = (part == G.BODY) & (lit == 0)
        self.c['body dots seen through an open part in front'] += int((dark & t.veil).sum())
        wrong = int((dark & ~t.veil).sum())
        if wrong:
            self.fail('body dots that are dark on the original\'s screen', wrong)
        wrong = int(((part == G.INSIDE) & (lit == 1)).sum())
        if wrong:
            self.fail('inside dots that are lit on the original\'s screen', wrong)
        if not only:
            self.looks(got, figs)
        if self.sink:
            self.sink(self, mem)

    def looks(self, got, figs):
        """Every kind's body dots on the sprite layer against the game's own picture bytes, less what later figures cover; and that each
        record has its sprites"""
        np, t = _np(), self.truth
        front = np.zeros((192, 256), bool)
        self.seen.add(self.frame, self.drawn, [(q[0], q[1], q[2]) for q in figs])
        raws = {}
        for kind, x, y, n, h, data, _t in reversed(t.items):
            pic, solid = t.picture(data, n, h, kind)
            if kind < 0:
                a = np.zeros((192, 256), np.uint8)
                lay(a, solid.astype(np.uint8), x, y, 0)
                front |= a != 0
                continue
            ink = np.zeros((192, 256), np.uint8)
            lay(ink, G.planes(data, n, h)[0].astype(np.uint8), x, y, 0)
            for x0, x1, k in G.parts(kind, n):                  # a picture of two: each half's own colour
                half = np.zeros_like(front)
                half[:, max(0, x - 1 + x0):256 if x1 is None else max(0, x - 1 + x1)] = True
                raws.setdefault(k, []).append((ink != 0) & ~front & half)
            a = np.zeros((192, 256), np.uint8)
            lay(a, pic, x - 1, y - 1, 0)
            front |= a != 0
        where = lambda a: {(int(q[1]), int(q[0])) for q in np.argwhere(a)}         # noqa: E731
        for kind, rs in raws.items():
            raw = np.logical_or.reduce(rs)
            raw = clipped(raw.astype(np.uint8)) != 0
            self.own_dots.add(self.frame, G.NAMES[kind], where(got == 16 * kind + G.BODY), where(raw))

    def result(self):
        for k, v in self.nx.c.items():
            if v and k.endswith('!'):
                self.c[k] += v
        lost = self.var('v_lost')
        if lost:
            self.fail('figures left to the game for want of room', lost)
        return self.c, self.ex


def pace(passes):
    """Frames the passes take, original and build (a pass begins at an interrupt and holds the next ones off until it ends)"""
    was, now, thirds = 0, 0, []
    late = early = 0
    for (n, began, end, extra, _l), (n2, began2, _e, _x, _l2) in zip(passes, passes[1:]):
        zero = began - PASS_IN
        took = -int(-(end - zero) // FRAME_T)
        frames = round((began2 - began) / FRAME_T)
        if frames > 12:                         # not-address: a pause, a new screen
            continue
        then = max(1, -int(-(end + extra - zero) // FRAME_T))
        thirds.append((frames, frames + then - took))
        late += then > took
        early += then < took
    if len(thirds) < 3:
        return {}
    k = len(thirds) // 3
    rate = lambda q: round(1000 * sum(a for a, _b in q) / sum(b for _a, b in q))        # noqa: E731
    return {'pace per mille, all': rate(thirds), 'pace per mille, worst third': min(rate(thirds[i * k:(i + 1) * k]) for i in range(3)),
            'passes': len(thirds), 'passes that end a frame or more later': late, 'passes that end earlier': early}


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)"""
    c = getattr(checker, 'chk', checker).c
    return c['T original'], c['T build']


BANKS = S('local.bank.out')
STOPS = set(SITE) | {BANKS, PASS, FIRST, AGAIN, LAST, AFTER, OVER}


def verify(patch, rzx_path, stop=None, collect=0, progress=None, sink=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'"""
    from . import designsim
    chk = Checker(patch, collect=collect)
    chk.sink = sink

    def hit(n, m):
        pc = m.reg('pc')
        if n != chk.frame:
            chk.frame = n
            if progress and not n % 2000:       # not-address: frames between progress lines
                progress(n, chk.c)
        if pc in (FIRST, AGAIN) and not chk.pending:
            return False
        chk.time = designsim.T(m)
        regs = [int(v) for v in m.R[:27]]
        chk.step(pc, regs, None if pc in (BANKS, PASS, FIRST, AGAIN, OVER) or pc == AFTER and chk.fast is None else m.view().tobytes())
        return False
    _m, n, err = designsim.walk(rzx_path, STOPS, hit, last=stop)
    chk.frame = n
    if err:
        chk.fail('replay stopped', err)
    verify.last = chk
    c, ex = chk.result()
    c['frames'] = n
    c.update(pace(chk.passes))
    return (c, ex, chk.states) if collect else (c, ex)


def pace_line(c):
    if 'passes' not in c:
        return 'Pace: too few passes'
    return 'Pace (model): %.3f over all, %.3f in the worst third; %d of %d passes end a frame or more later, %d earlier' % (
        c['pace per mille, all'] / 1000, c['pace per mille, worst third'] / 1000, c['passes that end a frame or more later'], c['passes'],
        c['passes that end earlier'])


UNIT_EX = {}
# every size the game draws, with its first and last line: (bytes wide, lines, top, bottom); its blitters loop for ever at some others
SIZES = ((1, 8, -8, 176), (1, 16, -16, 173), (1, 24, 0, 162), (1, 32, -22, 174), (2, 8, -8, 176), (2, 16, -16, 173), (2, 24, -24,
         176), (2, 32, -22, 176), (3, 8, 6, 176), (3, 16, -16, 176), (3, 24, -23, 176), (3, 32, -30, 164), (3, 40, 59, 171), (4, 8, 128,
         138), (4, 16, -3, 175), (4, 24, -24, 175), (4, 32, -32, 176), (4, 40, 59, 175), (5, 24, 12, 145), (5, 32, 72, 72), (6, 24, 104,
         104), (6, 32, 72, 72), (7, 56, -2, 47), (8, 24, 54, 104), (8, 56, 3, 47), (9, 24, 54, 104))


def unit_tests(patch, states=(), enough=None):
    """What one recording does not show, on states of it: every size and edge, changed bytes at one address, platforms before and after a
    figure, more pictures than places, a full store, letters in and outside of a pass, clears, an interrupt inside a hook. The game's own
    list routine runs over made-up records; every place on its way is compared as in the recording"""
    if not states:
        raise ValueError('the unit cases need a state of a recording')
    from .sk import _rw_simulator
    np = _np()
    R0, M0 = states[len(states) // 2]
    chk = Checker(patch)
    c, sim = chk.c, _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})      # not-address: 64K
    mem, reg, ops = sim.memory, sim.registers, sim.opcodes
    mem[:] = M0
    recs, order, fx0, fy0 = S('local.records'), 0x80D6, 0x802C, 0x802E          # not-address: the list's bytes and the window's place
    for a, v in ((0x801E, 0), (0x8024, 0), (0x8700, 0)):                        # not-address: the list's switches: on, no blinking
        mem[a] = v
    wx, wy = mem[fx0] | mem[fx0 + 1] << 8, mem[fy0] | mem[fy0 + 1] << 8
    rnd = np.random.RandomState(7)
    heap = 0xC000                               # not-address: pictures of the cases
    clock = [10 * FRAME_T]

    def full():
        return enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough

    def picture(a, n, h, dense=0.5):
        """Figure-like bytes: blobs, rows of (mask, ink)"""
        yy, xx = np.mgrid[0:h, 0:8 * n]
        blob = ((xx - 4 * n) / (4.0 * n)) ** 2 + ((yy - h / 2) / (h / 2.0)) ** 2 < 0.9
        ink = blob & (rnd.rand(h, 8 * n) < dense) if dense < 1 else blob
        ib, mb = np.packbits(ink, 1), np.packbits(~blob, 1)
        for y in range(h):
            cells = range(n) if not y & 1 else range(n - 1, -1, -1)
            for i, col in enumerate(cells):
                mem[a + 2 * (y * n + i)], mem[a + 2 * (y * n + i) + 1] = int(mb[y, col]), int(ib[y, col])

    def run(figs, letters=(), line=None):
        """One pass: figs = (type, x, y, bytes wide, lines, picture address); letters = (DE, tall) written behind the list"""
        c['unit cases'] += 1
        chk.frame = c['unit cases']
        mem[recs:recs + 256] = bytes(256)           # not-address: records
        mem[order:order + 24] = bytes(24)                   # not-address: entries
        for i, (t, x, y, n, h, a) in enumerate(figs):
            r = recs + 16 * (i + 1)
            gx, gy = wx + x & 0xFFFF, wy + y & 0xFFFF
            mem[r:r + 12] = bytes((t, 0x80, 0, 0, 8 * n, h, gx & 255, gx >> 8, gy & 255, gy >> 8, a & 255, a >> 8))        # not-address
            mem[order + i] = 16 * (i + 1)
        reg[:27] = R0[:27]
        clock[0] += 3 * FRAME_T
        base = reg[TT] = 0
        start = clock[0] - clock[0] % FRAME_T + (line * LINE_T if line is not None else PASS_IN)
        chk.time = start
        chk.step(PASS, list(reg), None)
        reg[PC] = CALL
        first, end = True, CALL + 3
        while first or reg[PC] != end:
            p = reg[PC]
            if p in STOPS and p != OVER and (first or p != CALL):
                chk.time = start + reg[TT] - base
                if p not in (FIRST, AGAIN) or chk.pending:
                    chk.step(p, [int(v) for v in reg[:27]], bytes(mem))
            first = False
            ops[mem[p]]()
        chk.trial = None                        # the pass's rest is not run here
        chk.time = start + reg[TT] - base + 18000           # not-address: T the logic takes
        if chk.fast is not None:
            q = [int(v) for v in reg[:27]]
            q[PC] = AFTER
            chk.step(AFTER, q, bytes(mem))
        for de, tall in letters:
            letter(de, tall, 0)
        chk.step(OVER, list(reg), None)

    def letter(de, tall, iff, line=None):
        q = list(R0)
        mem[TALL] = 255 if tall else 0
        q[D], q[E], q[IFF] = de >> 8, de & 255, iff
        if line is not None:
            clock[0] += 3 * FRAME_T
            chk.time = clock[0] - clock[0] % FRAME_T + (line + 63) * LINE_T        # not-address: lines
        chk.step(LETTER, q, bytes(mem))

    def other(pc, iff=0, line=None):
        q = list(R0)
        q[IFF] = iff
        if line is not None:
            clock[0] += 3 * FRAME_T
            chk.time = clock[0] - clock[0] % FRAME_T + (line + 63) * LINE_T        # not-address: lines
        chk.step(pc, q, bytes(mem))
    at = lambda col, row: RAM + (row & 0x18) * 256 + 32 * (row & 7) + col       # noqa: E731
    kinds = [t for k, (_c, ts) in G.KINDS.items() for t in ts]
    # every size: whole, over each edge, odd and even lines, two moments
    for i, (n, h, y0, y1) in enumerate(SIZES):
        if full():
            break
        picture(heap, n, h, (0.5, 0.9, 1)[i % 3])
        t = kinds[i % len(kinds)]
        for x, y in ((40, (y0 + y1) // 2), (48, min(y1, (y0 + y1) // 2 + 1)), (8, y0), (248 - 8 * n, y1), (96, min(y0 + 1, y1)), (96, max(y0, y1 - 3))):
            run([(t, x, y, n, h, heap)])
        run([(t, 56, min(64, y1), n, h, heap), (kinds[-i % len(kinds)], 64, 72, 2, 16, heap)])
    # other bytes at one address; the first and the last byte alone
    for k in (0, 1, 95, 40, 63):
        if not full():
            picture(heap, 2, 24)
            run([(148, 80, 80, 2, 24, heap)])
            mem[heap + (k & ~1) + 1] ^= 0xFF                # not-address: other dots
            run([(148, 80, 80, 2, 24, heap)])
    # a figure that is hit: its own picture in its own colour, then the smoke
    for i, t in enumerate((147, 170, 45, 1)):
        if not full():
            picture(heap + 0x600, 2, 24)
            run([(t, 80, 80 + i, 2, 24, heap + 0x600)])
            run([(G.HIT, 80, 80 + i, 2, 24, heap + 0x600)])
            picture(heap + 0x700, 2, 16)
            run([(G.HIT, 80, 80 + i, 2, 16, heap + 0x700)])
    # platforms behind, between and in front; types that look alike
    for i, p in enumerate(G.PLATFORMS * 3):
        if full():
            break
        picture(heap, 3, 32, 0.7)
        picture(heap + 0x400, 2 + i % 3, 16, 1)             # not-address: beside it
        a, b = (1, 80, 60 + i, 3, 32, heap), (p, 80 + 8 * (i % 4 - 1), 60 + 3 * i, 2 + i % 3, 16, heap + 0x400)             # not-address
        run([a, b])
        run([b, a])
        run([a, b, (45, 88, 70, 3, 32, heap)])
        run([a])
    # more pictures than the pattern memory holds, twice; then many at once
    for turn in range(2):
        for i in range(60):
            if not full():
                run([(1, 40 + 8 * (i % 9), 50 + i, 3, 32, heap + 64 * i), (147, 120, 90, 2, 24, heap + 0x1000 + 48 * i)])               # not-address
    for m in (8, 12, 15):
        if not full():
            run([(kinds[i % len(kinds)], 8 * (i % 6) * 5, 24 * (i // 6) + 4, 2, 24, heap + 96 * i) for i in range(m)])
    # the store runs full with figures on show
    for i in range(6):
        if not full():
            if i % 2:
                q = bytearray(chk.nx.pages[G.HOOK_PAGE])
                q[patch.syms['v_spage']] = patch.syms.get('PG_FULL', 85)               # not-address: a page
                chk.nx.pages[G.HOOK_PAGE] = q
                c['store flushed'] += 1
            run([(1, 40, 50 + i, 3, 32, heap + 64 * i), (147, 120, 90, 2, 24, heap + 0x1000)])                  # not-address
    # letters: in a pass (cut out from the next list on), changed, gone; outside of one at once
    picture(heap, 8, 56, 0.9)
    big = [(31, 64, 40, 8, 56, heap), (1, 40, 60, 3, 32, heap + 0x800)]         # not-address
    for i, text in enumerate(([], [(at(10 + k, 8), 0) for k in range(5)], [(at(10 + k, 8), 0) for k in range(5)], [(at(9 + k, 7), 1) for k in range(9)],
                              [(at(9 + k, 7), 1) for k in range(9)], [], [], [(at(4 + 3 * k, 5 + k % 5), 0) for k in range(9)],
                              [(at(4 + 3 * k, 5 + k % 5), 0) for k in range(9)])):
        if not full():
            run(big, text)
    run(big)
    for k in range(8):
        if not full():
            run(big)
            letter(at(8 + k, 5 + k % 5), k & 1, 1)
            letter(at(9 + k, 5 + k % 5), k & 1, 1)
    # a type that is another creature in some level: every such level, and back
    was = mem[LEVEL]
    for level in (0, 3, 6, 1, 3):
        if not full():
            mem[LEVEL] = level
            picture(heap + 0x800, 3, 16)
            run([(t, 32 + 40 * i, 80, 3, 16, heap + 0x800) for i, t in enumerate(G.LEVTYPES + (1,))])
    mem[LEVEL] = was
    # everything goes: a new screen, the card; an empty list
    for pc in (NEW, CARD):
        if not full():
            run(big)
            other(pc)
            run([])
            run(big)
    # an interrupt inside a hook that runs with interrupts on
    for line in (243, 244, 245, 246):          # not-address: video lines
        if not full():
            run(big)
            chk.crossed = line
            letter(at(9, 7), 1, 1, line)
            chk.crossed = False
    c['interrupts inside a hook'] = c['late interrupts']
    if not enough and not c['late interrupts']:
        chk.fail('no interrupt came inside a hook')
    if not enough and c['figures shown'] < c['unit cases']:
        chk.fail('the unit cases show too few figures', c['figures shown'])
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    chk.result()
    return c


def negatives(y):
    """{name: poke}: a planted fault for every hook and rule"""
    ret, nop3 = b'\xc9', bytes(3)
    return {'figure one line off': {'figure.p_y': b'\x23'},
            'a figure that is hit changes its colour': {'find.p_hit': b'\x3e\x0b'},
            'a platform does not cut': {'figure.p_plat': nop3},
            'a letter does not cut': {'h_char.p_char': nop3},
            'letters of the last pass do not cut': {'text': ret},
            'new bytes of a picture are not seen': {'find.p_same': b'\xb7\xc9'},
            'an open gap is filled as an inside': {'flood.p_up': b'\xaf\x00\x00'},
            'the outline is missing': {'parts.p_line': b'\xaf\x00\x00'},
            'a level\'s own colours are not taken': {'relevel.p_level': b'\xc9'},
            'the knight takes the princess\'s colour': {('sprites.p_left', 1): b'\xe0'},
            'a new list keeps the old figures': {'h_begin.p_begin': nop3},
            'a cleared screen keeps the sprites': {'hide': ret},
            'the change does not wait': {'towait.p_wait': b'\x01\x01\x00'},
            'the fast logic\'s speed stays': {'slow.p_own': b'\x3e\x03\x00'},
            'R one off': {('h_begin.p_r', 1): b'\x00'},
            'an interrupt is lost': {'exit.p_late': b'\x18'}}


def negative_patches(z80):
    from . import z80tonex as zt
    prof = G.load_profile()
    for name, poke in negatives({k: int(v, 16) for k, v in prof['hooks']['syms'].items()}).items():
        p = G.Patch(prof, poke=poke)
        p.apply(zt.load_snapshot(z80))
        yield name, p
