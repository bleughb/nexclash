"""The proof of nexclash/shadow_warriors.py: beside the replay of the original the hooks run on a model of the Next, at every figure and every copy.
The picture the build shows (the scenery without figures + the sprite layer) must be the original's, dot for dot, and nothing of the game's memory may change."""
import collections

from . import hooklib, rzx, shadow_warriors as G
from .sk import rw_simulator

PC, SP, TT = 24, 12, 25
S, PAGE = G.S, G.PAGE
PLOT, COPY, MAP, LOAD, ROW = S('plotter.entry'), S('copier.entry'), S('map.cells'), S('local.round.load'), S('local.copy.row')
MAPPED = MAP + 0x41                     # not-address: the RET of the map routine: the table is made, no figure in it
VIEW_W, VIEW_H = 27, 14                 # cells
STOP = 0x0038                           # not-address: where a hook's end is caught
INKS = [0, 5, 0x140, 0x145, 0x28, 0x2D, 0x168, 0x16D, 0, 7, 0x1C0, 0x1CF, 0x38, 0x3F, 0x1F8, 0x1FF]           # not-address: 9-bit colours


def _np():
    import numpy
    return numpy


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the sprites' palette and the patterns by halves"""

    def __init__(self, sim, patch, rom, **k):
        self.lib = {2 * b + i: bytearray(d[PAGE * i:PAGE * (i + 1)]) for b, d in patch.extra_banks.items() for i in (0, 1)}
        self.rom, self.slots = rom, {0: 0xFF, 1: 0xFF}
        self.colour, self.at, self.half = [0] * 256, 0, None
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = mem[at:at + PAGE]
        if old != 0xFF:
            self.lib[old][:] = now
        elif bytes(now) != self.rom[at:at + PAGE]:
            self.c['the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):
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
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def read_port(self, regs, port):
        return getattr(self, 'pad', 0) if port & 255 == 0x1F else hooklib.NextModel.read_port(self, regs, port)

    def layer(self):
        """The view's 112 x 216 dots: 9-bit colours of the sprites, -1 where none is"""
        np = _np()
        area = np.full((192 + 64, 320 + 32), -1, np.int32)
        if not self.nr.get(0x15, 0) & 1:
            return area[112:224, 48:264]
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
        return area[112:224, 48:264]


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


class Checker:
    def __init__(self, patch, collect=0):
        self.patch, self.c, self.ex, self.collect, self.states = patch, collections.Counter(), {}, collect, []
        self.rom = patch.altrom_low[1] + patch.page
        self.sim = rw_simulator()(bytearray(self.rom + bytes(0xC000)), {}, config={'int_active': 0})
        self.mem = self.sim.memory
        self.next = Next(self.sim, patch, self.rom, t_line=228, lines=311)
        self.wait = patch.syms['hlib_pace_wait']
        self.clean, self.plots, self.targets, self.most = None, 0, [], collections.Counter()
        self.skip_wait, self.waits = True, []

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if self.c[k + '!'] <= 5:
            self.ex.setdefault(k, []).append(info)

    def run(self, pc, regs, mem, stops, limit=400000):
        """The build's code from pc on the game's memory -> its registers and where it stopped"""
        m, sim, R = self.mem, self.sim, self.sim.registers
        m[0x4000:] = mem
        for i in range(26):
            R[i] = regs[i]
        R[PC] = pc
        ops, n, wait = sim.opcodes, 0, self.wait
        self.next.t_last = R[TT]
        while True:
            p = R[PC]
            if p == wait and self.skip_wait and self.next.slots[0] == G.HOOK_PAGE:         # the wait itself: noted and left out
                self.waits.append(R[6] << 8 | R[7])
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
        self.c['most instructions'] = max(self.c['most instructions'], n)
        return R

    def same(self, what, mem, sp):
        """Nothing of the game's memory is changed but the stack's dead bytes"""
        if self.next.slots != {0: 0xFF, 1: 0xFF}:
            self.fail(what + ': a page is left in slot 0 or 1', dict(self.next.slots))
        if self.next.nr[7]:
            self.fail(what + ': the speed is not given back', self.next.nr[7])
        now = self.mem[0x4000:]
        if now != mem:
            bad = [a + 0x4000 for a in range(len(mem)) if now[a] != mem[a] and not sp - 8 <= a + 0x4000 < sp]
            if bad:
                self.fail(what + ': the game\'s memory changed', [hex(a) for a in bad[:6]])


def verify(patch, rzx_path, stop=None, collect=0, progress=None, first=0):
    """first: the frame from which pictures are compared (the hooks run from the round's load before it on)"""
    k = Checker(patch, collect)
    y, c = patch.syms, k.c
    fr = [0]
    back = PLOT + (0xF4CB - 0xF3E6)     # not-address: the plotter's own RET; a hook that hands over jumps to PLOT + 4
    sig = {PLOT: G.T.expected('plotter.entry')[:3], COPY: G.T.expected('copier.entry')[:3], MAPPED: b'\xc9\xe5\xc5', LOAD: G.T.expected('local.round.load')[:3]}
    np = _np()
    rev = S('local.mirror.table') + 0x90
    k.on = first == 0

    def on(pc, sim):
        m, r = sim.memory, sim.registers
        if bytes(m[pc + i] for i in range(3)) != sig[pc]:
            return
        if m[rev] == 0x33:                              # the original's wrong byte put right: then its picture is the build's
            m[rev] = 0x09
        if pc == LOAD:
            k.on = k.on or fr[0] >= first - 3000
            if k.on:
                ram = bytearray(m[a] for a in range(0x4000, 0x10000))
                regs = list(r)
                R = k.run(y['t_load'], regs, ram, {G.S('local.round.load') + 3, m[r[SP]] | m[r[SP] + 1] << 8})
                k.same('load', ram, r[SP])
                c['load'] += 1
            return
        if not k.on:
            return
        if not c['load'] and not c['load at the start']:        # a recording that begins behind the load: the build has been through it
            ram = bytearray(m[a] for a in range(0x4000, 0x10000))
            ram[r[SP] - 2 - 0x4000:r[SP] - 0x4000] = STOP.to_bytes(2, 'little')
            k.run(y['t_load'], [v if i != SP else r[SP] - 2 for i, v in enumerate(r)], ram, {STOP})
            c['load at the start'] += 1
        if pc == MAPPED:
            k.clean = view(bytes(m[a] for a in range(0x10000)))
            k.plots = 0
            return
        ram = bytearray(m[a] for a in range(0x4000, 0x10000))
        if pc == PLOT:
            k.plots += 1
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
            at = sp - 2 - 0x4000
            ram[at:at + 2] = STOP.to_bytes(2, 'little')
            n = k.next.lib[G.HOOK_PAGE][y['v_n']]
            before = dict(k.next.c)
            R = k.run(y['t_row'], regs, ram, {STOP})
            new = k.next.c['patterns'] - before.get('patterns', 0)
            k.most['sprites'], k.most['patterns'] = max(k.most['sprites'], n), max(k.most['patterns'], new)
            if R[SP] != sp or (R[8], R[9]) != (0xC8, 0xEC) or R[4] << 8 | R[5] != (m[0xC8EC] | m[0xC8ED] << 8) or list(R[16:24]) != list(regs[16:24]):
                k.fail('copy: registers', fr[0])
            k.same('copy', ram, sp)
            c['copy'] += 1
            if k.clean is not None and fr[0] >= first:
                lay = k.next.layer()
                got, want = np.where(lay >= 0, lay, k.clean), view(bytes(m[a] for a in range(0x10000)))
                bad = int((got != want).sum())
                c['pictures compared'] += 1
                c['dots compared'] += got.size
                c['sprite dots'] += int((lay >= 0).sum())
                if bad:
                    ys, xs = np.nonzero(got != want)
                    k.fail('a picture differs', fr[0], bad, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), k.plots)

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
    verify.last = k
    return (c, k.ex, k.states) if collect else (c, k.ex)
