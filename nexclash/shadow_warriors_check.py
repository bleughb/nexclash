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
        keys = getattr(self, 'keys', None)
        if keys and port & 1 == 0:                      # one state of the keyboard a read: {half-row address: bits down}; the last stays
            now = keys[0] if len(keys) == 1 else keys.pop(0)
            return 0xFF & ~sum(v for row, v in now.items() if not port >> 8 & (row ^ 0xFF))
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


def wraps(ram, r):
    """The view's cells a figure drawn past the table's right end reaches in the next row (37 cells a row, the view from the tenth on)"""
    x, w = ram[(r[8] << 8 | r[9]) + 6 - 0x4000], ram[(r[10] << 8 | r[11]) - 0x4000]
    return {(col - 47, row + 1) for col in range(47, x + w) for row in range(r[2], min(r[2] + r[3], VIEW_H - 1))}


class Checker:
    def __init__(self, patch, collect=0):
        self.patch, self.c, self.ex, self.collect, self.states = patch, collections.Counter(), {}, collect, []
        self.rom = patch.altrom_low[1] + patch.page
        self.sim = rw_simulator()(bytearray(self.rom + bytes(0xC000)), {}, config={'int_active': 0})
        self.mem = self.sim.memory
        self.next = Next(self.sim, patch, self.rom, t_line=228, lines=311)
        self.wait = patch.syms['hlib_pace_wait']
        self.clean, self.plots, self.targets, self.most = None, 0, [], collections.Counter()
        self.skip_wait, self.waits, self.wrapped = True, [], set()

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
            k.plots, k.wrapped = 0, set()
            return
        ram = bytearray(m[a] for a in range(0x4000, 0x10000))
        if pc == PLOT:
            k.plots += 1
            k.wrapped |= wraps(ram, r)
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
                for col, row in k.wrapped:              # what the original draws of a figure past a row's end, at the other side of the next
                    got[row * 8:row * 8 + 8, col * 8:col * 8 + 8] = want[row * 8:row * 8 + 8, col * 8:col * 8 + 8]
                c['pictures where the original wraps a figure round'] += bool(k.wrapped)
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


# ---------------------------------------------------------------------------------------------- what no recording reaches

ENTRY = PLOT - 0x8E                     # not-address: the plotter's first instruction: place and cut from the record


def cleaned(ram, regs):
    """The same moment with a table of scenery alone: the game's own map routine"""
    s = rw_simulator()(bytearray(0x4000) + bytearray(ram), {}, config={'int_active': 0})
    for i in range(26):
        s.registers[i] = regs[i]
    s.registers[PC], s.registers[TT] = MAP, 0
    while s.registers[PC] != MAPPED:
        s.opcodes[s.memory[s.registers[PC]]]()
    pool = S('local.tile.pool')
    s.memory[0xC8AC], s.memory[0xC8AD] = pool & 255, pool >> 8
    return s.memory[0x4000:]


def original(ram, regs):
    """The game's own plotter from its first instruction on -> memory"""
    s = rw_simulator()(bytearray(0x4000) + bytearray(ram), {}, config={'int_active': 0})
    for i in range(26):
        s.registers[i] = regs[i]
    s.registers[TT] = 0
    ret = s.memory[regs[SP]] | s.memory[regs[SP] + 1] << 8
    s.registers[PC], n = ENTRY, 0
    while s.registers[PC] != ret and n < 400000:
        s.opcodes[s.memory[s.registers[PC]]]()
        n += 1
    return s.memory[0x4000:]


def to_end(ram, regs, pc, ret):
    """The game's own plotter from pc to its end -> (memory, registers without the clock)"""
    s = rw_simulator()(bytearray(0x4000) + bytearray(ram), {}, config={'int_active': 0})
    for i in range(24):
        s.registers[i] = regs[i]
    s.registers[PC], s.registers[TT], s.registers[SP], n = pc, 0, regs[SP], 0
    while s.registers[PC] != ret:
        s.opcodes[s.memory[s.registers[PC]]]()
        n += 1
        if n > 400000:
            raise ValueError('the game\'s plotter does not end')
    return bytes(s.memory[0x4000:]), [v for i, v in enumerate(s.registers[:24]) if i not in (14, 15)]


def begin(patch, ram, regs):
    """A checker behind a round's load"""
    k = Checker(patch)
    sp = regs[SP] - 2
    m = bytearray(ram)
    m[sp - 0x4000:sp - 0x3FFE] = STOP.to_bytes(2, 'little')
    k.run(patch.syms['t_load'], [sp if i == SP else v for i, v in enumerate(regs)], m, {STOP})
    return k


def copy(k, ram, regs):
    sp, m = 0xC4BA + 5 * 74, bytearray(ram)             # not-address
    m[sp - 2 - 0x4000:sp - 0x4000] = STOP.to_bytes(2, 'little')
    r = list(regs)
    r[SP], r[8], r[9] = sp - 2, 0xC8, 0xEC
    k.run(k.patch.syms['t_row'], r, m, {STOP})


def pick(states, n=10):
    """n of the states: both directions in turn, every graphic once before any comes twice"""
    way, seen = ([], []), set()
    for ram, regs in states:
        key = regs[10] << 8 | regs[11], bool(ram[(regs[8] << 8 | regs[9]) + 3 - 0x4000] & 15)
        if key not in seen:
            seen.add(key)
            way[key[1]].append((ram, regs))
    return [s for pair in zip(*way) for s in pair][:n]


def unit_tests(patch, states, places=None, enough=None):
    """-> Counter; keys that end in ! are faults"""
    np, c, y, W = _np(), collections.Counter(), patch.syms, S('local.tile.pool')
    done = lambda: enough and sum(v for a, v in c.items() if a.endswith('!')) >= enough     # noqa: E731
    # figures at every edge, both ways round, against the game's own plotter
    for n, (ram, regs) in enumerate(states):
        base = cleaned(ram, regs)
        base[S('local.mirror.table') + 0x90 - 0x4000] = 9
        scene, ix = view(bytes(0x4000) + bytes(base)), regs[8] << 8 | regs[9]
        w, h = ram[(regs[10] << 8 | regs[11]) - 0x4000], ram[(regs[10] << 8 | regs[11]) + 1 - 0x4000]
        k = begin(patch, ram, regs)                     # one for all places: a pattern made for the whole figure is met again by the cut one
        for x, yy in places or ((9, 2), (10 - w // 2, 3), (11 - w, 0), (10 - w, 5), (36 - w // 2, 4), (35, 1), (20, -1), (20, -2), (21, 1 - h), (20, -h), (22, 13), (23, 14 - h // 2), (12, 13 - h)):
            if x < 0 or x + w > 47:
                continue
            m = bytearray(base)
            at = ix - 0x4000
            m[at], m[at + 1] = x & 255, yy & 255
            tab = m[at + 3] & 15
            if tab:                                     # a mirrored one's place comes from a table: its own offset taken off again
                m[at], m[at + 1] = (x - ram[at + 6] + ram[at]) & 255, (yy - ram[at + 7] + ram[at + 1]) & 255
            want = view(bytes(0x4000) + bytes(original(m, regs)))
            ret = m[regs[SP] - 0x4000] | m[regs[SP] + 1 - 0x4000] << 8
            for a, old, new in patch.sites:
                if a == PLOT:
                    m[a - 0x4000:a - 0x4000 + len(new)] = new
            R = k.run(ENTRY, regs, m, {ret, PLOT + 4})
            if R[PC] != ret:
                c['a cut figure is refused!'] += 1
            copy(k, m, regs)
            got = np.where(k.next.layer() >= 0, k.next.layer(), scene)
            c['figures at the edges'] += 1
            c['mirrored ones of them'] += bool(tab)
            if (got != want).any():
                c['a cut figure differs from the game\'s!'] += 1
                c.setdefault('first', 0)
                unit_tests.ex = (n, x, yy, w, h, bool(tab), int((got != want).sum()))
            if done():
                return c
        for a, v in k.next.c.items():
            if a.endswith('!') and 'shown pattern' not in a:
                c[a] += v
    if not c['mirrored ones of them'] or c['mirrored ones of them'] == c['figures at the edges']:
        c['the states hold figures of one direction only!'] += 1
    # the same figures again and again: the list and the new patterns run full, the game draws the rest itself, nothing is half done
    ram, regs = states[0]
    k = begin(patch, ram, regs)
    lib = k.next.lib[G.HOOK_PAGE]
    refused = taken = 0
    for turn in range(90):
        ram, regs = states[turn % len(states)]
        n, new = lib[y['v_n']], lib[y['v_new']]
        ret = ram[regs[SP] - 0x4000] | ram[regs[SP] + 1 - 0x4000] << 8
        R = k.run(y['t_plot'], regs, bytearray(ram), {ret, PLOT + 4})
        if R[PC] == PLOT + 4:
            refused += 1
            if lib[y['v_n']] != n or lib[y['v_new']] != new or R[SP] != regs[SP]:
                c['a refused figure leaves something behind!'] += 1
            if to_end(ram, R, PLOT + 4, ret) != to_end(ram, regs, PLOT, ret):   # F, D and E come back changed: the game must not mind
                c['the game draws a refused figure otherwise!'] += 1
        else:
            taken += 1
        k.same('full list', bytearray(ram), regs[SP])
        if lib[y['v_n']] > 128 or lib[y['v_new']] > 64 or lib[y['v_new']] < new:
            c['a list runs over!'] += 1
    c['figures taken'], c['figures handed to the game'] = taken, refused
    if not refused:
        c['the list never ran full!'] += 1
    copy(k, *states[0])
    if sum(1 for a in k.next.attrs if a[3] & 0x80) != k.next.lib[G.HOOK_PAGE][y['v_was']]:
        c['sprites on show: not as many as listed!'] += 1
    copy(k, *states[0])
    if any(a[3] & 0x80 for a in k.next.attrs):
        c['a pass without figures leaves sprites!'] += 1
    # the load forgets every pattern and shows no sprite
    m, r = bytearray(states[0][0]), list(states[0][1])
    r[SP] -= 2
    m[r[SP] - 0x4000:r[SP] - 0x3FFE] = STOP.to_bytes(2, 'little')
    k.run(y['t_load'], r, m, {STOP})
    lib = k.next.lib[G.HOOK_PAGE]
    if set(lib[y['SLOTOF']:y['KEYLO']]) != {255} or any(lib[y['KEYHI']:y['KEYHI'] + 128]) or k.next.nr[0x15] & 1:
        c['the load leaves something known or shown!'] += 1
    own = list(k.next.colour)
    # the eight steps of the fade
    for b in range(8, 0, -1):
        k.next.nr[0x15] = 1
        r[2], sp = b, r[SP]
        R = k.run(y['t_fade'], r, m, {S('local.view.fade') + 3})
        if R[SP] != sp or k.mem[sp] | k.mem[sp + 1] << 8 != (b << 8 | r[3]) or R[5] != b - 1 or R[6:8] != r[6:8]:
            c['fade: the site\'s own instructions!'] += 1
        seen = {k.next.colour[i] for i in range(128) if i & 7}
        if b > 1 and (seen != {INKS[b - 1]} or any(k.next.colour[i * 16] for i in range(8)) or not k.next.nr[0x15] & 1):
            c['fade: a colour!'] += 1
        if b == 1 and (k.next.nr[0x15] & 1 or k.next.colour != own):
            c['fade: the end!'] += 1
        c['fade steps'] += 1
    # the pad with every key pressed or not
    m, sp = bytearray(states[0][0]), 0xBFF0
    m[sp - 0x4000:sp - 0x3FF8] = bytes((1, 2, 3, 4, 5, 6)) + STOP.to_bytes(2, 'little')
    for pad in range(128):
        for keys in (0, 1, 8, 21, 31):
            k.next.pad, r[SP], r[3] = pad, sp, keys
            R = k.run(y['t_pad'], r, m, {STOP})
            odd = pad & 3 == 3 or pad & 12 == 12
            want = keys | (0 if odd else (pad & 0x70 != 0) | (pad & 1) << 3 | (pad & 2) << 3 | (pad & 4) >> 1 | (pad & 8) >> 1)
            c['pad cases'] += 1
            if R[0] != want or list(R[2:8]) != [2, 1, 4, 3, 6, 5] or R[SP] != sp + 8:
                c['pad!'] += 1
    # H pauses, H and G do not, whichever comes first; what each state of the keys lasts is in looks at them
    H, both, G_, no = {0xBF: 16}, {0xBF: 16, 0xFD: 16}, {0xFD: 16}, {}
    for name, keys, pauses in (('H alone', [H] * 9 + [no], True), ('G joins', [H] * 7 + [both] * 9 + [no], False), ('G first', [both] * 9 + [H] * 5 + [no], False),
                               ('H let go first', [H] * 4 + [both] * 4 + [G_] * 5 + [no], False), ('a short tap', [H, no], True)):
        k.next.keys, r[SP] = list(keys), sp
        m[sp - 0x4000:sp - 0x3FFE] = STOP.to_bytes(2, 'little')
        R = k.run(y['t_pause'], r, m, {STOP, S('local.pause.wait')})
        c['pause cases'] += 1
        if (R[PC] != STOP) != pauses or R[SP] != sp + (0 if pauses else 2) or list(R[2:8]) != list(r[2:8]):
            c['pause: %s!' % name] += 1
    k.next.keys = None
    for a, v in list(k.c.items()) + list(k.next.c.items()):
        if a.endswith('!') and 'shown pattern' not in a:
            c[a] += v
    return c


def negative_patches():
    """Planted faults, each to be caught: name -> patch"""
    p = G.Patch()
    page = p.hook_page

    def poke(find, new, at=0):
        i = page.index(find)
        if page.count(find) != 1:
            raise ValueError('a planted fault has %d places: %s' % (page.count(find), find.hex()))
        return G.Patch(poke={('v_sp', i + at - p.syms['v_sp']): new})
    rom = p.rom_code
    return {'the edge cells are drawn solid': poke(bytes.fromhex('3e88ed5b'), b'\x00', 1),
            'a mirrored figure one cell off': poke(bytes.fromhex('3d3d814f'), b'\x00'),
            'the odd first row is not seen': poke(bytes.fromhex('cb4128'), b'\x18', 2),
            'a list of 128 is taken for a longer one': poke(bytes.fromhex('fe80d2'), b'\xff', 1),
            'old sprites are not hidden': poke(bytes.fromhex('0e57afed79'), b'\x18', -5),
            'the load forgets nothing': poke(bytes.fromhex('36ff1c10'), b'\x00\x00'),
            'pad: left is right': G.Patch(poke={('ROM_ORG', rom.index(bytes.fromhex('cbd9cb1b'))): b'\xcb\xe1'}),
            'G and H pause the game': G.Patch(poke={('t_pause', 12): b'\x00'})}
