"""Pogo (Ocean, 1984, 48K) - engine 'pogo': the game's own XOR figures stay on the ULA (patch.xor-overlay-keep-ula) and
every figure gets hardware sprites over them. The default keeps the game's see-through look: the sprites hold only a 1-pixel
outline in one fixed colour (up, down, left, right), and inside it the game's own pixels show, in the ink and brightness of
the cells they cross. NXC options, each a byte of its own, alone or together: `Solid figures` (the sprites hold the bodies
too, in their type's one fixed colour, never one read from the screen), `Solid, Pogo magenta` (the same, Pogo in the ink the
game gives him), `No figure outlines` (alone: the original's own picture; with solid figures: the bodies alone). Facts and
decisions: games/pogo.md; hooks: asm/pogo_hooks.asm; sites: docs/sites/pogo.json.

One routine draws every moving figure (plotter.entry: the graphic DE, B rows of 3 bytes, XORed at byte column H >> 3,
line L). Moves are XOR delta images (old pose XOR new pose in one graphic), so a figure is the XOR sum of its draws:
each figure keeps an XOR layer (a 5 x 40 byte window in screen bytes). A draw joins the layer of its own figure: the
class (the caller's return address: player, enemy, object, list) and, for enemies and list entries, the game's record of
it, whose address the caller has pushed; an empty layer ends its figure. The level start (screen.clear) empties every
layer and hides every sprite. The ULA keeps the game's own pixels and colours. The speech bubble of a lost life is no
figure: six sprites of its own are the bubble (red, its signs black) in every build, in front of the figures; the game's store of
it and its red cells are left out, so the picture round it stays whole. In the default look the figures on Pogo come off the
screen then and stand behind him as sprites, and he shows in his own ink (tidy).
"""
import collections
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'pogo'
T = sitetable.load(GAME)
S = T.site
PLOT, CLEAR = S('plotter.entry'), S('screen.clear')
CLEAR_BODY = S('local.screen.clear_body')
LOOP = S('plotter.exit') + 3            # the row loop's DJNZ back to plotter.entry (not a new draw)
CLASSES = {S(n): c for n, c in (
    ('local.ret.player.delta', 1), ('local.ret.player.last', 1), ('local.ret.player.pose_off', 1),
    ('local.ret.player.pose_on', 1), ('local.ret.player.land_pose', 1), ('local.ret.player.clip1', 1),
    ('local.ret.player.clip2', 1), ('local.ret.player.clip3', 1), ('local.ret.player.start', 1),
    ('local.ret.enemy.off', 2), ('local.ret.enemy.on', 2), ('local.ret.object.off', 3), ('local.ret.object.on', 3),
    ('local.ret.object.end_a', 3), ('local.ret.object.end_b', 3), ('local.ret.list.off', 4), ('local.ret.list.on', 4))}
KEYED = {S('local.ret.enemy.off'): 6, S('local.ret.enemy.on'): 6, S('local.ret.list.off'): 6, S('local.ret.list.on'): 8}
#                                 not-address: where, up the stack from the return address, the caller has the figure's record
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SPAGE = 25                      # not-address: Next page of the hooks' state (the asm's SPAGE)
BPAGE = 26                      # not-address: Next page of the speech bubble's code (the asm's BPAGE)
NR_SLOT6 = hwaddr.NR_MMU0 + 6   # not-address: the MMU slot a hook maps the state into
NR_SLOT3, SLOT3 = hwaddr.NR_MMU0 + 3, 3 * 0x2000     # not-address: the slot the bubble's page reads the state in
SLOT6 = 6 * 0x2000              # not-address: the first address of MMU slot 6 (8K slots)
PCODE = 0x0C00                  # not-address: offset of the page's code in the state page (the asm's PCODE - ST)
NLIVE, WC, WR, MAXB, CROWS = 8, 5, 40, 40, 30   # not-address: layers, window bytes a row, window rows, draw rows, square rows
WINDOWS = 0x32C                 # not-address: the layers' windows in the state page (the asm's WIN - ST)
PACE = 0x1C0                    # not-address: the pace library's state in the state page (the asm's HLIB_V_PACE - ST)
PATBYTES = 128 * 128            # not-address: sprite pattern memory (128 4-bit patterns of 128 bytes)
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R             # every register, R included (the game runs LD A,R: the hooks keep R), not T, MEMPTR
MOVES = {S('local.ret.' + n) for n in ('player.pose_off', 'enemy.off', 'object.off', 'list.off')}     # the first of a
#                                 move's two draws: the old sprites stay up until the second
RIDE, RIDE_FIRST = S('local.ret.player.land_pose'), S('local.ride.first')     # and the first of a disc ride's two poses
LIST_NEXT = S('local.list.next')        # where the list walk goes on after an entry's end
DEAD = 96                       # not-address: stack bytes below SP the hooks use (calls and pushes)
OFF_SITES = tuple('local.menu_cls_' + x for x in 'abcde')   # CALL CL-LINE before a menu screen
COPY = S('local.menu_copy_f')                 # LD DE,screen before a screen third copied in
# patched site: (hook symbol, length, kind); the menu sites are CALLs, the others JPs
HK = {PLOT: ('e_pl', 4, 'plot'), CLEAR: ('e_clr', 3, 'clear'), COPY: ('sprites_off_de', 3, 'off_de')}
LIFE = S('local.life_clear')            # the game's own clear when a life is lost
LIFE_DONE, CLEAR_DONE = S('local.life_clear_done'), S('local.screen.clear_done')      # after each clearing loop
HK[LIFE] = ('sprites_off_hl', 3, 'off_hl')
HK.update({S(n): ('sprites_off', 3, 'off') for n in OFF_SITES})
ENDS = ('local.list.end_a', 'local.list.end_b')
HK.update({S(n): ('e_end', 3, 'end') for n in ENDS})
DELAY = S('local.delay.loop')        # the game's own delay: HL steps of 26 T
DELAY_K = 21                            # not-address: the asm's DLY_K, steps
HK[DELAY] = ('e_dly', 3, 'delay')
BUBBLE, PICTURE = S('local.bubble.draw'), S('local.bubble.picture')      # the speech bubble of a lost life, before the game draws it
OVER, WORDS = S('local.game_over'), S('local.game_over.words')     # GAME OVER, printed over the picture of the last life
HK.update({BUBBLE: ('e_bub', 3, 'bubble'), OVER: ('e_over', 3, 'over')})
BUBBLE_DONE, BUBBLE_INK = S('local.bubble.done'), S('local.bubble.ink')     # after its cells; AND 0xF8 / OR 2 over them
NO_INK = bytes.fromhex('e6fff600')      # not-address: AND 0xFF / OR 0: the cells keep their colours, in the same time
INK_AT = S('local.player.ink')          # Pogo's ink in the game
CUBE_LID, CUBE_DONE = S('local.cube.lid'), S('local.cube.paint_done')     # the goal cube's repaint; its painter's RET
LID_CELLS = (0x58A2, 0x58A4)            # not-address: the lid's two lower cells (row 5, columns 2 and 4)
HK[CUBE_LID] = ('e_cube', 3, 'cube')
NGH, GSPR = 3, 4 * NLIVE                # not-address: figures taken off Pogo at most; their first sprite
BUB_SPRITES, BUB_INK = 6, 2             # not-address: sprites of the bubble and of each of those; the ink the game gives its cells (red)
BSPR = GSPR + NGH * BUB_SPRITES         # the bubble's first sprite
BUB_W, BUB_H = 5, 24                    # not-address: the bubble's bytes a row and rows
SITE_NAMES = {CUBE_LID: 'local.cube.lid', BUBBLE: 'local.bubble.draw', OVER: 'local.game_over', DELAY: 'local.delay.loop', PLOT: 'plotter.entry', CLEAR: 'screen.clear', COPY: 'local.menu_copy_f', LIFE: 'local.life_clear'}
SITE_NAMES.update({S(n): n for n in OFF_SITES + ENDS})
CALL_KINDS = ('off', 'off_de')
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
# One fixed colour a class (ink + 8 x BRIGHT), never read from the screen; the asm's ccol is the same table. Class 0: a caller
# not in the table.
CLASS_NAMES = ('other', 'player', 'ball', 'snake', 'creature')
CLASS_COL = (7, 7, 7, 2, 2)
SPRITE_RGB8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)    # asm colours
BALL = 2                        # not-address: the class whose rim is filled (asm fill)
DEFAULT, SOLID, NO_OUTLINE, MAGENTA = 0, 1, 2, 4    # the options (added together); each has its own byte: v_sol, v_nol, v_mag
SOLID_MENU, MAGENTA_MENU = 'Solid figures', 'Solid, Pogo magenta'      # menu lines (at most 25 characters), off on every menu
COLOUR_NOTE = ('the game\'s own figures and cell colours inside a black outline; solid figures (option): one fixed colour a type (%s)' % ', '.join(
    '%s %d' % x for x in zip(CLASS_NAMES[1:], CLASS_COL[1:])))

# Painting (docs/COLOURS.md): a figure here is the XOR sum of delta images, no graphic of its own, so a paint file gives each
# type its one colour: entries 'type:<class>' with the same palette index (ink + 8 x BRIGHT) in all eight places.
COLOURS = 'docs/profiles/pogo_colours.json'
OUTPUTS = ('sprites', 'nooutline', 'solid', 'solidmagenta')
PLAYER_INK = 3                  # not-address: the player's own ink in the game (its ink byte, 0x5DB6): magenta
RECOLOUR = {'game': GAME, 'output': 'sprites', 'outputs': OUTPUTS, 'colours': COLOURS, 'clear': False,
            'note': 'Pogo, solid figures: type:<class> (1 player, 2 ball, 3 snake, 4 creature) -> its colour (ink + 8 x BRIGHT) eight times'}
scenery_map = scenerypaint.ula_map      # the cubes are drawn straight into the screen's own cells


def class_colours(cmap):
    """The five class colours with a colour map over the defaults. ValueError on a key or a mixed entry."""
    cols = list(CLASS_COL)
    for key, e in (cmap or {}).items():
        k = key[5:]
        if not key.startswith('type:') or k not in ('1', '2', '3', '4'):
            raise ValueError('paint entry %s is no figure type (type:1 to type:4)' % key)
        if len(set(e[2])) != 1:
            raise ValueError('paint entry %s mixes colours: a Pogo figure has one colour' % key)
        cols[int(k)] = e[2][0] or cols[int(k)]
    return bytes(cols)


def load_colours():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    return coloursheet.load(p if os.path.isabs(p) else os.path.join(rc.HERE, p))


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity)."""
    import hashlib
    code = bytes(peek(CLEAR_BODY + i) for i in range(5)) + bytes(peek(a + i) for a in sorted(CLASSES) for i in range(3))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure-type-1', 'inputs': hashlib.md5(code).hexdigest(),
            'geometry': None}


def recolour(nex, cmap):
    """A sprite build (or one of its option builds; the colours show where the figures are solid) painted with cmap -> (bytes, info): only the
    class colour table in the alt ROM bank changes. ValueError for any .nex that is not this build."""
    from . import recolour as rc
    banks = rc.banks(nex)
    p = Patch(cmap={})
    peek = rc.nex_peek(nex)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('not a Pogo sprite build: site %04X' % a)
    alt = bytearray(banks.get(ALT_PAGE // 2, b''))
    lo, at = ROM_ORG - 0x2000, p.syms['ccol'] - 0x2000      # not-address: places in the alt ROM page
    opts = [p.syms[k] - 0x2000 for k in ('v_sol', 'v_nol', 'v_mag')]     # not-address: the option bytes' places
    got, want = bytearray(alt[lo:lo + len(p.rom_code)]), bytearray(p.rom_code)
    for b in (got, want):
        b[at - lo:at - lo + len(CLASS_COL)] = bytes(len(CLASS_COL))
        for o in opts:
            b[o - lo] = 0
    if got != want:
        raise ValueError('not a Pogo sprite build of this version')
    alt[at:at + len(CLASS_COL)] = class_colours(cmap)
    out, changed = rc.splice(nex, {ALT_PAGE // 2: bytes(alt)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(GAME)


def is_pogo(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


class Patch:
    name = 'Pogo figures -> hardware sprites over the XOR figures (alt ROM, state page, XOR layers, outline option)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game reads 2 bytes at 0x5B00-0x5BFF before writing them (survey)
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, page_code=None, option=DEFAULT, cmap=None, bub_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(rom_code or bytes.fromhex(h['rom']))
        for bit, sym, value in ((SOLID, 'v_sol', 1), (NO_OUTLINE, 'v_nol', 1), (MAGENTA, 'v_mag', PLAYER_INK)):
            if option & bit:
                code[self.syms[sym] - ROM_ORG] = value
        self.option = option
        self.cols = class_colours(load_colours() if cmap is None else cmap)
        if rom_code is None:
            code[self.syms['ccol'] - ROM_ORG:self.syms['ccol'] - ROM_ORG + len(self.cols)] = self.cols
        self.rom_code = bytes(code)
        if option & MAGENTA:
            self.cols = self.cols[:1] + bytes([PLAYER_INK]) + self.cols[2:]     # what the hook shows; the table keeps its own
        self.page_code = page_code or bytes.fromhex(h['page'])
        self.bub_code = bub_code or bytes.fromhex(h['bub'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if PCODE + len(self.page_code) > 0x2000:
            raise ValueError('state page code too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        st = bytearray(0x2000)
        st[PCODE:PCODE + len(self.page_code)] = self.page_code
        self.state0 = bytes(st)
        self.sites = []
        for a, (sym, n, k) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            op = b'\xcd' if k in CALL_KINDS else b'\xc3'
            self.sites.append((a, old, (op + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.sites.append((BUBBLE_INK, T.expected('local.bubble.ink'), NO_INK))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_pogo(snap):
            raise ValueError('Not the supported Pogo snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.state0,    # page 25: the state, its code, the rest empty
                            BPAGE // 2: self.bub_code.ljust(hwaddr.BANK_SIZE, b'\0')}     # page 26: the speech bubble's code


def build(z80, out, name, say=print):
    import hashlib
    import json
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = boots(plain, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    b0, one, files = open(spr, 'rb').read(), True, {}
    for menu, tag, q in ((figoutline.MENU, 'nooutline', dict(option=NO_OUTLINE)), (SOLID_MENU, 'solid', dict(option=SOLID)),
                         (MAGENTA_MENU, 'solidmagenta', dict(option=MAGENTA))):
        f = files[tag] = os.path.join(out, '%s_%s.nex' % (name, tag))
        zt.convert(z80, f, None, True, quiet=True, patch=Patch(**q), keep_printer_buffer=True)
        b1 = open(f, 'rb').read()
        ndiff = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
        one = one and ndiff == 1
        say('Toggle    : "%s" %s  %s  %s' % (menu, os.path.basename(f), md5(f), 'the base with 1 byte changed'
                                             if ndiff == 1 else 'NOT one byte from the base (%d)' % ndiff))
    toggles = figoutline.toggle(os.path.basename(files['nooutline']))
    for menu, tag, what in ((SOLID_MENU, 'solid', 'every figure solid in one fixed colour (Pogo dark white); the default shows the scenery through '
                             'them, as the original does'),
                            (MAGENTA_MENU, 'solidmagenta', 'the solid figures, with Pogo in the magenta the game itself gives him')):
        toggles[menu] = {'logic': False, 'what': what, 'default': os.path.basename(files[tag]), 'loading': None, 'colours': {}}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles=toggles, other=[]), f, indent=1)
    return not bad and not bad2 and one, patch


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT6: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(PATBYTES)
        self.patp = 0
        self.sel = 0
        self.spi = self.spb = 0         # the attribute port's sprite and byte
        self.ports = []
        self.after = None               # the original's memory after the last event
        self.page = bytearray(patch.state0)
        self.bub = bytearray(patch.bub_code.ljust(0x2000, b'\0'))
        self.now = 0.0                  # T at 3.5 MHz since the hook's start (a T at 28 MHz counts 1/8): the line

    def code_of(self, patch):
        """This build's code in the Next pages (a unit case's state comes from another build's replay)."""
        self.page[PCODE:PCODE + len(patch.page_code)] = patch.page_code
        self.bub[:len(patch.bub_code)] = patch.bub_code

    def read_nr(self):
        line = int(self.now) // 224 % 312       # NR 0x1E / 0x1F: the video line from the hook's own time
        if self.sel == 0x1F:
            return line & 0xFF
        if self.sel == 0x1E:
            return line >> 8
        return self.nr.get(self.sel, 0)

    def copy(self, patch):
        n = NextState(patch)
        n.nr, n.attr, n.pat, n.page = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat), bytearray(self.page)
        n.bub = bytearray(self.bub)
        n.patp, n.spi, n.spb, n.sel = self.patp, self.spi, self.spb, self.sel
        return n

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % PATBYTES] = val
            self.patp += 1
        elif port & 0xFF == 0x57:               # sprite attributes: 4 bytes, a 5th when attribute 3 bit 6 is set
            a = self.attr[self.spi & 0x7F]
            a[self.spb] = val
            self.spb += 1
            if self.spb == 4 and not a[3] & 0x40:
                a[4] = 0
                self.spb = 5
            if self.spb == 5:
                self.spi, self.spb = (self.spi + 1) & 0x7F, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.spi, self.spb = val & 0x7F, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def layer(self):
        """The sprite layer: {(x, y): (palette offset, index)} in ULA coordinates (not clipped), a higher sprite in
        front; and the shown sprites from 4 x NLIVE up."""
        out = {}
        high = 0
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if i >= BSPR + BUB_SPRITES:
                high += 1
            if not (a3 & 0x40 and a4 & 0x80):
                out[('not 4-bit', i)] = 1
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    if b >> 4:
                        out[(x + 2 * k, y + j)] = (a2 >> 4, b >> 4)
                    if b & 15:
                        out[(x + 2 * k + 1, y + j)] = (a2 >> 4, b & 15)
        return out, high


class Layer:
    def __init__(self):
        self.cls = self.c0 = self.y0 = 0
        self.win = bytearray(WC * WR)
        self.box = (0, 0, 0, 0)         # content box: columns bx0, bx1, lines by0, by1 (screen)
        self.key = 0                    # the figure's record (its low byte), 0: the class has one figure
        self.pal = 0                    # the class's fixed colour
        self.pix = set()                # the square's ink pixels (screen)
        self.ring = set()               # the outline's pixels
        self.fill = set()               # a ball's pixels inside its rim
        self.used = False
        self.at = (0, 0)                # its first sprite


def bubble_picture(get):
    """The speech bubble's picture in the game's memory -> (its pixels, its holes: the clear pixels no path joins to the
    outside): sets of (x, y)."""
    w, h = 8 * BUB_W, BUB_H
    ink = {(x, y) for y in range(h) for x in range(w) if get(PICTURE + BUB_W * y + x // 8) & 0x80 >> x % 8}
    out, todo = {(-1, -1)}, [(-1, -1)]
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= q[0] <= w and -1 <= q[1] <= h and q not in ink and q not in out:
                out.add(q)
                todo.append(q)
    return ink, {(x, y) for y in range(h) for x in range(w)} - ink - out


def _meet(a, b):
    """Do two content boxes (columns bx0, bx1, lines by0, by1) share a column and a line?"""
    return a[0] <= b[1] and b[0] <= a[1] and a[2] <= b[3] and b[2] <= a[3]


class Model:
    """The figures the build shows: one XOR layer per figure, as the hooks keep them (independent of the patterns)."""

    def __init__(self, cols=CLASS_COL):
        self.cols = cols
        self.recs = [Layer() for _ in range(NLIVE)]
        self.order = []
        self.shown = []                 # the figures on the sprites: as the last paint saw them, back to front
        self.bubble = {}                # the speech bubble's sprite pixels, in front of every figure
        self.off = []                   # the figures taken off Pogo while it is up: [their sprite pixels], back to front
        self.between = False            # between a move's two draws: the sprites still hold the old pose
        self.odd = self.ovf = self.big = self.lost = 0

    def copy(self):
        import copy
        return copy.deepcopy(self)

    def clear(self):
        self.recs = [Layer() for _ in range(NLIVE)]
        self.order = []
        self.shown = []
        self.bubble = {}
        self.off = []

    def bubble_on(self, get, R, option=DEFAULT):
        """The game is about to store the bubble at H = x (whole columns), L = y. -> the memory the build changes, {address:
        value}: nothing of the bubble, but Pogo's picture put in order (tidy)."""
        ink, holes = bubble_picture(get)
        x, y = R[6] & 0xF8, R[7]
        self.bubble = {(x + a, y + b): (BUB_INK, k) for k, pix in ((1, ink), (2, holes)) for a, b in pix}
        self.off = []
        return {} if option & (SOLID | MAGENTA) else self.tidy(get, option)

    def tidy(self, get, option):
        """The figures that share a cell with Pogo come off the screen (their pixels turned once more) and stand behind him as
        sprites, nothing of them inside his shape; his cells left in the snake's red get his ink, or the cube's where they
        hold a piece of it."""
        me = next((self.recs[k] for k in self.order if self.recs[k].cls == 1), None)
        if not me:
            return {}
        rows = lambda r: range(r.box[2] >> 3, (r.box[3] >> 3) + 1)
        cols = lambda r: range(r.box[0], r.box[1] + 1)
        shape = me.pix | me.ring | fill(me.pix | me.ring)
        gone = set()
        for r in [self.recs[k] for k in self.order if self.recs[k].cls != 1]:
            if len(self.off) < NGH and set(rows(r)) & set(rows(me)) and set(cols(r)) & set(cols(me)):
                self.off.append({p: (r.pal, k) for k, pix in ((1, r.pix), (2, set() if option & NO_OUTLINE else r.ring))
                                 for p in pix - shape})
                gone ^= r.pix
        out = {}
        for x, y in gone:
            if 0 <= x < 256 and 0 <= y < 192:
                a = _addr(x, y)
                out[a] = out.get(a, get(a)) ^ 0x80 >> (x & 7)
        ink = lambda cx, cy: out.get(hwaddr.ATTR + 32 * cy + cx, get(hwaddr.ATTR + 32 * cy + cx))
        for cy in rows(me):
            for cx in cols(me):
                if cx > 31 or cy > 23 or ink(cx, cy) & 7 != BUB_INK:
                    continue
                cell = {(8 * cx + i, 8 * cy + j) for i in range(8) for j in range(8)}
                lit = {(x, y) for x, y in cell if out.get(_addr(x, y), get(_addr(x, y))) & 0x80 >> (x & 7)}
                v = ink(cx, cy)
                if lit == cell & me.pix:                # no scenery in it
                    v = v & 0xF8 | get(INK_AT) & 7 if lit else v
                else:                                   # the cube's edge: as on its other side
                    o = ink(me.box[0] + me.box[1] - cx, cy)
                    v = o if not (o ^ v) & 0xF8 and o & 7 != BUB_INK else v
                if v != ink(cx, cy):
                    out[hwaddr.ATTR + 32 * cy + cx] = v
        return out

    def words_on(self, get):
        """GAME OVER is about to be printed: AT line, column and its letters."""
        y, x = get(WORDS + 1), get(WORDS + 2)
        n = 0
        while 0x20 <= get(WORDS + 3 + n) < 0x80:
            n += 1
        cut = lambda pic: {p: v for p, v in pic.items() if not (p[1] >> 3 == y and x <= p[0] >> 3 < x + n)}
        self.bubble, self.off = cut(self.bubble), [cut(q) for q in self.off]

    def paint(self):
        import copy
        self.shown = [copy.copy(self.recs[k]) for player in (False, True) for k in self.order
                      if (self.recs[k].cls == 1) == player]             # the player's layers last: in front (look item d)

    def plot(self, get, R, ret):
        """One plotter call; the sprites follow it, but for the first draw of a move."""
        sp = R[RSP]
        first = ret in MOVES or ret == RIDE and get((sp + 2) & 0xFFFF) | get((sp + 3) & 0xFFFF) << 8 == RIDE_FIRST
        self.between = not self._plot(get, R, ret) and first
        if not self.between:
            self.paint()

    def _plot(self, get, R, ret):
        """-> True when the draw leaves the layers as they are (the sprites are painted whatever draw it is)."""
        C, B, H, L = R[3], R[2], R[6], R[7]
        de = R[4] << 8 | R[5]
        col = H >> 3
        if C != 3 or not B or B > MAXB or L + B > 255 or col >= 30:
            self.odd += 1
            return True
        cls = CLASSES.get(ret, 0)
        key = get((R[RSP] + KEYED[ret]) & 0xFFFF) if ret in KEYED else 0
        g = [get((de + i) & 0xFFFF) for i in range(3 * B)]
        if not any(g):
            return True
        k = None
        for i in self.order:
            r = self.recs[i]
            if r.cls == cls and r.key == key:
                k = i
                break
        if k is None:
            k = next((i for i, r in enumerate(self.recs) if not r.used), None)
            if k is None:
                self.ovf += 1
                return True
            r = self.recs[k]
            r.used, r.cls, r.key, r.c0, r.y0 = True, cls, key, (col - 1) & 255, (L - 9) & 255
            self.order.append(k)
        r = self.recs[k]
        dc, dr = (col - r.c0) & 255, (L - r.y0) & 255
        if dc >= WC - 2 or dr + B > WR:
            old, r.win = bytes(r.win), bytearray(WC * WR)
            nc0, ny0 = (col - 1) & 255, (L - 9) & 255
            mc, mr = (r.c0 - nc0) & 255, (r.y0 - ny0) & 255
            for i, v in enumerate(old):
                if v:
                    rr, cc = (mr + i // WC) & 255, (mc + i % WC) & 255
                    if rr >= WR or cc >= WC:
                        self.lost += 1
                    else:
                        r.win[rr * WC + cc] = v
            r.c0, r.y0 = nc0, ny0
            dc, dr = (col - r.c0) & 255, (L - r.y0) & 255
        for i in range(B):
            if L + i < 192:
                for j in range(3):
                    r.win[(dr + i) * WC + dc + j] ^= g[3 * i + j]
        rows = [i for i in range(WR) if any(r.win[i * WC:(i + 1) * WC])]
        self.order.remove(k)
        if not rows:
            r.used = False
            return False
        self.order.append(k)                    # the latest draw in front
        cols = [j for j in range(WC) if any(r.win[i * WC + j] for i in range(WR))]
        rmin, rmax, cmin, cmax = rows[0], rows[-1], cols[0], cols[-1]
        r.box = ((r.c0 + cmin) & 255, (r.c0 + cmax) & 255, (r.y0 + rmin) & 255, (r.y0 + rmax) & 255)
        cs = cmin if cmin < WC - 2 else WC - 3
        nr = rmax - rmin + 1
        if cmax - cs >= 3:
            self.big += 1
        if nr > CROWS:
            self.big += 1
            nr = CROWS
        r.pal = self.cols[cls]
        X = ((((r.c0 + cs) & 255) * 8 + 28) & 0x1FF) - 32 + 4     # the square's first content pixel (layer x)
        Y = ((r.y0 + rmin + 31) & 255) - 32 + 1
        r.pix = {(X + 8 * j + b, Y + i) for i in range(nr) for j in range(3)
                 for b in range(8) if r.win[(rmin + i) * WC + cs + j] & (0x80 >> b)}
        r.ring = set(figoutline.outline(r.pix))
        r.fill = fill(r.pix | r.ring) if cls == BALL else set()
        r.at = (X - 4, Y - 1)
        return False

    def expected(self, option=DEFAULT):
        out, solid = {}, option & (SOLID | MAGENTA)
        for n, r in enumerate(self.shown):
            if not solid and r.cls != 1 and any(_meet(r.box, q.box) for q in self.shown[n + 1:]):
                continue                                # behind another figure: no outline through that one's body
            if not option & NO_OUTLINE:
                for p in r.ring | (r.fill if solid else set()):
                    out[p] = (r.pal, 2)
            if solid:
                for p in r.pix:
                    out[p] = (r.pal, 1)
        for q in self.off + [self.bubble]:
            out.update(q)
        return out

    def twins(self):
        """Layers of one class that hold the same figure at the same place: a draw went to the wrong layer and one of the two
        sprites would stay behind. -> [(layer, layer)]."""
        use = [k for k in self.order if len(self.recs[k].pix) > 8]
        return [(a, b) for i, a in enumerate(use) for b in use[i + 1:] if self.recs[a].cls == self.recs[b].cls
                and len(self.recs[a].pix & self.recs[b].pix) > 0.9 * min(len(self.recs[a].pix), len(self.recs[b].pix))]


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.read_nr()
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: alt ROM below 0x4000, sites patched, slot 6 = the state page while mapped."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns = alt, psite, ns
        self.romw = 0

    def _mapped(self, a):
        """The build's own page seen at a (None: the game's memory)."""
        if SLOT3 <= a < SLOT3 + 0x2000 and self.ns.nr.get(NR_SLOT3) == SPAGE:
            return self.ns.page
        if SLOT6 <= a < SLOT6 + 0x2000:
            return {SPAGE: self.ns.page, BPAGE: self.ns.bub}.get(self.ns.nr.get(NR_SLOT6))

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        own = self._mapped(a)
        if own is not None:
            return own[a & 0x1FFF]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
        elif self._mapped(a) is not None:
            self._mapped(a)[a & 0x1FFF] = v
        else:
            self.ov[a] = v


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=3000000):
    """Run to stop = (pc, sp or None)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def _run_timed(sim, stop, ns, limit=3000000, watch=None):
    """_run with ns.now = the time since the start at 3.5 MHz (an instruction at 28 MHz counts 1/8 of its T): the
    pace window's line readings and its wait are real time."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    ns.now = 0.0
    div = (1, 2, 4, 8)
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        t = R[RT]
        d = div[ns.nr.get(hwaddr.NR_TURBO, 0) & 3]
        ops[mem[R[RPC]]]()
        ns.now += (R[RT] - t) / d
        if watch:
            watch(ns)
        n += 1
        if n > limit:
            return False
    return True


def _addr(x, y):
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def _lit(get, x, y):
    return 0 <= x < 256 and 0 <= y < 192 and bool(get(_addr(x, y)) & 0x80 >> (x & 7))


def _up(ns):
    """The places of the sprites shown (layer coordinates)."""
    return {(a[0] + (a[2] & 1) * 256 - 32, a[1] + (a[4] & 1) * 256 - 32) for a in ns.attr[:BSPR + BUB_SPRITES] if a[3] & 0x80}


def gone_early(model, ns, mem, top, bad, passes=False):
    """A watch for a hook that clears the screen: a figure whose sprites go while its pixels are still lit from line `top` down
    (the original still shows it) is put in bad. passes: the ROM's clear (line 0 of every character row first): the speech bubble
    goes with most of its picture, not after all of it."""
    up = _up(ns)
    figs = [r for r in model.shown if r.at in up]
    bub = (ns.attr[BSPR][0] + (ns.attr[BSPR][2] & 1) * 256 - 32, ns.attr[BSPR][1] - 32)
    for i, pic in enumerate([model.bubble] + model.off):
        if pic:                                     # the speech bubble and the figures taken off Pogo go by the same rule
            a = ns.attr[GSPR + BUB_SPRITES * (i - 1) if i else BSPR]
            b = Layer()
            b.key = 'bubble'
            b.pix = {p for p, v in pic.items() if v[1] == 1}
            b.at = (a[0] + (a[2] & 1) * 256 - 32, a[1] - 32)
            figs.append(b)
    vis = [tuple(a[3] & 0x80 for a in ns.attr[:BSPR + BUB_SPRITES])]

    def watch(ns):
        now = tuple(a[3] & 0x80 for a in ns.attr[:BSPR + BUB_SPRITES])
        if now == vis[0] or ns.spb or ns.spi % 4:       # nothing went, or a paint is on its way
            return
        vis[0] = now
        up = _up(ns)
        for r in [r for r in figs if r.at not in up]:
            figs.remove(r)
            n = sum(1 for x, y in r.pix if y >= top and _lit(mem.__getitem__, x, y))
            if passes and r.key == 'bubble':
                if not (0 < n or r.at != bub) or n >= len(r.pix) / 2:
                    bad.append(n)
            elif n:
                bad.append(n)
    return watch


def in_beam(model, ns, mem, y, bad, tidy=True):
    """A watch for the bubble's hook: a change on show (a sprite of its pictures, a byte of the screen) while the video line is on the
    bubble, Pogo or a figure on him is put in bad."""
    me = next((r.box for r in model.shown if r.cls == 1), None) if tidy else None
    on = [b for b in (r.box for r in (model.recs[k] for k in model.order) if r.cls != 1)
          if me and _meet((b[0], b[1], b[2] & ~7, b[3] | 7), (me[0], me[1], me[2] & ~7, me[3] | 7))][:NGH]
    low = max([y + BUB_H - 1] + ([me[3]] if me else []) + [b[3] for b in on])
    state = lambda: (tuple(a[3] & 0x80 for a in ns.attr[GSPR:BSPR + BUB_SPRITES]), sum(hwaddr.SCREEN <= a < hwaddr.ATTR + hwaddr.ATTR_SIZE for a in mem.ov))
    last = [state()]

    def watch(ns):
        if len(mem.ov) == last[0][1] and ns.spb:
            return
        now = state()
        if now != last[0]:
            last[0] = now
            line = int(ns.now) // 224 % 312
            if line <= low:
                bad.append(line)
    return watch


def event(patch, pc, get, R, ns, model, alt, psite, option=None):
    """Both machines from the same state to the same resume point; the model updated; the sprite layer compared.
    -> (failures, kind, added T (3.5 MHz T of real time: the build's less the original's), (cells checked, cells with an uncovered figure pixel, original cells lit))."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sym, n, kind = HK[pc]
    ret = get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8
    if kind in ('plot', 'delay'):
        stop = (ret, (R[RSP] + 2) & 0xFFFF)
    elif kind in ('off', 'off_de', 'over'):
        stop = ((pc + 3) & 0xFFFF, R[RSP])
    elif kind == 'bubble':
        stop = (BUBBLE_DONE, R[RSP])             # after its store and its cells
    elif kind == 'end':
        stop = (LIST_NEXT, None)
    elif kind == 'cube':
        stop = (CUBE_DONE, R[RSP])               # the whole repaint
    else:
        stop = (LIFE_DONE if kind == 'off_hl' else CLEAR_DONE, None)     # the clearing loop's end
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    debt = ns.page[PACE + 4] | ns.page[PACE + 5] << 8    # the pace window's debt before the call (1/16 lines)
    early, marks = [], set()
    watch = gone_early(model, ns, p, (24 - R[2]) * 8 if kind == 'off' else 0, early, kind == 'off') if kind in ('off', 'off_hl', 'clear') else None
    if kind == 'cube':
        watch = lambda _ns: marks.update((a, p[a]) for a in LID_CELLS)     # every value the two cells hold on the way
    if kind == 'bubble':
        watch = in_beam(model, ns, p, R[7], early, not (patch.option if option is None else option) & (SOLID | MAGENTA))
    try:
        reached = _run_timed(sp, stop, ns, watch=watch)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0, (0, 0, 0)
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0, (0, 0, 0)
    t_orig = so.registers[RT] - R[RT]
    if early and kind == 'bubble':
        fl.append('the bubble or Pogo\'s picture changed while the beam was on it (line %d)' % early[0])
    elif early:
        fl.append('%d figure(s) hidden while the original still shows them, or the bubble after its picture (%s pixels lit)' % (len(early), early))
    if kind == 'plot' and not debt and ns.now < t_orig / (1 << (speed & 3)) - 2 * 224:
        fl.append('the window ended %d T before the original with no debt' % (t_orig - ns.now))
    if kind == 'delay' and not speed and DELAY_K < (R[6] << 8 | R[7]) < 256:    # shorter by the debt, never by more
        repaid = min(debt * 14, t_orig - DELAY_K * 26)
        if not -90 <= ns.now - t_orig + repaid <= 90:
            fl.append('the delay ended %d T off the original less the debt' % (ns.now - t_orig + repaid))
    extra = sorted(m for m in marks if m[1] not in (get(m[0]), so.memory[m[0]]))
    if extra:                           # the original's black ink of the first step, on show when the beam is there
        fl.append('the goal cube\'s lid had another colour on the way: %s' % ', '.join('%04X %02X' % m for m in extra))
    if kind == 'bubble':                # its time goes to the debt, but for some 600 T outside the window
        owed = (ns.page[PACE + 4] | ns.page[PACE + 5] << 8) - debt
        # measured over the four looks' cases: the limiter's wait ends at most 31 T before the original
        if not speed and not debt and not -40 <= ns.now - t_orig - 14 * owed <= (1000 if 14 * owed < 14 * 1664 - 100 else 224 * 312):
            fl.append('the bubble took %d T, the debt rose by %d T' % (ns.now - t_orig, 14 * owed))
    for i in CMP:
        if so.registers[i] != sp.registers[i] and (kind != 'bubble' or i):   # A there: the last cell's colours, dead (the tune loads it)
            if i == hooklib.R:
                fl.append('R: original %02X, patched %02X (%s hook): add %s to the hook\'s delta' % (
                    so.registers[i], sp.registers[i], kind, hooklib.r_check(so.registers[i], sp.registers[i])))
            else:
                fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.nr.get(NR_SLOT6) != 0:
        fl.append('slot 6 left mapped to page %d' % ns.nr.get(NR_SLOT6))
    if ns.nr.get(NR_SLOT3, 0) != 0:
        fl.append('slot 3 left mapped to page %d' % ns.nr.get(NR_SLOT3))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    top = sp.registers[RSP]
    want = o.ov
    if kind == 'bubble':                # a wanted difference: no box cut out, no red cells, Pogo's picture in order
        want = model.bubble_on(get, R, patch.option if option is None else option)
        c0 = {k: v for k, v in o.ov.items() if not (hwaddr.SCREEN <= k < hwaddr.ATTR + hwaddr.ATTR_SIZE)}
        want.update(c0)
    for a in set(want) | set(p.ov):
        if top - 128 <= a < top:                # below SP at the resume point: dead stack (both machines' calls)
            if a not in want and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if want.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, want.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    if kind == 'plot':
        model.plot(get, R, ret)
    elif kind == 'end':
        model.paint()
    elif kind == 'over':
        model.words_on(get)
    elif kind not in ('delay', 'cube', 'bubble'):
        model.clear()
        if any(ns.page[WINDOWS:WINDOWS + NLIVE * WC * WR]):
            fl.append('a cleared layer still holds pixels: the next figure in it would show them')
    n = ns.page[0]
    if list(ns.page[0x20:0x20 + n]) != model.order:
        fl.append('order list %s, the model %s' % (list(ns.page[0x20:0x20 + n]), model.order))
    lay, high = ns.layer()
    exp = model.expected(patch.option if option is None else option)
    if model.twins():
        fl.append('one figure in two layers: a sprite would stay behind')
    if high:
        fl.append('%d sprites from %d up shown' % (high, BSPR + BUB_SPRITES))
    if lay != exp:
        extra = sum(1 for k in lay if k not in exp)
        miss = sum(1 for k in exp if k not in lay)
        fl.append('sprite layer differs from the figures (%d extra, %d missing, %d other colour)' % (
            extra, miss, sum(1 for k in exp if k in lay and lay[k] != exp[k])))
    cells, uncov, lit = set(), set(), set()
    after = ns.after = lambda a: o.ov.get(a, get(a))
    for k in () if model.between else model.order:
        for q in model.recs[k].pix:
            if not (0 <= q[0] < 256 and 0 <= q[1] < 192):
                continue
            cl = (q[0] >> 3, q[1] >> 3)
            cells.add(cl)
            if _lit(after, *q):
                lit.add(cl)
                if q not in lay and patch.option & (SOLID | MAGENTA):
                    uncov.add(cl)
    return fl, kind, ns.now - (so.registers[RT] - R[RT]), (len(cells), len(uncov), len(lit))


LIVES_KEYS, LIVES_FRAMES = '210-217:2; 300-:K:UP', 2600     # a play that stands still and loses lives (the recording's player
#                                                             avoids it): frames of the free run


def wiped(model, get, seen):
    """A figure whose pixels the game took off the screen without the plotter: under its layer the scenery (the screen XOR
    the layers) has turned over since the last hook at nearly every pixel. seen: {layer: (key, {pixel: lit})}, kept here.
    -> [layer]."""
    n, out, now = collections.Counter(), [], {}
    for k in model.order:
        n.update(model.recs[k].pix)
    for k in model.order:
        r = model.recs[k]
        pix = {q: _lit(get, *q) ^ (n[q] & 1) for q in r.pix if 0 <= q[0] < 256 and 0 <= q[1] < 192}
        key = (r.cls, r.key)
        old = seen.get(k)
        if old and old[0] == key:
            both = [q for q in pix if q in old[1]]
            if len(both) > 20 and sum(pix[q] != old[1][q] for q in both) > 0.8 * len(both):
                out.append(k)
        now[k] = (key, pix)
    seen.clear()
    seen.update(now)
    return out


def verify(patch, rzx_path, stop=None, progress=None, collect=0, z80=None, keys=None):
    """Replay (or, with z80 and keys, a free run of `stop` frames: no recording) the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers, memory, speed, slot 6 and ports; after each, the sprite layer against the figures the
    XOR layers hold (the model). -> (Counter, examples, states)."""
    from .simrun import free_run, play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    class H:
        def __init__(h):
            h.sim = None
            h.frame = 0
            h.pace = {}
            h.ft = h.fn = 0
            h.worst = (0, 0, 0)
            h.prev = None
            h.seen = {}
            h.low = False

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState(patch)
            h.model = Model(patch.cols)

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if h.ft > h.worst[0]:
                h.worst = (h.ft, n, h.fn)
            h.ft = h.fn = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            prev, h.prev = h.prev, pc
            if pc in INTER_SITE and INTER_SITE[pc] == DELAY and prev < hwaddr.BANK_SIZE:
                return          # back from an interrupt taken in the delay
            if pc in INTER_SITE and prev not in (pc - 1, pc - 2, pc - 3):
                h.fail('jump into a patched instruction', (pc,))
            if pc not in HK or (pc == PLOT and prev == LOOP) or (pc == DELAY and prev != DELAY - 3):
                return
            R = h.sim.registers
            kind = HK[pc][2]
            c[kind] += 1
            if wiped(h.model, h.get, h.seen):
                h.fail('a figure the game wiped off the screen still has its sprite')
            low = kind == 'plot' and not h.low and any(f.box[3] >= 136 for f in h.model.shown)
            h.low = h.low or low
            if collect and (low or sum(1 for s in states if s[0] == kind) < collect) and (kind != 'plot' or h.model.order):
                states.append((kind, pc, list(R), bytearray(h.get(a) for a in range(65536)), h.ns.copy(patch),
                               h.model.copy()))
            fl, kind, t, vc = event(patch, pc, h.get, R, h.ns, h.model, alt, psite)
            c['hook T ' + kind] += t
            c['visible colour cells checked'] += vc[0]
            c['cells with a figure pixel not covered'] += vc[1]
            c['cells with the figure lit on the ULA (original)'] += vc[2]
            c['figures shown (sum over hooks)'] += len(h.model.order)
            c['sprite pixels compared'] += len(h.model.expected(patch.option))
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['worst'] = max(pk['worst'], t)
            h.ft += t
            h.fn += 1
            wiped(h.model, h.ns.after or h.get, h.seen)
            for k in fl:
                h.fail('%s: %s' % (kind, k))

    hk = H()
    if z80:
        free_run(z80, stop, hk, keys)
    else:
        play_rzx(rzx_path, hk, stop=stop)
    m = getattr(hk, 'model', None)
    for k, v in (('draws the layers do not take', 'odd'), ('draws with no free layer', 'ovf'),
                 ('layers larger than a square', 'big'), ('layer bytes lost by a window move', 'lost')):
        c[k] = getattr(m, v, 0)
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    pl = hk.pace.get('plot')
    if pl and pl['t'] < -112 * pl['calls']:     # the window waited out: over the run the build is never faster
        hk.fail('plot: the build runs faster than the original', (round(pl['t'] / pl['calls']),))
    if not c['figures shown (sum over hooks)'] or not c['sprite pixels compared'] and patch.option != NO_OUTLINE:     # (that build shows none)
        hk.fail('no figure shown: nothing verified')
    return c, ex, states


def fill(wall):
    """The pixels inside a ball's rim: between its leftmost and rightmost pixel in their row and between its
    top and bottom one in their column, less the figure itself (the hook's `fill`)."""
    rows, cols = {}, {}
    for x, y in wall:
        a, b = rows.get(y, (x, x))
        rows[y] = (min(a, x), max(b, x))
        a, b = cols.get(x, (y, y))
        cols[x] = (min(a, y), max(b, y))
    return {(x, y) for y, (x0, x1) in rows.items() for x in range(x0, x1 + 1)
            if (x, y) not in wall and x in cols and cols[x][0] <= y <= cols[x][1]}


MENU_CLS = S('local.menu_cls_e')        # the menu's clear after GAME OVER
BUBBLE_AT = ((128, 36), (144, 84), (32, 134), (16, 0), (120, 50), (56, 70), (150, 95), (95, 88), (224, 108), (215, 130))
#                                 not-address: x, y of the bubble's unit cases: over GAME OVER's line, over a screen third, at the edges


#   figures drawn on Pogo in the unit cases of a lost life: the plotter's caller, where from his box (pixels)
ON_POGO = ((('object.on', 0, 0),), (('object.on', 8, -7),), (('object.on', -8, 5), ('enemy.on', 8, 3)),
           (('enemy.on', 0, 8), ('list.on', 8, -9), ('object.on', -16, 0)),
           (('enemy.on', 0, 1), ('list.on', 8, 2), ('object.on', 0, 3), ('enemy.on', 8, 9)), ())


def _drawn(mem, x, y):
    """The memory after the game's own bubble store at column x >> 3, line y."""
    out = bytearray(mem)
    for r in range(BUB_H):
        a = hwaddr.SCREEN | (y + r & 0xC0) << 5 | (y + r & 7) << 8 | (y + r & 0x38) << 2 | x >> 3
        out[a:a + BUB_W] = mem[PICTURE + BUB_W * r:PICTURE + BUB_W * (r + 1)]
    return out


def unit_tests(patch, states):
    """Every captured hook state again at all four CPU speeds, from the replay's state (its sprites, patterns and
    layers, the build's own page code put back) and from an empty one (nothing shown). -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    shown = max([(max(f.box[3] for f in m0.shown), n, ns0, m0, mm) for n, (k, _p, _R, mm, ns0, m0) in enumerate(states)
                 if k == 'plot' and m0.shown], default=None)          # the state with the lowest figure: a clear reaches it last
    shown = shown and shown[2:]
    for kind, pc, R, mem, ns0, m0 in states:
        if kind != 'plot' and shown:            # a clear with figures shown (the state and screen of a plot case;
            ns0, m0, mem = shown                # the clear reads no game memory)
        for speed in hooklib.CLOCKS:
            for fresh in (False, True):
                get = mem.__getitem__
                ns = NextState(patch, speed) if fresh else ns0.copy(patch)
                ns.code_of(patch)              # this build's code, not the replay's
                ns.nr[hwaddr.NR_TURBO] = speed
                model = Model(patch.cols) if fresh else m0.copy()
                fl, _k, _t, _v = event(patch, pc, get, R, ns, model, alt, psite)
                c['%s cases' % kind] += 1
                if fl:
                    c['%s: %s FAIL!' % (kind, fl[0])] += 1
    # the game's delay: every debt from none to over the delay's length, short and long delays
    if states:
        base = next(s for s in states if s[0] == 'plot')
        for speed in hooklib.CLOCKS:
            for steps in (1, DELAY_K, DELAY_K + 1, DELAY_K + 2, 100, 197, 225, 253, 255, 256, 1000):
                for debt in (0, 1, 2, 37, 200, 400, 4992):
                    R = list(base[2])
                    R[RPC], R[6], R[7] = DELAY, steps >> 8, steps & 255
                    ns, model = base[4].copy(patch), base[5].copy()
                    ns.code_of(patch)
                    ns.page[PACE + 4], ns.page[PACE + 5] = debt & 255, debt >> 8
                    ns.nr[hwaddr.NR_TURBO] = speed
                    fl, _k, _t, _v = event(patch, DELAY, base[3].__getitem__, R, ns, model, alt, psite)
                    c['delay debt cases'] += 1
                    if fl:
                        c['delay: %s FAIL!' % fl[0]] += 1
    # the speech bubble at the places Pogo can stand, then GAME OVER over it, then the clear that ends it
    if shown:
        base = next(s for s in states if s[0] == 'plot' and s[5].order)
        for speed in hooklib.CLOCKS:
            for n, (x, y) in enumerate(BUBBLE_AT):
                R = list(base[2])
                R[RPC], R[6], R[7] = BUBBLE, x, y
                ns, model = base[4].copy(patch), base[5].copy()
                ns.code_of(patch)
                ns.nr[hwaddr.NR_TURBO] = speed
                ns.page[PACE + 4] = ns.page[PACE + 5] = 0
                scr = _drawn(base[3], x, y)
                for a, m in ((BUBBLE, base[3]), (OVER, scr)) + (((LIFE, scr),) if n < 3 else ((MENU_CLS, scr),) if n < 6 else ()):
                    R = list(R)
                    R[RPC] = a
                    if a == MENU_CLS:
                        R[2] = 24                   # B: every line
                    fl, k, _t, _v = event(patch, a, m.__getitem__, R, ns, model, alt, psite)
                    c['%s cases (site %04X, bubble)' % (k, a)] += 1
                    if fl:
                        c['%s %04X: %s FAIL!' % (k, a, fl[0])] += 1
                        break
    # a life as it is lost: other figures drawn on Pogo first, his cells in the snake's red, then the bubble and the clear
    base = next((s for s in states if s[0] == 'plot' and any(s[5].recs[k].cls == 1 for k in s[5].order)), None)
    for speed in hooklib.CLOCKS if base else ():
        for draws in ON_POGO:
            ns, model, mem = base[4].copy(patch), base[5].copy(), bytearray(base[3])
            ns.code_of(patch)
            ns.nr[hwaddr.NR_TURBO] = speed
            ns.page[PACE + 4] = ns.page[PACE + 5] = 0
            me = next(model.recs[k] for k in model.order if model.recs[k].cls == 1)
            x, y = 8 * me.box[0], me.box[2]
            R = list(base[2])
            sp = R[RSP]
            fl = []
            for n, (ret, dx, dy) in enumerate(draws):
                ret = S('local.ret.' + ret)
                R[RPC], R[2], R[3], R[6], R[7] = PLOT, 21, 3, (x + dx) & 0xF8, max(0, y + dy)
                R[4], R[5] = divmod(PICTURE + 63 * (n & 1), 256)       # any picture of 21 x 3 bytes
                mem[sp], mem[sp + 1] = ret & 255, ret >> 8
                if ret in KEYED:
                    mem[sp + KEYED[ret]] = 0xE0 + n
                fl += event(patch, PLOT, mem.__getitem__, R, ns, model, alt, psite)[0]
                mem = bytearray(ns.after(a) for a in range(65536))
            for cy in range(me.box[2] >> 3, (me.box[3] >> 3) + 1):
                for cx in range(me.box[0], me.box[1] + 1):
                    mem[hwaddr.ATTR + 32 * cy + cx] = mem[hwaddr.ATTR + 32 * cy + cx] & 0xF8 | BUB_INK
            R[RPC], R[6], R[7] = BUBBLE, (x + 16) & 0xF8, max(0, y - 16)
            fl += event(patch, BUBBLE, mem.__getitem__, R, ns, model, alt, psite)[0]
            if not (SOLID | MAGENTA) & patch.option and len(model.off) != min(len(draws), NGH):
                fl.append('%d figures taken off Pogo, not %d' % (len(model.off), len(draws)))
            R[RPC] = LIFE
            fl += event(patch, LIFE, mem.__getitem__, R, ns, model, alt, psite)[0]
            c['a life lost with figures on Pogo: cases'] += 1
            if fl:
                c['a life lost: %s FAIL!' % fl[0]] += 1
    # the menu sites the recording does not reach: each from a plot case's state with figures shown (PC at the site)
    if shown:
        base = next(s for s in states if s[0] == 'plot' and s[5].order)
        ran = {s[1] for s in states}
        for a, (_sym, _n, kind) in HK.items():
            if kind not in CALL_KINDS + ('off_hl', 'end') or a in ran and kind != 'end':
                continue
            for speed in hooklib.CLOCKS:
                R = list(base[2])
                R[RPC] = a
                if kind == 'off':
                    R[2] = 24                   # B: every line
                ns, model = base[4].copy(patch), base[5].copy()
                if kind == 'end':               # a figure just taken off, its sprites still up
                    k = model.order.pop()
                    model.recs[k].used, ns.page[0], ns.page[0x30 + 16 * k] = False, ns.page[0] - 1, 0
                ns.code_of(patch)
                ns.nr[hwaddr.NR_TURBO] = speed
                fl, _k, _t, _v = event(patch, a, base[3].__getitem__, R, ns, model, alt, psite)
                c['%s cases (site %04X, not in the recording)' % (kind, a)] += 1
                if fl:
                    c['%s %04X: %s FAIL!' % (kind, a, fl[0])] += 1
                elif kind != 'end' and ns.layer()[0]:
                    c['%s %04X: sprites left shown FAIL!' % (kind, a)] += 1
    return c


MEET = 'an outline kept behind another figure'
CUBE = 'a hook changes the goal cube\'s colours'
CUBE_CELL = 0x58A4              # not-address: a cell of the goal cube (row 5, column 4), which the game repaints all the time
NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('a draw never joins its layer', 'neg_find', b'\x18'),
    ('a draw joins another figure of its class', 'neg_key', b'\0\0'),
    ('the outline of the lower side missing', 'neg_ring', b'\0\0\0'),
    ('a ball not solid inside its rim', 'neg_fill', b'\0\0\0'),
    (MEET, 'neg_vis', b'\x3e\xc0'),
    ('a cleared screen leaves the layers', 'neg_life', b'\xc9'),
    ('no sprites between a move\'s two draws', 'neg_gap', b'\xaf'),
    ('the second draw\'s own rows left out', 'neg_first', b'\0\0\0'),
    ('a list entry\'s end leaves its sprites', 'neg_end', b'\0\0\0'),
    ('speed left at 28 MHz', 'neg_spd', b'\xf1\0\0\0'),
    ('depth by start order (no move to the front)', 'neg_front', b'\0\0\0'),
    ('the pace window not waited', 'neg_wait', b'\0\0\0'),
    ('the game\'s delay cut with no debt to repay', 'neg_dly', b'\0\0\0'),
    ('a menu screen leaves the layers', 'neg_off', b'\0\0\0'),
    ('a figure in another class\'s colour', 'neg_ink', b'\x7d'),
    ('clear pattern rows skipped that are not known clear', 'neg_skip', b'\x3e\x00'),
    ('R not kept at a plot hook\'s exit (neg_r)', 'neg_r', b'\0\0'),
    ('the speech bubble see-through', 'bubtab', b'\0' * 72),
    ('the bubble comes while the beam is on it', 'neg_beam', b'\0\0\0'),
    ('the figures left on Pogo while the bubble is up', 'neg_tidy', b'\0\0\0'),
    ('a figure in front of Pogo while the bubble is up', 'neg_front2', b'\0\0\0'),
    ('Pogo mixed with the figure on him while the bubble is up', 'neg_mix', b'\xc9'),
    ('Pogo\'s cells left in the snake\'s red', 'neg_ink2', b'\0'),
    ('the speech bubble left when the picture goes', 'bubgo', b'\xc9'),
    ('the speech bubble over the cleared screen before the menu', 'neg_wipe', b'\0\0\0'),
    ('GAME OVER hidden by the speech bubble', 'neg_over', b'\0\0\0'),
    ('the speech bubble not shown', 'neg_bub', b'\0\0\0'),
    ('the black marks on the goal cube\'s lid (its ink in a second step)', 'neg_cube', b'\xaf'),
    (CUBE, 'neg_end', b'\x32' + CUBE_CELL.to_bytes(2, 'little')),
)


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        a = patch.syms[sym]
        rom, page, bub = bytearray(patch.rom_code), bytearray(patch.page_code), bytearray(patch.bub_code)
        if SLOT6 <= a < SLOT6 + PCODE:
            bub[a - SLOT6:a - SLOT6 + len(new)] = new
        elif a >= SLOT6:
            off = a - SLOT6 - PCODE
            page[off:off + len(new)] = new
        else:
            off = a - ROM_ORG
            rom[off:off + len(new)] = new
        out.append((name, Patch(patch.prof, bytes(rom), bytes(page), SOLID if sym == 'neg_fill' else DEFAULT,
                                bub_code=bytes(bub))))
    rom, a = bytearray(patch.rom_code), patch.syms['neg_clr'] - ROM_ORG
    rom[a + 1:a + 3] = patch.syms['clr'].to_bytes(2, 'little')
    out.append(('figures gone at the start of a clear', Patch(patch.prof, bytes(rom))))
    out.append(('the outline missing', Patch(option=NO_OUTLINE)))
    out[-1][1].option = DEFAULT                # judged as the default build
    return out


def pace_lines(patch):
    """The per-hook numbers of the last verify: real time at 3.5 MHz the build adds to the original's (the hook and
    the plotter's rows at 28 MHz inside the pace window, waited out to the original's time; overruns carried as debt)."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %.0f T added a call at 3.5 MHz (worst %d)' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst']) for k, v in sorted(P['per'].items())]
    tot = sum(v['t'] for v in P['per'].values())
    out.append('mean: %.0f T at 3.5 MHz added a frame (pace %.3f)' % (tot / n, 69888 / (69888 + tot / n)))
    w = P['worst']
    out.append('worst frame (%d): %d T at 3.5 MHz added by %d hook calls (of 69888, pace %.3f)' % (
        w[1], w[0], w[2], 69888 / (69888 + w[0])))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (plotter hook: each figure an XOR layer, its outline sprites round the game\'s own pixels, level start hides all)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        pace = pace_lines(patch)            # this run's: the free run below keeps its own
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        co = {}
        for option, menu, n in ((SOLID, SOLID_MENU, 6000), (NO_OUTLINE, figoutline.MENU, 1500), (MAGENTA, MAGENTA_MENU, 1500),
                                (SOLID | NO_OUTLINE, SOLID_MENU + ' + ' + figoutline.MENU, 1500)):
            co[menu] = verify(Patch(option=option), r, stop=min(quick or n, n))[0]
            fails.update({'%s: %s' % (menu, k): v for k, v in co[menu].items() if k.endswith('!')})
        painted = Patch(option=SOLID, cmap={'type:%d' % k: [0, 0, [9 + k] * 8] for k in range(1, 5)})
        co['painted'] = verify(painted, r, stop=min(quick or 600, 600))[0]
        fails.update({'painted: ' + k: v for k, v in co['painted'].items() if k.endswith('!')})
        lives = verify(patch, None, LIVES_FRAMES, z80=z80, keys=LIVES_KEYS)
        fails.update({'losing lives: ' + k: v for k, v in lives[0].items() if k.endswith('!')})
        if not lives[0]['off_hl'] or not lives[0]['bubble']:
            fails['no life lost in the free run, or no speech bubble'] = 1
        say('Lives     : a free run of %d frames, %d lives lost, %d speech bubbles, %d plot hooks: %s' % (
            lives[0]['frames'], lives[0]['off_hl'], lives[0]['bubble'], lives[0]['plot'], str(dict(lives[1]))[:300] or 'IDENTICAL'))
        outcomes = {}
        for nm, q in negative_patches(patch):
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            nu = unit_tests(q, states) if q.option == patch.option else {}      # the states hold this build's sprites
            if nm == MEET:                      # figures meet when a ball takes a life
                nc.update(verify(q, None, 1100, z80=z80, keys=LIVES_KEYS)[0])
            hits = [k for k in list(nc) + list(nu) if k.endswith('!') and (nm != CUBE or 'memory %04X' % CUBE_CELL in k)]
            outcomes[nm] = bool(hits)
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d plot hooks, %d level starts, %d menu screens, %d figures shown (sum), '
            '%d sprite pixels; four option builds and a painted build %s frames -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['plot'], c['clear'], c['off'] + c['off_de'] + c['off_hl'],
                c['figures shown (sum over hooks)'], c['sprite pixels compared'], ', '.join(str(x['frames']) for x in co.values()),
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for ln in pace:
            say('Pace      : ' + ln)
        say('Figures   : draws the layers do not take %d, with no free layer %d, layers larger than a square %d, '
            'bytes lost by a window move %d' % (c['draws the layers do not take'], c['draws with no free layer'],
                                                 c['layers larger than a square'], c['layer bytes lost by a window move']))
        v = co[SOLID_MENU]          # the default shows the game's own figures and their cells' colours on purpose
        method = ('the Solid figures build (the default keeps the game\'s own figures and colours in sight by choice), at '
                  'every hook exit but the one between a move\'s two draws (about 6 lines of the beam), the colour cells under each shown figure\'s pixels: lit on the ULA in the original, and '
                  'lit with no opaque sprite pixel over them in the build')
        nums = [v[k] for k in ('visible colour cells checked', 'cells with a figure pixel not covered',
                               'cells with the figure lit on the ULA (original)')]
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            (method,) + tuple(nums)))
        visiblecheck.report(runchecks.RUN, method, *nums)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
