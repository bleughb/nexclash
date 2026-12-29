"""Last Ninja 2 and Last Ninja Remix: the proof of the build. Original (the replay's machine) and build (a model of the Next) play the recording side by side,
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
W, H = 192, 136                                 # not-address: the window
REGS = ('a', 'f', 'b', 'c', 'd', 'e', 'h', 'l', 'ixh', 'ixl', 'iyh', 'iyl', 'sp', None, 'i', 'r', None, None, '^b', '^c', '^d', '^e', '^h', '^l', 'pc')
CELLS = np.array([RAM + 6144 + 32 * y + x for y in range(H // 8) for x in range(W // 8)])      # not-address: the window's colour cells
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

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x57 and not self.abyte and not self.aidx and self.line() < H:                 # not-address: port
            self.c['sprites changed while the beam is in the window'] += 1
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def read_port(self, regs, port):
        if port in (0x243B, 0x253B):            # not-address: the port numbers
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


class Ula:
    """The ULA's waits the original has in its wait and in its copy, which a replay of a recording does not count (its clock is the
    recording's instruction count): both are run again from the original's state, on SkoolKit's simulator with the delays and on the plain
    one (the model of nexclash/contended.py), and the difference is added to the original's time. Every 16th is measured; between
    them the mean, for a wait by its turns. The rest of a pass is the game's own code, which waits alike in both and is counted in neither"""
    EVERY = 16

    def __init__(self, game):
        self.is128, self.t, self.seen = game.is128, 0.0, {'waits': [0, 0, 0], 'copies': [0, 0, 0]}          # met, T measured, turns measured

    def _run(self, cls, view, regs, stop):
        from skoolkit.pagingtracer import Memory
        if self.is128:                          # in play: bank 0 at 0xC000, which the ULA leaves alone
            banks = [bytearray(PAGE * 2) for _ in range(8)]
            for b, at in ((5, RAM), (2, 2 * RAM), (0, 3 * RAM)):
                banks[b][:] = view[at:at + RAM]
            memory = Memory(tuple(banks), 0x10)                                            # not-address: ROM 1 paged
        else:
            memory = bytearray(view)
        q = cls(memory, config={'frame_duration': 70908 if self.is128 else 69888, 'int_active': 0})         # not-address: T a frame
        for i, v in enumerate(regs):
            q.registers[i] = v

        class Quiet:
            def read_port(self, *a):
                return 0xFF

            def write_port(self, *a):
                pass
        q.set_tracer(Quiet())
        r, mem, op, t = q.registers, q.memory, q.opcodes, q.registers[25]
        op[mem[r[24]]]()
        while r[24] != stop:
            op[mem[r[24]]]()
            if r[25] - t > 4000000:                                                         # not-address: T-states of the game
                raise ValueError('the original does not come to %04X' % stop)
        return r[25] - t

    def note(self, m, name):
        from skoolkit.cmiosimulator import CMIOSimulator
        from skoolkit.simulator import Simulator
        s = self.seen[name]
        turns = (m.reg('bc') & 255 or 256) if name == 'waits' else 1
        if not s[0] % self.EVERY:
            view = bytes(m.view()[0:0x10000])                                               # not-address: 64K
            regs = [int(v) for v in (m.machine.registers if isinstance(m, Build) else m.R)]
            stop = (m.reg('pc') + 3) & 0xFFFF                                               # not-address: behind the CALL
            s[1] += self._run(CMIOSimulator, view, regs, stop) - self._run(Simulator, view, regs, stop)
            s[2] += turns
        s[0] += 1
        self.t += s[1] / s[2] * turns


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
        if not plain:
            patch.tape_loader(ram)
        q.memory[0:0x10000] = bytes(rom) + bytes(ram)                                   # not-address: 64K
        pages = {'rom0': rom[:PAGE], 'rom1': rom[PAGE:]}
        for b, data in patch.extra_banks.items():
            pages[2 * b], pages[2 * b + 1] = bytearray(data[:PAGE]), bytearray(data[PAGE:])
        self.nx = Next(q, pages, ports, t_line=patch.game.t_line, lines=patch.game.lines, fast=fast)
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
        r, mem, op, last = q.registers, q.memory, q.opcodes, q.registers[25] + 40000000              # not-address: T-states of the game
        op[mem[r[24]]]()
        while r[24] not in stops:
            op[mem[r[24]]]()
            if r[25] > last:
                return None
        return r[24]

    def reg(self, name):
        r = self.machine.registers
        if name in ('bc', 'de', 'hl', 'ix', 'iy'):
            k = REGS.index(name if name in REGS else name + 'h' if name[0] == 'i' else name[0])
            return r[k] << 8 | r[k + 1]
        return r[REGS.index(name)] if name != 'pc' else r[24]

    def view(self):
        return np.frombuffer(bytes(self.machine.memory[0:0x10000]), np.uint8)             # not-address: 64K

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
        self.figures, self.known, self.off, self.shown = [], {}, True, 0          # shown: figures drawn before the last copy
        self.outlined, self.pictures = patch.outline, patch.level.pictures
        self.strange = []
        self.drawn = np.zeros((H, W), bool)     # where a figure stood since the buffer was last alike in both

    def clear(self):
        for f in self.figures:
            self.drawn |= f['solid'][PAD:PAD + H, PAD:PAD + W]
        self.figures, self.off, self.shown = [], False, 0

    def part(self, m, masked):
        get, ix = m.view(), m.reg('ix')
        jr = int(get[self.at['note_mask'] + 0x3C if masked else self.at['note_or'] + 0x2A])           # not-address: the JR's operand
        shift = int(jr < 128)                   # the shifted lines lie behind the JR, the others before it
        base, step = self.WIDTHS['mask' if masked else 'ink'][0 if shift else 1]
        wide, over = divmod(base - (jr - 256 if jr > 127 else jr), step)
        # 16 bits, as the game reckons: a figure that sinks below the window has parts at line 200 (0x0000), which the original draws into the ROM
        at, lines, a = m.reg('bc') - BUFFER & 0xFFFF, m.reg('a'), m.reg('hl')              # not-address: 64K
        if over or not 0 < wide < 8 or at >= 28 * (ROOM[0] - PAD + 64):
            self.strange.append('operand %02X, picture %04X, %d lines at %04X, record %04X kind %02X' % (jr, a, lines, at + BUFFER, ix, get[ix + 6]))
            return
        planes = 2 if masked else 1
        d = np.unpackbits(np.asarray(get[a:a + wide * lines * planes], np.uint8).reshape(lines, wide, planes), axis=1).reshape(lines, 8 * wide, planes) \
            if planes == 1 else np.stack([np.unpackbits(np.asarray(get[a:a + wide * lines * 2], np.uint8).reshape(lines, wide, 2)[:, :, k], axis=1) for k in (0, 1)], 2)
        ink, solid = d[:, :, 0] > 0, d.any(2)
        y, x = divmod(at, 28)                   # not-address: bytes a buffer line
        y, x = y - 64 + PAD, 8 * (x - 4) + 4 * shift + PAD                # not-address: the buffer's hidden lines and columns
        f = next((q for q in self.figures[self.shown:] if q['record'] == ix), None)
        if f is None:
            f = dict(record=ix, sort=self.sorts[int(get[ix + 6]) & 15], ink=np.zeros(ROOM, bool), solid=np.zeros(ROOM, bool), cut=np.zeros(ROOM, bool), ring=np.zeros(ROOM, bool))
            self.figures.append(f)
        self.ringed(f, solid, y, x, get, a, wide, lines, planes)
        if y < 0:
            ink, solid, y = ink[-y:], solid[-y:], 0
        area = f['ink'][y:y + ink.shape[0], x:x + ink.shape[1]]
        ink, solid = ink[:area.shape[0], :area.shape[1]], solid[:area.shape[0], :area.shape[1]]
        area[solid] = ink[solid]                # a part's mask clears what lies under it
        f['solid'][y:y + ink.shape[0], x:x + ink.shape[1]] |= solid

    def ringed(self, f, solid, y, x, get, a, wide, lines, planes):
        """The ring round one part. Drawn with fewer lines than the picture has, it ends there as if it went on: no outline beyond the cut, and
        on its last line the outline of the picture's next row, which the plotter does not get"""
        skip, below = 0, 0
        for pa, w, h, k, _kind in self.pictures:
            if w == wide and k == planes and 0 <= a - pa < w * h * k and not (a - pa) % (w * k):
                skip = (a - pa) // (w * k)
                below = h - skip - lines
        n = wide * planes
        row = lambda at: np.unpackbits(np.asarray(get[at:at + n], np.uint8).reshape(1, wide, planes).transpose(0, 2, 1), axis=2)[0].any(0)          # noqa: E731
        big = np.zeros((lines + 2, solid.shape[1] + 2), bool)
        big[1:-1, 1:-1] = solid
        ring = np.zeros_like(big)
        ring[1:] |= big[:-1]
        ring[:-1] |= big[1:]
        ring[:, 1:] |= big[:, :-1]
        ring[:, :-1] |= big[:, 1:]
        if skip:
            ring[0] = False
            ring[1, 1:-1] |= row(a - n)
        if below > 0:
            ring[-1] = False
            ring[-2, 1:-1] |= row(a + n * lines)
        top, left = y - 1, x - 1
        up, by = max(-top, 0), max(-left, 0)
        ring = ring[up:, by:]
        area = f['ring'][top + up:, left + by:][:ring.shape[0], :ring.shape[1]]
        area |= ring[:area.shape[0], :area.shape[1]]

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
                while q.registers[24] != stop and n < 60000:            # not-address: a step limit
                    q.opcodes[q.memory[q.registers[24]]]()
                    n += 1
                if n == 60000:                                             # not-address: that step limit
                    raise ValueError('the piece plotter does not return')
                got.append(np.frombuffer(bytes(q.memory[BUFFER + 64 * 28:0x10000]), np.uint8).reshape(H, 28)[:, 4:])         # not-address: the window
            dots = np.zeros(ROOM, bool)
            dots[PAD:PAD + H, PAD:PAD + W] = np.unpackbits(~(got[0] ^ got[1]), axis=1) > 0
            self.known[key] = dots
        self.cover(self.known[key])

    def copied(self):
        """What is drawn next comes on top of what the buffer holds (a list drawn again without clean ground). A figure of which no dot,
        outline included, shows through later ones can never be seen again: whatever covers those covers it as well"""
        over = np.zeros(ROOM, bool)
        for f in reversed(self.figures[:]):
            mine = f['solid'] | self.ring(f)
            if self.shown and not (mine & ~over).any():
                self.figures = [q for q in self.figures if q is not f]
            over |= mine
        self.shown = len(self.figures)

    def ring(self, f):
        return f['ring'] & ~f['solid'] & (self.outlined and list(ln.SORTS)[f['sort']] not in ln.BARE)

    def owners(self):
        """Which figure (1, 2, ...) has each dot of the window: the last one drawn there, its outline too"""
        out = np.zeros(ROOM, np.int32)
        for i, f in enumerate(self.figures):
            out[(f['solid'] | self.ring(f)) & ~f['cut']] = i + 1
        return out[PAD:PAD + H, PAD:PAD + W]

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
            look[self.ring(f)] = ln.OUTLINE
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
        self.timed = {a: k for k in ('waits', 'copies') for a in (at[k] if isinstance(at[k], list) else [at[k]])}          # the original alone
        self.model, self.alone = Model(patch), {at['piece']: 'piece', at['text']: 'text'}          # stops of the original alone: before the CALL
        self.skip = [(a, a + len(new)) for a, _o, new in patch.sites]
        self.before = None
        self.build, self.fast, self.pass_at, self.keep = None, fast, None, keep
        self.residue, self.ground = np.zeros((H, W), bool), {}       # ground: {address: how the two differ in the ground saved there}
        self.late = 0
        self.due, self.differ, lv = [], None, patch.level
        # the CALL of the routine that saves the ground: the site itself, or before it (an effect stands at the site then)
        self.saves = next(a for a in (at['begin'], at['begin'] - 3, at['begin'] - 6) if lv.get(a) == b'\xcd' and lv.get(lv.word(a + 1) + 6, 2) == b'\xdd\x21')     # not-address: LD IX
        self.records = lv.word(lv.word(self.saves + 1) + 8)                               # not-address: LD IX,records in that routine
        if self.saves != at['begin']:
            self.resume[self.saves] = 'ground'
            self.stops.add(self.saves)
        self.own, self.seen = lookcheck.Own(), spritecheck.Passes()
        self.times, self.figures, self.spoil = [], collections.Counter(), False
        self.ula = Ula(patch.game)
        self.cells = [0, 0]                     # colour cells of the window looked at; those the build colours unlike the original

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + info)

    def hit(self, n, m):
        self.frame, pc = n, m.reg('pc')
        if pc in self.timed:                    # the original's CALL of its wait or copy: what the ULA holds it up there
            self.ula.note(m, self.timed[pc])
            if pc not in self.stops:
                return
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
            if self.model.strange:
                self.fail('a part of no known width', self.model.strange.pop())
        elif name in ('begin', 'clear', 'lives page'):
            self.model.clear()
            if name == 'begin' and got == pc:
                self.left_behind(m)
        elif name == 'ground' and got == pc:
            self.know_ground(m.view(), b.view())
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
            self.model.copied()
        elif name == 'dissolved':
            self.late = b.nx.c['sprites changed while the beam is in the window']         # the dissolve goes through the window at its own speed
            self.compare(m)
        self.before = name

    def know_ground(self, mem, other):
        """The routine called at or shortly before `begin` saves the ground under every figure, drawn in this pass or not: record +0x15 is not 0xFF; +0x0B:
        column, line, the box's address; the box: bytes wide, character rows (low four bits), the bytes of the buffer. Where the buffers differ,
        the boxes must"""
        rec = self.records
        while mem[rec] != 0xFF:                 # not-address: the end of the list
            if mem[rec + 0x15] != 0xFF:         # not-address: the record's form
                self.due.append(int(mem[rec + 0x0B]) | int(mem[rec + 0x0C]) << 8)         # not-address: the record's form
            rec += 22                           # not-address: bytes a record
        self.differ = mem[BUFFER:].astype(int) ^ other[BUFFER:]

    def settle(self, mem):
        """Behind the saving (at the copy): which bytes of the boxes must differ, and how"""
        for a in self.due:
            col, line, box = int(mem[a]), int(mem[a + 1]), int(mem[a + 2]) | int(mem[a + 3]) << 8
            wide, rows = int(mem[box]) & 15, int(mem[box + 1]) & 15                       # not-address: the box
            at = 28 * line + (col - 256 if col > 127 else col)                            # not-address: the buffer's form
            for y in range(8 * rows):
                for x in range(wide):
                    k = at + 28 * y + x
                    self.ground[box + 2 + y * wide + x] = int(self.differ[k]) if 0 <= k < len(self.differ) else 0          # not-address: as above
        self.due = []

    def left_behind(self, m):
        """Before a pass draws, the two buffers hold the ground. Where a figure stuck out of the box of ground the game had saved, the original
        still has its dots there and saves them as ground: a flaw of the original; no figure is ever in the build's buffer. Allowed only where
        a figure stood"""
        A, B = (np.unpackbits(np.frombuffer(bytes(q[BUFFER + 64 * 28:0x10000]), np.uint8).reshape(H, 28)[:, 4:], axis=1)
                for q in (m.view(), self.build.machine.memory))                           # not-address: 64K, the buffer's form
        self.residue = A != B
        if self.saves == self.patch.level.at['begin']:
            self.know_ground(m.view(), self.build.view())
        if not self.residue.any():
            self.model.drawn[:] = False
            return
        self.c['passes with dots the original left behind'] += 1
        if (self.residue & ~self.model.drawn).any():
            self.fail('the ground differs where no figure stood', int((self.residue & ~self.model.drawn).sum()))

    def copied(self, n, m):
        b = self.build
        if self.spoil and self.due:             # a planted fault: one wrong byte in a box of ground the game has just saved
            mem = b.machine.memory
            box = mem[self.due[0] + 2] | mem[self.due[0] + 3] << 8
            mem[box + 2] ^= 0xFF
            self.spoil = False
        A, B = bytes(m.view()), bytes(b.machine.memory[0:0x10000])                        # not-address: 64K
        a, q = np.frombuffer(A, np.uint8), np.frombuffer(B, np.uint8)
        d = np.nonzero(a[RAM + 6912:BUFFER] != q[RAM + 6912:BUFFER])[0] + RAM + 6912          # not-address: behind the screen
        d = [int(x) for x in d if not any(lo <= x < hi for lo, hi in self.skip)]
        self.settle(a)
        saved = [x for x in d if self.ground.get(x, 0) == A[x] ^ B[x]]
        self.c['passes with such dots in the saved ground'] += bool(saved)
        self.c['bytes of them'] += len(saved)
        d = [x for x in d if self.ground.get(x, 0) != A[x] ^ B[x]]
        if d:
            self.fail('memory', ' '.join('%04X:%02X/%02X for %02X' % (x, A[x], B[x], self.ground.get(x, 0)) for x in d[:6]))
        live = m.reg('sp')
        if A[live:0x10000 - H * 28] != B[live:0x10000 - H * 28]:                              # not-address: the buffer's window lines
            self.fail('stack')
        k = b.nx.c['sprites changed while the beam is in the window']
        if self.late != k:
            self.fail('sprites changed while the beam is in the window')
        self.late = k
        self.compare(m)
        a, q = (np.frombuffer(bytes(v), np.uint8)[CELLS] for v in (m.view(), b.machine.memory[0:0x10000]))          # not-address: 64K
        self.cells[0] += a.size
        self.cells[1] += int((a != q).sum())
        self.times.append((n, (m.nx.now() if isinstance(m, Build) else sim.T(m)) + self.ula.t, b.nx.now()))

    def compare(self, m):
        """The window with its sprites against the original's"""
        b, n = self.build, self.frame
        ink, own = window(m.view()), window(b.machine.memory[0:0x10000])                  # not-address: 64K
        layer, kind = b.layer()
        if b.outside:
            self.fail('sprite dots outside the window', b.outside)
        see = np.where(layer == 0, own, layer == ln.BODY)
        wrong = (see != ink) & (layer != ln.OUTLINE)
        left = wrong & self.residue
        self.c['dots the original left behind'] += int(left.sum())
        wrong &= ~self.residue
        if wrong.any():
            y, x = np.nonzero(wrong)
            self.fail('dots', int(wrong.sum()), 'x %d-%d y %d-%d' % (x.min(), x.max(), y.min(), y.max()))
        if not self.model.off:                  # ring, inside, order and colour too
            must, sort = self.model.layer()
            other = (must != layer) | (sort != kind) & (must > 0)
            self.c['copies held against the model'] += 1
            self.looks(ink, layer, must)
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

    def looks(self, ink, layer, must):
        """Every figure the original shows has its sprite; and (every eighth copy) its body dots are the original's own lit dots"""
        owner, names = self.model.owners(), list(ln.SORTS)
        body = (must == ln.BODY) | (must == ln.INSIDE)
        shown, have = [], []
        for i, f in enumerate(self.model.figures):
            mine = body & (owner == i + 1) & ~self.residue
            if not mine.any():
                continue
            shown.append(i)
            if ((layer[mine] == ln.BODY) | (layer[mine] == ln.INSIDE)).any():
                have.append(i)
            if not self.c['copies held against the model'] % 8:
                got, want = (set(zip(*(v.tolist() for v in np.nonzero(mine & x)[::-1]))) for x in (layer == ln.BODY, ink > 0))
                self.own.add(self.frame, names[f['sort']], got, want)
        self.seen.add(self.frame, shown, have)

    def flag(self, name, size=1):
        y, nx = self.patch.syms, self.build.nx
        page = nx.pages[ln.HOOK_PAGE] if nx.slots[0] != ln.HOOK_PAGE else self.build.machine.memory
        return int.from_bytes(bytes(page[y[name]:y[name] + size]), 'little')


def verify(patch, path, stop=None, collect=0, progress=None, fast=8.0, keep=None, tally=None, spoil=False):
    """-> (Counter, examples). tally: (lookcheck.Own, spritecheck.Passes) that gather over several recordings; spoil: a planted fault in the
    ground the game saves"""
    from . import rzx, z80tonex as zt
    import os
    import tempfile
    if patch.art is None:
        with tempfile.TemporaryDirectory() as tmp:
            z = os.path.join(tmp, 's.z80')
            rzx.extract_z80(path, z)
            patch.apply(zt.load_snapshot(z))
    chk = Checker(patch, path, fast, keep)
    chk.spoil = spoil
    if tally:
        chk.own, chk.seen = tally
    first = sim.openstart(path)
    chk.build = Build(patch, first, chk.ports, fast)
    verify.last = chk
    chk.frame = 0
    each = (lambda n, m: progress(n, chk.c) if not n % 2000 else None) if progress else None            # not-address: frames
    _m, n, err = sim.walk(path, chk.stops | set(chk.alone) | set(chk.timed), chk.hit, each=each, last=stop)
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

def press(b, key):
    """No recording: the key a second after now, for one and a half seconds"""
    t, (row, bit) = b.nx.now(), sim.KEYBITS[key]
    # not-address: the port's low byte, a second of T
    b.nx.keys = lambda port: 0xFF & ~(bit if port & 1 == 0 and not port >> 8 & 1 << row and 1 < (b.nx.now() - t) / 3.5e6 < 2.5 else 0)


def play(patch, b, n, passes, c, key='0'):
    """The build plays level n on its own for so many copies"""
    if key:
        press(b, key)
    stop = {a + 3 for a in patch.levels[n - 1].at['copies']}
    for _ in range(passes):
        if b.to(stop) is None:
            c['the level stands still!'] += 1
            break
        c['copies of a level'] += 1
        ink, (layer, _k) = window(b.machine.memory[0:0x10000]), b.layer()                   # not-address: 64K
        c['copies with figures'] += bool((layer == ln.BODY).any())
    return c


def level_step(patch, b, n, blocks, passes=40, after='0', c=None):
    """The build's machine in level n is sent to the level's end: it must fetch the next block from its pages, patch it and play it.
    blocks: the tapes' six level blocks (what must arrive); after: the key that begins the next level, pressed a second after its start. -> Counter"""
    c = collections.Counter() if c is None else c
    q, nxt = b.machine, patch.levels[n % patch.game.levels]
    press(b, 'SPACE')                               # the loader asks for this key before it reads the tape
    q.registers[24] = patch.levels[n - 1].at['end']
    entry = patch.game.entry
    if b.to({entry}) != entry:
        c['the next level never starts!'] += 1
        return c
    want = bytearray(blocks[n % patch.game.levels])
    for a, _old, new in nxt.sites(patch.syms):
        want[a - ln.START:a - ln.START + len(new)] = new
    got = bytes(q.memory[ln.START:ln.START + ln.LENGTH])
    c['bytes loaded'] += ln.LENGTH
    c['bytes of the next level wrong!'] += sum(x != y for x, y in zip(got, want))
    c['sprites left on show!'] += sum(1 for s in b.nx.attrs if s[3] & 0x80)
    return play(patch, b, n % patch.game.levels + 1, passes, c, after)


def level_change(patch, path, passes=40, after='0'):
    """The build alone from the start of the patch's level (path: a recording or a snapshot of it) through one change. -> (Counter, the machine)"""
    b = Build(patch, sim.openstart(path), b'')
    return +level_step(patch, b, patch.level.n, [lv.block for lv in patch.levels], passes, after), b


def forced(patch, path, copies, values, more=60, keep=None):
    """Both machines from the recording's start; behind copy number `copies` the same bytes [(address, value)] go into both and no key is
    held any more: death, the page with the lives, game over. -> (Counter, examples)"""
    chk = Checker(patch, path, keep=keep)
    a = Build(patch, sim.openstart(path), chk.ports, plain=True)
    b = chk.build = Build(patch, sim.openstart(path), chk.ports)
    end = copies + more
    while chk.c['copies'] < end and not chk.c['stopped!']:
        if a.to(chk.stops | set(chk.alone) | set(chk.timed)) is None:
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
    dot, at = np.unpackbits(d[rows], axis=1), d[RAM + 6144:RAM + 6912].reshape(24, 32).repeat(8, 0).repeat(8, 1)              # not-address: the screen's colour bytes
    v = np.where(dot == 1, at & 7, at >> 3 & 7)
    level = np.where(at & 64, 255, 182)
    out = np.stack([np.where(v >> k & 1, level, 0) for k in (1, 2, 0)], 2).astype(np.uint8)
    layer, kind = b.layer()
    pal = ln.palettes()
    for y, x in zip(*np.nonzero(layer)):
        p = pal[16 * int(kind[y, x]) + int(layer[y, x])]
        out[y, x] = (p >> 5) * 255 // 7, (p >> 2 & 7) * 255 // 7, (p & 3) * 85
    Image.fromarray(out).resize((256 * scale, 192 * scale), 0).save(path)


# ---- unit cases: every picture, both ways round, at the window's edges -------------------------------------------------------

UNIT_EX = {}
PLACES = ('left', 'left half', 'middle', 'middle half', 'right half', 'right', 'top', 'bottom')
MIXED = 5                                       # figures a case, each at another place


def turned(data, w, planes):
    """A picture's bytes mirrored as the game does it in place"""
    d = np.frombuffer(bytes(data), np.uint8).reshape(-1, w, planes)[:, ::-1]
    return np.packbits(np.unpackbits(d.reshape(-1, 1), axis=1)[:, ::-1], axis=1).tobytes()


def _place(where, w, h):
    """(dot x, line y, lines left out above, lines drawn)"""
    x = {'left': -8 * w + 4, 'left half': -4, 'middle': 88, 'middle half': 92, 'right half': W - 8 * w + 4, 'right': W - 4}.get(where, 40)    # not-address
    skip = h // 2 if where == 'top' and h > 1 else 0
    y = 0 if where == 'top' else H - (h + 1) // 2 if where == 'bottom' else 20 if PLACES.index(where) % 2 else 92          # not-address: lines
    return x, y, skip, min(h - skip, H - y)


def unit_tests(patch, path, sample=1, enough=None, fast=8.0, rounds=1, moved=False):
    """Original and build draw the same pictures over the same ground and copy; path: a recording of the patch's level (its start state).
    sample: every n-th case. rounds: the list drawn and copied so often without clean ground between; moved: one figure elsewhere each time.
    -> Counter"""
    chk = Checker(patch, path, fast)
    chk.frame = 0
    a, b = Build(patch, sim.openstart(path), b'', fast, plain=True), Build(patch, sim.openstart(path), b'', fast)
    chk.build, at, c = b, patch.level.at, chk.c
    c['unit cases'], c['unit pictures'] = 0, 0
    UNIT_EX.clear()
    stub, rec, ground = 0x5AC0, 0x5AC8, np.random.RandomState(2).randint(0, 256, 0x10000 - BUFFER - 64 * 28, np.uint8).tobytes()          # not-address: free bytes for the case
    sp = a.reg('sp') - 32
    num = {list(ln.SORTS)[s]: k for k, s in reversed(list(enumerate(patch.level.sorts())))}
    todo = [(p, t) for p in patch.level.pictures for t in (0, 1)]
    step = -(-len(todo) // MIXED)               # a case: pictures from far apart in the list, each at another place, so that none meets
    cases = [[q + (PLACES[(k + j) % len(PLACES)],) for j, q in enumerate(todo[i::step])] for k in range(len(PLACES)) for i in range(step)][::sample]
    whole = (a.machine, b.machine)

    def go(pc, name):
        for q in whole:
            q.memory[stub:stub + 3] = b'\xc3' + pc.to_bytes(2, 'little')
            q.registers[24], q.registers[12] = stub, sp
            q.memory[sp:sp + 2] = at['copies'][0].to_bytes(2, 'little')
        n = c[name]
        for _ in range(20):
            if a.to(chk.stops | set(chk.alone)) is None:
                chk.fail('stopped')
                return
            chk.hit(c['unit cases'], a)
            if c['stopped!'] or c[name] > n:
                return

    def out():
        """The routine runs to its RET, which goes to the copy: stop there"""
        for q in whole:
            n = 0
            while q.registers[24] != at['copies'][0] and n < 40000:                  # not-address: a step limit
                q.opcodes[q.memory[q.registers[24]]]()
                n += 1
            if n == 40000:                                                            # not-address: that step limit
                chk.fail('the plotter does not return')
    for case in cases:
        keep = [bytes(q.memory[RAM:0x10000]) for q in whole]                              # not-address: 64K
        for q in whole:
            q.memory[0x10000 - len(ground):0x10000] = ground                              # not-address: 64K
        go(at['clear'], 'clear')                                                      # the list is empty behind it
        for q in whole:
            q.memory[0x10000 - len(ground):0x10000] = ground                              # not-address: 64K
        for again in range(rounds):
            for i, ((pa, w, h, planes, kind), turn, where) in enumerate(case):
                x, y, skip, lines = _place(where, w, h)
                if moved and again and where.startswith('middle'):
                    y -= 3 * again
                ix, size, sort = rec + 8 * i, w * h * planes, kind if kind in num else 'ninja'
                here = a.machine.memory
                if turn and not again:
                    data = turned(here[pa:pa + size], w, planes)
                    for q in whole:
                        q.memory[pa:pa + size] = data
                        q.memory[pa - 2] ^= 0x80
                if turn and where == 'top' and any(pa < q[0] < pa + size for q in patch.level.pictures):
                    skip, lines = 0, min(h, H - y)              # a list inside a list: the game turns both, this case only the one
                shift = x >> 2 & 1
                base, by = Model.WIDTHS['mask' if planes == 2 else 'ink'][0 if shift else 1]
                place = at['note_mask'] + 0x3C if planes == 2 else at['note_or'] + 0x2A                 # not-address: the JR's operand
                buf = BUFFER + 28 * (64 + y) + (x >> 3) + 4                                   # not-address: the buffer's form
                for q in whole:
                    q.memory[ix:ix + 8] = bytes((0, 0, 0, 0, x & 7, 0, num.get(sort, 0), 0))
                    q.memory[place] = base - by * w & 255
                    q.memory[at['note_mask'] + 0x88 if planes == 2 else at['note_or'] + 0x5A] = 0x1D - w - shift             # not-address: the step to the next line
                    q.registers[4], q.registers[5] = 0x5C, 0                                  # not-address: the shift tables' page
                    r = q.registers
                    r[0], r[2], r[3], r[8], r[9] = lines, buf >> 8, buf & 255, ix >> 8, ix & 255
                    r[6], r[7] = divmod(pa + skip * w * planes, 256)                          # not-address: HL
                name = 'note_mask' if planes == 2 else 'note_or'
                go(at[name], name)
                if c['stopped!']:
                    break
                out()
                if bytes(b.machine.memory[0x10000 - len(ground):0x10000]) != ground:          # not-address: 64K
                    chk.fail('a figure is drawn into the buffer too', '%04X' % pa)
                c['unit pictures'] += 1
            if rounds == 1 and c['unit cases'] & 1 and not c['stopped!']:                  # a letter over a figure
                for q in whole:
                    q.memory[rec + 48] = 0xC1                                             # not-address: a letter, the last of its text
                    r = q.registers
                    r[2], r[3], (r[6], r[7]) = 64 + 24, 4 + 12, divmod(rec + 48, 256)     # not-address: line, column, HL
                go(at['text'] - 2, 'text')      # not-address: its two PUSHes
                out()
            if not c['stopped!']:
                go(at['copies'][0], 'copies')
            if c['stopped!']:
                break
            if chk.flag('v_over'):
                chk.fail('a list was full')
        c['unit cases'] += 1
        for q, was in zip(whole, keep):
            q.memory[RAM:0x10000] = was                                                   # not-address: 64K
        if c['stopped!'] or enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough:
            break
    UNIT_EX.update(chk.ex)
    return +c


def rom_own(patch):
    """The alternate ROM image 1 is the machine's own ROM (the 128K's ROM 1, the 48K's ROM) but for the tape routine's entry and the hooks.
    The game copies ROM bytes to the screen (0x004B, 0x004C among them: the ROM interrupt's call, not alike in the two), so every other byte
    has to be the original's."""
    from skoolkit import ROM48, ROM128, read_bin_file
    own = bytes(read_bin_file(ROM128[1] if patch.game.is128 else ROM48, 16384))   # not-address: bytes of a ROM
    img = patch.altrom_low[1] + patch.page
    ours = set(range(ln.ROM_LOAD, ln.ROM_LOAD + 4))
    at = patch.syms['ROM_ORG']
    ours |= set(range(at, at + len(patch.rom_code)))
    c = collections.Counter({'ROM bytes held against the %s' % ('128K\'s ROM 1' if patch.game.is128 else '48K\'s ROM'): len(own) - len(ours)})
    wrong = ['%04X' % a for a in range(len(own)) if img[a] != own[a] and a not in ours]
    if wrong:
        c['ROM bytes not the ROM\'s own!'] = len(wrong)
    return c, {'ROM bytes not the ROM\'s own': wrong}


def negatives(tape, game=ln.LN2):
    """[(name, a broken build, how it must be found: 'unit' or the recording)]: one for each hook, for each step of the drawing, and for the ground the game saves, and one for the time it gives back"""
    def P(**k):
        return ln.Patch(tape, game=game, **k)
    y = ln.load_profile()['hooks']['syms']
    at = lambda name, n=0: (name, n)                                                      # noqa: E731
    first = ln.Patch(tape, game=game).levels[0]
    out = [('%s: the game\'s own code there' % n, P(drop=(n,)), how) for n, how in (
        ('note_or', 'unit'), ('note_mask', 'unit'), ('piece', 'play'), ('begin', 'play'), ('clear', 'unit'), ('text', 'unit'),
        ('copies', 'play'), ('dissolve', 'death'), ('lives', 'death'))]
    # those of the fourth byte are never run: no picture of one plane is wider than three bytes
    out += [('one of the 36 changed bytes left (%s)' % n, P(old=(first.changes[k],)), 'unit') for k, n in ((1, 'ink'), (6, 'ink, half a cell on'), (-1, 'mask'))]
    out += [('nothing is cut by the scenery', P(poke={at('figure.p_cov'): bytes(3)}), 'play'),
            ('a list drawn again stays twice', P(poke={at('h_copy'): bytes(3)}), 'again'),
            ('sprites change while the beam draws them', P(poke={at('h_copy.p_show'): bytes((0xCD,))}), 'play'),
            ('a picture that lies inside another is not told apart', P(poke={at('lookup.bad'): b'\xc3' + int(y['lookup.ok'], 16).to_bytes(2, 'little')}), 'nested'),
            ('a wrong byte in the ground the game saved', P(), 'ground'),
            ('a turned picture drawn as it was', P(poke={at('part.p_turn'): bytes(3)}), 'unit'),
            ('sprites a line too low', P(poke={at('tile.p_y', 1): bytes([(ln_y(y) + 1) & 255])}), 'unit'),
            ('R is one off behind a part', P(poke={at([k for k in y if k.endswith('.p_r')][0], 1): b'\x6c'}), 'unit')]
    low = P()
    page, held = low.altrom_low
    low.altrom_low = page, held[:0x4B] + (b'\xbf\x02' if game.is128 else b'\x6e\x38') + held[0x4D:]      # not-address: the other machine's operand
    out.append(('the ROM\'s two bytes at 0x004B put back wrong', low, 'rom'))
    out.append(('the wait\'s and the copy\'s time without the ULA\'s waits', P(poke={'budget': game.budget(4107, 58596)}), 'pace'))        # not-address: T-states of the game
    return out


def planted(tape, path, level1, say=print, only=None, game=ln.LN2):
    """Every build of negatives() must be found. path: a recording of level 1; level1: a function that puts the start state into a patch.
    -> {name: found}"""
    outcomes = {}
    for name, patch, how in negatives(tape, game):
        if only and only not in name:
            continue
        level1(patch)
        if how == 'rom':
            c, ex = rom_own(patch)
        elif how == 'unit':
            c, ex = unit_tests(patch, path, sample=7, enough=1), UNIT_EX
        elif how == 'again':
            c, ex = unit_tests(patch, path, sample=40, enough=1, rounds=3), UNIT_EX
        elif how == 'nested':
            c, ex = unit_tests(patch, path, sample=2, enough=1), UNIT_EX
        elif how in ('play', 'ground'):
            c, ex = verify(patch, path, stop=900, spoil=how == 'ground')        # not-address: frames
        elif how == 'pace':                     # the build gives back less time than the original takes: it must show as too fast
            c, ex = verify(patch, path, stop=900)                                           # not-address: frames
            pace = ln.thirds(verify.last.times)
            if not ln.pace_ok(pace):
                c['pace outside the range!'] += 1
                ex['pace outside the range'].append(', '.join('%.4f' % v for v in pace))
        else:                                   # no lives left: death, the dissolve, the page with the lives
            c, ex = forced(patch, path, 60, [(patch.level.at['energy'], 0x80)], 40)
        found = [k for k, v in c.items() if k.endswith('!') and v]
        outcomes[name] = bool(found)
        say('  %-60s %s' % (name, 'found: %s %s' % (found[0], str(ex[found[0][:-1]][:1])[:110]) if found else 'NOT FOUND'))
    return outcomes


def ln_y(syms):
    """The constant of the line the sprites start at, from the built page"""
    code = bytes.fromhex(ln.load_profile()['hooks']['code'])
    return code[int(syms['tile.p_y'], 16) + 1]
