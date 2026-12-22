"""Renegade III: the differential check (PLAYBOOK 6) and the figure model.

The original replays its recording (rzx.trace). At every hooked site the machine state is copied: the original
code runs to the event's end in one simulator (SkoolKit's 128K paged memory), the build's code in a Next model
(MMU pages, alt ROM images, Z80N, sprite ports) in another. Registers (R included), memory, MMU, speed and stack
are compared. The Next model keeps the work page and the sprite hardware from event to event; game RAM is the
original's each time.

e_copy ($87AD) runs to the loop's restore return ($8770; the original restores there, the build before its copy),
or to the game-over path ($94B5, where the original's buffer still holds its figures: dead until the next screen's
scenery). At each e_copy the figure model (records, graphics, the draw's clipping) must rebuild the original's
composed buffer from the restored one byte for byte; the expected sprite layer is the model's opaque pixels (1.0:
ink black, body in the figure kind's colour; Enhanced: ink black, body its painted colour; 1.2 figures: ink and
body their pens' colours), later figures on top; the expected ULA play area is the restored buffer.
"""
from collections import Counter

from skoolkit.simulator import Simulator
from skoolkit.pagingtracer import Memory
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, IYh, IYl, SP, PC, T, IFF

from . import rzx, z80n, z80tonex as zt

CMP = (A, F, B, C, D, E, H, L, IXh, IXl, IYh, IYl, SP, PC, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, IFF, 27)
NAMES = {A: 'A', F: 'F', B: 'B', C: 'C', D: 'D', E: 'E', H: 'H', L: 'L', IXh: 'IXh', IXl: 'IXl', IYh: 'IYh',
         IYl: 'IYl', SP: 'SP', PC: 'PC', 14: 'I', 15: 'R', 16: "A'", 17: "F'", 18: "B'", 19: "C'", 20: "D'",
         21: "E'", 22: "H'", 23: "L'", IFF: 'IFF', 27: 'IM'}
W_PAGE = 25
G_LIST, G_REC, G_ZONE = 0x8E00, 0x8F00, 0xA034
COPY_ROWS = [(0xC000, 0xD000)] + [(0xD000 + 256 * k, 0xD080 + 256 * k) for k in range(8)]     # the copier's source
# event: site -> (name, {end PC: SP change or None (any)})
EVENTS = {
    0x87AD: ('copy', {0x8770: 0, 0x94B5: None}),
    0x876D: ('top', {0x8770: 0}),
    0x9849: ('draw', {0x984C: 0}),
    0xA043: ('cls', {0xA046: 0}),
    0x65EB: ('new', {0x65EE: 0}),
}
REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def buf_addr(col, y):
    return 0xC000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | col


def figures(get):
    """The draw list as the draw pass walks it: [(col, line, w, h, mir, gfx, zone kind input)] of every object it
    draws with any pixel inside the play area (32 columns x 160 lines)."""
    out = []
    a, n = G_LIST, 0
    while n < 8 and a < G_LIST + 0x70:
        v = get(a)
        a += 1
        if v == 0xFF:
            continue
        n += 1
        r = G_REC + v
        if not get(r) & 1:
            continue
        w, h = get(r + 4), get(r + 3)
        if not 0 < w <= 8 or not 0 < h <= 64:
            continue
        col = (get(r + 6) - 8) & 255
        col = col - 256 if col >= 128 else col
        if col >= 32 or col + w <= 0:
            continue
        ln = get(r + 5)
        if ln >= 0xD8:
            ln -= 256
            if ln + h <= 0:
                continue
        elif ln >= 0xA0:
            continue
        out.append((col, ln, w, h, get(r + 7) & 1, get(r + 1) | get(r + 2) << 8))
    return out


def figure_bytes(get, f):
    """-> [(col, y, mask, graphic)] of the bytes the draw writes for figure f (clipped as the draw clips)."""
    col, ln, w, h, mir, gfx = f
    out = []
    for r in range(h):
        y = ln + r
        if not 0 <= y < 160:
            continue
        for c in range(w):
            cc = col + (w - 1 - c if mir else c)
            if not 0 <= cc < 32:
                continue
            p = (gfx + 2 * (r * w + c)) & 0xFFFF
            m, g = get(p), get((p + 1) & 0xFFFF)
            if mir:
                m, g = REV[m], REV[g]
            out.append((cc, y, m, g))
    return out


def compose(clean, get, figs):
    """The composed buffer the model gives: each figure's bytes (background AND mask) OR graphic, in order."""
    out = dict(clean)
    for f in figs:
        for cc, y, m, g in figure_bytes(get, f):
            a = buf_addr(cc, y)
            out[a] = (out[a] & m) | g
    return out


def expected_layer(get, figs, kind_of):
    """(y, x) -> palette index: the topmost figure's opaque pixel, ink 1 or body 2, in its kind's offset."""
    zone = get(G_ZONE)
    out = {}
    for f in figs:
        off = kind_of(zone, f[5]) << 4
        for cc, y, m, g in figure_bytes(get, f):
            for b in range(8):
                bit = 0x80 >> b
                if g & bit:
                    out[(y, 8 * cc + b)] = off | 1
                elif not m & bit:
                    out[(y, 8 * cc + b)] = off | 2
    return out


def expected_colours(get, figs, enh, bad):
    """Enhanced or the 1.2 figures (enh: renegade_3_paint.Enhanced or Figures): (y, x) -> 9-bit colour of the topmost
    figure's opaque pixel, enh.want9 (Enhanced: ink black, a body pixel its painted colour or, unpainted, the
    figure's 1.0 colour; the 1.2 figures: each pixel its pen's). A body pixel (1.2: any opaque pixel) of a pair no
    figure table entry holds (enh.colours.pairs: their keys) is counted in bad (1.2: it has no colour)."""
    from .renegade_3_paint import zone_row, key
    pairs = enh.colours.pairs
    zone = get(G_ZONE)
    zk = 'zone%d' % zone_row(zone)
    out = {}
    for f in figs:
        col, ln, w, h, mir, gfx = f
        for r in range(h):
            y = ln + r
            if not 0 <= y < 160:
                continue
            for c in range(w):
                cc = col + (w - 1 - c if mir else c)
                if not 0 <= cc < 32:
                    continue
                p = (gfx + 2 * (r * w + c)) & 0xFFFF
                m, g = get(p), get((p + 1) & 0xFFFF)
                for b in range(8):
                    bit = 0x80 >> b
                    x = 8 * cc + (7 - b if mir else b)
                    if g & bit or not m & bit:
                        known = key('shared' if p < 0x8000 else zk, p) in pairs
                        if not known and (enh.every_pixel or not g & bit):
                            bad[0] += 1
                        out[(y, x)] = enh.want9(zone, gfx, p, b, bool(g & bit)) if known or not enh.every_pixel \
                            else None
    return out


class NextMem:
    """CPU view of the Next: 8K pages through MMU slots; slots 0-1 = the alt ROM image of the selected ROM."""

    def __init__(self, pages, alts):
        self.pages, self.alts = pages, alts
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        self.rom = 1

    def __getitem__(self, a):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            return self.alts[self.rom][a]
        return self.pages[m][a & 0x1FFF]

    def __setitem__(self, a, v):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            raise ValueError('write to ROM at %04X' % a)
        self.pages[m][a & 0x1FFF] = v


class Next:
    """The Next's state a hook can change, kept across events."""

    def __init__(self, nex_banks, patch):
        self.pages = {}
        for b, data in nex_banks.items():
            self.pages[2 * b] = bytearray(data[:8192])
            self.pages[2 * b + 1] = bytearray(data[8192:16384])
        for p in range(64):
            self.pages.setdefault(p, bytearray(8192))
        lo, hi = patch.altrom
        alts = []
        for rom in (zt.rom128_0(), zt.rom48()):
            img = bytearray(rom[:16384])
            img[lo:hi] = nex_banks[12][lo - 0x2000:hi - 0x2000]
            alts.append(bytes(img))
        self.mem = NextMem(self.pages, alts)
        self.nr = {7: 0, 0x15: 0, 0x4B: 0xE3}
        self.sel = 0
        self.pattern = bytearray(16384)
        self.pidx = 0
        self.attrs = [[0] * 5 for _ in range(128)]
        self.aidx = self.abyte = 0
        self.palette = [0] * 256
        self.pal_i = 0
        self.pal_half = None
        self.clip = [0, 255, 0, 191]
        self.clip_i = 0
        self.c = Counter()
        self.ports = []
        self.time = 0.0                 # 3.5 MHz T: the line clock the pace window reads

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mem.mmu[reg - 0x50] = v
        elif reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attrs[self.aidx][reg - 0x35] = v
        elif reg == 0x40:
            self.pal_i, self.pal_half = v, None
        elif reg == 0x44:
            if self.pal_half is None:
                self.pal_half = v
            else:
                self.palette[self.pal_i] = self.pal_half << 1 | (v & 1)
                self.pal_i, self.pal_half = (self.pal_i + 1) & 255, None
        elif reg == 0x1C:
            if v & 2:
                self.clip_i = 0
        elif reg == 0x19:
            self.clip[self.clip_i] = v
            self.clip_i = (self.clip_i + 1) & 3
        self.nr[reg] = v

    def line(self):
        return int(self.time / 228) % 311

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s
            if self.sel == 0x1E:
                return self.line() >> 8
            if self.sel == 0x1F:
                return self.line() & 255
            return self.nr.get(self.sel, 0)
        if port == 0x243B:
            return self.sel
        self.ports.append(('in', port))
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)
        elif port == 0x303B:
            self.pidx = (value & 63) << 8 | (128 if value & 128 else 0)
            self.aidx, self.abyte = value & 127, 0
        elif port & 255 == 0x5B:
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF
        elif port & 255 == 0x57:
            n = self.aidx
            self.attrs[n][self.abyte] = value
            self.abyte += 1
            if self.abyte == 4 and not self.attrs[n][3] & 0x40:
                self.attrs[n][4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.aidx, self.abyte = (n + 1) & 127, 0
        elif port & 0x8002 == 0:                    # 7FFD: slots 6-7 and the ROM, as the Next's 128K paging;
            self.mem.mmu[6], self.mem.mmu[7] = 2 * (value & 7), 2 * (value & 7) + 1     # an unlocked write puts
            self.mem.mmu[0] = self.mem.mmu[1] = 0xFF                                       # the ROM back in 0-1
            self.mem.rom = (value >> 4) & 1
            self.ports.append(('7ffd', value))
        else:
            self.ports.append(('out', port))

    def layer(self):
        """(y, x) -> palette index of every visible sprite pixel inside the clip window; higher sprites on top."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        transparent = self.nr.get(0x4B, 0xE3) & 15
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            if not a[3] & 0x40 or not a[4] & 0x80 or a[2] & 0x0E or a[4] & 0x3E:
                self.c['sprite not a plain 4-bit pattern!'] += 1
                continue
            n = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
            x0 = ((a[0] | (a[2] & 1) << 8) - 32) & 511
            y0 = ((a[1] | (a[4] & 1) << 8) - 32) & 511
            off = a[2] >> 4 << 4
            pat = self.pattern[n * 128:n * 128 + 128]
            for i in range(256):
                v = pat[i >> 1] >> (0 if i & 1 else 4) & 15
                if v == transparent:
                    continue
                y, x = (y0 + (i >> 4)) & 511, (x0 + (i & 15)) & 511
                if self.clip[0] <= x <= self.clip[1] and self.clip[2] <= y <= self.clip[3]:
                    out[(y, x)] = off | v
        return out


class OrigPorts:
    def __init__(self, mem):
        self.mem = mem
        self.ports = []

    def read_port(self, regs, port):
        self.ports.append(('in', port))
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0x8002 == 0:
            self.mem.out7ffd(value)
        self.ports.append(('out', port, value))


SCALE = {0: 1.0, 1: 2.0, 2: 4.0, 3: 6.5}          # T at each speed in 3.5 MHz time (28 MHz: JNext's ~6.5)


def run_to(sim, stops, sp0, limit, nx=None):
    """Run until PC is a stop whose SP rule holds (SP change from sp0, None = any). -> (stop PC, instructions,
    lowest SP while in alt ROM code). nx: the Next model, whose line clock follows the T-states at its speed."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    n, low_rom = 0, 0x10000
    inject = getattr(nx, 'inject', None)            # unit case: the PC span where a frame interrupt's paging lands
    while True:
        pc = R[PC]
        if pc in stops:
            d = stops[pc]
            if d is None or R[SP] == (sp0 + d) & 0xFFFF:
                return pc, n, low_rom
        if inject and inject[0] <= pc < inject[1] and R[IFF]:
            nx.c['steps in span'] += 1
            if pc == inject[3]:
                nx.c['pen copy made again'] += 1
            if nx.c['steps in span'] % inject[2] == 0:
                nx.write_port(None, 0x7FFD, 0x17)   # the interrupt routine's two 7FFD writes (music, then back)
                nx.write_port(None, 0x7FFD, 0x10)
                nx.c['interrupt paging injected'] += 1
        t0 = R[T]
        ops[mem[pc]]()
        if nx is not None:
            dt = (R[T] - t0) / SCALE[nx.nr[7] & 3]
            nx.time += dt
            if nx.nr[7] & 3:
                nx.c['hook time 28 MHz (3.5 MHz T)'] += dt
        n += 1
        if (pc < 0x4000 or 0x5480 <= pc < 0x5F00) and (R[SP] or 0x10000) < low_rom:
            low_rom = R[SP] or 0x10000
        if n > limit:
            raise RuntimeError('no stop reached (PC %04X)' % R[PC])


class Runner:
    def __init__(self, patch, nex_banks, kind_of):
        self.patch = patch
        self.kind_of = kind_of
        self.nx = Next(nex_banks, patch)
        self.nx.ula_of = {}
        self.c = Counter()
        self.examples = []
        self.omem = Memory(machine='128K')
        self.omem.banks = [bytearray(16384) for _ in range(8)]
        self.omem.memory = [None, self.omem.banks[5], self.omem.banks[2], None]
        self.omem.out7ffd(0x10)
        self.after_copy = False
        self.boot_setup()

    def boot_setup(self):
        """The stub's setup routine (bank 10 at $C000, the routine at $D000) on the Next model."""
        nx = self.nx
        nx.pages[20][:] = bytes(8192)
        nx.pages[21][:] = bytes(8192)
        setup = self.patch.stub_extra
        nx.pages[20][0x1000:0x1000 + len(setup)] = setup
        nx.mem.mmu[6], nx.mem.mmu[7] = 20, 21
        sim = Simulator(nx.mem, {'SP': 0x5FFE, 'PC': 0})
        z80n.install(sim, nx.nextreg)
        sim.set_tracer(nx)
        R, mem = sim.registers, nx.mem
        R[SP] = 0x5FFC
        mem[0x5FFC], mem[0x5FFD] = 0xFE, 0xFF
        R[PC] = self.patch.setup_call
        n = 0
        while R[PC] != 0xFFFE:
            sim.opcodes[mem[R[PC]]]()
            n += 1
            if n > 300000:
                raise RuntimeError('setup did not return')
        nx.mem.mmu[6], nx.mem.mmu[7] = 0, 1
        nx.pages[10][:] = bytes(8192)
        from .renegade_3 import spectrum9, KINDS
        if getattr(self.patch, 'enhanced', None):       # Enhanced or the 1.2 figures: every bank's pens
            bad = [(i, c) for i, c in self.patch.enhanced.colours.palette_want().items() if nx.palette[i] != c]
        else:
            bad = [k for k, (_, col) in enumerate(KINDS) if nx.palette[16 * k + 1] != 0 or
                   nx.palette[16 * k + 2] != spectrum9(col)]
        if bad or nx.nr.get(0x4B) != 0 or nx.clip != [0, 255, 0, 159]:
            self.note('setup!', 'sprite palette, transparency or clip window wrong %r' % bad[:4])

    def note(self, key, text):
        self.c[key] += 1
        if len(self.examples) < 16:
            self.examples.append(text)

    def load(self, m):
        """Game RAM from the replay into both models (the build's sites applied in the Next model)."""
        om = self.omem
        for b in range(8):
            om.banks[b][:] = m.banks[b]
        om.memory[1], om.memory[2] = om.banks[5], om.banks[2]
        om.out7ffd(m.o7ffd)
        nx = self.nx
        for b in range(8):
            nx.pages[2 * b][:] = m.banks[b][:8192]
            nx.pages[2 * b + 1][:] = m.banks[b][8192:]
        for a, old, new in self.patch.sites:
            b = 5 if a < 0x8000 else 2 if a < 0xC000 else 0
            at = a & 0x3FFF
            data = nx.pages[2 * b] + nx.pages[2 * b + 1]
            if bytes(data[at:at + len(old)]) != old:
                raise ValueError('site %04X differs in the original state' % a)
            data[at:at + len(new)] = new
            nx.pages[2 * b][:] = data[:8192]
            nx.pages[2 * b + 1][:] = data[8192:]
        nx.mem.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 2 * (m.o7ffd & 7), 2 * (m.o7ffd & 7) + 1]
        nx.mem.rom = (m.o7ffd >> 4) & 1

    def run(self, pc, m, regs, speed=0):
        name, stops = EVENTS[pc]
        self.load(m)
        om, nx = self.omem, self.nx
        oget = om.__getitem__
        sp0 = regs[SP]
        figs = None
        death = False
        if name == 'copy':
            figs = figures(oget)
            comp0 = {a: oget(a) for lo, hi in COPY_ROWS for a in range(lo, hi)}
            death = oget(0x87B1) != 0           # a life lost: the original leaves for $9661, no restore before its copy
        osim = Simulator(om, {})
        osim.registers[:] = regs
        otr = OrigPorts(om)
        osim.set_tracer(otr)
        o_end, n_o, _ = run_to(osim, stops, sp0, 3_000_000)
        # the patched run
        psim = Simulator(nx.mem, {})
        psim.registers[:] = regs
        z80n.install(psim, nx.nextreg)
        nx.ports = []
        psim.set_tracer(nx)
        nx.nr[7] = speed
        t0 = nx.time
        p_end, n_p, low_rom = run_to(psim, stops, sp0, 5_000_000, nx)
        self.c['time ' + name + ' (3.5 MHz T)'] += int(nx.time - t0)
        self.c['time original ' + name] += osim.registers[T] - regs[T]
        self.c['events ' + name] += 1
        self.c['instructions ' + name] += n_p
        if p_end != o_end:
            self.note('different end!', '%s: original %04X, build %04X' % (name, o_end, p_end))
            return o_end
        if o_end == 0x94B5:
            self.c['copy events to game over'] += 1
        if nx.mem.mmu[:6] != [0xFF, 0xFF, 10, 11, 4, 5] or nx.mem.mmu[6] != 2 * (om.o7ffd & 7):
            self.note('MMU not restored!', '%s %r' % (name, nx.mem.mmu))
        if nx.nr[7] & 3 != speed:
            self.note('speed not restored!', name)
        if low_rom < 0x10000 and not (0x5F00 + 22 <= low_rom or sp0 - low_rom <= 12):
            self.note('stack too deep for the interrupt routine!', '%s SP %04X from %04X' % (name, low_rom, sp0))
        if [p for p in nx.ports if p[0] == 'in'] != [p for p in otr.ports if p[0] == 'in'] or \
                [p for p in nx.ports if p[0] == 'out'] != [p[:2] for p in otr.ports if p[0] == 'out' and p[1] & 0x8002]:
            self.note('port access!', '%s %r' % (name, nx.ports[:4]))
        diff = [i for i in CMP if osim.registers[i] != psim.registers[i]]
        if diff:
            self.note('registers!', '%s %04X: %s' % (name, pc, ' '.join(
                '%s %X/%X' % (NAMES[i], osim.registers[i], psim.registers[i]) for i in diff)))
            if diff == [15]:
                self.c['R off by %d (%s)' % ((psim.registers[15] - osim.registers[15]) & 127, name)] += 1
        # memory: banks 5, 2 and every bank in the 128K model against the Next pages; the screen apart
        lo_sp = min(osim.registers[SP] or 0x10000, psim.registers[SP] or 0x10000, sp0)
        sites = {a + k for a, _, new in self.patch.sites for k in range(len(new))}
        bad = []
        for b in range(8):
            ob, pb = om.banks[b], nx.pages[2 * b] + nx.pages[2 * b + 1]
            if ob == pb:
                continue
            base = 0x4000 if b == 5 else 0x8000 if b == 2 else 0xC000
            for i in range(16384):
                if ob[i] == pb[i]:
                    continue
                a = base + i
                if b == 5 and i < 0x1B00:
                    continue                            # the screen: below
                if b in (5, 2) and lo_sp - 64 <= a < lo_sp:
                    continue
                if b in (5, 2) and a in sites:
                    continue
                bad.append((b, a))
        if bad:
            self.note('memory!', '%s %04X: %d bytes, first bank %d %04X' % (name, pc, len(bad), bad[0][0], bad[0][1]))
        # the screen: the original's, but the copy's rows are the restored buffer in the build
        scr_o, scr_p = om.banks[5][:0x1B00], nx.pages[10][:0x1B00]
        if name == 'copy':
            if death:                                   # the build copies the composed buffer, as the original
                self.c['copy events with a life lost (no early restore)'] += 1
                clean = None
                if bytes(scr_p) != bytes(scr_o):
                    k = next(i for i in range(0x1B00) if scr_p[i] != scr_o[i])
                    self.note('screen!', 'copy, life lost: from %04X' % (0x4000 + k))
            else:
                clean = {a: oget(a) for lo, hi in COPY_ROWS for a in range(lo, hi)}
                want = bytearray(scr_o)
                for a, v in clean.items():
                    want[a - 0xC000] = v
                if bytes(scr_p) != bytes(want):
                    k = next(i for i in range(0x1B00) if scr_p[i] != want[i])
                    self.note('screen!', 'copy: from %04X' % (0x4000 + k))
                self.c['screen bytes checked'] += len(clean)
                # the figure model rebuilds the original's composed buffer from the restored one
                comp = compose(clean, oget, figs)
                wrong = sum(1 for a, v in comp0.items() if comp[a] != v)
                if wrong:
                    self.note('figure model!', 'copy: %d buffer bytes' % wrong)
            self.c['figures'] += len(figs)
            self.c['pictures'] += 1
            if getattr(self.patch, 'enhanced', None):
                outside = [0]
                want_l = expected_colours(oget, figs, self.patch.enhanced, outside)
                got_l = {k: nx.palette[v] for k, v in nx.layer().items()}
                if outside[0]:
                    self.note('pixels outside the painted shapes!', 'copy: %d' % outside[0])
            else:
                want_l = expected_layer(oget, figs, self.kind_of)
                got_l = nx.layer()
            bad_px = sum(1 for k in set(want_l) | set(got_l) if want_l.get(k) != got_l.get(k))
            if bad_px:
                self.note('sprite pixels!', 'copy: %d of %d differ' % (bad_px, len(want_l)))
            self.c['sprite pixels'] += len(want_l)
            self.c['sprites shown'] = max(self.c['sprites shown'], sum(1 for a in nx.attrs if a[3] & 0x80))
            self.c['wrong pixels'] += bad_px
            w = nx.pages[W_PAGE][0x1100 + 64]
            if w != self.c['cut seen']:
                self.note('figures dropped!', 'copy: %d' % (w - self.c['cut seen']))
                self.c['cut seen'] = w
        elif bytes(scr_o) != bytes(scr_p):
            self.note('screen written by a hook!', name)
        if name == 'cls' and nx.layer():
            self.note('sprites left at a clear!', 'A043')
        return o_end


def check(patch, rzx_path, nex_banks, stop=None, collect=0, speed=0, frames=None, on_picture=None):
    """-> (Counter, examples, states). Failure keys end in '!'. frames: (first, last) replay frames to check.
    on_picture(frame, runner, original screen bytes before the event): after every copy event (captures)."""
    from .renegade_3 import kind_of
    run = Runner(patch, nex_banks, kind_of)
    states = {}
    c = run.c
    fr = [0]

    def at(pc, sim):
        if frames and not frames[0] <= fr[0] < frames[1]:
            return
        m = sim.memory
        if pc not in EVENTS or m.o7ffd & 7:
            return
        r = list(sim.registers)
        if pc == 0x876D and run.after_copy:
            run.after_copy = False
            return
        if collect and len(states.setdefault(pc, [])) < collect and fr[0] >= 600 * len(states[pc]):
            states[pc].append(([bytes(b) for b in m.banks], r, m.o7ffd, bytes(run.nx.pages[W_PAGE]),
                               [list(a) for a in run.nx.attrs], bytes(run.nx.pattern)))
        if collect and pc == 0x87AD and ('zone', m.banks[2][0x2034]) not in states:
            states[('zone', m.banks[2][0x2034])] = [([bytes(b) for b in m.banks], r, m.o7ffd, bytes(run.nx.pages[W_PAGE]),
                                                     [list(a) for a in run.nx.attrs], bytes(run.nx.pattern))]
        end = None
        before = bytes(m.banks[5][:0x1B00]) if on_picture and pc == 0x87AD else None
        try:
            end = run.run(pc, m, r, speed)
            if before is not None:
                on_picture(fr[0], run, before)
        except (RuntimeError, ValueError) as e:
            run.note('event failed!', '%04X %s' % (pc, e))
        run.after_copy = pc == 0x87AD and end == 0x8770

    def frame_end(sim):
        fr[0] += 1

    frames_n, err = rzx.trace(str(rzx_path), set(EVENTS), at, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay desync!'] += 1
        run.examples.append(err)
    c['frames'] = frames_n
    for k, v in run.nx.c.items():
        c[k] += v
    return c, run.examples, states
