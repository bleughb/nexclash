"""Fairlight II, main part (The Edge 1986, 128K) - engine 'fairlight_ii': figures on Layer 2 over the game's own clean room.
Facts and decisions: games/fairlight_ii.md; hooks: asm/fairlight_ii_hooks.asm; places: docs/sites/fairlight_ii.json
("register": true; no game address stands in this module).

The game redraws a figure's window dot by dot from masks (its own, things behind, things in front) and the clean room. The build
runs all of that but the last loop: the screen keeps the bare room, and the window goes to Layer 2 from ready coloured pictures.

verify() replays the recording on the original. Every window, every row of the room copy runs twice from the replay's state: the
original's code, and the build's real code on a model of the Next (slots 0 and 1, alternate ROM, speeds). Memory, IX, IY, SP, R and T must be the
original's, the screen must keep the bare room, and Layer 2 must hold what the game's own pages of masks and the original's new screen
say, dot for dot. At the end of every pass the whole view is compared with the original's. The replay goes on with the
registers the build leaves.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, startpics, visiblecheck

GAME = 'fairlight_ii'
T = sitetable.load(GAME)
S = lambda n: T.site(n if n.startswith('start.') else 'local.' + n)
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
PG_HOOK, PG_L2, PG_ART = 24, 32, 38             # not-address: Next pages
TRANS, BLACK, DARK_WHITE = 0xE3, 0x00, 0xB6     # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('start.tail'), 135          # not-address: a length
KINDS = ('player', 'guard', 'skeleton', 'troll', 'monk', 'blob', 'item', 'patch', 'slab', 'table', 'furniture')
PARTS = ('body', 'ink', 'outline')              # the light inside its mask, the black lines, the line of one dot added round it
ENTRY = {(k, p): 16 * (i + 1) + 1 + j for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}     # not-address: 16 entries a kind
FREE = {k: tuple(range(16 * (i + 1) + 4, 16 * (i + 1) + 16)) for i, k in enumerate(KINDS)}            # not-address: free for painting
# one fixed colour a kind for the light inside (never read from the screen): the player bright white, as the original's white man, the others
# in clothes colours that stay calm on the grey and the cyan rooms; things, table, slab, furniture and the patch as the original draws them
BODY = dict(player=0xFF, guard=0xE0, skeleton=0xFF, troll=0x10, monk=0xA2, blob=0x03, item=DARK_WHITE, patch=DARK_WHITE,      # not-address: RRRGGGBB
            slab=DARK_WHITE, table=DARK_WHITE, furniture=DARK_WHITE)
# the line round every figure has the room's paper, as the ULA shows it (PAPER, by paper + 8 x bright): the hooks write the outline entries
# from the room's colour number when it changes; OUTLINE is what they hold before the first window
OUTLINE = {k: DARK_WHITE for k in KINDS}                                                          # not-address: RRRGGGBB
PAPER = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: RRRGGGBB
E_SIZE, E_MAX = 20, 80                          # not-address: the table of pictures: bytes, rows
JP = 0xC3                                       # not-address: an instruction
HOOKS = (('window.own', 'h_own'), ('window.behind', 'h_behind'), ('window.front', 'h_front'), ('window.rows', 'h_rows'),
         ('room.rowend', 'h_room'), ('interrupt.entry', 'h_int'))
# The paging writes, in both builds: OUT (0xFD),A at A = 0x1n is port 0x1FFD on a Next, so the value goes to 0x7FFD itself
PAGING = (('paging.isr', 'h_pg_isr'), ('paging.music', 'h_pg_music'), ('paging.play', 'h_pg_play'), ('paging.bank', 'h_pg_bank'),
          ('paging.load', 'h_pg_load'))
ONLY_PAGING = (('interrupt.entry', 'h_int'),) + PAGING
VIEW = (24, 176, 16, 240)                       # not-address: lines and dots of the view
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
MONO = 'Black and white figures'                # an NXC option, off: palette bytes only
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has 16 palette entries of its own', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture = its number in the kind, in the order of "pictures" in '
                    'docs/profiles/fairlight_ii.json; byte 0 from the left, as the start state holds the picture): [its ink and mask '
                    'bytes, its 8 colours RRRGGGBB; 0 = the figure\'s own colour, 256 = black]. The picture turned round follows by itself.'}
scenery_map = scenerypaint.ula_map              # the room's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def is_fairlight_ii(snap):
    """The unpatched main part's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[snap.port7ffd & 7]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures ---------------------------------------------------------------------------------------------------------
def listed(prof):
    """-> [(kind, number in its kind, address, bytes a line, lines, mirrored)]"""
    out, n = [], collections.Counter()
    for q in prof['pictures']:
        for a in q['at']:
            out.append((q['kind'], n[q['kind']], int(a, 16), q['width'], q['lines'], q['mirrored']))
            n[q['kind']] += 1
    return out


def flip(data, w):
    """A picture's bytes turned left to right, as the game does it in place."""
    turn = lambda b: int('{:08b}'.format(b)[::-1], 2)
    return bytes(turn(b) for i in range(0, len(data), w) for b in reversed(data[i:i + w]))


def dots(data, w, h):
    return [[data[w * y + x // 8] >> 7 - x % 8 & 1 for x in range(8 * w)] for y in range(h)]


RIM_SPECK = 2                   # not-address: light dots; so few, joined to the rim with no black between, are rim as well


def rim_dots(ink, mask):
    """The light rim the game's own masks have outside a picture's black line, from its two bit pictures (dots(); mask 1 = outside).
    -> {(line, dot)}. Rim: (1) a light dot of the mask with the outside right above, below, left or right; (2) a light dot with the
    outside only corner to corner, where one of the two dots between is a dot of (1) that does not sit in a gap of the black line
    (black on two opposite sides of it); (3) then, until nothing changes, a group of RIM_SPECK light dots or fewer that touches rim
    by a side. Every other light dot is enclosed by the black line or part of a lit surface: body."""
    h, w = len(ink), len(ink[0])
    fig = lambda y, x: 0 <= y < h and 0 <= x < w and not mask[y][x]
    black = lambda y, x: fig(y, x) and ink[y][x]
    sides = lambda y, x: ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))
    lit = {(y, x) for y in range(h) for x in range(w) if fig(y, x) and not ink[y][x]}
    gap = {(y, x) for y, x in lit if black(y - 1, x) and black(y + 1, x) or black(y, x - 1) and black(y, x + 1)}
    rim = {(y, x) for y, x in lit if not all(fig(*q) for q in sides(y, x))}
    rim |= {(y, x) for y, x in lit - rim for a in (-1, 1) for b in (-1, 1)
            if not fig(y + a, x + b) and any(q in rim and q not in gap for q in ((y + a, x), (y, x + b)))}
    while True:
        seen, add = set(), set()
        for p in lit - rim:
            if p in seen:
                continue
            group, todo = {p}, [p]
            while todo:
                for q in sides(*todo.pop()):
                    if q in lit and q not in rim and q not in group:
                        group.add(q)
                        todo.append(q)
            seen |= group
            if len(group) <= RIM_SPECK and any(q in rim for d in group for q in sides(*d)):
                add |= group
        if not add:
            return rim
        rim |= add


def pattern(ink, mask, w, h, kind, paint=None):
    """Palette entries with a margin of one dot on every side: 0 nothing, body, ink, outline. The game's masks have a light rim of
    their own outside most of the black line (rim_dots()): those dots are the outline where a black or body dot is right beside them
    (up, down, left, right); farther out or corner to corner they are entry 255, which shows the room and hides what is behind (an
    outline is 1 dot by sides, the owner's rule). Only
    where the figure's edge has no such rim is a dot added beyond it. paint: {(line, byte): [entries]}."""
    ink, mask = dots(ink, w, h), dots(mask, w, h)
    W = 8 * w + 2
    out = [[0] * W for _ in range(h + 2)]
    rim = rim_dots(ink, mask)
    for y in range(h):
        for x in range(8 * w):
            if not mask[y][x]:
                out[y + 1][x + 1] = (((paint or {}).get((y, x // 8)) or [0] * 8)[x % 8]
                                     or ENTRY[kind, 'outline' if (y, x) in rim else PARTS[ink[y][x]]])
    line = ENTRY[kind, 'outline']
    solid = lambda y, x: 0 <= y < h + 2 and 0 <= x < W and out[y][x] not in (0, line, 255)
    for y in range(h + 2):
        for x in range(W):
            if out[y][x] == line and not any(solid(*q) for q in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))):
                out[y][x] = 255                       # not-address: a palette entry, transparent
    for y in range(h + 2):
        for x in range(W):
            if not out[y][x] and any(0 <= b < h + 2 and 0 <= a < W and out[b][a] not in (0, ENTRY[kind, 'outline'], 255)
                                     for b, a in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1))):
                out[y][x] = ENTRY[kind, 'outline']
    return out


def turned(rows):
    return [r[::-1] for r in rows]


def holes(rows, kind):
    """What cannot move only covers what is behind it: entry 255 shows the room."""
    return [[255 if v and v not in (ENTRY[kind, 'outline'], 255) else 0 for v in r] for r in rows]     # not-address: a palette entry


def box(rows):
    cols = [x for x in range(len(rows[0])) if any(r[x] for r in rows)]
    ys = [y for y, r in enumerate(rows) if any(r)]
    return (cols[0], cols[-1] + 1, ys[0], ys[-1] + 1) if cols else (0, 1, 0, 1)


def allot(cmap):
    """A map's colours -> {kind: {colour: entry}}: 12 more a kind, further ones become the nearest."""
    out = {}
    for k in KINDS:
        have = {}
        for key, v in sorted((cmap or {}).items()):
            if key.split(':')[0] == k and key.count(':') == 3:              # not-address: colons of a key
                for c in v[2]:
                    if c and c not in have:
                        rgb = lambda q: (q >> 5, q >> 2 & 7, 2 * (q & 3))
                        if len(have) < len(FREE[k]):
                            have[c] = FREE[k][len(have)]
                        else:
                            have[c] = have[min(have, key=lambda q: sum((i - j) ** 2 for i, j in zip(rgb(q & 255), rgb(c & 255))))]
        out[k] = have
    return out


# ---- the pictures made at start-up (startpics.py): pattern() and holes() said as steps ----------------------------------
# bits of a dot while the rim is found: SOLID black line or body, OUT outside the mask, RIM; the rest are passing marks
SOLID, LEVEL, OUT, GAP, RIM, UPRIGHT, LIT = 128, 64, 16, 8, 4, 2, 1                                  # not-address: bits


def figure_steps(r, a, w, h, kind):
    """The canvas gets what pattern() makes of the picture at a (ink bytes, then mask bytes), without paint."""
    r.size(8 * w + 2, h + 2)
    r.read(1, a + w * h, w, h, x=1, y=1, invert=True)               # inside the mask
    r.read(2, a, w, h, x=1, y=1)                                    # ink
    r.map({0: OUT, 2: OUT, 1: LIT, 3: SOLID})                       # light inside: LIT
    r.near(OUT, OUT | SOLID, RIM)                                   # rim_dots() (1): light beside the outside
    for pair in (((-1, 0), (1, 0)), ((0, -1), (0, 1))):             # in a gap of the black line
        r.beside(SOLID, pair, 2, OUT | SOLID, GAP)
    r.map({LIT | RIM: RIM, LIT | RIM | GAP: RIM | GAP, LIT | GAP: LIT})     # RIM alone: rim of (1) outside a gap
    # (2): light with the outside only corner to corner, one of the two dots between being such a rim dot: that dot then has the
    # outside at its own side (UPRIGHT) or above or below it (LEVEL)
    r.beside(OUT, ((0, -1), (0, 1)), 1, OUT | SOLID | LIT | GAP, UPRIGHT)
    r.beside(OUT, ((-1, 0), (1, 0)), 1, OUT | SOLID | LIT | GAP, LEVEL)
    r.beside(UPRIGHT, ((-1, 0), (1, 0)), 1, OUT | SOLID, RIM)
    r.beside(LEVEL, ((0, -1), (0, 1)), 1, OUT | SOLID, RIM)
    r.keep(0, 0, 8 * w + 2, h + 2, OUT | SOLID | RIM)
    # (3): a group of RIM_SPECK (2) light dots or fewer beside the rim is rim too
    r.places(OUT | SOLID | RIM | 32 | 64 | 1, 0, RIM_SPECK, 32, 64, mark=1)                          # not-address: bits
    r.near(RIM, OUT | SOLID | RIM | 64, GAP)                                                         # not-address: a bit
    r.near(GAP, OUT | SOLID | RIM | GAP | 64, 2)                                                     # not-address: bits
    r.map({SOLID: SOLID | 2, 32: SOLID | 1, 64: SOLID | 1, RIM: RIM, 32 | GAP: RIM, 32 | 2: RIM, OUT: OUT})    # not-address: bits
    r.near(SOLID, SOLID, GAP)                                       # beside the figure: a rim dot and an outside dot are the line
    line = ENTRY[kind, 'outline']
    r.map({SOLID | 1: ENTRY[kind, 'body'], SOLID | 2: ENTRY[kind, 'ink'], RIM: 255, RIM | GAP: line, OUT: 0, OUT | GAP: line})   # not-address: entries


def recipe_of(pictures):
    """[(address, bytes a line, lines, mirrored, kind, place of the first picture, of the second)] -> Recipe; a place: (page, offset)"""
    r = startpics.Recipe(view={0x4000: 5, 0x8000: 2, 0xC000: 1})                                     # not-address: the banks
    for a, w, h, mirrored, kind, one, two in pictures:
        r.mark()
        figure_steps(r, a, w, h, kind)
        for n, (page, at) in enumerate((one, two)):
            if n:
                if mirrored:
                    r.flip()
                else:                                               # holes()
                    r.map({ENTRY[kind, 'body']: 255, ENTRY[kind, 'ink']: 255, ENTRY[kind, 'outline']: 0, 255: 0})    # not-address: entries
            r.dest(page // 2, (page & 1) * PAGE + at)
            r.rect([(0, 0)], 8 * w + 2, h + 2)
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


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Fairlight II figures -> Layer 2 over the game\'s clean room (alternate ROM, one RAM page in slot 1 while a hook draws)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps data there
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM

    def __init__(self, prof=None, outline=True, cmap=None, poke=None, mono=False, paging_only=False):
        """paging_only: the plain conversion, the original with its paging writes sent to 0x7FFD; outline False: no line round the figures; mono: every figure black on dark white, outline too; poke: {label or (label, offset): bytes} for a broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.paging_only = outline, paging_only
        self.mono = mono
        self.cmap = load_colours() if cmap is None and not paging_only else cmap or {}
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.altrom = (y['h_own'], (y['regs'] + 20 + 255) & ~255)        # not-address: the register block's length
        self.sites = [(S(n), T.expected('local.' + n)[:3], bytes((JP,)) + y[s].to_bytes(2, 'little'))
                      for n, s in (ONLY_PAGING if paging_only else HOOKS + PAGING)]
        if paging_only:                 # no Layer 2: nothing to set up, no pictures
            self.name = 'plain conversion (the paging writes sent to port 0x7FFD)'
            self.stub_extra, self.setup_call = b'', None
            self.page = self.code.ljust(PAGE, b'\0')
        self.extra_banks = {}

    def palette(self, extra=None):
        pal = bytearray([TRANS] * 256)
        for (k, p), i in ENTRY.items():
            colour = BLACK if p == 'ink' else DARK_WHITE if self.mono else BODY[k] if p == 'body' else OUTLINE[k]
            pal[i] = TRANS if p == 'outline' and not self.outline else colour
        for have in (extra or {}).values():
            for c, i in have.items():
                pal[i] = BLACK if c > 255 else c - 2 if c == TRANS else c             # not-address: a colour
        return bytes(pal)

    def make(self, peek):
        """The hooks' page and the pictures' pages from the unpatched game."""
        y, page = self.syms, bytearray(PAGE)
        page[:len(self.code)] = self.code
        put = lambda sym, data, off=0: page.__setitem__(slice(y[sym] - ORG + off, y[sym] - ORG + off + len(data)), data)
        extra, art, rows = allot(self.cmap), [bytearray()], []

        def store(p):
            data = bytes(v for r in p for v in r)
            i = next((i for i, q in enumerate(art) if len(q) + len(data) <= PAGE), None)
            if i is None:
                i = len(art)
                art.append(bytearray())
            at = len(art[i])
            art[i].extend(data)
            return PG_ART + i, at
        self.pictures, places = {}, []
        for kind, n, a, w, h, mirrored in listed(self.prof):
            size = w * h
            ink, mask = (bytes(peek(a + k * size + i) for i in range(size)) for k in (0, 1))
            paint = {}
            for (yy, b) in ((yy, b) for yy in range(h) for b in range(w)):
                v = self.cmap.get('%s:%d:%d:%d' % (kind, n, yy, b))
                if v:
                    paint[yy, b] = [extra[kind].get(c, 0) for c in v[2]]
            one = pattern(ink, mask, w, h, kind, paint)
            two = turned(one) if mirrored else holes(one, kind)
            both, back = ink + mask, flip(ink, w) + flip(mask, w)
            test = next((i for i in range(len(both)) if both[i] != back[i]), None) if mirrored else None
            self.pictures[a] = (kind, w, h, one, two, mirrored)
            (p1, s1), (p2, s2) = store(one), store(two)
            places.append((a, w, h, mirrored, kind, (p1, s1), (p2, s2)))
            bx = box(one)
            rows.append((a, bytes((a & 255, a >> 8, 8 * w + 2, h + 2, 16 * (KINDS.index(kind) + 1), p1, s1 & 255, s1 >> 8, p2, s2 & 255,
                                   s2 >> 8, both[test] if test is not None else 0)) + (0xFFFF if test is None else test).to_bytes(2, 'little')
                         + bytes(bx) + bytes((8 * w + 2 - bx[1], 8 * w + 2 - bx[0]))))
        if len(rows) > E_MAX:
            raise ValueError('more pictures than the table has rows')
        def spread(k):                                      # a free place from the picture's own on -> the table, steps in all
            table, steps = bytearray(256), 0                # not-address: places
            for i, (a, _r) in enumerate(rows):
                at = (a & 255) ^ ((a >> 8) * k & 255)
                while table[at]:
                    at, steps = at + 1 & 255, steps + 1
                table[at] = i + 1
            return steps, k, table
        _n, k, table = min(spread(k) for k in range(1, 256))                # not-address: a byte's values
        put('hashk', bytes((k,)), 1)
        put('hash', table)
        put('entries', b''.join(r for _a, r in rows))
        put('pal', self.palette(extra))
        put('paper', bytes(PAPER))
        put('follow', bytes((int(self.outline),)) * len(KINDS))
        self.page = bytes(page)
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        self.places = places
        return self

    def apply(self, snap):
        if not is_fairlight_ii(snap):
            raise ValueError('Not the supported Fairlight II (main part) snapshot')
        n, top = hwaddr.BANK_SIZE, snap.port7ffd & 7
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[1])       # pictures: bank 1, paged whenever the game draws
        for a, old, _new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        if not self.paging_only:
            self.make(bytes(ram).__getitem__)
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2] = (bytes(ram[k * n:k * n + n]) for k in (1, 2))
        self.top = top
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE)}
        if not self.paging_only:
            self.extra_banks.update(self.artbanks())
            # the pictures are made at start-up from the player's own copy; painted colours go behind the recipe
            plain = self.cmap and (lambda peek=bytes(ram).__getitem__: self.unpainted(peek))
            self.start_pictures = StartPictures(recipe_of(self.places), plain)

    def unpainted(self, peek):
        """{bank: bytes} of the picture banks without the colour map"""
        return Patch(self.prof, self.outline, {}, mono=self.mono).make(peek).artbanks()

    def artbanks(self):
        a, n = b''.join(self.art), hwaddr.BANK_SIZE
        a += bytes(-len(a) % n)
        return {PG_ART // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, first, files = True, None, {}
    for suffix, what, p in (('', 'Plain     ', Patch(paging_only=True)), ('_sprites', 'Sprites   ', Patch()),
                            ('_sprites_nooutline', 'No outline', Patch(outline=False)),
                            ('_sprites_bw', 'Black/white', Patch(mono=True))):
        f = os.path.join(str(out), name + suffix + '.nex')
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or (None if p.paging_only else p)
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    toggles = dict(figoutline.toggle(files['_sprites_nooutline']))
    toggles[MONO] = {'logic': False, 'what': 'every figure black lines on dark white, the line round it in the room\'s colour',
                     'default': files['_sprites_bw'], 'loading': None, 'colours': {}}
    toggles['Original look'] = {'logic': False, 'what': 'the original\'s own drawing on the screen, without the line round the figures',
                                'default': files[''], 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files['_sprites'], 'plain': files[''], 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: registers, paging and every RAM byte 0x4000-0xFFFF the
    snapshot's own (patched places included) but the tail's dead bytes."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[s.port7ffd & 7])
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad + run_check(nex, s.pc)


def run_check(nex, pc):
    """The first interrupts from the start: no paging write of the game may go to a port the Next takes as 0x1FFD (address
    lines 15-12 = 0001). Such a write leaves the music's bank unpaged and the game never starts. The boot model pages on the
    exact ports only, so the ports are watched here."""
    from . import nextboot, pacerun
    seen = []
    try:
        sim, _st = pacerun.converted_sim(nex, pc, sysrom=nextboot.system_rom3()[0])
        inner = sim.tracer
        write = inner.write_port

        def watch(regs, port, value, *x):
            if port & 0xF002 == 0x1000:                     # not-address: port 0x1FFD on a Next
                seen.append((port, value))
            return write(regs, port, value, *x)
        inner.write_port = watch
        pacerun.run(sim, 4, st=_st)
    except (ValueError, RuntimeError) as e:
        return [(False, 'the game does not run from its start', str(e)[:120])]
    bad = [(p, v) for p, v in seen if p & 0xFF == 0xFD and p >> 8 == v]        # the game's own OUT (0xFD),A, not the stub's
    return [(False, 'a paging write goes to the port the Next takes as 0x1FFD', hex(bad[0][0]), len(bad))] if bad else []


def planted_start(z80, out):
    """A build whose paging writes are left as the game's own (the build that never started on a Next): run_check must say so."""
    from . import z80tonex as zt
    p, f = Patch(paging_only=True), os.path.join(str(out), 'planted_paging.nex')
    p.sites = []
    zt.convert(str(z80), f, None, True, quiet=True, patch=p)
    try:
        return any('0x1FFD' in str(b) for b in run_check(f, zt.Z80Snapshot(str(z80)).pc))
    finally:
        os.remove(f)


# ---- painting -----------------------------------------------------------------------------------------------------------
def _peek(have):
    """The banks of a build or a snapshot -> the memory the game draws from."""
    ram = bytes(hwaddr.BANK_SIZE) + bytes(have[5]) + bytes(have[2]) + bytes(have[1])
    return ram.__getitem__


def colour_identity(peek):
    b = hashlib.md5()
    for kind, n, a, w, h, _m in listed(load_profile()):
        b.update(repr((kind, n, w, h, bytes(peek(a + i) for i in range(2 * w * h)))).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'fairlight-ii-bytes-1: kind:picture:line:byte', 'inputs': b.hexdigest(),
            'geometry': None}


def nex_peek(nex):
    """A built .nex -> its memory with bank 1, the pictures' bank, at 0xC000."""
    from . import recolour as rc
    return _peek(rc.banks(nex))


# the colours a "figures" section names, 1-15: 1 = the kind's own light, 2 = its black, 3 = its outline's own, then black, white, dark white,
# red, orange, yellow, green, dark green, cyan, blue, magenta, dark magenta
PAINTS = (None, BLACK, None, BLACK, 0xFF, DARK_WHITE, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xE7, 0xA2)         # not-address: RRRGGGBB


def _hook_bank(nex):
    from . import recolour as rc
    bank, y = bytearray(rc.banks(nex).get(PG_HOOK // 2) or b''), Patch(cmap={}).syms
    at = y['pal'] - ORG
    if not bank or bank[at] != TRANS or bank[at + ENTRY['player', 'ink']] == TRANS or bank[at + 255] != TRANS:           # not-address: entries
        raise ValueError('not a Fairlight II sprite build')
    return bank, at


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: every kind's light, ink and outline are palette entries of its own."""
    from . import figpaint, recolour as rc
    bank, at = _hook_bank(nex)
    follow = Patch(cmap={}).syms['follow'] - ORG
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        for name, part in (('body', 'body'), ('inside', 'ink'), ('outline', 'outline')):
            if name in rule:
                own = {1: BODY[k], 3: OUTLINE[k]}.get(rule[name])                                # not-address: a paint's number
                new = own if own is not None else PAINTS[rule[name] - 1] if rule[name] else None
                bank[at + ENTRY[k, part]] = new if new is not None else TRANS if part == 'outline' else BLACK
                if part == 'outline':                       # its own colour (3) is the room's: the hooks go on writing it
                    bank[follow + KINDS.index(k)] = int(rule[name] == 3)                          # not-address: a paint's number
    return rc.splice(nex, {PG_HOOK // 2: bytes(bank)})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only pictures, their places and the palette change."""
    from .recolour import splice
    bank, at = _hook_bank(nex)
    p = Patch(outline=bank[at + ENTRY['player', 'outline']] != TRANS, mono=bank[at + ENTRY['player', 'body']] == DARK_WHITE,
              cmap=cmap).make(nex_peek(nex))
    banks = p.artbanks()
    banks[PG_HOOK // 2] = p.page + bytes(bank[PAGE:])
    out, changed = splice(nex, banks)
    kinds = {'%s:%d' % (k, n): (w, h) for k, n, _a, w, h, _m in listed(p.prof)}

    def hit(key):
        k = key.split(':')
        z = kinds.get(':'.join(k[:2]))
        return len(k) == 4 and z and k[2].isdigit() and k[3].isdigit() and int(k[2]) < z[1] and int(k[3]) < z[0]            # not-address: a small number
    used = sum(1 for k in cmap if hit(k))
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- the machines -------------------------------------------------------------------------------------------------------
RIX, RIY, RSP, RI, RR, RPC, RT = 8, 10, 12, 14, 15, 24, 25      # not-address: SkoolKit's register numbers
MAIN = tuple(range(12)) + tuple(range(16, 24))          # AF, BC, DE, HL, IX, IY and the second set
CMP = (10, 11, RSP, RI, RR)                             # IY, SP, I, R: the game loads the rest anew behind a window (the replay goes on with the build's)
STOPAT = 0x5BFC                                         # not-address: a return address of a unit case, never run
ALL = 0x10000                                           # not-address: 64K
FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with
P = {k: S(k) for k in ('window.own', 'window.start', 'window.rows', 'room.rowend', 'room.row', 'room.start', 'interrupt.entry', 'interrupt.rest',
                       'pass.start', 'pass.end', 'records', 'limits', 'var.number', 'var.flags', 'var.wide', 'buffer.room', 'free.list', 'var.colour', 'var.copy')}
REC = 20                                                # not-address: bytes of a record


def _np():
    import numpy
    return numpy


class Mem(list):
    """64K; a write to slot 0 or 1 is lost while the ROM stands there."""
    nx = None

    def __setitem__(self, a, v):
        if a.__class__ is int and a < hwaddr.SCREEN and self.nx is not None and self.nx.slot[a >> 13] == 0xFF:       # not-address: a small number
            self.nx.c['a hook writes into the ROM: lost on the machine!'] += 1
            return
        list.__setitem__(self, a, v)


class Next(hooklib.NextModel):
    def __init__(self, sim, pages, music=None, **k):
        self.pages, self.slot, self.shows, self.music = pages, [0xFF, 0xFF], True, music         # not-address: the ROM
        hooklib.NextModel.__init__(self, sim, fast=FAST28, **k)
        self.l2_colours, self.l2_at = bytearray(256), 0
        sim.memory.nx = self

    def put(self, s, v):
        m = self.sim.memory
        if v == self.slot[s]:
            return
        z = slice(s * PAGE, s * PAGE + PAGE)
        if self.slot[s] != 0xFF:                            # not-address: a RAM page: what was written stays
            self.pages[self.slot[s]] = list.__getitem__(m, z)
        p = ('rom', s) if v == 0xFF else v                  # not-address: the ROM
        if p not in self.pages:
            self.c['an unknown page in slot %d!' % s] += 1
            return
        list.__setitem__(m, z, self.pages[p])
        self.slot[s] = v

    def nextreg(self, reg, v):
        if reg in (hwaddr.NR_MMU0, hwaddr.NR_MMU0 + 1):
            self.put(reg - hwaddr.NR_MMU0, v)
        elif reg == 0x40:                                   # not-address: the palette's place
            self.l2_at = v
        elif reg == 0x41:                                   # not-address: a colour, the place moves on
            self.l2_colours[self.l2_at], self.l2_at = v, self.l2_at + 1 & 255
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.shows = bool(value & 2)
            if value & ~2:
                self.c['Layer 2 is mapped!'] += 1
        elif port & 0xF002 == 0x1000:                       # not-address: port 0x1FFD on a Next, whatever a 128K makes of it
            self.c['a paging write the Next takes as port 0x1FFD!'] += 1
        elif not port & 0x8002:                             # not-address: the 128K's paging port
            self.put(0, 0xFF)                               # not-address: what the write does on the Next
            self.put(1, 0xFF)                               # not-address: a small number
            if self.music is not None:                      # bank 3 while the music plays, then bank 1 again
                m, n = self.sim.memory, 3 * hwaddr.BANK_SIZE
                now = m[n:ALL]
                m[n:ALL] = self.music[0]
                self.music = [now]
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


class Machine:
    """The original (patch None) or the build, from the same memory and registers."""

    def __init__(self, patch, mem, speed=0, music=None):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch, self.caller = patch, speed
        m = Mem(list(rom[:hwaddr.BANK_SIZE]) + list(mem[hwaddr.SCREEN:ALL]))
        self.sim = (Simulator if patch is None else rw_simulator())(m, dict())
        self.sim.low_writes = patch is not None
        self.mem, self.R, self.nx, self.bad = self.sim.memory, self.sim.registers, None, []
        if patch is not None:
            lo, hi = patch.altrom
            alt = list(rom[ORG:lo]) + list(patch.page[lo - ORG:hi - ORG]) + list(rom[hi:ORG + PAGE])
            pages = {PG_L2 + i: [0] * PAGE for i in range(6)}
            pages.update({PG_ART + i: list(p) for i, p in enumerate(patch.art)})
            pages.update({('rom', 0): list(rom[:PAGE]), ('rom', 1): alt, PG_HOOK: list(patch.page)})
            m[ORG:ORG + PAGE] = alt
            self.nx = Next(self.sim, pages, speed=speed, music=[list(music)] if music else None)
            self.y = patch.syms
            self.nx.l2_colours[:] = patch.page[patch.syms['pal'] - ORG:][:256]
            self.own = None

    def load(self, mem, regs):
        m = self.mem
        m[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            for a, _o, new in self.patch.sites:
                m[a:a + 3] = list(new)
            if self.own:                                    # the hooks' lists in the game's free bytes
                m[P['free.list']:P['free.list'] + 64] = self.own             # not-address: their length

    def var(self, name, n=1):
        a, nx = self.y[name] - ORG, self.nx
        p = self.mem[ORG:ORG + PAGE] if nx.slot[1] == PG_HOOK else nx.pages[PG_HOOK]
        v = sum(p[a + i] << 8 * i for i in range(n))
        return v - 0x10000 if n == 2 and name == 'v_debt' and v > 0x7FFF else v                     # not-address: a signed word

    def interrupt(self):
        R, ops, m = self.R, self.sim.opcodes, self.mem
        sp, back = R[RSP], R[RPC]
        fast = self.nx.slot[1] == PG_HOOK
        R[RSP] = sp - 2 & 0xFFFF                            # not-address: 16 bits
        m[R[RSP]], m[R[RSP] + 1] = back & 255, back >> 8
        R[RPC] = P['interrupt.entry']
        for _n in range(400000):                            # not-address: an instruction budget
            if R[RPC] == back and R[RSP] == sp:
                break
            if R[RPC] == P['interrupt.rest'] + 2 and fast and self.nx.nr[7] & 3 != self.caller:
                self.bad.append('interrupt: the music plays at speed %d' % (self.nx.nr[7] & 3))
            ops[m[R[RPC]]]()
        else:
            self.bad.append('interrupt: the handler does not come back')

    def run(self, stop, sp=None, limit=4000000, inject=None):
        """On to one of the places stop with this stack pointer -> T at 3.5 MHz, or None."""
        R, ops, m, nx = self.R, self.sim.opcodes, self.mem, self.nx
        t0 = nx.now() if nx else R[RT]
        for n in range(limit):
            pc = R[RPC]
            if pc in stop and (sp is None or R[RSP] == sp):
                self.steps = n
                return (nx.now() if nx else R[RT]) - t0
            if n == inject:
                self.interrupt()
            ops[m[pc]]()
        return None

    def picture(self):
        """Layer 2: 192 x 256 palette entries."""
        np, nx = _np(), self.nx
        nx.put(0, 0xFF)                                     # not-address: the page in slot 0 is written back
        return np.array([nx.pages[PG_L2 + i] for i in range(6)], np.uint8).reshape(192, 256)


ROW = [((y & 0xC0) << 5) | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)]          # not-address: the screen's lines


def lit(mem, base):
    np = _np()
    a = np.array(mem[base:base + hwaddr.SCREEN_SIZE], np.uint8)
    return np.unpackbits(a[np.array(ROW)[:, None] + np.arange(32)], axis=1).astype(bool)


def grown(a):
    b = a.copy()
    b[1:] |= a[:-1]
    b[:-1] |= a[1:]
    b[:, 1:] |= a[:, :-1]
    b[:, :-1] |= a[:, 1:]
    return b


def rim_model(data, w, h):
    """The verify's own reading of a picture's bytes as they lie in memory (ink, then mask; w bytes a line): -> (figure, rim), bool
    arrays h x 8w. Says what rim_dots() says, worked out apart from it."""
    np = _np()
    a = np.unpackbits(np.array(data, np.uint8).reshape(2, h, w), axis=2).astype(bool)
    ink, fig = np.pad(a[0] & ~a[1], 2), np.pad(~a[1], 2)
    lit, at = fig & ~ink, lambda q, y, x: np.roll(q, (-y, -x), (0, 1))          # at(q, y, x)[p] = q[p + (y, x)]
    sides = ((-1, 0), (1, 0), (0, -1), (0, 1))
    beside = lambda q: np.logical_or.reduce([at(q, *d) for d in sides])
    rim = lit & beside(~fig)
    open_ = rim & ~(at(ink, -1, 0) & at(ink, 1, 0)) & ~(at(ink, 0, -1) & at(ink, 0, 1))
    for y in (-1, 1):
        for x in (-1, 1):
            rim = rim | lit & ~at(fig, y, x) & (at(open_, y, 0) | at(open_, 0, x))
    while True:
        rest = lit & ~rim
        n = rest & beside(rest)                                                  # not alone
        one = rest & ~n
        two = n & (sum(at(rest, *d).astype(int) for d in sides) == 1)
        two = two & beside(two)                                                  # two that only have each other
        reach = one | two
        add = reach & beside(rim) | two & beside(two & beside(rim))
        if not add.any():
            return fig[2:-2, 2:-2], rim[2:-2, 2:-2]
        rim = rim | add


class Pair:
    """The original and the build side by side; the truth is the original's own masks and its new screen."""

    def __init__(self, patch, mem, speed=0, music=None):
        self.patch, self.a, self.b = patch, Machine(None, mem), Machine(patch, mem, speed, music)
        self.c, self.why = collections.Counter(), []
        self.times, self.worst = [0, 0.0], [0, 0]
        self.kind = {a: q[0] for a, q in patch.pictures.items()}
        self.roomed = False                     # a room's view has been copied: the outline has its paper from then on

    def fail(self, what, info=''):
        self.why.append((what, info))

    def record(self, mem, a):
        r = mem[a:a + REC]
        pic = r[4] | r[5] << 8
        return dict(at=a, x=r[0], y=r[1], w=r[2], h=r[3], pic=pic, kind=self.kind.get(pic), moves=r[12] & 15 != 1 and r[16] & 31 != 0,
                    hidden=bool(r[16] & 0x20))              # not-address: bit 5

    def memory(self, sp, screen=()):
        """Every byte the same but the patched places, the hooks' lists, what lies under the stack and the screen lines given."""
        a, b = self.a.mem, self.b.mem
        if a[hwaddr.SCREEN:ALL] == b[hwaddr.SCREEN:ALL]:
            return
        skip = {s + i for s, _o, _n in self.patch.sites for i in range(3)} | set(range(P['free.list'], P['free.list'] + 64))    # not-address: a small number
        d = [i for i in range(hwaddr.SCREEN, ALL) if a[i] != b[i] and i not in skip and not sp - 40 <= i < sp and i not in screen]
        if d:
            self.fail('memory differs', '%d: %s' % (len(d), ['%04X %02X %02X' % (i, a[i], b[i]) for i in d[:4]]))

    def ends(self, ta, tb, sp):
        A, B = self.a, self.b
        for r in CMP:
            if A.R[r] != B.R[r]:
                self.fail('register differs', '%s: %02X %02X' % ({RR: 'R', RSP: 'SP', RI: 'I'}.get(r, 'IY'), A.R[r], B.R[r]))
        if B.nx.slot != [0xFF, 0xFF] or B.nx.nr[7] & 3 != B.caller:             # not-address: the ROM
            self.fail('the hook leaves other pages or another speed', (list(B.nx.slot), B.nx.nr[7] & 3))
        for k in [k for k in B.nx.c if k.endswith('!')]:
            self.fail(k.rstrip('!'))
            del B.nx.c[k]
        self.why += [(w, '') for w in B.bad]
        B.bad = []
        self.times[0] += ta
        self.times[1] += tb
        over = tb - ta
        self.worst = [min(self.worst[0], over), max(self.worst[1], over)]
        B.own = B.mem[P['free.list']:P['free.list'] + 64]                       # not-address: their length

    def window(self, regs, mem, inject=None):
        np, A, B = _np(), self.a, self.b
        A.load(mem, regs)
        B.load(mem, regs)
        was = B.picture()
        sp = regs[RSP]
        back = mem[sp] | mem[sp + 1] << 8
        own = self.record(mem, regs[RIX] << 8 | regs[RIX + 1])
        ta = A.run((P['window.rows'], back))
        drawn = A.R[RPC] == P['window.rows']
        loop = A.run((back,), sp + 2) if drawn else 0
        tb = B.run((back,), sp + 2, inject=inject)
        if ta is None or loop is None or tb is None:
            return self.fail('a window does not end', (ta, loop, tb))
        now = B.picture()
        self.memory(sp, range(hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE))
        if B.mem[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE] != mem[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE]:
            self.fail('the build draws on the screen')
        self.ends(ta + loop, tb, sp)
        c = self.c
        c['windows'] += 1
        c['figure hidden'] += own['hidden']
        if self.why and self.why[-1][0] == 'register differs':
            self.why[-1] = (self.why[-1][0], '%s; %s, x %d, cuts %02X %02X %02X %02X, lists %d %d' % (
                self.why[-1][1], own['kind'], own['x'], A.mem[S('smc.left')], A.mem[S('smc.right')], A.mem[S('smc.behind')],
                A.mem[S('smc.shift')], B.mem[P['free.list'] + 2], B.mem[P['free.list'] + 3]))
        if own['kind'] is None:
            self.fail('a picture that is not in the table', '%04X' % own['pic'])
        if not drawn:
            c['windows out of view'] += 1
            if (now != was).any():
                self.fail('dots change without a window')
            return own
        if abs(4 * B.var('v_want', 2) - loop) > 3 and not inject:
            self.fail('the loop\'s time is worked out wrong', (4 * B.var('v_want', 2), loop))
        # the game's masks over the view
        m, w = A.mem, own['w'] // 8
        page = lambda k: S('page.front') + 256 * k
        lo, right, left, top = m[P['limits']:P['limits'] + 4]
        first, y0, y1 = 191 - own['y'] - 3, 191 - min(own['y'] + 3, top), 191 - max(own['y'] + 3 - own['h'] - 5, lo)
        x0, x1 = max(own['x'], left), min(own['x'] + own['w'], right + 1)
        z = (slice(y0, y1 + 1), slice(x0, x1))
        rows, cols = np.arange(y0, y1 + 1) - first, (np.arange(x0, x1) >> 3) - (own['x'] >> 3)
        cell = mem[hwaddr.ATTR + 12 * 32 + 16]
        if self.roomed and (cell ^ cell >> 3) & 7:          # not-address: ink and paper differ: the figures show
            shade = PAPER[cell >> 3 & 15] if self.patch.outline else TRANS
            got = {B.nx.l2_colours[ENTRY[k, 'outline']] for k in KINDS}
            if got != {shade}:
                self.fail('the outline has not the room\'s paper', 'cell %02X, want %02X, entries %s' % (cell, shade, sorted(got)))
        at = rows[:, None] * (w + 1) + cols[None, :] & 255
        bit = 7 - (np.arange(x0, x1) & 7)
        mask = [(np.array(m[page(k):page(k) + 256], np.uint8)[at] >> bit & 1).astype(bool) for k in range(4)]
        front, mine = mask[0], ~mask[1] & ~mask[0]
        behind = mask[1] & ~front & mask[2] if m[P['var.flags']] & 2 else np.zeros_like(front)
        bare = ~front & ~mine & ~behind
        s, clean, e, before = lit(m, hwaddr.SCREEN)[z], lit(m, P['buffer.room'])[z], now[z], was[z]
        part = e & 15
        n = lambda q: int(q.sum())

        def want(what, q):
            if q.any():
                yy, xx = np.argwhere(q)[0]
                self.fail(what, '%d dots, first %d,%d entry %02X (%s)' % (n(q), x0 + xx, y0 + yy, e[yy, xx], own['kind']))
        base = 16 * (KINDS.index(own['kind']) + 1) if own['kind'] else 0
        lists, near = self.lists(m, own), {}
        gone = front & (before & 0xF0 == base) & (e == 0)   # the figure's own dots from before the thing came in front
        want('dots behind a thing in front change', front & (e != before) & ~gone)
        c['own old dots under a thing in front, gone'] += n(gone & (before != 0))
        if own['kind'] and not any(r['kind'] == own['kind'] and r['moves'] for r in lists['front']):
            want('own old dots under a thing in front stay', front & (e & 0xF0 == base))
        for r in lists['front'] + [own]:                    # whose outline may show here
            if r['moves'] and r['kind'] and not (r is own and own['hidden']):
                near.setdefault(16 * (KINDS.index(r['kind']) + 1) + 3, []).append(r)
        line = np.zeros_like(front)
        for v in near:
            line |= e == v
        # the figure's own rim, from the bytes of its picture as they lie in memory now
        yy, xx = np.ix_(np.arange(y0, y1 + 1) - (191 - own['y']), np.arange(x0, x1) - own['x'])
        rimmed, far = np.zeros_like(front), np.zeros_like(front)
        if own['kind']:
            size = w * own['h']
            fig, rim_of = rim_model([m[own['pic'] + i] for i in range(2 * size)], w, own['h'])
            inside = (yy >= 0) & (yy < own['h']) & (xx >= 0) & (xx < 8 * w)
            at_ = (np.clip(yy, 0, own['h'] - 1), np.clip(xx, 0, 8 * w - 1))
            rimmed = inside & rim_of[at_]
            far = rimmed & (inside & ~grown(fig & ~rim_of)[at_])     # no black or body dot beside it: see-through
            want('the picture\'s mask is not the game\'s', ((inside & fig[at_]) != ~mask[1]) & (not own['hidden']))
        if own['moves']:                                    # the line round a thing in front lies over the figure
            over = grown(front) & (part == 3) & np.isin(e, [v for v, rs in near.items() if any(r is not own for r in rs)])
            want('the figure\'s own dots', mine & ~over & ~far & (e != np.where(s, base + 2, np.where(rimmed, base + 3, base + 1))))
            if not any(r['kind'] == own['kind'] for r in lists['front'] + lists['behind']):
                want('a rim dot away from the figure is coloured', mine & ~over & far & (e & 0xF0 == base))
        if own['moves'] and not own['hidden']:
            ring = grown(~mask[1]) & mask[1] & ~front
            want('the outline', ring & grown(~mask[1] & ~front & ~rimmed) & ((part != 3) | (e == 0)))
            if not any(r['kind'] == own['kind'] for r in lists['front'] + lists['behind']):      # its line would look the same
                edge = np.zeros_like(front)
                edge[[0, -1]] = edge[:, [0, -1]] = True
                want('a second line round the figure', ring & ~edge & ~grown(~mask[1] & (front | ~rimmed)) & (e == base + 3))
            line |= ring & (part == 3)
            c['outline dots'] += n(ring)
        kinds = {16 * (KINDS.index(r['kind']) + 1) for r in lists['behind'] if r['kind'] and r['moves']}
        hole = behind & (e & 0xF0 == 0xF0) | behind & (e == 0)                              # not-address: entries
        want('a dot behind the figure is of nobody there', behind & ~hole & ~line & ~np.isin(e & 0xF0, sorted(kinds)))
        body = behind & ~hole & ~line
        odd = body & (part != np.where(s, 2, 1))
        c['dots of things that cover each other, ink from under the mask'] += n(odd & s)
        want('a thing behind has a wrong dot', odd & ~s & (part != 3))
        c['room dots in front of a thing behind'] += n(hole)
        c['... that differ from the room'] += n(hole & (s != clean))
        lining = {b + 3 for b in kinds}
        want('dots where the room is bare', bare & ~line & (e != 0) & (e != 255) & ~np.isin(e, sorted(lining)))      # not-address: an entry
        out = now != was
        out[z] = False
        want_out = out & ((now != 0) | (was & 0xF0 != base))
        if want_out.any():
            self.fail('dots outside the window change', '%d (%s)' % (n(want_out), own['kind']))
        c['rests cleared'] += n(out)
        c['own dots compared'] += n(mine)
        c['dots of things behind compared'] += n(behind)
        c['dots behind things in front'] += n(front)
        c['visible colour cells'] += n(np.add.reduceat(np.add.reduceat(mine, np.arange(0, mine.shape[0], 8), 0),
                                                       np.arange(0, mine.shape[1], 8), 1) > 0)
        return own

    def lists(self, m, own):
        a = P['free.list']
        b = self.b.mem
        get = lambda n, at: [self.record(m, b[at + 2 * i] | b[at + 2 * i + 1] << 8) for i in range(n)]
        return dict(behind=get(b[a + 2], a + 4), front=get(b[a + 3], a + 34))              # not-address: the lists' places

    def room(self, regs, mem):
        A, B, np = self.a, self.b, _np()
        A.load(mem, regs)
        B.load(mem, regs)
        was, sp, stop = B.picture(), regs[RSP], (P['room.row'], P['room.rowend'] + 5)
        ta, tb = A.run(stop, sp + 2), B.run(stop, sp + 2)
        if ta is None or tb is None or A.R[RPC] != B.R[RPC]:
            return self.fail('a row of the room does not end', (ta, tb))
        for r in MAIN:
            if A.R[r] != B.R[r] and r != 1:
                self.fail('register differs behind a row of the room', '%d: %02X %02X' % (r, A.R[r], B.R[r]))
        self.memory(sp)
        self.ends(ta, tb, sp)
        now, de = B.picture(), regs[4] << 8 | regs[5]
        row = ((de >> 11 & 3) << 3 | de >> 5 & 7) - 1 if hwaddr.SCREEN <= de < hwaddr.ATTR + 256 else -1       # not-address: a third
        if row < 0 and de >= hwaddr.ATTR:
            row = 23                                        # not-address: the last row
        z = np.zeros((192, 256), bool)
        if row >= 0:
            x = 8 * (de & 31)
            z[8 * row:8 * row + 8, x:x + 8 * mem[S('room.wide')]] = True
        self.c['rows of the room'] += 1
        self.roomed = self.roomed or mem[S('room.wide')] == 28 and mem[P['var.copy']] & 1        # not-address: the view's cells
        self.c['... with dots on them'] += bool((was[z] != 0).any())
        if (now[z] != 0).any() or (now[~z] != was[~z]).any():
            self.fail('Layer 2 behind a row of the room', '%d, %d dots' % ((now[z] != 0).sum(), (now[~z] != was[~z]).sum()))

    def whole(self, mem):
        """The end of a pass: the view as the build shows it against the original's screen."""
        np, e, c = _np(), self.b.picture(), self.c
        z = (slice(VIEW[0], VIEW[1]), slice(VIEW[2], VIEW[3]))
        s, clean, e = lit(mem, hwaddr.SCREEN)[z], lit(mem, P['buffer.room'])[z], e[z]
        pal = self.patch.palette()
        see = np.array([p != TRANS for p in pal])[e]
        dark = np.where(see, np.array([p == BLACK for p in pal])[e], clean)
        off = dark != s
        there = np.zeros((192, 256), bool)
        count = mem[S('var.number') - 3] - 7                # not-address: the game counts from 7
        for i in range(max(0, count)):
            r = self.record(mem, P['records'] + REC * i)
            if r['kind'] and not r['hidden'] and r['moves']:
                y = 190 - r['y']
                there[max(0, y):max(0, y + r['h'] + 2), max(0, r['x'] - 1):r['x'] + r['w'] + 1] = True
        there = there[z]
        c['passes'] += 1
        c['view: outline over the room or a figure'] += int((off & (e & 15 == 3)).sum())
        c['view: rests the original leaves, here gone'] += int((off & ~there & ~see).sum())
        c['view: other dots'] += int((off & there & (e & 15 != 3)).sum())
        c['view: other dots at most'] = max(c['view: other dots at most'], int((off & there & (e & 15 != 3)).sum()))
        c['view: figure dots where no figure stands'] += int((see & ~there).sum())
        return off, there, see


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples, states of windows for the unit cases, the Pair)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}

    class H:
        frame, pair, last, then = 0, None, 0, None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory

        def flat(h):
            m = getattr(h.mem, 'memory', None)              # a 128K's memory: the four banks in place
            return [b for k in m[:4] for b in k] if m else list(h.mem)

        def take(h):
            for what, info in h.pair.why:
                c[what + '!'] += 1
                if len(ex[what]) < 4:                       # not-address: examples kept
                    ex[what].append((h.frame, info))
            h.pair.why = []

        def on_desync(h, *a):
            c['the replay lost its track!'] += 1

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            if h.then and pc == h.then[0] and h.R[RSP] == h.then[1]:
                for r, v in zip(MAIN, h.then[2]):           # the replay goes on with the build's registers
                    h.R[r] = v
                h.then = None
            last, h.last = h.last, pc
            if pc in inter and not 0 < pc - last < 3 and last not in inter and last < P['interrupt.entry']:
                c['jump into a patched instruction!'] += 1
            if pc not in (P['window.own'], P['room.rowend'], P['pass.end']):
                return
            mem = h.flat()
            if h.pair is None:
                patch.make(mem.__getitem__)
                h.pair = Pair(patch, mem)
            if pc == P['window.own']:
                if collect and len(states) < collect and h.pair.c['windows'] % 23 == 1:     # not-address: a stride
                    banks = getattr(h.mem, 'banks', None)
                    states.append((list(h.R), mem, list(banks[3]) if banks else None))
                h.pair.window(h.R, mem)
                sp = h.R[RSP]
                h.then = (mem[sp] | mem[sp + 1] << 8, sp + 2, [h.pair.b.R[r] for r in MAIN])
            elif pc == P['room.rowend']:
                h.pair.room(h.R, mem)
            else:
                h.pair.whole(mem)
            h.take()

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        c.update(h.pair.c)
    return c, dict(ex), states, h.pair


def hook_times(checker):
    """(the original's time, the build's) in all windows and room rows so far (nexclash.looppace)."""
    return tuple(checker.pair.times) if checker.pair else (0, 0)


# ---- unit cases -----------------------------------------------------------------------------------------------------------------
# (bytes a line, dots shifted, cut on the left, on the right, with a thing behind): every way through the replaced loop that two
# recorded plays (this part's and the first part's, the same code) took
WAYS = ((2, 0, 0, 0, 0), (2, 0, 0, 0, 1), (2, 0, 0, 1, 0), (2, 0, 0, 1, 1), (2, 2, 0, 0, 0), (2, 2, 0, 0, 1), (2, 2, 0, 1, 0),
        (2, 2, 0, 1, 1), (2, 4, 0, 0, 0), (2, 4, 0, 0, 1), (2, 6, 0, 0, 0), (2, 6, 0, 0, 1), (2, 6, 0, 1, 1), (3, 0, 0, 0, 0),
        (3, 0, 0, 0, 1), (3, 0, 0, 1, 0), (3, 0, 0, 1, 1), (3, 0, 1, 0, 0), (3, 1, 0, 0, 0), (3, 1, 0, 0, 1), (3, 2, 0, 0, 0),
        (3, 2, 0, 0, 1), (3, 2, 0, 1, 0), (3, 2, 1, 0, 0), (3, 3, 0, 0, 0), (3, 4, 0, 0, 0), (3, 4, 0, 0, 1), (3, 4, 0, 1, 0),
        (3, 4, 1, 0, 0), (3, 4, 1, 0, 1), (3, 5, 0, 0, 0), (3, 5, 0, 0, 1), (3, 6, 0, 0, 0), (3, 6, 0, 0, 1), (3, 6, 0, 1, 0),
        (3, 6, 0, 1, 1), (3, 6, 1, 0, 0), (3, 7, 0, 0, 0), (5, 0, 0, 0, 0), (5, 0, 0, 1, 0), (5, 1, 0, 0, 0), (5, 1, 0, 0, 1),
        (5, 1, 0, 1, 1), (5, 2, 0, 0, 0), (5, 3, 0, 0, 0), (5, 3, 0, 0, 1), (5, 3, 0, 1, 1), (5, 4, 0, 0, 0), (5, 4, 0, 1, 0),
        (5, 5, 0, 0, 0), (5, 5, 0, 0, 1), (5, 5, 0, 1, 0), (5, 5, 1, 0, 0), (5, 6, 0, 0, 0), (5, 7, 0, 0, 0), (5, 7, 0, 0, 1))
SHAPES = {2: ('monk', 0), 3: ('player', 0), 5: ('table', 0)}


class Bench:
    """A place of the game's memory with records of our own; windows run through the game's own code from its start."""

    def __init__(self, patch, state, speed=0):
        self.regs, self.mem = list(state[0]), list(state[1])
        self.pair = Pair(patch, self.mem, speed, state[2])
        self.pic = {(q[0], q[1]): q[2:5] for q in listed(patch.prof)}
        for i in range(16):                                 # not-address: Layer 2 empty; no room copy is needed first
            self.mem[P['free.list'] + i] = 0

    def put(self, i, who, x, y, front=None, still=False, hidden=False):
        """Record i; y: lines from below; front True / False: in front of record 0 or behind it."""
        a, w, h = self.pic[who]
        g = {None: (60, 60, 60), True: (30, 90, 30), False: (90, 60, 60)}[front]            # places in the room, as the game compares them
        self.mem[P['records'] + REC * i:P['records'] + REC * i + REC] = [
            x, y, 8 * w, h, a & 255, a >> 8, *g, 10, 10, 10, 0, 0, 0, 0, (0 if still else 16) | (0x20 if hidden else 0), 0, 0, 0]    # not-address: a record

    def draw(self, i, count, inject=None):
        """Record i's window with count records in the table."""
        m, R = self.mem, list(self.regs)
        at, sp = P['records'] + REC * i, R[RSP] - 2
        m[S('var.number')], m[S('var.number') - 3] = 7 + i, 6 + count                       # not-address: the game counts from 7, to the last one
        m[sp], m[sp + 1] = STOPAT & 255, STOPAT >> 8
        R[6], R[7], R[RSP], R[RPC] = at >> 8, at & 255, sp, S('window.begin')
        A = self.pair.a
        A.load(m, R)
        if A.run((P['window.own'],)) is None:
            return self.pair.fail('the window does not begin')
        out = self.pair.window(list(A.R), list(A.mem[:ALL]), inject)
        m[S('page.front'):S('page.front') + 1024] = A.mem[S('page.front'):S('page.front') + 1024]               # not-address: four pages
        return out

    def row(self, row, more=False):
        """A row of the view's cells copied from the clean room, as the game's copier leaves it."""
        R, n = list(self.regs), row + 1
        de = hwaddr.SCREEN + (n >> 3 << 11 | (n & 7) << 5) + 2                              # not-address: the screen's rows
        R[4], R[5], R[6], R[7], R[RPC] = de >> 8, de & 255, (de >> 8) + (P['buffer.room'] - hwaddr.SCREEN >> 8), de & 255, P['room.rowend']         # not-address: a small number
        sp = R[RSP] = self.regs[RSP] - 2
        self.mem[sp], self.mem[sp + 1], self.mem[S('room.wide')] = 0, 1 + more, 28              # not-address: rows left, cells
        self.pair.room(R, self.mem)


def unit_tests(patch, states, few=False):
    """-> Counter: cases by name, '... FAIL!' and '  why' lines. few: stop at the first failure (a negative control)."""
    c = collections.Counter()

    class Enough(Exception):
        pass

    def done(name, b):
        if b.pair.why:
            c[name + ' FAIL!'] += 1
            c['  %s: %s %s' % ((name,) + b.pair.why[0])] += 1
            b.pair.why = []
            if few:
                raise Enough
        else:
            c[name] += 1
    try:
        _cases(patch, states, done, few)
    except Enough:
        pass
    return c


def _cases(patch, states, done, few):
    np = _np()
    st = states[0]
    y0 = 80                                                 # not-address: a line from below
    # every way through the loop, at four heights: free, cut above, cut below, over a third of the screen
    for w, shift, left, right, behind in WAYS:
        b = Bench(patch, st)
        x = 8 + shift if left else {2: 224, 3: 216, 5: 200}[w] + 8 + shift if right else 96 + shift           # not-address: dots
        b.put(1, ('slab', 0) if w == 5 else ('player', 1), x - 4 if not left else 14, y0 + 3, False)
        for y in (y0,) if few else (y0, 176, 40, 130):      # not-address: heights
            b.put(0, SHAPES[w], x, y)
            b.mem[P['records'] + REC + 1] = min(y + 3, 165)
            b.draw(0, 1 + behind)
            m = b.pair.a.mem
            got = (w, 7 - m[S('smc.shift')], int(m[S('smc.left')] == 0), int(m[S('smc.right')] == 0), int(m[S('smc.behind')] == 0))
            if y == y0 and got != (w, shift, left, right, behind):
                b.pair.fail('the case is another way', (got, (w, shift, left, right, behind)))
            done('way through the loop', b)
    # every picture, as it stands and turned round; what cannot move behind and in front
    for who, (a, w, h) in Bench(patch, st).pic.items():
        kind, _w, _h, _one, _two, mirrored = patch.pictures[a]
        for turn in (False, True) if mirrored else (False,):
            b = Bench(patch, st)
            if turn:
                size = w * h
                b.mem[a:a + 2 * size] = list(flip(bytes(b.mem[a:a + size]), w) + flip(bytes(b.mem[a + size:a + 2 * size]), w))
            b.put(0, who, 99, 100)                          # not-address: a place
            b.draw(0, 1)
            done('picture, turned round' if turn else 'picture', b)
            if few and turn:
                break
    b = Bench(patch, st)
    b.put(0, ('player', 0), 99, 100)
    b.put(1, ('guard', 0), 105, 104, False)
    b.put(2, ('table', 0), 90, 90, True)
    b.put(3, ('furniture', 0), 101, 110, True, still=True)
    for n in (1, 2, 3, 4):
        b.draw(0, n)
        done('things behind and in front', b)
    for i, n in ((1, 2), (0, 2)):
        b.draw(i, n)
        done('things behind and in front', b)
    # a thing that comes in front of a figure's old dots; one of its own kind keeps them
    for who in (('table', 0), ('furniture', 0), ('player', 2)):
        b = Bench(patch, st)
        b.put(0, ('player', 0), 99, 100)
        b.draw(0, 1)
        b.put(1, who, 97, 98, True, still=who[0] == 'furniture')
        b.draw(0, 2)
        done('comes in front', b)
    # more things than the lists hold
    b = Bench(patch, st)
    b.put(0, ('player', 0), 99, 100)
    for i in range(1, 26):                                  # not-address: records
        b.put(i, ('item', i % 5), 95 + i, 100 - i % 7, i % 3 == 0)
    b.draw(0, 13)
    done('many things', b)
    b.draw(0, 26)
    b.pair.why = [q for q in b.pair.why if q[0] not in ('a thing behind has a wrong dot', 'a dot behind the figure is of nobody there',
                                                        'the loop\'s time is worked out wrong') or few]
    done('more things than a list holds', b)
    # a hidden figure takes its old dots along; a long step leaves none
    b = Bench(patch, st)
    b.put(0, ('player', 0), 99, 100)
    b.draw(0, 1)
    b.put(0, ('player', 0), 99, 100, hidden=True)
    b.draw(0, 1)
    if (b.pair.b.picture() != 0).any():
        b.pair.fail('a hidden figure is still there')
    done('hidden figure', b)
    for dx, dy in ((9, 0), (-9, 0), (0, 11), (0, -11), (40, 40), (-7, 5)):
        b = Bench(patch, st)
        b.put(0, ('player', 0), 99, 100)
        b.draw(0, 1)
        b.put(0, ('player', 3), 99 + dx, 100 + dy)
        b.draw(0, 1)
        e = b.pair.b.picture()
        q = Bench(patch, st)
        q.put(0, ('player', 3), 99 + dx, 100 + dy)
        q.draw(0, 1)
        seen = lambda p: np.where(p == 255, 0, p)           # not-address: both entries show nothing
        if (seen(e) != seen(q.pair.b.picture())).any():
            b.pair.fail('dots stay behind after a long step', (dx, dy, int((seen(e) != seen(q.pair.b.picture())).sum())))
        done('long step', b)
    # a row of the room takes the dots away, and only there
    b = Bench(patch, st)
    b.put(0, ('player', 0), 99, 100)
    b.draw(0, 1)
    for row in range(8, 18):                                # not-address: rows of cells
        b.row(row, row < 17)                                # not-address: a row of cells
        done('row of the room', b)
    if (b.pair.b.picture() != 0).any():
        b.pair.fail('dots stay over a new room')
    done('row of the room', b)
    # ink = paper: figures are gone with the room's lines, and come back
    b = Bench(patch, st)
    b.put(0, ('player', 0), 99, 100)
    keep = b.mem[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE]
    for cell, shown in ((0x38, True), (0x3F, False), (0x00, False), (0x78, True), (0x28, True)):               # not-address: colours
        b.mem[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE] = [cell] * hwaddr.ATTR_SIZE
        b.draw(0, 1)
        if b.pair.b.nx.shows != shown:
            b.pair.fail('figures and a room without lines', '%02X' % cell)
        done('ink and paper alike', b)
    b.mem[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE] = keep
    # a new room's colour: the line round the figures takes its paper when the view is copied
    b = Bench(patch, st)
    for cell in (0x28, 0x38, 0x78):                                                                     # not-address: colours
        b.mem[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE] = [cell] * hwaddr.ATTR_SIZE
        b.mem[P['var.colour']], b.mem[P['var.copy']] = cell, 1
        b.row(8)                                            # not-address: a row of cells
        b.put(0, ('player', 0), 99, 100)
        b.draw(0, 1)
        done('outline in the room\'s paper', b)
    b.mem[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE] = keep
    # the caller's speed; an interrupt anywhere in the hooks
    for speed in (1, 2, 3):
        b = Bench(patch, st, speed)
        b.put(0, ('player', 0), 99, 100)
        b.draw(0, 1)
        done('caller\'s speed', b)
    if st[2]:
        q = Bench(patch, st)
        q.put(0, ('player', 0), 99, 100)
        q.put(1, ('guard', 0), 105, 104, False)
        q.draw(0, 2)
        steps, good = q.pair.b.steps, q.pair.b.picture()
        for k in range(2 if few else 24):                   # not-address: places
            b = Bench(patch, st)
            b.put(0, ('player', 0), 99, 100)
            b.put(1, ('guard', 0), 105, 104, False)
            b.draw(0, 2, inject=int(steps * (2 * k + 1) / (4 if few else 48)))              # not-address: a share
            b.pair.why = [w for w in b.pair.why if w[0] not in ('register differs', 'memory differs')]        # the music's own bytes and fetches
            if (b.pair.b.picture() != good).any():
                b.pair.fail('an interrupt spoils the picture', k)
            done('interrupt in the hooks', b)


def negative_patches():
    """-> [(name, broken build)]: each must be caught by the unit cases."""
    poke = lambda **k: Patch(cmap={}, poke={n.replace('__', '.'): v for n, v in k.items()})
    y = Patch(cmap={}).syms
    nop = bytes(1)
    shifted = Patch(cmap={})
    make = shifted.make

    def one_line(peek):
        make(peek)
        a = shifted.syms['entries'] - ORG
        p = bytearray(shifted.page)
        p[a + 6] = p[a + 6] + 26 & 255                      # not-address: the first picture begins a line later
        shifted.page = bytes(p)
        return shifted
    shifted.make = one_line
    code = Patch(cmap={}).code
    at = lambda name: y[name] - ORG
    out = [('the mask of things in front is not read', poke(eight__neg_front=b'\xAF')),
           ('the turned picture is not used', Patch(cmap={}, poke={('thing.neg_turn', 1): b'\x01'})),
           ('hidden figures are drawn', Patch(cmap={}, poke={('f_rows.neg_hidden', 4): b'\0\0'})),
           ('old dots stay', poke(rests__neg_rest=b'\x18')),
           ('old dots stay in front of a thing', poke(eight__neg_under=b'\x18')),
           ('a new room keeps the old figures', Patch(cmap={}, poke={('f_room.neg_wipe', 7): b'\xAF'})),
           ('figures stay in a room without lines', poke(shades__neg_ink=b'\0\0')),
           ('the outline keeps its first colour', poke(rim__neg_rim=b'\x18')),
           ('pages are not put back behind an interrupt', poke(h_int__neg_int=b'\0\0\0\0')),
           ('a picture one line off', shifted)]
    def rimmed(change):
        """A build whose pictures are coloured with another rim: change(rim, lit mask dots) -> the dots to colour as rim."""
        p = Patch(cmap={})
        build_ = p.make

        def other(peek):
            global rim_dots
            keep = rim_dots
            rim_dots = lambda ink, mask: change(keep(ink, mask), {(y, x) for y in range(len(ink)) for x in range(len(ink[0]))
                                                                  if not mask[y][x] and not ink[y][x]})
            try:
                return build_(peek)
            finally:
                rim_dots = keep
        p.make = other
        return p
    out.append(('a rim dot in the body\'s colour', rimmed(lambda rim, lit: set(sorted(rim)[1:]))))
    out.append(('the rule eats the lit surfaces, the coat with them', rimmed(lambda rim, lit: lit)))
    # the loop's fetches: R off by one; its time: a byte's 58 T for things behind left out
    i = code.index(bytes((0xD6, 8, 0xAA, 0xE6, 0x7F)), at('f_rows'))         # not-address: SUB 8, XOR D, AND 0x7F
    out.append(('R is one off', Patch(cmap={}, poke={('f_rows', i - at('f_rows') + 1): b'\x07'})))
    i = code.index(bytes((0xED, 0x35, 58, 0)), at('f_rows'))                 # not-address: ADD DE,58
    out.append(('the time of things behind is left out', Patch(cmap={}, poke={('f_rows', i - at('f_rows') + 2): nop})))
    return out


# ---- auto ---------------------------------------------------------------------------------------------------------------
STATE_FRAMES = 1500                             # not-address: a short run takes its states from here
VIS_METHOD = 'the original\'s own masks and new screen, dot for dot'
VIS_ZERO = 'every dot of every figure drawn is compared with its kind\'s own entry'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on Layer 2, the screen keeps the bare room)' % GAME)
    ok, _p = build(z80, out, name, say)
    say('Colours   : black lines; the light inside one fixed colour a kind, things and furniture dark white; the line round every figure in '
        'the room\'s paper; option "%s"' % MONO)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})
        c, ex, states, pair = verify(patch, r, stop=quick, collect=4)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not states:
            states = verify(Patch(cmap={}), r, stop=STATE_FRAMES, collect=1)[2]
        if not quick and not c['own dots compared']:
            fails['no figure compared: nothing verified'] = 1
        ready = lambda q: q.make(states[0][1].__getitem__)
        u = unit_tests(ready(patch), states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {nm: any(k.endswith('FAIL!') for k in unit_tests(ready(q), states, few=True)) for nm, q in negative_patches()}
        caught['the paging writes are not sent to 0x7FFD'] = planted_start(z80, out)
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  '):
                say('           %s' % k[:240])
        cells = c['visible colour cells'] or (quick and u['picture'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, cells, VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d windows, %d passes, %d figure dots -> %s' % (
            os.path.basename(str(r)), c['frames'], c['windows'], c['passes'], c['own dots compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair and pair.times[1]:
            say('            time of the windows: %.4f of the original; one window %d T shorter to %d T longer' % (
                pair.times[0] / pair.times[1], -pair.worst[0], pair.worst[1]))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'windows', 'passes', 'own dots compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
