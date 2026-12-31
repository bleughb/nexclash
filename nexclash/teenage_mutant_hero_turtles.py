"""Teenage Mutant Hero Turtles (Image Works 1990, 48K): every figure as hardware sprites over the scenery, from ready-made pictures.
Facts and design: games/teenage_mutant_hero_turtles.md; hooks: asm/teenage_mutant_hero_turtles_hooks.asm; the game's places:
docs/sites/teenage_mutant_hero_turtles.json (no game address stands in this module).

The game builds each pass's view in a buffer and copies it to the screen. The build's figure hooks note sprites (patterns cached by picture in the pattern
memory), keep the bytes the original's drawer is about to write, run that drawer (so registers and memory are the original's)
and wait out its time; the copy's hook puts those bytes back, so the figures are not on the screen, and puts the list on show. The
pictures are made at build time from the game's own bytes and its own colour blocks (turtle and level variants as palette entries).

Verify: the original and the patched code from one recorded state at every patched place: memory outside the figure drawing's own
buffers, the screen, the sprite layer against what the ORIGINAL's drawing wrote (its colour cells after each figure), every shown
pattern against the picture it stands for, and the time.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'teenage_mutant_hero_turtles'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PAT_PAGE = 24, 26, 28      # not-address: the asm's PG_HOOK, PG_PAT
LOG_PAGE = 33                   # not-address: PG_LOG
BUFS = 0xEE00                   # not-address: the view's colours and pixels, to the top of memory
PAT_BANKS = 3                   # not-address: banks of patterns
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
SLOT1 = 0x2000                  # not-address: where a page of slot 1 stands
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
PICS, BIG, SMALL = 72, 64, 64   # not-address: pictures; the big ones; the street turtle's first
MOST, LEVELS, WIDE, LINES = 128, 48, 256, 192        # not-address: sprites; levels; screen
LEFT, RIGHT, TOP, BOTTOM = 40, 248, 24, 144        # not-address: the play window
TURTLE_GROUP = 0xFF             # not-address: the mark of the chosen turtle's sixteen

PLAIN, MIRROR, STREET, COPY = S('local.plot.plain'), S('local.plot.mirrored'), S('local.plot.small'), S('local.copy.entry')
PASS, CLEAR, MSG, END = S('local.pass.entry'), S('local.clear.window'), S('local.message.call'), S('local.end.call')
DRAWN, COPIED, SHOWN_CALL = S('local.draw.done'), S('local.copy.done'), S('local.pass.shown')
V_LEVEL, V_TURTLE = S('local.var.level'), S('local.var.turtle')
TABLE, STREET_PICS, TURTLE_TABLE = S('local.table.pictures'), S('local.pics.small'), S('local.turtle.colours')
BUF, COLS = S('local.buffer.pixels'), S('local.buffer.colours')
# the big drawers behind their early return and LD (nn),SP; the small one behind LD A,L and LD DE,nn
REST = {PLAIN: S('local.sprite.plain') + 4, MIRROR: S('local.sprite.mirrored') + 4, STREET: S('local.small.rest')}
NAMES = {PLAIN: 'plain figures', MIRROR: 'mirrored figures', STREET: 'street turtles', COPY: 'copies to the screen', PASS: 'passes',
         CLEAR: 'window clears', MSG: 'messages', END: 'end texts'}
ENTRIES = {PLAIN: 't_plain', MIRROR: 't_mirror', STREET: 't_small', COPY: 't_show', PASS: 't_new', CLEAR: 't_clear', MSG: 't_msg', END: 't_end'}

BODY, INSIDE, OUTLINE = 1, 2, 3
TURTLE_ENTRY, WALK_INK, WALK_PAPER = 4, 5, 6        # not-address: the sixteens' places
TURTLES = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 40, 41)        # not-address: pictures of the chosen turtle
TURN_A = (0, 1, 2, 3, 4, 5, 6, 7)       # not-address: cell 1's paper is the turtle's colour
TURN_B = (8, 9, 40, 41)                 # not-address: cell 1's ink is it, its paper green
WALKERS = (55, 56)                      # not-address: cells 4 and 7 change with the level
DOTTED = {11: (4, 0), 14: (7, 0), 15: (7, 0), 17: (7, 0), 28: (6, 0), 29: (6, 0), 50: (3, 0), 59: (6, 0)}  # not-address: (ink, bright) of dots on attribute-0 cells
WALK_LEVEL = 13                         # not-address: the walkers' other colours
NORMAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: the computer's colours
BRIGHT = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: the bright ones
BLACK = 0x00
# per level: the floor's paper under the figures, as counted over the recording (games/teenage_mutant_hero_turtles.md)
GROUND = {7: (7, 0), 8: (7, 0), 11: (7, 0), 12: (7, 0), 13: (1, 1), 14: (1, 1), 25: (1, 1), 30: (0, 1), 35: (0, 1)}  # not-address: levels
GROUND_ELSE = (1, 0)


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_teenage_mutant_hero_turtles(snap):
    from .detectors import is_teenage_mutant_hero_turtles as found
    return found(snap)


def rgb(c, bright):
    return (BRIGHT if bright else NORMAL)[c]


def ink_of(attr):
    return attr & 7, attr >> 6 & 1


def paper_of(attr):
    return attr >> 3 & 7, attr >> 6 & 1


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def name_of(n):
    return 'p%d' % n if n < SMALL else 't%d' % (n - SMALL + 3)


def picture(get, n):
    """(ink dots lines x width, the 4 x 3 or 2 x 1 colour cells) of picture n, from the game's bytes"""
    np = _np()
    if n < BIG:
        blk = get(TABLE + 4 * n) | get(TABLE + 4 * n + 1) << 8
        at = get(TABLE + 4 * n + 2) | get(TABLE + 4 * n + 3) << 8
        data = bytes(get(at + i) for i in range(96))
        cells = [get(blk + i) for i in range(12)]
        return np.unpackbits(np.frombuffer(data, np.uint8)).reshape(32, 24).astype(bool), np.array(cells).reshape(4, 3)
    data = bytes(get(STREET_PICS + 16 * (n - SMALL + 3) + i) for i in range(16))
    return np.unpackbits(np.frombuffer(data, np.uint8)).reshape(16, 8).astype(bool), np.full((2, 1), 4)       # not-address: green ink


def fill(ink_dots):
    """Dots with a margin round them -> 0 nothing, 1 body, 2 inside (what the drawing encloses), 3 outline (up, down, left, right)"""
    np = _np()
    out = np.zeros(ink_dots.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = (~ink_dots[k] for k in (0, -1, (slice(None), 0), (slice(None), -1)))
    n = 0
    while n != out.sum():
        n = out.sum()
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g & ~ink_dots
    solid = ~out
    edge = np.zeros_like(solid)
    edge[1:] |= solid[:-1]
    edge[:-1] |= solid[1:]
    edge[:, 1:] |= solid[:, :-1]
    edge[:, :-1] |= solid[:, 1:]
    return np.where(ink_dots, BODY, np.where(solid, INSIDE, np.where(edge, OUTLINE, 0))).astype(np.uint8)


def boxed(dots):
    """The picture in its box: a byte of margin left and right, a line above and below"""
    return fill(_np().pad(dots, ((1, 1), (8, 8))))


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
        y += 16
    return out


# Cells whose paper is the ground the picture always stands on (counted over the recording: the floor's paper under the cell was the
# same in every draw): there the paper is scenery, and only the drawing is solid. The walkers: their white is the street's.
EXEMPT = {39: (0, 1, 2), 51: (2, 5, 6, 7, 8), 52: (0, 2, 3, 5, 6, 7, 8), 53: (0, 2, 3, 5, 6, 7, 8), 54: (4,), 55: (4, 7), 56: (4, 7)}  # not-address: picture: cells
BOXES = (30, 31, 32, 33, 34, 35, 36)    # not-address: the pick-ups: a framed box, its own edge: no outline


def shape(n, dots, cells, turn, paper=True):
    """-> (roles of the padded box: body / inside / outline, the dots solid for their cell's paper, the small gaps filled black).
    A cell with a paper is opaque in the original: every dot of it is solid (unless that paper is the ground, EXEMPT). A gap that
    holds no 2 x 2 of floor (a single dot, dither between lit dots) is a hole to the eye: solid black."""
    np = _np()
    paper_mask = np.zeros(dots.shape, bool)
    for y in range(dots.shape[0]):
        for x in range(dots.shape[1]):
            cell = (y // 8, x // 8)
            own = cell in turn and turn[cell][1] is not None
            a = int(cells[cell])
            if paper and not dots[y, x] and (own or a & 0x38) and 3 * cell[0] + cell[1] not in EXEMPT.get(n, ()):
                paper_mask[y, x] = True
    solid = np.pad(dots | paper_mask, ((1, 1), (8, 8)))
    floor = np.pad(~solid, 2, constant_values=True)
    square = floor[:-1, :-1] & floor[1:, :-1] & floor[:-1, 1:] & floor[1:, 1:]          # a 2 x 2 of floor starts here
    wide = np.zeros(floor.shape, bool)
    for dy in (0, 1):
        for dx in (0, 1):
            wide[dy:dy + square.shape[0], dx:dx + square.shape[1]] |= square
    small = ~solid & ~wide[2:-2, 2:-2]
    if n in BOXES:
        small[:] = False                # inside its frame the floor shows, as in the original
    look = fill(solid | small)
    pm = np.pad(paper_mask, ((1, 1), (8, 8)))
    return look, pm, small


def turned(n, cells):
    """The cells whose colour changes with the turtle or the level: {(row, col): (ink code, paper code)} of palette places"""
    if n in TURN_A:
        return {(0, 1): (None, TURTLE_ENTRY)}
    if n in TURN_B:
        return {(0, 1): (TURTLE_ENTRY, 'green')}
    if n in WALKERS:
        return {(1, 1): (WALK_INK, WALK_PAPER), (2, 1): (WALK_INK, WALK_PAPER)}
    return {}


def free_of(turtle, walker):
    """The places of a sixteen its own colours may take: not the turtle's colour in a turtle's, not the walkers' two in theirs"""
    return [i for i in range(TURTLE_ENTRY, 16) if not (turtle and i == TURTLE_ENTRY or walker and i <= WALK_PAPER)]      # not-address: 16


class Art:
    """Every picture's patterns, its sixteen, the palette and the hooks' picture table"""

    def __init__(self, get, cmap=None, outline=True, paper=True):
        np = _np()
        self.patterns, self.at, self.boxes, self.group, self.colours = [], {}, {}, {}, {}
        self.cells, self.colour_of = {}, {}             # for the start-up steps: each picture's cells; (dot's kind, cell) -> entry
        shared, keys = [], {}
        groups = [dict(main=(4, 0), others=shared) for _ in range(4)]     # the four turtles' sixteens share their places
        for n in range(PICS):
            dots, cells = picture(get, n)
            turn = turned(n, cells)
            look, papered, small = shape(n, dots, cells, turn, paper)
            inks = collections.Counter()
            for y, x in zip(*np.nonzero(dots)):
                a = int(cells[y // 8, x // 8])
                if a and (y // 8, x // 8) not in turn:
                    inks[ink_of(a)] += 1
            main = (4, 0) if n in TURTLES or n >= SMALL else inks.most_common(1)[0][0] if inks else DOTTED.get(n, (7, 0))
            if n in TURTLES or n >= SMALL:
                g = 0
            else:
                walker = n in WALKERS or n == 54                # not-address: the walkers' own sixteen
                if walker:
                    main = (1, 0)
                key = (None, True) if walker else (main, False)
                if key not in keys:
                    keys[key] = len(groups)
                    groups.append(dict(main=main, others=[]))
                g = keys[key]
            others = groups[g]['others']
            free = free_of(g < 4, n in WALKERS or n == 54)

            def place(colour):
                if colour == groups[g]['main']:
                    return BODY
                if colour not in others:
                    others.append(colour)
                return free[others.index(colour)]

            h, w = dots.shape
            for y in range(h):
                for x in range(w):
                    role = look[y + 1, x + 8]
                    if role not in (BODY, INSIDE):
                        continue
                    a, cell = int(cells[y // 8, x // 8]), (y // 8, x // 8)
                    ink_code, paper_code = turn.get(cell, (None, None))
                    if role == BODY and dots[y, x]:
                        if ink_code is not None:
                            v = ink_code
                        else:                       # a turtle's cell of its own colour: the game writes green ink there, whatever it holds now
                            v = place((4, 0) if cell in turn else ink_of(a) if a else DOTTED.get(n, main))
                    elif role == BODY and small[y + 1, x + 8] and not papered[y + 1, x + 8] and not (a & 0x38 or cell in turn and paper_code is not None):
                        v = place((0, 0))
                    elif paper_code is not None:
                        v = place((4, 0)) if paper_code == 'green' else paper_code
                    elif a & 0x38:
                        v = place(paper_of(a))
                    else:
                        v = INSIDE
                    look[y + 1, x + 8] = v
                    kind = (KIND_INK if dots[y, x] else KIND_PAPER if papered[y + 1, x + 8] else KIND_GAP) if role == BODY else KIND_INSIDE
                    self.colour_of.setdefault(n, {})[kind, cell] = v
            if not outline:
                look[look == OUTLINE] = 0
            name = name_of(n)
            for (m, y, b), v in (cmap or {}).items():
                if m == name:
                    for i in range(8):
                        if look[y, 8 * b + i] and v[i]:
                            look[y, 8 * b + i] = v[i]
            spots = pieces(shape(n, dots, cells, turn, paper)[0])
            big = np.pad(look, ((0, 16), (0, 16)))
            first = len(self.patterns)
            for x, y in spots:
                p = big[y:y + 16, x:x + 16]
                self.patterns.append(bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel()))
            self.at[name] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(spots)])
            self.cells[n] = [(r, c) for r in range(cells.shape[0]) for c in range(cells.shape[1])], turn
            self.boxes[name] = look
            self.group[n] = TURTLE_GROUP if n in TURTLES or n >= SMALL else g
        self.walk_group = next(g for k, g in keys.items() if k[1])
        if len(groups) > 16 or any(len(g['others']) > len(free_of(i < 4, i == self.walk_group)) for i, g in enumerate(groups)):     # not-address: the palette's sizes
            raise ValueError('the pictures need more colours than the sixteens hold')
        self.groups = groups
        self.pictab = b''
        for n in range(PICS):
            spots = self.at[name_of(n)][1]
            row = bytes([len(spots)]) + spots[0][2].to_bytes(2, 'little') + bytes([self.group[n]])
            for x, y, _p in spots:
                row += bytes([(x - 8) & 255, (y - 1) & 255])
            self.pictab += row.ljust(16, b'\0')

    def palette(self, turtle_colours, level=1):
        """256 bytes: sixteen x (see-through, body, inside, outline, turtle, walker ink, walker paper, the others)"""
        out = bytearray(256)
        for i, g in enumerate(self.groups):
            row = bytearray(16)
            row[BODY] = rgb(*g['main'])
            row[INSIDE], row[OUTLINE] = rgb(*GROUND.get(level, GROUND_ELSE)), BLACK
            if i < 4:
                row[TURTLE_ENTRY] = rgb(*turtle_colours[i])
            if i == self.walk_group:
                row[WALK_INK], row[WALK_PAPER] = walk_colours(level)
            for at, c in zip(free_of(i < 4, i == self.walk_group), g['others']):
                row[at] = rgb(*c)
            out[16 * i:16 * i + 16] = row
        return bytes(out)


def walk_colours(level):
    """the walkers' cells 4 and 7: white paper and blue ink, but on the one level blue paper and yellow ink"""
    return (rgb(6, 0), rgb(1, 0)) if level == WALK_LEVEL else (rgb(1, 0), rgb(7, 0))


# ---- the patterns made at start-up, from the player's own copy (startpics.py) ----------------------------------------------

# a dot of the canvas before its colour: (low half) ink, the cell's paper, a small gap filled, enclosed, outline
KIND_INK, KIND_PAPER, KIND_GAP, KIND_INSIDE, KIND_EDGE = 1, 2, 3, 4, 8
# and while the gaps are looked for: ink, paper, and one bit for each 2 x 2 square a dot stands in that holds a solid dot
INK, SOLID, OUT = 1, 2, 8
EDGE = 2                        # not-address: dots of margin left and right of the canvas
SQUARES = ((0, 0, 4), (-1, 0, 8), (0, -1, 16), (-1, -1, 32))    # not-address: the square's first dot from the dot, its bit


def rects(cells):
    """[(x, y, w, h)] in cells that hold just these (row, column) cells: few rectangles"""
    left, out = set(cells), []
    while left:
        r, c = min(left)
        w = h = 1
        while (r, c + w) in left:
            w += 1
        while all((r + h, c + i) in left for i in range(w)):
            h += 1
        left -= {(r + j, c + i) for j in range(h) for i in range(w)}
        out.append((c, r, w, h))
    return out


def start_steps(get, art, outline=True, paper=True):
    """The steps that make art.patterns (without a paint file) from the game's pictures: shape(), fill() and the colours of Art."""
    r = startpics.Recipe()
    for n in range(PICS):
        big = n < SMALL
        at = (get(TABLE + 4 * n + 2) | get(TABLE + 4 * n + 3) << 8) if big else STREET_PICS + 16 * (n - SMALL + 3)
        bytes_, lines = (3, 32) if big else (1, 16)
        w, h = 8 * bytes_ + 2 * EDGE, lines + 2
        cells, turn = art.cells[n]
        box = lambda c: (EDGE + 8 * c[1], 1 + 8 * c[0], 8, 8)      # noqa: E731
        solid = []                      # cells solid all over: a paper that is not the ground
        if paper:
            blk = (get(TABLE + 4 * n) | get(TABLE + 4 * n + 1) << 8) if big else 0
            for i, c in enumerate(cells):
                if i not in EXEMPT.get(n, ()) and ((c in turn and turn[c][1] is not None) or big and get(blk + i) & 0x38):
                    solid.append(c)
        r.size(w, h)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                bits = sum(q for x, y, q in SQUARES if dx in (x, x + 1) and dy in (y, y + 1)) | (INK if not dx and not dy else 0)
                r.read(bits, at, bytes_, lines, x=EDGE - dx, y=1 - dy)
        for x, y, cw, ch in rects(solid):
            r.box(EDGE + 8 * x, 1 + 8 * y, 8 * cw, 8 * ch, SOLID)
            for sx, sy, q in SQUARES:
                r.box(EDGE - 1 + 8 * x - sx, 8 * y - sy, 8 * cw + 1, 8 * ch + 1, q)
        every = sum(q for _x, _y, q in SQUARES)
        kinds = {v: KIND_INK if v & INK else KIND_PAPER if v & SOLID else
                 KIND_GAP if n not in BOXES and v & every == every else 0 for v in range(64)}       # not-address: the six bits so far
        r.piece('kinds %d' % (n in BOXES), lambda q, kinds=kinds: q.map(kinds))      # one table for every picture
        r.flood(15, 0, OUT)     # not-address: the low half
        r.map({0: KIND_INSIDE, OUT: 0})
        r.near(7, 7, KIND_EDGE)     # not-address: every kind inside the figure
        for i, c in enumerate(cells):
            if i:
                r.box(*box(c), i << 4)
        table = {}
        for i, c in enumerate(cells):
            for kind in (0, KIND_INK, KIND_PAPER, KIND_GAP, KIND_INSIDE, KIND_EDGE):
                table[i << 4 | kind] = OUTLINE if kind == KIND_EDGE and outline else art.colour_of.get(n, {}).get((kind, c), 0)
        table[KIND_EDGE] = OUTLINE if outline else 0        # beside the cells no dot has a cell's bits
        r.map(table)
        for x, y, p in art.at[name_of(n)][1]:
            r.dest(PAT_PAGE // 2 + p * PAT // RAM, p * PAT % RAM)
            r.cut([(x - 8 + EDGE, y)])         # not-address: the art's box has a byte of margin, the canvas EDGE dots
        r.mark()
    return r


class _Pictures:
    """What Patch.start_pictures is: the steps, and behind them what a paint file changes"""

    def __init__(self, recipe, plain=None):
        self.recipe, self.plain = recipe, plain

    def __deepcopy__(self, _memo):
        return self

    def worked(self, game, made):
        if not self.plain:
            return self.recipe
        import copy
        r, wrote = copy.deepcopy(self.recipe), {}
        r.whole = True
        maker, page = startpics.layout(r, max({*game, *made}) + 1)
        base = {**made, **self.plain()}
        startpics.run_page(startpics._pages({**game, **base, **maker}), page, wrote)
        for b in sorted(base):
            if bytes(made[b]) != bytes(base[b]):
                startpics.changes(r, b, base[b], made[b], wrote)
        return r

    def line(self):
        return 'Recipe    : %d pictures by steps of their own, none carried' % PICS


def turtle_colours(get):
    """The four turtles' colours: the paper of the first byte of each pair the game writes into the blocks"""
    return [paper_of(get(TURTLE_TABLE + 2 * i)) for i in range(4)]


def put_tail(p, snap):
    """No span of the game's memory is proven free (the stack and the bytes under it are used), so the start-up tail stands in
    the printer buffer for the start alone: the bytes it covers are kept in the alt ROM and put back before the game's first
    instruction (card patch.tail-restore)."""
    p.tail_addr = tailplace.FALLBACK
    enginekit.restore_tail(p, snap)
    backup = p.slot1[1] + 20
    p.tail_place = {'mode': 'restore', 'tail': p.tail_addr, 'length': p.tail_restore_bytes, 'restore': (backup, p.altrom[1]),
                    'why': 'no game memory proven free: temporary in the printer buffer, put back from the alt ROM'}
    return p.tail_place


class Plain(tailplace.PlainAltrom):
    """The plain build: Sinclair's ROM as its alt ROM, the same tail"""

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)

    def apply(self, snap):
        self.page = bytes(__import__('nexclash.build', fromlist=['rom48']).rom48()[PAGE:RAM])
        self.altrom = (self.ORG, self.ORG + 20)
        put_tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(PAGE)}


class Patch:
    name = 'Teenage Mutant Hero Turtles figures -> hardware sprites (ready-made pictures over the scenery)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, pads=None, paper=True):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap, dict(poke or {}), outline
        self.paper = paper
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.pads = pads or self.prof['pads']
        self.stub_extra = self.setup
        self.setup_call = y['SETUP_ORG']
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        sites = [(PLAIN, 'local.sprite.plain', 4, 0xC3), (MIRROR, 'local.sprite.mirrored', 4, 0xC3), (STREET, 'local.plot.small', 3, 0xC3),
                 (COPY, 'local.copy.entry', 4, 0xC3), (PASS, 'local.pass.entry', 4, 0xC3), (CLEAR, 'local.clear.window', 3, 0xC3),
                 (MSG, 'local.message.call', 3, 0xCD), (END, 'local.end.call', 3, 0xCD)]
        self.sites = [(S(n), T.expected(n)[:size], (bytes([op]) + y[ENTRIES[a]].to_bytes(2, 'little')).ljust(size, b'\0'))
                      for a, n, size, op in sites if a not in unhook]
        self.extra_banks, self.art = {}, None
        self.blank = self.page, self.altrom             # restore_tail adds to them

    def set_art(self, ram):
        y = self.syms
        get = lambda a: ram[a - RAM]                    # noqa: E731
        self.art = art = Art(get, self.cmap, self.outline, self.paper)
        page = bytearray(self.code)
        page[y['walkers']] = 16 * art.walk_group
        small, pads = self.pads['small'], self.pads['big']
        page[y['padsmall']:y['padsmall'] + 2] = small.to_bytes(2, 'little')
        page[y['padtab']:y['padtab'] + 112] = b''.join(v.to_bytes(2, 'little') for v in pads[0] + pads[1])       # not-address: two ways x 28 columns
        lev = bytearray()
        for n in range(LEVELS):
            lev += bytes([rgb(*GROUND.get(n, GROUND_ELSE)), BLACK]) + bytes(walk_colours(n))
        page[y['levtab']:y['levtab'] + len(lev)] = lev
        page[y['pictab']:y['pictab'] + len(art.pictab)] = art.pictab
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        if len(page) > PAGE or len(art.patterns) * PAT > PAT_BANKS * RAM:
            raise ValueError('does not fit: %d bytes of hooks, %d patterns' % (len(page), len(art.patterns)))
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0')}
        data = b''.join(art.patterns).ljust(PAT_BANKS * RAM, b'\0')
        for i in range(2 * PAT_BANKS):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)]
        plain = None
        if self.cmap:
            def plain():
                a = b''.join(Art(get, None, self.outline, self.paper).patterns).ljust(PAT_BANKS * RAM, b'\0')
                return {PAT_PAGE // 2 + i: a[RAM * i:RAM * (i + 1)] for i in range(PAT_BANKS)}
        self.start_pictures = _Pictures(start_steps(get, art, self.outline, self.paper), plain)
        setup = bytearray(self.setup)
        at = y['palette'] - y['SETUP_ORG']
        setup[at:at + 256] = art.palette(turtle_colours(get))
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Teenage Mutant Hero Turtles patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Teenage Mutant Hero Turtles dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)
        self.page, self.altrom = self.blank
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {}
        self.info = put_tail(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, PAT_PAGE + 2 * PAT_BANKS, 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages.get(p + 1, bytes(PAGE))


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/teenage_mutant_hero_turtles_colours.json'     # a painted colour map; none yet: the colours above
PATTERNS = 271                                  # not-address: patterns in the pages
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(PAT_PAGE // 2 + i for i in range(PAT_BANKS)), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a line above, a byte to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    _kind, n, at = k.split(':')
    y, b = at.split(',')
    return n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    d = hashlib.md5()
    for n in range(PICS):
        dots, cells = picture(peek, n)
        d.update(bytes([n]) + dots.tobytes() + bytes(int(c) for c in cells.ravel()))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': GAME + '-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True):
    from .recolour import banks
    have = banks(nex)
    ram, p = bytearray(have[5] + have[2] + have[0]), Patch(cmap=cmap, outline=outline)
    mine = p.slot1[1] - PAGE                          # the stubs; behind them the start-up's own bytes
    if have.get(ALT_PAGE // 2, b'')[:mine] != p.page[:mine] or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Teenage Mutant Hero Turtles sprite build of this version')
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(new[:len(old)])] = old
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): p0-p63, t3-t10."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build, the sprite build and the one without outlines, with their boot checks -> (ok, the sprite patch)"""
    import copy
    from . import z80tonex as zt
    good, cmap, patch, kept = True, colour_map(), None, None
    for label, tail, patch in (('Plain', '', Plain()), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               ('No outlines', '_nooutline', Patch(cmap=cmap, outline=False))):
        patch.sinclair_rom = True
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, copy.deepcopy(patch)) + tailplace.boot_check(path, z80, copy.deepcopy(patch), nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-11s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        say(tailplace.line(patch.tail_place))
        good = good and not bad
        kept = patch if label == 'Sprites' else kept
    return good, kept


# ---- the verifier ------------------------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits
CMP = hooklib.CMP_R             # every register, R included: at every return
IFF = hooklib.IFF1
STACK_MAX = 48                  # not-address: bytes below the game's SP nothing lives in
FRAME_T = 69888                 # not-address: a 48K frame
class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the sprites' palette and the pattern port through the DMA."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.log = bytearray(PAGE)
        self.slots, self.colour, self.at, self.loads = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif old == LOG_PAGE:
            self.log[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.log if v == LOG_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.pidx % PAT == 0:
                self.loads += 1
                if self.pidx // PAT in {s[2] for s in self.sprites()}:
                    self.c['upload into a shown pattern!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, sixteen, mirrored, index)] of those on show, later in front"""
        out = []
        for i, a in enumerate(self.attrs):
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x06:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] >> 4, a[2] >> 3 & 1, i))
        return out

    def dots(self, place):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (screen) at x, y, cut at the play window"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(TOP, y), min(BOTTOM, y + h), max(LEFT, x), min(RIGHT, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, speed=0, pads_free=False):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.rom_p, self.speed = patch, rom, rom[:PAGE] + patch.page, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.before = []
        self.built = None            # the build's view after a copy of this pass: the game copies some views twice with nothing between
        self.list, self.frame, self.inject, self.states, self.collect = [], 0, None, [], 0
        self.kept = collections.Counter()
        self.passes, self.pass_at, self.pass_extra = [], None, 0
        self.times = collections.defaultdict(list)          # (mirrored, column) -> (original T, build T without the wait)
        y = patch.syms
        self.wait_at = y['neg_pad']
        self.start()

    def start(self):
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def patched(self, pc, R, mem, stops):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], n, self.waited, low = pc, 0, 0, R[12]
        rest, self.mid = REST.get(pc), None
        while n < 200000:                       # not-address: instruction budget
            p = r[24]
            if p in stops:
                self.depth = R[12] - low
                return None
            if p == self.wait_at and nx.slots[0] == HOOK_PAGE:           # the wait: its time, without running it
                bc = r[3] + 256 * r[2]
                if bc > 1:
                    r[25] += 26 * (bc - 1)
                    self.waited += 26 * bc
                    r[3], r[2] = 1, 0
            if p == rest and self.mid is None and nx.slots[0] == HOOK_PAGE:     # the hook hands over to the original's drawer
                self.mid = list(r)
            ops[m[p]]()
            n += 1
            if r[IFF]:                      # the game runs DI: were they on, a routine's fetches would be lost from R
                self.c['interrupts on inside a hook!'] += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def on_pc(self, pc, sim):
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        c[NAMES[pc]] += 1
        if self.kept[pc] < self.collect and mem[V_LEVEL] not in [m[V_LEVEL] for p, _r, m in self.states if p == pc]:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        sp = R[12]
        ret = mem[sp] | mem[sp + 1] << 8
        if pc in (PLAIN, MIRROR, STREET):
            ostop, bstop = (ret,), (ret,)
        elif pc == COPY:
            ostop, bstop = (S('local.copy.on'),), (S('local.copy.on'),)
        elif pc == PASS:
            ostop = bstop = (S('local.pass.on'),)
        elif pc == CLEAR:
            ostop = bstop = (S('local.clear.on'),)
        else:
            to = S('local.message.print') if pc == MSG else S('local.end.print')
            ostop = bstop = (to,)
        nx.real = 0.0
        held = mem
        if pc == COPY and self.built is not None:   # a second copy and no drawer since the first: the build holds the view it put back
            if bytes(mem[BUFS:]) != self.buf1:      # there, the original its figures. Only when the game wrote nothing in between.
                self.fail('the view was written between two copies')
            else:
                held = bytes(mem[:BUFS]) + self.built
        err = self.patched(pc, R, held, bstop)
        spent = nx.now()
        name = NAMES[pc]
        if err:
            return self.fail(err, (name,))
        mo, ro = quick_run(mem, R, pc, ostop[0])
        m, r = sim_mem, sim_regs = self.sim.memory, list(self.sim.registers)
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        if self.mid is not None:            # there too: every register, flag and R as the original's (the stack's top is the hook's)
            _m, at = quick_run(mem, R, pc, REST[pc])
            d = [(i, at[i], self.mid[i]) for i in CMP if at[i] != self.mid[i]]
            if d:
                self.fail('registers differ where the drawer goes on', (name, d))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        # every register at every return, no exceptions
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
        if pc in (PLAIN, MIRROR, STREET):
            self.figure(pc, R, mem, mo, ro, spent)
        else:
            c['T of ' + name] += round(spent)
            self.pass_extra += spent - (ro[25] - R[25])
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        if pc == COPY and self.list:        # the copy's hook takes the figures out of the view again: the view before the first of them
            if bytes(b[BUFS - RAM:]) != self.buf0:
                self.fail('the view is not put back before the copy', (sum(x != y for x, y in zip(b[BUFS - RAM:], self.buf0)),))
            if bytes(mem[BUFS:]) != self.buf1:
                self.fail('the view was written between the last figure and the copy')
            a[BUFS - RAM:] = b[BUFS - RAM:]
            self.built = bytes(b[BUFS - RAM:])
        lo, hi = sp - STACK_MAX - RAM, sp - RAM
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:8]]))
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0
        if pc == PASS:
            self.list, self.before, self.built = [], [], None
        elif pc == COPY:
            self.shown(mem)
        elif pc == CLEAR and nx.sprites():
            self.fail('sprites on show after the window was cleared', (len(nx.sprites()),))
        elif pc == END and nx.sprites():
            self.fail('sprites on show over the end text', (len(nx.sprites()),))
        elif pc == MSG:
            bad = [s for s in nx.sprites() if 72 - 32 < s[1] < 72 + 16 and s[1] + 16 > 72]       # not-address: the message's lines
            if bad:
                self.fail('a sprite over the message', (bad[:3],))

    def figure(self, pc, R, mem, mo, ro, spent):
        """What the original draws here: its picture number, its place, and the colour cells after it"""
        c = self.c
        if pc == STREET:
            n, col, line, x, y, mirrored = SMALL + R[7] - 3, None, 80, 144, 80, False       # not-address: poses from 3
        else:
            L, col, line = R[7], R[3], R[2]
            if col >= 28 or line >= BOTTOM:             # the original's own early return
                return
            n, x, y, mirrored = L & 63, 24 + 8 * col, line, pc == MIRROR
        get = mem.__getitem__
        dots, cells = picture(get, n)
        if n in (WALKERS if mem[V_LEVEL] == WALK_LEVEL else ()):
            cells = cells.copy()
        colours = bytes(mo[COLS:COLS + 480])
        if not self.list:
            self.buf0 = bytes(mem[BUFS:])
        elif bytes(mem[BUFS:]) != self.buf1:
            self.fail('the view was written between two figures')
        self.buf1 = bytes(mo[BUFS:0x10000])                     # not-address: 64K
        self.built = None
        self.list.append((n, x, y, mirrored, dots, cells, colours, bytes(mo[BUF:BUF + 32 * 120]), mem[V_TURTLE] & 3, mem[V_LEVEL]))
        self.before.append((bytes(mem[BUF:BUF + 32 * 120]), bytes(mem[COLS:COLS + 480])))
        w = self.waited
        t = (ro[25] - R[25])
        self.times[None if pc == STREET else (mirrored, col)].append((t, spent - w / 1.0))
        c['T original'] += t
        c['T build'] += round(spent)

    def originals(self, mem):
        """Every dot of a figure's cells that the ORIGINAL shows otherwise than the scenery beneath it (its buffer before and after the
        drawing) must be a dot of that figure's own sprites, in that colour. Not asked for: a cell that kept the floor's paper where
        no dot of the picture is lit (the halo wiping the scenery), the floor's own dots taking the figure's ink (clash), the cells of
        EXEMPT, an unaligned figure's colours (the game colours by character row: presence only), and where a later figure lies over."""
        np, nx, art, c = _np(), self.nx, self.patch.art, self.c
        shown = nx.sprites()
        k, layers = 0, []
        for n, x, y, mirrored, *_r in self.list:
            lay_ = np.full((LINES, WIDE), -1, np.int32)
            for _spot in art.at[name_of(n)][1]:
                if k < len(shown):
                    sx, sy, place, group, mir, _i = shown[k]
                    v = np.array([-1] + [nx.colour[16 * group + e] for e in range(1, 16)], np.int32)[nx.dots(place)]
                    lay2(lay_, v[:, ::-1] if mir else v, sx, sy)
                k += 1
            layers.append(lay_)
        above = np.zeros((LINES, WIDE), bool)
        for (n, x, y, mirrored, dots, cells, colours, pixels, turtle, level), (pix0, col0), have in reversed(list(zip(self.list, self.before, layers))):
            h, w = dots.shape
            d = dots[:, ::-1] if mirrored else dots
            y0, y1, x0, x1 = max(TOP, y), min(TOP + 120, y + h), max(LEFT, x), min(RIGHT, x + w)
            if y0 >= y1 or x0 >= x1:
                continue
            py, px = np.mgrid[y0:y1, x0:x1]
            row, line, bx = (py - TOP) // 8, py - TOP, px - LEFT

            def screen(pixmap, colmap):
                p = np.frombuffer(pixmap, np.uint8)[line * 32 + bx // 8] >> (7 - bx % 8) & 1
                a = np.frombuffer(colmap, np.uint8)[row * 32 + bx // 8].astype(np.int32)
                pal = np.array(NORMAL + BRIGHT, np.int32)
                bright = (a >> 6 & 1) * 8
                return p.astype(bool), a, np.where(p, pal[bright + (a & 7)], pal[bright + (a >> 3 & 7)])
            lit, a1, after = screen(pixels, colours)
            _lit0, a0, before = screen(pix0, col0)
            mine = d[py - y, px - x]
            cx = (px - x) // 8
            if mirrored:
                cx = 2 - cx
            cell = 3 * ((py - y) // 8) + cx
            own = (np.asarray(cells).ravel()[cell] & 0x38) != 0 if n < SMALL else cell < 0      # unlit: only a cell with a paper of its own
            ask = (after != before) & np.where(lit, mine, own & ((a1 & 0x38) != (a0 & 0x38)))
            ask &= ~np.isin(cell, EXEMPT.get(n, ()))
            ask &= ~above[y0:y1, x0:x1]
            got = have[y0:y1, x0:x1]
            if n >= SMALL:                                # its cells keep the floor's bright; the sprite is the plain green
                got = np.where(mine & (got == NORMAL[4]) & (after == BRIGHT[4]), after, got)
            lost = ask & (got < 0)
            wrong = ask & (got >= 0) & (got != after) if y % 8 == 0 else ask & False
            wrong &= ~(lit & (a1 == a0))                  # an empty cell's dot: the floor's ink, a fixed colour here (DOTTED)
            c['dots the original shows over the scenery'] += int(ask.sum())
            if lost.any() or wrong.any():
                self.fail('dots the original shows are lost or miscoloured, ' + name_of(n), (int(lost.sum()), int(wrong.sum()), x, y, level))
                c['lost or miscoloured dots ' + name_of(n)] += int(lost.sum() + wrong.sum())
            above[y0:y1, x0:x1] |= got >= 0

    def shown(self, mem):
        """The sprite layer against the pass's figures as the original drew them"""
        np, nx, c = _np(), self.nx, self.c
        art = self.patch.art
        level = mem[V_LEVEL]
        want = np.full((LINES, WIDE), -1, np.int32)            # the colour each dot must show, -1 nothing
        body = np.full((LINES, WIDE), -1, np.int32)
        expect = []
        ttab = turtle_colours(mem.__getitem__)
        self.originals(mem)
        for n, x, y, mirrored, dots, cells, colours, pixels, turtle, _lv in self.list:
            turn = turned(n, cells)
            look, papered, small = shape(n, dots, cells, turn)
            if not self.patch.outline:
                look[look == OUTLINE] = 0
            h, w = dots.shape
            val = np.full(look.shape, -1, np.int32)
            val[look == OUTLINE] = BLACK
            ground = rgb(*GROUND.get(level, GROUND_ELSE))
            val[look == INSIDE] = ground
            off = (x - LEFT, y - TOP)
            flip = (lambda xx: w - 1 - xx) if mirrored else (lambda xx: xx)
            for yy, xx in zip(*np.nonzero((look[1:h + 1, 8:8 + w] == BODY) | (look[1:h + 1, 8:8 + w] == INSIDE))):
                cy, cx = int(yy) // 8, int(xx) // 8
                a = int(cells[cy, cx])
                ink = dots[yy, xx]
                px, py = x + flip(int(xx)), y + int(yy)
                seen = None
                if y % 8 == 0 and LEFT <= px < RIGHT and TOP <= py < BOTTOM:       # the game colours by character row: only an aligned figure's
                    # cells lie on its own picture rows
                    seen = colours[((py - TOP) // 8) * 32 + (px - LEFT) // 8]
                if n >= SMALL:
                    v = rgb(4, 0) if ink else BLACK if small[yy + 1, xx + 8] else ground
                elif ink:
                    if a == 0:
                        v = rgb(*DOTTED.get(n, (7, 0)))
                        if n not in DOTTED:
                            self.fail('a dot on an empty cell of a picture with no chosen colour', (n,))
                    else:
                        v = rgb(*ink_of(a))
                        if seen is not None:                  # the original's own cell after this figure
                            v = rgb(*ink_of(seen))
                elif small[yy + 1, xx + 8] and not papered[yy + 1, xx + 8] and not (a & 0x38 or turn.get((cy, cx), (None, None))[1] is not None):
                    v = BLACK
                elif turn.get((cy, cx), (None, None))[1] in ('green', TURTLE_ENTRY):
                    v = rgb(4, 0) if turn[cy, cx][1] == 'green' else rgb(*ttab[turtle])
                else:
                    v = rgb(*paper_of(a)) if a & 0x38 else ground
                    if a & 0x38 and seen is not None:
                        v = rgb(*paper_of(seen))
                val[yy + 1, xx + 8] = v
            if mirrored:
                val = val[:, ::-1]
            lay2(want, val, x - 8, y - 1)
            own_val = np.full(dots.shape, -1, np.int32)
            own_val[dots] = 1
            expect.append((n, x, y, mirrored, dots))
        have = np.full((LINES, WIDE), -1, np.int32)
        shown = nx.sprites()
        count = 0
        for n, *_r in self.list:
            count += len(art.at[name_of(n)][1])
        if len(shown) != count:
            self.fail('sprites missing or left over', (len(shown), count, level))
        k = 0
        for n, x, y, mirrored, *_r in self.list:
            for px, py, pat in art.at[name_of(n)][1]:
                if k >= len(shown):
                    break
                sx, sy, place, group, mir, _i = shown[k]
                k += 1
                dx = 8 - (px - 8) if mirrored else px - 8
                if (sx, sy) != ((x + dx) & 511, (y + py - 1) & 255 if y + py - 1 >= -32 else y + py - 1) and (sx, sy) != (x + dx, y + py - 1):
                    self.fail('a sprite in the wrong place', (n, (sx, sy), (x + dx, y + py - 1)))
                if bytes(nx.pattern[PAT * place:PAT * place + PAT]) != art.patterns[pat]:
                    self.fail('a sprite with another picture\'s pattern', (n, place))
        for sx, sy, place, group, mir, _i in shown:
            d = nx.dots(place)
            table = np.array([-1] + [nx.colour[16 * group + e] for e in range(1, 16)], np.int32)
            v = table[d]
            if mir:
                v = v[:, ::-1]
            lay2(have, v, sx, sy)
        self.seen.add(self.frame, [e[0] for e in expect], [e[0] for e in expect] if len(shown) == count else [])
        c['sprite dots compared'] += int((want >= 0).sum())
        c['most sprites'] = max(c['most sprites'], len(shown))
        c['figures'] += len(expect)
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (int((want != have).sum()), 'x %d y %d' % (x, y), int(want[y, x]), int(have[y, x]),
                                                            level, [e[0] for e in expect]))
        if c['copies to the screen'] % 8 == 1:          # every eighth pass: the game's own dots are in the sprites' body dots
            for n, x, y, mirrored, dots, *_r in self.list:
                pix = _r[2]
                d = dots[:, ::-1] if mirrored else dots
                ink = [(x + int(a), y + int(b)) for b, a in zip(*np.nonzero(d)) if LEFT <= x + a < RIGHT and TOP <= y + b < BOTTOM]
                lit = [(px, py) for px, py in ink if pix[(py - TOP) * 32 + (px - LEFT) // 8] >> (7 - (px - LEFT) % 8) & 1]
                sprite_body = [(px, py) for px, py in ink if have[py, px] >= 0]
                self.own.add(self.frame, name_of(n), sprite_body, lit, area=ink)

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def lay2(area, pic, x, y):
    """pic's dots that are not -1 into area (screen) at x, y, cut at the play window"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(TOP, y), min(BOTTOM, y + h), max(LEFT, x), min(RIGHT, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p >= 0] = p[p >= 0]


PCS = (PLAIN, MIRROR, STREET, COPY, PASS, CLEAR, MSG, END)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch)
    chk.collect = collect
    # per pass: the original's T (by frames) and what the hooks add to or take from it
    state = dict(frame=0, last=None, total=0)

    def frame_end(sim):
        state['frame'] += 1
        chk.frame = state['frame']
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)

    def on_pc(pc, sim):
        if pc == PASS:
            now = state['frame'] * FRAME_T + sim.registers[25]
            diff = chk.c['T build'] - chk.c['T original'] + chk.pass_extra
            if state['last'] is not None:
                chk.passes.append((now - state['last'], now - state['last'] + diff - state['diff']))
            state['last'], state['diff'] = now, diff
        chk.on_pc(pc, sim)
    n, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    c.update(pace(chk))
    return (c, ex, chk.states) if collect else (c, ex)


def pace(chk):
    """The pass's time, original over build (1.00 = as the original), mean and the worst third of the run's passes; per mille"""
    ps = [p for p in chk.passes if 0 < p[0] < 30 * FRAME_T]       # not-address: a pause is not a pass
    if not ps:
        return {}
    third = max(1, len(ps) // 3)
    rates = [sum(a for a, _b in ps[i * third:(i + 1) * third]) / max(1.0, sum(b for _a, b in ps[i * third:(i + 1) * third])) for i in range(3)]
    return {'pace per mille, all': round(1000 * sum(a for a, _ in ps) / sum(b for _, b in ps)),
            'pace per mille, worst third': round(1000 * min(rates))}


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    c = getattr(checker, 'chk', checker).c        # looppace hands over verify()'s own variables, `chk` among them
    return c["T original"], c["T build"]


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def state_of(ram, level, turtle):
    from .build import rom48
    m = bytearray(rom48()) + bytearray(ram)
    m[V_LEVEL], m[V_TURTLE] = level, turtle
    # the game's own routines for the colours that change: the chosen turtle's and the level's
    for entry in (S('local.colours.turtle'), S('local.colours.level')):
        sp, back = hwaddr.PRINTER_BUFFER + 240, hwaddr.PRINTER_BUFFER       # not-address: a stack
        m[sp - 2:sp] = back.to_bytes(2, 'little')
        R = [0] * 29
        R[12], R[24] = sp - 2, entry
        m = bytearray(quick_run(m, R, entry, back)[0])
    return m


def regs(mem, pc, ret, L=0, C=0, B=0, A=0):
    """Registers of a call of a place: a return address on a stack of its own"""
    sp = hwaddr.PRINTER_BUFFER + 200        # not-address: a stack
    mem[sp:sp + 2] = ret.to_bytes(2, 'little')
    R = [0x55] * 13 + [0] + [0x55] * 12 + [0, 1, 0]
    R += [0] * (29 - len(R))
    R[15] = (L * 7 + C * 3 + B + pc) & 255      # R with bit 7 either way
    R[0], R[2], R[3], R[7], R[12], R[25], R[24] = A, B, C, L, sp, 0, pc
    return R


def scene(chk, ram, level, turtle, figs, speed=0, ends=(COPY,), spoil=False):
    """A made-up pass: the figures [(pc, picture, column, line)] drawn over the buffer, then the copy"""
    m = state_of(ram, level, turtle)
    chk.step(PASS, regs(m, PASS, 0x8000), bytes(m), speed)              # not-address: any return
    for pc, n, col, line in figs:
        L = n - SMALL + 3 if pc == STREET else n
        R = regs(m, pc, S('local.pass.shown'), L=L, C=col, B=line, A=L)
        chk.step(pc, R, bytes(m))
        if pc != STREET and col < 28 and line < BOTTOM or pc == STREET:
            m = bytearray(quick_run(m, R, pc, S('local.pass.shown'))[0])
    for i, pc in enumerate(ends):
        if spoil and i:             # the game writes a byte of the view between two copies
            m[BUFS + 768] ^= 0xFF             # not-address: a byte inside the view
        chk.step(pc, regs(m, pc, 0x8000), bytes(m))                     # not-address: any return


def unit_tests(patch, states=(), enough=None):
    """All 64 pictures and the street turtle's 8, for all four turtles, at the window's edges, both ways, on levels the recording
    shows and those it does not (0x20, above 0x23), the walkers' level; the other places' hooks. enough: stop at so many failures."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    spots = [(0, 0), (1, 24), (2, 143), (13, 60), (25, 112), (26, 8), (27, 130), (28, 40), (10, 144), (14, 72), (6, 100)]
    k = 0
    for turtle in range(4):
        for level in (1, 13, 32, 36, 47):                               # not-address: levels
            for start in range(0, BIG, 8):
                figs = []
                for j in range(8):
                    col, line = spots[(k + j) % len(spots)]
                    figs.append((PLAIN if (start + j + turtle) % 2 else MIRROR, start + j, col, line))
                figs.append((STREET, SMALL + (k % 8), 0, 0))
                scene(chk, patch.ram, level, turtle, figs, speed=k % 4)
                k += 1
                if full():
                    break
            if full():
                break
        if full():
            break
    for level in (2, 35, 47):                                           # not-address: levels
        scene(chk, patch.ram, level, 1, [(PLAIN, 0, 8, 56), (MIRROR, 50, 14, 72), (PLAIN, 13, 2, 110), (PLAIN, 20, 20, 24)], ends=(COPY, MSG))
        scene(chk, patch.ram, level, 2, [(PLAIN, 3, 10, 60)], ends=(COPY, END))
        scene(chk, patch.ram, level, 3, [(PLAIN, 3, 10, 60)], ends=(COPY, CLEAR))
    for i in range(12):                                                 # the level opening: one figure climbs in, each view copied twice
        scene(chk, patch.ram, 25, i % 4, [(PLAIN, 60, i, 96 - 8 * i)], ends=(COPY, COPY))
    scene(chk, patch.ram, 25, 0, [(PLAIN, 3, 8, 56), (MIRROR, 50, 9, 60)], ends=(COPY, COPY))     # two over each other, copied twice
    for i in range(30):                                                 # many figures, then none: nothing left over
        scene(chk, patch.ram, 1, i % 4, [(PLAIN, (i * 7 + j) % BIG, (j * 3) % 26, (j * 29) % 140) for j in range(14)])
        scene(chk, patch.ram, 1, i % 4, [(PLAIN, i % BIG, 4, 60)] if i % 2 else [])
        if full():
            break
    c, ex = chk.result()
    UNIT_EX.clear()
    UNIT_EX.update(ex)
    return c


def overflow(patch):
    """Two passes of fourteen pictures each, more patterns than there are places, one after the other -> the counter"""
    chk = Checker(patch)
    big = sorted(range(BIG), key=lambda n: -len(patch.art.at[name_of(n)][1]))[:28]      # those of the most sprites
    for i in range(4):
        scene(chk, patch.ram, 1, 0, [(PLAIN, big[(i % 2) * 14 + j], j * 2, (j * 17) % 140) for j in range(14)])
    return chk.result()[0]


def written_between(patch):
    """A view copied twice with a byte written in between -> the checker's count of it (the second copy of an untouched view passes)"""
    chk = Checker(patch)
    scene(chk, patch.ram, 25, 0, [(PLAIN, 60, 4, 64)], ends=(COPY, COPY), spoil=True)
    return chk.result()[0]['the view was written between two copies!']


def plants():
    """{name: (poke, unhook)} of broken builds, one for every hook"""
    return {'no plain figures': ({}, (PLAIN,)), 'no mirrored figures': ({}, (MIRROR,)), 'street turtle left': ({}, (STREET,)),
            'no copy hook': ({}, (COPY,)), 'no new list': ({'neg_new': b'\0\0\0'}, ()), 'sprite line wrong': ({'neg_y': b'\x3c'}, ()),
            'a shown pattern taken': ({'neg_held': b'\0\0'}, ()), 'wrong pattern': ({('neg_pat', 0): b'\x2c'}, ()),
            'no colours of the level': ({('neg_colour', 0): b'\0\0\0\0'}, ()), 'old sprites left': ({'neg_off': b'\xc9'}, ()),
            'clear keeps sprites': ({'neg_clear': b'\0\0\0'}, ()), 'message covered': ({('neg_msg', 0): b'\0\0\0\0'}, ()),
            'end text covered': ({'neg_end': b'\0\0\0'}, ()), 'paper dropped': ({}, ()),
            'the view written between two copies': ({}, ()),
            'the game\'s IX lost': ({'neg_ix': b'\xe1\0'}, ()), 'figures left in the view': ({'neg_restore': b'\0\0\0'}, ()),
            'R off by one, figures': ({'rd_out': bytes([122])}, ()), 'R off by one, into the drawers': ({'rd_in': bytes([120])}, ()),
            'R off by one, into the street turtle': ({'rd_in_small': bytes([120])}, ()),
            'R off by one, copy': ({'rd_copy': bytes([116])}, ()), 'R off by one, pass': ({'rd_pass': bytes([116])}, ()),
            'R off by one, window clear': ({'rd_clear': bytes([116])}, ()), 'R off by one, message': ({'rd_msg': bytes([117])}, ()),
            'R off by one, end text': ({'rd_end': bytes([117])}, ())}


def negative(snap_ram, name, enough=1, run=None):
    """A broken build's unit cases -> the number of failures (more than none: caught)"""
    poke, unhook = plants()[name]
    p = Patch(poke=poke, unhook=unhook, paper=name != 'paper dropped')
    p.set_art(snap_ram[:])
    p.ram = bytes(snap_ram)
    if name == 'the view written between two copies':      # not a broken build: the checker's own rule for the second copy
        return written_between(p)
    if name == 'a shown pattern taken':         # more pictures in two passes than the memory holds: the right build leaves sprites out
        return overflow(p)['upload into a shown pattern!']              # for want of a place, and never writes into one on show
    c = unit_tests(p, enough=enough) if run is None else run(p)
    return sum(v for k, v in c.items() if k.endswith('!'))


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'every sprite against the pattern of the picture the game drew, and every sprite dot against the original drawing, each pass'


def auto(a, z80, name, out, say):
    import copy
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (every figure as ready-made sprites over the scenery)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (PICS, len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex = verify(patch, r, stop=getattr(a, 'quick', None))
        chk = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures'] or not c['copies to the screen']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own)
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d figures, all pictures, four turtles, levels seen and unseen, edges -> %s' % (
            u['figures'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %d plain, %d mirrored, %d street turtles, %d passes; most sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], c['plain figures'], c['mirrored figures'], c['street turtles'],
            c['copies to the screen'], c['most sprites'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            pace (1000 = the original): all %d, worst third %d per mille; drawer T original %d, build %d' % (
            c['pace per mille, all'], c['pace per mille, worst third'], c['T original'], c['T build']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            snap = zt.load_snapshot(z80)
            ram = bytes(snap.banks[5] + snap.banks[2] + snap.banks[0])
            outcomes = {}
            for n in plants():
                outcomes[n] = bool(negative(bytearray(ram), n, enough=3))
                say('Negative  : %s -> %s' % (n, 'caught' if outcomes[n] else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            checked = c['sprite dots compared'] // 64
            vis = (checked, 0, checked)
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
