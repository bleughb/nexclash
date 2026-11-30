"""Impossamole: the differential check (PLAYBOOK 6) and the independent pixel-owner reference.

The original replays its recording (rzx.trace). At every hooked call and every changed publisher the
machine state is copied: the original code runs to the call's return in one simulator, the build's code
in a Next model (MMU pages, alt ROM hooks, Z80N, sprite ports) in another. Registers (R excepted: the
game never reads it), memory and the hook's own invariants are compared. The Next model keeps the work
page, the level pages and the sprite hardware from event to event; game RAM is the original's each time.

Reference (independent of the hooks): the original's own mask and ink registers at every masked store, its
cell copies and its publishers give every screen cell the owner of each pixel. Expected sprite layer: owned
ink in the actor's ink and bright, owned paper in the scenery tile's paper and bright. Expected ULA: the
original screen with every glyph cell the publishers wrote replaced by its scenery tile and attribute.
"""
from collections import Counter

from skoolkit.simulator import Simulator
from skoolkit.simutils import A, F, B, C, D, E, H, L, IXh, IXl, IYh, IYl, SP, PC, T, IFF, xA, xD, xE

from . import rzx, z80n

ROWS = {  # the original's masked loads: (mask register, ink register); the store follows
    0xC229: (D, B), 0xC231: (E, C), 0xC2ED: (xA, A), 0xC2F8: (D, H), 0xC300: (E, L),
    0xC388: (C, B), 0xC390: (D, H), 0xC398: (E, L), 0xC48F: (H, B), 0xC499: (L, B),
    0xC4A5: (A, H), 0xC4AD: (A, L)}
# Events: start PC -> (end PC, SP change, name). The end is where the original arrives after the site.
EVENTS = {
    0xC044: (0xC048, 0, 'pass'), 0xC060: (0xC064, 0, 'pass'), 0xC20D: (0xC210, 0, 'kern'), 0xC27E: (0xC281, 0, 'kern'), 0xC34C: (0xC34F, 0, 'kern'),
    0xC3F2: (0xC3F5, 0, 'kern'),
    0xCCCE: (0xCCD1, 0, 'sync'), 0xCDC3: (0xCDC6, 0, 'sync'), 0xCDD5: (0xCDD8, 0, 'sync'),
    0xCDE7: (0xCDEA, 0, 'sync'),
    0xCCD1: (0xCCD4, 0, 'publish'), 0xCE1A: (0xCE1D, 0, 'publish'),
    0xCDD0: (0xCDD3, 0, 'scroll'), 0xCDE2: (0xCDE5, 0, 'scroll'), 0xCDF4: (0xCDF7, 0, 'scroll'),
    0xC869: (0xC86C, 0, 'cls'), 0xCD65: (0xCD68, 0, 'pause'), 0xCD90: (0xCD93, 0, 'resume'),
}
COMMITS = (0xCCCE, 0xCDC3, 0xCDD5, 0xCDE7, 0xCE1A)
WINDOWS = {0xCCCE: (4, 35), 0xCDC3: (6, 43), 0xCDD5: None, 0xCDE7: None, 0xCE1A: (4, 35)}


def scenery_rule(flat, cols):
    """$6600-$6BFF as the publishers must find it: every glyph the display map holds in the rows 5-27 and the
    given columns carries its cell's scenery tile (pixels and attribute). cols None: no build, unchanged."""
    out = bytearray(flat[0x6600:0x6C00])
    if cols is None:
        return bytes(out)
    for row in range(5, 28):
        for col in range(cols[0], cols[1] + 1):
            v = flat[0x6080 + row * 44 + col]
            if v < 2 or v >= 0xFD:
                continue
            tile = flat[0x5B00 + row * 44 + col]
            out[v * 8:v * 8 + 8] = flat[0x6C00 + tile * 8:0x6C08 + tile * 8]
            out[0x500 + v] = flat[0x7400 + tile]
    return bytes(out)
CMP = (A, F, B, C, D, E, H, L, IXh, IXl, IYh, IYl, SP, PC, 14, 16, 17, 18, 19, 20, 21, 22, 23, IFF, 27)
W_PAGE = 25
NAMES = {A: 'A', F: 'F', B: 'B', C: 'C', D: 'D', E: 'E', H: 'H', L: 'L', IXh: 'IXh', IXl: 'IXl', IYh: 'IYh',
         IYl: 'IYl', SP: 'SP', PC: 'PC', 14: 'I', 16: "A'", 17: "F'", 18: "B'", 19: "C'", 20: "D'", 21: "E'",
         22: "H'", 23: "L'", IFF: 'IFF', 27: 'IM'}


def colour(attr, paper=False):
    c = ((attr >> 3) & 7) if paper else (attr & 7)
    c += 8 * ((attr >> 6) & 1)
    return c if c & 7 else 8


def cellpos(de):
    return ((de >> 8) & 0x18) + ((de & 0xFF) >> 5), de & 31


class Oracle:
    """Pixel owners from the original's own operations (see the module docstring)."""

    def __init__(self):
        self.own = {}
        self.colour = None
        self.screen = {}                # (row, col) -> 64 colours or None (scenery)
        self.tiles = {}                 # (row, col) -> scenery tile of a glyph cell this publish

    def pixels(self, gaddr, hole):
        out = []
        for r in range(8):
            row = self.own.get(gaddr + r) or (None,) * 8
            out += [None if p is None else (p[0] if p[1] else hole) for p in row]
        return tuple(out)

    def at(self, pc, m, r):
        if pc == 0xC0C3:
            ix = r[IXh] * 256 + r[IXl]
            self.colour = colour(m[ix + 9] & 0x47)
        elif pc == 0xC1B6:
            src, dst = r[H] * 256 + r[L], r[D] * 256 + r[E]
            for i in range(8):
                self.own[dst + i] = self.own.get(src + i) if src < 0x6C00 else None
        elif pc in ROWS:
            mr, ir = ROWS[pc]
            iy = r[IYh] * 256 + r[IYl]
            dest = iy + ((m[pc + 2] ^ 0x80) - 0x80)
            mask, ink = r[mr], r[ir]
            row = list(self.own.get(dest) or (None,) * 8)
            for i in range(8):
                bit = 128 >> i
                if not mask & bit or ink & bit:
                    row[i] = (self.colour, 1 if ink & bit else 0)
            self.own[dest] = tuple(row)
        elif pc == 0xC5A9:
            hl, de = r[H] * 256 + r[L], r[D] * 256 + r[E]
            tile = m[hl - 0x580]
            self.glyph(cellpos(de), 0x6600 + (r[A] - 2) * 8, tile, m)
        elif pc in (0xC5EE, 0xC513):
            self.screen[cellpos(r[D] * 256 + r[E])] = None
        elif pc == 0xC548:
            tile = m[r[H] * 256 + r[L]]
            self.glyph(cellpos(r[xD] * 256 + r[xE]), 0x6600 + (r[A] + 1) * 8, tile, m)

    def glyph(self, pos, gaddr, tile, m):
        self.screen[pos] = self.pixels(gaddr, colour(m[0x7400 + tile], True))
        self.tiles[pos] = tile

    def layer(self):
        """(y, x) -> colour of every owned pixel on the screen now."""
        out = {}
        for (row, col), px in self.screen.items():
            if px is None:
                continue
            for i, p in enumerate(px):
                if p is not None:
                    out[(row * 8 + i // 8, col * 8 + i % 8)] = p
        return out


ORACLE_PCS = set(ROWS) | {0xC0C3, 0xC1B6, 0xC5A9, 0xC5EE, 0xC513, 0xC548}


class NextMem:
    """CPU view of the Next: 8K pages through MMU slots, the alt ROM image where a slot holds $FF."""

    def __init__(self, pages, alt):
        self.pages, self.alt = pages, alt
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]

    def __getitem__(self, a):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            return self.alt[a]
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
        alt = bytearray(16384)
        lo, hi = patch.altrom
        alt[lo:hi] = nex_banks[12][lo - 0x2000:hi - 0x2000]      # what the stub copies into the alt ROM
        self.alt = bytes(alt)
        self.mem = NextMem(self.pages, self.alt)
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
        self.t28 = 0
        self.c = Counter()

    # NextRegs and ports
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
        elif reg == 7:
            self.c['speed writes'] += 1
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s
            return self.nr.get(self.sel, 0)
        if port == 0x243B:
            return self.sel
        self.c['port read %04X!' % port] += 1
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
        else:
            self.c['port write %04X!' % port] += 1

    def layer(self):
        """(y, x) -> palette index of every visible sprite pixel inside the clip window."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        transparent = self.nr.get(0x4B, 0xE3) & 15
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            if not a[4] & 0x80 or a[2] & 0x0E or a[4] & 0x1E:
                self.c['sprite not a plain 4-bit pattern!'] += 1
                continue
            n = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
            x0 = (a[0] | (a[2] & 1) << 8) - 32
            y0 = (a[1] | (a[4] & 1) << 8) - 32
            off = a[2] >> 4 << 4
            pat = self.pattern[n * 128:n * 128 + 128]
            for i in range(256):
                v = pat[i >> 1] >> (0 if i & 1 else 4) & 15
                if v == transparent:
                    continue
                y, x = y0 + (i >> 4), x0 + (i & 15)
                if self.clip[0] <= x <= self.clip[1] and self.clip[2] <= y <= self.clip[3]:
                    if (y, x) in out:
                        self.c['overlapping sprite pixels!'] += 1
                    out[(y, x)] = off | v
        return out

    def ula_index(self, pal_entry):
        """Sprite palette entry -> the Spectrum colour index (1-15, 8 = black) it was set up as."""
        return self.ula_of.get(self.palette[pal_entry])


def spectrum9(idx):
    if idx & 7 == 0:
        return 0
    lv = 7 if idx & 8 else 5
    r, g, b = (lv if idx & 2 else 0), (lv if idx & 4 else 0), (lv if idx & 1 else 0)
    return r << 6 | g << 3 | b


class Runner:
    """Runs one event in the original (flat 64K) and in the Next model; compares."""

    def __init__(self, patch, nex_banks):
        self.patch = patch
        self.nx = Next(nex_banks, patch)
        self.nx.ula_of = {spectrum9(i): i for i in range(1, 16)}
        self.c = Counter()
        self.examples = []
        self.sites = patch.sites
        self.glyphs = None
        self.boot_setup(nex_banks)

    def boot_setup(self, nex_banks):
        """The stub's setup routine (bank 10 at $C000, the routine at $D000) on the Next model."""
        nx = self.nx
        nx.mem.mmu[6], nx.mem.mmu[7] = 20, 21
        sim = Simulator(nx.mem, {'SP': 0x5FFE, 'PC': 0})
        z80n.install(sim, nx.nextreg)
        sim.set_tracer(nx)
        call(sim, self.patch.setup_call, 0x5FFE, 200000)
        nx.mem.mmu[6], nx.mem.mmu[7] = 0, 1
        bad = [i for i in range(1, 16) if nx.palette[i] != spectrum9(i)]
        if bad or nx.nr.get(0x4B) != 0:
            raise ValueError('setup: sprite palette or transparency wrong %r' % bad)

    def note(self, key, text):
        self.c[key] += 1
        if len(self.examples) < 12:
            self.examples.append(text)

    def run(self, start, m, regs, o7ffd):
        """-> (original memory, patched Next memory, registers) after both reach the event's end."""
        end, dsp, name = EVENTS[start]
        flat = bytearray(m[a] for a in range(65536)) if not hasattr(m, 'banks') else _flat(m)
        if name == 'sync':
            flat[0xFF2E] = max(flat[0xFF2E], regs[C])       # the wait sees its interrupts already counted
        counted = flat[0xFF2E]
        flat0 = bytes(flat)
        sp_end = (regs[SP] + dsp) & 0xFFFF
        osim = Simulator(flat, {})
        osim.registers[:] = regs
        n_o = until(osim, end, sp_end, 3_000_000)
        # the Next model: game banks 5, 2 and the paged bank from the original, the sites applied
        nx = self.nx
        bank = o7ffd & 7
        for b in (5, 2, bank):
            data = m.banks[b]
            nx.pages[2 * b][:] = data[:8192]
            nx.pages[2 * b + 1][:] = data[8192:]
        if bank != 0:
            raise ValueError('event with bank %d at $C000' % bank)
        if name == 'sync':
            nx.pages[1][0x1F2E] = counted
        b0 = nx.pages[0] + nx.pages[1]
        for a, old, new in self.sites:
            at = a - 0xC000
            if b0[at:at + len(old)] != old and b0[at:at + len(new)] != new:
                raise ValueError('site %04X differs in the original state' % a)
            b0[at:at + len(new)] = new
        nx.pages[0][:] = b0[:8192]
        nx.pages[1][:] = b0[8192:]
        if (start in (0xCCD1, 0xCDD0, 0xCDE2, 0xCDF4, 0xCDD5, 0xCDE7)) and self.glyphs is not None:
            nx.pages[11][0x0600:0x0C00] = self.glyphs   # the build's scenery in the published glyphs
        nx.mem.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        psim = Simulator(nx.mem, {})
        psim.registers[:] = regs
        z80n.install(psim, nx.nextreg)
        psim.set_tracer(nx)
        speed0 = nx.nr[7]
        ix0 = regs[IXh] * 256 + regs[IXl]
        n_p, low_sp, t28 = until_patched(psim, end, sp_end, nx, ix0, name, self)
        self.c['T at 28 MHz ' + name] += t28
        self.c['events ' + name] += 1
        if nx.mem.mmu != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
            self.note('MMU not restored!', '%s %04X %r' % (name, start, nx.mem.mmu))
        if nx.nr[7] != speed0:
            self.note('speed not restored!', '%s %04X' % (name, start))
        if low_sp < 0xFF30 + 26:      # the ISR's 24 bytes and the IM 2 code at $FEFE-$FF2F
            self.note('stack too deep for the ISR!', '%s %04X SP %04X' % (name, start, low_sp))
        self.c['lowest hook SP'] = min(self.c.get('lowest hook SP', 0x10000), low_sp)
        # registers
        diff = [NAMES[i] for i in CMP if osim.registers[i] != psim.registers[i]]
        if diff:
            self.note('registers!', '%s %04X: %s' % (name, start, ' '.join(
                '%s %X/%X' % (NAMES[i], osim.registers[i], psim.registers[i]) for i in CMP
                if osim.registers[i] != psim.registers[i])))
        # memory: banks 5, 2, 0 against the original's 64K; the screen separately; dead stack below SP;
        # glyphs and glyph attributes ($6600-$6BFF) against the scenery rule
        lo_sp = min(osim.registers[SP] or 0x10000, psim.registers[SP] or 0x10000)
        expect = None
        if start in COMMITS:
            if WINDOWS[start]:
                expect = scenery_rule(flat0, WINDOWS[start])
            else:                                       # no build: the glyphs as the last build left them
                expect = self.glyphs if self.glyphs is not None else flat0[0x6600:0x6C00]
            got = bytes(nx.pages[11][0x0600:0x0C00])
            if got != expect:
                k = next(i for i in range(len(got)) if got[i] != expect[i])
                self.note('scenery glyphs!', '%s %04X: from %04X' % (name, start, 0x6600 + k))
            self.glyphs = got
            self.c['glyph cells given scenery'] += sum(1 for i in range(0, 0x500, 8) if got[i:i + 8] != flat0[0x6600 + i:0x6608 + i])
        bad = []
        for slot in range(2, 8):
            page = nx.pages[nx.mem.mmu[slot]]
            a0 = slot * 8192
            if page == flat[a0:a0 + 8192]:
                continue
            for i in range(8192):
                a = a0 + i
                if a < 0x5B00 or flat[a] == page[i] or lo_sp - 64 <= a < lo_sp:
                    continue
                if a >= 0xC000 and any(s <= a < s + len(new) for s, _, new in self.sites):
                    continue
                if 0x6600 <= a < 0x6C00 and (expect is not None or name in ('publish', 'scroll')):
                    continue
                bad.append(a)
        if bad:
            self.note('memory!', '%s %04X: %d bytes from %04X' % (name, start, len(bad), bad[0]))
        return flat, n_o


    def seed(self, m, o7ffd):
        nx = self.nx
        for b in (5, 2, o7ffd & 7):
            nx.pages[2 * b][:] = m.banks[b][:8192]
            nx.pages[2 * b + 1][:] = m.banks[b][8192:]
        b0 = nx.pages[0] + nx.pages[1]
        for a, old, new in self.sites:
            b0[a - 0xC000:a - 0xC000 + len(new)] = new
        nx.pages[0][:] = b0[:8192]
        nx.pages[1][:] = b0[8192:]
        nx.mem.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]

    def run_load(self, m, regs, levels):
        """The level change at $D638: the build copies the level from its pages instead of the tape loader.
        Expected: the tape's level at $6C00-$BDDE, $FE8A = the level, IX as the loader leaves it, carry set,
        interrupts on, back at the caller of $D62C; every other byte of banks 5, 2 and 0 unchanged."""
        flat0 = _flat(m)
        self.seed(m, m.o7ffd)
        nx = self.nx
        sp = regs[SP]
        ret = flat0[sp] + 256 * flat0[(sp + 1) & 0xFFFF]
        psim = Simulator(nx.mem, {})
        psim.registers[:] = regs
        z80n.install(psim, nx.nextreg)
        psim.set_tracer(nx)
        speed0 = nx.nr[7]
        until_patched(psim, ret, (sp + 2) & 0xFFFF, nx, regs[IXh] * 256 + regs[IXl], 'load', self)
        level = flat0[0xFE1E]
        self.c['level loads'] += 1
        got = bytes(nx.mem[a] for a in range(0x6C00, 0x6C00 + len(levels[level])))
        bad = []
        if got != levels[level]:
            bad.append('level bytes')
        if nx.mem[0xFE8A] != level:
            bad.append('$FE8A')
        R = psim.registers
        if R[IXh] * 256 + R[IXl] != 0x6C00 + len(levels[level]) or not R[F] & 1 or not R[IFF]:
            bad.append('registers')
        if nx.nr[7] != speed0 or nx.mem.mmu != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
            bad.append('speed or MMU')
        lo = (R[SP] or 0x10000) - 64
        for a in list(range(0x5B00, 0x6C00)) + list(range(0x6C00 + len(levels[level]), 0x10000)):
            if a == 0xFE8A or lo <= a < (R[SP] or 0x10000) or (a >= 0xC000 and any(s <= a < s + len(new) for s, _, new in self.sites)):
                continue
            if nx.mem[a] != flat0[a]:
                bad.append('memory %04X' % a)
                break
        if bad:
            self.note('level load!', 'level %d: %s' % (level, bad))


def _flat(m):
    out = bytearray(65536)
    for a in range(0, 65536, 16384):
        part = m.memory[a >> 14]
        out[a:a + 16384] = bytes(part)
    return out


def call(sim, addr, sp, limit):
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    sp = (sp - 2) & 0xFFFF
    mem[sp], mem[sp + 1] = 0xFE, 0xFF
    R[SP], R[PC] = sp, addr
    n = 0
    while R[PC] != 0xFFFE:
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            raise RuntimeError('no return from %04X' % addr)
    return n


def until(sim, end, sp_end, limit):
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    n = 0
    while R[PC] != end or R[SP] != sp_end:
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            raise RuntimeError('original did not reach %04X (PC %04X)' % (end, R[PC]))
    return n


def until_patched(sim, end, sp_end, nx, ix0, name, runner):
    """Run the build's code to the event's end. IX must stay the original's while interrupts are on
    (the music player reads the interrupted IX); the work page is mapped only in slots 2 and 4."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    n, low, t28 = 0, R[SP] or 0x10000, 0
    ix_set = name == 'pass'
    while R[PC] != end or R[SP] != sp_end:
        t0 = R[T]
        ops[mem[R[PC]]]()
        if nx.nr[7] & 3:
            t28 += R[T] - t0
        n += 1
        if (R[SP] or 0x10000) < low:
            low = R[SP] or 0x10000
        if name != 'load' and R[PC] < 0x4000 and R[IFF] and R[IXh] * 256 + R[IXl] != ix0 and not (ix_set and R[IXh] * 256 + R[IXl] == 0xBEB4):
            runner.note('IX changed with interrupts on!', '%s at %04X' % (name, R[PC]))
        if R[PC] >= 0x4000:
            ix0 = R[IXh] * 256 + R[IXl]
        if n > 5_000_000:
            raise RuntimeError('patched did not reach %04X (PC %04X)' % (end, R[PC]))
    return n, low, t28


def check(patch, rzx_path, nex_banks, stop=None, progress=None, collect=0):
    """-> (Counter, examples, states). Failure keys end in '!'. collect: keep that many start states per event
    kind (unit tests)."""
    run = Runner(patch, nex_banks)
    states = {}
    orc = Oracle()
    c = run.c
    pend = {}

    def at(pc, sim):
        m = sim.memory
        if pc >= 0xC000 and m.o7ffd & 7:
            return
        r = sim.registers
        if pc in ORACLE_PCS:
            orc.at(pc, m, r)
        if pc == 0xD638:
            try:
                run.run_load(m, list(r), patch.levels)
            except (RuntimeError, ValueError) as e:
                run.note('event failed!', 'D638 %s' % e)
            return
        if pc in EVENTS:
            name = EVENTS[pc][2]
            if collect and len(states.setdefault(pc, [])) < collect:
                states[pc].append((_flat(m), [bytes(b) for b in m.banks], list(r), m.o7ffd,
                                   bytes(run.nx.pages[W_PAGE])))
            try:
                flat, _ = run.run(pc, m, list(r), m.o7ffd)
            except (RuntimeError, ValueError) as e:
                run.note('event failed!', '%04X %s' % (pc, e))
                return
            if pc in COMMITS:
                pend['layer'] = run.nx.layer()
            if name == 'cls' and run.nx.layer():
                run.note('sprites left at a clear!', 'C869')
            if name in ('publish', 'scroll'):
                orc.tiles = {}
                pend['screen'] = bytes(run.nx.pages[10][:0x1B00])
                pend['start'] = pc
        if pc in (0xC5A3, 0xC512):
            if pc == 0xC5A3 and r[A] != 0xFF:
                return
            compare_picture(m, pend, orc, run)

    pcs = set(EVENTS) | ORACLE_PCS | {0xC5A3, 0xC512, 0xD638}
    frames, err = rzx.trace(str(rzx_path), pcs, at, stop=stop)
    if err:
        c['replay desync!'] += 1
        run.examples.append(err)
    c['frames'] = frames
    for k, v in run.nx.c.items():
        c[k] += v
    return c, run.examples, states


def compare_picture(m, pend, orc, run):
    """At the end of a publish: the committed sprite layer against the owners, the ULA against the
    original screen with glyph cells as scenery."""
    c = run.c
    if 'layer' in pend:
        want = orc.layer()
        got = pend['layer']
        c['pictures'] += 1
        c['owned pixels'] += len(want)
        wrong = 0
        for k in set(want) | set(got):
            w, g = want.get(k), got.get(k)
            gi = None if g is None else run.nx.ula_index(g)
            if w != gi:
                wrong += 1
        if wrong:
            run.note('sprite pixels!', 'picture %d: %d wrong of %d' % (c['pictures'], wrong, len(want)))
            c['wrong sprite pixels'] += wrong
    if 'screen' in pend:
        exp = bytearray(m.memory[1][:0x1B00])
        for (row, col), tile in orc.tiles.items():
            base = (row & 0x18) << 8 | (row & 7) << 5 | col
            for i in range(8):
                exp[base + i * 256] = m[0x6C00 + tile * 8 + i]
            exp[0x1800 + row * 32 + col] = m[0x7400 + tile]
        bad = sum(1 for x, y in zip(exp, pend['screen']) if x != y)
        c['ULA pictures'] += 1
        c['glyph cells as scenery'] += len(orc.tiles)
        if bad:
            run.note('ULA!', 'publish %04X: %d bytes' % (pend['start'], bad))
        del pend['screen']


class Saved:
    """A collected start state in the shape run() reads (banks, the 64K view, 7FFD)."""

    def __init__(self, flat, banks, o7ffd):
        self.banks = banks
        self.o7ffd = o7ffd
        self.memory = [flat[0:16384], banks[5], banks[2], banks[o7ffd & 7]]

    def __getitem__(self, a):
        return self.memory[a >> 14][a & 0x3FFF]


def speed_cases(patch, nex_banks, states):
    """Every collected hook state entered at the four CPU speeds: the exit speed is the incoming one and the
    game state does not depend on it. -> Counter."""
    c = Counter()
    for pc, items in states.items():
        for flat, banks, regs, o7ffd, work in items[:2]:
            results = []
            for speed in range(4):
                run = Runner(patch, nex_banks)
                run.nx.pages[W_PAGE][:] = work              # the work page as the replay had it
                run.nx.nr[7] = speed
                run.run(pc, Saved(flat, banks, o7ffd), list(regs), o7ffd)
                bad = [k for k in run.c if k.endswith('!')]
                if run.nx.nr[7] != speed:
                    bad.append('exit speed')
                b0 = bytearray(bytes(run.nx.pages[0]) + bytes(run.nx.pages[1]))
                sp = regs[SP] or 0x10000                    # the hook's own dead stack (it holds the speed) excepted
                b0[max(0, sp - 0xC000 - 96):max(0, sp - 0xC000)] = bytes(len(b0[max(0, sp - 0xC000 - 96):max(0, sp - 0xC000)]))
                results.append((tuple(bad), bytes(run.nx.pages[11]), bytes(b0), bytes(run.nx.pages[W_PAGE])))
                c['speed cases'] += 1
            if any(r[0] for r in results):
                c['speed case failed!'] += 1
            if len({r[1:] for r in results}) != 1:
                c['state depends on the incoming speed!'] += 1
    return c


def clear_case(patch, nex_banks, states):
    """The screen clear ($C869) with all 128 sprites shown: none left visible, the original's registers."""
    c = Counter()
    for flat, banks, regs, o7ffd, work in states.get(0xC869, [])[:4]:
        for speed in range(4):
            run = Runner(patch, nex_banks)
            run.nx.nr[7] = speed
            run.nx.nr[0x15] = 1
            for a in run.nx.attrs:
                a[:] = [64, 64, 0, 0xC0, 0x80]
            run.run(0xC869, Saved(flat, banks, o7ffd), list(regs), o7ffd)
            ok = not run.nx.layer() and not [k for k in run.c if k.endswith('!')]
            c['clear hook ok' if ok else 'clear hook left sprites!'] += 1
    return c
