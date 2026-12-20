"""Cabal Enhanced colours (games/cabal.md "Version 1.1"). A colour map read from the painting sheet (keys
'kind/format/ADDR', ADDR the graphics byte the game draws (a pair's mask byte), bit 0 the leftmost pixel)
becomes the private pages of the Enhanced build: palettes, the player's poses, the direct figures' and
helicopters' patterns, the boss tiles, and the per-frame pen tables the strip renderer writes into its
colour plane (asm/cabal_hooks.asm ENHANCED). Also the colour sheet itself and the identity recolour checks.
The game's own banks are never touched: an empty map is the 1.0 build."""
import hashlib
import json

from . import cabal
from .master_palette import MASTER_RGB888

# The sheet: kinds in its order, group labels, the colour a pixel has when nothing is painted on it
# (master palette byte), and the sheet palette (index -> master byte; index 0 unused).
LABEL = {'player': 'Player 1', 'far': 'Far soldier', 'near': 'Near soldier', 'tank': 'Tank',
         'vehicle': 'Cargo truck', 'top': 'Top-band helicopter', 'boss1': 'Boss 1 helicopter',
         'hull': 'Boss 2 submarine hull', 'guns': 'Boss 2 firing ports', 'boss3': 'Boss 3 missile convoy',
         'boss4': 'Boss 4 gun emplacements', 'boss5': 'Boss 5 gun battery', 'pickup': 'Falling pickup',
         'grenade': 'Thrown grenade', 'bullet': 'Enemy bullet', 'blast': 'Explosion', 'cross': 'Aiming cross'}
KINDS = tuple(LABEL)
DEFAULT = {'player': 0xb6, 'far': 0xe0, 'near': 0xe0, 'tank': 0x1c, 'vehicle': 0x1f, 'top': 0xe3, 'boss1': 0xe3,
           'hull': 0xb6, 'guns': 0xfc, 'boss3': 0xb6, 'boss4': 0xb6, 'boss5': 0xb6, 'pickup': 0x1f,
           'grenade': 0xfc, 'bullet': 0xff, 'blast': 0xec, 'cross': 0x1f}
SHEET_MASTER = (0, 0, 1, 28, 31, 41, 54, 63, 72, 73, 74, 76, 78, 108, 109, 112, 113, 115, 128, 140, 141, 144, 145,
                146, 150, 155, 164, 173, 176, 177, 182, 186, 192, 204, 209, 214, 224, 227, 236, 240, 244, 248, 250,
                252, 255)
KEYS = 'cabal-kind-operation-serpentine-byte-v1'
BLACK = 0

# Sprite palettes (offset): the player 0; the strip 1 (and 12 for tiles the level's vehicle drew in); the
# cursor 2 (pen 2 cycles as in 1.0); pickup 3, explosions 4, bullets 5, top-band helicopter 6, boss 1 7,
# grenades 8; bosses 3, 4, 5: 9, 10, 11.
PALETTE = {'player': 0, 'cross': 2, 'pickup': 3, 'blast': 4, 'bullet': 5, 'top': 6, 'boss1': 7, 'grenade': 8,
           'boss3': 9, 'boss4': 10, 'boss5': 11}
STRIP = ('far', 'near', 'tank', 'vehicle', 'hull', 'guns')
PAL_A, PAL_B = 1, 12
KIND_NO = {'far': 1, 'near': 2, 'tank': 3, 'vehicle': 4, 'hull': 5, 'guns': 6}     # K_SMALL .. K_PORT

# Where the painted data lives (pages; offsets in 128-byte patterns or bytes).
BOSS_TILES = {3: (27, 26), 4: (31, 0), 5: (31, 24)}               # level: (page, offset / 128)
HELI = {27: (34, 51), 28: (34, 57), 29: (27, 45), 30: (27, 53)}    # group: (page, offset / 128)
TABLE_PAGES = (35, 29, 33)


def frames():
    """The graphics the sheet shows, in its order: (id, kind, fmt, address, width bytes, rows)."""
    out = [('player', 'masked', cabal.PLAYER + 320 * p, 4, 40) for p in range(cabal.PLAYER_POSES)]
    out += [('far', 'masked', a, 3, h) for a in (0xa775, 0xa7d5) for h in range(16, 0, -2)]
    out += [('far', 'masked', 0xbb80 + 96 * k, 3, 16) for k in range(14)]
    out += [('near', 'masked', 0xc0c0 + 192 * k, 4, 24) for k in range(14)]
    for kind, base, n in (('tank', 0xb7c0, 4), ('vehicle', 0xb5e0, 2)):
        out += [(kind, fmt, base + 240 * k, 5, 24) for fmt in ('masked', 'mask0') for k in range(n)]
    out += [('top', 'xor', a, 5, 24) for a in (0xb4f0, 0xb568)]
    out += [('boss1', 'masked', a, 8, 24) for a in (0xf300, 0xf480)]
    out += [('hull', 'and', a, 11, 24) for a in (0xf300, 0xf408)]
    out += [('guns', 'xor', 0xf510 + 30 * k, 3, 10) for k in range(8)]
    out += [('pickup', 'and', 0x8435 + 48 * j, 3, 16) for j in range(3)]
    out += [('grenade', 'xor', 0x8319 + 32 * k, 2, 16) for k in range(4)]
    out += [('bullet', 'xor', 0x8399 + 8 * k, 2, 4) for k in range(8)]
    out += [('blast', 'xor', 0xa3bb + 128 * f, 4, h) for f in range(5) for h in (32, 24)]
    out += [('cross', 'opaque', 0xa316, 2, 16)]
    return out


def ident(kind, fmt, a, h):
    return '%s-%04x-%d-%s' % (kind, a, h, fmt)


def donor(kind, a):
    """Bank-7 offset of a level overlay's graphic (copied to its live address at level start), else None."""
    level = {'boss1': 1, 'hull': 2, 'guns': 2, 'boss3': 3, 'boss4': 4, 'boss5': 5}.get(kind)
    return None if level is None else 0x2000 + 768 * (level - 1) + a - 0xf300


class Game:
    """The game's graphics, from a snapshot (read(addr) in the retail paging, bank 7) and the boss
    silhouettes (owner-approved, reference files)."""
    def __init__(self, read, bank7, silhouettes):
        self.read, self.bank7, self.sil = read, bytes(bank7), silhouettes

    def raw(self, kind, a, n):
        d = donor(kind, a)
        return self.bank7[d:d + n] if d is not None else bytes(self.read(a + i) for i in range(n))

    def shapes(self):
        """{id: shape} in the sheet's order: kind, fmt, a, wb, h, raw and pixel codes per (x, y):
        (key, bit, code) with code 1 ink, 2 black, 0 a hole."""
        out = {}
        for kind, fmt, a, wb, h in frames():
            n = wb * h * (2 if fmt.startswith('mask') else 1)
            out[ident(kind, fmt, a, h)] = self._shape(kind, fmt, a, wb, h, self.raw(kind, a, n))
        for e in self.sil:
            level, a, w, h = e['level'], int(e['addr'], 16), e['w'], e['h']
            kind = 'boss%d' % level
            raw = self.raw(kind, a, w // 8 * h)
            art = cabal.boss_art(self.bank7, level, a, w, h)
            if [''.join('#' if v else '.' for v in row) for row in art] != e['art']:
                raise ValueError('silhouette art differs from the snapshot at level %d %04X' % (level, a))
            out[ident(kind, 'sil', a, h)] = self._shape(kind, 'sil', a, w // 8, h, raw, art, e['silhouette'])
        order = list(KINDS)
        return dict(sorted(out.items(), key=lambda t: (order.index(t[1]['kind']), t[1]['fmt'] == 'mask0',
                                                       t[1]['a'], -t[1]['h'])))

    @staticmethod
    def _shape(kind, fmt, a, wb, h, raw, art=None, sil=None):
        px = {}
        for n in range(wb * h):
            y, c = divmod(n, wb)
            col = wb - 1 - c if y % 2 else c
            if fmt.startswith('mask'):
                m, i = raw[2 * n], raw[2 * n + 1]
                i = 0 if fmt == 'mask0' else i
                cover, ink, key = (~m & 255) | i, i, a + 2 * n
            elif fmt == 'xor':
                cover = ink = raw[n]
                key = a + n
            elif fmt == 'and':
                cover = ink = ~raw[n] & 255
                key = a + n
            elif fmt == 'opaque':
                cover, ink, key = 255, raw[n], a + n
            else:
                key = a + n
            for b in range(8):
                x = col * 8 + b
                if fmt == 'sil':
                    code = 0 if sil[y][x] != '#' else (1 if art[y][x] else 2)
                else:
                    bit = 128 >> b
                    code = 0 if not cover & bit else (1 if ink & bit else 2)
                px[(x, y)] = ('%s/%s/%04X' % (kind, fmt, key), b, code)
        entries = {}
        for n in range(wb * h):
            key = a + (2 * n if fmt.startswith('mask') else n)
            k = '%s/%s/%04X' % (kind, fmt, key)
            entries[k] = [raw[2 * n:2 * n + 2].hex() if fmt.startswith('mask') else raw[n:n + 1].hex(), kind]
        return dict(kind=kind, fmt=fmt, a=a, wb=wb, w=wb * 8, h=h, raw=raw, px=px, entries=entries)


class Colours:
    """A colour map against the game's graphics: every pixel's colour (master byte) and the palettes."""
    def __init__(self, game, cmap):
        self.game, self.cmap = game, {k: v for k, v in (cmap or {}).items() if k != 'palette'}
        self.shapes = game.shapes()
        entries = {}
        for s in self.shapes.values():
            entries.update(s['entries'])
        for k, v in self.cmap.items():
            if k not in entries:
                raise ValueError('colour key %s is not a Cabal graphic this build draws' % k)
            if v[0] != entries[k][0] or v[1] != entries[k][1]:
                raise ValueError('colour key %s holds %s/%s, the game %s/%s' % (k, v[0], v[1], *entries[k]))
            if len(v) > 3 and v[3]:
                raise ValueError('colour key %s: transparent paint is not supported (Cabal draws holes as the game does)' % k)
            if any(not 0 <= n < len(SHEET_MASTER) for n in v[2]):
                raise ValueError('colour key %s: an index outside the sheet palette' % k)
        self.counts = {}
        for s in self.shapes.values():
            for key, b, code in s['px'].values():
                if code == 0 and self.nibble(key, b):
                    raise ValueError('colour key %s bit %d: paint on a hole (Cabal draws holes as the game does)'
                                     % (key, b))
        for s in self.shapes.values():
            if s['fmt'] == 'mask0' and any(self.nibble(key, b) for key, b, code in s['px'].values()):
                raise ValueError('%s: the vehicle flash is drawn black (paint its normal frame)' % s['kind'])
        self._palettes()

    def nibble(self, key, b):
        e = self.cmap.get(key)
        return e[2][b] if e else 0

    def colour(self, kind, key, b, code):
        """Master byte of a pixel (None for a hole)."""
        v = self.nibble(key, b)
        if v:
            return SHEET_MASTER[v]
        return DEFAULT[kind] if code == 1 else BLACK if code == 2 else None

    def _palettes(self):
        used = {}
        for s in self.shapes.values():
            for key, b, code in s['px'].values():
                c = self.colour(s['kind'], key, b, code)
                if c is not None:
                    used.setdefault(s['kind'], {}).setdefault(c, 0)
                    used[s['kind']][c] += 1
        self.used = used
        self.pens = {}                      # palette -> {master: pen}
        self.pal = {}                       # palette -> [16 master bytes or None]
        groups = {}
        for kind, p in PALETTE.items():
            groups.setdefault(p, []).append(kind)
        for p, kinds in groups.items():
            fixed = [DEFAULT[kinds[0]], BLACK] if p == 0 else [BLACK, DEFAULT[kinds[0]]]
            cols = sorted({c for k in kinds for c in used.get(k, {})} - set(fixed))
            order = fixed + cols
            if len(order) > 15:
                raise ValueError('%s: %d colours, a palette holds 15' % (LABEL[kinds[0]], len(order)))
            self.pens[p] = {c: i + 1 for i, c in enumerate(order)}
            self.pal[p] = [None] + order
        # The strip: one palette for every street and boss 2 figure, 15 colours; a colour only the level's
        # vehicle uses may share a pen with the rarest colour it never meets (palette 12 shows it in the
        # tiles the vehicle drew in).
        v = {c: n for c, n in used.get('vehicle', {}).items()}
        o = {}
        for k in STRIP:
            if k != 'vehicle':
                for c, n in used.get(k, {}).items():
                    o[c] = o.get(c, 0) + n
        common = sorted((set(v) & set(o)) - {BLACK})
        only_v = sorted(set(v) - set(o) - {BLACK}, key=lambda c: (v[c], c))
        only_o = sorted(set(o) - set(v) - {BLACK}, key=lambda c: (o[c], c))
        share = 1 + len(common) + len(only_v) + len(only_o) - 15
        if share > min(len(only_v), len(only_o)):
            raise ValueError('the street figures use %d colours: the strip palettes hold 15' % (share + 15))
        share = max(share, 0)
        self.shared = list(zip(only_o[:share], only_v[:share]))      # (shown in palette 1, shown in palette 12)
        a = [BLACK] + common + sorted(only_o)
        pens = {c: i + 1 for i, c in enumerate(a)}
        b = list(a)
        for oc, vc in self.shared:
            pens[vc] = pens[oc]
            b[pens[oc] - 1] = vc
        for c in sorted(set(only_v) - {vc for _, vc in self.shared}):
            a.append(c)
            b.append(c)
            pens[c] = len(a)
        self.pens[PAL_A] = self.pens[PAL_B] = pens
        self.pal[PAL_A], self.pal[PAL_B] = [None] + a, [None] + b
        self.strip_pen = pens

    def pen(self, kind, c):
        return 0 if c is None else (self.strip_pen if kind in STRIP else self.pens[PALETTE[kind]])[c]

    def palette_bytes(self):
        """The 16 palettes as NR $44 pairs (512 bytes)."""
        out = bytearray(512)
        for p, cols in self.pal.items():
            for i, c in enumerate(cols):
                if c is not None:
                    out[p * 32 + 2 * i] = c
                    out[p * 32 + 2 * i + 1] = 1 if c & 3 else 0
        return bytes(out)

    def pixel_pens(self, s):
        """{(x, y): pen} of a shape (pens of its kind's palette; 0 for holes)."""
        return {xy: self.pen(s['kind'], self.colour(s['kind'], key, b, code)) for xy, (key, b, code) in s['px'].items()}


def tiles16(pens, w, h, tw=None, th=None):
    """Pens of a w x h picture -> 16x16 4-bit patterns in row-major tile order."""
    tw = tw or (w + 15) // 16
    th = th or (h + 15) // 16
    out = []
    for ty in range(th):
        for tx in range(tw):
            pat = bytearray(128)
            for r in range(16):
                for c in range(16):
                    v = pens.get((tx * 16 + c, ty * 16 + r), 0)
                    pat[r * 8 + c // 2] |= v << (0 if c & 1 else 4)
            out.append(bytes(pat))
    return out


def keep_lut():
    """New-pen byte -> the plane bits it keeps (a nibble with a pen replaces the plane's)."""
    return bytes((0 if n >> 4 else 0xf0) | (0 if n & 15 else 0x0f) for n in range(256))


def heli_sum(raw):
    return sum(raw) & 0xffff


class Enhanced:
    """The Enhanced build's painted pages from a colour map. syms: docs/profiles/cabal_enhanced.json."""
    def __init__(self, game, cmap, syms):
        self.c = Colours(game, cmap)
        self.syms = syms

    def shape(self, kind, fmt, a, h):
        return self.c.shapes[ident(kind, fmt, a, h)]

    def player_atlas(self):
        """Bank 13 low part: 15 poses x six 16x16 patterns, as cabal.player_pattern lays them out."""
        out = b''
        for p in range(cabal.PLAYER_POSES):
            s = self.shape('player', 'masked', cabal.PLAYER + 320 * p, 40)
            out += b''.join(tiles16(self.c.pixel_pens(s), 32, 48, 2, 3))
        return out

    def group_tiles(self, kind, fmt, a, wb, h, tw=None):
        s = self.c.shapes.get(ident(kind, fmt, a, h))
        return tiles16(self.c.pixel_pens(s), wb * 8, h, tw or (wb + 1) // 2) if s else None

    def fixed_page(self, read):
        """Page 34: the fixed direct figures' patterns 39-89 painted (group 15, no picture of its own,
        keeps 1.0's pens), then the top-band helicopter's (offset 51, 57)."""
        page = bytearray(cabal.fixed_group_bank(read)[:8192])
        kinds = {0: 'grenade', 1: 'grenade', 2: 'grenade', 3: 'grenade', 16: 'cross'}
        for g, (gfx, width, rows, fmt) in cabal.FIXED_GROUPS.items():
            kind = kinds.get(g) or ('bullet' if g < 12 else 'pickup' if g < 16 else 'blast')
            f = {0: 'xor', 1: 'and', 2: 'opaque'}[fmt]
            t = self.group_tiles(kind, f, gfx, width, rows)
            if t is None:
                continue                      # group 15: the pickup selector never returns it
            for pat, data in zip(cabal.GROUP_PATTERNS[g], t):
                at = (pat - cabal.FIRST_FIXED_PATTERN) * 128
                page[at:at + 128] = data
        for g, a in ((27, 0xb4f0), (28, 0xb568)):
            _, off = HELI[g]
            data = b''.join(self.group_tiles('top', 'xor', a, 5, 24))
            page[off * 128:off * 128 + len(data)] = data
        return bytes(page)

    def heli_table(self):
        out = bytearray()
        for g, kind, fmt, a, wb in ((27, 'top', 'xor', 0xb4f0, 5), (28, 'top', 'xor', 0xb568, 5),
                                    (29, 'boss1', 'masked', 0xf300, 8), (30, 'boss1', 'masked', 0xf480, 8)):
            page, off = HELI[g]
            out += heli_sum(self.shape(kind, fmt, a, 24)['raw']).to_bytes(2, 'little') + bytes([page, off])
        return bytes(out)

    def boss_levels(self, entries):
        """{level: (painted patterns, records bytes, entries)} for page 30 and the tile pages."""
        out = {}
        for level in (3, 4, 5):
            chosen = sorted((e for e in entries if e['level'] == level), key=lambda e: int(e['addr'], 16))
            uniq, recs = [], bytearray()
            for e in chosen:
                a, w, h = int(e['addr'], 16), e['w'], e['h']
                s = self.shape('boss%d' % level, 'sil', a, h)
                pens = self.c.pixel_pens(s)
                tl = []
                for ty in range(0, h, 16):
                    for tx in range(0, w, 16):
                        xs = [x - tx for (x, y), p in pens.items() if p and tx <= x < tx + 16 and ty <= y < ty + 16]
                        if not xs:
                            continue
                        sub = {(x - tx, y - ty): p for (x, y), p in pens.items() if tx <= x < tx + 16 and ty <= y < ty + 16}
                        pat = tiles16(sub, 16, 16)[0]
                        if pat not in uniq:
                            uniq.append(pat)
                        k = uniq.index(pat)
                        tl.append(bytes([tx, ty, min(xs), max(xs), 90 + k if k < 30 else 96 + k if k < 32 else 3 + k]))
                recs += a.to_bytes(2, 'little') + bytes([w, h, len(tl)]) + b''.join(tl)
            if len(uniq) > 36:
                raise ValueError('boss %d needs %d patterns (36 free)' % (level, len(uniq)))
            out[level] = (uniq, bytes(recs), len(chosen))
        return out

    def strip_page(self, code, levels):
        """Page 30: the boss tile renderer and per level: (entries, tiles, page, offset / 128) + records."""
        out = bytearray(code.ljust(cabal.STRIP_LEVELS, b'\0'))
        out += bytes(cabal.STRIP_DATA - cabal.STRIP_LEVELS)
        for i, level in enumerate((3, 4, 5)):
            uniq, recs, n = levels[level]
            head = len(out)
            out[cabal.STRIP_LEVELS + 2 * i:cabal.STRIP_LEVELS + 2 * i + 2] = head.to_bytes(2, 'little')
            page, off = BOSS_TILES[level]
            out += bytes([n, len(uniq), page, off]) + recs
        if len(out) > 0x2000:
            raise ValueError('strip tables overflow page 30')
        return bytes(out.ljust(8192, b'\0'))

    def table(self, s):
        """Four new-pen bytes per source byte or pair, in the order the game draws them: a pen where the
        draw covers the pixel (its painted colour, black where a masked draw's image bit is clear), zero
        elsewhere. A firing port's pens stand at every set bit (the XOR decides set or black)."""
        out = bytearray()
        per = {}
        for (x, y), (key, b, code) in s['px'].items():
            per[(key, b)] = self.c.pen(s['kind'], self.c.colour(s['kind'], key, b, code)) if code else 0
        step = 2 if s['fmt'].startswith('mask') else 1
        for n in range(s['wb'] * s['h']):
            key = '%s/%s/%04X' % (s['kind'], s['fmt'], s['a'] + step * n)
            pens = [per[(key, b)] for b in range(8)]
            out += bytes(pens[j] << 4 | pens[j + 1] for j in range(0, 8, 2))
        return bytes(out)

    def tables(self):
        """{page: bytes} of the pen tables and the directory entries (kind -> [(addr, page, offset / 32)])."""
        plan = [(35, [('near', 'masked', 0xc0c0 + 192 * k, 24) for k in range(14)]
                 + [('far', 'masked', 0xbb80 + 96 * k, 16) for k in range(14)]),
                (29, [('far', 'masked', a, 16) for a in (0xa775, 0xa7d5)]
                 + [('tank', 'masked', 0xb7c0 + 240 * k, 24) for k in range(4)]
                 + [('vehicle', 'masked', 0xb5e0 + 240 * k, 24) for k in range(2)]
                 + [('hull', 'and', a, 24) for a in (0xf300, 0xf408)]),
                (33, [('guns', 'xor', 0xf510 + 30 * k, 10) for k in range(8)])]
        pages, dirs = {}, {}
        for page, items in plan:
            data = bytearray(0xc00 if page == 33 else 0)
            for kind, fmt, a, h in items:
                t = self.table(self.shape(kind, fmt, a, h))
                off = len(data)
                dirs.setdefault(KIND_NO[kind], []).append((a, page, off // 32))
                data += t.ljust((len(t) + 31) // 32 * 32, b'\0')
            limit = 0x1000 if page == 33 else 8192
            if len(data) > limit:
                raise ValueError('pen tables overflow page %d' % page)
            pages[page] = bytes(data[0xc00:]) if page == 33 else bytes(data)
        return pages, dirs

    def kind_luts(self):
        """Page 33 $0000-$09FF: (cover, image nibbles) -> pens. Kind 0, the direct figures' generator: 2 ink,
        1 black. Kinds 1-4, a frame without a table: the kind's commonest colour, black."""
        out = bytearray(2560)
        for kind in range(5):
            if kind == 0:
                ink = 2
            else:
                name = [k for k, n in KIND_NO.items() if n == kind][0]
                cols = {c: n for c, n in self.c.used.get(name, {}).items() if c != BLACK}
                ink = self.c.strip_pen[max(cols, key=lambda c: (cols[c], c))] if cols else 1
            for key in range(256):
                cover, bits = key >> 4, key & 15
                px = [0 if not cover >> (3 - i) & 1 else (ink if bits >> (3 - i) & 1 else 1) for i in range(4)]
                out[kind * 512 + key] = px[0] << 4 | px[1]
                out[kind * 512 + 256 + key] = px[2] << 4 | px[3]
        return bytes(out)

    def pages(self, hooks, read, silhouettes, poses_page28):
        """{bank: 16 KB} of the Enhanced build's private banks."""
        s = self.syms
        fig = bytes.fromhex(hooks['fig'])
        if s['fig_code_end'] > 0x1000:
            raise ValueError('page 32 code overlaps the cover plane')
        tables, dirs = self.tables()
        p32 = bytearray(fig.ljust(8192, b'\0'))
        dirk, lists = s['E_DIRK'], s['E_DIR']
        at = lists
        for kind in sorted(dirs):
            p32[dirk + 2 * kind:dirk + 2 * kind + 2] = at.to_bytes(2, 'little')
            for a, page, off in dirs[kind]:
                p32[at:at + 4] = a.to_bytes(2, 'little') + bytes([page, off])
                at += 4
            at += 2
        if at > s['E_KEEP']:
            raise ValueError('the frame directory overlaps the keep table')
        p32[s['E_KEEP']:s['E_KEEP'] + 256] = keep_lut()
        p33 = bytearray(cabal.lut_page(code=bytes.fromhex(hooks['figx'])))
        p33[0:2560] = self.kind_luts()
        p33[s['E_PALS']:s['E_PALS'] + 512] = self.c.palette_bytes()
        p33[0xc00:0xc00 + len(tables[33])] = tables[33]
        heli = s['E_HELI'] - 0x2000
        p33[heli:heli + 16] = self.heli_table()
        levels = self.levels = self.boss_levels(silhouettes)
        p27 = bytearray(self.player_atlas().ljust(16384, b'\0'))
        p31 = bytearray(8192)
        for level, (uniq, _, _) in levels.items():
            page, off = BOSS_TILES[level]
            data = b''.join(uniq)
            if page == 27:
                p27[8192 + off * 128:8192 + off * 128 + len(data)] = data
            else:
                p31[off * 128:off * 128 + len(data)] = data
        for g, a in ((29, 0xf300), (30, 0xf480)):
            page, off = HELI[g]
            data = b''.join(self.group_tiles('boss1', 'masked', a, 8, 24))
            p27[8192 + off * 128:8192 + off * 128 + len(data)] = data
        if len(self.player_atlas()) > 8192 + BOSS_TILES[3][1] * 128:
            raise ValueError('the player atlas overlaps the boss 3 tiles')
        strip = self.strip_page(bytes.fromhex(hooks['strip']), levels)
        return {13: bytes(p27),
                14: poses_page28 + tables[29].ljust(8192, b'\0'),
                15: strip + bytes(p31),
                16: bytes(p32) + bytes(p33),
                17: self.fixed_page(read) + tables[35].ljust(8192, b'\0')}


def silhouettes_for(source=None):
    """The boss silhouettes json (beside the snapshot, else the reference files)."""
    from pathlib import Path
    if source is not None:
        beside = Path(source).with_name('boss-silhouettes.json')
        if beside.is_file():
            return json.loads(beside.read_text())
    p = cabal.silhouettes_path()
    if not p.is_file():
        raise FileNotFoundError('Cabal needs boss-silhouettes.json (NEXCLASH_REFERENCE/cabal or beside the snapshot)')
    return json.loads(p.read_text())


def identity(game, silhouettes_md5):
    """docs/COLOURS.md "Identity": the key scheme, the retail dump and every graphics byte the keys follow."""
    shapes = game.shapes()
    live = hashlib.md5(b''.join(shapes[k]['raw'] for k in sorted(shapes))).hexdigest()
    return {'schema': 1, 'game': 'cabal', 'engine': 'cabal', 'keys': KEYS,
            'inputs': {'retail': cabal.TARGET_MD5, 'live_draw_bytes': live}, 'geometry': silhouettes_md5}


def sheet(game, png, layout, cmap=None, silhouettes_md5=None):
    """The painting sheet (one figure per graphic plus the assembled boss views, 1:1, the sheet palette,
    paint_clear) and its layout, as the delivered painting was made: an unchanged sheet reads back as the
    same map."""
    from . import coloursheet as cs
    shapes = game.shapes()
    parts, comps = {}, []
    pal_index = {v: i for i, v in enumerate(SHEET_MASTER) if i}
    for sid, s in shapes.items():
        pix = []
        for y in range(s['h']):
            for x in range(s['w']):
                key, b, code = s['px'][(x, y)]
                default = pal_index[DEFAULT[s['kind']]] if code == 1 else pal_index[BLACK] if code == 2 else 0
                pix.append((x, y, key, b, (0, 1, 2)[code], default))
        parts[sid] = dict(id=sid, size=s['h'], w=s['w'], h=s['h'], x=0, y=0, mir=0, dx=0, dy=0, dmir=0,
                          pixels=pix, entries=s['entries'])
        comps.append(dict(group=LABEL[s['kind']], parts=[parts[sid]], count=1))
    for group, items in JOINS:
        comps.append(dict(group=group, count=1, parts=[dict(parts[sid], dx=dx, dy=dy) for sid, dx, dy in items]))
    rgb = [MASTER_RGB888[v] for v in SHEET_MASTER]
    cs.write(comps, str(png), str(layout), rgb, cmap or {}, width=600, identity=identity(game, silhouettes_md5),
             all_swatches=True, paint_clear=True)
    lay = json.load(open(layout))
    for comp in lay['composites']:
        for p in comp['parts']:
            s = shapes[p['id']]
            d = donor(s['kind'], s['a'])
            p.update(source_address='$%04X' % s['a'], bank7_donor=None if d is None else '$%04X' % (d + 0xc000),
                     source_sha1=hashlib.sha1(s['raw']).hexdigest())
    lay['master_indices'] = list(SHEET_MASTER)
    with open(layout, 'w') as f:
        json.dump(lay, f, separators=(',', ':'))
    return lay


# The assembled boss views on the sheet (recorded formations: hull and firing ports, convoy, emplacements,
# battery), after the single graphics: (group, [(graphic, dx, dy)]).
JOINS = [('Boss 2 assembled', [(h, 0, 0), (g, 8, 12), (g, 48, 12)])
         for h, gs in (('hull-f300-24-and', (0xf510, 0xf52e, 0xf54c, 0xf56a)),
                       ('hull-f408-24-and', (0xf588, 0xf5a6, 0xf5c4, 0xf5e2)))
         for g in ['guns-%04x-10-xor' % a for a in gs]]
JOINS += [('Boss 3 assembled', [('boss3-f378-34-sil', x, 0) for x in (192, 160, 128, 96, 64, 32)]
           + [('boss3-f300-34-sil', 0, 0)]),
          ('Boss 4 assembled', [('boss4-f300-24-sil', 0, 8), ('boss4-f4b0-24-sil', 144, 8), ('boss4-f390-24-sil', 72, 0)]),
          ('Boss 5 assembled', [('boss5-f468-24-sil', 64, 0), ('boss5-f588-24-sil', 0, 8), ('boss5-f588-24-sil', 32, 16),
                                ('boss5-f540-8-sil', 88, 40), ('boss5-f588-24-sil', 144, 16),
                                ('boss5-f588-24-sil', 176, 8)])]


def _main(argv=None):
    """python -m nexclash.cabal_paint sheet RETAIL.z80 -o DIR [--colours MAP.json]: the painting sheet and its
    layout (Cabal_PAINTING_SPRITES.png), in the build's colours or a map's."""
    import argparse
    from hashlib import md5
    from pathlib import Path
    from . import coloursheet, z80tonex
    ap = argparse.ArgumentParser(prog='python -m nexclash.cabal_paint')
    ap.add_argument('command', choices=['sheet'])
    ap.add_argument('snapshot')
    ap.add_argument('-o', '--output', default='.')
    ap.add_argument('--colours', help='a colours .json (default: none, the 1.0 colours)')
    ap.add_argument('--silhouettes', help='boss-silhouettes.json (default: beside the snapshot or the reference files)')
    a = ap.parse_args(argv)
    snap = z80tonex.Z80Snapshot(a.snapshot)
    if md5(Path(a.snapshot).read_bytes()).hexdigest() != cabal.TARGET_MD5:
        raise SystemExit('the sheet is made from the TOSEC Cabal (1988)(Ocean)[128K].z80')
    path = Path(a.silhouettes) if a.silhouettes else Path(a.snapshot).with_name('boss-silhouettes.json')
    if not path.is_file():
        path = cabal.silhouettes_path()
    data = path.read_bytes()
    game = Game(snap.read, snap.banks[7], json.loads(data))
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    cmap = coloursheet.load(a.colours) if a.colours else {}
    png = out / 'Cabal_PAINTING_SPRITES.png'
    sheet(game, png, out / 'Cabal_PAINTING_SPRITES_layout.json', cmap, md5(data).hexdigest())
    print(png)


if __name__ == '__main__':
    _main()
