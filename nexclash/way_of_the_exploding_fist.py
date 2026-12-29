"""The Way of the Exploding Fist (Melbourne House 1985, 48K): the two fighters as ready-made hardware sprites over the game's own scenery.
Facts and design: games/way_of_the_exploding_fist.md; hooks: asm/way_of_the_exploding_fist_hooks.asm; the game's places:
docs/sites/way_of_the_exploding_fist.json (no game address stands in this module).

The game fills a window from the clean scenery, draws one or both fighters into it and copies it to the screen. The build leaves the
draw out, so the screen gets the bare scenery, and shows the fighter as a picture made at build time from the game's own 59 pictures:
16 x 16 tiles of 4-bit patterns in pages of the .nex, a set for each fighter: 1 his cloth and lines, 2 what they enclose, 3 the
outline, 4 his hatched shadow on the ground, 5 the dots fighter 2's cloth leaves out, 6-15 free for painting. Looking left is the
sprites' own mirror. The time of the draw left out is waited out (docs/profiles: draw, measured from the game's routine).

Verify: every pass (first draw to the end of its copy) on the original and on the build from the same state: registers, memory, the
bare scenery on the screen, the time, and the sprite layer dot for dot against what the game's own draw routine puts into an empty
and a full window (never against the build's pictures), and against the original's screen.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, visiblecheck

GAME = 'way_of_the_exploding_fist'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
HOOK_PAGE, TAB_PAGE, LIB_PAGE = 24, 25, 28      # not-address: Next pages; the first two are the asm's
CODE = 0x2000                   # not-address: the hooks' origin
STATE, STATE_END = 0x2900, 0x2A00               # not-address: the asm's VARS and the end of its stack
RESTORE, REGBLOCK = 0x2A00, 0x2B00              # not-address: the start-up's restore code and registers, dead once the game runs
TAIL_ADDR = hwaddr.PRINTER_BUFFER
PICS, NMAX = 59, 16             # not-address: pictures; sprites a fighter
ACROSS = 56                     # not-address: dots of a picture's width (28 steps), the axis it is turned round
GROUND = 0xBE - 0x0C            # not-address: the screen row of a shadow on the ground
TOP = 72                        # not-address: first screen row the fighters use; the clean scenery starts there
FIG1, FIG2 = S('local.fig.call1'), S('local.fig.call2')
COPIES = (S('local.copy.call1'), S('local.copy.call2'), S('local.copy.call3'))
BOTH, CLEAR = COPIES[0], S('local.scene.clear')
WINDOW = S('buffer.base')
KIND, SIDE, WIN_TOP, WIDTH = S('local.fig.kind'), S('local.fig.side'), S('local.win.top'), S('local.win.width')
HOOKS = ((FIG1, 'local.fig.call1', 'h_fig'), (FIG2, 'local.fig.call2', 'h_fig'), (COPIES[0], 'local.copy.call1', 'h_copy'),
         (COPIES[1], 'local.copy.call2', 'h_copy'), (COPIES[2], 'local.copy.call3', 'h_copy'), (CLEAR, 'local.scene.clear', 'hide_sprites'))
INTERIORS = ()                  # every patched instruction keeps its length
CMP = hooklib.CMP_R             # all but T, MEMPTR: R too (the game reads it)
DEAD = (16, 17, 18, 19, 20, 21, 22, 23)        # not-address: AF', BC', DE', HL': only the draw leaves values there; every other user loads first


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_way_of_the_exploding_fist(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

KINDS = ('player', 'opponent')
BODY, INSIDE, OUTLINE, SHADOW, DOTS = 1, 2, 3, 4, 5
DARK_WHITE, RED, GROUND_COLOUR = 0xB6, 0xE0, 0xFC   # not-address: colours RRRGGGBB
# body, inside, outline, shadow, dots left out of the cloth
# body, skin and belt, outline, shadow, cloth dots. The outline is the ground he stands on: bright yellow in all three scenes.
COLOURS_OF = {'player': (0x00, DARK_WHITE, GROUND_COLOUR, 0x00, 0x00), 'opponent': (0x00, DARK_WHITE, GROUND_COLOUR, 0x00, RED)}
SCENES = 3
FLOOR = range(17, 24)                                   # not-address: the attribute rows of the ground the fighters stand on
FREE = (0x03, 0xA0, 0xE0, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xD8, 0xFC)     # not-address: entries 6-15: the computer's colours
# dots the flood finds open that are body: a belt whose end the drawing leaves open, a foot whose edges are the shadow's
CLOSED = {1: ((12, 39, 13, 39), (12, 40, 22, 44)), 19: ((12, 38, 18, 40),), 42: ((40, 56, 41, 61), (40, 62, 42, 62))}
# feet the original's drawing cuts off at the picture's right edge (column 55): (first row, last row) of the end drawn in column 56
ENDS = {5: ((28, 30),), 23: ((38, 39),), 42: ((52, 54),), 43: ((52, 54), (62, 62))}
LOW = (9, 10, 20, 21, 22, 23, 32, 58)            # pictures whose shadow stays on the ground: his outline may lie over it
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (-1, 1), (1, -1), (-1, -1))


def _word(get, a):
    return get(a) | get(a + 1) << 8


def picture(get, n):
    """The game's picture n -> [(on the ground, first row, [(first byte, bytes) a row])], as drawn looking right."""
    p = S('local.pictures.base') + _word(get, S('local.pictures.table') + 2 * n) & 0xFFFF
    q, out = p + 3, []
    for _ in range(get(p)):
        y, size, d = get(q + 1), _word(get, q + 2), q + 4
        width, d, rows = get(d), d + 1, []
        while get(d):
            h = get(d)
            if h & 0x80:
                k, step = h & 7, (h & 7) + 1
            else:
                k, step = h & 7, width
            rows.append((h >> 3 & 7 if h & 0x40 else 0, [get(d + 1 + i) for i in range(k)]))
            d += step
        out.append((y == 0xFF, 0 if y == 0xFF else y, rows))
        q += 4 + size
    return out


def ink_of(get, parts, second=False):
    """The ink the parts leave, one drawn over the other as the game does (a row is one span: its paper wipes what it covers).
    second: through the second fighter's cloth tables, by odd and even row."""
    out, edge, t = set(), S('local.edge.tables'), S('local.cloth.tables')
    for _g, y0, rows in parts:
        for r, (skip, data) in enumerate(rows):
            for i, v in enumerate(data):
                stay = (get(edge + v) if i == 0 else 0) | (get(edge + 0x100 + v) if i == len(data) - 1 else 0)
                v = get(t + 0x100 * (r & 1) + v) if second else v
                for k in range(8):
                    d = (8 * (skip + i) + k, y0 + r)
                    if v >> 7 - k & 1:
                        out.add(d)
                    elif not stay >> 7 - k & 1:
                        out.discard(d)
    return out


def shadow_of(ink, low):
    """The dots of the hatched ground shadow: two of three on, one dot to the left a row down."""
    out, xs = set(), [x for x, _y in ink]
    for ph in range(3):
        on = lambda x, y: (x + y + ph) % 3 != 0         # noqa: E731,B023
        core = set()
        for y in range(low, low + 15):
            for x in range(min(xs) - 3, max(xs) + 3):
                win = [(x + i, y + j) for j in (0, 1) for i in range(7)]
                if all((t in ink) == on(*t) for t in win):
                    core |= {t for t in win if t in ink}
        new = core
        while new:                                      # along the hatch: short runs in the same beat
            more = set()
            for x, y in new:
                for a, b in ((3, 0), (-3, 0), (1, -1), (-1, 1), (1, 0), (-1, 0), (0, -1), (0, 1)):
                    t = (x + a, y + b)
                    if t in ink and t not in core and on(*t) and t[1] >= low:
                        lo = hi = t[0]
                        while (lo - 1, t[1]) in ink:
                            lo -= 1
                        while (hi + 1, t[1]) in ink:
                            hi += 1
                        if hi - lo < 2:
                            more.add(t)
            core |= more
            new = more
        out |= core
    return out


def groups(dots, near=N4):
    left, out = set(dots), []
    while left:
        todo = [left.pop()]
        got = set(todo)
        while todo:
            x, y = todo.pop()
            for dx, dy in near:
                t = (x + dx, y + dy)
                if t in left:
                    left.discard(t)
                    got.add(t)
                    todo.append(t)
        out.append(got)
    return out


def body_of(ink, n=None):
    """-> (lines and cloth, what they enclose, shadow). Open gaps, and the ground between the legs over the shadow, are neither."""
    low = max(y for _x, y in ink)
    shadow = shadow_of(ink, low - 13)
    xs, ys = [x for x, _y in ink], [y for _x, y in ink]
    box = {(x, y) for x in range(min(xs) - 1, max(xs) + 2) for y in range(min(ys) - 1, max(ys) + 2)}
    closed = [g for g in groups(box - ink) if (min(xs) - 1, min(ys) - 1) not in g]
    big = set().union(*[g for g in closed if len(g) > 2])
    touch = lambda g, s: any((x + a, y + b) in s for x, y in g for a, b in N4)      # noqa: E731
    for g in groups(ink - shadow, N8):                  # a sliver of the shadow outside the hatch's beat
        if len(g) < 14 and min(y for _x, y in g) >= low - 6 and not touch(g, big):
            shadow |= g
    inside = set()
    for g in closed:
        if shadow and touch(g, shadow):
            edge = {(x + a, y + b) for x, y in g for a, b in N4} - g
            if len(g) <= 4 and 2 * len(edge & shadow) > len(edge):
                continue                                # between the hatch's lines
            if max(y for _x, y in g) - min(y for _x, y in g) >= 7:
                continue                                # the ground between the legs
        inside |= g
    for x0, y0, x1, y1 in CLOSED.get(n, ()):
        inside |= {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - ink
    return ink - shadow, inside, shadow


def cloth_of(lines, inside):
    """Where the second fighter's pattern may leave a coloured dot: the first fighter's whole black areas (a dot of a 3 x 3 block of
    ink), not beside skin on two sides or more. His drawn lines (face, hands, shoes) stay lines: black, as the first fighter's."""
    block = {(x + i, y + j) for x, y in lines if all((x + a, y + b) in lines for a in range(3) for b in range(3))
             for i in range(3) for j in range(3)}
    return {(x, y) for x, y in block if sum((x + a, y + b) in inside for a, b in N4) < 2}


def cover(dots):
    """The fewest 16 x 16 boxes, in bands of rows, that hold the dots -> [(x, y)]"""
    best = None
    y0, y1 = min(y for _x, y in dots), max(y for _x, y in dots)
    for off in range(16):
        out = []
        for y in range(y0 - off, y1 + 1, 16):
            xs, at = sorted({a for a, b in dots if y <= b < y + 16}), None
            for x in xs:
                if at is None or x >= at + 16:
                    at = x
                    out.append((x, y))
        if best is None or len(out) < len(best):
            best = out
    return best


class Art:
    """Everything made from the game's pictures: the tiles for both fighters, the lists, the tables."""

    def __init__(self, get, times, org, cmap=None):
        self.tiles, self.at, self.boxes = ({}, {}), {}, []       # tiles: fighter -> {picture: bytes}
        cmap = cmap or {}
        for n in range(PICS):
            parts, places = picture(get, n), []
            looks = [{}, {}]
            rows = [0xFF if g else y for g, y, _r in parts]
            for ground in (False, True):
                mine = [p for p in parts if p[0] == ground]
                if not mine:
                    places.append([])
                    continue
                ink, second = ink_of(get, mine), ink_of(get, mine, True)
                ends = set() if ground else {(ACROSS, y) for a, b in ENDS.get(n, ()) for y in range(a, b + 1)}
                ink, second = ink | ends, second | ends
                lines, inside, shadow = body_of(ink, n) if not ground else (set(), set(), ink)
                solid, wear = lines | inside, cloth_of(lines, inside)
                edge = figoutline.outline(solid) if solid else set()
                room = solid | shadow | figoutline.outline(solid | shadow)
                places.append(cover(room))
                for k in (0, 1):
                    v = dict.fromkeys(edge, OUTLINE)
                    v.update(dict.fromkeys(inside, INSIDE))
                    v.update({d: BODY if k == 0 or d in second or d not in wear else DOTS for d in lines})
                    v.update({d: SHADOW for d in shadow if k == 0 or d in second})
                    looks[k].update({(d, ground): e for d, e in v.items()})
            for k in (0, 1):
                data, boxes = bytearray(), [(b, g) for g in (True, False) for b in places[g]]
                done = set()
                for (x, y), g in boxes:
                    for j in range(16):
                        for i in range(0, 16, 2):
                            two = []
                            for a in (x + i, x + i + 1):
                                e = looks[k].get(((a, y + j), g), 0) if ((a, y + j), g) not in done else 0
                                done.add(((a, y + j), g))
                                two.append(cmap.get((KINDS[k], n, int(g), a, y + j), e) if e else 0)
                            data.append(two[0] << 4 | two[1])
                self.tiles[k][n] = bytes(data)
            self.boxes.append((rows, places))
        self.pack()
        self.make_tables(times, org)

    def pack(self):
        """Pictures into pages, the same way for both fighters; none lies across two pages."""
        room, self.where = [], {}
        for n in sorted(range(PICS), key=lambda n: -len(self.tiles[0][n])):
            size = len(self.tiles[0][n])
            p = next((i for i, used in enumerate(room) if used + size <= PAGE), None)
            if p is None:
                p = len(room)
                room.append(0)
            self.where[n] = (p, room[p])
            room[p] += size
        self.each = len(room) + (len(room) & 1)         # pages a fighter: whole banks
        self.pages = [bytearray(PAGE) for _ in range(2 * self.each)]
        for k in (0, 1):
            for n, (p, a) in self.where.items():
                t = self.tiles[k][n]
                self.pages[k * self.each + p][a:a + len(t)] = t
                first, boxes = (PAGE * (k * self.each + p) + a) // 128, self.boxes[n][1]       # not-address: bytes a pattern
                self.at['%s:%d' % (KINDS[k], n)] = ('at', [(x, y, first + len(boxes[1]) + i) for i, (x, y) in enumerate(boxes[0])])
                if boxes[1]:
                    self.at['%s:%dg' % (KINDS[k], n)] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(boxes[1])])

    def make_tables(self, times, org):
        time_at, r_at, dir_at = org
        page = bytearray(PAGE)
        size = PICS * 16                                # not-address: fighter, side, shift
        page[time_at:time_at + 2 * size], page[r_at:r_at + size] = times[:2 * size], times[2 * size:3 * size]
        at = dir_at + 8 * PICS
        for n, (rows, places) in enumerate(self.boxes):
            lst = bytes((len(rows), *rows))
            for boxes in places[::-1]:                  # the shadow on the ground behind him
                lst += bytes((len(boxes),)) + b''.join(bytes((32 + x, 32 + ACROSS - 16 - x, 32 + y)) for x, y in boxes)
            p, a = self.where[n]
            count = sum(map(len, places))
            if count > NMAX:
                raise ValueError('picture %d needs %d sprites' % (n, count))
            page[dir_at + 8 * n:dir_at + 8 * n + 7] = bytes((at & 255, at >> 8, count, LIB_PAGE + p, LIB_PAGE + self.each + p, a & 255, a >> 8))
            page[at:at + len(lst)] = lst
            at += len(lst)
        if at > PAGE:
            raise ValueError('the tables do not fit')
        self.table_page, self.table_end = bytes(page), at


def rgb9(c):
    return bytes((c, 1 if c & 3 else 0))


def palette():
    return b''.join(rgb9(c) for k in KINDS for c in (0, *COLOURS_OF[k], *FREE))


# ---- the draw's own time and R -----------------------------------------------------------------------------------------------

def draw(mem, n, k, flip, shift, fill=0, width=10, top=100, sim=None):
    """The game's own draw of a picture into a window filled with one byte -> (window bytes, T, R)"""
    from skoolkit import CSimulator
    m = bytearray(mem)
    m[WINDOW:WINDOW + width * 100] = bytes((fill,)) * (width * 100)       # not-address: rows
    m[WIDTH], m[WIN_TOP], m[SIDE], m[KIND] = width, top, flip, k
    site = FIG2 if k else FIG1
    m[site:site + 3] = T.expected('local.fig.call2' if k else 'local.fig.call1')[:3]
    p = S('local.pictures.base') + _word(m.__getitem__, S('local.pictures.table') + 2 * n) & 0xFFFF
    s = (CSimulator or __import__('skoolkit.simulator').simulator.Simulator)(m)
    r = s.registers
    r[2], r[3], r[4], r[5], r[6], r[7], r[12], r[15], r[25] = shift, 0, WINDOW >> 8, WINDOW & 255, p >> 8, p & 255, TAIL_ADDR + 0xC0, 0, 0
    s.run(site, site + 3)
    return bytes(s.memory[WINDOW:WINDOW + width * 100]), r[25], r[15] & 127


def measure(mem):
    """The table of the profile's `draw`: T / 14 (words), then what h_fig adds to R, by picture x 16 + fighter x 8 + side x 4 + shift."""
    t, rr = bytearray(), bytearray()
    for n in range(PICS):
        rows = [GROUND - 100 if g else y for g, y, _r in picture(mem.__getitem__, n)]
        bits = sum(bin(y).count('1') for y in rows)
        for i in range(16):
            _b, time, r = draw(mem, n, i >> 3, i >> 2 & 1, i & 3)
            t += round(time / 14).to_bytes(2, 'little')
            rr.append(r - bits - 7 & 127)               # the hook's own instructions: 7
    return bytes(t + rr)


# ---- the patch --------------------------------------------------------------------------------------------------------------

class _Page:
    stub_extra, setup_call, hook_page_data = b'', None, b''
    uses_printer_buffer = keep_printer_buffer = True
    tail_addr, sites, code = TAIL_ADDR, (), b''
    # The beeper's noise routine reads ROM 0x000A-0x03FF, where the Next's own ROM holds other bytes: Sinclair's 48K ROM
    # as the alternate ROM (an empty range of the page into it) for slot 0; slot 1 stays the RAM page.
    altrom, ram_slot1_after_alt = (CODE, CODE), True

    def restore_tail(self, s):
        """The start-up tail lies where the game's stack is: it jumps to code in the hook page, which puts the game's bytes back
        over it and then loads the registers."""
        from . import z80tonex as zt
        tail, _, restore, _ = zt.build_tail(s, self.tail_addr, self.slot1, True, True)
        entry = RESTORE + len(tail)
        code = (b'\xF3\x21' + zt.w16(RESTORE) + b'\x11' + zt.w16(self.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0'
                + tail[restore:])
        if entry + len(code) > REGBLOCK:
            raise ValueError('the restore code runs into the register block')
        page = bytearray(self.page)
        page[RESTORE - PAGE:entry - PAGE] = bytes(s.read(self.tail_addr + i) for i in range(len(tail)))
        page[entry - PAGE:entry - PAGE + len(code)] = code
        self.page = bytes(page)
        self.original_pc, self.tail_restore_bytes, s.pc = s.pc, len(tail), entry

    def base_page(self):
        from .nextboot import _roms
        a = bytearray(_roms()[0][PAGE:RAM])             # the ROM's own bytes wherever the hooks are not: the game reads tables there
        a[:len(self.code)] = self.code
        a[STATE - CODE:STATE_END - CODE] = bytes(STATE_END - STATE)
        self.page, self.slot1, self.extra_banks = bytes(a), (HOOK_PAGE, REGBLOCK), {HOOK_PAGE // 2: bytes(a) + bytes(PAGE)}

    def ram_of(self, snap):
        if snap.is128:
            raise ValueError('Exploding Fist patch expects the 48K snapshot')
        return bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

    def apply(self, snap):
        self.ram_of(snap)
        self.restore_tail(snap)
        self.extra_banks = {HOOK_PAGE // 2: self.page + bytes(PAGE)}


class PlainPatch(_Page):
    """The plain .nex: no hooks; the page holds only the start-up's restore."""
    name = 'Exploding Fist plain conversion'

    def __init__(self):
        self.base_page()


class Patch(_Page):
    name = 'Exploding Fist fighters -> hardware sprites (the draw left out; ready-made pictures)'

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), look=None, own_rom=True):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's; look(art): spoil the pictures; own_rom False: the Next's own ROM left in."""
        self.prof, self.cmap, self.look = prof or load_profile(), cmap, look
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        parts = {k: (bytearray.fromhex(h[k]), y[o]) for k, o in (('page', 'h_fig'), ('setup', 'setup'))}
        for k, v in {'colours': palette(), **(poke or {})}.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            b, org = next(p for p in parts.values() if p[1] <= at < p[1] + len(p[0]))
            b[at - org:at - org + len(v)] = v
        self.code, self.stub_extra, self.setup_call = bytes(parts['page'][0]), bytes(parts['setup'][0]), y['setup']
        self.sites = [(a, T.expected(n)[:3], b'\xCD' + y[e].to_bytes(2, 'little')) for a, n, e in HOOKS if a not in unhook]
        self.pages, self.art = {}, None
        self.base_page()
        if not own_rom:
            self.altrom = None

    def set_art(self, get):
        y = self.syms
        self.art = art = Art(get, bytes.fromhex(self.prof['draw']), (y['T_TIME'], y['T_R'], y['T_DIR']), self.cmap)
        if self.look:
            self.look(art)
        self.pages = {TAB_PAGE: art.table_page, **{LIB_PAGE + i: bytes(p) for i, p in enumerate(art.pages)}}

    def apply(self, snap):
        ram = self.ram_of(snap)

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Exploding Fist dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        # the start state stands inside the first fighter's draw: go back to the start of that pass, the fighters off the screen
        back = COPIES[1] - 21                           # not-address: the draw's return in the pass with two windows (after CALL)
        top = next((a for a in range(snap.sp, snap.sp + 24, 2) if _word(lambda i: ram[i - RAM], a) == back), None)
        if top is None:
            raise ValueError('the start state is not inside a fighter\'s draw')
        snap.sp, snap.pc = top + 2, S('local.pass.apart')
        bare(ram)
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.restore_tail(snap)
        self.extra_banks = {HOOK_PAGE // 2: self.page + self.pages[TAB_PAGE]}
        for p in range(LIB_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]


def row_at(y):
    return hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2)


def bare(ram):
    """The screen's rows under the fighters from the game's clean scenery (ram: from 0x4000 on)."""
    src = S('local.scenery') - RAM
    for y in range(TOP, 192):                           # not-address: screen rows
        a, i = row_at(y) - RAM, src + 32 * (y - TOP)
        ram[a:a + 32] = ram[i:i + 32] if y < TOP + 64 else bytes(32)


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/way_of_the_exploding_fist_colours.json'        # a painted colour map; none yet: the colours above
TILE_BANKS = 8                                          # not-address: banks of tiles from LIB_PAGE on, half of them for each fighter
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(LIB_PAGE // 2 + i for i in range(TILE_BANKS)), body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = player|opponent:picture[g]:x,y in dots of the picture as drawn looking right (g: its shadow on the ground); '
                    'one value 1-15; the fighter looking left follows'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    x, y = at.split(',')
    return kind, int(n.rstrip('g')), int(n.endswith('g')), int(x), int(y)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the pictures and the second fighter's cloth."""
    t = S('local.cloth.tables')
    d = hashlib.md5(repr([picture(peek, n) for n in range(PICS)]).encode() + bytes(peek(t + i) for i in range(512)))      # not-address: bytes
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'way_of_the_exploding_fist-1: KIND:picture[g]:x,y', 'inputs': d.hexdigest(),
            'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(HOOK_PAGE // 2, b'')[:STATE - CODE] != p.page[:STATE - CODE]:
        raise ValueError('not an Exploding Fist sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the tiles made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their tiles (figpaint): KIND:picture, and KIND:pictureg, its shadow that stays on the ground."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    from .nextboot import check
    good, patch, cmap = True, None, colour_map()
    for label, patch, tail in (('Plain', PlainPatch(), ''), ('Sprites', Patch(cmap=cmap), '_sprites')):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = check(path, z80, patch, (conv[1], conv[1] + len(conv[2])))
        bad += enginekit.restored_boot_check(path, z80, patch) + enginekit.restored_boot_check(path, z80, patch, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
    return good, patch


# ---- the verifier ------------------------------------------------------------------------------------------------------------

POLL = 150                      # not-address: 3.5 MHz T added to a poll of the video line: the model waits in fewer steps
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in (no interrupts)
SLACK = 3000                    # not-address: T a pass may differ: about 13 lines, one part in fifty of a pass
PACE = (980, 1020)              # not-address: per mille of the original's time over all passes


class Next(hooklib.NextModel):
    """hooklib's Next with slot 0's pages."""

    def __init__(self, sim, patch, rom, **k):
        self.pages, self.rom0, self.halves = patch.pages, rom, None
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x50:                                 # not-address: NextReg number
            self.sim.memory[:PAGE] = self.rom0 if v == 0xFF else self.pages[v]

    def read_port(self, regs, port):
        if port == 0x253B and self.sel == 0x1F:         # not-address: port, NextReg number
            self.real += POLL
        return hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                          # not-address: sprite patterns
            if self.halves is None:
                self.halves = self.shown_halves()
            if self.pidx >> 7 in self.halves:
                self.c['upload into a shown pattern!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def _attr(self, n, k, v):
        self.halves = self._shown = None
        self.attrs[n][k] = v


def sprite_layer(nx):
    """-> 192 x 256 bytes: palette x 16 + entry of the front sprite's dot, 0 where none; and each fighter's own layer."""
    np = _np()
    layers = [np.zeros((256, 336), np.uint8) for _ in KINDS]         # not-address: lines and dots, 32 / 48 more than the screen
    front = np.zeros((256, 336), np.uint8)                           # not-address
    for a in nx.attrs:
        if not a[3] & 0x80 or not a[3] & 0x40 or not a[4] & 0x80:
            continue
        x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        at = (a[3] & 63) << 8 | (128 if a[4] & 0x40 else 0)
        b = np.frombuffer(bytes(nx.pattern[at:at + 128]), np.uint8).reshape(16, 8)
        t = np.stack([b >> 4, b & 15], 2).reshape(16, 16)
        t = t[:, ::-1] if a[2] & 8 else t
        if y > 240 or x > 320:                                       # not-address: past the screen
            continue
        k = (a[2] >> 4) - 1
        for lay, v in ((layers[k], t), (front, np.where(t, t | (k + 1) << 4, 0))):
            part = lay[y:y + 16, x:x + 16]
            part[:] = np.where(t, v, part)
    cut = lambda q: q[32:, 32:288]                                   # noqa: E731  not-address: the screen in sprite dots
    return cut(front)[:192], [cut(q)[:192] for q in layers]


def bits(m, y0=0):
    """The screen memory's rows from y0 on as 0 / 1 dots."""
    np = _np()
    return np.unpackbits(np.frombuffer(b''.join(bytes(m[row_at(y):row_at(y) + 32]) for y in range(y0, 192)), np.uint8)).reshape(-1, 256)


class Checker:
    def __init__(self, patch, collect=0, every=1):
        self.patch, self.collect, self.every = patch, collect, every
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.page, self.sprites = bytearray(patch.page), None        # the hooks' page and the sprites, kept between passes
        self.site_bytes = {a + i for a, _o, n in patch.sites for i in range(len(n))}
        self.known, self.open, self.truth, self.frame = {}, None, None, 0
        self.seen = spritecheck.Passes()
        from .nextboot import _roms
        self.rom0 = bytes(_roms()[0][:PAGE])

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def dots(self, mem, k):
        """What the game's own draw puts on the screen for fighter k: (ink, everything it covers, the same without
        the second fighter's cloth, the ink without it), from its draw into an empty and a full window."""
        np = _np()
        pic = mem[S('local.fig2.picture' if k else 'local.fig1.picture')]
        x, y = (mem[S('local.fig2.place' if k else 'local.fig1.place') + i] for i in (0, 1))
        flip = mem[S('local.fig.sides') + k]
        key = (pic, k, flip, x & 3)
        if key not in self.known:
            take = lambda j, f: np.unpackbits(np.frombuffer(draw(mem, pic, j, flip, x & 3, f)[0], np.uint8)).reshape(100, 80)       # noqa: E731  not-address
            a, b, w = take(k, 0), 1 - take(k, 255), 1 - take(0, 255)
            self.known[key] = a, a | b, a | b | w | take(0, 0), take(0, 0)
        ink, full, whole, plain = (np.zeros((192, 256), np.uint8) for _ in range(4))
        left = (x >> 2) * 8
        for r0, r1, at in ((GROUND - 100, 100, GROUND), (0, GROUND - 100, y)):           # not-address: the draw's test window: ground at 78
            h, w = min(r1 - r0, 192 - at), min(80, 256 - left)                           # not-address
            if h > 0 and w > 0:                         # the ground's part first, he over it
                part = [src[r0:r0 + h, :w] for src in self.known[key]]
                here = slice(at, at + h), slice(left, left + w)
                ink[here] = np.where(part[1], part[0], ink[here])
                full[here] |= part[1]
                whole[here] |= part[2]
                plain[here] = np.where(part[2], part[3], plain[here])
        return ink, full, whole, plain

    def ends(self, mem, k):
        """The ends drawn on fighter k's cut feet: (their dots, the room their fill may take beyond the game's own span)"""
        np = _np()
        pic, side = mem[S('local.fig1.picture') + 2 * k], mem[S('local.fig.sides') + k]
        x, y = (mem[S('local.fig1.place') + 2 * k + i] for i in (0, 1))
        dots, room = (np.zeros((192, 256), bool) for _ in range(2))
        for a, b in ENDS.get(pic, ()):
            for q in range(ACROSS - 14, ACROSS + 1):    # not-address: a foot's length
                at = 2 * x + (ACROSS - 1 - q if side else q)
                if 0 <= at < 256:
                    room[y + a - 3:y + b + 2, at] = True
                    if q == ACROSS:
                        dots[y + a:y + b + 1, at] = True
        return dots, room

    # one pass: from the first draw to the end of the copy that shows it
    def run_pass(self, mem, R, stop, line=0, speed=0, page=None, sprites=None):
        from skoolkit import CSimulator
        from . import simpool, sk
        o = CSimulator(bytearray(mem))
        for i in range(len(R)):
            o.registers[i] = R[i]
        o.run(R[24], stop)
        m = bytearray(mem)
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        m[PAGE:RAM] = self.page if page is None else page
        m[:PAGE] = self.rom0
        sim = simpool.machine(sk.rw_simulator(), m, list(R), slot='fist_build', copy=True)
        nx = Next(sim, self.patch, self.rom0, line=line, speed=speed)
        was = sprites or self.sprites
        if was:
            nx.pattern[:], nx.attrs = was[0], [list(a) for a in was[1]]
        self.empty = None
        if R[24] != CLEAR:                              # the same pass with the draws taken out: the game's own bare scenery
            e = bytearray(mem)
            e[FIG1:FIG1 + 3] = e[FIG2:FIG2 + 3] = bytes(3)
            e = CSimulator(e)
            for i in range(len(R)):
                e.registers[i] = R[i]
            e.run(R[24], stop)
            self.empty = bytes(e.memory[:RAM + 0x1800])         # not-address: up to the pixels' end
        t0, r, mm, ops, n = nx.now(), sim.registers, sim.memory, sim.opcodes, 0
        while r[24] != stop:
            ops[mm[r[24]]]()
            n += 1
            if n > 400000:                              # not-address: instructions
                raise RuntimeError('no return to %04X (PC %04X)' % (stop, r[24]))
        return o, sim, nx, o.registers[25] - R[25], nx.now() - t0

    def same(self, o, sim, R, what, window=None):
        """Registers and memory, but for what only the draw left out writes."""
        bad = [i for i in CMP if i not in DEAD and not (what == 'scene' and i < 2) and o.registers[i] != sim.registers[i]]
        if bad:
            self.fail('%s: register differs' % what, (bad, [o.registers[i] for i in bad], [sim.registers[i] for i in bad]))
        a, b = bytes(o.memory[RAM:0x10000]), bytes(sim.memory[RAM:0x10000])       # not-address: the end of memory
        if a != b:
            free = scratch(R[12])
            odd = [RAM + i for i in range(len(a)) if a[i] != b[i] and RAM + i not in free and RAM + i not in self.site_bytes and i not in SHOWN]
            if odd:
                self.fail('%s: memory differs' % what, (len(odd), ['%04X' % i for i in odd[:5]]))

    def begin(self, mem, R):
        self.open = (mem, R)
        if self.truth is None:                          # the start state or a new scene: nothing drawn over the scenery yet
            ram = bytearray(mem[RAM:])
            if self.c['passes'] == 0:
                bare(ram)
            self.truth = bytes(ram[:0x1800])            # not-address: the pixels

    def end(self, stop):
        mem, R = self.open
        self.open = None
        self.c['passes'] += 1
        n = self.c['passes']
        if self.every > 1 and n > 200 and n % self.every:       # not-address: passes all checked first
            return
        self.check(mem, R, stop)

    def check(self, mem, R, stop, now=None):
        np, c = _np(), self.c
        now = now or {BOTH: (0, 1), COPIES[2]: (1,)}.get(stop - 3, (0,))        # the fighters this pass draws
        mem = bytearray(mem)
        truth = b'\0' * RAM + self.truth
        for y in range(TOP, 192):                       # the build's own screen holds the bare scenery there
            a = row_at(y)
            mem[a:a + 32] = truth[a:a + 32]
        try:
            o, sim, nx, t0, t1 = self.run_pass(mem, R, stop, line=(n := c['passes checked']) * 37 % 312)
        except RuntimeError as e:
            return self.fail('the build did not come back', (str(e),))
        c['passes checked'] = n + 1
        self.same(o, sim, R, 'pass')
        for k, v in nx.c.items():
            c[k] += v
        self.page = bytearray(sim.memory[PAGE:RAM])
        self.sprites = bytearray(nx.pattern), [list(a) for a in nx.attrs]
        if nx.nr.get(0x50, 0xFF) != 0xFF or nx.nr[7] & 3:            # not-address: NextReg numbers
            self.fail('pass: slot 0 or the speed not put back')
        c['T original'] += t0
        c['T build'] += t1
        c['worst pass, per mille of the original'] = max(c['worst pass, per mille of the original'], round(1000 * t1 / t0))
        c['most sprites'] = max(c['most sprites'], len(nx.visible()))
        if abs(t1 - t0) > SLACK:
            self.fail('a pass takes another time than the original\'s', (round(t0), round(t1)))
        # the picture
        scene = bits(sim.memory, TOP)
        want = bits(self.empty, TOP)
        self.truth = self.empty[RAM:]
        c['scenery dots checked'] += scene.size
        front, own = sprite_layer(nx)
        figs = [self.dots(mem, k) for k in (0, 1)]
        order = (1, 0) if mem[S('local.depth.flag')] == 0 else (0, 1)
        self.shown = getattr(self, 'shown', {})
        for k in now:
            self.shown[k] = figs[k]
        lost = int((scene != want).sum())
        if lost:
            self.fail('a figure or a hole on the screen memory', (lost,))
        cells = np.zeros((24, 32), bool)
        on = [k for k in self.shown if self.shown[k][0].any()]        # the fighters the game's draw puts on the screen
        self.seen.add(self.frame, [KINDS[k] for k in on], [KINDS[k] for k in on if own[k][TOP:].any()])
        for k, (ink, full, whole, plain) in self.shown.items():
            e = own[k]
            line, inside, ring, dark, open_ = e == BODY, e == INSIDE, e == OUTLINE, e == SHADOW, e == DOTS
            missing = int(((ink == 1) & ~(line | dark)).sum())
            under = int(((ink == 1) & ring).sum())      # his outline over his own shadow on the ground
            c['dots of a shadow under the outline'] += under
            missing -= under if mem[S('local.fig1.picture') + 2 * k] in LOW else 0
            drawn = line & (ink == 0) & (plain == 1)    # a drawn line the cloth's pattern broke: whole, as the first fighter's
            end, room = self.ends(mem, k)
            c['dots of ends drawn on cut feet'] += int(end.sum())
            if (end & ~line).any():
                self.fail('a cut foot without its end', (int((end & ~line).sum()),))
            extra = int(((ink == 0) & (line | dark) & ~drawn & ~end).sum()) + (int(drawn.sum()) if k == 0 else 0)
            c['dots of broken lines made whole'] += int(drawn.sum())
            body = line | inside | open_
            near = np.zeros_like(body)
            near[1:] |= body[:-1]
            near[:-1] |= body[1:]
            near[:, 1:] |= body[:, :-1]
            near[:, :-1] |= body[:, 1:]
            stray = int(((inside | open_) & (whole == 0) & ~room).sum()) + int((ring & ~near).sum()) + int((near & ~body & ~ring & ~dark).sum())
            c['ink dots compared'] += int(ink.sum())
            c['kind ' + KINDS[k]] += 1
            if not e[TOP:].any():
                self.fail('a figure for a pass without its sprite')
            skin = np.pad(inside, 1).astype(np.uint8)
            red = int((open_ & (skin[:-2, 1:-1] + skin[2:, 1:-1] + skin[1:-1, :-2] + skin[1:-1, 2:] > 1)).sum())
            if red or (open_ & (plain == 0)).any():
                self.fail('a cloth dot in the skin', (red,))
            if missing or extra or stray:
                self.fail('%s: his sprites are not the game\'s figure' % KINDS[k], (missing, extra, stray, mem[S('local.fig1.picture') + 2 * k]))
            on = np.argwhere(ink)
            cells[on[:, 0] >> 3, on[:, 1] >> 3] = True
        for k in (0, 1):
            if k not in self.shown and own[k].any():
                self.fail('sprites of a fighter not drawn yet')
        want_front = np.zeros_like(front)
        for k in order:
            want_front = np.where(own[k], own[k] | (k + 1) << 4, want_front)
        if (want_front != front).any():
            self.fail('the wrong fighter in front', (int((want_front != front).sum()),))
        # against the original's own screen: every dot of the front figure as the game shows it
        scr, e = bits(o.memory), front & 15
        w1, w2 = (bytes(o.memory[S('local.win1.x') + i] for i in range(j, j + 4)) for j in (0, 4))
        sure = (front > 0) & (e != OUTLINE)
        for k in now:
            sure &= ~((front >> 4 == k + 1) & self.ends(mem, k)[0])
        for k in now:                                   # a dot left out at the cloth's edge: the game leaves the scenery there
            sure &= ~((front >> 4 == k + 1) & (e != BODY) & (self.shown[k][1] == 0))
            sure &= ~((front >> 4 == k + 1) & (e == BODY) & (self.shown[k][0] == 0) & (self.shown[k][3] == 1))      # a line made whole
        if len(now) == 2 and w1[::2] == w2[::2]:                             # both in one window: the front one's gaps show the back one here
            sure &= ((front >> 4) == order[1] + 1) | (self.shown[order[1]][1] == 0)
        else:
            sure &= np.isin(front >> 4, [k + 1 for k in now])
        off = int(((((e == BODY) | (e == SHADOW)) != (scr == 1)) & sure)[TOP:].sum())
        off += int(((scr[TOP:] != want) & ~np.any([self.shown[k][1][TOP:] == 1 for k in now], axis=0) & (front[TOP:] == 0)).sum())
        c['dots compared with the original screen'] += int(sure.sum())
        if off:
            self.fail('the picture differs from the original screen', (off,))
        c['visible cells checked'] += int(cells.sum())
        c['visible cells with a figure, original'] += int(cells.sum())
        diff = scene != want
        c['visible cells with a figure'] += int(sum(diff[8 * (r - TOP // 8):8 * (r - TOP // 8) + 8, 8 * q:8 * q + 8].any()
                                                   for r, q in np.argwhere(cells) if r >= TOP // 8))
        kind = 'both' if stop == BOTH + 3 else 'apart'
        if self.collect and sum(s[0] == kind for s in self.states) < self.collect and n % 7 == 3:
            self.states.append((kind, bytes(mem), R, stop, bytes(self.page), self.sprites))

    def clear(self, mem, R):
        """A new scene: the hook in place of LD HL,0x5800."""
        if self.collect and self.sprites and not any(s[0] == 'scene' for s in self.states):
            self.states.append(('scene', bytes(mem), R, R[24] + 3, bytes(self.page), self.sprites))
        self.truth, self.shown = None, {}
        o, sim, nx, _t0, _t1 = self.run_pass(mem, R, R[24] + 3)
        self.same(o, sim, R, 'scene')
        self.c['scenes'] += 1
        if nx.visible():
            self.fail('sprites left when the scene is cleared', (len(nx.visible()),))
        self.page, self.sprites = bytearray(sim.memory[PAGE:RAM]), (bytearray(nx.pattern), [list(a) for a in nx.attrs])


SHOWN = frozenset(row_at(y) - RAM + i for y in range(TOP, 192) for i in range(32))        # the screen's rows checked dot for dot


def scratch(sp):
    """Addresses only the draw left out writes and reads (or that are written before they are read): the window, the plotter's
    variables, the draw's variables, and the bytes under the game's stack."""
    out = set(range(WINDOW, 0x10000)) | set(range(sp - STACK_MAX, sp))      # not-address: the end of memory
    return out | set(range(S('local.plot.state'), S('local.plot.state') + 0x36)) | set(range(S('local.fig.state'), S('local.fig.state') + 2)) \
        | set(range(S('local.fig.state') + 4, S('local.fig.state') + 8)) | set(range(S('local.fig.state') + 11, S('local.fig.state') + 19))


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1, seen=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from .simrun import play_rzx
    chk = Checker(patch, collect, every)
    chk.seen = chk.seen if seen is None else seen

    class Hooks:
        write_filter = chk.site_bytes

        def on_sim(self, sim):
            self.R, self.m = sim.registers, sim.memory

        def on_frame(self, n):
            chk.frame = n
            if progress and not n % 500:                # not-address: frames between progress lines
                progress(n, chk.c)

        def on_desync(self, *a):
            chk.fail('replay desynchronised', a[:2])

        def on_write(self, a, v, pc, mem):
            if a in chk.site_bytes:
                chk.fail('game wrote a patched place', (a,))

        def before(self, pc):
            if pc not in STOPS:
                return
            if pc in (FIG1, FIG2):
                if chk.open is None:
                    chk.begin(bytes(self.m[0:0x10000]), list(self.R))       # not-address: 64K
            elif pc == CLEAR:
                chk.clear(bytes(self.m[0:0x10000]), list(self.R))           # not-address: 64K
            elif chk.open is not None:
                chk.end(pc + 3)
    hooks = Hooks()
    hooks.c = chk.c                                      # hook_times reads the times here
    chk.c['frames'] = play_rzx(rzx_path, hooks, stop=stop)
    return (chk.c, dict(chk.ex), chk.states) if collect else (chk.c, dict(chk.ex))


STOPS = frozenset(a for a, _n, _e in HOOKS)


def hook_times(checker):
    """The passes' total 3.5 MHz T: (the original's, the build's), waits included."""
    c = getattr(checker, 'c', checker)
    return c['T original'], c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------------

UNIT_EX = {}


def posed(mem, one, two, depth):
    """A recorded state at the pass's preparation with the fighters set: (picture, across, down, side) each."""
    m = bytearray(mem)
    for k, (n, x, y, side) in enumerate((one, two)):
        m[S('local.fig1.picture') + 2 * k] = n
        m[S('local.fig1.place') + 2 * k], m[S('local.fig1.place') + 2 * k + 1] = x, y
        m[S('local.fig.sides') + k] = side
        for i, v in enumerate((x, x + ACROSS // 2, y, y + 70)):      # not-address: a picture's rows
            m[S('local.fig1.before') + 4 * k + i] = v
    m[S('local.depth.flag')] = depth
    return bytes(m)


NOISE = 0x000A, 0x0401           # not-address: the ROM the noise routine (beeper) reads, from and to


def rom_noise_given(patch):
    """Does the machine give the noise routine Sinclair's bytes, whatever its own ROM holds (here: every byte other)?"""
    from .nextboot import _roms, rom_view
    rom = _roms()[0]
    a, b = NOISE
    return bytes(rom_view(patch, bytes(v ^ 0x55 for v in rom))[a:b]) == bytes(rom[a:b])


def palette_left(patch):
    """Run the build's own start-up set-up -> {sprite palette entry: (first byte, second byte)} as a Next takes it."""
    from . import sk
    org, stop, sp = patch.syms['setup'], 0x5B00, TAIL_ADDR + 0x80       # not-address: a return address, a stack
    m = bytearray(2 * RAM + 2 * RAM)
    m[org:org + len(patch.stub_extra)] = patch.stub_extra
    m[sp], m[sp + 1] = stop & 255, stop >> 8
    sim = sk.rw_simulator()(m)
    got, at = {}, {'sel': 0, 'i': 0, 'half': None}

    def nextreg(reg, v):
        if reg == 0x43:                                 # not-address: NextReg numbers
            at.update(sel=v, half=None)
        elif reg == 0x40:                               # not-address: NextReg number
            at.update(i=v, half=None)
        elif reg in (0x41, 0x44) and at['sel'] >> 4 & 7 == 2:       # not-address: the first sprite palette
            if reg == 0x41:                             # not-address: one byte, an entry each
                got[at['i']] = v, 1 if v & 3 else 0
            elif at['half'] is None:
                at['half'] = v
                return
            else:
                got[at['i']] = at['half'], v & 1
            at.update(i=at['i'] + 1 & 255, half=None)
    from . import z80n
    z80n.install(sim, nextreg)
    r, ops = sim.registers, sim.opcodes
    r[12], r[24] = sp, org
    for _ in range(4000):                               # not-address: instructions
        if r[24] == stop:
            break
        ops[sim.memory[r[24]]]()
    return got


def ground_colour(mem, scene):
    """The colour of the ground in a scene, from the game's own set-up of that scene."""
    from skoolkit import CSimulator
    m = bytearray(mem)
    m[S('local.scene.number')] = scene
    stop, sp = 0x5B00, TAIL_ADDR + 0x80                 # not-address: a return address, a stack
    m[sp], m[sp + 1] = stop & 255, stop >> 8
    o = CSimulator(m)
    o.registers[12] = sp
    o.run(CLEAR, stop)
    seen = collections.Counter(o.memory[0x5800 + 32 * row + col] for row in FLOOR for col in range(32))       # not-address: the attribute area
    (a, n), = seen.most_common(1)
    if n != 32 * len(FLOOR):
        return None
    level = 7 if a & 64 else 5                          # not-address: the ULA's two levels of a colour part
    red, green, blue = (level if a >> 3 & bit else 0 for bit in (2, 4, 1))
    return red << 5 | green << 2 | blue >> 1


def palette_faults(patch, mem):
    """The colours the build's set-up leaves in both fighters' palette rows, against those meant; the outline against
    the ground of each scene. -> [fault names]"""
    got, out = palette_left(patch), []
    for k, kind in enumerate(KINDS):
        row = {e: got.get(16 * (k + 1) + e) for e in (BODY, INSIDE, OUTLINE, SHADOW, DOTS)}
        for e, colour in zip((BODY, INSIDE, SHADOW, DOTS), (COLOURS_OF[kind][i] for i in (0, 1, 3, 4))):
            if row[e] != tuple(rgb9(colour)):
                out.append('a palette entry holds another colour than meant!')
        for scene in range(1, SCENES + 1):
            ground = ground_colour(mem, scene)
            if ground is None or row[OUTLINE] != tuple(rgb9(ground)):
                out.append('an outline is not the colour of the ground!')
    return sorted(set(out))


def unit_tests(patch, states, enough=None):
    """Every picture of both fighters, both ways round, at every shift, on the ground and high, near both edges, in front and behind; the scene's clearing. -> Counter, failures end in FAIL!; enough: stop after so many failures."""
    c = collections.Counter()
    UNIT_EX.clear()
    pick = {k: next((s for s in states if s[0] == k), None) for k in ('both', 'apart', 'scene')}
    if any(v is None for v in pick.values()):
        c['a state is missing FAIL!'] += 1
        return c
    c['unit cases'] += 1
    if not rom_noise_given(patch):
        c['the noise routine reads other ROM bytes FAIL!'] += 1
        UNIT_EX['the noise routine reads other ROM bytes!'] = [NOISE]
        if enough:
            return c

    c['unit cases'] += 1 + SCENES                       # the palette; the outline against each scene's ground
    for name in palette_faults(patch, pick['scene'][1]):
        c[name[:-1] + ' FAIL!'] += 1
        UNIT_EX[name] = [(palette_left(patch).get(16 + OUTLINE),)]
        if enough:
            return c

    def case(name, kind, change):
        _k, mem, R, stop, page, sprites = pick[kind]
        chk = Checker(patch)
        chk.sprites, chk.frame = sprites, name
        for a, e in ((STATE, STATE_END), (patch.syms['LISTS'], patch.syms['lists_end'])):      # the state kept, this build's own code
            chk.page[a - CODE:e - CODE] = page[a - CODE:e - CODE]
        c['unit cases'] += 1
        if kind == 'both' and ENDS.get(name[1]):
            c['cut feet cases'] += 1
        if kind == 'scene':
            chk.clear(mem, R)
        else:
            m = change(mem)
            chk.c['passes'] = 1
            chk.begin(m, list(R))
            regs = list(R)                              # from the pass's preparation to its caller
            regs[24], regs[12] = S('local.pass.prepare'), R[12] + 2
            chk.check(m, regs, _word(m.__getitem__, regs[12]), (0, 1))
            ratio = chk.c['T build'] / max(1, chk.c['T original'])
            if ENDS.get(name[1]) and not chk.c['dots of ends drawn on cut feet']:
                chk.fail('no end looked at')
            c['worst unit pass, per mille of the original'] = max(c['worst unit pass, per mille of the original'], round(1000 * ratio))
        for k, v in chk.c.items():
            if k.endswith('!'):
                c[k[:-1] + ' FAIL!'] += v
                UNIT_EX.setdefault(k, []).append((chk.ex.get(k[:-1]) or [name])[0])
        return enough and sum(v for k, v in c.items() if k.endswith('FAIL!')) >= enough
    if case(('scene',), 'scene', None):
        return c
    for n in range(PICS):
        for side in (0, 1):
            other = (n * 7 + 5) % PICS
            x, y, z = 4 + (n * 13 + side * 5) % 90, 122 - (n % 3) * 17, 30 + (n * 11 + side) % 68      # not-address: places
            one, two = (n, x, y, side), (other, z, 122, 1 - side)                                        # not-address: rows
            if case(('both', n, side), 'both', lambda m: posed(m, one, two, n & 1)):             # noqa: B023
                return c
            if case(('turned', n, side), 'both', lambda m: posed(m, two, one, side)):            # noqa: B023
                return c
    for n in (0, 9, 26, 40):                            # not-address: pictures
        if case(('apart', n), 'apart', lambda m: posed(m, (n, 10, 122, 0), (n, 90, 122, 1), 0)):   # noqa: B023  not-address
            return c
    return c


def _shift_look(art):
    """A planted fault: one picture's tiles belong to another."""
    art.pages[0][:PAGE] = art.pages[1][:PAGE]


def _dots_look(art):
    """A planted fault: cloth dots in the second fighter's skin."""
    for p in art.pages[art.each:]:
        p[:] = bytes((DOTS << 4 if b >> 4 == INSIDE else b & 0xF0) | (b & 15) for b in p)


def _open_look(art):
    """A planted fault: the ends of picture 5's foot not drawn."""
    for kind in KINDS:
        for x, _y, p in art.at[kind + ':5'][1]:
            page, at = art.pages[p * 128 // PAGE], p * 128 % PAGE          # not-address: bytes a pattern
            for i in range(128 if x <= ACROSS < x + 16 else 0):             # not-address
                if i & 7 == (ACROSS - x) >> 1:
                    page[at + i] &= 0xF0 if ACROSS - x & 1 else 0x0F


NEGATIVES = (('the fighters not shown', dict(poke={'neg_s': b'\0\0\0'})),
             ('R not set after the draw', dict(poke={'neg_r': b'\0\0'})),
             ('R not set after the copy', dict(poke={'neg_rc': b'\0\0'})),
             ('tiles loaded over the shown ones', dict(poke={'neg_h': b'\xEE\0'})),
             ('the wrong fighter in front', dict(poke={'neg_d': b'\x20'})),
             ('the sprites stay when the scene is cleared', dict(poke={'neg_hd': b'\0\0\0'})),
             ('the draw\'s time not waited out', dict(poke={'neg_t': b'\x21\0\0'})),
             ('one fighter\'s draw left in', dict(unhook=(FIG2,))),
             ('the scene\'s clearing not hooked', dict(unhook=(CLEAR,))),
             ('a picture\'s tiles are another\'s', dict(look=_shift_look)),
             ('cloth dots in the skin', dict(look=_dots_look)),
             ('a cut foot left open', dict(look=_open_look)),
             ('Sinclair\'s ROM not brought', dict(own_rom=False)),
             ('the palette written a byte an entry', dict(poke={('neg_pal', 4): b'\x41'})),
             ('the first fighter\'s outline white', dict(poke={('colours', 2 * OUTLINE): b'\xFF\x01'})),
             ('the second fighter\'s outline white', dict(poke={('colours', 2 * (16 + OUTLINE)): b'\xFF\x01'})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'colour cells a fighter stands in (from the game\'s own draw): cells whose screen memory holds anything but the bare scenery'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the draw left out; both fighters as ready-made sprites over the bare scenery)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(cmap=colour_map()), z80)
    say('Pictures  : %d of each fighter, %d tiles each' % (PICS, sum(len(t) for t in patch.art.tiles[0].values()) // 128))      # not-address: bytes a tile
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick, seen = getattr(a, 'quick', None), spritecheck.Passes()
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=3, every=1 if quick else 6, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        pace = 1000 * c['T build'] / max(1, c['T original'])
        if not c['passes checked'] or not PACE[0] <= pace <= PACE[1]:
            fails['no pass checked, or not the original\'s time (%d per mille)' % pace] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %d passes, %d checked; %d scenes; %d dots of figures, %d dots against the original\'s screen, '
            '%d dots of scenery; most sprites %d; figures for a pass without their sprite: %d; figures on the screen memory: %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['passes'], c['passes checked'], c['scenes'], c['ink dots compared'],
                c['dots compared with the original screen'], c['scenery dots checked'], c['most sprites'],
                c['a figure for a pass without its sprite!'], c['a figure or a hole on the screen memory!'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            time of the passes %.4f of the original\'s, the worst %.3f' % (pace / 1000, c['worst pass, per mille of the original'] / 1000))
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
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
            say('Visible   : cells a fighter stands in %d; with a figure in the screen memory %d; original %d' % tuple(vis))
        ok = ok and not fails
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
