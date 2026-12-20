"""Spellbound (Mastertronic, 1985, 48K) - engine 'spellbound_48k': Magic Knight as two hardware sprites over the
game's own XOR pixels (overlay, card patch.xor-overlay-keep-ula). Facts and decisions: games/spellbound_48k.md;
hooks: asm/spellbound_48k_hooks.asm; every game address: docs/sites/spellbound_48k.json.

The Knight plotter (plotter.entry) is called with A = 0 only. It reads record 0 of figure.table (x, y, frame shown,
frame wanted, dx, dy, colour, mask), calls the attribute painter (the colour clash) unless the mask is 0xFF, XORs the
old 16 x 32 image out and the new one in, and writes the new place and frame back. Every pixel write stays. The
painter runs as before, but its one store is NOPed, so the Knight's colour never reaches the colour cells; the hook at
the painter call shows the new frame as sprites 0 and 1 in the record's own ink. The other attribute readers of the
recording (a colour cycle, a FLASH set and a fill) only write attributes back, so no logic sees the change.
Writers that replace his pixels end the sprites until his next plot: the room builder's scenery routine, and a window's
frame and clear when the window box meets his cells. XOR / OR writers over him (objects, effects) leave them in front.
Objects, characters, scenery and text are left as the game draws them (games/spellbound_48k.md "Not covered").
Pattern cache (pace, 2026-12-20): the start-up uploads frames 1-32 once as pattern slots 1-32 (setup_state runs that
code); a plot selects slot f, a window cut-out goes into a spare slot (0 or SPARE) not on show. The verify compares the
slot with the game's graphics table at every plot (a stale or missing slot fails) and fails any upload into a slot a
shown sprite uses.
"""
import collections
import copy
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace, visiblecheck

ENGINE = 'spellbound_48k'
T = sitetable.load(ENGINE)
S = T.site
ROM_ORG = 0x3A01                # not-address: the alt ROM image's free span after the IM 2 vector bytes (0x39FF, 0x3A00)
ROM_END = 0x3D00                # not-address: end of the 48K ROM's 0xFF block
ALT_PAGE = 24
PLOT, PLOT_RET = S('plotter.entry'), S('plotter.exit') + 6
PAINTCALL = S('local.knight.paintcall') + 2             # the CALL NZ,painter
PAINTER, STORE = S('attr.writer'), S('local.painter.store')
PAINTER_END = STORE + 23        # not-address: the painter's RET follows its loop tail
REC, GFX = S('figure.table'), S('gfx.table')
NEWX, COLOUR = S('local.plot.scratch') + 0x23, S('local.plot.scratch') + 0x29     # not-address: offsets in the work area
NEWY, MASK, SHOWN, NFRAME = NEWX + 1, COLOUR + 1, REC + 2, REC + 3
ATTR0, ATTR_END, SCREEN0 = hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE, hwaddr.SCREEN
ROWS, NSPR = 32, 2              # not-address: pixel rows of a frame, sprites used
NFR, SPARE = 33, 33             # not-address: frames in the graphics table (slots 1-32 cached), the second spare slot
GFX_END = GFX + 2 * ROWS * NFR  # not-address: end of the cached graphics table
SETUP = 0xD000                  # not-address: the loader stub's setup origin
MMU3, GAME_MMU3 = 0x53, 11      # not-address: NextReg of MMU slot 3 and the stub's page there (the game's 0x6000-0x7FFF)
SCENERY, WFRAME, WCLEAR, WINBOX = S('local.room.reset'), S('local.window.frame'), S('local.window.clear'), S('local.window.box')
OBJ_STORE = S('local.object.entry') + 0x54      # not-address: offset of the object plotter's store; the opcode before it is set per entry
XOR_STORES = (S('local.effect.xor') + 9, S('local.effect.xor') + 14)    # not-address: offsets of the effect plotter's two stores
KEEPING = (0xAE, 0xB6)          # not-address: the opcodes XOR (HL) and OR (HL): a store through them keeps the Knight's pixels' place
SITES = {   # addr: (hook symbol or None = NOPs, opcode, length, resume, kind)
    PAINTCALL: ('e_pt', 0xCD, 3, PAINTCALL + 3, 'plot'),
    STORE: (None, 0x00, 3, STORE + 3, 'painter store'),
    SCENERY: ('e_rb', 0xC3, 3, SCENERY + 3, 'room build'),
    WFRAME: ('e_wf', 0xC3, 3, WFRAME + 3, 'window frame'),
}
CP_HL, CP_IX = b'\xBE', b'\xDD\xBE\x00'      # not-address: CP (HL) and CP (IX+0), the length and T of the stores they replace
PIXEL_STORES = tuple([S('local.plot.store.a') + k for k in (1, 5, 9)] + [S('local.plot.store.b') + k for k in (3, 15, 27, 39)] +
                     [S('local.plot.store.c') + k for k in (3, 12, 21)])    # not-address: offsets of the plotter's screen stores
for _n, _a in enumerate(PIXEL_STORES):
    SITES[_a] = (None, CP_HL if _n < 3 else CP_IX, 1 if _n < 3 else 3, _a + (1 if _n < 3 else 3), 'pixel store')
PRINTAT = S('local.text.entry') + 13            # not-address: offset of the print address operand
READER = S('local.window.frame') + 0x1E0        # not-address: offset of the letter reader's CP (HL), the one logic read of screen pixels
COPIES = {S('local.window.clear') - 0x47: 4, S('local.window.clear') - 0x43: 4, S('local.window.clear') - 0x0A: 6,
          S('local.window.clear') - 0x06: 6}     # not-address: the window code's byte copies (store offset: source register pair, 4 = DE, 6 = HL)
COVER = S('local.hook.state')    # the hooks' own two bytes: the cells of him that windows have
END_CLEAR = S('local.end.clear') + 10      # not-address: offset of the end sequence's LDIR
P_FLAG = hwaddr.SYSVARS + 0x91           # not-address: the system variable's offset (bit 0: OVER 1)
FLAGS = (1, 17)                                 # not-address: F and F' in the simulator's register list: at the plot's return they are
#   the XOR flags of the last screen bytes, which differ once his pixels are not on the screen; no caller uses them (notes)
FULL_PLOTS, PLOT_STEP = 400, 4                  # not-address: whole-plot events: every one of the first 400, then one in 4
HIDES = (SCENERY, WFRAME)
INTERIORS = tuple(a + k for a, s in SITES.items() if s[0] or s[2] > 1 for k in range(1, s[2]))
SEQUELS = {}  # the original's own one-byte instructions after the first displaced one: not jumps in
CMP = list(hooklib.CMP)         # every register but R, T, MEMPTR
DEAD = 64                       # not-address: stack bytes below SP a hook may leave different (its own calls and pushes)
COLOUR_NAMES = {'Magic Knight': 'the ink of his record\'s colour (bright cyan in the recording)'}


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_spellbound_48k(snap):
    """The detector: the unpatched game's bytes at every named site (machine included). A SkoolKit snapshot says
    '48K' in .machine; the converter's own (z80tonex) has only .is128."""
    if getattr(snap, 'machine', None) is None:
        return not getattr(snap, 'is128', True) and not [m for m in T.check(snap) if m[0] != 'machine']
    return T.accepts(snap)


def window_meets(get):
    """The window box (cells, inclusive) meets the Knight's 16 x 32 pixels at his record's place."""
    c0, r0, c1, r1 = (get(WINBOX + k) for k in range(4))
    x, y = get(REC), get(REC + 1)
    return not (x >> 3 > c1 or (x + 15) >> 3 < c0 or y >> 3 > r1 or (y + 31) >> 3 < r0)


def scenery_meets(get):
    """The 2 x 2 cell scenery block at the print address meets the Knight's cells."""
    a = get(PRINTAT) | get(PRINTAT + 1) << 8
    col, row = a & 31, ((a >> 8) & 0x18) | ((a & 0xFF) >> 5)
    x, y = get(REC), get(REC + 1)
    return not (x >> 3 > col + 1 or (x + 15) >> 3 < col or y >> 3 > row + 1 or (y + 31) >> 3 < row)


def in_box(get, xy):
    """A pixel inside the window's cells."""
    c0, r0, c1, r1 = (get(WINBOX + k) for k in range(4))
    return c0 <= xy[0] >> 3 <= c1 and r0 <= xy[1] >> 3 <= r1


def frame_pixels(get, f, x, y):
    """The ink pixels of frame f at (x, y), inside the screen: from the graphics table, not from the hooks."""
    out = set()
    for r in range(ROWS):
        v = get(GFX + 2 * ROWS * f + 2 * r) << 8 | get(GFX + 2 * ROWS * f + 2 * r + 1)
        for k in range(16):
            if v & (0x8000 >> k) and x + k < 256 and y + r < 192:     # not-address: the leftmost pixel of 16
                out.add((x + k, y + r))
    return out


def sprite_state(ns):
    return [list(ns.attr[i]) for i in range(NSPR)], bytes(ns.pat[:(SPARE + 1) * 256])


def sprite_pixels(ns):
    got = set()
    for i in range(NSPR):
        ns.pixels(i, got)
    return got


def flags_unread(get, R, steps=2500):
    """From a plot's return: the original run on with F as it is and with F turned over, then the same for F'. -> the
    registers (but the flag turned over, when nothing wrote it) and memory the two runs leave different: () = the flags
    the plot returns are never read in those instructions."""
    from .simpool import machine
    Sim = _rw()
    out = []
    for reg in FLAGS:
        res = []
        for flip in (0, 0xFF):
            o = _Ov(get)
            r = list(R)
            r[reg] ^= flip
            m = machine(Sim, o, r, 'o')
            m.set_tracer(_Ports(ports=[]))
            ops, mem, rr = m.opcodes, m.memory, m.registers
            for _ in range(steps):
                ops[mem[rr[24]]]()
            res.append(([rr[i] for i in CMP], dict(o.ov)))
        (ra, ma), (rb, mb) = res
        diff = [i for k, i in enumerate(CMP) if ra[k] != rb[k] and i != reg]
        if diff or ma != mb:
            out.append('flag register %d read after the plot: registers %s%s' % (reg, diff[:4], ', memory' if ma != mb else ''))
        elif ra[CMP.index(reg)] == rb[CMP.index(reg)]:
            out.append(None)                    # written again, unread
        else:
            out.append(False)                   # still as left, unread so far
    return out


def sprite_figure(mask, frame):
    """A plot the build shows as sprites: every frame but the blank one (his pixels never reach the screen)."""
    return frame != 0


class Patch:
    name = 'Spellbound 48K: Magic Knight -> two hardware sprites over his XOR pixels (altrom, stateless, painter store NOPed)'
    uses_printer_buffer = True          # the Knight plotter's work area is the printer buffer
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > ROM_END:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        self.extra_banks = {}

    def _sites(self, read):
        out = []
        for a, (sym, op, n, _r, _k) in SITES.items():
            new = (bytes([op]) + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0') if sym else (op if isinstance(op, bytes) else bytes([op]) * n)
            out.append((a, bytes(read(a + k) for k in range(n)), new))
        return out

    def apply(self, snap):
        if not is_spellbound_48k(snap):
            raise ValueError('Not the supported Spellbound (48K) snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.sites = self._sites(lambda a: ram[a - n])          # old bytes from the snapshot (accepted by the table)
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


# ---------------------------------------------------------------------------------------------
# Next-side state
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0                    # NextReg select
        self.shown_writes = 0           # pattern bytes written into a slot a visible sprite uses

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            slot = (self.patp % len(self.pat)) >> 8
            if any(self.visible(i) and self.attr[i][3] & 0x3F == slot for i in range(NSPR)):
                self.shown_writes += 1
            self.pat[self.patp % len(self.pat)] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None):
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the screen."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                if b and 0 <= y + j < 192:
                    if b >> 4 and 0 <= x + 2 * k < 256:
                        out.add((x + 2 * k, y + j))
                    if b & 15 and 0 <= x + 2 * k + 1 < 256:
                        out.add((x + 2 * k + 1, y + j))
        return out

    def colours(self):
        """Palette offsets of the visible sprites."""
        return {self.attr[i][2] >> 4 for i in range(NSPR) if self.visible(i)}


class _SetupMem(dict):
    """The loader stub's view at the setup call: the setup code at SETUP, the stub's own bank at 0xC000-0xFFFF (a read
    there outside the code and the stack is a fault), MMU slot 3 as NextReg 0x53 maps it (the game's 48K pages 0 / 1 =
    its 0xC000-0xFFFF, or its own 0x6000-0x7FFF)."""

    def __init__(self, get, code, ns):
        dict.__init__(self)
        self.get, self.code, self.ns, self.bad = get, code, ns, []

    def __getitem__(self, a):
        if SETUP <= a < SETUP + len(self.code):
            return self.code[a - SETUP]
        if a in self:
            return dict.__getitem__(self, a)
        pg = self.ns.nr.get(MMU3, GAME_MMU3)
        if 0x6000 <= a < 0x8000 and pg != GAME_MMU3:      # not-address: MMU slot 3's range
            if pg not in (0, 1):
                self.bad.append('slot 3 maps page %d' % pg)
                return 0
            return self.get(0xC000 + pg * 0x2000 + (a & 0x1FFF))     # not-address: the 48K RAM's pages 0 / 1
        if a >= 0xC000:                                 # not-address: the stub's bank
            self.bad.append('setup reads %04X in the stub bank' % a)
            return 0xFF
        return self.get(a)

    def __len__(self):
        return 65536


_SETUP_CACHE = {}


def setup_state(patch, get, R):
    """The Next state the start-up leaves: the stub's setup code run from the snapshot's memory (the cache upload, the
    palette, the sprites hidden). -> NextState (a copy; computed once a setup and graphics table)."""
    from .simpool import machine
    from .z80n import install
    key = (patch.stub_extra, bytes(get(a) for a in range(GFX, GFX_END)))
    if key not in _SETUP_CACHE:
        ns = NextState()
        ns.nr[MMU3] = GAME_MMU3
        mem = _SetupMem(get, patch.stub_extra, ns)
        stop, sp = 0xC000, 0xFFF0                       # not-address: a return address the setup never runs, the stub's stack
        mem[sp], mem[sp + 1] = stop & 255, stop >> 8
        r = list(R)
        r[24], r[12] = SETUP, sp
        m = machine(_rw(), mem, r, 's')
        install(m, ns.nextreg)
        m.set_tracer(_Ports(ns=ns))
        if not _run(m, stop, 2000000):
            mem.bad.append('setup did not return')
        if ns.nr.get(MMU3) != GAME_MMU3:
            mem.bad.append('MMU slot 3 left at page %s' % ns.nr.get(MMU3))
        ns.ports, ns.shown_writes = [], 0
        ns.setup_faults = mem.bad[:3]
        _SETUP_CACHE[key] = ns
    return copy.deepcopy(_SETUP_CACHE[key])


def slot_of(f):
    """The pattern slot the cache gives frame f."""
    return f


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def layer_pixels(layer):
    out = set()
    for a, m in layer.items():
        x, y = screen_xy(a)
        for k in range(8):
            if m >> (7 - k) & 1:
                out.add((x + k, y))
    return out


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below RAM, site bytes patched."""

    def __init__(self, get, alt, psite):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.romw = alt, psite, 0

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:   # NR 7 reads back the programmed speed in bits 1:0
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _cover_in(p, ns):
    """The build's COVER bytes (the original has none: its two bytes stay as the snapshot's) into the patched view."""
    c = getattr(ns, 'cover', 0)
    p.ov[COVER], p.ov[COVER + 1] = c & 255, c >> 8


def _cover_out(p, o, ns, fl):
    ns.cover = p.ov.pop(COVER) | p.ov.pop(COVER + 1) << 8
    if COVER in o.ov or COVER + 1 in o.ov:
        fl.append('the game writes the hooks\' state bytes')


def cover_cells(get, c):
    """COVER's bits -> the cells (column, row)."""
    c0, r0 = get(REC) >> 3, get(REC + 1) >> 3
    return {(c0 + k % 3, r0 + k // 3) for k in range(15) if c >> k & 1}


def event(patch, pc, get, R, ns, alt, psite):
    """One site, original against patched, to the site's resume point (the painter call: the plotter's next instruction).
    -> (failures, hook T, colour cells the original painted and the patch did not, cells the patch painted)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = SITES[pc][3]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite)
    _cover_in(p, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, 0, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0, 0, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(7, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    skipped = painted = 0
    _cover_out(p, o, ns, fl)
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top:               # dead stack below the live SP
            continue
        if ATTR0 <= a < ATTR_END:
            if a in p.ov:
                painted += 1
            elif vo != get(a):
                skipped += 1
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25], skipped, painted


def plot_event(patch, get, R, ns, alt, psite, lay):
    """One whole plot (entry to its return): the original from the real state; the patched code from the build's state,
    the same but for the screen, which never got the Knight (the real screen with his XOR layer taken out). The patched
    plotter must write no screen byte and leave every register and every other byte as the original's.
    -> (failures, hook T, colour cells not painted, cells painted)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sp0 = R[12]
    stop = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
    fl, ports = [], []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop, 400000):
        fl.append('original did not reach the plot\'s return')
    get2 = lambda a: get(a) ^ lay.get(a, 0)
    p = _OvP(get2, alt, psite)
    _cover_in(p, ns)
    sq = machine(Sim, p, list(R), 'p')
    install(sq, ns.nextreg)
    sq.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sq, stop, 400000)
    except Exception as x:
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, 0, 0
    if not reached:
        fl.append('patched plot did not reach its return')
        return fl, 0, 0, 0
    for i in CMP:
        if so.registers[i] != sq.registers[i] and i not in FLAGS:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sq.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sq.registers[12]
    skipped = painted = 0
    _cover_out(p, o, ns, fl)
    for a in set(o.ov) | set(p.ov):
        if top - DEAD <= a < top:
            continue
        if SCREEN0 <= a < ATTR0:
            if a in p.ov:
                fl.append('Knight pixels reach the screen: %04X written by the patched plotter' % a)
                break
            continue
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if ATTR0 <= a < ATTR_END:
            if a in p.ov:
                painted += 1
            elif vo != get(a):
                skipped += 1
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sq.registers[25] - so.registers[25], skipped, painted


def expected_sprites(get):
    """What the hook leaves in sprites 0 and 1 at the painter call: None (hidden), or (attributes of both, 256 pattern bytes)."""
    col, mask, f = get(COLOUR), get(MASK), get(NFRAME)
    if not sprite_figure(mask, f):
        return None
    x, y = get(NEWX), get(NEWY)
    bright = (get(ATTR0 + (y >> 3) * 32 + (x >> 3)) if mask & 0x40 else col) & 0x40
    pal = (col & 7) | (8 if bright else 0)
    pat = bytearray()
    for r in range(ROWS):
        for cc in range(2):
            v = get(GFX + 2 * ROWS * f + 2 * r + cc)
            pat += bytes((0x10 if v & (0x80 >> 2 * k) else 0) | (1 if v & (0x40 >> 2 * k) else 0) for k in range(4))
    attrs = []
    for i in range(NSPR):
        yy = y + 32 + 16 * i
        attrs.append([(x + 32) & 255, yy & 255, pal << 4 | (x + 32) >> 8, 0xC0 | slot_of(f), 0x80 | (0x40 if i else 0) | yy >> 8])
    return attrs, bytes(pat)


def shown_pattern(ns):
    """The 256 pattern bytes sprite 0 shows (its slot)."""
    k = (ns.attr[0][3] & 0x3F) * 256
    return bytes(ns.pat[k:k + 256])


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX on the original; an event at every painter call (registers, memory, ports, the sprites against
    expected_sprites); at every plotter return the Knight's XOR pixels on the screen against the sprites' pixels.
    -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    live = getattr(patch, 'live', set(SITES))

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.ns = NextState()
            h.lay = {}
            h.conv = False
            h.psite = None
            h.fp = h.ft = 0
            h.inplot = h.whole = False
            h.hid = None
            h.boxes = []
            h.saved = {}
            h.endclear = False

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            h.ns = setup_state(patch, h.get, h.R)
            for k in h.ns.setup_faults:
                h.fail('start-up: %s' % k)
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def inboxes(h, col, row):
            return any(b[0] <= col <= b[2] and b[1] <= row <= b[3] for b in h.boxes)

        def on_frame(h, n):
            h.frame = n
            # the picture a frame leaves: the original's Knight pixels (his XOR layer) against the build's sprites
            got = sprite_pixels(h.ns)
            vis = bool(got)
            if h.inplot:
                c['frames ending inside a plot (the original\'s screen in transition, the sprite already new)'] += 1
            elif h.lay:
                truth = layer_pixels(h.lay)
                if got == truth:
                    c['frames the Knight is on his sprites, pixel for pixel as the original'] += 1
                    if h.boxes:
                        c['frames windows are over part of him: the rest on his sprites, as the original'] += 1
                elif h.boxes and got < truth and all(h.inboxes(x >> 3, y >> 3) for x, y in truth - got):
                    c['frames a window is being drawn over him or has just gone (its cells off the sprites, still his in the original)'] += 1
                elif vis:
                    h.fail('frame: the sprites differ from the original\'s Knight', (sorted(truth - got)[:2], sorted(got - truth)[:2], h.boxes))
                elif h.hid:
                    c['frames part of the Knight shows in the original beside a %s, none in the build' % h.hid] += 1
                else:
                    h.fail('frame: the original shows the Knight, the build shows no sprite')
            elif vis and h.endclear:
                c['frames his old sprites stay after the end sequence\'s screen clear, until his plot there (owed: a hide)'] += 1
            elif vis:
                h.fail('frame: sprites shown, no Knight on the original\'s screen')
            else:
                c['frames without the Knight in both'] += 1
            c['most plots in a frame'] = max(c['most plots in a frame'], h.fp)
            c['most hook T in a frame'] = max(c['most hook T in a frame'], h.ft)
            h.fp = h.ft = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_write(h, a, v, pc, mem):
            if any(s <= a < s + SITES[s][2] for s in SITES):
                h.fail('game wrote a patch site', (a,))
            if a == SHOWN and not PLOT <= pc < PAINTER and h.lay:
                c['figure resets by the game (frame shown written outside the plotter, pixels still on screen)'] += 1
            if a in (COVER, COVER + 1):
                h.fail('the game writes the hooks\' state bytes', ('%04X' % pc,))
            elif GFX <= a < GFX_END and h.get(a) != v:
                h.fail('the game changes its graphics table (the pattern cache would be stale)', ('%04X' % a, '%04X' % pc))
            if pc in COPIES:                    # a window's save, restore or scroll: his pixels travel with the bytes
                k = COPIES[pc]
                src = h.R[k] << 8 | h.R[k + 1]
                m = h.lay.get(src, 0) if SCREEN0 <= src < ATTR0 else h.saved.get(src, 0)
                if SCREEN0 <= a < ATTR0:
                    if m:
                        h.lay[a] = m
                        c['Knight pixels put back by a window copy'] += 1
                    elif h.lay.pop(a, None):
                        c['other writes over Knight pixels'] += 1
                else:
                    h.saved[a] = m
                return
            if not SCREEN0 <= a < ATTR0:
                return
            if PLOT <= pc < PAINTER:
                d = h.get(a) ^ v
                if d:
                    h.lay[a] = h.lay.get(a, 0) ^ d
                    if not h.lay[a]:
                        del h.lay[a]
            elif pc in XOR_STORES or (pc == OBJ_STORE and h.get(OBJ_STORE - 1) in KEEPING):
                if a in h.lay:                  # XOR / OR over him: his pixels' place stays, the sprites cover it
                    c['XOR / OR writes over Knight pixels (his sprites stay in front)'] += 1
            elif pc < hwaddr.BANK_SIZE and h.get(P_FLAG) & 1:
                if a in h.lay:                  # the ROM's PLOT with OVER 1 (the end sequence's 50 points): XOR, as above
                    c['XOR / OR writes over Knight pixels (his sprites stay in front)'] += 1
            elif pc == END_CLEAR:
                h.endclear = True
                if h.lay.pop(a, None):          # he is plotted anew at once (the frame-end check counts the frames between)
                    c['end sequence: screen cleared under his sprites, plotted anew within the frame'] += 1
            elif h.lay.pop(a, None):            # another writer replaces the byte: the Knight's pixels in it are gone
                c['other writes over Knight pixels'] += 1
                col, row = a & 31, (a >> 8 & 0x18) | (a >> 5 & 7)
                if not h.inboxes(col, row) and any(h.ns.visible(i) for i in range(NSPR)):
                    h.fail('Knight pixels overwritten while his sprites show them', ('%04X' % pc, col, row, h.boxes))

        def before(h, pc):
            if pc == PLOT:
                h.inplot = True
                h.endclear = False
                if h.psite is None:
                    h.psite = {a + k: v for a, old, new in patch._sites(h.get) if a in live for k, v in enumerate(new)}
                n = c['plot']
                h.whole = n < FULL_PLOTS or n % PLOT_STEP == 0
                if h.whole:
                    c['whole plots run on both (entry to return, the build\'s screen without the Knight)'] += 1
                    if collect and len(pstates) < collect and c['plot'] % 37 == 1:
                        pstates.append((list(h.R), bytes(h.get(a) for a in range(65536)), dict(h.lay)))
                    h.pe = plot_event(patch, h.get, h.R, h.ns, alt, h.psite, h.lay)
            elif pc == READER:
                if (h.R[6] << 8 | h.R[7]) in h.lay:
                    h.fail('the game\'s letter reader compares a screen byte that holds Knight pixels')
                c['letter reader compares (none on Knight pixels)'] += 1
            elif pc == PAINTCALL:
                if h.psite is None:
                    h.psite = {a + k: v for a, old, new in patch._sites(h.get) if a in live for k, v in enumerate(new)}
                want = expected_sprites(h.get)
                h.conv = want is not None
                c['plots as sprites' if h.conv else 'plots left to the screen'] += 1
                c['plot'] += 1
                if collect and len(states) < collect and c['plot'] % 53 == 1:
                    states.append((list(h.R), bytes(h.get(a) for a in range(65536))))
                if want is not None and h.get(NFRAME) >= NFR:
                    h.fail('plot: a frame past the cached ones', (h.get(NFRAME),))
                fl, t, skipped, painted = h.pe if h.whole else event(patch, pc, h.get, h.R, h.ns, alt, h.psite)
                if want is not None:
                    h.hid = None
                h.boxes = []
                c['hook T (28 MHz, patched minus original)'] += t
                c['most hook T in one plot'] = max(c['most hook T in one plot'], t)
                h.fp += 1
                h.ft += t
                c['colour cells the original paints for the Knight'] += skipped + painted
                c['colour cells not painted'] += skipped
                c['colour cells still painted'] += painted
                if h.conv and painted:
                    h.fail('the painter stored for a sprite figure')
                got = [list(h.ns.attr[i]) for i in range(NSPR)]
                if want is None:
                    if any(h.ns.visible(i) for i in range(NSPR)):
                        fl.append('sprites left shown')
                elif got != want[0]:
                    fl.append('sprites %s, expected %s' % (got, want[0]))
                elif shown_pattern(h.ns) != want[1]:
                    fl.append('pattern slot %d is not the frame in the game\'s table (cache stale or missing)' % (got[0][3] & 0x3F))
                if h.ns.shown_writes:
                    fl.append('pattern bytes uploaded into a slot on show: %d' % h.ns.shown_writes)
                    h.ns.shown_writes = 0
                for k in fl:
                    h.fail('plot: %s' % k.split(':')[0], (k,))
            elif pc in HIDES:
                if h.psite is None:
                    h.psite = {a + k: v for a, old, new in patch._sites(h.get) if a in live for k, v in enumerate(new)}
                kind = SITES[pc][4]
                c[kind] += 1
                cnt[pc] += 1
                was = sprite_state(h.ns)
                shown = any(h.ns.visible(i) for i in range(NSPR))
                masks = pc != SCENERY and window_meets(h.get) and h.get(SHOWN)
                truth = {q for q in layer_pixels(h.lay) if not in_box(h.get, q)} if masks else None
                c0 = getattr(h.ns, 'cover', 0)
                fl, t, _s, painted = event(patch, pc, h.get, h.R, h.ns, alt, h.psite)
                if h.ns.shown_writes:
                    fl.append('pattern bytes uploaded into a slot on show: %d' % h.ns.shown_writes)
                    h.ns.shown_writes = 0
                c['hide hook T (patched minus original)'] += t
                c['most T in one window hook'] = max(c['most T in one window hook'], t)
                h.ft += t
                if pc == SCENERY:
                    c['hides (room build)'] += shown
                    if shown:
                        h.hid = 'room being built'
                    if any(h.ns.visible(i) for i in range(NSPR)):
                        fl.append('sprites left shown')
                elif masks:
                    c['windows that meet him: their cells taken out of his sprites'] += 1
                    h.boxes.append(tuple(h.get(WINBOX + k) for k in range(4)))
                    got = sprite_pixels(h.ns)
                    cells = {(x, y) for x in range(32) for y in range(24) if in_box(h.get, (x * 8, y * 8))}
                    k0, r0 = h.get(REC) >> 3, h.get(REC + 1) >> 3
                    his = {(k0 + i, r0 + j) for i in range(3) for j in range(5)}
                    if cover_cells(h.get, h.ns.cover) != (cover_cells(h.get, c0) | cells) & his:
                        fl.append('COVER is not the cells windows have')
                    if got != truth:
                        fl.append('masked sprites are not the original\'s Knight outside the window: %s %s' % (
                            sorted(truth - got)[:2], sorted(got - truth)[:2]))
                elif sprite_state(h.ns) != was or h.ns.cover != c0:
                    fl.append('sprites changed by a window that does not meet the Knight')
                for k in fl:
                    h.fail('%s: %s' % (kind, k.split(':')[0]), (k,))
            elif pc in INTERIORS:
                cnt[pc] += 1
            elif pc == PLOT_RET:
                h.inplot = False
                if h.whole and c['plot'] % 8 == 0:
                    for reg, r in zip(FLAGS, flags_unread(h.get, h.R)):
                        if r:
                            h.fail('the flags a plot returns are read', (r,))
                        else:
                            c['plot returns run on with flag register %d turned over: %s' % (
                                reg, 'written again unread' if r is None else 'unread after 2500 instructions')] += 1
                c['figure checks'] += 1
                truth = layer_pixels(h.lay)
                got = set()
                for i in range(NSPR):
                    h.ns.pixels(i, got)
                if h.conv:
                    if truth != got:
                        h.fail('Knight pixels != sprites', (sorted(truth - got)[:3], sorted(got - truth, key=str)[:3]))
                    else:
                        c['sprite pixels compared'] += len(got)
                elif got:
                    h.fail('sprites shown for a figure left to the screen')
                for i in range(NSPR, 128):
                    if h.ns.visible(i):
                        h.fail('sprite %d shown' % i)

    cnt = collections.Counter()
    states = []
    pstates = []
    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in INTERIORS:
        if cnt[a] != (cnt[SEQUELS[a]] if a in SEQUELS else 0):
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), (states, pstates)) if collect else (c, dict(ex))


def unit_tests(patch, states, neg=None):
    """Every colour / mask kind, frame and edge position at the painter call, from states the recording reached, at
    each CPU speed: registers and memory as the original's (event), the sprites as expected_sprites."""
    c = collections.Counter()
    alt = _alt(patch)
    live = getattr(patch, 'live', set(SITES))
    states, pstates = states
    for n, (R, mem, lay) in enumerate(pstates[:6]):  # whole plots: moves, frames and edges the recording may not reach
        psite = {a + k: v for a, old, new in patch._sites(mem.__getitem__) if a in live for k, v in enumerate(new)}
        for x, y, dx, dy, shown, want in ((0, 0, 1, 1, 0, 1), (7, 100, -1, 0, 5, 5), (100, 100, 8, 8, 3, 4), (100, 100, -8, -8, 4, 3),
                                           (223, 140, 1, 2, 8, 0), (120, 152, 0, 0, 6, 6), (64, 64, 0, -7, 0, 9), (9, 9, 7, 0, 2, 2)):
            m = bytearray(mem)
            m[REC:REC + 6] = bytes((x, y, shown, want, dx & 255, dy & 255))
            ns = setup_state(patch, m.__getitem__, R)
            ns.nr[7] = (n + x) % 4
            fl, _, _, painted = plot_event(patch, m.__getitem__, list(R), ns, alt, psite, lay)
            bad = list(fl) + (['the painter stored %d cells' % painted] if painted else []) + ns.setup_faults
            if bool(want) != any(ns.visible(k) for k in range(NSPR)):
                bad.append('sprites %s' % ('not shown' if want else 'shown for the blank frame'))
            elif want and sprite_pixels(ns) != frame_pixels(m.__getitem__, want, (x + dx) & 255, (y + dy) & 255):
                bad.append('sprite pixels are not frame %d' % want)
            if ns.shown_writes:
                bad.append('pattern bytes uploaded into a slot on show')
            c['whole plot' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 3:
                c['  example'] += 1
                c['  whole plot x=%d y=%d d=%d,%d %d->%d: %s' % (x, y, dx, dy, shown, want, bad[:2])] += 1
    boxes = [((4, 2, 27, 12), (0, 17)), ((4, 2, 27, 12), (16, 17)), ((4, 2, 27, 12), (17, 17)), ((4, 2, 27, 12), (224, 17)),
             ((4, 2, 27, 12), (216, 17)), ((4, 2, 27, 12), (100, 104)), ((4, 2, 27, 12), (100, 103)), ((4, 10, 27, 12), (100, 48)),
             ((4, 10, 27, 12), (100, 49)), ((0, 0, 31, 23), (248, 160)), ((10, 5, 10, 5), (72, 40)), ((10, 5, 10, 5), (88, 40))]
    for pc in HIDES:                            # every hide hook from every state, both sprites shown before
        for n, (R, mem) in enumerate(states[:6]):
            psite = {a + k: v for a, old, new in patch._sites(mem.__getitem__) if a in live for k, v in enumerate(new)}
            for box, (x, y) in boxes:
                m = bytearray(mem)
                m[WINBOX:WINBOX + 4] = bytes(box)
                m[REC], m[REC + 1] = x, y
                pa = SCREEN0 | (box[1] & 0x18) << 8 | (box[1] & 7) << 5 | box[0]
                m[PRINTAT], m[PRINTAT + 1] = pa & 255, pa >> 8  # the scenery block at the box's top left cell
                for f in (0, 3):
                    m[SHOWN], m[NEWX], m[NEWY] = f, x, y
                    ns = setup_state(patch, m.__getitem__, R)
                    ns.nr[7] = (n + x) % 4
                    m[NFRAME] = f
                    g = m.__getitem__
                    for k in range(NSPR):
                        ns.attr[k] = [9, 9, 0, 0xC0, 0x80]
                    if f:                                               # as his last plot left them (the cache holds the pattern)
                        at, pat = expected_sprites(g)
                        ns.attr[:NSPR] = [list(q) for q in at]
                    was = sprite_state(ns)
                    R2 = list(R)
                    R2[24] = pc
                    fl, _, _, _ = event(patch, pc, g, R2, ns, alt, psite)
                    bad = list(fl)
                    if ns.shown_writes:
                        bad.append('pattern bytes uploaded into a slot on show')
                    if pc == SCENERY:
                        k = 'room build hook hides'
                        if any(ns.visible(q) for q in range(NSPR)):
                            bad.append('sprites left shown')
                    elif window_meets(g) and f:
                        k = 'window hook takes its cells out of the sprites'
                        want = {q for q in frame_pixels(g, f, x, y) if not in_box(g, q)}
                        got = sprite_pixels(ns)
                        if got != want:
                            bad.append('pixels %s %s' % (sorted(want - got)[:2], sorted(got - want)[:2]))
                        # a second window over other cells of him: the first one's cells stay out
                        b2 = (x >> 3, (y >> 3) + 3, (x >> 3) + 4, 23) if box[1] <= (y >> 3) + 1 else (0, 0, x >> 3, (y >> 3) + 1)
                        m[WINBOX:WINBOX + 4] = bytes(b2)
                        fl, _, _, _ = event(patch, pc, g, R2, ns, alt, psite)
                        want = {q for q in want if not in_box(g, q)}
                        got = sprite_pixels(ns)
                        if fl or got != want:
                            bad.append('second window %s: %s pixels %s %s' % (b2, fl[:1], sorted(want - got)[:2], sorted(got - want)[:2]))
                        # his next plot of the same frame: the whole frame again from its cached slot (the cut-outs left it)
                        at, pat = expected_sprites(g)
                        if bytes(ns.pat[slot_of(f) * 256:slot_of(f) * 256 + 256]) != pat:
                            bad.append('a window cut-out spoiled the cached slot of frame %d' % f)
                    else:
                        k = 'window hook leaves the sprites'
                        if sprite_state(ns) != was:
                            bad.append('sprites changed')
                    c[k + (' FAIL!' if bad else ' ok')] += 1
                    if bad and c['  example'] < 3:
                        c['  example'] += 1
                        c['  %s %04X box=%s x=%d y=%d f=%d: %s' % (k, pc, box, x, y, f, bad[:2])] += 1
    kinds = [(0x45, 0xB8), (0x07, 0xF8), (0x42, 0x38), (0x06, 0xC0), (0x28, 0x00), (0x47, 0xFF)]
    for R, mem in states[:6]:
        psite = {a + k: v for a, old, new in patch._sites(mem.__getitem__) if a in live for k, v in enumerate(new)}
        for col, mask in kinds:
            for f in (0, 1, 5, 8):
                for x, y in ((0, 0), (7, 100), (223, 159), (224, 8), (240, 64), (232, 17), (120, 152)):     # inside the colour map: see the notes
                    m = bytearray(mem)
                    m[COLOUR], m[MASK], m[NFRAME], m[NEWX], m[NEWY] = col, mask, f, x, y
                    R2 = list(R)
                    R2[1] = (R2[1] & ~0x40) | (0x40 if mask == 0xFF else 0)     # the Z flag of the game's CP 255
                    R2[24] = PAINTCALL
                    ns = setup_state(patch, m.__getitem__, R)
                    ns.nr[7] = (x + y + f) % 4                          # entered at each CPU speed in turn
                    for k in range(NSPR):
                        ns.attr[k] = [9, 9, 0, 0xC0, 0x80]              # shown before: a hidden result must hide them
                    fl, _, skipped, painted = event(patch, PAINTCALL, m.__getitem__, R2, ns, alt, psite)
                    want = expected_sprites(m.__getitem__)
                    bad = list(fl)
                    if want is None and any(ns.visible(k) for k in range(NSPR)):
                        bad.append('sprites left shown')
                    if want is not None and ([list(ns.attr[k]) for k in range(NSPR)] != want[0] or shown_pattern(ns) != want[1]):
                        bad.append('sprites %s, expected %s' % (ns.attr[:NSPR], want[0]))
                    if painted:
                        bad.append('the painter stored %d cells' % painted)
                    k = 'plot hook %s' % ('sprites' if want else 'hidden or left')
                    c[k + (' FAIL!' if bad else ' ok')] += 1
                    if bad and c['  example'] < 3:
                        c['  example'] += 1
                        c['  %s col=%02X mask=%02X f=%d x=%d y=%d: %s' % (k, col, mask, f, x, y, bad[:2])] += 1
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def _broken_setup(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - SETUP
    code = bytearray(patch.stub_extra)
    code[a:a + len(new)] = new
    q.stub_extra = bytes(code)
    return q


def negative_patches(patch):
    no_plot, no_store = copy.copy(patch), copy.copy(patch)
    no_plot.live = set(SITES) - {PAINTCALL}
    no_store.live = set(SITES) - {STORE}
    pix = []
    for k in (0, 3, 7):                         # one screen store of each plotter loop left in
        q = copy.copy(patch)
        q.live = set(SITES) - {PIXEL_STORES[k]}
        pix.append(('Knight pixel store %04X left in (a grey Knight on the screen)' % PIXEL_STORES[k], q))
    return [('plot hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\0\0\0')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21')),
            ('ink lost in the pattern upload', _broken(patch, 'neg_pix', b'\x3E\x00')),
            ('plot hook never shows the sprites', _broken(patch, 'neg_skip', b'\0\0\0')),
            ('blank frame leaves the sprites shown', _broken(patch, 'neg_hide', b'\0\0\0')),
            ('window hooks leave him whole (the Knight over the window)', _broken(patch, 'neg_wh', b'\0\0\0')),
            ('window mask turned over (the wrong part of him shown)', _broken(patch, 'neg_wm', b'\0')),
            ('second window forgets the first one\'s cells (he shows through the first)', _broken(patch, 'neg_acc', b'\x11\0\0\0')),
            ('room build leaves the sprites up', _broken(patch, 'neg_rb', b'\0\0\0')),
            ('window takes his rows above it too', _broken(patch, 'neg_row', b'\0\0')),
            ('room build hook drops the displaced store', _broken(patch, 'neg_disp', b'\0\0\0')),
            ('pattern cache missing (start-up uploads the frames past the slots used)', _broken_setup(patch, 'neg_cache', b'\x3E\x22')),
            ('pattern cache stale (a window cut-out uploaded into the frame\'s own slot)', _broken(patch, 'neg_spare', bytes(8))),
            ('plot selects pattern slot 0, not the frame\'s cached slot', _broken(patch, 'neg_slot', b'\x3E\xC0')),
            ('window cut-out uploaded but the sprites not switched to it', _broken(patch, 'neg_sw', bytes(3))),
            ('painter store left in (the clash stays)', no_store),
            ('plot site not applied', no_plot)] + pix


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(True)
    pp.uses_printer_buffer = True
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = tailplace.boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = tailplace.boot_check(spr, z80, patch)
    say(tailplace.line(patch.tail_place))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : spellbound_48k (Magic Knight on two sprites only: his plotter\'s screen stores and painter store removed)')
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s %s' % (k, v) for k, v in COLOUR_NAMES.items()))
    say('Not covered: objects and characters (local.object.entry), scenery and text stay as the game draws them')
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=8)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure checks']:
            fails['no Knight plot reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        outcome = {}
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            caught = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in unit_tests(q, (states[0][:2], states[1][:2])))
            outcome[nm] = True if caught else (False if nc['plot'] or states else None)
        missed = sorted(k for k, v in outcome.items() if v is not True)
        runchecks.negatives(runchecks.RUN, outcome)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        visiblecheck.report(runchecks.RUN, 'every painter call run on the original and the patched code from the same state; '
                            'the colour cells each one stores are counted', c['colour cells the original paints for the Knight'],
                            c['colour cells still painted'], c['colour cells not painted'])
        runchecks.measured(runchecks.RUN, 'hook events compared with the original code', c['plot'],
                           sum(v for k, v in fails.items() if k.startswith('plot')))
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d plots (%d as sprites), %d figure checks, %d sprite pixels; '
            '%d colour cells not painted, %d still painted -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['plot'], c['plots as sprites'], c['figure checks'],
                c['sprite pixels compared'], c['colour cells not painted'], c['colour cells still painted'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Screen    : %s' % '; '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if k.startswith(
            ('other writes', 'XOR / OR', 'figure resets', 'frames ', 'hides', 'scenery', 'window', 'whole plots', 'letter', 'plot returns', 'end sequence'))))
        n = max(c['plot'], 1)
        say('Pace      : plot hook %d calls, %.2f a frame, most %d in a frame; %d T a call at 28 MHz (most %d), most %d T in a frame; '
            'no pattern upload a call (the cache: frames uploaded once at start-up); hide hooks %d calls, %d T a call (most %d: a window that meets him uploads his pattern again at 28 MHz)' % (
                c['plot'], c['plot'] / max(c['frames'], 1), c['most plots in a frame'], c['hook T (28 MHz, patched minus original)'] // n,
                c['most hook T in one plot'], c['most hook T in a frame'], sum(c[SITES[a][4]] for a in HIDES),
                c['hide hook T (patched minus original)'] // max(sum(c[SITES[a][4]] for a in HIDES), 1), c['most T in one window hook']))
        for k, v in list(ex.items()) + [(k, v) for k, v in u.items() if k.startswith('  ')]:
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
