"""Enduro Racer, "Enhanced movement" (asm/enduro_racer_ahead.asm, asm/enduro_racer_move.asm): its check. The game as it was and the build with the line on
run side by side from a recorded state, each by its own clock, with the interrupts where a frame has them and the same keys at the same time. After every
update memory, registers, the writes to the sound chip, the random numbers and the painted picture have to be the original's, though the step was worked
out ahead of its time and may have been done twice. The pictures in between are worked out here once more, from two updates of the original alone."""
import copy
from collections import Counter

from . import enduro_racer as er, enduro_racer_painted as pp, enduro_racer_painted_check as ck
from .dma import SimDMA

S, T = er.S, er.T
FRAME, IRQ = 312 * 224, ck.IRQ_LINE * 224
CORE = 0x33
OWN = (20, 21)                          # the lists and the page of the pictures in between: nothing is in them at the start
EXTENDED = {0xD7: ('ahi',), 0xDB: ('bhi',), 0xDF: ('flags',), 0xE3: ('w0', 'w1'), 0xE7: ('r0', 'r1'), 0xEB: ('p0', 'p1'), 0xEF: ('q0', 'q1'), 0xF3: ('clear',), 0xF7: ('fill',)}


class Blitter(SimDMA):
    """The DMA of core 3.03: its second dimension, memory's real addresses, the byte that is left out, the fill. Five clocks a byte at 28 MHz (a fill:
    three), as ck.Machine's."""

    def __init__(self, machine):
        SimDMA.__init__(self, machine.sim, {'nr': machine.nr})
        self.n, self.x = machine, {}

    def _wr6(self, port, value):
        if value == 0xC3:
            self.x = {}
        if value in EXTENDED:
            self.pending = ['x' + k for k in EXTENDED[value]]
        else:
            SimDMA._wr6(self, port, value)

    def _follow(self, name, value):
        if name[0] == 'x':
            self.x[name[1:]] = value
        else:
            SimDMA._follow(self, name, value)

    def _run(self, port):
        flags = self.x.get('flags', 0)
        if not flags:
            return SimDMA._run(self, port)
        if flags & ~15 or not self.a_to_b or self.kind != [False, False] or not self.ready or not self.step[1] == 1 or port & 255 != 0x6B:
            raise ValueError('DMA: a job this model does not know')
        x, w = self.x, lambda k: self.x.get(k + '0', 0) | self.x.get(k + '1', 0) << 8
        two = flags & 2
        width, rows, sa, sb = (w('w') or 1, w('r') or 1, w('p'), w('q')) if two else (self.length or 1, 1, 0, 0)
        real, fill, clear = flags & 1, flags & 8, x.get('clear') if flags & 4 else None
        a, b = self.ca, self.cb
        if real:
            a, b = a | x.get('ahi', 0) << 16, b | x.get('bhi', 0) << 16
        for k in range(rows):
            at, to = a + k * sa, b + k * sb
            if fill:
                data = [x['fill']] * width
            else:
                data = self.n.peek(at - (width - 1) * (self.step[0] < 0), width, real)
                if self.step[0] < 0:
                    data = data[::-1]
            if clear is not None and not fill:
                under = self.n.peek(to, width, real)
                data = [u if v == clear else v for v, u in zip(data, under)]
            self.n.poke(to, data, real)
        if two:
            self.ready = False
        else:                                   # it goes on from there
            self.ca, self.cb, self.ready = (a + (0 if fill else width)) & 0xFFFF, (b + width) & 0xFFFF, False
            if real:
                x['bhi'] = (b + width) >> 16
        t = width * rows * (3 if fill else 5)
        self.sim.registers[25] += t
        self.jobs, self.bytes, self.t = self.jobs + 1, self.bytes + width * rows, self.t + t


class Machine(ck.Machine):
    """... with two pages of pictures, the Copper, the keys, and every picture that comes on show kept"""

    def __init__(self, sim, pages, **k):
        self.fresh()
        ck.Machine.__init__(self, sim, pages, **k)
        self.nr[1], self.copier = CORE, Blitter(self)

    def fresh(self):
        self.cop, self.cop_at, self.keys, self.writes, self.in_irq = bytearray(2048), 0, None, [], False

    # memory by its real address
    def peek(self, a, n, real):
        if not real:
            return [self.sim.memory[(a + i) & 0xFFFF] for i in range(n)]
        out = []
        while n:
            p, at = (a >> 13) - 32, a & 8191
            k = min(n, 8192 - at)
            if p in (10, 11, 14):               # not-address: banks 5 and 7 are not there
                raise ValueError('DMA: page %d by its real address' % p)
            slot = next((s for s, q in self.slots.items() if q == p), None)
            out += self.sim.memory[slot * 8192 + at:slot * 8192 + at + k] if slot is not None else self.pages[p][at:at + k]
            a, n = a + k, n - k
        return out

    def poke(self, a, data, real):
        if not real:
            if (a & 0xFFFF) + len(data) > 0x10000:
                raise ValueError('DMA: over the end of memory')
            self.sim.memory[a & 0xFFFF:(a & 0xFFFF) + len(data)] = list(data)
            return
        while data:
            p, at = (a >> 13) - 32, a & 8191
            k = min(len(data), 8192 - at)
            if not pp.L2A <= p < pp.L2A + 12:
                raise ValueError('DMA: writes page %d' % p)
            slot = next((s for s, q in self.slots.items() if q == p), None)
            if slot is not None:
                self.sim.memory[slot * 8192 + at:slot * 8192 + at + k] = list(data[:k])
            else:
                self.pages[p][at:at + k] = list(data[:k])
            a, data = a + k, data[k:]

    def nextreg(self, reg, v):
        if reg == 0x60:
            self.cop[self.cop_at] = v
            self.cop_at = (self.cop_at + 1) & 2047
        elif reg == 0x61:
            self.cop_at = self.cop_at & 0x700 | v
        elif reg == 0x62:
            self.cop_at = self.cop_at & 0xFF | (v & 7) << 8
        ck.Machine.nextreg(self, reg, v)

    def read_port(self, regs, port, *_):
        if not port & 1:
            down, out = self.keys(self.now()) if self.keys else (), 0xFF
            for row, bit in down:
                if not port >> 8 + row & 1:
                    out &= ~(1 << bit)
            return out
        if port == 0x253B and self.sel == 1:
            return self.nr[1]
        return ck.Machine.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port in (0xFFFD, 0xBFFD) and not self.in_irq:
            self.writes.append((port, value))
        ck.Machine.write_port(self, regs, port, value)

    def scrolls(self):
        """NR 0x16 in every line of a frame, the Copper's list run from its start (mode 3); the second frame's, and the same from then on"""
        now = self.nr.get(0x16, 0)
        if self.nr.get(0x62, 0) >> 6 != 3:
            return [now] * 312
        last = None
        for _ in range(3):
            out, at, line = [], 0, 0
            while line < 312:
                a, b = self.cop[at], self.cop[at + 1]
                if a & 0x80:
                    to, h = (a & 1) << 8 | b, a >> 1 & 63
                    if to >= 312 or h > 55 or to < line:
                        break
                    out += [now] * (to + (h > 31) - len(out))
                    line = to
                elif a:
                    if a != 0x16:
                        raise ValueError('the Copper writes NextReg %02X' % a)
                    now = b
                at += 2
            out += [now] * (312 - len(out))
            if out == last:
                return out
            first, last = last if last else out, out
        raise ValueError('the Copper: another picture in every frame')

    def view(self):
        import numpy as np
        if not self.l2:
            return None
        b = np.concatenate([np.array(self.page(2 * self.nr[0x12] + i), np.int16) for i in range(6)]).reshape(192, 256)
        s = self.scrolls()
        return np.stack([np.roll(b[y], -s[y]) for y in range(192)])


class Card(ck.Card, Machine):
    """... for the set-up"""

    def __init__(self, sim, pages, card, **k):
        self.fresh()
        pages.update({p: [0xA5] * pp.PAGE for p in OWN})
        ck.Card.__init__(self, sim, pages, card, **k)
        self.nr[1], self.copier = CORE, Blitter(self)

    def nextreg(self, reg, v):
        (Machine if 0x60 <= reg <= 0x62 else ck.Card).nextreg(self, reg, v)


class Moved(object):
    """The build with "Enhanced movement" on: `base`, the painted one, that is loaded; and what is in its place from the first clear on"""

    def __init__(self, profile=None, music=None, hurt=None):
        profile = profile or er.load_profile()
        self.base = ck.Painted(profile=profile, pack=pp.reader_bank(profile['painted_hooks'], ck.NXB), music=music, move=True)
        if hurt:
            for (page, at), data in hurt.items():
                b = bytearray(self.base.extra_banks[page // 2])
                b[page % 2 * pp.PAGE + at:page % 2 * pp.PAGE + at + len(data)] = data
                self.base.extra_banks[page // 2] = bytes(b)
        self.syms = {k: int(v, 16) for k, v in profile['moved_hooks']['syms'].items()}
        self.music, self.extra_banks, self.pack = music, self.base.extra_banks, self.base.pack
        table = self.extra_banks[pp.MCODE // 2][pp.PAGE + self.syms['sites'] - 0xE000:]      # not-address: slot 7
        self.sites, new = [], {}
        for k in range(self.syms['SITES_N']):
            r = table[5 * k:5 * k + 5]
            new[r[0] | r[1] << 8] = bytes(r[2:])
        self.jumps = new
        for at, was, now in self.base.sites:
            self.sites.append((at, was, new.pop(at, now[:3]) + now[3:]))
        first = {S(n): T.expected(n) for n in er.T.defines_names()} if hasattr(er.T, 'defines_names') else {}
        self.sites += [(at, first.get(at), now) for at, now in sorted(new.items())]

    def image(self, memory, hooks):
        m = list(memory)
        for a, _, data in self.sites:
            m[a:a + len(data)] = data
        m[0x2000:0x4000] = hooks
        return m


class Template(object):
    """The machine as the game's first clear and the start of a race leave it"""

    def __init__(self, patch, first):
        self.patch, self.first, self.art = patch, bytes(first), ck.paintings()[2]
        go, y = S('local.race.begin'), patch.syms
        sim, n = ck.boot(patch.base, first, start=(0xFFF0, go), make=Card)      # not-address: a stack
        self.on = sim.memory[y['v_on']]
        n.slots.pop(5)
        n.__class__ = Machine
        er.low_z80n().install(sim, n.nextreg)
        er.go(sim, (go + 3,), limit=20000000)
        sim.registers[24] = S('local.panel.clear')
        er.go(sim, (S('local.panel.clear') + 3,), limit=9000000)
        ck.interrupt(sim)
        self.start = sim, n
        self.hooks, self.pages = bytes(sim.memory[0x2000:0x4000]), {k: bytes(v) for k, v in n.pages.items()}
        self.state = {k: getattr(n, k) for k in ('l2', 'pal', 'pattern', 'attrs', 'nr', 'clip', 'slots', 'cop', 'cop_at')}

    def next(self, memory, registers, line=0):
        sim = er.machine(self.patch.image(memory, self.hooks), registers, patched=True)
        n = Machine(sim, {k: list(v) for k, v in self.pages.items()}, line=line)
        for k, v in self.state.items():
            setattr(n, k, copy.deepcopy(v))
        n.copier.st['nr'] = n.nr
        sim.memory[self.patch.syms['v_turn']] = memory[S('local.var.turn')]
        regs = list(sim.registers)
        sim.registers[12], sim.registers[24], sim.registers[26] = 0xFFF0, self.patch.syms['refresh'], 0
        sim.memory[0xFFF0], sim.memory[0xFFF1], under = er.SHOWN & 255, er.SHOWN >> 8, sim.memory[0xFFF0:0xFFF2]
        er.go(sim, (er.SHOWN,), limit=9000000)
        sim.memory[0xFFF0:0xFFF2], sim.registers[:] = under, regs
        n.t_last, n.real = regs[25], float(n.line_ * n.t_line)
        return sim, n


# ---- the two machines side by side -------------------------------------------------------------------------------------------------
class Ear(object):
    """The original's ports: the keys at its time, the writes to the sound chip, and when the keyboard was read"""

    def __init__(self, run):
        self.run, self.writes, self.reads = run, [], []

    def read_port(self, registers, port, *_):
        if port & 255 == 0x1F:
            return 0
        out = 0xFF
        if not port & 1:
            t = self.run.t_o()
            self.reads.append(t)
            for row, bit in self.run.keys(t):
                if not port >> 8 + row & 1:
                    out &= ~(1 << bit)
        return out

    def write_port(self, registers, port, value, *_):
        if port in (0xFFFD, 0xBFFD) and not self.run.in_irq:
            self.writes.append((port, value))


class Picture(object):
    """One that came on show: when (T of 3.5 MHz), the game's own or one in between, the dots, how far on it was made for (256 the game's own)"""

    def __init__(self, t, own, view, far):
        self.t, self.own, self.view, self.far = t, own, view, far


class Pair(object):
    """The game and the build with the line on from the same state, update by update. keys: a function of the time (T of 3.5 MHz from the start) -> the
    keys that are down, (half row, bit)."""

    def __init__(self, tpl, memory, registers, line=0, keys=None, c=None):
        self.c, self.tpl, self.y, self.keys = Counter() if c is None else c, tpl, tpl.patch.syms, keys or (lambda t: ())
        r = list(registers)
        r[26] = 1
        self.o = er.machine(memory, r)
        self.base, self.o0, self.waits, self.in_irq = line * 224, r[25], 0, False
        self.ear = Ear(self)
        self.o.set_tracer(self.ear)
        self.p, self.n = tpl.next(memory, r, line)
        self.p.registers[26] = 1
        self.n.keys = lambda t: self.keys(t - self.base)
        self.n_reads, read = [], self.n.read_port
        self.texts, self.shown, self.held, self.draws, self.drawn, self.snap, self.redone = [], [], None, [], 0, 0, 0
        self.updates, self.behind = 0, 0
        self.shadow = []                        # the original's 5CEA and 7C34: when they changed
        self.at = {S('local.chance'): self.chance, self.y['h_snap']: self.snapped, self.y['redo']: self.again}
        self.states = []
        assert read

    def t_o(self):
        return self.o.registers[25] - self.o0 + self.waits

    def t_p(self):
        return self.n.now() - self.base

    # the random number: the game takes the processor's R; both get the same
    def chance(self):
        self.p.registers[15] = self.draws[self.drawn] if self.drawn < len(self.draws) else 0
        self.drawn += 1

    def snapped(self):
        self.snap = self.drawn

    def again(self):
        self.drawn = self.snap
        self.redone += 1

    def run(self, sim, stop, at, now, before=None, after=None, limit=20000000):
        """To an address in `stop`, an interrupt where a frame has it (the beam's line IRQ_LINE)"""
        ops, m, r, k = sim.opcodes, sim.memory, sim.registers, 0
        shift = self.base - IRQ
        due, inside, pc = (now() + shift) // FRAME + 1, None, r[24]
        while not k or pc not in stop or inside:
            if at and pc in at:
                at[pc]()
            prev = pc
            ops[m[pc]]()
            pc = r[24]
            k += 1
            if k > limit:
                raise ValueError('did not get to its end: at %04X' % pc)
            if inside and pc == inside[0] and r[12] == inside[1]:
                inside = None
                if after:
                    after()
            if now() + shift >= due * FRAME:
                if r[26]:
                    back = pc, r[12]
                    if sim.accept_interrupt(r, m, prev):
                        inside, pc, due = back, r[24], due + 1
                        if before:
                            before()
                elif now() + shift >= due * FRAME + 32:
                    due += 1
                    self.c['interrupts lost: %s' % ('the original' if sim is self.o else 'the build')] += 1

    def original(self):
        """The original's next update: from where it is to behind the copy"""
        o, m = self.o, self.o.memory
        plots = ck.Plots(o)
        plots.texts = self.texts
        plots.at[S('local.chance')] = lambda: self.draws.append(o.registers[15])
        plots.at[START] = lambda: setattr(plots, 'memory', bytes(m))
        old = [None]

        def speed():
            v = m[WAY_ON], m[SPEED]
            if v != old[0]:
                old[0] = v
                self.shadow.append((self.t_o(), v))
        for a in SPEED_WRITERS:
            plots.at[a] = speed

        def irq(flag):
            self.in_irq = flag
        self.run(o, (er.SHOWN,), plots.at, self.t_o, lambda: irq(True), lambda: irq(False))
        self.waits += ck.WAITS
        speed()
        plots.after = bytes(m)
        plots.done = self.t_o()
        # letters of the loop's part before the next marks belong to the next picture
        later = ck.Plots(o)
        self.texts = later.texts = []
        return plots

    def step(self):
        """One update of both, compared"""
        c, n, p, o, y = self.c, self.n, self.p, self.o, self.y
        plots = self.original()
        self.states.append(plots)

        def before():
            n.in_irq = True
            self.was = n.nr.get(0x12), p.memory[y['v_flip']], p.memory[y['v_due']]
            if self.held is not None:
                v = n.view()
                if v is None or (v != self.held).any():
                    c['a picture on show was changed!'] += 1

        def after():
            n.in_irq = False
            if n.l2 and (n.nr.get(0x12) != self.was[0] or self.held is None):
                self.held = n.view()
                own = bool(self.was[1])
                self.shown.append(Picture(self.t_p(), own, self.held, 256 if own else p.memory[y['frac_']] + 1))
        self.run(p, (er.SHOWN,), self.at, self.t_p, before, after)
        self.updates += 1
        c['updates'] += 1
        self.same(plots)
        return plots

    def same(self, plots):
        c, o, p, n, y = self.c, self.o, self.p, self.n, self.y
        a, b, sp, ahead = o.memory, p.memory, o.registers[12], p.memory[y['v_fast']]
        mine = list(p.registers[:29])
        if ahead:                               # what the original has in its second registers by now
            alt = b[y['pl_alt']:y['pl_alt'] + 8]
            mine[16:24] = [alt[1], alt[0], alt[3], alt[2], alt[5], alt[4], alt[7], alt[6]]
        for i in er.CMP:
            if o.registers[i] != mine[i]:
                c['register %d!' % i] += 1
        if n.slots != {1: pp.HOOK, 4: 4, 6: 0, 7: 1}:
            raise ValueError('pages left %s' % n.slots)
        if n.nr[7] & 3 != (3 if ahead else 0):
            c['speed left!'] += 1
        skip = set(er.SCRATCH) | set(er.IRQ_VARS) | {at + i for at, _, new in self.tpl.patch.sites for i in range(len(new))}
        bad = [i for i in range(0x4000, 0x10000) if a[i] != b[i] and i not in skip and not sp - 120 <= i < sp] if a[0x4000:] != b[0x4000:] else []
        if bad:
            c['memory %04X!' % bad[0]] += 1
            self.bad = bad
        if len(self.draws) != self.drawn:
            c['random numbers!'] += 1
        if self.ear.writes != n.writes:
            c['the sound chip!'] += 1
        late = self.t_p() - self.t_o()
        self.behind = late
        c['updates ahead'] += bool(ahead)


START = ck.START
WAY_ON, SPEED = S('local.var.way.on'), S('local.var.speed')
SPEED_WRITERS = ()
