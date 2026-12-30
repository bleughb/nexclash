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
POINTER_ROWS = H.POINTER_LINES
D_REST = -29                    # not-address: the asm's R of the restore's hook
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
    """The picture's dots that are not 0 into the area, + 16 x k"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(area.shape[0], y + h), max(0, x), min(area.shape[1], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0] + 16 * k if k else p[p != 0]


def CSim(mem, regs, stop):
    """The game's own code from where regs stand to stop -> (memory, registers; their T from 0)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem), config={'int_active': 0})
    for i in range(27):
        s.registers[i] = regs[i]
    s.registers[TT] = 0
    s.run(regs[PC], stop)
    return s.memory, list(s.registers)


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
        self.want, self.crossed = False, False
        self.drawn, self.left = [], set()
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
        self.took = False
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
        return bytes(m[:]), list(r), nx.now() - before

    def step(self, pc, regs, mem):
        np, name = _np(), SITE[pc]
        self.c[name] += 1
        self.nx.clock(self.time - 63 * LINE_T)  # not-address: lines from the interrupt to the picture
        t, ix, free, may = self.truth, regs[IXH] << 8 | regs[IXL], (), []
        stop, figure = pc + SIZE[pc], False
        back = mem[regs[SP]] | mem[regs[SP] + 1] << 8
        if pc == BEGIN:
            t.items, t.boxes, self.drawn = [], [], []
        elif pc == REC:
            figure = t.record(mem, ix)
            if (mem[ix + 10] | mem[ix + 11] << 8) in t.kind:
                self.drawn.append(t.items[-1][0] if figure else (ix, 0, 0))         # not-address
            if figure:
                stop, free, may = back, REC_FREE, [(BUF, BUF + 32 * VIEW), DRAWER]
        elif pc == CUR:
            if t.figures():
                x = mem[S('local.pointer.record') + 2] - (mem[S('local.pointer.record') + 4] >> 1) & 255
                y = (mem[S('local.pointer.record') + 3] - mem[S('local.pointer.record') + 5] & 255) + TOP
                x &= ~3
                if any(x + 16 > f[1] - 1 and x < f[1] - 1 + H.WIDE and y + 8 > f[2] - 1 and y < f[2] - 1 + H.HIGH for f in t.figures()):
                    t.cur, figure = (x, y), True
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
        if pc in (BOX, PANEL) and t.cur:
            self.fail('a box is drawn over the pointer', name)
        if pc in (CLRS, WHOLE, MENU):
            t.shown = t.made = t.empty()
            if pc == WHOLE and mem[S('local.picture.length') + 1] == 0x1B:      # not-address: with its colours
                t.black = False
        was = t.shown
        bm, b, spent = self.patched(pc, regs, mem, stop)
        if pc == SHOW and bm is not None and b[L] | b[HH] << 8 != BUF:         # the hook copied the first lines: both to the copy's end
            self.c['copies begun by the hook'] += 1
            self.c['lines copied by the hook, most'] = max(self.c['lines copied by the hook, most'], ((b[L] | b[HH] << 8) - BUF) // 32)
            stop = S('local.copy.end') + 3      # not-address: behind its JP PE
            more, last = CSim(bm, b, stop)
            bm, b, spent = bytes(more), last, spent + last[TT]
        om, o = self.original(pc, regs, mem, stop)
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
        if self.want and pc == BEGIN:           # a state for the unit cases
            self.states.append((pc, list(regs), bytes(mem)))
            self.want = False
        if self.crossed and not self.took:
            self.fail('an interrupt inside a hook is lost', name)
        if self.err[name] and pc != SHOW and abs(self.err[name][-1]) > 700:             # not-address: T
            self.fail('the hooks\' count of their own time is off', name, round(self.err[name][-1]))
        bad = [i for i in ALL if i not in free and o[i] != b[i]]
        if bad:
            self.fail('%s: registers' % (name + ' (sprite)' * figure), [(i, o[i], b[i]) for i in bad[:6]])
        if figure and self.at is not None and self.c[name] % 40 == 0:
            self.unread(name, back, o, om, free)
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
        return bytes(om)

    def unread(self, name, back, o, om, free):
        """The registers a left-out drawing would have changed, filled with junk: the game's own code from there to the end of the copy
        that shows the pass does the same with them"""
        end, junk = S('local.copy.end') + 3, list(o)          # not-address: behind its JP PE
        for i in free:
            junk[i] = o[i] ^ 0x5A                # not-address: any other value
        m1, r1 = self.original(back, o, om, end)
        m2, r2 = self.original(back, junk, om, end)
        self.c['left-out registers tried'] += 1
        if bytes(m1) != bytes(m2) or r1[TT] != r2[TT] or r1[SP] != r2[SP]:
            self.fail('%s: the game reads a register that is not kept' % name)
        self.left |= {i for i in free if r1[i] != r2[i]}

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
            self.looks(mem, figs)
            paper = nx.colour[16 * nx.sprites()[0][3] + H.OUTLINE] >> 1 if nx.sprites() else None
            want = self.papers[mem[ROOM] >> 3 & 15]
            if paper != want and nx.sprites():
                self.fail('the outline is not the room\'s colour', paper, want)
        if self.sink:
            self.sink(self, mem)

    def looks(self, mem, figs):
        """Every figure's lines on the sprite layer against the game's own picture data, less what later pieces cover; and that each
        record of a hero or monster has its sprites"""
        np, t = _np(), self.truth
        ons = {(x, y, k) for x, y, _n, k in self.nx.sprites(self.nx.coming())} if not t.black else {(f[1] - 1, f[2] - 1, t.kind[f[0]][0]) for f in figs}
        self.seen.add(self.frame, self.drawn, [f for f in figs if (f[1] - 1, f[2] - 1, t.kind[f[0]][0]) in ons])
        if t.black:
            return
        got = self.nx.layer()
        front = np.zeros((192, 256), bool)
        if t.cur:
            lay(front, self.patch.art.boxes['pointer'] != 0, t.cur[0], t.cur[1], 0)
        for f, (dots, x, y) in reversed(t.items):
            if f:
                h, k = t.kind[f[0]][1], t.kind[f[0]][0]
                raw = np.zeros((192, 256), bool)
                bits = np.unpackbits(np.frombuffer(bytes(mem[f[0]:f[0] + 3 * h]), np.uint8).reshape(h, 3), axis=1).astype(bool)
                lay(raw, bits, f[1], f[2], 0)
                near = np.zeros((192, 256), bool)
                near[f[2] - 1:f[2] + h + 1, max(0, f[1] - 1):f[1] + 25] = True                     # not-address: the picture's 24 dots
                others = front.copy()
                for g in figs:                                  # another figure of the same kind in the same box
                    if g != f and t.kind[g[0]][0] == k and abs(g[1] - f[1]) < 32 and abs(g[2] - f[2]) < 48:         # not-address: a box
                        near[max(0, g[2] - 1):g[2] + 47, max(0, g[1] - 1):g[1] + 31] = False         # not-address: a box
                mine = near & (got == 16 * k + H.INK)
                where = lambda a: {(int(q[1]), int(q[0])) for q in np.argwhere(a)}         # noqa: E731
                self.own_dots.add(self.frame, H.KINDS[k], where(mine), where(raw & near), covered=where(others & (raw | mine)))
                lay(front, self.pics_of(f) != 0, f[1] - 1, f[2] - 1, 0)         # a figure is solid: nothing behind shows in its body
            hh, w = dots.shape
            y0, y1, x0, x1 = max(0, y), min(192, y + hh), max(0, x), min(256, x + w)
            if y0 < y1 and x0 < x1:
                front[y0:y1, x0:x1] |= dots[y0 - y:y1 - y, x0 - x:x1 - x]

    def pics_of(self, f):
        return self.truth.pics[f[0]]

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
        if self.passes and len(self.states) < self.collect and self.truth.shown.any():
            self.want = True

    def result(self):
        for k, v in self.nx.c.items():
            if v and (k.endswith('!') or k.startswith('changes at')):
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


def pace_line(c):
    return 'pace %.3f, worst third %.3f; most T over the original in one of %d passes: %d; %d changes at once, %d at the picture\'s end' % (
        c['pace per mille, all'] / 1000, c['pace per mille, worst third'] / 1000, c['passes'], c['most T over the original in a pass'],
        c['changes at once'], c['changes at the next picture\'s end'])


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)"""
    c = getattr(checker, 'chk', checker).c
    return c['T original'], c['T build']


UNIT_EX = {}


def unit_tests(patch, states=(), enough=None):
    """What one recording does not show, on a room of it: every picture in both ways of drawing, cut by every kind of furniture, by other
    figures, by boxes and the panel; the edges; ten figures and more; every way a screen goes and comes back; the change of the figures with
    the beam in every line; an interrupt inside each hook"""
    if not states:
        raise ValueError('the unit cases need a state of a recording')
    np = _np()
    _pc, R0, M0 = states[0]
    chk = Checker(patch)
    c, mem, pics, frames = chk.c, bytearray(M0), H.pictures(patch.prof), [0]
    back = LOOP
    rec = RECS
    R0 = list(R0)

    def full():
        return enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough

    def at(pc, line=None, **kw):
        """One place, the beam in that line; the original's memory is the next place's"""
        reg = list(R0)
        for k, v in kw.items():
            reg[{'a': A, 'ixh': IXH, 'ixl': IXL, 'iff': IFF, 'd': D, 'e': E, 'h': HH, 'l': L}[k]] = v
        if pc == BEGIN:                         # each case on an empty floor
            mem[BUF:BUF + 32 * VIEW] = bytes(32 * VIEW)
        mem[reg[SP]:reg[SP] + 2] = back.to_bytes(2, 'little')
        frames[0] += 1
        chk.frame = frames[0]
        line = 100 + 37 * frames[0] % 90 if line is None else line               # not-address: lines, away from the interrupt's
        chk.time = (frames[0] * 3 * 311 + line + 63) * LINE_T                    # not-address: lines of three frames
        got = chk.step(pc, reg, bytes(mem))
        if got is not None:
            keep = {a: mem[a:a + len(new)] for a, _o, new in patch.sites}
            mem[RAM:] = got[RAM:]
            for a, v in keep.items():
                mem[a:a + len(v)] = v

    def record(a, x, feet, lines, how, line=None):
        mem[rec:rec + RECLEN] = bytes((1, 0, x + 12 & 255, feet, 24, lines, how, 0, 0, 0, a & 255, a >> 8)).ljust(RECLEN, b'\0')
        place = BUF + 32 * (feet - lines) + ((x & 255) >> 3) & 0xFFFF
        mem[rec + 14:rec + 16] = place.to_bytes(2, 'little')
        at(REC, line, ixh=rec >> 8, ixl=rec & 255)

    def figure(n, x, feet, how=2):
        record(pics[n % len(pics)][0], x, feet, pics[n % len(pics)][2], how)

    def show(line=None):
        c['unit cases'] += 1
        at(SHOW, line)

    def furniture(k, x, feet, lines=40, line=None):
        record(S('local.pointer.picture') + 64 + 97 * (k % 40), x, feet, lines, (0, 2, 3, 4, 5)[k % 5], line)         # not-address: any bytes serve

    def box(col, y, w, h):
        a = 0x5B80                                                              # not-address: any free bytes: the box's own four
        mem[a:a + 4] = (32 * 8 * (y // 8) + col).to_bytes(2, 'little') + bytes((w - 2, h - 2))
        at(BOX, ixh=a >> 8, ixl=a & 255)

    mem[S('local.list.frozen')] = 0
    at(CLRS)
    at(BACKS[0])
    # every picture: alone, behind furniture of each kind, behind another figure, in front of it
    for n in range(len(pics)):
        if full():
            break
        how, x = 2 + n % 2, 4 * (7 + n % 9)
        at(BEGIN)
        figure(n, x, 100, how)
        show()
        at(BEGIN)
        figure(n, x, 100, how)
        furniture(n, x + 4 * (n % 11 - 6), 80 + n % 40, 20 + n % 30)
        show()
        at(BEGIN)
        figure(n + 5, x + 4 * (n % 9 - 4), 90 + n % 20, 3)
        figure(n, x, 100, how)
        figure(n + 9, x + 4 * (n % 7 - 3), 104, 2 + n // 2 % 2)
        furniture(n + 2, x + 16, 120, 60)
        show()
    # a piece moves, changes its drawing or goes: the cut goes with it
    for k in range(10):
        if full():
            break
        at(BEGIN)
        figure(3, 100, 100)
        furniture(k, 96 + 4 * (k % 3), 100)
        show()
        if k % 3 == 0:
            at(BEGIN)
            figure(3, 100, 100)
            show()
        elif k % 3 == 1:                        # other bytes at the same address, behind a cleared buffer, as a new room's
            at(CLRB)
            a = S('local.pointer.picture') + 64 + 97 * k                       # not-address: the piece's
            was = bytes(mem[a:a + 240])
            mem[a:a + 240] = bytes(255 - v for v in was)
            at(BEGIN)
            figure(3, 100, 100)
            furniture(k, 96 + 4 * (k % 3), 100)
            show()
            mem[a:a + 240] = was
            at(CLRB)
    # edges: left, right, top, bottom; ten figures, an eleventh and a twelfth
    for x, feet in ((4, 60), (8, 48), (0, 60), (228, 60), (224, 176), (229, 70), (232, 176), (100, 176), (100, 177), (100, 30), (100, 44)):
        for how in (2, 3):
            if not full():
                at(BEGIN)
                figure(x, x & ~3 if how == 3 else x, feet, how)
                furniture(x, max(0, x - 8), feet, 24)
                show()
    at(BEGIN)
    for k in range(12):
        figure(5 * k, 4 + 16 * k, 60 + 9 * k, 2 + k % 2)
    show()
    # boxes, the panel, the pointer
    for k in range(12):
        if full():
            break
        at(BEGIN)
        figure(k, 60 + 4 * k, 60, 2 + k % 2)
        figure(k + 7, 120, 110)
        p = S('local.pointer.record')
        mem[p + 2], mem[p + 3], mem[p + 4], mem[p + 5] = 60 + 13 * k, 50 + 5 * k, 24, POINTER_ROWS
        mem[p + 14:p + 16] = (BUF + 32 * (mem[p + 3] - POINTER_ROWS) + (mem[p + 2] - 12 >> 3)).to_bytes(2, 'little')        # not-address
        if k % 2:                               # the game draws the pointer after them
            box(6 + k, 16 + 8 * (k % 4), 4 + k, 5)
        else:
            at(PANEL, h=0xC0, l=0, d=BUF >> 8, e=(BUF & 255) + 8)         # not-address: any bytes serve
        show()
        at(CUR)
        show()
        at(REST)
        at(CURO)
        show()
    # the screen goes and comes back
    for pc in (ATTR, CLRS, WHOLE, MENU, CLRB, FILL):
        for home in BACKS:
            for line in (20, 70, 100, 150, 200, 290):                           # not-address: video lines
                if full():
                    break
                at(BEGIN)
                figure(line, 100, 100)
                figure(line + 3, 60, 70)
                show()
                mem[S('local.picture.length') + 1] = 0x1B if line & 16 else 0x18                # not-address: with colours, without
                at(pc, line, a=0)
                at(home, (line * 7) % 300)                                      # not-address: video lines
                at(BEGIN)
                figure(line, 100, 104)
                show(line)
                at(BEGIN)                       # a list without its restore
                show(line)
    # the interrupt's line passes inside each short hook
    for pc in (BEGIN, REST, CURO, CLRB, FILL, BACKS[0]):
        if not full():
            chk.crossed = True
            at(pc, 246.6, iff=1)                # not-address: video line
            chk.crossed = False
            c['interrupts inside a hook'] += 1
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    chk.result()
    return c


# ---- saves on the SD card -----------------------------------------------------------------------------------------------------
CARD_SAVE, CARD_SAVED = 0x5F1F, 0x5F62      # not-address: the game saves the hero the menu stands on: from here, to here
CARD_LOAD, CARD_LOADED = 0x5F7F, 0x5FF2     # not-address: it loads one, comparing name and slot until they fit
CARD_QUEST, CARD_QUESTED = 0x6546, 0x6552   # not-address: it loads a quest tape's 1,024 bytes
CARD_DRAW = (0x8C21, 0x8D2B, 0x9D7A)        # not-address: the drawing and the pause in between, left out


def card_cases(nex, patch):
    """The game's own save and load code in the finished build, every card call held against what the hardware test proved (sdengine.Card),
    IM 2: heroes A and B saved, each loaded, one saved again, one renamed, one never saved, a quest tape's block. -> faults"""
    from . import sdengine
    slot_at, heroes = S('local.hero.slot'), {0: 0x9100, 1: 0x9200}      # not-address: where this case keeps the two heroes' 26 bytes
    names, renamed = S('local.hero.names'), {}                          # NAME PLAYER's letters, by slot
    bad, files = [], {}

    def run(at, slot):
        m = sdengine.Card(nex, patch, files, p7ffd=0x10, im=2, game_area=False)           # not-address: the game's paging
        for a in CARD_DRAW + (CARD_SAVED, CARD_LOADED, CARD_QUESTED):
            m.poke(a, 0xC9)
        # the hero's 26 bytes stand where the game's own 0x7B5F says (its IX): kept here at a place of the case's
        for a, v in enumerate(b'\xDD\x21' + heroes.get(slot, 0x9300).to_bytes(2, 'little') + b'\xC9'):     # not-address: LD IX,nn / RET
            m.poke(0x7B5F + a, v)                                        # not-address: the routine that gives a hero's place
        m.poke(slot_at, slot)
        for k, name in renamed.items():
            text = (m.peek(names + 2 * k) | m.peek(names + 2 * k + 1) << 8) + 3
            for a, v in enumerate(name):
                m.poke(text + a, v)
        return m, at

    def go(m, at, what):
        how, _R, b = m.call(at, {}, sp=0x6D70)                            # not-address: below the start's SP
        bad.extend('%s: %s' % (what, x) for x in b[:2])
        return how

    def save(slot, mark):
        m, at = run(CARD_SAVE, slot)
        body = bytes((mark + i) & 255 for i in range(26))
        for i, v in enumerate(body):
            m.poke(heroes[slot] + i, v)
        if go(m, at, 'save %d' % slot) != 'ret':
            bad.append('save %d did not come back' % slot)
        return bytes(m.peek(0x65ED + i) for i in range(13)), body          # not-address: the 13 bytes it saves first

    def load(slot, want, what):
        m, at = run(CARD_LOAD, slot)
        how = go(m, at, what)
        got = tuple(bytes(m.peek(a + i) for i in range(n)) for a, n in ((0x65E0, 13), (heroes[slot], 26)))    # not-address: loaded there
        if how != 'ret' or got != want:
            bad.append('%s: %s, not the hero asked for' % (what, how))

    a, b = save(0, 0x10), save(1, 0x40)
    load(0, a, 'load A with B saved after it')
    load(1, b, 'load B')
    load(0, a, 'load A again')
    newer = save(0, 0x90)
    load(0, newer, 'the same hero saved twice')
    renamed[0] = b'BOB   '
    bob = save(0, 0xB0)
    load(0, bob, 'a renamed hero')
    renamed.clear()
    load(0, newer, 'the old name again, the renamed hero saved after it')
    if sorted(files) != ['BOB___-1.TAP', 'GRUGNI-2.TAP', 'SIGMAR-1.TAP']:
        bad.append('the files are %s' % sorted(files))
    renamed[0] = b'NOBODY'
    m, at = run(CARD_LOAD, 0)
    if go(m, at, 'a name never saved') != 'tape':
        bad.append('a name never saved: not on to the tape')
    renamed.clear()
    for slot, at, what in ((3, CARD_LOAD, 'a hero never saved'), (0, CARD_QUEST, 'a quest tape, none on the card')):
        m, at = run(at, slot)
        if go(m, at, what) != 'tape':
            bad.append(what + ': not on to the tape')
    data = bytes(i * 7 & 255 for i in range(1024))
    check = 0x32                                                          # not-address: the quest tapes' flag byte
    for v in data:
        check ^= v
    files[patch.sd.name] = (1026).to_bytes(2, 'little') + b'\x32' + data + bytes((check,))
    m, at = run(CARD_QUEST, 0)
    if go(m, at, 'a quest block on the card') != 'ret' or bytes(m.peek(0x4000 + i) for i in range(1024)) != data:    # not-address: the screen
        bad.append('a quest block on the card does not load')
    return bad


def card_fault(z80):
    """The planted fault: a save does not name its file, and goes where the last card call did. -> True when card_cases sees it"""
    import tempfile
    from . import z80tonex as zt
    p = H.Patch(H.load_profile(), poke={('card_sv', 1): bytes(3)})      # not-address: the CALL after PUSH AF
    with tempfile.TemporaryDirectory() as tmp:
        nex = tmp + '/card.nex'
        zt.convert(z80, nex, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        return bool(card_cases(nex, p))


def negatives(y):
    """{name: poke}: a planted fault for every hook and rule"""
    ret, nop3 = b'\xc9', bytes(3)
    return {'figure one line off': {('h_rec.p_y', 1): b'\x10'},
            'the change waits for a line of the picture': {('list.p_line', 1): b'\x64'},
            'the change does not wait': {('list.p_wait', 1): b'\x00'},
            'a figure in front does not clear the one behind': {('floor8', 3): b'\x18'},
            'furniture does not cut': {('wipe8', 3): b'\x18'},
            'a box does not cut': {'h_box.p_box': b'\xaf'},
            'the panel does not cut': {'h_panel.p_panel': b'\xaf'},
            'a moved piece is not seen': {'same': ret},
            'new bytes of a piece are not seen': {'newroom': ret},
            'a pattern on show is written': {'newset.p_vis': b'\x00'},
            'one colour keeps the sprites': {'sprites_off': ret},
            'the colours come back without the sprites': {'back': ret},
            'a cleared screen keeps the sprites': {'hide': ret},
            'a new list keeps the old figures': {'h_begin.p_begin': nop3},
            'a restored background keeps the figures': {'h_rest.p_rest': nop3},
            'the outline keeps its colour': {'paper': ret},
            'R one off': {('h_rest.p_r', 1): bytes((D_REST + 1 & 127,))},
            'an interrupt is lost': {'exit2.p_late': b'\x18'}}


def negative_patches(z80):
    from . import z80tonex as zt
    prof = H.load_profile()
    for name, poke in negatives({k: int(v, 16) for k, v in prof['hooks']['syms'].items()}).items():
        p = H.Patch(prof, poke=poke)
        p.apply(zt.load_snapshot(z80))
        yield name, p
