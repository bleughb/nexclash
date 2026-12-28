"""Models of the Next used by verifiers and boot checks: NextState (ports, NextRegs, sprites, MMU), a machine
built on it, a bounded run, stand-alone 128K memory views.

Shared pool: moved here from the game module that first wrote it, so no game imports another game. Nothing here
knows a game by name.
"""
import collections


PAGE_T = 27                 # plotter layout tables (bank 13 upper half), slot 1 while converting


LINE_T = 1792               # T-states per video line at 28 MHz (224 * 8)


PAGE_F, FILLM, FILLC = 25, 0x0000, 0x0600     # page 25 offsets (slot 1: 0x2000 / 0x2600)


# NextRegs a .nex starts with, read on a board (docs/kb/hardware, claim S01): Layer 2 banks, tilemap bases, peripheral and
# interrupt settings. The MMU slots 0 to 3 are the documented ones; 4 to 7 follow the paged bank, so each engine says its own.
RESET_NR = {0x05: 0x5B, 0x12: 0x09, 0x13: 0x0C, 0x6E: 0x2C, 0x6F: 0x0C, 0xC0: 0x0A}


class NextState:
    """Next-side state the patched code sees: page 26, NextRegs, sprite attributes, pattern RAM."""

    def __init__(self, patch):
        self.scratch = bytearray(patch.scratch)
        self.no_swapnib = getattr(patch, 'no_swapnib', False)     # negative control only
        self.pages = collections.defaultdict(lambda: bytearray(8192))
        self.pages[PAGE_T] = bytearray(getattr(patch, 'tpage', bytes(8192)))
        self.pages[PAGE_F] = bytearray(getattr(patch, 'fpage', bytes(8192)))
        self.nr = {0x50: 0xFF, 0x51: 0xFF, 0x07: 0, 0x52: 10, 0x53: 11, **RESET_NR}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.pat_ptr = 0
        self.a57, self.a57_pos = 0, 0
        self.pat_writes = 0
        self.sel = 0
        self.events = []
        self.line = 200             # video line seen by the raster wait: fixed (bottom border: no wait),
        self.line_t = None          # or (line at T = 0) advancing LINE_T per line (unit tests)
        self.rsel = 0
        self.R = None               # registers of the machine running this state (T for the raster)
        self.t34 = None             # T of the first sprite select ($34) write
        self.t6e = None             # T of the first tilemap base ($6E) write
        self.polls = 0
        self.last_line = None
        self.int_until = 0          # T until which the INT signal reads as held ($22 bit 7)
        self.clip_tm, self.clip_i = [None] * 4, 0

    def video_line(self):
        if self.line_t is None:
            return self.line
        return (self.line_t + self.R[25] // LINE_T) % 312

    def read(self, port):
        if port == 0x253B:
            if self.rsel in (0x1E, 0x1F):
                self.polls += 1
                v = self.video_line()
                self.last_line = v
                return (v >> 8) & 1 if self.rsel == 0x1E else v & 255
            if self.rsel == 0x22:                   # bit 7 = the INT signal (held until int_until T)
                return (0x80 if self.R is not None and self.R[25] < self.int_until else 0) | \
                    (self.nr.get(0x22, 0) & 0x7F)
            return self.nr.get(self.rsel, 0)
        self.events.append(('in', port))
        return 0xFF

    def nextreg(self, reg, val):
        if reg == 0x1C and val & 8:
            self.clip_tm, self.clip_i = [None] * 4, 0
        elif reg == 0x1B:
            self.clip_tm[self.clip_i & 3] = val
            self.clip_i += 1
        if reg in (0x6E, 0x6F):
            val &= 0xBF                     # bit 6 reads back 0
        if reg == 0xC8:                     # interrupt status: writing 1 clears the bit (not while
            val = self.nr.get(0xC8, 0) & ~val & 255     # the INT signal is still held: model)
            if self.R is not None and self.R[25] < self.int_until:
                val |= self.nr.get(0xC8, 0) & 1
        self.nr[reg] = val
        if reg == 0x34 and self.t34 is None and self.R is not None:
            self.t34 = self.R[25]
        if reg == 0x6E and self.t6e is None and self.R is not None:
            self.t6e = self.R[25]
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        self.events.append(('nr', reg, val))

    def out(self, port, val):
        if port == 0x243B:
            self.rsel = val
        elif port == 0x303B:                # pattern slot for 0x5B AND sprite index for 0x57
            self.pat_ptr = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.a57, self.a57_pos = val & 0x7F, 0
        elif port & 0xFF == 0x57:           # attributes in $35-$39 order; 4 bytes if byte 3 bit 6 = 0
            a = self.attr[self.a57]
            a[self.a57_pos] = val
            self.a57_pos += 1
            if self.a57_pos == 4 and not a[3] & 0x40:
                a[4] = 0
                self.a57_pos = 5
            if self.a57_pos == 5:
                self.a57, self.a57_pos = (self.a57 + 1) & 0x7F, 0
        elif port & 0xFF == 0x5B:
            self.pat[self.pat_ptr & 0x3FFF] = val
            self.pat_ptr += 1
            self.pat_writes += 1
        else:
            self.events.append(('port', port, val))

    def sprite_pixels(self, i):
        """Visible 4-bit anchor sprite i -> list of (x, y, index) in ULA coordinates, else None."""
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return None
        if a2 & 0x0E:
            raise ValueError('sprite %d: attribute 2 = 0x%02X asks for mirror or rotate, which this model does not draw' % (i, a2))
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        out = []
        for j in range(16):
            for k in range(16):
                b = self.pat[base + j * 8 + k // 2]
                out.append((x + k, y + j, (b >> 4) if k % 2 == 0 else (b & 15)))
        return out


def _swapnib(R):
    """Z80N SWAPNIB (ED 23, 8 T): swap the nibbles of A; flags unchanged. SkoolKit would run it as a
    silent 2-byte NOP (NEXT_REGISTERS.md), so every simulator that runs the hooks installs this."""
    from skoolkit.simulator import R2
    R[0] = ((R[0] << 4) | (R[0] >> 4)) & 0xFF
    R[15] = R2[R[15]]
    R[25] += 8
    R[24] = (R[24] + 2) % 65536


def _machine(Sim, mem, regs, ns, slot=None):
    if slot is None:                # no slot: a fresh simulator (unchanged)
        sim = Sim(mem, {})
        sim.registers[:] = regs
    else:                           # pooled (nexclash/simpool.py): one live simulator per slot
        from .simpool import machine
        sim = machine(Sim, mem, regs, slot)
    R, ed = sim.registers, sim.after_ED
    ns.R = R
    from skoolkit.simulator import R2

    def nn():
        p = R[24]
        ns.nextreg(mem[(p + 2) % 65536], mem[(p + 3) % 65536])
        R[15] = R2[R[15]]; R[24] = (p + 4) % 65536

    def na():
        p = R[24]
        ns.nextreg(mem[(p + 2) % 65536], R[0])
        R[15] = R2[R[15]]; R[24] = (p + 3) % 65536
    ed[0x91], ed[0x92] = nn, na
    if not getattr(ns, 'no_swapnib', False):
        ed[0x23] = lambda: _swapnib(R)

    class Tr:
        def read_port(s, regs_, port):
            return ns.read(port)

        def write_port(s, regs_, port, value, *x):
            ns.out(port, value)
    sim.set_tracer(Tr())
    return sim


def _run(sim, stops, limit=200000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] not in stops:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def selfcheck():
    """A new model reads back the board's start values, not zero. -> list of faults."""
    class _P:
        scratch = bytes(16)
    st = NextState(_P())
    got = {}
    for r in RESET_NR:
        st.out(0x243B, r)
        got[r] = st.read(0x253B)
    return [] if got == {0x05: 0x5B, 0x12: 9, 0x13: 0x0C, 0x6E: 0x2C, 0x6F: 0x0C, 0xC0: 0x0A} else ['nextmodel start state: %r' % got]


class _BankMem:
    """Stand-alone 128K memory view (bank at C000 = o7ffd & 7, 48K ROM below 0x4000)."""

    def __init__(self, banks, o7ffd, rom):
        self.banks, self.o7ffd, self.rom = [bytearray(b) for b in banks], o7ffd, rom

    def __getitem__(self, a):
        s = a >> 14
        if s == 0:
            return self.rom[a]
        b = (5, 2, self.o7ffd & 7)[s - 1]
        return self.banks[b][a & 0x3FFF]


def mem64(snap):
    """64K view of a SkoolKit 128K snapshot with bank 0 at C000 (where the engine code lives)."""
    b = snap.memory.banks
    return bytes(16384) + bytes(b[5]) + bytes(b[2]) + bytes(b[0])


def st_page(st, n):
    """A page of nextboot.boot's machine (its Mem reads through the MMU; pages kept in a closure): map it at
    slot 2 through the machine's own MMU list for the read."""
    mem, mmu = st['mem'], st['mmu']
    old = mmu[2]
    mmu[2] = n
    try:
        return bytes(mem[0x4000 + i] for i in range(8192))
    finally:
        mmu[2] = old
