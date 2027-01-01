"""Throne of Fire (Melbourne House, 1987, 48K) - engine 'throne_of_fire': every person a set of ready-made hardware sprites over
the game's own bare room. Facts and decisions: games/throne_of_fire.md; hooks: asm/throne_of_fire_hooks.asm; sites:
docs/sites/throne_of_fire.json.

The game composes persons into its room buffer and copies the buffer to the screen. The build lets the game's own composer run,
at its own speed and with its own registers, with its buffer writes sent to a spare page; each part is noted and put up as
sprites after the screen copy.

verify() replays the recording on the original. At every patched place the original and the build's real code run from the same
state; the build's machine differs from the original's only where persons are missing from the buffer and the screen (an overlay
kept here). After a screen copy the sprite layer over the build's screen must show what the original's screen shows.
"""
import collections
import hashlib
import importlib
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'throne_of_fire'
T = sitetable.load(GAME)
full = lambda n: n if n.startswith(('local.', 'scratch.')) else 'local.' + n     # the sites table's name of a place
S = lambda n: T.site(full(n))
ROM_ORG = 0x3903                # not-address: in the alt ROM's free span, behind 0x3901 and 0x3902, which the game reads
ALT_PAGE, SPAGE, SCRPG, ART_PAGE = 24, 25, 26, 32      # not-address: Next pages (the asm's)
SLOT = 0x2000                   # not-address: one MMU slot
NR_SLOT1, NR_SLOT3, NR_SLOT6 = hwaddr.NR_MMU0 + 1, hwaddr.NR_MMU0 + 3, hwaddr.NR_MMU0 + 6     # not-address: MMU registers
HOME3 = 11                      # not-address: the game's own page of slot 3
PCODE, PTAB, RECORDS = 0x600, 0xC00, 0xD00      # not-address: offsets in the state page (code, picture table, records)
CACHE, LISTS, POFF1, POFF2 = 0x80, 0x200, 0x380, 0x480  # not-address: offsets in the state page
GAIN, V_DEBT = 0x580, 26        # not-address: offsets in the state page
# the time 7 MHz saves on one part's composing, by picture number, in 256 T (half the original's, measured over the recording;
# a number it never draws: the middle of its set)
GAINS = (46, 49, 44, 56, 55, 58, 53, 65, 55, 55, 55, 55, 55, 32, 63, 43, 46, 39, 39, 63, 53, 52, 48, 46, 55, 60, 58, 55, 53, 61,
         64, 65, 63, 59, 68, 72, 74, 63, 63, 65, 66, 69, 76, 46, 49, 49, 58, 53, 55, 49, 53, 55, 55, 55, 55, 55, 55, 55, 55)
PATBYTES = 128 * 128            # not-address: sprite pattern memory
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R
DEAD_STACK = 96                 # not-address: stack bytes below SP the hooks and the composer may use
BUF, BUF_END = 0xE000, 0xF000   # not-address: the game's room buffer
AREA = S('scratch.area')
VARX, VARPIC, VARREC = 0xE220, 0xE120, 0xDFC0     # not-address: the composer's column, its number and man, the views' records
# name: (hook symbol, jump opcode, extra bytes, stop: None = the caller's return, else a site)
PATCHES = {'composer.entry': ('e_comp', 0xC3, b'', None), 'front.call': ('e_front', 0xCD, b'', 'local.front.loop'),
           'view.entry': ('e_view', 0xCD, b'', 'view+3'), 'copy.entry': ('e_copy', 0xC3, b'', None),
           'death.entry': ('e_death', 0xC3, b'', 'local.death.body'), 'end.entry': ('e_end', 0xC3, b'\0\0', 'local.end.body'),
           'prince.begin': ('e_prince', 0xCD, b'', 'prince+3'), 'local.prince.shown': ('e_show', 0xCD, b'', 'show+3'),
           'local.screen.cleared': ('e_clear', 0xCD, b'', 'clear+3')}
SITE = {S(n): n for n in PATCHES}
# registers the composer leaves otherwise in the build (its buffer is the spare page), per return: name -> instruction that
# overwrites them is in games/throne_of_fire.md (Registers)
RNAMES = ('A', 'F', 'B', 'C', 'D', 'E', 'H', 'L', 'IXh', 'IXl', 'IYh', 'IYl', 'SP', '-', 'I', 'R', "A'", "F'", "B'", "C'",
          "D'", "E'", "H'", "L'")
COMPOSER_DEAD = {0x9D05: ('H', 'E'), 0x9D27: ('H', 'E', "H'"), 0x7242: ('H', 'E'), 0x724E: ('H', 'E'), 0x6036: ('H',), 0x603F: ('H',), 0x6048: ('H',)}     # not-address: the composer's return places, from the notes
SPECTRUM = {'green': 0x1C, 'green normal': 0x14, 'magenta': 0xA2, 'red': 0xA0, 'yellow': 0xB4, 'white': 0xFF, 'black': 0x00}
# the option "Bright side colours": the sides of Karag, Alorn and Cordrin bright (palette data only)
BRIGHT = {'magenta': 0xE3, 'red': 0xE0, 'yellow': 0xFC}       # not-address: RRRGGGBB, BRIGHT on
BRIGHT_MENU = 'Bright side colours'
BRIGHT_WHAT = 'the men of Karag, Alorn and Cordrin in bright magenta, red and yellow; the default has the game\'s normal inks'
INKS = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: RRRGGGBB, BRIGHT off
FILL, LINE, OUTLINE = 1, 2, 3   # not-address: palette entries of a picture's parts
PAL_WEAPON, PAL_FRONT = 4, 8
SIDES = ('others', 'karag', 'alorn', 'cordrin')
SETS = ((0xD700, 8, 6, 4, 6, 0xA340, 0xFBA0, 0), (0xD806, 4, 8, 5, 6, 0xA340, 0xFBA0, 9), (0xCF48, 30, 4, 5, 3, 0xA6E8, 0xABD8, 13),      # not-address: the picture sets
        (0xD880, 8, 6, 4, 6, 0xF000, 0xF2D0, 43), (0xD976, 8, 5, 3, 6, 0xF618, 0xF8A0, 51))      # not-address: the picture sets
#        stream, pictures, control bytes each, cells wide, cells high, tiles, masks, first picture number
HEAD_PIC, ITEM_PIC, FRONT_PIC = 64, 80, 112      # not-address: picture numbers in the hooks' table
SIDE_INKS = 0x68ED             # not-address: the game's ink of each side, in SIDES' order
HEADS, ITEMS, FRONTS = 0xD600, 0xDA5B, 0xC008    # not-address: the game's picture data
ITEM_BIAS = 0xC0C0              # not-address: the game adds this to each tile word (0xA18A)
TILES_ITEM = 0xE800             # not-address: the item tiles (in the buffer's lines that are never shown)
FRONT_REACH, FRONT_BASE = 0x7224, 0xBFE8    # not-address: the game's table of far offsets and what 0x7A35 adds to one
FRONT_KINDS = range(10, 16)     # the kinds of object 0x7A30 draws in front: two pictures each, one over the other
PRINCES = ((2, 7, 0x20), (13, 3, 0x40), (25, 2, 0x60))  # column, picture, man: the arguments at 0x602D-0x6045
ROWS = tuple((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192))
COLOURS = 'docs/profiles/throne_of_fire_colours.json'
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(ART_PAGE // 2, ART_PAGE // 2 + 4)), body=FILL, inside=LINE, outline=OUTLINE,
                          bare={'front': 'a picture of the room drawn over the men, never outlined'}),
            'note': 'key = KIND:number:line,byte of the picture\'s box; eight values 1-15, 0 = the default; 1 = the person\'s '
                    'colour, 2 = the black lines, 3 = the black outline'}
COLOUR_NOTE = ('Karag\'s men magenta, Alorn\'s red, Cordrin\'s yellow, all others green, all not bright (the game\'s own side '
               'inks), weapons in hand bright white (the original shows it too); the game\'s black lines stay black, outline black; option "Bright side '
               'colours": Karag, Alorn, Cordrin bright')
scenery_map = scenerypaint.ula_map


def load_profile():
    return enginekit.load_profile(GAME)


def is_throne_of_fire(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


# --------------------------------------------------------------------------------------------- pictures
def _bits(v, n=8):
    return [v >> (n - 1 - i) & 1 for i in range(n)]


def body_picture(get, at, w, h, tiles, masks):
    """-> ({dot: FILL or LINE}, stream length): the cells the composer replaces; lit = the room's ink, else black."""
    pic, p, ctl = {}, at, 0
    for c in range(w * h):
        if c % 4 == 0:
            ctl, p = get(p), p + 1
        pair = ctl >> (c % 4 * 2) & 3
        m = t = None
        if pair & 1:
            m, p = [get(masks + 8 * get(p) + i) for i in range(8)], p + 1
        if pair & 2:
            t, p = [get(tiles + 8 * get(p) + i) for i in range(8)], p + 1
        if not pair:
            continue
        for j in range(8):
            ink = t[j] if t else 0
            opaque = 0xFF if pair == 2 else (~m[j] & 0xFF) | ink
            for i in range(8):
                if opaque >> (7 - i) & 1:
                    pic[c % w * 8 + i, c // w * 8 + j] = FILL if ink >> (7 - i) & 1 else LINE
    return pic, p - at


def head_picture(get, at, set5=None, set12=None):
    """The 16 x 15 head with its 4-neighbour halo, clipped to its 16 dots as 0xA0D5 composes it; set5 / set12: the crown dot
    in that line forced on or off."""
    line = [get(at + 2 * k) << 8 | get(at + 2 * k + 1) for k in range(16)]
    for k, v in ((5, set5), (12, set12)):
        if v is not None:
            line[k] = line[k] & ~0x0400 | (0x0400 if v else 0)
    pic, prev = {}, 0
    for k in range(15):
        cur, nxt = line[k], line[k + 1]
        s = cur << 1 & 0xFFFF
        dil = cur | prev | s | s >> 2 | nxt
        for x in range(16):
            if cur >> (15 - x) & 1:
                pic[x, k] = FILL
            elif dil >> (15 - x) & 1:
                pic[x, k] = LINE
        prev = cur
    return pic


def item_picture(get, j):
    """The held item j (0-24): the dots the game XORs, 16 x 16."""
    pic = {}
    for half in range(2):
        a = ITEMS + 4 * j + 2 * half
        w = (get(a) | get(a + 1) << 8) + ITEM_BIAS & 0xFFFF
        for k in range(8):
            q = get(TILES_ITEM + (w & 255) + 256 * k) << 8 | get(TILES_ITEM + (w >> 8) + 256 * k)
            for x in range(16):
                if q >> (15 - x) & 1:
                    pic[x, 8 * half + k] = FILL
    return pic


def front_picture(get, at):
    pic = {}
    for k in range(8):
        q = get(at + k)
        d = q | (q << 1 | q >> 7) | (q >> 1 | q << 7)
        for x in range(8):
            if q >> (7 - x) & 1:
                pic[x, k] = FILL
            elif d >> (7 - x) & 1:
                pic[x, k] = LINE
    return pic


def front_list(get):
    """Every picture the game's table can put in front (0x7A35-0x7A49: IX = 0xBFE8 + the kind's byte, then the next eight
    bytes), by the game's own bytes: not only those a recording reaches."""
    return sorted({FRONT_BASE + get(FRONT_REACH + d) + 8 * k for d in FRONT_KINDS for k in (0, 1)})


def front_number(at):
    """The picture number the hooks make of a front picture's address (asm: vw_f)."""
    low = at & 255
    if low >= 0x80:             # not-address: the two beyond the first run of fourteen places
        low -= 0x90             # not-address: into the free places
    n = (low >> 3) - 1
    if not (at >> 8 == FRONTS >> 8 and 0 <= n < 14 and not at & 7):     # not-address: the places before the table's end
        raise ValueError('front picture %04X has no place in the picture table' % at)
    return FRONT_PIC + n


def outlined(pic):
    """Black, one dot up, down, left and right, where a lit dot has nothing of the picture beside it."""
    out = dict(pic)
    for (x, y), v in pic.items():
        if v == FILL:
            for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if q not in pic:
                    out[q] = OUTLINE
    return out


def pictures(get):
    """[(number in the hooks' table, kind, name, width in dots, {dot: role} without outline, gets an outline)]"""
    out = []
    for base, n, _c, w, h, tiles, masks, first in SETS:
        a = base
        for i in range(n):
            pic, ln = body_picture(get, a, w, h, tiles, masks)
            out.append((first + i, 'body', '%d' % (first + i), 8 * w, pic, True))
            a += ln
    for j in range(7):
        kw = dict(set5=False, set12=False) if j == 1 else {}
        out.append((HEAD_PIC + j, 'head', '%d' % j, 16, head_picture(get, HEADS + 32 * j, **kw), True))
    for v in (1, 2, 3):
        out.append((HEAD_PIC + 6 + v, 'head', '1crown%d' % v, 16, head_picture(get, HEADS + 32, bool(v & 1), bool(v & 2)), True))
    for j in range(25):
        out.append((ITEM_PIC + j, 'weapon', '%d' % j, 16, item_picture(get, j), True))
    for at in front_list(get):
        out.append((front_number(at), 'front', '%d' % ((at - FRONTS) // 8), 8, front_picture(get, at), False))
    return out


def map_key(k):
    kind, name, at = k.split(':')
    y, b = at.split(',')
    return kind, name, int(y), int(b)


def eight(e):
    v = e[2] if len(e) in (3, 4) else e
    if len(v) != 8 or any(type(n) is not int or not 0 <= n <= 15 for n in v):
        raise ValueError('a map entry holds eight colours 0-15: %r' % (e,))
    return v


class Art:
    """The ready-made patterns and, per picture, the tiles to put up: (width in dots, [(dx, dy, pattern)])."""

    def __init__(self, get, outline=True, cmap=None):
        self.pats, self.recs, self.at, self.pics = [], {}, {}, {}
        by, used = collections.defaultdict(list), set()
        for k, e in (cmap or {}).items():
            k = map_key(k) if isinstance(k, str) else k
            by[k[:2]].append((k, eight(e)))
        for num, kind, name, width, pic, ring in pictures(get):
            full = outlined(pic) if ring else pic
            self.pics[num] = (kind, width, full)
            if not full:
                continue
            # the box holds the picture and one dot more on every side, so an outline has its place beside every dot
            x0, y0 = min(x for x, _ in full) - 1, min(y for _, y in full) - 1
            near = {(x + i, y + j) for x, y in full for i, j in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))}
            paint = {}
            for key, v in by.get((kind, name), ()):
                spots = [((x0 + 8 * key[3] + i, y0 + key[2]), n) for i, n in enumerate(v) if n]
                if any(q in full for q, _n in spots):
                    used.add(key)
                paint.update((q, n) for q, n in spots if q in full)
            val = lambda x, y: (0 if full.get((x, y)) == OUTLINE and not outline else paint.get((x, y), full.get((x, y), 0)))
            tiles = []
            x1, y1 = max(x for x, _ in full) + 1, max(y for _, y in full) + 1
            for ty in range(y0, y1 + 1, 16):
                for tx in range(x0, x1 + 1, 16):
                    if not any((tx + i, ty + j) in near for j in range(16) for i in range(16)):
                        continue
                    b = bytes(val(tx + 2 * c, ty + r) << 4 | val(tx + 2 * c + 1, ty + r) for r in range(16) for c in range(8))
                    n = len(self.pats)                  # every picture its own patterns: a repaint touches one picture
                    self.pats.append(b)
                    tiles.append((tx, ty, n))
            self.recs[num] = (width, tiles)
            self.at['%s:%s' % (kind, name)] = ('at', [(tx - x0, ty - y0, n) for tx, ty, n in tiles])
        left = {k for ks in by.values() for k, _v in ks} - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))

    def state(self, st):
        """The picture table and records into the state page."""
        at = RECORDS
        for num, (width, tiles) in sorted(self.recs.items()):
            r = bytearray([width, len(tiles)])
            for dx, dy, n in tiles:
                r += bytes([dx & 255, dy & 255, n & 255, n >> 8])
            if at + len(r) > SLOT:
                raise ValueError('picture records over the state page')
            st[at:at + len(r)] = r
            st[PTAB + 2 * num:PTAB + 2 * num + 2] = (6 * SLOT + at).to_bytes(2, 'little')
            at += len(r)

    def banks(self):
        b = b''.join(self.pats)
        n = hwaddr.BANK_SIZE
        size = len(RECOLOUR['roles']['banks']) * n
        if len(b) > size:
            raise ValueError('%d patterns over the picture banks' % len(self.pats))
        return b.ljust(size, b'\0')


def palette(green=SPECTRUM['green normal'], bright=False):
    """16 palettes of 16: the person's colour, black lines, black outline, the rest free; 0-3 the sides, 4 weapons, 8-15 front
    pictures by the view's ink."""
    out = bytearray()
    side = BRIGHT if bright else SPECTRUM
    lead = {0: green, 1: side['magenta'], 2: side['red'], 3: side['yellow'], PAL_WEAPON: SPECTRUM['white']}
    for p in range(16):
        c = lead.get(p, INKS[p - PAL_FRONT] if p >= PAL_FRONT else SPECTRUM['white'])
        out += bytes([0, c, SPECTRUM['black'], SPECTRUM['black']] + [c] * 12)
    return bytes(out)


def colour_faults(patch, get, bright=False):
    """The build's colours against the game's own: the sides' inks of its table 0x68ED (others, Karag, Alorn, Cordrin), not
    bright; with the option those of Karag, Alorn and Cordrin bright; the weapons' white."""
    pal = patch.stub_extra[-256:]
    want = [INKS[get(SIDE_INKS + i) & 7] for i in range(len(SIDES))]
    if bright:
        want[1:] = [BRIGHT['magenta'], BRIGHT['red'], BRIGHT['yellow']]
    out = ['%s: colour %02X, the game\'s %02X' % (s, pal[16 * i + FILL], want[i]) for i, s in enumerate(SIDES)
           if pal[16 * i + FILL] != want[i]]
    if pal[16 * PAL_WEAPON + FILL] != SPECTRUM['white']:
        out.append('weapons: colour %02X' % pal[16 * PAL_WEAPON + FILL])
    return out


# the pictures again, as steps over the game's own bytes (startpics.py): pictures() above is what they must give
INK, LIT2, RING, OPAQUE = 1, 2, 4, 8    # not-address: bits of a canvas dot; INK / LIT2 become FILL / LINE
EDGE = 8                                # not-address: canvas dots left of and above a picture's dot 0


def _steps(get):
    """[(number, width, height, steps(recipe))] of every picture, by the numbers pictures() gives: drawn with dot 0,0 at
    EDGE,EDGE as FILL and LINE, nothing else on the canvas."""
    out = []

    def body(a, w, h, tiles, masks):
        cells, p, ctl = [], a, 0
        for c in range(w * h):
            if c % 4 == 0:
                ctl, p = get(p), p + 1
            pair = ctl >> (c % 4 * 2) & 3
            m = t = None
            if pair & 1:
                m, p = masks + 8 * get(p), p + 1
            if pair & 2:
                t, p = tiles + 8 * get(p), p + 1
            if pair:
                cells.append((EDGE + c % w * 8, EDGE + c // w * 8, m, t))

        def steps(r):
            for x, y, m, t in cells:
                if m is None:
                    r.box(x, y, 8, 8, OPAQUE)
                else:
                    r.read(OPAQUE, m, 1, 8, x=x, y=y, invert=True)
                if t is not None:
                    r.read(INK, t, 1, 8, x=x, y=y)
            r.map({OPAQUE: LINE, OPAQUE | INK: FILL})
        return p - a, steps

    def head(a, set5, set12):
        def steps(r):
            r.read(INK, a, 2, 16, x=EDGE, y=EDGE)
            for k, v in ((5, set5), (12, set12)):
                if v is not None:
                    (r.box if v else r.keep)(EDGE + 5, EDGE + k, 1, 1, INK if v else 0)
            r.near(INK, INK, LIT2)
            # what is read and ringed outside the 16 x 15 head is not in the picture
            r.keep(0, 0, r.w, EDGE)
            r.keep(0, EDGE + 15, r.w, r.h - EDGE - 15)
            r.keep(0, 0, EDGE, r.h)
            r.keep(EDGE + 16, 0, r.w - EDGE - 16, r.h)
        return steps

    def item(j):
        def steps(r):
            for half in range(2):
                a = ITEMS + 4 * j + 2 * half
                w = (get(a) | get(a + 1) << 8) + ITEM_BIAS & 0xFFFF
                for i, at in enumerate((w & 255, w >> 8)):
                    r.read(INK, TILES_ITEM + at, 1, 8, line=256, x=EDGE + 8 * i, y=EDGE + 8 * half)
        return steps

    def front(a):
        def steps(r):
            for dx in (-8, 0, 8):               # the ring goes round inside the byte: the neighbours as copies beside it
                r.read(INK, a, 1, 8, x=EDGE + dx, y=EDGE)
            r.beside(INK, [(0, -1), (0, 1)], 1, INK, LIT2)
            r.keep(0, 0, EDGE, r.h)
            r.keep(EDGE + 8, 0, r.w - EDGE - 8, r.h)
        return steps

    for base, n, _c, w, h, tiles, masks, first in SETS:
        a = base
        for i in range(n):
            ln, steps = body(a, w, h, tiles, masks)
            out.append((first + i, 8 * w, 8 * h, steps))
            a += ln
    for j in range(7):
        kw = (False, False) if j == 1 else (None, None)
        out.append((HEAD_PIC + j, 16, 16, head(HEADS + 32 * j, *kw)))
    for v in (1, 2, 3):
        out.append((HEAD_PIC + 6 + v, 16, 16, head(HEADS + 32, bool(v & 1), bool(v & 2))))
    for j in range(25):
        out.append((ITEM_PIC + j, 16, 16, item(j)))
    for at in front_list(get):
        out.append((front_number(at), 16, 8, front(at)))
    return out


def picture_recipe(get, art, outline):
    """The sprite patterns of `art` (the default colours) made from the game's memory."""
    r = startpics.Recipe()
    n = hwaddr.BANK_SIZE
    for num, width, height, steps in _steps(get):
        if num not in art.recs:
            continue
        tiles = art.recs[num][1]
        r.size(max([EDGE + width + 8] + [EDGE + tx + 18 for tx, _ty, _n in tiles]),
               max([EDGE + height + 2] + [EDGE + ty + 18 for _tx, ty, _n in tiles]))
        steps(r)
        if outline and art.pics[num][0] != 'front':
            r.near(FILL, FILL | LINE, RING)
            r.map({RING: OUTLINE})
        for tx, ty, k in tiles:
            r.dest(ART_PAGE // 2 + k * 128 // n, k * 128 % n)        # not-address: 128 bytes a pattern
            r.cut([(EDGE + tx, EDGE + ty)])
        r.mark()
    return r


class Patch:
    name = 'Throne of Fire persons -> hardware sprites over the bare room (alt ROM, state page, outline option)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, rom_code=None, page_code=None, area_code=None, outline=True, memory=None, cmap=None,
                 green=SPECTRUM['green normal'], bright=False):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes(rom_code or bytes.fromhex(h['rom']))
        self.page_code = bytes(page_code or bytes.fromhex(h['page']))
        self.area_code = bytes(area_code or bytes.fromhex(h['area']))
        self.stub_extra = bytes.fromhex(h['setup']) + palette(green, bright)
        self.outline, self.cmap, self.green, self.art = outline, cmap, green, None
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if PCODE + len(self.page_code) > PTAB or len(self.area_code) > 0x80:
            raise ValueError('hook code too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.state0 = None
        self.sites = []
        for n, (sym, op, pad, _stop) in PATCHES.items():
            new = bytes([op]) + self.syms[sym].to_bytes(2, 'little') + pad
            self.sites.append((S(n), T.expected(full(n))[:len(new)], new))
        self.sites.append((AREA, bytes(len(self.area_code)), self.area_code))
        self.extra_banks = {}
        if memory is not None:
            self.make(memory)

    def make(self, get):
        self.art = Art(get, self.outline, self.cmap)
        st = bytearray(SLOT)
        st[PCODE:PCODE + len(self.page_code)] = self.page_code
        self.art.state(st)
        st[CACHE:CACHE + 256] = b'\xff' * 256
        st[GAIN:GAIN + len(GAINS)] = bytes(GAINS)
        st[V_DEBT] = 128
        st[POFF1:POFF1 + 256] = bytes(get(0x9E2F + i) if i < 118 else 0 for i in range(256))     # not-address: head places
        st[POFF2:POFF2 + 256] = bytes(get(0xDABF + i) for i in range(256))                        # not-address: item places
        # the start snapshot is past 0x602A: the three princes are composed already, so their list is filled here
        st[LISTS + 256:LISTS + 258] = bytes([len(PRINCES), 0])
        for i, (col, num, man) in enumerate(PRINCES):
            st[LISTS + 258 + 7 * i:LISTS + 265 + 7 * i] = bytes([7, col, num, man, 0, 0, 0])
        self.state0 = bytes(st)
        self.pictures = self.art.banks()

    def apply(self, snap):
        if not is_throne_of_fire(snap):
            raise ValueError('Not the supported Throne of Fire snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        self.make(lambda a: ram[a - n] if a >= n else 0)
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.state0, SCRPG // 2: bytes(n)}
        for i in range(0, len(self.pictures), n):
            self.extra_banks[ART_PAGE // 2 + i // n] = self.pictures[i:i + n]
        self.start_pictures = self.recipe(snap, ram)

    def recipe(self, snap, before):
        """The pictures made at start-up (startpics.py); with a paint file the colours go behind them as dots of our own."""
        mem = bytes(hwaddr.BANK_SIZE) + bytes(before)
        r = picture_recipe(mem.__getitem__, self.art, self.outline)
        if self.cmap:
            n = hwaddr.BANK_SIZE
            plain = Patch(outline=self.outline, memory=mem.__getitem__).pictures
            base = {**self.extra_banks, **{ART_PAGE // 2 + i // n: plain[i:i + n] for i in range(0, len(plain), n)}}
            r.whole = True
            maker, page = startpics.layout(r, max({*snap.banks, *base}) + 1)
            wrote = {}
            startpics.run_page(startpics._pages({**snap.banks, **base, **maker}), page, wrote)
            for b in range(ART_PAGE // 2, ART_PAGE // 2 + 4):
                if base.get(b) != self.extra_banks.get(b):
                    startpics.changes(r, b, base[b], self.extra_banks[b], wrote)
        return r


def build(z80, out, name, say=print):
    import json
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.uses_printer_buffer = True
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    bad = boots(plain, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    offp = Patch(outline=False)
    offf = os.path.join(out, name + '_nooutline.nex')
    zt.convert(z80, offf, None, True, quiet=True, patch=offp, keep_printer_buffer=True)
    bad3 = boots(offf, offp)
    b0, b1 = open(spr, 'rb').read(), open(offf, 'rb').read()
    ndiff = sum(1 for x, y in zip(patch.pictures, offp.pictures) if x != y)
    say('Toggle    : "%s" %s  %s  the base with %d bytes of the pictures changed, boot %s' % (
        figoutline.MENU, os.path.basename(offf), md5(offf), ndiff, 'OK' if not bad3 else 'MISMATCH'))
    brp = Patch(bright=True)
    brf = os.path.join(out, name + '_bright.nex')
    zt.convert(z80, brf, None, True, quiet=True, patch=brp, keep_printer_buffer=True)
    bad4 = boots(brf, brp)
    b2 = open(brf, 'rb').read()
    nbr = sum(1 for x, y in zip(b0, b2) if x != y) if len(b0) == len(b2) else -1
    say('Toggle    : "%s" %s  %s  the base with %d bytes of the palette changed, boot %s' % (
        BRIGHT_MENU, os.path.basename(brf), md5(brf), nbr, 'OK' if not bad4 else 'MISMATCH'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={},
                       toggles={**figoutline.toggle(os.path.basename(offf)),
                                BRIGHT_MENU: {'logic': False, 'what': BRIGHT_WHAT, 'default': os.path.basename(brf),
                                              'loading': None, 'colours': {}}}, other=[]), f, indent=1)
    same = [startpics.told(f, p, say) for f, p in ((spr, patch), (offf, offp), (brf, brp))]
    return not bad and not bad2 and not bad3 and not bad4 and ndiff > 0 and nbr > 0 and all(same), patch


def colour_identity(peek):
    d = hashlib.md5()
    for _n, _k, _m, _w, pic, _r in pictures(peek):
        d.update(repr(sorted(pic.items())).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'throne_of_fire-1: KIND:number:line,byte', 'inputs': d.hexdigest(),
            'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    if ALT_PAGE // 2 not in have or any(b not in have for b in RECOLOUR['roles']['banks']):
        raise ValueError('not a Throne of Fire sprite build of this version')
    ram, n = have[5] + have[2] + have[0], hwaddr.BANK_SIZE
    get = lambda a: ram[a - n] if a >= n else 0
    for outline in (True, False):
        p = Patch(outline=outline, memory=get)
        if b''.join(have[b] for b in RECOLOUR['roles']['banks']) == p.pictures:
            p = Patch(outline=outline, cmap=cmap)
            p.make(get)
            return p
    raise ValueError('not a Throne of Fire sprite build of this version')


def recolour(nex, cmap):
    from .recolour import splice
    p = _build_of(nex, cmap)
    n = hwaddr.BANK_SIZE
    out, changed = splice(nex, {b: p.pictures[i * n:(i + 1) * n] for i, b in enumerate(RECOLOUR['roles']['banks'])})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    return _build_of(nex).art.at


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT1: 0xFF, NR_SLOT3: HOME3, NR_SLOT6: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(PATBYTES)
        self.patp = self.sel = self.spi = self.spb = 0
        self.ports = []
        self.page = bytearray(patch.state0)
        self.scratch = bytearray(SLOT)
        self.clip = [0, 255, 0, 191]
        self.clipn = 0
        self.npat = self.natt = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x1C and val & 2:
            self.clipn = 0
        elif reg == 0x19:
            self.clip[self.clipn & 3] = val
            self.clipn += 1

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % PATBYTES] = val
            self.patp += 1
            self.npat += 1
        elif port & 0xFF == 0x57:
            a = self.attr[self.spi & 0x7F]
            a[self.spb] = val
            self.natt += 1
            self.spb += 1
            if self.spb == 4 and not a[3] & 0x40:
                a[4] = 0
                self.spb = 5
            if self.spb == 5:
                self.spi, self.spb = (self.spi + 1) & 0x7F, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.spi, self.spb = val & 0x7F, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def layer(self):
        """The sprite layer in screen coordinates: {(x, y): (palette, entry)}, a higher sprite in front."""
        out = {}
        x0, x1, y0, y1 = self.clip
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            x = a0 + (a2 & 1) * 256
            x = (x - 512 if x >= 480 else x) - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                if not (y0 <= y + j <= y1 and 0 <= y + j < 192):
                    continue
                for k in range(16):
                    b = self.pat[base + j * 8 + k // 2]
                    v = b >> 4 if not k & 1 else b & 15
                    px = x + (15 - k if a2 & 8 else k)
                    if v and x0 <= px <= x1:
                        out[px, y + j] = (a2 >> 4, v)
        return out


def ns_copy(ns, patch):
    n = NextState(patch)
    n.nr, n.attr, n.pat, n.page = dict(ns.nr), [list(a) for a in ns.attr], bytearray(ns.pat), bytearray(ns.page)
    n.patp, n.spi, n.spb = ns.patp, ns.spi, ns.spb
    return n


def swap_faults(M, atcopy, rooms):
    """At the start of a screen copy: a view whose room changes has no sprite on show, the other view keeps all of its own."""
    if atcopy is None:
        return ['the hook did not reach the copy']
    if M.rooms is None:
        return []
    before, during = atcopy
    out = []
    for v in (0, 1):
        side = lambda attrs: [i for i, a in enumerate(attrs) if a[3] & 0x80 and ((a[0] + 256 * (a[2] & 1) - 24) % 512 >= 128) == v]   # its middle
        had, has = side(before), side(during)
        if rooms[v] != M.rooms[v] and set(has) & set(had):
            out.append('old sprites over a new room: %d in view %d' % (len(set(has) & set(had)), v))
        elif rooms[v] == M.rooms[v] and rooms[1 - v] != M.rooms[1 - v] and set(had) - set(has):
            out.append('a figure taken off while the other view changes room: %d in view %d' % (len(set(had) - set(has)), v))
    return out


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get, ov=None):
        self.get, self.ov = get, dict(ov or {})

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: alt ROM below 0x4000 (slot 1 = the spare page when mapped), sites patched, slot 3 = a picture page and
    slot 6 = the state page while mapped."""

    def __init__(self, get, ov, alt, psite, ns, pictures):
        _Ov.__init__(self, get, ov)
        self.alt, self.psite, self.ns, self.pictures = alt, psite, ns, pictures
        self.romw = 0

    def __getitem__(self, a):
        nr = self.ns.nr
        if a < hwaddr.BANK_SIZE:
            if a >= SLOT and nr[NR_SLOT1] == SCRPG:
                return self.ns.scratch[a - SLOT]
            return self.alt[a]
        if 6 * SLOT <= a < 7 * SLOT and nr[NR_SLOT6] == SPAGE:
            return self.ns.page[a - 6 * SLOT]
        if 3 * SLOT <= a < 4 * SLOT and nr[NR_SLOT3] != HOME3:
            return self.pictures[(nr[NR_SLOT3] - ART_PAGE) * SLOT + a - 3 * SLOT]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        nr = self.ns.nr
        if a < hwaddr.BANK_SIZE:
            if a >= SLOT and nr[NR_SLOT1] == SCRPG:
                self.ns.scratch[a - SLOT] = v
            else:
                self.romw += 1
        elif 6 * SLOT <= a < 7 * SLOT and nr[NR_SLOT6] == SPAGE:
            self.ns.page[a - 6 * SLOT] = v
        elif 3 * SLOT <= a < 4 * SLOT and nr[NR_SLOT3] != HOME3:
            self.romw += 1
        else:
            self.ov[a] = v


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


MULT = (8, 4, 2, 1)


def _run(sim, stop, limit=3000000, ns=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = cyc = 0
    nr = ns.nr if ns is not None else None
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        if nr is not None:
            t0, m = R[RT], MULT[nr.get(hwaddr.NR_TURBO, 0) & 3]
            ops[mem[R[RPC]]]()
            cyc += (R[RT] - t0) * m
        else:
            ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return cyc if nr is not None else True


def _bit(mem, x, y):
    return mem[hwaddr.SCREEN + ROWS[y] + (x >> 3)] >> (7 - (x & 7)) & 1


def stop_of(name, pc, get, R):
    s = PATCHES[name][3]
    if s is None:
        return get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8, (R[RSP] + 2) & 0xFFFF
    if name == 'end.entry':
        return S(s), (R[RSP] - 2) & 0xFFFF           # behind the displaced PUSH IX
    if s.endswith('+3'):
        return pc + 3, R[RSP]
    return S(s), R[RSP]


def body_faults(M, o, p, R, Sim, machine, install):
    """A part's composer: both machines again from the hook's state to the composer's first own instruction (0x9D4B),
    where the build must hold the original's registers, A and R too."""
    body = (S('local.composer.body'), None)
    a = machine(Sim, _Ov(o.get), list(R), 'bo')
    a.set_tracer(_Ports(ports=[]))
    tmp = ns_copy(M.ns, M.patch)
    b = machine(Sim, _OvP(p.get, {}, M.alt, M.psite, tmp, M.patch.pictures), list(R), 'bp')
    install(b, tmp.nextreg)
    b.set_tracer(_Ports(ns=tmp))
    if not _run(a, body) or _run(b, body, ns=tmp) is False:
        return ['composer body not reached']
    return ['register %s at the composer body %04X: original %02X, patched %02X' % (RNAMES[i], body[0], a.registers[i],
                                                                                 b.registers[i])
            for i in CMP if a.registers[i] != b.registers[i]]


class Machine:
    """The build beside the original: its sprites, its state page, and where its memory differs (persons not composed)."""

    def __init__(self, patch):
        self.patch = patch
        self.alt = _alt(patch)
        self.psite = {a + k: v for a, _o, new in patch.sites for k, v in enumerate(new)}
        self.ns = NextState(patch)
        self.view = 0
        self.parts = [0, 0, 0]          # parts listed per view
        self.clean = [None, None, None]     # the view's buffer bytes its persons change, as they were without them
        self.fronts = [[], [], []]
        self.shot = {}                  # screen bytes the build's last copy left (where the original's hold persons)
        self.ending = False
        self.rooms = None               # the rooms of the last screen copy

    def overlay(self, get, v):
        """{address: byte} of view v's buffer as the build has it: the bare room with the front pictures."""
        if self.clean[v] is None:
            return {}
        buf = dict(self.clean[v])
        for at, pic in self.fronts[v]:
            for k in range(8):
                a = at + 256 * k
                if a in buf:
                    q = get(pic + k)
                    d = q | (q << 1 | q >> 7) & 255 | (q >> 1 | q << 7) & 255
                    buf[a] = buf[a] & ~d & 255 | q
        return buf


COMPOSER_OWN = (0x9F9D, 0x9F9E)   # not-address: the composer's stored stack pointer
VARS = frozenset((0xE120, 0xE121, 0xE220, 0xE221, 0xE420, 0xE421, 0xE720))      # not-address: variables in unshown lines


def event(M, pc, get, R, out=None):
    """Both machines from the same state to the same resume point. -> (failures, name, info)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    name = SITE[pc]
    patch, ns = M.patch, M.ns
    stop = stop_of(name, pc, get, R)
    fl, info = [], {}
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        return ['original did not reach the resume point'], name, info
    pre = {}                                    # where the build's memory differs before the call
    if name == 'copy.entry' and not M.ending:
        for v in (0, 1):
            pre.update(M.overlay(get, v))
    elif name == 'death.entry' and not M.ending:
        v = R[9] >> 5 & 1                      # IX low
        pre.update(M.overlay(get, v))
        pre.update(M.shot)
    p = _OvP(get, pre, M.alt, M.psite, ns, patch.pictures)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    atcopy = None
    if name == 'copy.entry':
        before = [list(a) for a in ns.attr]
        try:                                    # first to the copy's own code: what the screen shows while it runs
            tmp = ns_copy(ns, patch)
            early = machine(Sim, _OvP(get, pre, M.alt, M.psite, tmp, patch.pictures), list(R), 'q')
            install(early, tmp.nextreg)
            early.set_tracer(_Ports(ns=tmp))
            if _run(early, (S('local.copy.body'), None), ns=tmp) is not False:
                atcopy = (before, tmp.attr)
        except Exception as x:
            fl.append('hook crashed: %s' % str(x)[:80])
    try:
        reached = _run(sp, stop, ns=ns)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], name, info
    if reached is False:
        return ['hook did not reach the resume point (PC %04X)' % sp.registers[RPC]], name, info
    info['times'] = so.registers[RT] - R[RT], reached / 8.0
    info['t'] = info['times'][1] - info['times'][0]
    diff = [i for i in CMP if so.registers[i] != sp.registers[i]]
    if name == 'composer.entry' and not M.ending:
        fl.extend(body_faults(M, o, p, R, Sim, machine, install))
        dead = COMPOSER_DEAD.get(stop[0], ())
        info['dead'] = [RNAMES[i] for i in diff if RNAMES[i] in dead]
        diff = [i for i in diff if RNAMES[i] not in dead]
    for i in diff:
        fl.append('register %s at %04X: original %02X, patched %02X' % (RNAMES[i], stop[0], so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    for reg, home in ((NR_SLOT1, 0xFF), (NR_SLOT3, HOME3), (NR_SLOT6, 0)):
        if ns.nr.get(reg) != home:
            fl.append('slot register %02X left at %d' % (reg, ns.nr.get(reg)))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    top = sp.registers[RSP]
    composing = name == 'composer.entry' and not M.ending
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:
            if a not in o.ov and top - a > DEAD_STACK:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if AREA <= a < AREA + 0x80:
            continue
        want = o.ov.get(a, get(a))
        have = p.ov.get(a, get(a))
        if want == have:
            continue
        if composing and BUF <= a < BUF_END and a not in VARS and have == get(a):
            continue                            # the person: composed in the original only
        if name == 'copy.entry' and not M.ending and (hwaddr.SCREEN <= a < hwaddr.ATTR and have == p[a - hwaddr.SCREEN + BUF]
                                                     or a in pre and have == pre[a]):
            continue                            # the person missing on the screen: judged below with the sprites
        if name == 'death.entry' and a in COMPOSER_OWN:
            continue                            # the composer's saved SP: written by it (0x9D4F) before it is read (0x9F9C)
        if name == 'death.entry' and a in pre and have == pre[a] and (a & 31) >> 4 != R[9] >> 5 & 1:
            continue                            # the other view's persons stay sprites
        fl.append('memory %04X: original %02X, patched %02X' % (a, want, have))
        break
    # --- what the build holds now
    if name == 'view.entry' and not M.ending:
        v = M.view = R[11] >> 5 & 1             # IY low
        M.parts[v] = 0
        M.fronts[v] = []
        M.clean[v] = None
    elif name == 'composer.entry' and not M.ending:
        v = M.view
        num = get(VARPIC) & 127
        if M.clean[v] is None:
            M.clean[v] = {}
        for at in o.ov:                             # the bytes the game's composer changes, as they were before
            if BUF <= at < BUF_END and at not in VARS:
                M.clean[v].setdefault(at, get(at))
        if num != 8 and num < 59:
            M.parts[v] += 1
    elif name == 'front.call' and not M.ending:
        if M.view < 2 and M.clean[M.view] is not None:
            at = so.registers[4] << 8 | so.registers[5]
            M.fronts[M.view].append((at, R[8] << 8 | R[9]))
    elif name == 'copy.entry':
        if not M.ending:
            rooms = [get(VARREC + 1) & 127, get(VARREC + 33) & 127]        # not-address: the second record is 32 bytes on
            fl.extend(swap_faults(M, atcopy, rooms))
            M.rooms = rooms
        M.shot = {}
        for a, v in p.ov.items():
            if hwaddr.SCREEN <= a < hwaddr.ATTR and o.ov.get(a, get(a)) != v:
                M.shot[a] = v
        if not M.ending:
            judge(M, o, p, range(16, 104), fl, info)
    elif name == 'death.entry' and not M.ending:
        v = R[9] >> 5 & 1
        dead = get((R[8] << 8 | R[9]) + 4) != 6
        if dead:
            M.clean[v], M.fronts[v], M.parts[v] = None, [], 0
            bad = [a for a in M.shot if 0 <= (a & 31) - 16 * v < 16 and p[a] != get(a)]
            info['death screen bytes'] = len(M.shot)
            if bad:
                fl.append('after the death the view differs from the original at %d screen bytes' % len(bad))
    elif name == 'end.entry':
        M.ending = True
        M.clean, M.fronts, M.parts = [None] * 3, [[], [], []], [0, 0, 0]
        M.shot = {}
        if M.ns.layer():
            fl.append('a sprite on show in the ending')
    elif name == 'prince.begin':
        M.ending = False
        M.view = 2
        M.clean, M.fronts, M.parts = [None] * 3, [[], [], []], [0, 0, 0]
    elif name == 'local.screen.cleared':
        M.clean[0] = M.clean[1] = None
        M.fronts, M.parts[0], M.parts[1] = [[], [], []], 0, 0
        M.shot = {}
        if M.ns.layer():
            fl.append('a sprite on show after the screen clear')
    elif name == 'local.prince.shown':
        show = _Ov(get, o.ov)
        if M.clean[2] is not None:
            for src, dst, n in ((0xE080, 0x4880, 4), (0xE800, 0x5000, 6)):     # not-address: the game's two copies
                for blk in range(n):
                    for k in range(8):
                        for c in range(32):
                            a = src + 32 * blk + 256 * k + c
                            b = dst + 32 * blk + 256 * k + c
                            if get(b) == get(a) and a in M.clean[2]:
                                show.ov[b] = M.clean[2][a]
        judge(M, o, show, range(0, 192), fl, info)
    return fl, name, info


def judge(M, orig, build, lines, fl, info):
    """The build's screen with its sprites over it against the original's screen, dot for dot."""
    layer = M.ns.layer()
    need = set()
    wrong = collections.Counter()
    first = {}
    for y in lines:
        for c in range(32):
            a = hwaddr.SCREEN + ROWS[y] + c
            o, b = orig[a], build[a]
            if o != b:
                need.update((8 * c + i, y) for i in range(8) if (o ^ b) >> (7 - i) & 1)
    uncovered = [q for q in need if q not in layer]
    cells = {(x >> 3, y >> 3) for x, y in need}
    info['cells'] = (len(cells), len({(x >> 3, y >> 3) for x, y in uncovered}),
                     len({(x >> 3, y >> 3) for x, y in need if _bit(orig, x, y)}))
    for (x, y), (pal, v) in layer.items():
        o = _bit(orig, x, y)
        if pal == PAL_WEAPON:
            continue
        if v == FILL and not o:
            wrong['a coloured dot where the original is black', pal] += 1
            first.setdefault(('a coloured dot where the original is black', pal), (x, y))
        elif v == LINE and o:
            wrong['a black line dot where the original is lit', pal] += 1
            first.setdefault(('a black line dot where the original is lit', pal), (x, y))
        elif v == OUTLINE and o:
            info['outline over lit'] = info.get('outline over lit', 0) + 1
    if uncovered:
        wrong['the original differs from the bare screen and no sprite is there', -1] = len(uncovered)
        first[('the original differs from the bare screen and no sprite is there', -1)] = min(uncovered)
    info['figure dots'] = len(need)
    info['sprites'] = sum(1 for a in M.ns.attr if a[3] & 0x80)
    for k, n in wrong.items():
        fl.append('%s: %d dots (palette %d, first at %s)' % (k[0], n, k[1], first[k]))
    if out_hook is not None:
        out_hook(M, orig, build, layer)


out_hook = None                 # a test's picture writer


def first_memory(rzx_path):
    from .simrun import play_rzx
    box = []

    class First:
        def on_sim(self, sim):
            m = getattr(sim.memory, 'm', sim.memory)
            box[:] = [bytes(m[a] for a in range(65536))]

        def on_frame(self, n):
            pass

        def before(self, pc):
            pass
    play_rzx(rzx_path, First(), stop=1)
    return box[0].__getitem__


WINDOWS = ((0, 3000), (7000, 7600), (11000, 11600), (15300, 17081))      # not-address: frame numbers


def verify(patch, rzx_path, stop=None, progress=None, collect=0, windows=WINDOWS):
    """Replay the RZX on the original; inside the windows every patched place runs on both machines. -> (Counter, examples,
    states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    patch.seen = spritecheck.Passes()
    if patch.art is None:
        patch.make(first_memory(rzx_path))
    dead = collections.defaultdict(set)

    class H:
        counts = c

        def __init__(h):
            h.sim = None
            h.frame = 0
            h.M = Machine(patch)
            h.on = True

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            on = any(a <= n < b for a, b in windows)
            if on and not h.on:                  # a window begins: the build's side starts empty
                h.M = Machine(patch)
                h.M.ending = c['ending'] > 0
            h.on = on
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            if pc not in SITE:
                return
            name = SITE[pc]
            if not h.on:
                if name == 'end.entry':
                    c['ending'] += 1
                elif name == 'prince.begin':
                    c['ending'] = 0
                return
            R = h.sim.registers
            if name == 'end.entry':
                c['ending'] += 1
            elif name == 'prince.begin':
                c['ending'] = 0
            if collect and name in ('composer.entry', 'copy.entry', 'death.entry', 'local.prince.shown'):
                if sum(1 for s in states if s[0] == name) < collect:
                    states.append((name, pc, list(R), bytearray(h.get(a) for a in range(65536))))
            fl, name, info = event(h.M, pc, h.get, R)
            c[name] += 1
            for r in info.get('dead', ()):
                dead[h.get(R[RSP]) | h.get(R[RSP] + 1) << 8].add(r)
            c['hook T ' + name] += info.get('t', 0)
            c['T original'], c['T build'] = (c[k] + x for k, x in zip(('T original', 'T build'), info.get('times', (0, 0))))
            c['death screen bytes'] += info.get('death screen bytes', 0)
            if 'cells' in info:
                v = info['cells']
                c['visible colour cells checked'] += v[0]
                c['cells with a figure pixel not covered'] += v[1]
                c['cells with the figure lit on the ULA (original)'] += v[2]
                c['figure dots compared'] += info['figure dots']
                c['outline dots over lit dots'] += info.get('outline over lit', 0)
                c['most sprites'] = max(c['most sprites'], info['sprites'])
                n = sum(h.M.parts[:2]) if name == 'copy.entry' else h.M.parts[2]
                if n:
                    patch.seen.add(h.frame, ['parts'], [] if v[1] else ['parts'])
                    c['copies with persons'] += 1
                    c['most parts'] = max(c['most parts'], n)
            for k in fl:
                h.fail('%s: %s' % (name, k.split(':')[0]), (k,))

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    patch.counts = c
    patch.dead = {a: sorted(v) for a, v in dead.items()}
    if not c['figure dots compared']:
        hk.fail('no person shown: nothing verified')
    return c, ex, states


def unit_tests(patch, state, cases, clocks=(0,), own=None):
    """Each case (D, column, number, man byte, item, place) composed by the original and by the build from one captured view
    state, then copied and judged. -> Counter."""
    c = collections.Counter()
    _n, _pc, R0, mem0 = state
    for speed in clocks:
        for d, x, num, man, k, q in cases:
            mem = bytearray(mem0)
            for y in range(16, 104):            # an empty room, so only the part shows
                for col in range(32):
                    mem[BUF + ROWS[y] + col] = 0
            cx, pic = VARX, VARPIC
            mem[cx], mem[cx + 1], mem[pic], mem[pic + 1] = x, 0, num, man
            mem[S('local.item.kind') + 1], mem[S('local.item.place') + 1] = k, q
            M = Machine(patch)
            M.ns.nr[hwaddr.NR_TURBO] = speed
            R = list(R0)
            R[4] = d
            get = mem.__getitem__
            M.view = 0 if x < 16 else 1
            fl, _name, _i = event(M, S('composer.entry'), get, R)
            after = _original(S('composer.entry'), mem, R)
            Rc = list(R0)
            Rc[RPC] = S('copy.entry')
            if own is not None:
                seen = []
                globals()['out_hook'] = lambda _M, orig, _b, layer: seen.append((orig, layer))
            fl2, _name, info = event(M, S('copy.entry'), after.__getitem__, Rc)
            if own is not None:
                globals()['out_hook'] = None
                for orig, layer in seen:                # the original's lit dots against the pictures' coloured dots
                    ink = {(c * 8 + i, y) for y in range(16, 104) for c in range(32) for i in range(8)
                           if orig[hwaddr.SCREEN + ROWS[y] + c] >> (7 - i) & 1}
                    held = {q for q, (pal, _v) in layer.items() if pal == PAL_WEAPON}
                    body = {q for q, (_p, v) in layer.items() if v == FILL}
                    own.add(c['cases'], 'body %d' % (num & 127), body, ink, covered=held)
            c['cases'] += 1
            c['figure dots'] += info.get('figure dots', 0)
            for f in fl + fl2:
                c['%s FAIL!' % f.split(':')[0]] += 1
                c.bad = getattr(c, "bad", []) + [(d, x, num, man, k, q, f[:110])]
    return c


def _original(pc, mem, R):
    """The original machine's memory after the call at pc."""
    from .simpool import machine
    m = bytearray(mem)
    o = _Ov(mem.__getitem__)
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_Ports(ports=[]))
    if pc == S('composer.entry'):
        _run(so, (mem[R[RSP]] | mem[R[RSP] + 1] << 8, (R[RSP] + 2) & 0xFFFF))
    for a, v in o.ov.items():
        m[a] = v
    return m


def the_cases():
    """Every body both ways at two columns, every man byte, every held item both ways, every item place."""
    out = []
    nums = [n for n in range(59) if n != 8]
    for n in nums:
        for mir in (0, 128):
            for x in (5, 22):
                out.append((7, x, n | mir, 0x01, 0, 0))
    for r in (0, 0x20, 0x21, 0x40, 0x41, 0x60, 0x61, 1, 0x3F, 0x5F):
        for mir in (0, 128):
            out.append((7, 6, 13 | mir, r, 0, 0))
    for k in range(25):
        for mir in (0, 128):
            out.append((8, 24, 13 | mir, 0x81, k, 3))
    for q in range(125):                        # 125-127 lie past the game's table: its composer writes outside the buffer
        out.append((7, 8, 14 | (q & 1) * 128, 0xA1, 1, q))
    for n in (59, 70, 127):                     # 8 is no picture number either: the game never sets it
        out.append((7, 6, n, 0x01, 0, 0))
    return out


def front_table_faults(patch, state):
    """Every picture the game's table can put in front, drawn by the build beside one person: the sprite layer must gain
    exactly that picture at its place and lose nothing. -> ([fault], pictures tried)"""
    _n, _pc, R0, mem0 = state
    base = bytearray(mem0)
    for y in range(16, 104):
        for col in range(32):
            base[BUF + ROWS[y] + col] = 0

    def shown(at):
        mem = bytearray(base)
        mem[VARX], mem[VARX + 1], mem[VARPIC], mem[VARPIC + 1] = 5, 0, 13, 1
        M = Machine(patch)
        R = list(R0)
        R[4] = 7
        fl, _name, _i = event(M, S('composer.entry'), mem.__getitem__, R)
        after = _original(S('composer.entry'), mem, R)
        place = None
        if at is not None:
            Rf = list(R0)
            Rf[4], Rf[5], Rf[8], Rf[9], Rf[RPC] = 0x0B, 6, at >> 8, at & 255, S('front.call')     # not-address: DE = the cell place, IX = the picture
            M.view = 0
            f2, _name, _i = event(M, S('front.call'), after.__getitem__, Rf)
            fl += f2
            place = M.fronts[0][-1][0] if M.fronts[0] else None
        Rc = list(R0)
        Rc[RPC] = S('copy.entry')
        event(M, S('copy.entry'), after.__getitem__, Rc)        # its screen judging is the replay's work, not this check's
        return M.ns.layer(), place, fl

    faults, alone = [], shown(None)[0]
    tried = front_list(base.__getitem__)
    for at in tried:
        layer, place, fl = shown(at)
        if place is None:
            faults.append('%04X: not listed %s' % (at, fl[:1]))
            continue
        left, top = (place & 31) * 8, ((place >> 8 & 0x18) | place >> 5 & 7) * 8
        want = {(left + x, top + y): v for (x, y), v in front_picture(base.__getitem__, at).items()}
        missing = sum(1 for q, v in want.items() if q not in layer or layer[q][0] < PAL_FRONT or layer[q][1] != v)
        other = sum(1 for q in set(layer) | set(alone) if q not in want and layer.get(q) != alone.get(q))
        if missing or other or not want or not alone:
            faults.append('%04X: %d of its %d dots missing, %d dots changed elsewhere' % (at, missing, len(want), other))
    return faults, len(tried)


NEGATIVES = (   # (name, symbol, replacement): each must be caught
    ('the speed left at 28 MHz', 'neg_spd', b'\0\0\0\0'),
    ('R not set on the way out', 'neg_r', b'\0\0'),
    ('the speed left at 7 MHz behind the composer', 'neg_7', b'\0\0\0'),
    ('R not set behind the composer', 'neg_rout', b'\0\0'),
    ('the dead man not drawn back into the screen', 'neg_death', b'\0\0\0'),
    ('a screen clear leaves the sprites', 'neg_clr', b'\xc9\0\0'),
    ('the prince screen without its 64 lines', 'neg_prince', b'\0\0\0'),
    ('a pattern never uploaded again', 'neg_up', b'\xc9'),
    ('old sprites left on', 'neg_hide', b'\0\0'),
    ('a changed room keeps the old sprites over the copy', 'neg_room', b'\xc9'),
    ('the ending still composes into the spare page', 'neg_end', b'\x3e\0'),
    ('a view\'s list never emptied (a dead view listed again)', 'neg_view', b'\0\0\0'),
    ('the pictures in front do not cover the men', 'neg_front', b'\0\0\0'),
    ('picture numbers 59 and up listed', 'neg_59', b'\0'),
    ('the far pictures in front numbered past the picture table', 'neg_far', b'\0\0'),
    ('IX and IY swapped on the way out', 'neg_ix', b'\xdd\xe1\xfd\xe1'),
)
# name's symbol -> the frames its broken build is replayed over (else the first 3,000)
PLANT_WINDOWS = {'neg_death': (15300, 16300), 'neg_end': (16100, 16500)}     # not-address: frame numbers


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        a = patch.syms[sym]
        rom, page, area = bytearray(patch.rom_code), bytearray(patch.page_code), bytearray(patch.area_code)
        if a >= 6 * SLOT + PCODE:
            buf, off = page, a - 6 * SLOT - PCODE
        elif a >= hwaddr.BANK_SIZE:
            buf, off = area, a - AREA
        else:
            buf, off = rom, a - ROM_ORG
        buf[off:off + len(new)] = new
        out.append((name, Patch(patch.prof, bytes(rom), bytes(page), bytes(area), patch.outline, cmap=patch.cmap)))
    return out


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.counts['T original'], checker.counts['T build']


def pace_lines(patch):
    c = patch.counts
    out = ['%s: %d calls, mean %+.0f T at 3.5 MHz a call' % (n, c[n], c['hook T ' + n] / c[n]) for n in PATCHES if c[n]]
    tot = sum(v for k, v in c.items() if k.startswith('hook T '))
    out.append('%+.0f T a frame over the original in the windows' % (tot / max(1, c['frames'])))
    return out


def lookchecks():
    """nexclash.lookcheck: not a plain import, as its picture writer is development-only and this module builds."""
    return importlib.import_module('nexclash.lookcheck')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (composer hooks: each person ready-made sprites over the bare room)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        st = [s for s in states if s[0] == 'composer.entry']
        own = lookchecks().Own()
        u = unit_tests(patch, st[0], the_cases(), own=own) if st else collections.Counter()
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        ff, nf = front_table_faults(patch, st[0]) if st else ([], 0)
        if ff:
            fails['pictures in front, by the table: %s' % '; '.join(ff[:4])] = len(ff)
        say('In front  : %d pictures the game\'s table can draw, each as sprites at its place: %s' % (
            nf, 'all right' if nf and not ff else 'FAILED %s' % ff[:4]))
        nq = min(quick or 3000, 3000)
        outcomes = {}
        for (nm, sym, _b), (_n, q) in zip(NEGATIVES, negative_patches(patch)):
            q.make(first_memory(r))
            w = PLANT_WINDOWS.get(sym, (0, nq))
            nc = verify(q, r, stop=w[1], windows=(w,))[0]
            caught = any(k.endswith('!') for k in nc)
            if not caught and st and sym == 'neg_far':
                caught = bool(front_table_faults(q, st[0])[0])
            elif not caught and st:
                caught = any(k.endswith('FAIL!') for k in unit_tests(q, st[0], the_cases()))
            outcomes[nm] = caught
        get = first_memory(r)
        for label, f in (('', colour_faults(patch, get)), (' with the option', colour_faults(Patch(bright=True), get, True))):
            if f:
                fails['colours%s: %s' % (label, ', '.join(f))] = len(f)
        outcomes['the sides bright without the option'] = bool(colour_faults(Patch(bright=True), get))
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %d composer cases, %d figure dots; negative controls: %d of %d caught' % (
            u['cases'], u['figure dots'], len(outcomes) - len(missed), len(outcomes)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, windows %s: %d composer calls, %d screen copies (%d with persons), %d deaths, %d prince '
            'screens, %d endings, most %d parts and %d sprites -> %s' % (
                os.path.basename(str(r)), c['frames'], ' '.join('%d-%d' % w for w in WINDOWS), c['composer.entry'],
                c['copy.entry'], c['copies with persons'], c['death.entry'], c['local.prince.shown'], c['end.entry'], c['most parts'],
                c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        lookcheck = lookchecks()
        say('Look      : ' + lookcheck.own(runchecks.RUN, own))
        ok = ok and not own.wrong
        say('Figures   : ' + spritecheck.report(runchecks.RUN, patch.seen))
        ok = ok and not patch.seen.without
        method = 'at every screen copy, the cells where the original screen differs from the build\'s: a sprite pixel over each'
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            method, c['visible colour cells checked'], c['cells with a figure pixel not covered'],
            c['cells with the figure lit on the ULA (original)']))
        visiblecheck.report(runchecks.RUN, method, c['visible colour cells checked'],
                            c['cells with a figure pixel not covered'], c['cells with the figure lit on the ULA (original)'])
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
