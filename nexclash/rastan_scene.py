"""Rastan painted: the picture pack beside the patch (.nxb) from the painted levels, backdrops and figures.

The pack is codec nxc.rastan-pages-zx0@2 (asm/rastan_scene.asm says what an entry is and what a part's pages hold): kind 0 the parts for a 1 MB Next, kind 2
for a 2 MB one (finer walls and ground), number 16 * part + 0, 1, 2 ...; part 12 the panel, part 13 the pages outside play (asm/rastan_pages.asm). The paintings are the owner's: they are never in this repository. The folder holds
    levels/A.png ...        a part whole, a dot a dot, see-through dots (255, 0, 255); a field 8,192 by 512, a castle 2,048 by 1,536 from its row 64 on
    levels_small/A.png ...  the same with fewer different blocks
    backdrops/A.png ...     512 dots wide, joined at the sides
    figures.json            the painted figures, their colours, the colours to change by part
    panel/                  panel.png, parts.png with parts.json, letters.png: the panel round the view, in numbers from PANEL_FROM on
    pages/                  title.png, castle.png, end.png: 256 by 192, at most 195 colours; gameover.png: 96 by 16, at most 15
    places.json             of each figure: the pictures of the game that show it (part, address, cells wide, where its box is in the picture); it may
                            lie beside the folder instead

    python -m nexclash.rastan_scene PAINTED_FOLDER OUT.nxb [--parts AB] [--quick]"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

from . import nxb, sitetable, zx0pack

SYSTEM, GAME_ID, FITS, CODEC = 'spectrum-next', 'rastan-saga-1988', 'rastan.parts.3', 'nxc.rastan-pages-zx0@2'
KIND_SMALL, KIND_FINE = 0, 2
PAGE, HEAD, PER_ENTRY = 8192, 16, 6
FIGS, VARS = 0x500, 0x400
SLOT2 = 0x4000                                  # not-address: where the hooks see a part's first page
STEPS_BY = 'place', 'legs'                      # how a figure's four steps are chosen: by its own place, or with the legs of the record behind it
PAGES = {KIND_SMALL: 41, KIND_FINE: 96}         # 8K pages the reader has for a part
RUN_FROM = 13                                   # on a 1 MB Next the pages from here on follow each other; the blocks must be among them
PANEL_PART, PANEL_FROM, PANEL_BLACK = 12, 196, 196       # the panel's number in the pack; its colours' first number; its black
PAGES_PART, OUTSIDE = 13, ('title', 'castle', 'end')     # the number of the pages outside play, and what they are
SHOWN = 96                                      # in the reader's list of pages: Layer 2's first picture
LONGEST = 0x8000                                # not-address: 32K, the reader's buffer
PLATE = 16, 96                                  # GAME OVER, lines and dots
END, ITEMS = 0x4000 - 13568, ('shield', 'cloak', "sheep's head", 'ring', 'rod', 'necklace')      # not-address: what a part leaves free of its bank
SEE = 0xFF00FF
COMMON = sitetable.load('rastan').site('local.part.base')     # below it the game's own pictures, in memory with every part; from here on the part's
TWISTS = 'pickup or burst'                      # the kind whose pictures have colours of their own each
STONES, ROPE = 16, ((5, 3, 1), (3, 2, 0), (6, 4, 2))


def rgb333(a):
    """8 bits a colour -> one number 0RRRGGGBBB"""
    a = (a.astype(int) * 7 + 127) // 255
    return a[..., 0] << 6 | a[..., 1] << 3 | a[..., 2]


def two(c):
    """A colour as NEXTREG 0x44 takes it; the machine's one transparent colour is a shade off"""
    if c >> 1 == 0xE3:                          # not-address: RRRGGGBB
        c -= 2
    return bytes([c >> 1, c & 1])


def picture(path):
    from PIL import Image
    a = np.array(Image.open(path).convert('RGB'))
    n = rgb333(a)
    n[(a == (255, 0, 255)).all(-1)] = -1
    return n


def blocks_of(level, stones, number):
    """-> the words of the level's cells, the blocks' pages. A block: 64 colour numbers, column by column; with see-through dots row by row. The stones' 16 come first"""
    h, w = level.shape
    cells = level.reshape(h // 8, 8, w // 8, 8).swapaxes(1, 2).reshape(-1, 64)
    of, out, words = {}, bytearray(), []

    def word(c):
        see = c < 0
        if see.all():
            return 0
        a = np.array([0 if v < 0 else number[v] for v in c.tolist()], np.uint8).reshape(8, 8)
        key = (bool(see.any()), (a if see.any() else a.T).tobytes())
        if key not in of:
            n = of[key] = len(out) // 64
            out.extend(key[1])
        n = of[key]
        return (n >> 7) + 1 << 8 | n & 127 | (0x8000 if key[0] else 0)        # not-address: a flag bit

    stones = [word(c) for c in stones]
    different, back = np.unique(cells, axis=0, return_inverse=True)
    # in the order of the level, so that neighbours share pages
    first = {}
    for i, k in enumerate(back.ravel().tolist()):
        first.setdefault(k, i)
    got = np.zeros(len(different), int)
    for k in sorted(first, key=first.get):
        got[k] = word(different[k])
    words = got[back.ravel()].reshape(h // 8, w // 8)
    return words, stones, bytes(out)


def map_of(words):
    """-> the index page, the pages of the 4 by 4 words"""
    h, w = words.shape
    m = words.reshape(h // 4, 4, w // 4, 4).swapaxes(1, 2).reshape(-1, 16)
    different, back = np.unique(m, axis=0, return_inverse=True)
    if len(different) > 3 * PAGE // 32:
        raise ValueError('%d different squares of 4 by 4 cells: %d at most' % (len(different), 3 * PAGE // 32))
    return (0x6000 + 32 * back.ravel()).astype('<u2').tobytes(), different.astype('<u2').tobytes()      # not-address: slots 3 to 5, as the hooks map them


def stone_of(level, part):
    """A stone's 32 by 32 dots out of the part's own ground: a place with nothing solid above it, darker at its sides"""
    h, w = level.shape
    solid = (level >= 0).reshape(h // 8, 8, w // 8, 8).all((1, 3))
    best = None
    for y in range(1, h // 8 - 4):
        for x in range(0, w // 8 - 4):
            if solid[y:y + 4, x:x + 4].all() and not solid[y - 1, x:x + 4].any():
                best = (y, x)
                break
        if best:
            break
    if not best:
        best = (h // 8 - 6, 0)
    a = level[8 * best[0]:8 * best[0] + 32, 8 * best[1]:8 * best[1] + 32].copy()
    a[a < 0] = 0
    dark = lambda v: (v >> 6 & 7) // 2 << 6 | (v >> 3 & 7) // 2 << 3 | (v & 7) // 2
    for x in (0, 31):
        a[:, x] = [dark(int(v)) for v in a[:, x]]
    a[0] = [min(7, (v >> 6 & 7) + 1) << 6 | min(7, (v >> 3 & 7) + 1) << 3 | min(7, (v & 7) + 1) for v in a[0].tolist()]
    return a


def pictures_of(folder, part):
    """What the part's painted figures are: -> the paint data, {id: figure}, {address: (id, dx, dy)}"""
    data = json.load(open(os.path.join(folder, 'figures.json')))
    at = os.path.join(folder, 'places.json')
    places = json.load(open(at if os.path.exists(at) else os.path.join(os.path.dirname(os.path.realpath(folder)), 'places.json')))
    figs = {f['id']: f for f in data['figures']}
    uses = {}
    for p in places:                                                            # the part's own, then what the recordings show most
        if figs[p['id']]['painted'] and (p['part'] in (part, '*') or p['at'] < COMMON):
            rank = p['part'] in (part, '*'), p['seen']
            if p['at'] not in uses or uses[p['at']][0] < rank:
                uses[p['at']] = rank, (p['id'], p['dx'], p['dy'])
    return data, figs, {at: u for at, (_, u) in uses.items()}


def steps_of(data, i):
    """-> how the steps of figure i are chosen, 1: by its place, 2: with its legs, and the ids of its four pictures; (0, []): it has only one"""
    s = data.get('steps', {}).get(str(i))
    return (STEPS_BY.index(s['by']) + 1, s['of']) if s else (0, [])


def palettes_of(data, figs, uses, part, own):
    """-> 16 palettes of 16 colours, {kind or id: its palette}, {kind: the palette with its one colour at 2}. Every palette has black at 1. own: {kind: that colour}"""
    def colours(f):
        swap = dict(map(tuple, data['recolour'].get(f['kind'], {}).get(part, ())))
        return [int(swap.get(c, c), 8) for c in f['colours']]
    groups = {}
    used = {u[0] for u in uses.values()}
    for i in sorted(used | {n for i in used for n in steps_of(data, i)[1]}):
        f = figs[i]
        groups.setdefault(i if f['kind'] == TWISTS else f['kind'], set()).update(colours(f))
    slots = [({0}, []) for _ in range(16)]
    for g in sorted(groups, key=lambda g: (-len(groups[g] | {0}), str(g))):
        fits = [s for s in slots if len(s[0] | groups[g]) <= 15]
        if not fits:
            raise ValueError('part %s: %d palettes are too many' % (part, len(groups)))
        s = min(fits, key=lambda s: (len(s[0] | groups[g]) - len(s[0]), len(s[0])))          # beside colours it shares, else in an empty one
        s[0].update(groups[g])
        s[1].append(g)
    # the one colour of each kind, for its pictures without a painting: at 2 in a palette that has it, or in one with room
    second, where = {}, {}
    for c in sorted(set(own.values()), key=lambda c: (sum(c in s[0] for s in slots), c)):
        free = [n for n in range(16) if n not in second and (c in slots[n][0] or len(slots[n][0]) < 15)]
        if not free:
            continue
        n = min(free, key=lambda n: (c not in slots[n][0], len(slots[n][0])))
        second[n], where[c] = c, n
        slots[n][0].add(c)
    near = lambda a, b: sum(((a >> k & 7) - (b >> k & 7)) ** 2 for k in (0, 3, 6))
    kinds = {k: where[min(where, key=lambda w: near(w, c))] for k, c in own.items()}
    palettes = [[0, 0] + ([second[n]] if n in second else []) + sorted(c - {0, second.get(n)}) for n, (c, _) in enumerate(slots)]
    return [p + [0] * (16 - len(p)) for p in palettes], {k: n for n, (_, g) in enumerate(slots) for k in g}, kinds, colours


def off_colour(palettes, kinds, own):
    """The kinds whose one colour found no room in the part's palettes: they have the nearest one that did"""
    return sorted(k for k, n in kinds.items() if palettes[n][2] != own[k])


def figures_of(folder, part, own, steps=True):
    """-> palettes (16 lists of colours, entry 0 see-through), patterns, the table's bytes from FIGS on, the palettes of the kinds' one colours"""
    data, figs, uses = pictures_of(folder, part)
    if not steps:
        data = {**data, 'steps': {}}
    palettes, slot, kinds, colours = palettes_of(data, figs, uses, part, own)
    bare = {f['kind'] for f in figs.values() if not f['painted']} & set(off_colour(palettes, kinds, own))
    if bare:
        raise ValueError('part %s: no room for the one colour of %s, which have pictures without a painting' % (part, ', '.join(sorted(bare))))
    patterns, known, records, where = bytearray(), {}, bytearray(), {}
    order = sorted(uses)
    base = FIGS + 1 + 4 * len(order)

    def record(i):
        f, pal = figs[i[0]], slot[i[0] if figs[i[0]]['kind'] == TWISTS else figs[i[0]]['kind']]
        nib = [0] + [palettes[pal].index(c, 1) for c in colours(f)]
        a = np.zeros(((f['high'] + 15) // 16 * 16, (f['wide'] + 15) // 16 * 16), np.uint8)
        for y, row in enumerate(f['dots']):
            for x, c in enumerate(row):
                if c != '.':
                    a[y, x] = nib[int(c, 16)]
        tiles = []
        for y in range(0, a.shape[0], 16):
            for x in range(0, a.shape[1], 16):
                t = a[y:y + 16, x:x + 16]
                if t.any():
                    t = (t[:, ::2] << 4 | t[:, 1::2]).tobytes()
                    if t not in known:
                        known[t] = len(patterns) // 128
                        patterns.extend(t)
                    tiles.append(bytes([i[1] + f.get('left', 0) + x & 255, i[2] + y & 255]) + known[t].to_bytes(2, 'little'))
        where[i] = base + len(records)
        records.extend(bytes([pal << 4, len(tiles)]) + b''.join(tiles))

    for i in sorted(set(uses.values())):
        by, four = steps_of(data, i[0])
        for n in four:
            if (n, *i[1:]) not in where:
                record((n, *i[1:]))
        if not by:
            record(i)
            continue
        where[i] = base + len(records)                                          # four addresses in place of a record
        records.extend(bytes([by]) + b''.join((SLOT2 + where[(n, *i[1:])]).to_bytes(2, 'little') for n in four))
    table = bytes([len(order)]) + b''.join(a.to_bytes(2, 'little') + (SLOT2 + where[uses[a]]).to_bytes(2, 'little')
                                           for a in order) + bytes(records)
    return palettes, bytes(patterns), table, bytes(kinds[k] for k in own)


def part_pages(folder, part, small, own, steps=True):
    """The 8K pages of a part, as asm/rastan_scene.asm has them -> (pages, what is in them)"""
    castle = part in 'BDFHJL'
    level = picture(os.path.join(folder, 'levels_small' if small else 'levels', part + '.png'))
    back = picture(os.path.join(folder, 'backdrops', part + '.png'))
    stone = stone_of(level, part)
    rope = [c[0] << 6 | c[1] << 3 | c[2] for c in ROPE]
    used = sorted((set(np.unique(level).tolist()) | set(np.unique(back).tolist()) | set(np.unique(stone).tolist()) | set(rope)) - {-1})
    if len(used) > 255:
        raise ValueError('part %s has %d colours' % (part, len(used)))
    number = {c: i + 1 for i, c in enumerate(used)}
    words, stones, blocks = blocks_of(level, stone.reshape(4, 8, 4, 8).swapaxes(1, 2).reshape(-1, 64), number)
    if len(used) >= PANEL_FROM - 1:
        raise ValueError('part %s has %d colours: the panel\'s begin at %d' % (part, len(used), PANEL_FROM))
    index, squares = map_of(words)
    palettes, patterns, table, kinds = figures_of(folder, part, own, steps)
    pad = lambda b, n=PAGE: bytes(b).ljust((len(b) + n - 1) // n * n, b'\0')
    cut = lambda b: [b[i:i + PAGE] for i in range(0, len(b), PAGE)]
    # the backdrop: 16 rows a page; its last row goes on below it
    rows = np.vectorize(number.get)(back).astype(np.uint8)
    need = (304 if castle else 176) // 16
    rows = np.vstack([rows, np.repeat(rows[-1:], -len(rows) % 16, 0)]) if len(rows) % 16 else rows
    backs = cut(rows.tobytes())[:need]
    if len(backs) < need:
        backs.append(rows[-1:].tobytes() * 16)
    middle = cut(pad(squares)) + [bytes(PAGE)] * 3
    pages = [None, pad(index)] + middle[:3]
    at_patterns = len(pages)
    pages += cut(pad(patterns))
    at_back = len(pages)
    pages += backs
    at_blocks = len(pages)
    pages += cut(pad(blocks))
    if at_blocks < RUN_FROM:
        raise ValueError('part %s: its blocks begin at page %d, %d at least' % (part, at_blocks, RUN_FROM))
    pal = b'\xE3\x01' + b''.join(two(c) for c in used)                       # 0: the clear one
    pal = pal.ljust(2 * PANEL_FROM, b'\0') + panel_colours(folder)
    spr = b''.join(b''.join(two(c) for c in p).ljust(32, b'\0') for p in palettes)
    backdrop = bytes(at_back + min(i, len(backs) - 1) for i in range(24))
    n = [number[c] for c in rope]
    twist = bytes(n[(x + y) % 4 // 2 if (x + y) % 4 < 3 else 2] for y in range(4) for x in range(4))
    info = pal.ljust(512, b'\0') + spr + bytes([16 if castle else 0, at_patterns, at_blocks, 0]) + backdrop + b''.join(w.to_bytes(2, 'little') for w in stones) + twist + kinds
    pages[0] = pad(info.ljust(FIGS, b'\0') + table)
    if len(pages[0]) != PAGE or len(info) > FIGS:
        raise ValueError('part %s: too many figures' % part)
    return pages, dict(blocks=len(blocks) // 64, squares=len(squares) // 32, patterns=len(patterns) // 128, colours=len(used), pages=len(pages), backdrop=len(backs), table=len(table))


def panel_picture(folder, name):
    from PIL import Image
    return Image.open(os.path.join(folder, 'panel', name + '.png'))


def plate_of(folder):
    """The plate of GAME OVER, in the cells of the game's own words"""
    a = picture(os.path.join(folder, 'pages', 'gameover.png'))
    if a.shape != PLATE:
        raise ValueError('gameover.png is not %d by %d' % (PLATE[1], PLATE[0]))
    if (a < 0).any():
        raise ValueError('gameover.png has holes')
    return a


def panel_colours(folder):
    """The panel's colours, from number PANEL_FROM on, then those of the plate that it has not got; none without a panel"""
    if not os.path.exists(os.path.join(folder, 'panel', 'panel.png')):
        return b''
    images = [panel_picture(folder, n) for n in ('panel', 'parts', 'letters')]
    last = max(int(np.array(im).max()) for im in images)
    pal = np.array(images[0].getpalette()[:3 * (last + 1)]).reshape(-1, 3)
    if any(im.getpalette()[:3 * (last + 1)] != images[0].getpalette()[:3 * (last + 1)] for im in images):
        raise ValueError('the panel\'s three pictures have different colours')
    have = [int(c) for c in rgb333(pal[PANEL_FROM:])]
    have += sorted(set(plate_of(folder).ravel().tolist()) - set(have))
    if len(have) > 256 - PANEL_FROM:
        raise ValueError('the panel, the letters and the plate have %d colours, %d at most' % (len(have), 256 - PANEL_FROM))
    return b''.join(two(c) for c in have)


def page_entry(folder, name, pack):
    """A page outside play as asm/rastan_pages.asm has it: its colours, the panel's behind them, and six streams of 32 lines each"""
    a = picture(os.path.join(folder, 'pages', name + '.png'))
    if a.shape != (192, 256) or (a < 0).any():
        raise ValueError('%s.png is not 256 by 192 without holes' % name)
    used = sorted(set(a.ravel().tolist()))
    if len(used) >= PANEL_FROM:
        raise ValueError('%s.png has %d colours, %d at most' % (name, len(used), PANEL_FROM - 1))
    number = {c: i + 1 for i, c in enumerate(used)}
    dots = np.vectorize(number.get)(a).astype(np.uint8).tobytes()
    streams = [pack(dots[i:i + PAGE]) for i in range(0, len(dots), PAGE)]
    pal = (b'\xE3\x01' + b''.join(two(c) for c in used)).ljust(2 * PANEL_FROM, b'\0') + panel_colours(folder)
    out = bytes([len(streams), 1, SHOWN, 0]) + b''.join(len(x).to_bytes(2, 'little') for x in streams) + pal.ljust(512, b'\0') + b''.join(streams)
    if len(out) > LONGEST:
        raise ValueError('%s.png is %d bytes packed, %d at most: fewer colours, larger faces' % (name, len(out), LONGEST))
    return out


def with_steps(folder, part, kind, own):
    """Whether the part's pages have room for the figures' steps"""
    return len(part_pages(folder, part, kind == KIND_SMALL, own)[0]) <= PAGES[kind]


def panel_pages(folder, pack):
    """The panel's pictures as asm/rastan_panel.asm has them, twelve pieces of END bytes, two to a page"""
    names = json.load(open(os.path.join(folder, 'panel', 'parts.json')))['parts']
    panel, parts, letters = (np.array(panel_picture(folder, n)) for n in ('panel', 'parts', 'letters'))
    if (panel[:16] == 0).any() or (panel[144:] == 0).any():
        raise ValueError('the panel has holes')
    third = np.vstack([panel[144:192], panel[:16]]).astype(np.uint8)
    at = lambda n: parts[names[n]['y']:names[n]['y'] + names[n]['h'], names[n]['x']:names[n]['x'] + names[n]['w']]

    def on(dots, x, y):
        """the dots on what the panel has there"""
        under = panel[y:y + dots.shape[0], x:x + dots.shape[1]]
        return np.where(dots == 0, under, dots).astype(np.uint8).tobytes()

    def alike(dots, xs, y):
        """the same at every place it is shown in, or the first one's ground would show at the others"""
        first, *more = [on(dots, x, y) for x in xs]
        if any(m != first for m in more):
            raise ValueError('the panel differs from place to place under a digit or a cell of the bar, at line %d' % y)
        return first
    digits = lambda n, y, *xs: b''.join(alike(at(n)[:, 8 * d:8 * d + 8], xs, y) for d in range(10))
    empty = np.zeros((32, 16), np.uint8)
    places = []
    for i, n in enumerate(ITEMS):
        if at(n)[:, :8].any() or at(n)[:, 24:].any():
            raise ValueError('%s: dots in its outer columns' % n)
        places.append(on(empty, 56 + 24 * i, 144) + on(at(n)[:, 8:24], 56 + 24 * i, 144))
    bar = (('red first', (0,)), ('red middle', range(1, 6)), ('red last', (6,)), ('yellow middle', range(7, 16)), ('yellow last', (16,)),
           ('empty first', (0,)), ('empty middle', range(1, 16)), ('empty last', (16,)))
    glyphs = [letters[8 * (i // 32):8 * (i // 32) + 8, 8 * (i % 32):8 * (i % 32) + 8] for i in range(32 * 6)]
    row = lambda k: b''.join(g.astype(np.uint8).tobytes() for g in glyphs[64 * k:64 * k + 43])
    colours = panel_colours(folder)
    number = {colours[i:i + 2]: PANEL_FROM + i // 2 for i in reversed(range(0, len(colours), 2))}
    plate = bytes(number[two(c)] for c in plate_of(folder).ravel().tolist())
    pieces = [pack(third[:32].tobytes()), pack(third[32:].tobytes()), on(at('heart at rest'), 8, 152) + on(at('heart beating'), 8, 152), places[0] + places[1],
              b''.join(alike(at(n), [56 + 8 * i for i in k], 176) for n, k in bar) + digits('digits round and lives', 0, 248),
              digits('digits score', 0, *range(48, 104, 8)) + digits('digits high score', 0, *range(136, 192, 8)), digits('digits round and lives', 168, 224) + plate, row(0), row(1), row(2),
              places[2] + places[3], places[4] + places[5]]
    if max(map(len, pieces)) > END:
        raise ValueError('a piece of the panel is too long: %s, %d at most' % ([len(p) for p in pieces], END))
    pieces = [p.ljust(END, b'\0') for p in pieces]
    return [(pieces[i] + pieces[i + 1]).ljust(PAGE, b'\0') for i in range(0, 12, 2)]


def packer(quick, cache):
    """-> pack(page): ZX0, kept in a folder by the page's MD5. What it gives was unpacked and compared: a kept file that is not whole (a run was stopped) is
    made again"""
    from . import nxc
    exe = os.environ.get('NEXCLASH_ZX0')

    def whole(packed, page):
        try:
            return nxc.unzx0(packed, PAGE) == page
        except (nxc.Wrong, IndexError):
            return False

    def fresh(page):
        if not exe:
            return zx0pack.pack(page)
        with tempfile.TemporaryDirectory(dir=cache) as t:
            raw, out = os.path.join(t, 'page'), os.path.join(t, 'packed')
            with open(raw, 'wb') as f:
                f.write(page)
            subprocess.run([exe, '-f'] + (['-q'] if quick else []) + [raw, out], check=True, stdout=subprocess.DEVNULL)
            with open(out, 'rb') as f:
                return f.read()

    def pack(page):
        at = os.path.join(cache, hashlib.md5(page).hexdigest() + ('.q' if quick else '.zx0')) if cache else None
        if at and os.path.exists(at):
            with open(at, 'rb') as f:
                packed = f.read()
            if whole(packed, page):
                return packed
        packed = fresh(page)
        if not whole(packed, page):
            raise ValueError('a page does not come back from its packed form')
        if at:
            with open(at + '.new', 'wb') as f:
                f.write(packed)
            os.replace(at + '.new', at)
        return packed
    return pack


def entries_of(pages, pack):
    """A part's pages as entries of the pack: up to six each, LONGEST at most, each stream within two pages of the reader's buffer"""
    out, k = [], 0
    streams = [pack(p) for p in pages]
    while k < len(streams):
        n, at = 0, HEAD
        while n < PER_ENTRY and k + n < len(streams) and at + len(streams[k + n]) <= LONGEST and (at & 0x1FFF) + len(streams[k + n]) <= 2 * PAGE:      # not-address: within two pages
            at += len(streams[k + n])
            n += 1
        out.append((k, streams[k:k + n]))
        k += n
    return [bytes([len(s), len(out), first, 0]) + b''.join(len(x).to_bytes(2, 'little') for x in s).ljust(12, b'\0') + b''.join(s) for first, s in out]


def make(folder, own, parts='ABCDEFGHIJKL', kinds=(KIND_SMALL, KIND_FINE), quick=False, cache=None, log=print):
    """-> (the pack's bytes, its rows). own(part): {kind: its one colour}, for its pictures without a painting"""
    pack, entries, made = packer(quick, cache), {}, []
    for part in parts:
        for kind in kinds:
            pages, what = part_pages(folder, part, kind == KIND_SMALL, own(part))
            if len(pages) > PAGES[kind]:                                        # no room for the steps: every figure in its one picture
                pages, what = part_pages(folder, part, kind == KIND_SMALL, own(part), False)
                log('part %s, %s: without the steps' % (part, 'small' if kind == KIND_SMALL else 'fine'))
            if len(pages) > PAGES[kind]:
                raise ValueError('part %s: %d pages, %d at most' % (part, len(pages), PAGES[kind]))
            got = entries_of(pages, pack)
            for i, e in enumerate(got):
                k = nxb.key(kind, 16 * (ord(part) - 65) + i)
                entries[k] = e
                made.append(dict(key=k, kind=kind, number=k & 0xFFFF, what='part %s, %s, %d of %d' % (part, 'small' if kind == KIND_SMALL else 'fine', i + 1, len(got))))      # not-address: 16 bits
            log('part %s %s: %s, packed %d in %d entries' % (part, 'small' if kind == KIND_SMALL else 'fine', what, sum(map(len, got)), len(got)))
    if panel_colours(folder):
        got = entries_of(panel_pages(folder, pack), pack)
        if len(got) != 1:
            raise ValueError('the panel does not fit an entry')
        k = nxb.key(KIND_SMALL, 16 * PANEL_PART)
        entries[k] = got[0]
        made.append(dict(key=k, kind=KIND_SMALL, number=16 * PANEL_PART, what='the panel, its digits and pictures, the letters'))
        log('the panel: packed %d' % len(got[0]))
        for i, name in enumerate(OUTSIDE):
            k = nxb.key(KIND_SMALL, 16 * PAGES_PART + i)
            entries[k] = page_entry(folder, name, pack)
            made.append(dict(key=k, kind=KIND_SMALL, number=16 * PAGES_PART + i, what='page: ' + name))
            log('page %s: packed %d' % (name, len(entries[k])))
    return nxb.build(SYSTEM, GAME_ID, FITS, CODEC, entries, made)


def own_colours(part):
    """The build's own colours in a part, one a kind, by the arcade's table"""
    from . import rastan
    return {k: int(''.join(map(str, rastan.arcade(k, ord(part) - 65))), 8) for k in rastan.KINDS}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('folder')
    ap.add_argument('out')
    ap.add_argument('--parts', default='ABCDEFGHIJKL')
    ap.add_argument('--small', action='store_true', help='only the set for a 1 MB Next')
    ap.add_argument('--quick', action='store_true', help='pack fast, not small')
    ap.add_argument('--cache', help='keep packed pages here')
    a = ap.parse_args()
    data, _ = make(a.folder, own_colours, a.parts, (KIND_SMALL,) if a.small else (KIND_SMALL, KIND_FINE), a.quick, a.cache)
    open(a.out, 'wb').write(data)
    print('%s: %d bytes, MD5 %s' % (a.out, len(data), hashlib.md5(data).hexdigest()))


if __name__ == '__main__':
    sys.exit(main())
