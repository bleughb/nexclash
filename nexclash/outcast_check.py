"""Outcast: the verify of nexclash/outcast.py. At every patched place the original and the patched code run from the same recorded state:
registers, R and memory, the speed, the pages. Behind every pass the sprite layer is compared dot for dot with the figures the ORIGINAL
drew in it: their dots come from the original's own drawer, run over an empty and over a full screen, never from the build's patterns.
What a pass costs is summed: the build burns what it saves, so each pass takes what the original's took."""
import collections

from . import hooklib, hwaddr, lookcheck, outcast as G, spritecheck

RAM, PAGE, PAT = G.RAM, G.PAGE, G.PAT
AT = {n: G.S('local.' + n) for n, _e, _n in G.HOOKS}
PCS = tuple(AT.values())
NAMES = tuple(dict.fromkeys(n for _s, _e, n in G.HOOKS))
SCREEN, SCREEN_END = hwaddr.SCREEN, hwaddr.SCREEN + 6912        # not-address: a screen with its colours
DOTS_END = hwaddr.SCREEN + 6144                                 # not-address: the bytes of a screen's picture
SKY = 48                        # not-address: lines of the sky, where the last text is printed
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
DMA_T = 5                       # clocks of the DMA a byte
LOOP_T = 26                     # not-address: T of the burn's loop once round
SHARE = 31000                   # T a frame the main program gets behind the interrupt, 3.5 MHz (median of the recording)
SLACK = 1300                    # T a single pass may take more or less than the original's
SHOWN = ('pause.drawn', 'ending.drawn', 'ending.shown', 'sinking.drawn', 'map.drawn')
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


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the sprites' palette and the DMA's time."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom48 = {n: bytearray(p) for n, p in patch.pages.items()}, rom
        self.slots, self.colour, self.at, self.loads, self.dma_bytes = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, 0, 0
        self.clip, self.clip_i, self.code = [0, 255, 0, 191], 0, patch.syms['CODEPG']
        hooklib.NextModel.__init__(self, sim, **k)
        read = self.dma.read

        def counted(a):
            self.dma_bytes += 1
            return read(a)
        self.dma.read = counted

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == self.code:
            self.lib[old][:] = now
        elif now != (self.rom48[at:at + PAGE] if old == 0xFF else bytes(self.lib[old])):
            self.c['a page that is not the hooks\' was written!'] += 1
        mem[at:at + PAGE] = self.rom48[at:at + PAGE] if v == 0xFF else self.lib[v]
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
        elif reg == 0x1C and v & 2:             # not-address: NextReg number
            self.clip_i = 0
        elif reg == 0x19:                       # not-address: NextReg number
            self.clip[self.clip_i] = v
            self.clip_i = self.clip_i + 1 & 3

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            self.loads += self.pidx % 512 == 0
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


def bits_of(mem):
    np = _np()
    rows = np.frombuffer(bytes(mem[SCREEN:DOTS_END]), np.uint8)
    order = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])
    return np.unpackbits(rows[(order[:, None] + np.arange(32))], axis=1).astype(bool)


def ring_of(body, ink):
    """Dots of paper beside the scenery that is joined to the picture's edge"""
    np = _np()
    free = np.pad(~body, 1, constant_values=True)
    out = np.zeros_like(free)
    out[0] = out[-1] = True
    while True:
        more = free & (out | np.roll(out, 1, 0) | np.roll(out, -1, 0) | np.roll(out, 1, 1) | np.roll(out, -1, 1))
        if (more == out).all():
            break
        out = more
    return body & ~ink & (out[:-2, 1:-1] | out[2:, 1:-1] | out[1:-1, :-2] | out[1:-1, 2:])


TURNED = bytes(int('{:08b}'.format(v)[::-1], 2) for v in range(256))


def mirrored(b):
    """A picture of three pairs a line, left for right"""
    return bytes(TURNED[b[i + (2 - c) * 2 + k]] for i in range(0, len(b), 6) for c in range(3) for k in (0, 1))


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0, burn=True):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.rom = bytes(rom48())
        self.patch, self.speed = patch, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.nx = Next(self.sim, patch, self.rom, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.shapes, self.passes, self.cost, self.figs, self.nested, self.fast = {}, [], [0, 0], [], 0, False
        self.last = []
        self.site = {AT[n]: n for n in AT}
        self.name = {AT[n]: t for n, _e, t in G.HOOKS}
        self.stub = bytes(patch.stub)
        self.first, self.players = patch.ram, G.S('local.pictures.player')
        self.own_t = collections.defaultdict(list)
        self.inner = {patch.syms[e] for _n, e, _t in G.HOOKS}
        self.live = {a for a, _o, _w in patch.sites}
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
        if self.nx.clip != [0, 255, 0, 191] or self.nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('the set-up leaves the clip window or the pages wrong', (self.nx.clip, self.nx.slots))

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def patched(self, pc, R, mem, stop, sp):
        """-> error or None; the machine is left as the patched code leaves it"""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        m[self.patch.work:self.patch.work + len(self.stub)] = self.stub
        r[:] = R
        nx.t_last = R[25]
        nx.dma_bytes, self.burnt = 0, 0
        r[24], low, n, burn, hk = pc, R[12], 0, self.patch.syms['burn_owed.burn'], 0
        while n < 2000000:                     # not-address: instruction budget
            at = r[24]
            if at == burn and nx.slots[0] != 0xFF:
                hl = r[6] << 8 | r[7]
                r[25] += LOOP_T * (hl - 1)
                self.burnt += LOOP_T * hl / FAST
                r[6], r[7] = 0, 1
            hk += at in self.inner
            ops[m[at]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
            if r[24] == stop and r[12] == sp:
                self.depth = min(R[12], sp) - low
                self.stub = bytes(m[self.patch.work:self.patch.work + len(self.stub)])
                if hk > (3 if self.site[pc] == 'map.drawn' else 1):        # not-address: its own two entries and the player's draw
                    self.fail('a hook inside another')
                return None
        return 'the patched code did not come back'

    # ---- the original's figures
    def shape(self, mem, R, pc, stop, x, y, w, lines):
        """The picture as the original's own draw leaves it over an empty and a full screen -> (body, ink)"""
        a, five, cut = R[6] << 8 | R[7], G.S('local.pictures.kind5'), lines
        if five <= a < five + 8 * 144:                          # not-address: 8 pictures of 24 lines of 6 bytes: the ring is the whole picture's
            lines, R = 24, R[:3] + [24] + R[4:]
        raw = bytes(mem[a:a + 2 * w * lines])
        if self.players <= a < self.players + 8 * 192:          # not-address: his pictures, 32 lines of 6 bytes
            n = (a - self.players) // 192
            face, b0 = G.S('local.var.facing') + n, self.players + 192 * n - RAM
            want = self.first[b0:b0 + 192]
            if (mem[face] ^ self.first[face - RAM]) & 0x80:
                want = mirrored(want)
            if raw != want[:len(raw)]:
                both = (want, mirrored(want))
                odd = sum(raw[i:i + 6] not in (both[0][i:i + 6], both[1][i:i + 6]) for i in range(0, len(raw), 6))
                if odd > 1:
                    self.fail('a player picture that is neither as loaded nor turned', (hex(a), odd))
                self.c['pictures half turned'] += 1
                mem = bytearray(mem)
                mem[a:a + 192] = want
                raw = bytes(want[:len(raw)])
        key = a, raw, lines
        if key not in self.shapes:
            got = []
            for fill in (0, 255):
                m = bytearray(mem)
                m[SCREEN:DOTS_END] = bytes([fill]) * 6144         # not-address: as above
                got.append(bits_of(quick_run(m, R, pc, stop)[0]))
            ink, body = got[0], got[0] | ~got[1]
            z = slice(y, y + lines), slice(x, x + 8 * w)
            if body.sum() != body[z].sum():
                raise ValueError('picture %04X draws outside its box' % a)
            body, ink = body[z], ink[z]
            if five <= a < five + 8 * 144:                       # not-address: as above
                body = body & ~ring_of(body, ink)
            self.shapes[key] = body, ink
        body, ink = self.shapes[key]
        return body[:cut], ink[:cut]

    def figure(self, name, pc, R, mem, stop):
        """Note what the original draws here"""
        np, ix = _np(), R[8] << 8 | R[9]
        if name == 'player.draw':
            kind, x, y, w, lines = 'player', mem[G.S('local.var.player_x')] & 248, mem[G.S('local.var.player_y')], 3, R[3]
        elif name == 'enemy.draw':
            kind, x, y, w, lines = 'kind%d' % mem[ix], mem[ix + 2] & 248, mem[ix + 3], 3, R[3]
        else:
            kind, x, y, w, lines = 'shot', mem[ix + 1] & 248, mem[ix + 2], 1, 8
        body, ink = self.shape(mem, R, pc, stop, x, y, w, lines)
        if kind == 'shot' and mem[G.S('local.var.marker_on')]:
            mx, my = mem[G.S('local.var.marker_x')] & 248, mem[G.S('local.var.marker_y')] & 248
            if mx == x and my - 8 < y < my + 8:
                body, ink = body.copy(), ink.copy()
                z = slice(max(0, my - y), max(0, my + 8 - y))
                body[z] = ink[z] = False
                self.c['shots cut by the marker'] += 1
        self.figs.append((kind, x, y, np.where(ink, 256, np.where(body, 256 + G.COLOUR[kind], 0)).astype(np.uint16), body, ink))

    def compare(self):
        np, c, nx = _np(), self.c, self.nx
        want, have = np.zeros((192, 256), np.uint16), np.zeros((192, 256), np.uint16)
        shown, figs = nx.sprites(), self.figs
        look = c['sprite layers compared'] % 16 == 0
        cover, spr = [], []
        for kind, x, y, out, body, ink in figs:
            lay(want, out, x, y)
        for x, y, place, first, mir in shown:
            pic = np.array([0] + [256 + nx.colour[first + e] for e in range(1, 16)], np.uint16)[nx.dots(place, mir)]
            lay(have, pic, x, y)
            spr.append((x, y, first, pic))
        c['sprite layers compared'] += 1
        c['sprite dots compared'] += int((want != 0).sum())
        lines = np.zeros(256, np.int32)
        for _x, y, *_r in shown:
            lines[max(y, 0):y + 16] += 1
        for k, v in (('most sprites', len(shown)), ('most sprites on a line', int(lines.max())), ('most figures', len(figs))):
            c[k] = max(c[k], v)
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (int((want != have).sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x]), [f[:3] for f in figs[:6]]))
        need, got = [], []
        for k, (kind, x, y, out, body, ink) in enumerate(figs):
            if not out.any():
                continue
            need.append(k)
            first, area = G.KINDS.index(kind) << 4, (slice(y, y + out.shape[0]), slice(x, x + out.shape[1]))
            mine = np.zeros((192, 256), np.uint16)
            for sx, sy, f, pic in spr:
                if f == first:
                    lay(mine, pic, sx, sy)
            if ((mine[area] != 0) & (out != 0)[:192 - y, :256 - x]).any():
                got.append(k)
            if look and len(figs) == 1:
                a, b = np.zeros((192, 256), np.uint8), np.zeros((192, 256), np.uint8)
                lay(a, body.astype(np.uint8), x, y)
                lay(b, ink.astype(np.uint8), x, y)
                self.own.add(self.frame, kind, *(list(zip(*(v.tolist() for v in np.nonzero(q)))) for q in (mine, b, a)))
        self.seen.add(self.frame, need, got)

    def on_pc(self, pc, sim):
        m = sim.memory
        mem = self.rom + bytes(m[RAM:]) if isinstance(m, bytearray) else self.rom + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])
        self.step(pc, list(sim.registers), mem)

    def step(self, pc, R, mem, speed=None):
        nx, c, site, name = self.nx, self.c, self.site[pc], self.name[pc]
        if self.nested and site == 'player.draw':               # inside the map's walk: done there
            self.nested = 0
            return None
        c[name] += 1
        if self.collect and self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if R[26]:
            self.fail('interrupts are on at a site', (site,))
        if speed is not None:
            nx.set_speed(speed)
        body = site in ('player.draw', 'enemy.draw')
        draws = body or site == 'shot.draw'
        sp, stop = R[12], pc + 3
        if body:
            stop, sp = mem[sp + 2] | mem[sp + 3] << 8, sp + 4
        elif draws:
            stop = G.S('local.shot.drawn')
        mo, ro = quick_run(mem, R, pc, stop)
        if draws:
            self.figure(site, pc, R, mem, stop)
        elif site == 'map.drawn':
            self.nested = 1
            m2, r2 = quick_run(mem, R, pc, AT['player.draw'])
            self.figure('player.draw', AT['player.draw'], r2, bytes(m2), m2[r2[12] + 2] | m2[r2[12] + 3] << 8)
        was = nx.nr[7] & 3
        self.fast |= was > 0                    # the game's time is that of 3.5 MHz
        nx.real, nx.t_last, nx.R[25] = nx.now(), R[25], R[25]
        t0, loads = nx.real, nx.loads
        err = self.patched(pc, R, mem, stop, sp)
        if err:
            nx.slot_to(0, 0xFF)
            nx.slot_to(1, 0xFF)
            self.figs = []
            return self.fail(err, (site,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent, theirs = nx.now() - t0 + nx.dma_bytes * DMA_T / 8, ro[25] - R[25]
        c['T original'] += theirs
        c['T build'] += round(spent)
        self.cost[0] += spent - theirs
        self.own_t[site, nx.loads > loads].append(spent - self.burnt)
        self.cost[1] += nx.loads - loads
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (site, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('the ROM is not back', (site, dict(nx.slots)))
            nx.slot_to(0, 0xFF)
            nx.slot_to(1, 0xFF)
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (site, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP_OF.get(site, G.CMP) if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (site, d, bytes(mem[ro[8] << 8 | ro[9]:][:16]).hex(' ') if site == 'enemy.draw' else ''))
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        if draws or site == 'map.drawn':
            s = slice(SCREEN - RAM, SCREEN_END - RAM)
            c['figure draws'] += 1
            c['draws that would show'] += a[s] != mem[SCREEN:SCREEN_END]
            if b[s] != mem[SCREEN:SCREEN_END]:
                self.fail('a hook writes the screen', (site,))
            a[s] = b[s]
        k = G.S('local.enemy.paper') + 7 - RAM                  # an operand its cell writer stores anew each time
        if site == 'enemy.draw':
            a[k] = b[k]
        for x, _old, new in self.patch.sites:
            b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
        low = min(R[12], sp)
        a[low - STACK_MAX - RAM:max(R[12], sp) - RAM] = b[low - STACK_MAX - RAM:max(R[12], sp) - RAM]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (site, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        if bytes(m[:RAM]) != self.rom:
            self.fail('the ROM was written', (site,))
            m[:RAM] = self.rom
        if not draws:
            if name == 'clears':
                self.figs = self.last = []
                if nx.sprites():
                    self.fail('sprites left after a clear', (site, len(nx.sprites())))
            else:
                if site == 'over.text':         # what flies where the text goes is taken away
                    c['figures left out behind the last text'] += sum(f[2] < SKY for f in self.last)
                    self.figs = [f for f in self.last if f[2] >= SKY]
                self.compare()
                self.last, self.figs = self.figs, []
            c['most pictures loaded at once'] = max(c['most pictures loaded at once'], self.cost[1])
            if name != 'clears':
                if abs(self.cost[0]) > SLACK and not self.fast:
                    self.fail('a pass takes another time than the original\'s', (site, round(self.cost[0])))
                if not self.fast:
                    self.passes.append((self.frame, round(self.cost[0])))
                self.fast = False
                self.cost[0] = 0                # what a clear costs is paid back by the next pass
            self.cost[1] = 0
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (site, v))
                nx.c[k] = 0

    def pace_line(self):
        """The main program's time behind each pass against the original's"""
        d = [p[1] for p in self.passes] or [0]
        win = [sum(d[i:i + 50]) / 50 for i in range(0, max(1, len(d) - 49), 50)]
        return 'a pass takes %+.0f T (%+d to %+d) of the original\'s: pace %.4f, worst second %.4f, fastest %.4f' % (
            sum(d) / len(d), min(d), max(d), 1 - sum(d) / len(d) / SHARE, 1 - max(win) / SHARE, 1 - min(win) / SHARE)

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


# registers the game loads anew before it reads them: behind the player's draw 0xE6FD / 0xE705 and the interrupt's POPs from 0xE71C, behind an
# enemy's DAD6, DA60, DA61, DA66, behind a shot's 0xE449 (tools/deadcheck.py follows them over a recording)
DEAD = {0, 1, 2, 3, 4, 5, 6, 7, 16, 17}
CMP_OF = {'player.draw': [i for i in G.CMP if i not in DEAD], 'enemy.draw': [i for i in G.CMP if i not in DEAD],
          'map.drawn': [i for i in G.CMP if i not in DEAD], 'shot.draw': [i for i in G.CMP if i not in DEAD]}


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
        self.sp, self.rec, self.shot = 0x5BD0, G.S('local.records.enemy'), G.S('local.records.shot')      # not-address: a stack in the printer buffer
        for i, w in enumerate((0x4242, G.S('local.shot.drawn'), 0)):            # not-address: the pushed DE, a place to come back to
            self.m[self.sp + 2 * i:self.sp + 2 * i + 2] = w.to_bytes(2, 'little')
        self.set(state=0, side=0, flags=0, player_lines=32, marker_on=0, lines=0)

    def set(self, **k):
        for n, v in k.items():
            self.m[G.S('local.var.' + ('player_' + n if n in ('state', 'side', 'flags') else n))] = v

    def go(self, site, hl=0, c=0, x=0, y=0, ix=0, speed=None):
        R = [0x41 + 3 * i for i in range(29)]           # each register its own value
        R[4], R[5] = (y & 0xC0) >> 3 | 0x40 | y & 7, (y & 0x38) << 2 | x >> 3        # not-address: DE: the screen's address of the place
        R[3], R[6], R[7], R[8], R[9], R[12], R[14], R[15] = c, hl >> 8, hl & 255, ix >> 8, ix & 255, self.sp, 0x3F, 0x22 + c      # not-address: I, R
        R[24], R[25], R[26], R[27], R[28] = AT[site], 0, 0, 2, 0
        if site == 'player.draw' or site == 'enemy.draw':
            self.m[self.sp:self.sp + 2] = bytes((R[5], R[4]))
        if site == 'shot.draw':
            R[2], R[3], R[4], R[5] = 8 - (y & 7), y & 7, x, y
        self.chk.step(AT[site], R, bytes(self.m), speed)

    def draw(self, n, x, y, kind=0, lines=None, speed=None, state=1):
        """Picture n of the list: by the player's draw, by an enemy's of a kind, by a shot's"""
        name, what, a, h = G.PICTURES[n]
        lines = h if lines is None else lines
        if what == 'shot':
            self.m[self.shot + 1], self.m[self.shot + 2] = x, y
            self.go('shot.draw', a, 0, x, y, self.shot, speed)
        elif kind:
            self.m[self.rec:self.rec + 16] = bytes((kind, state, x, y, 0, 0, 1, 0, 0, 0, 3, lines, 0, (x ^ y) >> 3 & 1, 0, 0))
            self.go('enemy.draw', a, lines, x, y, self.rec, speed)
        else:
            self.set(player_x=x, player_y=y, player_lines=lines)
            self.go('player.draw', a, lines, x, y, speed=speed)

    def show(self, speed=None):
        self.go('frame.commit', speed=speed)

    def turn(self, n):
        """The game's own turning of a player picture: its bytes and its flag"""
        a = G.PICTURES[n][2]
        self.m[a:a + 192] = mirrored(self.m[a:a + 192])
        self.m[G.S('local.var.facing') + n] ^= 0x80


PLACES = ((104, 80), (0, 48), (232, 88), (8, 0), (224, 7), (120, 159), (64, 41), (16, 63))


def unit_tests(patch, states=(), enough=None):
    """Every picture at every edge and in the middle, by each draw that can hold it, both ways round, cut to every height, in every state of the
    colour writers; shots round the marker; the twelve other places; more pictures than the cache holds; four speeds. enough: stop at so
    many failures (a broken build)."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    try:
        for pc, R, mem in states:                       # the recording's own calls first
            chk.step(pc, R, mem)
        chk.figs, chk.nested = [], 0
        sc = Scene(chk)
        sc.show()
        for s in range(4):
            for site in AT:
                if site in ('player.draw', 'enemy.draw', 'shot.draw'):
                    continue
                sc.set(player_x=48, player_y=80, player_lines=32)
                sc.draw(s, 40, 80, speed=s)
                sc.draw(20, 88, 80, 2 + s, speed=s)
                sc.draw(48 + s, 160, 90, speed=s)
                sc.show(speed=s)
                if site == 'over.text':
                    sc.draw(8, 24, 20, 1)
                    sc.draw(20, 120, 40, 2)
                    sc.draw(30, 200, 88, 3)
                    sc.show(speed=s)
                elif site != 'map.drawn':               # it draws the player itself
                    sc.draw(s, 48, 80)
                sc.go(site, ix=G.S('local.text.over'), speed=s)
                chk.nested = 0
                sc.show()
        for n, (_name, what, _a, h) in enumerate(G.PICTURES):
            if full():
                break
            ways = [k for k in range(6) if (what == 'player') == (k == 0) or what in ('bird', 'burst')] if what != 'shot' else [0]
            for kind in ways:
                for j, (x, y) in enumerate(PLACES):
                    if kind and (j + n) % 2 and what != 'kind%d' % kind and j > 2:
                        continue
                    sc.set(state=8 * (j % 5 == 4), side=j % 3 // 2, flags=(0, 0x80, 0x40, 0xC0)[(j + n) % 4])
                    sc.draw(n, x, y, kind, state=(1, 1, 2, 3)[(j + n) % 4])
                    sc.show(speed=j % 4 if not n % 8 else None)
        sc.set(state=0, side=0, flags=0)
        for n in range(8):                              # turned by the game, and back
            for _ in (0, 1):
                sc.turn(n)
                for x in (0, 104, 232):
                    sc.draw(n, x, 88)
                    sc.draw((n + 3) % 8, 48, 90)
                    sc.show()
        for lines in range(1, 32):                      # rising, sinking
            if full():
                break
            sc.draw(lines % 8, 40, 100, 0, lines)
            if lines < 24:
                sc.draw(18 + lines, 120, 127 - lines, 2 + lines % 4, lines)
            sc.show()
        for y in range(70, 92):                         # shots round the marker's cell
            sc.set(marker_on=1, marker_x=104, marker_y=80)
            sc.draw(48 + y % 10, 104, y)
            sc.draw(48 + (y + 3) % 10, 112 if y & 1 else 104, y + 1)
            sc.show()
        sc.set(marker_on=0)
        for j in range(60):                             # many pictures: the cache runs round
            if full():
                break
            for k in range(3):
                n = (j * 5 + k * 7) % 30 + 18
                sc.draw(n, (j * 40 + k * 80) % 240 & 248, 60 + 9 * k, 1 + (j + k) % 5)
            sc.draw(j % 8, j * 24 % 240, 70)
            for k in range(6):
                sc.draw(48 + (j + k) % 10, (k * 40 + j * 8) % 248, 50 + 10 * k)
            sc.show()
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    unit_tests.last = chk
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES)
    u['layers'] = chk.c['sprite layers compared']
    return u


Y = G.load_profile()['hooks']['syms']


def _code(label, data):
    return dict(poke={('code', int(Y[label], 16)): data})


NEGATIVES = (('IX is lost', _code('hk_enemy.neg_ix', b'\xe5\0')),
             ('every enemy in the player\'s colour', _code('hk_enemy.neg_kind', b'\xaf\0')),
             ('a turned picture is shown as loaded', _code('hk_player.neg_mirror', b'\0\0\0')),
             ('the facing bytes of the start state are left out', _code('loadface', bytes(8))),
             ('R one fetch off', _code('hk_player.neg_r', b'\xd6\x09')),
             ('the marker does not cover a shot', _code('hk_shot.neg_marker', b'\0\0\0')),
             ('the saved time is not burnt', _code('burn_owed.neg_burn', b'\xc9')),
             ('a rising figure is shown whole', _code('upload.neg_cut', b'\0\0')),
             ('a new picture is not loaded', _code('put_body.neg_upload', b'\0\0\0')),
             ('sprites no longer used stay', _code('commit.neg_hide', b'\xaf\x37')),
             ('a bird stands before the last text', _code('hide_sky.neg_sky', b'\0\0\0\0')),
             ('the speed is not given back', dict(poke={('stub', int(Y['neg_speed'], 16) - G.S('local.scratch.stub')): b'\x3e\x03\0'})),
             ('an enemy\'s colour is another', dict(poke={'palette': {0x51: 0x16}}))) + tuple(
                 ('no hook at %s' % n, dict(unhook=(n,))) for n, _e, _t in G.HOOKS)


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(G.Patch(**k), z80)) for n, k in NEGATIVES]


SHORTEST = 4600                 # not-address: frames: play begins at 654
VIS_METHOD = 'the screen behind every figure draw: what the original\'s draw changes there, and that the build\'s changes nothing'
