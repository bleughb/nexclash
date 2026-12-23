"""Bounder (Gremlin Graphics, 1986, 48K) - engine 'bounder': the ball and the objects as hardware sprites.
Facts and design: games/bounder.md; hooks: asm/bounder_hooks.asm; the game's places: docs/sites/bounder.json ("register": true;
no game address stands in this module).

A pass of the game draws five records with one masked plotter into a back buffer, copies the buffer's view to the screen and
puts the scenery saved under the figures back. All of that still runs. The hooks note each figure; at the copy the saved
scenery is written back first (the game writes the same bytes again), the copy shows the scenery alone, and the noted figures
become 4-bit sprites. Their patterns are made here, once, from the game's own pictures (figure_pixels): the ink in one fixed
colour a figure kind (KINDS), the paper it encloses black, larger gaps see-through, and a 1-pixel black outline (up, down,
left, right). The copy runs at 28 MHz and pays for the hooks' time. A message box cuts what lies under it out of the sprites.
"""
import collections
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'bounder'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x3920                # not-address: free bytes of the 48K ROM
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PBANKS = (13, 14, 15)           # the figures' patterns, at slot 1 while a pass's sprites are made
NR_MMU1 = hwaddr.NR_MMU0 + 1
FTAB, FTAB_END = 0x1400, 0x1E00                 # not-address: state page offsets
V_PREV = 0x1E07                 # not-address: state page offset
PAGE_LEN = 0x1E60               # not-address: size of the state page's used part (the hooks' stack is above it)
XOFF, YOFF = 32, 40             # sprite coordinates of the view's (0, 0): screen column 0, screen line 8
VIEW = (8, 0, 247, 127)         # the part of it the copier shows
SPECTRUM = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
#   RRRGGGBB, sprite palette indices 1-15: the Spectrum colours (bit 3 bright, 8 = black)

# ---- the colours: one fixed colour a figure kind, by picture number; the outline and the enclosed paper black ----
BLACK, WHITE = 8, 7             # palette indices
BRED, BMAGENTA, BGREEN, BCYAN, BYELLOW, BWHITE = 10, 11, 12, 13, 14, 15
FLOOR = range(69, 73)           # the speckled square: ground the original does not let stand out: no sprite, it stays on the ULA
OUTLINE = BLACK                 # the 1-pixel outline of every figure: change it here
KINDS = {                       # name: (first picture, last, colour); the ball is the player: dark white
    'ball': (0, 23, WHITE), 'bird': (24, 27, BCYAN), 'stick': (28, 31, BGREEN), 'roller': (32, 35, BMAGENTA),
    'dart': (36, 36, BRED), 'face': (37, 40, BYELLOW), 'spiked': (41, 44, BRED), 'rock': (45, 45, BMAGENTA),
    'mine': (46, 50, BMAGENTA), 'rocket': (51, 58, BCYAN), 'glove': (59, 60, BGREEN), 'stars': (61, 64, BCYAN),
    'chomper': (65, 68, BGREEN), 'target': (73, 76, BYELLOW), 'block': (77, 78, BGREEN),
    'dome': (79, 82, BGREEN), 'chain': (83, 90, BGREEN), 'pod': (91, 94, BMAGENTA), 'wheel': (95, 98, BRED),
    'card': (99, 102, BYELLOW), 'robot': (103, 106, BGREEN), 'clown': (107, 110, BMAGENTA), 'robot_b': (111, 111, BGREEN),
}
KIND_OF = {n: k for k, (a, b, c) in KINDS.items() for n in range(a, b + 1)}     # every picture but FLOOR
NPIC, NONE, FIGURES = 112, 255, 5
W, H = 24, 24                   # a picture

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'bounder_colours.json')    # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/bounder_colours.json', 'clear': False,
            'note': 'Bounder colour map (docs/COLOURS.md): key = picture byte (hex address, check = its value), bit = pixel; a '
                    'painted pixel of a figure takes the Spectrum colour given, the rest keep the figure kind\'s.'}
scenery_map = scenerypaint.ula_map

FIG, COPY, WINDOW, PAUSE, WIPE, TITLE = (S('local.figure.call'), S('copier.entry'), S('local.window.open'), S('local.pause.call'),
                                         S('local.wipe.step'), S('local.title.picture'))
PLOTTER, GFX, MASKS, BUF = S('plotter.entry'), S('gfx.table'), S('local.mask.table'), S('buffer.base')
SCROLL, VIEWP, FX, FY, FN = (S('local.scroll'), S('local.view.ptr'), S('local.figure.x'), S('local.figure.y'),
                             S('local.figure.number'))
SAVES, SAVEP, BOX = S('local.save.list'), S('local.save.ptr'), S('local.window.record')
BUF_LEN, SAVE_LEN = 4096, 98
SITES = {       # addr: (hook symbol, kind, opcode)
    FIG: ('e_fig', 'figure', 0xCD), COPY: ('e_copy', 'copy', 0xC3), WINDOW: ('e_window', 'window', 0xC3), PAUSE: ('e_pause', 'window', 0xCD),
    WIPE: ('e_wipe', 'wipe', 0xC3), TITLE: ('e_title', 'title', 0xC3),
}
STOPS = {FIG: PLOTTER, WINDOW: S('local.box.draw'), PAUSE: S('local.box.draw'), WIPE: S('local.wipe.loop'), TITLE: TITLE + 3}     # where both meet; the copy: its return
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_bounder(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: the game's pictures and its cut-out rule -> pixels -> sprite tiles
# ---------------------------------------------------------------------------------------------

def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def raw(peek, n):
    """(ink pixels {(x, y): (picture byte address, bit)}, cut-out pixels) of picture n, as the plotter reads them: three columns
    of 24 bytes; the cut-out is the mask table at this row's byte OR the byte above."""
    ink, cut = {}, {}
    for c in range(3):
        above = 0
        for y in range(H):
            a = GFX + n * 3 * H + c * H + y
            v = peek(a)
            m = peek(MASKS + (v | above))
            above = v
            for b in range(8):
                if v >> (7 - b) & 1:
                    ink[8 * c + b, y] = (a, b)
                if not m >> (7 - b) & 1:
                    cut[8 * c + b, y] = (a, b)
    return ink, cut


def enclosed(ink, cut):
    """The cut-out pixels the ink encloses: pieces of paper (joined up, down, left, right) that lie wholly in the cut-out and
    never touch the picture's surroundings. A larger hole reaches past the cut-out: it stays see-through, as in the original."""
    left = {(x, y) for x in range(-1, W + 1) for y in range(-1, H + 1)} - set(ink)
    out = set()
    while left:
        todo, piece = [left.pop()], set()
        while todo:
            x, y = p = todo.pop()
            piece.add(p)
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in left:
                    left.discard(q)
                    todo.append(q)
        if piece <= set(cut):
            out |= piece
    return out


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def figure_pixels(peek, n, cmap=None, outline=True):
    """{(x, y): palette index} of picture n: ink in its kind's colour, enclosed paper black, a 1-pixel outline that can lie one
    pixel outside the 24 x 24 box."""
    if n in FLOOR:
        return {}
    ink, cut = raw(peek, n)
    body = set(ink) | enclosed(ink, cut)
    col = KINDS[KIND_OF[n]][2]
    out = {p: OUTLINE for p in figoutline.outline(body)} if outline else {}
    for p in body:
        v = col if p in ink else BLACK
        a, bit = ink.get(p) or cut.get(p)
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][bit]:
            v = e[2][bit]
        out[p] = v
    return out


def tiles(pix):
    """Pixels -> [(dx, dy, 128 pattern bytes)]: strips of 16 lines from the top, 16-pixel tiles from each strip's left pixel."""
    out = []
    left = dict(pix)
    while left:
        y0 = min(y for x, y in left)
        strip = {p: v for p, v in left.items() if p[1] < y0 + 16}
        for p in strip:
            del left[p]
        while strip:
            x0 = min(x for x, y in strip)
            t = bytearray(128)
            for (x, y), v in list(strip.items()):
                if x < x0 + 16:
                    t[(y - y0) * 8 + (x - x0) // 2] |= v << (0 if (x - x0) & 1 else 4)
                    del strip[x, y]
            out.append((x0, y0, bytes(t)))
    return out


def make_tables(peek, cmap=None, outline=True):
    """-> (the figure table for the state page, {bank: its pattern bytes})."""
    ptr, body = bytearray(2 * NPIC), bytearray()
    pats, index = [], {}
    for n in range(NPIC):
        ts = tiles(figure_pixels(peek, n, cmap, outline))
        ptr[2 * n:2 * n + 2] = (FTAB + 2 * NPIC + len(body)).to_bytes(2, 'little')
        body.append(len(ts))
        for dx, dy, t in ts:
            i = index.setdefault(t, len(index))
            if i == len(pats):
                pats.append(t)
            body += bytes([dx & 255, dy & 255, PBANKS[0] * 2 + i // 64]) + (PAGE + i % 64 * 128).to_bytes(2, 'little')
    if FTAB + 2 * NPIC + len(body) > FTAB_END or len(pats) > 128 * len(PBANKS):
        raise ValueError('figure tables too long: %d bytes, %d patterns' % (len(body), len(pats)))
    b = b''.join(pats)
    b += bytes(len(PBANKS) * hwaddr.BANK_SIZE - len(b))
    return bytes(ptr + body), {k: b[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE] for i, k in enumerate(PBANKS)}


def colour_identity(peek):
    import hashlib
    h = hashlib.md5(bytes(peek(GFX + i) for i in range(NPIC * 3 * H)) + bytes(peek(MASKS + i) for i in range(256)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'bounder-gfx-1: %04X picture byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Bounder figures -> hardware sprites (alt ROM + state page; the game draws and saves as before)'

    def __init__(self, prof=None, colours=None, outline=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline = outline
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the start-up tail stays out of it: the boot state is the snapshot's, whole
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[PAGE:RAM])
        altpage[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, kind, op) in SITES.items()]
        self.extra_banks = {}
        self.pattern_banks = {}
        self.hook_page_data = b''

    def prepare(self, peek):
        """The state page and the pattern banks from the game's pictures."""
        page = bytearray(PAGE_LEN)
        if len(self.page_code) > 0x1000:        # not-address: the first table's offset
            raise ValueError('state page code reaches the tables')
        page[:len(self.page_code)] = self.page_code
        tab, self.pattern_banks = make_tables(peek, self.cmap, self.outline)
        page[FTAB:FTAB + len(tab)] = tab
        self.hook_page_data = bytes(page)
        self.extra_banks = {12: self.page + bytes(PAGE)}
        self.extra_banks.update(self.pattern_banks)
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Bounder patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Bounder dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern banks and the state page's figure table. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have = banks(nex)
    peek = nex_peek(nex)
    p = Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(3)) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    if have.get(12) != p.extra_banks[12]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    b, off = STATE // 2, (STATE & 1) * PAGE
    page = bytearray(have[b])
    page[off + FTAB:off + FTAB_END] = p.hook_page_data[FTAB:FTAB_END]
    new = dict(p.pattern_banks)
    new[b] = bytes(page)
    out, changed = splice(nex, new)
    return out, {'banks changed': changed}


def _convert(z80, path, patch, say, label):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, span) + check(path, z80, patch, span, nexload=True)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), None, say, 'Plain     ')
    patch = Patch()
    ok = _convert(z80, os.path.join(out, name + '_sprites.nex'), patch, say, 'Sprites   ') and ok
    ok = _convert(z80, os.path.join(out, name + '_nooutline.nex'), Patch(outline=False), say, 'No outline') and ok
    return ok, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM; state page at slot 0, patterns at slot 1 inside the hooks)
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None, fill=None):
        self.get, self.ov, self.romw, self.psite, self.fill = get, {}, 0, psite or {}, fill or {}

    def __getitem__(self, a):
        for d in (self.ov, self.psite, self.fill):
            v = d.get(a)
            if v is not None:
                return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    def __init__(self, get, m):
        _Ov.__init__(self, get, m.psite)
        self.m = m

    def __getitem__(self, a):
        if a < RAM:
            m = self.m
            if a < PAGE:
                return m.state[a] if m.nm.nr.get(hwaddr.NR_MMU0) == STATE else m.alt[a]
            pg = m.nm.nr.get(NR_MMU1, 0xFF)
            return m.alt[a] if pg == 0xFF else m.pats[(pg - PBANKS[0] * 2) * PAGE + a - PAGE]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE and self.m.nm.nr.get(hwaddr.NR_MMU0) == STATE:
            self.m.state[a] = v
        else:
            _Ov.__setitem__(self, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(sim, stop, sp=None, limit=900000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run


class Machine:
    """The patched Next beside the original: its registers and sprites (nm), clip window, state page, patterns, alt ROM."""

    def __init__(self, patch):
        from .build import rom48
        from .hooklib import NextModel
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.alt = bytearray(rom48())
        self.alt[PAGE:RAM] = patch.page
        self.pats = b''.join(patch.pattern_banks[k] for k in PBANKS)
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        self.state = bytearray(PAGE)
        self.state[:PAGE_LEN] = patch.hook_page_data
        self.clip, self.clip_i = [0, 255, 0, 191], 0
        self.pal, self.pal_i = {}, 0
        mem = bytearray(65536)
        mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        nm = self.nm = NextModel(Simulator(mem, {}), speed=0)
        nm.nr[hwaddr.NR_MMU0] = nm.nr[NR_MMU1] = 0xFF
        sim = Simulator(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim)
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        if not _run(sim, STUB_SP + 0xE, None, 200000):     # not-address: the return word above
            raise ValueError('setup does not return')
        nm.set_speed(0)

    def nextreg(self, reg, val, *x):
        if reg == 0x1C and val & 2:
            self.clip_i = 0
        elif reg == 0x19:
            self.clip[self.clip_i] = val
            self.clip_i = self.clip_i + 1 & 3
        elif reg == 0x40:
            self.pal_i = val
        elif reg == 0x41 and self.nm.nr.get(0x43, 0) & 0xF0 == 0x20:        # the first sprite palette, counting up
            self.pal[self.pal_i] = val
            self.pal_i = self.pal_i + 1 & 255
        return self.nm.nextreg(reg, val, *x)

    def bind(self, sim):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        nm = self.nm
        nm.real = nm.now()
        nm.sim, nm.R = sim, sim.registers
        nm.t_last = sim.registers[TREG]
        install(sim, self.nextreg)
        sim.set_tracer(nm)

    def sprites(self):
        """{(x, y): palette index} the visible sprites show in the view, inside the clip window; a higher number in front."""
        out = {}
        nm = self.nm
        x1, x2, y1, y2 = self.clip[0], self.clip[1], self.clip[2] - 8, self.clip[3] - 8
        for a in nm.attrs if nm.nr.get(0x15, 0) & 0x41 == 1 else ():
            if a[3] & 0x80:
                x, y = a[0] + (a[2] & 1) * 256 - XOFF, a[1] + (a[4] & 1) * 256
                y -= YOFF + (512 if y >= 384 else 0)
                base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
                for j in range(16):
                    for k in range(16):
                        v = nm.pattern[base + j * 8 + k // 2]
                        v = v >> 4 if k % 2 == 0 else v & 15
                        if v and x1 <= x + k <= x2 and y1 <= y + j <= y2:
                            out[x + k, y + j] = v
        return out

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)


# ---------------------------------------------------------------------------------------------
# truth: what the original draws, from two runs over an empty and a full buffer
# ---------------------------------------------------------------------------------------------

_TRUTH = {}


def _signed(y):
    return y - 256 if y & 0x80 else y


def buf_pixels(ov, get, fillv=None):
    """View pixels of the buffer bytes in ov: {(x, y)} where the byte differs from fillv."""
    pts = set()
    top = get(SCROLL)
    for a, v in ov.items():
        o = a - BUF
        if 0 <= o < BUF_LEN and v != fillv:
            line = (o >> 8 & 7) | (o >> 2 & 0x38) | (o >> 5 & 0x40)
            d = v ^ fillv
            y = (line - top) & 127
            pts |= {((o & 31) * 8 + b, y) for b in range(8) if d >> (7 - b) & 1}
    return pts


def truth(get, R, key):
    """({(x, y)} view pixels set, {(x, y)} cleared) by the original's plotter, wherever the buffer was 0 and 1."""
    if key in _TRUTH:
        return _TRUTH[key]
    from .simpool import machine
    got = []
    for fillv in (0x00, 0xFF):
        o = _Ov(get, None, {a: fillv for a in range(BUF, BUF + BUF_LEN)})
        s = machine(_rw(), o, list(R), 't%d' % fillv)
        s.set_tracer(_NoPorts())
        if not _run(s, FIG + 3, R[12]):
            return None
        got.append(buf_pixels(o.ov, get, fillv))
    _TRUTH[key] = tuple(got)
    return _TRUTH[key]


def in_view(p):
    return VIEW[0] <= p[0] <= VIEW[2] and VIEW[1] <= p[1] <= VIEW[3]


class Canvas:
    """The sprites this pass should show, kept apart from the hooks: figures laid in draw order, boxes taken out."""

    def __init__(self, patch, peek):
        self.pix = {}
        self.patch, self.peek = patch, peek
        self.px = {}            # what the sprites should show, the last copy's
        self.wait = None        # a game's first pass, its view still black: shown when the message box opens
        self.made_up = False    # a unit case on a captured state, not the game's own run
        self.clear()

    def clear(self):
        self.next = {}          # the pass being drawn
        self.squares = []       # its speckled squares: (pixels set, pixels cleared) of the original's plotter
        self.loose = set()      # pixels where a sprite may differ from the original: the outline, the trimmed cut-out corners
        self.n = self.plots = 0

    def pixels(self, n):
        if n not in self.pix:
            self.pix[n] = figure_pixels(self.peek, n, self.patch.cmap, self.patch.outline)
        return self.pix[n]

    def figure(self, n, x, y, t):
        self.plots += 1
        if n >= NPIC:
            return
        if n in FLOOR:
            y = _signed(y)
            self.squares.append(t)
            self.next = {p: v for p, v in self.next.items() if not (x <= p[0] < x + W and y <= p[1] < y + H)}
            self.loose |= {(x + i, y + j) for i in range(W) for j in range(H)} - (t[0] | t[1] if t else set())
            self.loose -= t[0] | t[1] if t else set()
            self.n += 1
            return
        y = _signed(y)
        mine = {(x + i, y + j): v for (i, j), v in self.pixels(n).items() if in_view((x + i, y + j))}
        self.next.update(mine)
        if t:
            ink = t[0]
            self.loose = (self.loose - ink) | {p for p, v in mine.items() if p not in t[1]} | {
                p for p in t[1] if p not in ink and p not in mine}
        self.n += 1

    def copied(self, dark=False):
        self.px, self.wait = ({}, self.next) if dark else (self.next, None)

    def box(self, x0, y0, x1, y1):
        """A message box on the screen: view pixels x0 <= x < x1, y0 <= y < y1 are its own now."""
        if self.wait is not None:
            self.px, self.wait = self.wait, None
        self.px = {p: v for p, v in self.px.items() if not (x0 <= p[0] < x1 and y0 <= p[1] < y1)}

    def wiped(self, x0, y0):
        self.px = {p: v for p, v in self.px.items() if p[0] >= x0 and p[1] >= y0}


# ---------------------------------------------------------------------------------------------
# the differential check at each hook site
# ---------------------------------------------------------------------------------------------

def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def clean_buffer(get, plots):
    """The back buffer with the scenery saved by this pass's plots put back, last saved first."""
    b = bytearray(get(BUF + i) for i in range(BUF_LEN))
    for k in reversed(range(plots)):
        a = SAVES + k * SAVE_LEN
        o = _w(get, a) - BUF
        if o < 0:
            continue            # an empty record's piece: address 0
        a += 2
        for j in range(H):
            line, col = (o >> 8 & 7) | (o >> 2 & 0x38) | (o >> 5 & 0x40), o & 31
            for i in range(4):
                b[o + i] = get(a)
                a += 1
            line = line + 1 & 127
            o = (line & 7) << 8 | (line & 0x38) << 2 | (line & 0x40) << 5 | col
    return b


def view_rows(get):
    """[(offset in the buffer, screen address)] of the view's 128 lines, first shown byte."""
    out = []
    top = get(SCROLL)
    for y in range(128):
        n, s = y + top & 127, y + 8
        out.append(((n & 7) << 8 | (n & 0x38) << 2 | (n & 0x40) << 5 | 1,
                    hwaddr.SCREEN + ((s & 7) << 8 | (s & 0x38) << 2 | (s & 0xC0) << 5) + 1))
    return out


def box_of(get, pc):
    """View rectangle (x0, y0, x1, y1) of the message or pause box about to be drawn."""
    cell = S('local.window.cell' if pc == WINDOW else 'local.pause.cell') - hwaddr.ATTR
    ix = BOX if pc == WINDOW else S('local.pause.record')
    x, y = cell % 32 * 8, cell // 32 * 8 - 8
    return x, y, x + (get(ix + 4) + 2) * 8, y + (get(ix + 5) + 2) * 8


def event(m, pc, get, R, c, canvas=None):
    """-> failures. The patched machine m carries on (the build's own state). canvas None: no history, only the hook."""
    from .simpool import machine
    kind = SITES[pc][1]
    fl = []
    if kind == 'copy':
        stop, sp = _w(get, R[12]), (R[12] + 2) & 0xFFFF
    else:
        stop, sp = STOPS[pc], None
    o = _Ov(get)
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop, sp):
        return ['original did not reach the return']
    p = _OvP(get, m)
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_)
    nm = m.nm
    speed = nm.nr.get(7, 0)
    nm.events = []
    up0 = nm.c['upload into a shown pattern!']
    t0 = nm.now()
    plots = canvas.plots if canvas else 0
    try:
        if not _run(sp_, stop, sp):
            return ['hook did not reach the return']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    c['events ' + kind] += 1
    c['T original ' + kind] += so.registers[25] - R[25]
    c['T patched ' + kind] += int(nm.now() - t0)
    if so.registers[26] and kind != 'title':
        fl.append('interrupts are on at %s' % SITES[pc][0])
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d at %s: original %02X, patched %02X' % (i, SITES[pc][0], so.registers[i], sp_.registers[i]))
    if p.romw != o.romw:
        fl.append('writes below the RAM: original %d, patched %d' % (o.romw, p.romw))
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF or nm.nr.get(NR_MMU1) != 0xFF:
        fl.append('slot 0 or 1 not given back')
    if nm.c['upload into a shown pattern!'] != up0:
        fl.append('pattern uploaded while shown')
    top = so.registers[12]
    for ad in set(o.ov) | set(p.ov):
        if _dead(ad, top) or kind == 'copy' and (BUF <= ad < BUF + BUF_LEN or hwaddr.SCREEN <= ad <= hwaddr.SCREEN_END):
            continue            # a copy's buffer and screen: checked whole below
        if o[ad] != p[ad]:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, o[ad], p[ad]))
            break
    if kind == 'copy':
        fl += _copy_check(m, get, o, p, c, canvas, plots)
    elif kind == 'title':
        if m.shown() or m.clip != [VIEW[0], VIEW[2], VIEW[1] + 8, VIEW[3] + 8]:
            fl.append('title: %d sprites left visible, clip %s' % (m.shown(), m.clip))
    if canvas:
        if kind == 'window':
            b = box_of(get, pc)
            before = len(canvas.px)
            canvas.box(*b)
            c['boxes over a figure'] += len(canvas.px) != before
        elif kind == 'wipe':
            x = ((_w(get, R[12]) & 31) + 1) * 8
            canvas.wiped(x, x - 8)
        elif kind == 'title':
            canvas.px, canvas.wait = {}, None
        if kind != 'figure':
            fl += _layer_check(m, canvas, c)
    return fl


def _layer_check(m, canvas, c):
    got = m.sprites()
    c['sprite pixels compared'] += len(canvas.px)
    if got == canvas.px:
        return []
    a, b = set(got.items()), set(canvas.px.items())
    return ['sprite pixels differ: %d shown, %d expected; first extra %s missing %s' % (len(got), len(canvas.px), sorted(a - b)[:3], sorted(b - a)[:3])]


def _copy_check(m, get, o, p, c, canvas, plots):
    fl = []
    clean = clean_buffer(get, plots)
    rows = view_rows(get)
    for t in canvas.squares if canvas else ():      # the squares stay on the ULA, as the original's plotter leaves them
        for pts, on in zip(t, (1, 0)):
            for x, y in pts:
                a, bit = rows[y][0] - 1 + x // 8, 0x80 >> x % 8
                clean[a] = clean[a] | bit if on else clean[a] & ~bit
    for i, v in enumerate(clean):
        if p[BUF + i] != v:
            fl.append('buffer %04X: %02X, the saved scenery %02X' % (BUF + i, p[BUF + i], v))
            break
    done = set()
    for y, (b, s) in enumerate(rows):
        done.update(range(s, s + 30))
        if any(p[s + i] != clean[b + i] for i in range(30)):
            fl.append('screen line %d is not the clean scenery' % (y + 8))
            break
        if any(o[s + i] != get(BUF + b + i) for i in range(30)):
            fl.append('the original\'s copy is not the buffer')
            break
    else:
        for ad in set(o.ov) | set(p.ov):
            if hwaddr.SCREEN <= ad <= hwaddr.SCREEN_END and ad not in done:
                fl.append('screen %04X outside the view written' % ad)
                break
    c['copies checked'] += 1
    c['max sprites shown'] = max(c['max sprites shown'], m.shown())
    if [m.pal.get(i + 1) for i in range(15)] != SPECTRUM:
        fl.append('sprite colours differ')
    if canvas is None:
        return fl
    cells = {get(hwaddr.ATTR + 32 * r + x) for r in range(1, 17) for x in range(1, 31)}
    dark = False
    if get(S('local.message.due')) and get(S('local.level.number')) == 1:       # a game's first copy, before the view has colours
        dark = True
        c['first copies of a game, nothing shown'] += 1
        if cells != {0} and not canvas.made_up:
            fl.append('a first copy with a view that is not black: %s' % sorted(cells)[:4])
    elif cells == {0}:
        fl.append('sprites over a view whose colour cells are all black')
    canvas.copied(dark)
    if dark:
        return fl
    # the picture: the original's screen against the scenery with the sprites over it, pixel by pixel round every figure
    bad = 0
    for x, y in set(canvas.px) | canvas.loose:
        if not in_view((x, y)):
            continue
        b, bit = rows[y][0] + x // 8 - 1, 7 - x % 8
        want = get(BUF + b) >> bit & 1
        v = canvas.px.get((x, y))
        have = clean[b] >> bit & 1 if v is None else int(v != BLACK)
        c['picture pixels compared'] += 1
        if want != have and not canvas.patch.cmap:
            if y == VIEW[3]:        # a figure coming in at the top leaves one line of itself there (the plotter's row count): not kept
                c['stray pixels of the original on the view\'s last line'] += 1
            elif (x, y) in canvas.loose:
                c['pixels of the outline or the trimmed cut-out that differ'] += 1
            else:
                bad += 1
    if bad:
        fl.append('picture: %d pixels of a figure differ from the original' % bad)
    for x, y in {(x // 8, y // 8) for x, y in canvas.px}:       # colour cells: the build writes none
        ad = hwaddr.ATTR + 32 * (y + 1) + x
        c['visible colour cells checked'] += 1
        if p[ad] != get(ad):
            c['visible colour cells holding a figure colour'] += 1
            fl.append('colour cell %04X changed' % ad)
    return fl


def figure_check(canvas, n, x, y, t, c):
    """The figure's pixels against what the original's plotter sets and clears: every pixel it sets is there in the figure's
    colour and no other is, every black pixel of the body is one it clears, and what else it clears is only a corner of the
    cut-out no figure pixel stands beside."""
    c['figures checked'] += 1
    if canvas.patch.cmap or n in FLOOR:     # a square: compared whole, in the buffer and on the screen
        return []
    y = _signed(y)
    ok = lambda q: in_view(q) and q[1] < VIEW[3]        # noqa: E731 - the plotter never draws the view's last line in its place
    pix = {(x + i, y + j): v for (i, j), v in canvas.pixels(n).items() if ok((x + i, y + j))}
    c['figure pixels compared'] += len(pix)
    ink, cleared = ({q for q in s if ok(q)} for s in t)
    col = {q for q, v in pix.items() if v != BLACK}
    full = {(x + i, y + j) for (i, j), v in canvas.pixels(n).items() if v != BLACK}      # past the view's edge too
    near = lambda q: any((q[0] + a, q[1] + b) in full for a, b in figoutline.NEAR4)       # noqa: E731
    extra = {q for q, v in pix.items() if v == BLACK and q not in cleared and not near(q)}
    left = {q for q in cleared - set(pix) if near(q)} if canvas.patch.outline else set()
    if col != ink or extra or left:
        return ['figure %d: %d drawn pixels lost, %d added, %d black pixels too many, %d missing' % (n, len(ink - col), len(col - ink), len(extra), len(left))]
    return []


def replay(m, canvas, pc, get, R, c):
    """One site of a replay: the canvas first (what the original draws), then the hook."""
    kind = SITES[pc][1]
    fl = []
    if kind == 'figure':
        n, x, y = get(FN), get(FX), get(FY)
        t = None
        if n != NONE:
            if n >= NPIC:
                return ['picture %d is not in the table' % n]
            if n in FLOOR and x & 7:
                return ['a square off the columns: x %d' % x]
            t = truth(get, R, (n, x, y))
            if t is None:
                return ['the original plotter did not return']
            fl += figure_check(canvas, n, x, y, t, c)
            c['picture %03d' % n] += 1
        canvas.figure(n, x, y, t)
    fl += event(m, pc, get, R, c, canvas)
    if kind == 'copy':
        c['figures in one copy, most'] = max(c['figures in one copy, most'], canvas.n)
        c['copies without plots'] += not canvas.plots
        canvas.clear()
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    st = {'frame': 0, 'm': None, 'canvas': None}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        get = sim.memory.__getitem__
        R = list(sim.registers)
        if st['m'] is None:
            if not patch.hook_page_data:
                patch.prepare(get)
            st['m'], st['canvas'] = Machine(patch), Canvas(patch, bytes(sim.memory[0:65536]).__getitem__)
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), bytes(sim.memory[0:65536])))
        for f in replay(st['m'], st['canvas'], pc, get, R, c):
            fail(f.split(':')[0][:60], (pc, f[:200]))

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def _set_records(mem, recs, scroll):
    """The five records and the view's scroll, as the game keeps them; type 255: nothing to collide with."""
    a = S('local.records')
    for i in range(FIGURES):
        x, y, n = recs[i] if i < len(recs) else (0, 0, NONE)
        mem[a + 10 * i:a + 10 * i + 5] = bytes([x, y & 255, n, NONE, 0])
    o = BUF | (scroll & 7) << 8 | (scroll & 0x38) << 2 | (scroll & 0x40) << 5 | 1
    mem[SCROLL], mem[VIEWP], mem[VIEWP + 1] = scroll, o & 255, o >> 8


def _pass(m, canvas, mem, sp, c):
    """One whole pass of the game's own code (main.loop to its return), every site replayed. -> failures"""
    from skoolkit.simulator import Simulator
    sim = Simulator(mem, {'PC': S('main.loop'), 'SP': sp})
    sim.set_tracer(_NoPorts())
    R, back, fl = sim.registers, _w(mem.__getitem__, sp), []
    for _ in range(400000):
        pc = R[24]
        if pc == back:
            return fl
        if pc in SITES:
            fl += replay(m, canvas, pc, mem.__getitem__, list(R), c)
        sim.opcodes[mem[pc]]()
    return fl + ['the pass did not return']


def _at(R, mem, pc, **regs):
    """Registers for an event at pc."""
    R = list(R)
    R[24] = pc
    R[26] = regs.get('iff', 0)
    if 'hl' in regs:
        R[6], R[7] = regs['hl'] >> 8, regs['hl'] & 255
    if 'ix' in regs:
        R[8], R[9] = regs['ix'] >> 8, regs['ix'] & 255
    return R


def get_attr(mem):
    return mem[S('local.level.attr')]


def unit_tests(patch, states):
    """What the recording does not reach: every picture at the view's edges and inside, random passes of five figures at all four
    speeds, the message and pause boxes, the closing box and the title over them."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + str(fl[0])[:150]] = 1
    copies = states.get(COPY, [])
    if not copies:
        return u
    R0, mem0 = copies[0]
    mem0 = bytearray(mem0)
    mem0[hwaddr.ATTR:hwaddr.ATTR + 32 * 18] = bytes([get_attr(mem0)]) * (32 * 18)      # the first copy comes before the view's colours
    mem0 = bytes(mem0)
    sp = R0[12]
    peek = bytes(mem0).__getitem__
    canvas = Canvas(patch, peek)
    c = collections.Counter()
    for n in range(NPIC):
        for x, y in ((100, 60), (3, 0xF4), (223, 109), (0, 30), (101, 0xEC), (222, 1)):
            mem = bytearray(mem0)
            mem[FN], mem[FX], mem[FY] = n, x, y
            R = _at(R0, mem, FIG)
            t = truth(mem.__getitem__, R, (n, x, y))
            ok('every picture against the original plotter', ['no return'] if t is None else figure_check(canvas, n, x, y, t, c))
    rnd = random.Random(1986)
    boxes = ((WINDOW, 0, 0), (PAUSE, S('local.pause.cell'), S('local.pause.record')))
    for k in range(24):
        m, canvas = Machine(patch), Canvas(patch, peek)
        m.nm.set_speed(k % 4)
        mem = bytearray(mem0)
        c, fl = collections.Counter(), []
        for r in range(2):
            recs = [(rnd.randrange(0, 224), rnd.choice((rnd.randrange(0, 128), rnd.randrange(30, 90), rnd.randrange(236, 256))),
                     rnd.choice((rnd.randrange(NPIC), rnd.choice(FLOOR))) if rnd.random() < 0.85 else NONE) for _ in range(FIGURES)]
            recs = [(x & 0xF8, y, n) if n in FLOOR else (x, y, n) for x, y, n in recs]      # a square lies on a whole column
            _set_records(mem, recs, rnd.randrange(0, 128, 2))
            mem[S('local.message.due')] = 0
            fl += _pass(m, canvas, mem, sp, c)
        ok('random passes, speed %d' % (k % 4), fl)
        site, cell, rec = boxes[k // 4 % 2]
        fl = []
        for again in range(2):
            fl += event(m, site, mem.__getitem__, _at(R0, mem, site, hl=cell, ix=rec), c, canvas)
        ok('%s box over the figures, speed %d' % (('message', 'pause')[k // 4 % 2], k % 4), fl)
        u['box cases with a figure under the box'] += c['boxes over a figure'] > 0
        if k % 3 == 0:
            fl = []
            for step in range(1, 17):
                mem[sp:sp + 2] = (hwaddr.ATTR + 33 * step).to_bytes(2, 'little')
                fl += event(m, WIPE, mem.__getitem__, _at(R0, mem, WIPE), c, canvas)
            ok('closing box, speed %d' % (k % 4), fl)
        ok('title over the figures', event(m, TITLE, mem.__getitem__, _at(R0, mem, TITLE, iff=k & 1), c, canvas))
        mem = bytearray(mem0)       # and the next game's first pass: the whole view again
        _set_records(mem, [(8, 0, 9), (223, 100, 12)], 0)
        canvas.made_up = True
        mem[S('local.message.due')], mem[S('local.level.number')] = 255, 1
        fl = _pass(m, canvas, mem, sp, c)
        ok('the first copy of a game shows no figure', fl or (['%d shown' % m.shown()] if m.shown() else []))
        fl = event(m, WINDOW, mem.__getitem__, _at(R0, mem, WINDOW), c, canvas)
        ok('its message box brings the figures', fl or ([] if m.shown() else ['none shown']))
        mem[S('local.level.number')] = 2 + k % 9
        ok('the first copy of a later level shows them', _pass(m, canvas, mem, sp, c) or ([] if m.shown() else ['none shown']))
        mem[S('local.message.due')] = 0
        ok('a pass after the title', _pass(m, canvas, mem, sp, c))
        R = _at(R0, mem, COPY)
        ok('a copy with no plots takes the figures away', replay(m, canvas, COPY, mem.__getitem__, R, c) or (['%d left' % m.shown()] if m.shown() else []))
    return u


NEGATIVES = {   # name: (block, symbol, bytes)
    'figures not noted': ('rom', 'neg_fig', b'\x00\x00\x00'),
    'scenery not put back before the copy': ('page', 'neg_rest', b'\x00\x00\x00'),
    'sprites not shown after the copy': ('page', 'neg_show', b'\x00\x00\x00'),
    'figures of the first copy never shown': ('page', 'neg_dark', b'\x00\x00\x00'),
    'squares not drawn': ('page', 'neg_floor', b'\x00\x00\x00'),
    'figures over a later square': ('page', 'neg_under', b'\x00\x00\x00'),
    'box not cut out of the sprites': ('rom', 'neg_cut', b'\x00\x00\x00'),
    'sprites stay over the closing box': ('rom', 'neg_wipe', b'\x00\x00\x00'),
    'sprites stay on the title picture': ('rom', 'e_title.neg', b'\x00\x00\x00\x00'),
    'outline drawn thick': None,
}


def _broken(patch, what):
    import copy
    if NEGATIVES[what] is None:
        q = Patch(prof=patch.prof, colours=patch.cmap, outline=patch.outline)
        base = q.prepare

        def prepare(peek):
            base(peek)
            t = bytearray(q.pattern_banks[PBANKS[0]])
            t[:128] = bytes(v or OUTLINE * 0x11 for v in t[:128])
            q.pattern_banks[PBANKS[0]] = bytes(t)
            return q
        q.prepare = prepare
        return q
    block, sym, new = NEGATIVES[what]
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    b = bytearray(bytes.fromhex(h[block]))
    o = int(h['syms'][sym], 16) - (ROM_ORG if block == 'rom' else 0)
    b[o:o + len(new)] = new
    h[block] = b.hex().upper()
    return Patch(prof=prof, colours=patch.cmap, outline=patch.outline)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['copies checked']:
        fails['no figure or copy reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        visiblecheck_report(c)
        outcome = {}
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 700, 700))[0]
            uq = unit_tests(q, states)
            outcome[nname] = bool([k for k in cq if k.endswith('!')] or [k for k in uq if k.endswith('FAIL!')])
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(outcome) - len(missed), len(outcome)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    for w in why[:5]:
        say('            %s' % w)
    say('Verify    : %s  %d frames, %d figures (%d pixels), %d copies (%d sprite pixels, %d picture pixels), %d boxes (%d over a figure), '
        'max %d sprites, %d figures -> %s' % (
            os.path.basename(r), c['frames'], c['figures checked'], c['figure pixels compared'], c['copies checked'],
            c['sprite pixels compared'], c['picture pixels compared'], c['events window'], c['boxes over a figure'],
            c['max sprites shown'], c['figures in one copy, most'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for kind in ('figure', 'copy', 'window'):
        n = c['events ' + kind]
        if n:
            say('            T a call, %s: original %d, build %d' % (kind, c['T original ' + kind] // n, c['T patched ' + kind] // n))
    for k in sorted(c):
        if 'outline' in k or 'stray' in k or k.startswith('visible'):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def visiblecheck_report(c):
    from . import visiblecheck
    visiblecheck.report(runchecks.RUN, 'the screen attribute byte of every cell under a sprite pixel after each copy, build '
                        'against original', c['visible colour cells checked'], c['visible colour cells holding a figure colour'], 0,
                        'figures paint no colour cells in the original: the plotter writes the back buffer only and the view has '
                        'one ink and one paper a level, so a figure shows in the level\'s two colours')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : bounder (figures noted at the one plotter call, shown as sprites after the copy of the clean scenery)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
