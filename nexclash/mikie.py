"""Mikie (Imagine, 1985, 48K) - engine 'mikie': the moving figures as hardware sprites over the unchanged screen.
Facts and design: games/mikie.md; hooks: asm/mikie_hooks.asm; the game's places: docs/sites/mikie.json ("register": true;
no game address stands in this module).

Both figure plotters run as they are, so every screen byte stays the original's. At each plotter's exit the figure is
shown as 2 x 2 16 x 16 4-bit sprites made from the figure itself: the build turns every graphic the plotters can use
into patterns once (make_pages): value 1 where the graphic has a pixel (ink), 2 inside its outline (paper: the graphic
filled from outside; owner rule 2026-12-21, "default shouldn't be see through"), 0 outside it (see-through). Each
object record has a slot (main table: 0-6; second table: 7-15) with its own palette offset, set at each plot to the ink
and the paper most of the figure's cells show. Box cells the plotter leaves undrawn (the figure behind a desk: the depth
table under the box) are sent see-through. Depth follows the plot order: each shown figure takes the next sprite group
above every other (the original draws the later figure over the earlier one). The erase hides its record's sprites,
the room reveal and the pixel-area wipe hide every sprite, and each plot sweeps slots not plotted for STALE ticks.
Stubs in the printer buffer, work in the stub bank's upper page at slot 0 with interrupts off, the pattern and count
pages at slot 1 inside the hooks; R is kept (the column code tests R bit 7).

The verifier replays the recording on the ORIGINAL game. At every hook site it runs the original and the patched code
from the same state to the same return point and compares registers (R included), memory and the sprite layer (pixel
colours through the sprite palette) with a model built from the original's live memory: the graphic, its filled
outline, the depth test of the column code, the cells' colours. The model's drawn cells are checked against the
original's own screen writes at every plot.
"""
import collections
import copy
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, sitetable

ENGINE = 'mikie'
T = sitetable.load(ENGINE)
S = T.site
EXIT1, EXIT2 = S('plotter.exit'), S('local.plotter2.exit')
ERASE, REVEAL, CLEAR = S('copier.entry'), S('screen.clear'), S('local.screen.wipe')
TICK = S('local.frame.tick')
FRAMES_T, SHIFTS_T, GBASE = S('local.frame.table'), S('local.shift.table'), S('local.graphic.base')
BOXXY, DPTR, DLEVEL, F2SHIFTS = S('local.box.xy'), S('local.depth.ptr'), S('local.depth.level'), S('local.figure2.shifts')
SHIFTLOOK = S('local.shift.lookup')
OVR, OVB = S('local.overlay.region'), S('local.overlay.buffer')
OVLEN = int.from_bytes(T.expected('local.overlay.swap')[7:9], 'little')    # the swap routine's LD BC operand
TITLE = T.expected('local.overlay.region')   # the region's first bytes while it holds the title code
STALE = 16                      # not-address: the hooks' STALE (ticks without a plot before a slot is hidden)
LASTF, SHOWN, GRP, OWNER, NEXTG = 0x1E10, 0x1E20, 0x1E30, 0x1E40, 0x1F12  # not-address: the hook page's tables (asm)
STUBS, SPSAVE = S('scratch.area'), S('local.sp.save')
TABLE1, TABLE2 = S('figure.table'), S('local.figure2.table')
RAM = hwaddr.BANK_SIZE
PAGE = 21                       # not-address: z80tonex.STUB_PAGE_HI (hook_page_data), slot 0 inside the hooks
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PBASE, CBASE, GCOPY = 24, 36, 39   # not-address: the first 8K pages of the patterns, the cell counts, the copies (asm)
NFRAMES, N2, NGRAPH = 40, 160, 164  # not-address: frame table words; first index of the second plotter's; graphics
NREC1, STRIDE1, NREC2, STRIDE2, SLOT2 = 7, 11, 9, 8, 7     # not-address: record counts, sizes, first slot of table 2
NSLOT, NGRP = 16, 32            # not-address
COLOURS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
CMP = hooklib.CMP_R             # every register, R included (A1: exec.game_reads_r true), not T / MEMPTR
# addr: (stub symbol, kind, displaced bytes, return point offset)
SITES = {EXIT1: ('s_plot', 'plot', 4, 4), EXIT2: ('s_plot2', 'plot2', 4, 4), ERASE: ('s_erase', 'erase', 3, 3),
         REVEAL: ('s_reveal', 'reveal', 4, 4), CLEAR: ('s_clear', 'clear', 3, 3)}
INTERIORS = tuple(a + k for a, v in SITES.items() for k in range(1, v[2]))
STACK_SLACK = 64                # not-address: stack bytes below the final SP a hook may leave different
LIMIT = 2000000                 # not-address: instructions of one hooked call
PAGE8K = 8192                   # not-address
WORK = 0x1600                   # not-address: the hook page's work areas start here (asm KEYS)
PACE_MIN = 0.95                 # not-address: the owner's pace minimum
OUTX = 2                        # not-address: pattern pixels left of the graphic (room for the 1-pixel outline; one
                                # 4-bit pattern byte, so the hooks' per-column upload stays byte-wise; asm OUTX)


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_mikie(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


def _w(get, a):
    return get(a & 0xFFFF) | get((a + 1) & 0xFFFF) << 8


# ---- the figures: graphics, filled outlines, patterns ------------------------------------------------------------------

def graphic(get, n):
    """Graphic index n -> 32 rows of 3 bytes, as the plotter draws them (main plotter: frame n // 4, shift n % 4; its
    byte column k of row j at graphic base + 32 (k + 1) + j; second plotter: shift n - N2, the zig-zag order)."""
    if n < N2:
        f, s = divmod(n, 4)
        gb = (_w(get, FRAMES_T + 2 * f) + _w(get, SHIFTS_T + 2 * s)) & 0xFFFF
        return [[get((gb + 32 * (k + 1) + j) & 0xFFFF) for k in range(3)] for j in range(32)]
    g = _w(get, F2SHIFTS + 2 * (n - N2))
    rows = []
    for st in range(16):
        b = [get((g + 6 * st + i) & 0xFFFF) for i in range(6)]
        rows += [[b[0], b[1], b[2]], [b[5], b[4], b[3]]]
    return rows


def source(get, n):
    """-> the address of graphic n's first source byte (the 96 bytes the plotter reads, in memory order)."""
    if n < N2:
        f, s = divmod(n, 4)
        return (_w(get, FRAMES_T + 2 * f) + _w(get, SHIFTS_T + 2 * s) + 32) & 0xFFFF
    return _w(get, F2SHIFTS + 2 * (n - N2))


def raw(get, n):
    a = source(get, n)
    return bytes(get((a + i) & 0xFFFF) for i in range(96))


def copy_of(pages, n):
    """The build's copy of graphic n (the hooks compare it with the live graphic before showing a sprite)."""
    return pages[GCOPY + n // 64][(n % 64) * 128:(n % 64) * 128 + 96]


def in_game(ram, base=RAM):
    """The memory image (bytes from address `base`) with the overlay as the game has it: the snapshot is in the title
    state (the region holds the title code, the buffer the graphics), so the two areas are swapped."""
    g = bytearray(ram)
    r, b = OVR - base, OVB - base
    g[r:r + OVLEN], g[b:b + OVLEN] = ram[b:b + OVLEN], ram[r:r + OVLEN]
    return g


def is_title_state(get):
    return bytes(get(OVR + i) for i in range(len(TITLE))) == TITLE


def values(rows, see_through=False):
    """-> 32 rows of 24 pixel values: 1 the graphic's pixel (ink), 2 inside its outline (paper: not reached by a fill
    from the box's edge over empty pixels, 4-connected), 0 outside. see_through: a broken build's (inside left 0)."""
    ink = [[rows[j][x >> 3] >> (7 - (x & 7)) & 1 for x in range(24)] for j in range(32)]
    out = [[False] * 24 for _ in range(32)]
    todo = [(j, x) for j in range(32) for x in (0, 23)] + [(j, x) for x in range(24) for j in (0, 31)]
    while todo:
        j, x = todo.pop()
        if 0 <= j < 32 and 0 <= x < 24 and not out[j][x] and not ink[j][x]:
            out[j][x] = True
            todo += [(j + 1, x), (j - 1, x), (j, x + 1), (j, x - 1)]
    return [[1 if ink[j][x] else 0 if out[j][x] or see_through else 2 for x in range(24)] for j in range(32)]


def pcol(xp):
    """The graphic's byte column whose drawn test a pattern pixel column follows (the hooks' masked upload: pattern bytes
    0-4 column 0, 5-8 column 1, 9-13 column 2; the outline pixels left and right of the box take the edge column's)."""
    return 0 if xp < 10 else 1 if xp < 18 else 2


def grid(v, outline=True):
    """Graphic-aligned values (values()) -> 32 rows of 32 pattern pixel values: the graphic OUTX pixels right, and with
    outline the 1-pixel paper surround round the solid figure (nexclash/figoutline: Mikie draws no mask of its own, so the
    surround comes from the figure's shape). Rows above 0 and below 31 lie outside the 2 x 2 sprites and are not drawn."""
    g = [[0] * 32 for _ in range(32)]
    solid = set()
    for j in range(32):
        for x in range(24):
            if v[j][x]:
                g[j][x + OUTX] = v[j][x]
                solid.add((x + OUTX, j))
    if outline:
        for x, j in figoutline.outline(solid):
            if 0 <= j < 32 and 0 <= x < 32:
                g[j][x] = 2
    return g


def patterns(v):
    """Pattern pixel values (grid()) -> the 4 patterns (512 bytes: top left, top right, bottom left, bottom right)."""
    out = bytearray()
    px = lambda j, x: v[j][x]
    for e in range(4):
        for r in range(16):
            j = (e >> 1) * 16 + r
            for i in range(8):
                x = (e & 1) * 16 + 2 * i
                out.append(px(j, x) << 4 | px(j, x + 1))
    return bytes(out)


def counts(v):
    """Pixel values -> 128 bytes: at a x 16 + 5 k + r, the outline's pixels of byte column k in cell row r for a figure
    whose first row is at a (0-7) in its cell; at 15, 1 if the graphic has a pixel."""
    out = bytearray(128)
    for a in range(8):
        for k in range(3):
            for j in range(32):
                out[a * 16 + 5 * k + ((a + j) >> 3)] += sum(1 for x in range(8 * k, 8 * k + 8) if v[j][x])
    out[15] = 1 if any(any(r) for r in v) else 0      # the hooks' flag: the graphic has a pixel (their fast colour rule)
    return bytes(out)


def make_pages(get, see_through=False, outline=False):
    """Every graphic the plotters can use -> {8K page: bytes}: patterns (16 graphics a page), cell counts and the
    graphic's 96 source bytes (64 a page). get: the memory as the game has it (in_game)."""
    pages = collections.defaultdict(lambda: bytearray(PAGE8K))
    for n in range(NGRAPH):
        v = values(graphic(get, n), see_through)
        p = pages[PBASE + n // 16]
        p[(n % 16) * 512:(n % 16) * 512 + 512] = patterns(grid(v, outline and not see_through))
        q = pages[CBASE + n // 64]
        q[(n % 64) * 128:(n % 64) * 128 + 128] = counts(v)
        g = pages[GCOPY + n // 64]
        g[(n % 64) * 128:(n % 64) * 128 + 96] = raw(get, n)
    return {k: bytes(b) for k, b in pages.items()}


class Patch:
    name = 'Mikie: the figures -> solid hardware sprites over the unchanged screen (printer-buffer stubs, hook page at slot 0)'

    def __init__(self, prof=None, see_through=False, outline=False):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_code = bytes.fromhex(h['stubs'])
        self.page_code = bytes.fromhex(h['page'])
        if self.syms['code_end'] > WORK or len(self.page_code) > PAGE8K:
            raise ValueError('hook page code reaches its work areas')
        if len(self.stub_code) > len(T.expected('scratch.area')):
            raise ValueError('stubs longer than the scratch area of the sites table')
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.stub_extra[-15:] != bytes(COLOURS):
            raise ValueError("the hooks' colour table is not COLOURS")
        self.setup_call = SETUP_ORG
        self.hook_page_data = self.page_code + bytes(PAGE8K - len(self.page_code))
        self.uses_printer_buffer = True         # the stubs live there
        self.keep_printer_buffer = True         # NEXLOAD clears 0x5B00-0x5BFF; the stub puts the snapshot's bytes back
        self.tail_addr = None
        self.see_through = see_through
        self.outline = outline                  # the figure outline: OFF (owner 2026-12-21: black figures on coloured paper
                                                # already contrast); the NXC option 'Figure outlines' is the build with it
        jp = lambda t, n: b'\xC3' + t.to_bytes(2, 'little') + bytes(n - 3)
        self.sites = [(a, T.expected(_name(a))[:n], jp(self.syms[sym], n)) for a, (sym, kind, n, r) in SITES.items()]
        self.sites.append((STUBS, T.expected('scratch.area')[:len(self.stub_code)], self.stub_code))
        self.pages = None
        self.extra_banks = {}

    def set_pages(self, pages):
        self.pages = pages
        lo, hi = min(pages) // 2, max(pages) // 2
        self.extra_banks = {b: pages.get(2 * b, bytes(PAGE8K)) + pages.get(2 * b + 1, bytes(PAGE8K)) for b in range(lo, hi + 1)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Mikie patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Mikie dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if not is_title_state(lambda a: ram[a - RAM]):
            raise ValueError('the overlay region does not hold the title code: not the title-state dump')
        self.dump_ram = bytes(ram)
        game = in_game(ram)
        self.game_overlay = bytes(game[OVR - RAM:OVR - RAM + OVLEN])
        self.set_pages(make_pages(lambda a: game[a - RAM], self.see_through, self.outline))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected bytes at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def _name(addr):
    return {EXIT1: 'plotter.exit', EXIT2: 'local.plotter2.exit', ERASE: 'copier.entry', REVEAL: 'screen.clear',
            CLEAR: 'local.screen.wipe'}[addr]


def build(z80, out, name, say=print, patch=None):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = patch or Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


OUTLINE_MENU = 'Figure outlines'    # the NXC option (off on every menu): the build with the 1-pixel paper outline
OUTLINE_WHAT = 'a 1-pixel paper-colour outline round each figure (nexclash/figoutline, from the shape); off by default'


def no_outline(z80, out, name, say=print):
    """The NXC option 'Figure outlines' (OFF by default, owner 2026-12-21): the same hooks and layout, the patterns made
    with the 1-pixel paper surround (nexclash/figoutline.outline). -> boot check passed."""
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    q = Patch(outline=True)
    f = os.path.join(out, name + '_outline.nex')
    conv = zt.convert(z80, f, None, True, quiet=True, patch=q, keep_printer_buffer=True)
    bad = check(f, z80, q, (conv[1], conv[1] + len(conv[2])))
    say('Outline   : %s  %s  boot %s (NXC option: %s, off)' % (os.path.basename(f), hashlib.md5(open(f, 'rb').read()).hexdigest(),
                                                               'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], OUTLINE_MENU))
    return not bad


# ---- machines for one hook event ----------------------------------------------------------------------------------------

class _O:
    """The original: an overlay over the live memory; writes below 0x4000 counted and dropped."""

    def __init__(s, get):
        s.get, s.ov, s.romw = get, {}, 0

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < hwaddr.SCREEN:
            s.romw += 1
        else:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: the patched sites and stubs; slot 0 = the hook page while NR 0x50 selects it, slot 1 = the
    build's pattern or count page while NR 0x51 selects one."""

    def __init__(s, get, psite, nm, page, pages):
        _O.__init__(s, get)
        s.psite, s.nm, s.page, s.pages = psite, nm, page, pages

    def __getitem__(s, a):
        if a < 0x2000 and s.nm.nr.get(hwaddr.NR_MMU0) == PAGE:
            return s.page[a]
        if 0x2000 <= a < hwaddr.SCREEN:
            pg = s.nm.nr.get(hwaddr.NR_MMU0 + 1, 0xFF)
            if pg != 0xFF:
                return s.pages.get(pg, bytes(PAGE8K))[a - 0x2000]
        v = s.ov.get(a)
        if v is not None:
            return v
        v = s.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < 0x2000 and s.nm.nr.get(hwaddr.NR_MMU0) == PAGE:
            s.page[a] = v
        else:
            _O.__setitem__(s, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class NextModelPal(hooklib.NextModel):
    """hooklib.NextModel with the first sprite palette (NR 0x40 index, NR 0x41 RRRGGGBB, NR 0x43 bits 6-4 = 010 selects
    it, bit 7 = 0 auto-increment). Before any write an entry holds its own index (the Next's start-up palette)."""

    def __init__(self, *a, **k):
        self.palette = list(range(256))
        self.pal_i = 0
        hooklib.NextModel.__init__(self, *a, **k)

    def nextreg(self, reg, v):
        if reg == 0x40:
            self.pal_i = v
        elif reg == 0x41:
            if self.nr.get(0x43, 0) & 0x70 == 0x20:
                self.palette[self.pal_i] = v
            if not self.nr.get(0x43, 0) & 0x80:
                self.pal_i = (self.pal_i + 1) & 255
        hooklib.NextModel.nextreg(self, reg, v)


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def _nm():
    from skoolkit.simulator import Simulator
    nm = NextModelPal(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[hwaddr.NR_MMU0] = 0xFF
    nm.nr[hwaddr.NR_MMU0 + 1] = 0xFF
    return nm


def _bind(nm, sim):
    from .z80n import install
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[25]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, limit=LIMIT):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def setup_machine(patch):
    """The Next model and the hook page as the setup leaves them (the setup run once)."""
    from skoolkit.simulator import Simulator
    nm = _nm()
    mem = bytearray(65536)
    mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    sp = 0xFFF0                 # not-address: the verifier's own stack for the setup run
    sim = Simulator(mem, {'SP': sp, 'PC': SETUP_ORG})
    mem[sp], mem[sp + 1] = 0xFE, 0xFF
    _bind(nm, sim)
    _run(sim, 0xFFFE, 200000)   # not-address: the return word pushed above
    nm.set_speed(0)
    return nm, bytearray(patch.hook_page_data)


def psites(patch):
    return {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}


# ---- the model: what the hook must show -------------------------------------------------------------------------------

def _find(base, n, stride, rec, first):
    for k in range(n):
        if base + k * stride == rec:
            return first + k
    return None


def ink_index(a):
    """Attribute -> sprite palette index of its ink (1-7, 8 = black, 9-15 bright)."""
    return (a & 7 | a >> 3 & 8) if a & 7 else 8


def paper_index(a):
    """Attribute -> sprite palette index of its paper (1-7, 8 = black, 9-15 bright)."""
    return (a >> 3 & 7 | a >> 3 & 8) if a >> 3 & 7 else 8


def screen_addr(row, col):
    return hwaddr.SCREEN | (row & 0xC0) << 5 | (row & 7) << 8 | (row & 0x38) << 2 | col


def vis_main(get, col0, row0, r7):
    """The column code's test, cell by cell of the box: a box cell is drawn when its depth byte is >= the figure's level,
    except an equal byte while R bit 7 is set in the first four steps of a box column. -> 32 rows: bit k = byte column k."""
    level = (21 - get(DLEVEL + 1)) & 255
    de0 = _w(get, DPTR + 1)
    bx, by = get(BOXXY) >> 3, get(BOXXY + 1)
    vis = [0] * 32
    for c in range(3):
        k = bx + c - col0
        if not 0 <= k < 3:
            continue
        d, rb = by & 7, 0
        for step in range(5):
            ln = 8 - d if step == 0 else d if step == 4 else 8
            t = get((de0 + 24 * c + step) & 0xFFFF)
            if t >= level and not (t == level and step < 4 and r7):
                for q in range(ln):
                    j = (by - row0 + rb + q) & 255
                    if j < 32:
                        vis[j] |= 1 << k
            rb += ln
    return vis


def figure(get, kind, rec, r7):
    """-> (graphic index, first byte column, first row, rows drawn) of the plot just made, or (None, why)."""
    if kind == 'plot':
        x, y, f = get(rec + 1), get(rec + 2), get(rec + 5)
        if f >= NFRAMES:
            return None, 'frame beyond the table'
        if _w(get, SHIFTLOOK + 1) != SHIFTS_T:
            return None, 'the plotter\'s second mode (another window of the graphic)'
        gb = (_w(get, FRAMES_T + 2 * f) + _w(get, SHIFTS_T + (x & 6))) & 0xFFFF
        if gb != _w(get, GBASE):
            return None, 'graphic not the table\'s'
        return 4 * f + (x & 6) // 2, x >> 3, y, vis_main(get, x >> 3, y, r7)
    x = get(rec + 1)
    if _w(get, F2SHIFTS + (x & 6)) != _w(get, rec + 5):
        return None, 'graphic not the table\'s'
    a = _w(get, rec + 3)
    row = (a >> 8 & 7) | (a >> 2 & 0x38) | (a >> 5 & 0xC0)
    return N2 + (x & 6) // 2, a & 31, row, [7] * 32


def colours(get, v, col0, row0, vis):
    """The ink and the paper most of the figure's drawn cells show, each cell weighted by the outline's pixels of its
    column in that cell row (counts()); ties: the lower index. -> (ink, paper), 0 = no drawn cell."""
    a = row0 & 7
    cnt = counts(v)
    cellv = [0] * 5
    for j in range(32):
        cellv[(a + j) >> 3] |= vis[j]
    ink, pap = collections.Counter(), collections.Counter()
    for k in range(3):
        for r in range(5):
            w = cnt[a * 16 + 5 * k + r]
            cr, cc = (row0 >> 3) + r, col0 + k
            if not w or not cellv[r] >> k & 1 or cr >= 24 or cc >= 32:
                continue
            at = get(hwaddr.ATTR + 32 * cr + cc)
            ink[ink_index(at)] += w
            pap[paper_index(at)] += w
    best = lambda c: min(c, key=lambda i: (-c[i], i)) if c else 0
    return best(ink), best(pap)


def model(v, col0, row0, vis, ink, pap, outline=False):
    """-> {(x, y): RRRGGGBB} of the figure's drawn pixels: ink on the graphic's pixels, paper inside its outline and on
    the 1-pixel surround (grid()); a pixel shows when its byte column (pcol) is drawn in its row."""
    out = {}
    if not ink:
        return out
    g = grid(v, outline)
    x0, y0 = 32 + 8 * col0 - OUTX, 32 + row0
    rgb = {1: COLOURS[ink - 1], 2: COLOURS[pap - 1]}
    for j in range(32):
        for xp in range(32):
            q = g[j][xp]
            if q and vis[j] >> pcol(xp) & 1:
                out[(x0 + xp, y0 + j)] = rgb[q]
    return out


def slot_sprites(nm, s):
    """The shown sprites of slot s: palette offset s (attribute 2 bits 7-4), visible."""
    return [n for n in range(128) if nm.attrs[n][3] & 0x80 and nm.attrs[n][2] >> 4 == s]


def shown(nm, s):
    return bool(slot_sprites(nm, s))


def any_shown(nm):
    return any(a[3] & 0x80 for a in nm.attrs)


def order(nm):
    """Shown slots back to front (by their highest sprite number)."""
    top = {}
    for n in range(128):
        a = nm.attrs[n]
        if a[3] & 0x80:
            top[a[2] >> 4] = n
    return sorted(top, key=top.get)


def sprite_rgb(nm, sprites, ink_only=False):
    out = {}
    for n in sprites:
        a = nm.attrs[n]
        x = a[0] + (a[2] & 1) * 256
        y = a[1] + (a[4] & 1) * 256
        base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
        for j in range(16):
            for k in range(16):
                q = nm.pattern[base + j * 8 + k // 2]
                q = q >> 4 if k % 2 == 0 else q & 15
                if q and (q == 1 or not ink_only):
                    out[(x + k, y + j)] = nm.palette[(a[2] & 0xF0) | q]
    return out


def top_rgb(nm, area):
    """The colour the sprite layer shows at each pixel of `area`: the highest-numbered shown sprite with a non-see-through
    pixel there (NR 0x15 bit 0 order: a higher number in front)."""
    out = {}
    for n in range(128):
        if not nm.attrs[n][3] & 0x80:
            continue
        for q, col in sprite_rgb(nm, [n]).items():
            if q in area:
                out[q] = col
    return out


def pixel_addr(x, y):
    """Sprite coordinates of a screen pixel -> (screen byte address, bit mask)."""
    x, y = x - 32, y - 32
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3, 0x80 >> (x & 7)


# ---- the differential check at one hook site --------------------------------------------------------------------------

_VALUES = {}


def _values(rows):
    key = bytes(b for r in rows for b in r)
    v = _VALUES.get(key)
    if v is None:
        v = _VALUES[key] = values(rows)
    return v


def event(patch, pc, get, R, nm, page, psite, c, info=None):
    """-> failures. The Next model and the hook page carry on (the build's own state). info (a dict), if given, gets
    the event's kind, slot and box origin (the verifier's frame checks: lingering sprites, depth)."""
    from .simpool import machine
    Sim = _rw()
    sym, kind, n, roff = SITES[pc]
    stop = pc + roff
    fl = []
    o = _O(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop):
        return ['original did not reach the return point']
    if info is not None:
        info['kind'] = kind
    rec = slot = None
    if kind == 'plot':
        rec = _w(get, _w(get, SPSAVE))
        slot = _find(TABLE1, NREC1, STRIDE1, rec, 0)
    elif kind == 'plot2':
        rec = R[8] << 8 | R[9]
        slot = _find(TABLE2, NREC2, STRIDE2, rec, SLOT2)
    elif kind == 'erase':
        rec = R[8] << 8 | R[9]
        slot = _find(TABLE1, NREC1, STRIDE1, rec, 0)
    before = {s: shown(nm, s) for s in range(NSLOT)}
    order0 = order(nm)
    ticks = nm.__dict__.setdefault('mikie_ticks', {})       # the model's tick at each slot's last shown plot
    tick = get(TICK)
    p = _P(get, psite, nm, page, patch.pages)
    sp_ = machine(Sim, p, list(R), 'p')
    _bind(nm, sp_)
    speed = nm.nr.get(7, 0)
    t0 = nm.now()
    try:
        ok = _run(sp_, stop)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    if not ok:
        return ['hook did not reach the return point']
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d at %s: original %02X, patched %02X' % (i, sym, so.registers[i], sp_.registers[i]))
            if i == 15:
                c['R add %s %d' % (sym, (so.registers[i] - sp_.registers[i]) & 0x7F)] += 1
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF:
        fl.append('slot 0 not given back')
    if nm.nr.get(hwaddr.NR_MMU0 + 1, 0xFF) != 0xFF:
        fl.append('slot 1 not given back')
    if nm.c.get('upload into a shown pattern!'):
        fl.append('upload into a shown pattern')
        nm.c['upload into a shown pattern!'] = 0
    top = sp_.registers[12]
    for ad in set(o.ov) | set(p.ov):
        if 0 < (top - ad) & 0xFFFF <= STACK_SLACK:
            continue
        vo, vp = o[ad], p[ad]
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, vo, vp))
            break
    c['events ' + kind] += 1
    c['T original ' + kind] += so.registers[25] - R[25]
    c['T patched ' + kind] += int(nm.now() - t0)
    extra = int(nm.now() - t0) - (so.registers[25] - R[25])
    c['T worst extra ' + kind] = max(c['T worst extra ' + kind], extra)
    c['T extra this frame'] += extra       # the verifier's frame end keeps the worst frame and clears it
    if kind in ('plot', 'plot2'):
        if slot is None:
            c['%s records outside the tables (no sprite)' % kind] += 1
            return fl
        got = sprite_rgb(nm, slot_sprites(nm, slot))
        fig = figure(get, kind, rec, R[15] & 0x80)
        c['figures checked'] += 1
        live = None if fig[0] is None else raw(get, fig[0])
        if fig[0] is not None and live != copy_of(patch.pages, fig[0]):
            # the hooks show no sprite for a graphic that is not the build's (the original's pixels show). In the
            # game (the overlay region holds the graphics) that is a fault unless every differing byte is one the
            # recording's own start state differs in from the dump
            want = {}
            a0 = source(get, fig[0])
            diff = [a0 + i for i in range(96) if live[i] != copy_of(patch.pages, fig[0])[i]]
            if is_title_state(get):
                c['plots with no sprite: the title-state graphic is not the build\'s'] += 1
            elif all(0 <= a - OVR < OVLEN and a - OVR in getattr(patch, 'rec_diff', ()) for a in diff):
                c['plots with no sprite: the recording\'s start differs from the dump in the graphic'] += 1
            else:
                fl.append('in game, a graphic differs from the build\'s (graphic %d, %d bytes from %04X)'
                          % (fig[0], len(diff), diff[0]))
        elif fig[0] is None:
            c['plots with no sprite: %s' % fig[1]] += 1
            want = {}
        else:
            gi, col0, row0, vis = fig
            rows = graphic(get, gi)
            v = _values(rows)
            ink, pap = colours(get, v, col0, row0, vis)
            want = model(v, col0, row0, vis, ink, pap, getattr(patch, 'outline', False))
            inkpx = [q for q in want if want[q] == COLOURS[ink - 1] and 0 <= q[0] - 32 - 8 * col0 < 24
                     and v[q[1] - 32 - row0][q[0] - 32 - 8 * col0] == 1]
            if any(r != 7 for r in vis):
                c['plots with hidden cells'] += 1
            # the model's drawn cells against the original's own screen: a drawn cell holds the graphic's byte after
            # the plot, a hidden one did not get it
            for j in range(32):
                for k in range(3):
                    g = rows[j][k]
                    row, col = row0 + j, col0 + k
                    if not g or row >= 192 or col >= 32:
                        continue
                    a = screen_addr(row, col)
                    if vis[j] >> k & 1:
                        c['drawn cells checked against the original'] += 1
                        if o[a] & g != g:
                            fl.append('model: a drawn cell lacks the figure in the original (row %d col %d)' % (row, col))
                    elif o[a] & g == g and get(a) & g != g:
                        fl.append('model: a hidden cell got the figure in the original (row %d col %d)' % (row, col))
            if info is not None:
                info.update(slot=slot, xy=(32 + 8 * col0, 32 + row0), pixels=len(want))
            c['figure pixels compared'] += len(want)
            c['paper pixels compared'] += len(want) - len(inkpx)
            c['sprites made'] += 1 if want else 0
        n_spr = len(slot_sprites(nm, slot))
        if want and n_spr != 4:
            fl.append('figure shown with %d sprites, not 4' % n_spr)
        if got != want:
            miss = sorted(set(want) - set(got))
            more = sorted(set(got) - set(want))
            wrong = sorted(q for q in set(want) & set(got) if want[q] != got[q])
            fl.append('figure pixels differ: %d model, %d sprite; missing %s extra %s colour %s' % (
                len(want), len(got), miss[:3], more[:3], [(q, want[q], got[q]) for q in wrong[:2]]))
        # depth: the figure just plotted in front of every other shown figure, the others' order kept
        after = order(nm)
        want_order = [s for s in order0 if s != slot and s in after] + ([slot] if want else [])
        if before.get(slot) and order0 and order0[-1] != slot:
            c['plots of a slot behind another'] += 1
        if after != want_order:
            fl.append('depth: order %s, want %s' % (after, want_order))
        if want and n_spr:
            lo = min(slot_sprites(nm, slot))
            if any(n >= lo for s in after if s != slot for n in slot_sprites(nm, s)):
                fl.append('depth: another figure\'s sprite in front of the plotted one')
        # visible colour cells: each cell of the box holding a drawn figure pixel. The plot must leave its attribute
        # byte the original's (the build changes no colour cell) and the sprite layer must cover every figure pixel
        # (one it leaves shows the cell's ink: a cell still showing a figure colour)
        if want:
            tops = top_rgb(nm, want)
            cells = collections.defaultdict(list)
            for q in want:
                a, _ = pixel_addr(*q)
                if a < hwaddr.ATTR:
                    cells[hwaddr.ATTR + (a >> 3 & hwaddr.ATTR_SIZE) + (a & 0xFF)].append(q)
            for at, ps in cells.items():
                c['visible colour cells checked'] += 1
                if p[at] != o[at] or any(q not in tops for q in ps):
                    c['visible colour cells holding a figure colour'] += 1
        c['attribute bytes the original plot wrote'] += sum(1 for a in o.ov if hwaddr.ATTR <= a < hwaddr.ATTR + hwaddr.ATTR_SIZE)
        # the sweep: every other slot shown before the plot and not plotted for STALE ticks is hidden, the rest kept
        if want:
            ticks[slot] = tick
        for s in range(NSLOT):
            if s == slot or not before[s]:
                continue
            stale = s in ticks and (tick - ticks[s]) & 255 >= STALE
            now = shown(nm, s)
            if stale:
                c['stale slots hidden'] += 1
            if now == stale:
                fl.append('sweep: slot %d %s' % (s, 'stale and still shown' if stale else 'hidden while fresh'))
    elif kind == 'clear':
        c['wipes checked'] += 1
        screen = R[6] == hwaddr.SCREEN >> 8
        c['wipes of the pixel area' if screen else 'wipes of the attributes or the scenery copy'] += 1
        after = {s: shown(nm, s) for s in range(NSLOT)}
        if screen and any_shown(nm):
            fl.append('wipe: sprites left shown')
        if not screen and after != before:
            fl.append('wipe: sprites changed by a wipe off the pixel area')
        if screen:
            ticks.clear()
    elif kind == 'erase':
        c['erases checked'] += 1
        if info is not None:
            info['slot'] = slot
        if slot is not None and shown(nm, slot):
            fl.append('erase: the record\'s sprites still shown')
        if slot is not None and [s for s in order0 if s != slot] != order(nm):
            fl.append('erase: other figures changed')
    else:
        c['reveals checked'] += 1
        if any_shown(nm):
            fl.append('reveal: sprites left shown')
    c['max sprites shown'] = max(c['max sprites shown'], sum(1 for a in nm.attrs if a[3] & 0x80))
    return fl


def rec_diff(patch, rzx_path):
    """-> the overlay offsets where the recording's start state, as the game has it, differs from the build's dump (the
    real build's in-game overlay: a negative patch keeps it in real_overlay, so a broken overlay is not excused)."""
    from skoolkit.rzxplay import parse_rzx
    from skoolkit.snapshot import Snapshot
    snaps = [b.obj for b in parse_rzx(rzx_path) if isinstance(b.obj, Snapshot)]
    if not snaps:
        return set()
    ram = bytes(snaps[0].ram(-1))
    if is_title_state(lambda a: ram[a - RAM]):
        ram = in_game(ram)
    reg = ram[OVR - RAM:OVR - RAM + OVLEN]
    real = getattr(patch, 'real_overlay', patch.game_overlay)
    return {i for i in range(OVLEN) if reg[i] != real[i]}


def verify(patch, rzx_path, stop=None, collect=0, progress=None, watch=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    if patch.pages is None:
        raise ValueError('the patch has no pattern pages: build (apply) it first')
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    patch.rec_diff = rec_diff(patch, rzx_path)
    c['overlay bytes the recording\'s start differs in from the dump'] = len(patch.rec_diff)
    psite = psites(patch)
    nm, page = setup_machine(patch)
    st = {'frame': 0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    shown_px = {}               # slot -> the ink pixels its sprites show (after its last plot)
    linger = collections.Counter()  # slot -> frames in a row its figure has been gone from the screen
    plots = []                  # this frame's plots in order: (slot, box origin)

    def on_frame_end(sim):
        st['frame'] += 1
        m = sim.memory
        # a lingering sprite: a slot still shown whose figure is no longer on the screen (most of its ink pixels clear),
        # as after a screen clear no hook sees (title, high-score table, game over)
        for slot, px in shown_px.items():
            if not px:
                continue
            on = sum(1 for q in px if m[pixel_addr(*q)[0]] & pixel_addr(*q)[1])
            c['frame slot checks'] += 1
            if 2 * on < len(px):
                linger[slot] += 1
                c['frames a slot shows a figure gone from the screen (the sweep hides it)'] += 1
                if linger[slot] == STALE + 2:   # the sweep hides a slot after STALE ticks without a plot
                    fail('a sprite shown with its figure gone from the screen', (slot, len(px), on))
            else:
                linger[slot] = 0
        # depth over the frame: of two overlapping figures plotted this frame, the later one in front
        last = {}
        for i, (s, xy) in enumerate(plots):
            last[s] = (i, xy)
        seq = sorted(last.items(), key=lambda t: t[1][0])
        now = order(nm)
        for i in range(len(seq)):
            for j in range(i + 1, len(seq)):
                (si, (_, (xi, yi))), (sj, (_, (xj, yj))) = seq[i], seq[j]
                if abs(xi - xj) < 24 and abs(yi - yj) < 32 and si in now and sj in now:
                    c['overlapping plot pairs'] += 1
                    if now.index(sj) < now.index(si):
                        fail('depth: a later overlapping figure behind an earlier one', (si, sj))
        c['T extra worst frame'] = max(c['T extra worst frame'], c['T extra this frame'])
        c['T extra this frame'] = 0
        if watch:               # a probe's view of the frame (watch(frame, simulator, Next model, shown, plots))
            watch(st['frame'], sim, nm, shown_px, plots)
        del plots[:]
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        R = list(sim.registers)
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), bytes(m[0:65536])))
        info = {}
        for f in event(patch, pc, m.__getitem__, R, nm, page, psite, c, info):
            fail(f.split(':')[0][:60], (pc, f[:200]))
        kind = info.get('kind')
        for s in [s for s in shown_px if not shown(nm, s)]:
            del shown_px[s]             # hidden by this hook (erase, wipe, the sweep)
            linger[s] = 0
        if kind in ('plot', 'plot2') and info.get('slot') is not None:
            s = info['slot']
            shown_px[s] = set(sprite_rgb(nm, slot_sprites(nm, s), ink_only=True))
            if info.get('pixels'):
                plots.append((s, info['xy']))
        elif kind == 'erase' and info.get('slot') is not None:
            shown_px.pop(info['slot'], None)
        elif kind == 'reveal' or (kind == 'clear' and R[6] == hwaddr.SCREEN >> 8):
            shown_px.clear()

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---- unit cases and negative controls ---------------------------------------------------------------------------------

def _all_shown(nm, page, slots=range(NSLOT), others=True):
    """The hook page and the Next model with the given slots shown, slot s in group s (palette offset s), and with
    `others` every sprite above them shown too (sprites the hooks never made)."""
    slots = list(slots)
    for s in slots:
        page[GRP + s], page[OWNER + s], page[SHOWN + s] = s, s, 1
        for n in range(4 * s, 4 * s + 4):
            nm.attrs[n] = [40, 40, s << 4, 0xC0, 0x80]
    page[NEXTG] = max(slots) + 1 if slots else 0
    if others:
        for n in range(4 * NSLOT, 128):
            nm.attrs[n] = [40, 40, 0, 0xC0, 0x80]


def unit_tests(patch, states):
    """Erase and reveal from captured states with every sprite shown (hooklib.hide_cases' rule); plots with every cell
    a different colour (the colour rule) and with every slot already shown in front of the plotted one (the depth
    rule), at all four CPU speeds."""
    u = collections.Counter()
    psite = psites(patch)
    wipes = [(R[:2] + [0x17, 0xFF, 0x40, 0x01, 0x40, 0x00] + R[8:], mem) for R, mem in states.get(CLEAR, [])[:1]]
    for pc in (ERASE, REVEAL, CLEAR):
        # the wipe: its recorded calls and one of the pixel area (the wipe's own entry registers: HL 0x4000, DE 0x4001,
        # BC 0x17FF), which the window may not reach
        for R, mem in states.get(pc, [])[:2] + (wipes if pc == CLEAR else []):
            for speed in hooklib.CLOCKS:
                nm, page = setup_machine(patch)
                nm.set_speed(speed)
                _all_shown(nm, page, others=pc != ERASE)
                fl = event(patch, pc, mem.__getitem__, list(R), nm, page, psite, collections.Counter())
                u['%s with every sprite shown, speed %d %s' % (SITES[pc][1], speed, 'ok' if not fl else 'FAIL!')] += 1
    # the sweep: slot 15 shown, last plotted STALE + 4 ticks ago (hook page and model agree), then a plot: it must go
    for R, mem in states.get(EXIT1, [])[:2]:
        for speed in hooklib.CLOCKS:
            nm, page = setup_machine(patch)
            nm.set_speed(speed)
            old = (mem[TICK] - STALE - 4) & 255
            _all_shown(nm, page, [15], others=False)
            page[LASTF + 15] = old
            nm.mikie_ticks = {15: old}
            c = collections.Counter()
            fl = event(patch, EXIT1, mem.__getitem__, list(R), nm, page, psite, c)
            ok = not fl and c['stale slots hidden'] == 1 and not shown(nm, 15)
            u['plot with a stale slot shown, speed %d %s' % (speed, 'ok' if ok else 'FAIL!')] += 1
    for pc in (EXIT1, EXIT2):
        for R, mem in states.get(pc, [])[:2]:
            for speed in hooklib.CLOCKS:
                m = bytearray(mem)
                for a in range(hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE):
                    m[a] = (a * 7 + speed) & 0x7F
                nm, page = setup_machine(patch)
                nm.set_speed(speed)
                c = collections.Counter()
                fl = event(patch, pc, m.__getitem__, list(R), nm, page, psite, c)
                u['%s, mixed colour cells, speed %d %s' % (SITES[pc][1], speed, 'ok' if not fl else 'FAIL!')] += 1
                # every slot shown, the plotted one behind others: it must come to the front, the rest keep their order
                nm, page = setup_machine(patch)
                nm.set_speed(speed)
                _all_shown(nm, page, others=False)
                for s in range(NSLOT):
                    page[LASTF + s] = m[TICK]
                nm.mikie_ticks = {s: m[TICK] for s in range(NSLOT)}
                c = collections.Counter()
                fl = event(patch, pc, m.__getitem__, list(R), nm, page, psite, c)
                u['%s, every slot shown, speed %d %s' % (SITES[pc][1], speed, 'ok' if not fl else 'FAIL!')] += 1
    return u


NEGATIVES = {'figure not made': 'neg_plot', 'second figure not made': 'neg_plot2', 'erase leaves the sprites': 'neg_erase',
             'reveal leaves the sprites': 'neg_reveal', 'ink not set': 'neg_colour', 'paper not set': 'neg_paper',
             'replotted figure kept at its old depth (depth by slot)': 'neg_depth',
             'depth table ignored (hidden cells shown)': 'neg_vis',
             'stale sprites left shown': 'neg_sweep', 'wipe leaves the sprites': 'neg_clear',
             'see-through inside the figure': None,
             'outline drawn against the build\'s setting': 'NOOUT',
             'sprites made from the title state (no overlay swap)': 'TITLE',
             'graphic not compared with the build\'s copy': 'gcheck'}


REACH = {'figure not made': 'events plot', 'second figure not made': 'events plot2', 'erase leaves the sprites': 'erases checked',
         'reveal leaves the sprites': 'reveals checked', 'ink not set': 'figures checked', 'paper not set': 'paper pixels compared',
         'replotted figure kept at its old depth (depth by slot)': 'plots of a slot behind another',
         'depth table ignored (hidden cells shown)': 'plots with hidden cells',
         'stale sprites left shown': 'stale slots hidden', 'wipe leaves the sprites': 'wipes of the pixel area',
         'see-through inside the figure': 'paper pixels compared',
         'outline drawn against the build\'s setting': 'figure pixels compared',
         'sprites made from the title state (no overlay swap)': 'figures checked',
         'graphic not compared with the build\'s copy': 'plots with no sprite: the title-state graphic is not the build\'s'}
REACH_UNIT = {'figure not made': 'plot,', 'second figure not made': 'plot2,', 'erase leaves the sprites': 'erase ',
              'reveal leaves the sprites': 'reveal ', 'ink not set': 'plot', 'paper not set': 'plot',
              'replotted figure kept at its old depth (depth by slot)': 'every slot shown',
              'depth table ignored (hidden cells shown)': 'plot,',
              'stale sprites left shown': 'stale slot', 'wipe leaves the sprites': 'clear ',
              'see-through inside the figure': 'plot',
              'outline drawn against the build\'s setting': 'plot',
              'sprites made from the title state (no overlay swap)': 'plot',
              'graphic not compared with the build\'s copy': 'plot'}


def _see_through_pages(pages):
    """The build's pages with every pattern value 2 (inside the outline) made 0 (see-through: the old default)."""
    out = dict(pages)
    for pg in range(PBASE, CBASE):
        if pg in out:
            out[pg] = bytes((0 if b >> 4 == 2 else b & 0xF0) | (0 if b & 15 == 2 else b & 15) for b in out[pg])
    return out


def _broken(patch, what):
    prof = copy.deepcopy(patch.prof)
    label = NEGATIVES[what]
    if label is None:
        q = Patch(prof=prof)
        q.set_pages(_see_through_pages(patch.pages))
        q.game_overlay = patch.game_overlay
        return q
    if label == 'NOOUT':        # the pages with the outline flipped (the other build) against this build's model
        q = Patch(prof=prof, outline=patch.outline)
        g = in_game(patch.dump_ram)
        q.set_pages(make_pages(lambda a: g[a - RAM], outline=not patch.outline))
        q.game_overlay = patch.game_overlay
        return q
    if label == 'TITLE':        # the pages from the dump as it is (the region's title code taken for graphics)
        q = Patch(prof=prof)
        d = patch.dump_ram
        q.set_pages(make_pages(lambda a: d[a - RAM]))
        q.game_overlay = bytes(d[OVR - RAM:OVR - RAM + OVLEN])
        q.real_overlay = patch.game_overlay
        return q
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}
    pg = bytearray(bytes.fromhex(h['page']))
    o = syms[label]
    pg[o:o + 3] = b'\xAF\xC9\x00' if label == 'gcheck' else b'\x00\x00\x00'    # gcheck: XOR A / RET (always the build's)
    h['page'] = pg.hex().upper()
    q = Patch(prof=prof)
    q.set_pages(patch.pages)
    q.game_overlay = patch.game_overlay
    return q


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


def slowed(patch):
    """The pace negative control: the build with its main plotter hook at the caller's 3.5 MHz (its NEXTREG 7,3 made
    NEXTREG 7,0): the pace check must measure it below the minimum."""
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    pg = bytearray(bytes.fromhex(h['page']))
    end = int(h['syms']['b_plot2'], 16)
    at = bytes(pg[:end]).find(b'\xED\x91\x07\x03')
    if at < 0:
        raise ValueError('the plot hook\'s speed-up not found')
    pg[at + 3] = 0
    h['page'] = pg.hex().upper()
    return Patch(prof=prof)


# ---- auto --------------------------------------------------------------------------------------------------------------

def seek_states(rzx_path, pcs, n=4):
    """States at the first n calls of each pc over the whole recording (no checks: the original only)."""
    from . import rzx
    states = collections.defaultdict(list)

    def on_pc(pc, sim):
        if len(states[pc]) < n:
            states[pc].append((list(sim.registers), bytes(sim.memory[0:65536])))

    rzx.trace(rzx_path, set(pcs), on_pc)
    return states


def _notes_line(key):
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'games', ENGINE + '.md')
    for line in open(path, encoding='utf-8').read().splitlines():
        if line.startswith('- %s:' % key):
            return line.split(':', 1)[1].strip()
    return ''


def pace_negative(patch, z80, out, say):
    """The slowed build (slowed()) through the pace check with the notes' pace inputs. -> True caught, False missed,
    None not measured."""
    from . import pacerun, z80tonex as zt
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    q = slowed(patch)
    d = os.path.join(out, 'pace_negative')
    os.makedirs(d, exist_ok=True)
    nex = os.path.join(d, ENGINE + '_slowed.nex')
    zt.convert(z80, nex, None, True, quiet=True, patch=q, keep_printer_buffer=True)
    at = _notes_line('Pace pass')
    try:
        lines, worst, _ = pacerun.report(z80, nex, os.path.join(root, 'docs', 'sites', ENGINE + '.json'),
                                         int(at, 0) if at else None, pacerun.FRAMES, _notes_line('Pace keys') or None,
                                         os.path.join(root, 'docs', 'profiles', ENGINE + '.json'), _notes_line('Pace start'))
    except Exception as e:      # noqa: BLE001 - reported as not measured
        say('Pace neg  : not measured: %s' % str(e)[:120])
        return None
    say('Pace neg  : the plot hook at 3.5 MHz measures %s against the %.2f minimum -> %s' % (
        worst, PACE_MIN, 'caught' if worst is not None and worst < PACE_MIN else 'MISSED' if worst is not None else 'not measured'))
    return None if worst is None else worst < PACE_MIN


def _verify_rec(patch, r, quick, say, first, z80=None, out=None):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    missing = [pc for pc in SITES if not states.get(pc)]
    if missing:                 # a site the window never reaches: its first calls of the whole recording, checked too
        more = seek_states(r, missing)
        psite = psites(patch)
        for pc in missing:
            states[pc] = more.get(pc, [])
            for R, mem in states[pc]:
                nm, page = setup_machine(patch)
                for f in event(patch, pc, mem.__getitem__, list(R), nm, page, psite, c):
                    fails[f.split(':')[0][:60] + ' (beyond the window)!'] = 1
            say('Seek      : %s not reached in the window: %d of its first calls checked from the whole recording'
                % (SITES[pc][0], len(states[pc])))
    if not c['figures checked']:
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'at every plot, each colour cell of the box holding a drawn figure pixel: the '
                            'build\'s attribute byte against the original\'s, and the sprite layer over every figure pixel '
                            '(a pixel with no sprite pixel shows the cell ink)', c['visible colour cells checked'],
                            c['visible colour cells holding a figure colour'], c['attribute bytes the original plot wrote'],
                            '' if c['attribute bytes the original plot wrote'] else
                            'figures paint no colour cells in the original: both plotters write pixel bytes only (0 '
                            'attribute writes over every plot); the only attribute writers are the item effects 0xA369 '
                            'and 0xA3AE, so a figure shows in the ink of the cell it stands on')
        outcome = {}
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            caught = any(k.endswith('!') for k in cq) or any(k.endswith('FAIL!') for k in uq)
            reached = cq[REACH[nname]] or any(REACH_UNIT[nname] in k for k in uq)
            outcome[nname] = True if caught else (False if reached else None)
        if z80 and out:
            outcome['plot hook at 3.5 MHz (the pace check)'] = pace_negative(patch, z80, out, say)
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if v is False]
        unreached = [k for k, v in outcome.items() if v is None]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s%s' % (sum(1 for v in outcome.values() if v), len(outcome),
                                               '; never reached: %s' % ', '.join(unreached) if unreached else '',
                                               '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, plots %d / %d, %d figures (%d pixels, %d paper), %d drawn cells against the original, '
        '%d erases, %d reveals, %d sprites made, max %d shown, T patched/original plot %d/%d -> %s' % (
            os.path.basename(r), c['frames'], c['events plot'], c['events plot2'], c['figures checked'],
            c['figure pixels compared'], c['paper pixels compared'], c['drawn cells checked against the original'],
            c['erases checked'], c['reveals checked'], c['sprites made'],
            c['max sprites shown'], c['T patched plot'], c['T original plot'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in sorted(c.items()):
        if k.startswith(('R add', 'plots', 'wipes', 'stale', 'visible', 'overlapping', 'attribute')) or 'outside' in k:
            say('            %s: %d' % (k, v))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : mikie (solid figures as sprites made at both plotters\' exits, depth by plot order, hidden at the '
        'erase and the room reveal)')
    ok, patch = build(z80, out, name, say)
    ok = no_outline(z80, out, name, say) and ok
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {OUTLINE_MENU: {'logic': False, 'what': OUTLINE_WHAT,
                                                                                     'default': name + '_outline.nex', 'loading': None,
                                                                                     'colours': {}}}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0, z80, out) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
