"""Turbo the Tortoise (Hi-Tec, 1992, 128K snapshot) - engine 'turbo_the_tortoise': the hero, enemies, lifts, boxes and things as
hardware sprites. Facts and design: games/turbo_the_tortoise.md; hooks: asm/turbo_the_tortoise_hooks.asm; the game's places:
docs/sites/turbo_the_tortoise.json ("register": true; no game address stands in this module).

The game draws the scenery anew into a buffer on every pass, plots the figures of a table of 16 records over it and copies the
buffer to the screen right after an interrupt, ahead of the beam. The build notes each plot in place of doing it: buffer and screen
hold the scenery alone, the figures come as sprites that change in the border before the same copy, and the plots' time is waited out.
The patterns are made here from the game's own pictures (the level data is unpacked by the game's own routine): entry 1 the
drawing's black, 2 the body in one fixed colour a kind, 3 a 1-pixel outline outside the drawing in the body's colour (on by
default; the menu option or a paint file takes it off). Every picture has the room for it; entries 4 to 15 of each colour set are free for paint files.

verify() replays the recording on the original; at every pass it runs the original's code and the build's from the same state:
registers, memory, screen and time; the sprites against the game's own plot of the same figures, pixel by pixel.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'turbo_the_tortoise'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x2800                # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12     # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
PATBANKS = (13, 14, 15, 16, 17)         # the patterns, ten 8K pages; the colours at the end of the last
PATPG, PATPAGES, PALOFF = 26, 10, 0x1F00        # not-address
NR_MMU1 = hwaddr.NR_MMU0 + 1
CODE_END, BUCKETS, TABLES, PAGE_LEN, V_NOTE, NOTES = 0x0BC0, 0x0D00, 0x0F00, 0x1E00, 0x0BCA, 0x0C10      # not-address: state page
TAIL = S('start.tail')
MAX_TAIL = S('local.plotter.var') - TAIL
VIEW = (24, 64, 231, 191)       # the window the game copies
OFF = 32                        # sprite x, y of the screen's corner
LINE, LINES = 228, 311          # not-address: T a line, lines a frame (128K)
MAXSPR, HALF = 48, 64
CLEAR, INK, BODY, RING, FREE = 0, 1, 2, 3, 4            # pattern values; from FREE on: a paint file's
ZONES = (1, 2, 3)

BLACK = 0
SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # colours 0-15
# the colour sets: a name, its RGB (RRRGGGBB): colours the original shows, one fixed colour a kind (two sets may hold one colour)
SETS = [('dark white', 0xB6), ('green', 0x1C), ('red 2', 0xE0), ('red', 0xE0), ('magenta 2', 0xE7), ('dark cyan', 0x16), ('magenta', 0xE7),
        ('cyan', 0x1F), ('yellow 2', 0xFC), ('white', 0xFF), ('dark yellow', 0xB4), ('green 2', 0x1C), ('dark cyan 2', 0x16), ('dark white 2', 0xB6),
        ('dark yellow 2', 0xB4), ('yellow', 0xFC)]
COLOUR = {'player': 'dark white', 'points': 'white', 'sparkle': 'yellow', 'box': 'yellow 2', 'flag': 'red', 'burst': 'yellow',
          'object': 'red', 'bubble': 'red', 'boss_shot': 'red 2', 'snowball': 'cyan', 'frog': 'green', 'beast': 'magenta',
          'lift': 'dark white 2', 'boulder_small': 'red 2', 'caveman': 'dark yellow', 'tortoise_foe': 'magenta 2', 'lava_beast': 'red',
          'flyer': 'magenta', 'egg': 'dark yellow 2', 'small_bird': 'red 2', 'ice_mole': 'dark cyan', 'snowman': 'cyan', 'icicle': 'cyan',
          'squirrel': 'magenta', 'dart': 'red', 'spark': 'white', 'part': 'dark white 2', 'big_bird': 'magenta', 'knight': 'dark cyan',
          'mallet': 'dark white 2', 'sphinx': 'red 2', 'digger': 'cyan', 'cobra': 'dark cyan 2', 'spike': 'red', 'dagger': 'red', 'crate': 'dark yellow',
          'beetle': 'red', 'flask': 'magenta', 'barrel': 'dark yellow', 'spider': 'red', 'bat': 'magenta', 'witch': 'dark cyan', 'rat': 'dark yellow',
          'ghost': 'cyan', 'skull': 'white', 'candle': 'red 2', 'balloon': 'magenta 2', 'hammer_man': 'dark cyan', 'last_boss': 'dark yellow 2',
          'robot': 'magenta', 'bolt': 'yellow', 'drone': 'red', 'shot': 'red 2', 'puff': 'white', 'post': 'dark white 2', 'drip': 'green 2',
          'splash': 'green 2', 'dog': 'dark yellow', 'wheel': 'dark cyan 2', 'bird': 'magenta', 'punk': 'magenta 2', 'policeman': 'dark cyan'}
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'turbo_the_tortoise_colours.json')      # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/turbo_the_tortoise_colours.json', 'clear': False,
            'note': 'Turbo the Tortoise colour map (docs/COLOURS.md): key = level pair (0 the pictures of every level) and address of a '
                    'picture\'s pixel byte, five hex digits, [byte, "", 8 colours]: 1-15 a Spectrum colour, 256 + RRRGGGBB any '
                    'other, 0 as it is; key kind:NAME = {"body": c, "line": c, "outline": c, 0 for none}. At most 12 more colours '
                    'a colour set (kinds of one colour share a set). Kinds: ' + ', '.join(sorted(COLOUR))}
RECOLOUR['roles'] = dict(banks=PATBANKS, body=INK, inside=BODY, outline=RING,        # figpaint: any figure can be painted
                            count=((PATPAGES - 1) * PAGE + PALOFF) // 128)     # the colours follow the patterns
scenery_map = scenerypaint.ula_map

LOOP, CLEAN, BEHIND, COPYC = S('main.loop'), S('local.clean.view'), S('local.boss.behind'), S('local.copy.call')
PLOTC, PLOTTED, COPIER, FIRST, CEND = (S('local.' + n) for n in ('figure.call', 'figure.done', 'copier', 'copy.first', 'copy.end'))
WIPE, WVAR, STORE = S('local.clear.start'), S('local.plotter.var'), S('local.plotter.store')
RECS, HERO, BUF, ZONE = S('local.records'), S('local.hero'), S('local.buffer'), S('local.zone')
SITES = {COPYC: ('e_copy', 0xCD), FIRST: ('e_show', 0xC3), PLOTC: ('e_fig', 0xC3), WIPE: ('e_wipe', 0xC3)}
STORE_NEW = bytes((0xED, 0x53)) + WVAR.to_bytes(2, 'little')
PLOTTERS = {S('local.plot.r2'): (2, 0), S('local.plot.r3'): (3, 0), S('local.plot.r6'): (6, 0),
            S('local.plot.l2'): (2, 1), S('local.plot.l3'): (3, 1), S('local.plot.l6'): (6, 1)}      # address: (bytes wide, mirrored)
OPERANDS = [(S(n), S(n) + 2) for n in ('local.stack.r6', 'local.stack.l6')]        # written by the plotters before each use
INTERIORS = tuple(a + k for a in SITES for k in (1, 2)) + tuple(STORE + k for k in (1, 2, 3))
# after the copy: I, IX, SP, PC, interrupts. The copy leaves the picture's own dots in all others (IY and the second set too), so
# nothing can use them; R: nothing that runs reads it; T, MEMPTR. IY is compared where the copier starts.
CMP = [8, 9, 12, 14, 24, 26, 27]
CMP_WIPE = [i for i in range(24) if i not in (1, 13, 15)] + [24, 26, 27]        # flags: the wait's own next instructions set them


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_turbo_the_tortoise(snap):
    return T.accepts(snap)


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


# ---------------------------------------------------------------------------------------------
# the game's pictures
# ---------------------------------------------------------------------------------------------

def unpack(banks, zone):
    """The 64K a level pair's pictures lie in: the game's own loader run on a copy of the snapshot's memory (its bank is
    compressed; the loader's stack lies inside the bank, so it starts from the stack the game calls it with)."""
    from skoolkit.pagingtracer import Memory, PagingTracer
    from skoolkit.simulator import Simulator

    class Ports(PagingTracer):
        def __init__(self, sim):
            self.simulator, self.border, self.out7ffd, self.outfffd, self.ay = sim, 0, 0x10, 0, [0] * 16

        def read_port(self, regs, port):
            return 0xFF

    mem = Memory([bytearray(banks[i]) if i in banks else bytearray(RAM) for i in range(8)], 0x10)
    sim = Simulator(mem, {}, {'fast_djnz': True, 'fast_ldir': True})
    sim.set_tracer(Ports(sim))
    R, back, sp = sim.registers, 0x3F00, S('local.stack.top')       # not-address: a ROM address to stop at
    mem[ZONE] = zone
    head = S('local.level.head.at')
    for at, length in ((head, S('local.level.head.length')), (S('local.level.rest.at'), None)):
        length = length or mem[head + 1] | mem[head + 2] << 8
        mem[sp], mem[sp + 1] = back & 255, back >> 8
        R[8], R[9], R[4], R[5], R[12], R[24] = at >> 8, at & 255, length >> 8, length & 255, sp, S('local.level.load')
        n = 0
        while R[24] != back:
            sim.opcodes[mem[R[24]]]()
            n += 1
            if n > 1000000:
                raise ValueError('the level loader does not return (level pair %d)' % zone)
    return bytes(RAM) + bytes(mem.banks[5]) + bytes(mem.banks[2]) + bytes(mem.banks[0])


def pictures(prof=None):
    """[(zone, address, bytes wide, lines, kind)] of every picture; zone 0: in memory in every level."""
    out = []
    for zone, a, w, h, n, kind in (prof or load_profile())['pictures']:
        out += [(zone, int(a, 16) + 2 * w * h * i, w, h, kind) for i in range(n)]
    return out


def drawing(peek, a, w, h):
    """{(x, y): (value, ink byte's address, bit)} of a picture as the build shows it: INK, BODY, and None for the rim: the dots
    the original's mask clears round the drawing (without ink, touching a dot outside the mask, corners too), which show
    the paper of the scenery there. The game keeps pairs mask, ink; every second line runs backwards."""
    ink, cov, at = {}, set(), {}
    for y in range(h):
        for c in range(w):
            q = a + 2 * (y * w + (w - 1 - c if y & 1 else c))
            m, i = peek(q), peek(q + 1)
            for b in range(8):
                p = (8 * c + b, y)
                at[p] = (q + 1, b)
                if i >> (7 - b) & 1:
                    ink[p] = 1
                if not m >> (7 - b) & 1:
                    cov.add(p)
    out = {}
    for p in cov | set(ink):
        x, y = p
        if p in ink:
            v = INK
        elif any((x + i, y + j) not in cov and (x + i, y + j) not in ink for i in (-1, 0, 1) for j in (-1, 0, 1)):
            v = None
        else:
            v = BODY
        out[p] = (v,) + at[p]
    return out


def ring(solid):
    """The dots above, below, left and right of a set of dots."""
    return {(x + i, y + j) for x, y in solid for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))} - set(solid)


def pieces(solid):
    """[(dx, dy)] of 16 x 16 pieces that hold the drawing and its margin of one dot, whether an outline is on or off."""
    left, out = set(solid) | ring(solid), []
    while left:
        y0 = min(y for x, y in left)
        strip = {p for p in left if p[1] < y0 + 16}
        left -= strip
        while strip:
            x0 = min(x for x, y in strip)
            out.append((x0, y0))
            strip = {p for p in strip if p[0] >= x0 + 16}
    return out


class Paint:
    """The colours of a build: the 16 colour sets with what a paint file adds, and the value of each dot of a picture."""

    def __init__(self, cmap=None, outline=True):
        self.cmap, self.outline = cmap or {}, outline
        self.names = [n for n, _ in SETS]
        self.sets = []
        for _, rgb in SETS:
            self.sets.append([0xE3, 0x00, rgb, rgb])           # see-through, line, body, outline; then a paint file's
        self.kinds, self.key = {}, {}

    @staticmethod
    def rgb(c):
        return c - 256 if c >= 256 else SPECTRUM[c]

    def value(self, s, rgb):
        """The entry of set s with this colour, a new one when there is none."""
        row = self.sets[s]
        if rgb in row[FREE:]:
            return row.index(rgb, FREE)
        if len(row) == 16:
            raise ValueError('more than %d paint colours in the set "%s"' % (16 - FREE, self.names[s]))
        row.append(rgb)
        return len(row) - 1

    def kind(self, name):
        """(set, line value, body value, outline value or CLEAR) of a kind."""
        if name not in self.kinds:
            s = self.names.index(COLOUR[name])
            e = self.cmap.get('kind:' + name, {})
            line, body, out = INK, BODY, RING if self.outline else CLEAR
            if e.get('line'):
                line = self.value(s, self.rgb(e['line']))
            if e.get('body'):
                body = self.value(s, self.rgb(e['body']))
            if 'outline' in e:
                out = self.value(s, self.rgb(e['outline'])) if e['outline'] else CLEAR
            self.kinds[name] = (s, line, body, out)
        return self.kinds[name]

    def dots(self, peek, zone, a, w, h, kind):
        """(colour set, pieces, {(x, y): value}) of a picture."""
        s, line, body, out = self.kind(kind)
        d = drawing(peek, a, w, h)
        solid = [p for p, v in d.items() if v[0] is not None]
        px = dict.fromkeys(ring(solid), out)
        for p in solid:
            v, at, bit = d[p]
            v = line if v == INK else body
            e = self.cmap.get('%X%04X' % (zone, at))
            if e and e[0] == peek(at) and e[2][bit]:
                v = self.value(s, self.rgb(e[2][bit]))
            px[p] = v
        return s, pieces(solid), px

    def palette(self):
        return bytes(b for row in self.sets for b in (row + [0] * 16)[:16])


def make_tables(peeks, cmap=None, prof=None, outline=True):
    """-> (the state page from BUCKETS on, the patterns' ten pages with the colours at their end). peeks: {zone: read(address)}."""
    paint, entries = Paint(cmap, outline), []
    for zone, a, w, h, kind in pictures(prof):
        entries.append((zone, a, h) + paint.dots(peeks[zone or 1], zone, a, w, h, kind))
    pats, body, chain = [], bytearray(), {}
    for zone, a, h, s, ps, px in reversed(entries):
        b = zone * 64 + ((a >> 8 ^ a) & 63)
        first = len(pats)
        for dx, dy in ps:
            t = bytearray(128)
            for y in range(16):
                for x in range(16):
                    t[y * 8 + x // 2] |= px.get((dx + x, dy + y), CLEAR) << (0 if x & 1 else 4)
            pats.append(bytes(t))
        chain[b], nxt = TABLES + len(body), chain.get(b, 0)
        body += a.to_bytes(2, 'little') + nxt.to_bytes(2, 'little') + first.to_bytes(2, 'little') + bytes([s << 4, h, len(ps)])
        body += bytes(v & 255 for p in ps for v in p)
    head = b''.join(chain.get(b, 0).to_bytes(2, 'little') for b in range(4 * 64))
    if TABLES + len(body) > PAGE_LEN or len(pats) * 128 > (PATPAGES - 1) * PAGE + PALOFF:
        raise ValueError('picture tables too long: %d bytes, %d patterns' % (len(body), len(pats)))
    data = bytearray(b''.join(pats).ljust(PATPAGES * PAGE, b'\0'))
    at = (PATPAGES - 1) * PAGE + PALOFF
    data[at:at + 256] = paint.palette()
    return head + bytes(body), bytes(data)


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class _View:
    """What the sites table reads: a flat 64K memory with bank 0 paged in."""
    machine = '128K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)
        self.banks = {5: ram[:RAM], 2: ram[RAM:2 * RAM], 0: ram[2 * RAM:]}
        self.is128 = True


def flat_of(snap):
    return snap.banks[5] + snap.banks[2] + snap.banks[0]


class Patch:
    name = 'Turbo the Tortoise figures -> hardware sprites (plots noted in place of done; sprites change at the copier\'s HALT)'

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
            self.sites.append((STORE, None, STORE_NEW))
        self.extra_banks, self.hook_page_data, self.patterns = {}, b'', b''

    def prepare(self, banks):
        """The state page and the patterns' banks from the game's pictures."""
        self.extra_banks = {ALT_BANK: self.page + self.altrom_low[1]}
        if not self.hooks:
            return self
        self.banks = {b: bytes(v) for b, v in dict(banks).items()}
        page = bytearray(PAGE_LEN)
        if len(self.page_code) > CODE_END:
            raise ValueError('state page code reaches the variables')
        page[:len(self.page_code)] = self.page_code
        self.levels = {z: unpack(banks, z) for z in ZONES}
        tab, self.patterns = make_tables({z: m.__getitem__ for z, m in self.levels.items()}, self.cmap, self.prof, self.outline)
        page[BUCKETS:BUCKETS + len(tab)] = tab
        page[V_NOTE:V_NOTE + 2] = NOTES.to_bytes(2, 'little')
        self.hook_page_data = bytes(page)
        self.extra_banks.update({b: self.patterns[i * RAM:(i + 1) * RAM] for i, b in enumerate(PATBANKS)})
        return self

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('Turbo the Tortoise patch expects the 128K snapshot with bank 0 paged in')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Turbo the Tortoise dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(snap.banks)
        self.sites = [(a, bytes(ram[a - RAM:a - RAM + len(new)]), new) for a, _, new in self.sites]
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[i * RAM:(i + 1) * RAM]) for i in range(3))


def colour_identity(peek):
    h = hashlib.md5()
    for zone, a, w, n, kind in pictures():
        if not zone:
            h.update(bytes(peek(a + i) for i in range(2 * w * n)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'turbo-picture-1: %X%04X level pair + ink byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


def _nex_peek(nex):
    """The 64K view of a build's game (banks 5, 2, 0)."""
    from .recolour import banks
    have = banks(nex)
    return (bytes(RAM) + have[5] + have[2] + have[0]).__getitem__


nex_peek = _nex_peek


def has_outline(have):
    """Does a build ({bank: bytes}) have the outline on? Entry 3 stands for nothing else."""
    pats = b''.join(have[b] for b in PATBANKS)[:(PATPAGES - 1) * PAGE + PALOFF]
    return any(b & 15 == RING or b >> 4 == RING for b in pats)


def paint_figures(nex):
    """{'kind:level pair and address': ('at', [(x, y, pattern)])} for figpaint: read from the build's own picture tables."""
    from .recolour import banks
    page = banks(nex)[STATE // 2][(STATE & 1) * PAGE:]
    kinds = {(zone, a): kind for zone, a, w, h, kind in pictures()}
    out = {}
    for b in range(4 * 64):
        q = int.from_bytes(page[BUCKETS + 2 * b:BUCKETS + 2 * b + 2], 'little')
        while q:
            a, nxt, first = (int.from_bytes(page[q + k:q + k + 2], 'little') for k in (0, 2, 4))
            at = [(v - 256 if v > 127 else v) for v in page[q + 9:q + 9 + 2 * page[q + 8]]]
            out['%s:%X%04X' % (kinds[b // 64, a], b // 64, a)] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(zip(at[::2], at[1::2]))])
            q = nxt
    return out


def recolour(nex, cmap):
    """A finished build's bytes with another colour map: only the patterns' banks (their colours included) and the colour sets in
    the state page's tables change; nothing is assembled. -> (nex, info)."""
    from .recolour import banks, splice
    have = banks(nex)
    peek = _nex_peek(nex)
    p = Patch(colours=cmap, outline=has_outline(have))
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(have)
    if have.get(ALT_BANK) != p.extra_banks[ALT_BANK]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    b, off = STATE // 2, (STATE & 1) * PAGE
    page = bytearray(have[b])
    page[off + BUCKETS:off + PAGE_LEN] = p.hook_page_data[BUCKETS:PAGE_LEN]
    out, changed = splice(nex, {**{q: p.extra_banks[q] for q in PATBANKS}, b: bytes(page)})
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


HALTED = COPIER + 1             # the copier's HALT: ends at once here, no interrupt runs in an event
STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
INT_LINE = 248                  # not-address: the line the interrupt comes at


def _run(sim, stop, sp=None, limit=3000000, seen=None):
    """To `stop` (with SP = sp). seen: the figures the original plots: (x, line, height, picture, plotter)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        pc = R[24]
        if pc == HALTED:
            R[24] = pc + 1
            continue
        if seen is not None and pc == PLOTC:
            seen.append((R[5], R[4], R[2], R[6] << 8 | R[7], mem[PLOTC + 1] | mem[PLOTC + 2] << 8))
        ops[mem[pc]]()
        n += 1
        if n > limit:
            return False
    return True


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
        self.beam, self.last, self.on = [], None, False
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
        self.beam = []

    def nextreg(self, reg, val, *x):
        nm = self.nm
        if reg == hwaddr.NR_MMU0:       # pages change places in the flat memory of the run
            if nm.nr.get(reg) == STATE:
                self.state[:] = self.mem[:PAGE]
            self.mem[:PAGE] = self.state if val == STATE else self.alt[:PAGE]
        elif reg == NR_MMU1:
            at = (val - PATPG) * PAGE
            self.mem[PAGE:RAM] = self.alt[PAGE:] if val == 0xFF else self.patch.patterns[at:at + PAGE]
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
        return nm.nextreg(reg, val, *x)

    def bind(self, sim, mem):
        from .z80n import install
        nm = self.nm
        self.mem = mem
        nm.real = nm.now()
        nm.sim, nm.R = sim, sim.registers
        nm.t_last = sim.registers[25]
        install(sim, self.nextreg)
        sim.set_tracer(nm)
        attr, machine = type(nm)._attr, self

        def touched(n, k, v):
            if nm.attrs[n][k] != v:
                machine.beam.append(nm.line())
            attr(nm, n, k, v)
        nm._attr = touched

    def at_line(self, line):
        """The real time moved on to this beam line (of the next frame)."""
        nm = self.nm
        nm.real, nm.t_last = float((nm.now() // (LINES * LINE) + 2) * LINES * LINE + line * LINE), nm.R[25]

    def sprites(self):
        """{(x, y): (set, value)} the visible sprites show inside the clip window; a higher number in front."""
        out = {}
        nm = self.nm
        x1, x2, y1, y2 = self.clip
        if nm.nr.get(0x15, 0) & 0x61 != 1:
            return out
        for a in nm.attrs:
            if not a[3] & 0x80:
                continue
            x, y = a[0] + (a[2] & 1) * 256 - OFF, a[1] + (a[4] & 1) * 256 - OFF
            base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
            s, flip = a[2] >> 4, a[2] & 8
            for j in range(max(0, y1 - y), min(16, y2 + 1 - y)):
                row = nm.pattern[base + j * 8:base + j * 8 + 8]
                if any(row):
                    for k in range(16):
                        b = row[k >> 1] >> (0 if k & 1 else 4) & 15
                        if b:
                            sx = x + (15 - k if flip else k)
                            if x1 <= sx <= x2:
                                out[sx, y + j] = (s, b)
        return out

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)


# ---------------------------------------------------------------------------------------------
# truth: the buffer the game itself plotted; the model: the figures it plotted, from its own pictures
# ---------------------------------------------------------------------------------------------

def scr(x, y):
    return hwaddr.SCREEN + ((y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5) + (x >> 3)


def rows(mem):
    """The buffer's 128 lines as 256-bit numbers."""
    return [int.from_bytes(mem[a:a + 32], 'big') for a in (BUF + (y & 15) * 256 + (y >> 4) * 32 for y in range(128))]


IN_VIEW = sum(1 << (255 - x) for x in range(VIEW[0], VIEW[2] + 1))


class Model:
    """The figures of a pass from the game's own pictures (the 64K of the recording at that moment), not from the build's tables."""

    def __init__(self, patch):
        self.paint = Paint(patch.cmap, patch.outline)
        self.kinds = {(z, a): (w, h, k) for z, a, w, h, k in pictures(patch.prof)}
        self.cache = {}

    def known(self, zone, a):
        z = 0 if a >= S('local.pictures.stay') else zone
        return self.kinds.get((z, a))

    def picture(self, mem, zone, a, w, n, flip):
        """(rows of ink, rows of what the mask clears, {(x, y): (set, value)}, kind) of a picture's first n lines."""
        have = self.known(zone, a)
        key = (0 if a >= S('local.pictures.stay') else zone, a, w, n, flip)
        if key not in self.cache:
            peek = mem.__getitem__
            d = drawing(peek, a, w, n)
            ink, cov = [0] * n, [0] * n
            for (x, y), (v, _, _) in d.items():
                sx = 8 * w - 1 - x if flip else x
                cov[y] |= 1 << (8 * w - 1 - sx)
                if v == INK:
                    ink[y] |= 1 << (8 * w - 1 - sx)
            px, kind = {}, None
            if have:
                s, _, full = self.paint.dots(peek, key[0], a, w, have[1], have[2])
                whole = n >= have[1]
                px = {(8 * w - 1 - x if flip else x, y): (s, v) for (x, y), v in full.items() if v and (whole or y < n)}
                kind = have[2]
            self.cache[key] = ink, cov, px, kind, bytes(mem[a:a + 2 * w * n])
        got = self.cache[key]
        if got[4] != bytes(mem[a:a + 2 * w * n]):
            raise ValueError('picture %04X changed in memory' % a)
        return got

    def layer(self, mem, plots, clean):
        """-> (the buffer's rows with the figures plotted, {(x, y) on the screen: (set, value)}, kinds, number of the plots not known)."""
        out, px, kinds, zone, odd = list(clean), {}, [], mem[ZONE], 0
        for x, line, height, a, plotter in plots:
            w, flip = PLOTTERS[plotter]
            n, x0, y0 = height >> 1 << 1, x & 0xF8, line - 256 if line >= 128 else line
            if n <= 0:
                continue
            ink, cov, dots, kind, _ = self.picture(mem, zone, a, w, n, flip)
            for r in range(n):          # 32 bytes a row of the buffer: a place past the end runs on into the row of characters below
                y = y0 + r
                if not 0 <= y < 128:
                    continue
                for c in range(w):
                    col, yy = (x0 >> 3) + c, y
                    if col > 31:
                        col, yy = col - 32, y + 16
                        if yy >= 128:
                            continue
                    sh, back = 8 * (31 - col), 8 * (w - 1 - c)
                    out[yy] = out[yy] & ~((cov[r] >> back & 255) << sh) | (ink[r] >> back & 255) << sh
            if kind is None:
                odd += 1
                continue
            kinds.append(kind)
            left, top = (x0 - 256, y0 + 16) if x >= 0xE8 else (x0, y0)       # not-address: past the right edge
            for (dx, dy), v in dots.items():
                q = left + dx, VIEW[1] + top + dy
                if VIEW[0] <= q[0] <= VIEW[2] and VIEW[1] <= q[1] <= VIEW[3]:
                    px[q] = v
        return out, px, kinds, odd


def compare(so, sp_, o, p, m, mem, own=(), regs=CMP):
    """Registers, memory, pages after an event. own: address ranges that differ by design."""
    fl = ['register %d: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
          for i in regs if so.registers[i] != sp_.registers[i]]
    if o[:RAM] != mem[:RAM] or p[:RAM] != m.alt:
        fl.append('writes below the RAM, or a page not given back')
    if m.nm.nr.get(hwaddr.NR_MMU0) != 0xFF or m.nm.nr.get(NR_MMU1) != 0xFF:
        fl.append('slot 0 or 1 not given back')
    q = bytearray(p)
    for a in m.psite:
        q[a] = o[a]
    low, top = S('local.stack.top') - 10, so.registers[12]
    own = list(own) + OPERANDS + [(low, top), (WVAR, WVAR + 2), (PLOTC, PLOTC + 3), (BUF, 0x10000)]
    for lo, hi in own:
        q[lo:hi] = o[lo:hi]
    end = hwaddr.ATTR
    if o[end:] != q[end:]:
        ad = next(a for a in range(end, 65536) if o[a] != q[a])
        fl.append('memory: %04X original %02X, patched %02X' % (ad, o[ad], q[ad]))
    for y in range(192):
        for x in (range(0, 256, 8) if not VIEW[1] <= y <= VIEW[3] else (0, 8, 16, 232, 240, 248)):
            if o[scr(x, y)] != p[scr(x, y)]:
                return fl + ['screen outside the window at %d,%d' % (x, y)]
    return fl


def window(mem):
    """The window's lines on the screen as numbers in the buffer's form."""
    out = []
    for y in range(VIEW[1], VIEW[3] + 1):
        a = scr(0, y)
        out.append(int.from_bytes(mem[a:a + 32], 'big') & IN_VIEW)
    return out


def _pair(m, mem, R):
    """The original's and the build's simulator from one state."""
    from .simpool import machine
    o = bytearray(mem)
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    p = bytearray(mem)
    p[:RAM] = m.alt
    for a, v in m.psite.items():
        p[a] = v
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_, p)
    return so, o, sp_, p


def _plot_all(m, so, o, sp_, p, figs, seen):
    """The figures of a made-up picture through the game's one call, on both sides."""
    top, sp = S('local.stack.top'), so.registers[12]
    for x, line, height, a, plotter in figs:
        for s in (so, sp_):
            r = s.registers
            r[5], r[4], r[2], r[6], r[7], r[12], r[24] = x, line, height, a >> 8, a & 255, top - 2, PLOTC
        o[PLOTC + 1:PLOTC + 3] = p[WVAR:WVAR + 2] = plotter.to_bytes(2, 'little')
        seen.append((x, line, height, a, plotter))
        if not _run(so, PLOTTED, top - 2) or not _run(sp_, PLOTTED, top - 2):
            return False
    for s in (so, sp_):
        s.registers[12], s.registers[24] = sp, COPYC
    return True


def pass_event(m, model, mem, R, c, figs=None):
    """One pass, original and build, from the first figure to the end of the copy (figs: made-up figures in place of the
    records'). -> failures; the machine m carries on."""
    fl, mem, R, seen = [], bytes(mem), list(R), []
    so, o, sp_, p = _pair(m, mem, R)
    nm, sp = m.nm, R[12]
    speed = nm.nr.get(7, 0) & 3
    clean = rows(mem)
    m.at_line(30 + m.n * 37 % 200 if hasattr(m, 'n') else 30)
    m.n = getattr(m, 'n', 0) + 1
    try:
        t0, r0 = nm.now(), so.registers[25]
        if figs is not None and not _plot_all(m, so, o, sp_, p, figs, seen):
            return ['the made-up figures were not drawn']
        if not _run(so, COPIER, sp - 2, seen=seen) or not _run(sp_, COPIER, sp - 2):
            return ['the copier was not reached']
        t1, r1 = nm.now(), so.registers[25]
        # IYL: a mirrored plotter's count of pairs left. One past the right edge gives up a pair early where its row of characters
        # ends; the hook's count is not cut there. The game loads IYL before every use, so in that one case it is counted, not compared.
        last = next(((x >> 3) + PLOTTERS[f][0] for x, _, _, _, f in reversed(seen) if PLOTTERS[f][1]), 0)
        loose = 11 if last > 32 and so.registers[11] != sp_.registers[11] else None
        c['IYL left by a figure past the right edge, not compared'] += loose is not None
        fl += ['register %d at the copier: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
               for i in (10, 11, 12, 26) if so.registers[i] != sp_.registers[i] and i != loose]
        truth, want, kinds, odd = model.layer(mem, seen, clean)
        got = rows(o)
        if any((a ^ b) & IN_VIEW for a, b in zip(truth, got)):
            y = next(i for i, (a, b) in enumerate(zip(truth, got)) if (a ^ b) & IN_VIEW)
            fl.append('model: the figures do not make the original\'s buffer, line %d, %s' % (y, seen))
        if not odd and rows(p) != clean:
            fl.append('the build\'s buffer holds a figure')
        if odd and rows(p) == clean:
            fl.append('a picture the tables do not know was not plotted')
        if not _run(so, FIRST, sp - 2) or not _run(sp_, FIRST, sp - 2):
            return fl + ['the copy did not start']
        m.at_line(INT_LINE)
        m.beam, t2 = [], nm.now()
        nxt = S('local.copy.next')
        if not _run(so, nxt, sp - 2) or not _run(sp_, nxt, sp - 2):
            return fl + ['hook did not go on with the copy']
        t3 = nm.now()
        beam = list(m.beam)
        end = COPYC + 3
        if not _run(so, end, sp) or not _run(sp_, end, sp):
            return fl + ['the copy did not end']
    except ValueError as x:
        return fl + [str(x)[:100]]
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return fl + ['hook crashed: %s' % repr(x)[:80]]
    fl += compare(so, sp_, o, p, m, mem, [(hwaddr.SCREEN, hwaddr.ATTR)])
    if [a & IN_VIEW for a in truth] != window(o):
        fl.append('model: the original\'s screen is not its buffer')
    if [a & IN_VIEW for a in rows(p)] != window(p):
        fl.append('the build\'s screen is not its buffer')
    lay = m.sprites()
    if lay != want:
        d = [q for q in sorted(set(lay) | set(want)) if lay.get(q) != want.get(q)]
        fl.append('sprites: %d dots differ, first %s build %s model %s, plots %s' % (len(d), d[0], lay.get(d[0]), want.get(d[0]), seen))
    for q in set(lay.values()):
        if q[1] == BODY and m.pal.get(q[0] * 16 + BODY) != SETS[q[0]][1]:
            fl.append('colour: set %d shows %s' % (q[0], m.pal.get(q[0] * 16 + BODY)))
    cells = {(x >> 3, y >> 3) for x, y in lay}
    wo, wp = window(o), window(p)
    fig = lambda w, cx, cy: any((w[cy * 8 + j - VIEW[1]] ^ clean[cy * 8 + j - VIEW[1]]) >> (8 * (31 - cx)) & 255 for j in range(8))   # noqa: E731
    if not odd:
        c['visible colour cells checked'] += len(cells)
        c['visible colour cells holding a figure colour'] += sum(fig(wp, *q) for q in cells)
        c['colour cells of the original holding a figure colour'] += sum(fig(wo, *q) for q in cells)
    late = [x for x in beam if VIEW[1] - 1 <= x <= VIEW[3]]
    if late:
        fl.append('beam: %d changes of the sprites on the window' % len(late))
    if any(k.endswith('!') for k in nm.c):
        fl.append('pattern: %s' % [k for k in nm.c if k.endswith('!')])
        nm.c.clear()
    if nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    n = m.shown()
    c['passes'] += 1
    c['figures'] += len(kinds)
    c['pictures not known'] += odd
    c['sprite dots compared'] += len(want)
    c['max sprites shown'] = max(c['max sprites shown'], n)
    c['pattern bytes a pass, most'] = max(c['pattern bytes a pass, most'], n * 128)
    c['pattern bytes'] += n * 128
    for k in kinds:
        c['shown: ' + k] += 1
    if speed == 0 and not odd:
        diff = int((t1 - t0) - (r1 - r0))
        c['T original'] += r1 - r0
        c['T build'] += int(t1 - t0)
        c['longest over, T'] = max(c['longest over, T'], diff)
        c['longest under, T'] = max(c['longest under, T'], -diff)
        c['T at the HALT, most'] = max(c['T at the HALT, most'], int(t3 - t2))
        c['passes over 3 lines longer'] += diff > 3 * LINE       # an upload that takes longer than the plots it stands for
        if not -3 * LINE <= diff <= (20 if figs is None else 30) * LINE:
            fl.append('time: original %d T, build %d T from line %d, figures %s' % (r1 - r0, t1 - t0, t0 / LINE % LINES, [(k, q[:3]) for k, q in zip(kinds, seen)]))
        if t3 - t2 > 4000:      # not-address: T, the copier's lead on the beam
            fl.append('time: %d T at the HALT' % (t3 - t2))
    m.last, m.on, m.buffers = (bytes(p[hwaddr.SCREEN:hwaddr.ATTR]), bytes(p[BUF:])), bool(seen), bytes(o[BUF:])
    m.after = bytes(o), list(so.registers)
    return fl


def wipe_event(m, mem, R, c):
    """The wipe's start, original and build, to its first wait: the same screen, no sprite; and the time."""
    fl, mem, R = [], bytes(mem), list(R)
    from_play = m.last is not None and m.on
    so, o, sp_, p = _pair(m, mem, R)
    if from_play:
        if bytes(mem[BUF:]) != m.buffers:
            fl.append('the buffer changed between the last picture and the wipe')
        p[hwaddr.SCREEN:hwaddr.ATTR], p[BUF:] = m.last
    nm, wait = m.nm, S('local.wipe.loop')
    if nm.nr.get(7, 0) & 3 == 0:
        m.at_line(100)
    speed, t0, r0 = nm.nr.get(7, 0) & 3, nm.now(), so.registers[25]
    if R[26]:
        fl.append('interrupts are on at the wipe')
    try:
        if not _run(so, wait) or not _run(sp_, wait):
            return fl + ['the wipe did not start']
    except Exception as x:      # noqa: BLE001
        return fl + ['hook crashed: %s' % repr(x)[:80]]
    t1, r1 = nm.now(), so.registers[25]
    left, bc = sp_.registers[2] << 8 | sp_.registers[3], S('local.wipe.wait')
    if not 0 < left <= bc:
        fl.append('the wipe\'s wait: %d turns' % left)
    sp_.registers[2], sp_.registers[3] = bc >> 8, bc & 255
    fl += compare(so, sp_, o, p, m, mem, [(hwaddr.SCREEN, hwaddr.ATTR)] if not from_play else (), CMP_WIPE)
    if from_play and window(o) != window(p):
        fl.append('the wipe starts on another picture')
    if m.shown():
        fl.append('%d sprites left at the wipe' % m.shown())
    if from_play:
        c['wipes over play'] += 1
        diff = int(t1 - t0 + left * 26 - (r1 - r0) - bc * 26)
        c['wipe: time off, T, most'] = max(c['wipe: time off, T, most'], abs(diff))
        if speed == 0 and abs(diff) > 6 * LINE:
            fl.append('time: the wipe is %d T off' % diff)
    c['wipes'] += 1
    m.on = False
    return fl


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every pass and every wipe the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    st = {'frame': 0, 'm': None, 'model': None}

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
                patch.prepare({i: bytes(b) for i, b in enumerate(sim.memory.banks)})
            st['m'], st['model'] = Machine(patch), Model(patch)
        m = st['m']
        if pc == BEHIND:
            if collect and len(states) < collect and c['passes'] % 40 == 7:
                states.append((R, bytes(mem)))
            fl = pass_event(m, st['model'], mem, R, c)
        else:
            fl = wipe_event(m, mem, R, c)
        for f in fl:
            fail(f.split(':')[0][:60], ('%04X' % pc, f[:260]))

    n, err = rzx.trace(rzx_path, {BEHIND, WIPE}, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls: what the recording does not reach
# ---------------------------------------------------------------------------------------------

def scene(rnd, patch, zone, queue, unknown):
    """A made-up picture: the next pictures of the queue at places all over the view and past its edges, both ways round."""
    figs, room = [], MAXSPR
    by = {(w, f): a for a, (w, f) in PLOTTERS.items()}
    while queue and len(figs) < 8:
        z, a, w, h, kind = queue[-1]
        cost = ((8 * w + 17) // 16) * ((h + 17) // 16)
        if cost > room:
            break
        room -= cost
        queue.pop()
        x, line = rnd.randrange(0, 64) * 4, rnd.randrange(-h // 2 - 2, 64) * 2
        height = h if rnd.random() < .7 else rnd.randrange(1, h // 2 + 1) * 2       # the game cuts figures at the foot
        if (x & 0xF8) + 8 * w > 256 and line + height > 112:        # past the edge and the foot at once the plotters run on; no figure does
            continue
        figs.append((x, line & 255, height, a, by[w, rnd.randrange(2)]))
    if unknown and figs:
        x, line, height, a, plotter = figs[-1]
        figs[-1] = (96, 40, 8, a + 2, plotter)
    return figs


def unit_tests(patch, states, cases=60):
    """Every picture of every level, both ways round and at the view's edges, at all four speeds; pictures the tables do not
    know; the wipe over them."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + str(fl[0])[:170]] = 1
    if not states:
        return u
    R0, mem0 = states[0]
    rnd, c = random.Random(1992), collections.Counter()
    pics, queues = pictures(patch.prof), {}
    for k in range(cases):
        zone, speed = ZONES[k % 3], k & 3
        m, model = Machine(patch), Model(patch)
        m.n = k
        m.nm.set_speed(speed)
        mem = bytearray(mem0)
        mem[ZONE] = zone
        for z, a, w, h, _ in pics:
            if z == zone:
                mem[a:a + 2 * w * h] = patch.levels[zone][a:a + 2 * w * h]
        for again in range(2):          # the second picture must also take the first one's sprites off
            if not queues.get(zone):
                queues[zone] = [q for q in pics if q[0] in (0, zone)]
                rnd.shuffle(queues[zone])
            unknown = k % 10 == 9
            figs = scene(rnd, patch, zone, queues[zone], unknown)
            ok('unknown pictures' if unknown else 'random scenes, speed %d' % speed, pass_event(m, model, mem, R0, c, figs))
        if not unknown and m.last:
            R = list(m.after[1])
            R[8], R[9], R[10], R[11] = HERO >> 8, HERO & 255, 0x5A, 0xA5
            R[20], R[21], R[22], R[23] = 1, 2, 3, 4
            R[0], R[12], R[24], R[26] = 0x47, S('local.stack.top') - 2, WIPE, 0         # not-address: the colour every caller has in A
            ok('the wipe over them, speed %d' % speed, wipe_event(m, m.after[0], R, c))
    u['unit: most sprites shown'] = c['max sprites shown']
    for k in c:
        if k.startswith('shown: '):
            u['unit ' + k] = c[k]
    return u


NEGATIVES = {   # name: (block, symbol, offset, bytes)
    'pictures not known drawn as known': ('page', 'neg_known', 0, b'\x37'),
    'patterns of a cut figure not cut': ('page', 'neg_cut', -2, b'\x00\x00'),
    'the original\'s time not waited out': ('page', 'neg_time', 0, b'\x00\x00\x00'),
    'patterns written over those on show': ('page', 'neg_half', 1, b'\x00'),
    'figures not painted at the wipe': ('page', 'neg_paint', 0, b'\xC9'),
    'sprites left at the wipe': ('page', 'neg_hide', 0, b'\xC9\x00\x00'),
    'plotter address kept in the code': None,
    'a see-through dot shown': None,
}


def _broken(patch, what):
    import copy
    if what == 'plotter address kept in the code':
        q = Patch(prof=patch.prof, colours=patch.cmap, outline=patch.outline)
        q.sites = [s for s in q.sites if s[0] != STORE]
        return q
    if what == 'a see-through dot shown':
        q = Patch(prof=patch.prof, colours=patch.cmap, outline=patch.outline)
        base = q.prepare

        def prepare(banks):
            base(banks)
            q.patterns = bytes(b or RING * 0x11 for b in q.patterns[:PAGE]) + q.patterns[PAGE:]
            return q
        q.prepare = prepare
        return q
    block, sym, off, new = NEGATIVES[what]
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    b = bytearray(bytes.fromhex(h[block]))
    o = int(h['syms'][sym], 16) - (ROM_ORG if block == 'rom' else 0) + off
    b[o:o + len(new)] = new
    h[block] = b.hex().upper()
    return Patch(prof=prof, colours=patch.cmap, outline=patch.outline)


def negative_patches(patch, banks):
    return [(n, _broken(patch, n).prepare(banks)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

NEG_FRAMES = 700                # the first pictures of play lie in it


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures'] or not c['passes']:
        fails['no figure or pass reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        visiblecheck_report(c)
        outcome = {}
        for nname, q in negative_patches(patch, patch.banks):
            uq = unit_tests(q, states, 12)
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
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if 'shown: ' not in k))
    say('            %d of %d kinds of figure shown' % (len([k for k in u if 'shown: ' in k]), len({q[4] for q in pictures()})))
    for w in why[:5]:
        say('            %s' % w)
    say('Verify    : %s  %d frames, %d passes, %d wipes (%d over play), %d figures (%d sprite pixels), max %d sprites -> %s' % (
        os.path.basename(r), c['frames'], c['passes'], c['wipes'], c['wipes over play'], c['figures'], c['sprite dots compared'],
        c['max sprites shown'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    n = c['passes']
    if n:
        say('            T a pass from the first figure to the copy: original %d, build %d; longest over %d, under %d; over 3 lines %d times' % (
            c['T original'] // n, c['T build'] // n, c['longest over, T'], c['longest under, T'], c['passes over 3 lines longer']))
        say('            pattern bytes a pass: %d, at most %d, in blocks of 128' % (c['pattern bytes'] // n, c['pattern bytes a pass, most']))
    for k in sorted(c):
        if k.startswith(('shown: ', 'visible', 'colour cells', 'wipe: ', 'T at', 'pictures not')):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def visiblecheck_report(c):
    from . import visiblecheck
    visiblecheck.report(runchecks.RUN, 'after each copy: every cell of the screen the sprites cover, its pixels against the '
                        'scenery alone, build and original (the game\'s figures are black dots on the scenery\'s colours)',
                        c['visible colour cells checked'], c['visible colour cells holding a figure colour'],
                        c['colour cells of the original holding a figure colour'], 'no figure in the run')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : turbo_the_tortoise (plots noted at the game\'s one plotter call, shown as sprites at the copy)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
