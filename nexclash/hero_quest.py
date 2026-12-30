"""Hero Quest (Gremlin 1991, 128K): heroes, monsters and the pointer as hardware sprites over the game's own room.
Facts and design: games/hero_quest.md; hooks: asm/hero_quest_hooks.asm; the game's places: docs/sites/hero_quest.json (no game
address stands in this module). Verify: nexclash/hero_quest_check.py.

The game draws figures and free-standing furniture by depth into a buffer and copies that to the screen. The build leaves the figures
out of the buffer and shows ready pictures, less what furniture and boxes drawn after them cover. A picture is the game's drawing (black
lines, as they were), the body inside it in one colour a kind, and a line of the room's floor colour round it. The loader makes the
pictures once from the player's own copy (startpics): none lies in the build.
"""
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, nextboot, scenerypaint, sdengine, sdsave, sitetable, startpics, tailplace

GAME = 'hero_quest'
CMP = hooklib.CMP_R             # every register at every hook's exit
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PIC_PAGE = 24, 26, 28      # not-address: Next pages (the asm's)
A_PAGE, SETLEN = 10, 768        # not-address: pictures a page, bytes a picture
CARD_FILE = 'HEROQST.TAP'     # a quest tape's blocks; a hero's go to SIGMAR-1.TAP and so on (card_name, asm)
TAIL_ROM, REGS_ROM = 0x3C98, 0x3CCD     # not-address: the start-up tail (53 bytes) and its registers (20): zeros of the 128K's ROM 1
KEYPAD = 0x386E                 # not-address: from here to those zeros the 128K's ROM 1 has its keypad code, which this game never runs
INK, BODY, PART, OUTLINE = 1, 2, 3, 4    # entries of a kind's sixteen
WIDE, HIGH = 32, 48             # not-address: dots of a picture's six patterns
SPOTS = [(x, y) for y in (0, 16, 32) for x in (0, 16)]          # not-address: its patterns
# one colour a kind, for good: the lines are the game's black
COLOUR = {'sigmar': (146, 109, 219), 'grugni': (109, 146, 255), 'ladril': (219, 73, 73), 'zoltan': (73, 182, 73),
          'monster_0': (146, 182, 109), 'monster_1': (182, 109, 73), 'monster_2': (182, 109, 73), 'monster_3': (73, 109, 182),
          'monster_4': (219, 182, 146), 'monster_5': (146, 146, 182), 'monster_6': (182, 146, 109), 'monster_7': (146, 146, 182)}
KINDS = tuple(COLOUR) + ('pointer',)
# A part with a colour of its own: picture -> a dot of each such place, as in OPEN; kind -> the colour
PARTS = {0xE1D3: [(18, 28)]}     # not-address: the axe's blade
PART_COLOUR = {'monster_3': (182, 182, 182)}
FREE = ((255, 255, 255), (219, 219, 219), (255, 219, 146), (219, 146, 73), (146, 73, 36), (255, 255, 73), (255, 146, 36), (255, 109, 219),
        (73, 219, 219), (36, 73, 146), (109, 109, 109))         # entries 5 to 15, for paint files
# The places the room shows through, judged picture by picture (every picture stands here, also with none): one dot of each, (x, y)
# in the picture. A place is all the dots that hang together with it inside the drawing's black lines; all other places are body.
OPEN = {  # not-address: pictures and dots
    0xCB9B: [(17, 3), (12, 24), (17, 16), (6, 35)], 0xCC13: [(17, 4), (12, 30), (17, 17), (16, 18)],  # not-address: pictures, dots
    0xCC8B: [(17, 3), (17, 16), (16, 17), (14, 38)], 0xCD03: [(6, 3), (11, 24), (6, 16), (17, 35)],  # not-address: pictures, dots
    0xCD7B: [(6, 4), (11, 30), (6, 17), (7, 18)], 0xCDF3: [(6, 3), (6, 16), (7, 17), (9, 38)],  # not-address: pictures, dots
    0xCE6B: [(12, 26), (15, 4)], 0xCEE3: [(11, 26), (15, 4)], 0xCF5B: [(15, 3)], 0xCFD3: [(11, 26), (8, 4)],  # not-address: pictures, dots
    0xD04B: [(12, 26), (8, 4)], 0xD0C3: [(8, 3)], 0xD13B: [(15, 21), (21, 18)], 0xD19B: [(14, 23)], 0xD1FB: [],  # not-address: pictures, dots
    0xD25B: [(8, 21), (2, 18)], 0xD2BB: [(9, 23)], 0xD31B: [], 0xD37B: [(20, 20)], 0xD3DB: [(20, 21), (14, 24)],  # not-address: pictures, dots
    0xD43B: [(13, 21), (20, 20)], 0xD49B: [(3, 20)], 0xD4FB: [(3, 21), (9, 24)], 0xD55B: [(10, 21), (3, 20)],  # not-address: pictures, dots
    0xD5BB: [(18, 5), (12, 22), (5, 16), (4, 35)], 0xD630: [(19, 5), (12, 29), (6, 17)],  # not-address: pictures, dots
    0xD6A5: [(18, 5), (5, 17), (17, 16), (14, 37)], 0xD71A: [(16, 3), (11, 22), (18, 18), (17, 35)],  # not-address: pictures, dots
    0xD78F: [(15, 3), (11, 29)], 0xD804: [(16, 3), (6, 17), (9, 37)], 0xD879: [(12, 22), (7, 3), (17, 14), (6, 15)],  # not-address: pictures, dots
    0xD8EB: [(11, 23), (7, 3), (17, 14), (6, 15)], 0xD95D: [(7, 3), (6, 15)],  # not-address: pictures, dots
    0xD9CF: [(11, 22), (16, 3), (6, 14), (17, 15)], 0xDA41: [(12, 23), (16, 3), (6, 14), (17, 15)],  # not-address: pictures, dots
    0xDAB3: [(16, 3), (17, 15)], 0xDB25: [(8, 28), (19, 16), (18, 8), (3, 34)], 0xDB9A: [(19, 9), (7, 33)],  # not-address: pictures, dots
    0xDEBE: [(17, 6), (18, 3), (6, 5)], 0xDC0F: [(18, 9), (19, 17), (7, 34), (14, 38)],  # not-address: pictures, dots
    0xDC87: [(8, 25), (17, 12), (16, 5), (17, 33)], 0xDCF9: [(16, 12), (15, 5), (16, 31)],  # not-address: pictures, dots
    0xDD6B: [(16, 12), (15, 5), (16, 32), (9, 36)],  # not-address: pictures, dots
    0xDE4C: [(8, 30), (11, 29), (6, 30), (17, 6), (18, 3), (5, 6), (4, 30)],  # not-address: pictures, dots
    0xDF33: [(9, 28), (6, 15), (17, 5), (5, 6)],  # not-address: pictures, dots
    0xDFA5: [(13, 30), (6, 15), (12, 29), (17, 30), (17, 5), (5, 6), (19, 30)], 0xE017: [(6, 15), (17, 4), (5, 5)],  # not-address: pictures, dots
    0xDDDD: [(14, 27), (17, 5), (5, 5)], 0xE089: [(9, 23), (8, 8), (18, 10), (19, 27)],  # not-address: pictures, dots
    0xE0E9: [(9, 29), (15, 5), (18, 19), (17, 22)], 0xE15B: [(8, 22), (18, 4), (4, 36)], 0xE1D3: [],  # not-address: pictures, dots
    0xE24B: [(9, 27), (17, 4), (7, 4)], 0xE2C3: [(12, 31), (19, 20)],  # not-address: pictures, dots
    0xE33B: [(11, 22), (3, 20), (13, 21), (18, 15)], 0xE3B3: [],  # not-address: pictures, dots
}
POINTER = S('local.pointer.picture')
POINTER_LINES, POINTER_MASK = 8, 48     # not-address: lines; from its drawing to its mask

# place -> (the hook's entry, bytes of the instruction it replaces)
SITES = {'local.list.begin': ('t_begin', 3), 'local.record.draw': ('t_rec', 3), 'local.pointer.draw': ('t_cur', 4), 'local.view.copy': ('t_show', 10),
         'local.record.restore': ('t_rest', 4), 'local.pointer.restore': ('t_curo', 4), 'local.attr.blank': ('t_attr', 3),
         'local.screen.clear': ('t_clrs', 3), 'local.buffer.clear': ('t_clrb', 3), 'local.buffer.fill': ('t_fill', 4),
         'local.picture.whole': ('t_whole', 3), 'local.menu.load': ('t_menu', 3), 'local.box.draw': ('t_box', 3), 'local.panel.draw': ('t_panel', 3),
         'local.attr.back1': ('t_back', 3), 'local.attr.back2': ('t_back', 3),
         'local.floor.fill': ('t_floor', 4)}


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_hero_quest(snap):
    return snap.machine == '128K' and T.accepts(snap)


def pictures(prof):
    """[(address, kind, lines)] of the game's pictures of figures, all 24 dots wide, one plane"""
    return [(int(a, 16), k, h) for a, k, h in prof['pictures']]


def dots(get, a, wide, lines):
    np = _np()
    raw = np.frombuffer(bytes(get(a + i) for i in range(wide * lines)), np.uint8).reshape(lines, wide)
    return np.unpackbits(raw, axis=1).astype(bool)


def grow(a, diag=False):
    b = a.copy()
    b[1:] |= a[:-1]
    b[:-1] |= a[1:]
    c = b if diag else a
    left, right = c[:, 1:].copy(), c[:, :-1].copy()
    b[:, :-1] |= left
    b[:, 1:] |= right
    return b


def flood(seed, inside):
    s = seed & inside
    while True:
        t = grow(s) & inside
        if (t == s).all():
            return s
        s = t


def outside(ink):
    """The dots a square of 3 x 3 reaches from the edge without touching the drawing (a smaller break in a line is shut), and one dot more.
    ink: with a margin of 4 dots"""
    np = _np()
    edge = np.ones(ink.shape, bool)
    edge[1:-1, 1:-1] = False
    out = grow(flood(edge, ~grow(ink, True)), True)
    return out | grow(out) & ~ink


def gaps(get, a, lines, table=None):
    """The dots of a picture the scenery shows through, with a margin of 4 dots: the places OPEN names, no other (table: another table's).
    A dot of the table that is drawn or outside the figure is a fault"""
    np = _np()
    if a not in OPEN:
        raise ValueError('picture %04X is not in the table of open places' % a)
    ink = np.pad(dots(get, a, 3, lines), 4)
    inside = ~ink & ~outside(ink)
    got = np.zeros(ink.shape, bool)
    for x, y in (OPEN if table is None else table).get(a, ()):
        if not (0 <= x < 24 and 0 <= y < lines and inside[y + 4, x + 4]):        # not-address: the picture's 24 dots
            raise ValueError('picture %04X: (%d, %d) is no dot inside the figure' % (a, x, y))
        seed = np.zeros(ink.shape, bool)
        seed[y + 4, x + 4] = True
        got |= flood(seed, inside)
    return got


def look(get, a, lines, outline=True):
    """A figure's picture with its margin: palette entries, WIDE x HIGH"""
    np = _np()
    ink = np.pad(dots(get, a, 3, lines), 4)
    gap = gaps(get, a, lines)
    body = ~ink & ~outside(ink) & ~gap
    solid = ink | body
    pic = np.where(ink, INK, np.where(body, BODY, 0)).astype(np.uint8)
    pic[gaps(get, a, lines, PARTS)] = PART
    if outline:
        pic[grow(solid) & ~solid & ~gap] = OUTLINE              # none in an open place: the floor's lines stay whole there
    out = np.zeros((HIGH, WIDE), np.uint8)
    pic = pic[3:3 + HIGH, 3:3 + WIDE]
    out[:pic.shape[0], :pic.shape[1]] = pic
    return out


def pointer(get, outline=True):
    np = _np()
    ink = dots(get, POINTER, 3, POINTER_LINES)
    keep = dots(get, POINTER + POINTER_MASK, 3, POINTER_LINES)
    pic = np.where(ink, INK, np.where(keep | (not outline), 0, OUTLINE)).astype(np.uint8)
    if pic[:, 16:].any():                                       # not-address: a pattern's dots
        raise ValueError('the pointer is wider than a pattern')
    out = np.zeros((16, 16), np.uint8)
    out[:POINTER_LINES] = pic[:, :16]
    return out


def packed(p):
    return bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel())


def painted(pic, name, cmap):
    for (n, y, b), v in (cmap or {}).items():
        if n == name:
            for i in range(8):
                if pic[y, 8 * b + i] and v[i]:
                    pic[y, 8 * b + i] = v[i]
    return pic


class Art:
    """The pictures as patterns, six each, ten pictures a page; the pointer's one behind the first ten"""

    def __init__(self, get, pics, outline=True, cmap=None):
        self.pics, self.boxes, self.at = pics, {}, {}
        for n, (a, kind, lines) in enumerate(pics):
            name = '%04X' % a
            self.boxes[name] = painted(look(get, a, lines, outline), name, cmap)
            self.at[name] = ('at', [(x, y, self.first(n) + i) for i, (x, y) in enumerate(SPOTS)])
        self.boxes['pointer'] = painted(pointer(get, outline), 'pointer', cmap)
        self.at['pointer'] = ('at', [(0, 0, A_PAGE * 6)])

    @staticmethod
    def first(n):
        """A picture's first pattern, counted through the pages"""
        return n // A_PAGE * (PAGE // 128) + n % A_PAGE * 6     # not-address: bytes of a pattern

    def banks(self):
        size = -(-len(self.pics) // (2 * A_PAGE)) * RAM
        data = bytearray(size)
        for name, (_at, spots) in self.at.items():
            for x, y, n in spots:
                data[128 * n:128 * n + 128] = packed(self.boxes[name][y:y + 16, x:x + 16])      # not-address: a pattern
        return {PIC_PAGE // 2 + i // RAM: bytes(data[i:i + RAM]) for i in range(0, size, RAM)}


def mirrored(get, pics):
    """{picture: a later one that is it turned round, dot for dot}"""
    out, seen = {}, {}
    for a, kind, lines in pics:
        d = dots(get, a, 3, lines)
        first = seen.pop((lines, d[:, ::-1].tobytes()), None)
        if first is not None:
            out[first] = a
        else:
            seen[lines, d.tobytes()] = a
    return out


R_INK, R_NEAR, R_OUT, R_OUT2, R_GAP = 1, 2, 4, 8, 16       # the recipe's bits on its canvas
SEE = 8                                                     # an entry for a while: an open place's dot, which gets no outline


def recipe(get, pics, outline=True, cmap=None):
    """The same pictures as steps for the start-up (startpics.py)"""
    r, all8 = startpics.Recipe(), startpics.AROUND
    masks = {}                                                  # what the steps leave on a dot -> its entry

    def shape(r):
        r.beside(R_INK, all8, 1, 0, R_NEAR)
        r.fill([(1, 1)], R_NEAR | R_OUT, 0, R_OUT)              # where a square of 3 x 3 stands clear of the drawing
        r.beside(R_OUT, all8, 1, 0, R_OUT2)
        r.near(R_OUT2, R_INK | R_OUT2, R_OUT)

    for v in range(32):                                         # not-address: five bits
        masks[v] = INK if v & R_INK else SEE if v & R_GAP else 0 if v & (R_OUT | R_OUT2) else BODY

    def finish(r):
        r.map(masks)
        if outline:
            r.near(INK | BODY, INK | BODY | OUTLINE | SEE, OUTLINE)
        r.map({SEE: 0})
    dest = lambda n: r.dest(PIC_PAGE // 2 + n // (2 * A_PAGE), n // A_PAGE % 2 * PAGE + n % A_PAGE * SETLEN)       # noqa: E731
    own = {q for q, _y, _b in cmap or {}}
    twin, done = mirrored(get, [q for q in pics if '%04X' % q[0] not in own]), set()
    for n, (a, kind, lines) in enumerate(pics):
        if a in done:
            continue
        r.mark()
        r.size(30, lines + 6)                                   # not-address: the picture and 3 dots all round
        r.read(R_INK, a, 3, lines, x=3, y=3)
        for x, y, w, h in ((0, 0, 30, 1), (0, lines + 5, 30, 1), (0, 1, 1, lines + 4), (29, 1, 1, lines + 4)):      # not-address: a wall at the edge
            r.box(x, y, w, h, R_NEAR)
        r.piece('shape', shape)
        holes = [(int(x) - 1, int(y) - 1) for y, x in _np().argwhere(gaps(get, a, lines))]
        if holes:
            r.fill(holes, R_INK | R_OUT | R_OUT2 | R_GAP, 0, R_GAP)
        r.piece('finish', finish)
        if PARTS.get(a):
            r.fill([(x + 3, y + 3) for x, y in PARTS[a]], INK | OUTLINE, 0, PART)      # not-address: the 3 dots round the picture
        rows = [(2 + 8 * b, 2 + y, v) for (q, y, b), v in (cmap or {}).items() if q == '%04X' % a and any(v)]
        if rows:
            r.paint(rows)
        dest(n)
        r.cut([(2 + x, 2 + y) for x, y in SPOTS])
        other = twin.get(a)
        if other is not None:                                   # the figure turned round
            r.flip()
            dest([q[0] for q in pics].index(other))
            r.cut([(2 + x, 2 + y) for x, y in SPOTS])
            done.add(other)
    r.mark()
    r.size(24, 16)                                              # not-address: the pointer: 24 x 8 dots
    r.read(INK, POINTER, 3, POINTER_LINES)
    if outline:
        r.read(OUTLINE, POINTER + POINTER_MASK, 3, POINTER_LINES, invert=True)
        r.map({INK | OUTLINE: INK})
    rows = [(8 * b, y, v) for (q, y, b), v in (cmap or {}).items() if q == 'pointer' and any(v)]
    if rows:
        r.paint(rows)
    r.dest(PIC_PAGE // 2, A_PAGE * SETLEN)
    r.cut([(0, 0)])
    return r


def palettes():
    """The sprites' 256 colours, 9 bits each: sixteen a kind: the lines, the body, the outline (the hooks give it the room's floor colour)"""
    out = bytearray()
    for k in KINDS:
        own = [(0, 0, 0), (0, 0, 0), COLOUR.get(k, (255, 255, 255)), PART_COLOUR.get(k, FREE[0]), (255, 255, 255)] + list(FREE)
        for r, g, b in own:
            v = [round(c * 7 / 255) for c in (r, g, b)]
            out += bytes((v[0] << 5 | v[1] << 2 | v[2] >> 1, v[2] & 1))
    return bytes(out).ljust(512, b'\0')                         # not-address: 256 colours


class Patch:
    name = 'Hero Quest figures -> hardware sprites; the room and its furniture stay the game\'s'
    uses_printer_buffer = True
    keep_printer_buffer = True          # the menu's program and the room's colours lie there
    hook_page_data = b''
    tail_in_rom = TAIL_ROM              # the quest list's titles lie where a tail would fit
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True):
        """poke: {label or (label, offset): bytes}, unhook: names of places left alone (planted faults)"""
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap or {}, dict(poke or {}), outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.unhook = tuple(unhook)
        self.sites = [(S(n), T.expected(n)[:size], (b'\xcd' + y[label].to_bytes(2, 'little')).ljust(size, b'\0'))
                      for n, (label, size) in SITES.items() if n not in unhook]
        self.extra_banks, self.art, self.start_pictures = {}, None, None
        tailplace.bring_rom128(self, ALT_PAGE, REGS_ROM)
        high, at = bytearray(self.page), y['ROM_ORG'] - PAGE
        if not KEYPAD <= y['ROM_ORG'] <= y['rom_end'] < TAIL_ROM or any(high[TAIL_ROM - PAGE:REGS_ROM - PAGE + 20]):     # not-address: registers
            raise ValueError('the hooks\' or the start-up\'s place in the 128K\'s ROM 1 is not as expected')
        high[at:at + len(self.rom_code)] = self.rom_code
        for k, v in self.poke.items():
            a = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            if a >= PAGE:
                high[a - PAGE:a - PAGE + len(v)] = v
        self.page = bytes(high)
        self.card(outline)

    def card(self, outline):
        """Saves go to the SD card (games/hero_quest.md "SD save"): the module, and the game's two tape calls through card_sv / card_ld,
        which give each hero, by name and number, a file of its own."""
        y = self.syms
        self.stub_extra = self.setup                            # the module's own set-up goes behind this one (set_art fills the colours)
        sdengine.install(self, CARD_FILE)
        at = 0xC000 + int(sdsave.profile()['syms']['cfg_name'], 16) - 0xE000       # not-address: the module's page in slot 6
        high = bytearray(self.page)
        for label, v in (('card_at', at.to_bytes(2, 'little')), ('card_page', bytes((self.sd.page,)))):
            high[y[label] - PAGE:y[label] - PAGE + len(v)] = v
        self.page = bytes(high)
        for name, op, label in (('local.card.save', 0xCD, 'card_sv'), ('local.card.load', 0xC3, 'card_ld')):
            if label not in self.unhook:
                self.sites.append((S(name), T.expected(name)[:3], bytes((op,)) + y[label].to_bytes(2, 'little')))

    def set_art(self, get):
        y, pics = self.syms, pictures(self.prof)
        self.art = Art(get, pics, self.outline, self.cmap)
        self.get = get
        page = bytearray(self.code).ljust(PAGE, b'\0')
        for name, row in (('pic_lo', [a & 255 for a, _k, _h in pics]), ('pic_hi', [a >> 8 for a, _k, _h in pics]),
                          ('pic_kind', [16 * KINDS.index(k) for _a, k, _h in pics]), ('pic_high', [h for _a, _k, h in pics])):
            page[y[name]:y[name] + len(row)] = bytes(row)
        for k, v in self.poke.items():
            a = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            if a < PAGE:
                page[a:a + len(v)] = v
        self.hook_page = bytes(page)
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 512] = palettes()                         # not-address: 256 colours of two bytes
        self.stub_extra = bytes(setup) + self.stub_extra[len(setup):]
        self.extra_banks = {ALT_PAGE // 2: self.page + self.altrom_low[1], HOOK_PAGE // 2: self.hook_page + bytes(PAGE), **self.art.banks()}
        self.start_pictures = recipe(get, pics, self.outline, self.cmap)

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10 or snap.port7ffd & 7:
            raise ValueError('Hero Quest patch expects the 128K snapshot with ROM 1 and bank 0 paged')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '128K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Hero Quest dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(lambda a, m=bytes(ram): m[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/hero_quest_colours.json'       # a painted colour map; none yet: the colours above
PIC_BANKS = tuple(range(PIC_PAGE // 2, PIC_PAGE // 2 + 3))      # not-address
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=PIC_BANKS, count=384, body=INK, inside=BODY, outline=OUTLINE, bare=()),        # not-address: patterns
            'note': 'key = picture address or pointer:line,byte of the picture\'s box (a dot of margin round it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    name, at = k.split(':')
    y, b = at.split(',')
    return name, int(y), int(b)


def colour_map():
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), COLOURS)
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return {map_key(k): v for k, v in json.load(f).get('map', {}).items()}


def colour_identity(peek):
    """Every picture's place in the game with its bytes' sum: a colour map belongs to these drawings"""
    return {'%04X' % a: hashlib.md5(bytes(peek(a + i) for i in range(3 * h))).hexdigest()[:8] for a, _k, h in pictures(load_profile())}


def outlined(have, get):
    """Which variant a build is, by its own pictures: does a dot show that the pictures without an outline leave empty. A paint file's
    entries never fill an empty dot, so a painted build answers the same."""
    np = _np()
    for b, bare in Art(get, pictures(load_profile()), False).banks().items():
        x, y = (np.frombuffer(d, np.uint8) for d in (have[b], bare))
        if any(((x & m != 0) & (y & m == 0)).any() for m in (0x0F, 0xF0)):
            return True
    return False


def _build_of(nex, cmap=None, variant=outlined):
    """The patch a sprite .nex was built by: with or without the outline, as its own bytes say"""
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    get = lambda a, m=bytes(ram): m[a - RAM]                    # noqa: E731
    p = Patch(cmap=cmap)
    if HOOK_PAGE // 2 not in have or bytes(have[HOOK_PAGE // 2][:64]) != p.code[:64]:
        raise ValueError('not a Hero Quest sprite build of this version')
    p.outline = variant(have, get)
    p.set_art(get)
    return p


def recolour(nex, cmap, variant=outlined):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the pictures made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()}, variant)
    out, changed = startpics.repaint(nex, p, {b: p.extra_banks[b] for b in PIC_BANKS})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): 'kind:picture', the picture by its place in the game."""
    art = _build_of(nex).art
    kinds = {'%04X' % q: k for q, k, _h in art.pics}
    return {'%s:%s' % (kinds[n], n) if n in kinds else n: v for n, v in art.at.items()}


class Plain(tailplace.Plain128):
    """The conversion alone, with the 128K's ROMs; the start-up tail in ROM 1's zeros, as in the sprite build"""
    tail_in_rom, uses_printer_buffer = TAIL_ROM, True

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
        tailplace.bring_rom128(self, self.PAGE, REGS_ROM)


def paint_cases(nexes, variant=outlined):
    """The finished sprite builds repainted: an empty map gives each back byte for byte; one row of one picture in another entry
    changes those dots and nothing of the game, the hooks or the ROMs. -> faults"""
    from .recolour import banks
    np, bad = _np(), []
    a, _k, lines = pictures(load_profile())[0]
    for nex in nexes:
        old = banks(nex)
        get = lambda q, m=old[5] + old[2] + old[0]: m[q - RAM]  # noqa: B023, E731
        pic = look(get, a, lines, outlined(old, get))
        row = next(y for y in range(HIGH) if (pic[y, 8:16] == INK).any())
        try:
            if recolour(nex, {}, variant)[0] != nex:
                bad.append('an empty map does not give the build back')
            new = banks(recolour(nex, {'%04X:%d,1' % (a, row): [9] * 8}, variant)[0])
        except ValueError as e:
            return bad + [str(e)]
        dots = lambda h: np.concatenate([np.dstack((np.frombuffer(h[b], np.uint8) >> 4, np.frombuffer(h[b], np.uint8) & 15)).ravel()     # noqa: B023, E731
                                         for b in PIC_BANKS])
        was, now = dots(old), dots(new)
        changed = was != now
        if not changed.any() or set(now[changed]) != {9} or not was[changed].all():
            bad.append('one colour changes other dots than its own')
        if any(old[b] != new.get(b) for b in list(range(8)) + [ALT_PAGE // 2, HOOK_PAGE // 2]):
            bad.append('one colour changes the game, the hooks or the ROMs')
    return bad


def build(z80, out, name, say=print):
    """The plain build (the 128K's ROMs), the sprite build and the one without outlines, with their boot checks -> (ok, the sprite patch)"""
    from . import z80tonex as zt
    good, cmap, main = True, colour_map(), None
    for label, ending, patch in (('Plain', '', Plain()), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               ('No outline', '_nooutline', Patch(cmap=cmap, outline=False))):
        path = os.path.join(out, name + ending + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        tail = conv[1], conv[1] + len(conv[2])                  # in the stack's dead bytes: below the start's SP, nothing of the game's
        bad = [q for more in (False, True) for q in nextboot.check(path, z80, patch, tail, nexload=more)]
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if ending == '_sprites':
            main = patch
            good = startpics.told(path, patch, say) and good
    return good, main


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The replay of the original with the build beside it (hero_quest_check.py)"""
    from . import hero_quest_check
    return hero_quest_check.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states=(), enough=None):
    from . import hero_quest_check
    return hero_quest_check.unit_tests(patch, states, enough)


def auto(a, z80, name, out, say):
    """Build and prove (nexclash.py)"""
    from . import figoutline, lookcheck, runchecks, spritecheck, visiblecheck
    from . import hero_quest_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (the room and its furniture stay the game\'s; heroes, monsters and the pointer sprites, pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d pictures, %d patterns, made at start-up' % (len(patch.art.pics), 6 * len(patch.art.pics) + 1))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': dict(figoutline.toggle(name + '_nooutline.nex'))}, f, indent=1)
    quick = getattr(a, 'quick', None)
    nexes = []
    for ending in ('_sprites', '_nooutline'):
        with open(os.path.join(out, name + ending + '.nex'), 'rb') as f:
            nexes.append(f.read())
    painted_bad = paint_cases(nexes)
    say('Unit      : paint: both sprite builds repainted -> %s' % ('PASS' if not painted_bad else 'FAIL %s' % painted_bad))
    ok = ok and not painted_bad
    card = ck.card_cases(os.path.join(out, name + '_sprites.nex'), patch)
    say('Unit      : SD save: two heroes saved and loaded by the game\'s own code, one twice, one never saved, a quest block -> %s' % (
        'PASS' if not card else 'FAIL %s' % card))
    caught = ck.card_fault(z80)
    say('Negative  : a save does not name its file -> %s' % ('caught' if caught else 'MISSED'))
    ok = ok and not card and caught
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=2)
        chk = ck.verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures shown'] or not c['view.copy']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own_dots, source='data')
        if chk.own_dots.wrong or not chk.own_dots.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states) if states else {'no state for the unit cases!': 1}
        bad = {k: v for k, v in u.items() if k.endswith('!')}
        fails.update(bad)
        say('Unit      : %d cases, %d pictures cut in every way, %d interrupts inside a hook -> %s' % (
            u.get('unit cases', 0), len(patch.art.pics), u.get('interrupts inside a hook', 0), 'PASS' if not bad else 'FAIL %s' % bad))
        say('Verify    : %s  %d frames; %s; %d figures, at most %d; %d sprite layers dot for dot; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[n], n) for n in sorted(ck.SITE.values()) if c[n]), c['figures shown'],
            c['most figures'], c['layers compared'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            %s' % ck.pace_line(c))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i and states:
            outcomes = {}
            for n, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=1) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            outcomes['a repaint forgets that the outline is off'] = bool(paint_cases(nexes, lambda _have, _get: True))
            say('Negative  : a repaint forgets that the outline is off -> %s' % ('caught' if outcomes['a repaint forgets that the outline is off'] else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            ok = visiblecheck.report(runchecks.RUN, 'colour bytes at every patched place: the build writes none', c['layers compared'] * 768, 0, 0,        # not-address: colour cells
                                     original_zero_reason='a room has one colour: the figure routines write no colour byte'
                                     ).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def hook_times(checker):
    """What looppace asks for (nexclash/looppace.py)"""
    from . import hero_quest_check
    return hero_quest_check.hook_times(checker)
