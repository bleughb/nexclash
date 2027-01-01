"""City Connection (Lemos, Manuel, 1988, 48K) - engine 'city_connection': every moving figure as hardware sprites.
Facts and design: games/city_connection.md; hooks: asm/city_connection_hooks.asm; the game's places:
docs/sites/city_connection.json ("register": true; no game address stands in this module).

The game draws its figures into a picture buffer (a whole screen in the Spectrum's order), tests them there against each other
and copies the buffer to the screen: all of that still runs. A figure's body is the ink of the cells it stands on; only its
colour is wrong. So it stays on the ULA and a sprite that covers its whole body lies on it: the body, what the figure's own mask
blanks inside it and a 1-pixel outline (up, down, left, right; the ring the game's mask blanks round the body), each in one fixed
palette entry a figure kind (KINDS). The car is black, its windows and its outline dark white; the others have black details and outlines. One hook, at the copy: it reads the figures from the game's records,
shows the sprites and copies while the beam is below the picture, and waits until the original's copy would have ended.
"""
import collections
import copy
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable, startauto, startpics

ENGINE = 'city_connection'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x3920                # not-address: free bytes of the 48K ROM
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
PAGE_LEN = 0x1E00               # not-address: the state page up to its variables
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PBANKS = (13, 14, 15, 16)       # the fixed patterns; 16 patterns of pieces for each picture of the car
NR_MMU1 = hwaddr.NR_MMU0 + 1
CODE_END, FTAB, FTAB_END = 0x0A00, 0x1000, 0x1E00       # not-address: state page offsets
VIEW = (24, 24, 231, 183)       # the window the game copies, less its lowest road
OFF = 32                        # sprite x, y of the screen's corner
NFIX, SPIECE, SDYN = 94, 94, 110        # pattern slots: fixed, the car's pieces, cut by a road
SCREEN_TOP = hwaddr.ATTR + 767
LINE = 224                      # not-address: T a line

# ---- the colours: palette entries of a figure kind's body, inside (windows, details) and outline ----
CAR, CAR_IN, CAR_OUT, IN, OUT, BRED, BWHITE, BYELLOW, RED = range(1, 10)
PALETTE = [0x00, 0xB6, 0xB6, 0x00, 0x00, 0xE0, 0xFF, 0xFC, 0xA0,        # RRRGGGBB, entries 1-9 as named above
           0x02, 0x03, 0x14, 0x1C, 0x1F, 0xE7]                          # entries 10-15, for painting: no figure has them
KINDS = {'car': (CAR, CAR_IN, CAR_OUT), 'van': (BRED, IN, OUT), 'cat': (BWHITE, IN, OUT), 'balloon': (BYELLOW, IN, OUT),
         'oil': (BYELLOW, IN, OUT), 'spike': (BRED, IN, OUT), 'can': (RED, IN, OUT)}
PARTS = ('body', 'inside', 'outline')   # what a paint file's "figures" section changes
BLANK = {CAR_IN, CAR_OUT, IN, OUT}      # entries that lie on blanked pixels, never on a figure's ink
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'city_connection_colours.json')    # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/city_connection_colours.json', 'clear': False,
            'note': 'City Connection colour map (docs/COLOURS.md): key = picture byte (hex address, check = its value), bit = '
                    'pixel; a painted pixel of a figure takes the palette entry given (10-15 for painting), the rest keep the figure kind\'s. '
                    '"figures": {"*", kind or kind:picture: {"body", "inside", "outline": entry}}, outline 0: none.'}
scenery_map = scenerypaint.ula_map

COPY, LOOP, END = S('local.copy.wait'), S('local.copy.loop'), S('local.copy.end')
MASK, CANDRAW = S('local.plot.mask'), S('local.can.draw')
BUF = S('buffer.base')
SITES = {COPY: ('e_copy', 0xC3), END: ('e_end', 0xC3)}         # addr: (hook symbol, opcode)
WATCH = {COPY, MASK, CANDRAW}   # where the replay stops: the hook, and the game's plotters
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
TURNS = 463                     # not-address: turns of the game's wait before its copy
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR
CARS, VANS = 20, 8
PMASKS = S('local.piece.masks')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_city_connection(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: the game's masks and pictures -> pixels -> sprite tiles
# ---------------------------------------------------------------------------------------------

def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def figures(peek):
    """[(name, kind, mask address, picture address, bytes wide, lines, how)] in the order of the hook's figure numbers. how:
    'mask' = a mask, and its picture without the first and the last line (0x8A4E); 'whole' = every line of both; 'cell' = one
    cell, no mask."""
    car, van, cat, tab = S('local.gfx.car'), S('local.gfx.van'), S('local.gfx.cat'), S('local.car.table')
    out = []
    for k in range(CARS):
        o = _w(peek, tab + 4 * k + 2)
        out.append(('car %d' % k, 'car', car + 0x631 + o, car + o, peek(tab + 4 * k), peek(tab + 4 * k + 1), 'mask'))
    for k in range(VANS):
        out.append(('van %d' % k, 'van', van + 45 * k, van - 0x168 + 45 * k, 3, 15, 'mask'))
    for k in range(2):
        out.append(('cat %d' % k, 'cat', cat + 72 * k, cat + 72 * k + 36, 2, 18, 'mask'))
    b, o, s, d = S('local.gfx.balloon'), S('local.gfx.oil'), S('local.gfx.spike'), S('local.gfx.debris')
    out.append(('balloon', 'balloon', b, b - 32, 2, 16, 'mask'))
    out.append(('oil', 'oil', o, o + 20, 2, 10, 'mask'))
    out.append(('spike', 'spike', s, s + 12, 1, 11, 'whole'))
    out.append(('can', 'can', None, S('local.gfx.can'), 1, 8, 'cell'))
    out.append(('debris', 'car', d + 8, d, 1, 8, 'whole'))
    return out


def raw(peek, f):
    """(ink pixels {(x, y): (picture byte address, bit)}, blanked pixels) of a figure, as the game's plotter reads them."""
    name, kind, mask, pic, w, h, how = f
    ink, cut = {}, {}
    for y in range(h):
        for c in range(w):
            a = pic + y * w + c
            v = peek(a) if how != 'mask' or 1 <= y <= h - 2 else 0
            k = 0 if mask is None else peek(mask + y * w + c)
            for b in range(8):
                if v >> (7 - b) & 1:
                    ink[8 * c + b, y] = (a, b)
                if not k >> (7 - b) & 1:
                    cut[8 * c + b, y] = (a, b)
    return ink, cut


def enclosed(ink, cut, w, h):
    """The blanked pixels the ink encloses: pieces (joined up, down, left, right) that lie wholly in the blanked part."""
    left = {(x, y) for x in range(-1, w + 1) for y in range(-1, h + 1)} - set(ink)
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
        if piece <= set(cut) and (-1, -1) not in piece:
            out |= piece
    return out


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    from . import coloursheet
    d = json.load(open(p))
    return dict(coloursheet.load(p) if 'entries' in d else {}, **({'figures': d['figures']} if d.get('figures') else {}))


def parts(cmap, f):
    """The palette entries of a figure's body, inside and outline: its kind's, or a paint file's "figures" section."""
    out = dict(zip(PARTS, KINDS[f[1]]))
    name = f[0].split(' ')
    for k in ('*', f[1], '%s:%s' % (f[1], name[1] if name[1:] else name[0])):
        for part, v in ((cmap or {}).get('figures') or {}).get(k, {}).items():
            if part not in PARTS or type(v) is not int or not (part != 'outline') <= v <= 15:
                raise ValueError('figures %s: %s %r' % (k, part, v))
            out[part] = v
    return out


def figure_pixels(peek, f, cmap=None, outline=True):
    """{(x, y): palette index} of a figure: ink, enclosed blanks, a 1-pixel outline (0: none, its room stays)."""
    ink, cut = raw(peek, f)
    w, h = 8 * f[4], f[5]
    body = set(ink) | enclosed(ink, cut, w, h)
    part = parts(cmap, f)
    out = {p: part['outline'] if outline else 0 for p in figoutline.outline(body)}
    if f[1] == 'can':           # it stands on the road: no line below it
        out = {p: v for p, v in out.items() if p[1] < 8}
    for p in body:
        v = part['body' if p in ink else 'inside']
        a, bit = ink.get(p) or cut.get(p)
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][bit]:
            v = e[2][bit]
        out[p] = v
    return out


def piece_pixels(whole, i):
    """Piece i of a lost car: the 8 x 8 cell i % 4, i // 4 of its picture."""
    x0, y0 = i % 4 * 8, i // 4 * 8
    return {(x - x0, y - y0): v for (x, y), v in whole.items() if x0 <= x < x0 + 8 and y0 <= y < y0 + 8}


def pattern(pix, x0=0, y0=0):
    t = bytearray(128)
    for (x, y), v in pix.items():
        if x0 <= x < x0 + 16 and y0 <= y < y0 + 16:
            t[(y - y0) * 8 + (x - x0) // 2] |= v << (0 if (x - x0) & 1 else 4)
    return bytes(t)


def tiles(pix):
    """Pixels -> [(dx, dy, rows, 128 pattern bytes)]: strips of 16 lines from the top, 16-pixel tiles from each strip's left."""
    out = []
    left = dict(pix)
    while left:
        y0 = min(y for x, y in left)
        strip = {p for p in left if p[1] < y0 + 16}
        while strip:
            x0 = min(x for x, y in strip)
            mine = {p: left.pop(p) for p in strip if p[0] < x0 + 16}
            strip -= set(mine)
            out.append((x0, y0, max(y for x, y in mine) - y0 + 1, pattern(mine, x0, y0)))
    return out


def make_tables(peek, cmap=None, outline=True, at=None):
    """-> (the figure table for the state page, {bank: its pattern bytes}). at: a dict that is given where the figures' patterns lie."""
    figs = figures(peek)
    pix = [figure_pixels(peek, f, cmap, outline) for f in figs]
    ptr, body, pats = bytearray(2 * len(figs)), bytearray(), []
    for n, p in enumerate(pix):
        ts = tiles(p)
        ptr[2 * n:2 * n + 2] = (FTAB + 2 * len(figs) + len(body)).to_bytes(2, 'little')
        if at is not None:
            at['f%d' % n] = ('at', [(dx, dy, len(pats) + i) for i, (dx, dy, _r, _t) in enumerate(ts)])
        body.append(len(ts))
        for dx, dy, rows, t in ts:
            i = len(pats)
            pats.append(t)
            body += bytes([dx & 255, dy & 255, i, rows, PBANKS[0] * 2 + i // 64]) + (PAGE + i % 64 * 128).to_bytes(2, 'little')
    if FTAB + len(ptr) + len(body) > FTAB_END or len(pats) > NFIX:
        raise ValueError('figure tables too long: %d bytes, %d patterns' % (len(body), len(pats)))
    pieces = b''.join(pattern(piece_pixels(pix[k], i)) for k in range(CARS) for i in range(16))
    banks = {PBANKS[0]: b''.join(pats).ljust(RAM, b'\0')}
    for i, b in enumerate(PBANKS[1:]):
        banks[b] = pieces[i * RAM:(i + 1) * RAM].ljust(RAM, b'\0')
    return bytes(ptr + body), banks


def colour_identity(peek):
    import hashlib
    h = hashlib.md5()
    for f in figures(peek):
        n = f[4] * f[5]
        h.update(bytes(peek(f[3] + i) for i in range(n)) + bytes(peek(f[2] + i) for i in range(n) if f[2] is not None))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'city-gfx-1: %04X picture byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class _Pictures(startauto.Auto):
    """The finder's pictures (startauto.py), then the can by hand: figure_pixels() draws no line below it, and the finder does not know that."""

    def __init__(self, fig, at, part, outline, where, cars, plain):
        super().__init__(startauto.from_figures(where, PBANKS[:1]) + startauto.from_rects(cars), plain=plain, keep=ENGINE)
        self.fig, self.at, self.part, self.outline = fig, at, part, outline

    def _can(self, r):
        _name, _kind, _mask, pic, wide, lines, _how = self.fig
        r.size(8 * wide + 2, lines + 2)                 # the figure with a dot of margin
        r.read(1, pic, wide, lines, x=1, y=1)
        r.flood(5, 0, 4)                                # the outside; what is blank and not outside is inside
        r.map({0: 2, 4: 0})
        r.near(3, 3, 4)                                 # the outline,
        r.keep(0, lines + 1, 8 * wide + 2, 1)           # none below it: it stands on the road
        r.map({1: self.part['body'], 2: self.part['inside'], 4: self.part['outline'] if self.outline else 0})
        for dx, dy, i in self.at:
            r.dest(PBANKS[0] + i * 128 // RAM, i * 128 % RAM)
            r.cut([(dx + 1, dy + 1)])

    def worked(self, game, made):
        r = copy.deepcopy(super().worked(game, made))
        self._can(r)
        if self.plain:                                  # the paint goes behind, as for the finder's pictures
            alone, wrote = startpics.Recipe(self.view, self.bank), {}
            self._can(alone)
            maker, page = startpics.layout(alone, max({*game, *made}) + 1)
            startpics.run_page(startpics._pages({**game, **maker, **{b: bytes(startpics.BANK) for b in made}}), page, wrote)
            base = {**made, **self.plain()}
            for b in sorted(base):
                if bytes(made[b]) != bytes(base[b]):
                    startpics.changes(r, b, base[b], made[b], wrote)
        return r

    def line(self):
        return super().line() + '; the can by hand'


class Patch:
    name = 'City Connection figures -> hardware sprites (alt ROM + state page; one hook, at the copy of the picture buffer)'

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
        self.uses_printer_buffer = True         # the game keeps the vans' pictures there
        self.keep_printer_buffer = True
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
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, op) in SITES.items()]
        self.extra_banks = {}
        self.pattern_banks = {}
        self.hook_page_data = b''

    def prepare(self, peek):
        """The state page and the pattern banks from the game's pictures."""
        page = bytearray(PAGE_LEN)
        if len(self.page_code) > CODE_END:
            raise ValueError('state page code reaches the tables')
        page[:len(self.page_code)] = self.page_code
        where = {}
        tab, self.pattern_banks = make_tables(peek, self.cmap, self.outline, where)
        # the patterns are made at start-up from the player's own copy (startpics.py, startauto.py); a paint goes behind them
        cars = {'car%d' % k: [(i % 4 * 8, i // 4 * 8, 8, 8, PBANKS[1 + (16 * k + i) * 128 // RAM], (16 * k + i) * 128 % RAM, 4, 8)
                              for i in range(16)] for k in range(CARS)}
        plain = (lambda: make_tables(peek, {}, self.outline)[1]) if self.cmap else None
        figs = figures(peek)
        can = next(n for n, f in enumerate(figs) if f[1] == 'can')
        self.start_pictures = _Pictures(figs[can], where.pop('f%d' % can)[1], parts(self.cmap, figs[can]), self.outline, where, cars, plain)
        page[FTAB:FTAB + len(tab)] = tab
        self.hook_page_data = bytes(page)
        self.extra_banks = {12: self.page + bytes(PAGE)}
        self.extra_banks.update(self.pattern_banks)
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('City Connection patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the City Connection dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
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

def _shown(line):
    """The beam is on the part of the picture the game copies."""
    return VIEW[1] <= line < 192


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
HEADS = (-59, -58, -50, -49, -8, -6, -59, 5)    # beam lines the hook starts at: after the interrupt's sound (measured, notes)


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
        self.beam = 0           # sprite attributes and shown patterns changed while the beam is on the picture
        self.late = 0           # the latest attribute, in lines after 192
        self.n = 0
        stub = bytearray(65536)
        stub[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        stub[STUB_SP], stub[STUB_SP + 1] = 0xFE, 0xFF
        nm = self.nm = NextModel(Simulator(bytearray(65536), {}), speed=0)
        nm.nr[hwaddr.NR_MMU0] = nm.nr[NR_MMU1] = 0xFF
        stub[:RAM] = self.alt
        sim = Simulator(stub, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim, stub)
        if not _run(sim, STUB_SP + 0xE, None, 200000):     # not-address: the return word above
            raise ValueError('setup does not return')
        nm.set_speed(0)
        self.beam = self.late = 0

    def nextreg(self, reg, val, *x):
        nm = self.nm
        if reg == hwaddr.NR_MMU0:       # pages change places in the flat memory of the run
            if nm.nr.get(reg) == STATE:
                self.state[:] = self.mem[:PAGE]
            self.mem[:PAGE] = self.state if val == STATE else self.alt[:PAGE]
        elif reg == NR_MMU1:
            at = (val - PBANKS[0] * 2) * PAGE
            self.mem[PAGE:RAM] = self.alt[PAGE:] if val == 0xFF else self.pats[at:at + PAGE]
        elif reg == 0x1C and val & 2:
            self.clip_i = 0
        elif reg == 0x19:
            self.clip[self.clip_i] = val
            self.clip_i = self.clip_i + 1 & 3
        elif reg == 0x40:
            self.pal_i = val
        elif reg == 0x41 and nm.nr.get(0x43, 0) & 0xF0 == 0x20:        # the first sprite palette, counting up
            self.pal[self.pal_i] = val
            self.pal_i = self.pal_i + 1 & 255
        elif 0x35 <= reg <= 0x39:
            self.beam += _shown(nm.line())
            self.late = max(self.late, (nm.line() - 192) % 312)
        return nm.nextreg(reg, val, *x)

    def bind(self, sim, mem):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        nm = self.nm
        self.mem = mem
        nm.real = nm.now()
        nm.sim, nm.R = sim, sim.registers
        nm.t_last = sim.registers[TREG]
        install(sim, self.nextreg)
        sim.set_tracer(nm)

    def at_line(self, line):
        """The real time moved on to this beam line (of the next frame)."""
        nm = self.nm
        nm.real, nm.t_last = float((nm.now() // (312 * LINE) + 2) * 312 * LINE + line * LINE), nm.R[25]

    def sprites(self):
        """{(x, y): palette index} the visible sprites show inside the clip window; a higher number in front."""
        out = {}
        nm = self.nm
        x1, x2, y1, y2 = self.clip
        for a in nm.attrs if nm.nr.get(0x15, 0) & 0x41 == 1 else ():
            if a[3] & 0x80:
                x, y = a[0] + (a[2] & 1) * 256 - OFF, a[1] + (a[4] & 1) * 256 - OFF
                base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
                for j in range(16):
                    if y1 <= y + j <= y2:
                        for k, b in enumerate(nm.pattern[base + j * 8:base + j * 8 + 8]):
                            if b >> 4 and x1 <= x + 2 * k <= x2:
                                out[x + 2 * k, y + j] = b >> 4
                            if b & 15 and x1 <= x + 2 * k + 1 <= x2:
                                out[x + 2 * k + 1, y + j] = b & 15
        return out

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)


# ---------------------------------------------------------------------------------------------
# truth: what stands in the game's buffer, from its plotters' own calls (the hook reads the game's records instead)
# ---------------------------------------------------------------------------------------------

def buf_addr(x, y):
    return BUF + ((y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5) + (x >> 3)


def in_view(p):
    return VIEW[0] <= p[0] <= VIEW[2] and VIEW[1] <= p[1] <= VIEW[3]


class Canvas:
    """The figures in the buffer, in the order they were drawn: (name, x, y, lines, mask address)."""

    def __init__(self, patch, peek):
        self.patch = patch
        self.figs = figures(peek)
        self.pix = [figure_pixels(peek, f, patch.cmap, patch.outline) for f in self.figs]
        self.raw = [raw(peek, f) for f in self.figs]
        self.by_mask = {f[2]: i for i, f in enumerate(self.figs) if f[2] is not None}
        self.can = next(i for i, f in enumerate(self.figs) if f[1] == 'can')
        self.spike = next(i for i, f in enumerate(self.figs) if f[1] == 'spike')
        self.now, self.before = [], []

    def plotted(self, get):
        """At a mask call: the plotter's own parameters. -> an unknown figure's mask address, else None"""
        x, y, w, h = (get(S('local.plot.x') + i) for i in range(4))
        mask = _w(get, S('local.plot.x') + 7)
        if mask == S('local.letter'):
            return None
        if PMASKS <= mask < PMASKS + 128 and w == 1:
            car = get(S('local.car.picture'))
            self.now.append((car, x, y, 8, (mask - PMASKS) // 8))
        elif mask in self.by_mask:
            i = self.by_mask[mask]
            if (w, h) != self.figs[i][4:6] and i != self.spike:
                return mask
            self.now.append((i, x, y, h if i == self.spike else 0, None))
        else:
            return mask
        return None

    def can_drawn(self, hl):
        o = hl - BUF
        self.now.append((self.can, (o & 31) * 8, ((o >> 11 & 3) * 8 + (o >> 5 & 7)) * 8, 0, None))

    def pixels(self, item):
        """({(x, y): colour}, ink pixels, blanked pixels) of a drawn figure, on the screen."""
        i, x, y, lines, piece = item
        if y >= 192:
            return {}, set(), set()
        p, (ink, cut) = self.pix[i], self.raw[i]
        if piece is not None:
            p, ink, cut = piece_pixels(p, piece), piece_pixels(ink, piece), piece_pixels(cut, piece)
        if lines and piece is None:     # a spike as high as it has grown
            p, ink, cut = ({q: 1 if v is None else v for q, v in d.items() if q[1] < lines or lines == self.figs[i][5]}
                           for d in (p, ink, cut))
        return ({(x + a, y + b): v for (a, b), v in p.items()}, {(x + a, y + b) for a, b in ink},
                {(x + a, y + b) for a, b in cut})

    def roads(self, get):
        """The pixels the three upper roads cover, as {(column, row)} cells."""
        a = S('local.road.cells')
        return {(c, r) for i, r in enumerate((8, 13, 18)) for c in range(3, 29) if get(a + 24 * i + (c + 1 >> 3)) >> (7 - (c + 1 & 7)) & 1}

    def standing(self, get):
        """At a copy: the figures drawn since the last one, over those of the last one that still stand whole in the buffer (no
        pass drew them again: the text pages). -> [(item, pixels, ink, blanked)]"""
        road = self.roads(get)
        out, over = [], set()
        new = [(k,) + self.pixels(k) for k in self.now]
        for item in reversed([k for k in self.before if k not in self.now]):
            p, ink, cut = self.pixels(item)
            see = lambda q: in_view(q) and (q[0] >> 3, q[1] >> 3) not in road and q not in over        # noqa: E731
            covered = set().union(*(n[2] | n[3] for n in new)) if new else set()
            on = [q for q in ink if see(q) and q not in covered]
            off = [q for q in cut if q not in ink and see(q) and q not in covered]
            if len(on) >= 12 and all(self.bit(get, q) for q in on) and not any(self.bit(get, q) for q in off):
                out.insert(0, (item, p, ink, cut))
                over |= ink | cut
        return out + new

    @staticmethod
    def bit(get, q):
        return get(buf_addr(*q)) >> (7 - (q[0] & 7)) & 1

    def copied(self, items):
        self.before, self.now = [k[0] for k in items], []


def layer(items, road):
    """{(x, y): colour} of the sprites that must be shown."""
    out = {}
    for item, p, ink, cut in items:
        for q, v in p.items():
            if v and in_view(q):
                out[q] = v
    return {q: v for q, v in out.items() if (q[0] >> 3, q[1] >> 3) not in road}


# ---------------------------------------------------------------------------------------------
# the differential check at the copy
# ---------------------------------------------------------------------------------------------

def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def copy_event(m, canvas, mem, R, c, pace=None):
    """One copy, original and build, from its wait to its return, from the same 64K memory. -> failures; the patched machine m
    carries on."""
    from skoolkit.cmiosimulator import CMIOSimulator
    from .simpool import machine
    fl = []
    mem = bytes(mem)
    stop, sp = _w(mem.__getitem__, R[12] + 2), (R[12] + 4) & 0xFFFF
    head = HEADS[m.n % len(HEADS)]
    m.n += 1
    if pace is None:            # the memory waits need the slower simulator: every eighth copy
        pace = m.n % 8 in (1, 6)
    o = bytearray(mem)
    R = list(R)
    R[25] = 312 * LINE + (head + 64) * LINE         # the original's time on a 48K: memory waits, from this beam line
    so = machine(CMIOSimulator if pace else _rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    p = bytearray(mem)
    p[:RAM] = m.alt
    for a, v in m.psite.items():
        p[a] = v
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_, p)
    m.at_line(head)
    nm = m.nm
    speed, beam, t0, frames = nm.nr.get(7, 0), m.beam, nm.now(), 312 * LINE
    up0 = nm.c['upload into a shown pattern!']
    try:
        if not _run(sp_, LOOP):
            return ['hook did not reach the copy']
        first = nm.now()
        if not _run(so, LOOP):
            return ['original did not reach the copy']
        fl += ['register %d at the copy: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
               for i in CMP if so.registers[i] != sp_.registers[i]]
        if not _run(sp_, END):
            return ['hook did not reach the copy\'s end']
        last = nm.now()
        if not _run(sp_, stop, sp) or not _run(so, stop, sp):
            return ['hook or original did not reach the return']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    to, tp = so.registers[25] - R[25], nm.now() - t0
    c['copies'] += 1
    c['sprites set at the latest, lines after 192'] = max(c['sprites set at the latest, lines after 192'], m.late)
    if pace and speed & 3 == 0:
        c['copies timed'] += 1
        c['T original'] += to
        c['T patched'] += int(tp)
        c['worst difference in T'] = max(c['worst difference in T'], int(abs(tp - to)))
        if abs(tp - to) > 4 * LINE:
            fl.append('time: original %d T, build %d T from line %d' % (to, tp, head))
    if m.beam != beam:
        fl.append('beam: %d sprite attributes changed on the picture' % (m.beam - beam))
    begin = (first % frames) / LINE - 312          # lines before the next frame's first
    span = (last - first) / LINE
    c['copy ends at the latest, line of the next frame'] = max(c['copy ends at the latest, line of the next frame'], int(begin + span))
    if begin < 192 - 312 or any(begin + span * (r + 1) / 24 > 8 * r for r in range(3, 24)):
        fl.append('beam: the copy runs on the picture, from line %d, %d lines' % (begin, span))
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i]))
    if o[:RAM] != mem[:RAM] or p[:RAM] != m.alt:
        fl.append('writes below the RAM, or a page not given back')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF or nm.nr.get(NR_MMU1) != 0xFF:
        fl.append('slot 0 or 1 not given back')
    c['uploads into a pattern of the sprites before'] += nm.c['upload into a shown pattern!'] - up0
    top = so.registers[12]
    for a in m.psite:
        p[a] = mem[a]
    if o[SCREEN_TOP + 1:] != p[SCREEN_TOP + 1:]:
        for ad in range(SCREEN_TOP + 1, 65536):
            if o[ad] != p[ad] and not _dead(ad, top):
                fl.append('memory: %04X original %02X, patched %02X' % (ad, o[ad], p[ad]))
                break
    if canvas is not None:
        fl += picture_check(m, canvas, mem.__getitem__, o, p, c)
    return fl


def picture_check(m, canvas, get, o, p, c):
    """The sprites against the figures the game's plotters drew, and the build's picture (screen and sprites) against the
    original's: every pixel of the window."""
    fl = []
    items = canvas.standing(get)
    road = canvas.roads(get)
    if all((get(BUF + hwaddr.ATTR - hwaddr.SCREEN + 32 * r + x) & 63) == 0 for r in range(3, 23) for x in range(3, 29)):
        c['copies of a black window: nothing may show'] += 1
        items = []
    want, got = layer(items, road), m.sprites()
    c['figures shown'] += len(items)
    c['sprite pixels compared'] += len(want)
    c['max sprites shown'] = max(c['max sprites shown'], m.shown())
    c['figures in one copy, most'] = max(c['figures in one copy, most'], len(items))
    for k in items:
        c['shown: ' + canvas.figs[k[0][0]][1] + (' piece' if k[0][4] is not None else '')] += 1
    if got != want:
        a, b = set(got.items()), set(want.items())
        fl.append('sprites: %d pixels shown, %d expected; first extra %s missing %s' % (len(got), len(want), sorted(a - b)[:3], sorted(b - a)[:3]))
    if [m.pal.get(i + 1) for i in range(15)] != PALETTE or m.clip != [VIEW[0], VIEW[2], VIEW[1], VIEW[3]]:
        fl.append('sprite colours or clip window differ')
    cans = {(k[0][1] >> 3, k[0][2] >> 3) for k in items if k[0][0] == canvas.can}
    loose = set()               # where an outline may stand on scenery the mask leaves: only the lines counted below
    for item, px, ink, cut in items:
        loose |= {q for q, v in px.items() if v in BLANK and q not in cut}
    scr = hwaddr.SCREEN - BUF
    for ry in range(24):
        for cx in range(3, 29):
            at = hwaddr.ATTR + 32 * ry + cx
            cell = (cx, ry) in cans
            if not cell:
                if o[at] != p[at] or o[at] != get(BUF + hwaddr.ATTR - hwaddr.SCREEN + 32 * ry + cx):
                    fl.append('colour cell %04X: original %02X, build %02X' % (at, o[at], p[at]))
                    return fl
            elif ry * 8 <= VIEW[3]:
                c['cells of a can, freed of its colour'] += o[at] != p[at]
            for j in range(8):
                a = buf_addr(cx * 8, ry * 8 + j) + scr
                if o[a] != p[a]:
                    fl.append('screen %04X: original %02X, build %02X' % (a, o[a], p[a]))
                    return fl
    c['visible colour cells checked'] += len({(x >> 3, y >> 3) for x, y in got} | cans)
    c['colour cells of the original holding a figure colour'] += sum(o[hwaddr.ATTR + 32 * r + x] != canvas_clean(get, (x, r)) for x, r in cans)
    held = [q for q in cans if p[hwaddr.ATTR + 32 * q[1] + q[0]] != canvas_clean(get, q)]
    c['visible colour cells holding a figure colour'] += len(held)
    if held:
        fl.append('can: its colour stays in cell %s' % (held[0],))
    # every pixel of the original's picture: a figure's ink must lie under its colour, an inside or outline pixel on a blank one
    if not canvas.patch.cmap:
        bad = 0
        body = set()
        for item, px, ink, cut in items:
            body = (body - cut) | ink
        for q in body:
            if in_view(q) and (q[0] >> 3, q[1] >> 3) not in road:
                c['picture pixels compared'] += 1
                if got.get(q, OUT) in BLANK and q in loose:       # the outline of a figure in front of it
                    c['outline pixels on a figure behind'] += 1
                else:
                    bad += got.get(q, OUT) in BLANK or not Canvas.bit(get, q)
        for q, v in got.items():
            if v in BLANK and Canvas.bit(get, q):
                if q in loose:
                    c['outline pixels on scenery'] += 1
                else:
                    bad += 1
        if bad:
            fl.append('picture: %d pixels of a figure differ from the original' % bad)
    canvas.copied(items)
    return fl


def canvas_clean(get, cell):
    """The colour the game keeps for the cell under a can (its record)."""
    for a in (S('local.can.first'), S('local.can.first') + 10):
        if get(a) & 1 and (get(a + 1), get(a + 2)) == cell:
            return get(a + 9)
    return None


def replay(m, canvas, pc, mem, R, c):
    """One stop of a replay: a plotter's call noted, a copy compared."""
    if pc == MASK:
        bad = canvas.plotted(mem.__getitem__)
        return ['an unknown figure is drawn: mask %04X' % bad] if bad is not None else []
    if pc == CANDRAW:
        canvas.can_drawn(R[6] << 8 | R[7])
        return []
    if R[2] << 8 | R[3] != TURNS:       # the original comes here again at every turn of its wait
        return []
    return copy_event(m, canvas, mem[0:65536], R, c)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every copy the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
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
        R = list(sim.registers)
        if pc == COPY and R[2] << 8 | R[3] != TURNS:
            return
        get = sim.memory.__getitem__
        if st['m'] is None:
            mem = bytes(sim.memory[0:65536])
            if not patch.hook_page_data:
                patch.prepare(mem.__getitem__)
            st['m'], st['canvas'] = Machine(patch), Canvas(patch, mem.__getitem__)
        if collect and pc == COPY and len(states) < collect and _w(get, R[12] + 2) == S('local.back.pass'):
            states.append((list(R), bytes(sim.memory[0:65536])))
        for f in replay(st['m'], st['canvas'], pc, sim.memory, R, c):
            fail(f.split(':')[0][:60], (pc, f[:200]))

    n, err = rzx.trace(rzx_path, WATCH, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls: scenes the recording does not reach, drawn by the game's own routines
# ---------------------------------------------------------------------------------------------

def game(m, canvas, mem, start, sp, c, back=0):
    """The game's routine at `start`, run to its return on the original; its plotters noted, every copy in it compared.
    -> failures"""
    from skoolkit.simulator import Simulator
    mem[sp - 2], mem[sp - 1] = back & 255, back >> 8
    sim = Simulator(mem, {'PC': S(start), 'SP': sp - 2, 'IY': 0x5C3A})     # not-address: any value: the copier keeps IY
    sim.set_tracer(_NoPorts())
    R, fl = sim.registers, []
    R[26] = 0
    halt, on = S('local.copy.halt'), S('local.copy.di')
    for _ in range(600000):
        pc = R[24]
        if R[12] == sp and pc == back:
            return fl
        if pc == halt:
            R[24] = on
            continue
        if pc in WATCH:
            fl += replay(m, canvas, pc, mem, list(R), c)
        sim.opcodes[mem[pc]]()
    return fl + ['%s did not return' % start]


def scene(rnd, mem):
    """Random figures in the game's records."""
    def put(name, off, *v):
        mem[S(name) + off:S(name) + off + len(v)] = bytes(x & 255 for x in v)
    x = lambda: rnd.randrange(8, 232)       # noqa: E731
    y = lambda: rnd.choice((rnd.randrange(24, 168), 87, 127, 167, 70, 110))     # noqa: E731
    put('local.car.x', 0, x(), y() + 20)
    put('local.car.picture', 0, rnd.randrange(CARS))
    van = rnd.randrange(2)
    for i in range(4):
        put('local.vans', 4 * i, rnd.randrange(2), x(), y() + 14, rnd.randrange(4) + 4 * van)
    put('local.cat', 0, rnd.randrange(2), x(), y())
    cat = S('local.gfx.cat') + 72 * rnd.randrange(2)
    put('local.cat', 3, cat, cat >> 8)
    put('local.balloon', 0, rnd.randrange(2), x(), y())
    for i in range(2):
        put('local.oil.first', 7 * i, rnd.randrange(2), x(), y())
        put('local.spike.first', 6 * i, rnd.randrange(2), x(), y())
        put('local.spike.first', 6 * i + 5, rnd.randrange(1, 13))
        put('local.can.first', 10 * i, rnd.randrange(2), rnd.randrange(1, 31), rnd.choice((7, 12, 17, 22, rnd.randrange(3, 23))))
    for i in range(12):
        mem[S('local.road.cells') + 24 * (i // 4) + i % 4] = rnd.choice((0, 255, rnd.randrange(256)))


DRAWN = ('local.draw.car', 'local.draw.balloon', 'local.draw.vans', 'local.draw.oil', 'local.draw.spikes', 'local.draw.cat',
         'local.draw.cans', 'local.draw.roads')


def unit_tests(patch, states, cases=24):
    """What the recording does not reach: every picture of the car, random scenes of every figure at all speeds with roads over
    them, a lost car's pieces, pages with no figure."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + str(fl[0])[:170]] = 1
    if not states:
        return u
    R0, mem0 = states[0]
    sp = R0[12] + 4
    if not patch.hook_page_data:
        patch.prepare(mem0.__getitem__)
    rnd = random.Random(1988)
    c = collections.Counter()
    for k in range(cases):
        m, mem = Machine(patch), bytearray(mem0)
        canvas = Canvas(patch, mem0.__getitem__)
        m.n = k
        for again in range(2):
            canvas.before = []
            scene(rnd, mem)
            if k < CARS:
                mem[S('local.car.picture')] = k
            fl = []
            for part in DRAWN:
                fl += game(m, canvas, mem, part, sp, c)
            m.nm.set_speed((k & 3) * again)
            fl += game(m, canvas, mem, 'local.copy.call', sp, c, S('local.back.pass'))
            ok('random scenes, speed %d' % ((k & 3) * again), fl)
        m.nm.set_speed(0)
        if k % 3 == 0:
            if k % 6 == 0:          # the pieces' patterns not made ready by a copy before
                m = Machine(patch)
            canvas.before = []      # in play the game has taken the figures of the last pass out by now
            fl = game(m, canvas, mem, 'local.pieces.start', sp, c)      # it runs on into the first pass
            for i in range(8):
                fl += game(m, canvas, mem, 'local.pieces.pass', sp, c)
            ok('a lost car, its pieces and what they turn into', fl)
        canvas.before = []
        if k % 3 == 1:              # the warp ride's last step before its bonus page: every colour of the window black
            dark = bytearray(mem)
            for r in range(3, 24):
                a = BUF + hwaddr.ATTR - hwaddr.SCREEN + 32 * r + 3
                dark[a:a + 26] = bytes(26)
            dark[S('local.fade.mask')] = 0
            fl = game(m, canvas, dark, 'local.draw.car', sp, c)
            fl += game(m, canvas, dark, 'local.copy.call', sp, c, S('local.back.warp'))
            ok('the car goes with the light of the warp ride', fl or (['%d left' % m.shown()] if m.shown() else []))
            canvas.before = []
        fl = game(m, canvas, mem, 'local.copy.call', sp, c, S('local.back.page'))
        ok('an empty page takes every figure away', fl or (['%d left' % m.shown()] if m.shown() else []))
    u['unit: most sprites shown'] = c['max sprites shown']
    u['unit: sprites set at the latest, lines after 192'] = c['sprites set at the latest, lines after 192']
    for k in c:
        if k.startswith('shown: '):
            u['unit ' + k] = c[k]
    return u


NEGATIVES = {   # name: (block, symbol, offset, bytes)
    'no figure in the list': ('page', 'neg_list', 0, b'\x00\x00\x00'),
    'figures over the roads': ('page', 'neg_cut', 0, b'\x00\x00\x00'),
    'sprites not changed': ('page', 'neg_show', 0, b'\x00\x00\x00'),
    'cans left on the screen': ('page', 'neg_swap', 0, b'\xC9'),
    'cans not put back into the buffer': ('page', 'neg_back', 0, b'\xAF\x00\x00'),
    'copied while the beam is on the picture': ('page', 'neg_beam', 1, b'\x01'),
    'the original\'s time not waited out': ('page', 'neg_time', 0, b'\xC9\x00\x00'),
    'pieces of another picture of the car': ('page', 'neg_pieces', 0, b'\x00\x00\x00'),
    'the car stays in the dark of the warp ride': ('page', 'neg_fade', 0, b'\x3C'),
    'R one off': ('rom', 'neg_r', 1, None),
    'the car in another colour': ('setup', 'colours', 0, b'\xB6'),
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
            t[:NFIX * 128] = bytes(v or CAR_OUT * 0x11 for v in t[:NFIX * 128])
            q.pattern_banks[PBANKS[0]] = bytes(t)
            return q
        q.prepare = prepare
        return q
    block, sym, off, new = NEGATIVES[what]
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    b = bytearray(bytes.fromhex(h[block]))
    o = int(h['syms'][sym], 16) - {'rom': ROM_ORG, 'setup': SETUP_ORG}.get(block, 0) + off
    new = bytes([b[o] + 1 & 127]) if new is None else new
    b[o:o + len(new)] = new
    h[block] = b.hex().upper()
    return Patch(prof=prof, colours=patch.cmap, outline=patch.outline)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

NEG_FRAMES = 900                # the first passes of play lie in it


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures shown'] or not c['copies']:
        fails['no figure or copy reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        visiblecheck_report(c)
        outcome = {}
        for nname, q in negative_patches(patch):
            uq = unit_tests(q, states, 7)
            outcome[nname] = bool([k for k in uq if k.endswith('FAIL!')])
            if not outcome[nname]:
                cq = verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0]
                outcome[nname] = bool([k for k in cq if k.endswith('!')])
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
    say('Verify    : %s  %d frames, %d copies, %d figures (%d sprite pixels, %d picture pixels), max %d sprites, %d figures -> %s' % (
        os.path.basename(r), c['frames'], c['copies'], c['figures shown'], c['sprite pixels compared'], c['picture pixels compared'],
        c['max sprites shown'], c['figures in one copy, most'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    n = c['copies timed']
    if n:
        say('            T a copy with its wait: original %d (48K memory waits), build %d, worst difference %d' % (
            c['T original'] // n, c['T patched'] // n, c['worst difference in T']))
    for k in sorted(c):
        if k.startswith(('shown: ', 'visible', 'outline', 'cells', 'colour cells', 'sprites set')):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def visiblecheck_report(c):
    from . import visiblecheck
    visiblecheck.report(runchecks.RUN, 'the screen attribute byte of every cell under a sprite pixel and of every can after each '
                        'copy, build against the game\'s own record of the cell\'s colour',
                        c['visible colour cells checked'], c['visible colour cells holding a figure colour'],
                        c['colour cells of the original holding a figure colour'],
                        'no can in the run: the other figures paint no colour cells')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : city_connection (figures read from the game\'s records at the copy of its picture buffer, shown as sprites)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
