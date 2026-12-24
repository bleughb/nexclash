"""Phantomas (Dinamic, 1986, 48K) - engine 'phantomas': every XORed figure as a hardware sprite.
Facts and design: games/phantomas.md; hooks: asm/phantomas_hooks.asm; the game's places: docs/sites/phantomas.json
("register": true; no game address stands in this module).

The game XORs its figures on the screen at any pixel and takes one off by drawing it again. Its two plotters still run, so the
picture that the game's logic reads stays its own. A list switched by every draw says which figures are on; each has its sprites
exactly over the drawn figure, moved while the beam is elsewhere. The colour boxes the game paints under its figures go to a
shadow that only its logic reads, so the scenery keeps its colours. The pictures are unshifted: their patterns are made here.
"""
import collections
import copy
import json
import os

from . import enginekit, figmask, figoutline, hwaddr, runchecks, scenerypaint, seethrough, sitetable

ENGINE = 'phantomas'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

PAGE, RAM = 0x2000, hwaddr.BANK_SIZE    # not-address: an 8K page
ROM_ORG, ROM_END = 0x386E, 0x3D00       # not-address: the free block of the 48K ROM; no code from its end on (docs/BRIEFING.md C2)
SETUP_ORG = 0xD000                      # not-address: the loader stub's setup origin
TAIL = 0x5CC0                           # not-address: the tail's place
HOOK_BANK = 12                          # pages 24 (the alt ROM image's source) and 25 (the hooks' page, at slot 0)
ALT_PAGE, HPAGE = 24, 25                # not-address
PIC_BANK, PIC_PAGES = 13, 10             # the pictures' patterns from page 26 on: four sets of this many pages, one after the other
SETS = [(True, True), (False, True), (True, False), (False, False)]      # (outline, solid): the options pick one, each with a byte of its own
ROM_KEPT = 0x3B8                        # not-address: ROM bytes kept in the hooks' page: the interrupt and the keyboard
HEADS, RECS, SHADOW, TIMES = 0xE00, 0xF00, 0x1800, 0x1B00       # not-address: in that page
VARS = 0x1C00                           # not-address
PLACES, V_SPD, V_FRESH, V_LOST, V_KNOWN, V_CAL, V_F, V_LINE, V_SEE = VARS + 0x80, VARS + 0x22, VARS + 0x30, VARS + 0x31, VARS + 0x2A, VARS + 0x4C, VARS + 0x52, VARS + 0x56, VARS + 0x57
CALS = 12                               # draws timed at the start
RECLEN, NPLACE = 11, 8
SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
BLACK, WHITE, CYAN = 8, 7, 13           # palette values: 1-7 the Spectrum inks, 8 black, 9-15 bright
PLAYER = 0x80

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'phantomas_colours.json')       # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/phantomas_colours.json', 'clear': False,
            'note': 'Phantomas colour map (docs/COLOURS.md): key = graphics byte (hex address, check = its value), bit = pixel; a '
                    'painted pixel takes the Spectrum colour given (dark blue shows as bright blue), the rest keep the figure\'s'}
scenery_map = scenerypaint.ula_map

# the original's times in T without contention: (height, width) in cells: by x AND 7. The hooks time the first draws and scale them
PLOT_T = {(1, 1): (3563, 5263, 5071, 4879, 4687, 4495, 4303, 4111),  # not-address: clock ticks
          (1, 2): (4607, 7843, 7459, 7075, 6691, 6307, 5923, 5539),  # not-address: clock ticks
          (1, 3): (5661, 10433, 9857, 9281, 8705, 8129, 7553, 6977),  # not-address: clock ticks
          (1, 4): (6715, 13023, 12255, 11487, 10719, 9951, 9183, 8415),  # not-address: clock ticks
          (1, 5): (7769, 15613, 14653, 13693, 12733, 11773, 10813, 9853),  # not-address: clock ticks
          (2, 1): (6008, 9402, 9018, 8634, 8250, 7866, 7482, 7098),  # not-address: clock ticks
          (2, 2): (8096, 14562, 13794, 13026, 12258, 11490, 10722, 9954),  # not-address: clock ticks
          (2, 3): (10204, 19742, 18590, 17438, 16286, 15134, 13982, 12830),  # not-address: clock ticks
          (2, 5): (14420, 30102, 28182, 26262, 24342, 22422, 20502, 18582),  # not-address: clock ticks
          (3, 2): (11585, 21281, 20129, 18977, 17825, 16673, 15521, 14369),  # not-address: clock ticks
          (3, 3): (14747, 29051, 27323, 25595, 23867, 22139, 20411, 18683),  # not-address: clock ticks
          (3, 5): (21071, 44591, 41711, 38831, 35951, 33071, 30191, 27311),  # not-address: clock ticks
          (5, 2): (18563, 34719, 32799, 30879, 28959, 27039, 25119, 23199),  # not-address: clock ticks
          (6, 2): (22052, 41438, 39134, 36830, 34526, 32222, 29918, 27614)}  # not-address: clock ticks
ARROW_T = (1500,) * 8
PLOT_OWN = 190                          # T a draw's hook spends outside its window

PLOT, ARROW, BOX = S('plotter.entry'), S('local.arrow.plotter'), S('local.box.painter')
JP = {S('local.plot.store'): 'e_plot', ARROW: 'e_arrow', BOX: 'e_box', S('local.map.copy'): 'e_attr', S('local.pass.controls'): 'e_pass',
      S('local.switch.colour'): 'e_switch', S('local.item.colour'): 'e_item', S('local.fill.entry'): 'e_fill',
      S('local.sign.entry'): 'e_sign', S('local.cycle.entry'): 'e_cycle', S('local.walls.flash'): 'e_walls',
      S('local.print.entry'): 'e_print', S('local.over.entry'): 'e_over'}
WIPES = (S('local.wipe.top'),)            # the window's emptier: all its callers come by here
READS = {S('local.read.left'): 'e_rd0', S('local.read.even_left'): 'e_rd0', S('local.read.middle'): 'e_rd1',
         S('local.read.only_middle'): 'e_rd1', S('local.read.even_right'): 'e_rd1', S('local.read.right'): 'e_rd2',
         S('local.read.side'): 'e_rdhl'}
NOPS = tuple(S('local.plot.end_' + n) for n in ('draw', 'erase', 'fixed'))
JOY = S('local.joystick.port')
MAP = S('local.colour.map')
INTERIORS = tuple(a + k for a in list(JP) + list(WIPES) + list(READS) for k in (1, 2))
NOT_JUMPS = (S('local.not_a_jump.operand'), S('local.not_a_jump.text'))     # bytes that only look like jumps into a patched site
LINGER = 2                              # frame ends an erased figure may stay for the draw that follows it (the original's own gap)
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_phantomas(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the pictures
# ---------------------------------------------------------------------------------------------

def _w(get, a):
    return get(a) | get(a + 1) << 8


def objects(peek, room):
    """The moving objects of a room (1-64): its 16-byte records."""
    a = _w(peek, S('local.room.table') + 2 * (room - 1)) + 1
    while _w(peek, a):                  # bricks
        a += 4
    a += 2
    while peek(a):                      # pictures
        a += 4
    a += 1
    for _ in range(2):                  # switches, things
        a += 1 + 3 * peek(a)
    return [bytes(peek(a + 1 + 16 * k + i) for i in range(16)) for k in range(peek(a))]


def pictures(peek):
    """{(graphic, height, width): (colour, 0 the game's; the player's flag, a figure at all)}: every picture the plotters draw."""
    out = {}
    for room in range(1, 65):
        for q in objects(peek, room):
            g, h, w, flags = q[10] | q[11] << 8, q[4], q[5], q[14]
            frames = [(flags & 7) - 1] if flags & 0xA0 else range(4)
            other = (0, -1 if q[12] & 0x0A else 1) if flags & 0x40 else (0,)
            for d in other:
                for f in frames:
                    out[g + w * h * 8 * (f + 4 * d), h, w] = (0, True)
    for name, n, h, w, colour in (('local.gfx.player', 18, 2, 2, PLAYER | WHITE), ('local.gfx.astronaut', 18, 2, 2, PLAYER | WHITE),
                                  ('local.gfx.helicopter', 1, 3, 5, CYAN), ('local.gfx.rotor', 5, 1, 4, CYAN), ('local.gfx.tail', 5, 2, 1, CYAN),
                                  ('local.gfx.rocket', 1, 6, 2, WHITE), ('local.gfx.flying_rocket', 1, 5, 2, WHITE), ('local.gfx.flame', 4, 1, 2, WHITE),
                                  ('local.gfx.hand', 3, 2, 2, WHITE), ('local.gfx.ball', 3, 2, 2, WHITE), ('local.gfx.arrow', 1, 1, 2, WHITE)):
        for k in range(n):
            out[S(name) + 8 * h * w * k, h, w] = (colour, True)
    out[S('local.gfx.mark'), 1, 1] = (0, False)
    for k in range(4):                  # the start tower: scenery
        a = S('local.gantry.table') + 6 * k
        out[_w(peek, a), peek(a + 4), peek(a + 5)] = (0, False)
    return out


def ink_of(peek, key):
    """{(x, y): (graphics byte address, bit from the left)} of a picture; the arrow lies column by column, the rest cell by cell."""
    g, h, w = key
    out = {}
    for y in range(8 * h):
        for x in range(8 * w):
            a = g + 8 * (y // 8 * w + x // 8) + y % 8
            if peek(a) >> (7 - x % 8) & 1:
                out[x, y] = (a, x % 8)
    return out


def body_of(key, ink):
    """The opaque pixels: the ink and the paper it shuts in."""
    return figmask.body_masks([(8 * key[2], 8 * key[1], set(ink))])[0].body


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def picture(peek, key, cmap=None, solid=True, outline=True):
    """{(x, y): palette value}: ink 1 (the figure's colour), the paper it shuts in black (solid) or left out, the outline black."""
    ink = ink_of(peek, key)
    out = {p: BLACK for p in body_of(key, ink)} if solid else {}
    for p, (a, bit) in ink.items():
        e = (cmap or {}).get('%04X' % a)
        v = e[2][bit] if e and e[0] == peek(a) else 0
        out[p] = (9 if v == 1 else v) or 1
    if outline:
        out.update({p: BLACK for p in figoutline.outline(out)})
    return out


def tiles(pix, full=None):
    """(dx, dy, columns, rows, patterns) of a picture's sprites; full: the picture that gives the sprites' places (the default's: the
    options change patterns only, never a place or a time)."""
    full = full or pix
    x0, y0 = min(p[0] for p in full), min(p[1] for p in full)
    cols, rows = (max(p[0] for p in full) - x0 + 16) // 16, (max(p[1] for p in full) - y0 + 16) // 16
    t = bytearray(128 * cols * rows)
    for (x, y), v in pix.items():
        i, j = x - x0, y - y0
        t[128 * (j // 16 * cols + i // 16) + j % 16 * 8 + i % 16 // 2] |= v << (0 if i & 1 else 4)
    return x0, y0, cols, rows, bytes(t)


def time_rows():
    """The plotter's times as the hooks wait for them: {(height, width): row}, and the table (1/16 lines of 224 T)."""
    rows, tab = {}, bytearray()
    for k, ts in list(PLOT_T.items()) + [('arrow', ARROW_T)]:
        rows[k] = len(tab)
        for t in ts:
            tab += ((t - PLOT_OWN) // 14).to_bytes(2, 'little')
    return rows, bytes(tab)


def tables(peek, cmap=None):
    """(chain heads, records, the pattern pages of each of SETS)."""
    heads, recs, sets = bytearray(256), bytearray(), [[bytearray()] for _ in SETS]
    rows, _ = time_rows()
    arrow = S('local.gfx.arrow')
    for n, (key, (colour, figure)) in enumerate(sorted(pictures(peek).items()), 1):
        g, h, w = key
        page = off = tl = dx = dy = 0
        if figure:
            full = picture(peek, key, cmap)
            forms = [tiles(picture(peek, key, cmap, solid, outline), full) for outline, solid in SETS]
            dx, dy, c, r, pats = forms[0]
            if c * r > 8:
                raise ValueError('picture %04X needs %d sprites' % (g, c * r))
            pages = sets[0]
            if len(pages[-1]) + len(pats) > PAGE:
                for q in sets:
                    q.append(bytearray())
            page, off, tl = 2 * PIC_BANK + len(pages) - 1, len(pages[-1]) // 128, r << 4 | c
            for q, form in zip(sets, forms):
                q[-1] += form[4]
        q = ((g >> 3 & 31) | (g << 5 & 0xE0)) + (g >> 8) & 255
        recs += bytes([g & 255, g >> 8, h << 4 | w, page, off, tl, dx & 255, dy & 255, colour, rows['arrow' if g == arrow else (h, w)], heads[q]])
        heads[q] = n
    if len(recs) > SHADOW - RECS or n > 255:
        raise ValueError('%d pictures do not fit' % n)
    if len(sets[0]) > PIC_PAGES:
        raise ValueError('%d pages of pictures, room for %d' % (len(sets[0]), PIC_PAGES))
    return bytes(heads), bytes(recs), [[bytes(p.ljust(PAGE, b'\0')) for p in q] + [bytes(PAGE)] * (PIC_PAGES - len(q)) for q in sets]


def colour_identity(peek):
    import hashlib
    h = hashlib.md5()
    for g, a, b in sorted(pictures(peek)):
        h.update(bytes(peek(g + k) for k in range(8 * a * b)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'phantomas-gfx-1: %04X graphics byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Phantomas figures -> hardware sprites over the game\'s own XOR picture (alt ROM; a colour shadow for its logic)'

    def __init__(self, prof=None, colours=None, outline=True, solid=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline, self.solid = outline, solid
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.page_code = bytes.fromhex(h['rom']), bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the plotter's parameters live there
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = self.rom = bytes(rom48())
        if self.altrom[1] > ROM_END or any(b != 0xFF for b in rom[ROM_ORG:self.altrom[1]]):
            raise ValueError('the hooks do not fit the free block of the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        w = lambda s: self.syms[s].to_bytes(2, 'little')      # noqa: E731
        self.sites = [(a, None, b'\xC3' + w(s)) for a, s in JP.items()]
        self.sites += [(a, None, b'\xCD' + w('e_wipe')) for a in WIPES] + [(a, None, b'\xCD' + w(s)) for a, s in READS.items()]
        self.sites += [(a, None, b'\0') for a in NOPS] + [(JOY + 2, None, b'\x1F')]
        self.extra_banks, self.hook_page_data = {}, b''

    def prepare(self, peek):
        heads, recs, sets = tables(peek, self.cmap)
        hp = bytearray(PAGE)
        hp[:ROM_KEPT] = self.rom[:ROM_KEPT]
        for a, b in ((ROM_KEPT, self.page_code), (HEADS, heads), (RECS, recs), (TIMES, time_rows()[1])):
            hp[a:a + len(b)] = b
        hp[V_FRESH], hp[V_CAL], hp[V_F] = 1, CALS, 128
        hp[V_LINE], hp[V_SEE] = 0 if self.outline else PIC_PAGES, 0 if self.solid else 2 * PIC_PAGES
        self.hpage = bytes(hp)
        self.extra_banks = {HOOK_BANK: self.page + self.hpage}
        pages = [p for q in sets for p in q]
        for k in range(0, len(pages), 2):
            self.extra_banks[PIC_BANK + k // 2] = pages[k] + pages[k + 1]
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Phantomas patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Phantomas dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern banks only. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek, p = banks(nex), nex_peek(nex), Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    mine, theirs = bytearray(p.extra_banks[HOOK_BANK]), bytearray(have.get(HOOK_BANK) or b'')
    for v in (V_LINE, V_SEE):                           # the options' bytes
        theirs[PAGE + v:PAGE + v + 1] = mine[PAGE + v:PAGE + v + 1]
    if theirs != mine:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    out, changed = splice(nex, {b: d for b, d in p.extra_banks.items() if b >= PIC_BANK})
    return out, {'banks changed': changed}


VARIANTS = (('sprites', 'Sprites   ', {}), ('nooutline', 'No outline', {'outline': False}),
            ('seethrough', 'See-through', {'solid': False}))


def _convert(z80, path, patch, say, label):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, span) + check(path, z80, patch, span, nexload=True)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), None, say, 'Plain     ')
    for suffix, label, kw in VARIANTS:
        ok = _convert(z80, os.path.join(out, '%s_%s.nex' % (name, suffix)), Patch(**kw), say, label) and ok
    return ok, Patch()


# ---------------------------------------------------------------------------------------------
# the patched machine beside the original
# ---------------------------------------------------------------------------------------------

ATTR, ATTR_END, CELLS = hwaddr.ATTR, hwaddr.ATTR_END + 1, hwaddr.ATTR_SIZE
WINDOW = [32 * r + c for r in range(1, 19) for c in range(1, 31)]
STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
REGNAMES = 'A F B C D E H L IXh IXl IYh IYl SP SP2 I R xA xF xB xC xD xE xH xL PC T IFF IM'.split()


def _run(sim, stop, sp=None, limit=400000):
    """To PC = stop (at stack sp). -> False at the limit."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        pc = R[24]
        if pc == stop and (sp is None or R[12] == sp):
            return True
        ops[mem[pc]]()
    return False


def _model():
    from .hooklib import NextModel

    class Nm(NextModel):
        """The Next model, with the palette and the attribute registers that go on to the next sprite."""
        def __init__(self, *a, **k):
            self.pal, self.at, self.wrote, self.paging = [0] * 256, 0, [], None
            NextModel.__init__(self, *a, **k)

        def _attr(self, n, k, v):
            self.wrote.append((n, self.line(), self.now()))
            NextModel._attr(self, n, k, v)

        def nextreg(self, reg, v):
            if reg == 0x40:
                self.at = v
            elif reg == 0x41:
                self.pal[self.at] = v
                self.at = (self.at + 1) & 255
            elif self.paging and reg in (hwaddr.NR_MMU0, hwaddr.NR_MMU0 + 1):
                self.paging(reg - hwaddr.NR_MMU0, v)
            if 0x75 <= reg <= 0x79:
                self._attr(self.aidx, reg - 0x75, v)
                self.aidx = (self.aidx + 1) & 127
            else:
                NextModel.nextreg(self, reg, v)
    return Nm


class Machine:
    """The patched Next: its registers and sprites (nm), the hooks' page, the alt ROM, and the colours its screen has."""

    def __init__(self, patch):
        from .sk import _rw_simulator
        self.patch, self.start, self.Sim = patch, 0.0, _rw_simulator()
        self.low = [bytes(patch.rom[:PAGE]), patch.page]
        self.own = bytearray(patch.hpage)
        self.mapped = [None, None]
        self.colours = None
        mem = bytearray(65536)
        mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        nm = self.nm = _model()(self.Sim(mem, {}), speed=0)
        sim = self.Sim(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim)
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        if not _run(sim, 0xFFFE, None, 200000):         # not-address: the return word above
            raise ValueError('setup does not return')
        nm.events, nm.paging = [], self.page
        self.mem = bytearray(65536)
        self.sim = self.Sim(self.mem, {})

    def page(self, slot, v):
        mem, lo = self.mem, slot * PAGE
        if self.mapped[slot] == HPAGE:
            self.own[:] = mem[lo:lo + PAGE]
        self.mapped[slot] = None if v == 0xFF else v
        if v == 0xFF:
            mem[lo:lo + PAGE] = self.low[slot]
        elif v == HPAGE:
            mem[lo:lo + PAGE] = self.own
        else:
            b, k = divmod(v, 2)
            mem[lo:lo + PAGE] = self.patch.extra_banks[b][k * PAGE:(k + 1) * PAGE]

    def bind(self, sim):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        nm = self.nm
        nm.real, nm.sim, nm.R, nm.t_last = self.start, sim, sim.registers, sim.registers[TREG]
        install(sim, nm.nextreg)
        sim.set_tracer(nm)

    def run(self, ram, R, stop, sp, limit=400000):
        """The patched code from this state of the original (ram: its 48K). -> problems"""
        mem = self.mem
        mem[RAM:] = ram
        mem[:RAM] = self.low[0] + self.low[1]
        for a, old, new in self.patch.sites:
            mem[a:a + len(new)] = new
        mem[ATTR:ATTR_END] = self.colours
        for i, v in enumerate(R):
            self.sim.registers[i] = v
        self.bind(self.sim)
        fl = [] if _run(self.sim, stop, sp, limit) else ['the hook did not come back']
        if self.mapped != [None, None]:
            fl.append('the ROM not back at slots 0 and 1')
            for k in (0, 1):
                if self.mapped[k] is not None:
                    self.page(k, 0xFF)
        self.colours = bytes(mem[ATTR:ATTR_END])
        return fl

    def sprites(self):
        """The sprites on show: {(x, y, palette row, pattern bytes)}, screen places."""
        nm, out = self.nm, set()
        for n, a in enumerate(nm.attrs):
            if a[3] & 0x80:
                p = (a[3] & 63) * 256 + (a[4] >> 6 & 1) * 128
                out.add((a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, a[2] >> 4, bytes(nm.pattern[p:p + 128]), n >= 8 * (NPLACE - 1)))
        return out


# ---------------------------------------------------------------------------------------------
# what the sprites must show: the figures the original has on its screen
# ---------------------------------------------------------------------------------------------

class Figures:
    """The original's XOR figures: {(x, y, graphic, height, width): colour}, switched by every draw. An erased one stays (wait) until the
    draw that follows, where the game draws it again at once."""

    def __init__(self, patch, peek):
        self.patch, self.on, self.wait, self.pics, self.peek = patch, {}, {}, pictures(peek), peek
        self.cache = {}
        n = lambda *names: {S('local.' + q) for q in names}       # noqa: E731
        self.later = n('object.erase_back', 'rocket.back', 'flame.back', 'heli.back', 'rotor.back', 'tail.back', 'ball.back',
                       'rider.back_right', 'rider.back_left')
        self.still = n('still.earth', 'still.moon', 'still.heli', 'still.ground')

    def player(self, k):
        return bool(self.pics[k[2:]][0] & PLAYER)

    def switch(self, k, colour, ret, ret2):
        """k drawn by the call that returns to ret (that routine: to ret2). -> 'unknown', 'scenery', 'off', 'on'"""
        pic = self.pics.get(k[2:])
        if pic is None:
            return 'unknown'
        if not pic[1]:
            return 'scenery'
        if k in self.on:
            c = self.on.pop(k)
            if not self.player(k):                          # a scene that goes on without the player
                self.wait = {q: v for q, v in self.wait.items() if not self.player(q)}
            if ret in self.later or ret == 'arrow' and k[0] < S('local.arrow.end') or ret == S('local.player.back') and ret2 not in self.still:
                self.wait[k] = c
            return 'off'
        for q in list(self.wait):
            if self.player(q) == self.player(k) and q[3:] == k[3:]:
                del self.wait[q]
                break
        else:
            self.wait = {}
        self.on[k] = pic[0] & 15 or colour
        return 'on'

    def tiles(self, key):
        if key not in self.cache:
            self.cache[key] = tiles(picture(self.peek, key, self.patch.cmap, self.patch.solid, self.patch.outline), picture(self.peek, key, self.patch.cmap))
        return self.cache[key]

    def wanted(self):
        out = set()
        for k, colour in list(self.on.items()) + list(self.wait.items()):
            dx, dy, c, r, pats = self.tiles(k[2:])
            for i in range(c * r):
                out.add((k[0] + dx + i % c * 16, 175 - k[1] + dy + i // c * 16, colour, pats[128 * i:128 * i + 128], self.player(k)))
        return out

    def wiped(self, limit):
        for d in (self.on, self.wait):
            for k in list(d):
                dx, dy, c, r, _ = self.tiles(k[2:])
                if limit > 191 or 175 - k[1] + dy + 16 * r <= limit:
                    del d[k]


T_NAMES = {S(n): n for n in T.sites}
STOPS = {S('local.pass.controls'): S('local.pass.on'), S('local.switch.colour'): S('local.switch.on'), S('local.item.colour'): S('local.item.on'),
         S('local.walls.flash'): S('local.walls.on'), S('local.over.entry'): S('local.over.on')}


class Pair:
    """The original's state at a site, run on by the original and by the build; the build's sprites, colours and shadow go on from
    site to site."""

    def __init__(self, patch, peek):
        self.m, self.f, self.c = Machine(patch), Figures(patch, peek), collections.Counter()
        self.last = None                # the original's colours after the last site
        self.drawn = set()

    def sync(self, ram):
        """Colours that code without a hook wrote since: the build has them too."""
        cur = ram[ATTR - RAM:ATTR_END - RAM]
        m = self.m
        if m.colours is None:
            m.colours = bytes(cur)
        elif cur != self.last:
            m.colours = bytes(a if a != b else c for a, b, c in zip(cur, self.last, m.colours))
        self.last = cur

    def shadow(self):
        """The shadow against the colours the original has in the window."""
        s = self.m.own[SHADOW:SHADOW + CELLS]
        if self.m.own[V_FRESH] or s == self.last:
            return []
        bad = [i for i in WINDOW if s[i] != self.last[i]]
        return ['shadow: %d cells differ, first row %d column %d: %02X, original %02X' % (
            len(bad), bad[0] // 32, bad[0] % 32, s[bad[0]], self.last[bad[0]])] if bad else []

    def event(self, pc, ram, R, line=None):
        """-> problems"""
        from skoolkit import CSimulator
        c, m, f, nm = self.c, self.m, self.f, self.m.nm
        name = T_NAMES[pc]
        c['at ' + name] += 1
        self.sync(ram)
        if pc == S('local.wipe.end'):
            m.colours = self.last
            return []
        if pc == S('local.main.loop'):
            return self.shadow()
        sp = R[12]
        get = lambda a: ram[a - RAM]        # noqa: E731
        if pc in STOPS:
            stop, end = STOPS[pc], None
        elif pc in WIPES:
            stop, end = pc + 3, sp
        elif pc in READS:
            stop, end = pc + (3 if READS[pc] == 'e_rdhl' else 5), sp
        else:
            stop, end = _w(get, sp), sp + 2
        # the figure list
        move = None
        if pc == PLOT:
            a = S('local.plot.graphic')
            k = (get(a + 2), get(a + 3), _w(get, a), get(a + 4), get(a + 5))
            col = get(S('local.plot.colour'))
            move = f.switch(k, (col & 7) | (8 if col & 0x40 else 0), stop, _w(get, sp + 2))
            if move == 'unknown':
                return ['a picture that is not in the table: %04X, %d x %d cells' % k[2:]]
            c['draws ' + move] += 1
        elif pc == ARROW:
            k = (R[0], R[2], S('local.gfx.arrow'), 1, 2)
            move = f.switch(k, 0, 'arrow', 0)
        elif pc in WIPES:
            f.wiped(255)
        elif pc == S('local.pass.controls'):
            f.wait = {}
        c['most figures'] = max(c['most figures'], len(f.on) + len(f.wait))
        # both machines
        mo = bytearray(m.low[0] + m.patch.rom[PAGE:RAM] + ram)
        so = CSimulator(mo, None)
        for i, v in enumerate(R):
            so.registers[i] = v
        so.run(R[24], stop)
        while end is not None and so.registers[12] != end:
            so.run(stop, stop)
        c['lines tried'] += 1
        m.start = float((c['lines tried'] * 37 % 312 if line is None else line) * 224)
        nm.wrote, nm.events, was, ups = [], [], [list(a) for a in nm.attrs], nm.c['upload into a shown pattern!']
        fl = m.run(ram, R, stop, end)
        a, b, mo, mb = so.registers, m.sim.registers, bytearray(so.memory), m.mem
        ma = mo[:]
        self.after = bytes(mo[RAM:])
        fl += ['register %s: original %02X, build %02X' % (REGNAMES[i], a[i], b[i]) for i in CMP if a[i] != b[i] and not (pc in READS and i == 13)]
        # memory: all but the colours (below), the patched bytes and what is left under the stack
        now = bytes(ma[ATTR:ATTR_END])
        for q, old, new in m.patch.sites:
            ma[q:q + len(new)] = new
        ma[ATTR:ATTR_END] = mb[ATTR:ATTR_END]
        lo = min(sp, a[12])
        ma[lo - 40:lo] = mb[lo - 40:lo]
        if ma[RAM:] != mb[RAM:]:
            bad = [q for q in range(RAM, 65536) if ma[q] != mb[q]]
            fl.append('memory: %d bytes, first %04X, original %02X, build %02X' % (len(bad), bad[0], ma[bad[0]], mb[bad[0]]))
        self.last = now
        if pc == PLOT or pc == BOX:
            o0 = ram[ATTR - RAM:ATTR_END - RAM]
            c['colour cells painted, original'] += sum(p != q for p, q in zip(o0, now))
            c['colour cells painted, build'] += sum(p != q for p, q in zip(self.before, m.colours)) if self.before else 0
        self.before = m.colours
        if name not in ('local.walls.flash',):
            fl += self.shadow()
        if pc in WIPES:
            if any(m.colours[i] != now[i] for i in WINDOW):
                fl.append('the sprites go, but the colours under them are not the original\'s')
            fl += self.beam(so, ram, R, was)
        # sprites
        if nm.nr[7] & 3:
            fl.append('speed not given back')
            nm.set_speed(0)
        if m.own[V_LOST]:
            fl.append('a figure lost')
            m.own[V_LOST] = 0
        if nm.c['upload into a shown pattern!'] > ups:
            fl.append('patterns sent into a sprite on show')
        got, want = m.sprites(), f.wanted()
        c['sprite sets compared'] += 1
        c['most sprites'] = max(c['most sprites'], len(got))
        if got != want:
            fl.append('sprites: %d not wanted, %d missing: %s' % (len(got - want), len(want - got), [q[:3] for q in list(want - got)[:2] + list(got - want)[:2]]))
        if pc not in WIPES:
            for n, ln, _ in nm.wrote:
                if was[n] != nm.attrs[n] and any(q[3] & 0x80 and q[1] - 33 <= ln < q[1] - 16 for q in (was[n], nm.attrs[n])):
                    fl.append('a sprite changed with the beam on it: sprite %d, line %d' % (n, ln))
                    break
        # what the original's draw changes is the picture at its place
        if move in ('on', 'off') and (k[2:], k[0] & 7) not in self.drawn:
            self.drawn.add((k[2:], k[0] & 7))
            fl += self.pixels(k, ram, mo)
        late = nm.now() - m.start - (a[25] - R[25])
        kind = 'draw' if pc == PLOT else name
        c['T ' + kind] += int(late)
        c['T least ' + kind] = min(c['T least ' + kind], int(late))
        c['T most ' + kind] = max(c['T most ' + kind], int(late))
        return fl

    before = after = None

    def beam(self, so, ram, R, was):
        """The window's emptying with the beam where the recording has it: no line of a sprite may be shown once the game has cleared it.
        (Before, the original's own picture stands there, with its colours.)"""
        from skoolkit import CSimulator
        nm, c, frame = self.m.nm, self.c, 69888                             # not-address: T a frame, 48K
        shown = [(n, a[1] - 32) for n, a in enumerate(was) if a[3] & 0x80]
        if not shown:
            return []
        c['wipes with figures on show'] += 1
        sim = CSimulator(bytearray(self.m.low[0] + self.m.patch.rom[PAGE:RAM] + ram), None)
        for i, v in enumerate(R):
            sim.registers[i] = v
        cleared, row, third, ends = {}, S('local.wipe.row'), S('local.wipe.middle'), []
        while len(cleared) < 144:                                           # 18 rows of 8 lines
            sim.run(sim.registers[24], row)
            hl = sim.registers[6] << 8 | sim.registers[7]
            cleared[(hl >> 5 & 0xC0) | (hl >> 2 & 0x38) | (hl >> 8 & 7)] = sim.registers[25] - R[25]
            sim.run(row)
        off = {n: t - self.m.start for n, _, t in nm.wrote if not nm.attrs[n][3] & 0x80}
        t0, late, old = R[25] % frame, 0, 0
        shift = nm.now() - self.m.start - (so.registers[25] - R[25])        # the build's wipe begins behind the hook
        c['T most, a wipe later than the original\'s'] = max(c['T most, a wipe later than the original\'s'], int(shift))
        ends = [max(t for y, t in cleared.items() if y < q) for q in (64, 128, 192)]
        for n, y in shown:
            gone = off.get(n, 1e9)
            bottom = max(q for k, q in shown if k // 8 == n // 8) + 16
            by_third = ends[0] if bottom <= 64 else ends[1] if bottom <= 128 else ends[2]
            for q in range(max(y, 8), min(y + 16, 152)):
                for k in range(4):
                    beam = k * frame + (64 + q) * 224 - t0
                    late += cleared[q] + shift < beam < gone
                    old += cleared[q] < beam < by_third
        c['wipes that showed cleared lines when a third\'s figures went with its end'] += bool(old)
        c['sprite lines shown after the game cleared them'] += late
        return ['a figure on show where the game has cleared its picture: %d lines' % late] if late else []

    def pixels(self, k, ram, mo):
        ch = set()
        for q in range(RAM, ATTR):
            d = ram[q - RAM] ^ mo[q]
            if d:
                y = (q >> 5 & 0xC0) | (q >> 2 & 0x38) | (q >> 8 & 7)
                ch |= {((q & 31) * 8 + b, y) for b in range(8) if d >> (7 - b) & 1}
        want = {(k[0] + x, 175 - k[1] + y) for x, y in ink_of(self.f.peek, k[2:])}
        self.c['pictures proved on the original\'s screen'] += 1
        return [] if ch == want else ['the original\'s draw of %04X at %d,%d is not its picture' % (k[2], k[0], k[1])]


SITES = {PLOT} | set(JP) - {S('local.plot.store')} | set(WIPES) | set(READS) | {S('local.wipe.end'), S('local.main.loop')}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    ex, states = collections.defaultdict(list), collections.defaultdict(list)
    st = {'frame': 0, 'p': None, 'skip': {}}
    c, came, inside = collections.Counter(), collections.Counter(), collections.Counter()

    age = collections.Counter()

    def on_frame_end(sim):
        st['frame'] += 1
        wait = st['p'].f.wait if st['p'] else {}            # taken off by the original, still shown by the build: at every frame, drawn in or not
        for k in list(age):
            if k not in wait:
                del age[k]
        for k in wait:
            age[k] += 1
            c['most frames an erased figure stays'] = max(c['most frames an erased figure stays'], age[k])
            if age[k] == LINGER + 1:
                c['an erased figure stays on show!'] += 1
                if len(ex['stays']) < 5:
                    ex['stays'].append((st['frame'], '%04X at %d,%d' % (k[2], k[0], k[1])))
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        if pc in INTERIORS:                             # the original's own instructions behind a site's first one
            inside[pc] += 1
            return
        came[pc] += 1
        if st['skip'].get(pc):                          # inside a site that has been run to its end already
            st['skip'][pc] -= 1
            return
        ram, R = bytes(sim.memory[RAM:65536]), list(sim.registers)
        if st['p'] is None:
            get = lambda a: ram[a - RAM]                # noqa: E731
            if not patch.extra_banks:
                patch.prepare(get)
            st['p'] = Pair(patch, get)
            st['p'].c = c
        if collect and len(states[pc]) < collect:
            states[pc].append((R, ram))
        fl = st['p'].event(pc, ram, R)
        if pc == PLOT:                                  # the box painter follows in it, for the screen and (not the player) the map
            st['skip'][BOX] = 1 if R[0] in (2, 0x80) else 2
        elif pc == S('local.cycle.entry'):
            st['skip'][S('local.map.copy')] = 1
        for q in fl:
            k = q.split(':')[0][:60] + '!'
            c[k] += 1
            if len(ex[k]) < 5:
                ex[k].append((st['frame'], T_NAMES[pc], q[:200]))

    n, err = rzx.trace(rzx_path, SITES | set(INTERIORS), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    for a, k in sorted(inside.items()):
        site = a - 1 if a - 1 in came else a - 2
        if site not in came:                            # the plotter's: its DI in front is the place counted
            site = PLOT
        if k > came[site]:
            c['jumps into a patched site!'] += k - came[site]
            ex['jumps'].append(('%04X' % a, k, T_NAMES.get(site), came[site]))
    if err:
        c['replay desynchronised!'] += 1
        ex['replay'].append((err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

STACK = 0x5F84                  # not-address: a place in the game's stack for a made-up call


def _case(pair, base, pc, regs=None, mem=None, stack=(), fresh=0):
    """A site entered from a state of the recording (fresh None: from where the last case ended) with these registers and bytes.
    -> problems"""
    ram, R = bytearray(base[1] if fresh is not None or pair.after is None else pair.after), list(base[0])
    for a, v in (mem or {}).items():
        ram[a - RAM] = v
    for k, w in enumerate(stack or (S('local.main.loop'),)):
        ram[STACK + 2 * k - RAM:STACK + 2 * k + 2 - RAM] = w.to_bytes(2, 'little')
    R[12], R[24] = STACK, pc
    for i, v in (regs or {}).items():
        R[i] = v
    m = pair.m
    if pair.last is None or fresh is not None:
        at = bytes(ram[ATTR - RAM:ATTR_END - RAM])
        m.own[V_FRESH] = fresh or 0
        m.own[SHADOW:SHADOW + CELLS] = at
        m.colours = pair.last = at
        pair.before = None
    return pair.event(pc, bytes(ram), R)


def _draw_at(peek, k, ret, colour=0x45, mode=0):
    """(memory, stack) of a call of the figure plotter: k = x, y, graphic, height, width."""
    a = S('local.plot.graphic')
    mem = dict(zip(range(a, a + 6), (k[2] & 255, k[2] >> 8, k[0], k[1], k[3], k[4])))
    mem.update({S('local.plot.colour'): colour, S('local.scene.wait'): 0x81})
    return mem, (ret, S('local.main.loop'))


def unit_tests(patch, states):
    """What the recording does not reach: every picture at every shift, on and off; crowds of eight and one too many; the four speeds;
    the small colour hooks, the shadow new and not; the emptied window over a crowd."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u.setdefault('why ' + name + ': ' + '; '.join(fl)[:200], 1)
    base = next((s for s in states.get(PLOT, [])), None)
    if base is None:
        return u
    peek = lambda a: base[1][a - RAM]           # noqa: E731
    if not patch.extra_banks:
        patch.prepare(peek)
    rnd = random.Random(1986)
    pics = sorted((k, v) for k, v in pictures(peek).items() if v[1])
    erase, draw, player = S('local.object.erase_back'), S('local.pass.on'), S('local.player.back')
    arrow = S('local.gfx.arrow')
    for key, (colour, _) in pics:
        pair, fl = Pair(patch, peek), []
        fl += _case(pair, base, S('local.pass.controls'))
        for shift in range(8):
            x, y = 8 * rnd.randrange(1, 31 - key[2]) + shift, rnd.randrange(8 * key[1] + 31, 168)
            if key[0] == arrow:                 # its plotter knows whole cells only
                x, y = x & 0xF8, 175 - (175 - y & 0xF8)
            for ret in (draw, draw if shift & 1 else player if colour & PLAYER else erase):
                if key[0] == arrow:
                    fl += _case(pair, base, ARROW, {0: x, 2: y}, fresh=None)
                else:
                    mem, st = _draw_at(peek, (x, y) + key, ret)
                    fl += _case(pair, base, PLOT, {0: 0}, mem, st, fresh=None)
            if shift & 1 and key[0] != arrow and pair.m.sprites():
                fl.append('sprites left after the picture was taken off')
        fl += _case(pair, base, S('local.pass.controls'), fresh=None)
        if pair.m.sprites():
            fl.append('sprites left after a pass')
        ok('every picture, on and off', fl)
    objs = [k for k, v in pics if not v[0] and k[0] != arrow]
    for n in range(24):
        pair, fl, here = Pair(patch, peek), [], []
        pair.m.nm.set_speed(n % 4)
        speed = lambda q: [w for w in q if 'speed' not in w]        # noqa: E731
        fl += speed(_case(pair, base, S('local.pass.controls')))
        for _ in range(7):
            key = rnd.choice(objs)
            k = (rnd.randrange(8, 240 - 8 * key[2]), rnd.randrange(8 * key[1] + 31, 168)) + key
            if k not in here:
                here.append(k)
                pair.m.nm.set_speed(n % 4)
                fl += speed(_case(pair, base, PLOT, {0: 0}, *_draw_at(peek, k, draw), fresh=None))
                if pair.m.nm.nr[7] & 3 != 0:
                    fl.append('speed %d left' % (pair.m.nm.nr[7] & 3)) if n % 4 == 0 else None
        k = (120, 100, S('local.gfx.player'), 2, 2)
        fl += speed(_case(pair, base, PLOT, {0: 2}, *_draw_at(peek, k, player), fresh=None))
        for k in rnd.sample(here, 3):                                   # three move
            fl += speed(_case(pair, base, PLOT, {0: 1}, *_draw_at(peek, k, erase), fresh=None))
            q = (min(k[0] + 2, 231),) + k[1:]
            if q not in pair.f.on:
                fl += speed(_case(pair, base, PLOT, {0: 0}, *_draw_at(peek, q, draw), fresh=None))
        ok('a crowd of eight', fl)
        for w in WIPES:
            fl = _case(pair, base, w, {4: 0, 5: 7, 6: 0x40, 7: 0x21}, fresh=None)
            if pair.m.sprites():
                fl.append('sprites left on the empty window')
            ok('the window emptied under a crowd', speed(fl))
    for n in range(8):                                                  # the wipe begun at eight places of the beam, a figure in each third
        pair, fl = Pair(patch, peek), []
        q = next(q for q, v in sorted(pair.f.pics.items()) if v[1] and not v[0] & PLAYER)
        for x, y in ((60, 140), (100, 90), (140, 45)):
            fl += _case(pair, base, PLOT, {0: 0}, *_draw_at(peek, (x, y, *q), S('local.main.loop')), fresh=0 if x == 60 else None)
        fl += _case(pair, base, WIPES[0], {4: 0, 5: 7, 6: 0x40, 7: 0x21, 25: n * 8736}, fresh=None)
        ok('the window emptied at any beam', fl + (['sprites left'] if pair.m.sprites() else []))
    for n in range(4):                                                  # game over: the window painted by the game itself, then emptied
        pair = Pair(patch, peek)
        k = (100, 90, *next(q for q, v in sorted(pair.f.pics.items()) if v[1]))
        fl = _case(pair, base, PLOT, {0: 0}, *_draw_at(peek, k, S('local.main.loop')), fresh=0)
        fl += _case(pair, base, S('local.over.entry'), {0: n, 1: 0x45 * n & 255, 15: 31 * n}, fresh=None)
        paint = bytearray(pair.after)
        for i in WINDOW:
            paint[ATTR - RAM + i] = 6
        pair.after, pair.last = bytes(paint), bytes(paint[ATTR - RAM:ATTR_END - RAM])
        pair.m.colours = bytes(6 if i in set(WINDOW) else v for i, v in enumerate(pair.m.colours))
        fl += _case(pair, base, WIPES[0], {4: 0, 5: 7, 6: 0x40, 7: 0x21}, fresh=None)
        ok('game over: the painted window emptied', fl + (['sprites left'] if pair.m.sprites() else []))
    cell = {6: 0x59, 7: 0x45}                                           # not-address: a cell of the window
    corner = {S('local.plot.x'): 2, S('local.plot.x') + 1: 3, S('local.plot.height'): 6, S('local.plot.graphic'): 0x43, S('local.plot.graphic') + 1: 0x48}
    small = (('local.switch.colour', cell, {}, (0x1234, 0)), ('local.item.colour', {**cell, 0: 0x43}, {}, (0x1234, 0)),
             ('local.fill.entry', {**cell, 0: 0x47, 2: 4, 3: 8}, {}, ()), ('local.sign.entry', {0: 0x43}, {}, ()),
             ('local.cycle.entry', {}, {}, ()), ('local.map.copy', {}, {}, ()), ('local.walls.flash', {4: 0, 5: 32, 6: 0x5A, 7: 0x43}, {}, ()),
             ('local.print.entry', {4: 0x7E, 5: 0xF4}, corner, ())) + tuple((n, {6: 0x59, 7: 0x45, 8: 0x59, 9: 0x45}, {}, ()) for n in (
                 'local.read.left', 'local.read.right', 'local.read.middle', 'local.read.only_middle', 'local.read.even_left',
                 'local.read.even_right', 'local.read.side'))
    for name, regs, mem, st in small:
        for fresh in (0, 1):
            pair = Pair(patch, peek)
            fl = _case(pair, base, S(name), regs, mem, st, fresh)
            if name.startswith('local.read'):                           # the shadow, not the screen, is what counts
                pair.m.own[SHADOW:SHADOW + CELLS] = bytes(CELLS)
                ram = bytearray(base[1])
                ram[ATTR - RAM:ATTR_END - RAM] = bytes(CELLS)
                pair.m.colours = bytes([0x40]) * CELLS
                pair.last = bytes(CELLS)
                pair.after = bytes(ram)
                fl += _case(pair, base, S(name), regs, mem, st, None)
            ok(name[6:], fl)
    inner = set(INTERIORS)                                              # no relative jump of the game into a patched site
    end = 0xFF00                                                        # not-address: above the game's code
    ok('no jump into a patched site', [
        '%04X' % a for a in range(S('local.still.earth'), end)
        if peek(a) in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38) and (a + 2 + (peek(a + 1) ^ 128) - 128) & 0xFFFF in inner and a not in NOT_JUMPS])
    if patch.sites[-1] != (JOY + 2, None, b'\x1F'):
        ok('the joystick port', ['not patched'])
    return u


def _byte(sym, new, off=0, block='page'):
    def f(patch):
        prof = copy.deepcopy(patch.prof)
        h = prof['hooks']
        b = bytearray(bytes.fromhex(h[block]))
        o = int(h['syms'][sym], 16) - (ROM_KEPT if block == 'page' else ROM_ORG) + off
        b[o:o + len(new)] = new
        h[block] = b.hex().upper()
        return Patch(prof=prof, colours=patch.cmap, outline=patch.outline, solid=patch.solid)
    return f


def _late(patch):
    """As the first form was: a third is emptied first, then the figures go."""
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    y = {k: int(v, 16) for k, v in h['syms'].items()}
    w = lambda a: a.to_bytes(2, 'little')                                   # noqa: E731
    rom, page = bytes.fromhex(h['rom']), bytes.fromhex(h['page'])
    at, x = ROM_ORG + len(rom), y['x_wipe'] - ROM_ORG
    rom += b'\xCD' + w(S('local.wipe.third')) + rom[y['e_wipe'] - ROM_ORG:x] + rom[x:x + 4] + b'\xC9'      # CALL; page in, JP; page out, RET
    k = page.index(b'\xC3' + w(y['x_wipe']))
    page = page[:k + 1] + w(at + 3 + x - (y['e_wipe'] - ROM_ORG)) + page[k + 3:]
    h['rom'], h['page'], h['syms']['e_wipe'] = rom.hex().upper(), page.hex().upper(), '0x%04X' % at
    return Patch(prof=prof, colours=patch.cmap, outline=patch.outline, solid=patch.solid)


def _thick(patch):
    """A second ring round the outline."""
    q = Patch(prof=patch.prof, colours=patch.cmap)
    base = q.prepare

    def prepare(peek):
        global picture
        real = picture
        try:
            def picture(*a, **k):
                out = real(*a, **k)
                out.update({p: BLACK for p in figoutline.outline(out)})
                return out
            base(peek)
        finally:
            picture = real
        return q
    q.prepare = prepare
    return q


NEGATIVES = {
    'a figure taken off keeps its sprites': _byte('neg_hide', b'\xC9'),
    'sprites changed with the beam on them': _byte('h_beam', b'\xC9'),
    'an erased figure never waits for its draw': _byte('h_later', b'\xAF\x32\x29\x1C\xC9'),
    'an emptied window keeps its sprites': _byte('neg_off', b'\xC9'),
    'the sprites go when the window is empty, not before': _late,
    'the colour boxes on the screen, not in the shadow': _byte('p_box.shad', b'\0\0'),
    'the logic reads the screen\'s colours': _byte('e_rdhl', b'\0\0', 4, 'rom'),
    'an outline two pixels thick': _thick,
    'the room\'s colours back at game over': _byte('e_over', b'\0\0\0', 7, 'rom'),
}


def negative_patches(patch):
    return [(n, f(patch)) for n, f in NEGATIVES.items()]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    fails.pop('upload into a shown pattern!', None) if not c['upload into a shown pattern!'] else None
    if not c['draws on'] or not c['sprite sets compared']:
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'the screen\'s colour cells changed by each draw of a figure, in the original and in the build',
                            c['colour cells painted, original'], c['colour cells painted, build'], c['colour cells painted, original'])
        outcome = {}
        for nname, q in negative_patches(patch):
            caught = [k for k in verify(q, r, stop=min(quick or 420, 420))[0] if k.endswith('!')]
            outcome[nname] = bool(caught or [k for k in unit_tests(q, states) if k.endswith('FAIL!')])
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
    say('Verify    : %s  %d frames, %d draws and %d erases, %d passes, %d sprite sets compared, at most %d figures and %d sprites; '
        'colour cells painted by draws: original %d, build %d; %d pictures proved on the original\'s screen -> %s' % (
            os.path.basename(r), c['frames'], c['draws on'], c['draws off'], c['at local.main.loop'], c['sprite sets compared'], c['most figures'],
            c['most sprites'], c['colour cells painted, original'], c['colour cells painted, build'], c['pictures proved on the original\'s screen'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
    n = c['draws on'] + c['draws off']
    if n:
        say('            T a draw takes more than the original\'s without contention: mean %d, least %d, most %d' % (c['T draw'] // n, c['T least draw'], c['T most draw']))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : phantomas (the XOR plotters run on; one switched list of figures shown as sprites over them, colours in a shadow)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex',
            'toggles': dict(figoutline.toggle(name + '_nooutline.nex'), **seethrough.toggle(name + '_seethrough.nex'))}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
