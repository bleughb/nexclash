"""Bubble Bobble's painting (the owner's Enhanced colours, approved 2026-11-30) as the engine uses it: the box table
(every image the game draws, from the painting layout), each box's image from a colour map, the 16 sprite palette
banks the painted kinds share, the pattern store, the hook page's image directory, the colour sheets and recolour.
Facts and design: games/bubble_bobble.md "Enhanced colours".

Box geometry (the painting layout's, rechecked by check_layout): a box is one image the game draws, w x h pixels.
Pixel (x, y) is bit x % 8 of the byte at copy + offset: path A (masked, rows of mask / data pairs) data at
y * w / 4 + 2 (x // 8) + 1, its mask one byte before; A' (the wide plotter, rows of 3 stored left-right on even rows,
right-left on odd ones) 3 y + (2 - x // 8 if y odd else x // 8); the rest (B, C, C', C'', D, E: one bit a pixel) w / 8
y + x // 8. The colour-map key of that byte is '<path>/<graphic hex>/<variant or ->/<shift>/<sha256(raw)[:12]>@<addr hex>'.
Roles: 1 ink (data 1), 2 black (masked: mask 0, data 0), 0 clear. A pixel's colour: role 1 / 2 the map's nibble or the
box's default (ink: the group's ink index; black: 1), transparent when the map's clear bit is set; role 0 the map's
nibble (0 = transparent): the painting fills the inside of line drawings (coloursheet paint_clear).
"""
import hashlib
import json
import os

LAYOUT = 'Bubble_Bobble_PAINTING_SPRITES_layout.json'
PAINTED = 'Bubble_Bobble_PAINTING_SPRITES_painted.png'
PATHS = ('A', "A'", 'B', 'C', "C'", "C''", 'D', 'E')
MAGIC = b'BBBOX1'
FALLBACK = 15                       # palette bank of a draw with no painted image (index 1 black, 2 white)
KEYS = ('bubble_bobble-1: <path>/<graphic>/<variant>/<shift>/<sha256(raw)[:12]>@<byte address>, bit = pixel (0 = left); '
        'value = the group palette index (painting layout group_palettes), 0 = the default (ink: the group\'s ink, '
        'masked black: black)')

# pattern numbers (4-bit, 128 bytes each) of the resident images the main-loop paths show (games/bubble_bobble.md)
B_PAT, C_PAT, E_PAT = 52, 80, 96
RES_SLOT = 26                       # first resident pattern slot (B_PAT // 2); slots 0-25 are the path A cache
N_BT = 28                           # B table: power-up types 0-15, then the food graphics 0x5E40 + 32 k
C_GRAPHICS = (0x6000, 0x6020, 0x6040, 0x6060, 0x6080, 0x60A0, 0x60C0, 0x60E0, 0x6100, 0x6120, 0x6140, 0x6160,
              0xCA80, 0xCAA0, 0xA37D)


# ------------------------------------------------------------------------------------------- boxes

def load_layout(path):
    return json.load(open(path))


def part_id(b):
    return '%s/%04X/%s/%d/%s' % (b['path'], b['graphic'], b['variant'] or '-', b['shift'],
                                 hashlib.sha256(b['raw']).hexdigest()[:12])


def boxes_from_layout(lay):
    """The layout's composites -> boxes (dicts: path, graphic, copy, shift, variant, w, h, group, ink, raw)."""
    groups = list(lay['group_palettes'])
    out = []
    for c in lay['composites']:
        px = c['parts'][0]['pixels']
        inks = {px[i + 5] for i in range(0, len(px), 6) if px[i + 4] == 1}
        if len(inks) > 1:
            raise ValueError('box %s has two ink defaults' % c['label'])
        out.append(dict(path=c['path'], graphic=c['graphic_address'], copy=c['copy_address'], shift=c['shift'],
                        variant=c['variant'], w=c['w'], h=c['h'], group=groups.index(c['group']),
                        ink=inks.pop() if inks else 0, raw=bytes.fromhex(c['source_bytes_hex'])))
    return out, groups


def box_pixels(b):
    """[(x, y, key, bit, role, default)] row by row (the layout's pixel tuples, recomputed)."""
    pid, w, raw, copy = part_id(b), b['w'], b['raw'], b['copy']
    out = []
    for y in range(b['h']):
        for x in range(w):
            bit = x % 8
            if b['path'] == 'A':
                off = y * (w // 4) + 2 * (x // 8) + 1
            elif b['path'] == "A'":
                off = 3 * y + ((2 - x // 8) if y & 1 else x // 8)
            else:
                off = (w // 8) * y + x // 8
            d = raw[off] >> (7 - bit) & 1
            if b['path'] == 'A':
                m = raw[off - 1] >> (7 - bit) & 1
                role = 1 if d else (2 if not m else 0)
            else:
                role = 1 if d else 0
            out.append((x, y, '%s@%04X' % (pid, copy + off), bit, role, b['ink'] if role == 1 else (1 if role == 2 else 0)))
    return out


def check_layout(lay, boxes):
    """Every layout pixel tuple equals box_pixels' (key, bit, role, default) -> number of pixels checked."""
    n = 0
    for c, b in zip(lay['composites'], boxes):
        p = c['parts'][0]
        px, keys = p['pixels'], p['keys']
        mine = box_pixels(b)
        if part_id(b) != p['id'] or len(px) != 6 * len(mine):
            raise ValueError('box %s: part id or size differs from the layout' % c['label'])
        for i, (x, y, key, bit, role, dflt) in enumerate(mine):
            t = px[6 * i:6 * i + 6]
            if (t[0], t[1], keys[t[2]], t[3], t[4], t[5]) != (x, y, key, bit, role, dflt):
                raise ValueError('box %s pixel %d,%d differs from the layout' % (c['label'], x, y))
            n += 1
    return n


def image(b, cmap):
    """The box's colours: rows of group palette indices (0 transparent)."""
    rows = [[0] * b['w'] for _ in range(b['h'])]
    for x, y, key, bit, role, dflt in box_pixels(b):
        e = cmap.get(key)
        nib = e[2][bit] if e else 0
        if role:
            if e is not None and len(e) > 3 and e[3] & (0x80 >> bit):
                v = 0
            else:
                v = nib or dflt
        else:
            v = nib
        rows[y][x] = v
    return rows


# ------------------------------------------------------------------------------------------- palette banks

def pack(palettes):
    """palettes: [[None, 0x00 black, colour, ...] per group (8-bit RRRGGGBB, index 0 transparent)] -> (bank of each
    group, 16 banks of 16 colours). Groups share a bank while the union of their colours fits 15 (black at index 1);
    bank FALLBACK is black and white. Deterministic (seeded); ValueError when no order fits."""
    import random
    sets = [frozenset(c for c in p[1:] if c is not None) for p in palettes]
    best = None
    rnd = random.Random(1)
    for t in range(4000):
        order = sorted(range(len(sets)), key=lambda g: -len(sets[g]) + (rnd.random() * 6 if t else 0))
        bins = []
        for g in order:
            pick = None
            for i, (u, _) in enumerate(bins):
                n = len(u | sets[g])
                if n <= 15 and (pick is None or n - len(u) < pick[1]):
                    pick = (i, n - len(u))
            if pick is None:
                bins.append([set(sets[g]), [g]])
            else:
                bins[pick[0]][0] |= sets[g]
                bins[pick[0]][1].append(g)
        if best is None or len(bins) < len(best):
            best = bins
        if len(best) <= 15:
            break
    if len(best) > 15:
        raise ValueError('the painting\'s colours need %d palette banks; 15 fit (one is the fallback)' % len(best))
    bank = [0] * len(sets)
    cols = []
    for i, (_, gs) in enumerate(best):
        c = [0x00]
        for g in sorted(gs):
            for v in palettes[g][1:]:
                if v is not None and v not in c:
                    c.append(v)
        for g in gs:
            bank[g] = i
        cols.append([0] + c + [0] * (15 - len(c)))
    while len(cols) < 16:
        cols.append([0] * 16)
    cols[FALLBACK] = [0, 0x00, 0xFF] + [0] * 13
    return bank, cols


def index_maps(palettes, bank, cols):
    """For each group: its palette index -> the index of that colour in its bank."""
    out = []
    for g, p in enumerate(palettes):
        m = [0] * 16
        for i, v in enumerate(p):
            if i and v is not None:
                m[i] = cols[bank[g]].index(v, 1)
        out.append(m)
    return out


# ------------------------------------------------------------------------------------------- patterns

def pat16(rows, x0, y0, imap):
    """128 bytes: the 16 x 16 block at (x0, y0) of rows (out of range = transparent), indices through imap."""
    out = bytearray(128)
    for y in range(16):
        for x in range(0, 16, 2):
            def px(xx):
                yy, xx = y0 + y, x0 + xx
                if 0 <= yy < len(rows) and 0 <= xx < len(rows[0]):
                    return imap[rows[yy][xx]]
                return 0
            out[y * 8 + x // 2] = px(x) << 4 | px(x + 1)
    return bytes(out)


def store_image(b, rows, imap):
    """The patterns of a box as the engine uploads them: 16 wide 128 bytes, 24 wide 256 (N6 0 columns 0-15, N6 1
    columns 16-23), 32 x 32 512 (top left, top right, bottom left, bottom right)."""
    if b['h'] == 32:
        return b''.join(pat16(rows, x, y, imap) for y, x in ((0, 0), (0, 16), (16, 0), (16, 16)))
    if b['w'] == 24:
        return pat16(rows, 0, 0, imap) + pat16(rows, 16, 0, imap)
    return pat16(rows, 0, 0, imap)


def plain_rows(b, ink):
    """The one-colour look of a box: ink pixels in index `ink`, masked black 1, else transparent."""
    rows = [[0] * b['w'] for _ in range(b['h'])]
    for x, y, key, bit, role, dflt in box_pixels(b):
        rows[y][x] = ink if role == 1 else (1 if role == 2 else 0)
    return rows


def dominant(rows, pal):
    """The most frequent colour of an image other than black (8-bit), or None."""
    import collections
    c = collections.Counter(pal[v] for r in rows for v in r if v and pal[v] not in (None, 0x00))
    return c.most_common(1)[0][0] if c else None


# ------------------------------------------------------------------------------------------- box table (in the build)

def box_table(boxes, groups, palettes):
    """Bytes stored in the build for recolour and the identity: groups (name, 16 colours), then boxes."""
    out = bytearray(MAGIC)
    out += len(groups).to_bytes(2, 'little') + len(boxes).to_bytes(2, 'little')
    for name, p in zip(groups, palettes):
        nb = name.encode()
        pp = [(v if v is not None else 0) for v in p]
        out += bytes([len(nb)]) + nb + bytes(pp + [0] * (16 - len(pp))) + bytes([len(p)])
    for b in boxes:
        v = b['variant'].encode()
        out += bytes([PATHS.index(b['path'])]) + b['graphic'].to_bytes(2, 'little') + b['copy'].to_bytes(2, 'little')
        out += bytes([b['shift'] & 255, b['shift'] >> 8, len(v)]) + v + bytes([b['w'], b['h'], b['group'], b['ink']])
        out += len(b['raw']).to_bytes(2, 'little') + b['raw']
    return bytes(out)


def parse_box_table(data):
    """box_table's bytes -> (boxes, groups, palettes)."""
    if data[:6] != MAGIC:
        raise ValueError('no Bubble Bobble box table in this build')
    ng, nbx = int.from_bytes(data[6:8], 'little'), int.from_bytes(data[8:10], 'little')
    at = 10
    groups, palettes = [], []
    for _ in range(ng):
        n = data[at]
        groups.append(data[at + 1:at + 1 + n].decode())
        at += 1 + n
        p = list(data[at:at + 16])
        ln = data[at + 16]
        p = [None] + p[1:ln]
        palettes.append(p)
        at += 17
    boxes = []
    for _ in range(nbx):
        path = PATHS[data[at]]
        g, c = int.from_bytes(data[at + 1:at + 3], 'little'), int.from_bytes(data[at + 3:at + 5], 'little')
        shift = data[at + 5] | data[at + 6] << 8
        lv = data[at + 7]
        var = data[at + 8:at + 8 + lv].decode()
        at += 8 + lv
        w, h, grp, ink = data[at:at + 4]
        ln = int.from_bytes(data[at + 4:at + 6], 'little')
        raw = bytes(data[at + 6:at + 6 + ln])
        at += 6 + ln
        boxes.append(dict(path=path, graphic=g, copy=c, shift=shift, variant=var, w=w, h=h, group=grp, ink=ink,
                          raw=raw))
    return boxes, groups, palettes


def palettes_of(lay):
    """The layout's group palettes as 8-bit colours: [None, 0x00, ...] per group."""
    return [[None] + list(v[1:]) for v in lay['next_rrrgggbb'].values()]


def identity(table):
    """The colour identity (docs/COLOURS.md "Identity") of a box table."""
    boxes, groups, palettes = parse_box_table(table)
    raw = b''.join(b['raw'] for b in boxes)
    geo = [(b['path'], b['graphic'], b['copy'], b['shift'], b['variant'], b['w'], b['h'], groups[b['group']], b['ink'])
           for b in boxes]
    return dict(schema=1, game='bubble_bobble', engine='bubble_bobble', keys=KEYS,
                inputs=hashlib.md5(raw).hexdigest(),
                geometry=hashlib.md5(json.dumps([geo, palettes]).encode()).hexdigest())


# ------------------------------------------------------------------------------------------- the look's data

def mode_of(b):
    """The engine's draw mode of a handler box (V_W): A aligned 2, shifted 3, A' 4, D 5."""
    return {'A': 2 if b['w'] == 16 else 3, "A'": 4, 'D': 5}[b['path']]


def variant_of(b, groups):
    """The record's variant byte: A Bub 0 / Bob 1, A' D380 the selector, else 0xFF (any)."""
    if b['path'] == 'A' and groups[b['group']] in ('Bub', 'Bob'):
        return 1 if groups[b['group']] == 'Bob' else 0
    if b['path'] == "A'" and b['variant']:
        return int(b['variant'])
    return 0xFF


def e_sum(raw):
    """The E hook's checksum of a 32 x 32 source (128 bytes): A = rlc(A + byte) for each byte."""
    a = 0
    for v in raw[:128]:
        a = (a + v) & 255
        a = ((a << 1) | (a >> 7)) & 255
    return a


def b_index(b):
    """The B table entry of a box: a power-up's type (0-15), or 16 + the food graphic's number."""
    if b['graphic'] < 0x5E40:
        return int(b['variant'])
    return 16 + (b['graphic'] - 0x5E40) // 32


class Look:
    """Everything a look puts in the build, from the box table: enhanced (painted, from cmap) or plain (one colour a
    kind, plain_colours). Attributes: palette (256), resident (the pattern bytes from RES_SLOT to slot 63), images
    (A / A' / D records: (box index, mode, variant, store bytes)), banks, btab / ctab / etab (the main-loop tables)."""

    def __init__(self, table, cmap=None, plain=None):
        self.boxes, self.groups, self.palettes = parse_box_table(table)
        self.bank, self.cols = pack(self.palettes)
        self.imaps = index_maps(self.palettes, self.bank, self.cols)
        self.enhanced = plain is None
        self.rows = {}
        if self.enhanced:
            for i, b in enumerate(self.boxes):
                self.rows[i] = image(b, cmap or {})
            self.palette = bytes(v for c in self.cols for v in c)
        else:
            self._plain(plain)
        self.resident = bytearray((64 - RES_SLOT) * 256)
        self.btab = [None] * N_BT
        self.ctab = {}
        self.etab = []
        for i, b in enumerate(self.boxes):
            if b['path'] == 'B':
                p = B_PAT + b_index(b)
                self.btab[b_index(b)] = (b['graphic'], p, self.bank[b['group']], i)
            elif b['path'] in ('C', "C'", "C''"):
                p = C_PAT + C_GRAPHICS.index(b['graphic'])
                self.ctab[b['graphic']] = (p, self.bank[b['group']], i)
            elif b['path'] == 'E':
                p = E_PAT + 4 * len(self.etab)
                self.etab.append((b['copy'], e_sum(b['raw']), p, self.bank[b['group']], i))
            else:
                continue
            data = store_image(b, self.rows[i], self.imaps[b['group']])
            at = (p - 2 * RES_SLOT) * 128
            self.resident[at:at + len(data)] = data
        if len(self.etab) > 8 or len({(e[0], e[1]) for e in self.etab}) != len(self.etab):
            raise ValueError('E images: more than 8, or two with one source and checksum')
        self.records = []
        for i, b in enumerate(self.boxes):
            if b['path'] in ('A', "A'", 'D'):
                self.records.append((i, mode_of(b), variant_of(b, self.groups),
                                     store_image(b, self.rows[i], self.imaps[b['group']])))

    def _plain(self, colours):
        """One colour a kind: colours = {group name: 8-bit colour} for B / C / E groups; the A kinds' colours sit at
        index 2 of their banks (nexclash/bubble_bobble.py KINDS, given as colours['bank N']), the B / C / E groups'
        at indexes 3 up of the bank the painting packs them in."""
        cols = [[0, 0x00] + [0] * 14 for _ in range(16)]
        for b in range(16):
            cols[b][2] = colours.get('bank %d' % b, 0xFF)
        nxt = [3] * 16
        ink = {}
        for g, name in enumerate(self.groups):
            if name not in colours:
                continue
            k = self.bank[g]
            if nxt[k] > 15:
                raise ValueError('plain look: bank %d is full' % k)
            cols[k][nxt[k]] = colours[name]
            ink[g] = nxt[k]
            nxt[k] += 1
        self.cols_plain = cols
        self.palette = bytes(v for c in cols for v in c)
        ident = list(range(16))
        self.imaps = [ident] * len(self.groups)
        for i, b in enumerate(self.boxes):
            if b['path'] in ('B', 'C', "C'", "C''", 'E'):
                if b['group'] not in ink:
                    raise ValueError('plain look: no colour for %s' % self.groups[b['group']])
                self.rows[i] = plain_rows(b, ink[b['group']])
            else:
                self.rows[i] = plain_rows(b, 2)

    def expected(self, i):
        """{(x, y): (bank, index)} of box i's image (box-relative), the sprites' truth."""
        b = self.boxes[i]
        m = self.imaps[b['group']]
        k = self.bank[b['group']] if (self.enhanced or b['path'] in ('B', 'C', "C'", "C''", 'E')) else None
        return {(x, y): (k, m[v]) for y, r in enumerate(self.rows[i]) for x, v in enumerate(r) if v}
