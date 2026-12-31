"""Zombie Calavera Prologue (Ubhres Productions, 2010, 48K) - engine 'zombie_calavera_prologue': the figures as hardware
sprites. Facts and decisions: games/zombie_calavera_prologue.md; hooks: asm/zombie_calavera_prologue_hooks.asm; places:
docs/sites/zombie_calavera_prologue.json.

The game draws every figure through one sprite library (background tile OR figure, cell by cell). The build sets the
figures' graphics to zero in the game's memory, so the library does the same work in the same time and stores scenery
only; after each redraw one hook puts hardware sprites where the library's own records say the figures are. While the library
rebuilds a room (four or five frames, from the top), and when a figure goes or comes, the redraw calls a step: old figures go
and new ones come when it has drawn their place, as in the original; the wipe takes them the same way. The pictures
come from the user's file: 17 frames. Three looks, the same code, only the patterns and the palette differ (LOOKS): the
default has every figure solid black as the original draws it, with no outline (a line round it would give away a figure the
original hides on black ground); the coloured look (NXC option) has one fixed colour a type and a 1-pixel black outline, or
none.

verify() runs the whole recording twice in step: the original, and the build (its real hooks, alt ROM and blanked
graphics on a model of the Next) fed with the original's port reads. After every redraw the registers and all game memory
must be equal, and every pixel the original shows and the build's screen does not must be a figure pixel of a sprite, and
the other way round. At every group of 8 cells of a redraw that changes who is on show, and at every part of a wipe, the
figures on show are held to how far the original has drawn or blackened the picture.
"""
import collections
import copy
import hashlib
import json
import os

from . import figmask, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, startpics, tailplace, visiblecheck
from . import recolour as rc

NAME = 'zombie_calavera_prologue'
T = sitetable.load(NAME)
S = T.site
SHOWN = {S('local.loop.shown'): ('local.loop.shown', 'e_loop'), S('local.room.shown'): ('local.room.shown', 'e_room'),
         S('local.text.shown'): ('local.text.shown', 'e_text')}
WIPE, WIPE_PART, WIPE_DONE, PICTURE = S('local.wipe'), S('local.wipe.part'), S('local.wipe.done'), S('local.picture')
REDRAW, GROUP = S('local.redraw'), S('local.redraw.byte')     # the redraw's start; before each marked group of 8 cells
CHANGED = S('local.changed')                         # its map of changed cells
HIDES = (WIPE_PART + 3, WIPE_DONE + 3, PICTURE + 3)
JUMPS = ((REDRAW, 'local.redraw', 'e_start'), (WIPE_PART, 'local.wipe.part', 'e_part'), (WIPE_DONE, 'local.wipe.done', 'e_black'),
         (PICTURE, 'local.picture', 'e_picture'))
WORK = S('local.cell.work')                          # 8 bytes: one cell being composed, figure pixels in the original
GFX, SHOT_GFX = S('gfx.table'), S('local.shot.gfx')
PLAYER, ENEMIES, SHOTS = S('local.player.sprite'), S('local.enemy.sprites'), S('local.shot.sprites')
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
ALT_PAGE, PAT_BANK = 24, 13                          # not-address: Next page of the hooks, bank of the patterns
PAGE_ORG, STATE = 0x1000, 0x1F00                     # not-address: page 27 in memory slot 0: the hooks' work, their state
LATE = 34944                                         # not-address: T a figure may be late: half a frame (a step every 8 cells, the beam wait)
BLOCK, SHOT_LEN, ROWS = 144, 64, 16                  # not-address: a block of two frames; the shot; a figure's rows
COL_STEP = 48                                        # not-address: 24 rows of two frames
EXPLOSION = GFX + 8 * BLOCK                          # not-address: the ninth block, kept
BLANK = ((GFX, 8 * BLOCK), (SHOT_GFX, SHOT_LEN))
GFX_MD5 = '9f8b4f00f925e978240ee2e4f832bccb'         # both ranges, unpatched
KEEP = 0x2010                                        # not-address: offset in the hook bank: the graphics kept for recolour
TYPES = (('zombie', 0, 8), ('skeleton', 8, 2), ('spider', 10, 2), ('bat', 12, 2), ('platform', 14, 2), ('bullet', 16, 1))
BLACK = 0                                            # not-address: RRRGGGBB, every figure of the default look
LOOKS = {'black': (False, False), 'coloured': (True, True), 'nooutline': (True, False)}     # (type colours, outline); 'black': the default
LOOK_IDS = tuple(LOOKS)                              # the build's look by number, kept beside the graphics for recolour()
LABEL = 'Coloured figures'                           # the NXC menu line of the coloured look, off on every menu
CHOICES = (('Black edges', '_coloured.nex', 'coloured'), ('No edges', '_nooutline.nex', 'nooutline'))     # the menu shows 12
#                                                      letters of a name and steps through them in ABC order: the outlined one first
BODY = {'zombie': 0xB6, 'skeleton': 0x1F, 'spider': 0xFC, 'bat': 0xE0, 'platform': 0x1C, 'bullet': 0xFF}     # RRRGGGBB
NFRAMES, SHOT = 17, 16                               # not-address: frames; the shot's
SLOTS = ((ENEMIES, 0, 4), (ENEMIES + 2, 4, 4), (ENEMIES + 4, 8, 4), (SHOTS, 12, 1), (SHOTS + 2, 13, 1), (SHOTS + 4, 14, 1),
         (PLAYER, 16, 4))                            # record address place, first hardware sprite, how many
NSPR, FIRSTS = 20, tuple(s[1] for s in SLOTS)         # not-address: sprites in a set (two sets); each figure's first
CLIP = (8, 0, 247, 159)                              # not-address: the library's window, columns 1-30, rows 0-19
CMP = hooklib.CMP_R                                  # every register, R included
NCODE = 7                                            # not-address: code sites, before the blanked ranges in Patch.sites
DEAD = 44                                            # not-address: dead stack below SP at the compare point (the game's own lowest SP)
INTERIORS = tuple(a + k for a in (*SHOWN, GROUP, *(j[0] for j in JUMPS)) for k in (1, 2)
                  if (a, k) != (WIPE_PART, 1))           # an instruction of its own there, the redraw never jumps to it
VIS_METHOD = ('every attribute byte of the build against the original after every redraw; the cells the sprites\' figure pixels '
              'show in')
VIS_ZERO = 'the library ORs the figures into the cells and leaves each cell its background tile\'s colour, in the original too'
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True,
                note='Key frame:row:half (frames 0-7 zombie, 8-9 skeleton, 10-11 spider, 12-13 bat, 14-15 platform, 16 bullet); '
                     'nibbles index the type\'s 16 colours.')
scenery_map = scenerypaint.ula_map


def is_zombie_calavera_prologue(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures: from the game's own graphics
# ---------------------------------------------------------------------------------------------

def frame_addr(f):
    return SHOT_GFX if f == SHOT else GFX + (f >> 1) * BLOCK + (f & 1)


def frame_size(f):
    return 8 if f == SHOT else ROWS


def frame_ink(peek, f):
    """{(x, y)} the ink of frame f: every second byte, the second column 48 bytes on."""
    a, n = frame_addr(f), frame_size(f)
    return {(8 * c + b, y) for c in range(n // 8) for y in range(n) for b in range(8)
            if peek(a + 2 * y + COL_STEP * c) >> (7 - b) & 1}


def art(peek, look='black'):
    """-> [(ink pixels, black pixels)] a frame. The default look: the original's ink and nothing else (a closed detail, an eye,
    shows the ground behind as in the original). Coloured: black = the closed details of the body and, with the outline, the
    1-pixel outline (up, down, left, right only)."""
    colour, outline = LOOKS[look]
    out = []
    for _name, first, count in TYPES:
        inks = [frame_ink(peek, first + k) for k in range(count)]
        n = frame_size(first)
        for m in figmask.body_masks([(n, n, i) for i in inks]):
            black = m.body - m.ink if colour else set()
            if outline:
                black = black | figoutline.outline(m.body)
            out.append((m.ink, black))
    return out


def patterns(peek, look='black', cmap=None):
    """65 4-bit patterns (128 bytes each): four a frame (top left, top right, bottom left, bottom right of the 18 x 18
    picture), one for the shot. 1 = the figure (black, or the type's colour), 2 = black; a colour map replaces ink pixels."""
    data = bytearray()
    ent = rc.entries(cmap or {})
    for f, (ink, black) in enumerate(art(peek, look)):
        px = {(x + 1, y + 1): 2 for x, y in black}
        for x, y in ink:
            v = 1
            e = ent.get('%d:%d:%d' % (f, y, x // 8))
            if e:
                raw = peek(frame_addr(f) + 2 * y + COL_STEP * (x // 8))
                if e[0] == raw:
                    v = e[2][x & 7] or 1
                    if len(e) > 3 and e[3] & (0x80 >> (x & 7)):
                        v = 0
            px[(x + 1, y + 1)] = v
        for cy, cx in ((0, 0),) if f == SHOT else ((0, 0), (0, 16), (16, 0), (16, 16)):
            for y in range(16):
                for x in range(0, 16, 2):
                    data.append(px.get((cx + x, cy + y), 0) << 4 | px.get((cx + x + 1, cy + y), 0))
    return bytes(data)


def second_page(patch):
    """Page 27 behind the last pattern: the hooks' work and their state (no figure on show)."""
    page = bytearray(8192)
    page[PAGE_ORG:PAGE_ORG + len(patch.page_code)] = patch.page_code
    for k in range(len(SLOTS)):
        page[STATE + 8 + 6 * k:STATE + 14 + 6 * k] = b'\xFF' * 6
    return bytes(page)


def pattern_bank(patch, pats):
    page = bytearray(second_page(patch))
    page[:len(pats) - 8192] = pats[8192:]
    return pats[:8192] + bytes(page)


def bodies(look):
    """The palette's entry 1 of each type: the figure's one fixed colour."""
    return bytes(BODY[t[0]] if LOOKS[look][0] else BLACK for t in TYPES)


def _raw(peek):
    return bytes(peek(a + k) for a, n in BLANK for k in range(n))


def recipe(peek, look):
    """patterns() as steps for the start-up: a frame's ink from the graphics the build keeps (KEEP), coloured looks with the
    closed details filled from one dot each and the outline worked out"""
    ink, gap, edge = 1, 2, 4                         # not-address: canvas bits; 2 is also the palette's black
    colour, outline = LOOKS[look]
    r = startpics.Recipe()
    for _name, first, count in TYPES:
        n = frame_size(first)
        inks = [frame_ink(peek, first + k) for k in range(count)]
        masks = figmask.body_masks([(n, n, i) for i in inks]) if colour else ()
        for k in range(count):
            f = first + k
            at = sum(q for _a, q in BLANK[:1]) if f == SHOT else frame_addr(f) - GFX
            r.dest(PAT_BANK, f * 4 * 128)            # not-address: four patterns a frame
            r.size(32, 32)                           # not-address: the four patterns' dots
            r.read(ink, (ALT_PAGE // 2, KEEP + at), n // 8, n, byte=COL_STEP, line=2, x=1, y=1)
            if colour:
                seeds = [(x + 1, y + 1) for x, y in (min(q) for q in figmask._regions(masks[k].body - masks[k].ink))]
                if seeds:
                    r.fill(seeds, ink | gap, 0, gap)
                if outline:
                    r.near(ink | gap, ink | gap, edge)
                    r.map({edge: gap})
            r.cut([(0, 0)] if f == SHOT else [(0, 0), (16, 0), (0, 16), (16, 16)])
            r.mark()
    return r


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Zombie Calavera Prologue figures -> hardware sprites (altrom, stateless; figure graphics blanked)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, look='black', cmap=None, blank=True):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        if PAGE_ORG + len(self.page_code) > STATE:
            raise ValueError('the hooks in page 27 reach their state')
        setup, pal = bytearray.fromhex(h['setup']), self.syms['palette'] - self.syms['setup']
        if any(setup[pal + 16 * k + 1] != BLACK for k in range(len(TYPES))):
            raise ValueError('the set-up palette is not the default look\'s')
        for k, v in enumerate(bodies(look)):
            setup[pal + 16 * k + 1] = v
        self.stub_extra = bytes(setup)
        self.setup_call = self.syms['setup']
        self.look, self.blank = look, blank
        self.cmap = cmap if cmap is not None else _load_map(rc.build_colours_path(COLOURS))
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 + 100 > 0x3D00:        # not-address: the end of the ROM's free area
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 120]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        to = lambda op, a: bytes((op,)) + a.to_bytes(2, 'little')
        self.sites = [(a, T.expected(n)[:3], to(0xCD, self.syms[e])) for a, (n, e) in SHOWN.items()]
        self.sites += [(a, T.expected(n)[:3], to(0xC3, self.syms[e])) for a, n, e in JUMPS]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Zombie Calavera Prologue patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Zombie Calavera Prologue dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        peek = View.memory.__getitem__
        if hashlib.md5(_raw(peek)).hexdigest() != GFX_MD5:
            raise ValueError('the figure graphics are not the expected ones: %s' % hashlib.md5(_raw(peek)).hexdigest())
        self.extra_banks = {PAT_BANK: pattern_bank(self, patterns(peek, self.look, self.cmap))}
        # made at start-up; a build with a colour map of its own carries them (none has one: a paint file goes through recolour())
        self.start_pictures = None if rc.entries(self.cmap) else recipe(peek, self.look)
        self.sites = self.sites[:NCODE] + ([(a, bytes(ram[a - n:a - n + k]), bytes(k)) for a, k in BLANK] if self.blank else [])
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)
        second = bytearray(8192)                     # page 25, read by nothing on the Next: what recolour() needs
        k = KEEP - 0x2000
        second[k - 1] = LOOK_IDS.index(self.look)
        kept = _raw(peek)
        second[k:k + len(kept)] = kept
        self.extra_banks[ALT_PAGE // 2] = self.page + bytes(second)


def _load_map(path):
    from . import coloursheet as cs
    return cs.load(path) if os.path.exists(path) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which graphics they belong to. The build's own graphics are blanked: its identity
    is that of the file it was made from (recolour checks the build's patterns against its map)."""
    raw = hashlib.md5(_raw(peek)).hexdigest()
    if not any(peek(a + k) for a, n in BLANK for k in range(n)):
        raw = GFX_MD5
    return dict(schema=1, game=NAME, engine=NAME, keys='frame:row:half v1', geometry=None, inputs={'graphics': raw})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the pattern bank changes. The figure graphics are kept in the
    build (page 25, unused by the game) so the patterns can be made again."""
    banks = rc.banks(nex)
    if PAT_BANK not in banks or ALT_PAGE // 2 not in banks:
        raise ValueError('not a Zombie Calavera Prologue sprite build')
    p = Patch(cmap={})
    page = banks[ALT_PAGE // 2]
    if page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(p.rom_code)] != p.rom_code:
        raise ValueError('unrecognised hooks')
    kept = page[KEEP:KEEP + sum(n for _a, n in BLANK)]
    if hashlib.md5(kept).hexdigest() != GFX_MD5:
        raise ValueError('the build does not hold the expected graphics')
    mem, k = {}, 0
    for a, n in BLANK:
        for i in range(n):
            mem[a + i] = kept[k]
            k += 1
    peek = lambda a: mem.get(a, 0)
    if page[KEEP - 1] >= len(LOOK_IDS):
        raise ValueError('the build names no look')
    new = pattern_bank(p, patterns(peek, LOOK_IDS[page[KEEP - 1]], cmap))
    out, changed = rc.splice(nex, {PAT_BANK: new})
    return out, {'banks changed': changed}



# ---------------------------------------------------------------------------------------------
# The build as a machine: alt ROM, patched and blanked memory, the Next's sprites and beam
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it, plus: the game's port reads come from a queue, and a sprite place written while the
    beam is on the sprite's lines is counted."""

    def __init__(self, sim, **kw):
        self.feed, self.outs, self.torn, self.short = collections.deque(), [], 0, 0
        self.clip, self.clipi, self.pal = [0, 255, 0, 191], 0, {}
        self.own = self.game = None                      # page 27, and the ROM while a hook has it in slot 0
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        if reg == 0x1C and v & 2:
            self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = v
            self.clipi += 1
        elif reg == 0x50:
            m = self.sim.memory
            if v == 2 * PAT_BANK + 1 and self.game is None:
                self.game, m[:0x2000] = m[:0x2000], self.own             # not-address: memory slot 0
            elif v == 0xFF and self.game is not None:                    # not-address: the ROM back
                self.own, m[:0x2000], self.game = m[:0x2000], self.game, None          # not-address: memory slot 0
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        elif reg == 0x38 and v & 0x80:
            y = self.attrs[self.aidx][1] - 32
            rows = 2 if v & 1 else 16                    # a bottom part (odd slot) holds the 18 rows' last two
            if y <= self.line() < y + rows:
                self.torn += 1
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        if self.feed:
            return self.feed.popleft()
        self.short += 1
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 1 == 0:
            self.outs.append((port & 0xFF, value))
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def figure_pixels(self, val=1):
        """Screen pixels of index val of every visible sprite, inside the clip window."""
        x0, x1, y0, y1 = self.clip
        out = set()
        for a in self.attrs:
            if a[3] & 0x80:
                if not (a[3] & 0x40 and a[4] & 0x80):
                    out.add('not a 4-bit sprite')
                    continue
                x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32
                for px, py in self._cells((a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0), val):
                    if x0 <= x + px <= x1 and y0 <= y + py <= y1:
                        out.add((x + px, y + py))
        return out

    def _cells(self, base, val):
        cache = self.__dict__.setdefault('cache', {})
        if (base, val) not in cache:                     # the patterns never change after the start-up
            cache[(base, val)] = [(2 * k + h, j) for j in range(16) for k in range(8) for h in (0, 1)
                                  if (self.pattern[base + 8 * j + k] >> (0 if h else 4)) & 15 == val]
        return cache[(base, val)]

    def shown_figures(self):
        """[(x, y, frame, type)] of every figure on show that reaches into the window."""
        out = []
        for n, a in enumerate(self.attrs[:2 * NSPR]):
            if a[3] & 0x80 and n % NSPR in FIRSTS:
                f, x, y = (a[3] & 63) >> 1, a[0] + (a[2] & 1) * 256 - 31, a[1] - 31
                w = frame_size(f)
                if x + w > CLIP[0] and y + w > CLIP[1] and x <= CLIP[2]:
                    out.append((x, y, f, a[2] >> 4))
        return out

    def types(self):
        return {a[2] >> 4 for a in self.attrs if a[3] & 0x80}


class Twin:
    """The build's machine from the original's memory and registers."""

    def __init__(self, patch, mem, regs, setup=True, state=None):
        from .build import rom48
        from .simpool import machine
        from .sk import _rw_simulator
        self.patch = patch
        rom = rom48()
        m = list(rom[:0x2000]) + list(patch.page) + list(mem[hwaddr.SCREEN:0x10000])
        peek = lambda a: mem[a]
        for a, _old, new in patch.sites[:NCODE]:
            m[a:a + len(new)] = list(new)
        pats = patterns(peek, patch.look, patch.cmap)
        if patch.blank:
            for a, n in BLANK:
                m[a:a + n] = [0] * n
        self.mem = m
        self.sim = _rw_simulator()(m, dict())
        self.R = self.sim.registers
        self.R[:] = list(regs)[:len(self.R)]
        self.nx = Model(self.sim)
        if setup:
            self.setup(pats)
        self.nx.own = list(second_page(patch))
        self.nx.outs.clear()

    def setup(self, pats):
        """The start-up routine itself, on the same model, its pattern page switches played by a memory swap."""
        m, R, nx = self.mem, self.R, self.nx
        keep, save = m[:], list(R)
        org = self.patch.setup_call
        code = self.patch.stub_extra
        m[org:org + len(code)] = list(code)
        bank = pattern_bank(self.patch, pats)
        old = nx.nextreg

        def nextreg(reg, v):
            if reg == 0x53:
                if v in (2 * PAT_BANK, 2 * PAT_BANK + 1):
                    m[0x6000:0x8000] = list(bank[(v & 1) * 8192:(v & 1) * 8192 + 8192])     # not-address: memory slot 3 during set-up
                else:
                    m[0x6000:0x8000] = keep[0x6000:0x8000]                                    # not-address: memory slot 3 during set-up
            old(reg, v)
        from . import z80n
        z80n.install(self.sim, nextreg)
        R[12], R[24] = 0xBFF0, org                       # not-address: any stack outside the code
        m[0xBFF0], m[0xBFF1] = 0, 0                      # not-address: the return address, 0
        n = 0
        while R[24] != 0 and n < 200000:                 # not-address: the end marker
            self.sim.opcodes[m[R[24]]]()
            n += 1
        z80n.install(self.sim, old)
        m[:] = keep
        t = R[25]
        R[:] = save
        R[25] = nx.t_last = t

    def run(self, stops, limit=60000000):
        """On to the next stop -> its address (None: not reached)."""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        ops[m[R[24]]]()
        n = 0
        while R[24] not in stops:
            ops[m[R[24]]]()
            n += 1
            if n > limit or R[24] == 0:
                return None
        return R[24]


class _Rec:
    """The original's tracer, its port reads copied to the twin's queue."""

    def __init__(self, tr, feed):
        self._tr, self._feed = tr, feed

    def __getattr__(self, k):
        return getattr(self._tr, k)

    def read_port(self, regs, port):
        v = self._tr.read_port(regs, port)
        self._feed.append(v)
        return v


def _screen_diff(o, t, nx):
    """Original screen against the build's with its sprites -> [problems], figure pixels compared."""
    a, b = o[hwaddr.SCREEN:hwaddr.ATTR], t[hwaddr.SCREEN:hwaddr.ATTR]
    want, extra = set(), 0
    if a != b:
        for i in range(hwaddr.SCREEN_SIZE):
            if a[i] != b[i]:
                if b[i] & ~a[i]:
                    extra += 1
                y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
                d = a[i] & ~b[i]
                for k in range(8):
                    if d >> (7 - k) & 1:
                        want.add(((i & 31) * 8 + k, y))
    got = nx.figure_pixels(1)
    bad = []
    if extra:
        bad.append('the build\'s scenery has ink the original does not show')
    if want - got:
        bad.append('a figure pixel of the original has no sprite pixel')
    over = {p for p in got if isinstance(p, str)}
    if over:
        bad.append('not a 4-bit sprite')
    for x, y in got - want - over:                       # over scenery ink the two screens are equal: the original must be ink
        if not a[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] >> (7 - (x & 7)) & 1:
            bad.append('a sprite pixel where the original shows no figure')
            break
    return bad, len(want), len({(x >> 3, y >> 3) for x, y in got - over}), sorted((want - got) | (got - want - over))[:3]


def _state_diff(o, oR, t, tR, blank):
    """Registers and memory outside the screen's pixels, the blanked graphics and the cell work bytes."""
    bad = ['register %d: original %02X, build %02X' % (i, oR[i], tR[i]) for i in CMP if oR[i] != tR[i]]
    if oR[12] != tR[12]:
        bad.append('stack pointer')
    sp = oR[12]
    cuts = sorted([(a, a + n) for a, n in blank] + [(a, a + 3) for a in (*SHOWN, *(j[0] for j in JUMPS))] + [(WORK, WORK + 8), (sp - DEAD, sp)])
    pos = hwaddr.ATTR
    for a, b in cuts + [(0x10000, 0x10000)]:             # not-address: the end of memory
        if o[pos:a] != t[pos:a]:
            k = next(i for i in range(pos, a) if o[i] != t[i])
            bad.append('memory %04X: original %02X, build %02X' % (k, o[k], t[k]))
            break
        pos = max(pos, b)
    return bad


def groups(f):
    """The first and the last group of 8 cells a figure (x, y, frame, type) has cells in."""
    n = frame_size(f[2])
    row = lambda v: min(max(v, 0) >> 3, 19)              # noqa: E731
    col = lambda v: min(max(v, 0) >> 6, 3)               # noqa: E731
    return row(f[1]) * 4 + col(f[0]), row(f[1] + n - 1) * 4 + col(f[0] + n - 1)


def _inks(c, o, nx):
    """The default look's black against what the original shows in the same place: the cell's ink, black or not."""
    a = o[hwaddr.ATTR:hwaddr.ATTR + 768]                 # not-address: the colour cells
    odd = {k for k in range(768) if a[k] & 7}            # not-address: the colour cells
    got = nx.figure_pixels(1)
    c['black figure pixels'] += len(got)
    if odd:
        c['of them in another ink in the original (report)'] += sum((y >> 3) * 32 + (x >> 3) in odd for x, y in got)


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording on the original with the build in step. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    SHOWS = {a + 3 for a in SHOWN}                       # both machines stand after the displaced load
    HOOKS = {patch.syms[e] for _n, e in SHOWN.values()}
    STOPS = SHOWS | set(HIDES)
    MARKS = STOPS | {GROUP, REDRAW}
    INTER = set(INTERIORS)
    states = []
    blank = BLANK if patch.blank else ()

    class H:
        def __init__(h):
            h.R = h.mem = h.tw = None
            h.frame, h.dead, h.marks, h.before_, h.room = 0, False, None, [], False

        def on_sim(h, sim):
            c['segments'] += 1
            m = sim.memory
            h.R, h.mem = sim.registers, m.m if hasattr(m, 'm') else m
            h.tw = Twin(patch, h.mem, h.R)
            real, feed = sim.set_tracer, h.tw.nx.feed
            sim.set_tracer = lambda tr, *a, **k: real(_Rec(tr, feed), *a, **k)

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def before(h, pc):
            if pc in INTER:
                h.fail('jump into a patched instruction', (hex(pc),))
            if pc not in MARKS or h.dead:
                return
            if pc in (GROUP, REDRAW):
                h.mark(pc)
            else:
                h.step(pc)

        def mark(h, pc):
            """The redraw begins, or is about to draw a marked group of 8 cells: who is on show in the build now."""
            tw = h.tw
            if tw.run(MARKS | HOOKS) != pc:
                h.fail('the build is at another point', (hex(pc),))
                h.dead = True
                return
            if pc == REDRAW:
                sp = h.R[12]
                caller = h.mem[sp + 2] | h.mem[sp + 3] << 8
                h.marks = [] if caller in SHOWN else None
                h.before_ = tw.nx.shown_figures()
                h.room = sum(bin(v).count('1') for v in h.mem[CHANGED:CHANGED + 96]) > 400      # not-address: most of 600 cells
                c['rooms rebuilt'] += h.room and h.marks is not None
            elif h.marks is not None:
                h.marks.append(((h.R[2] << 8 | h.R[3]) - CHANGED, tw.nx.shown_figures(), tw.nx.now()))

        def rebuild(h, after):
            """A redraw that changes who is on show, group by group: a figure of the old picture goes when the original has drawn
            over it, one of the new picture comes with the original's, half a frame late at most, never early."""
            old, new = set(h.before_), set(after)
            gone, come = old - new, new - old
            if not h.room:                                       # a figure that only moved is set after the redraw
                pair = lambda a, bs: any(a[3] == b[3] and abs(a[0] - b[0]) < 17 and abs(a[1] - b[1]) < 17 for b in bs)     # noqa: E731
                gone, come = {g for g in gone if not pair(g, new)}, {n for n in come if not pair(n, old)}
            for kind, figs, there in (('goes', gone, True), ('comes', come, False)):
                for f in figs:
                    c['figures that %s while the picture is drawn' % ('go' if there else 'come')] += 1
                    lo, hi = groups(f)
                    passed = None
                    for k, on, t in h.marks:
                        if k <= lo and (f in on) != there:
                            h.fail('a figure %s before the redraw reaches it' % kind, (f, k, lo))
                            break
                        if k > hi and (f in on) == there:
                            passed = t if passed is None else passed
                            h.late(t - passed, 'a figure %s after the redraw has passed it' % kind, (f, k, hi))

        def late(h, t, what, info):
            c['latest T (report)'] = max(c['latest T (report)'], int(t))
            if t > LATE:
                h.fail(what, info)

        def step(h, pc):
            tw, nx = h.tw, h.tw.nx
            if pc in SHOWS:
                got = tw.run(STOPS | HOOKS)
                t0 = nx.now()
                if got in HOOKS:
                    if collect and len(states) < collect and c['redraws'] % 40 == 20:
                        states.append((list(tw.R), tw.mem[:]))
                    got = tw.run(STOPS)
                    cost = nx.now() - t0 + 7                 # the CALL for the LD HL
                    c['hook T at 3.5 MHz (report)'] += int(cost)
                    c['worst hook T (report)'] = max(c['worst hook T (report)'], int(cost))
                now = nx.now()
                if getattr(h, 'last', None) is not None:
                    c['pass T (report)'] += int(now - h.last)
                h.last = now
            else:
                got = tw.run(STOPS)
                h.last = None
            if got != pc:
                h.fail('the build is at another point', (hex(pc), hex(got or 0)))
                h.dead = True                             # no step after this can be compared
                return
            for k in _state_diff(h.mem, h.R, tw.mem, tw.R, blank)[:3] if pc != WIPE_PART + 3 else ():     # its parts are the build's own
                h.fail(k.split(':')[0].split(' ')[0] + ' differs', (k,))
            if nx.feed or nx.short:
                h.fail('port reads differ', (len(nx.feed), nx.short))
                nx.feed.clear()
                nx.short = 0
            if any(any(tw.mem[a:a + n]) for a, n in BLANK):
                h.fail('the build\'s figure graphics are not blank: the library draws the figures too')
            if nx.nr.get(7, 0) & 3:
                h.fail('speed not restored')
            if nx.torn:
                h.fail('a sprite changed while the beam was on it', (nx.torn,))
                nx.torn = 0
            if pc in SHOWS:
                c['redraws'] += 1
                h.rebuild(nx.shown_figures())
                bad, n, cells, where = _screen_diff(h.mem, tw.mem, nx)
                for k in bad:
                    h.fail(k, (where,))
                if not LOOKS[patch.look][1] and nx.figure_pixels(2) - nx.figure_pixels(1) and not LOOKS[patch.look][0]:
                    h.fail('a pixel round a black figure: it would show where the original hides the figure')
                if patch.look == 'black':
                    _inks(c, h.mem, nx)
                c['figure pixels compared'] += n
                c['visible colour cells checked'] += cells
                c['passes with %d sprites shown (report)' % len(nx.visible())] += 1
                for t in nx.types():
                    c['redraws showing %s' % TYPES[t][0]] += 1
            else:
                c['wipe parts' if pc == WIPE_PART + 3 else 'wipes' if pc == WIPE_DONE + 3 else 'pictures'] += 1
                if pc != WIPE_PART + 3:
                    if nx.visible():
                        h.fail('sprites left shown on a wipe or a picture')
                    return
                done = ((h.R[4] << 8 | h.R[5]) - hwaddr.ATTR) >> 3
                if not done:
                    h.wiped, h.passed = nx.shown_figures(), {}
                on = nx.shown_figures()
                for f in h.wiped:
                    lo, hi = groups(f)
                    c['figures held to the wipe'] += 1
                    if done <= lo and f not in on:
                        h.fail('a figure goes before the wipe blackens it', (f, done, lo))
                    elif done > hi and f in on:
                        h.late(nx.now() - h.passed.setdefault(f, nx.now()), 'a figure goes after the wipe has blackened it', (f, done, hi))

    c['frames'] = play_rzx(rzx_path, H(), stop=stop)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: what a recording need not reach
# ---------------------------------------------------------------------------------------------

def _hook(patch, mem, regs, entry, speed, line, slots=(), frozen=None):
    """One hook from its entry on a copy of a build state; slots: [(record, frame address, row, col, x, y)]."""
    tw = _hook.twins.get(id(patch))
    if tw is None or tw[0] is not patch:
        tw = _hook.twins[id(patch)] = (patch, Twin(patch, _hook.graphics(mem), regs))
    tw = tw[1]
    m, R, nx = tw.mem, tw.R, tw.nx
    m[hwaddr.SCREEN:] = mem[hwaddr.SCREEN:]
    for rec, fr, row, col, x, y in slots:
        m[rec], m[rec + 1], m[rec + 4], m[rec + 5] = row, col, x, y
        cell = m[rec + 6] << 8 | m[rec + 7]
        g = (fr - 2 * y) & 0xFFFF
        m[cell + 7], m[cell + 8] = g & 255, g >> 8
    t = R[25]
    R[:] = regs
    R[25] = nx.t_last = t
    nx.nr[7] = speed
    nx.real, nx.frozen, nx.torn = float(line * nx.t_line), frozen, 0
    sp = R[12] - 2
    m[sp], m[sp + 1] = 0, 0
    R[12], R[24] = sp, entry
    before = list(R)
    n, t0 = 0, nx.now()
    ends = (0, REDRAW + 3, *HIDES) if entry != WIPE else (0, WIPE_DONE + 3)
    while R[24] not in ends and n < 400000:              # not-address: instruction bound
        tw.sim.opcodes[m[R[24]]]()
        n += 1
    return nx, before, list(R), n < 400000, nx.now() - t0, m


_hook.twins = {}


def _graphics(mem):
    """A build state with the graphics back (the patterns are made from them)."""
    m = list(mem)
    for a, raw in _hook.raw:
        m[a:a + len(raw)] = list(raw)
    return m


_hook.graphics = _graphics
_hook.raw = ()


def unit_tests(patch, states, neg=True, start=None):
    """The show hook with every frame in every slot, at the window's edges, parked places, every speed and beam lines all
    over the picture; a line counter that stands still; the two hide hooks with every sprite shown. start: the unpatched
    memory (the graphics)."""
    c = collections.Counter()
    if start is not None:
        _hook.raw = tuple((a, bytes(start[a:a + n])) for a, n in BLANK)
    raw = {a + k: v for a, r in _hook.raw for k, v in enumerate(r)}
    peek = lambda a: raw.get(a, 0)
    inks = [frame_ink(peek, f) for f in range(NFRAMES)]
    ret = patch.syms['e_loop']

    def fail(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s' % (label, why)] += 1
    n = 0
    places = [(0, 1, 0, 0), (19, 30, 7, 7), (10, 15, 3, 5), (0, 0, 5, 2), (18, 29, 1, 6), (5, 31, 7, 1), (12, 8, 0, 7),
              (20, 5, 0, 0), (30, 21, 0, 0), (254, 254, 0, 0), (3, 32, 0, 0), (7, 254, 2, 1), (9, 255, 6, 3), (255, 14, 2, 5),
              (19, 255, 7, 0), (0, 20, 0, 1)]
    for regs, mem in states[:2]:
        regs = list(regs)
        rec = [mem[p] | mem[p + 1] << 8 for p, _s, _k in SLOTS]
        for case in range(9 * len(places)):
            slots, want, types = [], set(), {}
            for i, (_p, first, count) in enumerate(SLOTS):
                row, col, x, y = places[(case + 5 * i) % len(places)]
                f = SHOT if count == 1 else ((case + 3 * i) % 16)
                fr = frame_addr(f)
                if count == 4 and (case + i) % 9 == 8:
                    fr, f = EXPLOSION + (case & 1), None
                slots.append((rec[i], fr, row, col, x, y))
                sr, sc = (v - 256 if v >= 254 else v for v in (row, col))        # not-address: -2 and -1
                if f is not None and sr < 20 and sc < 32:
                    want |= {(8 * sc + x + a, 8 * sr + y + b) for a, b in inks[f]}
                    types[first] = next(k for k, (_n, a, z) in enumerate(TYPES) if a <= f < a + z)
            want = {q for q in want if CLIP[0] <= q[0] <= CLIP[2] and CLIP[1] <= q[1] <= CLIP[3]}
            speed = hooklib.CLOCKS[n % 4] if hasattr(hooklib, 'CLOCKS') else n % 4
            frozen = None if n % 9 else 100
            m2 = list(mem)
            sp = regs[12]
            nx, b, a, done, t, _m = _enter(patch, m2, regs, ret, speed, (n * 37 if n % 3 else 306 + n % 6) % 312, slots, frozen)
            why = ''
            if not done:
                why = 'did not return'
            elif [b[i] for i in CMP if i not in (6, 7, 12, 24)] != [a[i] for i in CMP if i not in (6, 7, 12, 24)] or a[12] != sp or a[7] != 8 or a[6]:
                why = 'registers'
            elif nx.nr[7] & 3 != speed & 3:
                why = 'speed'
            elif nx.torn and frozen is None:
                why = 'beam on the figure'
            elif nx.figure_pixels(1) != want:
                why = 'pixels %s' % sorted(nx.figure_pixels(1) ^ want)[:3]
            elif any(nx.attrs[s][2] >> 4 != t_ for s, t_ in types.items() if nx.attrs[s][3] & 0x80):
                why = 'colour'
            fail('show hook', why)
            n += 1
        for entry, back, de in (('e_black', WIPE_DONE + 3, None), ('e_picture', PICTURE + 3, S('local.packed.address'))):
            for speed in hooklib.CLOCKS:
                nx, b, a, done, t, _m = _enter(patch, list(mem), regs, patch.syms[entry], speed, 0,
                                              [(r, frame_addr(0), 5, 5, 0, 0) for r in rec], None, shown=True)
                why = ''
                if not done or a[24] != back:
                    why = 'did not go back'
                elif nx.visible():
                    why = 'sprites left'
                elif (a[4] << 8 | a[5] != de if de else a[6] << 8 | a[7] != hwaddr.SCREEN) or \
                        [b[i] for i in CMP if i not in ((4, 5, 24) if de else (6, 7, 24))] != [a[i] for i in CMP if i not in ((4, 5, 24) if de else (6, 7, 24))]:
                    why = 'registers'
                elif nx.nr[7] & 3 != speed & 3:
                    why = 'speed'
                fail('hide hooks', why)
    return c


def look_tests(start, looks=None):
    """The three looks from the unpatched memory: the start-up routine run for each, then every pattern and the palette on the
    model. The figure's pixels are the graphic's ink in every look; black has nothing else; the coloured looks have their
    closed details in black, and one of them the 1-pixel outline."""
    c = collections.Counter()
    inks = [frame_ink(start.__getitem__, f) for f in range(NFRAMES)]
    details = [m.body - m.ink for _n, a, k in TYPES for m in figmask.body_masks([(frame_size(a),) * 2 + (i,) for i in inks[a:a + k]])]
    rims = [figoutline.outline(i | d) for i, d in zip(inks, details)]
    for look, patch in (looks or [(k, Patch(look=k, cmap={})) for k in LOOKS]):
        colour, outline = LOOKS[look]
        regs = [0] * 29                                  # not-address: a register file
        regs[12] = 0xBFF0                                # not-address: any stack
        nx = Twin(patch, start, regs).nx
        why = ''
        for f in range(NFRAMES):
            parts = ((0, 0, 0),) if f == SHOT else ((0, 0, 0), (1, 16, 0), (2, 0, 16), (3, 16, 16))
            at = lambda v: {(x + px - 1, y + py - 1) for n, px, py in parts for x, y in nx._cells((4 * f + n) * 128, v)}     # noqa: E731
            if at(1) != inks[f]:
                why = 'frame %d is not the graphic' % f
            elif at(2) != ((details[f] if colour else set()) | (rims[f] if outline else set())):
                why = 'frame %d has other black pixels than its look' % f
            elif any(at(v) for v in range(3, 16)):
                why = 'frame %d has another colour' % f
        for k, t in enumerate(TYPES):
            if (nx.pal.get(16 * k + 1), nx.pal.get(16 * k + 2)) != (BODY[t[0]] if colour else BLACK, BLACK):
                why = 'palette of the %s' % t[0]
        c['looks' + (' FAIL!' if why else ' ok')] += 1
        if why:
            c['  looks: %s: %s' % (look, why)] += 1
    return c


def wipe_tests(patch, states):
    """The whole blackening of the wipe with every sprite shown, beam lines all over the picture: at its end registers with R
    and the colours as the original's own run, no sprite left."""
    c = collections.Counter()
    old = copy.copy(patch)
    old.sites, old.blank = [(a, o, o) for a, o, _n in patch.sites[:NCODE]] + patch.sites[NCODE:], False
    cells = slice(hwaddr.ATTR, hwaddr.ATTR + 768)            # not-address: the colour cells
    for regs, mem in states[:2]:
        rec = [mem[p] | mem[p + 1] << 8 for p, _s, _k in SLOTS]
        slots = [(r, frame_addr(SHOT if k == 1 else 0), 2 + 2 * i, 3 + 3 * i, 1, 1) for i, (r, (_p, _s, k)) in enumerate(zip(rec, SLOTS))]
        for line in range(0, 312, 39):
            nx, _b, a, done, t, m = _enter(patch, list(mem), list(regs), WIPE, 0, line, slots, None, shown=True)
            got = list(a), m[cells], nx.visible(), nx.torn
            _nx, _b, a, done2, t2, m = _enter(old, list(mem), list(regs), WIPE, 0, line, (), None)
            why = 'did not get there' if not done or not done2 else 'registers' if [got[0][i] for i in CMP] != [a[i] for i in CMP] else \
                'colours' if got[1] != m[cells] else 'sprites left' if got[2] else \
                'beam on a figure' if got[3] else ''
            c['wipe' + (' FAIL!' if why else ' ok')] += 1
            if why:
                c['  wipe: %s' % why] += 1
    return c


def _enter(patch, mem, regs, entry, speed, line, slots, frozen, shown=False):
    if shown:
        for e in ('e_start', 'e_loop'):
            _hook(patch, mem, regs, patch.syms[e], 0, 0, slots, None)
    return _hook(patch, mem, regs, entry, speed, line, slots, frozen)


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] + off - PAGE_ORG
    if a < 0x1000:                                         # the hooks' work, page 27
        code = bytearray(patch.page_code)
        code[a:a + len(new)] = new
        q.page_code = bytes(code)
        return q
    a += PAGE_ORG - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_blank = copy.copy(patch)
    no_blank.blank = False
    no_wipe = copy.copy(patch)
    no_wipe.sites = [s if s[0] not in (WIPE_PART, WIPE_DONE) else (s[0], s[1], s[1]) for s in patch.sites]
    lined, tinted = copy.copy(patch), copy.copy(patch)
    lined.look = 'coloured'                              # its patterns only: black figures with a black line round them
    tinted.stub_extra = Patch(look='nooutline', cmap={}).stub_extra
    clip = copy.copy(patch)
    k = patch.syms['neg_cw'] - patch.setup_call + 3
    clip.stub_extra = patch.stub_extra[:k] + b'\xBF' + patch.stub_extra[k + 1:]
    return [('graphics not blanked (figures twice)', no_blank),
            ('sprites not hidden by the hide hooks', _broken(patch, 'neg_ao', b'\0\0\0')),
            ('player taken from an enemy\'s record', _broken(patch, 'neg_pl', ENEMIES.to_bytes(2, 'little'))),
            ('player\'s first block shown as the second', _broken(patch, 'blocks', b'\x02', 3)),
            ('explosion shown as a sprite', _broken(patch, 'blocks', b'\x00', 11)),
            ('R not handed back', _broken(patch, 'neg_r', b'\xF1\x18\x0C')),
            ('old figures kept until a new room is complete, figures on the game over text (the build before)',
             _broken(patch, 'neg_arm', b'\xC9')),
            ('a figure goes and comes before the redraw is there', _broken(patch, 'neg_due', b'\xAF')),
            ('no wait for the beam', _broken(patch, 'beam', b'\xC9')),
            ('clip window to the bottom of the screen', clip),
            ('a line round the black figures', lined), ('coloured figures in the default look', tinted)]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    plain = path('.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, first = not bad, None
    for label, end, look in (('Sprites', '_sprites.nex', 'black'),) + CHOICES:
        p = Patch(look=look)
        zt.convert(str(z80), path(end), None, True, quiet=True, patch=p)
        b = tailplace.boot_check(path(end), str(z80), p)
        say('%-11s: %s  %s  boot %s%s' % (label, os.path.basename(path(end)), md5(path(end)), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200],
                                         '' if look == 'black' else ' (NXC option: %s: %s)' % (LABEL, label)))
        ok = ok and not b
        if look == 'black':
            say(tailplace.line(p.tail_place))
            first = p
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(path('_sprites.nex')), 'plain': os.path.basename(plain),
                   'colours': {label: {'default': os.path.basename(path(end))} for label, end, _look in CHOICES}}, f, indent=1)
    return ok, first


def auto(a, z80, name, out, say):
    from skoolkit.snapshot import Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (sprite library figures: graphics blanked, sprites set after each redraw)' % NAME)
    ok, patch = build(z80, out, name, say)
    a.colours_label = LABEL                              # the menu's name for the line that offers the two coloured looks
    say('Colours   : default: every figure black, as the original; option "%s": %s; outline and closed details black' % (
        LABEL, ', '.join('%s 0x%02X' % (t[0], BODY[t[0]]) for t in TYPES)))
    start = [0] * hwaddr.SCREEN + list(Snapshot.get(str(z80)).ram(-1))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['redraws'] or not c['figure pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states, start=start)
        u.update(look_tests(start))
        u.update(wipe_tests(patch, states))
        if not states or not u:
            fails['no unit case ran'] = 1
        if u['looks ok'] != len(LOOKS):
            fails['a look is not as designed'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(q, states, neg=False)) or \
                any(k.endswith('FAIL!') for k in look_tests(start, [('black', q)]))
            hit = hit or any(k.endswith('FAIL!') for k in wipe_tests(q, states))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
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
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d redraws, %d figure pixels, %d wipes, %d pictures, %d rooms rebuilt; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], c['redraws'], c['figure pixels compared'], c['wipes'] // 8, c['pictures'], c['rooms rebuilt'],
            ', '.join('%s %d' % (t[0], c['redraws showing %s' % t[0]]) for t in TYPES), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        n = max(c['redraws'], 1)
        say('Rebuild   : %d figures go and %d come while the picture is drawn, none early, at most %d T late' % (
            c['figures that go while the picture is drawn'], c['figures that come while the picture is drawn'], c['latest T (report)']))
        if c['black figure pixels']:
            say('Look      : %d figure pixels shown black; %d of them (%.3f %%) lie in cells whose ink is not black, where the original '
                'shows the figure in the scenery\'s colour' % (c['black figure pixels'], c['of them in another ink in the original (report)'],
                100.0 * c['of them in another ink in the original (report)'] / c['black figure pixels']))
        say('Cost      : hook %d T a redraw (worst %d, waits for the beam included), a pass %d T: %.4f of it' % (
            c['hook T at 3.5 MHz (report)'] // n, c['worst hook T (report)'], c['pass T (report)'] // n,
            c['hook T at 3.5 MHz (report)'] / max(c['pass T (report)'], 1)))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


NEG_FRAMES = 3000                                    # not-address: frames of a negative control's replay
