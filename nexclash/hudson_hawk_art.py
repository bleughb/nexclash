"""Hudson Hawk's figures as ready sprite patterns (engine hudson_hawk): every image of the game's graphic tables with its
body, its 1-pixel outline and its one fixed colour, made once at build time from the snapshot's banks 4 and 6 (no code
writes them over the whole recording) and copied by the plot hook as they are.

An image: width in bytes, rows, then (inside, graphic) byte pairs, unshifted. Pixel values: 1 the black lines (graphic
bits), 2 the body (inside bits, less the surround the game's mask clears round the figure: figoutline.trim), 3 the
outline (one colour for every figure, asm COL_LINE), 0 transparent.
Paint (docs/COLOURS.md): values 4-15 are the same twelve Spectrum colours in every palette offset; a key is
BANK:ADDRESS:row:byte, the row and byte from one before the image's box to one past it (the outline may lie there).
"""
import hashlib

from . import coloursheet as cs, figoutline, recolour as rc, sitetable

S = sitetable.load('hudson_hawk').site
WIN, BANK_N, SCREEN = 0xC000, 0x4000, 0x4000        # not-address: where a bank is paged, a bank's size, where the 64K view starts
NIMG, RECLEN, PATLEN, MAGIC = 192, 9, 128, 0x5A     # not-address: asm NIMG, RECLEN, PATLEN, MAGIC
PAGE = 0x2000                                       # not-address: an 8K page
FIRST_BANK, BANKS = 20, 6                           # the 16K banks of the patterns
LINE, BODY, RING = 1, 2, 3                          # pixel values
BODY8 = bytes.fromhex('0002A0A21416B4B60003E0E71C1FFCFF')     # palette offset (paper + 8 * bright) -> RRRGGGBB (asm colours)
FIXED8 = bytes.fromhex('B603E0E71C1FFCFF02A01416B4')          # pixel values 3-15 (asm fixed)
GRAPHICS = {4: 'c213bcdb', 6: '7b25ed10'}           # first 8 digits of the graphic banks' MD5s
COLOURS = 'docs/profiles/hudson_hawk_colours.json'

# One fixed colour a figure type (palette offset: paper + 8 * bright), never read from the screen at run time: change one here
# after a board test, nothing else. The object sets of a type: set 2 * n and 2 * n + 1 hold the same images facing right and left.
# Hawk: the owner's choice (2026-12-22). The others: one of the commonest cell colours under the type over the whole recording.
WHITE, YELLOW, CYAN, BRIGHT_CYAN, BRIGHT_WHITE = 7, 6, 5, 13, 15       # 7 dark white: Spectrum white, not bright
TYPES = (('Hawk', ('hero',), WHITE), ('the ball', ('item',), WHITE), ('things to take', (0,), WHITE), ('drips', (1,), CYAN),
         ('birds', (2, 3, 4, 5), CYAN), ('steam', (6,), WHITE), ('wheels', (7,), WHITE), ('arrows and coins', (8,), WHITE),
         ('stars', (9,), WHITE), ('cameras', (10,), CYAN), ('ropes', (11,), YELLOW), ('shots and divers', (12, 13), CYAN),
         ('dogs', (14, 15), WHITE), ('guards', (16, 17, 18, 19), CYAN), ('riders', (20, 21, 22, 23), YELLOW),
         ('throwers', (24, 25), YELLOW), ('gunmen', (26, 27, 28, 29), YELLOW), ('cooks', (30, 31, 32, 33), CYAN),
         ('robots', (34, 35, 36, 37, 38, 39), CYAN), ('bombs', (40, 41), BRIGHT_WHITE), ('jumpers', (42, 43), CYAN),
         ('nuns', (44, 45, 46, 47), YELLOW), ('porters', (48, 49), BRIGHT_WHITE), ('hands', (50, 51), WHITE),
         ('busts', (52,), BRIGHT_WHITE), ('props', (53,), WHITE), ('mice', (54, 55), BRIGHT_WHITE), ('the last guard', (56, 57), BRIGHT_CYAN))
MIXED = ('mixed', tuple(range(58, 64)), WHITE)      # sets that mix other types' images: an image keeps its own type's colour
TYPE_OF = {u: t for t in TYPES + (MIXED,) for u in t[1]}


class Image:
    """One image: .bank, .addr, .end (the byte past it), .w, .rows, .type, .colour, .ink / .inside {(x, y)} of its box."""

    def __init__(self, bank, addr, data, users):
        self.bank, self.addr = bank, addr
        at = addr - WIN
        self.w, self.rows = data[at], data[at + 1]
        raw = data[at + 2:at + 2 + 2 * self.w * self.rows]
        self.end = addr + 2 + 2 * self.w * self.rows
        bits = lambda o: {(8 * k + b, y) for y in range(self.rows) for k in range(self.w) for b in range(8)
                          if raw[2 * (y * self.w + k) + o] >> (7 - b) & 1}
        self.inside, self.ink = bits(0), bits(1)
        self.users = users
        # an image two types share has one colour: Hawk's and the ball's first, then the type whose sets name it most often
        own = [TYPE_OF[u] for u in users]
        self.type, _, self.colour = min(own, key=lambda t: (t[0] not in ('Hawk', 'the ball'), t is MIXED, -own.count(t), -TYPES.index(t) if t in TYPES else 0))

    def key(self, x, y):
        return '%d:%04X:%d:%d' % (self.bank, self.addr, y, x >> 3), x & 7


def close(ink, inside):
    """The figure's pixels, a one-pixel hole of the mask (its four neighbours inside) closed. -> inside pixels"""
    full = ink | inside
    near = {(x + dx, y + dy) for x, y in full for dx, dy in figoutline.NEAR4} - full
    return full | {(x, y) for x, y in near if all((x + dx, y + dy) in full for dx, dy in figoutline.NEAR4)}


def picture(ink, inside, ring=True):
    """{(x, y): pixel value}: the black lines, the body and the 1-pixel outline of a figure's pixels."""
    body, line = figoutline.trim(ink, close(ink, inside))
    out = dict.fromkeys(line, RING) if ring else {}
    out.update(dict.fromkeys(body, BODY))
    out.update(dict.fromkeys(ink, LINE))
    return out


def images(flat, banks):
    """flat: the snapshot's 0x4000-0xFFFF; banks: {4: bytes, 6: bytes}. -> [Image], Hawk's first (the hook searches in
    this order)."""
    peek = lambda a: flat[a - SCREEN]
    word = lambda a: peek(a) | peek(a + 1) << 8
    who = {}
    hero = S('local.art.hero') - WIN
    for i in range(58):                             # not-address: Hawk's images
        who.setdefault((6, banks[6][hero + 2 * i] | banks[6][hero + 2 * i + 1] << 8), []).append('hero')
    who.setdefault((4, S('local.art.item')), []).append('item')
    for g in range(512):                            # not-address: set * 8 + frame
        v = peek(S('local.art.frames') + g)
        for v in () if v == 0xFF else (0x7F, 0xFF) if v == 0x7F else (v,):
            n = v & 0x7F
            who.setdefault((6 if 80 <= n < 98 else 4, word(S('local.art.pointers') + 2 * n)), []).append(g >> 3)
    out = []
    for (bank, addr), users in who.items():
        w, rows = banks[bank][addr - WIN], banks[bank][addr - WIN + 1]
        if 1 <= w <= 8 and 1 <= rows <= 100 and addr + 2 + 2 * w * rows <= 0x10000:     # not-address: a real image (two table entries are none)
            out.append(Image(bank, addr, banks[bank], users))
    return out


def painted(im, pix, cmap, used=None):
    """The picture with a colour map's pixels: a colour nibble draws there, the mask's bits are transparent."""
    if not cmap:
        return pix
    out = dict(pix)
    for y in range(-1, im.rows + 1):
        for x in range(-8, 8 * im.w + 8):
            key, bit = im.key(x, y)
            e = cmap.get(key)
            if e is None:
                continue
            if used is not None:
                used.add(key)
            if len(e) > 3 and e[3] >> (7 - bit) & 1:
                out.pop((x, y), None)
            elif e[2][bit]:
                out[(x, y)] = e[2][bit]
    return out


def compile_art(ims, cmap=None, ring=True):
    """-> (low bytes, records, {bank: 16384 bytes}): what the hook reads (asm t_low, t_rec) and the pattern pages."""
    low, recs, used = bytearray(NIMG), bytearray(NIMG * RECLEN), set()
    pages = [bytearray([MAGIC]).ljust(PAGE, b'\0') for _ in range(2 * BANKS)]
    free = [PATLEN] * len(pages)
    if len(ims) > NIMG:
        raise ValueError('%d images, room for %d' % (len(ims), NIMG))
    for n, im in enumerate(ims):
        whole = picture(im.ink, im.inside)                                 # the layout is the outline build's, with or without it
        pix = painted(im, whole if ring else picture(im.ink, im.inside, False), cmap, used)
        box = set(whole) | set(pix)
        x0, y0 = min(p[0] for p in box), min(p[1] for p in box)
        tw, th = (max(p[0] for p in box) - x0) // 16 + 1, (max(p[1] for p in box) - y0) // 16 + 1
        need = PATLEN * tw * th
        p = next((i for i, f in enumerate(free) if f + need <= PAGE), None)
        if p is None:
            raise ValueError('the patterns do not fit in %d banks' % BANKS)
        at = free[p]
        free[p] += need
        for (x, y), v in pix.items():
            u, r = x - x0, y - y0
            o = at + PATLEN * (r // 16 * tw + u // 16) + (r & 15) * 8 + (u & 15) // 2
            pages[p][o] |= v if u & 1 else v << 4
        low[n] = im.end & 0xFF
        recs[n * RECLEN:(n + 1) * RECLEN] = bytes((im.end >> 8 & 0xFF, im.rows, 2 * FIRST_BANK + p, at & 0xFF, at >> 8,
                                                   x0 & 0xFF, y0 & 0xFF, th << 4 | tw, im.colour << 4))
    if cmap and set(cmap) - used:
        raise ValueError('unknown paint keys: %s' % sorted(set(cmap) - used)[:4])
    return bytes(low), bytes(recs), {FIRST_BANK + i: bytes(pages[2 * i] + pages[2 * i + 1]) for i in range(BANKS)}


def load_colours():
    import os
    return cs.load(rc.build_colours_path(os.path.join(rc.HERE, COLOURS)))


def identity(banks):
    """docs/COLOURS.md RECOLOUR: what a paint file's keys and colours mean."""
    return dict(schema=1, game='hudson_hawk', engine='hudson_hawk', keys='bank:address:row:byte of the unshifted image, one round its box v1',
                inputs={'graphics': hashlib.md5(bytes(banks[4]) + bytes(banks[6])).hexdigest()}, geometry=None)


def write_sheets(ims, banks, directory, cmap=None):
    """The painting sheets (docs/COLOURS.md): PLAYER, and FIGURES (every other image once)."""
    import os
    for name, some in (('PLAYER', [i for i in ims if i.type == 'Hawk']), ('FIGURES', [i for i in ims if i.type != 'Hawk'])):
        comps = cs.Collector(family=lambda p: p['group'])
        for im in some:
            pix, px, ent = picture(im.ink, im.inside), [], {}
            for y in range(-1, im.rows + 1):
                for x in range(-8, 8 * im.w + 8):
                    key, bit = im.key(x, y)
                    v = pix.get((x, y), 0)
                    ent[key] = ['%04X' % im.end, im.w]
                    px.append((x + 8, y + 1, key, bit, 0 if not v else 1 if v == LINE else 2, v))
            comps.add_frame([dict(id=(im.bank, im.addr), size=im.rows, w=8 * im.w + 16, h=im.rows + 2, x=0, y=0, mir=0, group=name, pixels=px,
                                  entries=ent)])
        rgb = cs.palette_rgb(bytes((0, 0, BODY8[WHITE])) + FIXED8)
        png = os.path.join(directory, 'hudson_hawk_%s_PAINTING_SPRITES.png' % name)
        cs.write(cs.choose(comps.composites(), {(i.bank, i.addr): i.rows for i in some}), png, png[:-4] + '_layout.json', rgb, cmap or {},
                 paint_clear=True, identity=identity(banks))
