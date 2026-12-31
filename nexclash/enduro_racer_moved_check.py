"""Enduro Racer, "Enhanced movement" (asm/enduro_racer_ahead.asm, asm/enduro_racer_move.asm): its check. The game as it was and the build with the line on
run side by side from a recorded state, each by its own clock, with the interrupts where a frame has them and the same keys at the same time. After every
update memory, registers, the writes to the sound chip, the random numbers and the painted picture have to be the original's, though the step was worked
out ahead of its time and may have been done twice. The pictures in between are worked out here once more, from two updates of the original alone."""
import copy
import random
from collections import Counter

from . import enduro_racer as er, enduro_racer_painted as pp, enduro_racer_painted_check as ck, hwaddr
from .dma import SimDMA

S, T = er.S, er.T
FRAME, IRQ = 312 * 224, ck.IRQ_LINE * 224
CORE = 0x33
BIG = 96                                # the first page only a Next with 2 MB has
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
        self.cop, self.cop_at, self.keys, self.pad, self.writes, self.in_irq = bytearray(2048), 0, None, None, [], False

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
        if port & 255 == 0x1F and self.pad:
            return self.pad(self.now())
        if port == hwaddr.PORT_NEXT_REG_DATA and self.sel == 1:
            return self.nr[1]
        return ck.Machine.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port in (hwaddr.PORT_AY_REG, hwaddr.PORT_AY_DATA) and not self.in_irq:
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


class OneMegabyte(dict):
    """The pages of a Next with 1 MB: from 96 on there are none, what is written there is not kept"""

    def __setitem__(self, k, v):
        if k < BIG:
            dict.__setitem__(self, k, v)

    def pop(self, k, *d):
        return [0xFF] * pp.PAGE if k >= BIG else dict.pop(self, k, *d)


class Small(Card):
    def __init__(self, sim, pages, card, **k):
        Card.__init__(self, sim, OneMegabyte(pages), card, **k)


class OldCore(Card):
    def __init__(self, sim, pages, card, **k):
        Card.__init__(self, sim, pages, card, **k)
        self.nr[1] = CORE - 1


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
            self.base.pack = self.base.extra_banks[pp.PACK_BANK]
        self.syms = {k: int(v, 16) for k, v in profile['moved_hooks']['syms'].items()}
        self.music, self.extra_banks, self.pack = music, self.base.extra_banks, self.base.pack
        table = self.extra_banks[pp.MCODE // 2][pp.PAGE + self.syms['sites'] - 0xE000:]  # not-address: the page in slot 7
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
        m[0x2000:hwaddr.SCREEN] = hooks
        return m


class Template(object):
    """The machine as the game's first clear and the start of a race leave it"""

    def __init__(self, patch, first, make=Card, card=None):
        self.patch, self.first, self.art = patch, bytes(first), ck.paintings()[2]
        go, y = S('local.race.begin'), patch.syms
        sim, n = ck.boot(patch.base, first, card, start=(0xFFF0, go), make=make)  # not-address: a stack for the test
        self.moves = all(sim.memory[a:a + 3] == list(b) for a, b in patch.jumps.items())
        self.on = sim.memory[(patch if self.moves else patch.base).syms['v_on']]        # (without the line it is the other build that runs)
        self.big = self.moves and sim.memory[y['v_big']]
        n.slots.pop(5)
        n.__class__ = Machine
        er.low_z80n().install(sim, n.nextreg)
        er.go(sim, (go + 3,), limit=20000000)
        sim.registers[24] = S('local.panel.clear')
        er.go(sim, (S('local.panel.clear') + 3,), limit=9000000)
        ck.interrupt(sim)
        self.start = sim, n
        self.hooks, self.pages = bytes(sim.memory[0x2000:hwaddr.SCREEN]), {k: bytes(v) for k, v in n.pages.items()}
        self.state = {k: getattr(n, k) for k in ('l2', 'pal', 'pattern', 'attrs', 'nr', 'clip', 'slots', 'cop', 'cop_at')}

    def next(self, memory, registers, line=0):
        sim = er.machine(self.patch.image(memory, self.hooks), registers, patched=True)
        n = Machine(sim, {k: list(v) for k, v in self.pages.items()}, line=line)
        for k, v in self.state.items():
            setattr(n, k, copy.deepcopy(v))
        n.copier.st['nr'] = n.nr
        sim.memory[self.patch.syms['v_turn']] = memory[S('local.var.turn')]
        regs = list(sim.registers)
        sim.registers[12], sim.registers[24], sim.registers[26] = 0xFFF0, self.patch.syms['refresh'], 0  # not-address: a stack for the test
        sim.memory[0xFFF0], sim.memory[0xFFF1], under = er.SHOWN & 255, er.SHOWN >> 8, sim.memory[0xFFF0:0xFFF2]  # not-address: a stack for the test
        er.go(sim, (er.SHOWN,), limit=9000000)
        sim.memory[0xFFF0:0xFFF2], sim.registers[:] = under, regs  # not-address: a stack for the test
        n.t_last, n.real = regs[25], float(n.line_ * n.t_line)
        er.Looks(sim, n.now, self.patch)
        return sim, n


# ---- the pictures in between, once more: from two updates of the original alone -------------------------------------------------------
def way(a, b, far):
    """From a towards b, far / 256 of it; what is left over stays with a"""
    d = abs(b - a) * far >> 8
    return a + d if b >= a else a - d


class Update(object):
    """What a picture has of an update of the original (ck.Plots): its turn, its road, its things"""

    def __init__(self, art, plots, sizes):
        m = plots.memory
        self.art, self.sizes, self.plots, self.stage, self.turn = art, sizes, plots, min(m[S('local.var.stage')], 4), m[S('local.var.turn')]
        self.count, self.texts = m[S('local.var.countdown')], plots.texts
        self.way, self.crash = ~m[S('local.road.scroll')] & 0xFF, plots.after[S('local.var.crash')]
        rows = pp.road_rows(m, S, lambda d: ~d << 1 & 0xFF)                 # how far the player has come at each, twice: its bit 3 is the band
        self.crest = sum(r[1] is None for r in rows)
        self.mid, self.rows = max(0, min(256, rows[0][2])) if self.crest else None, rows
        self.things = {}
        for n, (who, (dist, kind, rec, a, turned, x, y, h)) in enumerate(zip(plots.who, plots.objects)):
            self.things.setdefault(who, []).append(n)

    def key(self, n):
        dist, kind = self.plots.objects[n][:2]
        return 2 * min(dist, 126) + 2 + (kind == 4)

    def stands(self, n):
        """-> its picture's address, the rows left out at its top, twice its middle, the row under its feet; None: nothing of it is drawn"""
        dist, kind, rec, a, turned, x, y, h = self.plots.objects[n]
        at = self.art.find(a)
        if at is None:
            return None
        p, of = self.art.pictures[at[0]]
        if self.sizes and kind and of in self.sizes.series:
            return at + self.sizes.stands(self.art, at[0], at[1], turned, x, y)
        return at + (2 * x + p.shape[1], y - at[1] + p.shape[0])

    def form(self, n):
        """The kind of picture: a rider who begins to jump has another one"""
        a = self.art.find(self.plots.objects[n][3])[0]
        return self.art.pictures[a][1], self.sizes.jumps(self.art, a, self.plots.objects[n][0]) if self.sizes and self.art.pictures[a][1] in self.sizes.series else 0

    def picture(self, n, key, middle, feet):
        """-> (dots, x, y) of thing n with that key, there"""
        art, (dist, kind, rec, a, turned, x, y, h) = self.art, self.plots.objects[n]
        own, out = art.find(a)
        sets, whole = art.sets[own], y + h >= 192
        which = 1 + (rec & 3) if kind == 1 and len(sets) == 5 else rec % 3 if kind == 2 and len(sets) == 3 else 0
        if self.sizes and kind and art.pictures[own][1] in self.sizes.series:
            colours = art.looks['rider' if len(sets) == 5 else 'jeep'][which] if len(sets) > 1 else art.np.arange(256, dtype=art.np.uint8)
            return self.sizes.look(art, own, out, colours, turned, dist, key, whole, h, middle, feet)
        p = sets[which]
        q = p if whole else p[:out + h]
        return q[:, ::-1] if turned else q, (middle - p.shape[1]) >> 1, feet - len(p)


class Between(object):
    """Two updates of the original, one behind the other: what is between their pictures"""

    def __init__(self, a, b):
        self.a, self.b, self.pair = a, b, {}
        self.turn = (b.turn - a.turn + 128 & 0xFF) - 128
        # what jumps does not glide: another stage, the sky turned by more than 32 dots, no road at all, the player down or getting up
        self.jump = a.stage != b.stage or abs(self.turn) > 32 or 80 in (a.crest, b.crest) or a.crash or b.crash
        come = b.way - a.way & 0x7F
        for j, (who, now) in enumerate(zip(b.plots.who, b.plots.objects)):
            for i in a.things.get(who, ()):
                by = a.plots.objects[i][0] - now[0]
                # the same rider unless his record's distance jumps; the same thing at the roadside (its place in the stage's list, which goes round) when it
                # has come nearer by as much as the player went
                if i not in self.pair and (who[0] == 'dust' or (abs(by - come) <= 1 if who[0] == 'scenery' else -8 <= by <= 16)):
                    self.pair[i] = j
                    break

    def road(self):
        """Both roads with a road in every row one of them has one: there as far beside the other's as in the first row that has both"""
        a, b = list(self.a.rows), list(self.b.rows)
        top = next(k for k in range(80) if a[k][1] is not None and b[k][1] is not None)
        for p, q in ((a, b), (b, a)):
            by = [p[top][i] - q[top][i] for i in (0, 2, 3)]
            for k in range(top):
                if p[k][1] is None and q[k][1] is not None:
                    p[k] = (q[k][0] + by[0] & 0xFF, q[k][1], q[k][2] + by[1], q[k][3] + by[2])
        return a, b

    def places(self, far):
        """-> [(number, whose picture, its number, key, twice the middle, feet)] in the order of the old update's things"""
        out = []
        for i in range(len(self.a.plots.objects)):
            j, one, n = self.pair.get(i), self.a, i
            here = one.stands(i)
            if j is None:
                if here:
                    out.append((i, one, i, one.key(i)) + here[2:])
                continue
            there = self.b.stands(j)
            if far > 128:
                one, n = self.b, j
            if not here or not there:
                if not here and not there or not one.stands(n):
                    continue
                raise ValueError('a thing with a picture in only one of two updates')
            out.append((i, one, n) + tuple(way(p, q, far) for p, q in zip((self.a.key(i),) + here[2:], (self.b.key(j),) + there[2:])))
        return out

    def view(self, far):
        """The picture in between, far / 256 of the way"""
        a, b, art = self.a, self.b, self.a.art
        crest = way(a.crest, b.crest, far)
        ends = (b.mid if a.mid is None else a.mid, a.mid if b.mid is None else b.mid)
        mid = way(*ends, far) if a.crest or b.crest else 0
        p, q = self.road()
        rows, near = [], (p, q)[far > 128]
        for k in range(80):
            if k < crest:
                rows.append((k + 1 >> 2 & 1, None, mid))
                continue
            r, s = p[k], q[k]
            come = way(r[0], r[0] + ((s[0] - r[0] + 128 & 0xFF) - 128), far)
            rows.append((come >> 3 & 1, near[k][1], way(r[2], s[2], far), way(r[3], s[3], far)))
        marks = []
        for y, x, n in (a, b)[far > 128].plots.dashes:                      # on the ground: they go with the road's left edge, above a hill's top with its middle
            k = y - pp.HORIZON
            x += mid - ends[far > 128] if k < crest else way(p[k][2], q[k][2], far) - near[k][2]
            marks += [(y, x + i) for i in range(n) if x + i < 256] if 0 <= x < 256 else []
        out = pp.scene(art, a.stage, a.turn + way(0, self.turn, far), rows, marks, (), (), 0)
        for i, one, n, key, middle, feet in sorted(self.places(far), key=lambda t: (-t[3], -a.key(t[0]))):      # as far away: as they were before
            pp.put(art.np, out, *one.picture(n, key, middle, feet))
        if 0 < a.count < 16:
            g = 3 - (a.count >> 2)
            pp.put(art.np, out, art.count[g], *pp.COUNT[g])
        for c, r, g in a.texts:
            if g is not None:
                pp.put(art.np, out, art.letters[g], 8 * c, r)
        return out


    def measured(self, c, fars):
        """What has to hold of any picture in between, whatever way it is made: each thing between its two places, always on in the same direction; no
        smaller while it comes nearer; as far across the road as before and behind; who is in front in both pictures is in front in between"""
        a, b = self.a, self.b
        steps = [{t[0]: t[3:] for t in self.places(far)} for far in fars]
        p, q = ([(0, 0, r[2], r[-1]) for r in rows] for rows in self.road())

        def across(rows, middle, feet):         # how far a thing is from the road's middle, in roads
            row = rows[min(79, max(0, feet - 1 - pp.HORIZON))]
            return (middle - row[2] - row[3]) / (2.0 * max(8, row[3] - row[2])), row[3] - row[2]
        for i, j in self.pair.items():
            s, e = a.stands(i), b.stands(j)
            if not s or not e:
                continue
            line = [(a.key(i),) + s[2:]] + [t[i] for t in steps] + [(b.key(j),) + e[2:]]
            c['ways'] += 1
            for k in range(3):
                up = [y[k] - x[k] for x, y in zip(line, line[1:])]
                if min(up) < 0 < max(up):
                    c['a thing goes back and forth!'] += 1
            tall = [-(b if far > 128 else a).picture(j if far > 128 else i, k[0], 0, 0)[2] for far, k in zip((0,) + tuple(fars) + (256,), line)]
            up = [y - x for x, y in zip(tall, tall[1:])]        # (its feet at 0: where it begins is how tall it is)
            if a.sizes and a.form(i) == b.form(j) and min(up) < 0 < max(up):
                c['a thing shrinks and grows!'] += 1
            if a.plots.objects[i][1] in (1, 2, 4) and pp.HORIZON < min(s[3], e[3]) and max(s[3], e[3]) <= 192:      # its feet are in the view
                u, v = across(p, *s[2:])[0], across(q, *e[2:])[0]
                for far, t in zip(fars, steps):
                    rows = [(0, 0, way(x[2], y[2], far), way(x[3], y[3], far)) for x, y in zip(p, q)]
                    off, w, wide = min((max(min(u, v) - w, w - max(u, v), 0) * wide, w, wide) for w, wide in (
                        across(rows, t[i][1], t[i][2] + k) for k in (0, -1, 1)))        # (its feet are on a whole row)
                    c.off.append((round(off, 1), a.plots.objects[i][1], far, i, round(u, 2), round(v, 2), round(w, 2), round(wide), s[2:], e[2:], t[i][1:]))
        for i, j in self.pair.items():
            for g, h in self.pair.items():
                before = (-a.key(i), i) < (-a.key(g), g) and (-b.key(j), j) < (-b.key(h), h)
                if before:
                    c['who is in front'] += 1
                    c['who is in front changes in between!'] += sum((-t[i][0], -a.key(i), i) > (-t[g][0], -a.key(g), g) for t in steps if i in t and g in t)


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
            for row, bit in self.run.down(t):
                if not port >> 8 + row & 1:
                    out &= ~(1 << bit)
        return out

    def write_port(self, registers, port, value, *_):
        if port in (hwaddr.PORT_AY_REG, hwaddr.PORT_AY_DATA) and not self.run.in_irq:
            self.writes.append((port, value))


class Picture(object):
    """One that came on show: when (T of 3.5 MHz), the game's own or one in between, the dots, how far on it was made for (256 the game's own)"""

    def __init__(self, t, own, view, far, early=False):
        self.t, self.own, self.view, self.far, self.early = t, own, view, far, early    # early: made before the step was done again with other keys


OVER = 9                                # ms: the build may look at the clock so long after the steering's moment and not see that it is over (measured: 6.4, by the interrupts' lengths)


class Pair(object):
    """The game and the build with the line on from the same state, update by update. keys: a function of the
    update and the time in it (T of 3.5 MHz) -> the keys that are down, (half row, bit)."""

    def __init__(self, tpl, memory, registers, line=0, keys=None, c=None, pad=False):
        self.c, self.tpl, self.y, self.keys = Counter() if c is None else c, tpl, tpl.patch.syms, keys or (lambda k, t: ())
        r = list(registers)
        r[26] = 1
        self.o = er.machine(memory, r)
        self.base, self.o0, self.waits, self.in_irq = line * 224, r[25], 0, False
        self.ear = Ear(self)
        self.o.set_tracer(self.ear)
        self.p, self.n = tpl.next(memory, r, line)
        self.p.registers[26] = 1
        self.second, self.seconds = [], []      # when the steering was read, in the build and in the original
        self.looks, self.waited, self.over, self.opened, self.start, self.lags = [], None, 0, None, 0, []
        self.hits, self.took, self.before = [], [], 0
        down = lambda t: self.keys(self.updates, t - self.base - self.began[1])
        if pad:                                 # the same on the pad, which only the build has
            self.n.pad = lambda t: sum(PAD[b] for b in PAD if KEYS[b] in down(t))
        else:
            self.n.keys = down
        self.follow = bool(keys)                # the original after the build, with the keys that one has read
        self.began = 0, 0                       # each one's time when this update began
        self.owned, self.shown, self.held, self.drawn, self.snap, self.redone, self.counted = 0, [], None, [0, 0], 0, 0, 0
        self.waits_early, self.redos = False, set()
        self.updates, self.behind, self.sprites, self.printed, self.home = 0, 0, None, False, r[12]
        self.shadow = []                        # the original's 5CEA and 7C34: when they changed
        self.at = {S('local.chance'): lambda: self.chance(self.p, 1), self.y['h_snap']: self.snapped, self.y['redo']: self.again}
        self.states, self.saw, self.reading, self.late, self.known, self.ways = [], {}, None, [], {}, {}
        for k, (at, d) in enumerate(READINGS):
            self.at[at + 3] = lambda k=k, p=self.p: self.saw.__setitem__(k, p.registers[4])
        self.at[self.y['copy']] = self.steered
        self.at[self.y['poll']] = self.looked
        self.at[self.y['polled']] = self.read
        self.at[self.y['opened']] = lambda: setattr(self, 'opened', self.t_p())
        self.left, self.legs, swap = False, False, self.o.opcodes[8]

        def swapped(r=self.o.registers):        # the original's EX AF,AF', whose it was last: behind the player's legs, and none were drawn
            self.left = r[24] == LEGS_END and not self.legs
            self.legs = False
            swap()
        self.o.opcodes[8] = swapped
        self.at[S('local.panel.clear')] = lambda: setattr(self, 'printed', True)
        self.printing = False                   # the game is at a digit or a letter of its own, at its own speed
        for k in ('h_glyph', 'h_big'):          # there its panel is printed as the game prints it
            self.at[self.y[k]] = self.prints
            self.at[self.y[k + '.out']] = lambda: setattr(self, 'printing', False)
        self.tail, self.busy = None, 0          # a picture came on show in the middle of a digit: the panel with its digits is still to come
        self.at[self.y['cell.made']] = self.made
        self.at[self.y['flip']] = lambda: setattr(self, 'busy', self.p.memory[self.y['v_cell']])
        self.steps_time, prep = 0, self.at.get(self.y['mv_prep'])           # the step's time as the build has worked it out, lines

        def worked(m=self.p.memory, at=self.y['v_tgt'], fast=self.y['v_fast']):
            if m[fast]:
                self.steps_time = (m[at] | m[at + 1] << 8) / 16.0
            if prep:
                prep()
        self.at[self.y['mv_prep']] = worked
        self.at.update(self.p.looks.at)

    def prints(self):
        if not self.p.memory[self.y['v_fast']]:
            self.printed = self.printing = True

    def made(self):
        """A digit of the panel has just been made, and no more are noted: every dot the sprites have is of the digits there"""
        m, y = self.p.memory, self.y
        if m[y['v_pn']]:
            return
        cells, now = m[y['cells']:y['cells'] + 128], self.n.panel()
        self.c['looks at the panel behind a digit'] += 1
        if (now != ck.panel(self.tpl.art, {(k & 31, 1 + (k >> 5)): g for k, g in enumerate(cells) if g != 0xFF})).any():
            self.c['the panel: dots that are of no digit!'] += 1
        if self.tail:
            self.tail[4] = None if self.printed else now
            self.sprites, self.tail = now, None

    def t_o(self):
        return self.o.registers[25] - self.o0 + self.waits

    def t_p(self):
        return self.n.now() - self.base

    # the keys. By the clock both read them at about the same time, not at the same; so the original gets at each of its readings what the build has read
    def looked(self):
        if self.p.memory[self.y['v_ev']] & 1:
            self.looks.append(self.t_p())

    def read(self):
        self.second.append(self.t_p())
        self.waited = self.looks[-2] if len(self.looks) > 1 else None       # the last look at the clock that said "not yet"

    def lines(self):
        """The build's own clock: the lines it has seen go by, with those of the interrupts"""
        m, at = self.p.memory, self.y['v_pace']
        return m[at + 2] + m[at + 14] + (m[at + 3] + m[at + 15] << 8)

    def steered(self):
        if self.p.memory[self.y['v_fast']]:
            real = (self.t_p() - self.began[1]) / 224.0
            lost = real - (self.lines() - self.clock & 0xFFFF)
            self.c['looks at the clock'] += 1
            if abs(lost) > 100:                 # (a change of the picture or an interrupt may be on its way: less than a third of a frame)
                self.c['the clock loses a frame!'] += 1
        if self.p.memory[self.y['v_rd2']]:
            self.saw[1] = self.p.memory[self.y['v_d2']]

    def down(self, t):
        if self.follow and self.reading is not None:
            return [KEYS[b] for b in KEYS if self.saw.get(self.reading, 0) & b]
        return self.keys(self.updates, t - self.began[0])

    # the random number: the game takes the processor's R; both get the same, by the how manieth it is in the update
    def chance(self, sim, who):
        sim.registers[15] = random.Random(self.updates * 64 + self.drawn[who]).randrange(128)
        self.drawn[who] += 1

    def snapped(self):
        self.snap = self.drawn[1]

    def again(self):
        self.drawn[1] = self.snap
        self.redone += 1
        self.redos.add(self.updates)
        for s in reversed(self.shown):
            if s.own:
                break
            s.early = True
        self.waits_early = bool(self.p.memory[self.y['v_due']])

    def run(self, sim, stop, at, now, before=None, after=None, limit=20000000):
        """To an address in `stop`, an interrupt where a frame has it (the beam's line IRQ_LINE). The game copies with the stack pointer in its pictures: an
        interrupt there leaves its way back in the picture, in the original as in the build, wherever each is just then. Both get those bytes put right, for
        the comparison; how often it was is counted."""
        home, lies = self.home, None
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
                if lies and r[12] >= hwaddr.SCREEN:            # (the hooks have a stack of their own)
                    m[r[12] - 4:r[12]] = lies
                    self.c['the way back in a picture, put right: %s' % ('the original' if sim is self.o else 'the build')] += 1
                inside = None
                if after:
                    after()
            if now() + shift >= due * FRAME:
                if r[26]:
                    back = pc, r[12]
                    lies = None if home - 512 < back[1] <= home + 512 else m[back[1] - 4:back[1]]
                    if sim.accept_interrupt(r, m, prev):
                        inside, pc, due = back, r[24], due + 1
                        if before:
                            before()
                elif now() + shift >= due * FRAME + 32:
                    due += 1
                    self.c['interrupts lost: %s' % ('the original' if sim is self.o else 'the build')] += 1
        return pc

    def original(self):
        """The original's next update: from where it is to behind the copy; None: the race is over instead"""
        o, m = self.o, self.o.memory
        plots = ck.Plots(o)
        plots.at[S('local.chance')] = lambda: self.chance(o, 0)
        plots.at[START] = lambda: setattr(plots, 'memory', bytes(m))
        legs = plots.at.get(LEGS)

        def drawn():
            self.legs = True
            if legs:
                legs()
        plots.at[LEGS] = drawn
        old = [None]

        def speed():
            v = m[WAY_ON], m[SPEED]
            if v != old[0]:
                old[0] = v
                self.shadow.append((self.t_o(), v))
        for a in SPEED_WRITERS:
            plots.at[a] = speed

        hits = []

        def irq(flag):
            self.in_irq = flag
            if flag:
                hits.append(self.t_o())
            else:
                self.took.append(self.t_o() - hits[-1])

        def reading(k):
            self.reading = k
            if k == 1:
                self.seconds.append(self.t_o() - self.began[0])
                self.before = len(hits)
        for k, (at, d) in enumerate(READINGS):
            plots.at[at], plots.at[at + 3] = lambda k=k: reading(k), lambda: reading(None)
        if self.run(o, ENDS, plots.at, self.t_o, lambda: irq(True), lambda: irq(False)) == OVER:
            return None
        self.waits += ck.WAITS
        speed()
        plots.after = bytes(m)
        plots.done = self.t_o()
        return plots

    def begin(self):
        self.began, self.second, self.seconds, self.clock = (self.t_o(), self.t_p()), [], [], self.lines()
        self.looks, self.waited, self.over = [], None, 0

    def alone(self):
        """One update of the build with nothing beside it: how often it looks at its clock. -> False: the race is over"""
        self.begin()
        irq = lambda on: setattr(self.n, 'in_irq', on)
        self.updates += 1
        self.c['updates by themselves'] += 1
        return self.run(self.p, ENDS, self.at, self.t_p, lambda: irq(True), lambda: irq(False)) != OVER

    def step(self):
        """One update of both, compared. -> False: the race is over, in both"""
        c, n, p, o, y = self.c, self.n, self.p, self.o, self.y
        self.begin()
        self.start = self.t_p() if self.opened is None else self.opened         # the end of the copy before, which is the build's wait's end
        self.lag = self.start - self.began[0]
        self.lags.append(self.lag)
        self.ear.reads.clear()
        self.saw.clear()
        if not self.follow:
            self.states.append(self.original())

        def before():
            n.in_irq = True
            self.hits.append(self.t_p())
            self.busy = 0
            if self.tail:                       # its digits are behind it by less than a frame
                c['the panel later than its picture!'] += 1
                self.tail = None
            if self.sprites is not None and (n.panel() != self.sprites).any() and not self.printed:
                c['the panel changed without its picture!'] += 1
            self.was = n.nr.get(0x12), p.memory[y['v_new']], p.memory[y['v_due']]
            if self.held is not None:
                v = n.view()
                if v is None or (v != self.held).any():
                    c['a picture on show was changed!'] += 1

        def after():
            n.in_irq = False
            if n.l2 and (n.nr.get(0x12) != self.was[0] or self.held is None):
                first, self.held = self.held is None, n.view()
                own = bool(self.was[1])
                if first and not own:                       # what was on show before
                    return
                if not own and not self.was[2]:
                    c['a picture that is nobody\'s!'] += 1
                    return
                self.shown.append(Picture(self.t_p(), own, self.held, 256 if own else p.memory[y['frac_']] + 1, not own and self.waits_early))
                self.waits_early = False
                if not own:
                    self.late.append((self.shown[-1],))
                else:
                    self.late.append([self.held, ck.pairs(n.colours()), ck.pairs(n.pal[2]), n.clip == [0, 255, 0, 191] and n.nr.get(0x15, 0) & 1, None if self.printed else n.panel(), self.t_p()])
                    self.sprites, self.printed = n.panel(), self.printing      # (the game goes on with the digit it was at)
                    if self.busy and p.memory[y['v_pn']]:
                        c[MIDDLE] += 1
                        self.sprites, self.tail = None, self.late[-1]
        over = self.run(p, ENDS, self.at, self.t_p, before, after) == OVER
        if self.follow:
            self.states.append(self.original())
        plots = self.states[-1]
        if over or plots is None:
            c['races over'] += 1
            if not (over and plots is None):
                c['the race is over in %s alone!' % ('the build' if over else 'the original')] += 1
                return False
            for sim, now in (o, self.t_o), (p, self.t_p):          # the hook there puts the game's own speed back
                self.run(sim, (S('local.over.go'),), sim is p and self.at, now)
            if n.nr[7] & 3 or p.memory[y['v_fast']] or self.astray():
                c['the race is over, and speed or memory unlike the original\'s!'] += 1
            return False
        while self.late:
            one = self.late.pop(0)
            if len(one) == 1:
                self.between(*one)
                continue
            self.game(self.states[self.owned], *one)
            self.owned += 1
            self.evenly()
        if self.follow and len(self.second) == len(self.seconds) == 1 and not o.memory[S('local.var.countdown')]:       # (before GO there is nothing to steer)
            by = (self.second[0] - self.start - self.seconds[0]) / 3500.0
            c['the steering read, ms beside the original: %d to %d' % (by // 5 * 5, by // 5 * 5 + 5)] += 1
            # the clock is looked at between the parts of the drawing, a part takes up to 12 ms. Where the picture before came late the build catches up
            # An interrupt more or less before it, in one of the two, is 3 to 5 ms
            if not -10 - (self.lag - min(self.lags)) / 3500.0 < by < 15:
                c['the steering read at the wrong moment!'] += 1
            if self.waited is not None:         # it can pass between two looks at the clock; a look behind it has to see it
                more = sum(self.start < t < self.waited for t in self.hits) - self.before       # interrupts more than the original's until there
                self.over = (self.waited - self.start - self.seconds[0] - more * sum(self.took[-16:]) / len(self.took[-16:])) / 3500.0
                if self.over > OVER:
                    c['the steering\'s moment is over and the build waits on!'] += 1
        # the original draws in that time too: 180 lines and more; in a fall there is hardly anything to draw, and an interrupt or two more in one of them are 20 each
        if self.steps_time > (self.t_o() - self.began[0]) / 224.0 + 60:
            c['the step\'s time longer than the original\'s whole update!'] += 1
        self.steps_time = 0
        self.updates += 1
        c['updates'] += 1
        self.same(plots)
        return True

    def game(self, plots, held, colours, sprites, display, panel, t):
        """The game's own picture as it came on show: every dot of it, its colours and the panel"""
        c, art, m, tag = self.c, self.tpl.art, plots.memory, 'the game\'s picture'
        stage = min(m[S('local.var.stage')], 4)
        want = pp.scene(art, stage, m[S('local.var.turn')], plots.rows, plots.marks, plots.objects, plots.texts, m[S('local.var.countdown')],
                        art.sizes if self.p.memory[self.y['v_big']] else None)
        c['pictures of the game'] += 1
        late, again = int((t - plots.done) // FRAME), ' after a step done again' if self.owned in self.redos else ''
        c["the game's picture%s, frames behind the original's copy: %d" % (again, late)] += 1
        if panel is None:                       # (G or H, a crash: the game prints at its own speed again, and may be on at the next update's digits)
            c['pictures while the game prints the panel itself'] += 1
            panel = ck.panel(art, ck.game_panel(plots.after))
        digits = ck.game_panel(plots.after)
        c['digits in the panel'] += len(digits)
        if (panel != ck.panel(art, digits)).any():
            c['%s: the panel!' % tag] += 1
        off = held != want
        if off.any():
            c['%s: dots!' % tag] += 1
            c['dots off'] += int(off.sum())
            self.wrong = want, held
        if colours != art.palettes[stage]:
            c['%s: colours!' % tag] += 1
        if sprites != art.sprites:
            c["%s: the panel's colours!" % tag] += 1
        if not display:
            c["%s: the display's registers!" % tag] += 1

    def evenly(self):
        """The game's own picture has come: were those before it on their way as far as the time was? In frames, by when each came on show"""
        c, L = self.c, [i for i, s in enumerate(self.shown) if s.own][-2:]
        if len(L) < 2:
            return
        first, *mid, last = self.shown[L[0]:L[1] + 1]
        t = [round((s.t - first.t) / float(FRAME)) for s in mid + [last]]
        if any(b - a < 1 for a, b in zip([0] + t, t)):
            c['two pictures in a frame!'] += 1
        if any(b.far <= a.far for a, b in zip(mid, mid[1:])):
            c['the pictures in between: not in their order!'] += 1
        for s, at in zip(mid, t):
            by = s.far / 256.0 * t[-1] - at
            c['in between, frames beside its time: %+d' % round(by)] += 1
        c.update('a gap of %d frames' % (b - a) for a, b in zip([0] + t, t))

    def between(self, seen):
        """A picture in between: every dot of it, by the two updates of the original it stands between"""
        c, k = self.c, self.owned
        c['pictures in between'] += 1
        if not 0 < k < len(self.states):
            c['a picture in between: of what?!'] += 1
            return
        sizes = self.tpl.art.sizes if self.p.memory[self.y['v_big']] else None
        for i in (k - 1, k):
            if i not in self.known:
                self.known[i] = Update(self.tpl.art, self.states[i], sizes)
        if k not in self.ways:
            self.ways[k] = Between(self.known[k - 1], self.known[k])
        both = self.ways[k]
        if both.jump:
            c['a picture in between where something jumps!'] += 1
            return
        off = seen.view != both.view(seen.far)
        if off.any() and seen.early:            # the bike with the keys of before, and what flies up behind it
            c['pictures in between with the keys of before'] += 1
            for one in (both.a, both.b):
                for (kind, _), n in one.things.items():
                    if kind in (0, 'dust'):
                        for p in filter(None, map(one.stands, n)):
                            off[max(0, p[3] - 72):p[3] + 8, max(0, p[2] // 2 - 48):p[2] // 2 + 48] = False
        if off.any():
            c['in between: dots!'] += 1
            self.wrong_between = both, seen

    def astray(self):
        """Where the game's memory is not the original's"""
        a, b, sp = self.o.memory, self.p.memory, self.o.registers[12]
        skip = set(er.SCRATCH) | set(er.IRQ_VARS) | {at + i for at, _, new in self.tpl.patch.sites for i in range(len(new))}
        return [i for i in range(hwaddr.SCREEN, 0x10000) if a[i] != b[i] and i not in skip and not sp - 120 <= i < sp] if a[hwaddr.SCREEN:] != b[hwaddr.SCREEN:] else []

    def same(self, plots):
        c, o, p, n, y = self.c, self.o, self.p, self.n, self.y
        a, b, ahead = o.memory, p.memory, p.memory[y['v_fast']]
        mine = list(p.registers[:29])
        if ahead:                               # what the original has in its second registers by now
            alt = b[y['pl_alt']:y['pl_alt'] + 8]
            mine[16:24] = [alt[1], alt[0], alt[3], alt[2], alt[5], alt[4], alt[7], alt[6]]
        for i in er.CMP:
            if o.registers[i] != mine[i]:
                # A' and F' after a rider without legs (a jump): what the marks' routine had in A and F at its end, by its random numbers. Nothing reads
                # them: the original goes on the same with any other value there
                if i in (16, 17) and self.left and a[S('local.var.stage')] in (2, 4, 5):
                    c["A'F' left by the marks, never read"] += 1
                else:
                    c['register %d!' % i] += 1
        if n.slots != {1: pp.HOOK, 4: 4, 6: 0, 7: 1}:
            raise ValueError('pages left %s' % n.slots)
        if n.nr[7] & 3 != (3 if ahead else 0):
            c['speed left!'] += 1
        bad = self.astray()
        if bad:
            c['memory %04X!' % bad[0]] += 1
            self.bad = bad
        if self.drawn[0] != self.drawn[1]:
            c['random numbers!'] += 1
        self.drawn = [0, 0]
        if heard(self.ear.writes) != heard(n.writes):
            c['the sound chip!'] += 1
        late = self.t_p() - self.t_o()
        self.behind = late
        c['updates ahead'] += bool(ahead)
        was = plots.memory
        for name, so in (('with a crash', a[S('local.var.crash')]), ('with a noise', a[S('local.var.noise')] == 2), ('that change the stage', a[STAGE] != was[STAGE]),
                         ('of the count to the start', a[S('local.var.countdown')]), ('with letters over the view', any(x[2] is not None for x in plots.texts)),
                         ('with the player in the air', any(o[1] == 0 and o[6] + o[7] < 150 for o in plots.objects)), ('done again', self.redone > self.counted)):
            c['updates ' + name] += bool(so)
        self.counted = self.redone


def heard(writes):
    """The writes to the sound chip, the volumes as the build without "AY sound" has them: silent"""
    out, at = [], None
    for port, v in writes:
        at = v if port == hwaddr.PORT_AY_REG else at
        out.append((port, 0 if port == hwaddr.PORT_AY_DATA and at in (8, 9, 10) else v))
    return out


START = ck.START
OVER = S('local.over.entry')            # the last update of a race is followed by this, not by a picture
ENDS = er.SHOWN, OVER
LEGS, LEGS_END = S('local.legs.entry'), S('local.legs.end')
READINGS = tuple((S(k), None) for k in ('local.keys.play', 'local.keys.steer', 'local.keys.wheel'))
KEYS = {1: (2, 0), 2: (1, 0), 4: (5, 1), 8: (5, 0), 16: (7, 0), 32: (6, 4), 64: (2, 3)}        # the bits of the game's reading: half row and key
PAD = {1: 8, 2: 4, 4: 2, 8: 1, 16: 16}          # the same on the pad
STAGE = S('local.var.stage')
WAY_ON, SPEED = S('local.var.way.on'), S('local.var.speed')
SPEED_WRITERS = ()


# ---- what is looked at ---------------------------------------------------------------------------------------------------------
HELD = (0, 1, 2, 4, 8, 16, 5, 9, 17)    # nothing, throttle, brake, left, right, wheelie, and two at once
WHEN = ('before the first reading', 'between the two', 'at the second', 'behind the second')


def down(bits):
    return [KEYS[b] for b in KEYS if bits & b]


def reads(tpl, memory, registers, held):
    """When the original reads its keys in the second update from there, ms"""
    q = Pair(tpl, memory, registers, line=100, keys=lambda k, t: down(held))
    q.follow = False
    q.original()
    q.updates, q.began = 1, (q.t_o(), 0)
    q.ear.reads.clear()
    q.original()
    out, last = [], None
    for t in q.ear.reads:
        t = (t - q.began[0]) / 3500.0
        if not out or t - last > 3:
            out.append(t)
        last = t
    return out


def go_on(q, updates):
    """So many updates; what the machine itself has to say goes with the rest"""
    try:
        for _ in range(updates):
            if not q.step():
                break
    except Exception as e:
        q.c['%s!' % er.machine_error(e)] += 1
    q.c.update({k: v for k, v in q.n.taken.items() if k.endswith('!')})
    return q.c


def keyed(tpl, memory, registers, seed):
    """The keys change in the second update, at every kind of moment -> Counter. Every third state on the pad"""
    rng, c = random.Random(seed), Counter()
    was = rng.choice(HELD)
    at = reads(tpl, memory, registers, was)
    for n, name in enumerate(WHEN):
        now = rng.choice([k for k in HELD if k != was])
        if n and len(at) < 2 or n == 1 and at[1] - at[0] < 6:
            continue
        t = (at[0] * 0.6, sum(at[:2]) / 2, at[1:] and at[1] + rng.choice((-2.5, 0, 2.5)), at[1:] and at[1] + 8)[n]
        q = Pair(tpl, memory, registers, line=rng.randrange(312), keys=lambda k, x: down(now if k > 1 or k == 1 and x / 3500.0 >= t else was), pad=seed % 3 == 0)
        x = go_on(q, 4)
        x['keys that change ' + name] += 1
        c.update(x)
    if seed % 4 < 2:                            # H, and a key for going on; G and H together, which are the menu's: nothing of it for the game
        t, both = at[0] * rng.random() * 1.2, seed % 4

        def keys(k, x):
            x = x / 3500.0 - t
            return ([(1, 4), KEYS[32]] if k == 1 and x > 0 or k == 2 else []) if both else down(32 if 0 <= x < 60 else 16 if 300 <= x < 360 else 0) if k == 1 else []
        q = Pair(tpl, memory, registers, line=rng.randrange(312), keys=keys)
        x = go_on(q, 4)
        x['G and H down' if both else 'pauses'] += 1
        c.update(x)
    return c


def ticks(states):
    """Places where the panel's clock changes in the third update, the ones with something besides first -> [(memory, registers, updates to do, what is there)]"""
    crash, noise, count, m, out = S('local.var.crash'), S('local.var.noise'), S('local.var.clock.count'), [x[1] for x in states], []
    big = [tuple(ck.game_panel(a).get((c, 3)) for c in ck.LARGE) for a in m]
    for f in (k for k in range(5, len(m)) if m[k][crash] and not m[k - 1][crash]):
        for d in (2, 3, 4):                     # a fall in that update or one or two behind it: the recording has none, so the clock is put on for it
            out.append((m[f - d][:count] + type(m[f])((1,)) + m[f - d][count + 1:], states[f - d][2], d + 3, 'a fall %d behind it' % (d - 2)))
    for k in range(3, len(m) - 4):
        if big[k] != big[k - 1]:
            what = ('in a fall' if m[k][crash] else 'a noise' if 2 in (m[k][noise], m[k + 1][noise]) else 'a new stage' if m[k - 1][STAGE] != m[k + 1][STAGE] else
                    'both digits' if sum(a != b for a, b in zip(big[k - 1], big[k])) > 1 else 'one digit')
            out.append((m[k - 2], states[k - 2][2], 4, what))
    return sorted(out, key=lambda a: a[3] == 'one digit')


MENU, PAUSE = 'G and H', 'H'


def crossed(tpl, memory, registers, seed, updates=4, how=MENU):
    """G and H go down just before the clock changes: the game goes over to its own speed and prints that digit at once, while the smooth picture before still
    waits. An interrupt in the middle of a digit's making then shows it. That is a matter of a millisecond, and the build's own waits move with the beam: so
    the update is done with the beam at one line after the other until it falls there. -> Counter"""
    c, there = Counter(), False
    keys = {MENU: lambda k, x: ((1, 4), KEYS[32]) if k == 2 else (), PAUSE: lambda k, x: down(32 if x < 60 * 3500 else 16 if 300 * 3500 <= x < 360 * 3500 else 0) if k == 2 else ()}[how]
    for n in range(19):
        q = Pair(tpl, memory, registers, line=(seed * 37 + n * 17) % 312, keys=keys)

        def making(m=q.p.memory, y=q.y, q=q):
            nonlocal there
            there |= bool(q.updates == 2 and not (m[y['v_fast']] or q.in_irq) and m[y['v_new']] and m[y['v_pn']])
        q.at[q.y['cell.now']] = making
        c.update(go_on(q, updates))
        if q.c[MIDDLE] or n == 5 and not there:
            break
    c['%s as the clock changes: %s' % (how, 'a picture in the middle of a digit' if q.c[MIDDLE] else 'a picture waits' if there else 'no picture waits')] += 1
    return c


MIDDLE = 'a picture on show in the middle of a digit'


def properties(tpl, c, q):
    """What holds of any picture in between, of all the pairs of updates in a run"""
    c.off = []
    for both in q.ways.values():
        if not both.jump:
            both.measured(c, (43, 85, 128, 171, 213))
    c['things on the ground'] += len(c.off)
    c['things on the ground more than 8 dots beside their way'] += sum(o[0] > 8 for o in c.off)
    del c.off


def cases(states):
    """Places that have to be among those the planted faults are tried at: (state, keys before, after, and the beam's line at the start)"""
    def first(so, back=2):
        k = next(i for i in range(back + 1, len(states)) if so(states[i][1], states[i - 1][1]))
        return max(0, k - back)
    crash, noise, count = S('local.var.crash'), S('local.var.noise'), S('local.var.countdown')
    rider = [S('local.riders.records') + 15 * k + 4 for k in range(6)]              # their distances
    out = [(first(lambda m, w: w[crash] and not m[crash], 3), 0, 0), (first(lambda m, w: any(9 <= w[r] - m[r] <= 16 and w[r] < 80 for r in rider)), 0, 0),
           (first(lambda m, w: m[S('local.var.lap.text')] > 1, 0), 0, 0), (min(1004, len(states) - 5), 0, 0),      # (that one: things of one place in the stage's list, ten apart)
           # the panel changes in the middle of the step: where that is moves with the build, so a few of them
           (min(1227, len(states) - 5), 1, 1, 220), *((min(k, len(states) - 5), 0, 0, line) for k, line in ((307, 23), (907, 123), (1407, 163), (1506, 134), (1507, 240), (1007, 235))),
           (first(lambda m, w: m[crash] and not w[crash]), 0, 0), (first(lambda m, w: m[noise] == 2 and w[noise] != 2), 0, 4), (first(lambda m, w: m[STAGE] != w[STAGE]), 0, 0),
           (first(lambda m, w: 4 < m[count] < 12), 0, 0), (len(states) - 4, 0, 0)]
    n = len(states)
    return out + [(n * k // 9, a, b) for k, (a, b) in enumerate(((0, 4), (4, 8), (1, 9), (0, 16), (8, 0), (0, 5), (9, 1), (16, 0)), 1)]


UNLOOKED = 'no look at the clock while a picture is made'
# (the fault, the page it is planted in, behind which label, the bytes there, in their place). A label in the bytes: its address
FAULTS = (('a byte missing from the copy', 'hooks', 'ranges', (4, 0x31, 0x7C), (3, 0x31, 0x7C)),
          ('the step not done again', 'hooks', 'decide', (0xA2, 0xC2, 'redo'), (0xAF, 0xC2, 'redo')),
          ('the step done again on top of itself', 'hooks', 'redo', (0xEB, 0xED, 0xB0, 0xEB), (0, 0xED, 0xB0, 0)),
          ('the steering read at once', 'hooks', 'poll', (0xB7, 0xED, 0x52, 0xD8), (0xB7, 0xED, 0x52, 0)),
          ("the change of a picture counted as the step's", 'hooks', 'h_irq', (0xCD, 'timed'), (0xCD, 'flip')),
          ("a step of a crash's sound at the wrong time", 'hooks', 'poll', (0xCB, 0x4F, 0xC4), (0xCB, 0x4F, 0xCC)),
          ("a picture's digits in the middle of the game's", 'hooks', 'flip', (0x7E, 0xB7, 0xCA, 'digits'), (0x7E, 0xAF, 0xCA, 'digits')),
          ("a picture's digits left out behind the game's", 'hooks', 'cell.made', (0x36, 0, 0xC2, 'digits'), (0x36, 0, 0xC9, 0, 0)),
          ('the panel ahead of its picture', 'hooks', 'h_show', (0xC4, 'later'), (0xC4, 'refresh')),
          # two rules cover these, each alone enough where the recording has them: the fault is that neither is there
          ('a fall glides', 'hooks', 'h_show', (0x3A, 'local.var.crash', 0x32, 'v_jump'), (0xAF, 0, 0, 0x32, 'v_jump')),
          ('a fall glides', 'hooks', 'mv_run', (0xB6, 0x28, 5), (0xB7, 0x28, 5)),
          ('a new stage glides', 'hooks', 'h_stage', (0xCD, 'settle'), (0, 0, 0)),
          ('a new stage glides', 'way', 'mv_prep', (0x3E, 1, 0x32, 'v_jump'), (0x3E, 0, 0x32, 'v_jump')),
          ('an empty view after a fall', 'reader', 'p_panel', (0xB7, 0x20), (0xB7, 0x28)),
          ('another thing of the same place in the list', 'way', 'matches', (0xFE, 3, 0x30), (0xFE, 0xFF, 0x30)),
          ('a rider passed at full speed does not glide', 'way', 'matches', (0xFE, 25, 0x30), (0xFE, 17, 0x30)),
          ('what goes back goes on', 'way', 'between', (0x79, 0x95, 0x6F, 0x78, 0x9C), (0x79, 0x85, 0x6F, 0x78, 0x8C)),
          ('the sky stands still in between', 'way', 'mv_mid', (0x7D, 0xDD, 0x86, 3), (0xAF, 0xDD, 0x86, 3)),
          ('the road always half way', 'way', 'ground', (0x3A, 'frac', 0xDD, 0x6F), (0x3E, 0x80, 0, 0xDD, 0x6F)),
          ('the marks stand still in between', 'way', 'marks_', (0xBB, 0xC4), (0xBB, 0xCC)),
          ('the nearest first in between', 'way', 'sort', (0xB8, 0x30, 6), (0xB8, 0x38, 6)),
          ("the farther update's picture", 'way', 'way', (0x87, 0x30, 3), (0x87, 0x38, 3)),
          ('the letters left out in between', 'way', 'mv_mid', (0xC3, 'texts_'), (0xC9, 'texts_')),
          ('a size by something else', 'way', 'sized', (0xFD, 0x5E, 6), (0xFD, 0x5E, 4)),
          ("a turned thing's middle not turned", 'way', 'sized', (0x20, 2, 0xED, 0x44), (0x28, 2, 0xED, 0x44)),
          ('every picture in between a frame late', 'hooks', 'mv_run', (0xC6, 0xFF, 0x47, 0xF3), (0xC6, 0, 0x47, 0xF3)),
          (UNLOOKED, 'way', 'between_parts', (0xCD, 'hlib_pace_tick', 0xCD, 'poll'), bytes(6)),
          (UNLOOKED, 'way', 'mv_last', (0xCD, 'texts_', 0xC3, 'hlib_pace_tick'), (0xCD, 'texts_', 0xC9, 0, 0)),
          (UNLOOKED, 'way', 'things', (0xE5, 0xC5, 0xCD, 'hlib_pace_tick'), (0xE5, 0xC5, 0, 0, 0)))


UNSEEN = 'an older core not seen'
BY_ITSELF = 8                           # updates in a row of the build with nothing beside it
LOOK = bytes((0x3E, 1, 0xED, 0x79, 4, 0xED, 0x78, 0xFE, CORE, 0xDA))                       # LD A,1 / ... / IN A,(C) / CP the core / JP C


def planted(profile):
    """-> {fault: the build with it}"""
    hooks, out = profile['moved_hooks'], {}
    y = {k: int(v, 16) for k, v in hooks['syms'].items()}
    pages = {'hooks': (pp.MHOOK, 0x2000, bytes.fromhex(hooks['ahead'])), 'way': (pp.MCODE, 0xE000, bytes.fromhex(hooks['move'])),  # not-address: the page in slot 7
             'reader': (pp.MREAD, 0xE000, bytes.fromhex(hooks['reader']))}       # not-address: slots 1 and 7

    def data(what):
        return b''.join((y[w] if w in y else S(w)).to_bytes(2, 'little') if isinstance(w, str) else bytes((w,)) for w in what)
    for name, page, label, was, now in FAULTS:
        number, base, code = pages[page]
        at = code.index(data(was), y[label] - base)
        if at - (y[label] - base) > 400:
            raise ValueError('planted fault "%s": its place is not there' % name)
        out.setdefault(name, {})[number, at] = data(now)
    at = Moved(profile).base.extra_banks[pp.HOOK // 2].index(LOOK)                          # (the page in front of the hooks: the pack's reader)
    out[UNSEEN] = {(pp.HOOK // 2 * 2, at + len(LOOK) - 2): b'\0'}
    return out


def beside(c):
    """The pictures in between are in the frame their place is for, but for a few that are one beside it"""
    n = {k: v for k, v in c.items() if k.startswith('in between, frames beside')}
    if sum(v for k, v in n.items() if k[-2:] != '+0') * 6 > sum(n.values()) > 40 or any(abs(int(k.split()[-1])) > 1 for k in n):
        c['the pictures in between: beside their time!'] += 1


def _slice(work):
    """States of the recording through one of the tests -> its name, Counter, where something was wrong"""
    what, patch, first, states = work
    c, where = Counter(), {}
    card = None
    if what == 'its sizes damaged':
        from . import nxb
        b = bytearray(ck.paintings()[0])
        b[next(off for k, off, _, _ in nxb.table(bytes(b)) if k >> 16 == 3) + 60] ^= 1
        card = {ck.NXB: bytes(b)}
    try:
        tpl = Template(patch, first, {'1 MB': Small, 'an older core': OldCore}.get(what, Card), card)
    except Exception as e:
        return what, Counter({'%s: %s!' % (what, er.machine_error(e)): 1}), {}
    if (tpl.on, tpl.moves, bool(tpl.big)) != (1, what != 'an older core', what not in ('an older core', '1 MB', 'its sizes damaged')):
        c['%s: the wrong lines on!' % what] += 1
    if what == 'an older core':
        return what, c, {}                      # the painted build as it is without the line: painted_check's
    for k, memory, registers, *more in states:
        if what == 'a digit':
            x = crossed(tpl, memory, registers, *more)
            x = Counter({a: b for a, b in x.items()}) + Counter({'%s, %s' % (more[2], k): x[MIDDLE]})
        elif what == 'keys':
            x = keyed(tpl, memory, registers, k)
        elif what.startswith('by itself'):
            q = Pair(tpl, memory, registers, line=k * 37 % 312)
            x = q.c
            for _ in range(BY_ITSELF):
                if not q.alone():
                    break
        else:
            q = Pair(tpl, memory, registers, line=k * 37 % 312)
            x = go_on(q, 5)
            properties(tpl, x, q)
        c.update(x)
        for name in x:
            if name.endswith('!') and x[name]:
                where.setdefault(name, []).append(k)
    return what, c, where


def _fault(work):
    """One planted fault -> what caught it, or None"""
    name, patch, first, places = work
    total = Counter()
    try:
        tpl = Template(patch, first, OldCore if name == UNSEEN else Card)
        if name == UNSEEN:
            return 'the line on with an older core!' if tpl.moves else None
        for i, memory, registers, was, now, *line in places:
            if name.startswith("a picture's digits"):                       # the moment the menu's keys and the clock make (`crossed`)
                total.update(crossed(tpl, memory, registers, was, now))
                hit = next((k for k in total if k.endswith('!') and total[k]), None)
                if hit:
                    return hit
                continue
            at = reads(tpl, memory, registers, was) if was != now else [0]
            t = sum(at[:2]) / 2 if len(at) > 1 else 0
            q = Pair(tpl, memory, registers, line=line[0] if line else i % 312, keys=lambda k, x: down(now if k > 1 or k == 1 and x / 3500.0 >= t else was))
            x = go_on(q, 4)
            if name == UNLOOKED:                # by the rule for the clock (er.Looks), and by that alone
                lost = [k for seen in er.LOOKED.values() for k in seen['lost']]
                if lost:
                    return 'the clock is not looked at for more than a frame: ' + lost[0]
                continue
            total.update(x)
            hit = next((k for k in x if k.endswith('!') and x[k]), None)
            if hit:
                return hit
    except Exception as e:
        return er.machine_error(e)
    if name == UNLOOKED:
        return None
    beside(total)
    return next((k for k in total if k.endswith('!') and total[k]), None)


def prove(rzx_path, say, each=1):
    """"Enhanced movement": the step worked out ahead against the original, with keys that change at every kind of moment; every picture in between against
    the two updates it stands between; a Next with 1 MB, damaged sizes, an older core; the music with it; the planted faults. -> True: all as they have to be"""
    from . import enduro_racer_music as em, runchecks
    profile = er.load_profile()
    first, found = er.recorded(rzx_path, None, 1, (0, 1), where=START)[:2]
    states = [(k, m, r) for k, (_, m, r) in enumerate(found)]
    build, few = Moved(profile), states[7::211]
    works = [('keys', build, first, states[k::13 * each][i:i + 8]) for k in (5,) for i in range(0, len(states) // (13 * each), 8)]
    works += [('runs', build, first, states[k::13 * each][i:i + 12]) for k in (11,) for i in range(0, len(states) // (13 * each), 12)]
    works += [(k, build, first, few) for k in ('1 MB', 'its sizes damaged', 'an older core')]
    clocks = ticks(states)
    menu = [x for x in clocks if x[3] != 'one digit'] + [x for x in clocks if x[3] == 'one digit'][::8]
    menu = [(what, m, r, n, u, MENU) for n, (m, r, u, what) in enumerate(menu)][::each] + [(what, m, r, n, u, PAUSE) for n, (m, r, u, what) in enumerate(clocks[::26 * each])]
    works += [('a digit', build, first, menu[i:i + 3]) for i in range(0, len(menu), 3)]
    if em.folder():
        tunes = Moved(profile, em.Music(profile))
        works.append(('music', tunes, first, few))
        every = states[::BY_ITSELF * each]      # each update of the recording once
        works += [('by itself, tunes', tunes, first, every[i:i + 8]) for i in range(0, len(every), 8)]
    c, where, parts = Counter(), {}, {}
    for what, x, at in er.each_of(_slice, works):
        c.update(x)
        parts.setdefault(what, Counter()).update(x)
        for k, v in at.items():
            where.setdefault(k, []).extend(v)
    beside(c)
    if c['things on the ground more than 8 dots beside their way'] * 100 > c['things on the ground']:
        c['things leave the road in between!'] += 1
    if each == 1 and sum(v for k, v in c.items() if k == '%s as the clock changes: a picture in the middle of a digit' % MENU) < 10:
        c['too few pictures in the middle of a digit!'] += 1
    bad = [k for k in c if k.endswith('!') and c[k]]
    say('Movement  : %s (%d updates, %d of them done again for other keys; %d of the game\'s pictures, %d in between: every dot, the game\'s memory, registers, sound chip)' % (
        'FAILED' if bad else 'OK', c['updates'], c['updates done again'], c['pictures of the game'], c['pictures in between']))
    for k in bad[:12]:
        say('  %s %d: states %s' % (k, c[k], where.get(k, [])[:8]))
    say('  keys    : %s' % ', '.join('%d %s' % (c['keys that change ' + k], k) for k in WHEN) + ', %d pauses, %d times G and H' % (c['pauses'], c['G and H down']))
    say('  updates : %s' % ', '.join('%d %s' % (v, k[8:]) for k, v in sorted(c.items()) if k.startswith('updates ') and k not in ('updates ahead',)))
    say('  digits  : %s; %d looks at the panel behind one' % (', '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if 'as the clock changes' in k), c['looks at the panel behind a digit']))
    say('  steering: read beside the original\'s moment by ms: %s' % ', '.join('%s: %d' % (k.split(': ')[1], v) for k, v in sorted(c.items(), key=lambda a: int(a[0].split(': ')[1].split()[0])
                                                                                                                       if a[0].startswith('the steering read, ms') else 0) if k.startswith('the steering read, ms')))
    say("  picture : the game's own, frames behind the original's copy: %s" % ', '.join('%s: %d' % (k[18:].replace(", frames behind the original's copy", ''), v) for k, v in sorted(
        c.items(), key=lambda a: str(a[0])) if k.startswith("the game's picture") and "original's copy" in k))
    say('  time    : %s' % ', '.join('%s: %d' % (k.split(': ')[1], v) for k, v in sorted(c.items()) if k.startswith('in between, frames')))
    say('  gaps    : %s' % ', '.join('%d of %d' % (v, n) for n, v in sorted((int(k.split()[3]), v) for k, v in c.items() if k.startswith('a gap of'))))
    say('  things  : %d ways between two pictures, none goes back and forth; %d of %d looks at one on the ground more than 8 dots beside its way over the road' % (
        c['ways'], c['things on the ground more than 8 dots beside their way'], c['things on the ground']))
    say('  besides : %s' % ', '.join('%s %d updates' % (k, x['updates']) for k, x in parts.items() if k not in ('keys', 'runs', 'a digit')))
    places = [states[i] + tuple(rest) for i, *rest in cases(states)]
    faults = planted(profile)
    digits = [x[:5] for x in menu if x[5] == MENU][::5]
    caught = dict(zip(faults, er.each_of(_fault, [(k, Moved(profile, hurt=h), first, digits if k.startswith("a picture's digits") else places) for k, h in faults.items()], planted=True)))
    missed = [k for k, v in caught.items() if not v]
    runchecks.negatives(runchecks.RUN, {'movement: ' + k: 'caught' if v else 'missed' for k, v in caught.items()})
    say('Negatives : %s (%d of %d planted faults caught%s)' % ('OK' if not missed else 'FAILED', len(caught) - len(missed), len(caught), '; not: ' + ', '.join(missed) if missed else ''))
    return not bad and not missed
