"""Avenger (Gremlin Graphics, 1986, 48K) - engine 'avenger': the ninja, the beasts, bursts, smoke, stars and the things that lie
about as hardware sprites. Facts and design: games/avenger.md; hooks: asm/avenger_hooks.asm; the game's places:
docs/sites/avenger.json ("register": true; no game address stands in this module).

The game composes each figure into tiles of its own (mask and picture over the scenery's tile, in the scenery's colour), puts
them into the map and copies the map's window to the screen. The composer still runs in its own time; for the length of the
copy the map gets back the bytes the composer kept, so the screen gets clean scenery. The figures come as sprites from the
game's records, changed together with the view while the beam is below the window: the ink in one fixed colour a kind, details of paper black (the black beast: dark white), the game's own ring of paper trimmed to
a 1-pixel black outline (up, down, left, right). The things keep the changing ink the game gives them, on a white body.

verify() replays the recording on the original; at the views it runs the original's code and the build's from the same state:
registers (R included), memory and time; the build's scenery with the game's masks and pictures laid over it must be the
original's window bit for bit; and the sprites must be those pictures at those places. A level's closing and opening, texts
over the window and the wipe at the end of play are run the same way.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'avenger'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PBANKS = (13, 14)               # the pictures: 512 bytes each, 16 to an 8K page
NR_MMU1 = hwaddr.NR_MMU0 + 1
CODE_END, PMAP, PMAP_LEN, PAGE_LEN = 0x0A00, 0x1000, 0x4E0, 0x1E00      # not-address: state page offsets
TAIL, MAX_TAIL = S('start.tail'), 0x100         # not-address: the blank bytes the start-up tail may take
VIEW = (40, 8, 223, 119)        # the window: columns 5-27, rows 1-14
OFF = 32                        # sprite x, y of the screen's corner
NREC, RECSIZE = 7, 28
LINE, LINES = 224, 312          # not-address: T a line, lines a frame (48K)

SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # colours 0-15
BLACK, WHITE, BWHITE = 8, 7, 15
OUTLINE = BLACK                 # the 1-pixel outline of every figure: change it here
INK = 1                         # the things' ink in their own set of colours: the game's step
KINDS = {'ninja': WHITE, 'axe_man': 10, 'beast': BLACK, 'swordsman': 13, 'ogre': 6, 'serpent': 12, 'spider': 3, 'bone_man': BWHITE,
         'robed_man': 9, 'burst': 14, 'smoke': BWHITE, 'star': INK, 'thing': INK, 'unused': 14}
LINED = ('burst', 'smoke', 'star')      # light with thin dark lines, as the game shows them on every floor: the paper has the colour
RED = {32 + WHITE: 16 + 10, 10: 16 + 2}   # the option `Ninja bright red`: places in the hooks' colour list: the ninja's, the axe man's
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'avenger_colours.json')      # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/avenger_colours.json', 'clear': False,
            'note': 'Avenger colour map (docs/COLOURS.md): key = picture byte (hex address, check = its value), bit = pixel; a '
                    'painted pixel of a figure takes the Spectrum colour given (1-15), the rest keep the kind\'s: '
                    + ', '.join(sorted(k for k in KINDS if k != 'unused'))}
scenery_map = scenerypaint.ula_map

DRAW, VCALL, VBACK, THINK = S('local.pass.draw'), S('local.view.call'), S('local.view.back'), S('local.pass.think')
PICS = (S('local.picture.shifted'), S('local.picture.even'), S('local.picture.mirrored'))
CLOSE, CSTEP, SHUT = S('local.close.entry'), S('local.close.step'), S('local.close.end')
TURN, LAST = S('local.last.turn'), S('local.last.start')
OSTEP, TEXT, WIPE = S('local.open.step'), S('local.text.entry'), S('local.wipe')
RECS, CLOSED, INKSTEP = S('local.record.first'), S('local.view.closed'), S('local.items.step')
TCOL = S('local.tile.colours')
SITES = {PICS[0]: ('e_pic', 0xCD), PICS[1]: ('e_pic', 0xCD), PICS[2]: ('e_pic', 0xCD), VCALL: ('e_copy', 0xCD), VBACK: ('e_post', 0xCD),
         CSTEP: ('e_close', 0xCD), SHUT: ('e_shut', 0xCD), OSTEP: ('e_open', 0xCD), S('local.last.first'): ('e_turn', 0xC3), TURN: ('e_run', 0xC3), TEXT: ('e_text', 0xC3), WIPE: ('e_wipe', 0xCD)}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_avenger(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: the game's masks and pictures -> pixels -> sprite patterns
# ---------------------------------------------------------------------------------------------

def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def pictures():
    """[(name, kind, picture, mask, cells wide and high)]: every picture of the game, in the order of their numbers."""
    out, base = [], S('local.gfx.first')
    for k in range(15):
        out.append(('thing %d' % k, 'star' if k in (11, 12) else 'thing', base + 64 * k, base + 64 * k + 32, 2))
    n = base + 0x3C0            # not-address: offset of the ninja's pictures
    for group, single in ((0, 4), (0xB00, 3)):  # not-address: offsets: with bare hands, with a sword
        sets = [(0, 3), (6, 2), (10, 2)] + [(14 + 2 * i, 1) for i in range(single)]     # place in 128 bytes, steps
        for at, steps in sets:
            for i in range(steps):
                pic = n + group + 128 * (at + i)
                out.append(('ninja %d' % (len(out) - 15), 'ninja', pic, pic + 128 * steps, 4))
    b = base + 0x18C0           # not-address: offset of the beasts' pictures
    for k, kind in enumerate(('axe_man', 'beast', 'swordsman', 'ogre', 'serpent', 'spider', 'bone_man', 'robed_man', 'unused',
                              'unused', 'burst', 'smoke')):
        for step in range(2):
            pic = b + 0x120 * k + 72 * step     # not-address: offset
            out.append(('%s %d' % (kind, step), kind, pic, pic + 144, 3))
    return out


def raw(peek, f):
    """(ink {(x, y): (picture byte, bit)}, paper {(x, y)}, turned {(x, y)}) of a picture: mask and picture set, mask alone,
    picture alone (single pixels that turn the scenery over; dropped)."""
    name, kind, pic, mask, w = f
    ink, paper, turned = {}, set(), set()
    for r in range(w):
        for c in range(w):
            for j in range(8):
                o = (r * w + c) * 8 + j
                p, k = peek(pic + o), peek(mask + o)
                for b in range(8):
                    q, s = (8 * c + b, 8 * r + j), 0x80 >> b
                    if k & s:
                        if p & s:
                            ink[q] = (pic + o, b)
                        else:
                            paper.add(q)
                    elif p & s:
                        turned.add(q)
    return ink, paper, turned


N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def figure_pixels(peek, f, cmap=None, outline=True):
    """{(x, y): palette index} of a picture. The paper the ink touches (above, below, left, right) is black: the outline, 1 pixel
    of the game's own ring, and the details inside; ring pixels at a corner of the ink only are left out. A thing's paper is
    white but for the outline; bursts, smoke and stars (LINED) are light all over with their own thin dark lines."""
    kind, size = f[1], 8 * f[4]
    col = KINDS[kind]
    ink, paper, turned = raw(peek, f)
    box = {(x, y) for x in range(size) for y in range(size)}
    bare = box - set(ink) - paper
    if kind in LINED:           # no outline of ours: its own lines are the edge
        ring, out = set(), dict.fromkeys(paper, col if kind != 'star' else BWHITE)
        col = INK if kind == 'star' else BLACK
    elif kind == 'thing':
        ring = {p for p in paper if any((p[0] + i, p[1] + j) in bare for i, j in N4)}
        out = {p: OUTLINE if p in ring else BWHITE for p in paper}
    else:
        dark = {p for p in paper if any((p[0] + i, p[1] + j) in ink for i, j in N4)}
        rest, todo, seen = paper - dark, list(bare), set(bare)
        while todo:             # the ring's outer pixels: reached from outside without crossing the outline
            x, y = todo.pop()
            for i, j in N4:
                q = (x + i, y + j)
                if q in rest and q not in seen:
                    seen.add(q)
                    todo.append(q)
        out = dict.fromkeys(paper - seen, WHITE if col == BLACK else BLACK)    # a black figure: light inside and rim
        ring = {p for p in out if any((p[0] + i, p[1] + j) in seen for i, j in N4)}
    if not outline:
        out = {p: v for p, v in out.items() if p not in ring}
    for p, (a, bit) in ink.items():
        v = col
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][bit]:
            v = e[2][bit]
            if kind in ('thing', 'star') and v == INK:
                v = 9                   # dark blue: that number is the game's own ink in the things' set
        out[p] = v
    return out


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def pattern(pix, x0, y0):
    t = bytearray(128)
    for (x, y), v in pix.items():
        if x0 <= x < x0 + 16 and y0 <= y < y0 + 16:
            t[(y - y0) * 8 + (x - x0) // 2] |= v << (0 if (x - x0) & 1 else 4)
    return bytes(t)


def make_tables(peek, cmap=None, outline=True):
    """-> (picture address / 8 -> number, {bank: its patterns}): four 16 x 16 patterns a picture."""
    figs, base = pictures(), S('local.gfx.first')
    pmap, pats = bytearray(b'\xFF' * PMAP_LEN), []
    for n, f in enumerate(figs):
        pmap[(f[2] - base) // 8] = n
        pix = figure_pixels(peek, f, cmap, outline)
        pats.append(b''.join(pattern(pix, x, y) for y in (0, 16) for x in (0, 16)))
    data = b''.join(pats).ljust(len(PBANKS) * RAM, b'\0')
    return bytes(pmap), {b: data[i * RAM:(i + 1) * RAM] for i, b in enumerate(PBANKS)}


def colour_identity(peek):
    a = S('local.gfx.first')
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'avenger-gfx-1: %04X picture byte, bit = pixel',
            'inputs': hashlib.md5(bytes(peek(a + i) for i in range(0x2640))).hexdigest(), 'geometry': None}     # not-address: length


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Avenger figures -> hardware sprites (the map without figures for the length of the view copy, sprites changed with it)'

    def __init__(self, prof=None, colours=None, outline=True, red=False):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline, self.red = outline, red
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = True         # the game keeps pictures there
        self.keep_printer_buffer = True
        self.tail_addr, self.max_tail = TAIL, MAX_TAIL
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
        pmap, self.pattern_banks = make_tables(peek, self.cmap, self.outline)
        page[PMAP:PMAP + PMAP_LEN] = pmap
        for i, v in RED.items() if self.red else ():
            page[self.syms['PALT'] + i] = v
        self.hook_page_data = bytes(page)
        self.extra_banks = {12: self.page + bytes(PAGE)}
        self.extra_banks.update(self.pattern_banks)
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Avenger patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Avenger dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern banks and the state page's picture map. -> (nex, info)."""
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
    page[off + PMAP:off + PMAP + PMAP_LEN] = p.hook_page_data[PMAP:PMAP + PMAP_LEN]
    new = dict(p.pattern_banks)
    new[b] = bytes(page)
    out, changed = splice(nex, new)
    return out, {'banks changed': changed}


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
    patch = Patch()
    ok = _convert(z80, os.path.join(out, name + '_sprites.nex'), patch, say, 'Sprites   ') and ok
    ok = _convert(z80, os.path.join(out, name + '_nooutline.nex'), Patch(outline=False), say, 'No outline') and ok
    ok = _convert(z80, os.path.join(out, name + '_red.nex'), Patch(red=True), say, 'Red ninja ') and ok
    return ok, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM; state page at slot 0, pictures at slot 1 inside the hooks)
# ---------------------------------------------------------------------------------------------

class _Ports:
    """No key pressed, nothing on the bus."""

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stops, sp=None, limit=4000000):
    """To an address of `stops` (with SP = sp). -> the address, or None."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while True:
        ops[mem[R[24]]]()
        if R[24] in stops and (sp is None or R[12] == sp):
            return R[24]
        n += 1
        if n > limit:
            return None


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
BUSY = range(VIEW[1], VIEW[3] + 1)      # beam lines of the window


class Machine:
    """The patched Next beside the original: its registers and sprites (nm), clip window, colours, state page, alt ROM."""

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
        self.beam, self.n, self.late, self.ink, self.run = 0, 0, 0, 0, 0
        self.window, self.model, self.cuts, self.things = None, [], [], {}
        stub = bytearray(65536)
        stub[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        stub[STUB_SP], stub[STUB_SP + 1] = 0xFE, 0xFF
        nm = self.nm = NextModel(Simulator(bytearray(65536), {}), speed=0)
        nm.nr[hwaddr.NR_MMU0] = nm.nr[NR_MMU1] = 0xFF
        stub[:RAM] = self.alt
        sim = Simulator(stub, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim, stub)
        if not _run(sim, (STUB_SP + 0xE,), None, 200000):      # not-address: the return word above
            raise ValueError('setup does not return')
        nm.set_speed(0)
        self.beam = 0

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
            if self.pal.get(self.pal_i) != val and self.shown():
                self._touch()
            self.pal[self.pal_i] = val
            self.pal_i = self.pal_i + 1 & 255
        elif 0x35 <= reg <= 0x39:
            if nm.attrs[nm.aidx][reg - 0x35] != val:
                self._touch()
        return nm.nextreg(reg, val, *x)

    def _touch(self):
        line = self.nm.line()
        self.beam += line in BUSY
        self.late = max(self.late, (line - BUSY[-1]) % LINES)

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
        nm.real, nm.t_last = float((nm.now() // (LINES * LINE) + 2) * LINES * LINE + line * LINE), nm.R[25]

    def sprites(self):
        """{(x, y): (palette index, colour byte)} the visible sprites show inside the clip window; a higher number in front."""
        out = {}
        nm = self.nm
        x1, x2, y1, y2 = self.clip
        for a in nm.attrs if nm.nr.get(0x15, 0) & 0x41 == 1 else ():
            if a[3] & 0x80:
                x, y = a[0] + (a[2] & 1) * 256 - OFF, a[1] + (a[4] & 1) * 256 - OFF
                base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
                off = a[2] & 0xF0
                for j in range(16):
                    if y1 <= y + j <= y2:
                        for k in range(16):
                            b = nm.pattern[base + j * 8 + k // 2] >> (0 if k & 1 else 4) & 15
                            sx = x + (15 - k if a[2] & 8 else k)
                            if b and x1 <= sx <= x2:
                                out[sx, y + j] = off + b
        return {q: (v, self.pal.get(v)) for q, v in out.items()}

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)

    def pair(self, mem, R):
        """Two machines at this state: the original (o, so) and the patched game (p, sp) with the build's own window."""
        from .simpool import machine
        o, p = bytearray(mem), bytearray(mem)
        p[:RAM] = self.alt
        for a, b in self.window or ():
            p[a:a + len(b)] = b
        for a, v in self.psite.items():
            p[a] = v
        so = machine(_rw(), o, list(R), 'o')
        so.set_tracer(_Ports())
        sp = machine(_rw(), p, list(R), 'p')
        self.bind(sp, p)
        return o, so, p, sp


# ---------------------------------------------------------------------------------------------
# truth: the records the game's composer takes, its masks and pictures over the build's own scenery, the original's screen
# ---------------------------------------------------------------------------------------------

def scr(x, y):
    return hwaddr.SCREEN + ((y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5) + (x >> 3)


def in_view(p):
    return VIEW[0] <= p[0] <= VIEW[2] and VIEW[1] <= p[1] <= VIEW[3]


def noted(peek, ix, de):
    """(record number, record, picture, mirrored, x, y on the screen) of a figure the composer has just asked for."""
    o = _w(peek, S('local.view.origin')) - S('local.view.zero')
    x = (_w(peek, ix) & 0xFFFE) - 8 * (o % 96) + VIEW[0]        # not-address: 96 cells in a row of the map
    y = _w(peek, ix + 2) - 8 * (o // 96) + VIEW[1]
    return (ix - RECS) // RECSIZE, ix, de, peek(ix + 11) >> 1 & 1, x, y


class Model:
    """The pictures, cached: {number: pixels}, and which address is which."""

    def __init__(self, patch, peek):
        self.figs = pictures()
        self.at = {f[2]: n for n, f in enumerate(self.figs)}
        self.pix = [figure_pixels(peek, f, patch.cmap, patch.outline) for f in self.figs]
        self.raw = [raw(peek, f) for f in self.figs]

    def place(self, pixels, n, fig):
        """The pixels of a picture at its place on the screen: {(x, y): value} or a set."""
        size, (rec, ix, de, mirror, x, y) = 8 * self.figs[n][4], fig
        at = lambda p: (x + (size - 1 - p[0] if mirror else p[0]), y + p[1])    # noqa: E731
        if isinstance(pixels, dict):
            return {at(p): v for p, v in pixels.items() if in_view(at(p))}
        return {at(p) for p in pixels if in_view(at(p))}


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def compare(so, sp_, o, p, m, mem, regs=CMP, screen=True):
    """Registers, memory, pages and speed after an event."""
    fl = ['register %d: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
          for i in regs if so.registers[i] != sp_.registers[i]]
    if p[:RAM] != m.alt:
        fl.append('writes below the RAM, or a page not given back')
    if m.nm.nr.get(hwaddr.NR_MMU0) != 0xFF or m.nm.nr.get(NR_MMU1) != 0xFF:
        fl.append('slot 0 or 1 not given back')
    top = so.registers[12]
    q = bytearray(p)
    for a in m.psite:
        q[a] = mem[a]
    end = hwaddr.ATTR + hwaddr.ATTR_SIZE
    if o[end:] != q[end:]:
        for ad in range(end, 65536):
            if o[ad] != q[ad] and not _dead(ad, top):
                fl.append('memory: %04X original %02X, patched %02X' % (ad, o[ad], q[ad]))
                break
    if screen:
        for y in range(192):        # outside the window the screens are equal
            for x in range(0, 256, 8):
                if not in_view((x, y)):
                    a, b = scr(x, y), hwaddr.ATTR + (y >> 3) * 32 + (x >> 3)
                    if o[a] != p[a] or o[b] != p[b]:
                        fl.append('screen outside the window at %d,%d' % (x, y))
                        return fl
    return fl


def colour(m, i):
    """The colour byte palette place i must have: the game's own ink for a thing or a star that lies about, black lines for a
    flying one, the kind's fixed colour else; in the last scene the picture's own running ink (black, then m.run)."""
    v = 8 | m.ink if i == 16 + INK else BLACK if i == 48 + INK else RED.get(i, i & 15) & 15 if m.patch.red else i & 15
    if m.run and (i in (16 + INK, 48 + INK) or v != BLACK and not (i >> 4 != 2 and i & 15 == 15 or i == 14)):
        v = 8 | ((v & 7) + m.run & 7 if i & 15 == INK else m.run)
    return SPECTRUM[v] if v & 7 else 0


def recoloured(m, figs, o, got, c):
    """The game writes the ink of the cells under a thing or a star that lies about (0xDB02): every ink pixel of it that is in
    front there must show that very ink. figs: [(record, ink pixels, all pixels)] back to front. -> failures"""
    front, bad, top = {}, collections.Counter(), {}
    if m.run:           # the last scene: every figure's ink is the picture's, where that began at black
        for rec, ink, every in figs:
            front.update(dict.fromkeys(every))
            front.update(dict.fromkeys(ink, rec))
        for q, rec in front.items():
            a = o[hwaddr.ATTR + (q[1] >> 3) * 32 + (q[0] >> 3)]
            if rec in (0, 1, 2, 3) and q in got and a & 7 == m.run:
                c['ink pixels of figures against the last scene\'s own ink'] += 1
                bad[m.run] += got[q][1] != SPECTRUM[8 | m.run] and got[q][1] not in (SPECTRUM[14], SPECTRUM[15], 0)
        return ['a figure keeps its colour where the picture\'s runs round: %s' % dict(+bad)] if +bad else []
    for rec, ix, de, mirror, x, y in m.model:       # the last figure composed into a cell has its tile there, and its colour
        size = 5 if rec == 0 else 4 if rec < 4 else 3
        top.update({((x >> 3) + i, (y >> 3) + j): (rec, i, j) for i in range(size) for j in range(size)})
    for rec, ink, every in figs:
        front.update(dict.fromkeys(every))
        front.update(dict.fromkeys(ink, rec))
    for q, rec in front.items():
        t = top.get((q[0] >> 3, q[1] >> 3))
        if rec not in (4, 5) or q not in got or t[0] != rec or t[1] > 1 or t[2] > 1:
            continue
        a = o[hwaddr.ATTR + (q[1] >> 3) * 32 + (q[0] >> 3)]
        if not a:                       # a cell of a closing or opening picture
            continue
        c['ink pixels of lying things against the game\'s own ink'] += 1
        c['lying ink %d seen' % (a & 7)] += 1
        if got[q][1] not in ((0,) if not a & 7 else (SPECTRUM[a & 7], SPECTRUM[8 | a & 7])):
            bad[a & 7] += 1
    return ['a thing lies in one colour where the game changes it: %s' % dict(bad)] if bad else []


def picture(m, model, o, p, c, region=VIEW):
    """The build's picture against the original's, every pixel of the window. region: the part a closing or opening picture still
    shows (x0, y0, x1, y1), None for none."""
    fl, got = [], m.sprites()
    want, comp, figs = {}, {}, []
    for fig in m.model:
        n = model.at.get(fig[2])
        if n is None:
            fl.append('an unknown picture: %04X' % fig[2])
            continue
        off = {0: 32, 4: 16, 5: 16, 6: 48}.get(fig[0], 0)
        want.update({q: v + off for q, v in model.place(model.pix[n], n, fig).items()})
        ink, paper, turned = model.raw[n]
        figs.append((fig[0], model.place(set(ink), n, fig), model.place(paper, n, fig)))
        for q in model.place(set(ink), n, fig):
            comp[q] = 1
        for q in model.place(paper, n, fig):
            comp[q] = 0
        for q in model.place(turned, n, fig):
            comp[q] = 2         # turned over, set or left, by which of the composer's four ways it was drawn: not compared
    in_cut = lambda q: any(a <= q[0] <= b and t <= q[1] < t + 8 for a, b, t in m.cuts)          # noqa: E731
    want = {q: v for q, v in want.items() if not in_cut(q) and region and region[0] <= q[0] <= region[2] and region[1] <= q[1] <= region[3]}
    c['sprite pixels compared'] += len(want)
    c['max sprites shown'] = max(c['max sprites shown'], m.shown())
    if {q: v[0] for q, v in got.items()} != want:
        a, b = {(q, v[0]) for q, v in got.items()}, set(want.items())
        fl.append('sprites: %d pixels shown, %d expected; first extra %s missing %s' % (len(got), len(want), sorted(a - b)[:3], sorted(b - a)[:3]))
    fl += recoloured(m, figs, o, got, c)
    wrong = sorted({v[0] for v in got.values() if v[1] != colour(m, v[0])})
    if wrong:
        fl.append('sprite colours: %s differ' % wrong[:6])
    bad = held = 0
    for cy in range(VIEW[1] >> 3, (VIEW[3] >> 3) + 1):
        for cx in range(VIEW[0] >> 3, (VIEW[2] >> 3) + 1):
            at = hwaddr.ATTR + cy * 32 + cx
            text = in_cut((8 * cx, 8 * cy))
            thing = m.things.get((cx, cy))
            if thing is not None and m.run:
                thing = thing & 0xF8 | (thing & 7) + m.run & 7
            if thing is not None and not text and o[at]:
                c['colour cells of the original holding a figure colour'] += o[at] != thing
                held += p[at] != thing
            elif o[at] != p[at]:
                fl.append('colour cell %04X: original %02X, build %02X' % (at, o[at], p[at]))
                return fl
            for j in range(8):
                a = scr(8 * cx, 8 * cy + j)
                if o[a] != p[a] or any((8 * cx + b, 8 * cy + j) in comp for b in range(8)):
                    for b in range(8):
                        q = (8 * cx + b, 8 * cy + j)
                        x, y = o[a] >> (7 - b) & 1, p[a] >> (7 - b) & 1
                        k = None if text else comp.get(q)
                        bad += k != 2 and x != (y if k is None else k)
                        c['single pixels the build leaves out'] += k == 2
                        c['picture pixels compared'] += k != 2
    c['visible colour cells checked'] += len({(x >> 3, y >> 3) for x, y in got} | set(m.things))
    c['visible colour cells holding a figure colour'] += held
    if held:
        fl.append('a thing\'s colour stays in %d cells' % held)
    if bad:
        fl.append('picture: %d pixels are not the scenery with the game\'s pictures over it' % bad)
    return fl


def _window(mem):
    """The window's bytes on the screen: [(address, value)]."""
    out, w = [], (VIEW[2] - VIEW[0] + 1) >> 3
    for cy in range(VIEW[1] >> 3, (VIEW[3] >> 3) + 1):
        a = hwaddr.ATTR + cy * 32 + (VIEW[0] >> 3)
        out.append((a, bytes(mem[a:a + w])))
        for j in range(8):
            a = scr(VIEW[0], cy * 8 + j)
            out.append((a, bytes(mem[a:a + w])))
    return out


def original_time(mem, R, line):
    """T from the copy's CALL to its return on a 48K with its memory waits, from this beam line."""
    from skoolkit.cmiosimulator import CMIOSimulator
    s = CMIOSimulator(bytearray(mem), {'PC': VCALL, 'SP': R[12]})
    r = s.registers
    for i in range(24):
        r[i] = R[i]
    r[25] = (line + 64) * LINE          # not-address: lines before the first of the picture
    s.set_tracer(_Ports())
    t0 = r[25]
    _run(s, (VBACK,), R[12])
    return r[25] - t0


def pass_event(m, model, mem, R, c, pace=None):
    """One pass of the drawing, original and build: composer, copy, opening of a closed picture, map put back. -> failures"""
    fl, mem, R = [], bytes(mem), list(R)
    m.n += 1
    pace = m.n % 8 == 1 if pace is None else pace
    m.window = None
    o, so, p, sp_ = m.pair(mem, R)
    nm = m.nm
    m.at_line(m.n * 67 % LINES)
    speed, beam, sp = nm.nr.get(7, 0) & 3, m.beam, R[12]
    m.model, m.cuts, m.things, m.run = [], [], {}, 0
    back = tuple(a + 3 for a in PICS)
    extra = 0
    try:
        while True:
            t0, to = nm.now(), so.registers[25]
            a, b = _run(so, back + (VCALL,)), _run(sp_, back + (VCALL,))
            extra += nm.now() - t0 - (so.registers[25] - to)
            if a is None or a != b:
                return ['original and build part in the composer: %s %s' % (a, b)]
            fl += ['register %d at %04X: original %02X, patched %02X' % (i, a, so.registers[i], sp_.registers[i])
                   for i in CMP if so.registers[i] != sp_.registers[i]][:2]
            if a == VCALL:
                break
            r = so.registers
            m.model.append(noted(o.__getitem__, r[8] << 8 | r[9], r[4] << 8 | r[5]))
        m.ink = o[INKSTEP] & 3
        for rec, ix, de, mirror, x, y in m.model:
            if rec in (4, 5):
                for k in (0, 1, 3, 4):
                    q = (x >> 3) + k % 3, (y >> 3) + k // 3
                    if in_view((8 * q[0], 8 * q[1])):
                        m.things[q] = None
        rc, oc = list(so.registers), bytes(o)
        t0, l0 = nm.now(), nm.line()
        closed = o[CLOSED]
        entry = S('copier.entry')
        if _run(sp_, (entry,), sp_.registers[12] - 2) is None:
            return ['hook did not reach the copy']
        l1, t1 = nm.line(), nm.now()
        for q in m.things:
            m.things[q] = _under(oc, m.model, q)
        s0 = rc[12]
        if _run(so, (VBACK,), s0) is None or _run(sp_, (VBACK,), s0) is None:
            return ['the copy did not return']
        t2 = nm.now()
        if closed:
            p[:RAM] = m.alt             # the copy's colours went to the ROM: no writes there on the machine
            o[:RAM] = mem[:RAM]
        if _run(so, (VBACK + 3,), s0) is None or _run(sp_, (VBACK + 3,), s0) is None:
            return ['the hook after the copy did not return']
        t3 = nm.now() + extra           # what the notes of the figures took is given back here
        fl += ['register %d after the copy: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
               for i in CMP if so.registers[i] != sp_.registers[i]][:3]
        if closed:
            c['views opened'] += 1
            if m.sprites():
                fl.append('sprites on the closed picture')
            for left in range(7, 0, -1):
                if _run(so, (OSTEP + 3,)) is None or _run(sp_, (OSTEP + 3,)) is None:
                    return ['an opening step did not return']
                fl += picture(m, model, o, p, c, (VIEW[0], 8 * left, VIEW[2], 127 - 8 * left))
        else:
            fl += picture(m, model, o, p, c)
        if _run(so, (THINK,), sp) is None or _run(sp_, (THINK,), sp) is None:
            return ['the pass did not end']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return fl + ['hook crashed: %s' % str(x)[:80]]
    fl += compare(so, sp_, o, p, m, mem)
    c['T of the notes, a figure'] = int(extra / max(1, len(m.model)))
    m.window = _window(p)
    c['passes'] += 1
    c['figures shown'] += len(m.model)
    for f in m.model:
        n = model.at.get(f[2])
        if n is not None:
            c['shown: ' + model.figs[n][1]] += 1
    c['sprites set at the latest, lines after the window'] = max(c['sprites set at the latest, lines after the window'], m.late)
    if m.beam != beam:
        fl.append('beam: %d changes of the sprites on the window' % (m.beam - beam))
    end = l1 + (t2 - t1) / LINE
    c['copy ends at the latest, line'] = max(c['copy ends at the latest, line'], int(end))
    if l1 <= VIEW[3] or end > LINES + VIEW[1]:
        fl.append('beam: the copy runs into the window, lines %d to %d' % (l1, end))
    if nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if pace and speed == 0:
        to = original_time(oc, rc, l0)
        c['copies timed'] += 1
        c['T original'] += to
        c['T patched'] += int(t3 - t0)
        c['worst difference in T'] = max(c['worst difference in T'], int(abs(t3 - t0 - to)))
        if abs(t3 - t0 - to) > 12 * LINE:
            fl.append('time: original %d T, build %d T from line %d' % (to, t3 - t0, l0))
    return fl


def _under(mem, figs, cell):
    """The colour of the tile under a thing, from the map bytes its composer kept; the last one drawn there counts."""
    for rec, ix, de, mirror, x, y in reversed(figs):
        size = 5 if rec == 0 else 4 if rec < 4 else 3
        cx, cy = cell[0] - (x >> 3), cell[1] - (y >> 3)
        if 0 <= cx < size and 0 <= cy < size:
            code = mem[_w(mem.__getitem__, ix + 20) + cy * size + cx]
            # another figure's tile under it: that figure's own copy of the colour, before the ink's step
            for r2, ix2, d2, m2, x2, y2 in figs:
                first, s2 = mem[ix2 + 15], 5 if r2 == 0 else 4 if r2 < 4 else 3
                if first <= code < first + s2 * s2 and ix2 != ix:
                    k = code - first
                    return mem[TCOL + mem[_w(mem.__getitem__, ix2 + 20) + k]]
            return mem[TCOL + code]
    return None


def close_event(m, model, mem, R, c):
    """The picture closes, 0xD214 to its return. -> failures"""
    mem = bytes(mem)
    o, so, p, sp_ = m.pair(mem, R)
    top, back = (R[12] + 2) & 0xFFFF, _w(mem.__getitem__, R[12])
    fl = []
    try:
        for n in range(1, 12):
            if _run(so, (CSTEP + 3,)) is None or _run(sp_, (CSTEP + 3,)) is None:
                return ['a closing step did not return']
            fl += picture(m, model, o, p, c, (VIEW[0] + 8 * n, VIEW[1], VIEW[2] - 8 * n, VIEW[3]))
        if _run(so, (back,), top) is None or _run(sp_, (back,), top) is None:
            return ['the closing did not return']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return fl + ['hook crashed: %s' % str(x)[:80]]
    if m.sprites():
        fl.append('sprites left on the closed picture')
    fl += compare(so, sp_, o, p, m, mem)
    m.window = _window(p)
    c['views closed'] += 1
    return fl


def text_event(m, model, mem, R, c):
    """A text over the window, 0xBC1C to its return. -> failures"""
    mem = bytes(mem)
    o, so, p, sp_ = m.pair(mem, R)
    m.at_line(m.n * 41 % LINES)
    top, back = (R[12] + 2) & 0xFFFF, _w(mem.__getitem__, R[12])
    beam, speed = m.beam, m.nm.nr.get(7, 0) & 3
    hl, de = R[6] << 8 | R[7], R[4] << 8 | R[5]
    n = next(k for k in range(1, 256) if not mem[de + k])
    row, col = hl >> 8 & 0x18 | hl >> 5 & 7, hl & 31
    try:
        if _run(so, (back,), top) is None or _run(sp_, (back,), top) is None:
            return ['the text did not return']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    if m.shown() and 1 <= row <= 14:
        m.cuts.append((8 * col, 8 * (col + n) - 1, 8 * row))
    fl = compare(so, sp_, o, p, m, mem) + picture(m, model, o, p, c)
    if m.beam != beam:
        fl.append('beam: %d changes of the sprites on the window (text)' % (m.beam - beam))
    if m.nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored after a text')
    m.window = _window(p)
    c['texts over the window'] += 1
    return fl


def last_event(m, model, mem, R, c, turns=9):
    """The last scene: the inks of the whole screen run round, every figure's with them. The first turns of 400. -> failures"""
    mem = bytes(mem)
    o, so, p, sp_ = m.pair(mem, R)
    fl, speed = [], m.nm.nr.get(7, 0) & 3
    try:
        for n in range(1, turns + 1):
            if _run(so, (TURN + 3,)) is None or _run(sp_, (TURN + 3,)) is None:
                return fl + ['a turn of the last scene did not come back']
            m.run = n & 7
            fl += ['register %d after a turn: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
                   for i in CMP if so.registers[i] != sp_.registers[i]][:2]
            if m.model:
                fl += picture(m, model, o, p, c)
                c['turns of the last scene with figures'] += 1
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return fl + ['hook crashed: %s' % str(x)[:80]]
    fl += compare(so, sp_, o, p, m, mem)
    if m.nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored after a turn')
    c['last scenes'] += 1
    return fl


def wipe_event(m, mem, R, c):
    """The screen cleared at the end of play. -> failures"""
    mem = bytes(mem)
    o, so, p, sp_ = m.pair(mem, R)
    c['wipes with figures'] += m.shown() > 0
    try:
        if _run(so, (WIPE + 3,), R[12]) is None or _run(sp_, (WIPE + 3,), R[12]) is None:
            return ['the wipe did not go on']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    fl = compare(so, sp_, o, p, m, mem)
    if m.shown() or m.clip[0] <= m.clip[1]:
        fl.append('sprites left after the wipe')
    m.window, m.model, m.cuts, m.things, m.run = None, [], [], {}, 0
    c['wipes'] += 1
    return fl


def _lying(mem):
    """A thing or a star lies in the view."""
    get = mem.__getitem__
    for ix in (RECS + 4 * RECSIZE, RECS + 5 * RECSIZE):
        if mem[ix + 16]:
            x, y = noted(get, ix, 0)[4:]
            if VIEW[0] - 15 <= x <= VIEW[2] and VIEW[1] - 15 <= y <= VIEW[3]:
                return True
    return False


def verify(patch, rzx_path, stop=None, collect=0, progress=None, step=None, things=False):
    """Replay the RZX (the original); at the passes (every one up to 2,000 frames, then every `step`th; things: also every one with a thing in the view) and at every closing,
    opening, text over the window and wipe the original and the patched code from the same state. -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    st = {'frame': 0, 'm': None, 'model': None, 'wait': None, 'k': 0, 'live': False, 'seen': None, 'last': ('', 0, 0)}
    rows = [hwaddr.ATTR + 32 * y + 5 for y in range(1, 15)] + [scr(VIEW[0], y) for y in range(VIEW[1], VIEW[3] + 1)]
    spans = {DRAW: ('a pass', 6), TEXT: ('a text', 3), CLOSE: ('closing', 60), LAST: ('the last scene', 2000), WIPE: ('the wipe', 3)}
    step = step or 13                      # odd: the things' ink has four steps

    def fail(fl, pc):
        for f in fl:
            k = f.split(':')[0][:60]
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((st['frame'], '%04X' % pc, f[:200]))

    def on_frame_end(sim):
        st['frame'] += 1
        # between the events the sprites stand still, so the original's window must too: every writer there is an event
        if st['m'] is not None and st['live']:
            mem = sim.memory
            now = [bytes(mem[a:a + 23]) for a in rows]
            if st['seen'] is not None and now != st['seen']:
                name, at, long = st['last']
                c['frames in which the window changed'] += 1
                if st['frame'] - at > long:
                    fail(['the window changed %d frames after the last event (%s): a writer the hooks do not follow' % (st['frame'] - at, name)], 0)
            st['seen'] = now
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def last_pass():
        if st['wait']:
            R, mem = st['wait']
            st['wait'] = None
            fail(pass_event(st['m'], st['model'], mem, R, c), DRAW)

    def on_pc(pc, sim):
        R, mem = list(sim.registers), bytes(sim.memory[0:65536])
        if st['m'] is None:
            if not patch.hook_page_data:
                patch.prepare(mem.__getitem__)
            st['m'], st['model'] = Machine(patch), Model(patch, mem.__getitem__)
        m = st['m']
        if pc != TEXT or 1 <= (R[6] & 0x18 | R[7] >> 5) <= 14:
            st['last'] = (spans[pc][0], st['frame'], spans[pc][1] + 30 * (pc == DRAW and mem[CLOSED] != 0))
        st['live'], st['seen'] = (pc != WIPE) and (st['live'] or pc == DRAW), st['seen'] if st['live'] else None
        if pc == DRAW:
            c['views'] += 1
            st['k'] += 1
            st['wait'] = (R, mem)
            if collect and len(states) < collect and c['views'] % 60 == 50 and not mem[CLOSED]:
                states.append((R, mem))
            if st['frame'] < 2000 or st['k'] % step == 0 or mem[CLOSED] or things and _lying(mem):
                last_pass()
        elif pc == TEXT:
            if 1 <= (R[6] & 0x18 | R[7] >> 5) <= 14 and st['m'].shown() + (st['wait'] is not None):
                last_pass()
                fail(text_event(m, st['model'], mem, R, c), pc)
        elif pc == CLOSE:
            last_pass()
            fail(close_event(m, st['model'], mem, R, c), pc)
        elif pc == LAST:
            last_pass()
            fail(last_event(m, st['model'], mem, R, c), pc)
        else:
            last_pass()
            fail(wipe_event(m, mem, R, c), pc)

    n, err = rzx.trace(rzx_path, {DRAW, CLOSE, TEXT, LAST, WIPE}, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        c['replay desynchronised!'] += 1
        ex['replay desynchronised'].append(err[:80])
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls: what the recording shows seldom or never
# ---------------------------------------------------------------------------------------------

def scene(rnd, mem, k):
    """Random records round the view: every picture the game has, both ways round, over each other and over its edges."""
    w = lambda a, v: mem.__setitem__(slice(a, a + 2), bytes((v & 255, v >> 8 & 255)))          # noqa: E731
    o = _w(mem.__getitem__, S('local.view.origin')) - S('local.view.zero')
    vx, vy, figs = 8 * (o % 96), 8 * (o // 96), pictures()          # not-address: 96 cells in a row of the map
    things, ninjas, beasts = figs[:15], figs[15:36], figs[36:]
    for r in range(NREC):
        a = RECS + RECSIZE * r
        pool = ninjas if r == 0 else beasts[::2] if r < 4 else things[:11] + things[13:] if r < 6 else things[11:12]
        f = pool[(k * 3 + r + rnd.randrange(2)) % len(pool)]
        x = vx + rnd.randrange(-16, 184)
        y = vy + rnd.randrange(-16, 112)
        x, y = max(0, min(x, 700)), max(0, min(y, 330))
        if 4 <= r < 6 or r == 0:
            x, y = x & ~7, y & ~7
        w(a, x & ~1)
        w(a + 2, y)
        w(a + 6, f[2])
        w(a + 8, f[3])
        mem[a + 10] = rnd.randrange(4)
        mem[a + 11] = rnd.randrange(4)
        mem[a + 16] = 1 if r == 0 or rnd.random() < .75 else 0
    mem[S('local.moves')] = 0           # the ninja stands: his picture is the one named
    mem[INKSTEP] = rnd.randrange(4)


def _at(R, pc, sp, **k):
    q = list(R)
    q[24], q[12] = pc, sp
    for n, v in k.items():
        i = {'hl': 6, 'de': 4}.get(n)
        if i is None:
            q[int(n[1:])] = v
        else:
            q[i], q[i + 1] = v >> 8, v & 255
    return q


def _after(mem, R):
    """The original's memory after the pass."""
    from .simpool import machine
    o = bytearray(mem)
    s = machine(_rw(), o, list(R), 'x')
    s.set_tracer(_Ports())
    _run(s, (THINK,), R[12])
    return o


def unit_tests(patch, states, cases=12):
    """Random scenes at all speeds; texts over them; the picture closing over them and opening on others; the wipe."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + str(fl[0])[:170]] = 1
    if not states:
        return u
    rnd = random.Random(1986)
    c = collections.Counter()
    for k in range(cases):
        R0, mem0 = states[k % len(states)]
        if not patch.hook_page_data:
            patch.prepare(mem0.__getitem__)
        m, model, speed = Machine(patch), Model(patch, mem0.__getitem__), k & 3
        m.n = 3 * k
        m.nm.set_speed(speed)
        for again in range(2):          # the second scene must also take the first one's sprites off
            mem = bytearray(mem0)
            scene(rnd, mem, 2 * k + again)
            ok('random scenes, speed %d' % speed, pass_event(m, model, mem, R0, c, pace=speed == 0 and again))
        mem = _after(mem, R0)
        sp = R0[12] - 2
        mem[sp], mem[sp + 1] = DRAW & 255, DRAW >> 8
        if k % 3 != 1:
            for row, col, n in ((7, 5, 3), (9, 9, 14)):          # the message's own two rows
                hl = hwaddr.SCREEN + ((row & 0x18) << 8) + ((row & 7) << 5) + col + rnd.randrange(4)
                at = S('local.text.kwon')
                R = _at(R0, TEXT, sp, hl=hl, de=at)
                ok('texts over them, speed %d' % speed, text_event(m, model, mem, R, c))
                mem = _ran(mem, R, DRAW, sp + 2)
        if k % 3 != 2:
            ok('the picture closes over them, speed %d' % speed, close_event(m, model, mem, _at(R0, CLOSE, sp), c))
            mem = bytearray(mem0)
            scene(rnd, mem, 2 * k + 1)
            mem[CLOSED] = 255
            m.model, m.cuts, m.things = [], [], {}
            ok('and opens on others, speed %d' % speed, pass_event(m, model, mem, R0, c, pace=False))
            mem = _after(mem, R0)
        if k % 3 == 2:              # the inks run round over the scene, the texts of it gone with a new pass
            mem = bytearray(mem0)
            scene(rnd, mem, 2 * k + 1)
            pass_event(m, model, mem, R0, c, pace=False)
            mem = _after(mem, R0)
            ok('the last scene over them, speed %d' % speed, last_event(m, model, mem, _at(R0, LAST, sp), c))
        ok('the wipe, speed %d' % speed, wipe_event(m, mem, _at(R0, WIPE, sp), c))
    u['unit: most sprites shown'] = c['max sprites shown']
    for k in c:
        if k.startswith('shown: '):
            u['unit ' + k] = c[k]
    return u


def _ran(mem, R, back, sp):
    from .simpool import machine
    o = bytearray(mem)
    s = machine(_rw(), o, list(R), 'x')
    s.set_tracer(_Ports())
    _run(s, (back,), sp)
    o[sp - 2], o[sp - 1] = back & 255, back >> 8
    return o


NEGATIVES = {   # name: (block, symbol, offset, bytes)
    'no figure in the list': ('page', 'neg_list', 0, b'\x00\x00\x00'),
    'sprites not changed': ('page', 'neg_show', 0, b'\x00\x00\x00'),
    'changed while the beam is on the window': ('page', 'h_beam.neg', 1, b'\x01'),
    'the original\'s time not waited out': ('page', 'neg_time', 0, b'\xC9\x00\x00'),
    'a mirrored figure not mirrored': ('page', 'h_fig.neg2', 0, b'\xAF\x00'),
    'the picture of the pass before': ('page', 'h_fig.neg', 0, b'\x00\x00\x00'),
    'the things\' ink not followed': ('page', 'neg_ink', 0, b'\x00\x00\x00'),
    'the figures\' tiles left in the map': ('page', 'neg_floor', 0, b'\x00\x00\x00'),
    'the map not given back': ('page', 'h_post.neg', 0, b'\x00\x00\x00'),
    'figures over a closing picture': ('rom', 'neg_close', 0, b'\x00\x00\x00'),
    'figures over a closed picture': ('rom', 'neg_shut', 0, b'\x00\x00\x00'),
    'figures hidden while the picture opens': ('rom', 'neg_open', 0, b'\x00\x00\x00'),
    'figures over a text': ('rom', 'neg_text', 0, b'\x00\x00\x00'),
    'the inks of the last scene not followed': ('rom', 'neg_run', 0, b'\x00\x00\x00'),
    'sprites left after the wipe': ('page', 'neg_wipe', 0, b'\x00\x00\x00'),
    'R one off': ('rom', 'neg_r', 1, None),
    'bursts as their own negative': None,
    'outline drawn thick': None,
}


def _broken(patch, what):
    import copy
    q = Patch(prof=copy.deepcopy(patch.prof), colours=patch.cmap, outline=patch.outline)
    if what == 'bursts as their own negative':
        base = q.prepare

        def prepare(peek):
            base(peek)
            swap = bytes(int(''.join({'8': 'e', 'e': '8'}.get(d, d) for d in '%02x' % v), 16) for v in range(256))
            first = [n for n, f in enumerate(pictures()) if f[1] == 'burst'][0] * 512       # not-address: bytes a picture
            data = b''.join(q.pattern_banks[b] for b in PBANKS)
            data = data[:first] + data[first:first + 1024].translate(swap) + data[first + 1024:]
            q.pattern_banks = {b: data[i * RAM:(i + 1) * RAM] for i, b in enumerate(PBANKS)}
            q.extra_banks.update(q.pattern_banks)
            return q
        q.prepare = prepare
        return q
    if what == 'outline drawn thick':
        base = q.prepare

        def prepare(peek):
            base(peek)
            for b in PBANKS:
                q.pattern_banks[b] = bytes(v or OUTLINE * 0x11 for v in q.pattern_banks[b])
            q.extra_banks.update(q.pattern_banks)
            return q
        q.prepare = prepare
        return q
    block, sym, off, new = NEGATIVES[what]
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    b = bytearray(bytes.fromhex(h[block]))
    o = int(h['syms'][sym], 16) - (ROM_ORG if block == 'rom' else 0) + off
    new = bytes([b[o] + 1 & 127]) if new is None else new
    b[o:o + len(new)] = new
    h[block] = b.hex().upper()
    return Patch(prof=prof, colours=patch.cmap, outline=patch.outline)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=3)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures shown'] or not c['passes']:
        fails['no figure or pass reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        visiblecheck_report(c)
        outcome = {n: bool([k for k in unit_tests(q, states, 4) if k.endswith('FAIL!')]) for n, q in negative_patches(patch)}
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
    say('Verify    : %s  %d frames, %d views, %d of them run beside the build, %d closed, %d opened, %d texts over the window, %d wipes; '
        '%d figures (%d sprite pixels, %d picture pixels), max %d sprites -> %s' % (
            os.path.basename(r), c['frames'], c['views'], c['passes'], c['views closed'], c['views opened'], c['texts over the window'],
            c['wipes'], c['figures shown'], c['sprite pixels compared'], c['picture pixels compared'], c['max sprites shown'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
    n = c['copies timed']
    if n:
        say('            T a copy: original %d (48K memory waits), build %d, worst difference %d' % (
            c['T original'] // n, c['T patched'] // n, c['worst difference in T']))
    for k in sorted(c):
        if k.startswith(('shown: ', 'visible', 'colour cells', 'sprites set', 'copy ends', 'ink pixels', 'lying', 'turns', 'frames in')):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def visiblecheck_report(c):
    from . import visiblecheck
    visiblecheck.report(runchecks.RUN, 'the screen attribute of every cell under a sprite pixel and of every cell of a thing after '
                        'each copy, build against the colour of the tile under it (the map bytes the composer kept)',
                        c['visible colour cells checked'], c['visible colour cells holding a figure colour'],
                        c['colour cells of the original holding a figure colour'],
                        'no thing in the run: the other figures paint no colour cells')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : avenger (the map without figures for the length of the view copy; figures from the game\'s records as sprites)')
    ok, patch = build(z80, out, name, say)
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    toggles['Ninja bright red'] = {'logic': False, 'what': 'the ninja in bright red, easier to see on white floors; the axe man in '
                                                           'dark red', 'default': name + '_red.nex', 'loading': None, 'colours': {}}
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
