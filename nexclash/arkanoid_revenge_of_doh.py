"""Arkanoid - Revenge of Doh (Imagine, 1988, 128K) - engine 'arkanoid_revenge_of_doh': bat, balls, creatures, capsules, lasers
and sliding bricks as hardware sprites. Facts and design: games/arkanoid_revenge_of_doh.md; hooks:
asm/arkanoid_revenge_of_doh_hooks.asm; the game's places: docs/sites/arkanoid_revenge_of_doh.json (no address stands here).

The game draws the whole field again every second frame and its figures on it with mask and data. The build empties the figures'
pictures (mask 255, data 0): the plotters keep their time and count of instructions and change nothing. Every plotter call goes
through a gate that keeps place and picture and moves the figure's sprite: half the step at once, half behind the next pass's
wait. The pictures are made here from the game's graphics: the ink in one fixed colour, black inside, a black outline of one pixel.

verify() replays the recording twice: the original, then the game with its pictures emptied (no instruction is added, so the
recording's input fits both). Behind the last figure of every pass the two games' memory is the same but for the screen and the
pictures, and the build's picture (its own screen with the sprites at their whole steps) is the original's, pixel by pixel, but
for the wide black rim and shadow the original gives its figures. At every hook site the patched code runs beside the original's
from the same state, on a model of the Next that knows the video line: no sprite may change while the beam is on it.
"""
import collections
import copy
import hashlib
import json
import os
import zlib

from . import enginekit, figoutline, hooklib, hwaddr, joystick, lookcheck, runchecks, scenerypaint, seethrough, sitetable, spritecheck, startpics
from . import recolour as rc

ENGINE = RECORD_NAME = 'arkanoid_revenge_of_doh'
T = sitetable.load(ENGINE)
S = T.site
RAM, SCREEN = hwaddr.BANK_SIZE, hwaddr.SCREEN
AREA, TAIL = S('local.start.once'), S('start.tail')
AREA_END, TAIL_END = AREA + 63, hwaddr.PRINTER_BUFFER + 0x80     # not-address: the start-up code's length; the round pictures
HOOKS, HPAGE = 0xA000, 21       # not-address: the hook page: where it runs, its number (the upper half of the stub's bank)
SLOT5, GPAGE, SLOT3, WIN = 0x55, 5, 0x53, 0x6000      # not-address: MMU registers, the game's page, slot 3's place
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
STUB, CBANK, SBANK, RBANK = 10, 12, 13, 14      # not-address: the stub's bank, the creatures' patterns, the others', the raw pictures
CPAGE = 2 * CBANK               # not-address: 8K pages from there on
D = {k: S('local.draw.' + {'bat': 'main_bat', 'brick': 'plain_brick'}.get(k, k)) for k in ('ball', 'creature', 'laser', 'brick', 'brick_shifted', 'bat_changing', 'bat_trail', 'bat', 'spare')}
CAPS, TOP, LIFE, SHAPE = S('local.draw.capsule.jump'), S('local.pass.top'), S('local.life.wait'), S('local.bat.shape')
CLEAR, COLS = S('screen.clear'), S('local.clear.colours')
SITES = {a: ('gate', 'creature' if k == 'creature' else k) for k, a in D.items()}
SITES.update({CAPS: ('gate2', 'capsule'), TOP: ('gate', 'top'), LIFE: ('gate', 'life'), SHAPE: ('gate', 'shape'), CLEAR: ('gate', 'clear')})
DRAWS = set(D) | {'capsule'}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
DONE = D['bat'] + 3             # behind the last figure of a pass
PAIR = b'\xFF\x00'              # a mask byte that keeps all, a data byte that adds nothing
CAPG, BATG, BRKG, LASG, CREG, BALG, SPAG = (S('local.gfx.' + n) for n in ('capsules', 'bats', 'bricks', 'lasers', 'creatures', 'ball', 'spare'))
BURST, BUILT = S('local.gfx.burst'), S('local.bat.built')
BPOW, BSTATE = S('local.gfx.power_ball'), S('local.ball.state')
BOSS = S('local.boss.flag')     # 1: a boss round, the face is copied over the balls
FACE = (120, 200, 40, 88)       # not-address: the face's columns and lines on the screen
SHAPES = S('local.bat.pictures')
BALLS = BALG + 36               # not-address: 2 bytes x 9 lines, pairs: its shifts follow
KEPT = 0x1F00                   # not-address: where the build keeps the game's bytes behind the tail, which a loader may overwrite
SPANS = [(LASG, LASG + 240), (CAPG, CAPG + 13 * 44), (BATG, SHAPES), (BRKG, BRKG + 352), (BPOW, BALLS), (CREG, BURST), (SPAG, SPAG + 24)]    # not-address: lengths
MADE = (BALLS, CREG)            # what the game makes of them in play: the ball's and the bat's shifts
EMPTIED = SPANS + [MADE]
RECS = {'creature': S('figure.table'), 'ball': S('local.ball.table'), 'laser': S('local.laser.table'), 'brick': S('local.brick.table')}
FIRST = {'brick': 0, 'laser': 8, 'creature': 20, 'ball': 26, 'capsule': 42, 'spare': 44, 'bat_changing': 54, 'bat_trail': 55, 'bat': 58}
NFIG, FSIZE = 59, 16
LINES, T_LINE, INT_LINE = 311, 228, 248         # not-address: 128K timing: lines a frame, T a line, the interrupt's line
FIELD = (64, 247, 8)            # not-address: the columns every pass draws again, and the first such line
BATLINE = 176                   # not-address: the bat's line
CLIP = 64                       # not-address: the sprite clip window's first column (the asm's CLIP_X0)
WALL = 72                       # not-address: the left wall ends before this column; the game never draws it again
RINGS = {16 * k + 3 for k in range(11)}                        # not-address: the palette entries of the outlines
INK, INSIDE, RING = 1, 2, 3     # the pattern values, the same in every figure; a brick's second kind: 4
CAPSULE_INKS = (INK,) + tuple(range(4, 16))     # a capsule's ink by its kind

FIGURES = ['BAT', 'TRAIL', 'BALL', 'CONE', 'MOLECULE', 'ORBIT', 'SAUCER', 'BOSSBALL', 'LASER', 'BRICK', 'CAPSULE']
# The sprite colours (RRRGGGBB), one fixed colour a figure type: change them here.
WHITE, BRIGHT, BLACK = 0xB6, 0xFF, 0x00
INKS = dict(zip(FIGURES, [WHITE, 0x16, BRIGHT, 0xA2, 0x1C, 0xB4, 0x16, 0xE0, 0xB4, 0x16, 0x14]))
BRICK2 = 0xB4                   # the second kind of sliding brick
CAPSULES = [0x14, 0x1C, 0x16, 0xE0, 0x12, 0xD8, 0xB4, 0x02, 0xA2, 0x82, 0xA0, 0xFF, 0xA0]    # T G C L M D S E B R SD P skull
# (no bright magenta, yellow or cyan where the colour is our choice: M, D and R are darker shades, apart from C, S and B)
OUTLINE = BLACK                 # one colour for every figure's outline
PAINTS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF]   # entries 4-15, for paint
FAMILY = [0] * 4 + [1] * 6 + [2] * 8 + [3] * 8 + [4]                                  # a pose's family
VISIBLE_METHOD = ('at every figure plot of the replay the game\'s own plotter runs to its end on the emptied picture: a cell it changes '
                  'on the build\'s own screen would hold a figure; behind the last figure of every pass the composed picture (screen '
                  'and sprites) is compared with the original\'s screen, and the cells under its figures counted')


def load_profile():
    return enginekit.load_profile(ENGINE)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * RAM:(i + 1) * RAM])


def is_arkanoid_revenge_of_doh(snap):
    try:
        if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
            snap = _View(flat_of(snap))
        return T.accepts(snap)
    except Exception:           # noqa: BLE001 - any other snapshot kind is not this game
        return False


# ---- the pictures ---------------------------------------------------------------------------------------------------

def pairs(get, a, wide, rows):
    """A masked picture of the game: (ink, every pixel its mask clears): the bytes of a line run right, then left."""
    ink, clear = set(), set()
    for y in range(rows):
        for k in range(wide):
            x = wide - 1 - k if y & 1 else k
            mask, data = get(a), get(a + 1)
            a += 2
            for b in range(8):
                if data >> (7 - b) & 1:
                    ink.add((8 * x + b, y))
                if not mask >> (7 - b) & 1:
                    clear.add((8 * x + b, y))
    return ink, clear | ink


def sources(get):
    """The pictures in pattern order: [(figure name, first pattern, sprites (columns, rows), offset of the picture in them, ink value,
    picture address, bytes wide, rows)]. Creature patterns count from 0 by pose, the others from 0 behind them."""
    out = [(FIGURES[3 + FAMILY[p]], ('C', 4 * p), (2, 2), 1, INK, CREG + 456 * p, 3, 19) for p in range(27)]     # not-address: 4 shifts x 114
    out.append(('BALL', ('S', 0), (1, 1), 1, INK, BALG, 2, 9))
    out.append(('LASER', ('S', 1), (1, 1), 0, INK, LASG, 3, 10))
    out += [('BRICK', ('S', 2 + k), (1, 1), 0, (INK, 4)[k], BRKG + 176 * k, 2, 8) for k in (0, 1)]               # not-address
    out += [('CAPSULE', ('S', 4 + k), (1, 1), 1, CAPSULE_INKS[k], CAPG + 44 * k, 2, 11) for k in range(13)]                # not-address
    ends = [get(SHAPES + 2 * k) | get(SHAPES + 2 * k + 1) << 8 for k in range(10)] + [SHAPES]
    for k in range(10):
        n = ends[k + 1] - ends[k]
        out.append(('BAT', ('S', 17 + 3 * k), (3, 1), 1, INK, ends[k], n // 26, 13))
    out.append(('BAT', ('S', 47), (1, 1), 0, INK, SPAG, 2, 6))
    out.append(('BALL', ('S', 48), (1, 1), 1, INK, BPOW, 2, 9))
    return out


class Art:
    """Every picture's pattern values, keyed by its first pattern: val {(x, y)} with (0, 0) the game's own place, ink, and mask:
    every pixel the original clears for it."""

    def __init__(self, get, outline=True):
        self.val, self.ink, self.mask, self.info = {}, {}, {}, {}
        for name, key_, size, off, value, a, wide, rows in sources(get):
            ink, mask = pairs(get, a, wide, rows)
            if name == 'LASER':                         # two bullets 12 apart: one picture, two sprites
                ink, mask = ({q for q in s if q[0] < 10} for s in (ink, mask))
            body, ring = figoutline.trim(ink, mask)
            v = {q: INSIDE for q in body}
            v.update({q: value for q in ink})
            if outline:
                v.update({q: RING for q in ring if q not in v})
            if any(not (0 <= x + off < 16 * size[0] and 0 <= y + off < 16 * size[1]) for x, y in v):
                raise ValueError('%s %s does not fit its sprites' % (name, key_))
            self.val[key_], self.ink[key_], self.mask[key_], self.info[key_] = v, ink, mask, (name, size, off)


def key(k, row, byte):
    return '%s%d:%d,%d' % (k[0], k[1], row, byte)


def check(vals):
    """The check byte of a colour map entry: the made values of its 8 pixels, folded."""
    n = 0
    for v in vals:
        n = (n * 5 + v) & 255
    return n


def patterns(art, k, cmap=None):
    """A picture -> its sprites' patterns, 128 bytes each, 4-bit. cmap: a colour map (docs/COLOURS.md): key SET+first pattern:line,byte
    of the picture as its sprites show it, 8 values (0: as made), 4th item: a mask of pixels painted see-through."""
    name, (cols, rows), off = art.info[k]
    g = [[art.val[k].get((x - off, y - off), 0) for x in range(16 * cols)] for y in range(16 * rows)]
    for y in range(16 * rows) if cmap else ():
        for b in range(2 * cols):
            e = cmap.get(key(k, y, b))
            if not e or e[0] != check(g[y][8 * b:8 * b + 8]):
                continue
            for i in range(8):
                n = int(e[2][i], 16) if isinstance(e[2], str) else e[2][i]
                if len(e) > 3 and e[3] >> (7 - i) & 1:
                    g[y][8 * b + i] = 0
                elif n:
                    g[y][8 * b + i] = n
    return b''.join(bytes(g[16 * r + y][16 * c + x] << 4 | g[16 * r + y][16 * c + x + 1] for y in range(16) for x in range(0, 16, 2))
                    for r in range(rows) for c in range(cols))


def palette(inks=None):
    """The 11 x 16 sprite palette entries: a figure type's ink, the black inside it, the outline, the paint colours; the capsules'
    row holds a colour a kind."""
    out = bytearray()
    for name in FIGURES[:-1]:
        row = [0, (inks or INKS)[name], BLACK, OUTLINE] + PAINTS
        if name == 'BRICK':
            row[4] = BRICK2
        out += bytes(row)
    return bytes(out) + bytes([0, CAPSULES[0], BLACK, OUTLINE] + CAPSULES[1:])


# ---- the pictures at start-up (startpics.py) -----------------------------------------------------------------------

def _layers(ink, mask):
    """How many layers of the mask's edge figoutline.trim() takes off"""
    ink, body, n = set(ink), set(ink) | set(mask), 0
    four = ((-1, 0), (1, 0), (0, -1), (0, 1))
    while body:
        edge = {(x, y) for x, y in body if any((x + dx, y + dy) not in body for dx, dy in four)}
        off = edge - ink
        if len(off) * 2 < len(edge):
            break
        off |= {(x, y) for x, y in body - ink if sum((x + dx, y + dy) in off for dx, dy in four) >= 2}
        body -= off
        n += 1
    return n


def recipe(get, outline):
    """The patterns and the raw pictures as steps the start-up runs on the player's own copy"""
    ink, body, out, off, corner = 1, 2, 4, 8, 16        # not-address: canvas bits
    four = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    r = startpics.Recipe()
    for name, k, (cols, rows_), at, value, a, wide, rows in sources(get):
        r.size(max(8 * wide + 2, 16 * cols + 1), max(rows + 2, 16 * rows_ + 1))

        def read(bit, a, wide=wide, rows=rows, invert=False):
            """Pairs (mask, data), every second line from right to left"""
            r.read(bit, a, wide, 1, byte=2, x=1, y=1, invert=invert,
                   again=[(a + 4 * wide * j, 1, 1 + 2 * j, 0xFF) for j in range(1, (rows + 1) // 2)])
            a += 4 * wide - 2
            r.read(bit, a, wide, 1, byte=-2, x=1, y=2, invert=invert,
                   again=[(a + 4 * wide * j, 1, 2 + 2 * j, 0xFF) for j in range(1, rows // 2)])

        read(ink, a + 1)
        read(body, a, invert=True)
        if name == 'LASER':                             # two bullets 12 apart: one picture, two sprites
            r.keep(11, 1, 8 * wide - 10, rows, 0)       # not-address: the columns from the tenth on
        r.map({ink: ink | body})
        for _layer in range(_layers(*pairs(get, a, wide, rows)) if name != 'LASER' else _layers(
                *({q for q in s if q[0] < 10} for s in pairs(get, a, wide, rows)))):
            r.map({0: out})
            r.near(out, out | ink, off)
            r.beside(off, four, 2, out | ink | off, corner)
            r.map({body | off: out, body | corner: out})
        r.map({out: 0})
        if outline:
            r.near(body, body, off)
        r.map({ink | body: value, body: INSIDE, off: RING})
        r.dest(CBANK if k[0] == 'C' else SBANK, 128 * k[1])     # not-address: bytes of a pattern
        r.cut([(1 - at + 16 * c, 1 - at + 16 * q) for q in range(rows_) for c in range(cols)])
        r.mark()
    n = 0
    for a, b in SPANS:                                  # the pictures as they are, for tools that read a build
        while a < b:
            m = min(b - a, 0x2000 - (n & 0x1FFF))       # not-address: up to the end of a page
            r.copy(a, m, RBANK, n)
            a, n = a + m, n + m
    return r


def empties():
    """EMPTIED for the setup: (page, place in slot 3, pairs of mask $FF and data 0) per 8K page"""
    out = bytearray()
    for a, b in EMPTIED:
        while a < b:
            m = min(b - a, 0x2000 - (a & 0x1FFF))       # not-address: up to the end of a page
            page = (10, 11, 4, 5, 0, 1)[(a >> 13) - 2]  # not-address: the pages of 4000-FFFF
            out += bytes([page]) + (0x6000 + (a & 0x1FFF)).to_bytes(2, 'little') + (m // 2).to_bytes(2, 'little')  # not-address: a place in slot 3
            a += m
    return bytes(out)


# ---- the build ------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Arkanoid - Revenge of Doh: every figure -> hardware sprites (a gate at the plotters\' calls, hook page at slot 5)'

    def __init__(self, prof=None, outline=True, cmap=None, inks=None, steps=False, plain=False):
        """steps: the original's steps (no half steps). plain: no site of the game is changed: only the start-up code that puts back
        what a loader's use of the printer buffer overwrites."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.area = bytes.fromhex(h['area'])
        self.page = bytearray(bytes.fromhex(h['page']))
        self.steps = steps
        self.page[self.at('steps')] = int(steps)
        for kind, n, sprite, each, lay, pal in (('brick', 8, 0, 1, 0, 9), ('laser', 12, 8, 2, 1, 8), ('creature', 6, 32, 4, 2, 3), ('ball', 16, 56, 1, 0, 2),
                                                ('capsule', 2, 72, 1, 0, 10), ('spare', 10, 74, 1, 0, 0), ('bat_changing', 1, 84, 3, 3, 0), ('bat_trail', 3, 87, 3, 3, 1),
                                                ('bat', 1, 96, 3, 3, 0)):
            for i in range(n):
                o = self.at('figs') + FSIZE * (FIRST[kind] + i) + 11
                self.page[o:o + 3] = bytes([sprite + each * i, lay, 16 * pal])
        setup = bytearray(bytes.fromhex(h['setup']))
        o = self.syms['colours'] - SETUP_ORG
        self.palette = palette(inks)
        setup[o:o + len(self.palette)] = self.palette
        self.stub_extra, self.setup_call = bytes(setup), SETUP_ORG
        self.uses_printer_buffer = False
        self.keep_printer_buffer = False
        self.tail_addr, self.max_tail = TAIL, TAIL_END - TAIL
        self.outline, self.cmap, self.plain = outline, cmap, plain
        self.sites, self.extra_banks, self.empty = [], {}, True

    def at(self, sym):
        return self.syms[sym] - HOOKS

    @property
    def hook_page_data(self):
        return bytes(self.page)

    def set_art(self, get):
        self.art = Art(get, self.outline)
        cb, sb = bytearray(RAM), bytearray(RAM)
        for k in self.art.info:
            p = patterns(self.art, k, self.cmap)
            if k[0] == 'C':
                cb[128 * k[1]:128 * k[1] + len(p)] = p                  # not-address: 512 bytes a pose, 16 poses a page
            else:
                sb[128 * k[1]:128 * k[1] + len(p)] = p
        raw = b''.join(bytes(get(a) for a in range(*s)) for s in SPANS)
        self.raw = raw
        sb[KEPT:] = bytes(get(a) for a in range(hwaddr.PRINTER_BUFFER, hwaddr.SYSVARS)) + bytes(RAM - KEPT - 256)      # not-address
        self.extra_banks = {CBANK: bytes(cb), SBANK: bytes(sb), RBANK: raw + bytes(RAM - len(raw))}

    def new_sites(self):
        if self.plain:
            return []
        out = [(AREA, self.area)]
        for a, (sym, kind) in SITES.items():
            out.append((a, bytes([0xC3 if a == CAPS else 0xCD]) + self.syms[sym].to_bytes(2, 'little')))
        return out + ([(a, PAIR * ((b - a) // 2)) for a, b in EMPTIED] if self.empty else [])

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('the patch expects the 128K snapshot with bank 0 at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Revenge of Doh dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        mem = bytes(RAM) + bytes(ram)
        self.set_art(mem.__getitem__)
        self.rawget = mem.__getitem__
        self.sites = [(a, mem[a:a + len(new)], new) for a, new in self.new_sites()]
        # the pictures stay in the file's copy of the game: the start-up makes the patterns from them and then empties them
        later = [a for a, _b in EMPTIED]
        for a, old, new in self.sites:
            if a not in later:
                ram[a - RAM:a - RAM + len(new)] = new
        table = empties() if not self.plain and self.empty else b''
        setup, o = bytearray(self.stub_extra), self.syms['colours'] - SETUP_ORG + len(self.palette)
        setup[o:o + len(table) + 1] = table + b'\xFF'
        self.stub_extra = bytes(setup)
        self.start_pictures = None if rc.entries(self.cmap or {}) else recipe(mem.__getitem__, self.outline)
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte is the snapshot's
    own (the patches included) except the start-up tail's place."""
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        if patch is not None:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h: R[h] * 256 + R[h + 1]
        got = {'BC': w(2), 'DE': w(4), 'HL': w(6), 'AF': w(0), 'IX': w(8), 'IY': w(10), "BC'": w(18), "DE'": w(20), "HL'": w(22),
               "AF'": w(16), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytearray(flat_of(s))
        for a, _old, new in (patch.sites if patch is not None else ()):     # the start-up empties the pictures itself
            if a >= RAM:
                ram[a - SCREEN:a - SCREEN + len(new)] = new
        diffs = [a for a in range(SCREEN, 0x10000) if mem[a] != ram[a - SCREEN] and not TAIL <= a < TAIL_END]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def _convert(z80, path, say, label, patch=None):
    from . import z80tonex as zt
    zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=False)
    bad = boot_check(path, z80, patch)
    say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                   'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p) if os.path.exists(p) else {}


STEPS = 'Original movement steps'       # the NXC menu line
JOY = 'sinclair2'               # row 0xF7FE: 1 and 2 left and right, 5 fire


def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch, toggles)"""
    cmap = colour_map()
    f = lambda tail: os.path.join(out, name + tail + '.nex')
    ok = _convert(z80, f(''), say, 'Plain', Patch(plain=True))
    patch = Patch(cmap=cmap)
    ok = _convert(z80, f('_sprites'), say, 'Sprites', patch) and ok
    toggles = {}
    toggles.update(figoutline.toggle(name + '_no_outline.nex'))
    ok = _convert(z80, f('_no_outline'), say, 'No outline', Patch(outline=False, cmap=cmap)) and ok
    toggles.update(seethrough.toggle(name + '.nex'))            # the original's own drawing: the plain build
    ok = _convert(z80, f('_steps'), say, 'Steps', Patch(cmap=cmap, steps=True)) and ok
    toggles[STEPS] = {'logic': False, 'what': 'the figures move every second frame, as in the original',
                      'default': name + '_steps.nex', 'loading': None, 'colours': {}}
    opt = joystick.parse(JOY)
    with joystick.building(opt):
        ok = _convert(z80, f('_joystick'), say, 'Joystick', Patch(cmap=cmap)) and ok
    bad = joystick.nex_check(f('_joystick'), _pc(z80), opt)
    if bad:
        say('Joystick  : %s' % bad)
    toggles.update(joystick.toggle(name + '_joystick.nex', opt))
    return ok and not bad, patch, toggles


def _pc(z80):
    from . import z80tonex as zt
    return zt.Z80Snapshot(z80).pc


# ---- paint (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/arkanoid_revenge_of_doh_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': RECORD_NAME, 'output': 'sprites', 'colours': COLOURS, 'clear': True, 'figures': FIGURES,
            'roles': dict(banks=(CBANK, SBANK), count=128 + 50, body=INK, inside=INSIDE, outline=RING),     # not-address: patterns
            'note': 'key = C (creatures) or S (the others) and the first pattern:line,byte of the picture; value 1 ink, 2 black inside, 3 '
                    'outline, 4-15 the paint colours (a brick\'s second kind 4; a capsule\'s ink by its kind 1, 4-15); check = the '
                    'made values of the 8 pixels'}
scenery_map = scenerypaint.ula_map


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), by kind and first pattern (creatures in the first bank)."""
    out = {}
    for name, (kind, first), (cols, rows) in (s[:3] for s in sources(nex_peek(nex))):
        at = first + (128 if kind == 'S' else 0)                # not-address: patterns a bank
        out['%s:%s%d' % (name, kind, first)] = (cols, [at + i for i in range(cols * rows)])
    return out


def nex_peek(nex):
    """The game's memory in a .nex of this game; in a sprite build the emptied pictures come from the copy in their own bank."""
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    if RBANK in have and bytes(ram[CREG - RAM:CREG - RAM + 64]) == PAIR * 32:
        n = 0
        for a, b in SPANS:
            ram[a - RAM:b - RAM] = have[RBANK][n:n + b - a]
            n += b - a
    return lambda q: ram[q - RAM] if RAM <= q < 0x10000 else 0


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' pictures."""
    data = b''.join(bytes(peek(a) for a in range(*s)) for s in SPANS)
    return {'schema': 1, 'game': RECORD_NAME, 'engine': ENGINE, 'keys': 'arkdoh-1: SETn:line,byte',
            'inputs': hashlib.md5(data).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import banks, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch()
    if SBANK not in have or bytes(peek(AREA + i) for i in range(len(p.area))) != p.area:
        raise ValueError('not a Revenge of Doh sprite build of this version')
    p.outline = any(b >> 4 == RING or b & 15 == RING for b in have[SBANK][:128])
    p.cmap = cmap
    p.set_art(peek)
    out, changed = splice(nex, {CBANK: p.extra_banks[CBANK], SBANK: p.extra_banks[SBANK]})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


# ---- the model: what must be on the screen ------------------------------------------------------------------------------

class Model:
    """Per figure what the game wants (picture, x, line) and what the sprites show; who was drawn since the last bat."""

    def __init__(self):
        self.want, self.on, self.drawn, self.shape, self.burst = {}, {}, set(), 2, []
        self.face = False

    def put(self, i, pic, x, y, steps):
        old = self.want.get(i) if i in self.on else None
        self.want[i] = (pic, x, y)
        if old and not steps and abs(x - old[1]) <= 16 and abs(y - old[2]) <= 16:
            self.on[i] = (pic, x - (x - old[1] >> 1), y - (y - old[2] >> 1))
        else:
            self.on[i] = (pic, x, y)
        self.drawn.add(i)

    def step(self, kind, R, get, patch):
        st = patch.steps
        self.face = get(BOSS) == 1
        w = lambda a: get(a) | get(a + 1) << 8
        sp, hl = R[12], R[hooklib.H] << 8 | R[hooklib.L]
        line = lambda v: v if v < 192 else v - 256              # above the screen
        if kind == 'ball':
            rec = w(sp + 2)
            self.put(FIRST[kind] + (rec - RECS[kind]) // 6, ('S', 48 if get(BSTATE) & 64 else 0), get(rec + 1), get(rec + 3), st)
        elif kind == 'laser':
            rec = w(sp)
            n = (hl - LASG) // 60                               # not-address: bytes a shift
            _, x, y = self._byte(R)
            self.put(FIRST[kind] + (rec - RECS[kind]) // 6, ('S', 1), x + 2 * n, y, st)
        elif kind in ('brick', 'brick_shifted'):
            rec = R[8] << 8 | R[9]
            self.put((rec - RECS['brick']) // 3, ('S', 2 + (hl >= BRKG + 176)), get(rec + 1) & ~1, get(rec + 2), st)     # not-address
        elif kind == 'creature':
            rec, n = w(sp), (hl - CREG) // 114                  # not-address: bytes a picture
            if n < 108:                                         # not-address: the burst's pictures follow
                self.put(FIRST[kind] + (rec - RECS[kind]) // 10, ('C', 4 * (n // 4)), get(rec + 1) & ~7 | 2 * (n & 3), line(get(rec + 2)), st)
            else:
                self.burst.append((get(rec + 1) & ~7, line(get(rec + 2))))
        elif kind == 'capsule':
            _, x, y = self._byte(R)
            self.put(FIRST[kind] + (w(sp) != S('local.capsule.second')), ('S', 4 + (hl - CAPG) // 44), x, y, st)         # not-address
        elif kind == 'spare':
            _, x, y = self._byte(R)
            if x < 72 + 160:                                    # not-address: ten of them, 16 pixels each
                self.put(FIRST[kind] + (x - 72 >> 4), ('S', 47), x, y, st)
        elif kind in ('bat', 'bat_changing', 'bat_trail'):
            i = FIRST[kind] + (3 - R[18] if kind == 'bat_trail' else 0)
            self.put(i, ('S', 17 + 3 * self.shape), R[hooklib.A], BATLINE, st)
            if kind == 'bat' and w(sp) != S('local.round.bat') + 3:     # (that one is drawn on the standing field)
                self.flush()
        elif kind == 'top':
            self.burst = []
            self.on = {i: self.want[i] for i in self.on}
        elif kind == 'life':
            self.flush()
        elif kind == 'shape':
            self.shape = R[hooklib.A]
        elif kind == 'clear':
            self.on = {}

    @staticmethod
    def _byte(R):
        d, e = R[hooklib.D], R[hooklib.E]
        return None, 8 * (e & 31), (d & 24) << 3 | (e & 224) >> 2 | d & 7

    def flush(self):
        self.on = {i: f for i, f in self.on.items() if i in self.drawn}
        self.drawn = set()


def places(patch, i, f):
    """The pictures a figure is made of: [(first pattern key, x, y)] (a laser is two bullets)."""
    return [f, (f[0], f[1] + 12, f[2])] if FIRST['laser'] <= i < FIRST['creature'] else [f]


def layer(patch, on, face=False):
    """The sprite layer of the figures: {(x, y): palette entry}, later figures in front. face: the boss's face is on the
    screen: a ball goes behind it."""
    out = {}
    for i in sorted(on):
        for k, x0, y0 in places(patch, i, on[i]):
            pal = 16 * (1 if FIRST['bat_trail'] <= i < FIRST['bat'] else FIGURES.index(patch.art.info[k][0]))
            behind = face and FIRST['ball'] <= i < FIRST['capsule']
            for (u, v), n in patch.art.val[k].items():
                q = (x0 + u, y0 + v)
                if behind and FACE[0] <= q[0] < FACE[1] and FACE[2] <= q[1] < FACE[3]:
                    continue
                if 0 <= q[0] < 256 and 0 <= q[1] < 192:
                    out[q] = pal + n
    return out


# ---- machines for one hook event --------------------------------------------------------------------------------------

LIMIT = 400000                 # not-address: instructions of one hooked call


class _O:
    """An overlay over a memory; writes below 0x4000 are dropped, as the ROM does."""

    def __init__(s, get):
        s.get, s.ov = get, {}

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a >= SCREEN:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: its sites over the memory; the hook page in its slot while the hooks have it there."""

    def __init__(s, get, rig):
        _O.__init__(s, get)
        s.rig = rig

    def __getitem__(s, a):
        r = s.rig
        if HOOKS <= a < HOOKS + 0x2000 and r.nm.nr.get(SLOT5, GPAGE) == HPAGE:         # not-address: 8K
            return r.page[a - HOOKS]
        if WIN <= a < WIN + 0x2000 and r.nm.nr.get(SLOT3, 0) >= CPAGE:                 # not-address: 8K
            return r.pats[(r.nm.nr[SLOT3] - CPAGE) * 0x2000 + a - WIN]
        v = s.ov.get(a)
        if v is None:
            v = r.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if HOOKS <= a < HOOKS + 0x2000 and s.rig.nm.nr.get(SLOT5, GPAGE) == HPAGE:     # not-address: 8K
            s.rig.page[a - HOOKS] = v
        else:
            _O.__setitem__(s, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class _Next(hooklib.NextModel):
    """hooklib.NextModel with the first sprite palette, the clip window's four values and the beam: a sprite whose attributes
    change while the beam is on its old or its new lines is a fault."""

    def __init__(self, *a, **k):
        self.pal, self.pal_i, self.clip, self.torn, self.before = {}, 0, [], [], {}
        hooklib.NextModel.__init__(self, *a, t_line=T_LINE, lines=LINES, **k)

    def nextreg(self, reg, v):
        if reg == 0x40:
            self.pal_i = v
        elif reg == 0x41 and self.nr.get(0x43, 0) & 0x70 == 0x20:
            self.pal[self.pal_i] = v
            self.pal_i = (self.pal_i + 1) & 255
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        hooklib.NextModel.nextreg(self, reg, v)

    def _attr(self, n, k, v):
        if k == 0:
            self.before[n] = (list(self.attrs[n]), self.line())
        hooklib.NextModel._attr(self, n, k, v)
        if k == 4 and n in self.before:
            old, l0 = self.before.pop(n)
            new, l1 = self.attrs[n], self.line()
            if old != new and self.frozen is None:
                for a in (old, new):
                    if a[3] & 0x80 and any(a[1] - 33 <= q <= a[1] - 32 + 15 for q in (l0, l1)):
                        self.torn.append((n, l0, l1, a[1] - 32))


def _bind(nm, sim, line=None):
    from .z80n import install
    nm.real = nm.now() if line is None else float(line * T_LINE)
    nm.sim, nm.R, nm.t_last = sim, sim.registers, sim.registers[25]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stops, sp, at=None):
    """Run to a PC in stops with the stack at sp; at = (nth instruction, callback) for the interrupt tests. -> (returned, lowest SP)"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, low = 0, R[12]
    while R[24] not in stops or R[12] != sp:
        if at and n == at[0]:
            at[1](sim)
            at = None
        ops[mem[R[24]]]()
        low = min(low, R[12])
        n += 1
        if n > LIMIT:
            return False, low
    return True, low


class Rig:
    """The patched side of a verify run: the hook page and the Next persist from event to event."""

    def __init__(self, patch, like=None):
        """like: a fresh rig of the same patch: its set-up is copied, not run again."""
        from skoolkit.simulator import Simulator
        from .sk import rw_simulator
        self.patch, self.RW = patch, rw_simulator()
        self.pats = patch.extra_banks[CBANK] + patch.extra_banks[SBANK]
        self.page = bytearray(patch.hook_page_data) + bytearray(0x2000 - len(patch.hook_page_data))     # not-address: 8K
        self.psite = {}
        self.nm = _Next(Simulator(bytearray(65536), {}), speed=0)
        if like is None:
            m = bytearray(65536)
            m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
            top = SETUP_ORG + 0x1000                    # not-address: the hook page at start-up
            m[top:top + len(patch.hook_page_data)] = patch.hook_page_data
            self.run(m.__getitem__, [0] * 12 + [0xFFF0] + [0] * 17, SETUP_ORG, (0,), 0xFFF2)     # not-address: its own stack
        else:
            for k in ('pal', 'pal_i', 'clip', 'nr', 'pattern', 'attrs'):
                setattr(self.nm, k, copy.deepcopy(getattr(like.nm, k)))
            self.page[:] = like.page                    # (the set-up writes the balls' patterns into it)
        self.psite = {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}
        self.model, self.worn, self.own, self.passes = Model(), set(), lookcheck.Own(), spritecheck.Passes()
        self.due, self.pending = None, False

    def run(self, get, regs, pc, stops, sp, speed=None, at=None, line=None):
        from . import simpool
        p = _P(get, self)
        sim = simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim, line)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok, low = _run(sim, stops, sp, at)
        self.last_t = self.nm.now() - t0
        return ok, p, sim, low

    def waiting(self):
        """A figure still waits for the beam."""
        o = self.patch.at('figs')
        return any(self.page[o + FSIZE * i] & 4 for i in range(NFIG))

    def shown(self):
        """The sprite layer the Next shows: {(x, y): palette entry}, the clip window applied, entry 0 see-through."""
        nm, out = self.nm, {}
        if not nm.nr.get(0x15, 0) & 1:
            return out
        x0, x1, y0, y1 = nm.clip if len(nm.clip) == 4 else (0, 255, 0, 191)
        tr = nm.nr.get(0x4B, 0xE3) & 15
        for a in nm.attrs:
            if not a[3] & 0x80:
                continue
            x, y = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
            n = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128
            for k, b in enumerate(nm.pattern[n:n + 128]):
                for c, v in ((0, b >> 4), (1, b & 15)):
                    q = (x + 2 * (k & 7) + c, y + (k >> 3))
                    if v != tr and x0 <= q[0] <= x1 and y0 <= q[1] <= y1:
                        out[q] = (a[2] & 0xF0) + v
        return out


def _orig(get, regs, pc, stops, sp, at=None):
    from skoolkit.simulator import Simulator
    from . import simpool
    o = _O(get)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    t0 = sim.registers[25]
    ok, low = _run(sim, stops, sp, at)
    sim.last_t = sim.registers[25] - t0
    return ok, o, sim, low


def ends(pc, get, R):
    """Where a hooked event ends, with its stack: the called routine's entry, or the place behind the replaced instructions."""
    sp = R[12]
    if pc in (TOP, SHAPE):
        return pc + 3, sp
    if pc == CLEAR:
        return COLS, sp
    return get(pc + 1) | get(pc + 2) << 8, sp if pc == CAPS else (sp - 2) & 0xFFFF


CMP = list(hooklib.CMP)            # every register; R is compared apart


def event(rig, pc, get, R, c, speed=None, at=None, line=None):
    """The original's code and the patched one from the same state (the build's own memory: emptied pictures), compared:
    registers, R, memory, the sprite layer, the beam. -> [faults]"""
    sym, kind = SITES[pc]
    sp = R[12]
    stop, spe = ends(pc, get, R)
    rig.nm.torn, came = [], []
    ok2, p, spm, low = rig.run(get, R, pc, (stop,), spe, speed, at and (at[0], lambda sim: (came.append(1), at[1](sim))), line)
    if at and not came:
        at = None                                       # the hook is shorter than that, or the interrupt is off: none in it
    ok1, o, so, low1 = _orig(get, R, pc, (stop,), spe, at and (0, at[1]))
    if not ok1 or not ok2:
        return ['%s: no return (%s %s)' % (kind, ok1, ok2)]
    fl = ['%s: register %d %02X/%02X' % (kind, i, so.registers[i], spm.registers[i]) for i in CMP if so.registers[i] != spm.registers[i] and not (kind == 'clear' and i == hooklib.F)]     # the colours' LDIR sets F
    if not at and speed is None:
        d = (spm.registers[15] - so.registers[15]) & 127
        if d and kind != 'clear':                       # (the clear's hook ends behind the original's LDIR: R differs by it)
            fl.append('%s: R is off by %d' % (kind, d))
        more = int(rig.last_t - so.last_t)
        c['T ' + kind] += more
        c['worst T ' + kind] = max(c['worst T ' + kind], more)
        c['deepest stack of %s' % kind] = max(c['deepest stack of %s' % kind], low1 - low)
        c[kind + 's'] += 1
    if rig.nm.nr.get(SLOT5, GPAGE) != GPAGE or rig.nm.nr.get(SLOT3, 11) != 11:      # not-address: the game's page
        fl.append('%s: a page of the hooks is left in' % kind)
        rig.nm.nr[SLOT5], rig.nm.nr[SLOT3] = GPAGE, 11
    if rig.nm.nr[7] & 3 != (speed or 0):
        fl.append('%s: the speed is not given back' % kind)
    for a in sorted(set(o.ov) | set(p.ov)):
        if p[a] != o[a] and not 0 < (sp - a) & 0xFFFF <= 96 and a not in rig.psite:   # not-address: the dead stack
            fl.append('%s: memory %04X %02X/%02X' % (kind, a, o[a], p[a]))
            break
    if rig.nm.torn:
        fl.append('%s: a sprite changes under the beam (sprite, lines, its first line) %s' % (kind, rig.nm.torn[:3]))
    if rig.nm.c['upload into a shown pattern!']:
        fl.append('%s: a pattern on the screen is written' % kind)
        rig.nm.c['upload into a shown pattern!'] = 0
    if kind in DRAWS and not at and (kind != 'creature' or (R[hooklib.H] << 8 | R[hooklib.L]) < BURST):
        fl += _leaves(get, pc, R, c)
    on_stage(rig)
    rig.model.step(kind, R, get, rig.patch)
    if kind in ('bat', 'life', 'clear') or kind == 'top' and not rig.waiting():
        fl += _sprites(rig, kind, get, c)
    elif kind == 'top':
        c['passes that begin with a figure under the beam'] += 1
    return fl


def _leaves(get, pc, R, c):
    """The game's own plot of the emptied picture, run to its end: no byte of the screen may change. -> [faults]"""
    sp = R[12]
    back, spe = (get(sp) | get(sp + 1) << 8, (sp + 2) & 0xFFFF) if pc == CAPS else (pc + 3, sp)
    ok, o, _, _ = _orig(get, R, pc, (back,), spe)
    cells = {(a & 31, a >> 11 & 3, a >> 5 & 7) for a, v in o.ov.items() if SCREEN <= a < SCREEN + hwaddr.SCREEN_SIZE and v != get(a)}
    c['visible cells figure'] += len(cells)
    return [] if ok and not cells else ['%s: its plot changes %d cells of the build\'s own screen' % (SITES[pc][1], len(cells))]


def seen(get, want):
    """What of a sprite layer the original would show: left of the field only the dots in cells whose ink is not their paper, and none of the build's
    own outline."""
    def cell(x, y):
        a = get(hwaddr.ATTR + 32 * (y >> 3) + (x >> 3))
        return a & 7 != a >> 3 & 7
    return {q: v for q, v in want.items() if q[0] >= CLIP or v not in RINGS and cell(*q)}


def on_stage(rig):
    """The Next's own sprites, not the model's, for the figures of the finished pass: looked for when the picture is finished and behind every hook
    until none waits for the beam (the hook at the loop's top moves them right after the picture, those under the beam come a hook later)."""
    if rig.due:
        frame, due, there = rig.due
        real = rig.shown()
        there |= {i for i, pal, area in due if i not in there and any(q in real and real[q] & 0xF0 == pal for q in area)}
        if there >= {i for i, _, _ in due} or rig.pending and not rig.waiting():
            rig.passes.add(frame, [i for i, _, _ in due], sorted(there))
            rig.due = None
        rig.pending = True


def _sprites(rig, kind, get, c):
    model, have, fl = layer(rig.patch, rig.model.on, rig.model.face), rig.shown(), []
    want = seen(get, model)
    c['figure pixels hidden left of the field'] += len(model) - len(want)
    c['sprite pixels compared'] += len(want)
    if have != want:
        d = sorted(q for q in set(have) | set(want) if have.get(q) != want.get(q))
        fl.append('%s: %d sprite pixels differ from the model (first %s: %s, model %s; %s)' % (
            kind, len(d), d[0], have.get(d[0]), want.get(d[0]), rig.model.on))
    if any(rig.nm.pal.get(i) != palette()[i] for i in set(have.values())):
        fl.append('%s: a shown colour is not the figure\'s' % kind)
    c['most sprites'] = max(c['most sprites'], sum(1 for a in rig.nm.attrs if a[3] & 0x80))
    return fl


# ---- the two replays -------------------------------------------------------------------------------------------------------

ROWS = [SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)]


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def view_of(mem):
    return b''.join(bytes(mem[a:a + 32]) for a in ROWS)


HIDDEN = EMPTIED + [(SCREEN, SCREEN + hwaddr.SCREEN_SIZE), (AREA, AREA_END), (TAIL, TAIL_END)]


def rest_of(mem, sp):
    """A check of the memory outside the hidden ranges and the dead stack."""
    m = bytearray(mem)
    for a, b in HIDDEN + [(sp - 96, sp)]:       # not-address: bytes
        m[a:b] = bytes(b - a)
    return zlib.crc32(bytes(m[SCREEN:]))


def pixels(view):
    """{(x, y)} of a screen's ink."""
    s = format(int.from_bytes(view, 'big'), '0%db' % (8 * len(view)))
    out, i = set(), s.find('1')
    while i >= 0:
        out.add((i % 256, i // 256))
        i = s.find('1', i + 1)
    return out


def original_run(rzx_path, stop=None):
    """The original's replay: behind the last figure of every pass (memory check, its screen packed)."""
    from . import rzx
    out = []

    def on_pc(pc, sim):
        mem = flat64(sim.memory)
        out.append((rest_of(mem, sim.registers[12]), zlib.compress(view_of(mem), 1)))
    n, err = rzx.trace(rzx_path, {DONE}, on_pc, stop=stop)
    return out, n, err


def verify(patch, rzx_path, stop=None, collect=0, progress=None, original=None, abort=False):
    """The original's replay, then the build's (pictures emptied, the hooks' own places filled) with every hook compared.
    -> (Counter, examples, states)"""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    orig, n0, err0 = original or original_run(rzx_path, stop)
    rig, st = Rig(patch), {'frame': 0, 'look': 0, 'patched': False}
    verify.last = rig
    seen = collections.Counter()

    class Stop(Exception):
        pass

    def fail(k, what):
        c[k + '!'] += 1
        if len(ex[k + '!']) < 5:
            ex[k + '!'].append((st['frame'],) + tuple(what))
        if abort:
            raise Stop

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'])

    def on_pc(pc, sim):
        if not st['patched']:
            st['patched'] = True
            for a, old, new in patch.sites:
                if a not in SITES:
                    for k, v in enumerate(new):
                        sim.memory[a + k] = v
            for a in range(TAIL, TAIL_END):
                sim.memory[a] = 0xA5                    # what the start-up tail leaves: nothing may read it
        mem = flat64(sim.memory)
        R = list(sim.registers)
        if pc in SITES:
            kind = SITES[pc][1]
            seen[kind] += 1
            if collect and len(states[kind]) < collect and (len(states[kind]) < collect // 2 or st['frame'] % 7 == 0):
                states[kind].append((pc, R, bytes(mem), bytes(rig.page), copy.deepcopy(rig.model), copy.deepcopy(rig.nm.attrs),
                                     bytes(rig.nm.pattern)))
            for f in event(rig, pc, mem.__getitem__, R, c, line=(INT_LINE + int(R[25]) // T_LINE) % LINES):
                fail(kind, (f,))
        if pc == DONE:
            i = st['look']
            st['look'] += 1
            if i >= len(orig):
                return
            if rest_of(mem, R[12]) != orig[i][0]:
                fail('memory of the two games differs', (i,))
            for f in look(rig, zlib.decompress(orig[i][1]), mem, c, st['frame']):
                fail('picture', (i, f))
    try:
        n, err = rzx.trace(rzx_path, set(SITES) | {DONE}, on_pc, stop=stop, on_frame_end=on_frame_end)
        for e in (err0, err):
            if e:
                fail('replay desynchronised', (str(e)[:80],))
        if len(orig) != st['look']:
            fail('passes', (len(orig), st['look']))
    except Stop:
        n = st['frame']
    c['frames'], c['passes'] = n, seen['bat']
    for k in {v[1] for v in SITES.values()}:
        c['seen ' + k] = seen[k]
    return c, ex, states


def look(rig, oview, mem, c, frame=0):
    """A finished pass: the original's screen against the build's (mem: the build's memory) with the sprites at the places the game
    wants. -> [faults]"""
    art, want = rig.patch.art, {i: rig.model.want[i] for i in rig.model.on}
    o, b, spr = pixels(oview), pixels(view_of(mem)), layer(rig.patch, want, rig.model.face)
    ink, rim, over = set(), set(), set()
    for q, v in spr.items():
        n, caps = v & 15, v >> 4 == 10
        if n not in (INSIDE, RING) if caps else n in (INK, 4):
            ink.add(q)
    # each figure's own dots against the ORIGINAL's screen: its mask, less what the game draws over it afterwards and less
    # the dots under the outline of such a figure (the build's own pixel, as over the field: the original has none there)
    ringed = {q for q, v in spr.items() if v in RINGS}
    masks = {i: {(x + u, y + v) for k, x, y in places(rig.patch, i, want[i]) for u, v in art.mask[k]
                 if 0 <= x + u < 256 and 0 <= y + v < 192} for i in want}
    later = {(x + u, y + v) for x, y in rig.model.burst for u in range(24) for v in range(19)}     # not-address: a burst's box
    due = []                                          # judged when the next hook has moved the sprites (on_stage)
    for i in sorted(want, reverse=True):
        area = masks[i]
        if rig.model.face and i < FIRST['capsule']:
            area = {q for q in area if not (FACE[0] <= q[0] < FACE[1] and FACE[2] <= q[1] < FACE[3])}
        rig.own.add(frame, art.info[want[i][0]][0], ink & area, o & area, area, covered=later)
        area = {q for q in area if q[0] >= CLIP}                # left of the field the game draws the leaving bat black on black: not seen
        if o & area - later:                            # the original shows some of it: a sprite of its sixteen must stand there
            due.append((i, 16 * (1 if FIRST['bat_trail'] <= i < FIRST['bat'] else FIGURES.index(art.info[want[i][0]][0])), area))
        ring = {(x + u, y + v) for k, x, y in places(rig.patch, i, want[i]) for (u, v), n in art.val[k].items() if n == RING}
        c['figure dots under the outline of a figure in front'] += len((ring & ringed - later) & o & set().union(*(
            masks[j] for j in want if j < i)))
        later |= masks[i] | ring & ringed
    if rig.due:                                       # figures that no hook brought: told
        rig.passes.add(rig.due[0], [i for i, _, _ in rig.due[1]], sorted(rig.due[2]))
    rig.due, rig.pending = (frame, due, set()), False
    on_stage(rig)
    for i in sorted(want):
        for k, x, y in places(rig.patch, i, want[i]):
            here = {(x + u, y + v) for u, v in art.mask[k]}
            over |= {q for q in rim & here if q in ink and spr.get(q) and not (q[0] - x, q[1] - y) in art.val[k]}
            rim |= here
    fl = []

    def bad(q, text):
        if q:
            fl.append('%d %s (first %s, figures %s)' % (len(q), text, min(q, key=lambda t: t[::-1]), want))
    # a creature's burst stays on the ULA: where it stands over a figure the original has it in front, the build the figure
    near = {(x + u, y + v) for x, y in rig.model.burst for u in range(24) for v in range(19)}       # not-address: its box
    c['figure pixels in front of a burst'] += len((ink - o) & near) + len({q for q in o if q in spr and q not in ink} & near)
    ink, spr = {q for q in ink if q not in near or q in o}, {q: v for q, v in spr.items() if q not in near or (q in o) == (q in ink)}
    c['ink pixels the original hides under the wide rim of a figure in front'] += len((ink - o) & over)
    bad(ink - o - over, 'ink pixels of the sprites the original does not show')
    edge = {q for q, v in spr.items() if v in RINGS}
    c['field pixels under an outline'] += len(edge & o)
    bad({q for q in o if q in spr} - ink - edge, 'black pixels of the sprites where the original shows ink')
    rest = {q for q in b ^ o if q not in spr}
    # the frame beside the field is not drawn again: what a figure's rim wipes there stays wiped in the original, and the left wall stays as a bat
    # that becomes two beside it leaves it (it stands three dots inside the wall for a pass)
    rig.worn |= {q for q in rim if not WALL <= q[0] <= FIELD[1] or q[1] < FIELD[2]}
    c['frame pixels the original\'s rims have wiped'] = max(c['frame pixels the original\'s rims have wiped'], len(rest & rig.worn - rim))
    bad(rest - rim - rig.worn, 'pixels beside the figures are not the original\'s')
    cells = lambda s: len({(x >> 3, y >> 3) for x, y in s})
    c['field pixels seen where the original has its wide rim'] += len(rest & rim)
    c['visible cells checked'] += cells(spr)
    c['visible cells original'] += cells(ink & o)
    c['passes with figures'] += bool(spr)
    c['pictures compared'] += 1
    return fl


# ---- unit cases ------------------------------------------------------------------------------------------------------------

def _interrupt(sim):
    """An interrupt, where the hook has them on: the game's handler pages its tune's bank in, which a flat memory cannot show, so a
    stand-in: everything under the stack pointer is overwritten. The handler touches neither slot the hooks map (the survey's
    list of its slots; the emulator runs play with it)."""
    R, mem = sim.registers, sim.memory
    if R[26]:
        for k in range(1, 64):                          # not-address: bytes of stack the handler takes
            mem[(R[12] - k) & 0xFFFF] = 0x5A


def unit_tests(patch, states, neg=None):
    """Captured events at every speed, at every place of the beam and with an interrupt inside; made-up passes: figures of every
    kind anywhere, moved, left out, the screen cleared over them. neg: up to the first fault (a control)."""
    u, fresh = collections.Counter(), Rig(patch)

    class Caught(Exception):
        pass

    def rig_of(st):
        pc, R, m0, page, model, attrs, pats = st
        rig = Rig(patch, fresh)
        a, b = patch.at('figs'), patch.at('figs') + FSIZE * NFIG
        rig.page[a:b] = page[a:b]
        for s, n in (('v_shape', 1), ('holds', 27), ('posed', 20)):
            rig.page[patch.at(s):patch.at(s) + n] = page[patch.at(s):patch.at(s) + n]
        rig.model = copy.deepcopy(model)
        rig.nm.attrs[:], rig.nm.pattern[:76 * 128] = copy.deepcopy(attrs), pats[:76 * 128]      # not-address: the creatures' patterns
        rig.nm._shown = None
        return rig

    def note(label, fl):
        u['%s %s' % (label, 'ok' if not fl else 'FAIL!')] += 1
        for f in fl[:1]:
            u['detail: %s: %s' % (label, f)] += 1
        if fl and neg:
            raise Caught

    def go(label, st, **k):
        rig = rig_of(st)
        note(label, event(rig, st[0], st[2].__getitem__, st[1], collections.Counter(), **k))

    def captured():
        for kind, lst in sorted(states.items()):
            for st in lst[:3]:
                for speed in hooklib.CLOCKS:
                    go('%s, speed %d' % (kind, speed), st, speed=speed, line=INT_LINE)
            for line in range(0, LINES, 23):
                go('%s, every beam place' % kind, lst[-1], line=line)
            for nth in (3, 40, 200):
                go('interrupt in %s' % kind, lst[0], at=(nth, _interrupt))

    def passes(k, line, skip=()):
        """Every kind of figure at made-up places, two passes on, then the bat: from the captured calls, moved."""
        rig, fl, c = None, [], collections.Counter()
        order = [n for n in ('brick', 'brick_shifted', 'laser', 'creature', 'ball', 'capsule', 'spare', 'bat_changing', 'bat_trail', 'bat') if states.get(n)]
        for turn in range(3):
            for n in order:
                st = states[n][(k + turn) % len(states[n])]
                rig = rig or rig_of(st)
                if n == ('brick', 'brick_shifted')[(k + turn) % 2] and states.get('brick') and states.get('brick_shifted'):
                    continue                            # one record may hold both: one of them a pass
                if turn == 2 and n in skip:
                    continue                            # not drawn: off at the bat
                R = list(st[1])
                if n in ('laser', 'capsule'):
                    a = R[hooklib.D] << 8 | R[hooklib.E]
                    a = SCREEN | (a + 0x20 * (k + turn)) & 0x17FF       # not-address: rows down
                    R[hooklib.D], R[hooklib.E] = a >> 8, a & 255
                elif n.startswith('bat'):
                    R[hooklib.A] = (R[hooklib.A] + 5 * turn + 7 * k) % 200
                fl += event(rig, st[0], st[2].__getitem__, R, c, line=(line + 40 * turn) % LINES)
            for st in states.get('top', ())[:1]:
                fl += event(rig, TOP, st[2].__getitem__, st[1], c, line=INT_LINE)
        return rig, fl, c

    def made_up():
        for k in range(6):
            for line in (INT_LINE, 280, 10, 90, 150):
                rig, fl, c = passes(k, line)
                note('three passes, every kind', fl)
        for skip in (('ball',), ('creature',), ('laser', 'capsule'), ('bat_trail', 'spare'), ('bat_changing', 'ball', 'creature')):
            rig, fl, c = passes(1, 30, skip)
            note('not drawn: off', fl)
        for kind in ('clear', 'life'):
            for k in range(4):
                rig, fl, c = passes(k, 200)
                st = (states.get(kind) or [None])[0]
                R = list((st or states['bat'][0])[1])
                m = (st or states['bat'][0])[2]
                note('%s with figures' % kind, fl + event(rig, CLEAR if kind == 'clear' else LIFE, m.__getitem__, R, c, line=70 * k))
    def at_the_face():
        """A boss round made up: a ball placed round every edge of the face, the bat behind it, two passes."""
        for k, (x, y) in enumerate(((114, 60), (116, 36), (150, 40), (196, 60), (192, 84), (120, 84), (150, 60), (60, 120))):    # not-address: places
            rig, c, fl = None, collections.Counter(), []
            for turn in range(3):
                for n in ('ball', 'bat'):
                    st = states[n][0]
                    rig = rig or rig_of(st)
                    m = bytearray(st[2])
                    m[BOSS] = 1
                    R = list(st[1])
                    if n == 'ball':
                        rec = m[R[12] + 2] | m[R[12] + 3] << 8
                        px = x + 2 * turn
                        m[rec + 1], m[rec + 3] = px, y
                        a = SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | px >> 3
                        R[hooklib.D], R[hooklib.E] = a >> 8, a & 255
                        h = BALLS + 36 * (px & 7)                       # not-address: bytes a shift
                        R[hooklib.H], R[hooklib.L] = h >> 8, h & 255
                    fl += event(rig, st[0], m.__getitem__, R, c, line=(k * 37 + 100 * turn) % LINES)
            note('a ball at the face of a boss round', fl)

    def by_the_gate():
        """The bat leaving by the side gate at a round's end, made up: from the field's edge into the panel."""
        for x in (71, 56, 48, 35):                              # not-address: places
            st, c, fl = states['bat'][0], collections.Counter(), []
            rig, m, R = rig_of(st), bytearray(st[2]), list(st[1])
            m[hwaddr.ATTR + 32 * 22:hwaddr.ATTR + 32 * 24] = (bytes(8) + bytes([0x47]) * 24) * 2   # not-address: black on black left of 64
            R[hooklib.A] = x
            for turn in range(2):
                fl += event(rig, st[0], m.__getitem__, R, c, line=INT_LINE)
            note('the bat by the side gate', fl)

    try:
        if states.get('bat'):
            by_the_gate()
        if states.get('ball') and states.get('bat'):
            at_the_face()
        if states.get('bat'):
            made_up()
        captured()
    except Caught:
        pass
    return u


NEGATIVES = ('sprites never shown', 'figures not taken off', 'the beam not looked at', 'half steps left out', 'creature pictures not loaded',
             'outline missing', 'wrong figure colour', 'graphics left in the game', 'speed left up',
             'the boss\'s face not looked at', 'an outline over a figure\'s own dot', 'the clip window left out')


def _broken(patch, what):
    q = copy.copy(patch)
    q.page, setup = bytearray(patch.page), bytearray(patch.stub_extra)
    at = patch.at
    if what == 'the clip window left out':               # NEXTREG 0x19,0: the window from column 0
        setup[patch.syms['neg_clip'] - SETUP_ORG + 3] = 0
    elif what == 'sprites never shown':
        q.page[at('neg_put') + 3] = 0
    elif what == 'the boss\'s face not looked at':               # RET
        q.page[at('neg_face')] = 0xC9
    elif what == 'figures not taken off':
        q.page[at('neg_off') + 3] = 1
    elif what == 'the beam not looked at':                      # XOR A / RET
        q.page[at('neg_beam'):at('neg_beam') + 2] = b'\xAF\xC9'
    elif what == 'half steps left out':
        q.page[at('steps')] = 1
    elif what == 'creature pictures not loaded':
        q.page[at('neg_family'):at('neg_family') + 3] = bytes(3)
    elif what == 'speed left up':                       # NEXTREG 7,A
        i = bytes(q.page).index(b'\xED\x92\x07', at('neg_family') - 0x200)      # not-address: the last exit before it
        while i >= 0:
            q.page[i:i + 3] = bytes(3)
            i = bytes(q.page).find(b'\xED\x92\x07')
    elif what == 'wrong figure colour':
        for i in range(1, 176, 16):
            setup[patch.syms['colours'] - SETUP_ORG + i] ^= 0x02
    elif what == 'outline missing':
        bare = Art(lambda a: patch.rawget(a), False)
        sb, cb = bytearray(patch.extra_banks[SBANK]), bytearray(patch.extra_banks[CBANK])
        for k in bare.info:
            p = patterns(bare, k)
            if k[0] == 'S':
                sb[128 * k[1]:128 * k[1] + len(p)] = p
        q.extra_banks = {**patch.extra_banks, SBANK: bytes(sb), CBANK: bytes(cb)}
    elif what == 'an outline over a figure\'s own dot':          # the ball's first ink pixel painted as outline
        q.art = copy.copy(patch.art)
        k = ('S', 0)
        dot = min(patch.art.ink[k])
        q.art.val = {**patch.art.val, k: {**patch.art.val[k], dot: RING}}
        p, sb = patterns(q.art, k), bytearray(patch.extra_banks[SBANK])
        sb[128 * k[1]:128 * k[1] + len(p)] = p
        q.extra_banks = {**patch.extra_banks, SBANK: bytes(sb)}
    q.stub_extra = bytes(setup)
    q.sites = [s for s in patch.sites if what != 'graphics left in the game' or s[0] not in [a for a, b in EMPTIED]]
    return q


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---- auto --------------------------------------------------------------------------------------------------------------------

SHORTEST = 4500                      # not-address: frames; the recording's titles last about 2,000, a shorter run compares no figure
ALWAYS = ('bat', 'top', 'ball')     # what every window that reaches play holds; the rest is counted and unit tested


def _verify_rec(patch, r, quick, say, first):
    orig = original_run(r, quick)
    c, ex, states = verify(patch, r, stop=quick, collect=6, original=orig)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    own = verify.last.own
    say('Look      : %s' % lookcheck.own(runchecks.RUN, own, source='screen'))
    if own.wrong or not own.figures:
        fails['a figure is not drawn as the original draws it'] = 1
    say('Shown     : %s' % spritecheck.report(runchecks.RUN, verify.last.passes))
    if verify.last.passes.without or not verify.last.passes.figures:
        fails['figures without a sprite'] = verify.last.passes.without
    for k in ALWAYS:
        if not c['seen ' + k]:
            fails['no %s event in the window' % k] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        vc = visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'], c['visible cells original'])
        if vc.get('status') == 'fail':
            fails['visible colour cells'] = 1
        clean, outcome, short = not fails, {}, min(quick or 3600, 3600)         # not-address: frames of a control's run
        orig3 = original_run(r, short)
        for name, q in negative_patches(patch):
            caught = any(k.endswith('FAIL!') for k in unit_tests(q, states, True))
            if not caught:
                caught = any(k.endswith('!') for k in verify(q, r, stop=short, original=orig3, abort=True)[0])
                caught = caught or bool(verify.last.own.wrong)       # the figures against the original's own dots
            outcome[name] = caught
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (len(outcome) - len(missed), len(outcome), '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %d cases ok, %d fail (%d with an interrupt inside the hooks)' % (
        sum(v for k, v in u.items() if k.endswith(' ok')), sum(v for k, v in u.items() if k.endswith('FAIL!')),
        sum(v for k, v in u.items() if k.startswith('interrupt') and k.endswith(' ok'))))
    for k in sorted(u):
        if k.startswith('detail'):
            say('            %s' % k)
    kinds = sorted({v[1] for v in SITES.values()})
    say('Verify    : %s  %d frames, %d passes: %s -> %s' % (os.path.basename(r), c['frames'], c['passes'], ', '.join(
        '%d %s' % (c['seen ' + k], k) for k in kinds), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Visible   : %d cells checked, %d hold a figure colour in the build, %d in the original' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original']))
    for k in ('passes with figures', 'pictures compared', 'sprite pixels compared', 'most sprites', 'field pixels seen where the original has its wide rim',
              'ink pixels the original hides under the wide rim of a figure in front', 'figure pixels in front of a burst', 'passes that begin with a figure under the beam',
              'figure pixels hidden left of the field'):
        say('            %s: %d' % (k, c[k]))
    for k in kinds:
        if c[k + 's']:
            say('Pace      : %s: %.3f calls a frame, %d T more a call (mean), %d (worst), %d bytes of stack more' % (
                k, c[k + 's'] / max(1, c['frames']), c['T ' + k] / c[k + 's'], c['worst T ' + k], c['deepest stack of ' + k]))
    for k, v in ex.items():
        say('            %s %s' % (k, str(v)[:700]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the figures as sprites from the plotters\' own arguments; field, panel, bricks, boss and bursts stay on the ULA)' % ENGINE)
    ok, patch, toggles = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, quick, say, i == 0) and ok
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
