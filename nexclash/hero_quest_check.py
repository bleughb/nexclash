"""Hero Quest: the verify, the unit cases and the planted faults of nexclash/hero_quest.py.

The recording runs on the original. At every patched place the original's code and the build's real code (hook page, alt ROM image,
patterns, sprites on a model of the Next) run from the recording's own state to where the game goes on; memory and every register are
compared, R with them. At every copy of the view the sprite layer must be, dot for dot and colour for colour, what the game's own order,
masks and boxes make of the pictures, worked out here without the hooks' lists; its black dots must be the original's in the buffer.
"""
import collections

from . import hero_quest as H, hooklib, hwaddr, lookcheck, runchecks, spritecheck, visiblecheck
from .hero_quest import PAGE, RAM, S, _np

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
FRAME_T, LINE_T = 70908, 228    # not-address: the 128K's
TOP, VIEW = 16, 176             # not-address: the view's first line on the screen, its lines
RECS, RECLEN = S('local.records'), 18           # not-address: bytes of a record
BUF = S('local.viewbuf')
MASKS = S('local.mask.table')
FROZEN, ROOM = S('local.list.frozen'), S('local.room.colour')
WIDTHS = {0: 2, 2: 3, 3: 3, 4: 5, 5: 6}         # the record's kind of drawing -> bytes a line
DRAWER = (S('local.pointer.draw'), S('local.record.restore'))     # the drawers' code: their own operands lie in it
A, F, B, C, D, E, HH, L, IXH, IXL, IYH, IYL, SP, _, I, R, XA, XF, XB, XC, XD, XE, XH, XL, PC, TT, IFF = range(27)
ALL = tuple(i for i in range(24) if i not in (13,)) + (IFF,)
# what a drawer leaves in the registers and nothing reads: the record loop takes BC and HL from the stack and loads A, DE, BC', DE', HL' before any use, the pointer's
# callers load A, IX, HL, BC and DE at once
REC_FREE = (A, F, B, C, D, E, HH, L, XB, XC, XD, XE, XH, XL, XA, XF)
CUR_FREE = REC_FREE
SITE = {S(n): n.replace('local.', '') for n in H.SITES}
BEGIN, REC, CUR, SHOW, REST, CURO = (S('local.' + n) for n in ('list.begin', 'record.draw', 'pointer.draw', 'view.copy', 'record.restore',
                                                              'pointer.restore'))
ATTR, CLRS, CLRB, FILL, WHOLE, MENU, BOX, PANEL = (S('local.' + n) for n in (
    'attr.blank', 'screen.clear', 'buffer.clear', 'buffer.fill', 'picture.whole', 'menu.load', 'box.draw', 'panel.draw'))
BACKS = S('local.attr.back1'), S('local.attr.back2'), S('local.floor.fill')
LOOP = S('local.main.loop')
MAXDEBT = -6000                 # not-address: the asm's
SIZE = {S(n): size for n, (_l, size) in H.SITES.items()}


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the sprites' palette and the pattern port"""

    def __init__(self, sim, patch, rom, **k):
        lib = {2 * b + i: bytes(d[PAGE * i:PAGE * (i + 1)]) for b, d in patch.extra_banks.items() for i in (0, 1)}
        self.lib, self.rom, self.hook = lib, rom, bytearray(lib[H.HOOK_PAGE])
        self.slots, self.colour, self.at, self.half, self.loads = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, None, 0
        self.cop, self.cadr, self.due, self.playing = bytearray(2048), 0, None, False           # not-address: the Copper's memory
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == H.HOOK_PAGE:
            self.hook[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == H.HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    # ---- the Copper: one list, run once, from line 192 on or at once
    def clock(self, t):
        """The machine's time at a patched place: T since the recording's start, 0 = the picture's first line"""
        self.real, self.t_last = max(self.now(), t), self.R[TT]
        if self.due is not None and self.now() >= self.due:
            self.run_list()

    def start_list(self):
        now = self.now()
        line = now % FRAME_T / LINE_T
        if self.cop[0] & 0x80:                  # not-address: WAIT
            if bytes(self.cop[:2]) != b'\x80\xc0':
                self.c['the Copper waits for another line!'] += 1
            to = (192 - line) * LINE_T          # not-address: the first line below the picture
            self.due = now + (to if to >= 0 else to + FRAME_T)
            self.c['changes at the next picture\'s end'] += 1
            return
        old = self.sprites()
        self.run_list()
        if line < 192 and any(y - 1 <= line <= y + 16 for x, y, n, k in set(old) ^ set(self.sprites())):         # not-address: lines
            self.c['a figure changes while the beam is in it!'] += 1
        self.c['changes at once'] += 1

    def moves(self):
        for i in range(2, 2048, 2):             # not-address: the Copper's memory
            r, v = self.cop[i], self.cop[i + 1]
            if r == v == 0xFF:
                return
            yield r, v
        self.c['a Copper list without an end!'] += 1

    def run_list(self, attrs=None):
        """The list as it leaves the sprites; attrs: a copy to work on (what will be), else the machine's own"""
        a, n = self.attrs if attrs is None else attrs, 0
        for r, v in self.moves():
            if r == 0x34:                       # not-address: NextReg number
                n = v
            elif 0x35 <= r <= 0x38 or r == 0x79:        # not-address: NextReg numbers
                a[n][4 if r == 0x79 else r - 0x35] = v          # not-address: NextReg numbers
                n = n + (r == 0x79) & 127       # not-address: NextReg number
            elif r == 0x7F and attrs is None:   # not-address: NextReg number
                self.nr[r] = v
            elif r != 0x7F:                     # not-address: NextReg number
                self.c['the Copper writes another register!'] += 1
        if attrs is None:
            self.due = None
        return a

    def _attr(self, *a):
        if self.playing:
            self.c['a sprite written by the program itself!'] += 1
        hooklib.NextModel._attr(self, *a)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x60:                         # not-address: NextReg number
            self.cop[self.cadr] = v
            self.cadr = self.cadr + 1 & 2047    # not-address: the Copper's memory
        elif reg == 0x61:                       # not-address: NextReg number
            self.cadr = self.cadr & 0x700 | v
        elif reg == 0x62:                       # not-address: NextReg number
            self.cadr = self.cadr & 255 | (v & 7) << 8
            self.due = None
            if v >> 6 == 1:
                self.start_list()
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at, self.half = v, None
        elif reg in (0x41, 0x44):               # not-address: NextReg numbers
            own = self.nr.get(0x43, 0) & 0x70 == 0x20           # not-address: the sprites' first palette
            if reg == 0x44 and self.half is None:               # not-address: NextReg number
                self.half = v
                return
            if own:
                self.colour[self.at] = v << 1 | (v & 1 | v >> 1 & 1) if reg == 0x41 else self.half << 1 | v & 1      # not-address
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

    def coming(self):
        """The sprites when the list has run"""
        return self.attrs if self.due is None else self.run_list([list(a) for a in self.attrs])

    def sprites(self, attrs=None):
        """[(x, y, pattern, sixteen)] of those on show, later in front"""
        out = []
        for a in self.attrs if attrs is None else attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBE != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((a[0] + 256 * (a[2] & 1) - 32, a[1] + 256 * (a[4] & 1) - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] >> 4))
        return out

    def layer(self):
        """The sprite layer: 192 x 256 dots, sixteen * 16 + entry; 0 where nothing is"""
        np = _np()
        area = np.zeros((192, 256), np.uint8)
        for x, y, n, k in self.sprites(self.coming()):
            b = np.frombuffer(bytes(self.pattern[128 * n:128 * n + 128]), np.uint8).reshape(16, 8)          # not-address
            lay(area, np.stack((b >> 4, b & 15), 2).reshape(16, 16), x, y, k)
        return area


def lay(area, pic, x, y, k):
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(area.shape[0], y + h), max(0, x), min(area.shape[1], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0] + 16 * k


class Truth:
    """What the sprite layer has to be, from the game's records, order, masks and boxes"""

    def __init__(self, patch):
        self.patch, self.items, self.boxes, self.cur, self.black, self.made = patch, [], [], None, False, None
        self.kind = {a: (H.KINDS.index(k), h) for a, k, h in H.pictures(patch.prof)}
        self.pics = {a: patch.art.boxes['%04X' % a] for a in self.kind}
        self.shown = self.empty()

    @staticmethod
    def empty():
        return _np().zeros((192, 256), _np().uint8)

    def figure(self, m, ix):
        """-> (picture, x, y) when the record is a figure the build shows"""
        a, t, h = m[ix + 10] | m[ix + 11] << 8, m[ix + 6], m[ix + 5]
        if a not in self.kind or self.kind[a][1] != h or t not in (2, 3):
            return None
        x, y = m[ix + 2] - (m[ix + 4] >> 1), m[ix + 3] - h
        x = x & ~7 if t == 2 else x
        if not 4 <= x < 229 or y < 0 or m[ix + 3] > VIEW or sum(1 for q in self.items if q[0]) >= 10:       # not-address: the edges
            return None
        return a, x, y + TOP

    def record(self, m, ix):
        f, t = self.figure(m, ix), m[ix + 6]
        if t in WIDTHS:
            a, h, w = m[ix + 10] | m[ix + 11] << 8, m[ix + 5], WIDTHS[t]
            x, y = m[ix + 2] - (m[ix + 4] >> 1), m[ix + 3] - h + TOP
            np = _np()
            raw = np.frombuffer(bytes(m[a + i & 0xFFFF] for i in range(w * h)), np.uint8).reshape(h, w)
            s = x & 7 if t == 3 else 0
            if s:
                bits = np.zeros((h, 8 * w + 8), np.uint8)
                bits[:, s:s + 8 * w] = np.unpackbits(raw, axis=1)
                raw = np.packbits(bits, axis=1)
            table = np.frombuffer(bytes(m[MASKS:MASKS + 256]), np.uint8)
            self.items.append((f, (np.unpackbits(table[raw], axis=1) == 0, x & ~7, y)))
        return bool(f)

    def draw(self):
        if not any(f for f, _c in self.items):
            return self.empty()
        area = self.empty()
        # a piece's mask covers what was drawn before it: scenery is seen there, or, in front of a figure behind, the floor's colour
        for f, (dots, x, y) in self.items:
            h, w = dots.shape
            y0, y1, x0, x1 = max(0, y), min(192, y + h), max(0, x), min(256, x + w)
            if y0 < y1 and x0 < x1:
                sub = area[y0:y1, x0:x1]
                hit = dots[y0 - y:y1 - y, x0 - x:x1 - x] & (sub != 0)
                sub[hit] = sub[hit] & 0xF0 | H.OUTLINE if f else 0
            if f:
                lay(area, self.pics[f[0]], f[1] - 1, f[2] - 1, self.kind[f[0]][0])
        if self.cur:
            lay(area, self.patch.art.boxes['pointer'], self.cur[0], self.cur[1], H.KINDS.index('pointer'))
        return area

    def figures(self):
        return [f for f, _c in self.items if f]


class Checker:
    """Original and build from one state at every patched place"""

    def __init__(self, patch, speed=0, collect=0):
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.speed, self.collect = patch, speed, collect
        self.rom = patch.altrom_low[1] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.nx = Next(self.sim, patch, self.rom, speed=speed, t_line=LINE_T, lines=311, fast=FAST)         # not-address: lines
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.truth, self.frame, self.passes, self.at = Truth(patch), 0, [], None
        self.costs, self.seen, self.own_dots, self.sink = collections.defaultdict(list), spritecheck.Passes(), lookcheck.Own(), None
        self.late, self.extra, self.time = False, 0.0, 0.0
        self.why, self.err, self.bal, self.worst = [], collections.defaultdict(list), 0, []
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
        self.nx.playing = True

    def balance(self):
        """The hooks' own count of time in hand, units of 4 T"""
        at = self.patch.syms['v_bal']
        b = self.nx.hook if self.nx.slots[0] != H.HOOK_PAGE else self.sim.memory
        return int.from_bytes(bytes(b[at:at + 2]), 'little', signed=True)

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
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        before = nx.now()
        r[:27] = regs[:27]
        nx.t_last = r[TT]
        r[PC] = pc
        n, t_wait, low = 0, self.patch.syms['t_wait'], regs[SP]
        v = regs[I] << 8 | 255
        vector = mem[v] | mem[v + 1 & 0xFFFF] << 8
        while n < 400000:                       # not-address: instruction budget
            p = r[PC]
            if p == stop and r[SP] >= regs[SP]:
                break
            if p == t_wait:                     # the wait: its time and fetches, without running it
                w = r[HH] << 8 | r[L]
                if w > 1:
                    r[TT] += 32 * (w - 1)       # not-address: T a round
                    r[R] = r[R] & 128 | r[R] + 6 * (w - 1) & 127
                    r[HH], r[L] = 0, 1
            if p == vector and nx.slots[0] == 0xFF:     # an interrupt that came in the hook is handed to the game: not run here
                self.c['late interrupts'] += 1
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
        return bytes(m[:]), list(r), nx.now() - before

    def step(self, pc, regs, mem):
        np, name = _np(), SITE[pc]
        self.c[name] += 1
        self.nx.clock(self.time - 63 * LINE_T)  # not-address: lines from the interrupt to the picture
        t, ix, free, may = self.truth, regs[IXH] << 8 | regs[IXL], (), []
        stop, figure = pc + SIZE[pc], False
        back = mem[regs[SP]] | mem[regs[SP] + 1] << 8
        if pc == BEGIN:
            t.items, t.boxes = [], []
        elif pc == REC:
            figure = t.record(mem, ix)
            if figure:
                stop, free, may = back, REC_FREE, [(BUF, BUF + 32 * VIEW), DRAWER]
        elif pc == CUR:
            if t.figures():
                x = mem[S('local.pointer.record') + 2] - (mem[S('local.pointer.record') + 4] >> 1) & 255
                y = (mem[S('local.pointer.record') + 3] - mem[S('local.pointer.record') + 5] & 255) + TOP
                t.cur, figure = (x & ~3, y), True
                stop, free, may = back, CUR_FREE, [(BUF, BUF + 32 * VIEW)]
        elif pc == REST:
            t.items = []
        elif pc == CURO:
            t.cur = None
        elif pc in (CLRB, FILL, WHOLE, MENU):
            t.items, t.cur = [], None
        elif pc == BOX and t.figures():
            off, w, h = mem[ix] | mem[ix + 1] << 8, mem[ix + 2] + 2, mem[ix + 3] + 2
            t.items.append((None, (np.ones((8 * h, 8 * w), bool), off % 32 * 8, TOP + off // 32)))
        elif pc == PANEL and t.figures():
            t.items.append((None, (np.ones((64, 128), bool), 64, TOP)))          # not-address: the panel's dots
        if pc in (CLRS, WHOLE, MENU):
            t.shown = t.made = t.empty()
            if pc == WHOLE and mem[S('local.picture.length') + 1] == 0x1B:      # not-address: with its colours
                t.black = False
        was = t.shown
        om, o = self.original(pc, regs, mem, stop)
        bm, b, spent = self.patched(pc, regs, mem, stop)
        if bm is None:
            self.fail('%s: the build does not come back' % name, hex(regs[PC]))
            return
        self.costs[name if not figure else name + ' (sprite)'].append((o[TT], spent))
        self.extra += spent - o[TT]
        self.why.append((name, round(spent - o[TT])))
        now = self.balance()
        if now != 32767 and now != MAXDEBT:             # not-address: the ends of the hooks' own count
            self.err[name + ' (sprite)' * figure].append(spent - o[TT] + 4 * (now - self.bal))
        self.bal = now
        self.c['T original'] += o[TT]
        self.c['T build'] += round(spent)
        bad = [i for i in ALL if i not in free and o[i] != b[i]]
        if bad:
            self.fail('%s: registers' % (name + ' (sprite)' * figure), [(i, o[i], b[i]) for i in bad[:6]])
        om, bm = np.frombuffer(bytes(om), np.uint8), np.frombuffer(bm, np.uint8)
        d = om != bm
        for a, _old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[:RAM] = False
        d[regs[SP] - 64:regs[SP]] = False       # not-address: dead stack
        for lo, hi in may:
            d[lo:hi] = False
        if d.any():
            self.fail('%s: memory' % name, [hex(int(x)) for x in np.nonzero(d)[0][:6]])
        if self.stack > 40:                     # not-address: bytes of the game's stack a hook may take
            self.fail('%s: the stack' % name, self.stack)
        if pc == ATTR:
            a = regs[A]
            t.black = a & 7 == a >> 3 & 7
        elif pc in BACKS:
            t.black = False
        if pc == SHOW:
            t.made = t.draw()
        if pc == SHOW or pc == ATTR or pc in BACKS:
            t.shown = t.empty() if t.black or t.made is None else t.made
        if pc == SHOW or pc in (ATTR, CLRS, WHOLE, MENU) + BACKS:
            self.layer(pc, mem, was)

    def layer(self, pc, mem, was):
        np, t, nx = _np(), self.truth, self.nx
        got = nx.layer()
        bad = int((got != t.shown).sum())
        if bad:
            ys, xs = np.nonzero(got != t.shown)
            self.fail('%s: dots of the sprite layer' % SITE[pc], bad, (int(xs[0]), int(ys[0])), len(t.figures()))
        self.c['layers compared'] += 1
        if pc != SHOW:
            return
        figs = t.figures()
        self.c['figures shown'] += len(figs)
        self.c['most figures'] = max(self.c['most figures'], len(figs))
        self.c['pointer over a room'] += bool(t.cur)
        if figs:
            cell = mem[S('local.room.cell')]                    # the screen's own colours say whether the figures can be seen
            if (cell & 7 == cell >> 3 & 7) != t.black:
                self.fail('hidden, or shown, against the screen\'s own colours', hex(cell))
            view = np.unpackbits(np.frombuffer(bytes(mem[BUF:BUF + 32 * VIEW]), np.uint8).reshape(VIEW, 32), axis=1)
            mine = t.made[TOP:TOP + VIEW]
            ink = (mine & 15) == H.INK
            self.c['black dots'] += int(ink.sum())
            wrong = int((ink & (view == 0)).sum())
            if wrong:
                self.fail('black dots the original has not', wrong)
            paper = nx.colour[16 * nx.sprites()[0][3] + H.OUTLINE] >> 1 if nx.sprites() else None
            want = self.papers[mem[ROOM] >> 3 & 15]
            if paper != want and nx.sprites():
                self.fail('the outline is not the room\'s colour', paper, want)
        if self.sink:
            self.sink(self, mem)

    @property
    def papers(self):
        at = self.patch.syms['papers']
        return self.patch.code[at:at + 16]

    def loop(self, now):
        """The main loop begins again: the pass's time, original and build"""
        if self.at is not None:
            self.passes.append((now - self.at, self.extra))
            if self.extra > 3000 and now - self.at < 12 * FRAME_T:              # not-address: a pause is not a pass
                self.worst = sorted(self.worst + [(round(self.extra), self.frame, round(now - self.at), self.why)], key=lambda q: -q[0])[:40]
        self.at, self.extra, self.why = now, 0.0, []

    def result(self):
        for k, v in self.nx.c.items():
            if k.endswith('!') and v:
                self.c[k] += v
        return self.c, self.ex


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
        if pc == LOOP:
            chk.loop(designsim.T(m))
            return False
        regs = [int(v) for v in m.R[:27]]
        mem = m.view().tobytes()
        chk.time = designsim.T(m)
        chk.step(pc, regs, mem)
        return False
    _m, n, err = designsim.walk(rzx_path, set(SITE) | {LOOP}, hit, last=stop)
    chk.frame = n
    if err:
        chk.fail('replay stopped', err)
    verify.last = chk
    c, ex = chk.result()
    c['frames'] = n
    c.update(pace(chk))
    return (c, ex, chk.states) if collect else (c, ex)


def pace(chk):
    """The passes' time, original over build, all and the worst third; per mille"""
    ps = [p for p in chk.passes if p[0] < 12 * FRAME_T]         # not-address: a pause is not a pass
    if len(ps) < 3:
        return {}
    k = len(ps) // 3
    rate = lambda q: 1000 * sum(o for o, _x in q) / sum(o + x for o, x in q)        # noqa: E731
    return {'pace per mille, all': round(rate(ps)), 'pace per mille, worst third': round(min(rate(ps[i * k:(i + 1) * k]) for i in range(3))),
            'passes': len(ps), 'most T over the original in a pass': round(max(x for _o, x in ps))}


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)"""
    c = getattr(checker, 'chk', checker).c
    return c['T original'], c['T build']
