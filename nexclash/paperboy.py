"""Paperboy (Elite Systems, 1986, 48K) - engine 'paperboy': every moving figure of the street as hardware sprites.
Facts and design: games/paperboy.md; hooks: asm/paperboy_hooks.asm; the game's places: docs/sites/paperboy.json ("register": true;
no game address stands in this module).

The game draws a pass into a back buffer and copies 22 bytes x 120 rows of it to the window. The hooks save the buffer before the
first figure of a pass, note every figure, and in place of the copy show the saved street with the figures as 4-bit sprites, both
while the beam is outside the window. What the game leaves lying in the street keeps its colour and moves with it.

Patterns (made here once from the game's own pictures, sent once at the start): every figure kind has a palette of its own; entry 1
is the body (the ink), 2 the inside (paper the game's mask blanks), 3 the outline, 4-15 are free for painting. The outline is
one pixel (up, down, left, right); every picture's sprites also cover the pixels at its corners, so a figure has a painted margin of
one pixel all round, outline or not. "No figure outlines" and every painting change pattern and palette bytes only.
"""
import collections
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable, tailplace

ENGINE = 'paperboy'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x3920                # not-address: free bytes of the 48K ROM
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PATPG, PBANK = 26, 13           # the patterns: two pages, one bank
NR_MMU1 = hwaddr.NR_MMU0 + 1
FTAB, FTAB_END, PAL, PAGE_LEN = 0x0700, 0x0B00, 0x1900, 0x1A00          # not-address: state page offsets
MAXFIG, MAXLIE = 14, 10
WIN = (8, 64, 183, 182)         # the window on the screen (its line 183 never shows a figure)
SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
#   RRRGGGBB: the Spectrum colours 0-15 (bit 3 bright)

# ---- the looks: one palette a figure kind ----
BODY, INSIDE, OUTLINE, FREE = 1, 2, 3, range(4, 16)     # palette entries
BLACK, WHITE, RED, YELLOW = 0, 7, 2, 6
BRED, BMAGENTA, BGREEN, BCYAN, BYELLOW, BWHITE = 10, 11, 12, 13, 14, 15
OUTLINE_COLOUR = BLACK
WHITE_MENU, WHITE_BOY = 'White paperboy', {'BODY boy': [0, 0, [WHITE] + [0] * 7]}      # an option: one palette byte
KINDS = {       # name: (body's colour, the numbers of its pictures). The boy keeps his bright cyan (all street long), the van its magenta (the road has it for him); the others take the street's cyan too and get a colour each
    'boy': (BCYAN, (0, 1, 2, 3, 4, 5, 6)), 'skater': (BYELLOW, (7, 8)), 'kart': (BRED, (9, 10)), 'dancer': (BMAGENTA, (11, 12, 13)),
    'tyre': (BGREEN, (14, 15, 16)), 'driller': (YELLOW, (17, 18, 19)), 'mower': (RED, (23, 24)), 'sports car': (BRED, (25, 26)),
    'van': (BMAGENTA, (27, 28)), 'cat': (BWHITE, (29, 30)), 'bundle': (BYELLOW, (31,)), 'spanner': (BWHITE, (32,)),
    'boom': (BRED, (33,)), 'zap': (BYELLOW, (35, 37)), 'splosh': (BCYAN, (38,)), 'paper': (BWHITE, (48, 49, 50, 51)),
}
KIND_OF = {n: k for k, (c, ns) in KINDS.items() for n in ns}
PAL_OF = {k: i for i, k in enumerate(KINDS)}
PAIRS = {25: (26, 24, 0), 27: (28, 12, 12)}     # a car's first half: the second, and where it stands from the first (x, rows up)
PAPER0, STEP24, LAST24 = 48, 0x90, 38           # not-address: a picture's size in bytes

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'paperboy_colours.json')    # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/paperboy_colours.json', 'clear': True,
            'note': 'Paperboy colour map (docs/COLOURS.md): key = picture byte (hex address, check = its value), bit = pixel, or '
                    'R<picture>:<x>,<y> for a pixel of the margin round it (bit 0), or BODY / INSIDE / OUTLINE <kind> for a whole part (bit 0). '
                    'Colours 1-15 Spectrum, 16 black, 256 + n the Next colour n (RRRGGGBB); the fourth field marks transparent pixels.'}
RECOLOUR['roles'] = dict(banks=(PBANK,), body=BODY, inside=INSIDE, outline=OUTLINE)     # figpaint: any figure can be painted
scenery_map = scenerypaint.ula_map

PLOT, PAPERC, LAND, PATCH, COPY, MOVE, CLEAR = (S('plotter.entry'), S('local.paper.call'), S('local.land.call'), S('local.patch.call'),
                                                S('copier.entry'), S('local.scroll.done'), S('local.buffer.clear'))
PAPERP, GFX, PGFX, BUF = S('local.paper.plotter'), S('gfx.table'), S('local.paper.gfx'), S('buffer.base')
HIT = S('local.hit.call') + 3
SIGNS = {S('local.sign.%s.call' % x) + 3 for x in 'abc'}
STEP, WTOP = S('local.step'), S('local.window.top')
STRIDE, COLS, ROWS, BUF_ROWS = 25, 22, 120, 128
SITES = {       # addr: (hook symbol, kind, opcode, where the original and the hook meet; the copy: its return)
    PLOT: ('e_plot', 'plot', 0xC3, PLOT + 3), PAPERC: ('e_paper', 'paper', 0xCD, PAPERP), LAND: ('e_land', 'land', 0xCD, PAPERP),
    PATCH: ('e_patch', 'patch', 0xCD, PAPERP), COPY: ('e_copy', 'copy', 0xC3, None), MOVE: ('e_move', 'move', 0xCD, MOVE + 3),
    CLEAR: ('e_clear', 'clear', 0xCD, CLEAR + 3),
}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_paperboy(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: the game's pictures -> parts (body, inside, outline) -> patterns and palettes
# ---------------------------------------------------------------------------------------------

def raw(peek, n):
    """(ink {(x, y): (byte address, bit)}, every pixel the mask blanks or the ink sets {(x, y): the same}, size) of picture n, top line 0."""
    a, size = (PGFX + 16 * (n - PAPER0), 8) if n >= PAPER0 else (GFX + STEP24 * n, 24)
    w, ink, body = size // 8, {}, {}
    for r in range(size):
        for c in range(w):
            v, m = peek(a + r * w + c), peek(a + size * w + r * w + c)
            for b in range(8):
                p, e = (8 * c + b, size - 1 - r), (a + r * w + c, b)
                if v >> (7 - b) & 1:
                    ink[p] = e
                if v >> (7 - b) & 1 or not m >> (7 - b) & 1:
                    body[p] = e
    return ink, body, size


def parts(peek, n):
    """{(x, y): BODY, INSIDE or OUTLINE} of picture n and the set of pixels its sprites must cover (the drawing and one pixel on
    every side). A car's two halves are looked at together: one outline round both."""
    ink, body, size = raw(peek, n)
    other = set()
    for a, (b, dx, up) in PAIRS.items():
        if n in (a, b):
            i2, b2, _ = raw(peek, b if n == a else a)
            k = 1 if n == a else -1
            other = {(x + k * dx, y - k * up) for x, y in b2}
            break
    inner, ring = figoutline.trim(ink, set(body))
    out = {p: BODY if p in ink else INSIDE for p in inner}
    out.update((p, OUTLINE) for p in ring if p not in other)
    cover = {(x + i, y + j) for x, y in inner for i in (-1, 0, 1) for j in (-1, 0, 1)}
    return out, cover


def spectrum(v):
    """A map's colour value -> RRRGGGBB."""
    return v - 256 if v >= 256 else SPECTRUM[v % 16]


def paint(peek, cmap=None, outline=True):
    """({picture: {(x, y): palette entry}}, {kind: 16 colours}): the parts, then the colour map's painted pixels in the free entries."""
    cmap = cmap or {}
    pix, pals = {}, {}
    for kind, (col, ns) in KINDS.items():
        pal = [0, SPECTRUM[col], SPECTRUM[BLACK], SPECTRUM[OUTLINE_COLOUR]] + [0] * len(FREE)
        gone = set() if outline else {OUTLINE}
        for name, i in (('BODY', BODY), ('INSIDE', INSIDE), ('OUTLINE', OUTLINE)):
            e = cmap.get('%s %s' % (name, kind)) or cmap.get(name)
            if e and len(e) > 3 and e[3] & 0x80:
                gone.add(i)
            elif e and e[2][0]:
                pal[i] = spectrum(e[2][0])
        free = {}
        for n in ns:
            got, cover = parts(peek, n)
            ink, body, size = raw(peek, n)
            out = {p: v for p, v in got.items() if v not in gone}
            for p in cover:
                x, y = p
                if 0 <= x < size and 0 <= y < size:
                    a, bit = (PGFX + 16 * (n - PAPER0) if n >= PAPER0 else GFX + STEP24 * n) + (size - 1 - y) * (size // 8) + x // 8, x % 8
                    e = cmap.get('%04X' % a)
                    e = e if e and e[0] == peek(a) else None
                else:
                    e, bit = cmap.get('R%d:%d,%d' % (n, x, y)), 0
                if not e:
                    continue
                if len(e) > 3 and e[3] & 0x80 >> bit:
                    out.pop(p, None)
                elif e[2][bit]:
                    i = free.setdefault(spectrum(e[2][bit]), FREE[0] + len(free))
                    if i > 15:
                        raise ValueError('%s: more than %d painted colours' % (kind, len(FREE)))
                    pal[i] = spectrum(e[2][bit])
                    out[p] = i
            pix[n] = out
        pals[kind] = pal
    return pix, pals


def cut(cover):
    """The 16 x 16 tiles over a set of pixels: strips of 16 lines from the top, tiles from each strip's left pixel. Fixed by the
    game's picture, never by its painting."""
    out, left = [], set(cover)
    while left:
        y0 = min(y for x, y in left)
        strip = {p for p in left if p[1] < y0 + 16}
        left -= strip
        while strip:
            x0 = min(x for x, y in strip)
            out.append((x0, y0))
            strip = {p for p in strip if p[0] >= x0 + 16}
    return out


def make_tables(peek, cmap=None, outline=True):
    """-> (figure table, palettes, 16K of patterns, number of patterns). Every picture has patterns of its own, so each can be painted alone."""
    pix, pals = paint(peek, cmap, outline)
    ptr, body, pats = bytearray(128), bytearray([0]), bytearray()
    for i in range(64):
        ptr[2 * i:2 * i + 2] = (FTAB + 128).to_bytes(2, 'little')       # no tiles
    for n in sorted(pix):
        ts = cut(parts(peek, n)[1])
        key = n if n >= PAPER0 else n * STEP24 >> 7
        ptr[2 * key:2 * key + 2] = (FTAB + 128 + len(body)).to_bytes(2, 'little')
        body.append(len(ts))
        up = 16 if n >= PAPER0 else 0           # an 8-line picture's top line is 16 lines lower
        done = {}
        for x0, y0 in ts:
            t = bytearray(128)
            for (x, y), v in pix[n].items():
                if x0 <= x < x0 + 16 and y0 <= y < y0 + 16 and (x, y) not in done:
                    done[x, y] = 1
                    t[(y - y0) * 8 + (x - x0) // 2] |= v << (0 if (x - x0) & 1 else 4)
            k = len(pats) // 128
            pats += t
            body += bytes([x0 & 255, y0 + up & 255, PAL_OF[KIND_OF[n]] << 4, 0xC0 | k >> 1, 0x80 | (k & 1) << 6])
        if len(done) != len(pix[n]):
            raise ValueError('picture %d: pixels outside its sprites' % n)
    if FTAB + 128 + len(body) > FTAB_END or len(pats) > 128 * 128:
        raise ValueError('figure tables too long: %d bytes, %d patterns' % (len(body), len(pats) // 128))
    return bytes(ptr + body), bytes(v for k in KINDS for v in pals[k]), bytes(pats).ljust(hwaddr.BANK_SIZE, b'\0'), len(pats) // 128


def colour_identity(peek):
    import hashlib
    h = hashlib.md5(bytes(peek(GFX + i) for i in range((LAST24 + 1) * STEP24)) + bytes(peek(PGFX + i) for i in range(64)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'paperboy-gfx-1: %04X picture byte, bit = pixel; R<n>:<x>,<y> margin',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Paperboy figures -> hardware sprites (alt ROM + state page; the game draws as before, the copy is replaced)'

    def __init__(self, prof=None, colours=None, outline=True):
        self.prof = prof or load_profile()
        if colours is None:
            from .recolour import build_colours_path
            from .coloursheet import load
            colours = load(build_colours_path(COLOURS))
        self.cmap, self.outline = colours, outline
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.page_code, self.stub_extra = (bytes.fromhex(h[k]) for k in ('rom', 'page', 'setup'))
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = self.keep_printer_buffer = True
        self.tail_addr = None
        self.slot1 = (ALT_PAGE, ROM_ORG + len(self.rom_code))
        self.altrom = (ROM_ORG, self.slot1[1] + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.altrom[1]]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, kind, op, meet) in SITES.items()]
        self.extra_banks, self.hook_page_data = {}, b''

    def prepare(self, peek):
        """The state page and the patterns from the game's pictures."""
        if len(self.page_code) > FTAB:
            raise ValueError('state page code reaches the tables')
        page = bytearray(PAGE_LEN)
        page[:len(self.page_code)] = self.page_code
        tab, pal, self.patterns, self.n_patterns = make_tables(peek, self.cmap, self.outline)
        page[FTAB:FTAB + len(tab)] = tab
        page[PAL:PAL + len(pal)] = pal
        self.hook_page_data = bytes(page)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE), PBANK: self.patterns}
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Paperboy patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Paperboy dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.prepare(View.memory.__getitem__)


def banks_of(nex):
    from .recolour import banks
    return banks(nex)


def paint_figures(nex):
    """{'kind:picture': ('at', [(x, y, pattern)])} for figpaint: read from the build's own figure table."""
    page, out = banks_of(nex)[STATE // 2][PAGE * (STATE & 1):], {}
    for n, kind in KIND_OF.items():
        key = n if n >= PAPER0 else n * STEP24 >> 7
        q = int.from_bytes(page[FTAB + 2 * key:FTAB + 2 * key + 2], 'little')
        rows = [page[q + 1 + 5 * i:q + 6 + 5 * i] for i in range(page[q])]
        out['%s:%d' % (kind, n)] = ('at', [(x - 256 if x > 127 else x, y - 256 if y > 127 else y, (p & 63) << 1 | e >> 6 & 1) for x, y, c, p, e in rows])
    return out


def recolour(nex, cmap):
    """A build's bytes with another colour map: patterns and palettes only, no code. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(3)) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    page = bytearray(have[STATE // 2])
    o = PAGE * (STATE & 1)
    if bytes(page[o:o + FTAB_END]) != p.hook_page_data[:FTAB_END]:
        raise ValueError('hook code or figure table differs from this version\'s')
    page[o + PAL:o + PAL + 256] = p.hook_page_data[PAL:PAL + 256]
    out, changed = splice(nex, {STATE // 2: bytes(page), PBANK: p.patterns})
    return out, {'banks changed': changed}


def build(z80, out, name, say=print):
    import hashlib
    from .coloursheet import load
    from .recolour import build_colours_path
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()                                # noqa: E731
    good, patch = True, None
    for label, tag, p in (('Plain     ', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites   ', '_sprites', Patch()),
                          ('No outline', '_nooutline', Patch(outline=False)),
                          ('White boy ', '_whiteboy', Patch(colours=dict(load(build_colours_path(COLOURS)), **WHITE_BOY)))):
        f = os.path.join(out, name + tag + '.nex')
        zt.convert(z80, f, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = tailplace.boot_check(f, z80, p) + tailplace.boot_check(f, z80, p, nexload=True)
        say('%s: %s  %s  boot %s' % (label, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        patch = p if tag == '_sprites' else patch
    b0, b1, b2 = (open(os.path.join(out, name + t + '.nex'), 'rb').read() for t in ('_sprites', '_whiteboy', '_nooutline'))
    pats = banks_of(b0)[PBANK]
    diff = [i for i in range(len(b0)) if b0[i] != b1[i]] if len(b0) == len(b1) else []
    d2 = [k for k, v in banks_of(b0).items() if banks_of(b2)[k] != v]
    painted, info = recolour(b0, WHITE_BOY)
    fine = len(diff) == 1 and d2 == [PBANK] and painted == b1 and len(pats) == RAM
    good = good and fine
    say('Options   : white boy: 1 byte; no outline: pattern data only; painting the finished file gives the same build: %s' % ('OK' if fine else 'FAULT'))
    say(tailplace.line(patch.info))
    say('Patterns  : %d of 128; %d of 16 palettes, %d of 15 colours in each free for painting' % (patch.n_patterns, len(KINDS), len(FREE)))
    return good, patch


# ---------------------------------------------------------------------------------------------
# verify: the recording is the original; at every site the hook runs beside the original's own code
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None, m=None):
        self.get, self.ov, self.romw, self.psite, self.m, self.log = get, {}, 0, psite or {}, m, []

    def __getitem__(self, a):
        if self.m and a < RAM:
            m = self.m
            if a < PAGE:
                return m.state[a] if m.nm.nr.get(hwaddr.NR_MMU0) == STATE else m.alt[a]
            pg = m.nm.nr.get(NR_MMU1, 0xFF)
            return m.alt[a] if pg == 0xFF else m.state[a - PAGE] if pg == STATE else m.patch.patterns[(pg - PATPG) * PAGE + a - PAGE]
        for d in (self.ov, self.psite):
            v = d.get(a)
            if v is not None:
                return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
            if self.m and a < hwaddr.ATTR:
                self.log.append((a, self.m.nm.now()))
        elif self.m and a < PAGE and self.m.nm.nr.get(hwaddr.NR_MMU0) == STATE:
            self.m.state[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(sim, stop, sp=None, limit=400000):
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
LINES, T_LINE = 312, 224


class Machine:
    """The patched Next beside the original: its registers and sprites (nm), palette, clip window, state page, alt ROM."""

    def __init__(self, patch):
        from .build import rom48
        from .hooklib import NextModel
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.alt = bytearray(rom48())
        self.alt[PAGE:RAM] = patch.page
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        self.state = bytearray(PAGE)
        self.state[:PAGE_LEN] = patch.hook_page_data
        self.clip, self.clip_i, self.pal, self.pal_i = [0, 255, 0, 191], 0, {}, 0
        full = _Ov(lambda a: 0, m=self)
        full.ov.update((SETUP_ORG + i, v) for i, v in enumerate(patch.stub_extra))
        self.nm = NextModel(Simulator(bytearray(65536), {}), speed=0)
        self.nm.nr[hwaddr.NR_MMU0] = self.nm.nr[NR_MMU1] = 0xFF
        sim = _rw()(full, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim)
        full.ov[STUB_SP], full.ov[STUB_SP + 1] = 0xFE, 0xFF
        if not _run(sim, STUB_SP + 0xE):        # not-address: the return word above
            raise ValueError('setup does not return')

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
        """{(x, y): palette * 16 + entry} the visible sprites show on the 256 x 192 screen inside the clip window; a later one in front."""
        out, nm = {}, self.nm
        x1, x2, y1, y2 = self.clip
        for a in nm.attrs if nm.nr.get(0x15, 0) & 0x41 == 1 else ():
            if a[3] & 0x80:
                x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] + (a[4] & 1) * 256 - 32
                base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
                for j in range(16):
                    if y1 <= y + j <= y2:
                        for k in range(16):
                            v = nm.pattern[base + j * 8 + k // 2]
                            v = v & 15 if k & 1 else v >> 4
                            if v and x1 <= x + k <= x2:
                                out[x + k, y + j] = (a[2] & 0xF0) + v
        return out

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)


def _w(get, a):
    return get(a) | get(a + 1) << 8


def street(get):
    """The window's part of the buffer, the lowest row first."""
    return bytes(get(BUF + r * STRIDE + i) for r in range(ROWS) for i in range(COLS))


def scr(r):
    """Screen address of the window's row r, the lowest first."""
    y = WIN[1] + ROWS - 1 - r
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | 1       # not-address: the display's layout


class Canvas:
    """What must be shown, by the original's own calls: the bare street, this pass's figures and the ones lying in the street."""

    def __init__(self, patch, peek):
        self.pix, self.pals = paint(peek, patch.cmap, patch.outline)
        self.raw = {n: raw(peek, n) for n in self.pix}
        self.peek, self.figs, self.lies, self.clean = peek, [], [], None

    @staticmethod
    def num(pc, R):
        hl = R[6] << 8 | R[7]
        return PAPER0 + (hl >> 4 & 3) if pc != PLOT else hl // STEP24

    def plot(self, pc, get, R):
        """-> what the call is: 'figure', 'lies' or 'street'."""
        n, x, c = self.num(pc, R), R[2], R[3]
        size = 8 if n >= PAPER0 else 24
        back = _w(get, R[12])
        kind = {PAPERC: 'figure', LAND: 'lies', PATCH: 'street'}.get(pc) or ('lies' if back == HIT else 'street' if back in SIGNS else 'figure')
        if kind == 'figure':
            if not self.figs:
                self.clean = street(get)
            self.figs.append((n, x, c, pc == PAPERC and R[7] > 0x30))      # not-address: past the four pictures
            return kind
        self.lies = [q for q in self.lies if not (q[1] < x + size and x < q[1] + q[3] and q[2] < c + size and c < q[2] + q[3])]
        if kind == 'lies' and 25 <= c <= 144 - size and x < 176:        # not-address: whole inside the window's rows
            self.lies = (self.lies + [(n, x, c, size)])[:MAXLIE]
        return kind

    def moved(self, k):
        self.lies = [(n, x - k, c - k, s) for n, x, c, s in self.lies if x - k + s > 0 and c - k + s > 25]      # not-address: row 25

    def shown(self):
        """({(x, y): palette * 16 + entry}, {(x, y): what the original shows there: 0, 1 or None (outline)}, the cut-outs' other pixels)."""
        px, bits, loose = {}, {}, set()
        for n, x, c, odd in [q[:3] + (False,) for q in self.lies] + self.figs:
            if n not in self.pix or x >= 176 or not 2 <= c < 144:       # not-address: as the plotters
                continue
            size = 8 if n >= PAPER0 else 24
            x0, y0, pal = WIN[0] + x, 208 - c - size, PAL_OF[KIND_OF[n]] * 16       # not-address: row c is the lowest line
            ink, body, _ = self.raw[n]
            for (i, j) in body:
                if (i, j) not in self.pix[n]:
                    loose.add((x0 + i, y0 + j))
                    bits.pop((x0 + i, y0 + j), None)
            for (i, j), v in self.pix[n].items():
                p = x0 + i, y0 + j
                if WIN[0] <= p[0] <= WIN[2] and WIN[1] <= p[1] <= WIN[3]:
                    px[p] = pal + v
                    # a paper's first picture is read past the four (the original shows eight stray bytes): the build shows a paper
                    bits[p] = int((i, j) in ink) if (i, j) in body and not odd else None
                    loose.discard(p)
        return px, bits, loose


def event(m, pc, get, R, c, canvas):
    """One site: the original's code and the hook from the same state; the patched machine m carries on. -> failures"""
    from .simpool import machine
    kind, stop, sp, fl = SITES[pc][1], SITES[pc][3], None, []
    if kind == 'copy':
        stop, sp = _w(get, R[12]), (R[12] + 2) & 0xFFFF
    what = canvas.plot(pc, get, R) if pc in (PLOT, PAPERC, LAND, PATCH) else kind
    c['events ' + what] += 1
    o = _Ov(get)
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop, sp):
        return ['original did not reach the return']
    p = _Ov(get, m.psite, m)
    sim = machine(_rw(), p, list(R), 'p')
    m.bind(sim)
    nm = m.nm
    speed, nm.events, t0 = nm.nr.get(7, 0), [], nm.now()
    try:
        if not _run(sim, stop, sp):
            return ['hook did not reach the return']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    c['T original ' + what] += so.registers[25] - R[25]
    c['T patched ' + what] += int(nm.now() - t0)
    if so.registers[26]:
        fl.append('interrupts are on at %s' % SITES[pc][0])
    for i in CMP:
        if so.registers[i] != sim.registers[i]:
            fl.append('register %d at %s: original %02X, patched %02X' % (i, SITES[pc][0], so.registers[i], sim.registers[i]))
    if p.romw != o.romw:
        fl.append('writes below the RAM: original %d, patched %d' % (o.romw, p.romw))
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored')
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF or nm.nr.get(NR_MMU1) != 0xFF:
        fl.append('slot 0 or 1 not given back')
    for ad in set(o.ov) | set(p.ov):
        if not (hwaddr.SCREEN <= ad < hwaddr.ATTR and kind == 'copy') and not so.registers[12] - 64 <= ad < so.registers[12] and o[ad] != p[ad]:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, o[ad], p[ad]))
            break
    if kind == 'move':
        canvas.moved(get(STEP))
    elif kind == 'clear':
        canvas.lies = []
    elif kind == 'copy':
        fl += _copy_check(m, get, o, p, c, canvas)
        canvas.figs = []
    return fl


def _copy_check(m, get, o, p, c, canvas):
    fl, nm = [], m.nm
    clean = canvas.clean if canvas.figs else street(get)
    done = set()
    for r in range(ROWS):
        s = scr(r)
        done.update(range(s, s + COLS))
        if any(p[s + i] != clean[r * COLS + i] for i in range(COLS)):
            fl.append('screen row %d is not the bare street' % r)
            break
        if any(o[s + i] != get(BUF + r * STRIDE + i) for i in range(COLS)):
            fl.append('the original\'s copy is not the buffer')
            break
    else:
        if any(ad not in done for ad in set(o.ov) | set(p.ov) if hwaddr.SCREEN <= ad < hwaddr.ATTR):
            fl.append('screen outside the window written')
    # the beam: every row and the sprites change in one stretch while the beam is on its way to them
    if p.log:
        t0 = p.log[0][1]
        first = t0 / T_LINE % LINES
        for ad, t in p.log:
            y = (ad >> 5 & 0xC0) | (ad >> 2 & 0x38) | (ad >> 8 & 7)
            if first >= WIN[2] and first + (t - t0) / T_LINE >= LINES + y or first < WIN[2] and first + (t - t0) / T_LINE >= y:
                fl.append('beam: line %d written behind the beam (from line %d)' % (y, first))
                break
        c['copies begun in the window'] += WIN[1] <= first <= WIN[3]
    ev = [e[0] for e in nm.events if e[0] != 's']
    if 'p' in ev:
        fl.append('patterns uploaded in play')
    px, bits, loose = canvas.shown()
    got = m.sprites()
    c['copies checked'] += 1
    c['figures checked'] += len(canvas.figs)
    c['papers just thrown'] += sum(q[3] for q in canvas.figs)
    c['lying figures checked'] += len(canvas.lies)
    c['max sprites shown'] = max(c['max sprites shown'], m.shown())
    c['figures in one copy, most'] = max(c['figures in one copy, most'], len(canvas.figs) + len(canvas.lies))
    c['sprite pixels compared'] += len(px)
    if got != px:
        a, b = set(got.items()), set(px.items())
        fl.append('sprite pixels differ: %d shown, %d expected; first extra %s missing %s' % (len(got), len(px), sorted(a - b)[:3], sorted(b - a)[:3]))
    if bytes(m.pal.get(i, 0) for i in range(256)) != b''.join(bytes(canvas.pals[k]) for k in KINDS):
        fl.append('sprite palettes differ')
    # the picture: the original's screen against the street with the sprites over it
    bad, where = 0, None
    for (x, y), v in list(bits.items()) + [(q, None) for q in loose]:
        if not (WIN[0] <= x <= WIN[2] and WIN[1] <= y <= WIN[3]):
            continue
        i, bit = (WIN[1] + ROWS - 1 - y) * COLS + (x >> 3) - 1, 7 - (x & 7)
        want = get(BUF + (WIN[1] + ROWS - 1 - y) * STRIDE + (x >> 3) - 1) >> bit & 1
        if v is None:
            c['outline and trimmed pixels that differ from the original'] += (0 if (x, y) in px else clean[i] >> bit & 1) != want
        else:
            c['picture pixels compared'] += 1
            bad += v != want
            where = where or (v != want and (x, y)) or None
    if bad:
        fl.append('picture: %d pixels of a figure differ from the original, first %s; figures %s, lying %s' % (bad, where, canvas.figs, canvas.lies))
    for x, y in {(x >> 3, y >> 3) for x, y in px}:      # colour cells: the build writes none
        ad = hwaddr.ATTR + 32 * y + x
        c['visible colour cells checked'] += 1
        c['visible colour cells holding a figure colour'] += p[ad] != get(ad)
    return fl


def verify(patch, rzx_path, stop=None, collect=0):
    """Replay the RZX (the original); at every site the original and the patched code from the same state. -> (Counter, examples, states)."""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    st = {'frame': 0, 'm': None, 'canvas': None}

    def on_frame_end(sim):
        st['frame'] += 1

    def on_pc(pc, sim):
        get, R = sim.memory.__getitem__, list(sim.registers)
        if st['m'] is None:
            if not patch.hook_page_data:
                patch.prepare(get)
            st['m'], st['canvas'] = Machine(patch), Canvas(patch, bytes(map(get, range(65536))).__getitem__)
        if collect and len(states[pc]) < collect:
            states[pc].append((R, bytes(map(get, range(65536)))))
        for f in event(st['m'], pc, get, R, c, st['canvas']):
            k = f.split(':')[0][:60]
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((st['frame'], hex(pc), f[:200]))
    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        c['replay desynchronised!'], ex['replay'] = 1, [err[:80]]
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def unit_tests(patch, states):
    """What the recording may not reach: every picture at the window's edges and inside, random passes at all four speeds with
    figures that are hit, papers that land, signs and patches over them, the street's steps and a cleared buffer."""
    import random
    u = collections.Counter()
    if not states.get(COPY) or not states.get(PLOT):
        return u
    R0, mem0 = states[PLOT][0]
    Rc, memc = states[COPY][0]
    peek, rnd = mem0.__getitem__, random.Random(1986)
    figure = _w(mem0.__getitem__, R0[12])
    from skoolkit.simulator import Simulator

    def go(m, canvas, mem, pc, cn, **kw):
        """One event on mem; the original's own code then runs there for the next one."""
        R = list(R0 if pc != COPY else Rc)
        R[24], R[26] = pc, 0
        for k, v in kw.items():
            if k == 'hl':
                R[6], R[7] = v >> 8, v & 255
            elif k != 'back':
                R['bc'.index(k) + 2] = v
        sp = R[12]
        if pc in (PLOT, COPY):
            mem[sp:sp + 2] = kw.get('back', figure).to_bytes(2, 'little')
        fl = event(m, pc, mem.__getitem__, R, cn, canvas)
        if pc in (PLOT, PAPERC, LAND, PATCH):
            sim = Simulator(mem, {})
            sim.registers[:] = R
            _run(sim, pc + 3 if pc != PLOT else kw.get('back', figure), None if pc != PLOT else sp + 2)
        elif pc == CLEAR:
            mem[BUF:BUF + STRIDE * BUF_ROWS] = bytes(STRIDE * BUF_ROWS)
        return fl

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + str(fl[0])[:250]] = 1
    nums = sorted(KIND_OF)
    m, canvas, c = Machine(patch), Canvas(patch, peek), collections.Counter()
    for n in nums:
        for x, y in ((80, 80), (0, 60), (171, 100), (175, 24), (60, 2), (90, 143), (33, 144), (97, 0), (200, 80)):
            mem = bytearray(memc)
            pc, hl = (PAPERC, 16 * (n - PAPER0)) if n >= PAPER0 else (PLOT, STEP24 * n)
            fl = go(m, canvas, mem, pc, c, hl=hl, b=x, c=y)
            ok('every picture inside and at the edges', fl + go(m, canvas, mem, COPY, c))
    for k in range(24):
        m, canvas, c, fl, mem = Machine(patch), Canvas(patch, peek), collections.Counter(), [], bytearray(memc)
        m.nm.set_speed(k % 4)
        for r in range(6):
            mem[STEP] = rnd.choice((1, 2, 4))
            fl += go(m, canvas, mem, MOVE, c)
            rows = [bytes(mem[BUF + STRIDE * i:BUF + STRIDE * (i + 1)]) for i in range(BUF_ROWS)]
            q = mem[STEP]               # the buffer as the game's scroll leaves it: q dots left, q rows down
            for i in range(BUF_ROWS - q):
                v = int.from_bytes(rows[i + q], 'big') << q & (1 << 8 * STRIDE) - 1
                mem[BUF + STRIDE * i:BUF + STRIDE * (i + 1)] = v.to_bytes(STRIDE, 'big')
            for i in range(rnd.randrange(4)):
                n, x, y = rnd.choice(nums), rnd.randrange(0, 176), rnd.randrange(20, 146)
                pc, hl = (LAND, 16 * (n - PAPER0)) if n >= PAPER0 else (PLOT, STEP24 * n)
                fl += go(m, canvas, mem, pc, c, hl=hl, b=x, c=y, back=HIT)
            if rnd.random() < 0.4:
                fl += go(m, canvas, mem, PLOT, c, hl=STEP24 * 34, b=rnd.randrange(150), c=rnd.randrange(25, 120), back=rnd.choice(sorted(SIGNS)))
            if rnd.random() < 0.3:
                fl += go(m, canvas, mem, PATCH, c, hl=0x50, b=rnd.randrange(170), c=rnd.randrange(25, 136))
            if rnd.random() < 0.1:
                fl += go(m, canvas, mem, CLEAR, c)
            before = bytes(mem)
            for i in range(rnd.randrange(9)):
                n, x, y = rnd.choice(nums), rnd.randrange(0, 177), rnd.randrange(0, 150)
                pc, hl = (PAPERC, 16 * (n - PAPER0)) if n >= PAPER0 else (PLOT, STEP24 * n)
                fl += go(m, canvas, mem, pc, c, hl=hl, b=x, c=y)
            fl += go(m, canvas, mem, COPY, c)
            mem[BUF:BUF + STRIDE * BUF_ROWS] = before[BUF:BUF + STRIDE * BUF_ROWS]          # the figures out again
        ok('random passes, speed %d' % (k % 4), fl)
        u['lying figures in the random passes'] += c['lying figures checked']
        u['most sprites in a random pass'] = max(u['most sprites in a random pass'], c['max sprites shown'])
    # painting: a map changes patterns and palettes only, and the same machine shows it
    a = GFX + STEP24 * 3 + 30
    cmap = {'%04X' % (a + i): [peek(a + i), 0, [1 + (i + b) % 12 for b in range(8)]] for i in range(12)}
    cmap['OUTLINE boy'] = [0, 0, [BYELLOW] + [0] * 7]
    cmap['OUTLINE van'] = [0, 0, [0] * 8, 0x80]
    q = Patch(prof=patch.prof, colours=cmap, outline=patch.outline).prepare(peek)
    fl = [] if q.hook_page_data[:FTAB_END] == patch.hook_page_data[:FTAB_END] else ['painting changes code or tables']
    m, canvas, mem, c = Machine(q), Canvas(q, peek), bytearray(memc), collections.Counter()
    for n, x in ((3, 40), (27, 90), (28, 102)):
        fl += go(m, canvas, mem, PLOT, c, hl=STEP24 * n, b=x, c=70)
    fl += go(m, canvas, mem, COPY, c)
    ok('a painted map', fl if len(set(m.sprites().values())) > 8 else fl + ['too few colours shown'])
    return u


NEGATIVES = {   # name: (block, symbol, bytes)
    'figures not noted': ('rom', 'neg_plot', b'\0\0\0'),
    'papers not noted': ('rom', 'neg_paper', b'\0\0\0'),
    'street not saved before the figures': ('page', 'neg_save', b'\0\0\0'),
    'sprites not sent': ('page', 'neg_commit', b'\0\0\0'),
    'the beam not waited for': ('page', 'neg_zone', b'\0\0\0'),
    'a hit figure loses its colour': ('page', 'neg_lie', b'\0\0\0'),
    'lying figures not shown': ('page', 'neg_lies', b'\0\0\0'),
    'lying figures left when the street is cleared': ('rom', 'neg_clear', b'\0\0\0'),
    'wrong colour': None,
}


def _broken(patch, what):
    import copy
    if NEGATIVES[what] is None:
        q = Patch(prof=patch.prof, colours=patch.cmap, outline=patch.outline)
        base = q.prepare

        def prepare(peek):
            base(peek)
            b = bytearray(q.hook_page_data)
            b[PAL + BODY] ^= 0x1C
            q.hook_page_data = bytes(b)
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
    c, ex, states = verify(patch, r, stop=quick, collect=2)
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
            cq = verify(q, r, stop=min(quick or 1300, 1300))[0]
            bad = [k for k in cq if k.endswith('!')]
            if not bad:
                if not q.hook_page_data:
                    q.prepare(states[PLOT][0][1].__getitem__)
                bad = [k for k in unit_tests(q, states) if k.endswith('FAIL!')]
            outcome[nname] = bool(bad)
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
    say('Verify    : %s  %d frames, %d copies, %d figures and %d lying ones (%d sprite pixels, %d picture pixels), max %d sprites, %d '
        'figures -> %s' % (os.path.basename(r), c['frames'], c['copies checked'], c['figures checked'], c['lying figures checked'],
                           c['sprite pixels compared'], c['picture pixels compared'], c['max sprites shown'], c['figures in one copy, most'],
                           'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for kind in ('figure', 'lies', 'street', 'move', 'clear', 'copy'):
        n = c['events ' + kind]
        if n:
            say('            %s: %d, T each: original %d, build %d' % (kind, n, c['T original ' + kind] // n, c['T patched ' + kind] // n))
    for k in sorted(c):
        if 'outline' in k or 'begun' in k or 'thrown' in k or k.startswith('visible'):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def visiblecheck_report(c):
    from . import visiblecheck
    visiblecheck.report(runchecks.RUN, 'the screen attribute byte of every cell under a sprite pixel after each copy, build '
                        'against original', c['visible colour cells checked'], c['visible colour cells holding a figure colour'], 0,
                        'figures paint no colour cells in the original: the plotters write the back buffer only and the window\'s '
                        'colours are set per street')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : paperboy (figures noted at the plotters, shown as sprites with the copy of the bare street)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    outs['toggles'][WHITE_MENU] = {'logic': False, 'what': 'the paperboy in dark white; the default is the original\'s bright cyan',
                                   'default': name + '_whiteboy.nex', 'loading': None, 'colours': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
