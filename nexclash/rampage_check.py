"""Rampage: the verify of nexclash/rampage.py. At every patched place the original and the patched code run from the same recorded state:
registers (R left out: the game has no LD A,R, a run that finds one fails), memory, the speed, the pages. Behind every copy the sprite
layer is compared dot for dot with the figures the ORIGINAL's plotter was given since its buffer was last clean: their dots come from
the original's own plotter, run over an empty and over a full buffer, never from the build's lists, planes or patterns."""
import collections
import json
import os

from . import hooklib, hwaddr, lookcheck, rampage as G, runchecks, spritecheck, visiblecheck

RAM, PAGE, PAT = G.RAM, G.PAGE, G.PAT
BACK, BACK_END = G.S('local.back'), G.S('local.back') + 6144            # not-address: the bytes of a screen's picture
NAMES = {a: n for a, _e, _o, n in G.HOOKS}
PCS = tuple(NAMES)
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
MARGIN = 64                     # not-address: dots of room round the screen in the wanted picture
MONSTERS = G.KINDS[:3]
UNIT_EX = {}


def _np():
    import numpy
    return numpy


def quick_run(mem, R, start, stop):
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def signed(v):
    return v - 256 if v > 127 else v


class Next(hooklib.NextModel):
    """hooklib's Next with slots 6 and 7 and the sprites' palette."""

    def __init__(self, sim, patch, **k):
        self.lib = {n: bytearray(p) for n, p in patch.pages.items()}
        self.slots, self.colour, self.at, self.loads = {6: 0, 7: 1}, [0] * 256, 0, 0
        self.clip, self.clip_i, self.game = [0, 255, 0, 191], 0, {}
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old in (0, 1):
            self.game[old] = now
        elif old == G.HOOK_PAGE:
            self.lib[old][:] = now
        elif now != self.lib[old]:
            self.c['a page of the pictures was written!'] += 1
        if v in (0, 1) and v != s - 6:
            self.c['a wrong page of the game!'] += 1
        mem[at:at + PAGE] = self.game[v] if v in (0, 1) else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x56, 0x57):                 # not-address: slots 6 and 7
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255
        elif reg == 0x1C and v & 2:             # not-address: NextReg number
            self.clip_i = 0
        elif reg == 0x19:                       # not-address: NextReg number
            self.clip[self.clip_i] = v
            self.clip_i = self.clip_i + 1 & 3

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            self.loads += self.pidx % PAT == 0
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, first colour, mirrored)] of those on show, later in front"""
        out = []
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x06:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0, a[2] >> 3 & 1))
        return out

    def dots(self, place, mirrored=0):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
        return d[:, ::-1] if mirrored else d


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (192 x 256) at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(192, y + h), max(0, x), min(256, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.rom = bytes(rom48())
        rom = bytearray(self.rom)
        rom[patch.syms['ROM_ORG']:patch.syms['ROM_ORG'] + len(patch.rom_code)] = patch.rom_code
        self.patch, self.speed = patch, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = rom
        self.build_rom = bytes(rom)
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST)
        self.kinds = dict(patch.prof['pictures'])
        self.stores = [s for s in patch.sites if len(s[1]) == 1]
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.shapes, self.looks, self.passes, self.cost = {}, {}, [], [0, 0]
        if b'\xED\x5F' in patch.ram:
            self.c['the game reads R!'] += 1
        self.reset()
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
        if self.nx.clip != [0, 255, 0, 191]:
            self.fail('the clip window', (self.nx.clip,))

    def reset(self):
        """The list as the build stores it, no figure known, no sprite on"""
        self.list = bytes(G.FIRST.to_bytes(2, 'little')) + bytes(254)
        self.nx.lib[G.HOOK_PAGE][:] = self.patch.pages[G.HOOK_PAGE]
        for a in self.nx.attrs:
            a[3] = 0
        self.figs = []

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it"""
        sim = self.sim
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        m[G.LIST:G.LIST + 256] = self.list
        r[:] = R
        self.nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        while n < 100000:                      # not-address: instruction budget
            ops[m[r[24]]]()
            n += 1
            if self.nx.slots[7] == 1:
                low = min(low, r[12])
            if r[24] == stop and r[12] == R[12]:
                self.depth = R[12] - low
                self.list = bytes(m[G.LIST:G.LIST + 256])
                return None
        return 'the patched code did not come back'

    # ---- the original's figures
    def shape(self, mem, n, turned):
        """Picture n as the original's plotter leaves it over an empty and a full buffer -> (body, ink)"""
        if (n, turned) not in self.shapes:
            np, got = _np(), []
            for fill in (0, 255):
                m = bytearray(mem)
                m[BACK:BACK_END] = bytes([fill]) * 6144         # not-address: as above
                m[G.S('local.var.turn')] = 0
                sp = 0x5EF0                                     # not-address: where the game's stack is
                m[sp:sp + 2] = b'\x00\x60'
                R = [0] * 29
                R[0], R[2], R[3], R[12], R[27] = n, 8, 10, sp, 1
                two, _r = quick_run(m, R, G.FLIP if turned else G.PLOT, 0x6000)         # not-address: the return address above
                rows = np.frombuffer(bytes(two[BACK:BACK_END]), np.uint8)
                order = [(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)]
                bits = np.unpackbits(np.stack([rows[o:o + 32] for o in order]), axis=1).astype(bool)
                got.append(bits)
            w, h = mem[G.TABLE + 4 * (n - 1)], mem[G.TABLE + 4 * (n - 1) + 1]
            ink, clear = got[0], ~got[1]
            z = slice(64, 64 + 8 * h), slice(80, 80 + 8 * w)
            if (ink | clear).sum() != (ink | clear)[z].sum():
                raise ValueError('picture %d draws outside its box' % n)
            self.shapes[n, turned] = (ink | clear)[z], ink[z]
        return self.shapes[n, turned]

    def groups(self):
        """The figures of the pass: a monster is every picture of one kind drawn one after the other"""
        out = []
        for n, turned, c, r in self.figs:
            kind = self.kinds.get(n)
            if kind is None:
                self.c['unlisted picture %d' % n] += 1
            elif kind in MONSTERS and out and out[-1][0] == kind:
                out[-1][1].append((n, turned, c, r))
            else:
                out.append((kind, [(n, turned, c, r)]))
        return out

    def wanted(self, mem, kind, parts):
        """A figure's colours (256 + byte; 0 = none), its body, the original's ink: arrays and where they stand"""
        np = _np()
        x0, y0 = min(p[2] for p in parts), min(p[3] for p in parts)
        key = tuple((n, t, c - x0, r - y0) for n, t, c, r in parts)
        bar = kind in G.BAR_KINDS and parts[0][3] == 1 and tuple(G.bar_of(x0 + i) for i in range(2))
        got = self.looks.get((key, bar))
        if got is None:
            body, ink = np.zeros((160, 160), bool), np.zeros((160, 160), bool)         # not-address: room for the largest group
            for n, t, c, r in key:
                b, i = self.shape(mem, n, t)
                z = slice(8 * r + 8, 8 * r + 8 + b.shape[0]), slice(8 * c + 8, 8 * c + 8 + b.shape[1])
                body[z] |= b
                ink[z] = np.where(b, i, ink[z])

            def beside(q):
                return np.roll(q, 1, 0) | np.roll(q, -1, 0) | np.roll(q, 1, 1) | np.roll(q, -1, 1)
            out = np.zeros(body.shape, np.uint16)
            colour = 256 + G.COLOUR[kind]
            if kind in G.PLAIN_KINDS:
                out[body] = colour
                out[ink] = 256
            else:
                rim = body & ~ink & beside(~body)
                gone = rim & beside(ink)
                keep = body & ~gone
                out[keep & ~ink] = colour
                out[keep & ink] = 256 + G.SHADE[G.COLOUR[kind]]
                out[(ink & beside(~body | gone)) | (rim & ~gone)] = 256
            for i, b in enumerate(bar or ()):
                if b:
                    z = slice(None), slice(8 + 8 * i, 16 + 8 * i)
                    out[z] = np.where(body[z], 256 + G.FREE[G.BAR[b - 1] - 4], 0)
            got = self.looks[key, bar] = out, body, ink
        return got, 8 * x0 - 8, 8 * y0 - 8

    def compare(self, mem):
        np, c, nx = _np(), self.c, self.nx
        want, have = np.zeros((192, 256), np.uint16), np.zeros((192, 256), np.uint16)
        shown, figs = nx.sprites(), self.groups()
        look = c['copies'] % 16 == 1
        cover = []
        for k, (kind, parts) in enumerate(figs):
            (out, body, ink), x, y = self.wanted(mem, kind, parts)
            lay(want, out, x, y)
            one = np.zeros((192, 256), np.uint16)
            lay(one, out, x, y)
            cover.append((kind, one, body, ink, x, y))
        spr = []
        for x, y, place, first, mir in shown:
            d = nx.dots(place, mir)
            pic = np.array([0] + [256 + nx.colour[first + e] for e in range(1, 16)], np.uint16)[d]
            lay(have, pic, x, y)
            spr.append((x, y, first, pic))
        c['sprite layers compared'] += 1
        c['sprite dots compared'] += int((want != 0).sum())
        lines = np.zeros(256, np.int32)
        for _x, y, *_r in shown:
            lines[max(y, 0):y + 16] += 1
        for k, v in (('most sprites', len(shown)), ('most sprites on a line', int(lines.max())), ('most patterns on show', len({s[2] for s in shown})),
                     ('most figures', len(self.figs))):
            c[k] = max(c[k], v)
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (int((want != have).sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x]), self.figs[:6]))
        # every figure that shows a dot has sprites of its kind there
        need, got = [], []
        for k, (kind, one, body, ink, x, y) in enumerate(cover):
            if not one.any():
                continue
            need.append(k)
            first = G.KINDS.index(kind) << 4
            mine = np.zeros((192, 256), np.uint16)
            for sx, sy, f, pic in spr:
                if f == first:
                    lay(mine, pic, sx, sy)
            if ((mine != 0) & (one != 0)).any():
                got.append(k)
            if look and sum(q[0] == kind for q in cover) == 1:
                area, lit = np.zeros((192, 256), np.uint8), np.zeros((192, 256), np.uint8)
                lay(area, body.astype(np.uint8), x, y)
                lay(lit, ink.astype(np.uint8), x, y)
                self.own.add(self.frame, kind, *(list(zip(*(v.tolist() for v in np.nonzero(q)))) for q in (mine, lit, area)))
        self.seen.add(self.frame, need, got)
        self.passes.append((self.frame, self.cost[0], self.cost[1], len(self.figs), len(shown), nx.loads - self.loads0))
        self.cost = [0, 0]

    def plotter(self, pc, R, mem):
        """The whole draw: with the stores made loads the same registers and time, the buffer as it was, all other memory alike"""
        sp = R[12]
        back = mem[sp] | mem[sp + 1] << 8
        two = bytearray(mem)
        for a, _old, new in self.stores:
            two[a] = new[0]
        m1, r1 = quick_run(mem, R, pc, back)
        m2, r2 = quick_run(two, R, pc, back)
        self.c['draws'] += 1
        d = [(i, r1[i], r2[i]) for i in hooklib.CMP_R + [25] if r1[i] != r2[i]]
        if d:
            self.fail('the plotter leaves other registers', (d,))
        a, b = bytearray(m1[RAM:]), bytearray(m2[RAM:])
        if b[BACK - RAM:BACK_END - RAM] != mem[BACK:BACK_END]:
            self.fail('the plotter still writes the buffer', (R[0],))
        self.c['draws that would show'] += a[BACK - RAM:BACK_END - RAM] != mem[BACK:BACK_END]
        a[BACK - RAM:BACK_END - RAM] = b[BACK - RAM:BACK_END - RAM]
        for x, _old, _new in self.stores:
            a[x - RAM] = b[x - RAM]
        if a != b:
            self.fail('the plotter\'s memory differs', (['%04X' % (i + RAM) for i in range(len(a)) if a[i] != b[i]][:6],))

    def on_pc(self, pc, sim):
        m = sim.memory
        mem = self.rom + bytes(m[RAM:]) if isinstance(m, bytearray) else self.rom + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])
        self.step(pc, list(sim.registers), mem)

    def step(self, pc, R, mem, speed=None):
        nx, c, name = self.nx, self.c, NAMES[pc]
        c[name] += 1
        if any(mem[G.LIST:G.LIST + 256]):
            self.fail('the game uses the list\'s memory')
        if self.collect and self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        if pc in (G.PLOT, G.FLIP):
            t = 1 if pc == G.FLIP else mem[G.S('local.var.turn')] & 1
            self.figs.append((R[0], t, signed(R[3]) + (t if pc == G.PLOT else 0), signed(R[2])))
            self.plotter(pc, R, mem)
        elif pc != G.COPY:
            self.figs = []
        was, stop = nx.nr[7] & 3, pc + 3
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0, self.loads0 = nx.real, nx.loads
        mo, ro = quick_run(mem, R, pc, stop)
        err = self.patched(pc, R, mem, stop)
        if err:
            nx.slot_to(6, 0)
            nx.slot_to(7, 1)
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent, theirs = nx.now() - t0, ro[25] - R[25]
        c['T original'] += theirs
        c['T build'] += round(spent)
        self.cost[pc == G.COPY] += spent - theirs
        c['T most ' + name] = max(c['T most ' + name], round(spent - theirs))
        c['most patterns loaded at once'] = max(c['most patterns loaded at once'], nx.loads - self.loads0)
        c['patterns loaded'] += nx.loads - self.loads0
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {6: 0, 7: 1}:
            self.fail('the game\'s pages not back', (name, dict(nx.slots)))
            nx.slot_to(6, 0)
            nx.slot_to(7, 1)
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in G.CMP if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        for x, _old, new in self.patch.sites:
            b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
        for lo, hi in ((R[12] - STACK_MAX, R[12]), (G.LIST, G.LIST + 256)):
            a[lo - RAM:hi - RAM] = b[lo - RAM:hi - RAM]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        if bytes(m[:RAM]) != self.build_rom:
            self.fail('the ROM was written', (name,))
            m[:RAM] = self.build_rom
        if pc == G.COPY:
            self.compare(mem)
        elif pc == G.START:
            c['sprites left after a clear'] += len(nx.sprites())
            if nx.sprites():
                self.fail('sprites left after a clear', (name, len(nx.sprites())))
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(_sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    G.verify.last = verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

class Scene:
    """Made-up passes on the start state"""

    def __init__(self, chk):
        self.chk = chk
        self.m = bytearray(chk.rom) + bytearray(chk.patch.ram)
        self.sp = 0x5EF0            # not-address: where the game's stack is
        self.m[self.sp:self.sp + 2] = b'\x00\x60'       # not-address: made-up caller of the case

    def go(self, pc, a=0, b=0, c=0, speed=None):
        R = [0x41 + 3 * i for i in range(29)]           # each register its own value
        R[0], R[2], R[3], R[12], R[14], R[15], R[24], R[25] = a, b & 255, c & 255, self.sp, 0x3F, 0x22, pc, 0       # not-address: I, R
        R[26], R[27], R[28] = 1, 1, 0
        self.chk.step(pc, R, bytes(self.m), speed)

    def draw(self, n, c, r, turned=0, by=None, speed=None):
        by = by or (G.PLOT if (n + c) % 4 > 1 else G.FLIP)
        if not turned:
            by = G.PLOT
        self.m[G.S('local.var.turn')] = turned if by == G.PLOT else 0
        self.go(by, n, r, c - (turned if by == G.PLOT else 0), speed)

    def show(self, speed=None):
        self.go(G.COPY, speed=speed)
        self.go(G.RESTORE, speed=speed)


def unit_tests(patch, states=(), enough=None):
    """Every picture and every group, both ways round, at every edge and in the middle, in front of the bars at every column, more draws than the
    list holds, the clears, four speeds. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    try:
        for pc, R, mem in states:                       # the recording's own calls first
            if pc in (G.PLOT, G.FLIP):
                chk.step(pc, R, mem)
        chk.reset()
        sc = Scene(chk)
        for s in range(4):
            sc.go(G.STORY, speed=s)
            sc.draw(5, 10, 10, 0, speed=s)
            sc.draw(65, 10, 14, 1, G.PLOT, speed=s)
            sc.draw(135, 12, 12, 1, G.FLIP, speed=s)
            sc.show(speed=s)
            sc.go(G.COPY, speed=s)              # nothing drawn: the sprites go
            sc.draw(9, 3, 8, 0)
            sc.go(G.COPY)
            sc.go(G.STORY)
            sc.go(G.COPY)
            sc.draw(9, 3, 8, 0)
            sc.go(G.COPY)
            sc.draw(9, 5, 8, 0)
            sc.go(G.START, speed=s)
            sc.go(G.COPY)
            sc.go(G.RESTORE)
        kind, table = dict(patch.prof['pictures']), patch.prof['pictures']
        figs = [[(n, 0, 0)] for n, _k in table] + [[(f[0] + 64 * m, 0, 0)] + [(q[0] + 64 * m, q[1], q[2]) for q in f[1:]]        # not-address: monsters
                                                   for m in range(3) for f in patch.prof['groups']]
        wide = {n: patch.ram[G.TABLE + 4 * (n - 1) - RAM] for n in kind}
        for i, parts in enumerate(figs):
            if full():
                break
            w = wide[parts[0][0]]
            for j, (c, r) in enumerate(((12, 9), (-2, 4), (30, 6), (8, -1), (20, 21), (-w - 1, 5), (32, 5), (-1, -2), (31, 23), (5, 1))):
                for t in (0, 1):
                    for n, dx, dy in parts:
                        sc.draw(n, c + (w - wide[n] - dx if t else dx), r + dy, t, (G.PLOT, G.FLIP)[(i + j) % 2])
                    sc.show(speed=j % 4 if not i % 8 else None)
        for n in [n for n, k in table if k in G.BAR_KINDS]:
            for c in range(-2, 33):
                for t in (0, 1):
                    if full():
                        break
                    sc.draw(n, c, 1, t)
                    sc.show()
        # crowds: the pattern memory runs round, sprites run out of the screen's count, the list is full
        rank = collections.Counter()
        ids = [n for _i, n in sorted((rank.update([k]) or rank[k], n) for n, k in table)]           # two of a kind never one after the other
        ids = [n for i, n in enumerate(ids) if i % len(ids) == 0 or kind[n] != kind[ids[i - 1]]]
        for j in range(0, len(ids) - 12, 7):
            if full():
                break
            for k in range(12):
                sc.draw(ids[j + k], k * 5 % 28, k * 7 % 18, k & 1)
            sc.show()
        for k in range(63):
            sc.draw((192, 244, 53)[k % 3], k * 5 % 30, 3 + k * 7 % 18, k & 1)
        sc.show()
        if not full():
            kept = list(chk.figs)
            for k in range(70):                         # seven more than it holds: they are left out, nothing breaks
                if k == 63:
                    kept = list(chk.figs)
                sc.draw(244, k * 5 % 30, 3 + k * 7 % 18, k & 1)
            chk.figs = kept
            sc.show()
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    unit_tests.last = chk
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES.values())
    u['layers'] = chk.c['sprite layers compared']
    return u


NOP3 = b'\0\0\0'
NEGATIVES = (('a turned draw is noted as a plain one', dict(poke={'neg_turn': b'\x70'})),
             ('the second way in notes no column', dict(poke={'neg_flip': b'\0'})),
             ('the list is not emptied with the buffer', dict(poke={'neg_restore': b'\0' * 4})),
             ('the list is not emptied for a page of text', dict(poke={'neg_story': b'\0' * 4})),
             ('sprites stay on when the program starts', dict(poke={'neg_start': NOP3})),
             ('IX is lost', dict(poke={'neg_ix': b'\xe5\0'})),
             ('no groups: seams inside a monster', dict(poke={'neg_group': b'\x18'})),
             ('sprites no longer used stay', dict(poke={('neg_hide', 7): b'\xc0'})),
             ('a monster\'s colour is another', dict(poke={'palette': {1: 0x16}})),
             ('one store of the plotter is left', dict(unhook='store')),
             ('the plotter\'s first way in has no hook', dict(unhook=(G.PLOT,))),
             ('the second way in has no hook', dict(unhook=(G.FLIP,))),
             ('the copy has no hook', dict(unhook=(G.COPY,))),
             ('the restore has no hook', dict(unhook=(G.RESTORE,))),
             ('the page of text has no hook', dict(unhook=(G.STORY,))),
             ('the program\'s start has no hook', dict(unhook=(G.START,))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    out = []
    for n, k in NEGATIVES:
        if k.get('unhook') == 'store':
            k = dict(unhook=(int(G.load_profile()['stores'][0], 16),))
        out.append((n, applied(G.Patch(**k), z80)))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

SHORTEST = 4600                 # not-address: frames: play begins at 2,242
VIS_METHOD = 'figure dots in the game\'s back buffer at every draw: how many the build leaves there, the original beside it'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; every figure a sprite, its pictures made at start-up)' % G.GAME)
    ok, patch = G.build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        last = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, last.seen, declared='')
        if last.seen.without or not last.seen.figures:
            fails['figures without a sprite'] = last.seen.without
        looks = lookcheck.own(runchecks.RUN, last.own, source='screen')
        if last.own.wrong or not last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d sprite layers, every picture and group both ways at every edge -> %s' % (
            u['unit cases'], u['layers'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite layers, %d dots; most figures %d, sprites %d, on a line %d, patterns on show %d, loaded at once %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in NAMES.values()),
            c['sprite layers compared'], c['sprite dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'],
            c['most patterns on show'], c['most patterns loaded at once'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T added, 3.5 MHz: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in NAMES.values() if c[k]), c['stack, most bytes']))
        say('            unlisted pictures: %s' % (sorted(k.split()[-1] for k in c if k.startswith('unlisted picture')) or 'none'))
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
            left = c['the plotter still writes the buffer!']
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['draws'], left, c['draws that would show']).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
