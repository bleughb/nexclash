"""Where Time Stood Still (Denton Designs / Ocean, 1988, 128K) engine 'where_time_stood_still'. Additive module:
reachable only through is_where_time_stood_still(). Facts, design, evidence: games/where_time_stood_still.md.

The game shows two screens by turns: each update it copies its scenery buffer to the hidden screen, plots the figures
straight onto it (two masked plotters, a mask buffer deciding a pixel at a time what scenery is in front), draws any
panel over them and flips. The hooks (asm/where_time_stood_still_hooks.asm) run the game's own plotter three times on
the figure's own box - as it is and complemented - put the box back, and show the figure as 4-bit sprites in the
hidden screen's own set, which the flip's hook puts on show. A panel or text routine that draws after the figures
first puts them back into the screen, so it covers them as it always did.

The in-game menu (G and H) is in the sprite build. The engine can still make a build with the original graphics (the
flip's hook alone), but the .nxc does not offer it: the game is monochrome, so there is no colour to clash and no
reason for the option (owner, 2026-12-08). The .nxc offers the three archive trainers and accepts the release tapes; the .nxcr carries the NXC project's mapping of the release (sprites, masks, scenery, maps, playfields, HUD,
inventory, font, text, music, effects) and the Erbe tape's loading picture.
"""
import collections

from . import enginekit, hooklib, hwaddr, simpool, simrun, sitetable, z80tonex
from .detectors import is_where_time_stood_still  # noqa: F401  (the engine's detector lives with the others)

T = sitetable.load('where_time_stood_still')
CMP = tuple(hooklib.CMP_R)
DATA_PAGE = 26                      # hook state, at slot 2 while a hook runs
ROM_PAGE = 24                       # the alt ROM image's source: the stub copies it
SETMAX, LIST, V_NSPR, V_NFIG, V_ULA, V_SHOWN = 64, 0x200, 17, 16, 15, 19   # asm: the data page's layout
PUBLISHER = 'Ocean, 1988'
WINDOW = (2, 29, 8, 151)            # the play window: columns, pixel rows
SCREEN_LEN = 0x1B00                 # not-address: a screen's pixels and attributes, in bytes
DEAD_STACK = 48                     # bytes below SP that differ after a hook: the passes' and the handler's pushes
IRQ_STACK = 28                      # bytes the interrupt handler pushes below the interrupted SP (evidence/isr.txt: 26)
HANDLER_PAGES = [11, 4, 5]          # slots 3-5, the handler's: bank 5's second half, bank 2 (evidence/isr.txt)
A_, F_, SP_, R_, PC_, T_ = 0, 1, 12, 15, 24, 25

PLOTS = {T.site('local.plot16.entry2'): ('h_p16', 3, T.site('local.plot16.rows') + 1),
         T.site('local.plot24.entry2'): ('h_p24', 4, T.site('local.plot24.rows') + 1)}
FLIP = T.site('local.flip.page_call')
BURNS = {T.site('local.panel.page_call'): 'call', T.site('local.dots.page_jump'): 'jump'}    # sites of h_over
PAGING = T.site('local.paging')
PLOT_SCREEN = T.site('local.plot.screen')
BLOCKS, BASE_LOW, BASE_HIGH = T.site('local.blocks.table'), T.site('local.blocks.base_low'), T.site('local.blocks.base_high')
TILES, STAMPS = T.site('local.tiles'), T.site('local.stamps.pointers')
C000 = 3 * hwaddr.BANK_SIZE                 # the slot 6-7 window a 128K bank is paged into
AY_MASK, AY_REG, AY_DATA = 0xC002, 0xC000, 0x8000   # not-address: the AY ports' decode (FFFD select and read, BFFD write)


def load_profile():
    return enginekit.load_profile('where_time_stood_still')


# ---- the in-game menu (asm/pause; docs/PAUSE-MENU.md): its two pictures ----------------------------------------------

# (the title, Home's lines, Options' title, the three trainers' lines, back, resume)
MENU_TEXT = ('WHERE TIME STOOD STILL', 'GAME PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
             ('3 INFINITE STRENGTH', '4 INFINITE FOOD', '5 INFINITE AMMO'), '1  BACK', 'ENTER  RESUME')
MENU_ROWS = (7, 10, 13)                 # Options: each trainer's row; its ON / OFF at column 25 (asm pz_show)
PIX = hwaddr.SCREEN_SIZE                # a screen's pixel bytes: its attributes follow


def menu_picture(title, lines):
    """A screen in the shared menu's layout: a panel (rows 2-21, columns 1-30), the title on row 4, each (row, text,
    attribute) from column 3, in the runtime's font. -> (packed as runtime.inc's draw reads it, the 6,912 bytes)."""
    from pathlib import Path
    font = (Path(__file__).resolve().parent.parent / 'asm' / 'pause' / 'art' / 'menu-font.bin').read_bytes()
    scr = bytearray(6912)
    for row in range(2, 22):
        scr[PIX + row * 32 + 1:PIX + row * 32 + 31] = bytes((0o17,)) * 30
    for row, text, attr in [(4, title, 0o16)] + list(lines):
        for i, ch in enumerate(text):
            col = 3 + i
            scr[PIX + row * 32 + col] = attr
            for j in range(8):
                y = row * 8 + j
                scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col] = font[(ord(ch) - 32) * 8 + j]
    out, i = bytearray(), 0
    while i < 6912:                     # a run of 3 or more: (127 + n, byte); else up to 128 literal bytes: (n - 1, bytes)
        n = 1
        while n < 128 and i + n < 6912 and scr[i + n] == scr[i]:
            n += 1
        if n >= 3:
            out += bytes((127 + n, scr[i]))
            i += n
            continue
        j = i + 1
        while j < 6912 and j - i < 128 and not (j + 2 < 6912 and scr[j] == scr[j + 1] == scr[j + 2]):
            j += 1
        out += bytes((j - i - 1,)) + scr[i:j]
        i = j
    return bytes(out), bytes(scr)


_ART = []


def menu_pictures():
    """-> ((Home packed, its 6,912 bytes), (Options packed, its bytes))."""
    if not _ART:
        title, paused, resume, options, head, trainers, back, resume2 = MENU_TEXT
        _ART.append((menu_picture(title, [(7, paused, 0o15), (13, resume, 0o17), (15, options, 0o17)]),
                     menu_picture(head, [(r, t, 0o17) for r, t in zip(MENU_ROWS, trainers)]
                                  + [(17, back, 0o17), (19, resume2, 0o17)])))
    return _ART[0]


def unpack(packed):
    """runtime.inc's draw, in Python: -> the bytes a packed picture gives."""
    out, i = bytearray(), 0
    while i < len(packed):
        n = (packed[i] & 127) + 1
        if packed[i] & 128:
            out += bytes((packed[i + 1],)) * n
            i += 2
        else:
            out += packed[i + 1:i + 1 + n]
            i += 1 + n
    return bytes(out)


class Patch:
    """The sites, the alt ROM image (hook code over ROM 0 from rom_start, then the stub's register block), the
    data page, the menu page (code, the two pictures, its stack) and the setup the stub calls.
    stock: the build with the original graphics: one site, the flip's CALL to h_stock (the in-game menu only)."""
    uses_printer_buffer = True
    keep_printer_buffer = True          # NEXLOAD leaves its own bytes in 0x5B00-0x5BFF: the stub puts the snapshot's back
    hook_page_data = b''

    def __init__(self, source=None, stock=False):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = bytes.fromhex(h['rom'])
        self.source, self.stock = source, stock
        self.name = 'Where Time Stood Still %s' % ('original graphics, in-game menu' if stock else 'hardware sprites')
        s = self.syms
        if (s['MENU_PAGE'], s['BACKUP_PAGE']) != (DATA_PAGE + 1, ROM_PAGE + 1):
            raise ValueError('the menu and backup pages are the second halves of the data and ROM banks')
        lo = s['rom_start']
        self.regblock = (lo + len(self.code) + 15) & ~15
        self.altrom = self.altrom0 = (lo, self.regblock + 32)
        self.slot1 = (ROM_PAGE, self.regblock)
        self.tail_addr = T.site('start.tail')
        self.setup_call = z80tonex.STUB_ORG + 0x1000
        self.stub_extra = bytes.fromhex(h['setup'])
        page = bytearray(z80tonex.rom128_0()[0x2000:])
        page[lo - 0x2000:lo - 0x2000 + len(self.code)] = self.code
        self.page = bytes(page)
        menu = bytearray(8192)
        code = bytes.fromhex(h['menu'])
        menu[:len(code)] = code
        (home, _h), (options, _o) = menu_pictures()
        org, low = s['MENU_ORG'], s['MENU_ORG'] + 0x1F00     # the menu page's stack lies above low (asm M_STACK)
        for at, packed, end in ((s['HOME_ART'], home, s['OPTIONS_ART']), (s['OPTIONS_ART'], options, low)):
            if at + len(packed) > end:
                raise ValueError('a menu picture does not fit its place in the menu page')
            menu[at - org:at - org + len(packed)] = packed
        self.menu_page = bytes(menu)
        self.extra_banks = {ROM_PAGE // 2: self.page + bytes(8192), DATA_PAGE // 2: bytes(State().data) + self.menu_page}
        self.sites = []
        if stock:
            old = T.expected('local.flip.page_call')[:3]
            self.sites.append((T.site('local.flip.page_call'), old, bytes((0xCD, s['h_stock'] & 255, s['h_stock'] >> 8))))
            return
        for name, sym in (('local.plot16.entry2', 'h_p16'), ('local.plot24.entry2', 'h_p24')):
            old = T.expected(name)[:4]
            self.sites.append((T.site(name), old, bytes((0xC3, s[sym] & 255, s[sym] >> 8, old[3]))))
        for name, sym, op in (('local.flip.page_call', 'h_flip', 0xCD), ('local.panel.page_call', 'h_over', 0xCD),
                              ('local.dots.page_jump', 'h_over', 0xC3)):
            old = T.expected(name)[:3]
            self.sites.append((T.site(name), old, bytes((op, s[sym] & 255, s[sym] >> 8))))

    def apply(self, snap):
        bank = bytearray(snap.banks[2])
        for addr, old, new in self.sites:
            if bytes(snap.read(addr + i) for i in range(len(old))) != old:
                raise ValueError('Where Time Stood Still: the bytes at %04X are not the game\'s' % addr)
            off = addr - 2 * hwaddr.BANK_SIZE              # bank 2 sits in the third 16K
            bank[off:off + len(new)] = new
        snap.banks[2] = bytes(bank)


def build(source, destination, stock=False):
    """The sprite build of the start snapshot (stock: the original graphics with the in-game menu)
    -> (patch, what z80tonex.convert returns)."""
    patch = Patch(source, stock)
    return patch, z80tonex.convert(str(source), str(destination), quiet=True, patch=patch)


def boot_check(nex, source, patch):
    """Boot the .nex in the Next model, with and without NEXLOAD's leftovers: registers, RAM (the sites patched, the
    tail's bytes excepted) and both alt ROM images at the game's first instruction. -> problems"""
    import copy
    from . import nextboot
    s = z80tonex.Z80Snapshot(str(source))
    pc = s.pc
    want = bytearray(s.banks[5] + s.banks[2] + s.banks[s.port7ffd & 7])
    tail_addr = T.site('start.tail')
    if patch is None:
        tail = z80tonex.build_tail(s, tail_addr)
    else:
        for addr, old, new in patch.sites:
            want[addr - hwaddr.BANK_SIZE:addr - hwaddr.BANK_SIZE + len(new)] = new
        tail = z80tonex.build_tail(s, tail_addr, patch.slot1, True)
        rom_patch = copy.copy(patch)
        page = bytearray(patch.page)
        page[patch.regblock - 0x2000:patch.regblock - 0x2000 + len(tail[3])] = tail[3]
        rom_patch.page = page
    bad = []
    for nl in (False, True):
        try:
            st = nextboot.boot(str(nex), pc, nexload=nl, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append(('boot never reached the game start', nl, str(e)[:160]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda hi, lo: R[hi] * 256 + R[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
               "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
               'R': R[15], 'IM': R[27], 'IFF': bool(R[26])}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
               "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
               'R': s.r, 'IM': s.im, 'IFF': bool(s.iff1)}
        bad += [('register at the game start', nl, k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        lo, hi = tail_addr, tail_addr + len(tail[0])
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != want[a - hwaddr.SCREEN] and not lo <= a < hi]
        if diffs:
            bad.append(('RAM at the game start differs', nl, len(diffs), ['%04X' % a for a in diffs[:6]]))
        if patch is not None:
            for n, img in ((0, nextboot.alt_image0(rom_patch)), (1, nextboot.alt_image(rom_patch))):
                if bytes(st['alt'][n]) != bytes(img):
                    bad.append(('alt ROM image differs', nl, n))
            bad += [('ROM access', nl, x) for x in st['bad']]
    return bad


# ---- the machine a hook runs on ------------------------------------------------------------------------------------

_ROM0 = []


def rom0():
    if not _ROM0:
        from skoolkit.pagingtracer import Memory
        _ROM0.append(bytes(Memory().roms[0]))
    return _ROM0[0]


class View:
    """The 64K a 128K game sees on the Next: 8K pages by MMU slot, the ROM in slots 0-1 (ROM 0 with the hook code
    over it when patched), 7FFD paging as the Next does it (slots 6-7, and the ROM back in slots 0-1)."""

    def __init__(self, banks, o7ffd, patch=None, data=None, extra=None):
        self.pages = {}
        for b in range(8):
            self.pages[2 * b] = bytearray(banks[b][:8192])
            self.pages[2 * b + 1] = bytearray(banks[b][8192:])
        if data is not None:
            self.pages[DATA_PAGE] = data
        self.pages.update(extra or {})              # the menu page and the backup page: {page: bytearray}
        self.rom = bytearray(rom0())
        if patch is not None:
            lo = patch.syms['rom_start']
            self.rom[lo:lo + len(patch.code)] = patch.code
        self.mmu = [255, 255, 10, 11, 4, 5, 0, 1]
        self.romw = 0
        self.o7ffd = 0
        self.out7ffd(o7ffd)
        if patch is not None:
            for addr, old, new in patch.sites:
                for i, v in enumerate(new):
                    self[addr + i] = v

    def out7ffd(self, v):
        self.o7ffd = v
        self.mmu[6], self.mmu[7] = 2 * (v & 7), 2 * (v & 7) + 1
        self.mmu[0] = self.mmu[1] = 255

    def bank(self, b):
        return bytes(self.pages[2 * b]) + bytes(self.pages[2 * b + 1])

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        p = self.mmu[a >> 13]
        if p == 255:
            return self.rom[a]
        return self.pages[p][a & 0x1FFF]

    def __setitem__(self, a, v):
        p = self.mmu[a >> 13]
        if p == 255:
            self.romw += 1
        else:
            self.pages[p][a & 0x1FFF] = v


class Plain:
    """The tracer of the unpatched side: 7FFD paging, nothing else."""

    def __init__(self, view):
        self.view = view

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0x8002 == 0:                  # not-address: the 7FFD port decode mask
            self.view.out7ffd(value)


class Model(hooklib.NextModel):
    """hooklib's Next with the sprite state kept between hooks, the MMU and 7FFD on the View. keys(high byte) -> the
    keyboard's half-row (None: no key); nr: NextReg values before the hook (the in-game menu's cases). The AY
    (FFFD / BFFD) only with ay=True: a hook that writes it otherwise is an unexpected port write."""

    def __init__(self, sim, st, view, speed=0, keys=None, nr=None, ay=False):
        super().__init__(sim, speed, t_line=228, lines=311)
        self.real = st.real
        self.pattern, self.attrs = st.pattern, st.attrs
        self._shown = None
        self.view = view
        self.io = []
        self.uploads = set()
        self.keys = keys
        self.nr.update(nr or {})
        self.ay, self.aysel, self.ay_on = (dict(st.ay) if ay else {}), 0, ay

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.view.mmu[reg - 0x50] = v
        return super().nextreg(reg, v)

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA and 0x50 <= self.sel <= 0x57:
            return self.view.mmu[self.sel - 0x50]
        if port & 255 == 0xFE:
            return self.keys(port >> 8) if self.keys else 0xFF
        if self.ay_on and port & AY_MASK == AY_REG:
            return self.ay.get(self.aysel, 0)
        return super().read_port(regs, port)

    def shown4(self):
        return {(a[3] & 63) << 1 | (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80}

    def write_port(self, regs, port, v, *args):
        if port & 0x8002 == 0:                  # not-address: the 7FFD port decode mask
            self.view.out7ffd(v)
        elif port & 255 == 0x5B:
            p = self.pidx >> 7
            if p not in self.uploads:
                self.uploads.add(p)
                if p in self.shown4():
                    self.c['upload into a pattern on show!'] += 1
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA, hwaddr.PORT_SPRITE_SLOT) or port & 255 == 0x57:
            super().write_port(regs, port, v, *args)
        elif self.ay_on and port & AY_MASK == AY_REG:
            self.aysel = v
        elif self.ay_on and port & AY_MASK == AY_DATA:
            self.ay[self.aysel] = v
        else:
            self.io.append((port, v))


class State:
    """What persists between hooks on the patched side: the data page, the sprites, and each screen as the patched
    game has it (pscreen: the original's with the sprite figures left out)."""

    def __init__(self):
        self.data = bytearray(8192)
        fig = 0x640 + 0x4000                            # not-address: v_figs in the mapped page
        self.data[20], self.data[21] = fig & 255, fig >> 8
        self.pattern = bytearray(16384)                # not-address: the sprite pattern memory, 16K
        self.attrs = [[0] * 5 for _ in range(128)]
        self.real = 0.0
        self.pscreen = {5: None, 7: None}
        self.expect = {0: [], 1: []}                    # figures expected as sprites in each set, in plot order
        self.extra = {}                                 # the menu page and the backup page, once a patch is known
        self.ay = {}

    def pages(self, patch):
        """{page: bytearray} of the menu and backup pages, kept between hooks as the Next keeps them."""
        if not self.extra:
            self.extra = {DATA_PAGE + 1: bytearray(patch.menu_page), ROM_PAGE + 1: bytearray(8192)}
        return self.extra


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def run(view, regs, stop_pc, stop_sp, st=None, speed=0, limit=4000000, keys=None, nr=None, ay=False, on=None, floor=None):
    """Run from regs to (stop_pc, stop_sp). st: the patched side (the Next model); None: the plain machine. keys, nr,
    ay: as Model takes them; on: {pc: f(registers, view, model)} called before the instruction there.
    floor (patched side): the interrupt-safety check before every instruction run with interrupts on, as the game's
    handler may land on any of them: IX, IY and I as at the entry, slots 3-5 (the handler's) the game's pages, and with
    SP in the data page at least IRQ_STACK bytes above floor (the hook stack's lowest byte). Failures in model.irq.
    -> (registers, model or None, real T at 3.5 MHz)."""
    s = simpool.machine(_rw(), view, list(regs), 'wtss-p' if st else 'wtss-o')
    if st is not None:
        m = Model(s, st, view, speed, keys, nr, ay)
        t0 = m.now()
    else:
        m = None
        s.set_tracer(Plain(view))
        t0 = s.registers[T_]
    R, ops, n = s.registers, s.opcodes, 0
    ref, mmu, irq, checked = (R[8], R[9], R[10], R[11], R[14]), view.mmu, [], 0
    while n == 0 or R[PC_] != stop_pc or R[SP_] != stop_sp:
        if on and R[PC_] in on:
            on[R[PC_]](R, view, m)
        if floor is not None and R[26]:
            checked += 1
            if len(irq) < 3:
                if (R[8], R[9], R[10], R[11], R[14]) != ref:
                    irq.append(('IX, IY or I changed', '%04X' % R[PC_]))
                if mmu[3:6] != HANDLER_PAGES:
                    irq.append(('a slot the handler uses is not the game\'s', '%04X' % R[PC_], mmu[3:6]))
                if mmu[2] == DATA_PAGE and R[SP_] >> 13 == 2 and R[SP_] - IRQ_STACK < floor:
                    irq.append(('no room for the handler under SP', '%04X' % R[PC_], '%04X' % R[SP_]))
        ops[view[R[PC_]]]()
        n += 1
        if n > limit:
            raise AssertionError('no return to %04X (at %04X)' % (stop_pc, R[PC_]))
    if m is not None:
        m.irq, m.irq_checked = irq, checked
    if st is not None:
        st.real = m.now()
        return list(R), m, m.now() - t0
    return list(R), None, R[T_] - t0


# ---- pictures --------------------------------------------------------------------------------------------------------

def down(a):
    a += 0x100
    if a & 0x700:
        return a
    a -= 0x800
    lo = (a & 0xFF) + 0x20
    a = (a & 0xFF00) | (lo & 0xFF)          # not-address: high byte mask
    return a + 0x800 if lo > 0xFF else a


def box_cells(start, rows, width):
    """[(offset in the screen, x pixel of the byte, y)] of the box, the plotters' way (INC L across)."""
    out, a = [], start
    for _ in range(rows):
        for i in range(width):
            b = (a & 0xFF00) | ((a + i) & 0xFF)          # not-address: high byte mask
            o = b & 0x1FFF
            y = ((o >> 8) & 0x18) << 3 | ((o >> 2) & 0x38) | ((o >> 8) & 7)
            out.append((o, (o & 31) * 8, y))
        a = down(a)
    return out


def sprite_pixels(st, attrs):
    """{(x, y): 0 cut-out / 1 ink} of the sprites, later ones over earlier ones. attrs: 5-byte records."""
    px = {}
    for a in attrs:
        if not a[3] & 0x80:
            continue
        pid = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        base = pid * 128
        for i in range(128):
            v = st.pattern[base + i]
            for k, n in ((0, v >> 4), (1, v & 15)):
                if n != 3:
                    px[(x0 + (i % 8) * 2 + k, y0 + i // 8)] = n
    return px


def set_list(st, s):
    n = st.data[V_NSPR + s]
    base = LIST + s * SETMAX * 5
    return [list(st.data[base + 5 * i:base + 5 * i + 5]) for i in range(n)]


def bit(screen, x, y):
    o = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)
    return screen[o] >> (7 - (x & 7)) & 1


# ---- the differential test -------------------------------------------------------------------------------------------

class Frozen:
    """A machine state kept from the recording: the eight banks, 7FFD, the registers, and the hook state then."""

    def __init__(self, banks, o7ffd, regs, st=None):
        self.banks, self.o7ffd, self.regs, self.st = [bytes(b) for b in banks], o7ffd, list(regs), st

    def __getitem__(self, a):
        b = (None, 5, 2, self.o7ffd & 7)[a >> 14]
        return self.banks[b][a & 0x3FFF] if b is not None else rom0()[a]


class Checker:
    """At a hooked site: the original and the patched code run from the same state to the same return; registers
    (R included), 7FFD, RAM outside the screens and the dead stack, and the pictures are compared. Failure keys
    end in '!'."""

    def __init__(self, patch, st=None, floor=None):
        self.patch, self.st = patch, st or State()
        self.floor = patch.syms['v_pace'] + 26 if floor is None else floor    # asm: hlib_pace's 26 bytes, the stack above
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.skip = {a + i for a, old, new in patch.sites for i in range(len(new))}
        self.drift = {'now': 0.0, 'lo': 0.0, 'hi': 0.0}
        self.times = collections.defaultdict(list)
        self.speed = 0

    def fail(self, key, detail):
        self.c[key] += 1
        if len(self.ex[key]) < 5:
            self.ex[key].append(detail)

    def sides(self, mem, R, stop_pc, stop_sp):
        st = self.st
        banks = [bytes(b) for b in mem.banks]
        o = View(banks, mem.o7ffd)
        ro, _, to = run(o, R, stop_pc, stop_sp)
        pb = list(banks)
        for b in (5, 7):
            if st.pscreen[b] is None:
                st.pscreen[b] = bytearray(banks[b][:SCREEN_LEN])
            pb[b] = bytes(st.pscreen[b]) + banks[b][SCREEN_LEN:]
        p = View(pb, mem.o7ffd, self.patch, st.data, st.pages(self.patch))
        rp, m, tp = run(p, R, stop_pc, stop_sp, st, self.speed, floor=self.floor)
        for b in (5, 7):
            st.pscreen[b] = bytearray(p.bank(b)[:SCREEN_LEN])
        if m.nr[7] & 3 != self.speed:
            self.fail('the CPU speed is not the caller\'s after a hook!', (R[PC_], self.speed, m.nr[7]))
        return banks, o, ro, p, rp, m, to, tp

    def common(self, kind, pc, o, ro, p, rp, m):
        c = self.c
        c['hooks'] += 1
        c['R comparisons'] += 1
        bad = [i for i in CMP if ro[i] != rp[i]]
        if kind == 'plot' and bad == [4]:
            # D at a plotter's return is a screen byte: it differs where the box overlaps an earlier figure, which
            # the patched screen does not hold. D is dead there (probes/wt_dlive.py: nothing differs by the next HALT).
            c['plot: D differs (a screen byte, dead at the return)'] += 1
        elif bad:
            self.fail('%s: registers differ!' % kind, (pc, bad, [ro[i] for i in bad], [rp[i] for i in bad]))
        if o.o7ffd != p.o7ffd:
            self.fail('%s: 7FFD differs!' % kind, (pc, o.o7ffd, p.o7ffd))
        if p.mmu[2:6] != [10, 11, 4, 5]:
            self.fail('%s: a game slot left unmapped!' % kind, (pc, list(p.mmu)))
        if p.romw:
            self.fail('%s: write to the ROM!' % kind, (pc, p.romw))
        sp = ro[SP_]
        for b in range(8):
            x, y = o.bank(b), p.bank(b)
            if x == y:
                continue
            base = {5: hwaddr.BANK_SIZE, 2: 2 * hwaddr.BANK_SIZE}.get(b)
            for i in range(hwaddr.BANK_SIZE):
                if x[i] != y[i]:
                    if b in (5, 7) and i < SCREEN_LEN:
                        continue
                    a = base + i if base is not None else None
                    if a is not None and (a in self.skip or sp - DEAD_STACK <= a < sp):
                        continue
                    self.fail('%s: RAM differs!' % kind, (pc, b, i, x[i], y[i]))
                    break
        if m.c.get('upload into a pattern on show!'):
            self.fail('%s: upload into a pattern on show!' % kind, pc)
        if m.io:
            self.fail('%s: unexpected port write!' % kind, (pc, m.io[:3]))
        c['instructions checked for interrupt safety'] += m.irq_checked
        if m.irq:
            self.fail('%s: interrupt safety!' % kind, (pc, m.irq))

    def pace(self, kind, to, tp):
        """The hook's real time against the original's: each event's difference, and the running sum (the drift)."""
        d = tp - to
        self.times[kind].append(d)
        self.drift['now'] += d
        self.drift['lo'], self.drift['hi'] = min(self.drift['lo'], self.drift['now']), max(self.drift['hi'], self.drift['now'])

    def plot(self, pc, mem, R):
        c, st = self.c, self.st
        sym, width, oper = PLOTS[pc]
        sp = R[SP_]
        ret = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
        start, rows = mem[PLOT_SCREEN] | mem[PLOT_SCREEN + 1] << 8, mem[oper]
        hidden = 5 if mem[PAGING] & 8 else 7
        s = 0 if hidden == 5 else 1
        n0 = st.data[V_NSPR + s]
        before_p = bytes(st.pscreen[hidden]) if st.pscreen[hidden] is not None else None
        banks, o, ro, p, rp, m, to, tp = self.sides(mem, R, ret, (sp + 2) & 0xFFFF)
        self.common('plot', pc, o, ro, p, rp, m)
        self.pace('plot', to, tp)
        cells = box_cells(start, rows, width)
        s0, s1 = banks[hidden], o.bank(hidden)
        n1 = st.data[V_NSPR + s]
        if before_p is None:
            before_p = s0[:SCREEN_LEN]
        after_p = bytes(st.pscreen[hidden])
        if st.data[V_ULA]:
            # this update's figures are on the ULA: the patched screen is the game's, pixel for pixel
            c['plots left on the ULA'] += 1
            if after_p[:hwaddr.SCREEN_SIZE] != s1[:hwaddr.SCREEN_SIZE]:
                self.fail('plot: a ULA plot leaves another screen!', (pc, start, rows))
            return
        c['plots as sprites'] += 1
        c['sprites'] += n1 - n0
        if n1 == n0 and any(s0[off] != s1[off] for off, _, _ in cells):
            self.fail('plot: a figure with no sprite!', (pc, start, rows))
        if after_p != before_p:
            self.fail('plot: the screen changed!', (pc, start, rows))
        px = sprite_pixels(st, set_list(st, s)[n0:n1])
        inside = set()
        for off, x, y in cells:
            for k in range(8):
                inside.add((x + k, y))
                v = px.get((x + k, y))
                want = s1[off] >> (7 - k) & 1
                got = v if v is not None else s0[off] >> (7 - k) & 1
                c['sprite pixels compared'] += 1
                if want != got:
                    self.fail('plot: the sprite is not the figure!', (pc, start, rows, x + k, y, want, v))
                    return
        if any(q not in inside for q in px):
            self.fail('plot: sprite pixels outside the box!', (pc, start, rows))

    def flip(self, pc, mem, R):
        c, st = self.c, self.st
        sp = R[SP_]
        banks, o, ro, p, rp, m, to, tp = self.sides(mem, R, pc + 3, sp)
        self.common('flip', pc, o, ro, p, rp, m)
        self.pace('flip', to, tp)
        vis = 7 if mem[PAGING] & 8 else 5
        c['flips'] += 1
        shown = [a for a in st.attrs if a[3] & 0x80]
        px = sprite_pixels(st, shown)
        orig, mine = banks[vis], st.pscreen[vis]
        x0, x1, y0, y1 = WINDOW
        for y in range(y0, y1 + 1):
            for x in range(x0 * 8, x1 * 8 + 8):
                v = px.get((x, y))
                got = v if v is not None else bit(mine, x, y)
                if got != bit(orig, x, y):
                    self.fail('flip: the picture differs!', (pc, c['flips'], x, y, bit(orig, x, y), v, len(shown)))
                    break
            else:
                continue
            break
        c['window pixels compared'] += (y1 - y0 + 1) * (x1 - x0 + 1) * 8
        if any(not (x0 * 8 <= x < x1 * 8 + 8 and y0 <= y <= y1) for x, y in px):
            self.fail('flip: a sprite shows outside the window!', (pc, c['flips']))
        c['sprites on show (sum)'] += len(shown)
        c['most sprites on show'] = max(c['most sprites on show'], len(shown))

    def burn(self, pc, mem, R):
        c, st = self.c, self.st
        sp = R[SP_]
        if BURNS[pc] == 'call':
            banks, o, ro, p, rp, m, to, tp = self.sides(mem, R, pc + 3, sp)
        else:                                           # a JP to a routine: both sides meet at its return
            banks, o, ro, p, rp, m, to, tp = self.sides(mem, R, mem[sp] | mem[(sp + 1) & 0xFFFF] << 8, (sp + 2) & 0xFFFF)
        self.common('burn', pc, o, ro, p, rp, m)
        self.pace('burn', to, tp)
        hidden = 5 if mem[PAGING] & 8 else 7
        c['burns'] += 1
        if bytes(st.pscreen[hidden][:hwaddr.SCREEN_SIZE]) != banks[hidden][:hwaddr.SCREEN_SIZE]:
            self.fail('burn: the screen is not the game\'s!', (pc, c['burns']))

    def event(self, pc, mem, R):
        if pc in PLOTS:
            self.plot(pc, mem, R)
        elif pc == FLIP:
            self.flip(pc, mem, R)
        else:
            self.burn(pc, mem, R)

    def mirror(self, addr, value, mem):
        """The game's own screen writes outside the hooked plots reach the patched screens too."""
        st = self.st
        if hwaddr.BANK_SIZE * 3 <= addr < hwaddr.BANK_SIZE * 3 + SCREEN_LEN:
            b = mem.o7ffd & 7
            if b in (5, 7) and st.pscreen[b] is not None:
                st.pscreen[b][addr - hwaddr.BANK_SIZE * 3] = value
        elif hwaddr.SCREEN <= addr < hwaddr.SCREEN + SCREEN_LEN and st.pscreen[5] is not None:
            st.pscreen[5][addr - hwaddr.SCREEN] = value

    def finish(self):
        c = self.c
        for kind, d in sorted(self.times.items()):
            d = sorted(d)
            c['pace %s: median T later than the original' % kind] = int(d[len(d) // 2])
        c['pace drift: lowest T'], c['pace drift: highest T'], c['pace drift: at the end T'] = (
            int(self.drift['lo']), int(self.drift['hi']), int(self.drift['now']))
        return c, self.ex


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The differential test (class Checker) at every hooked site the recording reaches. -> (Counter, examples), and
    with collect=N also [(kind, pc, Frozen)]: N machine states of each site kind, each with the hook state then."""
    import copy
    ck = Checker(patch)
    span, sim_ref, states, kept = {'on': None}, [], [], collections.Counter()

    class H:
        def on_sim(self, sim):
            sim_ref[:] = [sim]

        def on_frame(self, n):
            if progress and n % 500 == 0:
                progress(n, ck.c)

        def before(self, pc):
            sim = sim_ref[0]
            R, mem = sim.registers, sim.memory
            if span['on'] is not None:
                if pc == span['on'][0] and R[SP_] == span['on'][1]:
                    span['on'] = None
                return
            kind = 'plot' if pc in PLOTS else 'flip' if pc == FLIP else 'burn' if pc in BURNS else None
            if kind is None:
                return
            if kind == 'plot':
                sp = R[SP_]
                span['on'] = (mem[sp] | mem[(sp + 1) & 0xFFFF] << 8, (sp + 2) & 0xFFFF)
            key = (kind, pc, bool(ck.st.data[V_ULA]), min(ck.st.data[V_NFIG], 1))
            if collect and kept[key] < collect and ck.st.pscreen[5] is not None:
                kept[key] += 1
                states.append((kind, pc, Frozen(mem.banks, mem.o7ffd, R, copy.deepcopy(ck.st))))
            ck.event(pc, mem, R)

        def on_write(self, addr, value, pc, mem):
            if span['on'] is None:
                ck.mirror(addr, value, mem)

        def on_desync(self, f, message):
            ck.fail('replay lost sync!', (f, message))

    ck.c['frames'] = simrun.play_rzx(rzx_path, H(), stop=stop)
    c, ex = ck.finish()
    return (c, ex, states) if collect else (c, ex)


# ---- cases the recording does not reach, and the broken builds ---------------------------------------------------------

def _case(patch, state, speed=0, change=None, fresh=False, floor=None):
    """One kept state through the checker, on a copy of its hook state (fresh: a new one, as the build with the
    original graphics has no sprites). change(frozen, st): alter it first. floor: the interrupt check's stack floor."""
    import copy
    kind, pc, fz = state
    fz = Frozen(fz.banks, fz.o7ffd, fz.regs, State() if fresh else copy.deepcopy(fz.st))
    if change:
        change(fz, fz.st)
    ck = Checker(patch, fz.st, floor)
    ck.speed = speed
    ck.event(pc, fz, fz.regs)
    return ck


def unit_tests(patch, states, neg=True):
    """Every kept state at the four CPU speeds; a plot with no room left in the sprite set and one too tall (the
    game's own plot instead, the figures kept so far put back first); the interrupt check's own two controls (neg).
    -> Counter, failures end in '!'."""
    c = collections.Counter()

    def take(ck, name):
        for k, v in ck.c.items():
            if k.endswith('!'):
                c['%s: %s' % (name, k)] += v
        return ck

    for state in states:
        for speed in hooklib.CLOCKS:
            take(_case(patch, state, speed), 'speed %d' % speed)
            c['speed cases'] += 1
    plots = [s for s in states if s[0] == 'plot' and not s[2].st.data[V_ULA]]
    for state in plots:
        def full(fz, st):
            hidden = 5 if fz[PAGING] & 8 else 7
            st.data[V_NSPR + (0 if hidden == 5 else 1)] = SETMAX - 5        # asm: SETMAX - FIGMAX + 1 leaves no room
        ck = take(_case(patch, state, 0, full), 'set full')
        c['set-full cases'] += 1
        if not ck.c['plots left on the ULA']:
            c['set full: the figure still became a sprite!'] += 1

        def tall(fz, st):
            oper = PLOTS[state[1]][2]
            b = bytearray(fz.banks[2])
            b[oper - 2 * hwaddr.BANK_SIZE] = 49                             # asm: ROWMAX + 1
            fz.banks[2] = bytes(b)
        ck = take(_case(patch, state, 0, tall), 'too tall')
        c['too-tall cases'] += 1
        if not ck.c['plots left on the ULA']:
            c['too tall: the figure still became a sprite!'] += 1
    # the interrupt-safety check itself: a flip hook that writes IX (LD IX,0 at its last NEXTREG) and a stack floor
    # above the hook stack must both be caught
    flips = [s for s in states if s[0] == 'flip']
    if neg and flips:
        import copy
        broken = copy.copy(patch)
        code = bytearray(patch.code)
        at = patch.syms['neg_ix'] - patch.syms['rom_start']
        code[at:at + 4] = b'\xdd\x21\x00\x00'
        broken.code = bytes(code)
        if any('interrupt safety' in k for k in _case(broken, flips[0]).c):
            c['interrupt check catches an IX write'] += 1
        else:
            c['interrupt check: an IX write not caught!'] += 1
        if any('interrupt safety' in k for k in _case(patch, flips[0], floor=patch.syms['stack_top']).c):
            c['interrupt check catches a low stack'] += 1
        else:
            c['interrupt check: a low stack not caught!'] += 1
    elif neg:
        c['no kept flip state: the interrupt check\'s controls did not run!'] += 1
    return c


def negative_patches(patch):
    """Broken builds, each a named one-byte (or one-instruction) fault in the hook code. -> {name: Patch}"""
    import copy
    out = {}

    def mutate(name, sym, off, new):
        b = copy.copy(patch)
        code = bytearray(patch.code)
        at = patch.syms[sym] - patch.syms['rom_start'] + off
        code[at:at + len(new)] = new
        b.code = bytes(code)
        out[name] = b

    s = patch.syms
    code = patch.code
    at = lambda sym, off: code[s[sym] - s['rom_start'] + off]
    mutate('R one too many at a plot\'s return', 'neg_rx', 5, bytes([(at('neg_rx', 5) + 1) & 255]))
    mutate('R one too many at the flip', 'neg_rf', 5, bytes([(at('neg_rf', 5) + 1) & 255]))
    mutate('the flip never writes the sprites\' attributes', 'neg_show', 0, b'\0\0')
    mutate('ink added instead of taken off in the pattern', 'neg_ink', 1, b'\x86')
    mutate('nothing put back before a panel is drawn', 'neg_burn', 0, b'\0\0\0')
    return out


# ---- the in-game menu's cases and the build with the original graphics ----------------------------------------------

KEYS = {'g': (0xFD, 4), 'h': (0xBF, 4), 'enter': (0xBF, 0), '1': (0xF7, 0), '2': (0xF7, 1), '3': (0xF7, 2), '4': (0xF7, 3),
        '5': (0xF7, 4)}
# G + H, Options, the three trainers on, resume: each entry lasts 64 reads of a half-row (the runtime's loops read on)
MENU_SCRIPT = (('g', 'h'), (), ('2',), (), ('3',), (), ('4',), (), ('5',), (), ('enter',))
NR_BEFORE = {0x15: 0x01, 0x43: 0x20, 0x40: 0x00, 0x68: 0x00, 0x6B: 0x00}    # as the build's setup leaves them (0x1C is a command)
AY_BEFORE = {8: 0x0F, 9: 0x10, 10: 0x0B}                                              # volumes playing (10 on the envelope)


def keys(script, hold=64):
    """A keyboard for Model: each entry of script (the keys held) lasts `hold` reads of a half-row; then none."""
    n = [0]

    def read(high):
        k = n[0] // hold
        n[0] += 1
        v = 0xFF
        for key in (script[k] if k < len(script) else ()):
            row, b = KEYS[key]
            if high == row:
                v &= ~(1 << b) & 0xFF
        return v
    return read


def trainer_bytes(view):
    """{(bank, address): byte} of the three trainers in a View."""
    return {(b, a): view.pages[2 * b + (a >> 13 & 1)][a & 0x1FFF] for t in TRAINERS.values() for b, a in t}


def flip_with_keys(patch, fz, keyboard=None, on=None):
    """The flip's hook of patch from a kept flip state, keys pressed as keyboard gives them, NextRegs and the AY as the
    running game has them. -> (registers, View, Model, State)."""
    import copy
    st = State() if patch.stock else copy.deepcopy(fz.st)
    st.ay = dict(AY_BEFORE)
    pb = [bytes(b) for b in fz.banks]
    if not patch.stock:
        for b in (5, 7):
            if st.pscreen[b] is not None:
                pb[b] = bytes(st.pscreen[b]) + pb[b][SCREEN_LEN:]
    v = View(pb, fz.o7ffd, patch, st.data, st.pages(patch))
    nr = dict(NR_BEFORE)
    nr[0x69] = 0x40 if fz[PAGING] & 8 else 0
    got, m, _t = run(v, fz.regs, FLIP + 3, fz.regs[SP_], st, 0, 8000000, keyboard, nr, True, on,
                     patch.syms['v_pace'] + 26)
    return got, v, m, st


def menu_tests(z80, states):
    """The in-game menu and the build with the original graphics, from the kept flip states:
       1. original graphics, no key: the checker's flip case (registers with R, 7FFD, the MMU, all RAM but the dead
          stack, the picture) at five R phases and four CPU speeds; the control: the hook's R constant off by one.
       2. G alone, H alone (both builds): the hook ends as with no key.
       3. G + H, then 2, 3, 4, 5, ENTER (both builds): Home and Options are the engine's two pictures, the AY is quiet
          while the menu is up, the three trainers' bytes become the POKEs', and the hook ends as it does with no key:
          registers with R and IFF, all game RAM but the trainers' bytes and the dead stack (the screen and the byte the
          runtime borrows included), the sprites, the MMU, the NextReg selection, every NextReg the runtime touches, the AY.
       4. controls: a flip hook and an original-graphics hook that never call the menu.
       5. each picture unpacks to its 6,912 bytes. -> Counter, failures end in '!'."""
    import copy
    c = collections.Counter()

    def bad(key, detail=None):
        c[key + '!'] += 1
        if detail is not None and c['  example'] < 6:
            c['  example'] += 1
            c['  %s: %s' % (key, str(detail)[:160])] += 1
    flips = [x for x in states if x[0] == 'flip']
    if not flips:
        c['no kept flip state: the in-game menu\'s cases did not run!'] += 1
        return c
    sprites, stock = Patch(z80), Patch(z80, stock=True)
    # 1
    for state in flips:
        for phase in (0, 1, 127, 128, 255):
            def at(fz, st, phase=phase):
                fz.regs[R_] = phase
            ck = _case(stock, state, 0, at, fresh=True)
            for k, v in ck.c.items():
                if k.endswith('!'):
                    bad('original graphics: %s' % k[:-1], (phase, ck.ex.get(k)))
            c['original graphics: flip cases, no key'] += 1
        for speed in hooklib.CLOCKS[1:]:
            ck = _case(stock, state, speed, fresh=True)
            if any(k.endswith('!') for k in ck.c):
                bad('original graphics: a speed case fails', (speed, [k for k in ck.c if k.endswith('!')]))
            c['original graphics: flip cases, no key'] += 1
    broken = copy.copy(stock)
    code = bytearray(stock.code)
    at_ = stock.syms['neg_rs'] - stock.syms['rom_start'] + 2
    code[at_] = (code[at_] + 1) & 255
    broken.code = bytes(code)
    if any(k.endswith('!') for k in _case(broken, flips[0], 0, fresh=True).c):
        c['original graphics: an R off by one caught'] += 1
    else:
        bad('original graphics: an R off by one is not caught')
    # 2, 3
    pokes = {k: new for t in TRAINERS.values() for k, (_old, new) in t.items()}
    (_hp, home), (_op, options) = menu_pictures()
    cells = [PIX + r * 32 + 25 + i for r in MENU_ROWS for i in range(4)]
    cells += [(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | (25 + i) for r in MENU_ROWS for i in range(4)
              for y in range(r * 8, r * 8 + 8)]
    masked = bytearray(options)
    for i in cells:
        masked[i] = 0
    game_pages = range(16)
    for patch in (sprites, stock):
        what = 'original graphics' if patch.stock else 'sprites'
        for state in flips[:2]:
            fz = state[2]
            got0, v0, m0, st0 = flip_with_keys(patch, fz)
            for held in ('g', 'h'):
                got, v, m, st = flip_with_keys(patch, fz, keys([(held,)] * 8))
                if ([got[i] for i in CMP] != [got0[i] for i in CMP] or any(v.pages[p] != v0.pages[p] for p in game_pages)
                        or st.attrs != st0.attrs):
                    bad('in-game menu: one key alone changes the hook', (what, held))
                c['in-game menu: one key alone, cases'] += 1
            seen = {}

            def at_home(_r, view, model):
                if 'home' not in seen:
                    seen['home'] = bytes(view.pages[10][:6912])
                    seen['ay'] = {k: model.ay.get(k) for k in AY_BEFORE}

            def at_options(_r, view, _m):
                seen.setdefault('options', bytes(view.pages[10][:6912]))
            got, v, m, st = flip_with_keys(patch, fz, keys(MENU_SCRIPT), {patch.syms['home']: at_home,
                                                                        patch.syms['pz_keys']: at_options})
            if seen.get('home') != home:
                bad('in-game menu: Home is not its picture', what)
            shown = bytearray(seen.get('options') or bytes(6912))
            for i in cells:
                shown[i] = 0
            if bytes(shown) != bytes(masked):
                bad('in-game menu: Options is not its picture', what)
            if any(x for x in (seen.get('ay') or {0: 1}).values()):
                bad('in-game menu: the AY is not quiet while it is up', (what, seen.get('ay')))
            if trainer_bytes(v) != pokes:
                bad('in-game menu: the trainers\' bytes are not the POKEs\'', (what, trainer_bytes(v)))
            if [got[i] for i in CMP] != [got0[i] for i in CMP]:
                bad('in-game menu: registers differ after it', (what, [i for i in CMP if got[i] != got0[i]]))
            skip = {(2 * b + (a >> 13 & 1), a & 0x1FFF) for b, a in pokes}
            sp = got[SP_]                           # the stack under the return: dead (the original-graphics hook's pushes)
            skip |= {(2 * (5, 2, 2)[(a >> 14) - 1] + (a >> 13 & 1), a & 0x1FFF) for a in range(sp - DEAD_STACK, sp)
                     if hwaddr.SCREEN <= a < C000}
            diff = [(p, i) for p in game_pages for i in range(8192) if v.pages[p][i] != v0.pages[p][i] and (p, i) not in skip]
            if diff:
                bad('in-game menu: game RAM differs after it', (what, len(diff), diff[:4]))
            if st.attrs != st0.attrs or st.pattern != st0.pattern:
                bad('in-game menu: the sprites differ after it', what)
            if v.mmu != v0.mmu or v.o7ffd != v0.o7ffd or m.sel != m0.sel:
                bad('in-game menu: the MMU, 7FFD or the NextReg selection is not put back', (what, v.mmu, v0.mmu, m.sel, m0.sel))
            regs_back = [k for k in list(NR_BEFORE) + [0x69] if m.nr.get(k) != m0.nr.get(k)]
            if regs_back:
                bad('in-game menu: a NextReg is not put back', (what, [hex(k) for k in regs_back]))
            if m.ay != m0.ay:
                bad('in-game menu: the AY is not put back', (what, m.ay, m0.ay))
            if m.irq or m0.irq:
                bad('in-game menu: interrupt safety', (what, m.irq or m0.irq))
            c['in-game menu: opened, three trainers switched on, resumed: cases'] += 1
    # 4
    for patch, sym, name in ((sprites, 'neg_pz', 'a flip hook'), (stock, 'neg_stock', 'an original-graphics hook')):
        broken = copy.copy(patch)
        code = bytearray(patch.code)
        at_ = patch.syms[sym] - patch.syms['rom_start']
        code[at_:at_ + 3] = bytes(3)
        broken.code = bytes(code)
        seen = {}
        flip_with_keys(broken, flips[0][2], keys(MENU_SCRIPT), {broken.syms['home']: lambda _r, _v, _m: seen.setdefault('home', 1)})
        if seen:
            bad('in-game menu: %s that never calls it is not noticed' % name)
        else:
            c['in-game menu: %s that never calls it caught' % name] += 1
    # 5
    for packed, scr in menu_pictures():
        if unpack(packed) != scr or len(scr) != 6912:
            bad('in-game menu: a picture does not unpack to its 6,912 bytes')
        c['in-game menu: pictures unpacked'] += 1
    return c


def run_negative(broken, rzx, stop, states=()):
    """The replay with a broken build, then its kept states' cases. -> the failure keys (empty: not caught)."""
    c, ex = verify(broken, rzx, stop=stop)
    keys = sorted(k for k in c if k.endswith('!'))
    if not keys and states:
        keys = sorted(k for k in unit_tests(broken, states) if k.endswith('!'))
    return keys


NEG_STOP = 900          # frames a broken build is replayed: past the first panel (706), so the burn is reached


def _replay(z80, rzx, stop, collect):
    got = verify(Patch(z80), rzx, stop=stop, collect=collect)
    return got if collect else (got[0], got[1], [])


def _negative(z80, name, rzx, stop, states=()):
    return name, run_negative(negative_patches(Patch(z80))[name], rzx, stop, states)


# ---- the recipe (.nxcr): where the game's graphics, maps, text and sound are --------------------------------------------

def _word(data, o):
    return data[o] | data[o + 1] << 8


def _block_tiles(b0, n):
    """Scenery block n (0-511): the bank 4 offsets of its 16 tiles, row by row, from bank 0's tables (the sites
    local.blocks.table and local.blocks.base_low / base_high; the tiles at local.tiles)."""
    high, k = divmod(n, 256)
    off = (BASE_HIGH if high else BASE_LOW) & 0x3FFF
    while min(k, 254) >= b0[off]:
        off += 3
    base = _word(b0, off + 1)
    start = (BLOCKS & 0x3FFF) + (high * 256 + k) * 16
    return [(TILES & 0x3FFF) + (base + v) * 8 for v in b0[start:start + 16]]


def recipe_assets(banks, recipe):
    """The profile's recipe section expanded for these banks: {id: NXCR asset} (access preview, spans as dicts).
    Scenery sheets: blocks lo..hi, four blocks across, each 4 x 4 tiles of 8 bytes in bank 4; the stamp layout: each
    of bank 6's 128 placement stamps (pointer table: local.stamps.pointers), a span per row; a playfield: no spans of its own, it
    depends on its region's map, the stamps and every sheet."""
    out = {}
    sheets = [k for k, e in recipe['assets'].items() if e.get('derived', '').startswith('blocks')]
    for key, e in recipe['assets'].items():
        a = {k: v for k, v in e.items() if k not in ('derived', 'spans')}
        a['access'] = 'preview'
        rule = e.get('derived', '')
        if rule == 'field':                         # a whole region: its map, the stamps and every scenery sheet
            a['depends_on'] = [e['params']['map'], 'scenery-layouts'] + sheets
            spans = []
        elif rule.startswith('blocks'):
            lo, hi = (int(x) for x in rule.split()[1:])
            blocks, across = list(range(lo, hi + 1)), e['params']['columns'] // 4
            spans = []
            for r in range(0, len(blocks), across):
                for ty in range(4):
                    for n in blocks[r:r + across]:
                        spans += [(4, o, 8) for o in _block_tiles(banks[0], n)[ty * 4:ty * 4 + 4]]
        elif rule == 'stamps':
            b6, spans, rows = banks[6], [], []
            for k in range(128):
                at = _word(b6, (STAMPS & 0x3FFF) + 2 * k) - C000
                at += 1 + b6[at]
                at += 1 + b6[at]
                _src, w, h = b6[at:at + 3]
                for r in range(h):
                    spans.append((6, at + 3 + r * w, w))
                    rows.append('stamp-%03d.%02d' % (k, r))
            a['params'] = dict(e['params'], rows=rows)
        else:                                       # "bank:offset:length" or "bank:offset:length:count:step" each
            spans = []
            for tok in e['spans'].split():
                b, o, n, count, step = (tuple(int(x) for x in tok.split(':')) + (1, 0))[:5]
                spans += [(b, o + i * step, n) for i in range(count)]
        a['params'] = _params(a['params'])
        a['spans'] = [dict(bank=b, offset=o, length=n) for b, o, n in spans]
        out[key] = a
    return out


def _params(p):
    """The profile's short forms back to the codec's parameters: sizes "WxH ...", rows "label ...", messages
    {id: "part part ..."} (a number is a fragment's length, anything else a control marker)."""
    p = dict(p)
    if isinstance(p.get('sizes'), str):
        p['sizes'] = [[int(x) for x in t.split('x')] for t in p['sizes'].split()]
    if isinstance(p.get('rows'), str):
        p['rows'] = p['rows'].split()
    if isinstance(p.get('messages'), dict):
        p['messages'] = [dict(id=k, parts=[int(t) if t.isdigit() else t for t in v.split()]) for k, v in p['messages'].items()]
    return p


def recipe_digest(banks, assets):
    """SHA-256 of every asset's span bytes, assets by id: what the profile's bytes_sha256 holds for the mapped release."""
    import hashlib
    h = hashlib.sha256()
    for key in sorted(assets):
        for s in assets[key]['spans']:
            h.update(bytes(banks[s['bank']][s['offset']:s['offset'] + s['length']]))
    return h.hexdigest()


def features(banks, patch=None):
    """a.nxcr_features: the NXC project's mapping of this release (the profile's recipe section), checked against these
    banks (their span bytes' SHA-256) and against the build's sites (no span holds a patched byte)."""
    recipe = load_profile()['recipe']
    assets = recipe_assets(banks, recipe)
    if recipe_digest(banks, assets) != recipe['bytes_sha256']:
        raise ValueError('Where Time Stood Still: this snapshot\'s graphics, text or maps are not the mapped release\'s')
    if patch is not None:
        patched = {(2, a - 2 * hwaddr.BANK_SIZE + i) for a, _old, new in patch.sites for i in range(len(new))}
        for key, x in assets.items():
            if any((s['bank'], s['offset'] + i) in patched for s in x['spans'] for i in range(s['length'])):
                raise ValueError('the recipe\'s %s holds a byte the build patches' % key)
    src = '%s; locations expanded and checked in nexclash/where_time_stood_still.py (recipe_assets)' % recipe['source']
    pick = lambda f: {k: a for k, a in assets.items() if f(a)}
    preview = ' Preview only: the edits were proven in the NXC project\'s own editor on its base build, not on this one.'
    groups = (
        ('figures', 'Figures', 'display', ['sprites', 'masks', 'animations'],
         lambda a: a['kind'] in ('sprites', 'masks'),
         'The party (four animation banks), the flying and armoured reptiles, the tyrannosaur, the quadruped, the '
         'tribesmen and the items, with their masks, in frame-table order. The sprite build shows every one of them as '
         'hardware sprites made from the game\'s own plot of these graphics; the original graphics build draws them as '
         'released.'),
        ('scenery', 'Scenery blocks', 'display', ['tiles'], lambda a: a['kind'] == 'tiles',
         'The 501 blocks of 32 x 32 pixels the scenery is built from, each 4 x 4 tiles of 8 x 8 in bank 4. A tile shared '
         'by several blocks changes in all of them. On the ULA in every build.'),
        ('regions', 'Region maps and placement stamps', 'display', ['maps'], lambda a: a['kind'] == 'maps',
         'Twelve packed region maps (64 x 32 blocks) and the 128 placement stamps (mountains, trees, the wreck). Regions '
         '12 and 14 are not mapped (their streams lie outside RAM or past their bank).'),
        ('playfields', 'Playfields', 'display', ['playfields'], lambda a: a['kind'] == 'playfields',
         'Twelve whole regions as 2048 x 1024 pictures, composed from the region maps, the stamps and the blocks; '
         'painting one changes the shared tiles.'),
        ('hud', 'Panel (HUD)', 'display', ['hud'], lambda a: a['kind'] == 'hud',
         'The panel below the play window: the four portraits it keeps, its frame, indicators, calendar and digits. On the '
         'ULA in every build.'),
        ('inventory', 'Inventory portraits', 'display', ['inventory'], lambda a: a['kind'] == 'inventory',
         'The four portraits the inventory panel draws. On the ULA in every build (a panel covers the figures, as '
         'released).'),
        ('font', 'Font', 'display', ['fonts'], lambda a: a['kind'] == 'fonts',
         'The game\'s 38 glyphs (O and zero share one).'),
        ('menu-text', 'Control menu text', 'display', ['menus', 'text'],
         lambda a: a['kind'] == 'text' and a['codec'] != 'nxc.wtss.dialogue@1',
         'The control selection and define-keys strings; the start state also holds them drawn on its screen.'),
        ('dialogue', 'Dialogue', 'display', ['text'], lambda a: a['codec'] == 'nxc.wtss.dialogue@1',
         '36 message bodies and nine names or phrases, as fixed-length fragments between the game\'s control codes.'),
        ('music', 'Music', 'audio', ['music'], lambda a: a['kind'] == 'music',
         'The title and in-game phrases and the completion cue, as the driver\'s steps.'),
        ('sfx', 'Sound effects', 'audio', ['sfx'], lambda a: a['kind'] == 'sfx',
         '23 effect records of 16 parameter bytes.'),
    )
    out = {}
    for fid, label, effect, cats, f, text in groups:
        mapped = pick(f)
        if fid == 'menu-text':                      # the menus' own kind, as the owner's priority list has them (Light Force)
            mapped = {k: dict(a, kind='menus') for k, a in mapped.items()}
        if mapped:
            out[fid] = dict(label=label, binding='base', effect=effect, categories=cats, description=text + preview,
                            source=src, verification='Export each asset from the player\'s file and compare it with the '
                            'game in play.', mapped=mapped)
    out['pause-menu'] = dict(label='In-game menu', binding='base', effect='input',
                             description='G and H together in play: the shared NexClash menu. ENTER resumes; Options (2) '
                                         'switches Infinite strength (3), Infinite food (4) and Infinite ammo (5) on and '
                                         'off in the running game. In both builds, sprites and original graphics.',
                             source='asm/pause; asm/where_time_stood_still_hooks.asm',
                             verification='Open it in play, switch each trainer on and off, resume.')
    return out


# ---- the .nxc: the original graphics, the trainers, and the release tapes it accepts -------------------------------------

# The archive POKEs (the Super Collection's .pok), each byte as {(bank, address): (the game's, the trainer's)}; the .pok
# names food and ammo in "bank 8", the bank paged at 0xC000 when it was made: their code is in bank 3 (0x00 in bank 0).
# Each member has 8 bytes at D5C3 + 8 x member (bank 3). Infinite strength: D6A1 DEC (HL) in the routine D69A, which
# lowers bytes 1, 2, 3 and 6 of a member's record when not 0 (the three panel bars among them) -> NOP. Infinite food:
# C7DE SUB 12 of byte 0 -> SUB 0. Infinite ammo: C76C SUB 2 of byte 4 -> SUB 0. No patch site covers one.
TRAINERS = {name: {(T.bank(site), T.site(site)): (T.expected(site)[0], 0x00)}
            for name, site in (('Infinite strength', 'local.trainer.strength'), ('Infinite food', 'local.trainer.food'),
                               ('Infinite ammo', 'local.trainer.ammo'))}
TRAINERS_TRIED = ('Each read in the game\'s code. In the recording\'s replay (probes in the work folder) the strength '
                  'instruction runs 4,500 times on bytes 1-3 and 6 of the members\' records and the ammo instruction 5 '
                  'times on byte 4; the food instruction is never reached (no meal in the recording). The strength POKE '
                  'replayed: the members\' bytes stay 255 where the original\'s fall. Chosen on the patch menu: the '
                  'POKE\'s byte in bank 3, checked in both builds with every accepted file. Switched in the in-game menu '
                  '(G and H, Options): the same bytes, put back when switched off. All start off.')
TESTED = ('Verified against its recording (the whole replay identical, NextZXOS ROM modelled); played headless in '
          'OverSpec through the NXC menu (G+H menu, trainers), 2026-12-08; not yet played on a ZX Spectrum Next.')
NOTES = ('In play G and H together open the in-game menu: ENTER resumes, 2 Options (the three trainers, live). The '
         'figures are hardware sprites.')
# Release tapes (the name TOSEC gives each, SHA-256), the recipe's first: the only one with a loading picture. A tape gives
# the patch its key and most of the start state; what the game made after loading (the start is the recording's own, at
# the title) is carried in that tape's own table: 2,037 bytes for the Ocean tapes, 3,240 for the Erbe re-release.
TAPES = (('Where Time Stood Still (1988)(Erbe)(128K)(ES)(en)[re-release].tap', 'e95f0a2666916ef78d123fc24461bda310a10b0f5ac537722c5ee80cd2e79e6c'),
         ('Where Time Stood Still (1988)(Erbe)(128K)(ES)(en)[re-release].tzx', 'c367773089b4e5e398588bcca5108dd6ad3081cb69522284aea35b81d4c13ed0'),
         ('Where Time Stood Still (1988)(Ocean)(128K)[aka Land That Time Forgot, The][aka Tibet].tap',
          '662ae13181cdc4b382bc2385c84d69862bbee9ca2ee96ab3590d13e13476055d'),
         ('Where Time Stood Still (1988)(Ocean)(128K)[a][aka Land That Time Forgot, The][aka Tibet].tzx',
          '74610354b2a5bd148f549787721dcf0d0ea34a481784f9be0388aed77a75fd59'))
TAPE_RESIDUAL = 4096
LOADING = '869b61a391d6e55decd2a5c956abfdefafa271864caa71304ef9e51ac4b9f901'   # the Erbe tape's picture, 6,912 bytes
TITLE = 'Where Time Stood Still'


def _pok():
    """TRAINERS as a .pok (the bank named; the game's own byte last)."""
    out = []
    for name, pokes in TRAINERS.items():
        out.append('N' + name)
        ads = sorted(pokes)
        out += ['%s %d %d %d %d' % ('Z' if k == ads[-1] else 'M', k[0], k[1], pokes[k][1], pokes[k][0]) for k in ads]
    return '\n'.join(out + ['Y', ''])


def _with_trainers(nex, names):
    """The banks of a .nex with the named trainers' bytes put in. -> {bank: bytes}"""
    from . import nxc
    banks = {b: bytearray(v) for b, v in nxc.nex_banks(nex).items()}
    for n in names:
        for (b, a), (old, new) in TRAINERS[n].items():
            if banks[b][a & 0x3FFF] != old:
                raise ValueError('%s: the build\'s byte at bank %d %04X is not the game\'s' % (n, b, a))
            banks[b][a & 0x3FFF] = new
    return {b: bytes(v) for b, v in banks.items()}


def _loading(tape, nxc):
    """-> the offset in the tape file of its 6,912-byte loading picture, or None."""
    import hashlib
    try:
        blocks = nxc.tape_blocks(tape, nxc.kind_of_name('t.tzx' if tape[:7] == b'ZXTape!' else 't.tap'))
    except (nxc.Wrong, ValueError):
        return None
    for at, n in blocks:
        if n == 6914 and hashlib.sha256(tape[at + 1:at + 6913]).hexdigest() == LOADING:
            return at + 1
    return None


def tapes_beside(folder):
    """[(path, bytes, TOSEC name)] of the release tapes of TAPES in folder (each SHA-256 checked), in TAPES' order."""
    import hashlib
    from pathlib import Path
    out = []
    for tname, sha in TAPES:
        p = Path(folder) / tname
        if p.is_file():
            data = p.read_bytes()
            if hashlib.sha256(data).hexdigest() == sha:
                out.append((p, data, tname))
    return out


def package(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=()):
    """The .nxc: nxcout.make's for the start snapshot, the sprite build alone (no colour set: a monochrome game offers
    no original-graphics option, owner 2026-12-08); the three trainers (off unless chosen); "untested on a Next" in its
    proof; and every release tape of TAPES found beside --tape (or beside the snapshot) as one more file it accepts.
    Each is checked before it is kept: applied to the patch it gives the sprite build byte for byte, and with a trainer
    chosen the same build but for that trainer's bytes. With a tape the recipe names the
    tape, which is what a player has, and maps its loading picture where the tape holds one."""
    import hashlib
    from pathlib import Path
    from . import nxc, nxcout
    if colours or toggles:
        raise ValueError('Where Time Stood Still: the build declares no colour set and no toggle')
    dst = Path(nxcout.make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs))
    game, want = Path(z80).read_bytes(), Path(spr).read_bytes()
    snap = z80tonex.Z80Snapshot(str(z80))
    for tname, pokes in TRAINERS.items():
        bad = [k for k, (old, _new) in pokes.items() if snap.banks[k[0]][k[1] & 0x3FFF] != old]
        if bad:
            raise ValueError('%s: the game\'s byte at %s is not the one the trainer replaces' % (tname, bad))
    f = dst.read_bytes()
    if nxc.stock_graphics(f) or nxc.offered(f, nxc.KIND_COLOURS):
        raise ValueError('the .nxc offers a graphics choice; this monochrome game has none')
    if not nxc.trainers(f):                                 # a --pok or GAME.pok beside the snapshot has the say
        f = nxc.import_pok(f, game, _pok())
        f = nxc.set_field(f, game, 'cheats_source', 'the archive POKEs for the release, each checked against the game\'s code')
        f = nxc.set_field(f, game, 'trainers_played', TRAINERS_TRIED)
    f = nxc.set_field(f, game, 'hardware', 'Untested on a physical Next.')
    f = nxc.set_field(f, game, 'tested', TESTED)
    f = nxc.set_field(f, game, 'notes', NOTES)
    ours = [n for _flags, n, _p in nxc.trainers(f) if n in TRAINERS]

    def check(g, label):
        if nxc.apply(f, game=g) != want:
            raise ValueError('applied to %s the .nxc does not give the sprite build' % label)
        for t in ours:
            if nxc.nex_banks(nxc.apply(f, game=g, chosen=(t,))) != _with_trainers(want, [t]):
                raise ValueError('applied to %s the trainer %s changes more than its own bytes' % (label, t))
        if ours and nxc.nex_banks(nxc.apply(f, game=g, chosen=tuple(ours))) != _with_trainers(want, ours):
            raise ValueError('applied to %s the trainers together change more than their own bytes' % label)
    check(game, Path(z80).name)
    sha = lambda b: hashlib.sha256(b).hexdigest()
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    if len(given) > 1:
        raise ValueError('Where Time Stood Still: one --tape; the other releases are found beside it')
    folder = given[0].parent if given else Path(z80).parent
    found = tapes_beside(folder)
    if given and not any(p.resolve() == given[0].resolve() for p, _d, _n in found):
        raise ValueError('--tape %s is not a release this engine knows (TAPES in nexclash/where_time_stood_still.py)' % given[0].name)
    for _path, data, tname in found:
        f = nxc.add_target(f, game, data, nxc.kind_of_name(tname.lower()), dict(file=tname, title=TITLE), TAPE_RESIDUAL)
        check(data, tname)
    check(game, Path(z80).name)
    dst.write_bytes(f)
    say('            the sprite build alone: no graphics choice (a monochrome game)')
    say('            trainers: %s (off unless chosen; each changes only its own bytes)' % (', '.join(ours) or 'those of the .pok given'))
    if found:
        first = found[0][1]
        a.nxcr_media = [str(found[0][0])]                    # the recipe names what a player has: the tape
        at = _loading(first, nxc)
        if at is not None and isinstance(getattr(a, 'nxcr_features', None), dict):
            tid = 'target-%d' % nxc.check_key(f, first).target['index']
            a.nxcr_features['loading-screen'] = dict(
                label='Loading screen', binding='base', effect='display', categories=['title'],
                description='The Erbe re-release tape\'s loading picture, its "$" block (byte %d of %s). The build starts '
                            'at the title and does not show it. Mapped for export from the player\'s tape; preview only.'
                            % (at, found[0][2]), source='nexclash/where_time_stood_still.py: LOADING',
                verification='Load the tape and compare the picture.',
                mapped={'loading-screen': dict(label='Loading screen', kind='title', access='preview', file='loading-screen.png',
                                               codec='nxc.spectrum-loading-screen@1',
                                               params=dict(source='first-original', offset=at, sha256={tid: LOADING}), spans=[])})
        say('            also accepts %d tape(s): %s; each gives every build byte for byte (%d bytes in all)'
            % (len(found), ', '.join(n for _p, _d, n in found), len(f)))
    else:
        say('            accepts the start snapshot only: no release tape (TAPES) was given with --tape or found beside the snapshot')
    return str(dst)


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain build and the sprite build, each boot-checked; with --rzx the replay proof of each
    recording, the unit tests and the broken builds."""
    import concurrent.futures
    import hashlib
    import json
    import os
    from pathlib import Path
    from . import runchecks
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    if not getattr(a, 'title', None):
        a.title = TITLE
    md5 = lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
    say('Game      : Where Time Stood Still (Ocean, 1988, 128K)')
    say('Engine    : where_time_stood_still; every figure the two plotters draw as 4-bit hardware sprites built from the '
        'game\'s own plot; scenery, panels, HUD and text on the ULA; while a panel is on screen the figures are the '
        'game\'s own; original pace; G+H in play: the in-game menu (both builds)')
    a.nxcr_features = features(z80tonex.Z80Snapshot(str(z80)).banks, Patch(z80))
    a.tape_packager = package
    ok = True
    plain = out / (name + '.nex')
    conv = z80tonex.convert(str(z80), str(plain), T.site('start.tail'), True, quiet=True, keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s  (tail 0x%04X)' % (plain.name, md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
                                                        conv[1]))
    nex = out / (name + '_sprites.nex')
    patch, _ = build(z80, nex)
    bad = boot_check(nex, z80, patch)
    ok = ok and not bad
    say('Sprites   : %s  %s' % (nex.name, md5(nex)))
    say('Boot      : %s' % ('simulated, OK (registers with R, all RAM, both alt ROM images; converter loader and NEXLOAD)'
                            if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=nex.name, plain=plain.name, colours={}), indent=1))
    say('Recipe    : %d features, %d mapped assets (%s)' % (
        len(a.nxcr_features), sum(len(f.get('mapped', {})) for f in a.nxcr_features.values()),
        ', '.join(k for k, f in a.nxcr_features.items() if f.get('mapped'))))
    rzxs = list(getattr(a, 'rzx', None) or [])
    if rzxs:
        quick = getattr(a, 'quick', None)
        with concurrent.futures.ProcessPoolExecutor(min(len(rzxs), os.cpu_count() or 1)) as pool:
            done = list(pool.map(_replay, [z80] * len(rzxs), rzxs, [quick] * len(rzxs), [2 if i == 0 else 0 for i in range(len(rzxs))]))
        states = []
        for path, (c, ex, got) in zip(rzxs, done):
            states += got
            fail = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fail and bool(c['plots as sprites']) and bool(c['sprites on show (sum)']) and bool(
                c['instructions checked for interrupt safety'])
            say('Verify    : %s %d frames%s: %d hooks (%d plots as sprites, %d on the ULA, %d flips, %d panel or pixel-plot '
                'triggers), %d R comparisons, %d sprite pixels against the game\'s plot, %d window pixels at the flips: %s'
                % (Path(path).name, c['frames'], ' (stop %d)' % quick if quick else '', c['hooks'], c['plots as sprites'],
                   c['plots left on the ULA'], c['flips'], c['burns'], c['R comparisons'], c['sprite pixels compared'],
                   c['window pixels compared'], 'IDENTICAL' if not fail else 'FAILED %s' % fail))
            say('            most sprites on show %d; %d hook instructions checked for interrupt safety; D differs at %d returns '
                '(a dead screen byte); pace: a plot %+d T, a flip %+d T (medians), drift %+d T at the end (lowest %+d, highest %+d)'
                % (c['most sprites on show'], c['instructions checked for interrupt safety'],
                   c['plot: D differs (a screen byte, dead at the return)'],
                   c['pace plot: median T later than the original'], c['pace flip: median T later than the original'],
                   c['pace drift: at the end T'], c['pace drift: lowest T'], c['pace drift: highest T']))
            for k, v in ex.items():
                say('            %s: %s' % (k, str(v)[:400]))
        counts = unit_tests(patch, states)
        fail = {k: v for k, v in counts.items() if k.endswith('!')}
        ok = ok and not fail and bool(counts.get('speed cases')) and bool(counts.get('set-full cases')) and bool(
            counts.get('interrupt check catches an IX write')) and bool(counts.get('interrupt check catches a low stack'))
        say('Unit      : %s: %s' % ('PASSED' if not fail else 'FAILED', dict(counts)))
        mc = menu_tests(z80, states)
        fail = {k: v for k, v in mc.items() if k.endswith('!')}
        ok = ok and not fail and bool(mc.get('in-game menu: opened, three trainers switched on, resumed: cases')) and bool(
            mc.get('original graphics: flip cases, no key'))
        say('Menu      : %s: %s' % ('PASSED' if not fail else 'FAILED', dict(mc)))
        names = list(negative_patches(patch))
        stop = min(x for x in (quick, NEG_STOP) if x)
        with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
            neg = list(pool.map(_negative, [z80] * len(names), names, [rzxs[0]] * len(names), [stop] * len(names),
                                [states] * len(names)))
        missed = [n for n, keys in neg if not keys]
        ok = ok and not missed
        # counted (lesson negative-control-must-reach-path): every control runs the replay and then the unit cases, so
        # none can pass for want of data; the in-game menu's three controls are its own cases'
        outcomes = {n: bool(keys) for n, keys in neg}
        outcomes['the original-graphics hook\'s R off by one'] = bool(mc.get('original graphics: an R off by one caught'))
        outcomes['a flip hook that never calls the in-game menu'] = bool(mc.get('in-game menu: a flip hook that never calls it caught'))
        outcomes['an original-graphics hook that never calls the in-game menu'] = bool(
            mc.get('in-game menu: an original-graphics hook that never calls it caught'))
        outcomes['a flip hook that writes IX (the interrupt check)'] = bool(counts.get('interrupt check catches an IX write'))
        outcomes['a stack floor above the hook stack (the interrupt check)'] = bool(counts.get('interrupt check catches a low stack'))
        runchecks.negatives(runchecks.RUN, outcomes)
        extra = list(outcomes)[len(neg):]
        missed += [k for k in extra if not outcomes[k]]
        ok = ok and not missed
        say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases); the in-game menu\'s, the '
            'original graphics\' and the interrupt check\'s controls: %d of %d caught%s' % (
                len(neg) - len([n for n, keys in neg if not keys]), len(neg), Path(rzxs[0]).name, stop,
                sum(outcomes[k] for k in extra), len(extra), '; MISSED %s' % missed if missed else ''))
        for n, keys in neg:
            say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    else:
        # no line starting "Verify" here: nxcout.proof takes any such line as this run's replay, and a rebuild's .nxc
        # should carry the record's verified proof instead
        say('Replay    : none in this run (a rebuild: the record\'s verification is the proof); boot evidence only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


def main(argv):
    """python -m nexclash.where_time_stood_still RZX [STOP]: the differential test alone (development)."""
    c, ex = verify(Patch(), argv[1], stop=int(argv[2]) if len(argv) > 2 else None,
                   progress=lambda n, c: print('  frame', n, dict(c), flush=True) if n % 2000 == 0 else None)
    for k, v in sorted(c.items()):
        print('  %-44s %d' % (k, v))
    for k, v in ex.items():
        print('  %s: %s' % (k, v[:2]))
    return 1 if any(k.endswith('!') for k in c) else 0


if __name__ == '__main__':
    import sys
    raise SystemExit(main(sys.argv))
