"""B.C. Bill (48K) - engine 'b_c_bill': every XOR figure a hardware sprite over the game's own pixels
(patch.xor-overlay-keep-ula); the figure colours the painter sets kept in a hidden attribute copy, which the walking
random read sees (patch.virtual-read). Facts and decisions: games/b_c_bill.md; hooks: asm/b_c_bill_hooks.asm; sites:
docs/sites/b_c_bill.json.

The interrupt handler drains a queue of XOR plots through the dispatcher (plotter.entry, one caller: local.fig.call):
a plot is a toggle of the key (plotter entry, graphic, x, y), so the hook keeps a table of shown keys (20 slots, 6
sprites each) and shows or hides a key's sprites, then runs the dispatcher as the game. The ULA bitmap is never
changed. The painter's cell store (local.paint.cell) goes to the hidden copy (Next page SHPAGE mapped at slot 0 only
while a hook runs, interrupts off), so the ULA keeps the room colours; the other attribute writers (local.rle.store_a,
local.rle.store_b, local.fill.loop) store as the game and mirror the cell. The random routine's read
(local.rand.read) returns the hidden cell for an attribute address and hlib_vread's answer elsewhere (table: every
patched RAM byte, HLIB_V_VREAD, the start-up tail and the alt-ROM hook area, built here from the patch itself).
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace, visiblecheck

GAME = 'b_c_bill'
T = sitetable.load(GAME)
S = T.site
PAINT, VREAD, FIG = S('local.paint.cell'), S('local.rand.read'), S('local.fig.call')
RLE_A, RLE_B, FILL, CLS = S('local.rle.store_a'), S('local.rle.store_b'), S('local.fill.loop'), S('local.screen.draw')
PAINTER, ATTRS, ISR = S('attr.writer'), S('local.rle.attrs'), S('local.isr')
DISPATCH, VRAM, TAIL = S('plotter.entry'), S('local.hook.vread_ram'), S('local.tail.space')
PLOTS = {'local.plot.e16x8': 2, 'local.plot.e16x16': 2, 'local.plot.e16x24': 2, 'local.plot.e16x32': 2,
         'local.plot.e24x28': 3, 'local.plot.e24x16': 3, 'local.plot.e24x40': 3, 'local.plot.e32x16': 4}   # bytes a row
ENT = {S(n): (w, T.expected(n)[2]) for n, w in PLOTS.items()}   # entry -> (bytes a row, rows: the entry's LD A,n)
ATTR0, NCELL = hwaddr.ATTR, hwaddr.ATTR_END - hwaddr.ATTR + 1
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ROM_FREE_END = 0x3D00           # not-address: the 48K ROM's 0xFF block ends here (the font follows)
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SHPAGE = 25                     # not-address: Next page of the hidden copy + figure table (the asm's)
NR_MMU0 = 0x50                  # not-address: the MMU slot a hook maps SHPAGE into
FTAB = 0x0200                   # not-address: the figure table's offset in SHPAGE (asm FT)
V_LRN = 0x0036                  # not-address: SHPAGE: 1 = the hand-over band learned (asm V_LRN)
V_PLO = 0x0034                  # not-address: SHPAGE: first line of the windows' hand-over band (asm V_PLO)
L_NEAR = 4                      # not-address: lines of that band (asm L_NEAR)
SHOFF = hwaddr.ATTR - hwaddr.SCREEN     # hidden cell offset in SHPAGE = attribute address - 0x4000
NBIG, NSMALL, SPS = 6, 26, 6    # not-address: big slots (6 sprites), small slots (2 sprites), the asm's
NSLOT = NBIG + NSMALL           # not-address: figure slots (the recording's peak: 24 open, 3 big, 41 sprites)
NSPR = NBIG * SPS + NSMALL * 2  # not-address: figure sprites, ids 1..NSPR
FT_STEP = 8                     # not-address: figure table bytes a slot
SIDT = 0x0160                   # not-address: SHPAGE: per slot the first sprite id it is shown on (asm SIDT)
NPAT = 120                      # not-address: the pattern pool's 4-bit patterns 0-119 (asm NPB, NPS: 6 x 6 + 42 x 2)
COLT = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)   # the asm's colt
NOSTOP = -1                     # not-address: the resume point of a window site: it ends at its routine's return (UNWIND)
RES = {CLS: NOSTOP, PAINT: PAINT + 8, VREAD: VREAD + 3, FIG: FIG + 3, RLE_A: RLE_A + 5, RLE_B: RLE_B + 5, FILL: FILL + 4,
       PAINTER: NOSTOP, ATTRS: NOSTOP, ISR: ISR + 3}
HK = {CLS: ('e_cls', 5, 0xC3, 'clear'), PAINT: ('e_paint', 4, 0xC3, 'paint cell'), VREAD: ('e_vread', 3, 0xC3, 'vread'),
      FIG: ('e_fig', 3, 0xCD, 'figure'), RLE_A: ('e_rle_a', 5, 0xC3, 'mirror'), RLE_B: ('e_rle_b', 5, 0xC3, 'mirror'),
      FILL: ('e_fill', 4, 0xC3, 'mirror'), PAINTER: ('w_paint', 3, 0xC3, 'paint'), ATTRS: ('w_rleat', 4, 0xC3, 'decode'),
      ISR: ('isr_in', 3, 0xC3, 'isr')}
SITE_NAMES = {CLS: 'local.screen.draw', PAINT: 'local.paint.cell', VREAD: 'local.rand.read', FIG: 'local.fig.call', RLE_A: 'local.rle.store_a',
              RLE_B: 'local.rle.store_b', FILL: 'local.fill.loop', PAINTER: 'attr.writer', ATTRS: 'local.rle.attrs',
              ISR: 'local.isr'}
FAST = ('paint', 'vread', 'figure', 'mirror', 'clear', 'decode', 'paint cell')   # hooks whose work runs at 28 MHz (a mirror:
                                # only an attribute store); paint / clear / decode: the whole routine in its pace window
MIRRORS = ('mirror', 'clear', 'decode')
WINDOWS = (PAINTER, CLS, ATTRS)  # the pace windows: their routine's own patched sites run inside them   # kinds that store the game's colours to the ULA and mirror them
UNWIND = (RLE_A, RLE_B, PAINTER, CLS, ATTRS)    # sites whose original returns past the resume point (local.rle.wrap's POP
                                # AF / RET; the windows end at their routine's return)
INTERIORS = tuple(a + k for a, h in HK.items() for k in range(1, h[1]))
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
CMP = hooklib.CMP               # every register but R (the game never reads R: survey exec.game_reads_r false), T, MEMPTR
VHI = 0xE000                    # not-address: e_vread returns the live byte at or above this (the asm's VHI)
DEAD = 40                       # not-address: stack bytes below SP the hooks use
RSP, RPC, RT, RA, RIFF = 12, 24, 25, 0, 26      # not-address: simulator register indexes
COLOUR_NAMES = {'every figure': 'ink (and bright) and paper of the colour most cells under its box hold in the hidden '
                                'copy, when it appears (agent choice, provisional)',
                'mask': 'opaque inside the outline: in each graphic row the paper between its first and last ink pixel '
                        '(owner 2026-12-21: sprites not see-through by default)',
                'depth': 'the figure whose bottom is lower on the screen in front'}


def load_profile():
    return enginekit.load_profile(GAME)


def is_b_c_bill(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


def alt_chunks(lo, hi):
    """Live ranges that give the walker the 48K ROM's 0xFF for every alt-ROM byte lo..hi-1 the build changes: each
    chunk reads an untouched part of the same 0xFF block (hi..ROM_FREE_END-1), the same source for every chunk."""
    src, n = hi, ROM_FREE_END - hi
    if n < 16:
        raise ValueError('alt ROM hooks too long: %d bytes of the 0xFF block left as the virtual read\'s source' % n)
    return [(a, min(n, hi - a), src) for a in range(lo, hi, n)]


class Patch:
    name = 'B.C. Bill figures -> hardware sprites over the XOR figures, hidden attribute copy + virtual read (alt ROM)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the walker reads 0x5B00-0x5BFF before the game writes it
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, page_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytearray(rom_code or bytes.fromhex(h['rom']))
        self.page_code = bytes(page_code or bytes.fromhex(h['page']))
        sh = bytearray(8192)                    # SHPAGE: figure table (empty), the toggle code, the hidden copy (setup)
        sh[self.syms['pcode']:self.syms['pcode'] + len(self.page_code)] = self.page_code
        if self.syms['pcode'] + len(self.page_code) > SHOFF:
            raise ValueError('figure code runs into the hidden copy')
        self.shpage = bytes(sh)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None           # tailplace: the converter refuses (stack in the top 16K, printer buffer kept),
        self._keep = None               # so the tail restore (0x5B00, put back from the alt ROM before the game starts)
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.rom = rom48()
        if any(b != 0xFF for b in self.rom[ROM_ORG:ROM_FREE_END]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        alt_chunks(*self.altrom)
        self.sites = []
        for a, (sym, n, op, _k) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            self.sites.append((a, old, (bytes([op]) + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.vtab_ranges = []
        self._page()
        self.extra_banks = {}

    def _page(self):
        page = bytearray(self.rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        if self._keep:                          # the tail restore's backup and code after the register block
            at, b = self._keep
            page[at - 0x2000:at - 0x2000 + len(b)] = b
        self.page = bytes(page)

    def vread_table(self, tail_orig=None):
        """Fill the virtual read's table (vtab) from this patch: RAM sites, HLIB_V_VREAD, the tail ({addr: original
        byte}), the alt-ROM area."""
        extra = {VRAM + i: b for i, b in enumerate(T.expected('local.hook.vread_ram'))}
        extra.update(tail_orig or {})
        self.tail_orig = dict(tail_orig or {})
        changes = hooklib.vread_changes(self.sites, extra=extra)
        if max(changes) >= VHI:
            raise ValueError('patched byte %04X at or above VHI: e_vread returns the live byte there' % max(changes))
        at = self.syms['vtab']
        table, blob, ranges = hooklib.vread_build(changes, at, live=alt_chunks(*self.altrom))
        room = self.syms['rom_end'] - at
        if len(table) + len(blob) > room:
            raise ValueError('virtual read table %d bytes > %d reserved' % (len(table) + len(blob), room))
        off = at - ROM_ORG
        self.rom_code[off:off + len(table) + len(blob)] = table + blob
        self.vtab = bytes(table)
        self.vtab_ranges = ranges
        self.vread_changes = changes
        self._page()

    def apply(self, snap):
        if not is_b_c_bill(snap):
            raise ValueError('Not the supported B.C. Bill snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        orig = bytes(ram)
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        if self.info['mode'] == 'restore':      # the tail's bytes are the snapshot's again when the game starts: no
            b, e = self.info['restore']         # table entry (the game writes the printer buffer later); the virtual
            self._keep = (b, bytes(self.page[b - 0x2000:e - 0x2000]))   # read's 0xFF source moves past the restore
            self.vread_table(None)
        else:
            t = self.info['tail']
            tail = (t, t + self.info['length']) if t >= n else None
            if tail and tail[0] < VRAM + 4 and VRAM < tail[1]:
                raise ValueError('start-up tail over HLIB_V_VREAD')
            self.vread_table({a: orig[a - n] for a in range(*tail)} if tail else None)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.shpage}    # page 25: figure code; table and copy by setup


class PlainRestore(tailplace.PlainAltrom):
    """The plain build with the tail restore: the walker reads every RAM byte, the tail's place too (0x5EFE at frame
    16,278), so the tail's bytes must be the snapshot's when the game starts (B2; B1's tail at 0x5EE4 was read)."""

    def apply(self, snap):
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(8192)}


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainRestore(keep_printer_buffer=True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = tailplace.boot_check(plain, z80, pp)
    say(tailplace.line(pp.info))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = tailplace.boot_check(spr, z80, patch)
    say(tailplace.line(patch.info))
    say('VRead     : %d table ranges (%s)' % (len(patch.vtab_ranges), ', '.join(
        '%04X+%d' % (s, ln) for s, ln, _ in patch.vtab_ranges)))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_MMU0: 0xFF}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.patn = 0                   # pattern bytes uploaded (the pace report's block bytes)
        self.sel = 0
        self.ai, self.ab = 0, 0         # the attribute port's sprite and byte (port 0x303B selects, 0x57 writes)
        self.ports = []
        self.pal = [None] * 256         # the first sprite palette (8-bit writes through NR 0x40 / 0x41); None unwritten
        self.pi = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x40:
            self.pi = val
        elif reg == 0x41:
            if self.nr.get(0x43, 0) >> 4 & 7 == 2:     # the first sprite palette selected for writing
                self.pal[self.pi] = val
            if not self.nr.get(0x43, 0) & 0x80:        # auto-increment
                self.pi = (self.pi + 1) & 255

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
            self.patn += 1
        elif port & 0xFF == 0x57:
            a = self.attr[self.ai & 0x7F]
            a[self.ab] = val
            self.ab += 1
            if self.ab == 5 or self.ab == 4 and not a[3] & 0x40:
                self.ai, self.ab = (self.ai + 1) & 0x7F, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.ai, self.ab = val & 0x7F, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pattern(self, i):
        """4-bit pattern number of sprite i, None when it is no 4-bit sprite."""
        a3, a4 = self.attr[i][3], self.attr[i][4]
        if not (a3 & 0x40 and a4 & 0x80):
            return None
        return (a3 & 0x3F) * 2 + (1 if a4 & 0x40 else 0)

    def pixels(self, i):
        """{(x, y): (nibble, palette byte)} of 4-bit sprite i's opaque pixels in ULA coordinates (rows inside the
        screen) and its palette offset."""
        a0, a1, a2, a3, a4 = self.attr[i]
        out = {}
        if not (a3 & 0x40 and a4 & 0x80):
            return None, None
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        po = a2 & 0xF0
        for j in range(16):
            if not 0 <= y + j < 192:
                continue
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                if b >> 4:
                    out[(x + 2 * k, y + j)] = (b >> 4, self.pal[po | b >> 4])
                if b & 15:
                    out[(x + 2 * k + 1, y + j)] = (b & 15, self.pal[po | b & 15])
        return out, a2 >> 4


class _Ports:
    """The event's ports. The build's: the Next registers, the video line (NR 0x1E / 0x1F) from the event's own clock
    (instruction T at the NR 7 speed in force), never inside the windows' hand-over band before the frame interrupt
    (no interrupt comes in an event: a window must not wait for one)."""
    LINE = 1792                 # not-address: master cycles a line (224 T at 3.5 MHz)

    def __init__(self, ns=None, ports=None, plo=None):
        self.ns, self.ports, self.plo = ns, ports, plo
        self.cyc, self.t0 = 100 * self.LINE, None

    def line(self, regs):
        t = regs[RT]
        if self.t0 is not None:
            self.cyc += (t - self.t0) * (8, 4, 2, 1)[self.ns.nr.get(hwaddr.NR_TURBO, 0) & 3]
        self.t0 = t
        ln = self.cyc // self.LINE % 312
        if self.plo is not None:
            lo = self.plo()
            d = (ln - lo) % 312
            if d <= L_NEAR:                     # on past the band (time only goes forward)
                self.cyc += (L_NEAR + 1 - d) * self.LINE - self.cyc % self.LINE
                ln = self.cyc // self.LINE % 312
        return ln

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            if self.ns.sel in (0x1E, 0x1F):
                ln = self.line(regs)
                return ln >> 8 if self.ns.sel == 0x1E else ln & 0xFF
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: alt ROM below 0x4000 (SHPAGE at 0x0000-0x1FFF while mapped), sites patched, ULA colours = vis."""

    def __init__(self, get, alt, psite, ns, vis, page):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.vis, self.page = alt, psite, ns, vis, page
        self.romw, self.pw = 0, {}

    def _mapped(self, a):
        return a < 0x2000 and self.ns.nr.get(NR_MMU0) == SHPAGE

    def __getitem__(self, a):
        if self._mapped(a):
            v = self.pw.get(a)
            return self.page[a] if v is None else v
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        if ATTR0 <= a < ATTR0 + NCELL:
            return self.vis[a - ATTR0]
        return self.get(a)

    def __setitem__(self, a, v):
        if self._mapped(a):
            self.pw[a] = v
        elif a < hwaddr.BANK_SIZE:
            self.romw += 1
        else:
            self.ov[a] = v


def _alt(patch):
    alt = bytearray(patch.rom)
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def learned(page):
    """The page as after the first hand-over: the band learned (V_LRN = 1, V_PLO a line), so no event waits for an
    interrupt the events never give (the learning wait itself runs in the pace runs and on the machine)."""
    page[V_LRN] = 1
    page[V_PLO], page[V_PLO + 1] = 0, 0


def _run(sim, stop, unwind=False, limit=3000000, check=None):
    """Run to the resume point, or until the stack is above its entry level (local.rle.wrap drops its return
    address at the end of the attribute file and returns to the decoder's caller: both machines end there; unwind
    = the local.rle.* sites only)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    sp0 = R[RSP] if unwind else 0x10000
    n = 0
    while R[RPC] != stop and R[RSP] <= sp0:
        ops[mem[R[RPC]]]()
        if check is not None:
            check()
        n += 1
        if n > limit:
            return False
    return True


def fig_key(get, R):
    """The plot's key (entry, graphic, y, x) from the dispatcher's inputs."""
    de, a = R[4] << 8 | R[5], R[RA]
    ent = get(de) | get((de + 1) & 0xFFFF) << 8
    gp = (de + 2 + 2 * (a & 7)) & 0xFFFF
    return ent, get(gp) | get((gp + 1) & 0xFFFF) << 8, R[7], R[6]


def fig_colour(page, key):
    """The figure's colour cell, as the asm's fcolour: of the hidden copy's cells under its box (rows and columns
    clipped to the screen), the attribute (flash off) most of them hold, the first to reach that count in row order."""
    ent, gfx, y, x = key
    w, rows = ENT[ent]
    r0 = min(23, y >> 3)
    yl = y + rows - 1
    r1 = 23 if yl > 255 else min(23, yl >> 3)
    c0 = x >> 3
    xl = x + 8 * w - 1
    c1 = 31 if xl > 255 else xl >> 3
    cnt, best, val = collections.Counter(), 0, 0
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            v = page[SHOFF + r * 32 + c] & 0x7F
            cnt[v] += 1
            if cnt[v] > best:
                best, val = cnt[v], v
    return val


def row_mask(row):
    """A graphic row's mask bytes: the span from its first to its last ink pixel, less the ink."""
    lf = lambda b: b | b >> 1 | b >> 2 | b >> 3 | b >> 4 | b >> 5 | b >> 6 | b >> 7
    rf = lambda b: (b | b << 1 | b << 2 | b << 3 | b << 4 | b << 5 | b << 6 | b << 7) & 255
    ink = [i for i, b in enumerate(row) if b]
    out = []
    for i, b in enumerate(row):
        if not ink or i < ink[0] or i > ink[-1]:
            m = 0
        elif i == ink[0] == ink[-1]:
            m = lf(b) & rf(b)
        elif i == ink[0]:
            m = lf(b)
        elif i == ink[-1]:
            m = rf(b)
        else:
            m = 0xFF
        out.append(m & ~b & 0xFF)
    return out


def fig_expected(get, key, page):
    """{(x, y): (nibble, palette byte)} of a shown key's sprite pixels in ULA rows 0-191: nibble 1 the ink, 2 the mask
    (the paper), the colours of the figure's colour cell (bright from it); page = the hidden copy as the hook sees it."""
    ent, gfx, y, x = key
    w, rows = ENT[ent]
    cell = fig_colour(page, key)
    br = 8 if cell & 0x40 else 0
    ink, paper = (1, COLT[(cell & 7) | br]), (2, COLT[(cell >> 3 & 7) | br])
    px = {}
    for r in range(rows):
        if y + r >= 192:
            break
        row = [get((gfx + r * w + c) & 0xFFFF) for c in range(w)]
        for c, (b, m) in enumerate(zip(row, row_mask(row))):
            for k in range(8):
                if b & (0x80 >> k):
                    px[(x + 8 * c + k, y + r)] = ink
                elif m & (0x80 >> k):
                    px[(x + 8 * c + k, y + r)] = paper
    return px


def table_check(page, model):
    """The hook's figure table (SHPAGE FT: used flag, key, depth key) against the model's slots."""
    for sl in range(NSLOT):
        b = page[FTAB + FT_STEP * sl:FTAB + FT_STEP * sl + FT_STEP]
        k = model.slots[sl]
        if (b[0] != 0) != (k is not None):
            return ['figure table: slot %d %s, the model %s' % (sl, 'used' if b[0] else 'free', 'used' if k else 'free')]
        if k is not None and (b[1] | b[2] << 8, b[3] | b[4] << 8, b[5], b[6]) != k:
            return ['figure table: slot %d holds another key than the model' % sl]
    return []


def slot_sprites(slot):
    """(first sprite id + 1 in the old fixed layout, sprites) of a figure slot, as the asm's sprbase: B = its sprites."""
    if slot < NBIG:
        return 1 + SPS * slot, SPS
    return 1 + NBIG * SPS + 2 * (slot - NBIG), 2


def sprites_needed(ent):
    """Sprites a figure of this plotter entry takes: columns (1 for 16 px, 2 wider) * blocks of 16 rows."""
    w, rows = ENT[ent]
    return (1 if w == 2 else 2) * ((rows + 15) // 16)


def owners(page, model):
    """sprite id -> slot of every used slot's ids (the hook's SIDT: first id; its sprites follow)."""
    out = {}
    for s in range(NSLOT):
        if model.slots[s] is not None:
            f = page[SIDT + s]
            for k in range(slot_sprites(s)[1]):
                out[f + k] = s
    return out


def slot_check(ns, slot, exp, page):
    """Failures of slot's shown sprites (its ids from the hook's SIDT: the depth order moves them) against exp (None:
    all hidden): the ink, the mask and both colours through the sprite palette."""
    f = page[SIDT + slot]
    own = [i for i in range(f, min(128, f + slot_sprites(slot)[1])) if ns.visible(i) and (ns.pattern(i) or 0) < NPAT]
    if exp is None:
        return ['a sprite left shown after the erase'] if own else []
    px = exp
    fl, col = [], {}
    for i in own:
        p, pp = ns.pixels(i)
        col.update(p)
    ink = {k for k, v in px.items() if v[0] == 1}
    got = {k for k, v in col.items() if v[0] == 1}
    if got != ink:
        fl.append('sprite ink differs from the figure image (broken up: %d extra, %d missing)' % (
            len(got - ink), len(ink - got)))
    elif {k: v[0] for k, v in col.items()} != {k: v[0] for k, v in px.items()}:
        fl.append('sprite mask differs: %d pixels inside the outline see-through, %d opaque outside' % (
            len([k for k in px if k not in col]), len(set(col) - set(px))))
    elif col != px:
        fl.append('sprite colours differ from the figure\'s ink / paper: %d pixels' % len(
            [k for k, v in px.items() if col.get(k) != v]))
    return fl


def order_check(ns, model, page):
    """Every shown pool sprite belongs to an open slot, and in sprite id order (later ids in front) the slots' depth
    keys never fall: a figure lower on the screen is never behind one above it."""
    fl, last = [], -1
    own = owners(page, model)
    for i in range(1, 128):
        if not ns.visible(i) or (ns.pattern(i) if ns.pattern(i) is not None else NPAT) >= NPAT:
            continue
        s = own.get(i)
        if s is None:
            return ['a sprite of a freed figure slot still shown']
        d = model.depth[s]
        if d < last:
            return ['depth order: a figure lower on the screen drawn behind one above it']
        last = d
    return fl


class FigModel:
    """The figure table as the hook keeps it: slot -> key; a new key takes the first free slot of the first class with
    one (small slots, then big, when it needs at most 2 sprites; else big). depth: slot -> its bottom line (y + rows,
    at most 255). The patterns come from the hook's pool (checked by their pixels, not modelled)."""

    def __init__(self):
        self.slots = [None] * NSLOT
        self.depth = [0] * NSLOT

    def clear(self):
        self.slots = [None] * NSLOT

    def toggle(self, key):
        """-> (slot, shown?) or (None, None) when no sprite changes."""
        if key in self.slots:
            s = self.slots.index(key)
            self.slots[s] = None
            return s, False
        if key[0] not in ENT:
            return None, None
        classes = ([range(NBIG, NSLOT)] if sprites_needed(key[0]) <= 2 else []) + [range(NBIG)]
        for cls in classes:
            free = [s for s in cls if self.slots[s] is None]
            if free:
                break
        else:
            return None, None
        s = free[0]
        self.slots[s] = key
        self.depth[s] = min(255, key[2] + ENT[key[0]][1])
        return s, True


def event(patch, pc, get, R, ns, alt, psite, vis, page, bg=None):
    """Both machines from the same state to the same resume point. -> (failures, kind, hook T)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sym, n, op, kind = HK[pc]
    stop = RES[pc]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.int_active = 0               # isolated event: no interrupt is delivered here, so LD A,I must not read the
    so.set_tracer(_Ports(ports=ports))      # accept-window P/V quirk (the hooks' second read relies on the handler running)
    if not _run(so, stop, pc in UNWIND):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns, vis, page)
    sp = machine(Sim, p, list(R), 'p')
    sp.int_active = 0
    turbo = []

    def nreg(reg, val):
        if reg == hwaddr.NR_TURBO:
            turbo.append(val)
        ns.nextreg(reg, val)
    install(sp, nreg)
    sp.set_tracer(_Ports(ns=ns, plo=lambda: p.pw.get(V_PLO, page[V_PLO]) |
                         p.pw.get(V_PLO + 1, page[V_PLO + 1]) << 8))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    patn0 = ns.patn
    hot = []

    def iff28():                                # the game's interrupt must never be able to start at a speed the
        if speed != 3 and sp.registers[RIFF] and ns.nr.get(hwaddr.NR_TURBO, 0) & 3 == 3 and not hot:   # hook set
            hot.append(sp.registers[RPC])
    try:
        reached = _run(sp, stop, pc in UNWIND, check=iff28)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if so.registers[RIFF] != sp.registers[RIFF]:
        fl.append('interrupt state differs')
    if p.romw:
        fl.append('hook wrote the ROM')
    if hot:
        fl.append('interrupts on at 28 MHz (PC %04X)' % hot[0])
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.nr.get(NR_MMU0) != 0xFF:
        fl.append('slot 0 left mapped to page %d' % ns.nr.get(NR_MMU0))
    if kind in FAST and 3 not in turbo and (kind != 'mirror' or any(ATTR0 <= a < ATTR0 + NCELL for a in o.ov)):
        fl.append('hook work not at 28 MHz (no NR 7 = 3 inside the hook)')
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    ao = {a - ATTR0: v for a, v in o.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    ap = {a - ATTR0: v for a, v in p.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    sw = {a - SHOFF: v for a, v in p.pw.items() if SHOFF <= a < SHOFF + NCELL}
    if kind == 'paint':
        if ap:
            fl.append('the painter wrote the ULA colours')
        if sw != ao:
            fl.append('hidden-copy writes differ from the original colour writes')
    elif kind in MIRRORS:
        if ap != ao:
            fl.append('ULA colour writes differ')
        if sw != ao:
            fl.append('hidden-copy writes differ from the original colour writes')
    elif ap or sw:
        fl.append('colour writes by a %s hook' % kind)
    if kind == 'clear':
        if any(ns.visible(1 + i) for i in range(NSPR)):
            fl.append('a figure sprite still shown after the whole-screen draw')
        if any(p.pw.get(FTAB + i, page[FTAB + i]) for i in range(NSLOT * FT_STEP)):
            fl.append('figure table not emptied by the whole-screen draw')
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if ATTR0 <= a < ATTR0 + NCELL or VRAM <= a < VRAM + 4:
            continue                            # colours compared above; HLIB_V_VREAD is the hook's own RAM
        if top - 64 <= a < top:                 # below SP at the resume point: dead stack
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    for k, v in ap.items():                     # commit the build's state
        vis[k] = v
    if bg is not None and kind != 'paint':      # the background: the original's colours without the painter's
        for k, v in ao.items():
            bg[k] = v
    for k, v in p.pw.items():
        page[k] = v
    event.bytes = ns.patn - patn0 + (len(ap) if kind in MIRRORS else 0)   # pattern bytes uploaded / colour cells stored
    return fl, kind, sp.registers[RT] - so.registers[RT]


class _Abort(Exception):
    pass


def verify(patch, rzx_path, stop=None, progress=None, collect=0, first_fail=False):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers, memory, colour writes (ULA and hidden copy) and, after each figure toggle, the slot's
    sprites against the plot's image; every frame: the hidden copy equals the original's colours; every attribute
    read outside the hooks sees the build's ULA byte equal to the original's. first_fail: stop at the first failure
    (negative controls). -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    class H:
        write_filter = set(range(ATTR0, ATTR0 + NCELL))
        read_filter = (0, frozenset(range(ATTR0, ATTR0 + NCELL)))

        def __init__(h):
            h.sim = None
            h.frame = 0
            h.in_site = None
            h.in_sp = 0
            h.pace = {}
            h.ft = h.fn = h.fb = 0
            h.worst_fb = 0
            h.fk = collections.Counter()
            h.worst = (0, 0, 0)
            h.nested_end = None
            h.prev = None
            h.irq_pcs = set()                   # PCs the original's accepted interrupts came before (cleared each frame)

        def get(h, a):
            m = h.sim.memory
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState()
            h.vis = bytearray(h.get(ATTR0 + i) for i in range(NCELL))
            h.bg = bytearray(h.vis)
            h.page = bytearray(patch.shpage)
            learned(h.page)
            h.page[SHOFF:SHOFF + NCELL] = h.vis     # the stub's setup copies the colours into the hidden copy
            h.model = FigModel()

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if 'first failure frame' not in c:
                c['first failure frame'] = h.frame
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))
            if first_fail:
                raise _Abort()

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if h.ft > h.worst[0]:
                h.worst = (h.ft, n, h.fn)
            h.worst_fb = max(h.worst_fb, h.fb)
            for k, v in h.fk.items():
                pk = h.pace[k]
                pk['worst_calls'] = max(pk.get('worst_calls', 0), v)
            h.fk = collections.Counter()
            h.ft = h.fn = h.fb = 0
            if progress and n % 1000 == 0:
                progress(n, c)
            if h.sim is None or h.in_site is not None:
                c['frames ending inside a patched span (not compared)'] += h.sim is not None
                return
            a = bytes(h.get(ATTR0 + i) for i in range(NCELL))
            c['frames checked: hidden copy == original colours'] += 1
            if a != bytes(h.page[SHOFF:SHOFF + NCELL]):
                h.fail('hidden copy differs from the original colours',
                       (sum(1 for i in range(NCELL) if a[i] != h.page[SHOFF + i]),))
            c['visible colour cells checked'] += NCELL
            c['ULA cells holding a figure colour (build)'] += sum(1 for x, y in zip(h.vis, h.bg) if x != y)
            c['ULA cells holding a figure colour (original)'] += sum(1 for x, y in zip(a, h.bg) if x != y)
            d = sum(1 for x, y in zip(a, h.vis) if x != y)
            if d:
                c['frames the ULA shows other colours than the original (clash removed)'] += 1
                c['cells (all frames) with the clash removed'] += d

        def on_write(h, a, v, pc, mem):
            if h.in_site is not None:
                return                          # inside a patched span: the event did it
            c['colour writes outside the hooks (ULA only)'] += 1
            if len(ex['colour writes outside the hooks (pc, cell)']) < 5:
                ex['colour writes outside the hooks (pc, cell)'].append((h.frame, pc, a))
            h.vis[a - ATTR0] = h.bg[a - ATTR0] = v
            h.fail('colour write outside the hooks (the hidden copy misses it)', (pc, a))

        def on_read(h, a, pc, mem):
            if h.in_site is not None:
                return
            c['colour reads outside the hooks'] += 1
            if h.get(a) != h.vis[a - ATTR0]:
                h.fail('colour read outside the hooks sees the build\'s ULA byte, not the original\'s', (pc, a))

        def on_interrupt(h, sim, prev_pc):
            if sim.registers[RIFF]:
                h.irq_pcs = {sim.registers[RPC]}

        def before(h, pc):
            prev, h.prev = h.prev, pc
            if h.nested_end and pc == RES[h.nested_end[0]]:   # back from a figure toggle inside another hook's span
                h.in_site, h.in_sp = h.nested_end[1:]
                h.nested_end = None
            if h.in_site is not None and (pc == RES[h.in_site] or h.in_site in UNWIND and h.sim.registers[RSP] > h.in_sp):
                h.in_site = None
            if pc in INTER_SITE and INTER_SITE[pc] != h.in_site and not (prev is not None and INTER_SITE[pc] <= prev < pc) \
                    and pc not in h.irq_pcs:    # the original's own next instruction, or an interrupt's return to the
                h.fail('jump into a patched instruction', (pc,))   # instruction it came before (inside a window's span)
            if pc not in HK:
                return
            nested = h.in_site is not None
            if nested and not (pc == FIG and h.in_site != FIG):
                return
            if nested:                          # the interrupt came inside another hook's span (the build's hook
                c['figure toggles inside another hook\'s span'] += 1   # runs with interrupts on too): checked alone
                outer, outer_sp = h.in_site, h.in_sp
            R = h.sim.registers
            h.in_site = pc
            h.in_sp = R[RSP]
            kind = HK[pc][3]
            c[kind] += 1
            if kind == 'figure':                # the hook's colour source: the hidden copy as it is now
                key = fig_key(h.get, R)
                exp = fig_expected(h.get, key, h.page) if key[0] in ENT else None
            fl, kind, t = event(patch, pc, h.get, R, h.ns, alt, psite, h.vis, h.page, h.bg)
            c['hook T ' + kind] += t
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0, bytes=0, worst_bytes=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['worst'] = max(pk['worst'], t)
            nb = getattr(event, 'bytes', 0)
            pk['bytes'] += nb
            pk['worst_bytes'] = max(pk['worst_bytes'], nb)
            h.fb += nb
            h.fk[kind] += 1
            h.ft += t
            h.fn += 1
            if kind == 'vread':
                a = R[6] << 8 | R[7]
                if ATTR0 <= a < ATTR0 + NCELL and h.get(a) != h.vis[a - ATTR0]:
                    c['walker reads of a painted cell (ULA differs)'] += 1
                    if 'first walker read of a painted cell' not in c:
                        c['first walker read of a painted cell'] = h.frame
                elif a < hwaddr.BANK_SIZE and alt[a] != h.get(a) or a in psite or VRAM <= a < VRAM + 4:
                    c['walker reads of a patched byte'] += 1
                    if 'first walker read of a patched byte' not in c:
                        c['first walker read of a patched byte'] = h.frame
            if kind == 'clear':
                h.model.clear()
            if kind == 'figure':
                slot, shown = h.model.toggle(key)
                if shown and not nb:
                    c['figures shown from the pattern pool (no upload)'] += 1
                c['figure toggles'] += 1
                if ENT.get(key[0], (0,))[0] == 4 and 'first 32 px figure' not in c:
                    c['first 32 px figure'] = h.frame
                if slot is None:
                    c['figure toggles with no sprite (unknown plotter or no free slot)'] += 1
                    fl.append('a figure toggle with no sprite (unknown plotter or no free slot)')
                else:
                    exp = exp if shown else None
                    c['figures shown' if shown else 'figures hidden'] += 1
                    if exp:
                        c['sprite pixels compared'] += len(exp)
                    fl += table_check(h.page, h.model)
                    fl += slot_check(h.ns, slot, exp, h.page)
                    fl += order_check(h.ns, h.model, h.page)
                    c['depth orders checked'] += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            if collect and sum(1 for s in states if s[0] == kind) < collect:
                states.append((kind, pc, list(R), bytearray(h.get(a) for a in range(65536))))
            if nested:
                h.nested_end = (pc, outer, outer_sp)

    hk = H()
    try:
        play_rzx(rzx_path, hk, stop=stop)
    except _Abort:
        c['stopped at the first failure'] = 1
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst, worst_bytes=hk.worst_fb)
    if not c['figure toggles'] and not first_fail:
        hk.fail('no figure hook reached: nothing verified')
    return c, ex, states


def unit_tests(patch, states, neg=False):
    """Every captured hook state again at all four CPU speeds, with every ULA colour cell different from the hidden
    copy (the hooks must use the copy) and an empty figure table (a figure hook shows its key in the first free
    slot of its size).
    -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    states = list(states) + [fig32_state(st) for st in states if st[0] == 'figure'][:1]
    for kind, pc, R, mem in states:
        for speed in hooklib.CLOCKS:
            m = bytearray(mem)
            get = m.__getitem__
            ns = NextState(speed)
            page = bytearray(patch.shpage)
            learned(page)
            page[SHOFF:SHOFF + NCELL] = m[ATTR0:ATTR0 + NCELL]
            vis = bytearray(x ^ 0x3F for x in m[ATTR0:ATTR0 + NCELL])  # every ULA cell differs from the copy
            if kind in ('figure', 'clear'):
                for i in range(128):        # every sprite shown first (a pattern no figure uses): the hook's own must
                    ns.attr[i] = [40, 40, 0, 0xC0 | 0x3F, 0xC0]     # be right, the clear must hide every figure id
            if kind == 'clear':
                page[FTAB:FTAB + NSLOT * FT_STEP] = bytes([1]) * (NSLOT * FT_STEP)   # a full table: the hook empties it
            if kind == 'figure':                # the plot's key before the hook runs (B1 read it for 'clear')
                key = fig_key(get, R)
                exp = fig_expected(get, key, bytes(page)) if key[0] in ENT else None
            fl, _k, _t = event(patch, pc, get, R, ns, alt, psite, vis, page)
            if kind == 'figure':
                model = FigModel()
                slot, shown = model.toggle(key)
                if slot is not None:
                    fl += slot_check(ns, slot, exp, page) + order_check(ns, model, page)
            c['%s cases' % kind] += 1
            if fl:
                c['%s: %s FAIL!' % (kind, fl[0])] += 1
    return c


def fig32_state(st, at=TAIL, x=100, y=80):
    """A figure state turned into a 32 px plot (local.plot.e32x16, first reached at frame 38,476 of the recording,
    past the quick verify): a descriptor at `at` (entry word, one graphic pointer) and a 16 x 4-byte graphic after
    it, in a copy of the captured memory (the start-up tail's place: bytes the game never runs). -> a 'figure' state."""
    import random
    kind, pc, R, mem = st
    m = bytearray(mem)
    rnd = random.Random(32)
    gfx = at + 16
    m[at:at + 4] = bytes([S('local.plot.e32x16') & 255, S('local.plot.e32x16') >> 8, gfx & 255, gfx >> 8])
    m[gfx:gfx + 64] = bytes(rnd.randrange(256) for _ in range(64))
    R = list(R)
    R[RA], R[4], R[5], R[6], R[7] = 0, at >> 8, at & 255, x, y
    return 'figure', pc, R, m


def vread_unit(patch):
    """hooklib.vread_verify over the build's own table: every patched byte and HLIB_V_VREAD read back as the original
    through e_vread, the alt-ROM area as the 48K ROM's 0xFF, the edges and 300 random addresses live."""
    import random
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    rnd = random.Random(7)
    base = bytearray(rnd.randrange(256) for _ in range(0x10000))
    base[:hwaddr.SCREEN] = patch.rom
    for a, v in patch.vread_changes.items():
        base[a] = v
    get = base.__getitem__
    ns = NextState()
    page = bytearray(8192)
    vis = bytearray(base[ATTR0:ATTR0 + NCELL])

    tsp = 0xEF00                # not-address: the unit test's own stack in a random memory image, not a game address

    def read(a):
        R = [0] * 32
        R[6], R[7], R[RSP], R[RPC], R[RIFF] = a >> 8, a & 255, tsp, VREAD, 1
        stack = {tsp - 4: 0, tsp - 3: 0}
        p = _OvP(lambda x: stack.get(x, get(x)), alt, psite, ns, vis, page)
        p.ov.update({tsp + i: 0 for i in range(4)})
        sp = machine(Sim, p, R, 'p')
        install(sp, ns.nextreg)
        sp.set_tracer(_Ports(ns=ns))
        _run(sp, RES[VREAD])
        return sp.registers[RA]
    changes = {a: v for a, v in patch.vread_changes.items()}
    changes.update({a: 0xFF for s, n, src in alt_chunks(*patch.altrom) for a in range(s, s + n)})
    live = lambda a: alt[a] if a < hwaddr.BANK_SIZE else psite.get(a, get(a))
    probes = [a for a in (rnd.randrange(0x10000) for _ in range(300))
              if not ATTR0 <= a < ATTR0 + NCELL and a not in changes and not tsp - 16 <= a < tsp + 4]
    return hooklib.vread_verify(read, changes, live, None, patch.vtab_ranges, probes)


SPEED_OFF = 'every NR 7 = 3'      # negative: every NEXTREG 7,3 (ED 91 07 03) of the alt ROM hooks NOPped
NEGATIVES = (   # (name, hook label, replacement bytes or None for the computed one): each must be caught
    ('painter store skipped (hidden copy not painted)', 'neg_paint', b'\0'),
    ('walker reads the ULA cell instead of the hidden copy', 'neg_attr', b'\0\0'),
    ('attribute writer not mirrored into the hidden copy', 'neg_mirror', b'\0'),
    ('erase leaves the sprites shown', 'neg_erase', b'\xc9\0\0'),
    ('pattern table indexed by 2 A, not 4 A (wrong pixels)', 'neg_pix', b'\0'),
    ('whole-screen draw leaves the sprites', 'neg_cls', b'\xc9'),   # RET: no sprite hidden
    ('small figure slots never used (6 big slots only)', 'neg_small', b'\xf6\x01\x00'),   # OR 1 / NOP: none free
    ('32 px figures lose their fourth graphic byte', 'neg_w32', b'\xfe\xff'),   # CP 255: never the 32 px width
    ('virtual read removed (the live byte, as LD A,(HL))', 'neg_vread', None),
    ('pattern pool: a miss not uploaded (stale patterns)', 'neg_cache', b'\0\0\0'),   # no CALL upall
    ('mask removed (figures show through each other)', 'neg_mask', b'\xaf'),   # XOR A for LD A,E: no mask
    ('front and back figures swapped (depth order reversed)', 'neg_depth', b'\x30'),   # JR NC: the higher one in front
    ('figure broken up (stripes and holes in the ink)', 'neg_brk', b'\xe6\xaa'),   # AND 0xAA: every other ink pixel
    ('speed switch dropped (every NR 7 = 3 removed: hooks at the caller\'s speed)', 'neg_speed', SPEED_OFF),
)


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        q = Patch(patch.prof)
        if new is SPEED_OFF:
            code = bytes(q.rom_code).replace(b'\xed\x91\x07\x03', bytes(4))
            if code == bytes(q.rom_code):
                raise ValueError('no NEXTREG 7,3 in the hooks')
            q = Patch(patch.prof, code)
            q.vread_table(getattr(patch, 'tail_orig', None))
            out.append((name, q))
            continue
        if new is None:                         # JR ev_live after the speed switch: the live byte, as LD A,(HL)
            new = bytes([0x18, (q.syms['ev_live'] - (q.syms['neg_vread'] + 2)) & 255])
        if q.syms[sym] < 0x2000:                # figure code in SHPAGE
            off = q.syms[sym] - q.syms['pcode']
            code = bytearray(q.page_code)
            code[off:off + len(new)] = new
            q = Patch(patch.prof, None, bytes(code))
        else:
            off = q.syms[sym] - ROM_ORG
            code = bytearray(q.rom_code)
            code[off:off + len(new)] = new
            q = Patch(patch.prof, bytes(code))
        q.vread_table(getattr(patch, 'tail_orig', None))
        out.append((name, q))
    return out


def pace_lines(patch):
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame (worst %d), mean %.0f T added a call (worst %d), block bytes a call mean %.1f '
           '(worst %d)' % (k, v['calls'], v['calls'] / n, v.get('worst_calls', 0), v['t'] / max(1, v['calls']), v['worst'],
                           v.get('bytes', 0) / max(1, v['calls']),
        v.get('worst_bytes', 0)) for k, v in sorted(P['per'].items())]
    w = P['worst']
    out.append('worst frame (%d): %d T added by %d hook calls (simulator T: the figure hook runs at 28 MHz), frame length '
               '69888 T; worst frame block bytes %d' % (w[1], w[0], w[2], P.get('worst_bytes', 0)))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figure toggles as sprites over the XOR pixels, hidden attribute copy, virtual read)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s %s' % (k, v) for k, v in COLOUR_NAMES.items()))
    vu = vread_unit(patch)
    vf = {k: v for k, v in vu.items() if k.endswith('!')}
    say('VRead unit: %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(vu.items())))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        fails.update(vf)
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        outcomes, where = {}, {}
        for nm, q in negative_patches(patch):
            long_ = 'virtual read' in nm or 'walker' in nm
            nc = verify(q, r, stop=None if long_ else min(quick or 1500, 1500), first_fail=True)[0]
            nu = {} if long_ else unit_tests(q, states)
            outcomes[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in nu)
            where[nm] = nc.get('first failure frame')
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        for nm in outcomes:
            say('Negative  : %s: %s%s' % (nm, 'caught' if outcomes[nm] else 'MISSED',
                                          '' if where[nm] is None else ' (first failure at frame %d)' % where[nm]))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d paint, %d mirror, %d vread, %d figure hooks, %d toggles, '
            '%d shown, %d sprite pixels -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['paint'], c['mirror'], c['vread'], c['figure'],
                c['figure toggles'], c['figures shown'], c['sprite pixels compared'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        visiblecheck.report(runchecks.RUN, 'every frame, each ULA colour cell against the background (the original\'s '
                            'colours without the painter\'s writes)', c['visible colour cells checked'],
                            c['ULA cells holding a figure colour (build)'],
                            c['ULA cells holding a figure colour (original)'])
        say('Colour map: %s' % '; '.join('%s %d' % (k, v) for k, v in sorted(c.items())
                                          if k.startswith(('frames', 'cells', 'first', 'walker', 'colour', 'ULA', 'visible'))))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
