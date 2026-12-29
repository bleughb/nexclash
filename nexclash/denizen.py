"""Denizen (Players 1988, a 128K snapshot waiting in BASIC, run in 48K memory): the robot, the aliens, the explosions and the
muzzle flame as hardware sprites over the bare rooms. Facts and design: games/denizen.md; hooks: asm/denizen_hooks.asm; the
game's places: docs/sites/denizen.json (no game address stands in this module).

The game draws a room's tiles into a back buffer each pass, then each figure masked, then copies the buffer to the screen. In a
lit room the build leaves the two figure plotters out, waits and counts R for their time, and shows the figures' ready-made
pictures at the HALT behind the copy (the frame's top border). In a dark or blue room (the game's own byte a room) the original
draws and no sprite is shown. The robot keeps its own colours: the game's 3 x 3 cell table, fixed to each picture dot by dot, and
its paint into the colour buffer is left out. The build starts at the machine code's entry: no BASIC, no loader.

Verify: original and patched code from the same recorded state at every patched place (registers with R, memory); at every show
the sprites laid over the room's tiles against the original's buffer, dot for dot, and their colours against the game's table.
The recording sees six rooms of level 1: the unit cases walk all 64 rooms of all three levels in the simulator.
"""
import collections
import hashlib
import json
import os
import random

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'denizen'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
PAT_PAGE = 26                   # not-address: the asm's PG_PAT
PAT_BANK = PAT_PAGE // 2
HOOK_PAGE = 28                  # not-address: the asm's PG_HOOK
HOOK_BANK = HOOK_PAGE // 2
ROM_PAGE = 24                   # not-address: the pages with the 128K's ROM 1 and ROM 0
SLOT1 = 0x2000                  # not-address: where a page of slot 1 stands
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
WIDE, LINES = 256, 192          # not-address: dots of the screen
ROWB, BUFLINES = 30, 128        # not-address: the play area's buffer
LEFT, TOPLINE = 8, 8            # not-address: the play area's place on the screen
TAIL = 0x5E40                   # not-address: the start-up tail, in the free BASIC area behind the hooks' entries
STUB_END = 0x5E30               # not-address: the entries end below
FRAME = 70908                   # not-address: T of a 128K frame
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's

PLOT, FLAME, SHOW = S('local.plot.entry'), S('local.flame.entry'), S('local.show.entry')
CLEAR, WIPE, END, CELLS = S('local.clear.play'), S('local.clear.wipe'), S('local.level.end'), S('local.cells.entry')
LOOP = S('local.pass.loop')
BG = S('local.plot.entry') and 0xF4EC   # not-address: the instruction behind the tiles (the design's proof start)
BUFFER = S('local.buffer')
BUFEND = BUFFER + ROWB * BUFLINES
PICS = S('local.pictures')
COLOURS_AT = S('local.colours')
DARK, ROOM, DIRV = S('local.table.dark'), S('local.var.room'), S('local.var.dir')
TABLE = S('local.table.colours')
VX, VY, VPIC = S('local.var.x'), S('local.var.y'), S('local.var.picture')
FPIC, FAT = S('local.var.flame_picture'), S('local.var.flame_at')
CY, CX = S('local.var.cell_y'), S('local.var.cell_x')
PSP, FSP = S('local.var.plotter_sp'), S('local.var.flame_sp')
TIMEX = S('local.keys.port')            # the key read's OUT (0xFF),A: the Next's Timex screen mode
NO_OUT = b'\x18\x00'                    # not-address: JR $+2 in its place
START = S('local.start')

HOOKS = ((PLOT, 's_plot', 'figure draws', 0xC3), (FLAME, 's_flame', 'flame draws', 0xC3), (SHOW, 's_show', 'shows', 0xCD),
         (CLEAR, 's_clear', 'play area clears', 0xCD), (WIPE, 's_wipe', 'wipes', 0xCD), (END, 's_end', 'level ends', 0xCD),
         (CELLS, 's_cells', 'colour paints', 0xCD))
NAMES = {a: n for a, _e, n, _o in HOOKS}
SITE_OF = {PLOT: 'local.plot.entry', FLAME: 'local.flame.entry', SHOW: 'local.show.entry', CLEAR: 'local.clear.play',
           WIPE: 'local.clear.wipe', END: 'local.level.end', CELLS: 'local.cells.entry'}
LENGTH = {PLOT: 5, FLAME: 5, SHOW: 3, CLEAR: 4, WIPE: 3, END: 3, CELLS: 3}
NAMES[TIMEX], SITE_OF[TIMEX], LENGTH[TIMEX] = 'key reads', 'local.keys.port', 2
PCS = tuple(NAMES) + (LOOP, BG)
CMP = hooklib.CMP_R                                     # all but T, MEMPTR; R too
DEAD = {PLOT: (0, 1), FLAME: (0, 1), CELLS: (0, 1)}     # A, F (games/denizen.md says where each is written again)

# the palette's entries of a figure: the drawing, the art's own black rim, the outline the build adds, and the robot's own colours
BODY, RIM, OUTLINE, EYE, HANDS, LIMBS = 1, 2, 3, 4, 5, 6
LIT, BLACKS = (BODY, HANDS, LIMBS), (RIM, EYE)
WHITE, BLUE, GREEN, CYAN, MAGENTA, RED, BLACK = 0xFF, 0x03, 0x1C, 0x1F, 0xA2, 0xA0, 0x00      # not-address: the computer's colours (magenta and red not bright)
FREE = (0x02, 0x14, 0x16, 0xE0, 0xE3, 0xB4, 0xB6, 0xFC, 0x49)       # not-address: entries 7-15
BLOCKS = ((WHITE, BLACK, BLACK, BLUE, GREEN, CYAN), (MAGENTA, BLACK, BLACK, BLUE, GREEN, CYAN),
          (RED, BLACK, BLACK, BLUE, GREEN, CYAN), (RED, BLACK, BLACK, BLUE, GREEN, CYAN))
KINDS = ('player', 'alien', 'boom', 'flame')
CELL_ENTRY = {4: HANDS, 5: LIMBS, 0x4F: BODY}            # the table's bytes -> the entry of a lit dot
# waits in turns of 32 T: the original's time less what the hook takes itself, measured in the verify ('T of ...')
WAIT_PLOT, WAIT_PLAYER, WAIT_FLAME, WAIT_ALIEN = 86, 0x10000 - 34, 1, 0x10000 - 30     # the player gives the show's own time back, the alien its compare's


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_denizen(snap):
    return T.accepts(snap)


L2_BANK, L2_AT = 4, 0x0200          # not-address: an offset in a bank: level 2's alien pictures, copied over level 1's
L3_BANK, L3_AT = 6, 0x1640          # not-address: an offset in a bank: level 3's, three for all four directions
ALIEN = PICS + 12 * 144             # not-address: the alien pictures in memory (the level's own are loaded there)
TURNS = ('=', 'X', 'RX', 'RXY')     # levels 1 and 2: the four directions are the first turned (R clockwise, then X, Y mirrors)
BITS = {'=': 0, 'X': 8, 'RX': 10, 'RXY': 14}        # not-address: attribute 2 of a sprite
BANKS = {}                          # {bank: bytes} of the snapshot, for the levels' pictures


def pictures():
    """[(name, place or (bank, offset), width in bytes, lines, kind)] of the pictures stored as patterns"""
    out = []
    for i in list(range(12)) + list(range(12, 15)) + list(range(24, 32)):       # not-address: numbers of pictures
        kind = 'player' if i < 12 or i >= 28 else 'alien' if i < 24 else 'boom'
        a = PICS + 144 * i                              # not-address: bytes of a picture
        out.append(('%s:%04X' % (kind, a), a, 3, 24, kind))
    for i in range(4):
        a = PICS + 32 * 144 + 16 * i                    # not-address: the flames behind them
        out.append(('flame:%04X' % a, a, 1, 8, 'flame'))
    for level, bank, at in ((2, L2_BANK, L2_AT), (3, L3_BANK, L3_AT)):
        for i in range(3):
            out.append(('alien:L%d-%04X' % (level, ALIEN + 144 * i), (bank, at + 144 * i), 3, 24, 'alien'))
    return out


def entries():
    """The hooks' table, 60 entries: (picture's name, turn, kind). 0-11 the robot, 12-23 level 1's aliens, 24-27 the boom,
    28-31 the robot firing, 32-35 the flame, 36-47 level 2's aliens, 48-59 level 3's"""
    names = [p[0] for p in pictures()]
    by = {n: p for n, p in zip(names, pictures())}
    plain = lambda i: (('player' if i < 12 or 28 <= i < 32 else 'boom' if i < 28 else 'flame') + ':%04X' % (
        PICS + 144 * i if i < 32 else PICS + 32 * 144 + 16 * (i - 32)))
    out = []
    for i in range(36):                                 # not-address: numbers of pictures
        if 12 <= i < 24:
            n = i - 12
            out.append(('alien:%04X' % (ALIEN + 144 * (n % 3)), TURNS[n // 3]))
        else:
            out.append((plain(i), '='))
    out += [('alien:L2-%04X' % (ALIEN + 144 * (n % 3)), TURNS[n // 3]) for n in range(12)]
    out += [('alien:L3-%04X' % (ALIEN + 144 * (n % 3)), '=') for n in range(12)]
    return [(n, t, by[n][4]) for n, t in out]


def reader(get, banks=None):
    """A picture's byte: get(address) for the memory, the banks for the other levels' pictures"""
    banks = banks or BANKS
    return lambda place, i: get(place + i) if isinstance(place, int) else banks[place[0]][place[1] + i]


def set_data(banks):
    """The 27 alien pictures' bytes the hook compares the one in memory with: levels 1 and 2 (12 each), level 3 (3)"""
    return bytes(banks[L2_BANK][L2_AT:L2_AT + 12 * 144]), bytes(banks[L3_BANK][L3_AT:L3_AT + 3 * 144])     # not-address: see above


def turned(a, t):
    """An array of dots turned: R = clockwise, then X and Y mirrors (the sprite's own order)"""
    np = _np()
    if 'R' in t:
        a = np.rot90(a, -1)
    if 'X' in t:
        a = a[:, ::-1]
    if 'Y' in t:
        a = a[::-1]
    return a


def turned_spot(x, y, t, size=28):
    """Where a 16 x 16 sprite at x, y of a square picture of `size` dots stands when the picture is turned"""
    if 'R' in t:
        x, y = size - 16 - y, x
    if 'X' in t:
        x = size - 16 - x
    if 'Y' in t:
        y = size - 16 - y
    return x, y


def direction(i):
    """The player's picture i of 32 -> the direction its cell colours go by"""
    return i // 3 if i < 12 else i - 28                 # not-address: twelve walking pictures, four firing


def planes(get, a, w, h):
    """(mask, ink) as h x 8w dots: the original draws (ground AND mask) OR ink. get(place, i)"""
    np = _np()
    b = np.array([get(a, i) for i in range(w * h * 2)], np.uint8).reshape(h, w, 2)
    return np.unpackbits(b[:, :, 0], axis=1).astype(bool), np.unpackbits(b[:, :, 1], axis=1).astype(bool)


def near4(a):
    np = _np()
    n = np.zeros_like(a)
    n[1:] |= a[:-1]
    n[:-1] |= a[1:]
    n[:, 1:] |= a[:, :-1]
    n[:, :-1] |= a[:, 1:]
    return n


def look(get, picture, table=None):
    """A picture as palette entries, a margin of one dot round it. get(place, i); table(i): the cell colour table's byte"""
    np = _np()
    name, a, w, h, kind = picture
    mask, ink = planes(get, a, w, h)
    lit, rim = np.pad(ink, 1), np.pad(~mask & ~ink, 1)
    out = np.where(lit, BODY, np.where(rim, RIM, np.where(near4(lit), OUTLINE, 0))).astype(np.uint8)
    if kind == 'player':
        d = direction((int(name.split(':')[1], 16) - PICS) // 144)      # not-address: bytes of a picture
        for y in range(h):
            for x in range(8 * w):
                c = get(TABLE, 9 * d + 3 * (y // 8) + x // 8)         # not-address: 3 x 3 cells a direction
                if lit[y + 1, x + 1]:
                    out[y + 1, x + 1] = CELL_ENTRY[c]
                elif rim[y + 1, x + 1] and c & 0x38:    # the middle cell's blue paper: the eye
                    out[y + 1, x + 1] = EYE
    return out


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot and the dots round it: strips from the top, each from its own left edge"""
    g, out, y = (pic != 0) | near4(pic != 0), [], 0
    while g[y:].any():
        y += int(g[y:].any(1).argmax())
        cols = g[y:y + 16].any(0).nonzero()[0]
        out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
        y += 16
    return out


class Art:
    """The stored pictures' patterns (one 16 x 16 twice only where the dots round it are the same too: each can be painted)
    and a list for each of the hooks' 60 entries: block and turn, count, then dx, dy, attribute 3, attribute 4 a sprite"""

    def __init__(self, get, cmap=None, outline=True):
        np = _np()
        self.patterns, self.at, self.boxes, self.lists, self.where, self.count = [], {}, {}, bytearray(), [], []
        self.cuts = {}                  # {picture's name: the places that became patterns}, for the recipe
        seen, spots_of = {}, {}
        for picture in pictures():
            name, kind = picture[0], picture[4]
            pic = look(get, picture)
            for (n, y, b), v in (cmap or {}).items():
                if n == name:
                    for k in range(8):
                        if 8 * b + k < pic.shape[1] and pic[y, 8 * b + k] and v[k]:
                            pic[y, 8 * b + k] = v[k]
            pic = np.pad(pic, 1)                        # a second dot: room round the added outline too (painting)
            # `No figure outlines`: the added dots see-through, the same places
            shown = pic if outline else np.where(pic == OUTLINE, 0, pic).astype(np.uint8)
            big, bigshown = np.pad(pic, ((0, 16), (0, 16))), np.pad(shown, ((0, 16), (0, 16)))
            wide = np.pad(big, 2)
            spots = []
            for x, y in pieces(pic):
                p = bigshown[y:y + 16, x:x + 16]
                data = bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel())
                key = (kind, wide[y:y + 20, x:x + 20].tobytes())
                if key not in seen:
                    seen[key] = len(self.patterns)
                    self.patterns.append(data)
                    self.cuts.setdefault(name, []).append((x, y))
                spots.append((x, y, seen[key]))
            self.at[name], self.boxes[name], spots_of[name] = ('at', spots), shown, spots
        for name, turn, kind in entries():
            self.where.append(len(self.lists))
            spots = spots_of[name]
            self.count.append(len(spots))
            self.lists += bytes([16 * KINDS.index(kind) | BITS[turn], len(spots)])
            for x, y, n in spots:
                if turn != '=':
                    x, y = turned_spot(x, y, turn)
                self.lists += bytes([x - 2 & 255, y - 2 & 255, 0xC0 | n >> 1, 0x80 | (n & 1) << 6])


def recipe(art, get, cmap, outline, sets_at):
    """The same patterns as steps for the start-up (startpics.py), and the level pictures the hook compares: nothing of the game in it"""
    ink, clear, line = 1, 2, 4
    inside = {4: 8, 5: 16, 0x4F: 32}                    # the cell colour table's bytes -> a bit
    if {get(TABLE + i) for i in range(36)} - set(inside):       # not-address: the table's size
        raise ValueError('the cell colour table holds another byte')

    def colours(player):
        lit = {bit: CELL_ENTRY[c] for c, bit in inside.items()} if player else {0: BODY}
        rim = {bit: EYE if c & 0x38 else RIM for c, bit in inside.items()} if player else {0: RIM}
        at_line = OUTLINE if outline or cmap else 0
        table = {**{ink | b: v for b, v in lit.items()}, **{ink | clear | b: v for b, v in lit.items()}, **{clear | b: v for b, v in rim.items()},
                 **{line | b: at_line for b in (0, 8, 16, 32)}}
        return lambda q: (q.near(ink, ink | clear, line), q.map(table, 0))
    r = startpics.Recipe()
    r.dest(PAT_BANK)
    for name, a, w, h, kind in pictures():
        if name not in art.cuts:
            continue
        r.size(8 * w + 4, h + 4)
        r.read(ink, a + 1 if isinstance(a, int) else (a[0], a[1] + 1), w, h, byte=2, x=2, y=2)
        r.read(clear, a, w, h, byte=2, x=2, y=2, invert=True)
        if kind == 'player':
            r.cells(TABLE + 9 * direction((int(name.split(':')[1], 16) - PICS) // 144), 3, 3, inside, x=2, y=2)      # not-address: bytes of a picture
        r.piece('player' if kind == 'player' else 'plain', colours(kind == 'player'))
        rows = [(8 * b + 1, y + 1, v) for (n, y, b), v in (cmap or {}).items() if n == name and any(v)]
        if rows:
            r.paint(rows)
        if cmap and not outline:
            r.map({OUTLINE: 0})
        r.cut(art.cuts[name])
    for a, n in ((ALIEN, 12), ((L2_BANK, L2_AT), 12), ((L3_BANK, L3_AT), 3)):
        r.copy(a, 144 * n, HOOK_BANK, sets_at - SLOT1)          # not-address: bytes of a picture
        sets_at += 144 * n                                      # not-address: the same
    return r


def palette():
    cols = bytearray(256)
    for k, block in enumerate(BLOCKS):
        cols[16 * k:16 * k + 16] = bytes((0,) + block + FREE)
    return bytes(cols)


class Plain(tailplace.Plain128):
    """The plain build: both of the 128K's ROMs; it starts where the snapshot stands (the BASIC waits for a key, then starts the
    machine code); the sprite build starts at the machine code's entry"""
    name = 'plain conversion (the 128K\'s ROMs; the key read\'s OUT left out)'
    tail_addr = TAIL

    def apply(self, snap):
        tailplace.Plain128.apply(self, snap)
        bank = bytearray(snap.banks[0])
        at = TIMEX - 3 * RAM
        if bytes(bank[at:at + 2]) != T.expected('local.keys.port')[:2]:
            raise ValueError('not the Denizen dump: the key read')
        bank[at:at + 2] = NO_OUT
        snap.banks[0] = bytes(bank)


class Patch:
    name = 'Denizen figures -> hardware sprites (the screen gets the bare rooms; ready-made pictures)'
    uses_printer_buffer = True
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = TAIL
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, waits=None):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap, dict(poke or {}), outline
        self.waits = waits or (WAIT_PLOT, WAIT_PLAYER, WAIT_FLAME, WAIT_ALIEN)
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code, self.setup, self.stubs = (bytes.fromhex(h[k]) for k in ('code', 'setup', 'area'))
        self.stub_extra = self.setup
        self.sites = []
        for a, e, _n, op in HOOKS:
            if a in unhook:
                continue
            new = bytes([op]) + y[e].to_bytes(2, 'little')
            if a == CLEAR:
                new += b'\0'
            self.sites.append((a, T.expected(SITE_OF[a])[:len(new)], new))
        if TIMEX not in unhook:
            self.sites.append((TIMEX, T.expected('local.keys.port')[:2], NO_OUT))
        self.extra_banks, self.art, self.area, self.hookpage = {}, None, b'', b''
        tailplace.bring_rom128(self, ROM_PAGE)

    def set_art(self, ram, banks):
        y = self.syms
        get = lambda a: ram[a - RAM]
        BANKS.update(banks)
        self.art = art = Art(reader(get), self.cmap, self.outline)
        first = bytes(ram[ALIEN - RAM:ALIEN - RAM + 12 * 144])        # not-address: level 1's, as loaded
        for i, (t_name, turn, _k) in enumerate(entries()[12:24]):       # not-address: entries
            self.turn_check(reader(get), ALIEN + 144 * i, t_name, turn)
        second, third = set_data(banks)
        for i in range(12):
            self.turn_check(reader(get), (L2_BANK, L2_AT + 144 * i), 'alien:L2-%04X' % (ALIEN + 144 * (i % 3)), TURNS[i // 3])
        if len(art.patterns) > 128:                     # not-address: the pattern memory
            raise ValueError('%d patterns' % len(art.patterns))
        area = bytearray(self.stubs)
        page = bytearray(self.code)
        for label, v in zip(('v_wplot', 'v_wplayer', 'v_wflame', 'v_walien'), self.waits):
            page[y[label] - SLOT1:y[label] - SLOT1 + 2] = v.to_bytes(2, 'little')
        lists_at = y['t_data']
        page = page[:y['t_ptr'] - SLOT1]
        page += b''.join((lists_at + w).to_bytes(2, 'little') for w in art.where) + art.lists
        sets_at = SLOT1 + len(page)
        page[y['v_sets'] - SLOT1:y['v_sets'] - SLOT1 + 2] = sets_at.to_bytes(2, 'little')
        page += first + second + third
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            if at >= y['STUBS']:
                area[at - y['STUBS']:at - y['STUBS'] + len(v)] = v
            else:
                page[at - SLOT1:at - SLOT1 + len(v)] = v
        if len(page) > PAGE or y['STUBS'] + len(area) > STUB_END:
            raise ValueError('the hooks do not fit: page %d, entries %d' % (len(page), len(area)))
        self.area = bytes(area)
        self.hookpage = bytes(page).ljust(PAGE, b'\0')
        data = b''.join(art.patterns).ljust(RAM, b'\0')
        self.extra_banks = {**self.extra_banks, PAT_BANK: data, HOOK_BANK: self.hookpage.ljust(RAM, b'\0')}
        self.start_pictures = recipe(art, get, self.cmap, self.outline, sets_at)
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = palette()
        self.stub_extra = bytes(setup)

    @staticmethod
    def turn_check(get, place, name, turn):
        """A direction's picture in the game must be the stored one turned: else the build would show another"""
        np = _np()
        src = next(p for p in pictures() if p[0] == name)
        a, b = planes(get, place, 3, 24), planes(get, src[1], 3, 24)
        if not all(np.array_equal(x, turned(y, turn)) for x, y in zip(a, b)):
            raise ValueError('%s turned %s is not the picture at %s' % (name, turn, place))

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10:
            raise ValueError('Denizen patch expects the 128K snapshot with ROM 1 selected')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:
            machine = '128K'
            memory = bytes(RAM) + bytes(ram)
            banks = dict(snap.banks)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Denizen dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.banks = {b: bytes(snap.banks[b]) for b in (L2_BANK, L3_BANK)}
        self.set_art(ram, self.banks)
        self.ram = bytes(ram)
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        at = self.syms['STUBS'] - RAM
        ram[at:at + len(self.area)] = self.area
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        snap.pc = START


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/denizen_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PAT_BANK,), count=128, body=BODY, inside=RIM, outline=OUTLINE),     # not-address: patterns
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a dot of margin round it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, a, at = k.split(':')
    y, b = at.split(',')
    return '%s:%s' % (kind, a), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's planes in memory and the cell colour table."""
    d = hashlib.md5()
    for name, a, w, h, _k in pictures():
        if isinstance(a, int):
            d.update(name.encode() + bytes(peek(a + i) for i in range(2 * w * h)))
    d.update(bytes(peek(TABLE + i) for i in range(36)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'denizen-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    for outline in (True, False):
        p = Patch(cmap=cmap, outline=outline)
        at = p.syms['STUBS'] - RAM
        if HOOK_BANK not in have or bytes(ram[at + 3:at + 24]) != p.stubs[3:24]:
            raise ValueError('not a Denizen sprite build of this version')
        for a, old, new in p.sites:
            ram[a - RAM:a - RAM + len(new)] = old
        p.set_art(ram, have)
        if cmap is not None or p.extra_banks[PAT_BANK] == have[PAT_BANK]:
            break
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {PAT_BANK: p.extra_banks[PAT_BANK]})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), by the picture's place in the game."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build, the sprite build and the one without added outlines, with their boot checks. -> (ok, patch applied)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, kept = True, colour_map(), None
    for label, tail, patch in (('Plain', '', Plain(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               (figoutline.MENU, '_nooutline', Patch(cmap=cmap, outline=False))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if tail == '_sprites':
            kept = patch
            same, told = startpics.line(path)
            say(told)
            good = good and same
    return good, kept


# ---- the verifier ------------------------------------------------------------------------------------------------------------


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def flat(m):
    """The 64K a replay's machine sees (a 128K one holds four 16K slots)."""
    return b''.join(bytes(b) for b in m.memory) if hasattr(m, 'memory') else bytes(m[0:0x10000])     # not-address: 64K


def buf_bits(mem):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(mem[BUFFER:BUFEND]), np.uint8).reshape(BUFLINES, ROWB), axis=1).astype(bool)


class Next(hooklib.NextModel):
    """hooklib's Next with slot 1 (the hooks' page, written by the hooks, and the setup's upload) and the sprites' palette."""

    def __init__(self, sim, patch, **k):
        self.lib = {PAT_PAGE + i: bytearray(patch.extra_banks[PAT_BANK][PAGE * i:PAGE * (i + 1)]) for i in (0, 1)}
        self.lib[HOOK_PAGE] = bytearray(patch.hookpage)
        self.slot, self.colour, self.at, self.under = 0xFF, [0] * 256, 0, None
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x51:                         # not-address: slot 1
            mem = self.sim.memory
            if self.slot == 0xFF:
                self.under = bytes(mem[SLOT1:SLOT1 + PAGE])
            else:
                self.lib[self.slot][:] = bytes(mem[SLOT1:SLOT1 + PAGE])
            mem[SLOT1:SLOT1 + PAGE] = self.under if v == 0xFF else self.lib[v]
            self.slot = v
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0xFF:                  # not-address: the Timex screen mode: the game must not reach it
            self.c['a write to the Timex screen mode port!'] += 1
        elif port & 255 == 0x5B:                  # not-address: sprite patterns
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(slot, x, y, pattern place, first colour)] of those on show, x and y on the screen"""
        out = []
        for i, a in enumerate(self.attrs):
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((i, a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0, a[2] & 0x0E))
        return out

    def dots(self, place, bits=0):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return turned(np.stack((b >> 4, b & 15), 2).reshape(16, 16), ('R' if bits & 2 else '') + ('X' if bits & 8 else '') + (
            'Y' if bits & 4 else ''))


def lay(area, pic, x, y, keep=None):
    """pic's dots (those of `keep`, default: not 0) into area at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(area.shape[0], y + h), max(0, x), min(area.shape[1], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        m = p != 0 if keep is None else (p[..., None] == keep).any(-1)
        area[y0:y1, x0:x1][m] = p[m]


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, speed=0, collect=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.speed = patch, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = bytes(rom48())
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST)
        self.area = bytearray(patch.area)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.collect, self.states, self.kept, self.frame = collect, [], collections.Counter(), 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.figs, self.bg, self.unclean = [], None, False
        self.passes, self.at_pass, self.now_pass, self.t_here = [], None, [0, 0], 0
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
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

    def frame_end(self, sim):
        self.frame += 1

    def on_pc(self, pc, sim):
        mem = flat(sim.memory)
        R = list(sim.registers)
        self.t_here = R[25] % FRAME
        if pc in (LOOP, BG):
            if mem[pc] != 0xCD:                        # another bank paged here
                return
            if pc == BG:
                self.bg = bytes(mem[BUFFER:BUFEND])
                self.figs = []
                return
            t = self.frame * FRAME + self.t_here
            if self.at_pass is not None:
                self.passes.append((t - self.at_pass, self.now_pass[1] - self.now_pass[0]))
            self.at_pass, self.now_pass = t, [0, 0]
            return
        if mem[pc:pc + LENGTH[pc]] != T.expected(SITE_OF[pc])[:LENGTH[pc]]:
            return
        if self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, R, mem))
        self.step(pc, R, mem)

    def patched(self, pc, R, mem, stop):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        at = self.patch.syms['STUBS']
        m[at:at + len(self.area)] = self.area
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], n = pc, 0
        while n < 200000:                       # not-address: instruction budget
            p = r[24]
            if p == stop and n:
                self.area[:] = m[at:at + len(self.area)]
                return None
            ops[m[p]]()
            n += 1
        return 'the patched code did not come back'

    def lit(self, mem):
        return not mem[DARK + mem[ROOM]] & 3

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        name = NAMES[pc]
        c[name] += 1
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        lit = self.lit(mem)
        ret = mem[R[12]] | mem[R[12] + 1] << 8
        converted = pc in (PLOT, FLAME) and lit and self.listed(pc, mem) is not None
        if pc in (PLOT, FLAME):
            stop = ret if converted else (S('local.plot.body') if pc == PLOT else pc + 5)     # not-address: the flame's body
        elif pc == CELLS:
            stop = ret if lit else pc + 3
        elif pc == TIMEX:
            stop = pc + 2
        else:
            stop = pc + (4 if pc == CLEAR else 3)
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0 = nx.real
        err = self.patched(pc, R, mem, stop)
        mo, ro = quick_run(mem, R, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        orig = ro[25] - R[25]
        self.now_pass[0] += orig
        self.now_pass[1] += spent
        c['T original'] += orig
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent - orig)
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slot != 0xFF:
            self.fail('the hooks\' page left mapped', (name,))
        if converted and was == 0 and speed in (None, 0) and abs(spent - orig) > (1300 if pc == FLAME else 1500):    # not-address: T (the robot's plot also gives back the show's time)
            self.fail('the draw\'s time not given back', (name, round(spent - orig)))
        dead = DEAD.get(pc, ()) if converted or pc == CELLS and lit else ()
        d = [(i, ro[i], r[i]) for i in CMP if i not in dead and ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        sp = R[12]
        same = [(self.patch.syms['STUBS'], self.patch.syms['STUBS'] + len(self.area)), (sp - STACK_MAX, sp)]
        if converted:
            var = PSP if pc == PLOT else FSP
            same += [(var, var + 2)]
            if b[BUFFER - RAM:BUFEND - RAM] != mem[BUFFER:BUFEND]:
                self.fail('the buffer was written', (name,))
            same += [(BUFFER, BUFEND)]
        cells = []
        if pc == CELLS and lit:
            row = mem[CY] >> 3
            cells = [COLOURS_AT + ROWB * (row + j) + mem[CX] + i for j in range(3) for i in range(3)]
            same += [(x, x + 1) for x in cells]
        for lo, hi in same:
            a[lo - RAM:hi - RAM] = b[lo - RAM:hi - RAM]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        if converted:
            self.plot(pc, mem, mo)
        elif pc in (PLOT, FLAME) and lit:
            self.unclean = True                             # drawn by the original into the buffer (never in the recording)
            c['figures left to the original in a lit room'] += 1
        elif pc == SHOW:
            self.shown(mem)
        elif pc in (CLEAR, WIPE, END):
            self.figs = []
            if nx.sprites():
                self.fail('sprites on show after a clear', (name, len(nx.sprites())))
        elif pc == CELLS and lit:
            self.cells(mem, mo, m, cells)
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def cells(self, mem, mo, m, cells):
        """The player's nine colour cells: the original paints its colours, the build leaves the room's"""
        d = mem[DIRV]
        held = 0
        for i, x in enumerate(cells):
            t = mem[TABLE + 9 * d + i]                   # not-address: nine a direction
            want = t if i == 4 else mem[x] & 0x40 | t    # not-address: the middle cell is written whole
            if mo[x] != want:
                self.fail('the original paints other colours than the table\'s', ('%04X' % x, mo[x], want))
            held += m[x] != mem[x]
        self.c['visible cells checked'] += len(cells)
        self.c['visible cells held'] += held
        if held:
            self.fail('the player\'s colours stay in the colour buffer', (held,))

    def listed(self, pc, mem):
        """The table's entry for the picture the plotter is about to draw, or None"""
        if pc == PLOT:
            k = mem[VPIC] | mem[VPIC + 1] << 8
            i = (k - PICS) // 144                        # not-address: bytes of a picture
            inside = mem[VX] <= ROWB - 3 and mem[VY] <= BUFLINES - 24        # not-address: a figure's size
            if (k - PICS) % 144 or not 0 <= i < 32 or not inside:
                return None
            if 12 <= i < 24:                             # not-address: which level's alien stands there
                n, now = i - 12, bytes(mem[k:k + 144])
                second, third = set_data(self.patch.banks)
                if now == self.patch.ram[k - RAM:k - RAM + 144]:
                    return i
                if now == second[144 * n:144 * n + 144]:
                    return 36 + n                        # not-address: entries
                if now == third[144 * (n % 3):144 * (n % 3) + 144]:
                    return 48 + n                        # not-address: entries
                return None
            return i
        k = mem[FPIC] | mem[FPIC + 1] << 8
        i = k - PICS - 32 * 144                          # not-address: the flames
        return 32 + i // 16 if i % 16 == 0 and 0 <= i < 64 else None

    def plot(self, pc, mem, mo):
        """A figure noted: what the original's draw did, kept for the show"""
        i = self.listed(pc, mem)
        if pc == PLOT:
            x, y = mem[VX], mem[VY]
            a = mem[VPIC] | mem[VPIC + 1] << 8
        else:
            at = (mem[FAT] | mem[FAT + 1] << 8) - BUFFER
            x, y = at % ROWB, at // ROWB
            a = mem[FPIC] | mem[FPIC + 1] << 8
        name, _turn, kind = entries()[i]
        w, h = (3, 24) if pc == PLOT else (1, 8)         # not-address: the two plotters' sizes
        mask, ink = planes(lambda p, k: mem[p + k], a, w, h)
        self.figs.append((i, 8 * x, y, kind, mask, ink))         # in buffer dots
        self.c['level %d figures' % (1 + (i >= 36) + (i >= 48))] += 1           # not-address: entries
        ground = buf_bits(mem)
        want = ground.copy()
        part = want[y:y + h, 8 * x:8 * x + 8 * w]
        part[...] = part & mask[:part.shape[0], :part.shape[1]] | ink[:part.shape[0], :part.shape[1]]
        if (want != buf_bits(mo)).any():
            self.fail('the original\'s draw is not (ground AND mask) OR ink', (name, x, y))

    def shown(self, mem):
        """At the show: the sprites over the room's tiles must be the original's buffer"""
        np = _np()
        nx = self.nx
        sprites = nx.sprites()
        if not self.lit(mem):
            if sprites:
                self.fail('sprites in a dark or blue room', (len(sprites),))
            self.figs = []
            return
        figs, self.figs = self.figs, []
        if self.bg is None:
            if sprites or figs:
                self.fail('a show without the room\'s tiles', (len(figs),))
            return
        ground = np.unpackbits(np.frombuffer(self.bg, np.uint8).reshape(BUFLINES, ROWB), axis=1).astype(bool)
        orig = buf_bits(mem)
        counts = [self.patch.art.count[f[0]] for f in figs]
        if len(sprites) != sum(counts):
            self.fail('sprites of another number than the figures drawn', (len(sprites), sum(counts), len(figs)))
            return
        layer = np.zeros((LINES, WIDE), np.uint8)
        missing, have, n = [], [], 0
        for k, ((i, fx, fy, kind, mask, ink), most) in enumerate(zip(figs, counts)):
            mine = sprites[n:n + most]
            n += most
            one = np.zeros((LINES, WIDE), np.uint8)
            block = 16 * KINDS.index(kind)
            for _s, x, y, place, first, bits in mine:
                pat = nx.dots(place, bits)
                lay(one, pat, x, y)
                lay(layer, pat, x, y, keep=np.array(LIT + BLACKS))
                if first != block:
                    self.fail('a sprite in the wrong colours', (kind, first))
            h, w = ink.shape
            sx, sy = fx + LEFT, fy + TOPLINE
            box = one[sy - 1:sy + h + 1, sx - 1:sx + w + 1]
            if (np.count_nonzero(one) != np.count_nonzero(box)):
                self.fail('sprite dots outside the figure\'s box', (kind,))
            lit_o, rim_o = np.pad(ink, 1), np.pad(~mask & ~ink, 1)
            lit_b = np.isin(box, LIT)
            black_b = np.isin(box, BLACKS)
            self.own.add(self.frame, kind, zip(*(v.tolist() for v in np.nonzero(lit_b))), zip(*(v.tolist() for v in np.nonzero(lit_o))))
            if (black_b != rim_o).any():
                self.fail('the black dots are not the original\'s', (kind, int((black_b != rim_o).sum())))
            added = box == OUTLINE
            want = near4(lit_o) & ~lit_o & ~rim_o if self.patch.outline else np.zeros_like(added)
            if (added != want).any():
                self.fail('the added outline is wrong', (kind, int((added != want).sum())))
            if kind == 'player':
                self.colours(mem, i, box, lit_o, rim_o)
            (have if lit_b.any() else missing).append(k)
            self.c['figure dots compared'] += int((box != 0).sum())
        if figs:
            self.seen.add(self.frame, range(len(figs)), have)
        comp = ground.copy()
        part = layer[TOPLINE:TOPLINE + BUFLINES, LEFT:LEFT + 8 * ROWB]
        comp[np.isin(part, LIT)] = True
        comp[np.isin(part, BLACKS)] = False
        unclean, self.unclean = self.unclean, False
        if not unclean and (comp != orig).any():
            yy, xx = [int(v[0]) for v in np.nonzero(comp != orig)]
            self.fail('the sprites over the tiles are not the original\'s picture', (int((comp != orig).sum()), 'x %d y %d' % (xx, yy),
                                                                              [(f[0], f[1], f[2]) for f in figs]))
        self.c['most figures'] = max(self.c['most figures'], len(figs))
        self.c['most sprites'] = max(self.c['most sprites'], len(sprites))
        lines = np.zeros(LINES + 64, np.int32)
        for _s, _x, y, _p, _f, _b in sprites:
            lines[max(0, y):max(0, y) + 16] += 1
        self.c['most sprites on a line'] = max(self.c['most sprites on a line'], int(lines.max()))

    def colours(self, mem, i, box, lit_o, rim_o):
        """The robot's dots against the game's own cell table"""
        d = direction(i)
        for y, x in zip(*(v.tolist() for v in (lit_o | rim_o).nonzero())):
            c = mem[TABLE + 9 * d + 3 * ((y - 1) // 8) + (x - 1) // 8]     # not-address: 3 x 3 cells
            want = CELL_ENTRY[c] if lit_o[y, x] else EYE if c & 0x38 else RIM
            if box[y, x] != want:
                self.fail('the robot\'s colour is not the game\'s', (i, y, x, int(box[y, x]), want))
                return

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect=collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


# ---- all 64 rooms of all three levels, in the simulator ----------------------------------------------------------------------

ROOMS = {}
MAPS, MAPPTR, LEVEL, ENERGY = 0x6200, 0xA5C2, 0xA649, 0xA5D0     # not-address: variables the walk pokes (games/denizen.md)


def forced_states(z80, per=3):
    """The original run from its entry with its keys, each of the 64 rooms of each level entered by force: the states at every
    patched place, in order -> [(pc, registers, 64K)], {(level, room)} seen"""
    if ROOMS:
        return ROOMS['states'], ROOMS['seen']
    from skoolkit.snapshot import Snapshot
    from . import designsim as sim
    m = sim.load(Snapshot.get(z80))
    random.seed(1)
    states, seen, st = [], set(), {'n': 0, 'room': 0, 'level': 0, 'take': False, 'over': False}
    watch = set(PCS) | {S('local.copy.show')}

    def flatmem():
        return bytes(m.block[m.slots[0]:m.slots[0] + RAM]) + b''.join(bytes(m.block[s:s + RAM]) for s in m.slots[1:])

    def hit(mm, pc):
        if pc == LOOP:
            m.poke(ENERGY, 0xB0)
            st['n'] += 1
            if st['n'] % (per + 1) == 1:
                if st['room'] < 64:
                    r = st['room']
                    st['room'] += 1
                    m.poke(ROOM, r)
                    p = MAPS + 120 * r                  # not-address: a room's map
                    m.poke(MAPPTR, p & 255, p >> 8)
                    sp = m.reg('sp') - 6 & 0xFFFF       # not-address: the exit code's own calls: enter the room
                    m.reg('sp', sp)
                    m.poke(sp, 0x68, 0xEC, 0x19, 0xF2, LOOP & 255, LOOP >> 8)     # not-address: see above
                    m.reg('pc', 0xF1D8)                 # not-address: see above
                    st['take'] = False
                elif st['level'] < 2:
                    st['level'] += 1
                    st['room'] = st['n'] = 0
                    m.reg('pc', END)
                    st['take'] = False
                else:
                    st['over'] = True
            else:
                st['take'] = True
                seen.add((st['level'], m.peek(ROOM)))
            return False
        if pc in NAMES or pc == BG:
            data = flatmem()
            if pc == END or st['take'] and (pc == BG or data[pc:pc + LENGTH[pc]] == T.expected(SITE_OF[pc])[:LENGTH[pc]]):
                states.append((pc, [int(v) for v in m.R], data))
        return False

    def frames(n, keys=()):
        for _f in range(n):
            m.keys(*keys)
            m.irq()
            m.run(9000, watch, hit)                     # not-address: instructions a frame at most
    m.reg('pc', START)
    frames(100)
    frames(12, ['S'])
    frames(88)
    frames(12, ['3'])
    frames(88)
    frames(12, ['0'])
    frames(100)
    done = 0
    while not st['over'] and done < 30000:              # not-address: frames at most
        k = [random.choice('5678')] + (['0'] if random.random() < .6 else [])
        n = random.randint(8, 30)
        frames(n, k)
        done += n
    ROOMS['states'], ROOMS['seen'] = states, seen
    return states, seen


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def unit_tests(patch, states=(), enough=None, z80=None):
    """Every picture at the edges of the play area at the four speeds, the passes and clears, then every room of every level."""
    chk = Checker(patch)
    z80 = z80 or unit_tests.z80
    rooms, seen = forced_states(z80)

    def full():
        return enough and sum(v for n, v in chk.c.items() if n.endswith('!')) >= enough

    plots = [s for s in rooms if s[0] == PLOT and not s[2][DARK + s[2][ROOM]] & 3]
    cells = [s for s in rooms if s[0] == CELLS and not s[2][DARK + s[2][ROOM]] & 3]
    flames = [s for s in rooms if s[0] == FLAME and not s[2][DARK + s[2][ROOM]] & 3]
    base = plots[0]
    R0, mem0 = base[1], bytearray(base[2])

    def room_dots(mem):
        chk.bg = bytes(mem[BUFFER:BUFEND])
        chk.figs = []

    def figure_case(i, x, y, speed):
        """One entry's picture drawn alone, then shown: the state after the original's draw is what the show sees"""
        mem = bytearray(mem0)
        w, h = (1, 8) if 32 <= i < 36 else (3, 24)       # not-address: entries
        if i >= 36 or 12 <= i < 24:                      # the level's aliens in memory
            n = i - 12 if i < 24 else (i - 36) % 12
            src = (patch.ram, ALIEN - RAM + 144 * n) if i < 24 else (patch.banks[L2_BANK], L2_AT + 144 * n) if i < 48 else (
                patch.banks[L3_BANK], L3_AT + 144 * (n % 3))
            a = ALIEN + 144 * n
            mem[a:a + 144] = src[0][src[1]:src[1] + 144]
        else:
            a = PICS + 144 * i if i < 32 else PICS + 32 * 144 + 16 * (i - 32)
        room_dots(mem)
        R = list(R0)
        if not 32 <= i < 36:                             # not-address: entries
            pc = PLOT
            mem[VPIC], mem[VPIC + 1] = a & 255, a >> 8
            mem[VX], mem[VY] = x, y
        else:
            pc = FLAME
            mem[FPIC], mem[FPIC + 1] = a & 255, a >> 8
            at = BUFFER + ROWB * y + x
            mem[FAT], mem[FAT + 1] = at & 255, at >> 8
        chk.step(pc, R, bytes(mem), speed)
        mo, _ro = quick_run(bytes(mem), R, pc, mem[R[12]] | mem[R[12] + 1] << 8)
        mem[BUFFER:BUFEND] = mo[BUFFER:BUFEND]
        show(mem, R, speed)

    def show(mem, R, speed):
        S_ = list(R)
        S_[12] = 0x5F90                                  # not-address: the main loop's stack
        chk.step(SHOW, S_, bytes(mem), speed)

    try:
        for i in range(60):                              # not-address: the table's entries
            w, h = (1, 8) if 32 <= i < 36 else (3, 24)   # not-address: entries
            for j, (x, y) in enumerate(((0, 0), (ROWB - w, 0), (0, BUFLINES - h), (ROWB - w, BUFLINES - h), (13, 56), (27 if w == 3 else 29, 104))):
                figure_case(i, x, min(y, BUFLINES - h), (i + j) % 4)
                if full():
                    break
            if full():
                break
        # sixteen at once, one more than fits, then none: every one gone
        mem = bytearray(mem0)
        room_dots(mem)
        for k in range(12):
            mem[VPIC], mem[VPIC + 1] = (PICS + 144 * k) & 255, (PICS + 144 * k) >> 8      # not-address: bytes of a picture
            mem[VX], mem[VY] = 2 * k, 8 * k
            chk.step(PLOT, list(R0), bytes(mem))
            mo, _ro = quick_run(bytes(mem), R0, PLOT, mem[R0[12]] | mem[R0[12] + 1] << 8)
            mem[BUFFER:BUFEND] = mo[BUFFER:BUFEND]
        show(mem, R0, 0)
        for p in (CLEAR, WIPE, END):
            figure_case(0, 4, 4, 0)
            S_ = list(R0)
            S_[12] = 0x5F90                              # not-address: see above
            chk.step(p, S_, bytes(mem0))
        figure_case(1, 8, 16, 1)
        room_dots(mem0)
        show(mem0, R0, 0)                                # a pass without figures
        if enough is None or not full():
            # a dark room, a blue one (the game's byte), with its plot, flame and paint
            for bit in (1, 2):
                for s in (plots[0], flames[0] if flames else plots[0], cells[0]):
                    mem = bytearray(s[2])
                    mem[DARK + mem[ROOM]] |= bit
                    room_dots(mem)
                    chk.step(s[0], list(s[1]), bytes(mem))
                S_ = list(R0)
                S_[12] = 0x5F90                          # not-address: see above
                chk.step(SHOW, S_, bytes(mem))
            chk.figs, chk.bg = [], None
            S_ = list(R0)
            S_[12] = 0x5F90                              # not-address: see above
            chk.step(CLEAR, S_, bytes(mem0))
            for d in range(4):                           # the paint, each direction
                mem = bytearray(cells[0][2])
                mem[DIRV] = d
                chk.step(CELLS, list(cells[0][1]), bytes(mem), d)
        for row in (0x7F, 0xBF, 0xDF, 0xEF, 0xF7, 0xFB):       # not-address: the keyboard's rows
            R = list(R0)
            R[0], R[12] = row, 0x5F90                   # not-address: the main loop's stack
            chk.step(TIMEX, R, bytes(mem0))
        # ---- every room of every level
        for pc, R, mem in rooms:
            if full():
                break
            if pc == BG:
                room_dots(mem)
            else:
                chk.step(pc, list(R), mem)
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if len(seen) < 192:                                  # not-address: 64 rooms x 3 levels
        chk.fail('the rooms were not all entered', (len(seen),))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k_[:-1] + ' FAIL!': v for k_, v in chk.c.items() if k_.endswith('!')})
    u['unit cases'] = sum(chk.c[n] for n in set(NAMES.values()))
    u['rooms'] = len(seen)
    for k in NAMES.values():
        u[k] = chk.c[k]
    return u


unit_tests.z80 = None

NEGATIVES = (('the key read still sets the Next\'s screen mode', dict(unhook=(TIMEX,))),
             ('a figure drawn by the game and no sprite', dict(unhook=(PLOT,))),
             ('the flame drawn by the game', dict(unhook=(FLAME,))),
             ('a figure not noted', dict(poke={'neg_note': b'\xb7\0\0'})),
             ('the list not counted on', dict(poke={'neg_next': b'\0'})),
             ('the line of the sprites forgotten', dict(poke={'neg_y': b'\0'})),
             ('sprites in a dark room', dict(poke={'neg_dark': b'\xe6\x00'})),
             ('the draw\'s time not given back', dict(poke={'neg_wait': b'\0\0\0'})),
             ('R not put right', dict(poke={'neg_r': b'\0\0\0'})),
             ('the plotter\'s DE not given back', dict(poke={'neg_de': b'\x11\x1d\x00'})),
             ('the attribute clear\'s hide hides one sprite', dict(poke={'neg_hide': b'\x06\x01'})),
             ('old sprites stay on show', dict(poke={('neg_off', 4): b'\0\0\0\0'})),
             ('the list is not emptied at the show', dict(poke={'neg_empty': b'\0\0\0'})),
             ('the robot\'s colours painted into the cells', dict(poke={'neg_cells': b'\x18'})),
             ('the colour paint never left out', dict(unhook=(CELLS,))),
             ('the play area clear keeps the sprites', dict(unhook=(CLEAR,))),
             ('the wipe keeps the sprites', dict(poke={'neg_wipe': b'\0\0\0'})),
             ('the level end keeps the sprites', dict(poke={'neg_end': b'\0\0\0'})),
             ('the sprites never change', dict(unhook=(SHOW,))),
             ('another level\'s alien is taken for this one', dict(poke={'neg_set': b'\xbf'})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    unit_tests.z80 = z80
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'every colour paint of the recording: the robot\'s nine cells of the colour buffer after the build\'s hook'


def pace(passes):
    """Main-loop passes: the original's time over the build's (the original's + what the hooks add or save), all of them and by
    thirds of the run -> (passes, mean ratio, [third, third, third])"""
    q = [(o, o + d) for o, d in passes if 0 < o < 40 * FRAME and o + d > 0]
    if not q:
        return 0, 0.0, []
    ratio = lambda part: round(sum(o for o, _b in part) / max(1, sum(b for _o, b in part)), 4)
    n = max(1, len(q) // 3)
    return len(q), ratio(q), [ratio(q[i * n:(i + 1) * n] or q) for i in range(3)]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the screen gets the bare rooms; the figures as ready-made sprites)' % GAME)
    unit_tests.z80 = z80
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns, %d entries' % (len(patch.art.at), len(patch.art.patterns), len(patch.art.where)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'colours': {},
                   'toggles': figoutline.toggle(name + '_nooutline.nex'), 'other': []}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if c['figures left to the original in a lit room']:
            fails['a figure left to the original'] = c['figures left to the original in a lit room']
        if not c['shows'] or not c['figure draws'] or not c['figure dots compared'] or not c['colour paints']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], c['visible cells held'], c['visible cells checked'])
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture at every edge, %d rooms of the three levels -> %s' % (
            u['unit cases'], u['rooms'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d figure dots; most figures %d, sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values()) if c[k]),
            c['figure dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'], text,
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        n, mean, thirds = pace(verify.last.passes)
        say('            pace (original over build), %d main-loop passes: mean %.4f, thirds %s' % (n, mean, thirds))
        if thirds and min(thirds) < 0.96:            # not-address: the floor
            fails['pace'] = min(thirds)
        say('            T added a hook (build less original): %s' % ', '.join(
            '%s %d' % (k, round(c['T of ' + k] / c[k])) for k in dict.fromkeys(NAMES.values()) if c[k]))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for nm, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, enough=3) if k.endswith('!'))
                outcomes[nm] = bool(bad)
                say('Negative  : %s -> %s' % (nm, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
