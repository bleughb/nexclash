"""Cybernoid II: The Revenge (Hewson, 1988, 128K) engine 'cybernoid_ii_the_revenge'. Additive module: reachable only
through is_cybernoid_ii_the_revenge(). Facts, design and results: games/cybernoid_ii_the_revenge.md.

The game XORs its figures onto the screen with four plotters (small, big, tile, shot). A hook at each plotter's entry
toggles an image (graphic, y, x) in a table of 128 entries and shows it as a hardware sprite; the plotter then runs as the
game wrote it, so the ULA bytes are unchanged. Scenery tile plots (other callers), the panel and text stay on the ULA.
The attribute painters' stores are removed (nothing reads the cells they paint): a figure has one colour per type.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, sitetable
from .detectors import is_cybernoid_ii_the_revenge  # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'cybernoid_ii_the_revenge'
T = sitetable.load(ENGINE)
S = T.site
CMP = tuple(hooklib.CMP)                        # all but R (the game never reads it: survey exec.game_reads_r), T, MEMPTR

ROM_ORG = 0x2800
ALT_PAGE = 24
STATE_PAGE, STATE_BANK, ALT_BANK = 22, 11, 12
PAT_S, PAT_P, PAT_B, PAT_T = 26, 27, 28, 31
IDB, IDT, IDP = 64, 136, 390
N, N_BIG, N_SHOWN = 128, 24, 104
NB, NT = 18, 254
EX, EY, GL, GH, ES = 0x000, 0x100, 0x200, 0x300, 0x400  # not-address: size, mask or offset
V_OVF, V_ACTIVE, V_SPEED, IRQ_MAP, IRQ_SEL, IRQ_SPEED = 0x704, 0x710, 0x711, 0x712, 0x713, 0x714
BL, T48 = 0x800, 0xA00
SLOT = 0x2000                                   # the size of an MMU slot
CLIP = (0, 255, 32, 191)                        # not-address: the play area's clip window, in screen coordinates
IRQ_ENTRY = 0x6E50                                # the interrupt handler's first byte
TAIL_ADDR = hwaddr.PRINTER_BUFFER               # the tail's bytes are put back before the game starts
PALETTE = {'small': 0xFC, 'big': 0xFF, 'tile': 0xE3, 'shot': 0xFF}     # RRRGGGBB; see the notes

A_SMALL, A_BIG, A_TILE, A_SHOT = S('plotter.entry'), S('local.plot_big'), S('local.plot_tile'), S('local.plot_shot')
A_C1, A_C2, A_TICK, A_IRQ, A_IRQX = S('local.clear1'), S('local.clear2'), S('local.tick'), S('irq.handler'), S('local.irq_exit')
G_S, G_B, G_T = S('local.gfx_small'), S('local.gfx_big'), S('local.gfx_tile')
TILE_FIG = tuple(S('local.tile_fig_%d' % i) for i in range(1, 10))
PAINT_NAMES = ('local.paint_a1_c1', 'local.paint_a1_c2', 'local.paint_a2x_c1', 'local.paint_a2x_c2', 'local.paint_a2x_c3',
               'local.paint_a2y_c1', 'local.paint_a2y_c2', 'local.paint_a2y_c3', 'local.paint_a2y_c4', 'local.paint_a3_left',
               'local.paint_a3_right')
PAINTS = tuple(S(n) for n in PAINT_NAMES)
SHOT_PAINT = S('local.paint_shot')
ENTRY = {A_SMALL: ('f5c5d5', 'e_s'), A_BIG: ('f5c5d5', 'e_b'), A_SHOT: ('f5c5e5', 'e_p'), A_C1: ('0e0021', 'e_c1'),
         A_C2: ('0e0021', 'e_c2'), A_TICK: ('af3276', 'e_tick'), A_IRQ: ('c5d5e5', 'irq_in'), A_IRQX: ('fbed4d', 'irq_out')}
KIND_OF = {A_SMALL: 's', A_BIG: 'b', A_SHOT: 'p', A_C1: 'c', A_C2: 'c', A_TICK: 'k'}
BACK = {A_C1: A_C1 + 5, A_C2: A_C2 + 5, A_TICK: A_TICK + 4}      # where the original goes on after the stolen bytes
INTERIORS = tuple(a + k for a in ENTRY for k in (1, 2))
SEQUELS = {a + k: a for a in ENTRY for k in (1, 2)}


def load_profile():
    return enginekit.load_profile(ENGINE)


def peek_of(snap):
    ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
    return ram, (lambda a: ram[a - hwaddr.SCREEN])


# ---- images and their patterns -----------------------------------------------------------------------------------

def images():
    """(kind, number, id, graphic address, bytes per row, rows, page, offset, patterns)."""
    out = []
    for i in range(64):
        out.append(('s', i, i, G_S + i * 16, 2, 8, PAT_S, i * 128, 1))
    for i in range(NB * 4):
        out.append(('b', i, IDB + i, G_B + i * 48, 3, 16, PAT_B + (i >> 5), (i & 31) * 256, 2))
    for i in range(NT):
        out.append(('t', i, IDT + i, G_T + i * 32, 2, 16, PAT_T + (i >> 6), (i & 63) * 128, 1))
    out.append(('p', 0, IDP, None, 1, 1, PAT_P, 0, 1))
    return out


def image_pattern(peek, im):
    """128 or 256 bytes of 4-bit pixels: ink is nibble 1. b: 16 pixels on pattern 0, the last 8 on pattern 1."""
    kind, _, _, g, w, h, _, _, np_ = im
    canvas = [[[0] * 16 for _ in range(16)] for _ in range(np_)]
    for r in range(h):
        for b in range(w):
            v = 0xBD if kind == 'p' else peek(g + r * w + b)
            pat, col = (1, 0) if kind == 'b' and b == 2 else (0, b)
            for k in range(8):
                canvas[pat][r][col * 8 + k] = (v >> (7 - k)) & 1
    out = bytearray()
    for pat in canvas:
        for row in pat:
            for k in range(0, 16, 2):
                out.append(row[k] << 4 | row[k + 1])
    return bytes(out)


def blanks(peek):
    return {im[2] for im in images() if im[3] is not None and not any(peek(im[3] + k) for k in range(im[4] * im[5]))}


def build_tables(peek):
    """-> (state page 8K, {page: 8K}). BL: ids that draw nothing. T48: big graphic offset / 16 -> its number."""
    state = bytearray(8192)
    for i in blanks(peek):
        state[BL + i] = 1
    state[T48:T48 + 256] = bytes([255]) * 256
    for i in range(NB * 4):
        state[T48 + i * 3] = i
    pages = {}
    for im in images():
        d = image_pattern(peek, im)
        pg = pages.setdefault(im[6], bytearray(8192))
        pg[im[7]:im[7] + len(d)] = d
    return bytes(state), {k: bytes(v) for k, v in pages.items()}


# ---- the patch ---------------------------------------------------------------------------------------------------

def _restore_tail(p, s):
    """The start-up tail's bytes (the printer buffer: the game's room map) are put back before the game starts: the tail
    jumps to code after the register block, which copies the backup over it and runs the register restore again.
    (enginekit.restore_tail needs the 48K ROM's free span; this engine's alt ROM page holds hook code, and the game
    runs no ROM code, so the page after the register block is free.) Idempotent."""
    from . import z80tonex as zt
    tail, _, restore, _ = zt.build_tail(s, p.tail_addr, p.slot1, True)
    backup = p.slot1[1] + 20
    entry = backup + len(tail)
    code = (b'\xF3\x21' + zt.w16(backup) + b'\x11' + zt.w16(p.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0'
            + tail[restore:])
    end = entry + len(code)
    if end > 0x3D00:
        raise ValueError('tail restore ends at 0x%04X, past the page' % end)
    page = bytearray(p.page)
    page[backup - 0x2000:entry - 0x2000] = bytes(s.read(p.tail_addr + i) for i in range(len(tail)))
    page[entry - 0x2000:end - 0x2000] = code
    p.page = bytes(page)
    p.original_pc, p.tail_restore_bytes, s.pc = getattr(p, 'original_pc', s.pc), len(tail), entry


class Patch:
    name = 'Cybernoid II: figures -> hardware sprites (altrom hooks, state and patterns in Next pages at slots 5-6)'

    def __init__(self, hooks=True):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = bytes.fromhex(self.prof['hooks']['rom']) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = S('local.setup_call') if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)  # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])  # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        if hooks:
            for a, (old, sym) in ENTRY.items():
                self.sites.append((a, bytes.fromhex(old), bytes([0xC3]) + self.syms[sym].to_bytes(2, 'little')))
            for c in TILE_FIG:
                self.sites.append((c + 1, S('local.plot_tile').to_bytes(2, 'little'), self.syms['e_t'].to_bytes(2, 'little')))
            for a in PAINTS:
                self.sites.append((a, None, b'\x00'))
            self.sites.append((SHOT_PAINT, b'\x36\x47', b'\x00\x00'))
        self.extra_banks = {}
        self.state = self.pages = None

    def tables(self, peek):
        self.state, self.pages = build_tables(peek)

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Cybernoid II entry must have bank 0 paged at C000')
        ram, peek = peek_of(snap)
        if self.hooks:
            for c in TILE_FIG:
                if not (ram[c - hwaddr.SCREEN] == 0xCD or ram[c - hwaddr.SCREEN] & 0xC7 == 0xC4):
                    raise ValueError('unexpected code at %d: not a CALL of the tile plotter' % c)
            for i, (a, old, new) in enumerate(self.sites):
                cur = bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)])
                if old is None:
                    old = bytes([0x71]) if cur[0] == 0x71 else bytes([0x70])
                    if cur not in (b'\x71', b'\x70'):
                        raise ValueError('unexpected code at %d (%s): not a painter store' % (a, cur.hex()))
                    self.sites[i] = (a, old, new)
                elif cur != old:
                    raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
            self.tables(peek)
            for a, old, new in self.sites:
                ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
            snap.banks[5] = bytes(ram[0:16384])  # not-address: size, mask or offset
            snap.banks[2] = bytes(ram[16384:32768])  # not-address: size, mask or offset
            snap.banks[0] = bytes(ram[32768:49152])  # not-address: size, mask or offset
        self.extra_banks = {ALT_BANK: self.page + self.altrom_low[1]}
        if self.hooks:
            self.extra_banks[STATE_BANK] = self.state + bytes(8192)
            for pg, data in self.pages.items():
                bank, o = pg // 2, (pg & 1) * 8192
                cur = self.extra_banks.get(bank, bytes(16384))  # not-address: size, mask or offset
                self.extra_banks[bank] = cur[:o] + data + cur[o + 8192:]
        _restore_tail(self, snap)
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    """The plain .nex: the game as it is, with the start-up tail restored."""
    name = 'Cybernoid II plain conversion (alt ROM = Sinclair ROM 1, start-up tail restored)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- Next-side state ---------------------------------------------------------------------------------------------

def entry_sprites(i):
    if i < N_BIG:
        return (2 * i, 2 * i + 1)
    return (i + N_BIG,) if i < N_SHOWN else ()


def xpos(kind, e):
    """The x a figure is drawn at (a pixel column; may be negative) or None if the plotter draws nothing."""
    if kind == 'b':
        if e >= 248:
            return (e & 0xFC) * 2 - 512
        if e >= 128:
            return None
    return (e & 0x7C) * 2


class NextState:
    def __init__(self, patch):
        self.patch = patch
        self.nr = {0x55: 5, 0x56: 0, 0x07: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)  # not-address: size, mask or offset
        self.pat[24 * 256:56 * 256] = patch.pages[PAT_S]
        self.pat[56 * 256:58 * 256] = patch.pages[PAT_P][:256]
        self.patptr = 0
        self.state = bytearray(patch.state)
        self.events = []
        self.cache = {}

    def copy(self):
        q = NextState.__new__(NextState)
        q.patch = self.patch
        q.nr = dict(self.nr)
        q.attr = [list(a) for a in self.attr]
        q.pat = bytearray(self.pat)
        q.patptr = self.patptr
        q.state = bytearray(self.state)
        q.events = []
        q.cache = {}
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        self.events.append(('nr', reg, val))

    def out(self, port, val):
        p = port & 0xFF
        if port == hwaddr.PORT_SPRITE_SLOT:
            self.patptr = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif p == 0x5B:
            self.pat[self.patptr & 0x3FFF] = val
            self.patptr += 1
            self.cache.clear()
        else:
            self.events.append(('out', port, val))

    def page_byte(self, page, off):
        if page == STATE_PAGE:
            return self.state[off]
        d = self.patch.pages.get(page)
        return d[off] if d else 0

    def sprite_rows(self, i):
        a = self.attr[i]
        if not a[3] & 0x80:
            return None
        base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
        rows = self.cache.get(base)
        if rows is None:
            rows = []
            for j in range(16):
                v = 0
                for k in range(16):
                    b = self.pat[base + j * 8 + k // 2]
                    if (b >> 4) if k % 2 == 0 else (b & 15):
                        v |= 0x8000 >> k  # not-address: size, mask or offset
                rows.append(v)
            self.cache[base] = rows
        x = a[0] + (a[2] & 1) * 256
        y = a[1] + (a[4] & 1) * 256
        return (x - 32, y - 32, rows, a[2] >> 4)

    def entry_pixels(self, i):
        """The pixels the entry's sprites show in the play area, and the palette offsets they use."""
        out, pal = set(), set()
        for s in entry_sprites(i):
            r = self.sprite_rows(s)
            if r:
                x, y, rows, po = r
                for j, v in enumerate(rows):
                    if v and CLIP[2] <= y + j <= CLIP[3]:
                        for k in range(16):
                            if v & (0x8000 >> k) and CLIP[0] <= x + k <= CLIP[1]:  # not-address: size, mask or offset
                                out.add((x + k, y + j))
                                pal.add(po)
        return out, pal

    def on_entries(self):
        st = self.state
        return {i: (st[GL + i] | st[GH + i] << 8, st[EY + i], st[EX + i]) for i in range(N) if st[ES + i] == 2}


# ---- one hook event: the original and the patched code from one state ---------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _alt(patch):
    alt = bytearray(0x4000)  # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page  # not-address: size, mask or offset
    return alt


class _O:
    """The original: an overlay over the live memory."""

    def __init__(s, get):
        s.get, s.ov, s.romw = get, {}, 0

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a >= hwaddr.SCREEN:
            s.ov[a] = v
        else:
            s.romw += 1         # the plotters write below the screen for rows past line 191

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: patch sites, alt ROM, Next pages at slots 5 and 6."""

    def __init__(s, get, alt, psite, ns):
        _O.__init__(s, get)
        s.alt, s.psite, s.ns, s.pagew = alt, psite, ns, 0

    def __getitem__(s, a):
        if a < hwaddr.SCREEN:
            return s.alt[a]
        if 5 * SLOT <= a < 7 * SLOT:
            nr = s.ns.nr
            if a >= 6 * SLOT:
                if nr[0x56] != 0:
                    return s.ns.page_byte(nr[0x56], a - 6 * SLOT)
            elif nr[0x55] != 5:
                return s.ns.page_byte(nr[0x55], a - 5 * SLOT)
        v = s.ov.get(a)
        if v is not None:
            return v
        v = s.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < hwaddr.SCREEN:
            s.romw += 1
            return
        if 5 * SLOT <= a < 7 * SLOT:
            nr = s.ns.nr
            if a >= 6 * SLOT:
                if nr[0x56] != 0:
                    if nr[0x56] == STATE_PAGE:
                        s.ns.state[a - 6 * SLOT] = v
                    else:
                        s.pagew += 1
                    return
            elif nr[0x55] != 5:
                s.pagew += 1
                return
        s.ov[a] = v


class _NullNs:
    def __init__(self):
        self.events = []
        self.outs = []

    def out(self, port, value):
        self.outs.append((port, value))

    def nextreg(self, reg, val):
        pass


def _machine(Sim, mem, regs, ns, slot, sel=0):
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)
    clock = hooklib.NextModel(sim, speed=getattr(ns, 'nr', {}).get(7, 0), t_line=228, lines=311)
    clock.nr.update(getattr(ns, 'nr', {}))
    clock.sel = sel

    class Tr:
        def read_port(self, regs_, port):
            if port == hwaddr.PORT_NEXT_REG_SELECT:
                return clock.sel
            if port == hwaddr.PORT_NEXT_REG_DATA:
                return clock.read_port(regs_, port)
            ns.events.append(('in', port))
            return 0xFF

        def write_port(self, regs_, port, value, *x):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                clock.write_port(regs_, port, value)
            else:
                ns.out(port, value)

    def nr(reg, value):
        clock.nextreg(reg, value)
        ns.nextreg(reg, value)
    sim.set_tracer(Tr())
    z80n.install(sim, nr)
    sim.hook_clock = clock
    return sim


def _run(sim, stop, watch=None, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        if watch:
            watch(R)
        n += 1
        if n > limit:
            return False
    return True


def _screen_xor(ov, get):
    """The pixels (x, y) the overlay's screen writes flip."""
    out = set()
    for a, v in ov.items():
        if hwaddr.SCREEN <= a < hwaddr.ATTR:
            d = v ^ get(a)
            if d:
                y = ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38)
                for k in range(8):
                    if (d >> (7 - k)) & 1:
                        out.add(((a & 31) * 8 + k, y))
    return out


def _ids(patch):
    """Graphic address -> image id, for the images that draw something."""
    d = getattr(patch, '_ids', None)
    if d is None:
        bl = {i for i in range(IDP + 1) if patch.state[BL + i]}
        d = patch._ids = {im[3]: im[2] for im in images() if im[3] is not None and im[2] not in bl}
    return d


def plot_keys(patch, kind, R):
    """The images a plot toggles, in the hook's order, blank ones and unknown graphics left out: [(id, y, x)]."""
    A, B, C, D, E, H, L = R[0], R[2], R[3], R[4], R[5], R[6], R[7]
    ids = _ids(patch)
    if kind == 'p':
        return [(IDP, D, E & 0x7C)]
    if kind == 's':
        i = ((A & 15) * 4 + (E & 3))
        return [(i, D, E & 0x7F)] if i not in blank_set(patch) else []
    keys = []
    old = ids.get(H << 8 | L)
    if old is not None:
        keys.append((old, B, C if kind == 'b' else C & 0x7F))
    if kind == 'b':
        if A < NB and IDB + A * 4 + (E & 3) not in blank_set(patch):
            keys.append((IDB + A * 4 + (E & 3), D, E))
    elif A < NT and IDT + A not in blank_set(patch):
        keys.append((IDT + A, D, E & 0x7F))
    return keys


def blank_set(patch):
    d = getattr(patch, '_blank', None)
    if d is None:
        d = patch._blank = {i for i in range(IDP + 1) if patch.state[BL + i]}
    return d


def image_kind(i):
    return 's' if i < IDB else 'b' if i < IDT else 't' if i < IDP else 'p'


def image_pixels(patch, get, key):
    """The play-area pixels of an image that has no sprite (past the 104): from its graphic."""
    i, y, x = key
    im = next(m for m in images() if m[2] == i)
    kind, w, h = im[0], im[4], im[5]
    X = xpos(kind, x)
    out = set()
    if X is None:
        return out
    for r in range(h):
        for b in range(w):
            v = 0xBD if kind == 'p' else get(im[3] + r * w + b)
            for k in range(8):
                if v >> (7 - k) & 1 and CLIP[0] <= X + b * 8 + k <= CLIP[1] and CLIP[2] <= y + r <= CLIP[3]:
                    out.add((X + b * 8 + k, y + r))
    return out


def palette_of(kind):
    return {'s': 0, 'b': 1, 't': 2, 'p': 3}[kind]


class Model:
    """What the sprites should be, by the XOR rule, written apart from the hooks."""

    def __init__(self):
        self.on = set()
        self.pixels = {}

    def toggle(self, key):
        if key in self.on:
            self.on.discard(key)
            return False
        self.on.add(key)
        return True

    def clear(self):
        self.on.clear()
        self.pixels.clear()


def event(patch, kind, get, R, ns, model, alt, psite, Sim, sel=0):
    """Run one hook event from the same state. kind: s b t p (plots), c (clears), k (tick), i (interrupt).
    Returns (failures, pixels compared)."""
    sp0 = R[12] if kind != 'i' else (R[12] + 2) & 0xFFFF       # an interrupt: the site is after the handler's PUSH AF
    incoming = dict(ns.nr)
    ret = get(sp0) | get(sp0 + 1) << 8
    f = []
    o = _O(get)
    ons = _NullNs()
    so = _machine(Sim, o, list(R), ons, 'o', sel)
    ns.events = []
    p = _P(get, alt, psite, ns)
    Rp = list(R)
    if kind == 't':
        Rp[24] = patch.syms['e_t']
    sp_ = _machine(Sim, p, Rp, ns, 'p', sel)
    low = [sp0]
    ivals = (R[8], R[9], R[10], R[11], R[14])

    def watch(r):
        if (sp0 - r[12]) & 0xFFFF < 0x8000 and (sp0 - r[12]) & 0xFFFF > (sp0 - low[0]) & 0xFFFF:  # not-address: size, mask or offset
            low[0] = r[12]
        if kind != 'i' and (r[8], r[9], r[10], r[11], r[14]) != ivals:
            low.append('IX, IY or I changed in a hook')

    if kind in ('c', 'k'):
        back = BACK[R[24]]

        def stop(r):
            return r[24] == back
    elif kind == 'i':
        def stop(r):
            return r[24] == ret and r[12] == (sp0 + 2) & 0xFFFF
    else:
        def stop(r):
            return r[24] == ret and r[12] == (sp0 + 2) & 0xFFFF

    if not _run(so, stop, limit=40000):  # not-address: size, mask or offset
        return ['original did not return'], 0
    try:
        if not _run(sp_, stop, watch):
            return ['patched did not return'], 0
    except Exception as e:  # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], 0
    ro, rp = so.registers, sp_.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if p.romw != o.romw or p.pagew:
        f.append(('patched code wrote ROM or a pattern page that the original did not', o.romw, p.romw, p.pagew))
    if len(low) > 1:
        f.append((low[1],))
    if (sp0 - low[0]) & 0xFFFF > 64 + (28 if kind == 'i' else 0):
        f.append(('hook stack too deep', (sp0 - low[0]) & 0xFFFF))
    other = [e for e in ns.events if e[0] == 'in']
    if kind != 'i':
        other += [e for e in ns.events if e[0] == 'out']
    if other:
        f.append(('port access other than the sprite ports', other[:3]))
    if kind == 'i':
        sink = (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA)
        po = [e for e in ons.outs if e[0] not in sink]
        pp = [(e[1], e[2]) for e in ns.events if e[0] == 'out']
        if po != pp:
            f.append(('the handler\'s port writes differ', po[:3], pp[:3]))
    if any(ns.nr[k] != incoming[k] for k in (0x55, 0x56, 0x07)):
        f.append(('slots or speed not restored', ns.nr[0x55], ns.nr[0x56], ns.nr[0x07]))
    regs_ok = {0x07, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x55, 0x56}
    if any(e[1] not in regs_ok for e in ns.events if e[0] == 'nr'):
        f.append(('NEXTREG outside the hook set',))
    if kind == 'i' and sp_.hook_clock.sel != so.hook_clock.sel:
        f.append(('NextReg selection changed in the handler', so.hook_clock.sel, sp_.hook_clock.sel))
    keys = set(o.ov) | set(p.ov)
    ignore = {s[0] + k for s in patch.sites for k in range(len(s[2]))}
    attr = range(hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE)
    md = [a for a in keys if not 0 < (ro[12] - a) & 0xFFFF <= 64 + (28 if kind == 'i' else 0) and a not in ignore
          and not (kind == 'p' and a in attr) and o[a] != _pv(p, a, get)]
    if md:
        f.append(('memory differs', len(md), sorted(md)[:4], [(o[a], _pv(p, a, get)) for a in sorted(md)[:4]]))
    if kind in ('c', 'k'):
        if kind == 'c':
            model.clear()
            if ns.on_entries() or any(a[3] & 0x80 for a in ns.attr):
                f.append(('sprite left on after a clear',))
        elif any(ns.attr[s][3] & 0x80 for i in range(N) if ns.state[ES + i] == 0 for s in entry_sprites(i)):
            f.append(('sprite of a free entry left on after the tick',))
        return f, 0
    if kind == 'i':
        return f, 0
    npx = 0
    want = {q for q in _screen_xor(o.ov, get) if CLIP[2] <= q[1] <= CLIP[3]}
    if kind in ('s', 't') and R[5] & 0x7C == 0x7C:
        # the last column: the original's second byte wraps to column 0, 8 lines down; a sprite does not show it
        want -= {q for q in want if q[0] < 8}
    got, pal = set(), set()
    px = model.pixels
    ks = plot_keys(patch, kind, R)
    for key in ks:
        if model.toggle(key):
            px[key] = None
        else:
            got ^= (px.pop(key, None) or (set(), set()))[0]
    have = ns.on_entries()
    inv = {v: i for i, v in have.items()}
    for key in set(ks):
        if key in model.on:
            if key in inv:
                if px.get(key) is None:
                    px[key] = ns.entry_pixels(inv[key]) if inv[key] < N_SHOWN else (image_pixels(patch, get, key), None)
                got ^= px[key][0]
                if px[key][1] and px[key][1] != {palette_of(image_kind(key[0]))}:
                    f.append(('sprite colour is not its type\'s', key, px[key][1]))
            else:
                f.append(('an image on in the model has no entry', key))
    npx = len(want)
    if got != want:
        f.append(('sprite change differs from the original XOR', len(got ^ want), sorted(got ^ want)[:3], ks))
    if ns.state[V_OVF]:
        f.append(('the image table was full',))
    if set(have.values()) != model.on:
        f.append(('images differ from the model', sorted(set(have.values()) ^ model.on)[:3]))
    return f, npx


def _pv(p, a, get):
    v = p.ov.get(a)
    return get(a) if v is None else v


# ---- replay ------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, shot=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare.
    Each tick: the screen with every sprite image XORed in is what the scenery routines left (the game's own ULA writes)
    -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    Sim = _rw()
    ns = None
    model = Model()
    states = []
    st = {'frame': 0}
    psite = {}
    hits = collections.Counter()
    pcs = set(KIND_OF) | set(ENTRY) | set(INTERIORS) | {A_TILE}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        nonlocal ns
        R, M = sim.registers, sim.memory
        if ns is None:
            patch.tables(M.__getitem__)
            patch._ids = patch._blank = None
            for a, old, new in patch.sites:
                for k, v in enumerate(new):
                    psite[a + k] = v
            ns = NextState(patch)
        hits[pc] += 1
        if pc in INTERIORS or pc == A_IRQX:
            return
        get = M.__getitem__
        if pc == A_IRQ:
            c['interrupts'] += 1
            return
        if pc == A_TILE:
            ret = M[R[12]] | M[R[12] + 1] << 8
            if ret - 3 not in TILE_FIG:
                c['tile: scenery caller %d' % (ret - 3)] += 1
                return
            kind = 't'
            c['tile: figure caller %d' % (ret - 3)] += 1
        else:
            kind = KIND_OF[pc]
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, list(R), bytes(M[a] for a in range(65536)), ns.copy(), set(model.on), dict(model.pixels)))
        fl, npx = event(patch, kind, get, list(R), ns, model, alt, psite, Sim)
        c[kind] += 1
        c['sprite pixels compared'] += npx
        vis = sum(1 for s in range(128) if ns.attr[s][3] & 0x80)
        c['most sprites'] = max(c['most sprites'], vis)
        c['most images'] = max(c['most images'], len(model.on))
        c['table full'] = max(c['table full'], ns.state[V_OVF])
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())
        if kind == 'k':
            c['ticks'] += 1
            if shot:
                shot(st['frame'], M, ns, model)

    def wrapped(pc, sim):
        st['frame'] = c['ticks']
        on_pc(pc, sim)

    fc, err = RZ.trace(rzx_path, pcs, wrapped, stop=stop)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a in INTERIORS:
        # the replay may stop between an entry and its next instruction: one short is not a jump in
        if hits[a] > hits[SEQUELS[a]] + 1:
            c['jump into a patched instruction (%d)!' % a] += 1
    c['frames'] = fc
    c['hooks never run'] = sum(1 for k in 'sbtpck' if not c[k])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit tests ---------------------------------------------------------------------------------------------------

def _restore(state, q=None):
    kind, R, mem, ns, on, pix = state
    n2 = ns.copy()
    if q is not None:
        n2.patch = q
    m = Model()
    m.on, m.pixels = set(on), dict(pix)
    return kind, list(R), bytearray(mem), n2, m


def unit_tests(patch, states, neg=None):
    """states from verify(collect=n). neg: list of (name, broken patch)."""
    c = collections.Counter()
    alt = _alt(patch)
    Sim = _rw()
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    def one(kind, R, mem, ns, m, pt=patch, a=None, ps=None, sel=0):
        return event(pt, kind, mem.__getitem__, R, ns, m, a or alt, ps or psite, Sim, sel)

    def clean(ns, m):
        ns.state[ES:ES + N] = bytes(N)
        ns.state[V_OVF] = 0
        for s in range(128):
            ns.attr[s][3] = 0
        m.clear()

    by = collections.defaultdict(list)
    for s in states:
        by[s[0]].append(s)
    big_old = G_B                                    # the first big image is blank: "no old image"
    for kind, frames, xs in (('s', range(16), (0, 1, 2, 3, 40, 124, 127, 128, 255)),
                             ('b', range(NB), (0, 1, 2, 3, 60, 120, 121, 124, 127, 128, 150, 169, 170, 247, 248, 251, 252, 255)),
                             ('t', list(range(0, NT, 3)) + [NT - 1], (0, 40, 120, 124, 128, 255)),
                             ('p', (0,), (0, 1, 3, 4, 100, 124, 127, 128, 255))):
        if not by[kind]:
            continue
        for fr in frames:
            for x in xs:
                for y in (30, 40, 176, 190):
                    k, R, mem, ns, m = _restore(by[kind][0])
                    clean(ns, m)
                    R[0], R[4], R[5] = fr, y, x
                    if kind in ('b', 't'):
                        R[2], R[3], R[6], R[7] = y, x, big_old >> 8, big_old & 255
                    fl, npx = one(kind, R, mem, ns, m)
                    c['%s image x position cases %s' % (kind, 'ok' if not fl else 'FAIL!')] += 1
                    if fl and c['  fail example'] < 4:
                        c['  fail example'] += 1
                        c['  %s frame %d x %d y %d %s' % (kind, fr, x, y, str(fl[:2])[:220])] += 1
    # a move: the old image off and the new one on, in each big and tile case
    for kind in ('b', 't'):
        for n_ in by[kind][:3]:
            k, R, mem, ns, m = _restore(n_)
            fl, _ = one(k, R, mem, ns, m)
            c['recorded %s plot %s' % (kind, 'ok' if not fl else 'FAIL!')] += 1
    # the table full: the 129th image shows nothing and breaks nothing
    if by['s']:
        k, R, mem, ns, m = _restore(by['s'][0])
        clean(ns, m)
        for i in range(N):
            ns.state[ES + i] = 2
            ns.state[EX + i] = 200
            ns.state[EY + i] = i
            ns.state[GL + i] = 0x01
            ns.state[GH + i] = 0x00
        before = [list(a) for a in ns.attr]
        R[0], R[4], R[5] = 4, 100, 40
        fl, _ = one('s', R, mem, ns, m)
        rest = [x for x in fl if not str(x[0]).startswith(('images differ', 'sprite change', 'the image table', 'an image on'))]
        ok = not rest and ns.state[V_OVF] == 1 and [list(a) for a in ns.attr] == before
        c['table full %s' % ('ok' if ok else 'FAIL!')] += 1
        # images past the 104 shown keep the XOR count and show nothing
        k, R, mem, ns, m = _restore(by['s'][0])
        clean(ns, m)
        for i in range(N_BIG, N_SHOWN):
            ns.state[ES + i] = 2
            ns.state[EX + i] = 200
            ns.state[EY + i] = i
            ns.state[GL + i] = 0x01
            ns.state[GH + i] = 0x00
            m.on.add((1, i, 200))
        R[0], R[4], R[5] = 4, 100, 40
        fl, _ = one('s', R, mem, ns, m)
        ok = not fl and any(ns.state[ES + i] == 2 for i in range(N_SHOWN, N)) and not any(ns.attr[s][3] & 0x80 for s in range(128))
        c['past the sprites %s' % ('ok' if ok else 'FAIL!')] += 1
    # a clear with images showing
    if by['c'] and by['s']:
        k, R, mem, ns, m = _restore(by['s'][0])
        clean(ns, m)
        R[0], R[4], R[5] = 4, 100, 40
        one('s', R, mem, ns, m)
        k, R, mem2, _, _ = _restore(by['c'][0])
        fl, _ = one('c', R, mem2, ns, m)
        c['clear with images %s' % ('ok' if not fl else 'FAIL!')] += 1
    # the interrupt handler, outside a hook and inside one (28 MHz, the state page in slot 6, a NextReg selected)
    for kind in ('k', 's'):
        if not by[kind]:
            continue
        for inside in (False, True):
            k, R, mem, ns, m = _restore(by[kind][0])
            sp = (R[12] - 2) & 0xFFFF
            mem[sp], mem[sp + 1] = R[24] & 255, R[24] >> 8
            R[12], R[24], R[26] = sp, A_IRQ, 0
            sel = 0x34
            if inside:
                ns.nr[7], ns.nr[0x56] = 3, STATE_PAGE
                ns.state[V_ACTIVE], ns.state[V_SPEED] = 1, 0
            fl, _ = one('i', R, mem, ns, m, sel=sel)
            c['interrupt %s: %s' % ('inside a hook' if inside else 'outside', 'ok' if not fl else 'FAIL!')] += 1
            if fl and c['  irq example'] < 2:
                c['  irq example'] += 1
                c['  irq %s' % str(fl[:2])[:220]] += 1
    for name, q in (neg or []):
        if getattr(q, 'real_only', False):
            continue
        hit = False
        qa = _alt(q)
        qs = {a + k: v for a, old, new in q.sites for k, v in enumerate(new)}
        for s in states:
            k, R, mem, ns, m = _restore(s, q)
            ns.state[:] = q.state
            ns.pat[24 * 256:56 * 256] = q.pages[PAT_S]
            fl, _ = one(k, R, mem, ns, m, q, qa, qs)
            if fl:
                hit = True
                break
        c['negative %s: %s' % (name, 'detected' if hit else 'NOT DETECTED!')] += 1
    return c


def _rom_patch(patch, off, new):
    q = copy.copy(patch)
    q.state, q.pages = patch.state, patch.pages
    code = bytearray(patch.rom_code)
    code[off:off + len(new)] = new
    q.rom_code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def negative_patches(patch):
    """Broken builds. Each must be detected on the captured states and on the real recording."""
    out = []
    code = patch.rom_code
    s = patch.syms

    def frozen(q):
        q.tables = lambda peek_: None
        return q
    q = frozen(copy.copy(patch))
    q.pages = {}
    for pg, d in patch.pages.items():
        b = bytearray(len(d))
        for r in range(len(d) // 8):
            row = int.from_bytes(d[8 * r:8 * r + 8], 'big')
            b[8 * r:8 * r + 8] = (row >> 4).to_bytes(8, 'big')
        q.pages[pg] = bytes(b)
    q._ids = q._blank = None
    out.append(('patterns shifted one pixel', q))
    k = code.index(b'\xcc', s['e_s'] - ROM_ORG)             # CALL Z,tog in the small hook
    out.append(('small hook draws nothing', frozen(_rom_patch(patch, k, bytes(3)))))
    k = code.index(bytes([0xC6, 0x20]), s['e_s'] - ROM_ORG)  # ADD A,32 on the y
    out.append(('y one line off', frozen(_rom_patch(patch, k, bytes([0xC6, 0x21])))))
    k = code.index(bytes([0xED, 0x91, 0x56, 0x00]))
    out.append(('slot 6 not restored', frozen(_rom_patch(patch, k, bytes(4)))))
    k = code.index(bytes([0xED, 0xB3]))
    out.append(('patterns never uploaded', frozen(_rom_patch(patch, k, bytes(2)))))
    k = code.index(bytes([0xED, 0x92, 0x07]), s['leave'] - ROM_ORG)        # NEXTREG 7,A: the game's clock back
    out.append(('28 MHz left on', frozen(_rom_patch(patch, k, bytes(3)))))
    k = code.index(bytes([0xCD]) + s['hide'].to_bytes(2, 'little'), s['e_tick'] - ROM_ORG)
    out.append(('tick leaves sprites on', frozen(_rom_patch(patch, k, bytes(3)))))
    k = code.index(bytes([0xCD]) + s['hide'].to_bytes(2, 'little'), s['clear'] - ROM_ORG)
    out.append(('clear leaves sprites on', frozen(_rom_patch(patch, k, bytes(3)))))
    k = code.index(bytes([0xCD]) + s['a2id'].to_bytes(2, 'little'), s['e_b'] - ROM_ORG)
    out.append(('big plotter ignores the old image', frozen(_rom_patch(patch, k, bytes(3)))))
    q = frozen(copy.copy(patch))
    q.sites = [x for x in patch.sites if x[0] != SHOT_PAINT]
    out.append(('a shot still paints its cell', q))
    return out


UNIT_ONLY = ('a shot still paints its cell',)    # broken builds only the unit cases can see: the replay leaves the attribute cells out


def negative_real(patch, rzx_path, stop=1500):
    """Each broken build through the whole verify on the real recording. -> [(name, number of failures)]."""
    out = []
    for name, q in negative_patches(patch):
        cc, _ = verify(q, rzx_path, stop=stop)
        out.append((name, sum(v for k, v in cc.items() if k.endswith('!'))))
    return out


# ---- boot check and the whole run ---------------------------------------------------------------------------------

def boot_check(nex, z80, patch=None):
    """Boot the .nex through the tail's restore, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF
    is the snapshot's own (patched sites included)."""
    bad = []
    for nexload in (False, True):
        bad += [(nexload,) + tuple(b) for b in enginekit.restored_boot_check(nex, z80, patch, nexload=nexload)]
    return bad


def auto(a, z80, name, out, say):
    from . import runchecks, z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (XOR plots for figures -> sprites; scenery, panel, text stay on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    states = []
    for r in list(a.rzx or []):
        cc, ex, st = verify(patch, r, stop=getattr(a, 'quick', None), collect=3)
        states += st
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames, ticks %d; small %d, big %d, tile %d, shot %d; clears %d; %d sprite pixels compared, '
            'interrupts %d, most images %d, most sprites %d, table full %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['k'], cc['s'], cc['b'], cc['t'], cc['p'], cc['c'],
                cc['sprite pixels compared'], cc['interrupts'], cc['most images'], cc['most sprites'], cc['table full'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            tile callers: %s' % ', '.join('%s %d' % (k[6:], v) for k, v in sorted(cc.items()) if k.startswith('tile:')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
    if states:
        u = unit_tests(patch, states, negative_patches(patch))
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %s -> %s' % (', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith(('negative', '  '))),
                                     'PASS' if not uf else 'FAIL %s' % uf))
        for k, v in u.items():
            if k.startswith('  '):
                say('            %s' % k.strip())
        nn = {k: v for k, v in u.items() if k.startswith('negative')}
        say('Negative  : %d of %d detected  %s' % (sum(1 for k in nn if k.endswith('detected')), len(nn),
                                                   [k for k in nn if not k.endswith('detected')]))
        ok = ok and all(k.endswith('detected') for k in nn)
        outcomes = {k.replace('negative ', '').replace(': detected', ''): k.endswith('detected') for k in nn}
    if a.rzx:
        nr = negative_real(patch, list(a.rzx)[0], stop=min(getattr(a, 'quick', None) or 2000, 2000))
        # the replay does not compare the attribute cells (the paints are removed by design), so a build that keeps one
        # shows only in the unit cases; it is counted there, not asked of the recording
        miss = [n for n, k in nr if not k and n not in UNIT_ONLY]
        ok = ok and not miss
        for n, k in nr:
            if n not in UNIT_ONLY:
                outcomes['real recording: %s' % n] = bool(k)
        say('Negative  : %s  real recording, %d of %d detected %s' % (os.path.basename(list(a.rzx)[0]), len(nr) - len(miss), len(nr), miss))
        for n, k in nr:
            say('            %s: %d failures' % (n, k))
    if a.rzx and states:
        runchecks.negatives(runchecks.RUN, outcomes)
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
