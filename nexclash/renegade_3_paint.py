"""Renegade III Enhanced colours (games/renegade_3.md "Version 1.1") and the 1.2 default figures ("Version 1.2").

A colour map read from the painting sheet (keys 'shared:ADDR' for the player and the time capsule, 'zoneZ:ADDR' for
zone Z's figures; ADDR the (mask, graphic) pair's mask byte, bit 0 the leftmost pixel; values index the sheet
palette SHEET_MASTER) becomes the Enhanced set's private data: palettes, body masks, the zone colour ranges, the pen
map and the pen pages asm/renegade_3_hooks.asm (ENHANCED) converts with. The game's own banks are never touched: an
empty map is the 1.0 build.

The figures are the entries of each zone's figure table ($E676, 55 slots: address, lines, bytes); a zone's graphics
come from the stream its loader ($60BF, $6129) copies to $AA00 and $D800 from banks 1, 3, 4 and 6.
"""
import hashlib

# The loader's stream: banks 1, 3, 4, 6 from their start; per zone the $AA00 block then the $D800 block.
STREAM_BANKS = (1, 3, 4, 6)
BLOCKS = ((0x0B50, 0x2400), (0x0A24, 0x2000), (0x1018, 0x2500), (0x0FAA, 0x2800))
TABLE, SLOTS = 0xE676, 55
# The sheet palette (index -> master byte; 0 = the sheet's grey, no colour), as the approved painting's layout.
SHEET_MASTER = (None, 0, 132, 160, 214, 196, 68, 100, 136, 177, 168, 200, 208, 250, 245, 249, 232, 236, 240, 244, 148,
                180, 218, 184, 254, 253, 84, 124, 12, 48, 20, 186, 157, 18, 22, 95, 41, 5, 9, 114, 82, 46, 87, 51, 73,
                146, 42, 2, 101, 166, 162, 206, 182, 255)
KEYS = 'v1 shared/zone:mask-address uppercase hex, leftmost bit 0, mask then gfx'
BLACK = 0
PAGE0 = 26                      # the first pen page (bank 13)
PMAP_OFF, WCODE_OFF = 0x1500, 0x1600     # in the work page (asm PMAP, wcode)
COLR_OFF = 0x1200


def zone_row(zone):
    """The zone whose figures and colours a G_ZONE value uses (asm tile_e and colour): 4 as 3, above 4 as 0."""
    return zone if zone < 4 else 3 if zone == 4 else 0


def key(zk, a):
    return '%s:%04X' % (zk, a)


def master9(m):
    """Master byte -> the 9-bit colour the Next shows."""
    return m << 1 | (1 if m & 3 else 0)


class Game:
    """The game's figures from 128K banks {0..7: 16384 bytes} (a start snapshot's or a build's: the graphics and
    the stream are never patched)."""

    def __init__(self, banks):
        stream = b''.join(bytes(banks[b]) for b in STREAM_BANKS)
        base = bytes(0x4000) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0])
        self.views, pos = {}, 0
        for z, (n1, n2) in enumerate(BLOCKS):
            v = bytearray(base)
            v[0xAA00:0xAA00 + n1] = stream[pos:pos + n1]
            pos += n1
            v[0xD800:0xD800 + n2] = stream[pos:pos + n2]
            pos += n2
            self.views[z] = bytes(v)
        self.ends = {z: (0xAA00 + n1, 0xD800 + n2) for z, (n1, n2) in enumerate(BLOCKS)}

    def geometry(self):
        return hashlib.md5(b''.join(self.views[z][TABLE:TABLE + 4 * SLOTS] for z in range(4))).hexdigest()

    def inputs_md5(self):
        """Every byte the keys and the colour data derive from: the shared graphics and each zone's blocks."""
        h = hashlib.md5(self.views[0][0x6852:0x8000])
        for z, (n1, n2) in enumerate(BLOCKS):
            h.update(self.views[z][0xAA00:0xAA00 + n1] + self.views[z][0xD800:0xD800 + n2])
        return h.hexdigest()

    def shapes(self):
        """[{zk, z, a, w, h}]: every figure table entry, the shared ones (below $8000) once."""
        out, seen = [], set()
        for z in range(4):
            v = self.views[z]
            for i in range(SLOTS):
                p = TABLE + 4 * i
                a, h, w = v[p] | v[p + 1] << 8, v[p + 2], v[p + 3]
                if not a:
                    continue
                zk = 'shared' if a < 0x8000 else 'zone%d' % z
                if (zk, a, w, h) in seen:
                    continue
                seen.add((zk, a, w, h))
                end = a + 2 * w * h
                if zk == 'shared':
                    ok = 0x6852 <= a and end <= 0x8000
                else:
                    e1, e2 = self.ends[z]
                    ok = 0xAA00 <= a and end <= e1 or 0xD800 <= a and end <= e2
                if not (ok and 0 < w <= 8 and 0 < h <= 64 and not a & 1):
                    raise ValueError('zone %d slot %d: figure %04X %dx%d outside the zone graphics' % (z, i, a, w, h))
                out.append(dict(zk=zk, z=z, a=a, w=w, h=h))
        return out

    def pair(self, zk, a):
        v = self.views[0 if zk == 'shared' else int(zk[4:])]
        return v[a], v[a + 1]

    def pixels(self, s):
        """[(pair address, bit, code)] of a shape: code 1 ink, 2 body, 0 transparent (the blit's rule)."""
        out = []
        for i in range(s['w'] * s['h']):
            a = s['a'] + 2 * i
            m, g = self.pair(s['zk'], a)
            for b in range(8):
                bit = 0x80 >> b
                out.append((a, b, 1 if g & bit else 0 if m & bit else 2))
        return out


def default_master(zone, a):
    """The 1.0 colour of a figure's body (renegade_3.KINDS by kind_of): the colour an unpainted pixel keeps."""
    from . import renegade_3 as r3
    return r3.spectrum9(r3.KINDS[r3.kind_of(zone, a)][1]) >> 1


class Colours:
    """A colour map against the game's figures: each body pixel's colour, the palette banks and the pens."""

    def __init__(self, game, cmap):
        self.game, self.cmap = game, {k: v for k, v in (cmap or {}).items() if k != 'palette'}
        self.shapes = game.shapes()
        codes = {}
        for s in self.shapes:
            for a, b, code in game.pixels(s):
                codes[(key(s['zk'], a), b)] = code
        self.pairs = {k for k, b in codes}         # every pair a shape draws (the verifier's model refuses others)
        for k, v in self.cmap.items():
            zk, _, addr = k.partition(':')
            try:
                a = int(addr, 16)
            except ValueError:
                a = -1
            if (k, 0) not in codes:
                raise ValueError('colour key %s is not a Renegade III figure byte' % k)
            m, g = game.pair(zk, a)
            if v[0] != (m << 8 | g) or v[1] != 'mask/gfx':
                raise ValueError('colour key %s holds %r/%s, the game %04X/mask/gfx' % (k, v[0], v[1], m << 8 | g))
            if len(v) > 3 and v[3]:
                raise ValueError('colour key %s: transparent paint (holes stay as the game draws them)' % k)
            for b, n in enumerate(v[2]):
                if not 0 <= n < len(SHEET_MASTER):
                    raise ValueError('colour key %s: index %d outside the sheet palette' % (k, n))
                if n and codes[(k, b)] != 2:
                    raise ValueError('colour key %s bit %d: paint on %s (only the body is painted)' % (
                        k, b, 'ink' if codes[(k, b)] == 1 else 'a transparent pixel'))
        # every body pixel's colour; shapes that share a pair keep one bank
        self.colour = {}                    # (key, bit) -> master byte
        parent = list(range(len(self.shapes)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        owner = {}
        self.used = []
        for i, s in enumerate(self.shapes):
            zone = s['z'] if s['zk'] != 'shared' else 0
            dflt = default_master(zone, s['a'])
            cols = {BLACK}
            for a, b, code in game.pixels(s):
                k = key(s['zk'], a)
                j = owner.setdefault(k, i)
                if j != i:
                    parent[find(i)] = find(j)
                if code != 2:
                    continue
                n = self.nibble(k, b)
                c = SHEET_MASTER[n] if n else dflt
                if self.colour.setdefault((k, b), c) != c:
                    raise ValueError('%s bit %d: two shapes give it different colours' % (k, b))
                cols.add(c)
            self.used.append(cols)
        groups = {}
        for i in range(len(self.shapes)):
            groups.setdefault(find(i), []).append(i)
        # pack the groups into palette banks of 15 opaque colours (black is pen 1 in every bank)
        banks, self.bank_of = [], {}
        order = sorted(groups.values(), key=lambda g: (-len(set().union(*(self.used[i] for i in g))), g[0]))
        for g in order:
            cols = set().union(*(self.used[i] for i in g))
            if len(cols) > 15:
                s = self.shapes[g[0]]
                raise ValueError('%s %04X: %d colours, a palette holds 15' % (s['zk'], s['a'], len(cols)))
            fits = [(len(cols - bk), n) for n, bk in enumerate(banks) if len(cols | bk) <= 15]
            if fits:
                n = min(fits)[1]
                banks[n] |= cols
            else:
                n = len(banks)
                banks.append(set(cols))
            for i in g:
                self.bank_of[i] = n
        if len(banks) > 16:
            raise ValueError('%d palette banks: the sprites have 16' % len(banks))
        self.pens = [{c: p for p, c in enumerate([BLACK] + sorted(bk - {BLACK}), 1)} for bk in banks]
        self.banks = banks

    def nibble(self, k, b):
        e = self.cmap.get(k)
        return e[2][b] if e else 0

    def palette_bytes(self):
        """256 sprite palette entries as NR $44 pairs: bank n = offset n, pen 1 black, pens 2-15 its colours."""
        out = bytearray(512)
        for n, pens in enumerate(self.pens):
            for c, p in pens.items():
                i = 16 * n + p
                out[2 * i], out[2 * i + 1] = c, 1 if c & 3 else 0
        return bytes(out)

    def palette_want(self):
        """{palette index: 9-bit colour} the setup must write (the verifier)."""
        return {16 * n + p: master9(c) for n, pens in enumerate(self.pens) for c, p in pens.items()}

    def ranges(self, z):
        """Zone row z's colour ranges [(first, last, bank)] by graphic address: runs of shapes in one bank."""
        mine = sorted((s['a'], s['a'] + 2 * s['w'] * s['h'] - 1, self.bank_of[i]) for i, s in enumerate(self.shapes)
                      if s['zk'] in ('shared', 'zone%d' % z))
        runs = []
        for a, end, n in mine:
            if runs and runs[-1][2] == n:
                runs[-1][1] = max(runs[-1][1], end)
            elif runs and a <= runs[-1][1]:
                raise ValueError('zone %d: shape %04X overlaps a shape of another palette' % (z, a))
            else:
                runs.append([a, end, n])
        if len(runs) > 15:
            raise ValueError('zone %d: %d colour ranges, the table holds 15' % (z, len(runs)))
        return [tuple(r) for r in runs]

    def pen_pages(self):
        """{(zone key, 4K quarter): 8192 bytes} of pens: pair A's 8 pens (4 bytes, left pixel high) at 2 A AND $1FFF."""
        pages = {}
        for i, s in enumerate(self.shapes):
            pens = self.pens[self.bank_of[i]]
            for n in range(s['w'] * s['h']):
                a = s['a'] + 2 * n
                k = key(s['zk'], a)
                page = pages.setdefault((s['zk'], a >> 12), bytearray(8192))
                at = (a << 1) & 0x1FFF
                m, g = self.game.pair(s['zk'], a)
                for b in range(8):
                    bit = 0x80 >> b
                    if g & bit or m & bit:
                        continue
                    p = pens[self.colour[(k, b)]]
                    sh = 0 if b & 1 else 4
                    old = page[at + (b >> 1)] >> sh & 15
                    if old not in (0, p):
                        raise ValueError('%s bit %d: two pens' % (k, b))
                    page[at + (b >> 1)] |= p << sh
        return pages


class Enhanced:
    """The Enhanced set's data for a game: {page: 8192 bytes} of pens, the work page changes, the palette."""

    every_pixel = False             # the map paints bodies only: ink stays black
    def __init__(self, game, cmap):
        self.cmap = cmap
        self.colours = Colours(game, cmap)
        self._pages(self.colours.pen_pages())

    def _pages(self, pp):
        shared = sorted(q for zk, q in pp if zk == 'shared')
        order = [('shared', q) for q in shared] + sorted(k for k in pp if k[0] != 'shared')
        self.page_of = {k: PAGE0 + n for n, k in enumerate(order)}
        self.zero_page = PAGE0 + len(order)
        self.pages = {self.page_of[k]: bytes(pp[k]) for k in order}
        self.pages[self.zero_page] = bytes(8192)
        zq = {q for zk, q in pp if zk != 'shared'}
        if set(shared) & zq:
            raise ValueError('shared and zone graphics in one 4K')

    def want9(self, zone, gfx, a, b, ink):
        """The 9-bit colour the model expects of pair a's opaque bit b in G_ZONE zone: ink black, a body pixel its
        painted colour or, unpainted, the figure's 1.0 colour (the verifier)."""
        return 0 if ink else master9(expected_colours(self.cmap, zone, gfx, a, b))

    def check_byte(self, page, rom):
        """A byte of the pen page that tells it from the ROM in slot 1 (rom: the hook page the alt ROM images hold at
        $2000 up, the tail's saved bytes left out): the page's 0 where the ROM is not 0. -> (address, value)."""
        data = self.pages[page]
        for o in range(0x100, len(rom)):
            if rom[o] and not data[o]:
                return 0x2000 + o, 0
        raise ValueError('pen page %d: no check byte' % page)

    def pmap(self, rom):
        """4 zone rows x 16 4Ks: (page, check address, check value), 4 bytes each (asm PMAP)."""
        out = bytearray(256)
        for z in range(4):
            for q in range(16):
                p = self.page_of.get(('shared', q)) or self.page_of.get(('zone%d' % z, q)) or self.zero_page
                a, v = self.check_byte(p, rom)
                out[64 * z + 4 * q:64 * z + 4 * q + 4] = bytes([p, a & 255, a >> 8, v])
        return bytes(out)

    def work(self, work, wcode, rom):
        """The 1.0 work page -> the Enhanced one: body masks, the colour ranges by palette bank, PMAP, the code.
        rom: the hook page's code below the tail's saved bytes (the check bytes)."""
        w = bytearray(work)
        for j in range(4):
            hi, lo = 0x80 >> 2 * j, 0x40 >> 2 * j
            for v in range(256):
                w[256 * j + v] = (0 if v & hi else 0xF0) | (0 if v & lo else 0x0F)
        for z in range(5):
            at = COLR_OFF + 128 * z
            w[at:at + 128] = bytes(128)
            rs = self.colours.ranges(zone_row(z))
            for i, (lo, hi, n) in enumerate(rs):
                w[at + 8 * i:at + 8 * i + 5] = bytes([lo & 255, lo >> 8, hi & 255, hi >> 8, n << 4])
            w[at + 8 * len(rs):at + 8 * len(rs) + 2] = b'\xFF\xFF'
        w[PMAP_OFF:PMAP_OFF + 256] = self.pmap(rom)
        if WCODE_OFF + len(wcode) > 0x1F00:
            raise ValueError('the Enhanced code reaches the stack')
        w[WCODE_OFF:WCODE_OFF + len(wcode)] = wcode
        return bytes(w)

    def banks(self):
        """{bank: 16384 bytes} of the pen pages."""
        out = {}
        for p, data in self.pages.items():
            b = out.setdefault(p >> 1, bytearray(16384))
            b[(p & 1) * 8192:(p & 1) * 8192 + 8192] = data
        return {b: bytes(v) for b, v in out.items()}


class FigureColours:
    """The 1.2 default set (games/renegade_3.md "Version 1.2"): every opaque pixel, ink and body, takes the pen the
    figure map gives it; one palette of 15 colours in all 16 banks. fmap: renegade_3_figures.json as read."""

    def __init__(self, game, fmap):
        self.game, self.shapes = game, game.shapes()
        self.palette = [int(c) for c in fmap['palette']]
        if len(self.palette) != 15 or not all(0 <= c < 512 for c in self.palette):
            raise ValueError('the figure palette needs 15 nine-bit colours')
        self.zone_ranges = {int(z): [(int(lo, 16), int(hi, 16), int(n)) for lo, hi, n in rs]
                            for z, rs in fmap['ranges'].items()}
        if sorted(self.zone_ranges) != [0, 1, 2, 3]:
            raise ValueError('the figure map needs the ranges of zone rows 0-3')
        self.pen = {}
        for s in self.shapes:
            for a, b, code in game.pixels(s):
                k = key(s['zk'], a)
                e = fmap['entries'].get(k)
                if e is None:
                    raise ValueError('figure map: no pens for %s' % k)
                m, g = game.pair(s['zk'], a)
                if e[0] != (m << 8 | g) or e[1] != 'mask/gfx' or len(e[2]) != 8:
                    raise ValueError('figure map %s holds %r, the game %04X/mask/gfx' % (k, e[:2], m << 8 | g))
                p = int(e[2][b], 16)
                if (p == 0) != (code == 0):
                    raise ValueError('figure map %s bit %d: pen %d on %s' % (
                        k, b, p, 'a transparent pixel' if code == 0 else 'an opaque pixel'))
                self.pen[(k, b)] = p
        self.pairs = {k for k, b in self.pen}
        extra = set(fmap['entries']) - self.pairs
        if extra:
            raise ValueError('figure map: %d keys no figure draws (%s)' % (len(extra), sorted(extra)[0]))

    def colour9(self, k, b):
        """The 9-bit colour of an opaque pixel."""
        return self.palette[self.pen[(k, b)] - 1]

    def palette_bytes(self):
        """256 sprite palette entries as NR $44 pairs: every bank pen 0 unused, pens 1-15 the figure palette."""
        out = bytearray(512)
        for n in range(16):
            for p, c in enumerate(self.palette, 1):
                i = 16 * n + p
                out[2 * i], out[2 * i + 1] = c >> 1, c & 1
        return bytes(out)

    def palette_want(self):
        """{palette index: 9-bit colour} the setup must write (the verifier)."""
        return {16 * n + p: c for n in range(16) for p, c in enumerate(self.palette, 1)}

    def ranges(self, z):
        return self.zone_ranges[z]

    def pen_pages(self):
        pages = {}
        for s in self.shapes:
            for n in range(s['w'] * s['h']):
                a = s['a'] + 2 * n
                k = key(s['zk'], a)
                page = pages.setdefault((s['zk'], a >> 12), bytearray(8192))
                at = (a << 1) & 0x1FFF
                for b in range(8):
                    p = self.pen[(k, b)]
                    sh = 0 if b & 1 else 4
                    old = page[at + (b >> 1)] >> sh & 15
                    if old not in (0, p):
                        raise ValueError('%s bit %d: two pens' % (k, b))
                    page[at + (b >> 1)] |= p << sh
        return pages


class Figures(Enhanced):
    """The 1.2 default set's data: Enhanced's pen pages, map and converter, with the work page's body masks $FF and
    its ink table 0, so a pattern pixel is its pen (ink and body alike)."""

    every_pixel = True
    def __init__(self, game, fmap):
        self.colours = FigureColours(game, fmap)
        self._pages(self.colours.pen_pages())

    def work(self, work, wcode, rom):
        w = bytearray(super().work(work, wcode, rom))
        w[0:0x400] = b'\xFF' * 0x400
        w[0x400:0x800] = bytes(0x400)
        return bytes(w)

    def want9(self, zone, gfx, a, b, ink):
        z = zone_row(zone)
        return self.colours.colour9(key('shared' if a < 0x8000 else 'zone%d' % z, a), b)


def figure_map(path):
    import json
    with open(path) as f:
        return json.load(f)


def identity(game):
    """docs/COLOURS.md "Identity", as the approved sheet's layout holds it: the start snapshot the inputs come from
    (named when the graphics bytes are its own) and the figure tables of the four zones."""
    from . import renegade_3 as r3
    got = game.inputs_md5()
    return {'schema': 1, 'game': r3.RECORD, 'engine': 'renegade_3', 'keys': KEYS,
            'inputs': {'start_snapshot': r3.START_MD5 if got == INPUTS_MD5 else 'graphics ' + got},
            'geometry': game.geometry()}


INPUTS_MD5 = 'c4d2c9470f94d6566345484c8ae2a0e7'       # Game.inputs_md5() of the start snapshot


def expected_colours(cmap, zone, gfx, a, b):
    """The model's master byte of a body pixel (the verifier): pair a's bit b of a figure drawn from gfx in
    G_ZONE zone: the painted colour, or the figure's 1.0 colour."""
    z = zone_row(zone)
    k = key('shared' if a < 0x8000 else 'zone%d' % z, a)
    e = cmap.get(k)
    n = e[2][b] if e else 0
    return SHEET_MASTER[n] if n else default_master(z, gfx)
