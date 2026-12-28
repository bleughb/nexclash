"""Camelot Warriors: the checker, the unit cases and the planted faults (engine nexclash/camelot_warriors.py).

At every patched place the original and the build run from the same state: registers with R, all RAM, CPU speed. The build's
screen is the original's without the game's paint round the figures that are sprites; which cells that is, is taken from the
original's own run of its paint. The sprite layer is compared dot for dot with what the game's picture bytes, the draw's own
variables and the original's screen say, never with the build's patterns or tables.
"""
import collections
import json
import os

from . import camelot_warriors as cw
from . import hooklib, hwaddr, lookcheck, runchecks, spritecheck, visiblecheck

RAM, PAGE, PAT = cw.RAM, cw.PAGE, cw.PAT
S = cw.S
ATTR, CELLS, SCR = hwaddr.ATTR, 768, hwaddr.SCREEN          # not-address: colour cells
DRAW, PAINT, SHOWN, KNIGHT, COLL, PANELS, ROOMS, TITLE = cw.DRAW, cw.PAINT, cw.SHOWN, cw.KNIGHT, cw.COLL, cw.PANELS, cw.ROOMS, cw.TITLE
TARGET = {a: t for a, _e, t, _n in cw.HOOKS}
NAMES = cw.NAMES
PCS = tuple(a for a, _e, _t, _n in cw.HOOKS)
RETS = (S('local.ret.knight'), S('local.ret.knight_off'), S('local.ret.creature'), S('local.ret.creature_off'))
V = {n: S('local.var.' + n) for n in ('x', 'y', 'picture', 'lines', 'width', 'index', 'ink')}
BLANK, CLEAN = S('local.blank'), S('local.attrs.clean')
PAINT_CODE, BODY_AT = S('local.paint'), S('local.draw.body')
RET_AT = hwaddr.SYSVARS                                      # not-address: where a made-up draw returns to
SLOT_OF = {0: 2, 1: 3, 2: 1}                                 # creature index -> slot: the game draws 2, 0, 1
STACK_MAX = 64                                               # not-address: bytes below the game's SP nothing lives in
MOST_LINES = 48                                              # not-address: lines the game's buffer holds
STACK_AT = 0xEB00                                            # not-address: where the made-up runs keep their stack (the game's own place)
FAST = 6.75                                                  # 28 MHz over 3.5 with the memory's waits
CMP = hooklib.CMP_R


def _np():
    import numpy
    return numpy


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def word(mem, a):
    return mem[a] | mem[a + 1] << 8


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[cw.HOOK_PAGE])
        self.slots, self.colour, self.at = {0: 0xFF, 1: 0xFF}, [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        if old == cw.HOOK_PAGE:
            self.hook[:] = bytes(mem[at:at + PAGE])
        elif bytes(mem[at:at + PAGE]) != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == cw.HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def shown_of(self, slot):
        """[(x, y, pattern place, first colour)] of a slot's sprites on show, later in front"""
        out = []
        for a in self.attrs[16 * slot:16 * slot + 16]:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0))
        return out

    def count(self):
        return sum(1 for a in self.attrs if a[3] & 0x80)

    def render(self, slot):
        """(192, 256) of role * 256 + colour; 0 nothing"""
        np = _np()
        out = np.zeros((192, 256), np.uint16)
        for x, y, place, first in reversed(self.shown_of(slot)):
            b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
            d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
            table = np.array([0] + [256 * e + self.colour[first + e] for e in range(1, 16)], np.uint16)
            y0, y1, x0, x1 = max(0, y), min(192, y + 16), max(0, x), min(256, x + 16)
            if y0 < y1 and x0 < x1:
                p = table[d[y0 - y:y1 - y, x0 - x:x1 - x]]
                part = out[y0:y1, x0:x1]
                part[p != 0] = p[p != 0]
        return out


def dot(mem, x, y):
    """The screen's dot"""
    a = SCR + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + (x >> 3)
    return mem[a] >> (7 - (x & 7)) & 1


def cell(x, y):
    return (y >> 3) * 32 + (x >> 3)


class Figure:
    """What a draw shows, from the game's own data"""

    def __init__(self, mem, slot, kind, pic, w, h, frog):
        self.slot, self.kind, self.pic, self.w, self.h = slot, kind, pic, w, h
        self.x, self.y, self.lines, self.c = mem[V['x']], mem[V['y']], mem[V['lines']], mem[V['ink']] & 7
        self.lit = cw.bits(mem.__getitem__, pic, w, h)
        self.frog = frog
        self.part = False


def surround(lit, w, h):
    """(inside, outline) of a picture, worked out apart from the engine: inside = small places no path leaves"""
    out = set()
    edge = [(x, y) for x in range(-1, 8 * w + 1) for y in (-1, h)] + [(x, y) for x in (-1, 8 * w) for y in range(h)]
    todo = list(edge)
    out.update(edge)
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= q[0] <= 8 * w and -1 <= q[1] <= h and q not in out and q not in lit:
                out.add(q)
                todo.append(q)
    closed = {(x, y) for x in range(8 * w) for y in range(h) if (x, y) not in lit and (x, y) not in out}
    inside = set()
    while closed:
        comp, todo = set(), [closed.pop()]
        while todo:
            p = todo.pop()
            comp.add(p)
            for q in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)):
                if q in closed:
                    closed.discard(q)
                    todo.append(q)
        if len(comp) <= 40:         # not-address: dots
            inside |= comp
    solid = lit | inside
    line = set()
    for x, y in solid:
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q not in solid:
                line.add(q)
    return inside, line


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.rom_p, self.speed = patch, rom, rom[:PAGE] + patch.page, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.title, self.paint, self.pend, self.shown = True, {}, None, {}
        self.inject, self.hit, self.depth, self.nodots = None, False, 0, False
        self.made_up = False
        ram = patch.ram
        get = lambda a: ram[a - RAM]
        self.pics = cw.pictures(get)
        self.frogs = {a for a, (_w, _h, at) in self.pics.items() if any(k == 'k' and 40 <= i <= 45 for k, i in at)}
        self.parts = {int(k, 16) for k in patch.prof['parts'] if ':' not in k}
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, sim):
        """A figure on show must be one the original still shows."""
        self.frame += 1
        if self.frame % 8 or not self.shown:
            return
        m = sim.memory
        for slot, (f, dots, away) in list(self.shown.items()):
            if not dots:
                continue
            self.c['looks at the original\'s screen'] += 1
            now = sum(dot(m, x, y) for x, y in dots) < 0.5 * len(dots)
            self.shown[slot] = (f, dots, away + 1 if now else 0)
            if now and away == 4:
                self.fail('a figure stands where the original no longer shows it', (slot, '%04X' % f.pic, f.x, f.y))

    def on_pc(self, pc, sim):
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n, self.hit = pc, R[12], 0, False
        while n < 3000000:                      # not-address: instruction budget
            p = r[24]
            if p == stop and nx.slots[0] == 0xFF:
                self.depth = R[12] - low
                return None
            if n == self.inject:                # an interrupt inside the hook
                r[12] = r[12] - 2 & 0xFFFF      # not-address: 16 bits
                m[r[12]], m[r[12] + 1] = p & 255, p >> 8
                r[24], r[15] = cw.ISR_AT, r[15] & 0x80 | r[15] + 1 & 0x7F
                self.hit, n = True, n + 1
                self.c['interrupts inside a hook'] += nx.slots[0] == cw.HOOK_PAGE
                continue
            ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def figure(self, R, mem):
        """The draw's entry -> (slot or None, Figure or None)"""
        ret = word(mem, R[12])
        if ret in RETS[:2]:
            slot, kind = 0, 'knight'
        elif ret in RETS[2:] and mem[V['index']] < 3:
            slot, kind = SLOT_OF[mem[V['index']]], 'creature'
        else:
            self.c['draws of no slot'] += 1
            return None, None
        pic = word(mem, V['picture'])
        if pic == BLANK:
            self.c['removals'] += 1
            return slot, None
        if pic not in self.pics:
            self.c['draws of an unknown picture'] += 1
            return slot, None
        w, h, _at = self.pics[pic]
        f = Figure(mem, slot, kind, pic, w, h, pic in self.frogs)
        if not 3 <= f.lines <= h:
            self.c['draws with too few or too many lines'] += 1
            return slot, None
        f.part = pic in self.parts
        if kind == 'creature' and not f.c and not f.part:
            self.c['draws left to the game (no colour byte, no fixed colours)'] += 1
            return slot, None
        return slot, f

    def expected(self, f, mem):
        """{(x, y): (role, colour index or None)} from the game's picture, the draw's variables and the original's screen"""
        out = {}
        if f.part:
            inside, line = set(), set()
        else:
            inside, line = surround(f.lit, f.w, f.h)
            if not self.patch.outline:
                line = set()
        for dots, role in ((line, cw.OUTLINE), (inside, cw.INSIDE), (f.lit, cw.BODY)):
            for x, y in dots:
                if f.lines < f.h and y >= f.lines:
                    continue
                sx, sy = f.x + x, f.y + y
                if not (0 <= sx < 256 and 0 <= sy < 192):
                    continue
                a = mem[ATTR + cell(sx, sy)]
                if a & 7 == a >> 3 & 7:
                    self.c['dots hidden by a solid cell'] += 1
                    out.pop((sx, sy), None)
                    continue
                out[sx, sy] = role
        return out

    def sprites(self, slot, f, mem):
        np, nx, c = _np(), self.nx, self.c
        have = nx.render(slot)
        want = np.zeros((192, 256), np.uint16)
        dots = []
        if f is not None:
            exp = self.expected(f, mem)
            for (x, y), role in exp.items():
                if role != cw.BODY:
                    want[y, x] = 256 * role
                    continue
                dots.append((x, y))
                a = mem[ATTR + cell(x, y)]
                if not self.nodots and not dot(mem, x, y):
                    self.fail('the original does not light a dot the sprite has', ('%04X' % f.pic, x, y))
                if f.part:
                    ink = a & 7
                    if self.made_up:                        # no room of its own: the fixed colours themselves
                        grid = self.patch.prof['parts'].get('%04X:left' % f.pic if f.x < 96 and '%04X:left' % f.pic in self.patch.prof['parts'] else '%04X' % f.pic)
                        ink = int(grid[y - f.y][x - f.x])
                    got = int(have[y, x]) >> 8
                    want[y, x] = 256 * (cw.OWN + ink) + cw.NORMAL[ink] if not f.c else 256 * cw.BODY + cw.NORMAL[f.c]
                    c['part dots compared with the original\'s ink'] += 1
                    c['part dots of a colour other than the original\'s'] += int(int(have[y, x]) != int(want[y, x]) and got != 0)
                else:
                    col = (cw.GREEN if f.frog else cw.WHITE) if f.kind == 'knight' else cw.NORMAL[f.c]
                    want[y, x] = 256 * cw.BODY + col
                    if f.kind == 'creature':
                        c['creature dots' + (' the original shows in that colour' if a & 7 == f.c else ' the original shows in another colour')] += 1
            c['sprite dots compared'] += int((want != 0).sum())
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figure is not the game\'s', (slot, f and '%04X' % f.pic, f and (f.x, f.y, f.lines, f.c), int((want != have).sum()), x, y,
                                                        hex(want[y, x]), hex(have[y, x])))
        return dots, have

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        name = NAMES[pc]
        c[name] += 1
        if self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        stop = TARGET[pc]
        for i in list(self.paint):                      # cells the game has written since are no paint any more
            if mem[ATTR + i] != self.paint[i][0]:
                del self.paint[i]
        build = bytearray(mem)
        for i, (_v, under) in self.paint.items():
            build[ATTR + i] = under
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0 = nx.real
        n = nx.count()
        err = self.patched(pc, R, bytes(build), stop)
        if not self.hit:
            mo, ro = quick_run(mem, R, pc, stop)
        else:                                   # an interrupt came inside: the original takes the same interrupt at the site
            mi, ri = bytearray(mem), list(R)
            ri[12], ri[15] = ri[12] - 2, ri[15] & 0x80 | ri[15] + 1 & 0x7F
            mi[ri[12]:ri[12] + 2] = pc.to_bytes(2, 'little')
            mi, ri = quick_run(mi, ri, cw.ISR_AT, pc)
            mo, ro = quick_run(mi, ri, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        c['T original'] += ro[25] - R[25]
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent)
        c['T most ' + name] = max(c['T most ' + name], round(spent))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if pc == PAINT and self.paint and (self.title or not (self.pend or (None, None))[1]):
            d = [v for v in d if v[0] > 1]          # A, F: the last cell the paint read, which lacks an earlier paint; dead (0xB916 LD A)
        if d:
            self.fail('registers differ', (name, d))
        # the model of this place
        before, left = self.shown, dict(self.paint)
        if pc == DRAW:
            self.pend = self.figure(R, mem)
        elif pc == PAINT:
            _slot, f = self.pend or (None, None)
            mine = f is not None and not self.title and mem[PAINT_CODE] != 0xC9
            other = bytearray(mem)                      # the same paint with another colour: which cells it writes
            other[hwaddr.ATTR_T] ^= 1
            wrote = quick_run(other, R, pc, stop)[0]
            for i in range(CELLS):
                if mo[ATTR + i] != mem[ATTR + i] or wrote[ATTR + i] != mo[ATTR + i]:
                    if mine:
                        under = self.paint.get(i, (0, mem[ATTR + i]))[1]
                        self.paint[i] = (mo[ATTR + i], under)
                        c['cells the original paints and the build leaves'] += 1
                    else:
                        self.paint.pop(i, None)
        elif pc == TITLE:
            self.title, self.shown = True, {}
        elif pc in ROOMS:
            self.title, self.shown, self.paint = False, {}, {}
        elif pc in PANELS:
            self.shown = {}
            row, col, width = (mem[S('local.var.panel.' + n)] for n in ('row', 'col', 'width'))     # the two rows the panel writes
            for i in range(width or 256):
                for k in (0, 32):
                    at = 32 * row + col + i + k
                    if row < 23:
                        self.paint.pop(at, None)
        # the build's memory against the original's
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        if pc in PANELS:                                # the rows the panel is about to write: no paint there any more
            left = dict(self.paint) | {i: left[i] for i in left if i not in self.paint}
        for i, (v, under) in (self.paint if pc == PAINT else left).items():
            if a[ATTR - RAM + i] == v:
                a[ATTR - RAM + i] = under
        lo, hi = max(0, R[12] - STACK_MAX - RAM), R[12] - RAM
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X %02X %02X' % (i + RAM, a[i], b[i]) for i in where[:6]]))
        # the sprites
        if pc == SHOWN:
            slot, f = self.pend or (None, None)
            self.pend = None
            if slot is not None:
                if self.title:
                    f = None
                dots, _have = self.sprites(slot, f, bytes(mo))
                self.shown = dict(before)
                if f is None:
                    self.shown.pop(slot, None)
                else:
                    self.shown[slot] = (f, dots, 0)
                    wanted = 'knight' if f.kind == 'knight' else 'creature'
                    self.seen.add(self.frame, ['%s %d' % (wanted, slot)], ['%s %d' % (wanted, slot)] if nx.shown_of(slot) or not dots else [])
                    c['figures'] += 1
                    c['figures: ' + ('frog' if f.frog else 'knight' if f.kind == 'knight' else 'fixed parts' if f.part else 'creature')] += 1
                    c['figures cut'] += f.lines < f.h
                    if dots and c['figures'] % 16 == 1:
                        have = {(x, y) for y, x in zip(*[v.tolist() for v in _np().nonzero((_have >> 8 == cw.BODY) | (_have >> 8 >= cw.OWN))])}
                        self.own.add(self.frame, wanted, list(have), dots)
        elif pc in ROOMS + PANELS + (TITLE,):
            if nx.count():
                self.fail('sprites on show after a room load, panel or title page', (name, nx.count()))
        elif nx.count() != n:
            self.fail('sprites changed where they should not', (name, n, nx.count()))
        c['most sprites'] = max(c['most sprites'], nx.count())
        for k, v in list(nx.c.items()):
            if v and k != 'pattern bytes':
                self.fail(k.rstrip('!'), (name, v))
        c['pattern bytes'] += nx.c['pattern bytes']
        nx.c.clear()

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


class Scene:
    """A made-up run of the game's own draws from the start state: every patched place checked, the rest the original."""

    def __init__(self, chk, inject=None, speed=0):
        from .build import rom48
        self.chk, self.speed = chk, speed
        chk.inject = inject
        self.mem = bytearray(rom48()) + bytearray(chk.patch.ram)
        R = [0x55] * 13 + [0] + [0x55] * 12 + [1, 1, 0]                     # not-address: registers that would show a change
        R += [0] * (29 - len(R))
        R[12], R[25], R[10], R[11] = STACK_AT, 0, 0x5C, 0x3A          # not-address: IY as the ROM has it, a stack
        self.R = R
        self.room()

    def hook(self, pc, R=None, mem=None):
        self.chk.step(pc, list(R or self.R), bytes(mem or self.mem), self.speed)

    def site(self, pc, call=True):
        """A patched place met on its own: the hook, then the original goes on to where the hook ends"""
        R, mem = list(self.R), bytearray(self.mem)
        self.hook(pc, R, mem)
        m2, _r = quick_run(mem, R, pc, pc + 3 if pc == KNIGHT else TARGET[pc])      # the restore itself, to its return
        self.mem[RAM:] = m2[RAM:]

    def room(self):
        self.site(ROOMS[0])
        self.mem[ATTR:ATTR + CELLS] = self.mem[CLEAN:CLEAN + CELLS] = bytes([7]) * CELLS

    def panel(self, pc, x, y):
        """The panel over the figures: its variables, the hook, then the two rows of cells it writes"""
        row, col = min(20, (y >> 3) + 1), min(24, x >> 3)
        for n, v in (('row', row), ('col', col), ('width', 6)):
            self.mem[S('local.var.panel.' + n)] = v
        self.site(pc)
        for k in (0, 32):
            self.cells(range(32 * row + col + k, 32 * row + col + k + 6), 0x45)

    def cells(self, at, value):
        for i in at:
            if 0 <= i < CELLS:
                self.mem[ATTR + i] = self.mem[CLEAN + i] = value
                self.chk.paint.pop(i, None)                     # written as a room load writes: no paint left in either
                self.chk.nx.hook[self.chk.patch.syms['OV'] + i] = 0xFF

    def draw(self, pic, x, y, idx=None, lines=None, ink=6, paint=True):
        """One draw of the game: idx None the knight, else the creature"""
        mem, chk = self.mem, self.chk
        blank = pic == BLANK
        w, h = chk.pics[pic][:2] if pic in chk.pics else (2, 16)
        ret = RETS[1 if blank else 0] if idx is None else RETS[3 if blank else 2]
        lines = h if lines is None else lines
        for k, v in (('x', x), ('y', y), ('lines', lines), ('width', w), ('ink', ink)):
            mem[V[k]] = v
        mem[V['index']] = 3 if idx is None else idx
        mem[V['picture']:V['picture'] + 2] = pic.to_bytes(2, 'little')
        mem[V['x'] + 3:V['x'] + 5] = bytes((y, x))                           # the old position: the same
        mem[hwaddr.ATTR_T] = ink
        mem[PAINT_CODE] = 0xC9 if idx is None or not ink or not paint else 0xFD        # not-address: the game's own switch of its paint
        R = list(self.R)
        sp = R[12]
        mem[sp:sp + 2] = RET_AT.to_bytes(2, 'little')
        ram_ret = bytearray(mem)
        ram_ret[sp:sp + 2] = ret.to_bytes(2, 'little')
        self.hook(DRAW, R, ram_ret)
        if not blank and (h > MOST_LINES or w > 6 or lines > h):
            # the game's buffer (7 bytes a line, up to the line table) cannot compose it: the hooks alone, no dots to compare
            chk.nodots = True
            self.hook(SHOWN, R, ram_ret)
            chk.nodots = False
            return
        stops = [(BODY_AT, None)] + ([(PAINT, TARGET[PAINT])] if lines >= 3 else []) + [(SHOWN, TARGET[SHOWN])]
        m2, r2 = quick_run(ram_ret, R, DRAW, BODY_AT)
        at = BODY_AT
        for pc, end in stops[1:]:
            m2, r2 = quick_run(m2, r2, at, pc)
            chk.step(pc, list(r2), bytes(m2), self.speed)
            m2, r2 = quick_run(m2, r2, pc, end)
            at = end
        keep = bytes(mem[sp - STACK_MAX:sp])
        mem[RAM:] = m2[RAM:]
        mem[sp - STACK_MAX:sp] = keep


def unit_tests(patch, states=(), enough=None):
    """Every picture of the two tables at the screen's edges through the game's own draw, the lines cut, solid cells, colours, the
    title, unknown pictures, the paint with the collision read, the knight's restore, panels, rooms, interrupts inside a hook."""
    chk = Checker(patch)
    chk.made_up = True
    pics = sorted(chk.pics)
    knights = [a for a in pics if chk.pics[a][2][0][0] == 'k']
    creatures = [a for a in pics if chk.pics[a][2][0][0] == 'c']

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough

    def places(a):
        w, h = chk.pics[a][:2]
        return ((0, 0), (256 - 8 * w, 192 - h), (3, 192 - h), (251 - 8 * w, 0), (101, 61))
    n = 0
    try:
        sample = enough is not None
        for i, a in enumerate(pics):
            if full():
                break
            if sample and i % 5 and a not in chk.parts and a not in chk.frogs:
                continue
            w, h = chk.pics[a][:2]
            idx = None if a in knights else i % 3
            sc = Scene(chk, speed=i % 4)
            for k, (x, y) in enumerate(places(a)):
                sc.draw(a, x, y, idx, ink=(i + k) % 8 if a not in chk.parts else (0, 0, 2, 0, 5)[k])
                n += 1
            sc.draw(BLANK, 101, 61, idx)
            if i % 4 == 0 or a in chk.frogs:                 # the lines cut
                for lines in (1, 2, 3, h // 2 + 1, h - 1, h + 8 if h < 184 else h):
                    if lines > 0:
                        sc.draw(a, 77, 90, idx, lines=lines, ink=4)
                sc.draw(a, 77, 90, idx, ink=4)
            if i % 3 == 0 or a in chk.parts:                 # solid cells over part of the box, then away again
                x, y = 93, 80
                sc.cells([cell(x + 8 * w - 4, y + h - 2), cell(x + 2, y + 2)], 0x3F)
                sc.cells([cell(x + 8 * w // 2, y + h // 2)], 0x00)
                sc.draw(a, x, y, idx, ink=5 if a not in chk.parts else 0)
                sc.draw(a, x, y, idx, ink=5 if a not in chk.parts else 0)
                sc.cells([cell(x + 8 * w - 4, y + h - 2), cell(x + 2, y + 2), cell(x + 8 * w // 2, y + h // 2)], 7)
                sc.draw(a, x, y, idx, ink=5 if a not in chk.parts else 0)
        for a in sorted(chk.parts):                          # the fixed parts at both places of the holder
            sc = Scene(chk)
            for x, y in ((72, 120), (120, 88), (64, 48), (184, 104)):
                for ink in (0, 2):
                    sc.cells(range(cell(x, y) - 33, cell(x, y)), 7)
                    sc.draw(a, x, y, 0, ink=ink)
        # three creatures and the knight together, the paint, the collision read through water, the restore, the panel
        kn = knights[:36]
        for k in range(0, 40 if not sample else 8):
            sc = Scene(chk, speed=k % 4)
            x, y = 40 + 8 * (k % 9), 40 + 7 * (k % 11)
            sc.cells(range(CELLS - 32, CELLS), 0x49)         # water
            sc.cells([cell(x, y) + 33], 0x40)
            sc.cells([cell(x, y) + 2], 0x47)
            for j in range(3):
                sc.draw(creatures[(5 * k + j) % len(creatures)], min(200, x + 9 * j), y if k % 3 else 150, j, ink=2 + (k + j) % 6)
            sc.draw(kn[k % len(kn)], x, y if k % 3 else 160, None)
            for dx, dy in ((0, 0), (1, 1), (-3, 2), (5, -4), (8, 8)):
                sc.mem[V['x']], sc.mem[V['y']] = x + dx & 255, (y if k % 3 else 160) + dy & 255
                sc.mem[V['picture']], sc.mem[V['x'] + 3] = 3 + k % 3, 2 + k % 2      # the read's rows and columns
                sc.site(COLL)
            sc.mem[V['x']], sc.mem[V['y']] = x, y
            sc.mem[V['lines']], sc.mem[V['width']] = 24 if k % 2 else 40, 2
            sc.site(KNIGHT)
            sc.mem[V['picture']], sc.mem[V['x'] + 3] = 4, 2
            sc.site(COLL)
            sc.draw(creatures[k % len(creatures)], x, y, 1, ink=3)
            sc.panel(PANELS[k % 2], x, y)
            sc.draw(creatures[k % len(creatures)], x, y, 1, ink=3)
            sc.site(ROOMS[1 + k % 2])
            sc.draw(creatures[k % len(creatures)], x, y, 2, ink=3)
            sc.site(TITLE)
            sc.draw(creatures[k % len(creatures)], x, y, 2, ink=4)        # title: no sprite, the game paints
            sc.draw(kn[1], x, y, None)
        sc = Scene(chk)
        sc.draw(creatures[3], 50, 50, 0, ink=6)
        sc.draw(creatures[3] + 1, 50, 50, 0, ink=6)          # an unknown picture: sprite off, the game's paint
        sc.draw(creatures[3], 50, 50, 0, ink=0)              # no colour byte, no fixed colours
        sc.draw(creatures[4], 60, 60, 1, ink=3)
        sc.draw(BLANK, 60, 60, 1)
        sc.mem[V['index']] = 0
        sc.draw(creatures[5], 60, 60, 3, ink=3)              # a fourth creature: no slot
        for k in range(0, 900, 13 if not sample else 71):     # an interrupt at the k-th instruction of every hook
            if full():
                break
            sc = Scene(chk, inject=k)
            sc.draw(creatures[7], 70, 70, 0, ink=5)
            sc.draw(knights[2], 66, 72, None)
            sc.mem[V['picture']], sc.mem[V['x'] + 3] = 4, 2
            sc.site(COLL)
            sc.site(KNIGHT)
            sc.panel(PANELS[0], 70, 70)
            sc.site(TITLE)
            chk.inject = None
    except (IndexError, ValueError, KeyError, OverflowError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = chk.c['draws']
    for k in ('interrupts inside a hook', 'most sprites', 'collision reads', 'figures', 'figures cut', 'dots hidden by a solid cell', 'sprite dots compared'):
        u[k] = chk.c[k]
    u['pictures'] = len(pics)
    return u


def negatives(y):
    """(name, Patch arguments) of every broken build"""
    n3 = b'\0\0\0'
    return (('nothing is kept of a draw', dict(poke={'neg_draw': n3})),
            ('the figure does not go on show', dict(poke={'neg_show': n3})),
            ('the paint goes to the screen', dict(poke={'neg_paint': b'\x21\x00\x58'})),
            ('the collision read lacks the paint', dict(poke={'neg_coll': b'\0'})),
            ('the knight\'s restore leaves the copy', dict(poke={'neg_knight': n3})),
            ('sprites stay on over a panel', dict(poke={'neg_panel': n3})),
            ('sprites stay on in a new room', dict(poke={'neg_room': n3})),
            ('sprites on the title page', dict(poke={'neg_title': n3})),
            ('a figure taken off stays', dict(poke={('neg_off', 3): b'\0\0\0\0'})),
            ('the frog is white', dict(poke={'neg_frog': b'\x18'})),
            ('every creature in one colour', dict(poke={'neg_ink': b'\xe6\x01'})),
            ('the holder not mirrored', dict(poke={'neg_mirror': n3})),
            ('solid cells do not hide', dict(poke={'neg_mask': b'\0\0\0\0'})),
            ('a sinking figure is not cut', dict(poke={'neg_cut': b'\0\0'})),
            ('a cut picture is taken for a whole one', dict(poke={'neg_cutf': b'\x3e\x00'})),
            ('the knight\'s table left out', dict(art={'knight_table': False})),
            ('paper parts filled black', dict(art={'filled': (0xA036, 0xA068, 0x9832, 0x9874)})),
            ('set pieces in one colour', dict(art={'mono_parts': True})),
            ('an interrupt in a hook loses its R', dict(poke={cw.ISR_AT: 'isr'})),
            ('a hook loses IX', dict(poke={'ix': None})),
            ('R off by one at the draw', dict(poke={'r': None})),
            *(('no hook: %s' % n, dict(unhook=(a,))) for a, n in ((DRAW, 'the draw'), (PAINT, 'the paint'), (SHOWN, 'the show'),
                                                               (KNIGHT, 'the restore'), (COLL, 'the collision read'))))


def negative_patches(z80):
    from . import z80tonex as zt
    prof = cw.load_profile()
    y = {k: int(v, 16) for k, v in prof['hooks']['syms'].items()}
    code = bytes.fromhex(prof['hooks']['code'])
    out = []
    for n, k in negatives(y):
        k = dict(k)
        poke = dict(k.get('poke', {}))
        if poke.get(cw.ISR_AT) == 'isr':
            poke = {cw.ISR_AT: b'\xc3' + y['isr'].to_bytes(2, 'little')}
        if 'ix' in poke:                     # the POP IX behind the show hook's POP IY: POP HL instead
            at = code.index(b'\xfd\xe1\xdd\xe1', y['neg_show'] - 12) + 2
            poke = {at: b'\xe1\x00'}
        if 'r' in poke:
            at = code.index(b'\x3e', y['neg_draw'] + 3)
            poke = {at + 1: bytes([(code[at + 1] + 1) & 127])}
        if poke:
            k['poke'] = poke
        p = cw.Patch(**k)
        p.apply(zt.Z80Snapshot(z80))
        out.append((n, p))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('colour cells at every patched place: the build\'s screen against the original\'s without the cells the original\'s own paint '
              'changed round a figure')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own dots stay; knight, creatures and set pieces as ready-made sprites over them)' % cw.GAME)
    ok, patch = cw.build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.records), len(patch.art.patterns)))
    from . import figoutline
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['shows'] or not c['figures: knight'] or not c['figures: creature']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d draws, %d pictures, %d collision reads, %d interrupts inside a hook -> %s' % (
            u['unit cases'], u['pictures'], u['collision reads'], u['interrupts inside a hook'],
            'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d figures (%s), %d cut; %d sprite dots; most sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values())), c['figures'],
            ', '.join('%s %d' % (k[9:], c[k]) for k in sorted(c) if k.startswith('figures: ')), c['figures cut'], c['sprite dots compared'],
            c['most sprites'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            %s' % '; '.join('%s %d' % (k, c[k]) for k in (
            'cells the original paints and the build leaves', 'dots hidden by a solid cell', 'part dots compared with the original\'s ink',
            'part dots of a colour other than the original\'s', 'creature dots the original shows in that colour',
            'creature dots the original shows in another colour', 'draws of no slot', 'draws of an unknown picture',
            'draws with too few or too many lines', 'draws left to the game (no colour byte, no fixed colours)', 'removals')))
        say('            T of the hooks at 28 MHz as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in dict.fromkeys(NAMES.values()) if c[k]), c['stack, most bytes']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['visible cells checked'], 0, c['cells the original paints and the build leaves']]
            vis[0] = sum(c[k] for k in dict.fromkeys(NAMES.values())) * CELLS
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells %d; with a figure\'s colour %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
