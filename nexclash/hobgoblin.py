"""Hobgoblin (Atlantis, 1991, 128K snapshot) - engine 'hobgoblin': the hero, creatures, shots, puffs and pick-ups as hardware
sprites. Facts and design: games/hobgoblin.md; hooks: asm/hobgoblin_hooks.asm; the game's places: docs/sites/hobgoblin.json
("register": true; no game address stands in this module).

The game builds each picture as a list of tiles, scenery first, then every live record of nine puts its figure's tiles over it
(whole cells, so each figure walks about in a black box), then the list is copied to the screen. The build turns the two
stores that put a figure's tile into the list into loads: the screen holds the scenery alone. The figures come from the same
nine records as sprites, changed together with the scenery below the window; the original's time is waited out. Every picture
is made here from the game's own tiles: ink in one fixed colour a kind, what the ink encloses black, a 1-pixel black outline
(up, down, left, right).

verify() replays the recording on the original; at every picture drawn, every step of a fade and every fade's end it runs the
original's code and the build's from the same state: registers (R included), memory and time; the sprites against the cells
the game itself put into its list; and the build's picture against the original's, pixel by pixel.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'hobgoblin'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x2800                # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12     # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
PATBANK = 13                    # the patterns' bank
NR_MMU1 = hwaddr.NR_MMU0 + 1
CODE_END, FTAB, FTAB_END, V_FREE, PAGE_LEN = 0x0A00, 0x1000, 0x1DFF, 0x1DFF, 0x1E00      # not-address: state page offsets
TAIL = S('start.tail')
MAX_TAIL = 0x100                # not-address: bytes kept for the start-up tail
VIEW = (16, 64, 239, 175)       # the window the game copies
BOX = (80, 88, 175, 119)        # the GAME OVER box
OFF, LIST_Y = 32, 48            # sprite x, y of the screen's corner; the screen line of the list's first row
NREC, RECSIZE, NPIC = 9, 23, 33
LINE, LINES = 228, 311          # not-address: T a line, lines a frame (128K)
MAXSPR = 48

SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # colours 0-15
BLACK = 8
HERO = 13                       # the hero's one colour: the bright cyan the game writes with his cells
OUTLINE = BLACK                 # the 1-pixel outline of every figure: change it here
PICKUP = 1                      # the pick-ups' ink in their own set of colours: the game's colour byte
NAMES = {**dict.fromkeys(range(1, 5), 'hero'), 5: 'dagger', 6: 'arrow', 7: 'axe', 8: 'bolt', 9: 'skeleton', 10: 'skeleton',
         11: 'rolling_skull', 12: 'rolling_skull', 13: 'archer', 14: 'archer', 15: 'helmet_man', 16: 'helmet_man', 17: 'rat',
         18: 'rat', 19: 'witch', 20: 'ghost', 21: 'ghost', 22: 'beast', 23: 'puff', 24: 'puff', 25: 'puff', 26: 'puff',
         **dict.fromkeys(range(27, 33), 'pickup')}
# the pictures the game really has moved by 4 pixels; for the others the moved table points at tiles of something else
MOVED = tuple(range(1, 5)) + (9, 10) + tuple(range(15, 22))
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'hobgoblin_colours.json')      # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/hobgoblin_colours.json', 'clear': False,
            'note': 'Hobgoblin colour map (docs/COLOURS.md): key = tile pixel byte (hex address, check = its value), bit = '
                    'pixel; a painted pixel of a figure takes the Spectrum colour given (1-15), the rest keep the kind\'s (keys outline, 1-15 or 0 none, and inside, 1-15: all figures): '
                    + ', '.join(sorted(set(NAMES.values())))}
scenery_map = scenerypaint.ula_map

CALLF, COPY, BACK, CEND = S('local.figures.call'), S('local.copy.call'), S('local.copy.back'), S('local.copy.end')
STORE, FADE, FADED = S('local.figure.store'), S('local.fade.step'), S('local.fade.copy')
BACKF = S('local.fade.back')
HIDE, REST, OVER = S('local.fade.end'), S('local.fade.rest'), S('local.over.call')
RECS, LIST0, LIST1 = S('local.records'), S('local.list.first'), S('local.list.end')
SITES = {COPY: ('e_copy', 0xCD), BACK: ('e_post', 0xCD), FADE: ('e_fade', 0xCD), HIDE: ('e_hide', 0xC3), OVER: ('e_box', 0xCD)}
LOADS = bytes((0xDD, 0x6E, 0, 0xDD, 0x66, 1))           # LD L,(IX+0) / LD H,(IX+1): as long as the two stores
INTERIORS = tuple(a + k for a in SITES for k in (1, 2)) + tuple(STORE + k for k in (1, 2, 4, 5))
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_hobgoblin(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: the game's tiles -> pixels -> sprite tiles
# ---------------------------------------------------------------------------------------------

def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def cells(peek, left, pic, moved):
    """[(column, row, tile page, tile code)] of a picture, as the game puts it into its list."""
    a = _w(peek, S('local.pictures.left' if left else 'local.pictures.right') + 2 * (pic + (NPIC if moved else 0)))
    w, h = peek(a), peek(a + 1)
    page = S('local.tiles.moved' if moved else 'local.tiles.pixels') >> 8
    return [(i % w, i // w, page, peek(a + 2 + i)) for i in range(w * h) if peek(a + 2 + i)]


def colour_of(attr):
    """The ink of a colour byte as a Spectrum colour 0-15 (no ink: black)."""
    return attr & 7 | (attr & 0x40) >> 3 if attr & 7 else BLACK


def raw(peek, cs, dx=0):
    """{(x, y): (pixel byte address, bit, colour)} of the ink of a list of cells."""
    out = {}
    for c, r, page, code in cs:
        col = colour_of(peek((page + 8 << 8) + code))
        for j in range(8):
            a = (page + j << 8) + code
            for b in range(8):
                if peek(a) >> (7 - b) & 1:
                    out[8 * c + b + dx, 8 * r + j] = (a, b, col)
    return out


def solid(ink):
    """(outline, inside): the pixels above, below, left and right of the ink, and what is left of the gaps the ink closes on
    all sides (a face, an eye). A gap that is open to the outside, however narrow its mouth, shows the scenery past that
    outline (between legs, between an archer and his bow); specks of it that touch ink at a corner are black."""
    ring = figoutline.outline(ink)
    x0, y0 = min(x for x, y in ink) - 1, min(y for x, y in ink) - 1
    x1, y1 = max(x for x, y in ink) + 1, max(y for x, y in ink) + 1
    out, todo = {(x0, y0)}, [(x0, y0)]
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q not in out and q not in ink:
                out.add(q)
                todo.append(q)
    shut = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - out - set(ink)
    ring &= out
    loose, todo = out - ring, []        # what shows the scenery; the parts the outline cuts off from the outside
    todo = [p for p in loose if p[0] in (x0, x1) or p[1] in (y0, y1)]
    loose -= set(todo)
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q in loose:
                loose.discard(q)
                todo.append(q)
    while loose:
        part, todo = set(), [loose.pop()]
        while todo:
            x, y = p = todo.pop()
            part.add(p)
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in loose:
                    loose.discard(q)
                    todo.append(q)
        if all(any((x + i, y + j) in ink for i in (-1, 1) for j in (-1, 1)) for x, y in part):
            shut |= part
    return ring, shut


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def figure_ink(peek, left, pic, moved):
    """The ink of a picture on its cell grid (raw()); a picture with no moved form is itself, 4 pixels to the right. A tile
    whose colour byte is 0 (the moved witch's hand, invisible in the original) takes the picture's own colour."""
    if moved and pic not in MOVED:
        ink = raw(peek, cells(peek, left, pic, False), 4)
    else:
        ink = raw(peek, cells(peek, left, pic, moved))
    seen = collections.Counter(v[2] for v in ink.values() if v[2] != BLACK)
    if not seen:
        return ink
    col = seen.most_common(1)[0][0]
    return {p: (a, b, col if c == BLACK else c) for p, (a, b, c) in ink.items()}


def figure_pixels(peek, left, pic, moved, cmap=None, outline=True):
    """{(x, y): palette index} of a picture: its ink in the kind's fixed colour, enclosed gaps black, a 1-pixel outline."""
    ink = figure_ink(peek, left, pic, moved)
    if not ink:
        return {}
    kind = NAMES.get(pic)
    ring, inside = solid(ink)
    out = dict.fromkeys(inside, (cmap or {}).get('inside') or BLACK)
    edge = (cmap or {}).get('outline', OUTLINE)     # 0: none
    if outline and edge:
        out.update(dict.fromkeys(ring, edge))
    for p, (a, bit, col) in ink.items():
        v = HERO if kind == 'hero' else PICKUP if kind == 'pickup' else col
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][bit]:
            v = e[2][bit]
            if kind == 'pickup' and v == PICKUP:
                v = 9                   # dark blue: that number is the game's own colour in the pick-ups' set
        out[p] = v
    return out


def tiles(pix):
    """Pixels -> [(dx, dy, {pixel in the 16 x 16 tile: value})]: rows of 16 lines from the top, 16-pixel tiles from each
    row's left."""
    out, left = [], dict(pix)
    while left:
        y0 = min(y for x, y in left)
        strip = {p for p in left if p[1] < y0 + 16}
        while strip:
            x0 = min(x for x, y in strip)
            mine = {p: left.pop(p) for p in strip if p[0] < x0 + 16}
            strip -= set(mine)
            out.append((x0, y0, {(x - x0, y - y0): v for (x, y), v in mine.items()}))
    return out


def pattern(tile):
    t = bytearray(128)
    for (x, y), v in tile.items():
        t[y * 8 + x // 2] |= v << (0 if x & 1 else 4)
    return bytes(t)


def all_figures():
    """[(left, picture, moved)] in the order of the hook's table."""
    return [(left, pic, moved) for left in (0, 1) for moved in (0, 1) for pic in range(NPIC)]


def _at0(pix):
    """A picture moved to its own corner: (left edge, right edge, sorted pixels)."""
    x0, x1 = min(x for x, y in pix), max(x for x, y in pix)
    return x0, x1, frozenset(((x - x0, y), v) for (x, y), v in pix.items())


def make_tables(peek, cmap=None, outline=True):
    """-> (the figure table for the state page, the patterns' 16K bank, the number of patterns). A picture that is another one
    moved uses its patterns, one that is another one mirrored uses them with the sprite's mirror bit."""
    figs = all_figures()
    ptr, body, have, pats, lists = bytearray(2 * len(figs)), bytearray(), {}, [], {}
    for n, f in enumerate(figs):
        lst, count = bytearray(), 0
        pix = figure_pixels(peek, *f, cmap, outline) if f[1] else {}
        if pix:
            x0, x1, key = _at0(pix)
            w = x1 - x0
            if key in have:
                base, m = have[key], 0
            else:
                mirror = frozenset(((w - x, y), v) for (x, y), v in key)
                if mirror in have:
                    base, m = have[mirror], 8
                else:
                    base, m = [], 0
                    for dx, dy, t in tiles(dict(key)):
                        base.append((dx, dy, len(pats)))
                        pats.append(pattern(t))
                    have[key] = base
            for dx, dy, i in base:
                x = w - dx - 15 if m else dx
                lst += bytes([x + x0 & 255, dy & 255, i, m | (0x10 if NAMES[f[1]] == 'pickup' else 0)])
            count = len(base)
        lst = bytes([count]) + bytes(lst)
        if lst not in lists:
            lists[lst] = FTAB + 2 * len(figs) + len(body)
            body += lst
        ptr[2 * n:2 * n + 2] = lists[lst].to_bytes(2, 'little')
    if FTAB + len(ptr) + len(body) > FTAB_END or len(pats) > 92:
        raise ValueError('figure tables too long: %d bytes, %d patterns' % (len(body), len(pats)))
    return bytes(ptr + body), b''.join(pats).ljust(RAM, b'\0'), len(pats)


def colour_identity(peek):
    h = hashlib.md5()
    for page in (S('local.tiles.pixels'), S('local.tiles.moved')):
        h.update(bytes(peek(page + i) for i in range(0x900)))       # not-address: eight pages of pixels, one of colours
    for a in (S('local.pictures.right'), S('local.pictures.left')):
        h.update(bytes(peek(a + i) for i in range(4 * NPIC)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'hobgoblin-tile-1: %04X tile pixel byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class _View:
    """What the sites table reads: a flat 64K memory with bank 0 paged in."""
    machine = '128K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)
        self.is128 = True


def flat_of(snap):
    return snap.banks[5] + snap.banks[2] + snap.banks[0]


class Patch:
    name = 'Hobgoblin figures -> hardware sprites (six bytes keep them out of the tile list; hooks at the copy and the fade)'

    def __init__(self, prof=None, colours=None, outline=True, hooks=True):
        self.hooks, self.outline = hooks, outline
        self.prof = prof or load_profile() if hooks else None
        h = self.prof['hooks'] if hooks else {}
        self.cmap = (load_colours() if colours is None else colours) if hooks else {}
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()} if hooks else {}
        self.rom_code = bytes.fromhex(h['rom']) if hooks else b''
        self.page_code = bytes.fromhex(h['page']) if hooks else b''
        self.stub_extra = bytes.fromhex(h['setup']) if hooks else b''
        self.setup_call = 0xD000 if hooks else None     # not-address: the loader stub's setup origin
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True
        self.tail_addr, self.max_tail = TAIL, MAX_TAIL
        self.altrom = (PAGE, RAM)
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page, self.altrom_low = bytes(page), (ALT_PAGE + 1, rom[:PAGE])
        self.slot1 = (ALT_PAGE, ROM_ORG + max(1, len(self.rom_code)))
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, op) in SITES.items()] if hooks else []
        if hooks:
            self.sites.append((STORE, None, LOADS))
        self.extra_banks, self.hook_page_data, self.patterns, self.npat = {}, b'', b'', 0

    def prepare(self, peek):
        """The state page and the patterns' bank from the game's pictures."""
        self.extra_banks = {ALT_BANK: self.page + self.altrom_low[1]}
        if not self.hooks:
            return self
        page = bytearray(PAGE_LEN)
        if len(self.page_code) > CODE_END:
            raise ValueError('state page code reaches the tables')
        page[:len(self.page_code)] = self.page_code
        tab, self.patterns, self.npat = make_tables(peek, self.cmap, self.outline)
        page[FTAB:FTAB + len(tab)] = tab
        page[V_FREE] = self.npat
        self.hook_page_data = bytes(page)
        self.extra_banks[PATBANK] = self.patterns
        return self

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('Hobgoblin patch expects the 128K snapshot with bank 0 paged in')
        ram = bytearray(flat_of(snap))
        v = _View(ram)
        bad = T.check(v)
        if bad:
            raise ValueError('not the Hobgoblin dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(v.memory.__getitem__)
        self.sites = [(a, bytes(ram[a - RAM:a - RAM + len(new)]), new) for a, _, new in self.sites]
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[i * RAM:(i + 1) * RAM]) for i in range(3))


def _nex_peek(nex):
    """The 64K view of a build's game (banks 5, 2, 0)."""
    from .recolour import banks
    have = banks(nex)
    mem = bytes(RAM) + have[5] + have[2] + have[0]
    return mem.__getitem__


nex_peek = _nex_peek


def recolour(nex, cmap):
    """A build's bytes with another colour map: the patterns' bank and the state page's figure table. -> (nex, info)."""
    from .recolour import banks, splice
    have = banks(nex)
    peek = _nex_peek(nex)
    p = Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    if have.get(ALT_BANK) != p.extra_banks[ALT_BANK]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    b, off = STATE // 2, (STATE & 1) * PAGE
    page = bytearray(have[b])
    page[off + FTAB:off + FTAB_END + 1] = p.hook_page_data[FTAB:FTAB_END + 1]
    out, changed = splice(nex, {PATBANK: p.patterns, b: bytes(page)})
    return out, {'banks changed': changed}


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is
    the snapshot's own (patched sites included) except the start-up tail's bytes."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]      # noqa: E731
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + MAX_TAIL]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def _convert(z80, path, patch, say, label):
    from . import z80tonex as zt
    zt.convert(z80, path, TAIL, True, quiet=True, patch=patch)
    bad = boot_check(path, z80, patch)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), Patch(hooks=False), say, 'Plain     ')
    patch = Patch()
    ok = _convert(z80, os.path.join(out, name + '_sprites.nex'), patch, say, 'Sprites   ') and ok
    ok = _convert(z80, os.path.join(out, name + '_nooutline.nex'), Patch(outline=False), say, 'No outline') and ok
    return ok, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM; state page at slot 0, patterns at slot 1 inside the hooks)
# ---------------------------------------------------------------------------------------------

class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


WAITING, FLAG = S('local.wait.loop'), S('local.wait.flag')
BUSY = tuple(range(VIEW[1], VIEW[3] + 1))       # beam lines of the window


def _run(sim, stop, sp=None, limit=3000000, seen=None):
    """To `stop` (with SP = sp). The game's wait for its interrupt ends at once: no interrupt runs here."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        pc = R[24]
        if pc == WAITING:
            mem[FLAG] = 0
        elif seen is not None and pc == STORE:
            seen.append((R[8] << 8 | R[9], R[6], R[7]))
        ops[mem[pc]]()
        n += 1
        if n > limit:
            return False
    return True


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
HEADS = (46, 50, 55, 60, 66, 72, 80, 89)        # beam lines at the CALL before the copy's (measured; games/hobgoblin.md)


class Machine:
    """The patched Next beside the original: its registers and sprites (nm), clip window, colours, state page, alt ROM."""

    def __init__(self, patch):
        from .hooklib import NextModel
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.alt = bytearray(patch.altrom_low[1] + patch.page)
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        self.state = bytearray(PAGE)
        self.state[:PAGE_LEN] = patch.hook_page_data
        self.clip, self.clip_i = [0, 255, 0, 191], 0
        self.pal, self.pal_i = {}, 0
        self.beam, self.n, self.pick = 0, 0, 0        # beam: what is on show changed while the beam is on the window
        self.late = 0
        self.window = None              # the build's own window: (pixels and colours) after its last copy
        self.shown_cells, self.model, self.boxed = [], [], False
        stub = bytearray(65536)
        stub[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra          # not-address: the setup origin
        stub[STUB_SP], stub[STUB_SP + 1] = 0xFE, 0xFF
        nm = self.nm = NextModel(Simulator(bytearray(65536), {}), speed=0, t_line=LINE, lines=LINES)
        nm.nr[hwaddr.NR_MMU0] = nm.nr[NR_MMU1] = 0xFF
        stub[:RAM] = self.alt
        sim = Simulator(stub, {'SP': STUB_SP, 'PC': 0xD000})                    # not-address: the setup origin
        self.bind(sim, stub)
        if not _run(sim, STUB_SP + 0xE, None, 200000):      # not-address: the return word above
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
            at = (val - PATBANK * 2) * PAGE
            self.mem[PAGE:RAM] = self.alt[PAGE:] if val == 0xFF else self.patch.patterns[at:at + PAGE]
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


# ---------------------------------------------------------------------------------------------
# truth: the cells the game puts into its list, the original's screen; and the model: the pictures of the live records
# ---------------------------------------------------------------------------------------------

def scr(x, y):
    return hwaddr.SCREEN + ((y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5) + (x >> 3)


def pixel(mem, x, y):
    """(ink?, colour byte) of a screen pixel."""
    a = mem[hwaddr.ATTR + (y >> 3) * 32 + (x >> 3)]
    on = mem[scr(x, y)] >> (7 - (x & 7)) & 1
    c = a & 7 if on else a >> 3 & 7
    return on, SPECTRUM[(c | (a & 0x40) >> 3) if c else 0]


def list_cell(ix):
    """(column, row on the screen) of a place in the tile list."""
    return (ix - LIST0 >> 1) & 31, LIST_Y // 8 + (ix - LIST0 >> 6)


def in_view(p):
    return VIEW[0] <= p[0] <= VIEW[2] and VIEW[1] <= p[1] <= VIEW[3]


class Model:
    """The pictures the records ask for, drawn by the engine (cached)."""

    def __init__(self, patch, peek):
        self.patch, self.peek, self.have = patch, peek, {}

    def fig(self, key):
        if key not in self.have:
            self.have[key] = figure_pixels(self.peek, *key, self.patch.cmap, self.patch.outline)
        return self.have[key]

    def layer(self, get):
        """[(picture, {(x, y): palette index})] of the live records, back to front."""
        out = []
        for i in range(NREC):
            r = RECS + RECSIZE * i
            pic = get(r + 6)
            if get(r) & 0x80 and 0 < pic < NPIC and get(r + 2) < 128:
                x, y = get(r + 1) & 0xF8, (get(r + 2) & 0xF8) + LIST_Y
                off = 16 if NAMES[pic] == 'pickup' else 0
                out.append((pic, {(x + a, y + b): v + off for (a, b), v in
                                  self.fig((get(r) >> 3 & 1, pic, get(r + 1) >> 2 & 1)).items() if in_view((x + a, y + b))}))
        return out


def pal_byte(index, limit, pick):
    """The colour a sprite pixel must have: no ink above `limit`; 17 = the pick-ups' own (the game's colour byte)."""
    c = colour_of(pick) if index == 16 + PICKUP else index & 15
    ink = min(c & 7, limit)
    return SPECTRUM[ink | c & 8] if ink else 0


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def compare(so, sp_, o, p, m, mem, c, own=(), regs=CMP):
    """Registers, memory, pages and speed after an event. own: address ranges that differ by design."""
    fl = ['register %d: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
          for i in regs if so.registers[i] != sp_.registers[i]]
    if o[:RAM] != mem[:RAM] or p[:RAM] != m.alt:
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
            if o[ad] != q[ad] and not _dead(ad, top) and not any(lo <= ad < hi for lo, hi in own):
                fl.append('memory: %04X original %02X, patched %02X' % (ad, o[ad], q[ad]))
                break
    for y in range(192):        # outside the window the screens are equal
        for x in range(0, 256, 8):
            if not in_view((x, y)):
                a, b = scr(x, y), hwaddr.ATTR + (y >> 3) * 32 + (x >> 3)
                if o[a] != p[a] or o[b] != p[b]:
                    fl.append('screen outside the window at %d,%d' % (x, y))
                    return fl
    return fl


FADEBUF = (hwaddr.ATTR + hwaddr.ATTR_SIZE, hwaddr.ATTR + 3 * hwaddr.ATTR_SIZE)      # the fade's two copies of the colours


def picture(m, o, p, c, limit, pick, box=False):
    """The build's picture against the original's, every pixel of the window. m.shown_cells: the cells the game put figures
    into; m.model: the layer the records ask for."""
    fl, got = [], m.sprites()
    want = {}
    for pic, px in m.model:
        want.update(px)
    if box:
        want = {q: v for q, v in want.items() if not (BOX[0] <= q[0] <= BOX[2] and BOX[1] <= q[1] <= BOX[3])}
    c['sprite pixels compared'] += len(want)
    c['max sprites shown'] = max(c['max sprites shown'], m.shown())
    if {q: v[0] for q, v in got.items()} != want:
        a, b = {(q, v[0]) for q, v in got.items()}, set(want.items())
        fl.append('sprites: %d pixels shown, %d expected; first extra %s missing %s' % (len(got), len(want), sorted(a - b)[:3], sorted(b - a)[:3]))
    wrong = sorted({v[0] for v in got.values() if v[1] != pal_byte(v[0], limit, pick)})
    if wrong:
        fl.append('sprite colours: %s differ' % wrong[:6])
    if m.clip != [VIEW[0], VIEW[2], VIEW[1], VIEW[3]]:
        fl.append('clip window differs')
    fig = {}
    for n, (cell, page, code, attr) in enumerate(m.shown_cells):
        fig[cell] = attr
    black = (0,)
    paint = getattr(m, 'painted', False)    # with a paint map a figure's colours are the map's, not the original's
    hero = {q for pic, px in m.model if paint or NAMES[pic] == 'hero' for q, v in px.items() if paint or v & 15 != BLACK}
    bad, held = collections.Counter(), 0
    for cy in range(VIEW[1] >> 3, (VIEW[3] >> 3) + 1):
        for cx in range(VIEW[0] >> 3, (VIEW[2] >> 3) + 1):
            f = (cx, cy) in fig
            if box and BOX[0] >> 3 <= cx <= BOX[2] >> 3 and BOX[1] >> 3 <= cy <= BOX[3] >> 3:
                f = False
            at = hwaddr.ATTR + cy * 32 + cx
            if f:
                c['visible colour cells checked'] += 1
                c['colour cells of the original holding a figure colour'] += 1
                held += p[at] == o[at] and all(p[scr(cx * 8, cy * 8 + j)] == o[scr(cx * 8, cy * 8 + j)] for j in range(8)) \
                    and any(o[scr(cx * 8, cy * 8 + j)] for j in range(8))
            elif o[at] != p[at]:
                bad['a cell with no figure in it has another colour'] += 1
            for y in range(cy * 8, cy * 8 + 8):
                for x in range(cx * 8, cx * 8 + 8):
                    s = got.get((x, y))
                    on, col = pixel(o, x, y)
                    if s is None:
                        if f:
                            if on and col not in black:
                                bad['ink of a figure is missing'] += 1
                            else:
                                c['black of a figure\'s cell that shows the scenery'] += 1
                        elif col != pixel(p, x, y)[1]:
                            bad['scenery differs'] += 1
                    elif not f:
                        if s[1] == 0:
                            c['outline pixels past the figure\'s cells'] += 1
                        elif col != s[1] and (x, y) not in hero:
                            bad['a figure\'s ink where the original shows none'] += 1
                    elif on and col not in black:
                        c['ink pixels compared'] += 1
                        if s[1] != col and (x, y) not in hero:
                            if s[1] == 0 and limit:
                                c['ink under the outline of a figure in front'] += 1
                            else:
                                c['ink of another figure in front'] += 1
    c['visible colour cells holding a figure colour'] += held
    if held:
        fl.append('a figure\'s cell stays on the screen')
    for k, v in bad.items():
        fl.append('picture: %s (%d)' % (k, v))
    return fl


def _window(mem):
    """The window's bytes on the screen: [(address, value)]."""
    out = []
    for cy in range(VIEW[1] >> 3, (VIEW[3] >> 3) + 1):
        a = hwaddr.ATTR + cy * 32 + (VIEW[0] >> 3)
        w = (VIEW[2] - VIEW[0] + 1) >> 3
        out.append((a, bytes(mem[a:a + w])))
        for j in range(8):
            a = scr(VIEW[0], cy * 8 + j)
            out.append((a, bytes(mem[a:a + w])))
    return out


def _paged(mem):
    """The 64K as SkoolKit's paged 128K memory: its simulator then waits for contended memory as a 128K does."""
    from skoolkit.pagingtracer import Memory
    banks = [bytearray(RAM) for _ in range(8)]
    banks[5][:], banks[2][:], banks[0][:] = mem[RAM:2 * RAM], mem[2 * RAM:3 * RAM], mem[3 * RAM:]
    q = Memory(banks, 0x10)
    q.memory[0] = bytearray(mem[:RAM])
    return q


def original_time(mem, R, line):
    """T from the copy's CALL to the CALL after it, on a 128K with its memory waits, from this beam line."""
    from skoolkit.cmiosimulator import CMIOSimulator
    s = CMIOSimulator(_paged(mem), {'PC': COPY, 'SP': R[12]})
    r = s.registers
    for i in list(range(24)):
        r[i] = R[i]
    r[25] = (line + 63) * LINE          # not-address: lines before the first of the picture on a 128K
    s.set_tracer(_NoPorts())
    t0, m = r[25], s.memory
    while r[24] != BACK:
        s.opcodes[m[r[24]]]()
    return r[25] - t0


def picture_event(m, model, mem, R, c, pace=None):
    """One picture, original and build, from the CALL that puts the figures into the list to the end of the copy and the
    animated tiles. -> failures; the patched machine m carries on."""
    from .simpool import machine
    fl, mem, R = [], bytes(mem), list(R)
    head = HEADS[m.n % len(HEADS)]
    m.n += 1
    pace = m.n % 8 == 1 if pace is None else pace
    o, seen = bytearray(mem), []
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    p = bytearray(mem)
    p[:RAM] = m.alt
    for a, v in m.psite.items():
        p[a] = v
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_, p)
    m.at_line(head)
    nm = m.nm
    speed, beam = nm.nr.get(7, 0) & 3, m.beam
    sp = R[12]
    pick = m.pick = mem[S('local.pickup.colour')]
    m.model, m.painted = model.layer(mem.__getitem__), bool(model.patch.cmap)
    try:
        if not _run(so, COPY, sp, seen=seen) or not _run(sp_, COPY, sp):
            return ['the list was not made']
        if o[LIST0:LIST1] != mem[LIST0:LIST1]:
            c['pictures with a figure'] += 1
        if p[LIST0:LIST1] != mem[LIST0:LIST1]:
            fl.append('the build\'s list holds a figure')
        rc, oc = list(so.registers), bytes(o) if pace else b''
        t0, l0 = nm.now(), nm.line()
        if not _run(sp_, S('copier.entry'), sp - 2):
            return ['hook did not reach the copy']
        t1, l1 = nm.now(), nm.line()
        if not _run(so, S('copier.entry'), sp - 2):
            return ['original did not reach the copy']
        fl += ['register %d at the copy: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
               for i in CMP if so.registers[i] != sp_.registers[i] and i not in (6, 7, 26)]       # HL: both loops drop it
        if not _run(so, BACK, sp) or not _run(sp_, BACK, sp):
            return ['the copy did not return']
        t2 = nm.now()
        if not _run(so, S('local.animate.entry'), sp - 2) or not _run(sp_, S('local.animate.entry'), sp - 2):
            return ['hook or original did not reach the animated tiles']
        t3 = nm.now()
        _cells(m, seen, mem)
        m.boxed = False
        fl += picture(m, o, p, c, 7, pick)
        if not _run(so, CEND, sp) or not _run(sp_, CEND, sp):
            return ['hook or original did not reach the end']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    fl += compare(so, sp_, o, p, m, mem, c, [(LIST0, LIST1)])
    m.window = _window(p)
    c['pictures'] += 1
    c['figures shown'] += len(m.model)
    for pic, px in m.model:
        c['shown: ' + NAMES[pic]] += 1
    c['sprites set at the latest, lines after the window'] = max(c['sprites set at the latest, lines after the window'], m.late)
    if m.beam != beam:
        fl.append('beam: %d changes of the sprites on the window' % (m.beam - beam))
    span = (t2 - t1) / LINE
    begin = l1 if l1 > VIEW[3] else l1 + LINES
    c['copy ends at the latest, lines after the frame\'s start'] = max(c['copy ends at the latest, lines after the frame\'s start'], int(begin + span) - LINES)
    if begin + span > LINES + VIEW[1]:
        fl.append('beam: the copy runs into the window, from line %d, %d lines' % (l1, span))
    if nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if pace and speed == 0:
        to = original_time(oc, rc, l0)
        c['copies timed'] += 1
        c['T original'] += to
        c['T patched'] += int(t3 - t0)
        c['worst difference in T'] = max(c['worst difference in T'], int(abs(t3 - t0 - to)))
        if abs(t3 - t0 - to) > 4 * LINE:
            fl.append('time: original %d T, build %d T from line %d' % (to, t3 - t0, l0))
    return fl


def _cells(m, seen, mem):
    """The cells the game's own stores put a figure into: m.shown_cells."""
    m.shown_cells = [(list_cell(ix), h, l, mem[((h + 8) << 8) + l]) for ix, h, l in seen]
    return None


def _own_screen(m, p):
    """The build's own window (scenery alone) in place of the original's."""
    for a, b in m.window or ():
        p[a:a + len(b)] = b


def clear_event(m, mem, R, c):
    """The window faded out and cleared, 0xA143 to its return, original and build; the build from its own window. At every step
    the pictures are compared. -> failures"""
    from .simpool import machine
    fl, mem = [], bytes(mem)
    top, back = (R[12] + 2) & 0xFFFF, _w(mem.__getitem__, R[12])
    o, p = bytearray(mem), bytearray(mem)
    p[:RAM] = m.alt
    _own_screen(m, p)
    for a, v in m.psite.items():
        p[a] = v
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_, p)
    beam, speed, had = m.beam, m.nm.nr.get(7, 0) & 3, m.shown()
    pick, limit = m.pick, 6
    # the fade takes a jump more or less for each colour it finds, so R goes with the picture: scenery here, figures there
    regs = [i for i in CMP if i != 15 or not had]
    try:
        while True:
            if not _run(so, FADED) or not _run(sp_, FADED):
                return ['a fade step did not come back']
            step = so.registers[19]             # C'
            fl += ['register %d at a fade step: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
                   for i in regs if so.registers[i] != sp_.registers[i] and i not in (12, 13, 26)][:3]    # the copy is called by the hook
            if not _run(so, BACKF) or not _run(sp_, BACKF):
                return ['a fade step did not end']
            fl += ['register %d after a fade step: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
                   for i in regs if so.registers[i] != sp_.registers[i]][:3]
            limit = step - 1
            if had:
                c['fade steps with figures'] += 1
                fl += picture(m, o, p, c, limit, pick, m.boxed)
            if step == 1:
                break
            m.at_line(-60)
        if not _run(so, HIDE) or not _run(sp_, HIDE):
            return ['the fade did not end']
        if not _run(so, REST) or not _run(sp_, REST):
            return ['the wait after the fade did not end']
        if m.shown():
            fl.append('%d sprites left after the fade' % m.shown())
        if not _run(so, back, top) or not _run(sp_, back, top):
            return ['the window was not cleared']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return fl + ['hook crashed: %s' % str(x)[:80]]
    m.beam = beam if not m.beam - beam else m.beam
    fl += compare(so, sp_, o, p, m, mem, c, [FADEBUF], regs)
    if had and any(m.pal.get(i) != SPECTRUM[i] for i in range(1, 16)):
        fl.append('sprite colours not given back after the fade')
    for cy in range(VIEW[1] >> 3, (VIEW[3] >> 3) + 1):
        for x in range(VIEW[0], VIEW[2], 8):
            if any(o[scr(x, cy * 8 + j)] != p[scr(x, cy * 8 + j)] for j in range(8)):
                fl.append('the cleared window differs')
                break
    if m.nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored after the fade')
    m.window, m.model, m.shown_cells, m.boxed = None, [], [], False
    c['fades'] += 1
    c['fades with figures'] += had > 0
    return fl


def box_event(m, mem, R, c):
    """GAME OVER over the still picture: the CALL that prints it, original and build. Its time is not the original's (it waits
    for the gap below the window) and R goes with it; everything else is."""
    from .simpool import machine
    mem = bytes(mem)
    o, p = bytearray(mem), bytearray(mem)
    p[:RAM] = m.alt
    _own_screen(m, p)
    for a, v in m.psite.items():
        p[a] = v
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_, p)
    m.at_line(100 + 37 * (m.n % 5))
    beam, speed = m.beam, m.nm.nr.get(7, 0) & 3
    try:
        if not _run(so, OVER + 3, R[12]) or not _run(sp_, OVER + 3, R[12]):
            return ['the box did not come back']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    fl = compare(so, sp_, o, p, m, mem, c, regs=[i for i in CMP if i != 15])
    m.boxed = True
    fl += picture(m, o, p, c, 7, m.pick, True)
    if m.beam != beam:
        fl.append('beam: %d changes of the sprites on the window (box)' % (m.beam - beam))
    if m.nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored after the box')
    if m.nm.c['upload into a shown pattern!']:
        fl.append('upload into a shown pattern')
    m.window = _window(p)
    c['boxes'] += 1
    return fl


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every picture and every fade the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    st = {'frame': 0, 'm': None, 'model': None}
    clear = S('local.window.clear')

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        R, mem = list(sim.registers), flat64(sim.memory)
        if st['m'] is None:
            if not patch.hook_page_data:
                patch.prepare(mem.__getitem__)
            st['m'], st['model'] = Machine(patch), Model(patch, bytes(mem).__getitem__)
        m = st['m']
        if pc == CALLF:
            if collect and len(states) < collect and c['pictures'] % 40 == 7:
                states.append((R, bytes(mem)))
            fl = picture_event(m, st['model'], mem, R, c)
        else:
            fl = clear_event(m, mem, R, c)
        for f in fl:
            fail(f.split(':')[0][:60], ('%04X' % pc, f[:200]))

    n, err = rzx.trace(rzx_path, {CALLF, clear}, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls: what the recording does not reach
# ---------------------------------------------------------------------------------------------

def scene(rnd, mem, k):
    """Random records: every picture the game has, facing both ways, in every place it can be drawn."""
    pics = [p for p in range(1, NPIC)]
    for i in range(NREC):
        r = RECS + RECSIZE * i
        pic = rnd.randrange(1, 5) if i == 0 else pics[(k * (NREC - 1) + i - 1) % len(pics)]
        left = rnd.randrange(2)
        x = rnd.randrange(2, 58) * 4 if pic in MOVED else rnd.randrange(1, 29) * 8
        mem[r] = (0x80 if i == 0 or rnd.random() < .8 else 0) | left << 3 | 7
        mem[r + 1], mem[r + 2], mem[r + 6] = x & 255, rnd.randrange(8, 104), pic
    mem[S('local.pickup.colour')] = 0x40 | rnd.randrange(8)
    if k % 3 == 0:              # figures that meet the box
        for i in (0, 1, 2):
            r = RECS + RECSIZE * i
            mem[r], mem[r + 1], mem[r + 2] = mem[r] | 0x80, rnd.randrange(8, 23) * 8, rnd.randrange(24, 72)


def _at(R, pc, sp):
    q = list(R)
    q[24], q[12] = pc, sp
    return q


def unit_tests(patch, states, cases=24):
    """Random scenes of every picture at all speeds; the fade over them; GAME OVER over them, then the fade; the start of the
    game's own code for each comes from the game."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + str(fl[0])[:170]] = 1
    if not states:
        return u
    R0, mem0 = states[0]
    if not patch.hook_page_data:
        patch.prepare(mem0.__getitem__)
    rnd = random.Random(1991)
    c = collections.Counter()
    clear, boxlist = S('local.window.clear'), S('local.over.text')
    for k in range(cases):
        m, model, speed = Machine(patch), Model(patch, mem0.__getitem__), k & 3
        m.n = k
        m.nm.set_speed(speed)
        for again in range(2):          # the second picture must also take the first one's sprites off
            mem = bytearray(mem0)
            scene(rnd, mem, 2 * k + again)
            ok('random scenes, speed %d' % speed, picture_event(m, model, mem, R0, c, pace=speed == 0 and again))
        so = _screen_after(mem, R0)
        if k % 8 > 3:
            R = _at(R0, OVER, R0[12])
            R[8], R[9] = boxlist >> 8, boxlist & 255
            ok('GAME OVER over them, speed %d' % speed, box_event(m, so, R, c))
            so = _printed(so, R)
        sp = R0[12] - 2
        so[sp], so[sp + 1] = CEND & 255, CEND >> 8
        R = _at(R0, clear, sp)
        R[0] = 1
        ok('the fade over them, speed %d' % speed, clear_event(m, so, R, c))
    u['unit: most sprites shown'] = c['max sprites shown']
    for k in c:
        if k.startswith('shown: '):
            u['unit ' + k] = c[k]
    return u


def _screen_after(mem, R):
    """The original's memory after the picture."""
    from .simpool import machine
    o = bytearray(mem)
    s = machine(_rw(), o, list(R), 'x')
    s.set_tracer(_NoPorts())
    _run(s, CEND, R[12])
    return o


def _printed(mem, R):
    from .simpool import machine
    o = bytearray(mem)
    s = machine(_rw(), o, list(R), 'x')
    s.set_tracer(_NoPorts())
    _run(s, OVER + 3, R[12])
    return o


NEGATIVES = {   # name: (block, symbol, offset, bytes)
    'no figure in the list': ('page', 'neg_list', 0, b'\x00\x00\x00'),
    'sprites not changed': ('page', 'neg_show', 0, b'\x00\x00\x00'),
    'changed while the beam is on the window': ('page', 'neg_beam', 1, b'\x01'),
    'the original\'s time not waited out': ('page', 'neg_time', 0, b'\xC9\x00\x00'),
    'a figure facing left drawn facing right': ('page', 'h_rec.neg', 0, b'\x00\x00'),
    'the pick-ups\' colour not followed': ('page', 'neg_pick', 3, b'\x00\x00\x00'),
    'sprites not faded': ('page', 'neg_fade', 0, b'\xC9\x00'),
    'sprites left after the fade': ('page', 'neg_hide', 0, b'\x00\x00\x00'),
    'GAME OVER behind the figures': ('rom', 'neg_box', 0, b'\x00\x00\x00'),
    'R one off': ('rom', 'neg_r', 1, None),
    'figures left in the tile list': None,
    'outline drawn thick': None,
}


def _broken(patch, what):
    import copy
    q = Patch(prof=copy.deepcopy(patch.prof), colours=patch.cmap, outline=patch.outline)
    if what == 'figures left in the tile list':
        q.sites = [s for s in q.sites if s[0] != STORE]
        return q
    if what == 'outline drawn thick':
        base = q.prepare

        def prepare(peek):
            base(peek)
            q.patterns = bytes(b or OUTLINE * 0x11 for b in q.patterns[:q.npat * 128]) + q.patterns[q.npat * 128:]
            q.extra_banks[PATBANK] = q.patterns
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

NEG_FRAMES = 700                # the first pictures of play lie in it


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures shown'] or not c['pictures']:
        fails['no figure or picture reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        visiblecheck_report(c)
        outcome = {}
        for nname, q in negative_patches(patch):
            uq = unit_tests(q, states, 6)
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
    say('Verify    : %s  %d frames, %d pictures, %d fades (%d with figures), %d figures (%d sprite pixels, %d ink pixels of the '
        'original), max %d sprites -> %s' % (
            os.path.basename(r), c['frames'], c['pictures'], c['fades'], c['fades with figures'], c['figures shown'],
            c['sprite pixels compared'], c['ink pixels compared'], c['max sprites shown'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    n = c['copies timed']
    if n:
        say('            T a copy: original %d (128K memory waits), build %d, worst difference %d' % (
            c['T original'] // n, c['T patched'] // n, c['worst difference in T']))
    for k in sorted(c):
        if k.startswith(('shown: ', 'visible', 'outline', 'ink ', 'black', 'colour cells', 'sprites set', 'copy ends')):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def visiblecheck_report(c):
    from . import visiblecheck
    visiblecheck.report(runchecks.RUN, 'the screen attribute and pixels of every cell the game put a figure into, after each '
                        'picture, build against original',
                        c['visible colour cells checked'], c['visible colour cells holding a figure colour'],
                        c['colour cells of the original holding a figure colour'], 'no figure in the run')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : hobgoblin (figures read from the game\'s nine records at the copy of its tile list, shown as sprites)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
