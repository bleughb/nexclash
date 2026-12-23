"""Terramex (Grandslam, 1987, 128K) engine 'terramex': the plotters' figures (the explorer, the creatures) and the items as
hardware sprites over the game's own screen. Facts and design: games/terramex.md; hooks: asm/terramex_hooks.asm; sites:
docs/sites/terramex.json (card patch.scratch-redirect).

The game ORs each figure into a back buffer with the masked plotter 0x9C7E and draws the items into buffer and screen
with 0x9DF8, then copies the dirty boxes to the screen. The build turns the five plotter stores into loads (the buffer
and the screen keep the scenery; flags and registers as the original) and, after the copier, makes four 16 x 16 4-bit
sprites of every figure slot and item slot: the figure's body in its type's one fixed colour (the explorer dark white),
a 1-pixel outline (up / down / left / right neighbours only) in one fixed colour, the rest transparent, in the game's draw
order; no colour is ever read from the screen and no attribute cell is written. At a room change and when play is left the
sprites stand until the game draws over their rows (hooks in the room drawer and in the menu's clear). The
interrupt routine writes 7FFD (music), which puts the ROM back in slots 0 and 1, so the hooks keep their state page at
slot 5 (never touched by the interrupt routine) and leave interrupts as the game has them. The engine brings its own
verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os

from . import cleanscenery, enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'terramex'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game takes random numbers from R (LD A,R at 0x91FB, 0x93A6)

STORE_A = S('plotter.write')
STORE_B = S('local.plotter.write_aligned')
STORE_I = S('local.item.write')
STORES = (STORE_A + 3, STORE_A + 8, STORE_B + 3, STORE_I + 3, STORE_I + 8)
COMMIT, ROOM, LEAVE = S('copier.exit'), S('local.room.setup'), S('local.play.leave')
RDRAW, CELL, CELL_LOOP = S('local.room.draw'), S('local.room.cell'), S('local.room.cell_loop')     # the room drawer
CLEAR, CLEARED = S('local.menu.clear'), S('local.menu.cleared')     # the menu clears the screen after play
HIDES = {ROOM: 'room', LEAVE: 'leave'}  # the verify events that end with every sprite off
FIGS = S('figure.table')
GFX, IGFX = S('gfx.table'), S('local.item.graphics')
ITEMS = (S('local.item.slot0'), S('local.item.slot1'), S('local.item.slot2'))
MASK, MIRROR = S('mask.table'), S('local.mirror.table')
TAIL = S('start.tail')
DRAW = S('local.figure.pass')           # the figure pass (CALLed from the main loop): the verify event
FOREGROUND = S('local.foreground.block')    # the foreground block over the explorer (Not covered, games/terramex.md)
BUF, BUF_END = 0xE000, 0xF000           # not-address: the back buffer (128 lines, screen layout)
EMPTY = 127                             # not-address: the empty figure graphic (asm EMPTY)
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
GAME_PG = 5                             # not-address: the game's page at slot 5 (asm GAME_PG)
SLOT5 = 0xA000                          # not-address: slot 5, where the state page is mapped in a hook (asm ST)
KEYS, STAMP, NIB = 0x100, 0x140, 0x200     # not-address: state page offsets (asm)
V_OLD, V_BAD, V_FORCE = 5, 7, 0x0F      # not-address: state page offsets (asm)
NENT = 32                               # not-address: cache entries (asm NENT)
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {COMMIT: 3, RDRAW: 3, CELL: 3, CLEAR: 3}     # not-address: bytes of game code each hook's JP covers
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = {DRAW, ROOM, LEAVE} | set(SITES_HOOK) | set(INTERIORS)

# The option "Clean scenery" (nexclash/cleanscenery.py, asm/lib/clean_scenery.asm): a build of its own, assembled from the
# same source (asm/terramex_clean_hooks.asm). The default build has none of it.
BUILT, TILE1, TILE2, INVERT = S('local.room.build.call'), S('local.tile.buffer'), S('local.tile.both'), S('local.invert')
CLEAN_SITES = {BUILT: 3, TILE1: 3, TILE2: 3, INVERT: 3}     # not-address: bytes of game code each hook's JP covers
ROOM_NO, ROOM_MAP = S('local.room.number'), S('local.room.map')
CLEAN_BANK, CLEAN_PAGE = 17, 34         # not-address: the option's own bank, its page (asm CS_PAGE)
L2_PAGE, L2_PAGES, SLOT3, SLOT3_PG = 36, 10, 0x6000, 11      # not-address: Layer 2's run-time pages, the slot they are written through (asm)
CLEAN_SHEET = 'docs/profiles/terramex_clean_scenery.json'
NROOMS, NTILES, MAP_CELLS = 72, 256, 512                    # not-address: rooms, tiles, cells of a room's map
ROOM_BLOCKS, BLOCKS = 0xD600, 0xC600    # not-address: bank 0: a room's 8 x 4 blocks (0x991C), a block's 4 x 4 tiles (0x9936)
TILE_ATTR, TILE_GFX = 0xDF00, 0xF000    # not-address: bank 0: a tile's attribute (0x99B6), its 8 bytes (0x5B72 -> here)
ALT_GFX, ALT_ATTR, ALT_FLAG = 0xFA00, 0xC580, 0x918C        # not-address: the second set for tiles 128-255 and its flag (0x918D)
ALT_ROOMS = S('local.room.table')       # the 15 rooms that use it
CLIP_Y = 128                            # not-address: the sprite clip window: the buffer's 128 lines (asm setup)

# Default 4 (games/terramex.md; owner hardware test 2026-12-22): one fixed colour a figure type, never read from the screen
# (the beta 1 build took the cell under each figure at every commit, so the sprites changed colour as they moved). The
# game writes no figure colour of its own (the plotters write pixels only), so: the explorer (figure slot 0, every pose)
# PLAYER_COL, dark white; every other figure and item graphic the most common colour (ink + 8 * bright) of the cell under
# its box's middle over the whole recording, one colour an animation group (graphics that follow each other in a slot);
# graphics never seen: dark white. Palette offset p = ink + 8 * bright; the asm's setup turns p into the Spectrum colour.
# Change a colour here (the hooks read these tables from the state page); the outline colour is the asm's OUTLINE.
PLAYER_COL = 7                          # not-address: palette offset 7, white (not bright): dark white (asm PLAYER_COL)
DEFAULT_COL = 7                         # not-address: a graphic the recording never showed
# Figure groups (one creature's animation) and their colour over the whole recording (51148 frames, the cell under the
# box's middle at every pass): 7 white, 13 bright cyan, 15 bright white, 6 yellow.
FIG_GROUPS = (((36,), 6), ((43,), 13), ((44,), 7), (range(64, 69), 13), (range(69, 79), 15), ((79, 80), 7),
              (range(81, 85), 7), ((86, 87), 7), (range(88, 92), 7), (range(92, 96), 7), (range(96, 100), 13),
              (range(100, 104), 7), (range(107, 111), 13), (range(111, 115), 7), ((117,), 7), (range(120, 124), 13),
              ((143,), 7), ((145, 146, 147, 149, 151), 13), ((153, 154), 6), ((158,), 7), ((159,), 13))
FIG_COL = {g: col for gs, col in FIG_GROUPS for g in gs}          # figure graphic -> palette offset
ITEM_COL = {0: 13, 1: 7, 2: 6, 3: 7, 4: 7, 5: 13, 6: 7, 7: 13, 8: 6, 9: 13, 10: 6, 11: 13, 12: 6, 13: 13, 14: 7,
            16: 7, 17: 7, 18: 7, 19: 7, 20: 7, 21: 13, 22: 13, 23: 14, 24: 7, 27: 6}     # item graphic -> palette offset
FCOL, ICOL, H1, V1 = 0x400, 0x500, 0x800, 0x900     # not-address: state page offsets (asm)


# Painting (docs/COLOURS.md): a colour map {'%04X' of a graphic byte: [the byte, 0, 8 colours]} (docs/profiles/
# terramex_colours.json; none = the defaults). A graphic with paint gets a ready 26 x 26 4-bit image (its body and outline
# with the paint over them) in the paint banks; the hooks send it in place of the image they make. Pixel values: 1 the
# type's fixed colour, 2 the outline, 3-15 the paint colours, the same for every figure.
COLOURS = 'docs/profiles/terramex_colours.json'
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'Terramex: graphic byte -> 8 colour indexes (0 = the default); indexes 1-15 as on the sheet'}
PAINT_BANKS = (13, 14, 15)              # not-address: 16K banks the game never maps (every build carries them)
PPAGE = 0xA00                           # not-address: state page offset: page, address low, address high; +0x300 items (asm)
PW, PH, PER_PAGE = 13, 26, 24           # not-address: a painted image: bytes a row, rows; images in an 8K page
PAINT_COLS = (2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15)     # the colours (ink + 8 * bright) of indexes 3-15 (asm paints)
NEXT8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)    # asm colours
FIG_BYTES = 72                          # not-address: a graphic: 3 columns of 24 bytes


# Graphics 0-63 are the picked character's: the character choice copies them to the graphic table from one of five sets
# the game unpacks into banks 4 and 3 (bank, offset). A paint key is an address: 0x4000-0xFFFF, or 0x10000 + 0x4000 *
# bank + offset for a character's set (xpeek).
NCHAR, CHAR_BYTES = 64, 0x1200          # not-address: a character's graphics, their bytes
CHARS = [0x10000 + 0x4000 * b + o for b, o in ((4, 0), (4, 0x1200), (4, 0x2400), (3, 0), (3, 0x1200))]     # not-address: see above
CPAGE, CSIG, CSIG_AT = 0x1000, 0x20, 4  # not-address: state page offsets of the characters' paint tables and marks (asm)


def xpeek(banks):
    """{bank: 16384 bytes} -> peek(a) over the key addresses (above)."""
    order = {1: 5, 2: 2, 3: 0}                  # not-address: the bank at each 16K of the address space
    low = lambda a: banks[order[a >> 14]][a & 0x3FFF] if a >= hwaddr.SCREEN else 0       # not-address: bank arithmetic
    return lambda a: banks[(a - 0x10000) >> 14][a & 0x3FFF] if a >= 0x10000 else low(a)


def nex_peek(nex):
    """The colour identity's and the sheet's view of a .nex (nexclash/recolour.py)."""
    from . import recolour as rc
    return xpeek(rc.banks(nex))


def paint_index(col):
    """The paint index (3-15) that shows colour col (ink + 8 * bright) on every figure."""
    return 3 + PAINT_COLS.index(col)


def load_colours():
    from . import coloursheet, recolour
    p = recolour.build_colours_path(COLOURS)
    return coloursheet.load(p if os.path.isabs(p) else os.path.join(recolour.HERE, p))


def paint_key(a):
    """A key address -> ((item, character or None, graphic), byte 0-71), or None: no figure or item graphic."""
    for c, base in enumerate(CHARS):
        if base <= a < base + CHAR_BYTES:
            g, k = divmod(a - base, FIG_BYTES)
            return (False, c, g), k
    if GFX + FIG_BYTES * NCHAR <= a < IGFX:
        g, k = divmod(a - GFX, FIG_BYTES)
        return (False, None, g), k
    if IGFX <= a < IGFX + FIG_BYTES * 28:       # not-address: the item graphics seen are 0-27
        g, k = divmod(a - IGFX, FIG_BYTES)
        return (True, None, g), k
    return None


def graphic_at(item, char, g):
    return (IGFX if item else GFX if char is None else CHARS[char]) + FIG_BYTES * g


def paint_plan(peek, cmap):
    """The painted graphics: {(item, character, graphic): {(dx, dy): value}} in the 26 x 26 box (the body 1 pixel right and
    down). ValueError on an entry that is no graphic byte of this game."""
    out = {}
    for key, e in cmap.items():
        a = int(key, 16)
        at = paint_key(a)
        if at is None:
            raise ValueError('paint entry %s is no figure or item graphic' % key)
        if peek(a) != e[0]:
            raise ValueError('paint entry %s was made for byte %02X, the game has %02X' % (key, e[0], peek(a)))
        fig, k = at
        d = out.setdefault(fig, {})
        for bit, v in enumerate(e[2]):
            if v:
                d[(8 * (k // 24) + bit + 1, k % 24 + 1)] = paint_index(PLAYER_COL) if v == 1 else v
    return {k: v for k, v in out.items() if v}


def paint_image(peek, base, paint):
    """-> the 338 bytes of a painted image of the graphic at base: default body 1 and outline 2, the paint over them."""
    body = {(8 * c + b + 1, y + 1) for c in range(3) for y in range(24) for b in range(8)
            if peek(base + 24 * c + y) & (0x80 >> b)}
    px = {(x + dx, y + dy): 2 for x, y in body for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))}
    px.update((p, 1) for p in body)
    px.update(paint)
    img = bytearray(PW * PH)
    for (x, y), v in px.items():
        img[PW * y + x // 2] |= v << 4 if not x & 1 else v
    return bytes(img)


def paint_banks(peek, cmap):
    """-> (the state page's paint tables from PPAGE on, {bank: 16384 bytes})."""
    plan = paint_plan(peek, cmap)
    if len(plan) > 2 * PER_PAGE * len(PAINT_BANKS):
        raise ValueError('%d graphics painted, the build holds %d' % (len(plan), 2 * PER_PAGE * len(PAINT_BANKS)))
    table, store = bytearray(CPAGE + 0x500 - PPAGE), bytearray(hwaddr.BANK_SIZE * len(PAINT_BANKS))
    for n, (item, char, g) in enumerate(sorted(plan, key=lambda f: (f[0], f[1] is not None, f[1] or 0, f[2]))):
        page, i = divmod(n, PER_PAGE)
        at = i * PW * PH
        store[page * 0x2000 + at:page * 0x2000 + at + PW * PH] = paint_image(peek, graphic_at(item, char, g), plan[(item, char, g)])
        t, step = (3 * 256 * item + g, 256) if char is None else (CPAGE - PPAGE + 0x100 * char + g, NCHAR)
        table[t], table[t + step], table[t + 2 * step] = 2 * PAINT_BANKS[0] + page, (SLOT5 + at) & 0xFF, (SLOT5 + at) >> 8
    return bytes(table), {b: bytes(store[k * hwaddr.BANK_SIZE:(k + 1) * hwaddr.BANK_SIZE]) for k, b in enumerate(PAINT_BANKS)}


def _gfx_md5(peek):
    return hashlib.md5(bytes(peek(a) for lo, hi in
                             [(c, c + CHAR_BYTES) for c in CHARS] + [(GFX + FIG_BYTES * NCHAR, IGFX), (IGFX, IGFX + FIG_BYTES * 28)]
                             for a in range(lo, hi))).hexdigest()


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity)."""
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'graphic-byte-1', 'inputs': _gfx_md5(peek), 'geometry': None}


scenery_map = scenerypaint.ula_map       # the play area's tiles are read through the screen's own colour cells


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info). Only the paint banks and the state page's paint table change: the
    game never maps either. ValueError for any .nex that is not this build."""
    from . import recolour as rc
    from .z80tonex import STUB_BANK
    banks = rc.banks(nex)
    p = Patch(cmap={}, clean=CLEAN_BANK in banks)
    peek = xpeek(banks)
    for a, new in ((a, new) for a, old, new in p.hook_sites(bytes(BANK_N * 3))):
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('not a Terramex sprite build: site %04X' % a)
    lo = ROM_ORG - 0x2000                       # not-address: the hooks' place in the alt ROM page
    state = bytearray(banks[STUB_BANK])
    base = 0x2000                               # not-address: the state page: the stub bank's upper 8K
    if banks.get(ALT_BANK, b'')[lo:lo + len(p.rom_code)] != p.rom_code or any(b not in banks for b in PAINT_BANKS) or \
            bytes(state[base + NIB:base + PPAGE]) != p.hook_page_data[NIB:PPAGE]:
        raise ValueError('not a Terramex sprite build of this version')
    table, paint = paint_banks(peek, cmap)
    state[base + PPAGE:base + PPAGE + len(table)] = table
    out, changed = rc.splice(nex, {**paint, STUB_BANK: bytes(state)})
    return out, {'banks changed': changed, 'graphics painted': len(paint_plan(peek, cmap))}


def sheets(peek, stem, colours=None):
    """The painting sheet, one figure a graphic in the colours the build draws: the five characters' poses, the creatures and
    items seen in the recording. STEM_PAINTING_SPRITES.png and its layout. -> figures."""
    from . import coloursheet
    rgb = coloursheet.palette_rgb([0, NEXT8[PLAYER_COL], 0] + [NEXT8[c] for c in PAINT_COLS])
    figs = [('character %d' % c, False, c, g, 1) for c in range(len(CHARS)) for g in range(36)]
    figs += [('creatures', False, None, g, paint_index(FIG_COL[g])) for g in sorted(FIG_COL) if g >= NCHAR]
    figs += [('items', True, None, g, paint_index(ITEM_COL[g])) for g in sorted(ITEM_COL)]
    comps = []
    for group, item, char, g, d in figs:
        base = graphic_at(item, char, g)
        px = [(8 * (k // 24) + b, k % 24, '%04X' % (base + k), b, on, d * on) for k in range(FIG_BYTES) for b in range(8)
              for on in (1 if peek(base + k) & (0x80 >> b) else 0,)]
        if any(q[4] for q in px):
            comps.append({'group': group, 'count': 1, 'parts': [
                {'id': '%s-%d' % (group, g), 'size': 24, 'w': 24, 'h': 24, 'dx': 0, 'dy': 0, 'dmir': 0, 'pixels': px,
                 'entries': {'%04X' % (base + k): [peek(base + k), 0] for k in range(FIG_BYTES)}}]})
    return coloursheet.write(comps, stem + '_PAINTING_SPRITES.png', stem + '_PAINTING_SPRITES_layout.json', rgb,
                             colours=colours, unique=True, paint_clear=True, identity=colour_identity(peek))


# ---- the option Clean scenery: this game's tiles and rooms for the shared rule ----------------------------------------------

def clean_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *CLEAN_SHEET.split('/'))


def map_number(t):
    """A sheet's tile number -> the number in the game's map: 256-383 are tiles 128-255 of the second set."""
    return t if t < NTILES else t - NTILES // 2


def tile_cells(peek):
    """[(attribute, 8 bytes)] of tiles 0-255 of the first set, then 128-255 of the second (sheet numbers 256-383). The start
    state holds the first set in place."""
    if peek(ALT_FLAG):
        raise ValueError('the start state has the second tile set in place')
    at = lambda g, a, n: [(peek(a + k), bytes(peek(g + 8 * k + i) for i in range(8))) for k in range(n)]
    return at(TILE_GFX, TILE_ATTR, NTILES) + at(ALT_GFX, ALT_ATTR, NTILES // 2)


def room_tiles(peek, room):
    """The 16 rows of 32 sheet tile numbers 0x9914 puts into the map for a room."""
    alt = room in {peek(ALT_ROOMS + k) for k in range(15)}      # not-address: the length of the game's list (LD B,15)
    row = lambda y: [peek(BLOCKS + 16 * peek(ROOM_BLOCKS + 32 * room + 8 * (y >> 2) + b) + 4 * (y & 3) + x)
                     for b in range(8) for x in range(4)]
    return [[t + NTILES // 2 if alt and t >= NTILES // 2 else t for t in row(y)] for y in range(16)]


# Proposals of the rule looked at and turned down (2026-12-23): (tile, places, why). The game's own colours stay there.
CLEAN_KEEP = [(181, None, 'the game animates it (0x91EC)'), (268, None, 'the game animates it (0x929F)'),
              (269, None, 'the game animates it (0x929F)'),
              (43, None, 'the colour ran into the rock beside it'), (149, None, 'part of the lab wall pattern'),
              (362, None, 'part of the lab wall pattern'), (62, [28], 'the hill took the sky of the next cell'),
              (141, [(10, 284)], 'the column edge took the cloud'), (142, [(10, 279)], 'the column edge took the cloud')]


def clean_sheet(peek, picture=None, say=print):
    """Design only (needs numpy): the rule over all rooms -> the sheet; picture: a PNG of every room it changes."""
    cells = tile_cells(peek)
    u = cleanscenery.solve(cleanscenery.uses({r: room_tiles(peek, r) for r in range(NROOMS)}, cells))
    sheet = cleanscenery.make_sheet(u, cells, ENGINE, CLEAN_KEEP)
    bad = cleanscenery.check_sheet(sheet, cells)
    if bad:
        raise ValueError('; '.join(bad[:5]))
    n = collections.Counter(e['by'] for e in sheet['entries'])
    say('%d entries (%s), %d cells in %d rooms, %d places kept as the game has them' % (
        len(sheet['entries']), ', '.join('%s %d' % k for k in sorted(n.items())), sum(map(len, sheet['rooms'].values())),
        len(sheet['rooms']), len(sheet['kept'])))
    if picture:
        cleanscenery.picture(u, sheet, picture)
    return sheet


def fig_col(g):
    return FIG_COL.get(g, DEFAULT_COL)


def item_col(g):
    return ITEM_COL.get(g, DEFAULT_COL)


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)
        n = hwaddr.BANK_SIZE
        self.banks = {5: bytes(flat[:n]), 2: bytes(flat[n:2 * n]), 0: bytes(flat[2 * n:])}   # the banked sites (tables)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_terramex(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if snap.port7ffd & 7:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


def nib_table(outline=True):
    """(body nibble << 4 | outline nibble) -> 2 pattern bytes, 4 pixels: 1 the body, 2 the outline, 0 transparent."""
    t = bytearray(512)
    for idx in range(256):
        g, o = idx >> 4, idx & 15
        px = [1 if g >> (3 - p) & 1 else (2 if outline and o >> (3 - p) & 1 else 0) for p in range(4)]
        t[2 * idx], t[2 * idx + 1] = px[0] << 4 | px[1], px[2] << 4 | px[3]
    return bytes(t)


def outline_tables(mode='orth'):
    """H1: a byte -> the pixels beside its pixels inside the byte; V1: a row byte -> the pixels it adds to the rows above
    and below. 'orth' is the rule (left / right, up / down: 1 pixel, no diagonal); 'diag' adds the diagonals and 'thick'
    a second pixel left and right (the negatives' broken builds)."""
    h1, v1 = bytearray(256), bytearray(256)
    for v in range(256):
        h1[v] = (v << 1 | v >> 1) & 0xFF
        v1[v] = v
        if mode == 'diag':
            v1[v] = (v | v << 1 | v >> 1) & 0xFF
        elif mode == 'thick':
            h1[v] = (v << 1 | v >> 1 | v << 2 | v >> 2) & 0xFF
    return bytes(h1), bytes(v1)


def page_data(outline='orth'):
    page = bytearray(0x1000)                    # the paint table (PPAGE) empty: Patch.apply fills it
    for e in range(NENT):
        page[KEYS + 2 * e], page[KEYS + 2 * e + 1] = 0, 0xFF       # flags 0xFF: no key matches
        page[STAMP + e] = 0x80                                     # every entry old (unshown)
    page[NIB:NIB + 512] = nib_table(outline != 'none')
    for g in range(256):
        page[FCOL + g] = fig_col(g) << 4
        page[ICOL + g] = item_col(g) << 4
    h1, v1 = outline_tables(outline)
    page[H1:H1 + 256], page[V1:V1 + 256] = h1, v1
    return bytes(page)


class Patch:
    name = 'Terramex: figures and items -> hardware sprites (alt ROM hooks, state page at slot 5, plotter stores read)'

    def __init__(self, hooks=True, rom_code=None, keep_stores=False, hide=True, outline='orth', keep_item_stores=False,
                 cmap=None, clean=False, clean_skip=(), clean_page=None, sheet=None):
        """clean: the build with the option Clean scenery (clean_skip: its sites left out, clean_page(bytes) -> bytes: its
        page changed, sheet: another sheet: the negatives' broken builds)."""
        self.hooks, self.clean, self.clean_skip, self.clean_page = hooks, clean, clean_skip, clean_page
        self.prof = load_profile() if hooks else None
        part = self.prof['clean_hooks' if clean else 'hooks'] if hooks else {}
        self.sheet = (sheet or cleanscenery.load_sheet(clean_path())) if clean else None
        self.rom_code = (rom_code or bytes.fromhex(part['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in part['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(part['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = page_data(outline) if hooks else b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game reads 0x5B04 on (figure table, data): the stub restores 0x5B00-0x5BFF
        self.cmap = load_colours() if cmap is None and hooks else cmap or {}
        self.painted = {}                       # apply(): (item, graphic) -> {(dx, dy): value}
        self.rim = outline != 'none'            # False: the option build `No figure outlines`
        self.keep_stores = keep_stores
        self.keep_item_stores = keep_item_stores     # a broken build (negative): the items stay on the ULA as well
        self.hide = hide
        self.tail_addr = TAIL
        self.max_tail = 0x80                    # not-address: the 128 free bytes at start.tail
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        want = [(COMMIT, j(s['e_commit']))]
        if self.hide:
            want += [(CLEAR, j(s['e_clear'])), (CELL, j(s['e_cell']))] + ([] if self.clean else [(RDRAW, j(s['e_draw']))])
        if self.clean:
            want += [(a, (b'\xCD' if a == BUILT else b'\xC3') + s[e].to_bytes(2, 'little'))
                     for a, e in ((BUILT, 'e_build'), (TILE1, 'e_tile1'), (TILE2, 'e_tile2'), (INVERT, 'e_inv'))
                     if a not in self.clean_skip]
        if not self.keep_stores:
            want += [(a, b'\x0A' if a < STORE_I else b'\x1A') for a in STORES
                     if not (self.keep_item_stores and a >= STORE_I)]   # LD (BC),A -> LD A,(BC); (DE) alike
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Terramex entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Terramex dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.sites = self.hook_sites(ram)
            peek = xpeek({b: bytes(snap.banks[b]) for b in (5, 2, 0, 3, 4)})
            CHAR_SETS[:] = [bytes(peek(c + k) for k in range(CHAR_BYTES)) for c in CHARS]
            marks = bytes(peek(c + CSIG_AT) for c in CHARS)
            if len(set(marks)) != len(CHARS):
                raise ValueError('the five characters share a mark byte: not the Terramex dump')
            table, paint = paint_banks(peek, self.cmap)
            self.painted = paint_plan(peek, self.cmap)
            self.hook_page_data = self.hook_page_data[:CSIG] + marks + self.hook_page_data[CSIG + len(marks):PPAGE] + table
            self.extra_banks.update(paint)
            if self.clean:
                TILE_CELLS[:] = tile_cells(peek)
                bad = cleanscenery.check_sheet(self.sheet, TILE_CELLS)
                if bad:
                    raise ValueError('the Clean scenery sheet: %s' % '; '.join(bad[:3]))
                self.extra_banks[CLEAN_BANK] = self.clean_bank()
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            snap.banks[0] = bytes(ram[2 * BANK_N:])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]

    def clean_bank(self):
        """The option's bank: its page (code, then the sheet's tables), the other 8K empty."""
        s, page = self.syms, bytearray(0x2000)      # not-address: size
        code = bytes.fromhex(self.prof['clean_hooks']['page'])
        page[:len(code)] = code
        at = s['CS_ROOMS'] - SLOT5
        blob, where = cleanscenery.pack(self.sheet, NROOMS, s['CS_ROOMS'], len(page) - at, map_number)
        page[at:at + len(blob)] = blob
        page[s['CS_SHP'] - SLOT5:s['CS_SHP'] - SLOT5 + 2] = where['shapes'].to_bytes(2, 'little')
        if self.clean_page:
            page[:] = self.clean_page(bytes(page), s)
        return bytes(page) + bytes(0x2000)          # not-address: size


class PlainPatch(Patch):
    name = 'Terramex plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one hook event ---------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(0x4000)                     # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page             # not-address: size, mask or offset
    return alt


CLIPS = {0x18: 1, 0x19: 2}               # not-address: NextRegs of the Layer 2 and sprite clip windows, their reset bits (0x1C)
OPEN = (0, 255, 0, CLIP_Y - 1)


class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the state page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0}
        self.state = bytearray(8192)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data
        self.paint = {2 * b + k: d[k * 0x2000:(k + 1) * 0x2000] for b, d in patch.extra_banks.items() if b in PAINT_BANKS for k in (0, 1)}
        self.pace, self.late = collections.Counter(), []
        self.clean = bytearray(patch.extra_banks[CLEAN_BANK][:0x2000]) if CLEAN_BANK in patch.extra_banks else None     # not-address: size
        self.l2 = [bytearray(0x2000) for _ in range(L2_PAGES)]      # not-address: Layer 2 as the set-up leaves it: clear, off
        self.clip = {k: list(OPEN) for k in CLIPS}                  # the clip windows as the set-up leaves them

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.pace, q.late, q.paint = collections.Counter(), [], self.paint
        q.clean, q.l2 = self.clean and bytearray(self.clean), [bytearray(p) for p in self.l2]
        q.clip = {k: list(v) for k, v in self.clip.items()}
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus MMU 5: NextReg 0x55 = STATE maps the state page over 0xA000-0xBFFF, GAME_PG gives the game's back."""

    def __init__(self, sim, ns, **kw):
        self.ns, self.mapped, self.badmap, self.saved, self.over = ns, False, 0, None, False
        self.slot3, self.saved3 = None, None    # Clean scenery: the Layer 2 page in slot 3, the game's bytes there
        self.clip_at, self.shown_at = dict.fromkeys(CLIPS, 0), 0
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == 0x69 and v:                   # not-address: NextReg: Layer 2 on, the end of a room change
            self.shown_at = self.now()
        if reg == 0x1C:                         # not-address: NextReg: the clip indexes
            self.clip_at.update((k, 0) for k, bit in CLIPS.items() if v & bit)
        elif reg in CLIPS:
            self.ns.clip[reg][self.clip_at[reg]] = v
            self.clip_at[reg] = (self.clip_at[reg] + 1) & 3
        if reg == 0x53 and self.ns.clean is not None:       # not-address: NextReg of slot 3
            if self.slot3 is None:
                self.saved3 = bytes(m[SLOT3:SLOT3 + 0x2000])
            else:
                self.ns.l2[self.slot3][:] = m[SLOT3:SLOT3 + 0x2000]
            self.slot3 = v - L2_PAGE if L2_PAGE <= v < L2_PAGE + L2_PAGES else None
            if self.slot3 is None and v != SLOT3_PG:
                self.badmap += 1
            m[SLOT3:SLOT3 + 0x2000] = self.saved3 if self.slot3 is None else self.ns.l2[self.slot3]
        elif reg == 0x55 and v == CLEAN_PAGE and self.ns.clean is not None and not self.mapped:
            self.saved = bytes(m[SLOT5:SLOT5 + 0x2000])
            m[SLOT5:SLOT5 + 0x2000] = self.ns.clean
            self.mapped = 'clean'
        elif reg == 0x55 and v == GAME_PG and self.mapped == 'clean':
            self.ns.clean[:] = m[SLOT5:SLOT5 + 0x2000]
            m[SLOT5:SLOT5 + 0x2000] = self.saved
            self.mapped = False
        elif reg == 0x55:
            if v in self.ns.paint and self.mapped:      # a painted image over the state page, STATE again after it
                self.ns.state[:] = m[SLOT5:SLOT5 + 0x2000]
                m[SLOT5:SLOT5 + 0x2000] = self.ns.paint[v]
                self.over = True
            elif v == STATE and self.over:
                m[SLOT5:SLOT5 + 0x2000] = self.ns.state
                self.over = False
            elif (v, self.mapped) in ((STATE, 'clean'), (CLEAN_PAGE, True)) and not self.over:      # e_build: one page for the other
                old, new, self.mapped = (self.ns.state, self.ns.clean, 'clean') if v == CLEAN_PAGE else (self.ns.clean, self.ns.state, True)
                old[:] = m[SLOT5:SLOT5 + 0x2000]
                m[SLOT5:SLOT5 + 0x2000] = new
            elif v == STATE and not self.mapped:
                self.saved = bytes(m[SLOT5:SLOT5 + 0x2000])
                m[SLOT5:SLOT5 + 0x2000] = self.ns.state
                self.mapped = True
            elif v == GAME_PG and self.mapped and not self.over:
                self.ns.state[:] = m[SLOT5:SLOT5 + 0x2000]
                m[SLOT5:SLOT5 + 0x2000] = self.saved
                self.mapped = False
            else:
                self.badmap += 1
        hooklib.NextModel.nextreg(self, reg, v)


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


SITE_BYTES = set()


def _diffs(x, y, lo, hi=0x10000, step=256):
    """Addresses lo..hi-1 where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, hi, step):
        e = min(b + step, hi)
        if x[b:e] != y[b:e]:
            out += [a for a in range(b, e) if x[a] != y[a]]
    return out


def pix(mem, x, y):
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return mem[a] >> (7 - (x & 7)) & 1


_PCACHE = {}


def _pattern_pixels(pat):
    """128 bytes of a 4-bit pattern -> [(i, j, value)] of its opaque pixels."""
    r = _PCACHE.get(pat)
    if r is None:
        r = []
        for j in range(16):
            for i in range(16):
                b = pat[j * 8 + i // 2]
                v = (b >> 4 if not i & 1 else b) & 15
                if v:
                    r.append((i, j, v))
        if len(_PCACHE) > 4096:
            _PCACHE.clear()
        _PCACHE[pat] = r
    return r


def sprite_layer(ns):
    """Screen (x, line) -> pixel value of the top visible sprite (higher number on top), inside the clip window."""
    out = {}
    x1, x2, y1, y2 = ns.clip[0x19]              # not-address: NextReg
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        n = (a[3] & 63) * 2 + (1 if a[4] & 0x40 else 0)
        for i, j, v in _pattern_pixels(bytes(ns.pattern[n * 128:n * 128 + 128])):
            px, py = X - 32 + i, Y - 32 + j
            if x1 <= px <= x2 and y1 <= py <= y2:
                out[(px, py)] = v
    return out


def l2_shown(ns):
    """The 128 lines of the Layer 2 buffer on show (NextReg 0x12; two buffers, the hooks change them over at a room change)."""
    k = 2 * ns.nr.get(0x12, L2_PAGE // 2) - L2_PAGE         # not-address: NextReg
    return b''.join(bytes(p) for p in ns.l2[k:k + 4])


def scenery_layer(ns):
    """What Layer 2 shows of the option Clean scenery: {(x, line): colour} inside its clip window; off: nothing."""
    if ns.clean is None or not ns.nr.get(0x69, 0) & 0x80:       # not-address: NextReg
        return {}
    x1, x2, y1, y2 = ns.clip[0x18]              # not-address: NextReg
    return {(x, y): v for (x, y), v in cleanscenery.layer2(l2_shown(ns), CLIP_Y).items()
            if x1 <= x <= x2 and y1 <= y <= y2}


def drawn_to(m, R):
    """The picture goes: at a moment the machine is at when a new part of it starts to be drawn over (every build and the
    original pass them) -> the first line that still stands, else None. A room: before its first tile (0), then each row's
    first tile. Leaving play: before the menu's clear (0), then its first byte of each third (the play area ends at 128)."""
    pc, hl, de = R[24], R[6] << 8 | R[7], R[4] << 8 | R[5]
    if pc in (RDRAW, CLEAR):
        return 0
    if pc == CELL_LOOP and not hl & 31 and hl < MAP_CELLS:
        return 8 * (hl >> 5) + 8
    if m[pc] == 0xED and m[pc + 1] == 0xB0 and hl == de - 1 and hl in (hwaddr.SCREEN, hwaddr.SCREEN + 0x7FF):     # not-address: LDIR; a third
        return 64 if hl == hwaddr.SCREEN else CLIP_Y
    return None


class Standing:
    """The figures (and the clean colours) of the last picture while it goes: at every moment of drawn_to the sprite layer and
    Layer 2 must be what stood before, from that line down, and nothing above it."""

    def __init__(self, ns, nm, clean):
        self.ns, self.nm, self.clean, self.was = ns, nm, clean, (sprite_layer(ns), scenery_layer(ns))
        self.moments, self.bad, self.seen, self.top = 0, [], set(), None

    def look(self, m, R):
        first = drawn_to(m, R)
        if self.clean and R[24] in (BUILT, RDRAW, CELL_LOOP):
            return self.one_frame(R[24], first)
        if first is None or first in self.seen:
            return
        self.seen.add(first)
        self.moments += 1
        for what, was, now in zip(('figures', 'clean colours'), self.was, (sprite_layer(self.ns), scenery_layer(self.ns))):
            gone = sum(1 for k in was if k[1] >= first and k not in now)
            left = sum(1 for k, v in now.items() if k[1] < first or was.get(k) != v)
            if gone:
                self.bad.append(('%s gone before the game draws over them' % what, 'line %d' % first, gone))
            if left:
                self.bad.append(('%s over what the game has drawn' % what, 'line %d' % first, left))


    def one_frame(self, pc, first):
        """Clean scenery's room change: the game's build runs behind the beam, so the frame it starts in shows the last picture
        whole; figures and clean colours stand until the beam is below the play area, the new ones are ready before the
        next frame starts (end())."""
        if pc == BUILT:
            first = 0
        if first is None or (pc, first) in self.seen:
            return
        self.seen.add((pc, first))
        self.moments += pc != RDRAW
        now = int(self.nm.now() // self.nm.t_line)
        if pc == RDRAW:
            self.top = now - self.nm.line()
        line = 0 if pc == BUILT else now - self.top
        if pc == CELL_LOOP and line + 20 >= self.nm.lines + first - 8:      # not-address: a row takes 14 lines
            self.bad.append(('the next frame shows a row of the last room', first, line))
        if pc != BUILT and line < max(first, 8):
            self.bad.append(('the new room drawn before the beam has shown the last one', first, line))
        if line < CLIP_Y and (sprite_layer(self.ns), scenery_layer(self.ns)) != self.was:
            self.bad.append(('the last picture not whole while the beam shows it', line))

    def end(self):
        if self.clean and self.top is not None:
            late = int(self.nm.shown_at // self.nm.t_line) - self.top
            self.ns.late.append(late)
            if not CLIP_Y <= late < self.nm.lines or shown_sprites(self.ns):
                self.bad.append(('the new room not complete when its first frame starts', late))


def shown_sprites(ns):
    return sum(1 for a in ns.attrs if a[3] & 0x80)


def expected_figures(mem):
    """The figures the pass draws, in draw order: (x, y, colour, graphic, flags, item) of the slots (graphic != 127), then
    the items (< 254). Colour: the explorer (slot 0) PLAYER_COL, else the graphic's fixed colour."""
    out = []
    for k in range(5):
        a = FIGS + 4 * k
        g = mem[a + 2]
        if g != EMPTY:
            out.append((mem[a], mem[a + 1], PLAYER_COL if k == 0 else fig_col(g), g, mem[a + 3] & 0x80, False))
    for a in ITEMS:
        g = mem[a + 2]
        if g < 254:
            out.append((mem[a] & 0xF8, mem[a + 1], item_col(g), g, 0, True))
    return out


_FCACHE = {}


def figure_pixels(mem, g, flags, item):
    """The figure's body (the plotter's graphic pixels, mirrored as the plotter mirrors) and the outline the rule gives
    (pixels not in the body with a body pixel directly left, right, above or below), as (dx, dy) sets from the box's
    corner; zone = the original's own cleared surround (all eight neighbours, inside the 24 x 24 box)."""
    base = (IGFX if item else GFX) + 72 * g
    data = bytes(mem[base:base + 72])
    key = (data, flags, bytes(mem[MIRROR:MIRROR + 256]) if flags else b'')
    r = _FCACHE.get(key)
    if r is not None:
        return r
    body = set()
    for c in range(3):
        for row in range(24):
            b = data[24 * c + row]
            if flags:
                b = mem[MIRROR + b]
            sc = 2 - c if flags else c
            for bit in range(8):
                if b & (0x80 >> bit):
                    body.add((8 * sc + bit, row))
    near = lambda d: {(x + dx, y + dy) for x, y in body for dx, dy in d}
    outline = near(((1, 0), (-1, 0), (0, 1), (0, -1))) - body
    zone = {(x, y) for x, y in near([(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)]) if 0 <= x < 24 and 0 <= y < 24} - body
    if len(_FCACHE) > 4096:
        _FCACHE.clear()
    r = _FCACHE[key] = (body, outline, zone)
    return r


def char_of(mem):
    """Which character's graphics the game memory holds (0-4), None: none."""
    now = bytes(mem[GFX:GFX + CHAR_BYTES])
    return next((n for n, d in enumerate(CHAR_SETS) if d == now), None)


CHAR_SETS = []                          # apply(): the five characters' graphics
TILE_CELLS = []                         # apply(): the tiles as the sheet numbers them (tile_cells)


def model_layer(mem, want, painted=(), rim=True):
    """The sprite layer the rule gives: each figure's body 1 and outline 2, a painted graphic's paint over them, later
    figures on top, inside the clip."""
    out = {}
    for x, y, col, g, fl, item in want:
        body, outline, zone = figure_pixels(mem, g, fl, item)
        char = None if item or g >= NCHAR else char_of(mem)
        paint = painted[(item, char, g)] if (item, char, g) in painted else {}
        layers = [(2, p) for p in outline if rim] + [(1, p) for p in body] + \
            [(v, (24 - dx if fl else dx - 1, dy - 1)) for (dx, dy), v in paint.items()]
        for v, (dx, dy) in layers:
            px, py = x + dx, y + dy
            if 0 <= px < 256 and 0 <= py < CLIP_Y:
                out[(px, py)] = v
    return out


def erase_boxes(mem):
    """Item slots holding 254 at the pass: 0x9D21 puts the room tiles back over the item's 24 x 24 box after the figures
    were drawn, so for that one frame the original shows no figure pixel inside the box (the sprites show the figure)."""
    out = []
    for a in ITEMS:
        if mem[a + 2] == 254:
            out.append((mem[a] & 0xF8, mem[a + 1]))
    return out


def _in_boxes(x, y, boxes):
    return any(bx <= x < bx + 24 and by <= y < by + 24 for bx, by in boxes)


def composite_check(orig, patched, ns, boxes=(), mem=None, want=(), rim=True):
    """The screen the player sees (the patched screen under the sprites) against the original's screen, as pixels, and
    the sprite layer against the rule's model (body, 1-pixel up / down / left / right outline, draw order).
    boxes: item erase boxes (erase_boxes), where the original's figure pixels are gone for one frame. Inside a figure's
    own cleared surround (zone) the original shows no scenery: the build shows the outline or the scenery there.
    -> (opaque sprite pixels, pixels that differ, pixels that differ inside an erase box, layer pixels unlike the model)."""
    layer = sprite_layer(ns)
    zone = set()
    for x, y, col, g, fl, item in want:
        zone.update((x + dx, y + dy) for dx, dy in figure_pixels(mem, g, fl, item)[2])
    bad = erased = 0
    for (x, y), v in layer.items():
        if v == 1 and not pix(orig, x, y):
            if boxes and _in_boxes(x, y, boxes):
                erased += 1
            elif (x, y) not in zone:            # a later figure's surround cleared it in the original
                bad += 1
    for a in _diffs(orig, patched, hwaddr.SCREEN, hwaddr.ATTR):
        y = (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)
        x0 = (a & 31) * 8
        d = orig[a] ^ patched[a]
        for b in range(8):
            if d & (0x80 >> b) and (x0 + b, y) not in layer and (x0 + b, y) not in zone:
                bad += 1
    shape = 0
    if mem is not None:
        exp = model_layer(mem, want, rim=rim)
        shape = sum(1 for k in set(exp) | set(layer) if exp.get(k, 0) != layer.get(k, 0))
    return len(layer), bad, erased, shape


def paint_check(ns, mem, want, painted):
    """The layer of a painted build against the model with the paint -> pixels that differ."""
    layer, exp = sprite_layer(ns), model_layer(mem, want, painted)
    return sum(1 for k in set(exp) | set(layer) if exp.get(k, 0) != layer.get(k, 0))


def _run(sim, stop, watch=(), limit=2000000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, seen = 0, set()
    while not stop(R):
        if R[24] in watch:
            seen.add(R[24])
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False, seen
    return True, seen


def hook_event(patch, kind, mem, R, ns, alt, Sim, speed=0, play=None):
    """Run the original and the patched game from one state to the caller's return. kind 'f' the figure pass (0x9B22),
    'h' a hide (room set-up, leaving play), 't' a tile change, 'i' the colour cells inverted (Clean scenery). play: the
    build's own play area (PlayArea). -> (failures, original memory after, patched memory after, extra)."""
    from .simpool import machine
    f = []
    sp0 = R[12]
    ret = mem[sp0] | mem[(sp0 + 1) & 0xFFFF] << 8

    def stop(r):                                 # leaving play goes to the front end and does not come back: compared where
        if R[24] == LEAVE:                      # the menu has cleared the screen
            return r[24] == CLEARED
        return r[24] == ret and r[12] == (sp0 + 2) & 0xFFFF
    o = bytearray(mem)
    so = machine(Sim, o, list(R), 'o', copy=True)
    done, seen = _run(so, stop, watch=(FOREGROUND,))
    if not done:
        return ['original did not return'], None, None, {}
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    pb = patched_mem(patch, mem, alt)
    for (lo, hi), part in zip(PlayArea.PARTS, play or ()):
        pb[lo:hi] = part
    start = bytes(pb)
    sp = machine(Sim, pb, list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, speed=speed, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    low = [sp0]
    stand = Standing(ns, nm, patch.clean and BUILT not in patch.clean_skip) if kind == 'h' else None
    t0 = nm.now()
    stores = 0
    try:
        n, ops, m, Rr = 0, sp.opcodes, sp.memory, sp.registers
        while not stop(Rr):
            pc = Rr[24]
            if pc in STORES and m[pc] in (0x02, 0x12):
                stores += 1
            if stand and (pc in (BUILT, RDRAW, CELL_LOOP, CLEAR) or m[pc] == 0xED):
                stand.look(m, Rr)
            ops[m[pc]]()
            if Rr[12] < low[0] and sp0 - Rr[12] < 0x8000:      # not-address: size, mask or offset
                low[0] = Rr[12]
            n += 1
            if n > 2000000:                                    # not-address: instruction budget
                return ['patched did not return'], None, None, {}
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None, {}
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig                # not a hook cost: the original's own T over the same span
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if nm.mapped or nm.badmap or nm.slot3 is not None:
        f.append(('state page left mapped or a stray MMU 5 write', nm.mapped, nm.badmap))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if stand:
        stand.end()
        f += stand.bad[:2]
        if stand.moments != (3 if R[24] == LEAVE else 17):      # not-address: the picture whole, then 2 thirds or 16 rows
            f.append(('the picture was not seen going', stand.moments))
    if any(tuple(v) != OPEN for v in ns.clip.values()):
        f.append(('a clip window left closed', [list(v) for v in ns.clip.values()]))
    if stores:
        f.append(('the patched build stored figure bytes', stores))
    pa = bytes(sp.memory)
    md = []
    for a in _diffs(oa, pa, hwaddr.SCREEN):
        if 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE:
            continue
        if a in SITE_BYTES:
            continue
        if hwaddr.SCREEN <= a < hwaddr.ATTR and kind in 'fh':
            continue                             # the pixels: composite_check
        if play and any(lo <= a < hi for lo, hi in PlayArea.PARTS) and pa[a] == (start[a] if oa[a] == mem[a] else oa[a]):
            continue                             # as the build had it, or changed as the original changes it
        if BUF <= a < BUF_END and pa[a] == start[a]:
            continue                             # a figure byte the original put in the buffer: the patched leaves it out
        md.append(a)
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if ns.state[V_BAD]:
        f.append(('figures dropped', ns.state[V_BAD]))
    return f, oa, pa, {'foreground': FOREGROUND in seen, 'moments': stand.moments if stand else 0}


def cell_shown(mem, cell):
    """(attribute, 8 bytes) of a play-area cell (0-511) as the screen holds it."""
    y, x = divmod(cell, 32)
    a = hwaddr.SCREEN | (y & 0x18) << 8 | (y & 7) << 5 | x
    return mem[hwaddr.ATTR + cell], bytes(mem[a + 256 * k] for k in range(8))


def clean_check(patch, ns, mem, room):
    """Layer 2 after an event: room = the room on show, None = off. -> [(what, count)]: every pixel the sheet's, none left of
    an older room or tile, each on a coloured pixel, and each entry's cell exactly the tile it was made for."""
    on = bool(ns.nr.get(0x69, 0) & 0x80)
    if on != (room is not None):
        return [('Layer 2 %s' % ('on with no room on show' if on else 'off in play'), 1)]
    if room is None:
        return []
    tiles = mem[ROOM_MAP:ROOM_MAP + MAP_CELLS]
    want = cleanscenery.expected(patch.sheet, room, tiles, map_number)
    layer = cleanscenery.layer2(l2_shown(ns), CLIP_Y)
    turned = 0x3F if ns.nr.get(0x43, 0) & 4 else 0          # not-address: the inverted colour cells' palette
    shown = {}

    def screen(x, y):
        c = (y >> 3) * 32 + (x >> 3)
        if c not in shown:
            shown[c] = cell_shown(mem, c)
        attr, rows = shown[c]
        return cleanscenery.cell_colours(attr ^ turned)[0 if rows[y & 7] & (0x80 >> (x & 7)) else 1]
    out = cleanscenery.problems(layer, want, screen)
    n = 0
    for cell, k in patch.sheet['rooms'].get(str(room), ()):
        e = patch.sheet['entries'][k]
        if tiles[cell] == map_number(e['tile']):
            attr, rows = cell_shown(mem, cell)
            n += cleanscenery.tile_mark((attr ^ turned, rows)) != patch.sheet['marks'][str(e['tile'])]
    if n:
        out.append(('an entry on a cell that is not its tile', n))
    return out


class PlayArea:
    """The build's own play area (screen, colour cells, back buffer) over a replay of the original. Every event starts from the
    original's memory, whose screen and buffer still hold figures and items the build never drew; the build's own is what
    its events left there, plus what the original's other code changed since."""
    PARTS = ((hwaddr.SCREEN, hwaddr.SCREEN + 0x1000), (hwaddr.ATTR, hwaddr.ATTR + MAP_CELLS), (BUF, BUF_END))   # not-address: 128 lines

    def __init__(self):
        self.now = self.last = None

    def before(self, mem):
        """mem = the original's memory at an event -> the build's play area then: [bytes per part]."""
        if self.now is None:
            self.now = [bytearray(mem[lo:hi]) for lo, hi in self.PARTS]
        else:
            for (lo, hi), part in zip(self.PARTS, self.now):
                for a in _diffs(self.last, mem, lo, hi):
                    part[a - lo] = mem[a]
        return self.now

    def after(self, orig, patched):
        self.last, self.now = orig, [bytearray(patched[lo:hi]) for lo, hi in self.PARTS]


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every figure pass and hide run original and patched from the same state to
    the caller's return and compare registers (R included), memory and the screen the player sees (the patched screen
    under the sprites, pixel by pixel, against the original's). -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns(patch)
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    states = []
    vis_cells = set()
    seen_col = {}
    hits = collections.Counter()
    st = {'frame': 0}
    fr = collections.Counter()
    pace = collections.defaultdict(list)
    rooms_seen, area = set(), PlayArea()
    room = [None]                               # Clean scenery: the room on show
    KIND = {DRAW: 'f', TILE1: 't', TILE2: 't', INVERT: 'i'}
    sites_hook = {COMMIT: 3, CELL: 3, CLEAR: 3, **CLEAN_SITES} if patch.clean else SITES_HOOK     # not-address: lengths, as there
    interiors = {a + k: a for a, n in sites_hook.items() for k in range(1, n)}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in interiors or pc in INTERIORS or pc in (COMMIT, BUILT, RDRAW, CELL, CLEAR):
            return
        R = list(sim.registers)
        mem = flat64(sim.memory)
        kind = KIND.get(pc, 'h')
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, R, bytes(mem), ns.copy()))
        shown_before = shown_sprites(ns)
        t_b = ns.pace[kind] - ns.pace[kind + 'o']
        fl, oa, pa, info = hook_event(patch, kind, mem, R, ns, alt, Sim, play=area.before(mem) if patch.clean else None)
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        fr[kind] += 1
        if oa is not None:
            A = hwaddr.ATTR
            c['visible colour cells the original wrote'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if oa[A + k] != mem[A + k]) if kind == 'f' else 0
            c['visible colour cells a converted hook wrote (figure colour)'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if pa[A + k] != oa[A + k])
        if patch.clean and pa is not None:
            if kind == 'h':
                room[0] = pa[ROOM_NO] if pc == ROOM else None
                c['Clean scenery: %s' % HIDES[pc]] += 1
            c['Clean scenery: %s' % {'f': 'passes', 'h': 'hides', 't': 'tile changes', 'i': 'inversions'}[kind]] += 1
            if not fl:
                fl += clean_check(patch, ns, pa, room[0])
            area.after(oa, pa)
            if room[0] is not None:
                c['Clean scenery: most pixels on Layer 2'] = max(c['Clean scenery: most pixels on Layer 2'], CLIP_Y * 256 - l2_shown(ns).count(0))
                rooms_seen.add(room[0])
                c['Clean scenery: rooms seen'] = len(rooms_seen)
        if kind == 'h':
            c['hides (%s)' % HIDES[pc]] += 1
            c['sprites on at a hide'] += shown_before
            c['moments of a picture going compared'] += info.get('moments', 0)
            if not fl and shown_sprites(ns):
                fl.append(('sprites left on at a room set-up or leaving play', shown_sprites(ns)))
        if kind == 'f' and oa is not None:
            c['passes'] += 1
            want = expected_figures(mem)
            c['figures'] += len(want)
            c['most figures'] = max(c['most figures'], len(want))
            if not fl:
                if info.get('foreground'):
                    # Not covered: the foreground block drawn over the explorer; the explorer's sprite stays in front
                    c['passes with the foreground block over the explorer (not covered)'] += 1
                    n, bad, fg, shape = composite_check(oa, pa, ns, [(mem[FIGS], mem[FIGS + 1])] + erase_boxes(mem), mem, want, patch.rim)
                    c['  explorer pixels in front of the foreground block'] += fg
                else:
                    n, bad, erased, shape = composite_check(oa, pa, ns, erase_boxes(mem), mem, want, patch.rim)
                    if erased:
                        c['passes where an item erase box hides figure pixels for one frame (sprites show them)'] += 1
                        c['  figure pixels inside item erase boxes'] += erased
                c['sprite pixels compared'] += n
                if bad:
                    fl.append(('the screen differs from the original', bad))
                if shape:
                    fl.append(('sprite pixels unlike the rule (body, 1-pixel up / down / left / right outline)', shape))
                cells = set()
                for x, y, col, g, f, item in want:
                    cells.update((r >> 3) * 32 + q for r in range(y >> 3, min((y + 23) >> 3, 15) + 1)
                                 for q in range(x >> 3, min((x + 23) >> 3, 31) + 1))
                vis_cells.update(cells)
                A = hwaddr.ATTR
                c['attribute cells under figures and items checked'] += len(cells)
                sq = sum(1 for k in cells if pa[A + k] != oa[A + k])
                if sq:
                    fl.append(('an attribute square under a figure or item (not the scenery\'s own cell)', sq))
                got = [(a[0] | (a[2] & 1) << 8, a[1], a[2] >> 4) for a in ns.attrs[:4 * len(want):4]]
                exp = [(x + 31, y + 31, col) for x, y, col, g, f, item in want]
                c['figure colours checked'] += len(want)
                if got != exp or shown_sprites(ns) != 4 * len(want):
                    fl.append(('sprites differ from the figures (place, colour or count)', exp[:3], got[:3]))
                for k, (x, y, col, g, f, item) in enumerate(want):       # one colour a type, at every moment
                    t = 'explorer' if not item and mem[FIGS + 2] == g and k == 0 and mem[FIGS + 2] != EMPTY else ('item' if item else 'figure', g)
                    shown = got[k][2] if k < len(got) else None
                    if seen_col.setdefault(t, shown) != shown:
                        fl.append(('a figure type changed colour between moments', t, seen_col[t], shown))
                c['figure types seen (one colour each)'] = len(seen_col)
            c['pattern cache misses on show'] = ns.state[V_FORCE]
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
        for k in ('T', 'f', 'h', 't', 'i'):
            pace[k].append(fr[k])
        fr.clear()
        if progress and st['frame'] % 5000 == 0:
            progress(st['frame'], c)
    fc, err = RZ.trace(rzx_path, PCS | set(sites_hook) | set(interiors), on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in interiors.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['visible colour cells checked'] = len(vis_cells)
    if patch.clean:
        c['Clean scenery: lines from a frame\'s top to the change, first'], c['Clean scenery: lines from a frame\'s top to the change, last'] = min(ns.late or [0]), max(ns.late or [0])
    c['hooks never run'] = sum(1 for a in sites_hook if not hits[a])
    for k in 'fhti':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
            c['calls a frame worst %s' % k] = max(pace[k])
    if pace['T']:
        n = len(pace['T'])
        c['extra T a frame mean'] = int(sum(pace['T']) / n)
        c['extra T a frame worst'] = max(pace['T'])
        c['original T total'] = int(sum(v for k, v in ns.pace.items() if k.endswith('o')))
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#') and not k.endswith('o')))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected figure-pass state again at the four speeds (speed given back, registers, memory, the screen)."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    for kind, R, mem, ns0 in states:
        if kind != 'f':
            continue
        for speed in hooklib.CLOCKS:
            ns = ns0.copy()
            fl, oa, pa, info = hook_event(patch, kind, bytearray(mem), R, ns, alt, Sim, speed=speed)
            c['cases'] += 1
            if not fl:
                fg = [(mem[FIGS], mem[FIGS + 1])] if info.get('foreground') else []
                n, bad, erased, shape = composite_check(oa, pa, ns, fg + erase_boxes(mem), mem, expected_figures(mem))
                if bad:
                    fl.append('the screen differs from the original')
                if shape:
                    fl.append('sprite pixels unlike the rule')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    c.update(hide_unit(patch, states))
    c.update(paint_unit(patch, states))
    c.update(cache_unit(patch, states))
    return c


def trial_paint(states, peek):
    """A made-up colour map over every graphic the collected figure passes show (every character's, for the explorer): every
    third byte painted, set and clear pixels alike, in all the indexes 1-15."""
    cmap = {}
    for kind, R, mem, ns0 in states:
        for x, y, col, g, fl, item in expected_figures(mem) if kind == 'f' else ():
            for char in (None,) if item or g >= NCHAR else range(len(CHARS)):
                base = graphic_at(item, char, g)
                for a in range(base, base + FIG_BYTES, 3):
                    cmap['%04X' % a] = [peek(a), 0, [(a + 5 * b) % 16 for b in range(8)]]
    return cmap


def paint_unit(patch, states, table=True):
    """Each collected figure pass, with each of the five characters, in a build painted with trial_paint, from an empty
    pattern cache, plain and mirrored: the layer against the model with the paint. table=False: the paint left out of the
    build (the negative control)."""
    c = collections.Counter()
    alt, Sim = alt_of(patch), _rw()
    mems = [st[2] for st in states if st[0] == 'f']
    if not mems:
        return c

    def peek(a):
        return CHAR_SETS[CHARS.index(max(b for b in CHARS if b <= a))][a - max(b for b in CHARS if b <= a)] if a >= 0x10000 else mems[0][a]
    cmap = trial_paint(states, peek)
    tab, banks = paint_banks(peek, cmap)
    plan = paint_plan(peek, cmap)
    for n, (kind, R, mem, ns0) in enumerate(st for st in states if st[0] == 'f'):
        for char, flip in [(k, f) for k in range(len(CHARS)) for f in (0, 0x80)]:
            m = bytearray(mem)
            m[GFX:GFX + CHAR_BYTES] = CHAR_SETS[char]
            for k in range(5):
                m[FIGS + 4 * k + 3] ^= flip
            ns = Ns(patch)
            if table:
                ns.state[PPAGE:PPAGE + len(tab)] = tab
                ns.paint = {2 * b + k: d[k * 0x2000:(k + 1) * 0x2000] for b, d in banks.items() for k in (0, 1)}
            fl, oa, pa, info = hook_event(patch, kind, m, R, ns, alt, Sim)
            c['paint cases'] += 1
            if fl or paint_check(ns, m, expected_figures(m), plan):
                c['painted build unlike the paint!'] += 1
    return c


def cache_unit(patch, states):
    """Leaving play from each collected state (a recording leaves play once at most), to the menu's cleared screen: as the
    original, the figures standing until their third is cleared (hook_event), and the pattern cache emptied: the next game may
    have another character under the same graphic numbers."""
    c = collections.Counter()
    alt, Sim = alt_of(patch), _rw()
    for kind, R, mem, ns0 in states:
        ns, regs = ns0.copy(), list(R)
        regs[24] = LEAVE
        c['leave cases'] += 1
        c['leave cases with figures on show'] += bool(shown_sprites(ns))
        fl = hook_event(patch, 'h', bytearray(mem), regs, ns, alt, Sim)[0]
        for k in fl:
            c['leaving play: %s!' % (k[0] if isinstance(k, tuple) else k)] += 1
        if shown_sprites(ns):
            c['sprites left on after leaving play!'] += 1
        if any(ns.state[KEYS + 2 * e + 1] != 0xFF for e in range(NENT)):
            c['an image of the last character kept after leaving play!'] += 1
    return c


MAXSPR = 64                             # not-address: the engine's sprite numbers 0-63 (asm MAXSPR)


def hide_unit(patch, states):
    """hooklib.hide_cases: each collected hide state again with sprites 0-63 shown first, at the four speeds: every one
    must be off after the hook."""
    alt = alt_of(patch)
    Sim = _rw()
    hs = [st for st in states if st[0] == 'h']

    def run(pc, st, speed):
        kind, R, mem, ns0 = st
        ns = ns0.copy()
        for i in range(MAXSPR):
            ns.attrs[i][3] |= 0x80
        fl, oa, pa, info = hook_event(patch, 'h', bytearray(mem), R, ns, alt, Sim, speed=speed)
        return [k[0] if isinstance(k, tuple) else k for k in fl], [i for i, a in enumerate(ns.attrs) if a[3] & 0x80]
    c = collections.Counter()
    for pc, name in HIDES.items():                 # each hook from the states captured at its own entry
        c.update(hooklib.hide_cases([st for st in hs if st[1][24] == pc], {pc: name}, run))
    c['hide cases'] = sum(v for k, v in c.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    return c


def clean_unit(patch, states):
    """The option Clean scenery beyond the recording, from a collected play state: every one of the 72 rooms set up in turn;
    in each, up to six of its changed cells given another tile and their own back, by both of the game's routines; the colour
    cells inverted and put back; then leaving play. After each step registers, memory and Layer 2 (clean_check)."""
    from .simpool import machine
    c = collections.Counter()
    play = next((st for st in states if st[0] == 'f'), None)
    if play is None:
        return c
    alt, Sim = alt_of(patch), _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    _, regs, mem, ns0 = play
    mem, ns = bytearray(mem), ns0.copy()
    ns.clean, ns.l2, ns.nr = Ns(patch).clean, Ns(patch).l2, Ns(patch).nr     # this build's own page, Layer 2 clear

    def step(what, kind, pc, room, a=None, hl=None):
        nonlocal mem
        R = list(regs)
        R[24] = pc
        if a is not None:
            R[0] = a
        if hl is not None:
            R[6], R[7] = hl >> 8, hl & 0xFF
        fl, oa, pa, _ = hook_event(patch, kind, mem, R, ns, alt, Sim)
        c['clean cases: ' + what] += 1
        if not fl:
            fl = clean_check(patch, ns, pa, room)
        for k in fl:
            c['clean %s: %s!' % (what, k[0] if isinstance(k, tuple) else k)] += 1
        if oa is not None:
            mem = bytearray(oa)
    for room in range(NROOMS):
        mem[ROOM_NO] = room
        step('rooms', 'h', ROOM, room, a=room)
        cells = [cell for cell, _k in patch.sheet['rooms'].get(str(room), ())]
        for n, cell in enumerate(cells[::max(1, len(cells) // 6)][:6]):
            at, tile = ROOM_MAP + cell, mem[ROOM_MAP + cell]
            for t in (tile ^ 1, tile):
                step('tile changes', 't', (TILE2, TILE1)[n & 1], room, a=t, hl=at)
        if cells:
            step('inversions', 'i', INVERT, room)
            step('inversions', 'i', INVERT, room)
    R = list(regs)
    R[24] = LEAVE
    sp = machine(Sim, patched_mem(patch, mem, alt), R, 'p', copy=True)
    nm = _Nm(sp, ns, speed=0, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    done, _ = _run(sp, lambda q: q[24] == CLEARED)
    c['clean cases: leaving play'] += 1
    if not done or nm.mapped or clean_check(patch, ns, mem, None):
        c['clean leaving play: Layer 2 left on!'] += 1
    return c


CLEAN_NEGATIVES = ('clean: tile changes not followed', 'clean: room set-ups not followed', 'clean: the last room left on',
                   'clean: inverted colours not followed', 'clean: left on after leaving play', 'clean: one cell to the right',
                   'clean: a colour not in the sheet', 'clean: a black pixel coloured', 'clean: drawn without the tile test',
                   'clean: R not handed back', 'clean: the beam not waited for')


def clean_negatives(patch):
    """[(name, a broken build with the option)] for clean_unit."""
    def page(f):
        return lambda: Patch(clean=True, clean_page=f)

    def bytes_out(old, new, first=False):
        def f(p, s):
            i = p.find(old)
            if i < 0 or not first and p.count(old) != 1:
                raise ValueError('negative control: bytes %s' % old.hex())
            return p[:i] + new + p[i + len(old):]
        return f

    def shapes(p, s, f):
        """f(tile, [offset, colour, ...] as a list) for every shape of the page."""
        q, at = bytearray(p), int.from_bytes(p[s['CS_SHP'] - SLOT5:s['CS_SHP'] - SLOT5 + 2], 'little') - SLOT5
        for k in range(len(patch.sheet['entries'])):
            i = int.from_bytes(q[at + 2 * k:at + 2 * k + 2], 'little') - SLOT5
            n = q[i + 1]
            q[i + 2:i + 2 + 2 * n] = f(k, list(q[i + 2:i + 2 + 2 * n]))
        return bytes(q)

    def black(k, px):                           # the first pixel moved onto one the game leaves black
        attr, data = TILE_CELLS[patch.sheet['entries'][k]['tile']]
        ink = cleanscenery.cell_colours(attr)[0]
        px[0] = next(8 * y + x for y in range(8) for x in range(8) if bool(data[y] & (0x80 >> x)) != bool(ink)) if k == 0 else px[0]
        return bytes(px)

    def right(p, s):
        q, at = bytearray(p), s['CS_ROOMS'] - SLOT5
        for r in patch.sheet['rooms']:
            i = int.from_bytes(q[at + 2 * int(r):at + 2 * int(r) + 2], 'little') - SLOT5
            for k in range(q[i]):
                q[i + 1 + 3 * k] = (q[i + 1 + 3 * k] + 1) & 0xFF
        return bytes(q)
    walk = b'\xCD' + patch.syms['cs_walk'].to_bytes(2, 'little')

    def leave():                                # hide_sprites's NEXTREG 0x69,A goes to a register nothing uses
        return Patch(clean=True, rom_code=_rom_with(patch, b'\xED\x92\x69', b'\xED\x92\x7F', patch.syms['e_clear'] - ROM_ORG))

    def off_r():
        i = patch.rom_code.find(b'\xCD' + patch.syms['hlib_r_set'].to_bytes(2, 'little'), patch.syms['e_build'] - ROM_ORG)
        code = bytearray(patch.rom_code)
        code[i - 1] = (code[i - 1] + 1) & 0x7F
        return Patch(clean=True, rom_code=bytes(code))

    make = (lambda: Patch(clean=True, clean_skip=(TILE1, TILE2)), lambda: Patch(clean=True, clean_skip=(BUILT,)),
            page(bytes_out(walk, bytes(3), first=True)), lambda: Patch(clean=True, clean_skip=(INVERT,)), leave, page(right),
            page(lambda p, s: shapes(p, s, lambda k, px: bytes(px[:1] + [px[1] ^ 1] + px[2:]) if k == 0 else bytes(px))),
            page(lambda p, s: shapes(p, s, black)), page(bytes_out(b'\xBE\x20', b'\xBE\x06')), off_r,
            lambda: Patch(clean=True, rom_code=_rom_with(patch, b'\x7C\xB5\x20', b'\x7C\xB5\x06', patch.syms['e_build'] - ROM_ORG)))      # JR NZ -> LD B
    return list(zip(CLEAN_NEGATIVES, [f() for f in make]))


def _rom_with(patch, old, new, start=0):
    code = bytearray(patch.rom_code)
    i = code.find(old, start)
    if i < 0:
        raise ValueError('negative control: bytes %s not in the hooks' % old.hex())
    code[i:i + len(old)] = new
    return bytes(code)


NEGATIVES = ('sprites never shown', 'figures left in the buffer', 'R not handed back', 'sprites left on at room set-up',
             'stale pattern cache', 'colour changes between moments', 'item left as attribute squares',
             'attribute square left after an item moves', 'diagonal outline pixel', '2-px outline', 'paint left out',
             'images kept after leaving play', 'figures gone before the room is drawn', 'figures over the new room',
             'figures gone before the menu clears')
V_G, V_COL = 0xA009, 0xA00B             # not-address: the state page's V_G / V_COL as the hooks address them (asm)
SQUARE = 0x5910                         # not-address: an attribute cell mid play area (the broken build's colour square)


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'paint left out':               # auto runs paint_unit(table=False) for it
            continue
        if n == 'sprites never shown':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0\xED\x92\x38', b'\xF6\x40\xED\x92\x38'))
        elif n == 'sprites left on at room set-up':
            p = Patch(hide=False)
        elif n == 'figures left in the buffer':
            p = Patch(keep_stores=True)
        elif n == 'colour changes between moments':    # the type's table lookup becomes LD A,R / AND 0xF0 / NOP
            old = b'\x3A' + V_G.to_bytes(2, 'little') + b'\x6F\x7E'
            p = Patch(rom_code=_rom_with(patch, old, b'\xED\x5F\xE6\xF0\x00'))
        elif n == 'item left as attribute squares':    # the item plotter's stores kept: items drawn in their cells' colours
            p = Patch(keep_item_stores=True)
        elif n == 'attribute square left after an item moves':   # the colour goes into an attribute cell, never put back
            old = b'\x32' + V_COL.to_bytes(2, 'little')
            p = Patch(rom_code=_rom_with(patch, old, b'\x32' + SQUARE.to_bytes(2, 'little')))
        elif n == 'diagonal outline pixel':
            p = Patch(outline='diag')
        elif n == '2-px outline':
            p = Patch(outline='thick')
        elif n == 'images kept after leaving play':
            p = Patch(rom_code=_rom_with(patch, b'\x36\xFF\x2C\x2C\x10', b'\x7E\x00\x2C\x2C\x10'))
        elif n == 'figures gone before the room is drawn':       # e_draw cuts all 128 lines at once, not row 0 (LD A,8)
            p = Patch(rom_code=_rom_with(patch, b'\x3E\x08', b'\x3E\x80', patch.syms['e_draw'] - ROM_ORG))
        elif n == 'figures over the new room':  # e_cell a row late (ADD A,8 -> ADD A,0)
            p = Patch(rom_code=_rom_with(patch, b'\xC6\x08', b'\xC6\x00', patch.syms['e_cell'] - ROM_ORG))
        elif n == 'figures gone before the menu clears':         # e_clear cuts both thirds at once (LD A,64)
            p = Patch(rom_code=_rom_with(patch, b'\x3E\x40', b'\x3E\x80', patch.syms['e_clear'] - ROM_ORG))
        elif n == 'stale pattern cache':        # the key without the mirror bit: a mirrored figure reuses the plain image
            p = Patch(rom_code=_rom_with(patch, b'\xDD\x7E\x03\xE6\x80', b'\xDD\x7E\x03\xE6\x00'))
        else:                                   # e_commit's R correction off by one
            s = patch.syms
            at = s['e_commit'] - ROM_ORG
            call = b'\xCD' + s['hlib_r_set'].to_bytes(2, 'little')
            i = patch.rom_code.find(call, at)
            code = bytearray(patch.rom_code)
            code[i - 1] = (code[i - 1] + 1) & 0x7F
            p = Patch(rom_code=bytes(code))
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes at start.tail."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = s.banks[5] + s.banks[2] + s.banks[0]
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + patch.max_tail]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


VIS_METHOD = ('attribute bytes each figure pass and hide writes, original and hook build, at every event of the replay; '
              'cells checked = the screen cells under the figures and items of the passes compared')
VIS_ZERO = ('the plotters 0x9C7E and 0x9DF8 write pixels only and no figure routine writes an attribute: a figure takes the '
            'ink of the cell it is in, so no cell ever holds a figure colour')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (figures and items -> sprites over the copied screen; scenery, HUD and text stay on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    bare = os.path.join(out, name + '_nooutline.nex')     # the NXC option: the same hooks, one table of the state page
    zt.convert(z80, bare, TAIL, True, quiet=True, patch=Patch(outline='none'))
    bad3 = boot_check(bare, z80, Patch(outline='none'))
    say('Toggle    : "%s"  %s  %s  boot %s' % (figoutline.MENU, os.path.basename(bare), md5(bare), 'OK' if not bad3 else 'MISMATCH %s' % str(bad3[:3])[:200]))
    clean = {}                                  # the option Clean scenery: its own bank, with and without the outlines
    for rim, tag in (('orth', '_clean'), ('none', '_clean_nooutline')):
        clean[rim] = os.path.join(out, name + tag + '.nex')
        zt.convert(z80, clean[rim], TAIL, True, quiet=True, patch=Patch(clean=True, outline=rim))
        b = boot_check(clean[rim], z80, Patch(clean=True, outline=rim))
        bad3 = bad3 + b
        say('Option    : "%s"%s  %s  %s  boot %s' % (cleanscenery.MENU, '' if rim == 'orth' else ' + "%s"' % figoutline.MENU,
            os.path.basename(clean[rim]), md5(clean[rim]), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain),
                       colours=cleanscenery.outputs(os.path.basename(clean['orth'])),
                       toggles=figoutline.toggle(os.path.basename(bare), colours=cleanscenery.outputs(os.path.basename(clean['none']))),
                       other=[]), f, indent=1)
    ok = not bad and not bad2 and not bad3
    outcomes = {}
    quick = getattr(a, 'quick', None)
    hide_cases = 0
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames; figure passes %d (figures %d, most %d); %d sprite pixels compared; hook T total %d -> %s' % (
            os.path.basename(r), cc['frames'], cc['passes'], cc['figures'], cc['most figures'], cc['sprite pixels compared'],
            cc['hook T total'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; worst calls a frame: %s' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('calls a frame worst')}))
        say('            extra T a frame: mean %d, worst %d (of %d T a 128K frame); pattern cache misses on show %d' % (
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908, cc['pattern cache misses on show']))
        say('            colours: %d figure colours checked; hides %d room, %d leave (sprites on at a hide %d; %d moments of a picture going); '
            'passes with the foreground block over the explorer (not covered) %d; passes with an item erase box over a figure %d' % (
                cc['figure colours checked'], cc['hides (room)'], cc['hides (leave)'], cc['sprites on at a hide'],
                cc['moments of a picture going compared'],
                cc['passes with the foreground block over the explorer (not covered)'],
                cc['passes where an item erase box hides figure pixels for one frame (sprites show them)']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells a converted hook wrote (figure colour)'],
               cc['visible colour cells the original wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
            VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'cells the pass wrote'))
        nb = Patch(outline='none')
        _applied(nb, z80)
        nc = verify(nb, r, stop=min(quick or 3000, 3000))[0]
        nf = {k: v for k, v in nc.items() if k.endswith('!')}
        ok = ok and not nf and nc['passes'] > 0
        say('Option    : %s: %d frames, %d figure passes -> %s' % (figoutline.MENU, nc['frames'], nc['passes'], 'IDENTICAL' if not nf else 'FAILED %s' % nf))
        cp = _applied(Patch(clean=True), z80)
        cc, ex, cstates = verify(cp, r, stop=quick, collect=3)
        cf = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not cf and cc['Clean scenery: passes'] > 0
        say('Option    : %s: %d frames, %s; extra T/call %s -> %s' % (cleanscenery.MENU, cc['frames'], ', '.join(
            '%s %d' % (k[15:], v) for k, v in sorted(cc.items()) if k.startswith('Clean scenery: ')),
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')}, 'IDENTICAL' if not cf else 'FAILED %s %s' % (cf, str(ex)[:200])))
        cn = verify(_applied(Patch(clean=True, outline='none'), z80), r, stop=min(quick or 3000, 3000))[0]
        cu = clean_unit(cp, cstates)
        cu.update(unit_tests(cp, cstates))
        cf = {k: v for c in (cn, cu) for k, v in c.items() if k.endswith('!')}
        ok = ok and not cf and cu['clean cases: rooms'] == NROOMS and cn['Clean scenery: passes'] > 0
        say('            with %s: %d passes; unit: %s -> %s' % (figoutline.MENU, cn['passes'], ', '.join(
            '%s %d' % (k, v) for k, v in sorted(cu.items()) if 'cases' in k), 'PASS' if not cf else 'FAIL %s' % cf))
        for n, p in clean_negatives(cp):
            k = sum(v for kk, v in clean_unit(_applied(p, z80), cstates).items() if kk.endswith('!'))
            outcomes[n] = outcomes.get(n) or bool(k)
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED'))
        _applied(patch, z80)
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected states x 4 speeds), %d hide cases (sprites 0-63 shown first) -> %s' % (
            u['cases'], u['hide cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        hide_cases += u['hide cases']
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 3000, 3000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            if n == 'sprites left on at room set-up':     # the hide states are also run with every sprite shown
                k += sum(v for kk, v in hide_unit(p, states).items() if kk.endswith('!'))
            if n in ('images kept after leaving play', 'figures gone before the menu clears'):
                k += sum(v for kk, v in cache_unit(p, states).items() if kk.endswith('!'))
            got = bool(k) if nc['passes'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
        k = paint_unit(patch, states, table=False)['painted build unlike the paint!']
        outcomes['paint left out'] = bool(k)
        say('Paint     : %d painted cases (five characters, plain and mirrored); negative, paint left out: %s' % (u['paint cases'], 'caught' if k else 'MISSED'))
    if a.rzx:
        ok = ok and hide_cases > 0
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv):
    """python -m nexclash.terramex sheet SPRITE_BUILD.nex STEM: the painting sheet of the build's own game memory."""
    if len(argv) != 3 or argv[0] != 'sheet':
        raise SystemExit(_main.__doc__)
    print('%d figures' % sheets(nex_peek(open(argv[1], 'rb').read()), argv[2]))


if __name__ == '__main__':
    import sys
    _main(sys.argv[1:])
