"""Saboteur! (Durell 1985, 48K): the ninja, the guard, the dog and what is thrown as hardware sprites over the game's own scenery.
Facts and design: games/saboteur.md; hooks: asm/saboteur_hooks.asm; the game's places: docs/sites/saboteur.json (no game address
stands in this module).

One cell compositor draws the play area: for each marked cell of 30 x 17 it stacks five cell maps (background, player, dog, guard,
foreground) into one cell. The build turns the three figure layers' "empty cell" JR Z into JR (the screen gets the scenery alone) and
shows the pass's figures behind it as ready-made pictures: every picture is known (14 of the player, 15 of the guard, 5 of the dog, 20
thrown cells), made here from the game's own cells at build time, both ways round, as 4-bit tiles in pages of the .nex: 1 body, 2 the
lines inside, 3 the outline, 4-15 free for painting. The foreground cuts them cell by cell. What the figures' cells took in the
original is waited out.

Verify: the original and the patched code from the same recorded state at every patched place: registers, memory, the bare scenery,
the time, and the sprite layer dot for dot against the figures taken from the game's own cell maps (never from the build's lists or
tiles), which in turn must give the original's own screen when they are laid on the bare scenery.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, startauto, startpics, visiblecheck

GAME = 'saboteur'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, LIB_PAGE = 26, 28    # not-address: the asm's PG_HOOK, PG_LIB
LIST_PAGE, PLANE_PAGE = 27, 38  # not-address: the asm's PG_LIST, PG_PLANE
LISTS_AT = 0x2000               # not-address: the lists' page stands at slot 1
PLANE_BYTES = 128               # not-address: a tile's two planes of 64 bytes, found as the tile is
ROOM_END = 0x3D00               # not-address: end of the 48K ROM's free bytes
COLS, ROWS = 30, 17             # not-address: the cell maps' size
CELLS = COLS * ROWS
NONE = 0xFF                     # a map's empty cell
FIRST_THROWN, THROWN = 200, 20  # not-address: the thrown things' cell codes

ENTRY = S('local.compose.entry')
CALL1, CALL2 = S('local.compose.call1'), S('local.compose.call2')
STAMP, TEXT, WAIT = S('local.stamp.end'), S('local.text.wait'), S('local.wait.entry')
MENU, WON = S('local.menu.clear'), S('local.won.clear')
SKIPS = (S('local.layer1.skip'), S('local.layer2.skip'), S('local.layer3.skip'))
MAPS = (S('local.map.layer1'), S('local.map.layer2'), S('local.map.layer3'))
FLAGS = (S('local.mirror.flag1'), S('local.mirror.flag2'), S('local.mirror.flag3'))
BIG, SMALL, FRONT = S('local.gfx.masked'), S('local.gfx.small'), S('local.gfx.fg')
POSE, PLACE, THINGS = S('local.player.pose'), S('local.player.pos'), S('local.thrown.table')
HOOKS = ((CALL1, 'local.compose.call1', 'e_empty'), (CALL2, 'local.compose.call2', 'e_comp'), (STAMP, 'local.stamp.end', 'e_stamp'),
         (TEXT, 'local.text.wait', 'e_text'), (MENU, 'local.menu.clear', 'e_menu'), (WON, 'local.won.clear', 'e_won'))
NAMES = {CALL1: 'room changes', CALL2: 'passes', STAMP: 'stamps', TEXT: 'texts', MENU: 'menus', WON: 'last pages'}
JUMP = S('local.layers.jump')    # its operand leads past dog and guard on a room's first pass
INTERIORS = ()                  # every patched instruction keeps its length and its operand's place
CMP = hooklib.CMP               # all but R (no LD A,R in the game: 0x5B00-0xFFFF searched for ED 5F), T, MEMPTR


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_saboteur(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

KINDS = ('ninja', 'guard', 'dog', 'thrown_white', 'thrown_cyan', 'thrown_red')
BODY, INSIDE, OUTLINE = 1, 2, 3                 # palette entries, the same in every kind's row
ROLES = (BODY, INSIDE, OUTLINE)
# RRRGGGBB. Body: the ink of the walls, black, is the figures' own; what is thrown brings its ink (white, cyan, red). Lines: in the
# original the wall's paper; one fixed colour each: dark white for the ninja, the yellow of most walls for guard and dog.
DARK_WHITE, YELLOW = 0xB6, 0xD8                 # not-address: colours
COLOURS_OF = {'ninja': (0x00, DARK_WHITE, DARK_WHITE), 'guard': (0x00, YELLOW, YELLOW), 'dog': (0x00, YELLOW, YELLOW),
              'thrown_white': (0xFF, 0x00, 0x00), 'thrown_cyan': (0x1F, 0x00, 0x00), 'thrown_red': (0xE0, 0x00, 0x00)}
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15: the computer's colours
CELL_T = {0: (2830, 2030), 1: (3053, 2253), 2: (3053, 2253)}    # 3.5 MHz T of a figure's cell in the compositor: layer -> mirrored, as drawn
THING_T = {'thrown_white': (2964, 2164), 'thrown_cyan': (2923, 2123), 'thrown_red': (2902, 2102)}
LINE_T = 224                                    # not-address: T a line of a 48K frame


def thing_kind(code):
    return 'thrown_white' if code < 216 else 'thrown_cyan' if code < 218 else 'thrown_red'      # not-address: the compositor's CP n


def poses(get):
    """[(kind, number, address, columns, rows, cell codes, graphics, layer)] of every picture; thrown: address = cell code."""
    row = lambda a, n: [get(a + i) for i in range(n)]
    swap = dict(zip(row(S('local.guard.cells'), 38)[::2], row(S('local.guard.cells'), 38)[1::2]))
    big = [(a, row(a, 42)) for a in (S('local.pics.player') + 42 * i for i in range(13))]
    looks, turn = T.expected('local.look.swap'), {}         # standing he looks round: three cells change, at one address
    for i in range(0, 24, 8):
        turn[looks[i + 1] | looks[i + 2] << 8] = looks[i + 4]
    at = next(k for k, (a, _c) in enumerate(big) if a <= min(turn) < a + 42)
    here = big[at][0]
    two = sorted((big[at][1], [c ^ turn.get(here + i, 0) for i, c in enumerate(big[at][1])]))
    big[at] = (here, two[0])
    big.append((here, two[1]))
    dead = S('local.pics.guard.dead')
    out = [('ninja', i, a, 6, 7, c, BIG, 0) for i, (a, c) in enumerate(big)]
    out += [('guard', i, a, 6, 7, [swap.get(c, c) for c in q], BIG, 2) for i, (a, q) in enumerate(big + [(dead, row(dead, 42))])]
    dogs = [S('local.pics.dog') + 12 * i for i in range(4)] + [S('local.pics.deaddog')]
    out += [('dog', i, a, 4, 3, row(a, 12), SMALL, 1) for i, a in enumerate(dogs)]
    return out + [(thing_kind(c), c - FIRST_THROWN, c, 1, 1, [c], BIG, 0) for c in range(FIRST_THROWN, FIRST_THROWN + THROWN)]


def counting(role):
    """The dots that take outline and inside with them when covered: the body's, and those beside an outline or inside dot that
    touches no body dot (it has nothing else to belong to)."""
    np = _np()
    far = (role > BODY) & ~near(role == BODY, True)
    return (role == BODY) | (role > 0) & near(far, True)


def dots(get, codes, cols, gfx, back=False):
    """Cells as dots -> (solid, ink); back: every byte turned round, as the original's mirror does."""
    np = _np()
    rows = len(codes) // cols
    solid, ink = np.zeros((8 * rows, 8 * cols), bool), np.zeros((8 * rows, 8 * cols), bool)
    for i, c in enumerate(codes):
        if c == NONE:
            continue
        b = np.array([get(gfx + 16 * c + k) for k in range(16)], np.uint8)
        d, m = (np.unpackbits(b[k::2, None], axis=1).astype(bool) for k in (0, 1))
        if back:
            d, m = d[:, ::-1], m[:, ::-1]
        y, x = 8 * (i // cols), 8 * (i % cols)
        solid[y:y + 8, x:x + 8], ink[y:y + 8, x:x + 8] = ~m | d, d
    return solid, ink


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


def look(solid, ink):
    """Dots with a free margin round them -> 0 nothing, 1 body (the ink), 2 lines inside, 3 the outline: the drawing's own edge, and
    beside the body wherever the drawing has none (up, down, left, right). Gaps the drawing leaves open stay open."""
    np = _np()
    out = np.zeros(solid.shape, np.uint8)
    out[solid] = INSIDE
    out[solid & ~ink & near(~solid, True)] = OUTLINE
    out[~solid & near(ink, False)] = OUTLINE
    out[ink] = BODY
    return out


class Art:
    """Every picture both ways round, cut into tiles, with the list the hook reads. cmap: a painted map (recolour)."""

    def __init__(self, get, lists_at, segments, cmap=None):
        np = _np()
        self.tiles, self.at, self.lists, self.tables, self.boxes = [], {}, bytearray(), {k: [] for k in ('ninja', 'guard', 'dog', 'thrown')}, {}
        self.planes = []            # what the hook trims by: each tile's dots that count when covered, and its body's
        used = set()
        for kind, n, addr, cols, rows, codes, gfx, layer in poses(get):
            thing = cols == 1
            mx, my = (4, 4) if thing else (8, 4)            # not-address: dots of margin, left and above
            solid, ink = dots(get, codes, cols, gfx)
            pad = lambda a: np.pad(a, ((my, my), (mx, mx)))
            box = look(pad(solid), pad(ink))
            roles = box.copy()                  # before any paint
            cellwise = pad(np.array([c != NONE for c in codes]).reshape(rows, cols).repeat(8, 0).repeat(8, 1))
            counts = counting(roles) & cellwise
            self.boxes[kind, n] = box
            for (y, b), v in ((k[2:], v) for k, v in (cmap or {}).items() if k[:2] == (kind, n)):
                part = box[y, 8 * b:8 * b + 8]
                part[:] = np.where((np.array(v) > 0) & (part > 0), v, part)
                used.add((kind, n, y, b))
            lists = []
            for back in (True, False):
                img = box[:, ::-1] if back else box
                around, hide = (np.pad(a[:, ::-1] if back else a, 16) for a in (roles == BODY, counts))
                cells = [codes[cols * (i // cols) + (cols - 1 - i % cols if back else i % cols)] for i in range(len(codes))]
                first = next(i for i, c in enumerate(cells) if c != NONE)
                t = (THING_T[kind] if thing else CELL_T[layer])[0 if back else 1]
                body = []
                for ty in range(box.shape[0] // 16):
                    for tx in range(box.shape[1] // 16):
                        q = img[16 * ty:16 * ty + 16, 16 * tx:16 * tx + 16]
                        if not q.any():
                            continue
                        cell = (-COLS - 1) if thing else (2 * ty - 1) * COLS + 2 * tx - 1
                        body.append((40 - mx + 16 * tx, 40 - my + 16 * ty, cell, len(self.tiles)))
                        self.tiles.append((q[:, 0::2] << 4 | q[:, 1::2]).tobytes())
                        win = (slice(16 * ty + 15, 16 * ty + 33), slice(16 * tx + 15, 16 * tx + 33))
                        hid, bm = hide[win], around[win]
                        ys, xs = hid.nonzero()                      # -> which of the 3 x 4 cells by the tile hold such dots
                        col = (xs - 1 + 4) // 8 + 1 if thing else (xs - 1 + 8) // 8
                        cells_ = sum(1 << v for v in set(((ys + 3) // 8 * 4 + col).tolist()))
                        first_ = np.packbits(hid, axis=1).tobytes() + cells_.to_bytes(2, 'little')
                        self.planes.append(first_.ljust(PLANE_BYTES // 2, b'\0')
                                           + np.packbits(bm, axis=1).tobytes().ljust(PLANE_BYTES // 2, b'\0'))
                self.at['%s:%d%s' % (kind, n, 'LR'[not back])] = ('at', [(x - 40 + mx, y - 40 + my, p) for x, y, _c, p in body])
                lists.append(lists_at + len(self.lists))
                word = lambda v: (v & 0xFFFF).to_bytes(2, 'little')             # not-address: 16 bits
                self.lists += (word(first // cols * COLS + first % cols) + bytes((cells[first],))
                               + word(round(sum(c != NONE for c in codes) * t * 16 / LINE_T)) + bytes((16 * KINDS.index(kind),))
                               + word(segments[1 if thing else 0]) + bytes((len(body),))
                               + b''.join(bytes((x, y)) + word(c) + word(p) for x, y, c, p in body))
            self.tables['thrown' if thing else kind].append(([] if thing else [addr]) + lists)
        left = set(cmap or {}) - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))

    def table(self, k):
        return b''.join(v.to_bytes(2, 'little') for e in self.tables[k] for v in e) + (b'' if k == 'thrown' else b'\0\0')


def rgb9(c):
    return bytes((c, 1 if c & 3 else 0))


def palette():
    return b''.join(rgb9(c) for k in KINDS for c in (0, *COLOURS_OF[k], *FREE))


class Patch:
    name = 'Saboteur! figures -> hardware sprites (the compositor draws the scenery alone; ready-made pictures)'
    uses_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap = prof or load_profile(), cmap
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        parts = {k: (bytearray.fromhex(h[k]), y[o]) for k, o in (('rom', 'ROM_ORG'), ('code', 'code'), ('setup', 'SETUP_ORG'))}

        def put(at, data):
            for b, org in parts.values():
                if org <= at < org + len(b):
                    b[at - org:at - org + len(data)] = data
                    return
            raise ValueError('no such place in the hooks')
        put(y['v_menu'] + 1, T.expected('local.menu.clear')[1:3])
        put(y['v_won'] + 1, T.expected('local.won.clear')[1:3])
        put(y['colours'], palette())
        for k, v in (poke or {}).items():
            put(y[k] if isinstance(k, str) else y[k[0]] + k[1], v)
        code, self.stub_extra, self.rom_code = bytes(parts['code'][0]), bytes(parts['setup'][0]), bytes(parts['rom'][0])
        expand = bytearray(1024)                    # not-address: 4 x 256: which nibbles of a pair of dots stay
        for v in range(256):
            for k in range(4):
                two = v >> 6 - 2 * k & 3
                expand[256 * k + v] = (0xF0 if two & 2 else 0) | (0x0F if two & 1 else 0)
        self.code, self.expand = code, bytes(expand)
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROOM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, T.expected(n)[:3], b'\xcd' + y[e].to_bytes(2, 'little'))
                      for a, n, e in HOOKS if a not in unhook]
        self.sites += [(a, b'\x28', b'\x18') for a in SKIPS if a not in unhook]          # JR Z,e -> JR e
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, get):
        y = self.syms
        self.art = art = Art(get, LISTS_AT, (y['s_figure'], y['s_thrown']), self.cmap)
        page = bytearray(self.code)
        for k, t in (('ninja', 't_player'), ('guard', 't_guard'), ('dog', 't_dog'), ('thrown', 't_thrown')):
            data = art.table(k)
            page[y[t]:y[t] + len(data)] = data
        if len(page) > y['HSTACK'] - y['STACKROOM'] or len(art.lists) > PAGE:
            raise ValueError('the lists or the code do not fit: %d, %d bytes' % (len(art.lists), len(page)))
        page = page.ljust(y['EXPAND'], b'\0') + self.expand
        self.pages = {HOOK_PAGE: bytes(page.ljust(PAGE, b'\0')), LIST_PAGE: bytes(art.lists).ljust(PAGE, b'\0')}
        for first, data in ((LIB_PAGE, b''.join(art.tiles)), (PLANE_PAGE, b''.join(art.planes))):
            for i in range((len(data) + RAM - 1) // RAM * 2):
                self.pages[first + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
            if len(data) > PAGE * (PLANE_PAGE - LIB_PAGE):
                raise ValueError('too many tiles: %d bytes' % len(data))

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Saboteur patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Saboteur dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]
        self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'], keep=GAME, plain=self.cmap and (lambda: self.unpainted(View.memory)))

    def unpainted(self, memory):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        p = Patch(self.prof)
        p.set_art(memory.__getitem__)
        return {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/saboteur_colours.json'         # a painted colour map; none yet: the colours above
TILE_BANKS, TILES = 5, 538                              # not-address: banks of tiles from LIB_PAGE on; tiles in them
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
    for _k, _n, _a, _c, _r, codes, gfx, _l in poses(peek):
        d.update(bytes(codes) + bytes(peek(gfx + 16 * c + i) for c in codes if c != NONE for i in range(16)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'saboteur-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Saboteur sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the tiles made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their tiles (figpaint): KIND:numberL as it goes left, KIND:numberR as drawn."""
    return _build_of(nex).art.at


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
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
    good = startpics.told(path, patch, say) and good
    return good, patch


# ---- the verifier: what the screen must show, from the game's own maps ---------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's (the hook's KFAST / 16)
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
AREA = (slice(8, 8 + 8 * ROWS), slice(8, 8 + 8 * COLS))         # lines and dots of the play area on the screen
SCRATCH = frozenset(range(ENTRY - 10, ENTRY)) | {S('local.mirror.read') + 19}     # the compositor's cell in hand; its mirror's own operand
TEXT_CELLS = ((2, 7, 15), (4, 5, 20))   # row, column, cells of the end's two lines, in the maps
MOST_SPRITES = 64               # not-address: a half
MANY = 170                      # not-address: marked cells from which the compositor runs at the game's clock (the hook's MANY)
OWE_MOST = 3 * 312 * 224        # not-address: T of work the hook carries over at most (its OWEMOST lines)


def figure_layers(v):
    """[(kind, role of each dot of the play area, the dots that count when covered)] of the game's maps in drawing order, before
    the foreground; and the raw layers."""
    np = _np()
    out, raw = [], []
    get = lambda a: int(v[a])
    for k, (mp, gfx, flag) in enumerate(zip(MAPS, (BIG, SMALL, BIG), FLAGS)):
        codes, back = v[mp:mp + CELLS].astype(int), v[flag] == 0
        if (codes == NONE).all() or k and int(v[JUMP]) | int(v[JUMP + 1]) << 8 != S('local.layer2.start'):
            continue
        solid, ink = dots(get, codes.tolist(), COLS, gfx, back)
        if k == 0:                              # where the background's code is 0xFF the original leaves this layer out
            hidden = (v[S('local.map.bg'):][:CELLS] == NONE).reshape(ROWS, COLS).repeat(8, 0).repeat(8, 1)
        else:
            hidden = np.zeros_like(solid)
        raw.append((solid & ~hidden, ink))
        groups = {}
        for i in (codes != NONE).nonzero()[0].tolist():
            thing = k == 0 and FIRST_THROWN <= codes[i] < FIRST_THROWN + THROWN
            groups.setdefault((thing_kind(codes[i]), i) if thing else (('ninja', 'dog', 'guard')[k], -1), []).append(i)
        for (kind, _i), cells in sorted(groups.items(), key=lambda g: g[0][1]):
            own = np.zeros((ROWS, COLS), bool)
            own.reshape(-1)[cells] = True
            own = np.pad(own.repeat(8, 0).repeat(8, 1), 1)
            full = look(np.pad(solid, 1) & own, np.pad(ink, 1) & own)[1:-1, 1:-1]
            out.append((kind, np.where(hidden, 0, full), counting(full) & own[1:-1, 1:-1]))
    return out, raw


def lets_through(v, text=False):
    """The dots of the play area at which the foreground shows what is behind it."""
    np = _np()
    o = np.ones((8 * ROWS, 8 * COLS), bool)
    for i, c in enumerate(v[S('local.map.fg'):][:CELLS].tolist()):
        if c != NONE:
            b = v[FRONT + 17 * c:][:16]
            y, x = 8 * (i // COLS), 8 * (i % COLS)
            o[y:y + 8, x:x + 8] = np.unpackbits((b[::2] & ~b[1::2])[:, None], axis=1).astype(bool)
    for y, x, n in TEXT_CELLS if text else ():
        o[8 * y:8 * y + 8, 8 * x:8 * (x + n)] = False
    return o


def seen(r, counts, through):
    """A figure's dots on show. What scenery covers is not, and nor are the outline and inside that belong to a covered part: a dot
    of 2 or 3 beside a covered dot of the figure (one of `counts`) shows only when it touches a body dot that is itself on show."""
    np = _np()
    r = np.where(through, r, 0)
    of_hidden = near(counts & (r == 0), True) & ~near(r == BODY, True)
    r[of_hidden & (r > BODY)] = 0
    return r


def wanted(v, text=False):
    """-> (sprite layer of the play area: 16 x palette row + entry, kinds in the maps, raw layers, what the foreground lets through)"""
    np = _np()
    layers, raw = figure_layers(v)
    through = lets_through(v, text)
    img = np.zeros((8 * ROWS, 8 * COLS), np.uint8)
    for kind, r, counts in layers:
        r = seen(r, counts, through)
        img[r > 0] = 16 * KINDS.index(kind) + r[r > 0]
    return img, [(k, r) for k, r, _f in layers], raw, through


def shown(nx):
    """The machine's sprite layer over the play area, the same way."""
    np = _np()
    img = np.zeros((272, 336), np.uint8)
    if nx.nr.get(0x15, 0) & 1:                  # not-address: NextReg number
        for a in nx.attrs:
            if not a[3] & 0x80:
                continue
            p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
            raw = np.frombuffer(bytes(nx.pattern[p * 128:p * 128 + 128]), np.uint8).reshape(16, 8)
            d = np.stack([raw >> 4, raw & 15], 2).reshape(16, 16)
            x, y = a[0] | (a[2] & 1) << 8, a[1]
            box = img[y:y + 16, x:x + 16]
            d = d[:box.shape[0], :box.shape[1]]
            box[d > 0] = (a[2] & 0xF0) + d[d > 0]
    return img[32:, 32:][AREA]


def area_rows():
    np = _np()
    line = np.arange(8, 8 + 8 * ROWS)
    return hwaddr.SCREEN + ((line & 0xC0) << 5) + ((line & 7) << 8) + ((line & 0x38) << 2)          # not-address: the screen's own order


def picture_of(v):
    """The play area's dots as they stand in the screen memory."""
    np = _np()
    return np.unpackbits(np.stack([v[a + 1:a + 1 + COLS] for a in area_rows()]), axis=1).astype(bool)


def colours_of(v):
    np = _np()
    return np.stack([v[hwaddr.ATTR + 32 * y + 33:][:COLS] for y in range(ROWS)])


def _screen_bytes():
    np = _np()
    o = np.zeros(0x10000, bool)                 # not-address: 64K
    for a in area_rows():
        o[a + 1:a + 1 + COLS] = True
    for y in range(ROWS):
        o[hwaddr.ATTR + 32 * y + 33:][:COLS] = True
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
        self.last = self.screen = None
        self.away, self.busy = 0, False
        self.ahead = 0              # T the passes so far ran over the original's time: what a later pass may make up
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
        if pc == CALL2 + 3:
            self.busy = False
            return
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K
        self.busy = pc == CALL2

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx, y = self.sim, self.nx, self.patch.syms
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low = pc, R[12]
        self.waited = None
        for _ in range(3000000):                # not-address: instruction budget
            p = r[24]
            if p == stop and r[12] >= R[12] - (2 if pc == TEXT else 0):     # the wait is entered by a CALL
                self.depth = R[12] - low
                return None
            if p == ENTRY:                      # the compositor itself: plain Z80 code at the game's own clock
                back = m[r[12]] | m[r[12] + 1] << 8
                # behind a pass's hook it runs at 28 MHz unless very many cells are marked; at a room change as the game runs it
                many = sum(m[S('local.map.dirty') + i] for i in range(CELLS)) >= MANY
                if nx.nr.get(7, 0) & 3 != (3 if pc == CALL2 and not many else self.speed) or nx.slots != {0: 0xFF, 1: 0xFF}:
                    return 'the compositor does not run as the game runs it'
                m2, r2 = quick_run(m, r, ENTRY, back)
                m[:], r[:] = m2, r2
                continue
            if p == y['flip'] and self.waited is None:
                self.waited = nx.line()
            ops[m[p]]()
            low = min(low, r[12]) if nx.slots[0] == 0xFF else low
        return 'the patched code did not come back'

    def step(self, pc, R, mem, speed=None):
        np = _np()
        c, nx = self.c, self.nx
        name = NAMES[pc]
        c[name] += 1
        if self.collect and len(self.states) < self.collect and pc == CALL2 and c[name] % 7 == 1:       # not-address: one in seven
            self.states.append((list(R), mem))
        if self.every > 1 and c[name] > 40 and pc in (CALL1, CALL2) and c[name] % self.every:        # not-address: after the first 40
            c['not checked (sampled)'] += 1
            self.screen = None
            return
        c['interrupts on'] += R[26] & 1
        self.speed = nx.nr[7] & 3 if speed is None else speed
        nx.nr[7] = self.speed
        stop = pc + 3 if pc != TEXT else WAIT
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
        # A and F behind the compositor are dead (LD HL,n, then LD A / XOR A at both places): with the last cell of the area drawn A
        # holds its colour, which a figure's ink changed in the original
        last = pc in (CALL1, CALL2) and mem[S('local.map.dirty') + CELLS - 1]
        # IX is its mirror's scratch, loaded again before each use: a turned figure wholly on cells that hide it leaves it alone
        at = S('local.map.bg')
        hid = pc == CALL2 and any(mem[MAPS[0] + i] != NONE == mem[at + i] for i in range(CELLS))
        diff = [i for i in CMP if ro[i] != rp[i] and not (last and i < 2) and not (hid and i in (8, 9))]
        if diff:
            self.fail('registers differ', (name, tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        d = om != pm
        d[:RAM] = False
        for a, _old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[ro[12] - STACK_MAX:ro[12]] = False
        d[list(SCRATCH)] = False
        # a pass whose work outlasts the figures' time is slower; later passes may take that much off their wait, no more
        if pc == CALL2:
            want = t / (1 << self.speed)
            if took < want - self.ahead - 10 * LINE_T:      # a line at 28 MHz is over six of the game's
                self.fail('quicker than the original', (name, int(took), t, self.speed, int(self.ahead)))
            self.ahead = min(OWE_MOST, max(0, self.ahead + took - want))
        c['T original'] += t
        c['T build'] += took
        if pc in (CALL1, CALL2):
            empty = bytearray(mem)
            for a in MAPS:
                empty[a:a + CELLS] = bytes((NONE,)) * CELLS
            bare = np.frombuffer(bytes(quick_run(empty, R, pc, stop)[0]), np.uint8)
            if ((bare != pm) & self.on_screen).any():
                self.fail('the play area is not the bare scenery', (int(((bare != pm) & self.on_screen).sum()),))
            d &= ~self.on_screen
        if d.any():
            q = np.nonzero(d)[0]
            self.fail('memory differs', (name, len(q), ['%04X' % a for a in q[:6]]))
        for k in [k for k in nx.c if k.endswith('!')]:
            self.fail(k[:-1], (name, nx.c.pop(k)))
        have = shown(nx)
        if pc == STAMP:
            return
        if pc in (CALL1, MENU, WON):
            self.ahead = 0
            self.screen = self.last = None
            if have.any():
                self.fail('figures left on show behind a cleared screen', (name,))
            return
        v = np.frombuffer(bytes(mem), np.uint8) if pc == CALL2 else self.last
        if v is None:
            if have.any():
                self.fail('figures left on show behind a cleared screen', (name,))
            return
        want, layers, raw, through = wanted(v, pc == TEXT)
        c['sprite dots compared'] += int((want > 0).sum())
        c['most sprites'] = max(c['most sprites'], sum(1 for a in nx.attrs if a[3] & 0x80))
        if (have != want).any():
            y, x = (int(a[0]) for a in np.nonzero(have != want))
            self.fail('the sprite layer is not the maps\' figures', (name, int((have != want).sum()), 'first', x, y, int(have[y, x]), int(want[y, x])))
        if pc == TEXT:
            return
        self.last = v
        for kind, r in layers:
            c['kind ' + kind] += 1
            seen = r * through > 0
            if seen.any() and not (have[seen] >> 4 == KINDS.index(kind)).any() and (want[seen] >> 4 == KINDS.index(kind)).any():
                self.fail('a figure for a pass without its sprite', (kind,))
        # the figures laid on the bare scenery are the original's own screen
        cells = (v[S('local.map.dirty'):][:CELLS] != 0).reshape(ROWS, COLS).repeat(8, 0).repeat(8, 1)
        base, orig = picture_of(bare), picture_of(om)
        laid, cover = base.copy(), np.zeros_like(base)
        for solid, ink in raw:
            z = solid & through
            laid[z], cover = ink[z], cover | z
        if ((laid != orig) & cells).any():
            self.fail('the original\'s picture is not the model\'s', (int(((laid != orig) & cells).sum()),))
        if (cover & ~cells).any():
            c['passes with a figure on cells the original did not draw'] += 1
        self.screen = (cover & cells, orig) if cover.any() else None
        self.away = 0
        # the scenery's cells keep their own colours: the thrown things' ink no longer changes them
        cell = lambda a: a.reshape(ROWS, 8, COLS, 8).any((1, 3))
        fig = cell(cover & cells)
        co, cp, cb = colours_of(om), colours_of(pm), colours_of(bare)
        c['visible cells checked'] += int(fig.sum())
        c['visible cells with a figure'] += int((((cp != cb) | cell(picture_of(pm) != base)) & fig).sum())
        c['visible cells with a figure, original'] += int((((co != cb) | cell(orig != base)) & fig).sum())
        if self.waited is not None and 8 <= self.waited < 144:                   # not-address: the play area's lines
            c['changes with the beam in the play area'] += 1
        if t:
            c['slowest pass, per mille'] = max(c['slowest pass, per mille'], int(1000 * took / t))
            c['fastest pass, per mille (below)'] = max(c['fastest pass, per mille (below)'], 1000 - int(1000 * took / t))

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


PCS = tuple(NAMES) + (CALL2 + 3,)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, every=every)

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


def _empty(mem):
    m = bytearray(mem)
    for a in MAPS:
        m[a:a + CELLS] = bytes((NONE,)) * CELLS
    for i in range(3):
        m[THINGS + 7 * i] = 0
    return m


def _word(m, a, v):
    m[a:a + 2] = v.to_bytes(2, 'little')


def _stamp(m, mp, addr, codes, cols, col, row, flag_at, flag):
    """A picture into its map as the game's own stamps do it; the original has no edge there, so it is kept inside the maps."""
    m[flag_at] = flag
    for i, code in enumerate(codes):
        x = i % cols if flag else cols - 1 - i % cols
        m[mp + (row + i // cols) * COLS + col + x] = code
    for y in range(len(codes) // cols):
        for x in range(cols):
            m[S('local.map.dirty') + (row + y) * COLS + col + x] = 1


def unit_tests(patch, states, enough=None):
    """Every picture both ways round and at the edges, all kinds at once with things thrown, behind the foreground, text over them,
    room changes, menu, entered at each speed and from any line of the beam. -> Counter; failures end in '!'."""
    chk = Checker(patch)
    chk.nx.nr[0x15] = 1                         # not-address: NextReg number: sprites of some earlier screen
    UNIT_EX.clear()

    class Enough(Exception):
        pass

    def go(pc, R, m, n):
        R = list(R)
        chk.nx.real += 97 * LINE_T * n          # not-address: another line of the beam each time
        if pc == TEXT:
            m = _empty(m)
        chk.step(pc, R, bytes(m), n % 4)
        chk.nx.nr[7] = 0
        UNIT_EX.update(chk.ex)
        if enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough:
            raise Enough
    try:
        for si, (R, mem) in enumerate(states):
            get = lambda a: mem[a]              # noqa: E731,B023
            n, every = 0, poses(get)
            for kind, num, addr, cols, rows, codes, gfx, layer in every if si == 0 else every[::5]:
                for flag in (0, 1):
                    for col, row in ((0, 0), (COLS - cols, ROWS - rows)) if num % 3 == 0 else ((7 + num % 5, 1 + num % 3),):
                        m, place = _empty(mem), row * COLS + col
                        _word(m, POSE, S('local.pics.player') - 1)              # no picture of the table: none
                        if cols == 1:
                            m[FLAGS[0]], m[MAPS[0] + place], m[THINGS + 7 * (n % 3)] = flag, addr, addr ^ 1
                            m[S('local.map.dirty') + place] = 1
                            _word(m, THINGS + 7 * (n % 3) + 1, place)
                        else:
                            _word(m, {0: POSE, 1: S('local.dog.pose'), 2: S('local.guard.pose')}[layer], addr)
                            _word(m, {0: PLACE, 1: S('local.dog.pos'), 2: S('local.guard.pos')}[layer], place)
                            _stamp(m, MAPS[layer], addr, codes, cols, col, row, FLAGS[layer], flag)
                        if n % 4 == 1:          # the foreground before it
                            for i in range(0, CELLS, 3):
                                m[S('local.map.fg') + i] = i % 113              # not-address: cell codes the game has
                                m[S('local.map.dirty') + i] = 1
                        if n % 4 == 2:          # and cells that hide the player's layer
                            for i in range(place % 2, CELLS, 2):
                                m[S('local.map.bg') + i] = NONE
                        go(STAMP, R, m, n)
                        go(CALL2, R, m, n)
                        if n % 5 == 0:
                            go(TEXT, R, m, n)
                        if n % 7 == 0:
                            go((CALL1, MENU, WON)[n // 7 % 3], R, _empty(mem), n)
                            go(TEXT, R, m, n) if n % 2 else None
                        n += 1
            m = _empty(mem)                     # everything at once, one over the other
            pick = {k: next(p for p in every if p[0] == k) for k in ('ninja', 'dog', 'guard')}
            for k, layer, pose, pos, at in (('ninja', 0, POSE, PLACE, (9, 5)), ('dog', 1, S('local.dog.pose'), S('local.dog.pos'), (11, 8)),
                                            ('guard', 2, S('local.guard.pose'), S('local.guard.pos'), (12, 4))):
                _k, _n, addr, cols, rows, codes, _g, _l = pick[k]
                _word(m, pose, addr)
                _word(m, pos, at[1] * COLS + at[0])
                _stamp(m, MAPS[layer], addr, codes, cols, *at, FLAGS[layer], 1)
            for i, code in enumerate((203, 217, 218)):      # not-address: cell codes
                place = 3 * COLS + 5 * i + 2
                m[MAPS[0] + place], m[THINGS + 7 * i], m[S('local.map.dirty') + place] = code, code, 1
                _word(m, THINGS + 7 * i + 1, place)
            go(STAMP, R, m, 0)
            for k in range(4):
                go(CALL2, R, m, k)
    except Enough:
        pass
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES.values())
    return u


NEGATIVES = (('the figures are not made', dict(poke={'neg_rec': b'\0\0\0'})),
             ('sprites stay on when the screen is cleared', dict(poke={'neg_hide': b'\0\0\0\0'})),
             ('a figure stands without its cells in the map', dict(poke={'neg_there': b'\0'})),
             ('figures in front of the foreground', dict(poke={'neg_front': b'\0\0\0'})),
             ('the player in front of what hides him', dict(poke={'neg_back': b'\0\0\0'})),
             ('figures in front of the text', dict(poke={'neg_text': b'\0\0\0'})),
             ('the outline of a hidden part on show', dict(poke={'neg_trim': b'\0\0\0'})),
             ('patterns into the half on show', dict(poke={'neg_half': b'\0\0'})),
             ('sprites of the pass before stay', dict(poke={('neg_off', 5): b'\0\0\0', ('neg_off', 8): b'\xc9'})),
             ('eight lines too high', dict(poke={'neg_y': b'\xaf\0\0'})),
             ('the figures\' time not given back', dict(poke={'neg_time': b'\0\0'})),
             ('work taken from the wait that was never done', dict(poke={'neg_debt': b'\x11\xff\0\0'})),
             ('dog and guard on the first pass of a room', dict(poke={'neg_first': b'\0'})),
             ('IX not the original\'s', dict(poke={'neg_ix': b'\0\0\0\0'})),
             ('things thrown left out', dict(poke={'neg_thrown': b'\0\0\0'})),
             ('player still drawn on the screen', dict(unhook=(SKIPS[0],))),
             ('guard still drawn on the screen', dict(unhook=(SKIPS[2],))),
             ('the player\'s place not kept', dict(unhook=(STAMP,))))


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
    say('Engine    : %s (the compositor draws the scenery alone; ninja, guard, dog and thrown things as ready-made sprites)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(cmap=colour_map()), z80)
    say('Pictures  : %d, both ways round, %d tiles' % (len(patch.art.boxes), len(patch.art.tiles)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        pace = 1000 * c['T build'] / max(1, c['T original'])
        if not c['passes'] or not PACE[0] <= pace <= PACE[1]:
            fails['no pass checked, or not the original\'s time (%d per mille)' % pace] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite dots; most sprites %d; %s; figures for a pass without their sprite: %d -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in NAMES.values()), c['sprite dots compared'],
            c['most sprites'], ', '.join('%s %d' % (k, c['kind ' + k]) for k in KINDS), c['a figure for a pass without its sprite!'],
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
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
