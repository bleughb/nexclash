"""Enduro Racer, "Painted scenery": the paintings as the picture pack beside the patch, and what the painted build has to show (games/enduro_racer.md,
docs/formats/NXB.md). asm/enduro_racer_painted.asm draws every view again on Layer 2 from numbers the game has worked out: the road's edges, each plot's
picture and place, its texts; asm/enduro_racer_pack.asm reads the pack on the Next.

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    objects.json    palette: colours of numbers 1 to 95 (RGB, 0 is see-through); pictures: [{address (of the game's picture), of, w, h, dots: h rows of w
                    numbers in two hex digits}]; sets: {rider: {name: {number: its other number}}, jeep: the same}, the first of rider is the player's own
    road.json       by stage "1" to "5": road, kerb, left, right [light, dark], kerb_shade, marks, and for stage 5 sea_marks (RGB)
    skies/s1.png to s5.png     256 x 112, a ring, numbers 96 to 223
    hud/panel.png 256 x 40, thin.png (rows of 32 cells: 0 to 9, A to Z, eight signs, per cent; twice, the second in other colours), big.png (ten digits of 16 x 16),
                    countdown.png (3, 2, 1, each 64 x 80), go.png (128 x 64); one palette, 0, 16 and 32 see-through
    pages/          the title, the credits, the menu, the names (nexclash/enduro_racer_pages.py); without it these stay the game's own
Without them the engine builds what it built before.

Codec nxc.enduro-racer-painted-zx0@1:
    kind 0, number 0: a byte, how many pages there are
    kind 1, number n: pages 6 n to 6 n + 5 at most: a u16 length each, then as many ZX0 streams of 8,192 bytes, in the order of memory (PG_SKY on)
    kind 2, number 0: the pages outside the race, in the same way: their shared art and their pictures (PG_ART on); number 1: the title's picture
        (Layer 2 itself).
    kind 3, number n: for "Enhanced movement" on a Next with 2 MB, pages 9 n to 9 n + 8 at most of its second megabyte, in the same way: every thing in
        many sizes (nexclash/enduro_racer_sizes.py). A pack without kind 3 and a patch that does not know it go together: the sizes are then the game's
    A pack without kind 2, and a patch that does not know it, go together: those pages are then the game's own
"""
import json
import os
import struct
from collections import Counter

GAME_ID, FITS, CODEC, SYSTEM = 'enduro-racer-1987', 'enduro-racer.race.1', 'nxc.enduro-racer-painted-zx0@1', 'spectrum-next'
TOGGLE = 'Painted scenery'
PAGE, PACK_BASE = 8192, 0xE000                        # not-address: the reader's slot
READ, HOOK, PACK_BANK = 16, 17, 8                     # the asm's PG_READ, PG_HOOK
L2A, L2B, SKY, TAB, HUD, GLY, OBJ, LAST = 32, 38, 44, 64, 65, 67, 68, 95     # its other pages
PART, SIZES, MAX_ENTRY, ENTRIES = 6, 9, 5 * PAGE, 16
STAGES, HORIZON = 5, 112
TEXT, PLATE, GROUND, ICE, BIG = 224, 224, 240, 44, 88
KERB, SHADE, LEFT, RIGHT, MARK = 242, 244, 245, 247, 249
T_SPR, T_IDX, T_PIC, T_LOC, T_CNT = 0xA00, 0xC00, 0xE00, 0x1200, 0x1700      # not-address: in the tables' page
PERCENT = 44                                          # over the view only (how far the race went); the game has it at @
SHEET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.,:\'"!?-'         # hud/thin.png, 32 to a row
CODES = {**{ord(c): i for i, c in enumerate(SHEET)}, 0x40: PERCENT}
RIDERS, JEEPS = ('DC9B', 'D6DE', 'D49A', 'D28B'), ('CEEE',)      # the pictures the game draws other riders and its vehicles with
COUNT = ((96, 64), (96, 64), (96, 64), (56, 72))      # 3, 2, 1, GO: left top


def folder():
    f = os.environ.get('NEXCLASH_PAINTINGS')
    if f and not os.path.isdir(f):
        raise ValueError('NEXCLASH_PAINTINGS: no such folder: %s' % f)
    return f or None


def pair(rgb):
    """RGB 0 to 255 -> the two bytes of a colour of the Next. The one Layer 2 takes for see-through becomes its neighbour."""
    r, g, b = ((v * 7 + 127) // 255 for v in rgb)
    if r << 5 | g << 2 | b >> 1 == 0xE3:              # not-address: a colour
        g = 1
    return bytes((r << 5 | g << 2 | b >> 1, b & 1))


class Art(object):
    """The paintings as numbers: every picture an array, the palettes, and the pages of the pack."""

    def __init__(self, paint):
        import numpy as np
        from PIL import Image
        self.np = np

        def load(name, size):
            im = Image.open(os.path.join(paint, *name.split('/')))
            if im.mode != 'P' or im.size != size:
                raise ValueError('%s: %s %s, a palette picture of %d x %d is wanted' % ((name, im.mode, im.size) + size))
            pal = im.getpalette()
            return np.array(im, np.uint8), [tuple(pal[3 * i:3 * i + 3]) for i in range(len(pal) // 3)]
        with open(os.path.join(paint, 'objects.json')) as f:
            o = json.load(f)
        with open(os.path.join(paint, 'road.json')) as f:
            self.road = json.load(f)
        # the panel, its letters and digits
        thin, hud = load('hud/thin.png', (256, 32))
        big, _ = load('hud/big.png', (160, 16))
        panel, _ = load('hud/panel.png', (256, 40))
        count, _ = load('hud/countdown.png', (192, 80))
        go, _ = load('hud/go.png', (128, 64))
        clear = lambda a: np.where(np.isin(a, (0, 16, 32)), 0, a).astype(np.uint8)
        thin, big, panel, count, go = (clear(a) for a in (thin, big, panel, count, go))
        cell = lambda a, r, c: a[8 * r:8 * r + 8, 8 * c:8 * c + 8]
        self.glyphs = np.zeros((128, 8, 8), np.uint8)
        for i in range(44):
            self.glyphs[i], self.glyphs[ICE + i] = cell(thin, i // 32, i % 32), cell(thin, 2 + i // 32, i % 32)
        for d in range(10):
            for q in range(4):
                self.glyphs[BIG + 4 * d + q] = cell(big, q // 2, 2 * d + q % 2)
        self.panel = np.zeros((48, 256), np.uint8)
        self.panel[:40] = panel
        over = lambda a: np.where(a > 0, a.astype(int) + TEXT, 0).astype(np.uint8)
        signs = np.concatenate([self.glyphs[:ICE], cell(thin, 1, PERCENT - 32)[None]])
        self.blank = [i for i in range(len(signs)) if not signs[i].any()]        # letters the painting has not got
        if max(signs.max(), count.max(), go.max()) > 15:
            raise ValueError('hud: the letters, the countdown and GO have the numbers 0 to 15')
        self.letters = over(signs)
        self.count = [over(count[:, 64 * i:64 * i + 64]) for i in range(3)] + [over(go)]
        # skies and colours
        own = [tuple(c) if c else (0, 0, 0) for c in o['palette']]
        if len(own) > 96:
            raise ValueError('objects.json: %d colours, 95 at most' % (len(own) - 1))
        self.skies, self.palettes = [], []
        for s in range(STAGES):
            sky, pal = load('skies/s%d.png' % (s + 1), (256, HORIZON))
            if sky.min() < 96 or sky.max() >= TEXT:
                raise ValueError('skies/s%d.png: numbers %d to %d, 96 to 223 are there' % (s + 1, sky.min(), sky.max()))
            self.skies.append(sky)
            r, c = self.road[str(s + 1)], [(0, 0, 0)] * 256
            c[:len(own)] = own
            c[96:TEXT] = (pal + [(0, 0, 0)] * 256)[96:TEXT]
            c[TEXT:TEXT + 16] = [(0, 0, 36)] + list(hud[1:16])
            c[GROUND:GROUND + 11] = [tuple(v) for v in r['road'] + r['kerb'] + [r['kerb_shade']] + r['left'] + r['right'] + [r['marks'], r.get('sea_marks', r['marks'])]]
            self.palettes.append(b''.join(pair(v) for v in c))
        self.sprites = b''.join(pair(v) for v in (hud + [(0, 0, 0)] * 256)[:256])
        # the objects: a picture that is another's lower part is that other one
        self.pictures = {}
        for p in o['pictures']:
            a = np.frombuffer(bytes.fromhex(''.join(p['dots'])), np.uint8).reshape(p['h'], p['w'])
            if a.max() >= len(own) or p['w'] & 7:
                raise ValueError('objects.json: %s' % p['address'])
            self.pictures[int(p['address'], 16)] = (a, p['of'])
        for a in sorted(self.pictures):
            for b in sorted(self.pictures):
                if b >= a:
                    break
                (pa, of), (pb, _) = self.pictures[a], self.pictures[b]
                w = pb.shape[1] // 8
                if a - b < w * pb.shape[0]:
                    if (a - b) % w or pa.shape[1] != 8 * w or (pb[(a - b) // w:][:pa.shape[0]] != pa).any() or (a - b) // w + pa.shape[0] > pb.shape[0]:
                        raise ValueError('objects.json: %04X is not the lower part of %04X' % (a, b))
                    del self.pictures[a]
                    break

        def looks(name):
            out = []
            for m in o['sets'][name].values():
                t = np.arange(256, dtype=np.uint8)
                for k, v in m.items():
                    t[int(k)] = v
                out.append(t)
            return out
        riders, jeeps = looks('rider'), looks('jeep')
        self.looks, self.own = {'rider': riders, 'jeep': jeeps}, o['palette']
        self.sets = {a: [t[p] for t in (riders if of in RIDERS else jeeps if of in JEEPS else [np.arange(256, dtype=np.uint8)])] for a, (p, of) in self.pictures.items()}

    def find(self, address):
        """A plot's picture address -> (the picture's own address, rows left out at its top), or None"""
        for a, (p, _) in self.pictures.items():
            w = p.shape[1] // 8
            if a <= address < a + w * p.shape[0] and not (address - a) % w:
                return a, (address - a) // w
        return None

    def pages(self):
        """The pages of memory from SKY on"""
        np, out = self.np, []
        for s in self.skies:
            b = s.tobytes().ljust(4 * PAGE, b'\0')
            out += [b[i:i + PAGE] for i in range(0, len(b), PAGE)]
        store, spot, spare = [bytearray()], {}, [bytearray() for _ in self.skies]        # spare: the half page behind each sky

        def put(a):
            key = a.tobytes(), a.shape
            if key in spot:
                return spot[key]
            w = a.shape[1]
            for i, b in enumerate(spare):                       # whole, each row in one page
                if len(b) + a.size <= PAGE // 2:
                    spot[key] = SKY + 4 * i + 3, 0x9000 + len(b)  # not-address: the page in slot 4
                    b += a.tobytes()
                    return spot[key]
            if len(store[-1]) + w > PAGE:
                store.append(bytearray())
            spot[key] = OBJ + len(store) - 1, 0x8000 + len(store[-1])  # not-address: the page in slot 4
            for row in a:
                if len(store[-1]) + w > PAGE:
                    store.append(bytearray())
                store[-1] += row.tobytes()
            return spot[key]
        tab, locs, order = bytearray(PAGE), bytearray(), sorted(self.pictures)
        for s, p in enumerate(self.palettes):
            tab[512 * s:512 * s + 512] = p
        tab[T_SPR:T_SPR + 512] = self.sprites
        for i, a in enumerate(order):
            h, w = self.pictures[a][0].shape
            at = T_PIC + 8 * (i + 1)
            tab[at:at + 7] = struct.pack('<HBBBH', a, w // 8, h, len(self.sets[a]), 0x8000 + T_LOC + len(locs))  # not-address: the page in slot 4
            for q in self.sets[a]:
                locs += struct.pack('<BHB', *put(q), 0)
        if len(order) > 126 or len(locs) > T_CNT - T_LOC:
            raise ValueError('objects.json: too many pictures')
        tab[T_LOC:T_LOC + len(locs)] = locs
        for hi in range(256):
            tab[T_IDX + hi] = sum(a >> 8 <= hi for a in order)
        for i, (a, (x, y)) in enumerate(zip(self.count, COUNT)):
            tab[T_CNT + 8 * i:T_CNT + 8 * i + 8] = struct.pack('<BHBBHB', *put(a), a.shape[1] // 8, a.shape[0], x, y)
        base = b''.join(self.panel[16 * (p // 16):16 * (p // 16) + 16, 16 * (p % 16):16 * (p % 16) + 16].tobytes() for p in range(48))
        hud = base.ljust(12288, b'\0') + self.letters.tobytes().ljust(4096, b'\0')
        for i, b in enumerate(spare):
            out[4 * i + 3] = out[4 * i + 3][:PAGE // 2] + bytes(b).ljust(PAGE // 2, b'\0')
        out += [bytes(tab), hud[:PAGE], hud[PAGE:], self.glyphs.tobytes()] + [bytes(b).ljust(PAGE, b'\0') for b in store]
        if SKY + len(out) - 1 > LAST:
            raise ValueError('the paintings take pages to %d, %d is the last' % (SKY + len(out) - 1, LAST))
        return out


def picture_pack(paint):
    """-> (the .nxb's bytes, what each entry is and is made from, the Art, its pages)"""
    from concurrent.futures import ThreadPoolExecutor
    from . import nxb, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    art = Art(paint)
    pages, others = art.pages(), []
    if os.path.isdir(os.path.join(paint, 'pages')):
        from . import enduro_racer_pages as pg
        art.outside = pg.Pages(os.path.join(paint, 'pages'))
        art.outside.store, title = art.outside.memory(nxc.zx0)
        others = [(art.outside.store, 'the letters, the credits, the menu, its boxes, the names'), (title, 'the title')]
    from . import enduro_racer_sizes as sz
    art.sizes = sz.Sizes(art, art.own)
    with ThreadPoolExecutor(3) as pool:
        s = list(pool.map(nxc.zx0, pages))
        far = list(pool.map(nxc.zx0, art.sizes.pages))
        more = [list(pool.map(nxc.zx0, p)) for p, _ in others]
    def entry(part):
        data = struct.pack('<%dH' % len(part), *map(len, part)) + b''.join(part)
        if len(data) > MAX_ENTRY or max(map(len, part)) > PAGE:
            raise ValueError('an entry of %d bytes, %d at most' % (len(data), MAX_ENTRY))
        return data
    e, made = {nxb.key(0, 0): bytes((len(pages),))}, [{'key': nxb.key(0, 0), 'kind': 0, 'number': 0, 'from': ['objects.json'], 'what': 'the number of pages'}]
    for n, i in enumerate(range(0, len(pages), PART)):
        part = s[i:i + PART]
        e[nxb.key(1, n)] = entry(part)
        made.append({'key': nxb.key(1, n), 'kind': 1, 'number': n, 'from': ['objects.json', 'road.json', 'skies', 'hud'], 'what': 'pages %d to %d' % (SKY + i, SKY + i + len(part) - 1)})
    for n, (part, (_, what)) in enumerate(zip(more, others)):
        e[nxb.key(2, n)] = entry(part)
        made.append({'key': nxb.key(2, n), 'kind': 2, 'number': n, 'from': ['pages'], 'what': what})
    for n, i in enumerate(range(0, len(far), SIZES)):
        part = far[i:i + SIZES]
        e[nxb.key(3, n)] = entry(part)
        made.append({'key': nxb.key(3, n), 'kind': 3, 'number': n, 'from': ['objects.json'], 'what': 'every thing in many sizes, pages %d to %d' % (sz.FIRST + i, sz.FIRST + i + len(part) - 1)})
    if len(e) > ENTRIES:
        raise ValueError('%d entries, the readers take %d (NXB_MAXE)' % (len(e), ENTRIES))
    data, rows = nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)
    return data, rows, art, pages


def _reader(hooks, name, path=None):
    """The reader's page with the way in at its end. name: its block"""
    from . import nxb
    y = {k: int(v, 16) for k, v in hooks['syms'].items()}
    page = nxb.reader_page(bytes.fromhex(hooks[name[0]]), y, PACK_BASE, (GAME_ID, FITS, CODEC), path)
    way = bytes.fromhex(hooks[name[1]])
    page[y['PACKRUN'] - PACK_BASE:y['PACKRUN'] - PACK_BASE + len(way)] = way
    return bytes(page)


def reader_bank(hooks, path=None):
    """Bank 8 as every build of the set has it: the reader's page, the painted hooks' page"""
    return _reader(hooks, ('pack', 'way'), path) + bytes.fromhex(hooks['painted']).ljust(PAGE, b'\0')


MOVE_TOGGLE = 'Enhanced movement'
MREAD, MHOOK, MCODE, MOVED_BANKS = 36, 37, 43, (18, 21)     # the asm's PG_MREAD, PG_MHOOK, PG_MCODE: Layer 2's pictures come there later
MOVE_LINE = 0x1FFF                                    # not-address: in the page of hooks: 1 with the line on


def moved_banks(hooks, on=False, music=None):
    """What "Enhanced movement" brings along, in every build of the set: the pack's reader and the page of hooks assembled for it, the page of the
    pictures in between (asm/enduro_racer_moved.asm). mv_look puts them in place when the line is on and the machine's core can do it."""
    y = {k: int(v, 16) for k, v in hooks['syms'].items()}
    page = bytearray(bytes.fromhex(hooks['ahead']).ljust(PAGE, b'\0'))
    if music:
        page = bytearray(music.dress(page, y, HOOK))
    page[MOVE_LINE] = int(on)
    return {MREAD // 2: _reader(hooks, ('reader', 'reader_way')) + bytes(page), MCODE // 2: bytes(PAGE) + bytes.fromhex(hooks['move']).ljust(PAGE, b'\0')}


# ---- what a view has to show ------------------------------------------------------------------------------------------------

def road_rows(m, S, band=None):
    """The 80 rows of the ground from the game's memory: [(band, None, middle) or (band, how wide a kerb is, where the left and the right one begin)].
    band: something else to have of a distance and how far the player has come, in the place of the band"""
    ph, first, at = ~m[S('local.road.scroll')] & 255, m[S('local.road.first')], S('local.road.list')
    curve, scale, half, off = S('local.road.curve'), S('local.road.scale'), S('local.road.half'), S('local.road.offset')

    def ends(d):
        c = m[curve + d]
        if c == 0xFF:
            return None
        v = c + m[off + 1] if m[off] == 0xC6 else c - m[off + 1]          # not-address: ADD A,n
        v -= 512 if v >= 384 else 0
        p = abs(v) * m[scale + d] * 4 >> 8
        mid = 128 - p if (v < 0) != (m[S('local.road.side')] == 0x28) else 128 + p       # not-address: JR Z
        return mid - m[half + d], mid + m[half + d]
    band = (lambda d, of=band: of(d + ph)) if band else lambda d: int(not (d + ph) & 4)
    out, seen, n, i = [None] * 80, [], first, at
    while n < 80 and m[i] != 0xFF:
        d, run = m[i], 1
        while m[i + run] == d and run < 80:
            run += 1
        e = None if d == 0xFE else ends(d)
        i += run
        if e:
            seen.append(d)
            to = run > 1 and ends(0 if m[i] == 0xFF else m[i])
            step = [((b - a) * 256 // run if b >= a else -((a - b) * 256 // run) - 1) for a, b in zip(e, to)] if to else (0, 0)
            for k in range(min(run, 80 - n)):
                out[n + k] = (band(d), (min(m[scale + d] >> 1, 0x70) >> 3) + 1) + tuple((a * 256 + k * s) >> 8 for a, s in zip(e, step))
        n += run
    have = [k for k in range(80) if out[k]]
    if not have:
        return [(0, None, 128)] * 80
    top, low = have[0], have[-1]
    if seen[0] >= 100:                      # the road goes on to the horizon, five dots narrower a row
        b, _, l, r = out[top]
        wide, twice, move = r - l, l + r, l + r - out[top + 1][2] - out[top + 1][3] if out[top + 1] else 0
        for k in range(top - 1, -1, -1):
            wide, twice = max(0, wide - 5), twice + move
            out[k] = b, 1, (twice - wide) >> 1, (twice + wide) >> 1
    else:                                   # a hill's top: the ground behind it
        mid = out[top][2] + (out[top][3] - out[top][2] >> 1)
        for k in range(top):
            out[k] = (k + 1) >> 2 & 1, None, mid
    for k in range(low - 1, -1, -1):        # a gap: the nearer row's place
        out[k] = out[k] or out[k + 1]
    slope = [out[low][i] - out[low - 4][i] for i in (2, 3)] if low >= 4 and out[low - 4][1] else (0, 0)
    for k in range(1, 80 - low):            # it comes on as the last rows do
        out[low + k] = (band((seen[-1] * 4 - k) >> 2), out[low][1]) + tuple((4 * out[low][2 + i] + k * slope[i]) >> 2 for i in (0, 1))
    return out


def scene(art, stage, turn, rows, marks, objects, texts, count, sizes=None):
    """-> 192 x 256 numbers of the stage's palette. marks: {(row, dot)}; objects: [(distance, kind, record, address, mirrored, x, y, rows)] in the
    game's order; texts: [(column, row, glyph)]; count: what is left of the game's; sizes: with every thing in many sizes (enduro_racer_sizes.Sizes)"""
    np = art.np
    out = np.zeros((192, 256), np.uint8)
    out[:HORIZON] = np.roll(art.skies[stage], turn, 1)
    beach, cut = stage == STAGES - 1, lambda v: max(0, min(256, v))
    for n, r in enumerate(rows):
        line, band = out[HORIZON + n], r[0]
        if r[1] is None:
            line[:cut(r[2])], line[cut(r[2]):] = LEFT + band, RIGHT + band
            continue
        x1, x2, x4 = cut(r[2]), cut(r[2] + r[1]), cut(r[3] + r[1])
        x3 = max(cut(r[3]), x2)
        x4 = x3 if beach else x4
        line[:x1], line[x1:x2], line[x2:x3], line[x3:x4], line[x4:] = LEFT + band, KERB + band, GROUND + band, KERB + band, RIGHT + band
        if r[1] >= 4:
            if 0 <= r[2] < 256:
                line[r[2]] = SHADE
            if not beach and 0 < x4 < 256:
                line[x4 - 1] = SHADE
    for y, x in marks:
        if GROUND <= out[y, x] < KERB or LEFT <= out[y, x] < RIGHT + 2:
            out[y, x] = MARK + (LEFT <= out[y, x] < RIGHT)
    for k, (dist, kind, rec, a, turned, x, y, h) in sorted(enumerate(objects), key=lambda o: (-2 * min(o[1][0], 126) - (o[1][1] == 4), o[0])):
        at = art.find(a)
        if at is None:
            continue
        sets = art.sets[at[0]]
        which = 1 + (rec & 3) if kind == 1 and len(sets) == 5 else rec % 3 if kind == 2 and len(sets) == 3 else 0
        p = sets[which]
        many = sizes and sizes.thing(art, at[0], at[1], kind, art.looks['rider' if len(sets) == 5 else 'jeep'][which] if len(sets) > 1 else np.arange(256, dtype=np.uint8), turned, dist, x, y, h)
        if many:
            put(np, out, *many)
            continue
        put(np, out, p[:at[1] + h, ::-1] if turned else p[:at[1] + h], x, y - at[1])
    if 0 < count < 16:
        g = 3 - (count >> 2)
        put(np, out, art.count[g], *COUNT[g])
    for c, r, g in texts:
        if g is not None:
            put(np, out, art.letters[g], 8 * c, r)
    return out


def put(np, out, p, x, y):
    """A picture into the view, what is outside left out"""
    a, b, c, d = max(0, -x), min(p.shape[1], 256 - x), max(0, -y), min(p.shape[0], 192 - y)
    if a < b and c < d:
        q = p[c:d, a:b]
        to = out[y + c:y + d, x + a:x + b]
        np.copyto(to, q, where=q > 0)
