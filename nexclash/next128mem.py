"""A 128K Next memory and machine for SkoolKit's simulators (shared pool): 8K pages through MMU slots, 7FFD paging, a
16K ROM image in slots 0 / 1, the Next registers through hooklib.NextModel; and a Z80Snapshot's registers in the
Simulator's order. Moved from seymour.py so tape-start verifiers (Seymour, Double Dragon) share it."""
import collections


class NextMem:
    """mem[a] for a SkoolKit Simulator: slot = a >> 13 into self.view (bytearrays). RAM page n = self.pages[n];
    slots 0 / 1 = self.rom (16K: 0x0000-0x3FFF), never written (self.romw counts tries). out7ffd remaps 6 / 7 and
    puts the ROM back in 0 / 1; nextreg 0x50-0x57 map pages (0xFF = ROM)."""

    def __init__(self, banks, o7ffd, rom, extra=None):
        self.pages = {}
        for b, data in enumerate(banks):
            self.pages[2 * b] = bytearray(data[:8192])
            self.pages[2 * b + 1] = bytearray(data[8192:])
        for b, data in (extra or {}).items():
            self.pages[2 * b] = bytearray(data[:8192])
            self.pages[2 * b + 1] = bytearray(data[8192:])
        self.rom = [bytearray(rom[:8192]), bytearray(rom[8192:16384])]
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        self.view = [None] * 8
        self.romw = 0
        self.reads = collections.Counter()
        self.o7ffd = o7ffd
        self.out7ffd(o7ffd)

    def map(self, slot, page):
        self.mmu[slot] = page
        if page == 0xFF and slot < 2:
            self.view[slot] = self.rom[slot]
        else:
            if page not in self.pages:
                self.pages[page] = bytearray(8192)
            self.view[slot] = self.pages[page]

    def out7ffd(self, v):
        self.o7ffd = v
        b = v & 7
        for s, p in ((0, 0xFF), (1, 0xFF), (2, self.mmu[2]), (3, self.mmu[3]), (4, self.mmu[4]), (5, self.mmu[5]),
                     (6, 2 * b), (7, 2 * b + 1)):
            self.map(s, p)

    def __getitem__(self, a):
        return self.view[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        s = a >> 13
        if s < 2 and self.mmu[s] == 0xFF:
            self.romw += 1
            return
        self.view[s][a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def bank(self, b):
        return bytes(self.pages[2 * b]) + bytes(self.pages[2 * b + 1])


def _machine(mem, regs, speed=0):
    """A Python simulator on mem with the Next model (hooklib.NextModel + MMU + 7FFD) -> (sim, model)."""
    from skoolkit.simulator import Simulator
    from .hooklib import NextModel
    sim = Simulator(mem, {})
    sim.registers[:] = list(regs)

    class Model(NextModel):
        def nextreg(self, reg, v):
            super().nextreg(reg, v)
            if 0x50 <= reg <= 0x57:
                mem.map(reg - 0x50, v)

        def write_port(self, regs_, port, value, *x):
            if port & 0x8002 == 0:
                if not mem.o7ffd & 0x20:
                    mem.out7ffd(value)
                return
            if port & 1 == 0:
                return
            super().write_port(regs_, port, value, *x)

        def read_port(self, regs_, port):
            if port & 1 == 0:
                return 0xFF
            return super().read_port(regs_, port)
    model = Model(sim, speed)
    return sim, model


def _regs_of(s):
    """A Z80Snapshot's registers in the Simulator's order."""
    from skoolkit.simulator import Simulator
    r = list(Simulator(bytearray(65536), {}).registers)
    for i, v in enumerate((s.a, s.f, s.bc >> 8, s.bc & 255, s.de >> 8, s.de & 255, s.hl >> 8, s.hl & 255,
                           s.ix >> 8, s.ix & 255, s.iy >> 8, s.iy & 255, s.sp)):
        r[i] = v
    r[14], r[15] = s.i, s.r
    for i, v in enumerate((s.a_, s.f_, s.bc_ >> 8, s.bc_ & 255, s.de_ >> 8, s.de_ & 255, s.hl_ >> 8, s.hl_ & 255), 16):
        r[i] = v
    r[24], r[26], r[27] = s.pc, s.iff1, s.im
    return r
