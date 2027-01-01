"""Elevator Action (Quicksilva, 1987, 48K-128K) - engine 'elevator_action': agent, spies, shots and numbers as hardware sprites. Facts
and decisions: games/elevator_action.md; hooks: asm/elevator_action_hooks.asm; places: docs/sites/elevator_action.json (no address
stands here); cards patch.scratch-redirect, patch.display-atomic-switch, patch.pace-limiter.

The game builds its picture in a buffer and copies it to the screen in two frames, playing music while it copies. The build's figure
plotters work out a place in the ROM, so they draw in full onto nothing; hooks note each figure; right after the game's wait the
buffer goes to the screen at once by DMA and the noted figures become sprites, before the beam reaches the window. The game's own copy
runs on behind it, for its music. The start file holds the program lower than it runs: the build patches it there and the game moves it.

verify() replays the recording twice, on the original and on the patched game. At every hook the original's code and the build's run
from the same state: registers and memory must be equal at the place where they meet. At every copy the sprite layer must be the one
the model draws from the ORIGINAL's own calls and the picture bytes in its memory at that moment, and the build's screen with it must
show the original's buffer, pixel for pixel; the colour cells must be equal.
"""
import collections
import copy
import hashlib
import json
import os
import random
import zlib

from . import dma, figmask, figoutline, hooklib, hwaddr, playercolour, runchecks, scenerypaint, sitetable, startpics, visiblecheck
from . import recolour as rc

NAME = 'elevator_action'
T = sitetable.load(NAME)
S = T.site
BANK, SCREEN, ATTR = hwaddr.BANK_SIZE, hwaddr.SCREEN, hwaddr.ATTR
UP = S('local.moved.by')                             # the program runs this much higher than the start file holds it


def P(name):
    """A site's place while the game plays."""
    return S(name) + UP


SHOW, FIG, LAST, TEST, DRAW, PLACE = (P(n) for n in ('local.show', 'local.figure.first', 'local.figure.last', 'local.figure.test', 'plotter.entry', 'local.buffer.place'))
ENTRY, FIGDONE = P('local.figure.entry'), P('local.figure.last') + 4             # not-address: its RET
HEADS = P('local.head.two.start'), P('local.head.three.start')
ROPE = P('local.rope.place')
DROPPED = P('local.drop.copy') + 3
RESTORE, DRAWN = P('local.agent.restore'), S('local.agent.drawn')               # his last place gets the scenery back: 4 rows, 3 columns
ROPE_COLOUR, BLUE, YELLOW_ROPE = P('local.rope.colour') + 1, 0x41, 0x46             # not-address: colour bytes
MADE, SHOT, HIT, NUM, CLEAR = (P(n) for n in ('local.made.copied', 'local.shot.place', 'local.hit.place', 'local.number.place', 'screen.clear'))
ROLL = P('local.scroll.up'), P('local.scroll.down')
MOVES = tuple(P(n) for n in ('local.place.figure', 'local.head.two.next', 'local.head.three.next', 'local.head.three.last'))     # CALL place, no note
STORES = tuple(P(n) for n in ('local.shot.store', 'local.hit.store.upper', 'local.hit.store.lower', 'local.number.store.left',
                              'local.number.store.right', 'local.number.colour.left', 'local.number.colour.right'))
SCREENPLACE = P('local.screen.place')
BUFFER, AGENT, MASK, SHIFT, SIDE, PLACE_OF_AGENT = (S(n) for n in ('buffer.base', 'local.agent.picture', 'local.mask', 'local.agent.shift', 'local.agent.side', 'local.agent.place'))
MADE_MASK, SHOTS = S('local.made.mask'), S('local.shots')
FIGURES, MADE_INK, HALVES, HEAD2, HEAD3, HEAD3B, HITS, NUMBER = (S(n) for n in (
    'local.figures', 'local.made.ink', 'local.half.figures', 'local.head.pictures', 'local.head.tall.first', 'local.head.tall.more',
    'local.hit.pictures', 'local.number.picture'))
TAIL = S('start.tail')
TAIL_N = 256                                         # not-address: bytes the start-up tail may use
PIC_N, MASK_AT = 96, 960                             # not-address: bytes of a picture, its mask behind it
MASKS = {19: 2400, 20: 2400, 42: 384, 43: 384, 49: 96}         # not-address: the lying ones' and the 100's masks lie elsewhere
HUNDRED = 49                                         # not-address: the 100's number among the pictures
AGENTS, SPIES = tuple(range(9)) + (19, 20), tuple(range(23, 32)) + (42, 43)          # numbers of the pictures
CODE, NOTES, PICS, TILES, FIRSTFREE = 0x2000, 0x3000, 0x3400, 0x3600, 0x3700         # not-address: places in the hook page (asm)
V_PTR, V_LAST, V_FULL, V_FLASH, KEPT = 0x3380, 0x3388, 0x3392, 0x3393, 0x3710              # not-address: places in the hook page (asm)
P_MADE, P_HEAD, P_TALL, P_SHOT, P_HIT, P_NUM = 32, 50, 56, 59, 60, 62
IRQ_ROM = (0x386E, 0x3C97)                           # not-address: the 128's interrupt patch in its ROM 1, run in slot 1
REGBLOCK, HOOK_PAGE, PAT_BANK, SLOT5, WINDOW5 = 0x3F00, 24, 13, 5, 0xA000            # not-address: the start-up's registers, pages, slot 5
KINDS = ('agent', 'spy', 'hundred', 'shot', 'number', 'number_turned')               # the palette offsets
INK, INSIDE, RING = 1, 2, 3                          # the pattern values; 4-15 paint
LOOK = {'agent': (0x03, 0), 'spy': (0xE0, 0), 'hundred': (0x03, 0), 'shot': (0x03, 0), 'number': (0xE0, 0xFC), 'number_turned': (0xFC, 0xE0)}   # RRRGGGBB
WALL, PAPERS = S('local.wall.colour'), (0, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)       # the inside and outline of the first four kinds: this round's walls
Y0, Y1 = 16, 192                                     # not-address: the window's lines
SETTLE = 6                                           # not-address: instructions run on before the registers are compared
CMP = [k for k in hooklib.CMP_R if k != 15]          # R apart: no instruction of the game reads it (notes, "R")
FRAME_T, LINE_T, TOP = 70908, 228, 63 + Y0           # not-address: a 128K frame, a line, the lines above the window
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours=COLOURS, clear=True, note='the figures\' patterns: key kind:picture:line:byte')
scenery_map = scenerypaint.ula_map
VIS_METHOD = 'the colour cells of rows 2 to 23 at every copy: the build\'s against the original\'s, the cells of a number on a door apart'


def is_elevator_action(snap):
    return T.accepts(snap)


def load_profile():
    return json.load(open(os.path.join(rc.HERE, 'docs', 'profiles', NAME + '.json')))


# ---------------------------------------------------------------------------------------------
# The pictures
# ---------------------------------------------------------------------------------------------

def bits(data, w, zigzag=False):
    """Bytes, w a line (zigzag: every second line from right to left) -> {(x, y)}"""
    out = set()
    for y in range(len(data) // w):
        row = data[y * w:y * w + w]
        for x, b in enumerate(reversed(row) if zigzag and y & 1 else row):
            out |= {(8 * x + k, y) for k in range(8) if b << k & 0x80}
    return out


class Picture:
    """One picture: ink, msk (the pixels the game's mask clears), v {(x, y): value}; the place is the plotter's corner."""

    def __init__(self, ink, msk=None, outline=True, ring=True):
        self.ink = frozenset(ink)
        self.msk = frozenset(msk if msk is not None else ink)
        if msk is None:
            body, edge = set(ink), figoutline.outline(ink)
        else:
            body, edge = figoutline.trim(ink, msk)
        self.v = {p: INSIDE for p in body}
        self.v.update({p: INK for p in ink})
        if outline and ring:
            self.v.update({p: RING for p in edge})

    def box(self):
        xs, ys = [x for x, _ in self.v], [y for _, y in self.v]
        return min(xs), min(ys), max(xs), max(ys)


def masked(ink, mask, outline=True, w=3):
    """A figure from its ink and mask bytes (24 x 32, every second line from right to left)."""
    keep = bits(mask, w, w == 3)
    full = {(x, y) for x in range(8 * w) for y in range(len(ink) // w)}
    return Picture(bits(ink, w, w == 3), full - keep, outline)


def at(q, a, wide, lines, mask=None):
    """The picture with where its bytes lie (recipe())"""
    q.src = (a, wide, lines, mask)
    return q


def pictures(peek, outline=True):
    """{(kind, n): Picture}"""
    rd = lambda a, n: bytes(peek(a + i) for i in range(n))
    out = {}
    for n in AGENTS + SPIES + (HUNDRED,):
        a = FIGURES + PIC_N * n
        out['agent' if n in AGENTS else 'spy' if n in SPIES else 'hundred', n] = at(
            masked(rd(a, PIC_N), rd(a + MASKS.get(n, MASK_AT), PIC_N), outline), a, 3, PIC_N // 3, a + MASKS.get(n, MASK_AT))
    for n in (0, 1, 2, 6, 7, 8):
        a = HALVES + 64 * n                          # not-address: bytes of a picture two cells wide
        out['agent', P_MADE + n] = at(masked(rd(a, 64), rd(a + 192, 64), outline, 2), a, 2, 32, a + 192)       # not-address: its mask
    for n in range(6):
        out['agent', P_HEAD + n] = at(Picture(bits(rd(HEAD2 + 32 * n, 32), 2), None, outline), HEAD2 + 32 * n, 2, 16)
    for n, a in enumerate((HEAD3, HEAD3B, HEAD3B + 64)):
        out['agent', P_TALL + n] = at(Picture(bits(rd(a, 48), 2), None, outline), a, 2, 24)
    out['shot', P_SHOT] = Picture(DOT, None, outline)
    for n in range(2):
        out['shot', P_HIT + n] = at(Picture(bits(rd(HITS + 8 * n, 8), 1), None, outline), HITS + 8 * n, 1, 8)
    out['number', P_NUM] = at(number(rd(NUMBER, 16)), NUMBER, 2, 8)
    return out


DOT = {(x, y) for x in (3, 4) for y in (0, 1)}       # a shot: two lines of 0x18


def number(data):
    q = Picture(bits(data, 2), {(x, y) for x in range(16) for y in range(8)}, False)
    q.v = {p: INK if p in q.ink else INSIDE for p in q.msk}
    return q


class Layout:
    """The sprite memory's plan: .data the patterns, .page the tables of the hooks' page."""

    def __init__(self, peek, outline=True, cmap=None):
        self.pics = pictures(peek, outline)
        ent = rc.entries(cmap or {})
        data, tiles, seen = bytearray(), bytearray(), {bytes(128): 255}
        pics = bytearray(8 * 64)
        self.shapes = {}
        self.cuts, self.outline = {}, outline       # {picture: [(pattern, x, y in the picture)]} of the patterns it is the first to hold

        def cut(v, x0, y0, cols, rows):
            out = []
            for r in range(rows):
                for c in range(cols):
                    out.append(bytes(v.get((x0 + 16 * c + x, y0 + 16 * r + y), 0) << 4 | v.get((x0 + 16 * c + x + 1, y0 + 16 * r + y), 0)
                                     for y in range(16) for x in range(0, 16, 2)))
            return out

        def add(n, key, pal, dx=0, dy=0):
            q = self.pics[key]
            v = self.painted(key, q, ent)
            x0, y0, x1, y1 = q.box()
            cols, rows = (x1 - x0) // 16 + 1, (y1 - y0) // 16 + 1
            shape = frozenset((x - x0, y - y0, c) for (x, y), c in v.items())
            mirror = frozenset((x1 - x, y - y0, c) for (x, y), c in v.items())
            flip = 0
            if shape in self.shapes:
                at = self.shapes[shape]
            elif mirror in self.shapes:
                at, flip = self.shapes[mirror], 8
                x0 -= 16 * cols - 1 - (x1 - x0)
            else:
                at = self.shapes[shape] = len(tiles)
                for i, t in enumerate(cut(v, x0, y0, cols, rows)):
                    if t not in seen:
                        seen[t] = len(data) // 128
                        data.extend(t)
                        self.cuts.setdefault(key, []).append((seen[t], x0 + 16 * (i % cols), y0 + 16 * (i // cols)))
                    tiles.append(seen[t])
            pics[8 * n:8 * n + 8] = bytes((at, cols, rows, flip, 32 + dx + x0, 32 + dy + y0, KINDS.index(pal) << 4, 0))
        for (kind, n) in sorted(self.pics, key=lambda k: k[1]):
            add(n, (kind, n), kind, 0, 0)
        pics[8 * (P_NUM + 1):8 * (P_NUM + 1) + 8] = pics[8 * P_NUM:8 * P_NUM + 6] + bytes((KINDS.index('number_turned') << 4, 0))
        self.used = len(data) // 128
        if self.used > 128 or len(tiles) > 255:
            raise ValueError('%d patterns, %d tiles: the sprite memory holds 128' % (self.used, len(tiles)))
        self.data = bytes(data).ljust(BANK, b'\0')
        self.tables = {PICS: bytes(pics), TILES: bytes(tiles).ljust(256, b'\xFF'), FIRSTFREE: bytes((self.used,))}

    @staticmethod
    def painted(key, q, ent):
        """A colour map on a picture: key kind:picture:line:byte -> [check byte, ?, 8 nibbles, see-through mask]."""
        v = dict(q.v)
        if ent:
            for (x, y) in q.v:
                e = ent.get('%s:%d:%d:%d' % (key[0], key[1], y, x // 8)) if x >= 0 and y >= 0 else None
                if e and e[0] == sum(0x80 >> b for b in range(8) if ((x & ~7) + b, y) in q.ink):
                    n = int(e[2][x & 7], 16) if isinstance(e[2], str) else e[2][x & 7]
                    if len(e) > 3 and e[3] & 0x80 >> (x & 7):
                        v.pop((x, y))
                    elif n:
                        v[x, y] = n
        return v


def _layers(q):
    """How many layers of its mask's edge figoutline.trim() takes off this figure as surround"""
    ink, body, n = set(q.ink), set(q.ink) | set(q.msk), 0
    near = figoutline.NEAR4
    while body:
        edge = {(x, y) for x, y in body if any((x + dx, y + dy) not in body for dx, dy in near)}
        off = edge - ink
        if len(off) * 2 < len(edge):
            break
        off |= {(x, y) for x, y in body - ink if sum((x + dx, y + dy) in off for dx, dy in near) >= 2}
        body -= off
        n += 1
    return n


def recipe(plan):
    """plan.data as steps for the start-up, from the game's own pictures: the surround of a mask taken off, the inside, the line
    round the figure, then each pattern that is new cut out"""
    ink, body, out, off, corner = 1, 2, 4, 8, 16        # not-address: canvas bits; `off` also marks the line round the figure
    four = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    r = startpics.Recipe()

    def read(bit, a, wide, lines, zigzag, invert=False):
        a -= UP
        if not zigzag:
            r.read(bit, a, wide, lines, x=1, y=1, invert=invert)
            return
        r.read(bit, a, wide, 1, x=1, y=1, invert=invert, again=[(a + 2 * wide * k, 1, 1 + 2 * k, 0xFF) for k in range(1, lines // 2)])
        a += 2 * wide - 1                               # every second line from right to left
        r.read(bit, a, wide, 1, byte=-1, x=1, y=2, invert=invert, again=[(a + 2 * wide * k, 1, 2 + 2 * k, 0xFF) for k in range(1, lines // 2)])

    for key in sorted(plan.cuts, key=lambda k: plan.cuts[k][0][0]):
        q = plan.pics[key]
        ring = plan.outline
        if key[0] == 'shot' and key[1] == P_SHOT:        # our own two lines of two dots
            r.size(10, 4)                               # not-address: DOT with room round it
            r.box(4, 1, 2, 2, ink)                      # not-address: DOT, one dot in
        else:
            a, wide, lines, mask = q.src
            r.size(8 * wide + 2, lines + 2)
            read(ink, a, wide, lines, mask is not None and wide == 3)
        if key[0] == 'number':                           # no line: the digits on their whole box
            r.box(1, 1, 16, 8, body)                    # not-address: the number's box
            r.map({ink | body: INK, body: INSIDE})
        elif key[0] != 'shot' and q.src[3] is not None:
            read(body, q.src[3], wide, lines, wide == 3, invert=True)
            r.map({ink: ink | body, ink | body: ink | body})
            for _layer in range(_layers(q)):
                r.map({0: out})
                r.near(out, out | ink, off)
                r.beside(off, four, 2, out | ink | off, corner)
                r.map({body | off: out, body | corner: out})
            r.map({out: 0})
            if ring:
                r.near(body, body, off)
            r.map({ink | body: INK, body: INSIDE, off: RING})
        else:
            if ring:
                r.near(ink, ink, body)
                r.map({body: RING})
        r.dest(PAT_BANK, plan.cuts[key][0][0] * 128)    # not-address: bytes of a pattern
        for i, (n, x, y) in enumerate(plan.cuts[key]):
            if n != plan.cuts[key][0][0] + i:
                raise ValueError('%s: patterns out of order' % (key,))
        r.cut([(x + 1, y + 1) for _n, x, y in plan.cuts[key]])
        r.mark()
    return r


def _gfx(peek):
    d = hashlib.md5()
    for k, q in sorted(pictures(peek).items()):
        d.update(repr((k, sorted(q.ink), sorted(q.msk))).encode())
    return d.hexdigest()


def colour_identity(peek):
    """What a colour map's keys mean and which pictures they belong to (the build leaves the game's graphics as they are)."""
    return dict(schema=1, game=NAME, engine=NAME, keys='kind:picture:line:byte v1', geometry=None, inputs={'graphics': _gfx(low(peek))})


def low(peek):
    """The start file's memory read by the addresses the game has them at in play."""
    return lambda a: peek(a - UP)


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: the patterns and the picture tables change."""
    banks, peek = rc.banks(nex), low(rc.nex_peek(nex))
    k, code = HOOK_PAGE // 2, bytes.fromhex(load_profile()['hooks']['page'])
    if k not in banks or bytes(banks[k][:len(code)]) != code:
        raise ValueError('not an Elevator Action sprite build of this version')
    was = bytes(banks[k][PICS - CODE:TILES - CODE])
    outline = [o for o in (True, False) if Layout(peek, o).tables[PICS] == was]
    new, page = Layout(peek, outline[0] if outline else True, cmap), bytearray(banks[k])
    for a, t in new.tables.items():
        page[a - CODE:a - CODE + len(t)] = t
    out, changed = rc.splice(nex, {k: bytes(page), PAT_BANK: new.data})
    return out, {'banks changed': changed}


def palette(look=None):
    p = bytearray()
    for k in KINDS:
        a, b = (look or {}).get(k) or LOOK[k]
        p += bytes((0, a, b, 0, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF))
    return bytes(p)


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

def _rom(k=1):
    from skoolkit import ROM128
    with open(ROM128[k], 'rb') as f:
        return f.read()


def _load_map():
    from . import coloursheet as cs
    p = rc.build_colours_path(COLOURS)
    return cs.load(p) if os.path.exists(p) else {}


def flat_of(snap):
    return bytes(BANK) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


class Patch:
    name = 'Elevator Action figures -> hardware sprites (plotters draw onto the ROM, buffer to the screen by DMA; hook page at slot 1)'
    uses_printer_buffer = True
    hook_page_data = b''
    max_tail = TAIL_N

    def __init__(self, prof=None, sprites=True, outline=True, look=None, cmap=None):
        self.sprites, self.outline, self.look = sprites, outline, look
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = bytes.fromhex(h['page'])
        if len(self.code) > NOTES - CODE:
            raise ValueError('the hook code runs into its tables')
        self.stub_extra, self.setup_call = (bytes.fromhex(h['setup']), y['setup']) if sprites else (b'', None)
        self.cmap = cmap if cmap is not None else _load_map()
        self.tail_addr, self.extra_banks, self.page, self.sites = TAIL, {}, b'', []
        if not sprites:
            return
        o = y['palette'] - y['setup']
        if self.stub_extra[o:o + len(palette())] != palette():
            raise ValueError('the asm\'s palette is not LOOK')
        self.stub_extra = self.stub_extra[:o] + palette(look) + self.stub_extra[o + len(palette()):]
        self.slot1 = (HOOK_PAGE, REGBLOCK)
        self.altrom, self.ram_slot1_after_alt = (CODE, CODE), True      # Sinclair's ROM in slot 0 whatever the Next's own; slot 1 the RAM page
        call = lambda e: b'\xCD' + y[e].to_bytes(2, 'little')
        self.new = [(SHOW, call('e_show')), (FIG, call('e_fig')), (LAST, b'\xCD' + y['e_end'].to_bytes(2, 'little')), (MADE, call('e_made')),
                    (SHOT, call('e_shot')), (HIT, call('e_hit')), (NUM, call('e_num')), (CLEAR, call('e_clear')),
                    (ROPE, call('e_rope')), (ROLL[0], call('e_up')), (ROLL[1], call('e_down'))]
        self.new += [(a, call('e_head')) for a in HEADS] + [(a, call('d4rom')) for a in MOVES] + [(a, b'\xBE') for a in STORES] + [(ROPE_COLOUR, bytes((YELLOW_ROPE,)))]

    def make(self, peek):
        """The hook page and the patterns from the game's memory (addresses as in play)."""
        self.plan = Layout(peek, self.outline, self.cmap)
        rom, page = _rom(), bytearray(CODE)          # not-address: 8K
        page[:len(self.code)] = self.code
        for a, t in self.plan.tables.items():
            page[a - CODE:a - CODE + len(t)] = t
        page[V_PTR - CODE:V_PTR - CODE + 2] = NOTES.to_bytes(2, 'little')
        page[IRQ_ROM[0] - CODE:IRQ_ROM[1] - CODE] = rom[IRQ_ROM[0]:IRQ_ROM[1]]
        self.page, self.pats = bytes(page), self.plan.data

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7 or not snap.port7ffd & 16:
            raise ValueError('Elevator Action patch expects the 128K snapshot with bank 0 at 0xC000 and ROM 1')      # not-address: a message
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Elevator Action dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        ram = bytearray(flat_of(snap))
        if not self.sprites:
            return
        self.make(low(lambda a: ram[a]))
        # made at start-up; a build with a colour map of its own carries them (none has one: a paint file goes through recolour())
        self.start_pictures = None if rc.entries(self.cmap) else recipe(self.plan)
        self.extra_banks = {HOOK_PAGE // 2: self.page + bytes(BANK - len(self.page)), PAT_BANK: self.pats}
        self.sites = []
        for a, new in self.new:                      # in the start file's place; the game moves them with its program
            self.sites.append((a - UP, bytes(ram[a - UP:a - UP + len(new)]), new))
            ram[a - UP:a - UP + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * BANK:(k + 1) * BANK]) for k in (1, 2, 3))


# ---------------------------------------------------------------------------------------------
# The Next side of the build
# ---------------------------------------------------------------------------------------------

class _Dma(dma.DMA):
    """The toolkit's DMA model, which has no port timing: the packets' two timing bytes (2 cycles a port) are taken off here."""
    timing = 0

    def feed(self, value):
        if self.timing:
            self.timing = 0
            if value != 2:
                raise dma.DMAError('port timing %02X' % value)
        elif not self.pending and value in (0x54, 0x50):
            self.timing = 1
            dma.DMA.feed(self, value - 0x40)
        else:
            dma.DMA.feed(self, value)


class Model(hooklib.NextModel):
    """The Next as the hooks see it: the patterns' pages at slot 5, clip window, palette; .dma_t the time DMA has held the processor."""

    def __init__(self, sim, patch, **kw):
        self.pats, self.held, self.pal, self.clip, self.bad, self.over = bytearray(patch.pats), None, {}, [], [], None
        hooklib.NextModel.__init__(self, sim, t_line=LINE_T, lines=311, **kw)
        self.blocks = _Dma(lambda a: sim.memory[a], self._dma_write, lambda p, v: self.write_port(self.R, p, v))

    def write_port(self, regs, port, value, *x):     # the DMA's port goes to the model that knows port timing, all else to the toolkit's
        if port & 255 == hwaddr.PORT_DMA:
            self.blocks.feed(value)
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def _dma_write(self, a, v):
        self.real += 5 / 8                           # clocks at 28 MHz in 3.5 MHz T: 5 a byte, as measured on a board (docs/DDMA.md)
        self.sim.memory[a] = v

    def nextreg(self, reg, v):
        m, half = self.sim.memory, BANK // 2
        if reg == hwaddr.NR_MMU0 + 5:
            if self.over is not None:                # a pattern page may have been written
                self.pats[self.over:self.over + half], self.over = m[WINDOW5:WINDOW5 + half], None
            if self.held is None and v != SLOT5:
                self.held = bytes(m[WINDOW5:WINDOW5 + half])
                if self.R[26]:
                    self.bad.append('a pattern page in place with interrupts on')
            if v == SLOT5:
                if self.held is not None:
                    m[WINDOW5:WINDOW5 + half], self.held = self.held, None
            elif v - 2 * PAT_BANK in (0, 1):
                self.over = (v - 2 * PAT_BANK) * half
                m[WINDOW5:WINDOW5 + half] = self.pats[self.over:][:half]
            else:
                self.bad.append('page %d at slot 5' % v)
        elif hwaddr.NR_MMU0 <= reg < hwaddr.NR_MMU0 + 8:
            self.bad.append('slot %d changed' % (reg - hwaddr.NR_MMU0))
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        elif reg == 0x40:
            self.palx = v
        elif reg == 0x41:
            self.pal[self.palx] = v
            self.palx += 1
        hooklib.NextModel.nextreg(self, reg, v)


W = 256 + 64                                         # not-address: a line of the layer: 32 pixels left and right of the screen
CLIPROW = sum(255 << 8 * (W - 1 - 32 - x) for x in range(256))
_ROWS, _B = {}, {}


def _patrow(b, flip, pal):
    """One line of a pattern -> (its 16 pixels as bytes palette * 16 + value, mask)."""
    k = b, flip, pal
    if k not in _ROWS:
        px = [n for q in b for n in (q >> 4, q & 15)]
        if flip:
            px.reverse()
        _ROWS[k] = (int.from_bytes(bytes(pal << 4 | n if n else 0 for n in px), 'big'), int.from_bytes(bytes(255 if n else 0 for n in px), 'big'))
    return _ROWS[k]


def layer(nx):
    """The sprites as shown: 192 lines, a byte a pixel."""
    out = [0] * 192
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        x, y = (a[0] | (a[2] & 1) << 8), a[1] - 32
        k, sh = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0), 8 * (W - 16 - x)
        if sh < 0:
            continue
        for r in range(max(0, Y0 - y), min(16, Y1 - y)):
            v, m = _patrow(bytes(nx.pattern[k + 8 * r:k + 8 * r + 8]), a[2] & 8, a[2] >> 4)
            if m:
                out[y + r] = out[y + r] & ~(m << sh) | v << sh
    return [r & CLIPROW for r in out]


ROW_AT = [((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) for y in range(192)]


def screen_rows(scr):
    return [int.from_bytes(scr[a:a + 32], 'big') for a in ROW_AT]


def _bits(m):
    """A mask of 255s, a byte a pixel -> a bit a pixel of the screen."""
    if m not in _B:
        _B[m] = sum(1 << 255 - x for x in range(256) if m >> 8 * (W - 1 - 32 - x) & 255)
    return _B[m]


class Show:
    """What must be on show, from the original's own calls: [(picture, palette, x, y)], back to front; the rectangles cleared since."""

    def __init__(self):
        self.cache = {}
        self.clear()

    def clear(self):
        self.figs, self.cuts = [], []

    def rows(self, q, pal, x):
        """-> {line: (value bytes, their mask, bits of ink, bits of body, bits of the game's mask)}"""
        k = id(q), pal, x
        if k not in self.cache:
            out = {}
            for (px, py), v in q.v.items():
                r = out.setdefault(py, [0, 0, 0, 0, 0])
                s = 8 * (W - 1 - 32 - x - px)
                if s >= 0:
                    r[0] |= (pal << 4 | v) << s
                    r[1] |= 255 << s
                if 0 <= x + px < 256 and v in (INK, INSIDE):
                    r[2 if v == INK else 3] |= 1 << 255 - x - px
            for px, py in q.msk:
                if 0 <= x + px < 256:
                    out.setdefault(py, [0, 0, 0, 0, 0])[4] |= 1 << 255 - x - px
            self.cache[k] = out
        return self.cache[k]

    def draw(self):
        """-> (the layer, bits: ink, body, any sprite pixel, cleared by a mask only, hidden by a trimmed mask) for 192 lines"""
        lay, ink, body, op, msk, odd = ([0] * 192 for _ in range(6))
        for q, pal, x, y in self.figs:
            if y >= 192:                             # below the window: no pixel of its own is on show
                continue
            for py, (v, m, i, b, g) in self.rows(q, pal, x).items():
                r = y + py
                if not Y0 <= r < Y1:
                    continue
                o = _bits(m)
                lay[r] = lay[r] & ~m | v
                odd[r] = (odd[r] | (ink[r] | body[r]) & g) & ~o
                ink[r], body[r], op[r], msk[r] = ink[r] & ~o | i, body[r] & ~o | b, op[r] | o, msk[r] | g
        for top, left, high, wide in self.cuts:        # pixels
            m = sum(255 << 8 * (W - 1 - 32 - x) for x in range(left, min(256, left + wide)))
            for r in range(top, min(192, top + high)):
                lay[r] &= ~m
                for q in (ink, body, op, msk, odd):
                    q[r] &= ~_bits(m)
        return [r & CLIPROW for r in lay], ink, body, op, msk, odd


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

NOTED = {FIG: 'figure', HEADS[0]: 'head on the stairs', HEADS[1]: 'tall head on the stairs', SHOT: 'shot', HIT: 'shot hits a wall', NUM: 'number on a door'}
KIND = {**NOTED, SHOW: 'copy', LAST: 'figure drawn', MADE: 'picture made', CLEAR: 'rectangle cleared', ROPE: 'rope over the agent', ROLL[0]: 'building up', ROLL[1]: 'building down'}
WATCH = set(KIND) | {ENTRY, RESTORE}


def flat64(M):
    return b''.join(bytes(M.memory[i]) for i in range(4)) if hasattr(M, 'memory') else bytes(M)


def word(M, a):
    return M[a] | M[a + 1] << 8


class Original:
    """The original's run: what must be on show at each copy, and its buffer."""

    def __init__(self, outline=True):
        self.outline, self.looks, self.figs, self.known, self.on, self.shows = outline, [], [], {}, Show(), 0
        self.rope, self.kept, self.count, self.free, self.wiped, self.halves = [], [], collections.Counter(), [], [], []

    def picture(self, *key):
        """A picture from the bytes the original draws, whatever the build's tables say."""
        if key not in self.known:
            kind, a, b = key
            self.known[key] = (masked(a, b, self.outline) if kind == 'figure' else number(a) if kind == 'number' else
                               Picture(DOT, None, self.outline) if kind == 'dot' else Picture(bits(a, 2 if kind == 'head' else 1), None, self.outline))
        return self.known[key]

    def wipe(self):
        """The kept shots, hits and numbers whose cells got the scenery back are gone. A hit goes when a part of it does and a number
        when all of it does: the original leaves the rest standing, half a cross or half a number."""
        left, spots = [], collections.Counter((f[2], f[3]) for f in self.kept if f[1] == 3)
        for f in self.kept:
            if f[1] == 3 and spots[f[2], f[3]] > 1:  # two shots in one spot: the original's XOR takes both away, the build shows one
                self.free.append((f[2], f[3]))
            ink = {((f[2] + x) // 8, (f[3] + y) // 8) for x, y in f[0].ink}
            gone = {(x, y) for x, y in ink for row, col in self.wiped if row <= y < row + 4 and col <= x < col + 3}           # not-address: rows, columns
            if not gone or f[1] in (4, 5) and gone != ink:
                left.append(f)
            if gone and gone != ink:                 # and stays so until he is up again
                self.halves.append((f[2], f[3]))
        self.free += self.halves
        self.count['gone'] += len(self.kept) - len(left)
        self.kept = left

    def event(self, pc, sim):
        M, R = sim.memory, sim.registers
        self.count[pc] += 1
        rd = lambda a, n: bytes(M[a + i] for i in range(n))
        row, col = R[4] - 256 * (R[4] > 127), R[5]
        if pc == RESTORE:
            self.wiped.append((M[DRAWN + 1] - 256 * (M[DRAWN + 1] > 127), M[DRAWN]))
        elif pc == FIG:
            bc = R[2] << 8 | R[3]
            pal = 0 if bc == word(M, AGENT) else 2 if bc == FIGURES + PIC_N * HUNDRED else 1
            mask, n = word(M, MASK), (bc - FIGURES) // PIC_N
            own = MADE_MASK if bc == MADE_INK else bc + MASKS.get(n, MASK_AT)
            if mask != own:                          # lying down, getting up or landing, the agent is drawn once with another picture's mask: the build shows him whole
                mask = own
                self.free.append((8 * col, 8 * row))
            self.figs.append([self.picture('figure', rd(bc, PIC_N), rd(mask, PIC_N)), pal, 8 * col, 8 * row])
        elif pc in HEADS:
            self.figs.append([self.picture('head', rd(R[2] << 8 | R[3], 32 if pc == HEADS[0] else 48), None), 0, 8 * col, 8 * row])
        elif pc in (SHOT, HIT):
            low_, ix = M[(R[8] << 8 | R[9]) + 5], R[6] << 8 | R[7]
            q = self.picture('dot', None, None) if pc == SHOT else self.picture('hit', rd(ix, 8), None)
            y = 8 * row + ((2 if low_ else 6) if pc == SHOT else 0 if low_ else 3)
            self.figs.append([q, 3, 8 * col, y])
        elif pc == NUM:
            self.figs.append([self.picture('number', rd(NUMBER, 16), None), 4 + (self.shows // 3 & 1), 8 * col, 8 * row])
        elif pc in ROLL:
            for f in self.figs + self.kept:
                f[3] += -8 if pc == ROLL[0] else 8
        elif pc == ROPE:
            self.rope = [(8 * R[4], 8 * R[5], 8, 8)]
        elif pc == CLEAR:
            if R[2] >= 24:                           # not-address: the whole screen
                self.on.clear()
                self.figs = []
            else:
                g = R[3] == 3                        # not-address: columns: the agent's own place: his outline goes with him
                self.on.cuts.append((8 * R[4] - g, 8 * R[5] - g, 8 * R[2] + 2 * g, 8 * R[3] + 2 * g))
            self.looks.append((pc, [tuple(f) for f in self.on.figs], list(self.on.cuts), None, [], False))
        elif pc == SHOW:
            if word(M, R[12]) == DROPPED:   # the original leaves shots and numbers where they are, and draws spies and agent over them
                self.wipe()
                for f in self.kept:
                    if f[1] >= 4:                    # the number goes on flashing
                        f[1] = 4 + (self.shows // 3 & 1)
                self.figs = [list(f) for f in self.kept] + self.figs
            else:
                self.halves, self.kept = [], [list(f) for f in self.figs if f[1] >= 3]
            self.on.clear()
            self.on.figs, self.figs = [tuple(f) for f in self.figs], []
            self.shows += 1
            k = BUFFER - SCREEN
            self.on.cuts, self.rope, self.wiped = self.rope, [], []
            self.looks.append((pc, list(self.on.figs), list(self.on.cuts), zlib.compress(bytes(M.memory[1][k:k + 6912]), 1), self.free, word(M, R[12]) == DROPPED))     # not-address: a screen's bytes
            self.free = []


class Build:
    """The build's hooks, run at the sites of the patched game's replay from the same state as the original's code."""

    def __init__(self, patch):
        from .sk import rw_simulator
        self.patch, self.y, sim = patch, patch.syms, rw_simulator()
        self.o, self.b = sim(bytearray(65536), {}), sim(bytearray(65536), {})
        self.o.set_tracer(self)
        self.nx = Model(self.b, patch)
        self.low = bytes(_rom()[:CODE])
        self.b.memory[:BANK] = self.low + patch.page
        self.o.memory[:BANK] = _rom()
        self.new = {a: (bytes(o), n) for (a, _n), (_a, o, n) in zip(patch.new, patch.sites)}
        self.extra, self.hooks_t, self.worst = 0, collections.Counter(), collections.Counter()
        self.fixed = [(CODE, NOTES), (PICS, KEPT), (KEPT + 64, CODE + BANK // 2)]          # not-address: 16 notes
        at = patch.setup_call
        keep = bytes(self.b.memory)
        self.b.memory[at:at + len(patch.stub_extra)] = patch.stub_extra
        hooklib.call(self.b, at, {12: 0xFFF0})       # not-address: any stack
        self.b.memory[BANK:] = keep[BANK:]

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, *a):
        pass

    def setup_ok(self):
        want, n = palette(self.patch.look), self.nx
        return ([n.pal.get(i) for i in range(len(want))] == list(want) and n.clip == [0, 255, Y0, Y1 - 1] and n.nr.get(0x15) == 1
                and n.nr.get(0x4B) == 0 and not n.bad)

    def both(self, pc, sim, speed=0):
        """The site's code of the original and the build's -> [differences]"""
        o, b, f = self.o, self.b, []
        mem, R0 = flat64(sim.memory), list(sim.registers)
        end = {FIG: FIG + 3, LAST: FIGDONE, HEADS[0]: HEADS[0] + 3, HEADS[1]: HEADS[1] + 3, SHOW: SHOW + 3, MADE: MADE + 3, SHOT: STORES[0] + 5, HIT: STORES[2] + 5,
               NUM: STORES[6] + 1, CLEAR: SCREENPLACE, ROPE: ROPE + 3, ROLL[0]: ROLL[0] + 3, ROLL[1]: ROLL[1] + 3, ENTRY: FIGDONE}[pc]
        more = {CLEAR: SETTLE, SHOW: SETTLE}.get(pc, 0)
        fast = b.memory[self.fast]
        o.memory[BANK:] = b.memory[BANK:] = mem[BANK:]
        for a, (old, new) in self.new.items():
            o.memory[a:a + len(old)] = old
            if a not in self.left:
                b.memory[a:a + len(new)] = new
        t = []
        for s in (o, b):
            R = s.registers
            keep = R[25]
            R[:len(R0)] = R0
            R[25] = keep
            if s is b:
                self.nx.t_last = keep
                if not (pc == LAST and fast):
                    self.nx.set_speed(speed)
                t0 = self.nx.now()
            n, m, ops = 0, s.memory, s.opcodes
            while R[24] != end or not n:
                if pc == HIT and R[24] == HITOUT and not R[1] & 1:
                    break                            # its lower half is under the window: RET NC
                ops[m[R[24]]]()
                n += 1
                if n > 400000:                       # not-address: instruction budget
                    return ['%s did not come back' % ('the build' if s is b else 'the original')]
            t.append(self.nx.now() - t0 if s is b else (R[25] - keep) / (1, 2, 4, 8)[speed])
            for n in range(more):
                ops[m[R[24]]]()
        d = t[1] - t[0]
        self.extra += d
        self.worst[KIND.get(pc) or 'whole figure'] = max(self.worst[KIND.get(pc) or 'whole figure'], int(d))
        self.hooks_t[KIND.get(pc) or 'whole figure'] += int(d)
        ro, rb = o.registers, b.registers
        dead = {FIG: (6, 7), HEADS[0]: (0, 1, 6), HEADS[1]: (0, 1, 6), LAST: (0, 1), ENTRY: (0, 1), SHOT: (1,), HIT: (1, 17), NUM: (1,)}.get(pc, ())       # the place, loaded behind the site or in the ROM on purpose; the last byte drawn
        bad = [k for k in CMP if ro[k] != rb[k] and k not in dead]
        if bad:
            f.append('registers %s' % [(k, '%02X/%02X' % (ro[k], rb[k])) for k in bad][:6])
        if pc == LAST and fast:
            speed = b.memory[V_PTR + 3] & 3          # not-address: asm V_FSPD
        if self.nx.nr[7] & 3 != speed and not (pc == FIG and b.memory[self.fast]):
            f.append('the speed is not given back')
        if self.nx.held is not None or self.nx.bad:
            f.append('a page: %s' % self.nx.bad[:2])
            self.nx.nextreg(hwaddr.NR_MMU0 + 5, SLOT5)
            del self.nx.bad[:]
        b.memory[:CODE] = self.low                   # figures land there: it is ROM
        if any(b.memory[u:v] != self.patch.page[u - CODE:v - CODE] for u, v in self.fixed):
            f.append('the hook page\'s code or tables changed')
        x, z = bytearray(o.memory[BANK:]), bytearray(b.memory[BANK:])
        for a, (old, _new) in self.new.items():
            x[a - BANK:a - BANK + len(old)] = z[a - BANK:a - BANK + len(old)] = old
        if pc in (ENTRY, LAST, SHOT, HIT, NUM) and b.memory[BUFFER:BUFFER + 6912] != mem[BUFFER:BUFFER + 6912]:       # not-address: a screen's bytes
            f.append('a figure is drawn into the buffer')
        if pc in (ENTRY, LAST, SHOT, HIT, NUM):                      # the figure is in the original's buffer only
            z[BUFFER - BANK:BUFFER - BANK + 6912] = x[BUFFER - BANK:BUFFER - BANK + 6912]        # not-address: a screen's bytes
        if pc == SHOW:                               # the build's screen is the buffer's picture: compare() looks at it
            z[:6912] = x[:6912]                      # not-address: a screen's bytes
        s = ro[12]
        z[s - DEAD - BANK:s - BANK] = x[s - DEAD - BANK:s - BANK]
        if z != x:
            f.append('memory differs: %s' % ' '.join('%04X' % (k + BANK) for k in range(len(x)) if x[k] != z[k])[:60])
        if b.memory[V_FULL]:
            f.append('no sprite, pattern or picture for a figure')
            b.memory[V_FULL] = 0
        return f
    fast, left = V_PTR + 4, ()                       # not-address: asm V_FAST


HITOUT = STORES[2] - 9                               # not-address: the RET NC between a hit's two halves
DEAD = 40                                            # not-address: dead stack below SP


def compare(nx, on, want, m, c, near):
    """The sprite layer against the model; at a copy the build's screen with it against the original's buffer -> [faults]"""
    f = []
    lay, ink, body, op, msk, odd = on.draw()
    got = layer(nx)
    if got != lay:
        y = next(y for y in range(192) if got[y] != lay[y])
        d = got[y] ^ lay[y]
        x = next(x for x in range(W) if d >> 8 * (W - 1 - x) & 255) - 32
        f.append('the sprites are not the model\'s: line %d, column %d: %02X, wanted %02X' % (
            y, x, got[y] >> 8 * (W - 33 - x) & 255, lay[y] >> 8 * (W - 33 - x) & 255))
    if want is None:
        return f
    wall = PAPERS[m[WALL] >> 3 & 7]
    if any(nx.pal.get(16 * k + e) != wall for k in range(4) for e in (INSIDE, RING)):
        f.append('the outline and inside have not the colour of the walls')
    c['pictures with the outline in the walls\' colour'] += 1
    O, B, clean = screen_rows(want), screen_rows(bytes(m[SCREEN:SCREEN + 6144])), screen_rows(bytes(m[BUFFER:BUFFER + 6144]))      # not-address: a screen's bytes
    if B[Y0:] != clean[Y0:] or m[ATTR + 64:ATTR + 768] != m[BUFFER + 6144 + 64:BUFFER + 6912]:      # not-address: the colour cells of rows 2 to 23
        f.append('the buffer is not on the screen')
    cells = {(q[2] // 8 + i, q[3] // 8) for q in on.figs if q[1] in (4, 5) for i in (0, 1)}
    c['visible colour cells checked'] += 704         # not-address: cells of rows 2 to 23
    for a in range(64, hwaddr.ATTR_SIZE):
        if want[6144 + a] != m[ATTR + a]:            # not-address: the colour cells of rows 2 to 23
            if (a & 31, a >> 5) in cells or (want[6144 + a], m[ATTR + a]) == (BLUE, YELLOW_ROPE):      # not-address: a number's cells, the agent's on the rope
                c['visible colour cells the original gives a figure'] += 1
            else:
                f.append('a colour cell differs: %d, %d' % (a >> 5, a & 31))
                c['visible colour cells with a figure\'s colour'] += 1
                break
    for y in range(Y0, 192):
        bad = (ink[y] & ~O[y] | body[y] & O[y]) & ~odd[y] | (O[y] ^ B[y]) & ~op[y] & ~msk[y] | msk[y] & ~op[y] & O[y]
        c['figure pixels compared'] += (ink[y] | body[y]).bit_count()
        if bad and not bad & ~near[y]:
            c['pixels of XORed shots over figures or numbers, and of a spy left behind his 100: the original\'s own faults (report)'] += bad.bit_count()
            continue
        if bad:
            f.append('a pixel differs from the original\'s: line %d, column %d (ink wanted %d, seen %d)' % (
                y, 255 - bad.bit_length() + 1, bool(ink[y] & bad), bool(O[y] & bad)))
            break
    return f


class Twin:
    """The patched game's run beside the original's looks."""

    def __init__(self, patch, orig, c, ex, speed=None):
        self.build, self.orig, self.c, self.ex, self.k = Build(patch), orig, c, ex, 0
        self.on, self.pass_t, self.speed, self.frame, self.skip, self.old, self.last = Show(), 0, speed, 0, 0, [[], [], []], []
        self.nearby, self.scraps = [0] * 192, []
        if not self.build.setup_ok():
            self.fail('the start-up set another palette or window')

    def fail(self, why, *info):
        self.c[why.split(':')[0] + '!'] += 1
        if len(self.ex) < 24 and sum(1 for e in self.ex if e[0][:24] == why[:24]) < 3:
            self.ex.append((why, self.frame) + info)

    def near(self, figs, free):
        """Bits of the cells round the shots, hits and numbers of this copy and the two before it."""
        self.old = self.old[1:] + [[(q[2] // 8, q[3] // 8) for q in figs if q[1] in (3, 4, 5)]]
        out = [0] * 192
        self.scraps += [(p[2], p[3]) for p in self.last if p[1] == 1 and not any(q[1] == 1 and abs(q[2] - p[2]) < 17 and abs(q[3] - p[3]) < 9 for q in figs)
                        and any(q[1] in (4, 5) and abs(q[2] - p[2]) < 17 and 0 <= q[3] - p[3] < 32 for q in figs)]       # kicked down: the original leaves scraps of him round the points
        spies = [p for p in self.last if p[1] == 1]  # a spy who turned into his 100: the original leaves him behind it for one pass
        for x, y in free + [(q[2], q[3]) for q in figs if q[1] == 2 and any(p[2] == q[2] and abs(p[3] - q[3]) < 9 for p in spies)]:
            for r in range(max(0, y - 8), min(192, y + 40)):
                out[r] |= (1 << 256 - x) - 1 & ~((1 << max(0, 232 - x)) - 1)
        self.last = figs
        for l in self.old:
            for x, y in l:
                w = ((1 << 256) - 1 >> max(0, 8 * x - 8)) & ~((1 << 256) - 1 >> min(256, 8 * x + 24))
                for r in range(max(0, 8 * y), min(192, 8 * y + 16)):
                    out[r] |= w
        return out

    def event(self, pc, sim):
        c, b = self.c, self.build
        if pc == RESTORE:
            return
        if pc == ENTRY:                              # a whole figure, one in twenty: the time of its drawing too
            c['figures begun'] += 1
            if c['figures begun'] % 20 == 1:
                keep = bytes(b.b.memory[CODE:BANK]), b.extra
                for w in b.both(pc, sim):
                    self.fail('whole figure: %s' % w)
                b.b.memory[CODE:BANK], b.extra = keep
                c['whole figures'] += 1
            return
        c['event: ' + KIND[pc]] += 1
        was, t = b.extra, sim.registers[25]
        for w in b.both(pc, sim, (self.speed or (lambda: 0))()):
            self.fail('%s: %s' % (KIND[pc], w))
        if pc == SHOW:
            more = b.extra - was
            c['copy: the picture is ready, line of the beam, worst (report)'] = max(c['copy: the picture is ready, line of the beam, worst (report)'],
                                                                                 int((t % FRAME_T + more) / LINE_T))
            if t % FRAME_T + more > TOP * LINE_T:
                self.fail('the beam is in the window before the picture is ready', int(t % FRAME_T + more))
        if pc in ROLL:                               # they move with the building
            self.scraps = [(x, y + (8 if pc == ROLL[1] else -8)) for x, y in self.scraps if -32 < y < 192]
        elif pc == CLEAR and sim.registers[2] >= 24:                                 # not-address: the whole screen
            self.scraps = []
        if pc not in (SHOW, CLEAR):
            return
        c['most sprites (report)'] = max(c['most sprites (report)'], b.b.memory[V_LAST])
        if self.k >= len(self.orig.looks):
            return
        want = self.orig.looks[self.k]
        self.k += 1
        if want[0] != pc:
            return self.fail('the patched game took another way', '%04X' % pc, '%04X' % want[0])
        self.nearby = near = self.near([] if want[5] else want[1], want[4])          # shots that only stand there must be the original's to the pixel
        if self.scraps and want[3]:                  # his ink, and the holes his body leaves in the door; the build has the clean scenery
            O, B = screen_rows(zlib.decompress(want[3])), screen_rows(bytes(b.b.memory[SCREEN:SCREEN + 6144]))         # not-address: a screen's bytes
            for x, y in self.scraps:
                for r in range(max(0, y - 1), min(192, y + 33)):
                    near[r] |= ((1 << 256) - 1 >> max(0, x - 1)) & ~((1 << 256) - 1 >> min(256, x + 25)) & (O[r] ^ B[r])
            c['pictures with scraps of a kicked spy in the original (report)'] += 1
        if want[5]:                                  # but for a shot on scenery ink: the original's XOR makes a hole of it, the build shows the shot
            O, B = screen_rows(zlib.decompress(want[3])), screen_rows(bytes(b.b.memory[SCREEN:SCREEN + 6144]))         # not-address: a screen's bytes
            for q in want[1]:
                for r in range(max(0, q[3]), min(192, q[3] + 8)) if q[1] == 3 else ():
                    near[r] |= ((1 << 256) - 1 >> max(0, q[2])) & ~((1 << 256) - 1 >> min(256, q[2] + 8)) & B[r] & ~O[r]
        if self.k <= self.skip:
            return
        self.on.figs, self.on.cuts = want[1:3]
        for w in compare(b.nx, self.on, want[3] and zlib.decompress(want[3]), b.b.memory, c, near):
            self.fail('%s: %s' % (KIND[pc], w))
        c['pictures compared'] += 1
        c['figures shown'] += len(want[1])


def data_patches(patch, M, up=0):
    """What the replay of the patched game runs with: figures onto the ROM, stores as compares; the hooks run beside it. up: the
    program has been moved already."""
    for (_a, _new), (at, _old, new) in zip(patch.new, patch.sites):      # where the start file has them: the game moves them
        a = at + UP
        if a in HEADS:
            new = b'\xCD' + patch.syms['d4rom'].to_bytes(2, 'little')
        if a in MOVES + STORES + HEADS + (ROPE_COLOUR,) and new != _old:
            at += up
            M.memory[at // BANK][at % BANK:at % BANK + len(new)] = new
    M.memory[0][CODE:CODE + 64] = patch.page[:64]    # not-address: d4rom, first in the page


def interiors(patch):
    return {a + UP + k for a, old, _new in patch.sites for k in range(1, len(old))}


SETTLED = 4                                          # not-address: frames after which the original's own slow copy is through


class Stills:
    """The frames in which the game brings no new picture: what the original's screen shows there, and the build beside it."""

    def __init__(self, o):
        self.o, self.frames, self.n, self.since, self.last, self.seen = o, [], 0, 0, [None, None], None

    @staticmethod
    def screen(sim):
        return bytes(sim.memory.memory[1][:6912])    # not-address: a screen's bytes

    def original(self, sim):
        self.since = 0 if len(self.o.looks) != self.n else self.since + 1
        self.n, q = len(self.o.looks), None
        if self.since >= SETTLED and self.n:
            q = self.screen(sim)
            if q != self.last[0]:
                self.last = [q, zlib.compress(q, 1)]
            q = self.last[1]
        self.frames.append(q)

    def build(self, tw, k, sim):
        want = self.frames[k] if k < len(self.frames) else None
        if want is None or tw.k <= tw.skip:
            return
        tw.c['frames without a new picture compared'] += 1
        now = self.screen(sim)
        if (want, now, tw.k) == self.seen:
            return
        self.seen = want, now, tw.k
        _lay, ink, body, op, msk, odd = tw.on.draw()
        if layer(tw.build.nx) != _lay:
            tw.fail('still frame: the sprites are not the model\'s')
        O, B = screen_rows(zlib.decompress(want)), screen_rows(now)
        for y in range(Y0, 192):
            bad = ((ink[y] & ~O[y] | body[y] & O[y]) & ~odd[y] | (O[y] ^ B[y]) & ~op[y] & ~msk[y] | msk[y] & ~op[y] & O[y]) & ~tw.nearby[y]
            if bad:
                return tw.fail('still frame: a pixel differs from the original\'s: line %d, column %d' % (y, 255 - bad.bit_length() + 1))


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples[, states]); failures end in '!'."""
    c, ex, states, inside = collections.Counter(), [], [], interiors(patch)
    if not patch.sites:
        raise ValueError('verify needs an applied patch')
    o, fr = Original(patch.outline), [0]

    def on_pc(pc, sim):
        if pc in inside:
            if fr[0] > MOVED_BY_FRAME:
                c['jump into a patched instruction!'] += 1
            return
        o.event(pc, sim)
        if collect and pc == SHOW and len(o.on.figs) > 2 and fr[0] > 700 * (len(states) + 1) and len(states) < collect:     # not-address: frames
            states.append(capture(sim))

    def frame(sim):
        fr[0] += 1
        stills.original(sim)
    stills = Stills(o)
    n, err = replay(rzx_path, WATCH | inside, on_pc, stop, frame)
    if err:
        c['the recording does not replay!'] += 1
        ex.append(str(err)[:100])
    tw = Twin(patch, o, c, ex)

    def on_pc2(pc, sim):
        if pc in WATCH:
            tw.event(pc, sim)

    def frame2(sim):
        stills.build(tw, tw.frame, sim)
        tw.frame += 1
        if progress and tw.frame % 1000 == 0:
            progress(tw.frame, c)
        if sum(v for k, v in c.items() if k.endswith('!')) > 60:
            raise _Enough
    try:
        n2, err = replay(rzx_path, WATCH, on_pc2, stop, frame2, lambda sim: data_patches(patch, sim.memory))
        if err:
            c['the patched game does not replay!'] += 1
            ex.append(str(err)[:100])
        elif n2 != n or tw.k != len(o.looks):
            c['the patched game showed another number of pictures!'] += 1
    except _Enough:
        pass
    c['frames'] = tw.frame
    if not c['pictures compared'] or not c['figure pixels compared']:
        c['nothing verified!'] += 1
    times(tw, c)
    return (c, ex, states) if collect else (c, ex)


def times(tw, c):
    for k, v in tw.build.worst.items():
        c['T more than the original, worst: %s (report)' % k] = v
        c['T more than the original, mean: %s (report)' % k] = tw.build.hooks_t[k] // max(1, c['event: ' + k] or c['whole figures'])


MOVED_BY_FRAME = 200                                 # not-address: the program lies in its place by this frame of the recording


class _Enough(Exception):
    pass


def replay(path, pcs, on_pc, stop=None, frame=None, prepare=None):
    """rzx.trace for a changed game: prepare(simulator) runs before the first instruction. -> (frames, None or the desync message)"""
    import types
    from skoolkit import SkoolKitError, rzxplay as rp
    from . import sk
    blocks = rp.parse_rzx(path)
    while blocks and not isinstance(blocks[-1].obj, rp.InputRecording):
        blocks.pop()
    ctx = rp.RZXContext(None)
    total = sum(len(b.obj.frames) for b in blocks if isinstance(b.obj, rp.InputRecording))
    ctx.total_frames = min(stop or total, total)
    ctx.tracefile = types.SimpleNamespace(write=lambda s: None)
    todo = [prepare]

    def hook(_tf, context, _fc, pc):
        if todo:
            (todo.pop() or (lambda sim: None))(context.simulator)
        if pc in pcs:
            on_pc(pc, context.simulator)
    if frame:
        ctx.screen = types.SimpleNamespace(draw=lambda *a: (frame(ctx.simulator), True)[1])
    opts = types.SimpleNamespace(cmio=False, python=False, quiet=True, stop=stop or 0, force=False)
    try:
        with sk.replay_hook(hook):
            for b in blocks:
                rp.process_block(b.obj, opts, 0, ctx)
                if ctx.stop:
                    break
    except SkoolKitError as e:
        return ctx.frame_count, str(e)
    return ctx.frame_count, None


def capture(sim):
    M = sim.memory
    return [bytes(b) for b in M.banks], M.o7ffd, list(sim.registers)




# ---------------------------------------------------------------------------------------------
# Forced scenes: what the recording does not reach, played by both games from one state of it
# ---------------------------------------------------------------------------------------------

LEFT, RIGHT, UPKEY, DOWN, FIRE = (0xDFFE, 2), (0xDFFE, 1), (0xFBFE, 1), (0xFDFE, 1), (0x7FFE, 2)       # not-address: half-row ports: O P Q A, SYMBOL SHIFT
QUIET = 4                                            # not-address: copies before the build's buffer is clean of the state's own figures


class Player:
    """The ports: a key schedule {frame: (Kempston bits, half-row port and bit of each key)}, held to the next entry."""

    def __init__(self, sched, M):
        self.sched, self.M, self.now = sched, M, (0, ())

    def frame(self, n):
        self.now = self.sched.get(n, self.now)

    def read_port(self, regs, port):
        if port & 1:
            return self.now[0] if port & 0xE0 == 0 else 255
        v = 255
        for k in self.now[1]:
            p, bit = k
            if not port >> 8 & ~p >> 8 & 255:        # the half-row's line is low
                v &= ~bit
        return v

    def write_port(self, regs, port, value, *a):
        if port & 0x8002 == 0:                       # not-address: the paging port's decoding
            self.M.out7ffd(value)


def play(state, pokes, sched, frames, on_pc, prepare=None, frame=None):
    """Run a state for so many frames, 128K timing without memory waits; on_pc(pc, simulator) before the watched instructions."""
    from skoolkit import CSimulator
    from skoolkit.pagingtracer import Memory
    from skoolkit.simulator import Simulator
    from . import sk
    banks, o7, regs = state
    M = Memory([bytearray(b) for b in banks], o7)
    M.convert()
    sim = (CSimulator or Simulator)(M, config={'frame_duration': FRAME_T, 'int_active': 0})
    R = sim.registers
    for k in range(min(len(R), len(regs))):
        R[k] = regs[k]
    P = Player(sched, M)
    sim.set_tracer(P)
    for a, v in pokes:
        M[a] = v
    if prepare:
        prepare(sim)

    last = [None]

    def hook(_n, pc):
        if pc in WATCH and last[0] != (pc, R[25]):   # once an instruction, also where two runs of the simulator meet
            last[0] = pc, R[25]
            on_pc(pc, sim)
    end = FRAME_T
    for n in range(frames):
        P.frame(n)
        while R[25] < end:
            pc = sk.exec_frame(sim, 32, None, hook)
        end += FRAME_T
        while R[26]:
            if M[pc] == 0x76:                        # not-address: HALT
                R[24] = R[24] + 1 & 0xFFFF
                pc = 0
            if sim.accept_interrupt(R, M, pc) is not False:
                break
            pc = sk.exec_frame(sim, 1, None, hook)
        if frame:
            frame(n)
    return sim


def randomly(seed, frames):
    """Keys held for a while."""
    r, out, n = random.Random(seed), {}, 0
    while n < frames:
        out[n] = (0, tuple(k for k in (LEFT, RIGHT, UPKEY, DOWN, FIRE) if r.random() < .3))
        n += r.randrange(4, 40)
    return out


SCENES = {                                            # what is forced, the keys, frames, the recording's state (None: any), 1: a hit must go with the scenery
    'agent hit': ([(S('local.agent.hit'), 1)], {0: (0, ())}, 400, None, 0),
    'last life': ([(S('local.agent.hit'), 1), (S('local.lives'), 0x31)], {0: (0, ())}, 500, None, 0),       # not-address: the digit 1
    'random keys': ([], randomly(5, 600), 600, None, 0),
    'more random keys': ([], randomly(11, 600), 600, None, 0),
    'shot three times, standing still': ([], {0: (0, ())}, 2500, 1, 1),
    'shot under other shots': ([], randomly(22, 2500), 400, 0, 1),
    'shot before a red door': ([], randomly(24, 2500), 600, 2, 0),
    'shot in a lift': ([], randomly(22, 2500), 1300, 1, 1),
    'the last life by a shot': ([(S('local.lives'), 0x31)], {0: (0, ())}, 500, 1, 1),                       # not-address: the digit 1
    'the yellow walls of rounds 3 and 4': ([(WALL, 0x71)], randomly(7, 120), 120, None, 0),                  # not-address: colour bytes
    'the green walls of rounds 5 and 6': ([(WALL, 0x61)], randomly(8, 120), 120, None, 0),                   # not-address: colour bytes
    'the magenta walls of rounds 7 and 8': ([(WALL, 0x59)], randomly(9, 120), 120, None, 0),                 # not-address: colour bytes
}


def scene(patch, state, name, speed=None, frames=None):
    """Both games through one forced scene. -> (Counter, examples)"""
    pokes, sched, n = SCENES[name][:3]
    n = frames or n
    c, ex = collections.Counter(), []
    o = Original(patch.outline)
    stills, run = Stills(o), [None]
    play(state, pokes, sched, n, o.event, lambda sim: run.__setitem__(0, sim), lambda _k: stills.original(run[0]))
    tw = Twin(patch, o, c, ex, speed)
    tw.skip = QUIET

    def tick(k):
        tw.frame = k
        stills.build(tw, k, run[0])

    def prepare(sim):
        run[0] = sim
        data_patches(patch, sim.memory, UP)
    play(state, pokes, sched, n, tw.event, prepare, tick)
    c['kept hits and shots gone with the scenery'] = o.count['gone']
    if tw.k != len(o.looks):
        tw.fail('another number of pictures', tw.k, len(o.looks))
    return c, ex


STACK = 0x5F20                                       # not-address: a place in the game's stack


class _At:
    """A machine to enter a hook with: a captured state and a few registers."""

    def __init__(self, state):
        from skoolkit.pagingtracer import Memory
        self.memory = Memory([bytearray(b) for b in state[0]], state[1])
        self.memory.convert()
        self.registers = list(state[2])


def direct_cases(patch, state, full=True):
    """Every picture at every kind of place, through the hooks, against the model made from the bytes the original draws."""
    out, tw_ex = collections.Counter(), []
    b, o, m = Build(patch), Original(patch.outline), _At(state)
    M, R = m.memory, m.registers
    n = [0]

    def copy_and_look(label):
        n[0] += 1
        R[24] = SHOW
        R[25] = 0
        o.event(SHOW, m)
        f = b.both(SHOW, m, n[0] % 4)
        if layer(b.nx) != o.on.draw()[0]:
            f.append('the sprites are not the model\'s')
        out[label + ('!' if f else '')] += 1
        if f and len(tw_ex) < 6:
            tw_ex.append(label)
            out['  %s: %s' % (label, str(f[:2])[:200])] += 1

    def at(pc, row, col, **k):
        R[24], R[4], R[5] = pc, row & 255, col
        for a, v in k.items():
            i = {'bc': 2, 'hl': 6, 'ix': 8}[a]
            R[i], R[i + 1] = v >> 8, v & 255
        if pc in (HIT, NUM):                         # what the game has pushed round the place
            for k_ in (0, 1):
                M[STACK + k_] = R[6 + 1 - k_] if pc == HIT else R[4 + 1 - k_]
            R[12] = STACK
        o.event(pc, m)
        fl = b.both(pc, m, n[0] % 4 if pc != FIG else 0)
        if fl:
            out['a note!'] += 1
            out['  %04X: %s' % (pc, str(fl[:2])[:200])] += 1
        b.b.memory[Build.fast] = 0
        b.nx.set_speed(0)

    def put(a, v):
        M[a], M[a + 1] = v & 255, v >> 8
    def spy(k, row, col):
        put(AGENT, 0)
        put(MASK, FIGURES + PIC_N * SPIES[k] + MASK_AT)
        at(FIG, row, col, bc=FIGURES + PIC_N * SPIES[k])
    spots = ((4, 3), (12, 17), (20, 27), (-2, 9), (22, 0), (31, 28))      # not-address: rows, columns
    for k in AGENTS + SPIES + (HUNDRED,):
        a = FIGURES + PIC_N * k
        for row, col in spots[:6 if full else 2]:
            put(MASK, a + MASKS.get(k, MASK_AT))
            put(AGENT, a if k in AGENTS else 0)
            at(FIG, row, col, bc=a)
            copy_and_look('hundred' if k == HUNDRED else 'agent' if k in AGENTS else 'spy')
    for src in (0, 1, 2, 6, 7, 8):                   # the made pictures, by the original's own routine
        for side, shift in ((1, 2), (1, 4), (1, 6), (1, 8), (0, 248), (0, 250), (0, 252), (0, 254)):
            if side != (src < 3):
                continue
            put(SIDE, side)
            M[SHIFT], M[SIDE] = shift, side
            s = b.o
            s.memory[BANK:] = flat64(M)[BANK:]
            for a, (old, _new) in b.new.items():
                s.memory[a:a + len(old)] = old
            hooklib.call(s, MADE - 9, {6: (HALVES + 64 * src) >> 8, 7: (HALVES + 64 * src) & 255, 12: 0x5F30})       # not-address: the routine's start, any stack
            for a in (MADE_INK, MADE_MASK):
                for i in range(PIC_N):
                    M[a + i] = s.memory[a + i]
            put(AGENT, MADE_INK)
            put(MASK, MADE_MASK)
            R[24], R[6], R[7] = MADE, (HALVES + 64 * src + 64) >> 8, (HALVES + 64 * src + 64) & 255                  # not-address: its end
            out['a note!'] += bool(b.both(MADE, m))
            at(FIG, 7, 13, bc=MADE_INK)
            copy_and_look('made picture')
    for k in range(6):
        at(HEADS[0], 10, 12 + k, bc=HEAD2 + 32 * k)
        copy_and_look('head')
    for a in (HEAD3, HEAD3B, HEAD3B + 64):
        at(HEADS[1], 11, 5, bc=a)
        copy_and_look('head')
    for low_ in (0, 1):
        M[SHOTS + 5] = low_
        for row in (2, 13, 23):
            at(SHOT, row, 9, ix=SHOTS)
            for k in (0, 1):
                at(HIT, row, 15 + k, hl=HITS + 8 * k, ix=SHOTS)
            copy_and_look('shots')
    for row in (3, 15):
        for _ in range(4):
            at(NUM, row, 20)
            copy_and_look('number')
    for pc, row in ((ROLL[0], 9), (ROLL[1], 9)):
        spy(0, row, 9)
        at(SHOT, row, 20, ix=SHOTS)
        at(pc, 0, 0)
        copy_and_look('building moves')
    for rect in ((12, 10, 3, 11), (11, 8, 4, 3), (9, 9, 1, 1), (0, 0, 24, 32)):        # not-address: rows, columns
        for k, (row, col) in enumerate(((11, 8), (10, 12), (13, 19), (9, 9))):
            spy(k, row, col)
        copy_and_look('rectangle cleared')
        R[2], R[3] = rect[2], rect[3]
        at(CLEAR, rect[0], rect[1])
        bad = layer(b.nx) != o.on.draw()[0]
        out['rectangle cleared' + ('!' if bad else '')] += 1
    for k in range(4):                               # the GAME OVER box is cleared as two rectangles: a figure across the seam is cut twice
        spy(k, 11, 17 + k)
        copy_and_look('two rectangles')
        for rect in ((12, 10, 3, 11), (15, 10, 4, 11)):                              # not-address: rows, columns
            R[2], R[3] = rect[2], rect[3]
            at(CLEAR, rect[0], rect[1])
            bad = layer(b.nx) != o.on.draw()[0]
            out['two rectangles' + ('!' if bad else '')] += 1
    return +out


DIRECT = 'direct'


def unit_tests(patch, states, full=True):
    """The forced scenes and every picture, the hooks entered at every processor speed. -> Counter; failures end in '!'."""
    out = direct_cases(patch, states[0], full)
    for k, name in enumerate(SCENES):
        count = [k]

        def speed():
            count[0] += 1
            return count[0] % 4
        which, must = SCENES[name][3:]
        c, ex = scene(patch, states[(k if which is None else which) % len(states)], name, speed)
        if must and not c['kept hits and shots gone with the scenery']:
            out['%s: no hit went with the scenery, the scene proves nothing!' % name] += 1
        bad = {q: v for q, v in c.items() if q.endswith('!')}
        out['%s%s' % (name, '!' if bad or not c['pictures compared'] else '')] += c['pictures compared'] or 1
        for e in ex[:3]:
            out['  %s: %s' % (name, str(e)[:200])] += 1
        if name.startswith(('last life', 'the last life')) and c['event: rectangle cleared'] < 2:
            out['the GAME OVER box did not come!'] += 1
    return out


# ---- broken builds ------------------------------------------------------------------------------------------------------

def _without(patch, *places):
    q = copy.copy(patch)
    q.sites = [(a, o, o) if a + UP in places else (a, o, n) for a, o, n in patch.sites]
    q.new = [(a, q.sites[k][2]) for k, (a, _n) in enumerate(patch.new)]
    return q


def _code(patch, sym, old, new, n=0):
    """The n-th run of the bytes old behind a label of the hook code becomes new."""
    q, page = copy.copy(patch), bytearray(patch.page)
    at = patch.syms[sym] - CODE
    for _ in range(n + 1):
        k = page.index(old, at)
        at = k + 1
    page[k:k + len(new)] = new
    q.page = bytes(page)
    return q


def _tables(patch, tables, pats):
    q, page = copy.copy(patch), bytearray(patch.page)
    for a, t in tables.items():
        page[a - CODE:a - CODE + len(t)] = t
    q.page, q.pats = bytes(page), pats
    return q


def negative_patches(patch, peek):
    """[(name, broken patch, the scene that must show it)]"""
    y = patch.syms
    pics = bytearray(patch.plan.tables[PICS])
    for n in range(64):
        pics[8 * n + 3] = 0
    plain = Layout(peek, False, patch.cmap)
    setup = bytearray(patch.stub_extra)
    setup[y['palette'] - y['setup'] + INK] ^= 0x03
    colour = copy.copy(patch)
    colour.stub_extra = bytes(setup)
    play_ = 'random keys'
    return [('figures still drawn into the buffer', _without(patch, MOVES[0]), play_),
            ('shots still drawn into the buffer', _without(patch, STORES[0]), play_),
            ('numbers still colour the door', _without(patch, STORES[5], STORES[6]), DIRECT),
            ('the picture not copied at once', _code(patch, 'e_show', b'\xCD', b'\x21'), play_),
            ('sprites left in a cleared rectangle', _without(patch, CLEAR), 'last life'),
            ('the cross of the hit stays when the agent drops', _code(patch, 'again', b'\xFE\x04\x38', b'\xFE\x00\x38'), 'the last life by a shot'),
            ('notes stay when the building moves', _without(patch, *ROLL), DIRECT),
            ('mirrored pictures not turned', _tables(patch, {PICS: bytes(pics)}, patch.pats), play_),
            ('outline missing', _tables(patch, plain.tables, plain.data), play_),
            ('a wrong figure colour', colour, play_),
            ('the walls\' colour not followed', _code(patch, 'wall', b'\x3A', b'\xC9'), play_),
            ('the made picture at the wrong shift', _code(patch, 'figure', b'\xC6\x08', b'\xC6\x00'), DIRECT),
            ('28 MHz not given back after the agent', _without(patch, LAST), play_),
            ('the music\'s place lost', _code(patch, 'e_show', b'\xDD\xE1', b'\xE1\x00'), play_)]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch):
    """Boot the .nex through its start-up, with and without NEXLOAD: registers and memory are the snapshot's (the patched bytes and
    the start-up tail apart), the hook page is at slot 1."""
    from . import nextboot
    bad = []
    for nexload in (False, True):
        bad += [(nexload, *b) for b in nextboot.check(nex, z80, patch, (TAIL, TAIL + TAIL_N), nexload=nexload)]
    return bad


BUILDS = (('Plain', '.nex', dict(sprites=False)), ('Sprites', '_sprites.nex', {}), ('No outline', '_nooutline.nex', dict(outline=False)))


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    ok, first = True, None
    for label, end, how in BUILDS:
        p = Patch(**how)
        path = os.path.join(str(out), name + end)
        zt.convert(str(z80), path, TAIL, True, quiet=True, patch=p)
        bad = boot_check(path, str(z80), p)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                        'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = ok and not bad
        first = p if label == 'Sprites' else first
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def auto(a, z80, name, out, say):
    from .z80tonex import Z80Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (figures drawn onto the ROM; buffer by DMA and sprites right after the game\'s wait)' % NAME)
    ok, patch = build(z80, out, name, say)
    say('Patterns  : %d of 128 in the sprite memory from the start; the rest for figures cut by a cleared rectangle' % patch.plan.used)
    ram = flat_of(Z80Snapshot(str(z80)))
    peek = low(lambda a: ram[a])
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None), collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not states:
            fails['no state for the forced scenes'] = 1
        u = unit_tests(patch, states) if states else collections.Counter()
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        outcome = {}
        for nm, q, where in negative_patches(patch, peek):
            if not states:
                outcome[nm] = None
                continue
            if where == DIRECT:
                outcome[nm] = any(x.endswith('!') for x in direct_cases(q, states[0], False))
                continue
            outcome[nm] = None
            for st in states:
                nc, _ = scene(q, st, where, frames=300 if where.startswith(('one', 'two')) else None)     # not-address: frames
                if nc['pictures compared']:
                    outcome[nm] = any(x.endswith('!') for x in nc)
                if outcome[nm]:
                    break
        runchecks.negatives(runchecks.RUN, outcome if not fails else {k: None for k in outcome},
                            why='' if not fails else 'the build itself fails: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        if i == 0:
            v = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], c['visible colour cells with a figure\'s colour'],
                                    c['visible colour cells the original gives a figure'])
            if v.get('status') == 'fail':
                fails['visible colour cells: %s' % v.get('why')] = 1
        ok = ok and not fails
        say('Unit      : %d pictures of forced scenes (%s); negative controls: %d of %d caught' % (
            sum(v for k, v in u.items() if not k.startswith('  ')), ', '.join('%s %d' % q for q in sorted(u.items()) if not q[0].startswith('  ')),
            len(outcome) - len(missed), len(outcome)))
        for k in sorted(u):
            if k.startswith('  '):
                say('          %s' % k[:240])
        say('Visible   : method: %s; %d cells checked, %d with a figure\'s colour in the build, %d in the original' % (
            VIS_METHOD, c['visible colour cells checked'], c['visible colour cells with a figure\'s colour'],
            c['visible colour cells the original gives a figure']))
        say('Verify    : %s  %d frames, %d pictures, %d figures, %d figure pixels -> %s' % (
            os.path.basename(str(r)), c['frames'], c['pictures compared'], c['figures shown'], c['figure pixels compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'pictures compared', 'figures shown', 'figure pixels compared'):
                say('            %s: %d' % (k, c[k]))
        for e in ex[:12]:
            say('            %s' % str(e)[:300])
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
