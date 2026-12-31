"""Saboteur II (Durell 1987, 48K): heroine, guards, pumas, bats, flames, thrown things, glider and motorbike as hardware sprites.
Facts and design: games/saboteur_ii.md; hooks: asm/saboteur_ii_hooks.asm; the game's places: docs/sites/saboteur_ii.json (no game
address stands in this module).

One renderer draws the play area: for each marked cell of 32 x 18 it stacks five cell maps (scenery, guards 1, guards 2, heroine,
foreground) into one cell. In the build it leaves the three figure maps out, and glider and motorbike are out of the foreground map
while it runs; the hook behind it shows the pass's figures as ready-made pictures, made here from the game's own cells at build time,
both ways round, as 4-bit tiles in pages of the .nex: 1 body, 2 the lines inside, 3 the outline, 4-15 free for painting. The
foreground and the cells that hide figures cut them. What the figures' cells took in the original is waited out,
counted from the maps, picture or not; R leaves each hook as in the original. Interrupts stay on.

Verify: the original and the patched code from the same recorded state at every patched place: registers, memory, the bare scenery,
the time, and the sprite layer dot for dot against the figures the game's own stamps put into its maps (never the build's lists or
tiles); those must fill the maps cell for cell, and the maps laid on the bare scenery must give the original's own screen. Two
guards in one map (three rooms): the original wipes or scrambles one of them there; each is judged whole, from its own stamp.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startpics, visiblecheck

GAME = 'saboteur_ii'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, LIB_PAGE = 26, 28    # not-address: the asm's PG_HOOK, PG_LIB
PLANE_PAGE = 38                 # not-address: the asm's PG_PLANE
PLANE_BYTES = 128               # not-address: a tile's two planes of 64 bytes, found as the tile is
ROOM_END = 0x3D00               # not-address: end of the 48K ROM's free bytes
COLS, ROWS = 32, 18             # not-address: the cell maps' size
CELLS = COLS * ROWS
NONE = 0xFF                     # a map's empty cell
HIDES, SOLID = 199, 228         # not-address: scenery codes that hide figures; solid foreground codes
FIRST_THING, THING_CODES = 210, 16      # not-address: thrown things and bats: their cell codes
FLAMES = (163, 164, 165)        # not-address: a flame's cells: nozzle, middle, end

RENDER, ROOM, PASS = S('local.render.entry'), S('local.room.call'), S('local.pass.call')
STAMP, FLAME = S('local.stamp.call'), S('local.flame.start')
MENU, CLEAR, FLASH = S('local.menu.clear'), S('local.screen.clear'), S('local.flash.clear')
CUTS = (('local.guard1.skip', b'\x18\x3b'), ('local.guard2.skip', b'\x18'), ('local.player.ink', bytes(3)), ('local.player.skip', b'\x18\x2c'))
MAPS = (S('local.layer.guard1'), S('local.layer.guard2'), S('local.layer.player'))
FLAGS = (S('local.mirror.guard1'), S('local.mirror.guard2'), S('local.mirror.flag'))
GUARD_GFX, GIRL_GFX, FORE_GFX = S('local.tiles.guard'), S('local.tiles.player'), S('local.fore.tiles') - 34      # not-address: that site is code 2's
BACK, FORE, MARKS, THINGS = S('local.layer.back'), S('local.layer.fore'), S('local.cell.flags'), S('local.things')
GIRL, PLACE, COLUMN, INK = S('local.player.picture'), S('local.player.place'), S('local.player.column'), S('local.player.colour')
HOOKS = ((ROOM, 'local.room.call', 'e_room'), (PASS, 'local.pass.call', 'e_pass'), (STAMP, 'local.stamp.call', 'e_stamp'),
         (FLAME, 'local.flame.start', 'e_flame'), (MENU, 'local.menu.clear', 'e_menu'), (CLEAR, 'local.screen.clear', 'e_clear'),
         (FLASH, 'local.flash.clear', 'e_flash'))
NAMES = {ROOM: 'rooms drawn', PASS: 'passes', STAMP: 'stamps', FLAME: 'flames', MENU: 'menus', CLEAR: 'screen clears', FLASH: 'flashes'}
INTERIORS = ()                  # every patched instruction keeps its length; no jump leads into one
CMP = hooklib.CMP_R             # R included: the game draws its chances from it
RR = 15                         # not-address: the simulator's index of R


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_saboteur_ii(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

KINDS = ('ninja', 'guard', 'puma', 'thrown', 'bat', 'flame', 'bike', 'glider')
# palette rows: the kinds', the flame's in both of the game's colours, the heroine under current in each ink the game gives her
ROWS_OF = ('ninja', 'guard', 'puma', 'thrown', 'bat', 'flame', 'flame_yellow', 'bike', 'glider',
           'ninja_red', 'ninja_magenta', 'ninja_cyan', 'ninja_yellow', 'ninja_white')
INK_ROWS = {2: 9, 3: 10, 5: 11, 6: 12, 7: 13}
BODY, INSIDE, OUTLINE = 1, 2, 3                 # palette entries, the same in every row
ROLES = (BODY, INSIDE, OUTLINE)
RED_DOT, CYAN_DOT = 6, 12                       # the motorbike's other two inks among entries 4-15
# RRRGGGBB. Body: the figures' own ink, black. Lines: in the original the wall's paper; one fixed colour each: dark white for the
# heroine and the bats, yellow for guard and puma, which is no room's main colour (their walls: green, blue). Thrown: white, the game's own against the sky.
DARK_WHITE, YELLOW, RED = 0xB6, 0xD8, 0xA0                   # not-address: colours
ULA_YELLOW = 0xB4                                              # not-address: the screen's own yellow, the glider's
COLOURS_OF = {'ninja': (0x00, DARK_WHITE, DARK_WHITE), 'guard': (0x00, YELLOW, YELLOW), 'puma': (0x00, YELLOW, YELLOW),
              'thrown': (0xFF, 0x00, 0x00), 'bat': (0x00, DARK_WHITE, DARK_WHITE), 'flame': (RED, 0x00, 0x00),
              'flame_yellow': (YELLOW, 0x00, 0x00), 'bike': (0x00, 0x00, 0x00), 'glider': (ULA_YELLOW, 0x00, 0x00),
              'ninja_red': (RED, 0x00, 0x00), 'ninja_magenta': (0xA2, 0x00, 0x00), 'ninja_cyan': (0x16, 0x00, 0x00),
              'ninja_yellow': (YELLOW, 0x00, 0x00), 'ninja_white': (DARK_WHITE, 0x00, 0x00)}
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15: the computer's colours
COST = (2658, 3922, 2661, 3925, 2398, 3662)     # 3.5 MHz T of a figure's cell in the renderer: guards 1, guards 2, heroine; as drawn, turned
FETCHES = (61, 93, 61, 93, 39, 71)    # its instruction fetches (R), the same way, less those of the jump past it
LINE_T = 224                                    # not-address: T a line of a 48K frame
GIRL_PICS = (0, 36, 70, 103, 137, 171, 205, 246, 288, 444, 486, 570, 612, 654, 696, 738)    # not-address: from local.pics.rolls on
GIRL_HIT = 528                                  # not-address: the same; its cell 23 takes two looks
SMALL_GAP = 24                                  # not-address: dots: a closed gap up to this size belongs to the figure


def front_kinds():
    """glider and motorbike: (kind, first code, codes, columns, rows, row in the map, pictures' addresses)"""
    g, b = S('local.pics.glider'), S('local.pics.bike')
    return (('glider', 69, 29, 11, 4, 5, (g,)), ('bike', 98, 39, 11, 5, 10, (b + 55, b)))      # not-address: cell codes, sizes


def thing_kind(code):
    return 'bat' if code >= 224 else 'thrown'   # not-address: cell codes


def poses(get):
    """[(kind, number, address or None, columns, rows, cell codes, graphics)] of every picture."""
    row = lambda a, n: [get(a + i) for i in range(n)]       # noqa: E731
    base, run, legs = S('local.pics.rolls'), S('local.pics.run'), S('local.pics.legs')
    girl = [(base + d, row(base + d, 42)) for d in GIRL_PICS]
    hit = row(base + GIRL_HIT, 42)
    girl += [(base + GIRL_HIT, hit), (base + GIRL_HIT, hit[:23] + [hit[23] ^ 7] + hit[24:])]         # not-address: her arm moves
    upper = row(run, 24)
    upper[15] = min(upper[15], upper[15] ^ 0x9B)                                  # not-address: what she carries sways
    for k in range(8):
        girl.append((run, upper[:15] + [upper[15] ^ (0x9B if k & 4 else 0)] + upper[16:] + row(legs + 18 * (k & 3), 18)))
    out = [('ninja', i, a, 6, 7, c, GIRL_GFX) for i, (a, c) in enumerate(girl)]
    walk, puma = S('local.pics.guards'), S('local.pics.pumas')
    guards = (walk - 177, walk - 136, walk, walk + 41, walk + 82, walk + 122, walk + 164, walk + 204)        # not-address: offsets
    out += [('guard', i, a, 6, 7, row(a, 42), GUARD_GFX) for i, a in enumerate(guards)]
    out += [('puma', i, a, 8, 3, row(a, 24), GUARD_GFX) for i, a in enumerate([puma + 24 * i for i in range(4)] + [walk + 246])]
    out += [(thing_kind(c), c - FIRST_THING, None, 1, 1, [c], GIRL_GFX) for c in (210, 211, 212, 213, 218, 219, 220, 221, 222, 223, 224, 225)]
    out += [('flame', i, None, 1, 1, [c], GUARD_GFX) for i, c in enumerate(FLAMES)]
    return out + [(k, i, None, cols, rows, row(a, cols * rows), None) for k, _f, _n, cols, rows, _r, at in front_kinds() for i, a in enumerate(at)]


def flame_row(n, lit):
    """The nozzle keeps the guard's own ink, as in the original."""
    return lit if n else 'guard'


def beside(d):
    """the original's mask of a line: the ink and one dot on both sides, inside the cell"""
    return (d | d << 1 | d >> 1) & 255


def dots(get, codes, cols, gfx, back=False):
    """Cells as dots -> (solid, ink); back: turned round, the picture as a whole."""
    np = _np()
    rows = len(codes) // cols
    solid, ink = np.zeros((8 * rows, 8 * cols), bool), np.zeros((8 * rows, 8 * cols), bool)
    for i, c in enumerate(codes):
        if c != NONE:
            b = np.array([get(gfx + 8 * c + k) for k in range(8)], np.uint8)
            y, x = 8 * (i // cols), 8 * (i % cols)
            ink[y:y + 8, x:x + 8] = np.unpackbits(b[:, None], axis=1)
            solid[y:y + 8, x:x + 8] = np.unpackbits(np.array([beside(int(q)) for q in b], np.uint8)[:, None], axis=1)
    return (solid[:, ::-1], ink[:, ::-1]) if back else (solid, ink)


def counting(role):
    """The dots that take outline and inside with them when covered: the body's, and those beside an outline or inside dot that
    touches no body dot (it has nothing else to belong to)."""
    np = _np()
    far = (role > BODY) & (role < 4) & ~near(role == BODY, True)          # not-address: entries from 4 on are paint
    return (role == BODY) | (role > 0) & near(far, True)


def seen_of(r, counts, through):
    """A figure's dots on show. What scenery covers is not, and nor are the outline and inside that belong to a covered part: a dot
    of them beside a covered dot of the figure (one of `counts`) shows only when it touches a body dot that is itself on show."""
    np = _np()
    out = np.where(through, r, 0)
    of_hidden = near(counts & (out == 0), True) & ~near(out == BODY, True)
    out[of_hidden & (r > BODY)] = 0
    return out


def near(a, eight):
    """The dots beside those of `a`"""
    np = _np()
    o, n = np.zeros_like(a), np.pad(a, 1)
    h, w = n.shape
    for u in (-1, 0, 1):
        for v in (-1, 0, 1):
            if (u or v) and (eight or not (u and v)):
                o |= n[1 + u:h - 1 + u, 1 + v:w - 1 + v]
    return o



def gaps(a):
    """The small closed gaps of `a`: groups of dots not in it, no way out up, down, left or right, up to SMALL_GAP dots."""
    np = _np()
    out, seen = np.zeros_like(a), a.copy()
    h, w = a.shape
    for y, x in zip(*np.nonzero(~a)):
        if seen[y, x]:
            continue
        group, todo, open_ = [], [(int(y), int(x))], False
        seen[y, x] = True
        while todo:
            v, u = todo.pop()
            group.append((v, u))
            for q, p in ((v - 1, u), (v + 1, u), (v, u - 1), (v, u + 1)):
                if not (0 <= q < h and 0 <= p < w):
                    open_ = True
                elif not seen[q, p]:
                    seen[q, p] = True
                    todo.append((q, p))
        if not open_ and len(group) <= SMALL_GAP:
            for v, u in group:
                out[v, u] = True
    return out


def look(solid, ink):
    """Dots with a free margin round them -> 0 nothing, 1 body (the ink), 2 lines and small closed gaps, 3 the outline: up, down, left
    and right of the body where the figure ends. Gaps the drawing leaves open stay open."""
    np = _np()
    body = ink | solid | gaps(ink | solid)
    edge = near(ink, False) & ~ink
    out = np.zeros(solid.shape, np.uint8)
    out[body] = INSIDE
    out[edge & ~body] = OUTLINE
    out[body & ~ink & near(~(body | edge), False)] = OUTLINE        # the drawing's own line, where it is the last dot
    out[ink] = BODY
    return out


FRONT_INKS = {'bike': {BODY: 0, RED_DOT: 2, CYAN_DOT: 5}, 'glider': {INSIDE: 0, BODY: 6}}      # not-address: entry -> ink


def front_look(get, kind, codes, cols, filled=False):
    """Glider and motorbike: foreground cells, each with its own two colours -> the picture with its margin (8 at the sides, 4)."""
    np = _np()
    rows = len(codes) // cols
    img = np.zeros((8 * rows + 8, 8 * cols + 16), np.uint8)
    entry = {i: e for e, i in FRONT_INKS[kind].items()}
    for i, c in enumerate(codes):
        if c == NONE:
            continue
        b = np.array([get(FORE_GFX + 17 * c + k) for k in range(16)], np.uint8)
        att = get(FORE_GFX + 17 * c + 16)
        m, d = (np.unpackbits(b[k::2, None], axis=1).astype(bool) for k in (0, 1))
        y, x = 8 * (i // cols) + 4, 8 * (i % cols) + 8
        paper = att >> 3 & 7
        img[y:y + 8, x:x + 8] = np.where(d, entry[att & 7], np.where(m, 0, entry.get(paper, 0)))
    if filled:                                  # only a planted fault: gaps filled and an outline round it
        full = img > 0
        close = near(full, False) & ~full
        img[gaps(full | close)] = INSIDE
        img[close & (img == 0)] = OUTLINE
    return img                                  # the original's own dots: nothing filled, no outline, gaps stay the sky's


def picture(get, kind, codes, cols, gfx, filled=False):
    """-> the picture with its margin, as drawn: 8 dots at the sides (a cell's: 4), 4 above and below"""
    np = _np()
    if gfx is None:
        return front_look(get, kind, codes, cols, filled)
    mx = 4 if cols == 1 else 8                                          # not-address: dots
    if kind == 'flame':                         # its neighbours beside it: a flame is one body
        i = FLAMES.index(codes[0])
        three = [FLAMES[max(0, i - 1)], codes[0], FLAMES[min(2, i + 1)]]
        solid, ink = dots(get, three, 3, gfx)
        box = look(np.pad(solid, ((4, 4), (0, 0))), np.pad(ink, ((4, 4), (0, 0))))[:, 4:20].copy()
        box[:, :4], box[:, 12:] = 0, 0
        return box
    solid, ink = dots(get, codes, cols, gfx)
    return look(np.pad(solid, ((4, 4), (mx, mx))), np.pad(ink, ((4, 4), (mx, mx))))


def shape(kind):
    """lines, dots a line of a kind's pictures in tiles"""
    return {'ninja': (64, 64), 'guard': (64, 64), 'puma': (32, 80), 'bike': (48, 112), 'glider': (48, 112)}.get(kind, (16, 16))


# ---- the tiles made at start-up (startpics.py): look() and front_look() said as steps -----------------------------------------
# bits of a dot while a figure is made: the ink, the solid (the ink and one dot beside it in its byte), a filled gap, an edge dot
INK1, SOLID2, GAP4, EDGE16 = 1, 2, 4, 16                                        # not-address: bits
I_INK, I_BODY, I_NONE, I_LINE = 32, 2, 64, 8                                    # not-address: the values of the second half


def _cells(r, bits, gfx, cells, dx=0, keep=0xFF, more=()):
    """[(code, x, y)] of 8 x 8 cells of the game's graphics (8 bytes a code) as dots of `bits`; more: [(dx, keep)] the same beside"""
    spots = [(gfx + 8 * c, x + d, y, k) for d, k in ((dx, keep), *more) for c, x, y in cells]
    spots.sort(key=lambda q: hashlib.md5(repr(q).encode()).digest())            # any order: in step the list reads like a picture
    a, x, y, k = spots[0]
    r.read(bits, a, 1, 8, x=x, y=y, keep=k, again=spots[1:])


def figure_steps(r, get, kind, codes, cols, rows, gfx):
    """The canvas gets what picture() makes, without paint. -> where the cuts of a picture's tiles begin on it, left"""
    mx = 4 if cols == 1 else 8                                                  # not-address: dots
    h, w = shape(kind)
    if gfx is None:
        entry = {i: e for e, i in FRONT_INKS[kind].items()}
        r.size(w, h)
        classes, at = {}, []
        for i, c in enumerate(codes):
            if c != NONE:
                att = get(FORE_GFX + 17 * c + 16)
                at.append((FORE_GFX + 17 * c, 8 * (i % cols) + 8, 8 * (i // cols) + 4, att))     # not-address: the margin
                classes.setdefault(att, len(classes) + 1)
        at.sort(key=lambda q: hashlib.md5(repr(q).encode()).digest())          # any order: in step the list reads like a picture
        for bits, off in ((2, 0), (1, 1)):                                      # mask bytes, data bytes, in turn
            a, x, y, _k = at[0]
            r.read(bits, a + off, 1, 8, line=2, x=x, y=y, again=[(q + off, u, v, 0xFF) for q, u, v, _k in at[1:]])
        for a, x, y, att in at:
            r.cells(a + 16, 1, 1, {att: 4 * classes[att]}, x=x, y=y)             # not-address: the colour byte
        table = {}
        for att, n in classes.items():
            for m in (0, 1):
                for d in (0, 1):
                    table[4 * n + 2 * m + d] = entry[att & 7] if d else 0 if m else entry.get(att >> 3 & 7, 0)    # not-address: inks
        r.map(table)
        return 0
    if kind == 'flame':                         # its neighbours beside it: a flame is one body
        i, mx, left, w = FLAMES.index(codes[0]), 0, 4, 32                        # not-address: a canvas with room beside
        codes, cols, rows = [FLAMES[max(0, i - 1)], codes[0], FLAMES[min(2, i + 1)]], 3, 1
    else:
        left = 0
    r.size(w, h)
    cells = [(c, left + mx + 8 * (j % cols), 4 + 8 * (j // cols)) for j, c in enumerate(codes) if c != NONE]     # not-address: margin
    _cells(r, INK1 | SOLID2, gfx, cells)
    _cells(r, SOLID2, gfx, cells, -1, 0x7F, more=((1, 0xFE),))                   # beside(): the dot left and right, in the byte
    solid, ink = dots(get, codes, cols, gfx)
    closed = startpics.closed(np_pad(solid | ink, mx))
    seeds = [(x + left, y) for size, (x, y) in closed if size <= SMALL_GAP]      # gaps()
    if seeds:
        r.fill(seeds, SOLID2 | GAP4, 0, GAP4)
    r.near(INK1, INK1, EDGE16)
    r.map({INK1 | SOLID2: I_INK, SOLID2: I_BODY, SOLID2 | EDGE16: I_BODY, GAP4: I_BODY, GAP4 | EDGE16: I_BODY, EDGE16: EDGE16, 0: I_NONE})
    r.near(I_NONE, I_INK | EDGE16 | I_NONE, I_LINE)                              # the drawing's own line, where it is the last dot
    r.map({I_INK: BODY, I_BODY: INSIDE, I_BODY | I_LINE: OUTLINE, EDGE16: OUTLINE, I_NONE: 0})
    if kind == 'flame':
        r.keep(0, 0, 12, h, 0)                                                   # not-address: dots
        r.keep(20, 0, 12, h, 0)                                                  # not-address: dots
        return 8                                                                 # not-address: dots
    return 0


def np_pad(a, mx):
    return _np().pad(a, ((4, 4), (mx, mx)))


def recipe_of(get, cuts):
    """[(kind, codes, columns, rows, graphics, back, first tile, [(row, column)] of its tiles)] -> Recipe"""
    r = startpics.Recipe()
    left = 0
    for kind, codes, cols, rows, gfx, back, first, where in cuts:
        if not where or back:               # turned round: the setup makes those from these (asm planes:)
            continue
        r.mark()
        left = figure_steps(r, get, kind, codes, cols, rows, gfx)
        at = first * 128                                                          # not-address: bytes a tile
        r.dest(LIB_PAGE // 2 + at // RAM, at % RAM)
        r.cut([(16 * x + left, 16 * y) for y, x in where])
    return r


class StartPictures:
    """What z80tonex takes: the recipe, and behind it whatever a paint file changes."""

    def __init__(self, recipe, plain):
        self.recipe, self.plain, self.seconds = recipe, plain, 0.0

    def __deepcopy__(self, _memo):
        return self

    def worked(self, game, made):
        base = self.plain and {**made, **self.plain()}
        if not base or all(bytes(made[b]) == bytes(base[b]) for b in base):
            return self.recipe
        import copy
        r, wrote = copy.deepcopy(self.recipe), {}
        r.whole = True
        maker, page = startpics.layout(r, max({*game, *made}) + 1)
        startpics.run_page(startpics._pages({**game, **base, **maker}), page, wrote)
        for b in sorted(base):
            if bytes(made[b]) != bytes(base[b]):
                startpics.changes(r, b, base[b], made[b], wrote)
        return r


def plane_table(art, make):
    """What the setup makes the tiles' planes from (asm planes:): a flag, each picture one way round with its tiles' places,
    and the dots that count when covered without being body dots. -> bytes"""
    out, own, tile, front = bytearray((int(make),)), bytearray(), 0, None
    for kind, _codes, cols, _rows, gfx, back, first, where in art.cuts:
        if not where:
            continue
        if first != tile:
            raise ValueError('the tiles are not in the order of their pictures')
        out += bytes((int(cols == 1) | 2 * (gfx is None) | 4 * back, len(where))) + bytes(16 * y + x for y, x in where)
        if back:                                # each tile is one of the picture as drawn, the other way round
            across, at = shape(kind)[1] // 16, {q: i for i, q in enumerate(front[1])}
            src = [at[y, across - 1 - x] for y, x in where]
            turned = lambda t: bytes((b << 4 | b >> 4) & 255 for i in range(0, 128, 8) for b in reversed(t[i:i + 8]))     # not-address: a tile
            if any(turned(art.tiles[front[0] + i]) != art.tiles[first + k] for k, i in enumerate(src)) and make:
                raise ValueError('a turned tile the setup cannot make')
            out += bytes(src)
        front = first, where
        for plane in art.planes[first:first + len(where)]:
            hide, body = plane[:54], plane[PLANE_BYTES // 2:PLANE_BYTES // 2 + 54]                  # not-address: 18 x 3 bytes
            if gfx is None and any(hide) or gfx is not None and any(b & ~h for h, b in zip(hide, body)):
                raise ValueError('a plane the setup cannot make')
            for at, (h, b) in enumerate(zip(hide, body)):
                if h & ~b:
                    own += tile.to_bytes(2, 'little') + bytes((at, h & ~b))
            tile += 1
    return bytes(out + bytes(2) + own + b'\xff' * 4)                                             # not-address: the ends


def turned_out(art, banks):
    """The tile banks of `banks` without the tiles of the pictures turned round: the setup makes those."""
    out = {}
    for _kind, _codes, _cols, _rows, _gfx, back, first, where in art.cuts:
        for i in range(first, first + len(where) if back else first):
            b = LIB_PAGE // 2 + i * 128 // RAM                                                      # not-address: bytes a tile
            data = out.setdefault(b, bytearray(banks[b]))
            data[i * 128 % RAM:i * 128 % RAM + 128] = bytes(128)                                    # not-address: as above
    return {b: bytes(d) for b, d in out.items()}


class Art:
    """Every picture both ways round, cut into tiles, with the lists the hook reads. cmap: a painted map (recolour)."""

    def __init__(self, get, lists_at, segments, cmap=None, filled=False):
        np = _np()
        self.tiles, self.at, self.lists, self.boxes, self.list_of, self.pics = [], {}, bytearray(), {}, {}, []
        used, word = set(), lambda v: (v & 0xFFFF).to_bytes(2, 'little')              # not-address: 16 bits
        self.cuts = []
        self.planes = []            # what the hook trims by: each tile's dots that count when covered, and its body's
        for kind, n, addr, cols, rows, codes, gfx in poses(get):
            box = picture(get, kind, codes, cols, gfx, filled)
            roles = box.copy()                  # before any paint
            self.boxes[kind, n] = box
            for (y, b), v in ((k[2:], v) for k, v in (cmap or {}).items() if k[:2] == (kind, n)):
                part = box[y, 8 * b:8 * b + 8]
                part[:] = np.where((np.array(v) > 0) & (part > 0), v, part)
                used.add((kind, n, y, b))
            h, w = shape(kind)
            mx = 4 if cols == 1 else 8          # not-address: dots
            own = np.array([c != NONE for c in codes]).reshape(rows, cols).repeat(8, 0).repeat(8, 1)
            own = np.pad(own, ((4, 4), (mx, mx)))
            counts = counting(roles) & own if gfx is not None else np.zeros_like(own)
            for back in (False, True) if gfx is not None else (False,):
                img = np.pad(box[:, ::-1] if back else box, ((0, h - box.shape[0]), (0, w - box.shape[1])))
                around, hide = (np.pad(a[:, ::-1] if back else a, ((16, 16 + h - a.shape[0]), (16, 16 + w - a.shape[1])))
                                for a in (roles == BODY, counts))
                first, where = len(self.tiles), []
                for ty in range(h // 16):
                    for tx in range(w // 16):
                        q = img[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
                        room = q.any() if gfx is not None else (img > 0)[max(0, 16 * ty - 1):16 * ty + 17, max(0, 16 * tx - 1):16 * tx + 17].any()
                        if room:                # glider, motorbike: a tile for the outline's room too, though they have none
                            where.append((ty, tx))
                            self.tiles.append((q[:, 0::2] << 4 | q[:, 1::2]).tobytes())
                            win = (slice(16 * ty + 15, 16 * ty + 33), slice(16 * tx + 15, 16 * tx + 33))     # one dot more all round
                            ys, xs = hide[win].nonzero()        # -> which of the window's 3 x 4 cells hold counting dots
                            rows_, cols_ = np.searchsorted((5, 13), ys, side='right'), (xs + (3 if cols == 1 else 7)) // 8
                            cells = sum(1 << c for c in set((4 * rows_ + cols_).tolist()))
                            first_, body_ = (np.packbits(a[win], axis=1).tobytes() for a in (hide, around))
                            self.planes.append((first_ + cells.to_bytes(2, 'little')).ljust(PLANE_BYTES // 2, b'\0')
                                               + body_.ljust(PLANE_BYTES // 2, b'\0'))
                self.cuts.append((kind, codes, cols, rows, gfx, back, first, list(where)))
                self.at['%s:%d%s' % (kind, n, 'RL'[back])] = ('at', [(16 * x, 16 * y, first + i) for i, (y, x) in enumerate(where)])
                for r in ('flame', 'flame_yellow') if kind == 'flame' else (kind,):
                    self.list_of[r, n, back] = lists_at + len(self.lists)
                    self.lists += (bytes((rows, cols, 16 * ROWS_OF.index(flame_row(n, r) if kind == 'flame' else r), mx)) + word(segments[cols == 1]) + word(first)
                                   + bytes((len(where),)) + bytes(y << 4 | x for y, x in where))
            if addr is not None:
                self.pics.append((addr, codes, self.list_of[kind, n, False], self.list_of[kind, n, True]))
        left = set(cmap or {}) - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))
        self.first = front_kinds()

    def tables(self):
        """{label: bytes} of the hook's tables."""
        word, out = lambda v: v.to_bytes(2, 'little'), {}
        for key, pre in (('t_glider', self.first[0]), ('t_bike', self.first[1])):
            kind, code, count, cols, _r, _row, at = pre
            place = bytearray(count)
            for i in range(len(at)):
                for j, c in enumerate(self.codes[kind, i]):
                    if c != NONE:
                        place[c - code] = COLS * (j // cols) + j % cols
            out[key + '_at'] = bytes(place)
            out[key] = b''.join(word(self.list_of[kind, i, False]) for i in range(len(at)))
        out['t_flame'] = b''.join(word(self.list_of[r, i, b]) for r in ('flame', 'flame_yellow') for b in (False, True) for i in range(3))
        out['t_thing'] = b''.join(word(self.list_of.get((thing_kind(FIRST_THING + i), i, b), 0)) for b in (False, True) for i in range(THING_CODES))
        by = collections.defaultdict(list)
        for p in self.pics:
            by[p[0]].append(p)
        pics = b''
        for a, looks in by.items():             # two cells whose sum tells the looks of one address apart
            n = len(looks[0][1])
            i, j = next((i, j) for i in range(n) for j in range(i, n) if len({c[i] + c[j] & 255 for _a, c, _l, _m in looks}) == len(looks))
            pics += b''.join(word(a) + bytes((i, j, c[i] + c[j] & 255)) + word(x) + word(y) for _a, c, x, y in looks)
        out['t_pics'] = pics
        return out


def rgb9(c):
    return bytes((c, 1 if c & 3 else 0))



def palette():
    return b''.join(rgb9(c) for k in ROWS_OF for c in (0, *COLOURS_OF[k], *FREE))


class Patch:
    name = 'Saboteur II figures -> hardware sprites (the renderer draws the scenery alone; ready-made pictures)'
    uses_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), filled=False):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.filled = prof or load_profile(), cmap, filled
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        parts = {k: (bytearray.fromhex(h[k]), y[o]) for k, o in (('rom', 'ROM_ORG'), ('code', 'code'), ('setup', 'SETUP_ORG'))}

        def put(at, data):
            for b, org in parts.values():
                if org <= at < org + len(b):
                    b[at - org:at - org + len(data)] = data
                    return
            raise ValueError('no such place in the hooks')
        for k, n in (('v_menu', 'local.menu.clear'), ('v_clear', 'local.screen.clear'), ('v_flash', 'local.flash.clear')):
            put(y[k] + 1, T.expected(n)[1:3])
        put(y['colours'], palette())
        put(y['cost'], bytes(round(t * 8 / LINE_T) for t in COST))
        put(y['rcost'], bytes(n & 255 for n in FETCHES))
        put(y['inks'], bytes(16 * INK_ROWS.get(i, 0) for i in range(8)))
        for k, v in (poke or {}).items():
            put(y[k] if isinstance(k, str) else y[k[0]] + k[1], v)
        self.code, self.stub_extra, self.rom_code = bytes(parts['code'][0]), bytes(parts['setup'][0]), bytes(parts['rom'][0])
        self.setup_patched = self.stub_extra
        expand = bytearray(1024)                    # not-address: 4 x 256: which nibbles of a pair of dots stay
        for v in range(256):
            for k in range(4):
                two = v >> 6 - 2 * k & 3
                expand[256 * k + v] = (0xF0 if two & 2 else 0) | (0x0F if two & 1 else 0)
        self.expand = bytes(expand)
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROOM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, T.expected(n)[:3], b'\xcd' + y[e].to_bytes(2, 'little')) for a, n, e in HOOKS if a not in unhook]
        self.sites += [(S(n), T.expected(n)[:len(new)], new) for n, new in CUTS if n not in unhook]
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, get):
        y = self.syms
        self.art = art = Art(get, y['lists'], (y['s_figure'], y['s_cell']), self.cmap, self.filled)
        art.codes = {(k, n): c for k, n, _a, _c, _r, c, _g in poses(get)}
        page = bytearray(self.code) + art.lists
        tables = art.tables()
        if len(tables['t_pics']) != 9 * y['PICS']:              # not-address: bytes an entry
            raise ValueError('the hook expects %d pictures, here are %d' % (y['PICS'], len(tables['t_pics']) // 9))     # not-address
        for k, data in tables.items():
            page[y[k]:y[k] + len(data)] = data
        if len(page) > y['EXPAND']:
            raise ValueError('the lists do not fit: %d bytes' % len(page))
        page = page.ljust(y['EXPAND'], b'\0') + self.expand
        tiles = b''.join(art.tiles)
        self.pages = {HOOK_PAGE: bytes(page.ljust(PAGE, b'\0')), HOOK_PAGE + 1: bytes(PAGE)}
        if len(tiles) > PAGE * (PLANE_PAGE - LIB_PAGE):
            raise ValueError('too many tiles: %d bytes' % len(tiles))
        for first, data in ((LIB_PAGE, tiles), (PLANE_PAGE, b''.join(art.planes))):
            for i in range((len(data) + RAM - 1) // RAM * 2):
                self.pages[first + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Saboteur II patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Saboteur II dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]
        # the planes are made by the setup from the tiles; a painted build's tiles no longer say which dots are body, so its
        # file holds them
        before = bytes(View.memory)
        painted = bool(self.cmap) and b''.join(self.art.tiles) != b''.join(
            Art(lambda a: before[a], self.syms['lists'], (self.syms['s_figure'], self.syms['s_cell']), filled=self.filled).tiles)
        if not painted:
            for b, data in turned_out(self.art, self.extra_banks).items():
                self.extra_banks[b] = data
            for p in range(PLANE_PAGE, max(self.pages), 2):
                self.extra_banks[p // 2] = bytes(RAM)
        self.stub_extra = self.setup_patched + plane_table(self.art, not painted)
        if not self.filled:             # the tiles are made at start-up from the player's own copy; paint goes behind the recipe
            before = bytes(View.memory)
            get = lambda a: before[a]                                             # noqa: E731
            plain = self.cmap and (lambda: self.unpainted(get))
            self.start_pictures = StartPictures(recipe_of(get, self.art.cuts), plain)

    def unpainted(self, get):
        """{bank: bytes} of the tile banks without the colour map"""
        y = self.syms
        tiles = b''.join(Art(get, y['lists'], (y['s_figure'], y['s_cell'])).tiles)
        tiles = tiles.ljust(TILE_BANKS * RAM, b'\0')
        return {b: tiles[i * RAM:(i + 1) * RAM] for i, b in enumerate(RECOLOUR['roles']['banks'])}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/saboteur_ii_colours.json'      # a painted colour map; none yet: the colours above
TILE_BANKS, TILES = 5, 609                              # not-address: banks of tiles from LIB_PAGE on; tiles in them
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(LIB_PAGE // 2 + i for i in range(TILE_BANKS)), count=TILES, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box as drawn (its margin included); eight values 1-15, 0 = the default; '
                    'the picture the other way round follows'}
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
    """The colour map's keys and the game bytes they follow: the pictures' cells and their graphics."""
    d = hashlib.md5()
    for _k, _n, _a, _c, _r, codes, gfx in poses(peek):
        at, size = (FORE_GFX, 17) if gfx is None else (gfx, 8)          # not-address: bytes a cell
        d.update(bytes(codes) + bytes(peek(at + size * c + i) for c in codes if c != NONE for i in range(size)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'saboteur_ii-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Saboteur II sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the tiles made again; anything else is refused."""
    from .recolour import splice
    from .recolour import banks
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    new = {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}
    plain = _build_of(nex)
    painted = any(new[b] != plain.pages[2 * b] + plain.pages[2 * b + 1] for b in new)
    if not painted:                                                             # as apply(): the setup makes the turned tiles
        new.update(turned_out(p.art, new))
    for i in range(PLANE_PAGE, max(p.pages), 2):                                # as apply(): a painted file holds its planes
        new[i // 2] = p.pages[i] + p.pages[i + 1] if painted else bytes(RAM)
    stub = bytearray(banks(nex)[10])                                            # not-address: z80tonex.STUB_BANK
    stub[0x1000 + len(p.setup_patched)] = int(not painted)                      # not-address: the setup's flag, behind its code
    new[10] = bytes(stub)                                                       # not-address: as above
    out, changed = splice(nex, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their tiles (figpaint): KIND:numberR as drawn, KIND:numberL turned round."""
    return _build_of(nex).art.at


def planes_differ(path, z80, patch):
    """Boot the sprite build through its real stub and setup: tiles and planes in memory at the start against the engine's own."""
    from . import nextboot, z80tonex as zt
    st = nextboot.boot(path, zt.Z80Snapshot(str(z80)).pc, sysrom=nextboot.system_rom3()[0])
    return [('a page of tiles or planes is not the engine\'s', p) for p in range(LIB_PAGE, max(patch.pages) + 1)
            if [int(v) for v in st['pages'].get(p, ())] != list(patch.pages[p])]


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch applied)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, patch = True, colour_map(), None
    for label, tail, patch in (('Plain', '', None), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        if patch is not None:
            bad += planes_differ(path, z80, patch)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
    return good, patch


# ---- the verifier: what the screen must show, from the game's own stamps and maps ----------------------------------------------

FAST = 6.5                      # 28 MHz over 3.5 with the memory's waits, the slower core's
STACK_MAX = 80                  # not-address: bytes below the game's SP nothing lives in
AREA = (slice(0, 8 * ROWS), slice(0, 8 * COLS))         # lines and dots of the play area on the screen
SCRATCH = frozenset(S('local.cell.hand') + i for i in range(9))                 # the renderer's cell in hand
SYSVARS = slice(hwaddr.ATTR + 0x400, hwaddr.ATTR + 0x4B6)       # not-address: what the ROM's interrupt routine writes
FRAMES = hwaddr.ATTR + 0x478    # not-address: the ROM's count of interrupts
OFF = 96                        # not-address: dots of room round the play area for pictures over its edge


def back_flag(v, k):
    return bool(v[FLAGS[k]])


def front_codes(v):
    """-> (kind entry, dots mask of its cells in the foreground map, look) or None. The motorbike in its eight rooms; the glider
    wherever its cells stand in its two top rows, each at its own column of the picture: it flies on from the first room."""
    room = int(v[S('local.this_room')]) | int(v[S('local.this_room') + 1]) << 8
    glider, bike = front_kinds()
    k = bike if 0 <= room - S('local.room.bikes') < 8 else glider                   # not-address: eight rooms
    m = v[FORE:FORE + CELLS].astype(int)
    row = k[5]
    here = (m >= k[1]) & (m < k[1] + k[2])
    here[:COLS * row] = here[COLS * (row + 5):] = False
    if k is glider:
        a = k[6][0]
        place = {int(v[a + j]): j % k[3] for j in range(k[3] * k[4])}                  # code -> column in the picture
        def fits(i):
            c = int(m[COLS * row + i])
            return here[COLS * row + i] and -10 <= i - COLS * _picture_row(v, a, k[3], c) - place[c] <= 31      # not-address: columns
        if not any(fits(i) for i in range(2 * COLS)):
            return None
    return (k, here) if here.any() else None


def _picture_row(v, a, cols, code):
    return next(j // cols for j in range(4 * cols) if int(v[a + j]) == code)      # not-address: rows of the glider


def lets_through(v, front=None):
    """Dots of the play area at which neither the foreground nor a cell that hides figures stands before them."""
    np = _np()
    o = np.ones((8 * ROWS, 8 * COLS), bool)
    fore, back = v[FORE:FORE + CELLS].tolist(), v[BACK:BACK + CELLS].tolist()
    for i in range(CELLS):
        c = NONE if front is not None and front[i] else fore[i]
        if c == NONE and back[i] < HIDES:
            continue
        y, x = 8 * (i // COLS), 8 * (i % COLS)
        if back[i] >= HIDES or c >= SOLID:
            o[y:y + 8, x:x + 8] = False
        else:
            b = v[FORE_GFX + 17 * c:][:16]
            o[y:y + 8, x:x + 8] = np.unpackbits((b[::2] & ~b[1::2])[:, None], axis=1).astype(bool)
    return o


def maps_laid(v, front):
    """The raw layers of the maps, back to front: [(solid, ink)]; and each foreground cell of glider or motorbike the same way"""
    np = _np()
    raw = []
    for k, (mp, gfx) in enumerate(zip(MAPS, (GUARD_GFX, GUARD_GFX, GIRL_GFX))):
        solid, ink = np.zeros((8 * ROWS, 8 * COLS), bool), np.zeros((8 * ROWS, 8 * COLS), bool)
        for i in (v[mp:mp + CELLS] != NONE).nonzero()[0].tolist():
            y, x = 8 * (i // COLS), 8 * (i % COLS)
            solid[y:y + 8, x:x + 8], ink[y:y + 8, x:x + 8] = dots(lambda a: int(v[a]), [int(v[mp + i])], 1, gfx, back_flag(v, k))
        raw.append((solid, ink))
    solid, ink = np.zeros((8 * ROWS, 8 * COLS), bool), np.zeros((8 * ROWS, 8 * COLS), bool)
    for i in front.nonzero()[0].tolist() if front is not None else ():
        b, y, x = v[FORE_GFX + 17 * int(v[FORE + i]):][:16], 8 * (i // COLS), 8 * (i % COLS)
        ink[y:y + 8, x:x + 8] = np.unpackbits(b[1::2, None], axis=1)
        solid[y:y + 8, x:x + 8] = np.unpackbits(~b[::2, None] | b[1::2, None], axis=1)
    return raw, (solid, ink)


_LOOKS = {}


def _look(v, kind, codes, cols, gfx, back):
    key = (kind, tuple(codes), cols, back)
    if key not in _LOOKS:
        box = picture(lambda a: int(v[a]), kind, codes, cols, gfx)
        _LOOKS[key] = box[:, ::-1] if back else box
    return _LOOKS[key]


def guard_maps(v, stamps):
    """Both guards' maps as the game's own two loops fill them from the pass's stamps, flame before stamp: a later one's cells, empty
    ones too, take the place of an earlier one's. -> [two maps]"""
    np = _np()
    out, back = [np.full(CELLS, NONE, np.uint8) for _ in range(2)], v[BACK:BACK + CELLS]
    for k, codes, cols, col, row, turned, fire in stamps:
        for at, code, _i in flame_cells(back, fire, col, turned):
            out[0][at] = code
        for i, c in enumerate(codes):
            x, y = col + (cols - 1 - i % cols if turned else i % cols), row + i // cols
            if 0 <= x < COLS and 0 <= y < ROWS and back[COLS * y + x] < HIDES:
                out[k][COLS * y + x] = c
    return out


def flame_cells(back, fire, col, turned):
    """[(cell, code, number in FLAMES)] of a guard's flame: ten from its place, by the game's count of columns, up to one that hides."""
    out, count = [], col - 1
    for i in range(10) if fire is not None else ():         # not-address: cells of a flame
        if 0 <= count < 25:                                 # not-address: the game's bound
            if back[fire] >= HIDES:
                break
            n = 0 if i == 0 else 2 if i == 9 else 1
            out.append((fire, FLAMES[n], n))
        fire, count = (fire - 1, count - 1) if turned else (fire + 1, count + 1)
    return out


def shared(stamps):
    """Two figures' cells in one map: there the original spoils one of them (one turned flag a map, and empty cells wipe)."""
    owners = [{i for i, s in enumerate(stamps) if s[0] == k or not k and s[6] is not None} for k in (0, 1)]
    return any(len(o) > 1 for o in owners)


def wanted(v, stamps, trimmed=None):
    """The figures of a pass: stamps = [(map, codes, columns, column, row, turned, place of its flame or None)], guards and pumas as the
    game stamped them, in its order: each one whole, turned as its own stamp says, a later one in front. Where each map has one
    owner that is what the original shows; `shared` tells the other passes.
    -> (sprite layer: 16 x palette row + entry, [(row name, dots)], what lets figures through, cells no figure explains, front cells)"""
    np = _np()
    fr = front_codes(v)
    front = fr[1] if fr else None
    through = lets_through(v)                   # the glider's and motorbike's own cells cut the figures too
    scenery = lets_through(v, front)            # ... but only the scenery trims outline and inside (the rider sits in the bike's cells)
    img, seen = np.zeros((8 * ROWS, 8 * COLS), np.uint8), []
    left = v[MAPS[2]:MAPS[2] + CELLS].copy()
    back = v[BACK:BACK + CELLS]
    unknown = sum(int((v[MAPS[k]:MAPS[k] + CELLS] != m).sum()) for k, m in enumerate(guard_maps(v, stamps)))

    def lay(name, box, col, row, mx, cut, codes, cols, turned):
        big, counts = (np.zeros((8 * ROWS + 2 * OFF, 8 * COLS + 2 * OFF), t) for t in (np.uint8, bool))
        y, x = 8 * row - 4 + OFF, 8 * col - mx + OFF
        big[y:y + box.shape[0], x:x + box.shape[1]] = box
        own = np.array([c != NONE for c in codes]).reshape(-1, cols)        # no body dot lies outside the figure's cells
        own = np.pad((own[:, ::-1] if turned else own).repeat(8, 0).repeat(8, 1), ((4, 4), (mx, mx)))
        if name not in ('glider', 'bike'):      # the original's own dots: nothing filled, no outline, nothing to trim
            counts[y:y + box.shape[0], x:x + box.shape[1]] = counting(box) & own
        open_ = np.ones(big.shape, bool)
        open_[OFF:-OFF, OFF:-OFF] = scenery
        r = np.where(cut, seen_of(big, counts, open_)[OFF:-OFF, OFF:-OFF], 0)
        if trimmed is not None:                 # for measuring: the dots the rule takes away
            trimmed.append(int((np.where(cut, big[OFF:-OFF, OFF:-OFF], 0) != r).sum()))
        img[r > 0] = 16 * ROWS_OF.index(name) + r[r > 0]
        seen.append((name, r > 0))

    def one(st, kind, name, gfx, there):
        """there(cell): one of its cells shows there; without any not a dot of it, no outline either"""
        codes, cols, col, row, turned = st
        some = False
        for i, c in enumerate(codes):
            x, y = col + (cols - 1 - i % cols if turned else i % cols), row + i // cols
            some = some or c != NONE and 0 <= x < COLS and 0 <= y < ROWS and there(COLS * y + x)
        if some:
            lay(name, _look(v, kind, codes, cols, gfx, turned), col, row, 8, through, codes, cols, turned)
    lit = 'flame_yellow' if v[S('local.flash.colour')] & 4 == 0 else 'flame'         # the renderer turns the colour before it draws
    for k in (0, 1):
        for s in stamps:
            if s[0] == k:
                kind = 'puma' if s[2] == 8 else 'guard'                              # not-address: columns
                one(s[1:6], kind, kind, GUARD_GFX, lambda at: back[at] < HIDES)
            for at, code, n in flame_cells(back, s[6], s[3], s[5]) if k == 0 else ():
                lay(flame_row(n, lit), _look(v, 'flame', [code], 1, GUARD_GFX, s[5]), at % COLS, at // COLS, 4, through, [code], 1, s[5])
    signed = lambda b: b - 256 if b > 127 else b            # noqa: E731
    a = int(v[GIRL]) | int(v[GIRL + 1]) << 8
    codes, turned = v[a:a + 42].tolist(), back_flag(v, 2)
    girl = (codes, 6, signed(int(v[COLUMN])), signed(int(v[COLUMN + 1])), turned)
    things = []
    for i in range(6):                          # not-address: things at a time
        t = v[THINGS + 7 * i:][:7].astype(int)
        at = t[3] | t[4] << 8
        if t[0] and at < CELLS and v[MAPS[2] + at] == t[0] ^ 1:
            things.append((int(t[0] ^ 1), int(at)))
            left[at] = NONE
    one(girl, 'ninja', ROWS_OF[INK_ROWS.get(int(v[INK]) & 7, 0)], GIRL_GFX, lambda at: v[MAPS[2] + at] != NONE)
    for i, c in enumerate(codes):               # her own cells are explained
        x, y = girl[2] + (5 - i % 6 if turned else i % 6), girl[3] + i // 6                # not-address: her picture's columns
        if c != NONE and 0 <= x < COLS and 0 <= y < ROWS and back[COLS * y + x] < HIDES and left[COLS * y + x] == c:
            left[COLS * y + x] = NONE
    for c, at in things:
        k = thing_kind(c)
        lay(k, _look(v, k, [c], 1, GIRL_GFX, turned), at % COLS, at // COLS, 4, through, [c], 1, turned)
    if fr:
        kind, _f, _n, cols, rows, row, at = fr[0]
        there = front.nonzero()[0].tolist()
        for a in at:                            # the look that has each of the codes there
            codes = v[a:a + cols * rows].astype(int).tolist()
            if all(int(v[FORE + i]) in codes for i in there):
                break
        col = there[0] % COLS - codes.index(int(v[FORE + there[0]])) % cols
        lay(kind, _look(v, kind, codes, cols, None, False), col, row, 8, lets_through(v, front), codes, cols, False)
    return img, seen, through, unknown + int((left != NONE).sum()), front


def shown(nx):
    """The machine's sprite layer over the play area, the same way."""
    np = _np()
    img = np.zeros((288, 528), np.uint8)
    if nx.nr.get(0x15, 0) & 1:                  # not-address: NextReg number
        for a in nx.attrs:
            if not a[3] & 0x80:
                continue
            p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
            raw = np.frombuffer(bytes(nx.pattern[p * 128:p * 128 + 128]), np.uint8).reshape(16, 8)
            d = np.stack([raw >> 4, raw & 15], 2).reshape(16, 16)
            x, y = a[0] | (a[2] & 1) << 8, a[1]
            box = img[y:y + 16, x:x + 16]
            box[d > 0] = (a[2] & 0xF0) + d[d > 0]
    return img[32:32 + 8 * ROWS, 32:32 + 8 * COLS]


def area_rows():
    np = _np()
    line = np.arange(8 * ROWS)
    return hwaddr.SCREEN + ((line & 0xC0) << 5) + ((line & 7) << 8) + ((line & 0x38) << 2)          # not-address: the screen's own order


def picture_of(v):
    """The play area's dots as they stand in the screen memory."""
    np = _np()
    return np.unpackbits(np.stack([v[a:a + COLS] for a in area_rows()]), axis=1).astype(bool)


def colours_of(v):
    return v[hwaddr.ATTR:hwaddr.ATTR + CELLS].reshape(ROWS, COLS)


def _screen_bytes():
    np = _np()
    o = np.zeros(0x10000, bool)                 # not-address: 64K
    for a in area_rows():
        o[a:a + COLS] = True
    o[hwaddr.ATTR:hwaddr.ATTR + CELLS] = True
    return o


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.halves = {0: 0xFF, 1: 0xFF}, None
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the library or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.halves is None:
                self.halves = self.shown_halves() if self.nr.get(0x15, 0) & 1 else ()       # not-address: NextReg number
            if self.pidx >> 7 in self.halves:
                self.c['upload into a shown pattern!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def _attr(self, n, k, v):
        self.halves = self._shown = None
        self.attrs[n][k] = v


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)



class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0, every=1):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.rom_p, self.every = patch, rom, rom[:PAGE] + patch.page, every
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.collect, self.frame = [], collect, 0
        self.stamps, self.fire, self.screen = [], None, None
        self.away, self.busy, self.ints = 0, False, 0
        self.seen = spritecheck.Passes()
        self.on_screen = _screen_bytes()

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, sim):
        """A figure on show must stand where the original's screen still shows it."""
        self.frame += 1
        if self.screen is None or self.busy or self.frame % 4:
            return
        np = _np()
        cells, was = self.screen
        now = picture_of(np.frombuffer(bytes(sim.memory[0:0x10000]), np.uint8))                # not-address: 64K
        self.c['looks at the original\'s screen'] += 1
        gone = (now[cells] != was[cells]).mean() > 0.25 if cells.any() else False
        self.away = self.away + 1 if gone else 0
        if self.away == 3:
            self.fail('a figure stands where the original no longer shows it')

    def on_pc(self, pc, sim):
        if pc in (PASS + 3, ROOM + 3):
            self.busy = False
            return
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K
        self.busy = pc in (PASS, ROOM)

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it. self.ints: an interrupt every so many of the hook's
        instructions."""
        sim, nx, y = self.sim, self.nx, self.patch.syms
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, due, inside, served = pc, R[12], self.ints, 0, 0
        self.waited, self.taken = None, 0
        for _ in range(3000000):                # not-address: instruction budget
            p = r[24]
            if p == stop and r[12] >= R[12]:
                self.depth = R[12] - low
                self.c['interrupts inside the hook'] += inside
                if (m[FRAMES] - mem[FRAMES] - inside) & 255:
                    return 'the ROM did not get every interrupt'
                return None
            if p == RENDER:                     # the renderer itself: plain Z80 code at the game's own clock
                back = m[r[12]] | m[r[12] + 1] << 8
                if nx.nr.get(7, 0) & 3 != self.speed or nx.slots != {0: 0xFF, 1: 0xFF}:
                    return 'the renderer does not run as the game runs it'
                if pc == ROOM and nx.nr.get(0x15, 0) & 1:          # not-address: NextReg number
                    return 'figures stay on show while a new room is drawn'
                m2, r2 = quick_run(m, r, RENDER, back)
                m[:], r[:] = m2, r2
                continue
            if r[12] > served:
                served = 0
            if self.ints and r[26] and not served:          # not-address: interrupts on, and the last one's routine is through
                due -= 1
                if due <= 0:
                    due, inside = self.ints, inside + 1
                    r[12] -= 2
                    m[r[12]], m[r[12] + 1], served = p & 255, p >> 8, r[12]
                    self.taken += self.rom_fetches(m, r) + 1
                    r[RR] = r[RR] & 128 | r[RR] + 1 & 127       # not-address: the interrupt's own fetch
                    r[24], r[26] = 0x38, 0      # not-address: the interrupt's place in the ROM or in the page that stands there
                    continue
            if p == y['flip'] and self.waited is None:
                self.waited = nx.line()
            ops[m[p]]()
            low = min(low, r[12])
        return 'the patched code did not come back'

    def rom_fetches(self, m, r):
        """What the ROM's interrupt routine adds to R by itself, from this state."""
        m2 = bytearray(m)
        m2[:PAGE], q = self.rom[:PAGE], list(r)
        _word(m2, q[12], RENDER)                # back to a place the ROM does not have itself
        q[24] = 0x38                            # not-address: the interrupt's place in the ROM
        return quick_run(m2, q, 0x38, RENDER)[1][RR] - q[RR] & 127          # not-address: the interrupt's place in the ROM

    def keep(self, R, mem):
        """What the game is about to stamp."""
        a, n, cols, col = R[4] << 8 | R[5], R[2], R[3], R[0] - 256 if R[0] > 127 else R[0]
        ix = R[8] << 8 | R[9]
        row = mem[ix + 9] & 127
        self.stamps.append((mem[ix + 9] >> 7, list(mem[a:a + n * cols]), cols, col, row, mem[FLAGS[2]] != 0, self.fire))
        self.fire = None

    def step(self, pc, R, mem, speed=None):
        np = _np()
        c, nx = self.c, self.nx
        name = NAMES[pc]
        c[name] += 1
        draws = pc in (PASS, ROOM)
        if pc == STAMP:
            self.keep(R, mem)
        elif pc == FLAME:
            self.fire = (R[6] << 8 | R[7]) - MAPS[0]
        if self.collect and len(self.states) < self.collect and pc == PASS and c[name] % 7 == 1:        # not-address: one in seven
            self.states.append((list(R), mem))
        if self.every > 1 and c[name] > 40 and pc == PASS and c[name] % self.every:                     # not-address: after the first 40
            c['not checked (sampled)'] += 1
            self.screen, self.stamps = None, []
            nx.hook[self.patch.syms['v_recs']] = 0                      # the hook of this pass did not run: neither do its stamps stay
            return
        self.speed = nx.nr[7] & 3 if speed is None else speed
        nx.nr[7] = self.speed
        stop = pc + 3
        n0 = nx.now()
        nx.real, nx.t_last = n0, R[25]
        try:
            err = self.patched(pc, R, mem, stop)
        except Exception as e:                  # a model failure is a failure of the case
            err = 'the patched code raised: %s %s' % (type(e).__name__, str(e)[:80])
        if err:
            self.fail(err.split(':')[0], (name, err))
            self.sim.memory[:RAM] = self.rom_p
            nx.slots = {0: 0xFF, 1: 0xFF}
            return
        took = nx.now() - n0
        ro_mem, ro = quick_run(mem, R, pc, stop)
        rp, pm = list(self.sim.registers), np.frombuffer(bytes(self.sim.memory), np.uint8)
        om = np.frombuffer(bytes(ro_mem), np.uint8)
        t = ro[25] - R[25]
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('memory slots not put back', (name, str(nx.slots)))
        if nx.nr[7] & 3 != self.speed:
            self.fail('speed not restored', (name, nx.nr[7] & 3, self.speed))
        if self.depth > STACK_MAX:
            self.fail('stack deeper than allowed', (name, self.depth))
        # behind the renderer A holds the colour of the last cell when it was drawn; the game loads A anew at both places
        last = draws and mem[MARKS + CELLS - 1]
        ro[RR] = ro[RR] & 128 | ro[RR] + self.taken & 127        # not-address: and what the interrupts in the hook fetch in the original too
        diff = [i for i in CMP if ro[i] != rp[i] and not (last and i < 2)]
        if diff:
            self.fail('registers differ', (name, tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        d = om != pm
        d[:RAM] = False
        for a, _old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[ro[12] - STACK_MAX:ro[12]] = False
        d[list(SCRATCH)] = False
        if self.ints:
            d[SYSVARS] = False
        if draws and took < t / (1 << self.speed) - 12 * LINE_T:                 # not-address: a thrown thing's cell may be counted twice
            self.fail('quicker than the original', (name, int(took), t, self.speed))
        c['T original'] += t
        c['T build'] += took
        for k in [k for k in nx.c if k.endswith('!')]:
            self.fail(k[:-1], (name, nx.c.pop(k)))
        if draws:
            empty = bytearray(mem)
            for a in MAPS:
                empty[a:a + CELLS] = bytes((NONE,)) * CELLS
            v = np.frombuffer(bytes(mem), np.uint8)
            fr = front_codes(v)
            for i in fr[1].nonzero()[0].tolist() if fr else ():
                empty[FORE + i] = NONE
            bare = np.frombuffer(bytes(quick_run(empty, R, pc, stop)[0]), np.uint8)
            if ((bare != pm) & self.on_screen).any():
                self.fail('the play area is not the bare scenery', (int(((bare != pm) & self.on_screen).sum()),))
            d &= ~self.on_screen
        if d.any():
            q = np.nonzero(d)[0]
            self.fail('memory differs', (name, len(q), ['%04X' % a for a in q[:6]]))
        if pc in (STAMP, FLAME):
            return
        have = shown(nx)
        if not draws:
            self.screen, self.stamps = None, []
            if have.any():
                self.fail('figures left on show behind a cleared screen', (name,))
            return
        want, seen, through, open_, front = wanted(v, self.stamps)
        if shared(self.stamps):                 # judged by the game's own records alone, both figures whole
            c['passes with two figures in one map'] += 1
        elif any(back_flag(v, s[0]) != s[5] for s in self.stamps):
            self.fail('a guard is not turned as his map says')
        stamps, self.stamps = self.stamps, []
        c['sprite dots compared'] += int((want > 0).sum())
        c['most sprites'] = max(c['most sprites'], sum(1 for a in nx.attrs if a[3] & 0x80))
        if (have != want).any():
            y, x = (int(a[0]) for a in np.nonzero(have != want))
            self.fail('the sprite layer is not the game\'s figures', (name, int((have != want).sum()), 'first', x, y, int(have[y, x]), int(want[y, x])))
        if open_:
            self.fail('a figure for a pass without its sprite', ('cells of a map no picture explains', open_))
        on, full = ['cells no picture explains'] if open_ else [], []       # the original's figures on show, those with a sprite
        for i, (kind, r) in enumerate(seen):
            c['kind ' + kind] += 1
            row = ROWS_OF.index(kind)
            if (want[r] >> 4 == row).any():
                on.append('%d %s' % (i, kind))
                if (have[r] >> 4 == row).any():
                    full.append(on[-1])
                else:
                    self.fail('a figure for a pass without its sprite', (kind,))
        self.seen.add(self.frame, on, full)
        if front is not None:                   # glider and motorbike: not a dot the original does not show in that colour
            drawn = (v[MARKS:MARKS + CELLS] != 0) & front                                   # this pass's cells of it
            drawn = drawn.reshape(ROWS, COLS).repeat(8, 0).repeat(8, 1)
            attr = om[hwaddr.ATTR:hwaddr.ATTR + CELLS].reshape(ROWS, COLS).repeat(8, 0).repeat(8, 1)
            ink = np.where(picture_of(om), attr & 7, attr >> 3 & 7)
            for kind, inks in FRONT_INKS.items():
                mine = (have > 0) & (have >> 4 == ROWS_OF.index(kind))
                want_ink = np.full(16, 8, np.uint8)
                for entry, i in inks.items():
                    want_ink[entry] = i
                bad = mine & drawn & (want_ink[have & 15] != ink)
                if bad.any():
                    self.fail('the glider or motorbike has a dot of its own', (kind, int(bad.sum())))
        # the figures laid on the bare scenery are the original's own screen
        cells = (v[MARKS:MARKS + CELLS] != 0).reshape(ROWS, COLS).repeat(8, 0).repeat(8, 1)
        base, orig = picture_of(bare), picture_of(om)
        laid, cover = base.copy(), np.zeros_like(base)
        raw, (fs, fi) = maps_laid(v, front)
        for solid, ink in raw:
            z = solid & through
            laid[z], cover = ink[z], cover | z
        laid[fs], cover = fi[fs], cover | fs
        if ((laid != orig) & cells).any():
            self.fail('the original\'s picture is not the model\'s', (int(((laid != orig) & cells).sum()),))
        self.screen = (cover & cells, orig) if cover.any() else None
        self.away = 0
        cell = lambda a: a.reshape(ROWS, 8, COLS, 8).any((1, 3))         # noqa: E731
        fig = cell(cover & cells)
        co, cp, cb = colours_of(om), colours_of(pm), colours_of(bare)
        c['visible cells checked'] += int(fig.sum())
        c['visible cells with a figure'] += int((((cp != cb) | cell(picture_of(pm) != base)) & fig).sum())
        c['visible cells with a figure, original'] += int((((co != cb) | cell(orig != base)) & fig).sum())
        if self.waited is not None and 0 <= self.waited < 144:                   # not-address: the play area's lines
            c['changes with the beam in the play area'] += 1
        if t:
            c['slowest pass, per mille'] = max(c['slowest pass, per mille'], int(1000 * took * (1 << self.speed) / t))
            c['fastest pass, per mille (below)'] = max(c['fastest pass, per mille (below)'], 1000 - int(1000 * took * (1 << self.speed) / t))

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


PCS = tuple(NAMES) + (PASS + 3, ROOM + 3)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1, seen=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, every=every)
    chk.seen = chk.seen if seen is None else seen

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's), waits included."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def _word(m, a, v):
    m[a:a + 2] = (v & 0xFFFF).to_bytes(2, 'little')         # not-address: 16 bits


def _call(m, R, addr, **regs):
    """The game's own routine from this state: m and R changed as it leaves them."""
    R = list(R)
    names = 'a f b c d e h l ixh ixl'.split()
    for k, v in regs.items():
        R[names.index(k)] = v
    back = PASS
    R[12] -= 2
    _word(m, R[12], back)
    m2, r2 = quick_run(m, R, addr, back)
    m[:] = bytes(m2)
    return r2


def _empty(mem):
    m = bytearray(mem)
    for a in MAPS:
        m[a:a + CELLS] = bytes((NONE,)) * CELLS
    for i in range(6):                          # not-address: things at a time
        m[THINGS + 7 * i] = 0
    m[MARKS:MARKS + CELLS] = b'\1' * CELLS
    m[INK] = 0
    return m


def unit_tests(patch, states, enough=None):
    """Every picture both ways round and over every edge, all kinds at once, behind the foreground and hidden cells, interrupts inside
    the hook, new rooms and cleared screens, entered at each speed and from any line. -> Counter; failures end in '!'."""
    chk = Checker(patch)
    chk.nx.nr[0x15] = 1                         # not-address: NextReg number: sprites of some earlier screen
    UNIT_EX.clear()
    beast = S('local.guards')                   # the first guard's record: used up by the cases

    class Enough(Exception):
        pass

    def go(pc, R, m, n, stamps=()):
        R = list(R)
        R[26] = 1                               # not-address: interrupts on, as the game runs
        chk.nx.real += 97 * LINE_T * n          # not-address: another line of the beam each time
        chk.ints = (0, 1733, 0, 977)[n % 4] if pc == PASS else 0                 # not-address: instructions between two interrupts
        chk.step(pc, R, bytes(m), n // 2 % 4)
        chk.nx.nr[7] = 0
        UNIT_EX.update(chk.ex)
        if enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough:
            raise Enough

    def guard(m, R, addr, cols, rows, col, row, flag, second, n):
        """as the game does it: its record, its place, the stamp; -> the memory behind the stamp"""
        place = COLS * row + col
        m[beast + 1], m[beast + 9] = col & 255, row & 127 | (128 if second else 0)
        _word(m, beast + 3, place)
        for a in (S('local.stamp.place1'), S('local.stamp.place2')):
            _word(m, a, beast + 3)
        m[FLAGS[2]] = m[FLAGS[1 if second else 0]] = flag
        keep = bytes(m[S('local.stamp.sizes'):S('local.stamp.sizes') + 100])         # not-address: operands of the turned stamp
        if cols == 8:                           # not-address: a puma's
            _call(m, R, S('local.puma.size'))
        q = list(R)
        at = (MAPS[1 if second else 0] + place) & 0xFFFF                         # not-address: 16 bits
        q[0], q[2], q[3], q[4], q[5], q[6], q[7] = col & 255, rows, cols, addr >> 8, addr & 255, at >> 8, at & 255
        q[8], q[9], q[20] = beast >> 8, beast & 255, row & 127
        go(STAMP, q, m, n)
        q[12] -= 2
        _word(m, q[12], PASS)
        m2, _r = quick_run(m, q, S('local.stamp.entry'), PASS)
        m[:] = bytes(m2)
        m[S('local.stamp.sizes'):S('local.stamp.sizes') + 100] = keep            # not-address

    def girl(m, R, addr, col, row, flag):
        _word(m, GIRL, addr)
        m[COLUMN], m[COLUMN + 1], m[FLAGS[2]] = col & 255, row & 255, flag
        _word(m, PLACE, COLS * row + col)
        for a in (S('local.stamp.place1'), S('local.stamp.place2')):
            _word(m, a, PLACE)
        _call(m, R, S('local.player.stamp'))

    def thing(m, i, code, place):
        t = THINGS + 7 * i
        m[t], m[MAPS[2] + place] = code ^ 1, code
        _word(m, t + 3, place)

    def fire(m, R, col, row, flag, n):
        """the flame of a guard at that column and row, as the game's own loop lays it; his stamp must follow"""
        at = COLS * (row + 3) + col + (-1 if flag else 6)               # not-address: his hand's place in his picture
        m[FLAGS[2]] = flag
        q = list(R)
        q[6], q[7] = MAPS[0] + at >> 8, MAPS[0] + at & 255
        go(FLAME, q, m, n)
        for cell, code, _n in flame_cells(m[BACK:BACK + CELLS], at, col, flag):
            m[MAPS[0] + cell] = code
    try:
        for si, (R, mem) in enumerate(states):
            get = lambda a: mem[a]              # noqa: E731,B023
            n = 0
            open_ = _empty(mem)                 # no cell hides, nothing in front
            open_[BACK:BACK + CELLS] = bytes((2,)) * CELLS
            open_[FORE:FORE + CELLS] = bytes((NONE,)) * CELLS
            every = poses(get)
            for kind, num, addr, cols, rows, codes, gfx in every if si == 0 else every[::5]:
                if gfx is None:
                    continue
                spots = ((-3, 3), (29, 9), (12, -4), (9, 14)) if num % 4 == 0 and cols > 1 else ((7 + num % 5, 2 + num % 7),)
                for flag in (0, 1):
                    for col, row in spots:
                        m = bytearray(open_ if n % 3 else _empty(mem))
                        _word(m, GIRL, S('local.pics.rolls') + GIRL_PICS[5])
                        m[COLUMN + 1] = 40      # not-address: she is below the map
                        m[FLAGS[2]] = flag
                        if n % 4 == 1:          # the foreground before it, and cells that hide figures
                            for i in range(0, CELLS, 3):
                                m[FORE + i] = (3 + i % 40) if i % 7 else 240             # not-address: cell codes the game has
                            for i in range(0, CELLS, 11):
                                m[BACK + i] = 210                                        # not-address: a cell code that hides
                        if kind == 'ninja':
                            m[addr:addr + 42] = bytes(codes)
                            girl(m, R, addr, col, row, flag)
                            if n % 9 == 4:
                                m[INK] = (2, 3, 5, 6, 7)[n // 9 % 5]
                        elif kind in ('guard', 'puma'):
                            guard(m, R, addr, cols, rows, col, row, flag, n % 2, n)
                        elif kind == 'flame':
                            at = (14 + 6 * num - 27 * (num == 2) * flag, 5 + num, flag)      # not-address: in the middle and at both sides
                            fire(m, R, *at, n)
                            guard(m, R, S('local.pics.guards') - 177, 6, 7, *at, n // 2 % 2, n)       # not-address: the one who fires
                        else:
                            thing(m, num % 6, codes[0], COLS * row + col)
                        go(PASS, R, m, n)
                        if n % 7 == 0:
                            go((ROOM, MENU, CLEAR, FLASH)[n // 7 % 4], R, _empty(m), n)
                        n += 1
            m = bytearray(open_)                # everything at once, one over the other
            pick = {k: next(p for p in every if p[0] == k and p[1] == 1) for k in ('ninja', 'puma', 'guard')}
            guard(m, R, pick['puma'][2], 8, 3, 10, 9, 1, 1, 0)
            fire(m, R, 6, 5, 0, 0)
            guard(m, R, pick['guard'][2], 6, 7, 6, 5, 0, 0, 0)
            m[pick['ninja'][2]:pick['ninja'][2] + 42] = bytes(pick['ninja'][5])
            girl(m, R, pick['ninja'][2], 12, 6, 0)
            for i, code in enumerate((210, 213, 224, 225, 224, 225)):        # not-address: cell codes
                thing(m, i, code, COLS * (2 + i) + 5 * i + 1)
            go(PASS, R, m, 1)
            walk, puma = S('local.pics.guards'), S('local.pics.pumas')               # two in one map: apart, side by side, one over the other
            for i, (dx, f1, f2, second, lit, beast2) in enumerate(((13, 0, 1, 0, 0, 0), (4, 0, 1, 0, 0, 0), (4, 1, 0, 1, 0, 0), (0, 0, 1, 0, 0, 0),
                                                                   (9, 0, 1, 0, 1, 0), (9, 1, 1, 0, 2, 0), (-7, 0, 1, 1, 3, 0), (3, 1, 0, 0, 0, 1))):
                m = bytearray(open_ if i % 2 else _empty(mem))
                x, y = 8 + si, 4 + i % 3
                if lit & 1:
                    fire(m, R, x, y, f1, i)
                guard(m, R, walk - 177, 6, 7, x, y, f1, second, i)                   # not-address: a picture's place
                if lit & 2:
                    fire(m, R, x + dx, y, f2, i)
                guard(m, R, *((puma, 8, 3) if beast2 else (walk + 41, 6, 7)), x + dx, y, f2, second, i)           # not-address: the same
                girl(m, R, S('local.pics.rolls') + GIRL_PICS[5], 20, 9, i & 1)
                go(PASS, R, m, i)
            for i, (code, sky) in enumerate(((210, 1), (211, 2), (213, 1), (218, 1), (223, 1), (224, 1))):       # not-address: codes in a flame, the sky's 1
                m = bytearray(open_)
                fire(m, R, 6, 5, 0, i)
                guard(m, R, walk - 177, 6, 7, 6, 5, 0, 0, i)                         # not-address: a picture's place
                girl(m, R, S('local.pics.rolls') + GIRL_PICS[5], 20, 9, 0)
                m[BACK + 8 * COLS + 14] = sky                                        # not-address: a cell of the flame
                thing(m, i, code, 8 * COLS + 14)                                     # not-address: the same
                go(PASS, R, m, 4 * i)
            for kind, _f, _c, cols, rows, row, at in front_kinds():
                for i, a in enumerate(at):
                    for col, on in ((12, 0), (-3, 0), (26, 0), (9, 32)):         # not-address: the last: a room further on
                        m = bytearray(open_)
                        _word(m, S('local.this_room'), S('local.room.glider') + on if kind == 'glider' else S('local.room.bikes') + i)
                        for j, code in enumerate(mem[a:a + cols * rows]):
                            x = col + j % cols
                            if code != NONE and 0 <= x < COLS and not (i and x > 20 and j < cols):
                                m[FORE + COLS * (row + j // cols) + x] = code
                        girl(m, R, S('local.pics.rolls') + GIRL_PICS[5], max(0, col), row - 2, 0)
                        go(PASS, R, m, 3 + col % 4)
    except Enough:
        pass
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES.values())
    u['interrupts inside the hook'] = chk.c['interrupts inside the hook']
    return u


NOP3 = b'\0\0\0'
NEGATIVES = (('the heroine is not shown', dict(poke={'neg_player': NOP3})),
             ('the guards are not shown', dict(poke={'neg_guards': NOP3})),
             ('one record a pass: the second guard of a map is lost', dict(poke={('neg_recs', 1): b'\1'})),
             ('the time of the guards\' cells not counted', dict(poke={'cost': bytes(4)})),
             ('operands of the loops left out not written', dict(poke={'neg_end': NOP3})),
             ('R left as the hooks leave it', dict(poke={'neg_r': b'\0\0'})),
             ('R without the fetches of the figures\' cells', dict(poke={'neg_skip': b'\0'})),
             ('flames left out', dict(poke={'neg_flames': NOP3})),
             ('thrown things and bats left out', dict(poke={'neg_things': NOP3})),
             ('glider and motorbike left on the screen', dict(poke={'neg_front': b'\xc9'})),
             ('the foreground map not put back', dict(poke={'neg_keep': b'\0\0'})),
             ('the outline of a hidden part on show', dict(poke={'neg_trim': NOP3})),
             ('the glider filled and outlined', dict(filled=True)),
             ('sprites stay on when a room is drawn', dict(poke={'neg_hide': NOP3 + b'\0'})),
             ('sprites stay on in the menu', dict(poke={'neg_menu': NOP3 + b'\0'})),
             ('figures in front of the foreground', dict(poke={'neg_fore': NOP3})),
             ('figures in front of cells that hide them', dict(poke={'neg_back': b'\0\0'})),
             ('figures never turned round', dict(poke={'neg_turn': b'\x18'})),
             ('patterns into the half on show', dict(poke={'neg_half': b'\0\0'})),
             ('sprites of the pass before stay', dict(poke={'neg_off': b'\xc9'})),
             ('eight lines too high', dict(poke={('neg_y', 1): b'\x14'})),
             ('the figures\' time not given back', dict(poke={'neg_time': b'\0\0'})),
             ('her colour under current not followed', dict(poke={'neg_ink': NOP3})),
             ('an interrupt in the hook not handed to the ROM', dict(poke={'isr': b'\xfb\xc9'})),
             ('heroine still drawn on the screen', dict(unhook=('local.player.skip',))),
             ('guards still drawn on the screen', dict(unhook=('local.guard1.skip',))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'colour cells a figure stands in: its dots or its colour in the screen memory, build against original'
PACE = (960, 1040)              # per mille of the original's time over all passes


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the renderer draws the scenery alone; every figure as ready-made sprites)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(cmap=colour_map()), z80)
    say('Pictures  : %d, both ways round, %d tiles' % (len(patch.art.boxes), len(patch.art.tiles)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick, seen = getattr(a, 'quick', None), spritecheck.Passes()
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=3, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        pace = 1000 * c['T build'] / max(1, c['T original'])
        if not c['passes'] or not PACE[0] <= pace <= PACE[1]:
            fails['no pass checked, or not the original\'s time (%d per mille)' % pace] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite dots; most sprites %d; %s; %d passes with two figures in one map; figures for a pass without their sprite: %d -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in NAMES.values()), c['sprite dots compared'],
            c['most sprites'], ', '.join('%s %d' % (k, c['kind ' + k]) for k in ROWS_OF), c['passes with two figures in one map'], c['a figure for a pass without its sprite!'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            time of the patched places %.4f of the original\'s; %d of %d changes with the beam in the play area' % (
            pace / 1000, c['changes with the beam in the play area'], c['passes']))
        for k, v in list(ex.items()) + (list(UNIT_EX.items()) if u else []):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['visible cells ' + k] for k in ('checked', 'with a figure', 'with a figure, original')]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : cells a figure stands in %d; with the figure in the screen memory %d; original %d' % tuple(vis))
        ok = ok and not fails
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
