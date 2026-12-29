"""Two models of the zxnDMA: DMA (strict, functional, for the engines' own verifiers) and SimDMA (the toolkit's simulator:
pacerun, the look's sprite tap, divergence; register groups WR0-WR6, transfer time, both ports; nexclash/dma_simcheck.py).

SimDMA does the whole block at ENABLE and holds the CPU for bytes x (source cycle + destination cycle) T at the CPU speed in
force: 3 + 3 cycles after $C3 (the guide's reset timing), else the lengths the timing bytes give; at 28 MHz a memory read
takes 3 cycles at least (board measurements: 2 + 2 gives 5 clocks a byte, 3 + 3 gives 6; docs/DDMA.md, TECHNIQUES 1.0).
An interrupt that falls due meanwhile is taken after the transfer. Anything else (extended commands, auto-restart, a
prescaler's time, port reads of the DMA) sets .problem and the run counts as unmeasured. No contention, no bus arbitration.

DMA: no arbitration, interrupts, timing, Layer 2 XY, burst or port $0B emulation. Unsupported
commands fail instead of silently granting verification. Physical RAM is a caller-supplied
byte array; virtual reads/writes use callbacks (the engine must supply real MMU semantics).
Independent implementation from the register descriptions in zxnDDMA_guide.txt, not its examples.

`python -m nexclash.dma [--no-blitter | --cpu-only]` assembles and checks the selected policy.
Default policy is blitter preferred, with runtime core/ownership gating and fallback.
"""
import argparse
import collections


class DMAError(ValueError):
    pass


class DMA:
    def __init__(self, read, write, out, *, blitter=False, physical=None, stall=None):
        self.read, self.write, self.out = read, write, out
        self.blitter, self.physical, self.stall = blitter, physical, stall
        self.stats = collections.Counter()
        self.a = self.b = self.length = 0
        self.wr1 = self.wr2 = self.wr4 = 0
        self.pending = []
        self.reset()

    def reset(self):
        # C3 retains base addresses/WR0..4, but clears extensions and timing.
        self.flags = self.ahi = self.bhi = 0
        self.width = self.rows = self.astride = self.bstride = 0
        self.transparent = self.fill = 0
        self.loaded = False

    def _set(self, key, value):
        if isinstance(key, tuple):
            name, shift = key
            old = getattr(self, name)
            setattr(self, name, (old & ~(255 << shift)) | value << shift)
        else:
            setattr(self, key, value)

    def feed(self, value):
        self.stats['program bytes'] += 1
        if self.pending:
            self._set(self.pending.pop(0), value)
            return
        if value == 0x83:
            return
        if value == 0xC3:
            self.reset()
        elif value == 0xCF:
            self.loaded = True
        elif value == 0x87:
            self.execute()
        elif value == 0x82:
            pass                         # stop at end (auto restart unsupported)
        elif value in (0xD7, 0xDB, 0xDF, 0xE3, 0xE7, 0xEB, 0xEF, 0xF3, 0xF7):
            if not self.blitter:
                raise DMAError('extended DMA command on a core without blitter')
            names = {0xD7: 'ahi', 0xDB: 'bhi', 0xDF: 'flags', 0xE3: 'width',
                     0xE7: 'rows', 0xEB: 'astride', 0xEF: 'bstride',
                     0xF3: 'transparent', 0xF7: 'fill'}
            name = names[value]
            self.pending = [(name, 0), (name, 8)] if value in (0xE3, 0xE7, 0xEB, 0xEF) else [name]
        elif value in (0x7D, 0x1D):
            self.pending = [('a', 0), ('a', 8)]
            if value == 0x7D:
                self.pending += [('length', 0), ('length', 8)]
        elif value in (0x04, 0x14, 0x24):     # port A memory: decrement, increment, fixed
            self.wr1 = value
        elif value in (0x00, 0x10, 0x28):     # port B memory decrement, increment; I/O fixed
            self.wr2 = value
        elif value == 0xAD:
            self.wr4 = value
            self.pending = [('b', 0), ('b', 8)]
        else:
            raise DMAError('unsupported DMA command %02X' % value)

    def execute(self):
        if not self.loaded:
            raise DMAError('enable without load')
        if self.flags & ~15:
            raise DMAError('Layer 2 XY/hidden/unknown flags not modelled')
        if self.wr1 not in (0x04, 0x14, 0x24) or self.wr2 not in (0x00, 0x10, 0x28) or self.wr4 != 0xAD:
            raise DMAError('unsupported port or transfer mode')
        if (self.wr1 == 0x04 or self.wr2 == 0x00) and self.flags:
            raise DMAError('decrementing addresses with extensions not modelled')
        physical = bool(self.flags & 1)
        if physical and self.physical is None:
            raise DMAError('physical RAM not supplied')
        if self.wr2 == 0x28 and self.flags:
            raise DMAError('extended I/O combinations not modelled')
        mask = 0x3FFFFF if physical else 0xFFFF
        a = ((self.ahi << 16 if physical else 0) | self.a) & mask
        b = ((self.bhi << 16 if physical else 0) | self.b) & mask
        width = max(1, self.width if self.flags & 2 else self.length)
        rows = max(1, self.rows) if self.flags & 2 else 1
        # Functional safety limit, not a hardware limit; bound accidental huge jobs in tests.
        if width * rows > 4 * 1024 * 1024:
            raise DMAError('model job exceeds 4 MiB')
        transferred = 0
        for row in range(rows):
            src = (a + row * self.astride) & mask
            dst = (b + row * self.bstride) & mask
            for col in range(width):
                sa = (src + {0x14: col, 0x04: -col}.get(self.wr1, 0)) & mask
                da = (dst + {0x10: col, 0x00: -col}.get(self.wr2, 0)) & mask
                if self.flags & 8:
                    value = self.fill
                else:
                    value = self._read(sa, physical)
                    self.stats['reads'] += 1
                transferred += 1
                if self.flags & 4 and value == self.transparent:
                    self.stats['skips'] += 1
                    continue
                if self.wr2 == 0x28:
                    self.out(da, value)
                elif physical:
                    self._physical_check(da)
                    self.physical[da] = value
                else:
                    self.write(da, value)
                self.stats['writes'] += 1
        self.stats['jobs'] += 1
        self.stats['bytes visited'] += transferred
        self.loaded = False
        if self.stall:
            self.stall(transferred)       # explicitly injected elapsed time, never inferred CPU T

    def _physical_check(self, addr):
        if not 0 <= addr < len(self.physical):
            raise DMAError('address outside installed physical RAM')

    def _read(self, addr, physical):
        if physical:
            self._physical_check(addr)
            return self.physical[addr]
        return self.read(addr)


PORTS = (0x6B, 0x0B)        # port low bytes: zxnDMA (length bytes) and Zilog-compatible (length + 1)
CYCLES = {0: 4, 1: 3, 2: 2, 3: 4}           # timing byte bits 1-0 -> cycles of one port's access (3: reserved, as 4)
READ_MIN_28 = 3             # cycles a memory read takes at least at 28 MHz (its wait state)


class SimDMA:
    """The zxnDMA of one simulated Next. sim: the simulator (its memory, registers and port tracer are read at each use, so
    taps on them see the transfer as they see the CPU); st: the Next model's state (NR 7: the CPU speed; 'dma_t': the T added,
    for a caller that reads an instruction's length from the T counter). write() / read(): the DMA's port.
    .problem: None, or why the run is not a measurement (no byte moves after the first one, except for a prescaler)."""

    def __init__(self, sim, st):
        self.sim, self.st = sim, st
        self.a = self.b = self.length = 0
        self.ca = self.cb = 0                      # the address counters
        self.a_to_b = True
        self.kind, self.step = [False, False], [1, 1]             # port A, B: is I/O; address step
        self.cyc, self.prescale = [3, 3], 0
        self.ready = False                         # LOAD or CONTINUE since the last block
        self.pending, self.problem, self.notes = [], None, []
        self.jobs = self.bytes = self.t = 0

    def __deepcopy__(self, memo):                  # nexclash/divergence.py saves the machine's state: the registers only
        other = object.__new__(SimDMA)
        other.__dict__.update(self.__dict__)
        other.kind, other.step, other.cyc = list(self.kind), list(self.step), list(self.cyc)
        other.pending, other.notes = list(self.pending), list(self.notes)
        return other

    def fail(self, why):
        if self.problem is None:
            self.problem = why

    def read(self, port):
        self.fail('a read of the DMA port (status and counters are not modelled)')
        return 0xFF

    def write(self, port, value):
        if self.pending:
            self._follow(self.pending.pop(0), value)
        elif not value & 0x80:
            if value & 3:
                self._wr0(value)
            elif value & 7 in (0, 4):
                self._wr12(0 if value & 7 == 4 else 1, value)
        elif value & 3 == 0:
            self.fail('WR3 (byte %02X: match, mask or enable by WR3)' % value)
        elif value & 3 == 1:
            self._wr4(value)
        elif value & 3 == 2:
            if value & 0xC7 != 0x82:
                self.fail('unknown command %02X' % value)
            elif value & 0x20:
                self.fail('auto-restart (WR5 %02X)' % value)
        else:
            self._wr6(port, value)

    def _wr0(self, value):
        if value & 3 != 1:
            self.fail('a search (WR0 %02X)' % value)
        self.a_to_b = bool(value & 4)
        self.pending = [n for bit, n in ((8, 'a0'), (16, 'a1'), (32, 'l0'), (64, 'l1')) if value & bit]

    def _wr12(self, side, value):
        self.kind[side] = bool(value & 8)
        self.step[side] = (-1, 1, 0, 0)[value >> 4 & 3]
        if value & 0x40:
            self.pending = ['ta' if side == 0 else 'tb']

    def _wr4(self, value):
        mode = value >> 5 & 3
        if mode not in (1, 2):
            self.fail('byte-at-a-time or reserved mode (WR4 %02X)' % value)
        if value & 0x10:
            self.fail('DMA interrupts (WR4 %02X)' % value)
        self.pending = [n for bit, n in ((4, 'b0'), (8, 'b1')) if value & bit]

    def _follow(self, name, value):
        if name in ('a0', 'a1', 'b0', 'b1', 'l0', 'l1'):
            attr = {'a': 'a', 'b': 'b', 'l': 'length'}[name[0]]
            shift = 8 * int(name[1])
            setattr(self, attr, getattr(self, attr) & ~(255 << shift) | value << shift)
        elif name in ('ta', 'tb'):
            self.cyc[name == 'tb'] = CYCLES[value & 3]
            if name == 'tb' and value & 0x20:
                self.pending.insert(0, 'ps')
        elif name == 'ps':
            self.prescale = value
        # 'mask': the read mask, only of use to a read of the port

    def _wr6(self, port, value):
        if value == 0xC3:                          # reset: timings and prescaler; addresses and length stay
            self.cyc, self.prescale, self.ready = [3, 3], 0, False
        elif value == 0xC7:
            self.cyc[0] = 3
        elif value == 0xCB:
            self.cyc[1], self.prescale = 3, 0
        elif value == 0xCF:
            self.ca, self.cb, self.ready = self.a, self.b, True
        elif value == 0xD3:
            self.ready = True                      # continue: the counter starts again, the addresses go on
        elif value == 0x87:
            self._run(port)
        elif value == 0xBB:
            self.pending = ['mask']
        elif value not in (0x83, 0x8B, 0xA7, 0xB3, 0xBF, 0xAF, 0xA3):
            self.fail('extended or unknown command %02X' % value)

    def _run(self, port):
        if self.prescale and 'prescaler ignored: the block moves at once' not in self.notes:
            self.notes.append('prescaler ignored: the block moves at once')
            self.fail('a prescaler (its time is not modelled)')
        elif self.problem:
            return
        if not self.ready:
            self.fail('ENABLE without LOAD or CONTINUE')
            return
        mem, tracer, regs = self.sim.memory, self.sim.tracer, self.sim.registers
        n = (self.length or 1) + (port & 0xFF == 0x0B)
        src, dst = (0, 1) if self.a_to_b else (1, 0)
        at = [self.ca, self.cb]
        for _ in range(n):
            s, d = at[src] & 0xFFFF, at[dst] & 0xFFFF
            value = tracer.read_port(regs, s) if self.kind[src] else mem[s]
            if self.kind[dst]:
                tracer.write_port(regs, d, value)
            else:
                mem[d] = value
            at[0] += self.step[0]
            at[1] += self.step[1]
        self.ca, self.cb, self.ready = at[0] & 0xFFFF, at[1] & 0xFFFF, False
        read = self.cyc[src]
        if not self.kind[src] and self.st.get('nr', {}).get(7, 0) & 3 == 3:
            read = max(read, READ_MIN_28)
        t = n * (read + self.cyc[dst])
        regs[25] += t                              # the CPU waits: the T counter is every caller's clock
        self.st['dma_t'] = self.st.get('dma_t', 0) + t
        self.jobs, self.bytes, self.t = self.jobs + 1, self.bytes + n, self.t + t


def not_modelled(st, writes):
    """-> why a run whose build wrote the DMA port `writes` times is not a measurement, None when the DMA was modelled.
    st: the Next model's state (None: the original's machine, which has no DMA here)."""
    d = st.get('zxndma') if st else None
    if d is None:
        return 'this simulator runs no DMA' if writes else None
    return d.problem


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument('--no-blitter', action='store_true', help='ordinary DMA/CPU only; no DDMA commands')
    policy.add_argument('--cpu-only', action='store_true', help='disable ordinary DMA as well as the blitter')
    args = parser.parse_args()
    import importlib                    # the functional check is QA, not a dependency of the model (records.DEV_ONLY)
    check_policy = importlib.import_module('nexclash.dma_check').check_policy
    define = 'HLIB_CPU_ONLY' if args.cpu_only else 'HLIB_NO_BLITTER' if args.no_blitter else None
    check_policy(define, verbose=True)


if __name__ == '__main__':
    main()
