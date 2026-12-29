"""Last Ninja 2: the proof of the build. Original (the replay's machine) and build (a model of the Next) play the recording side by side,
each on its own from the first frame to the last: the build gets nothing from the original but the recording's port readings. The game
never has interrupts on, so its course hangs on nothing else. Compared: every register, R included, and the order of events at each
patched place; the game's memory at every copy; every dot of the window with the sprites on it."""
import collections

import numpy as np

from . import designsim as sim
from . import hooklib, hwaddr, lookcheck, spritecheck
from . import last_ninja_2 as ln

PAGE, RAM = ln.PAGE, ln.RAM
GAME_PAGES = (10, 11, 4, 5, 0, 1)               # not-address: Next pages of slots 2 to 7
W, H, LINES = 192, 136, 311                     # not-address: the window; the 128K's video lines
REGS = ('a', 'f', 'b', 'c', 'd', 'e', 'h', 'l', 'ixh', 'ixl', 'iyh', 'iyl', 'sp', None, 'i', 'r', None, None, '^b', '^c', '^d', '^e', '^h', '^l', 'pc')
ROWS = np.array([[RAM + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + x for x in range(W // 8)] for y in range(H)])
BUFFER = 0xEA20                                 # not-address: the restored buffer; the stack stands above it
PAD = 64                                        # dots kept round the window
ROOM = H + 2 * PAD, W + 2 * PAD


# AF' is left out: the plotters' last CP result where the original has its last OR; the next plotter's first EX AF,AF' makes it AF, and
# the LD A,(BC) / LD A,(DE) behind that (level 1: 0x991F, 0x982E, 0x9566) and the OR or AND after it overwrite both


class Next(hooklib.NextModel):
    """hooklib's Next with all eight slots, the recording's port readings and quick waits"""
    keys = None                                 # or a function of the port, for a run without a recording

    def __init__(self, machine, pages, ports, **k):
        self.pages, self.slots, self.ports, self.pos, self.same = pages, [0xFF, 0xFF] + list(GAME_PAGES), ports, 0, [0, 0]
        hooklib.NextModel.__init__(self, machine, **k)

    def page(self, v, s):
        return self.pages['rom%d' % s] if v == 0xFF else self.pages.setdefault(v, bytearray(PAGE))

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if 0x50 <= reg <= 0x57:                 # not-address: NextReg numbers
            s, mem = reg - 0x50, self.sim.memory                # not-address: NextReg number
            old, at = self.slots[s], s * PAGE
            if old != v:
                was = self.page(old, s)
                if old == 0xFF and bytes(mem[at:at + PAGE]) != was:
                    self.c['the ROM was written'] += 1          # lost, as on the original
                elif old != 0xFF:
                    was[:] = bytes(mem[at:at + PAGE])
                mem[at:at + PAGE] = self.page(v, s)
                self.slots[s] = v

    def read_port(self, regs, port):
        if port in (0x243B, 0x253B):            # not-address: ports
            if port == 0x253B and self.sel == 0x1F:             # not-address: port, NextReg number
                n, q = self.line(), self.sim    # a loop that waits for the next line: there at once, the time counted
                sp = q.registers[12]
                back = q.memory[sp] | q.memory[sp + 1 & 0xFFFF] << 8            # not-address: 64K
                if not any(lo <= back < hi for lo, hi in self.loops):
                    return hooklib.NextModel.read_port(self, regs, port)
                self.same = [n, self.same[1] + 1 if n == self.same[0] else 0]
                if self.same[1] > 1:
                    self.real += self.t_line - self.now() % self.t_line + 1
            return hooklib.NextModel.read_port(self, regs, port)
        if self.keys:
            return self.keys(port)
        v = self.ports[self.pos] if self.pos < len(self.ports) else 0xFF
        self.pos += 1
        return v


class Build:
    """The build's machine, from the state a recording starts in"""

    def __init__(self, patch, m, ports, fast=8.0, plain=False):
        """plain: the original in the same model, for a run off the recording's course"""
        from .sk import _rw_simulator
        rom = patch.altrom_low[1] + patch.page
        self.machine = q = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        ram = bytearray(bytes(m.view())[RAM:])
        for a, old, new in () if plain else patch.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        q.memory[0:0x10000] = bytes(rom) + bytes(ram)                                   # not-address: 64K
        pages = {'rom0': rom[:PAGE], 'rom1': rom[PAGE:]}
        for b, data in patch.extra_banks.items():
            pages[2 * b], pages[2 * b + 1] = bytearray(data[:PAGE]), bytearray(data[PAGE:])
        self.nx = Next(q, pages, ports, t_line=228, lines=LINES, fast=fast)             # not-address: the 128K's line
        at, r = patch.syms['SETUP_ORG'], q.registers
        self.nx.loops = [(patch.syms[lo], patch.syms[hi]) for lo, hi in (('waitl', 'ready'), ('h_copy', 'h_dis'))]
        keep = bytes(q.memory[at:at + len(patch.stub_extra)])
        q.memory[at:at + len(patch.stub_extra)] = patch.stub_extra
        back, sp = at - 2, at - 2               # not-address: a stack for the set-up
        low = bytes(q.memory[sp - 16:sp + 2])
        q.memory[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            q.opcodes[q.memory[r[24]]]()
        q.memory[at:at + len(keep)] = keep
        q.memory[sp - 16:sp + 2] = low
        for i, v in enumerate(registers(m)):
            if v is not None:
                r[i] = v
        r[26] = 0
        self.nx.pos = 0

    def to(self, stops):
        """Run to one of the addresses; the instruction there has not run"""
        q = self.machine
        r, mem, op, last = q.registers, q.memory, q.opcodes, q.registers[25] + 40000000              # not-address: T
        op[mem[r[24]]]()
        while r[24] not in stops:
            op[mem[r[24]]]()
            if r[25] > last:
                return None
        return r[24]

    def reg(self, name):
        r = self.machine.registers
        return r[REGS.index(name)] if name != 'pc' else r[24]

    def view(self):
        return self.machine.memory[0:0x10000]                   # not-address: 64K

    def layer(self):
        """The window's sprite dots: (entry, colour block), 0 = none"""
        out, pal = np.zeros((H + 64, W + 64), np.uint8), np.zeros((H + 64, W + 64), np.uint8)            # not-address: a margin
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
        self.outside = int((out[:32] > 0).sum() + (out[:, :32] > 0).sum() + (out[32 + H:] > 0).sum() + (out[:, 32 + W:] > 0).sum())
        return out[32:32 + H, 32:32 + W], pal[32:32 + H, 32:32 + W]


def registers(m):
    out = []
    for k in REGS:
        out.append(None if k is None else m.reg(k))
    return out


def window(mem):
    d = np.frombuffer(bytes(mem), np.uint8)
    return np.unpackbits(d[ROWS], axis=1)


class Model:
    """What the sprites must show, dot by dot, read from the original alone: the parts as its plotters get them (registers, picture bytes),
    the ring round each figure, and what its scenery pieces and letters drawn after a figure's first part cover."""
    WIDTHS = {'ink': ((0x2C, 11), (-6, 5)), 'mask': ((0x48, 18), (-6, 8))}              # not-address: the JR into the unrolled lines: base, a byte

    def __init__(self, patch):
        self.at, self.sorts = patch.level.at, patch.level.sorts()
        self.figures, self.known, self.off = [], {}, True
        self.most, self.outlined = 0, patch.outline

    def clear(self):
        self.figures, self.off = [], False

    def part(self, m, masked):
        get, ix = m.view(), m.reg('ix')
        shift = int(get[ix + 4]) >> 2 & 1
        jr = int(get[self.at['note_mask'] + 0x3C if masked else self.at['note_or'] + 0x2A])           # not-address: the JR's operand
        base, step = self.WIDTHS['mask' if masked else 'ink'][0 if shift else 1]
        wide, over = divmod(base - (jr - 256 if jr > 127 else jr), step)
        at, lines, a = m.reg('bc') - BUFFER, m.reg('a'), m.reg('hl')
        if over or not 0 < wide < 8 or at < 0:
            raise ValueError('a part of no known width: operand %02X' % jr)
        planes = 2 if masked else 1
        d = np.unpackbits(np.asarray(get[a:a + wide * lines * planes], np.uint8).reshape(lines, wide, planes), axis=1).reshape(lines, 8 * wide, planes) \
            if planes == 1 else np.stack([np.unpackbits(np.asarray(get[a:a + wide * lines * 2], np.uint8).reshape(lines, wide, 2)[:, :, k], axis=1) for k in (0, 1)], 2)
        ink, solid = d[:, :, 0] > 0, d.any(2)
        y, x = divmod(at, 28)                   # not-address: bytes a buffer line
        y, x = y - 64 + PAD, 8 * (x - 4) + 4 * shift + PAD                # not-address: the buffer's hidden lines and columns
        f = next((q for q in self.figures if q['record'] == ix), None)
        if f is None:
            f = dict(record=ix, sort=self.sorts[int(get[ix + 6]) & 15], ink=np.zeros(ROOM, bool), solid=np.zeros(ROOM, bool), cut=np.zeros(ROOM, bool))
            self.figures.append(f)
        if y < 0:
            ink, solid, y = ink[-y:], solid[-y:], 0
        area = f['ink'][y:y + ink.shape[0], x:x + ink.shape[1]]
        ink, solid = ink[:area.shape[0], :area.shape[1]], solid[:area.shape[0], :area.shape[1]]
        area[solid] = ink[solid]                # a part's mask clears what lies under it
        f['solid'][y:y + ink.shape[0], x:x + ink.shape[1]] |= solid

    def cover(self, dots):
        for f in self.figures:
            f['cut'] |= dots

    def piece(self, m):
        """The game's own piece plotter over an empty and over a full buffer: the dots equal both times are the piece's"""
        if not self.figures:
            return
        from . import simpool
        from .sk import _rw_simulator
        mem, cell = m.view(), self.at['cell']
        key = tuple(m.reg(k) for k in ('a', 'bc', 'de', 'hl', 'ix', 'iy')) + (int(mem[cell]), int(mem[cell + 1]))
        if key not in self.known:
            got, stop, sp = [], RAM, RAM + 512          # not-address: a return address and a stack in the screen's memory
            for fill in (0, 0xFF):
                copy = bytearray(bytes(mem))
                shown = BUFFER + 64 * 28                    # not-address: the window's lines; level data lies in the hidden ones
                copy[shown:] = bytes([fill]) * (0x10000 - shown)                       # not-address: 64K
                copy[sp:sp + 2] = stop.to_bytes(2, 'little')
                regs = [0 if v is None else v for v in registers(m)] + [0] * 4
                regs[12], regs[24], regs[25] = sp, int.from_bytes(copy[self.at['piece'] + 1:self.at['piece'] + 3], 'little'), 0
                q = simpool.machine(_rw_simulator(), copy, None, 'piece', copy=True)
                for i in range(25):
                    q.registers[i] = regs[i]
                n = 0
                while q.registers[24] != stop and n < 60000:
                    q.opcodes[q.memory[q.registers[24]]]()
                    n += 1
                if n == 60000:
                    raise ValueError('the piece plotter does not return')
                got.append(np.frombuffer(bytes(q.memory[BUFFER + 64 * 28:0x10000]), np.uint8).reshape(H, 28)[:, 4:])         # not-address: the window
            dots = np.zeros(ROOM, bool)
            dots[PAD:PAD + H, PAD:PAD + W] = np.unpackbits(~(got[0] ^ got[1]), axis=1) > 0
            self.known[key] = dots
        self.cover(self.known[key])

    def text(self, m):
        dots, y, x = np.zeros(ROOM, bool), m.reg('b') - 64 + PAD, 8 * (m.reg('c') - 4) + PAD          # not-address: as in part()
        dots[max(y, 0):y + 8, x:x + 8] = True
        self.cover(dots)

    def layer(self):
        """(entries, sorts) of the window"""
        out, kind = np.zeros(ROOM, np.uint8), np.zeros(ROOM, np.uint8)
        for f in self.figures:
            s, look = f['solid'], np.zeros(ROOM, np.uint8)
            look[s] = np.where(f['ink'][s], ln.BODY, ln.INSIDE)
            if self.outlined and list(ln.SORTS)[f['sort']] not in ln.BARE:
                ring = np.zeros(ROOM, bool)
                ring[1:] |= s[:-1]
                ring[:-1] |= s[1:]
                ring[:, 1:] |= s[:, :-1]
                ring[:, :-1] |= s[:, 1:]
                look[ring & ~s] = ln.OUTLINE
            look[f['cut']] = 0
            out[look > 0], kind[look > 0] = look[look > 0], f['sort']
        w = np.s_[PAD:PAD + H, PAD:PAD + W]
        return out[w], kind[w]


class Checker:
    def __init__(self, patch, path, fast=8.0, keep=None):
        self.patch, self.c, self.ex = patch, collections.Counter(), collections.defaultdict(list)
        self.ports = b''.join(bytes(v) for _f, v in sim.recframes(path))
        at = patch.level.at
        self.resume = {}
        for name, _sym, n in ln.SITES:
            for a in at[name] if isinstance(at[name], list) else [at[name]]:
                to = patch.level.word(a + 1) if name == 'note_or' else a + n
                self.resume[to] = name
        self.ink, self.entered = (at['note_or'], patch.level.word(at['note_or'] + 1)), False
        self.resume[self.ink[0]] = 'ink plotter'
        self.resume[at['lives']] = 'lives page'
        self.resume[at['dissolve'] - 13] = 'dissolved'          # behind the CALL of one step, the same distance in every level
        self.deeper = 0                         # the page with the lives: its men are drawn with one return address more on the stack
        self.stops = set(self.resume)
        self.model, self.alone = Model(patch), {at['piece']: 'piece', at['text']: 'text'}          # stops of the original alone: before the CALL
        self.skip = [(a, a + len(new)) for a, _o, new in patch.sites]
        self.before = None
        self.build, self.fast, self.pass_at, self.keep = None, fast, None, keep
        self.own, self.times, self.figures = lookcheck.Own(), [], collections.Counter()

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + info)

    def hit(self, n, m):
        self.frame, pc = n, m.reg('pc')
        if pc in self.alone:
            getattr(self.model, self.alone[pc])(m)
            return
        if pc == self.ink[1] and not self.entered:
            return                              # the ink plotter's own loop
        self.entered = pc == self.ink[0]
        if self.c['stopped!']:
            raise sim._Stop
        b = self.build
        got = b.to(self.stops)
        while got == self.ink[1] != pc:
            got = b.to(self.stops)
        name = self.resume[pc]
        self.c[name] += 1
        if name in ('ink plotter', 'note_mask') and not self.deeper:
            self.model.part(m, name == 'note_mask')
        elif name in ('begin', 'clear', 'lives page'):
            self.model.clear()
        elif name == 'dissolve':
            self.model.off = True
        if got != pc:
            self.fail('stopped', 'original at %04X, build at %s' % (pc, got and '%04X' % got))
            return
        want, have = registers(m), b.machine.registers
        if name == 'lives':
            self.deeper = 0
        want[12] -= self.deeper
        if name == 'lives page':
            self.deeper = 2
        bad = ['%s %X for %X' % (k, have[i], v) for i, (k, v) in enumerate(zip(REGS, want)) if v is not None and have[i] != v]
        if bad:
            self.fail('registers behind ' + name, ', '.join(bad))
            for i, v in enumerate(want):
                if v is not None:
                    have[i] = v                 # go on from the original's, so that one fault is one fault
        if name == 'copies':
            self.copied(n, m)
        elif name == 'dissolved':
            self.compare(m)
        self.before = name

    def copied(self, n, m):
        b = self.build
        A, B = bytes(m.view()), bytes(b.machine.memory[0:0x10000])                        # not-address: 64K
        a, q = np.frombuffer(A, np.uint8), np.frombuffer(B, np.uint8)
        d = np.nonzero(a[RAM + 6912:BUFFER] != q[RAM + 6912:BUFFER])[0] + RAM + 6912          # not-address: behind the screen
        d = [int(x) for x in d if not any(lo <= x < hi for lo, hi in self.skip)]
        if d:
            self.fail('memory', ' '.join('%04X:%02X/%02X' % (x, A[x], B[x]) for x in d[:6]))
        live = m.reg('sp')
        if A[live:0x10000 - H * 28] != B[live:0x10000 - H * 28]:                              # not-address: the buffer's window lines
            self.fail('stack')
        self.compare(m)
        self.times.append((n, m.nx.now() if isinstance(m, Build) else sim.T(m), b.nx.now()))

    def compare(self, m):
        """The window with its sprites against the original's"""
        b, n = self.build, self.frame
        ink, own = window(m.view()), window(b.machine.memory[0:0x10000])                  # not-address: 64K
        layer, kind = b.layer()
        if b.outside:
            self.fail('sprite dots outside the window', b.outside)
        see = np.where(layer == 0, own, layer == ln.BODY)
        wrong = (see != ink) & (layer != ln.OUTLINE)
        if wrong.any():
            y, x = np.nonzero(wrong)
            self.fail('dots', int(wrong.sum()), 'x %d-%d y %d-%d' % (x.min(), x.max(), y.min(), y.max()))
        if not self.model.off:                  # ring, inside, order and colour too
            must, sort = self.model.layer()
            other = (must != layer) | (sort != kind) & (must > 0)
            # a figure cut off by the window's top: the build knows the row above, the original's plotter never got it
            top = (must[0] == 0) & (layer[0] == ln.OUTLINE) & any(f['solid'][PAD].any() for f in self.model.figures)
            self.c['outline dots under a row above the window'] += int(top.sum())
            other[0] &= ~top
            self.c['copies held against the model'] += 1
            self.c['ring dots compared'] += int((must == ln.OUTLINE).sum())
            if other.any():
                y, x = np.nonzero(other)
                self.fail('sprite dots unlike the model', int(other.sum()), 'x %d-%d y %d-%d' % (x.min(), x.max(), y.min(), y.max()),
                          'must %d of sort %d, is %d of %d' % (must[y[0], x[0]], sort[y[0], x[0]], layer[y[0], x[0]], kind[y[0], x[0]]))
        bodies = int((layer == ln.BODY).sum())
        self.c['copies compared'] += 1
        self.c['sprite dots compared'] += int((layer > 0).sum())
        self.c['copies with figures'] += bodies > 0
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for s in b.nx.attrs if s[3] & 0x80))
        for k in np.unique(kind[layer == ln.BODY]):
            self.figures[int(k)] += 1
        if self.keep:
            self.keep(n, self, ink, own, layer, kind)

    def flag(self, name, size=1):
        y, nx = self.patch.syms, self.build.nx
        page = nx.pages[ln.HOOK_PAGE] if nx.slots[0] != ln.HOOK_PAGE else self.build.machine.memory
        return int.from_bytes(bytes(page[y[name]:y[name] + size]), 'little')


def verify(patch, path, stop=None, collect=0, progress=None, fast=8.0, keep=None):
    """-> (Counter, examples)"""
    from . import rzx, z80tonex as zt
    import os
    import tempfile
    if patch.art is None:
        with tempfile.TemporaryDirectory() as tmp:
            z = os.path.join(tmp, 's.z80')
            rzx.extract_z80(path, z)
            patch.apply(zt.load_snapshot(z))
    chk = Checker(patch, path, fast, keep)
    first = sim.openstart(path)
    chk.build = Build(patch, first, chk.ports, fast)
    verify.last = chk
    chk.frame = 0
    each = (lambda n, m: progress(n, chk.c) if not n % 2000 else None) if progress else None            # not-address: frames
    _m, n, err = sim.walk(path, chk.stops | set(chk.alone), chk.hit, each=each, last=stop)
    chk.c['frames'] = n
    if err:
        chk.fail('replay stopped', err)
    for name in ('v_over', 'v_miss'):
        if chk.flag(name):
            chk.fail('a list was full' if name == 'v_over' else 'a picture not in the list')
    if chk.build.nx.c['upload into a shown pattern!']:
        chk.fail('upload into a shown pattern')
    return (chk.c, chk.ex) + ((None,) if collect else ())


# ---- places no recording reaches ------------------------------------------------------------------------------------------

def level_change(patch, path, end, passes=40, after='0'):
    """The build alone from a level's start: sent to the level's end (`end`), it must fetch the next block from its pages, patch it and
    play it. after: the key that begins the next level, pressed a second after its start. -> (Counter, the machine)"""
    c = collections.Counter()
    b = Build(patch, sim.openstart(path), b'')
    q, n = b.machine, patch.level.n % ln.LEVELS + 1
    nxt = patch.levels[n - 1]
    q.registers[24] = end
    entry = ln.S('local.start')
    if b.to({entry}) != entry:
        c['the next level never starts!'] += 1
        return c, b
    want = bytearray(nxt.block)
    for a, _old, new in nxt.sites(patch.syms):
        want[a - ln.START:a - ln.START + len(new)] = new
    got = bytes(q.memory[ln.START:ln.START + ln.LENGTH])
    c['bytes loaded'] = ln.LENGTH
    c['bytes of the next level wrong!'] = sum(x != y for x, y in zip(got, want))
    c['sprites left on show!'] = sum(1 for s in b.nx.attrs if s[3] & 0x80)
    if after:
        t, (row, bit) = b.nx.now(), sim.KEYBITS[after]
        # not-address: the port's low byte, a second of T
        b.nx.keys = lambda port: 0xFF & ~(bit if port & 1 == 0 and not port >> 8 & 1 << row and 1 < (b.nx.now() - t) / 3.5e6 < 2.5 else 0)
    stop = {a + 3 for a in nxt.at['copies']}
    for _ in range(passes):
        if b.to(stop) is None:
            c['the next level stands still!'] += 1
            break
        c['copies of the next level'] += 1
        ink, (layer, _k) = window(q.memory), b.layer()
        c['copies with figures'] += bool((layer == ln.BODY).any())
    return +c, b


def forced(patch, path, copies, values, more=60, keep=None):
    """Both machines from the recording's start; behind copy number `copies` the same bytes [(address, value)] go into both and no key is
    held any more: death, the page with the lives, game over. -> (Counter, examples)"""
    chk = Checker(patch, path, keep=keep)
    a = Build(patch, sim.openstart(path), chk.ports, plain=True)
    b = chk.build = Build(patch, sim.openstart(path), chk.ports)
    end = copies + more
    while chk.c['copies'] < end and not chk.c['stopped!']:
        if a.to(chk.stops | set(chk.alone)) is None:
            chk.c['the original stands still (it waits for a key)'] += 1
            break
        chk.hit(chk.c['copies'], a)
        if chk.c['copies'] == copies and values:
            for at, v in values:
                a.machine.memory[at] = b.machine.memory[at] = v
            values = None
            a.nx.keys = b.nx.keys = lambda port: 0xFF
    return chk.c, chk.ex


def picture(b, path, scale=2):
    """The build's screen with its sprites, as a .png"""
    from PIL import Image
    mem = bytes(b.machine.memory[0:0x10000])                    # not-address: 64K
    rows = np.array([[RAM + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + x for x in range(32)] for y in range(192)])    # not-address
    d = np.frombuffer(mem, np.uint8)
    dot, at = np.unpackbits(d[rows], axis=1), d[RAM + 6144:RAM + 6912].reshape(24, 32).repeat(8, 0).repeat(8, 1)              # not-address
    v = np.where(dot == 1, at & 7, at >> 3 & 7)
    level = np.where(at & 64, 255, 182)
    out = np.stack([np.where(v >> k & 1, level, 0) for k in (1, 2, 0)], 2).astype(np.uint8)
    layer, kind = b.layer()
    pal = ln.palettes()
    for y, x in zip(*np.nonzero(layer)):
        p = pal[16 * int(kind[y, x]) + int(layer[y, x])]
        out[y, x] = (p >> 5) * 255 // 7, (p >> 2 & 7) * 255 // 7, (p & 3) * 85
    Image.fromarray(out).resize((256 * scale, 192 * scale), 0).save(path)
