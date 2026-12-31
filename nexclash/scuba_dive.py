"""Scuba Dive (Durell, 1983, 48K) - engine 'scuba_dive': the figures as ready-made hardware sprites over the game's own pixels.
Facts and design: games/scuba_dive.md; hooks: asm/scuba_dive_hooks.asm; the game's places: the sites table
docs/sites/scuba_dive.json ("register": true; no game address stands in this module).

Every ULA pixel and attribute write stays the original's: the game tests the diver's new frame against the screen
(collisions) and reads cell colours in its logic. The game shifts fixed 1-bit pictures by whole dots and plots them; the
build holds every one of them as finished 4-bit tiles (class Art: body, inside, outline, a dot of margin round each) and the
hooks place the picture's sprites to the dot at the plotters' draw-or-erase choice. The scene drawer, the full clear and the
ROM CLS calls hide every sprite. R is left as the original leaves it (the game reads R for random numbers).

The verify replays the ORIGINAL: at every hook site the original against the patched code to a meeting point (registers, R
included, memory), then the shown sprite layer in the play area (192 x 192) against the pictures the plotted bytes show.
"""
import collections
import copy
import hashlib
import json
import os

from . import hooklib, hwaddr, runchecks, scenerypaint, sitetable, startauto, startpics
from .hooklib import CMP_R as CMP        # noqa: E402  every register, R included (the game reads R), not T / MEMPTR

GAME = 'scuba_dive'
T = sitetable.load(GAME)
S = T.site

ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
LIB_PAGE = 26                   # not-address: the first page of the pictures' tiles (bank 13)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
RAM, PAGE = hwaddr.BANK_SIZE, hwaddr.BANK_SIZE // 2
MMU1 = hwaddr.NR_MMU0 + 1
VIEW = 192                      # not-address: the play area, pixels across and down
ROWS, WIDE = 24, 7              # not-address: most lines and bytes the plotter's pictures have (octopus and tall ones apart)
WATER = 6                       # not-address: the cell colour the figure colour writer toggles (0xB72D)
VSTACK = 0xFFF0                 # not-address: the verifier's own stack for the start-up run
FAST = 6.5                      # 28 MHz over 3.5 with the memory's waits (the pace factor K = 16 x this)
TILE = 128                      # not-address: bytes of a 16 x 16 4-bit pattern
CAPS = (8, 4, 4, 12)            # not-address: sprites of a large and a small creature's place, the diver's, the octopus's
OCTO_FIRST, DIVER_FIRST = 0, 124        # not-address: their first sprites (sprite 127 is in front)

PLOT, DIVER, OCTO = S('local.plot.choose'), S('local.diver.choose'), S('local.item.entry')
SCENE, CLEAR = S('local.scene.entry'), S('local.clear.entry')
PLOT_DRAWN = S('local.plot.drawn')    # the plotter after its draw loop: the ULA holds the new frame
CLS = tuple(S('local.cls.call%d' % i) for i in range(3))
DIVER_DONE = S('local.diver.done')
SITES = {PLOT: ('e_plot', 0xC3), DIVER: ('e_diver', 0xC3), OCTO: ('e_octo', 0xC3), SCENE: ('e_scene', 0xC3), CLEAR: ('e_clear', 0xC3),
         DIVER_DONE: ('e_ddone', 0xC3)}
SITES.update({a: ('e_cls', 0xCD) for a in CLS})
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
KINDS = {PLOT: 'plot', DIVER: 'diver', OCTO: 'octopus', SCENE: 'scene', CLEAR: 'clear'}
KINDS.update({a: 'cls' for a in CLS})
HIDES = ('scene', 'clear', 'cls')
STOPS = {SCENE: SCENE + 4, CLEAR: CLEAR + 3, DIVER: DIVER_DONE + 3, OCTO: OCTO + 3}   # not-address: the meeting point after each site
STOPS.update({a: a + 3 for a in CLS})
OCTO_AT = SCENE - 5             # word: the octopus's screen address, two columns to its left
BOAT_DECK = S('local.boat.end') - 101       # not-address: two bytes of the boat's picture that differ with the divers on its deck
ATTR_STORE = S('local.attr.store') + 3      # not-address: the colour store LD (HL),A after XOR (IX+4)

# ---- the pictures ----------------------------------------------------------------------------------------------------------

BODY, INSIDE, OUTLINE = 1, 2, 3             # palette entries: the drawing, the paper inside it, the line round it
DECK, ABOVE = 4, 15                         # the boat above the water line: entry 4 (blue), its first 15 lines (it always lies at line 49)
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15: the computer's colours
INK = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)   # not-address: row = ink + 8 x bright
FOLLOW = 0xFF                               # a picture's row byte: the row of its record's own colour
ROW_OF = {'diver': WATER, 'octopus': WATER}     # yellow, the colour of the water's ink, which is how the game shows both
_F, _D = S('local.pics.first'), S('local.pics.diver')
# kind, bytes across, lines, first byte after _F, pictures (runs of the game's data, each complete)
TABLES = (('small squid', 3, 8, 0x0000, 4), ('small squid', 3, 8, 0x0061, 9), ('small squid', 3, 8, 0x013A, 5),
          ('small squid', 1, 24, 0x01B2, 4), ('small squid', 1, 24, 0x0213, 9), ('small squid', 1, 24, 0x02EC, 5),
          ('shark', 6, 16, 0x0364, 4), ('shark', 6, 16, 0x04E5, 4), ('shark', 6, 16, 0x0666, 10),
          ('great shark', 7, 24, 0x0A26, 4), ('great shark', 7, 24, 0x0CC7, 10), ('great shark', 7, 24, 0x1358, 6),
          ('shoal', 3, 24, 0x1748, 3), ('shoal', 3, 24, 0x1821, 4), ('shoal', 3, 24, 0x1942, 1),
          ('worm', 3, 8, 0x198A, 3), ('worm', 3, 8, 0x19D3, 6), ('worm', 3, 8, 0x1A64, 3), ('worm', 1, 24, 0x1AF5, 3), ('worm', 1, 24, 0x1B86, 3),
          ('pike', 4, 8, 0x1BCE, 4), ('pike', 4, 8, 0x1C4F, 4), ('pike', 4, 8, 0x1CD0, 8),
          ('eel', 4, 8, 0x1DD0, 4), ('eel', 4, 8, 0x1E51, 9), ('eel', 4, 8, 0x1F72, 5),
          ('eel', 1, 32, 0x2012, 4), ('eel', 1, 32, 0x2093, 9), ('eel', 1, 32, 0x21B4, 5),
          ('puffer', 2, 8, 0x2254, 3), ('puffer', 2, 8, 0x2285, 3), ('puffer', 2, 8, 0x22B6, 6),
          ('puffer', 1, 16, 0x2316, 3), ('puffer', 1, 16, 0x2347, 3), ('puffer', 1, 16, 0x2378, 6),
          ('squid', 7, 16, 0x23D8, 4), ('squid', 7, 16, 0x2599, 10), ('squid', 7, 16, 0x29FA, 6),
          ('jellyfish', 1, 16, 0x2D43, 3))
KIND_NAMES = tuple(dict.fromkeys(t[0] for t in TABLES)) + ('boat', 'octopus', 'diver')
DIVERS, OCTOS, CREWS = 76, 5, 4             # pictures
SEE_THROUGH = {'boat': 3, 'octopus': 3, 'diver': 3, 'squid': 3, 'eel': 3, 'worm': 3}       # a closed gap of so many dots shows what is behind
CLOSE = {'shark': 2, 'great shark': 2}      # slits (gills, mouth) up to so many dots wide belong to the body


def _np():
    import numpy
    return numpy


def boat_crews(get):
    """The boat's pictures by the divers on its deck (0-3): the game writes 6 x 2 bytes into its one picture."""
    end, crew, deck = S('local.boat.end'), S('local.boat.crew'), BOAT_DECK
    base = bytes(get(end - WIDE * ROWS + i) for i in range(WIDE * ROWS))
    at = deck - WIDE - (end - WIDE * ROWS)
    for n in range(CREWS):
        b = bytearray(base)
        for j in range(6):                  # not-address: lines
            b[at + WIDE * j:at + WIDE * j + 2] = bytes(2) if not n else bytes(get(crew + 16 * (n - 1) + 2 * j + k) for k in range(2))
        yield bytes(b)


def pictures(get):
    """(kind, number, first byte, bytes across, lines, bytes line by line) of every picture of the game."""
    count = collections.Counter()

    def one(kind, a, w, h, data=None):
        n = count[kind]
        count[kind] += 1
        return kind, n, a, w, h, data or bytes(get(a + i) for i in range(w * h))
    for kind, w, h, off, many in TABLES:
        for i in range(many):
            yield one(kind, _F + off + i * w * h, w, h)
    for b in boat_crews(get):
        yield one('boat', S('local.boat.end') - WIDE * ROWS, WIDE, ROWS, b)
    for i in range(OCTOS):                  # 4 x 6 cells of 8 bytes
        a = S('local.octo.first') + 192 * i
        cells = bytes(get(a + k) for k in range(192))
        yield one('octopus', a, 6, 32, bytes(cells[48 * (y >> 3) + 8 * x + (y & 7)] for y in range(32) for x in range(6)))
    for i in range(DIVERS):
        yield one('diver', _D + 32 * i, 2, 16)


def bits(data, w):
    np = _np()
    return np.unpackbits(np.frombuffer(data, 'uint8').reshape(-1, w), axis=1).astype(bool)


def beside(d):
    """The dots up, down, left and right of a dot."""
    np = _np()
    p = np.pad(d, 1)
    return (p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]) & ~d


def closed(d):
    """The paper regions the drawing shuts in: [array of dots]."""
    np = _np()
    p = np.pad(~d, 1, constant_values=True)
    left, out = p.copy(), []
    while left.any():
        y, x = np.argwhere(left)[0]
        r = np.zeros_like(p)
        r[y, x] = True
        while True:
            q = r | (beside(r) & p)
            if (q == r).all():
                break
            r = q
        left &= ~r
        if not r[0, 0]:
            out.append(r[1:-1, 1:-1])
    return out


def look(kind, d):
    """One picture's palette entries, a dot of margin round it (0: see-through)."""
    np = _np()
    d = np.pad(d, 1)
    solid, n = d.copy(), CLOSE.get(kind, 0)
    if n:                                   # not-address: slits between two dots of the drawing, across and up and down
        near = [np.zeros_like(d) for _ in range(4)]
        for k in range(1, n + 1):
            near[0][:, k:] |= d[:, :-k]
            near[1][:, :-k] |= d[:, k:]
            near[2][k:] |= d[:-k]
            near[3][:-k] |= d[k:]
        solid |= near[0] & near[1] & near[2] & near[3]
    for r in closed(solid):
        if r.sum() < SEE_THROUGH.get(kind, 1 << 16):        # not-address: never
            solid |= r
    out = np.where(d, BODY, np.where(solid, INSIDE, 0)).astype('uint8')
    out[beside(solid)] = OUTLINE
    if kind == 'boat':                      # two colours of its own: blue above the water, the record's (magenta) below
        above = out[:ABOVE + 1]
        above[above == BODY] = DECK
    return out


class Art:
    """Every picture as finished tiles. cmap: a painted map (recolour); fault: what a broken build does to the pictures."""

    def __init__(self, get, cmap=None, fault=None):
        np = _np()
        self.tiles, self.at, self.pics, self.box, self.used = [], {}, [], {}, set()
        for kind, n, a, w, h, data in pictures(get):
            box = look(kind, bits(data, w))
            for (y, b), v in ((k[2:], v) for k, v in (cmap or {}).items() if k[:2] == (kind, n)):
                part = box[y, 8 * b:8 * b + 8]
                part[:] = np.where((np.array(v)[:part.size] > 0) & (part > 0), np.array(v)[:part.size], part)
                self.used.add((kind, n, y, b))
            if fault == 'gaps filled':
                for r in closed(box > 0):
                    box[r] = INSIDE
            if fault == 'no outline':
                box[box == OUTLINE] = 0
            ys, xs = np.nonzero(look(kind, bits(data, w)))
            y0, x0 = ys.min(), xs.min()
            across, down = (xs.max() - x0) // 16 + 1, (ys.max() - y0) // 16 + 1
            many = across * down
            if many > CAPS[{'diver': 2, 'octopus': 3}.get(kind, 0)]:
                raise ValueError('%s:%d needs %d sprites' % (kind, n, many))
            if len(self.tiles) % 64 + many > 64:            # not-address: tiles a page: a picture lies in one
                self.tiles += [bytes(TILE)] * (-len(self.tiles) % 64)
            first = len(self.tiles)
            img = np.zeros((16 * down, 16 * across), 'uint8')
            q = box[y0:y0 + 16 * down, x0:x0 + 16 * across]
            img[:q.shape[0], :q.shape[1]] = q
            for ty in range(down):
                for tx in range(across):
                    t = img[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
                    self.tiles.append((t[:, 0::2] << 4 | t[:, 1::2]).tobytes())
            left, top = int(x0) - 1, int(y0) - 1
            self.at['%s:%d' % (kind, n)] = ('at', [(16 * (i % across), 16 * (i // across), first + i) for i in range(many)])
            self.box[kind, n] = (left, top, img)
            self.pics.append((kind, n, a, w, h, data, first, left, top, int(across), int(many)))
        bad = set(cmap or {}) - self.used
        if bad:
            raise ValueError('no such place in a picture: %s' % (sorted(bad)[:3],))
        self.of = {}                        # what a plotted picture is: its bytes and size
        for p in self.pics:
            self.of.setdefault((p[2], p[5]), p)

    def tables(self, y):
        """(the look-up table, the picture records) of the state page."""
        find, rec = bytearray(2 * y['KEYS']), bytearray()
        for kind, _n, a, w, h, _d, first, left, top, across, many in self.pics:
            k = (a + w * h - y['KEY0']) >> 4
            at = (y['PICS'] + len(rec)).to_bytes(2, 'little')
            if kind != 'boat' or not any(find[2 * k:2 * k + 2]):
                if any(find[2 * k:2 * k + 2]):
                    raise ValueError('two pictures with one key')
                find[2 * k:2 * k + 2] = at
            rec += bytes((LIB_PAGE + first // 64,)) + (PAGE + TILE * (first % 64)).to_bytes(2, 'little')        # not-address: tiles a page
            rec += bytes((left & 255, top & 255, across, many, ROW_OF[kind] << 4 if kind in ROW_OF else FOLLOW))
        return bytes(find), bytes(rec)


def palette():
    return b''.join(bytes((0, INK[r], 0, 0, *FREE)) for r in range(16))


def _profile_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles',
                        'scuba_dive.json')


def load_profile():
    with open(_profile_path()) as f:
        return json.load(f)


def _view(mem):
    class View:
        machine = '48K'
        memory = bytes(mem)
    return View


def is_scuba_dive(snap):
    try:
        if T.accepts(snap):
            return True
    except Exception:
        pass
    try:
        from .simrun import addr_view
        return not T.check(_view(addr_view(snap)))
    except Exception:
        return False


class Patch:
    name = 'Scuba Dive figures -> ready-made hardware sprites over the ULA figures (altrom + state page + picture pages)'
    uses_printer_buffer = keep_printer_buffer = True
    hook_page_data = b''

    def __init__(self, prof=None, cmap=None, poke=None, fault=None):
        """poke: {label or (label, offset): bytes} and fault (Art) for a broken build."""
        from .build import rom48
        self.prof, self.cmap, self.fault = prof or load_profile(), cmap, fault
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        parts = {k: (bytearray.fromhex(h[k]), org) for k, org in (('rom', y['e_plot']), ('page', 0), ('setup', y['setup']))}
        for k, v in {'colours': palette(), **(poke or {})}.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            b, org = next((b, org) for b, org in parts.values() if org <= at < org + len(b))
            b[at - org:at - org + len(v)] = v
        self.rom_code, self.page_code, self.stub_extra = (bytes(parts[k][0]) for k in ('rom', 'page', 'setup'))
        if len(self.page_code) > y['LOOK']:
            raise ValueError('the hook code reaches its tables')
        self.setup_call = y['setup']
        self.regblock = y['e_plot'] + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (y['e_plot'], self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[y['e_plot']:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[PAGE:RAM])
        altpage[y['e_plot'] - PAGE:self.regblock - PAGE] = self.rom_code
        self.page = bytes(altpage)
        self.sites = [(a, None, bytes([op]) + y[sym].to_bytes(2, 'little')) for a, (sym, op) in SITES.items()]
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, get):
        """The pictures of this memory -> the state page and the tile pages."""
        y = self.syms
        self.art = Art(get, self.cmap, self.fault)
        find, rec = self.art.tables(y)
        page = bytearray(PAGE)
        page[:len(self.page_code)] = self.page_code
        page[y['LOOK']:y['LOOK'] + len(find)] = find
        if y['PICS'] + len(rec) > y['ENTS'] or y['LOOK'] + len(find) > y['PICS']:
            raise ValueError('the tables do not fit')
        page[y['PICS']:y['PICS'] + len(rec)] = rec
        for i, (first, cap) in enumerate(entries(y)):
            page[y['ENTS'] + 8 * i + 4:y['ENTS'] + 8 * i + 6] = bytes((first, cap))
        self.hook_page_data = bytes(page[:0x1F80])          # not-address: its used part (hlib_pace's state at 0x1F60)
        tiles = b''.join(self.art.tiles)
        self.pages = {LIB_PAGE + i: tiles[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0') for i in range((len(tiles) + RAM - 1) // RAM * 2)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Scuba Dive patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(RAM) + bytes(ram)
        bad = T.check(_view(mem))
        if bad:
            raise ValueError('not the Scuba Dive dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(lambda a: mem[a])
        for a, _old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        from . import tailplace
        self.tail_info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(LIB_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]
        self.start_pictures = None if self.fault else _Pictures(self.art, self.cmap and (lambda: self.unpainted(mem)))

    def unpainted(self, mem):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        p = Patch(cmap={})
        p.set_art(mem.__getitem__)
        return {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}


def entries(y):
    """(first sprite, sprites) of every place: the large, the small, the diver's, the octopus's."""
    at, out = OCTO_FIRST + CAPS[3], []
    for cap, many in ((CAPS[0], y['NBIG']), (CAPS[1], y['NSMALL'])):
        for _ in range(many):
            out.append((at, cap))
            at += cap
    return out + [(DIVER_FIRST, CAPS[2]), (OCTO_FIRST, CAPS[3])]


# ---- the pictures at start-up -------------------------------------------------------------------------------------------------

BY_HAND = ('boat:1', 'boat:2')      # one and two divers on the deck: two bytes a line from another place, too few for the finder


def _boats(r, art):
    """The steps of the boats BY_HAND: the boat, the crew's bytes written into its deck as the game does, then look() for a boat: its
    gaps under SEE_THROUGH dots belong to it, a line round all, and the drawing above the water in the deck's entry."""
    end, crew = S('local.boat.end'), S('local.boat.crew')
    base = end - WIDE * ROWS
    line, col = divmod(BOAT_DECK - WIDE - base, WIDE)
    for name in BY_HAND:
        n = int(name.split(':')[1])
        left, top, img = art.box['boat', n]
        x0, y0 = left + 1, top + 1                                          # not-address: the margin of a dot
        r.mark()
        r.size(max(8 * WIDE + 2, x0 + img.shape[1]), max(ROWS + 2, y0 + img.shape[0]))
        r.read(1, base, WIDE, ROWS, x=1, y=1)
        r.keep(1 + 8 * col, 1 + line, 16, 6)                                # not-address: the deck's two bytes, six lines
        r.read(1, crew + 16 * (n - 1), 2, 6, x=1 + 8 * col, y=1 + line)     # not-address: a crew's bytes
        r.places(0x87, 0, SEE_THROUGH['boat'] - 1, 2, 4)                    # not-address: 2 a small gap, 4 a large one
        r.near(3, 3, 8)                                                     # not-address: 8 the line round it
        r.box(0, 0, r.w, ABOVE + 1, 16)                                     # not-address: 16 above the water
        r.map({1: BODY, 2: INSIDE, 4: 0, 8: OUTLINE, 12: OUTLINE, 16: 0, 17: DECK, 18: INSIDE, 20: 0, 24: OUTLINE, 28: OUTLINE})
        for _x, _y, tile in art.at[name][1]:
            bank, off = divmod(TILE * tile, startpics.BANK)
            r.dest(LIB_PAGE // 2 + bank, off)
            r.cut([(x0 + _x, y0 + _y)])


class _Pictures(startauto.Auto):
    """The finder's pictures (startauto.py), then the boats BY_HAND"""

    def __init__(self, art, plain):
        roles = RECOLOUR['roles']
        super().__init__(startauto.from_figures(art.at, roles['banks']), plain=plain, keep=GAME)
        self.art = art

    def worked(self, game, made):
        r = copy.deepcopy(super().worked(game, made))
        self.unsolved = [u for u in self.unsolved if u[0] not in BY_HAND]
        _boats(r, self.art)
        if self.plain:                                  # the paint goes behind, as for the finder's pictures
            alone, wrote = startpics.Recipe(self.view, self.bank), {}
            _boats(alone, self.art)
            maker, page = startpics.layout(alone, max({*game, *made}) + 1)
            startpics.run_page(startpics._pages({**game, **maker, **{b: bytes(startpics.BANK) for b in made}}), page, wrote)
            base = {**made, **self.plain()}
            for b in sorted(base):
                if bytes(made[b]) != bytes(base[b]):
                    startpics.changes(r, b, base[b], made[b], wrote)
        return r

    def line(self):
        return 'Recipe    : %d pictures worked out, %d dots of our own, %d by hand%s' % (
            len(self.pictures) - len(self.unsolved) - len(BY_HAND), self.own, len(BY_HAND),
            '; NOT SOLVED, carried as before: %s' % ', '.join(u[0] for u in self.unsolved) if self.unsolved else '')


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/scuba_dive_colours.json'       # a painted colour map; none yet: the colours above
TILE_BANKS, TILES = 7, 817                               # not-address: banks of tiles from LIB_PAGE on; tiles in them
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(LIB_PAGE // 2 + i for i in range(TILE_BANKS)), count=TILES, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (its margin of a dot included); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind, int(n), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the pictures."""
    d = hashlib.md5()
    for _k, _n, _a, _w, _h, data in pictures(peek):
        d.update(data)
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'scuba_dive-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or LIB_PAGE // 2 not in have:
        raise ValueError('not a Scuba Dive sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the tiles made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their tiles (figpaint): KIND:number."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    from . import tailplace
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    bad = []
    try:                                        # the plain conversion: the start-up tail by tailplace's plain alt ROM
        pa = tailplace.PlainAltrom(keep_printer_buffer=True)
        zt.convert(z80, plain, None, True, quiet=True, patch=pa, keep_printer_buffer=True)
        bad = tailplace.boot_check(plain, z80, pa) + tailplace.boot_check(plain, z80, pa, nexload=True)
        say(tailplace.line(pa.info))
    except Exception as e:
        bad = ['plain build: %s' % e]
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain) if os.path.exists(plain) else '-',
                                         'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(cmap=colour_map())
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    say(tailplace.line(patch.tail_info))
    bad2 = tailplace.boot_check(spr, z80, patch) + tailplace.boot_check(spr, z80, patch, nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    same = startpics.told(spr, patch, say)
    return not bad and not bad2 and same, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM, sites, the state page at slot 0, a tile page at slot 1)
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None):
        self.get, self.ov, self.romw, self.psite = get, {}, 0, psite or {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    def __init__(self, get, rig):
        _Ov.__init__(self, get, rig.psite)
        self.alt, self.nr, self.state, self.pages = rig.alt, rig.nm.nr, rig.state, rig.patch.pages

    def __getitem__(self, a):
        if a < PAGE:
            return self.state[a] if self.nr.get(hwaddr.NR_MMU0) == STATE else self.alt[a]
        if a < RAM:
            p = self.nr.get(MMU1, 0xFF)
            return self.alt[a] if p == 0xFF else self.pages[p][a - PAGE]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE and self.nr.get(hwaddr.NR_MMU0) == STATE:
            self.state[a] = v
        else:
            _Ov.__setitem__(self, a, v)


def _nm(speed=0):
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=speed, fast=FAST)
    nm.nr[hwaddr.NR_MMU0] = nm.nr[MMU1] = 0xFF
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T as TREG
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[TREG]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run(sim, stop, limit=4000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


class Rig:
    """The patched side of a verify run: the hook state page, the Next (patterns, attributes) and the model's figures
    (place -> (owner, picture, x, y, palette row)) persist."""

    def __init__(self, patch, mem):
        from . import simpool
        from .build import rom48
        from .sk import _rw_simulator
        self.patch, self.simpool, self.RW = patch, simpool, _rw_simulator()
        self.alt = bytearray(rom48())
        self.alt[PAGE:RAM] = patch.page
        self.state = bytearray(patch.hook_page_data.ljust(PAGE, b'\0'))
        self.psite = {a + k: b for a, _old, new in patch.sites for k, b in enumerate(new)}
        self.nm = _nm()
        self.places = entries(patch.syms)
        self.nbig = patch.syms['NBIG']
        self.figs, self.drops, self.seen = {}, 0, set()
        self.cost, self.frame_t = {}, collections.Counter()
        m = bytearray(mem)
        at = patch.setup_call
        m[at:at + len(patch.stub_extra)] = patch.stub_extra
        sim = self.RW(m, {})
        _bind(self.nm, sim)
        sim.registers[12] = VSTACK
        m[VSTACK], m[VSTACK + 1] = 0, 0
        sim.registers[24] = at
        _run(sim, 0)
        self.nm.events[:] = []

    def run(self, get, regs, pc, stop, speed=None):
        p = _OvP(get, self)
        sim = self.simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok = _run(sim, stop)
        self.last_t = self.nm.now() - t0
        return ok, p, sim

    def show(self, owner, fig):
        """fig: (picture, x, y, row). The place it takes, as the hooks choose it."""
        pic, x, y, _row = fig
        many = pic[10]
        n = {'diver': len(self.places) - 2, 'octopus': len(self.places) - 1}.get(pic[0])
        if n is None:
            n = next((i for i, f in self.figs.items() if f[0] == owner), None)
            if n is not None and self.places[n][1] < many:
                del self.figs[n]
                n = None
            if n is None:
                small = range(self.nbig, len(self.places) - 2) if many <= CAPS[1] else ()
                n = next((i for i in (*small, *range(self.nbig)) if i not in self.figs), None)
            if n is None:
                self.drops += 1
                return
        left, top, across, down = x + pic[7], y + pic[8], pic[9], pic[10] // pic[9]
        if any(-32 <= left + 16 * i < VIEW for i in range(across)) and any(-32 <= top + 16 * j < VIEW for j in range(down)):
            self.figs[n] = (owner, *fig)
        else:                               # no sprite in the play area: the place is free again
            self.figs.pop(n, None)

    def hide(self, owner):
        for n in [i for i, f in self.figs.items() if f[0] == owner]:
            del self.figs[n]

    def expected(self, art):
        """The play area's sprite entries the model's figures make (0: none), the higher sprite numbers in front."""
        np = _np()
        out = np.zeros((VIEW, VIEW), 'uint8')
        for n in sorted(self.figs, key=lambda i: self.places[i][0]):
            _o, pic, x, y, row = self.figs[n]
            left, top, img = art.box[pic[0], pic[1]]
            paste(out, x + left, y + top, edged(img, x + left, y + top), row)
        return out


def edged(img, x, y):
    """A picture at x, y as it must show: a dot of its margin shows only beside (up, down, left or right) a dot of its body
    that is itself in the play area."""
    np = _np()
    h, w = img.shape
    view = (np.arange(w) + x >= 0) & (np.arange(w) + x < VIEW) & ((np.arange(h) + y >= 0) & (np.arange(h) + y < VIEW))[:, None]
    body = np.pad((img > 0) & (img != OUTLINE) & view, 1)
    beside_ = body[:-2, 1:-1] | body[2:, 1:-1] | body[1:-1, :-2] | body[1:-1, 2:]
    return np.where((img == OUTLINE) & ~beside_, 0, img)


def paste(out, x, y, img, row):
    np = _np()
    h, w = img.shape
    y0, y1, x0, x1 = max(0, -y), min(h, VIEW - y), max(0, -x), min(w, VIEW - x)
    if y0 < y1 and x0 < x1:
        q = img[y0:y1, x0:x1]
        part = out[y + y0:y + y1, x + x0:x + x1]
        np.copyto(part, q | row << 4, where=q > 0)


def shown(nm):
    """The shown sprites composed as the Next does (sprite 127 on top unless NEXTREG 0x15 bit 6), in the clip window."""
    np = _np()
    out = np.zeros((VIEW, VIEW), 'uint8')
    for a in reversed(nm.attrs) if nm.nr.get(0x15, 0) & 0x40 else nm.attrs:
        if a[3] & 0x80:
            n = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
            p = np.frombuffer(bytes(nm.pattern[n * TILE:n * TILE + TILE]), 'uint8').reshape(16, 8)
            img = np.empty((16, 16), 'uint8')
            img[:, 0::2], img[:, 1::2] = p >> 4, p & 15
            paste(out, (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32, img, a[2] >> 4)
    return out


def _orig(get, regs, pc, stop):
    from . import simpool
    from skoolkit.simulator import Simulator
    o = _Ov(get)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    ok = _run(sim, stop)
    return ok, o, sim


def _signed(v):
    return v - 256 if v & 128 else v


def plotted(art, get, kind, R):
    """What the game is about to draw, read from the bytes it will plot -> (picture, x, y, palette row) or None: the picture whose
    bytes, shifted by 0-8 dots across and down, are the plotted buffer."""
    ix, iy = R[8] << 8 | R[9], R[10] << 8 | R[11]
    if kind == 'octopus':
        a, at = R[4] << 8 | R[5], get(OCTO_AT) | get(OCTO_AT + 1) << 8
        pic = next((p for p in art.pics if p[2] == a and p[0] == 'octopus'), None)
        return pic and (pic, 8 * ((at & 31) + 2), 8 * ((at >> 8 & 24) + (at >> 5 & 7)), ROW_OF['octopus'])
    g = lambda o: get((ix + o) & 0xFFFF)
    if kind == 'plot':
        h = lambda o: get((iy + o) & 0xFFFF)
        img, w, lines, col, row, size = R[6] << 8 | R[7], h(7), 8 * h(9), h(2), h(3), h(6) * h(11)
        ink = g(4) ^ WATER
        ink = ink & 7 | (ink & 0x40) >> 3
    else:
        img, w, lines, col, row, size, ink = iy, 3, 24, g(0), g(1), 32, ROW_OF['diver']     # not-address: the diver's frame
    a = ((g(11) | g(12) << 8) - size) & 0xFFFF
    pic = art.of.get((a, bytes(get((a + i) & 0xFFFF) for i in range(size))))
    if pic is None or w < pic[3]:
        return None
    buf = int.from_bytes(bytes(get((img + i) & 0xFFFF) for i in range(w * lines)), 'big')
    v = 0
    for j in range(lines):
        v = v << 8 * w | (int.from_bytes(pic[5][j * pic[3]:(j + 1) * pic[3]], 'big') << 8 * (w - pic[3]) if j < pic[4] else 0)
    for dy in range(9):                     # not-address: dots
        for dx in range(9):
            if v >> dx + 8 * w * dy == buf:
                return pic, 8 * _signed(col) + dx, 8 * _signed(row) + dy, ink
    return None


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

NOT_SHOWN = 'a figure for a pass without its picture!'


def _stop(kind, pc, get, R):
    if kind == 'plot':
        return get(R[12]) | get((R[12] + 1) & 0xFFFF) << 8      # the plotter's return address
    return STOPS[pc]


def event(rig, pc, get, R, c, ex, kind, speed=None, art=None):
    """One hook event from the live state: original and patched to the meeting point, compared, then the layer."""
    np, art = _np(), art or rig.patch.art
    stop = _stop(kind, pc, get, R)
    y = rig.patch.syms
    left_out = rig.state[y['V_DROP']] + rig.state[y['V_MISS']]
    ok1, o, so = _orig(get, R, pc, stop)
    ok2, p, sp = rig.run(get, R, pc, stop, speed)
    t0 = so.registers[25] - R[25]
    c['T original'] += t0
    c['T build'] += rig.last_t
    st = rig.cost.setdefault(kind, {'calls': 0, 'T': 0.0, 'worst T': 0.0})
    st['calls'] += 1
    st['T'] += rig.last_t - t0
    st['worst T'] = max(st['worst T'], rig.last_t - t0)
    fl = []
    if not ok1 or not ok2:
        fl.append('no return (%s %s)' % (ok1, ok2))
    ro, rp = so.registers, sp.registers
    for i in CMP:
        if ro[i] != rp[i]:
            fl.append('register %d %02X/%02X' % (i, ro[i], rp[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if rig.nm.nr[MMU1] != 0xFF or rig.nm.nr[hwaddr.NR_MMU0] != 0xFF:
        fl.append('ROM not mapped back')
    for a in set(o.ov) | set(p.ov):
        if o[a] != p[a] and not 0 < (ro[12] - a) & 0xFFFF <= 64:        # not-address: bytes below the stack
            fl.append('memory %04X %02X/%02X' % (a, o[a], p[a]))
            if len(fl) > 8:
                break
    ix = R[8] << 8 | R[9]
    if kind in HIDES:
        rig.figs = {}
    elif kind != 'octopus' and not get((ix + 13) & 0xFFFF) & 1:
        rig.hide(ix)
    else:
        fig = plotted(art, get, kind, R)
        if fig is None:
            fl.append('no picture of the game explains the plotted bytes')
        else:
            rig.show('octopus' if kind == 'octopus' else ix, fig)
            c['kind ' + fig[0][0]] += 1
            rig.seen.add(fig[0][:2])
            c['pictures seen'] = len(rig.seen)
    now = rig.state[y['V_DROP']] + rig.state[y['V_MISS']]
    if now != left_out:
        c[NOT_SHOWN] += 1
        fl.append('a figure left out')
    want, vis = rig.expected(art), shown(rig.nm)
    if (vis != want).any():
        at = np.argwhere(vis != want)
        fl.append('shown sprites differ in %d dots of %d, first %s' % (len(at), int((want > 0).sum()), ', '.join(
            '%d,%d want %02X got %02X' % (x, yy, want[yy, x], vis[yy, x]) for yy, x in at[:3])))
    c['%ss checked' % kind] += 1
    c['sprite dots compared'] += int((want > 0).sum())
    c['most figures'] = max(c['most figures'], len(rig.figs))
    c['most sprites'] = max(c['most sprites'], sum(1 for a in rig.nm.attrs if a[3] & 0x80))
    if rig.nm.c.get('upload into a shown pattern!'):
        fl.append('upload into a shown pattern')
        rig.nm.c['upload into a shown pattern!'] = 0
    if fl:
        k = '%s mismatch!' % kind
        c[k] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['frames'], hex(pc), fl[:6]))
    return not fl


VC_EVERY = 25                   # not-address: frames between visible colour cell checks
BARE_FRAMES = 2500              # not-address: frames of the broken build that must leave colour cells bare


class Checker:
    """The listener of a replay: every hook event checked, the visible colour cells at frame ends."""

    def __init__(self, patch, collect=0, abort=False, art=None):
        self.patch, self.collect, self.abort, self.art = patch, collect, abort, art
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
        self.rig, self.painted, self.busy = None, {}, None

    def on_pc(self, pc, sim):
        R = sim.registers
        if pc == ATTR_STORE:
            a = R[6] << 8 | R[7]
            if R[0] == WATER:
                self.painted.pop(a, None)
            else:
                self.painted[a] = R[0]
            return
        if pc in (PLOT_DRAWN, DIVER_DONE):
            self.busy = None
            return
        m, kind, c = sim.memory, KINDS[pc], self.c
        self.busy = {'plot': 'figure', 'diver': 'figure', 'scene': 'scene'}.get(kind)
        if self.rig is None:
            self.rig = Rig(self.patch, bytes(m))
        R = list(R)
        if len(self.states[kind]) < self.collect:
            self.states[kind].append((pc, R, bytes(m)))
        if not event(self.rig, pc, m.__getitem__, R, c, self.ex, kind, art=self.art) and self.abort:
            raise _Abort()

    def frame_end(self, sim):
        c = self.c
        c['frames'] += 1
        if c['frames'] % VC_EVERY or self.rig is None:
            return
        if self.busy:                       # a figure or the scene half drawn on the ULA
            c['visible checks left out'] += 1
        else:
            visible_cells(sim.memory, self.rig, self.painted, c)


class _Abort(Exception):
    pass


PCS = tuple(KINDS) + (ATTR_STORE, PLOT_DRAWN, DIVER_DONE)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, abort=False, art=None):
    """Replay the original -> (Counter, examples, states); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, abort, art)
    c = chk.c

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not c['frames'] % 500:              # not-address: frames between progress lines
            progress(c['frames'])
    try:
        _n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
        if err:
            c['replay stopped!'] += 1
            chk.ex['replay stopped!'].append(err)
    except _Abort:
        c['aborted at first failure'] += 1
    if chk.rig is not None:
        y = patch.syms
        c['drops (hooks)'], c['drops (model)'] = chk.rig.state[y['V_DROP']], chk.rig.drops
        verify.cost = pace_lines(chk.rig, c)
    return c, chk.ex, chk.states


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's), waits included."""
    return checker.c['T original'], checker.c['T build']


def visible_cells(m, rig, painted, c):
    """Visible colour proof at a frame end: every colour cell in the play area that still holds a colour the figure
    colour writer (0xB72D) set; each set ULA pixel there is either under a shown sprite pixel (the sprite's colour
    shows) or shows the cell ink, the figure colour. A cell with such an uncovered pixel still shows a figure colour."""
    vis = shown(rig.nm)
    for a, val in list(painted.items()):
        if m[a] != val:
            del painted[a]
            continue
        cx, cy = (a - hwaddr.ATTR) % 32, (a - hwaddr.ATTR) // 32
        if cx >= 24 or cy >= 24:
            continue
        c['visible colour cells checked'] += 1
        ink = [(cx * 8 + k, y) for y in range(cy * 8, cy * 8 + 8) for k in range(8)
               if m[hwaddr.SCREEN + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + cx] >> (7 - k) & 1]
        bare = sum(1 for x, y in ink if not vis[y, x])
        if ink:
            c['visible colour cells figure-coloured in the original'] += 1
        if bare:
            c['visible colour cells holding a figure colour'] += 1
            c['visible ink pixels in a figure colour'] += bare


def pace_lines(rig, c):
    """The pace numbers from the replay's hook events (3.5 MHz T, the hook's time over the original's)."""
    out, frames = [], max(c['frames'], 1)
    for kind, st in sorted(rig.cost.items()):
        n = st['calls']
        out.append('%s: %.2f calls a frame, %.0f T a call over the original (worst %.0f)' % (kind, n / frames, st['T'] / n, st['worst T']))
    tot = c['T build'] - c['T original']
    out.append('added %.0f T a frame on average (of 69888): pace estimate %.4f (unrounded, CPU-paced game)' % (
        tot / frames, 69888.0 * frames / (69888.0 * frames + tot)))
    return out


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def _hide_run(patch, pc, state, speed):
    """hooklib.hide_cases' run: a hide hook at pc from a captured state with every sprite shown first."""
    _, R, mem = state
    rig = Rig(patch, mem)
    for n in range(128):
        rig.nm.attrs[n][:] = [64, 64, 0x70, 0xC0 | n >> 1, 0x80 | (n & 1) << 6]
    rig.nm._shown = None
    c, ex = collections.Counter(), collections.defaultdict(list)
    R = list(R)
    R[24] = pc
    ok = event(rig, pc, mem.__getitem__, R, c, ex, KINDS[pc], speed)
    fl = [str(v) for v in ex.values()] if not ok else []
    if rig.nm.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored')
    return fl, [n for n, a in enumerate(rig.nm.attrs) if a[3] & 0x80]


def _put(rig, art, state, pic, x, y, owner, row=WATER):
    """The hook alone, from a captured draw, for this picture at x, y with a record at `owner`: the shown layer against the model's."""
    pc, R, mem = state
    R, mem = list(R), bytearray(mem)
    ix, iy = owner, R[10] << 8 | R[11]
    R[8], R[9] = ix >> 8, ix & 255
    if KINDS[pc] == 'octopus':
        R[4], R[5] = pic[2] >> 8, pic[2] & 255
        at = OCTO_AT
        x, y = 8 * ((mem[at] & 31) + 2), 8 * ((mem[at + 1] & 24) + (mem[at] >> 5))
        owner = 'octopus'
    else:
        dx, dy = x & 7, y & 7
        col, line = x - dx >> 3 & 255, y - dy >> 3 & 255
        end = pic[2] + pic[3] * pic[4]
        for o, v in ((0, col), (1, line), (2, dx), (3, dy), (4, (row & 7 | (row & 8) << 3) ^ WATER), (11, end & 255), (12, end >> 8), (13, 3), (17, 0), (18, 0)):
            mem[ix + o] = v
        if KINDS[pc] == 'plot':
            mem[iy + 2], mem[iy + 3] = col, line
        if pic[0] == 'boat':
            mem[pic[2]:end] = pic[5]
    if pic[0] in ROW_OF:
        row = ROW_OF[pic[0]]
    ok = rig.run(mem.__getitem__, R, pc, pc + 9 if KINDS[pc] != 'octopus' else pc + 3)[0]       # not-address: past the choice
    rig.state[0x1F52:0x1F57] = bytes(5)     # not-address: the window this opened is never closed here
    rig.nm.nr[7] = 0
    rig.show(owner, (pic, x, y, row))
    return ok and not (shown(rig.nm) != rig.expected(art)).any()


FREE_RECORDS = 0xF800                       # not-address: verifier memory for made-up records


def unit_tests(patch, states, neg=None, art=None):
    """Every collected event again at the four incoming clocks from a fresh hook state (the caller's speed back); every hide hook
    from captured states with all 128 sprites shown (hooklib.hide_cases); every picture of the game at a place of its own, at the
    edges and past them; figures over each other (order) and more large ones than there are places."""
    u, art = collections.Counter(), art or patch.art

    def count(name, ok):
        u['%s %s' % (name, 'ok' if ok else 'FAIL!')] += 1
    if not states.get('octopus') and states.get('plot'):        # none in these frames: the drawer called from a plot's state
        _pc, R, mem = states['plot'][0]
        R, mem, at = list(R), bytearray(mem), OCTO_AT
        R[4], R[5] = S('local.octo.first') >> 8, S('local.octo.first') & 255
        mem[at], mem[at + 1] = 0x46, 0x48                       # row 10, column 6
        states = dict(states, octopus=[(OCTO, R, bytes(mem))])
    for kind in ('plot', 'diver', 'octopus'):
        for pc, R, mem in states.get(kind, []):
            for speed in (0, 1, 2, 3):
                rig = Rig(patch, mem)
                ok = event(rig, pc, mem.__getitem__, R, collections.Counter(), collections.defaultdict(list), kind, speed, art)
                count('%s speed %d' % (kind, speed), ok and rig.nm.nr.get(7, 0) & 3 == speed)
    names = {'scene': {SCENE: 'scene'}, 'clear': {CLEAR: 'clear'}, 'cls': {a: 'cls %d' % i for i, a in enumerate(CLS)}}
    for kind in HIDES:                          # each hide hook from its own kind's states (the ROM CLS needs its
        hs = states.get(kind, [])               # caller's system variables: another state can loop in the ROM)
        if hs:
            u.update(hooklib.hide_cases(hs, names[kind], lambda pc, s, sp: _hide_run(patch, pc, s, sp), per_site=2))
        else:
            u['hide cases: no %s state collected FAIL!' % kind] += 1
    use = {k: next((s for s in states.get(k, []) if k == 'octopus' or s[2][(s[1][8] << 8 | s[1][9]) + 13] & 1), None) for k in ('plot', 'diver', 'octopus')}
    if not use['plot'] or not use['diver']:
        u['no draw state collected FAIL!'] += 1
        return u
    site = lambda pic: use[{'diver': 'diver', 'octopus': 'octopus'}.get(pic[0], 'plot')]
    rig = Rig(patch, use['plot'][2])
    for i, pic in enumerate(art.pics):          # one record a picture: places change hands, patterns are loaded anew
        s = site(pic)
        if s:
            count('picture', _put(rig, art, s, pic, 9 + 5 * i % 120, 11 + 7 * i % 140, FREE_RECORDS + 32 * (i % 3), 1 + i % 15))
    big = [p for p in art.pics if p[10] == CAPS[0]]
    small, diver = next(p for p in art.pics if p[10] <= 2), next(p for p in art.pics if p[0] == 'diver')
    for pic in (big[0], small, diver):
        rig = Rig(patch, use['plot'][2])
        for x in (-60, -57, -33, -9, -1, 0, 131, 170, 185, 191, 192, 193, 230, 700, -700):
            for y in (-40, -17, -3, 100, 170, 189, 192, 193, 400):
                count('edge', _put(rig, art, site(pic), pic, x, y, FREE_RECORDS))
    wide = max(art.pics, key=lambda p: (p[9], p[0] == 'shark'))       # the widest: every place across both edges
    rig = Rig(patch, use['plot'][2])
    for x in (*range(-56, 2), *range(140, 196)):
        count('edge', _put(rig, art, site(wide), wide, x, 100, FREE_RECORDS))
    rig = Rig(patch, use['plot'][2])
    for i, pic in enumerate((small, big[0], small, big[-1], diver, big[3])):
        count('order', _put(rig, art, site(pic), pic, 60 + i, 60 + i, FREE_RECORDS + 32 * i, 1 + i))
    rig = Rig(patch, use['plot'][2])
    for i in range(rig.nbig + 1):
        count('places', _put(rig, art, use['plot'], big[i % len(big)], 4 * i, 12 * i, FREE_RECORDS + 32 * i, 2))
    count('places', rig.drops == 1 == rig.state[patch.syms['V_DROP']])
    return u


NOP3 = bytes(3)
NEGATIVES = (('plot shows nothing', dict(poke={'neg_plot': NOP3})), ('diver shows nothing', dict(poke={'neg_diver': NOP3})),
             ('octopus shows nothing', dict(poke={'neg_octo': NOP3})), ('scene leaves the sprites', dict(poke={'neg_scene': NOP3})),
             ('R not kept', dict(poke={'R': None})), ('the record\'s colour not used', dict(poke={('neg_colour', 1): b'\x07'})),
             ('back figures in front', dict(poke={('neg_depth', 3): b'\x41'})), ('the gaps filled', dict(fault='gaps filled')),
             ('no outline', dict(fault='no outline')),
             ('margin dots left at the edges', dict(poke={('trim', 0): b'\xc9'})))


def applied(patch, z80):
    """The patch with the pictures of this snapshot."""
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(patch, z80):
    out = []
    for n, kw in NEGATIVES:
        kw = dict(kw)
        if kw.get('poke') == {'R': None}:       # LD E,KR -> LD E,KR - 1, the first in the hooks
            kw['poke'] = {('e_plot', patch.rom_code.index(b'\x1e\x0e') + 1): b'\x0d'}
        out.append((n, applied(Patch(prof=patch.prof, **kw), z80)))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('every %d frames, each play-area colour cell still holding a colour the figure colour writer 0xB72D set: each set ULA pixel '
              'there under a shown sprite pixel (the sprite colour shows) or not (the cell ink, a figure colour, shows); frames ending '
              'inside the scene drawer or a figure\'s draw loop left out (the ULA is half drawn)' % VC_EVERY)


def _verify_rec(patch, z80, r, quick, say, first):
    from . import visiblecheck
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    pace = list(getattr(verify, 'cost', []))
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    vis = [c['visible colour cells ' + k] for k in ('checked', 'holding a figure colour', 'figure-coloured in the original')]
    if first:
        e = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
        say('Visible   : %s, %d cells checked, %d still showing a figure colour (%d ink pixels), %d in the original' % (
            e.get('status'), vis[0], vis[1], c['visible ink pixels in a figure colour'], vis[2]))
        if e.get('status') == 'fail':
            fails['visible colour cells still showing a figure colour'] = vis[1]
    if not c['plots checked'] or not c['divers checked']:
        fails['a plot or diver event never reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        outcome = {}
        for n, q in negative_patches(patch, z80):
            bad = sorted(k for k in unit_tests(q, states, art=patch.art) if k.endswith('FAIL!'))
            outcome[n] = bool(bad)
            say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0] if bad else 'MISSED'))
        # the cells the game colours for a figure stay in memory (it reads them back); nothing of that colour may show
        q = applied(Patch(prof=patch.prof, poke={'neg_plot': NOP3}), z80)
        n = "a figure's colour left showing on the cells"
        cells = verify(q, r, stop=BARE_FRAMES, art=patch.art)[0]['visible colour cells holding a figure colour']
        outcome[n] = cells > 0
        say('Negative  : %s -> %s' % (n, 'caught (%d cells)' % cells if cells else 'MISSED'))
        runchecks.negatives(runchecks.RUN, outcome)
        missed = [n for n, ok in outcome.items() if not ok]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(outcome) - len(missed), len(outcome)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')))
    say('Verify    : %s  %d frames, %d plots, %d diver plots, %d octopus draws, %d scenes, %d clears, %d ROM clears; %d sprite dots; most figures %d, '
        'most sprites %d; %s; figures for a pass without their picture: %d -> %s' % (
            os.path.basename(str(r)), c['frames'], c['plots checked'], c['divers checked'], c['octopuss checked'], c['scenes checked'], c['clears checked'],
            c['clss checked'], c['sprite dots compared'], c['most figures'], c['most sprites'],
            ', '.join('%s %d' % (k, c['kind ' + k]) for k in KIND_NAMES), c[NOT_SHOWN], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for line in pace:
        say('Pace      : %s' % line)
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : scuba_dive (figures as ready-made sprites at the plotters\' draw-or-erase choice, ULA kept)')
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d, %d tiles' % (len(patch.art.pics), len(patch.art.tiles)))
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(outs, f, indent=1)
    rz = list(a.rzx or [])
    if not rz:                                  # a rebuild (records, mkrecord): the build and its boot checks only
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, z80, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
