"""WWF WrestleMania: the proof of the build. Original (the replay's machine) and build (a model of the Next) play a match side by side, each on
its own from the first frame to the last: the build gets nothing from the original but the recording's port readings and, at a HALT, R (it
counts the HALT's turns). Interrupts are on only at a HALT. Compared: every register at each patched place, the game's memory and every dot
and colour cell of the shown screen, the wrestlers' dots included, at every flip and at every step of the wipe."""
import collections

import numpy as np

from . import designsim as sim
from . import hooklib, hwaddr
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
        if port & 0x8002 == 0 and port not in (0x243B, 0x253B, 0x303B) and port & 1:             # not-address: ports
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
    return np.unpackbits(d[ROWS[:, None] + np.arange(32)], axis=1), d[6144:].reshape(24, 32)


def registers(m):
    return [None if k is None else m.reg(k) for k in REGS]


def seen(b, shown):
    """The build's screen as the player sees it, as dots: a wrestler's body is a lit dot, his inside and outline are dark ones"""
    ula, attr = b.screen(shown)
    e, k = b.layer()
    parts = np.array([b.patch.parts[n] for n in w.KINDS] + [(1, 2, 3)] * 8)
    body = parts[k, 0]
    return np.where(e == 0, ula, (e == body).astype(np.uint8)), attr, e, k


class Checker:
    # stops: where the game goes on behind each patched place -> what was there
    def __init__(self, patch, path, fast=8.0, stop=None, collect=None):
        self.patch, self.c, self.ex = patch, collections.Counter(), collections.defaultdict(list)
        self.ports = b''.join(bytes(v) for _f, v in sim.recframes(path)) if path.endswith('.rzx') else b''
        self.at = {'flip': S('local.flip') + 3, 'wipe': S('local.wipe.call') + 6, 'ropes': S('local.draw.ropes') + 4, 'letter': S('local.draw.digit') + 4,
                   'meter': S('local.draw.meter') + 4, 'panel': S('local.draw.panel') + 3, 'wipe start': S('local.wipe.start') + 3, 'clear': S('local.clear') + 3,
                   'make': S('local.make') + 3, 'wipe turn': S('local.wipe.call') - 3}
        self.at.update({'box %s' % k: S('local.done.' + k) + 3 for k in ('boxl', 'boxr', 'holdl', 'holdr')})
        self.resume = {v: k for k, v in self.at.items()}
        self.drawer = S('local.draw.part')
        self.build, self.fast, self.stop, self.collect = None, fast, stop, collect
        self.times, self.pend, self.t0 = [], None, None
        self.figures = collections.Counter()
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
            return
        name = self.resume[pc]
        if name == 'part' and self.pend != pc:
            return
        self.pend = None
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
        if name in ('flip', 'wipe'):
            self.shown(name, m)
        if self.stop and self.c['flip'] >= self.stop or sum(v for k, v in self.c.items() if k.endswith('!')) > 40:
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
        if wrong.any():
            y, x = np.argwhere(wrong)[0]
            self.fail('dots at the ' + name, '%d dots, first x %d y %d, bank %d' % (int(wrong.sum()), x, y, bank))
            if len(self.ex['picture']) < 1:
                self.ex['picture'].append((self.frame, name, dots.copy(), odots.copy(), e.copy(), k.copy(), attr.copy()))
        self.c['sprite dots compared'] += int((e > 0).sum())
        self.c['colour cells'] += 768           # not-address: cells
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
            self.times.append((n, sim.T(m), b.nx.now(), self.build.halts))
        if b.nx.var(self.patch.syms['v_over'])[0]:
            self.fail('a list was full')
        for q in ('upload into a shown pattern!', "paging while the hooks' page is in!"):
            if b.nx.c[q]:
                self.fail(q[:-1], b.nx.c.pop(q))
        if self.collect:
            self.collect(self, name, m, dots, e, k, attr, odots, oattr)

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


def phys(a):
    """CPU address below 0xC000 -> place in the 128K, bank by bank"""
    return {1: 5, 2: 2}[a >> 14] * RAM + (a & 0x3FFF)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    k = Checker(patch, rzx_path)
    c, ex = k.run(rzx_path, last=stop)
    verify.last = k
    return (c, ex, []) if collect else (c, ex)
