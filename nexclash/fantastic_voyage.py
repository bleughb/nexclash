"""Fantastic Voyage (Quicksilva, 1984, 128K snapshot) - engine 'fantastic_voyage': the explorer, the small ship, the
creatures, items, cells, worm, craft parts and puffs as hardware sprites. Facts and decisions: games/fantastic_voyage.md;
hooks: asm/fantastic_voyage_hooks.asm; places: docs/sites/fantastic_voyage.json (no address stands here).

The game (Jetpac's plotter) rubs out and ORs each figure straight on the shown screen and never waits for a frame. The build
turns the plotter's two stores into loads and sets the record's sprites at the start of its turn; a sprite stays where the
game's picture would stay, until its record is drawn again or rubbed out or the screen is. The pictures come from the user's
file: the graphic in one fixed colour, black inside its body, a black outline of one pixel. The graphics the game copies to
RAM (creatures, cells, craft parts, the ship) go to the sprite memory when the game makes the copy.

verify() runs the recording on the original and then on the whole build (its real hooks on a model of the Next), fed with the
original's port reads and its interrupts at the same instructions. At the end of every pass over the records the registers
and all game memory must be equal, every colour cell must have the original's class, the sprite layer must be the one the
model draws from the game's own records and picture bytes, and every pixel the original shows must be on the build's screen
or in a sprite, and the other way round.
"""
import collections
import copy
import hashlib
import json
import os
import zlib

from . import figmask, figoutline, hooklib, hwaddr, playercolour, runchecks, scenerypaint, sitetable, visiblecheck
from . import recolour as rc

NAME = 'fantastic_voyage'
T = sitetable.load(NAME)
S = T.site
BANK, SCREEN, ATTR = hwaddr.BANK_SIZE, hwaddr.SCREEN, hwaddr.ATTR
GAME = ATTR + hwaddr.ATTR_SIZE                       # the first byte behind the screen
MOVE, BODY, ERASE, PASS, LOOP = S('local.mover'), S('local.move.body'), S('local.erase.figure'), S('local.pass'), S('main.loop')
CARRY = (S('local.carry.item'), S('local.carry.part'))
PUFF, UNPUFF = S('local.puff.draw'), S('local.puff.erase')
MAKE, ROW, ROOM, CLEAR = S('local.copy.start'), S('local.room.row'), S('local.room.done'), S('screen.clear')
STILL, PLOTS, RUB = S('local.still.draw'), (S('local.fixture.draw'), S('local.barrier.draw')), S('local.fixture.erase')
STORES = (S('plotter.write') + 1, S('local.rub.write') + 1)
PAINTS = tuple(S('local.paint.' + n) for n in ('explorer', 'puff', 'infection', 'item', 'green.still', 'green.moving', 'red', 'worm', 'part'))
PAINT = S('attr.writer')
RECS, COPIES, OLD, GTAB, TAIL = S('figure.table'), S('local.copies'), S('local.old.place'), S('gfx.table'), S('start.tail')
ROOMNO, WARMTH = S('room.state'), S('local.warmth')
COPY_N, COPY_LEN = 32, 51                            # not-address: shifted copies, their bytes
CODE, CODE_N = 0x2000, 0x2000                        # not-address: MMU slot 1, the hook page's place
IRQ_ROM = (0x386E, 0x3C97)                           # not-address: the 128K ROM's own code the interrupt handler runs in slot 1
ENT, SRC, TILES, VARS, SHY, LUT, REC, CPY = 0x2800, 0x2B00, 0x2E00, 0x2F00, 0x2F80, 0x3000, 0x3100, 0x3180      # not-address: places in the hook page (asm)
V_INF, V_BAD, V_DARK = VARS + 3, VARS + 4, VARS + 2  # not-address: the asm's names
REGBLOCK = 0x3F00                                    # not-address: the start-up registers' place in the hook page
SETUP_ORG, HOOK_PAGE, PAT_BANK, PAT_BANKS = 0xD000, 24, 13, 3        # not-address: stub's setup, Next page of the hooks, banks of the patterns
WINDOW, SLOT5, PAGE_N = 0xA000, 5, 64                # not-address: slot 5, the game's page there, patterns a page
PUFF0, COPY0 = 32, 40                                # not-address: picture numbers (asm PUFFS, FIRSTCOPY)
NSPR, PLAYER_PAL, PUFFN = 102, 8, 4                             # not-address: sprites used, the explorer's palette offset
DEAD = 64                                            # not-address: dead stack below SP at a compare point
CMP = hooklib.CMP_R                                  # every register, R included: the game's random numbers come from R
BRIGHT = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # RRRGGGBB, the Spectrum's bright colours
INK, INSIDE, RING = 1, 2, 3                          # the pattern values; 4-15 paint
WHITE_PLAYER, GAME_PLAYER = playercolour.NEXT8, 0xFF
FIGURES = ('explorer', 'ship', 'infection', 'item', 'craft_part', 'green_cell', 'red_cell', 'worm', 'puff')
ROWS = {0: 'explorer', 1: 'explorer', 3: 'item', 6: 'worm'}          # rows of the game's table with pictures in the file
# record: (figure's sprites, 1 can be carried, has a puff); a higher record is in front, its puff in front of it
USE = {0: (4, 0, 0), 6: (2, 1, 1), 7: (2, 1, 1), 8: (4, 0, 1), 9: (4, 0, 1), 16: (0, 0, 1), 18: (6, 0, 1), 19: (4, 1, 1)}
USE.update({n: (4, 0, 1) for n in range(10, 16)})
DEATH = 16                                           # not-address: the record that puffs in the explorer's place
# figure, table of its graphics, sets, graphics a set, bytes in front of the graphic (its size, for the still picture)
GROUPS = (('infection', 'local.gfx.infection', 8, 4, 0), ('green_cell', 'local.gfx.green', 8, 4, 0), ('red_cell', 'local.gfx.red', 4, 1, 2),
          ('craft_part', 'local.gfx.part', 8, 1, 2), ('ship', 'local.gfx.ship', 1, 1, 0))
FIRST_COPY = {'infection': 0, 'red_cell': 8, 'green_cell': 12, 'craft_part': 20, 'ship': 24}
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True, figures=list(FIGURES),
                note='Key figure:address:row:byte (the graphic\'s address in the game\'s file, hex; the puff: its step 0-5); row and byte '
                     'of the graphic, not mirrored; nibbles: 1 the figure\'s colour, 2 black inside, 3 outline, 4-15 the Spectrum\'s.')
scenery_map = scenerypaint.ula_map
VIS_METHOD = ('at every paint of a figure\'s cells, the ink of the cells before and after on the build\'s own screen; the original: '
              'cells whose ink the same paint changes')


def is_fantastic_voyage(snap):
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures: from the game's own graphics
# ---------------------------------------------------------------------------------------------

def _w(m, a):
    return m[a] | m[a + 1] << 8


def shifted(m, a):
    """A graphic ready to draw (x offset, bytes a row, lines, rows from the bottom up) -> (x offset, W, H, {(x, y)} ink, y 0 on top)"""
    ox, w, h = m[a], m[a + 1], m[a + 2]
    return ox, w, h, frozenset((8 * (k % w) + b, h - 1 - k // w) for k in range(w * h) for b in range(8) if m[a + 3 + k] & 0x80 >> b)


def plain(m, a):
    """A graphic the game shifts itself (lines, 2 bytes a row, from the bottom up) -> (0, 2, H, ink); it takes 16 lines at most."""
    h = m[a]
    n = min(h, 16)
    return 0, 2, n, frozenset((8 * (k % 2) + b, n - 1 - k // 2) for k in range(2 * n) for b in range(8) if m[a + 1 + k] & 0x80 >> b)


def norm(ink):
    x0, y0 = min(x for x, _ in ink), min(y for _, y in ink)
    return frozenset((x - x0, y - y0) for x, y in ink)


def turned(ink):
    w = max(x for x, _ in ink)
    return norm({(w - x, y) for x, y in ink})


def _notes():
    path = os.path.join(rc.HERE, 'games', NAME + '.md')
    return open(path, encoding='utf-8').read() if os.path.exists(path) else ''


class Art:
    """Every picture: .static [(figure, address)] for the 32 places of the table's own rows, .steps the puff's 6 steps, .sources
    [(figure, address)] the graphics copied to RAM; .pic[key] = (x offset, W, H, ink); .vals[key] = {(x, y): value} round the graphic."""

    def __init__(self, m, outline=True):
        self.static, self.sources, self.pic = [None] * 32, [], {}
        for row, who in ROWS.items():
            for k in range(8):
                a = _w(m, GTAB + 16 * row + 2 * k)
                self.pic[who, a] = shifted(m, a)
                self.static[8 * sorted(ROWS).index(row) + k] = who, a
        for who, site, n, each, skip in GROUPS:
            for i in range(n * each):
                a = _w(m, S(site) + 2 * i) + skip
                if (who, a) not in self.pic:
                    self.pic[who, a] = plain(m, a)
                    self.sources.append((who, a))
        self.vals, self.body = {}, {}
        over, bad = figmask.overrides(_notes())
        if bad:
            raise ValueError(bad[0])
        for who in FIGURES[:-1]:
            keys = [k for k in self.pic if k[0] == who]
            for k, b in zip(keys, figmask.body_masks([(8 * self.pic[k][1], self.pic[k][2], self.pic[k][3]) for k in keys], None, over.get(who, ()))):
                self.body[k] = set(b.body)
                self.vals[k] = self.values(self.pic[k][3], self.body[k], outline)
        self.puffs(m, outline)

    @staticmethod
    def values(ink, body, outline):
        v = {p: INSIDE for p in body}
        v.update({p: INK for p in ink})
        if outline:
            v.update({p: RING for p in figoutline.outline(set(body) | set(ink))})
        return v

    def puffs(self, m, outline):
        """The puff's steps as the game leaves the screen: three pictures ORed over each other, then taken out one by one. What is
        taken out is black (the game rubs the figure under it out too); the last step is all black."""
        adr = [_w(m, S('local.gfx.puff') + 2 * k) for k in range(6)]
        p = [shifted(m, a) for a in adr]
        if len({q[:3] for q in p}) != 1 or p[:3] != p[3:]:
            raise ValueError('the puff\'s pictures are not of one size')
        self.puff_ink = [q[3] for q in p[:3]]
        self.steps, lit = [('puff', k) for k in range(6)], set()
        every = set().union(*self.puff_ink)
        for k in range(6):
            if k < 3:
                lit |= self.puff_ink[k]
                v = self.values(lit, lit, outline)
            else:
                lit = lit - self.puff_ink[k - 3]
                v = {q: INSIDE for q in every}
                v.update({q: INK for q in lit})
                if lit and outline:
                    v.update({q: RING for q in figoutline.outline(every)})
            self.pic['puff', k] = p[k][:3] + (frozenset(lit if k < 3 else every),)
            self.vals['puff', k], self.body['puff', k] = v, every

    def colour(self, key, cmap):
        """A colour map on a picture: key figure:address:row:byte -> [check byte, ?, 8 nibbles, see-through mask]."""
        v = dict(self.vals[key])
        ent = rc.entries(cmap or {})
        if ent:
            ink = self.pic[key][3]
            for (x, y) in self.vals[key]:
                e = ent.get('%s:%s:%d:%d' % (key[0], '%04X' % key[1] if key[0] != 'puff' else key[1], y, x // 8)) if x >= 0 else None
                if e and e[0] == sum(0x80 >> b for b in range(8) if ((x & ~7) + b, y) in ink):
                    n = int(e[2][x & 7], 16) if isinstance(e[2], str) else e[2][x & 7]
                    if len(e) > 3 and e[3] & 0x80 >> (x & 7):
                        v.pop((x, y))
                    elif n:
                        v[x, y] = n
        return v

    def cut(self, key, cmap=None):
        """-> (columns, rows, patterns, left ink column, right ink column, top ink line): the ink's left top pixel at (1, 1)."""
        ink = self.pic[key][3]
        x0, x1, y0, y1 = min(x for x, _ in ink), max(x for x, _ in ink), min(y for _, y in ink), max(y for _, y in ink)
        cols, rows = (x1 - x0 + 3 + 15) // 16, (y1 - y0 + 3 + 15) // 16
        v = self.colour(key, cmap)
        out = bytearray()
        for r in range(rows):
            for c in range(cols):
                for y in range(16):
                    for x in range(0, 16, 2):
                        p = [v.get((x0 - 1 + 16 * c + x + i, y0 - 1 + 16 * r + y), 0) for i in (0, 1)]
                        out.append(p[0] << 4 | p[1])
        return cols, rows, bytes(out), x0, x1, y0


GFX_MD5 = None


def _gfx(m):
    """The pictures a build depends on."""
    d = hashlib.md5()
    a = Art(m)
    for k in a.static + a.steps + a.sources:
        d.update(repr((k, a.pic[k][:3], sorted(a.pic[k][3]))).encode())
    return d.hexdigest()


class Layout:
    """The sprite memory's plan, the hook page's tables and the pattern pages."""

    def __init__(self, m, outline=True, cmap=None):
        self.art = art = Art(m, outline)
        data, slot, tile, tiles = bytearray(), {}, {bytes(128): 255}, bytearray(range(128))

        def parts(key):
            """A picture in the file: its parts' patterns, each sent once -> the place of its list in TILES."""
            at, p = len(tiles), art.cut(key, cmap)[2]
            for k in range(0, len(p), 128):
                if p[k:k + 128] not in tile:
                    tile[p[k:k + 128]] = len(data) // 128
                    data.extend(p[k:k + 128])
                tiles.append(tile[p[k:k + 128]])
            return at

        def add(key):
            """-> (place in TILES, 8 when it is another picture's mirror image)"""
            q = norm(art.pic[key][3])
            for shape, flip in ((q, 0), (turned(art.pic[key][3]), 8)):
                if (key[0], shape) in slot and not cmap:
                    return slot[key[0], shape], flip
            slot[key[0], q] = parts(key)
            return slot[key[0], q], 0
        ent = bytearray(b'\xFF' + bytes(7)) * (COPY0 + COPY_N)

        def entry(k, key, n, flip):
            ox, _w8, h, _ink = art.pic[key]
            cols, rows, _p, x0, x1, y0 = art.cut(key)
            left = x0 - (16 * cols - 2 - (x1 - x0)) if flip else x0 - 1
            ent[8 * k:8 * k + 8] = bytes((n, cols, rows, flip, ox, 32 + left, 32 - h + y0, 0))
        for k, key in enumerate(art.static):
            entry(k, key, *add(key))
        for k, key in enumerate(art.steps):
            entry(PUFF0 + k, key, parts(key), 0)
        self.nstatic = len(data) // 128
        # the copies' own places: (first pattern of the group, flags): 1 send it, 8 mirrored, 16 the infection's two halves
        cpy, at, inset, need = [None] * COPY_N, self.nstatic, {}, {}
        for who, site, n, each, skip in GROUPS:     # a set's pictures one after the other, equal ones once
            for s in range(n):
                k = 0
                for i in range(each):
                    a = _w(m, S(site) + 2 * (s * each + i)) + skip
                    if (who, a) not in inset:
                        inset[who, a] = k
                        k += len(art.cut((who, a))[2]) // 128
                need[who] = max(need.get(who, 0), k)
        for who, n0 in FIRST_COPY.items():
            for k in range(8 if who in ('infection', 'green_cell', 'ship') else 4):
                send = k < 4 and (who == 'green_cell' or k == 0 or who == 'infection' and k == 2)
                cpy[n0 + k] = at, send * 1 | (8 if k > 3 else 0) | (16 if who == 'infection' else 0)
            at += need[who] * (2 if who == 'infection' else 1)
        if need['infection'] != 8 or at > 128 or len(tiles) > 255:
            raise ValueError('%d patterns (%d in the file): the sprite memory holds 128' % (at, self.nstatic))
        self.used = at
        src = bytearray()
        data.extend(bytes(-len(data) % 8192))
        for key in art.sources:
            cols, rows, p, x0, x1, y0 = art.cut(key, cmap)
            if len(data) % 8192 + len(p) > 8192:
                data.extend(bytes(-len(data) % 8192))
            page, off = divmod(len(data), 8192)
            data.extend(p)
            h = art.pic[key][2]
            src += key[1].to_bytes(2, 'little') + bytes((2 * PAT_BANK + page,)) + (WINDOW + off).to_bytes(2, 'little') + bytes(
                (cols * rows, cols, rows, 32 - h + y0, 32 + x0 - 1, 32 + 23 - x1 - (16 * cols - 2 - (x1 - x0)), inset[key]))
        if len(data) > PAT_BANKS * BANK or len(src) + 2 > TILES - SRC or self.nstatic > 2 * PAGE_N:
            raise ValueError('the pictures do not fit their pages')
        self.data = bytes(data).ljust(PAT_BANKS * BANK, b'\0')
        lut = bytearray(b'\xFF' * 128)
        for i in range(80):
            a = _w(m, GTAB + 2 * i)
            if i // 8 in ROWS:
                lut[i] = 8 * sorted(ROWS).index(i // 8) + i % 8
            elif COPIES <= a < COPIES + COPY_N * COPY_LEN and (a - COPIES) % COPY_LEN == 0:
                lut[i] = COPY0 + (a - COPIES) // COPY_LEN
        rec, n, self.groups = bytearray(4 * 22), 0, {}
        for r in sorted(USE):
            fig, carry, puff = USE[r]
            self.groups[r] = n, fig, n + fig, PUFFN * puff
            rec[4 * r:4 * r + 4] = bytes((n, fig, n + fig, carry))
            n += fig + PUFFN * puff
        rec[4 * DEATH:4 * DEATH + 2] = bytes((0, USE[0][0]))         # rubbed out: the explorer's picture
        if n != NSPR:
            raise ValueError('%d sprites' % n)
        self.tables = {LUT: bytes(lut), REC: bytes(rec), CPY: b''.join(bytes(q) for q in cpy), ENT: bytes(ent), SRC: bytes(src) + bytes(2),
                       TILES: bytes(tiles)}


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

def _flat(snap):
    return bytes(BANK) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def _rom():
    from skoolkit import ROM128
    with open(ROM128[1], 'rb') as f:
        return f.read()


class Patch:
    name = 'Fantastic Voyage figures -> hardware sprites (hook page at slot 1, the plotter\'s stores as loads)'
    uses_printer_buffer = False
    hook_page_data = b''
    max_tail = 0x100                                 # not-address: bytes the tail may use

    def __init__(self, prof=None, cmap=None, sprites=True, outline=True, player=WHITE_PLAYER):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.sprites, self.outline, self.player = sprites, outline, player
        self.code = bytes.fromhex(h['page'])
        if len(self.code) > ENT - CODE:
            raise ValueError('the hook code runs into its tables')
        setup = bytearray(bytes.fromhex(h['setup']))
        setup[y['player'] - SETUP_ORG + 1] = player
        self.stub_extra, self.setup_call = (bytes(setup), SETUP_ORG) if sprites else (b'', None)
        self.cmap = cmap if cmap is not None else _load_map()
        self.tail_addr, self.extra_banks, self.page, self.sites = TAIL, {}, b'', []
        if not sprites:
            return
        self.slot1 = (HOOK_PAGE, REGBLOCK)
        self.altrom, self.ram_slot1_after_alt = (CODE, CODE), True      # Sinclair's ROM in slot 0 whatever the Next's own; slot 1 the RAM page
        to = lambda name, e, op=0xCD: (S(name), T.expected(name)[:3], bytes((op,)) + y[e].to_bytes(2, 'little'))
        self.sites = [to('local.mover', 'e_move', 0xC3), to('local.carry.item', 'e_carry'), to('local.carry.part', 'e_carry'),
                      to('local.erase.figure', 'e_erase'), to('local.puff.draw', 'e_puff'), to('local.puff.erase', 'e_unpuff'),
                      to('local.copy.start', 'e_make', 0xC3), to('local.room.row', 'e_row'), to('local.room.done', 'e_done'),
                      to('screen.clear', 'e_clear', 0xC3),
                      to('local.still.draw', 'e_still'), to('local.fixture.draw', 'e_plot'), to('local.barrier.draw', 'e_plot'),
                      to('local.fixture.erase', 'e_rub')]
        self.sites += [(a, b'\x77', b'\x7E') for a in STORES]
        for name in ('explorer', 'puff', 'infection', 'item', 'green.still', 'green.moving', 'red', 'worm', 'part'):
            self.sites.append(to('local.paint.' + name, 'p_paint', T.expected('local.paint.' + name)[0]))

    def make(self, m):
        """The hook page and the patterns from the game's memory."""
        self.plan = Layout(m, self.outline, self.cmap)
        rom = _rom()
        page = bytearray(b'\xFF' * CODE_N)
        page[:len(self.code)] = self.code
        for a, t in self.plan.tables.items():
            page[a - CODE:a - CODE + len(t)] = t
        page[VARS - CODE:LUT - CODE] = bytes(LUT - VARS)
        page[IRQ_ROM[0] - CODE:IRQ_ROM[1] - CODE] = rom[IRQ_ROM[0]:IRQ_ROM[1]]
        self.page, self.pats = bytes(page), self.plan.data

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7 or not snap.port7ffd & 16:
            raise ValueError('Fantastic Voyage patch expects the 128K snapshot with bank 0 at 0xC000 and ROM 1')
        mem = _flat(snap)
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Fantastic Voyage dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        ram = bytearray(mem)
        if self.sprites:
            self.make(mem)
            self.extra_banks = {HOOK_PAGE // 2: self.page + bytes((0 if self.outline else 1,)) + bytes(CODE_N - 1)}
            self.extra_banks.update({PAT_BANK + k: self.pats[k * BANK:(k + 1) * BANK] for k in range(PAT_BANKS)})
        for a, old, new in self.sites:
            if bytes(ram[a:a + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a:a + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * BANK:(k + 1) * BANK]) for k in (1, 2, 3))


def _load_map():
    from . import coloursheet as cs
    p = rc.build_colours_path(COLOURS)
    return cs.load(p) if os.path.exists(p) else {}


class _Peek:
    def __init__(self, peek):
        self.peek = peek

    def __getitem__(self, a):
        return self.peek(a)


def colour_identity(peek):
    """What a colour map's keys mean and which pictures they belong to (the build leaves the game's graphics as they are)."""
    return dict(schema=1, game=NAME, engine=NAME, keys='figure:address:row:byte v1', geometry=None, inputs={'graphics': _gfx(_Peek(peek))})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: the pattern banks and the picture tables of the hook page change."""
    banks, peek = rc.banks(nex), rc.nex_peek(nex)
    k = HOOK_PAGE // 2
    code = bytes.fromhex(load_profile()['hooks']['page'])
    if k not in banks or bytes(banks[k][:len(code)]) != code:
        raise ValueError('not a Fantastic Voyage sprite build of this version')
    p = Patch(cmap=cmap, outline=banks[k][CODE_N] == 0)
    p.make(_Peek(peek))
    new = {k: p.page[:REGBLOCK - CODE] + bytes(banks[k][REGBLOCK - CODE:])}
    new.update({PAT_BANK + i: p.pats[i * BANK:(i + 1) * BANK] for i in range(PAT_BANKS)})
    out, changed = rc.splice(nex, new)
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# The build as a machine
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it: the pattern pages at slot 5, the sprite palette, the clip window; the game's port reads from .feed."""

    def __init__(self, sim, pats, **kw):
        self.pats, self.held, self.pal, self.clip, self.bad, self.feed, self.torn, self.was = pats, None, {}, [], [], None, 0, None
        hooklib.NextModel.__init__(self, sim, t_line=228, lines=311, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == hwaddr.NR_MMU0 + 5:
            if self.held is None and v != SLOT5:
                self.held = m[WINDOW:WINDOW + 8192]
            k = (v - 2 * PAT_BANK) * 8192
            if v == SLOT5:
                if self.held is not None:
                    m[WINDOW:WINDOW + 8192], self.held = self.held, None
            elif 0 <= k < len(self.pats):
                m[WINDOW:WINDOW + 8192] = self.pats[k:k + 8192]
            else:
                self.bad.append('page %d at slot 5' % v)
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        hooklib.NextModel.nextreg(self, reg, v)

    def _attr(self, n, k, v):
        """A shown sprite changed while the beam is on its old or its new lines is torn for a frame."""
        a = self.attrs[n]
        if k == 0:
            self.was = tuple(a)
        hooklib.NextModel._attr(self, n, k, v)
        if k == 4 and self.was != tuple(a):
            y = self.line()
            for q in (self.was, a):                  # the pattern's own line there: an empty one shows nothing
                r = y - (q[1] - 32)
                k = (q[3] & 63) * 256 + (128 if q[4] & 0x40 else 0) + 8 * r
                if q[3] & 0x80 and 0 <= r < 16 and any(self.pattern[k:k + 8]):
                    self.torn += 1
                    break

    def read_port(self, regs, port):
        if self.feed is None or port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        return self.feed(regs, port)


def _rev16(v):
    return int(format(v, '016b')[::-1], 2)


_shapes = {}


def shape(pat):
    """A 4-bit pattern -> 16 rows of (opaque, ink) and the same turned round."""
    e = _shapes.get(pat)
    if e is None:
        rows = []
        for y in range(16):
            n = [v for b in pat[8 * y:8 * y + 8] for v in (b >> 4, b & 15)]
            op, ink = (sum(1 << (15 - x) for x, v in enumerate(n) if f(v)) for f in (lambda v: v, lambda v: v == INK or v > RING))
            rows.append((op, ink, _rev16(op), _rev16(ink)))
        e = _shapes[pat] = rows
    return e


def layer(nx, first=0, count=128):
    """-> (opaque rows, ink rows): 192 ints of 256 bits, bit 255 left; the higher sprite in front."""
    op, ink = [0] * 192, [0] * 192
    full = (1 << 256) - 1
    for a in nx.attrs[first:first + count]:
        if not a[3] & 0x80:
            continue
        if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 6 or a[4] & 0x3F:
            raise ValueError('not a plain 4-bit sprite: %s' % a)
        k = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        sh = 240 - ((a[0] | (a[2] & 1) << 8) - 32)
        for r, q in enumerate(shape(bytes(nx.pattern[k:k + 128]))):
            y = a[1] - 32 + r
            if 0 <= y < 192 and q[0]:
                o, i = q[2:] if a[2] & 8 else q[:2]
                o, i = (o << sh & full, i << sh & full) if sh >= 0 else (o >> -sh, i >> -sh)
                op[y] |= o
                ink[y] = ink[y] & ~o | i
    return op, ink


def _rows(px, x0, y0):
    """{(x, y)} at x0, y0 -> {line: int of 256 bits}, what lies outside the screen left out."""
    out = {}
    for x, y in px:
        x, y = x + x0, y + y0
        if 0 <= x < 256 and 0 <= y < 192:
            out[y] = out.get(y, 0) | 1 << (255 - x)
    return out


ROW_AT = [SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) for y in range(192)]


def screen_rows(m, base=0):
    return [int.from_bytes(bytes(m[a - base:a - base + 32]), 'big') for a in ROW_AT]


BEYOND = (1 << 48) - 1                              # not-address: the screen right of the 26 columns a room is printed in


class Picture:
    """What the original's screen holds of the figures and what the sprites must show, from the game's own memory at each event.
    The bodies are looked up by the shape of the live picture bytes: a wrong table in the build is not repeated here."""

    def __init__(self, m0, outline=True):
        self.art, self.known, self.cache = Art(m0, outline), {}, {}
        for key, v in self.art.vals.items():
            if key[0] == 'puff':
                continue
            ink = self.art.pic[key][3]
            x0, x1, y0 = min(x for x, _ in ink), max(x for x, _ in ink), min(y for _, y in ink)
            self.known.setdefault(norm(ink), (key[0], {(x - x0, y - y0): n for (x, y), n in v.items()}))
            self.known.setdefault(turned(ink), (key[0], {(x1 - x, y - y0): n for (x, y), n in v.items()}))
        self.stray, self.ink = [0] * 192, [0] * 192
        self.clear()

    def clear(self, room=False):
        """The screen cleared, or a room printed over the play area: what a figure had beyond its right edge stays in the original
        (a dot at the panel after the explorer has left to the right); no sprite shows it."""
        self.stray = [s | i & BEYOND if room else 0 for s, i in zip(self.stray, self.ink)]
        self.live, self.ink, self.rubbed = {}, [0] * 192, [0] * 192

    def at(self, m, kind, x, y, small):
        """The picture the game's own table gives for a type byte at a place -> (figure or None, {line: opaque}, {line: ink}, ink of the game)"""
        t = kind - 1 & 15
        a = _w(m, GTAB + 16 * (t + (8 if t < 2 and small else 0)) + (8 if kind & 64 else 0) + (x & 6))
        w, h = m[a + 1], m[a + 2]
        raw = bytes(m[a:a + 3 + w * h])
        k = raw, x & 0xFE, y
        if k in self.cache:
            return self.cache[k]
        if len(self.cache) > 20000:                  # not-address: pictures kept
            self.cache.clear()
        ox, w, h, ink = shifted(m, a)
        left, top = (x + ox & 255) & 0xF8, y - h + 1
        who, vals = self.known.get(norm(ink), (None, {})) if ink else (None, {})
        x0, y0 = (min(q for q, _ in ink), min(q for _, q in ink)) if ink else (0, 0)
        e = self.cache[k] = (who, _rows(vals, left + x0, top + y0), _rows([p for p, n in vals.items() if n == INK], left + x0, top + y0),
                             _rows(ink, left, top))
        return e

    def rub(self, rows):
        for y, v in rows.items():
            self.ink[y] &= ~v
            self.rubbed[y] |= v

    def add(self, rows):
        for y, v in rows.items():
            self.ink[y] |= v

    def old(self, m, ix):
        x, y, kind = m[OLD], m[OLD + 1], m[OLD + 2]
        return self.at(m, kind, x, y, m[ix + 4] & 1)[3]

    def colour(self, m, ix, who):
        """Palette offset the figure must have, None: the original shows it black on black."""
        r = (ix - RECS) // 8
        if r == 0:
            t = m[WARMTH]
            if m[ix + 4] & 1 or m[ROOMNO] == 0x34 or t >= 0x78:      # not-address: a room number, temperatures
                self.dark = False
                return PLAYER_PAL
            self.dark = t < 0x76                     # not-address: a temperature
            return None if self.dark else 2
        if who in ('item', 'craft_part') and m[ix + 4] & 2 and getattr(self, 'dark', False):
            return None
        return m[ix + 3] & 7 or None

    def draw(self, m, ix, erase=True):
        """A figure's turn (e_move) or its first picture in a room (e_carry). -> its name"""
        r = (ix - RECS) // 8
        if erase:
            self.rub(self.old(m, ix))
        who, op, ink, own = self.at(m, m[ix], m[ix + 1], m[ix + 2], m[ix + 4] & 1)
        self.add(own)
        pal = self.colour(m, ix, who)
        self.live[r, 0] = (who, op, ink, pal) if pal else (who, {}, {}, None)
        return who

    def erase(self, m, ix):
        r = (ix - RECS) // 8
        self.rub(self.old(m, ix))
        for q in [(r, 0), (r, 1)] + ([(0, 0)] if r == DEATH else []):
            self.live.pop(q, None)

    def puff(self, m, ix, k):
        r, x, y = (ix - RECS) // 8, m[ix + 1] & 0xF8, m[ix + 2] - self.art.pic['puff', 0][2] + 1
        own = _rows(self.art.puff_ink[k % 3], x, y)
        (self.add if k < 3 else self.rub)(own)
        v = self.art.vals['puff', k]
        self.live[r, 1] = ('puff', _rows(v, x, y), _rows([p for p, n in v.items() if n == INK], x, y), m[ix + 3] & 7)

    def layer(self):
        op, ink = [0] * 192, [0] * 192
        for q in sorted(self.live):
            _who, o, i, _pal = self.live[q]
            for y, v in o.items():
                op[y] |= v
                ink[y] = ink[y] & ~v | i.get(y, 0)
        return op, ink


class Build:
    """The whole build on a flat 64K, its hooks' page and the sprites; hook instructions are not counted as the game's."""

    def __init__(self, patch, mem, regs):
        from .sk import rw_simulator
        rom = _rom()
        self.patch = patch
        self.sim = rw_simulator()(bytearray(65536), {})
        self.m, self.R, self.ops = self.sim.memory, self.sim.registers, self.sim.opcodes
        self.nx = Model(self.sim, patch.pats)
        self.m[0:BANK] = rom[:CODE] + patch.page
        self.setup()
        self.m[BANK:] = mem[BANK:]
        for a, _old, new in patch.sites:
            self.m[a:a + len(new)] = new
        t = self.R[25]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[25] = self.nx.t_last = t
        y = patch.syms
        self.hook_end = y['rom_end']
        self.counted = {y[k] for k in ('e_move.c1', 'e_move.c2', 'e_make.c1', 'e_make.c2')} | set(
            range(y['p_paint'], y['figure']))
        self.fixed = self.game_regions()

    def game_regions(self):
        """The hook page's bytes no hook may change."""
        return [(CODE, ENT + 8 * COPY0), (SRC, VARS), (LUT, CODE + CODE_N)]       # not-address: the tables' sizes

    def setup(self):
        m, R, p = self.m, self.R, self.patch
        m[SETUP_ORG:SETUP_ORG + len(p.stub_extra)] = p.stub_extra
        R[12], R[24], n = 0xFFF0, p.setup_call, 0        # not-address: any stack
        while R[24] and n < 400000:                      # not-address: the pushed return address, 0
            self.ops[m[R[24]]]()
            n += 1
        self.done = n < 400000 and self.nx.nr.get(0x15) == 1 and self.nx.held is None

    def palette_ok(self):
        """Every colour the start-up sent is the figure's fixed one: the record's own ink in bright, the explorer's."""
        p = self.nx.pal
        return self.nx.clip == [0, 255, 0, 191] and self.nx.nr.get(0x4B) == 0 and all(
            (p.get(16 * n + INK), p.get(16 * n + INSIDE), p.get(16 * n + RING)) == (v, 0, 0)
            for n, v in enumerate(BRIGHT + (self.patch.player,)) if n)

    def page_ok(self):
        return all(self.m[a:b] == self.patch.page[a - CODE:b - CODE] for a, b in self.fixed)


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def _unpatched(m, sites):
    """The game's memory behind the screen, the patched bytes as in the original."""
    q = bytearray(m[GAME:])
    for a, old, _new in sites:
        q[a - GAME:a - GAME + len(old)] = old
    return q


EVENT = {MOVE: 'figure drawn', CARRY[0]: 'carried item enters', CARRY[1]: 'carried part enters', ERASE: 'figure rubbed out',
         PUFF: 'puff grows', UNPUFF: 'puff goes', ROW: 'row of a room printed', ROOM: 'room printed', CLEAR: 'screen cleared', MAKE: 'graphic copied',
         STILL: 'still picture drawn', PLOTS[0]: 'fixture drawn', PLOTS[1]: 'barrier drawn', RUB: 'fixture rubbed out', PAINT: 'scenery painted'}


SEQUELS = {MAKE + 1, MAKE + 2}                       # one-byte instructions inside a site: run as often as its first


def interiors(patch):
    return {a + k for a, old, _new in patch.sites for k in range(1, len(old))} - SEQUELS


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording on the original, then on the whole build. -> (Counter, examples[, states]); failures end in '!'."""
    from skoolkit import rzxplay as rp
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), {}
    want, clock = collections.deque(), [0, 0]
    inside = interiors(patch)

    def fail(k, *info):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((c['frames'],) + info)

    ran = collections.Counter()

    def on_pc(pc, sim):
        if pc == MAKE or pc in SEQUELS:
            ran[pc] += 1
            return None
        if pc != PASS:
            return fail('jump into a patched instruction', '%04X' % pc)
        m = flat64(sim.memory)
        R = list(sim.registers)
        sp = R[12]
        m[sp - DEAD:sp] = bytes(DEAD)
        want.append((R[:24] + R[26:28], zlib.crc32(bytes(m[GAME:])), zlib.compress(bytes(m[SCREEN:GAME]), 1), clock[0] + R[25]))

    def frame_end(sim):
        clock[0] += sim.registers[25]
        clock[1] += 1
    n, err = rzx.trace(rzx_path, {PASS, MAKE} | SEQUELS | inside, on_pc, stop=stop, on_frame_end=frame_end)
    if any(abs(ran[MAKE] - ran[a]) > 1 for a in SEQUELS):
        fail('jump into a patched instruction', dict(ran))
    if err:
        fail('the recording does not replay', str(err)[:80])
        return (c, dict(ex), states) if collect else (c, dict(ex))
    blocks = rp.parse_rzx(rzx_path)
    snap = blocks[0].obj
    ctx = rp.RZXContext(None)
    ctx.snapshot = snap
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    first = from_snapshot(Simulator, snap, config={'int_active': 0})
    mem = flat64(first.memory)
    b = Build(patch, mem, list(first.registers))
    if not b.done or not b.palette_ok():
        fail('the start-up routine did not finish, or left another palette')
    pic = Picture(mem, patch.outline)
    m, R, ops, nx, hook_end, counted = b.m, b.R, b.ops, b.nx, b.hook_end, b.counted
    watch = {a for a, _o, _n in patch.sites if a not in STORES} | {PASS}
    paints = set(PAINTS)
    pals, pace = {}, []
    st = {'t0': None, 'o0': None, 'pass': 0, 'ink': (), 'shown': None}

    def cells(ix):
        """The ink of the cells about to be painted: (address, ink) by the game's own rule."""
        w, h = m[S('local.paint.width')], m[S('local.paint.lines')]
        x, y = m[S('local.paint.place')], m[S('local.paint.place') + 1]
        n = ((((h - 1 & 255) >> 2 | (h - 1 & 3) << 6) + 1 & 255) >> 1 & 31) + 1
        return [ATTR + 32 * (y // 8 - j) + (x // 8 + i & 31) for j in range(n) for i in range(w)]

    def event(pc):
        ix = R[8] << 8 | R[9]
        c['event: ' + (EVENT.get(pc) or 'figure painted')] += 1
        if collect and pc in EVENT:
            k = pc, (m[ix] & 31) if pc not in (ROW, ROOM, CLEAR, MAKE) else 0, pc in (PUFF, UNPUFF) and R[3]
            if len(states.setdefault(k, [])) < collect and c['frames'] > 20 * len(states[k]):
                states[k].append((pc, list(R), bytes(_whole(m, patch.sites)), copy.deepcopy(nx.attrs)))
        if pc == MOVE:
            who = pic.draw(m, ix)
            c['drawn: %s' % who] += 1
            if who is None:
                fail('a picture the model does not know', '%04X' % ix, m[ix])
        elif pc in CARRY:
            pic.draw(m, ix, False)
        elif pc == ERASE:
            pic.erase(m, ix)
        elif pc in (PUFF, UNPUFF):
            pic.puff(m, ix, R[3] >> 1)
        elif pc == ROW:
            rows(R[6])
        elif pc in (ROOM, CLEAR):
            if pc == ROOM:
                rows(192)
                st['shown'] = None
            pic.clear(pc == ROOM)
        elif pc in paints:
            lst = cells(ix)
            col = m[ix + 3] & 7
            c['visible colour cells checked'] += len(lst)
            c['visible colour cells the original gives a figure'] += sum(1 for a in lst if m[a] & 7 != col)
            st['ink'] = [(a, m[a] & 7) for a in lst]

    def rows(h):
        """The rows above line h are printed: the figures' sprites there are gone, those below still on."""
        on = {n: a[1] - 32 for n, a in enumerate(nx.attrs) if a[3] & 0x80}
        if h == 32:                                  # not-address: the play area's first line
            st['shown'] = on
            c['rooms printed over shown figures'] += bool(on)
            return
        if any(y < h - 8 for y in on.values()):
            fail('a sprite left on a printed row', h, sorted(on.items())[:4])
        if any(n not in on for n, y in (st['shown'] or {}).items() if y >= h - 8):
            fail('a sprite off before its row is printed', h)

    def painted():
        n = sum(1 for a, v in st['ink'] if m[a] & 7 != v)
        st['ink'] = ()
        if n:
            c['visible colour cells with a figure\'s colour'] += n
            fail('a figure\'s colour in a cell', n)

    def at_pass():
        i = st['pass']
        st['pass'] += 1
        if not want:
            return
        regs, crc, scr, t = want.popleft()
        if R[:24] + R[26:28] != regs:
            fail('registers differ at the end of a pass', [(k, '%02X/%02X' % (u, v)) for k, (u, v) in enumerate(zip(regs, R[:24] + R[26:28])) if u != v][:5])
        q = _unpatched(m, patch.sites)
        sp = R[12]
        q[sp - DEAD - GAME:sp - GAME] = bytes(DEAD)
        if zlib.crc32(q) != crc:
            fail('memory differs at the end of a pass', i)
        o = zlib.decompress(scr)
        now = m[SCREEN:GAME]
        bad = [k for k in range(ATTR - SCREEN, GAME - SCREEN) if (o[k] ^ now[k]) & 0xF8]
        if bad:
            fail('a colour cell of another class', len(bad), '%04X' % (SCREEN + bad[0]))
        O, B = screen_rows(o, SCREEN), screen_rows(now, SCREEN)
        op, ink = layer(nx)
        eop, eink = pic.layer()
        if op != eop or ink != eink:
            y = next(y for y in range(192) if op[y] != eop[y] or ink[y] != eink[y])
            fail('the sprites are not the model\'s', y, hex(op[y] ^ eop[y]), hex(ink[y] ^ eink[y]))
        for f in pic.live.values():
            if f[3] is None:
                c['passes with a figure black on black, no sprite'] += 1
        for y in range(192):
            lost = O[y] & ~B[y] & ~op[y]
            c['stray dots the original leaves at the panel, passes x pixels (report)'] += (lost & pic.stray[y]).bit_count()
            lost &= ~pic.stray[y]
            if lost and not any(f[3] is None for f in pic.live.values()):
                fail('a pixel of the original is not shown', y, hex(lost))
                break
            more = B[y] & ~O[y] & ~pic.rubbed[y]
            if more:
                fail('a pixel on the build\'s screen the original does not have', y, hex(more))
                break
            c[OTHER] += (pic.ink[y] & ~O[y]).bit_count()        # the laser, a door or a fixture went over a figure
            c['figure pixels compared'] += (ink[y] & O[y]).bit_count()
            add = ink[y] & ~O[y] & ~pic.rubbed[y] & ~pic.ink[y]
            if add:
                fail('a sprite\'s figure pixel the original does not show', y, hex(add))
                break
            c['figure pixels another figure had rubbed out, whole here (report)'] += (ink[y] & ~O[y]).bit_count()
        for (r, half), f in pic.live.items():
            g = b.patch.plan.groups[r]
            for a in nx.attrs[g[2 * half]:g[2 * half] + g[2 * half + 1]]:
                if a[3] & 0x80 and a[2] >> 4 != f[3]:
                    fail('a figure in another colour', f[0], a[2] >> 4, f[3])
            if f[3]:
                pals.setdefault(f[0], collections.Counter())[f[3]] += 1
        c['passes'] += 1
        c['most sprites shown (report)'] = max(c['most sprites shown (report)'], sum(1 for a in nx.attrs if a[3] & 0x80))
        now_t = nx.now()
        if st['t0'] is None:
            st['t0'], st['o0'] = now_t, t
        else:
            c['T original (report)'], c['T build (report)'] = int(t - st['o0']), int(now_t - st['t0'])
            if c['passes'] % WINDOW_P == 0:          # scenes that play by themselves too: a room print, the end, a life lost
                if 'w' in st:
                    pace.append(((t - st['w'][0]) / (now_t - st['w'][1]), c['frames']))
                st['w'] = t, now_t
    for blk in blocks[1:]:
        if not isinstance(blk.obj, rp.InputRecording) or c['frames'] >= (stop or 1 << 60):
            continue
        tr = rp.RZXTracer.__new__(rp.RZXTracer)
        ctx.simulator, tr.context = b.sim, ctx
        tr.set_input_rec(blk.obj)
        nx.feed = tr.read_port
        left = tr.next_frame()
        try:
            while left >= 0:
                while left > 0:
                    pc = R[24]
                    if pc in watch:
                        if st['ink']:
                            painted()
                        if pc == PASS:
                            at_pass()
                        else:
                            event(pc)
                    op = m[pc]
                    if op == 0xDD or op == 0xFD:
                        r0 = R[15]
                        ops[op]()
                        k = 2 - ((R[15] ^ r0) & 1)
                    else:
                        ops[op]()
                        k = 2 if op == 0xED or op == 0xCB else 1
                    if CODE <= pc < hook_end and pc not in counted:
                        continue
                    left -= k
                c['frames'] += 1
                if progress and c['frames'] % 1000 == 0:
                    progress(c['frames'], c)
                if len(nx.events) > 20000:       # not-address: a number of events
                    del nx.events[:]
                if nx.bad:
                    fail('a wrong page', nx.bad.pop())
                if c['frames'] >= (stop or 1 << 60) or sum(v for k, v in c.items() if k.endswith('!')) > 40:
                    break
                left = tr.next_frame()
                if R[26]:
                    if m[pc] == 0x76:
                        R[24] = (R[24] + 1) & 0xFFFF
                    b.sim.accept_interrupt(R, m, 0)
        except Exception as e:                       # a port read too many, a model failure
            fail('the build\'s run stopped', '%s: %s' % (type(e).__name__, str(e)[:100]), '%04X' % R[24])
            break
    if nx.torn:
        fail('a sprite changed while the beam showed it', nx.torn)
    if m[V_BAD]:
        fail('a graphic the build does not know was copied', m[V_BAD])
    if not b.page_ok():
        fail('the hook page\'s code or tables changed')
    if nx.nr[7] & 3:
        fail('speed not given back')
    if nx.c['upload into a shown pattern!']:
        c['pattern bytes sent while a sprite shows the pattern (report)'] = nx.c['upload into a shown pattern!']
    if abs(len(want)) > 3 and not any(k.endswith('!') for k in c):
        fail('the build ran fewer passes', len(want))
    if not c['passes'] or not c['figure pixels compared']:
        fail('nothing verified')
    if c[OTHER] * 100 > c['figure pixels compared']:
        fail('too many figure pixels lost', c[OTHER])
    ex['slowest windows (pace, frame)'] = [(round(a, 4), b) for a, b in sorted(pace)[:5]]
    ex['colours'] = {k: dict(v) for k, v in pals.items()}
    return (c, dict(ex), states) if collect else (c, dict(ex))


WINDOW_P = 60                                        # not-address: passes a pace window has, about 0.9 seconds
OTHER = 'figure pixels the original lost to the laser, a door or a fixture (report)'


def _whole(m, sites):
    q = bytearray(m)
    for a, old, _new in sites:
        q[a:a + len(old)] = old
    return q


# ---------------------------------------------------------------------------------------------
# Unit tests: every picture of every figure, both ways, at the edges, by the game's own routines
# ---------------------------------------------------------------------------------------------

FILLED = S('local.fill.loop') + 6                     # not-address: its RET
BACK = TAIL                                          # a place the game never runs: the return address of a unit case
MAKERS = {'infection': ('local.make.infection', 'local.infection.number', 8), 'green_cell': ('local.make.green', 'local.random', 8),
          'red_cell': ('local.make.red', 'local.random', 4), 'craft_part': ('local.make.part', 'local.part.number', 8),
          'ship': ('local.make.ship', 'local.random', 1)}
SPOTS = ((0, 64), (2, 183), (44, 100), (94, 88), (140, 150), (192, 60), (190, 120), (6, 175))       # not-address: x, bottom line


class Pair:
    """The original and the build side by side from made-up states."""

    def __init__(self, patch, state, m0):
        from .sk import rw_simulator
        self.patch, (_pc, self.regs, self.base, _attrs) = patch, state
        self.o = rw_simulator()(bytearray(65536), {})
        self.o.set_tracer(self)
        self.b = Build(patch, self.base, self.regs)
        self.pic = Picture(m0, patch.outline)
        self.mem, self.watch = bytearray(self.base), None

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, *a):
        pass

    def run(self, pc, regs=(), speed=0):
        """One routine of the game from the state .mem to its RET, both ways -> [faults]; .mem is the original's after it."""
        b, o, f = self.b, self.o, []
        sp = self.regs[12] - 2
        self.mem[sp], self.mem[sp + 1] = BACK & 255, BACK >> 8
        R0 = list(self.regs)
        R0[12], R0[15] = sp, 0x85                    # not-address: any R will do
        for k, v in regs:
            R0[k] = v
        o.memory[:] = self.mem
        o.memory[:BANK] = _rom()
        b.m[BANK:] = self.mem[BANK:]
        for a, _old, new in b.patch.sites:
            b.m[a:a + len(new)] = new
        for s, R in ((o, o.registers), (b.sim, b.R)):
            t = R[25]
            R[:] = R0 + [0] * (len(R) - len(R0))
            R[24], R[25] = pc, t
            if s is b.sim:
                b.nx.t_last = t
                b.nx.set_speed(speed)
                t0 = b.nx.now()
            else:
                t1 = t
            n, m, ops = 0, s.memory, s.opcodes
            while R[24] != BACK:
                if self.watch is not None and s is b.sim and R[24] == FILLED:
                    self.watch.append(sum(1 for q in b.nx.attrs if q[3] & 0x80))
                ops[m[R[24]]]()
                n += 1
                if n > 400000:                       # not-address: instruction budget
                    return ['%s did not return' % ('the build' if s is b.sim else 'the original')]
        self.extra = b.nx.now() - t0 - (o.registers[25] - t1) / (1, 2, 4, 8)[speed]
        ro, rb = o.registers, b.R
        d = [k for k in CMP if ro[k] != rb[k]]
        if d:
            f.append('registers %s' % [(k, '%02X/%02X' % (ro[k], rb[k])) for k in d][:4])
        if b.nx.nr[7] & 3 != speed:
            f.append('the speed is not given back')
        if b.nx.held is not None or b.nx.bad:
            f.append('slot 5 is not given back')
            b.nx.nextreg(hwaddr.NR_MMU0 + 5, SLOT5)
        q = _unpatched(b.m, b.patch.sites)
        w = [k for k in range(GAME, 65536) if q[k - GAME] != o.memory[k] and not 0 < sp - k <= DEAD] if q != o.memory[GAME:] else []
        if w:
            f.append('memory differs: %s' % ' '.join('%04X' % k for k in w[:4]))
        if any(b.m[a] != 0x7E for a in STORES):
            f.append('a store left on')
        if any((x ^ y) & 0xF8 for x, y in zip(o.memory[ATTR:GAME], b.m[ATTR:GAME])):
            f.append('a colour cell of another class')
        self.before, self.mem = self.mem, bytearray(o.memory)
        return f

    def look(self):
        """The sprite layer against the model, the colours -> [faults]"""
        nx, f = self.b.nx, []
        if layer(nx) != self.pic.layer():
            f.append('the sprites are not the model\'s')
        for (r, half), q in self.pic.live.items():
            g = self.b.patch.plan.groups[r]
            if any(a[3] & 0x80 and a[2] >> 4 != q[3] for a in nx.attrs[g[2 * half]:g[2 * half] + g[2 * half + 1]]):
                f.append('a figure in another colour')
        return f

    def record(self, r, kind, x, y, colour=0x47, state=0):
        """Record r made up, its last place two pixels away."""
        a = RECS + 8 * r
        self.mem[a:a + 5] = bytes((kind, x, y, colour, state))
        self.mem[OLD:OLD + 3] = bytes((x + 2 & 255, y, kind))
        return (8, a >> 8), (9, a & 255)

    def figure(self, r, kind, x, y, colour=0x47, state=0, speed=0):
        ix = self.record(r, kind, x, y, colour, state)
        m = bytes(self.mem)
        f = self.run(MOVE, ix, speed)
        self.pic.draw(m, RECS + 8 * r)
        if not f and bytes(self.b.m[SCREEN:ATTR]) != m[SCREEN:ATTR]:
            f.append('the build draws on the screen')
        return f + self.look()


def _ret(p, at, also=None):
    """The instruction behind the CALL at a place becomes a RET, both ways (and the called routine one that does nothing)."""
    p.mem[at + 3] = 0xC9
    if also:
        p.mem[also] = 0xC9
    return True


def unit_tests(patch, states, m0, full=True):
    """-> Counter; failures end in '!'."""
    c = collections.Counter()
    if not states:
        return c
    p = Pair(patch, states[0], m0)
    if not p.b.palette_ok():
        c['palette!'] += 1
    n = [0]

    def result(label, f):
        c['%s%s' % (label, '!' if f else '')] += 1
        if f and c['  shown'] < 5:
            c['  shown'] += 1
            c['  %s: %s' % (label, '; '.join(f)[:160])] += 1

    def go(label, r, kind, colour=0x47, state=0, spot=None):
        n[0] += 1
        x, y = spot or SPOTS[(n[0] * 3) % 8]
        for sh in range(4):
            result(label, p.figure(r, kind, (x & 0xF8) + 2 * sh, y, colour, state, n[0] % 4))
    for who, (site, _var, _n) in MAKERS.items():     # the state's own copies went to another machine's sprite memory
        result('graphics copied: ' + who, p.run(S(site), ((8, RECS >> 8), (9, RECS & 255))))
    p.mem[WARMTH] = 0x80                             # not-address: a warm explorer
    for kind in (1, 2, 0x41, 0x42):
        for spot in SPOTS[::1 if full else 4]:
            go('explorer', 0, kind, spot=spot)
    for t in (0x77, 0x76, 0x75, 0x10):               # not-address: temperatures
        p.mem[WARMTH] = t
        go('explorer red or black', 0, 1)
        go('item carried', 6, 4, 0x47, 2)
        go('item on the ground', 7, 4, 0x47, 0)
        go('part carried', 19, 8, 0x47, 2) if t == 0x77 else None
    p.mem[WARMTH] = 0x80                             # not-address: a warm explorer
    go('explorer', 0, 1)
    for who, (site, var, sets) in MAKERS.items():
        for k in range(sets if full else 1):
            p.mem[S(var)] = k
            result('graphics copied: ' + who, p.run(S(site), ((8, RECS >> 8), (9, RECS & 255)), k % 4))
            if who == 'infection':
                for r in range(10, 16):
                    go(who, r, 3 | (0x40 if (r + k) & 1 else 0), 0x42 + (r + k) % 6)
                go(who, 10, 0x43 if k & 1 == 0 else 3, 0x43)
            elif who == 'ship':
                go(who, 0, 1, state=1)
                go(who, 0, 0x42, state=1)
            else:
                r, t, col = {'green_cell': (8, 5, 0x44), 'red_cell': (9, 6, 0x42), 'craft_part': (19, 8, 0x47)}[who]
                go(who, r, t, col)
                go(who, r, t | 0x40, col)
    for kind in (4, 0x44):
        go('item', 6, kind)
        go('item', 7, kind)
    for k, at in enumerate(PAINTS):                  # the cells of a picture just drawn, over cells of every colour
        go('explorer', 0, 1)
        p.mem[ATTR:GAME] = bytes((i * 7 + k) & 0x7F for i in range(GAME - ATTR))
        was = bytes(p.mem[ATTR:GAME])
        if p.mem[at] == 0xCD:
            p.mem[at + 3] = 0xC9
        f = p.run(at, ((8, RECS >> 8), (9, RECS & 255)), k % 4)
        if any((x ^ y) & 7 for x, y in zip(was, p.b.m[ATTR:GAME])):
            f.append('a cell takes the figure\'s colour')
        result('cells painted', f + ([] if bytes(p.mem[ATTR:GAME]) != was else ['the original paints nothing']))
    for kind in (7, 0x47):
        for col in range(0x40, 0x48):                # not-address: colour bytes, black too
            go('worm', 18, kind, col, spot=SPOTS[col & 3])
    # a puff over each figure that can have one, step by step, then the figure rubbed out
    for r in (6, 8, 9, 10, 15, 16, 18, 19):
        x, y = SPOTS[r % 8]
        ix = p.record(r, 14, x, y, 0x41 + r % 7)
        for step in range(6):
            m, a = bytes(p.mem), _w(m0, S('local.gfx.puff') + 2 * step)
            more = ix + ((2, 0), (3, 2 * step), (4, a >> 8), (5, a & 255), (6, y), (7, x))
            f = p.run(PUFF if step < 3 else UNPUFF, more, step % 4)
            p.pic.puff(m, RECS + 8 * r, step)
            result('puff', f + p.look())
        kind = {6: 4, 8: 5, 9: 6, 16: 1, 18: 7, 19: 8}.get(r, 3)
        ix = p.record(r, kind, x, y, 0x41 + r % 7)
        m = bytes(p.mem)
        f = p.run(ERASE, ix, r % 4)
        p.pic.erase(m, RECS + 8 * r)
        result('figure rubbed out', f + p.look())
    def shown():
        return {n: q[1] - 32 for n, q in enumerate(p.b.nx.attrs) if q[3] & 0x80}

    def fill():
        """Sprites shown down the whole play area, by the game's own figure turns."""
        p.pic.clear()
        f = []
        for i, r in enumerate((0, 8, 9, 10, 11, 12, 13, 14, 15, 18, 19)):
            kind = {0: 1, 8: 5, 9: 6, 18: 7, 19: 8}.get(r, 3)
            f += p.figure(r, kind, 16 * i, 58 + 12 * i, 0x47)       # not-address: places
        return f
    p.run(CLEAR)
    for k in range(4):
        fl = fill()
        for h in range(32, 192, 8):                  # not-address: the 20 rows of a room print
            was = shown()
            fl += p.run(ROW, ((6, h), (7, 0), (2, 5), (3, 6), (4, 7), (5, 8)), k) if _ret(p, ROW) else []
            now = shown()
            if any(y < h for y in now.values()) or {n for n, y in was.items() if y >= h} != set(now):
                fl.append('row %d: the wrong sprites went off' % h)
        fl += fill()
        fl += p.run(ROOM, (), k) if _ret(p, ROOM, S('local.room.things')) else []
        if shown():
            fl.append('sprites left on')
        result('room printed: sprites off row by row', fl)
        fl = fill()
        p.watch = []
        fl += p.run(CLEAR, (), k)
        if shown():
            fl.append('sprites left on')
        if len(p.watch) != 3 or not p.watch[0] > p.watch[1] > p.watch[2] > 0:
            fl.append('the clear does not take them off third by third: %s' % p.watch)
        p.watch = None
        result('screen cleared: sprites off by thirds', fl)
    p.pic.clear()
    for k, (pc, R, mem, _a) in enumerate(states[1:]):    # captured: what stays on the ULA is drawn as the original draws it
        if pc not in (STILL, *PLOTS, RUB):
            continue
        p.mem = bytearray(mem)
        p.mem[pc + 3] = 0xC9
        f = p.run(pc, tuple((i, v) for i, v in enumerate(R) if i not in (12, 24, 25)), k % 4)
        if p.b.m[SCREEN:ATTR] != p.mem[SCREEN:ATTR]:
            f.append('the picture differs from the original\'s')
        result(EVENT[pc], f)
    k0 = p.b.nx.torn                                 # a figure's turn, a carried item, a puff and a rub-out from every video line
    for who, (site, _var, _n) in MAKERS.items():
        p.run(S(site), ((8, RECS >> 8), (9, RECS & 255)))
    p.run(CLEAR)
    p.pic.clear()
    fl = []
    for line in range(0, 311, 3 if full else 9):     # not-address: lines
        p.b.nx.real, p.b.nx.t_last = line * 228.0, p.b.R[25]
        fl += p.figure(8, 5 | (line & 1) << 6, 40 + 2 * (line % 40), 100 + line % 3, 0x44)     # not-address: a place
        p.b.nx.real, p.b.nx.t_last = line * 228.0, p.b.R[25]
        fl += p.figure(6, 4 | (line & 1) << 6, 40 + 2 * (line % 40), 100 + line % 3)       # an item: its turn is short
        p.b.nx.real, p.b.nx.t_last = line * 228.0, p.b.R[25]
        ix = p.record(8, 14, 60, 120, 0x44)
        a = _w(m0, S('local.gfx.puff') + 2 * (line % 3))
        p.pic.puff(bytes(p.mem), RECS + 64, line % 3)    # not-address: record 8
        fl += p.run(PUFF, ix + ((2, 0), (3, 2 * (line % 3)), (4, a >> 8), (5, a & 255), (6, 120), (7, 60)))
    if p.b.nx.torn > k0:
        fl = ['%d sprites changed while the beam showed them' % (p.b.nx.torn - k0)]
    result('no sprite changed under the beam', fl[:2])
    if p.b.m[V_BAD]:
        c['a graphic the build does not know!'] += 1
    return c


# ---- broken builds ------------------------------------------------------------------------------------------------------

def _without(patch, *addrs):
    q = copy.copy(patch)
    q.sites = [s if s[0] not in addrs else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def _page(patch, *edits):
    """edits: (address in the hook page, the bytes there, new bytes)"""
    q, page = copy.copy(patch), bytearray(patch.page)
    for a, old, new in edits:
        if bytes(page[a - CODE:a - CODE + len(old)]) != old:
            raise ValueError('negative control: %04X holds %s' % (a, bytes(page[a - CODE:a - CODE + len(old)]).hex()))
        page[a - CODE:a - CODE + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch, m0):
    y, page = patch.syms, patch.page
    find = lambda sym, b: y[sym] + page[y[sym] - CODE:].index(b)
    flips = [(ENT + 8 * k + 3, page[ENT - CODE + 8 * k + 3:ENT - CODE + 8 * k + 4], b'\0') for k in range(PUFF0)]
    flips += [(CPY + 2 * k + 1, page[CPY - CODE + 2 * k + 1:CPY - CODE + 2 * k + 2], bytes((page[CPY - CODE + 2 * k + 1] & 0xF7,))) for k in range(COPY_N)]
    plain = copy.copy(patch)
    plain.pats = Layout(m0, False, patch.cmap).data
    setup = bytearray(patch.stub_extra)
    setup[y['palette'] - SETUP_ORG + 16 * 4 + INK] ^= 0x03
    colour = copy.copy(patch)
    colour.stub_extra = bytes(setup)
    r = find('e_move.r', b'\xD6')
    k = find('e_plot', b'\x3E\x7E')
    dark = find('figure', b'\xFE\x76')
    return [('figures still drawn on the ULA', _without(patch, *STORES)),
            ('figures still painted in the cells', _without(patch, *PAINTS)),
            ('sprites left on in a new room', _without(patch, ROOM, ROW)),
            ('every sprite off at the first row of a room', _page(patch, (find('e_row', b'\x7B\xCD'), b'\x7B', b'\x9F'))),
            ('sprites left on after a clear', _without(patch, CLEAR)),
            ('sprites written under the beam', _page(patch, (y['beam.n'] + 1, b'\x23', b'\0'))),
            ('a dead figure stays', _without(patch, ERASE)),
            ('the explorer stays after his puff', _page(patch, (REC + 4 * DEATH + 1, b'\4', b'\0'))),
            ('no puff', _without(patch, PUFF, UNPUFF)),
            ('copied graphics not sent', _without(patch, MAKE)),
            ('R not given back', _page(patch, (r + 1, page[r + 1 - CODE:r + 2 - CODE], bytes((page[r + 1 - CODE] ^ 1,))))),
            ('mirrored pictures not turned', _page(patch, *flips)),
            ('a wrong figure colour', colour),
            ('outline missing', plain),
            ('stores left on after a fixture', _page(patch, (k + 1, b'\x7E', b'\x77'))),
            ('the explorer shown when he is black', _page(patch, (dark + 1, b'\x76', b'\0'))),
            ('a carried item shown with him', _page(patch, *((REC + 4 * n + 3, b'\1', b'\0') for n in (6, 7))))]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

NEG_FRAMES = 700                                     # not-address: frames of a negative control's replay, when the unit cases miss it


def boot_check(nex, z80, patch):
    """Boot the .nex through its start-up, with and without NEXLOAD: registers and memory are the snapshot's (the patched bytes and
    the start-up tail apart), the hook page is at slot 1."""
    from . import nextboot, z80tonex as zt
    n, bad = len(zt.build_tail(zt.Z80Snapshot(z80), TAIL, getattr(patch, 'slot1', None),
                                      patch.sprites, patch.sprites)[0]), []
    for nexload in (False, True):
        bad += [(nexload, *b) for b in nextboot.check(nex, z80, patch, (TAIL, TAIL + n), nexload=nexload)]
    return bad


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    ok, first = True, None
    for label, end, p in (('Plain', '.nex', Patch(sprites=False)), ('Sprites', '_sprites.nex', Patch()),
                          ('No outline', '_nooutline.nex', Patch(outline=False)), ('Player', '_player.nex', Patch(player=GAME_PLAYER))):
        path = os.path.join(str(out), name + end)
        zt.convert(str(z80), path, TAIL, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(path, str(z80), p)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                        'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = ok and not bad
        first = p if label == 'Sprites' else first
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    toggles.update(playercolour.toggle(name + '_player.nex'))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def auto(a, z80, name, out, say):
    from .z80tonex import Z80Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (the plotter\'s stores as loads; each record\'s sprites set at its turn)' % NAME)
    ok, patch = build(z80, out, name, say)
    say('Patterns  : %d of 128 in the sprite memory (%d from the start, the others when the game copies a graphic); %d sprites' % (
        patch.plan.used, patch.plan.nstatic, NSPR))
    m0 = _flat(Z80Snapshot(str(z80)))
    for i, r in enumerate(list(a.rzx or [])):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        flat = [q for k in sorted(states) for q in states[k]]
        flat.sort(key=lambda q: q[0] != MOVE)        # the unit cases start from a figure's turn in play
        u = unit_tests(patch, flat, m0)
        if not any(k.startswith('explorer') for k in u):
            fails['no unit case ran'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        outcome = {}
        for nm, q in negative_patches(patch, m0):
            hit = any(k.endswith('!') for k in unit_tests(q, flat, m0, full=False))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
            outcome[nm] = hit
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
        say('Unit      : %d cases (%s); negative controls: %d of %d caught' % (
            sum(v for k, v in u.items() if not k.startswith('  ')), ', '.join('%s %d' % q for q in sorted(u.items()) if not q[0].startswith('  ')),
            len(outcome) - len(missed), len(outcome)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  shown':
                say('           %s' % k[:240])
        say('Visible   : method: %s; %d cells checked, %d with a figure\'s colour in the build, %d in the original' % (
            VIS_METHOD, c['visible colour cells checked'], c['visible colour cells with a figure\'s colour'],
            c['visible colour cells the original gives a figure']))
        say('Verify    : %s  %d frames, %d passes, %d figures drawn, %d figure pixels -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['event: figure drawn'], c['figure pixels compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
        if c['T build (report)']:
            say('Pace      : %d T in the original, %d in the build at the same place of the game: %.4f' % (
                c['T original (report)'], c['T build (report)'], c['T original (report)'] / c['T build (report)']))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes', 'figure pixels compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
