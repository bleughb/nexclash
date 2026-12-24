"""Zorro (Datasoft / U.S. Gold, 1986, 48K) - engine 'zorro': hero, guard, swords and every thing of a room as hardware sprites. Facts and
decisions: games/zorro.md; hooks: asm/zorro_hooks.asm; places: docs/sites/zorro.json (no address stands here); card
patch.display-atomic-switch.

The game brings its 13 records to the screen in boxes: the box is taken from the screen, the scenery under the figures is put back in
it, the figures are drawn into it, it is copied to the screen. The build shows the box one step earlier, before the figures are drawn:
the screen holds the scenery alone and all the game's own memory stays as it was. In place of the copy the sprites are set from the
records' shown half. The pictures come from the user's file, 19 of them turned round as the game turns them when it starts.

verify() replays the recording twice, on the original and on the game with its figures kept off the screen. Each box is run by the
original's code and by the build's from the same state: registers (R too) and memory must be equal where they meet, the sprite layer must
be the one the model draws from the records and the picture bytes in the original's memory, and the build's screen with it must show the
original's picture, pixel for pixel; so at every row of a new room and at the end page.
"""
import collections
import copy
import hashlib
import json
import os
import random
import zlib

from . import figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck, z80n, figmask
from . import recolour as rc

NAME = 'zorro'
T = sitetable.load(NAME)
S = T.site
BANK, SCREEN, ATTR = hwaddr.BANK_SIZE, hwaddr.SCREEN, hwaddr.ATTR
GAME = ATTR + hwaddr.ATTR_SIZE                       # the first byte behind the screen
BOX, DRAWN, COPIED, NEXT = S('local.box.draw'), S('local.box.drawn'), S('copier.exit'), S('local.box.next')
INKS, ROW, TEXT, PRINT, PASS = S('attr.writer'), S('local.room.row'), S('local.page.text'), S('local.print'), S('local.box.pass')
COPYSTORE = S('copier.entry') + 41                   # not-address: its LD (HL),A
RECORDS, GTAB, WORDS = S('figure.table'), S('gfx.table'), S('local.page.words')
STORES = S('local.box.store')                         # behind the box: what lies under each record, its cells' colours last
RECN, NREC = 10, 13                                  # not-address: a record's bytes, records
TAIL = hwaddr.PRINTER_BUFFER
TAIL_N = 256                                         # not-address: bytes the start-up tail may use
CLS = 0x0D6B                                         # not-address: the 48K ROM's CLS: CALL CL-ALL
ROM_ORG, REGS, ROM_FREE = 0x386E, 0x3C00, 0x3D00     # not-address: the ROM's blank stretch: the hooks, the start-up registers, its end
STATE, PAT_BANK, SLOT2 = 21, 20, 10                  # not-address: pages and a bank (asm STATE, PATPAGE, SLOT2)
ALT_PAGE, ALT_BANK = 24, 12                          # not-address: the ROM copy's pages, their bank
PICS, TILES, VARS = 0x1000, 0x1400, 0x1800           # not-address: places in the hooks' page (asm)
V_SPD, V_LAST, V_FULL = VARS + 11, VARS + 13, VARS + 26                              # not-address: places in the hooks' page (asm)
KINDS = ('hero', 'guard', 'thing', 'thing_magenta', 'thing_yellow', 'thing_blue', 'poster')      # the palette offsets
HERO, GUARD, SWORD, THING, POSTER = range(5)         # what a picture is (asm: figure)
INK, INSIDE, RING = 1, 2, 3                          # the pattern values; 4-15 paint
LOOK = {'hero': (0xB6, 0, 0), 'guard': (0xA0, 0, 0), 'thing': (0, 0, 0xB6), 'thing_magenta': (0xA2, 0, 0), 'thing_yellow': (0xB4, 0, 0),
        'thing_blue': (0x03, 0, 0), 'poster': (0, 0xB6, 0xB6)}                          # RRRGGGBB: lines, body, outline
BLACK = {'hero': (0, 0, 0xFF)}                       # the options: the hero as the original has him, a white line round him
RED = {'guard': (0xE0, 0, 0)}
OPTIONS = (('Zorro black, white ring', '_black.nex', 'the hero black with a white line round him; the default build has him dark white', BLACK),
           ('Guards bright red', '_red.nex', 'the guards bright red, a colour the original never shows; the default build has them dark red', RED))
FIGINK = 0x47                                        # not-address: what a record's ink byte sets in a cell: ink and bright
Y0, Y1 = 16, 192                                     # not-address: the room's lines
CMP = hooklib.CMP_R                                  # every register, R included
DEAD = 40                                            # not-address: dead stack below SP
LINE_T = 224                                         # not-address: a line of a 48K
FRAME_T = 69888                                      # not-address: a 48K frame
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours=COLOURS, clear=True, note='the figures\' patterns: key kind:picture:line:byte')
scenery_map = scenerypaint.ula_map
VIS_METHOD = ('the colour cells of rows 2 to 23 after every box: the original\'s cells whose ink is not the build\'s are those a figure has '
              'coloured; the build\'s keep the scenery\'s')
VIS_ZERO = ('in the house every cell\'s ink is black and so is the ink the records set (byte +9 is 0): a figure changes no cell; the two cave '
            'rooms, where they do, come late in the recording')
# The pictures the game makes when it starts, from others: (picture, half): (picture, half, 1 turned round, pixels: x = pixels + or - x)
MADE = {(0, 0): (1, 0, 1, 15), (0, 1): (1, 1, 1, 23), (2, 0): (3, 0, 1, 19), (2, 1): (3, 0, 1, 23), (3, 1): (3, 0, 0, 4), (6, 0): (7, 0, 1, 19),
        (6, 1): (7, 0, 1, 23), (7, 1): (7, 0, 0, 4), (8, 0): (9, 1, 1, 15), (8, 1): (9, 0, 1, 15), (10, 0): (11, 0, 1, 19), (10, 1): (11, 0, 1, 23),
        (11, 1): (11, 0, 0, 4), (13, 0): (12, 1, 1, 15), (13, 1): (12, 0, 1, 15), (15, 0): (14, 1, 1, 15), (15, 1): (14, 0, 1, 15),
        (17, 0): (16, 1, 1, 15), (17, 1): (16, 0, 1, 15), (32, 1): (32, 0, 0, 4)}


# Things without the dark white edge: over the whole recording none of their ink ever lies over black (or they are coloured ones)
BARE = {(20, 0), (21, 0), (23, 0), (23, 1), (29, 0), (29, 1), (30, 0), (30, 1), (33, 1), (39, 0), (41, 0), (41, 1), (43, 0), (43, 1), (44, 0), (44, 1), (45, 0),
        (45, 1), (46, 0), (46, 1), (47, 0), (47, 1), (50, 0), (50, 1), (51, 0), (51, 1), (52, 0), (52, 1), (53, 0), (53, 1), (54, 0), (54, 1)}


def is_zorro(snap):
    return T.accepts(snap)


def load_profile():
    return json.load(open(os.path.join(rc.HERE, 'docs', 'profiles', NAME + '.json')))


# ---------------------------------------------------------------------------------------------
# The pictures
# ---------------------------------------------------------------------------------------------

def _w(m, a):
    return m[a] | m[a + 1] << 8


def bits(data, w):
    return {(8 * x + k, y) for y in range(len(data) // w) for x in range(w) for k in range(8) if data[y * w + x] << k & 0x80}


def raw(m, t, half):
    """Picture t, half a cell more or not -> (width in bytes, ink bytes, mask bytes)"""
    a = GTAB + 8 * t + 4 * half
    p, k = _w(m, a), _w(m, a + 2)
    n = m[p] * m[p + 1]
    return m[p], bytes(m[p + 2 + i] for i in range(n)), bytes(m[k + i] for i in range(n))


BULL = 29                                            # not-address: picture number: the bull's head: the game gives it no mask


def kind_of(t):
    return HERO if t < 8 else GUARD if t < 12 else SWORD if t < 19 else POSTER if t in (BULL, 47) else THING       # not-address: picture numbers


def details(ink):
    """The small gaps a picture without a mask closes round (eyes, a nose): part of the body."""
    x0, y0, x1, y1 = min(x for x, _ in ink), min(y for _, y in ink), max(x for x, _ in ink), max(y for _, y in ink)
    q = figmask.body_masks([(x1 - x0 + 1, y1 - y0 + 1, {(x - x0, y - y0) for x, y in ink})])[0]
    return {(x + x0, y + y0) for x, y in q.body - q.ink}


class Picture:
    """One picture: ink, msk (the pixels the game's mask clears), v {(x, y): value}; the place is the plotter's corner."""

    def __init__(self, ink, msk, kind, outline=True):
        self.ink, self.msk, self.kind = frozenset(ink), frozenset(msk), kind
        self.v = {}
        if kind in (HERO, GUARD):
            body, edge = figoutline.trim(ink, msk)
            self.v = {p: INSIDE for p in body}
        elif kind == SWORD:
            edge = figoutline.outline(ink)
        else:
            edge = figoutline.outline(self.ink | self.msk if kind == POSTER else self.ink)    # dark white round black things: not seen on the light walls, it carries them over black ones
        if kind == POSTER:
            self.v = {p: INSIDE for p in msk or details(self.ink)}
        self.v.update({p: INK for p in ink})
        if outline:
            self.v.update({p: RING for p in edge})

    def box(self):
        xs, ys = [x for x, _ in self.v], [y for _, y in self.v]
        return min(xs), min(ys), max(xs), max(ys)


def pictures(m, outline=True):
    """{(picture, half): Picture} from the user's file: what the game has not made yet is made here as the game does it"""
    out = {}
    for t in range(55):                              # not-address: pictures
        for half in (0, 1):
            src = MADE.get((t, half))
            w, a, b = raw(m, *(src[:2] if src else (t, half)))
            ink, msk = bits(a, w), bits(b, w)
            if src:
                turn = (lambda x: src[3] - x) if src[2] else (lambda x: src[3] + x)
                ink, msk = ({(turn(x), y) for x, y in s} for s in (ink, msk))
            out[t, half] = Picture(ink, msk, kind_of(t), outline and (t, half) not in BARE)
    return out


class Layout:
    """The sprite memory's plan: .data the patterns, .page the tables of the hooks' page."""

    def __init__(self, peek, outline=True, cmap=None):
        self.pics = pictures(peek, outline)
        ent = rc.entries(cmap or {})
        data, tiles, seen = bytearray(), bytearray(), {bytes(128): 255}
        pics = bytearray(8 * 128)
        self.shapes = {}

        def cut(v, x0, y0, cols, rows):
            out = []
            for r in range(rows):
                for c in range(cols):
                    out.append(bytes(v.get((x0 + 16 * c + x, y0 + 16 * r + y), 0) << 4 | v.get((x0 + 16 * c + x + 1, y0 + 16 * r + y), 0)
                                     for y in range(16) for x in range(0, 16, 2)))
            return out

        def add(n, key, kind):
            q = self.pics[key]
            v = self.painted(key, q, ent)
            x0, y0, x1, y1 = q.box()
            shape = frozenset((x - x0, y - y0, c) for (x, y), c in v.items())
            mirror = frozenset((x1 - x, y - y0, c) for (x, y), c in v.items())
            if shape not in self.shapes and mirror not in self.shapes:
                def cost(d):                         # new patterns, then sprites, if the 16 x 16 grid begins d to the left of and above the box
                    size = (x1 - x0 + d[0]) // 16 + 1, (y1 - y0 + d[1]) // 16 + 1
                    t = [t for t in cut(v, x0 - d[0], y0 - d[1], *size) if t != bytes(128)]
                    return len(set(t) - set(seen)), len(t), size[0] * size[1], d, size
                *_, (dx, dy), (cols, rows) = min(cost((a, b)) for a in range(16) for b in range(16))
                self.shapes[shape] = len(tiles), cols, rows, dx, dy
                for t in cut(v, x0 - dx, y0 - dy, cols, rows):
                    if t not in seen:
                        seen[t] = len(data) // 128
                        data.extend(t)
                    tiles.append(seen[t])
            flip = 0 if shape in self.shapes else 8
            at, cols, rows, dx, dy = self.shapes[mirror if flip else shape]
            x0, y0 = x0 - (16 * cols - dx - (x1 - x0 + 1) if flip else dx), y0 - dy
            pics[8 * n:8 * n + 8] = bytes((at, cols, rows, flip, 32 + x0, 32 + y0, kind, 0))
        for key, q in sorted(self.pics.items()):
            if q.v:
                add(2 * key[0] + key[1], key, q.kind)
        self.used = len(data) // 128
        if self.used > 126 or len(tiles) > 254:
            raise ValueError('%d patterns, %d tiles: the sprite memory holds 128' % (self.used, len(tiles)))
        self.data = bytes(data).ljust(BANK, b'\0')
        self.tables = {PICS: bytes(pics), TILES: bytes(tiles).ljust(255, b'\xFF') + bytes((self.used,))}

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


def _gfx(peek):
    d = hashlib.md5()
    for k, q in sorted(pictures(peek).items()):
        d.update(repr((k, sorted(q.ink), sorted(q.msk))).encode())
    return d.hexdigest()


def colour_identity(peek):
    """What a colour map's keys mean and which pictures they belong to (the build leaves the game's graphics as they are)."""
    return dict(schema=1, game=NAME, engine=NAME, keys='picture:half:line:byte v1', geometry=None, inputs={'graphics': _gfx(_Peek(peek))})


class _Peek:
    def __init__(self, peek):
        self.peek = peek

    def __getitem__(self, a):
        return self.peek(a)


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: the patterns and the picture tables change."""
    banks, m = rc.banks(nex), _Peek(rc.nex_peek(nex))
    code, k = bytes.fromhex(load_profile()['hooks']['rom']), STATE // 2
    at = ROM_ORG - 0x2000                            # not-address: the ROM copy's upper half
    if ALT_BANK not in banks or bytes(banks[ALT_BANK][at:at + len(code)]) != code:
        raise ValueError('not a Zorro sprite build of this version')
    off = BANK // 2 * (STATE & 1)
    was = bytes(banks[k][off + PICS:off + TILES])
    outline = [o for o in (True, False) if Layout(m, o).tables[PICS] == was]
    new, page = Layout(m, outline[0] if outline else True, cmap), bytearray(banks[k])
    for a, t in new.tables.items():
        page[off + a:off + a + len(t)] = t
    out, changed = rc.splice(nex, {k: bytes(page), PAT_BANK: new.data})
    return out, {'banks changed': changed}


def palette(look=None):
    p = bytearray()
    for k in KINDS:
        p += bytes((0,) + ((look or {}).get(k) or LOOK[k]) + (0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF))
    return bytes(p)


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

def _rom():
    from .build import rom48
    return bytes(rom48())


def _load_map():
    from . import coloursheet as cs
    p = rc.build_colours_path(COLOURS)
    return cs.load(p) if os.path.exists(p) else {}


def flat_of(snap):
    return bytes(BANK) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


class Patch:
    name = 'Zorro figures -> hardware sprites (the box is shown before the figures are drawn into it; sprites from the records)'
    uses_printer_buffer = True
    max_tail = TAIL_N

    def __init__(self, prof=None, sprites=True, outline=True, look=None, cmap=None):
        self.sprites, self.outline, self.look = sprites, outline, look
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code, self.state = bytes.fromhex(h['rom']), bytes.fromhex(h['state'])
        if ROM_ORG + len(self.code) > REGS or len(self.state) > PICS:
            raise ValueError('the hooks run into their tables')
        self.stub_extra, self.setup_call = (bytes.fromhex(h['setup']), y['setup']) if sprites else (b'', None)
        self.cmap = cmap if cmap is not None else _load_map()
        self.tail_addr, self.hook_page_data, self.sites, self.extra_banks = TAIL, b'', [], {}
        if not sprites:
            return
        o = y['palette'] - y['setup']
        if self.stub_extra[o:o + len(palette())] != palette():
            raise ValueError('the asm\'s palette is not LOOK')
        self.stub_extra = self.stub_extra[:o] + palette(look) + self.stub_extra[o + len(palette()):]
        rom = _rom()
        page, low = bytearray(rom[0x2000:]), bytearray(rom[:0x2000])                 # not-address: the ROM's halves
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.code)] = self.code         # not-address: the ROM's upper half
        w = lambda v: v.to_bytes(2, 'little')
        if low[CLS:CLS + 3] != b'\xCD\xAF\x0D':
            raise ValueError('another ROM')
        low[CLS:CLS + 3] = b'\xCD' + w(y['e_cls'])
        self.page, self.altrom, self.altrom_low, self.slot1 = bytes(page), (0x2000, 0x4000), (ALT_PAGE + 1, bytes(low)), (ALT_PAGE, REGS)       # not-address: halves of it
        self.new = [(BOX, b'\xC3' + w(y['e_box'])), (DRAWN, b'\xC3' + w(y['e_show'])), (COPIED, b'\xC9'), (INKS, b'\x1A'),
                    (ROW, b'\xCD' + w(y['e_row'])), (TEXT, b'\xCD' + w(y['e_text']))]

    def make(self, m):
        self.plan = Layout(m, self.outline, self.cmap)
        page = bytearray(VARS + 64)                  # not-address: the variables
        page[:len(self.state)] = self.state
        for a, t in self.plan.tables.items():
            page[a:a + len(t)] = t
        self.hook_page_data, self.pats = bytes(page), self.plan.data

    def apply(self, snap):
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Zorro dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if not self.sprites:
            return
        ram = bytearray(flat_of(snap))
        self.make(ram)
        self.extra_banks = {ALT_BANK: self.page + self.altrom_low[1], PAT_BANK: self.pats}
        self.sites = []
        for a, b in self.new:
            self.sites.append((a, bytes(ram[a:a + len(b)]), b))
            ram[a:a + len(b)] = b
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * BANK:(k + 1) * BANK]) for k in (1, 2, 3))


# ---------------------------------------------------------------------------------------------
# The Next side of the build
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it: the hooks' page at slot 0, the patterns' pages at slot 2 or 3, clip window and palette."""

    def __init__(self, sim, patch, **kw):
        self.alt = bytes(patch.altrom_low[1]) + patch.page
        self.state = bytearray(patch.hook_page_data.ljust(BANK // 2, b'\0'))
        self.pats, self.at, self.held, self.pal, self.clip, self.bad, self.over = bytearray(patch.pats), 255, {}, {}, [], [], {}
        hooklib.NextModel.__init__(self, sim, t_line=LINE_T, lines=312, **kw)

    def nextreg(self, reg, v):
        m, half = self.sim.memory, BANK // 2
        if reg == hwaddr.NR_MMU0:
            if self.at == STATE and v != STATE:
                self.state[:] = m[:half]
                m[:half] = self.alt[:half]
            elif v == STATE and self.at != STATE:
                if self.R[26]:
                    self.bad.append('the hooks\' page is in place with interrupts on')
                m[:half] = self.state
            if v not in (STATE, 255):
                self.bad.append('page %d at slot 0' % v)
            self.at = v
        elif reg in (hwaddr.NR_MMU0 + 2, hwaddr.NR_MMU0 + 3):
            slot = reg - hwaddr.NR_MMU0
            lo, own = slot * half, SLOT2 + slot - 2
            if slot in self.over:                    # a pattern page may have been written
                k = self.over.pop(slot)
                self.pats[k:k + half] = m[lo:lo + half]
                m[lo:lo + half] = self.held.pop(slot)
            if v - 2 * PAT_BANK in (0, 1):
                self.held[slot], self.over[slot] = bytes(m[lo:lo + half]), (v - 2 * PAT_BANK) * half
                m[lo:lo + half] = self.pats[self.over[slot]:][:half]
            elif v != own:
                self.bad.append('page %d at slot %d' % (v, slot))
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
    out, clip = [0] * 192, nx.clip if len(nx.clip) == 4 else [0, 0, 0, 0]
    if clip[:2] != [0, 255]:
        raise ValueError('clip window %s' % clip)
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        x, y = (a[0] | (a[2] & 1) << 8), a[1] - 32
        k, sh = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0), 8 * (W - 16 - x)
        for r in range(max(0, clip[2] - y), min(16, clip[3] + 1 - y)):
            v, m = _patrow(bytes(nx.pattern[k + 8 * r:k + 8 * r + 8]), a[2] & 8, a[2] >> 4)
            if m:
                v, m = (v << sh, m << sh) if sh >= 0 else (v >> -sh, m >> -sh)
                out[y + r] = out[y + r] & ~m | v
    return [r & CLIPROW for r in out]


ROW_AT = [((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) for y in range(192)]


def screen_rows(scr):
    return [int.from_bytes(bytes(scr[a:a + 32]), 'big') for a in ROW_AT]


def _bits(m):
    """A mask of 255s, a byte a pixel -> a bit a pixel of the screen."""
    if m not in _B:
        _B[m] = sum(1 << 255 - x for x in range(256) if m >> 8 * (W - 1 - 32 - x) & 255)
    return _B[m]


class Show:
    """What must be on show: [(picture, palette, x, y)] back to front, the lines a new room has covered, the cells of a text."""

    def __init__(self):
        self.cache = {}
        self.clear()

    def clear(self):
        self.figs, self.cuts, self.top = [], [], Y0

    def rows(self, q, pal, x):
        """-> {line: (value bytes, their mask, bits of ink, bits of body, bits of the game's mask)}"""
        k = id(q), pal, x
        if k not in self.cache:
            out = {}
            for (px, py), v in q.v.items():
                r = out.setdefault(py, [0, 0, 0, 0, 0])
                s = 8 * (W - 1 - 32 - x - px)
                if 0 <= s < 8 * W:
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
            for py, (v, m, i, b, g) in self.rows(q, pal, x).items():
                r = y + py
                if not self.top <= r < Y1:
                    continue
                o = _bits(m)
                lay[r] = lay[r] & ~m | v
                through = b if q.kind == POSTER and not q.msk else 0      # painted eyes: the original has no mask there and shows what stands behind, a pole or a figure
                odd[r] = (odd[r] | (ink[r] | body[r]) & g) & ~o | through
                ink[r], body[r], op[r], msk[r] = ink[r] & ~o | i, body[r] & ~o | b, op[r] | o, msk[r] | g
        for row, col, n in self.cuts:
            m = sum(255 << 8 * (W - 1 - 32 - x) for x in range(8 * col, 8 * (col + n)))
            for r in range(8 * row, 8 * row + 8):
                lay[r] &= ~m
                for q in (ink, body, op, msk, odd):
                    q[r] &= ~_bits(m)
        return [r & CLIPROW for r in lay], ink, body, op, msk, odd


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

PASS = S('local.box.pass')                           # once a pass: the 13 records go to the screen
BOXES = ([(STORES, 0x2D8)] +                         # not-address: length: the box; then for each record's store its pixels and its colours
         [(STORES + 0x2D8 + 0x60 * k + o, n) for k in range(NREC) for o, n in ((2, 0x48), (0x4E, 0x12))])   # not-address: offsets: width, height, address stay compared
KIND = {BOX: 'box', ROW: 'row of a new room', TEXT: 'end page'}
WATCH = set(KIND) | {COPIED, TEXT + 3}
INK_PAL = {0: 2, 3: 3, 6: 4, 1: 5}                   # a thing's palette offset by its record's ink


class Original:
    """The original's run: what must be on show after each box, row and text, and its screen."""

    def __init__(self, outline=True):
        self.outline, self.looks, self.known, self.on, self.count, self.keep = outline, [], {}, Show(), collections.Counter(), {}

    def picture(self, m, t, half):
        a = GTAB + 8 * t + 4 * half
        p, k = _w(m, a), _w(m, a + 2)
        n = m[p] * m[p + 1]
        key = t, m[p], bytes(m[p + 2:p + 2 + n]), bytes(m[k:k + n]), (t, half) in BARE
        if key not in self.known:
            self.known[key] = Picture(bits(key[2], key[1]), bits(key[3], key[1]), kind_of(t), self.outline and not key[4])
        return self.known[key]

    def records(self, m):
        out = []
        for i in range(NREC - 1, -1, -1):
            x, y, t, ink = (m[RECORDS + RECN * i + k] for k in (2, 3, 5, 9))
            if y < 192:                              # not-address: lines
                kind = kind_of(t)
                pal = (0 if i == 1 else 1) if kind == SWORD else 6 if kind == POSTER else INK_PAL.get(ink & 7, 4) if kind == THING else kind
                out.append((self.picture(m, t, x & 1), pal, 8 * ((x >> 1) - 32), y))
        return out

    def event(self, pc, sim):
        m, R = sim.memory, sim.registers
        self.count[pc] += 1
        if pc == COPIED:
            self.on.clear()
            self.on.figs = self.records(m)
        elif pc == ROW:
            row = R[5] + 1
            if row >= 24:                            # not-address: rows
                self.on.clear()
            else:
                self.on.top, self.on.cuts = 8 * row, []
        elif pc == TEXT + 3:
            self.on.cuts = words(m)
        else:
            return
        q = self.on
        self.looks.append((pc, list(q.figs), list(q.cuts), q.top, zlib.compress(bytes(m[SCREEN:GAME]), 1)))


def words(m):
    """The end page's text -> [(row, column, characters)]"""
    out, a, n = [], WORDS + 1, m[WORDS]
    while n > 0:
        if m[a] == 0x16:                             # not-address: AT
            out.append([m[a + 1], m[a + 2], 0])
            a, n = a + 3, n - 3
        else:
            out[-1][2] += 1
            a, n = a + 1, n - 1
    return [tuple(q) for q in out]


class Build:
    """The build's hooks, run at the sites of the patched game's replay from the same state as the original's code."""

    def __init__(self, patch):
        from .sk import rw_simulator
        self.patch, self.y, sim = patch, patch.syms, rw_simulator()
        self.o, self.b = sim(bytearray(65536), {}), sim(bytearray(65536), {})
        self.o.set_tracer(self)
        self.nx = Model(self.b, patch)
        self.rom = bytes(self.nx.alt)
        self.b.memory[:BANK] = self.o.memory[:BANK] = self.rom
        self.kept = 0
        self.extra, self.hooks_t, self.worst = 0, collections.Counter(), collections.Counter()
        at = patch.setup_call
        self.b.memory[at:at + len(patch.stub_extra)] = patch.stub_extra
        hooklib.call(self.b, at, {12: 0xFFF0})       # not-address: any stack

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
        mem, R0 = bytes(sim.memory[BANK:65536]), list(sim.registers)
        end = {BOX: NEXT, ROW: ROW + 3, TEXT: PRINT}[pc]
        o.memory[BANK:] = b.memory[BANK:] = mem
        for a, old, new in self.patch.sites:
            o.memory[a:a + len(old)] = old
            b.memory[a:a + len(new)] = new
        t = []
        for s in (o, b):
            R = s.registers
            keep = R[25]
            R[:len(R0)] = R0
            R[25] = keep
            if s is b:
                self.nx.t_last = keep
                self.nx.set_speed(speed)
                t0 = self.nx.now()
            n, m, ops = 0, s.memory, s.opcodes
            try:
                while R[24] != end:
                    ops[m[R[24]]]()
                    n += 1
                    if n > 600000:                   # not-address: instruction budget
                        raise ValueError('no end')
            except (ValueError, z80n.Z80NError) as e:
                return ['%s did not come back: %s' % ('the build' if s is b else 'the original', str(e)[:60])]
            t.append(self.nx.now() - t0 if s is b else (R[25] - keep) / (1, 2, 4, 8)[speed])
        d = t[1] - t[0]
        self.extra += d
        self.t = t
        self.worst[KIND[pc]] = max(self.worst[KIND[pc]], int(d))
        self.hooks_t[KIND[pc]] += int(d)
        ro, rb = o.registers, b.registers
        bad = [k for k in CMP if ro[k] != rb[k]]
        if bad:
            f.append('registers %s' % [(k, '%02X/%02X' % (ro[k], rb[k])) for k in bad][:6])
        if self.nx.nr[7] & 3 != speed:
            f.append('the speed is not given back')
        if self.nx.at != 255 or self.nx.held or self.nx.bad:
            f.append('a page is not given back: %s' % self.nx.bad[:2])
            for k, v in ((0, 255), (2, SLOT2), (3, SLOT2 + 1)):
                self.nx.nextreg(hwaddr.NR_MMU0 + k, v)
            del self.nx.bad[:]
        if b.memory[:BANK] != self.rom:
            f.append('a write into the ROM copy: it would be lost on the machine')
            b.memory[:BANK] = self.rom
        x, z = bytearray(o.memory[GAME:]), bytearray(b.memory[GAME:])
        for a, old, _new in self.patch.sites:
            z[a - GAME:a - GAME + len(old)] = old
        s = ro[12]
        z[s - DEAD - GAME:s - GAME] = x[s - DEAD - GAME:s - GAME]
        k = ATTR - BANK
        if pc == BOX and b.memory[ATTR:GAME] != mem[k:k + GAME - ATTR]:
            f.append('a figure colours its cells')
        if z != x and pc == BOX:                     # cells two figures share: the original keeps the first one's ink under the second, the build the scenery's
            for k in range(STORES - GAME, len(x)):
                if x[k] != z[k] and not (x[k] ^ z[k]) & ~FIGINK:
                    z[k] = x[k]
                    self.kept += 1
        if z != x:
            f.append('memory differs: %s' % ' '.join('%04X' % (k + GAME) for k in range(len(x)) if x[k] != z[k])[:60])
        if self.nx.state[V_FULL]:
            f.append('no sprite or pattern left for a figure')
            self.nx.state[V_FULL] = 0
        return f


def compare(nx, on, scr, now, c):
    """The sprite layer against the model, and the build's screen with it against the original's -> [faults]"""
    f = []
    lay, ink, body, op, msk, odd = on.draw()
    got = layer(nx)
    if got != lay:
        y = next(y for y in range(192) if got[y] != lay[y])
        d = got[y] ^ lay[y]
        x = next(x for x in range(W) if d >> 8 * (W - 1 - x) & 255) - 32
        f.append('the sprites are not the model\'s: line %d, column %d: %02X, wanted %02X' % (
            y, x, got[y] >> 8 * (W - 33 - x) & 255, lay[y] >> 8 * (W - 33 - x) & 255))
    c['visible colour cells checked'] += 704         # not-address: cells of rows 2 to 23
    for a in range(ATTR - SCREEN + 64, GAME - SCREEN):
        if scr[a] != now[a]:
            c['visible colour cells the original gives a figure'] += 1
            if (scr[a] ^ now[a]) & ~FIGINK:
                f.append('a colour cell of another paper: %d, %d' % ((a - ATTR + SCREEN) >> 5, a & 31))
                break
    O, B = screen_rows(scr), screen_rows(now)
    for y in range(192):
        bad = (ink[y] & ~O[y] | body[y] & O[y]) & ~odd[y] | (O[y] ^ B[y]) & ~op[y] & ~msk[y] | msk[y] & ~op[y] & O[y]
        if bad:
            f.append('a pixel differs from the original\'s: line %d, column %d (ink wanted %d, seen %d)' % (
                y, 255 - bad.bit_length() + 1, bool(ink[y] & bad), bool(O[y] & bad)))
            break
        c['figure pixels compared'] += (ink[y] | body[y]).bit_count()
        c['pixels a figure\'s ring hid, scenery now (report)'] += (msk[y] & ~op[y] & B[y]).bit_count()
    return f


def data_patches(patch, m):
    """What the replay of the patched game runs with: its copies write nothing, for the build's box is put on the screen at BOX."""
    m[COPYSTORE] = 0xBE                              # not-address: CP (HL) for LD (HL),A
    m[INKS] = 0x1A                                   # not-address: LD A,(DE) for LD (DE),A


class Twin:
    """The patched game's run beside the original's looks."""

    def __init__(self, patch, orig, c, ex, speed=None):
        self.build, self.orig, self.c, self.ex, self.k = Build(patch), orig, c, ex, 0
        self.on, self.speed, self.frame, self.skip, self.t = Show(), speed, 0, 0, [0, 0]
        if not self.build.setup_ok():
            self.fail('the start-up set another palette or window')

    def fail(self, why, *info):
        self.c[why.split(':')[0] + '!'] += 1
        if len(self.ex) < 24 and sum(1 for e in self.ex if e[0][:24] == why[:24]) < 3:
            self.ex.append((why, self.frame) + info)

    def event(self, pc, sim):
        c, b, m = self.c, self.build, sim.memory
        if pc in KIND:
            c['event: ' + KIND[pc]] += 1
            for w in b.both(pc, sim, (self.speed or (lambda: 0))()):
                self.fail('%s: %s' % (KIND[pc], w))
            if pc == BOX:
                self.t[0] += b.t[0]
                self.t[1] += b.t[1]
                m[SCREEN:GAME] = b.b.memory[SCREEN:GAME]       # the build's e_box has shown the bare box
            elif pc == TEXT:
                m[ATTR:GAME] = b.b.memory[ATTR:GAME]           # the heart's cells, black under the pair at the ending
            c['cell colours kept under a figure that another figure had coloured (report)'] = b.kept
            c['most sprites (report)'] = max(c['most sprites (report)'], b.nx.state[V_LAST])
        if pc in (COPIED, ROW, TEXT + 3):
            if self.k >= len(self.orig.looks):
                return
            want = self.orig.looks[self.k]
            self.k += 1
            if want[0] != pc:
                return self.fail('the patched game took another way', '%04X' % pc, '%04X' % want[0])
            if self.k <= self.skip:
                return
            self.on.figs, self.on.cuts, self.on.top = want[1:4]
            for w in compare(b.nx, self.on, zlib.decompress(want[4]), bytes(m[SCREEN:GAME]), c):
                self.fail('%s: %s' % (KIND.get(pc) or 'look', w))
            c['pictures compared'] += 1
            c['figures shown'] += len(want[1])


def interiors(patch):
    return {a + k for a, old, _new in patch.sites for k in range(1, len(old))} - {ROW + 1}      # INC E / LD D,0: two instructions, run one after the other


def game_state(patch, m):
    """The game's memory as one number: the patched bytes, the start-up tail and the figure pixels and colours of the box and the stores apart."""
    q = bytearray(m[GAME:])
    for a, old, _new in patch.sites:
        q[a - GAME:a - GAME + len(old)] = old
    for a, n in BOXES:
        q[a - GAME:a - GAME + n] = bytes(n)
    q[TAIL - GAME:TAIL - GAME + TAIL_N] = bytes(TAIL_N)
    q[COPYSTORE - GAME] = q[INKS - GAME] = 0         # the replay's own two patches
    return hash(bytes(q))


def moment(pc, busy):
    """Is the screen between two pictures after this instruction? (a box or a new room on its way)"""
    return False if pc in (COPIED, TEXT + 3) else True if pc in (BOX, ROW, TEXT) else busy


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples[, states]); failures end in '!'."""
    c, ex, states, inside = collections.Counter(), [], [], interiors(patch)
    if not patch.sites:
        raise ValueError('verify needs an applied patch')
    o, fr, busy, still, last, passes = Original(patch.outline), [0], [False], [], [None, None], []

    def on_pc(pc, sim):
        busy[0] = moment(pc, busy[0])
        if pc == PASS:
            passes.append(game_state(patch, sim.memory))
            return
        if pc in inside:
            c['jump into a patched instruction!'] += 1
            return
        o.event(pc, sim)
        if collect and pc == COPIED and len(o.on.figs) > 2 and fr[0] > 700 * (len(states) + 1) and len(states) < collect:     # not-address: frames
            states.append(capture(sim) + [len(o.looks)])      # and the same moment's bare screen, below

    def frame(sim):                                  # every frame, also those in which the game draws nothing
        fr[0] += 1
        q = None if busy[0] or not o.looks else bytes(sim.memory[SCREEN:GAME])
        if q is not None and q != last[0]:
            last[:] = q, zlib.compress(q, 1)
        still.append(None if q is None else last[1])
    n, err = replay(rzx_path, WATCH | inside | {PASS}, on_pc, stop, frame)
    if err:
        c['the recording does not replay!'] += 1
        ex.append(str(err)[:100])
    tw, seen, there = Twin(patch, o, c, ex), [None], [0]

    def on_pc2(pc, sim):
        if pc == PASS:                               # both games side by side: the box may differ, nothing else ever
            k = there[0]
            there[0] += 1
            if k >= len(passes) or game_state(patch, sim.memory) != passes[k]:
                tw.fail('side by side: a game byte outside the box and the stores\' pixels and colours differs', k)
            c['passes compared side by side'] += 1
        elif pc in WATCH:
            tw.event(pc, sim)
            for q in states:
                if q[2:] == [tw.k]:
                    q[2] = bytes(sim.memory[SCREEN:GAME])

    def frame2(sim):
        want = still[tw.frame] if tw.frame < len(still) else None
        tw.frame += 1
        if want is not None:
            now = bytes(sim.memory[SCREEN:GAME])
            if (want, now, tw.k) != seen[0]:
                seen[0] = want, now, tw.k
                for w in compare(tw.build.nx, tw.on, zlib.decompress(want), now, collections.Counter()):
                    tw.fail('at a frame\'s end: %s' % w)
            c['frames compared, also those without a new picture'] += 1
        if progress and tw.frame % 1000 == 0:
            progress(tw.frame, c)
        if sum(v for k, v in c.items() if k.endswith('!')) > 60:
            raise _Enough
    try:
        n2, err = replay(rzx_path, WATCH | {PASS}, on_pc2, stop, frame2, lambda sim: data_patches(patch, sim.memory))
        if err:
            c['the patched game does not replay!'] += 1
            ex.append(str(err)[:100])
        elif n2 != n or tw.k != len(o.looks) or there[0] != len(passes):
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
        c['T more than the original, mean: %s (report)' % k] = tw.build.hooks_t[k] // max(1, c['event: ' + k])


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
    return [bytes(sim.memory[BANK:65536]), list(sim.registers)]


# ---------------------------------------------------------------------------------------------
# Forced scenes: what the recording does not reach, played by both games from one state of it
# ---------------------------------------------------------------------------------------------

RIGHT, LEFT, DOWN, UP, FIRE = 1, 2, 4, 8, 16         # Kempston
QUIET = 1                                            # not-address: the first box: the sprites are set from here on


class Player:
    """The ports: a key schedule {frame: Kempston bits}, held to the next entry."""

    def __init__(self, sched):
        self.sched, self.now = sched, 0

    def frame(self, n):
        self.now = self.sched.get(n, self.now)

    def read_port(self, regs, port):
        return self.now if port & 1 and port & 0xE0 == 0 else 255

    def write_port(self, *a):
        pass


def play(state, pokes, sched, frames, on_pc, prepare=None, frame=None):
    """Run a state for so many frames; on_pc(pc, simulator) before the watched instructions."""
    from skoolkit import CSimulator
    from skoolkit.simulator import Simulator
    from . import sk
    mem = bytearray(_rom()) + bytearray(state[0])
    for a, v in pokes:
        mem[a] = v
    sim = (CSimulator or Simulator)(mem if CSimulator else list(mem), config={'frame_duration': FRAME_T, 'int_active': 0})
    R = sim.registers
    for k in range(min(len(R), len(state[1]))):
        R[k] = state[1][k]
    P = Player(sched)
    sim.set_tracer(P)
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
            if sim.memory[pc] == 0x76:               # not-address: HALT
                R[24] = R[24] + 1 & 0xFFFF
                pc = 0
            if sim.accept_interrupt(R, sim.memory, pc) is not False:
                break
            pc = sk.exec_frame(sim, 1, None, hook)
        if frame:
            frame(n)
    return sim


def randomly(seed, frames):
    r, out, n = random.Random(seed), {}, 0
    while n < frames:
        out[n] = r.choice((LEFT, RIGHT, UP, DOWN, LEFT | UP, RIGHT | UP)) | (FIRE if r.random() < .3 else 0)
        n += r.randrange(6, 50)
    return out


SCENES = {
    'random keys': ([], randomly(5, 1500), 1500),
    'more random keys': ([], randomly(12, 1500), 1500),
    'hero hit': ([(S('local.hero.hit'), 0xEE)], {0: 0, 200: RIGHT, 400: LEFT}, 900),                        # not-address: what a hit writes there
    'last life': ([(S('local.hero.hit'), 0xEE), (S('state.lives'), 3)], {0: 0}, 1100),                      # not-address: the same, lives
}


def scene(patch, state, name, speed=None, frames=None):
    """Both games through one forced scene. -> (Counter, examples)"""
    pokes, sched, n = SCENES[name]
    n = frames or n
    c, ex = collections.Counter(), []
    o = Original(patch.outline)
    busy, still = [True], []

    def first(pc, sim):
        busy[0] = moment(pc, busy[0])
        o.event(pc, sim)

    def frame(_k):
        still.append(None if busy[0] or not o.looks else zlib.compress(bytes(run[0].memory[SCREEN:GAME]), 1))
    run = [None]
    play(state, pokes, sched, n, first, lambda sim: run.__setitem__(0, sim), frame)
    tw = Twin(patch, o, c, ex, speed)
    tw.skip = QUIET

    def tick(k):                                     # every frame, also those in which the game draws nothing
        tw.frame = k
        if still[k] is not None and tw.k > tw.skip:
            c['frames compared'] += 1
            for w in compare(tw.build.nx, tw.on, zlib.decompress(still[k]), bytes(run[0].memory[SCREEN:GAME]), collections.Counter()):
                tw.fail('at a frame\'s end: %s' % w)

    def bare(sim):
        run[0] = sim
        data_patches(patch, sim.memory)
        sim.memory[SCREEN:GAME] = state[2]           # the scenery alone, as the build has it at this moment
    play(state, pokes, sched, n, tw.event, bare, tick)
    if tw.k != len(o.looks):
        tw.fail('another number of pictures', tw.k, len(o.looks))
    return c, ex


class _At:
    """A machine to enter a hook with."""

    def __init__(self, mem, regs):
        self.memory, self.registers = mem, regs


def direct_cases(patch, state, full=True):
    """Every picture at every kind of place through one box; the end page over figures; a new room's rows; BASIC's CLS."""
    out = collections.Counter()
    b, o, mem = Build(patch), Original(patch.outline), bytearray(BANK) + bytearray(state[0])
    R, n = list(state[1]), 0
    R[26] = 0

    def look(label, f=()):
        f = list(f)
        if layer(b.nx) != o.on.draw()[0]:
            f.append('the sprites are not the model\'s')
        out[label + ('!' if f else '')] += 1
        if f:
            out['  %s: %s' % (label, str(f[:2])[:200])] += 1

    def show(recs):
        """Records as shown: (picture, x, y, ink) by record; the rest off."""
        for i in range(NREC):
            t, x, y, ink = recs.get(i, (0, 0, 192, 0))                               # not-address: a line below the screen
            mem[RECORDS + RECN * i:RECORDS + RECN * i + 10] = bytes((x, y, x, y, t, t, 0)) + mem[RECORDS + RECN * i + 7:RECORDS + RECN * i + 9] + bytes((ink,))
        R[24], R[12] = DRAWN, 0x6340                 # not-address: a place in the game's stack
        o.on.clear()
        o.on.figs = o.records(mem)
        s, f = b.b, []
        s.memory[BANK:] = mem[BANK:]
        for a, _old, new in patch.sites:
            s.memory[a:a + len(new)] = new
        s.registers[:len(R)] = R
        b.nx.set_speed(n % 4)
        k = 0
        while s.registers[24] != NEXT and k < 200000:                                 # not-address: instruction budget
            s.opcodes[s.memory[s.registers[24]]]()
            k += 1
        if b.nx.nr[7] & 3 != n % 4 or b.nx.at != 255 or b.nx.bad:
            f.append('speed or page not given back %s' % b.nx.bad[:1])
            del b.nx.bad[:]
        if b.nx.state[V_FULL]:
            f.append('no sprite or pattern left')
            b.nx.state[V_FULL] = 0
        return f
    spots = ((100, 40), (71, 100), (64, 16), (121, 170), (127, 90), (90, 191))        # not-address: x in half cells, line
    for t in range(55):                              # not-address: pictures
        for half in (0, 1):
            for x, y in spots if full else spots[:1]:
                n += 1
                rec = {1: 1, 3: 3}.get(n % 4, 4) if kind_of(t) == SWORD else 0 if kind_of(t) == HERO else 2 if kind_of(t) == GUARD else 5
                look('picture', show({rec: (t, x & 0xFE | half, y, (0, 3, 6, 0x41)[n % 4])}))
    many = {i: (t, 70 + 4 * i, 30 + 9 * i, 0) for i, t in enumerate((2, 14, 9, 15, 26, 19, 21, 28, 32, 24, 43, 50, 48))}
    look('all records at once', show(many))
    page = {0: (2, 66, 14, 0), 1: (14, 92, 10, 0), 5: (32, 100, 18, 0)}              # not-address: places under the end page's lines: hero, sword and a large thing, the most the recording ever has there (5 cut pieces; 6 patterns are free)
    look('figures under the end page', show(page))
    q = _At(mem, R)
    R[24], R[6], R[7] = TEXT, WORDS >> 8, WORDS & 255
    f = b.both(TEXT, q)
    o.on.cuts = words(mem)
    look('end page', f)
    look('figures under the end page', show(page))
    look('all records at once', show(many))
    for row in range(2, 24):                         # not-address: rows
        R[24], R[5] = ROW, row
        f = b.both(ROW, q, row % 4)
        if row < 23:                                 # not-address: the last row
            o.on.top = 8 * (row + 1)
        else:
            o.on.clear()
        look('row of a new room', f)
    look('all records at once', show(many))
    s = b.b                                          # the game's plotter leaves the cells their colours
    s.memory[BANK:] = mem[BANK:]
    for a, _old, new in patch.sites:
        s.memory[a:a + len(new)] = new
    s.memory[ATTR:GAME] = bytes((0x45,)) * (GAME - ATTR)                             # not-address: a colour byte
    first, col = mem[S('local.box.first')], mem[S('local.box.first') - 2]
    s.memory[RECORDS:RECORDS + 7] = bytes((2 * col, first, 0, 0, 2, 0, 0x40))        # not-address: state: to be drawn
    hooklib.call(s, S('plotter.entry'), {8: RECORDS >> 8, 9: RECORDS & 255, 12: 0x6340})                                     # not-address: any stack
    out['cells keep their colours' + ('' if s.memory[ATTR:GAME] == bytes((0x45,)) * (GAME - ATTR) else '!')] += 1            # not-address: the same colour byte
    s.memory[0x6300:0x6302] = bytes(2)               # not-address: a return address
    s.registers[24], s.registers[12] = CLS, 0x6310   # not-address: any stack
    for k in range(3000):                            # not-address: instruction budget
        s.opcodes[s.memory[s.registers[24]]]()
        if s.registers[24] == CLALL:
            break
    o.on.clear()
    look('CLS in BASIC', [] if k < 2999 else ['CL-ALL never reached'])
    return +out


CLALL, DIRECT = 0x0DAF, 'direct'                     # not-address: the 48K ROM's CL-ALL


def unit_tests(patch, states, full=True):
    """The forced scenes and every picture, the hooks entered at every processor speed. -> Counter; failures end in '!'."""
    out = direct_cases(patch, states[0], full)
    for k, name in enumerate(SCENES):
        count = [k]

        def speed():
            count[0] += 1
            return count[0] % 4
        c, ex = scene(patch, states[k % len(states)], name, speed)
        bad = {q: v for q, v in c.items() if q.endswith('!')}
        out['%s%s' % (name, '!' if bad or not c['pictures compared'] else '')] += c['pictures compared'] or 1
        for e in ex[:3]:
            out['  %s: %s' % (name, str(e)[:200])] += 1
        if name == 'last life' and not c['event: end page']:
            out['the end page did not come!'] += 1
    return out


# ---- broken builds ------------------------------------------------------------------------------------------------------

def _without(patch, *places):
    q = copy.copy(patch)
    q.sites = [(a, o, o) if a in places else (a, o, n) for a, o, n in patch.sites]
    return q


def _code(patch, sym, old, new, n=0, state=False):
    """The n-th run of the bytes old behind a label of the hook code becomes new."""
    q = copy.copy(patch)
    page, base = bytearray(patch.hook_page_data if state else patch.page), 0 if state else 0x2000      # not-address: the ROM copy's upper half
    at = patch.syms[sym] - base
    for _ in range(n + 1):
        k = page.index(old, at)
        at = k + 1
    page[k:k + len(new)] = new
    if state:
        q.hook_page_data = bytes(page)
    else:
        q.page = bytes(page)
    return q


def _tables(patch, tables, pats):
    q, page = copy.copy(patch), bytearray(patch.hook_page_data)
    for a, t in tables.items():
        page[a:a + len(t)] = t
    q.hook_page_data, q.pats = bytes(page), pats
    return q


def negative_patches(patch, m):
    """[(name, broken patch, the scene that must show it)]"""
    y = patch.syms
    pics = bytearray(patch.plan.tables[PICS])
    for n in range(110):                             # not-address: pictures
        pics[8 * n + 3] = 0
    plain = Layout(m, False, patch.cmap)
    setup = bytearray(patch.stub_extra)
    setup[y['palette'] - y['setup'] + INK] ^= 0x03
    colour = copy.copy(patch)
    colour.stub_extra = bytes(setup)
    nocls = copy.copy(patch)
    nocls.altrom_low = (patch.altrom_low[0], _rom()[:0x2000])                        # not-address: the ROM's lower half
    play_ = 'random keys'
    return [('figures still shown with the box', _without(patch, BOX, DRAWN, COPIED), play_),
            ('figures still colour their cells', _without(patch, INKS), DIRECT),
            ('the box not shown', _code(patch, 'e_box', b'\xC3', b'\xC9'), play_),
            ('sprites stay in a new room', _without(patch, ROW), DIRECT),
            ('the end page does not cover the figures', _without(patch, TEXT), DIRECT),
            ('sprites stay on BASIC\'s page', nocls, DIRECT),
            ('mirrored pictures not turned', _tables(patch, {PICS: bytes(pics)}, patch.pats), DIRECT),
            ('outline missing', _tables(patch, plain.tables, plain.data), DIRECT),
            ('a wrong figure colour', colour, play_),
            ('the wanted place shown, not the present one', _code(patch, 'show', b'\xDD\x7E\x03', b'\xDD\x7E\x01', state=True), play_),
            ('R not given back', _code(patch, 'e_show', b'\xED\x4F', b'\x00\x00'), play_),
            ('the copy\'s registers lost', _code(patch, 'e_show', b'\xED\x5B', b'\xED\x4B'), play_)]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch):
    """Boot the .nex through its start-up, with and without NEXLOAD: registers and memory are the snapshot's (the patched bytes and
    the start-up tail apart)."""
    from . import nextboot
    bad = []
    for nexload in (False, True):
        bad += [(nexload, *b) for b in nextboot.check(nex, z80, patch, (TAIL, TAIL + TAIL_N), nexload=nexload)]
    return bad


def build(z80, out, name, say=print):
    from . import tailplace, z80tonex as zt
    ok, first, toggles = True, None, dict(figoutline.toggle(name + '_nooutline.nex'))
    builds = [('Plain', '.nex', dict(sprites=False)), ('Sprites', '_sprites.nex', {}), ('No outline', '_nooutline.nex', dict(outline=False))]
    for menu, end, what, look in OPTIONS:
        builds.append((menu.split()[-1].capitalize() if end == '_red.nex' else 'Black', end, dict(look=look)))
        toggles[menu] = {'logic': False, 'what': what, 'default': name + end, 'loading': None, 'colours': {}}
    for label, end, how in builds:
        path = os.path.join(str(out), name + end)
        if label == 'Plain':                         # with Sinclair's ROM: the game starts from a running BASIC program, which NextZXOS's own 48K ROM does not carry on
            p = tailplace.PlainAltrom()
            zt.convert(str(z80), path, None, True, quiet=True, patch=p)
        else:
            p = Patch(**how)
            zt.convert(str(z80), path, TAIL, True, quiet=True, patch=p)
        bad = boot_check(path, str(z80), p)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                        'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = ok and not bad
        first = p if label == 'Sprites' else first
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def auto(a, z80, name, out, say):
    from .z80tonex import Z80Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (the box is shown before the figures are drawn into it; sprites from the records)' % NAME)
    ok, patch = build(z80, out, name, say)
    say('Patterns  : %d of 128 in the sprite memory from the start; the rest for figures cut by a text' % patch.plan.used)
    peek = flat_of(Z80Snapshot(str(z80)))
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
                                    c['visible colour cells the original gives a figure'], '' if c['visible colour cells the original gives a figure'] else VIS_ZERO)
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
