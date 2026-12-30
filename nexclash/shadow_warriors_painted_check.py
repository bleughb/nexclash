"""The proof of "Painted scenery" (nexclash/shadow_warriors_painted.py): beside the replay of the original the hooks run on a model of the Next with the
picture pack on a model of its card. Every picture shown must be, dot for dot, the painted street at the game's own place with the painted figures on it in
the game's own order, worked out here from the paintings (picture()); nothing of the game's memory may change; each figure's time is the original's."""
import collections

from . import nxb, rzx, shadow_warriors as G, shadow_warriors_check as ck, shadow_warriors_painted as pp

PAGE, S = G.PAGE, G.S
HOME = {0: 0xFF, 1: 0xFF, 4: 4, 5: 5, 6: 0, 7: 1}       # not-address: the slots the hooks and the reader change and what the game has there
PATH = 'C:/GAMES/SHADOW.NXB'
AF, IFF, CARRY = 0, 26, 1
STREET, PNT = 34, pp.PAINT_PAGE                         # not-address: the first page of the street


class Next(ck.Next):
    """The checker's Next with slots 4 to 7, Layer 2 and its palette, and a card"""

    def __init__(self, sim, patch, rom, card, **k):
        self.card, self.files, self.calls, self.l2pal, self.l2on, self.l2clip, self.sprclip = card, {}, collections.Counter(), [0] * 256, 0, [], []
        ck.Next.__init__(self, sim, patch, rom, **k)
        self.slots = dict(HOME)
        for p in list(range(16, 96)) + [HOME[s] for s in (4, 5, 6, 7)]:
            self.lib.setdefault(p, bytearray(b'\x55' * PAGE))        # not-address: what lies there
        for s, v in HOME.items():
            self.nr[0x50 + s] = v

    def slot_to(self, s, v):
        if self.slots[s] == v:
            return
        m, old = self.sim.memory, self.slots[s]
        for q, p in self.slots.items():                 # a page in two slots is one memory
            if p == old != 0xFF and q != s:
                m[q * PAGE:(q + 1) * PAGE] = m[s * PAGE:(s + 1) * PAGE]
            if p == v != 0xFF and q != s:
                self.lib[v][:] = m[q * PAGE:(q + 1) * PAGE]
        if v != 0xFF and v in HOME.values() and HOME[s] != v:
            self.c['a page of the game in another slot!'] += 1
        ck.Next.slot_to(self, s, v)

    def nextreg(self, reg, v):
        if reg in (0x54, 0x56, 0x57):
            self.slot_to(reg - 0x50, v)
        elif reg == 0x44 and self.half is not None and self.nr.get(0x43, 0) & 0x70 == 0x10:
            self.l2pal[self.at] = self.half << 1 | v & 1
        elif reg == 0x1C:
            if v & 1:
                self.l2clip = []
            if v & 2:
                self.sprclip = []
        elif reg == 0x18:
            self.l2clip.append(v)
        elif reg == 0x19:
            self.sprclip.append(v)
        ck.Next.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == 0x123B:                              # not-address: Layer 2's port
            self.l2on = value & 2
            if value & 5:
                self.c['Layer 2 mapped!'] += 1
        ck.Next.write_port(self, regs, port, value, *x)

    def esx(self):
        """A card call as NextZXOS answers it: the ROM in slots 0 and 1, the automap on, interrupts off"""
        R, m = self.sim.registers, self.sim.memory
        sp = R[ck.SP]
        ret = m[sp] | m[sp + 1] << 8
        fn, ix, a, bc = m[ret], R[8] << 8 | R[9], R[0], R[2] << 8 | R[3]
        R[ck.SP], R[ck.PC] = sp + 2, ret + 1
        if self.slots[0] != 0xFF or self.slots[1] != 0xFF or self.nr.get(0x8C, 0) & 0x80 or R[IFF] or ret < 0x4000:
            self.c['a card call that cannot work!'] += 1
        ok, self.calls[fn] = True, self.calls[fn] + 1
        if fn == 0x9A:                                  # not-address: F_OPEN
            name = bytes(m[ix:ix + 256]).split(b'\0')[0].decode()
            ok = name in self.card
            if ok:
                R[0] = 1 + len(self.files)
                self.files[R[0]] = [self.card[name], 0]
        elif fn == 0x9F:                                # not-address: F_SEEK
            self.files[a][1] = R[2] << 24 | R[3] << 16 | R[4] << 8 | R[5]
        elif fn == 0x9D:                                # not-address: F_READ
            f = self.files[a]
            part = f[0][f[1]:f[1] + bc]
            if ix < 0x4000 or ix + bc > 0x10000:
                self.c['F_READ to a place a call cannot write!'] += 1
            m[ix:ix + len(part)] = part
            f[1] += len(part)
            R[2], R[3] = len(part) >> 8, len(part) & 255
        elif fn == 0x9B:                                # not-address: F_CLOSE
            self.files.pop(a, None)
        else:
            self.c['card call %02X!' % fn] += 1
        R[1] = R[1] & 0xFE | (not ok)
        for i in (4, 5, 6, 7, 10, 11) + tuple(range(16, 24)):
            R[i] = R[i] * 7 + 0x5A + i & 255

    def picture(self):
        """The view's 112 x 216 dots, 9-bit colours: the sprites over Layer 2; -1 where neither shows anything"""
        np = ck._np()
        lay = self.layer()
        if not self.l2on:
            return lay
        nr = self.nr.get
        if nr(0x70) != 0x10 or self.l2clip != [24, 131, 112, 223] or self.sprclip != [16, 231, 80, 191] or nr(0x15) != 1:
            self.c['Layer 2 or a window is set otherwise!'] += 1
        first, dx, dy = 2 * nr(0x12), nr(0x16) | (nr(0x71) & 1) << 8, nr(0x17)
        x, y = (np.arange(48, 264) + dx) % 320, (np.arange(112, 224) + dy) & 255
        got = np.full((112, 216), -1, np.int32)
        for p in sorted(set((x // 32).tolist())):
            if first + p not in self.lib or first + p > 95:
                self.c['Layer 2 shows memory that is not there!'] += 1
                continue
            at = np.flatnonzero(x // 32 == p)
            b = np.frombuffer(bytes(self.lib[first + p]), np.uint8).reshape(32, 256)
            got[:, at] = np.array(self.l2pal)[b[x[at] % 32][:, y]].T
        if (got >> 1 == 0xE3).any():
            self.c['a dot of Layer 2 in the see-through colour!'] += 1
        return np.where(lay >= 0, lay, got)


def nine(c):
    b = pp.pair(tuple(c))
    return b[0] << 1 | b[1]


class Paintings:
    """What must be on show, from the paintings themselves: the street and the figures' own dots, nothing of the pack"""

    def __init__(self, paint):
        np = ck._np()
        self.figs, self.paint, self.streets, self.cache = pp.Figures(paint), paint, {}, {}
        self.of = {(r, last): self.figs.graphics(r, last) for r in range(pp.ROUNDS) for last in (False, True)}
        self.dots = {}
        for e in self.of_all():
            self.dots[e['id']] = np.array([[int(c, 16) for c in r] for r in e['dots']], np.uint8)

    def of_all(self):
        return {e['id']: e for d in self.of.values() for e in d.values()}.values()

    def street(self, r):
        np = ck._np()
        if r not in self.streets:
            col, rows = pp.street(pp.street_file(self.paint, r))
            self.streets[r] = np.array([nine(c) for c in col], np.int32)[np.frombuffer(b''.join(rows), np.uint8).reshape(192, 2048)]
        return self.streets[r]

    def colours(self, name, r, s):
        k = name, r, s
        if k not in self.cache:
            self.cache[k] = ck._np().array([0] + [nine(c) for c in (self.figs.colours(name, r, s) + [(0, 0, 0)] * 15)[:15]], 'int32')
        return self.cache[k]

    def picture(self, r, last, col, row, drawn, width):
        """drawn: (graphic, table column, view row, colour byte); width: a graphic's cells"""
        out, lost = self.street(r)[8 * row:8 * row + 112, 8 * col:8 * col + 216].copy(), 0
        for g, x, y, b in drawn:
            e = self.of[r, last].get(g)
            if e is None:
                lost += 1
                continue
            s = b >> 4 & 7
            d, (ax, ay) = self.dots[e['id']], e['at']
            pal = self.colours(e['set'], r, s if s in self.figs.wanted(r, last, g) else None)
            if b & 15:
                d, ax = d[:, ::-1], 8 * width(g) - ax - d.shape[1]
            x0, y0 = 8 * (x - 10) + ax, 8 * y + ay
            a = max(0, y0), min(112, y0 + d.shape[0]), max(0, x0), min(216, x0 + d.shape[1])
            if a[0] >= a[1] or a[2] >= a[3]:
                continue
            q = d[a[0] - y0:a[1] - y0, a[2] - x0:a[3] - x0]
            v = out[a[0]:a[1], a[2]:a[3]]
            v[q > 0] = pal[q[q > 0]]
        return out, lost


class Checker(ck.Checker):
    def __init__(self, patch, pack, collect=0):
        ck.Checker.__init__(self, patch, collect)
        self.next = Next(self.sim, patch, self.rom, {PATH: pack}, t_line=228, lines=311)
        self.wait = patch.syms['pnt.hlib_pace_wait']
        page = self.next.lib[pp.PACK_PAGE]
        page[nxb.READER_PATH:nxb.READER_PATH + len(PATH) + 1] = PATH.encode() + b'\0'
        self.times = []                                 # (what, T at 28 MHz, sixteenths of a line asked for)

    def var(self, name, n=1):
        a = self.patch.syms[name]
        return int.from_bytes(self.next.lib[PNT][a:a + n], 'little')

    def run(self, pc, regs, mem, stops, limit=60000000):
        m, sim, R, nx = self.mem, self.sim, self.sim.registers, self.next
        nx.real = nx.now()
        m[0x4000:] = mem
        for i in range(26):
            R[i] = regs[i]
        R[PC], R[IFF] = pc, 0
        ops, n, wait, skip = sim.opcodes, 0, self.wait, getattr(self, 'skip', None)
        nx.t_last = R[ck.TT]
        while True:
            p = R[PC]
            if p == wait and self.skip_wait and nx.slots[0] == PNT:
                self.waits.append(R[6] << 8 | R[7])
                R[PC] = m[R[SP]] | m[R[SP] + 1] << 8
                R[SP] += 2
                continue
            if p == 8 and nx.nr.get(0x0A, 0) & 0x10 and nx.slots[0] == 0xFF:
                nx.esx()
                continue
            if skip and p == skip[0]:
                R[ck.TT] += skip[1]
                for i in range(12):
                    R[i] = 0x5A
                for i in range(16, 24):
                    R[i] = 0xA5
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
        return R

    def same(self, what, mem, sp):
        if self.next.slots != HOME:
            self.fail(what + ': a page is left in a slot', dict(self.next.slots))
        if self.next.nr[7]:
            self.fail(what + ': the speed is not given back', self.next.nr[7])
        now = self.mem[0x4000:]
        if now != mem:
            bad = [a + 0x4000 for a in range(len(mem)) if now[a] != mem[a] and not sp - 24 <= a + 0x4000 < sp]
            if bad:
                self.fail(what + ': the game\'s memory changed', [hex(a) for a in bad[:6]])


PC, SP = ck.PC, ck.SP


def verify(patch, paint, pack, rzx_path, stop=None, first=0, progress=None, collect=0, real_waits=False):
    """The whole of it over a recording. first: the frame from which the hooks run (from the round's load before it on). -> (Counter, examples)"""
    np = ck._np()
    k = Checker(patch, pack, collect)
    want_of, y, c, fr, call = Paintings(paint), patch.syms, k.c, [0], [None]
    sig = {ck.PLOT: G.T.expected('plotter.entry')[:3], ck.COPY: G.T.expected('copier.entry')[:3], ck.LOAD: G.T.expected('local.round.load')[:3],
           ck.UNPACK: G.T.expected('local.round.unpack')[:3], ck.UNPACKED: G.T.expected('local.round.unpack')[3:5] + b'\xed',
           S('local.view.fade'): G.T.expected('local.view.fade')[:3]}
    k.on, k.late, k.drawn, load = first == 0, [], [], [None]
    k.skip_wait = not real_waits
    k.pass_t, k.passes = 0, []

    def on(pc, sim):
        m, r = sim.memory, sim.registers
        if bytes(m[pc + i] for i in range(3)) != sig[pc]:
            return
        if pc == ck.UNPACK:
            load[0] = r[0]
            call[0] = list(r), fr[0] * ck.FRAME + r[ck.TT]
        if pc == ck.LOAD:
            k.on = k.on or fr[0] >= first - 3000
        if not k.on or pc == ck.UNPACK:
            return
        ram = bytearray(m[a] for a in range(0x4000, 0x10000))
        if pc == ck.LOAD:
            R = k.run(y['t_load'], list(r), ram, {ck.LOAD + 3, m[r[SP]] | m[r[SP] + 1] << 8})
            k.same('load', ram, r[SP])
            if k.next.l2on or k.next.nr.get(0x15, 0) & 1 or k.var('p_on'):
                k.fail('the load leaves a picture on show', fr[0])
            c['load'] += 1
            return
        if pc == ck.UNPACKED:
            took = k.unpack(call[0][0], ram)
            late = (took - (fr[0] * ck.FRAME + r[ck.TT] - call[0][1])) / 228
            k.late.append(round(late))
            if not k.var('p_on'):
                k.fail('a round without its pictures', fr[0], load[0])
            return
        if load[0] is None:
            if not c['load at the start']:              # the recording begins behind the load
                load[0] = 0
                rg = list(r)
                rg[0] = 0
                src, pool = S('local.round.source') - 0x4000, S('local.tile.pool') - 0x4000
                k.unpack(rg, ram)
                c['load at the start'] += 1
        t0 = k.next.now()
        if pc == S('local.view.fade'):
            sp = r[SP]
            shown = k.next.l2on
            R = k.run(y['t_fade'], [v if i != SP else sp - 2 for i, v in enumerate(r)], stopped(ram, sp - 2, pc + 3), {pc + 3})
            c['fade steps'] += 1
            c['of them, with the street on show'] += bool(shown)
            step = r[2] - 1
            if shown and step:
                faded(k, load[0], step)
            elif k.next.l2on or k.next.nr.get(0x15, 0) & 1:
                k.fail('behind the fade a picture is on show', fr[0], step)
            return
        if pc == ck.PLOT:
            k.drawn.append(ck.figure(ram, r))
            ret = m[r[SP]] | m[r[SP] + 1] << 8
            R = k.run(y['t_plot'], r, ram, {ret, ck.PLOT + 4})
            if R[PC] == ck.PLOT + 4 or R[SP] != r[SP] + 2:
                k.fail('plot: the way out', fr[0], hex(R[PC]))
            k.same('plot', ram, r[SP])
            c['plot'] += 1
            t = k.next.now() - t0
            if k.skip_wait:
                k.times.append((fr[0], t / 228 * 16, k.waits.pop()))
            if len(k.states) < collect and c['plot'] % 97 == 5:
                k.states.append((bytes(ram), list(r), load[0]))
            return
        regs, sp = list(r), 0xC4BA + 5 * 74             # not-address: SP behind row 5 of the table, less the CALL's two bytes
        regs[SP], regs[8], regs[9] = sp - 2, 0xC8, 0xE2 + 10
        stopped(ram, sp - 2, ck.STOP)
        n, new = k.var('p_n'), k.var('p_new')
        R = k.run(y['t_row'], regs, ram, {ck.STOP})
        k.most['sprites'], k.most['patterns'] = max(k.most['sprites'], n), max(k.most['patterns'], new)
        k.rows = getattr(k, 'rows', [])
        k.rows.append((k.next.now() - t0, n, new, fr[0]))
        if R[SP] != sp or (R[8], R[9]) != (0xC8, 0xEC) or R[4] << 8 | R[5] != (m[0xC8EC] | m[0xC8ED] << 8) or list(R[16:24]) != list(regs[16:24]):
            k.fail('copy: registers', fr[0])
        k.same('copy', ram, sp)
        c['copy'] += 1
        got = k.next.picture()
        want, lost = want_of.picture(load[0] & 7, bool(load[0] & 0x80), m[S('local.view.column')], m[S('local.view.line')], k.drawn, lambda g: m[g])
        c['pictures compared'] += 1
        c['dots compared'] += got.size
        c['figures without a painting'] += lost
        bad = got != want
        if bad.any():
            ys, xs = np.nonzero(bad)
            k.fail('a picture differs from the paintings', fr[0], load[0], int(bad.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), len(k.drawn))
            verify.bad = got, want, list(k.drawn), fr[0]
        k.drawn = []

    def frame(_s):
        fr[0] += 1
        if progress and fr[0] % 5000 == 0:
            progress(fr[0], c, k.ex)
    n, err = rzx.trace(rzx_path, sig, on, stop=stop, on_frame_end=frame)
    c['frames'] = n
    if err:
        c['the replay lost its place!'] += 1
        k.ex['replay'] = err
    for a, v in k.next.c.items():
        if a.endswith('!') and 'shown pattern' not in a:
            c[a] += v
    c['most sprites'], c['most new patterns'], c['blocks without room'] = k.most['sprites'], k.most['patterns'], k.var('p_lost')
    k.ex['loads: lines later than the original'] = k.late
    verify.last = k
    return c, k.ex


def stopped(ram, sp, at):
    ram[sp - 0x4000:sp - 0x3FFE] = at.to_bytes(2, 'little')
    return ram


def faded(k, load, step):
    """The palettes at a step of the fade: every colour x step / 7, from the paintings' tables"""
    dim = lambda v: tuple(((v >> s & 7) * step + 3) // 7 for s in (6, 3, 0))     # noqa: E731
    t = k.next.lib[G.PAT_PAGE]
    for name, at, n, pal in (('street', pp.T_L2, pp.COLOURS, k.next.l2pal), ('figures', pp.T_SPR[bool(load & 0x80)], 256, k.next.colour)):
        want = [dim(t[at + 2 * i] << 1 | t[at + 2 * i + 1]) for i in range(n)]
        if [(v >> 6 & 7, v >> 3 & 7, v & 7) for v in pal[:n]] != want:
            k.fail('fade: the colours of the ' + name, step)
