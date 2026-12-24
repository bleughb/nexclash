"""Hop 'n' Chop (Redwood Designs, 1995, 48K) - engine 'hop_n_chop': the player, the five kinds of enemies and the flying
objects as hardware sprites. Facts and design: games/hop_n_chop.md; hooks: asm/hop_n_chop_hooks.asm; the game's places:
docs/sites/hop_n_chop.json (no address stands here).

One drawer puts every figure (24 x 24, ink and mask) into a clean copy of the room and writes the box to the screen. In the
build its store goes into the ROM (one byte changed, the same time): the screen keeps the clean room, and four 4-bit sprites
show the figure. The objects are
characters printed by the ROM on black cells: the ROM prints a space that changes nothing, a sprite shows the character.
Patterns are made here from the game's pictures: 32 of the 34 are 16 pairs that mirror each other, so 18 x 4 patterns do; ink in
one fixed colour a figure type, black inside the body, a black outline of one pixel in place of the mask's wider surround.

verify() runs two whole games in step (Duo): the original on the recording, and the build with its real hooks on a model of the
Next, fed with the original's port reads and interrupts. Every register and all memory are compared at each hook, each figure
and object with the original's own pixels after it is drawn, and the whole screen each round.
"""
import array
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, joystick, recolour as rc, runchecks, scenerypaint, sitetable, tailplace
from . import visiblecheck

NAME = 'hop_n_chop'
T = sitetable.load(NAME)
S = T.site
PLOT, BODY, PLOT_END = S('plotter.entry'), S('local.plotter.body'), S('plotter.exit') + 3      # not-address: its RET
PRINT, NEW, OFF, HIT, CAUGHT = (S('local.object.' + n) for n in ('print', 'new', 'end', 'hit', 'caught'))
CLEAR, RESTORE, BUBBLE, TEXT = S('local.room.clear'), S('local.room.copy'), S('local.bubble.start'), S('local.text.line')
STORE = S('plotter.write')
BUBBLE_END, LOST, ROUND = S('local.bubble.end'), S('local.life.lost'), S('main.loop')
ENEMY_BACK = S('local.enemy.back')
PICTURE, NONE = S('local.sys.picture'), S('local.none.picture')
PLACE_X, PLACE_Y = S('local.place.x'), S('local.place.y')
ENEMY, OBJECT, INK = S('local.enemy.number'), S('local.object.number'), S('local.object.ink')
OBJECTS, PLACE = S('local.object.table'), S('local.sys.place')
BUB_ROW, BUB_COL = S('local.bubble.row'), S('local.bubble.column')
ROOM_COPY, COLOUR_COPY = S('local.clean.room'), S('local.clean.colours')
GFX, FONT = S('gfx.table'), S('local.gfx.font')
SCREEN, ATTR = hwaddr.SCREEN, hwaddr.ATTR
SCREEN_END = ATTR + hwaddr.ATTR_SIZE
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
PAGE = 0x2000                                        # not-address: size of an 8K page
ALT_PAGE, HOOK_PAGE, PAT_PAGE = 24, 25, 26           # not-address: Next pages: alt ROM image, hooks, patterns (26-27)
SLOT3, SLOT4 = 0x6000, 0x8000                        # not-address: memory slots
SIDE = 24                                            # not-address: a picture's width and height
CHARS = (60, 61, 62, 63, 64, 112, 113, 114, 115)     # blades (2), star, spark, dropped fruit; what the player throws, worlds 1-4
CHAR_NAMES = ('blade', 'blade2', 'star', 'spark', 'fruit', 'apple', 'snowball', 'throw3', 'throw4')
KINDS = ('player', 'snake', 'penguin', 'monkey', 'bee', 'bird')       # = palette offsets 0-5
#   (first pattern / 4) -> the picture's address less the table's; the second number: its mirror image, None for the bird
PAIRS = tuple((k, GFX + a, None if b is None else GFX + b) for k, a, b in (
    (1, 0x000, 0x120), (1, 0x090, 0x1B0), (2, 0x300, 0x420), (2, 0x390, 0x4B0), (3, 0x240, 0x840), (3, 0x540, 0xB40),      # not-address: offsets in the table
    (4, 0x600, 0x720), (4, 0x690, 0x7B0), (5, 0xE40, None), (5, 0x1140, None), (0, 0x900, 0xA20), (0, 0x990, 0xAB0),       # not-address: offsets in the table
    (0, 0xC00, 0xD20), (0, 0xC90, 0xDB0), (0, 0xF00, 0x1020), (0, 0xF90, 0x10B0), (0, 0x1200, 0x1290), (0, 0x1320, 0x13B0)))   # not-address: offsets in the table
GFX_MD5 = '2a4321c7f1fef2d5a3c3f68d1b0ba104'         # graphics(): the 18 pictures and nine characters
FIG_X, FIG_XM, FIG_Y = 31, 25, 31                    # sprite place less the figure's (plain, mirrored; line)
OBJ_SPRITE, NOBJ = 16, 12
ROOM_LINES = 128                                     # not-address: the clean copy's lines; the sprites are clipped to them
COLOUR = {'player': 0xB6, 'snake': 0x1C, 'penguin': 0xFF, 'monkey': 0xE7, 'bee': 0xFC, 'bird': 0x1F}      # RRRGGGBB, the asm's palette
INKS = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: the objects': the bright Spectrum colours
CMP = hooklib.CMP_R                                  # every register, R too
DEAD = 96                                            # not-address: dead stack below SP at the compare points
JOY = 'keys:right=P,left=O,up=A,down=Q,fire=SPACE'
VIS_METHOD = ('after every figure and object drawn: the attribute bytes of its cells on the build\'s screen against the clean '
              'room\'s; each round every attribute byte outside the figures')
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True,
                note='Key picture:row, three nibble bytes a row: pictures 0-1 snake, 2-3 penguin, 4-5 monkey, 6-7 bee, 8-9 bird, '
                     '10-17 player; 18-26 the characters: blade, blade, star, spark, fruit, apple, snowball, and the throws of '
                     'worlds 3 and 4 (rows 0-7, one byte). Mirrored pictures share the painting. Nibbles index the 16 colours.')
scenery_map = scenerypaint.ula_map


def is_hop_n_chop(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------------------------

def _raw(peek, a):
    """A picture of the game -> (24 ink rows, 24 mask rows) of 24 bits, the highest the left pixel."""
    row = lambda b, y: sum(peek(b + (y >> 3) * 24 + c * 8 + (y & 7)) << 16 - 8 * c for c in range(3))
    return tuple(row(a, y) for y in range(SIDE)), tuple(row(a + 72, y) for y in range(SIDE))


def _flip(rows, w=SIDE):
    return tuple(int(('{:0%db}' % w).format(v)[::-1], 2) for v in rows)


def graphics(peek):
    """[(ink rows, mask rows)] of the 18 pictures, then the nine characters' 8 rows. Refuses a pair that is no mirror image."""
    out = []
    for _k, a, b in PAIRS:
        p = _raw(peek, a)
        if b is not None and _raw(peek, b) != (_flip(p[0]), _flip(p[1])):
            raise ValueError('picture %04X is not the mirror image of %04X' % (b, a))
        out.append(p)
    return out + [bytes(peek(FONT + 8 * c + y) for y in range(8)) for c in CHARS]


def _digest(pics):
    return hashlib.md5(repr([tuple(map(tuple, p)) if isinstance(p, tuple) else tuple(p) for p in pics]).encode()).hexdigest()


def _set(rows, w):
    return {(x, y) for y, v in enumerate(rows) for x in range(w) if v >> (w - 1 - x) & 1}


PENGUIN_STEP = 2                     # its black back has a 2-pixel opening at the foot: the mask less its surround instead


def body_of(ink, mask, size=SIDE):
    """The body: what the game's mask covers, less all that a 2 x 2 square can reach from outside without crossing ink (its
    surround, the gaps between feet, under an arm). The figures' own dark areas have breaks of one pixel in their lines at
    most, so the square never gets in there."""
    free = lambda x, y: not {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)} & ink
    seen, todo = set(), [(-2, -2)]
    while todo:
        x, y = todo.pop()
        if (x, y) in seen or not (-2 <= x <= size and -2 <= y <= size) or not free(x, y):
            continue
        seen.add((x, y))
        todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    open_ = {(x + i, y + j) for x, y in seen for i in (0, 1) for j in (0, 1)}
    return ink | (set(mask) - open_)


def art(pics, outline=True):
    """[(ink pixels, black pixels)]: the body (body_of), black where it is not ink; the outline is 1 pixel, up / down / left /
    right."""
    out = []
    for i, p in enumerate(pics):
        if isinstance(p, tuple):
            ink, mask = _set(p[0], SIDE), _set(p[1], SIDE)
            body = figoutline.trim(ink, mask)[0] if i == PENGUIN_STEP else body_of(ink, mask)
            ring = figoutline.outline(body)
        else:
            ink = body = _set(p, 8)
            ring = figoutline.outline(body)
        out.append((ink, (set(body) - ink) | (ring if outline else set())))
    return out


def pattern_data(pics, outline=True, cmap=None):
    """Two pages: 72 patterns of the pictures (2 x 2 a picture, the figure from column 1, line 1), nine of the characters (from
    column 4, line 4). 1 = the figure's colour, 2 = black."""
    ent, out = rc.entries(cmap or {}), bytearray()
    for i, (ink, black) in enumerate(art(pics, outline)):
        big = i < len(PAIRS)
        off, size = (1, 32) if big else (4, 16)
        val = {(x + off, y + off): 2 for x, y in black}
        for x, y in ink:
            v, e = 1, ent.get('%d:%d%s' % (i, y, ':%d' % (x >> 3) if big else ''))
            have = (pics[i][0][y] >> 16 - 8 * (x >> 3) & 255) if big else pics[i][y]
            if e and e[0] == have:
                v = e[2][x & 7] or 1
                if len(e) > 3 and e[3] & (0x80 >> (x & 7)):
                    v = 0
            val[(x + off, y + off)] = v
        for ty in range(0, size, 16):
            for tx in range(0, size, 16):
                for y in range(ty, ty + 16):
                    for x in range(tx, tx + 16, 2):
                        out.append(val.get((x, y), 0) << 4 | val.get((x + 1, y), 0))
    return bytes(out).ljust(2 * PAGE, b'\0')


def figure_table():
    """The hooks' table: address of each picture, its first pattern, palette offset << 4 | 8 when mirrored."""
    t = [(a, 4 * i, k << 4) for i, (k, a, _b) in enumerate(PAIRS)]
    t += [(b, 4 * i, k << 4 | 8) for i, (k, _a, b) in enumerate(PAIRS) if b is not None]
    t.sort(key=lambda e: (e[2] >> 4, e[0]))                  # the player's first: the most drawn
    return b''.join(a.to_bytes(2, 'little') + bytes((p, f)) for a, p, f in t)


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Hop \'n\' Chop figures and objects -> hardware sprites (alt ROM stubs, one hook page)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, outline=True, cmap=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.outline = outline
        self.cmap = cmap if cmap is not None else _load_map(rc.build_colours_path(COLOURS))
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (ROM_ORG, self.regblock + 20)
        page = bytearray(rom48()[PAGE:hwaddr.BANK_SIZE])
        if any(b != 0xFF for b in page[ROM_ORG - PAGE:self.regblock + 20 - PAGE]):
            raise ValueError('the alt ROM hook range is not free ($FF) in the 48K ROM')
        page[ROM_ORG - PAGE:self.regblock - PAGE] = self.rom_code
        self.page = bytes(page)
        code = bytearray(bytes.fromhex(h['page']))
        tab = figure_table()
        at = self.syms['ftab'] - SLOT3
        if len(code) != at + len(tab):
            raise ValueError('the figure table does not end the hook page\'s code')
        code[at:] = tab
        self.hook_page = bytes(code).ljust(PAGE, b'\0')
        for name, sym in (('local.object.caught', 'K_CAUGHT'), ('local.room.clear', 'K_CLEAR')):
            if T.expected(name)[1:3] != self.syms[sym].to_bytes(2, 'little'):
                raise ValueError('%s: the operand is not the hooks\'' % name)
        to = lambda op, e: bytes((op,)) + self.syms[e].to_bytes(2, 'little')
        self.sites = [(a, T.expected(n)[:3], to(op, e)) for a, n, op, e in (
            (PLOT, 'plotter.entry', 0xC3, 'e_fig'), (PRINT, 'local.object.print', 0xCD, 'e_obj'),
            (NEW, 'local.object.new', 0xCD, 'e_obj'), (OFF, 'local.object.end', 0xCD, 'e_off'),
            (HIT, 'local.object.hit', 0xC3, 'e_hit'), (CAUGHT, 'local.object.caught', 0xCD, 'e_caught'),
            (CLEAR, 'local.room.clear', 0xCD, 'e_clear'), (RESTORE, 'local.room.copy', 0xC3, 'e_restore'),
            (BUBBLE, 'local.bubble.start', 0xCD, 'e_bub'), (TEXT, 'local.text.line', 0xCD, 'e_text'))]
        self.sites.append((STORE, T.expected('plotter.write')[:1], b'\x02'))                # LD (BC),A: into the ROM, no write
        self.extra_banks = {}

    def patterns(self, pics):
        return pattern_data(pics, self.outline, self.cmap)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Hop \'n\' Chop patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Hop \'n\' Chop dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        pics = _checked(View.memory.__getitem__)
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.hook_page, PAT_PAGE // 2: self.patterns(pics)}


def _checked(peek):
    pics = graphics(peek)
    if _digest(pics) != GFX_MD5:
        raise ValueError('the figures\' pictures are not the expected ones: %s' % _digest(pics))
    return pics


def _load_map(path):
    from . import coloursheet as cs
    return cs.load(path) if os.path.exists(path) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which graphics they belong to."""
    return dict(schema=1, game=NAME, engine=NAME, keys='picture:row:byte v1', geometry=None, inputs={'graphics': _digest(graphics(peek))})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the patterns change (the game keeps its own pictures)."""
    banks = rc.banks(nex)
    k, p = PAT_PAGE // 2, Patch(cmap={})
    at = ROM_ORG - PAGE
    if k not in banks or banks.get(ALT_PAGE // 2, b'')[at:at + len(p.rom_code)] != p.rom_code:
        raise ValueError('not a Hop \'n\' Chop sprite build')
    pics = _checked(rc.nex_peek(nex))
    ring = lambda d: sum((b & 15 == 2) + (b >> 4 == 2) for b in d)
    outline = ring(banks[k]) == ring(pattern_data(pics, True))
    out, changed = rc.splice(nex, {k: pattern_data(pics, outline, cmap)})
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# The two machines
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it: pages in slots 3 and 4 as swaps, sprites, the video line."""

    def __init__(self, sim, pages, **kw):
        self.pages, self.at, self.pal = pages, {SLOT3: None, SLOT4: None}, {}
        self.game, self.torn, self.clip = {}, 0, [0, 255, 0, 191]
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        lo = {0x53: SLOT3, 0x54: SLOT4}.get(reg)
        if lo is not None:
            home = {SLOT3: 11, SLOT4: 4}[lo]         # not-address: the game's own pages
            old = self.at[lo]
            if old is None:
                self.game[lo] = bytes(m[lo:lo + PAGE])
            else:
                self.pages[old] = bytes(m[lo:lo + PAGE])
            if v == home:
                m[lo:lo + PAGE] = self.game[lo]
                self.at[lo] = None
            else:
                m[lo:lo + PAGE] = self.pages[v]
                self.at[lo] = v
        elif reg == 0x19:
            self.clip = (self.clip + [v])[-4:]               # the build writes all four, from index 0
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        hooklib.NextModel.nextreg(self, reg, v)

    def _attr(self, n, k, v):
        """A sprite on show that changes while the beam is on its lines (or on those it gets) is torn for a frame."""
        a, line = self.attrs[n], self.line()
        old = list(a)
        hooklib.NextModel._attr(self, n, k, v)
        if a != old:
            self.torn += self._under(old, line) or self._under(a, line)

    def _under(self, s, line):
        """True when sprite s shows a pixel on this line or the next one (the sprite unit works a line ahead)."""
        r = line - (s[1] - 32)
        if not s[3] & 0x80 or not -1 <= r < 16:
            return False
        base = (s[3] & 63) * 256 + (128 if s[4] & 0x40 else 0)
        return any(self.pattern[base + 8 * max(r, 0):base + 8 * min(r + 2, 16)])

    def write_port(self, regs, port, value, *x):
        if port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprite(self, n):
        """{(x, y): (palette offset, value)} of hardware sprite n on the 256 x 192 screen."""
        a = self.attrs[n]
        out = {}
        if not a[3] & 0x80:
            return out
        if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 6 or a[4] & 0x3F:
            raise ValueError('not a plain 4-bit sprite: %s' % a)
        x0, y0, base = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        for y in range(16):
            row = self.pattern[base + 8 * y:base + 8 * y + 8]
            if any(row):
                for x in range(16):
                    v = row[x >> 1] & 15 if x & 1 else row[x >> 1] >> 4
                    px = x0 + (15 - x if a[2] & 8 else x)
                    if v and self.clip[0] <= px <= self.clip[1] and self.clip[2] <= y0 + y <= self.clip[3]:
                        out[(px, y0 + y)] = (a[2] >> 4, v)
        return out

    def figure(self, k):
        out = {}
        for n in range(4 * k, 4 * k + 4):
            out.update(self.sprite(n))
        return out


class Stop(Exception):
    pass


class Tape:
    """Port reads of one game: from a queue (a recording's frame, the other game's reads) or from keys held."""

    def __init__(self, log=None):
        self.queue, self.log, self.held, self.short = collections.deque(), log, None, 0

    def read_port(self, regs, port):
        if self.held is not None:
            v = 0xFF
            if port & 1 == 0:
                from .simrun import ROWS
                for hi, keys in ROWS.items():
                    if (port >> 8) & (hi ^ 0xFF) == 0:
                        for i, k in enumerate(keys):
                            if k in self.held:
                                v &= ~(1 << i)
        elif self.queue:
            v = self.queue.popleft()
        else:
            self.short += 1
            v = 0xFF
        if self.log is not None:
            self.log.append(v)
        return v

    def write_port(self, *a):
        pass


# a hook's section: from its site to where the original's displaced instructions are done
EXITS = {PLOT: BODY, PRINT: PRINT + 3, NEW: NEW + 3, OFF: OFF + 3, HIT: LOST, CAUGHT: CAUGHT + 3, CLEAR: CLEAR + 3,
         RESTORE: RESTORE + 5, BUBBLE: BUBBLE + 3, TEXT: TEXT + 3}
SECTION = {PLOT: 'figures', PRINT: 'objects moved', NEW: 'objects started', OFF: 'objects ended', HIT: 'objects that hit',
           CAUGHT: 'stars caught', CLEAR: 'rooms cleared', RESTORE: 'rooms put back', BUBBLE: 'bubbles', TEXT: 'lines of big text'}
FLASH, FLASH_END = S('attr.writer'), S('local.flash.end') + 3        # not-address: its RET
#   unpatched, but it counts the cells of one colour: the original's objects have black cells there, so its path is longer
EXITS[FLASH] = FLASH_END
SECTION[FLASH] = 'flashes of the sky'
LOOKS = (PLOT_END, BUBBLE_END, ROUND)                # unpatched places where the pictures are compared
MARKS = frozenset(EXITS) | frozenset(LOOKS)
PC, SP, TS, IFF, HL = 24, 12, 25, 26, (6, 7)         # not-address: indices into a simulator's registers
FRAME_T = 69888                                      # not-address: T states a frame


def _cells(x, y, w, h):
    return {(cx, cy) for cx in range(x >> 3, (x + w + 7) >> 3) for cy in range(y >> 3, (y + h + 7) >> 3) if cx < 32}


def _line(y):
    return SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


def _on(m, x, y):
    return m[_line(y) | x >> 3] >> (7 - (x & 7)) & 1


class Duo:
    """The original and the build in step. The original runs a frame of a recording (fetches and port reads) or 69,888 T with
    keys held; the build runs the same fetches with the same reads and interrupts between the hooks, and its real hook code at
    each site. An interrupt the original takes inside a displaced piece comes to the build at that piece's end."""

    def __init__(self, patch, mem, regs, pics, c=None, ex=None):
        from skoolkit import CSimulator
        from .build import rom48
        from .sk import rw_simulator
        if CSimulator is None:
            raise RuntimeError('SkoolKit\'s compiled simulator is needed for this verify')
        self.patch, self.c, self.ex = patch, c, ex
        self.c = collections.Counter() if c is None else c
        self.ex = collections.defaultdict(list) if ex is None else ex
        self.art, self.table, t = art(pics, patch.outline), {}, figure_table()
        for i in range(0, len(t), 4):
            self.table[t[i] | t[i + 1] << 8] = (t[i + 2] >> 2, t[i + 3] >> 4, bool(t[i + 3] & 8))
        rom = rom48()
        ram = bytes(mem[SCREEN:0x10000])
        self.o = CSimulator(bytearray(rom) + ram, config={'int_active': 0})
        self.b = CSimulator(bytearray(rom[:PAGE] + patch.page) + ram, config={'int_active': 0})
        self.om, self.bm, self.oR, self.bR = self.o.memory, self.b.memory, self.o.registers, self.b.registers
        for a, _old, new in patch.sites:
            self.bm[a:a + len(new)] = new
        for i, v in enumerate(regs):
            self.oR[i] = self.bR[i] = v
        self.oR[TS] = self.bR[TS] = 0                        # a recording's count runs on; a frame here starts at 0
        self.reads = []
        self.ot, self.bt = Tape(self.reads), Tape()
        self.o.set_tracer(self.ot)
        self.b.set_tracer(self.bt)
        self.py = rw_simulator()(self.bm, {}, config={'int_active': 0})
        pats = patch.patterns(pics)
        self.nx = Model(self.py, {HOOK_PAGE: patch.hook_page, PAT_PAGE: pats[:PAGE], PAT_PAGE + 1: pats[PAGE:]})
        self.skip = sorted([(SCREEN, SCREEN_END)] + [(a, a + len(n)) for a, _o, n in patch.sites])
        self.frame, self.site, self.late, self.lost, self.clock = 0, None, 0, False, 0
        self.keep = None                                     # verify(collect=...): states at the drawer's start
        self.walked = set()                                  # cells a figure has stood in since the room was drawn
        self.figs, self.objs, self.boxes = {}, {}, {}        # what the original shows: figure -> pixels, object -> cell
        self.setup()

    def setup(self):
        """The build's own start-up code, on the model."""
        from . import z80n
        p, R, m, nx = self.patch, self.py.registers, self.bm, self.nx
        keep, at, top = bytes(m), p.setup_call, 0xE000               # not-address: memory slot 7

        def nextreg(reg, v):
            if reg == 0x57 and v in nx.pages:
                m[top:] = nx.pages[v]
            nx.nextreg(reg, v)
        z80n.install(self.py, nextreg)
        m[at:at + len(p.stub_extra)] = p.stub_extra
        R[SP], R[PC] = 0xBFF0, at                    # not-address: a stack outside the code
        m[0xBFF0:0xBFF2] = b'\0\0'                   # not-address: the return address, 0
        self.go(0)
        z80n.install(self.py, nx.nextreg)
        m[:] = keep

    # ---- running
    def go(self, stop, limit=3000000):
        R, ops, m, n = self.py.registers, self.py.opcodes, self.bm, 0
        while True:
            ops[m[R[PC]]]()
            if R[PC] == stop:
                return True
            n += 1
            if n > limit:
                return False

    def fail(self, key, *info):
        self.c[key + '!'] += 1
        if len(self.ex[key]) < 4:
            self.ex[key].append((self.frame,) + info)

    def run_frame(self, fetch=None, reads=(), held=None):
        R = self.oR
        self.ot.held = held
        if held is None:
            self.ot.queue.extend(reads)
        timed = fetch is None
        left = 1 << 30 if timed else fetch
        state = [left]
        stops = MARKS

        def cb(fc, _pc, _t):
            state[0] = fc
            if fc > 0 and (R[PC] in stops or timed and R[TS] >= FRAME_T):
                raise Stop
        while left > 0 and not (timed and R[TS] >= FRAME_T):
            pc = R[PC]
            if self.site is not None and pc == EXITS[self.site]:
                self.leave()
            if self.site is None and not self.lost:
                if pc in EXITS:
                    self.enter(pc)
                elif pc in LOOKS:
                    self.look(pc)
            stops = (EXITS[self.site],) if self.site is not None else MARKS
            done = True
            try:
                self.o.exec_frame(left, None, cb)
            except Stop:
                done = False
            if self.site is None and not self.lost:
                self.follow(left if done else left - state[0])
            left = 0 if done else state[0]
        if timed:
            R[TS] -= FRAME_T
        elif self.ot.queue:
            self.c['port reads left at a frame\'s end (the recording)!'] += 1
            self.ot.queue.clear()
        self.frame += 1
        if R[IFF]:
            halted = self.om[R[PC]] == 0x76
            for sim, reg, mem, on in ((self.o, R, self.om, True), (self.b, self.bR, self.bm, self.site is None and not self.lost)):
                if on:
                    if halted:
                        reg[PC] = reg[PC] + 1 & 0xFFFF
                    sim.accept_interrupt(reg, mem, 0)
            if self.site is not None:
                self.late += 1

    def follow(self, n):
        self.bt.queue.extend(self.reads)
        self.reads.clear()
        self.b.exec_frame(n, None, None)
        if self.bR[PC] != self.oR[PC] or self.bt.queue or self.bt.short:
            self.fail('the build is at another place', hex(self.oR[PC]), hex(self.bR[PC]), len(self.bt.queue), self.bt.short)
            self.lost = True

    def same(self, where, but=()):
        """Registers and memory of both games."""
        o, b, R = self.om, self.bm, self.oR
        bad = [i for i in CMP if R[i] != self.bR[i] and i not in but]
        if bad:
            self.fail('registers differ', where, [(i, R[i], self.bR[i]) for i in bad])
        pos, sp = SCREEN, R[SP]
        for a, e in sorted(self.skip + [(sp - DEAD, sp)]) + [(0x10000, 0x10000)]:      # not-address: the end
            if pos < a and o[pos:a] != b[pos:a]:
                k = next(k for k in range(pos, a) if o[k] != b[k])
                self.fail('memory differs', where, hex(k), o[k], b[k])
                break
            pos = max(pos, e)
        self.c['states compared'] += 1

    # ---- a hook's section
    def enter(self, pc):
        self.same(SECTION[pc])
        if pc == PLOT and self.keep is not None and self.c['passes'] % 40 == 9 and len(self.keep) < 4:
            if not self.keep or self.keep[-1][3] != self.c['passes']:
                self.keep.append((bytes(self.om), bytes(self.bm), list(self.oR), self.c['passes']))
        self.site, self.late = pc, 0
        o, w = self.om, lambda a: self.om[a] | self.om[a + 1] << 8
        if pc == PLOT:
            k = 3 - o[ENEMY] if w(self.oR[SP] + 2) == ENEMY_BACK else 3
            self.now = (k, w(PICTURE), o[PLACE_X], 175 - o[PLACE_Y])     # not-address: lines
            self.c['drawn: the player' if k == 3 else 'drawn: an enemy'] += 1
        elif pc in (PRINT, NEW, OFF, HIT, CAUGHT):
            a = w(PLACE)
            self.now = (o[OBJECT] - 1, self.oR[0], a & 31, a >> 8 & 0x18 | a >> 5 & 7)
            self.before = bytes(self.bm[SCREEN:SCREEN_END])

    def leave(self):
        """The original has done the displaced piece: the build's hook, then the interrupts it missed."""
        pc, R = self.site, self.bR
        if pc == FLASH:
            def there(_f, _p, _t):
                if R[PC] == FLASH_END:
                    raise Stop
            try:
                self.b.exec_frame(1 << 20, None, there)
            except Stop:
                pass
        elif not self.hook(pc):
            self.lost, self.site = True, None
            return
        self.site = None
        self.bt.queue.extend(self.reads)
        self.reads.clear()
        for _ in range(self.late):
            sp = R[SP]
            self.b.accept_interrupt(R, self.bm, 0)

            def back(_f, _p, _t):
                if R[SP] == sp:
                    raise Stop
            try:
                self.b.exec_frame(1 << 20, None, back)
            except Stop:
                pass
        self.done(pc)

    def hook(self, pc):
        R, p, nx = self.bR, self.py.registers, self.nx
        for i in range(len(R)):
            if i != TS:
                p[i] = R[i]
        nx.set_speed(self.c['states compared'] % 4 if self.any_speed else 0)
        speed = nx.nr[7] & 3
        self.clock = (self.clock + 40503) % (312 * 224)              # not-address: some place of the beam
        nx.real, nx.t_last, nx.events[:] = float(self.clock), p[TS], []
        nx.c.clear()
        nx.torn = 0
        if not self.go(EXITS[pc]):
            self.fail('a hook does not return', SECTION[pc])
            return False
        if nx.nr[7] & 3 != speed:
            self.fail('the speed is not given back', SECTION[pc])
        if nx.at[SLOT3] is not None or nx.at[SLOT4] is not None:
            self.fail('a page of the build is left in', SECTION[pc])
        if nx.c['upload into a shown pattern!']:
            self.fail('a pattern on show is written', SECTION[pc])
        if nx.torn and pc not in (BUBBLE, TEXT):             # these print over the sprite's place line by line themselves
            self.fail('a sprite changes under the beam', SECTION[pc])
        for i in range(len(R)):
            if i != TS:
                R[i] = p[i]
        return True

    any_speed = False

    def done(self, pc):
        nx, o = self.nx, self.om
        self.c[SECTION[pc] + ' (hook)'] += 1
        if pc == PLOT:
            self.same('figures')
            return
        if pc == FLASH:                                      # its loop counts cells: R follows the original's black ones
            self.bR[15] = self.oR[15]                        # not-address: R
            self.same(SECTION[pc])
            return
        self.same(SECTION[pc])
        if pc in (CLEAR, RESTORE):
            if nx.visible():
                self.fail('sprites left on show', SECTION[pc])
            self.figs, self.objs, self.boxes, self.walked = {}, {}, {}, set()
        elif pc in (PRINT, NEW):
            n, ch, col, row = self.now
            if self.before != bytes(self.bm[SCREEN:SCREEN_END]):
                self.fail('an object leaves something on the screen', n + 1, hex(ch))
            self.objs[n] = (col, row)
            spr = nx.sprite(OBJ_SPRITE + n)
            glyph = {(col * 8 + x, row * 8 + y) for y in range(8) for x in range(8)
                     if o[_line(row * 8 + y) | col] >> (7 - x) & 1}
            i = len(PAIRS) + CHARS.index(ch) if ch in CHARS else None
            if i is None:
                self.fail('a character the build does not know', ch)
            else:
                want = {(col * 8 + x, row * 8 + y): v for s, v in zip(self.art[i], (1, 2)) for x, y in s
                        if 0 <= col * 8 + x < 256 and 0 <= row * 8 + y < ROOM_LINES}
                if {p for p, v in spr.items() if v[1] == 1} != glyph or {p: v[1] for p, v in spr.items()} != want:
                    self.fail('an object\'s pixels', n + 1, ch, col, row)
                if {v[0] for v in spr.values()} != {8 + (o[ATTR + 32 * row + col] & 7)}:
                    self.fail('an object\'s colour', n + 1, ch)
                self.c['object %d, ink %d' % (ch, o[ATTR + 32 * row + col] & 7)] += 1
                self.c['object pixels compared'] += len(glyph)
            self.c['visible colour cells checked'] += 1
            self.c['object cells the original colours'] += 1
        elif pc in (OFF, HIT, CAUGHT):
            n = o[OBJECT] - 1
            self.objs.pop(n, None)
            if 0 <= n < NOBJ and nx.attrs[OBJ_SPRITE + n][3] & 0x80:
                self.fail('an object\'s sprite stays', n + 1)
        elif pc == TEXT:
            row = o[S('local.text.row')]
            self.objs = {n: p for n, p in self.objs.items() if not (6 <= p[0] < 26 and row <= p[1] < row + 2)}

    # ---- pictures
    def look(self, pc):
        if pc == PLOT_END:
            self.same('a figure drawn', (0, 1))              # A, F: the last byte drawn; the caller drops both
            self.figure()
            self.c['pictures looked at'] += 1
        elif pc == BUBBLE_END:
            self.bubble()
        else:
            self.round()

    def figure(self):
        k, pic, x, y = self.now
        nx, o, b = self.nx, self.om, self.bm
        spr = nx.figure(k)
        box = {(cx, cy) for cx in range(x >> 3, (x >> 3) + 4) for cy in range(y >> 3, (y + SIDE + 7) >> 3)}
        live = self.live()                                   # the build: the clean room under the figure
        for cx, cy in box - live:
            if cx < 32 and any(b[(_line(8 * cy + i) | cx)] != o[(_line(8 * cy + i) | cx) - SCREEN + ROOM_COPY] for i in range(8)
                               if 8 * cy + i < ROOM_LINES):
                self.fail('the figure\'s box is not the clean room', k, hex(pic), cx, cy)
                break
        self.boxes[k] = box
        self.walked |= box
        for q in self.boxes:                                 # a box wipes what other figures had there
            if q != k:
                self.boxes[q] = self.boxes[q] | box
        if pic not in self.table:
            self.figs.pop(k, None)
            if spr:
                self.fail('a figure left on show', k, hex(pic))
            if pic != NONE:
                self.fail('a picture the build does not know', hex(pic))
            self.c['figures blanked'] += 1
            return
        i, kind, mir = self.table[pic]
        mask = _set(_raw(o.__getitem__, pic)[1], SIDE)
        shown = {(x + u, y + v) for u, v in mask if _on(o, x + u, y + v)}
        got = {p for p, v in spr.items() if v[1] == 1}
        want = {(x + (SIDE - 1 - u if mir else u), y + v): c for s, c in zip(self.art[i], (1, 2)) for u, v in s}
        hidden = {(cx, cy) for cx, cy in _cells(max(x - 1, 0), max(y - 1, 0), SIDE + 2, SIDE + 2)
                  if (b[ATTR + 32 * cy + cx] >> 3 ^ b[ATTR + 32 * cy + cx]) & 7 == 0}          # ink = paper: the water
        shown = {p for p in shown if (p[0] >> 3, p[1] >> 3) not in hidden}
        want = {p: c for p, c in want.items() if 0 <= p[0] < 256 and 0 <= p[1] < ROOM_LINES and (p[0] >> 3, p[1] >> 3) not in hidden}
        self.c['figures partly in the water'] += bool(hidden)
        if got != shown:
            self.fail('a figure\'s pixels', k, hex(pic), x, y, len(got ^ shown))
        if {p: v[1] for p, v in spr.items()} != want:
            self.fail('a figure\'s outline or body', k, hex(pic), x, y)
        if {v[0] for v in spr.values()} - {kind}:
            self.fail('a figure\'s colour', k, hex(pic))
        self.figs[k] = spr
        self.c['picture %04X' % pic] += 1
        self.c['figure pixels compared'] += len(got)
        cells = _cells(x, y, SIDE, SIDE)
        gone = set(self.objs.values())
        for cx, cy in cells - gone:
            a = ATTR + 32 * cy + cx
            if b[a] != o[a]:
                self.fail('a colour under a figure', cx, cy)
        self.c['visible colour cells checked'] += len(cells)

    def live(self):
        """The cells the game itself prints anew on the screen alone: the item that twinkles, the thing that shines, the tree
        that flashes. The original's figures freeze them under their box until the next print, the build's do not."""
        v = lambda n: self.om[S('local.' + n)]
        out = {(v('twinkle.column') + i, v('twinkle.row')) for i in range(2)}
        out |= {(v('shining.column') + i, v('shining.row') + r) for i in range(4) for r in range(2)}
        if v('tree.number'):
            out |= {(cx, cy) for cx in range(32) for cy in range(16)}
        return out

    def bubble(self):
        o = self.om
        col, row = o[BUB_COL], o[BUB_ROW]
        cover = {(cx, cy) for cx in range(col, col + 8) for cy in range(row, row + 3)} | {(col + 3, row + 3)}
        hit = 0
        for k in range(4):
            spr, was = self.nx.figure(k), self.figs.get(k, {})
            want = {p: v for p, v in was.items() if (p[0] >> 3, p[1] >> 3) not in cover}
            if spr != want:
                self.fail('a figure beside the bubble', k, len(spr), len(want), len(was))
            hit += len(was) - len(want) > 0
            if was:
                self.figs[k] = want
        self.objs = {n: p for n, p in self.objs.items() if p not in cover}
        for n in range(NOBJ):
            if bool(self.nx.attrs[OBJ_SPRITE + n][3] & 0x80) != (n in self.objs):
                self.fail('an object beside the bubble', n + 1)
        self.c['bubbles that cut a figure'] += hit > 0
        self.c['bubbles looked at'] += 1

    def round(self):
        """Once a round: what the original's screen shows and the build's does not is a figure or an object on show."""
        o, b, nx = self.om, self.bm, self.nx
        self.same('a round', (0, 1))                         # A, F: still the drawer's
        self.c['passes'] += 1
        free = set(self.objs.values())
        for box in self.boxes.values():
            free |= box
        rows = ROOM_LINES
        bad = set()
        for y in range(192):
            a = _line(y)
            if o[a:a + 32] != b[a:a + 32]:
                bad |= {(cx, y >> 3) for cx in range(32) if o[a + cx] != b[a + cx] and (y >= rows or (cx, y >> 3) not in free)}
        trail = {(cx, cy) for cx, cy in bad & self.walked if all(b[_line(8 * cy + i) | cx] == o[(_line(8 * cy + i) | cx) - SCREEN + ROOM_COPY]
                                                                 for i in range(8))}
        bad -= self.live() & self.walked
        if trail:                                            # a figure that drops: the original leaves its old top line
            self.c['rounds with a trail the original leaves, not in the build (report)'] += 1
            bad -= trail
        if o[ATTR:SCREEN_END] != b[ATTR:SCREEN_END]:
            cells = set(self.objs.values())
            bad |= {(i & 31, i >> 5) for i in range(SCREEN_END - ATTR) if o[ATTR + i] != b[ATTR + i] and (i & 31, i >> 5) not in cells}
        if bad:
            self.fail('the screens differ away from the figures', len(bad), sorted(bad)[:4])
        for k in range(4):
            if nx.figure(k) != self.figs.get(k, {}):
                self.fail('a figure is not on show as in the original', k)
        for n in range(NOBJ):
            on = bool(nx.attrs[OBJ_SPRITE + n][3] & 0x80)
            if on != (n in self.objs):
                self.fail('an object is not on show as in the original', n + 1, on)
        lst = o[OBJECTS] | o[OBJECTS + 1] << 8
        for n in self.objs:
            if not o[lst + 2 * n + 2] | o[lst + 2 * n + 3]:
                self.fail('a sprite for an object the game has dropped', n + 1)
        self.c['figures on show at a round'] += len(self.figs)


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, pics=None):
    """The recording on the original with the build in step; a recording of several segments, each from its own start state
    (rooms of later worlds), is followed segment by segment. -> (Counter, examples[, states])."""
    from . import rzx
    from skoolkit.simutils import from_snapshot
    from skoolkit.simulator import Simulator
    c, ex, states, total = collections.Counter(), collections.defaultdict(list), [], 0
    for snap, rec, _raw_block in rzx.read_segments(str(rzx_path)):
        sim = from_snapshot(Simulator, snap)
        duo = Duo(patch, sim.memory, list(sim.registers), pics or _checked(sim.memory.__getitem__), c, ex)
        duo.keep = states if collect else None
        c['segments'] += 1
        for f in rec.frames:
            if stop and total >= stop or duo.lost:
                break
            total += 1
            if f.fetch_counter:
                duo.run_frame(f.fetch_counter, rec.data[f.start:f.end])
                if duo.ot.short:
                    duo.fail('replay desynchronised (the recording)', duo.ot.short)
                    break
            if progress and total % 1000 == 0:
                progress(total, c)
    c['frames'] = total
    c['pictures of the 34 shown'] = sum(k.startswith('picture ') for k in c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: every picture and character, all over the room, bubbles over figures, all ways out, all speeds
# ---------------------------------------------------------------------------------------------

class Bench:
    """A Duo whose state is put back before each case."""

    def __init__(self, patch, state, pics):
        self.d = Duo(patch, state[0], state[2], pics)
        self.blank = (bytes(self.d.nx.pattern), [list(a) for a in self.d.nx.attrs])
        self.state, self.patch, self.n = state, patch, 0

    def reset(self):
        d, (o, b, regs, _p) = self.d, self.state
        d.om[SCREEN:] = o[SCREEN:]
        d.bm[SCREEN:] = b[SCREEN:]
        for m in (d.om, d.bm):                               # the clean room on both screens
            m[SCREEN:SCREEN + 0x1000] = o[ROOM_COPY:ROOM_COPY + 0x1000]        # not-address: the copy's length
            m[ATTR:ATTR + 640] = o[COLOUR_COPY:COLOUR_COPY + 640]        # not-address: the same place
        for a, _o, new in self.patch.sites:
            d.bm[a:a + len(new)] = new
        d.nx.pages[HOOK_PAGE] = self.patch.hook_page
        d.nx.pattern[:] = self.blank[0]
        d.nx.attrs[:] = [list(a) for a in self.blank[1]]
        d.nx._shown = None
        d.figs, d.objs, d.boxes, d.walked, d.site, d.lost, d.late = {}, {}, {}, set(), None, False, 0
        d.c.clear()
        d.ex.clear()
        for q in (d.bt.queue, d.ot.queue, d.reads):
            q.clear()
        self.sp = regs[SP]
        self.poke(LOOP, 0x18, 0xFE)                          # not-address: JR to itself

    def poke(self, a, *v):
        for m in (self.d.om, self.d.bm):
            m[a:a + len(v)] = bytes(v)

    def call(self, at, until, stack=(), a=0, most=60):
        """Both games from `at` until the counter `until` moves. -> the failures so far, or None when it never came."""
        d = self.d
        self.n += 1
        sp = self.sp - 2 * len(stack)
        for i, v in enumerate(stack):
            self.poke(sp + 2 * i, v & 255, v >> 8)
        for R in (d.oR, d.bR):
            for i, v in enumerate(self.state[2]):
                R[i] = v
            R[SP], R[PC], R[0] = sp, at, a
            if at == PLOT:
                R[HL[0]], R[HL[1]], R[2], R[3] = PLOT >> 8, PLOT & 255, BACK >> 8, BACK & 255
        was, d.any_speed = d.c[until], True
        d.c['states compared'] = self.n                      # the speed of the case
        for _ in range(most):
            d.run_frame(fetch=701, held=())
            if d.c[until] != was or d.lost:
                break
        else:
            return ['%s never came' % until]
        return [k for k in d.c if k.endswith('!')]


BACK = S('local.call.back')
PLAYER_BACK = S('local.player.back')
DRAW_OBJECT = S('local.object.draw')
LOOP = hwaddr.PRINTER_BUFFER + 128                   # where a case's routine returns to


def unit_tests(patch, states, neg=False, pics=None):
    """-> Counter: '<group> ok' / '<group> FAIL!'. neg: stop at the first failure."""
    c = collections.Counter()
    if not states:
        return c
    pics = pics or _checked(states[0][0].__getitem__)
    q = Bench(patch, states[0], pics)
    table = figure_table()
    every = [table[i] | table[i + 1] << 8 for i in range(0, len(table), 4)]
    w = lambda v: (v & 255, v >> 8)

    def note(group, why):
        c[group + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s %s' % (group, ', '.join(why)[:120], str(dict(q.d.ex))[:160])] += 1
        return bool(why) and neg

    def figure(k, pic, x, y):
        q.poke(PICTURE, *w(pic))
        q.poke(PLACE_X, x, 175 - y)                          # not-address: lines
        q.poke(ENEMY, *w(3 - k if k < 3 else 2))
        return q.call(PLOT, 'pictures looked at', (BACK, ENEMY_BACK if k < 3 else PLAYER_BACK, LOOP))

    def flying(n, ch, ink, col, row):
        for a, v in ((OBJECT, n), (S('local.object.char'), ch), (INK, ink), (S('local.object.at.column'), col), (S('local.object.at.row'), row)):
            q.poke(a, *w(v))
        return q.call(DRAW_OBJECT, 'objects moved (hook)', (LOOP,) * 2) or q.call(DRAW_OBJECT, 'object cells the original colours', (LOOP,) * 2)

    for i, pic in enumerate(every):
        for k in range(4):
            q.reset()
            j = 4 * i + k
            if note('figures', figure(k, pic, (j * 37) % 233, (j * 13) % 104) or figure(k, every[(i + 7) % 34], (j * 37 + 4) % 233, (j * 13 + 8) % 104)
                    or figure(k, NONE, (j * 37) % 233, 8)):
                return c
    for i in range(len(CHARS) * 8):
        q.reset()
        n, col, row = 1 + i % 11, (i * 5) % 31, (i * 7) % 15
        if note('objects', flying(n, CHARS[i % 9], i // 9, col, row) or flying(n, CHARS[i % 9], i // 9, min(col + 1, 31), row)):
            return c
        lst = q.d.om[OBJECTS] | q.d.om[OBJECTS + 1] << 8
        q.poke(lst + 2 * n, 0, 0)
        name, at = (('objects ended', OFF), ('objects that hit', HIT), ('stars caught', CAUGHT))[i % 3]
        if note(name, q.call(at, name + ' (hook)', (LOOP,) * 3) or q.call(at, name + ' (hook)', (LOOP,) * 3)):
            return c
    for i in range(68):                                      # half in the water: cells whose ink is their paper
        q.reset()
        x, y = (i * 41) % 233, 88 + i % 16
        for m in (q.d.om, q.d.bm):
            for r in (12 + i % 3, 15):
                m[ATTR + 32 * r:ATTR + 32 * r + 32] = bytes((0x2D if (c0 * 5 + i) % 7 else 0x45) for c0 in range(32))      # not-address: colours
        if note('in the water', figure(i % 4, every[i % 34], x, y) or figure(i % 4, every[(i + 1) % 34], min(x + 4, 232), y)):
            return c
    for i in range(72):                                      # figures and objects near a bubble, and the big text
        q.reset()
        col, row = (i * 7) % 25, (i * 5) % 12
        x, y = 8 * col + (i * 11) % 90 - 24, 8 * row + (i * 17) % 50 - 20
        why = []
        for k in range(4):
            why = why or figure(k, every[(5 * i + k) % 34], min(232, max(0, x + (k * 29) % 41 - 20)), min(103, max(0, y + k * 9 - 13)))
        for k in range(3):
            why = why or flying(2 + k, CHARS[(i + k) % 9], 2 + k, min(30, col + 4 * k), min(14, row + k + i % 2))
        q.poke(BUB_COL, *w(col))
        q.poke(BUB_ROW, *w(row))
        q.poke(INK, *w(i % 14))
        why = why or q.call(BUBBLE, 'bubbles looked at', (LOOP,) * 2, most=400)
        if note('bubbles', why):
            return c
        name, at = (('rooms cleared', CLEAR), ('rooms put back', S('local.room.restore')))[i % 2]
        if note(name, q.call(at, name + ' (hook)', (LOOP,) * 2) or q.call(at, name + ' (hook)', (LOOP,) * 2)):
            return c
        q.reset()
        q.poke(S('local.text.row'), *w(6 + 2 * (i % 3)))
        why = flying(3, 62, 7, 4 + i % 24, 5 + i % 8) or q.call(TEXT, 'lines of big text (hook)', (LOOP,) * 2) \
            or q.call(TEXT, 'lines of big text (hook)', (LOOP,) * 2)
        on = bool(q.d.nx.attrs[OBJ_SPRITE + 2][3] & 0x80)
        if note('big text', why or (['an object over the text'] if on != (2 in q.d.objs) else [])):
            return c
    return c


def rooms(patch, states, every=range(1, 53), frames=120, pics=None):
    """The later worlds, which no recording shows: rooms entered by their number with their branch's own variables, the
    first branch of each world begun as the game does it, the bonus room and the flash of a tree, all with made-up keys, both
    games in step as in verify(). -> (Counter, examples)."""
    import random
    c, ex = collections.Counter(), collections.defaultdict(list)
    mem, _b, regs, _n = states[0]
    pics = pics or _checked(mem.__getitem__)
    word = lambda n: S('local.' + n)
    jobs = []
    for r in every:
        for w3 in range(4, 16):                              # world * 3 + branch, world 1-4, branch 1-3
            w, b = (w3 - 1) // 3, (w3 - 1) % 3 + 1
            low, high = mem[word('table.low') + w3], mem[word('table.high') + w3]
            if low < r <= high:
                jobs.append((S('local.room.enter'), {'room.number': r, 'world.number': w, 'world.branch': b, 'world.low': low,
                                                     'world.high': high, 'throw.ink': mem[word('table.ink') + w]}, frames))
                break
    jobs += [(S('local.branch.next'), {'world.number': w, 'world.branch': 3}, 3 * frames + 300) for w in (1, 2, 3)]
    jobs += [(S('local.branch.next'), {'world.number': 4, 'world.branch': 3}, 60),         # the ending's text
             (S('local.room.enter'), {'room.number': 52, 'bonus.star': 1}, 4 * frames),
             (S('local.tree.gone'), {'tree.number': 1, 'tree.count': 3}, 2 * frames)]
    for i, (at, values, n) in enumerate(jobs):
        m = bytearray(mem)
        for k, v in values.items():
            m[word(k)], m[word(k) + 1] = v & 255, v >> 8
        for k in range(4 * 1024):                            # not-address: the clean room without a figure on the screen
            m[SCREEN + k] = m[ROOM_COPY + k]
        R = list(regs)
        R[PC] = at
        duo = Duo(patch, m, R, pics, c, ex)
        rnd, held = random.Random(i), ()
        for f in range(n):
            if f % 12 == 0:
                held = {k for k in ('P', 'O', 'A', 'SPACE') if rnd.random() < 0.35}
                held -= {'O'} if 'P' in held else set()
            duo.run_frame(held=held)
            if duo.lost:
                break
        c['rooms and scenes'] += 1
        c['frames'] += n
    return c, dict(ex)


def _rom(patch, sym, old, new, off=0):
    """A copy of the build with other bytes in the alt ROM stubs: old, first found from sym + off on, becomes new."""
    q = copy.copy(patch)
    page = bytearray(patch.page)
    at = page.index(old, patch.syms[sym] + off - PAGE)
    page[at:at + len(old)] = new
    q.page = bytes(page)
    return q


def _hooks(patch, sym, old, new):
    q = copy.copy(patch)
    page = bytearray(patch.hook_page)
    at = page.index(old, patch.syms[sym] - SLOT3)
    page[at:at + len(old)] = new
    q.hook_page = bytes(page)
    return q


def _without(patch, *addrs):
    q = copy.copy(patch)
    q.sites = [s if s[0] not in addrs else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def negative_patches(patch):
    at = patch.syms['ftab'] - SLOT3
    tab = figure_table()
    swapped = copy.copy(patch)
    swapped.hook_page = patch.hook_page[:at] + b''.join(tab[i:i + 3] + bytes((tab[i + 3] ^ 8,)) for i in range(0, len(tab), 4)) \
        + patch.hook_page[at + len(tab):]
    coloured = copy.copy(patch)
    coloured.hook_page = patch.hook_page[:at + 3] + bytes((tab[3] ^ 0x10,)) + patch.hook_page[at + 4:]
    shifted = copy.copy(patch)
    shifted.patterns = lambda pics: b'\0' * 128 + patch.patterns(pics)[:-128]
    return [('the game still draws the figures', _without(patch, STORE)),
            ('the ROM still prints the objects', _without(patch, PRINT)),
            ('the space is printed in its own colours', _rom(patch, 'e_obj.neg_ov', b'\x2E\xFF', b'\x2E\x00')),
            ('the enemies the wrong way round', _hooks(patch, 'p_fig.neg_no', b'\x90', b'\x00')),
            ('mirrored pictures not mirrored', swapped),
            ('one figure in another colour', coloured),
            ('every pattern one place on', shifted),
            ('an object\'s sprite left when it ends', _without(patch, OFF)),
            ('an object\'s sprite left when it hits', _without(patch, HIT)),
            ('a caught star\'s sprite left', _without(patch, CAUGHT)),
            ('sprites left when the room is cleared', _without(patch, CLEAR)),
            ('sprites left when the room is put back', _without(patch, RESTORE)),
            ('the bubble does not cut the figures', _without(patch, BUBBLE)),
            ('a figure in front of the water', _hooks(patch, 'cut', b'\xAE\xE6\x07\x28', b'\xAE\xE6\x07\x06')),
            ('objects left over the big text', _without(patch, TEXT)),
            ('no wait for the beam', _hooks(patch, 'beam', b'\x4F', b'\xC9')),
            ('R not handed back', _rom(patch, 'e_fig', b'\xC6\x7E', b'\xC6\x7D')),
            ('28 MHz left on', _rom(patch, 'e_fig', b'\xED\x92\x07', b'\xED\x92\x02')),
            ('the hooks\' page left in slot 3', _rom(patch, 'e_obj', b'\xED\x91\x53\x0B', b'\xED\x91\x02\x00'))]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch, toggles)"""
    from . import z80tonex as zt
    from skoolkit.snapshot import Snapshot
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    plain = path('.nex')
    bare = tailplace.PlainAltrom()                   # with Sinclair's ROM: the game calls ROM places NextZXOS's 48K ROM has not
    zt.convert(str(z80), plain, None, True, quiet=True, patch=bare)
    bad = tailplace.boot_check(plain, str(z80), bare)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    state = {'ok': not bad}

    def sprites(label, end, patch):
        zt.convert(str(z80), path(end), None, True, quiet=True, patch=patch)
        b = tailplace.boot_check(path(end), str(z80), patch)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path(end)), md5(path(end)), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
        state['ok'] = state['ok'] and not b
        return patch
    first = sprites('Sprites', '_sprites.nex', Patch())
    say(tailplace.line(first.tail_place))
    sprites('No outline', '_nooutline.nex', Patch(outline=False))
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    opt = joystick.parse(JOY)
    with joystick.building(opt):
        sprites('Joystick', '_joystick.nex', Patch())
    bad = joystick.nex_check(path('_joystick.nex'), Snapshot.get(str(z80)).pc, opt)
    if bad:
        say('Joystick  : %s' % bad)
        state['ok'] = False
    toggles.update(joystick.toggle(name + '_joystick.nex', opt))
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return state['ok'], first, toggles


NEG_FRAMES = 1500                                    # not-address: frames of a negative control's replay


def auto(a, z80, name, out, say):
    from skoolkit.snapshot import Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (the store of the drawer goes nowhere; figures and flying objects as sprites)' % NAME)
    ok, patch, _toggles = build(z80, out, name, say)
    say('Colours   : %s; objects the ink the game gives them; outline black' % ', '.join('%s 0x%02X' % (k, COLOUR[k]) for k in KINDS))
    start = [0] * SCREEN + list(Snapshot.get(str(z80)).ram(-1))
    pics = _checked(start.__getitem__)
    kept = []
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=4, pics=pics)
        kept = kept or states
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['passes'] or not c['figure pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, kept, pics=pics)
        if not u:
            fails['no unit case ran'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if kept:
            rm, rex = rooms(patch, kept, pics=pics)
            fails.update({'rooms: ' + k: v for k, v in rm.items() if k.endswith('!')})
            if rm['passes'] < 5 * rm['rooms and scenes'] or not rm['figures partly in the water']:
                fails['the forced rooms show no play: nothing compared'] = 1
            say('Rooms     : %d rooms and scenes forced, %d frames of made-up keys, %d rounds, %d pictures of 34, %d figures partly in the '
                'water, %d bubbles' % (rm['rooms and scenes'], rm['frames'], rm['passes'], sum(k.startswith('picture ') for k in rm),
                                       rm['figures partly in the water'], rm['bubbles (hook)']))
            for k, v in rex.items():
                say('            %s: %s' % (k, str(v)[:300]))
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(q, kept, neg=True, pics=pics))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES), pics=pics)[0])
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:200])
        coloured = c['object cells the original colours'] or u['objects ok']
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, coloured)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original %d' % (
            VIS_METHOD, c['visible colour cells checked'], coloured))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d rounds, %d figure pixels, %d object pixels -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['figure pixels compared'], c['object pixels compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes', 'figure pixels compared', 'object pixels compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
