"""The original game under the design checker (nexclash/designcheck.py): replay a recording or run freely, stop at addresses,
mark every byte run, read and written. SkoolKit's compiled CSimulator does the work; nothing here knows a game.

    m = openstart(path)                      the state a recording (or snapshot) starts from: an M
    walk(path, stops, hit, c, each)          hit(frame, m) BEFORE the instruction at each stop runs; each(frame, m) after each frame's
                                             interrupt; either may return True to end -> (m, frames, None or why it broke off)
    play(m, frames, stops, hit, keys)        the same without a recording; keys(frame) -> the keys held
    Cov()                                    marks of a run: ex, rd, wr (0 / 1), nch (changes of value), wpc / rpc (last writer / reader),
                                             rom_reads {pc: {offset}}, rom_entries {offset: {pc it came from}}

One memory for both machines: M.mem is a live numpy view of 0x28000 bytes, bank n at n * 0x4000, then ROM (the 48K's, or the 128K's
ROM 1) at 0x20000 and the 128K's ROM 0 at 0x24000. A 48K game has banks 5, 2 and 0 and its paging locked. Cost of a pass over
2,000 frames: about 0.1 s with nothing watched, 2 s with stops, 5 s with a Cov.
"""
import zlib

import numpy as np
from skoolkit import CCMIOSimulator, CSimulator, read_bin_file
from skoolkit.pagingtracer import ROM128, ROMS, Memory
from skoolkit.rzxplay import InputRecording, parse_rzx
from skoolkit.simutils import ROM48, from_snapshot
from skoolkit.snapshot import Snapshot

from . import floatbus
from .simrun import KEMPSTON, ROWS

SIZE = 0x28000                                   # 8 banks and two ROMs
SP, PC, CLOCK, IFF, HALT = 12, 24, 25, 26, 28
NAMES = {n: i for i, n in enumerate('a f b c d e h l ixh ixl iyh iyl'.split())}
NAMES.update({'sp': SP, 'i': 14, 'r': 15, 'pc': PC})
NAMES.update({'^' + n: 16 + i for i, n in enumerate('a f b c d e h l'.split())})
PAIRS = {'af': ('a', 'f'), 'bc': ('b', 'c'), 'de': ('d', 'e'), 'hl': ('h', 'l'), 'ix': ('ixh', 'ixl'), 'iy': ('iyh', 'iyl')}
PAIRS.update({'^' + p: ('^' + a, '^' + b) for p, (a, b) in list(PAIRS.items())[:4]})
KEYBITS = {k: (row, 1 << i) for row, ks in ROWS.items() for i, k in enumerate(ks)}


class _Stop(Exception):
    """A hit() ended the run; the instruction at the stop has not run."""


class Desync(Exception):
    pass


class _Memory(Memory):
    """SkoolKit's 128K memory over one block of bytes, so that Python sees every byte the compiled core writes."""

    def __init__(self, block, out7ffd):
        v = memoryview(block)
        self.roms = (v[0x24000:0x28000], v[0x20000:0x24000])
        self.banks = [v[b * 0x4000:(b + 1) * 0x4000] for b in range(8)]
        self.memory = [None, self.banks[5], self.banks[2], None]
        self.machine = '128K'
        self.out7ffd(out7ffd)

    def convert(self):
        """The core would take copies here: it gets the views themselves."""


# T-states a line, a frame, lines before the first line of the picture
TIMES = {'48K': (224, 69888, 64), '128K': (228, 70908, 63), 'Pentagon': (224, 71680, 80)}


class M:
    """One machine. Registers by name (a, hl, ^bc, ixh ...), memory by CPU address."""

    def __init__(self, block, registers, out7ffd, is128, seven=None):
        self.block, self.is128 = block, is128
        self.mem = np.frombuffer(block, np.uint8)
        self.out7ffd = out7ffd if is128 else 0
        self.memory = _Memory(block, out7ffd if is128 else 0x30)
        self.sim = CSimulator(self.memory, config={'int_active': 0})
        self.sim.set_tracer(self)
        self.R = self.sim.registers
        for i, v in enumerate(registers):
            self.R[i] = v
        self.base = self.t0 = self.frame = 0            # T before this frame, T at its start, frames run
        self.fetches, self.fc, self.left = 0, 0, 0      # before this frame, this frame's, what is left of them
        self.data, self.at, self.end = b'', 0, 0        # the recording's port values of this frame
        self.held = None                                # {half row: bits}: a free run; None: the recording answers
        self.kemp = 0
        self.chip, self.chip_at = [0] * 16, 0                 # the 128K's sound chip: its registers read back (a game may keep a mark there)
        self.slots = None
        self.last = None                                # the address of the last instruction run, None: not known
        self.pentagon = False
        self.map()

    @property
    def times(self):
        """-> (T a line, T a frame, lines before the picture) of the machine the state was made on"""
        return TIMES['Pentagon' if self.pentagon else '128K' if self.is128 else '48K']

    def map(self):
        n = self.out7ffd
        self.slots = [0x20000 + (0x4000 if self.is128 and not n & 16 else 0), 5 * 0x4000, 2 * 0x4000, (n & 7 if self.is128 else 0) * 0x4000]

    # --- the ports, as SkoolKit's rzxplay answers them ---
    def read_port(self, registers, port):
        if self.held is None:
            if self.at >= self.end:
                raise Desync('port readings exhausted')
            self.at += 1
            return self.data[self.at - 1]
        if port & 1 == 0:
            v = 0xFF
            for row, bits in self.held.items():
                if (port >> 8) & (row ^ 0xFF) == 0:
                    v &= ~bits
            return v
        if port & 0xFF == 0x1F:
            return self.kemp
        if self.is128 and port & 0xC002 == 0xC000:
            return self.chip[self.chip_at] if self.chip_at < 16 else 0xFF
        bus = None if self.pentagon else floatbus.read(registers, port, self.memory, registers[CLOCK], '128K' if self.is128 else '48K')
        return 0xFF if bus is None else bus

    def write_port(self, registers, port, value, offset=0):
        if port & 0xC002 == 0xC000:
            self.chip_at = value
        elif port & 0xC002 == 0x8000 and self.chip_at < 16:
            self.chip[self.chip_at] = value
        if self.is128 and port & 0x8002 == 0 and not self.out7ffd & 32:
            self.memory.out7ffd(value)
            self.out7ffd = value
            self.map()

    # --- registers and memory ---
    def reg(self, n, v=None):
        n = n.lower()
        if n in PAIRS:
            h, lo = (NAMES[x] for x in PAIRS[n])
            if v is None:
                return int(self.R[h]) << 8 | int(self.R[lo])
            self.R[h], self.R[lo] = v >> 8 & 255, v & 255
            return None
        if v is None:
            return int(self.R[NAMES[n]])
        self.R[NAMES[n]] = v
        return None

    def ph(self, a):
        return self.slots[a >> 14] + (a & 0x3FFF)

    def peek(self, a):
        return self.block[self.ph(a & 0xFFFF)]

    def peekw(self, a):
        return self.peek(a) | self.peek(a + 1) << 8

    def poke(self, a, *v):
        for k, x in enumerate(v):
            self.block[self.ph(a + k & 0xFFFF)] = x

    def view(self):
        """64K as the CPU sees it now (a copy)."""
        return np.concatenate([self.mem[b:b + 0x4000] for b in self.slots])

    def scr(self, bank=None):
        """The screen shown now, a live view: bank 7 when a 128K game shows that one."""
        if bank is None:
            bank = 7 if self.out7ffd & 8 else 5
        return self.mem[bank * 0x4000:bank * 0x4000 + 6912]

    def copy(self):
        m = M(bytearray(self.block), self.R, self.out7ffd, self.is128)
        m.base, m.t0, m.frame, m.fetches = self.base, self.t0, self.frame, self.fetchno()
        m.held, m.kemp = dict(self.held) if self.held is not None else None, self.kemp
        m.last, m.pentagon = self.last, self.pentagon
        m.chip, m.chip_at = list(self.chip), self.chip_at
        return m

    def fetchno(self):
        """Opcode fetches so far (what the R register counts), up to the instruction about to run."""
        return self.fetches + self.fc - self.left

    def keys(self, *ks):
        self.held, self.kemp = {}, 0
        for k in ks:
            k = {'SHIFT': 'CAPS'}.get(k, k)
            if k.startswith('K:'):
                self.kemp |= next(b for n, b in KEMPSTON.items() if n.startswith(k))
            else:
                row, b = KEYBITS[k]
                self.held[row] = self.held.get(row, 0) | b

    def irq(self, c=None):
        """What follows a frame: HALT is left and an enabled interrupt taken. A HALT the frame ended just before has not run yet: the
        interrupt returns to it (skoolkit.rzxplay asks the same of the last instruction run)."""
        pc, last = int(self.R[PC]), self.last
        self.last = None
        if self.R[IFF]:
            if self.peek(pc) == 0x76 and last in (None, pc):
                if isinstance(c, Cov):
                    c.woken(self, pc)
                self.R[PC] = pc = pc + 1 & 0xFFFF
            if self.sim.accept_interrupt(self.R, self.memory, 0) is not False and c is not None:
                c.interrupt(self, pc)

    def runT(self, t, c=None, stop=-1):
        """Run up to t T-states with no interrupt; True when `stop` was reached."""
        end = T(self) + t
        self.keys_idle()

        def hit(m, pc):
            return pc == stop or T(m) >= end
        while T(self) < end:
            try:
                self.run(60000, None, hit, c)
            except _Stop:
                return self.reg('pc') == stop
        return False

    def keys_idle(self):
        if self.held is None:
            self.held = {}

    def call(self, a, c=None, t=20 * 69888, **r):
        """Call routine a as the game would, registers by name; True when it returned."""
        for k, v in r.items():
            self.reg(k, v)
        sp = self.reg('sp') - 2 & 0xFFFF
        self.reg('sp', sp)
        self.poke(sp, 3, 0)
        self.reg('pc', a)
        return self.runT(t, c, stop=3)

    def run(self, n, stops, hit, c=None):
        """n opcode fetches. hit(m, pc) before each instruction at an address of the set `stops` (None: at each); True raises _Stop."""
        self.fc = self.left = n
        R, step = self.R, c.step(self) if c is not None else None

        def before(pc):
            if (stops is None or pc in stops) and hit(self, pc):
                raise _Stop
            if step:
                step(R[PC])                              # a hit may have moved the PC

        def trace(fc, pc, t0):                           # after an instruction = before the next one
            self.last = pc
            if 0 < fc <= n:                              # a last instruction of two fetches with one left wraps the count: the next frame asks
                pc = R[PC]
                if step or stops is None or pc in stops:
                    self.left = fc
                    before(pc)
        try:
            if stops is None or stops or step:
                before(int(R[PC]))
                last = self.sim.exec_frame(n, None, trace)
            else:
                last = self.sim.exec_frame(n, None, None)
            self.last = last
            self.left = 0
        finally:
            if c is not None:
                c.settle(self.block)
            self.fetches += self.fc - self.left
            self.fc = self.left = 0
        return last

    def contended(self, on):
        """Between two frames: from here on T holds the ULA's waits (48K and 128K timing), or no longer. Three times as slow."""
        was = self.R
        self.sim = (CCMIOSimulator if on else CSimulator)(self.memory, config={'int_active': 0, 'frame_duration': 70908 if self.is128 else 69888})
        self.sim.set_tracer(self)
        self.R = self.sim.registers
        for i in range(min(len(was), len(self.R))):
            self.R[i] = was[i]

    def newframe(self):
        self.base += int(self.R[CLOCK])
        self.R[CLOCK] = 0
        self.t0 = self.base
        self.frame += 1

    def slow(self, clock):
        """This state as SkoolKit's CCMIOSimulator, a 48K with the ULA's waits in 0x4000-0x7FFF; clock: T since the interrupt."""
        s = CCMIOSimulator(bytearray(self.view().tobytes()), config={'frame_duration': 69888, 'int_active': 0})
        for i, v in enumerate(self.R):
            s.registers[i] = v
        s.registers[CLOCK] = clock
        s.set_tracer(self)
        return s


def T(m):
    """T-states since the start of the run."""
    return m.base + int(m.R[CLOCK])


# --- what an instruction reads and writes ---------------------------------------------------------------------------------------
CC = [lambda f: not f & 64, lambda f: f & 64, lambda f: not f & 1, lambda f: f & 1,
      lambda f: not f & 4, lambda f: f & 4, lambda f: not f & 128, lambda f: f & 128]


def access(b):
    """The four bytes of an instruction -> (its length, reads or None, writes or None): functions of the registers BEFORE it that
    give the first address and how many bytes from there."""
    op, nn = b[0], b[1] | b[2] << 8

    def hl(R):
        return R[6] << 8 | R[7], 1

    def de(R):
        return R[4] << 8 | R[5], 1

    def bc(R):
        return R[2] << 8 | R[3], 1

    def top(R):
        return R[SP], 2

    def below(R):
        return R[SP] - 2 & 0xFFFF, 2

    def at(n):
        return lambda R: (nn, n)

    def when(y, f):
        t = CC[y]
        return lambda R: f(R) if t(R[1]) else None
    x, y, z = op >> 6, op >> 3 & 7, op & 7
    if op in (0xDD, 0xFD):
        n, h = b[1], 8 if op == 0xDD else 10
        d = b[2] - 256 if b[2] > 127 else b[2]

        def ix(R):
            return (R[h] << 8 | R[h + 1]) + d & 0xFFFF, 1
        if n == 0xCB:
            return 4, ix, ix if b[3] >> 6 != 1 else None
        if n in (0x34, 0x35, 0x36):
            return 3 + (n == 0x36), ix if n != 0x36 else None, ix
        if n != 0x76 and n >> 6 == 1 and (n & 7 == 6 or n >> 3 & 7 == 6):
            return 3, ix if n & 7 == 6 else None, ix if n & 7 != 6 else None
        if n >> 6 == 2 and n & 7 == 6:
            return 3, ix, None
        if n in (0x22, 0x2A):
            a = b[2] | b[3] << 8
            return 4, (lambda R: (a, 2)) if n == 0x2A else None, (lambda R: (a, 2)) if n == 0x22 else None
        if n in (0xE1, 0xE3, 0xE5):
            return 2, top if n != 0xE5 else None, top if n == 0xE3 else below if n == 0xE5 else None
        if n in (0x09, 0x19, 0x23, 0x29, 0x2B, 0x39, 0xE9, 0xF9) or n in (0x24, 0x25, 0x2C, 0x2D):
            return 2, None, None
        if n in (0x21, 0x26, 0x2E):
            return 4 if n == 0x21 else 3, None, None
        if 0x40 <= n < 0xC0 and (n & 7 in (4, 5) or n < 0x80 and n >> 3 & 7 in (4, 5)):
            return 2, None, None
        return 1, None, None                             # a prefix that changes nothing: SkoolKit runs it on its own
    if op == 0xCB:
        return (2, hl, hl if b[1] >> 6 != 1 else None) if b[1] & 7 == 6 else (2, None, None)
    if op == 0xED:
        n, a = b[1], b[2] | b[3] << 8
        if n >> 6 == 1 and n & 7 == 3:
            return 4, (lambda R: (a, 2)) if n & 8 else None, None if n & 8 else (lambda R: (a, 2))
        if n >> 6 == 1 and n & 7 == 5:
            return 2, top, None
        if n in (0x67, 0x6F):
            return 2, hl, hl
        if n >> 5 == 5 and n & 7 < 4:
            return 2, None if n & 7 == 2 else hl, de if n & 7 == 0 else hl if n & 7 == 2 else None
        return 2, None, None
    if x == 1:
        return (1, None, None) if op == 0x76 else (1, hl if z == 6 else None, hl if y == 6 else None)
    if x == 2:
        return 1, hl if z == 6 else None, None
    if x == 0:
        if z == 2:
            f = {0: bc, 1: de, 2: at(2), 3: at(1)}[y >> 1]
            return 3 if y > 3 else 1, f if y & 1 else None, None if y & 1 else f
        if y == 6 and z in (4, 5, 6):
            return 1 + (z == 6), hl if z != 6 else None, hl
        return {1: 1 if y & 1 else 3, 6: 2, 0: 2 if y > 1 else 1}.get(z, 1), None, None
    if z == 0:
        return 1, when(y, top), None
    if z == 1:
        return 1, top if not y & 1 or y == 1 else None, None
    if z == 2:
        return 3, None, None
    if z == 3:
        return (3 if y == 0 else 2 if y in (2, 3) else 1), top if y == 4 else None, top if y == 4 else None
    if z == 4:
        return 3, None, when(y, below)
    if z == 5:
        return (3, None, below) if op == 0xCD else (1, None, below)
    return (2, None, None) if z == 6 else (1, None, below)


WAITER = 24


class Cov:
    """Marks of every byte run, read and written over one or more runs."""

    def __init__(self, n=0):
        self._ex, self._rd, self._wr = bytearray(SIZE), bytearray(SIZE), bytearray(SIZE)
        self.ex, self.rd, self.wr = (np.frombuffer(x, np.uint8) for x in (self._ex, self._rd, self._wr))
        self._early = bytearray(SIZE)                   # read or run before any write
        self.early = np.frombuffer(self._early, np.uint8)
        self.nch, self.wpc, self.rpc = [0] * SIZE, [0] * SIZE, [0] * SIZE
        self.rom_reads, self.rom_entries, self.rom_writes = {}, {}, {}      # {address of the instruction: {place in the ROM, for writes CPU address}}
        self.watch, self.passed, self.waits, self.after, self.woke = frozenset(), set(), {}, {}, (None, 0)       # woken()
        self.cache, self.code, self.pend, self.outside = {}, bytearray(SIZE), [], None
        self.hot, self.readers, self.wrote_off = None, set(), set()        # hot: a mark for each byte that can hold figure dots (step readers)

    def settle(self, block):
        """The bytes the last instruction wrote: did their value change?"""
        for p, old in self.pend:
            if block[p] != old:
                self.nch[p] += 1
                if self.code[p]:                         # code that changes itself: read those instructions again
                    for q in range(p - 3, p + 1):
                        self.cache.pop(q, None)
        self.pend.clear()

    def _entry(self, off, pc):
        self.rom_entries.setdefault(off, set()).add(pc)

    def woken(self, m, pc):
        """An interrupt ends the HALT at pc. waits: {the loop's own address: {what of `watch` ran since the HALT before it, a frozenset:
        [times, frames since that HALT, first frame]}}. The loop's own address: the CALL when the HALT stands in a routine of its own
        (called at most WAITER bytes before it), else the HALT. after: {it: the loops whose wait came just before one of its own}"""
        back = m.peekw(m.R[SP])
        if m.peek(back - 3) == 0xCD and 0 <= pc - m.peekw(back - 2) <= WAITER:
            pc = back - 3 & 0xFFFF
        e = self.waits.setdefault(pc, {}).setdefault(frozenset(self.passed), [0, 0, m.frame])
        e[0] += 1
        was, n = self.woke
        if was is not None:
            e[1] += m.frame - n
            self.after.setdefault(pc, set()).add(was)
        self.woke = pc, m.frame
        self.passed.clear()

    def interrupt(self, m, pc):
        """The two bytes an interrupt pushes, its IM 2 vector and where it goes. A table of 257 equal bytes is there for any value on
        the bus: all of it counts as read."""
        for k in (0, 1):
            p = m.ph(m.R[SP] + k & 0xFFFF)
            self._wr[p], self.wpc[p] = 1, pc
            self.nch[p] += 1
        if m.R[27] == 2:
            top = m.R[14] << 8
            for k in (255, 256):
                self.read(m, m.ph(top + k & 0xFFFF), pc)
            if top >= 0x4000 and not self._rd[m.ph(top)] and len({m.peek(top + k) for k in range(257)}) == 1:
                for k in range(257):
                    self.read(m, m.ph(top + k & 0xFFFF), pc)
        elif pc >= 0x4000:
            self._entry(m.ph(m.R[PC]) - 0x20000, pc)
        self.outside = None

    def read(self, m, p, pc):
        self._rd[p], self.rpc[p] = 1, pc
        if not self._wr[p]:
            self._early[p] = 1
        if p >= 0x20000 and pc >= 0x4000:
            self.rom_reads.setdefault(pc, set()).add(p - 0x20000)

    def step(self, m):
        """-> f(pc): marks the instruction about to run"""
        R, block, cache, pend, code = m.R, m.block, self.cache, self.pend, self.code
        ex, rd, wr, wpc, rpc, settle = self._ex, self._rd, self._wr, self.wpc, self.rpc, self.settle
        watch, passed = self.watch, self.passed
        hot, readers, wrote_off, early = self.hot, self.readers, self.wrote_off, self._early
        banks = {int(a): a.bank * 0x4000 for a in watch if hasattr(a, 'bank')}

        def f(pc):
            if pend:
                settle(block)
            slots = m.slots
            p = slots[pc >> 14] + (pc & 0x3FFF)
            got = cache.get(p)
            if got is None:
                q = [m.ph(pc + k & 0xFFFF) for k in range(4)]
                n, r, w = access([block[k] for k in q])
                for k in q[:n]:
                    ex[k] = 1
                    if not wr[k]:
                        early[k] = 1
                for k in q:
                    code[k] = 1
                got = cache[p] = (r, w) if r or w else False
            if pc < 0x4000:
                if self.outside is not None:
                    self._entry(p - 0x20000, self.outside)
                    self.outside = None
            else:
                self.outside = pc
                if pc in watch and banks.get(pc, slots[3]) == slots[3]:
                    passed.add(pc)
            if got:
                r, w = got
                if r:
                    v = r(R)
                    if v:
                        a = v[0]
                        for _ in range(v[1]):
                            k = slots[a >> 14] + (a & 0x3FFF)
                            rd[k], rpc[k] = 1, pc
                            if not wr[k]:
                                early[k] = 1
                            if hot is not None and hot[k]:
                                readers.add(p)
                            if a < 0x4000 and pc >= 0x4000:
                                self.rom_reads.setdefault(pc, set()).add(k - 0x20000)
                            a = a + 1 & 0xFFFF
                if w:
                    v = w(R)
                    if v:
                        a = v[0]
                        for _ in range(v[1]):
                            if a >= 0x4000:
                                k = slots[a >> 14] + (a & 0x3FFF)
                                wr[k], wpc[k] = 1, pc
                                if hot is not None and not hot[k]:
                                    wrote_off.add(p)
                                pend.append((k, block[k]))
                            elif pc >= 0x4000:
                                self.rom_writes.setdefault(pc, set()).add(a)
                            a = a + 1 & 0xFFFF
        return f


# --- states and recordings --------------------------------------------------------------------------------------------------------
def load(snap):
    """A SkoolKit snapshot -> M."""
    ram, block = bytes(snap.ram(-1)), bytearray(SIZE)
    is128 = len(ram) == 0x20000
    if is128:
        block[:0x20000] = ram
        block[0x24000:0x28000], block[0x20000:0x24000] = (read_bin_file(r) for r in ROMS.get(snap.machine, ROM128))
    else:
        for i, b in enumerate((5, 2, 0)):
            block[b * 0x4000:(b + 1) * 0x4000] = ram[i * 0x4000:(i + 1) * 0x4000]
        block[0x20000:0x24000] = read_bin_file(ROM48)
    plain = from_snapshot(CSimulator, snap, config={'int_active': 0})
    m = M(block, plain.registers, snap.out7ffd if is128 else 0, is128)
    m.R[CLOCK] = 0
    m.chip, m.chip_at = list(getattr(snap, 'ay', None) or [0] * 16), getattr(snap, 'outfffd', 0) or 0
    head = getattr(snap, 'header', None) or ()           # SkoolKit names no Pentagon: hardware 9 of a .z80, machine 7, 13 or 14 of a .szx
    m.pentagon = is128 and (snap.type == 'Z80' and len(head) > 34 and head[34] == 9 or snap.type == 'SZX' and len(head) > 6 and head[6] in (7, 13, 14))
    return m


_FRAMES = {}


def _blocks(path):
    with open(path, 'rb') as f:
        key = path, zlib.crc32(f.read())                 # the content too: a file name may be used again
    if key not in _FRAMES:
        _FRAMES.clear()                                  # one recording at a time: they are large
        _FRAMES[key] = [b.obj for b in parse_rzx(path)]
    return _FRAMES[key]


def openstart(path):
    if path.lower().endswith('.rzx'):
        return load(next(b for b in _blocks(path) if isinstance(b, Snapshot)))
    return load(Snapshot.get(path))


def _segments(path):
    """[(frame of the recording, the state to go on from or None, its input block)]: a later snapshot starts anew when its memory is
    another episode's, not an emulator's autosave (told apart when the replay gets there)."""
    snap, out = None, []
    for b in _blocks(path):
        if isinstance(b, Snapshot):
            snap = b
        elif isinstance(b, InputRecording):
            out.append((snap, b))
            snap = None
    return out


def recframes(path):
    """[(fetches, port values)] of every frame with any."""
    out = []
    for _, b in _segments(path):
        data = bytes(b.data)
        out += [(f.fetch_counter, data[f.start:f.end]) for f in b.frames if f.fetch_counter > 0]
    return out


_LIVE = []                                               # the stop sets of the walks and plays under way, the innermost last


def stop_at(pc, on=True):
    """Inside a hit(): stop at one address more, or no longer (the walk or play that called the hit, no other)."""
    (_LIVE[-1].add if on else _LIVE[-1].discard)(pc)


def in_bank(stops, hit):
    """hit(), asked at a stop that names its bank (designfile.Place) only while that bank is paged in at 0xC000"""
    banks = {int(a): a.bank * 0x4000 for a in stops if hasattr(a, 'bank')}
    return hit if not banks else lambda n, m: m.slots[3] == banks.get(m.reg('pc'), m.slots[3]) and hit(n, m)


def walk(path, stops, hit, c=None, each=None, last=None):
    live, hit = set(stops), in_bank(stops, hit)
    _LIVE.append(live)
    m, n = None, 0
    try:
        for snap, b in _segments(path):
            if snap is not None:
                q = load(snap)
                if m is None or int((q.mem[:0x20000] != m.mem[:0x20000]).sum()) > 1500:
                    q.frame, m = n, q
            data = bytes(b.data)
            for f in b.frames:
                if f.fetch_counter <= 0:
                    continue
                if last and n >= last:
                    return m, n, None
                m.data, m.at, m.end = data, f.start, f.end
                pc = m.run(f.fetch_counter, live, lambda q, pc, n=n: hit(n + 1, q), c)
                n += 1
                if m.at < m.end:
                    return m, n, 'desync at %d: %d port readings left' % (n, m.end - m.at)
                m.newframe()
                m.irq(c)
                if each and each(n, m):
                    return m, n, None
    except _Stop:
        return m, n, None
    except Desync as e:
        return m, n, 'desync at %d: %s' % (n + 1, e)
    finally:
        _LIVE.pop()
    return m, n, None


def replay(path, c=None, marks=(), stop=None, each=None):
    """-> (end state, {frame: state}, frames, error)"""
    out, marks = {}, set(marks)

    def frame(n, m):
        if n in marks:
            out[n] = m.copy()
        return each(n, m) if each else None
    m, n, e = walk(path, (), None, c, frame, stop)
    return m, out, n, e


def play(m, frames, stops, hit, keys=None, c=None, each=None, ft=None):
    """Free running from m, ft T a frame (None: its machine's); -> None, or why it ended early."""
    ft = ft or m.times[1]
    live, hit = set(stops), in_bank(stops, hit)
    _LIVE.append(live)
    m.keys_idle()

    def at(q, pc):
        if T(q) - q.t0 >= ft:
            raise _Frame
        return pc in live and hit(f, q)
    try:
        for f in range(frames):
            if keys:
                m.keys(*keys(f))
            m.t0 = m.base
            try:
                while T(m) - m.t0 < ft:
                    m.run(60000, None, at, c)
            except _Frame:
                pass
            m.base += int(m.R[CLOCK])
            m.R[CLOCK] = 0
            m.t0 = m.base
            m.frame += 1
            m.irq(c)
            if each and each(f, m):
                break
    except _Stop:
        return 'hit'
    finally:
        _LIVE.pop()
        m.keys()
    return None


class _Frame(Exception):
    pass


def cpu(p):
    """Physical -> CPU address (0xC000 for the paged banks)."""
    if p >= 0x20000:
        return p & 0x3FFF
    return {5: 0x4000, 2: 0x8000}.get(p >> 14, 0xC000) + (p & 0x3FFF)


def selfcheck():
    """run() asks once at a stop, also when the frame's last instruction needs one fetch more than is left. -> [problem]"""
    bad = []
    for n, want in ((1, ['8004']), (2, ['8004', '8005']), (3, ['8004', '8005', '8006'])):
        m, got = M(bytearray(0x28000), [0] * 28, 0, False), []
        m.poke(0x8000, 0xDD, 0x21, 0, 0)                 # LD IX,nn: two fetches; NOPs behind it
        m.reg('pc', 0x8000)
        m.keys_idle()
        for _ in range(2):
            m.run(n, {0x8004, 0x8005, 0x8006}, lambda _m, pc: got.append('%04X' % pc))
        if got != want:
            bad.append('two frames of %d fetches: asked at %s, want %s' % (n, got, want))
    m = M(bytearray(0x28000), [0] * 28, 0, True)         # a 128K's sound chip reads back in a free run, a copy keeps it; a 48K has none
    m.chip[15] = 0xE5
    m.keys_idle()
    m.write_port(m.R, 0xFFFD, 7)
    m.write_port(m.R, 0xBFFD, 0x38)
    got = [m.copy().read_port(m.R, 0xFFFD)]
    m.write_port(m.R, 0xFFFD, 15)
    got.append(m.read_port(m.R, 0xFFFD))
    m = M(bytearray(0x28000), [0] * 28, 0, False)
    m.keys_idle()
    got.append(m.read_port(m.R, 0xFFFD))
    if got != [0x38, 0xE5, 0xFF]:
        bad.append('the sound chip in a free run: %s' % got)
    return bad
