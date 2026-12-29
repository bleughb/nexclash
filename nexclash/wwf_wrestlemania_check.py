"""WWF WrestleMania: the proof of the build. Original (the replay's machine) and build (a model of the Next) play a match side by side, each on
its own from the first frame to the last: the build gets nothing from the original but the recording's port readings and, at a HALT, R (it
counts the HALT's turns). Interrupts are on only at a HALT. Compared: every register at each patched place, the game's memory and every dot
and colour cell of the shown screen, the wrestlers' dots included, at every flip and at every step of the wipe."""
import collections

import numpy as np

from . import designsim as sim
from . import hooklib, hwaddr, lookcheck, spritecheck
from . import wwf_wrestlemania as w

PAGE, RAM = w.PAGE, w.RAM
S = w.S
FRAME, LINE = 70908, 228                        # not-address: the 128K's T a frame, a line
REGS = ('a', 'f', 'b', 'c', 'd', 'e', 'h', 'l', 'ixh', 'ixl', 'iyh', 'iyl', 'sp', None, 'i', 'r', '^a', '^f', '^b', '^c', '^d', '^e', '^h', '^l', 'pc')
ROWS = np.array([((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) for y in range(192)])          # not-address: the screen's lines
DEAD = {'part': ('^a', 'f', 'b', 'c', 'd', 'e', 'h', 'l', '^f'),          # registers a replaced routine leaves that nothing reads: games/wwf_wrestlemania.md
        'letter': ('f',), 'wipe': ('f',)}


class Next(hooklib.NextModel):
    """hooklib's Next with all eight slots, the 128K's paging and the recording's port readings"""
    keys = None                                 # or a function of the port, for a run without a recording

    def __init__(self, machine, pages, ports, out7ffd, **k):
        self.pages, self.ports, self.pos, self.out7ffd, self.turn = pages, ports, 0, out7ffd, None
        b = 2 * (out7ffd & 7)
        self.slots = [0xFF, 0xFF, 10, 11, 4, 5, b, b + 1]       # not-address: Next pages
        hooklib.NextModel.__init__(self, machine, **k)

    def line(self):
        """The interrupt comes at line 248 of the video counter (the model's frame begins with it)"""
        return self.frozen if self.frozen is not None else (int(self.now() // self.t_line) + 248) % self.lines           # not-address: a line

    def page(self, v, s):
        return self.pages['rom%d' % s] if v == 0xFF else self.pages.setdefault(v, bytearray(PAGE))

    def swap(self, s, v):
        mem, old, at = self.sim.memory, self.slots[s], s * PAGE
        if old != v:
            was = self.page(old, s)
            if old == 0xFF:
                if bytes(mem[at:at + PAGE]) != was:
                    self.c['the ROM was written'] += 1          # lost, as on the original
            else:
                was[:] = bytes(mem[at:at + PAGE])
            mem[at:at + PAGE] = self.page(v, s)
            self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if 0x50 <= reg <= 0x57:                 # not-address: NextReg numbers
            self.swap(reg - 0x50, v)            # not-address: NextReg number

    def write_port(self, regs, port, value, *x):
        if port & 0x8002 == 0 and port not in (0x243B, 0x253B, 0x303B) and port & 1:             # not-address: port numbers
            if self.slots[0] != 0xFF or self.slots[1] != 0xFF:
                self.c['paging while the hooks\' page is in!'] += 1
            self.out7ffd = value
            self.swap(6, 2 * (value & 7))
            self.swap(7, 2 * (value & 7) + 1)
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def read_port(self, regs, port):
        if port in (0x243B, 0x253B):            # not-address: the port numbers
            if port == 0x253B and self.sel in range(0x50, 0x58):           # not-address: port, NextReg numbers
                return self.slots[self.sel - 0x50]              # not-address: NextReg number
            return hooklib.NextModel.read_port(self, regs, port)
        if self.keys:
            return self.keys(port)
        v = self.ports[self.pos] if self.pos < len(self.ports) else 0xFF
        self.pos += 1
        return v

    def bank(self, b):
        """A bank of the game's memory as it is now"""
        for s, v in enumerate(self.slots):
            if v in (2 * b, 2 * b + 1):
                self.pages[v][:] = bytes(self.sim.memory[s * PAGE:s * PAGE + PAGE])
        return bytes(self.page(2 * b, 0)) + bytes(self.page(2 * b + 1, 0))

    def var(self, at, n=1):
        """Bytes of the hooks' page"""
        p = self.sim.memory if self.slots[0] == w.HOOK_PAGE else self.page(w.HOOK_PAGE, 0)
        return bytes(p[at:at + n])


class Build:
    """The build's machine, from the state a recording starts in"""

    def __init__(self, patch, m, ports=b'', fast=8.0, plain=False):
        from .sk import _rw_simulator
        self.patch, rom = patch, patch.altrom_low[1] + patch.page
        block = bytes(m.block)
        banks = [bytearray(block[b * RAM:(b + 1) * RAM]) for b in range(8)]
        n = m.out7ffd & 7
        ram = bytearray(banks[5] + banks[2] + banks[n])
        self.inside = False
        if not plain:
            self.inside = patch.patch_ram(ram)
        banks[5][:], banks[2][:] = ram[:RAM], ram[RAM:2 * RAM]
        self.machine = q = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        q.memory[0:0x10000] = bytes(rom) + bytes(banks[5] + banks[2] + banks[n])        # not-address: 64K
        pages = {'rom0': bytearray(rom[:PAGE]), 'rom1': bytearray(rom[PAGE:])}
        for b, data in list(enumerate(banks)) + list(patch.banks.items()):
            pages[2 * b], pages[2 * b + 1] = bytearray(data[:PAGE]), bytearray(data[PAGE:])
        self.nx = Next(q, pages, ports, m.out7ffd, t_line=LINE, lines=311, fast=fast)            # not-address: the 128K's lines
        r = q.registers
        for i, v in enumerate(registers(m)):
            if v is not None:
                r[i] = v
        r[26] = m.R[26]
        self.nx.nr[0x15], self.halts, self.r_next = 1, 0, None
        self.work, self.woke = [], self.nx.now()     # T from one interrupt to the next HALT

    def to(self, stops, limit=150000000):
        """Run to one of the addresses; the instruction there has not run"""
        q = self.machine
        r, mem, op = q.registers, q.memory, q.opcodes
        last, first = r[25] + limit, True
        while first or r[24] not in stops:
            first = False
            o = mem[r[24]]
            if o == 0x76:                       # not-address: HALT: the frame ends, the interrupt comes
                self.halt()
            else:
                op[o]()
            if r[25] > last:
                return None
        return r[24]

    def halt(self):
        q, nx = self.machine, self.nx
        r, mem = q.registers, q.memory
        self.halts += 1
        now = nx.now()
        self.work.append(now - self.woke)
        nx.real += (int(now // FRAME) + 1) * FRAME - now
        self.woke = nx.now()
        r[24] = r[24] + 1 & 0xFFFF
        if not r[26]:
            raise ValueError('HALT with interrupts off')
        sp = r[12] - 2 & 0xFFFF
        mem[sp], mem[sp + 1], r[12], r[26] = r[24] & 255, r[24] >> 8, sp, 0
        v = r[14] << 8 | 255
        r[24] = mem[v] | mem[v + 1] << 8

    def view(self):
        return np.frombuffer(bytes(self.machine.memory[0:0x10000]), np.uint8)             # not-address: 64K

    def layer(self):
        """The screen's sprite dots: (entry, colour block), 0 = none"""
        out, pal = np.zeros((256, 512 + 16), np.uint8), np.zeros((256, 512 + 16), np.uint8)            # not-address: a margin
        pat = np.frombuffer(bytes(self.nx.pattern), np.uint8)
        for a in self.nx.attrs:
            if a[3] & 0x80:
                n = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
                d = pat[128 * n:128 * n + 128].reshape(16, 8)
                d = np.stack([d >> 4, d & 15], 2).reshape(16, 16)
                x, y = a[0] + 256 * (a[2] & 1), a[1]
                q, p = out[y:y + 16, x:x + 16], pal[y:y + 16, x:x + 16]
                d = d[:q.shape[0], :q.shape[1]]
                q[d > 0], p[d > 0] = d[d > 0], a[2] >> 4
        return out[32:224, 32:288], pal[32:224, 32:288]

    def screen(self, b):
        """(dots, attributes) of bank b's screen"""
        return bits(self.nx.bank(b))


def bits(d):
    d = np.frombuffer(bytes(d[:6912]), np.uint8)
    return np.unpackbits(d[ROWS[:, None] + np.arange(32)], axis=1), d[hwaddr.SCREEN_SIZE:].reshape(24, 32)


def registers(m):
    return [None if k is None else m.reg(k) for k in REGS]


def seen(b, shown):
    """The build's screen as the player sees it, as dots: a wrestler's body is a lit dot, his inside and outline are dark ones"""
    ula, attr = b.screen(shown)
    e, k = b.layer()
    parts = np.array([b.patch.parts[n] for n in w.KINDS] + [(1, 2, 3)] * 8)
    body = parts[k, 0]
    return np.where(e == 0, ula, (e == body).astype(np.uint8)), attr, e, k


class Model:
    """What the sprites must show, read from the original alone: its parts in the order it draws them, and what it draws over them later"""

    def __init__(self, patch):
        self.patch, self.known = patch, {}
        self.begin()

    def begin(self):
        self.parts, self.over = [], []

    def part(self, m):
        ix = m.reg('ix')
        bank, n = m.reg('^h') & 7, m.peek(ix + 2)
        first = S('local.choice.opponent' if bank in (4, 6) else 'local.choice.player')
        name = w.KINDS[m.peek(first) >> 2]
        data = bytes(m.mem[bank * RAM + w.SIZE * n:bank * RAM + w.SIZE * n + w.SIZE])
        key = name, data, n, bank
        if key not in self.known:
            self.known[key] = expect(self.patch, data, n, name, bank in (1, 6))
        self.parts.append((4 * m.peek(ix + 1) - 128, m.peek(ix) - 61, self.known[key], name))        # not-address: the box's corner

    def covered(self, dots):
        """What the original has drawn now lies over every part so far"""
        if self.parts:
            self.over.append((len(self.parts), dots))

    def layer(self):
        """(entries, wrestlers) of the screen"""
        out, kind = np.zeros((192 + 128, 1100), np.uint8), np.zeros((192 + 128, 1100), np.uint8)             # not-address: a margin
        over = self.over + [(len(self.parts), None)]
        i = 0
        for n, dots in over:
            for x, y, box, name in self.parts[i:n]:
                q, k = out[y + 64:y + 96, x + 128:x + 160], kind[y + 64:y + 96, x + 128:x + 160]            # not-address: the margin
                d = box[:q.shape[0], :q.shape[1]]
                q[d > 0], k[d > 0] = d[d > 0], w.KINDS.index(name)
            i = n
            if dots is not None:
                out[64:256, 128:384][dots] = 0  # not-address: the margin
        e = out[64:256, 128:384].copy()         # not-address: the margin
        return e, np.where(e > 0, kind[64:256, 128:384], 0)             # not-address: the margin


def area(*rects):
    """Columns and lines (column, line, columns, lines) -> dots of the screen"""
    d = np.zeros((192, 256), bool)
    for x, y, wide, high in rects:
        d[y:y + high, 8 * x:8 * (x + wide)] = True
    return d


ROPES = area((1, 112, 30, 4), (1, 124, 30, 4), (1, 136, 30, 4))          # each four lines are drawn whole
PANEL = area((2, 152, 3, 24), (27, 152, 3, 24), (1, 176, 5, 8), (26, 176, 5, 8))
METER = area((5, 8, 1, 32), (26, 8, 1, 32))
BOX = {'boxl': area((1, 8, 4, 32)), 'boxr': area((27, 8, 4, 32))}
BOX.update(holdl=BOX['boxl'], holdr=BOX['boxr'])


def pairs(m, at, col, line, n):
    """Pairs of (what stays of the screen, what is set) at `at`, one column wide -> the dots they cover"""
    d = np.zeros((192, 256), bool)
    q = np.array([[m.peek(at + 2 * i), m.peek(at + 2 * i + 1)] for i in range(n)], np.uint8)
    d[line:line + n, 8 * col:8 * col + 8] = np.unpackbits((~q[:, 0] | q[:, 1])[:, None], axis=1) > 0
    return d


class Checker:
    FRAME = FRAME

    # stops: where the game goes on behind each patched place -> what was there
    def __init__(self, patch, path, fast=8.0, stop=None, collect=None):
        self.patch, self.c, self.ex = patch, collections.Counter(), collections.defaultdict(list)
        self.ports = b''.join(bytes(v) for _f, v in sim.recframes(path)) if path.endswith('.rzx') else b''
        self.at = {'flip': S('local.flip') + 3, 'wipe': S('local.wipe.call') + 6, 'ropes': S('local.draw.ropes') + 4, 'letter': S('local.draw.digit') + 4,
                   'meter': S('local.draw.meter') + 4, 'panel': S('local.draw.panel') + 3, 'wipe start': S('local.wipe.start') + 3, 'clear': S('local.clear') + 3,
                   'make': S('local.make') + 3, 'wipe turn': S('local.wipe.call') - 3, 'draw': S('local.draw.begin')}
        self.at.update({'box %s' % k: S('local.done.' + k) + 3 for k in ('boxl', 'boxr', 'holdl', 'holdr')})
        self.resume = {v: k for k, v in self.at.items()}
        self.drawer = S('local.draw.part')
        self.build, self.fast, self.stop, self.collect = None, fast, stop, collect
        self.enough, self.times, self.pend, self.over = 40, [], None, False
        self.figures = collections.Counter()
        self.model, self.last = Model(patch), None
        self.own, self.seen = lookcheck.Own(), spritecheck.Passes()
        self.skip = np.zeros(0x20000, bool)     # not-address: 128K
        for a, old, _new in patch.match + patch.prompts:
            self.skip[phys(a):phys(a) + len(old)] = True
        self.skip[phys(self.drawer):phys(S('local.stack.part')) + 2] = True             # the replaced drawer's own operands
        for b in (5, 7):
            self.skip[b * RAM:b * RAM + 6144] = True                                    # not-address: the dots are compared as shown

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + info)

    def hit(self, n, m):
        self.frame, pc = n, m.reg('pc')
        if pc == self.drawer:                   # the original's drawer: remember where it returns to
            self.pend = m.peekw(m.reg('sp'))
            sim.stop_at(self.pend)
            self.resume[self.pend] = 'part'
            self.stops.add(self.pend)
            self.model.part(m)
            return
        name = self.resume[pc]
        if name == 'part' and self.pend != pc:
            return
        self.pend = None
        if self.over:
            return
        b = self.build
        got = b.to(self.build_stops | ({pc} if name == 'part' else set()))
        self.c[name] += 1
        if got != pc:
            self.fail('stopped', 'original at %04X (%s), build at %s' % (pc, name, got and '%04X' % got))
            raise sim._Stop
        want, have = registers(m), b.machine.registers
        if name in ('flip', 'wipe turn'):
            have[15] = want[15]                 # the HALT's turns
        free = DEAD.get(name, ())
        bad = ['%s %X for %X' % (k, have[i], v) for i, (k, v) in enumerate(zip(REGS, want)) if v is not None and have[i] != v and k not in free]
        if bad:
            self.fail('registers behind ' + name, ', '.join(bad))
        for i, v in enumerate(want):
            if v is not None:
                have[i] = v
        if name == 'ropes':
            post = S('local.posts')
            self.model.covered(ROPES | pairs(m, post, 0, 107, 35) | pairs(m, post + 70, 31, 107, 35))       # not-address: lines
        elif name == 'panel':
            self.model.covered(PANEL)
        elif name == 'meter':
            self.model.covered(METER)
        elif name.startswith('box'):
            self.model.covered(BOX[name[4:]])
        elif name == 'letter':
            at, hl = m.peekw(S('local.digits') + 2 * m.reg('a')), m.reg('hl')
            line = (hl >> 5 & 0xC0) | (hl >> 2 & 0x38) | (hl >> 8 & 7)            # not-address: a screen address
            self.model.covered(pairs(m, at, hl & 31, line, 16))
        if name in ('flip', 'wipe'):
            self.shown(name, m)
        if name == 'clear' and self.c['wipe']:
            self.over = True                    # the match is over: the texts behind it wait for keys in loops counted in T
        if self.stop and self.c['flip'] >= self.stop or sum(v for k, v in self.c.items() if k.endswith('!')) >= self.enough:
            raise sim._Stop

    def shown(self, name, m):
        b = self.build
        which = m.peek(S('local.which')) if name == 'flip' else 0xFF
        bank = 7 if which == 0 else 5
        dots, attr, e, k = seen(b, bank)
        odots, oattr = bits(m.mem[bank * RAM:bank * RAM + 6912])
        dark = np.repeat(np.repeat(oattr == 0, 8, 0), 8, 1)     # black on black: nothing to see
        wrong = (dots != odots) & ~dark
        if name == 'wipe' and (e[dark] > 0).any():
            self.fail('a figure in a black cell', int((e[dark] > 0).sum()))
        if name == 'flip':
            want, kind = self.model.layer()
            self.gather(n=self.frame, m=m, want=want, kind=kind, e=e, k=k, odots=odots, bank=bank)
            self.last = {**(self.last or {}), bank: (want, kind)}
            self.model.begin()
        else:
            want, kind = ((q * ~dark).astype(np.uint8) for q in (self.last or {}).get(5, (e * 0, k * 0)))
        if (e != want).any() or (k * (e > 0) != kind * (want > 0)).any():
            self.fail('sprite dots at the ' + name, '%d entries, %d colours' % (int((e != want).sum()), int((k * (e > 0) != kind * (want > 0)).sum())))
        if wrong.any():
            y, x = np.argwhere(wrong)[0]
            self.fail('dots at the ' + name, '%d dots, first x %d y %d, bank %d' % (int(wrong.sum()), x, y, bank))
            if len(self.ex['picture']) < 1:
                self.ex['picture'].append((self.frame, name, dots.copy(), odots.copy(), e.copy(), k.copy(), attr.copy()))
        self.c['sprite dots compared'] += int((e > 0).sum())
        self.c['colour cells'] += 768           # not-address: colour cells
        if (attr != oattr).any():
            self.fail('colours at the ' + name, int((attr != oattr).sum()))
        n = sum(1 for a in b.nx.attrs if a[3] & 0x80)
        self.c['most sprites'] = max(self.c['most sprites'], n)
        if n:
            self.c['pictures with figures'] += 1
        for j in np.unique(k[e > 0]):
            self.figures[w.KINDS[j] if j < 8 else j] += 1
        line = np.zeros(256 + 16, int)
        for a in b.nx.attrs:
            if a[3] & 0x80:
                line[a[1]:a[1] + 16] += 1
        self.c['most sprites on a line'] = max(self.c['most sprites on a line'], int(line.max()))
        if self.c[name] % 16 == 1 or name == 'wipe':
            mem = np.frombuffer(b''.join(b.nx.bank(i) for i in range(8)), np.uint8)
            differ = (mem != m.mem[:0x20000]) & ~self.skip      # not-address: 128K
            sp = phys(b.machine.registers[12])
            differ[sp - 40:sp] = False          # below the stack pointer
            self.c['memory compared'] += 1
            if differ.any():
                at = np.flatnonzero(differ)
                self.fail('memory at the ' + name, '%d bytes, first %s' % (len(at), ['%d:%04X' % (a >> 14, a & 0x3FFF) for a in at[:6]]))
        if name == 'flip':
            self.times.append((self.frame, sim.T(m), b.nx.now(), self.build.halts))
        if b.nx.var(self.patch.syms['v_over'])[0]:
            self.fail('a list was full')
        for q in ('upload into a shown pattern!', "paging while the hooks' page is in!"):
            if b.nx.c[q]:
                self.fail(q[:-1], b.nx.c.pop(q))
        if self.collect:
            self.collect(self, name, m, dots, e, k, attr, odots, oattr)

    def gather(self, n, m, want, kind, e, k, odots, bank):
        """For the look checks: the wrestlers' lit dots on the original's screen, the build's body dots"""
        on = [i for i in np.unique(kind[want > 0])]
        have = [i for i in np.unique(k[e > 0])]
        self.seen.add(n, [w.KINDS[i] for i in on], [w.KINDS[i] for i in have if i < 8])
        if self.c['flip'] % 25 == 1:
            for i in on:
                body = self.patch.parts[w.KINDS[i]][0]
                got = {(int(x), int(y)) for y, x in np.argwhere((e == body) & (k == i))}
                ink = {(int(x), int(y)) for y, x in np.argwhere((odots == 1) & (kind == i) & (want > 0))}
                self.own.add(n, w.KINDS[i], got, ink, screen=bytes(m.mem[bank * RAM:bank * RAM + 6912]) if self.c['flip'] % 200 == 1 else None)

    def run(self, path, start=None, last=None):
        self.build_stops = set(self.resume)
        self.stops = set(self.resume) | {self.drawer}
        m = start or sim.openstart(path)
        self.build = Build(self.patch, m, self.ports, self.fast)
        _m, n, err = sim.walk(path, self.stops, self.hit, last=last)
        self.c['frames'] = n
        if err:
            self.fail('recording', err)
        return self.c, self.ex


# places the recordings seldom take a wrestler to: (across, depth) of the player and of the opponent; depth is the line his feet stand on, less the ring's
PLACES = (((33, 22), (80, 22)), ((36, 28), (77, 28)), ((36, 30), (76, 30)), ((56, 20), (60, 26)), ((40, 110), (70, 104)), ((30, 150), (84, 150)), ((34, 128), (82, 136)),
          ((24, 60), (92, 60)), ((31, 114), (88, 112)))


def moved(patch, path, enough=40, tally=None, passes=2):
    """The moment `path` begins with, the wrestlers set to one of PLACES before each picture is drawn, in original and build alike, no key pressed: they stand
    under every thing the game draws over them. -> (Counter, examples)"""
    total, ex = collections.Counter(), {}
    for at in PLACES:
        k = Checker(patch, path)
        k.enough = enough
        if tally:
            k.own, k.seen = tally
        m = sim.openstart(path)
        k.build_stops = set(k.resume)
        k.stops = set(k.resume) | {k.drawer}
        k.build = Build(patch, m)
        k.build.nx.keys = lambda port: 0 if port & 255 == 0x1F else 0xFF        # not-address: joystick port
        records = S('local.player'), S('local.foe')

        def hit(n, q, k=k, at=at):
            k.hit(n, q)
            if k.resume.get(q.reg('pc')) == 'draw':
                for a, (x, depth) in zip(records, at):
                    down = () if at not in PLACES[:2] else ((0x28, 0x32), (0x1B, 1))         # not-address: the record's state: his corner box is drawn last
                    for i, v in ((0, x), (1, depth), (2, 0)) + down:
                        q.poke(a + i, v)
                        k.build.machine.memory[a + i] = v
                if k.c['flip'] > HOLD:
                    raise sim._Stop
        sim.play(m, 3 * HOLD + 30, k.stops, hit)
        total.update({q: v for q, v in k.c.items() if not q.startswith('most')})
        ex.update(k.ex)
        if enough < 40 and any(q.endswith('!') and v for q, v in total.items()):              # not-address: a planted fault is found
            break
    return total, ex


def under(patch, path, tally=None):
    """moved() from the moment of a hold in the first match's recording"""
    import os
    import tempfile
    from . import rzx
    with tempfile.TemporaryDirectory() as tmp:
        play = os.path.join(tmp, 'play.rzx')
        rzx.cut(path, *MOMENTS['play'], play)
        return moved(patch, play, tally=tally)


HOLD = 24                                       # passes at each place


def phys(a):
    """CPU address below 0xC000 -> place in the 128K, bank by bank"""
    return {1: 5, 2: 2}[a >> 14] * RAM + (a & 0x3FFF)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, enough=40, tally=None):
    """-> (Counter, examples). stop: frames; enough: stop at so many failures; tally: (lookcheck.Own, spritecheck.Passes) over several matches"""
    k = Checker(patch, rzx_path)
    k.enough = enough
    if tally:
        k.own, k.seen = tally
    c, ex = k.run(rzx_path, last=stop)
    verify.last = k
    return (c, ex, []) if collect else (c, ex)


# ---- every picture of a match, reckoned from the game's own bytes --------------------------------------------------------------

def expect(patch, data, n, who, turned):
    """Picture n, its 126 bytes -> the box of 32 x 32 entries it must become. turned: the bank with the other facing (a colour map goes by the first)"""
    d = np.frombuffer(data, np.uint8).reshape(w.HIGH, 6)              # not-address: bytes a line
    ink, clear = np.unpackbits(d[:, :3], axis=1) > 0, np.unpackbits(d[:, 3:], axis=1) == 0
    shape = clear | ink
    p = np.pad(shape, 1)
    inner = shape & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    body, inside, outline = patch.parts[who]
    out = np.zeros((32, 32), np.uint8)
    look = np.where(ink, body, np.where(inner, inside, np.where(shape, outline, 0))).astype(np.uint8)
    if patch.cmap:
        paint = np.zeros((w.HIGH, 24), np.uint8)                # not-address: dots
        for (k, i, y, x), v in patch.cmap.items():
            if (k, i) == (who, n):
                paint[y, 8 * x:8 * x + 8] = v
        paint = paint[:, ::-1] if turned else paint
        look = np.where((look > 0) & (paint > 0), paint, look)
    out[1:22, 2:26] = look                      # not-address: the box
    return out


def made(b, kind, n):
    """The same picture as the hooks made it: kind 0 to 3, the four banks"""
    at = n if n < 92 else n - 14                # not-address: as the hooks count
    p = b.nx.pages.get(w.PIC_PAGE + 7 * kind + (at >> 4), bytes(PAGE))
    d = np.frombuffer(bytes(p[(at & 15) * 512:(at & 15) * 512 + 512]), np.uint8).reshape(4, 16, 8)       # not-address: bytes
    q = np.stack([d >> 4, d & 15], 3).reshape(4, 16, 16)
    return np.block([[q[0], q[1]], [q[2], q[3]]])


def who(b):
    """The two wrestlers by the game's own choice"""
    mem = b.nx.bank(5)
    return w.KINDS[mem[S('local.choice.player') - RAM] >> 2], w.KINDS[mem[S('local.choice.opponent') - RAM] >> 2]


def pictures(b, c):
    names = who(b)
    for kind, bank in enumerate((3, 1, 4, 6)):
        src = b.nx.bank(bank)
        for n in w.PICTURES:
            good = (made(b, kind, n) == expect(b.patch, src[w.SIZE * n:w.SIZE * (n + 1)], n, names[kind >> 1], kind & 1)).all()
            c['pictures' if good else 'a picture is not as its bytes say!'] += 1


# ---- the tape's route: front end, five opponents, the ending, game over and a second game ----------------------------------------

KEYS = {'enter': (0xBF, 1), 'one': (0xF7, 1), 'space': (0x7F, 1)}               # not-address: keyboard half rows, bits


class Player:
    """A build run on its own from the start state, keys tapped by the clock: 8 frames of every 40"""

    def __init__(self, patch, m, plain=False):
        self.b, self.since, self.taps, self.frame = Build(patch, m, plain=plain), 0, (), 0
        self.b.nx.keys = self.port

    def port(self, p):
        if p & 1:
            return 0 if p & 255 == 0x1F else 0xFF                               # not-address: joystick port
        t, on = divmod(int(self.b.nx.now() // FRAME) - self.since, 40)
        if not self.taps or on >= 8:
            return 0xBF                         # not-address: the ear bit
        key = self.taps[t] if t < len(self.taps) else self.taps[-1 - t % 2]
        if key is None:
            return 0xBF                         # not-address: the ear bit
        row, bit = KEYS[key]
        return 0xBF if (p >> 8) & (row ^ 0xFF) else 0xBF & ~bit                 # not-address: the ear bit

    def go(self, stops, taps=(), most=9000):
        """To a stop, tapping `taps` in turn, then the last two again and again; None: `most` frames went by"""
        self.taps, self.since = taps, int(self.b.nx.now() // FRAME)
        while self.b.nx.now() // FRAME - self.since < most:
            got = self.b.to(stops, 2000000)
            if got:
                return got
        return None


def delivery(patch, m, tape, c, player='hogan', matches=5, passes=12, ending=True, second=True, say=None):
    """From the start state on: the files arrive as the tape holds them, the hooks are in after every load, wrestlers are drawn in every match.
    A match is cut short by going on where the game goes after a win; a lost game takes its own way back to the front end,
    and another begins"""
    files = {n: w.unpack(tape[2 * i + 1]) for i, n in enumerate(w.FILES)}
    p = Player(patch, m)
    b, r = p.b, p.b.machine.registers
    begin, ready, menu, flip = S('local.begin.game'), S('local.make') + 3, S('local.begin.front'), S('local.flip') + 3
    talk = ('space', 'enter')

    def jump(place):
        """The game goes on at a place of its own: bank 0 paged in, its stack empty"""
        b.nx.write_port(r, 0x7FFD, 0x10)        # not-address: the paging port
        r[12], r[24] = 2 * RAM, int(patch.prof['places'][place].split(':')[1], 16)

    def match(n, player):
        if p.go({ready}, talk) is None:
            c['a match does not begin!'] += 1
            return False
        if not b.nx.var(patch.syms['v_ready'])[0]:
            c['the pictures are not made at the load!'] += 1
        got, want, mem = b.nx.bank(4), files['W%d2' % n], b.nx.bank(2)
        c['opponents loaded' if got[:len(want)] == want else 'an opponent is not as on the tape!'] += 1
        for a, _old, new in patch.match:
            if mem[a - 2 * RAM:a - 2 * RAM + len(new)] != new:
                c['a hook is missing after a load!'] += 1
        done = 0
        for _i in range(20 * passes):
            if p.go({flip}, talk, 1500) is None:
                break
            done += any(a[3] & 0x80 for a in b.nx.attrs)
            if done == passes:
                break
        c['passes with figures'] += done
        if done < passes:
            c['a match without figures!'] += 1
        if who(b)[1] != w.KINDS[3 + n] or player and who(b)[0] != player:
            c['another wrestler than chosen!'] += 1
        pictures(b, c)
        if b.nx.var(patch.syms['v_over'])[0]:
            c['a list was full!'] += 1
        if say:
            say('%s against %s' % who(b), b)
        return True

    def game(taps, player, rounds):
        if p.go({begin}, taps) is None:
            c['the match program does not come!'] += 1
            return False
        c['match program loaded'] += 1
        for n in range(rounds):
            if n:
                jump('won')
            if not match(n, player):
                return False
        return True

    def off(what):
        if any(a[3] & 0x80 for a in b.nx.attrs):
            c['sprites left over the %s!' % what] += 1

    def back():
        """A lost game: the front end comes from the tape again"""
        jump('lost')
        if p.go({menu}, talk) is None:
            c['the front end does not come again!'] += 1
            return False
        c['front end loaded again'] += 1
        off('front end')
        return True
    wait = (None,) * 5                          # the next picture of the choice builds up first
    choice = {'hogan': (), 'warrior': ('space', *wait), 'bulldog': ('space', *wait) * 2}[player]
    if not game((*choice, 'enter', 'one'), player, matches):
        return b
    if second and (not back() or not game((None, *wait, 'space', *wait, 'enter', 'one'), None, 1)):
        return b
    if ending:
        for n in range(1, 5):                   # to the last opponent, then the ending
            jump('won')
            if p.go({ready}, talk) is None:
                c['a match does not begin!'] += 1
                return b
        jump('won')
        p.go({0}, talk, 1500)                   # not-address: no stop
        off('ending')
        got, want = b.nx.bank(4), files['W51']
        c['ending loaded' if got[-64:] and got[:64] == want[:64] or want[256:320] in got else 'the ending is not as on the tape!'] += 1
        if say:
            say('the ending', b)
    return b


# ---- cases the recordings miss: every picture, every edge, everything the game draws over a figure ------------------------------

def unit_tests(patch, path, rounds=6, enough=None, **_k):
    """The hooks' own drawing on made-up passes: all pictures of all four banks at places over every edge, with each covering behind some of the
    parts, plain and as the wipe has them. -> Counter, ! = failure. enough: stop at so many failures"""
    c, rng = collections.Counter(), np.random.default_rng(7)
    m = sim.openstart(path)
    b = Build(patch, m)
    q, y = b.machine, patch.syms
    r, mem = q.registers, q.memory
    b.nx.nextreg(0x50, w.HOOK_PAGE)             # not-address: NextReg number
    b.nx.nextreg(7, 3)

    def call(label, **k):
        for n, v in k.items():
            r[REGS.index(n)] = v
        sp = 0x1FE0                             # not-address: in the hooks' stack
        mem[sp], mem[sp + 1], r[12], r[24] = 0, 1, sp, y[label]
        while r[24] != 256:                     # not-address: the return address above
            q.opcodes[mem[r[24]]]()

    call('convert')
    pictures(b, c)
    names, banks = who(b), {k: b.nx.bank(k) for k in (3, 1, 4, 6)}
    box = {(k, n): expect(patch, banks[k][w.SIZE * n:w.SIZE * (n + 1)], n, names[k in (4, 6)], k in (1, 6)) for k in banks for n in w.PICTURES}
    masks = S('local.wipe.masks')
    post, digits = S('local.posts'), S('local.digits')
    covers = [('ropes', bytes((3, 0, 0, 0, 0)), ROPES | pairs(m, post, 0, 107, 35) | pairs(m, post + 70, 31, 107, 35))]          # not-address: lines
    covers += [('rect', bytes((2, x, l, wide, high)), area((x, l, wide, high))) for x, l, wide, high in
               ((2, 152, 3, 24), (27, 152, 3, 24), (1, 176, 5, 8), (26, 176, 5, 8), (5, 8, 1, 32), (26, 8, 1, 32), (1, 8, 4, 32), (27, 8, 4, 32))]
    covers += [('digit', bytes((4, col, line, n, 0)), pairs(m, m.peekw(digits + 2 * n), col, line, 16))
               for n in range(12) for col, line in ((14, 8), (17, 8), (15, 32), (16, 32))]
    todo = [(k, n) for _i in range(rounds) for k in banks for n in w.PICTURES]
    rng.shuffle(todo)
    saved, half = bytes(mem[masks:masks + 48 * 24]), 0
    while todo:
        model, notes = Model(patch), []
        for k, n in todo[:rng.integers(1, 9)]:
            todo.pop()
            k, n = int(k), int(n)
            X, Y = int(rng.choice((*range(22, 36), *range(90, 100), *range(36, 90)))), int(rng.choice((*range(40, 64), *range(236, 254), *range(64, 236))))
            notes.append(bytes((1, X, Y, n, k)))
            model.parts.append((4 * X - 128, Y - 61, box[k, n], names[k in (4, 6)]))      # not-address: the box's corner
            c['unit pictures'] += 1
            for _j in range(rng.integers(0, 3)):
                name, note, dots = covers[rng.integers(0, len(covers))]
                notes.append(note)
                model.covered(dots)
                c['unit coverings'] += 1
        wipe = rng.random() < 0.3               # not-address: a share
        want, kind = model.layer()
        if wipe:
            cells = np.repeat(rng.random((24, 12)) < 0.5, 4, 1)               # not-address: the table's 48 columns
            mem[masks:masks + 48 * 24] = (cells * 255).astype(np.uint8).tobytes()
            clear = np.repeat(np.repeat(cells[:, :32], 8, 0), 8, 1)
            want, kind = want * clear, kind * clear
            c['unit wipes'] += 1
        at = y['list0']
        data = bytes([len(notes)]) + b''.join(notes)
        mem[at:at + len(data)] = data
        mem[y['v_cells']] = int(wipe)
        mem[y['v_mixed']] = 0
        half ^= 1
        call('render', a=half, h=at >> 8, l=at & 255)
        call('show', a=half)
        e, k = b.layer()
        c['unit cases'] += 1
        if (e != want).any() or (k * (e > 0) != kind * (want > 0)).any():
            c['a picture is not as it must be!'] += 1
            if len(UNIT_EX) < 5:
                UNIT_EX.append((int((e != want).sum()), wipe, notes))
        c['most sprites'] = max(c['most sprites'], sum(1 for a in b.nx.attrs if a[3] & 0x80))
        mem[masks:masks + 48 * 24] = saved
        if enough and sum(v for q_, v in c.items() if q_.endswith('!')) >= enough:
            break
    if mem[y['v_over']]:
        c['a list was full!'] += 1
    b.nx.nextreg(0x50, 0xFF)                    # not-address: NextReg number
    b.nx.nextreg(7, 0)
    r[12], r[24] = 2 * RAM - 16, S('local.clear')
    b.to({S('local.clear') + 3})
    c['clears'] += 1
    if any(a[3] & 0x80 for a in b.nx.attrs):
        c['sprites left on a cleared screen!'] += 1
    if b.nx.c['upload into a shown pattern!']:
        c['upload into a shown pattern!'] = b.nx.c['upload into a shown pattern!']
    return c


UNIT_EX = []


def rom_own(patch):
    """The alternate ROM image 1 is the 128K's own ROM 1 but for the hooks, which lie in its keypad code. -> (Counter, examples)"""
    from skoolkit import ROM128, read_bin_file
    own = bytes(read_bin_file(ROM128[1], 16384))                                  # not-address: bytes of a ROM
    img, at = patch.altrom_low[1] + patch.page, patch.syms['ROM_ORG']
    wrong = ['%04X' % a for a in range(len(own)) if img[a] != own[a] and not at <= a < at + len(patch.rom_code)]
    c = collections.Counter({'ROM bytes held against the 128K\'s ROM 1': len(own) - len(patch.rom_code)})
    if wrong:
        c['ROM bytes not the ROM\'s own!'] = len(wrong)
    return c, wrong


# ---- broken builds, each of which must be found -----------------------------------------------------------------------------------

def negatives(tape):
    """[(what is broken, the build, how it is found)]: a hook left out, then a step of the drawing"""
    P = lambda **k: w.Patch(tape, **k)          # noqa: E731
    out = [('%s left out' % t[2:], P(drop=(t,)), how) for t, how in (
        ('t_part', 'play'), ('t_ropes', 'moved'), ('t_flip', 'play'), ('t_boxl', 'moved'), ('t_boxr', 'moved'), ('t_boxl2', 'moved'), ('t_boxr2', 'moved'),
        ('t_panel', 'moved'), ('t_meter', 'moved'), ('t_letter', 'play'), ('t_wipe', 'wipe'), ('t_wstart', 'wipe later'), ('t_clear', 'unit'), ('t_make', 'tape'))]
    out += [('the hooks not put in again after a load', P(poke={'l_code': bytes(2)}), 'tape'),
            ('two blocks of the tape in each other\'s places', P(poke={('tape', 5 * 31): _entry(tape, 35), ('tape', 5 * 35): _entry(tape, 31)}), 'tape'),
            ]
    code = bytes.fromhex(w.load_profile()['hooks']['code'])
    y = {k: int(v, 16) for k, v in w.load_profile()['hooks']['syms'].items()}

    def change(label, old, new, name, how):
        at = code.index(bytes.fromhex(old), y[label])
        if at > y[label] + 400:
            raise ValueError('planted fault %s: its place is not found' % name)
        out.append((name, P(poke={(label, at - y[label]): bytes.fromhex(new)}), how))
    change('render', 'FD19', '0000', 'only the first note is read', 'unit')
    change('cells', '1E30', '1E20', 'the wipe reads the wrong row of its table', 'unit')
    change('scan', '3F', '00', 'the wipe hides what is clear', 'unit')
    change('quarter', 'C608', 'C609', 'four dots to the right', 'unit')
    change('onepic', 'CB3F', '0000', 'the shape one dot off its ink', 'unit')
    change('h_letter', 'E61F', 'E60F', 'a digit cut in the wrong column', 'play')
    out.append(('the flip does not wait for the third interrupt', P(poke={'third': b'\xc9'}), 'pace'))
    return [q for q in out if q[0]]


def _entry(tape, n):
    at = sum(len(b) for b in tape[:n])
    return bytes([w.TAPE_PAGE + at // PAGE]) + (PAGE + at % PAGE).to_bytes(2, 'little') + len(tape[n]).to_bytes(2, 'little')


def planted(tape, path, start, say=print, only=None):
    """-> {name: found}. path: the recording of a match; start: the start state (for the tape's route)"""
    import os
    import tempfile
    from . import rzx
    outcomes = {}
    with tempfile.TemporaryDirectory() as tmp:
        play, wipe, later = (os.path.join(tmp, n + '.rzx') for n in ('play', 'wipe', 'later'))
        rzx.cut(path, *MOMENTS['play'], play)
        rzx.cut(path, *MOMENTS['wipe'], wipe)
        for name, patch, how in negatives(tape):
            if only and only not in name:
                continue
            UNIT_EX.clear()
            try:
                if how == 'unit':
                    c, ex = unit_tests(patch, play, enough=1), UNIT_EX
                elif how == 'tape':
                    c = collections.Counter()
                    delivery(patch, sim.openstart(start), tape, c, matches=1, ending=False, second=False)
                    ex = ''
                elif how == 'pace':
                    c, ex = verify(patch, path, stop=1500)              # not-address: frames
                    pace = w.thirds(verify.last.times)
                    if not pace or max(pace) > 1.02:                    # not-address: a ratio
                        c, ex = {'faster than the original!': 1}, pace
                elif how == 'moved':
                    c, ex = moved(patch, play, enough=1)
                elif how == 'wipe later':       # one pass more before the wipe: the other half is on show
                    rzx.cut(path, MOMENTS['wipe'][0] + 3, MOMENTS['wipe'][1] - 3, later)
                    c, ex = verify(patch, later, enough=1)
                else:
                    c, ex = verify(patch, wipe if how == 'wipe' else play, enough=1)
            except (ValueError, IndexError, KeyError) as e:              # a build that runs wild
                c, ex = {'it does not run!': 1}, str(e)
            found = [k for k, v in c.items() if k.endswith('!') and v]
            outcomes[name] = bool(found)
            say('  %-52s %s' % (name, 'found: %s %s' % (found[0], str(ex)[:90].replace('\n', ' ')) if found else 'NOT FOUND'))
    return outcomes


MOMENTS = {'play': (735, 330), 'wipe': (5380, 330)}      # frames of the first match: a hold with its bars, and the wipe at the end


def painted(tape, path):
    """A colour map with every kind of place in it (both facings, all bytes of a picture, a wrestler of each side) and one that is too big"""
    rng = np.random.default_rng(3)
    cmap = {(k, n, y, x): [int(v) for v in rng.integers(0, 16, 8)] for k in ('warrior', 'opponent1') for n in (0, 15, 16, 91, 110, 119)
            for y in range(w.HIGH) for x in range(w.WIDE)}
    c = unit_tests(w.Patch(tape, cmap=cmap), path, rounds=1)
    c['painted bytes'] = len(cmap)
    try:
        w.paint_pages({(k, n, y, x): [5] * 8 for k in w.KINDS for n in w.PICTURES for y in range(w.HIGH) for x in range(w.WIDE)})
        c['a colour map beyond its room was taken!'] += 1
    except ValueError:
        c['a colour map beyond its room is refused'] += 1
    return c
